"""Apoio dos testes de turno inteiro (spec 065, EQ-503): a frase do preco que a IA escreve.

`consultar_preco` nao devolve mais `texto_pronto`: a IA escreve a frase com as palavras dela a
partir dos dados. Os FakeLLM dos testes fazem o mesmo, com os valores exatos do resultado.
"""

from __future__ import annotations

from typing import Any


def frase_do_preco(resultado: dict[str, Any]) -> str:
    """Uma frase de preco a partir dos dados do resultado de `consultar_preco` (status `preco`)."""
    aparelho = resultado["aparelho"]
    frase = f"O {aparelho['modelo']} {aparelho['capacidade']} {aparelho['condicao']}"
    if aparelho.get("cor"):
        frase += f", na cor {aparelho['cor']}"
    frase += f", sai por *{resultado['preco_pix']}* à vista no Pix"
    cartao = resultado.get("cartao")
    if cartao:
        frase += f", ou {cartao['parcelas']}x de {cartao['valor_parcela']} no cartão"
    return frase + "."
