"""Quebra da resposta da IA em ate 4 mensagens curtas (spec 015, T1; limites da spec 066; sem IO).

Caso real de 2026-12-07 (simulador, loja demo): a resposta 14 (~330 caracteres) e a lista da
resposta 6 (3 opcoes de aparelho) foram o que motivou as regras.
"""

from __future__ import annotations

import re

import pytest

from app.domain.mensagem_partes import LIMITE_PARTE, MAX_PARTES, quebrar_mensagem

RESPOSTA_14 = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. "
    "É só uma pré-análise, a loja confirma o valor com o aparelho em mãos. "
    "Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix "
    "ou 18x a partir de R$ 255,96 no cartão. "
    "A tela dele está trincada ou com algum dano?"
)

RESPOSTA_6 = (
    "Separei essas opções novas pra você:\n"
    "• iPhone 16 Pro Max 256GB, Gold, por R$ 5.000,00 à vista no Pix. "
    "É o que mais aproveita seu orçamento.\n"
    "• iPhone 17 256GB, Mist Blue, por R$ 5.300,00 à vista no Pix. "
    "É o modelo logo acima na linha e passa um pouco do que você comentou.\n"
    "• iPhone 15 128GB, Black, por R$ 4.200,00 à vista no Pix. Uma opção mais em conta.\n"
    "Qual delas você prefere?"
)


def test_constantes_do_contrato() -> None:
    assert LIMITE_PARTE == 200
    assert MAX_PARTES == 4


def test_resposta_14_do_caso_real_vira_2_partes_com_a_pergunta_na_ultima() -> None:
    assert len(RESPOSTA_14) > LIMITE_PARTE
    partes = quebrar_mensagem(RESPOSTA_14)
    assert len(partes) == 2
    assert partes[-1].endswith("A tela dele está trincada ou com algum dano?")
    assert all(len(p) <= LIMITE_PARTE for p in partes)
    assert " ".join(partes) == RESPOSTA_14


def test_lista_da_resposta_6_fica_inteira_numa_parte() -> None:
    partes = quebrar_mensagem(RESPOSTA_6)
    com_lista = [p for p in partes if "•" in p]
    assert len(com_lista) == 1
    assert com_lista[0].count("•") == 3
    assert partes[-1] == "Qual delas você prefere?"
    assert len(partes) <= MAX_PARTES


def test_curta_vira_uma_parte_so() -> None:
    texto = "Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"
    assert len(texto) < LIMITE_PARTE
    assert quebrar_mensagem(texto) == (texto,)


def test_200_caracteres_uma_parte() -> None:
    texto = ("Frase de teste curta. " * 9).strip()
    assert 190 <= len(texto) <= LIMITE_PARTE
    assert quebrar_mensagem(texto) == (texto,)


def test_resposta_de_500_caracteres_vira_3_partes_de_ate_200() -> None:
    """EQ-514 (decisao do dono, 2026-12-19): mensagens menores, a resposta quebra mais vezes."""
    frases = [f"Esta e a frase numero {i} da resposta, curta e direta." for i in range(9)]
    texto = " ".join(frases)
    assert 450 <= len(texto) <= 520
    partes = quebrar_mensagem(texto)
    assert len(partes) == 3
    assert all(len(p) <= LIMITE_PARTE for p in partes)
    assert " ".join(partes) == texto


def test_exatamente_no_limite_nao_quebra() -> None:
    texto = "a" * LIMITE_PARTE
    assert quebrar_mensagem(texto) == (texto,)


def test_prefere_cortar_entre_paragrafos() -> None:
    p1 = "Primeiro paragrafo com uma frase. " * 5
    p2 = "Segundo paragrafo com outra frase. " * 5
    texto = p1.strip() + "\n\n" + p2.strip()
    assert len(texto) > LIMITE_PARTE
    assert quebrar_mensagem(texto) == (p1.strip(), p2.strip())


def test_nunca_passa_do_maximo_de_partes() -> None:
    texto = " ".join(f"Frase numero {i} do texto muito longo que segue." for i in range(60))
    partes = quebrar_mensagem(texto)
    assert len(partes) == MAX_PARTES
    assert all(p.strip() for p in partes)


def test_excedente_vai_na_ultima_parte_sem_perder_texto() -> None:
    texto = " ".join(f"Frase numero {i} do texto muito longo que segue." for i in range(60))
    partes = quebrar_mensagem(texto)
    assert re.sub(r"\s+", " ", " ".join(partes)) == texto
    assert len(partes[-1]) > LIMITE_PARTE


def test_max_partes_configuravel() -> None:
    texto = " ".join(f"Frase numero {i} do texto muito longo que segue." for i in range(30))
    assert len(quebrar_mensagem(texto, max_partes=2)) == 2


def test_limite_configuravel() -> None:
    texto = "Primeira frase aqui. Segunda frase aqui."
    assert quebrar_mensagem(texto, limite=25) == ("Primeira frase aqui.", "Segunda frase aqui.")


def test_valor_em_reais_nunca_e_partido() -> None:
    texto = "Fica R$ 1.050,00 hoje. " * 20
    partes = quebrar_mensagem(texto.strip())
    for p in partes:
        assert not p.rstrip().endswith("R$")
        assert not p.lstrip().startswith(("050,00", "000,00"))
        assert p.count("R$") == len(re.findall(r"R\$ \d[\d.]*,\d{2}", p))


@pytest.mark.parametrize("marcador", ["•", "-", "1."])
def test_linha_de_lista_nunca_e_partida(marcador: str) -> None:
    item = f"{marcador} " + "Item de lista bem comprido, " * 12 + "fim da linha."
    assert len(item) > LIMITE_PARTE
    texto = f"Veja:\n{item}\nSegue outra frase curta. Ok?"
    partes = quebrar_mensagem(texto)
    assert sum(item in p for p in partes) == 1


def test_pergunta_final_fica_na_ultima_parte() -> None:
    texto = "Informacao longa numero um. " * 15 + "Qual cor voce prefere?"
    partes = quebrar_mensagem(texto)
    assert partes[-1].endswith("Qual cor voce prefere?")
    assert all("?" not in p for p in partes[:-1])


def test_nenhuma_parte_vazia_nem_com_espacos_sobrando() -> None:
    texto = "Frase um.   \n\n\n\n   Frase dois. " + "Mais texto aqui. " * 25
    partes = quebrar_mensagem(texto)
    assert all(p and p == p.strip() for p in partes)


def test_texto_em_branco_volta_como_veio() -> None:
    assert quebrar_mensagem("") == ("",)
    assert quebrar_mensagem("   \n  ") == ("   \n  ",)


def test_frase_unica_gigante_fica_inteira() -> None:
    texto = "palavra " * 80
    partes = quebrar_mensagem(texto.strip())
    assert partes == (texto.strip(),)


def test_resposta_enorme_tem_no_maximo_4_partes_e_o_resto_vai_na_ultima() -> None:
    texto = " ".join(f"Frase numero {i} do texto muito longo que segue." for i in range(40))
    partes = quebrar_mensagem(texto)
    assert len(partes) == 4
    assert all(len(p) <= LIMITE_PARTE for p in partes[:-1])
    assert len(partes[-1]) > LIMITE_PARTE
    assert re.sub(r"\s+", " ", " ".join(partes)) == texto
