"""Trava unica do envio automatico: a IA so responde com a loja liberada e sem a pausa do dono
(ou no simulador) e, fora do simulador, dentro do horario de atendimento da IA (specs 034, 044)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

from app.application.canal import Canal
from app.application.horario_ia import RepositorioHorarioIa
from app.application.onboarding.portas import SessoesSimulador, SituacaoLojas
from app.domain.horario_ia import HorarioIa, SituacaoIa, ia_no_horario, inicio_do_fechamento
from app.domain.onboarding import SituacaoAgente, ia_pode_responder

_FUSO_LOJA = timezone(timedelta(hours=-3))  # Brasilia, sem horario de verao desde 2019


def _agora_utc() -> datetime:
    return datetime.now(UTC)


def _hora_local(momento: datetime) -> datetime:
    return momento.astimezone(_FUSO_LOJA).replace(tzinfo=None)


class GuardaLiberacao:
    def __init__(
        self,
        situacoes: SituacaoLojas,
        simulador: SessoesSimulador,
        horarios: RepositorioHorarioIa | None = None,
        agora: Callable[[], datetime] = _agora_utc,
    ) -> None:
        """`horarios` None = sem horario (24h, o comportamento anterior); `agora` devolve UTC."""
        self.situacoes = situacoes
        self.simulador = simulador
        self._horarios = horarios
        self._agora = agora

    async def situacao_ia(self, loja_id: UUID, canal: Canal, contato: str) -> SituacaoIa:
        """Turno da IA, vigia, varredura e retorno: atende, nao liberada ou fora do horario.

        Loja inexistente conta como nao liberada; a pausa do dono conta como nao liberada. O
        simulador ignora o horario e a pausa.
        """
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            return SituacaoIa.NAO_LIBERADA
        if atual.situacao is not SituacaoAgente.LIBERADO or atual.pausada:
            e_simulador = await self._e_simulador(loja_id, canal, contato)
            pode = ia_pode_responder(atual.situacao, e_simulador=e_simulador, pausada=atual.pausada)
            return SituacaoIa.ATENDE if pode else SituacaoIa.NAO_LIBERADA
        if await self._no_horario(loja_id):
            return SituacaoIa.ATENDE
        if await self._e_simulador(loja_id, canal, contato):
            return SituacaoIa.ATENDE
        return SituacaoIa.FORA_DO_HORARIO

    async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        return await self.situacao_ia(loja_id, canal, contato) is SituacaoIa.ATENDE

    async def ia_liberada(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        """So a liberacao (comandos do cliente: ignoram o horario)."""
        atual = await self.situacoes.obter(loja_id)
        if atual is None:
            return False
        if atual.situacao is SituacaoAgente.LIBERADO and not atual.pausada:
            return True
        e_simulador = await self._e_simulador(loja_id, canal, contato)
        return ia_pode_responder(atual.situacao, e_simulador=e_simulador, pausada=atual.pausada)

    async def loja_liberada(self, loja_id: UUID) -> bool:
        """Follow-up: liberada e no horario da IA; ignora o simulador."""
        atual = await self.situacoes.obter(loja_id)
        if atual is None or not ia_pode_responder(
            atual.situacao, e_simulador=False, pausada=atual.pausada
        ):
            return False
        return await self._no_horario(loja_id)

    async def horario_da_ia(self, loja_id: UUID) -> HorarioIa | None:
        """O horario de atendimento da IA da loja; None sem repositorio de horarios (24h)."""
        return None if self._horarios is None else await self._horarios.obter(loja_id)

    async def inicio_do_fechamento(self, loja_id: UUID) -> datetime | None:
        """Quando o periodo fechado atual comecou (UTC); None em 24h ou se a IA esta no horario."""
        if self._horarios is None:
            return None
        horario = await self._horarios.obter(loja_id)
        inicio = inicio_do_fechamento(horario, _hora_local(self._agora()))
        if inicio is None:
            return None
        return inicio.replace(tzinfo=_FUSO_LOJA).astimezone(UTC)

    async def _no_horario(self, loja_id: UUID) -> bool:
        if self._horarios is None:
            return True
        horario = await self._horarios.obter(loja_id)
        return ia_no_horario(horario, _hora_local(self._agora()))

    async def _e_simulador(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
        return canal is Canal.WEBCHAT and await self.simulador.e_simulador(loja_id, contato)
