"""`chamar_vendedor('fora_de_celular')` (spec 080, EQ-627): o codigo confere o trecho que o cliente
escreveu e decide entre transferir (sem compra em andamento) e so avisar o atendente."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.domain.valores import ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, na_rodada

VAZIO = EstadoAtendimento()
FALA = "vocês têm iPad? e capinha?"


async def _amb(fala: str | None = FALA) -> Ambiente:
    return na_rodada(await criar_ambiente(), "rodada-1", fala)


async def _pedir(
    amb: Ambiente,
    estado: EstadoAtendimento = VAZIO,
    trecho: str = "vocês têm iPad?",
    tipo: str | None = "outro_produto",
    quer_celular: bool | None = None,
) -> Any:
    entrada = {
        "motivo": "fora_de_celular",
        "tipo": tipo,
        "trecho": trecho,
        "quer_celular": quer_celular,
    }
    return await amb.rodar("chamar_vendedor", entrada, estado)


def _em_compra() -> EstadoAtendimento:
    ficha = VAZIO.ficha.com_interesse(modelo=ModeloAparelho.de("iPhone 15"))
    return replace(VAZIO, ficha=ficha)


async def test_sem_compra_em_andamento_transfere_com_o_trecho_pendente() -> None:
    r = await _pedir(await _amb())
    assert not r.erro
    assert r.estado.handoff_solicitado and r.estado.motivo_handoff == "fora_de_celular"
    assert r.estado.aviso_fora_de_celular == ("vocês têm iPad?",)
    assert "atendente" in r.conteudo["mensagem"].lower()
    assert "conversa_segue_com_voce" not in r.conteudo


@pytest.mark.parametrize(
    "estado",
    [
        _em_compra(),
        replace(VAZIO, ficha=VAZIO.ficha.com_interesse(sku_estoque_confirmado="IP15-128")),
        replace(VAZIO, visita={"data": "2026-11-21", "cancelada": False}),
        replace(VAZIO, acordo={"fechado_em": "2026-11-20T15:00:00"}),
        replace(VAZIO, ia_retornou=True),
    ],
    ids=["modelo", "aparelho_confirmado", "visita", "acordo", "ia_retornou"],
)
async def test_com_compra_em_andamento_ou_ia_de_volta_so_avisa(
    estado: EstadoAtendimento,
) -> None:
    r = await _pedir(await _amb(), estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado and r.estado.motivo_handoff is None
    assert r.estado.aviso_fora_de_celular == ("vocês têm iPad?",)
    assert r.estado.pedidos_fora_de_celular == ("vocês têm iPad?",)
    assert r.conteudo["conversa_segue_com_voce"] is True
    assert "atendente" in r.conteudo["mensagem"].lower()


async def test_quer_celular_tambem_so_avisa_mesmo_sem_modelo_na_ficha() -> None:
    """ "quero um iphone e uma capinha": e compra, em qualquer ordem de chamada."""
    r = await _pedir(await _amb(), quer_celular=True)
    assert not r.estado.handoff_solicitado
    assert r.conteudo["conversa_segue_com_voce"] is True


async def test_visita_desmarcada_nao_e_compra_em_andamento() -> None:
    estado = replace(VAZIO, visita={"data": "2026-11-21", "cancelada": True})
    r = await _pedir(await _amb(), estado)
    assert r.estado.handoff_solicitado


async def test_o_mesmo_pedido_nao_avisa_de_novo() -> None:
    amb = await _amb("e capinha, tem?")
    estado = replace(_em_compra(), pedidos_fora_de_celular=("e capinha tem",))
    r = await _pedir(amb, estado, "E capinha, tem?", "acessorio")
    assert not r.erro
    assert r.estado == estado  # nada pendente e nada transferido
    assert "já foi avisado" in r.conteudo["mensagem"]
    assert r.conteudo["conversa_segue_com_voce"] is True


async def test_pedido_ja_avisado_citado_de_memoria_nao_e_recusado_nem_avisa() -> None:
    estado = replace(_em_compra(), pedidos_fora_de_celular=("tem capinha?",))
    r = await _pedir(await _amb("e o preço?"), estado, "tem capinha?", "acessorio")
    assert not r.erro and r.estado == estado


async def test_outro_pedido_avisa_e_acumula() -> None:
    estado = replace(
        _em_compra(),
        pedidos_fora_de_celular=("tem capinha?",),
        aviso_fora_de_celular=("tem capinha?",),
    )
    r = await _pedir(await _amb("e carregador?"), estado, "e carregador?", "acessorio")
    assert r.estado.aviso_fora_de_celular == ("tem capinha?", "e carregador?")
    assert r.estado.pedidos_fora_de_celular == ("tem capinha?", "e carregador?")


@pytest.mark.parametrize("trecho", ["quero um MacBook", "", "tv"])
async def test_trecho_que_o_cliente_nao_escreveu_e_recusado(trecho: str) -> None:
    r = await _pedir(await _amb("quanto custa o iphone 16?"), trecho=trecho)
    assert r.erro
    assert not r.estado.handoff_solicitado and not r.estado.aviso_fora_de_celular


async def test_trecho_escrito_antes_de_dizer_o_nome_vale() -> None:
    estado = replace(VAZIO, pedido_antes_do_nome="boa tarde, vocês têm ipad?")
    r = await _pedir(await _amb("Rafael"), estado, "vocês têm ipad?")
    assert not r.erro and r.estado.handoff_solicitado


@pytest.mark.parametrize("tipo", [None, "brinde", "outra_marca"])
async def test_tipo_fora_da_lista_e_recusado(tipo: str | None) -> None:
    r = await _pedir(await _amb(), tipo=tipo)
    assert r.erro and not r.estado.handoff_solicitado
    assert "acessorio" in r.conteudo["erro"]


async def test_conversa_ja_transferida_guarda_o_pedido_para_o_resumo() -> None:
    estado = replace(VAZIO, handoff_solicitado=True, motivo_handoff="pedido_do_cliente")
    r = await _pedir(await _amb(), estado)
    assert not r.erro and r.estado.motivo_handoff == "pedido_do_cliente"
    assert r.estado.aviso_fora_de_celular == ("vocês têm iPad?",)


def test_o_estado_novo_vai_e_volta_e_o_antigo_le_vazio() -> None:
    estado = replace(
        VAZIO, pedidos_fora_de_celular=("tem capinha?",), aviso_fora_de_celular=("tem capinha?",)
    )
    assert EstadoAtendimento.de_dict(estado.para_dict()) == estado
    antigo = EstadoAtendimento.de_dict({})
    assert antigo.pedidos_fora_de_celular == () and antigo.aviso_fora_de_celular == ()


async def test_o_esquema_tem_os_parametros_do_motivo() -> None:
    definicao = next(d for d in (await _amb()).catalogo.definicoes() if d.nome == "chamar_vendedor")
    props = definicao.esquema_json["properties"]
    assert set(props) == {"motivo", "tipo", "trecho", "quer_celular"}
    assert "fora_de_celular" in props["motivo"]["enum"]
    for texto in ("iPad", "capinha", "conserto", "vender o usado", "qualquer marca", "brinde"):
        assert texto in definicao.descricao, texto
