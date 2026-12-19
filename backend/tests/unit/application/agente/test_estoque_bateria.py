"""Seminovo sem bateria cadastrada e bateria minima pedida: a conversa nunca trava (#92)."""

from __future__ import annotations

import json
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao

from .apoio_ferramentas import Ambiente, criar_ambiente, item
from .apoio_processar import chamada, criar_cenario, resultados_json, texto

VAZIO = EstadoAtendimento()
SEM_BATERIA = "IP12-128-PRETO"


def item_sem_bateria_12() -> Any:
    return item(SEM_BATERIA, "iPhone 12", 128, "Preto", 1999, qtd=1, condicao=Condicao.SEMINOVO)


# iPhone 15 128GB Preto: um novo e quatro seminovos (bateria 85, 92, 96 e sem dado).
ITENS_15 = [
    item("N15", "iPhone 15", 128, "Preto", 4199),
    item("S15-85", "iPhone 15", 128, "Preto", 3500, condicao=Condicao.SEMINOVO, bateria=85),
    item("S15-92", "iPhone 15", 128, "Preto", 3600, condicao=Condicao.SEMINOVO, bateria=92),
    item("S15-96", "iPhone 15", 128, "Preto", 3700, condicao=Condicao.SEMINOVO, bateria=96),
    item("S15-XX", "iPhone 15", 128, "Preto", 3400, condicao=Condicao.SEMINOVO),
]
ITENS_BAIXOS = [
    item("S14-A", "iPhone 14", 128, "Preto", 3000, condicao=Condicao.SEMINOVO, bateria=82),
    item("S14-B", "iPhone 14", 128, "Preto", 3100, condicao=Condicao.SEMINOVO, bateria=88),
    item("S14-X", "iPhone 14", 128, "Preto", 2900, condicao=Condicao.SEMINOVO),
]


def _consulta(modelo: str, minima: Any, condicao: str | None = "seminovo") -> dict[str, Any]:
    """Seminovo por padrao: a bateria so aparece depois da escolha do seminovo (spec 037)."""
    return {
        "modelo": modelo,
        "capacidade": "128GB",
        "cor": "Preto",
        "bateria_minima": minima,
        "condicao": condicao,
    }


async def _consultar(amb: Ambiente, entrada: dict[str, Any]) -> ResultadoFerramenta:
    return await amb.rodar("consultar_estoque", entrada, VAZIO)


async def test_seminovo_sem_bateria_sai_com_null_e_instrucao() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("confirmar_item", {"sku": SEM_BATERIA}, VAZIO)
    it = r.conteudo["item"]
    assert it["bateria_pct"] is None
    assert it["bateria_informada"] is False
    assert "não invente" in r.conteudo["instrucao_bateria"]
    assert "vendedor confirma" in r.conteudo["instrucao_bateria"]


async def test_consultar_item_unico_seminovo_sem_bateria_traz_instrucao() -> None:
    amb = await criar_ambiente()
    entrada = {"modelo": "iPhone 12", "capacidade": "128GB", "cor": "Preto", "condicao": "seminovo"}
    r = await _consultar(amb, entrada)
    assert r.conteudo["sku_confirmado"] == SEM_BATERIA
    assert "instrucao_bateria" in r.conteudo


async def test_opcoes_com_seminovo_sem_bateria_marcam_o_dado_ausente() -> None:
    # so 3 opcoes (nenhuma fica de fora): o seminovo sem dado de bateria aparece
    amb = await criar_ambiente([i for i in ITENS_15 if i.sku not in {"S15-96", "S15-92"}])
    r = await _consultar(amb, _consulta("iPhone 15", None))
    opcoes = {o["sku"]: o for o in r.conteudo["opcoes"]}
    assert opcoes["S15-XX"]["bateria_pct"] is None
    assert opcoes["S15-XX"]["bateria_informada"] is False
    assert opcoes["S15-85"]["bateria_pct"] == 85
    assert opcoes["S15-85"]["bateria_informada"] is True
    assert "instrucao_bateria" in r.conteudo


async def test_seminovos_todos_com_bateria_nao_trazem_instrucao() -> None:
    amb = await criar_ambiente(ITENS_BAIXOS[:2])
    r = await _consultar(amb, _consulta("iPhone 14", None))
    assert "instrucao_bateria" not in r.conteudo


async def test_bateria_minima_filtra_pelos_conhecidos_e_avisa_dos_sem_dado() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, _consulta("iPhone 15", 90))
    skus = {o["sku"] for o in r.conteudo["opcoes"]}
    assert skus == {"S15-92", "S15-96"}  # 85 e sem dado saem
    aviso = r.conteudo["aviso_bateria"]
    assert "1 seminovo cuja saúde da bateria o vendedor confirma na loja" in aviso
    assert "vendedor confirma" in aviso


async def test_bateria_minima_sem_nenhum_que_atenda_devolve_o_melhor_e_avisa() -> None:
    amb = await criar_ambiente(ITENS_BAIXOS)
    r = await _consultar(amb, _consulta("iPhone 14", 95))
    assert [o["sku"] for o in r.conteudo["opcoes"]] == ["S14-B"]  # maior bateria conhecida
    aviso = r.conteudo["aviso_bateria"]
    assert "Não há seminovo com bateria" in aviso
    assert "88%" in aviso
    assert "alternativa" in aviso
    assert "1 seminovo cuja saúde da bateria o vendedor confirma na loja" in aviso


async def test_bateria_minima_sem_nenhuma_bateria_cadastrada_nao_esvazia_a_resposta() -> None:
    amb = await criar_ambiente()
    entrada = {
        "modelo": "iPhone 12",
        "capacidade": "128GB",
        "cor": "Preto",
        "condicao": "seminovo",
        "bateria_minima": 90,
    }
    r = await _consultar(amb, entrada)
    assert r.conteudo["sku_confirmado"] == SEM_BATERIA
    assert "o vendedor confirma na loja" in r.conteudo["aviso_bateria"]
    assert "instrucao_bateria" in r.conteudo


async def test_sem_bateria_minima_nao_ha_aviso_de_minima() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, _consulta("iPhone 15", None))
    assert "aviso_bateria" not in r.conteudo
    assert len(r.conteudo["opcoes"]) == 3  # nunca mais de 3 por resposta
    assert "outras" not in r.conteudo
    # o quarto, sem o dado: a bateria vem `None` (o vendedor confirma na loja)
    assert r.conteudo["outras_opcoes"] == [{"condicao": "seminovo", "bateria_pct": None}]


async def test_bateria_minima_aceita_inteiro_em_texto_e_recusa_fora_de_0_a_100() -> None:
    amb = await criar_ambiente(ITENS_15)
    ok = await _consultar(amb, _consulta("iPhone 15", "90"))
    assert "S15-85" not in {o["sku"] for o in ok.conteudo["opcoes"]}
    for ruim in (-1, 101):
        r = await _consultar(amb, _consulta("iPhone 15", ruim))
        assert r.erro is True
        assert "0 e 100" in r.conteudo["erro"]


async def test_resposta_nunca_traz_percentual_inventado() -> None:
    amb = await criar_ambiente(ITENS_BAIXOS)
    r = await _consultar(amb, _consulta("iPhone 14", 99))
    for o in r.conteudo["opcoes"]:
        if o["sku"] == "S14-X":
            assert o["bateria_pct"] is None
    # a ficha nao fica bloqueada por bateria do item de estoque
    assert r.estado.ficha.usado.bateria_pct is None


async def test_conversa_segue_quando_a_bateria_do_seminovo_nao_esta_cadastrada() -> None:
    entrada = {"modelo": "iPhone 12", "capacidade": "128GB", "cor": "Preto", "condicao": "seminovo"}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", entrada),
                    chamada("t2", "consultar_estoque", entrada),
                ]
            ),
            texto(
                "Esse seminovo não tem a bateria cadastrada: o vendedor confirma a saúde da "
                "bateria na loja. Você tem aparelho para dar na troca?"
            ),
        ]
    )
    await c.turno("qual a bateria do iphone 12 128 preto seminovo?")
    resultados = [r for m in c.llm.chamadas[-1].mensagens for r in resultados_json(m)]
    consulta = next(r for r in resultados if "sku_confirmado" in r)
    assert "instrucao_bateria" in consulta
    assert len(c.canal.textos) == 1
    assert "troca" in c.canal.textos[0]
    assert "%" not in c.canal.textos[0]


async def test_aviso_uma_vez_por_sku_caso_2026_12_08() -> None:
    """Caso de 2026-12-08: o mesmo seminovo sem bateria cadastrada apareceu em duas buscas e a IA
    avisou "o vendedor confirma na loja" nas duas. A instrucao so vem na primeira; outro sku sem
    bateria vem com ela."""
    itens = [i for i in ITENS_15 if i.sku in {"S15-85", "S15-XX"}]
    amb = await criar_ambiente([*itens, item_sem_bateria_12()])
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "cor": "Preto", "condicao": "seminovo"}
    primeira = await _consultar(amb, entrada)
    assert "instrucao_bateria" in primeira.conteudo
    assert primeira.estado.bateria_avisada == ("S15-XX",)
    segunda = await amb.rodar("consultar_estoque", entrada, primeira.estado)
    assert "instrucao_bateria" not in segunda.conteudo
    assert segunda.estado.bateria_avisada == ("S15-XX",)
    # as opcoes continuam marcando o dado ausente (so a instrucao de avisar some)
    assert any(o["bateria_informada"] is False for o in segunda.conteudo["opcoes"])
    # outro aparelho sem bateria ganha o aviso
    outro = await amb.rodar(
        "consultar_estoque",
        {"modelo": "iPhone 12", "capacidade": "128GB", "cor": "Preto"},
        segunda.estado,
    )
    assert "instrucao_bateria" in outro.conteudo
    assert outro.estado.bateria_avisada == ("S15-XX", SEM_BATERIA)


async def test_confirmar_item_avisa_so_se_ainda_nao_avisou() -> None:
    amb = await criar_ambiente()
    primeira = await amb.rodar("confirmar_item", {"sku": SEM_BATERIA}, VAZIO)
    assert "instrucao_bateria" in primeira.conteudo
    segunda = await amb.rodar("confirmar_item", {"sku": SEM_BATERIA}, primeira.estado)
    assert "instrucao_bateria" not in segunda.conteudo
    assert segunda.conteudo["item"]["bateria_informada"] is False


async def test_aviso_da_bateria_minima_tambem_so_uma_vez() -> None:
    amb = await criar_ambiente(ITENS_15)
    primeira = await _consultar(amb, _consulta("iPhone 15", 90))
    assert "aviso_bateria" in primeira.conteudo
    segunda = await amb.rodar("consultar_estoque", _consulta("iPhone 15", 90), primeira.estado)
    assert "aviso_bateria" not in segunda.conteudo


# --- a bateria so depois da escolha do seminovo (spec 037, EQ-248) -------------------------------


async def test_lista_sem_bateria() -> None:
    """Caso de 2026-12-14: a lista com novo e seminovo falou da bateria antes da escolha da
    condicao. Sem a condicao, nada de percentual, `bateria_informada` nem aviso dos sem dado."""
    amb = await criar_ambiente(ITENS_15)
    for entrada in (
        {"modelo": "iPhone 15", "capacidade": None, "cor": None},
        {"modelo": "iPhone 15", "capacidade": "128GB", "cor": None},
        _consulta("iPhone 15", None, condicao=None),
    ):
        r = await _consultar(amb, entrada)
        texto = json.dumps(r.conteudo, ensure_ascii=False).lower()
        assert "bateria" not in texto, entrada
        assert "%" not in texto, entrada
        assert r.estado.bateria_avisada == (), entrada


async def test_seminovo_escolhido_mostra_bateria() -> None:
    amb = await criar_ambiente([i for i in ITENS_15 if i.sku != "S15-85"])
    r = await _consultar(amb, _consulta("iPhone 15", None))
    opcoes = {o["sku"]: o for o in r.conteudo["opcoes"]}
    assert opcoes["S15-96"]["bateria_pct"] == 96
    assert "bateria 96%" in opcoes["S15-96"]["rotulo"]
    assert "instrucao_bateria" in r.conteudo  # S15-XX sem dado: o aviso sai uma vez


async def test_seminovo_unico_mostra_bateria_sem_o_cliente_escolher() -> None:
    """So ha seminovo no estoque: nao ha o que escolher, a bateria ja vale."""
    amb = await criar_ambiente(ITENS_BAIXOS[:2])
    r = await _consultar(amb, _consulta("iPhone 14", None, condicao=None))
    assert [o["bateria_pct"] for o in r.conteudo["opcoes"]] == [88, 82]


async def test_ver_bateria() -> None:
    """O cliente perguntou da bateria sem ter escolhido a condicao: a consulta traz a bateria dos
    seminovos por cor (spec 050: antes saia anonima). Uma cor com o dado: sem aviso."""
    amb = await criar_ambiente(ITENS_15)
    entrada = {**_consulta("iPhone 15", None, condicao=None), "ver_bateria": True}
    r = await _consultar(amb, entrada)
    assert r.conteudo["etapa"] == "condicoes"
    assert r.conteudo["baterias_por_cor"] == [{"cor": "Preto", "baterias": [96, 92, 85]}]
    assert "baterias_seminovos" not in r.conteudo
    assert "texto_pronto" not in r.conteudo
    assert "baterias_por_cor" in r.conteudo["instrucao"]
    assert "instrucao_bateria" not in r.conteudo
    assert r.estado.bateria_avisada == ()


async def test_ver_bateria_sem_nenhum_dado_avisa_uma_vez() -> None:
    amb = await criar_ambiente(
        [
            item("N14", "iPhone 14", 128, "Preto", 4000),
            item("S14-X", "iPhone 14", 128, "Preto", 2900, condicao=Condicao.SEMINOVO),
        ]
    )
    entrada = {**_consulta("iPhone 14", None, condicao=None), "ver_bateria": True}
    r = await _consultar(amb, entrada)
    assert r.conteudo["baterias_por_cor"] == [{"cor": "Preto", "baterias": []}]
    assert "texto_pronto" not in r.conteudo
    assert r.conteudo["bateria_confirmada_na_loja"] is True
    assert "instrucao_bateria" in r.conteudo
    assert r.estado.bateria_avisada == ("S14-X",)
    de_novo = await amb.rodar("consultar_estoque", entrada, r.estado)
    assert "instrucao_bateria" not in de_novo.conteudo
    assert de_novo.conteudo["bateria_confirmada_na_loja"] is True  # o dado vem sempre


async def test_ver_bateria_com_a_condicao_dita_mostra_nas_opcoes() -> None:
    amb = await criar_ambiente(ITENS_15)
    entrada = {**_consulta("iPhone 15", None, condicao="seminovo"), "ver_bateria": True}
    r = await _consultar(amb, entrada)
    assert {o["sku"]: o["bateria_pct"] for o in r.conteudo["opcoes"]}["S15-92"] == 92


async def test_ver_bateria_invalido_e_erro_amigavel() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await _consultar(amb, {**_consulta("iPhone 15", None), "ver_bateria": "talvez"})
    assert r.erro is True


async def test_confirmar_item_seminovo_mostra_a_bateria() -> None:
    amb = await criar_ambiente(ITENS_15)
    r = await amb.rodar("confirmar_item", {"sku": "S15-92"}, VAZIO)
    assert r.conteudo["item"]["bateria_pct"] == 92
    assert "bateria 92%" in r.conteudo["item"]["rotulo"]
    novo = await amb.rodar("confirmar_item", {"sku": "N15"}, VAZIO)
    assert "bateria" not in json.dumps(novo.conteudo["item"])
