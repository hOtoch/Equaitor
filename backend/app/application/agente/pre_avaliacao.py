"""Tira do texto da IA o aviso "pre-avaliacao, valor final confirmado na loja com o aparelho em
maos" (spec 079, pedido do dono em 2026-12-23).

Sai so a oracao do aviso, com a ligacao que a prende ("mas", "lembrando que"); o resto da frase
fica. O que so parece o aviso fica inteiro: "o vendedor confirma o valor com você" responde o preco
de um item que o codigo nao tem, e "a bateria é confirmada na loja" e fato do aparelho. Por isso o
aviso fraco (sem "final" nem "aparelho em maos") so conta na frase que traz um valor em R$.
O motivo de a troca ir para a loja ("como a tela já foi trocada, ...") continua sendo dito.
"""

from __future__ import annotations

import re

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")
_PRE = r"pr[eé][ -]?(?:avalia[cç][aã]o|an[aá]lise)"
_NA_LOJA = r"(?:na|em|pela)\s+loja"
_EM_MAOS = r",?\s*com\s+o\s+(?:seu\s+)?aparelho\s+(?:em|na)\s+m[aã]os?"
_SER = r"(?:é|e|ser[aá]|s[aã]o|ser[aã]o|sendo|fica|ficam|s[oó]\s+é)"
_VALOR = r"(?:os?\s+)?(?:valor(?:es)?|pre[cç]os?)"
_CONFIRMADO = rf"(?:{_SER}\s+)?confirmad[oa]s?\s+(?:pelo\s+vendedor\s+)?{_NA_LOJA}"
_QUEM = (
    rf"(?:(?:{_NA_LOJA},?\s+)?(?:a\s+loja|o\s+vendedor|a\s+gente)\s+confirma"
    rf"|(?:{_NA_LOJA},?\s+)?confirmamos)"
)
# "confirma o valor da entrega" e "o valor e o horário" sao outra conversa
_SO_O_VALOR = r"(?!\s+(?:d[aeo]s?|final)\b)(?!\s+e\s+(?:os?|as?)\s)"
_DE_QUE = r"(?:\s+d[aeo]s?\s+[^,.;:!?$]{1,40}?)?"

_FORTE = (
    rf"{_VALOR}\s+fina(?:l|is){_DE_QUE}\s+{_CONFIRMADO}(?:{_EM_MAOS})?"
    rf"|{_VALOR}{_DE_QUE}\s+{_CONFIRMADO}{_EM_MAOS}"
    rf"|{_VALOR}\s+da\s+troca\s+{_CONFIRMADO}"
    rf"|{_QUEM}\s+(?:o\s+)?(?:valor|pre[cç]o)\s+final{_SO_O_VALOR}(?:\s+{_NA_LOJA})?(?:{_EM_MAOS})?"
    rf"|(?:{_VALOR}\s+final\s+)?{_QUEM}(?:\s+(?:tudo|(?:o\s+)?(?:valor|pre[cç]o)))?(?:\s+{_NA_LOJA})?{_EM_MAOS}"
    rf"|a\s+(?:confirma[cç][aã]o|avalia[cç][aã]o)\s+final\s+{_SER}\s+(?:feita\s+)?{_NA_LOJA}"
    rf"(?:{_EM_MAOS})?"
    rf"|(?:{_VALOR}(?:\s+final)?\s+)?sujeit[oa]s?\s+(?:a|à)\s+(?:confirma[cç][aã]o|avalia[cç][aã]o)"
    rf"(?:\s+do\s+(?:seu\s+)?aparelho)?(?:\s+{_NA_LOJA}(?:{_EM_MAOS})?|{_EM_MAOS})"
    rf"|(?:est[ae]|ess[ae]|isso|iss?to)\s+(?:valor\s+)?é\s+(?:(?:s[oó]|apenas|somente)\s+)?uma\s+"
    rf"{_PRE}\b"
    rf"|(?:numa|(?:como|em|por)(?:\s+uma)?)\s+{_PRE}\b(?:\s+que\s+a\s+loja\s+confirma)?"
)
_FRACO = (
    rf"{_VALOR}\s+{_CONFIRMADO}"
    rf"|{_QUEM}\s+(?:o\s+)?(?:valor|pre[cç]o){_SO_O_VALOR}(?:\s+{_NA_LOJA})?(?=\s*(?:[,.;:!?)]|$))"
)
_LIGACAO = (
    r"(?:(?:e|mas|por[eé]m|s[oó]|sendo|lembrando|lembrar|lembre-se|vale|j[aá]|pois|porque|com|de|que"
    r"|a[ií]|tudo)\s+){0,5}"
)
# "no dia da retirada", "quando você trouxer o aparelho": o complemento sai com o aviso
_COMPLEMENTO = (
    r"(?:\s+(?:no|na|quando|depois|antes|ap[oó]s|ao|durante|assim)\b[^,.;:!?\n]{0,80}?"
    r"(?=[,.;:!?\n]|\s+e\s|$))?"
)


def _oracao(aviso: str) -> re.Pattern[str]:
    return re.compile(
        rf"(?P<liga>[,;:]?\s*(?<!\w){_LIGACAO})(?<!\w)(?:{aviso})(?!\w){_COMPLEMENTO}",
        re.IGNORECASE,
    )


_AVISO_FORTE = _oracao(_FORTE)
_AVISO_FRACO = _oracao(_FRACO)
_E_UMA_PRE = re.compile(
    rf"(?:^|(?<=[,;:]))\s*(?:e\s+)?é\s+(?:(?:s[oó]|apenas|somente)\s+)?uma\s+{_PRE}\b"
    rf"|^na\s+{_PRE},?\s+|\s+na\s+{_PRE}(?=\s*[,.;:!?]|$)|\s*\((?:como\s+)?{_PRE}\)",
    re.IGNORECASE,
)
_SO_PRE = re.compile(rf"\b{_PRE}\b", re.IGNORECASE)
_VALOR_DE = re.compile(
    rf"\b(valor(?:\s+da\s+troca)?)\s+de\s+(\*?R\$\s*\d[\d.]*(?:,\d+)?\*?)\s+{_CONFIRMADO}"
    rf"(?:{_EM_MAOS})?",
    re.IGNORECASE,
)
_MOTIVO = re.compile(r"^(?:como|j[aá]\s+que|porque|por)\b[^,]+$", re.IGNORECASE)
_SOBRE = re.compile(r"^(?:sobre|no\s+caso)\b[^,]+$", re.IGNORECASE)
_INTRODUCAO = re.compile(r"^(?:com|quando|se|quanto\s+a[os]?|lembrando)\b[^,$]+$", re.IGNORECASE)
_LIGACAO_SOLTA = re.compile(
    r"(?:(?:^|[,;:]\s*|\s+[—–-]\s*)(?:[\w-]+\s+){0,3}que|[,;:]\s*(?:e|mas|por[eé]m|pois|com|s[oó])"
    r"|(?:^|[,;]\s*)(?:(?:e|mas|s[oó])\s+){0,2}lembrando\s*:?|\s+(?:e|mas|por[eé]m))\s*$",
    re.IGNORECASE,
)
# "..., reforçando" ou "Te aviso" antes do "que" que saiu com o aviso
_ANTES_DO_QUE = re.compile(r"(?:^|[,;:]\s+)(?:[^\W\d][\w-]*\s*){1,4}$")
_ROTULO = re.compile(
    r"^\W*(?:obs|observa[cç][aã]o|aten[cç][aã]o|importante|t[aá]|ok|viu|certo|combinado|beleza"
    r"|tudo\s+bem)\W*$",
    re.IGNORECASE,
)
_AVALIADO_NA_LOJA = ", a avaliação dele é feita na loja"


def _estimativa(m: re.Match[str]) -> str:
    return "Estimativa" if m.group(0)[:1].isupper() else "estimativa"


def _frase(original: str) -> str:
    """A frase sem a oracao do aviso (vazia quando ela so traz o aviso)."""
    frase = _VALOR_DE.sub(r"\1 é de \2", original)
    padroes = (_AVISO_FORTE, _AVISO_FRACO) if "R$" in frase else (_AVISO_FORTE,)
    for padrao in padroes:
        inicio = 0
        while m := padrao.search(frase, inicio):
            antes, depois = frase[: m.start()], frase[m.end() :]
            if _MOTIVO.match(antes.strip()):
                antes = antes.rstrip() + _AVALIADO_NA_LOJA
                inicio, frase = len(antes), antes + depois
                continue
            if _SOBRE.match(antes.strip()):
                return original
            if m["liga"].lower().rstrip().endswith("que"):
                antes = _ANTES_DO_QUE.sub("", antes)
            if _INTRODUCAO.match(antes.strip()):
                antes = ""
            antes = _LIGACAO_SOLTA.sub("", antes)
            inicio, frase = len(antes), antes + depois
    frase = _E_UMA_PRE.sub(lambda m: " " if m.end() < len(m.string) else "", frase)
    frase = _SO_PRE.sub(_estimativa, frase)
    if frase == original:
        return original
    frase = re.sub(r"[ \t]+(?=[.,;:!?])", "", frase.replace("()", ""))
    frase = re.sub(r"[,;:]+(?=[.!?]|$)", "", frase)
    frase = re.sub(r"^[\s,;:]*(?:(?:e|mas|por[eé]m)\s+)?", "", frase, flags=re.IGNORECASE).strip()
    if re.search(r"[^\W_]", frase) is None or _ROTULO.match(frase):
        return ""
    return frase[:1].upper() + frase[1:]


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
