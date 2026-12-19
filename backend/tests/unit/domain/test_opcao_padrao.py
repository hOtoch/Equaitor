"""Opcao padrao e capacidade pelo uso (spec 066, EQ-515; dominio puro).

Decisao do dono (2026-12-19): "tanto faz" ou etapa ignorada assume a opcao mais em conta que
atende o uso (era a mais cara); a capacidade e deduzida pelo uso (fotos, videos e jogos: 256GB).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.estoque import Condicao, ItemEstoque
from app.domain.preco_aparelho import (
    CAPACIDADE_DO_USO_EXIGENTE,
    PrecoExato,
    capacidade_pelo_uso,
    decidir_preco,
    frase_assumida,
    opcao_padrao,
)
from app.domain.preferencia import CampoPreferencia
from app.domain.recomendacao import Uso, usos_de
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

CAP = CampoPreferencia.CAPACIDADE
COND = CampoPreferencia.CONDICAO
COR = CampoPreferencia.COR


def _item(
    sku: str,
    *,
    gb: int = 128,
    preco: int = 4800,
    cor: str | None = "Preto",
    condicao: Condicao = Condicao.NOVO,
    qtd: int = 2,
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=qtd,
        bateria_pct=80 if condicao is Condicao.SEMINOVO else None,
    )


# --- capacidade_pelo_uso -----------------------------------------------------------------------


@pytest.mark.parametrize("uso", [Uso.FOTOS, Uso.JOGOS, "fotos", "jogos"])
def test_uso_exigente_com_256_no_estoque_assume_256(uso: str) -> None:
    assert capacidade_pelo_uso({uso}, [128, 256, 512]) == 256


def test_sem_256_assume_a_menor_acima_dela() -> None:
    assert capacidade_pelo_uso({Uso.FOTOS}, [128, 512]) == 512
    assert capacidade_pelo_uso({Uso.FOTOS}, [128, 512, 1024]) == 512


def test_sem_nenhuma_de_256_para_cima_assume_a_maior() -> None:
    assert capacidade_pelo_uso({Uso.JOGOS}, [64, 128]) == 128
    assert capacidade_pelo_uso({Uso.FOTOS}, [64]) == 64


@pytest.mark.parametrize(
    "usos", [set(), {Uso.TRABALHO}, {Uso.PRESENTE}, {Uso.TRABALHO, Uso.PRESENTE}]
)
def test_outros_usos_ou_nenhum_nao_deduzem(usos: set[Uso]) -> None:
    assert capacidade_pelo_uso(usos, [128, 256, 512]) is None


def test_sem_disponiveis_nao_deduz() -> None:
    assert capacidade_pelo_uso({Uso.FOTOS}, []) is None


def test_uso_exigente_junto_de_outro_ainda_deduz() -> None:
    assert capacidade_pelo_uso(usos_de("trabalho e fotos"), [128, 256]) == 256


def test_a_constante_do_uso_exigente() -> None:
    assert CAPACIDADE_DO_USO_EXIGENTE == 256


# --- opcao_padrao ------------------------------------------------------------------------------


def test_capacidade_sem_uso_e_a_menor() -> None:
    itens = [_item("a", gb=256, preco=5000), _item("b", gb=128, preco=4000), _item("c", gb=512)]
    assert opcao_padrao(itens, CAP, ()).sku == "b"


def test_capacidade_com_uso_fotos_e_256() -> None:
    itens = [_item("a", gb=128), _item("b", gb=256, preco=5000), _item("c", gb=512, preco=6000)]
    assert opcao_padrao(itens, CAP, {Uso.FOTOS}).capacidade == Capacidade(256)
    assert opcao_padrao(itens, CAP, {Uso.TRABALHO}).capacidade == Capacidade(128)


def test_condicao_e_a_de_menor_preco() -> None:
    itens = [
        _item("novo", preco=5000),
        _item("semi", preco=4200, condicao=Condicao.SEMINOVO),
    ]
    assert opcao_padrao(itens, COND, ()).sku == "semi"


def test_cor_e_a_de_menor_preco() -> None:
    itens = [
        _item("preto", cor="Preto", preco=5000),
        _item("azul", cor="Azul", preco=4800),
        _item("rosa", cor="Rosa", preco=4900),
    ]
    assert opcao_padrao(itens, COR, ()).sku == "azul"


def test_cor_empate_de_preco_fica_com_a_de_mais_unidades_depois_a_ordem() -> None:
    itens = [
        _item("preto", cor="Preto", qtd=2),
        _item("azul", cor="Azul", qtd=6),
        _item("rosa", cor="Rosa", qtd=6),
    ]
    assert opcao_padrao(itens, COR, ()).sku == "azul"  # 6 unidades, antes da rosa na ordem


def test_opcao_padrao_sem_itens_levanta() -> None:
    with pytest.raises(ValueError):
        opcao_padrao([], COR, ())


# --- decidir_preco com o uso -------------------------------------------------------------------


def _decidir(itens: list[ItemEstoque], **kw: object) -> object:
    base: dict[str, object] = {
        "capacidade": None,
        "condicao": Condicao.NOVO,
        "cor": None,
        "data_respondida": True,
        "sem_preferencia": frozenset(),
        "vezes_cor_pedida": 0,
    }
    return decidir_preco(itens, **{**base, **kw})  # type: ignore[arg-type]


def test_preco_com_uso_fotos_assume_256_e_diz_que_veio_do_uso() -> None:
    itens = [_item("a", gb=128, preco=4000), _item("b", gb=256, preco=5000), _item("c", gb=512)]
    d = _decidir(itens, usos={Uso.FOTOS})
    assert isinstance(d, PrecoExato)
    assert d.item.sku == "b"
    assert d.assumidas == (CAP,)
    assert d.capacidade_pelo_uso is True


def test_preco_tanto_faz_na_capacidade_sem_uso_e_a_menor() -> None:
    itens = [_item("a", gb=128, preco=4000), _item("b", gb=256, preco=5000)]
    d = _decidir(itens, sem_preferencia=frozenset({CAP}))
    assert isinstance(d, PrecoExato)
    assert d.item.sku == "a"
    assert d.capacidade_pelo_uso is False


def test_preco_tanto_faz_na_capacidade_com_uso_fotos_e_256_mas_nao_e_do_uso() -> None:
    itens = [_item("a", gb=128, preco=4000), _item("b", gb=256, preco=5000)]
    d = _decidir(itens, sem_preferencia=frozenset({CAP}), usos={Uso.FOTOS})
    assert isinstance(d, PrecoExato)
    assert d.item.sku == "b"
    assert d.capacidade_pelo_uso is False


def test_preco_tanto_faz_na_condicao_assume_a_de_menor_preco() -> None:
    itens = [_item("novo", preco=5000), _item("semi", preco=4200, condicao=Condicao.SEMINOVO)]
    d = _decidir(
        itens, capacidade=Capacidade(128), condicao=None, sem_preferencia=frozenset({COND})
    )
    assert isinstance(d, PrecoExato)
    assert d.item.sku == "semi"
    assert d.assumidas == (COND,)


def test_preco_com_cor_assumida_sai_pela_de_menor_preco() -> None:
    itens = [_item("preto", cor="Preto", preco=5000), _item("azul", cor="Azul", preco=4800)]
    d = _decidir(
        itens, capacidade=Capacidade(128), vezes_cor_pedida=2, sem_preferencia=frozenset({COR})
    )
    assert isinstance(d, PrecoExato)
    assert d.cor_assumida is True
    assert d.item.sku == "azul"


def test_preco_sem_uso_decisivo_continua_pedindo_a_capacidade() -> None:
    from app.domain.preco_aparelho import FaltaDado

    itens = [_item("a", gb=128), _item("b", gb=256, preco=5000)]
    assert _decidir(itens, usos={Uso.TRABALHO}) == FaltaDado("capacidade")


def test_frase_assumida_da_capacidade_pelo_uso() -> None:
    frase = frase_assumida(CAP, _item("b", gb=256), pelo_uso=True)
    assert "256GB" in frase and "uso" in frase and "cara" not in frase
    assert "uso" not in frase_assumida(CAP, _item("b", gb=256))
