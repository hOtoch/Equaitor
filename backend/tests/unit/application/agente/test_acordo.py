"""Acordo: a cor sai em portugues para o cliente (spec 037)."""

from __future__ import annotations

from typing import Any

from app.application.agente.acordo import mensagem_fechamento
from app.domain.ficha import TipoPagamento


def _acordo(cor: str | None) -> dict[str, Any]:
    return {
        "aparelho": {
            "sku": "IP15-256-PINK",
            "modelo": "iPhone 15",
            "capacidade": "256GB",
            "cor": cor,
            "condicao": "novo",
        },
        "troca": {"status": "sem_troca", "aparelho_usado": "Sem aparelho na troca"},
        "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.100,00"},
        "pagamento": {"tipo": "pix", "parcelas": None, "bandeira": None, "entrada": None},
        "data_prevista": None,
        "informado": {"endereco": None, "horarios": None, "chave_pix": None},
    }


def test_cor_em_portugues() -> None:
    """Caso de 2026-12-14: o cadastro traz "Pink"; a mensagem final dizia "cor pink"."""
    texto = mensagem_fechamento(_acordo("Pink"), TipoPagamento.PIX)

    assert "iPhone 15 lacrado de 256GB, cor rosa." in texto
    assert "pink" not in texto.lower()


def test_nome_proprio_de_cor_fica_como_o_cadastro() -> None:
    texto = mensagem_fechamento(_acordo("Desert Titanium"), TipoPagamento.PIX)

    assert "cor Desert Titanium." in texto


def test_sem_cor_nao_cita_cor() -> None:
    texto = mensagem_fechamento(_acordo(None), TipoPagamento.PIX)

    assert "cor" not in texto.split("\n")[0]
