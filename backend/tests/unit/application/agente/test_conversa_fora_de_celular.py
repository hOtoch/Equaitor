"""Conversa do pedido que nao e celular (spec 080, EQ-627): sem compra em andamento a conversa vai
ao atendente; com compra em andamento ele so e avisado e a IA segue. Ferramentas, ganchos e handoff
reais, LLM fake.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.handoff import EVENTO_RESUMO, montar_resumo_estruturado

from .apoio_processar import (
    INTERESSE_16,
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

_IPAD = "boa tarde, vocês têm ipad?"
_CAPINHA = "tem capinha pra ele?"
_AVISO_CAPINHA = "Um atendente vai te responder sobre a capinha. Qual cor você prefere?"


def _fora(
    id_: str,
    trecho: str,
    tipo: str = "acessorio",
    *antes: tuple[str, dict[str, Any]],
    quer_celular: bool | None = None,
) -> RespostaRoteirizada:
    entrada = {
        "motivo": "fora_de_celular",
        "tipo": tipo,
        "trecho": trecho,
        "quer_celular": quer_celular,
    }
    return RespostaRoteirizada(
        chamadas=[
            *(chamada(f"{id_}-{i}", nome, e) for i, (nome, e) in enumerate(antes)),
            chamada(id_, "chamar_vendedor", entrada),
        ]
    )


def _interesse() -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("i1", "registrar_interesse", INTERESSE_16)])


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


def _avisos(c: Cenario) -> list[tuple[str, bool]]:
    """(motivo, conversa segue com a IA) de cada resumo mandado ao vendedor."""
    return [
        (e.payload["motivo"], e.payload["conversa_com_ia"])
        for e in c.painel_repo.eventos_de(c.lead_id)
        if e.tipo == EVENTO_RESUMO
    ]


async def _cenario(roteiro: list[Any], **opcoes: Any) -> Cenario:
    """O resumo do vendedor sem as observacoes do LLM: senao a transferencia consumiria uma
    resposta do roteiro."""
    c = await criar_cenario(roteiro, **opcoes)
    c.handoff._llm = None
    return c


async def _em_venda(*depois: RespostaRoteirizada, **opcoes: Any) -> Cenario:
    """Turno 1: o cliente escolhe o iPhone 16 (compra em andamento)."""
    c = await _cenario(
        [_interesse(), texto("Qual cor você prefere?"), *depois],
        nome_contato="Ana",
        **opcoes,
    )
    await c.turno("quero o iphone 16 de 128gb")
    return c


@pytest.mark.conversa
async def test_sem_compra_o_pedido_transfere_e_o_cliente_e_avisado() -> None:
    c = await _cenario(
        [
            _fora("f1", "vocês têm ipad?", "outro_produto"),
            texto("Certo, Rafael! Vou te passar para um atendente, que responde sobre o iPad."),
        ],
        ganchos=ganchos_sem_troca_presumida(abertura=True),
    )

    await c.turno(_IPAD)
    assert "Como posso te chamar?" in c.canal.textos[-1]
    assert not (await _estado(c)).handoff_solicitado

    await c.turno("Rafael")

    assert c.canal.textos[-1] == (
        "Certo, Rafael! Vou te passar para um atendente, que responde sobre o iPad."
    )
    assert len(c.canal.textos) == 2  # o texto avisa: sem o aviso fixo da garantia
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    estado = await _estado(c)
    assert estado.motivo_handoff == "fora_de_celular"
    assert estado.aviso_fora_de_celular == () and estado.pedidos_fora_de_celular == ()
    assert _avisos(c) == [("Pedido fora de celular: «vocês têm ipad?»", False)]


@pytest.mark.conversa
async def test_transferencia_sem_aviso_no_texto_ganha_o_aviso_fixo() -> None:
    c = await _cenario(
        [
            texto("Oi, Ana! Qual aparelho você procura?"),
            _fora("f1", "vocês consertam tela?", "conserto"),
            texto("Certo!"),
        ],
        nome_contato="Ana",
    )
    await c.turno("oi")
    await c.turno("vocês consertam tela?")

    assert "vendedor" in c.canal.textos[-1].lower()
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"


@pytest.mark.conversa
async def test_no_meio_da_venda_avisa_uma_vez_e_segue() -> None:
    c = await _em_venda(
        _fora("f1", _CAPINHA),
        texto(_AVISO_CAPINHA),
        _fora("f2", "Tem capinha pra ele"),
        texto("O atendente já foi avisado sobre a capinha. Qual cor você prefere?"),
        texto("Perfeito! Qual cor você prefere?"),
    )

    await c.turno(_CAPINHA)

    (resultado,) = resultados_json(c.llm.chamadas[-1].mensagens[-1])
    assert resultado["conversa_segue_com_voce"] is True
    assert c.canal.textos[-1] == _AVISO_CAPINHA
    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    estado = await _estado(c)
    assert not estado.handoff_solicitado and estado.aviso_fora_de_celular == ()
    aviso = f"Pedido fora de celular: «{_CAPINHA}» A IA segue atendendo o cliente."
    assert _avisos(c) == [(aviso, True)]

    await c.turno("Tem capinha pra ele")
    await c.turno("preto")

    assert _avisos(c) == [(aviso, True)]
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


@pytest.mark.conversa
async def test_o_pedido_no_meio_da_venda_nao_encerra_a_rodada_sem_pergunta() -> None:
    """O objetivo depois da ferramenta segue o da venda (uma pergunta), nao o do handoff."""
    c = await _em_venda(_fora("f1", _CAPINHA), texto(_AVISO_CAPINHA))
    await c.turno(_CAPINHA)

    (resultado,) = resultados_json(c.llm.chamadas[-1].mensagens[-1])
    assert resultado["objetivo"].startswith("OBJETIVO DO TURNO:")
    assert "vendedor foi chamado" not in resultado["objetivo"]
    assert '"' in resultado["objetivo"]  # a pergunta modelo da venda


@pytest.mark.conversa
async def test_iphone_e_capinha_na_mesma_mensagem_contam_como_compra() -> None:
    c = await _cenario(
        [
            texto("Oi, Ana! Qual aparelho você procura?"),
            _fora(
                "f1",
                "e uma capinha",
                "acessorio",
                ("registrar_interesse", INTERESSE_16),
                quer_celular=True,
            ),
            texto(_AVISO_CAPINHA),
        ],
        nome_contato="Ana",
    )
    await c.turno("oi")
    await c.turno("quero um iphone 16 de 128gb e uma capinha")

    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    assert [seguiu for _, seguiu in _avisos(c)] == [True]


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("fala", "tipo"),
    [
        ("quanto custa trocar a tela do iphone 16?", "conserto"),
        ("tem capinha pro iphone 16?", "acessorio"),
        ("vocês compram iphone 16 usado?", "vender_usado"),
    ],
)
async def test_o_modelo_citado_no_pedido_nao_e_compra(fala: str, tipo: str) -> None:
    """Revisao do PR #518 (2026-12-23): a IA consultou o estoque do modelo citado no conserto, ele
    entrou na ficha e a conversa so avisou o atendente, em vez de ser transferida."""
    c = await _cenario(
        [
            texto("Oi, Ana! Como posso te ajudar?"),
            _fora("f1", fala, tipo, ("consultar_estoque", INTERESSE_16)),
            texto("Ana, vou te passar para um atendente, que responde sobre isso."),
        ],
        nome_contato="Ana",
    )
    await c.turno("oi")
    await c.turno(fala)

    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    assert _avisos(c) == [(f"Pedido fora de celular: «{fala}»", False)]
    assert (await _estado(c)).ficha.interesse.modelo is None  # nao vira aparelho desejado


@pytest.mark.conversa
async def test_aviso_que_falhou_sai_na_rodada_seguinte_uma_vez() -> None:
    c = await _em_venda(
        _fora("f1", _CAPINHA), texto(_AVISO_CAPINHA), texto("Qual cor você prefere?")
    )
    original = c.handoff.avisar_sem_transferir

    async def fora_do_ar(*_: Any, **__: Any) -> Any:
        raise RuntimeError("banco fora")

    c.handoff.avisar_sem_transferir = fora_do_ar  # type: ignore[method-assign]
    await c.turno(_CAPINHA)
    assert (await _estado(c)).aviso_fora_de_celular == (_CAPINHA,)
    assert _avisos(c) == []

    c.handoff.avisar_sem_transferir = original  # type: ignore[method-assign]
    await c.turno("preto")

    assert (await _estado(c)).aviso_fora_de_celular == ()
    assert len(_avisos(c)) == 1


@pytest.mark.conversa
async def test_rodada_descartada_avisa_uma_vez_so() -> None:
    cenario: list[Cenario] = []

    def escreve_de_novo(_: Any) -> RespostaRoteirizada:
        cenario[0].cliente_diz("e aí?")
        return texto(_AVISO_CAPINHA)

    c = await _em_venda(
        _fora("f1", _CAPINHA), escreve_de_novo, _fora("f2", _CAPINHA), texto(_AVISO_CAPINHA)
    )
    cenario.append(c)

    await c.turno(_CAPINHA)
    assert "resposta_descartada" in c.tipos_de_evento()
    await c.caso(c.conversa_id)

    assert len(_avisos(c)) == 1


@pytest.mark.conversa
async def test_transferencia_por_outro_motivo_leva_o_pedido_e_nao_avisa_depois() -> None:
    c = await _em_venda(
        _fora("f1", _CAPINHA), texto("Vou chamar um atendente para falar com você.")
    )
    original = c.handoff.avisar_sem_transferir

    async def fora_do_ar(*_: Any, **__: Any) -> Any:
        raise RuntimeError("banco fora")

    c.handoff.avisar_sem_transferir = fora_do_ar  # type: ignore[method-assign]

    await c.turno(f"{_CAPINHA} e quero falar com um atendente")

    c.handoff.avisar_sem_transferir = original  # type: ignore[method-assign]
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    ((motivo, seguiu),) = _avisos(c)
    assert not seguiu
    assert motivo == (
        f"O cliente pediu para falar com uma pessoa. Pedido fora de celular: «{_CAPINHA}»"
    )
    assert (await _estado(c)).aviso_fora_de_celular == ()


@pytest.mark.conversa
async def test_depois_de_a_ia_reassumir_o_pedido_de_novo_so_avisa() -> None:
    c = await _cenario(
        [
            _fora("f1", "vocês têm ipad?", "outro_produto"),
            texto("Vou te passar para um atendente."),
            _fora("f2", "e o ipad?", "outro_produto"),
            texto("O atendente vai te responder sobre o iPad."),
            _fora("f3", "e o ipad?", "outro_produto"),
            texto("O atendente já foi avisado sobre o iPad."),
        ],
        nome_contato="Ana",
    )
    await c.turno("vocês têm ipad?")
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    await c.handoff.devolver(c.loja_id, c.lead_id, automatico=True)

    await c.turno("e o ipad?")
    await c.turno("e o ipad?")

    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    assert [seguiu for _, seguiu in _avisos(c)] == [False, True]


def test_o_resumo_leva_a_fala_do_cliente() -> None:
    estado = replace(EstadoAtendimento(), aviso_fora_de_celular=("tem capinha?", "e fone?"))
    resumo = montar_resumo_estruturado(
        estado,
        motivo="fora_de_celular",
        agora=datetime(2026, 11, 20),
        conversa_com_ia=False,
    )
    assert resumo.motivo == "Pedido fora de celular: «tem capinha?», «e fone?»"
