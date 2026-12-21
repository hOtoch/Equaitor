"""'Tanto faz' (#106): cor, armazenamento e bateria deixados a criterio da loja."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Pendencia, pendencias
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Dinheiro

from .apoio_ferramentas import Ambiente, criar_ambiente, item
from .apoio_processar import chamada, criar_cenario, resultados_json, texto

VAZIO = EstadoAtendimento()
COR = CampoPreferencia.COR
CAP = CampoPreferencia.CAPACIDADE
BAT = CampoPreferencia.BATERIA

# iPhone 16 128GB em 4 cores; o Branco tem mais unidades. O 256GB custa mais.
ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4830, qtd=2),
    item("IP16-128-BRANCO", "iPhone 16", 128, "Branco", 4830, qtd=6),
    item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4830, qtd=3),
    item("IP16-256-PRETO", "iPhone 16", 256, "Preto", 5430, qtd=9),
]


async def _ambiente(itens: list[ItemEstoque] | None = None) -> Ambiente:
    return await criar_ambiente(ITENS if itens is None else itens)


async def _rodar(
    amb: Ambiente, nome: str, estado: EstadoAtendimento, **entrada: Any
) -> ResultadoFerramenta:
    base = {"modelo": "iPhone 16", "capacidade": None, "cor": None}
    r = await amb.rodar(nome, {**base, **entrada}, estado)
    assert not r.erro, r.conteudo
    return r


def _com_fala(amb: Ambiente, fala: str) -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, fala_do_cliente=fala))


# --- consultar_estoque -------------------------------------------------------------------------


async def test_tanto_faz_na_cor_escolhe_a_de_maior_estoque_e_nao_pergunta_a_cor() -> None:
    amb = await _ambiente()
    r = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", sem_preferencia=["cor"])
    c = r.conteudo
    assert c.get("etapa") != "cores" and "cores" not in c
    assert c["confirmado"] is True
    assert c["sku_confirmado"] == "IP16-128-BRANCO"
    assert r.estado.ficha.interesse.sku_estoque_confirmado == "IP16-128-BRANCO"
    assert (
        "a cor" in c["instrucao_preferencia"]
        and "não volte a esse assunto" in c["instrucao_preferencia"]
        and "pergunte" not in c["instrucao_preferencia"].lower()
    )
    assert "R$" not in json.dumps(c, ensure_ascii=False) and "preco" not in json.dumps(c)


async def test_sem_preferencia_fica_na_ficha_e_vale_nas_consultas_seguintes() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", sem_preferencia=["cor"])
    assert r1.estado.ficha.interesse.sem_preferencia == {COR}
    r2 = await _rodar(amb, "consultar_estoque", r1.estado, capacidade="128GB")
    assert r2.conteudo["sku_confirmado"] == "IP16-128-BRANCO"


async def test_cor_explicita_vence_o_tanto_faz_anterior() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", sem_preferencia=["cor"])
    r2 = await _rodar(amb, "consultar_estoque", r1.estado, capacidade="128GB", cor="Rosa")
    assert r2.conteudo["sku_confirmado"] == "IP16-128-ROSA"
    assert COR not in r2.estado.ficha.interesse.sem_preferencia


async def test_tanto_faz_na_capacidade_escolhe_a_menor_e_depois_a_cor() -> None:
    """Spec 066: "tanto faz" na capacidade vale a menor (era a mais cara na spec 037); na cor, com
    o mesmo preco, a de mais unidades."""
    amb = await _ambiente()
    r = await _rodar(amb, "consultar_estoque", VAZIO, sem_preferencia=["armazenamento", "cor"])
    assert r.conteudo["sku_confirmado"] == "IP16-128-BRANCO"
    assert r.conteudo["assumida"][0] == {
        "campo": "capacidade",
        "escolhida": "128GB",
        "motivo": "sem_preferencia",
    }
    assert r.estado.ficha.interesse.capacidade == 128
    assert Pendencia.APARELHO_CAPACIDADE not in pendencias(r.estado.ficha)


async def test_tanto_faz_so_na_capacidade_ainda_pergunta_a_cor() -> None:
    amb = await _ambiente()
    r = await _rodar(amb, "consultar_estoque", VAZIO, sem_preferencia=["capacidade"])
    assert r.conteudo["etapa"] == "cores"
    assert r.conteudo["capacidade"] == "128GB"  # a menor (spec 066)
    assert {c["cor"] for c in r.conteudo["cores"]} == {"preto", "branco", "rosa"}


async def test_tanto_faz_na_bateria_escolhe_o_seminovo_de_maior_bateria() -> None:
    itens = [
        item("A", "iPhone 13", 128, "Azul", 2399, condicao=Condicao.SEMINOVO, bateria=85),
        item("B", "iPhone 13", 128, "Azul", 2499, condicao=Condicao.SEMINOVO, bateria=94),
        item("C", "iPhone 13", 128, "Azul", 2299, condicao=Condicao.SEMINOVO, bateria=88),
    ]
    amb = await _ambiente(itens)
    r = await _rodar(
        amb,
        "consultar_estoque",
        VAZIO,
        modelo="iPhone 13",
        capacidade="128GB",
        condicao="seminovo",
        sem_preferencia=["bateria"],
    )
    assert r.conteudo["opcao"]["sku"] == "B"  # oferecida: a cor nao foi dita (spec 059)


async def test_orcamento_da_ficha_limita_a_escolha() -> None:
    itens = [
        item("A", "iPhone 16", 128, "Preto", 6000, qtd=9),
        item("B", "iPhone 16", 128, "Rosa", 4500, qtd=1),
    ]
    amb = await _ambiente(itens)
    estado = replace(VAZIO, ficha=VAZIO.ficha.com(orcamento_max=Dinheiro.de(5000)))
    r = await _rodar(amb, "consultar_estoque", estado, capacidade="128GB", sem_preferencia=["cor"])
    assert r.conteudo["sku_confirmado"] == "B"


async def test_campo_invalido_em_sem_preferencia_vira_erro_para_o_modelo() -> None:
    amb = await _ambiente()
    r = await amb.rodar(
        "consultar_estoque", {"modelo": "iPhone 16", "sem_preferencia": ["preco"]}, VAZIO
    )
    assert r.erro
    assert "cor" in str(r.conteudo) and "bateria" in str(r.conteudo)


async def test_sem_preferencia_nulo_ou_vazio_nao_muda_nada() -> None:
    amb = await _ambiente()
    r = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", sem_preferencia=None)
    assert r.conteudo["etapa"] == "cores"
    r = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", sem_preferencia=[])
    assert r.conteudo["etapa"] == "cores"


# --- registrar_interesse -----------------------------------------------------------------------


async def test_registrar_interesse_guarda_o_tanto_faz_e_tira_a_pendencia_da_capacidade() -> None:
    amb = await _ambiente()
    r = await _rodar(amb, "registrar_interesse", VAZIO, sem_preferencia=["capacidade"])
    assert r.estado.ficha.interesse.sem_preferencia == {CAP}
    assert "capacidade do aparelho desejado" not in r.conteudo["faltam"]


async def test_registrar_interesse_com_tanto_faz_na_cor_limpa_a_cor_antiga() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "registrar_interesse", VAZIO, capacidade="128GB", cor="Preto")
    assert r1.estado.ficha.interesse.cor == "Preto"
    r2 = await _rodar(
        amb, "registrar_interesse", r1.estado, capacidade="128GB", sem_preferencia=["cor"]
    )
    assert r2.estado.ficha.interesse.cor is None
    assert r2.estado.ficha.interesse.sem_preferencia == {COR}


async def test_mudar_de_modelo_zera_o_tanto_faz() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "registrar_interesse", VAZIO, sem_preferencia=["cor"])
    r2 = await _rodar(amb, "registrar_interesse", r1.estado, modelo="iPhone 15")
    assert r2.estado.ficha.interesse.sem_preferencia == frozenset()


# --- reforco no codigo: o modelo nao registrou -------------------------------------------------


async def test_reforco_o_modelo_esqueceu_de_registrar_o_tanto_faz_da_cor() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB")
    assert r1.conteudo["etapa"] == "cores"  # a IA perguntou a cor
    falando = _com_fala(amb, "tanto faz")
    r2 = await _rodar(falando, "consultar_estoque", r1.estado, capacidade="128GB")
    assert r2.conteudo["sku_confirmado"] == "IP16-128-BRANCO"
    assert r2.estado.ficha.interesse.sem_preferencia == {COR}


async def test_reforco_tambem_vale_no_registrar_interesse() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB")
    r2 = await _rodar(
        _com_fala(amb, "qualquer uma"), "registrar_interesse", r1.estado, capacidade="128GB"
    )
    assert r2.estado.ficha.interesse.sem_preferencia == {COR}


async def test_reforco_na_pergunta_da_capacidade_vale_para_a_capacidade() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO)
    assert r1.conteudo["etapa"] == "capacidades"
    r2 = await _rodar(_com_fala(amb, "pode ser qualquer"), "consultar_estoque", r1.estado)
    assert CAP in r2.estado.ficha.interesse.sem_preferencia
    # a menor (spec 066): o cliente nao disse a cor, entao segue a etapa das cores
    assert r2.conteudo["etapa"] == "cores"
    assert r2.conteudo["capacidade"] == "128GB"
    assert r2.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_reforco_nao_aplica_tanto_faz_de_outro_assunto_na_cor() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB")
    r2 = await _rodar(
        _com_fala(amb, "tanto faz o preço"), "consultar_estoque", r1.estado, capacidade="128GB"
    )
    assert r2.conteudo["etapa"] == "cores"
    assert r2.estado.ficha.interesse.sem_preferencia == frozenset()


async def test_reforco_nao_mexe_na_cor_que_o_modelo_ja_passou() -> None:
    amb = await _ambiente()
    r = await _rodar(
        _com_fala(amb, "tanto faz, pode ser o iphone 16 de 128 rosa"),
        "consultar_estoque",
        VAZIO,
        capacidade="128GB",
        cor="Rosa",
    )
    assert r.conteudo["sku_confirmado"] == "IP16-128-ROSA"
    assert r.estado.ficha.interesse.sem_preferencia == frozenset()


async def test_reforco_da_bateria_so_com_a_bateria_citada() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB", cor="Preto")
    r2 = await _rodar(
        _com_fala(amb, "tanto faz a bateria"), "consultar_estoque", r1.estado, capacidade="128GB"
    )
    assert BAT in r2.estado.ficha.interesse.sem_preferencia


async def test_sem_fala_do_cliente_nao_ha_reforco() -> None:
    amb = await _ambiente()
    r1 = await _rodar(amb, "consultar_estoque", VAZIO, capacidade="128GB")
    assert amb.ctx.fala_do_cliente is None
    r2 = await _rodar(amb, "consultar_estoque", r1.estado, capacidade="128GB")
    assert r2.conteudo["etapa"] == "cores"


# --- orquestrador com FakeLLM -------------------------------------------------------------------


async def test_orquestrador_cor_tanto_faz_nao_pergunta_a_cor_de_novo() -> None:
    produto = {"modelo": "iPhone 16", "capacidade": "128GB", "cor": None}
    roteiro = [
        # turno 1: a IA descobre o aparelho e pergunta a cor
        chamada("a", "registrar_interesse", produto),
        chamada("b", "consultar_estoque", produto),
        texto("Tenho Preto, Branco e Rosa. Qual cor você prefere?"),
        # turno 2: o cliente diz "tanto faz" e o modelo SO consulta (nao registra o tanto faz)
        chamada("c", "consultar_estoque", produto),
        texto("Separei o Branco, a cor com mais estoque. Você vai dar um aparelho na troca?"),
    ]
    c = await criar_cenario(_roteiro_com_respostas(roteiro))
    c.amb.ctx.estoque._fonte._itens[c.loja_id] = list(ITENS)  # type: ignore[attr-defined]

    await c.turno("oi, quero o iphone 16 de 128")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.sku_estoque_confirmado is None

    await c.turno("tanto faz")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.sku_estoque_confirmado == "IP16-128-BRANCO"
    assert estado.ficha.interesse.sem_preferencia == {COR}
    consulta = resultados_json(c.llm.chamadas[-1].mensagens[-2])[0]
    assert "cores" not in consulta and consulta["sku_confirmado"] == "IP16-128-BRANCO"


def _roteiro_com_respostas(itens: list[Any]) -> list[Any]:
    """Os blocos `chamada(...)` soltos viram uma resposta do modelo cada um (ou juntos)."""
    from app.adapters.outbound.llm.fake import RespostaRoteirizada

    saida: list[Any] = []
    pendentes: list[Any] = []
    for entrada in itens:
        if isinstance(entrada, RespostaRoteirizada):
            if pendentes:
                saida.append(RespostaRoteirizada(chamadas=pendentes))
                pendentes = []
            saida.append(entrada)
        else:
            pendentes.append(entrada)
    return saida
