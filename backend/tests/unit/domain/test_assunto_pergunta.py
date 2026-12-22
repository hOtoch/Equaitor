"""Assunto da pergunta da IA (spec 067, EQ-521): o passo livre de que o texto trata."""

from __future__ import annotations

import pytest

from app.domain.assunto_pergunta import assunto_da_pergunta, assuntos_da_pergunta
from app.domain.proximo_passo import PASSOS_LIVRES, Passo


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Qual cor você prefere?", Passo.COR),
        ("Prefere o preto, o branco ou o azul?", Passo.COR),
        ("Pra quando pensa em comprar?", Passo.DATA),
        ("Tem aparelho pra dar na troca?", Passo.TROCA),
        ("Qual capacidade de armazenamento você prefere?", Passo.CAPACIDADE),
        ("128 GB ou 256 GB?", Passo.CAPACIDADE),
        ("Você prefere o novo ou o seminovo?", Passo.CONDICAO),
        ("Você prefere pagar no Pix ou no cartão?", Passo.PAGAMENTO_TIPO),
        ("Vai pagar à vista ou quer que eu simule as parcelas?", Passo.PAGAMENTO_TIPO),
        ("Como posso te chamar?", Passo.NOME),
        ("Qual é o seu nome?", Passo.NOME),
        ("Vai usar mais pra quê, fotos, jogos, trabalho?", Passo.USO),
        ("Para que você vai usar o aparelho?", Passo.USO),
    ],
)
def test_reconhece_o_assunto(texto: str, esperado: Passo) -> None:
    assert assunto_da_pergunta(texto) is esperado
    assert esperado in PASSOS_LIVRES


@pytest.mark.parametrize(
    "texto",
    [
        "Posso te mandar a foto?",
        "Quer conferir o iPhone 17 Pro?",
        "Fechamos assim?",
        "Vamos prosseguir com essa oferta?",
        "",
    ],
)
def test_nao_reconhecido_devolve_none(texto: str) -> None:
    assert assunto_da_pergunta(texto) is None


def test_ignora_acento_e_maiuscula() -> None:
    assert assunto_da_pergunta("QUAL CAPACIDADE VOCÊ PREFERE?") is Passo.CAPACIDADE
    assert assunto_da_pergunta("Qual é a sua COR preferida?") is Passo.COR
    assert assunto_da_pergunta("Pagamento em cartão?") is Passo.PAGAMENTO_TIPO


def test_mais_de_um_assunto_vence_o_primeiro_da_ordem_natural() -> None:
    # capacidade antes de cor; data antes da troca
    assert assunto_da_pergunta("Qual cor e quantos GB você quer?") is Passo.CAPACIDADE
    assert assunto_da_pergunta("Quando vai comprar e tem aparelho na troca?") is Passo.DATA


def test_palavra_inteira_nao_confunde_pedacos() -> None:
    # "novo" dentro de "renovou"/"inovou" nao e a condicao; "dia" dentro de "media" nao e data
    assert assunto_da_pergunta("A bateria rende uma media boa?") is None


# --- spec 068 (EQ-525): todos os assuntos, sem os falsos positivos ------------------------------


def test_dia_a_dia_e_uso_nao_data() -> None:
    """Caso real de 2026-12-20: "usar o celular no dia a dia" virava data ("dia")."""
    texto = "Como você vai usar o celular no dia a dia?"
    assert assuntos_da_pergunta(texto) == (Passo.USO,)
    assert assunto_da_pergunta(texto) is Passo.USO


def test_bom_dia_nao_e_data() -> None:
    assert assuntos_da_pergunta("Bom dia! Qual capacidade você prefere?") == (Passo.CAPACIDADE,)


def test_de_novo_nao_e_condicao() -> None:
    """Caso real de 2026-12-20: "te mando de novo as opções de cor" virava condicao ("novo")."""
    texto = "Quer que eu te mande de novo as opções de cor?"
    assert assuntos_da_pergunta(texto) == (Passo.COR,)
    assert assunto_da_pergunta(texto) is Passo.COR


def test_o_novo_ou_seminovo_continua_condicao() -> None:
    assert assuntos_da_pergunta("Você prefere o novo ou o seminovo?") == (Passo.CONDICAO,)


def test_cor_e_capacidade_na_mesma_pergunta() -> None:
    """Caso real de 2026-12-20: "o preto de 256GB ou o azul?" so lia a capacidade."""
    texto = "Qual você prefere: o preto de 256GB ou o azul?"
    assert assuntos_da_pergunta(texto) == (Passo.CAPACIDADE, Passo.COR)
    assert assunto_da_pergunta(texto) is Passo.CAPACIDADE


def test_pra_que_de_justificativa_nao_e_uso() -> None:
    """Caso real de 2026-12-20: "pra que eu já te passe o valor" virava uso."""
    texto = "Pra que eu já te passe o valor certo, qual capacidade você prefere?"
    assert assuntos_da_pergunta(texto) == (Passo.CAPACIDADE,)
    assert assunto_da_pergunta(texto) is Passo.CAPACIDADE


def test_assuntos_na_ordem_natural_sem_repetir() -> None:
    texto = "Quando vai comprar, tem aparelho na troca e qual a cor, preto ou branco?"
    assert assuntos_da_pergunta(texto) == (Passo.COR, Passo.DATA, Passo.TROCA)


def test_sem_assunto_devolve_tupla_vazia() -> None:
    assert assuntos_da_pergunta("Posso te mandar a foto?") == ()
    assert assuntos_da_pergunta("") == ()
