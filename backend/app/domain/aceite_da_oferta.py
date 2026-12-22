"""O que o cliente diz sobre a oferta do valor (spec 077, EQ-609): que forma de pagamento ele
perguntou e se ele quer fechar. A ficha so sai depois do aceite daquele valor.

Caso real de 2026-12-22 (simulador): "quanto fica em 5x?" e "mas e a vista?" recebiam a ficha, e
"se eu comprar a vista voces fazem um desconto?" era calculado em 5x.

Conservador de proposito: na duvida nao ha forma nem vontade de fechar, e a IA pergunta.
Comparacao sem acento e sem diferenca de caixa. Dominio puro: sem IO.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from app.domain.desinteresse import pede_desconto
from app.domain.negociacao_fala import (
    _NEGADORES,
    _negada,
    cita_concorrente,
    faz_contraproposta,
)


class FormaPerguntada(StrEnum):
    A_VISTA = "a_vista"  # "a vista", "no pix", "em dinheiro"
    DEBITO = "debito"
    CREDITO = "credito"  # "em 5x", "parcelado em 5 vezes"


@dataclass(frozen=True, slots=True)
class PedidoDeForma:
    forma: FormaPerguntada
    parcelas: int | None = None


def _plano(fala: str) -> str:
    """A fala sem acento e sem caixa, um caractere para cada um (as posicoes valem na original);
    a quebra de linha vira ponto: cada mensagem do cliente e uma oracao."""
    return "".join(
        "." if c == "\n" else unicodedata.normalize("NFKD", c)[0].lower()[0] for c in fala
    )


_PREPOSICAO: Final = r"(?:\b(?:em|no|na|de)\s+)?"


def _mencao(padrao: str) -> re.Pattern[str]:
    return re.compile(_PREPOSICAO + rf"(?:{padrao})")


_DEBITO: Final = _mencao(r"(?:\bcartao\s+(?:de\s+|no\s+)?)?\bdebito\b")
_PIX_OU_DINHEIRO: Final = re.compile(
    r"(?:\b(?:em|no|com|o)\s+)?\bpix\b|\b(?:em|no|com)\s+(?:dinheiro|especie)\b|"
    r"^\W*(?:dinheiro|especie)\b\W*$"
)
_A_VISTA: Final = _mencao(r"\ba ?vista\b")
"""Sozinho e o Pix; junto do debito ("a vista no debito") so o qualifica."""
_CREDITO: Final = (
    _mencao(r"\b(?P<n>\d{1,2})\s?(?:x|vez|vezes|parcelas?)\b"),
    # "pode ser em 5": o numero solto depois de "em" so e a parcela no fim da oracao, ou seguido de
    # palavra que fala do pagamento; "em 10 de janeiro", "em 10/01" e "em 2 lojas" nao sao (PR #515)
    re.compile(
        r"\bem\s+(?P<n>\d{1,2})(?=\s*(?:$|[.,;:!?)](?!\d))|"
        r"\s+(?:mesmo|sem juros|no cartao|no credito|por favor|pfv?|entao|fica|quanto|da|ta)\b)"
    ),
    _mencao(r"\b(?:cartao(?:\s+de\s+credito)?|credito|parcel\w*)\b"),
)
_ENTRADA: Final = re.compile(r"\bentrada\b")
"""Entrada + cartao nao e nenhuma das formas perguntaveis."""


@dataclass(frozen=True, slots=True)
class _Mencao:
    inicio: int
    fim: int
    forma: FormaPerguntada | None  # None = a entrada
    parcelas: int | None = None


def _mencoes(plano: str) -> list[_Mencao]:
    """Cada trecho da fala que cita uma forma de pagamento, negado ou nao."""
    achadas = [_Mencao(*m.span(), FormaPerguntada.DEBITO) for m in _DEBITO.finditer(plano)]
    tem_debito = bool(achadas)
    achadas += [
        _Mencao(*m.span(), FormaPerguntada.A_VISTA) for m in _PIX_OU_DINHEIRO.finditer(plano)
    ]
    forma_do_a_vista = FormaPerguntada.DEBITO if tem_debito else FormaPerguntada.A_VISTA
    achadas += [_Mencao(*m.span(), forma_do_a_vista) for m in _A_VISTA.finditer(plano)]
    sem_debito = _DEBITO.sub(lambda m: " " * len(m.group()), plano)  # "cartao de debito"
    for padrao in _CREDITO:
        for m in padrao.finditer(sem_debito):
            n = m.groupdict().get("n")
            achadas.append(_Mencao(*m.span(), FormaPerguntada.CREDITO, int(n) if n else None))
    achadas += [_Mencao(*m.span(), None) for m in _ENTRADA.finditer(plano)]
    return achadas


def _negado(plano: str, mencao: _Mencao) -> bool:
    antes = plano[: mencao.inicio].split()
    sem = bool(antes) and antes[-1] == "sem"  # "sem entrada", "sem parcelar"
    return sem or _negada(plano, mencao.inicio)


def forma_perguntada(fala: str) -> PedidoDeForma | None:
    """A unica forma de pagamento citada. None sem forma, com duas ("a vista ou em 5x?") ou
    negada."""
    plano = _plano(unicodedata.normalize("NFC", fala))
    citadas = [m for m in _mencoes(plano) if not _negado(plano, m)]
    formas = {m.forma for m in citadas}
    parcelas = {m.parcelas for m in citadas if m.parcelas is not None}
    if len(formas) != 1 or len(parcelas) > 1:
        return None
    forma = formas.pop()
    return None if forma is None else PedidoDeForma(forma, next(iter(parcelas), None))


def sem_a_forma(fala: str, forma: PedidoDeForma | None) -> str | None:
    """A fala sem as mencoes a forma da oferta; None se ela cita outra forma, outras parcelas ou
    entrada (com `forma` None, qualquer mencao e de outra forma)."""
    original = unicodedata.normalize("NFC", fala)
    plano = _plano(original)
    letras = list(original)
    for m in _mencoes(plano):
        if m.forma is None:
            if _negado(plano, m):
                continue
            return None
        if forma is None or m.forma is not forma.forma:
            return None
        if m.parcelas is not None and m.parcelas != forma.parcelas:
            return None
        letras[m.inicio : m.fim] = " " * (m.fim - m.inicio)
    return "".join(letras)


_FECHAR: Final = re.compile(
    r"\b(?:eu\s+)?(?:fecho|fechamos|levo)\b|"
    r"\b(?:pode|vamos|bora|quero|vou)\s+(?:ja\s+|logo\s+|entao\s+)?fechar\b|"
    # "pode levar" fica de fora: e pedido de entrega ("pode levar la em casa")
    r"\b(?:vamos|bora|quero|vou)\s+(?:ja\s+|logo\s+|entao\s+)?levar\b|"
    r"\b(?:fico|vou ficar|quero ficar)\s+com\s+(?:ele|ela|esse|essa)\b|"
    r"^\W*(?:entao\W+)?(?:fechado|fechou)\b"
)
_NAO_E_FECHAR: Final = re.compile(
    # condicao, ressalva ou adiamento
    r"\b(?:se|caso|desde que|quando|mas|porem|so que|talvez|acho|pensar|pensando|depois)\b|"
    # pergunta sem "?"
    r"\b(?:quanto|quantas|qual|quais|como|onde|cade|posso|consegue|conseguem|da pra|tem como|"
    r"sera que)\b|"
    # pedido junto do aceite
    r"\b(?:brinde|capinha|pelicula|carregador|fone|de graca|gratis|a menos)\b|"
    # "vou levar o meu aparelho ai", "vou levar em consideracao"
    r"\b(?:fechar|levar|levo)\s+(?:[oa]\s+)?(?:meu|minha|em consideracao)\b"
)


def quer_fechar(fala: str) -> bool:
    """ "fecho no pix", "vou levar", "pode fechar em 5x". Falso com pergunta, negacao, condicao
    ("se fizer...") ou pedido de desconto. So a forma ("pix") nao e fechar."""
    if "?" in fala:
        return False
    plano = _plano(unicodedata.normalize("NFC", fala))
    if _FECHAR.search(plano) is None or _NAO_E_FECHAR.search(plano) is not None:
        return False
    if _NEGADORES.intersection(re.findall(r"\w+", plano)):
        return False
    return not (pede_desconto(fala) or faz_contraproposta(fala) or cita_concorrente(fala))
