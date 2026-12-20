"""Assunto da pergunta da IA (spec 067, EQ-521): de que passo livre o texto trata.

O decisor manda o passo preferido e ate 2 alternativas (`proximo_passo.alternativas_do_turno`); o
verificador do turno precisa saber sobre qual passo a IA de fato perguntou. O reconhecimento e por
palavras inteiras, sem acento e em minusculas, so para os passos livres (`PASSOS_LIVRES`): nada de
tentar entender frases complexas. Sem palavra conhecida, `()`/`None` (o verificador deixa passar).

Spec 068 (EQ-525): `assuntos_da_pergunta` devolve TODOS os passos citados (a pergunta "o preto de
256GB ou o azul?" trata de capacidade e de cor), depois de tirar as expressoes neutras ("dia a
dia", "de novo", "bom dia"), que casavam data e condicao sem tratar delas.

Dominio puro: sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

from app.domain.proximo_passo import Passo

_ORDEM: Final[tuple[tuple[Passo, str], ...]] = (
    (Passo.CAPACIDADE, r"(?:\d+\s?)?gb|armazenamento|memoria|capacidade"),
    (Passo.CONDICAO, r"novo|novos|seminovo|seminovos|lacrado|lacrados|novinho"),
    (Passo.COR, r"cor|cores|preto|preta|branco|branca|azul|rosa|verde|vermelho|vermelha|dourado"),
    (Passo.DATA, r"quando|data|dia|dias|semana|comprar"),
    (Passo.TROCA, r"troca|trocar|aparelho atual|celular atual|aparelho antigo|usado|usados"),
    (
        Passo.PAGAMENTO_TIPO,
        r"pagamento|pagar|pix|cartao|cartoes|credito|debito|a vista|parcel\w*",
    ),
    (Passo.USO, r"usar|uso"),
    (Passo.NOME, r"seu nome|te chamar|lhe chamar|se chama"),
)
"""Na ordem natural: `assuntos_da_pergunta` os devolve nesta ordem; `assunto_da_pergunta` fica com o
primeiro. O uso so casa "usar|uso": "pra que"/"para que" aparecem em justificativas ("pra que eu ja
te passe o valor...") e nao perguntam o uso."""

_NEUTRAS: Final[re.Pattern[str]] = re.compile(
    r"(?<![a-z0-9])(?:dia a dia|de novo|bom dia)(?![a-z0-9])"
)
"""Expressoes que contem palavra de passo sem tratar dele ("dia" = data, "novo" = condicao)."""

_PADROES: Final[tuple[tuple[Passo, re.Pattern[str]], ...]] = tuple(
    (passo, re.compile(rf"(?<![a-z0-9])(?:{palavras})(?![a-z0-9])")) for passo, palavras in _ORDEM
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sem_acento.lower()


def assuntos_da_pergunta(texto: str) -> tuple[Passo, ...]:
    """Os passos livres citados pelo texto (sem acento, minusculas, sem as expressoes neutras), na
    ordem natural e sem repetir; `()` se nao reconhece nenhum."""
    normalizado = _NEUTRAS.sub(" ", _normalizar(texto))
    return tuple(passo for passo, padrao in _PADROES if padrao.search(normalizado))


def assunto_da_pergunta(texto: str) -> Passo | None:
    """O primeiro de `assuntos_da_pergunta` (a ordem natural), ou `None` se nao reconhece."""
    assuntos = assuntos_da_pergunta(texto)
    return assuntos[0] if assuntos else None
