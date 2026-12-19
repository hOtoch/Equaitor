"""Spec 065 (EQ-502): a ficha de confirmacao e o fechamento dizem "lacrado" para aparelho novo.

O dado `condicao` continua `novo` (so o texto que vai ao cliente muda); seminovo segue seminovo,
como a IA fala desde a spec 063.
"""

from __future__ import annotations

from typing import Any

from app.application.agente.acordo import ficha_confirmacao, mensagem_fechamento
from app.application.agente.estado import EstadoAtendimento
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.valores import Capacidade, ModeloAparelho


def _aparelho(condicao: str) -> dict[str, Any]:
    return {
        "sku": "IP15-256-ROSA",
        "modelo": "iPhone 15",
        "capacidade": "256GB",
        "cor": "Rosa",
        "condicao": condicao,
    }


def _acordo(condicao: str) -> dict[str, Any]:
    return {
        "aparelho": _aparelho(condicao),
        "troca": {"status": "sem_troca", "aparelho_usado": "Sem aparelho na troca"},
        "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.100,00"},
        "pagamento": {"tipo": "pix", "parcelas": None, "bandeira": None, "entrada": None},
        "data_prevista": None,
        "informado": {"endereco": None, "horarios": None, "chave_pix": None},
    }


def _estado() -> EstadoAtendimento:
    ficha = (
        Ficha.vazia()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 15"),
            capacidade=Capacidade(256),
            cor="Rosa",
            sku_estoque_confirmado="IP15-256-ROSA",
        )
        .com(tem_troca=False)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )
    return EstadoAtendimento(ficha=ficha)


def _proposta(condicao: str) -> dict[str, Any]:
    return {
        "aparelho": _aparelho(condicao),
        "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.100,00"},
        "troca": {"status": "sem_troca"},
    }


def test_ficha_de_aparelho_novo_diz_lacrado() -> None:
    texto = ficha_confirmacao(_estado(), _proposta("novo"))

    assert "iPhone 15 lacrado de 256GB, cor rosa." in texto
    assert " novo" not in texto


def test_fechamento_de_aparelho_novo_diz_lacrado() -> None:
    texto = mensagem_fechamento(_acordo("novo"), TipoPagamento.PIX)

    assert "Resumo do seu pedido: iPhone 15 lacrado de 256GB, cor rosa." in texto
    assert " novo" not in texto


def test_seminovo_continua_seminovo_na_ficha_e_no_fechamento() -> None:
    ficha = ficha_confirmacao(_estado(), _proposta("seminovo"))
    fechamento = mensagem_fechamento(_acordo("seminovo"), TipoPagamento.PIX)

    assert "iPhone 15 seminovo de 256GB" in ficha
    assert "iPhone 15 seminovo de 256GB" in fechamento
    assert "lacrado" not in ficha + fechamento
