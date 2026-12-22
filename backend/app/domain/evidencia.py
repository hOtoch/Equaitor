"""Evidencia de que o cliente informou um campo da ficha (regras puras sobre texto, sem IO).

O LLM le a fala e chama a ferramenta com o valor; o codigo so grava se houver prova de que o
cliente falou do assunto: ele o citou na mensagem (`fala_cita`) ou a IA acabou de perguntar sobre
ele (`assuntos_perguntados` da ultima resposta). Sem prova, o campo continua nulo e vira pergunta.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum

from app.domain.aceite import MARCADORES_DE_RESPOSTA, afirmacao_curta


class Assunto(StrEnum):
    TROCA = "troca"
    DATA = "data"
    PAGAMENTO = "pagamento"
    PARCELAS = "parcelas"
    BANDEIRA = "bandeira"
    ENTRADA = "entrada"


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


_DIAS = r"segunda|terca|quarta|quinta|sexta|sabado|domingo"

_NA_FALA: dict[Assunto, re.Pattern[str]] = {
    Assunto.TROCA: re.compile(
        r"troc|usad|(pra|para) dar|dar (o|um|meu)|na entrada|celular antigo|aparelho antigo"
    ),
    Assunto.DATA: re.compile(
        rf"\b(hoje|hj|amanha|agora|semana|mes|ano que vem|dia \d{{1,2}}|\d{{1,2}}/\d{{1,2}}|"
        rf"{_DIAS}|fim de semana|final de semana|proxim\w*|natal|salario|quando|logo|daqui)\b"
    ),
    Assunto.PAGAMENTO: re.compile(
        r"\b(pix|a vista|avista|dinheiro|especie|cartao|credito|debito|parcel\w*|\d{1,2} ?x|"
        r"vezes|boleto|link|transferencia|entrada)\b"
    ),
    Assunto.PARCELAS: re.compile(r"\b(\d{1,2} ?x|vezes|parcel\w*|a vista|avista)\b"),
    Assunto.BANDEIRA: re.compile(
        r"\b(visa|master\w*|elo|amex|american|hiper\w*|diners|bandeira)\b"
    ),
    Assunto.ENTRADA: re.compile(r"\b(entrada|sinal)\b"),
}

_NA_PERGUNTA: dict[Assunto, re.Pattern[str]] = {
    Assunto.TROCA: re.compile(r"troc|usad"),
    Assunto.DATA: re.compile(r"\b(quando|data|que dia|prazo)\b"),
    Assunto.PAGAMENTO: re.compile(r"\b(pagar|pagamento|pix|debito|credito|a vista)\b"),
    Assunto.PARCELAS: re.compile(r"\b(vezes|parcel\w*)\b"),
    Assunto.BANDEIRA: re.compile(r"\bbandeira\b"),
    Assunto.ENTRADA: re.compile(r"\b(valor|quanto)\b.{0,20}\bentrada\b"),
}

_FRASE = re.compile(r"[^.!?\n]*\?")

_NEGA_TROCA = re.compile(
    r"^\W*(nao|nenhum|nada)\b|"
    r"\b(nao (tenho|vou|quero|tem)|sem troca|nada (pra|para) (dar|trocar))\b"
)
_TENHO_APARELHO = re.compile(
    r"\btenho (um|uma|o|a)\b.{0,20}\b(iphone|galaxy|samsung|xiaomi|redmi|motorola|moto)\b"
)
_AFIRMA = re.compile(rf"\b({MARCADORES_DE_RESPOSTA}|vou dar|quero dar|bora|pode ser)\b")
_APARELHO = re.compile(
    r"\b(iphone|galaxy|samsung|xiaomi|redmi|motorola|moto|\d{1,2} ?(pro|max|plus|mini)?)\b"
)


def fala_cita(assunto: Assunto, fala: str) -> bool:
    """A fala do cliente toca no assunto ("compro hoje" cita a data; "quero o cinza", nada)."""
    return _NA_FALA[assunto].search(_normalizar(fala)) is not None


def assuntos_perguntados(resposta: str) -> frozenset[Assunto]:
    """Os assuntos das frases com "?" da resposta da IA (o que o cliente vai responder)."""
    perguntas = " ".join(_FRASE.findall(_normalizar(resposta)))
    return frozenset(a for a, p in _NA_PERGUNTA.items() if p.search(perguntas))


def afirma_troca(fala: str, *, perguntou: bool) -> bool:
    """O cliente disse que tem aparelho para a troca? Citou a troca, ou a IA perguntou e ele
    respondeu que sim ou com o aparelho. Negativa ("nao tenho") nunca conta, e elogio ("top")
    nao e resposta sobre a troca (spec 076)."""
    normal = _normalizar(fala)
    if _NEGA_TROCA.search(normal):
        return False
    if fala_cita(Assunto.TROCA, fala) or _TENHO_APARELHO.search(normal):
        return True
    return perguntou and (
        _AFIRMA.search(normal) is not None
        or _APARELHO.search(normal) is not None
        or afirmacao_curta(fala, com_elogio=False)
    )


# --- partes do aparelho usado (spec 071, T2) ----------------------------------------------------


class ParteUsado(StrEnum):
    TELA = "tela"
    TRASEIRA = "traseira"
    CARCACA = "carcaca"
    BATERIA = "bateria"
    CAMERA = "camera"
    PECA = "peca"


_PARTES: dict[ParteUsado, re.Pattern[str]] = {
    ParteUsado.TELA: re.compile(r"\btela|\bfrente\b|\bdisplay"),
    ParteUsado.TRASEIRA: re.compile(r"\btraseir[ao]|vidro de tras|\batras\b"),
    ParteUsado.CARCACA: re.compile(r"carcaca|\blateral|\blaterais|arranh|amassad|marca de uso"),
    ParteUsado.BATERIA: re.compile(r"\bbateria|\b\d{2,3} ?%|\bsaude"),
    ParteUsado.CAMERA: re.compile(r"\bcamera"),
    ParteUsado.PECA: re.compile(r"\bpeca|trocad|original"),
}

_SEM_AVARIAS = re.compile(
    r"perfeit|\bsem nada\b|tudo (ok|certo|certinho)|\bintact|\bzerad|impecav|"
    r"\bnenhum (risco|arranh\w*|defeito|dano|detalhe)|\bdefeito nenhum|"
    r"\bsem (nenhum )?(risco|arranh\w*|defeito|trincad\w*|marca\w*|amassad\w*|dano\w*)"
)
_NEGA_SEM_AVARIAS = re.compile(
    r"\bnao (esta|ta|fica|e)\b.{0,12}(perfeit|tudo (ok|certo)|intact|zerad|impecav)"
)


def partes_citadas(texto: str) -> frozenset[ParteUsado]:
    """Partes do usado que o texto cita ("tela"/"frente"/"display", "traseira", "carcaca"/
    "arranhao"/"lateral", "bateria"/"87%", "camera", "peca"/"trocada"), sem acento e sem caixa."""
    normal = _normalizar(texto)
    return frozenset(p for p, rx in _PARTES.items() if rx.search(normal))


def afirma_sem_avarias(fala: str) -> bool:
    """Fala generica de aparelho sem nada ("perfeito", "sem nada", "tudo ok", "intacto",
    "zerado", "impecavel", "nenhum risco"). Negada ("nao ta perfeito") nao conta."""
    normal = _normalizar(fala)
    return _SEM_AVARIAS.search(normal) is not None and _NEGA_SEM_AVARIAS.search(normal) is None
