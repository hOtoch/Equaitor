"""Passo `HORARIO_VISITA` do decisor (spec 073, EQ-560).

Caso real de 2026-12-21 (anonimizado): o cliente pediu o iPhone 17 Pro Max, o estoque trouxe uma
opcao so (candidato `ACEITA_OPCAO_UNICA`) e ele respondeu "queria dar uma olhada nele pessoalmente,
consigo ir ai amanha". A IA perguntou "Serve pra voce?" de novo, em vez de combinar a visita.
Com a visita pedida, o objetivo e o dia e a hora da visita, e depois de marcada nao ha pergunta.
"""

from __future__ import annotations

from datetime import date

from app.domain.ficha import Ficha, TipoPagamento
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import (
    Candidato,
    Passo,
    SituacaoTurno,
    decidir,
    texto_do_objetivo,
)
from app.domain.valores import Capacidade, ModeloAparelho

OPCAO_UNICA = Candidato(
    Passo.ACEITA_OPCAO_UNICA,
    "estoque",
    {
        "opcao": "iPhone 17 Pro Max de 256GB na cor Azul intenso",
        "sku": "IP17PM-256-AZUL",
        "pedido": "iPhone 17 Pro Max",
    },
)
PERGUNTA = "Que dia e horário fica bom para você vir à loja?"


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha(),
        "nome_conhecido": True,
        "nome_perguntado": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": False,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (),
    }
    base.update(campos)
    return SituacaoTurno(**base)  # type: ignore[arg-type]


def _ficha_so_falta_data() -> Ficha:
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(256),
            sku_estoque_confirmado="IP16-256-WHITE",
        )
        .com(tem_troca=False)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )


def test_caso_2026_12_21_visita_pedida_vence_o_serve_pra_voce() -> None:
    o = decidir(_situacao(visita_pedida=True, candidatos=(OPCAO_UNICA,)))
    assert o.passo is Passo.HORARIO_VISITA
    assert o.pergunta_modelo == PERGUNTA
    assert "combinar o dia e o horário da visita à loja" in texto_do_objetivo(o)
    assert o.alternativas == ()


def test_sem_visita_pedida_o_serve_pra_voce_continua() -> None:
    o = decidir(_situacao(candidatos=(OPCAO_UNICA,)))
    assert o.passo is Passo.ACEITA_OPCAO_UNICA


def test_visita_pedida_vence_as_pendencias_da_ficha() -> None:
    o = decidir(_situacao(visita_pedida=True, ficha=_ficha_so_falta_data()))
    assert o.passo is Passo.HORARIO_VISITA


def test_visita_marcada_nao_cobra_pergunta() -> None:
    o = decidir(_situacao(visita_pedida=True, visita_marcada=True, candidatos=(OPCAO_UNICA,)))
    assert o.passo is Passo.NENHUM
    assert o.pergunta_modelo is None
    assert not o.cobra_pergunta


def test_visita_marcada_tambem_cala_as_pendencias_da_ficha() -> None:
    o = decidir(_situacao(visita_pedida=True, visita_marcada=True, ficha=_ficha_so_falta_data()))
    assert o.passo is Passo.NENHUM


def test_com_o_dia_dito_pergunta_so_a_hora() -> None:
    o = decidir(_situacao(visita_pedida=True, dia_da_visita_dito=True))
    assert o.passo is Passo.HORARIO_VISITA
    assert o.pergunta_modelo == "Que horas fica bom para você?"
    assert "dia_dito" not in texto_do_objetivo(o)


def test_hora_ja_perguntada_com_o_dia_dito_nao_pergunta_de_novo() -> None:
    o = decidir(_situacao(visita_pedida=True, dia_da_visita_dito=True, hora_visita_perguntada=True))
    assert o.passo is Passo.NENHUM


def test_hora_perguntada_sem_o_dia_dito_pergunta_dia_e_hora() -> None:
    o = decidir(_situacao(visita_pedida=True, hora_visita_perguntada=True))
    assert o.passo is Passo.HORARIO_VISITA
    assert o.pergunta_modelo == PERGUNTA


def test_com_o_pedido_confirmado_vale_a_retirada_nao_a_visita() -> None:
    o = decidir(
        _situacao(
            visita_pedida=True,
            pedido_confirmado=True,
            ficha=_ficha_so_falta_data().com(data_prevista_compra=date(2026, 12, 22)),
        )
    )
    assert o.passo is not Passo.HORARIO_VISITA


def test_parada_do_turno_continua_ganhando_da_visita() -> None:
    parada = Candidato(Passo.NENHUM, "handoff")
    o = decidir(_situacao(visita_pedida=True, candidatos=(parada,)))
    assert o.passo is Passo.NENHUM


def test_valor_do_concorrente_continua_ganhando_da_visita() -> None:
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "concorrente")
    o = decidir(_situacao(visita_pedida=True, candidatos=(concorrente,)))
    assert o.passo is Passo.VALOR_CONCORRENTE
