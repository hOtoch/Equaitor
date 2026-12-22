"""Desinteresse e pedido de desconto na fala do cliente (spec 023).

Puro, sem IO. O CODIGO le a fala ("achei caro", "vou pensar", "tem desconto?") e decide se e
hora de oferecer a cor mais barata; a IA so conversa. A mesma funcao serve para o pedido de
desconto explicito, para o gancho do turno ter uma deteccao so.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

_PALAVRAS: Final = re.compile(r"[a-z0-9]+|[,.;!?]")
_NEGADORES: Final = frozenset({"nao", "nem", "nunca", "jamais", "sem"})
_JANELA_DA_NEGACAO: Final = 3
_FIM_DE_FRASE: Final = frozenset({",", ".", ";", "!", "?"})

_ADJETIVOS_DO_PRECO: Final = frozenset({"caro", "salgado", "puxado", "pesado"})
"""Reclamacao de preco; negada na mesma frase ('nao achei caro', 'nao e caro') nao conta."""
_APOS_CARO: Final = frozenset({"amigo", "amiga", "cliente", "senhor", "senhora"})
"""'Caro amigo' e tratamento, nao reclamacao."""
_RUINS_DEPOIS_DE_MUITO: Final = frozenset({"caro", "salgado", "puxado", "pesado", "alto", "longe"})
_SUBSTANTIVOS_DO_PRECO: Final = frozenset({"preco", "valor", "parcela", "parcelas"})

_FRASES: Final[tuple[tuple[str, ...], ...]] = (
    ("vou", "pensar"),
    ("vou", "ter", "que", "pensar"),
    ("vou", "ver", "em", "outro"),
    ("vou", "pesquisar"),
    ("nao", "compensa"),
    ("nao", "vale", "a", "pena"),
    ("fora", "do", "orcamento"),
    ("acima", "do", "orcamento"),
    ("passa", "do", "orcamento"),
    ("nao", "cabe", "no", "orcamento"),
    ("nao", "cabe", "no", "bolso"),
    ("nao", "tenho", "esse", "valor"),
    ("faz", "por", "menos"),
    ("fazer", "por", "menos"),
    ("faz", "mais", "barato"),
    ("consegue", "melhorar"),
    ("consegue", "baixar"),
    ("da", "pra", "abaixar"),
    ("da", "pra", "baixar"),
    ("tem", "como", "baixar"),
    ("tem", "como", "melhorar"),
    ("ultimo", "preco"),
    ("melhor", "preco"),
)
"""Expressoes inteiras, ja sem acento. Cada uma e uma fala de desinteresse ou de pedido de
desconto; a negacao ja faz parte delas ('nao compensa')."""
_QUEM_PEDE_DESCONTO: Final = frozenset(
    {"desconto", "descontinho", "abaixa", "abaixar", "abatimento"}
)
_PEDIDOS_DE_DESCONTO: Final[tuple[tuple[str, ...], ...]] = (
    ("faz", "por", "menos"),
    ("fazer", "por", "menos"),
    ("faz", "mais", "barato"),
    ("consegue", "melhorar"),
    ("consegue", "baixar"),
    ("da", "pra", "abaixar"),
    ("da", "pra", "baixar"),
    ("tem", "como", "baixar"),
    ("tem", "como", "melhorar"),
    ("melhorar", "o", "preco"),
    ("melhorar", "o", "valor"),
    ("melhorar", "esse", "preco"),
    ("melhorar", "esse", "valor"),
    ("baixar", "o", "preco"),
    ("baixar", "o", "valor"),
    ("baixar", "esse", "preco"),
    ("baixar", "esse", "valor"),
    ("ultimo", "preco"),
    ("melhor", "preco"),
)
"""So o pedido explicito de desconto (spec 028): 'vou pensar' e 'achei caro' nao entram."""


def _palavras(texto: str) -> list[str]:
    """As palavras da fala, sem a pergunta sobre o desconto que ja saiu (nao e pedido)."""
    sem_a_pergunta = _ORACAO.sub(
        lambda m: " " if _fala_do_desconto_dado(m.group()) else m.group(), _sem_acento(texto)
    )
    return _PALAVRAS.findall(sem_a_pergunta)


_ORACAO: Final = re.compile(r"[^,.;!?\n]+")
_O_DESCONTO: Final = re.compile(r"\b(?:desconto|descontinho|abatimento)\b")
_JA_DADO: Final = re.compile(
    r"\b(?:deram|deu|ganhei|ganhamos|tive|teve|foi|ficou|saiu|fizeram|liberaram|aplicaram)\b"
)
_DE_QUANTO: Final = re.compile(r"\b(?:quantos?|qual|que\s+(?:desconto|descontinho|abatimento))\b")
_JA_COM_DESCONTO: Final = re.compile(
    r"\bja\s+(?:ta|esta|e|vem|saiu|sai)\s+com\s+(?:o\s+|esse\s+)?(?:desconto|abatimento)\b"
)


def _sem_acento(texto: str) -> str:
    return unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()


def pergunta_do_desconto_dado(texto: str) -> bool:
    """'quanto voces deram de desconto?', 'esse valor ja ta com desconto?'. Pode vir junto de um
    pedido novo ('... da mais um?'): quem decide e `pede_desconto`, que ignora esta pergunta."""
    return any(_fala_do_desconto_dado(o) for o in _ORACAO.findall(_sem_acento(texto)))


def _fala_do_desconto_dado(oracao: str) -> bool:
    """A oracao pergunta de quanto foi o desconto, no passado, ou se o valor ja vem com ele."""
    if _JA_COM_DESCONTO.search(oracao):
        return True
    return all(p.search(oracao) for p in (_O_DESCONTO, _JA_DADO, _DE_QUANTO))


def _tem_sequencia(palavras: list[str], frase: tuple[str, ...]) -> bool:
    n = len(frase)
    return any(tuple(palavras[i : i + n]) == frase for i in range(len(palavras) - n + 1))


def _negada(palavras: list[str], i: int) -> bool:
    """Ha um negador ate 3 palavras antes de `i`, na mesma frase ('nao achei caro')."""
    j = i - 1
    while j >= 0 and i - j <= _JANELA_DA_NEGACAO and palavras[j] not in _FIM_DE_FRASE:
        if palavras[j] in _NEGADORES:
            return True
        j -= 1
    return False


def _reclama_do_preco(palavras: list[str], i: int) -> bool:
    palavra = palavras[i]
    seguinte = palavras[i + 1] if i + 1 < len(palavras) else ""
    anterior = palavras[i - 1] if i > 0 else ""
    if palavra in _ADJETIVOS_DO_PRECO:
        if palavra == "caro" and seguinte in _APOS_CARO:
            return False
        return not _negada(palavras, i)
    if palavra == "alto":
        # "preco alto", "valor alto", "muito alto"; "alto" sozinho pode ser outra coisa
        return (anterior in _SUBSTANTIVOS_DO_PRECO or anterior == "muito") and not _negada(
            palavras, i
        )
    if palavra == "muito":
        # "ta muito caro/alto/puxado"; "ta muito bom" e elogio. "tá muito" sozinho (fim da
        # frase) tambem e reclamacao.
        if anterior not in {"ta", "esta", "fica", "ficou", "tao"}:
            return False
        return (
            seguinte in _RUINS_DEPOIS_DE_MUITO or seguinte in _FIM_DE_FRASE or seguinte == ""
        ) and not _negada(palavras, i - 1)
    if palavra in _QUEM_PEDE_DESCONTO:
        return not _negada(palavras, i)
    return False


def mostra_desinteresse(texto: str) -> bool:
    """True quando o cliente reclama do preco ('achei caro', 'ta muito salgado', 'puxado', 'fora
    do orcamento', 'nao compensa'), diz que vai pensar ou pede desconto ('tem desconto?', 'faz por
    menos', 'consegue melhorar', 'abaixa'). Sem acento e sem diferenca de caixa.

    False em fala neutra ou positiva e quando o proprio cliente nega ('nao achei caro', 'nao e
    caro', 'sem desconto mesmo', 'caro amigo')."""
    palavras = _palavras(texto)
    if any(_tem_sequencia(palavras, frase) for frase in _FRASES):
        return True
    return any(_reclama_do_preco(palavras, i) for i in range(len(palavras)))


def pede_desconto(texto: str) -> bool:
    """True quando o cliente PEDE desconto ('consegue melhorar esse valor?', 'tem desconto?',
    'faz por menos', 'da pra abaixar', 'ultimo preco'). Diferente de `mostra_desinteresse`, nao
    conta reclamacao ('achei caro', 'ta puxado') nem 'vou pensar'. Negado ('sem desconto mesmo',
    'nao quero desconto') nao conta."""
    palavras = _palavras(texto)
    if any(_tem_sequencia(palavras, frase) for frase in _PEDIDOS_DE_DESCONTO):
        return True
    return any(
        palavra in _QUEM_PEDE_DESCONTO and not _negada(palavras, i)
        for i, palavra in enumerate(palavras)
    )
