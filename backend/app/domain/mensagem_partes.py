"""Quebra da resposta da IA em ate 4 mensagens curtas de ate 200 caracteres (spec 015; limites
da spec 066, EQ-514; regras puras, sem IO).

O WhatsApp le melhor texto curto. Corta primeiro entre paragrafos, depois entre linhas e por fim
entre frases, juntando o que couber no `limite`. Nunca parte uma linha de lista (`•`, `-`, `1.`),
um valor em R$ nem a lista inteira (o cabecalho que termina em ":" vai junto dela). O que passar de
`max_partes` fica na ultima parte, onde tambem fica a pergunta final.
"""

from __future__ import annotations

import re
from collections.abc import Callable

LIMITE_PARTE = 200
MAX_PARTES = 4

_ITEM_DE_LISTA = re.compile(r"^\s*(?:[•\-*]|\d+[.)])\s+")
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
_PARAGRAFO = re.compile(r"\n\s*\n")

# (texto, separador que o precedia no original)
_Pedaco = tuple[str, str]


def _juntar(pedacos: list[_Pedaco], limite: int) -> list[_Pedaco]:
    """Junta pedacos vizinhos enquanto couber no limite, mantendo o separador original."""
    partes: list[_Pedaco] = []
    for texto, sep in pedacos:
        if partes and len(partes[-1][0]) + len(sep) + len(texto) <= limite:
            anterior, sep_anterior = partes[-1]
            partes[-1] = (anterior + sep + texto, sep_anterior)
        else:
            partes.append((texto, sep))
    return partes


def _refinar(
    pedacos: list[_Pedaco], limite: int, abrir: Callable[[str], list[_Pedaco]]
) -> list[_Pedaco]:
    """Pedaco que nao cabe e aberto no nivel de baixo; depois, junta o que couber."""
    saida: list[_Pedaco] = []
    for texto, sep in pedacos:
        if len(texto) <= limite:
            saida.append((texto, sep))
            continue
        filhos = abrir(texto)
        if len(filhos) > 1:
            saida.append((filhos[0][0], sep))
            saida.extend(filhos[1:])
        else:
            saida.append((texto, sep))
    return _juntar(saida, limite)


def _frases(texto: str, limite: int) -> list[_Pedaco]:
    frases = [f for f in _FIM_DE_FRASE.split(texto) if f.strip()]
    return _juntar([(f.strip(), " ") for f in frases], limite)


def _linhas(texto: str, limite: int) -> list[_Pedaco]:
    """Linhas do paragrafo; lista (cabecalho + itens) e um bloco so, mesmo maior que o limite."""
    blocos: list[_Pedaco] = []
    em_lista = False
    for linha in (ln.rstrip() for ln in texto.split("\n") if ln.strip()):
        item = _ITEM_DE_LISTA.match(linha) is not None
        if item and blocos:
            ultimo, sep = blocos[-1]
            if em_lista or ultimo.endswith(":"):
                blocos[-1] = (ultimo + "\n" + linha, sep)
                em_lista = True
                continue
        blocos.append((linha, "\n"))
        em_lista = item
    # um bloco de lista nunca e aberto; linha comum comprida e aberta em frases
    saida: list[_Pedaco] = []
    for bloco, sep in blocos:
        if len(bloco) > limite and _ITEM_DE_LISTA.match(bloco) is None and "\n" not in bloco:
            filhos = _frases(bloco, limite)
            saida.append((filhos[0][0], sep))
            saida.extend(filhos[1:])
        else:
            saida.append((bloco, sep))
    return _juntar(saida, limite)


def quebrar_mensagem(
    texto: str, *, limite: int = LIMITE_PARTE, max_partes: int = MAX_PARTES
) -> tuple[str, ...]:
    """A resposta em ate `max_partes` mensagens de ate `limite` caracteres (quando possivel).

    Cabendo no limite, volta inteira. Senao corta entre paragrafos, depois linhas, depois frases;
    nunca parte linha de lista nem valor. O excedente de `max_partes` vai na ultima parte e a
    pergunta final fica sempre nela. Nao devolve parte vazia.
    """
    if len(texto) <= limite or not texto.strip():
        return (texto,)
    paragrafos = [(p.strip(), "\n\n") for p in _PARAGRAFO.split(texto) if p.strip()]
    pedacos = _refinar(paragrafos, limite, lambda p: _linhas(p, limite))
    partes = [(t, s) for t, s in pedacos if t]
    if len(partes) > max_partes:
        resto = partes[max_partes - 1 :]
        ultima = resto[0][0]
        for t, s in resto[1:]:
            ultima += s + t
        partes = [*partes[: max_partes - 1], (ultima, resto[0][1])]
    return tuple(t for t, _ in partes)
