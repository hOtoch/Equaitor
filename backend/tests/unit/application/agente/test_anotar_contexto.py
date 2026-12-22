"""Ferramenta `anotar_contexto` (spec 075, EQ-576): o codigo so anota o que o cliente escreveu."""

from __future__ import annotations

from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento, fatos_do_estado
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.agente.prompt import mensagem_estado
from app.domain.memoria import TipoFato
from app.domain.valores import Dinheiro

from .apoio_ferramentas import HOJE, Ambiente, criar_ambiente, na_rodada

FALA = "é presente pra minha filha, aniversário dela no sábado"
FORA_DA_FALA = "o trecho não está na fala do cliente"
SENSIVEL = "assunto pessoal sensível: não se anota"


async def _anotar(
    fala: str | None, tipo: str, trecho: str, estado: EstadoAtendimento | None = None
) -> ResultadoFerramenta:
    amb = na_rodada(await criar_ambiente(), "rodada-1", fala)
    entrada: dict[str, Any] = {"tipo": tipo, "trecho": trecho}
    return await amb.rodar("anotar_contexto", entrada, estado or EstadoAtendimento())


def _bloco_do_estado(estado: EstadoAtendimento) -> str:
    return mensagem_estado(
        estado.ficha,
        hoje=HOJE,
        estoque_consultado=False,
        proposta_apresentada=False,
        desconto_liberado=False,
        handoff_solicitado=False,
        objetivo="OBJETIVO DO TURNO: nada.",
        fatos=fatos_do_estado(estado),
    )


async def test_anota_para_quem_e_ocasiao_e_mostra_no_estado() -> None:
    amb: Ambiente = na_rodada(await criar_ambiente(), "rodada-1", FALA)

    estado, resultados = await amb.seq(
        EstadoAtendimento(),
        ("anotar_contexto", {"tipo": "para_quem", "trecho": "pra minha filha"}),
        ("anotar_contexto", {"tipo": "ocasiao", "trecho": "aniversário dela no sábado"}),
    )

    assert [r.erro for r in resultados] == [False, False]
    assert estado.fatos_cliente == (
        {"tipo": "para_quem", "texto": "pra minha filha"},
        {"tipo": "ocasiao", "texto": "aniversário dela no sábado"},
    )
    assert resultados[1].conteudo["status"] == "anotado"
    assert resultados[1].conteudo["sobre_o_cliente"] == [dict(f) for f in estado.fatos_cliente]
    assert [f.tipo for f in fatos_do_estado(estado)] == [TipoFato.PARA_QUEM, TipoFato.OCASIAO]
    assert (
        "Sobre o cliente:\n- Para quem: pra minha filha\n- Ocasião: aniversário dela no sábado"
        in _bloco_do_estado(estado)
    )


@pytest.mark.parametrize("trecho", ["presente para a filha", "pro meu filho", "ab"])
async def test_trecho_fora_da_fala_nao_anota(trecho: str) -> None:
    r = await _anotar(FALA, "para_quem", trecho)

    assert not r.erro
    assert r.conteudo["status"] == "nao_anotado" and r.conteudo["motivo"] == FORA_DA_FALA
    assert r.estado.fatos_cliente == ()


async def test_sem_fala_do_cliente_nao_anota() -> None:
    """Turno sem fala (retomada, follow-up): nada e anotado."""
    r = await _anotar(None, "para_quem", "pra minha filha")

    assert not r.erro
    assert r.conteudo["status"] == "nao_anotado" and r.conteudo["motivo"] == FORA_DA_FALA
    assert r.estado.fatos_cliente == ()


async def test_sensivel_nao_anota() -> None:
    fala = "minha mãe está internada, quero um celular pra ela falar com a gente"

    r = await _anotar(fala, "motivo", "minha mãe está internada")

    assert not r.erro
    assert r.conteudo["status"] == "nao_anotado" and r.conteudo["motivo"] == SENSIVEL
    assert r.estado.fatos_cliente == ()


async def test_correcao_troca_o_fato_do_mesmo_tipo() -> None:
    antes = (await _anotar(FALA, "para_quem", "pra minha filha")).estado

    r = await _anotar("na verdade é pra mim", "para_quem", "pra mim", antes)

    assert r.estado.fatos_cliente == ({"tipo": "para_quem", "texto": "pra mim"},)


async def test_anotar_nao_mexe_na_ficha() -> None:
    estado = EstadoAtendimento()

    r = await _anotar(FALA, "para_quem", "pra minha filha", estado)

    assert r.estado.ficha == estado.ficha


@pytest.mark.parametrize(
    "entrada",
    [
        {"tipo": "saude", "trecho": "pra minha filha"},
        {"tipo": "para_quem", "trecho": "  "},
        {"tipo": None, "trecho": "pra minha filha"},
    ],
)
async def test_entrada_invalida_e_erro_e_nada_grava(entrada: dict[str, Any]) -> None:
    amb = na_rodada(await criar_ambiente(), "rodada-1", FALA)

    r = await amb.rodar("anotar_contexto", entrada, EstadoAtendimento())

    assert r.erro
    assert r.estado.fatos_cliente == ()


async def test_uso_e_orcamento_da_ficha_aparecem_no_bloco() -> None:
    estado = EstadoAtendimento()
    ficha = estado.ficha.com(uso="fotos", orcamento_max=Dinheiro.de(4000))

    bloco = _bloco_do_estado(EstadoAtendimento(ficha=ficha))

    assert "Sobre o cliente:\n- Uso: fotos\n- Orçamento: até R$ 4.000,00" in bloco


async def test_sem_nada_sobre_o_cliente_nao_ha_bloco() -> None:
    assert "Sobre o cliente" not in _bloco_do_estado(EstadoAtendimento())
