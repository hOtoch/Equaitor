"""Degrau de desconto antes da ficha com a troca avaliada (spec 029, T6, SCRUM-136).

PRD 029: aparelho de R$ 4.000, troca avaliada em R$ 1.500 e a loja libera R$ 200 antes da ficha.
A IA dizia so "sai por X a vista" (sem a troca, sem a parcela). Agora o texto traz a vista e a
parcela do dominio (`valor_negociado`), com a troca ja descontada.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal

from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.pagamento import valor_negociado
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from app.infra.seed_data.preco import PRECO
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
    na_rodada,
)

ITEM_4000 = item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4000)
MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4000.00"}
PEDIR_DESCONTO = {"pedido": "mais_desconto", "motivo": "pediu desconto"}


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


async def _amb(valor_troca: int | None = 1500, *, mostrar: bool = True) -> Ambiente:
    amb = await criar_ambiente([ITEM_4000])
    await amb.casos.atualizar_preco(
        amb.loja_id, replace(PRECO, desconto_teto=Decimal(200), desconto_degrau=Decimal(200))
    )
    if valor_troca is not None:
        await amb.casos.atualizar_troca(amb.loja_id, (_linha("iPhone 13", 128, valor_troca),))
    await mostrar_valor_da_troca(amb, mostrar)
    return amb


def _estado(*, com_troca: bool = True) -> EstadoAtendimento:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(128))
    ficha = ficha.com(tem_troca=com_troca, data_prevista_compra=date(2026, 12, 12))
    if com_troca:
        ficha = ficha.com_usado(
            modelo=ModeloAparelho.de("iPhone 13"),
            capacidade=Capacidade(128),
            tela_danificada=False,
            traseira_danificada=False,
            carcaca_marcada=False,
            bateria_pct=90,
        )
    return EstadoAtendimento(ficha=ficha, preco_mostrado=MOSTRADO, pedidos_de_preco=1)


async def _negociado(amb: Ambiente, desconto: int, troca: int):  # type: ignore[no-untyped-def]
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    return valor_negociado(
        _r(4000), _r(desconto), _r(troca), cfg.regras, taxas, cfg.regras.max_parcelas
    )


async def test_degrau_com_troca_e_parcela() -> None:
    """R$ 4.000 - R$ 200 de degrau - R$ 1.500 de troca = R$ 2.300 a vista e a parcela da conta."""
    amb = await _amb()
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, _estado())
    assert not r.erro, r.conteudo
    assert r.estado.desconto.liberado == _r(200)
    esperado = await _negociado(amb, 200, 1500)
    assert esperado.a_vista == _r(2300)
    texto = r.conteudo["texto_pronto"]
    assert texto.startswith("Consigo melhorar pra você: ") and "de desconto" not in texto
    assert f"*{esperado.a_vista}* à vista" in texto
    assert f"{esperado.parcelas}x de {esperado.valor_parcela}" in texto
    assert f"a troca de {_r(1500)} já descontada" in texto
    assert "R$ 4.000,00" not in texto


async def test_degrau_sem_o_valor_do_usado_cita_so_o_aparelho() -> None:
    amb = await _amb(mostrar=False)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, _estado())
    texto = r.conteudo["texto_pronto"]
    esperado = await _negociado(amb, 200, 1500)
    assert f"*{esperado.a_vista}* à vista" in texto
    assert "a troca do seu iPhone 13 já descontada" in texto
    assert str(_r(1500)) not in texto


async def test_degrau_sem_troca_traz_a_parcela_do_preco_cheio() -> None:
    """Troca ainda nao avaliada: o desconto sai sobre o preco cheio, com a parcela."""
    amb = await _amb(valor_troca=None)
    r = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", PEDIR_DESCONTO, _estado(com_troca=False)
    )
    esperado = await _negociado(amb, 200, 0)
    assert esperado.a_vista == _r(3800)
    texto = r.conteudo["texto_pronto"]
    assert texto.startswith(f"Consigo melhorar pra você: sai por *{_r(3800)}* à vista")
    assert f"{esperado.parcelas}x de {esperado.valor_parcela}" in texto
    assert "troca" not in texto


async def test_degrau_com_troca_que_cobre_diz_que_a_troca_cobre() -> None:
    amb = await _amb(valor_troca=3900)  # o usado vale mais que R$ 4.000 - R$ 200 de desconto
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, _estado())
    texto = r.conteudo["texto_pronto"]
    assert texto.startswith("Consigo melhorar pra você: ") and "de desconto" not in texto
    assert "cobre o valor do aparelho" in texto
    assert "à vista" not in texto


async def test_degrau_sem_ficha_na_forma_perguntada_traz_so_o_pix_com_a_troca() -> None:
    """Spec 077, caso de 2026-12-22: "e à vista?" recebe só o valor no Pix, que vira a forma."""
    amb = await _amb()
    r = await na_rodada(amb, "r2", "tem desconto se for à vista?").rodar(
        "liberar_desconto", PEDIR_DESCONTO, _estado()
    )
    assert not r.erro, r.conteudo
    assert r.conteudo["texto_pronto"] == (
        f"Consigo melhorar pra você: à vista no Pix fica *{_r(2300)}*, "
        f"com a troca de {_r(1500)} já descontada."
    )
    assert r.estado.ficha.pagamento.tipo is TipoPagamento.PIX
    assert r.estado.oferta is None  # a proposta ainda nao foi apresentada


async def test_degrau_sem_ficha_em_10x_traz_so_o_parcelado() -> None:
    amb = await _amb()
    r = await na_rodada(amb, "r2", "consegue um desconto em 10x?").rodar(
        "liberar_desconto", PEDIR_DESCONTO, _estado()
    )
    assert not r.erro, r.conteudo
    texto = r.conteudo["texto_pronto"]
    assert texto.startswith("Consigo melhorar pra você: fica 10x de até *")
    assert "à vista" not in texto
    assert r.estado.ficha.pagamento.parcelas == 10
