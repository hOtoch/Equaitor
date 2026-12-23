"""Tira do texto da IA o aviso "pre-avaliacao, valor final confirmado na loja com o aparelho em
maos" (spec 079, pedido do dono em 2026-12-23).

A frase nunca sai quebrada (revisao do PR #517), porque so ha dois tratamentos:
- **cortar**, so nas formas em que a sobra e completa: a frase que so traz o aviso, o aviso entre
  parenteses e o aviso no fim, preso por uma ligacao da lista fechada `_LIGACAO`;
- **trocar**, em todo o resto: a oracao do aviso vira outra oracao completa ("o vendedor acompanha
  tudo com você"), que cabe depois de qualquer ligacao ("então", "por isso", "com a tela trocada,").
  Se a frase fala de peca trocada ou defeito, a oracao e "a avaliação é feita na loja".
A palavra "pre-avaliacao" que sobrar vira "estimativa".

"O vendedor confirma o valor com você" nao e o aviso: responde o preco de um item que o codigo nao
tem. Sem "final", "da troca" nem "aparelho em maos", so o fim de uma frase com R$ conta como aviso.
"""

from __future__ import annotations

import re

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
_I = r"(?<![^\W_])"  # comeco de palavra; o "_" do italico do WhatsApp nao e letra
_F = r"(?![^\W_])"
_PRE = r"pr[eé][ -]?(?:avalia[cç][aã]o|an[aá]lise)"
_NA_LOJA = r"(?:na|em|pela)\s+loja"
_EM_MAOS = r",?\s*com\s+o\s+(?:seu\s+)?aparelho\s+(?:em|na)\s+m[aã]os?"
_SER = r"(?:é|e|ser[aá]|s[aã]o|ser[aã]o|fica|ficam|s[oó]\s+é)"
_VALOR = r"(?:os?\s+)?(?:valor(?:es)?|pre[cç]os?)"
_CONFIRMADO = rf"confirmad[oa]s?\s+(?:pelo\s+vendedor\s+)?{_NA_LOJA}"
_QUEM = (
    rf"(?:(?:{_NA_LOJA},?\s+)?(?:a\s+loja|o\s+vendedor|a\s+gente)\s+confirma"
    rf"|(?:{_NA_LOJA},?\s+)?confirmamos)"
)
# "confirma o valor final da entrega" e "o valor final e o horário" sao outra conversa
_SO_O_VALOR = r"(?!\s+d[aeo]s?\b)(?!\s+e\s+(?:os?|as?)\s)"
_DE_QUE = r"(?:\s+d[aeo]s?\s+[^,.;:!?$]{1,40}?)?"
_COM_VOCE = r"(?:\s+(?:com|pra|para)\s+você)?"

# oracao completa (sujeito e verbo)
_ORACAO = (
    rf"(?:{_VALOR}\s+fina(?:l|is){_DE_QUE}\s+{_SER}\s+{_CONFIRMADO}(?:{_EM_MAOS})?"
    rf"|{_VALOR}{_DE_QUE}\s+{_SER}\s+{_CONFIRMADO}{_EM_MAOS}"
    rf"|{_VALOR}\s+da\s+troca\s+{_SER}\s+{_CONFIRMADO}"
    rf"|{_QUEM}\s+(?:o\s+)?(?:valor|pre[cç]o)\s+final{_SO_O_VALOR}(?:\s+{_NA_LOJA})?(?:{_EM_MAOS})?"
    rf"|(?:{_VALOR}\s+final,?\s+)?{_QUEM}(?:\s+(?:tudo|(?:o\s+)?(?:valor|pre[cç]o)(?:\s+final)?))?"
    rf"(?:\s+{_NA_LOJA})?{_EM_MAOS}"
    rf"|a\s+(?:confirma[cç][aã]o|avalia[cç][aã]o)\s+final\s+{_SER}\s+(?:feita\s+)?{_NA_LOJA}"
    rf"(?:{_EM_MAOS})?){_COM_VOCE}"
)
# sem verbo conjugado: "valor final confirmado na loja", "sujeito a confirmação na loja"
_NOMINAL = (
    rf"(?:{_VALOR}\s+final{_DE_QUE}\s+(?:sendo\s+)?{_CONFIRMADO}(?:{_EM_MAOS})?"
    rf"|(?:{_VALOR}(?:\s+final)?\s+)?sujeit[oa]s?\s+(?:a|à)\s+(?:confirma[cç][aã]o|avalia[cç][aã]o)"
    rf"(?:\s+do\s+(?:seu\s+)?aparelho)?(?:\s+{_NA_LOJA}(?:{_EM_MAOS})?|{_EM_MAOS}))"
)
_UMA_PRE = (
    rf"(?:(?:est[ae]|ess[ae]|isso|isto)\s+(?:valor\s+)?)?é\s+(?:(?:s[oó]|apenas|somente)\s+)?"
    rf"(?:uma\s+)?{_PRE}"
)
_COMO_PRE = rf"(?:numa|(?:como|em|por)(?:\s+uma)?)\s+{_PRE}(?:\s+que\s+a\s+loja\s+confirma)?"
_FRACA = rf"(?:{_VALOR}\s+{_SER}\s+{_CONFIRMADO}|a\s+loja\s+confirma(?:\s+o\s+valor)?)"

_TRACO = r"\s*[—–]\s*|\s+-\s+"
_LIGACAO = (
    r"(?:(?:e|mas|por[eé]m|s[oó]\s+que|sendo\s+que|pois"
    r"|(?:(?:e|mas)\s+)?(?:s[oó]\s+)?(?:vale\s+)?lembra(?:ndo|r)\s+que|(?:e|mas)\s+lembrando:)\s+)"
)
_JUNTA = rf"(?:\s*[,;:]\s*{_LIGACAO}?|\s+(?:e|mas)\s+|{_TRACO})"
_AVISO = rf"{_I}(?:{_ORACAO}|{_NOMINAL}|{_UMA_PRE}|{_COMO_PRE}|{_PRE}){_F}"
_AVISOS = rf"(?:{_AVISO})(?:{_JUNTA}(?:{_AVISO}|{_I}{_FRACA}{_F})){{0,3}}"
_MARCA = r"[\s_*~]*"

_ROTULO = (
    rf"(?:(?:obs|observa[cç][aã]o|aten[cç][aã]o|importante)\W+|{_LIGACAO}|lembre-se\s+de\s+que\s+"
    r"|lembrando:\s+)?"
)
_SO_O_AVISO = re.compile(
    rf"^{_MARCA}{_ROTULO}{_MARCA}{_AVISOS}{_MARCA}(?:,\s*(?:ok|t[aá]|viu|certo|combinado|tudo\s+bem))?"
    rf"{_MARCA}[.!?:]*{_MARCA}$",
    re.IGNORECASE,
)
_PARENTESES = re.compile(rf"\s*\({_ROTULO}{_AVISOS}\)", re.IGNORECASE)
_NO_FIM = re.compile(
    rf"(?:(?:\s*,\s*|\s*;\s*|{_TRACO}|\s+(?=(?:e|mas)\s)){_LIGACAO}{_AVISOS}"
    rf"|(?:{_TRACO}){_AVISOS}"
    rf"|\s*[,:]?\s+com\s+(?:o\s+)?{_I}{_NOMINAL}{_F}"
    rf"|\s*,\s*{_I}{_COMO_PRE}{_F}(?:{_JUNTA}{_I}(?:{_ORACAO}|{_FRACA}){_F})?"
    rf"|\s*,\s*{_I}(?:{_NOMINAL}|{_UMA_PRE}){_F}(?:{_JUNTA}(?:{_AVISO}))?)"
    rf"(?P<fim>{_MARCA}[.!?]*{_MARCA})$",
    re.IGNORECASE,
)
_FRACA_NO_FIM = re.compile(
    rf"(?:\s*,\s*|\s+(?=(?:e|mas)\s)){_LIGACAO}{_I}{_FRACA}{_F}(?P<fim>{_MARCA}[.!?]*{_MARCA})$",
    re.IGNORECASE,
)
_NA_FRASE = re.compile(rf"{_I}{_ORACAO}{_F}", re.IGNORECASE)
_NOMINAL_NA_FRASE = re.compile(rf"{_I}{_NOMINAL}{_F}", re.IGNORECASE)
_SO_PRE = re.compile(rf"{_I}{_PRE}{_F}", re.IGNORECASE)
_VALOR_DE = re.compile(
    rf"{_I}(valor(?:\s+da\s+troca)?)\s+de\s+(\*?R\$\s*\d[\d.]*(?:,\d+)?\*?)\s+{_SER}\s+"
    rf"{_CONFIRMADO}(?:{_EM_MAOS})?{_F}",
    re.IGNORECASE,
)
# so o que nunca e dito fora do aparelho usado
_FALA_DO_USADO = re.compile(
    r"\b(?:(?:tela|traseira|vidro|pe[cç]as?|bateria|c[aâ]mera|carca[cç]a|tampa)\b[^.!?]{0,30}"
    r"\btrocad[ao]s?|defeitos?|fora\s+da\s+tabela|outra\s+marca|(?:tela|pe[cç]a)\s+trocada)\b",
    re.IGNORECASE,
)
_ACOMPANHA = "o vendedor acompanha tudo com você"
_AVALIA = "a avaliação é feita na loja"
_ACOMPANHAMENTO = "acompanhamento do vendedor"


def _como(novo: str, antigo: str) -> str:
    """`novo` com a inicial maiuscula quando o trecho trocado tinha."""
    return novo[:1].upper() + novo[1:] if antigo[:1].isupper() else novo


def _frase(original: str) -> str:
    """A frase sem o aviso (vazia quando ela so traz o aviso)."""
    if _SO_O_AVISO.match(original):
        return ""
    frase = _PARENTESES.sub("", _VALOR_DE.sub(r"\1 é de \2", original))
    frase = _NO_FIM.sub(lambda m: m["fim"], frase)
    if "R$" in frase:
        frase = _FRACA_NO_FIM.sub(lambda m: m["fim"], frase)
    oracao = _AVALIA if _FALA_DO_USADO.search(frase) else _ACOMPANHA
    frase = _NA_FRASE.sub(lambda m: _como(oracao, m[0]), frase)
    frase = _NOMINAL_NA_FRASE.sub(lambda m: _como(_ACOMPANHAMENTO, m[0]), frase)
    return _SO_PRE.sub(lambda m: _como("estimativa", m[0]), frase)


def sem_pre_avaliacao(texto: str) -> str:
    """O texto sem o aviso; vazio quando ele so trazia o aviso."""
    linhas: list[str] = []
    mudou = False
    for linha in texto.split("\n"):
        frases = _FIM_DE_FRASE.split(linha.strip())
        novas = [_frase(f) for f in frases]
        if novas == frases:
            linhas.append(linha)
            continue
        mudou = True
        if mantida := " ".join(f for f in novas if f):
            linhas.append(mantida)
    if not mudou:
        return texto
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def tem_pre_avaliacao(texto: str) -> bool:
    """O texto traz o aviso (o eval usa para reprovar)."""
    return sem_pre_avaliacao(texto) != texto
