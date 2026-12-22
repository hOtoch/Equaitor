"""parece_aceite: o cliente aceitou a ficha (e nao perguntou nem pediu desconto ou mudanca).
aceita_oferta (spec 077, EQ-609): o cliente aceitou a oferta do valor, naquela forma de pagamento.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.aceite import aceita_oferta, parece_aceite
from app.application.agente.estado import EstadoAtendimento
from app.domain.aceite_da_oferta import FormaPerguntada, PedidoDeForma

from .apoio_ferramentas import COMPRA_HOJE_12X, item
from .apoio_processar import chamada, criar_cenario, resultados_json, texto

A_VISTA = PedidoDeForma(FormaPerguntada.A_VISTA)
DEBITO = PedidoDeForma(FormaPerguntada.DEBITO)
EM_5X = PedidoDeForma(FormaPerguntada.CREDITO, 5)


@pytest.mark.parametrize(
    "fala",
    [
        "sim", "Sim!", "SIM", "isso", "pode", "pode fechar", "Fechado", "fechado, pode ser assim!",
        "confirmo", "certo", "correto", "beleza", "bora", "ok", "OK!", "perfeito", "show", "👍",
        "Sim, tá tudo certo", "pode confirmar", "está correto sim", "sím", "isso mesmo", "✅",
        # aceite da opcao unica ("Serve para voce?"), caso real de 2026-12-19
        "pode ser", "serve", "serve sim",
        # o "sim" do jeito que o cliente fala (spec 076)
        "tá ótimo", "com certeza", "dá sim", "essa mesma", "quero sim", "vou querer",
        "por mim tudo bem", "tenho", "claro", "ss", "blz", "demorou", "de boa", "tranquilo",
        "suave", "tmj", "top", "legal", "massa", "ótimo", "maravilha", "adorei",
        "show, fechado então, obrigado",
    ],
)  # fmt: skip
def test_aceites(fala: str) -> None:
    assert parece_aceite(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "", "oi", "quanto fica em 10x?", "quanto fica em 10x", "tem desconto?", "não",
        "nao, errado",
        "sim mas queria desconto", "quero mais desconto", "pode ser em 12x", "e se for no pix?",
        "qual o endereço", "ok, mas tem brinde?", "sim, não precisa de mais nada",
        "mudar para pix", "pode dar uma capinha de brinde", "beleza, e a bateria?",
        "sim\nquanto custa o frete?", "tá caro, abaixa um pouco",
        # elogio ou giria com pergunta, negacao, desconto ou mudanca (spec 076)
        "top, tem outro?", "legal, mas queria outro", "serve?", "não serve", "quero desconto",
        "quero outro", "massa, e a garantia?",
    ],
)  # fmt: skip
def test_nao_aceites(fala: str) -> None:
    assert not parece_aceite(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "tá tudo certo, só confirmar o pedido então e mandar o link pra gente fechar isso!",
        "pode confirmar o pedido sim, tudo certo por aqui com a ficha toda",
        "confirma pra mim",
    ],
)
def test_aceites_longos_ou_com_confirmar(fala: str) -> None:
    """4a rodada real: o aceite com pedido do link foi recusado por ter mais de 12 palavras."""
    assert parece_aceite(fala)


@pytest.mark.parametrize(
    ("fala", "forma"),
    [
        ("sim", EM_5X),
        ("vamos", EM_5X),
        ("fechado", EM_5X),
        ("👍", EM_5X),
        ("pode ser em 5x", EM_5X),
        ("pode ser em 5x no cartão", EM_5X),
        ("vou levar", EM_5X),
        ("fecho em 5x", EM_5X),
        ("fecho no pix", A_VISTA),
        ("sim, passo aí em 10/01", A_VISTA),
        ("sim, passo aí em 10 de janeiro", A_VISTA),
        ("sim, passo aí em 2 horas", EM_5X),
        ("fecho em 5 hoje", EM_5X),
        ("fecho em cinco vezes", EM_5X),
        ("pode ser à vista", A_VISTA),
        ("fechado no pix", A_VISTA),
        ("pode ser no débito", DEBITO),
        ("sim", None),
    ],
)
def test_aceita_a_oferta(fala: str, forma: PedidoDeForma | None) -> None:
    assert aceita_oferta(fala, forma)


@pytest.mark.parametrize(
    ("fala", "forma"),
    [
        ("pode ser em 10x", EM_5X),
        ("fecho em 10x", EM_5X),
        # revisao do PR #515, rodada 2: o numero solto com outra palavra depois
        ("fecho em 10 hoje", EM_5X),
        ("pode ser em 10 né", EM_5X),
        ("sim, em 10 pra mim", EM_5X),
        ("fecho em 10 mais tarde", EM_5X),
        ("fecho em 10 iguais", EM_5X),
        ("fecho em 10 prestações", EM_5X),
        ("fecho em dez vezes", EM_5X),
        ("fecho em dez", EM_5X),
        ("fecho em até 10", EM_5X),
        ("fecho em 10 parcelinhas", EM_5X),
        ("fecho em 10 meses", EM_5X),
        ("fecho no pix", EM_5X),
        ("pode ser no pix", None),
        ("pix", A_VISTA),
        ("no pix", A_VISTA),
        ("e em 10x?", EM_5X),
        ("mas e à vista?", EM_5X),
        ("tem desconto?", EM_5X),
        ("não", EM_5X),
        ("se fizer 3.000 eu fecho", A_VISTA),
    ],
)
def test_nao_aceita_a_oferta(fala: str, forma: PedidoDeForma | None) -> None:
    assert not aceita_oferta(fala, forma)


PIX_HOJE = {
    **dict.fromkeys(COMPRA_HOJE_12X),
    "data_prevista": "2026-11-20",
    "tipo_pagamento": "pix",
}


@pytest.mark.conversa
async def test_desconto_depois_do_valor_pergunta_se_prossegue_com_a_oferta() -> None:
    """Spec 077 (conversa de 2026-12-22): depois do desconto, o objetivo pede a pergunta da oferta,
    nao mais "Fechamos assim?"."""
    interesse = {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB", "cor": "Preto"}
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("a1", "calcular_proposta", {})]),
            texto("ficha enviada pelo sistema"),
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "b1",
                        "liberar_desconto",
                        {"pedido": "mais_desconto", "motivo": "pediu desconto"},
                    )
                ]
            ),
            texto("Consigo melhorar pra você. Vamos prosseguir com essa oferta?"),
        ],
        nome_contato="Paulo",
    )
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [item("IP15PM-256-SEMI", "iPhone 15 Pro Max", 256, "Preto", 3470)]
    estado, _ = await c.amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", interesse),
        ("consultar_estoque", interesse),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", PIX_HOJE),
    )
    mostrado = {"sku": "IP15PM-256-SEMI", "preco_pix": "3470.00"}
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, preco_mostrado=mostrado))

    await c.turno("quanto fica no pix?")
    await c.turno("tem como melhorar o valor?")

    resultado = resultados_json(c.llm.chamadas[3].mensagens[-1])[0]
    assert '"Vamos prosseguir com essa oferta?"' in resultado["objetivo"]
    assert "Fechamos assim" not in resultado["objetivo"]
