"""Verificador do conjunto de passos permitidos (spec 067, EQ-522).

O objetivo traz o passo preferido e ate 2 alternativas (EQ-521). A IA pode perguntar qualquer um
deles; pergunta sobre OUTRO assunto livre reconhecido (a troca antes do preco, por exemplo) pede
uma reescrita. Assunto que o classificador nao reconhece passa, como antes.

Falsos positivos conhecidos do classificador (`assunto_da_pergunta`): "quando" casa DATA e "novo"
casa CONDICAO. Por isso so a ULTIMA pergunta real conta e a checagem so age quando o preferido e
um passo livre (nos fixos, como `DATA_RETORNO`, a pergunta pode trazer "quando"/"dia"/"cor").
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, objetivo
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha
from app.domain.proximo_passo import (
    Alternativa,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
)
from app.domain.valores import ModeloAparelho


def _objetivo(
    passo: Passo,
    *alternativas: Passo,
    motivo: MotivoSemPergunta | None = None,
    opcional: bool = False,
) -> Objetivo:
    return Objetivo(
        passo=passo,
        modo=ModoResposta.NORMAL,
        pergunta_modelo=None if passo is Passo.NENHUM else f"pergunta de {passo.value}?",
        detalhe={},
        motivo=motivo,
        pergunta_opcional=opcional,
        alternativas=tuple(Alternativa(p, f"pergunta de {p.value}?") for p in alternativas),
    )


CAPACIDADE_COM_DATA = _objetivo(Passo.CAPACIDADE, Passo.DATA)
PERGUNTA_DA_CAPACIDADE = "Qual capacidade você prefere?"
PERGUNTA_DA_DATA = "Para quando você pensa em comprar?"
PERGUNTA_DA_TROCA = "Você tem um aparelho para dar na troca?"


def _ctx(*textos: str, alvo: Objetivo | None = None, **extra: Any) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=textos or ("quero o iphone 16",),
        hoje=date(2026, 12, 19),
        agora=datetime(2026, 12, 19, 15, 0, tzinfo=UTC),
        objetivo=alvo,
        **extra,
    )


# --- o preco dito entra na situacao -------------------------------------------------------------


def test_sem_preco_mostrado_o_preco_nao_foi_dito() -> None:
    estado = EstadoAtendimento(ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")))
    assert objetivo.montar_situacao(_ctx(), estado, ()).preco_dito is False


def test_com_preco_mostrado_o_preco_foi_dito() -> None:
    estado = EstadoAtendimento(
        ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")),
        preco_mostrado={"sku": "x", "preco_pix": "4800.00"},
    )
    assert objetivo.montar_situacao(_ctx(), estado, ()).preco_dito is True


# --- o assunto dentro do conjunto passa ----------------------------------------------------------


@pytest.mark.parametrize("pergunta", [PERGUNTA_DA_CAPACIDADE, PERGUNTA_DA_DATA])
def test_pergunta_do_preferido_ou_da_alternativa_passa(pergunta: str) -> None:
    texto = f"Esse modelo é ótimo. {pergunta}"
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, texto) is None


def test_pergunta_que_o_classificador_nao_reconhece_passa() -> None:
    texto = "Entendi. O que mais te interessa nesse aparelho?"
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, texto) is None


def test_resposta_sem_pergunta_sobre_o_assunto_fora_do_conjunto_nao_conta() -> None:
    """Mencionar a troca numa afirmacao nao e perguntar sobre ela."""
    texto = f"Aceitamos troca, sim. {PERGUNTA_DA_CAPACIDADE}"
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, texto) is None


def test_cumprimento_nao_e_pergunta_real() -> None:
    texto = f"Tudo bem? Então, {PERGUNTA_DA_CAPACIDADE}"
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, texto) is None


# --- o assunto fora do conjunto pede reescrita ---------------------------------------------------


def test_troca_antes_do_preco_e_fora_do_conjunto() -> None:
    falta = objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, PERGUNTA_DA_TROCA)
    assert falta == objetivo.FORA_DO_CONJUNTO == "fora_do_conjunto"


def test_sem_alternativas_o_conjunto_e_so_o_preferido() -> None:
    sozinho = _objetivo(Passo.CAPACIDADE)
    assert objetivo.falta_do_objetivo(sozinho, PERGUNTA_DA_DATA) == objetivo.FORA_DO_CONJUNTO
    assert objetivo.falta_do_objetivo(sozinho, PERGUNTA_DA_CAPACIDADE) is None


def test_pergunta_opcional_tambem_confere_quando_a_ia_pergunta() -> None:
    opcional = _objetivo(Passo.CAPACIDADE, Passo.DATA, opcional=True)
    assert objetivo.falta_do_objetivo(opcional, PERGUNTA_DA_TROCA) == objetivo.FORA_DO_CONJUNTO
    assert objetivo.falta_do_objetivo(opcional, "O 16 tem câmera melhor, sim.") is None


def test_sem_pergunta_e_duas_perguntas_vencem_o_fora_do_conjunto() -> None:
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, "Temos o 16.") == objetivo.SEM_PERGUNTA
    duas = "Qual capacidade prefere? Você tem troca?"
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, duas) == objetivo.DUAS_PERGUNTAS


# --- onde a checagem nao age ---------------------------------------------------------------------


def test_data_retorno_nao_e_confundida_com_a_data_da_compra() -> None:
    """ "Quando" casa DATA no classificador; o passo fixo nao e livre: nao reescreve."""
    retorno = _objetivo(Passo.DATA_RETORNO)
    texto = "Combinado! Quando posso voltar a falar com você?"
    assert objetivo.falta_do_objetivo(retorno, texto) is None


@pytest.mark.parametrize(
    ("passo", "pergunta"),
    [
        (Passo.ESCOLHER_OPCAO, "Qual prefere, o preto de 256 GB ou o azul?"),
        (Passo.USADO_CAPACIDADE, "Qual a capacidade do seu aparelho usado?"),
        (Passo.PAGAMENTO_PARCELAS, "Em quantas parcelas no cartão?"),
        (Passo.ENTREGA, "Prefere retirar na loja ou receber em casa no dia 20?"),
        (Passo.FICHA_CORRETA, "Está tudo certo com a cor e a capacidade?"),
        (Passo.MODELO, "Qual iPhone novo você procura?"),
    ],
)
def test_passo_fixo_nao_e_conferido(passo: Passo, pergunta: str) -> None:
    assert objetivo.falta_do_objetivo(_objetivo(passo), pergunta) is None


def test_sem_passo_nao_ha_conjunto_a_conferir() -> None:
    assert objetivo.falta_do_objetivo(_objetivo(Passo.NENHUM), PERGUNTA_DA_TROCA) is None


def test_pergunta_proibida_continua_valendo() -> None:
    contraproposta = _objetivo(Passo.NENHUM, motivo=MotivoSemPergunta.CONTRAPROPOSTA)
    achada = objetivo.falta_do_objetivo(contraproposta, PERGUNTA_DA_TROCA)
    assert achada == objetivo.PERGUNTA_PROIBIDA


def test_assunto_que_o_proprio_cliente_trouxe_nao_e_fora_do_conjunto() -> None:
    """O cliente perguntou da troca: a IA perguntar sobre a troca nao e fugir do passo."""
    achada = objetivo.falta_do_objetivo(
        CAPACIDADE_COM_DATA, PERGUNTA_DA_TROCA, textos_do_cliente=("vcs aceitam troca?",)
    )
    assert achada is None


def test_texto_vazio_nao_falta_nada() -> None:
    assert objetivo.falta_do_objetivo(CAPACIDADE_COM_DATA, "  ") is None


# --- o verificador `falta` e a nota da reescrita --------------------------------------------------


async def test_falta_devolve_a_nota_com_o_assunto_e_o_conjunto() -> None:
    nota = await objetivo.falta(
        _ctx(alvo=CAPACIDADE_COM_DATA), EstadoAtendimento(), PERGUNTA_DA_TROCA, ()
    )
    assert nota is not None
    assert "troca" in nota and "ainda não é a hora" in nota
    assert "capacidade" in nota and "data" in nota.lower()


async def test_falta_le_as_falas_do_cliente_do_contexto() -> None:
    ctx = _ctx("e se eu tiver troca?", alvo=CAPACIDADE_COM_DATA)
    assert await objetivo.falta(ctx, EstadoAtendimento(), PERGUNTA_DA_TROCA, ()) is None


async def test_falta_sem_objetivo_ou_com_assunto_do_conjunto_nao_pede_nada() -> None:
    assert await objetivo.falta(_ctx(), EstadoAtendimento(), PERGUNTA_DA_TROCA, ()) is None
    ctx = _ctx(alvo=CAPACIDADE_COM_DATA)
    assert await objetivo.falta(ctx, EstadoAtendimento(), PERGUNTA_DA_DATA, ()) is None


# --- passo de fato perguntado (doc-sync do PR da spec 067) ---------------------------------------


def test_alternativa_uso_perguntada_e_o_passo_perguntado() -> None:
    """A IA perguntou o uso (alternativa) no lugar da capacidade: o uso foi perguntado e precisa da
    marca `uso_perguntado`, senao volta como alternativa no turno seguinte."""
    alvo = _objetivo(Passo.CAPACIDADE, Passo.DATA, Passo.USO)
    assert objetivo.passo_perguntado(alvo, "E você vai usar ele pra quê?") is Passo.USO


def test_alternativa_nome_perguntada_e_o_passo_perguntado() -> None:
    alvo = _objetivo(Passo.CAPACIDADE, Passo.NOME)
    assert objetivo.passo_perguntado(alvo, "Antes, como posso te chamar?") is Passo.NOME


def test_sem_alternativa_escolhida_o_perguntado_e_o_preferido() -> None:
    assert objetivo.passo_perguntado(_objetivo(Passo.USO), "Me conta mais?") is Passo.USO
    alvo = _objetivo(Passo.NOME, Passo.CAPACIDADE)
    assert objetivo.passo_perguntado(alvo, PERGUNTA_DA_CAPACIDADE) is Passo.CAPACIDADE
