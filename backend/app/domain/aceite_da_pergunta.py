"""O valor unico que a IA perguntou e o cliente aceitou (regras puras sobre texto; spec 076).

Caso real de 2026-12-22 (simulador): "desse modelo so temos 256GB... essa capacidade serve?" ->
"serve", e a capacidade nao entrava na ficha, porque o codigo so gravava o que o cliente escreve.
O "sim" so vale como prova quando a ultima resposta da IA faz UMA pergunta, de sim ou nao, sobre o
aparelho oferecido, e ha um valor unico. Na duvida, vazio: uma pergunta a mais custa menos que
gravar o que o cliente nao escolheu (spec 069).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from app.domain.aceite import afirmacao_curta
from app.domain.catalogo import canonico_exato, chave_cor
from app.domain.cores import cor_ao_cliente
from app.domain.escolha import capacidades_citadas, cita_condicao, modelos_citados
from app.domain.estoque import Condicao
from app.domain.perguntas_resposta import perguntas_da_resposta
from app.domain.repeticao import AssuntoPergunta, assuntos_da_resposta
from app.domain.valores import ModeloAparelho


@dataclass(frozen=True, slots=True)
class ValoresAceitos:
    capacidade_gb: int | None = None
    condicao: Condicao | None = None
    cor: str | None = None


# --- a pergunta --------------------------------------------------------------------------------

_NAO_E_DE_SIM_OU_NAO: Final = re.compile(
    r"\b(?:qual|quais|quanto|quantos|quanta|quantas|quando|como|onde|o que|ou|"
    r"que (?:dia|horas|cor|capacidade|tamanho|armazenamento|memoria|versao|modelo))\b"
)
_DA_OFERTA: Final = frozenset(
    {AssuntoPergunta.CAPACIDADE, AssuntoPergunta.CONDICAO, AssuntoPergunta.COR}
)
_GENERICA: Final = re.compile(r"\b(?:serve|atende|pode ser|quer ess[ea])\b")
_PELO_VALOR: Final = re.compile(
    r"\b(?:quer|prefere|seria|vai (?:ser|querer|levar)|fica(?:r)? com|vamos) (?:mesmo )?"
    r"(?:o|a|de|do|da|no|na|com)\b"
)
"""Pergunta direta sobre o valor ("quer o de 256GB?", "vai ser o preto?"): so vale se o cita."""
_OUTRO_ASSUNTO: Final = re.compile(
    # o que `assuntos_da_resposta` nao reconhece
    r"\b(?:visita\w*|entrega\w*|agendar|marcar|hoje|amanha|endereco|vendedor|atendente|"
    r"foto\w*|video\w*|simula\w*|preco|valor|desconto|preferencia|algum|alguma|mudar|"
    r"avis\w+|esper[ae]\w*|usa|atual)\b|"
    # "precisa de mais memoria?", "quer ver outra cor?": o sim pede o que nao esta na resposta
    r"\b(?:precisa|quer|queria|prefere|gostaria|procura|ver|olhar)\b[^?]*"
    r"\b(?:mais|maior|menor|menos|outr[ao]s?)\b"
)

_DO_CLIENTE: Final = re.compile(
    r"\b(?:seu|sua|teu|tua) (?:iphone|aparelho|celular|usado|galaxy|redmi|moto|poco|samsung|"
    r"xiaomi)\b"
)


def _sobre_a_oferta(pergunta: str) -> bool:
    """De sim ou nao, sobre capacidade, condicao, cor ou a oferta em geral, e sem outro assunto."""
    if any(p.search(pergunta) for p in (_NAO_E_DE_SIM_OU_NAO, _OUTRO_ASSUNTO, _DO_CLIENTE)):
        return False
    assuntos = set(assuntos_da_resposta(pergunta))
    if assuntos - _DA_OFERTA:
        return False
    if assuntos or _GENERICA.search(pergunta):
        return True
    return _PELO_VALOR.search(pergunta) is not None and _cita_valor(pergunta)


def _cita_valor(pergunta: str) -> bool:
    trechos = [pergunta]
    return bool(_capacidades(trechos) or _condicoes(trechos) or any(_nomes_de_cor(pergunta)))


# --- o texto da resposta -----------------------------------------------------------------------

_SEM_VALOR: Final = re.compile(
    r"r\$\s*\d[\d.,]*|"  # o preco nao e capacidade nem modelo
    r"\b\d+\s*(?:parcelas|meses|mes|anos?)\b|"  # "12 meses" nao e o iPhone 12
    r"\b[45]g\b|\b\d+\s*gb (?:de )?ram\b|\bblack friday\b|\bde novo\b|"
    # a cor do brinde nao e a do aparelho
    r"\b(?:capa|capinha|case|pelicula|cabo|carregador|fone|pulseira)s?"
    r"(?: (?:de|da|na|cor))* [a-z]+"
)
_FRASES: Final = re.compile(r"(?<=[.!?;])\s+|\n+")
_CORTE: Final = re.compile(r",|\b(?:mas|porem|so|apenas|somente|e sim)\b")
_NEGADO_NO_FIM: Final = re.compile(r",\s*nao (?:temos|tem|tenho)(?: mais| no momento| agora)*\W*$")
"""A negacao solta no fim ("o de 512GB, infelizmente, nao temos") nega o que veio antes dela."""
_NEGADO: Final = re.compile(
    r"\b(?:nao|nem|nunca|sem(?! juros| entrada)|esgot\w+|acabou|acabaram|indisponive\w+|"
    r"em falta|vendid[oa]s?)\b"
)
_OUTRA_MARCA: Final = re.compile(
    r"\b(?:galaxy|samsung|redmi|poco|xiaomi|motorola|moto|realme|pixel|zenfone)\b"
)


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return _SEM_VALOR.sub(" ", sem_acento.replace("semi novo", "seminovo"))


def _afirmados(texto: str) -> list[str]:
    """Os trechos do texto que nao negam ("nao temos de 512GB") nem falam do aparelho do cliente
    ("seu iPhone 13 de 256GB")."""
    return [
        trecho
        for frase in _FRASES.split(texto)
        if not _NEGADO_NO_FIM.search(frase)
        for trecho in _CORTE.split(frase)
        if not (_NEGADO.search(trecho) or _DO_CLIENTE.search(trecho))
    ]


def _cita_outro_modelo(resposta: str, modelo: str | None) -> bool:
    if any(citado != modelo for citado in modelos_citados(resposta)):
        return True
    e_iphone = modelo is None or modelo.startswith("iPhone")
    return e_iphone and _OUTRA_MARCA.search(resposta) is not None


# --- os valores --------------------------------------------------------------------------------


def _capacidades(trechos: Sequence[str]) -> set[int]:
    return {gb for t in trechos for gb in capacidades_citadas(t)}


def _condicoes(trechos: Sequence[str]) -> set[Condicao]:
    return {c for t in trechos for c in Condicao if cita_condicao(t, c)}


def _nomes_de_cor(trecho: str) -> Iterator[str]:
    """As cores do trecho, pelo nome mais longo ("titanio preto" antes de "preto")."""
    palavras = re.findall(r"[a-z0-9]+", trecho)
    i = 0
    while i < len(palavras):
        for tamanho in (3, 2, 1):
            canonico = canonico_exato(" ".join(palavras[i : i + tamanho]))
            if canonico is not None:
                yield cor_ao_cliente(canonico)
                i += tamanho
                break
        else:
            i += 1


def _cores(trechos: Sequence[str], aparelho: ModeloAparelho | None) -> set[str]:
    """Um nome por cor ("preto" e "black" sao a mesma)."""
    nomes = {chave_cor(n, aparelho): n for t in trechos for n in _nomes_de_cor(t)}
    return set(nomes.values())


def _unico[T](da_pergunta: set[T], da_resposta: set[T]) -> T | None:
    """O valor unico citado na pergunta; se ela nao cita, o unico da resposta inteira."""
    citados = da_pergunta or da_resposta
    return next(iter(citados)) if len(citados) == 1 else None


def valores_aceitos(fala: str, ultima_resposta: str | None, modelo: str | None) -> ValoresAceitos:
    """O que o "sim" da `fala` aceita da `ultima_resposta` da IA. `modelo` e o da ficha: resposta
    que cita outro modelo nao prova nada."""
    if not ultima_resposta or not afirmacao_curta(fala):
        return ValoresAceitos()
    resposta = _normalizar(ultima_resposta)
    perguntas = perguntas_da_resposta(resposta)
    if len(perguntas) != 1 or not _sobre_a_oferta(perguntas[0]):
        return ValoresAceitos()
    if _cita_outro_modelo(resposta, modelo):
        return ValoresAceitos()
    na_pergunta, na_resposta = _afirmados(perguntas[0]), _afirmados(resposta)
    aparelho = ModeloAparelho.de(modelo) if modelo else None
    return ValoresAceitos(
        capacidade_gb=_unico(_capacidades(na_pergunta), _capacidades(na_resposta)),
        condicao=_unico(_condicoes(na_pergunta), _condicoes(na_resposta)),
        cor=_unico(_cores(na_pergunta, aparelho), _cores(na_resposta, aparelho)),
    )


def sim_a_outro_assunto(fala: str, ultima_resposta: str | None) -> bool:
    """A fala e so um "sim" e a IA tinha perguntado de outro assunto (troca, data, pagamento...):
    ela responde aquela pergunta, nao escolhe o aparelho oferecido."""
    if not ultima_resposta or not afirmacao_curta(fala):
        return False
    assuntos = set(assuntos_da_resposta(ultima_resposta))
    return bool(assuntos) and not assuntos & _DA_OFERTA
