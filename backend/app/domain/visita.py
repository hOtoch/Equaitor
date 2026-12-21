"""Visita do cliente a loja (spec 073, EQ-560): validar o dia e a hora, quando lembrar e o texto.

Caso real de 2026-12-21: o cliente quis "dar uma olhada nele pessoalmente" e ir a loja no dia
seguinte; a IA seguiu a qualificacao da venda. A visita e um compromisso com dia e hora (ou so o
periodo, ou so o dia), validado pela grade da loja com as mesmas regras da retirada
(`domain/retirada.py`), e o lembrete sai por codigo, em texto fixo, sem LLM.

Tudo em hora local da loja (datetimes sem fuso). Dominio puro: sem IO.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Any

from app.domain.horario_ia import HorarioIa, ia_no_horario
from app.domain.horario_loja import GradeLoja, texto_do_horario
from app.domain.retirada import (
    HorarioFuncionamento,
    MotivoPeriodo,
    MotivoRetirada,
    Periodo,
    PeriodoInvalido,
    RetiradaInvalida,
    validar_periodo,
    validar_retirada,
)

ANTECEDENCIA_LEMBRETE = timedelta(hours=2)
ANTECEDENCIA_MIN_LEMBRETE = timedelta(minutes=30)
"""Faltando menos que isso para a hora da visita, o lembrete nao e agendado (EQ-559)."""
HORA_DO_LEMBRETE_CEDO = time(9, 0)
"""Visita antes das 11h (ou so o dia): o lembrete sai as 9h do dia, nao de madrugada."""
_VISITA_CEDO = time(11, 0)
_DIAS_PARA_FRENTE = 8


class PeriodoVisita(StrEnum):
    MANHA = "manha"
    TARDE = "tarde"
    NOITE = "noite"


_INICIO_DO_PERIODO = {
    PeriodoVisita.MANHA: time(9, 0),
    PeriodoVisita.TARDE: time(13, 0),
    PeriodoVisita.NOITE: time(18, 0),
}
_FIM_DO_PERIODO = {
    PeriodoVisita.MANHA: time(12, 0),
    PeriodoVisita.TARDE: time(18, 0),
    PeriodoVisita.NOITE: time(23, 0),
}
_NO_TEXTO = {
    PeriodoVisita.MANHA: "hoje de manhã",
    PeriodoVisita.TARDE: "hoje à tarde",
    PeriodoVisita.NOITE: "hoje à noite",
}


@dataclass(frozen=True, slots=True)
class Visita:
    data: date
    hora: time | None = None
    periodo: PeriodoVisita | None = None
    aparelho: str | None = None
    """Rotulo do aparelho de interesse ("iPhone 17 Pro 256GB Cosmic Orange (novo)")."""
    sku: str | None = None


@dataclass(frozen=True, slots=True)
class RecusaVisita:
    motivo: str
    """`loja_fechada`, `fora_do_horario`, `passado` ou `longe_demais`."""
    sugestao: str
    """O horario de funcionamento da loja em frase ("" quando a loja nao cadastrou)."""


_MOTIVO_DA_RETIRADA = {
    MotivoRetirada.PASSADO: "passado",
    MotivoRetirada.MUITO_CEDO: "passado",
    MotivoRetirada.LOJA_FECHADA: "loja_fechada",
    MotivoRetirada.FORA_DO_HORARIO: "fora_do_horario",
    MotivoRetirada.LONGE_DEMAIS: "longe_demais",
}
_MOTIVO_DO_PERIODO = {
    MotivoPeriodo.PASSADO: "passado",
    MotivoPeriodo.LOJA_FECHADA: "loja_fechada",
    MotivoPeriodo.FORA_DO_HORARIO: "fora_do_horario",
    MotivoPeriodo.LONGE_DEMAIS: "longe_demais",
}


def _sugestao(grade: GradeLoja | None) -> str:
    if grade is None:
        return ""
    return texto_do_horario(grade.para_mapa(), grade.observacao)


def _ultimo_instante_do_dia(dia: date, horarios: HorarioFuncionamento) -> datetime:
    """O ultimo momento em que o cliente ainda pode estar na loja neste dia; so o dia da visita
    vale se esse momento nao passou. Dia fechado: meio-dia (a retirada recusa pela loja fechada)."""
    faixa = horarios.faixa_do_dia(dia) if horarios.cadastrado else None
    if faixa is None:
        return datetime.combine(dia, time(12, 0) if horarios.cadastrado else time(23, 59))
    return datetime.combine(dia, faixa.fecha) - timedelta(minutes=1)


def validar_visita(
    visita: Visita, agora: datetime, grade: GradeLoja | None
) -> Visita | RecusaVisita:
    """A loja recebe o cliente neste dia (e hora ou periodo)? As regras sao as da retirada: recusa
    passado, dia de loja fechada, hora fora do funcionamento e mais de 30 dias a frente. Sem grade,
    nao valida o horario (so o passado e o prazo). So o periodo ou so o dia valida o dia aberto."""
    horarios = HorarioFuncionamento(grade.dias if grade is not None else (None,) * 7)
    motivo: str | None
    if visita.hora is not None:
        quando = datetime.combine(visita.data, visita.hora)
        r = validar_retirada(quando, horarios, agora, antecedencia_min=0)
        motivo = _MOTIVO_DA_RETIRADA[r.motivo] if isinstance(r, RetiradaInvalida) else None
    elif visita.periodo is not None:
        p = validar_periodo(
            visita.data,
            Periodo(visita.periodo.value),
            horarios,
            agora,
            antecedencia_min=0,
        )
        motivo = (
            _MOTIVO_DO_PERIODO.get(p.motivo, "loja_fechada")
            if isinstance(p, PeriodoInvalido)
            else None
        )
    else:
        quando = _ultimo_instante_do_dia(visita.data, horarios)
        r = validar_retirada(quando, horarios, agora, antecedencia_min=0)
        motivo = _MOTIVO_DA_RETIRADA[r.motivo] if isinstance(r, RetiradaInvalida) else None
    if motivo is None:
        return visita
    return RecusaVisita(motivo, _sugestao(grade))


def visita_em_aberto(dados: Mapping[str, Any] | None, hoje: date) -> bool:
    """A visita gravada (`estado.visita`) ainda conta como marcada: nao desmarcada e com a data de
    hoje em diante. A que ja passou nao segura o atendimento (EQ-559)."""
    if dados is None or dados.get("cancelada", False):
        return False
    return date.fromisoformat(str(dados["data"])) >= hoje


# --- lembrete ---------------------------------------------------------------------------------


def limite_da_visita(visita: Visita) -> datetime:
    """Ate quando o lembrete ainda serve: a hora da visita, o fim do periodo ou o fim do dia."""
    if visita.hora is not None:
        return datetime.combine(visita.data, visita.hora)
    if visita.periodo is not None:
        return datetime.combine(visita.data, _FIM_DO_PERIODO[visita.periodo])
    return datetime.combine(visita.data, time(23, 59))


def _momento_ideal(visita: Visita) -> datetime:
    if visita.hora is not None:
        if visita.hora < _VISITA_CEDO:
            return datetime.combine(visita.data, HORA_DO_LEMBRETE_CEDO)
        return datetime.combine(visita.data, visita.hora) - ANTECEDENCIA_LEMBRETE
    if visita.periodo is not None:
        return datetime.combine(visita.data, _INICIO_DO_PERIODO[visita.periodo])
    return datetime.combine(visita.data, HORA_DO_LEMBRETE_CEDO)


def _proxima_abertura(horario_ia: HorarioIa, a_partir_de: datetime) -> datetime | None:
    """A proxima hora em que a IA abre, a partir de `a_partir_de` (inclusive); `None` em 24h."""
    if horario_ia.dias is None:
        return None
    for adiante in range(_DIAS_PARA_FRENTE + 1):
        dia = a_partir_de.date() + timedelta(days=adiante)
        faixa = horario_ia.dias[dia.weekday()]
        if faixa is None:
            continue
        abre = datetime.combine(dia, faixa.inicio, tzinfo=a_partir_de.tzinfo)
        if abre >= a_partir_de:
            return abre
    return None


def momento_do_lembrete(
    visita: Visita, horario_ia: HorarioIa | None, agora: datetime | None = None
) -> datetime | None:
    """Quando mandar o lembrete: 2h antes da hora (visita antes das 11h: as 9h do dia); com so o
    periodo, no inicio dele (manha 9h, tarde 13h, noite 18h); so o dia, as 9h.

    Cai fora do horario da IA? Vai para a abertura da IA, se ainda for antes da visita (da hora, do
    fim do periodo ou do fim do dia); senao `None` (nao sai lembrete).

    Com `agora` (a hora da marcacao), tambem `None` quando o momento ja passou ou faltam menos de
    30 minutos para a hora marcada: o lembrete sairia colado na confirmacao."""
    momento = _momento_ideal(visita)
    limite = limite_da_visita(visita)
    if horario_ia is not None and not ia_no_horario(horario_ia, momento):
        abertura = _proxima_abertura(horario_ia, momento)
        if abertura is None:
            return None
        momento = abertura
    if agora is not None:
        if momento <= agora:
            return None
        if visita.hora is not None and limite - agora < ANTECEDENCIA_MIN_LEMBRETE:
            return None
    return momento if momento < limite else None


def _hora_curta(hora: time) -> str:
    return f"{hora.hour}h" if hora.minute == 0 else f"{hora.hour}h{hora.minute:02d}"


_LOGRADOUROS_FEMININOS = (
    "rua",
    "r.",
    "avenida",
    "av.",
    "av ",
    "alameda",
    "travessa",
    "praça",
    "praca",
    "estrada",
    "rodovia",
    "galeria",
)


def _onde(endereco: str) -> str:
    inicio = endereco.strip().lower()
    feminino = any(inicio.startswith(p) for p in _LOGRADOUROS_FEMININOS)
    return f"Estamos {'na' if feminino else 'em'} {endereco.strip()}."


def texto_do_lembrete(nome: str | None, visita: Visita, endereco: str | None) -> str:
    """O lembrete pronto: nome, quando (hoje, a hora ou o periodo), o aparelho e o endereco.
    Texto fixo, sem LLM; o que faltar (nome, aparelho, endereco, hora) sai da frase."""
    primeiro = (nome or "").strip()
    abertura = f"Oi, {primeiro}!" if primeiro else "Oi!"
    if visita.hora is not None:
        quando = f"hoje às {_hora_curta(visita.hora)}"
    elif visita.periodo is not None:
        quando = _NO_TEXTO[visita.periodo]
    else:
        quando = "hoje"
    aparelho = (visita.aparelho or "").strip()
    ver = f" pra ver o {aparelho}" if aparelho else ""
    partes = [f"{abertura} Passando pra lembrar da sua visita {quando}{ver}."]
    if endereco and endereco.strip():
        partes.append(_onde(endereco))
    partes.append("Até já!")
    return " ".join(partes)
