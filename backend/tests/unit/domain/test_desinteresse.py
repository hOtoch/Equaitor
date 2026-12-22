"""Desinteresse e pedido de desconto na fala do cliente (spec 023).

Rodada 4 (2026-12-09): o cliente reclamava do preco e a IA nao oferecia a cor mais barata. O
codigo detecta a fala; o gancho do turno usa a mesma funcao para pedido de desconto explicito.
"""

from __future__ import annotations

import pytest

from app.domain.desinteresse import mostra_desinteresse, pede_desconto, pergunta_do_desconto_dado


@pytest.mark.parametrize(
    "texto",
    [
        "Nossa, achei caro",
        "ta muito caro",
        "Tá muito salgado",
        "esse valor tá puxado",
        "ficou puxado pra mim",
        "vou pensar",
        "Vou pensar e te falo",
        "vou ter que pensar melhor",
        "não compensa",
        "nao compensa pra mim",
        "fora do orçamento",
        "ficou fora do orcamento",
        "tá muito",
        "ta muito alto",
        "muito alto isso",
        "preço alto demais",
        "CARO DEMAIS",
        "achei meio salgado",
        # pedido de desconto explicito
        "tem desconto?",
        "Tem algum desconto?",
        "faz por menos?",
        "consegue melhorar?",
        "consegue melhorar esse preço",
        "abaixa um pouco?",
        "dá pra abaixar?",
        "me dá um desconto",
        # caso de 2026-12-11 (iPhone 15 Pro Max com iPhone 12 na troca, preço com troca R$ 3.470)
        "3.470 tá puxado",
        "tá pesado esse valor",
        "achei caro demais",
        "ficou salgado",
    ],
)
def test_detecta_desinteresse_e_pedido_de_desconto(texto: str) -> None:
    assert mostra_desinteresse(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "não achei caro",
        "nao achei caro",
        "não é caro",
        "nao ta caro",
        "não está caro, gostei",
        "achei barato",
        "tá muito bom",
        "ta muito legal esse aparelho",
        "quero o iPhone 15",
        "qual o preço do 15 Pro?",
        "pode ser no pix",
        "gostei, vou levar",
        "caro amigo, tudo bem?",
        "sem desconto mesmo, quero levar",
        "não quero desconto",
        "",
        "   ",
    ],
)
def test_nao_dispara_em_frases_neutras_ou_positivas(texto: str) -> None:
    assert mostra_desinteresse(texto) is False


@pytest.mark.parametrize(
    "fala",
    [
        "quanto vocês deram de desconto?",
        "quanto de desconto vcs deram?",
        "quanto foi o desconto?",
        "de quanto foi o desconto?",
        "qual foi o desconto?",
        "quanto você me deu de desconto?",
        "esse valor já tá com desconto?",
        "já está com o desconto?",
        "quanto ficou de desconto?",
        "vocês deram quanto de desconto?",
        "quanto que vocês deram de desconto?",
        "qual desconto vocês deram?",
        "qual foi o valor do desconto?",
        "quanto eu ganhei de desconto?",
        "quantos % de desconto vocês deram?",
    ],
)
def test_pergunta_do_desconto_dado_nao_e_pedido(fala: str) -> None:
    """PRD 077: a IA diz que o valor ja e o final; nenhum degrau novo (revisao do PR #515)."""
    assert pergunta_do_desconto_dado(fala)
    assert not pede_desconto(fala)
    assert not mostra_desinteresse(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "quanto vocês dão de desconto?",
        "quanto consegue de desconto?",
        "tem desconto?",
        "qual o desconto à vista?",
        "já tá com desconto? consegue melhorar?",
        "quanto vocês deram de desconto? dá mais um desconto",
        "vocês já deram desconto, quanto mais de desconto dá?",
        "deram desconto pro meu amigo",
        "quanto dá de desconto?",
    ],
)
def test_pedido_de_desconto_continua_pedido(fala: str) -> None:
    assert pede_desconto(fala)
