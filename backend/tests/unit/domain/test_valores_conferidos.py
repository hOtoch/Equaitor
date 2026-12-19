"""Conferidor de valores (spec 065, EQ-501): todo valor em reais da resposta tem origem.

A IA escreve as frases de preco; o cliente nunca pode ver valor errado. Valor exato: arredondado
conta como errado ("R$ 4.200,00" quando a ferramenta devolveu 4199.00).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.valores_conferidos import (
    frases_com_valor_sem_origem,
    valores_da_resposta,
    valores_do_cliente,
    valores_no_json,
    valores_permitidos,
    valores_sem_origem,
)

D = Decimal


# --- valores_da_resposta -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("sai por R$ 4.199,00 no Pix", (D("4199.00"),)),
        ("sai por R$4199 no Pix", (D("4199.00"),)),
        ("sai por R$ 399,9 a vista", (D("399.90"),)),
        ("sai por r$ 5.984,05", (D("5984.05"),)),
        ("sai por 4.199 no Pix", (D("4199.00"),)),
        ("sai por 4.199,00 no Pix", (D("4199.00"),)),
        ("12x de 399,90 sem juros", (D("399.90"),)),
        ("de R$ 4.199,00 em 12x de R$ 399,90", (D("4199.00"), D("399.90"))),
    ],
)
def test_acha_os_valores_com_e_sem_rs(texto: str, esperado: tuple[Decimal, ...]) -> None:
    assert valores_da_resposta(texto) == esperado


@pytest.mark.parametrize(
    "texto",
    [
        "iPhone 15 de 128GB",
        "o de 128 GB e 256GB",
        "em 12x sem juros",
        "bateria em 87%",
        "bateria em 87,5%",
        "posso te esperar às 14:30",
        "às 14h30 de 19/12/2026",
        "iPhone 15 Pro Max 256",
        "bateria de 5.000mAh",
        "cabo de 1,50 m",
        "Rua das Flores, 120, centro",
        "modelos 128,256,512GB",
        "a gente fala amanhã",
    ],
)
def test_nao_trata_como_dinheiro(texto: str) -> None:
    assert valores_da_resposta(texto) == ()


# --- valores_permitidos --------------------------------------------------------------------


def test_permitidos_junta_decimal_texto_e_json_com_duas_casas() -> None:
    permitidos = valores_permitidos(
        [D("4199"), "4199.5", "R$ 3.500,00"],
        ["399.90", "R$ 415,36 por mês"],
    )
    assert permitidos == frozenset(
        {D("4199.00"), D("4199.50"), D("3500.00"), D("399.90"), D("415.36")}
    )


def test_permitidos_ignora_lixo() -> None:
    assert valores_permitidos(["", "abc", "iPhone 15", "128GB"]) == frozenset()


# --- valores_sem_origem --------------------------------------------------------------------


def test_valor_exato_da_ferramenta_passa() -> None:
    permitidos = valores_permitidos(["4199.00"])
    assert valores_sem_origem("Sai por *R$ 4.199,00* no Pix.", permitidos) == ()


def test_arredondado_nao_bate() -> None:
    permitidos = valores_permitidos(["4199.00"])
    assert valores_sem_origem("Sai por R$ 4.200,00 no Pix.", permitidos) == (D("4200.00"),)
    assert valores_sem_origem("Sai por R$ 4.199,01.", permitidos) == (D("4199.01"),)


def test_so_os_sem_origem_voltam_sem_repetir() -> None:
    permitidos = valores_permitidos(["4199.00"])
    texto = "De R$ 4.500,00 por R$ 4.199,00; R$ 4.500,00 é o de tabela."
    assert valores_sem_origem(texto, permitidos) == (D("4500.00"),)


def test_sem_valor_no_texto_nao_falta_nada() -> None:
    assert valores_sem_origem("iPhone 15 de 128GB em 12x", frozenset()) == ()


# --- valores_do_cliente --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fala", "esperado"),
    [
        ("meu orçamento é 4000", {D("4000.00")}),
        ("o outro cobra R$ 3.899,90", {D("3899.90")}),
        ("uns 4 mil", {D("4000.00"), D("4.00")}),
        ("4,5 mil no máximo", {D("4500.00")}),
        ("até 5k", {D("5000.00"), D("5.00")}),
    ],
)
def test_valores_do_cliente(fala: str, esperado: set[Decimal]) -> None:
    assert esperado <= set(valores_do_cliente(fala))


# --- valores_no_json -----------------------------------------------------------------------


def test_valores_no_json_olha_as_folhas_do_resultado() -> None:
    saida = {
        "status": "preco",
        "preco_pix": "4199.00",
        "cartao": {"parcelas": 12, "valor_parcela": "399.90", "total": "4798.80"},
        "texto_pronto": "Sai por *R$ 4.199,00* no Pix. Quer ver a cor? bateria 87%",
        "itens": [{"sku": "IP15-128", "preco_pix": "R$ 4.100,00"}],
    }
    achados = set(valores_no_json(saida))
    assert {D("4199.00"), D("399.90"), D("4798.80"), D("4100.00")} <= achados
    assert D("12.00") not in achados  # inteiro solto (parcelas) nao e dinheiro
    assert D("87.00") not in achados


# --- frases_com_valor_sem_origem -----------------------------------------------------------


def test_frases_com_valor_sem_origem() -> None:
    permitidos = valores_permitidos(["4199.00"])
    texto = "Ótima escolha! Sai por R$ 4.199,00 no Pix. Com a troca fica R$ 3.100,00. Quer fechar?"
    assert frases_com_valor_sem_origem(texto, permitidos) == ("Com a troca fica R$ 3.100,00.",)
