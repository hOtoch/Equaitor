""" "O mais barato" como resposta à pergunta das duas cores (spec 077, revisão do PR #515)."""

import pytest

from app.domain.escolha import escolhe_o_mais_barato


@pytest.mark.parametrize(
    "fala",
    [
        "o mais barato",
        "esse mais em conta",
        "quero o mais barato",
        "sim, o mais barato",
        "a cor mais barata",
        "mais barato",
    ],
)
def test_escolhe(fala: str) -> None:
    assert escolhe_o_mais_barato(fala)


@pytest.mark.parametrize(
    "fala",
    ["qual o mais barato?", "não quero o mais barato", "vi mais barato em outra loja", "sim"],
)
def test_nao_escolhe(fala: str) -> None:
    assert not escolhe_o_mais_barato(fala)
