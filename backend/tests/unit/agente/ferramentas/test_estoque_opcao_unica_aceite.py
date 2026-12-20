"""Aceite curto da opcao unica oferecida no turno anterior (regressao, PR #501).

Caso real do dono (2026-12-19, avaliacao local da spec 063): "tem iphone 15 pro max?". O estoque
tinha uma unica opcao (256GB Blue Titanium, seminovo, bateria 87%) e a IA ofereceu: "No momento,
so tenho o iPhone 15 Pro Max de 256GB ... Serve para voce?". O cliente respondeu "pode ser". A LLM
leu como "tanto faz a capacidade": chamou `registrar_interesse` e `consultar_estoque` com
`sem_preferencia: ["capacidade"]`, sem `confirmar_item`. A consulta devolveu a mesma oferta e a IA
repetiu: "Como voce nao tem preferencia de capacidade, no momento so tenho...". O certo: o aceite
("pode ser", "sim", "serve") a opcao oferecida numa rodada anterior confirma o item.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import estoque
from app.application.agente.ferramentas._comum import _Saida
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao
from app.domain.proximo_passo import Passo
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

SKU = "IP15PM-256-AZU-SN"
ESTOQUE_DO_CASO = [
    item(
        SKU, "iPhone 15 Pro Max", 256, "Blue Titanium", 5990, condicao=Condicao.SEMINOVO, bateria=87
    )
]
SO_O_MODELO = {"modelo": "iPhone 15 Pro Max", "capacidade": None, "cor": None}
# a entrada real da LLM no turno do "pode ser"
ENTRADA_DO_ACEITE = {**SO_O_MODELO, "sem_preferencia": ["capacidade"]}


async def _ambiente() -> Ambiente:
    amb = await criar_ambiente(ESTOQUE_DO_CASO)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in ESTOQUE_DO_CASO
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


async def _consultar(
    amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento, rodada: str, fala: str
) -> _Saida:
    f = next(f for f in estoque.FERRAMENTAS if f.definicao.nome == "consultar_estoque")
    return await f.handler(entrada, estado, replace(amb.ctx, rodada=rodada, fala_do_cliente=fala))


async def _oferta(amb: Ambiente) -> _Saida:
    saida = await _consultar(
        amb, SO_O_MODELO, EstadoAtendimento(), "rodada-2", "tem iphone 15 pro max?"
    )
    assert saida.conteudo["etapa"] == "opcao_unica"
    return saida


async def test_caso_real_2026_12_19_pode_ser_confirma_a_oferta() -> None:
    amb = await _ambiente()
    oferta = await _oferta(amb)
    saida = await _consultar(amb, ENTRADA_DO_ACEITE, oferta.estado, "rodada-3", "pode ser")
    c = saida.conteudo
    assert c["confirmado"] is True
    assert c.get("etapa") != "opcao_unica"
    assert "Ofereça" not in c["mensagem"]
    assert "aceitou" in c["mensagem"]
    assert saida.estado.ficha.interesse.sku_estoque_confirmado == SKU
    assert saida.passo is None or saida.passo.passo is not Passo.ACEITA_OPCAO_UNICA


async def test_serve_tambem_e_aceite() -> None:
    amb = await _ambiente()
    oferta = await _oferta(amb)
    saida = await _consultar(amb, SO_O_MODELO, oferta.estado, "rodada-3", "serve sim")
    assert saida.estado.ficha.interesse.sku_estoque_confirmado == SKU


async def test_pergunta_nao_e_aceite() -> None:
    amb = await _ambiente()
    oferta = await _oferta(amb)
    saida = await _consultar(amb, SO_O_MODELO, oferta.estado, "rodada-3", "tem em outra cor?")
    assert saida.conteudo["etapa"] == "opcao_unica"
    assert saida.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_aceite_na_mesma_rodada_da_oferta_nao_vale() -> None:
    """O "sim" que veio antes de a oferta sair nao respondeu a ela."""
    amb = await _ambiente()
    oferta = await _oferta(amb)
    saida = await _consultar(amb, SO_O_MODELO, oferta.estado, "rodada-2", "pode ser")
    assert saida.conteudo["etapa"] == "opcao_unica"
    assert saida.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_sem_oferta_anterior_o_sim_nao_confirma() -> None:
    amb = await _ambiente()
    saida = await _consultar(amb, SO_O_MODELO, EstadoAtendimento(), "rodada-3", "sim")
    assert saida.conteudo["etapa"] == "opcao_unica"
    assert saida.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_oferta_sobrevive_ao_estado_salvo() -> None:
    amb = await _ambiente()
    oferta = await _oferta(amb)
    salvo = EstadoAtendimento.de_dict(oferta.estado.para_dict())
    saida = await _consultar(amb, ENTRADA_DO_ACEITE, salvo, "rodada-3", "pode ser")
    assert saida.estado.ficha.interesse.sku_estoque_confirmado == SKU
