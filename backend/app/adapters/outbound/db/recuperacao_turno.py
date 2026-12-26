"""Recuperacao da mensagem sem resposta no Postgres (spec 031, SCRUM-172).

Implementa `DadosDoTurno` (turno que falha, estoura ou e cancelado) e `EntradaPendente` (mensagem
repetida pelo canal). Cada metodo abre uma sessao curta pela fabrica: roda no worker e na API, fora
da sessao do turno (que ja foi desfeita com `rollback` quando o turno falhou).

- "sem resposta": a conversa tem entrada do cliente e nenhuma saida (IA ou vendedor) depois da
  ultima. O aviso de espera do vigia nao conta como saida. A primeira sem resposta e a 1a entrada
  depois da ultima saida.
- Falhas de uma mensagem: eventos `turno_falhou` com `payload = {"mensagem_id", "causa"}` (sem
  migration); a contagem e o numero deles para a mesma `mensagem_id` do mesmo lead.
- Rebobinar: grava um cursor novo (`llm_cursor`) logo antes da primeira entrada sem resposta, como o
  retorno da IA, e so se o cursor atual estiver depois dele.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.models import Conversa, Evento, Mensagem
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.application.agendamento import SemResposta
from app.application.agente.transcricao import CursorEntrada
from app.application.canal import Canal
from app.application.vigia import TEXTOS_DE_ESPERA

EVENTO_TURNO_FALHOU = "turno_falhou"


class RecuperacaoTurnoSql:
    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def sem_resposta(self, conversa_id: UUID) -> SemResposta | None:
        async with self._factory() as session:
            ultima = (
                await session.execute(
                    select(Mensagem.id, Mensagem.criado_em)
                    .where(Mensagem.conversa_id == conversa_id, Mensagem.direcao == "entrada")
                    .order_by(Mensagem.criado_em.desc(), Mensagem.id.desc())
                    .limit(1)
                )
            ).one_or_none()
            if ultima is None:
                return None
            ultima_saida = (
                await session.execute(
                    select(func.max(Mensagem.criado_em)).where(
                        Mensagem.conversa_id == conversa_id,
                        Mensagem.direcao == "saida",
                        # sem texto (audio, foto) e resposta; NOT IN sozinho descartaria o NULL
                        or_(
                            Mensagem.conteudo.is_(None),
                            Mensagem.conteudo.not_in(TEXTOS_DE_ESPERA),
                        ),
                    )
                )
            ).scalar_one()
            if ultima_saida is not None and ultima_saida > ultima.criado_em:
                return None
            primeira = select(Mensagem.id, Mensagem.criado_em).where(
                Mensagem.conversa_id == conversa_id, Mensagem.direcao == "entrada"
            )
            if ultima_saida is not None:
                primeira = primeira.where(Mensagem.criado_em > ultima_saida)
            linha = (
                await session.execute(primeira.order_by(Mensagem.criado_em, Mensagem.id).limit(1))
            ).one()
            return SemResposta(
                mensagem_id=ultima.id, primeira=CursorEntrada(linha.criado_em, linha.id)
            )

    async def rebobinar(self, conversa_id: UUID, primeira: CursorEntrada) -> None:
        antes = CursorEntrada(primeira.criado_em - timedelta(microseconds=1), UUID(int=0))
        async with self._factory() as session:
            transcricao = RepositorioTranscricaoSql(session)
            atual = await transcricao.consumido_ate(conversa_id)
            if atual is not None and (atual.criado_em, atual.id) > (antes.criado_em, antes.id):
                await transcricao.marcar_consumidas(conversa_id, antes)

    async def registrar_falha(self, conversa_id: UUID, mensagem_id: UUID, causa: str) -> int:
        async with self._factory() as session:
            loja_id, lead_id = (
                await session.execute(
                    select(Conversa.loja_id, Conversa.lead_id).where(Conversa.id == conversa_id)
                )
            ).one()
            session.add(
                Evento(
                    id=uuid.uuid4(),
                    loja_id=loja_id,
                    lead_id=lead_id,
                    tipo=EVENTO_TURNO_FALHOU,
                    payload={"mensagem_id": str(mensagem_id), "causa": causa},
                )
            )
            await session.commit()
            total = (
                await session.execute(
                    select(func.count()).where(
                        Evento.lead_id == lead_id,
                        Evento.tipo == EVENTO_TURNO_FALHOU,
                        Evento.payload["mensagem_id"].astext == str(mensagem_id),
                    )
                )
            ).scalar_one()
            return int(total)

    async def entrada_pendente(self, conversa_id: UUID, canal: Canal, id_externo: str) -> bool:
        async with self._factory() as session:
            return await _entrada_pendente(session, conversa_id, canal, id_externo)


class EntradaPendenteSql:
    """`EntradaPendente` na sessao da requisicao (API): le no banco em que a entrada foi gravada."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def entrada_pendente(self, conversa_id: UUID, canal: Canal, id_externo: str) -> bool:
        return await _entrada_pendente(self._session, conversa_id, canal, id_externo)


async def _entrada_pendente(
    session: AsyncSession, conversa_id: UUID, canal: Canal, id_externo: str
) -> bool:
    mensagem = (
        await session.execute(
            select(Mensagem.id, Mensagem.criado_em).where(
                Mensagem.conversa_id == conversa_id,
                Mensagem.canal == canal.value,
                Mensagem.id_externo == id_externo,
                Mensagem.direcao == "entrada",
            )
        )
    ).one_or_none()
    if mensagem is None:
        return False
    cursor = await RepositorioTranscricaoSql(session).consumido_ate(conversa_id)
    if cursor is None:
        return True
    return (mensagem.criado_em, mensagem.id) > (cursor.criado_em, cursor.id)
