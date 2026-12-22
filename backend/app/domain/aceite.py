"""O vocabulario de "sim" do cliente (regras puras sobre texto, sem IO; spec 076).

Um lugar so para as quatro regras que leem um "sim": a pergunta respondida (`repeticao`), a troca
afirmada (`evidencia`), a escolha do aparelho oferecido (`escolha`) e o aceite da ficha
(`application/agente/aceite`). Caso real de 2026-12-22: "serve" valia numa lista e nao em outra.

Uma forma nova de dizer "sim" entra em `_VOCABULARIO`. Este modulo nao importa as quatro regras.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum
from itertools import groupby
from typing import Final


class GrupoAceite(StrEnum):
    DIRETO = "direto"
    GIRIA = "giria"
    ELOGIO = "elogio"


# Formas que as regras tambem aceitam no meio de uma frase ("sim, ta tudo certo"): cada regra
# junta estas com as que so ela tem, sempre sobre o texto sem acento e sem caixa.
MARCADORES_DE_RESPOSTA: Final = r"sim|isso|tenho|claro|uhum|aham"
"""Respondem a uma pergunta da IA (pergunta respondida e troca afirmada)."""
MARCADORES_DE_ACEITE: Final = r"sim|isso|bora|fechado|fechou|serve|beleza|ok|okay"
"""Aceitam o que a IA mostrou (aparelho oferecido e ficha)."""

# Sem acento; a letra repetida ("simmm") o padrao ja aceita.
_VOCABULARIO: Final[dict[GrupoAceite, tuple[str, ...]]] = {
    GrupoAceite.GIRIA: (
        "ss", "simm", "blz", "uhum", "aham", "bora", "demorou", "de boa", "tranquilo", "suave",
        "show", "tmj",
    ),
    GrupoAceite.DIRETO: (
        "sim", "ok", "okay", "okey", "beleza", "pode ser", "pode sim", "da sim", "isso",
        "isso mesmo", "claro", "certo", "tenho", "serve", "atende", "fechado", "fechou", "ta bom",
        "esta bom", "ta otimo", "esta otimo", "perfeito", "com certeza", "combinado", "positivo",
        "essa mesma", "esse mesmo", "quero", "vou querer", "por mim tudo bem",
    ),
    GrupoAceite.ELOGIO: ("top", "legal", "massa", "otimo", "otima", "maravilha", "adorei"),
}  # fmt: skip
_EMOJIS: Final = "👍✅👌🤝🙌🤙💪"
_ENCHIMENTO: Final = (
    "entao", "por favor", "por gentileza", "pfv", "pf", "obrigado", "obrigada", "obg", "valeu",
    "pra mim", "para mim",
)  # fmt: skip
"""Pode vir em volta do "sim" sem mudar o que ele quer dizer; sozinho nao afirma nada."""

_SEPARADORES: Final = re.compile(r"[\s.,;:!()\"'-]*")
# tom de pele e seletor de variacao dos emojis
_MODIFICADORES: Final = re.compile("[\U0001f3fb-\U0001f3ff\ufe0f]")


def _padrao(expressao: str) -> re.Pattern[str]:
    """A expressao como palavra inteira, aceitando letra repetida ("isso" exige os dois "s")."""
    palavras = []
    for palavra in expressao.split():
        letras = ((letra, len(list(iguais))) for letra, iguais in groupby(palavra))
        palavras.append("".join(f"{c}+" if n == 1 else f"{c}{{{n},}}" for c, n in letras))
    return re.compile(r"\s+".join(palavras) + r"(?!\w)")


_PADROES: Final[tuple[tuple[GrupoAceite | None, re.Pattern[str]], ...]] = (
    *((grupo, _padrao(e)) for grupo, expressoes in _VOCABULARIO.items() for e in expressoes),
    (GrupoAceite.DIRETO, re.compile(f"[{_EMOJIS}]")),
    *((None, _padrao(e)) for e in _ENCHIMENTO),
)


def _normalizar(fala: str) -> str:
    decomposto = unicodedata.normalize("NFKD", fala.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return _MODIFICADORES.sub("", sem_acento)


def _inicio_do_proximo(texto: str, posicao: int) -> int:
    achado = _SEPARADORES.match(texto, posicao)
    return achado.end() if achado else posicao


def grupos_do_aceite(fala: str) -> frozenset[GrupoAceite]:
    """Grupos da fala quando ela INTEIRA e afirmacao (mais enchimento: "entao", "por favor",
    "obrigado", "pra mim"). Vazio com "?", negacao, ressalva ou qualquer outra palavra."""
    texto = _normalizar(fala)
    grupos: set[GrupoAceite] = set()
    posicao = _inicio_do_proximo(texto, 0)
    while posicao < len(texto):
        achados = [(g, m) for g, padrao in _PADROES if (m := padrao.match(texto, posicao))]
        if not achados:
            return frozenset()
        # a expressao mais longa ("isso mesmo" antes de "isso"); no empate, a primeira
        grupo, achado = max(achados, key=lambda par: par[1].end())
        if grupo is not None:
            grupos.add(grupo)
        posicao = _inicio_do_proximo(texto, achado.end())
    return frozenset(grupos)


def afirmacao_curta(fala: str, *, com_elogio: bool = True) -> bool:
    """A fala inteira e um "sim". Sem `com_elogio`, um elogio sozinho ("top") nao conta."""
    grupos = grupos_do_aceite(fala)
    if not com_elogio:
        grupos -= {GrupoAceite.ELOGIO}
    return bool(grupos)
