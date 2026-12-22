"""Spec 075 (EQ-577): o detalhe do lead devolve os fatos sobre o cliente (`fatos_cliente`).

App real + Postgres isolado: o fato e gravado em `fichas.dados` e lido pela rota do painel.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import Conversa, Ficha, Lead
from app.application.agente.estado import EstadoAtendimento
from app.infra.dependencias import get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.integration.lojas import criar_loja_no_banco

pytestmark = pytest.mark.integration

Ambiente = tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession]]


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, factory
    app.dependency_overrides.clear()
    await engine.dispose()


async def _detalhe(amb: Ambiente, dados: dict[str, object]) -> dict[str, object]:
    """Grava um lead com estes `dados` de ficha e le o detalhe pela API."""
    client, factory = amb
    loja = await criar_loja_no_banco("Loja Memoria")
    async with factory() as s:
        lead = Lead(loja_id=UUID(loja), telefone="5511999990000", canal="whatsapp")
        s.add(lead)
        await s.flush()
        s.add(Conversa(loja_id=UUID(loja), lead_id=lead.id, canal="whatsapp"))
        s.add(Ficha(loja_id=UUID(loja), lead_id=lead.id, dados=dados))
        await s.commit()
        lead_id = lead.id
    r = await client.get(f"/lojas/{loja}/leads/{lead_id}")
    assert r.status_code == 200
    corpo: dict[str, object] = r.json()
    return corpo


async def test_detalhe_devolve_os_fatos_com_tipo_e_texto(amb: Ambiente) -> None:
    estado = EstadoAtendimento(
        fatos_cliente=(
            {"tipo": "para_quem", "texto": "pra minha filha"},
            {"tipo": "motivo", "texto": "o meu atual trava muito"},
            {"tipo": "tipo_que_nao_existe", "texto": "fica de fora"},
        )
    )

    corpo = await _detalhe(amb, estado.para_dict())

    assert corpo["fatos_cliente"] == [
        {"tipo": "para_quem", "texto": "pra minha filha"},
        {"tipo": "motivo", "texto": "o meu atual trava muito"},
    ]


async def test_lead_antigo_sem_fatos_vem_com_lista_vazia(amb: Ambiente) -> None:
    dados = EstadoAtendimento().para_dict()
    del dados["fatos_cliente"]

    corpo = await _detalhe(amb, dados)

    assert corpo["fatos_cliente"] == []
