"""Conversa da memoria da pessoa (spec 075, EQ-576): o que o cliente conta num turno volta no
estado do turno seguinte. Ferramentas e ganchos reais, LLM fake."""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada

from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)


def _estado_enviado(c: Cenario, indice: int) -> str:
    """A mensagem de estado do turno na chamada `indice` ao LLM."""
    return next(
        b.texto
        for m in c.llm.chamadas[indice].mensagens
        if m.papel == "system"
        for b in m.blocos
        if getattr(b, "texto", "").startswith("ESTADO DO ATENDIMENTO")
    )


async def _cenario(chamadas: list[tuple[str, str]]) -> Cenario:
    return await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(f"a{i}", "anotar_contexto", {"tipo": tipo, "trecho": trecho})
                    for i, (tipo, trecho) in enumerate(chamadas)
                ]
            ),
            texto("Que legal! Qual aparelho você está pensando?"),
            texto("Tenho ótimas opções. Qual aparelho você está pensando?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
    )


@pytest.mark.conversa
async def test_presente_da_filha_volta_no_turno_seguinte() -> None:
    c = await _cenario(
        [("para_quem", "pra minha filha"), ("ocasiao", "aniversário dela no sábado")]
    )

    await c.turno("é presente pra minha filha, aniversário dela no sábado")

    assert [r["status"] for r in resultados_json(c.llm.chamadas[1].mensagens[-1])] == [
        "anotado",
        "anotado",
    ]
    assert "Sobre o cliente" not in _estado_enviado(c, 0)

    await c.turno("o que você tem?")

    assert (
        "Sobre o cliente:\n- Para quem: pra minha filha\n- Ocasião: aniversário dela no sábado"
        in _estado_enviado(c, 2)
    )


@pytest.mark.conversa
async def test_sensivel_nao_volta_no_turno_seguinte() -> None:
    c = await _cenario([("motivo", "minha mãe está internada")])

    await c.turno("minha mãe está internada, quero um celular pra ela")

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["status"] == "nao_anotado"

    await c.turno("o que você tem?")

    estado = _estado_enviado(c, 2)
    assert "Sobre o cliente" not in estado and "internada" not in estado
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).fatos_cliente == ()
