"""`consultar_estoque` com uma condicao que nao existe nao apaga o que o cliente escolheu (071)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade, ModeloAparelho

from .apoio_ferramentas import Ambiente, criar_ambiente, item, na_rodada

# iPhone 17 so lacrado: 256GB e 512GB em preto ("Black" no cadastro), nenhum seminovo
ITENS_17 = [
    item("IP17-256-PRE", "iPhone 17", 256, "Black", 5984, qtd=6),
    item("IP17-512-PRE", "iPhone 17", 512, "Black", 7500, qtd=3),
]
# iPhone 15 com novo e seminovo, para a escolha de uma condicao que existe
ITENS_15 = [
    item("N15-128-BLACK", "iPhone 15", 128, "Black", 4199),
    item("S15-128-BLACK", "iPhone 15", 128, "Black", 3300, condicao=Condicao.SEMINOVO, bateria=90),
]


def _estado(modelo: str, **interesse: Any) -> EstadoAtendimento:
    base = EstadoAtendimento()
    ficha = base.ficha.com_interesse(modelo=ModeloAparelho.de(modelo), **interesse)
    return replace(base, ficha=ficha)


async def _consultar(
    amb: Ambiente, estado: EstadoAtendimento, fala: str, **entrada: Any
) -> ResultadoFerramenta:
    r = await na_rodada(amb, "rodada-5", fala).rodar("consultar_estoque", entrada, estado)
    assert not r.erro, r.conteudo
    return r


async def test_seminovo_que_nao_existe_mantem_a_escolha_caso_2026_12_21() -> None:
    """Caso de 2026-12-21 (turno 5): ficha com o iPhone 17 256GB preto lacrado confirmado; o
    cliente perguntou "voces nao tem o 17 seminovo?" e a IA consultou com condicao seminovo.
    Nao ha seminovo, e a ficha perdeu capacidade, cor e SKU (o objetivo pediu tudo de novo)."""
    amb = await criar_ambiente(ITENS_17)
    estado = _estado(
        "iPhone 17",
        capacidade=Capacidade(256),
        cor="Black",
        sku_estoque_confirmado="IP17-256-PRE",
    )
    r = await _consultar(
        amb,
        estado,
        "voces nao tem o 17 seminovo?",
        modelo="iPhone 17",
        capacidade="256GB",
        cor="preto",
        condicao="seminovo",
    )
    assert "Não há seminovo" in r.conteudo["mensagem"]
    assert r.conteudo["etapa"] == "capacidades"
    interesse = r.estado.ficha.interesse
    assert interesse.capacidade == Capacidade(256)
    assert interesse.cor == "Black"
    assert interesse.sku_estoque_confirmado == "IP17-256-PRE"


async def test_seminovo_que_nao_existe_mantem_so_a_capacidade_escolhida() -> None:
    amb = await criar_ambiente(ITENS_17)
    estado = _estado("iPhone 17", capacidade=Capacidade(256))
    r = await _consultar(
        amb,
        estado,
        "voces nao tem o 17 seminovo?",
        modelo="iPhone 17",
        capacidade="256GB",
        condicao="seminovo",
    )
    assert "Não há seminovo" in r.conteudo["mensagem"]
    assert r.estado.ficha.interesse.capacidade == Capacidade(256)
    assert r.estado.ficha.interesse.cor is None


async def test_condicao_que_existe_e_o_cliente_escolhe_grava_a_nova_escolha() -> None:
    amb = await criar_ambiente(ITENS_15)
    estado = _estado("iPhone 15", capacidade=Capacidade(128), cor="Black")
    r = await _consultar(
        amb,
        estado,
        "quero o seminovo",
        modelo="iPhone 15",
        capacidade="128GB",
        cor="preto",
        condicao="seminovo",
    )
    assert "Não há" not in str(r.conteudo.get("mensagem", ""))
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO


async def test_seminovo_que_nao_existe_na_abertura_grava_o_modelo_pedido() -> None:
    """Revisao 1 do PR 509: "voces tem o iPhone 17 seminovo?" com a ficha vazia e so o lacrado
    no estoque. A ficha de antes nao tinha nada escolhido, entao o modelo que o cliente acabou de
    pedir entra (como na main); so a condicao que nao existe fica de fora."""
    amb = await criar_ambiente(ITENS_17)
    r = await _consultar(
        amb,
        EstadoAtendimento(),
        "voces tem o iphone 17 seminovo?",
        modelo="iPhone 17",
        condicao="seminovo",
    )
    assert "Não há seminovo" in r.conteudo["mensagem"]
    interesse = r.estado.ficha.interesse
    assert interesse.modelo == ModeloAparelho.de("iPhone 17")
    assert interesse.condicao is None
    assert interesse.sku_estoque_confirmado is None


async def test_outro_modelo_sem_a_condicao_mantem_o_confirmado() -> None:
    """Revisao do PR 509 (EQ-551): o 17 256GB Black esta confirmado e o cliente pergunta "e o 15
    seminovo, tem?" sem seminovo do 15. Pergunta sobre outro modelo nao e escolha: a ficha fica
    no 17 com o SKU confirmado, e a consulta nao confirma nada (`confirmado` False)."""
    amb = await criar_ambiente([*ITENS_17, item("N15-128-BLACK", "iPhone 15", 128, "Black", 4199)])
    estado = _estado(
        "iPhone 17",
        capacidade=Capacidade(256),
        cor="Black",
        sku_estoque_confirmado="IP17-256-PRE",
    )
    r = await _consultar(
        amb, estado, "e o 15 seminovo, tem?", modelo="iPhone 15", condicao="seminovo"
    )
    assert "Não há seminovo" in r.conteudo["mensagem"]
    assert r.conteudo["confirmado"] is False
    interesse = r.estado.ficha.interesse
    assert interesse.modelo == ModeloAparelho.de("iPhone 17")
    assert interesse.capacidade == Capacidade(256)
    assert interesse.cor == "Black"
    assert interesse.sku_estoque_confirmado == "IP17-256-PRE"


async def test_outro_modelo_sem_a_condicao_mantem_a_ficha_em_outro_aparelho() -> None:
    """EQ-555: com o iPhone 16 escolhido (sem confirmar), "tem o 17 seminovo?" sem seminovo do 17
    deixa a ficha no 16 como estava."""
    amb = await criar_ambiente([*ITENS_17, item("N16-128-BLACK", "iPhone 16", 128, "Black", 5000)])
    estado = _estado("iPhone 16", capacidade=Capacidade(128), cor="Black")
    r = await _consultar(amb, estado, "tem o 17 seminovo?", modelo="iPhone 17", condicao="seminovo")
    assert "Não há seminovo" in r.conteudo["mensagem"]
    assert r.conteudo["confirmado"] is False
    interesse = r.estado.ficha.interesse
    assert interesse.modelo == ModeloAparelho.de("iPhone 16")
    assert interesse.capacidade == Capacidade(128)
    assert interesse.cor == "Black"
    assert interesse.sku_estoque_confirmado is None
