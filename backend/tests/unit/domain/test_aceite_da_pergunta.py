"""O valor unico que a IA perguntou e o cliente aceitou (spec 076, EQ-602).

Caso real de 2026-12-22 (simulador): "so temos 256GB... essa capacidade serve?" seguido de "serve"
nao gravava os 256GB, porque o codigo so gravava o que o cliente escrevia com todas as letras.
"""

from __future__ import annotations

import time

import pytest

from app.domain.aceite_da_pergunta import (
    CapacidadePerguntada,
    ValoresAceitos,
    aceitou_a_capacidade,
    negou_outra_capacidade,
    recusou_a_capacidade,
    sim_a_outro_assunto,
    valores_aceitos,
)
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


@pytest.mark.parametrize(
    ("resposta", "esperado"),
    [
        ("Só temos o de 256GB, por R$ 5.430,00. Serve?", ValoresAceitos(capacidade_gb=256)),
        ("O de 256GB preto sai por R$ 5.430,00. Pode ser?", ValoresAceitos(256, None, "preto")),
        ("O de 256GB preto sai por R$ 5.430. Pode ser?", ValoresAceitos(256, None, "preto")),
        (
            "Tenho sim, no momento só o iPhone 16 de 128GB preto seminovo, com bateria em 89%. "
            "Serve pra você?",
            ValoresAceitos(128, Condicao.SEMINOVO, "preto"),
        ),
        (
            "Boa, Ana! Hoje só temos o de 256GB lacrado. Pode ser?",
            ValoresAceitos(256, Condicao.NOVO),
        ),
    ],
)
def test_oferta_que_termina_no_preco_prova(resposta: str, esperado: ValoresAceitos) -> None:
    """Revisao do PR #514 (rodada 2): tirar o preco levava junto o ponto final da frase."""
    assert valores_aceitos("serve", resposta, M16) == esperado


@pytest.mark.parametrize(
    "resposta",
    [
        "Já verifico o de 512GB pra você, tudo bem?",
        "Já verifico só o de 512GB pra você, tudo bem?",
        "Preciso checar o de 512GB com a loja, tudo bem?",
        "Confirmo com a equipe o de 512GB e já te falo, pode ser?",
        "Estou verificando o de 512GB. Tudo bem?",
        "Estou verificando se tem o de 512GB. Tudo bem?",
        "Temos que confirmar o de 512GB. Pode ser?",
        "Acho que temos o de 512GB na outra loja, pode ser?",
        "O de 512GB fica disponível semana que vem. Pode ser?",
        "Já verifico o de 512GB. Essa capacidade serve?",
        "Só temos o de 256GB preto. Quer uma capinha transparente?",
        "Só temos o de 256GB preto. Quer uma?",
        "Só temos o de 256GB. Tudo bem pra você se eu confirmar com a equipe?",
        "Só temos o de 256GB. Serve pra gente continuar?",
        "Só temos o de 256GB. Vamos?",
    ],
)
def test_so_o_que_a_ia_oferece_prova(resposta: str) -> None:
    """Revisao do PR #514 (rodada 2): o que vem antes de "pode ser?" tambem tem de ser oferta."""
    assert valores_aceitos("sim", resposta, M16) == ValoresAceitos()


def test_nome_de_quem_ganha_o_presente_nao_vira_cor() -> None:
    aceitos = valores_aceitos("serve", "Só temos o de 256GB. Serve para a Rosa?", M16)
    assert aceitos == ValoresAceitos(capacidade_gb=256)


@pytest.mark.parametrize(
    "resposta",
    [
        "O iPhone 16e 128GB seminovo sai por R$ 3.609,05. Tem aparelho para dar na troca?",
        "O 16e seminovo sai por R$ 3.609,05, tem aparelho para dar na troca?",
        "Você quer dar esse seu aparelho na troca?",
        "Dá pra levar esse por R$ 3.609,05 no Pix. Tem aparelho para dar na troca?",
        "Quer dar ele na troca?",
        "Você quer usar ele como parte do pagamento?",
        "Você vai adorar esse aparelho. Tem algum aparelho para dar na troca?",
        "Quer saber quanto esse fica no cartão?",
    ],
)
@pytest.mark.parametrize("fala", ["sim", "esse mesmo"])
def test_pergunta_da_troca_nunca_escolhe(fala: str, resposta: str) -> None:
    """Revisao do PR #514 (rodada 2)."""
    # fora da troca, "esse mesmo" aponta o aparelho e escolhe
    assert sim_a_outro_assunto(fala, resposta) or (fala != "sim" and "troca" not in resposta)


PROPOSTAS_E_OUTRAS_PERGUNTAS = [
    "Te aviso quando chegar o de 512GB, pode ser?",
    "Vou reservar o de 512GB, tudo bem?",
    "Separo o de 512GB e te confirmo, combinado?",
    "Amanhã chega o de 512GB. Serve?",
    "Temos o de 512GB chegando sexta. Pode ser?",
    "Talvez tenha o de 512GB. Serve?",
    "Pode ser que tenha o de 512GB. Tudo bem?",
    "O de 512GB depende do fornecedor. Pode ser?",
    "Você comentou do de 512GB. Tudo bem?",
    "Você tem um de 512GB. Tudo bem?",
    "Só temos o de 256GB preto. Quer um carregador?",
    "Só temos o de 256GB preto. Quer uma película também?",
    "Só temos o de 256GB preto. Quer ver?",
    "Só temos o de 256GB preto. Quer simular?",
    "Só temos o de 256GB preto. Quer falar com um vendedor?",
    "Só temos o de 256GB preto. Quer que eu mande a foto dele?",
    "Só temos o de 256GB preto. Te mando as condições, beleza?",
    "Só temos o de 256GB preto. Enquanto isso te passo o endereço, ok?",
    "Só temos o de 256GB preto. O pagamento é na loja. Tudo bem?",
    "Só temos o de 256GB preto. A loja abre às 9h. Tudo bem?",
    "Só temos o de 256GB preto, mas posso ver outro. Tudo bem?",
    "Só temos o de 256GB preto. Quer dar uma olhada?",
    "Só temos o de 256GB preto. Prefere outra cor?",
    "Só temos o de 256GB preto. Você quer mais espaço?",
    "Só temos o de 256GB preto. Você quer esperar?",
    "Se eu conseguir o de 512GB, serve?",
    "Se chegar o de 512GB, tudo bem?",
    "Na outra loja tem o de 512GB, serve?",
    "Não sei se temos o de 512GB. Serve?",
]


@pytest.mark.parametrize("resposta", PROPOSTAS_E_OUTRAS_PERGUNTAS)
def test_varredura_do_que_nao_e_oferta(resposta: str) -> None:
    assert valores_aceitos("sim", resposta, M16) == ValoresAceitos()


@pytest.mark.parametrize(
    ("resposta", "esperado"),
    [
        (
            "Ana, no momento só tenho o iPhone 16 lacrado de 256GB na cor Mist Blue, que é azul. "
            "Serve pra você?",
            256,
        ),
        ("Tenho o seminovo de 128GB por R$ 3.324,05 ou até 12x de R$ 330,00. Pode ser?", 128),
        ("Hoje temos ele em 256GB. Tudo bem pra você?", 256),
        ("Só tenho o de 256GB. Essa opção funciona pra você?", 256),
        ("Só tenho o de 256GB. Essa capacidade está boa pra você?", 256),
        ("Só tenho o de 256GB. Essa capacidade serve para trabalhar?", 256),
        ("O de 256GB sai por R$ 5.984,05 à vista, com 1 ano de garantia. Pode ser?", 256),
    ],
)
def test_varredura_do_que_e_oferta(resposta: str, esperado: int) -> None:
    assert valores_aceitos("sim", resposta, M16).capacidade_gb == esperado


# --- a capacidade que o codigo mandou perguntar (spec 078, EQ-617) ------------------------------

P256 = CapacidadePerguntada(M16, 256)
SERVE = "Só temos o de 256GB. Essa capacidade serve?"


@pytest.mark.parametrize(
    ("fala", "resposta"),
    [
        # as frases da regra 1 do PRD
        ("serve", "Infelizmente só temos o de 256GB. Essa capacidade serve?"),
        ("blz", "Por enquanto só temos 256GB. Serve pra você?"),
        ("atende sim", "Encontrei o iPhone 16 de 256GB aqui. Te atende?"),
        # outras formas de escrever a mesma pergunta e o mesmo "sim"
        ("Serve!", "INFELIZMENTE SO TEMOS O DE 256 GB. ESSA CAPACIDADE SERVE?"),
        ("ss", "No momento tô só com o de 256 gigas, Ana. Te agrada?"),
        ("👍", "Só temos o de 256GB, serve?"),
        ("sim", "Só temos o de 256GB, serve né?"),
        ("pode ser", "Desse modelo só temos o de *256GB*. Essa capacidade funciona pra você?"),
        ("serve", "Só temos o de 256GB. Essa capacidade te atende bem?"),
        ("serve", "Só temos o de 256GB. Esse tamanho também serve?"),
        ("serve", "Só temos o de 256GB. Serve pro que você precisa?"),
        ("serve", "Só temos o de 256GB. Essa capacidade atende o que você precisa?"),
        ("serve", "Só temos o de 256GB, por R$ 5.430,00. Serve?"),
        ("sim", "Não temos de 512GB, só de 256GB. Serve?"),
        ("sim", "No seu orçamento cabe o de 256GB; o de 512GB passa do valor. Serve o de 256GB?"),
        ("sim", "Sem ser rosa, tenho o de 256GB; o de 512GB só tem em rosa. Serve o de 256GB?"),
        ("serve", "Desse modelo só temos o de 256GB. Ana, serve?"),
        ("serve", "Só temos o de 256GB 😊 Essa capacidade serve? 📱"),
        # "essa capacidade", sem o numero logo antes: so pode ser a que o codigo mandou perguntar
        ("serve", "Sai por R$ 5.430,00 no Pix. Ele é novo. Essa capacidade serve pra você?"),
        ("serve", "Temos o de 256GB. Ele é lacrado. Essa capacidade serve?"),
        ("serve", "Temos esse modelo aqui. Essa capacidade serve?"),
        ("sim", "Cabe o de 256GB; o de 512GB passa do valor. A de 256GB serve pra você?"),
    ],
)
def test_aceitou_a_capacidade(fala: str, resposta: str) -> None:
    assert aceitou_a_capacidade(fala, resposta, P256)


@pytest.mark.parametrize(
    ("fala", "resposta"),
    [
        # nao e um "sim"
        ("serve?", SERVE),
        ("não serve", SERVE),
        ("não", SERVE),
        ("quanto custa?", SERVE),
        ("serve, mas queria o de 512", SERVE),
        ("sim", None),
        ("sim", ""),
        ("sim", "Só temos o de 256GB."),
        # outro assunto ou duas opcoes (regra 1 do PRD)
        ("sim", "O de 256GB sai por R$ 5.430,00. Tem aparelho para dar na troca?"),
        ("sim", "Só temos o de 256GB. Serve, ou quer ver outro modelo?"),
        ("sim", "O de 512GB só existe no Pro. Serve?"),
        ("sim", "Só temos o de 256GB. O de 512GB só existe no Pro. Serve?"),
        ("sim", "Só temos o de 256GB. Essa capacidade serve? Para quando é?"),
        ("sim", "Só temos o de 256GB. Essa capacidade serve e quer ver a foto?"),
        # as propostas que nao podem gravar (test_conversa_aceite)
        ("sim", "Tenho o de 256GB. Você tem cor preferida?"),
        ("sim", "Só temos o de 256GB. Posso te mostrar outros modelos, pode ser?"),
        ("sim", "Só temos o de 256GB. Posso confirmar com a equipe, pode ser?"),
        ("sim", "Já verifico o de 256GB pra você, tudo bem?"),
        # formas vagas continuam na regra antiga
        ("sim", "Só temos o de 256GB. Pode ser?"),
        ("sim", "Só temos o de 256GB. Quer esse?"),
        # "serve" de outra coisa
        ("sim", "Só temos o de 256GB. Sábado te atende?"),
        ("sim", "Só temos o de 256GB. Esse horário funciona?"),
        ("sim", "Só temos o de 256GB. O preto serve?"),
        ("sim", "Só temos o de 256GB. Essa cor serve?"),
        ("sim", "Só temos o de 256GB. O seminovo te atende?"),
        ("sim", "Só temos o de 256GB. O seu aparelho serve?"),
        # sem o numero logo antes, so "essa capacidade" conta; e nada de outra capacidade no texto
        ("sim", "Sai por R$ 5.430,00 no Pix. Ele é novo. Serve?"),
        ("sim", "O de 512GB só existe no Pro. Ele é lindo. Essa capacidade serve?"),
        ("sim", "Cabe o de 256GB; o de 512GB passa do valor. Essa capacidade serve?"),
        ("sim", "Não temos o de 256GB. Essa capacidade serve?"),
        ("sim", "Só temos o de 128GB. Essa capacidade serve?"),
        # a pergunta cita outra capacidade
        ("sim", "Só temos o de 256GB. Serve o de 512GB?"),
        ("sim", "O de 512GB só existe no Pro, serve?"),
        # outro modelo
        ("sim", "Só temos o iPhone 16 Pro de 256GB. Serve?"),
        ("sim", "Só temos o Galaxy S24 de 256GB. Serve?"),
        ("sim", "Só temos o de 256GB. Aceita outra capacidade?"),
    ],
)
def test_nao_aceitou_a_capacidade(fala: str, resposta: str | None) -> None:
    assert not aceitou_a_capacidade(fala, resposta, P256)


@pytest.mark.parametrize(
    "resposta",
    [
        "Você aceita outra capacidade?",
        "Não temos o de 512GB. Você aceita outra capacidade?",
        "Aceitaria outra memória?",
        "Infelizmente não achei com 512GB. Você aceita o de 256GB?",
    ],
)
def test_sim_a_outra_capacidade_grava_quando_ele_tinha_recusado(resposta: str) -> None:
    recusada = CapacidadePerguntada(M16, 256, pedida_gb=512, recusada=True)
    assert aceitou_a_capacidade("sim", resposta, recusada)


@pytest.mark.parametrize(
    "resposta",
    [
        "Você aceita outra capacidade, ou prefere outro modelo?",
        "Posso te mostrar outra capacidade, pode ser?",
        "Quer que eu veja outra capacidade?",
        "Você aceita cartão?",
    ],
)
def test_recusada_nao_aceita_outra_proposta(resposta: str) -> None:
    recusada = CapacidadePerguntada(M16, 256, pedida_gb=512, recusada=True)
    assert not aceitou_a_capacidade("sim", resposta, recusada)


@pytest.mark.parametrize(
    ("fala", "esperado"),
    [
        ("não, queria o de 512", 512),
        ("nao, queria o de 512", 512),
        ("NÃO, QUERIA O DE 512GB", 512),
        ("queria 512", 512),
        ("512", 512),
        ("o de 512 não tem?", 512),
        ("tem de 512?", 512),
        ("quero o de 1 tera", 1024),
        ("256 não, quero 512", 512),
        ("256 é pouco, queria 512gb", 512),
        ("não quero o de 256 e sim o de 512", 512),
        ("em vez de 256 queria 512", 512),
        ("queria o iphone 16 de 512", 512),
        ("queria 512, o meu é de 128", 512),
        ("tem de 512 não", 512),
        ("não quero o de 256, tem o de 512?", 512),
        ("n serve", None),
        ("n quero", None),
        ("acho pouco", None),
        ("nao msm", None),
        ("não, 256 é pouco pra mim", None),
        ("não", None),
        ("Nao 😕", None),
        ("n", None),
        ("nn", None),
        ("👎", None),
        ("não serve", None),
        ("nao serve pra mim", None),
        ("serve não", None),
        ("não quero esse", None),
        ("nao quero", None),
        ("não, obrigado", None),
        ("poxa, essa capacidade não serve", None),
        ("256 não serve", None),
        ("é pouco", None),
        ("queria maior", None),
        ("queria mais que 256", None),
    ],
)
def test_recusou_a_capacidade(fala: str, esperado: int | None) -> None:
    assert recusou_a_capacidade(fala, SERVE, P256) == esperado


@pytest.mark.parametrize(
    "fala",
    [
        "não sei",
        "não tenho aparelho",
        "nao tenho",
        "não entendi",
        "não precisa",
        "não quero dar na troca",
        "serve",
        "sim",
        "pode ser o de 256 então",
        "o de 256 mesmo, o de 512 é muito caro",
        "o de 512 tá caro",
        "não quero o de 512",
        "quanto custa?",
        "quanto é o de 256?",
        "tenho um de 128 pra troca",
        "o meu é de 128",
        "meu iphone 11 é 128gb",
        "queria o 17 pro de 512",
        "tem samsung de 512?",
        "consigo pagar 512 reais",
        "posso pagar até 512?",
        "quero parcelar em 12x de 512",
        "vai ser o de 256 mesmo, 512 não compensa",
        "o de 512 é muito caro pra mim",
    ],
)
def test_nao_recusou_a_capacidade(fala: str) -> None:
    assert recusou_a_capacidade(fala, SERVE, P256) is False


@pytest.mark.parametrize(
    "resposta",
    [
        None,
        "",
        "Tem aparelho para dar na troca?",
        "Qual a capacidade do seu aparelho?",
        "Anotei. E qual a memória dele?",
        "Só temos o de 256GB. Serve, ou quer ver outro modelo?",
        "Só temos o de 256GB. Posso confirmar com a equipe, pode ser?",
        "O de 512GB só existe no Pro. Serve?",
    ],
)
def test_negacao_sem_a_pergunta_da_capacidade_nao_recusa(resposta: str | None) -> None:
    assert recusou_a_capacidade("não", resposta, P256) is False


@pytest.mark.parametrize(
    "resposta",
    ["Tem aparelho para dar na troca?", "Qual a capacidade do seu aparelho?", "E a memória dele?"],
)
def test_capacidade_citada_em_resposta_sobre_o_aparelho_dele_nao_recusa(resposta: str) -> None:
    assert recusou_a_capacidade("128", resposta, P256) is False


@pytest.mark.parametrize(
    "resposta",
    [
        "O de 256GB sai por R$ 5.430,00 no pix.",
        "Sai por R$ 5.430,00. Essa capacidade serve?",
        "Só temos o de 256GB. Serve, ou quer ver outro modelo?",
    ],
)
def test_outra_capacidade_citada_vale_enquanto_a_pergunta_esta_no_ar(resposta: str) -> None:
    assert recusou_a_capacidade("não, queria o de 512", resposta, P256) == 512


@pytest.mark.parametrize(
    "resposta",
    [
        "Só temos o de 256GB. Pode ser?",
        "Sai por R$ 5.430,00. Essa capacidade serve?",
        "Essa capacidade te atende?",
    ],
)
def test_negacao_curta_vale_para_outras_formas_da_pergunta(resposta: str) -> None:
    assert recusou_a_capacidade("não", resposta, P256) is None


def test_negacao_a_aceita_outra_capacidade() -> None:
    recusada = CapacidadePerguntada(M16, 256, pedida_gb=512, recusada=True)
    assert recusou_a_capacidade("não", "Você aceita outra capacidade?", recusada) is None


_QUERIA_512 = CapacidadePerguntada(M16, 256, pedida_gb=512)


@pytest.mark.parametrize(
    "fala",
    [
        "não\nqueria o de 512",
        "não serve\npreciso de 512",
        "não\nquero 512",
        "não\no de 512",
        "não queria o de 512",
        "não o de 512",
        "não eu queria o de 512",
    ],
)
def test_recusa_em_duas_mensagens_ou_sem_virgula(fala: str) -> None:
    """Revisao do PR #516: o turno junta as mensagens com quebra de linha, e "nao" + "queria o de
    512" virava "nao queria o de 512"."""
    assert recusou_a_capacidade(fala, SERVE, _QUERIA_512) == 512


@pytest.mark.parametrize(
    "fala",
    [
        "não quero o de 512",
        "não preciso de 512",
        "eu não queria o de 512",
        "o de 256\nnão o de 512",
        "não queria o de 512 pq é caro",
        "não o de 512 é grande demais",
    ],
)
def test_rejeitar_a_pedida_continua_nao_sendo_recusa(fala: str) -> None:
    assert recusou_a_capacidade(fala, SERVE, _QUERIA_512) is False


@pytest.mark.parametrize(
    "pergunta", ["Você aceita outra capacidade, Ana?", "Ana, você aceita outra capacidade?"]
)
def test_aceita_outra_capacidade_com_o_nome(pergunta: str) -> None:
    recusada = CapacidadePerguntada(M16, 256, pedida_gb=512, recusada=True)
    assert recusou_a_capacidade("não", pergunta, recusada) is None
    assert aceitou_a_capacidade("sim", pergunta, recusada)


def test_nao_queria_a_pedida_mas_outra_vale_a_outra() -> None:
    assert recusou_a_capacidade("não queria o de 512, prefiro 1tb", SERVE, _QUERIA_512) == 1024


@pytest.mark.parametrize(
    "fala",
    [
        "não queria o de 512, por favor",
        "oi\nnão queria o de 512",
        "não queria o de 512 pra presente",
        "não aceito menos de 512",
        "não quero menor que 512",
    ],
)
def test_pede_a_de_512_com_um_nao_na_frase(fala: str) -> None:
    assert recusou_a_capacidade(fala, SERVE, _QUERIA_512) == 512


_OUTRA_PERGUNTADA = CapacidadePerguntada(
    M16, 256, pedida_gb=512, recusada=True, outra_perguntada=True
)
_ACEITA_OUTRA = "Não tenho com 512GB. Você aceita outra capacidade?"
_FORMAS_DA_PERGUNTA = [
    _ACEITA_OUTRA,
    "Você aceita outra capacidade do iPhone 16?",
    "Você aceita o iPhone 16 de 256GB?",
    "Topa ver com menos espaço?",
    "Não tenho com 512GB, você aceita outra capacidade?",
    "Ana, aceitaria uma capacidade menor?",
    "Só tenho 256GB. Aceita essa capacidade?",
    "Você aceita outra capacidade no iPhone 16?",
    "Você aceita uma capacidade diferente?",
    "Você aceita outra capacidade para o iPhone 16?",
    "Você aceita outra capacidade para o presente?",
    "Não tenho com 512GB, só com 256GB. Aceita essa capacidade?",
]


@pytest.mark.parametrize(
    "fala",
    [
        "não",
        "não, quero o de 512 mesmo",
        "não, só o de 512",
        "só 512",
        "não\nqueria o de 512",
        "não aceito",
        "não quero outra",
        "não aceito outra capacidade",
        "não aceito a de 256",
        "não aceito menos de 512",
        "tem que ser 512",
        "de jeito nenhum",
        "prefiro não",
        "não precisa, obrigado",
        "não, obrigado",
        "não, tudo bem",
        "não tem como",
        "não pode ser outra",
        "não tenho interesse",
        "nem pensar",
        "acho que não",
        "aceito não",
        "se não tem o de 512 não quero",
        "deixa pra lá",
        "claro que não",
        "é pouco",
        "não, é pouco",
        "não gostei",
        "não me serve",
        "não quero esse",
        "beleza, não quero",
        "ok, não quero então",
        "não, quero o 16 de 512",
    ],
)
@pytest.mark.parametrize("resposta", _FORMAS_DA_PERGUNTA)
def test_negou_outra_capacidade(fala: str, resposta: str) -> None:
    """Revisao do PR #516: vale para qualquer frase da IA e toda recusa clara do cliente."""
    assert negou_outra_capacidade(fala, resposta, _OUTRA_PERGUNTADA)
    assert not aceitou_a_capacidade(fala, resposta, _OUTRA_PERGUNTADA)


@pytest.mark.parametrize(
    "fala",
    [
        "sim",
        "aceito",
        "aceito sim",
        "topo",
        "pode ser",
        "aceito outra sim",
        "sim, não preciso de tanto",
        "se não tiver o de 512 pode ser",
        "se não tem o de 512, sim",
        "claro, por que não",
        "por que não",
        "nenhum problema",
        "não vejo problema",
        "não tem problema, pode ser outra",
        "já que não tem, vai esse",
        "sem problemas",
        "não me importo, pode ser",
        "sim\nnão preciso de 512",
        "beleza, vai essa mesmo",
        "claro que sim",
        "essa serve sim",
        "tudo bem",
        "qualquer uma",
        "sim, obrigado",
        "aceito, obrigada",
        "pode ser sim, obrigado",
        "pode sim, obrigado",
        "com certeza, obrigado",
        "isso, obrigado",
        "serve, obrigado",
        "fico com essa, obrigado",
        "aceito essa, obrigada",
        "sim, muito obrigado",
        "aceito então",
        "por que não?",
    ],
)
@pytest.mark.parametrize("resposta", _FORMAS_DA_PERGUNTA)
def test_aceitou_outra_capacidade(fala: str, resposta: str) -> None:
    """3a rodada: quem aceita com um "nao" na frase era lido como recusa."""
    assert aceitou_a_capacidade(fala, resposta, _OUTRA_PERGUNTADA)
    assert not negou_outra_capacidade(fala, resposta, _OUTRA_PERGUNTADA)


@pytest.mark.parametrize(
    "fala",
    [
        "não, pode ser",
        "não precisa ser 512",
        "não preciso de tanto",
        "não quero gastar muito",
        "não, queria 1tb",
        "não sei ainda",
        "não entendi",
        "não tenho aparelho pra troca",
        "quanto custa?",
        "não tem o de 512?",
        "vou pensar",
        "sim, mas queria o de 512",
        "quero o 15 então",
        # 4a rodada: a frase tem algo alem do aceite
        "sim, maior",
        "aceito, desde que seja maior",
        "sim, a maior que tiver",
        "sim, outro modelo",
        "sim, me mostra outros modelos",
        "sim, de outra marca",
        "beleza, vou pensar",
        "ok, vou ver em outra loja",
        "tudo bem, fica pra próxima",
        "não tem problema, eu espero chegar",
        "aceito, mas não quero pagar muito",
        "sim, se for mais barato",
        "beleza, valeu",
        "ok, obrigado",
        "não, sim",
        "sim, uma de 1tb",
        "não quero o de 512",
        "não quero outro modelo",
        "se não tem o de 512",
        # 5a rodada: a recusa tambem so vale com a mensagem inteira
        "não queria o de 512, pode ser",
        "não queria 512 mesmo, aceito",
        "não queria o de 512, vou pensar",
        "não queria o de 512, me mostra o que tem",
        "ok, menos de 512",
        "tá bom, menos de 512",
        "menos de 512, tudo bem",
        "não, tá bom essa mesmo",
        "quero maior",
        "quero mais memória",
        "tudo bem, obrigado",
        "se não tem, tudo bem, obrigado",
    ],
)
def test_na_duvida_nem_aceita_nem_nega_outra_capacidade(fala: str) -> None:
    assert not negou_outra_capacidade(fala, _ACEITA_OUTRA, _OUTRA_PERGUNTADA)
    assert not aceitou_a_capacidade(fala, _ACEITA_OUTRA, _OUTRA_PERGUNTADA)


@pytest.mark.parametrize(
    "resposta",
    [
        "Quer ver outro modelo?",
        "Quer conferir o iPhone 17 Pro de 512GB?",
        "Tem aparelho para dar na troca?",
        "Aceita outra capacidade ou prefere outro aparelho?",
        "Você aceita a de 128GB?",
        "Entendi.",
        "Não tenho com 512GB. Quer que eu veja outra cor?",
        "Você toparia uma capacidade maior?",
        "Quer saber o preço do de 256GB?",
        "Posso te mandar uma foto?",
        "Você aceita outra capacidade do iPhone 15?",
        "Você aceita outra capacidade do iPhone 16 Pro?",
        "Você aceita o iPhone 16 Pro Max de 256GB?",
        "Você aceita o 16 Pro de 256GB?",
        "Você aceita outra capacidade para o iPhone 16 Pro?",
        "Você aceita outra capacidade para o 16 Pro?",
        "O de 512GB só tem em rosa. Você aceita essa capacidade?",
        "O de 512GB passa do valor. Aceita essa capacidade?",
        "O iPhone 16 Pro tem de 256GB. Aceita essa capacidade?",
    ],
)
def test_sim_a_outra_pergunta_nao_aceita_a_unica(resposta: str) -> None:
    assert not aceitou_a_capacidade("sim", resposta, _OUTRA_PERGUNTADA)


def test_nao_a_outra_pergunta_nao_nega_outra_capacidade() -> None:
    assert not negou_outra_capacidade("não", "Tem aparelho para dar na troca?", _OUTRA_PERGUNTADA)
    sem_marca = CapacidadePerguntada(M16, 256, pedida_gb=512, recusada=True)
    assert not negou_outra_capacidade("não", _ACEITA_OUTRA, sem_marca)


@pytest.mark.parametrize("modelo", ["iPhone 17 Pro", "iPhone 17 Pro Max", "iPhone 17"])
@pytest.mark.parametrize("outro", ["iPhone 17 Pro", "iPhone 17 Pro Max", "iPhone 17"])
@pytest.mark.parametrize(
    "pergunta", ["Você aceita outra capacidade do {}?", "Você aceita o {} de 256GB?"]
)
@pytest.mark.parametrize("marca", [True, False])
def test_o_pro_faz_parte_do_modelo(modelo: str, outro: str, pergunta: str, marca: bool) -> None:
    """Revisao do PR #516, 5a rodada: "pro" era lido como "para o", e o 17 Pro virava o 17."""
    p = CapacidadePerguntada(modelo, 256, pedida_gb=512, recusada=True, outra_perguntada=marca)
    assert aceitou_a_capacidade("sim", pergunta.format(outro), p) is (modelo == outro)


@pytest.mark.parametrize(
    "pedaco",
    ["não quero não ", "sim, ", "não ", "não serve não ", "de 512 ", "256 ", "se não tem "],
)
def test_mensagem_repetida_nao_trava(pedaco: str) -> None:
    """5a rodada: "não quero não" repetido levava segundos e parava o worker."""
    inicio = time.perf_counter()
    for p in (_OUTRA_PERGUNTADA, _QUERIA_512):
        for pergunta in (_ACEITA_OUTRA, SERVE):
            recusou_a_capacidade(pedaco * 100 + "moço", pergunta, p)
            negou_outra_capacidade(pedaco * 100 + "moço", pergunta, p)
            aceitou_a_capacidade(pedaco * 100 + "moço", pergunta, p)
    assert time.perf_counter() - inicio < 2


@pytest.mark.parametrize(
    "fala",
    [
        "não, queria maior",
        "não, quero mais memória",
        "não, quero mais espaço",
        "não, queria um maior",
        "não quero mais",
        "não, preciso de mais espaço",
    ],
)
def test_nao_queria_maior_e_recusa(fala: str) -> None:
    """Revisao do PR #516, 6a rodada: a leitura sem travamento perdeu esta familia."""
    assert recusou_a_capacidade(fala, SERVE, _QUERIA_512) is None


@pytest.mark.parametrize("fala", ["quero maior", "quero mais memória", "vou pensar", "sim, maior"])
def test_so_a_lista_recusa_outra_capacidade(fala: str) -> None:
    """6a rodada: fora das listas, a recusa a "serve?" encerrava o assunto por outro caminho."""
    assert recusou_a_capacidade(fala, _ACEITA_OUTRA, _OUTRA_PERGUNTADA) is False


def test_nao_a_outra_capacidade_continua_recusa() -> None:
    assert recusou_a_capacidade("não", _ACEITA_OUTRA, _OUTRA_PERGUNTADA) is None
