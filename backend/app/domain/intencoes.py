"""Perguntas do cliente (por regras, sem LLM) e respostas de FAQ com os dados da loja.

`extrair_perguntas` le o que o cliente escreveu e devolve o que ele quer saber (horario de um dia,
endereco, garantia, entrega, brinde, desconto, preco, troca, nota fiscal, juros, debito, moeda,
pagamento misto). `responder_faq` monta a resposta dos tipos de FAQ com os dados do perfil da
loja; campo vazio devolve `None` (a IA diz que o vendedor confirma: nunca um texto de "nao
cadastrado"). Juros, debito e pagamento misto nao tem texto fixo: o valor sai do codigo pela
ferramenta `consultar_preco`. `resposta_cobre` diz se um texto ja traz a resposta do FAQ (para o
codigo acrescentar so o que faltou).

Funcoes puras: sem IO e sem importar nada do projeto (o perfil entra por `PerfilFaq`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from enum import StrEnum
from typing import Protocol

from app.domain.estoque import Condicao
from app.domain.horario_loja import GradeLoja, faixa_legivel, texto_do_horario


class TipoPergunta(StrEnum):
    HORARIO_DIA = "horario_dia"
    ENDERECO = "endereco"
    GARANTIA = "garantia"
    ENTREGA = "entrega"
    BRINDE = "brinde"
    DESCONTO = "desconto"
    PRECO = "preco"
    TROCA = "troca"
    VALOR_TROCA = "valor_troca"
    FOTO = "foto"
    NOTA_FISCAL = "nota_fiscal"
    JUROS = "juros"
    DEBITO = "debito"
    MOEDA = "moeda"
    PAGAMENTO_MISTO = "pagamento_misto"
    OUTRA = "outra"


FAQ: frozenset[TipoPergunta] = frozenset(
    {
        TipoPergunta.HORARIO_DIA,
        TipoPergunta.ENDERECO,
        TipoPergunta.GARANTIA,
        TipoPergunta.ENTREGA,
        TipoPergunta.NOTA_FISCAL,
        TipoPergunta.MOEDA,
    }
)
"""Tipos que o codigo responde com dados da loja."""


@dataclass(frozen=True, slots=True)
class Pergunta:
    tipo: TipoPergunta
    dia: str | None = None
    """So no `horario_dia`: `segunda`..`domingo` (sem acento), `hoje` ou `amanha`; None = geral."""
    trecho: str = ""
    """A frase do cliente de onde veio (para o rastro)."""


class PerfilFaq(Protocol):
    """O que o FAQ le do perfil da loja (o `PerfilLoja` da aplicacao atende)."""

    @property
    def endereco(self) -> str: ...
    @property
    def horarios(self) -> Mapping[str, str]: ...
    @property
    def horario_observacao(self) -> str: ...
    @property
    def garantia(self) -> str | None: ...
    @property
    def entrega_motoboy(self) -> bool: ...
    @property
    def entrega_observacao(self) -> str | None: ...
    @property
    def nota_fiscal(self) -> bool | None: ...
    @property
    def nota_fiscal_observacao(self) -> str | None: ...
    @property
    def garantia_novo(self) -> str | None: ...
    @property
    def garantia_seminovo(self) -> str | None: ...
    @property
    def moedas(self) -> Collection[str]:
        """Moedas aceitas alem do real (`dolar`, `guarani`, `peso`)."""
        ...


# --- texto -----------------------------------------------------------------------------------


def _normalizar(texto: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


_DIAS = ("segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo")
_NOME_DIA = {
    "segunda": "segunda",
    "terca": "terça",
    "quarta": "quarta",
    "quinta": "quinta",
    "sexta": "sexta",
    "sabado": "sábado",
    "domingo": "domingo",
}
_ARTIGO_DIA = {d: "Na" for d in _DIAS} | {"sabado": "No", "domingo": "No"}
_DIAS_TOKEN = "segunda|seg|terca|ter|quarta|qua|quinta|qui|sexta|sex|sabado|sab|domingo|dom"
_RE_FEIRA = re.compile(r"[- ]?feiras?")

# --- extracao --------------------------------------------------------------------------------

_RE_FRASE = re.compile(r"[^.?!\n;]+[?.!]?")
_RE_CUE = re.compile(
    r"\b(tem|tera|da (pra|para)|pode|posso|podem|aceita|aceitam|qual|quais|quanto|como|onde|"
    r"quando|que horas|a que horas|abre|abrem|funciona|funcionam|atende|atendem|faz|fazem|"
    r"consegue|conseguem|existe|vem com|inclui|incluso|me (passa|manda|envia|diz|fala|informa)|"
    r"manda|mande|mostra|mostre|envia|envie|quero ver|queria ver|"
    r"queria saber|gostaria de saber|quero saber|tem como)\b"
)
_RE_DIA = re.compile(r"\b(segunda|terca|quarta|quinta|sexta|sabado|domingo|hoje|amanha)\b")
_RE_CONTEXTO_DIA = re.compile(
    r"\b(busc\w*|retir\w*|peg\w*|pass\w*|ir|vou|visit\w*|abr\w*|abert\w*|funcion\w*|atend\w*|"
    r"fecha\w*|horario\w*|hora\w*)\b"
)
_RE_VIR_BUSCAR = re.compile(
    r"\b(busc\w*|retir\w*|pegar|pego|passar na loja|passo na loja|ir na loja|ir ai|vou ai)\b"
)
"""Plano de vir a loja num dia ("quero buscar no domingo"): mesmo sem "?", se a loja nao abre
nesse dia o cliente precisa saber; entao conta como pergunta do horario do dia."""
_RE_HORARIO_GERAL = re.compile(r"\b(horarios?|que horas|funcionamento|abre|abrem)\b")
_RE_TIPOS: tuple[tuple[TipoPergunta, re.Pattern[str]], ...] = (
    (
        TipoPergunta.ENDERECO,
        re.compile(
            r"\b(endereco|onde fica|onde voces (ficam|estao)|onde e a loja|localizacao|"
            r"como (eu )?(chego|chegar))\b"
        ),
    ),
    (TipoPergunta.GARANTIA, re.compile(r"\bgarantia\b")),
    (TipoPergunta.ENTREGA, re.compile(r"\b(entrega\w*|entregar|motoboy|delivery|frete)\b")),
    (
        TipoPergunta.BRINDE,
        re.compile(
            r"\b(brindes?|mimos?|cortesia)\b|"
            r"\b(capinha|pelicula|carregador|fone|acessorio\w*)\b.{0,20}"
            r"\b(de graca|gratis|junto|incluso|de brinde)\b"
        ),
    ),
    (
        TipoPergunta.DESCONTO,
        re.compile(
            r"\b(desconto\w*|abatimento|mais barato|baratinho|precinho|abaixa\w*|"
            r"baixa\w* (o )?(preco|valor)|ultimo preco|melhor preco|melhorar o preco|"
            r"faz por|faz (um )?preco)\b"
        ),
    ),
    (
        TipoPergunta.VALOR_TROCA,
        re.compile(
            r"\bquanto\b.{0,25}"
            r"\b(vale|valem|dao|pega|pagam|paga|cobre|aceitam?|da (no|na|em|pelo|pela))\b"
            r".{0,25}\b(meu|minha|usado)\b|"
            r"\b(meu|minha)\b.{0,25}\b(vale|valem)\b"
        ),
    ),
    (TipoPergunta.FOTO, re.compile(r"\b(fotos?|fotinhas?|imagens?)\b")),
    (
        TipoPergunta.PRECO,
        re.compile(
            r"\b(preco|valor|custa)\b|\bquanto (custa|fica|sai|e|esta|ta|vai ficar|ficaria|"
            r"pago|cobram|cobra|sairia|vale)\b"
        ),
    ),
    (
        TipoPergunta.TROCA,
        re.compile(r"\b(trocas?|trocar|trocando|dar de entrada)\b"),
    ),
    (
        TipoPergunta.NOTA_FISCAL,
        re.compile(r"\b(notas? fiscais|nota fiscal|nfe?|nf-e|cupom fiscal)\b|\bemit\w* notas?\b"),
    ),
    (
        TipoPergunta.JUROS,
        re.compile(
            r"\b(juros?|acrescimo|taxas? (do|no|de) (cartao|credito|parcel\w*|maquin\w*))\b"
        ),
    ),
    (TipoPergunta.DEBITO, re.compile(r"\bdebito\b")),
    (
        TipoPergunta.MOEDA,
        re.compile(
            r"\b(dolar|dolares|guaranis?|pesos|euros?|moeda estrangeira)\b|"
            r"\bpeso (argentino|chileno|uruguaio)\b"
        ),
    ),
    (
        TipoPergunta.PAGAMENTO_MISTO,
        re.compile(
            r"\bmetade\b.{0,25}\b(pix|cartao|credito|dinheiro)\b|"
            r"\bparte\b.{0,25}\b(pix|dinheiro)\b.{0,30}\bparte\b|"
            r"\b(entrada|sinal)\b.{0,20}\b(pix|dinheiro)\b.{0,35}\b(resto|restante|cartao|credito)\b|"
            r"\b(pix|dinheiro)\b.{0,25}\b(resto|restante)\b.{0,15}\b(cartao|credito|parcel\w*)\b|"
            r"\bdividir\b.{0,30}\b(pix|cartao|credito)\b"
        ),
    ),
)

_RE_TIPOS_POR_TIPO = dict(_RE_TIPOS)


def extrair_perguntas(texto: str) -> list[Pergunta]:
    """As perguntas do cliente no texto, na ordem em que aparecem e sem repeticao.

    So frase com jeito de pergunta conta (`?` ou palavra de pergunta): "nao tenho troca, compro
    hoje" nao e pergunta. Excecao: o plano de vir buscar num dia ("vou retirar no domingo") vira a
    pergunta do horario desse dia. Frase com `?` sem tipo conhecido vira `outra`.
    """
    achadas: list[Pergunta] = []
    vistas: set[tuple[TipoPergunta, str | None]] = set()

    def juntar(p: Pergunta) -> None:
        if (p.tipo, p.dia) not in vistas:
            vistas.add((p.tipo, p.dia))
            achadas.append(p)

    for frase in _RE_FRASE.findall(texto):
        trecho = frase.strip()
        n = _RE_FEIRA.sub("", _normalizar(frase))
        if not n:
            continue
        tem_interrogacao = "?" in frase
        if not (tem_interrogacao or _RE_CUE.search(n)):
            dia = _RE_DIA.search(n)
            if dia and _RE_VIR_BUSCAR.search(n):
                juntar(Pergunta(TipoPergunta.HORARIO_DIA, dia.group(1), trecho))
            continue
        ocorrencias: list[tuple[int, Pergunta]] = []
        dias = list(_RE_DIA.finditer(n))
        if dias and _RE_CONTEXTO_DIA.search(n):
            ocorrencias.extend(
                (m.start(), Pergunta(TipoPergunta.HORARIO_DIA, m.group(1), trecho)) for m in dias
            )
        elif m_geral := _RE_HORARIO_GERAL.search(n):
            ocorrencias.append((m_geral.start(), Pergunta(TipoPergunta.HORARIO_DIA, None, trecho)))
        desconto = False
        valor_troca = False
        forma = any(
            _RE_TIPOS_POR_TIPO[t].search(n)
            for t in (TipoPergunta.DEBITO, TipoPergunta.JUROS, TipoPergunta.PAGAMENTO_MISTO)
        )
        for tipo, padrao in _RE_TIPOS:
            if tipo is TipoPergunta.PRECO and (desconto or forma or valor_troca):
                continue
            if tipo is TipoPergunta.DESCONTO and _RE_TIPOS_POR_TIPO[TipoPergunta.DEBITO].search(n):
                continue  # "desconto no debito" e pergunta da regra do debito, nao negociacao
            if m := padrao.search(n):
                desconto = desconto or tipo is TipoPergunta.DESCONTO
                valor_troca = valor_troca or tipo is TipoPergunta.VALOR_TROCA
                ocorrencias.append((m.start(), Pergunta(tipo, None, trecho)))
        if not ocorrencias and tem_interrogacao and len(n.split()) >= 3:
            ocorrencias.append((0, Pergunta(TipoPergunta.OUTRA, None, trecho)))
        for _, p in sorted(ocorrencias, key=lambda o: o[0]):
            juntar(p)
    return achadas


# --- horarios --------------------------------------------------------------------------------

_RE_INTERVALO = re.compile(rf"\b({_DIAS_TOKEN})\b\s*(?:ate|a|ao|-|/)\s*\b({_DIAS_TOKEN})\b")
_RE_DIA_SOLTO = re.compile(rf"\b({_DIAS_TOKEN})\b")
_RE_TODOS = re.compile(r"\b(todos os dias|todo dia|diariamente)\b")
_RE_FECHADO = re.compile(r"^(fechad[oa]|nao (abre|abrimos|funciona|atende)|sem atendimento|folga)")


def _indice(token: str) -> int:
    return ("seg", "ter", "qua", "qui", "sex", "sab", "dom").index(token[:3])


def _dias_da_chave(chave: str) -> set[int]:
    n = _RE_FEIRA.sub("", _normalizar(chave))
    if _RE_TODOS.search(n):
        return set(range(7))
    dias: set[int] = set()
    for m in _RE_INTERVALO.finditer(n):
        ini, fim = _indice(m.group(1)), _indice(m.group(2))
        dias.update(range(ini, fim + 1) if ini <= fim else [*range(ini, 7), *range(0, fim + 1)])
    resto = _RE_INTERVALO.sub(" ", n)
    dias.update(_indice(m.group(1)) for m in _RE_DIA_SOLTO.finditer(resto))
    return dias


_FECHADO = object()


def _situacao(horarios: Mapping[str, str], dia: int) -> str | object | None:
    """A faixa do dia, `_FECHADO`, ou None quando nenhuma chave diz respeito a um dia."""
    entradas = [
        (dias, valor.strip())
        for chave, valor in horarios.items()
        if valor.strip() and (dias := _dias_da_chave(chave))
    ]
    if not entradas:
        return None
    for dias, valor in entradas:
        if dia in dias:
            return _FECHADO if _RE_FECHADO.search(_normalizar(valor)) else valor
    return _FECHADO


def _dia_da_semana(dia: str, hoje: date | None) -> tuple[int, str] | None:
    """(indice 0=segunda, rotulo) do dia citado; `hoje`/`amanha` precisam da data."""
    if dia in _DIAS:
        return _DIAS.index(dia), ""
    if hoje is None or dia not in ("hoje", "amanha"):
        return None
    alvo = hoje if dia == "hoje" else hoje + timedelta(days=1)
    nome = _NOME_DIA[_DIAS[alvo.weekday()]]
    return alvo.weekday(), f"{'Hoje' if dia == 'hoje' else 'Amanhã'} ({nome})"


# --- resposta --------------------------------------------------------------------------------


def _frase(texto: str) -> str:
    return texto.strip().rstrip(".!") + "."


def _responder_horario(pergunta: Pergunta, perfil: PerfilFaq, hoje: date | None) -> str | None:
    horarios = {k: v for k, v in perfil.horarios.items() if k.strip() and v.strip()}
    if not horarios:
        return None
    grade = GradeLoja.de_mapa(horarios)
    observacao = perfil.horario_observacao.strip()
    if pergunta.dia is None:
        if grade is not None:  # grade canonica: frase legivel + observacao (spec 053)
            return "Nosso horário: " + _frase(texto_do_horario(horarios, observacao))
        corpo = ", ".join(f"{k}: {v}" for k, v in horarios.items()) + "."
        return f"Nosso horário: {corpo}" + (f" {_frase(observacao)}" if observacao else "")
    achado = _dia_da_semana(pergunta.dia, hoje)
    if achado is None:
        return None
    indice, rotulo = achado
    situacao = _situacao(horarios, indice)
    if situacao is None:
        return None
    if not rotulo:
        dia = _DIAS[indice]
        rotulo = f"{_ARTIGO_DIA[dia]} {_NOME_DIA[dia]}"
    if situacao is _FECHADO:
        return f"{rotulo} a loja não abre."
    faixa = grade.dias[indice] if grade is not None else None
    legivel = faixa_legivel(faixa) if faixa is not None else situacao
    return f"{rotulo} nosso horário é {legivel}."


_NOME_MOEDA = {"dolar": "dólar", "guarani": "guarani", "peso": "peso"}


def _texto(valor: str | None) -> str:
    return (valor or "").strip()


def garantias_da_loja(
    *,
    garantia: str | None,
    garantia_novo: str | None,
    garantia_seminovo: str | None,
    condicao: Condicao | None = None,
) -> list[tuple[str, str]]:
    """`(rotulo, texto)` da garantia que vale: a do tipo; campo do tipo vazio usa o texto antigo
    (`garantia`, que vale para os dois). Sem tipo (`condicao` None), as duas, juntas se forem
    iguais. O rotulo e `Garantia`, `Garantia do novo` ou `Garantia do seminovo`."""
    antiga = _texto(garantia)
    proprios = {
        Condicao.NOVO: ("Garantia do novo", _texto(garantia_novo)),
        Condicao.SEMINOVO: ("Garantia do seminovo", _texto(garantia_seminovo)),
    }
    tipos = [condicao] if condicao is not None else [Condicao.NOVO, Condicao.SEMINOVO]
    itens: list[tuple[str, str, bool]] = []  # (rotulo do tipo, texto, e o texto antigo?)
    for tipo in tipos:
        rotulo, texto = proprios[tipo]
        if texto:
            itens.append((rotulo, texto, False))
        elif antiga:
            itens.append((rotulo, antiga, True))
    if not itens:
        return []
    if all(antigo for *_, antigo in itens):
        return [("Garantia", itens[0][1])]  # o texto antigo vale para todos
    return [(rotulo, texto) for rotulo, texto, _ in itens]


def _responder_garantia(perfil: PerfilFaq, condicao: Condicao | None) -> str | None:
    itens = garantias_da_loja(
        garantia=perfil.garantia,
        garantia_novo=perfil.garantia_novo,
        garantia_seminovo=perfil.garantia_seminovo,
        condicao=condicao,
    )
    if not itens:
        return None
    return " ".join(f"{rotulo}: {_frase(texto)}" for rotulo, texto in itens)


def _lista_de_moedas(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def _responder_moeda(perfil: PerfilFaq) -> str:
    extras = [_NOME_MOEDA.get(m, m) for m in perfil.moedas]
    if not extras:
        return "Aceitamos só real."
    return f"Aceitamos {_lista_de_moedas(['real', *extras])}; a cotação é a do dia, na loja."


def _responder_nota_fiscal(perfil: PerfilFaq) -> str | None:
    if perfil.nota_fiscal is None:
        return None
    base = "Sim, emitimos nota fiscal." if perfil.nota_fiscal else "Não emitimos nota fiscal."
    obs = _texto(perfil.nota_fiscal_observacao)
    return f"{base} {_frase(obs)}" if obs else base


def responder_faq(
    pergunta: Pergunta,
    perfil: PerfilFaq,
    *,
    hoje: date | None = None,
    condicao: Condicao | None = None,
) -> str | None:
    """A resposta com os dados da loja; None se o tipo nao tem FAQ ou o dado nao esta cadastrado.

    `condicao`: novo ou seminovo do aparelho da conversa (None = ainda nao se sabe). So muda a
    garantia, que pode ser diferente por tipo.
    """
    match pergunta.tipo:
        case TipoPergunta.HORARIO_DIA:
            return _responder_horario(pergunta, perfil, hoje)
        case TipoPergunta.ENDERECO:
            return f"Nosso endereço: {_frase(perfil.endereco)}" if perfil.endereco.strip() else None
        case TipoPergunta.GARANTIA:
            return _responder_garantia(perfil, condicao)
        case TipoPergunta.NOTA_FISCAL:
            return _responder_nota_fiscal(perfil)
        case TipoPergunta.MOEDA:
            return _responder_moeda(perfil)
        case TipoPergunta.ENTREGA:
            if not perfil.entrega_motoboy:
                return "Não fazemos entrega: a retirada é na loja."
            obs = (perfil.entrega_observacao or "").strip().rstrip(".")
            return (
                f"Fazemos entrega por motoboy ({obs})." if obs else "Fazemos entrega por motoboy."
            )
        case _:
            return None


# --- cobertura -------------------------------------------------------------------------------

_RE_HORA = re.compile(r"(\d{1,2})(?::\d{2}|\s*h)")
_RE_DISSE_FECHADO = re.compile(
    r"\b(nao abre\w*|fechad[oa]s?|fechamos|fecha|sem atendimento|nao funcion\w+|nao atend\w+)\b"
)
_RE_ENTREGA_SIM = re.compile(r"\b(motoboy|entreg\w+|delivery)\b")
_RE_ENTREGA_NAO = re.compile(
    r"\b(nao (fazemos|temos|realizamos|entregamos|fazem)|sem entrega|retirada|retirar|"
    r"buscar na loja|na loja)\b"
)
_RE_NEGA_ENTREGA = re.compile(r"\bnao (fazemos entrega|entreg\w+)")


def _horas(texto: str) -> set[int]:
    return {int(h) for h in _RE_HORA.findall(texto)}


def _palavras(texto: str) -> set[str]:
    return set(re.findall(r"\d+|[a-z]{3,}", texto))


def _cobre_horario(pergunta: Pergunta, perfil: PerfilFaq, n: str, hoje: date | None) -> bool:
    if pergunta.dia is None:
        faixas = _horas(" ".join(_normalizar(v) for v in perfil.horarios.values()))
        return bool(faixas & _horas(n))
    achado = _dia_da_semana(pergunta.dia, hoje)
    if achado is None:
        return False
    indice, _ = achado
    citou = _DIAS[indice] in n or (pergunta.dia in ("hoje", "amanha") and pergunta.dia in n)
    if not citou:
        return False
    situacao = _situacao(perfil.horarios, indice)
    if situacao is _FECHADO:
        return bool(_RE_DISSE_FECHADO.search(n))
    if isinstance(situacao, str):
        horas = _horas(_normalizar(situacao))
        return horas <= _horas(n) if horas else True
    return False


_RE_ROTULO_GARANTIA = re.compile(r"garantia( do (novo|seminovo))?:")
_RE_NOTA = re.compile(r"\bnotas?\b|\bnf\b|\bnfe\b")
_RE_NEGA_NOTA = re.compile(
    r"\bnao (emit\w+|tem\w*|fazemos|damos|trabalh\w+)\b|\bsem nota\b|\bnao (e|eh) possivel\b"
)
_RE_SO_REAL = re.compile(r"\b(so|somente|apenas)\b.{0,20}\breal\b|\bnao aceit\w+\b")
_PALAVRAS_MOEDA = {"dolar": "dolar", "guarani": "guarani", "peso": "peso"}


def resposta_cobre(
    pergunta: Pergunta,
    perfil: PerfilFaq,
    texto: str,
    *,
    hoje: date | None = None,
    condicao: Condicao | None = None,
) -> bool:
    """O `texto` ja traz a resposta do FAQ (os fatos da loja, ditos do jeito do modelo)?"""
    faq = responder_faq(pergunta, perfil, hoje=hoje, condicao=condicao)
    if faq is None:
        return False
    n = _RE_FEIRA.sub("", _normalizar(texto))
    match pergunta.tipo:
        case TipoPergunta.HORARIO_DIA:
            return _cobre_horario(pergunta, perfil, n, hoje)
        case TipoPergunta.ENDERECO:
            rua = _normalizar(perfil.endereco.split(",")[0])
            return bool(rua) and rua in n
        case TipoPergunta.GARANTIA:
            alvo = _palavras(_RE_ROTULO_GARANTIA.sub(" ", _normalizar(faq))) - {"garantia"}
            dito = _palavras(n)
            numeros = {p for p in alvo if p.isdigit()}
            return bool(alvo) and numeros <= dito and len(alvo & dito) * 2 >= len(alvo)
        case TipoPergunta.NOTA_FISCAL:
            if not _RE_NOTA.search(n):
                return False
            nega = bool(_RE_NEGA_NOTA.search(n))
            return nega is (perfil.nota_fiscal is False)
        case TipoPergunta.MOEDA:
            if not perfil.moedas:
                return bool(_RE_SO_REAL.search(n))
            return all(_PALAVRAS_MOEDA.get(m, m) in _palavras(n) for m in perfil.moedas)
        case TipoPergunta.ENTREGA:
            if perfil.entrega_motoboy:
                return bool(_RE_ENTREGA_SIM.search(n)) and not _RE_NEGA_ENTREGA.search(n)
            return bool(_RE_ENTREGA_NAO.search(n))
        case _:
            return False


# --- visita a loja (spec 073, EQ-560) --------------------------------------------------------

_RE_OLHADA = re.compile(r"\bolhad(?:a|inha)\b")
_RE_SO_NA_TELA = re.compile(r"\b(fotos?|videos?|imagens?|catalogo|site|instagram|lista)\b")
_RE_PEDE_A_LOJA = re.compile(
    r"\bolhad(?:a|inha) (?:(?:ai|la|na loja|pra mim) )*"
    r"(?:se\b|n[oa]s? (?:preco|valor|estoque|sistema)\b)"
)
"""A "olhada" que se pede a loja ("da uma olhada ai se tem", "uma olhada no preco")."""
_RE_PASSADA_LA = re.compile(r"\bpassad(?:a|inha) (?:ai|la|na loja)\b")
_RE_VER = re.compile(r"\b(ver|olhar|conhecer|examinar)\b")
_RE_EM_PESSOA = re.compile(r"\b(pessoalmente|de perto|ao vivo|na loja)\b")
_RE_IR_LA = re.compile(
    r"\b(vou|vamos|ir|passar|passo|chegar)\s+(?:ate\s+)?(?:ai|la|na loja|a loja)\b"
)
_VERBO_FECHAR = r"(?:fechar|fecho|comprar|compro|resolver|acertar)"
_EM_PRESENCA = r"(?:na loja|pessoalmente)"
_ENTRE_IDA_E_FECHAR = (
    r"(?:hoje|hj|amanha|segunda|terca|quarta|quinta|sexta|sabado|domingo|de manha|de tarde|a tarde|"
    r"de noite|a noite|as \d{1,2} ?h?|mesmo|so|ja|logo|e|pra|para)"
)
_RE_FECHAR_LA = re.compile(
    # "fechar (a compra / o 15 / ai) na loja", na mesma oracao e sem "sem", "ou" ou "pelo" no meio
    rf"\b{_VERBO_FECHAR}\b(?:(?!\b(?:sem|nao|ou|pelo|pela)\b)[^,.;!?]){{0,30}}?\b{_EM_PRESENCA}\b"
    # "na loja eu fecho"
    rf"|\b{_EM_PRESENCA} (?:(?:eu|a gente|mesmo|ja|vou) )*{_VERBO_FECHAR}\b"
    # "vou ai amanha pra fechar": o "ai"/"la" so conta preso a ida, nunca solto
    rf"|\b(?:vou|vamos|ir|passar|passo|chegar) (?:ate )?(?:ai|la) "
    rf"(?:{_ENTRE_IDA_E_FECHAR} )*{_VERBO_FECHAR}\b"
)
"""Fechar ou comprar so e visita com o lugar ou a presenca ligados ao verbo (revisao 1 do PR #511):
"ai sim, quero comprar" e "da pra fechar ai por 5 mil?" sao compra pela conversa."""
_RE_PREFERE_PESSOAL = re.compile(
    r"\b(prefiro|preferia|prefere|melhor|queria|quero|gostaria|gosto)\b.{0,25}\bpessoalmente\b"
)
_RE_POSSO_IR = re.compile(
    r"\b(posso|consigo|da pra|queria|quero|gostaria|preciso|pra eu|para eu|vou)\b.{0,15}"
    r"\b(ir|passar)\b.{0,12}\b(ai|la|na loja|ate a loja)\b"
)
_RE_RETIRADA = re.compile(r"\b(retirar|retirada|retiro|buscar|busco|pegar|pego|entrega|receber)\b")
# "nao vou poder ir", "nao consigo passar", "nao da pra ver": a negacao vale so para a oracao dela
_RE_NEGA_IDA = re.compile(
    r"\bnao (?:(?:vou|vamos|vai|posso|podemos|consigo|conseguimos|poderei|conseguirei|irei|quero|"
    r"tenho como|da) )?(?:(?:mais|poder|conseguir|dar|pra|para|eu) ){0,3}"
    r"(?:ir|passar|ver|olhar|aparecer|dar uma olhad\w+)\b"
)
_RE_ORACAO = re.compile(r"[,.;!?]|\bmas\b|\bporem\b")


def quer_ver_na_loja(fala: str) -> bool:
    """O cliente quer ver o aparelho pessoalmente ou fechar na loja ("dar uma olhada nele
    pessoalmente", "posso ir ai ver", "prefiro fechar na loja")?

    Nao pega a pergunta de horario ("que horas abre?", que e FAQ) nem a retirada do pedido ("vou
    ai retirar"): ir a loja sem intencao de ver ou fechar nao e visita. A oracao que nega a ida
    ("nao vou poder ir ai") nao conta. Por regras, sem LLM.
    """
    n = _normalizar(fala)
    oracoes = _RE_ORACAO.split(n)
    afirmadas = [o for o in oracoes if not _RE_NEGA_IDA.search(o)]
    if len(afirmadas) < len(oracoes):
        n = " ".join(afirmadas).strip()
    if not n:
        return False
    # "dar uma olhada" sozinho nao e visita ("vou dar uma olhada e te falo"): so com a ida ou o
    # "pessoalmente"; sem eles a fala ainda passa pelas outras regras (EQ-559)
    if _RE_OLHADA.search(n):
        if _RE_IR_LA.search(n) or _RE_PASSADA_LA.search(n):
            return True
        so_de_longe = _RE_SO_NA_TELA.search(n) or _RE_PEDE_A_LOJA.search(n)
        if _RE_EM_PESSOA.search(n) and so_de_longe is None:
            return True
    if _RE_VER.search(n) and (_RE_EM_PESSOA.search(n) or _RE_IR_LA.search(n)):
        return True
    if _RE_FECHAR_LA.search(n) and not _RE_RETIRADA.search(n):
        return True
    if _RE_PREFERE_PESSOAL.search(n):
        return True
    return _RE_POSSO_IR.search(n) is not None and _RE_RETIRADA.search(n) is None
