"""Vida do campo `capacidade_perguntada` (spec 078, EQ-618): quem grava, mantem e apaga."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.estoque import ItemEstoque
from app.domain.preferencia import CampoPreferencia

from .apoio_ferramentas import Ambiente, criar_ambiente, item, na_rodada

_16 = "iPhone 16"
_ITENS_16 = [
    item("IP16-256-PRETO", _16, 256, "Preto", 5430),
    item("IP16-256-BRANCO", _16, 256, "Branco", 5430),
]
_ITENS_15 = [
    item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
]
_PEDIU_512 = {"modelo": _16, "capacidade": "512GB", "cor": None}
_GUARDADA = CapacidadePerguntada(_16, 256, pedida_gb=512)


async def _perguntado(
    itens: list[ItemEstoque] | None = None,
) -> tuple[Ambiente, EstadoAtendimento]:
    """O cliente pediu 512GB, so ha 256GB: a consulta manda perguntar."""
    base = await criar_ambiente(itens or [*_ITENS_16, *_ITENS_15])
    amb = na_rodada(base, "r1", "quero o iphone 16 de 512gb")
    estado, _ = await amb.seq(
        EstadoAtendimento(),
        ("registrar_interesse", _PEDIU_512),
        ("consultar_estoque", _PEDIU_512),
    )
    return base, estado


async def test_a_consulta_de_uma_capacidade_so_guarda_o_que_mandou_perguntar() -> None:
    _, estado = await _perguntado()
    assert estado.capacidade_perguntada == _GUARDADA
    assert estado.ficha.interesse.capacidade is None


async def test_consulta_de_modelo_que_o_cliente_nao_escolheu_nao_mexe_na_pergunta() -> None:
    base, estado = await _perguntado()
    amb = na_rodada(base, "r2", "quanto custa?")

    for capacidade in (None, "512GB"):
        r = await amb.rodar(
            "consultar_estoque", {"modelo": "iPhone 15", "capacidade": capacidade}, estado
        )
        assert r.estado.capacidade_perguntada == _GUARDADA


async def test_mudar_de_modelo_limpa_a_pergunta() -> None:
    base, estado = await _perguntado()
    amb = na_rodada(base, "r2", "melhor o iphone 15")

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 15", "capacidade": None}, estado)

    assert r.estado.capacidade_perguntada is None


async def test_tanto_faz_limpa_a_pergunta_e_grava() -> None:
    base, estado = await _perguntado()
    amb = na_rodada(base, "r2", "tanto faz a capacidade")

    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": _16, "capacidade": None, "sem_preferencia": ["capacidade"]},
        estado,
    )

    assert r.estado.capacidade_perguntada is None
    assert CampoPreferencia.CAPACIDADE in r.estado.ficha.interesse.sem_preferencia


async def _consulta_depois_da_mudanca(
    novos: list[ItemEstoque], fala: str = "quanto custa?", capacidade: str | None = None
) -> EstadoAtendimento:
    _, estado = await _perguntado()
    outro = await criar_ambiente(novos)
    amb = na_rodada(outro, "r2", fala)
    r = await amb.rodar("consultar_estoque", {"modelo": _16, "capacidade": capacidade}, estado)
    return r.estado


async def test_estoque_com_outra_capacidade_limpa_a_pergunta() -> None:
    estado = await _consulta_depois_da_mudanca(
        [*_ITENS_16, item("IP16-512-PRETO", _16, 512, "Preto", 7230)]
    )
    assert estado.capacidade_perguntada is None


async def test_capacidade_guardada_esgotada_limpa_a_pergunta() -> None:
    estado = await _consulta_depois_da_mudanca(
        [item("IP16-128-PRETO", _16, 128, "Preto", 4830, qtd=1)], capacidade="256GB"
    )
    assert estado.capacidade_perguntada == CapacidadePerguntada(_16, 128, pedida_gb=256)


async def test_modelo_fora_do_estoque_limpa_a_pergunta() -> None:
    estado = await _consulta_depois_da_mudanca(_ITENS_15)
    assert estado.capacidade_perguntada is None


async def test_so_cor_recusada_de_outra_capacidade_mantem_a_pergunta() -> None:
    """A de 512GB so em rosa (recusada) nao muda o que foi perguntado sobre a de 256GB."""
    _, estado = await _perguntado()
    outro = await criar_ambiente([*_ITENS_16, item("IP16-512-ROSA", _16, 512, "Rosa", 7230)])
    amb = na_rodada(outro, "r2", "quanto custa o de 512?")

    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": _16, "capacidade": "512GB"},
        replace(estado, cores_recusadas=("rosa",)),
    )

    assert r.conteudo["fora_da_oferta"] == "a de 512GB só tem em rosa, cor que ele não quer"
    assert r.estado.capacidade_perguntada == replace(_GUARDADA, fora=((512, "cor_recusada:rosa"),))


def _ctx_do_turno(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=date(2026, 11, 20),
        agora=datetime(2026, 11, 20, tzinfo=UTC),
    )


async def test_a_ia_pode_repetir_a_pergunta_guardada() -> None:
    _, estado = await _perguntado()
    estado = replace(estado, perguntas_anteriores=("capacidade",))
    ctx = _ctx_do_turno("vou ver aqui")

    entrada = await repeticao.antes(ctx, estado)
    nota = await repeticao.falta(ctx, entrada.estado or estado, "Essa capacidade serve?", [])

    assert entrada.notas == ()
    assert entrada.estado is not None
    assert not entrada.estado.ficha.interesse.sem_preferencia
    assert nota is None
