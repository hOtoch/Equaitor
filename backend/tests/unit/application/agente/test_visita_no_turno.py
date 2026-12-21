"""Pedido de visita no turno (spec 073, EQ-562): o gancho de entrada e a situacao do decisor.

Caso real de 2026-12-21 (turno 4): com o unico iPhone 17 Pro 256GB Cosmic Orange oferecido, o
cliente escreveu "queria dar uma olhada nele pessoalmente, consigo ir ai amanha" e "?". O objetivo
seguiu a opcao unica do `consultar_estoque` e a IA perguntou de novo "Serve pra voce?". O dono
quer que a IA responda, combine o dia e a hora da visita e pare de qualificar a venda.

Aqui a loja e a demo (hoje 2026-11-20, sexta) e a opcao unica e o iPhone 16 128GB Preto.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ResumoRodada
from app.application.agente.turno import visita as gancho_visita
from app.application.agente.turno.objetivo import montar_situacao
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto
from app.domain.proximo_passo import Passo, decidir
from evals.passo.caso import carregar_casos, roteiro_do_caso
from evals.passo.executor import executar_passo
from tests.unit.application.agente.apoio_ferramentas import HOJE
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    RespostaRoteirizada,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

FALA_DO_CASO = "queria dar uma olhada nele pessoalmente, consigo ir ai amanha"
AMANHA = "2026-11-21"  # sabado
SERVE = "Serve pra você?"
HORA_DA_VISITA = "Que horas fica bom para você?"
DIA_E_HORA = "Que dia e horário fica bom para você vir à loja?"
RESPOSTA_ANTERIOR = (
    "No momento só tenho o iPhone 16 de 128GB na cor Preto, lacrado. Serve pra você?"
)
OFERECIDO = {
    "sku": "IP16-128-PRETO",
    "modelo": "iPhone 16",
    "capacidade_gb": 128,
    "condicao": "novo",
    "cor": "Preto",
    "preco_pix": "4830.00",
    "posicao": 1,
}


def _estado_do_turno_3(**mudancas: Any) -> EstadoAtendimento:
    """O fim do turno 3 do caso: a opcao unica oferecida e a pergunta "Serve pra voce?" no ar."""
    return replace(
        EstadoAtendimento(
            nome_cliente="Rafael",
            nome_perguntado=True,
            mensagens_cliente=3,
            estoque_consultado=True,
            oferecidos=(OFERECIDO,),
            ultima_resposta_ia=RESPOSTA_ANTERIOR,
        ),
        **mudancas,
    )


def _visita_marcada(**mudancas: Any) -> dict[str, Any]:
    visita = {
        "data": AMANHA,
        "hora": "10:00",
        "periodo": None,
        "aparelho": "iPhone 16 128GB Preto",
        "sku": "IP16-128-PRETO",
        "lembrete_em": None,
        "lembrete_enviado": False,
        "cancelada": False,
        "aviso_pendente": False,
    }
    return {**visita, **mudancas}


def _consulta_opcao_unica(id_: str = "c1") -> RespostaRoteirizada:
    entrada = {"modelo": "iPhone 16", "capacidade": "128GB", "cor": "Preto"}
    return RespostaRoteirizada(chamadas=[chamada(id_, "consultar_estoque", entrada)])


def _marca(hora: str | None, id_: str = "v1") -> RespostaRoteirizada:
    entrada = {"data": AMANHA, "hora": hora, "periodo": None, "cancelar": None}
    return RespostaRoteirizada(chamadas=[chamada(id_, "marcar_visita", entrada)])


class _Turno:
    """Um turno inteiro pelo `ProcessarConversa`, com a cadeia padrao de ganchos (sem a abertura e
    sem a reescrita) e um observador que guarda o resumo da rodada."""

    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, roteiro: list[Any], estado: EstadoAtendimento, *falas: str) -> Cenario:
        async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
            self.resumos.append(resumo)

        ganchos = replace(ganchos_sem_troca_presumida(), observador=observar)
        c = await criar_cenario(roteiro, ganchos=ganchos)
        await c.atendimento.salvar(c.loja_id, c.lead_id, estado)
        for fala in falas:
            c.cliente_diz(fala)
        await c.caso(c.conversa_id)
        return c

    @property
    def objetivo(self) -> dict[str, Any]:
        """O objetivo final da rodada, como vai para o rastro."""
        return next(p for t, p in self.resumos[-1].eventos if t == "objetivo_do_turno")


def _objetivo_apos_as_ferramentas(c: Cenario) -> str:
    """O texto do objetivo que veio com o ultimo resultado de ferramenta (o que a IA le antes de
    escrever)."""
    return str(resultados_json(c.llm.chamadas[-1].mensagens[-1])[-1]["objetivo"])


def _lido_pela_ia(c: Cenario) -> str:
    """Os textos que o LLM recebeu na 1a chamada do turno (a mensagem de estado esta aqui)."""
    return "\n".join(
        b.texto for m in c.llm.chamadas[0].mensagens for b in m.blocos if isinstance(b, BlocoTexto)
    )


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


# --- o caso de 2026-12-21 ----------------------------------------------------------------------


async def test_caso_2026_12_21_quer_ver_pessoalmente_vira_horario_da_visita() -> None:
    """2026-12-21, turno 4: a IA registrou a data (amanha), consultou o estoque (opcao unica) e
    perguntou de novo "Serve pra voce?". Agora o objetivo e a hora da visita, e nao a opcao."""
    compra = {"data_prevista": AMANHA, "tipo_pagamento": None}
    turno = _Turno()
    c = await turno(
        [
            RespostaRoteirizada(chamadas=[chamada("d1", "registrar_compra", compra)]),
            _consulta_opcao_unica(),
            texto("Pode sim! Que horas fica bom para você?"),
        ],
        _estado_do_turno_3(),
        FALA_DO_CASO,
        "?",
    )

    assert (await _estado(c)).visita_pedida
    assert turno.objetivo["passo"] == Passo.HORARIO_VISITA.value
    assert turno.objetivo["pergunta_opcional"] is False  # a hora da visita e cobrada
    do_estoque = _objetivo_apos_as_ferramentas(c)
    assert HORA_DA_VISITA in do_estoque and SERVE not in do_estoque
    lido = _lido_pela_ia(c)
    assert HORA_DA_VISITA in lido
    assert gancho_visita.NOTA_VISITA in lido


async def test_falta_hora_pede_a_hora_na_mesma_rodada() -> None:
    """`marcar_visita` com `falta_hora` ja marca a hora como perguntada: a pergunta ainda precisa
    sair nesta rodada."""
    turno = _Turno()
    c = await turno(
        [_marca(None), texto("Pode sim! Que horas fica bom para você?")],
        _estado_do_turno_3(),
        FALA_DO_CASO,
    )

    assert (await _estado(c)).hora_visita_perguntada
    assert HORA_DA_VISITA in _objetivo_apos_as_ferramentas(c)
    assert turno.objetivo["passo"] == Passo.HORARIO_VISITA.value
    assert turno.objetivo["pergunta_opcional"] is False


async def test_hora_fora_do_funcionamento_depois_de_perguntada_pede_outra() -> None:
    """A hora ja foi perguntada e o cliente respondeu com uma hora que a loja recusa: o objetivo
    continua pedindo o horario (nao e "nada a perguntar")."""
    turno = _Turno()
    c = await turno(
        [_marca("22:00"), texto("Nesse horário a loja está fechada. Que horas fica bom?")],
        _estado_do_turno_3(visita_pedida=True, hora_visita_perguntada=True),
        "amanha as 22h",
    )

    assert (await _estado(c)).visita is None
    assert turno.objetivo["passo"] == Passo.HORARIO_VISITA.value
    assert turno.objetivo["pergunta_opcional"] is False


async def test_visita_marcada_nesta_rodada_nao_pergunta_mais_nada() -> None:
    turno = _Turno()
    c = await turno(
        [_marca("10:00"), texto("Combinado, te espero amanhã às 10h!")],
        _estado_do_turno_3(),
        "eu vou dar uma olhada amanha as 10 ok",
    )

    assert (await _estado(c)).visita is not None
    assert turno.objetivo["passo"] == Passo.NENHUM.value


async def test_turno_depois_da_visita_marcada_so_responde() -> None:
    estado = _estado_do_turno_3(visita_pedida=True, visita=_visita_marcada())
    turno = _Turno()
    c = await turno(
        [_consulta_opcao_unica(), texto("No pix o valor eu confirmo aqui na loja.")],
        estado,
        "quanto fica no pix?",
    )

    assert turno.objetivo["passo"] == Passo.NENHUM.value
    lido = _lido_pela_ia(c)
    assert gancho_visita.NOTA_VISITA not in lido
    assert gancho_visita.NOTA_VISITA_PENDENTE not in lido


async def test_visita_pendente_lembra_a_ia_de_marcar() -> None:
    """A resposta ao "que horas?" nao traz as palavras da intencao: a nota curta lembra a IA da
    ferramenta e o objetivo segue na visita."""
    turno = _Turno()
    c = await turno(
        [texto("Que horas fica bom para você?")],
        _estado_do_turno_3(visita_pedida=True),
        "ainda nao sei",
    )

    assert gancho_visita.NOTA_VISITA_PENDENTE in _lido_pela_ia(c)
    assert turno.objetivo["passo"] == Passo.HORARIO_VISITA.value


async def test_pergunta_de_horario_nao_e_pedido_de_visita() -> None:
    turno = _Turno()
    c = await turno(
        [texto("A loja abre das 9h às 18h.")], _estado_do_turno_3(), "que horas vocês abrem?"
    )

    assert not (await _estado(c)).visita_pedida
    assert turno.objetivo["passo"] != Passo.HORARIO_VISITA.value
    assert gancho_visita.NOTA_VISITA not in _lido_pela_ia(c)


# --- o gancho ----------------------------------------------------------------------------------


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=HOJE,
        agora=datetime(2026, 11, 20, 15, 0, tzinfo=UTC),
    )


async def test_gancho_liga_a_visita_pedida() -> None:
    r = await gancho_visita.processar(_ctx("posso ir ai?", "?"), EstadoAtendimento())

    assert r.estado.visita_pedida
    assert r.notas == (gancho_visita.NOTA_VISITA,)


async def test_pedido_confirmado_e_retirada_e_nao_visita() -> None:
    estado = EstadoAtendimento(pedido_confirmado=True)

    r = await gancho_visita.processar(_ctx("vou passar ai amanha"), estado)

    assert r.estado == estado and not r.notas


async def test_visita_desmarcada_pode_ser_pedida_de_novo() -> None:
    estado = EstadoAtendimento(visita=_visita_marcada(cancelada=True))

    r = await gancho_visita.processar(_ctx("posso passar ai pra ver?"), estado)

    assert r.estado.visita_pedida
    assert r.notas == (gancho_visita.NOTA_VISITA,)


async def test_sem_intencao_e_sem_visita_pedida_o_estado_nao_muda() -> None:
    estado = EstadoAtendimento()

    r = await gancho_visita.processar(_ctx("quanto custa o iphone 16?"), estado)

    assert r.estado == estado and not r.notas


# --- a situacao do decisor ---------------------------------------------------------------------


def _objetivo(estado: EstadoAtendimento, *textos: str) -> str | None:
    return decidir(montar_situacao(_ctx(*textos), estado, ())).pergunta_modelo


def test_dia_dito_na_fala_ou_na_ficha_pergunta_so_a_hora() -> None:
    estado = EstadoAtendimento(visita_pedida=True, nome_perguntado=True)
    com_data = replace(estado, ficha=estado.ficha.com(data_prevista_compra=HOJE))

    assert _objetivo(estado, "posso ir ai sabado?") == HORA_DA_VISITA
    assert _objetivo(com_data, "posso ir ai?") == HORA_DA_VISITA
    assert _objetivo(estado, "posso ir ai?") == DIA_E_HORA
    assert _objetivo(estado, "quando posso ir ai?") == DIA_E_HORA  # "quando" nao e um dia


def test_hora_ja_perguntada_com_o_dia_dito_nao_pergunta_de_novo() -> None:
    estado = EstadoAtendimento(visita_pedida=True, hora_visita_perguntada=True)

    assert _objetivo(estado, "amanha, nao sei a hora") is None


def test_visita_desmarcada_nao_conta_como_marcada() -> None:
    estado = EstadoAtendimento(visita_pedida=True, visita=_visita_marcada(cancelada=True))

    assert _objetivo(estado, "posso ir ai?") == DIA_E_HORA


# --- a resposta ao "que horas?" (EQ-559) -------------------------------------------------------


def _perguntada() -> EstadoAtendimento:
    """O estado depois do `falta_hora`: a hora perguntada e o dia como data da compra."""
    ficha = EstadoAtendimento().ficha.com(data_prevista_compra=date(2026, 11, 21))
    return _estado_do_turno_3(visita_pedida=True, hora_visita_perguntada=True, ficha=ficha)


async def test_nao_sei_a_hora_marca_com_o_dia() -> None:
    turno = _Turno()
    c = await turno(
        [_marca(None), texto("Combinado, te espero amanhã!")], _perguntada(), "nao sei a hora"
    )

    visita = (await _estado(c)).visita
    assert visita is not None and visita["data"] == AMANHA and visita["hora"] is None
    assert turno.objetivo["passo"] == Passo.NENHUM.value


async def test_hora_ja_perguntada_a_nota_manda_marcar_sem_perguntar_de_novo() -> None:
    turno = _Turno()
    c = await turno([texto("Combinado, te espero amanhã!")], _perguntada(), "qualquer hora")

    assert gancho_visita.NOTA_HORA_JA_PERGUNTADA in _lido_pela_ia(c)
    assert turno.objetivo["passo"] == Passo.NENHUM.value


# --- desistir antes de marcar (EQ-559) ---------------------------------------------------------


async def test_desistir_antes_de_marcar_nao_pede_mais_o_horario() -> None:
    cancela = {"data": None, "hora": None, "periodo": None, "cancelar": True}
    turno = _Turno()
    c = await turno(
        [
            RespostaRoteirizada(chamadas=[chamada("x1", "marcar_visita", cancela)]),
            texto("Tudo bem, fico à disposição."),
        ],
        _perguntada(),
        "nao vou poder ir ai",
    )

    assert not (await _estado(c)).visita_pedida
    assert turno.objetivo["passo"] != Passo.HORARIO_VISITA.value


# --- visita que ja passou (EQ-559) -------------------------------------------------------------

ONTEM = "2026-11-19"


def _visita_passada() -> EstadoAtendimento:
    return _estado_do_turno_3(
        visita_pedida=True, hora_visita_perguntada=True, visita=_visita_marcada(data=ONTEM)
    )


async def test_visita_passada_nao_segura_o_objetivo() -> None:
    """Dias depois da visita o objetivo do lead seguia `nenhum` para sempre."""
    turno = _Turno()
    c = await turno(
        [texto("Tem sim! Você tem algum aparelho para dar na troca?")],
        _visita_passada(),
        "e o iphone 16, ainda tem?",
    )

    assert turno.objetivo["passo"] not in (Passo.NENHUM.value, Passo.HORARIO_VISITA.value)
    estado = await _estado(c)
    assert not estado.visita_pedida and not estado.hora_visita_perguntada
    assert gancho_visita.NOTA_VISITA_PENDENTE not in _lido_pela_ia(c)


async def test_nova_visita_depois_da_passada_fica_pedida_nos_turnos_seguintes() -> None:
    primeiro = await gancho_visita.processar(_ctx("posso ir ai?"), _visita_passada())
    assert primeiro.estado.visita_pedida and not primeiro.estado.hora_visita_perguntada
    assert _objetivo(primeiro.estado, "posso ir ai?") == DIA_E_HORA

    segundo = await gancho_visita.processar(_ctx("deixa eu ver"), primeiro.estado)
    assert segundo.estado.visita_pedida
    assert segundo.notas == (gancho_visita.NOTA_VISITA_PENDENTE,)


def test_so_a_visita_de_hoje_em_diante_conta_como_marcada() -> None:
    passada = EstadoAtendimento(visita_pedida=True, visita=_visita_marcada(data=ONTEM))
    de_hoje = replace(passada, visita=_visita_marcada(data=HOJE.isoformat()))

    assert _objetivo(passada, "posso ir ai?") == DIA_E_HORA
    assert _objetivo(de_hoje, "posso ir ai?") is None
    # a data da compra que a visita passada deixou nao e o dia da nova visita
    ficha = passada.ficha.com(data_prevista_compra=HOJE - timedelta(days=1))
    assert _objetivo(replace(passada, ficha=ficha), "posso ir ai?") == DIA_E_HORA


# --- o pedido que nao vira visita (EQ-559) -----------------------------------------------------


FORA_DO_ASSUNTO = "na verdade quero comprar pelo whatsapp e receber em casa"
OUTRO_ASSUNTO = "meu irmao tambem esta precisando de um celular"


async def test_dois_turnos_sem_falar_da_visita_desligam_o_pedido() -> None:
    """Um pedido que nao vira visita (ou um falso positivo) prendia o objetivo no horario da visita
    em todos os turnos seguintes."""
    estado = EstadoAtendimento(visita_pedida=True, hora_visita_perguntada=True)

    um = await gancho_visita.processar(_ctx(FORA_DO_ASSUNTO), estado)
    assert um.estado.visita_pedida and um.notas

    dois = await gancho_visita.processar(_ctx(OUTRO_ASSUNTO), um.estado)
    assert not dois.estado.visita_pedida and not dois.estado.hora_visita_perguntada
    assert not dois.notas
    assert dois.estado.turnos_sem_falar_da_visita == 0


@pytest.mark.parametrize(
    "fala",
    [
        "quanto fica no pix?",
        "e em 12x?",
        "e em 12x",
        "quanto custa o iphone 16",
        "qual a garantia",
        "quais cores voces tem",
        "como funciona a troca",
        "tem o azul",
        "da pra parcelar",
        "aceita cartao",
        "parcela em quantas vezes",
        "e o valor no debito",
        "esse e lacrado?",
    ],
)
async def test_pergunta_do_cliente_mantem_o_pedido_de_visita(fala: str) -> None:
    """Revisao 1 do PR #511: a IA responde o que o cliente perguntar e volta a combinar a visita
    (PRD, "Como deve funcionar", 2); a pergunta nao conta para desligar o pedido."""
    estado = EstadoAtendimento(visita_pedida=True, turnos_sem_falar_da_visita=1)

    r = await gancho_visita.processar(_ctx(fala), estado)

    assert r.estado.visita_pedida and r.estado.turnos_sem_falar_da_visita == 0
    assert r.notas == (gancho_visita.NOTA_VISITA_PENDENTE,)


async def test_perguntas_de_preco_e_parcela_nao_derrubam_o_pedido_de_visita() -> None:
    """Revisao 1 do PR #511: depois de "consigo ir ai amanha", "quanto fica no pix?" e "e em 12x?"
    desligavam o pedido e o objetivo voltava para a qualificacao da venda."""
    resumos: list[ResumoRodada] = []

    async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        resumos.append(resumo)

    c = await criar_cenario(
        [
            texto("Pode sim! Que horas fica bom para você?"),
            texto("No pix fica R$ 4.830,00. Que horas fica bom para você?"),
            texto("Parcelamos sim. Que horas fica bom para você?"),
        ],
        ganchos=replace(ganchos_sem_troca_presumida(), observador=observar),
    )
    await c.atendimento.salvar(c.loja_id, c.lead_id, _estado_do_turno_3())

    for fala in (FALA_DO_CASO, "quanto fica no pix?", "e em 12x?"):
        await c.turno(fala)
        assert (await _estado(c)).visita_pedida, fala
        objetivo = next(p for t, p in resumos[-1].eventos if t == "objetivo_do_turno")
        assert objetivo["passo"] == Passo.HORARIO_VISITA.value, fala


@pytest.mark.parametrize(
    "fala",
    [
        "amanha eu vejo",
        "umas 15h",
        "as 15",
        "de tarde",
        "qualquer hora",
        "onde fica a loja?",
        "que horas voces abrem?",
        "semana que vem",
        "vou aí",
        "posso ir ai?",
    ],
)
async def test_falar_da_visita_zera_a_contagem(fala: str) -> None:
    estado = EstadoAtendimento(visita_pedida=True, turnos_sem_falar_da_visita=1)

    r = await gancho_visita.processar(_ctx(fala), estado)

    assert r.estado.visita_pedida and r.estado.turnos_sem_falar_da_visita == 0


async def test_a_resposta_ao_que_horas_nao_desliga_o_pedido() -> None:
    """O turno seguinte a pergunta da hora ainda e a visita, mesmo sem citar dia ou hora."""
    r = await gancho_visita.processar(_ctx("ainda nao sei"), _perguntada())

    assert r.estado.visita_pedida and r.estado.hora_visita_perguntada


async def test_pedido_novo_nao_herda_a_contagem_antiga() -> None:
    estado = EstadoAtendimento(turnos_sem_falar_da_visita=1)

    r = await gancho_visita.processar(_ctx("quanto custa o iphone 16?"), estado)

    assert r.estado.turnos_sem_falar_da_visita == 0


async def test_pela_conversa_o_objetivo_volta_ao_normal_no_segundo_turno() -> None:
    resumos: list[ResumoRodada] = []

    async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        resumos.append(resumo)

    c = await criar_cenario(
        [texto("Entendi, vamos ver isso."), texto("Que bom, fico feliz em ajudar.")],
        ganchos=replace(ganchos_sem_troca_presumida(), observador=observar),
    )
    await c.atendimento.salvar(c.loja_id, c.lead_id, _estado_do_turno_3(visita_pedida=True))

    await c.turno(FORA_DO_ASSUNTO)
    assert (await _estado(c)).turnos_sem_falar_da_visita == 1
    await c.turno(OUTRO_ASSUNTO)

    assert not (await _estado(c)).visita_pedida
    objetivo = next(p for t, p in resumos[-1].eventos if t == "objetivo_do_turno")
    assert objetivo["passo"] != Passo.HORARIO_VISITA.value


def test_a_contagem_vai_e_volta_pelo_dict_e_estado_antigo_le_zero() -> None:
    estado = EstadoAtendimento(visita_pedida=True, turnos_sem_falar_da_visita=1)

    assert EstadoAtendimento.de_dict(estado.para_dict()) == estado
    assert EstadoAtendimento.de_dict({}).turnos_sem_falar_da_visita == 0


# --- o caso do eval de passo -------------------------------------------------------------------


async def test_caso_do_eval_reprova_a_resposta_real_e_a_sem_pergunta_de_hora() -> None:
    """`visita_na_loja_t4`: o roteiro do caso passa; a resposta real de 2026-12-21 (anonimizada) e
    uma resposta que nao pergunta a hora reprovam."""
    caso = next(c for c in carregar_casos() if c.id == "visita_na_loja_t4")
    real = (
        "Pode sim, Rafael! Amanhã, terça-feira, a loja abre das 9h às 19h. No momento, só temos o "
        "iPhone 17 Pro de 256GB Cosmic Orange lacrado. Serve pra você?"
    )
    sem_hora = "Pode vir sim, Rafael! Você prefere o preto ou o azul?"

    certo = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert certo.erro is None
    assert all(c.passou for c in certo.checagens), certo.checagens
    for resposta in (real, sem_hora):
        errado = replace(caso, roteiro_fake=({"texto": resposta},))
        r = await executar_passo(errado, FakeLLM(roteiro_do_caso(errado)))
        assert any(not c.passou for c in r.checagens), resposta
