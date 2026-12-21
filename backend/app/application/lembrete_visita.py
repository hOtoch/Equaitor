"""Lembrete da visita a loja (spec 073, EQ-563): o cron manda o texto pronto, uma vez so.

Quem decide quando e o codigo: a ferramenta `marcar_visita` grava `estado.visita["lembrete_em"]`
(`domain/visita.momento_do_lembrete`) e o texto e fixo (`texto_do_lembrete`), sem LLM. A rodada
(worker, a cada minuto) pede as visitas com o lembrete vencido e, sob a trava da conversa, envia
pelo canal, grava a mensagem como da IA (como o follow-up) e registra o evento `lembrete_visita`.

Nao sai: visita desmarcada; lead com o vendedor (IA desligada nele) ou com a venda fechada; loja
sem a IA liberada, pausada ou fora do horario dela (a regra do recontato; tenta na rodada
seguinte); e depois da visita, porque o texto fala em "hoje".

A visita e marcada como lembrada ANTES do envio: na duvida, prefere nao repetir a mensagem.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Protocol
from uuid import UUID

from app.application.agendamento import TravaConversa
from app.application.agente.conversa_portas import DONO_IA, RegistroEventos
from app.application.agente.transcricao import RepositorioTranscricao
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.followup import RegistroSaida
from app.application.llm import BlocoTexto, MensagemLLM
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.domain.kanban import Etapa
from app.domain.nome_cliente import primeiro_nome_do_perfil
from app.domain.visita import PeriodoVisita, Visita, limite_da_visita, texto_do_lembrete

log = logging.getLogger(__name__)

EVENTO_LEMBRETE_VISITA = "lembrete_visita"
TRAVA_TTL_S = 120.0
_FUSO_LOJA = timezone(timedelta(hours=-3))  # Brasilia, sem horario de verao desde 2019


@dataclass(frozen=True, slots=True)
class LembreteDevido:
    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    canal: Canal
    contato: str
    dono: str
    etapa: Etapa
    nome_cliente: str | None
    """O nome que o cliente disse na conversa (estado do atendimento)."""
    nome_perfil: str | None
    """O nome do perfil no canal (`leads.nome`)."""
    visita: dict[str, Any]
    """`estado.visita` como esta gravada (`application/agente/estado`)."""
    endereco: str | None


class RepositorioLembretesVisita(Protocol):
    async def devidos(self, agora: datetime) -> list[LembreteDevido]:
        """Visitas nao desmarcadas, ainda sem lembrete, com `lembrete_em <= agora`. `agora` e a
        hora local da loja, sem fuso, como o `lembrete_em`."""
        ...

    async def marcar_enviado(self, loja_id: UUID, lead_id: UUID, visita: dict[str, Any]) -> bool:
        """Liga `lembrete_enviado`, so se a visita gravada ainda e igual a `visita` (atomico):
        False se outra rodada ja marcou ou se o cliente remarcou ou desmarcou nesse meio tempo."""
        ...


class GuardaDoLembrete(Protocol):
    """O que o lembrete usa da `GuardaLiberacao`: a mesma regra do follow-up e do recontato."""

    async def loja_liberada(self, loja_id: UUID) -> bool: ...


def _visita(dados: Mapping[str, Any]) -> Visita:
    hora, periodo = dados.get("hora"), dados.get("periodo")
    return Visita(
        data=date.fromisoformat(dados["data"]),
        hora=None if hora is None else time.fromisoformat(hora),
        periodo=None if periodo is None else PeriodoVisita(periodo),
        aparelho=dados.get("aparelho"),
        sku=dados.get("sku"),
    )


def _no_ponto(dados: Mapping[str, Any], agora_local: datetime) -> bool:
    """O lembrete desta visita ainda esta para sair agora?"""
    lembrete_em = dados.get("lembrete_em")
    if dados.get("cancelada") or dados.get("lembrete_enviado") or lembrete_em is None:
        return False
    if datetime.fromisoformat(lembrete_em) > agora_local:
        return False
    return agora_local < limite_da_visita(_visita(dados))


class EnviarLembretesVisita:
    """Uma rodada do cron: todas as lojas. Devolve quantos lembretes enviou."""

    def __init__(
        self,
        *,
        visitas: RepositorioLembretesVisita,
        guarda: GuardaDoLembrete,
        saidas: RegistroSaida,
        transcricao: RepositorioTranscricao,
        eventos: RegistroEventos,
        canais: Mapping[Canal, CanalPort],
        agora: Callable[[], datetime],
        painel: PublicadorPainel | None = None,
        trava: TravaConversa | None = None,
    ) -> None:
        """`agora` devolve a hora com fuso. A `trava` e a da conversa: com um turno rodando, o
        lembrete espera (o turno grava o estado e poderia desfazer a marcacao)."""
        self._visitas = visitas
        self._guarda = guarda
        self._saidas = saidas
        self._transcricao = transcricao
        self._eventos = eventos
        self._canais = canais
        self._agora = agora
        self._painel = painel or PublicadorPainelNulo()
        self._trava = trava

    async def __call__(self) -> int:
        agora = self._agora()
        agora_local = agora.astimezone(_FUSO_LOJA).replace(tzinfo=None)
        enviados = 0
        for devido in await self._visitas.devidos(agora_local):
            try:
                if await self._enviar(devido, agora, agora_local):
                    enviados += 1
            except Exception:
                log.exception("falha no lembrete da visita do lead %s", devido.lead_id)
        return enviados

    async def _enviar(self, d: LembreteDevido, agora: datetime, agora_local: datetime) -> bool:
        if d.dono != DONO_IA or d.etapa is Etapa.VENDA_FECHADA:
            return False
        if not _no_ponto(d.visita, agora_local):
            return False
        canal = self._canais.get(d.canal)
        if canal is None or not await self._guarda.loja_liberada(d.loja_id):
            return False
        if self._trava is not None and not await self._trava.adquirir(d.conversa_id, TRAVA_TTL_S):
            return False  # conversa em atendimento agora; tenta na proxima rodada
        try:
            if not await self._visitas.marcar_enviado(d.loja_id, d.lead_id, d.visita):
                return False
            await self._mandar(d, canal, agora)
            return True
        finally:
            if self._trava is not None:
                await self._trava.liberar(d.conversa_id)

    async def _mandar(self, d: LembreteDevido, canal: CanalPort, agora: datetime) -> None:
        nome = d.nome_cliente or primeiro_nome_do_perfil(d.nome_perfil)
        texto = texto_do_lembrete(nome, _visita(d.visita), d.endereco)
        saida = MensagemSaida(
            loja_id=d.loja_id,
            canal=d.canal,
            destinatario=d.contato,
            tipo=TipoMensagem.TEXTO,
            texto=texto,
            midia_url=None,
        )
        await canal.enviar(saida)
        await self._saidas.registrar_saida(d.conversa_id, saida)
        await self._transcricao.acrescentar(
            d.conversa_id, [MensagemLLM("assistant", [BlocoTexto(texto)])]
        )
        await self._eventos.registrar(
            d.loja_id,
            d.lead_id,
            EVENTO_LEMBRETE_VISITA,
            {chave: d.visita.get(chave) for chave in ("data", "hora", "periodo", "lembrete_em")},
        )
        await publicar_sem_falhar(
            self._painel,
            d.loja_id,
            EventoMensagemNova(
                lead_id=d.lead_id,
                conversa_id=d.conversa_id,
                autor="ia",
                direcao="saida",
                tipo=saida.tipo.value,
                texto=saida.texto,
                midia_url=saida.midia_url,
                em=agora,
            ),
        )
