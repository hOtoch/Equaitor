"""`montar_situacao` e `falta` com a pergunta opcional (spec 066, EQ-514).

Caso real de 2026-12-19 (simulador): depois da recomendacao (iPhone 16e e iPhone 15), o cliente
perguntou "o iphone 16 e melhor ne? a camera dele" e depois "mas o iphone 16 e melhor que o 15?";
a IA ignorou a pergunta duas vezes para cumprir o objetivo (data, capacidade).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, objetivo
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha
from app.domain.proximo_passo import (
    Candidato,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    decidir,
)
from app.domain.valores import Capacidade, ModeloAparelho

COM_PERGUNTA_ANTES = "Temos o iPhone 16e e o iPhone 15. Qual desses prefere?"
SEM_PERGUNTA_ANTES = "Temos o iPhone 16e e o iPhone 15."
PERGUNTA_DO_CLIENTE = "o iphone 16 é melhor ne? a camera dele"
RESPOSTA_SEM_PERGUNTA = "O 16 tem câmera melhor, sim."


def _ficha(**interesse: Any) -> Ficha:
    return Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), **interesse)


def _ctx(*textos: str, **extra: Any) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=textos or ("oi",),
        hoje=date(2026, 12, 19),
        agora=datetime(2026, 12, 19, 15, 0, tzinfo=UTC),
        **extra,
    )


def _estado(**campos: Any) -> EstadoAtendimento:
    campos.setdefault("nome_cliente", "Marina")
    campos.setdefault("ficha", _ficha())
    campos.setdefault("ultima_resposta_ia", COM_PERGUNTA_ANTES)
    return EstadoAtendimento(**campos)


def _livre(ctx: ContextoTurno, estado: EstadoAtendimento, *candidatos: Candidato) -> bool:
    return objetivo.montar_situacao(ctx, estado, candidatos).pergunta_livre


def test_cliente_perguntou_com_interrogacao_e_a_anterior_perguntou() -> None:
    ctx = _ctx(PERGUNTA_DO_CLIENTE, ficha_no_inicio=_ficha())
    assert _livre(ctx, _estado())


def test_cliente_perguntou_sem_interrogacao_com_palavra_de_pergunta() -> None:
    ctx = _ctx("qual a diferença entre eles", ficha_no_inicio=None)
    assert _livre(ctx, _estado())


def test_cliente_perguntou_mesmo_com_a_ficha_mudando_no_turno() -> None:
    ctx = _ctx("mas o 16 é melhor que o 15?", ficha_no_inicio=Ficha())
    assert _livre(ctx, _estado())


def test_so_comentou_e_nada_entrou_na_ficha() -> None:
    ctx = _ctx("show", ficha_no_inicio=_ficha())
    assert _livre(ctx, _estado())


def test_pergunta_sem_interrogacao_e_sem_palavra_de_pergunta_vale_pela_ficha_parada() -> None:
    ctx = _ctx("o 16 é melhor que o 15", ficha_no_inicio=_ficha())
    assert _livre(ctx, _estado())


def test_informacao_nova_na_ficha_cobra() -> None:
    ctx = _ctx("quero o de 256", ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ficha=_ficha(capacidade=Capacidade(256))))


@pytest.mark.parametrize(
    "fala",
    [
        "é pra trabalho",
        "é o de 128 mesmo",
        "como presente",
        "quanto antes melhor",
        "quando der eu passo ai",
        "tem que ser preto",
    ],
)
def test_informacao_nova_com_palavra_de_pergunta_e_sem_interrogacao_cobra(fala: str) -> None:
    """EQ-517 (revisao do PR #504): "e pra trabalho" abre com palavra de pergunta, mas e resposta
    que mexe na ficha; so o "?" conta como pergunta do cliente quando a ficha muda no turno."""
    ctx = _ctx(fala, ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ficha=_ficha(capacidade=Capacidade(128))))


def test_informacao_nova_com_interrogacao_libera() -> None:
    ctx = _ctx("quero o de 256, mas o 16 é melhor que o 15?", ficha_no_inicio=_ficha())
    assert _livre(ctx, _estado(ficha=_ficha(capacidade=Capacidade(256))))


def test_interrogacao_de_url_nao_conta_com_a_ficha_mudando() -> None:
    ctx = _ctx("o de 256, vi em loja.com/a?id=3", ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ficha=_ficha(capacidade=Capacidade(256))))


def test_palavra_de_pergunta_com_a_ficha_parada_libera() -> None:
    ctx = _ctx("quanto antes melhor", ficha_no_inicio=_ficha())
    assert _livre(ctx, _estado())


def test_sem_ficha_do_inicio_nao_vale_como_ficha_parada() -> None:
    ctx = _ctx("show")  # ficha_no_inicio None (ex.: chamada fora do laco)
    assert not _livre(ctx, _estado())


def test_resposta_anterior_sem_pergunta_cobra() -> None:
    ctx = _ctx(PERGUNTA_DO_CLIENTE, ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ultima_resposta_ia=SEM_PERGUNTA_ANTES))


def test_sem_resposta_anterior_cobra() -> None:
    ctx = _ctx(PERGUNTA_DO_CLIENTE, ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ultima_resposta_ia=None))


def test_so_cumprimento_na_anterior_nao_conta_como_pergunta() -> None:
    ctx = _ctx(PERGUNTA_DO_CLIENTE, ficha_no_inicio=_ficha())
    assert not _livre(ctx, _estado(ultima_resposta_ia="Oi, tudo bem?"))


def test_preco_travado_pela_data_cobra() -> None:
    ctx = _ctx("quanto fica o 16?", ficha_no_inicio=_ficha())
    data = Candidato(Passo.DATA, "preco", {"motivo": "preco"})
    assert not _livre(ctx, _estado(), data)


def test_candidato_comum_nao_trava() -> None:
    ctx = _ctx("quanto fica o 16?", ficha_no_inicio=_ficha())
    equivalente = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 15"})
    assert _livre(ctx, _estado(), equivalente)


def test_o_decisor_recebe_a_pergunta_opcional() -> None:
    ctx = _ctx(PERGUNTA_DO_CLIENTE, ficha_no_inicio=_ficha())
    o = decidir(objetivo.montar_situacao(ctx, _estado(), ()))
    assert o.pergunta_opcional


# --- o verificador ---


CAPACIDADE = Objetivo(Passo.CAPACIDADE, ModoResposta.NORMAL, "Qual capacidade prefere?", {}, None)
OPCIONAL = Objetivo(
    Passo.CAPACIDADE,
    ModoResposta.NORMAL,
    "Qual capacidade prefere?",
    {},
    None,
    pergunta_opcional=True,
)
PROIBIDA = Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, MotivoSemPergunta.CONTRAPROPOSTA)


async def test_com_pergunta_opcional_a_resposta_sem_pergunta_passa() -> None:
    ctx = _ctx(objetivo=OPCIONAL)
    assert await objetivo.falta(ctx, _estado(), RESPOSTA_SEM_PERGUNTA, ()) is None


async def test_com_pergunta_opcional_a_resposta_com_uma_pergunta_passa() -> None:
    ctx = _ctx(objetivo=OPCIONAL)
    assert (
        await objetivo.falta(ctx, _estado(), "O 16 é melhor. Qual capacidade prefere?", ()) is None
    )


async def test_sem_pergunta_opcional_a_resposta_sem_pergunta_pede_reescrita() -> None:
    ctx = _ctx(objetivo=CAPACIDADE)
    nota = await objetivo.falta(ctx, _estado(), RESPOSTA_SEM_PERGUNTA, ())
    assert nota is not None and "Qual capacidade prefere?" in nota


def test_falta_do_objetivo_com_opcional_nao_devolve_sem_pergunta() -> None:
    assert objetivo.falta_do_objetivo(OPCIONAL, RESPOSTA_SEM_PERGUNTA) is None
    assert objetivo.falta_do_objetivo(CAPACIDADE, RESPOSTA_SEM_PERGUNTA) == objetivo.SEM_PERGUNTA


def test_duas_perguntas_seguem_valendo_com_a_opcional() -> None:
    texto = "O 16 é melhor. Qual capacidade prefere? Para quando seria a compra?"
    assert objetivo.falta_do_objetivo(OPCIONAL, texto) == objetivo.DUAS_PERGUNTAS


def test_pergunta_proibida_segue_valendo() -> None:
    assert objetivo.falta_do_objetivo(PROIBIDA, "Fechamos?") == objetivo.PERGUNTA_PROIBIDA
