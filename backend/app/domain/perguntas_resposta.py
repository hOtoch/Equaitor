"""Perguntas de uma resposta da IA (spec 037, item 10): quantas a mensagem faz.

O codigo so garantia PELO MENOS uma pergunta (`pergunta_final`, spec 016). Aqui se conta as
perguntas de verdade, para o verificador `uma_pergunta` pedir a reescrita quando a IA manda duas
na mesma mensagem (caso de 2026-12-14). Funcoes puras, sem IO.

Pergunta = frase que termina em "?" seguido de espaco ou do fim do texto (o "?" de uma URL,
`a?id=3`, nao conta). A frase acaba em ponto final, "!" ou "?" seguido de espaco, ou em quebra de
linha; aspas e parenteses depois do "?" ainda fecham a mesma pergunta.

Spec 052 (caso de 2026-12-17): duas oracoes interrogativas ligadas por " e " numa frase so ("Como
posso te chamar e quer conferir esse modelo?") sao duas perguntas. A frase so e dividida quando
as DUAS metades comecam como pergunta; "Qual cor e capacidade?" ou "..., mas posso te mostrar o
17 Pro e quer conferir?" continuam sendo uma. Spec 054 (EQ-397): a 2a metade tem de abrir com verbo
de pergunta (ou interrogativa, se a 1a tambem abre com uma); "Posso te mandar as fotos e voce me
diz qual prefere?" e "Quer saber como funciona a troca e quanto vale o seu?" sao uma pergunta so.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Final

from app.domain.abertura import e_pergunta_de_cumprimento

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+|\n+")
_TERMINA_EM_PERGUNTA = re.compile(r"\?+[\"')\]*_”’»]*$")


_INTERROGATIVA: Final = (
    r"qual|quais|quanto|quantos|quanta|quantas|como|quando|onde|quem|por que|porque|o que|que"
)
_VERBO_DE_PERGUNTA: Final = (
    r"quer|queria|gostaria|prefere|preferiria|pode|poderia|posso|podemos|tem|tinha|"
    r"vai|vamos|ja|deseja|aceita|topa|precisa|esta|estao|sao|seria|pretende|pensa|usa|"
    r"conhece|consegue"
)
_ABRE_PERGUNTA: Final = re.compile(rf"^(?:{_INTERROGATIVA}|voce|{_VERBO_DE_PERGUNTA})\b")
_ABRE_COM_INTERROGATIVA: Final = re.compile(rf"^(?:{_INTERROGATIVA})\b")
# a 2a oracao: so verbo de pergunta ("quer conferir?") ou interrogativa quando a 1a tambem abre
# com uma; "voce me diz qual prefere" e "quanto vale o seu" depois de "quer saber ..." continuam o
# pedido da 1a (EQ-397, caso de 2026-12-17)
_ABRE_SEGUNDA_VERBO: Final = re.compile(rf"^(?:{_VERBO_DE_PERGUNTA})\b")
_ENTRE_ORACOES: Final = re.compile(r"\s+e\s+", re.IGNORECASE)
_MIN_PALAVRAS_DA_SEGUNDA: Final = 2


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _abre_pergunta(oracao: str) -> bool:
    return _ABRE_PERGUNTA.match(_sem_acento(oracao.strip())) is not None


def _e_segunda_pergunta(esquerda: str, direita: str) -> bool:
    """A 2a oracao abre uma pergunta nova: verbo de pergunta, ou interrogativa quando a 1a tambem
    abre com interrogativa (e nao com "quer saber ...", que a 2a so completa)."""
    segunda = _sem_acento(direita.strip())
    if _ABRE_SEGUNDA_VERBO.match(segunda):
        return True
    primeira = _sem_acento(esquerda.strip())
    return (
        _ABRE_COM_INTERROGATIVA.match(segunda) is not None
        and _ABRE_COM_INTERROGATIVA.match(primeira) is not None
    )


def _dividir_emendadas(frase: str) -> list[str]:
    """Divide em duas perguntas quando ha " e " entre duas oracoes que abrem como pergunta."""
    for achado in _ENTRE_ORACOES.finditer(frase):
        esquerda = frase[: achado.start()].rstrip(" ,;")
        direita = frase[achado.end() :]
        if (
            _abre_pergunta(esquerda)
            and _e_segunda_pergunta(esquerda, direita)
            and len(direita.split()) >= _MIN_PALAVRAS_DA_SEGUNDA
            and "?" not in esquerda
        ):
            return [f"{esquerda}?", *_dividir_emendadas(direita)]
    return [frase]


def perguntas_da_resposta(texto: str) -> list[str]:
    """As frases do texto que terminam com "?" de verdade, na ordem em que aparecem. Duas
    oracoes interrogativas emendadas por " e " contam como duas (spec 052)."""
    frases = (f.strip() for f in _FIM_DE_FRASE.split(texto))
    perguntas: list[str] = []
    for frase in frases:
        if _TERMINA_EM_PERGUNTA.search(frase):
            perguntas.extend(_dividir_emendadas(frase))
    return perguntas


_SAUDACAO_CURTA: Final = re.compile(
    r"^(?:(?:oi+|ol[aá]|opa|e a[ií]|eai|bom dia|boa tarde|boa noite|mas)\b[\s,!.:;-]*)+",
    re.IGNORECASE,
)
_ABRE_PERGUNTA_DO_CLIENTE: Final = re.compile(
    r"^(?:qual|quais|quanto|quantos|quanta|quantas|como|onde|quando|tem|é|será|sera|por ?que"
    r"|e o|e a|e os|e as)\b",
    re.IGNORECASE,
)
_INTERROGACAO: Final = re.compile(r"\?(?:\s|$)")


def tem_interrogacao(texto: str) -> bool:
    """A fala tem "?" de verdade (EQ-517): o de uma URL, `a?id=3`, nao conta. Com a ficha mudando
    no turno e o unico sinal de pergunta do cliente: "e pra trabalho" e "quanto antes melhor"
    abrem com palavra de pergunta, mas sao resposta."""
    return _INTERROGACAO.search(texto.strip()) is not None


def e_pergunta_do_cliente(texto: str) -> bool:
    """A fala do cliente pergunta algo (spec 066): tem "?" (o de uma URL, `a?id=3`, nao conta) ou
    comeca, depois de uma saudacao curta, com palavra de pergunta ("qual", "quanto", "como",
    "onde", "quando", "tem", "é", "será", "por que", "e o", "e a"). A palavra de pergunta so vale
    quando a ficha nao mudou no turno (EQ-517); com a ficha mudando, use `tem_interrogacao`."""
    corpo = texto.strip()
    if tem_interrogacao(corpo):
        return True
    sem_saudacao = _SAUDACAO_CURTA.sub("", corpo)
    return _ABRE_PERGUNTA_DO_CLIENTE.match(sem_saudacao) is not None


def mais_de_uma_pergunta(texto: str) -> bool:
    """Duas perguntas ou mais; o cumprimento curto ("tudo bem?") e cortesia e nao conta."""
    reais = [p for p in perguntas_da_resposta(texto) if not e_pergunta_de_cumprimento(p)]
    return len(reais) >= 2


def inserir_antes_da_pergunta(texto: str, frase: str) -> str:
    """A `frase` entra antes da ULTIMA frase com pergunta de verdade do texto; sem pergunta, no fim.

    O resto do texto fica igual (mesma ordem, mesmas frases): e a rede minima dos valores (spec
    054), que acrescenta o valor calculado pelo codigo sem refazer o texto da IA. O cumprimento
    curto ("tudo bem?") e o "?" de uma URL nao sao a pergunta. A frase leva o mesmo espaco que
    separava a pergunta da anterior (espaco simples ou quebra de linha).
    """
    corpo = texto.strip()
    if not corpo:
        return frase
    inicio = 0
    pergunta_em: int | None = None
    separador = " "
    achados = [*_FIM_DE_FRASE.finditer(corpo), None]
    for achado in achados:
        fim = achado.start() if achado is not None else len(corpo)
        trecho = corpo[inicio:fim]
        if _TERMINA_EM_PERGUNTA.search(trecho) and not e_pergunta_de_cumprimento(trecho):
            pergunta_em = inicio
            separador = _espaco_antes(corpo, inicio) or " "
        if achado is not None:
            inicio = achado.end()
    if pergunta_em is None:
        return f"{corpo} {frase}"
    return f"{corpo[:pergunta_em]}{frase}{separador}{corpo[pergunta_em:]}"


def _espaco_antes(texto: str, posicao: int) -> str:
    """O espaco em branco colado logo antes de `posicao`."""
    antes = texto[:posicao]
    return antes[len(antes.rstrip()) :]
