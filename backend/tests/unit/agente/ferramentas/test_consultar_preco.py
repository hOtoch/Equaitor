"""`consultar_preco` com a troca avaliada e o "sem juros ate N" (spec 015, T4, issue #300).

Caso real de 2026-12-07 (simulador, loja demo): o cliente deu um iPhone 11 de 256GB (R$ 1.050,00
na tabela) no iPhone 16 Pro Max de R$ 5.000,00. Com a avaliacao fechada ele perguntou "ate quanto
sem juros?" e a IA respondeu R$ 5.000,00 / 18x de R$ 324,00 (preco sem a troca) sem responder os
juros; a simulacao em 10x deveria sair sobre R$ 3.950,00.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import preco
from app.application.config.entradas import EntradaPreco
from app.domain.desconto import EstadoDesconto
from app.domain.ficha import Ficha
from app.domain.pagamento import Credito, PixDinheiro, calcular_pagamento, valor_negociado
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from app.infra.seed_data.preco import PRECO
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
)

ITENS = [item("IP16PM-256-DESERT", "iPhone 16 Pro Max", 256, "Desert Titanium", 5000)]
PEDIDO = {"modelo": "iPhone 16 Pro Max", "capacidade": "256GB", "condicao": "novo"}


def _estado(*, fechada: bool = True, tem_troca: bool | None = True) -> EstadoAtendimento:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16 Pro Max"),
        capacidade=Capacidade(256),
        sku_estoque_confirmado="IP16PM-256-DESERT",
    )
    ficha = ficha.com(tem_troca=tem_troca, data_prevista_compra=date(2026, 12, 12)).com_usado(
        modelo=ModeloAparelho.de("iPhone 11"),
        capacidade=Capacidade(256),
        tela_danificada=False,
        traseira_danificada=False,
        carcaca_marcada=False,
        bateria_pct=92 if fechada else None,
    )
    return EstadoAtendimento(ficha=ficha, pedidos_de_preco=1)


def _preco(**mudancas: Any) -> EntradaPreco:
    return replace(PRECO, **mudancas)


async def _amb(*, mostrar: bool = True, **regras: Any) -> Ambiente:
    """`mostrar=True`: opcao da loja ligada ("como hoje"); a loja nova nasce desmarcada."""
    amb = await criar_ambiente(ITENS)
    await mostrar_valor_da_troca(amb, mostrar)
    if regras:
        await amb.casos.atualizar_preco(amb.loja_id, _preco(**regras))
    return amb


async def _conta(amb: Ambiente, base: int, forma: Any) -> Any:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    return calcular_pagamento(Dinheiro(Decimal(base)), zero, zero, forma, cfg.regras, taxas)


# --- com_troca --------------------------------------------------------------------------------


async def test_com_troca_10x_usa_a_base_com_a_troca_descontada() -> None:
    """Caso real: simulacao em 10x com troca de R$ 1.050 sobre R$ 5.000 usa R$ 3.950."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {**PEDIDO, "parcelas": 10}, _estado())
    assert not r.erro, r.conteudo
    c = r.conteudo
    com = c["com_troca"]
    assert com["troca"] == str(Dinheiro(Decimal(1050)))
    assert com["pix"] == str(Dinheiro(Decimal(3950)))
    esperado = await _conta(amb, 3950, Credito(10))
    assert com["parcelas"]["parcelas"] == 10
    assert com["parcelas"]["valor_parcela"] == str(esperado.valor_parcela)
    assert com["parcelas"]["total"] == str(esperado.total_pago)
    # o texto pronto (o que o gancho cola) e o cartao tambem saem com a troca, nunca sem ela
    assert str(esperado.valor_parcela) in c["frase_reserva"]
    assert "R$ 3.950,00" in c["frase_reserva"]
    assert "R$ 5.000,00" not in c["frase_reserva"]
    assert c["cartao"]["valor_parcela"] == str(esperado.valor_parcela)
    assert "com_troca" in c["mensagem"]


async def test_com_troca_sem_numero_de_parcelas_traz_o_maximo_da_loja() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    esperado = await _conta(amb, 3950, Credito(18))
    com = r.conteudo["com_troca"]
    assert com["pix"] == str(Dinheiro(Decimal(3950)))
    assert com["parcelas"]["parcelas"] == 18
    assert com["parcelas"]["valor_parcela"] == str(esperado.valor_parcela)


async def test_com_troca_igual_a_diferenca_do_registrar_usado() -> None:
    """Mesma regra de `registrar_usado.diferenca` (preco - troca, Pix e maior taxa)."""
    amb = await _amb()
    estado = _estado(fechada=False)
    r_usado = await amb.rodar("registrar_usado", {"tem_troca": True, "bateria_pct": 92}, estado)
    dif = r_usado.conteudo["estimativa_troca"]["diferenca"]
    r = await amb.rodar("consultar_preco", PEDIDO, r_usado.estado)
    com = r.conteudo["com_troca"]
    assert com["pix"] == dif["pix"]
    assert com["parcelas"]["parcelas"] == dif["parcelas"]
    assert com["parcelas"]["valor_parcela"] == dif["valor_parcela"]


async def test_avaliacao_aberta_nao_traz_com_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    assert "com_troca" not in r.conteudo
    pix = (await _conta(amb, 5000, PixDinheiro())).total_pago
    assert r.conteudo["preco_pix"] == str(pix)
    assert "R$ 5.000,00" in r.conteudo["frase_reserva"]


async def test_sem_troca_nao_traz_com_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(tem_troca=False))
    assert "com_troca" not in r.conteudo


async def test_troca_maior_que_o_aparelho_nao_deixa_valor_negativo() -> None:
    amb = await criar_ambiente([item("IP11-64-PRETO", "iPhone 11", 64, "Preto", 1000)])
    estado = _estado()
    ficha = estado.ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 11"),
        capacidade=Capacidade(64),
        sku_estoque_confirmado="IP11-64-PRETO",
    )
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 11", "capacidade": "64GB", "condicao": "novo"},
        replace(estado, ficha=ficha),
    )
    com = r.conteudo["com_troca"]
    assert com["pix"] == str(Dinheiro.zero())
    assert com["parcelas"] is None
    assert com["troca_cobre_o_aparelho"] is True
    assert "cobre" in r.conteudo["frase_reserva"]


# --- spec 028, T4: valor do usado conforme a opcao da loja ---------------------------------------


async def test_opcao_desmarcada_o_preco_com_troca_nao_diz_o_valor_do_usado() -> None:
    amb = await _amb(mostrar=False)
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    c = r.conteudo
    assert c["com_troca"]["pix"] == str(Dinheiro(Decimal(3950)))  # o valor final continua
    assert "troca" not in c["com_troca"]
    texto = c["frase_reserva"]
    assert "R$ 3.950,00" in texto
    assert "R$ 1.050,00" not in texto and "R$ 1.050,00" not in str(c["com_troca"])
    assert "A troca do seu iPhone 11 já está descontada" in texto


async def test_opcao_desmarcada_troca_que_cobre_o_aparelho_nao_diz_o_valor() -> None:
    amb = await criar_ambiente([item("IP11-64-PRETO", "iPhone 11", 64, "Preto", 1000)])
    await mostrar_valor_da_troca(amb, False)
    estado = _estado()
    ficha = estado.ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 11"),
        capacidade=Capacidade(64),
        sku_estoque_confirmado="IP11-64-PRETO",
    )
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 11", "capacidade": "64GB", "condicao": "novo"},
        replace(estado, ficha=ficha),
    )
    com = r.conteudo["com_troca"]
    assert com["troca_cobre_o_aparelho"] is True and "troca" not in com
    assert "cobre" in r.conteudo["frase_reserva"]
    assert str(Dinheiro(Decimal(1000))) not in r.conteudo["frase_reserva"]


async def test_opcao_desmarcada_se_o_cliente_perguntar_o_valor_o_preco_traz_o_valor() -> None:
    amb = await _amb(mostrar=False)
    amb.ctx = replace(amb.ctx, fala_do_cliente="quanto vale o meu iPhone 11 e quanto fica?")
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    assert r.conteudo["com_troca"]["troca"] == str(Dinheiro(Decimal(1050)))
    assert "R$ 1.050,00" in r.conteudo["frase_reserva"]


async def test_opcao_marcada_o_preco_com_troca_diz_o_valor_do_usado() -> None:
    amb = await _amb(mostrar=True)
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    assert "A troca de R$ 1.050,00 já está descontada" in r.conteudo["frase_reserva"]


# --- sem juros ate N ---------------------------------------------------------------------------


async def test_sem_juros_ate_3x_traz_o_dado_e_a_frase() -> None:
    amb = await _amb(sem_juros_ate=3)
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros_ate"] == 3
    esperado = await _conta(amb, 5000, Credito(3))
    assert esperado.valor_parcela == Dinheiro(Decimal(5000) / 3)  # sem taxa
    assert cartao["parcela_sem_juros"] == {
        "parcelas": 3,
        "valor_parcela": str(esperado.valor_parcela),
        "acima_com_taxa": True,
    }


async def test_sem_juros_usa_a_base_com_a_troca() -> None:
    amb = await _amb(sem_juros_ate=3)
    r = await amb.rodar("consultar_preco", PEDIDO, _estado())
    esperado = await _conta(amb, 3950, Credito(3))
    sem_juros = r.conteudo["cartao"]["parcela_sem_juros"]
    assert sem_juros["parcelas"] == 3 and sem_juros["valor_parcela"] == str(esperado.valor_parcela)


async def test_pedido_de_3x_com_sem_juros_marca_sem_juros_no_cartao() -> None:
    amb = await _amb(sem_juros_ate=3)
    r = await amb.rodar("consultar_preco", {**PEDIDO, "parcelas": 3}, _estado(fechada=False))
    assert r.conteudo["cartao"]["sem_juros"] is True
    assert "sem juros" in r.conteudo["frase_reserva"]
    r = await amb.rodar("consultar_preco", {**PEDIDO, "parcelas": 4}, _estado(fechada=False))
    assert r.conteudo["cartao"]["sem_juros"] is False


async def test_loja_sem_repasse_diz_sem_juros_ate_o_maximo() -> None:
    amb = await _amb(repassa_taxa=False)
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros_ate"] == 18
    assert cartao["parcela_sem_juros"]["parcelas"] == 18
    assert cartao["parcela_sem_juros"]["acima_com_taxa"] is False


async def test_sem_juros_ate_1_nao_diz_sem_juros_em_1x() -> None:
    amb = await _amb()  # padrao: sem_juros_ate = 1, a taxa do cartao e repassada
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros_ate"] == 1
    assert "parcela_sem_juros" not in cartao  # nunca "sem juros em até 1x"
    assert cartao["sem_juros_so_no"] == "Pix"  # o debito padrao da loja tem taxa


async def test_sem_juros_ate_1_cita_o_debito_quando_ele_e_sem_taxa() -> None:
    amb = await _amb(regra_debito="normal")
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    assert "débito" in r.conteudo["cartao"]["sem_juros_so_no"]
    amb = await _amb(regra_debito="com_taxa")
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(fechada=False))
    assert r.conteudo["cartao"]["sem_juros_so_no"] == "Pix"


# --- passo final (spec 016, spec 052) ------------------------------------------------------------


async def _passo_final(amb: Ambiente, estado: EstadoAtendimento) -> Candidato:
    """O `passo` do retorno (a copia para o `ResultadoFerramenta` e do catalogo, spec 052)."""
    saida = await preco.FERRAMENTAS[0].handler(PEDIDO, estado, amb.ctx)
    assert saida.passo is not None, saida.conteudo
    assert "?" not in saida.conteudo["frase_reserva"]
    return saida.passo


async def test_passo_final_volta_a_avaliacao_do_usado() -> None:
    """Caso real de 2026-12-07: o cliente pediu o preco no meio da avaliacao do usado (faltavam a
    carcaca e a bateria); o passo e a proxima da avaliacao, nao a data."""
    amb = await _amb()
    estado = _estado(fechada=False)
    ficha = estado.ficha.com_usado(carcaca_marcada=None)
    estado = replace(estado, ficha=ficha)

    passo = await _passo_final(amb, estado)
    assert passo.passo is Passo.USADO_CARCACA  # a data ja foi dita: o preco so sai com ela


async def test_passo_final_so_com_a_bateria_faltando() -> None:
    amb = await _amb()
    assert (await _passo_final(amb, _estado(fechada=False))).passo is Passo.USADO_BATERIA


async def test_passo_final_com_a_avaliacao_completa_e_a_vista_ou_simulacao() -> None:
    amb = await _amb()
    passo = await _passo_final(amb, _estado(fechada=True))
    assert (passo.passo, passo.detalhe) == (
        Passo.PAGAMENTO_TIPO,
        {"pagamento": "vista_ou_simulacao"},
    )


async def test_passo_final_sem_troca_e_a_vista_ou_simulacao() -> None:
    amb = await _amb()
    passo = await _passo_final(amb, _estado(tem_troca=False))
    assert passo.passo is Passo.PAGAMENTO_TIPO


# --- desconto ja liberado (spec 029, T6, SCRUM-136) -------------------------------------------


async def _negociado(amb: Ambiente, desconto: int, troca: int) -> Any:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    return valor_negociado(
        Dinheiro(Decimal(5000)),
        Dinheiro(Decimal(desconto)),
        Dinheiro(Decimal(troca)),
        cfg.regras,
        taxas,
        cfg.regras.max_parcelas,
    )


def _com_desconto(estado: EstadoAtendimento, reais: int) -> EstadoAtendimento:
    return replace(estado, desconto=EstadoDesconto(liberado=Dinheiro(Decimal(reais))))


async def test_preco_com_desconto_liberado() -> None:
    """PRD 029: o cliente pede o preco de novo depois do desconto e o valor nao pode voltar ao
    cheio: a vista e parcela saem com o desconto ja dado."""
    amb = await _amb()
    estado = _com_desconto(_estado(tem_troca=False), 100)
    r = await amb.rodar("consultar_preco", PEDIDO, estado)
    assert not r.erro, r.conteudo
    esperado = await _negociado(amb, 100, 0)
    c = r.conteudo
    assert esperado.a_vista == Dinheiro(Decimal(4900))
    assert c["preco_pix"] == str(esperado.a_vista)
    assert c["parcelamento"]["parcelas"] == esperado.parcelas
    assert c["parcelamento"]["valor_parcela"] == str(esperado.valor_parcela)
    assert c["desconto_aplicado"] == str(Dinheiro(Decimal(100)))
    assert str(esperado.valor_parcela) in c["frase_reserva"]
    assert f"*{esperado.a_vista}*" in c["frase_reserva"]
    # spec 077: os valores ja saem com o desconto, sem dizer de quanto
    assert "desconto" not in c["frase_reserva"]
    assert str(Dinheiro(Decimal(100))) not in c["frase_reserva"]
    assert "R$ 5.000,00" not in c["frase_reserva"]
    # o preco de tabela (base do teto de desconto) segue o mesmo
    assert r.estado.preco_mostrado is not None
    assert r.estado.preco_mostrado["preco_pix"] == "5000.00"


async def test_preco_com_desconto_e_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _com_desconto(_estado(), 100))
    esperado = await _negociado(amb, 100, 1050)
    c = r.conteudo
    assert c["com_troca"]["pix"] == str(esperado.a_vista)
    assert c["com_troca"]["parcelas"]["valor_parcela"] == str(esperado.valor_parcela)
    assert c["sem_troca"]["pix"] == str(Dinheiro(Decimal(4900)))
    assert "desconto" not in c["frase_reserva"]


async def test_desconto_acima_do_teto_do_aparelho_e_limitado() -> None:
    """O liberado num aparelho mais caro so vale ate o teto deste (revisao do PR #410)."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _com_desconto(_estado(tem_troca=False), 900))
    esperado = await _negociado(amb, 100, 0)  # teto da loja demo: R$ 100
    assert r.conteudo["preco_pix"] == str(esperado.a_vista)


async def test_sem_desconto_liberado_nada_muda() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", PEDIDO, _estado(tem_troca=False))
    assert "desconto_aplicado" not in r.conteudo
    assert "desconto de" not in r.conteudo["frase_reserva"]
