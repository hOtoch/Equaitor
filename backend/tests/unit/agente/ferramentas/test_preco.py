"""Ferramenta `consultar_preco`: preco do aparelho com texto pronto montado pelo codigo."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.ferramentas import preco as ferramenta_preco
from app.application.config.entradas import EntradaPagamento, EntradaPreco
from app.domain.estoque import Condicao
from app.domain.pagamento import (
    Credito,
    Debito,
    EntradaMaisCredito,
    PixDinheiro,
    calcular_pagamento,
)
from app.domain.proximo_passo import Passo
from app.domain.valores import Bandeira, Dinheiro
from app.infra.seed_data.preco import PRECO
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    sem_valores,
)

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO
ITENS = [
    item("IP15PM-256-SEMI-AZUL", "iPhone 15 Pro Max", 256, "Azul", 6200, 1, SEMI, 91),
    item("IP15PM-256-SEMI-PRETO", "iPhone 15 Pro Max", 256, "Preto", 6400, 1, SEMI, 88),
    item("IP15PM-256-NOVO", "iPhone 15 Pro Max", 256, "Preto", 7800, 2),
    item("IP15PM-512-NOVO", "iPhone 15 Pro Max", 512, "Preto", 9000, 2),
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
    item("IP12-64-PRETO", "iPhone 12", 64, "Preto", 1800, 1),
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4830),
    item("IP16-256-BRANCO", "iPhone 16", 256, "Branco", 5430),
]
IPHONE_13 = {"modelo": "iPhone 13", "capacidade": "128GB", "condicao": "seminovo"}


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS)


def _pedidos(n: int, estado: EstadoAtendimento = VAZIO) -> EstadoAtendimento:
    """Estado com `n` pedidos de preco e a data da compra ja dita (spec 023: sem data o valor nao
    sai; os testes de data estao em test_consultar_preco_trava.py)."""
    ficha = estado.ficha
    if ficha.data_prevista_compra is None:
        ficha = ficha.com(data_prevista_compra=date(2026, 12, 12))
    return replace(estado, pedidos_de_preco=n, ficha=ficha)


async def _esperado(amb: Ambiente, preco: int, parcelas: int | None = None) -> Any:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    forma: Any = PixDinheiro() if parcelas is None else Credito(parcelas)  # maior taxa
    return calcular_pagamento(
        Dinheiro(Decimal(preco)), Dinheiro.zero(), Dinheiro.zero(), forma, cfg.regras, taxas
    )


async def test_produto_definido_devolve_o_preco_na_primeira_vez() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "preco"
    pix = (await _esperado(amb, 2399)).total_pago
    assert c["preco_pix"] == str(pix)
    texto = c["frase_reserva"]
    assert str(pix) in texto
    assert "iPhone 13" in texto and "128GB" in texto and "seminovo" in texto
    assert "88%" in texto  # bateria do seminovo
    assert "na cor azul" in texto  # a cor em portugues (spec 037)
    assert "à vista" in texto


async def test_parcelamento_maximo_usa_a_parcela_do_dominio() -> None:
    amb = await _amb()
    cfg = await amb.casos.obter_preco(amb.loja_id)
    assert cfg is not None
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"},
        _pedidos(0),
    )
    esperado = await _esperado(amb, 4830, cfg.regras.max_parcelas)
    parc = r.conteudo["parcelamento"]
    assert parc["parcelas"] == cfg.regras.max_parcelas
    assert parc["valor_parcela"] == str(esperado.valor_parcela)
    assert f"{cfg.regras.max_parcelas}x" in r.conteudo["frase_reserva"]
    assert str(esperado.valor_parcela) in r.conteudo["frase_reserva"]


async def test_primeiro_valor_do_resultado_e_o_preco_a_vista() -> None:
    """O roteiro fake do eval repete o 1o 'R$' do resultado: tem de ser o valor a vista."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    texto_json = json.dumps(r.conteudo, ensure_ascii=False)
    primeiro = texto_json.split("R$")[1].split('"')[0].split(" ")[1].split(",")[0]
    pix = str((await _esperado(amb, 2399)).total_pago)
    assert pix.startswith("R$ " + primeiro)


async def test_loja_sem_credito_nao_oferece_parcelamento() -> None:
    amb = await _amb()
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    chave = atual.chave_pix
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=True,
            aceita_debito=True,
            aceita_credito=False,
            chave_pix_tipo=chave.tipo.value if chave else None,
            chave_pix=chave.chave if chave else None,
            chave_pix_favorecido=chave.favorecido if chave else None,
        ),
    )
    r = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"},
        _pedidos(0),
    )
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["parcelamento"] is None
    assert "cartão" not in r.conteudo["frase_reserva"]
    assert "parcel" not in r.conteudo["frase_reserva"]


async def test_item_confirmado_define_o_produto() -> None:
    amb = await _amb()
    estado, _ = await amb.seq(
        _pedidos(0),
        (
            "consultar_estoque",
            {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB", "condicao": "seminovo"},
        ),
        ("confirmar_item", {"sku": "IP15PM-256-SEMI-PRETO"}),
    )
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15 Pro Max"}, estado)
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["preco_pix"] == str((await _esperado(amb, 6400)).total_pago)


async def test_modelo_com_uma_unica_opcao_esta_definido() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 12"}, _pedidos(1))
    assert r.conteudo["status"] == "preco"


async def test_primeiro_pedido_vago_pergunta_sem_preco() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16"}, _pedidos(1))
    c = r.conteudo
    assert c["bloqueado"] is True
    assert c["status"] == "bloqueado"
    assert c["faltam"] == ["capacidade"] and "proxima_pergunta" not in c
    sem_valores(c)


async def test_sem_pedido_e_sem_produto_tambem_bloqueia() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16"}, _pedidos(0))
    assert r.conteudo["bloqueado"] is True


async def test_com_data_prevista_e_troca_nao_perguntada_o_passo_e_a_troca() -> None:
    amb = await _amb()
    estado = replace(_pedidos(1), ficha=VAZIO.ficha.com(data_prevista_compra=date(2026, 12, 5)))
    saida = await ferramenta_preco.FERRAMENTAS[0].handler(IPHONE_13, estado, amb.ctx)
    texto = saida.conteudo["frase_reserva"].rstrip()
    assert "?" not in texto and texto.endswith(".")
    assert saida.passo is not None
    assert saida.passo.passo is Passo.TROCA  # spec 037: a troca vem depois do preco


async def test_modelo_fora_da_loja_devolve_erro() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "Nokia 3310"}, _pedidos(2))
    assert r.erro


async def test_sem_item_disponivel_para_o_pedido_devolve_erro() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 16", "capacidade": "512GB"}, _pedidos(2)
    )
    assert r.erro


async def test_nao_altera_o_estado() -> None:
    amb = await _amb()
    estado = _pedidos(2)
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16"}, estado)
    assert r.estado == estado


def test_definicao_nao_estrita_com_os_campos() -> None:
    definicoes = {d.nome: d for d in CatalogoFerramentas().definicoes()}
    definicao = definicoes["consultar_preco"]
    assert not definicao.estrita
    assert set(definicao.esquema_json["properties"]) == {
        "modelo",
        "capacidade",
        "condicao",
        "parcelas",
        "forma",
        "entrada_pct",
        "entrada",
    }


@pytest.mark.parametrize("pedidos", [0, 1, 2, 5])
async def test_bloqueado_nunca_traz_valor(pedidos: int) -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 13"}, _pedidos(pedidos))
    if r.conteudo.get("bloqueado"):
        sem_valores(r.conteudo)


def _com_orcamento(valor: str, estado: EstadoAtendimento) -> EstadoAtendimento:
    return replace(estado, ficha=estado.ficha.com(orcamento_max=Dinheiro(Decimal(valor))))


async def test_orcamento_abaixo_de_tudo_nao_passa_preco_e_indica_recomendar() -> None:
    """#109: com orcamento na ficha, a busca do preco filtra antes do LLM."""
    amb = await _amb()
    estado = _com_orcamento("5000", _pedidos(2))
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB"}, estado
    )
    assert r.conteudo["acima_do_orcamento"] is True
    assert "6.200" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert "recomendar_aparelho" in r.conteudo["instrucao"]


async def test_orcamento_deixa_so_o_que_cabe_na_faixa() -> None:
    amb = await _amb()
    estado = _com_orcamento("5400", _pedidos(2))
    r = await amb.rodar(
        "consultar_preco", {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB"}, estado
    )
    texto = json.dumps(r.conteudo, ensure_ascii=False)
    assert "acima_do_orcamento" not in r.conteudo
    # R$ 5.400 + 15% = R$ 6.210: so o seminovo Azul de R$ 6.200 cabe (a opcao "um pouco acima");
    # o produto fica definido e sai o preco exato
    assert "6.200" in r.conteudo["frase_reserva"]
    assert "a partir de" not in r.conteudo["frase_reserva"].lower()
    assert "6.400" not in texto and "7.800" not in texto


# --- #110: formato do metodo (garantia da loja e um destaque em negrito) ----------------------


async def _com_garantia(amb: Ambiente, garantia: str | None) -> None:
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, garantia=garantia))


async def test_frase_reserva_sem_garantia_cadastrada_nao_fala_de_garantia() -> None:
    amb = await _amb()
    await _com_garantia(amb, None)
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    assert "garantia" not in r.conteudo["frase_reserva"].lower()


async def test_frase_reserva_inclui_a_garantia_da_loja_quando_cadastrada() -> None:
    amb = await _amb()
    await _com_garantia(amb, "90 dias no seminovo.")
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    texto = r.conteudo["frase_reserva"]
    assert "garantia da loja (90 dias no seminovo)" in texto
    # os pontos positivos vem antes do valor: tudo numa frase so
    assert texto.index("garantia") < texto.index("à vista")
    assert "?" not in texto


async def test_frase_reserva_destaca_so_o_valor_a_vista_em_negrito() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    texto = r.conteudo["frase_reserva"]
    pix = (await _esperado(amb, 2399)).total_pago
    assert f"*{pix}*" in texto
    assert texto.count("*") == 2  # no maximo um destaque por mensagem
    # o JSON estruturado (o que o LLM repete em outros formatos) continua sem marcador
    assert r.conteudo["preco_pix"] == str(pix)


@pytest.mark.parametrize("registro", ["informal", "giria"])
async def test_frase_reserva_mais_leve_para_cliente_informal(registro: str) -> None:
    """4a rodada real: o juiz reprovou o rapport pela frase formal do preco com cliente informal."""
    amb = await _amb()
    estado = _pedidos(1, replace(VAZIO, registro_cliente=registro))
    texto = (await amb.rodar("consultar_preco", IPHONE_13, estado)).conteudo["frase_reserva"]
    assert texto.startswith("Esse iPhone 13")
    assert "sai por" not in texto and "parcelamos" not in texto
    assert "?" not in texto


async def test_frase_reserva_neutro_continua_igual() -> None:
    amb = await _amb()
    texto = (await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))).conteudo["frase_reserva"]
    assert texto.startswith("O iPhone 13") and "sai por" in texto


# --- spec 010: parcela pedida pela maior taxa, sem bandeira ---------------------------------------

IPHONE_16 = {"modelo": "iPhone 16", "capacidade": "128GB", "condicao": "novo"}


async def test_parcelas_pedidas_sem_bandeira() -> None:
    """Teste do dono (2026-12-05): o cliente de parcelamento pediu 10x e ficou sem valor. Com o
    aparelho definido, sem bandeira nem data, o 10x sai pela maior taxa, sem pedir a bandeira."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_16 | {"parcelas": 10}, _pedidos(1))
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "preco"
    esperado = await _esperado(amb, 4830, 10)
    assert c["parcelamento"] == {
        "parcelas": 10,
        "valor_parcela": str(esperado.valor_parcela),
        "limitada_ao_maximo": False,
    }
    texto = c["frase_reserva"]
    assert f"10x de até {esperado.valor_parcela}" in texto
    assert "bandeira" not in json.dumps(c, ensure_ascii=False).lower()
    # a conta pela maior taxa nunca fica abaixo da Mastercard
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    cfg = await amb.casos.obter_preco(amb.loja_id)
    assert cfg is not None
    mastercard = calcular_pagamento(
        Dinheiro(Decimal(4830)),
        Dinheiro.zero(),
        Dinheiro.zero(),
        Credito(10, Bandeira.MASTERCARD),
        cfg.regras,
        taxas,
    )
    assert esperado.valor_parcela >= mastercard.valor_parcela


async def test_parcelas_acima_do_maximo_diz_o_maximo_da_loja() -> None:
    amb = await _amb()
    cfg = await amb.casos.obter_preco(amb.loja_id)
    assert cfg is not None
    maximo = cfg.regras.max_parcelas
    assert maximo == 18
    r = await amb.rodar("consultar_preco", IPHONE_16 | {"parcelas": 24}, _pedidos(1))
    assert not r.erro, r.conteudo
    esperado = await _esperado(amb, 4830, maximo)
    parc = r.conteudo["parcelamento"]
    assert parc["parcelas"] == maximo
    assert parc["valor_parcela"] == str(esperado.valor_parcela)
    assert parc["limitada_ao_maximo"] is True
    texto = r.conteudo["frase_reserva"]
    assert f"até {maximo}x" in texto
    assert str(esperado.valor_parcela) in texto
    assert "24x de" not in texto


async def test_sem_parcelas_pedidas_usa_o_maximo_pela_maior_taxa() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_16, _pedidos(1))
    esperado = await _esperado(amb, 4830, 18)
    parc = r.conteudo["parcelamento"]
    assert parc == {
        "parcelas": 18,
        "valor_parcela": str(esperado.valor_parcela),
        "limitada_ao_maximo": False,
    }
    assert f"até 18x de {esperado.valor_parcela}" in r.conteudo["frase_reserva"]


async def test_parcelas_pedidas_em_loja_sem_credito_nao_oferece_parcelamento() -> None:
    amb = await _amb()
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    chave = atual.chave_pix
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=True,
            aceita_debito=True,
            aceita_credito=False,
            chave_pix_tipo=chave.tipo.value if chave else None,
            chave_pix=chave.chave if chave else None,
            chave_pix_favorecido=chave.favorecido if chave else None,
        ),
    )
    r = await amb.rodar("consultar_preco", IPHONE_16 | {"parcelas": 10}, _pedidos(1))
    assert r.conteudo["parcelamento"] is None
    assert "parcel" not in r.conteudo["frase_reserva"]


async def test_parcelas_invalidas_devolvem_erro() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IPHONE_16 | {"parcelas": 0}, _pedidos(1))
    assert r.erro


async def test_sem_capacidade_ignorada_o_primeiro_pedido_continua_bloqueado() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16"}, _pedidos(1))
    assert r.conteudo["status"] == "bloqueado"


# --- #253: juros, debito e pagamento misto ----------------------------------------------------

ITENS_4000 = [item("IP14-128-PRETO", "iPhone 14", 128, "Preto", 4000, 2)]
IPHONE_14 = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}


async def _amb4000(**regras: Any) -> Ambiente:
    amb = await criar_ambiente(ITENS_4000)
    if regras:
        await amb.casos.atualizar_preco(amb.loja_id, _entrada_preco(**regras))
    return amb


def _entrada_preco(**mudancas: Any) -> EntradaPreco:
    from dataclasses import replace as trocar

    return trocar(PRECO, **mudancas)


async def _proposta(amb: Ambiente, forma: Any, preco: int = 4000) -> Any:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    return calcular_pagamento(Dinheiro(Decimal(preco)), zero, zero, forma, cfg.regras, taxas)


async def test_cartao_traz_parcela_e_total_do_codigo() -> None:
    amb = await _amb4000()
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "parcelas": 10}, _pedidos(1))
    assert not r.erro, r.conteudo
    esperado = await _proposta(amb, Credito(10))
    cartao = r.conteudo["cartao"]
    assert cartao["parcelas"] == 10
    assert cartao["valor_parcela"] == str(esperado.valor_parcela)
    assert cartao["total"] == str(esperado.total_pago)
    assert cartao["sem_juros"] is False
    assert "sem juros" not in r.conteudo["frase_reserva"]


async def test_sem_repasse_da_taxa_sai_sem_juros_no_dado_e_no_texto() -> None:
    amb = await _amb4000(repassa_taxa=False)
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "parcelas": 10}, _pedidos(1))
    cartao = r.conteudo["cartao"]
    assert cartao["sem_juros"] is True
    assert cartao["valor_parcela"] == str(Dinheiro(Decimal(400)))
    assert cartao["total"] == str(Dinheiro(Decimal(4000)))
    assert "sem juros" in r.conteudo["frase_reserva"]


async def test_cartao_sem_credito_nao_traz_o_bloco() -> None:
    amb = await _amb4000()
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    chave = atual.chave_pix
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=True,
            aceita_debito=True,
            aceita_credito=False,
            chave_pix_tipo=chave.tipo.value if chave else None,
            chave_pix=chave.chave if chave else None,
            chave_pix_favorecido=chave.favorecido if chave else None,
        ),
    )
    r = await amb.rodar("consultar_preco", IPHONE_14, _pedidos(1))
    assert "cartao" not in r.conteudo


async def test_debito_com_desconto_de_3_por_cento() -> None:
    amb = await _amb4000(regra_debito="desconto", desconto_debito_pct=Decimal(3))
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "forma": "debito"}, _pedidos(1))
    assert not r.erro, r.conteudo
    assert r.conteudo["debito"]["valor"] == str(Dinheiro(Decimal("3880.00")))
    texto = r.conteudo["frase_reserva"]
    assert "R$ 3.880,00" in texto and "débito" in texto
    assert texto.count("*") == 2  # um destaque so
    assert "?" not in texto


async def test_debito_vem_em_toda_consulta_quando_a_loja_aceita() -> None:
    amb = await _amb4000()  # padrao: com taxa, a loja repassa
    r = await amb.rodar("consultar_preco", IPHONE_14, _pedidos(1))
    esperado = await _proposta(amb, Debito())
    assert r.conteudo["debito"] == {"valor": str(esperado.total_pago)}


async def test_loja_sem_debito_nao_traz_o_bloco() -> None:
    amb = await _amb4000()
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    chave = atual.chave_pix
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=True,
            aceita_debito=False,
            aceita_credito=True,
            chave_pix_tipo=chave.tipo.value if chave else None,
            chave_pix=chave.chave if chave else None,
            chave_pix_favorecido=chave.favorecido if chave else None,
        ),
    )
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "forma": "debito"}, _pedidos(1))
    assert "debito" not in r.conteudo
    assert r.conteudo["debito_recusado"]
    assert "R$" not in r.conteudo["debito_recusado"]


async def test_misto_metade_no_pix_sem_desconto_e_o_resto_parcelado() -> None:
    amb = await _amb4000()
    r = await amb.rodar(
        "consultar_preco", {**IPHONE_14, "forma": "misto", "entrada_pct": 50}, _pedidos(1)
    )
    assert not r.erro, r.conteudo
    misto = r.conteudo["misto"]
    assert misto["entrada_pix"] == str(Dinheiro(Decimal(2000)))
    cfg = await amb.casos.obter_preco(amb.loja_id)
    assert cfg is not None
    n = cfg.regras.max_parcelas
    esperado = await _proposta(amb, EntradaMaisCredito(Dinheiro(Decimal(2000)), n))
    assert misto["parcelas"] == n
    assert misto["valor_parcela"] == str(esperado.valor_parcela)
    texto = r.conteudo["frase_reserva"]
    assert "R$ 2.000,00" in texto and str(esperado.valor_parcela) in texto
    assert "misto_recusado" not in r.conteudo


async def test_misto_com_valor_e_parcelas_pedidas() -> None:
    amb = await _amb4000()
    r = await amb.rodar(
        "consultar_preco",
        {**IPHONE_14, "forma": "misto", "entrada": "1.000,00", "parcelas": 6},
        _pedidos(1),
    )
    esperado = await _proposta(amb, EntradaMaisCredito(Dinheiro(Decimal(1000)), 6))
    misto = r.conteudo["misto"]
    assert misto["entrada_pix"] == str(Dinheiro(Decimal(1000)))
    assert misto["parcelas"] == 6
    assert misto["valor_parcela"] == str(esperado.valor_parcela)


async def test_misto_loja_que_nao_aceita_devolve_recusado() -> None:
    amb = await _amb4000(aceita_entrada_mais_cartao=False)
    r = await amb.rodar(
        "consultar_preco", {**IPHONE_14, "forma": "misto", "entrada_pct": 50}, _pedidos(1)
    )
    assert not r.erro, r.conteudo
    assert r.conteudo["misto_recusado"] == "a loja não divide o pagamento"
    assert "misto" not in r.conteudo
    assert "R$ 2.000" not in r.conteudo["frase_reserva"]


async def test_misto_com_entrada_maior_que_o_preco_vira_pix_total() -> None:
    amb = await _amb4000()
    r = await amb.rodar(
        "consultar_preco", {**IPHONE_14, "forma": "misto", "entrada": "4500"}, _pedidos(1)
    )
    assert not r.erro, r.conteudo
    assert "misto" not in r.conteudo
    assert r.conteudo["sugestao_pix_total"] == r.conteudo["preco_pix"]
    assert "Pix" in r.conteudo["frase_reserva"]


async def test_misto_sem_entrada_pede_o_percentual_ou_o_valor() -> None:
    amb = await _amb4000()
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "forma": "misto"}, _pedidos(1))
    assert r.erro


async def test_misto_com_percentual_e_valor_juntos_e_erro() -> None:
    amb = await _amb4000()
    r = await amb.rodar(
        "consultar_preco",
        {**IPHONE_14, "forma": "misto", "entrada_pct": 50, "entrada": "1000"},
        _pedidos(1),
    )
    assert r.erro


async def test_forma_desconhecida_e_erro() -> None:
    amb = await _amb4000()
    r = await amb.rodar("consultar_preco", {**IPHONE_14, "forma": "boleto"}, _pedidos(1))
    assert r.erro


async def test_forma_sem_produto_definido_nao_vaza_valor() -> None:
    amb = await criar_ambiente(ITENS)
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 16", "forma": "debito"}, _pedidos(1))
    assert r.conteudo["bloqueado"] is True
    sem_valores(r.conteudo)


async def _com_garantias(
    amb: Ambiente, antiga: str | None, novo: str | None, semi: str | None
) -> None:
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(
        amb.loja_id,
        replace(perfil, garantia=antiga, garantia_novo=novo, garantia_seminovo=semi),
    )


async def test_frase_reserva_usa_a_garantia_do_seminovo_sem_texto_antigo() -> None:
    """Revisao do PR #255 (rodada 1): so os campos novos preenchidos e o preco saia sem garantia."""
    amb = await _amb()
    await _com_garantias(amb, None, "1 ano", "90 dias")
    r = await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))
    assert "garantia da loja (90 dias)" in r.conteudo["frase_reserva"]


async def test_frase_reserva_prefere_a_garantia_do_tipo_ao_texto_antigo() -> None:
    """Revisao do PR #255 (rodada 1): o preco repetia o texto antigo e contradizia o FAQ."""
    amb = await _amb()
    await _com_garantias(amb, "30 dias", "1 ano", "180 dias")
    texto = (await amb.rodar("consultar_preco", IPHONE_13, _pedidos(1))).conteudo["frase_reserva"]
    assert "garantia da loja (180 dias)" in texto
    assert "30 dias" not in texto
