"""`consultar_preco` no 2o pedido e o "a partir de" (spec 059, EQ-459).

Caso real de 2026-12-17: o cliente pediu o preco do iPhone 16 de novo e a IA seguiu segurando o
valor por causa da data e da capacidade. O 1o pedido continua esperando o produto definido e a
data; o 2o libera o valor (exato com o produto definido, "a partir de" com o produto aberto).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import preco
from app.domain.estoque import Condicao
from app.domain.pagamento import PixDinheiro, calcular_pagamento
from app.domain.proximo_passo import Passo
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

SEMI = Condicao.SEMINOVO
ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4299, 3),
    item("IP16-256-PRETO", "iPhone 16", 256, "Preto", 4999, 2),
    # iPhone 15: um aparelho so (produto definido)
    item("IP15-128-AZUL", "iPhone 15", 128, "Azul", 3799, 2),
    # iPhone 14: 128GB novo com cores de precos diferentes e um seminovo mais barato
    item("IP14-128-PRETO", "iPhone 14", 128, "Preto", 3499, 3),
    item("IP14-128-ROSA", "iPhone 14", 128, "Rosa", 3399, 2),
    item("IP14-128-SEMI", "iPhone 14", 128, "Azul", 2999, 1, SEMI, 88),
]
IP16 = {"modelo": "iPhone 16"}
IP16_128 = {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"}
IP15 = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
IP14_NOVO = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}
DATA = date(2026, 12, 12)


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS)


def _estado(
    modelo: str | None = None,
    *,
    capacidade: int | None = None,
    condicao: Condicao | None = None,
    cor: str | None = None,
    data: bool = False,
    **campos: Any,
) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha
    if data:
        ficha = ficha.com(data_prevista_compra=DATA)
    if modelo is not None:
        ficha = ficha.com_interesse(
            modelo=ModeloAparelho.de(modelo),
            capacidade=None if capacidade is None else Capacidade(capacidade),
            condicao=condicao,
            cor=cor,
        )
    return EstadoAtendimento(ficha=ficha, **campos)


async def _pix(amb: Ambiente, base: int) -> Dinheiro:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    conta = calcular_pagamento(
        Dinheiro(Decimal(base)), zero, zero, PixDinheiro(), cfg.regras, taxas
    )
    return conta.total_pago


async def _chamar(amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento) -> Any:
    return await preco.FERRAMENTAS[0].handler(entrada, estado, amb.ctx)


# --- 1o pedido: como antes -------------------------------------------------------------------


async def test_primeiro_pedido_sem_capacidade_bloqueia() -> None:
    amb = await _amb()
    estado = _estado("iPhone 16", pedidos_sem_valor=1, pedido_valor_modelo="iPhone 16")
    saida = await _chamar(amb, IP16, estado)
    assert saida.conteudo["status"] == "bloqueado"
    assert "texto_pronto" not in saida.conteudo
    assert "R$" not in str(saida.conteudo)
    assert saida.passo.passo is Passo.CAPACIDADE


async def test_produto_definido_com_data_sai_o_valor() -> None:
    """Regressao do que ja existe: produto definido + data respondida + 1o pedido = valor exato."""
    amb = await _amb()
    estado = _estado("iPhone 15", capacidade=128, data=True, pedidos_sem_valor=1)
    saida = await _chamar(amb, IP15, estado)
    assert saida.conteudo["status"] == "preco"
    assert "data_pendente" not in saida.conteudo
    assert saida.passo.passo is not Passo.DATA


async def test_primeiro_pedido_com_produto_definido_sem_data_continua_bloqueado() -> None:
    amb = await _amb()
    saida = await _chamar(amb, IP15, _estado("iPhone 15", capacidade=128, pedidos_sem_valor=1))
    assert saida.conteudo["status"] == "bloqueado"
    assert saida.conteudo["faltam"] == ["data"]
    assert saida.passo.passo is Passo.DATA


# --- 2o pedido: "a partir de" ----------------------------------------------------------------


async def test_segundo_pedido_a_partir_de_com_passo_capacidade() -> None:
    """Caso real 2026-12-17: 128GB R$ 4.299 e 256GB R$ 4.999, 2o pedido, sem capacidade nem data."""
    amb = await _amb()
    estado = _estado("iPhone 16", pedidos_sem_valor=2, pedido_valor_modelo="iPhone 16")
    saida = await _chamar(amb, IP16, estado)
    c = saida.conteudo
    assert c["status"] == "a_partir_de"
    barato = await _pix(amb, 4299)
    assert c["a_partir_de"] == {
        "sku": "IP16-128-PRETO",
        "preco_pix": str(barato),
        "capacidade": "128GB",
        "modelo": "iPhone 16",
        "condicao": "novo",
        "cor": "preto",
    }
    assert c["faltam"] == ["capacidade"]
    assert "texto_pronto" not in c
    assert c["frase_reserva"] == f"O iPhone 16 sai a partir de *{barato}* no Pix (128GB)."
    assert "?" not in c["frase_reserva"]
    assert str(await _pix(amb, 4999)) not in str(c)
    assert saida.passo is not None
    assert (saida.passo.passo, saida.passo.origem) == (Passo.CAPACIDADE, "preco")
    # nao grava o preco mostrado (o valor exato ainda nao saiu); a contagem fica
    assert saida.estado.preco_mostrado is None
    assert saida.estado.pedidos_sem_valor == 2


async def test_a_partir_de_cita_o_seminovo_e_a_condicao_que_falta() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 14", capacidade=128, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 14"
    )
    saida = await _chamar(amb, {"modelo": "iPhone 14", "capacidade": "128GB"}, estado)
    c = saida.conteudo
    assert c["status"] == "a_partir_de"
    assert c["faltam"] == ["condicao"]
    assert c["a_partir_de"]["sku"] == "IP14-128-SEMI"
    assert "(128GB seminovo)" in c["frase_reserva"]
    assert saida.passo.passo is Passo.CONDICAO


async def test_cor_recusada_sai_do_estoque_e_o_valor_vira_exato() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 14",
        capacidade=128,
        condicao=Condicao.NOVO,
        pedidos_sem_valor=2,
        pedido_valor_modelo="iPhone 14",
        cores_recusadas=("rosa",),
    )
    # a cor recusada sai do estoque (`sem_cores_recusadas`): so o preto sobra
    saida = await _chamar(amb, IP14_NOVO, estado)
    assert saida.conteudo["status"] == "preco"
    assert saida.conteudo["sku"] == "IP14-128-PRETO"


async def test_a_partir_de_da_cor_pergunta_a_cor() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 14",
        capacidade=128,
        condicao=Condicao.NOVO,
        pedidos_sem_valor=2,
        pedido_valor_modelo="iPhone 14",
    )
    saida = await _chamar(amb, IP14_NOVO, estado)
    c = saida.conteudo
    assert c["status"] == "a_partir_de"
    assert c["faltam"] == ["cor"]
    assert c["a_partir_de"]["sku"] == "IP14-128-ROSA"
    assert "(128GB, na cor rosa)" in c["frase_reserva"]
    assert saida.passo.passo is Passo.COR


# --- 2o pedido com o produto definido: o valor exato vence a data ----------------------------


async def test_segundo_pedido_vence_a_data() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 15"
    )
    saida = await _chamar(amb, IP15, estado)
    c = saida.conteudo
    assert c["status"] == "preco"
    assert c["data_pendente"] is True
    assert c["frase_reserva"]
    assert saida.passo.passo is Passo.DATA
    # o valor exato saiu: a contagem zera e o preco fica registrado
    assert saida.estado.pedidos_sem_valor == 0
    assert saida.estado.preco_mostrado is not None


async def test_valor_exato_com_a_data_respondida_zera_a_contagem_sem_data_pendente() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, data=True, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 15"
    )
    saida = await _chamar(amb, IP15, estado)
    assert saida.conteudo["status"] == "preco"
    assert "data_pendente" not in saida.conteudo
    assert saida.estado.pedidos_sem_valor == 0


# --- por aparelho ---------------------------------------------------------------------------


async def test_outro_modelo_recomeca_a_contagem_em_um() -> None:
    """2 pedidos do iPhone 16; ele pergunta do 15: e o 1o pedido do 15 (a data ainda segura)."""
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 16"
    )
    saida = await _chamar(amb, IP15, estado)
    assert saida.conteudo["status"] == "bloqueado"
    assert saida.conteudo["faltam"] == ["data"]
    assert saida.estado.pedidos_sem_valor == 1
    assert saida.estado.pedido_valor_modelo == "iPhone 15"


async def test_primeira_consulta_sem_modelo_gravado_guarda_a_contagem_e_o_modelo() -> None:
    """Contagem 2 sem modelo gravado (os dois pedidos vieram antes de ele dizer o aparelho)."""
    amb = await _amb()
    saida = await _chamar(amb, IP16, _estado("iPhone 16", pedidos_sem_valor=2))
    assert saida.conteudo["status"] == "a_partir_de"
    assert saida.estado.pedido_valor_modelo == "iPhone 16"
    assert saida.estado.pedidos_sem_valor == 2


async def test_consulta_sem_pedido_nao_inventa_contagem() -> None:
    amb = await _amb()
    saida = await _chamar(amb, IP16, replace(_estado("iPhone 16"), pedidos_sem_valor=0))
    assert saida.conteudo["status"] == "bloqueado"
    assert saida.estado.pedidos_sem_valor == 0


# --- depois do valor sem a data (revisao do PR #497, rodada 1) --------------------------------


async def test_valor_ja_mostrado_sem_data_continua_liberado_nas_consultas_seguintes() -> None:
    """Revisao do PR #497 (2026-12-18): no 2o pedido o valor exato saiu sem a data e a contagem
    zerou; o "quanto fica em 10x?" seguinte voltou a `bloqueado` pela data, com o cliente ja
    tendo visto o valor. O aparelho mostrado continua liberado ate a data chegar."""
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 15"
    )
    s1 = await _chamar(amb, IP15, estado)
    assert s1.conteudo["status"] == "preco"
    assert s1.conteudo["data_pendente"] is True
    est2 = replace(s1.estado, pedidos_sem_valor=s1.estado.pedidos_sem_valor + 1)
    s2 = await _chamar(amb, {**IP15, "parcelas": 10}, est2)
    assert s2.conteudo["status"] == "preco"
    assert s2.conteudo["data_pendente"] is True
    assert s2.passo.passo is Passo.DATA


async def test_outro_aparelho_depois_do_valor_mostrado_volta_a_esperar_a_data() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, pedidos_sem_valor=2, pedido_valor_modelo="iPhone 15"
    )
    s1 = await _chamar(amb, IP15, estado)
    est2 = replace(s1.estado, ficha=_estado("iPhone 16", capacidade=128).ficha, pedidos_sem_valor=1)
    s2 = await _chamar(amb, IP16_128, est2)
    assert s2.conteudo["status"] == "bloqueado"
    assert s2.conteudo["faltam"] == ["data"]
