"""Assunto da pergunta da IA (spec 067, EQ-521): de que passo livre o texto trata.

O decisor manda o passo preferido e ate 2 alternativas (`proximo_passo.alternativas_do_turno`); o
verificador do turno precisa saber sobre qual passo a IA de fato perguntou. O reconhecimento e por
palavras inteiras, sem acento e em minusculas, so para os passos livres (`PASSOS_LIVRES`): nada de
tentar entender frases complexas. Sem palavra conhecida, `None` (o verificador deixa passar).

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
    (Passo.USO, r"usar|uso|pra que|para que"),
    (Passo.NOME, r"seu nome|te chamar|lhe chamar|se chama"),
)
"""Na ordem natural: quando a pergunta cita mais de um assunto, vence o primeiro daqui. O uso fica
perto do fim porque "para que" aparece em justificativas ("para que eu te passe o valor...")."""

_PADROES: Final[tuple[tuple[Passo, re.Pattern[str]], ...]] = tuple(
    (passo, re.compile(rf"(?<![a-z0-9])(?:{palavras})(?![a-z0-9])")) for passo, palavras in _ORDEM
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    return sem_acento.lower()


def assunto_da_pergunta(texto: str) -> Passo | None:
    """O passo livre de que a pergunta trata, pelas palavras (sem acento, minusculas); `None` se nao
    reconhece. Mais de um assunto reconhecido: o primeiro na ordem natural."""
    normalizado = _normalizar(texto)
    for passo, padrao in _PADROES:
        if padrao.search(normalizado):
            return passo
    return None
