"""Gancho `repeticao.antes` (spec 071, EQ-547): a nota de "o cliente nao respondeu" so sai quando a
informacao ainda falta na ficha.

Caso real de 2026-12-21 (turno 9): a ficha ja tinha `tem_troca = True` e o iPhone 13 usado (o
cliente disse "pode ser em 3x, mas tenho um iphone 13 pra dar de troca" no turno 8). A IA perguntou
a capacidade do usado (`perguntas_anteriores = ["capacidade", "troca"]`), o cliente respondeu "256
tbm" e a nota dizia "nao respondeu a pergunta da troca; a loja segue sem saber da troca", o que
contradizia a ficha e o "O que ja sabemos" do mesmo estado.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.repeticao import AssuntoPergunta

CAP = AssuntoPergunta.CAPACIDADE
TROCA = AssuntoPergunta.TROCA
DATA = AssuntoPergunta.DATA
PAGAMENTO = AssuntoPergunta.PAGAMENTO
COR = AssuntoPergunta.COR


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=date(2026, 12, 21),
        agora=datetime(2026, 12, 21, 13, 0, tzinfo=UTC),
    )


def _estado(ficha: Ficha, *assuntos: AssuntoPergunta) -> EstadoAtendimento:
    return EstadoAtendimento(ficha=ficha, perguntas_anteriores=tuple(a.value for a in assuntos))


async def test_troca_na_ficha_sem_nota() -> None:
    """Caso de 2026-12-21, turno 9: troca na ficha, a IA perguntou capacidade e troca, o cliente
    respondeu "256 tbm": nenhuma nota "nao respondeu a pergunta da troca"."""
    ficha = Ficha().com(tem_troca=True)

    r = await repeticao.antes(_ctx("256 tbm"), _estado(ficha, CAP, TROCA))

    assert not any("troca" in n for n in r.notas)
    assert r.notas == ()


async def test_troca_fora_da_ficha_com_nota() -> None:
    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(Ficha(), TROCA))

    assert len(r.notas) == 1
    assert "não respondeu à pergunta da troca" in r.notas[0]


async def test_data_na_ficha_sem_nota() -> None:
    ficha = Ficha().com(data_prevista_compra=date(2026, 12, 30))

    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(ficha, DATA))

    assert r.notas == ()


async def test_data_fora_da_ficha_com_nota() -> None:
    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(Ficha(), DATA))

    assert len(r.notas) == 1
    assert "não respondeu à pergunta da data" in r.notas[0]


async def test_pagamento_na_ficha_sem_nota() -> None:
    ficha = Ficha().com_pagamento(tipo=TipoPagamento.PIX)

    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(ficha, PAGAMENTO))

    assert r.notas == ()


async def test_pagamento_fora_da_ficha_com_nota() -> None:
    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(Ficha(), PAGAMENTO))

    assert len(r.notas) == 1
    assert "não respondeu à pergunta da forma de pagamento" in r.notas[0]


async def test_so_filtra_o_assunto_que_a_ficha_tem() -> None:
    """Troca na ficha, mas a cor segue sem resposta: a nota da cor continua."""
    ficha = Ficha().com(tem_troca=True)

    r = await repeticao.antes(_ctx("qual o endereço da loja?"), _estado(ficha, TROCA, COR))

    assert len(r.notas) == 1
    assert "da cor" in r.notas[0]


async def test_troca_na_ficha_nao_muda_a_marca_de_capacidade_ignorada() -> None:
    """Só as notas mudam: a capacidade ignorada segue gravando `capacidade_ignorada`."""
    ficha = Ficha().com(tem_troca=True)

    r = await repeticao.antes(_ctx("gostei da cor preta"), _estado(ficha, CAP, TROCA))

    assert r.estado.capacidade_ignorada is True
    assert len(r.notas) == 1
    assert "da capacidade" in r.notas[0]
