"""Fabricas do vigia do silencio da IA (dono: #98): gancho pos-registro e job do worker.

- `criar` devolve o gancho que agenda, no arq, a checagem `VIGIA_SEGUNDOS` depois da chegada (job id
  `vigia:<mensagem_id>`, idempotente);
- `criar_job` devolve o executor do `vigia_job`: monta o `Vigia` sobre uma sessao nova, com o
  Redis, os canais e a trava da conversa reais. Trava ocupada (uma rodada da IA esta rodando)
  vira `arq.Retry`: o job volta daqui a poucos segundos.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from functools import lru_cache
from typing import cast
from uuid import UUID

from arq.connections import ArqRedis
from arq.worker import Retry
from redis.asyncio import Redis
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.barramento.painel import PublicadorPainelBarramento
from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.models import Mensagem
from app.adapters.outbound.db.perfil_atendimento import LeitorPerfilAtivoPorFabrica
from app.adapters.outbound.db.processamento import RegistroEventosSql, RepositorioProcessamentoSql
from app.application.canal import MensagemEntrada
from app.application.entrada import AposRegistrar
from app.application.entrada.vigia import AgendarVigia, id_do_job
from app.application.vigia import Vigia
from app.infra.fila import TravaRedis
from app.infra.settings import Settings
from app.infra.simulador import PREFIXO_SIMULADOR

log = logging.getLogger(__name__)

FUNCAO_VIGIA = "vigia"
ESPERA_TRAVA_S = 5.0
"""Quanto esperar para tentar de novo quando a trava da conversa esta com uma rodada da IA."""


@lru_cache
def _redis_arq(url: str) -> ArqRedis:
    return cast(ArqRedis, ArqRedis.from_url(url))


@lru_cache
def _redis(url: str) -> Redis:
    return cast(Redis, Redis.from_url(url))


class AgendadorVigiaArq:
    """Enfileira o `vigia_job` no arq, com o job id derivado da mensagem (o arq ignora repetido)."""

    def __init__(
        self,
        redis: Callable[[], ArqRedis],
        *,
        prefixo: str = "",
        nome_fila: str | None = None,
    ) -> None:
        self._redis = redis
        self._prefixo = prefixo
        self._nome_fila = nome_fila

    async def agendar(self, conversa_id: UUID, mensagem_id: UUID, espera_s: float) -> None:
        await self._redis().enqueue_job(
            FUNCAO_VIGIA,
            str(conversa_id),
            str(mensagem_id),
            _job_id=f"{self._prefixo}{id_do_job(mensagem_id)}",
            _defer_by=max(espera_s, 0.0),
            _queue_name=self._nome_fila,
        )


class LocalizadorEntradaSql:
    """Acha o id gravado da mensagem pelo `(canal, id_externo)` da entrada recem-registrada."""

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def id_da_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> UUID | None:
        async with self._factory() as session:
            return (
                await session.execute(
                    select(Mensagem.id).where(
                        Mensagem.conversa_id == conversa_id,
                        Mensagem.canal == msg.canal.value,
                        Mensagem.id_externo == msg.id_externo,
                    )
                )
            ).scalar_one_or_none()


class LeituraVigiaSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def momento_da_entrada(self, conversa_id: UUID, mensagem_id: UUID) -> datetime | None:
        momento = (
            await self._session.execute(
                select(Mensagem.criado_em).where(
                    Mensagem.id == mensagem_id,
                    Mensagem.conversa_id == conversa_id,
                    Mensagem.direcao == "entrada",
                )
            )
        ).scalar_one_or_none()
        await self._session.commit()  # fecha a transacao de leitura
        return momento

    async def houve_saida_apos(self, conversa_id: UUID, instante: datetime) -> bool:
        achou = (
            await self._session.execute(
                select(
                    exists().where(
                        Mensagem.conversa_id == conversa_id,
                        Mensagem.direcao == "saida",
                        Mensagem.criado_em > instante,
                    )
                )
            )
        ).scalar_one()
        await self._session.commit()
        return bool(achou)


def criar(factory: async_sessionmaker[AsyncSession], settings: Settings) -> AposRegistrar:
    redis_url = settings.redis_url
    return AgendarVigia(
        localizar=LocalizadorEntradaSql(factory),
        agendador=AgendadorVigiaArq(lambda: _redis_arq(redis_url)),
        vigia_segundos=settings.vigia_segundos,
    )


def criar_job(
    factory: async_sessionmaker[AsyncSession],
    settings: Settings,
    *,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[UUID, UUID], Awaitable[None]]:
    """Executor do `vigia_job(conversa_id, mensagem_id)` do worker."""
    # import tardio: a composicao importa este modulo
    from app.infra import composicao

    redis = _redis(settings.redis_url)
    barramento = BarramentoRedis(redis)
    canais = composicao._criar_canais(redis, barramento, settings)
    painel = PublicadorPainelBarramento(barramento)
    perfis = LeitorPerfilAtivoPorFabrica(factory)  # sessao curta: falha aqui nao suja o job

    async def executar(conversa_id: UUID, mensagem_id: UUID) -> None:
        async with factory() as session:
            try:
                vigia = Vigia(
                    conversas=RepositorioProcessamentoSql(session),
                    leitura=LeituraVigiaSql(session),
                    atendimento=RepositorioAtendimentoSql(session),
                    eventos=RegistroEventosSql(session),
                    canais=canais,
                    trava=TravaRedis(cast(ArqRedis, redis), prefixo=composicao.PREFIXO_FILA),
                    agora=composicao.agora_utc,
                    painel=painel,
                    guarda=composicao.montar_guarda(session, redis, prefixo_simulador),
                    perfis=perfis,
                )
                if not await vigia(conversa_id, mensagem_id):
                    raise Retry(defer=ESPERA_TRAVA_S)
            except BaseException:
                await session.rollback()
                raise

    return executar
