"""`consultar_estoque` com varias cores, cor recusada, cor em portugues e rotulo completo (017)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao

from .apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()
RECUSOU_PRETO = replace(VAZIO, cores_recusadas=("preto",))

# iPhone 15 128GB: preto, rosa e azul (cores do cadastro em ingles, como o ERP manda)
ITENS_15 = [
    item("N15-BLACK", "iPhone 15", 128, "Black", 4199),
    item("N15-PINK", "iPhone 15", 128, "Pink", 4199),
    item("N15-BLUE", "iPhone 15", 128, "Blue", 4199),
]
ITENS_15_PLUS = [
    item("N15P-BLACK", "iPhone 15 Plus", 128, "Black", 4599),
    item("N15P-BLUE", "iPhone 15 Plus", 128, "Blue", 4599),
]


async def _consultar(
    amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento = VAZIO
) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 15", "capacidade": None, "cor": None}
    return await amb.rodar("consultar_estoque", {**base, **entrada}, estado)


def _cores(r: ResultadoFerramenta) -> list[str]:
    return [c["cor"] for c in r.conteudo["cores"]]


async def test_rosa_ou_azul_sem_preto_caso_2026_12_08() -> None:
    """Caso de 2026-12-08: "nada de preto" e depois "tem rosa ou azul?" -> a IA separou o
    iPhone 15 Plus preto. A busca aceita as duas cores, devolve em portugues e nada de preto."""
    amb = await criar_ambiente(ITENS_15 + ITENS_15_PLUS)
    r = await _consultar(amb, {"cores": ["rosa", "azul"]}, RECUSOU_PRETO)
    assert not r.erro, r.conteudo
    assert sorted(_cores(r)) == ["azul", "rosa"]
    assert "preto" not in str(r.conteudo).lower()
    assert "black" not in str(r.conteudo).lower()
    assert "so_cor_recusada" not in r.conteudo


async def test_varias_cores_sem_recusa_trazem_so_as_pedidas() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {"cores": ["rosa", "azul"]})
    assert sorted(_cores(r)) == ["azul", "rosa"]  # o preto nao foi pedido


async def test_uma_cor_na_lista_vale_como_cor() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {"cores": ["rosa"]})
    # a cor da lista filtrou ate uma opcao so; ele nao disse a capacidade: oferece (spec 059)
    assert r.conteudo["opcao"]["sku"] == "N15-PINK"


async def test_cor_e_cores_juntas_valem_as_duas() -> None:
    """`cor` e `cores` juntas valem as duas."""
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {"cor": "rosa", "cores": ["azul"]})
    assert sorted(_cores(r)) == ["azul", "rosa"]


async def test_recusada_em_outro_modelo() -> None:
    """A cor recusada vale a conversa toda: outro modelo mais tarde tambem nao traz o preto."""
    amb = await criar_ambiente(ITENS_15 + ITENS_15_PLUS)
    r = await _consultar(amb, {"modelo": "iPhone 15 Plus"}, RECUSOU_PRETO)
    assert r.conteudo["opcao"]["sku"] == "N15P-BLUE"  # so sobrou o azul (oferecido, spec 059)
    assert "preto" not in str(r.conteudo).lower()


async def test_recusada_sem_pedir_cor_tira_o_preto_da_lista_de_cores() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {}, RECUSOU_PRETO)
    assert sorted(_cores(r)) == ["azul", "rosa"]


async def test_recusada_tira_do_outras() -> None:
    itens = [
        item("A", "iPhone 15", 128, "Pink", 4199),
        item("B", "iPhone 15", 128, "Pink", 3900, condicao=Condicao.SEMINOVO, bateria=90),
        item("C", "iPhone 15", 128, "Pink", 3800, condicao=Condicao.SEMINOVO, bateria=88),
        item("D", "iPhone 15", 128, "Pink", 3700, condicao=Condicao.SEMINOVO, bateria=86),
        item("E", "iPhone 15", 128, "Black", 3600, condicao=Condicao.SEMINOVO, bateria=99),
        item("F", "iPhone 15", 128, "Pink", 3600, condicao=Condicao.SEMINOVO, bateria=84),
    ]
    amb = await criar_ambiente(itens)
    entrada = {"cores": ["rosa"], "capacidade": "128GB", "condicao": "seminovo"}
    r = await _consultar(amb, entrada, RECUSOU_PRETO)
    skus = [o["sku"] for o in r.conteudo["opcoes"]]
    assert skus == ["B", "C", "D"]
    assert "outras" not in r.conteudo
    # sem o preto (99%): so o seminovo de 84% sobra fora da lista
    assert r.conteudo["outras_opcoes"] == [{"condicao": "seminovo", "bateria_pct": 84}]


async def test_pedir_a_cor_recusada_de_novo_traz_ela() -> None:
    """Quando o cliente volta a pedir o preto, o gancho de entrada tira da lista de recusadas e a
    busca devolve o preto de novo."""
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {"cores": ["preto"]}, VAZIO)
    assert r.conteudo["opcao"]["sku"] == "N15-BLACK"


async def test_so_cor_recusada() -> None:
    amb = await criar_ambiente([i for i in ITENS_15 if i.sku == "N15-BLACK"])
    r = await _consultar(amb, {}, RECUSOU_PRETO)
    assert r.conteudo["so_cor_recusada"] is True
    assert r.conteudo["total_opcoes"] == 0
    assert "opcoes" not in r.conteudo and "cores" not in r.conteudo
    instrucao = r.conteudo["instrucao"]
    assert "só tem" in instrucao and "outro modelo" in instrucao
    assert "aceita" not in instrucao and "pergunte" not in instrucao  # o passo pergunta (052)
    assert r.estado.estoque_consultado is True


async def test_so_cor_recusada_na_capacidade_pedida() -> None:
    """Sobrando mais de uma capacidade (com uma so, a consulta segue para ela: spec 078)."""
    itens = [
        item("P128", "iPhone 15", 128, "Black", 4199),
        item("R256", "iPhone 15", 256, "Pink", 4999),
        item("R512", "iPhone 15", 512, "Pink", 5999),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, {"capacidade": "128GB"}, RECUSOU_PRETO)
    assert r.conteudo["so_cor_recusada"] is True


async def test_so_cores_recusadas_no_plural() -> None:
    """#325: com duas cores recusadas a instrucao fala das duas no plural."""
    itens = [i for i in ITENS_15 if i.sku in {"N15-BLACK", "N15-PINK"}]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, {}, replace(VAZIO, cores_recusadas=("preto", "rosa")))
    instrucao = r.conteudo["instrucao"]
    assert "só tem preto e rosa, cores que o cliente disse que não quer" in instrucao
    assert "essas cores" in instrucao and "essa cor" not in instrucao


async def test_so_cor_recusada_no_singular() -> None:
    amb = await criar_ambiente([i for i in ITENS_15 if i.sku == "N15-BLACK"])
    r = await _consultar(amb, {}, RECUSOU_PRETO)
    instrucao = r.conteudo["instrucao"]
    assert "só tem preto, cor que o cliente disse que não quer" in instrucao
    assert "essa cor" in instrucao


async def test_cor_em_portugues_e_nome_proprio_igual() -> None:
    itens = [
        item("IP16P-DT", "iPhone 16 Pro", 256, "Desert Titanium", 7000),
        item("IP16P-BK", "iPhone 16 Pro", 256, "Black Titanium", 7000),
        item("IP16P-NT", "iPhone 16 Pro", 256, "Natural Titanium", 7000),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, {"modelo": "iPhone 16 Pro"})
    assert sorted(_cores(r)) == ["Black Titanium", "Desert Titanium", "Natural Titanium"]


async def test_rotulo_completo() -> None:
    itens = [
        item("N15-PINK", "iPhone 15", 128, "Pink", 4199),
        item("S15-PINK", "iPhone 15", 128, "Pink", 3700, condicao=Condicao.SEMINOVO, bateria=100),
        item("S15-PINK-XX", "iPhone 15", 128, "Pink", 3600, condicao=Condicao.SEMINOVO),
    ]
    amb = await criar_ambiente(itens)
    r = await _consultar(amb, {"capacidade": "128GB", "cores": ["rosa"], "condicao": "seminovo"})
    rotulos = {o["sku"]: o["rotulo"] for o in r.conteudo["opcoes"]}
    assert rotulos == {
        "S15-PINK": "iPhone 15 128GB rosa (seminovo, bateria 100%)",
        "S15-PINK-XX": "iPhone 15 128GB rosa (seminovo)",
    }
    novo = await amb.rodar("confirmar_item", {"sku": "N15-PINK"}, VAZIO)
    assert novo.conteudo["item"]["rotulo"] == "iPhone 15 128GB rosa (novo)"
    assert {o["cor"] for o in r.conteudo["opcoes"]} == {"rosa"}


async def test_rotulo_no_item_confirmado() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await amb.rodar("confirmar_item", {"sku": "N15-PINK"}, VAZIO)
    assert r.conteudo["item"]["rotulo"] == "iPhone 15 128GB rosa (novo)"


async def test_cor_pedida_que_nao_existe_sem_capacidade_nao_quebra() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {"cores": ["vermelho", "verde"]})
    assert not r.erro, r.conteudo
    assert "vermelho" in r.conteudo["mensagem"].lower() or "verde" in r.conteudo["mensagem"].lower()


async def test_a_ferramenta_declara_o_parametro_cores() -> None:
    amb = await criar_ambiente(ITENS_15)
    definicao = next(d for d in amb.catalogo.definicoes() if d.nome == "consultar_estoque")
    assert definicao.esquema_json["properties"]["cores"]["type"] == ["array", "null"]
    assert "so_cor_recusada" in definicao.descricao
