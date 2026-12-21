"""Visita do cliente a loja (spec 073, EQ-560): validacao, momento e texto do lembrete.

Caso real de 2026-12-21: o cliente quis "dar uma olhada nele pessoalmente" e ir a loja no dia
seguinte; a IA seguiu a qualificacao da venda. A visita agora tem dominio proprio: dia e hora
validos pela grade da loja, e um lembrete calculado pelo codigo.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import pytest

from app.domain.horario_ia import FaixaIa, HorarioIa
from app.domain.horario_loja import GradeLoja
from app.domain.visita import (
    PeriodoVisita,
    RecusaVisita,
    Visita,
    momento_do_lembrete,
    texto_do_lembrete,
    validar_visita,
    visita_em_aberto,
)

SEGUNDA = datetime(2026, 12, 21, 10, 0)  # "agora" dos testes: segunda-feira, 10h
AMANHA = date(2026, 12, 22)  # terca
DOMINGO = date(2026, 12, 27)
GRADE = GradeLoja.de_mapa(
    {
        "seg": "09:00-19:00",
        "ter": "09:00-19:00",
        "qua": "09:00-19:00",
        "qui": "09:00-19:00",
        "sex": "09:00-19:00",
        "sab": "09:00-13:00",
    }
)


# --- validar_visita ----------------------------------------------------------------------------


def test_validar_amanha_as_15h_com_a_loja_aberta_aceita() -> None:
    visita = Visita(AMANHA, hora=time(15, 0), aparelho="iPhone 17 Pro")
    assert validar_visita(visita, SEGUNDA, GRADE) == visita


def test_validar_hora_fora_do_funcionamento_recusa_com_o_horario_da_loja() -> None:
    r = validar_visita(Visita(AMANHA, hora=time(21, 0)), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "fora_do_horario"
    assert "19h" in r.sugestao
    assert "9h" in r.sugestao


def test_validar_domingo_com_a_loja_fechada_recusa() -> None:
    r = validar_visita(Visita(DOMINGO, hora=time(10, 0)), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "loja_fechada"
    assert "domingo fechado" in r.sugestao.lower()


def test_validar_ontem_recusa_como_passado() -> None:
    r = validar_visita(Visita(date(2026, 12, 20), hora=time(15, 0)), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "passado"


def test_validar_hoje_numa_hora_que_ja_passou_recusa_como_passado() -> None:
    r = validar_visita(Visita(SEGUNDA.date(), hora=time(9, 0)), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "passado"


def test_validar_hoje_numa_hora_que_ainda_vem_aceita_mesmo_em_cima_da_hora() -> None:
    visita = Visita(SEGUNDA.date(), hora=time(10, 15))
    assert validar_visita(visita, SEGUNDA, GRADE) == visita


def test_validar_daqui_a_40_dias_recusa_como_longe_demais() -> None:
    r = validar_visita(
        Visita(SEGUNDA.date() + timedelta(days=40), hora=time(15, 0)), SEGUNDA, GRADE
    )
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "longe_demais"


def test_validar_sem_grade_aceita_sem_validar_o_horario() -> None:
    visita = Visita(DOMINGO, hora=time(23, 0))
    assert validar_visita(visita, SEGUNDA, None) == visita


def test_validar_sem_grade_ainda_recusa_passado_e_longe_demais() -> None:
    ontem = validar_visita(Visita(date(2026, 12, 20)), SEGUNDA, None)
    longe = validar_visita(Visita(SEGUNDA.date() + timedelta(days=31)), SEGUNDA, None)
    assert isinstance(ontem, RecusaVisita)
    assert ontem.motivo == "passado"
    assert isinstance(longe, RecusaVisita)
    assert longe.motivo == "longe_demais"


def test_validar_so_o_dia_aberto_aceita() -> None:
    visita = Visita(AMANHA)
    assert validar_visita(visita, SEGUNDA, GRADE) == visita


def test_validar_so_o_dia_com_a_loja_fechada_recusa() -> None:
    r = validar_visita(Visita(DOMINGO), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "loja_fechada"


def test_validar_so_o_dia_de_hoje_depois_do_fechamento_recusa_como_passado() -> None:
    r = validar_visita(Visita(SEGUNDA.date()), datetime(2026, 12, 21, 20, 0), GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "passado"


def test_validar_periodo_num_dia_aberto_aceita() -> None:
    visita = Visita(AMANHA, periodo=PeriodoVisita.TARDE)
    assert validar_visita(visita, SEGUNDA, GRADE) == visita


def test_validar_periodo_num_dia_fechado_recusa() -> None:
    r = validar_visita(Visita(DOMINGO, periodo=PeriodoVisita.MANHA), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "loja_fechada"


def test_validar_periodo_que_a_loja_nao_cobre_recusa_com_o_horario() -> None:
    sabado = date(2026, 12, 26)  # a loja fecha as 13h
    r = validar_visita(Visita(sabado, periodo=PeriodoVisita.NOITE), SEGUNDA, GRADE)
    assert isinstance(r, RecusaVisita)
    assert r.motivo == "fora_do_horario"
    assert "13h" in r.sugestao


# --- momento_do_lembrete -----------------------------------------------------------------------


def test_lembrete_com_hora_sai_2h_antes() -> None:
    v = Visita(AMANHA, hora=time(15, 0))
    assert momento_do_lembrete(v, None) == datetime(2026, 12, 22, 13, 0)


def test_lembrete_de_visita_antes_das_11h_sai_as_9h() -> None:
    v = Visita(AMANHA, hora=time(10, 0))
    assert momento_do_lembrete(v, None) == datetime(2026, 12, 22, 9, 0)


def test_lembrete_de_visita_as_11h_sai_as_9h_que_sao_2h_antes() -> None:
    v = Visita(AMANHA, hora=time(11, 0))
    assert momento_do_lembrete(v, None) == datetime(2026, 12, 22, 9, 0)


@pytest.mark.parametrize(
    ("periodo", "hora"),
    [(PeriodoVisita.MANHA, 9), (PeriodoVisita.TARDE, 13), (PeriodoVisita.NOITE, 18)],
)
def test_lembrete_de_periodo_sai_no_inicio_dele(periodo: PeriodoVisita, hora: int) -> None:
    v = Visita(AMANHA, periodo=periodo)
    assert momento_do_lembrete(v, None) == datetime(2026, 12, 22, hora, 0)


def test_lembrete_so_com_o_dia_sai_as_9h() -> None:
    assert momento_do_lembrete(Visita(AMANHA), None) == datetime(2026, 12, 22, 9, 0)


def test_lembrete_dentro_do_horario_da_ia_fica_como_esta() -> None:
    ia = HorarioIa.vinte_e_quatro_horas()
    assert momento_do_lembrete(Visita(AMANHA, hora=time(15, 0)), ia) == datetime(2026, 12, 22, 13)


def _ia_abrindo_as(hora: time) -> HorarioIa:
    faixa = FaixaIa(hora, time(22, 0))
    return HorarioIa((faixa,) * 7)


def test_lembrete_fora_do_horario_da_ia_vai_para_a_abertura_se_ainda_for_antes_da_visita() -> None:
    v = Visita(AMANHA, hora=time(10, 30))  # lembrete das 9h; a IA abre as 10h
    assert momento_do_lembrete(v, _ia_abrindo_as(time(10, 0))) == datetime(2026, 12, 22, 10, 0)


def test_lembrete_com_a_ia_abrindo_depois_da_visita_nao_sai() -> None:
    v = Visita(AMANHA, hora=time(10, 0))
    assert momento_do_lembrete(v, _ia_abrindo_as(time(10, 30))) is None


def test_lembrete_com_a_ia_ja_fechada_no_dia_nao_sai() -> None:
    v = Visita(AMANHA, hora=time(15, 0))  # lembrete das 13h; a IA so atende de manha
    ia = HorarioIa((FaixaIa(time(8, 0), time(12, 0)),) * 7)
    assert momento_do_lembrete(v, ia) is None


def test_lembrete_de_periodo_fora_do_horario_da_ia_usa_a_abertura_dentro_do_periodo() -> None:
    v = Visita(AMANHA, periodo=PeriodoVisita.MANHA)  # 9h; a IA abre as 10h; manha vai ate 12h
    assert momento_do_lembrete(v, _ia_abrindo_as(time(10, 0))) == datetime(2026, 12, 22, 10, 0)


def test_lembrete_de_periodo_com_a_ia_abrindo_depois_do_periodo_nao_sai() -> None:
    v = Visita(AMANHA, periodo=PeriodoVisita.MANHA)
    assert momento_do_lembrete(v, _ia_abrindo_as(time(12, 30))) is None


def test_lembrete_so_com_o_dia_e_ia_fechada_no_dia_nao_sai() -> None:
    faixas: list[FaixaIa | None] = [FaixaIa(time(8, 0), time(18, 0))] * 7
    faixas[AMANHA.weekday()] = None
    assert momento_do_lembrete(Visita(AMANHA), HorarioIa(tuple(faixas))) is None


# --- texto_do_lembrete -------------------------------------------------------------------------


def test_texto_completo() -> None:
    v = Visita(AMANHA, hora=time(15, 0), aparelho="iPhone 17 Pro")
    assert texto_do_lembrete("Hugo", v, "Rua das Flores, 100") == (
        "Oi, Hugo! Passando pra lembrar da sua visita hoje às 15h pra ver o iPhone 17 Pro. "
        "Estamos na Rua das Flores, 100. Até já!"
    )


def test_texto_com_minutos_na_hora() -> None:
    v = Visita(AMANHA, hora=time(15, 30), aparelho="iPhone 17 Pro")
    assert "às 15h30" in texto_do_lembrete("Hugo", v, None)


def test_texto_sem_nome_sem_endereco_e_sem_aparelho() -> None:
    v = Visita(AMANHA, hora=time(15, 0))
    assert texto_do_lembrete(None, v, None) == (
        "Oi! Passando pra lembrar da sua visita hoje às 15h. Até já!"
    )


def test_texto_sem_hora_usa_o_periodo() -> None:
    v = Visita(AMANHA, periodo=PeriodoVisita.TARDE)
    assert "hoje à tarde" in texto_do_lembrete("Ana", v, None)
    v = Visita(AMANHA, periodo=PeriodoVisita.MANHA)
    assert "hoje de manhã" in texto_do_lembrete("Ana", v, None)
    v = Visita(AMANHA, periodo=PeriodoVisita.NOITE)
    assert "hoje à noite" in texto_do_lembrete("Ana", v, None)


def test_texto_so_com_o_dia() -> None:
    assert texto_do_lembrete("Ana", Visita(AMANHA), None) == (
        "Oi, Ana! Passando pra lembrar da sua visita hoje. Até já!"
    )


def test_texto_endereco_que_nao_comeca_com_logradouro_usa_em() -> None:
    v = Visita(AMANHA, hora=time(15, 0))
    assert "Estamos em Shopping Centro, loja 12." in texto_do_lembrete(
        "Ana", v, "Shopping Centro, loja 12"
    )


# --- lacunas da integracao (EQ-559) ------------------------------------------------------------


@pytest.mark.parametrize(
    ("visita", "agora"),
    [
        # o caso: visita de hoje a menos de 2h, o momento (10h) ja passou
        (Visita(AMANHA, hora=time(12, 0)), datetime(2026, 12, 22, 11, 0)),
        # o momento e exatamente agora: sairia colado na confirmacao
        (Visita(AMANHA, hora=time(17, 0)), datetime(2026, 12, 22, 15, 0)),
        # so o dia, hoje, depois das 9h
        (Visita(AMANHA), datetime(2026, 12, 22, 10, 0)),
        (Visita(AMANHA, periodo=PeriodoVisita.TARDE), datetime(2026, 12, 22, 14, 0)),
        # o momento (9h) ainda vem, mas falta menos de 30 min para a visita
        (Visita(AMANHA, hora=time(9, 15)), datetime(2026, 12, 22, 8, 50)),
    ],
)
def test_lembrete_nao_e_agendado_se_ja_passou_ou_a_visita_esta_em_cima(
    visita: Visita, agora: datetime
) -> None:
    assert momento_do_lembrete(visita, None, agora) is None


def test_lembrete_que_ainda_vem_continua_agendado() -> None:
    visita = Visita(AMANHA, hora=time(15, 0))
    assert momento_do_lembrete(visita, None, SEGUNDA) == datetime(2026, 12, 22, 13, 0)
    cedo = Visita(AMANHA, hora=time(9, 30))  # faltam 30 min as 9h: ainda vale
    assert momento_do_lembrete(cedo, None, datetime(2026, 12, 22, 8, 59)) == datetime(
        2026, 12, 22, 9, 0
    )


def test_visita_em_aberto_so_de_hoje_em_diante_e_nao_desmarcada() -> None:
    hoje = AMANHA
    dados = {"data": AMANHA.isoformat(), "cancelada": False}
    assert visita_em_aberto(dados, hoje)
    assert not visita_em_aberto(dados, hoje + timedelta(days=1))
    assert not visita_em_aberto({**dados, "cancelada": True}, hoje)
    assert not visita_em_aberto(None, hoje)
