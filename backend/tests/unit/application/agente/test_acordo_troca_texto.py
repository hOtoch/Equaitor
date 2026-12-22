"""Texto da troca na ficha de confirmacao e no fechamento (avaliacao local do dono, 2026-12-19).

Caso real: com a loja que nao mostra o valor do usado, a ficha dizia "Troca do seu iPhone 13
256GB: já descontada" e, embaixo, "Valor final, já descontada a troca: R$ 3.989,05 à vista no
Pix" ("já descontada" duas vezes, cara de formulario). Agora: uma linha so, "Com o seu iPhone 13
256GB na troca, fica R$ 3.989,05 à vista no Pix"; com o valor visivel, "Seu iPhone 13 256GB entra
na troca por R$ ..." e "Fica R$ ... à vista no Pix".
"""

from __future__ import annotations

from typing import Any

from app.application.agente.acordo import mensagem_fechamento
from app.domain.ficha import TipoPagamento


def _acordo(troca: dict[str, Any], desconto: str | None = None) -> dict[str, Any]:
    acordo: dict[str, Any] = {
        "aparelho": {
            "sku": "IP16-128-PRE",
            "modelo": "iPhone 16",
            "capacidade": "128GB",
            "cor": "Preto",
            "condicao": "novo",
        },
        "troca": troca,
        "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.989,05"},
        "pagamento": {"tipo": "pix", "parcelas": None, "bandeira": None, "entrada": None},
        "data_prevista": None,
        "informado": {"endereco": None, "horarios": None, "chave_pix": None},
    }
    if desconto is not None:
        acordo["desconto"] = {"negociado": desconto, "oportunidade_unica": None, "total": desconto}
    return acordo


_SEM_VALOR = {
    "status": "avaliada",
    "valor": "R$ 1.500,00",
    "mostrar_valor": False,
    "aparelho_usado": "iPhone 13 256GB",
}
_COM_VALOR = {**_SEM_VALOR, "mostrar_valor": True}


def test_caso_real_2026_12_19_troca_sem_valor_numa_linha_so() -> None:
    texto = mensagem_fechamento(_acordo(_SEM_VALOR), TipoPagamento.PIX)
    assert "Com o seu iPhone 13 256GB na troca, fica R$ 3.989,05 à vista no Pix" in texto
    assert "já descontada" not in texto
    assert "R$ 1.500,00" not in texto


def test_troca_com_valor_visivel() -> None:
    texto = mensagem_fechamento(_acordo(_COM_VALOR), TipoPagamento.PIX)
    assert (
        "Seu iPhone 13 256GB entra na troca por R$ 1.500,00\nFica R$ 3.989,05 à vista no Pix"
    ) in texto
    assert "já descontada" not in texto


def test_desconto_nao_aparece_antes_do_valor_final() -> None:
    texto = mensagem_fechamento(_acordo(_SEM_VALOR, "R$ 100,00"), TipoPagamento.PIX)
    assert "Com o seu iPhone 13 256GB na troca, fica R$ 3.989,05 à vista no Pix" in texto
    assert "esconto" not in texto and "R$ 100,00" not in texto
