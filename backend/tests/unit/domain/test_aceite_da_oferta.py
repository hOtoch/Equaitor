"""Aceite da oferta (spec 077, EQ-609): o cliente quer fechar? que forma de pagamento perguntou?

Caso real de 2026-12-22 (simulador): "quanto fica em 5x?" e "mas e a vista?" recebiam a ficha, e
"se eu comprar a vista voces fazem um desconto?" era calculado em 5x.
"""

from __future__ import annotations

import pytest

from app.domain.aceite_da_oferta import (
    FormaPerguntada,
    PedidoDeForma,
    forma_perguntada,
    quer_fechar,
    sem_a_forma,
)

A_VISTA = PedidoDeForma(FormaPerguntada.A_VISTA)
DEBITO = PedidoDeForma(FormaPerguntada.DEBITO)
EM_5X = PedidoDeForma(FormaPerguntada.CREDITO, 5)


def _credito(parcelas: int | None = None) -> PedidoDeForma:
    return PedidoDeForma(FormaPerguntada.CREDITO, parcelas)


@pytest.mark.parametrize(
    ("fala", "esperado"),
    [
        # a conversa de 2026-12-22
        ("quanto fica em 5x?", EM_5X),
        ("se eu comprar à vista vocês fazem um desconto?", A_VISTA),
        ("mas e à vista?", A_VISTA),
        ("no pix", A_VISTA),
        ("PIX", A_VISTA),
        ("em dinheiro", A_VISTA),
        ("e avista, quanto sai?", A_VISTA),
        ("à vista no pix", A_VISTA),
        ("no débito", DEBITO),
        ("cartão de débito", DEBITO),
        ("à vista no débito", DEBITO),
        ("parcelado em 5 vezes", EM_5X),
        ("5 x no cartão de crédito", EM_5X),
        ("pode ser em 5", EM_5X),
        ("no cartão", _credito()),
        ("dá pra parcelar?", _credito()),
        ("e em 10x?", _credito(10)),
        ("não, no pix", A_VISTA),
        ("não quero no pix, quero em 5x", EM_5X),
        ("não quero parcelar\nà vista", A_VISTA),
        ("sem entrada, em 5x", EM_5X),
        ("sem parcelar, no pix", A_VISTA),
    ],
)
def test_forma_perguntada(fala: str, esperado: PedidoDeForma) -> None:
    assert forma_perguntada(fala) == esperado


@pytest.mark.parametrize(
    "fala",
    [
        "",
        "oi",
        "vocês têm o iphone de 128gb?",
        "à vista ou em 5x?",
        "pix ou débito",
        "em 5x ou em 10x?",
        "à vista no cartão",
        "não quero parcelar",
        "não é no pix",
        "quero sem parcelar",
        "1000 de entrada e o resto em 5x",
        "chego aí em 10 minutos",
        "tô sem dinheiro",
    ],
)
def test_sem_uma_forma_unica(fala: str) -> None:
    assert forma_perguntada(fala) is None


@pytest.mark.parametrize(
    "fala",
    [
        "fecho no pix",
        "Fecho no Pix!",
        "vou levar",
        "pode fechar em 5x",
        "pode ser em 5x, vou levar",
        "quero fechar",
        "vamos fechar então",
        "bora fechar",
        "então fechado, no pix",
        "eu levo",
        "fico com esse",
        "fecho em 5x sem juros",
    ],
)
def test_quer_fechar(fala: str) -> None:
    assert quer_fechar(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "",
        "sim",
        "pix",
        "no pix",
        "em 5x",
        "quanto fica em 5x?",
        "se eu comprar à vista vocês fazem um desconto?",
        "fecho no pix?",
        "não vou levar",
        "não fecho no pix",
        "vou levar não",
        "se fizer 3.000 eu fecho",
        "fecho se tiver na cor preta",
        "fecho por 3.000",
        "fecho com desconto",
        "fecho com a capinha de brinde",
        "vou levar mas queria ver a cor",
        "acho que vou levar",
        "vou pensar em fechar",
        "depois eu fecho",
        "vou levar meu celular aí pra avaliar",
        "vou fechar em outra loja",
        "pode levar lá em casa",
        "fecho no pix com 100 a menos",
        "fecho com entrega grátis",
        "quanto preciso pra fechar no pix",
        "vocês fecham que horas",
        "quero comprar um iphone",
    ],
)
def test_nao_quer_fechar(fala: str) -> None:
    assert not quer_fechar(fala)


@pytest.mark.parametrize(
    ("fala", "forma", "resto"),
    [
        ("pode ser em 5x", EM_5X, "pode ser"),
        ("pode ser em 5x no cartão", EM_5X, "pode ser"),
        ("sim, no pix 👍", A_VISTA, "sim, 👍"),
        ("sim", None, "sim"),
    ],
)
def test_sem_a_forma_tira_a_forma_da_oferta(
    fala: str, forma: PedidoDeForma | None, resto: str
) -> None:
    tirada = sem_a_forma(fala, forma)
    assert tirada is not None and " ".join(tirada.split()) == resto


@pytest.mark.parametrize(
    ("fala", "forma"),
    [
        ("pode ser em 10x", EM_5X),
        ("pode ser em 10", EM_5X),
        ("pode ser no pix", EM_5X),
        ("pode ser no cartão", DEBITO),
        ("pode ser em 5x com entrada", EM_5X),
        ("pode ser no pix", None),
        ("pode ser em 5x", _credito()),
    ],
)
def test_sem_a_forma_de_outra_forma_e_none(fala: str, forma: PedidoDeForma | None) -> None:
    assert sem_a_forma(fala, forma) is None


@pytest.mark.parametrize(
    "fala",
    [
        # revisao do PR #515: data e quantidade nao sao parcelas
        "compro em 10 de janeiro",
        "compro em 10/01",
        "sim, passo aí em 10/01",
        "vi em 2 lojas mais barato, faz desconto?",
        "em 3 semanas eu compro",
        "recebo em 5.000",
        "chego em 10 minutinhos",
        "somos em 4 pessoas",
        "vi em 2 ou 3 lojas",
        "vi em 2, 3 lojas",
        "chego em 10",
        "em 10 min tô aí",
        "quanto fica em 10 ou 12x?",
        "em 5 ou em 10x?",
        "em 5 ou 10?",
        "passo aí em 10 do 1",
    ],
)
def test_numero_solto_de_outra_coisa_nao_e_parcela(fala: str) -> None:
    assert forma_perguntada(fala) is None


@pytest.mark.parametrize(
    "fala",
    [
        "em 5",
        "pode ser em 5?",
        "em 5, por favor",
        "quanto fica em 5 no cartão?",
        "em 5 sem juros",
        "em 5 mesmo",
        "e em 5 fica quanto?",
        "fecho em 5 hoje",
        "pode ser em 5 né",
        "em 5 pra mim tá bom",
        "em 5 vocês fazem?",
        "em 5 de 700",
    ],
)
def test_numero_solto_no_fim_da_oracao_e_parcela(fala: str) -> None:
    assert forma_perguntada(fala) == EM_5X
