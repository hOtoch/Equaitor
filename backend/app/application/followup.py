"""Follow-up automatico: acha os leads parados, decide (dominio) e manda UMA mensagem.

O CODIGO decide quem recebe e quando (`domain.followup.decidir_followup` para o remarketing de
quem parou de responder, `decidir_recontato` para o recontato combinado com o cliente); o LLM so
redige o texto, a partir da ficha e das ultimas mensagens, e o codigo descarta qualquer texto com
valor. Cada tentativa vira um evento `followup` e cada recontato um evento `recontato` (gravados
ANTES do envio: na duvida, prefere nao repetir a mensagem ao cliente).
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Protocol
from uuid import UUID

from app.application.agendamento import TravaConversa
from app.application.agente.conversa_portas import DONO_IA
from app.application.agente.emoji_saida import (
    ler_voz,
    perfil_proibe_emoji,
    sem_emoji_se_proibido,
)
from app.application.agente.estado import EstadoAtendimento, fatos_do_estado
from app.application.agente.prompt import montar_sistema, resumo_do_que_sabemos
from app.application.agente.regras_equipe import LeitorRegrasEquipe, ler_regras
from app.application.agente.repositorio import RepositorioAtendimento
from app.application.agente.transcricao import RepositorioTranscricao
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.modelos import (
    ErroCampo,
    ErrosDeValidacao,
    LojaNaoEncontrada,
    PerfilLoja,
)
from app.application.config.portas import RepositorioLojas
from app.application.llm import BlocoImagem, BlocoTexto, ErroLLM, LLMPort, MensagemLLM
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.domain.followup import (
    ETAPA_ENCERRAMENTO,
    ETAPA_PREOCUPACAO,
    ETAPA_REABORDAGEM,
    ETAPAS_COM_FOLLOWUP,
    RECONTATO_PARADO_MIN_HORAS,
    ConfigFollowup,
    ConfigFollowupInvalida,
    FatosFollowup,
    decidir_followup,
    decidir_recontato,
    etapa_da_sequencia,
    texto_tem_valor,
)
from app.domain.kanban import Etapa
from app.domain.memoria import linhas_sobre_o_cliente
from app.domain.perfil_atendimento import PerfilAtendimento

log = logging.getLogger(__name__)

TIPO_EVENTO_FOLLOWUP = "followup"
TIPO_EVENTO_RECONTATO = "recontato"
_PERFIL_PADRAO = PerfilLoja("nossa loja", "simpático e objetivo", "", {}, "")
_ULTIMAS_MENSAGENS = 6
_TRAVA_TTL_S = 120.0


@dataclass(frozen=True, slots=True)
class CandidatoFollowup:
    """Lead da IA com a conversa parada (o repositorio ja resume o historico dele)."""

    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    canal: Canal
    contato: str
    etapa: Etapa
    dono: str
    ultima_mensagem_em: datetime
    ultima_mensagem_do_cliente: bool
    tentativas: int
    """Follow-ups enviados depois da ultima mensagem do cliente."""
    ultimo_followup_em: datetime | None
    data_retorno: date | None = None
    """Recontato combinado com o cliente (estado do atendimento)."""
    data_prevista_compra: date | None = None
    """Data prevista da compra (ficha)."""
    ultimo_recontato_em: datetime | None = None

    def fatos(self) -> FatosFollowup:
        return FatosFollowup(
            etapa=self.etapa,
            dono_e_ia=self.dono == DONO_IA,
            ultima_mensagem_em=self.ultima_mensagem_em,
            ultima_mensagem_do_cliente=self.ultima_mensagem_do_cliente,
            tentativas=self.tentativas,
            ultimo_followup_em=self.ultimo_followup_em,
            data_retorno=self.data_retorno,
            data_prevista_compra=self.data_prevista_compra,
            ultimo_recontato_em=self.ultimo_recontato_em,
        )


# --- portas -----------------------------------------------------------------------------------


class RepositorioConfigFollowup(Protocol):
    async def obter(self, loja_id: UUID) -> ConfigFollowup:
        """Ultima gravacao; `ConfigFollowup.padrao()` (desligada) se a loja nunca configurou."""
        ...

    async def salvar(self, loja_id: UUID, config: ConfigFollowup) -> None: ...

    async def lojas_com_followup_ligado(self) -> list[UUID]: ...


class RepositorioFollowup(Protocol):
    async def listar_candidatos(
        self, loja_id: UUID, etapas: list[Etapa], parado_antes_de: datetime
    ) -> list[CandidatoFollowup]:
        """Leads (de qualquer dono) nas `etapas` com conversa cuja ultima mensagem e anterior a
        `parado_antes_de` (corte grosseiro; a decisao fina e do dominio)."""
        ...


class RegistroTentativas(Protocol):
    async def registrar(
        self, loja_id: UUID, lead_id: UUID, *, tentativa: int, etapa: Etapa, em: datetime
    ) -> None:
        """Grava o evento `followup` com o instante `em`."""
        ...

    async def registrar_recontato(
        self, loja_id: UUID, lead_id: UUID, *, data_retorno: date | None, em: datetime
    ) -> None:
        """Grava o evento `recontato` (nao conta como tentativa da sequencia)."""
        ...


class RegistroSaida(Protocol):
    async def registrar_saida(self, conversa_id: UUID, msg: MensagemSaida) -> None: ...


class RedatorFollowup(Protocol):
    async def redigir(
        self, candidato: CandidatoFollowup, *, tentativa: int, max_tentativas: int
    ) -> str | None:
        """Texto da mensagem, ou None se nao for possivel redigir agora."""
        ...

    async def redigir_recontato(self, candidato: CandidatoFollowup) -> str | None:
        """Texto do recontato combinado (sem valores), ou None se nao for possivel agora."""
        ...

    async def redigir_retomada(self, candidato: CandidatoFollowup) -> str | None:
        """Texto que retoma o assunto com o cliente calado depois do aviso do vendedor ocupado
        (retorno da IA, opcao B), ou None se nao for possivel agora."""
        ...


class GerarAudio(Protocol):
    async def __call__(self, texto: str) -> str | None:
        """URL publica da nota de voz, ou None (segue so com o texto)."""
        ...


# --- configuracao (painel) --------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class EntradaFollowup:
    ligado: bool
    horas_por_etapa: Mapping[str, int]
    max_tentativas: int
    intervalo_horas: int
    hora_inicio: time
    hora_fim: time
    max_dias_parado: int
    textos_etapas: Mapping[str, str] | None = None
    recontato_antecedencia_dias: int = 2
    retorno_ia_minutos: int | None = 5
    retorno_apos_fala_vendedor: bool = True
    retorno_cliente_calado: bool = True
    retorno_calado_minutos: int = 15


class ConfigurarFollowup:
    def __init__(self, lojas: RepositorioLojas, repo: RepositorioConfigFollowup) -> None:
        self._lojas = lojas
        self._repo = repo

    async def obter(self, loja_id: UUID) -> ConfigFollowup:
        await self._loja(loja_id)
        return await self._repo.obter(loja_id)

    async def atualizar(self, loja_id: UUID, entrada: EntradaFollowup) -> ConfigFollowup:
        await self._loja(loja_id)
        config = _montar_config(entrada)
        await self._repo.salvar(loja_id, config)
        return config

    async def _loja(self, loja_id: UUID) -> None:
        if not await self._lojas.existe(loja_id):
            raise LojaNaoEncontrada(loja_id)


def _montar_config(entrada: EntradaFollowup) -> ConfigFollowup:
    etapas: dict[Etapa, int] = {}
    erros: list[ErroCampo] = []
    validas = {e.value: e for e in ETAPAS_COM_FOLLOWUP}
    for nome, horas in entrada.horas_por_etapa.items():
        etapa = validas.get(nome)
        if etapa is None:
            erros.append(ErroCampo(f"horas_por_etapa.{nome}", "Etapa sem follow-up da IA."))
        else:
            etapas[etapa] = horas
    if erros:
        raise ErrosDeValidacao(erros)
    try:
        return ConfigFollowup(
            ligado=entrada.ligado,
            horas_por_etapa=etapas,
            max_tentativas=entrada.max_tentativas,
            intervalo_horas=entrada.intervalo_horas,
            hora_inicio=entrada.hora_inicio,
            hora_fim=entrada.hora_fim,
            max_dias_parado=entrada.max_dias_parado,
            textos_etapas=entrada.textos_etapas,
            recontato_antecedencia_dias=entrada.recontato_antecedencia_dias,
            retorno_ia_minutos=entrada.retorno_ia_minutos,
            retorno_apos_fala_vendedor=entrada.retorno_apos_fala_vendedor,
            retorno_cliente_calado=entrada.retorno_cliente_calado,
            retorno_calado_minutos=entrada.retorno_calado_minutos,
        )
    except ConfigFollowupInvalida as exc:
        raise ErrosDeValidacao([ErroCampo(exc.campo, exc.mensagem)]) from exc


# --- redacao pelo LLM -------------------------------------------------------------------------


_SEM_VALORES = (
    "Não invente nem cite preços, valores, parcelas, descontos, prazos ou disponibilidade."
)

_EMOJI_NA_REABORDAGEM = "pode usar UM emoji de positivo (como 👍 ou 🙂)"
_SEM_EMOJI_NA_REABORDAGEM = "não use emoji"

_OBJETIVOS: dict[str, str] = {
    ETAPA_REABORDAGEM: (
        "Faça uma reabordagem leve e simpática, retomando de onde parou; {emoji}. "
        "Termine com uma pergunta simples."
    ),
    ETAPA_PREOCUPACAO: (
        "Mostre preocupação genuína, sem cobrar: pergunte com cuidado se aconteceu alguma coisa "
        "e diga que está por aqui para ajudar."
    ),
    ETAPA_ENCERRAMENTO: (
        "Escreva uma mensagem de encerramento: avise com gentileza que não vai insistir mais, "
        "agradeça a conversa e deixe a porta aberta para quando ele quiser retomar."
    ),
}


def _instrucao(
    tentativa: int, max_tentativas: int, horas_parado: int, *, sem_emoji: bool = False
) -> str:
    """`sem_emoji`: o perfil da loja diz "emojis: nenhum"; a reabordagem nao sugere emoji."""
    etapa = etapa_da_sequencia(tentativa, max_tentativas)
    ultima = (
        " Esta é a ÚLTIMA tentativa: não insista depois dela."
        if tentativa >= max_tentativas
        else ""
    )
    objetivo = _OBJETIVOS[etapa].format(
        emoji=_SEM_EMOJI_NA_REABORDAGEM if sem_emoji else _EMOJI_NA_REABORDAGEM
    )
    return (
        f"O cliente parou de responder há cerca de {horas_parado} h. Escreva UMA mensagem curta "
        f"(no máximo 2 frases), no tom da loja, usando o que já sabemos dele. {objetivo} "
        f"{_SEM_VALORES} Não pressione nem repita o que já foi dito. Esta é a tentativa "
        f"{tentativa} de {max_tentativas}.{ultima} Responda SOMENTE com o texto da mensagem "
        "para o cliente."
    )


def _instrucao_recontato(*, sem_emoji: bool = False) -> str:
    return (
        "Chegou a data em que ficou combinado falar de novo com o cliente. Escreva UMA mensagem "
        "curta (no máximo 2 frases), no tom da loja: lembre o aparelho que ele queria, diga que "
        "é a data que combinamos e ofereça atualizar a proposta (disponibilidade e câmbio podem "
        f"ter mudado). {_SEM_VALORES} Termine perguntando se quer que você atualize. "
        f"{'Não use emoji. ' if sem_emoji else ''}"
        "Responda SOMENTE com o texto da mensagem para o cliente."
    )


def _instrucao_retomada(*, sem_emoji: bool = False) -> str:
    return (
        "O cliente falou com a IA, foi passado ao vendedor e não escreveu mais; a IA voltou a "
        "atender e já avisou que o vendedor está ocupado. Escreva UMA mensagem curta (no máximo "
        "2 frases), no tom da loja, retomando de onde a conversa parou, com uma pergunta simples "
        "que ajude a seguir. Não invente pedido novo, não repita o aviso do vendedor ocupado e "
        f"não se apresente de novo. {_SEM_VALORES} "
        f"{'Não use emoji. ' if sem_emoji else ''}"
        "Responda SOMENTE com o texto da mensagem para o cliente."
    )


def _texto_das_mensagens(historico: list[MensagemLLM]) -> list[str]:
    linhas: list[str] = []
    for m in historico:
        if m.papel not in ("user", "assistant"):
            continue
        partes = [
            b.texto if isinstance(b, BlocoTexto) else "[imagem]"
            for b in m.blocos
            if isinstance(b, BlocoTexto | BlocoImagem)
        ]
        if partes:
            quem = "Cliente" if m.papel == "user" else "Você"
            linhas.append(f"{quem}: {' '.join(partes)}")
    return linhas[-_ULTIMAS_MENSAGENS:]


def _sobre_o_cliente(estado: EstadoAtendimento) -> list[str]:
    """O bloco "SOBRE O CLIENTE" do contexto (spec 075); vazio sem fatos nem uso.

    Sem o orcamento: o follow-up nao cita valor (`texto_tem_valor` descartaria o texto).
    """
    linhas = linhas_sobre_o_cliente(fatos_do_estado(estado), estado.ficha.uso, None)
    if not linhas:
        return []
    return ["", "SOBRE O CLIENTE (só para você, não repita em lista):", *linhas]


class RedatorFollowupLLM:
    """Redige o follow-up com o `LLMPort` (sem ferramentas: so texto)."""

    def __init__(
        self,
        *,
        llm: LLMPort,
        config: CasosDeUsoConfig,
        atendimento: RepositorioAtendimento,
        transcricao: RepositorioTranscricao,
        agora: Callable[[], datetime],
        perfis: LeitorPerfilAtivo | None = None,
        regras: LeitorRegrasEquipe | None = None,
    ) -> None:
        """`regras`: as regras da equipe da loja (spec 033) tambem valem na reabordagem.
        `perfis`: a voz da loja (perfil de atendimento) vale tambem na reabordagem; com
        "emojis: nenhum" a instrucao nao sugere emoji e o texto final sai sem eles."""
        self._llm = llm
        self._config = config
        self._atendimento = atendimento
        self._transcricao = transcricao
        self._agora = agora
        self._perfis = perfis
        self._regras = regras

    async def redigir(
        self, candidato: CandidatoFollowup, *, tentativa: int, max_tentativas: int
    ) -> str | None:
        parado = self._agora() - candidato.ultima_mensagem_em
        horas = max(1, round(parado.total_seconds() / 3600))
        return await self._redigir(
            candidato,
            lambda sem_emoji: _instrucao(tentativa, max_tentativas, horas, sem_emoji=sem_emoji),
        )

    async def redigir_recontato(self, candidato: CandidatoFollowup) -> str | None:
        return await self._redigir(
            candidato, lambda sem_emoji: _instrucao_recontato(sem_emoji=sem_emoji)
        )

    async def redigir_retomada(self, candidato: CandidatoFollowup) -> str | None:
        return await self._redigir(
            candidato, lambda sem_emoji: _instrucao_retomada(sem_emoji=sem_emoji)
        )

    async def _redigir(
        self, candidato: CandidatoFollowup, instrucao: Callable[[bool], str]
    ) -> str | None:
        voz = await ler_voz(self._perfis, candidato.loja_id)
        regras = await ler_regras(self._regras, candidato.loja_id)
        sem_emoji = perfil_proibe_emoji(voz)
        perfil = await self._config.obter_perfil(candidato.loja_id) or _PERFIL_PADRAO
        preco = await self._config.obter_preco(candidato.loja_id)
        estado = await self._atendimento.obter(candidato.loja_id, candidato.lead_id)
        historico = await self._transcricao.listar(candidato.conversa_id)
        partes = [
            "O QUE JÁ SABEMOS DO CLIENTE (só para você, não repita em lista):",
            *(f"- {i}" for i in resumo_do_que_sabemos(estado.ficha)),
            *_sobre_o_cliente(estado),
            "",
            "ÚLTIMAS MENSAGENS:",
            *(_texto_das_mensagens(historico) or ["(sem histórico)"]),
            "",
            instrucao(sem_emoji),
        ]
        try:
            resposta = await self._llm.responder(
                montar_sistema(perfil, preco, voz=voz, regras_equipe=regras),
                [MensagemLLM("user", [BlocoTexto("\n".join(partes))])],
                [],
                max_tokens=300,
            )
        except ErroLLM:
            log.exception("LLM indisponivel ao redigir follow-up (lead %s)", candidato.lead_id)
            return None
        texto = sem_emoji_se_proibido(resposta.texto, voz).strip()
        return texto or None


# --- caso de uso ------------------------------------------------------------------------------


class EnviarFollowups:
    """Uma rodada do agendador: todas as lojas com follow-up ligado. Devolve quantos enviou."""

    def __init__(
        self,
        *,
        configs: RepositorioConfigFollowup,
        leads: RepositorioFollowup,
        redator: RedatorFollowup,
        tentativas: RegistroTentativas,
        saidas: RegistroSaida,
        transcricao: RepositorioTranscricao,
        canais: Mapping[Canal, CanalPort],
        agora: Callable[[], datetime],
        painel: PublicadorPainel | None = None,
        trava: TravaConversa | None = None,
        audio: GerarAudio | None = None,
        loja_com_voz: Callable[[UUID], Awaitable[bool]] | None = None,
        guarda: GuardaLiberacao | None = None,
        perfis: LeitorPerfilAtivo | None = None,
    ) -> None:
        """`audio` + `loja_com_voz`: nota de voz so na reabordagem (etapa 1) e so para a loja que
        ligou a voz; sem os dois (o padrao) vai sempre texto.

        `perfis`: com o perfil "emojis: nenhum" em vigor, todo texto enviado (o redigido pela LLM
        e o modelo fixo da loja) sai sem emoji; sem ele (o padrao) nada muda."""
        self._configs = configs
        self._leads = leads
        self._redator = redator
        self._tentativas = tentativas
        self._saidas = saidas
        self._transcricao = transcricao
        self._canais = canais
        self._agora = agora
        self._painel = painel or PublicadorPainelNulo()
        self._trava = trava
        self._audio = audio
        self._loja_com_voz = loja_com_voz
        self._guarda = guarda
        self._perfis = perfis

    async def __call__(self) -> int:
        enviados = 0
        for loja_id in await self._configs.lojas_com_followup_ligado():
            try:
                enviados += await self._loja(loja_id)
            except Exception:
                log.exception("falha no follow-up da loja %s", loja_id)
        return enviados

    async def _loja(self, loja_id: UUID) -> int:
        config = await self._configs.obter(loja_id)
        if not config.ligado:
            return 0
        if self._guarda is not None and not await self._guarda.loja_liberada(loja_id):
            return 0  # loja nao liberada: nenhum follow-up automatico
        agora = self._agora().astimezone(UTC)
        horas = [*config.horas_por_etapa.values(), RECONTATO_PARADO_MIN_HORAS]
        corte = agora - timedelta(hours=min(horas))
        enviados = 0
        for candidato in await self._leads.listar_candidatos(
            loja_id, list(ETAPAS_COM_FOLLOWUP), corte
        ):
            tentativa: int | None
            if decidir_recontato(config, candidato.fatos(), agora).enviar:
                tentativa = None  # recontato combinado com o cliente
            else:
                decisao = decidir_followup(config, candidato.fatos(), agora)
                if not decisao.enviar:
                    continue
                tentativa = decisao.tentativa
            try:
                if await self._enviar(candidato, tentativa, config, agora):
                    enviados += 1
            except Exception:
                log.exception("falha ao enviar follow-up ao lead %s", candidato.lead_id)
        return enviados

    async def _texto(
        self,
        c: CandidatoFollowup,
        tentativa: int | None,
        config: ConfigFollowup,
        voz: PerfilAtendimento | None,
    ) -> str | None:
        """Recontato: o LLM redige. Sequencia: modelo fixo da loja para a etapa, ou o LLM."""
        if tentativa is None:
            texto = await self._redator.redigir_recontato(c)
        else:
            etapa = etapa_da_sequencia(tentativa, config.max_tentativas)
            fixo = (config.textos_etapas or {}).get(etapa)
            if fixo:
                # texto da loja: ela responde por ele (so o emoji, se o perfil proibe, sai)
                return sem_emoji_se_proibido(fixo, voz)
            texto = await self._redator.redigir(
                c, tentativa=tentativa, max_tentativas=config.max_tentativas
            )
        if texto and texto_tem_valor(texto):
            log.warning("follow-up do lead %s descartado: o texto citou valores", c.lead_id)
            return None
        # perfil "emojis: nenhum": o texto vai (e vira audio) sem emoji
        return sem_emoji_se_proibido(texto, voz) if texto else texto

    async def _saida(
        self,
        c: CandidatoFollowup,
        texto: str,
        tentativa: int | None,
        voz: PerfilAtendimento | None,
    ) -> MensagemSaida:
        """Nota de voz so na reabordagem e so para a loja com voz ligada; senao, texto.
        Leva a versao do perfil (`voz`) que filtrou o texto."""
        versao = voz.versao_id if voz is not None else None
        if (
            tentativa == 1
            and self._audio is not None
            and self._loja_com_voz is not None
            and await self._loja_com_voz(c.loja_id)
        ):
            url = await self._audio(texto)
            if url is not None:
                return MensagemSaida(
                    loja_id=c.loja_id,
                    canal=c.canal,
                    destinatario=c.contato,
                    tipo=TipoMensagem.AUDIO,
                    texto=None,
                    midia_url=url,
                    perfil_versao_id=versao,
                )
        return MensagemSaida(
            loja_id=c.loja_id,
            canal=c.canal,
            destinatario=c.contato,
            tipo=TipoMensagem.TEXTO,
            texto=texto,
            midia_url=None,
            perfil_versao_id=versao,
        )

    async def _enviar(
        self, c: CandidatoFollowup, tentativa: int | None, config: ConfigFollowup, agora: datetime
    ) -> bool:
        canal = self._canais.get(c.canal)
        if canal is None:
            return False
        if self._trava is not None and not await self._trava.adquirir(c.conversa_id, _TRAVA_TTL_S):
            return False  # conversa em atendimento agora; tenta na proxima rodada
        try:
            voz = await ler_voz(self._perfis, c.loja_id)  # uma leitura: texto e versao batem
            texto = await self._texto(c, tentativa, config, voz)
            if not texto:
                return False
            if tentativa is None:
                await self._tentativas.registrar_recontato(
                    c.loja_id, c.lead_id, data_retorno=c.data_retorno, em=agora
                )
            else:
                await self._tentativas.registrar(
                    c.loja_id, c.lead_id, tentativa=tentativa, etapa=c.etapa, em=agora
                )
            saida = await self._saida(c, texto, tentativa, voz)
            await canal.enviar(saida)
            await self._saidas.registrar_saida(c.conversa_id, saida)
            await self._transcricao.acrescentar(
                c.conversa_id, [MensagemLLM("assistant", [BlocoTexto(texto)])]
            )
            await publicar_sem_falhar(
                self._painel,
                c.loja_id,
                EventoMensagemNova(
                    lead_id=c.lead_id,
                    conversa_id=c.conversa_id,
                    autor="ia",
                    direcao="saida",
                    tipo=saida.tipo.value,
                    texto=saida.texto,
                    midia_url=saida.midia_url,
                    em=agora,
                ),
            )
            return True
        finally:
            if self._trava is not None:
                await self._trava.liberar(c.conversa_id)
