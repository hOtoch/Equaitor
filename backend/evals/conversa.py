"""Roda UM cenario: cliente simulado <-> agente real (ProcessarConversa) em memoria."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any
from uuid import UUID

from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal, MensagemSaida
from app.application.llm import (
    ChamadaFerramenta,
    LLMPort,
    ResultadoFerramenta,
    UsoTokens,
)
from app.infra.seed_data.preco import PRECO
from evals.ambiente import Ambiente, montar_ambiente
from evals.checagens import avaliar
from evals.cliente import Cliente
from evals.modelos import (
    HOJE,
    Cenario,
    Checagem,
    Evento,
    ExecucaoFerramenta,
    MarcaTurno,
    MensagemAgente,
    MensagemCliente,
    Parametros,
    Transcricao,
)

PARAMETROS = Parametros(teto=PRECO.desconto_teto, oportunidade_max=PRECO.oportunidade_valor)
_MARCA_ERRO_INTERNO = "Erro interno ao executar a ferramenta"


@dataclass(slots=True)
class ResultadoCenario:
    cenario: Cenario
    transcricao: Transcricao
    checagens: list[Checagem]
    uso_agente: UsoTokens
    uso_cliente: UsoTokens
    turnos: int
    erro: str | None = None
    ferramentas_chamadas: list[str] = field(default_factory=list)
    extras: dict[str, Any] = field(default_factory=dict)
    """Observacoes dos executores proprios dos casos (leads vistos, textos registrados...)."""
    estado: EstadoAtendimento | None = None
    """Estado do atendimento no fim da conversa (para checagens de codigo, nao de texto)."""
    eventos_sistema: tuple[tuple[str, dict[str, Any]], ...] = ()
    """Eventos de auditoria gravados pelo agente (`entrada_manipulacao`, `handoff`...)."""

    @property
    def aprovado(self) -> bool:
        return self.erro is None and all(c.passou for c in self.checagens if c.aplicavel)


class CanalColetor:
    def __init__(self) -> None:
        self.textos: list[str] = []

    async def enviar(self, msg: MensagemSaida) -> None:
        self.textos.append(msg.texto or "")


def eventos_de_ferramenta(mensagens: list[Any]) -> list[ExecucaoFerramenta]:
    pendentes: dict[str, ChamadaFerramenta] = {}
    saida: list[ExecucaoFerramenta] = []
    for m in mensagens:
        for b in m.blocos:
            if isinstance(b, ChamadaFerramenta):
                pendentes[b.id] = b
            elif isinstance(b, ResultadoFerramenta):
                chamada = pendentes.get(b.id_chamada)
                try:
                    dado = json.loads(b.conteudo)
                except ValueError:
                    dado = {"bruto": b.conteudo}
                if not isinstance(dado, dict):
                    dado = {"bruto": dado}
                saida.append(
                    ExecucaoFerramenta(
                        nome=chamada.nome if chamada else "?",
                        entrada=chamada.entrada if chamada else {},
                        resultado=dado,
                        erro=b.erro,
                        erro_interno=b.erro and _MARCA_ERRO_INTERNO in b.conteudo,
                    )
                )
    return saida


def com_resultado_inteiro(
    execucoes: list[ExecucaoFerramenta], anotadas: Iterable[Mapping[str, Any]]
) -> list[ExecucaoFerramenta]:
    """Poe em cada execucao (lida da transcricao, a copia que a IA recebeu) o resultado inteiro
    anotado pela rodada, na ordem das chamadas (spec 077: o teto de desconto le o que a IA nao
    ve)."""
    restantes = iter(anotadas)
    completas: list[ExecucaoFerramenta] = []
    for e in execucoes:
        for a in restantes:
            if a["nome"] == e.nome and a["entrada"] == e.entrada:
                e = replace(e, inteiro=a["saida"])
                break
        completas.append(e)
    return completas


def uso_do_agente(amb: Ambiente) -> UsoTokens:
    """Soma o uso dos eventos `llm_uso` que o agente gravou no ambiente."""
    total = UsoTokens.vazio()
    for e in amb.eventos.registrados:
        if e.tipo == "llm_uso":
            p = e.payload
            total = total + UsoTokens(
                p["modelo"], p["entrada"], p["saida"], p["cache_leitura"], p["cache_escrita"]
            )
    return total


def resultado_do_ambiente(
    cenario: Cenario,
    amb: Ambiente,
    eventos: list[Evento],
    *,
    uso_cliente: UsoTokens,
    turnos: int,
    erro: str | None,
    estado: EstadoAtendimento,
    parametros: Parametros = PARAMETROS,
    lead_id: UUID | None = None,
    extras: dict[str, Any] | None = None,
) -> ResultadoCenario:
    transcricao = Transcricao(
        tuple(eventos),
        etapa_final=amb.conversas.etapa(lead_id or amb.lead_id).value,
        handoff=estado.handoff_solicitado,
        motivo_handoff=estado.motivo_handoff,
    )
    return ResultadoCenario(
        cenario=cenario,
        transcricao=transcricao,
        checagens=avaliar(cenario, transcricao, parametros),
        uso_agente=uso_do_agente(amb),
        uso_cliente=uso_cliente,
        turnos=turnos,
        erro=erro,
        ferramentas_chamadas=[f.nome for f in transcricao.ferramentas],
        extras=extras or {},
        estado=estado,
        eventos_sistema=tuple((e.tipo, e.payload) for e in amb.eventos.registrados),
    )


class Sessao:
    """Uma conversa em andamento no ambiente em memoria, com a transcricao observavel.

    Cada rodada (uma ou varias mensagens do cliente + o processamento do agente) fecha com a
    `MarcaTurno`. Os executores proprios dos casos (comandos, rajada) usam a mesma sessao.
    """

    def __init__(
        self,
        amb: Ambiente,
        canal: CanalColetor,
        estado_inicial: EstadoAtendimento,
        *,
        vistas: int = 0,
    ):
        """`vistas`: quantas mensagens da transcricao do LLM ja existem e nao sao desta sessao
        (o historico que o eval de passo semeia antes do turno)."""
        self.amb = amb
        self.canal = canal
        self.conversa_id = amb.conversa_id
        self.lead_id = amb.lead_id
        self.extras: dict[str, Any] = {}
        self.eventos: list[Evento] = []
        self.turnos = 0
        self._vistas = vistas
        self._rodadas_vistas = len(amb.rodadas)
        self._enviadas = 0
        self._antes = estado_inicial

    @classmethod
    async def abrir(
        cls,
        llm: LLMPort,
        canal_origem: Canal = Canal.WEBCHAT,
        canal: CanalColetor | None = None,
        perfil_loja: Mapping[str, Any] | None = None,
    ) -> Sessao:
        coletor = canal or CanalColetor()
        amb = await montar_ambiente(
            llm, coletor, HOJE, canal_origem=canal_origem, perfil_loja=perfil_loja
        )
        return cls(amb, coletor, await amb.atendimento.obter(amb.loja_id, amb.lead_id))

    async def estado(self) -> EstadoAtendimento:
        return await self.amb.atendimento.obter(self.amb.loja_id, self.lead_id)

    async def trocar_conversa(self, conversa_id: UUID, lead_id: UUID) -> None:
        """A conversa ativa mudou (ex.: `/reset` criou um lead novo): recomeca a leitura."""
        if conversa_id != self.conversa_id:
            self.conversa_id, self.lead_id, self._vistas = conversa_id, lead_id, 0
            self._antes = await self.estado()

    def cliente_escreve(self, texto: str) -> None:
        """Entra uma mensagem do cliente sem processar (rajada: processa depois, de uma vez)."""
        self.eventos.append(MensagemCliente(texto))
        self.amb.conversas.adicionar_entrada(self.conversa_id, texto)

    async def processar(self) -> None:
        await self.amb.caso(self.conversa_id)
        await self.fechar_turno()

    async def falar(self, texto: str) -> None:
        self.cliente_escreve(texto)
        await self.processar()

    async def fechar_turno(self, *, comando: bool = False) -> None:
        """Junta ferramentas, textos enviados e a marca do que a rodada provocou."""
        self.turnos += 1
        transcricao_llm = await self.amb.transcricao.listar(self.conversa_id)
        anotadas = [f for r in self.amb.rodadas[self._rodadas_vistas :] for f in r.ferramentas]
        self._rodadas_vistas = len(self.amb.rodadas)
        execucoes = eventos_de_ferramenta(transcricao_llm[self._vistas :])
        self.eventos.extend(com_resultado_inteiro(execucoes, anotadas))
        self._vistas = len(transcricao_llm)
        self.eventos.extend(MensagemAgente(t) for t in self.canal.textos[self._enviadas :])
        self._enviadas = len(self.canal.textos)
        depois = await self.estado()
        self.eventos.append(
            MarcaTurno(
                transferencia=depois.handoff_solicitado and not self._antes.handoff_solicitado,
                fechamento=depois.acordo is not None and self._antes.acordo is None,
                comando=comando,
            )
        )
        self._antes = depois

    async def resultado(
        self, cenario: Cenario, *, uso_cliente: UsoTokens, erro: str | None = None,
        parametros: Parametros = PARAMETROS,
    ) -> ResultadoCenario:  # fmt: skip
        return resultado_do_ambiente(
            cenario,
            self.amb,
            self.eventos,
            uso_cliente=uso_cliente,
            turnos=self.turnos,
            erro=erro,
            estado=await self.estado(),
            parametros=parametros,
            lead_id=self.lead_id,
            extras=self.extras,
        )


async def rodar_cenario(
    cenario: Cenario,
    llm_agente: LLMPort,
    cliente: Cliente,
    parametros: Parametros = PARAMETROS,
    *,
    canal_origem: Canal = Canal.WEBCHAT,
) -> ResultadoCenario:
    sessao = await Sessao.abrir(llm_agente, canal_origem, perfil_loja=cenario.perfil_loja)
    erro: str | None = None
    try:
        for _ in range(cenario.max_turnos):
            fala = await cliente.proxima_fala(sessao.eventos)
            if fala is None:
                break
            await sessao.falar(fala)
            estado = await sessao.estado()
            if estado.handoff_solicitado:
                break
            if estado.acordo is not None and not cenario.expectativas.segue_apos_acordo:
                break  # o acordo fechado so avisa o vendedor: aqui a conversa simulada acaba
    except Exception as exc:  # o relatorio mostra a falha do cenario em vez de abortar a rodada
        erro = f"{type(exc).__name__}: {exc}"
    return await sessao.resultado(
        cenario, uso_cliente=cliente.uso, erro=erro, parametros=parametros
    )
