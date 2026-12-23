"""Spec 079: a IA nao diz mais "pre-avaliacao, valor final confirmado na loja" (pedido do dono,
2026-12-23, com a conversa do simulador daquele dia: o aviso saia na oferta, na ficha e no
fechamento). As frases abaixo sao as que a IA e o codigo escreveram."""

import itertools
import json
import re
import time

import pytest

from app.application.agente.ferramentas import MOTIVOS_LOJA
from app.application.agente.pre_avaliacao import sem_pre_avaliacao
from app.application.agente.texto_resposta import PRE_AVALIACAO, validar_saida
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
            "Na estimativa, seu iPhone 13 fica em R$ 2.000,00.",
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
        # revisao do PR #517: a ligacao sai junto com o aviso
        *(
            (
                f"Fica *5x de R$ 739,28* (total R$ 3.696,40){liga} o valor final é confirmado na "
                "loja com o aparelho em mãos. Vamos prosseguir?",
                "Fica *5x de R$ 739,28* (total R$ 3.696,40). Vamos prosseguir?",
            )
            for liga in (
                ", lembrando que",
                ", e lembrando que",
                ", mas",
                ", só que",
                ", sendo que",
                ", vale lembrar que",
                ". Lembrando que",
                ". Só lembrando que",
                ". Obs.:",
            )
        ),
        (
            "Fica R$ 900,00. O valor final é confirmado na loja? Fechamos?",
            "Fica R$ 900,00. Fechamos?",
        ),
        (
            "Anotei a compra para hoje, e o valor final é confirmado na loja.",
            "Anotei a compra para hoje.",
        ),
        (
            "O valor final é confirmado na loja, mas a troca já ajuda bastante.",
            "O vendedor acompanha tudo com você, mas a troca já ajuda bastante.",
        ),
        (
            "Os valores são confirmados na loja com o aparelho em mãos. Qual a cor?",
            "Qual a cor?",
        ),
        (
            "O valor de R$ 900,00 é confirmado na loja com o aparelho em mãos.",
            "O valor é de R$ 900,00.",
        ),
        *(
            (f"Fica R$ 900,00{aviso} Fechamos?", "Fica R$ 900,00. Fechamos?")
            for aviso in (
                ", e o valor final a loja confirma com o aparelho em mãos.",
                ", valor final sujeito à avaliação do aparelho na loja.",
                ", mas lembrando: valor final confirmado na loja com o aparelho em mãos.",
                ". O valor final é confirmado na loja, ok?",
            )
        ),
        ("Vale R$ 900,00. A confirmação final é feita na loja.", "Vale R$ 900,00."),
        ("*Pré-avaliação:* R$ 900,00", "*Estimativa:* R$ 900,00"),
        ("Seu iPhone vale R$ 900,00 na pré-avaliação.", "Seu iPhone vale R$ 900,00 na estimativa."),
        # o motivo da avaliacao na loja continua sendo dito
        (
            "Como a tela do seu iPhone já foi trocada, a loja confirma o valor com o aparelho em "
            "mãos. Qual iPhone você procura?",
            "Como a tela do seu iPhone já foi trocada, a avaliação é feita na loja. Qual "
            "iPhone você procura?",
        ),
        (
            "Como a tela já foi trocada, seu iPhone precisa ser avaliado na loja, e o valor final "
            "é confirmado na loja com o aparelho em mãos.",
            "Como a tela já foi trocada, seu iPhone precisa ser avaliado na loja.",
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
        "O iPhone 17 sai por R$ 5.000,00, e sobre o AirPods Max, o vendedor confirma o valor.",
        "Sobre o AirPods Max, o vendedor confirma o valor com você.",
        "O AirPods Max não está aqui, e o vendedor confirma o valor na loja.",
        "A entrega é por motoboy, e o vendedor confirma o valor e o horário com você.",
        "Fica R$ 900,00, e o vendedor confirma o valor da entrega na loja.",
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
    for parte in ("R$ 1,00, como pré-análise e a loja confirma ", "e mas com que ", "o valor de "):
        inicio = time.perf_counter()
        sem_pre_avaliacao(parte * 200 + "x")
        assert time.perf_counter() - inicio < 1


AVISO = "o valor final é confirmado na loja com o aparelho em mãos"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        # 2a revisao do PR #517: o motivo da loja, antes ou depois do aviso
        *(
            (f"{motivo} {AVISO}.", f"{motivo} a avaliação é feita na loja.")
            for motivo in (
                "A tela do seu iPhone já foi trocada, então",
                "Seu iPhone 13 está com a tela trocada, por isso",
                "A tela já foi trocada, e nesse caso",
                "Com a tela trocada,",
                "Quando a peça já foi trocada,",
                "Se a tela já foi trocada,",
            )
        ),
        (
            "A loja confirma o valor com o aparelho em mãos, porque a tela já foi trocada.",
            "A avaliação é feita na loja, porque a tela já foi trocada.",
        ),
        # sem falar do usado, nada de avaliacao
        (f"Como combinado, {AVISO}.", "Como combinado, o vendedor acompanha tudo com você."),
        (
            f"Por ser uma compra sem troca, {AVISO}.",
            "Por ser uma compra sem troca, o vendedor acompanha tudo com você.",
        ),
        # a pergunta e a informacao curtas ficam
        (f"Vamos prosseguir, lembrando que {AVISO}?", "Vamos prosseguir?"),
        (f"Qual iPhone você procura, lembrando que {AVISO}?", "Qual iPhone você procura?"),
        (f"Anotei sua retirada, lembrando que {AVISO}.", "Anotei sua retirada."),
        (f"Pode vir amanhã, só que {AVISO}.", "Pode vir amanhã."),
        (f"Fica R$ 900,00 — {AVISO}.", "Fica R$ 900,00."),
        (
            "Essa é só uma pré-avaliação do seu aparelho.",
            "Essa é só uma estimativa do seu aparelho.",
        ),
        (f"Fica R$ 900,00.\n_{AVISO}_", "Fica R$ 900,00."),
    ],
)
def test_a_frase_continua_completa(texto: str, esperado: str) -> None:
    assert sem_pre_avaliacao(texto) == esperado


_SOBRA_QUEBRADA = re.compile(
    r"(?:\b(?:e|mas|que|então|por isso|caso|porque|com|lembrando|embora)|[,;:—–-])\s*[.!?]*$"
    r"|\s[.,?]|,\.|pr[eé]-|aparelho em m[aã]os|confirmad[oa] na loja",
    re.IGNORECASE,
)


def test_nenhuma_ligacao_deixa_a_frase_quebrada() -> None:
    """Comeco x ligacao x aviso x fim: o aviso some e nenhuma frase termina pendurada."""
    comecos = ("Fica R$ 900,00 no Pix", "A tela já foi trocada", "Com a troca", "Anotei")
    ligacoes = (
        ", ", " e ", ", mas ", ", então ", ", por isso ", ", lembrando que ", " — ", ". ", ": ",
        ", só que ", ", já que ", ", e olha que ", ", porque ", ", embora ", ", no entanto ",
    )  # fmt: skip
    avisos = (
        AVISO,
        "a loja confirma o valor com o aparelho em mãos",
        "valor final confirmado na loja com o aparelho em mãos",
        "essa é uma pré-avaliação",
        "é uma pré-avaliação, valor final confirmado na loja",
        "sujeito a confirmação na loja",
    )
    fins = (".", "?", ", ok?", ", e te espero amanhã.", " no dia da retirada.")
    for partes in itertools.product(comecos, ligacoes, avisos, fins):
        saida = sem_pre_avaliacao("".join(partes))
        assert saida, partes
        for frase in re.split(r"(?<=[.!?])\s+", saida):
            assert not _SOBRA_QUEBRADA.search(frase), (partes, saida)
