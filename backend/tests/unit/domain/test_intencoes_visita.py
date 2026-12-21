"""`quer_ver_na_loja` (spec 073, EQ-560): o cliente quer ver o aparelho ou fechar na loja.

Caso real de 2026-12-21: "queria dar uma olhada nele pessoalmente, consigo ir ai amanha" foi
respondido com "Serve pra voce?". A frase precisa ser reconhecida; perguntas de horario e a
retirada de um pedido confirmado nao.
"""

from __future__ import annotations

import pytest

from app.domain.intencoes import quer_ver_na_loja


@pytest.mark.parametrize(
    "fala",
    [
        "queria dar uma olhada nele pessoalmente, consigo ir ai amanha",
        "quero ver pessoalmente antes de comprar",
        "queria olhar ele pessoalmente",
        "posso ir aí ver o aparelho?",
        "vou passar aí pra ver",
        "dá pra eu passar aí hoje?",
        "prefiro fechar na loja",
        "quero fechar aí na loja amanhã",
        "prefiro pessoalmente",
        "posso ir aí amanhã?",
        "consigo ir aí hoje à tarde?",
        "quero conhecer a loja e ver o celular de perto",
        "dá pra ver ao vivo?",
        "vou aí ver ele",
        "queria ir até aí olhar o celular",
        "quero comprar na loja mesmo",
        "posso passar aí pra ver?",
        "vou aí amanhã ver",
        "posso ir aí dar uma olhada?",
        "vou dar uma passada aí pra dar uma olhada",
        "queria dar uma olhadinha nele de perto",
        "vou passar aí pra dar uma olhada se tem o 15",
        "prefiro fechar pessoalmente",
        "quero comprar aí na loja",
        "fecho aí na loja amanhã",
        "vou fechar a compra na loja",
        "quero comprar o iPhone 15 na loja",
        "na loja eu fecho",
        "vou aí fechar",
        "passo aí amanhã pra comprar",
    ],
)
def test_reconhece_quem_quer_ver_ou_fechar_na_loja(fala: str) -> None:
    assert quer_ver_na_loja(fala) is True


@pytest.mark.parametrize(
    "fala",
    [
        "que horas vocês abrem?",
        "vocês abrem sábado?",
        "qual o endereço da loja?",
        "vou aí retirar",
        "posso ir aí retirar amanhã?",
        "vou passar aí pra buscar o pedido",
        "quero retirar na loja",
        "me manda uma foto dele",
        "queria dar uma olhada nas fotos",
        "quanto custa o iPhone 17 Pro?",
        "vou pensar e te falo",
        "",
        # revisao 1 do PR #511: "comprar/fechar" com um "ai/la" solto virava pedido de visita e
        # mandava para a loja quem queria fechar pelo WhatsApp
        "aí sim, quero comprar",
        "quero comprar o 15, aí você me passa o pix?",
        "consigo resolver aí pelo whatsapp mesmo?",
        "dá pra fechar aí por 5 mil?",
        "quero fechar, manda o pix aí",
        "lá no Mercado Livre eu compro mais barato",
    ],
)
def test_nao_pega_horario_retirada_nem_conversa_comum(fala: str) -> None:
    assert quer_ver_na_loja(fala) is False


@pytest.mark.parametrize(
    "fala",
    [
        "nao vou poder ir ai",
        "nao vou mais passar ai",
        "não vou conseguir ir aí ver",
        "não posso ir aí hoje",
        "nao consigo passar ai",
        "não dá pra ir aí",
        "não vai dar pra eu passar na loja",
        "infelizmente não vou mais ver ele pessoalmente",
        "não tenho como ir aí",
        "não vou conseguir dar uma olhada",
    ],
)
def test_negacao_de_ir_passar_ou_ver_nao_e_pedido_de_visita(fala: str) -> None:
    """EQ-559: "nao vou poder ir ai" virava pedido de visita."""
    assert quer_ver_na_loja(fala) is False


@pytest.mark.parametrize(
    "fala",
    [
        "nao consigo ir hoje, mas amanha vou ai ver",
        "não quero ver foto. posso ir aí ver?",
        "não vou comprar sem ver pessoalmente",
        "se não for incômodo posso ir aí ver?",
    ],
)
def test_negacao_de_outra_coisa_continua_sendo_visita(fala: str) -> None:
    assert quer_ver_na_loja(fala) is True


def test_ver_ai_no_sentido_de_conferir_nao_e_visita() -> None:
    assert quer_ver_na_loja("vou ver aí o preço e te falo") is False


@pytest.mark.parametrize(
    "fala",
    [
        "dá uma olhada aí se tem o 15",
        "tem como dar uma olhada no preço pra mim?",
        "vou dar uma olhada e te falo",
        "dá uma olhada aí na loja se tem o 15",
        "dá uma olhada no preço na loja pra mim?",
        "Queria dar uma olhadinha nele",
    ],
)
def test_olhada_sem_ida_presencial_nao_e_pedido_de_visita(fala: str) -> None:
    """EQ-559: qualquer "olhada" ligava `visita_pedida` e prendia o objetivo no horario da visita.
    So conta quando a fala indica ir ou ver pessoalmente."""
    assert quer_ver_na_loja(fala) is False
