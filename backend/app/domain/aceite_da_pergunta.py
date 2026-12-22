"""O valor unico que a IA perguntou e o cliente aceitou (regras puras sobre texto; spec 076).

Caso real de 2026-12-22 (simulador): "desse modelo so temos 256GB... essa capacidade serve?" ->
"serve", e a capacidade nao entrava na ficha, porque o codigo so gravava o que o cliente escreve.
O "sim" so vale como prova quando a ultima resposta da IA faz UMA pergunta, de sim ou nao, que
oferece o aparelho, e ha um valor unico. Na duvida, vazio: uma pergunta a mais custa menos que
gravar o que o cliente nao escolheu (spec 069).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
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
    r"\b(?:qual|quais|quanto|quantos|quanta|quantas|quando|como|onde|o que|ou)\b"
)
_DA_OFERTA: Final = frozenset(
    {AssuntoPergunta.CAPACIDADE, AssuntoPergunta.CONDICAO, AssuntoPergunta.COR}
)
_OUTRO_ASSUNTO: Final = re.compile(
    # o que `assuntos_da_resposta` nao reconhece
    r"\b(?:visita\w*|entrega\w*|agendar|marcar|hoje|amanha|endereco|vendedor|atendente|"
    r"foto\w*|video\w*|simula\w*|preco|valor|desconto)\b"
)
_ESSA_CONDICAO: Final = re.compile(r"\bessa condicao\b")
"""Novo ou seminovo; "condicao" sozinha e do estado do usado (`assuntos_da_resposta`)."""
_DO_CLIENTE: Final = re.compile(
    r"\b(?:seu|sua|teu|tua) (?:iphone|aparelho|celular|usado|galaxy|redmi|moto|poco|samsung|"
    r"xiaomi)\b"
)

# So prova a pergunta que OFERECE o aparelho, reconhecida pela forma da ultima oracao: "[o de
# 256gb] te atende [para o presente]?", "quer o preto?", "pode ser?", "tudo bem?". Toda palavra
# dela tem de ser conhecida; o resto ("voce tem cor preferida?") nao prova nada.
_INICIO: Final = r"(?:(?:entao|e|ai|bom|certo)\s+)*"
_SERVE: Final = re.compile(
    rf"{_INICIO}(?P<antes>.*?)\s*\b(?:te )?(?:serve|atende|agrada)\b(?P<depois>.*)"
)
_QUER: Final = re.compile(
    rf"{_INICIO}(?:voce )?(?:pode ser|quer levar|quer ficar com|quer|prefere|seria|sera|vai ser|"
    r"vai querer|vai levar|fica com|vamos)\b(?P<antes>)(?P<depois>.*)"
)
_TUDO_BEM: Final = re.compile(
    rf"{_INICIO}(?P<antes>)(?:ta |esta )?(?:tudo bem|fechado|combinado|beleza|ok)(?P<depois>.*)"
)
_PARA_ALGUEM: Final = re.compile(r"\s*(?:assim |mesmo )*(?:pra|para|pro)\b.*")
_CONHECIDA: Final = re.compile(
    r"[oa]s?|uma?|de|d[oa]|em|n[oa]|ness[ea]|pra|para|voce|ele|ela|ess[ea]|est[ea]|isso|"
    r"mesm[oa]|assim|opcao|modelo|aparelho|iphone|pro|max|plus|mini|air|se|g|gb|gigas?|tb|teras?|"
    r"capacidade|memoria|cor|condicao|nov[oa]|lacrad[oa]|seminov[oa]|usado"
)
_NUMERO: Final = re.compile(r"\d+(?:gb|g|tb|t|e)?")
_NOME_DO_ATRIBUTO: Final = {
    "capacidade": "capacidade",
    "memoria": "capacidade",
    "condicao": "condicao",
    "cor": "cor",
}
_VOCATIVO_MAX: Final = 2
"""Palavras de um vocativo ("Ana, serve?"): oracao tao curta e sem valor nao e a oferta."""


def _assuntos(texto: str) -> set[AssuntoPergunta]:
    return set(assuntos_da_resposta(_ESSA_CONDICAO.sub("essa opcao", texto)))


def _so_conhecidas(texto: str) -> bool:
    palavras = re.findall(r"[a-z0-9]+", texto)
    return all(_CONHECIDA.fullmatch(p) or _NUMERO.fullmatch(p) for p in _sem_cores(palavras))


def _oferece(oracao: str) -> bool:
    for padrao in (_SERVE, _QUER, _TUDO_BEM):
        achado = padrao.fullmatch(oracao)
        if achado is None or not _so_conhecidas(achado["antes"]):
            continue
        depois = achado["depois"]
        if _so_conhecidas(depois) or (padrao is not _QUER and _PARA_ALGUEM.fullmatch(depois)):
            return True
    return False


def _oracao_da_oferta(pergunta: str) -> tuple[str, str] | None:
    """(o que vem antes, a oracao que oferece) da pergunta; `None` quando ela nao oferece."""
    partes = [p.strip() for p in re.split(r"[,;:]", pergunta.rstrip(" ?"))]
    partes = [p for p in partes if p]
    if len(partes) > 1 and " " not in partes[-1] and not _oferece(partes[-1]):
        partes.pop()  # "serve pra voce, Ana?"
    if not partes or not _oferece(partes[-1]):
        return None
    return ", ".join(partes[:-1]), partes[-1]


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
_CORTE: Final = re.compile(r"\b(?:mas|porem|so|apenas|somente|e sim)\b")
_PROPOSTA: Final = re.compile(
    r"\b(?:(?:posso|consigo|podemos)(?! (?:te )?oferecer)|vou|vamos|deixa|quer que|se|"
    r"cheg\w+|receb\w+|previs\w+|encomend\w+)\b"
)
"""O que a IA se propoe a fazer ou espera chegar ("vou ver se chega o de 512GB") nao e oferta."""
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
    """Os trechos do texto que nao negam ("nao temos de 512GB"), nao falam do aparelho do cliente
    ("seu iPhone 13 de 256GB") nem sao proposta da IA ("vou ver se chega o de 512GB")."""
    return [
        trecho
        for frase in _FRASES.split(texto)
        if not _NEGADO_NO_FIM.search(frase)
        for parte in frase.split(",")
        if not _PROPOSTA.search(parte)
        for trecho in _CORTE.split(parte)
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


def _separar_cores(palavras: Sequence[str]) -> tuple[list[str], list[str]]:
    """(cores, resto), pelo nome mais longo ("titanio preto" antes de "preto")."""
    cores: list[str] = []
    resto: list[str] = []
    i = 0
    while i < len(palavras):
        for tamanho in (3, 2, 1):
            canonico = canonico_exato(" ".join(palavras[i : i + tamanho]))
            if canonico is not None:
                cores.append(cor_ao_cliente(canonico))
                i += tamanho
                break
        else:
            resto.append(palavras[i])
            i += 1
    return cores, resto


def _sem_cores(palavras: Sequence[str]) -> list[str]:
    return _separar_cores(palavras)[1]


def _nomes_de_cor(trecho: str) -> list[str]:
    return _separar_cores(re.findall(r"[a-z0-9]+", trecho))[0]


def _cores(trechos: Sequence[str], aparelho: ModeloAparelho | None) -> set[str]:
    """Um nome por cor ("preto" e "black" sao a mesma)."""
    nomes = {chave_cor(n, aparelho): n for t in trechos for n in _nomes_de_cor(t)}
    return set(nomes.values())


def _unico[T](valores: set[T]) -> T | None:
    return next(iter(valores)) if len(valores) == 1 else None


def _ler(trechos: Sequence[str], modelo: str | None) -> ValoresAceitos:
    """O valor unico de cada atributo nos trechos; dois do mesmo atributo: nenhum."""
    aparelho = ModeloAparelho.de(modelo) if modelo else None
    return ValoresAceitos(
        capacidade_gb=_unico(_capacidades(trechos)),
        condicao=_unico(_condicoes(trechos)),
        cor=_unico(_cores(trechos, aparelho)),
    )


def _cita_valor(trechos: Sequence[str]) -> bool:
    return bool(
        _capacidades(trechos) or _condicoes(trechos) or any(_nomes_de_cor(t) for t in trechos)
    )


def _so_o_atributo(valores: ValoresAceitos, oracao: str) -> ValoresAceitos:
    """A pergunta que nomeia o atributo ("essa cor serve?") prova so ele."""
    nomeados = {_NOME_DO_ATRIBUTO[p] for p in oracao.split() if p in _NOME_DO_ATRIBUTO}
    if not nomeados:
        return valores
    return ValoresAceitos(
        capacidade_gb=valores.capacidade_gb if "capacidade" in nomeados else None,
        condicao=valores.condicao if "condicao" in nomeados else None,
        cor=valores.cor if "cor" in nomeados else None,
    )


def _oferta_logo_antes(resposta: str, pergunta: str, antes: str) -> bool:
    """O que vem logo antes de "serve?" ou "pode ser?" oferece um valor: a oracao anterior da
    mesma frase ou, sem ela (ou so com um vocativo), a frase anterior."""
    if _cita_valor(_afirmados(antes)):
        return True
    if len(antes.split()) > _VOCATIVO_MAX:
        return False
    anteriores = [f for f in _FRASES.split(resposta.split(pergunta)[0]) if f.strip()]
    return bool(anteriores) and _cita_valor(_afirmados(anteriores[-1]))


def valores_aceitos(fala: str, ultima_resposta: str | None, modelo: str | None) -> ValoresAceitos:
    """O que o "sim" da `fala` aceita da `ultima_resposta` da IA. `modelo` e o da ficha: resposta
    que cita outro modelo nao prova nada."""
    vazio = ValoresAceitos()
    if not ultima_resposta or not afirmacao_curta(fala):
        return vazio
    resposta = _normalizar(ultima_resposta)
    perguntas = perguntas_da_resposta(resposta)
    if len(perguntas) != 1 or _cita_outro_modelo(resposta, modelo):
        return vazio
    pergunta = perguntas[0]
    if any(p.search(pergunta) for p in (_NAO_E_DE_SIM_OU_NAO, _OUTRO_ASSUNTO, _DO_CLIENTE)):
        return vazio
    oferta = _oracao_da_oferta(pergunta)
    if oferta is None or _assuntos(pergunta) - _DA_OFERTA:
        return vazio
    antes, oracao = oferta
    if _cita_valor([oracao]):
        return _ler(_afirmados_da_pergunta(oracao), modelo)
    nomeia_atributo = any(p in _NOME_DO_ATRIBUTO for p in oracao.split())
    if not nomeia_atributo and not _oferta_logo_antes(resposta, pergunta, antes):
        return vazio
    return _so_o_atributo(_ler(_afirmados(resposta), modelo), oracao)


def _afirmados_da_pergunta(oracao: str) -> list[str]:
    return [t for t in _CORTE.split(oracao) if not _NEGADO.search(t)]


_APONTA_O_APARELHO: Final = re.compile(r"\b(?:esse|essa|ele|ela) mesm[oa]\b|\bess[ea]\b")
_OFERECE_ESSE: Final = re.compile(
    r"\b(?:quer|vai|levar|separ\w+|reserv\w+|ficar? com)\b[^?]*\b(?:esse|essa|ele|ela)\b[^?]*\?"
)


def sim_a_outro_assunto(fala: str, ultima_resposta: str | None) -> bool:
    """A fala e so um "sim" e a IA tinha perguntado de outro assunto (troca, data, pagamento...):
    ela responde aquela pergunta, nao escolhe o aparelho oferecido. "Esse mesmo" aponta o aparelho,
    e a pergunta que o oferece ("quer levar esse em 12 vezes?") tambem conta como escolha."""
    if not ultima_resposta or not afirmacao_curta(fala):
        return False
    resposta = _normalizar(ultima_resposta)
    if _APONTA_O_APARELHO.search(_normalizar(fala)) or _OFERECE_ESSE.search(resposta):
        return False
    assuntos = _assuntos(resposta)
    return bool(assuntos) and not assuntos & _DA_OFERTA
