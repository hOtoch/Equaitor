"""Rota `GET /lojas/{id}/leads/{lead_id}/rastro` (#108): app real + Postgres isolado."""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import Conversa, Lead, Loja
from app.adapters.outbound.db.rastro import RastroSql
from app.application.agente.turno.rastro import montar_dados
from app.infra.dependencias import get_session
from app.main import app
from tests.integration.conftest import aplicar_migrations
from tests.unit.agente.turno.test_rastro import CARTAO, _resumo

pytestmark = pytest.mark.integration


@pytest.fixture
async def amb(db_url: str) -> AsyncIterator[tuple[httpx.AsyncClient, async_sessionmaker]]:  # type: ignore[type-arg]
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


async def _lead(factory: async_sessionmaker[AsyncSession]) -> tuple[UUID, UUID, UUID]:
    async with factory() as s:
        loja = Loja(nome="Loja Rastro")
        s.add(loja)
        await s.flush()
        lead = Lead(loja_id=loja.id, telefone="s1", canal="webchat")
        s.add(lead)
        await s.flush()
        conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="webchat")
        s.add(conversa)
        await s.commit()
        return loja.id, lead.id, conversa.id


async def test_devolve_os_turnos_do_lead_sem_cartao(amb) -> None:  # type: ignore[no-untyped-def]
    client, factory = amb
    loja, lead, conversa = await _lead(factory)
    repo = RastroSql(factory)
    for n in range(3):
        resumo = _resumo(
            entradas=(f"cartao {CARTAO}",) if n == 0 else ("oi",),
            ferramentas=(
                {
                    "nome": "consultar_estoque",
                    "entrada": {"modelo": "iPhone 16"},
                    "saida": {"ok": True},
                    "erro": False,
                    "latencia_ms": 12,
                },
            ),
            chamadas_llm=(
                {
                    "modelo": "claude-sonnet-5-5",
                    "entrada": 100,
                    "saida": 20,
                    "cache_leitura": 0,
                    "cache_escrita": 0,
                    "latencia_ms": 300,
                },
            ),
            texto_final=f"t{n}",
        )
        await repo.gravar(
            loja_id=loja, lead_id=lead, conversa_id=conversa, dados=montar_dados(resumo)
        )

    r = await client.get(f"/lojas/{loja}/leads/{lead}/rastro")
    assert r.status_code == 200
    turnos = r.json()["turnos"]
    assert [t["rodada"] for t in turnos] == [1, 2, 3]
    assert [t["texto_final"] for t in turnos] == ["t0", "t1", "t2"]
    t = turnos[0]
    assert t["ferramentas"][0]["nome"] == "consultar_estoque"
    assert t["ferramentas"][0]["latencia_ms"] == 12
    assert t["chamadas_llm"][0]["modelo"] == "claude-sonnet-5-5"
    assert t["custo_usd"] is not None
    assert CARTAO not in r.text

    r2 = await client.get(f"/lojas/{loja}/leads/{lead}/rastro", params={"limite": 1})
    assert [t["rodada"] for t in r2.json()["turnos"]] == [3]


async def test_chamada_devolve_o_estado_lido_e_rastro_antigo_vem_nulo(amb) -> None:  # type: ignore[no-untyped-def]
    """O estado que a IA leu (EQ-538) sai em `chamadas_llm[].estado_lido`; sem a chave, `null`."""
    client, factory = amb
    loja, lead, conversa = await _lead(factory)
    repo = RastroSql(factory)
    chamada = {"modelo": "claude-sonnet-5-5", "entrada": 10, "saida": 5, "latencia_ms": 100}
    com = montar_dados(_resumo(chamadas_llm=(chamada,), texto_final="com"))
    com["chamadas_llm"][0]["estado_lido"] = "Etapa: qualificando\nInteresse: iPhone 13"
    sem = montar_dados(_resumo(chamadas_llm=(chamada,), texto_final="sem"))
    sem["chamadas_llm"][0].pop("estado_lido", None)
    for dados in (com, sem):
        await repo.gravar(loja_id=loja, lead_id=lead, conversa_id=conversa, dados=dados)

    r = await client.get(f"/lojas/{loja}/leads/{lead}/rastro")
    assert r.status_code == 200
    turnos = r.json()["turnos"]
    lido = turnos[0]["chamadas_llm"][0]["estado_lido"]
    assert lido == "Etapa: qualificando\nInteresse: iPhone 13"
    assert turnos[1]["chamadas_llm"][0]["estado_lido"] is None


async def test_lead_inexistente_ou_de_outra_loja_da_404(amb) -> None:  # type: ignore[no-untyped-def]
    client, factory = amb
    loja, lead, _ = await _lead(factory)
    assert (await client.get(f"/lojas/{loja}/leads/{uuid4()}/rastro")).status_code == 404
    assert (await client.get(f"/lojas/{uuid4()}/leads/{lead}/rastro")).status_code == 404


async def test_limite_invalido_da_422(amb) -> None:  # type: ignore[no-untyped-def]
    client, factory = amb
    loja, lead, _ = await _lead(factory)
    r = await client.get(f"/lojas/{loja}/leads/{lead}/rastro", params={"limite": 0})
    assert r.status_code == 422
