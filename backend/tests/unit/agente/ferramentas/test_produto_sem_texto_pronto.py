"""`consultar_preco` sem `texto_pronto` (spec 065, EQ-503): o resultado traz so os dados.

A IA escreve a frase do preco com as palavras dela; o codigo manda os numeros e os fatos (modelo,
capacidade, condicao, cor em portugues, bateria, garantia, usado da troca, opcao assumida, sem juros
ate N com a parcela dele). A frase que o codigo montava hoje vai em `frase_reserva`, que o laco tira
antes de o resultado chegar a IA e que so sai ao cliente se a IA errar o valor duas vezes.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.domain.estoque import Condicao
from app.domain.ficha import Ficha
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from app.domain.valores_conferidos import valores_no_json, valores_permitidos
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
)

SEMI = Condicao.SEMINOVO
DATA = date(2026, 12, 12)
ITENS = [
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
    item("IP16PM-256-DESERT", "iPhone 16 Pro Max", 256, "Desert Titanium", 5000),
    item("IP15-128-NOVO-PRETO", "iPhone 15", 128, "Preto", 5499, 3),
    item("IP15-128-NOVO-AZUL", "iPhone 15", 128, "Azul", 5499, 2),
    item("IP15-128-SEMI-PRETO", "iPhone 15", 128, "Preto", 4299, 1, SEMI, 90),
    item("IP15-256-NOVO-PRETO", "iPhone 15", 256, "Preto", 6499, 2),
    item("IP14-128-PRETO", "iPhone 14", 128, "Preto", 3499, 3),
    item("IP14-128-ROSA", "iPhone 14", 128, "Rosa", 3399, 2),
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4299, 3),
    item("IP16-256-PRETO", "iPhone 16", 256, "Preto", 4999, 2),
]
IPHONE_13 = {"modelo": "iPhone 13", "capacidade": "128GB", "condicao": "seminovo"}
IPHONE_16PM = {"modelo": "iPhone 16 Pro Max", "capacidade": "256GB", "condicao": "novo"}
IPHONE_14 = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS)


def _estado(**campos: Any) -> EstadoAtendimento:
    ficha = Ficha().com(data_prevista_compra=DATA)
    return EstadoAtendimento(ficha=ficha, pedidos_de_preco=1, **campos)


def _estado_com_troca() -> EstadoAtendimento:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16 Pro Max"),
        capacidade=Capacidade(256),
        sku_estoque_confirmado="IP16PM-256-DESERT",
    )
    ficha = ficha.com(tem_troca=True, data_prevista_compra=DATA).com_usado(
        modelo=ModeloAparelho.de("iPhone 11"),
        capacidade=Capacidade(256),
        tela_danificada=False,
        traseira_danificada=False,
        carcaca_marcada=False,
        bateria_pct=92,
    )
    return EstadoAtendimento(ficha=ficha, pedidos_de_preco=1)


# --- status `preco` ----------------------------------------------------------------------------


async def test_preco_sem_texto_pronto_e_sem_frase_sem_juros() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _estado())
    assert r.conteudo["status"] == "preco", r.conteudo
    assert "texto_pronto" not in r.conteudo
    assert "frase_sem_juros" not in r.conteudo["cartao"]
    assert "frase_sem_juros" not in json.dumps(r.conteudo)


async def test_preco_traz_os_dados_do_aparelho() -> None:
    amb = await _amb()
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(
        amb.loja_id, replace(perfil, garantia=None, garantia_novo=None, garantia_seminovo="90 dias")
    )
    r = await amb.rodar("consultar_preco", IPHONE_13, _estado())
    assert r.conteudo["aparelho"] == {
        "modelo": "iPhone 13",
        "capacidade": "128GB",
        "condicao": "seminovo",
        "cor": "azul",  # em portugues, como o cliente le (spec 037)
        "bateria_pct": 88,
        "garantia": "90 dias",
    }


async def test_aparelho_novo_nao_traz_bateria_nem_garantia_nao_cadastrada() -> None:
    amb = await _amb()
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(
        amb.loja_id, replace(perfil, garantia=None, garantia_novo=None, garantia_seminovo=None)
    )
    r = await amb.rodar("consultar_preco", IPHONE_16PM, _estado())
    aparelho = r.conteudo["aparelho"]
    assert aparelho["modelo"] == "iPhone 16 Pro Max" and aparelho["condicao"] == "novo"
    assert "bateria_pct" not in aparelho and "garantia" not in aparelho


async def test_cor_nao_citada_quando_as_cores_tem_o_mesmo_preco() -> None:
    """Cores no mesmo preco e sem escolha: citar uma so sugeriria que as outras custam diferente."""
    amb = await _amb()
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"},
        _estado(),
    )
    assert r.conteudo["status"] == "preco"
    assert "cor" not in r.conteudo["aparelho"]


async def test_frase_reserva_e_a_frase_de_hoje_com_os_valores() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _estado())
    c = r.conteudo
    reserva = c[FRASE_RESERVA]
    assert c["preco_pix"] in reserva
    assert c["cartao"]["valor_parcela"] in reserva
    assert f"{c['cartao']['parcelas']}x" in reserva
    assert reserva.startswith("O iPhone 13") and "88%" in reserva


async def test_valores_do_resultado_saem_como_dinheiro_para_o_conferidor() -> None:
    """Origem do conferidor: Pix, parcela, total e troca saem em texto de dinheiro (nunca inteiro
    solto)."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _estado())
    c = r.conteudo
    origens = valores_permitidos(valores_no_json(c))
    for texto in (c["preco_pix"], c["cartao"]["valor_parcela"], c["cartao"]["total"]):
        assert valores_no_json(texto)[0] in origens
    assert all(isinstance(v, Decimal) for v in origens)


async def test_sem_juros_ate_3_traz_a_parcela_sem_juros_como_dado() -> None:
    amb = await _amb()
    from tests.unit.agente.ferramentas.test_consultar_preco import _amb as amb_sem_juros

    amb = await amb_sem_juros(sem_juros_ate=3)
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 16 Pro Max", "capacidade": "256GB", "condicao": "novo"},
        _estado(),
    )
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros_ate"] == 3
    assert cartao["parcela_sem_juros"] == {
        "parcelas": 3,
        "valor_parcela": str(Dinheiro(Decimal(5000) / 3)),
        "acima_com_taxa": True,
    }
    assert "sem_juros_so_no" not in cartao


async def test_sem_juros_ate_1_diz_onde_nao_ha_juros() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_16PM, _estado())
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros_ate"] == 1
    assert "parcela_sem_juros" not in cartao
    assert "Pix" in cartao["sem_juros_so_no"]


async def test_opcao_assumida_vai_como_dado() -> None:
    amb = await _amb()
    estado = _estado()
    estado = replace(
        estado,
        ficha=estado.ficha.com_interesse(
            modelo=ModeloAparelho.de("iPhone 15"),
            capacidade=Capacidade(128),
            cor="Preto",
            sem_preferencia=frozenset({CampoPreferencia.CONDICAO}),
        ),
    )
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15", "capacidade": "128GB"}, estado)
    c = r.conteudo
    assert c["status"] == "preco"
    assert c["assumida"] == [
        {
            "campo": "condicao",
            "escolhida": "seminovo",  # spec 066: a de menor preco
            "outra": "novo",
            "motivo": "sem_preferencia",
        }
    ]
    assert "frase_assumida" not in json.dumps(c)
    assert "te passo o valor do seminovo" in c[FRASE_RESERVA].lower()


async def test_troca_avaliada_traz_o_aparelho_usado() -> None:
    amb = await criar_ambiente([ITENS[1]])
    await mostrar_valor_da_troca(amb, True)
    r = await amb.rodar("consultar_preco", IPHONE_16PM, _estado_com_troca())
    com = r.conteudo["com_troca"]
    assert com["aparelho_usado"] == "iPhone 11"
    assert com["troca"] == str(Dinheiro(Decimal(1050)))
    assert "texto_pronto" not in r.conteudo


async def test_troca_sem_mostrar_o_valor_traz_o_aparelho_mas_nao_a_troca() -> None:
    amb = await criar_ambiente([ITENS[1]])
    await mostrar_valor_da_troca(amb, False)
    r = await amb.rodar("consultar_preco", IPHONE_16PM, _estado_com_troca())
    com = r.conteudo["com_troca"]
    assert com["aparelho_usado"] == "iPhone 11" and "troca" not in com
    assert "1.050" not in json.dumps(r.conteudo, ensure_ascii=False)


async def test_parcelas_pedidas_acima_do_maximo_dizem_o_que_foi_pedido() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {**IPHONE_13, "parcelas": 30}, _estado())
    cartao = r.conteudo["cartao"]
    assert cartao["parcelas_pedidas"] == 30
    assert r.conteudo["parcelamento"]["limitada_ao_maximo"] is True


async def test_mensagem_pede_as_palavras_da_ia_com_os_valores_exatos() -> None:
    amb = await _amb()
    mensagem = (await amb.rodar("consultar_preco", IPHONE_13, _estado())).conteudo["mensagem"]
    assert "texto_pronto" not in mensagem and "frase_sem_juros" not in mensagem
    assert "suas palavras" in mensagem
    assert "Pix" in mensagem and "parcelamento" in mensagem.lower() and "negrito" in mensagem


# --- status `a_partir_de` ----------------------------------------------------------------------


async def test_a_partir_de_sem_texto_pronto_com_os_dados() -> None:
    amb = await _amb()
    estado = _estado(pedidos_sem_valor=2, pedido_valor_modelo="iPhone 16")
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16"}, estado)
    c = r.conteudo
    assert c["status"] == "a_partir_de", c
    assert "texto_pronto" not in c
    dados = c["a_partir_de"]
    assert dados["modelo"] == "iPhone 16"
    assert dados["capacidade"] == "128GB" and dados["condicao"] == "novo"
    assert dados["cor"] == "preto"
    assert c["faltam"] == ["capacidade"]
    assert dados["preco_pix"] in c[FRASE_RESERVA]
    assert "suas palavras" in c["mensagem"]


# --- status `pedir_cor` ------------------------------------------------------------------------


async def test_pedir_cor_sem_texto_pronto_com_as_cores_e_a_cor_inexistente() -> None:
    amb = await _amb()
    ficha = _estado().ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 14"),
        capacidade=Capacidade(128),
        condicao=Condicao.NOVO,
        cor="azul",
    )
    r = await amb.rodar("consultar_preco", IPHONE_14, replace(_estado(), ficha=ficha))
    c = r.conteudo
    assert c["status"] == "pedir_cor", c
    assert "texto_pronto" not in c
    assert c["cores"] == ["Preto", "Rosa"]
    assert c["cor_pedida_inexistente"] == "azul"
    assert "R$" not in json.dumps(c.get("cores"))
    assert "Não temos azul nessa versão" in c[FRASE_RESERVA]


async def test_pedir_cor_sem_cor_pedida_nao_traz_a_chave() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_14, _estado())
    assert r.conteudo["status"] == "pedir_cor"
    assert "cor_pedida_inexistente" not in r.conteudo
    assert "texto_pronto" not in r.conteudo
