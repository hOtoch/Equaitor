"""Spec 075 (EQ-575): `fatos_cliente` no estado (padrao, ida e volta, estado antigo)."""

from __future__ import annotations

import json
from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento, fatos_do_estado
from app.domain.memoria import FatoCliente, TipoFato

_FATOS = (
    {"tipo": "para_quem", "texto": "pra minha filha"},
    {"tipo": "motivo", "texto": "o meu trava muito"},
)


def test_padrao_vazio() -> None:
    assert EstadoAtendimento().fatos_cliente == ()
    assert fatos_do_estado(EstadoAtendimento()) == ()


def test_ida_e_volta_preserva_os_fatos() -> None:
    estado = replace(EstadoAtendimento(), fatos_cliente=_FATOS)
    dados = json.loads(json.dumps(estado.para_dict()))
    assert dados["fatos_cliente"] == list(_FATOS)
    lido = EstadoAtendimento.de_dict(dados)
    assert lido == estado
    assert isinstance(lido.fatos_cliente, tuple)


def test_estado_antigo_sem_a_chave_le_vazio() -> None:
    dados = EstadoAtendimento().para_dict()
    del dados["fatos_cliente"]
    assert EstadoAtendimento.de_dict(dados) == EstadoAtendimento()
    assert EstadoAtendimento.de_dict({"fatos_cliente": None}).fatos_cliente == ()


def test_fatos_do_estado_converte_na_ordem() -> None:
    estado = replace(EstadoAtendimento(), fatos_cliente=_FATOS)
    assert fatos_do_estado(estado) == (
        FatoCliente(tipo=TipoFato.PARA_QUEM, texto="pra minha filha"),
        FatoCliente(tipo=TipoFato.MOTIVO, texto="o meu trava muito"),
    )


def test_fatos_do_estado_ignora_item_invalido() -> None:
    estado = replace(
        EstadoAtendimento(),
        fatos_cliente=(
            {"tipo": "desconhecido", "texto": "x"},
            {"tipo": "motivo"},
            {"tipo": "ocasiao", "texto": "Natal"},
        ),
    )
    assert fatos_do_estado(estado) == (FatoCliente(tipo=TipoFato.OCASIAO, texto="Natal"),)
