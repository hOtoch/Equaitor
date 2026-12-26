"""Depois de registrar: agenda o vigia do silencio da IA (#98).

Agenda, para `VIGIA_SEGUNDOS` depois de a mensagem chegar aqui, a checagem
`application.vigia.Vigia`. A hora do canal (`recebida_em`) nao entra na conta: numa mensagem
entregue com atraso o aviso sairia na hora, junto da resposta da IA. O job id e
derivado da mensagem (idempotente: reentregar a mesma mensagem nao agenda duas checagens).
"""

from __future__ import annotations

import heapq
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol
from uuid import UUID

from app.application.canal import MensagemEntrada

log = logging.getLogger(__name__)

VIGIA_SEGUNDOS_PADRAO = 300.0


def id_do_job(mensagem_id: UUID) -> str:
    """Id do job do vigia: um por mensagem do cliente."""
    return f"vigia:{mensagem_id}"


class LocalizadorEntrada(Protocol):
    async def id_da_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> UUID | None:
        """Id gravado da mensagem que acabou de ser registrada (None se nao achar)."""
        ...


class AgendadorVigia(Protocol):
    async def agendar(self, conversa_id: UUID, mensagem_id: UUID, espera_s: float) -> None:
        """Enfileira a checagem para daqui a `espera_s`; repetir a mesma mensagem e ignorado."""
        ...


class AgendarVigia:
    """Gancho `AposRegistrar` que agenda a checagem do vigia."""

    def __init__(
        self,
        *,
        localizar: LocalizadorEntrada,
        agendador: AgendadorVigia,
        vigia_segundos: float = VIGIA_SEGUNDOS_PADRAO,
    ) -> None:
        self._localizar = localizar
        self._agendador = agendador
        self._vigia_segundos = vigia_segundos

    async def __call__(self, conversa_id: UUID, msg: MensagemEntrada) -> None:
        mensagem_id = await self._localizar.id_da_entrada(conversa_id, msg)
        if mensagem_id is None:
            log.warning("vigia: mensagem %s nao encontrada, nada agendado", msg.id_externo)
            return
        await self._agendador.agendar(conversa_id, mensagem_id, self._vigia_segundos)


class AgendadorVigiaEmMemoria:
    """Fila de testes: guarda os jobs (um por mensagem) e os roda em ordem de vencimento."""

    def __init__(self) -> None:
        self.jobs: dict[str, tuple[UUID, UUID, float]] = {}
        self._ja_agendados: set[str] = set()

    async def agendar(self, conversa_id: UUID, mensagem_id: UUID, espera_s: float) -> None:
        job_id = id_do_job(mensagem_id)
        if job_id in self._ja_agendados:
            return
        self._ja_agendados.add(job_id)
        self.jobs[job_id] = (conversa_id, mensagem_id, espera_s)

    async def rodar(self, executar: Callable[[UUID, UUID], Awaitable[object]]) -> int:
        """Roda e remove todos os jobs, do mais cedo ao mais tarde. Devolve quantos rodou."""
        fila = [(espera, job_id) for job_id, (_, _, espera) in self.jobs.items()]
        heapq.heapify(fila)
        total = 0
        while fila:
            _, job_id = heapq.heappop(fila)
            conversa_id, mensagem_id, _ = self.jobs.pop(job_id)
            await executar(conversa_id, mensagem_id)
            total += 1
        return total
