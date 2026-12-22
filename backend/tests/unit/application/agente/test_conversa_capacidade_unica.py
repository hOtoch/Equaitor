"""Conversa da capacidade unica (spec 078, EQ-618): o sistema guarda o que mandou perguntar e
confere o "sim" contra esse dado, nao contra as palavras da frase da IA. Ferramentas e ganchos
reais, LLM fake.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.domain.valores import Capacidade

from . import apoio_ferramentas
from .apoio_ferramentas import item
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

_MODELO = "iPhone 16"
_PEDIU_512: dict[str, Any] = {"modelo": _MODELO, "capacidade": "512GB", "cor": None}
_PEDE_256: dict[str, Any] = {"modelo": _MODELO, "capacidade": "256GB", "cor": None}
_SEM_CAPACIDADE: dict[str, Any] = {"modelo": _MODELO, "capacidade": None, "cor": None}
_PERGUNTA_GUARDADA = "Essa capacidade serve pra você?"
_ALTERNATIVA = "Ou, se encaixar melhor no que ele disse"
_PEDIDO = "quero o iphone 16 de 512gb para dar de presente"
_SO_256 = "Desse modelo só temos o de 256GB. Essa capacidade serve?"


@pytest.fixture(autouse=True)
def _so_o_de_256(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        apoio_ferramentas,
        "ITENS_PADRAO",
        [
            item("IP16-256-PRETO", _MODELO, 256, "Preto", 5430),
            item("IP16-256-BRANCO", _MODELO, 256, "Branco", 5430),
        ],
    )


def _consulta(id_: str, entrada: dict[str, Any]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(id_, "consultar_estoque", entrada)])


def _registra(id_: str, entrada: dict[str, Any]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(id_, "registrar_interesse", entrada)])


def _pede_512() -> RespostaRoteirizada:
    return RespostaRoteirizada(
        chamadas=[
            chamada("a1", "registrar_interesse", _PEDIU_512),
            chamada("a2", "consultar_estoque", _PEDIU_512),
        ]
    )


async def _conversa(pergunta_da_ia: str, *depois: RespostaRoteirizada) -> Cenario:
    """Turno 1: o cliente pede 512GB, so ha 256GB e a IA pergunta. `depois`: o roteiro dos turnos
    seguintes."""
    c = await criar_cenario(
        [_pede_512(), texto(pergunta_da_ia), *depois],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    await c.turno(_PEDIDO)
    assert (await _estado(c)).ficha.interesse.capacidade is None
    return c


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


def _mensagem_de_estado(c: Cenario, chamada_llm: int) -> str:
    """A mensagem de estado que a IA leu no inicio do turno (a ultima de sistema)."""
    ultima = [m for m in c.llm.chamadas[chamada_llm].mensagens if m.papel == "system"][-1]
    return " ".join(getattr(b, "texto", "") for b in ultima.blocos)


def _resultado(c: Cenario, chamada_llm: int) -> dict[str, Any]:
    """O ultimo resultado de ferramenta que a IA leu nessa chamada."""
    return resultados_json(c.llm.chamadas[chamada_llm].mensagens[-1])[-1]


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("frase", "resposta"),
    [
        ("Infelizmente só temos o de 256GB. Essa capacidade serve?", "serve"),
        ("Por enquanto só temos 256GB. Serve pra você?", "blz"),
        ("Encontrei o iPhone 16 de 256GB aqui. Te atende?", "atende sim"),
    ],
)
async def test_serve_grava_com_qualquer_frase(frase: str, resposta: str) -> None:
    """PRD 078, regra 1: a frase da IA nao precisa estar numa lista de palavras."""
    c = await _conversa(frase, _registra("b1", _PEDE_256), texto("Anotado! Qual cor?"))
    assert _PERGUNTA_GUARDADA in _resultado(c, 1)["objetivo"]

    await c.turno(resposta)

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert estado.capacidade_perguntada is None
    assert "nao_registrado" not in _resultado(c, 3)


@pytest.mark.conversa
async def test_serve_com_consulta_sem_capacidade_grava() -> None:
    """A IA pode so consultar o estoque de novo, sem passar a capacidade."""
    c = await _conversa(
        "Infelizmente só temos o de 256GB. Essa capacidade serve?",
        _consulta("b1", _SEM_CAPACIDADE),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("serve")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert _PERGUNTA_GUARDADA not in _resultado(c, 3)["objetivo"]


@pytest.mark.conversa
async def test_capacidade_escrita_com_consulta_sem_capacidade_grava() -> None:
    """PRD 078, casos de borda: "quero o de 256 entao" grava, como hoje."""
    c = await _conversa(_SO_256, _consulta("b1", _SEM_CAPACIDADE), texto("Qual cor você prefere?"))

    await c.turno("quero o de 256 então")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["256 não serve", "não, queria o de 512"])
async def test_recusa_com_consulta_sem_capacidade_nao_grava(fala: str) -> None:
    c = await _conversa(_SO_256, _consulta("b1", _SEM_CAPACIDADE), texto("Entendi."))

    await c.turno(fala)

    assert (await _estado(c)).ficha.interesse.capacidade is None


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("pergunta", "gravada"),
    [
        ("O de 256GB sai por R$ 5.430,00. Tem aparelho para dar na troca?", _PEDE_256),
        ("Só temos o de 256GB. Serve, ou quer ver outro modelo?", _PEDE_256),
        ("O de 512GB só existe no Pro. Serve?", _PEDIU_512),
        ("O de 512GB só existe no Pro. Serve?", _PEDE_256),
        ("Só temos o de 256GB. Essa capacidade serve?", _PEDIU_512),  # a IA manda outra
    ],
)
async def test_sim_a_outra_pergunta_nao_grava(pergunta: str, gravada: dict[str, Any]) -> None:
    """PRD 078, regra 1 (linhas que nao gravam) e casos de borda."""
    c = await _conversa(pergunta, _registra("b1", gravada), texto("Certo!"))

    await c.turno("sim")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade is None
    assert _resultado(c, 3)["nao_registrado"] == ["capacidade"]
    assert estado.capacidade_perguntada is not None


@pytest.mark.conversa
async def test_quanto_custa_mantem_a_pergunta() -> None:
    """Caso real de 2026-12-22: quem nao respondia ouvia "qual capacidade?" com a data como
    alternativa, e a IA juntava as duas perguntas."""
    c = await _conversa(
        _SO_256,
        texto("Já te passo o valor. Essa capacidade serve?"),
        texto("Claro, sem pressa."),
        _registra("d1", _PEDE_256),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("quanto custa?")

    lido = _mensagem_de_estado(c, 2)
    assert _PERGUNTA_GUARDADA in lido
    assert _ALTERNATIVA not in lido
    assert "não respondeu à pergunta da capacidade" not in lido
    assert "assumiu a capacidade" not in lido

    await c.turno("vou ver aqui")

    lido = _mensagem_de_estado(c, 3)
    assert _PERGUNTA_GUARDADA in lido
    assert _ALTERNATIVA not in lido
    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade is None
    assert not estado.ficha.interesse.sem_preferencia

    await c.turno("serve")
    # a ultima resposta nao perguntou nada: o "serve" solto nao grava
    assert (await _estado(c)).ficha.interesse.capacidade is None
    assert _PERGUNTA_GUARDADA in _mensagem_de_estado(c, 4)


@pytest.mark.conversa
@pytest.mark.parametrize("entrada", [_SEM_CAPACIDADE, _PEDE_256])
async def test_consulta_no_quanto_custa_nao_grava_e_mantem_a_pergunta(
    entrada: dict[str, Any],
) -> None:
    """A consulta nova, com uma capacidade so, nao grava a escolha que o cliente nao fez nem troca
    a pergunta pela da cor."""
    c = await _conversa(
        _SO_256,
        _consulta("b1", entrada),
        texto("Temos no preto e no branco. Essa capacidade serve?"),
        _registra("c1", _PEDE_256),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("quanto custa?")

    objetivo = _resultado(c, 3)["objetivo"]
    assert _PERGUNTA_GUARDADA in objetivo
    assert _ALTERNATIVA not in objetivo
    assert (await _estado(c)).ficha.interesse.capacidade is None

    await c.turno("serve")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_conversa_do_presente() -> None:
    """Caso real de 2026-12-22 (simulador, anonimizado): pedido na 1a mensagem (respondida pela
    abertura), o nome no 2o turno, "so temos 256GB, essa capacidade serve para o presente?" e
    "serve"."""
    c = await criar_cenario(
        [
            _pede_512(),
            texto(
                "Não, desse modelo só temos *256GB* no momento. "
                "Essa capacidade serve para o presente?"
            ),
            _registra("b1", _PEDE_256),
            texto("Perfeito! Qual cor você prefere?"),
        ],
        ganchos=ganchos_sem_troca_presumida(abertura=True),
    )

    await c.turno(_PEDIDO)
    await c.turno("Ana")

    assert _PERGUNTA_GUARDADA in _resultado(c, 1)["objetivo"]
    assert _ALTERNATIVA not in _resultado(c, 1)["objetivo"]

    await c.turno("serve")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert "nao_registrado" not in _resultado(c, 3)
    assert "não respondeu à pergunta da capacidade" not in _mensagem_de_estado(c, 2)
