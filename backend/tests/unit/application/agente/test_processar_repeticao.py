"""Turno inteiro (spec 010): pergunta ignorada nao se repete; `perguntas_anteriores` e gravado.

Caso real de 2026-12-05 (PRD 010): a IA perguntou "Qual capacidade voce prefere?" e o cliente
respondeu "passa a visao"; a IA insistiu na mesma pergunta 6 vezes seguidas.
"""

from __future__ import annotations

from .apoio_processar import criar_cenario, texto

PERGUNTA = "Qual capacidade você prefere?"
FAIXA = "O iPhone 13 sai a partir de R$ 2.499 no Pix."
FIM = "Posso ajudar em mais algo?"  # sem assunto: o gancho `pergunta_final` nao acrescenta nada


async def test_passa_a_visao_nao_recebe_a_pergunta_da_capacidade_de_novo() -> None:
    c = await criar_cenario([texto(f"Temos o iPhone 13. {PERGUNTA}"), texto(f"{FAIXA} {FIM}")])

    await c.turno("quero um iphone 13")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.perguntas_anteriores == ("capacidade",)

    await c.turno("passa a visão")

    assert c.canal.textos == [f"Temos o iPhone 13. {PERGUNTA}", f"{FAIXA} {FIM}"]
    # spec 052: o modelo recebeu o fato (a pergunta ignorada e o que a loja assumiu), sem ordem
    estado_msg = str(c.llm.chamadas[1].mensagens[-1])
    assert "não respondeu à pergunta" in estado_msg and "capacidade mais em conta" in estado_msg
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.capacidade_ignorada is True
    assert estado.perguntas_anteriores == ()  # a resposta enviada nao perguntou nada


async def test_cliente_que_responde_pode_ouvir_a_proxima_pergunta() -> None:
    c = await criar_cenario([texto(PERGUNTA), texto("Ótimo. Qual cor você prefere?")])

    await c.turno("quero um iphone 13")
    await c.turno("256")

    assert c.canal.textos[-1] == "Ótimo. Qual cor você prefere?"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.perguntas_anteriores == ("cor",)
    assert estado.capacidade_ignorada is False


async def test_perguntas_anteriores_e_substituido_a_cada_resposta() -> None:
    c = await criar_cenario([texto("Qual cor?"), texto("Anotado, vou separar.")])

    await c.turno("quero um iphone 13")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).perguntas_anteriores == ("cor",)

    await c.turno("preto")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).perguntas_anteriores == ()
