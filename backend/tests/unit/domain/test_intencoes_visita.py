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
        "Queria dar uma olhadinha nele",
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
    ],
)
def test_nao_pega_horario_retirada_nem_conversa_comum(fala: str) -> None:
    assert quer_ver_na_loja(fala) is False


def test_ver_ai_no_sentido_de_conferir_nao_e_visita() -> None:
    assert quer_ver_na_loja("vou ver aí o preço e te falo") is False
