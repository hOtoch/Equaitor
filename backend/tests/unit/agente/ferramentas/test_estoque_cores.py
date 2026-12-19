"""consultar_estoque (#252, spec 011): cor limpa, "mais N", lista a pedido, equivalente por nivel.

O teste da tela: a IA mandou "sem cor informada", 8 a 10 cores numa mensagem so e "a consulta ao
estoque apresentou um erro". Aqui o codigo decide o que a IA recebe.
"""

from __future__ import annotations

import json
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao, ItemEstoque
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()


async def _ambiente(itens: list[ItemEstoque]) -> Ambiente:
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


# --- cor unificada -----------------------------------------------------------------------------


async def test_desert_e_desert_titanium_viram_uma_cor_com_as_unidades_somadas() -> None:
    itens = [
        item("A", "iPhone 16 Pro", 256, "Desert Titanium", 8000, qtd=3),
        item("B", "iPhone 16 Pro", 256, "Desert", 8000, qtd=4),
        item("C", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=5),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, modelo="iPhone 16 Pro", capacidade="256GB")).conteudo
    assert c["etapa"] == "cores"
    por_cor = {x["cor"]: x["unidades"] for x in c["cores"]}
    assert por_cor == {"Desert Titanium": 7, "Black Titanium": 5}


# --- cor nao informada -------------------------------------------------------------------------


async def test_unidade_sem_cor_nao_vira_opcao_so_a_preta_aparece() -> None:
    itens = [
        item("A", "iPhone 16", 128, "não informada", 4800, qtd=4),
        item("B", "iPhone 16", 128, "Black", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert [x["cor"] for x in c["cores"]] == ["preto"]
    assert "informada" not in json.dumps(c, ensure_ascii=False).lower()


async def test_sem_cor_vazia_tambem_nao_vira_opcao() -> None:
    itens = [
        item("A", "iPhone 16", 128, "", 4800, qtd=4),
        item("B", "iPhone 16", 128, "Black", 4800, qtd=2),
        item("C", "iPhone 16", 128, "White", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert sorted(x["cor"] for x in c["cores"]) == ["branco", "preto"]


async def test_so_sem_cor_na_capacidade_diz_cor_a_confirmar_com_o_vendedor() -> None:
    amb = await _ambiente([item("A", "iPhone 16", 128, "não informada", 4800, qtd=4)])
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["cor_a_confirmar"] is True
    assert "cor a confirmar com o vendedor" in c["instrucao_cor"]
    assert "informada" not in json.dumps(c["instrucao_cor"]).lower()


async def test_so_sem_cor_com_mais_de_uma_unidade_nao_lista_cor_nenhuma() -> None:
    itens = [
        item("A", "iPhone 16", 128, "não informada", 4800, qtd=4),
        item("B", "iPhone 16", 128, "", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["cor_a_confirmar"] is True
    assert "cor a confirmar com o vendedor" in c["instrucao_cor"]
    assert [o.get("cor") for o in c.get("opcoes", [])] in ([], [None, None])
    assert "informada" not in json.dumps(c, ensure_ascii=False).lower()


# --- mais de 3 cores ---------------------------------------------------------------------------

_OITO = ["Black", "White", "Pink", "Teal", "Ultramarine", "Vermelho", "Amarelo", "Cinza"]


def _oito_cores() -> list[ItemEstoque]:
    return [
        item(f"C-{cor}", "iPhone 16", 128, cor, 4800, qtd=10 - n) for n, cor in enumerate(_OITO)
    ]


async def test_oito_cores_vao_todas_em_cores() -> None:
    amb = await _ambiente(_oito_cores())
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["etapa"] == "cores"
    assert len(c["cores"]) == 8
    assert "outras_cores" not in c and "outras" not in c and "lista_completa" not in c
    assert [x["cor"] for x in c["cores"]] == [
        "preto",
        "branco",
        "rosa",
        "Teal",
        "Ultramarine",
        "vermelho",
        "amarelo",
        "cinza",
    ]  # so os dados: a lista em topicos e a pergunta (do objetivo do turno) sao da IA (spec 065)
    assert "texto_pronto" not in c and "texto_pronto" not in c["instrucao"]
    assert "3 opções" not in c["instrucao"] and "uma por linha" in c["instrucao"]
    assert "mais 5 cores" not in c["mensagem"]


async def test_seis_cores_modelo_todas_em_cores() -> None:
    seis = ["Black", "White", "Pink", "Blue", "Green", "Yellow"]
    itens = [item(f"S-{cor}", "iPhone 16", 128, cor, 4800, qtd=9 - n) for n, cor in enumerate(seis)]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert [x["cor"] for x in c["cores"]] == [
        "preto",
        "branco",
        "rosa",
        "azul",
        "verde",
        "amarelo",
    ]


async def test_cor_com_novo_e_seminovo_aparece_uma_vez_na_lista() -> None:
    itens = [
        item("N", "iPhone 16", 128, "Black", 4800, qtd=3),
        item("S", "iPhone 16", 128, "Black", 4000, qtd=1, condicao=Condicao.SEMINOVO),
        item("R", "iPhone 16", 128, "Pink", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    # com novo e seminovo a consulta pergunta a condicao antes das cores (spec 037); a lista de
    # cores com as duas condicoes sai quando a cor pedida nao existe
    c = (await _consultar(amb, capacidade="128GB", cor="Blue")).conteudo
    assert c["nao_tem"] == ["Blue"]
    # Preto tem novo e seminovo: duas entradas (uma por condicao); a instrucao manda citar uma vez
    assert sorted((x["cor"], x["condicao"]) for x in c["cores"]) == [
        ("preto", "novo"),
        ("preto", "seminovo"),
        ("rosa", "novo"),
    ]
    assert "uma vez só" in c["instrucao"]


async def test_todas_as_cores_continua_aceito_sem_efeito() -> None:
    amb = await _ambiente(_oito_cores())
    sem = (await _consultar(amb, capacidade="128GB")).conteudo
    com = (await _consultar(amb, capacidade="128GB", todas_as_cores=True)).conteudo
    assert com["cores"] == sem["cores"]
    assert len(com["cores"]) == 8
    assert "outras_cores" not in com


async def test_cor_pedida_inexistente_diz_que_nao_tem_e_lista_todas() -> None:
    """Rodada 4 (2026-12-09): a cliente pediu rosa ou lilas, nao havia, e a IA so disse "nao
    apareceu rosa nem lilas", sem oferecer as cores que existem."""
    itens = [
        item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
        item("B", "iPhone 16", 128, "White", 4800, qtd=4),
        item("C", "iPhone 16", 128, "Teal", 4800, qtd=3),
        item("D", "iPhone 16", 128, "Blue", 4800, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB", cores=["rosa", "lilás"])).conteudo
    assert c["etapa"] == "cores"
    assert c["nao_tem"] == ["rosa", "lilás"]
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco", "Teal", "azul"]
    assert "nao_tem" in c["instrucao"] and "texto_pronto" not in c["instrucao"]


async def test_uma_cor_pedida_inexistente_sem_capacidade_no_modelo_de_uma_capacidade() -> None:
    itens = [
        item("A", "iPhone 16", 128, "Black", 4800, qtd=5),
        item("B", "iPhone 16", 128, "White", 4800, qtd=4),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, cor="rosa")).conteudo
    assert c["etapa"] == "cores"
    assert c["nao_tem"] == ["rosa"]
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco"]


async def test_cor_recusada_continua_fora_da_lista() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto",))
    amb = await _ambiente(_oito_cores())
    r = await amb.rodar(
        "consultar_estoque", {"modelo": "iPhone 16", "capacidade": "128GB", "cor": None}, estado
    )
    assert not r.erro, r.conteudo
    cores = [x["cor"] for x in r.conteudo["cores"]]
    assert "preto" not in cores and len(cores) == 7


async def test_cor_nao_informada_continua_a_confirmar_sem_texto_pronto() -> None:
    itens = [item("A", "iPhone 16", 128, "não informada", 4800, qtd=4)]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, capacidade="128GB")).conteudo
    assert c["cor_a_confirmar"] is True
    assert "texto_pronto" not in c


# --- capacidades: mesma regra -----------------------------------------------------------------


async def test_capacidades_mostram_3_e_a_contagem() -> None:
    itens = [item(f"S-{gb}", "iPhone 16", gb, "Black", 5000, qtd=5) for gb in (128, 256, 512, 1024)]
    amb = await _ambiente(itens)
    c = (await _consultar(amb)).conteudo
    assert [x["capacidade"] for x in c["capacidades"]] == ["128GB", "256GB", "512GB"]
    assert c["outras_capacidades"] == 1
    assert "outras" not in c
    assert "1TB" not in json.dumps(c, ensure_ascii=False)


# --- equivalente por nivel (#248) -------------------------------------------------------------


async def test_s24_fora_do_estoque_sem_aparelho_topo_nao_sugere_e_manda_perguntar_o_orcamento() -> (
    None
):
    amb = await _ambiente([item("I16", "iPhone 16", 128, "Black", 4800, qtd=2)])
    c = (await _consultar(amb, modelo="Samsung S24")).conteudo
    assert c["nao_tem"] is True
    assert c["equivalentes"] == []
    assert "orçamento" in c["instrucao"]
    assert "vendedor" not in c["instrucao"]


async def test_equivalente_so_do_mesmo_nivel() -> None:
    itens = [
        item("P16", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=2),
        item("I11", "iPhone 11", 128, "Black", 2000, qtd=2),
    ]
    amb = await _ambiente(itens)
    c = (await _consultar(amb, modelo="Samsung S24")).conteudo
    assert [e["modelo"] for e in c["equivalentes"]] == ["iPhone 16 Pro"]
    assert "orçamento" not in c["instrucao"]
