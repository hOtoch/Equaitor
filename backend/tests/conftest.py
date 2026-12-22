"""Configuracao compartilhada dos testes."""

import os
from collections.abc import Iterator
from uuid import UUID

import pytest

# Testes nunca chamam APIs pagas (CLAUDE.md, regra 6). As settings leem o `.env` real da maquina,
# que pode ter chaves e `LLM_PROVIDER=openai`; variavel de ambiente vence o `.env`, entao zerar aqui
# (antes de qualquer `get_settings()`) vale para a suite inteira e para os subprocessos dos scripts.
os.environ["LLM_PROVIDER"] = "anthropic"
# os modelos tambem: um modelo local sem preco na tabela zeraria os custos esperados nos testes
os.environ["LLM_MODEL"] = "claude-sonnet-5-5"
os.environ["LLM_FALLBACK_MODEL"] = "claude-haiku-5-5"
for _chave in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY", "MERCADOPHONE_API_KEY"):
    os.environ[_chave] = ""

pytest_plugins = ["pytester"]


@pytest.fixture(autouse=True)
def _loja_autorizada_liberada(request: pytest.FixtureRequest) -> Iterator[None]:
    """Testes de rota da loja nao precisam logar: a autorizacao e liberada por override.

    Quem testa a autorizacao de verdade marca `@pytest.mark.autenticacao_real` (ou
    `pytestmark = pytest.mark.autenticacao_real`) e usa `get_sessoes` com cookie.
    """
    from app.infra.dependencias import (
        loja_autorizada,
        loja_autorizada_admin_altera,
        loja_autorizada_equipe,
        loja_autorizada_equipe_admin_altera,
    )
    from app.main import app

    if request.node.get_closest_marker("autenticacao_real"):
        yield
        return
    app.dependency_overrides[loja_autorizada] = lambda: None
    app.dependency_overrides[loja_autorizada_admin_altera] = lambda: None
    app.dependency_overrides[loja_autorizada_equipe] = lambda: None
    app.dependency_overrides[loja_autorizada_equipe_admin_altera] = lambda: None
    yield
    app.dependency_overrides.pop(loja_autorizada, None)
    app.dependency_overrides.pop(loja_autorizada_admin_altera, None)
    app.dependency_overrides.pop(loja_autorizada_equipe, None)
    app.dependency_overrides.pop(loja_autorizada_equipe_admin_altera, None)


@pytest.fixture(autouse=True)
def _conversa_com_dois_turnos(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """`@pytest.mark.conversa` e a prova de conversa do PR (spec 074): o teste marcado tem de
    rodar o orquestrador 2 ou mais vezes, senao a marca estaria num teste de peca isolada."""
    if not request.node.get_closest_marker("conversa"):
        yield
        return
    from app.application.agente.processar_conversa import ProcessarConversa

    original = ProcessarConversa.__call__
    turnos: list[UUID] = []

    async def contado(caso: ProcessarConversa, conversa_id: UUID) -> None:
        turnos.append(conversa_id)
        await original(caso, conversa_id)

    monkeypatch.setattr(ProcessarConversa, "__call__", contado)
    yield
    if len(turnos) < 2:
        pytest.fail(
            "teste marcado com `conversa` precisa de 2 ou mais turnos "
            f"(ProcessarConversa.__call__); rodou {len(turnos)}",
            pytrace=False,
        )
