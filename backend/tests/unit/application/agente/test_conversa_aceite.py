"""Conversa do "sim" a uma pergunta de um valor so (spec 076, EQ-602). Ferramentas e ganchos reais,
LLM fake.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.domain.valores import Capacidade

from . import apoio_ferramentas
from .apoio_ferramentas import item
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

_PEDIU_512: dict[str, Any] = {"modelo": "iPhone 16", "capacidade": "512GB", "cor": None}
_PEDE_256: dict[str, Any] = {"modelo": "iPhone 16", "capacidade": "256GB", "cor": None}


@pytest.fixture(autouse=True)
def _so_o_de_256(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        apoio_ferramentas,
        "ITENS_PADRAO",
        [item("IP16-256-PRETO", "iPhone 16", 256, "Preto", 5430)],
    )


async def _conversa(pergunta_da_ia: str) -> Cenario:
    """Turno 1: o cliente pede 512GB, a consulta limpa a capacidade e a IA faz a pergunta.
    Turno 2 (a fazer): a IA manda gravar 256GB."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", _PEDIU_512),
                    chamada("a2", "consultar_estoque", _PEDIU_512),
                ]
            ),
            texto(pergunta_da_ia),
            RespostaRoteirizada(chamadas=[chamada("b1", "registrar_interesse", _PEDE_256)]),
            texto("Anotado! Qual cor você prefere?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
    )
    await c.turno("quero o iphone 16 de 512gb para dar de presente")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade is None
    return c


def _do_segundo_turno(c: Cenario) -> tuple[str, dict[str, Any]]:
    """As mensagens de sistema do 2o turno e o resultado do `registrar_interesse` dele."""
    sistema = " ".join(
        getattr(b, "texto", "")
        for m in c.llm.chamadas[2].mensagens
        if m.papel == "system"
        for b in m.blocos
    )
    resultado = resultados_json(c.llm.chamadas[3].mensagens[-1])[0]
    return sistema, resultado


@pytest.mark.conversa
async def test_serve_grava_a_capacidade_perguntada() -> None:
    """Caso real de 2026-12-22 (simulador): a IA disse "so temos 256GB, essa capacidade serve para
    o presente?", o cliente respondeu "serve", a IA mandou gravar 256GB e o codigo devolveu
    `nao_registrado: ["capacidade"]`."""
    c = await _conversa(
        "Não, desse modelo só temos *256GB* no momento. Essa capacidade serve para o presente?"
    )

    await c.turno("serve")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    sistema, resultado = _do_segundo_turno(c)
    assert "nao_registrado" not in resultado
    assert "não respondeu à pergunta da capacidade" not in sistema


@pytest.mark.conversa
async def test_serve_depois_do_preco_grava_a_capacidade() -> None:
    """Revisao do PR #514 (rodada 2): a oferta que terminava no preco nao provava nada."""
    c = await _conversa("Só temos o de 256GB, por R$ 5.430,00. Serve?")

    await c.turno("serve")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_sim_a_troca_nao_grava_capacidade() -> None:
    c = await _conversa(
        "O de 256GB sai por R$ 5.430,00. Você tem algum aparelho para dar na troca?"
    )

    await c.turno("sim")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade is None
    _, resultado = _do_segundo_turno(c)
    assert resultado["nao_registrado"] == ["capacidade"]


@pytest.mark.conversa
@pytest.mark.parametrize(
    "pergunta",
    [
        "Tenho o de 256GB. Você tem cor preferida?",
        "Só temos o de 256GB. Posso te mostrar outros modelos, pode ser?",
        "Só temos o de 256GB. Posso confirmar com a equipe, pode ser?",
        "Já verifico o de 256GB pra você, tudo bem?",
    ],
)
async def test_sim_a_outra_proposta_nao_grava_capacidade(pergunta: str) -> None:
    """Revisao do PR #514 (rodada 1)."""
    c = await _conversa(pergunta)

    await c.turno("blz")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade is None


@pytest.mark.conversa
async def test_capacidade_unica_vira_uma_pergunta_so_e_o_serve_grava() -> None:
    """Caso real de 2026-12-22 (simulador): com uma capacidade so em estoque, a IA recebia "qual
    capacidade voce prefere?" com a data como alternativa e escreveu "essa capacidade atende ou
    prefere que eu veja para quando voce precisa dele?"."""
    c = await _conversa("Desse modelo só temos o de 256GB. Essa capacidade serve?")
    # o objetivo que vale e o do ultimo resultado (consultar_estoque)
    lido = str(c.llm.chamadas[1].mensagens[-1].blocos[-1])
    assert "Essa capacidade serve pra você?" in lido
    assert "Ou, se encaixar melhor no que ele disse" not in lido

    await c.turno("atende sim")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
