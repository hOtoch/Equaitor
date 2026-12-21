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
- com a hora ja perguntada, a nota manda marcar so com o dia (ou o periodo), sem repetir a pergunta;
- o pedido que nao vira visita nao prende a conversa (EQ-559): no segundo turno seguido em que o
  cliente muda de assunto sem perguntar nada (nem falar de visita, dia ou hora), o pedido e
  desligado e o objetivo volta ao normal. Pergunta de preco, parcelas, pagamento, troca ou estoque
  nao conta: a IA responde e volta a combinar a visita (PRD 073; revisao 1 do PR #511). O turno
  que responde ao "que horas?" e sempre o primeiro, entao nunca desliga.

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

# o que ainda e assunto de visita num turno sem as palavras do pedido ("qualquer hora", "as 15")
_VISITA_NA_FALA = re.compile(
    r"\b(manha|tarde|noite|semana|horas?|horarios?|meio[- ]?dia)\b"
    r"|\b(visita\w*|loja|endereco|onde fica)\b"
    r"|\b\d{1,2} ?(h|hs|hrs?)\b|\b\d{1,2}:\d{2}\b|\bas \d{1,2}\b"
    r"|\b(vou|vamos|ir|passar|passo|chegar) (ate )?(ai|la)\b"
)
# pergunta do cliente, com ou sem "?" ("e em 12x", "tem o azul", "o valor no debito")
_PERGUNTA_NA_FALA = re.compile(
    r"\?"
    r"|\b(quanto|quanta|quantos|quantas|qual|quais|como|quando|onde|tem|da pra|aceit\w+|"
    r"parcel\w+)\b"
    r"|\b(precos?|valor(es)?|pix|cartao|debito|credito|troca|estoque|garantia)\b"
    r"|\b\d{1,2} ?x\b"
)
_TURNOS_SEM_FALAR_DA_VISITA: Final = 2


def _sem_acento(textos: Sequence[str]) -> str:
    base = unicodedata.normalize("NFKD", " ".join(textos).lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def cita_o_dia(textos: Sequence[str]) -> bool:
    """Alguma fala do turno diz o dia da ida a loja ("amanha", "sabado", "dia 23")."""
    return _DIA_NA_FALA.search(_sem_acento(textos)) is not None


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


def _contar_o_silencio(
    estado: EstadoAtendimento, textos: Sequence[str], hoje: date
) -> EstadoAtendimento:
    """Conta os turnos seguidos, com a visita pedida e nao marcada, em que o cliente muda de
    assunto: sem falar de visita, dia ou hora e sem perguntar nada; no segundo desliga o pedido (e
    a hora perguntada). Fora disso a contagem e zero."""
    fala = _sem_acento(textos)
    falou = (
        pede_a_visita(textos)
        or cita_o_dia(textos)
        or _VISITA_NA_FALA.search(fala) is not None
        or _PERGUNTA_NA_FALA.search(fala) is not None
    )
    pendente = estado.visita_pedida and not visita_em_aberto(estado.visita, hoje)
    turnos = estado.turnos_sem_falar_da_visita + 1 if pendente and not falou else 0
    if turnos < _TURNOS_SEM_FALAR_DA_VISITA:
        return replace(estado, turnos_sem_falar_da_visita=turnos)
    return replace(
        estado,
        visita_pedida=False,
        hora_visita_perguntada=False,
        turnos_sem_falar_da_visita=0,
    )


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    if estado.pedido_confirmado:
        return ResultadoEntrada(estado=estado)
    estado = _contar_o_silencio(_encerrar_a_passada(estado, ctx.hoje), ctx.textos, ctx.hoje)
    pede = pede_a_visita(ctx.textos)
    if visita_em_aberto(estado.visita, ctx.hoje) or not (pede or estado.visita_pedida):
        return ResultadoEntrada(estado=estado)
    if not pede:
        nota = NOTA_HORA_JA_PERGUNTADA if estado.hora_visita_perguntada else NOTA_VISITA_PENDENTE
        return ResultadoEntrada(estado=estado, notas=(nota,))
    return ResultadoEntrada(estado=replace(estado, visita_pedida=True), notas=(NOTA_VISITA,))
