"""Perguntas de uma resposta da IA (spec 037, item 10).

Caso real de 2026-12-14 (PRD 037): a IA mandou duas perguntas na mesma mensagem ("para quando
voce pensa em comprar" e "qual opcao prefere, novo ou seminovo?"). O codigo so garantia pelo menos
uma (`pergunta_final`); aqui se conta quantas perguntas de verdade a resposta tem.
"""

from __future__ import annotations

import pytest

from app.domain.perguntas_resposta import (
    e_pergunta_do_cliente,
    inserir_antes_da_pergunta,
    mais_de_uma_pergunta,
    perguntas_da_resposta,
    tem_interrogacao,
)


def test_uma_pergunta() -> None:
    assert perguntas_da_resposta("Qual cor você prefere?") == ["Qual cor você prefere?"]


def test_duas_perguntas_na_mesma_linha() -> None:
    texto = "Qual cor você prefere? E pra quando seria a compra?"
    assert perguntas_da_resposta(texto) == [
        "Qual cor você prefere?",
        "E pra quando seria a compra?",
    ]
    assert mais_de_uma_pergunta(texto)


def test_duas_perguntas_em_linhas_diferentes() -> None:
    texto = "Para quando você pensa em comprar?\n\nQual opção prefere, novo ou seminovo?"
    assert len(perguntas_da_resposta(texto)) == 2
    assert mais_de_uma_pergunta(texto)


def test_pergunta_seguida_de_afirmacao_nao_conta_a_afirmacao() -> None:
    texto = "Qual a bateria do aparelho? Você confere em Ajustes > Bateria."
    assert perguntas_da_resposta(texto) == ["Qual a bateria do aparelho?"]
    assert not mais_de_uma_pergunta(texto)


def test_afirmacao_antes_da_pergunta() -> None:
    texto = "O iPhone 16 de 256GB custa R$ 4.400,00 à vista. Quer ver outra cor?"
    assert perguntas_da_resposta(texto) == ["Quer ver outra cor?"]


def test_interrogacao_de_url_nao_conta() -> None:
    texto = "Veja em https://loja.com/produto?id=3 e me diga: qual cor você prefere?"
    assert perguntas_da_resposta(texto) == [texto]
    assert not mais_de_uma_pergunta(texto)


def test_url_sozinha_nao_e_pergunta() -> None:
    assert perguntas_da_resposta("Veja https://loja.com/produto?id=3 ok.") == []


def test_url_e_uma_pergunta_de_verdade_sao_uma_so() -> None:
    texto = "Olha https://loja.com/p?id=3 e https://loja.com/q?id=4. Qual você quer?"
    assert len(perguntas_da_resposta(texto)) == 1


def test_emoji_depois_da_pergunta_nao_vira_outra_frase() -> None:
    assert len(perguntas_da_resposta("Qual cor você prefere? 😊")) == 1


def test_pergunta_entre_aspas_ou_parenteses() -> None:
    assert len(perguntas_da_resposta('Ficou na dúvida ("qual cor?") ou já escolheu?')) == 1


def test_interrogacoes_repetidas_contam_uma() -> None:
    assert len(perguntas_da_resposta("Sério??")) == 1


@pytest.mark.parametrize("texto", ["", "   ", "Oi, tudo bem.", "Fechado!"])
def test_sem_pergunta(texto: str) -> None:
    assert perguntas_da_resposta(texto) == []
    assert not mais_de_uma_pergunta(texto)


def test_cumprimento_nao_conta_como_pergunta_a_mais() -> None:
    texto = "Oi, tudo bem? Qual aparelho você procura?"
    assert len(perguntas_da_resposta(texto)) == 2
    assert not mais_de_uma_pergunta(texto)
    assert mais_de_uma_pergunta("Tudo bem? Qual cor você prefere? E pra quando seria a compra?")


def test_emendadas_com_e() -> None:
    """Caso real de 2026-12-17: duas perguntas ligadas por "e" na mesma frase, com um so "?"."""
    texto = (
        "Boa noite! Não temos o iPhone 18 Pro Max, mas posso te mostrar o 17 Pro. "
        "Como posso te chamar e quer conferir esse modelo?"
    )
    assert len(perguntas_da_resposta(texto)) == 2
    assert mais_de_uma_pergunta(texto)
    assert mais_de_uma_pergunta("Como posso te chamar e quer conferir esse modelo?")


def test_emendadas_tres_com_e_contam_tres() -> None:
    assert len(perguntas_da_resposta("Qual a cor e qual a capacidade e quando quer comprar?")) == 3


@pytest.mark.parametrize(
    "texto",
    [
        "Novo ou seminovo?",
        "Qual cor e capacidade você prefere?",
        "Qual a cor e a capacidade que você quer?",
        "Não temos o 18, mas posso te mostrar o 17 Pro e quer conferir?",
        "Prefere pagar à vista ou quer que eu faça uma simulação?",
        "Quer ver o preto e o azul?",
        "O que você vai usar mais e como?",
        "Você usa para fotos e jogos?",
        # EQ-397: a 2a oracao que nao abre pergunta de verdade (continuacao do pedido) nao divide
        "Posso te mandar as fotos e você me diz qual prefere?",
        "Quer saber como funciona a troca e quanto vale o seu?",
    ],
)
def test_uma_pergunta_so_nao_e_dividida(texto: str) -> None:
    assert len(perguntas_da_resposta(texto)) == 1
    assert not mais_de_uma_pergunta(texto)


def test_e_depois_do_cumprimento_nao_soma() -> None:
    assert not mais_de_uma_pergunta("Tudo bem e você?")


def test_emendadas_a_segunda_ainda_e_uma_pergunta_de_sim_ou_nao() -> None:
    """EQ-397: "Como posso te chamar e quer conferir esse modelo?" continua sendo duas."""
    assert len(perguntas_da_resposta("Como posso te chamar e quer conferir esse modelo?")) == 2


# --- inserir_antes_da_pergunta (spec 054, EQ-409) ---

FRASE = "Ele sai por *R$ 4.199,00* à vista."


def test_insere_antes_da_ultima_pergunta() -> None:
    texto = "Entendo. Posso ver isso com você. Quer seguir com ele?"
    assert inserir_antes_da_pergunta(texto, FRASE) == (
        f"Entendo. Posso ver isso com você. {FRASE} Quer seguir com ele?"
    )


def test_sem_pergunta_entra_no_fim() -> None:
    assert inserir_antes_da_pergunta("Sem problema.", FRASE) == f"Sem problema. {FRASE}"


def test_so_a_ultima_pergunta_conta_e_o_resto_fica_igual() -> None:
    texto = "Qual cor? Anotei o modelo. E a capacidade?"
    assert (
        inserir_antes_da_pergunta(texto, FRASE)
        == f"Qual cor? Anotei o modelo. {FRASE} E a capacidade?"
    )


def test_cumprimento_e_url_nao_sao_a_pergunta() -> None:
    assert inserir_antes_da_pergunta("Oi, tudo bem? Sou o Lucas.", FRASE) == (
        f"Oi, tudo bem? Sou o Lucas. {FRASE}"
    )
    texto = "Veja https://loja.com/p?id=3 ok."
    assert inserir_antes_da_pergunta(texto, FRASE) == f"{texto} {FRASE}"


def test_pergunta_em_outra_linha_mantem_a_quebra() -> None:
    texto = "Anotei o modelo.\n\nQual cor você prefere?"
    assert inserir_antes_da_pergunta(texto, FRASE) == (
        f"Anotei o modelo.\n\n{FRASE}\n\nQual cor você prefere?"
    )


def test_pergunta_sozinha_no_texto() -> None:
    assert inserir_antes_da_pergunta("Qual cor?", FRASE) == f"{FRASE} Qual cor?"


def test_texto_vazio_devolve_a_frase() -> None:
    assert inserir_antes_da_pergunta("  ", FRASE) == FRASE


# --- a fala do cliente pergunta algo? (spec 066, EQ-514) ---


@pytest.mark.parametrize(
    "fala",
    [
        # caso real de 2026-12-19 (simulador): a IA ignorou as duas perguntas
        "o iphone 16 é melhor ne? a camera dele",
        "mas o iphone 16 é melhor que o 15?",
        "qual a diferença entre eles",
        "Quanto custa o 16?",
        "como funciona a troca",
        "onde fica a loja",
        "quando chega",
        "tem em azul",
        "é novo mesmo",
        "será que vale a pena",
        "por que o 16 é mais caro",
        "e o 15, quanto é",
        "e a câmera dele",
        "oi, qual o prazo de entrega",
        "bom dia tem o 16 pro",
        "tem desconto?",
    ],
)
def test_e_pergunta_do_cliente(fala: str) -> None:
    assert e_pergunta_do_cliente(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "show",
        "legal, gostei",
        "quero o 16",
        "oi",
        "pode ser o azul",
        "o 16 é melhor que o 15",
        "meu link é a?id=3",
        "",
    ],
)
def test_comentario_nao_e_pergunta_do_cliente(fala: str) -> None:
    assert not e_pergunta_do_cliente(fala)


@pytest.mark.parametrize(
    "fala",
    ["o 16 é melhor que o 15?", "quero o de 256, mas o 16 é melhor?", "tem? e o preço?"],
)
def test_tem_interrogacao(fala: str) -> None:
    assert tem_interrogacao(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "é pra trabalho",
        "quanto antes melhor",
        "como presente",
        "qual a diferença entre eles",
        "meu link é a?id=3",
        "",
    ],
)
def test_sem_interrogacao_de_verdade(fala: str) -> None:
    """EQ-517: so o "?" conta; a palavra de pergunta no comeco nao (e o "?" de URL tambem nao)."""
    assert not tem_interrogacao(fala)
