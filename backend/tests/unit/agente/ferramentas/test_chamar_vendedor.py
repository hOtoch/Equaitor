"""`chamar_vendedor`: so transfere com um dos motivos permitidos, cada um conferido pelo codigo.
O `fora_de_celular` (spec 080) esta em `test_fora_de_celular.py`."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, na_rodada

VAZIO = EstadoAtendimento()
ACORDO = {"fechado_em": "2026-11-20T15:00:00"}


async def _amb(fala: str | None) -> Ambiente:
    return na_rodada(await criar_ambiente(), "rodada-1", fala)


async def _chamar(amb: Ambiente, motivo: str, estado: EstadoAtendimento = VAZIO) -> Any:
    return await amb.rodar("chamar_vendedor", {"motivo": motivo}, estado)


def test_esquema_do_motivo_e_um_enum_fechado() -> None:
    from app.application.agente.ferramentas import CatalogoFerramentas

    definicao = next(d for d in CatalogoFerramentas().definicoes() if d.nome == "chamar_vendedor")
    assert definicao.esquema_json["properties"]["motivo"]["enum"] == [
        "pedido_do_cliente",
        "pos_venda",
        "avaliacao_na_loja",
        "acordo_fechado",
        "fora_de_celular",
    ]


@pytest.mark.parametrize(
    "motivo",
    ["cliente perguntou de garantia", "assunto fora do escopo", "brinde", "negociacao", "xingou"],
)
async def test_motivo_livre_recusado(motivo: str) -> None:
    r = await _chamar(await _amb("quero falar com um atendente"), motivo)
    assert r.erro
    assert not r.estado.handoff_solicitado
    assert "pedido_do_cliente" in r.conteudo["erro"]  # lista os motivos validos


async def test_pedido_sem_evidencia_recusado() -> None:
    r = await _chamar(await _amb("quanto custa o iphone 16?"), "pedido_do_cliente")
    assert r.erro and r.conteudo["recusa"] is True
    assert not r.estado.handoff_solicitado


async def test_pedido_com_evidencia_transfere() -> None:
    r = await _chamar(await _amb("quero falar com um atendente"), "pedido_do_cliente")
    assert not r.erro
    assert r.estado.handoff_solicitado
    assert r.estado.motivo_handoff == "pedido_do_cliente"


async def test_pos_venda_com_evidencia() -> None:
    r = await _chamar(await _amb("o que comprei aí parou de carregar"), "pos_venda")
    assert not r.erro
    assert r.estado.handoff_solicitado and r.estado.motivo_handoff == "pos_venda"


async def test_pos_venda_sem_evidencia_recusado() -> None:
    r = await _chamar(await _amb("quanto custa?"), "pos_venda")
    assert r.erro and not r.estado.handoff_solicitado


async def test_avaliacao_na_loja_exige_o_usado_marcado() -> None:
    amb = await _amb("tenho um iphone quebrado")
    sem = await _chamar(amb, "avaliacao_na_loja")
    assert sem.erro and not sem.estado.handoff_solicitado
    marcado = replace(VAZIO, ficha=VAZIO.ficha.com_usado(avaliacao_na_loja=True))
    com = await _chamar(amb, "avaliacao_na_loja", marcado)
    assert not com.erro
    assert com.estado.handoff_solicitado and com.estado.motivo_handoff == "avaliacao_na_loja"


async def test_acordo_fechado_sem_acordo_e_recusado() -> None:
    r = await _chamar(await _amb("pode fechar"), "acordo_fechado")
    assert r.erro and not r.estado.handoff_solicitado


async def test_acordo_fechado_avisa_sem_marcar_transferencia() -> None:
    estado = replace(VAZIO, acordo=ACORDO)
    r = await _chamar(await _amb("sábado às 10h"), "acordo_fechado", estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado and r.estado.motivo_handoff is None
    assert "siga" in r.conteudo["mensagem"].lower() or "continue" in r.conteudo["mensagem"].lower()


async def test_depois_do_retorno_o_pedido_nao_transfere_e_marca_o_reaviso() -> None:
    estado = replace(VAZIO, ia_retornou=True)
    r = await _chamar(await _amb("quero falar com uma pessoa"), "pedido_do_cliente", estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado
    assert r.estado.reavisar_vendedor is True
    assert "avisado" in r.conteudo["mensagem"]


async def test_depois_do_retorno_o_pos_venda_continua_transferindo() -> None:
    estado = replace(VAZIO, ia_retornou=True)
    r = await _chamar(await _amb("o aparelho que comprei aí veio com defeito"), "pos_venda", estado)
    assert r.estado.handoff_solicitado and not r.estado.reavisar_vendedor


async def test_depois_do_retorno_pedido_sem_evidencia_continua_recusado() -> None:
    estado = replace(VAZIO, ia_retornou=True)
    r = await _chamar(await _amb("e o preço?"), "pedido_do_cliente", estado)
    assert r.erro and not r.estado.reavisar_vendedor


async def test_ja_transferido_repete_sem_mudar_o_motivo() -> None:
    estado = replace(VAZIO, handoff_solicitado=True, motivo_handoff="pos_venda")
    r = await _chamar(await _amb("alô"), "pedido_do_cliente", estado)
    assert not r.erro and r.estado.motivo_handoff == "pos_venda"
