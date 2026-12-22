"""`registrar_compra`: aviso da oportunidade unica (spec 015, T4, issue #300).

Caso real de 2026-12-07 (simulador, loja demo): o cliente disse "mes que vem" (compra em mais de
14 dias) e so na ficha de confirmacao apareceu "Desconto: R$ 100,00", sem aviso antes. A ferramenta
agora devolve o texto pronto do desconto (dias e valor da regra da loja) na hora em que a data
ativa a oportunidade, uma vez por conversa.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaPreco
from app.infra.seed_data.preco import PRECO
from tests.unit.application.agente.apoio_ferramentas import HOJE, Ambiente, criar_ambiente

VAZIO = EstadoAtendimento()


async def _amb(fala: str = "mês que vem", **regras: Any) -> Ambiente:
    amb = await criar_ambiente()
    if regras:
        await amb.casos.atualizar_preco(amb.loja_id, _preco(**regras))
    amb.ctx = replace(amb.ctx, fala_do_cliente=fala)
    return amb


def _preco(**mudancas: Any) -> EntradaPreco:
    return replace(PRECO, **mudancas)


def _em(dias: int) -> dict[str, Any]:
    return {"data_prevista": (HOJE + timedelta(days=dias)).isoformat()}


async def test_oportunidade_data_com_mais_de_14_dias_devolve_o_aviso() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_compra", _em(30), VAZIO)
    assert not r.erro, r.conteudo
    op = r.conteudo["desconto_oportunidade"]
    assert op["valor"] == "R$ 100,00"
    assert op["texto_pronto"] == (
        "Como a compra é pra daqui a mais de 2 semanas, você ganha uma condição especial, "
        "que já entra no valor final."
    )
    assert "texto_pronto" in r.conteudo["mensagem_desconto"]


async def test_oportunidade_data_com_menos_de_14_dias_nao_traz_nada() -> None:
    amb = await _amb()
    for dias in (0, 5, 14):
        r = await amb.rodar("registrar_compra", _em(dias), VAZIO)
        assert "desconto_oportunidade" not in r.conteudo, dias


async def test_oportunidade_desligada_na_loja_nao_traz_nada() -> None:
    amb = await _amb(oportunidade_ativa=False)
    r = await amb.rodar("registrar_compra", _em(30), VAZIO)
    assert "desconto_oportunidade" not in r.conteudo


async def test_oportunidade_usa_os_dias_e_o_valor_da_regra_da_loja() -> None:
    amb = await _amb(oportunidade_dias_minimos=30, oportunidade_valor=Decimal(250))
    r = await amb.rodar("registrar_compra", _em(31), VAZIO)
    aviso = r.conteudo["desconto_oportunidade"]
    assert "mais de 30 dias" in aviso["texto_pronto"] and aviso["valor"] == "R$ 250,00"
    assert "R$" not in aviso["texto_pronto"]
    r = await amb.rodar("registrar_compra", _em(30), VAZIO)
    assert "desconto_oportunidade" not in r.conteudo


async def test_oportunidade_uma_vez_por_conversa() -> None:
    amb = await _amb()
    primeiro = await amb.rodar("registrar_compra", _em(30), VAZIO)
    assert "desconto_oportunidade" in primeiro.conteudo
    # mesma data de novo (ex.: a IA registrou o pagamento depois): nao repete o aviso
    de_novo = await amb.rodar("registrar_compra", _em(30), primeiro.estado)
    assert "desconto_oportunidade" not in de_novo.conteudo
    # outra data que tambem ativa a oportunidade: o aviso ja foi dado
    outra = await amb.rodar("registrar_compra", _em(45), primeiro.estado)
    assert "desconto_oportunidade" not in outra.conteudo


async def test_oportunidade_sem_prova_da_data_nao_avisa() -> None:
    """Sem a prova da fala do cliente a data nao e gravada: nao ha o que avisar."""
    amb = await _amb(fala="quero o cinza")
    r = await amb.rodar("registrar_compra", _em(30), VAZIO)
    assert r.estado.ficha.data_prevista_compra is None
    assert "desconto_oportunidade" not in r.conteudo


async def test_oportunidade_sem_data_na_chamada_nao_traz_nada() -> None:
    amb = await _amb(fala="no pix")
    r = await amb.rodar("registrar_compra", {"tipo_pagamento": "pix"}, VAZIO)
    assert "desconto_oportunidade" not in r.conteudo
