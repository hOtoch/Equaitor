"""Spec 079: a IA nao diz mais "pre-avaliacao, valor final confirmado na loja" (pedido do dono,
2026-12-23, com a conversa do simulador daquele dia: o aviso saia na oferta, na ficha e no
fechamento). As frases abaixo sao as que a IA e o codigo escreveram."""

import json

import pytest

from app.application.agente.ferramentas import MOTIVOS_LOJA
from app.application.agente.texto_resposta import PRE_AVALIACAO, sem_pre_avaliacao, validar_saida
from app.domain.troca import MotivoLoja


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        (
            "No cartão, o iPhone 17 fica em *5x de até R$ 1.359,20* (total até R$ 6.796,00), com "
            "valor final confirmado na loja com o aparelho em mãos. Vamos prosseguir com essa "
            "oferta?",
            "No cartão, o iPhone 17 fica em *5x de até R$ 1.359,20* (total até R$ 6.796,00). "
            "Vamos prosseguir com essa oferta?",
        ),
        (
            "Fica R$ 3.100,00 no Pix.\n\nObs.: esta é uma pré-avaliação. O valor final é "
            "confirmado na loja com o aparelho em mãos.\n\nEstá tudo certo?",
            "Fica R$ 3.100,00 no Pix.\n\nEstá tudo certo?",
        ),
        (
            "Fica R$ 4.699,00. É uma pré-avaliação, valor final confirmado na loja com o aparelho "
            "em mãos. Vamos prosseguir?",
            "Fica R$ 4.699,00. Vamos prosseguir?",
        ),
        (
            "Essa é uma pré-análise: o valor final é confirmado na loja, com o aparelho em mãos. "
            "Quando você pretende comprar?",
            "Quando você pretende comprar?",
        ),
        (
            "Seu iPhone 11 vale cerca de *R$ 1.150,00*, como pré-análise: a loja confirma com o "
            "aparelho em mãos. Como prefere pagar?",
            "Seu iPhone 11 vale cerca de *R$ 1.150,00*. Como prefere pagar?",
        ),
        (
            "Ele vale R$ 1.150,00 se estiver sem detalhes, como pré-análise, e a loja confirma "
            "com o aparelho em mãos.",
            "Ele vale R$ 1.150,00 se estiver sem detalhes.",
        ),
        (
            "Sai por R$ 4.830,00, e o valor final é confirmado na loja. Fechamos?",
            "Sai por R$ 4.830,00. Fechamos?",
        ),
        (
            "Na pré-avaliação, seu iPhone 13 fica em R$ 2.000,00.",
            "Seu iPhone 13 fica em R$ 2.000,00.",
        ),
        (
            "Sai por cerca de R$ 900,00, numa pré-análise que a loja confirma. Como vai pagar?",
            "Sai por cerca de R$ 900,00. Como vai pagar?",
        ),
        ("Fica R$ 900,00. Na loja confirmamos o valor final. Ok?", "Fica R$ 900,00. Ok?"),
        (
            "Fica R$ 900,00. O valor da troca é confirmado pelo vendedor na loja. Ok?",
            "Fica R$ 900,00. Ok?",
        ),
        ("Vale R$ 900,00 (como pré-análise). Serve?", "Vale R$ 900,00. Serve?"),
        (
            "O valor de R$ 900,00 é uma pré-avaliação. Pode ser?",
            "O valor de R$ 900,00 é uma estimativa. Pode ser?",
        ),
        (
            "Fica R$ 900,00, sujeito a confirmação na loja com o aparelho em mãos. Fechamos?",
            "Fica R$ 900,00. Fechamos?",
        ),
        (
            "Fica R$ 900,00. O vendedor confirma o valor final na loja. Fechamos?",
            "Fica R$ 900,00. Fechamos?",
        ),
        ("Vale R$ 1.150,00 (pré-avaliação). Pode ser?", "Vale R$ 1.150,00. Pode ser?"),
    ],
)
def test_o_aviso_sai_e_o_resto_fica(texto: str, esperado: str) -> None:
    assert sem_pre_avaliacao(texto) == esperado
    r = validar_saida(texto)
    assert r.texto == esperado and PRE_AVALIACAO in r.correcoes


@pytest.mark.parametrize(
    "texto",
    [
        "A bateria é confirmada na loja.",
        "O vendedor confirma o valor da entrega pra você.",
        "A taxa de entrega e o horário exato são confirmados pelo vendedor.",
        "Peça já trocada precisa ser avaliada com o aparelho em mãos.",
        "Seu usado será avaliado na loja. O valor abaixo não inclui a troca.\nValor final: "
        "R$ 5.984,05 à vista no Pix",
        "O vendedor confirma a cor na loja. Fica R$ 3.100,00 no Pix.",
        "Pode sim! Você confere o aparelho em mãos na loja antes de pagar.",
        *MOTIVOS_LOJA.values(),
    ],
)
def test_o_que_nao_e_o_aviso_fica(texto: str) -> None:
    """O motivo de um usado ir para avaliacao na loja continua sendo dito."""
    assert sem_pre_avaliacao(texto) == texto


def test_so_o_aviso_vira_a_frase_do_vendedor() -> None:
    r = validar_saida("É uma pré-avaliação, valor final confirmado na loja.")
    assert r.texto == "O vendedor confirma esse detalhe na loja."


def test_motivo_da_avaliacao_na_loja_continua() -> None:
    assert "aparelho em mãos" in json.dumps(
        MOTIVOS_LOJA[MotivoLoja.PECA_TROCADA], ensure_ascii=False
    )


def test_mensagem_repetida_nao_trava() -> None:
    texto = "R$ 1.000,00, como pré-análise e a loja confirma " * 200
    assert "pré-análise" not in sem_pre_avaliacao(texto + "x")
