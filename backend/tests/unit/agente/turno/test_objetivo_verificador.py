"""Verificador do objetivo do turno e montagem da situacao (spec 052, T2).

Caso real de 2026-12-17: a busca no estoque mandou "terminar com uma pergunta" e o gancho do nome
mandou perguntar o nome; a IA juntou as duas ("Como posso te chamar e quer conferir esse
modelo?"). O verificador do objetivo substitui o `pergunta_final` (spec 016, que COLAVA a frase
pronta da proxima pendencia): so confere a quantidade de perguntas e pede a reescrita; nunca cola
nem corta.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, objetivo
from app.application.config.modelos import PerfilLoja
from app.domain.estilo import FonteEstilo, PoliticaEmoji
from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import (
    Candidato,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    decidir,
)
from app.domain.registro import Registro
from app.domain.valores import Capacidade, ModeloAparelho

NOME = Objetivo(Passo.NOME, ModoResposta.NORMAL, "Como posso te chamar?", {}, None)
CAPACIDADE = Objetivo(Passo.CAPACIDADE, ModoResposta.NORMAL, "Qual capacidade prefere?", {}, None)
SEM_OBRIGACAO = Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, None)
CONTRAPROPOSTA = Objetivo(
    Passo.NENHUM, ModoResposta.NORMAL, None, {}, MotivoSemPergunta.CONTRAPROPOSTA
)
DESPEDIDA = Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, MotivoSemPergunta.DESPEDIDA)


def _ctx(
    *textos: str,
    alvo: Objetivo | None = None,
    nome_perfil: str | None = None,
    **extra: Any,
) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=textos or ("quero o iphone 17 pro",),
        hoje=date(2026, 12, 17),
        agora=datetime(2026, 12, 17, 15, 0, tzinfo=UTC),
        objetivo=alvo,
        nome_perfil=nome_perfil,
        **extra,
    )


def _estado(**campos: Any) -> EstadoAtendimento:
    return EstadoAtendimento(**campos)


async def _falta(
    texto: str, alvo: Objetivo | None, resultados: Sequence[dict[str, Any]] = ()
) -> str | None:
    return await objetivo.falta(_ctx(alvo=alvo), _estado(), texto, tuple(resultados))


# --- o verificador ---------------------------------------------------------------------------


def test_roda_no_lugar_do_pergunta_final() -> None:
    nomes = [v.__module__.rsplit(".", 1)[-1] for v in ganchos_padrao().verificadores]
    assert "objetivo" in nomes
    assert "pergunta_final" not in nomes
    assert "pergunta_final" not in [
        g.__module__.rsplit(".", 1)[-1] for g in ganchos_padrao().depois
    ]


async def test_sem_pergunta_nao_cola() -> None:
    """Pede a reescrita com a pergunta-modelo do objetivo; o codigo nao acrescenta nada."""
    nota = await _falta("Temos o iPhone 17 Pro de 256 GB.", CAPACIDADE)

    assert nota is not None
    assert 'sobre isto: "Qual capacidade prefere?"' in nota
    assert "única pergunta" in nota


async def test_sem_pergunta_no_nome_cobra_a_pergunta_do_nome() -> None:
    nota = await _falta("Oi! Temos o 17 Pro. Tudo bem?", NOME)  # "tudo bem?" e cortesia

    assert nota is not None and "Como posso te chamar?" in nota


async def test_com_a_pergunta_do_objetivo_nao_pede() -> None:
    assert await _falta("Temos o 17 Pro. Como posso te chamar?", NOME) is None
    assert await _falta("Qual capacidade você prefere?", CAPACIDADE) is None


async def test_pergunta_onde_o_objetivo_proibe_pede_a_reescrita() -> None:
    nota = await _falta("Faço por R$ 100 a menos. Fechamos assim?", CONTRAPROPOSTA)

    assert nota is not None and "nenhuma pergunta" in nota


async def test_proibe_e_sem_pergunta_esta_certo() -> None:
    assert await _falta("Faço por R$ 100 a menos.", CONTRAPROPOSTA) is None


async def test_sem_obrigacao_nao_cobra_pergunta() -> None:
    assert await _falta("Por nada, até mais!", SEM_OBRIGACAO) is None
    assert await _falta("Por nada! Quer ver outro modelo?", SEM_OBRIGACAO) is None


async def test_despedida_nao_cobra_nem_proibe() -> None:
    assert await _falta("Imagina, até logo!", DESPEDIDA) is None


async def test_sem_objetivo_no_contexto_nao_age() -> None:
    assert await _falta("Sem pergunta nenhuma.", None) is None


async def test_texto_vazio_nao_pede() -> None:
    assert await _falta("   ", CAPACIDADE) is None


async def test_mais_de_uma_pergunta_e_do_uma_pergunta_nao_deste() -> None:
    """O objetivo cobra UMA pergunta e ela esta la: a contagem a mais e do `uma_pergunta`."""
    assert await _falta("Qual capacidade? E qual cor?", CAPACIDADE) is None


# --- o codigo da falta (evento `objetivo_nao_cumprido`) --------------------------------------


def test_falta_do_objetivo_classifica() -> None:
    assert objetivo.falta_do_objetivo(CAPACIDADE, "Temos o 17 Pro.") == "sem_pergunta"
    assert objetivo.falta_do_objetivo(CONTRAPROPOSTA, "Faço por menos. Fechamos?") == (
        "pergunta_proibida"
    )
    assert objetivo.falta_do_objetivo(CAPACIDADE, "Qual capacidade? E qual cor?") == (
        "duas_perguntas"
    )
    assert objetivo.falta_do_objetivo(
        NOME, "Como posso te chamar e quer conferir esse modelo?"
    ) == ("duas_perguntas")
    assert objetivo.falta_do_objetivo(CAPACIDADE, "Qual capacidade prefere?") is None
    assert objetivo.falta_do_objetivo(SEM_OBRIGACAO, "Tudo certo.") is None
    assert objetivo.falta_do_objetivo(CAPACIDADE, "") is None


# --- a situacao do turno ---------------------------------------------------------------------


def test_situacao_do_primeiro_turno_sem_nome() -> None:
    s = objetivo.montar_situacao(_ctx(), _estado(), ())

    assert s.nome_conhecido is False
    assert s.nome_perguntado is False
    assert s.ritmo is Ritmo.DIRETO  # sem perfil de atendimento
    assert s.candidatos == ()
    assert decidir(s).passo is Passo.NOME


def test_nome_do_perfil_do_whatsapp_conta_como_conhecido() -> None:
    s = objetivo.montar_situacao(_ctx(nome_perfil="Marina Souza 🌸"), _estado(), ())

    assert s.nome_conhecido is True
    assert decidir(s).passo is not Passo.NOME


def test_nome_do_estado_conta_como_conhecido() -> None:
    assert objetivo.montar_situacao(_ctx(), _estado(nome_cliente="Marina"), ()).nome_conhecido


def test_handoff_acordo_e_despedida_viram_candidatos_sem_pergunta() -> None:
    handoff = objetivo.montar_situacao(_ctx(), _estado(handoff_solicitado=True), ())
    acordo = objetivo.montar_situacao(_ctx(), _estado(acordo={"valor": "x"}), ())
    despedida = objetivo.montar_situacao(_ctx("obrigado, valeu!"), _estado(), ())

    assert decidir(handoff).motivo is MotivoSemPergunta.HANDOFF
    assert decidir(acordo).motivo is MotivoSemPergunta.ACORDO
    assert decidir(despedida).motivo is MotivoSemPergunta.DESPEDIDA
    assert decidir(handoff).proibe_pergunta is True


def test_os_candidatos_chegam_na_ordem_e_depois_dos_de_parada() -> None:
    a = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
    b = Candidato(Passo.ACEITA_COR, "estoque", {"cor": "Azul"})
    s = objetivo.montar_situacao(
        _ctx(), _estado(nome_cliente="Marina", ultima_resposta_ia="Oi"), (a, b)
    )

    assert s.candidatos == (a, b)
    assert decidir(s).passo is Passo.ACEITA_COR  # vale o ultimo


def test_estilo_do_turno_vem_do_estado() -> None:
    estado = _estado(
        tom_resposta=Registro.INFORMAL.value,
        fonte_estilo=FonteEstilo.LOJA.value,
        emoji_resposta=PoliticaEmoji.UM.value,
    )
    s = objetivo.montar_situacao(_ctx(), estado, ())

    assert s.estilo is not None
    assert s.estilo.tom is Registro.INFORMAL and s.estilo.fonte is FonteEstilo.LOJA
    assert objetivo.montar_situacao(_ctx(), _estado(), ()).estilo is None


def test_formas_aceitas_vem_do_contexto() -> None:
    s = objetivo.montar_situacao(_ctx(formas_aceitas=("Pix", "débito")), _estado(), ())

    assert s.formas_aceitas == ("Pix", "débito")


def test_pendencia_ignorada_pelo_cliente_e_pulada() -> None:
    """Spec 010: a IA perguntou a capacidade, o cliente nao respondeu: o decisor pula."""
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    estado = _estado(
        ficha=ficha,
        nome_cliente="Marina",
        ultima_resposta_ia="Oi",
        perguntas_anteriores=("capacidade",),
    )
    s = objetivo.montar_situacao(_ctx("e as cores?"), estado, ())

    assert decidir(replace(s, pular=frozenset())).passo is Passo.CAPACIDADE
    assert s.pular  # a capacidade foi ignorada
    assert decidir(s).passo is not Passo.CAPACIDADE


def test_capacidade_respondida_nao_e_ignorada() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    estado = _estado(ficha=ficha, perguntas_anteriores=("capacidade",))

    assert objetivo.montar_situacao(_ctx("128gb"), estado, ()).pular == frozenset()
    com_cap = ficha.com_interesse(capacidade=Capacidade(128))
    assert objetivo.montar_situacao(_ctx(), _estado(ficha=com_cap), ()).pular == frozenset()


def test_origem_do_objetivo_para_o_rastro() -> None:
    estoque = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
    oferecer = Objetivo(Passo.OFERECER_EQUIVALENTE, ModoResposta.NORMAL, "?", {}, None)
    parada = Candidato(Passo.NENHUM, "despedida", motivo=MotivoSemPergunta.DESPEDIDA)

    assert objetivo.origem_do_objetivo(oferecer, (estoque,)) == "estoque"
    assert objetivo.origem_do_objetivo(NOME, (estoque,)) == "nome"
    assert objetivo.origem_do_objetivo(CAPACIDADE, (estoque,)) == "ficha"
    assert objetivo.origem_do_objetivo(DESPEDIDA, (parada,)) == "despedida"
    assert objetivo.origem_do_objetivo(SEM_OBRIGACAO, ()) == "nenhum"


def test_ferramentas_que_encerram_a_rodada() -> None:
    vendedor = objetivo.candidato_da_ferramenta("chamar_vendedor", erro=False)
    acordo = objetivo.candidato_da_ferramenta("fechar_acordo", erro=False)

    assert vendedor is not None and vendedor.motivo is MotivoSemPergunta.HANDOFF
    assert acordo is not None and acordo.motivo is MotivoSemPergunta.ACORDO
    assert objetivo.candidato_da_ferramenta("chamar_vendedor", erro=True) is None
    assert objetivo.candidato_da_ferramenta("consultar_estoque", erro=False) is None


def test_chamar_vendedor_que_so_avisou_nao_encerra_a_rodada() -> None:
    """Spec 080: o pedido fora de celular no meio da venda avisa o atendente e a IA segue."""
    so_avisou = {"status": "ok", "conversa_segue_com_voce": True}

    assert (
        objetivo.candidato_da_ferramenta("chamar_vendedor", erro=False, resultado=so_avisou) is None
    )
