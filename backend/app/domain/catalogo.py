"""Catalogo da loja: cor canonica e equivalentes (sem IO).

- `normalizar_cor`: nome canonico (o oficial do fabricante, ex.: "Desert Titanium") a partir de
  texto livre do ERP/planilha: aliases em portugues/ingles/abreviacoes e erro de digitacao por
  distancia de edicao. Cor desconhecida NAO e inventada nem corrigida a forca: fica como veio.
- `equivalentes`: o que oferecer quando a loja nao tem o modelo pedido (mesmo nivel, qualquer
  marca, do ano de lancamento mais novo para o mais antigo).

As tabelas (`_ALIASES`, `_PALETA_APPLE`, `_REGRAS_FAIXA`, `_ANO_APPLE`) sao dados pequenos e
editaveis.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from enum import IntEnum
from typing import Final

from app.domain.estoque import ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

SEM_COR: Final = "não informada"
"""Marcador de cor que o ERP nao informou (nao e cor desconhecida: nao vai para o relatorio)."""

LIMITE_EQUIVALENTES: Final = 3


# --- cor ---------------------------------------------------------------------------------------

# canonico -> aliases (portugues, ingles, abreviacoes). O proprio canonico ja conta como alias.
_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    "Black": ("preto", "preta", "blk"),
    "White": ("branco", "branca", "wht"),
    "Blue": ("azul",),
    "Red": ("vermelho", "vermelha", "product red"),
    "Green": ("verde",),
    "Yellow": ("amarelo", "amarela"),
    "Pink": ("rosa",),
    "Purple": ("roxo", "roxa"),
    "Orange": ("laranja",),
    "Silver": ("prata", "prateado"),
    "Gold": ("dourado", "dourada"),
    "Gray": ("cinza", "grey"),
    "Graphite": ("grafite",),
    "Midnight": ("meia noite", "meia-noite"),
    "Starlight": ("estelar", "luz estelar"),
    "Space Gray": ("cinza espacial", "space grey", "cinza sideral"),
    "Space Black": ("preto espacial", "preto sideral"),
    "Deep Purple": ("roxo profundo",),
    "Sierra Blue": ("azul sierra",),
    "Alpine Green": ("verde alpino",),
    "Pacific Blue": ("azul pacifico",),
    "Midnight Green": ("verde meia noite",),
    "Teal": ("verde azulado", "azul petroleo"),
    "Ultramarine": ("ultramarino", "azul ultramarino"),
    "Lavender": ("lavanda", "lilas"),
    "Sage": ("salvia",),
    "Mist Blue": ("azul nevoa",),
    "Black Titanium": ("titanio preto", "tit preto"),
    "White Titanium": ("titanio branco", "tit branco"),
    "Natural Titanium": ("titanio natural", "tit natural"),
    "Blue Titanium": ("titanio azul", "tit azul"),
    "Desert Titanium": ("titanio deserto", "tit deserto"),
    "Cosmic Orange": ("laranja cosmico",),
    "Deep Blue": ("azul profundo",),
    "Sky Blue": ("azul ceu",),
    "Light Gold": ("dourado claro",),
    "Cloud White": ("branco nuvem",),
    "Coral": (),
}

# cores genericas: quando o modelo tem paleta propria, viram a cor da paleta da mesma familia
_FAMILIA: Final[dict[str, str]] = {
    "Black": "preto",
    "Space Black": "preto",
    "Black Titanium": "preto",
    "White": "branco",
    "White Titanium": "branco",
    "Cloud White": "branco",
    "Blue": "azul",
    "Sierra Blue": "azul",
    "Pacific Blue": "azul",
    "Mist Blue": "azul",
    "Blue Titanium": "azul",
    "Deep Blue": "azul",
    "Sky Blue": "azul",
    "Green": "verde",
    "Alpine Green": "verde",
    "Midnight Green": "verde",
    "Purple": "roxo",
    "Deep Purple": "roxo",
    "Gold": "dourado",
    "Light Gold": "dourado",
    "Gray": "cinza",
    "Space Gray": "cinza",
    "Graphite": "grafite",
    "Red": "vermelho",
    "Yellow": "amarelo",
    "Pink": "rosa",
    "Orange": "laranja",
    "Cosmic Orange": "laranja",
    "Silver": "prata",
    "Sage": "verde",
}
_GENERICAS: Final = frozenset({"Black", "White", "Blue", "Green", "Purple", "Gold", "Gray"})

# paleta oficial por modelo (Apple); modelo fora da tabela usa so a tabela geral
_PALETA_APPLE: Final[dict[str, tuple[str, ...]]] = {
    "iPhone 17 Pro": ("Silver", "Cosmic Orange", "Deep Blue"),
    "iPhone 17 Pro Max": ("Silver", "Cosmic Orange", "Deep Blue"),
    "iPhone Air": ("Space Black", "Cloud White", "Light Gold", "Sky Blue"),
    "iPhone 17": ("Black", "White", "Mist Blue", "Sage", "Lavender"),
    "iPhone 16 Pro": ("Black Titanium", "White Titanium", "Natural Titanium", "Desert Titanium"),
    "iPhone 16 Pro Max": (
        "Black Titanium",
        "White Titanium",
        "Natural Titanium",
        "Desert Titanium",
    ),
    "iPhone 16": ("Black", "White", "Pink", "Teal", "Ultramarine"),
    "iPhone 16 Plus": ("Black", "White", "Pink", "Teal", "Ultramarine"),
    "iPhone 16e": ("Black", "White"),
    "iPhone 15 Pro": ("Black Titanium", "White Titanium", "Blue Titanium", "Natural Titanium"),
    "iPhone 15 Pro Max": ("Black Titanium", "White Titanium", "Blue Titanium", "Natural Titanium"),
    "iPhone 15": ("Black", "Blue", "Green", "Yellow", "Pink"),
    "iPhone 15 Plus": ("Black", "Blue", "Green", "Yellow", "Pink"),
    "iPhone 14 Pro": ("Space Black", "Silver", "Gold", "Deep Purple"),
    "iPhone 14 Pro Max": ("Space Black", "Silver", "Gold", "Deep Purple"),
    "iPhone 14": ("Midnight", "Purple", "Starlight", "Blue", "Red", "Yellow"),
    "iPhone 14 Plus": ("Midnight", "Purple", "Starlight", "Blue", "Red", "Yellow"),
    "iPhone 13 Pro": ("Graphite", "Gold", "Silver", "Sierra Blue", "Alpine Green"),
    "iPhone 13 Pro Max": ("Graphite", "Gold", "Silver", "Sierra Blue", "Alpine Green"),
    "iPhone 13": ("Midnight", "Starlight", "Blue", "Pink", "Red", "Green"),
    "iPhone 13 mini": ("Midnight", "Starlight", "Blue", "Pink", "Red", "Green"),
    "iPhone 12 Pro": ("Silver", "Graphite", "Gold", "Pacific Blue"),
    "iPhone 12 Pro Max": ("Silver", "Graphite", "Gold", "Pacific Blue"),
    "iPhone 12": ("Black", "White", "Red", "Green", "Blue", "Purple"),
    "iPhone 12 mini": ("Black", "White", "Red", "Green", "Blue", "Purple"),
    "iPhone 11 Pro": ("Space Gray", "Silver", "Gold", "Midnight Green"),
    "iPhone 11 Pro Max": ("Space Gray", "Silver", "Gold", "Midnight Green"),
    "iPhone 11": ("Black", "Green", "Yellow", "Purple", "Red", "White"),
}


def _chave(texto: str) -> str:
    """Forma comparavel: sem acento/caixa/pontuacao e com as palavras em ordem alfabetica."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    palavras = re.sub(r"[^a-z0-9]+", " ", ascii_).split()
    return " ".join(sorted(palavras))


def _indice() -> dict[str, str]:
    indice: dict[str, str] = {}
    for canonico, aliases in _ALIASES.items():
        for nome in (canonico, *aliases):
            indice.setdefault(_chave(nome), canonico)
    return indice


_INDICE: Final = _indice()
_CHAVE_SEM_COR: Final = _chave(SEM_COR)


def _distancia(a: str, b: str, limite: int) -> int:
    """Levenshtein com corte: devolve `limite + 1` quando passa do limite."""
    if abs(len(a) - len(b)) > limite:
        return limite + 1
    anterior = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        atual = [i]
        for j, cb in enumerate(b, 1):
            atual.append(min(anterior[j] + 1, atual[j - 1] + 1, anterior[j - 1] + (ca != cb)))
        if min(atual) > limite:
            return limite + 1
        anterior = atual
    return anterior[-1]


def _tolerancia(chave: str) -> int:
    """Erros de digitacao aceitos: nenhum em chave curta, ate 2 nas longas."""
    tamanho = len(chave)
    return 0 if tamanho < 4 else 1 if tamanho < 6 else 2


@dataclass(frozen=True, slots=True)
class CorNormalizada:
    nome: str
    """Nome canonico; se desconhecida, o texto como veio (espacos colapsados)."""
    original: str
    conhecida: bool
    informada: bool
    """False para vazio/'não informada': nao e cor desconhecida, e cor ausente."""

    @property
    def corrigida(self) -> bool:
        """O nome mudou (alias, idioma ou digitacao) em relacao ao que veio."""
        return self.conhecida and self.nome != " ".join(self.original.split())


def _casar(chave: str, paleta: tuple[str, ...]) -> str | None:
    """Canonico da chave: exato; senao o unico a ate `_tolerancia` de edicao (ou None)."""
    exato = _INDICE.get(chave)
    if exato is not None:
        return exato
    tol = _tolerancia(chave)
    if tol == 0:
        return None
    melhores: dict[str, int] = {}
    for alvo, canonico in _INDICE.items():
        d = _distancia(chave, alvo, tol)
        if d <= tol:
            melhores[canonico] = min(d, melhores.get(canonico, tol + 1))
    if not melhores:
        return None
    menor = min(melhores.values())
    empatados = [c for c, d in melhores.items() if d == menor]
    if len(empatados) > 1:
        na_paleta = [c for c in empatados if c in paleta]
        empatados = na_paleta if len(na_paleta) == 1 else empatados
    return empatados[0] if len(empatados) == 1 else None


def _da_paleta_pelo_nome_curto(chave: str, paleta: tuple[str, ...]) -> str | None:
    """Unica cor da paleta que contem as palavras da chave ('Desert' -> 'Desert Titanium')."""
    palavras = set(chave.split())
    if not palavras:
        return None
    contem = [cor for cor in paleta if palavras <= set(_chave(cor).split())]
    return contem[0] if len(contem) == 1 else None


def _da_paleta(canonico: str, paleta: tuple[str, ...]) -> str:
    """Cor generica ('Black') vira a da paleta do modelo da mesma familia ('Black Titanium')."""
    if not paleta or canonico in paleta or canonico not in _GENERICAS:
        return canonico
    familia = _FAMILIA[canonico]
    iguais = [c for c in paleta if _FAMILIA.get(c) == familia]
    return iguais[0] if len(iguais) == 1 else canonico


def normalizar_cor(texto: str, modelo: ModeloAparelho | None = None) -> CorNormalizada:
    """Nome canonico da cor. Idempotente: `normalizar_cor(r.nome).nome == r.nome`."""
    limpo = " ".join(texto.split())
    chave = _chave(limpo)
    if not limpo or chave == _CHAVE_SEM_COR:
        return CorNormalizada(limpo, texto, conhecida=False, informada=False)
    paleta = _PALETA_APPLE.get(modelo.nome, ()) if modelo and modelo.marca == "Apple" else ()
    canonico = _casar(chave, paleta)
    if canonico is None:
        curta = _da_paleta_pelo_nome_curto(chave, paleta)
        if curta is not None:
            return CorNormalizada(curta, texto, conhecida=True, informada=True)
        return CorNormalizada(limpo, texto, conhecida=False, informada=True)
    return CorNormalizada(_da_paleta(canonico, paleta), texto, conhecida=True, informada=True)


def canonico_exato(texto: str) -> str | None:
    """Nome canonico se o texto e exatamente um nome ou apelido conhecido (sem tolerar erro de
    digitacao); None se nao. Serve para ler a fala do cliente sem confundir palavra qualquer."""
    return _INDICE.get(_chave(texto))


def familia_da_canonica(canonico: str) -> str | None:
    """Familia em portugues ('preto', 'rosa') de uma cor canonica; None se nao tem familia
    ('Desert Titanium', 'Ultramarine')."""
    return _FAMILIA.get(canonico)


def chave_cor(texto: str | None, modelo: ModeloAparelho | None = None) -> str:
    """Chave para comparar cores do cliente com as do estoque (ignora idioma e digitacao)."""
    if not texto:
        return ""
    return _chave(normalizar_cor(texto, modelo).nome)


# --- faixa e equivalentes ----------------------------------------------------------------------


class Faixa(IntEnum):
    ENTRADA = 0
    INTERMEDIARIO = 1
    TOPO = 2


# marca (minuscula) -> regras na ordem (primeira que casar vale). Marca com regras que nao casar
# em nenhuma e nas gerais = INTERMEDIARIO; marca sem regra nenhuma = nivel desconhecido (None).
_REGRAS_FAIXA: Final[dict[str, tuple[tuple[str, Faixa], ...]]] = {
    "apple": (
        (r"\bpro\b", Faixa.TOPO),
        (r"\b(se|mini|xr|xs|x|8|7|6)\b|\b\d+e\b|\b1[01]\b", Faixa.ENTRADA),
    ),
    "samsung": (
        (r"\bfe\b", Faixa.INTERMEDIARIO),
        (r"ultra|fold|flip|\bz\b|\bnote\b|(?<!tab )\bs\d", Faixa.TOPO),
        (r"\ba[4-9]\d", Faixa.INTERMEDIARIO),
        (r"\ba[0-3]\d|\b[mf]\d", Faixa.ENTRADA),
    ),
    "xiaomi": (
        (r"redmi|poco", Faixa.ENTRADA),
        (r"ultra|pro", Faixa.TOPO),
    ),
    "motorola": (
        (r"ultra|razr", Faixa.TOPO),
        (r"moto [ge]\d|\bg\d", Faixa.ENTRADA),
    ),
}
_REGRAS_GERAIS: Final = (
    (r"ultra|pro max|fold", Faixa.TOPO),
    (r"\blite\b|\bmini\b|\bse\b", Faixa.ENTRADA),
)

# iPhone fora da regra "N -> 2008 + N" (SE: a 3a geracao, a que a loja vende)
_ANO_APPLE: Final = (
    ("se", 2022),
    ("xr", 2018),
    ("xs", 2018),
    ("x", 2017),
    ("air", 2025),
    ("16e", 2025),
    ("8", 2017),
    ("7", 2016),
    ("6", 2014),
)

_MARCAS: Final[dict[str, str]] = {
    "Apple": r"iphone|apple",
    "Samsung": r"samsung|galaxy",
    "Xiaomi": r"xiaomi|redmi|poco",
    "Motorola": r"motorola|moto|razr|edge",
    "Realme": r"realme",
    "Oppo": r"oppo",
    "Google": r"google|pixel",
    "Asus": r"asus|zenfone|rog phone",
    "Huawei": r"huawei",
    "Honor": r"honor",
    "OnePlus": r"oneplus",
    "Nokia": r"nokia",
}


def inferir_marca(texto: str) -> str | None:
    """Marca citada no texto livre do cliente (None se nao reconhecer)."""
    ascii_ = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode().lower()
    for marca, padrao in _MARCAS.items():
        if re.search(rf"\b({padrao})\b", ascii_):
            return marca
    return None


def faixa_do_modelo(modelo: ModeloAparelho) -> Faixa | None:
    """Nivel pelo nome (None = desconhecido: marca sem regra e fora das regras gerais)."""
    nome = modelo.nome.lower()
    regras = _REGRAS_FAIXA.get(modelo.marca.lower())
    for padrao, faixa in (*(regras or ()), *_REGRAS_GERAIS):
        if re.search(padrao, nome):
            return faixa
    return Faixa.INTERMEDIARIO if regras else None


def _ano_apple(nome: str) -> int | None:
    for chave, ano in _ANO_APPLE:
        if re.search(rf"\b{chave}\b", nome):
            return ano
    achou = re.search(r"\b(\d+)e?\b", nome)
    return 2008 + int(achou.group(1)) if achou and int(achou.group(1)) >= 11 else None


def _ano_por_numero(numero: int) -> int | None:
    """Galaxy S e Note: S10 = 2019 (2009 + N); de S20 em diante, 2000 + NN."""
    if numero <= 10:
        return 2009 + numero
    return 2000 + numero if numero >= 20 else None


def _ano_samsung(nome: str) -> int | None:
    if re.search(r"\btab\b", nome):
        return None
    if achou := re.search(r"\bz\s*(?:fold|flip)\s*(\d+)", nome):
        return 2018 + int(achou.group(1))
    if achou := re.search(r"\bnote\s*(\d+)", nome) or re.search(r"\bs(\d+)", nome):
        return _ano_por_numero(int(achou.group(1)))
    if achou := re.search(r"\b([am])(\d)(\d)", nome):
        dezena, unidade = int(achou.group(2)), int(achou.group(3))
        return 2018 + unidade if dezena == 0 and achou.group(1) == "a" else 2019 + unidade
    return None


def _ano_motorola(nome: str) -> int | None:
    if achou := re.search(r"\bg(\d{2})\b", nome):
        unidade = int(achou.group(1)) % 10
        return 2021 if unidade < 2 else 2020 + unidade
    if achou := re.search(r"\bedge\s*(\d)\d\b", nome):
        return 2019 + int(achou.group(1))
    return None


def _ano_xiaomi(nome: str) -> int | None:
    if achou := re.search(r"\bredmi note\s*(\d+)", nome):
        return 2011 + int(achou.group(1))
    if achou := re.search(r"\b(?:xiaomi|mi)\s*(\d{2})\b", nome):
        return 2010 + int(achou.group(1))
    return None


def _ano_google(nome: str) -> int | None:
    achou = re.search(r"\bpixel\s*(\d+)", nome)
    return 2015 + int(achou.group(1)) if achou else None


_ANO_POR_MARCA: Final = {
    "apple": _ano_apple,
    "samsung": _ano_samsung,
    "motorola": _ano_motorola,
    "xiaomi": _ano_xiaomi,
    "google": _ano_google,
}


def ano_lancamento(modelo: ModeloAparelho) -> int | None:
    """Ano de lancamento estimado pelo nome (None se nao reconhece).

    O numero da geracao nao se compara entre linhas (A21 contra S24 foi a causa do erro): o ano
    sim. iPhone N = 2008 + N (SE, XR, XS, X e Air por tabela); Galaxy S/Note e Z Fold/Flip; Galaxy
    A e M = 2019 + ultimo digito (A55 = 2024, A21s = 2020; A0x = 2018 + digito); Moto G, Edge,
    Redmi Note, Xiaomi e Pixel por regra.
    """
    calcular = _ANO_POR_MARCA.get(modelo.marca.lower())
    return calcular(modelo.nome.lower()) if calcular else None


def equivalentes(
    modelo_pedido: ModeloAparelho,
    itens: Iterable[ItemEstoque],
    limite: int = LIMITE_EQUIVALENTES,
) -> list[ItemEstoque]:
    """Ate `limite` itens (um por modelo) para oferecer no lugar do modelo que a loja nao tem.

    So o mesmo nivel (entrada, intermediario ou topo), de qualquer marca, mas a marca do modelo
    pedido vem primeiro (spec 073: quem pede iPhone nao ouve Galaxy antes do iPhone parecido); em
    cada grupo, do ano de lancamento mais proximo do ano do modelo pedido para o mais distante;
    empate pelo menor preco a vista (ano desconhecido por ultimo). Pedido de ano desconhecido: do
    mais novo para o mais antigo.
    Nivel desconhecido = nenhum. Nunca devolve esgotado nem o proprio modelo.
    """
    return _mais_parecidos(modelo_pedido, itens, limite, niveis_de_distancia=0)


def parecidos_com_capacidade(
    pedido: ModeloAparelho,
    capacidade: Capacidade,
    itens: Iterable[ItemEstoque],
    limite: int = LIMITE_EQUIVALENTES,
) -> list[ItemEstoque]:
    """Spec 078: os aparelhos parecidos com o `pedido` que tem a `capacidade` que o cliente quer.

    Como `equivalentes`, mas aceita tambem o nivel vizinho (o iPhone 17 e intermediario e o 17 Pro
    e topo). Ordem: a marca do pedido, o mesmo nivel, o nivel vizinho e, por fim, a ordem de
    `equivalentes`.
    """
    com_a_capacidade = (i for i in itens if i.capacidade == capacidade)
    return _mais_parecidos(pedido, com_a_capacidade, limite, niveis_de_distancia=1)


def _mais_parecidos(
    modelo_pedido: ModeloAparelho,
    itens: Iterable[ItemEstoque],
    limite: int,
    *,
    niveis_de_distancia: int,
) -> list[ItemEstoque]:
    faixa = faixa_do_modelo(modelo_pedido)
    if faixa is None:
        return []
    por_modelo: dict[ModeloAparelho, ItemEstoque] = {}
    niveis: dict[ModeloAparelho, int] = {}
    """Quantos niveis o modelo esta distante do pedido."""
    for i in itens:
        nivel = faixa_do_modelo(i.modelo)
        if not i.disponivel or i.modelo == modelo_pedido or nivel is None:
            continue
        if abs(nivel - faixa) > niveis_de_distancia:
            continue
        niveis[i.modelo] = abs(nivel - faixa)
        atual = por_modelo.get(i.modelo)
        if atual is None or i.quantidade > atual.quantidade:
            por_modelo[i.modelo] = i

    ano_pedido = ano_lancamento(modelo_pedido)

    marca_pedida = modelo_pedido.marca.casefold()

    def ordem(m: ModeloAparelho) -> tuple[bool, int, bool, int, Dinheiro, str]:
        ano = ano_lancamento(m)
        if ano is None:
            distancia = 0
        elif ano_pedido is None:
            distancia = -ano  # sem referencia: o mais novo primeiro
        else:
            distancia = abs(ano - ano_pedido)
        outra_marca = m.marca.casefold() != marca_pedida
        return (outra_marca, niveis[m], ano is None, distancia, por_modelo[m].preco_pix, m.nome)

    return [por_modelo[m] for m in sorted(por_modelo, key=ordem)[:limite]]
