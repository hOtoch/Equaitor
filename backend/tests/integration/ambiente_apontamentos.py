"""Ambiente das APIs de erros apontados e regras da equipe (spec 033): app real, banco isolado.

Duas lojas (A e B), um login em cada, um admin geral e a sessao real de cada um (cookie): as
rotas passam pela autorizacao de verdade (loja da URL = loja da sessao; admin so no `/admin`).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass
from uuid import UUID

import httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.auth.usuarios import RepositorioUsuariosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import Conversa, Lead, Mensagem
from app.application.auth.memoria import MemoriaSessoes
from app.infra.dependencias import get_session, get_sessoes
from app.main import app
from tests.integration.conftest import aplicar_migrations


@dataclass
class Ambiente:
    cliente: httpx.AsyncClient
    factory: async_sessionmaker[AsyncSession]
    loja_a: UUID
    loja_b: UUID
    usuario_a: UUID
    usuario_b: UUID
    admin: UUID
    cookie_a: dict[str, str]
    cookie_b: dict[str, str]
    cookie_admin: dict[str, str]
    conversa_a: UUID
    lead_a: UUID
    """Lead da `conversa_a`."""
    msg_ia: UUID
    """Mensagem da IA da loja A (conversa real, lead "Maria Souza")."""
    msg_cliente: UUID
    msg_ia_simulador: UUID
    """Mensagem da IA da loja A numa conversa do simulador (canal webchat)."""
    msg_ia_b: UUID
    """Mensagem da IA da loja B."""

    async def apontar(self, correcao: str = "Não temos o 15, só o 14", **extra: object) -> UUID:
        corpo = {"mensagem_id": str(self.msg_ia), "correcao": correcao, **extra}
        r = await self.cliente.post(
            f"/lojas/{self.loja_a}/apontamentos", json=corpo, headers=self.cookie_a
        )
        assert r.status_code == 201, r.text
        return UUID(r.json()["id"])


async def _conversa(
    s: AsyncSession, loja: UUID, canal: str, lead: str, telefone: str, textos: list[tuple[str, str]]
) -> tuple[UUID, list[UUID]]:
    novo = Lead(loja_id=loja, nome=lead, telefone=telefone, canal=canal)
    s.add(novo)
    await s.flush()
    conversa = Conversa(loja_id=loja, lead_id=novo.id, canal=canal)
    s.add(conversa)
    await s.flush()
    ids: list[UUID] = []
    for autor, texto in textos:
        m = Mensagem(
            loja_id=loja,
            conversa_id=conversa.id,
            canal=canal,
            direcao="entrada" if autor == "cliente" else "saida",
            autor=autor,
            conteudo=texto,
        )
        s.add(m)
        await s.flush()
        ids.append(m.id)
    return conversa.id, ids


@pytest.fixture
async def ambiente(db_url: str) -> AsyncIterator[Ambiente]:
    await aplicar_migrations(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    async with factory() as s:
        loja_a = await RepositorioLojasSql(s).criar("Loja A")
        loja_b = await RepositorioLojasSql(s).criar("Loja B")
        usuarios = RepositorioUsuariosSql(s)
        ua = await usuarios.criar(loja_a, "a@loja.com", "h", senha_provisoria=False)
        ub = await usuarios.criar(loja_b, "b@loja.com", "h", senha_provisoria=False)
        adm = await usuarios.criar_admin("equipe@x.com", "h")
        conversa_a, [msg_cliente, msg_ia] = await _conversa(
            s,
            loja_a,
            "whatsapp",
            "Maria Souza",
            "5511988887777",
            [
                ("cliente", "Quanto custa o iPhone 15?"),
                ("ia", "Oi Maria Souza! O iPhone 15 sai por R$ 5.000. Me chama no 11 98888-7777"),
            ],
        )
        _, [msg_ia_simulador] = await _conversa(
            s, loja_a, "webchat", "Cliente teste", "demo:abc", [("ia", "Resposta do simulador")]
        )
        _, [msg_ia_b] = await _conversa(
            s, loja_b, "whatsapp", "João Lima", "5511977776666", [("ia", "Resposta da loja B")]
        )
        lead_a = await s.scalar(select(Conversa.lead_id).where(Conversa.id == conversa_a))
        assert lead_a is not None
        await s.commit()

    sessoes = MemoriaSessoes()

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_sessoes] = lambda: sessoes

    def _cookie(token: str) -> dict[str, str]:
        return {"cookie": f"sessao={token}"}

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield Ambiente(
            cliente=c,
            factory=factory,
            loja_a=loja_a,
            loja_b=loja_b,
            usuario_a=ua.id,
            usuario_b=ub.id,
            admin=adm.id,
            cookie_a=_cookie(await sessoes.criar(ua.id, loja_a)),
            cookie_b=_cookie(await sessoes.criar(ub.id, loja_b)),
            cookie_admin=_cookie(await sessoes.criar(adm.id, None)),
            conversa_a=conversa_a,
            lead_a=lead_a,
            msg_ia=msg_ia,
            msg_cliente=msg_cliente,
            msg_ia_simulador=msg_ia_simulador,
            msg_ia_b=msg_ia_b,
        )
    app.dependency_overrides.clear()
    await engine.dispose()
