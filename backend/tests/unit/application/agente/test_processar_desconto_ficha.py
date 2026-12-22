"""Turno inteiro (ProcessarConversa, ferramentas reais, FakeLLM): spec 028, T5.

Caso de 2026-12-11 (anonimizado): iPhone 15 Pro Max seminovo, ficha no ar sobre R$ 3.470,00 no Pix.
A cliente disse "se fizer 3.300 no Pix eu fecho hoje" e a IA reenviou a ficha inteira com R$ 100
de desconto (R$ 3.370,00), sem responder aos R$ 3.300. Agora a contraproposta vai para
`comparar_concorrente` (origem contraproposta) e a resposta fala do valor dela; e todo desconto com
a ficha no ar vira uma frase ("Consigo melhorar pra você: à vista no Pix fica R$ 3.420,00.
Vamos prosseguir com essa oferta?", sem o tamanho do desconto desde a spec 077), com a ficha final
uma vez so depois do aceite.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.domain.valores import Dinheiro

from .apoio_ferramentas import COMPRA_HOJE_12X, item
from .apoio_processar import Cenario, chamada, criar_cenario, resultados_json, texto

INTERESSE = {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB", "cor": "Preto"}
PIX_HOJE = {
    **dict.fromkeys(COMPRA_HOJE_12X),
    "data_prevista": "2026-11-20",
    "tipo_pagamento": "pix",
}
MOSTRADO = {"sku": "IP15PM-256-SEMI", "preco_pix": "3470.00"}
_OFERTA_COM_DESCONTO = (
    "Consigo melhorar pra você: à vista no Pix fica R$ 3.420,00. Vamos prosseguir com essa oferta?"
)


async def _cenario_com_ficha(roteiro: list[Roteiro]) -> Cenario:
    c = await criar_cenario(roteiro)
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [item("IP15PM-256-SEMI", "iPhone 15 Pro Max", 256, "Preto", 3470)]
    estado, _ = await c.amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE),
        ("consultar_estoque", INTERESSE),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    assert estado.confirmacao is not None
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, preco_mostrado=MOSTRADO))
    return c


def _chama(id_: str, nome: str, **entrada: object) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(id_, nome, dict(entrada))])


async def test_contraproposta_com_a_ficha_no_ar_responde_ao_valor_e_nao_reenvia_a_ficha() -> None:
    c = await _cenario_com_ficha(
        [
            _chama(
                "t1", "comparar_concorrente", valor="3300", forma="pix", origem="contraproposta"
            ),
            texto("Consigo chegar a R$ 3.370,00 à vista; R$ 3.300,00 o vendedor vê com você."),
        ]
    )
    await c.turno("se fizer 3.300 no Pix eu fecho hoje")

    resultado = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert resultado["origem"] == "contraproposta" and resultado["status"] == "vendedor"
    assert resultado["texto_pronto"] == (
        f"Consigo chegar a *{Dinheiro.de(3370)}* à vista; "
        f"{Dinheiro.de(3300)} o vendedor vê com você."
    )
    assert "Confere seu pedido" not in " ".join(c.canal.textos)
    assert "3.300" in c.canal.textos[-1]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.desconto.liberado == Dinheiro.de(100)


@pytest.mark.conversa
async def test_desconto_aceite_e_ficha_final_uma_vez_so() -> None:
    c = await _cenario_com_ficha(
        [
            _chama("t1", "liberar_desconto", pedido="mais_desconto", motivo="pediu desconto"),
            texto(_OFERTA_COM_DESCONTO),
            _chama("t2", "calcular_proposta"),
            texto("ficha enviada pelo sistema"),
            _chama("t3", "confirmar_pedido"),
            texto("Pedido confirmado! Você prefere retirar na loja?"),
        ]
    )
    await c.turno("tem como melhorar o valor?")
    resultado = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert resultado["texto_pronto"] == (
        f"Consigo melhorar pra você: à vista no Pix fica *{Dinheiro.de(3420)}*."
    )
    assert c.canal.textos == [_OFERTA_COM_DESCONTO]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha_desatualizada and not estado.pedido_confirmado

    await c.turno("pode ser, fechado")
    fichas = [t for t in c.canal.textos if "Confere seu pedido" in t]
    assert len(fichas) == 1 and "esconto" not in fichas[0]
    assert str(Dinheiro.de(3420)) in fichas[0]
    assert "R$ 3.420,00" in fichas[0]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.ficha_desatualizada and estado.confirmacao is not None
    assert not estado.pedido_confirmado  # o "sim" a ficha nova vem na mensagem seguinte

    await c.turno("sim, está certo")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_confirmado
