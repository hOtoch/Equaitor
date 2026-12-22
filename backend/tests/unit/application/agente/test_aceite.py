"""parece_aceite: o cliente aceitou a ficha (e nao perguntou nem pediu desconto ou mudanca)."""

from __future__ import annotations

import pytest

from app.application.agente.aceite import parece_aceite


@pytest.mark.parametrize(
    "fala",
    [
        "sim", "Sim!", "SIM", "isso", "pode", "pode fechar", "Fechado", "fechado, pode ser assim!",
        "confirmo", "certo", "correto", "beleza", "bora", "ok", "OK!", "perfeito", "show", "👍",
        "Sim, tá tudo certo", "pode confirmar", "está correto sim", "sím", "isso mesmo", "✅",
        # aceite da opcao unica ("Serve para voce?"), caso real de 2026-12-19
        "pode ser", "serve", "serve sim",
        # o "sim" do jeito que o cliente fala (spec 076)
        "tá ótimo", "com certeza", "dá sim", "essa mesma", "quero sim", "vou querer",
        "por mim tudo bem", "tenho", "claro", "ss", "blz", "demorou", "de boa", "tranquilo",
        "suave", "tmj", "top", "legal", "massa", "ótimo", "maravilha", "adorei",
        "show, fechado então, obrigado",
    ],
)  # fmt: skip
def test_aceites(fala: str) -> None:
    assert parece_aceite(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "", "oi", "quanto fica em 10x?", "quanto fica em 10x", "tem desconto?", "não",
        "nao, errado",
        "sim mas queria desconto", "quero mais desconto", "pode ser em 12x", "e se for no pix?",
        "qual o endereço", "ok, mas tem brinde?", "sim, não precisa de mais nada",
        "mudar para pix", "pode dar uma capinha de brinde", "beleza, e a bateria?",
        "sim\nquanto custa o frete?", "tá caro, abaixa um pouco",
        # elogio ou giria com pergunta, negacao, desconto ou mudanca (spec 076)
        "top, tem outro?", "legal, mas queria outro", "serve?", "não serve", "quero desconto",
        "quero outro", "massa, e a garantia?",
    ],
)  # fmt: skip
def test_nao_aceites(fala: str) -> None:
    assert not parece_aceite(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "tá tudo certo, só confirmar o pedido então e mandar o link pra gente fechar isso!",
        "pode confirmar o pedido sim, tudo certo por aqui com a ficha toda",
        "confirma pra mim",
    ],
)
def test_aceites_longos_ou_com_confirmar(fala: str) -> None:
    """4a rodada real: o aceite com pedido do link foi recusado por ter mais de 12 palavras."""
    assert parece_aceite(fala)
