"""Escolha do cliente: o que a fala dele escolhe entre os aparelhos que a IA ofereceu (spec 069).

Puro, sem IO. Caso real de 2026-12-19: a IA gravou e confirmou aparelhos que o cliente nao
escolheu ("qual dos 2 e melhor?" virou o iPhone 15 preto; "pode ser o iphone 16 entao" virou o 16,
que nao era o 16e recomendado). O CODIGO le a fala por palavras, sem LLM: pergunta nunca e
escolha; a escolha e o modelo oferecido citado, a posicao ("o primeiro") ou "o mais barato"; um
modelo parecido com o oferecido ("16" x "16e") nao e escolha, e a IA pergunta qual dos dois. Na
duvida, `NaoEscolheu`: uma pergunta a mais custa menos que uma ficha errada.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any, Final

from app.domain.aceite import MARCADORES_DE_ACEITE, afirmacao_curta
from app.domain.aparelho import MODELOS_IPHONE
from app.domain.catalogo import canonico_exato, chave_cor
from app.domain.cores import cores_da_fala, familia_da_cor
from app.domain.estoque import Condicao


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", texto.lower()) if not unicodedata.combining(c)
    )
    return " ".join(sem_acento.split())


@dataclass(frozen=True, slots=True)
class Oferecido:
    """Aparelho que a IA ofereceu na recomendacao (guardado no estado do atendimento)."""

    sku: str
    modelo: str
    """Nome canonico ("iPhone 16e")."""
    capacidade_gb: int
    condicao: Condicao
    cor: str | None
    preco_pix: Decimal
    posicao: int
    """1 = primeiro da lista (principal, acima, abaixo: a ordem da instrucao da IA)."""

    def para_dict(self) -> dict[str, Any]:
        return {
            "sku": self.sku,
            "modelo": self.modelo,
            "capacidade_gb": self.capacidade_gb,
            "condicao": self.condicao.value,
            "cor": self.cor,
            "preco_pix": str(self.preco_pix),
            "posicao": self.posicao,
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Oferecido:
        return cls(
            sku=str(dados["sku"]),
            modelo=str(dados["modelo"]),
            capacidade_gb=int(dados["capacidade_gb"]),
            condicao=Condicao(dados["condicao"]),
            cor=dados.get("cor"),
            preco_pix=Decimal(str(dados["preco_pix"])),
            posicao=int(dados["posicao"]),
        )


@dataclass(frozen=True, slots=True)
class Escolheu:
    oferecido: Oferecido


@dataclass(frozen=True, slots=True)
class Parecido:
    """O cliente citou um modelo que nao foi oferecido, mas e o comeco de um que foi."""

    citado: str
    """O modelo que ele disse ("iPhone 16")."""
    oferecido: Oferecido
    """O que a IA tinha oferecido ("iPhone 16e")."""


@dataclass(frozen=True, slots=True)
class NaoEscolheu:
    pass


Escolha = Escolheu | Parecido | NaoEscolheu

# --- pergunta x aceite ------------------------------------------------------------------------

_MANDA_FORA_DE_ESCOLHA: Final = (
    r"(?<!\bme )(?<!\bnos )\bmanda\b"
    r"(?!\s+(?:me\s+|a\s+)?(?:uma?\s+)?(?:foto|fotos|video|videos|imagem|imagens|preco|valor|"
    r"link|print|prints|detalhes|info|informacao)\b)"
)
_ACEITE: Final = re.compile(
    r"\b(pode ser|quero|queria|prefiro|vou (?:de|no|na|com|levar|querer|ficar)|fico com|"
    r"ficar com|levo|gostei|bora)\b|" + _MANDA_FORA_DE_ESCOLHA
)
_QUERO_SABER: Final = re.compile(
    r"\b(?:quero|queria|gostaria de)\s+(?:de\s+)?(?:saber|ver|entender|comparar|conhecer|"
    r"perguntar|confirmar|checar|tirar)\b"
)
_PALAVRA_DE_PERGUNTA: Final = re.compile(
    r"\b(quanto|quantos|quanta|quantas|qual|quais|como|onde|quando|tem|temos|tinha|existe|"
    r"porque|por que|o que|melhor|diferenca|comparar|compara|"
    r"me (?:fala|conta|explica|diz|mostra|manda|envia|passa|mande|envie)|"
    r"foto|fotos|video|videos|fala (?:mais|sobre)|explica)\b|%"
)


def _tem_aceite(normal: str) -> bool:
    return _ACEITE.search(_QUERO_SABER.sub(" ", normal)) is not None


def e_pergunta(fala: str) -> bool:
    """A fala pede informacao ("qual dos 2 e melhor?", "quais tem disponivel?", "o 16e ou o 15?")
    e nao traz aceite ("pode ser", "quero", "vou de", "fico com", "manda", "gostei"). Com aceite a
    fala e escolha mesmo com "?" ("pode ser o 16e?")."""
    normal = _normalizar(fala)
    if _tem_aceite(normal):
        return False
    return "?" in normal or _PALAVRA_DE_PERGUNTA.search(normal) is not None


# --- modelo -----------------------------------------------------------------------------------

_SUFIXOS: Final = r"(?:pro|plus|max|mini)"
_NAO_E_MODELO_DEPOIS: Final = (
    r"(?!\s*(?:vezes|x\b|dias?|reais|real\b|gb|giga|gigas|tb|tera|mil\b|k\b|h\b|hs\b|horas?)|%)"
)
_NAO_E_MODELO_ANTES: Final = r"(?<!dia )(?<!r\$ )(?<!r\$)"


# Variante do mesmo aparelho que, colada depois do nome curto, e OUTRO modelo ("s24" x "S24 Ultra").
_VARIANTES_DE_OUTRA_MARCA: Final = r"(?!\s*(?:ultra|plus|pro|max|mini|fe|lite|edge|neo)\b)(?!\s*\+)"


_REDES: Final = ("4g", "5g")


def _nomes_de_outra_marca(tokens: list[str]) -> list[list[str]]:
    """Como o cliente diz o modelo (sem o sufixo de rede, que o chamador trata): o nome inteiro ou
    o nome sem as primeiras palavras (linha e marca: "Galaxy S24" -> "s24", "Redmi Note 13" ->
    "note 13"), sempre com o token principal (o primeiro com digito: "s24", "a07", "g84", "13").
    Token principal so de digitos ("13") leva a palavra de antes ("note 13"): "8" ou "13 pro"
    sozinhos nao citam o "Pixel 8" nem o "Redmi Note 13 Pro"."""
    achados = [tokens]
    principal = next((i for i, t in enumerate(tokens) if any(c.isdigit() for c in t)), None)
    if principal is None:
        return achados
    ultimo_inicio = principal - 1 if tokens[principal].isdigit() else principal
    achados.extend(tokens[i:] for i in range(1, ultimo_inicio + 1))
    return achados


@lru_cache(maxsize=256)
def _padrao_do_modelo(modelo: str) -> re.Pattern[str]:
    nome = _normalizar(modelo)
    if nome.startswith("iphone se"):
        return re.compile(r"(?<![a-z0-9])iphone\s*se(?![a-z0-9])")
    e_iphone = nome.startswith("iphone")
    tokens = re.findall(r"[a-z0-9]+", nome.removeprefix("iphone") if e_iphone else nome)
    if not e_iphone:
        rede = tokens.pop() if len(tokens) > 1 and tokens[-1] in _REDES else None
        corpos = "|".join(
            r"\s*".join(re.escape(t) for t in variante)
            for variante in _nomes_de_outra_marca(tokens)
        )
        # O sufixo de rede do cadastro e opcional na fala; um sufixo diferente e outro item
        # ("a07 5g" nao cita o "Galaxy A07 4G"). Cadastro sem sufixo aceita a fala com ele (muita
        # loja cadastra "Galaxy A15" e o cliente diz "a15 5g").
        opcional = rf"(?:\s*{rede})?" if rede else ""
        outras = "|".join(r for r in _REDES if r != rede) if rede else ""
        diferente = rf"(?!\s*(?:{outras})(?![a-z0-9]))" if rede else ""
        return re.compile(
            rf"(?<![a-z0-9])(?:{corpos}){opcional}(?![a-z0-9]){_VARIANTES_DE_OUTRA_MARCA}"
            rf"{diferente}"
        )
    corpo = r"\s*".join(re.escape(t) for t in tokens)
    prefixo = ""
    if tokens and tokens[0] == "x":
        prefixo = r"iphone\s*"  # "x" solta nao e o iPhone X
    extra = _NAO_E_MODELO_ANTES + _NAO_E_MODELO_DEPOIS if tokens and tokens[0][0].isdigit() else ""
    return re.compile(
        rf"(?<![a-z0-9]){extra if extra else ''}{prefixo}{corpo}(?![a-z0-9])"
        rf"(?!\s*{_SUFIXOS}\b){_NAO_E_MODELO_DEPOIS if extra else ''}"
    )


def cita_modelo(fala: str, modelo: str) -> bool:
    """ "16e" cita o iPhone 16e; "16" cita o iPhone 16 e NAO o 16e/16 Pro/16 Plus (palavra inteira,
    sem sufixo colado nem seguido de pro/plus/max/mini). "15 dias" ou "12 vezes" nao citam o 15 nem
    o 12."""
    return _padrao_do_modelo(modelo).search(_normalizar(fala)) is not None


def modelos_citados(fala: str) -> tuple[str, ...]:
    """Os iPhones (nome canonico) que a fala cita, na ordem de `MODELOS_IPHONE`."""
    return tuple(m for m in MODELOS_IPHONE if cita_modelo(fala, m))


# --- capacidade, condicao e cor ----------------------------------------------------------------

_CAPACIDADE_NA_FALA: Final = re.compile(
    r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*(gb|gigas?|g|tb|teras?|t)?(?![a-z0-9])"
)
_CAPACIDADES_SEM_UNIDADE: Final = frozenset({64, 128, 256, 512, 1024})


def capacidades_citadas(fala: str) -> frozenset[int]:
    """As capacidades (GB) que a fala cita: "256gb", "256 giga", "1tb", ou o numero solto de uma
    capacidade comum ("o de 256")."""
    achadas: set[int] = set()
    for numero, unidade in _CAPACIDADE_NA_FALA.findall(_normalizar(fala)):
        try:
            valor = Decimal(numero.replace(",", "."))
        except InvalidOperation:  # pragma: no cover - a regex ja garante
            continue
        gb = valor * 1024 if unidade.startswith("t") else valor
        if gb != gb.to_integral_value():
            continue
        if unidade or int(gb) in _CAPACIDADES_SEM_UNIDADE:
            achadas.add(int(gb))
    return frozenset(achadas)


def cita_capacidade(fala: str, capacidade_gb: int) -> bool:
    """A fala cita a capacidade ("256gb", "256 giga", "1tb", "o de 256")."""
    return capacidade_gb in capacidades_citadas(fala)


_PALAVRAS_DA_CONDICAO: Final[dict[Condicao, re.Pattern[str]]] = {
    Condicao.NOVO: re.compile(r"\b(novo|nova|novos|novas|lacrad[oa]s?)\b"),
    Condicao.SEMINOVO: re.compile(r"\b(seminov\w*|semi novo|usad[oa]s?)\b"),
}
_NEGACAO: Final = frozenset({"nao", "nunca", "nem", "sem", "nada"})


def cita_condicao(fala: str, condicao: Condicao) -> bool:
    """A fala cita a condicao ("o seminovo", "lacrado") sem um "nao"/"nada de" antes dela."""
    normal = _normalizar(fala)
    for achado in _PALAVRAS_DA_CONDICAO[condicao].finditer(normal):
        antes = re.findall(r"[a-z]+", normal[: achado.start()])[-3:]
        if not _NEGACAO.intersection(antes):
            return True
    return False


def cita_cor(fala: str, cor: str, modelo: str | None = None) -> bool:
    """A fala pede a cor (pela familia, "preto" para "Black"/"Space Black", ou pelo nome do
    cadastro, "Desert Titanium"), sem ela estar recusada ("nada de preto")."""
    from app.domain.valores import ModeloAparelho  # evita puxar o aparelho para o topo do modulo

    aparelho = ModeloAparelho.de(modelo) if modelo else None
    cores = cores_da_fala(fala)
    familia = familia_da_cor(cor)
    if familia is not None:
        return familia in cores.pedidas
    alvo = chave_cor(cor, aparelho)
    palavras = re.findall(r"[a-z0-9]+", _normalizar(fala))
    for tamanho in (1, 2, 3):
        for i in range(len(palavras) - tamanho + 1):
            trecho = " ".join(palavras[i : i + tamanho])
            if canonico_exato(trecho) is not None and chave_cor(trecho, aparelho) == alvo:
                return True
    return False


# --- leitura da escolha -----------------------------------------------------------------------

_ORDINAIS: Final[dict[str, int]] = {
    "primeiro": 1,
    "primeira": 1,
    "segundo": 2,
    "segunda": 2,
    "terceiro": 3,
    "terceira": 3,
}
_POSICAO: Final = re.compile(
    r"\b(?:o|a|do|da|no|na|pro|pra|pelo|pela)\s+(primeir[oa]|segund[oa]|terceir[oa]|ultim[oa])\b|"
    r"\bopcao\s+(1|2|3|um|dois|tres)\b"
)
_NUMEROS_POR_EXTENSO: Final = {"1": 1, "um": 1, "2": 2, "dois": 2, "3": 3, "tres": 3}
_MAIS_BARATO: Final = re.compile(
    r"\b(?:o|a|no|na|pelo|pela|do|da)\s+(?:mais\s+(?:barat[oa]|em conta|baixo)|menor preco)\b"
)
_ACEITE_CURTO: Final = re.compile(rf"^\W*(?:{MARCADORES_DE_ACEITE}|esse|essa|pode|quero)\b")
_MAX_PALAVRAS_DO_ACEITE_CURTO: Final = 5


_ESSE_MAIS_BARATO: Final = re.compile(
    r"^\W*(?:(?:quero|prefiro|vou de|vou levar|fico com|pode ser|manda|sim)\W+)*"
    r"(?:(?:o|a|n?ess[ea]|n?est[ea]|no|na)\s+)?"
    r"(?:(?:cor\s+)?mais\s+(?:barat[oa]|em conta)|menor preco)\b"
)


def escolhe_o_mais_barato(fala: str) -> bool:
    """A fala escolhe a opcao mais barata das duas oferecidas ("o mais barato", "quero esse mais em
    conta"): so quando comeca por ela, sem pergunta nem negacao."""
    normal = _normalizar(fala)
    return (
        "?" not in fala
        and _ESSE_MAIS_BARATO.search(normal) is not None
        and not _NEGACAO.intersection(re.findall(r"[a-z]+", normal))
    )


def _sem_sufixo_colado(chave: str) -> str:
    return re.sub(r"[^a-z0-9]", "", chave.lower().removeprefix("iphone"))


def _chave_do_modelo(nome: str) -> str:
    return _sem_sufixo_colado(_normalizar(nome).replace(" ", ""))


def _bases_do_modelo(modelo: str) -> list[str]:
    """Os iPhones que sao so o comeco do nome deste ("iPhone 16" e o comeco de "iPhone 16e" e de
    "iPhone 16 Pro"); os mais especificos primeiro."""
    chave = _chave_do_modelo(modelo)
    bases = [
        m
        for m in MODELOS_IPHONE
        if not m.startswith("iPhone SE")
        and _chave_do_modelo(m) != chave
        and chave.startswith(_chave_do_modelo(m))
    ]
    return sorted(bases, key=lambda m: len(_chave_do_modelo(m)), reverse=True)


def _refinar(grupo: list[Oferecido], fala: str) -> list[Oferecido]:
    """Do mesmo modelo, fica o que a fala descreve (capacidade, condicao, cor), quando descreve."""
    por_capacidade = [o for o in grupo if cita_capacidade(fala, o.capacidade_gb)]
    if por_capacidade:
        grupo = por_capacidade
    por_condicao = [o for o in grupo if cita_condicao(fala, o.condicao)]
    if por_condicao:
        grupo = por_condicao
    por_cor = [o for o in grupo if o.cor and cita_cor(fala, o.cor, o.modelo)]
    return por_cor or grupo


def _por_modelo(fala: str, oferecidos: Sequence[Oferecido]) -> list[Oferecido]:
    """Os oferecidos do modelo citado; vazio se nao cita nenhum ou cita mais de um modelo."""
    citados = [o for o in oferecidos if cita_modelo(fala, o.modelo)]
    if len({o.modelo for o in citados}) != 1:
        return []
    return _refinar(citados, fala)


def _por_posicao(normal: str, oferecidos: Sequence[Oferecido]) -> list[Oferecido]:
    achados: list[Oferecido] = []
    ordenados = sorted(oferecidos, key=lambda o: o.posicao)
    for m in _POSICAO.finditer(normal):
        palavra = m.group(1) or m.group(2)
        if palavra.startswith("ultim"):
            achados.append(ordenados[-1])
        else:
            n = _ORDINAIS.get(palavra) or _NUMEROS_POR_EXTENSO[palavra]
            achados.extend(o for o in ordenados if o.posicao == n)
    return achados


def _mais_barato(normal: str, oferecidos: Sequence[Oferecido]) -> list[Oferecido]:
    if _MAIS_BARATO.search(normal) is None:
        return []
    menor = min(o.preco_pix for o in oferecidos)
    return [o for o in oferecidos if o.preco_pix == menor]


def _parecido(fala: str, oferecidos: Sequence[Oferecido]) -> Parecido | None:
    modelos = {o.modelo for o in oferecidos}
    for o in sorted(oferecidos, key=lambda o: o.posicao):
        for base in _bases_do_modelo(o.modelo):
            if base not in modelos and cita_modelo(fala, base):
                return Parecido(base, o)
    return None


def ler_escolha(fala: str, oferecidos: Sequence[Oferecido]) -> Escolha:
    """O que a fala escolhe entre os aparelhos oferecidos.

    Pergunta -> `NaoEscolheu`. Um unico oferecido citado pelo modelo -> `Escolheu`. Posicao ("o
    primeiro", "o segundo", "o ultimo") ou "o mais barato"/"o mais em conta" -> `Escolheu`. Modelo
    citado que nao e oferecido, mas e o comeco de um oferecido com sufixo ("16" x "16e") ->
    `Parecido`. Dois ou mais citados, ou nada -> `NaoEscolheu`. Com um unico oferecido, o aceite
    curto ("pode ser", "esse") ou a fala que e toda um "sim" (`domain/aceite`) escolhe esse.
    """
    if not oferecidos or not fala.strip() or e_pergunta(fala):
        return NaoEscolheu()
    normal = _normalizar(fala)
    achados: list[list[Oferecido]] = [
        g
        for g in (
            _por_modelo(fala, oferecidos),
            _por_posicao(normal, oferecidos),
            _mais_barato(normal, oferecidos),
        )
        if g
    ]
    if achados:
        skus = {o.sku for g in achados for o in g}
        unicos = {o.sku: o for g in achados for o in g}
        if len(skus) == 1 and all(len(g) == 1 or len({o.sku for o in g}) == 1 for g in achados):
            return Escolheu(next(iter(unicos.values())))
        return NaoEscolheu()
    if any(cita_modelo(fala, o.modelo) for o in oferecidos):
        return NaoEscolheu()  # citou mais de um modelo oferecido
    parecido = _parecido(fala, oferecidos)
    if parecido is not None:
        return parecido
    curta = len(normal.split()) <= _MAX_PALAVRAS_DO_ACEITE_CURTO
    if len(oferecidos) == 1 and (
        afirmacao_curta(fala)
        or (curta and (_tem_aceite(normal) or _ACEITE_CURTO.search(normal) is not None))
    ):
        return Escolheu(oferecidos[0])
    return NaoEscolheu()
