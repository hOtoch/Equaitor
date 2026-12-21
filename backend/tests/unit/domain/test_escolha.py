"""Leitura da escolha do cliente entre os aparelhos oferecidos (spec 069, EQ-528).

Caso real de 2026-12-19: a IA recomendou o iPhone 16e 128GB lacrado e o iPhone 15 128GB seminovo; o
cliente perguntou "qual dos 2 e melhor para tirar foto?" e a IA gravou e confirmou aparelhos que ele
nao escolheu; depois ele disse "pode ser o iphone 16 entao" e a IA gravou o 16 (R$ 4.899), nao
o 16e.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.escolha import (
    Escolheu,
    NaoEscolheu,
    Oferecido,
    Parecido,
    cita_capacidade,
    cita_cor,
    cita_modelo,
    e_pergunta,
    ler_escolha,
)
from app.domain.estoque import Condicao

IP16E = Oferecido(
    "IP16E-128-BRA", "iPhone 16e", 128, Condicao.NOVO, "Branco", Decimal("3609.05"), 1
)
IP15 = Oferecido(
    "IP15-128-PRE-SN", "iPhone 15", 128, Condicao.SEMINOVO, "Preto", Decimal("3324.05"), 2
)
IP16 = Oferecido("IP16-128-PRE", "iPhone 16", 128, Condicao.NOVO, "Preto", Decimal("4899"), 3)
OFERECIDOS = [IP16E, IP15]


@pytest.mark.parametrize(
    "fala",
    [
        "qual dos 2 é melhor para tirar foto?",
        "quais tem disponível?",
        "o 16e ou o 15?",
        "o 16e ou o 15, qual dura mais?",
        "o 16e é melhor que o 15",
        "tem em outra cor?",
        "me fala a diferença entre eles",
        "quero saber qual é melhor",
        "me manda foto do 16e",
        "quanto custa o iphone 15?",
    ],
)
def test_pergunta_sem_aceite_e_pergunta(fala: str) -> None:
    assert e_pergunta(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "pode ser o 16e",
        "pode ser o 16e?",
        "quero o 15",
        "gostei do primeiro",
        "vou de 16e",
        "fico com o segundo",
        "manda o 16e",
        "pode ser, qual é a cor dele?",
        "pode ser",
    ],
)
def test_aceite_nao_e_pergunta(fala: str) -> None:
    assert not e_pergunta(fala)


def test_pergunta_de_comparacao_nao_e_escolha() -> None:
    """Caso real de 2026-12-19: "qual dos 2 e melhor para tirar foto?" nao escolhe nada."""
    assert ler_escolha("qual dos 2 é melhor para tirar foto?", OFERECIDOS) == NaoEscolheu()


def test_pergunta_citando_os_dois_nao_e_escolha() -> None:
    assert ler_escolha("o 16e ou o 15, qual dura mais?", OFERECIDOS) == NaoEscolheu()


def test_pergunta_citando_um_so_tambem_nao_e_escolha() -> None:
    assert ler_escolha("o 16e tem quanto de bateria?", OFERECIDOS) == NaoEscolheu()


def test_pergunta_das_opcoes_nao_e_escolha() -> None:
    assert ler_escolha("quais tem disponível?", OFERECIDOS) == NaoEscolheu()


def test_modelo_oferecido_citado_e_escolha() -> None:
    assert ler_escolha("pode ser o 16e", OFERECIDOS) == Escolheu(IP16E)
    assert ler_escolha("Quero o iPhone 15", OFERECIDOS) == Escolheu(IP15)


def test_16_nao_cita_o_16e() -> None:
    assert not cita_modelo("pode ser o 16", "iPhone 16e")
    assert not cita_modelo("pode ser o 16 pro", "iPhone 16")
    assert not cita_modelo("quero o 16 plus", "iPhone 16")
    assert not cita_modelo("quero o 16 pro max", "iPhone 16 Pro")
    assert cita_modelo("quero o 16 pro max", "iPhone 16 Pro Max")
    assert cita_modelo("pode ser o 16", "iPhone 16")
    assert cita_modelo("pode ser o iphone 16e", "iPhone 16e")
    assert cita_modelo("quero o 12 mini", "iPhone 12 mini")
    assert not cita_modelo("quero o 12 mini", "iPhone 12")


@pytest.mark.parametrize(
    ("fala", "modelo", "esperado"),
    [
        ("quero o s24 preto", "Galaxy S24", True),
        ("samsung s24", "Galaxy S24", True),
        ("quero o galaxy s24", "Galaxy S24", True),
        ("pode ser o g84", "Moto G84", True),
        ("quero o note 13", "Redmi Note 13", True),
        ("quero o redmi note 13", "Redmi Note 13", True),
        ("quero o s24 ultra", "Galaxy S24 Ultra", True),
        # nao e o modelo: sufixo de outro modelo, palavra colada, ou so numero
        ("quero o s24 ultra", "Galaxy S24", False),
        ("quero o s24 plus", "Galaxy S24", False),
        ("quero o s24+", "Galaxy S24", False),
        ("quero o s24", "Galaxy S24 Ultra", False),
        ("quero o s240", "Galaxy S24", False),
        ("quero o g840", "Moto G84", False),
        ("quero o 8", "Pixel 8", False),
        ("em 13 vezes", "Redmi Note 13", False),
    ],
)
def test_cita_modelo_de_outra_marca_sem_a_linha(fala: str, modelo: str, esperado: bool) -> None:
    """Revisao 1 do PR 507: "quero o s24 preto" cita o "Galaxy S24" (o nome sem a primeira palavra
    traz um digito), com a mesma protecao de sufixo do iPhone."""
    assert cita_modelo(fala, modelo) is esperado


@pytest.mark.parametrize(
    ("fala", "modelo", "esperado"),
    [
        # o sufixo de rede (4G/5G) do cadastro e opcional na fala
        ("quero o poco x5", "POCO X5 5G", True),
        ("quero o x5", "POCO X5 5G", True),
        ("quero o poco x5 5g", "POCO X5 5G", True),
        ("quero o a07", "Galaxy A07 4G", True),
        ("quero o a07 4g", "Galaxy A07 4G", True),
        ("quero o a07 5g", "Galaxy A07 5G", True),
        # sufixo de rede DIFERENTE do cadastro com sufixo e outro item
        ("quero o a07 5g", "Galaxy A07 4G", False),
        ("quero o a07 4g", "Galaxy A07 5G", False),
        # cadastro sem sufixo aceita a fala com ele (muita loja cadastra sem o 5G)
        ("quero o a15 5g", "Galaxy A15", True),
        # sufixo de rede ou variante sozinhos nao citam modelo
        ("voces tem algum 5g?", "POCO X5 5G", False),
        ("quero o 4g", "Galaxy A07 4G", False),
        ("quero o pro 5g", "Redmi Note 13 Pro 5G", False),
        ("quero o a15 5g", "POCO X5 5G", False),
        ("quero o iphone 13 pro", "Redmi Note 13 Pro", False),
        ("quero o 13 pro", "Redmi Note 13 Pro", False),
        # o token principal com a palavra que vem antes, e a variante que vem depois
        ("quero o note 13 pro", "Redmi Note 13 Pro", True),
        ("quero o note 13", "Redmi Note 13 Pro", False),
        ("quero o x5 pro", "POCO X5 5G", False),
    ],
)
def test_cita_modelo_de_outra_marca_com_sufixo_de_rede(
    fala: str, modelo: str, esperado: bool
) -> None:
    """Revisao 2 do PR 507: "poco x5" e "a07" citam "POCO X5 5G" e "Galaxy A07 4G" (ninguem diz o
    sufixo de rede), e "5g" ou "13 pro" sozinhos nao citam modelo nenhum."""
    assert cita_modelo(fala, modelo) is esperado


def test_a15_5g_escolhe_so_o_a15_5g() -> None:
    a15 = Oferecido("SS-A15", "Galaxy A15 5G", 128, Condicao.NOVO, "Preto", Decimal("1200"), 1)
    g84 = Oferecido("MO-G84", "Moto G84 5G", 256, Condicao.NOVO, "Azul", Decimal("1500"), 2)
    assert ler_escolha("quero o a15 5g", [a15, g84]) == Escolheu(a15)
    assert ler_escolha("quero o g84", [a15, g84]) == Escolheu(g84)


def test_escolha_de_modelo_de_outra_marca_pelo_nome_curto() -> None:
    s24 = Oferecido("SS-S24", "Galaxy S24", 128, Condicao.NOVO, "Preto", Decimal("3000"), 1)
    a07 = Oferecido("SS-A07", "Galaxy A07 4G", 128, Condicao.NOVO, "Preto", Decimal("900"), 2)
    assert ler_escolha("pode ser o s24", [s24, a07]) == Escolheu(s24)
    assert ler_escolha("quero o a07 4g", [s24, a07]) == Escolheu(a07)


def test_numero_de_outra_coisa_nao_cita_modelo() -> None:
    assert not cita_modelo("em 12 vezes", "iPhone 12")
    assert not cita_modelo("compro dia 15", "iPhone 15")
    assert not cita_modelo("até 15 dias", "iPhone 15")
    assert not cita_modelo("12x no cartão", "iPhone 12")
    assert not cita_modelo("uns 3x", "iPhone X")
    assert cita_modelo("quero um iphone x", "iPhone X")
    assert not cita_modelo("quero o xr", "iPhone X")


def test_escolha_por_posicao() -> None:
    assert ler_escolha("gostei do primeiro", OFERECIDOS) == Escolheu(IP16E)
    assert ler_escolha("vou no segundo", OFERECIDOS) == Escolheu(IP15)
    assert ler_escolha("fico com o último", [IP16E, IP15, IP16]) == Escolheu(IP16)
    assert ler_escolha("fico com o terceiro", [IP16E, IP15]) == NaoEscolheu()


def test_mais_barato() -> None:
    assert ler_escolha("vou no mais barato", OFERECIDOS) == Escolheu(IP15)
    assert ler_escolha("quero o mais em conta", OFERECIDOS) == Escolheu(IP15)


def test_posicao_e_modelo_que_discordam_nao_escolhem() -> None:
    assert ler_escolha("gostei do primeiro, o 15", OFERECIDOS) == NaoEscolheu()
    assert ler_escolha("gostei do primeiro, o 16e", OFERECIDOS) == Escolheu(IP16E)


def test_modelo_parecido() -> None:
    """Caso real de 2026-12-19: "pode ser o iphone 16 entao" com o 16e oferecido."""
    assert ler_escolha("pode ser o iphone 16 então", OFERECIDOS) == Parecido("iPhone 16", IP16E)


def test_com_o_16_entre_os_oferecidos_e_escolha() -> None:
    assert ler_escolha("pode ser o iphone 16 então", [IP16E, IP15, IP16]) == Escolheu(IP16)


def test_parecido_com_sufixo_pro() -> None:
    pro_max = Oferecido("S", "iPhone 16 Pro Max", 256, Condicao.NOVO, None, Decimal("9000"), 1)
    assert ler_escolha("quero o 16 pro", [pro_max]) == Parecido("iPhone 16 Pro", pro_max)
    assert ler_escolha("quero o 16", [pro_max]) == Parecido("iPhone 16", pro_max)


def test_modelo_fora_da_lista_nao_e_escolha() -> None:
    assert ler_escolha("pode ser o 14", OFERECIDOS) == NaoEscolheu()


def test_dois_modelos_oferecidos_citados_sem_pergunta_nao_escolhem() -> None:
    assert ler_escolha("quero o 16e e o 15", OFERECIDOS) == NaoEscolheu()


def test_aceite_sem_dizer_qual_com_dois_oferecidos_nao_escolhe() -> None:
    assert ler_escolha("pode ser", OFERECIDOS) == NaoEscolheu()
    assert ler_escolha("esse", OFERECIDOS) == NaoEscolheu()


def test_aceite_curto_com_um_oferecido_escolhe_esse() -> None:
    assert ler_escolha("pode ser", [IP16E]) == Escolheu(IP16E)
    assert ler_escolha("esse mesmo", [IP16E]) == Escolheu(IP16E)
    assert ler_escolha("quanto ele custa?", [IP16E]) == NaoEscolheu()


def test_mesmo_modelo_em_duas_capacidades_se_resolve_pela_fala() -> None:
    a = Oferecido("A", "iPhone 15", 128, Condicao.NOVO, "Rosa", Decimal("4000"), 1)
    b = Oferecido("B", "iPhone 15", 256, Condicao.NOVO, "Rosa", Decimal("4500"), 2)
    assert ler_escolha("quero o 15 de 256", [a, b]) == Escolheu(b)
    assert ler_escolha("quero o 15", [a, b]) == NaoEscolheu()


def test_sem_oferecidos_ou_fala_vazia() -> None:
    assert ler_escolha("pode ser o 16e", []) == NaoEscolheu()
    assert ler_escolha("  ", OFERECIDOS) == NaoEscolheu()


@pytest.mark.parametrize(
    ("fala", "gb", "esperado"),
    [
        ("256gb", 256, True),
        ("256 giga", 256, True),
        ("o de 256", 256, True),
        ("1tb", 1024, True),
        ("1 tera", 1024, True),
        ("128gb", 256, False),
        ("quero o 16e", 16, False),
        ("R$ 4.899", 128, False),
    ],
)
def test_cita_capacidade(fala: str, gb: int, esperado: bool) -> None:
    assert cita_capacidade(fala, gb) is esperado


def test_cita_cor() -> None:
    assert cita_cor("quero o branco", "White", "iPhone 16e")
    assert cita_cor("quero na cor preta", "Black", "iPhone 15")
    assert cita_cor("quero o preto", "Space Black", "iPhone 16 Pro")
    assert cita_cor("quero o titânio deserto", "Desert Titanium", "iPhone 16 Pro")
    assert not cita_cor("quero o branco", "Preto", "iPhone 15")
    assert not cita_cor("nada de preto", "Preto", "iPhone 15")
    assert not cita_cor("tanto faz a cor", "Preto", "iPhone 15")


def test_oferecido_vai_e_volta_em_dict() -> None:
    assert Oferecido.de_dict(IP16E.para_dict()) == IP16E
