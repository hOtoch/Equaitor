"""`consultar_estoque` e `confirmar_item` so gravam o que o cliente escolheu (spec 069, EQ-530).

Caso real de 2026-12-19: a IA recomendou o iPhone 16e 128GB branco novo e o iPhone 15 128GB preto
seminovo. O cliente so perguntou "qual dos 2 e melhor para tirar foto?" e a IA chamou
`consultar_estoque` e `confirmar_item` dos DOIS aparelhos: a opcao unica virou confirmacao
automatica (o `_disse_tudo` comparava a entrada da IA, nao a fala) e a ficha terminou com o
iPhone 15 seminovo preto confirmado.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.agente.ferramentas.prova_escolha import (
    MENSAGEM_ITEM_NAO_ESCOLHIDO,
    instrucao_nao_registrado,
)
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.escolha import Oferecido
from app.domain.estoque import Condicao
from app.domain.ficha import Ficha
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

SKU_16E = "IP16E-128-BRA"
SKU_15 = "IP15-128-PRE-SN"
ESTOQUE = [
    item(SKU_16E, "iPhone 16e", 128, "Branco", 3609),
    item(SKU_15, "iPhone 15", 128, "Preto", 3324, condicao=Condicao.SEMINOVO, bateria=90),
    item("IP16-128-AZU", "iPhone 16", 128, "Azul", 4830),
    item("IP16-128-PRE", "iPhone 16", 128, "Preto", 4830),
]
OFERECIDOS = (
    Oferecido(SKU_16E, "iPhone 16e", 128, Condicao.NOVO, "Branco", Decimal("3609.05"), 1),
    Oferecido(SKU_15, "iPhone 15", 128, Condicao.SEMINOVO, "Preto", Decimal("3324.05"), 2),
)
PERGUNTA = "qual dos 2 é melhor para tirar foto?"
ENTRADA_16E = {
    "modelo": "iPhone 16e",
    "capacidade": "128GB",
    "cor": "Branco",
    "condicao": "novo",
}
ENTRADA_15 = {
    "modelo": "iPhone 15",
    "capacidade": "128GB",
    "cor": "Preto",
    "condicao": "seminovo",
}


async def _ambiente() -> Ambiente:
    amb = await criar_ambiente(ESTOQUE)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in ESTOQUE
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


def _com_fala(amb: Ambiente, fala: str | None, rodada: str = "rodada-2") -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, fala_do_cliente=fala, rodada=rodada))


def _estado(ficha: Ficha | None = None) -> EstadoAtendimento:
    return EstadoAtendimento(
        ficha=ficha or Ficha.vazia(), oferecidos=tuple(o.para_dict() for o in OFERECIDOS)
    )


def _ficha_com(modelo: str, capacidade: int) -> Ficha:
    return Ficha.vazia().com_interesse(
        modelo=ModeloAparelho.de(modelo), capacidade=Capacidade(capacidade)
    )


def _conteudo(r: ResultadoFerramenta) -> dict[str, Any]:
    return dict(r.conteudo)


async def test_pergunta_nao_confirma_a_opcao_unica_nem_grava_o_modelo() -> None:
    amb = _com_fala(await _ambiente(), PERGUNTA)
    r = await amb.rodar("consultar_estoque", ENTRADA_16E, _estado())
    c = _conteudo(r)
    assert not r.erro, c
    assert c["confirmado"] is False
    assert c.get("sku_confirmado") is None
    interesse = r.estado.ficha.interesse
    assert interesse.modelo is None
    assert interesse.sku_estoque_confirmado is None
    assert interesse.cor is None
    assert "modelo" in c["nao_registrado"]
    # o mesmo texto do registrar_interesse (um so em prova_escolha)
    assert instrucao_nao_registrado(c["nao_registrado"]) in c["instrucao"]


async def test_pergunta_do_15_tambem_nao_grava_nada() -> None:
    amb = _com_fala(await _ambiente(), PERGUNTA)
    r = await amb.rodar("consultar_estoque", ENTRADA_15, _estado())
    assert r.estado.ficha.interesse.modelo is None
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert _conteudo(r)["confirmado"] is False


async def test_confirmar_item_dos_dois_aparelhos_e_recusado() -> None:
    amb = _com_fala(await _ambiente(), PERGUNTA)
    estado = _estado()
    for sku in (SKU_16E, SKU_15):
        r = await amb.rodar("confirmar_item", {"sku": sku}, estado)
        assert r.erro
        assert r.conteudo["recusa"] is True
        assert r.conteudo["erro"] == MENSAGEM_ITEM_NAO_ESCOLHIDO
        assert "pergunte" not in r.conteudo["erro"].lower()
        assert r.estado == estado  # estado intacto
        estado = r.estado
    assert estado.ficha.interesse.sku_estoque_confirmado is None
    assert estado.ficha.interesse.modelo is None


async def test_pode_ser_o_16e_confirma_o_16e_e_pede_a_cor() -> None:
    amb = _com_fala(await _ambiente(), "pode ser o iphone 16e")
    r = await amb.rodar("consultar_estoque", ENTRADA_16E, _estado())
    c = _conteudo(r)
    assert not r.erro, c
    assert c["confirmado"] is True
    assert c["sku_confirmado"] == SKU_16E
    assert "cor" in c["mensagem"]
    assert c["cor_unica"].lower() == "branco"
    assert r.estado.ficha.interesse.sku_estoque_confirmado == SKU_16E
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("iPhone 16e")
    assert "nao_registrado" not in c


async def test_pode_ser_o_16e_confirmar_item_confirma() -> None:
    amb = _com_fala(await _ambiente(), "pode ser o iphone 16e")
    r = await amb.rodar("confirmar_item", {"sku": SKU_16E}, _estado())
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.sku_estoque_confirmado == SKU_16E


async def test_quero_o_azul_com_modelo_e_capacidade_na_ficha_confirma() -> None:
    amb = _com_fala(await _ambiente(), "quero o azul")
    estado = _estado(_ficha_com("iPhone 16", 128))
    r = await amb.rodar("confirmar_item", {"sku": "IP16-128-AZU"}, estado)
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.sku_estoque_confirmado == "IP16-128-AZU"


async def test_cor_que_o_cliente_nao_disse_com_duas_cores_e_recusada() -> None:
    amb = _com_fala(await _ambiente(), "quero o iphone 16 de 128")
    estado = _estado(_ficha_com("iPhone 16", 128))
    r = await amb.rodar("confirmar_item", {"sku": "IP16-128-AZU"}, estado)
    assert r.erro
    assert r.conteudo["recusa"] is True
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_aceite_da_oferta_unica_continua_confirmando() -> None:
    amb = await _ambiente()
    oferta = await _com_fala(amb, "tem o 16e?", "rodada-2").rodar(
        "consultar_estoque", ENTRADA_16E, _estado()
    )
    assert _conteudo(oferta)["etapa"] == "opcao_unica"
    # o "pode ser" so vale como aceite (sem citar o modelo): a LLM consulta de novo
    r = await _com_fala(amb, "pode ser", "rodada-3").rodar(
        "consultar_estoque", {"modelo": "iPhone 16e"}, oferta.estado
    )
    assert r.estado.ficha.interesse.sku_estoque_confirmado == SKU_16E
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("iPhone 16e")
    r2 = await _com_fala(amb, "pode ser", "rodada-3").rodar(
        "confirmar_item", {"sku": SKU_16E}, oferta.estado
    )
    assert not r2.erro, r2.conteudo
    assert r2.estado.ficha.interesse.sku_estoque_confirmado == SKU_16E


async def test_tanto_faz_da_ia_sem_a_fala_nao_vale() -> None:
    """A IA manda sem_preferencia=['cor'] mas o cliente so perguntou: nada vira "tanto faz"."""
    amb = _com_fala(await _ambiente(), "qual é o melhor, o 16 ou o 16e?")
    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": "iPhone 16", "capacidade": "128GB", "sem_preferencia": ["cor"]},
        _estado(),
    )
    assert not r.estado.ficha.interesse.sem_preferencia
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None
    assert "cor" in _conteudo(r)["nao_registrado"]


async def test_tanto_faz_da_fala_vale() -> None:
    amb = _com_fala(await _ambiente(), "iphone 16 de 128, tanto faz a cor")
    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": "iPhone 16", "capacidade": "128GB", "sem_preferencia": ["cor"]},
        _estado(),
    )
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("iPhone 16")
    assert r.estado.ficha.interesse.capacidade == Capacidade(128)
    assert r.estado.ficha.interesse.sem_preferencia


async def test_sem_fala_o_comportamento_de_hoje() -> None:
    amb = _com_fala(await _ambiente(), None)
    r = await amb.rodar("consultar_estoque", ENTRADA_16E, _estado())
    c = _conteudo(r)
    assert c["confirmado"] is True
    assert r.estado.ficha.interesse.sku_estoque_confirmado == SKU_16E
    assert "nao_registrado" not in c
    r2 = await amb.rodar("confirmar_item", {"sku": SKU_15}, _estado())
    assert not r2.erro
    assert r2.estado.ficha.interesse.sku_estoque_confirmado == SKU_15
