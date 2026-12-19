"""Preco no 2o pedido e "a partir de" (spec 059, EQ-459): dominio puro.

Caso real de 2026-12-17: o cliente pediu o preco do iPhone 16 duas vezes e a IA seguiu
segurando o valor ate a data. Agora o 1o pedido espera (produto definido e data) e o 2o libera:
o valor exato quando o produto esta definido, ou o "a partir de" (o menor preco entre as opcoes
que batem) quando falta capacidade, condicao ou cor.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.preco_aparelho import (
    APartirDe,
    DecisaoPreco,
    FaltaDado,
    PrecoExato,
    decidir_preco,
    libera_no_segundo_pedido,
    menor_preco,
)
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


def _item(
    sku: str,
    *,
    cor: str | None = "Preto",
    gb: int = 128,
    preco: int = 4299,
    condicao: Condicao = Condicao.NOVO,
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=2,
        bateria_pct=80 if condicao is Condicao.SEMINOVO else None,
    )


def _decidir(itens: list[ItemEstoque], **kw: Any) -> DecisaoPreco:
    base: dict[str, Any] = {
        "capacidade": Capacidade(128),
        "condicao": Condicao.NOVO,
        "cor": None,
        "data_respondida": True,
        "sem_preferencia": frozenset(),
        "vezes_cor_pedida": 0,
        "segundo_pedido": True,
    }
    return decidir_preco(itens, **{**base, **kw})


# --- libera_no_segundo_pedido ------------------------------------------------------------------


@pytest.mark.parametrize(("pedidos", "libera"), [(0, False), (1, False), (2, True), (5, True)])
def test_libera_a_partir_do_segundo_pedido(pedidos: int, libera: bool) -> None:
    assert libera_no_segundo_pedido(pedidos) is libera


# --- menor_preco -------------------------------------------------------------------------------


def test_menor_preco_e_o_item_mais_barato() -> None:
    caro, barato = _item("caro", gb=256, preco=4999), _item("barato", gb=128, preco=4299)
    assert menor_preco([caro, barato]).sku == "barato"


def test_menor_preco_no_empate_fica_a_menor_capacidade() -> None:
    a, b = _item("b256", gb=256, preco=4299), _item("a128", gb=128, preco=4299)
    assert menor_preco([a, b]).sku == "a128"


def test_menor_preco_ignora_a_cor_recusada() -> None:
    """O cliente disse "nada de preto": o preto mais barato nao vira o "a partir de"."""
    preto = _item("preto", cor="Preto", preco=4299)
    azul = _item("azul", cor="Azul", preco=4399)
    assert menor_preco([preto, azul], cores_recusadas=("preto",)).sku == "azul"


def test_menor_preco_com_so_cores_recusadas_usa_todas() -> None:
    preto = _item("preto", cor="Preto", preco=4299)
    assert menor_preco([preto], cores_recusadas=("preto",)).sku == "preto"


def test_menor_preco_sem_itens_levanta() -> None:
    with pytest.raises(ValueError):
        menor_preco([])


# --- decidir_preco com segundo_pedido ----------------------------------------------------------


def test_segundo_pedido_sem_capacidade_vira_a_partir_de() -> None:
    itens = [_item("a128", gb=128, preco=4299), _item("a256", gb=256, preco=4999)]
    decisao = _decidir(itens, capacidade=None)
    assert isinstance(decisao, APartirDe)
    assert decisao.item.sku == "a128"
    assert decisao.falta == "capacidade"


def test_primeiro_pedido_sem_capacidade_continua_pedindo() -> None:
    itens = [_item("a128", gb=128), _item("a256", gb=256, preco=4999)]
    assert _decidir(itens, capacidade=None, segundo_pedido=False) == FaltaDado("capacidade")


def test_segundo_pedido_sem_condicao_vira_a_partir_de() -> None:
    itens = [
        _item("novo", preco=4800),
        _item("semi", preco=4100, condicao=Condicao.SEMINOVO),
    ]
    decisao = _decidir(itens, condicao=None)
    assert isinstance(decisao, APartirDe)
    assert (decisao.item.sku, decisao.falta) == ("semi", "condicao")


def test_segundo_pedido_com_cores_de_precos_diferentes_vira_a_partir_de() -> None:
    itens = [_item("preto", cor="Preto", preco=4399), _item("rosa", cor="Rosa", preco=4299)]
    decisao = _decidir(itens)
    assert isinstance(decisao, APartirDe)
    assert (decisao.item.sku, decisao.falta) == ("rosa", "cor")


def test_a_partir_de_da_cor_nao_usa_a_cor_recusada() -> None:
    """O estoque ja chega sem a cor recusada (`sem_cores_recusadas`): o mais barato e o azul."""
    itens = [_item("azul", cor="Azul", preco=4399), _item("rosa", cor="Rosa", preco=4499)]
    decisao = _decidir(itens)
    assert isinstance(decisao, APartirDe)
    assert decisao.item.sku == "azul"


def test_a_partir_de_pergunta_primeiro_a_capacidade_depois_a_condicao_depois_a_cor() -> None:
    itens = [
        _item("a", gb=128, preco=4299, cor="Preto"),
        _item("b", gb=256, preco=4999, cor="Rosa"),
        _item("c", gb=256, preco=4100, condicao=Condicao.SEMINOVO, cor="Azul"),
    ]
    sem_tudo = _decidir(itens, capacidade=None, condicao=None)
    assert isinstance(sem_tudo, APartirDe) and sem_tudo.falta == "capacidade"
    # com a capacidade dita e a condicao nao: a condicao
    sem_condicao = _decidir(itens, capacidade=Capacidade(256), condicao=None)
    assert isinstance(sem_condicao, APartirDe)
    assert (sem_condicao.item.sku, sem_condicao.falta) == ("c", "condicao")


def test_segundo_pedido_sem_data_sai_o_valor_exato() -> None:
    itens = [_item("a", preco=4299)]
    decisao = _decidir(itens, data_respondida=False)
    assert isinstance(decisao, PrecoExato)
    assert decisao.item.sku == "a"


def test_primeiro_pedido_sem_data_continua_travado() -> None:
    assert _decidir([_item("a")], data_respondida=False, segundo_pedido=False) == FaltaDado("data")


def test_segundo_pedido_sem_data_e_sem_capacidade_ainda_e_a_partir_de() -> None:
    itens = [_item("a128", gb=128), _item("a256", gb=256, preco=4999)]
    decisao = _decidir(itens, capacidade=None, data_respondida=False)
    assert isinstance(decisao, APartirDe)
    assert decisao.falta == "capacidade"


def test_segundo_pedido_nao_vence_a_pergunta_do_uso() -> None:
    itens = [_item("a128", gb=128), _item("a256", gb=256, preco=4999)]
    assert _decidir(itens, capacidade=None, perguntar_uso=True) == FaltaDado("uso")


def test_segundo_pedido_com_tanto_faz_segue_pela_opcao_padrao() -> None:
    """Quem disse "tanto faz" ja escolheu: nao e "a partir de", e a opcao padrao (spec 037 e 066:
    a mais em conta)."""
    itens = [_item("a128", gb=128, preco=4299), _item("a256", gb=256, preco=4999)]
    decisao = _decidir(
        itens, capacidade=None, sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE})
    )
    assert isinstance(decisao, PrecoExato)
    assert decisao.item.sku == "a128"


def test_segundo_pedido_com_tudo_definido_e_o_mesmo_valor_exato_de_antes() -> None:
    itens = [_item("a", cor="Preto", preco=4299)]
    assert _decidir(itens, cor="Preto") == _decidir(itens, cor="Preto", segundo_pedido=False)
