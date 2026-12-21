"""Partes do usado citadas numa fala e fala de "aparelho sem nada" (spec 071, T2)."""

from __future__ import annotations

import pytest

from app.domain.evidencia import ParteUsado, afirma_sem_avarias, partes_citadas

T, TR, C, B, CAM, P = (
    ParteUsado.TELA,
    ParteUsado.TRASEIRA,
    ParteUsado.CARCACA,
    ParteUsado.BATERIA,
    ParteUsado.CAMERA,
    ParteUsado.PECA,
)


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("a tela tá trincada", {T}),
        ("O display é original", {T, P}),
        ("a frente tá ok", {T}),
        ("a traseira quebrou", {TR}),
        ("o vidro traseiro tá ok", {TR}),
        ("o vidro de trás trincou", {TR}),
        ("riscou atrás", {TR}),
        ("a carcaça tem uns arranhões", {C}),
        ("as laterais estão amassadas", {C}),
        ("tem marca de uso", {C}),
        ("a bateria tá 87%", {B}),
        ("saúde 92 %", {B}),
        ("a câmera funciona", {CAM}),
        ("já troquei uma peça", {P}),
        ("a bateria foi trocada", {B, P}),
        ("já disse preto", set()),
        ("quero o 17 de 256", set()),
        ("o meu é um iPhone 13 de 256GB", set()),
    ],
)
def test_partes_citadas(texto: str, esperado: set[ParteUsado]) -> None:
    assert partes_citadas(texto) == frozenset(esperado)


def test_sem_acento_e_sem_caixa() -> None:
    assert partes_citadas("CARCAÇA e TELA") == frozenset({C, T})


@pytest.mark.parametrize(
    "fala",
    [
        "meu 13 tá perfeito, sem nada",
        "tá tudo ok",
        "Intacto",
        "zerado",
        "impecável",
        "sem nenhum risco",
        "nenhum arranhão",
        "não tem defeito nenhum",
        "tudo certo, sem trincado",
    ],
)
def test_afirma_sem_avarias(fala: str) -> None:
    assert afirma_sem_avarias(fala) is True


@pytest.mark.parametrize(
    "fala",
    [
        "não tá perfeito",
        "nao esta tudo ok",
        "já disse preto",
        "quero o 17",
        "tem um risco na lateral",
        "sim",
    ],
)
def test_nao_afirma_sem_avarias(fala: str) -> None:
    assert afirma_sem_avarias(fala) is False
