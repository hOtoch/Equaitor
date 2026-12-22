"""Conversa do vocabulario unico de "sim" (spec 076, EQ-600): a giria confirma o pedido e "serve"
responde a pergunta. Ferramentas e ganchos reais, LLM fake.

Caso real de 2026-12-22 (simulador): a IA perguntou "Essa capacidade serve para o presente?", o
cliente respondeu "serve" e o turno trouxe a nota "nao respondeu a pergunta da capacidade".
"""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada

from .apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    texto,
)


def _sistema(c: Cenario, indice: int) -> str:
    """As mensagens de sistema da chamada `indice` ao LLM (estado e notas do turno)."""
    return " ".join(
        getattr(b, "texto", "")
        for m in c.llm.chamadas[indice].mensagens
        if m.papel == "system"
        for b in m.blocos
    )


@pytest.mark.conversa
async def test_serve_responde_a_pergunta_da_capacidade() -> None:
    c = await criar_cenario(
        [
            texto("Não, desse modelo só temos 256GB. Essa capacidade serve para o presente?"),
            texto("Perfeito! Para quando é o presente?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
    )
    await c.turno("tem o iphone 16 de 512gb?")

    await c.turno("serve")

    assert "não respondeu à pergunta da capacidade" not in _sistema(c, 1)


@pytest.mark.conversa
@pytest.mark.parametrize("aceite", ["demorou", "top"])
async def test_giria_e_elogio_confirmam_a_ficha_mostrada(aceite: str) -> None:
    compra = {**COMPRA_HOJE_12X, "parcelas": 10}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", INTERESSE_16),
                    chamada("a2", "consultar_estoque", INTERESSE_16),
                    chamada("a3", "registrar_usado", {"tem_troca": False}),
                    chamada("a4", "registrar_compra", compra),
                    chamada("a5", "calcular_proposta", None),
                ]
            ),
            texto("Vamos prosseguir com essa oferta?"),
            RespostaRoteirizada(chamadas=[chamada("a6", "calcular_proposta", None)]),
            texto("segue"),
            RespostaRoteirizada(chamadas=[chamada("b1", "confirmar_pedido", None)]),
            texto("Pedido confirmado."),
        ]
    )
    await c.turno("quero o iphone 16 128 preto, sem troca, crédito mastercard em 10x, hoje")
    await c.turno("sim")
    assert c.canal.textos[1].startswith("Confere seu pedido:")

    await c.turno(aceite)

    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).pedido_confirmado
