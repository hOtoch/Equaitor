"""Capacidade pelo uso e opcao padrao nas ferramentas (spec 066, EQ-515).

Decisao do dono (2026-12-19): fotos, videos e jogos deduzem 256GB (dizendo o que assumiu); o
"tanto faz" assume a opcao mais em conta; a escolha do cliente depois substitui a assumida.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import estoque, preco
from app.domain.estoque import Condicao
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

SEMI = Condicao.SEMINOVO
ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4299, 3),
    item("IP16-256-PRETO", "iPhone 16", 256, "Preto", 4999, 2),
    item("IP16-256-AZUL", "iPhone 16", 256, "Azul", 4899, 4),
    item("IP16-512-PRETO", "iPhone 16", 512, "Preto", 5999, 1),
    # iPhone 15: so 128 e 512
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 3799, 2),
    item("IP15-512-PRETO", "iPhone 15", 512, "Preto", 4799, 2),
    # iPhone 14: so 64 e 128
    item("IP14-64-PRETO", "iPhone 14", 64, "Preto", 2999, 2),
    item("IP14-128-PRETO", "iPhone 14", 128, "Preto", 3299, 2),
    # iPhone 13 128GB: novo e seminovo, cores com precos diferentes
    item("IP13-128-NOVO-PRETO", "iPhone 13", 128, "Preto", 3500, 3),
    item("IP13-128-NOVO-ROSA", "iPhone 13", 128, "Rosa", 3400, 2),
    item("IP13-128-SEMI", "iPhone 13", 128, "Azul", 2900, 1, SEMI, 88),
]
DATA = date(2026, 12, 12)


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS)


def _estado(
    uso: str | None = None, modelo: str | None = None, **interesse: Any
) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha.com(data_prevista_compra=DATA, uso=uso)
    if modelo is not None:
        ficha = ficha.com_interesse(modelo=ModeloAparelho.de(modelo), **interesse)
    return EstadoAtendimento(ficha=ficha)


async def _consultar(amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento) -> Any:
    r = await estoque.FERRAMENTAS[0].handler(entrada, estado, amb.ctx)
    return r


async def _preco(amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento) -> Any:
    return await preco.FERRAMENTAS[0].handler(entrada, estado, amb.ctx)


def _por_campo(conteudo: dict[str, Any], campo: str) -> dict[str, Any]:
    return next(a for a in conteudo["assumida"] if a["campo"] == campo)


# --- consultar_estoque -------------------------------------------------------------------------


async def test_estoque_uso_fotos_assume_256_grava_na_ficha_e_segue_para_as_cores() -> None:
    amb = await _amb()
    r = await _consultar(amb, {"modelo": "iPhone 16"}, _estado("fotos e vídeos"))
    c = r.conteudo
    assert _por_campo(c, "capacidade") == {
        "campo": "capacidade",
        "escolhida": "256GB",
        "motivo": "uso",
    }
    assert c.get("etapa") != "capacidades"
    assert r.estado.ficha.interesse.capacidade == Capacidade(256)
    assert c["etapa"] == "cores"  # a consulta seguiu: so ha as cores do 256GB


async def test_estoque_uso_jogos_tambem_assume_256() -> None:
    amb = await _amb()
    r = await _consultar(amb, {"modelo": "iPhone 16"}, _estado("jogar"))
    assert _por_campo(r.conteudo, "capacidade")["escolhida"] == "256GB"


async def test_estoque_sem_256_assume_a_menor_acima_e_sem_nenhuma_a_maior() -> None:
    amb = await _amb()
    r15 = await _consultar(amb, {"modelo": "iPhone 15"}, _estado("fotos"))
    assert r15.estado.ficha.interesse.capacidade == Capacidade(512)
    r14 = await _consultar(amb, {"modelo": "iPhone 14"}, _estado("fotos"))
    assert r14.estado.ficha.interesse.capacidade == Capacidade(128)
    assert _por_campo(r14.conteudo, "capacidade")["motivo"] == "uso"


async def test_estoque_trabalho_presente_ou_sem_uso_nao_deduzem_a_capacidade() -> None:
    amb = await _amb()
    for uso in ("trabalho", "presente", None):
        r = await _consultar(amb, {"modelo": "iPhone 16"}, _estado(uso))
        assert r.conteudo["etapa"] == "capacidades", uso
        assert "assumida" not in r.conteudo, uso
        assert r.estado.ficha.interesse.capacidade is None, uso


async def test_estoque_capacidade_do_cliente_vence_a_do_uso() -> None:
    amb = await _amb()
    r = await _consultar(amb, {"modelo": "iPhone 16", "capacidade": "128GB"}, _estado("fotos"))
    assert "assumida" not in r.conteudo
    assert r.estado.ficha.interesse.capacidade == Capacidade(128)


async def test_estoque_escolha_posterior_substitui_a_capacidade_assumida() -> None:
    amb = await _amb()
    r1 = await _consultar(amb, {"modelo": "iPhone 16"}, _estado("fotos"))
    assert r1.estado.ficha.interesse.capacidade == Capacidade(256)
    r2 = await _consultar(amb, {"modelo": "iPhone 16", "capacidade": "512GB"}, r1.estado)
    assert r2.estado.ficha.interesse.capacidade == Capacidade(512)
    assert "assumida" not in r2.conteudo


async def test_estoque_tanto_faz_na_capacidade_sem_uso_e_a_menor() -> None:
    amb = await _amb()
    r = await _consultar(amb, {"modelo": "iPhone 16", "sem_preferencia": ["capacidade"]}, _estado())
    assert _por_campo(r.conteudo, "capacidade") == {
        "campo": "capacidade",
        "escolhida": "128GB",
        "motivo": "sem_preferencia",
    }


async def test_estoque_tanto_faz_na_capacidade_com_uso_fotos_e_256() -> None:
    amb = await _amb()
    r = await _consultar(
        amb, {"modelo": "iPhone 16", "sem_preferencia": ["capacidade"]}, _estado("fotos")
    )
    assert _por_campo(r.conteudo, "capacidade")["escolhida"] == "256GB"
    assert _por_campo(r.conteudo, "capacidade")["motivo"] == "sem_preferencia"


async def test_estoque_tanto_faz_na_condicao_assume_a_de_menor_preco() -> None:
    amb = await _amb()
    r = await _consultar(
        amb,
        {"modelo": "iPhone 13", "capacidade": "128GB", "sem_preferencia": ["condicao"]},
        _estado(),
    )
    assert _por_campo(r.conteudo, "condicao") == {
        "campo": "condicao",
        "escolhida": "seminovo",
        "outra": "novo",
        "motivo": "sem_preferencia",
    }


async def test_estoque_tanto_faz_na_cor_assume_a_de_menor_preco() -> None:
    amb = await _amb()
    r = await _consultar(
        amb,
        {
            "modelo": "iPhone 13",
            "capacidade": "128GB",
            "condicao": "novo",
            "sem_preferencia": ["cor"],
        },
        _estado(),
    )
    assert _por_campo(r.conteudo, "cor") == {
        "campo": "cor",
        "escolhida": "rosa",
        "motivo": "sem_preferencia",
    }


# --- consultar_preco ---------------------------------------------------------------------------


async def test_preco_uso_fotos_assume_256_com_motivo_uso_e_grava_na_ficha() -> None:
    amb = await _amb()
    estado = _estado("fotos", "iPhone 16", condicao=Condicao.NOVO, cor="Preto")
    r = await _preco(amb, {"modelo": "iPhone 16", "condicao": "novo"}, estado)
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["sku"] == "IP16-256-PRETO"
    assert _por_campo(r.conteudo, "capacidade") == {
        "campo": "capacidade",
        "escolhida": "256GB",
        "motivo": "uso",
    }
    assert "mais cara" not in r.conteudo["frase_reserva"]
    assert r.estado.ficha.interesse.capacidade == Capacidade(256)


async def test_preco_sem_uso_decisivo_continua_pedindo_a_capacidade() -> None:
    amb = await _amb()
    estado = _estado("trabalho", "iPhone 16", condicao=Condicao.NOVO)
    r = await _preco(amb, {"modelo": "iPhone 16", "condicao": "novo"}, estado)
    assert r.conteudo["status"] == "bloqueado"


async def test_preco_tanto_faz_na_condicao_assume_o_seminovo_mais_em_conta() -> None:
    amb = await _amb()
    estado = _estado(None, "iPhone 13", sem_preferencia=frozenset({CampoPreferencia.CONDICAO}))
    r = await _preco(amb, {"modelo": "iPhone 13", "capacidade": "128GB"}, estado)
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["sku"] == "IP13-128-SEMI"
    assert _por_campo(r.conteudo, "condicao")["motivo"] == "sem_preferencia"
    assert "mais cara" not in r.conteudo["frase_reserva"]
