"""Repeticao de perguntas: assunto das perguntas da IA e se o cliente respondeu (sem IO).

Casos do relatorio de teste (2026-12-05): "Qual capacidade tu prefere?" saiu 6 vezes seguidas para
o cliente que disse "passa a visão"; "Qual cor?" saiu 7 vezes, inclusive depois de "qual o menor
preço final mesmo?"; "quanto pretende investir?" saiu 4 vezes para o cliente idoso.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.domain.estoque import Condicao
from app.domain.preferencia import CampoPreferencia
from app.domain.repeticao import (
    CAMPO_DO_ASSUNTO,
    AssuntoPergunta,
    assuntos_da_resposta,
    cita_cor,
    escolheu_condicao,
    frases_repetidas,
    ignoradas,
    podem_ser_perguntados_de_novo,
    respondeu,
    sem_frases,
    valores_em_reais,
)

A = AssuntoPergunta


# --- assuntos da resposta da IA ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Qual capacidade você prefere, 128 ou 256?", (A.CAPACIDADE,)),
        ("Qual capacidade tu prefere?", (A.CAPACIDADE,)),
        ("Qual cor?", (A.COR,)),
        ("Qual cor você prefere?", (A.COR,)),
        ("Prefere o novo ou o seminovo?", (A.CONDICAO,)),
        ("Qual você prefere, novo ou seminovo?", (A.CONDICAO,)),
        ("Quanto pretende investir?", (A.ORCAMENTO,)),
        ("Qual o seu orçamento?", (A.ORCAMENTO,)),
        ("Quando pretende comprar?", (A.DATA,)),
        ("Pra quando você quer fechar?", (A.DATA,)),
        ("Como vai pagar, Pix ou cartão?", (A.PAGAMENTO,)),
        ("Em quantas vezes você quer parcelar?", (A.PARCELAS,)),
        ("Você tem algum aparelho para dar na troca?", (A.TROCA,)),
        ("Como está a bateria e a tela do seu iPhone?", (A.ESTADO_USADO,)),
        ("Qual o estado do seu usado?", (A.ESTADO_USADO,)),
        ("Que dia você consegue retirar na loja?", (A.RETIRADA,)),
        ("Posso te ajudar com mais alguma coisa?", ()),
    ],
)
def test_assunto_de_cada_pergunta(texto: str, esperado: tuple[A, ...]) -> None:
    assert assuntos_da_resposta(texto) == esperado


def test_so_frases_com_interrogacao_contam() -> None:
    assert assuntos_da_resposta("A cor preta tá linda.") == ()
    assert assuntos_da_resposta("Temos 128 e 256 de capacidade! Qual cor você prefere?") == (A.COR,)


def test_assuntos_sem_repetir_e_na_ordem() -> None:
    texto = "Qual cor? Qual capacidade? E a cor de novo?"
    assert assuntos_da_resposta(texto) == (A.COR, A.CAPACIDADE)


def test_acentos_e_caixa_nao_importam() -> None:
    assert assuntos_da_resposta("QUAL ORÇAMENTO você tem?") == (A.ORCAMENTO,)


# --- o cliente respondeu? ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("assunto", "fala"),
    [
        (A.CAPACIDADE, "256"),
        (A.CAPACIDADE, "o de 128gb"),
        (A.CAPACIDADE, "1 tera"),
        (A.COR, "preto"),
        (A.COR, "quero o azul"),
        (A.ORCAMENTO, "uns 5 mil"),
        (A.ORCAMENTO, "R$ 4.500"),
        (A.DATA, "compro hoje"),
        (A.DATA, "semana que vem"),
        (A.PAGAMENTO, "pix"),
        (A.PAGAMENTO, "no cartão"),
        (A.PARCELAS, "10x"),
        (A.PARCELAS, "em 12 vezes"),
        (A.TROCA, "tenho um iphone 13"),
        (A.TROCA, "quero dar o meu usado"),
        (A.ESTADO_USADO, "bateria 82, tela trincada"),
        (A.RETIRADA, "amanhã às 15h"),
    ],
)
def test_fala_com_o_dado_responde(assunto: A, fala: str) -> None:
    assert respondeu(assunto, [fala]) is True


@pytest.mark.parametrize("assunto", list(A))
@pytest.mark.parametrize("fala", ["tanto faz", "não", "não tenho", "qualquer um"])
def test_negativa_e_tanto_faz_contam_como_resposta(assunto: A, fala: str) -> None:
    assert respondeu(assunto, [fala]) is True


@pytest.mark.parametrize("assunto", list(A))
def test_passa_a_visao_nao_responde_nada(assunto: A) -> None:
    assert respondeu(assunto, ["passa a visão"]) is False


@pytest.mark.parametrize(
    "fala", ["novo", "quero o seminovo", "o novo mesmo", "usado, de preferência"]
)
def test_fala_com_a_condicao_responde(fala: str) -> None:
    assert respondeu(A.CONDICAO, [fala]) is True


@pytest.mark.parametrize(
    "fala",
    [
        "o seminovo tem quanto de % de bateria?",
        "o novo tem garantia?",
        "seminovo tem?",
        "qual a bateria do seminovo",
    ],
)
def test_pergunta_sobre_a_condicao_nao_responde(fala: str) -> None:
    """Regressao 2026-12-16: perguntar da bateria do seminovo nao e escolher o seminovo."""
    assert respondeu(A.CONDICAO, [fala]) is False


@pytest.mark.parametrize(
    "fala",
    [
        "o seminovo tem quanto de % de bateria?",
        "o novo tem garantia?",
        "qual a bateria do seminovo",
    ],
)
def test_pergunta_sobre_a_condicao_nao_e_ignorada(fala: str) -> None:
    """Revisao do PR 487: pergunta sobre a condicao nao e resposta, mas tambem nao e a pergunta
    ignorada (que viraria "tanto faz" e "assuma a mais cara")."""
    assert ignoradas([A.CONDICAO], [fala]) == ()


@pytest.mark.parametrize(
    "fala",
    ["quais tem disponível?", "quais cores tem?", "tem de quanto?", "que cores tem disponíveis?"],
)
@pytest.mark.parametrize("assunto", [A.COR, A.CAPACIDADE])
def test_pergunta_das_opcoes_nao_deixa_a_cor_nem_a_capacidade_ignoradas(
    assunto: A, fala: str
) -> None:
    """Caso real de 2026-12-19: a IA perguntou a cor, o cliente devolveu "quais tem
    disponivel?" e o codigo gravou "tanto faz" para a cor."""
    assert ignoradas([assunto], [fala]) == ()


def test_condicao_sem_resposta_nem_pergunta_continua_ignorada() -> None:
    assert ignoradas([A.CONDICAO], ["passa a visão"]) == (A.CONDICAO,)


def test_condicao_nao_e_respondida_por_outro_assunto() -> None:
    assert respondeu(A.CONDICAO, ["qual a cor?"]) is False
    assert respondeu(A.CONDICAO, ["passa a visão"]) is False


def test_campo_do_assunto() -> None:
    assert CAMPO_DO_ASSUNTO == {
        A.CAPACIDADE: CampoPreferencia.CAPACIDADE,
        A.CONDICAO: CampoPreferencia.CONDICAO,
        A.COR: CampoPreferencia.COR,
    }


def test_pergunta_de_preco_nao_responde_a_cor() -> None:
    assert respondeu(A.COR, ["qual o menor preço final mesmo?"]) is False


def test_qualquer_fala_do_turno_basta() -> None:
    assert respondeu(A.CAPACIDADE, ["oi", "passa a visão", "256"]) is True
    assert respondeu(A.CAPACIDADE, []) is False


# --- ignoradas ---------------------------------------------------------------------------------


def test_capacidade_ignorada_com_passa_a_visao() -> None:
    assert ignoradas((A.CAPACIDADE,), ["passa a visão"]) == (A.CAPACIDADE,)


def test_capacidade_respondida_nao_e_ignorada() -> None:
    assert ignoradas((A.CAPACIDADE,), ["256"]) == ()


def test_tanto_faz_nao_e_ignorar() -> None:
    assert ignoradas((A.CAPACIDADE,), ["tanto faz"]) == ()


def test_cor_ignorada_com_pergunta_de_preco() -> None:
    assert ignoradas((A.COR,), ["qual o menor preço final mesmo?"]) == (A.COR,)


def test_pedido_de_preco_deixa_perguntar_de_novo_so_a_data() -> None:
    """Spec 023 (2026-12-10): a data trava o preco; o cliente que pula a pergunta e pede o preco
    de novo precisa ouvir de novo o que falta. Spec 037: capacidade, condicao e cor deixaram de
    travar (a mais cara e assumida), entao so a data volta."""
    ignorados = (A.CAPACIDADE, A.CONDICAO, A.DATA, A.COR)
    assert podem_ser_perguntados_de_novo(ignorados, ["só me fala o preço"]) == (A.DATA,)


def test_sem_pedido_de_preco_nada_pode_ser_perguntado_de_novo() -> None:
    assert podem_ser_perguntados_de_novo((A.DATA,), ["tem na cor azul?"]) == ()


def test_ignoradas_so_as_nao_respondidas_e_sem_repetir() -> None:
    anteriores = (A.COR, A.CAPACIDADE, A.COR)
    assert ignoradas(anteriores, ["256"]) == (A.COR,)


def test_sem_anteriores_nada_e_ignorado() -> None:
    assert ignoradas((), ["passa a visão"]) == ()


@pytest.mark.parametrize(
    "fala", ["sim", "tem sim", "tá inteira", "intacta", "tá perfeita", "ta ok", "87", "está com 85"]
)
def test_afirmativa_e_numero_respondem_ao_estado_do_usado(fala: str) -> None:
    """Revisao do PR #241 (rodada 1): "sim" a "A tela esta trincada?" e "87" a "Quanto esta a
    bateria?" sao respostas; sem isso o gancho cortava a proxima pergunta do questionario."""
    assert respondeu(AssuntoPergunta.ESTADO_USADO, [fala]) is True


@pytest.mark.parametrize(
    ("assunto", "fala"),
    [
        (AssuntoPergunta.COR, "sim"),
        (AssuntoPergunta.PAGAMENTO, "isso"),
        (AssuntoPergunta.TROCA, "tenho"),
    ],
)
def test_sim_responde_pergunta_de_sim_ou_nao(assunto: AssuntoPergunta, fala: str) -> None:
    """ "Pode ser o preto?" / "Vai ser no Pix?" respondidas com "sim"."""
    assert respondeu(assunto, [fala]) is True


@pytest.mark.parametrize(
    ("assunto", "fala"),
    [
        (A.COR, "tem desconto no pix?"),
        (A.CAPACIDADE, "pode me passar o preço?"),
        (A.CAPACIDADE, "tem como parcelar?"),
        (A.COR, "ok mas qual o menor preço final?"),
        (A.COR, "tem desconto no pix"),
    ],
)
def test_pergunta_nova_que_comeca_com_afirmativa_nao_responde(assunto: A, fala: str) -> None:
    """Revisao do PR #241 (rodada 2): "tem...", "pode..." no comeco de uma pergunta nova do
    cliente nao respondem a pergunta anterior da IA (PRD 010, regra 7)."""
    assert not respondeu(assunto, [fala])


@pytest.mark.parametrize("fala", ["sim", "tem sim", "pode ser", "ok, pode", "isso mesmo", "Sim!"])
def test_afirmativa_curta_continua_respondendo(fala: str) -> None:
    assert respondeu(A.PAGAMENTO, [fala])


@pytest.mark.parametrize("fala", ["iPhone 13", "quero o de 128", "o 13 pro"])
def test_numero_de_modelo_ou_capacidade_nao_responde_o_estado_do_usado(fala: str) -> None:
    """Revisao do PR #241 (rodada 2, importante): numero solto so vale como bateria."""
    assert not respondeu(A.ESTADO_USADO, [fala])


@pytest.mark.parametrize("fala", ["87", "87%", "está com 85", "bateria 90", "saúde em 82"])
def test_numero_da_bateria_responde_o_estado_do_usado(fala: str) -> None:
    assert respondeu(A.ESTADO_USADO, [fala])


@pytest.mark.parametrize(
    ("fala", "cita"),
    [
        ("quero o azul", True),
        ("pode ser o preto", True),
        ("sim", False),
        ("pode", False),
        ("ok", False),
        ("não", False),
        ("tanto faz a cor", False),
    ],
)
def test_cita_cor(fala: str, cita: bool) -> None:
    assert cita_cor(fala) is cita


# --- frase repetida (spec 015) ---------------------------------------------------------------
# Caso real de 2026-12-07 (simulador, loja demo): da resposta 14 a 20 a IA repetiu a estimativa da
# troca (valor da tabela, preco com troca e o aviso de pre-analise) com a redacao um pouco
# diferente a cada vez.

R14 = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. É só uma "
    "pré-análise, a loja confirma o valor com o aparelho em mãos. Com a troca, o iPhone 16 Pro "
    "Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no cartão. "
    "A tela dele está trincada ou com algum dano?"
)
R16 = (
    "Beleza, a tela tá sem danos. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se "
    "estiver sem detalhes, como pré-análise, e a loja confirma com o aparelho em mãos. Com a "
    "troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir "
    "de R$ 255,96 no cartão. O vidro traseiro tá trincado ou danificado?"
)
P_VALE = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes, como "
    "pré-análise, e a loja confirma com o aparelho em mãos."
)
P_COM_TROCA = (
    "Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a "
    "partir de R$ 255,96 no cartão."
)


def test_resposta_16_repete_o_valor_e_o_preco_com_troca_da_14() -> None:
    assert frases_repetidas(R16, R14) == (P_VALE, P_COM_TROCA)


def test_redacao_diferente_conta_o_criterio_e_o_valor() -> None:
    anterior = "O seu aparelho vale R$ 1.050,00 pela tabela."
    resposta = "Ficou em R$ 1050,00 o valor do usado. Qual a cor?"
    assert frases_repetidas(resposta, anterior) == ("Ficou em R$ 1050,00 o valor do usado.",)


def test_pergunta_da_16_nao_e_retirada() -> None:
    retiradas = frases_repetidas(R16, R14)
    assert all(not f.endswith("?") for f in retiradas)
    assert "O vidro traseiro tá trincado ou danificado?" not in retiradas


def test_pergunta_com_valor_repetido_fica() -> None:
    assert frases_repetidas("Fecha em R$ 3.950,00 no Pix?", "Fica R$ 3.950,00 no Pix.") == ()


def test_valor_novo_nao_e_repeticao() -> None:
    assert frases_repetidas("Agora fica R$ 3.700,00 no Pix.", "Fica R$ 3.950,00 no Pix.") == ()


def test_sem_resposta_anterior_nada_e_repetido() -> None:
    assert frases_repetidas(R16, None) == ()
    assert frases_repetidas(R16, "") == ()


def test_aviso_de_pre_analise_repetido_sem_valor() -> None:
    anterior = "Isso é só uma pré-análise, a loja confirma com o aparelho em mãos."
    resposta = "Fechou. A loja confirma com o aparelho em mãos. Qual a bateria?"
    assert frases_repetidas(resposta, anterior) == ("A loja confirma com o aparelho em mãos.",)


def test_aviso_novo_nao_e_repeticao() -> None:
    resposta = "É só uma pré-análise, a loja confirma com o aparelho em mãos."
    assert frases_repetidas(resposta, "Beleza, qual a capacidade?") == ()


def test_frase_sem_valor_nem_aviso_nao_e_repeticao() -> None:
    assert frases_repetidas("Beleza, a tela tá sem danos.", "Beleza, a tela tá sem danos.") == ()


def test_frases_repetidas_sem_duplicata() -> None:
    anterior = "Fica R$ 1.000,00."
    resposta = "Fica R$ 1.000,00. Fica R$ 1.000,00."
    assert frases_repetidas(resposta, anterior) == ("Fica R$ 1.000,00.",)


def test_sem_frases_retira_so_as_frases_pedidas() -> None:
    saida = sem_frases(R16, frases_repetidas(R16, R14))
    assert saida == "Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"


def test_sem_frases_em_linhas_separadas_nao_deixa_linha_vazia() -> None:
    texto = "Fica R$ 1.000,00 no Pix.\nQual a cor?"
    assert sem_frases(texto, ["Fica R$ 1.000,00 no Pix."]) == "Qual a cor?"


def test_sem_frases_sobrando_vazio_devolve_a_original() -> None:
    texto = "Fica R$ 1.000,00 no Pix."
    assert sem_frases(texto, ["Fica R$ 1.000,00 no Pix."]) == texto


def test_sem_frases_sem_nada_a_retirar_devolve_igual() -> None:
    assert sem_frases("Oi, tudo bem?", []) == "Oi, tudo bem?"


def test_frase_com_valor_dito_e_valor_novo_nao_e_repeticao() -> None:
    """Revisao do PR #302 (rodada 1): a simulacao pedida ("simula em 10x") repete o preco com a
    troca e traz a parcela nova; so e repetida a frase em que todos os valores ja foram ditos."""
    anterior = "Com a troca, fica R$ 3.950,00 no Pix ou 18x de R$ 255,96 no cartão."
    resposta = "Com a troca, sai R$ 3.950,00 no Pix ou 10x de R$ 412,00 no cartão."
    assert frases_repetidas(resposta, anterior) == ()


def test_frase_com_todos_os_valores_ja_ditos_e_repeticao() -> None:
    anterior = "Com a troca, fica R$ 3.950,00 no Pix ou 18x de R$ 255,96 no cartão."
    resposta = "Ok. Lembrando: R$ 3.950,00 no Pix ou 18x de R$ 255,96."
    assert frases_repetidas(resposta, anterior) == (
        "Lembrando: R$ 3.950,00 no Pix ou 18x de R$ 255,96.",
    )


@pytest.mark.parametrize(
    "fala",
    [
        "tambem nao, mas me fale o valor do iphone 16 primeiro",
        "também não, mas me fale o valor do iphone 16 primeiro",
        "ok, não tem",
    ],
)
def test_negativa_no_comeco_da_oracao_responde_o_estado_do_usado(fala: str) -> None:
    """Caso de 2026-12-07 (revisao do PR #309): "tambem nao, mas me fale o valor..." respondeu a
    pergunta do vidro traseiro; sem aceitar a negativa, o estado do usado contava como ignorado e
    a pergunta da carcaca era cortada."""
    assert respondeu(A.ESTADO_USADO, [fala]) is True


# --- pergunta nao e escolha (regressao 2026-12-16) ---------------------------------------------


@pytest.mark.parametrize(
    ("fala", "condicao", "esperado"),
    [
        ("quero o seminovo", Condicao.SEMINOVO, True),
        ("pode ser seminovo", Condicao.SEMINOVO, True),
        ("vou de novo", Condicao.NOVO, True),
        ("seminovo", Condicao.SEMINOVO, True),
        ("o novo mesmo", Condicao.NOVO, True),
        ("prefiro o Seminovo!", Condicao.SEMINOVO, True),
        ("fico com o seminovo, qual a bateria dele?", Condicao.SEMINOVO, True),
        ("novo, não seminovo", Condicao.NOVO, True),
        ("o seminovo tem quanto de % de bateria?", Condicao.SEMINOVO, False),
        ("o novo tem garantia?", Condicao.NOVO, False),
        ("seminovo tem?", Condicao.SEMINOVO, False),
        ("qual a bateria do seminovo", Condicao.SEMINOVO, False),
        ("como é o seminovo", Condicao.SEMINOVO, False),
        ("não quero o seminovo", Condicao.SEMINOVO, False),
        ("quero o seminovo", Condicao.NOVO, False),
        ("quero esse", Condicao.SEMINOVO, False),
        ("", Condicao.SEMINOVO, False),
    ],
)
def test_escolheu_condicao(fala: str, condicao: Condicao, esperado: bool) -> None:
    assert escolheu_condicao(fala, condicao) is esperado


# --- valor dito em qualquer resposta da conversa (spec 056, EQ-432) -----------------------------


def test_valores_em_reais_e_publico() -> None:
    assert valores_em_reais("Fica R$ 5.984,05 no Pix ou 12x de R$ 593,10.") == {
        Decimal("5984.05"),
        Decimal("593.10"),
    }


def test_valor_dito_em_resposta_mais_antiga_e_repeticao() -> None:
    """Caso de 2026-12-17: o preco saiu na 3a resposta e voltou na 5a; a 4a nao o tinha."""
    anterior = "O preto ficou confirmado. Você tem algum aparelho pra dar na troca?"
    resposta = "Fica R$ 5.984,05 no Pix ou até 12x de R$ 593,10 no cartão."
    ditos = frozenset({Decimal("5984.05"), Decimal("593.10")})

    assert frases_repetidas(resposta, anterior) == ()  # so a ultima: nao pegava
    assert frases_repetidas(resposta, anterior, ditos) == (resposta,)


def test_valor_novo_mantem_a_frase_mesmo_com_ditos() -> None:
    ditos = frozenset({Decimal("5984.05")})
    assert frases_repetidas("Com a troca fica R$ 4.900,00 no Pix.", None, ditos) == ()


def test_so_parte_dos_valores_ditos_mantem_a_frase() -> None:
    ditos = frozenset({Decimal("5984.05")})
    assert frases_repetidas("Fica R$ 5.984,05 ou 12x de R$ 593,10.", None, ditos) == ()


def test_valores_da_anterior_e_dos_ditos_somam() -> None:
    ditos = frozenset({Decimal("5984.05")})
    anterior = "Em 12x de R$ 593,10."
    resposta = "Fica R$ 5.984,05 ou 12x de R$ 593,10."
    assert frases_repetidas(resposta, anterior, ditos) == (resposta,)


def test_pergunta_com_valor_dito_continua_fora() -> None:
    ditos = frozenset({Decimal("5984.05")})
    assert frases_repetidas("Fecha em R$ 5.984,05 no Pix?", None, ditos) == ()
