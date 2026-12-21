"""Ferramenta `marcar_visita` (spec 073, EQ-561).

Caso real de 2026-12-21 (turno 5): o cliente disse "eu vou dar uma olhada amanha as 15 ok". A IA
chamou `agendar_retirada` (modo loja), que recusou porque o pedido nao estava confirmado; a visita
nao ficou registrada, o vendedor nao foi avisado e o aparelho de interesse (o iPhone 17 Pro 256GB
Cosmic Orange oferecido) nao entrou na ficha. Hoje, 2026-12-21, e segunda-feira, 11h em Brasilia.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime, time
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento, fatos_do_lead
from app.application.handoff import (
    MOTIVO_VISITA_MARCADA,
    montar_resumo_estruturado,
    texto_do_aviso_da_visita,
)
from app.domain.horario_ia import FaixaIa, HorarioIa
from app.domain.kanban import Etapa, calcular_etapa
from app.domain.repeticao import AssuntoPergunta
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    ITENS_PADRAO,
    Ambiente,
    EstoqueFora,
    criar_ambiente,
    item,
    na_rodada,
)
from tests.unit.application.agente.apoio_processar import (
    RespostaRoteirizada,
    chamada,
    criar_cenario,
    texto,
)

HOJE = date(2026, 12, 21)
AGORA_UTC = datetime(2026, 12, 21, 14, 0, tzinfo=UTC)  # 11h em Brasilia
AMANHA = "2026-12-22"  # terca: a loja demo abre das 9h as 18h
DOMINGO = "2026-12-27"
FALA_DO_CASO = "eu vou dar uma olhada amanha as 15 ok"
APARELHO = "iPhone 17 Pro 256GB Cosmic Orange"

ITEM_17_PRO = item("IP17P-256-LAR", "iPhone 17 Pro", 256, "Cosmic Orange", 9000)
MOSTRADO = {"rotulo": APARELHO, "sku": "IP17P-256-LAR"}


def _visita(**kw: Any) -> dict[str, Any]:
    base = {"data": AMANHA, "hora": "15:00", "periodo": None, "cancelar": None}
    return {**base, **kw}


async def _amb(fala: str | None = FALA_DO_CASO, horario_ia: HorarioIa | None = None) -> Ambiente:
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_17_PRO], hoje=HOJE)

    async def _horario() -> HorarioIa | None:
        return horario_ia

    return replace(
        amb,
        ctx=replace(amb.ctx, agora=lambda: AGORA_UTC, fala_do_cliente=fala, horario_ia=_horario),
    )


def _estado_do_caso() -> EstadoAtendimento:
    """O estado do turno 5: o 17 Pro foi o ultimo aparelho mostrado (opcao unica do
    `consultar_estoque`), e a ficha nao tem o aparelho."""
    return EstadoAtendimento(ultimo_mostrado=MOSTRADO)


# --- o caso de 2026-12-21 ----------------------------------------------------------------------


async def test_caso_2026_12_21_marca_a_visita_avisa_e_move_o_lead() -> None:
    amb = await _amb()
    r = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())

    assert not r.erro, r.conteudo
    assert r.conteudo["status"] == "marcada"
    assert r.conteudo["endereco"]
    assert r.conteudo["horario_da_loja"]
    visita = r.estado.visita
    assert visita is not None
    assert visita["data"] == AMANHA and visita["hora"] == "15:00" and visita["periodo"] is None
    assert visita["aparelho"] == APARELHO and visita["sku"] == "IP17P-256-LAR"
    assert visita["lembrete_em"] == datetime(2026, 12, 22, 13, 0).isoformat()
    assert visita["lembrete_enviado"] is False and visita["cancelada"] is False
    assert visita["aviso_pendente"] is True  # o fim da rodada avisa o vendedor, sem transferir
    assert r.estado.visita_pedida is True
    assert not r.estado.handoff_solicitado  # a conversa segue com a IA
    assert [e["tipo"] for e in r.eventos] == ["visita_marcada", "ferramenta"]
    assert fatos_do_lead(r.estado).handoff_realizado
    assert calcular_etapa(Etapa.NOVO_CONTATO, fatos_do_lead(r.estado)) is Etapa.COM_O_VENDEDOR


async def test_o_dia_da_visita_vira_a_data_da_compra() -> None:
    amb = await _amb()
    r = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    assert r.estado.ficha.data_prevista_compra == date(2026, 12, 22)


async def test_aparelho_confirmado_na_ficha_vale_mais_que_o_mostrado() -> None:
    amb = await _amb()
    ficha = EstadoAtendimento().ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(128),
        cor="Preto",
        sku_estoque_confirmado="IP16-128-PRETO",
    )
    estado = replace(_estado_do_caso(), ficha=ficha)
    r = await amb.rodar("marcar_visita", _visita(), estado)
    assert r.estado.visita is not None
    assert r.estado.visita["aparelho"] == "iPhone 16 128GB Preto"
    assert r.estado.visita["sku"] == "IP16-128-PRETO"


async def test_sem_mostrado_usa_o_modelo_da_ficha_e_sem_nada_fica_sem_aparelho() -> None:
    amb = await _amb()
    ficha = EstadoAtendimento().ficha.com_interesse(modelo=ModeloAparelho.de("iPhone 15"))
    r = await amb.rodar("marcar_visita", _visita(), EstadoAtendimento(ficha=ficha))
    assert r.estado.visita is not None and r.estado.visita["aparelho"] == "iPhone 15"
    vazio = await amb.rodar("marcar_visita", _visita(), EstadoAtendimento())
    assert vazio.estado.visita is not None and vazio.estado.visita["aparelho"] is None


# --- o aparelho de interesse: o ultimo mostrado (EQ-559) ---------------------------------------


async def test_caso_2026_12_21_nem_o_17_sem_prova_do_modelo_chega_ao_aviso() -> None:
    """2026-12-21 (turnos 3 e 5, anonimizado): "nem o 17?" e a IA consultou o "iPhone 17 Pro",
    mostrando a opcao unica. A fala nao prova o modelo, a oferta nao ia para o estado e o aviso ao
    vendedor saia com "aparelho ainda nao definido" quando o cliente marcou a visita."""
    amb = await criar_ambiente([ITEM_17_PRO], hoje=HOJE)
    consulta = na_rodada(amb, "turno-3", "nem o 17?")
    c = await consulta.rodar("consultar_estoque", {"modelo": "iPhone 17 Pro"}, EstadoAtendimento())
    assert c.conteudo["etapa"] == "opcao_unica", c.conteudo

    turno5 = replace(amb.ctx, agora=lambda: AGORA_UTC, fala_do_cliente=FALA_DO_CASO)
    r = await replace(amb, ctx=turno5).rodar("marcar_visita", _visita(), c.estado)

    visita = r.estado.visita
    assert visita is not None, r.conteudo
    assert visita["aparelho"] == APARELHO and visita["sku"] == "IP17P-256-LAR"
    assert APARELHO in texto_do_aviso_da_visita(visita)
    # mostrar nao e escolher: a ficha segue sem aparelho (spec 069)
    assert r.estado.ficha.interesse.modelo is None
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_recomendacao_depois_da_opcao_unica_vale_o_principal() -> None:
    """A opcao unica antiga ganhava da lista mais nova: a recomendacao nao limpava a oferta."""
    amb = await _amb()
    c = await na_rodada(amb, "turno-3", "tem o 17 pro?").rodar(
        "consultar_estoque", {"modelo": "iPhone 17 Pro"}, EstadoAtendimento()
    )
    assert c.estado.ultimo_mostrado == MOSTRADO
    rec = await na_rodada(amb, "turno-4", "tenho 4 mil reais").rodar(
        "recomendar_aparelho", {"orcamento_max": "4 mil reais"}, c.estado
    )
    principal = rec.conteudo["principal"]
    assert principal["sku"] != "IP17P-256-LAR"

    r = await amb.rodar("marcar_visita", _visita(), rec.estado)

    assert r.estado.visita is not None
    assert r.estado.visita["sku"] == principal["sku"]
    assert r.estado.visita["aparelho"].startswith(principal["modelo"])


async def test_sugestao_de_entrada_mostra_o_primeiro_da_lista() -> None:
    amb = await _amb()
    estado = EstadoAtendimento(perguntas_anteriores=(AssuntoPergunta.ORCAMENTO.value,))
    r = await amb.rodar("recomendar_aparelho", {}, estado)
    assert r.conteudo["status"] == "sugestao_de_entrada", r.conteudo
    assert r.estado.ultimo_mostrado is not None
    assert r.estado.ultimo_mostrado["sku"] == r.conteudo["opcoes"][0]["sku"]


async def test_confirmar_item_vira_o_ultimo_mostrado() -> None:
    amb = await _amb("quero o iPhone 13 azul de 128 seminovo")
    estado = EstadoAtendimento(ultimo_mostrado=MOSTRADO)
    r = await amb.rodar("confirmar_item", {"sku": "IP13-128-AZUL"}, estado)
    assert not r.erro, r.conteudo
    assert r.estado.ultimo_mostrado == {
        "rotulo": "iPhone 13 128GB Azul (seminovo)",
        "sku": "IP13-128-AZUL",
    }


async def test_opcao_confirmada_na_consulta_vira_o_ultimo_mostrado() -> None:
    amb = await _amb("quero o iPhone 17 Pro de 256 Cosmic Orange")
    r = await amb.rodar(
        "consultar_estoque",
        {"modelo": "iPhone 17 Pro", "capacidade": "256GB", "cor": "Cosmic Orange"},
        EstadoAtendimento(),
    )
    assert r.conteudo["sku_confirmado"] == "IP17P-256-LAR", r.conteudo
    assert r.estado.ultimo_mostrado == MOSTRADO


async def test_consulta_que_so_lista_etapas_mantem_o_ultimo_mostrado() -> None:
    amb = await _amb("e o 16?")
    estado = EstadoAtendimento(ultimo_mostrado=MOSTRADO)
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone 16"}, estado)
    assert r.conteudo["etapa"] == "capacidades", r.conteudo
    assert r.estado.ultimo_mostrado == MOSTRADO


async def test_a_visita_nao_depende_do_estoque_no_ar() -> None:
    amb = await _amb()
    amb = replace(amb, ctx=replace(amb.ctx, estoque=EstoqueFora()))
    r = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    assert r.estado.visita is not None and r.estado.visita["aparelho"] == APARELHO


# --- validacao pela grade da loja --------------------------------------------------------------


@pytest.mark.parametrize(
    ("entrada", "fala"),
    [
        (_visita(hora="20:00"), "amanha as 20h"),  # fora do horario (a loja fecha as 18h)
        (_visita(data=DOMINGO, hora="10:00"), "domingo as 10h"),  # loja fechada
        (_visita(data="2026-12-20", hora="10:00"), "ontem as 10h"),  # passado
    ],
)
async def test_fora_do_horario_ou_dia_fechado_recusa_com_a_sugestao(
    entrada: dict[str, Any], fala: str
) -> None:
    amb = await _amb(fala)
    r = await amb.rodar("marcar_visita", entrada, _estado_do_caso())
    assert not r.erro
    assert r.conteudo["status"] == "recusada"
    assert r.conteudo["sugestao"]
    assert r.estado.visita is None and not r.estado.visita_pedida
    assert [e["tipo"] for e in r.eventos] == ["ferramenta"]
    assert r.estado.ficha.data_prevista_compra is None


# --- hora perguntada uma vez -------------------------------------------------------------------


async def test_sem_hora_e_sem_periodo_pergunta_uma_vez_e_depois_marca_so_com_o_dia() -> None:
    amb = await _amb("vou passar ai amanha")
    primeira = await amb.rodar("marcar_visita", _visita(hora=None), _estado_do_caso())
    assert primeira.conteudo["status"] == "falta_hora"
    assert primeira.estado.hora_visita_perguntada is True
    assert primeira.estado.visita is None

    segunda = await amb.rodar("marcar_visita", _visita(hora=None), primeira.estado)
    assert segunda.conteudo["status"] == "marcada"
    visita = segunda.estado.visita
    assert visita is not None and visita["hora"] is None and visita["periodo"] is None
    assert visita["lembrete_em"] == datetime(2026, 12, 22, 9, 0).isoformat()


async def test_so_o_periodo_pergunta_a_hora_uma_vez_e_depois_marca_o_periodo() -> None:
    """EQ-559: "amanha a tarde" marcava direto, sem perguntar a hora."""
    entrada = _visita(hora=None, periodo="tarde")
    amb = await _amb("amanha a tarde eu passo ai")
    primeira = await amb.rodar("marcar_visita", entrada, _estado_do_caso())
    assert primeira.conteudo["status"] == "falta_hora"
    assert primeira.estado.hora_visita_perguntada is True
    assert primeira.estado.visita is None

    resposta = await _amb("nao sei, a tarde")
    r = await resposta.rodar("marcar_visita", entrada, primeira.estado)
    assert r.conteudo["status"] == "marcada"
    assert r.estado.visita is not None and r.estado.visita["periodo"] == "tarde"
    assert r.estado.visita["lembrete_em"] == datetime(2026, 12, 22, 13, 0).isoformat()


async def test_periodo_num_dia_fechado_recusa_sem_perguntar_a_hora() -> None:
    amb = await _amb("domingo a tarde")
    r = await amb.rodar(
        "marcar_visita", _visita(data=DOMINGO, hora=None, periodo="tarde"), _estado_do_caso()
    )
    assert r.conteudo["status"] == "recusada"
    assert not r.estado.hora_visita_perguntada


# --- a resposta ao "que horas?" (EQ-559) -------------------------------------------------------


async def _depois_de_perguntar_a_hora() -> EstadoAtendimento:
    amb = await _amb("vou passar ai amanha")
    r = await amb.rodar("marcar_visita", _visita(hora=None), _estado_do_caso())
    assert r.conteudo["status"] == "falta_hora"
    return r.estado


async def test_falta_hora_ja_liga_a_visita_pedida() -> None:
    assert (await _depois_de_perguntar_a_hora()).visita_pedida


@pytest.mark.parametrize("fala", ["nao sei a hora", "qualquer hora", "ainda nao sei"])
async def test_resposta_sem_hora_marca_com_o_dia(fala: str) -> None:
    """A resposta ao pedido de hora nao cita dia nem hora: a ferramenta recusava e a visita nunca
    era marcada. A IA reenvia a mesma data."""
    estado = await _depois_de_perguntar_a_hora()
    amb = await _amb(fala)
    r = await amb.rodar("marcar_visita", _visita(hora=None), estado)

    assert not r.erro, r.conteudo
    assert r.conteudo["status"] == "marcada"
    visita = r.estado.visita
    assert visita is not None and visita["data"] == AMANHA and visita["hora"] is None


async def test_resposta_so_com_o_numero_da_hora_marca_a_hora() -> None:
    estado = await _depois_de_perguntar_a_hora()
    amb = await _amb("15")
    r = await amb.rodar("marcar_visita", _visita(), estado)
    assert not r.erro, r.conteudo
    assert r.estado.visita is not None and r.estado.visita["hora"] == "15:00"


@pytest.mark.parametrize(
    ("fala", "hora"),
    [
        ("nao sei a hora", "10:00"),  # hora inventada pelo modelo
        ("nao vou mais", None),  # desistiu: nao marca
    ],
)
async def test_resposta_ao_pedido_de_hora_nao_prova_o_que_o_cliente_nao_disse(
    fala: str, hora: str | None
) -> None:
    estado = await _depois_de_perguntar_a_hora()
    amb = await _amb(fala)
    r = await amb.rodar("marcar_visita", _visita(hora=hora), estado)
    assert r.erro and r.conteudo.get("recusa") is True
    assert r.estado.visita is None


async def test_com_a_visita_marcada_a_prova_na_fala_volta_a_valer() -> None:
    estado = await _depois_de_perguntar_a_hora()
    amb = await _amb("qualquer hora")
    marcada = await amb.rodar("marcar_visita", _visita(hora=None), estado)
    outro = await _amb("gostei muito desse")
    r = await outro.rodar("marcar_visita", _visita(), marcada.estado)
    assert r.erro and r.conteudo.get("recusa") is True
    assert r.estado.visita == marcada.estado.visita


async def test_resposta_ao_pedido_de_hora_com_outro_dia_e_recusada() -> None:
    """O dia fica guardado (vira a data da compra): a IA reenvia a mesma data, nao inventa."""
    estado = await _depois_de_perguntar_a_hora()
    assert estado.ficha.data_prevista_compra == date(2026, 12, 22)
    amb = await _amb("qualquer hora")
    r = await amb.rodar("marcar_visita", _visita(data="2026-12-23", hora=None), estado)
    assert r.erro and r.conteudo.get("recusa") is True


async def test_remarcar_so_com_o_periodo_tambem_pergunta_a_hora_e_aceita_a_resposta() -> None:
    estado = await _depois_de_perguntar_a_hora()
    amb = await _amb("qualquer hora")
    marcada = await amb.rodar("marcar_visita", _visita(hora=None), estado)
    assert not marcada.estado.hora_visita_perguntada  # marcada: a pergunta nao esta mais no ar

    entrada = _visita(data="2026-12-23", hora=None, periodo="tarde")
    remarca = await _amb("melhor quarta a tarde")
    pergunta = await remarca.rodar("marcar_visita", entrada, marcada.estado)
    assert pergunta.conteudo["status"] == "falta_hora"
    resposta = await _amb("nao sei a hora")
    r = await resposta.rodar("marcar_visita", entrada, pergunta.estado)
    assert r.conteudo["status"] == "marcada"
    assert r.estado.visita is not None and r.estado.visita["data"] == "2026-12-23"


# --- lembrete em cima da hora (EQ-559) ---------------------------------------------------------


@pytest.mark.parametrize(
    ("fala", "hora"),
    [
        ("vou ai hoje as 12h", "12:00"),  # agora sao 11h: as 10h ja passaram
        ("vou passar ai hoje", None),  # so o dia, depois das 9h
    ],
)
async def test_visita_de_hoje_em_cima_da_hora_nao_agenda_lembrete(
    fala: str, hora: str | None
) -> None:
    """O lembrete saia no minuto seguinte a confirmacao."""
    amb = await _amb(fala)
    estado = replace(_estado_do_caso(), hora_visita_perguntada=True)
    r = await amb.rodar("marcar_visita", _visita(data=HOJE.isoformat(), hora=hora), estado)
    assert r.conteudo["status"] == "marcada"
    assert r.estado.visita is not None
    assert r.estado.visita["lembrete_em"] is None


# --- desistir antes de marcar (EQ-559) ---------------------------------------------------------


@pytest.mark.parametrize("fala", ["nao vou mais passar ai", "nao da pra ir ai"])
async def test_cancelar_antes_de_marcar_tira_o_pedido_de_visita(fala: str) -> None:
    """`sem_visita` mantinha `visita_pedida` e o objetivo seguia pedindo o horario."""
    amb = await _amb(fala)
    estado = replace(_estado_do_caso(), visita_pedida=True, hora_visita_perguntada=True)
    r = await amb.rodar("marcar_visita", _visita(data=None, hora=None, cancelar=True), estado)
    assert r.conteudo["status"] == "sem_visita"
    assert r.estado.visita_pedida is False and r.estado.hora_visita_perguntada is False
    assert r.estado.visita is None


# --- as palavras da desistencia (EQ-559) -------------------------------------------------------


@pytest.mark.parametrize(
    "fala",
    [
        "desisti de ir",
        "Desisti.",
        "nao quero mais",
        "não quero mais ir",
        "nao quero mais, obrigado",
        "não vou mais",
        "nao vou poder ir",
        "não vou conseguir ir",
        "CANCELA por favor",
        "desmarca",
    ],
)
async def test_desistencia_desmarca_a_visita(fala: str) -> None:
    """ "desisti de ir" e "nao quero mais" nao eram reconhecidos: a ferramenta recusava o
    cancelamento e o lembrete saia."""
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    desistiu = await _amb(fala)
    r = await desistiu.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), marcada.estado
    )
    assert not r.erro, r.conteudo
    assert r.conteudo["status"] == "cancelada"


@pytest.mark.parametrize(
    "fala",
    [
        "nao quero mais nada alem do aparelho",
        "não quero mais nada, só o 17 mesmo",
        "não quero mais o preto, prefiro o laranja",
        "nao desisti nao, vou sim",
    ],
)
async def test_frase_parecida_nao_desmarca_a_visita(fala: str) -> None:
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    outro = await _amb(fala)
    r = await outro.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), marcada.estado
    )
    assert r.erro and r.conteudo.get("recusa") is True
    assert r.estado.visita == marcada.estado.visita


# --- visita que ja passou (EQ-559) -------------------------------------------------------------


def _visita_de_ontem() -> dict[str, Any]:
    return {
        "data": "2026-12-20",
        "hora": "15:00",
        "periodo": None,
        "aparelho": APARELHO,
        "sku": "IP17P-256-LAR",
        "lembrete_em": None,
        "lembrete_enviado": True,
        "cancelada": False,
        "aviso_pendente": False,
    }


async def test_visita_passada_nao_e_desmarcada_nem_remarcada() -> None:
    estado = replace(_estado_do_caso(), visita=_visita_de_ontem())
    desistiu = await _amb("pode desmarcar")
    r = await desistiu.rodar("marcar_visita", _visita(data=None, hora=None, cancelar=True), estado)
    assert r.conteudo["status"] == "sem_visita"
    assert r.estado.visita == _visita_de_ontem()

    amb = await _amb()
    nova = await amb.rodar("marcar_visita", _visita(), estado)
    assert [e["tipo"] for e in nova.eventos] == ["visita_marcada", "ferramenta"]


async def test_lembrete_fora_do_horario_da_ia_vai_para_a_abertura() -> None:
    # a IA so atende a partir das 14h: o lembrete das 13h vai para as 14h do mesmo dia
    faixa = FaixaIa(time(14, 0), time(20, 0))
    amb = await _amb(horario_ia=HorarioIa((faixa,) * 7))
    r = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    assert r.estado.visita is not None
    assert r.estado.visita["lembrete_em"] == datetime(2026, 12, 22, 14, 0).isoformat()


# --- remarcar e desmarcar ----------------------------------------------------------------------


async def test_remarcar_grava_a_nova_hora_avisa_de_novo_e_recalcula_o_lembrete() -> None:
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    visita = marcada.estado.visita
    assert visita is not None
    ja_enviada = replace(
        marcada.estado, visita={**visita, "aviso_pendente": False, "lembrete_enviado": True}
    )
    remarcada = await amb.rodar("marcar_visita", _visita(hora="17:00"), ja_enviada)
    nova = remarcada.estado.visita
    assert nova is not None
    assert nova["hora"] == "17:00"
    assert nova["lembrete_em"] == datetime(2026, 12, 22, 15, 0).isoformat()
    assert nova["lembrete_enviado"] is False
    assert nova["aviso_pendente"] is True
    assert [e["tipo"] for e in remarcada.eventos] == ["visita_remarcada", "ferramenta"]


async def test_repetir_a_mesma_visita_nao_avisa_de_novo() -> None:
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    visita = marcada.estado.visita
    assert visita is not None
    avisada = replace(marcada.estado, visita={**visita, "aviso_pendente": False})
    de_novo = await amb.rodar("marcar_visita", _visita(), avisada)
    assert de_novo.estado == avisada
    assert [e["tipo"] for e in de_novo.eventos] == ["ferramenta"]


async def test_cancelar_desmarca_avisa_e_tira_o_lembrete() -> None:
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    cancel = await _amb("nao vou mais conseguir ir, pode desmarcar")
    r = await cancel.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), marcada.estado
    )

    assert not r.erro, r.conteudo
    assert r.conteudo["status"] == "cancelada"
    visita = r.estado.visita
    assert visita is not None
    assert visita["cancelada"] is True and visita["lembrete_em"] is None
    assert visita["aviso_pendente"] is True
    assert r.estado.visita_pedida is False
    assert [e["tipo"] for e in r.eventos] == ["visita_cancelada", "ferramenta"]
    assert not fatos_do_lead(r.estado).handoff_realizado


async def test_cancelar_sem_visita_marcada_nao_faz_nada() -> None:
    amb = await _amb("pode desmarcar")
    r = await amb.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), EstadoAtendimento()
    )
    assert r.conteudo["status"] == "sem_visita"
    assert r.estado.visita is None


async def test_cancelar_sem_o_cliente_ter_desistido_e_recusado() -> None:
    amb = await _amb("amanha as 15 mesmo")
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    r = await amb.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), marcada.estado
    )
    assert r.erro and r.conteudo.get("recusa") is True
    assert r.estado.visita == marcada.estado.visita


async def test_marcar_depois_de_cancelar_e_uma_visita_nova() -> None:
    amb = await _amb()
    marcada = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    desistiu = await _amb("desmarca por favor")
    cancelada = await desistiu.rodar(
        "marcar_visita", _visita(data=None, hora=None, cancelar=True), marcada.estado
    )
    de_novo = await amb.rodar("marcar_visita", _visita(hora="16:00"), cancelada.estado)
    assert de_novo.estado.visita is not None
    assert de_novo.estado.visita["cancelada"] is False
    assert [e["tipo"] for e in de_novo.eventos] == ["visita_marcada", "ferramenta"]


# --- recusas de negocio ------------------------------------------------------------------------


async def test_sem_prova_na_fala_recusa() -> None:
    amb = await _amb("gostei muito desse")
    r = await amb.rodar("marcar_visita", _visita(), _estado_do_caso())
    assert r.erro and r.conteudo.get("recusa") is True
    assert r.estado.visita is None and not r.estado.visita_pedida


async def test_pedido_confirmado_recusa_e_indica_a_retirada() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "marcar_visita", _visita(), replace(_estado_do_caso(), pedido_confirmado=True)
    )
    assert r.erro and r.conteudo.get("recusa") is True
    assert "agendar_retirada" in r.conteudo["erro"]
    assert r.estado.visita is None


async def test_sem_data_e_erro_de_entrada() -> None:
    amb = await _amb()
    r = await amb.rodar("marcar_visita", _visita(data=None), _estado_do_caso())
    assert r.erro
    assert "data" in r.conteudo["erro"].lower()


# --- estado e aviso ----------------------------------------------------------------------------


def test_estado_antigo_sem_as_chaves_le_igual() -> None:
    estado = EstadoAtendimento.de_dict({})
    assert estado.visita is None and estado.ultimo_mostrado is None
    assert estado.visita_pedida is False and estado.hora_visita_perguntada is False
    assert not fatos_do_lead(estado).handoff_realizado


def test_estado_com_visita_vai_e_volta_pelo_dict() -> None:
    visita = {
        "data": AMANHA,
        "hora": "15:00",
        "periodo": None,
        "aparelho": APARELHO,
        "sku": "IP17P-256-LAR",
        "lembrete_em": "2026-12-22T13:00:00",
        "lembrete_enviado": False,
        "cancelada": False,
        "aviso_pendente": True,
    }
    estado = EstadoAtendimento(
        visita=visita,
        visita_pedida=True,
        hora_visita_perguntada=True,
        ultimo_mostrado=MOSTRADO,
    )
    assert EstadoAtendimento.de_dict(estado.para_dict()) == estado


def test_texto_do_aviso_ao_vendedor() -> None:
    visita: dict[str, Any] = {
        "data": AMANHA,
        "hora": "15:00",
        "periodo": None,
        "aparelho": APARELHO,
    }
    assert (
        texto_do_aviso_da_visita(visita)
        == f"Cliente vai à loja ver o {APARELHO} em 22/12 às 15:00."
    )
    a_tarde = {**visita, "hora": None, "periodo": "tarde"}
    assert "em 22/12 à tarde" in texto_do_aviso_da_visita(a_tarde)
    sem_aparelho = {**visita, "aparelho": None}
    assert "aparelho ainda não definido" in texto_do_aviso_da_visita(sem_aparelho)
    assert texto_do_aviso_da_visita({**visita, "cancelada": True}) == (
        "Cliente desmarcou a visita."
    )


def test_o_motivo_visita_marcada_vira_o_texto_no_resumo_do_vendedor() -> None:
    estado = EstadoAtendimento(
        visita={"data": AMANHA, "hora": "15:00", "aparelho": APARELHO, "cancelada": False}
    )
    resumo = montar_resumo_estruturado(
        estado, motivo=MOTIVO_VISITA_MARCADA, agora=AGORA_UTC, conversa_com_ia=True
    )
    assert resumo.motivo.startswith(f"Cliente vai à loja ver o {APARELHO} em 22/12 às 15:00")


# --- o aviso ao vendedor no fim da rodada --------------------------------------------------------


async def test_a_rodada_avisa_o_vendedor_sem_transferir_e_leva_o_lead_para_com_o_vendedor() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "v1",
                        "marcar_visita",
                        {"data": "2026-11-21", "hora": "10:00", "periodo": None, "cancelar": None},
                    )
                ]
            ),
            texto("Combinado, te espero amanhã às 10h!"),
        ]
    )
    avisos: list[str] = []
    original = c.handoff.avisar_sem_transferir

    async def espiar(loja_id: Any, lead_id: Any, motivo: str, **kw: Any) -> Any:
        avisos.append(motivo)
        return await original(loja_id, lead_id, motivo, **kw)

    c.handoff.avisar_sem_transferir = espiar  # type: ignore[method-assign]

    await c.turno("vou dar uma olhada amanha as 10")

    assert avisos == [MOTIVO_VISITA_MARCADA]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.visita is not None and estado.visita["aviso_pendente"] is False
    assert not estado.handoff_solicitado
    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    assert c.etapa() is Etapa.COM_O_VENDEDOR
    assert "visita_marcada" in c.tipos_de_evento()
