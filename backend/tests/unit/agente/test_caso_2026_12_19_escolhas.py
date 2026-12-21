"""Regressao da conversa do simulador de 2026-12-19 (~20:42, local): escolhas que o cliente nao fez
(spec 069, EQ-520/EQ-531, CLAUDE.md 1.8).

O que aconteceu: o cliente pediu um celular "na faixa de 4 mil" e a IA recomendou o iPhone 16e 128GB
branco novo e o iPhone 15 128GB preto seminovo. Depois:
- "qual dos 2 e melhor para tirar foto?" (so uma pergunta): a IA chamou `registrar_interesse`,
  `consultar_estoque` e `confirmar_item` dos DOIS aparelhos, e a ficha terminou com o iPhone 15
  seminovo preto confirmado;
- "pode ser o iphone 16 entao" (o cliente quis dizer o 16e): a IA gravou o iPhone 16, bem mais caro
  e acima do orcamento;
- "quais tem disponivel?" (pergunta da cor): a IA mandou `sem_preferencia=["cor"]` e a ficha ganhou
  um "tanto faz" que ele nunca disse.

Aqui os turnos sao refeitos com a fala do cliente e as chamadas de ferramenta que a IA fez (as do
rastro do turno), anonimizados (nome ficticio). A ficha nunca pode ficar com o iPhone 15 preto nem
com o iPhone 16, e o 16e branco so e confirmado quando o cliente o escolhe ("pode ser o iphone
16e"). O preco do iPhone 16 na recusa e o Pix (tabela com 5% de desconto), o que o cliente ve.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao
from app.domain.pagamento import DescontoPixPercentual
from app.domain.valores import ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

SKU_16E = "IP16E-128-BRA"
SKU_15 = "IP15-128-PRE-SN"
M16E = ModeloAparelho.de("iPhone 16e")
M15 = ModeloAparelho.de("iPhone 15")
M16 = ModeloAparelho.de("iPhone 16")

# Precos de tabela; o Pix (tabela com 5% de desconto) fica em R$ 3.609,05 (16e), R$ 3.324,05 (15) e
# R$ 4.654,05 (16, acima dos R$ 4.000 do cliente).
ESTOQUE = [
    item("IP16-128-PRE", "iPhone 16", 128, "Preto", 4899),
    item("IP16-128-ROS", "iPhone 16", 128, "Rosa", 4899),
    item(SKU_16E, "iPhone 16e", 128, "Branco", 3799),
    item(SKU_15, "iPhone 15", 128, "Preto", 3499, condicao=Condicao.SEMINOVO, bateria=90),
]

PEDIDO = "boa noite, to procurando um celular na faixa de 4 mil reais, o que me sugere?"
NOME = "Marcos"
INTERESSE_16E = {
    "modelo": "iPhone 16e",
    "capacidade": "128GB",
    "cor": "Branco",
    "condicao": "novo",
}
BUSCA_16E = {
    "modelo": "iPhone 16e",
    "capacidade": "128GB",
    "cor": "Branco",
    "condicao": "novo",
}
BUSCA_15 = {
    "modelo": "iPhone 15",
    "capacidade": "128GB",
    "cor": "Preto",
    "condicao": "seminovo",
}


async def _ambiente() -> Ambiente:
    """A loja do caso: preco de tabela no estoque e 5% de desconto no Pix."""
    amb = await criar_ambiente(ESTOQUE)
    config = await amb.casos.obter_preco(amb.loja_id)
    assert config is not None
    regras = replace(config.regras, desconto_pix=DescontoPixPercentual(Decimal(5)))
    await amb.casos.config.salvar_config_preco(amb.loja_id, replace(config, regras=regras))
    return amb


def _rodada(amb: Ambiente, n: int, *falas: str) -> Ambiente:
    """O turno `n`: a fala do cliente (o pedido antes do nome entra junto, como no processar)."""
    return replace(
        amb, ctx=replace(amb.ctx, rodada=f"rodada-{n}", fala_do_cliente="\n".join(falas))
    )


def _confirmados(estado: EstadoAtendimento) -> tuple[str | None, ModeloAparelho | None]:
    i = estado.ficha.interesse
    return i.sku_estoque_confirmado, i.modelo


def _sem_erro(resultados: list[ResultadoFerramenta], *nomes: str) -> None:
    for nome, r in zip(nomes, resultados, strict=True):
        assert not r.erro, (nome, r.conteudo)


async def test_conversa_de_2026_12_19_nao_grava_escolha_que_o_cliente_nao_fez() -> None:
    amb = await _ambiente()
    estado = EstadoAtendimento()

    # Turno 2: o pedido veio antes do nome; a fala deste turno e o nome. A IA recomenda.
    t2 = _rodada(amb, 2, PEDIDO, NOME)
    estado, rs = await t2.seq(estado, ("recomendar_aparelho", {"orcamento_max": "4 mil reais"}))
    _sem_erro(rs, "recomendar_aparelho")
    assert {o["sku"] for o in estado.oferecidos} == {SKU_16E, SKU_15}
    assert estado.ficha.orcamento_max is not None
    assert _confirmados(estado) == (None, None)

    # Turno 3: so uma pergunta. Nada de aparelho na ficha, nada confirmado (nem o 16e, nem o 15).
    t3 = _rodada(amb, 3, "qual dos 2 é melhor para tirar foto?")
    estado, rs = await t3.seq(
        estado,
        (
            "registrar_interesse",
            {**INTERESSE_16E, "uso": "tirar foto", "orcamento_max": "4 mil reais"},
        ),
        ("consultar_estoque", BUSCA_16E),
        ("confirmar_item", {"sku": SKU_16E}),
        ("enviar_foto", {"sku": SKU_16E}),
        ("consultar_estoque", BUSCA_15),
        ("confirmar_item", {"sku": SKU_15}),
    )
    interesse = estado.ficha.interesse
    assert interesse.modelo is None
    assert interesse.condicao is None
    assert interesse.cor is None
    assert interesse.capacidade is None
    assert interesse.sku_estoque_confirmado is None
    assert not interesse.sem_preferencia
    # o que ele disse mesmo (orcamento e uso) fica gravado
    assert estado.ficha.uso == "tirar foto"
    assert estado.ficha.orcamento_max is not None
    # a recusa do confirmar_item e uma recusa de negocio, nao falha da ferramenta
    assert rs[2].erro and rs[5].erro

    # Turno 4: "pode ser o iphone 16 entao" (o 16e estava na lista): o 16 nao entra na ficha; a IA
    # recebe a recusa com os dois precos.
    t4 = _rodada(amb, 4, "pode ser o iphone 16 entao")
    estado_antes = estado
    estado, rs = await t4.seq(
        estado,
        (
            "registrar_interesse",
            {"modelo": "iPhone 16", "uso": "tirar foto", "orcamento_max": "4 mil reais"},
        ),
    )
    assert rs[0].erro
    assert rs[0].conteudo.get("recusa") is True
    mensagem = str(rs[0].conteudo["erro"])
    assert "R$ 3.609,05" in mensagem
    assert "R$ 4.654,05" in mensagem
    assert estado == estado_antes
    assert estado.ficha.interesse.modelo != M16

    # Turno 5 ("256gb"): sem chamada de ferramenta que grave nada no rastro; so a fala.

    # Turno 6: "quais tem disponivel?" e pergunta. A IA manda capacidade e "tanto faz" da cor, mas
    # a fala nao diz nenhum dos dois: nada de "tanto faz", e o iPhone 16 continua fora da ficha.
    t6 = _rodada(amb, 6, "quais tem disponivel?")
    estado, rs = await t6.seq(
        estado,
        (
            "registrar_interesse",
            {"modelo": "iPhone 16", "capacidade": "256GB", "sem_preferencia": ["cor"]},
        ),
    )
    assert not estado.ficha.interesse.sem_preferencia
    assert estado.ficha.interesse.modelo not in (M16, M15)
    assert estado.ficha.interesse.sku_estoque_confirmado is None

    # Turno 7: "pode ser o iphone 16e": agora sim, o 16e branco novo e confirmado.
    t7 = _rodada(amb, 7, "pode ser o iphone 16e")
    estado, rs = await t7.seq(
        estado,
        ("registrar_interesse", INTERESSE_16E),
        ("consultar_estoque", BUSCA_16E),
    )
    _sem_erro(rs, "registrar_interesse", "consultar_estoque")
    sku, modelo = _confirmados(estado)
    assert sku == SKU_16E
    assert modelo == M16E
    assert estado.ficha.interesse.cor is not None
    assert estado.ficha.interesse.cor.lower() == "branco"
    assert estado.ficha.interesse.condicao is Condicao.NOVO
    assert estado.ficha.interesse.modelo != M15
    assert estado.ficha.interesse.modelo != M16


async def test_o_16e_so_e_confirmado_no_turno_em_que_o_cliente_o_escolhe() -> None:
    """Conferencia por turno: nenhum turno antes do 7 deixa sku confirmado na ficha."""
    amb = await _ambiente()
    estado = EstadoAtendimento()
    estado, _ = await _rodada(amb, 2, PEDIDO, NOME).seq(
        estado, ("recomendar_aparelho", {"orcamento_max": "4 mil reais"})
    )

    turnos: list[tuple[str, list[tuple[str, dict[str, Any]]]]] = [
        (
            "qual dos 2 é melhor para tirar foto?",
            [
                ("registrar_interesse", INTERESSE_16E),
                ("consultar_estoque", BUSCA_16E),
                ("confirmar_item", {"sku": SKU_16E}),
                ("consultar_estoque", BUSCA_15),
                ("confirmar_item", {"sku": SKU_15}),
            ],
        ),
        (
            "pode ser o iphone 16 entao",
            [("registrar_interesse", {"modelo": "iPhone 16"})],
        ),
        (
            "quais tem disponivel?",
            [
                (
                    "registrar_interesse",
                    {"modelo": "iPhone 16", "capacidade": "256GB", "sem_preferencia": ["cor"]},
                )
            ],
        ),
    ]
    for n, (fala, chamadas) in enumerate(turnos, start=3):
        estado, _ = await _rodada(amb, n, fala).seq(estado, *chamadas)
        assert _confirmados(estado) == (None, None), fala

    estado, _ = await _rodada(amb, 7, "pode ser o iphone 16e").seq(
        estado, ("consultar_estoque", BUSCA_16E)
    )
    assert _confirmados(estado) == (SKU_16E, M16E)
