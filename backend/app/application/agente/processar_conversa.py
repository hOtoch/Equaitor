"""Orquestrador da conversa: o caso de uso que o worker roda depois do debounce.

Junta as entradas novas do cliente num unico turno, injeta o estado, roda o loop de
ferramentas e envia a resposta. O CODIGO decide (ferramentas, etapa, handoff); o LLM so conversa.
A transcricao do LLM e gravada por acrescimo (ver `transcricao.py`).
"""

from __future__ import annotations

import asyncio
import json
import logging
import traceback
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID, uuid4

from app.application.agente.acordo import MOTIVO_ACORDO_FECHADO
from app.application.agente.contexto import ContextoFerramentas
from app.application.agente.conversa_portas import (
    DONO_VENDEDOR,
    ConversaLead,
    EntradaConversa,
    RegistroEventos,
    RepositorioProcessamento,
)
from app.application.agente.descartes import ContadorDescartes, DescartesEmMemoria
from app.application.agente.emoji_saida import ler_voz, sem_emoji_se_proibido
from app.application.agente.estado import (
    EstadoAtendimento,
    elogio_ja_feito,
    fatos_do_estado,
    fatos_do_lead,
    recusa_nao_vista,
)
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.ferramentas.estoque import ORIGEM_DA_RECUSA
from app.application.agente.imagem import anexar_imagens
from app.application.agente.pergunta_pagamento import rotulos_ao_cliente
from app.application.agente.prompt import (
    linha_do_dia,
    marcas_do_estoque,
    mensagem_estado,
    montar_sistema,
)
from app.application.agente.regras_equipe import LeitorRegrasEquipe, ler_regras
from app.application.agente.repositorio import RepositorioAtendimento
from app.application.agente.texto_resposta import (
    e_mensagem_pronta,
    sem_frase_reserva,
    sem_repeticao,
    sem_tamanho_do_desconto,
)
from app.application.agente.transcricao import CursorEntrada, RepositorioTranscricao
from app.application.agente.turno import (
    ContextoTurno,
    GanchosTurno,
    ResumoRodada,
    ganchos_padrao,
)
from app.application.agente.turno.capacidade_unica import refazer_a_oferta
from app.application.agente.turno.cor_mais_barata import cor_em_duvida
from app.application.agente.turno.invariante import motivo_sem_resposta
from app.application.agente.turno.objetivo import (
    EVENTO_NAO_CUMPRIDO,
    assunto_escolhido,
    candidato_da_ferramenta,
    candidato_para_o_estado,
    falta_do_objetivo,
    montar_situacao,
    origem_do_objetivo,
    passo_perguntado,
)
from app.application.agente.turno.preco_pedido import pendencia_no_descarte
from app.application.audio_entrada import FalhaTranscricao, TranscreverAudio
from app.application.audio_saida import ResponderEmAudio, deve_responder_em_audio
from app.application.aviso_fora_do_horario import LeituraAvisoForaDoHorario
from app.application.canal import (
    Canal,
    CanalComDigitando,
    CanalPort,
    MensagemSaida,
    TipoMensagem,
)
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.modelos import Moeda, PerfilLoja
from app.application.estoque import EstoquePort
from app.application.fotos import RepositorioFotos
from app.application.handoff import (
    MOTIVO_CLIENTE_PEDIU_DE_NOVO,
    MOTIVO_IA_FORA_DO_HORARIO,
    MOTIVO_VISITA_MARCADA,
    CasosHandoff,
)
from app.application.llm import (
    BlocoTexto,
    DefinicaoFerramenta,
    ErroLLM,
    LLMPort,
    MensagemLLM,
    ResultadoFerramenta,
    UsoTokens,
)
from app.application.midia import ArmazenamentoMidia
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.painel.eventos import EventoEtapaMudou, EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.application.relogio import RelogioParedePort, RelogioPort
from app.domain.evidencia import Assunto, assuntos_perguntados
from app.domain.guarda_entrada import mascarar_cartao
from app.domain.horario_ia import (
    EVENTO_FORA_DO_HORARIO,
    EVENTO_IA_CALADA,
    HorarioIa,
    SituacaoIa,
)
from app.domain.kanban import Ator, atualizar_etapa
from app.domain.mensagem_partes import quebrar_mensagem
from app.domain.metricas import EVENTO_SEM_RESPOSTA, MOTIVO_TURNO_FALHOU
from app.domain.perfil_atendimento import PerfilAtendimento
from app.domain.proximo_passo import Candidato, Objetivo, Passo, decidir, texto_do_objetivo
from app.domain.relogio_turno import SituacaoLoja, precisa_saudar, saudacao, situacao_loja
from app.domain.repeticao import assuntos_da_resposta
from app.domain.resiliencia import MSG_TURNO_FALHOU
from app.domain.retirada import HorarioFuncionamento
from app.domain.transferencia import MotivoTransferencia
from app.domain.valores import Dinheiro

log = logging.getLogger(__name__)

_MENSAGEM_REPETIDA = (
    "Esta chamada já foi feita neste turno com os mesmos dados e o resultado está acima. "
    "Não chame de novo: responda ao cliente."
)

# Voltas de ferramenta por turno antes da resposta segura. Com as ferramentas do M13 (comparar dois
# modelos, foto, registro do cliente) 6 ficou curto; vale para o caso de uso e para a composicao.
MAX_ITERACOES_PADRAO = 10
# Tempo-limite do turno inteiro (spec 031): menor que o `job_timeout` do arq (300 s), para a nossa
# camada receber um erro comum (`TurnoEstourou`) e ainda ter tempo de rebobinar e reagendar.
TURNO_TIMEOUT_S = 240.0
MENSAGEM_ESPERA = "Só um instante, vou chamar um especialista para te ajudar 🙂"
MENSAGEM_LIMITE = "Desculpe, não consegui concluir isso agora. Pode me mandar de novo, por favor?"
MENSAGEM_PEDIR_TEXTO = (
    "Não consegui ouvir esse áudio direito 😕 Pode digitar sua mensagem, por favor?"
)
PREFIXO_AUDIO_TRANSCRITO = "[áudio do cliente, transcrito]"
_AUDIO_SEM_TRANSCRICAO = (
    "[cliente enviou um áudio, mas não foi possível transcrever; peça que ele digite a mensagem]"
)
EVENTO_OBJETIVO_DO_TURNO = "objetivo_do_turno"
"""So no rastro da rodada (`ResumoRodada.eventos`), nao na tabela de eventos (spec 052)."""
_ERRO_FERRAMENTA = (
    "Erro interno ao executar a ferramenta. Não invente valores: avise o cliente que vai "
    "confirmar e, se persistir, chame o vendedor."
)
_TRACEBACK_MAX = 1500
_FERRAMENTAS_DA_FICHA = ("calcular_proposta", "liberar_desconto")
EVENTO_CONFERENCIA_NAO_CUMPRIDA = "conferencia_nao_cumprida"
"""Spec 054: o texto que sai ainda falha um verificador (a reescrita nao resolveu ou nao coube)."""
_COM_EVENTO_PROPRIO = frozenset({"objetivo", "uma_pergunta"})
"""Verificadores cuja falta ja vira `objetivo_nao_cumprido` (spec 052)."""
_REPARADAS_PELO_CODIGO = frozenset({"cor_mais_barata", "ameaca", "valores"})
"""Faltas que o gancho de saida repara (a oferta da cor mais barata; aviso de handoff da ameaca; a
frase de reserva no lugar do valor sem origem, spec 065)."""
_PERFIL_PADRAO = PerfilLoja("nossa loja", "simpático e objetivo", "", {}, "")
_PROVISORIOS = {
    TipoMensagem.AUDIO: "[cliente enviou um áudio]",
    TipoMensagem.IMAGEM: "[cliente enviou uma imagem]",
}


def _ms(segundos: float) -> int:
    """Segundos em milissegundos inteiros, nunca negativos (relogios podem destoar)."""
    return max(0, round(segundos * 1000))


def _payload_erro_llm(exc: ErroLLM) -> dict[str, Any]:
    payload: dict[str, Any] = {"tipo": type(exc).__name__}
    if exc.status is not None:
        payload["status"] = exc.status
    if exc.modelo is not None:
        payload["modelo"] = exc.modelo
    return payload


class TurnoEstourou(TimeoutError):
    """O turno passou de `TURNO_TIMEOUT_S`: o agendamento rebobina o cursor e tenta de novo."""


class CanalNaoConfigurado(Exception):
    """O lead usa um canal sem `CanalPort` registrado."""


def _texto_da_entrada(entrada: EntradaConversa) -> str:
    provisorio = _PROVISORIOS.get(entrada.tipo)
    if provisorio is None:
        return entrada.texto or ""
    return f"{provisorio} {entrada.texto}" if entrada.texto else provisorio


_FUSO_LOJA = timezone(timedelta(hours=-3))  # Brasilia, sem horario de verao desde 2019


@dataclass(frozen=True, slots=True)
class _HoraDoTurno:
    agora: datetime
    situacao: SituacaoLoja
    saudacao: str | None


def hora_local(momento: datetime) -> datetime:
    """Hora de parede da loja, sem fuso; datetime sem fuso (eval, teste) ja e local."""
    if momento.tzinfo is None:
        return momento
    return momento.astimezone(_FUSO_LOJA).replace(tzinfo=None)


class ProcessarConversa:
    def __init__(
        self,
        *,
        conversas: RepositorioProcessamento,
        transcricao: RepositorioTranscricao,
        atendimento: RepositorioAtendimento,
        eventos: RegistroEventos,
        llm: LLMPort,
        catalogo: CatalogoFerramentas,
        canais: Mapping[Canal, CanalPort],
        config: CasosDeUsoConfig,
        estoque: EstoquePort,
        hoje: Callable[[], date],
        painel: PublicadorPainel | None = None,
        handoff: CasosHandoff | None = None,
        transcrever_audio: TranscreverAudio | None = None,
        max_iteracoes: int = MAX_ITERACOES_PADRAO,
        midia: ArmazenamentoMidia | None = None,
        audio_saida: ResponderEmAudio | None = None,
        descartes: ContadorDescartes | None = None,
        max_descartes: int = 2,
        relogio: RelogioPort | None = None,
        relogio_parede: RelogioParedePort | None = None,
        ganchos: GanchosTurno | None = None,
        fotos: RepositorioFotos | None = None,
        guarda: GuardaLiberacao | None = None,
        avisos_fora_do_horario: LeituraAvisoForaDoHorario | None = None,
        perfis: LeitorPerfilAtivo | None = None,
        regras: LeitorRegrasEquipe | None = None,
        mensagem_parte_limite: int | None = None,
        mensagem_pausa_s: float = 0.0,
        janela_s: float | None = None,
        turno_timeout_s: float = TURNO_TIMEOUT_S,
    ) -> None:
        """`turno_timeout_s`: tempo-limite do turno; estourou, levanta `TurnoEstourou`.
        `mensagem_parte_limite` None = a resposta sai sempre inteira; com valor, resposta maior
        sai em ate 3 mensagens, com a pausa `mensagem_pausa_s` (no `relogio`) entre elas.
        `avisos_fora_do_horario`: leitura do "ja avisou neste periodo?" (spec 034); sem ela o
        turno fora do horario grava o evento, mas nao avisa o vendedor.
        `janela_s` e a janela do debounce; com ela (e o relogio de parede) o `llm_uso` grava
        `tempo_fila_ms`, a espera por uma vaga do worker depois de a janela vencer."""
        self._conversas = conversas
        self._transcricao = transcricao
        self._atendimento = atendimento
        self._eventos = eventos
        self._llm = llm
        self._catalogo = catalogo
        self._canais = canais
        self._config = config
        self._estoque = estoque
        self._hoje = hoje
        self._painel = painel or PublicadorPainelNulo()
        self._handoff = handoff
        self._transcrever_audio = transcrever_audio
        self._max_iteracoes = max_iteracoes
        self._midia = midia
        self._audio_saida = audio_saida
        self._descartes = descartes or DescartesEmMemoria()
        self._max_descartes = max_descartes
        # Telemetria de latencia: sem relogios injetados o agente funciona igual, sem as medidas.
        self._relogio = relogio
        self._parede = relogio_parede
        self._ganchos = ganchos or ganchos_padrao()
        self._fotos = fotos
        self._guarda = guarda
        self._avisos_fora_do_horario = avisos_fora_do_horario
        self._perfis = perfis
        self._regras = regras
        self._parte_limite = mensagem_parte_limite
        self._pausa_s = mensagem_pausa_s
        self._janela_s = janela_s
        self._turno_timeout_s = turno_timeout_s

    async def __call__(self, conversa_id: UUID) -> None:
        limite = asyncio.timeout(self._turno_timeout_s)
        try:
            async with limite:
                await self._processar(conversa_id)
        except TimeoutError as exc:
            if not limite.expired():
                raise  # timeout de outra origem (rede, ferramenta): segue como erro comum
            raise TurnoEstourou(
                f"turno da conversa {conversa_id} passou de {self._turno_timeout_s:g} s"
            ) from exc

    async def transferir_por_falha(self, conversa_id: UUID) -> None:
        """A IA nao conseguiu responder depois das tentativas (spec 031): o cliente recebe a
        frase fixa e a conversa vai ao vendedor (motivo `turno_falhou`), com o aviso a equipe."""
        conversa = await self._conversas.obter_conversa(conversa_id)
        if conversa is None or conversa.dono == DONO_VENDEDOR:
            return
        await _Turno(self, conversa).transferir_por_falha()

    async def _processar(self, conversa_id: UUID) -> None:
        conversa = await self._conversas.obter_conversa(conversa_id)
        if conversa is None:
            log.warning("conversa %s nao encontrada", conversa_id)
            return
        cursor = await self._transcricao.consumido_ate(conversa_id)
        entradas = await self._conversas.entradas_novas(conversa_id, cursor)
        if not entradas:
            return
        ate = entradas[-1].cursor
        # dono vendedor ou loja ainda nao liberada (fora do simulador): a mensagem fica gravada e
        # consumida, sem resposta; liberar depois so vale para as mensagens seguintes
        if conversa.dono == DONO_VENDEDOR:
            await self._transcricao.marcar_consumidas(conversa_id, ate)
            return
        situacao = await self._situacao_ia(conversa)
        if situacao is not SituacaoIa.ATENDE:
            await self._transcricao.marcar_consumidas(conversa_id, ate)
            if situacao is SituacaoIa.FORA_DO_HORARIO:
                await self._calar_fora_do_horario(conversa)
            else:
                # pausa, suspensao ou aguardando liberacao: marca a ultima entrada para a varredura
                # nao responde-la quando a IA voltar (so as mensagens seguintes valem)
                await self._eventos.registrar(
                    conversa.loja_id,
                    conversa.lead_id,
                    EVENTO_IA_CALADA,
                    {"mensagem_id": str(entradas[-1].id)},
                )
            return
        await _Turno(self, conversa).rodar(entradas, ate)

    async def _situacao_ia(self, conversa: ConversaLead) -> SituacaoIa:
        if self._guarda is None:
            return SituacaoIa.ATENDE
        return await self._guarda.situacao_ia(conversa.loja_id, conversa.canal, conversa.contato)

    async def _calar_fora_do_horario(self, conversa: ConversaLead) -> None:
        """Fora do horario da IA (spec 034): grava o evento do lote e avisa o vendedor, sem
        transferir e sem LLM, uma vez por periodo fechado. O aviso nunca derruba o turno; se
        falhar, o evento sai com `avisou=false` e a proxima mensagem tenta de novo."""
        avisou = False
        try:
            avisou = await self._avisar_fora_do_horario(conversa)
        except Exception:
            log.exception(
                "falha ao avisar o vendedor da conversa %s (fora do horario)", conversa.conversa_id
            )
        await self._eventos.registrar(
            conversa.loja_id, conversa.lead_id, EVENTO_FORA_DO_HORARIO, {"avisou": avisou}
        )

    async def _avisar_fora_do_horario(self, conversa: ConversaLead) -> bool:
        if self._handoff is None or self._guarda is None or self._avisos_fora_do_horario is None:
            return False
        desde = await self._guarda.inicio_do_fechamento(conversa.loja_id)
        if desde is None:
            return False
        if await self._avisos_fora_do_horario.ja_avisou_desde(
            conversa.loja_id, conversa.lead_id, desde
        ):
            return False
        await self._handoff.avisar_sem_transferir(
            conversa.loja_id,
            conversa.lead_id,
            MOTIVO_IA_FORA_DO_HORARIO,
            observacoes_llm=False,
        )
        return True


class _Turno:
    """Um processamento da conversa (guarda o estado mutavel do turno)."""

    def __init__(self, caso: ProcessarConversa, conversa: ConversaLead) -> None:
        self._c = caso
        self._conversa = conversa
        self._etapa = conversa.etapa
        self._estado = EstadoAtendimento()
        self._rodada = uuid4().hex  # a ficha so vale como vista numa rodada posterior a esta
        self._uso = UsoTokens.vazio()
        self._chamadas_llm = 0
        self._historico: list[MensagemLLM] = []
        self._ultima_foi_audio = False
        self._loja_quer_audio = True
        self._inicio_rodada: float | None = None
        self._primeira_entrada_em: datetime | None = None
        self._latencia_llm_s = 0.0
        self._tempo_fila_s: float | None = None
        self._mensagem_pronta: str | None = None
        """Texto que o codigo ja montou para o cliente (ex.: fechamento do acordo)."""
        # --- o que o `ResumoRodada` precisa (montado sempre, tambem quando a rodada falha) ---
        self._perfil: PerfilLoja = _PERFIL_PADRAO
        self._voz: PerfilAtendimento | None = None
        self._moedas: tuple[Moeda, ...] = ()
        self._formas_aceitas: tuple[str, ...] = ()
        self._textos: tuple[str, ...] = ()
        self._estado_antes: EstadoAtendimento | None = None
        self._ferramentas: list[dict[str, Any]] = []
        self._feitas: dict[tuple[str, str], EstadoAtendimento] = {}
        """Chamadas sem erro do turno (nome e entrada) com o estado de depois delas (spec 071)."""
        self._detalhe_llm: list[dict[str, Any]] = []
        self._eventos_rodada: list[tuple[str, dict[str, Any]]] = []
        self._texto_final: str | None = None
        self._saidas_enviadas = 0
        self._descartada = False
        self._conversa_ja_respondida = False
        """A conversa ja tinha saida (IA ou vendedor) antes deste turno (EQ-441)."""
        self._abertura_enviada: str | None = None
        """Spec 056: a abertura que saiu antes da resposta do LLM; o descarte a mantem como a
        ultima resposta da IA, para a rodada seguinte nao abrir de novo."""
        self._reescreveu = False
        """Ja houve a reescrita (spec 017) desta rodada: no maximo uma."""
        self._rascunho: tuple[str, MensagemLLM, tuple[str, ...]] | None = None
        """O texto (ja limpo), a mensagem e as correcoes de `_limpar` da versao da IA que falhou
        num verificador, enquanto a reescrita esta em andamento; e o fallback se ela falhar. So em
        memoria, nunca na transcricao."""
        self._candidatos_antes: list[Candidato] = []
        """O que os ganchos `antes` souberam do proximo passo (spec 052)."""
        self._candidatos_ferramentas: list[Candidato] = []
        """O que cada ferramenta da rodada sabe do proximo passo, na ordem em que rodaram."""
        self._assunto_escolhido: Passo | None = None
        """Spec 067: o passo (o preferido ou uma alternativa) de que a pergunta da resposta
        entregue trata; None sem pergunta reconhecida. Vai para o rastro."""
        self._objetivo: Objetivo | None = None
        """O objetivo do turno em vigor: recalculado depois de cada ferramenta (spec 052)."""
        self._estado_do_turno: MensagemLLM | None = None
        """Spec 070: a mensagem de estado, montada UMA vez no inicio do turno. So em memoria:
        nunca vai para a transcricao."""
        self._posicao_do_estado = 0
        """Onde ela entra nas mensagens enviadas ao LLM: logo depois das que o turno gravou antes
        de chamar o LLM (a fala do cliente, a linha do dia e a abertura)."""

    async def _evento(self, tipo: str, payload: dict[str, Any]) -> None:
        self._eventos_rodada.append((tipo, payload))
        await self._c._eventos.registrar(
            self._conversa.loja_id, self._conversa.lead_id, tipo, payload
        )

    async def transferir_por_falha(self) -> None:
        conversa = self._conversa
        self._estado = replace(
            await self._c._atendimento.obter(conversa.loja_id, conversa.lead_id),
            handoff_solicitado=True,
            motivo_handoff=MOTIVO_TURNO_FALHOU,
        )
        await self._c._atendimento.salvar(conversa.loja_id, conversa.lead_id, self._estado)
        await self._evento("handoff", {"motivo": MOTIVO_TURNO_FALHOU})
        await self._recalcular_etapa()
        await self._enviar_garantia(MSG_TURNO_FALHOU)  # falha no envio vira log; o vendedor segue
        await self._passar_ao_vendedor()

    async def rodar(self, entradas: list[EntradaConversa], ate: CursorEntrada) -> None:
        self._ultima_foi_audio = entradas[-1].tipo is TipoMensagem.AUDIO
        self._inicio_rodada = self._c._relogio.agora() if self._c._relogio else None
        self._primeira_entrada_em = entradas[0].criado_em
        self._tempo_fila_s = self._calcular_tempo_fila(entradas[-1].criado_em)
        erro: Exception | None = None
        try:
            await self._conversar(entradas, ate)
        except Exception as exc:
            erro = exc
        # o aviso de transferencia ao cliente (garantia) so e verdade se o vendedor for chamado,
        # tambem quando a rodada falhou depois de pedir o handoff
        await self._passar_ao_vendedor()
        garantiu = await self._fechar_rodada(erro)
        if erro is None:
            return
        if not garantiu:
            raise erro
        log.error(
            "rodada da conversa %s falhou; a garantia respondeu ao cliente",
            self._conversa.conversa_id,
            exc_info=erro,
        )

    # --- ganchos do turno --------------------------------------------------------------------

    async def _hora_do_turno(self, entradas: list[EntradaConversa]) -> _HoraDoTurno:
        """Hora local, situacao da loja e saudacao (so na 1a resposta ou depois de mais de 6 h
        sem mensagem do cliente); o codigo decide, a LLM so usa o texto."""
        c = self._c
        agora = hora_local(self._agora_parede() or datetime.now(UTC))
        situacao = situacao_loja(HorarioFuncionamento.de_mapa(self._perfil.horarios), agora)
        primeira = entradas[0]
        todas = await c._conversas.entradas_novas(self._conversa.conversa_id, None)
        anteriores = [
            e.criado_em for e in todas if (e.criado_em, e.id) < (primeira.criado_em, primeira.id)
        ]
        ultima = max(anteriores) if anteriores else None
        saudar = precisa_saudar(ultima, primeira.criado_em)
        return _HoraDoTurno(agora, situacao, saudacao(agora) if saudar else None)

    def _contexto_turno(self) -> ContextoTurno:
        conversa = self._conversa
        return ContextoTurno(
            loja_id=conversa.loja_id,
            lead_id=conversa.lead_id,
            conversa_id=conversa.conversa_id,
            perfil=self._perfil,
            textos=self._textos,
            hoje=self._c._hoje(),
            agora=self._agora_parede() or datetime.now(UTC),
            voz=self._voz,
            moedas=self._moedas,
            formas_aceitas=self._formas_aceitas,
            estoque=self._c._estoque,
            config=self._c._config,
            nome_perfil=conversa.nome_perfil,
            conversa_ja_respondida=self._conversa_ja_respondida,
            objetivo=self._objetivo,
            ficha_no_inicio=(self._estado_antes or self._estado).ficha,
        )

    def _decidir(self) -> Objetivo:
        """O objetivo do turno agora: o decisor sobre o estado atual e os candidatos que os
        ganchos e as ferramentas ja trouxeram (spec 052)."""
        candidatos = (*self._candidatos_antes, *self._candidatos_ferramentas)
        situacao = montar_situacao(self._contexto_turno(), self._estado, candidatos)
        self._objetivo = decidir(situacao)
        return self._objetivo

    def _objetivo_no_rastro(self) -> None:
        """Grava o objetivo final da rodada no rastro (passo e origem)."""
        o = self._objetivo
        if o is None:
            return
        candidatos = (*self._candidatos_antes, *self._candidatos_ferramentas)
        self._eventos_rodada.append(
            (
                EVENTO_OBJETIVO_DO_TURNO,
                {
                    "passo": o.passo.value,
                    "origem": origem_do_objetivo(o, candidatos),
                    "modo": o.modo.value,
                    "motivo": None if o.motivo is None else o.motivo.value,
                    "pergunta_opcional": o.pergunta_opcional,
                    "alternativas": [a.passo.value for a in o.alternativas],
                    "assunto_escolhido": (
                        None if self._assunto_escolhido is None else self._assunto_escolhido.value
                    ),
                },
            )
        )

    def _resumo(self, erro: Exception | None) -> ResumoRodada:
        estado = self._estado
        return ResumoRodada(
            entradas=self._textos,
            estado_antes=self._estado_antes or estado,
            estado_depois=estado,
            ferramentas=tuple(self._ferramentas),
            chamadas_llm=tuple(self._detalhe_llm),
            texto_final=self._texto_final,
            saidas_enviadas=self._saidas_enviadas,
            handoff_solicitado=estado.handoff_solicitado,
            motivo_handoff=estado.motivo_handoff,
            eventos=tuple(self._eventos_rodada),
            erro=None if erro is None else f"{type(erro).__name__}: {erro}",
        )

    async def _fechar_rodada(self, erro: Exception | None) -> bool:
        """Garantia e observador do fim da rodada. True se a garantia enviou um texto.

        A garantia nao e acionada quando a resposta foi descartada de proposito (chegou mensagem
        nova do cliente): a proxima rodada responde. O observador sempre recebe o resumo.
        """
        ganchos = self._c._ganchos
        ctx = self._contexto_turno()
        self._objetivo_no_rastro()
        resumo = self._resumo(erro)
        garantiu = False
        if ganchos.garantia is not None and not self._descartada:
            texto: str | None = None
            try:
                texto = await ganchos.garantia(ctx, resumo)
            except Exception:
                log.exception("gancho da garantia de saida falhou")
            if texto:
                motivo = motivo_sem_resposta(resumo)
                garantiu = await self._enviar_garantia(texto)
                if garantiu:
                    await self._evento(
                        EVENTO_SEM_RESPOSTA,
                        {
                            "motivo": motivo,
                            "erro": resumo.erro,
                            "handoff": resumo.motivo_handoff if resumo.handoff_solicitado else None,
                        },
                    )
                    resumo = self._resumo(erro)
        if ganchos.observador is not None:
            try:
                await ganchos.observador(ctx, resumo)
            except Exception:
                log.exception("gancho do observador da rodada falhou")
        return garantiu

    async def _enviar_garantia(self, texto: str) -> bool:
        """Envia o texto da garantia (sem LLM, sem audio). False se o envio falhar."""
        conversa = self._conversa
        try:
            canal = self._c._canais.get(conversa.canal)
            if canal is None:
                raise CanalNaoConfigurado(conversa.canal.value)
            await self._enviar(canal, TipoMensagem.TEXTO, texto, None)
        except Exception:
            log.exception("falha ao enviar o texto da garantia (conversa %s)", conversa.conversa_id)
            return False
        self._texto_final = texto
        try:
            await self._acrescentar([MensagemLLM("assistant", [BlocoTexto(texto)])])
        except Exception:
            log.exception("falha ao gravar o texto da garantia na transcricao")
        return True

    async def _aplicar_estado(self, estado: EstadoAtendimento) -> None:
        if estado == self._estado:
            return
        self._estado = estado
        await self._c._atendimento.salvar(
            self._conversa.loja_id, self._conversa.lead_id, self._estado
        )

    async def _rodar_antes(self) -> tuple[tuple[str, ...], str | None, str | None]:
        """Processadores de entrada, na ordem fixa: as notas, a resposta direta e a mensagem que
        sai antes da resposta do LLM (se houver).

        Um gancho que levanta excecao so vira log. `resposta_direta` encerra a cadeia;
        `forcar_handoff` (o primeiro motivo) marca o handoff e o LLM ainda escreve o aviso.
        Spec 056: um gancho que vem depois de um handoff forcado e quer mandar texto proprio
        (`resposta_direta` ou `mensagem_antes`: a abertura) e ignorado por inteiro, com o estado
        e os eventos: a parada vence.
        """
        notas: list[str] = []
        resposta: str | None = None
        antes: str | None = None
        motivo: str | None = None
        for gancho in self._c._ganchos.antes:
            try:
                r = await gancho(self._contexto_turno(), self._estado)
            except Exception:
                log.exception("gancho de entrada %r falhou", gancho)
                continue
            if motivo is not None and (r.resposta_direta is not None or r.mensagem_antes):
                continue
            await self._aplicar_estado(r.estado)
            notas.extend(r.notas)
            for tipo, payload in r.eventos:
                await self._evento(tipo, payload)
            self._candidatos_antes.extend(r.candidatos)
            if r.forcar_handoff and motivo is None:
                motivo = r.forcar_handoff
            if r.mensagem_antes:
                antes = r.mensagem_antes
            if r.resposta_direta is not None:
                resposta = r.resposta_direta
                break
        if motivo is not None:
            await self._forcar_handoff(motivo)
        return tuple(notas), resposta, antes

    async def _forcar_handoff(self, motivo: str) -> None:
        await self._aplicar_estado(
            replace(self._estado, handoff_solicitado=True, motivo_handoff=motivo)
        )
        await self._evento("handoff", {"motivo": motivo})
        await self._recalcular_etapa()

    async def _processar_saida(self, texto: str) -> str:
        """Processadores de saida, na ordem fixa, sobre o texto final. Falha so vira log."""
        for gancho in self._c._ganchos.depois:
            try:
                saida = await gancho(
                    self._contexto_turno(), self._estado, texto, tuple(self._ferramentas)
                )
            except Exception:
                log.exception("gancho de saida %r falhou", gancho)
                continue
            texto = saida.texto
            if saida.estado is not None:
                await self._aplicar_estado(saida.estado)
            for tipo, payload in saida.eventos:
                await self._evento(tipo, payload)
        return texto

    async def _enviar_imagem(self, midia_url: str) -> None:
        """Imagem ao cliente pelo canal da conversa (usada pelas ferramentas via o contexto)."""
        canal = self._c._canais.get(self._conversa.canal)
        if canal is None:
            raise CanalNaoConfigurado(self._conversa.canal.value)
        await self._enviar(canal, TipoMensagem.IMAGEM, None, midia_url)

    async def _passar_ao_vendedor(self) -> None:
        """Depois de responder ao cliente: se a IA pediu o vendedor (ferramenta ou falha do
        LLM), a conversa passa a "aguardando vendedor" e a IA fica em silencio. O acordo fechado,
        o novo pedido de pessoa depois do retorno e o pedido fora de celular no meio da venda so
        AVISAM o vendedor: a conversa segue com a IA."""
        handoff = self._c._handoff
        if handoff is None:
            return
        await self._avisar_da_visita(handoff)
        if self._estado.handoff_solicitado:
            await self._transferir(handoff)
            return
        await self._avisar_do_pedido_fora(handoff)
        if (
            self._estado.acordo is not None
            and not self._estado.acordo_avisado
            and await self._avisar_sem_transferir(handoff, MOTIVO_ACORDO_FECHADO)
        ):
            await self._aplicar_estado(replace(self._estado, acordo_avisado=True))
        if self._estado.reavisar_vendedor and await self._avisar_sem_transferir(
            handoff, MOTIVO_CLIENTE_PEDIU_DE_NOVO
        ):
            await self._aplicar_estado(replace(self._estado, reavisar_vendedor=False))

    async def _horario_ia(self) -> HorarioIa | None:
        """O horario da IA da loja, lido so quando uma ferramenta precisa (spec 073)."""
        guarda = self._c._guarda
        if guarda is None:
            return None
        return await guarda.horario_da_ia(self._conversa.loja_id)

    async def _avisar_da_visita(self, handoff: CasosHandoff) -> None:
        """Visita marcada, remarcada ou desmarcada nesta rodada (spec 073): avisa o vendedor sem
        transferir e apaga o aviso pendente. Se o aviso falhar, ele fica para a proxima rodada."""
        visita = self._estado.visita
        if (
            visita
            and visita.get("aviso_pendente")
            and await self._avisar_sem_transferir(handoff, MOTIVO_VISITA_MARCADA)
        ):
            await self._aplicar_estado(
                replace(self._estado, visita={**visita, "aviso_pendente": False})
            )

    async def _avisar_do_pedido_fora(self, handoff: CasosHandoff) -> None:
        """Pedido fora de celular no meio da venda (spec 080): avisa o vendedor sem transferir e
        sem chamada ao LLM; o que falhar fica pendente para a proxima rodada."""
        if self._estado.aviso_fora_de_celular and await self._avisar_sem_transferir(
            handoff, MotivoTransferencia.FORA_DE_CELULAR.value, observacoes_llm=False
        ):
            await self._aplicar_estado(replace(self._estado, aviso_fora_de_celular=()))

    async def _transferir(self, handoff: CasosHandoff) -> None:
        motivo = self._estado.motivo_handoff or "solicitado pela IA"
        conversa = self._conversa
        try:
            await handoff.chamar_vendedor(conversa.loja_id, conversa.lead_id, motivo)
        except Exception:
            log.exception("falha ao passar a conversa %s ao vendedor", conversa.conversa_id)
            return
        if self._estado.acordo is not None and not self._estado.acordo_avisado:
            # o resumo da transferencia ja leva o acordo: nao avisa de novo depois da devolucao
            await self._aplicar_estado(replace(self._estado, acordo_avisado=True))
        # o resumo tambem levou os pedidos pendentes; depois da devolucao, um novo pedido avisa
        await self._aplicar_estado(
            replace(self._estado, aviso_fora_de_celular=(), pedidos_fora_de_celular=())
        )

    async def _avisar_sem_transferir(
        self, handoff: CasosHandoff, motivo: str, *, observacoes_llm: bool = True
    ) -> bool:
        conversa = self._conversa
        try:
            if observacoes_llm:
                await handoff.avisar_sem_transferir(conversa.loja_id, conversa.lead_id, motivo)
            else:
                await handoff.avisar_sem_transferir(
                    conversa.loja_id, conversa.lead_id, motivo, observacoes_llm=False
                )
        except Exception:
            log.exception(
                "falha ao avisar o vendedor da conversa %s (%s)", conversa.conversa_id, motivo
            )
            return False
        return True

    def _montar_estado(self, notas: tuple[str, ...], hora: _HoraDoTurno) -> MensagemLLM:
        """Spec 070: a mensagem de estado do turno, montada UMA vez no inicio dele, com o estado e
        o objetivo daquele momento. Nunca vai para a transcricao. O que muda no meio do turno chega
        pelo `objetivo` de cada resultado de ferramenta; o estado nao se repete depois do
        resultado (o modelo o leria como instrucao nova e chamaria a ferramenta de novo)."""
        c, estado = self._c, self._estado
        objetivo = self._objetivo
        assert objetivo is not None
        duvida = cor_em_duvida(estado)
        texto_estado = mensagem_estado(
            estado.ficha,
            hoje=c._hoje(),
            estoque_consultado=estado.estoque_consultado,
            proposta_apresentada=estado.proposta_apresentada,
            desconto_liberado=estado.desconto.liberado > Dinheiro.zero(),
            handoff_solicitado=estado.handoff_solicitado,
            objetivo=texto_do_objetivo(objetivo),
            acordo_fechado=estado.acordo is not None,
            confirmacao_mostrada=estado.confirmacao is not None,
            oferta_no_ar=estado.oferta is not None,
            cor_em_duvida=None if duvida is None else (str(duvida["cor"]), str(duvida["sku"])),
            pedido_confirmado=estado.pedido_confirmado,
            desconto_pedido_antes=estado.desconto_pedido_antes,
            elogio_ja_feito=elogio_ja_feito(estado),
            notas=notas,
            agora=hora.agora,
            situacao=hora.situacao,
            # a abertura enviada neste turno ja cumprimentou (spec 056, EQ-442)
            saudacao=None if self._abertura_enviada else hora.saudacao,
            fatos=fatos_do_estado(estado),
        )
        return MensagemLLM("system", [BlocoTexto(texto_estado)])

    async def _mensagens_do_turno(
        self,
        usuario: MensagemLLM,
        gravadas: list[MensagemLLM],
        depois_da_fala: list[MensagemLLM] | None = None,
    ) -> list[MensagemLLM]:
        """O que o turno acrescenta a transcricao antes de chamar o LLM (ou de responder direto):
        a fala do cliente, o que veio depois dela e, quando o dia mudou, a linha do dia (spec 070).
        A linha vai ANTES da fala; so a 1a mensagem da conversa leva a linha depois dela (a API
        nao garante `system` como 1a mensagem). Marca `dia_marcado` no estado."""
        hoje = self._c._hoje()
        depois = depois_da_fala or []
        if self._estado.dia_marcado == hoje:
            return [usuario, *depois]
        await self._aplicar_estado(replace(self._estado, dia_marcado=hoje))
        linha = MensagemLLM("system", [BlocoTexto(linha_do_dia(hoje))])
        if not gravadas:
            return [usuario, linha, *depois]
        return [linha, usuario, *depois]

    async def _conversar(self, entradas: list[EntradaConversa], ate: CursorEntrada) -> None:
        c, conversa = self._c, self._conversa
        loja_id, lead_id = conversa.loja_id, conversa.lead_id
        self._estado = await c._atendimento.obter(loja_id, lead_id)
        self._estado_antes = self._estado
        perfil = await c._config.obter_perfil(loja_id) or _PERFIL_PADRAO
        self._perfil = perfil
        self._loja_quer_audio = perfil.responder_em_audio
        config_preco = await c._config.obter_preco(loja_id)
        marcas = marcas_do_estoque(await c._config.obter_estoque(loja_id))
        pagamento = await c._config.obter_pagamento(loja_id)
        formas = pagamento.formas
        self._moedas = pagamento.moedas
        self._formas_aceitas = tuple(rotulos_ao_cliente(formas))
        self._voz = await self._ler_voz(loja_id)
        regras = await ler_regras(c._regras, loja_id)  # a cada turno, como a config da loja
        sistema = montar_sistema(
            perfil, config_preco, marcas, formas, voz=self._voz, regras_equipe=regras
        )

        textos, so_falhas_de_audio = await self._textos_das_entradas(entradas)
        self._textos = tuple(textos)
        blocos_texto = [BlocoTexto(t) for t in textos]
        usuario = MensagemLLM("user", await anexar_imagens(entradas, blocos_texto, c._midia))
        if so_falhas_de_audio:
            await self._resposta_direta(usuario, MENSAGEM_PEDIR_TEXTO, ate)
            return
        # a abertura so sai na primeira resposta de verdade (EQ-441): a tabela de mensagens diz se
        # a IA ou o vendedor ja falaram, sem depender do estado
        self._conversa_ja_respondida = await c._conversas.conversa_ja_respondida(
            conversa.conversa_id
        )
        notas, resposta_direta, mensagem_antes = await self._rodar_antes()
        if resposta_direta is not None:
            await self._resposta_direta(usuario, resposta_direta, ate)
            return
        antes_do_llm: list[MensagemLLM] = []
        if mensagem_antes is not None:
            antes_do_llm = await self._enviar_antes(mensagem_antes)
        hora = await self._hora_do_turno(entradas)
        self._decidir()
        self._estado_do_turno = self._montar_estado(notas, hora)
        antigas = await c._transcricao.listar(conversa.conversa_id)
        novas = await self._mensagens_do_turno(usuario, antigas, antes_do_llm)
        await c._transcricao.acrescentar(conversa.conversa_id, novas, consumido_ate=ate)
        self._historico = [*antigas, *novas]
        self._posicao_do_estado = len(self._historico)

        ctx = ContextoFerramentas(
            loja_id=loja_id,
            lead_id=lead_id,
            estoque=c._estoque,
            config=c._config,
            hoje=c._hoje(),
            # o pedido da 1a mensagem (so a abertura a respondeu) tambem e fala dele: modelo e
            # capacidade que ele disse ali provam o aparelho no turno seguinte (spec 069)
            fala_do_cliente="\n".join(
                [*filter(None, [self._estado_antes.pedido_antes_do_nome]), *textos]
            ),
            rodada=self._rodada,
            enviar_imagem=self._enviar_imagem,
            fotos=c._fotos,
            ritmo=self._voz.respostas.ritmo if self._voz is not None else None,
            horario_ia=self._horario_ia,
            interesse_antes=self._estado_antes.ficha.interesse,
        )
        if c._parede is not None:
            # com relogio injetado (testes, eval), as ferramentas comparam horarios com ele
            ctx = replace(ctx, agora=c._parede.agora)
        definicoes = c._catalogo.definicoes()

        for volta in range(c._max_iteracoes):
            try:
                resposta = await self._chamar_llm(sistema, definicoes)
            except ErroLLM as exc:
                if self._rascunho is None:
                    await self._falha_llm(exc)
                    return
                # falha na reescrita (spec 017): segue com o rascunho, pelos ganchos de saida
                log.warning("LLM falhou na reescrita da conversa %s: %r", conversa.conversa_id, exc)
                await self._entregar_rascunho(ate)
                return
            self._chamadas_llm += 1
            self._uso = self._uso + resposta.uso
            if not resposta.chamadas:
                pronta = self._mensagem_pronta
                correcoes: tuple[str, ...] = ()
                if pronta:
                    final = pronta
                else:
                    final, correcoes = _limpar(resposta.texto.strip())
                mensagem = resposta.mensagem_assistente
                if not final and self._rascunho is not None:
                    await self._entregar_rascunho(ate)  # reescrita vazia: vale o rascunho
                    return
                if not final:
                    # sem texto para o cliente: a garantia do fim da rodada responde (aviso da
                    # transferencia ou mensagem padrao) e grava o evento `sem_resposta`
                    await self._registrar_uso()
                    return
                if pronta is None and not self._reescreveu and volta + 1 < c._max_iteracoes:
                    nota = await self._pedir_reescrita(final)
                    if nota is not None:
                        # as correcoes do rascunho so vao ao rastro se ele sair (#323)
                        self._rascunho = (final, mensagem, correcoes)
                        self._reescreveu = True
                        self._historico.extend(
                            [
                                MensagemLLM("assistant", [BlocoTexto(final)]),
                                MensagemLLM("user", [BlocoTexto(nota)]),
                            ]
                        )
                        continue
                self._rascunho = None
                await self._registrar_correcoes(correcoes)
                await self._entregar(final, mensagem, pronta, ate)
                return
            resultados: list[ResultadoFerramenta] = []
            for chamada in resposta.chamadas:
                resultados.append(
                    await self._executar(chamada.id, chamada.nome, chamada.entrada, ctx)
                )
            await self._acrescentar(
                [resposta.mensagem_assistente, MensagemLLM("user", list(resultados))]
            )

        await self._evento("limite_iteracoes", {"max_iteracoes": c._max_iteracoes})
        if self._rascunho is not None:
            # a reescrita chamou ferramenta e as voltas acabaram: vale o rascunho (spec 017)
            await self._entregar_rascunho(ate)
            return
        await self._acrescentar([MensagemLLM("assistant", [BlocoTexto(MENSAGEM_LIMITE)])])
        await self._responder(MENSAGEM_LIMITE)

    async def _registrar_correcoes(self, correcoes: tuple[str, ...]) -> None:
        """Grava `saida_corrigida` de cada correcao de `_limpar` da versao que vai sair."""
        for tipo in correcoes:
            await self._evento("saida_corrigida", {"tipo": tipo})

    async def _entregar_rascunho(self, ate: CursorEntrada) -> None:
        """A reescrita nao serviu (falha do LLM, texto vazio, voltas acabaram): sai o rascunho,
        com as correcoes dele no rastro, pelos ganchos de saida."""
        assert self._rascunho is not None
        rascunho, mensagem, correcoes = self._rascunho
        self._rascunho = None
        await self._registrar_correcoes(correcoes)
        await self._entregar(rascunho, mensagem, None, ate)

    async def _conferir(self, texto: str) -> tuple[list[str], list[str]]:
        """Roda os verificadores sobre o texto final da IA: as notas do que faltou e o id (nome do
        modulo) de quem falhou, na ordem da cadeia. Falha de verificador so vira log. Mensagem
        pronta de ferramenta nunca se confere."""
        if e_mensagem_pronta(texto, self._ferramentas):
            return [], []
        notas: list[str] = []
        faltas: list[str] = []
        for verificador in self._c._ganchos.verificadores:
            try:
                nota = await verificador(
                    self._contexto_turno(), self._estado, texto, tuple(self._ferramentas)
                )
            except Exception:
                log.exception("verificador %r falhou", verificador)
                continue
            if nota:
                notas.append(nota)
                faltas.append(getattr(verificador, "__module__", "").rsplit(".", 1)[-1])
        return notas, faltas

    async def _pedir_reescrita(self, texto: str) -> str | None:
        """Confere o texto final da IA. Se algum verificador falhou, grava `reescrita_pedida` e
        devolve a nota ([Sistema]) para a IA reescrever; None = esta certo."""
        notas, faltas = await self._conferir(texto)
        if not notas:
            return None
        await self._evento("reescrita_pedida", {"faltas": faltas})
        return (
            "[Sistema] Antes de enviar, ajuste a sua resposta: "
            + " Além disso, ".join(notas)
            + ". Reescreva a resposta inteira, no seu tom e mantendo o que já disse. "
            "Não mencione esta nota."
        )

    @staticmethod
    def _faltas_que_saem(faltas: list[str], *, reparado: bool) -> list[str]:
        """Dos verificadores que falharam no texto da IA, os que o texto entregue ainda falha
        (spec 054). Fica de fora quem tem o proprio evento (`objetivo`, `uma_pergunta`:
        `objetivo_nao_cumprido`) e, se o codigo mexeu no texto, quem ele reparou (rede minima dos
        valores e aviso de handoff: o texto que sai nao e o que falhou)."""
        return [
            f
            for f in faltas
            if f not in _COM_EVENTO_PROPRIO and not (reparado and f in _REPARADAS_PELO_CODIGO)
        ]

    async def _entregar(
        self, final: str, mensagem: MensagemLLM, pronta: str | None, ate: CursorEntrada
    ) -> None:
        """Os ganchos de saida sobre o texto final e o envio (ou o descarte, se o cliente
        escreveu de novo)."""
        # a conferencia (spec 054) roda sobre o texto da IA ANTES dos ganchos: a `repeticao.depois`
        # grava a resposta como a ultima enviada e `retorno.falta` le a frase do estado
        faltas = [] if pronta else (await self._conferir(final))[1]
        tratado = await self._processar_saida(final)
        if await self._descartar_se_chegou_mensagem(ate, tratado):
            # o texto nao saiu: o que os ganchos de saida marcaram como dito
            # (`ultima_resposta_ia`, `estimativa_troca_dita`; spec 015) volta ao de antes, e a
            # frase de retorno da IA (so consumida na entrega) fica para a proxima rodada
            antes = self._estado_antes
            if antes is not None:
                restaurado = replace(
                    self._estado,
                    frase_retorno=antes.frase_retorno,
                    ultima_resposta_ia=self._abertura_enviada or antes.ultima_resposta_ia,
                    estimativa_troca_dita=antes.estimativa_troca_dita,
                    # spec 056: o valor nao chegou ao cliente, nao conta como dito
                    valores_ditos=antes.valores_ditos,
                    # o valor nao chegou ao cliente: a pendencia continua (revisao do PR #433)
                    preco_pendente=pendencia_no_descarte(
                        self._contexto_turno(), antes, self._estado, tuple(self._ferramentas)
                    ),
                    oferta_cor_barata_feita=antes.oferta_cor_barata_feita,
                    cor_barata_oferecida=antes.cor_barata_oferecida,
                    capacidade_perguntada=recusa_nao_vista(
                        antes.capacidade_perguntada, self._estado.capacidade_perguntada
                    ),
                )
                cor_nao_chegou = (
                    self._estado.oferta_cor_barata_feita != antes.oferta_cor_barata_feita
                )
                if cor_nao_chegou and self._estado.ficha == antes.ficha:
                    # a cor mais barata derruba a oferta anterior; sem chegar ao cliente, ela volta
                    restaurado = replace(
                        restaurado,
                        oferta=antes.oferta,
                        confirmacao=antes.confirmacao,
                        ficha_desatualizada=antes.ficha_desatualizada,
                    )
                if restaurado != self._estado:
                    await self._aplicar_estado(restaurado)
            await self._registrar_uso()
            return
        faltas = self._faltas_que_saem(faltas, reparado=tratado != final)
        if faltas:
            await self._evento(EVENTO_CONFERENCIA_NAO_CUMPRIDA, {"faltas": faltas})
        if self._estado.frase_retorno:
            # a resposta vai sair: a frase de retorno cumpriu o papel (spec 054)
            await self._aplicar_estado(replace(self._estado, frase_retorno=None))
        perguntada = self._estado.capacidade_perguntada
        if perguntada is not None:
            # a resposta vai sair: o cliente ve a oferta do parecido, ou "aceita outra capacidade?"
            # (spec 078)
            vista = replace(perguntada, refazer=False, outra_perguntada=self._perguntou_outra())
            await self._aplicar_estado(replace(self._estado, capacidade_perguntada=vista))
        if self._estado.pedido_antes_do_nome:
            # a resposta vai sair: o pedido da 1a mensagem (so a abertura a respondeu) foi tratado
            await self._aplicar_estado(replace(self._estado, pedido_antes_do_nome=None))
        # mensagem pronta (fechamento do acordo) ou texto ajustado pelos ganchos de
        # saida: o que o cliente ve e o que fica na transcricao
        registro = (
            MensagemLLM("assistant", [BlocoTexto(tratado)])
            if pronta or tratado != final
            else mensagem
        )
        await self._acrescentar([registro])
        await self._fechar_objetivo(tratado, pronta)
        await self._marcar_perguntas(tratado)
        await self._responder(tratado, inteira=self._resumo_do_pedido(pronta))

    async def _fechar_objetivo(self, texto: str, pronta: str | None) -> None:
        """A resposta vai sair: confere o objetivo final da rodada (spec 052). Se a IA nao o
        cumpriu (mesmo depois da reescrita), o texto sai como esta e o evento
        `objetivo_nao_cumprido` conta. O que o objetivo perguntou (nome, uso) vira marca no
        estado, para nao voltar a ser pedido."""
        objetivo = self._objetivo
        if objetivo is None:
            return
        escolhido: Passo | None = None
        perguntado = objetivo.passo
        if not pronta and not e_mensagem_pronta(texto, self._ferramentas):
            falta = falta_do_objetivo(objetivo, texto, self._textos)
            if falta is not None:
                await self._evento(EVENTO_NAO_CUMPRIDO, {"falta": falta})
            escolhido = assunto_escolhido(objetivo, texto)
            perguntado = passo_perguntado(objetivo, texto)
        self._assunto_escolhido = escolhido
        # spec 067: a IA perguntou uma alternativa; o preferido nao foi perguntado e volta no turno
        # seguinte (nome e uso voltam sozinhos: seguem sem a marca de "perguntado"); o passo de
        # fato perguntado (a alternativa ou o preferido) ganha a marca
        alternativa = escolhido is not None and escolhido is not objetivo.passo
        estado = self._estado
        if perguntado is Passo.NOME and not estado.nome_perguntado:
            await self._aplicar_estado(replace(estado, nome_perguntado=True))
        elif perguntado is Passo.USO and not estado.uso_perguntado:
            await self._aplicar_estado(replace(estado, uso_perguntado=True))
        # o passo que perdeu para o nome (ou o concorrente) fica para o proximo turno; cumprido
        # ou substituido por outro passo, cai (EQ-389)
        adiado = objetivo.adiado
        if alternativa and objetivo.passo not in (Passo.NOME, Passo.USO):
            candidatos = (*self._candidatos_antes, *self._candidatos_ferramentas)
            adiado = Candidato(
                objetivo.passo, origem_do_objetivo(objetivo, candidatos), dict(objetivo.detalhe)
            )
        adiado_no_estado = candidato_para_o_estado(adiado)
        if adiado_no_estado != self._estado.passo_adiado:
            await self._aplicar_estado(replace(self._estado, passo_adiado=adiado_no_estado))

    async def _ler_voz(self, loja_id: UUID) -> PerfilAtendimento | None:
        """O perfil de atendimento em vigor, lido a cada turno; sem ele (ou se a leitura falhar)
        vale o padrao: o estilo da loja nunca derruba a conversa."""
        return await ler_voz(self._c._perfis, loja_id)

    async def _chamar_llm(self, sistema: list[str], definicoes: list[DefinicaoFerramenta]) -> Any:
        """Uma chamada ao LLM; o tempo gasto entra na rodada mesmo quando ela falha."""
        relogio = self._c._relogio
        inicio = relogio.agora() if relogio else None
        gasto: float | None = None
        estado_msg = self._estado_do_turno
        assert estado_msg is not None
        k = self._posicao_do_estado
        # O estado vai so na 1a chamada do turno (nada veio depois das mensagens que o turno gravou
        # antes do LLM) e na reescrita (a escrita final, que nao vira comeco de nada). Nas outras
        # o envio e o historico puro: assim a ultima chamada de um turno com ferramenta e
        # exatamente o comeco do turno seguinte e o cache da OpenAI, que so reaproveita a partir
        # do fim de um envio anterior, volta a valer (EQ-537).
        com_estado = len(self._historico) == k or self._rascunho is not None
        enviadas = (
            [*self._historico[:k], estado_msg, *self._historico[k:]]
            if com_estado
            else list(self._historico)
        )
        try:
            resposta = await self._c._llm.responder(sistema, enviadas, definicoes)
        finally:
            if relogio is not None and inicio is not None:
                gasto = relogio.agora() - inicio
                self._latencia_llm_s += gasto
        uso = resposta.uso
        self._detalhe_llm.append(
            {
                "modelo": uso.modelo,
                "entrada": uso.entrada,
                "saida": uso.saida,
                "cache_leitura": uso.cache_leitura,
                "cache_escrita": uso.cache_escrita,
                "latencia_ms": None if gasto is None else _ms(gasto),
                "estado_lido": (
                    "\n\n".join(b.texto for b in estado_msg.blocos if isinstance(b, BlocoTexto))
                    if com_estado
                    else None
                ),
            }
        )
        return resposta

    async def _descartar_se_chegou_mensagem(self, ate: CursorEntrada, texto: str) -> bool:
        """O cliente escreveu depois do cursor desta rodada? Entao a resposta pronta fica velha.

        Descarta ANTES de enviar ao canal e de gravar a resposta na transcricao, para a proxima
        rodada (ja agendada pela mensagem nova) responder a tudo junto. O que a rodada ja gravou
        permanece: as mensagens do cliente consumidas (a proxima rodada le so as que vieram depois,
        nada se perde nem se duplica) e o estado alterado por ferramentas (a ficha, o kanban e
        o estoque consultado sao idempotentes, entao reaplicar nao faz mal e repetir a ferramenta
        e inofensivo); so o texto e jogado fora. Nao descarta se a IA pediu o vendedor (o cliente
        precisa do aviso, pois a IA fica em silencio depois) nem alem do limite de descartes
        seguidos por conversa.
        """
        c, conversa = self._c, self._conversa
        if self._estado.handoff_solicitado:
            return False
        if self._estado.acordo is not None and not self._estado.acordo_avisado:
            return False  # acordo fechado agora: o cliente precisa da mensagem de fechamento
        novas = await c._conversas.entradas_novas(conversa.conversa_id, ate)
        if not novas:
            return False
        seguidos = await c._descartes.atual(conversa.conversa_id)
        if seguidos >= c._max_descartes:
            log.info(
                "conversa %s: %s descartes seguidos, enviando a resposta mesmo assim",
                conversa.conversa_id,
                seguidos,
            )
            return False
        await self._esquecer_ficha_nao_vista()
        self._descartada = True
        seguidos = await c._descartes.registrar(conversa.conversa_id)
        log.info(
            "conversa %s: resposta descartada, chegaram %s mensagem(ns) do cliente (%s/%s)",
            conversa.conversa_id,
            len(novas),
            seguidos,
            c._max_descartes,
        )
        await self._evento(
            "resposta_descartada",
            {
                "mensagens_novas": len(novas),
                "descartes_seguidos": seguidos,
                "max_descartes": c._max_descartes,
                "texto": texto,
            },
        )
        return True

    async def _esquecer_ficha_nao_vista(self) -> None:
        """A resposta foi descartada: a ficha mostrada (ou a oferta feita, spec 077) nesta rodada
        nao chegou ao cliente.

        Sem isso, um "sim" que ele mandou antes de ve-la valeria como confirmacao ou aceite.
        """
        visto = self._estado
        if (visto.confirmacao or {}).get("rodada") == self._rodada:
            visto = replace(visto, confirmacao=None, pedido_confirmado=False)
        if (visto.oferta or {}).get("rodada") == self._rodada:
            visto = replace(visto, oferta=None)
        if visto is self._estado:
            return
        self._estado = visto
        await self._c._atendimento.salvar(
            self._conversa.loja_id, self._conversa.lead_id, self._estado
        )

    async def _textos_das_entradas(self, entradas: list[EntradaConversa]) -> tuple[list[str], bool]:
        """Texto de cada entrada (audio transcrito aqui) e se TODAS foram audios sem transcricao."""
        if self._c._transcrever_audio is None:
            return [_texto_da_entrada(e) for e in entradas], False
        textos: list[str] = []
        so_falhas = True
        for e in entradas:
            if e.tipo is not TipoMensagem.AUDIO:
                textos.append(_texto_da_entrada(e))
                so_falhas = False
                continue
            transcrito = await self._transcrever(e)
            if transcrito is None:
                textos.append(
                    f"{_AUDIO_SEM_TRANSCRICAO} {e.texto}" if e.texto else _AUDIO_SEM_TRANSCRICAO
                )
                so_falhas = so_falhas and not e.texto
            else:
                textos.append(f"{PREFIXO_AUDIO_TRANSCRITO} {transcrito}")
                if e.texto:
                    textos[-1] += f" {e.texto}"
                so_falhas = False
        return textos, so_falhas

    async def _transcrever(self, entrada: EntradaConversa) -> str | None:
        """Texto do audio (ja salvo ou transcrito agora e gravado na mensagem); None se falhar."""
        c = self._c
        if entrada.transcricao:
            return entrada.transcricao
        try:
            if not entrada.midia_url or c._transcrever_audio is None:
                raise FalhaTranscricao("audio sem midia")
            texto = await c._transcrever_audio(entrada.midia_url)
        except Exception as exc:  # STT/armazenamento nunca derrubam a conversa
            if isinstance(exc, FalhaTranscricao):
                log.warning("sem transcricao do audio %s: %s", entrada.id, exc)
            else:
                log.exception("erro inesperado transcrevendo o audio %s", entrada.id)
            await self._evento(
                "stt_falha", {"mensagem_id": str(entrada.id), "erro": type(exc).__name__}
            )
            return None
        # cartao ditado no audio: o mascaramento da entrada (#99) so ve o texto da mensagem
        texto = mascarar_cartao(texto)
        await c._conversas.salvar_transcricao(entrada.id, texto)
        return texto

    async def _resposta_direta(self, usuario: MensagemLLM, texto: str, ate: CursorEntrada) -> None:
        """O codigo responde sem LLM (audio sem transcricao, resposta direta de um gancho)."""
        texto = sem_emoji_se_proibido(texto, self._voz)
        gravadas = await self._c._transcricao.listar(self._conversa.conversa_id)
        fala = await self._mensagens_do_turno(usuario, gravadas)
        await self._c._transcricao.acrescentar(
            self._conversa.conversa_id,
            [*fala, MensagemLLM("assistant", [BlocoTexto(texto)])],
            consumido_ate=ate,
        )
        await self._responder(texto)

    async def _enviar_antes(self, texto: str) -> list[MensagemLLM]:
        """Spec 056: a mensagem que o codigo manda antes da resposta do LLM (a abertura com o nome
        conhecido), inteira e pelo mesmo caminho da resposta direta (canal, sem emoji se o perfil
        proibe). Devolve a fala da IA para a transcricao, que vai depois da fala do cliente. Nao
        fecha a rodada: o LLM ainda responde, e a abertura nao conta como a resposta final."""
        texto = sem_emoji_se_proibido(texto, self._voz)
        canal = self._c._canais.get(self._conversa.canal)
        if canal is None:
            raise CanalNaoConfigurado(self._conversa.canal.value)
        if not await self._enviar_audio(canal, texto):
            await self._enviar_texto(canal, texto, inteira=True)
        self._abertura_enviada = texto
        return [MensagemLLM("assistant", [BlocoTexto(texto)])]

    async def _marcar_perguntas(self, resposta: str) -> None:
        """Grava o que a resposta perguntou: a resposta do cliente vale como prova desses campos
        (`domain/evidencia`). Uma resposta que fala de troca tambem marca `troca_perguntada`
        (fixo): um "nao" curto do cliente vale como sem troca."""
        estado = self._estado
        assuntos = tuple(a.value for a in Assunto if a in assuntos_perguntados(resposta))
        novo = replace(
            estado,
            assuntos_perguntados=assuntos,
            # spec 010: o turno seguinte confere se o cliente respondeu (substitui a anterior)
            perguntas_anteriores=tuple(a.value for a in assuntos_da_resposta(resposta)),
        )
        if (
            not estado.troca_perguntada
            and estado.ficha.tem_troca is None
            and "troca" in resposta.lower()
        ):
            novo = replace(novo, troca_perguntada=True)
        if novo == estado:
            return
        self._estado = novo
        await self._c._atendimento.salvar(
            self._conversa.loja_id, self._conversa.lead_id, self._estado
        )

    async def _acrescentar(self, mensagens: list[MensagemLLM]) -> None:
        await self._c._transcricao.acrescentar(self._conversa.conversa_id, mensagens)
        self._historico.extend(mensagens)

    async def _executar(
        self, id_: str, nome: str, entrada: dict[str, Any], ctx: ContextoFerramentas
    ) -> ResultadoFerramenta:
        c = self._c
        chave = (nome, json.dumps(entrada, sort_keys=True, ensure_ascii=False, default=str))
        if self._feitas.get(chave) == self._estado:
            return self._chamada_repetida(id_, nome, entrada, chave)
        inicio = c._relogio.agora() if c._relogio else None
        try:
            res = await c._catalogo.executar(nome, entrada, self._estado, ctx)
        except Exception:
            log.exception("ferramenta %s falhou", nome)
            self._anotar_ferramenta(nome, entrada, {"erro": _ERRO_FERRAMENTA}, True, inicio)
            await self._evento(
                "ferramenta_erro",
                {
                    "nome": nome,
                    "entrada": entrada,
                    "traceback": traceback.format_exc()[-_TRACEBACK_MAX:],
                },
            )
            await self._evento(
                "ferramenta",
                {
                    "nome": nome,
                    "entrada": entrada,
                    "resultado_resumido": json.dumps(
                        {"erro": _ERRO_FERRAMENTA}, ensure_ascii=False
                    ),
                    "erro": True,
                },
            )
            return ResultadoFerramenta(id_, json.dumps({"erro": _ERRO_FERRAMENTA}), True)
        self._anotar_ferramenta(nome, entrada, res.conteudo, res.erro, inicio)
        for ev in res.eventos:
            await self._evento(
                str(ev.get("tipo", "ferramenta")), {k: v for k, v in ev.items() if k != "tipo"}
            )
        orcamento = self._estado.ficha.orcamento_max
        if res.estado != self._estado:
            self._estado = res.estado
            await c._atendimento.salvar(
                self._conversa.loja_id, self._conversa.lead_id, self._estado
            )
        await self._recalcular_etapa()
        if res.passo is not None:
            self._candidatos_ferramentas.append(res.passo)
        velha = None
        if self._estado.ficha.orcamento_max != orcamento:
            velha = await self._refazer_a_oferta_da_recusa()
        parou = candidato_da_ferramenta(nome, erro=res.erro, resultado=res.conteudo)
        if parou is not None:
            self._candidatos_ferramentas.append(parou)
        pronta = res.conteudo.get("mensagem_ao_cliente") if not res.erro else None
        if isinstance(pronta, str) and pronta.strip():
            self._mensagem_pronta = pronta
        elif nome in _FERRAMENTAS_DA_FICHA and not res.erro:
            self._mensagem_pronta = None  # a ficha antiga da rodada ficou velha (ex.: vendedor)
        # spec 052: o objetivo recalculado e o unico pedido de pergunta que volta ao LLM
        # spec 065: a `frase_reserva` (em qualquer nivel) fica so com os ganchos
        # (`self._ferramentas`), nunca vai a IA; spec 077: nem o tamanho do desconto
        conteudo = sem_tamanho_do_desconto(
            sem_frase_reserva({k: v for k, v in res.conteudo.items() if k != "proxima_pergunta"})
        )
        if velha is not None:  # a nota do inicio do turno ainda manda oferecer esse aparelho
            conteudo["oferta_refeita"] = (
                f"O {velha} não cabe no orçamento que o cliente disse: não o ofereça."
            )
        conteudo["objetivo"] = texto_do_objetivo(self._decidir())
        if not res.erro:
            self._feitas[chave] = self._estado
        return ResultadoFerramenta(id_, json.dumps(conteudo, ensure_ascii=False), res.erro)

    def _perguntou_outra(self) -> bool:
        """O objetivo da resposta e "voce aceita outra capacidade?" (spec 078)."""
        o = self._objetivo
        return (
            o is not None
            and o.passo is Passo.CAPACIDADE
            and bool(o.detalhe.get("recusada") and o.detalhe.get("pedida"))
        )

    async def _refazer_a_oferta_da_recusa(self) -> str | None:
        """O orcamento entrou depois de o gancho escolher o aparelho parecido (spec 078): a oferta e
        refeita dentro dele e a antiga sai dos candidatos. Devolve o aparelho que nao vale mais."""

        def _da_recusa(cs: list[Candidato]) -> bool:
            return any(x.origem == ORIGEM_DA_RECUSA for x in cs)

        if self._estado_antes is None or not _da_recusa(self._candidatos_antes):
            return None
        antiga = self._estado.capacidade_perguntada
        try:
            r = await refazer_a_oferta(self._contexto_turno(), self._estado_antes, self._estado)
        except Exception:
            log.exception("a oferta do parecido nao foi refeita")
            return None
        for lista in (self._candidatos_antes, self._candidatos_ferramentas):
            lista[:] = [x for x in lista if x.origem != ORIGEM_DA_RECUSA]
        self._candidatos_antes.extend(r.candidatos)
        await self._aplicar_estado(r.estado)
        nova = r.estado.capacidade_perguntada
        oferecido = None if antiga is None else antiga.oferecido
        return oferecido if nova is not None and nova.oferecido != oferecido else None

    def _chamada_repetida(
        self, id_: str, nome: str, entrada: dict[str, Any], chave: tuple[str, str]
    ) -> ResultadoFerramenta:
        """Mesma ferramenta, mesma entrada e estado igual ao de depois da execucao anterior: nao
        roda de novo (spec 071, EQ-548). Nao e erro: a IA ja tem o resultado acima."""
        conteudo = {
            "status": "repetida",
            "mensagem": _MENSAGEM_REPETIDA,
            "objetivo": texto_do_objetivo(self._decidir()),
        }
        self._anotar_ferramenta(nome, entrada, conteudo, False, None, repetida=True)
        return ResultadoFerramenta(id_, json.dumps(conteudo, ensure_ascii=False), False)

    def _anotar_ferramenta(
        self,
        nome: str,
        entrada: dict[str, Any],
        saida: dict[str, Any],
        erro: bool,
        inicio: float | None,
        *,
        repetida: bool = False,
    ) -> None:
        relogio = self._c._relogio
        gasto = relogio.agora() - inicio if relogio is not None and inicio is not None else None
        anotacao: dict[str, Any] = {
            "nome": nome,
            "entrada": entrada,
            "saida": saida,
            "erro": erro,
            "latencia_ms": None if gasto is None else _ms(gasto),
        }
        if repetida:
            anotacao["repetida"] = True
        self._ferramentas.append(anotacao)

    async def _recalcular_etapa(self) -> None:
        nova, mudou = atualizar_etapa(self._etapa, fatos_do_lead(self._estado), Ator.IA)
        if mudou is None:
            return
        self._etapa = nova
        await self._c._conversas.atualizar_etapa(self._conversa.lead_id, nova)
        await self._evento(
            "etapa_mudou",
            {
                "de": mudou.de.value,
                "para": mudou.para.value,
                "ator": mudou.ator.value,
                "motivo": mudou.motivo,
            },
        )
        await publicar_sem_falhar(
            self._c._painel,
            self._conversa.loja_id,
            EventoEtapaMudou(
                lead_id=self._conversa.lead_id,
                de=mudou.de,
                para=mudou.para,
                ator=mudou.ator.value,
                motivo=mudou.motivo,
                em=datetime.now(UTC),
            ),
        )

    async def _falha_llm(self, exc: ErroLLM) -> None:
        log.error("LLM indisponivel na conversa %s: %r", self._conversa.conversa_id, exc)
        c = self._c
        self._estado = replace(self._estado, handoff_solicitado=True, motivo_handoff="falha_llm")
        await c._atendimento.salvar(self._conversa.loja_id, self._conversa.lead_id, self._estado)
        await self._evento("erro_llm", _payload_erro_llm(exc))
        await self._evento("handoff", {"motivo": "falha_llm", "erro": type(exc).__name__})
        await self._recalcular_etapa()
        espera = sem_emoji_se_proibido(MENSAGEM_ESPERA, self._voz)
        await self._acrescentar([MensagemLLM("assistant", [BlocoTexto(espera)])])
        await self._responder(espera)

    def _resumo_do_pedido(self, pronta: str | None) -> bool:
        """A resposta desta rodada e texto montado pelo codigo (ficha do pedido, proposta,
        fechamento) ou a rodada mostrou a ficha de confirmacao: sai inteira, nunca em partes."""
        confirmacao = self._estado.confirmacao
        ficha_agora = confirmacao is not None and confirmacao.get("rodada") == self._rodada
        return bool(pronta) or ficha_agora

    async def _responder(self, texto: str, *, inteira: bool = False) -> None:
        c, conversa = self._c, self._conversa
        canal = c._canais.get(conversa.canal)
        if canal is None:
            raise CanalNaoConfigurado(conversa.canal.value)
        self._texto_final = texto
        if not await self._enviar_audio(canal, texto):
            await self._enviar_texto(canal, texto, inteira=inteira)
        enviada_em = self._agora_parede()
        duracao_rodada = self._duracao_da_rodada()
        await c._descartes.zerar(conversa.conversa_id)
        await self._registrar_uso(duracao_rodada, enviada_em)

    async def _enviar_texto(self, canal: CanalPort, texto: str, *, inteira: bool) -> None:
        """O texto em ate 3 mensagens (ou inteiro), em ordem: entre uma parte e outra, "digitando"
        (se o canal tiver) e a pausa. Falha numa parte interrompe as seguintes (a excecao sobe)."""
        limite = self._c._parte_limite
        partes = (texto,) if inteira or limite is None else quebrar_mensagem(texto, limite=limite)
        for i, parte in enumerate(partes):
            if i:
                await self._pausar_digitando(canal)
            await self._enviar(canal, TipoMensagem.TEXTO, parte, None)

    async def _pausar_digitando(self, canal: CanalPort) -> None:
        c, conversa = self._c, self._conversa
        if isinstance(canal, CanalComDigitando):
            try:
                await canal.digitando(conversa.loja_id, conversa.contato, c._pausa_s)
            except Exception:
                log.warning("falha no indicador de digitando (conversa %s)", conversa.conversa_id)
        if c._relogio is not None and c._pausa_s > 0:
            await c._relogio.dormir(c._pausa_s)

    def _agora_parede(self) -> datetime | None:
        parede = self._c._parede
        return parede.agora() if parede else None

    def _calcular_tempo_fila(self, ultima_entrada_em: datetime) -> float | None:
        """Quanto a rodada atrasou depois de a janela vencer (fila do worker); nunca negativo."""
        agora = self._agora_parede()
        if self._c._janela_s is None or agora is None:
            return None
        previsto = ultima_entrada_em + timedelta(seconds=self._c._janela_s)
        return max(0.0, (agora - previsto).total_seconds())

    def _duracao_da_rodada(self) -> float | None:
        relogio = self._c._relogio
        if relogio is None or self._inicio_rodada is None:
            return None
        return relogio.agora() - self._inicio_rodada

    async def _registrar_uso(
        self, duracao_rodada: float | None = None, enviada_em: datetime | None = None
    ) -> None:
        """`llm_uso` da rodada. Sem `enviada_em` (resposta descartada) nao ha tempo de resposta."""
        if not self._chamadas_llm:
            return
        payload: dict[str, Any] = {
            "modelo": self._uso.modelo,
            "entrada": self._uso.entrada,
            "saida": self._uso.saida,
            "cache_leitura": self._uso.cache_leitura,
            "cache_escrita": self._uso.cache_escrita,
            "chamadas": self._chamadas_llm,
        }
        if self._c._relogio is not None and self._inicio_rodada is not None:
            if duracao_rodada is None:
                duracao_rodada = self._duracao_da_rodada()
            payload["latencia_llm_ms"] = _ms(self._latencia_llm_s)
            payload["latencia_rodada_ms"] = _ms(duracao_rodada or 0.0)
        if self._tempo_fila_s is not None:
            payload["tempo_fila_ms"] = _ms(self._tempo_fila_s)
        if enviada_em is not None and self._primeira_entrada_em is not None:
            espera = (enviada_em - self._primeira_entrada_em).total_seconds()
            payload["tempo_resposta_ms"] = _ms(espera)
        await self._evento("llm_uso", payload)

    async def _enviar_audio(self, canal: CanalPort, texto: str) -> bool:
        """Resposta em nota de voz, no lugar do texto. `False` (manda o texto) se nao der."""
        gerar = self._c._audio_saida
        if gerar is None or not deve_responder_em_audio(
            ultima_entrada_foi_audio=self._ultima_foi_audio,
            loja_ligada=self._loja_quer_audio,
            tts_disponivel=True,  # `gerar` existe: o TTS esta configurado
        ):
            return False
        midia_url = await gerar(texto)
        if midia_url is None:
            return False
        try:
            await self._enviar(canal, TipoMensagem.AUDIO, None, midia_url)
        except Exception:
            log.exception(
                "falha ao enviar a resposta em audio da conversa %s", self._conversa.conversa_id
            )
            return False
        return True

    async def _enviar(
        self, canal: CanalPort, tipo: TipoMensagem, texto: str | None, midia_url: str | None
    ) -> None:
        c, conversa = self._c, self._conversa
        saida = MensagemSaida(
            loja_id=conversa.loja_id,
            canal=conversa.canal,
            destinatario=conversa.contato,
            tipo=tipo,
            texto=texto,
            midia_url=midia_url,
            # a versao do mesmo perfil que montou o prompt deste turno (prova da frase)
            perfil_versao_id=self._voz.versao_id if self._voz is not None else None,
        )
        await canal.enviar(saida)
        await c._conversas.registrar_saida(conversa.conversa_id, saida)
        self._saidas_enviadas += 1
        await publicar_sem_falhar(
            c._painel,
            conversa.loja_id,
            EventoMensagemNova(
                lead_id=conversa.lead_id,
                conversa_id=conversa.conversa_id,
                autor="ia",
                direcao="saida",
                tipo=saida.tipo.value,
                texto=saida.texto,
                midia_url=saida.midia_url,
                em=datetime.now(UTC),
            ),
        )


__all__ = [
    "MENSAGEM_ESPERA",
    "MENSAGEM_LIMITE",
    "MENSAGEM_PEDIR_TEXTO",
    "PREFIXO_AUDIO_TRANSCRITO",
    "TURNO_TIMEOUT_S",
    "CanalNaoConfigurado",
    "ProcessarConversa",
    "TurnoEstourou",
]


def _limpar(texto: str) -> tuple[str, tuple[str, ...]]:
    """`sem_repeticao` sobre o texto da IA; devolve o texto que sai e os tipos de `saida_corrigida`
    (spec 017), gravados so se esta versao sair (#323).

    Spec 052: a pergunta a mais nao e mais cortada aqui; o verificador `uma_pergunta` pede a
    reescrita e, se ela nao resolver, o turno grava `objetivo_nao_cumprido`."""
    sem_repetir = sem_repeticao(texto)
    return sem_repetir, ("linha_repetida",) if sem_repetir != texto else ()
