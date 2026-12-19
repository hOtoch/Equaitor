"""Conferidor de valores (spec 065, EQ-501): todo valor em reais que o cliente le tem origem.

A IA escreve as frases de preco com as palavras dela, mas o numero nunca e dela: cada valor da
resposta tem de ter vindo de uma ferramenta, de algo ja dito na conversa ou do proprio cliente. A
conta e exata (sem tolerancia): "R$ 4.200,00" quando a ferramenta devolveu 4199.00 e valor errado.

Funcoes puras, sem IO. Dinheiro em `Decimal` com 2 casas.

- `valores_da_resposta`: os valores do texto. Com "R$" vale qualquer formato; sem "R$" so numero com
  cara de dinheiro (milhar com ponto, "4.199" ou "4.199,00"; ou centavos com virgula, "399,90").
  Nunca "128GB", "12x", "87%", "iPhone 15", hora ("14:30") ou data.
- `valores_permitidos`: junta as fontes (Decimal, "4199.00" do JSON, "R$ 4.199,00" de texto).
- `valores_sem_origem`: os valores do texto que nao estao entre os permitidos.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from decimal import Decimal, InvalidOperation
from typing import Any

_CENTAVOS = Decimal("0.01")
_UNIDADE_DEPOIS = r"(?!\s?(?:mah|gb|tb|mb|mp|hz|khz|ghz|kg|mm|cm|[wmx]\b|%|polegadas))"
_DINHEIRO = re.compile(
    r"R\$\s*(?P<rs>\d{1,3}(?:\.\d{3})+|\d+)(?:,(?P<rs_c>\d{1,2}))?(?!\d)"
    r"|(?<![\d.,])(?P<mil>\d{1,3}(?:\.\d{3})+)(?:,(?P<mil_c>\d{2}))?(?![\d.,]\d)"
    + _UNIDADE_DEPOIS
    + r"|(?<![\d.,])(?P<int>\d+),(?P<int_c>\d{2})(?!\d)"
    + _UNIDADE_DEPOIS,
    re.IGNORECASE,
)
_NUMERO_DO_CLIENTE = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?")
_EM_MIL = re.compile(r"(\d+(?:[.,]\d+)?)\s*(?:mil|k)\b", re.IGNORECASE)
_DECIMAL_PLANO = re.compile(r"\s*(\d+(?:\.\d{1,2})?)\s*")
_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(_CENTAVOS)


def _de_partes(inteiro: str, centavos: str | None) -> Decimal:
    base = inteiro.replace(".", "")
    return _centavos(Decimal(f"{base}.{centavos}" if centavos else base))


def valores_da_resposta(texto: str) -> tuple[Decimal, ...]:
    """Valores em reais do texto, na ordem em que aparecem (repetidos ficam)."""
    achados: list[Decimal] = []
    for m in _DINHEIRO.finditer(texto):
        if m.group("rs") is not None:
            achados.append(_de_partes(m.group("rs"), m.group("rs_c")))
        elif m.group("mil") is not None:
            achados.append(_de_partes(m.group("mil"), m.group("mil_c")))
        else:
            achados.append(_de_partes(m.group("int"), m.group("int_c")))
    return tuple(achados)


def _valores_da_fonte(fonte: Decimal | str) -> list[Decimal]:
    if isinstance(fonte, Decimal):
        return [_centavos(fonte)]
    plano = _DECIMAL_PLANO.fullmatch(fonte)
    if plano is not None:
        return [_centavos(Decimal(plano.group(1)))]
    return list(valores_da_resposta(fonte))


def valores_permitidos(*fontes: Iterable[Decimal | str]) -> frozenset[Decimal]:
    """Junta os valores de varias fontes em `Decimal` com 2 casas.

    Cada item e um `Decimal`, o decimal em texto do JSON ("4199.00") ou um texto com "R$" / formato
    de dinheiro ("R$ 4.199,00"); o que nao parece dinheiro e ignorado.
    """
    permitidos: set[Decimal] = set()
    for fonte in fontes:
        for item in fonte:
            permitidos.update(_valores_da_fonte(item))
    return frozenset(permitidos)


def valores_sem_origem(texto: str, permitidos: Collection[Decimal]) -> tuple[Decimal, ...]:
    """Os valores do texto que nao estao em `permitidos`, exatos e sem repetir."""
    sem_origem: list[Decimal] = []
    for valor in valores_da_resposta(texto):
        if valor not in permitidos and valor not in sem_origem:
            sem_origem.append(valor)
    return tuple(sem_origem)


def valores_do_cliente(fala: str) -> tuple[Decimal, ...]:
    """Os numeros que o cliente disse (orcamento, preco do concorrente): "4000", "3.899,90",
    "R$ 4.200", "4 mil", "5k". Qualquer numero vale: o que o cliente falou ele mesmo conhece."""
    achados: list[Decimal] = []
    for bruto in _NUMERO_DO_CLIENTE.findall(fala):
        try:
            achados.append(_centavos(Decimal(bruto.replace(".", "").replace(",", "."))))
        except InvalidOperation:
            continue
    for bruto in _EM_MIL.findall(fala):
        try:
            achados.append(_centavos(Decimal(bruto.replace(",", ".")) * 1000))
        except InvalidOperation:
            continue
    return tuple(achados)


def valores_no_json(dados: Any) -> tuple[Decimal, ...]:
    """Os valores em reais das folhas de um JSON (resultado de ferramenta, estado).

    Texto: o decimal puro ("4199.00") ou o dinheiro dentro dele ("texto_pronto"). Numero com casas
    (float/Decimal) tambem vale; inteiro solto (parcelas, capacidade) e booleano nao.
    """
    achados: list[Decimal] = []
    if isinstance(dados, dict):
        for valor in dados.values():
            achados.extend(valores_no_json(valor))
    elif isinstance(dados, list | tuple):
        for item in dados:
            achados.extend(valores_no_json(item))
    elif isinstance(dados, str):
        achados.extend(_valores_da_fonte(dados))
    elif isinstance(dados, Decimal):
        achados.append(_centavos(dados))
    elif isinstance(dados, float) and not isinstance(dados, bool):
        achados.append(_centavos(Decimal(str(dados))))
    return tuple(achados)


def frases_com_valor_sem_origem(texto: str, permitidos: Collection[Decimal]) -> tuple[str, ...]:
    """As frases (cortadas em quebra de linha e em . ! ?) que trazem valor sem origem."""
    frases: list[str] = []
    for linha in texto.splitlines():
        for frase in _FIM_DE_FRASE.split(linha):
            limpa = frase.strip()
            if limpa and valores_sem_origem(limpa, permitidos):
                frases.append(limpa)
    return tuple(frases)
