"""Memoria da pessoa (spec 075): o que o cliente conta sobre si. Regras puras, sem IO.

A IA anota o fato com o trecho que o cliente escreveu; o codigo confere a prova
(`trecho_na_fala`), recusa assunto sensivel (`assunto_sensivel`) e controla os limites
(`anotar_fato`). Nenhum fato entra em decisao de negocio: so no bloco "Sobre o cliente".
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from app.domain.dinheiro import Dinheiro


class TipoFato(StrEnum):
    """A ordem aqui e a ordem das linhas do bloco "Sobre o cliente"."""

    PARA_QUEM = "para_quem"
    MOTIVO = "motivo"
    OCASIAO = "ocasiao"
    PREFERENCIA = "preferencia"


@dataclass(frozen=True, slots=True)
class FatoCliente:
    tipo: TipoFato
    texto: str
    """O trecho do cliente, so com os espacos normalizados (acento e caixa originais)."""


MAX_FATOS = 8
MAX_TEXTO = 120
_MIN_LETRAS = 3
POR_TIPO: dict[TipoFato, int] = {
    TipoFato.PARA_QUEM: 1,
    TipoFato.OCASIAO: 1,
    TipoFato.MOTIVO: 3,
    TipoFato.PREFERENCIA: 3,
}

_ROTULOS: dict[TipoFato, str] = {
    TipoFato.PARA_QUEM: "Para quem",
    TipoFato.MOTIVO: "Motivo",
    TipoFato.OCASIAO: "Ocasião",
    TipoFato.PREFERENCIA: "Preferência",
}


def _normalizar(texto: str) -> str:
    """Sem acento, sem caixa; pontuacao e espacos viram um espaco so."""
    decomposto = unicodedata.normalize("NFKD", texto.casefold())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[\W_]+", " ", sem_acento).split())


def trecho_na_fala(trecho: str, fala: str) -> bool:
    """O cliente escreveu o trecho nesta fala? Trecho com menos de 3 letras nao prova nada."""
    procurado = _normalizar(trecho)
    if sum(c.isalpha() for c in procurado) < _MIN_LETRAS:
        return False
    return procurado in _normalizar(fala)


# --- assunto sensivel ---------------------------------------------------------------------
# Os padroes leem o texto ja normalizado (sem acento, minusculo, sem pontuacao).

_PESSOA = (
    r"(?:pai|mae|paizinho|maezinha|avo|vo|vovo|filh[oa]|irma|irmao|marido|esposa|esposo|mulher"
    r"|namorad[oa]|noiv[oa]|companheir[oa]|ti[oa]|prim[oa]|sogr[oa]|net[oa]|amig[oa]|parente)s?"
)
# entre a pessoa e o verbo nao cabe outro sujeito ("meu pai me deu e ele morreu" fica de fora)
_ENTRE = r"(?: (?!(?:que|e|mas|ele|ela|porque|pq)\b)\w+){0,2}?"

# "o celular (da minha mae) morreu" e do aparelho, nao luto: sai do texto antes da conferencia
_APARELHO_MORREU = re.compile(
    r"\b(?:celular|aparelho|telefone|iphone|bateria|tela|galaxy|samsung|xiaomi|redmi|motorola|moto)"
    r"(?: (?!(?:que|e|mas|ele|ela|porque|pq)\b)\w+){0,5}? (?:morr(?:eu|endo|e|eram)|faleceu)\b"
)
# "saude da bateria" e do aparelho, nao da pessoa
_SAUDE_DA_BATERIA = re.compile(
    r"\bsaude (?:(?:da|de|do) )?(?:minha )?bateria\b|"
    r"\bbateria (?:(?:ta|esta|com|de|a) ){0,3}saude\b"
)

_SENSIVEL = tuple(
    re.compile(rf"\b(?:{padrao})\b")
    for padrao in (
        # saude, doenca, internacao e remedio
        r"saude|doen(?:te|tes|ca|cas)|adoec\w+|intern(?:ad[oa]|acao|ou|aram)|hospital\w*|uti"
        r"|remedios?|medicament\w+|cirurgia\w*|cancer|quimioterapia|radioterapia|diabet\w+"
        r"|depress\w+|ansiedade|autis\w+|alzheimer|parkinson|avc|infarto|gravid\w+|deficien\w+"
        r"|asma|bronquite|epilep\w+|hiv|aids|acamad[oa]|(?:em|fazendo|faz) tratamento",
        # desemprego, divida e falencia
        r"desemprego|desempregad[oa]|demitid[oa]|demissao|me mandaram embora"
        r"|perd(?:i|eu|emos|eram) (?:o |meu |seu |nosso )?(?:emprego|trabalho)"
        r"|dividas?|endividad[oa]|emprestimo"
        r"|nome (?:ta |esta )?(?:sujo|no spc|no serasa)|serasa|spc|negativad[oa]"
        r"|fal(?:encia|iu|ido|ida|indo)|sem (?:dinheiro|grana)"
        r"|apertad[oa] (?:de (?:grana|dinheiro)|financeiramente)|contas? atrasadas?",
        # separacao, divorcio, luto e morte de pessoa
        r"(?:me|nos) separ\w+|separacao|separamos|(?:estou|to|ta|estamos|sou) separad[oa]"
        rf"|separei d[oa] (?:(?:meu|minha) )?{_PESSOA}|divorci\w+|luto|velorio|enterro|obito"
        r"|viuv[oa]|falec\w+",
        rf"{_PESSOA}(?: que)?{_ENTRE} (?:morreu|morreram|morrendo(?! de)|se foi)",
        rf"(?:morreu|morreram|perdi|perdemos|morte d[aoe]) (?:(?:o|a|meu|minha|nosso|nossa) )?"
        rf"{_PESSOA}",
        # religiao
        r"igrejas?|religi\w+|evangelic[oa]s?|catolic[oa]s?|crente|espirita|umbanda|candomble"
        r"|pastor[a]?|padre|culto|missa|batismo|batizad[oa]|judeu|judia|muculman[oa]",
        # politica
        r"politic[oa]s?(?! de (?:troca|garantia|devolucao|privacidade|reembolso))|eleic\w+"
        r"|eleitor\w*|vereador[a]?|deputad[oa]|comicio|votar|voto|bolsonar\w+|lula|petista",
        # documentos
        r"cpf|rg|cnh|identidade|passaporte|documentos?",
    )
)


def assunto_sensivel(texto: str) -> bool:
    """Saude, dinheiro pessoal, crise na familia, religiao, politica ou documento? Nao se anota."""
    normal = _normalizar(texto)
    normal = _SAUDE_DA_BATERIA.sub(" ", _APARELHO_MORREU.sub(" ", normal))
    return any(p.search(normal) for p in _SENSIVEL)


# --- limites e linhas ---------------------------------------------------------------------


def anotar_fato(fatos: tuple[FatoCliente, ...], novo: FatoCliente) -> tuple[FatoCliente, ...]:
    """Os fatos com o novo: repetido nao duplica; no limite do tipo (1 para "para quem" e
    "ocasiao", 3 para os demais) sai o mais antigo do tipo; no total, o mais antigo."""
    texto = " ".join(novo.texto.split())[:MAX_TEXTO].rstrip()
    chave = _normalizar(texto)
    if not chave or any(f.tipo is novo.tipo and _normalizar(f.texto) == chave for f in fatos):
        return fatos
    do_tipo = [f for f in fatos if f.tipo is novo.tipo]
    sobram = max(len(do_tipo) - POR_TIPO[novo.tipo] + 1, 0)
    saem = do_tipo[:sobram]
    mantidos = [f for f in fatos if f not in saem]
    return tuple([*mantidos, FatoCliente(novo.tipo, texto)][-MAX_FATOS:])


def linhas_sobre_o_cliente(
    fatos: tuple[FatoCliente, ...], uso: str | None, orcamento_max: Dinheiro | None
) -> list[str]:
    """As linhas do bloco "Sobre o cliente": fatos por tipo, depois uso e orcamento da ficha."""
    linhas = [
        f"- {_ROTULOS[tipo]}: {fato.texto}"
        for tipo in TipoFato
        for fato in fatos
        if fato.tipo is tipo
    ]
    if uso is not None and uso.strip():
        linhas.append(f"- Uso: {' '.join(uso.split())}")
    if orcamento_max is not None:
        linhas.append(f"- Orçamento: até {orcamento_max}")
    return linhas
