"""Troca limitada ao preco de venda e parcela com e sem troca (spec 024, T6, issue #408).

Rodada 4 de testes (2026-12-09), tres casos reais:
- o usado (iPhone 13 128GB) foi avaliado em R$ 4.100 pela tabela, e o mesmo modelo e capacidade
  estava a venda por R$ 3.500: a troca passava do preco de venda;
- iPhone 15 Pro 256GB de R$ 4.200 com troca de R$ 1.300: a IA disse "R$ 4.200 ou 18x de R$ 187,92"
  sem troca e "R$ 2.900 ou 18x de R$ 187,92" com troca (a parcela de R$ 2.900 no preco cheio).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha
from app.domain.pagamento import PixDinheiro, calcular_pagamento, parcela_ate
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    Ambiente,
    EstoqueFora,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
)

ITENS = [
    item("IP15P-256-PRETO", "iPhone 15 Pro", 256, "Preto", 4200),
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 3500),
]
USADO_13 = {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"}
COMPLETO = {
    **USADO_13,
    "tela_danificada": False,
    "traseira_danificada": False,
    "carcaca_marcada": False,
    "bateria_pct": 90,
}
PEDIDO = {"modelo": "iPhone 15 Pro", "capacidade": "256GB", "condicao": "novo"}


def _r(valor: int) -> Dinheiro:
    return Dinheiro(Decimal(valor))


def _linha(modelo: str, capacidade: int, valor: int) -> EntradaLinhaTroca:
    return EntradaLinhaTroca(
        marca="Apple",
        modelo=modelo,
        capacidade_gb=capacidade,
        valor_sem_detalhes=Decimal(valor),
        desconto_tela=Decimal(380),
        desconto_tela_sem=False,
        desconto_traseira=Decimal(200),
        desconto_traseira_sem=False,
        desconto_carcaca=Decimal(150),
        desconto_carcaca_sem=False,
        desconto_bateria=Decimal(100),
        desconto_bateria_sem=False,
        limite_bateria_pct=80,
    )


async def _amb(valor_tabela: int = 4100, itens: Any = None) -> Ambiente:
    amb = await criar_ambiente(ITENS if itens is None else itens)
    await amb.casos.atualizar_troca(amb.loja_id, (_linha("iPhone 13", 128, valor_tabela),))
    await mostrar_valor_da_troca(amb)  # opcao da loja ligada (spec 028): o valor do usado sai
    return amb


def _estado(*, fechada: bool = True) -> EstadoAtendimento:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 15 Pro"),
        capacidade=Capacidade(256),
        sku_estoque_confirmado="IP15P-256-PRETO",
    )
    ficha = ficha.com(tem_troca=True, data_prevista_compra=date(2026, 12, 12)).com_usado(
        modelo=ModeloAparelho.de("iPhone 13"),
        capacidade=Capacidade(128),
        tela_danificada=False,
        traseira_danificada=False,
        carcaca_marcada=False,
        bateria_pct=90 if fechada else None,
    )
    return EstadoAtendimento(ficha=ficha, pedidos_de_preco=1)


async def _conta(amb: Ambiente, preco: int, troca: int) -> tuple[Dinheiro, Any]:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    pix = calcular_pagamento(
        _r(preco), Dinheiro.zero(), _r(troca), PixDinheiro(), cfg.regras, taxas
    )
    return pix.total_pago, parcela_ate((_r(preco) - _r(troca)).nao_negativo(), cfg.regras, taxas)


# --- registrar_usado: estimativa limitada ----------------------------------------------------


async def test_estimativa_limitada_ao_preco_de_venda() -> None:
    """Caso de 2026-12-09: tabela R$ 4.100 x mesmo modelo/capacidade a venda por R$ 3.500."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == str(_r(3500))
    assert est["limitada_ao_preco_de_venda"] is True
    assert "R$ 3.500,00" in est["frase_reserva"]
    assert "R$ 4.100,00" not in str(est)
    pix, parcela = await _conta(amb, 4200, 3500)
    assert est["diferenca"]["pix"] == str(pix)
    assert est["diferenca"]["valor_parcela"] == str(parcela.valor_parcela)


async def test_o_limite_e_o_menor_preco_do_modelo_e_capacidade() -> None:
    itens = [*ITENS, item("IP13-128-ROSA", "iPhone 13", 128, "Rosa", 3300)]
    amb = await _amb(itens=itens)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    assert r.conteudo["estimativa_troca"]["valor"] == str(_r(3300))


async def test_outra_capacidade_nao_limita() -> None:
    itens = [ITENS[0], item("IP13-256-AZUL", "iPhone 13", 256, "Azul", 2000)]
    amb = await _amb(itens=itens)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == str(_r(4100))
    assert "limitada_ao_preco_de_venda" not in est or est["limitada_ao_preco_de_venda"] is False


async def test_tabela_abaixo_do_preco_de_venda_nao_e_limitada() -> None:
    amb = await _amb(valor_tabela=3000)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == str(_r(3000))
    assert not est.get("limitada_ao_preco_de_venda")


async def test_modelo_fora_do_estoque_vale_a_tabela() -> None:
    amb = await _amb(itens=[ITENS[0]])
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    assert r.conteudo["estimativa_troca"]["valor"] == str(_r(4100))


async def test_estoque_fora_do_ar_vale_a_tabela() -> None:
    amb = await _amb()
    amb.ctx = type(amb.ctx)(
        loja_id=amb.ctx.loja_id,
        lead_id=amb.ctx.lead_id,
        estoque=EstoqueFora(),
        config=amb.ctx.config,
        hoje=amb.ctx.hoje,
    )
    r = await amb.rodar("registrar_usado", COMPLETO, EstadoAtendimento())
    assert r.conteudo["estimativa_troca"]["valor"] == str(_r(4100))


async def test_maximo_sem_avarias_tambem_e_limitado() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", USADO_13, EstadoAtendimento())
    est = r.conteudo["estimativa_troca"]
    assert est["maximo_sem_avarias"] == str(_r(3500))
    assert est["limitada_ao_preco_de_venda"] is True


# --- consultar_preco: troca limitada e parcela ------------------------------------------------


async def test_consultar_preco_usa_a_troca_limitada() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    com = r.conteudo["com_troca"]
    assert com["troca"] == str(_r(3500))
    assert com["limitada_ao_preco_de_venda"] is True
    pix, parcela = await _conta(amb, 4200, 3500)
    assert com["pix"] == str(pix)
    assert com["parcelas"]["valor_parcela"] == str(parcela.valor_parcela)
    assert "R$ 4.100,00" not in r.conteudo["frase_reserva"]


async def test_parcela_com_troca_sobre_a_diferenca() -> None:
    """Caso de 2026-12-09: iPhone 15 Pro 256GB R$ 4.200 com troca de R$ 1.300 (tabela e venda
    do usado nao limitam: o usado vale R$ 1.300). A parcela com troca sai de R$ 2.900 e a sem troca
    de R$ 4.200: sao valores diferentes e a resposta traz as duas, cada uma com o seu preco."""
    amb = await _amb(
        valor_tabela=1300, itens=[ITENS[0], item("IP13-128-X", "iPhone 13", 128, "X", 2500)]
    )
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    c = r.conteudo
    _, parcela_com = await _conta(amb, 4200, 1300)
    _, parcela_sem = await _conta(amb, 4200, 0)
    assert parcela_com.valor_parcela != parcela_sem.valor_parcela
    assert c["com_troca"]["parcelas"]["valor_parcela"] == str(parcela_com.valor_parcela)
    assert c["parcelamento"]["valor_parcela"] == str(parcela_com.valor_parcela)
    sem = c["sem_troca"]
    assert sem["pix"] == c["preco_pix_sem_troca"] == str(_r(4200))
    assert sem["parcelas"]["parcelas"] == parcela_sem.parcelas
    assert sem["parcelas"]["valor_parcela"] == str(parcela_sem.valor_parcela)
    assert str(parcela_sem.valor_parcela) not in c["frase_reserva"]


async def test_diferenca_do_usado_traz_a_parcela_sem_troca_ao_lado() -> None:
    amb = await _amb(
        valor_tabela=1300, itens=[ITENS[0], item("IP13-128-X", "iPhone 13", 128, "X", 2500)]
    )
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    dif = r.conteudo["estimativa_troca"]["diferenca"]
    _, parcela_com = await _conta(amb, 4200, 1300)
    _, parcela_sem = await _conta(amb, 4200, 0)
    assert dif["valor_parcela"] == str(parcela_com.valor_parcela)
    assert dif["sem_troca"]["pix"] == str(_r(4200))
    assert dif["sem_troca"]["valor_parcela"] == str(parcela_sem.valor_parcela)


# --- calcular_proposta: troca limitada -------------------------------------------------------


async def test_proposta_usa_a_troca_limitada() -> None:
    amb = await _amb()
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", {"modelo": "iPhone 15 Pro", "capacidade": "256GB", "cor": None}),
        ("consultar_estoque", {"modelo": "iPhone 15 Pro", "capacidade": "256GB", "cor": "Preto"}),
        ("registrar_usado", COMPLETO),
        ("registrar_compra", COMPRA_HOJE_12X),
    )
    r = await amb.rodar("calcular_proposta", {}, estado)
    assert not r.erro, r.conteudo
    troca = r.conteudo["troca"]
    assert troca["status"] == "avaliada"
    assert troca["valor"] == str(_r(3500))
    assert troca["limitada_ao_preco_de_venda"] is True
    assert r.conteudo["base_parcelamento"] == str(_r(700))


# --- teto do aparelho desejado (spec 029, T6, SCRUM-136) ---------------------------------------
# PRD 029: usado avaliado em R$ 3.000 (dentro do limite do modelo dele) e aparelho desejado de
# R$ 2.500: a troca usada na conta e R$ 2.500, em todo lugar, e ela cobre o aparelho.

DESEJADO = [item("IP14-128-PRETO", "iPhone 14", 128, "Preto", 2500)]
PEDIDO_14 = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}
INTERESSE_14 = {"modelo": "iPhone 14", "capacidade": "128GB", "cor": None}


def _estado_14(*, fechada: bool = True) -> EstadoAtendimento:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 14"),
        capacidade=Capacidade(128),
        sku_estoque_confirmado="IP14-128-PRETO",
    )
    ficha = ficha.com(tem_troca=True, data_prevista_compra=date(2026, 12, 12)).com_usado(
        modelo=ModeloAparelho.de("iPhone 13"),
        capacidade=Capacidade(128),
        tela_danificada=False,
        traseira_danificada=False,
        carcaca_marcada=False,
        bateria_pct=90 if fechada else None,
    )
    return EstadoAtendimento(ficha=ficha, pedidos_de_preco=1)


async def test_teto_do_desejado_em_preco_proposta_usado() -> None:
    amb = await _amb(valor_tabela=3000, itens=DESEJADO)

    # preco: a troca limitada ao desejado e a troca cobre o aparelho
    preco = await amb.rodar("consultar_preco", PEDIDO_14, _estado_14())
    com = preco.conteudo["com_troca"]
    assert com["troca"] == str(_r(2500))
    assert com["troca_cobre_o_aparelho"] is True
    assert com["limitada_ao_preco_de_venda"] is True
    assert "cobre o valor do aparelho" in preco.conteudo["frase_reserva"]
    assert str(_r(3000)) not in preco.conteudo["frase_reserva"]

    # avaliacao: a estimativa do usado
    usado = await amb.rodar("registrar_usado", COMPLETO, _estado_14())
    est = usado.conteudo["estimativa_troca"]
    assert est["valor"] == str(_r(2500))
    assert est["limitada_ao_preco_de_venda"] is True
    assert est["diferenca"]["troca_cobre_o_aparelho"] is True
    assert "A troca cobre o valor do iPhone 14" in est["frase_reserva"]
    assert "R$ 3.000,00" not in est["frase_reserva"]

    # proposta: a ficha completa usa R$ 2.500
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", INTERESSE_14),
        ("consultar_estoque", {**INTERESSE_14, "cor": "Preto"}),
        ("registrar_usado", COMPLETO),
        ("registrar_compra", COMPRA_HOJE_12X),
    )
    r = await amb.rodar("calcular_proposta", {}, estado)
    assert not r.erro, r.conteudo
    troca = r.conteudo["troca"]
    assert troca["valor"] == str(_r(2500))
    assert troca["limitada_ao_preco_de_venda"] is True
    assert r.conteudo["base_parcelamento"] == str(_r(0))
    assert r.conteudo["aviso"] is not None


async def test_maximo_sem_avarias_tambem_respeita_o_desejado() -> None:
    amb = await _amb(valor_tabela=3000, itens=DESEJADO)
    estado = _estado_14(fechada=False)
    r = await amb.rodar("registrar_usado", USADO_13, estado)
    est = r.conteudo["estimativa_troca"]
    assert est["maximo_sem_avarias"] == str(_r(2500))


async def test_desejado_mais_caro_que_a_troca_nao_limita() -> None:
    amb = await _amb(valor_tabela=3000, itens=[item("IP14-128-PRETO", "iPhone 14", 128, "P", 6000)])
    preco = await amb.rodar("consultar_preco", PEDIDO_14, _estado_14())
    com = preco.conteudo["com_troca"]
    assert com["troca"] == str(_r(3000))
    assert not com.get("limitada_ao_preco_de_venda")
