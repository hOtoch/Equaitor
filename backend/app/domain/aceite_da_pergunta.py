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
    rf"{_INICIO}(?P<antes>.*?)\s*\b(?:te )?"
    r"(?:serve|atende|agrada|funciona|fica bom|(?:esta|ta) bo[am])\b(?P<depois>.*)"
)
_QUER: Final = re.compile(
    rf"{_INICIO}(?:voce )?(?:pode ser|quer levar|quer ficar com|quer|prefere|seria|sera|vai ser|"
    r"vai querer|vai levar|fica com|vamos)\b(?P<antes>)(?P<depois>.*)"
)
_TUDO_BEM: Final = re.compile(
    rf"{_INICIO}(?P<antes>)(?:ta |esta )?(?:tudo bem|fechado|combinado|beleza|ok)(?P<depois>.*)"
)
_APONTA: Final = re.compile(r"\b(?:ess[ea]|est[ea]|ele|ela|isso|assim)\b")
_PARA: Final = re.compile(r"\s*\b(?:pra|para|pro)\b(?P<quem>.*)")
_NAO_E_ALGUEM: Final = re.compile(
    r"\d|\b(?:se|que|eu|gente|nos|equipe|loja)\b|"
    r"\b(?!(?:trabalhar|estudar|jogar|usar|presentear|celular)\b)\w{2,}[aei]r\b"
)
"""Em "serve para ...", o que nao e pessoa nem uso: "pra gente continuar", "se eu confirmar"."""
_CONHECIDA: Final = re.compile(
    r"[oa]s?|uma?|de|d[oa]|em|n[oa]|ness[ea]|pra|para|voce|ele|ela|ess[ea]|est[ea]|isso|"
    r"mesm[oa]|assim|opcao|modelo|aparelho|iphone|pro|max|plus|mini|air|g|gb|gigas?|tb|teras?|"
    r"capacidade|memoria|cor|condicao|nov[oa]|lacrad[oa]|seminov[oa]|usado"
)
_NUMERO: Final = re.compile(r"\d+(?:gb|g|tb|t|e)?")
_NOME_DO_ATRIBUTO: Final = {
    "capacidade": "capacidade",
    "memoria": "capacidade",
    "condicao": "condicao",
    "cor": "cor",
}
_MAX_DESTINATARIO: Final = 5


def _assuntos(texto: str) -> set[AssuntoPergunta]:
    return set(assuntos_da_resposta(_ESSA_CONDICAO.sub("essa opcao", texto)))


def _so_conhecidas(texto: str) -> bool:
    palavras = re.findall(r"[a-z0-9]+", texto)
    return all(_CONHECIDA.fullmatch(p) or _NUMERO.fullmatch(p) for p in _sem_cores(palavras))


def _nucleo(oracao: str) -> str:
    """A oracao sem o destinatario: em "serve para a Rosa?", Rosa nao e a cor."""
    return _PARA.sub("", oracao)


def _oferece(oracao: str) -> bool:
    para = _PARA.search(oracao)
    if para is not None and (
        _NAO_E_ALGUEM.search(para["quem"]) or len(para["quem"].split()) > _MAX_DESTINATARIO
    ):
        return False
    nucleo = _nucleo(oracao)
    for padrao in (_SERVE, _QUER, _TUDO_BEM):
        achado = padrao.fullmatch(nucleo)
        if achado is None or not _so_conhecidas(f"{achado['antes']} {achado['depois']}"):
            continue
        depois = achado["depois"].strip()
        if padrao is not _QUER or _APONTA.search(depois) or _cita_valor([depois]):
            return True
        if not depois and not nucleo.endswith("vamos"):
            return True
    return False


def _oracoes(pergunta: str) -> list[str]:
    partes = (p.strip() for p in re.split(r"[,;:]", pergunta.rstrip(" ?")))
    return [p for p in partes if p]


def _oracao_da_oferta(pergunta: str) -> tuple[str, str] | None:
    """(o que vem antes, o nucleo da oracao que oferece); `None` quando a pergunta nao oferece."""
    partes = _oracoes(pergunta)
    if len(partes) > 1 and " " not in partes[-1] and not _oferece(partes[-1]):
        partes.pop()  # "serve pra voce, Ana?"
    if not partes or not _oferece(partes[-1]):
        return None
    return ", ".join(partes[:-1]), _nucleo(partes[-1])


# --- o texto da resposta -----------------------------------------------------------------------

_SEM_VALOR: Final = re.compile(
    r"r\$\s*\d+(?:[.,]\d+)*|"  # o preco nao e capacidade nem modelo
    r"\b\d+\s*(?:parcelas|meses|mes|anos?)\b|"  # "12 meses" nao e o iPhone 12
    r"\b[45]g\b|\b\d+\s*gb (?:de )?ram\b|\bblack friday\b|\bde novo\b"
)
_BRINDE: Final = re.compile(  # a cor do brinde nao e a do aparelho
    r"\b(?:capa|capinha|case|pelicula|cabo|carregador|fone|pulseira)s?"
    r"(?: (?:de|da|na|cor))* [a-z]+"
)
_FRASES: Final = re.compile(r"(?<=[.!?;])\s+|\n+")
_CORTE: Final = re.compile(r"\b(?:mas|porem|so|apenas|somente|e sim)\b")
# A oferta da IA, so com palavras conhecidas: "[nao,] desse modelo so temos 256gb no momento", "o de
# 256gb preto sai por ...". Palavra de fora ("ja verifico o de 512gb") e nada e oferta.
_DA_IA: Final = re.compile(r"\b(?:posso )?te (?:ofereco|oferecer|indico|recomendo)\b")
_PARA_VOCE: Final = re.compile(
    r"\b(?:pra|para) voce\b|\bate (?:em )?\d+x\b|\bate em\b|\bque (?:temos|tenho|e)\b"
)
_DE_OFERTA: Final = re.compile(
    r"temos|tenho|tem|sai|saindo|fica|custa|esta|estao|vem|por|com|e|so|apenas|somente|sim|"
    r"disponive(?:l|is)|momento|hoje|agora|atualmente|ainda|estoque|aqui|a|gente|dess[ea]|dest[ea]|"
    r"unic[oa]|versao|cores|capacidades|armazenamento|garantia|fabricante|nota|fiscal|original|"
    r"bateria|saude|pix|vista|cartao|credito|debito|juros|entrada|sem|ou|valor|preco|brinde|"
    r"pronta|entrega|unidades?|\d+x"
)
_RESSALVA: Final = re.compile(r"\b(?:mas|porem)\b")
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
    sem_acento = sem_acento.replace("semi novo", "seminovo").replace("iphone se", "iphone")
    return _BRINDE.sub(" brinde ", _SEM_VALOR.sub(" ", sem_acento))


def _trechos(parte: str) -> list[str]:
    """Corta em "mas"; em "so" e "apenas", quando ha negacao ("nao temos de 512GB so de 256GB").
    Sem ela o "so" fica junto: "ja verifico so o de 512GB" nao vira a oferta "o de 512GB"."""
    corte = _CORTE if _NEGADO.search(parte) else _RESSALVA
    return corte.split(parte)


def _afirmados(texto: str) -> list[str]:
    """Os trechos do texto que nao negam ("nao temos de 512GB") nem falam do aparelho do cliente
    ("seu iPhone 13 de 256GB")."""
    return [
        trecho
        for frase in _FRASES.split(texto)
        if not _NEGADO_NO_FIM.search(frase)
        for parte in frase.split(",")
        for trecho in _trechos(parte)
        if not (_NEGADO.search(trecho) or _DO_CLIENTE.search(trecho))
    ]


def _e_oferta(trecho: str) -> bool:
    texto = _PARA_VOCE.sub(" ", _DA_IA.sub(" ", trecho))
    if re.search(r"\bvoce\b", texto):
        return False
    palavras = _sem_cores(re.findall(r"[a-z0-9]+", texto))
    return all(
        _DE_OFERTA.fullmatch(p) or _CONHECIDA.fullmatch(p) or _NUMERO.fullmatch(p) for p in palavras
    )


def _ofertas(texto: str) -> list[str]:
    return [t for t in _afirmados(texto) if _e_oferta(t)]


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


def _oferecidos(texto: str, modelo: str | None) -> ValoresAceitos:
    """Os valores das ofertas; o que outro trecho contradiz ("ja verifico o de 512GB") sai."""
    ofertas, tudo = _ler(_ofertas(texto), modelo), _ler(_afirmados(texto), modelo)
    return ValoresAceitos(
        capacidade_gb=ofertas.capacidade_gb if tudo.capacidade_gb is not None else None,
        condicao=ofertas.condicao if tudo.condicao is not None else None,
        cor=ofertas.cor if tudo.cor is not None else None,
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


def _frase_oferece(frase: str) -> bool:
    """A frase oferece um valor e termina na oferta, nao noutra coisa."""
    afirmados = _afirmados(frase)
    return bool(afirmados) and _e_oferta(afirmados[-1]) and _cita_valor(_ofertas(frase))


def _oferta_logo_antes(anterior: str, antes: str) -> bool:
    """O que vem logo antes de "serve?" ou "pode ser?" e a oferta: a oracao anterior da mesma frase
    ou, sem ela (ou so com um vocativo: "Ana, serve?"), a frase anterior."""
    if len(antes.split()) > 1:
        return _frase_oferece(antes)
    frases = [f for f in _FRASES.split(anterior) if f.strip()]
    return bool(frases) and _frase_oferece(frases[-1])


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
    anterior = resposta.split(pergunta)[0]
    if not nomeia_atributo and not _oferta_logo_antes(anterior, antes):
        return vazio
    return _so_o_atributo(_oferecidos(f"{anterior}\n{antes}", modelo), oracao)


def _afirmados_da_pergunta(oracao: str) -> list[str]:
    return [t for t in _CORTE.split(oracao) if not _NEGADO.search(t)]


_APONTA_O_APARELHO: Final = re.compile(r"\b(?:esse|essa|ele|ela) mesm[oa]\b|\bess[ea]\b")
_OFERECE_ESSE: Final = re.compile(
    r"\b(?:quer|querer|levar|separ\w+|reserv\w+|ficar? com|vai ser) (?:esse|essa|ele|ela)\b"
)


def _assunto_final(pergunta: str) -> set[AssuntoPergunta]:
    """O assunto da ultima oracao que tem um: em "o 16e seminovo sai por X, tem aparelho para dar
    na troca?" e a troca."""
    for oracao in reversed(_oracoes(pergunta)):
        if assuntos := _assuntos(f"{oracao}?"):
            return assuntos
    return set()


def sim_a_outro_assunto(fala: str, ultima_resposta: str | None) -> bool:
    """A fala e so um "sim" e a IA tinha perguntado de outro assunto (troca, data, pagamento...):
    ela responde aquela pergunta, nao escolhe o aparelho oferecido. "Esse mesmo" aponta o aparelho,
    e a pergunta que o oferece ("quer levar esse em 12 vezes?") tambem conta como escolha."""
    if not ultima_resposta or not afirmacao_curta(fala):
        return False
    perguntas = perguntas_da_resposta(_normalizar(ultima_resposta))
    assuntos = [_assunto_final(p) for p in perguntas]
    if any(AssuntoPergunta.TROCA in a for a in assuntos):
        return True  # "esse" pode ser o aparelho dele
    if _APONTA_O_APARELHO.search(_normalizar(fala)):
        return False
    if any(_OFERECE_ESSE.search(p) or _oracao_da_oferta(p) for p in perguntas):
        return False
    return any(assuntos) and not any(a & _DA_OFERTA for a in assuntos)
