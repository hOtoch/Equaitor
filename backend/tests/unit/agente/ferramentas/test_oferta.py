"""`calcular_proposta` com a ficha completa: primeiro a oferta do valor, a ficha so depois do
aceite (spec 077, EQ-611).

Caso real de 2026-12-22 (simulador, anonimizado): com a troca ja avaliada, "quanto fica em 5x?"
recebia a ficha inteira com "Esta tudo certo para eu confirmar seu pedido?", e "mas e a vista?"
recebia a ficha de novo. Agora sai a oferta; a ficha so vem depois do "sim" aquele valor.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.desconto import EstadoDesconto
from app.domain.ficha import TipoPagamento
from app.domain.proximo_passo import Passo
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    ITENS_PADRAO,
    USADO_EXEMPLO,
    Ambiente,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()
CINCO_X = {**COMPRA_HOJE_12X, "parcelas": 5, "bandeira": None}
PIX = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}


async def _ficha_completa(amb: Ambiente, compra: dict[str, Any] = CINCO_X) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", compra),
    )
    return estado


async def _proposta(
    amb: Ambiente, estado: EstadoAtendimento, rodada: str, fala: str
) -> ResultadoFerramenta:
    r = await na_rodada(amb, rodada, fala).rodar("calcular_proposta", {}, estado)
    assert not r.erro, r.conteudo
    return r


def _e_oferta(r: ResultadoFerramenta) -> bool:
    return r.conteudo.get("status") == "oferta" and "mensagem_ao_cliente" not in r.conteudo


def _e_ficha(r: ResultadoFerramenta) -> bool:
    return str(r.conteudo.get("mensagem_ao_cliente", "")).startswith("Confere seu pedido:")


def _valor_da_forma(proposta: dict[str, Any]) -> str:
    """O valor da forma escolhida como `valores_ditos` o guarda ("4199.00")."""
    forma = proposta["forma_escolhida"]
    chave = "valor_a_vista" if "valor_a_vista" in forma else "valor_parcela"
    return f"{Dinheiro.de(forma[chave]).valor:.2f}"


async def test_ficha_completa_sem_aceite_traz_a_oferta() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    r = await _proposta(amb, estado, "r2", "quanto fica em 5x?")

    assert _e_oferta(r), r.conteudo
    texto = r.conteudo["texto_pronto"]
    proposta = r.estado.ultima_proposta
    assert proposta is not None
    forma = proposta["forma_escolhida"]
    assert texto == (
        f"Com o seu iPhone 16 128GB na troca, fica *5x de até {forma['valor_parcela']} no cartão "
        f"(total até {forma['total_pago']})*."
    )
    assert r.conteudo["frase_reserva"] == texto
    assert r.passo is not None and r.passo.passo is Passo.ACEITA_OFERTA
    assert r.estado.oferta == {"proposta": proposta, "rodada": "r2"}
    assert r.estado.confirmacao is None and not r.estado.pedido_confirmado
    assert r.estado.proposta_apresentada


async def test_oferta_leva_o_aviso_do_orcamento() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb, PIX)
    estado = replace(estado, ficha=estado.ficha.com(orcamento_max=Dinheiro.de(1000)))
    r = await _proposta(amb, estado, "r2", "quanto fica?")

    assert _e_oferta(r)
    aviso = r.conteudo["aviso_orcamento"]
    assert r.conteudo["texto_pronto"].endswith(f"\n\n{aviso}")


async def test_a_forma_perguntada_vale_sem_a_ia_registrar() -> None:
    """2026-12-22: "mas e a vista?" com 5x na ficha. A IA chamou so `calcular_proposta`, sem
    registrar a forma: a oferta repetiria o 5x."""
    amb = await criar_ambiente()
    em_5x = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await _proposta(amb, em_5x.estado, "r3", "mas e a vista?")
    assert _e_oferta(r)
    assert "valor_a_vista" in r.conteudo["forma_escolhida"]
    assert r.estado.ficha.pagamento.tipo is TipoPagamento.PIX
    ficha = await _proposta(amb, r.estado, "r4", "sim")
    assert _e_ficha(ficha)
    assert "valor_a_vista" in ficha.conteudo["forma_escolhida"]


@pytest.mark.parametrize(
    "fala",
    [
        "vi na outra loja por 3.300 no pix",  # a forma e a do concorrente
        "é à vista ou em 5x?",  # duas formas
        "aceita cartão?",  # sem o numero de parcelas, vale a ficha
    ],
)
async def test_sem_forma_clara_vale_a_da_ficha(fala: str) -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    r = await _proposta(amb, estado, "r2", fala)
    assert r.estado.ficha.pagamento == estado.ficha.pagamento


async def test_cartao_sem_parcelas_nao_troca_o_pix_da_ficha() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb, PIX)
    r = await _proposta(amb, estado, "r2", "aceita cartão?")
    assert r.estado.ficha.pagamento.tipo is TipoPagamento.PIX


async def test_pedido_confirmado_nao_muda_de_forma_pela_fala() -> None:
    amb = await criar_ambiente()
    ofertado = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    mostrada = await _proposta(amb, ofertado.estado, "r3", "sim")
    confirmado = replace(mostrada.estado, pedido_confirmado=True)
    r = await _proposta(amb, confirmado, "r4", "e no pix?")
    assert r.estado.ficha.pagamento == confirmado.ficha.pagamento
    assert r.estado.pedido_confirmado


async def test_aceite_da_oferta_leva_a_ficha() -> None:
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await _proposta(amb, oferta.estado, "r3", "sim")

    assert _e_ficha(r), r.conteudo
    assert r.estado.confirmacao is not None and r.estado.confirmacao["rodada"] == "r3"


async def test_a_ficha_ja_mostrada_segue_saindo() -> None:
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    ficha = await _proposta(amb, oferta.estado, "r3", "sim")
    r = await _proposta(amb, ficha.estado, "r4", "qual a garantia?")

    assert _e_ficha(r)
    assert r.estado.confirmacao == ficha.estado.confirmacao  # a rodada em que foi mostrada


async def test_oferta_da_mesma_rodada_nunca_conta_como_aceita() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb)
    um = await _proposta(amb, estado, "r2", "sim")
    dois = await _proposta(amb, um.estado, "r2", "sim")

    assert _e_oferta(um) and _e_oferta(dois)
    assert dois.estado.confirmacao is None


async def test_pergunta_depois_da_oferta_nao_traz_a_ficha_e_a_oferta_segue_valendo() -> None:
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await _proposta(amb, oferta.estado, "r3", "qual a garantia?")

    assert _e_oferta(r)
    assert r.estado.oferta == oferta.estado.oferta
    assert _e_ficha(await _proposta(amb, r.estado, "r4", "vamos"))


def _outro_preco(amb: Ambiente, estado: EstadoAtendimento) -> EstadoAtendimento:
    fonte = amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[amb.loja_id] = [
        item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4930),
        *ITENS_PADRAO[1:],
    ]
    return estado


def _outra_forma(amb: Ambiente, estado: EstadoAtendimento) -> EstadoAtendimento:
    ficha = estado.ficha.com_pagamento(tipo=TipoPagamento.PIX, parcelas=None)
    return replace(estado, ficha=ficha)


def _outras_parcelas(amb: Ambiente, estado: EstadoAtendimento) -> EstadoAtendimento:
    return replace(estado, ficha=estado.ficha.com_pagamento(parcelas=10))


def _com_desconto(amb: Ambiente, estado: EstadoAtendimento) -> EstadoAtendimento:
    return replace(estado, desconto=EstadoDesconto(Dinheiro.de(50)))


@pytest.mark.parametrize("mudanca", [_outro_preco, _outra_forma, _outras_parcelas, _com_desconto])
async def test_o_valor_mudou_a_oferta_e_nova(mudanca: Any) -> None:
    """A `oferta` velha fica no estado de proposito: quem decide e a comparacao das propostas."""
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await _proposta(amb, mudanca(amb, oferta.estado), "r3", "sim")

    assert _e_oferta(r), r.conteudo
    assert r.estado.oferta is not None and r.estado.oferta["rodada"] == "r3"
    assert r.estado.oferta["proposta"] != oferta.estado.oferta["proposta"]  # type: ignore[index]


async def test_mudar_a_ficha_derruba_a_oferta() -> None:
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await na_rodada(amb, "r3", "e em 10x?").rodar(
        "registrar_compra", {**CINCO_X, "parcelas": 10}, oferta.estado
    )
    assert not r.erro and r.estado.oferta is None


async def test_registro_sem_mudanca_mantem_a_oferta() -> None:
    amb = await criar_ambiente()
    oferta = await _proposta(amb, await _ficha_completa(amb), "r2", "quanto fica em 5x?")
    r = await na_rodada(amb, "r3", "pode ser em 5x").rodar(
        "registrar_compra", CINCO_X, oferta.estado
    )
    assert r.estado.oferta == oferta.estado.oferta


@pytest.mark.parametrize(
    ("compra", "dito", "fala", "ficha"),
    [
        (PIX, True, "fecho no pix", True),
        (PIX, True, "vou levar", True),
        (PIX, True, "pix", False),  # escolheu a forma, mas nao disse que quer fechar
        (PIX, False, "fecho no pix", False),  # ainda nao viu o valor do Pix
        (PIX, True, "fecho no pix?", False),
        (PIX, True, "se fizer um desconto eu fecho", False),
        (PIX, True, "fecho em 5x", False),  # o valor dito e o do Pix, nao o de 5x
        (CINCO_X, True, "pode fechar em 5x", True),
        (CINCO_X, True, "fecho em 10x", False),
        (CINCO_X, False, "fecho em 5x", False),
    ],
)
async def test_quem_ja_aceitou(compra: dict[str, Any], dito: bool, fala: str, ficha: bool) -> None:
    """Sem oferta no ar: so vai direto a ficha quem diz que fecha um valor que a IA ja disse."""
    amb = await criar_ambiente()
    estado = await _ficha_completa(amb, compra)
    if dito:
        antes = await _proposta(amb, estado, "r1", "quanto fica?")
        proposta = antes.estado.ultima_proposta
        assert proposta is not None
        estado = replace(estado, valores_ditos=(_valor_da_forma(proposta),))

    r = await _proposta(amb, estado, "r2", fala)

    assert _e_ficha(r) is ficha, r.conteudo
    assert _e_oferta(r) is not ficha


def test_estado_antigo_le_igual_e_a_oferta_vai_e_volta() -> None:
    assert EstadoAtendimento.de_dict({}).oferta is None
    estado = EstadoAtendimento(oferta={"proposta": {"preco_aparelho": "x"}, "rodada": "r1"})
    assert EstadoAtendimento.de_dict(estado.para_dict()) == estado
