"""consultar_estoque so com dados (spec 065, EQ-504): cores e condicoes sem `texto_pronto`.

PRD 065: com duas opcoes a IA fala numa frase; com tres ou mais, ela mesma escreve a lista em
topicos. O codigo so manda as opcoes, o modelo, a bateria por cor (quando pedida) e os fatos
(cor pedida que nao existe, so o seminovo, cor unica). As meias-frases `outras` e `assumida`
tambem viram dado (`outras_opcoes`, `assumida` estruturada).
"""

from __future__ import annotations

import json
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta, estoque
from app.domain.estoque import Condicao
from app.domain.valores import Capacidade
from tests.unit.application.agente.apoio_ferramentas import (
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO


async def _estoque(
    itens: list[Any],
    fala: str = "quais cores?",
    entrada: dict[str, Any] | None = None,
    estado: EstadoAtendimento = VAZIO,
) -> ResultadoFerramenta:
    amb = na_rodada(await criar_ambiente(itens), "rodada-1", fala)
    base = {"modelo": itens[0].modelo.nome, "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **(entrada or {})}, estado)
    assert not r.erro, r.conteudo
    return r


def _sem_frase_pronta(conteudo: dict[str, Any]) -> None:
    assert "texto_pronto" not in conteudo
    assert "frase_reserva" not in conteudo  # sem valor em reais: nao ha o que reservar
    assert "texto_pronto" not in json.dumps(conteudo, ensure_ascii=False)


def _pede_frase_ou_lista(instrucao: str) -> None:
    assert "duas" in instrucao and "frase" in instrucao
    assert "três ou mais" in instrucao and "uma por linha" in instrucao
    assert "pergunta" in instrucao


# --- cores -------------------------------------------------------------------------------------


async def test_cores_trazem_modelo_e_cores_sem_texto_pronto() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800, qtd=4),
            item("C", "iPhone 16", 128, "Pink", 4800, qtd=3),
        ]
    )
    c = r.conteudo
    assert c["etapa"] == "cores"
    _sem_frase_pronta(c)
    assert c["modelo"] == "iPhone 16"
    assert c["capacidade"] == "128GB"
    assert c["cores"] == [
        {"cor": "preto", "condicao": "novo", "unidades": 5},
        {"cor": "branco", "condicao": "novo", "unidades": 4},
        {"cor": "rosa", "condicao": "novo", "unidades": 3},
    ]
    _pede_frase_ou_lista(c["instrucao"])
    assert "nao_tem" not in c
    assert c["condicao_unica"] == "novo"  # so ha novo: nao se diz


async def test_duas_cores_tambem_sem_texto_pronto_e_a_instrucao_pede_a_frase() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800),
        ]
    )
    c = r.conteudo
    _sem_frase_pronta(c)
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco"]
    _pede_frase_ou_lista(c["instrucao"])


async def test_cor_pedida_inexistente_vem_em_nao_tem_com_as_que_existem() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800),
        ],
        entrada={"cor": "rosa"},
    )
    c = r.conteudo
    _sem_frase_pronta(c)
    assert c["nao_tem"] == ["rosa"]
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco"]
    assert "nao_tem" in c["instrucao"] and "não tem" in c["instrucao"]


async def test_duas_cores_pedidas_inexistentes_vem_as_duas_em_nao_tem() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
            item("B", "iPhone 16", 128, "White", 4800),
        ],
        entrada={"cores": ["rosa", "azul"]},
    )
    assert r.conteudo["nao_tem"] == ["rosa", "azul"]
    _sem_frase_pronta(r.conteudo)


async def test_so_seminovo_na_capacidade_vem_como_dado_e_a_instrucao_manda_dizer() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
            item("B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=92),
        ],
        entrada={"capacidade": "128GB"},
    )
    c = r.conteudo
    _sem_frase_pronta(c)
    assert c["condicao_unica"] == "seminovo"
    assert "só tem o seminovo" in c["instrucao"]
    assert {x["condicao"] for x in c["cores"]} == {"seminovo"}


def test_etapa_cores_aceita_nao_tem_e_condicao_unica_como_dado() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        item("B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=92),
    ]
    etapa = estoque._etapa_cores(
        itens, Capacidade(128), nao_tem=["verde"], condicao_unica=Condicao.SEMINOVO
    )
    assert etapa["nao_tem"] == ["verde"]
    assert etapa["condicao_unica"] == "seminovo"
    assert etapa["modelo"] == "iPhone 15"
    assert "texto_pronto" not in etapa


async def test_cores_com_a_bateria_pedida_trazem_a_bateria_de_cada_cor() -> None:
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
    c = r.conteudo
    _sem_frase_pronta(c)
    por_cor = {b["cor"]: b["baterias"] for b in c["baterias_por_cor"]}
    assert por_cor == {"Preto": [90], "Rosa": [88]}
    assert "uma linha por cor" in c["instrucao"]


async def test_bateria_pedida_sem_nenhum_dado_vem_como_confirmada_na_loja() -> None:
    itens = [
        item("N-A", "iPhone 15", 128, "Black", 4200, qtd=2),
        item("N-B", "iPhone 15", 128, "Pink", 4200, qtd=2),
        item("S-A", "iPhone 15", 128, "Black", 3500, condicao=SEMI),
        item("S-B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI),
    ]
    r = await _estoque(
        itens,
        fala="o seminovo tem quanto de bateria?",
        entrada={"capacidade": "128GB", "condicao": "seminovo", "ver_bateria": True},
    )
    c = r.conteudo
    _sem_frase_pronta(c)
    assert c["bateria_confirmada_na_loja"] is True
    assert all(b["baterias"] == [] for b in c["baterias_por_cor"])
    assert "vendedor confirma" in c["instrucao_bateria"]


# --- condicoes ---------------------------------------------------------------------------------


async def test_condicoes_trazem_modelo_capacidade_e_unidades_sem_texto_pronto() -> None:
    r = await _estoque(
        [
            item("N-A", "iPhone 15", 128, "Black", 4200, qtd=2),
            item("N-B", "iPhone 15", 128, "Pink", 4200, qtd=3),
            item("S-A", "iPhone 15", 128, "Black", 3500, qtd=1, condicao=SEMI, bateria=90),
        ],
        entrada={"capacidade": "128GB"},
    )
    c = r.conteudo
    assert c["etapa"] == "condicoes"
    _sem_frase_pronta(c)
    assert c["modelo"] == "iPhone 15"
    assert c["capacidade"] == "128GB"
    assert c["condicoes"] == [
        {"condicao": "novo", "unidades": 5},
        {"condicao": "seminovo", "unidades": 1},
    ]
    assert "cor_unica" not in c  # duas cores: nenhuma cor para citar
    assert "frase" in c["instrucao"]


async def test_condicoes_de_uma_cor_so_trazem_a_cor_unica() -> None:
    r = await _estoque(
        [
            item("N", "iPhone 15", 256, "Pink", 4200, qtd=2),
            item("S", "iPhone 15", 256, "Pink", 3500, qtd=1, condicao=SEMI, bateria=90),
        ],
        entrada={"capacidade": "256GB"},
    )
    c = r.conteudo
    assert c["etapa"] == "condicoes"
    _sem_frase_pronta(c)
    assert c["cor_unica"] == "rosa"


async def test_condicoes_com_a_bateria_pedida_trazem_a_bateria_por_cor() -> None:
    r = await _estoque(
        [
            item("N-A", "iPhone 15", 128, "Black", 4200, qtd=2),
            item("N-B", "iPhone 15", 128, "Pink", 4200, qtd=2),
            item("S-A", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
            item("S-B", "iPhone 15", 128, "Pink", 3500, condicao=SEMI, bateria=88),
        ],
        fala="quanto de bateria tem o seminovo?",
        entrada={"capacidade": "128GB", "ver_bateria": True},
    )
    c = r.conteudo
    assert c["etapa"] == "condicoes"
    _sem_frase_pronta(c)
    por_cor = {b["cor"]: b["baterias"] for b in c["baterias_por_cor"]}
    assert por_cor == {"Preto": [90], "Rosa": [88]}


# --- as meias-frases `outras` e `assumida` viram dado -------------------------------------------


async def test_opcoes_alem_de_tres_vao_em_outras_opcoes_estruturadas() -> None:
    itens = [
        item("N", "iPhone 15", 128, "Black", 4200, qtd=2),
        item("S1", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        item("S2", "iPhone 15", 128, "Black", 3400, condicao=SEMI, bateria=85),
        item("S3", "iPhone 15", 128, "Black", 3300, condicao=SEMI, bateria=80),
        item("S4", "iPhone 15", 128, "Black", 3200, condicao=SEMI, bateria=75),
    ]
    r = await _estoque(
        itens,
        entrada={"capacidade": "128GB", "cor": "preto", "condicao": "seminovo"},
    )
    c = r.conteudo
    assert "outras" not in c
    assert len(c["opcoes"]) == 3
    assert c["outras_opcoes"] == [{"condicao": "seminovo", "bateria_pct": 75}]


async def test_condicao_assumida_vem_estruturada() -> None:
    r = await _estoque(
        [
            item("N", "iPhone 15", 128, "Black", 4200, qtd=2),
            item("S", "iPhone 15", 128, "Black", 3500, condicao=SEMI, bateria=90),
        ],
        fala="tanto faz a condição",
        entrada={
            "capacidade": "128GB",
            "cor": "preto",
            "sem_preferencia": ["condicao"],
        },
    )
    assumida = r.conteudo["assumida"]
    assert assumida == [
        {
            "campo": "condicao",
            "escolhida": "seminovo",  # spec 066: a de menor preco
            "outra": "novo",
            "motivo": "sem_preferencia",
        }
    ]
    assert "frase_reserva" not in r.conteudo


async def test_capacidade_assumida_vem_estruturada() -> None:
    r = await _estoque(
        [
            item("A", "iPhone 15", 128, "Black", 4200),
            item("B", "iPhone 15", 256, "Black", 5200),
        ],
        fala="tanto faz a capacidade",
        entrada={"cor": "preto", "condicao": "novo", "sem_preferencia": ["capacidade"]},
    )
    assert r.conteudo["assumida"] == [
        {"campo": "capacidade", "escolhida": "128GB", "motivo": "sem_preferencia"}  # spec 066
    ]
