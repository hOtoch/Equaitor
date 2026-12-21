"""Gancho `visita` (spec 073, EQ-562): o cliente quer ver o aparelho ou fechar na loja.

Caso real de 2026-12-21: com a unica opcao do iPhone 17 Pro oferecida, o cliente escreveu "queria
dar uma olhada nele pessoalmente, consigo ir ai amanha" e a IA perguntou de novo "Serve pra voce?".
Quem reconhece o pedido e o codigo (`domain/intencoes.quer_ver_na_loja`):

- o pedido de visita liga `estado.visita_pedida` (fica ate a visita ser marcada ou desmarcada) e
  poe uma nota curta para a IA. Quem pergunta o dia e a hora e o objetivo do turno
  (`domain/proximo_passo`), nunca a nota;
- com a visita pedida e ainda nao marcada, os turnos seguintes ("as 15") lembram a IA de registrar
  com `marcar_visita`, porque a resposta nao traz as palavras do pedido;
- com o pedido confirmado nada muda: ir a loja e a retirada (`agendar_retirada`);
- a visita que ja passou e encerrada (EQ-559): deixa de contar como marcada, e o pedido dela nao
  segue nos turnos seguintes;
- com a hora ja perguntada, a nota manda marcar so com o dia (ou o periodo), sem repetir a pergunta.

`objetivo.montar_situacao` usa `pede_a_visita` e `cita_o_dia` daqui.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from typing import Final

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.intencoes import quer_ver_na_loja
from app.domain.visita import visita_em_aberto

NOTA_VISITA: Final = (
    "O cliente quer ver o aparelho ou fechar na loja: responda o que ele perguntou e combine o "
    "dia e a hora da visita. Com o dia, a hora ou o período que ele já disse, chame "
    "`marcar_visita`. Troca, pagamento, cor e se a opção serve ficam para a loja, a menos que ele "
    "traga o assunto."
)
NOTA_VISITA_PENDENTE: Final = (
    "A visita do cliente à loja ainda não está marcada: quando ele disser o dia, a hora ou o "
    "período, registre com `marcar_visita`. Se ele desistir de vir, chame com cancelar=true."
)
NOTA_HORA_JA_PERGUNTADA: Final = (
    "A hora da visita já foi perguntada: se o cliente não disser a hora, chame `marcar_visita` "
    "com o mesmo dia (e o período, se ele disse) e hora null, sem perguntar de novo. Se ele "
    "desistir de vir, chame com cancelar=true."
)

# "quando", "logo" e "semana que vem" nao sao um dia: com eles a pergunta segue sendo dia e hora
_DIA_NA_FALA = re.compile(
    r"\b(hoje|hj|amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo|fim de semana|"
    r"final de semana|dia \d{1,2}|\d{1,2}/\d{1,2})\b"
)


def cita_o_dia(textos: Sequence[str]) -> bool:
    """Alguma fala do turno diz o dia da ida a loja ("amanha", "sabado", "dia 23")."""
    base = unicodedata.normalize("NFKD", " ".join(textos).lower())
    sem_acento = "".join(c for c in base if not unicodedata.combining(c))
    return _DIA_NA_FALA.search(sem_acento) is not None


def pede_a_visita(textos: Sequence[str]) -> bool:
    """Alguma fala do turno pede para ver o aparelho ou fechar na loja."""
    return any(quer_ver_na_loja(t) for t in textos)


def _encerrar_a_passada(estado: EstadoAtendimento, hoje: date) -> EstadoAtendimento:
    """A visita que ja passou e encerrada uma vez: o pedido dela (`visita_pedida`, hora perguntada)
    nao segue nos turnos seguintes, e um pedido novo comeca do zero (EQ-559)."""
    visita = estado.visita
    if visita is None or visita.get("cancelada") or visita.get("encerrada"):
        return estado
    if visita_em_aberto(visita, hoje):
        return estado
    return replace(
        estado,
        visita={**visita, "encerrada": True},
        visita_pedida=False,
        hora_visita_perguntada=False,
    )


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if estado.pedido_confirmado:
        return ResultadoEntrada(estado=estado)
    estado = _encerrar_a_passada(estado, ctx.hoje)
    pede = pede_a_visita(ctx.textos)
    if visita_em_aberto(estado.visita, ctx.hoje) or not (pede or estado.visita_pedida):
        return ResultadoEntrada(estado=estado)
    if not pede:
        nota = NOTA_HORA_JA_PERGUNTADA if estado.hora_visita_perguntada else NOTA_VISITA_PENDENTE
        return ResultadoEntrada(estado=estado, notas=(nota,))
    return ResultadoEntrada(estado=replace(estado, visita_pedida=True), notas=(NOTA_VISITA,))
