"""O valor unico que a IA perguntou e o cliente aceitou (spec 076, EQ-602).

Caso real de 2026-12-22 (simulador): "so temos 256GB... essa capacidade serve?" seguido de "serve"
nao gravava os 256GB, porque o codigo so gravava o que o cliente escrevia com todas as letras.
"""

from __future__ import annotations

import pytest

from app.domain.aceite_da_pergunta import ValoresAceitos, sim_a_outro_assunto, valores_aceitos
from app.domain.estoque import Condicao

M16 = "iPhone 16"
SO_256 = "Não, desse modelo só temos *256GB* no momento. Essa capacidade serve para o presente?"


@pytest.mark.parametrize(
    ("fala", "resposta", "esperado"),
    [
        ("serve", SO_256, ValoresAceitos(capacidade_gb=256)),
        (
            "blz",
            "Não temos de 512GB, só de 256GB. Serve?",
            ValoresAceitos(capacidade_gb=256),
        ),
        (
            "fechado",
            "Tenho o de 256GB preto. Pode ser?",
            ValoresAceitos(capacidade_gb=256, cor="preto"),
        ),
        (
            "top",
            "O seminovo de 128GB te atende?",
            ValoresAceitos(capacidade_gb=128, condicao=Condicao.SEMINOVO),
        ),
        ("sim", "Só tenho o lacrado. Quer esse?", ValoresAceitos(condicao=Condicao.NOVO)),
        (
            "pode ser",
            "Esse está em Desert Titanium. Essa cor serve?",
            ValoresAceitos(cor="Desert Titanium"),
        ),
        # o valor citado na pergunta vence os outros da resposta
        (
            "serve",
            "Temos 128GB e 256GB. O de 256GB te atende?",
            ValoresAceitos(capacidade_gb=256),
        ),
        # o preco nao vira capacidade nem modelo
        (
            "ok",
            "O iPhone 16 de 256GB sai por R$ 5.984,15 com 12 meses de garantia. Serve?",
            ValoresAceitos(capacidade_gb=256),
        ),
        (
            "show",
            "O de 512GB esgotou. Tenho o de 256GB em 10x sem juros. Serve?",
            ValoresAceitos(capacidade_gb=256),
        ),
        (
            "ok",
            "Só o de 256GB. A capinha preta vai de brinde. Essa capacidade serve?",
            ValoresAceitos(capacidade_gb=256),
        ),
    ],
)
def test_prova(fala: str, resposta: str, esperado: ValoresAceitos) -> None:
    assert valores_aceitos(fala, resposta, M16) == esperado


@pytest.mark.parametrize(
    ("fala", "resposta"),
    [
        # nao e um "sim"
        ("serve?", SO_256),
        ("não serve", SO_256),
        ("serve, mas queria outro", SO_256),
        ("quanto custa?", SO_256),
        # sem resposta anterior ou sem pergunta
        ("sim", None),
        ("sim", ""),
        ("sim", "Só temos o de 256GB."),
        # duas opcoes e pergunta aberta
        ("sim", "Prefere preto ou azul?"),
        ("sim", "Tenho o de 256GB. Prefere o preto ou o azul?"),
        ("ok", "Tenho o de 256GB. Qual cor você prefere?"),
        ("ok", "Tenho o de 256GB. Que cor você quer?"),
        ("ok", "Tenho o preto. Quanto de memória você precisa?"),
        ("sim", "Tenho o preto. Tem alguma cor de preferência?"),
        ("sim", "Tenho o de 256GB. Quer outra capacidade?"),
        # o "sim" pede o que a resposta nao oferece, ou fala do aparelho dele
        ("sim", "Só temos o de 256GB. Você precisa de mais memória?"),
        ("sim", "Só temos o de 256GB. Quer que eu te avise se chegar o maior?"),
        ("sim", "Só temos o de 256GB. Prefere esperar chegar?"),
        ("sim", "Só temos o de 256GB. O seu aparelho é de 128GB, pode ser?"),
        ("sim", "Só temos o de 256GB. Você já usa um de 128GB?"),
        # duas perguntas
        ("sim", "Só temos o de 256GB. Essa capacidade serve? Para quando é?"),
        ("sim", "O de 256GB serve e quer ver a foto?"),
        # outro assunto
        ("sim", "O de 256GB sai por R$ 5.984,05. Tem aparelho para dar na troca?"),
        ("sim", "O de 256GB sai por R$ 5.984,05. Vai pagar no pix?"),
        ("sim", "O de 256GB está separado. Posso marcar sua visita amanhã, pode ser?"),
        ("sim", "Só temos o de 256GB. Posso te mandar as fotos, pode ser?"),
        ("sim", "Só temos o de 256GB. Você compra hoje, pode ser?"),
        # dois valores do mesmo atributo
        ("sim", "Temos o de 128GB e o de 256GB. Essa capacidade serve?"),
        ("sim", "Tenho o preto e o azul. Pode ser?"),
        # valor so negado
        ("sim", "Não temos de 512GB. Serve assim mesmo?"),
        # a negacao depois da virgula vale para a frase inteira
        ("sim", "O de 512GB, infelizmente, não temos. Serve o outro?"),
        # aparelho do cliente
        ("sim", "Anotei o seu iPhone 13 de 256GB. Serve assim?"),
        ("sim", "Anotei o seu iPhone de 256GB. Pode ser?"),
        # outro modelo
        ("sim", "Só temos o iPhone 16 Pro de 256GB. Serve?"),
        ("sim", "Só temos o Galaxy S24 de 256GB. Serve?"),
    ],
)
def test_nao_prova(fala: str, resposta: str | None) -> None:
    assert valores_aceitos(fala, resposta, M16) == ValoresAceitos()


def test_sem_modelo_na_ficha_a_resposta_que_cita_um_modelo_nao_prova() -> None:
    assert valores_aceitos("sim", "O iPhone 16 de 256GB serve?", None) == ValoresAceitos()


@pytest.mark.parametrize(
    ("resposta", "esperado"),
    [
        ("Você quer o de 256GB?", ValoresAceitos(capacidade_gb=256)),
        ("Temos preto e Mist Blue. Vai ser o preto?", ValoresAceitos(cor="preto")),
        ("Vamos de lacrado?", ValoresAceitos(condicao=Condicao.NOVO)),
        ("Então fica com o de 256GB preto?", ValoresAceitos(capacidade_gb=256, cor="preto")),
    ],
)
def test_pergunta_que_cita_o_valor_prova(resposta: str, esperado: ValoresAceitos) -> None:
    """Integracao da spec 076: a pergunta direta sobre o valor ("quer o de 256GB?") nao diz
    "capacidade" nem "serve" e tambem vale."""
    assert valores_aceitos("sim", resposta, "iPhone 17") == esperado


@pytest.mark.parametrize(
    "resposta",
    [
        "Você quer o preto ou o azul?",
        "Quer ver o de 256GB?",
        "Quer saber o preço do de 256GB?",
        "Você quer o de 256GB no cartão?",
        "Quer que eu separe o preto para amanhã?",
    ],
)
def test_pergunta_direta_de_outro_assunto_nao_prova(resposta: str) -> None:
    assert valores_aceitos("sim", resposta, "iPhone 17") == ValoresAceitos()


@pytest.mark.parametrize(
    ("resposta", "esperado"),
    [
        (
            "Desse modelo só temos seminovo. Essa condição serve para o presente?",
            ValoresAceitos(condicao=Condicao.SEMINOVO),
        ),
        ("Só temos 256GB. Tudo bem pra você?", ValoresAceitos(capacidade_gb=256)),
        ("Só temos o de 256GB, serve pra você, Ana?", ValoresAceitos(capacidade_gb=256)),
        ("Só temos o de 256GB preto. Ana, serve?", ValoresAceitos(capacidade_gb=256, cor="preto")),
        ("Posso te oferecer o de 256GB preto, pode ser?", ValoresAceitos(256, None, "preto")),
        ("Temos o de 256GB preto. Você quer?", ValoresAceitos(256, None, "preto")),
        # a pergunta sobre um atributo prova so ele
        ("Tenho o de 256GB em preto. Essa cor serve?", ValoresAceitos(cor="preto")),
        ("Tenho em preto. O de 256GB te atende?", ValoresAceitos(capacidade_gb=256)),
    ],
)
def test_pergunta_que_oferece_o_aparelho_prova(resposta: str, esperado: ValoresAceitos) -> None:
    """Revisao do PR #514 (rodada 1): "essa condicao serve?" caia como estado do usado."""
    assert valores_aceitos("serve", resposta, M16) == esperado


@pytest.mark.parametrize(
    "resposta",
    [
        "Tenho o de 256GB. Você tem cor preferida?",
        "Só temos 256GB. Você se importa com a cor?",
        "Só temos 256GB. Você já conhece essa cor?",
        "Só temos o de 256GB. Posso te mostrar outros modelos, pode ser?",
        "Só temos o de 256GB. Posso te mostrar outros modelos. Pode ser?",
        "Só temos o de 256GB. Posso confirmar com a equipe, pode ser?",
        "Só temos o de 256GB. Posso confirmar com a equipe, tudo bem?",
        "Só temos o de 256GB. Vou verificar se chega o de 512GB, pode ser?",
        "Não temos o de 256GB. Vou ver se chega só o de 512GB. Pode ser?",
        "O de 512GB chega na semana que vem. Serve?",
        "Só temos o de 256GB. A equipe te chama já já, pode ser?",
        "Só temos o de 256GB. Esse valor serve?",
        "Tenho o de 256GB. A tela dele está em boa condição, serve?",
    ],
)
def test_proposta_da_ia_nao_prova(resposta: str) -> None:
    """Revisao do PR #514 (rodada 1): "pode ser?" no fim de qualquer proposta gravava o valor da
    resposta, ate o de 512GB que a loja nao tinha."""
    assert valores_aceitos("blz", resposta, M16) == ValoresAceitos()


@pytest.mark.parametrize(
    ("fala", "resposta"),
    [
        ("serve", "Te indico o iPhone 16e seminovo. Essa condição serve?"),
        ("esse mesmo", "O 16e branco sai por R$ 3.609,05 no Pix. Vai pagar no Pix?"),
        ("quero", "Quer que eu separe esse pra você buscar hoje?"),
        ("quero", "Quer levar esse em 12 vezes?"),
        ("sim", "Te indico o iPhone 16e. O que acha?"),
        ("sim", None),
    ],
)
def test_sim_que_ainda_escolhe_o_unico_oferecido(fala: str, resposta: str | None) -> None:
    """Revisao do PR #514 (rodada 1): a pergunta que oferece o aparelho nao e outro assunto."""
    assert not sim_a_outro_assunto(fala, resposta)


@pytest.mark.parametrize(
    "resposta",
    [
        "Tem aparelho para dar na troca?",
        "Quando você pensa em comprar?",
        "Vai pagar no Pix?",
        "Qual a condição da tela do seu aparelho?",
    ],
)
def test_sim_a_outro_assunto(resposta: str) -> None:
    assert sim_a_outro_assunto("sim", f"O iPhone 16e sai por R$ 3.609,05. {resposta}")
