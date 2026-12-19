"""consultar_estoque (#101): ate 3 opcoes por resposta, `outras`, escassez e equivalente."""

from __future__ import annotations

from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao, ItemEstoque

from .apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()


async def _ambiente(itens: list[ItemEstoque]) -> Ambiente:
    """Mesmo estoque na porta do agente e no estoque local da loja (de onde vem o catalogo)."""
    amb = await criar_ambiente(itens)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


async def _consultar(amb: Ambiente, **entrada: Any) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 16", "capacidade": None, "cor": None}
    r = await amb.rodar("consultar_estoque", {**base, **entrada}, VAZIO)
    assert not r.erro, r.conteudo
    return r


CAPACIDADES = [128, 256, 512, 1024]
CORES = ["Black", "White", "Pink", "Teal", "Ultramarine"]


def _varias_capacidades() -> list[ItemEstoque]:
    return [
        item(f"S-{gb}", "iPhone 16", gb, "Black", 5000 + gb, qtd=5) for gb in reversed(CAPACIDADES)
    ]


def _varias_cores() -> list[ItemEstoque]:
    quantidades = [1, 5, 2, 9, 4]
    return [
        item(f"C-{cor}", "iPhone 16", 128, cor, 4800, qtd=q)
        for cor, q in zip(CORES, quantidades, strict=True)
    ]


# --- no maximo 3 opcoes ------------------------------------------------------------------------


async def test_capacidades_ate_3_em_ordem_crescente_e_contagem_das_outras() -> None:
    amb = await _ambiente(_varias_capacidades())
    c = (await _consultar(amb)).conteudo
    assert c["etapa"] == "capacidades"
    assert [x["capacidade"] for x in c["capacidades"]] == ["128GB", "256GB", "512GB"]
    assert c["outras_capacidades"] == 1  # a contagem, sem nomear (#252)
    assert "outras" not in c
    assert "3" in c["instrucao"] and "outras_capacidades" in c["instrucao"]


async def test_outras_com_duas_capacidades_usa_e() -> None:
    itens = [
        item(f"S-{gb}", "iPhone 16", gb, "Black", 5000, qtd=5) for gb in (128, 256, 512, 1024, 2048)
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb)).conteudo
    assert c["outras_capacidades"] == 2


async def test_ate_3_capacidades_nao_traz_outras() -> None:
    amb = await _ambiente(_varias_capacidades()[:3])
    c = (await _consultar(amb)).conteudo
    assert len(c["capacidades"]) == 3
    assert "outras" not in c


async def test_cores_todas_por_quantidade_em_estoque() -> None:
    amb = await _ambiente(_varias_cores())
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["etapa"] == "cores"
    assert len(c["cores"]) == 5  # todas, sem corte (spec 023)
    assert [x["cor"] for x in c["cores"]][:3] == ["Teal", "branco", "Ultramarine"]  # 9, 5, 4
    assert "outras_cores" not in c and "outras" not in c and "outras_opcoes" not in c
    assert "texto_pronto" not in c
    assert c["total_opcoes"] == 5


async def test_opcoes_da_mesma_cor_ate_3_com_outras() -> None:
    itens = [
        item(
            f"SEMI-{b}",
            "iPhone 16",
            128,
            "Black",
            4000,
            qtd=1,
            condicao=Condicao.SEMINOVO,
            bateria=b,
        )
        for b in (80, 85, 90, 95, 99)
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB", cor="Black")).conteudo
    assert c["etapa"] == "opcoes"
    assert len(c["opcoes"]) == 3
    assert [o["bateria_pct"] for o in c["opcoes"]] == [99, 95, 90]  # melhores primeiro
    assert "outras" not in c
    assert c["outras_opcoes"] == [
        {"condicao": "seminovo", "bateria_pct": 85},
        {"condicao": "seminovo", "bateria_pct": 80},
    ]
    assert "outras_opcoes" in c["instrucao"]


async def test_nunca_mais_de_3_capacidades_ou_opcoes_em_nenhuma_etapa() -> None:
    """Cores ficam de fora do limite: vão todas, em lista (spec 023)."""
    amb = await _ambiente(_varias_capacidades() + _varias_cores())
    for entrada in ({}, {"capacidade": "128GB"}, {"capacidade": "128GB", "cor": "Black"}):
        c = (await _consultar(amb, **entrada)).conteudo
        for chave in ("capacidades", "opcoes"):
            assert len(c.get(chave, [])) <= 3


# --- sem escassez (spec 037: nunca "ultimas unidades") ------------------------------------------


async def test_sem_ultimas_unidades_nas_cores_nem_no_item() -> None:
    itens = [
        item("A", "iPhone 16", 128, "Black", 4800, qtd=1),
        item("B", "iPhone 16", 128, "White", 4800, qtd=2),
        item("C", "iPhone 16", 128, "Pink", 4800, qtd=3),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert all("ultimas_unidades" not in x for x in c["cores"])
    r = await amb.rodar("confirmar_item", {"sku": "A"}, VAZIO)
    assert "ultimas_unidades" not in r.conteudo["item"]


# --- equivalente quando nao tem ----------------------------------------------------------------


LOJA_IPHONE = [
    item("P16PM", "iPhone 16 Pro Max", 256, "Black Titanium", 9000, qtd=2),
    item("P16", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=2),
    item("P15", "iPhone 15 Pro", 256, "Natural Titanium", 7000, qtd=2),
    item("I16", "iPhone 16", 128, "Black", 4800, qtd=2),
]


async def test_samsung_numa_loja_so_de_iphone_diz_nao_tem_e_traz_equivalentes_de_topo() -> None:
    amb = await _ambiente(LOJA_IPHONE)
    r = await _consultar(amb, modelo="Samsung S24 Ultra")
    c = r.conteudo
    assert c["nao_tem"] is True
    modelos = [e["modelo"] for e in c["equivalentes"]]
    assert 1 <= len(modelos) <= 3
    assert set(modelos) <= {"iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 15 Pro"}
    assert "iPhone 16" not in modelos
    assert "preco" not in str(c).lower() and "preco_pix" not in str(c)
    assert "instrucao" in c
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_iphone_conhecido_sem_estoque_tambem_traz_equivalentes() -> None:
    amb = await _ambiente(LOJA_IPHONE)
    r = await _consultar(amb, modelo="iPhone 17 Pro")
    assert r.conteudo["nao_tem"] is True
    assert r.conteudo["equivalentes"][0]["modelo"] == "iPhone 16 Pro"


async def test_registrar_interesse_de_modelo_que_a_loja_nao_tem_devolve_nao_tem_sem_erro() -> None:
    amb = await _ambiente(LOJA_IPHONE)
    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "Samsung S24 Ultra", "capacidade": None, "cor": None},
        VAZIO,
    )
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "nao_tem" and c["nao_tem"] is True
    modelos = [e["modelo"] for e in c["equivalentes"]]
    assert 1 <= len(modelos) <= 3
    assert set(modelos) <= {"iPhone 16 Pro Max", "iPhone 16 Pro", "iPhone 15 Pro"}
    assert c["instrucao"]
    assert "preco_pix" not in str(c)
    # nada foi gravado na ficha: o modelo que a loja nao tem nao vira interesse
    assert r.estado.ficha.interesse.modelo is None


async def test_registrar_interesse_de_modelo_sem_equivalente_diz_isso() -> None:
    amb = await _ambiente([])
    r = await amb.rodar(
        "registrar_interesse", {"modelo": "Moto G84", "capacidade": None, "cor": None}, VAZIO
    )
    assert not r.erro, r.conteudo
    assert r.conteudo["nao_tem"] is True and r.conteudo["equivalentes"] == []
    assert "orçamento" in r.conteudo["instrucao"]  # sem equivalente: pergunta, nao sugere (#252)


async def test_modelo_que_a_loja_tem_nao_marca_nao_tem() -> None:
    amb = await _ambiente(LOJA_IPHONE)
    r = await _consultar(amb, modelo="iPhone 16")
    assert "nao_tem" not in r.conteudo
    assert "equivalentes" not in r.conteudo
