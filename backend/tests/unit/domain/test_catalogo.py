"""Catalogo: normalizacao de cor, escassez verdadeira e equivalentes quando nao tem (sem IO)."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.catalogo import (
    Faixa,
    ano_lancamento,
    chave_cor,
    equivalentes,
    faixa_do_modelo,
    inferir_marca,
    normalizar_cor,
    parecidos_com_capacidade,
)
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

IP15 = ModeloAparelho.de("iPhone 15")
IP16_PRO = ModeloAparelho.de("iPhone 16 Pro")


# --- normalizar_cor ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Deserte Titanium", "Desert Titanium"),  # erro de digitacao vindo do ERP
        ("desert titanium", "Desert Titanium"),
        ("Titânio Deserto", "Desert Titanium"),  # portugues
        ("titanio natural", "Natural Titanium"),
        ("Titanium Natural", "Natural Titanium"),  # ordem trocada
        ("Tit. Natural", "Natural Titanium"),  # abreviacao
        ("  PRETO  ", "Black"),
        ("Branco", "White"),
        ("Azul Sierra", "Sierra Blue"),
        ("Rosa", "Pink"),
        ("Midnigth", "Midnight"),  # digitacao
        ("Cinza Espacial", "Space Gray"),
        ("Space Grey", "Space Gray"),
    ],
)
def test_normalizar_cor_aliases_e_digitacao(texto: str, esperado: str) -> None:
    r = normalizar_cor(texto, IP15)
    assert r.nome == esperado
    assert r.conhecida


def test_cor_com_modelo_usa_a_paleta_oficial_do_modelo() -> None:
    # "Preto" no 16 Pro e o titanio preto; no 15 comum e so Black
    assert normalizar_cor("Preto", IP16_PRO).nome == "Black Titanium"
    assert normalizar_cor("Preto", IP15).nome == "Black"
    # nome explicito do fabricante nao e trocado por outro da paleta
    assert normalizar_cor("Silver", IP16_PRO).nome == "Silver"


def test_cor_desconhecida_fica_como_veio_e_nao_e_corrigida_a_forca() -> None:
    r = normalizar_cor("  Xablau   Cintilante ", IP15)
    assert r.nome == "Xablau Cintilante"
    assert not r.conhecida
    assert r.informada


def test_cor_ambigua_entre_duas_canonicas_fica_desconhecida() -> None:
    # "Blu" esta a 1 de edicao de "Blue" e de "Blu"... mas curta demais: so exato
    assert not normalizar_cor("Blx", IP15).conhecida
    assert not normalizar_cor("Re", IP15).conhecida


def test_cor_curta_vira_a_unica_cor_da_paleta_que_a_contem() -> None:
    """Teste de 2026-12-05: "Desert" e "Desert Titanium" saiam como duas cores no iPhone 16 Pro."""
    r = normalizar_cor("Desert", IP16_PRO)
    assert r.nome == "Desert Titanium"
    assert r.conhecida
    assert chave_cor("Desert", IP16_PRO) == chave_cor("Desert Titanium", IP16_PRO)
    assert normalizar_cor("natural", IP16_PRO).nome == "Natural Titanium"
    assert normalizar_cor(r.nome, IP16_PRO).nome == r.nome  # idempotente


def test_cor_curta_ambigua_na_paleta_fica_desconhecida() -> None:
    # "Titanium" esta contida em quatro cores do 16 Pro: nao escolhe nenhuma
    r = normalizar_cor("Titanium", IP16_PRO)
    assert not r.conhecida
    assert r.nome == "Titanium"


def test_cor_curta_sem_paleta_do_modelo_nao_e_inventada() -> None:
    assert not normalizar_cor("Desert", IP15).conhecida
    assert not normalizar_cor("Desert", ModeloAparelho.de("Galaxy S24", "Samsung")).conhecida


@pytest.mark.parametrize("texto", ["", "   ", "não informada", "Não Informada"])
def test_cor_nao_informada_nao_e_cor_desconhecida(texto: str) -> None:
    r = normalizar_cor(texto, IP15)
    assert not r.informada
    assert not r.conhecida


def test_corrigida_marca_so_quando_o_nome_muda() -> None:
    assert normalizar_cor("Deserte Titanium", IP16_PRO).corrigida
    assert not normalizar_cor("Desert Titanium", IP16_PRO).corrigida


@given(st.text(max_size=40))
def test_normalizar_e_idempotente(texto: str) -> None:
    uma = normalizar_cor(texto, IP15)
    duas = normalizar_cor(uma.nome, IP15)
    assert duas.nome == uma.nome
    assert duas.conhecida == uma.conhecida or not uma.informada


# --- faixa e marca -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("nome", "marca", "faixa"),
    [
        ("iPhone 16 Pro Max", "Apple", Faixa.TOPO),
        ("iPhone 15 Pro", "Apple", Faixa.TOPO),
        ("iPhone 16", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone 15 Plus", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone 11", "Apple", Faixa.ENTRADA),
        ("iPhone SE (2ª ou 3ª geração)", "Apple", Faixa.ENTRADA),
        ("Galaxy S24 Ultra", "Samsung", Faixa.TOPO),
        ("Samsung S24 Ultra", "Samsung", Faixa.TOPO),
        ("Galaxy S23", "Samsung", Faixa.TOPO),
        ("Galaxy A07 4G", "Samsung", Faixa.ENTRADA),
        ("Moto G54", "Motorola", Faixa.ENTRADA),
        ("Galaxy A21s", "Samsung", Faixa.ENTRADA),
        ("Galaxy A55", "Samsung", Faixa.INTERMEDIARIO),
        ("Galaxy A75", "Samsung", Faixa.INTERMEDIARIO),
        ("Galaxy A15", "Samsung", Faixa.ENTRADA),
        ("Galaxy A32", "Samsung", Faixa.ENTRADA),
        ("Galaxy S24", "Samsung", Faixa.TOPO),
        ("Galaxy S24 FE", "Samsung", Faixa.INTERMEDIARIO),
        ("Galaxy S23 Fe", "Samsung", Faixa.INTERMEDIARIO),
        ("Galaxy S10", "Samsung", Faixa.TOPO),
        ("Galaxy Z Flip5", "Samsung", Faixa.TOPO),
        ("Galaxy Z Fold6", "Samsung", Faixa.TOPO),
        ("Galaxy Note 20", "Samsung", Faixa.TOPO),
        ("Galaxy M34", "Samsung", Faixa.ENTRADA),
        ("Galaxy F54", "Samsung", Faixa.ENTRADA),
        ("iPhone 16 Plus", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone Air", "Apple", Faixa.INTERMEDIARIO),
        ("iPhone 16e", "Apple", Faixa.ENTRADA),
        ("iPhone 12 mini", "Apple", Faixa.ENTRADA),
        ("iPhone 8", "Apple", Faixa.ENTRADA),
        ("iPhone 13 Pro Max", "Apple", Faixa.TOPO),
    ],
)
def test_faixa_do_modelo(nome: str, marca: str, faixa: Faixa) -> None:
    assert faixa_do_modelo(ModeloAparelho.de(nome, marca)) is faixa


@pytest.mark.parametrize(
    ("nome", "marca"),
    [("Pixel 9", "Google"), ("Zenfone 11", "Asus"), ("Nokia G42", "Nokia")],
)
def test_marca_sem_regra_e_fora_das_regras_gerais_tem_nivel_desconhecido(
    nome: str, marca: str
) -> None:
    assert faixa_do_modelo(ModeloAparelho.de(nome, marca)) is None


def test_marca_sem_regra_ainda_cai_nas_regras_gerais() -> None:
    assert faixa_do_modelo(ModeloAparelho.de("Pixel 9 Pro Max", "Google")) is Faixa.TOPO
    assert faixa_do_modelo(ModeloAparelho.de("Honor 90 Lite", "Honor")) is Faixa.ENTRADA


@pytest.mark.parametrize(
    ("nome", "marca", "ano"),
    [
        ("iPhone 16", "Apple", 2024),
        ("iPhone 16 Pro Max", "Apple", 2024),
        ("iPhone 17 Pro", "Apple", 2025),
        ("iPhone 11", "Apple", 2019),
        ("iPhone 8", "Apple", 2017),
        ("iPhone X", "Apple", 2017),
        ("iPhone XR", "Apple", 2018),
        ("iPhone XS Max", "Apple", 2018),
        ("iPhone SE (2ª ou 3ª geração)", "Apple", 2022),
        ("iPhone Air", "Apple", 2025),
        ("Galaxy S24", "Samsung", 2024),
        ("Galaxy S24 FE", "Samsung", 2024),
        ("Samsung S23 Ultra", "Samsung", 2023),
        ("Galaxy Note 20", "Samsung", 2020),
        ("Galaxy Z Flip5", "Samsung", 2023),
        ("Galaxy A55", "Samsung", 2024),
        ("Galaxy A21s", "Samsung", 2020),
        ("Galaxy M54", "Samsung", 2023),
        ("Moto G54", "Motorola", 2024),
        ("Moto G24", "Motorola", 2024),
        ("Edge 40", "Motorola", 2023),
        ("Redmi Note 13", "Xiaomi", 2024),
        ("Xiaomi 14", "Xiaomi", 2024),
        ("Pixel 9", "Google", 2024),
        ("Zenfone 11", "Asus", None),
        ("Galaxy Tab S9", "Samsung", None),
    ],
)
def test_ano_lancamento(nome: str, marca: str, ano: int | None) -> None:
    assert ano_lancamento(ModeloAparelho.de(nome, marca)) == ano


def test_inferir_marca() -> None:
    assert inferir_marca("tem Samsung S24 Ultra?") == "Samsung"
    assert inferir_marca("galaxy s23") == "Samsung"
    assert inferir_marca("iphone 15") == "Apple"
    assert inferir_marca("Redmi Note 13") == "Xiaomi"
    assert inferir_marca("Moto G54") == "Motorola"
    assert inferir_marca("coisa qualquer") is None


# --- equivalentes ------------------------------------------------------------------------------


def _item(modelo: str, *, marca: str = "Apple", qtd: int = 2, gb: int = 256) -> ItemEstoque:
    m = ModeloAparelho.de(modelo, marca)
    return ItemEstoque(
        sku=f"{m.nome}-{gb}-{qtd}",
        modelo=m,
        capacidade=Capacidade(gb),
        cor="Black",
        condicao=Condicao.NOVO,
        preco_pix=Dinheiro(Decimal(5000)),
        quantidade=qtd,
    )


LOJA_IPHONE = [
    _item("iPhone 16 Pro Max"),
    _item("iPhone 16 Pro", gb=128),
    _item("iPhone 16 Pro", gb=256),  # mesmo modelo: so um entra
    _item("iPhone 15 Pro"),
    _item("iPhone 16"),
    _item("iPhone 15"),
    _item("iPhone 11"),
]


def test_samsung_topo_de_linha_numa_loja_so_de_iphone_traz_pro_e_pro_max() -> None:
    pedido = ModeloAparelho.de("Samsung S24 Ultra", "Samsung")
    achados = equivalentes(pedido, LOJA_IPHONE)
    nomes = [i.modelo.nome for i in achados]
    assert nomes == ["iPhone 16 Pro", "iPhone 16 Pro Max", "iPhone 15 Pro"] or (
        set(nomes) <= {"iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 15 Pro"} and len(nomes) == 3
    )
    assert len({n for n in nomes}) == len(nomes)  # um item por modelo


def test_no_maximo_tres_equivalentes() -> None:
    pedido = ModeloAparelho.de("Samsung S24 Ultra", "Samsung")
    assert len(equivalentes(pedido, LOJA_IPHONE)) <= 3
    assert len(equivalentes(pedido, LOJA_IPHONE, limite=1)) == 1


def test_intermediario_de_outra_marca_traz_a_linha_base() -> None:
    pedido = ModeloAparelho.de("Galaxy A55", "Samsung")
    nomes = {i.modelo.nome for i in equivalentes(pedido, LOJA_IPHONE)}
    assert nomes == {"iPhone 16", "iPhone 15"}


def test_entrada_de_outra_marca_traz_modelo_anterior() -> None:
    pedido = ModeloAparelho.de("Galaxy A07 4G", "Samsung")
    nomes = [i.modelo.nome for i in equivalentes(pedido, LOJA_IPHONE)]
    assert nomes == ["iPhone 11"]


def test_mesmo_fabricante_traz_o_mais_proximo_na_linha() -> None:
    loja = [_item("iPhone 14"), _item("iPhone 15 Pro"), _item("iPhone 16 Pro"), _item("iPhone 11")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")  # lancamento que a loja nao tem
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes[0] == "iPhone 16 Pro"
    assert nomes[1] == "iPhone 15 Pro"


def test_equivalentes_ignora_esgotado_e_o_proprio_modelo() -> None:
    loja = [_item("iPhone 16 Pro", qtd=0), _item("iPhone 15 Pro"), _item("iPhone 17 Pro")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert "iPhone 16 Pro" not in nomes
    assert "iPhone 17 Pro" not in nomes
    assert nomes == ["iPhone 15 Pro"]


def test_loja_sem_estoque_nao_tem_equivalente() -> None:
    assert equivalentes(ModeloAparelho.de("Samsung S24 Ultra", "Samsung"), []) == []


def test_s24_fora_do_estoque_so_traz_o_mesmo_nivel_nunca_o_a21s() -> None:
    """Teste de 2026-12-05: Galaxy S24 fora do estoque virou A21s (entrada, 2020)."""
    loja = [
        _item("iPhone 15 Pro"),
        _item("Galaxy A21s", marca="Samsung"),
        _item("Galaxy A55", marca="Samsung"),
    ]
    pedido = ModeloAparelho.de("Galaxy S24", "Samsung")
    assert [i.modelo.nome for i in equivalentes(pedido, loja)] == ["iPhone 15 Pro"]


def test_sem_aparelho_do_mesmo_nivel_nao_tem_equivalente() -> None:
    loja = [_item("iPhone 11"), _item("Galaxy A21s", marca="Samsung"), _item("iPhone 16")]
    assert equivalentes(ModeloAparelho.de("Galaxy S24", "Samsung"), loja) == []


def test_equivalentes_do_mesmo_nivel_vem_da_marca_pedida_e_depois_do_ano_mais_novo() -> None:
    loja = [
        _item("iPhone 14 Pro"),  # 2022
        _item("Galaxy S23 Ultra", marca="Samsung"),  # 2023
        _item("iPhone 16 Pro"),  # 2024
        _item("iPhone 15 Pro"),  # 2023
        _item("Galaxy S21 Ultra", marca="Samsung"),  # 2021
    ]
    pedido = ModeloAparelho.de("Galaxy S25 Ultra", "Samsung")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes == ["Galaxy S23 Ultra", "Galaxy S21 Ultra", "iPhone 16 Pro"]


def test_equivalentes_mesma_marca_primeiro() -> None:
    """Caso de 2026-12-21: sem o iPhone 18 Pro Max, a IA ofereceu Galaxy S25, Galaxy S25 Ultra e
    iPhone 17 Pro (ano mais proximo e preco, sem olhar a marca). Quem pede iPhone quer iPhone."""
    loja = [
        _item("Galaxy S25", marca="Samsung"),  # 2025
        _item("Galaxy S25 Ultra", marca="Samsung"),  # 2025
        _item("iPhone 17 Pro"),  # 2025
    ]
    pedido = ModeloAparelho.de("iPhone 18 Pro Max")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes[0] == "iPhone 17 Pro"
    assert len(nomes) == 3  # as outras marcas ainda entram, depois


def test_equivalentes_dentro_da_marca_mantem_ano_mais_proximo_e_depois_preco() -> None:
    loja = [
        _item("iPhone 15 Pro"),
        _item("Galaxy S25 Ultra", marca="Samsung"),
        _item("iPhone 16 Pro"),
        _item("iPhone 14 Pro"),
    ]
    pedido = ModeloAparelho.de("iPhone 17 Pro")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes == ["iPhone 16 Pro", "iPhone 15 Pro", "iPhone 14 Pro"]


def test_modelo_sem_ano_conhecido_vai_por_ultimo() -> None:
    loja = [_item("Galaxy Tab S9 Ultra", marca="Samsung"), _item("iPhone 14 Pro")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes == ["iPhone 14 Pro", "Galaxy Tab S9 Ultra"]


def test_nivel_desconhecido_do_pedido_nao_tem_equivalente() -> None:
    assert equivalentes(ModeloAparelho.de("Pixel 9", "Google"), LOJA_IPHONE) == []


def _item_preco(modelo: str, marca: str, preco: int) -> ItemEstoque:
    return replace(_item(modelo, marca=marca), preco_pix=Dinheiro(Decimal(preco)))


def test_equivalente_ano_mais_proximo() -> None:
    """Rodada 4 (2026-12-09): para um S24 FE a IA ofereceu um lancamento bem mais novo.

    Mesmo nivel (intermediario), mas o de 2024 vem antes dos de 2025 e 2023, mesmo que mais novo.
    Desde a spec 073 isso vale dentro da marca pedida (a marca do pedido vem primeiro).
    """
    loja = [
        _item("Galaxy S25 FE", marca="Samsung"),  # 2025
        _item("Galaxy A55", marca="Samsung"),  # 2024
        _item("Galaxy S23 FE", marca="Samsung"),  # 2023
    ]
    pedido = ModeloAparelho.de("Galaxy S24 FE", "Samsung")
    nomes = [i.modelo.nome.lower() for i in equivalentes(pedido, loja)]
    assert nomes[0] == "galaxy a55"
    assert set(nomes[1:]) == {"galaxy s25 fe", "galaxy s23 fe"}


def test_equivalente_mesma_distancia_desempata_pelo_menor_preco() -> None:
    loja = [
        _item_preco("Galaxy S25 FE", "Samsung", 4500),  # 2025
        _item_preco("Galaxy S23 FE", "Samsung", 3000),  # 2023
    ]
    pedido = ModeloAparelho.de("Galaxy S24 FE", "Samsung")
    nomes = [i.modelo.nome.lower() for i in equivalentes(pedido, loja)]
    assert nomes == ["galaxy s23 fe", "galaxy s25 fe"]


def test_equivalente_pedido_sem_ano_mantem_o_mais_novo_primeiro() -> None:
    loja = [_item("iPhone 14"), _item("iPhone 16"), _item("iPhone 15")]
    pedido = ModeloAparelho.de("Galaxy Tab S9", "Samsung")  # sem ano; nivel intermediario
    assert faixa_do_modelo(pedido) is Faixa.INTERMEDIARIO
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes == ["iPhone 16", "iPhone 15", "iPhone 14"]


def test_equivalente_ano_desconhecido_continua_por_ultimo_com_o_pedido_de_ano_conhecido() -> None:
    loja = [_item("Galaxy Tab S9 Ultra", marca="Samsung"), _item("iPhone 14 Pro")]
    pedido = ModeloAparelho.de("iPhone 17 Pro")
    nomes = [i.modelo.nome for i in equivalentes(pedido, loja)]
    assert nomes == ["iPhone 14 Pro", "Galaxy Tab S9 Ultra"]


# --- parecidos com a capacidade pedida (spec 078, EQ-617) ---------------------------------------


def test_parecidos_com_capacidade() -> None:
    """PRD 078: iPhone 17 de 512GB nao ha; o 17 Pro (topo) vem antes de um Samsung do mesmo nivel
    do pedido (intermediario)."""
    loja = [
        _item("iPhone 17", gb=256),  # o proprio modelo, sem os 512GB
        _item("Galaxy A56", marca="Samsung", gb=512),
        _item("iPhone 17 Pro", gb=512),
        _item("iPhone 16", gb=512),
        _item("iPhone 16 Plus", gb=128),  # outra capacidade
        _item("iPhone 15", gb=512, qtd=0),  # esgotado
        _item("iPhone 11", gb=512),  # entrada: nivel vizinho do intermediario
    ]
    pedido = ModeloAparelho.de("iPhone 17")

    achados = parecidos_com_capacidade(pedido, Capacidade(512), loja, limite=10)

    assert [i.modelo.nome for i in achados] == [
        "iPhone 16",  # mesmo nivel
        "iPhone 17 Pro",  # nivel vizinho, do mais proximo no ano
        "iPhone 11",
        "Galaxy A56",  # outra marca por ultimo
    ]
    assert all(i.capacidade == Capacidade(512) for i in achados)


def test_parecidos_traz_o_nivel_vizinho_da_mesma_marca_antes_da_outra_marca() -> None:
    loja = [_item("Galaxy A56", marca="Samsung", gb=512), _item("iPhone 17 Pro", gb=512)]

    achados = parecidos_com_capacidade(ModeloAparelho.de("iPhone 17"), Capacidade(512), loja)

    assert [i.modelo.nome for i in achados] == ["iPhone 17 Pro", "Galaxy A56"]
    # `equivalentes` continua so no mesmo nivel
    assert [i.modelo.nome for i in equivalentes(ModeloAparelho.de("iPhone 17"), loja)] == [
        "Galaxy A56"
    ]


def test_parecidos_nao_pula_dois_niveis_e_respeita_o_limite() -> None:
    loja = [_item("iPhone 11", gb=512), _item("iPhone 16 Pro", gb=512)]
    topo = ModeloAparelho.de("iPhone 17 Pro")

    assert [i.modelo.nome for i in parecidos_com_capacidade(topo, Capacidade(512), loja)] == [
        "iPhone 16 Pro"
    ]
    muitos = [_item(m, gb=512) for m in ("iPhone 16", "iPhone 15", "iPhone 14", "iPhone 17 Air")]
    assert len(parecidos_com_capacidade(topo, Capacidade(512), muitos, limite=1)) <= 1


def test_parecidos_de_nivel_desconhecido_e_vazio() -> None:
    pedido = ModeloAparelho.de("Aparelho X", "MarcaNova")
    loja = [_item("iPhone 16", gb=512)]
    assert parecidos_com_capacidade(pedido, Capacidade(512), loja) == []
