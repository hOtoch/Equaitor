"""O vocabulario unico de "sim" (spec 076, EQ-600), valendo igual nas quatro regras.

Caso real de 2026-12-22 (simulador): a IA perguntou "Essa capacidade serve para o presente?", o
cliente respondeu "serve" e o turno trouxe a nota "nao respondeu a pergunta da capacidade": eram
quatro listas de "sim" que discordavam.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.application.agente.aceite import parece_aceite
from app.domain.aceite import GrupoAceite, afirmacao_curta, grupos_do_aceite
from app.domain.escolha import Escolheu, Oferecido, ler_escolha
from app.domain.estoque import Condicao
from app.domain.evidencia import afirma_troca
from app.domain.repeticao import AssuntoPergunta, respondeu

D, G, E = GrupoAceite.DIRETO, GrupoAceite.GIRIA, GrupoAceite.ELOGIO

OFERECIDO = Oferecido("S1", "iPhone 16", 256, Condicao.NOVO, "Preto", Decimal("5984.05"), 1)

# a tabela da regra 1 do PRD 076, por grupo
TABELA: dict[GrupoAceite, tuple[str, ...]] = {
    D: (
        "sim", "ok", "beleza", "pode ser", "isso", "claro", "certo", "tenho",
        "serve", "fechado", "fechou", "tá bom", "tá ótimo", "perfeito", "com certeza", "pode sim",
        "dá sim", "combinado", "positivo", "essa mesma", "esse mesmo", "quero", "quero sim",
        "vou querer", "por mim tudo bem", "👍",
    ),
    G: (
        "ss", "simm", "blz", "uhum", "aham", "bora", "demorou", "de boa", "tranquilo", "suave",
        "show", "tmj",
    ),
    E: ("top", "legal", "massa", "ótimo", "maravilha", "adorei"),
}  # fmt: skip

# grafia: sem acento, letra repetida, emoji com tom de pele, enchimento em volta
VARIANTES: tuple[tuple[str, GrupoAceite], ...] = (
    ("Sim!", D),
    ("SIM", D),
    ("sím", D),
    ("simmm", G),
    ("siim", D),
    ("okay", D),
    ("okk", D),
    ("ta bom", D),
    ("esta bom", D),
    ("ta otimo", D),
    ("da sim", D),
    ("Então tá bom, obrigado", D),
    ("serve sim", D),
    ("atende", D),
    ("atende sim", D),
    ("pra mim serve", D),
    ("fechado então", D),
    ("fechado, por favor", D),
    ("ok, obrigada!", D),
    ("👍🏽", D),
    ("✅", D),
    ("👌👌", D),
    ("blzz", G),
    ("blz pfv", G),
    ("uhuum", G),
    ("showww", G),
    ("topp", E),
    ("ótima", E),
    ("show, adorei", E),
)

CASOS = [(fala, grupo) for grupo, falas in TABELA.items() for fala in falas] + list(VARIANTES)


@pytest.mark.parametrize(("fala", "grupo"), CASOS)
def test_todas_as_regras_concordam(fala: str, grupo: GrupoAceite) -> None:
    assert grupo in grupos_do_aceite(fala)
    assert afirmacao_curta(fala)
    for assunto in AssuntoPergunta:
        assert respondeu(assunto, [fala]), assunto
    assert ler_escolha(fala, [OFERECIDO]) == Escolheu(OFERECIDO)
    assert parece_aceite(fala)
    if grupo is not E:
        assert afirma_troca(fala, perguntou=True)


@pytest.mark.parametrize("fala", TABELA[E] + ("topp", "massa, obrigado", "então ótimo"))
def test_elogio_nao_afirma_troca(fala: str) -> None:
    assert grupos_do_aceite(fala) == {E}
    assert afirmacao_curta(fala)
    assert not afirmacao_curta(fala, com_elogio=False)
    assert not afirma_troca(fala, perguntou=True)


def test_elogio_junto_de_um_sim_afirma_a_troca() -> None:
    assert grupos_do_aceite("top, sim") == {D, E}
    assert afirmacao_curta("top, sim", com_elogio=False)
    assert afirma_troca("top, sim", perguntou=True)


@pytest.mark.parametrize(
    "fala",
    [
        "serve?",
        "não serve",
        "atende?",
        "não atende",
        "serve, mas queria outro",
        "top, tem outro?",
        "quero desconto",
    ],
)
def test_nao_e_afirmacao(fala: str) -> None:
    assert grupos_do_aceite(fala) == frozenset()
    assert not afirmacao_curta(fala)
    assert not parece_aceite(fala)


@pytest.mark.parametrize(
    "fala",
    [
        "", "   ", "oi", "por favor", "obrigado", "então", "pra mim", "sim 👎", "nem top",
        "legal o preço", "sim, e quero o azul", "isso não", "top demais, abaixa um pouco",
        "fechado em 12x", "mass", "iss",
    ],
)  # fmt: skip
def test_fala_com_outra_coisa_nao_e_afirmacao_curta(fala: str) -> None:
    assert grupos_do_aceite(fala) == frozenset()
    assert not afirmacao_curta(fala)
