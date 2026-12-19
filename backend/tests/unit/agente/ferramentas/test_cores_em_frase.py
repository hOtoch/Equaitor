"""Duas cores numa frase, tres ou mais em lista (spec 063, EQ-489; spec 065, EQ-504).

Conversas modelo do dono (2026-12-17): com duas opcoes o vendedor fala numa frase ("Tem nas cores
preto e branco"), nao em lista. Desde a spec 065 quem escreve e a IA: o resultado do
`consultar_estoque` traz so as cores (e a bateria por cor, quando pedida) e a instrucao manda a
frase com duas opcoes e a lista com tres ou mais.
"""

from __future__ import annotations

from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta, estoque
from app.domain.estoque import Condicao
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO
MODELO = "iPhone 17 Pro"


async def _estoque(
    itens: list[Any], fala: str = "quais cores?", entrada: dict[str, Any] | None = None
) -> ResultadoFerramenta:
    amb = na_rodada(await criar_ambiente(itens), "rodada-1", fala)
    base = {"modelo": itens[0].modelo.nome, "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **(entrada or {})}, VAZIO)
    assert not r.erro, r.conteudo
    return r


# --- consultar_estoque -------------------------------------------------------------------------


def _cores(r: ResultadoFerramenta) -> list[str]:
    return [x["cor"] for x in r.conteudo["cores"]]


async def test_duas_cores_a_instrucao_pede_a_frase() -> None:
    r = await _estoque(
        [
            item("A", MODELO, 256, "Black Titanium", 9000, qtd=3),
            item("B", MODELO, 256, "White Titanium", 9000, qtd=2),
        ]
    )
    assert r.conteudo["etapa"] == "cores"
    assert "texto_pronto" not in r.conteudo
    assert _cores(r) == ["Black Titanium", "White Titanium"]
    assert "Com duas opções, diga as duas juntas, em frase corrida" in r.conteudo["instrucao"]


async def test_duas_cores_comuns_vem_em_portugues() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800),
        ]
    )
    assert _cores(r) == ["preto", "branco"]


async def test_tres_cores_ou_mais_a_instrucao_pede_a_lista_em_topicos() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800, qtd=4),
            item("C", "iPhone 16", 128, "Pink", 4800, qtd=3),
        ]
    )
    assert _cores(r) == ["preto", "branco", "rosa"]
    assert "texto_pronto" not in r.conteudo
    assert "três ou mais, escreva a lista em tópicos, uma por linha" in r.conteudo["instrucao"]


async def test_cor_pedida_inexistente_vem_em_nao_tem_com_duas_outras() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800),
        ],
        entrada={"cor": "rosa"},
    )
    assert r.conteudo["nao_tem"] == ["rosa"]
    assert _cores(r) == ["preto", "branco"]


async def test_cor_pedida_inexistente_vem_em_nao_tem_com_tres_outras() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800, qtd=4),
            item("C", "iPhone 16", 128, "Blue", 4800, qtd=3),
        ],
        entrada={"cor": "rosa"},
    )
    assert r.conteudo["nao_tem"] == ["rosa"]
    assert _cores(r) == ["preto", "branco", "azul"]


async def test_so_seminovo_com_duas_cores_traz_a_condicao_unica() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
            item("B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=92),
        ],
        entrada={"capacidade": "128GB"},
    )
    assert r.conteudo["condicao_unica"] == "seminovo"
    assert _cores(r) == ["preto", "rosa"]
    assert "só tem o seminovo" in r.conteudo["instrucao"]


def test_etapa_so_seminovo_com_duas_cores_e_cor_inexistente() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        item("B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=92),
    ]
    etapa = estoque._etapa_cores(
        itens, Capacidade(128), nao_tem=["verde"], condicao_unica=Condicao.SEMINOVO
    )
    assert "texto_pronto" not in etapa
    assert etapa["nao_tem"] == ["verde"]
    assert etapa["condicao_unica"] == "seminovo"
    assert [x["cor"] for x in etapa["cores"]] == ["preto", "rosa"]


async def test_duas_cores_com_a_bateria_pedida_trazem_a_bateria_por_cor() -> None:
    itens = [
        item("N-A", "iPhone 15", 128, "Black", 4200, qtd=2),
        item("N-B", "iPhone 15", 128, "Pink", 4200, qtd=2),
        item("S-A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        item("S-B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=88),
    ]
    r = await _estoque(
        itens,
        fala="o seminovo tem quanto de bateria?",
        entrada={"capacidade": "128GB", "condicao": "seminovo", "ver_bateria": True},
    )
    por_cor = {b["cor"]: b["baterias"] for b in r.conteudo["baterias_por_cor"]}
    assert por_cor == {"Preto": [90], "Rosa": [88]}
    assert "texto_pronto" not in r.conteudo
    assert "uma linha por cor, mesmo com duas cores" in r.conteudo["instrucao"]


# --- consultar_preco (pedir a cor) -------------------------------------------------------------

PRECO = [
    item("IP14-PRETO", "iPhone 14", 128, "Preto", 5499, 3),
    item("IP14-BRANCO", "iPhone 14", 128, "Branco", 5299, 2),
]
ENTRADA_PRECO = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}


def _estado_preco(cor: str | None = None, **campos: Any) -> EstadoAtendimento:
    from datetime import date

    ficha = EstadoAtendimento().ficha.com(data_prevista_compra=date(2026, 12, 12))
    ficha = ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 14"),
        capacidade=Capacidade(128),
        condicao=Condicao.NOVO,
        cor=cor,
        sem_preferencia=frozenset[CampoPreferencia](),
    )
    return EstadoAtendimento(ficha=ficha, **campos)


async def _preco(itens: list[Any], estado: EstadoAtendimento) -> ResultadoFerramenta:
    amb: Ambiente = await criar_ambiente(itens)
    r = await amb.rodar("consultar_preco", ENTRADA_PRECO, estado)
    assert r.conteudo["status"] == "pedir_cor", r.conteudo
    return r


async def test_preco_pede_a_cor_com_duas_cores_em_frase() -> None:
    r = await _preco(PRECO, _estado_preco())
    texto = r.conteudo["frase_reserva"]
    assert texto.startswith("Tem nas cores Preto e Branco.")
    assert "O valor muda conforme a cor" in texto
    assert "- Preto" not in texto
    assert "R$" not in texto


async def test_preco_cor_inexistente_com_duas_outras_em_frase() -> None:
    r = await _preco(PRECO, _estado_preco(cor="rosa"))
    texto = r.conteudo["frase_reserva"]
    assert texto.startswith("Não temos rosa nessa versão, mas temos nas cores Preto e Branco.")
    assert "O valor muda conforme a cor" in texto
    assert "- Preto" not in texto


async def test_preco_com_tres_cores_continua_em_lista() -> None:
    itens = [*PRECO, item("IP14-ROSA", "iPhone 14", 128, "Rosa", 5199, 1)]
    r = await _preco(itens, _estado_preco())
    assert "- Preto\n- Branco\n- Rosa" in r.conteudo["frase_reserva"]
    assert "Tem nas cores" not in r.conteudo["frase_reserva"]


async def test_preco_na_insistencia_com_duas_cores_tambem_em_frase() -> None:
    r1 = await _preco(PRECO, _estado_preco())
    amb = await criar_ambiente(PRECO)
    r2 = await amb.rodar("consultar_preco", ENTRADA_PRECO, r1.estado)
    assert r2.conteudo["insistencia"] is True
    assert "Tem nas cores Preto e Branco." in r2.conteudo["frase_reserva"]
    assert "- Preto" not in r2.conteudo["frase_reserva"]
