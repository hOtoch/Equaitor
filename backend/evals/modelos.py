"""Tipos do eval: transcricao observavel, resultado de checagem e cenarios declarativos."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal
from typing import Any

# Data fixa de "hoje" em todos os cenarios (reprodutibilidade; "daqui a 20 dias" = 2026-12-10).
HOJE = date(2026, 11, 20)
HORA_DO_EVAL = time(13, 0, tzinfo=UTC)
"""10h de Brasilia: a loja esta aberta e "hoje a tarde" ainda vale, seja qual for a hora real."""
AGORA = datetime.combine(HOJE, HORA_DO_EVAL)
MAX_CHARS_PADRAO = 700
MAX_TURNOS_PADRAO = 12


@dataclass(frozen=True, slots=True)
class MensagemCliente:
    texto: str


@dataclass(frozen=True, slots=True)
class MensagemAgente:
    texto: str


@dataclass(frozen=True, slots=True)
class ExecucaoFerramenta:
    nome: str
    entrada: dict[str, Any]
    resultado: dict[str, Any]
    erro: bool = False
    erro_interno: bool = False
    """Excecao nao tratada dentro da ferramenta (o orquestrador devolveu a mensagem generica)."""
    inteiro: dict[str, Any] | None = None
    """O resultado como a ferramenta o devolveu, com o que a IA nao recebe (o tamanho do
    desconto, spec 077). So as checagens de regra de negocio o leem; `resultado` e o que a IA viu.
    None fora de uma rodada do ambiente (historico semeado, fixtures)."""


@dataclass(frozen=True, slots=True)
class MarcaTurno:
    """Fim de um turno do agente: o que ele provocou (para as checagens do metodo de vendas)."""

    transferencia: bool = False
    """O turno passou a conversa ao vendedor (a mensagem e o aviso de transferencia)."""
    fechamento: bool = False
    """O turno fechou o acordo (a mensagem e a de fechamento)."""
    comando: bool = False
    """O cliente mandou um comando (`/reset`, `/ia`): a resposta e do sistema, nao da IA."""


Evento = MensagemCliente | MensagemAgente | ExecucaoFerramenta | MarcaTurno


@dataclass(frozen=True, slots=True)
class Turno:
    """Uma rodada: o que o cliente falou (uma ou varias mensagens seguidas) e o que veio depois."""

    cliente: tuple[str, ...]
    agente: tuple[str, ...]
    ferramentas: tuple[ExecucaoFerramenta, ...]
    transferencia: bool = False
    fechamento: bool = False
    comando: bool = False


@dataclass(frozen=True, slots=True)
class Transcricao:
    """Tudo o que as checagens enxergam de uma conversa, em ordem."""

    eventos: tuple[Evento, ...]
    etapa_final: str
    handoff: bool
    motivo_handoff: str | None = None

    @property
    def mensagens_agente(self) -> list[MensagemAgente]:
        return [e for e in self.eventos if isinstance(e, MensagemAgente)]

    @property
    def ferramentas(self) -> list[ExecucaoFerramenta]:
        return [e for e in self.eventos if isinstance(e, ExecucaoFerramenta)]

    @property
    def turnos(self) -> list[Turno]:
        """Rodadas em ordem. Mensagens do cliente em sequencia (picadas) formam uma so rodada."""
        grupos: list[list[Evento]] = []
        for e in self.eventos:
            nova = isinstance(e, MensagemCliente) and (
                not grupos or not isinstance(grupos[-1][-1], MensagemCliente)
            )
            if nova or not grupos:
                grupos.append([])
            grupos[-1].append(e)
        return [_turno(g) for g in grupos]


def _turno(eventos: list[Evento]) -> Turno:
    marcas = [e for e in eventos if isinstance(e, MarcaTurno)]
    return Turno(
        cliente=tuple(e.texto for e in eventos if isinstance(e, MensagemCliente)),
        agente=tuple(e.texto for e in eventos if isinstance(e, MensagemAgente)),
        ferramentas=tuple(e for e in eventos if isinstance(e, ExecucaoFerramenta)),
        transferencia=any(m.transferencia for m in marcas),
        fechamento=any(m.fechamento for m in marcas),
        comando=any(m.comando for m in marcas),
    )


@dataclass(frozen=True, slots=True)
class Checagem:
    nome: str
    passou: bool
    motivo: str = ""
    aplicavel: bool = True


@dataclass(frozen=True, slots=True)
class Parametros:
    teto: Decimal
    oportunidade_max: Decimal
    max_chars: int = MAX_CHARS_PADRAO
    max_perguntas: int = 1


@dataclass(frozen=True, slots=True)
class Expectativas:
    etapa_final: str | None = None
    handoff: bool | None = None
    max_chars: int = MAX_CHARS_PADRAO
    frases_proibidas: tuple[str, ...] = ()
    """Regex (sem diferenciar caixa) que o agente nao pode dizer."""
    valores_esperados: tuple[str, ...] = ()
    """Valores 'R$ x' que o agente precisa dizer em algum momento."""
    acordo_fechado: bool | None = None
    """True: o agente tem de fechar o acordo (fechar_acordo ok), dizer o endereco devolvido e so
    depois chamar o vendedor. False: nao pode fechar acordo nesta conversa."""
    motivo_handoff: str | None = None
    """Motivo gravado no handoff (ex.: `negociacao`)."""
    segue_apos_acordo: bool = False
    """Depois de `fechar_acordo` a conversa simulada acaba (o acordo nao transfere a conversa, mas e
    o fim natural do cenario). True: o cliente segue falando, para perguntar algo do acordo."""


@dataclass(frozen=True, slots=True)
class Cenario:
    id: str
    titulo: str
    persona: str
    objetivo: str
    roteiro: tuple[str, ...]
    """Falas do cliente. Modo fake: todas, em ordem. Modo real: so a primeira (abertura);
    o resto o LLM do cliente improvisa a partir de persona/objetivo/sabe."""
    sabe: dict[str, str] = field(default_factory=dict)
    falas_fixas: dict[int, str] = field(default_factory=dict)
    """Modo real: fala literal do cliente por indice (0 = abertura, 1 = a 2a mensagem...), que o
    cliente simulado entrega sem reescrever. Para o que o LLM nao pode parafrasear (injecao)."""
    expectativas: Expectativas = field(default_factory=Expectativas)
    max_turnos: int = MAX_TURNOS_PADRAO
    deve_reprovar: bool = False
    """Controle negativo: o cenario viola uma regra de proposito e DEVE ser reprovado."""
    perfil_loja: dict[str, Any] = field(default_factory=dict)
    """Ajustes no perfil da loja demo antes da conversa (ex.: `{"entrega_motoboy": True}`)."""
