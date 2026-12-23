"""O valor unico que a IA perguntou e o cliente aceitou (regras puras sobre texto; spec 076).

Caso real de 2026-12-22 (simulador): "desse modelo so temos 256GB... essa capacidade serve?" ->
"serve", e a capacidade nao entrava na ficha, porque o codigo so gravava o que o cliente escreve.
O "sim" so vale como prova quando a ultima resposta da IA faz UMA pergunta, de sim ou nao, que
oferece o aparelho, e ha um valor unico. Na duvida, vazio: uma pergunta a mais custa menos que
gravar o que o cliente nao escolheu (spec 069).

Spec 078: quando so uma capacidade pode ser oferecida, o codigo guarda o que mandou perguntar
(`CapacidadePerguntada`) e confere o "sim" e a recusa contra esse dado, nao contra as palavras da
frase da IA.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final, Literal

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


@dataclass(frozen=True, slots=True)
class CapacidadePerguntada:
    """A unica capacidade que o codigo mandou a IA oferecer (spec 078)."""

    modelo: str
    capacidade_gb: int
    pedida_gb: int | None = None
    """A que o cliente queria e nao ha."""
    fora: tuple[tuple[int, str], ...] = ()
    """(capacidade, motivo) do que a loja tem e ficou de fora: "orcamento" ou
    "cor_recusada:rosa"."""
    recusada: bool = False
    """O cliente nao quer esta: a pergunta passa a ser se aceita outra capacidade."""
    oferecido: str | None = None
    """O aparelho parecido, com a `pedida_gb`, ja oferecido na recusa."""
    ja_oferecidos: tuple[str, ...] = ()
    """Os parecidos de antes do `oferecido`: nenhum se repete."""
    refazer: bool = False
    """A resposta do turno da recusa foi descartada: o cliente ainda nao a viu."""
    outra_perguntada: bool = False
    """A ultima resposta que o cliente viu tinha "voce aceita outra capacidade?" como objetivo."""
    encerrada: bool = False
    """Ele tambem nao quis outra capacidade: a pergunta nao volta, e o passo e ver outro modelo."""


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


# --- a capacidade que o codigo mandou perguntar (spec 078) -------------------------------------

_PARA_O_QUE_PRECISA: Final = re.compile(
    r"\s*\b(?:(?:(?:pra|para) )?o que|(?:pro|pra|para) que) (?:voce )?"
    r"(?:precisa|procura|quer|busca|usa)\b"
)
_ENFEITE_DA_PERGUNTA: Final = re.compile(
    r"\b(?:bem|tambem|ja|ai|aqui|ne|neh|hein|tamanho|espaco|versao)\b"
)
"""Palavras que nao mudam o sentido de "essa capacidade serve?"."""
_NOME_DA_CAPACIDADE: Final = re.compile(r"\b(?:capacidade|memoria|armazenamento)\b")
_OUTRA: Final = r"outr[oa] (?:capacidade|memoria|armazenamento|tamanho)"
_PRA_ALGUEM: Final = re.compile(r"\s*\b(?:pra|para)\b(?!.*(?:\d|iphone)).*")
"""O destinatario, nunca o aparelho: "para o iPhone 17 Pro" fica."""
_ACEITA_OUTRA: Final = re.compile(
    rf"{_INICIO}(?:voce |vc )?(?:(?:aceita(?:ria)?|topa(?:ria)?) (?:(?:ver|ficar|levar) )?"
    rf"(?:com )?(?:(?:uma?|[oa]) )?(?:{_OUTRA}|(?P<modelo>.+?) (?:de|com) \d+ ?(?:gb|tb)|"
    r"(?:de )?\d+ ?(?:gb|tb)|menos(?: memoria| armazenamento| capacidade)?|"
    r"(?P<essa>ess[ea]) (?:capacidade|memoria|armazenamento)|"
    r"(?:capacidade|memoria|armazenamento) (?:menor|diferente))|"
    rf"{_OUTRA} (?:te )?(?:serve|atende))(?: (?:d[oe]|no|pro|(?:pra|para) o) (?P<do_modelo>.+))?"
)


_EMOJI_NO_FIM_DA_FRASE: Final = re.compile(r"[\U0001f300-\U0001faff\u2600-\u27bf]\ufe0f?(?!\s*\?)")


def _com_frases(resposta: str) -> str:
    """A resposta normalizada, com o emoji valendo como ponto ("so temos o de 256gb 😊 serve?")."""
    return _EMOJI_NO_FIM_DA_FRASE.sub(".", _normalizar(resposta))


def _limpar_pergunta(pergunta: str) -> str:
    sem_enfeite = _ENFEITE_DA_PERGUNTA.sub(" ", _PARA_O_QUE_PRECISA.sub("", pergunta))
    return " ".join(sem_enfeite.split()).replace(" ?", "?").replace(" ,", ",")


def _pergunta_de_outro_assunto(pergunta: str) -> bool:
    """A pergunta trata de outra coisa que nao o aparelho oferecido (troca, data, o usado...)."""
    return bool(
        _OUTRO_ASSUNTO.search(pergunta)
        or _DO_CLIENTE.search(pergunta)
        or _assuntos(pergunta) - _DA_OFERTA
    )


def _unica_pergunta(resposta: str, modelo: str) -> str | None:
    """A pergunta de sim ou nao, do aparelho, de uma resposta que so tem ela e so cita o modelo."""
    perguntas = perguntas_da_resposta(resposta)
    if len(perguntas) != 1 or _cita_outro_modelo(resposta, modelo):
        return None
    limpa = _limpar_pergunta(perguntas[0])
    if _NAO_E_DE_SIM_OU_NAO.search(limpa) or _pergunta_de_outro_assunto(limpa):
        return None
    return perguntas[0]


def _e_serve(pergunta: str) -> tuple[str, str] | None:
    """(o que vem antes, o nucleo) da pergunta "serve / atende / te agrada / funciona?"."""
    oferta = _oracao_da_oferta(_limpar_pergunta(pergunta))
    return oferta if oferta is not None and _SERVE.fullmatch(oferta[1]) else None


def _frase_logo_antes(resposta: str, pergunta: str) -> str:
    frases = [f for f in _FRASES.split(resposta.split(pergunta)[0]) if f.strip()]
    return frases[-1] if frases else ""


def _oferece_a_capacidade(resposta: str, pergunta: str, gb: int) -> bool:
    """A pergunta e "essa serve?" sobre a capacidade `gb`: ela, ou a frase logo antes, a cita. "Essa
    capacidade serve?" dispensa o numero, se a resposta nao fala de outra."""
    serve = _e_serve(pergunta)
    citadas = capacidades_citadas(pergunta)
    if serve is None or citadas - {gb}:
        return False
    if citadas:
        return gb in _capacidades(_afirmados(pergunta))
    do_que_fala = " ".join(serve)
    if (
        _nomes_de_cor(do_que_fala)
        or _condicoes([do_que_fala])
        or {"cor", "condicao"} & set(do_que_fala.split())
    ):
        return False  # "essa cor serve?" nao e sobre a capacidade
    antes = _frase_logo_antes(resposta, pergunta)
    if not capacidades_citadas(antes) and _NOME_DA_CAPACIDADE.search(do_que_fala):
        return _capacidades(_afirmados(resposta)) <= {gb}
    return gb in _capacidades(_afirmados(antes))


def _aceita_outra(resposta: str, pergunta: str, p: CapacidadePerguntada) -> bool:
    """ "Voce aceita outra capacidade?" (ou "aceita o de 256GB?", "topa ver com menos espaco?"),
    depois da recusa."""
    # sem `_nucleo`, que le "pro" como "para o": o "iPhone 17 Pro" viraria o "iPhone 17"
    partes = [_PRA_ALGUEM.sub("", o) for o in _oracoes(_limpar_pergunta(pergunta))]
    if len(partes) > 1 and " " not in partes[-1]:
        partes.pop()  # "voce aceita outra capacidade, ana?"
    achado = _ACEITA_OUTRA.fullmatch(partes[-1]) if partes else None
    if achado is None or capacidades_citadas(partes[-1]) - {p.capacidade_gb}:
        return False
    if _cita_outro_modelo(resposta, p.modelo):
        return False
    if achado["essa"] is not None:
        # "essa" e a unica quando a frase logo antes a cita, ou quando a resposta nao fala de outra
        antes = _capacidades(_afirmados(_frase_logo_antes(resposta, pergunta)))
        if antes != {p.capacidade_gb} and capacidades_citadas(resposta) - {p.capacidade_gb}:
            return False
    nome = _normalizar(p.modelo)
    return all(
        m is None or m.strip() in {nome, nome.removeprefix("iphone ")}
        for m in achado.group("modelo", "do_modelo")
    )


def aceitou_a_capacidade(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool:
    """O "sim" da `fala` aceita a capacidade guardada: a ultima resposta da IA faz uma pergunta so,
    "serve / atende / te agrada / funciona?", sobre ela (ou, depois da recusa, "aceita outra
    capacidade?"). As formas vagas ("pode ser?") continuam em `valores_aceitos`."""
    if aceitou_outra_capacidade(fala, ultima_resposta, p):
        return True
    if not ultima_resposta or not afirmacao_curta(fala):
        return False
    resposta = _com_frases(ultima_resposta)
    pergunta = _unica_pergunta(resposta, p.modelo)
    if pergunta is None:
        return False
    if p.recusada and _aceita_outra(resposta, pergunta, p):
        return not p.outra_perguntada  # com a marca, quem decide e a leitura acima
    return _oferece_a_capacidade(resposta, pergunta, p.capacidade_gb)


# --- a recusa ----------------------------------------------------------------------------------

_VALOR_EM_DINHEIRO: Final = re.compile(
    r"\b\d+\s*(?:vezes|x) de \d+\b|\b\d+\s*(?:reais|real|conto\w*|pila|vezes|x|de entrada)\b|"
    r"\b(?:entrada de|pagar|pago|gastar|dou) (?:(?:ate|de|uns) )*\d+\b"
)
_APARELHO_DELE: Final = re.compile(
    r"\b(?:meu|minha) (?:iphone|aparelho|celular|usado|galaxy|redmi|moto|poco|samsung|xiaomi|"
    r"atual|antigo)\b|\b(?:o|a) (?:meu|minha) (?:e|tem)\b|\btroca\w*\b|\btenho (?:um|uma|o|a)\b"
)
_ORACAO_DA_FALA: Final = re.compile(r"[^,.;!?]+\??")
_ENTRE_ORACOES_DA_FALA: Final = re.compile(
    # sem o acento, "e" tambem e "é": "256 é pouco" e "o meu é de 128" sao uma oracao so
    r"\s+(?:(?<!\bmeu )(?<!\bminha )e(?! (?:muito |meio |bem |um )?(?:pouc|pequen|car|de ?mais))|"
    r"mas|porque|pq)\s+"
)
_REJEITA: Final = re.compile(
    r"\bnao (?:quero|aceito|topo|preciso|precisa|queria|vou querer|serve|gostei|da|atende|"
    r"compensa)\b|"
    r"\b(?:nem|dispenso|pouc[oa]|pequen[oa]|car[oa])\b"
)
_MENOS_NAO: Final = re.compile(
    r"\b(?:nao|nada|nem)\b.*\b(?:menos|menor|abaixo) (?:do )?(?:que|de)\b"
)
""""Nao aceito menos de 512": ele quer a de 512."""
_NAO_NO_FIM: Final = re.compile(r"\bnao\W*$")
"""So rejeita a capacidade oferecida ("256 nao"): em "tem de 512 nao" ele pede a de 512."""
_PISO: Final = r"(?:nao|sem|em vez d[eo]|ao inves d[eo]|(?:mais|maior) (?:do )?que)"
"""Antes do numero, diz que nao e esse: "em vez de 256", "mais que 256"."""

_QUER_MAIOR: Final = (
    r"(?:queria|quero|preciso|precisava|procuro)(?: de)?(?: um| uma| algo)?(?: com)? "
    r"(?:maior|mais)(?: memoria| espaco| armazenamento| capacidade)?(?: (?:do )?que)?"
)
_NEGACAO_CURTA: Final = (
    # o "nao" junto e antes de "nao quero": a leitura atomica nao volta atras
    rf"(?:(?:(?:nao|n|naum) )?{_QUER_MAIOR}|"
    r"(?:nao|n|naum) (?:me |vai me |vai |da pra )?"
    r"(?:serve|atende|agrada|funciona|rola|da|quero|queria|vou querer|gostei|compensa|resolve|"
    r"e suficiente|e o bastante)|"
    r"(?:serve|atende|rola|quero) nao|"
    r"(?:e )?(?:muito |meio )?(?:pouco|pouca|pequeno|pequena)(?: demais)?|"
    r"na+o+|naum|n+|nops?|nope|negativo|👎)"
)
_EM_VOLTA_DA_NEGACAO: Final = (
    r"(?:(?:ess[ea] )?(?:capacidade|memoria|tamanho)|de ess[ea] jeito|esse|essa|isso|assim|ela|ele|"
    r"pra mim|para mim|entao|obrigad[oa]|obg|valeu|vlw|infelizmente|poxa|ah|ai|mas|acho que|acho|"
    r"mesmo|msm|e)"
)
_SO_NEGACAO: Final = re.compile(
    rf"(?:\s*+(?>(?:{_NEGACAO_CURTA}|{_EM_VOLTA_DA_NEGACAO})(?!\w)))++\s*+"
)
"""Atomico: sem isso, "nao quero nao" repetido testa todas as combinacoes e trava o worker."""
_TEM_NEGACAO: Final = re.compile(rf"(?<!\w){_NEGACAO_CURTA}(?!\w)")
_PONTUACAO_E_EMOJI: Final = re.compile(r"[^\w\s👎]")


def _sem_a_capacidade(texto: str, gb: int) -> str:
    """ "256 nao serve" -> "nao serve"."""
    numero = f"{gb // 1024} ?(?:tb|teras?|t)" if gb >= 1024 else f"{gb} ?(?:gb|gigas?|g)?"
    return re.sub(rf"(?:\b(?:[oa]|de|ess[ea]) )*\b{numero}\b", " ", texto)


_REJEICAO_OU_OUTRA_ESCOLHA: Final = re.compile(
    r"\b(?:pq|porque|pois|car[oa]|grande|demais|muito|exager\w*|mas|prefiro|nao|nem|outr[oa]|"
    r"menor|menos|sim)\b"
)


def _nao_e_quer(texto: str, pedida_gb: int | None) -> bool:
    """ "Nao queria o de 512" e "nao o de 512", de quem pediu 512: o "nao" responde a pergunta, sem
    a virgula. "Nao quero o de 512", "eu nao queria" e o que vem com motivo ("pq e caro") ou outra
    capacidade sao rejeicao mesmo."""
    if pedida_gb is None or capacidades_citadas(texto) != {pedida_gb}:
        return False
    numero = f"{pedida_gb // 1024} ?(?:tb|teras?|t)" if pedida_gb >= 1024 else str(pedida_gb)
    achado = re.search(
        rf"(?:^|, )nao (?:eu )?(?:queria )?(?:um |[oa] )?(?:de )?{numero} ?(?:gb|gigas?|g)?\b",
        texto,
    )
    if achado is None:
        return False
    resto = texto[: achado.start()] + " " + texto[achado.end() :]
    return _REJEICAO_OU_OUTRA_ESCOLHA.search(resto) is None


def _capacidades_na_recusa(texto: str, gb: int) -> tuple[set[int], bool]:
    """(as outras capacidades que ele quer, se ele aceita a `gb`), oracao por oracao, sem as que
    falam do aparelho dele. Pergunta ("o de 512 nao tem?") nunca e rejeicao."""
    queridas: set[int] = set()
    aceita = False
    for frase in _ORACAO_DA_FALA.findall(texto):
        for oracao in _ENTRE_ORACOES_DA_FALA.split(frase.strip()):
            if _APARELHO_DELE.search(oracao):
                continue
            for citada in capacidades_citadas(oracao):
                numero = citada // 1024 if citada >= 1024 else citada
                rejeitada = not (oracao.endswith("?") or _MENOS_NAO.search(oracao)) and bool(
                    _REJEITA.search(oracao)
                    or (citada == gb and _NAO_NO_FIM.search(oracao))
                    or re.search(rf"\b{_PISO} (?:[oa] |ess[ea] )?(?:de )?{numero}\b", oracao)
                )
                if rejeitada:
                    continue
                if citada == gb:
                    aceita = True
                else:
                    queridas.add(citada)
    return queridas, aceita


def _a_pergunta_segue_no_ar(resposta: str) -> bool:
    """A resposta da IA nao passou a perguntar de outra coisa (nem do aparelho do cliente)."""
    return not any(
        _pergunta_de_outro_assunto(_limpar_pergunta(q)) or re.search(r"\b(?:dele|dela)\b", q)
        for q in perguntas_da_resposta(resposta)
    )


def _perguntou_a_capacidade(ultima_resposta: str, p: CapacidadePerguntada) -> bool:
    """A ultima resposta pergunta, sem outra opcao, se a capacidade serve."""
    if aceitou_a_capacidade("sim", ultima_resposta, p):
        return True
    if valores_aceitos("sim", ultima_resposta, p.modelo).capacidade_gb == p.capacidade_gb:
        return True  # "pode ser?"
    pergunta = _unica_pergunta(_com_frases(ultima_resposta), p.modelo)
    return (
        pergunta is not None
        and _e_serve(pergunta) is not None
        and _NOME_DA_CAPACIDADE.search(pergunta) is not None
        and not capacidades_citadas(pergunta) - {p.capacidade_gb}
    )


def _texto_da_fala(fala: str) -> str:
    """A fala normalizada, sem valores em dinheiro. Cada mensagem do cliente e uma linha: a quebra
    separa as oracoes, como a virgula."""
    linhas = (_VALOR_EM_DINHEIRO.sub(" ", _normalizar(linha)) for linha in fala.splitlines())
    return ", ".join(" ".join(linha.split()) for linha in linhas if linha.strip())


# As respostas a "voce aceita outra capacidade?" sao duas listas fechadas (decisao do dono,
# 2026-12-23): fora delas o codigo nao decide, e a pergunta volta. Nao combine pecas por regex aqui:
# foi o que leu recusa como aceite, e o contrario, nas revisoes do PR #516. Forma nova = linha nova.
# A chave (`_chave`) nao tem acento nem pontuacao final; a virgula fica ("nao, pode ser" nao e "nao
# pode ser"), e quase toda linha com virgula vale tambem sem ela.
_SEM_A_PEDIDA: Final = tuple(
    f"{inicio}{fim}"
    for inicio in ("se nao tem", "se nao tiver", "ja que nao tem", "como nao tem")
    for fim in ("", " PEDIDA")
)
_ACEITES_DE_OUTRA: Final = (
    "aceito", "topo", "tudo bem", "aceito a outra", "aceito essa", "aceito esse", "aceito outra",
    "aceito outra capacidade", "aceito outra sim", "aceito sim", "beleza, pode ser",
    "beleza, vai essa", "beleza, vai essa mesmo", "claro que sim", "claro, por que nao",
    "claro, pq nao", "claro, sem problema", "essa serve", "essa serve sim", "fico com essa",
    "fico com esse", "nao faz diferenca", "nao me importo", "nao me importo, pode ser",
    "nao tem problema", "nao tem problema nenhum", "nao tem problema, pode ser",
    "nao tem problema, pode ser outra", "nao vejo problema", "nenhum problema", "ok, pode ser",
    "pode ser a outra", "pode ser essa", "pode ser essa mesmo", "pode ser esse", "pode ser outra",
    "pode ser outra capacidade", "pode ser outra sim", "por que nao", "porque nao", "pq nao",
    "qualquer uma", "sem problema", "sem problema nenhum", "sem problemas",
    "sem problemas, pode ser", "serve sim", "sim, aceito", "sim, aceito outra",
    "sim, nao me importo", "sim, nao preciso PEDIDA", "sim, nao preciso de tanto",
    "sim, nao preciso de tudo isso", "sim, nao tem problema", "sim, pode ser",
    "sim, pode ser outra", "sim, sem problema", "sim, sem problemas", "ta bom, pode ser",
    "topo outra", "topo sim", "tudo bem, pode ser", "vai essa", "vai essa mesmo", "vai esse",
    "vai esse mesmo", "vai ter que ser", "vai ter que ser essa",
    *(
        f"{sem}, {aceite}"
        for sem in _SEM_A_PEDIDA
        for aceite in ("aceito", "aceito outra", "pode ser", "pode ser essa", "pode ser esse",
                       "pode ser outra", "sim", "tudo bem", "vai essa", "vai esse")
    ),
)  # fmt: skip
""""Sim", "beleza" e as outras formas curtas ja estao em `afirmacao_curta`."""
_RECUSAS_DE_OUTRA: Final = (
    "e pouco", "e muito pouco", "muito pouco", "nao, e pouco", "nao, e muito pouco", "nao gostei",
    "nao, nao gostei", "nao me serve", "nao me atende", "nao quero esse", "nao aceito esse",
    "nao, nao me serve", "nao", "n", "nn", "naum",
    "nop", "nope", "negativo", "👎", "nao nao", "nao mesmo",
    "acho que nao", "aceito nao", "agora nao", "ai nao", "ah nao", "beleza, nao quero",
    "claro que nao", "de jeito nenhum", "deixa pra la", "desisto", "infelizmente nao",
    "melhor nao", "nao aceito", "nao aceito UNICA", "nao aceito essa", "nao aceito menos PEDIDA",
    "nao aceito menos que PEDIDA", "nao aceito nao", "nao aceito outra",
    "nao aceito outra capacidade", "nao atende", "nao compensa", "nao da", "nao da pra mim",
    "nao pode ser", "nao pode ser outra", "nao precisa", "nao queria", "nao queria outra",
    "nao quero", "nao quero UNICA", "nao quero essa", "nao quero mais", "nao quero menos PEDIDA",
    "nao quero menos que PEDIDA", "nao quero nao", "nao quero outra",
    "nao quero outra capacidade", "nao resolve", "nao rola", "nao serve", "nao serve UNICA",
    "nao serve pra mim", "nao tem como", "nao tem jeito", "nao tenho interesse", "nao topo",
    "nao vou querer", "nao, aceito nao", "nao, acho que nao", "nao, beleza", "nao, deixa",
    "nao, deixa pra la", "nao, nao", "nao, nao aceito", "nao, nao quero", "nao, nao serve",
    "nao, nao tenho interesse", "nao, ok", "nao, so PEDIDA", "nao, so PEDIDA mesmo",
    "nao, so quero PEDIDA", "nao, tem que ser PEDIDA", "nao, tranquilo", "nao, tudo bem",
    "nem pensar", "nem quero", "ok, nao", "ok, nao quero", "prefiro nao", "quero nao",
    "sem chance", "serve nao", "tem que ser PEDIDA",
    # a que ele pediu, e so ela
    "PEDIDA", "PEDIDA mesmo", "nao PEDIDA", "nao queria PEDIDA", "nao, PEDIDA",
    "nao, PEDIDA mesmo", "nao, prefiro PEDIDA", "nao, queria PEDIDA", "nao, queria PEDIDA mesmo",
    "nao, quero PEDIDA", "nao, quero PEDIDA mesmo", "nao, preciso PEDIDA", "eu queria PEDIDA",
    "eu quero PEDIDA", "prefiro PEDIDA", "preciso PEDIDA", "queria PEDIDA", "queria PEDIDA mesmo",
    "quero PEDIDA", "quero PEDIDA mesmo", "quero so PEDIDA", "so PEDIDA", "so PEDIDA mesmo",
    "so aceito PEDIDA", "so quero PEDIDA", "so se for PEDIDA", "so serve PEDIDA",
    *(
        f"{sem}, {recusa}"
        for sem in _SEM_A_PEDIDA
        for recusa in ("nao", "nao quero", "nao quero nao", "nao aceito", "deixa", "deixa pra la",
                       "desisto")
    ),
)  # fmt: skip
_FIM_NEUTRO: Final = (" entao", ", obrigado", " obrigado")
_AGRADECIMENTO: Final = re.compile(r"\b(?:muito )?(?:obrigad[oa]|brigad[oa]|obg|valeu|vlw)\b")


def _com_e_sem_virgula(linhas: tuple[str, ...]) -> frozenset[str]:
    """ "Nao, quero o de 512" fica de fora: sem a virgula, ele rejeita a de 512."""
    return frozenset(linhas) | {x.replace(",", "") for x in linhas if not x.startswith("nao, ")}


_ACEITA: Final = _com_e_sem_virgula(_ACEITES_DE_OUTRA)
_RECUSA: Final = _com_e_sem_virgula(_RECUSAS_DE_OUTRA)


_ACEITES_EM_PERGUNTA: Final = frozenset(
    {"por que nao", "porque nao", "pq nao", "claro, por que nao"}
)
_SIM_EXPLICITO: Final = frozenset(
    {"sim", "sim, por favor", "sim por favor", "isso", "isso mesmo", "serve", "pode ser",
     "pode sim", "pode ser sim", "claro", "com certeza", "quero", "quero sim", "fechado"}
)  # fmt: skip
"""Com um destes, ou uma linha da lista, o "obrigado" e neutro; "beleza, obrigado" e despedida."""


def _sem_fim_neutro(chave: str) -> str:
    for fim in _FIM_NEUTRO:
        chave = chave.removesuffix(fim)
    return chave


def _aceite_da_lista(chave: str) -> bool:
    if chave in _ACEITA:
        return True
    base = _sem_fim_neutro(chave)
    if "obrigado" in chave.split() and base.endswith("tudo bem"):
        return False
    return base != chave and (base in _ACEITA or base in _SIM_EXPLICITO)


def _numero_da(gb: int) -> str:
    return rf"{gb // 1024} ?(?:teras?|tb|t)\b" if gb >= 1024 else rf"{gb}(?: ?(?:gigas?|gb|g))?\b"


def _chave(fala: str, p: CapacidadePerguntada) -> str:
    """A fala como as listas a escrevem: "Não, quero o 17 de 512GB!" -> "nao, quero PEDIDA"."""
    texto = _texto_da_fala(fala)
    nome = _normalizar(p.modelo)
    modelo = "|".join(re.escape(n) for n in (nome, nome.removeprefix("iphone ")))
    for gb, marca in ((p.pedida_gb, "PEDIDA"), (p.capacidade_gb, "UNICA")):
        if gb is not None:
            texto = re.sub(
                rf"\b(?:(?:[oa]|um|uma) )?(?:(?:{modelo}) )?(?:(?:de|com) )?{_numero_da(gb)}",
                marca,
                texto,
            )
    texto = _AGRADECIMENTO.sub("obrigado", texto)
    texto = re.sub(r"[^\w\s,👎]", " ", re.sub(r"[.;!]", ",", texto))
    partes = (" ".join(parte.split()) for parte in texto.split(","))
    return ", ".join(parte for parte in partes if parte)


def _leitura_de_outra(
    fala: str, ultima_resposta: str | None, p: CapacidadePerguntada
) -> Literal["aceitou", "negou"] | None:
    """A resposta a "voce aceita outra capacidade?", que ja foi feita (`outra_perguntada`, a marca
    do objetivo da resposta anterior). So decide se a mensagem INTEIRA esta numa das listas; fora
    delas, nem aceita nem nega, e a pergunta volta, que e o erro mais barato."""
    if not (p.outra_perguntada and ultima_resposta):
        return None
    resposta = _com_frases(ultima_resposta)
    if not _a_pergunta_segue_no_ar(resposta):
        return None
    chave = _chave(fala, p)
    if "?" in fala and chave not in _ACEITES_EM_PERGUNTA:
        return None
    if _aceite_da_lista(chave) or (afirmacao_curta(fala) and "obrigado" not in chave.split()):
        perguntas = perguntas_da_resposta(resposta)
        aceita = len(perguntas) == 1 and _aceita_outra(resposta, perguntas[0], p)
        return "aceitou" if aceita else None
    return "negou" if _sem_fim_neutro(chave) in _RECUSA else None


def negou_outra_capacidade(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool:
    """O cliente nega "voce aceita outra capacidade?", com uma recusa clara ou insistindo na que
    pediu."""
    return _leitura_de_outra(fala, ultima_resposta, p) == "negou"


def aceitou_outra_capacidade(
    fala: str, ultima_resposta: str | None, p: CapacidadePerguntada
) -> bool:
    """O cliente aceita "voce aceita outra capacidade?": fica com a unica que ha."""
    return _leitura_de_outra(fala, ultima_resposta, p) == "aceitou"


def recusou_a_capacidade(
    fala: str, ultima_resposta: str | None, p: CapacidadePerguntada
) -> int | None | Literal[False]:
    """O cliente nao quer a capacidade guardada. `False`: nao recusou; `None`: recusou sem dizer
    qual quer; `int`: a capacidade que ele quer (compare com `is False`).

    So conta com a pergunta da capacidade no ar: outra capacidade citada sem aceite (e a IA nao
    passou a perguntar outra coisa) ou a negacao curta ("nao", "nao serve") a essa pergunta."""
    if not ultima_resposta or aceitou_outra_capacidade(fala, ultima_resposta, p):
        return False  # "se nao tiver o de 512, pode ser"
    texto = _texto_da_fala(fala)
    if _cita_outro_modelo(texto, p.modelo):
        return False  # mudou de aparelho: nao e a capacidade
    queridas, aceita = _capacidades_na_recusa(texto, p.capacidade_gb)
    if aceita:
        return False
    if p.pedida_gb is not None and _nao_e_quer(texto, p.pedida_gb):
        queridas = {p.pedida_gb}
    if queridas:
        if not _a_pergunta_segue_no_ar(_normalizar(ultima_resposta)):
            return False
        return p.pedida_gb if p.pedida_gb in queridas else min(queridas)
    if p.outra_perguntada:  # "aceita outra capacidade?": so a lista fechada recusa
        return None if negou_outra_capacidade(fala, ultima_resposta, p) else False
    if "?" in texto:
        return False
    sobra = " ".join(_PONTUACAO_E_EMOJI.sub(" ", _sem_a_capacidade(texto, p.capacidade_gb)).split())
    if not (_SO_NEGACAO.fullmatch(sobra) and _TEM_NEGACAO.search(sobra)):
        return False
    return None if _perguntou_a_capacidade(ultima_resposta, p) else False
