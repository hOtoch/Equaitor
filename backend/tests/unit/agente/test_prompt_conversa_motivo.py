"""Conversa do motivo da pergunta (spec 076, EQ-601). Ferramentas e ganchos reais, LLM fake.

Caso real de 2026-12-22 (simulador, loja demo): depois de ja ter verificado o estoque, a IA
escreveu "Qual cor voce prefere para eu verificar as opcoes?". A instrucao do turno e o lembrete
mandavam sempre dar o motivo; para cor, capacidade e novo ou seminovo nao ha motivo natural.
"""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.llm import BlocoTexto
from tests.unit.application.agente.apoio_ferramentas import item
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4830),
    item("IP16-128-BRANCO", "iPhone 16", 128, "Branco", 4830),
]
BASE = {"modelo": "iPhone 16", "capacidade": "128GB"}


def _estado_enviado(c: Cenario, indice: int) -> str:
    """A mensagem de estado do turno na chamada `indice` ao LLM."""
    return next(
        b.texto
        for m in c.llm.chamadas[indice].mensagens
        if m.papel == "system"
        for b in m.blocos
        if isinstance(b, BlocoTexto) and b.texto.startswith("ESTADO DO ATENDIMENTO")
    )


def _instrucao(objetivo: str) -> str:
    (linha,) = [x for x in objetivo.splitlines() if x.startswith("Pergunta (modelo")]
    return linha


@pytest.mark.conversa
async def test_pergunta_da_cor_sai_sem_motivo_e_a_da_data_com_motivo() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", BASE),
                    chamada("a2", "consultar_estoque", BASE),
                ]
            ),
            texto("Tenho o iPhone 16 de 128GB em preto e branco. Qual cor você prefere?"),
            RespostaRoteirizada(
                chamadas=[chamada("b1", "confirmar_item", {"sku": "IP16-128-PRETO"})]
            ),
            texto("O preto fica lindo. Pra eu ver se dá tempo de separar, pra quando você quer?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Marina",
    )
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = list(ITENS)

    await c.turno("tem iphone 16 de 128?")

    objetivo = resultados_json(c.llm.chamadas[1].mensagens[-1])[-1]["objetivo"]
    assert objetivo.startswith("OBJETIVO DO TURNO: saber qual cor o cliente prefere")
    assert "motivo" not in _instrucao(objetivo)

    await c.turno("preto")

    estado = _estado_enviado(c, 2)
    assert "saber qual cor o cliente prefere" in estado
    assert "motivo" not in _instrucao(estado)
    assert "com o motivo quando o objetivo pedir" in estado
    (confirmado,) = resultados_json(c.llm.chamadas[3].mensagens[-1])
    assert "saber para quando o cliente pensa em comprar" in confirmado["objetivo"]
    assert "com o motivo de perguntar" in _instrucao(confirmado["objetivo"])
