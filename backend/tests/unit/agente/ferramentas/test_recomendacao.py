"""Orcamento e recomendacao consultiva (#109): ferramentas, filtros, aviso e upgrade."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.turno import ContextoTurno, marca_pedida
from app.application.config.entradas import EntradaLinhaEstoque
from app.application.config.modelos import PerfilLoja
from app.domain.escolha import Oferecido
from app.domain.estoque import Condicao
from app.domain.valores import Dinheiro, ModeloAparelho
from app.infra.seed_data.estoque import ESTOQUE as ESTOQUE_SEED
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    HOJE,
    Ambiente,
    criar_ambiente,
    item,
)
from tests.unit.application.agente.apoio_processar import chamada, criar_cenario, texto

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO

# Com R$ 2.500: principal o 13 128GB preto (R$ 2.499), acima o 13 256GB e abaixo o 12.
ITENS = [
    item("IP12-128", "iPhone 12", 128, "Preto", 1999, 1, SEMI, 85),
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
    item("IP13-128-PRETO", "iPhone 13", 128, "Preto", 2499, 1, SEMI, 92),
    item("IP13-256", "iPhone 13", 256, "Estelar", 2799, 1, SEMI, 86),
    item("IP14-128", "iPhone 14", 128, "Meia-noite", 2999, 2, SEMI, 90),
    item("IP15-128", "iPhone 15", 128, "Rosa", 4199, 3),
    item("IP16-128", "iPhone 16", 128, "Preto", 4830, 5),
    item("IP16-256", "iPhone 16", 256, "Branco", 5430, 2),
]
IPHONE_13 = {"modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}


def din(valor: int | str) -> Dinheiro:
    return Dinheiro.de(valor)


async def _amb(itens: Any = None) -> Ambiente:
    return await criar_ambiente(ITENS if itens is None else itens)


def _json(c: dict[str, Any]) -> str:
    return json.dumps(c, ensure_ascii=False)


async def _ate_a_ficha(
    amb: Ambiente,
    orcamento: str | None = None,
    sku_cor: str = "Azul",
    compra: dict[str, Any] | None = None,
) -> Any:
    """registrar_interesse -> consultar_estoque -> sem troca -> compra -> calcular_proposta."""
    produto = {"modelo": "iPhone 13", "capacidade": "128GB", "cor": sku_cor}
    estado, rs = await amb.seq(
        VAZIO,
        ("registrar_interesse", {**produto, "orcamento_max": orcamento, "uso": "fotos"}),
        ("consultar_estoque", {**produto, "condicao": "seminovo"}),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", compra or COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    assert all(not r.erro for r in rs), [r.conteudo for r in rs]
    return estado, rs[-1].conteudo


# --- registrar_interesse(orcamento_max, uso) ---------------------------------------------------


async def test_registrar_interesse_grava_orcamento_e_uso_na_ficha() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_interesse",
        {**IPHONE_13, "orcamento_max": "até 2.500", "uso": "fotos e vídeos"},
        VAZIO,
    )
    assert not r.erro, r.conteudo
    assert r.estado.ficha.orcamento_max == din(2500)
    assert r.estado.ficha.uso == "fotos e vídeos"


async def test_registrar_interesse_aceita_2_5_mil_e_numero() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_interesse", {**IPHONE_13, "orcamento_max": "2,5 mil"}, VAZIO)
    assert r.estado.ficha.orcamento_max == din(2500)
    r = await amb.rodar("registrar_interesse", {**IPHONE_13, "orcamento_max": 3000}, VAZIO)
    assert r.estado.ficha.orcamento_max == din(3000)


async def test_registrar_interesse_sem_orcamento_mantem_o_da_ficha() -> None:
    amb = await _amb()
    r1 = await amb.rodar(
        "registrar_interesse", {**IPHONE_13, "orcamento_max": "2500", "uso": "fotos"}, VAZIO
    )
    r2 = await amb.rodar(
        "registrar_interesse", {**IPHONE_13, "orcamento_max": None, "uso": None}, r1.estado
    )
    assert r2.estado.ficha.orcamento_max == din(2500) and r2.estado.ficha.uso == "fotos"


async def test_sem_limite_apaga_o_orcamento() -> None:
    amb = await _amb()
    r1 = await amb.rodar("registrar_interesse", {**IPHONE_13, "orcamento_max": "2500"}, VAZIO)
    r2 = await amb.rodar(
        "registrar_interesse", {**IPHONE_13, "orcamento_max": "sem limite"}, r1.estado
    )
    assert not r2.erro and r2.estado.ficha.orcamento_max is None


async def test_orcamento_ilegivel_e_erro_para_o_modelo_corrigir() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_interesse", {**IPHONE_13, "orcamento_max": "barato"}, VAZIO)
    assert r.erro and "orcamento_max" in r.conteudo["erro"]
    assert r.estado == VAZIO


async def test_orcamento_nao_cria_pendencia_e_nao_derruba_a_confirmacao_do_item() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    assert estado.confirmacao is not None
    r = await amb.rodar("registrar_interesse", {**IPHONE_13, "uso": "fotos"}, estado)
    assert r.estado.ficha.interesse.sku_estoque_confirmado == "IP13-128-AZUL"


# --- recomendar_aparelho -----------------------------------------------------------------------


async def test_presente_com_foto_ate_2500_recomenda_tres_opcoes_sem_perguntar_o_modelo() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "recomendar_aparelho",
        {"orcamento_max": "R$ 2.500", "uso": "fotos; presente para a filha de 15 anos"},
        VAZIO,
    )
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "ok"
    assert c["principal"]["sku"] == "IP13-128-PRETO"
    assert c["principal"]["preco_pix"] == "R$ 2.499,00"
    assert c["principal"]["motivo"]
    assert c["acima"]["sku"] == "IP13-256"
    assert c["acima"]["preco_pix"] == "R$ 2.799,00"
    assert c["acima"]["acima_do_orcamento"] is True
    assert c["acima"]["diferenca"] == "R$ 300,00"
    assert c["abaixo"]["sku"] == "IP12-128"
    assert c["abaixo"]["diferenca"] == "R$ 500,00"
    assert "upsell" not in c
    # o 1o valor do resultado e o do principal (o eval repete o 1o "R$")
    assert _json(c).split("R$")[1].startswith(" 2.499,00")


async def test_frase_reserva_lista_as_opcoes_em_topicos_sem_ponto_e_virgula() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500", "uso": "fotos"}, VAZIO)
    c = r.conteudo
    texto = c["frase_reserva"]
    linhas = texto.split("\n")
    assert "R$ 2.500" in linhas[0]
    topicos = [linha for linha in linhas if linha.startswith("• ")]
    assert len(topicos) == 3
    principal, acima, abaixo = topicos
    assert "iPhone 13 128GB seminovo" in principal and "*R$ 2.499,00*" in principal
    assert "128GB para guardar as fotos" in principal  # o motivo, ligado ao uso
    assert "iPhone 13 256GB seminovo" in acima and "*R$ 2.799,00*" in acima
    assert "dobro" in acima and "passa um pouco do que você comentou" in acima
    assert "iPhone 12 128GB seminovo" in abaixo and "*R$ 1.999,00*" in abaixo
    assert ";" not in texto
    assert linhas[-1].endswith(".") and "?" not in texto  # so fatos: a pergunta e do objetivo
    # todo valor do texto existe na saida da ferramenta (o eval confere)
    import re

    restante = _json({k: v for k, v in c.items() if k != "frase_reserva"})
    for valor in re.findall(r"R\$ [\d.]+,\d{2}", texto):
        assert valor in restante
    assert "suas palavras" in c["instrucao"] and "preco_pix" in c["instrucao"]


async def test_frase_reserva_so_com_o_principal_nao_vira_lista() -> None:
    amb = await _amb([item("IP12-128", "iPhone 12", 128, "Preto", 1999, 1, SEMI, 85)])
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500"}, VAZIO)
    texto = r.conteudo["frase_reserva"]
    assert "acima" not in r.conteudo and "abaixo" not in r.conteudo
    assert "*R$ 1.999,00*" in texto and texto.endswith(".") and "?" not in texto
    assert "•" not in texto and ";" not in texto


async def test_frase_reserva_acima_do_orcamento_diz_com_honestidade() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 1.000", "uso": "fotos"}, VAZIO)
    texto = r.conteudo["frase_reserva"]
    assert "R$ 1.000" in texto and "*R$ 1.999,00*" in texto
    assert "cliente" not in texto  # nao repete o motivo escrito para a IA
    assert texto.endswith(".") and "?" not in texto and ";" not in texto


async def test_recomendacao_grava_orcamento_e_uso_mas_nao_confirma_item() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500", "uso": "fotos"}, VAZIO)
    ficha = r.estado.ficha
    assert ficha.orcamento_max == din(2500) and ficha.uso == "fotos"
    assert ficha.interesse.sku_estoque_confirmado is None and ficha.interesse.modelo is None


async def test_recomendacao_usa_orcamento_e_uso_ja_registrados_na_ficha() -> None:
    amb = await _amb()
    r1 = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 13", "orcamento_max": "2500", "uso": "fotos"},
        VAZIO,
    )
    r2 = await amb.rodar("recomendar_aparelho", {}, r1.estado)
    assert not r2.erro, r2.conteudo
    assert r2.conteudo["principal"]["sku"] == "IP13-128-PRETO"


IGNOROU_O_ORCAMENTO = EstadoAtendimento(perguntas_anteriores=("orcamento",))


async def test_sem_orcamento_pergunta_o_orcamento_sem_citar_valores() -> None:
    """Na 1a vez (a pergunta do orcamento ainda nao foi feita) a IA pergunta, sem sugerir."""
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"uso": "fotos"}, VAZIO)
    assert not r.erro
    assert r.conteudo["status"] == "precisa_orcamento"
    assert "R$" not in _json(r.conteudo) and "principal" not in r.conteudo
    assert r.estado.ficha.uso == "fotos"


async def test_pergunta_de_outro_assunto_nao_libera_a_sugestao() -> None:
    amb = await _amb()
    estado = EstadoAtendimento(perguntas_anteriores=("cor", "capacidade"))
    r = await amb.rodar("recomendar_aparelho", {}, estado)
    assert r.conteudo["status"] == "precisa_orcamento"


async def test_orcamento_ignorado_sugere_os_tres_iphones_mais_em_conta() -> None:
    """Spec 010: o cliente ignorou a pergunta do orcamento; a IA nao pergunta de novo, sugere.
    Spec 024: "mais em conta" so quando o cliente pediu algo barato."""
    amb = await _amb()
    amb.ctx = replace(amb.ctx, fala_do_cliente="quero um iPhone mais em conta")
    r = await amb.rodar("recomendar_aparelho", {"uso": "fotos"}, IGNOROU_O_ORCAMENTO)

    assert not r.erro
    assert r.conteudo["status"] == "sugestao_de_entrada"
    modelos = [o["modelo"] for o in r.conteudo["opcoes"]]
    assert modelos == ["iPhone 12", "iPhone 13", "iPhone 14"]  # os mais em conta, um por modelo
    assert [o["sku"] for o in r.conteudo["opcoes"]] == ["IP12-128", "IP13-128-AZUL", "IP14-128"]
    assert r.conteudo["opcoes"][0]["preco_pix"] == "R$ 1.999,00"
    pronto = r.conteudo["frase_reserva"]
    assert pronto.count("•") == 3
    assert "R$ 1.999" in pronto and "R$ 2.399" in pronto and "R$ 2.999" in pronto
    assert "investir" not in pronto and "orçamento" not in pronto.lower()
    assert "proxima_pergunta" not in r.conteudo
    assert r.estado.ficha.uso == "fotos"
    assert r.estado.ficha.orcamento_max is None  # nao inventa orcamento


async def test_orcamento_ignorado_respeita_a_condicao_pedida() -> None:
    amb = await _amb()
    amb.ctx = replace(amb.ctx, fala_do_cliente="algo barato")
    r = await amb.rodar("recomendar_aparelho", {"condicao": "novo"}, IGNOROU_O_ORCAMENTO)
    assert [o["modelo"] for o in r.conteudo["opcoes"]] == ["iPhone 15", "iPhone 16"]


async def test_orcamento_ignorado_e_sem_estoque_avisa() -> None:
    amb = await _amb([])
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)
    assert r.conteudo["status"] == "sem_estoque"


async def test_orcamento_ilegivel_na_recomendacao_e_erro() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "não sei"}, VAZIO)
    assert r.erro and "orcamento_max" in r.conteudo["erro"]


async def test_nada_dentro_do_orcamento_avisa_com_honestidade() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 1.000", "uso": "fotos"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "acima_do_orcamento"
    assert c["principal"]["sku"] == "IP12-128"  # o mais barato do estoque
    assert c["principal"]["preco_pix"] == "R$ 1.999,00"
    assert "acima" not in c and "abaixo" not in c
    assert "orçamento" in c["aviso"]


async def test_condicao_pedida_filtra_a_recomendacao() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "recomendar_aparelho", {"orcamento_max": "5000", "condicao": "novo", "uso": None}, VAZIO
    )
    assert r.conteudo["principal"]["sku"] == "IP16-128"
    assert r.conteudo["principal"]["condicao"] == "novo"


async def test_recomendacao_so_olha_o_estoque_vivo() -> None:
    """Sem estoque do modelo na fonte viva, ele nao e recomendado."""
    amb = await _amb([i for i in ITENS if i.sku != "IP13-128-PRETO"])
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500", "uso": "fotos"}, VAZIO)
    assert r.conteudo["principal"]["sku"] == "IP13-128-AZUL"


# --- a busca filtra antes do LLM ---------------------------------------------------------------


async def test_consultar_estoque_nao_oferece_alem_de_15_por_cento_do_orcamento() -> None:
    amb = await _amb()
    r1 = await amb.rodar(
        "registrar_interesse", {"modelo": "iPhone 16", "orcamento_max": "4500"}, VAZIO
    )
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone 16"}, r1.estado)
    assert not r.erro, r.conteudo
    # R$ 4.500 + 15% = R$ 5.175: o 128GB (R$ 4.830, a opcao "um pouco acima") entra e o 256GB
    # (R$ 5.430) nao; so sobra o 128GB, que e oferecido (spec 059: ele ainda nao escolheu)
    assert r.conteudo["etapa"] == "opcao_unica"
    assert r.conteudo["opcao"]["sku"] == "IP16-128"
    assert "256GB" not in _json(r.conteudo)


async def test_consultar_estoque_com_tudo_acima_do_orcamento_nao_lista_nada() -> None:
    amb = await _amb()
    r1 = await amb.rodar(
        "registrar_interesse", {"modelo": "iPhone 16", "orcamento_max": "3000"}, VAZIO
    )
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone 16"}, r1.estado)
    c = r.conteudo
    assert not r.erro
    assert c["acima_do_orcamento"] is True and c["total_opcoes"] == 0
    assert "opcoes" not in c and "capacidades" not in c and "cores" not in c
    assert "recomendar_aparelho" in c["instrucao"]
    assert r.estado.ficha.interesse.sku_estoque_confirmado is None


async def test_consultar_estoque_sem_orcamento_nao_filtra_nada() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone 16"}, VAZIO)
    assert r.conteudo["etapa"] == "capacidades"
    assert "acima_do_orcamento" not in r.conteudo


# --- aviso quando o parcelado estoura o orcamento ----------------------------------------------


async def test_parcelado_acima_do_orcamento_traz_o_aviso_com_valores_do_codigo() -> None:
    amb = await _amb()
    _, c = await _ate_a_ficha(amb, orcamento="R$ 2.500")
    forma = c["forma_escolhida"]
    assert Dinheiro.de(forma["total_pago"]) > din(2500)  # 12x com taxa passa do teto
    pix = next(a["valor_a_vista"] for a in c["alternativas"] if "valor_a_vista" in a)
    esperado = (
        f"No cartão em 12x o total fica {forma['total_pago']}, acima dos R$ 2.500 que você "
        f"comentou; no Pix fica {pix}."
    )
    assert c["aviso_orcamento"] == esperado
    # o cliente le o aviso na ficha (a resposta do turno), antes da pergunta final
    msg = c["mensagem_ao_cliente"]
    assert esperado in msg
    assert msg.rstrip().endswith("Está tudo certo para eu confirmar seu pedido?")
    assert msg.index(esperado) < msg.index("Está tudo certo")


async def test_parcelado_dentro_do_orcamento_nao_tem_aviso() -> None:
    amb = await _amb()
    _, c = await _ate_a_ficha(amb, orcamento="R$ 10.000")
    assert "aviso_orcamento" not in c
    assert "comentou" not in c["mensagem_ao_cliente"]


async def test_sem_orcamento_na_ficha_nao_tem_aviso() -> None:
    amb = await _amb()
    _, c = await _ate_a_ficha(amb, orcamento=None)
    assert "aviso_orcamento" not in c


async def test_pix_acima_do_orcamento_tambem_avisa() -> None:
    amb = await _amb()
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    estado, c = await _ate_a_ficha(amb, orcamento="R$ 5.000", compra=pix)
    assert "aviso_orcamento" not in c
    estado = replace(estado, ficha=estado.ficha.com(orcamento_max=din(2000)))
    r = await amb.rodar("calcular_proposta", {}, estado)
    assert r.conteudo["aviso_orcamento"] == (
        "No Pix o total fica R$ 2.399,00, acima dos R$ 2.000 que você comentou."
    )


# --- sugerir_upgrade ---------------------------------------------------------------------------


async def _diferenca_por_parcela(amb: Ambiente, estado: EstadoAtendimento, sku: str) -> Dinheiro:
    antes = (await amb.rodar("calcular_proposta", {}, estado)).conteudo["forma_escolhida"]
    r = await amb.rodar("confirmar_item", {"sku": sku}, estado)
    depois = (await amb.rodar("calcular_proposta", {}, r.estado)).conteudo["forma_escolhida"]
    return Dinheiro.de(depois["valor_parcela"]) - Dinheiro.de(antes["valor_parcela"])


async def test_upgrade_antes_da_ficha_e_recusado() -> None:
    amb = await _amb()
    r = await amb.rodar("sugerir_upgrade", {}, VAZIO)
    assert r.erro and "ficha" in r.conteudo["erro"]
    assert not r.estado.upgrade_oferecido


async def test_upgrade_depois_da_ficha_devolve_a_diferenca_calculada_pelo_codigo() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    assert not r.erro, r.conteudo
    up = r.conteudo["upgrade"]
    assert up["sku"] == "IP13-256" and up["capacidade"] == "256GB"
    dif = await _diferenca_por_parcela(amb, estado, "IP13-256")
    assert up["diferenca"] == f"+{dif} por parcela em 12x"
    assert up["motivo"]
    assert r.estado.upgrade_oferecido is True
    mostrado = r.estado.ultimo_mostrado  # o upgrade e o ultimo aparelho mostrado (spec 073)
    assert mostrado is not None and mostrado["sku"] == "IP13-256"


async def test_upgrade_nao_mexe_na_ficha_nem_na_confirmacao() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    assert r.estado.ficha == estado.ficha
    assert r.estado.confirmacao == estado.confirmacao and r.estado.acordo == estado.acordo


async def test_segundo_upgrade_na_mesma_conversa_e_recusado() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    r1 = await amb.rodar("sugerir_upgrade", {}, estado)
    r2 = await amb.rodar("sugerir_upgrade", {}, r1.estado)
    assert r2.erro and "já" in r2.conteudo["erro"]


async def test_upgrade_no_pix_mostra_a_diferenca_no_pix() -> None:
    amb = await _amb()
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    estado, _ = await _ate_a_ficha(amb, compra=pix)
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    assert r.conteudo["upgrade"]["diferenca"] == "+R$ 400,00 no Pix"


async def test_upgrade_respeita_o_orcamento() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb, orcamento="R$ 2.500")
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    assert not r.erro
    assert r.conteudo["upgrade"] is None
    assert r.estado.upgrade_oferecido is False


async def test_upgrade_sem_candidato_devolve_nulo() -> None:
    amb = await _amb()
    produto = {"modelo": "iPhone 16", "capacidade": "256GB", "cor": "Branco"}
    estado, rs = await amb.seq(
        VAZIO,
        ("registrar_interesse", produto),
        ("consultar_estoque", produto),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    assert not rs[-1].erro, rs[-1].conteudo
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    assert not r.erro and r.conteudo["upgrade"] is None


async def test_upgrade_depois_do_pedido_confirmado_e_recusado() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    r = await amb.rodar("sugerir_upgrade", {}, replace(estado, pedido_confirmado=True))
    assert r.erro


async def test_aceitar_o_upgrade_refaz_a_ficha_com_o_item_novo() -> None:
    amb = await _amb()
    estado, _ = await _ate_a_ficha(amb)
    r = await amb.rodar("sugerir_upgrade", {}, estado)
    sku = r.conteudo["upgrade"]["sku"]
    estado, rs = await amb.seq(
        r.estado, ("confirmar_item", {"sku": sku}), ("calcular_proposta", {})
    )
    assert estado.ficha.interesse.sku_estoque_confirmado == "IP13-256"
    assert "256GB" in rs[-1].conteudo["mensagem_ao_cliente"]
    assert estado.upgrade_oferecido is True and estado.confirmacao is not None


# --- orquestrador com FakeLLM: ficha -> upgrade aceito -> nova ficha ---------------------------


def _chamadas(*itens: tuple[str, str, dict[str, Any] | None]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(i, n, e) for i, n, e in itens])


async def test_orquestrador_ficha_upgrade_aceito_nova_ficha() -> None:
    produto = {"modelo": "iPhone 13", "capacidade": "128GB", "cor": "Azul"}
    roteiro = [
        _chamadas(
            ("a1", "registrar_interesse", {**produto, "uso": "fotos"}),
            ("a2", "consultar_estoque", {**produto, "condicao": "seminovo"}),
            ("a3", "registrar_usado", {"tem_troca": False}),
            ("a4", "registrar_compra", COMPRA_HOJE_12X),
            ("a5", "calcular_proposta", None),
        ),
        texto("Vamos prosseguir com essa oferta?"),
        _chamadas(("a6", "calcular_proposta", None)),
        texto("Aqui está a ficha."),
        # turno 2: o cliente topa ver uma opcao melhor
        _chamadas(("b1", "sugerir_upgrade", None)),
        texto("O 256GB guarda o dobro de fotos; fica um pouco mais por parcela. Quer ver?"),
        # turno 3: aceitou
        _chamadas(("c1", "confirmar_item", {"sku": "IP13-256"}), ("c2", "calcular_proposta", None)),
        texto("Vamos prosseguir com essa oferta?"),
        _chamadas(("c3", "calcular_proposta", None)),
        texto("Ficha nova."),
    ]
    c = await criar_cenario(roteiro)
    c.amb.ctx.estoque._fonte._itens[c.loja_id] = list(ITENS)  # type: ignore[attr-defined]

    await c.turno(
        "quero o iphone 13 128 azul seminovo pra fotos, sem troca, 12x no mastercard, hoje"
    )
    await c.turno("sim")
    assert c.canal.textos[1].startswith("Confere seu pedido:") and "128GB" in c.canal.textos[1]

    await c.turno("sim, mas o que mais você tem?")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.upgrade_oferecido is True
    assert estado.ficha.interesse.sku_estoque_confirmado == "IP13-128-AZUL"

    await c.turno("quero esse")
    await c.turno("sim")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.interesse.sku_estoque_confirmado == "IP13-256"
    assert c.canal.textos[-1].startswith("Confere seu pedido:") and "256GB" in c.canal.textos[-1]
    assert estado.confirmacao is not None and not estado.pedido_confirmado


def test_catalogo_oferece_as_duas_ferramentas_novas() -> None:
    nomes = [d.nome for d in CatalogoFerramentas().definicoes()]
    assert "recomendar_aparelho" in nomes and "sugerir_upgrade" in nomes


# --- marca pedida e "mais em conta" so a pedido (spec 024) ------------------------------------

MOTO = ModeloAparelho.de("Moto G34", "Motorola")
ITENS_MIX = [
    *ITENS,
    replace(item("MOTO-G34", "iPhone 13", 128, "Azul", 900), modelo=MOTO),
]


async def _com_fala(fala: str, itens: Any = None) -> Ambiente:
    amb = await _amb(itens)
    moto = EntradaLinhaEstoque(
        sku="MOTO-G34",
        marca="Motorola",
        modelo="Moto G34",
        capacidade_gb=128,
        cor="Azul",
        condicao="novo",
        preco_pix=Decimal(900),
        quantidade=2,
        bateria_pct=None,
    )
    await amb.casos.atualizar_estoque(
        amb.loja_id, [*ESTOQUE_SEED, moto]
    )  # a loja trabalha o modelo
    amb.ctx = replace(amb.ctx, fala_do_cliente=fala)
    return amb


async def test_um_iphone_bom_sem_orcamento_nao_oferece_mais_em_conta_nem_outra_marca() -> None:
    """Rodada 4 (2026-12-09): quem pediu "um iPhone bom" (sem falar de preco, depois de ignorar a
    pergunta do orcamento) recebeu um Moto G34 e "as opcoes mais em conta"."""
    amb = await _com_fala("quero um iPhone bom", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)

    assert not r.erro and r.conteudo["status"] == "sugestao_de_entrada"
    assert all(o["modelo"].startswith("iPhone") for o in r.conteudo["opcoes"])
    pronto = r.conteudo["frase_reserva"]
    assert "Moto" not in pronto and "em conta" not in pronto
    assert "em conta" not in r.conteudo["instrucao"]
    assert "1.999" not in pronto and "900" not in pronto  # nao e a lista dos mais baratos


async def test_pedido_de_algo_mais_em_conta_traz_os_mais_baratos() -> None:
    amb = await _com_fala("quero algo mais em conta", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)

    assert r.conteudo["status"] == "sugestao_de_entrada"
    assert [o["sku"] for o in r.conteudo["opcoes"]][0] == "MOTO-G34"
    assert "em conta" in r.conteudo["frase_reserva"]


async def test_pedido_de_iphone_barato_so_traz_iphones_baratos() -> None:
    amb = await _com_fala("tem iphone barato?", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)
    assert [o["modelo"] for o in r.conteudo["opcoes"]] == ["iPhone 12", "iPhone 13", "iPhone 14"]


async def test_marca_da_ficha_vale_sem_a_marca_na_fala() -> None:
    amb = await _com_fala("tanto faz", ITENS_MIX)
    ficha = VAZIO.ficha.com_interesse(modelo=ModeloAparelho.de("iPhone 13"))
    estado = replace(IGNOROU_O_ORCAMENTO, ficha=ficha)
    r = await amb.rodar("recomendar_aparelho", {}, estado)
    assert all(o["modelo"].startswith("iPhone") for o in r.conteudo["opcoes"])


async def test_recomendacao_com_orcamento_so_da_marca_pedida() -> None:
    amb = await _com_fala("quero um iPhone até 1.000", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "1000"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "acima_do_orcamento"  # o Moto de R$ 900 cabe, mas ele pediu iPhone
    assert c["principal"]["modelo"] == "iPhone 12"
    assert "Moto" not in c["frase_reserva"]


async def test_marca_pedida_sem_estoque_diz_que_nao_tem_e_o_passo_e_a_marca() -> None:
    amb = await _com_fala("quero um Samsung", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert not r.erro and r.conteudo["status"] == "sem_marca"
    assert r.conteudo["marca"] == "Samsung" and r.conteudo["marca_nome"] == "Samsung"
    assert "frase_reserva" not in r.conteudo and "texto_pronto" not in r.conteudo
    assert "R$" not in str(r.conteudo)  # nao lista outra marca


async def test_marca_pedida_sem_estoque_avisa_tambem_sem_orcamento() -> None:
    amb = await _com_fala("quero um Samsung", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)
    assert r.conteudo["status"] == "sem_marca"
    assert r.conteudo["marca_nome"] == "Samsung" and "frase_reserva" not in r.conteudo


@pytest.mark.parametrize(
    "fala",
    [
        "tenho um Samsung A10 velho e quero um celular novo até 2500",
        "trabalho de moto, quero um celular até 2500",
        "quero gastar um poco menos, até 2500",
    ],
)
async def test_marca_do_usado_ou_palavra_solta_nao_vira_marca_pedida(fala: str) -> None:
    """Revisao do PR #410 (2026-12-11): a marca do aparelho da troca ("tenho um Samsung") e
    palavras soltas ("moto", "poco") viravam marca pedida e o cliente ouvia "Não temos Samsung
    agora" sem ter pedido Samsung."""
    amb = await _com_fala(fala, ITENS)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert not r.erro and r.conteudo["status"] != "sem_marca"


@pytest.mark.parametrize("fala", ["quero um iPhone usado até 1.000", "tem um iPhone até 1.000?"])
async def test_marca_pedida_com_usado_ou_tem_um_continua_so_a_marca(fala: str) -> None:
    """Revisao do PR #410, rodada 2 (2026-12-11): a primeira correção da marca descartava a
    oração com "usado"/"tem um" e o cliente que pediu iPhone recebia o Moto G34."""
    amb = await _com_fala(fala, ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "1000"}, VAZIO)
    assert not r.erro
    assert "Moto" not in str(r.conteudo)


async def test_marca_pedida_com_tem_um_sem_estoque_avisa() -> None:
    """Revisao do PR #410, rodada 2: "tem um samsung até 2500?" listava iPhones."""
    amb = await _com_fala("tem um samsung até 2500?", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert r.conteudo["status"] == "sem_marca"


async def test_marca_dada_na_troca_nao_vira_marca_pedida() -> None:
    """Revisao do PR #410, rodada 3 (2026-12-11): "dou um iPhone 11 na troca e quero um
    Samsung" listava iPhones para quem pediu Samsung."""
    amb = await _com_fala("dou um iPhone 11 na troca e quero um Samsung até 2500", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert r.conteudo["status"] == "sem_marca"
    assert r.conteudo["marca_nome"] == "Samsung"


async def test_marca_pedida_na_troca_do_meu_continua_valendo() -> None:
    """Revisao do PR #410, rodada 4 (2026-12-11): "quero um Samsung na troca do meu iPhone"
    perdia as duas marcas e listava iPhones para quem pediu Samsung."""
    amb = await _com_fala("quero um Samsung na troca do meu iPhone, até 2500", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert r.conteudo["status"] == "sem_marca"
    assert r.conteudo["marca_nome"] == "Samsung"


async def test_ambigua_pede_escolha() -> None:
    """SCRUM-139: "iphone ou samsung, qual vale mais a pena?" (duas marcas, nada que as separe):
    o código não escolhe a primeira da lista e não lista aparelho; o passo é a marca (spec 052)."""
    amb = await _com_fala("iphone ou samsung, qual vale mais a pena?", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)

    assert not r.erro and r.conteudo["status"] == "pedir_marca"
    assert r.conteudo["marcas"] == ["Apple", "Samsung"]
    assert "frase_reserva" not in r.conteudo
    assert "R$" not in str(r.conteudo)  # nenhum aparelho listado
    assert r.estado.ficha.orcamento_max == din(2500)  # o orçamento dito não se perde


async def test_ambigua_pede_escolha_tambem_sem_orcamento() -> None:
    amb = await _com_fala("iphone ou samsung?", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {}, IGNOROU_O_ORCAMENTO)
    assert r.conteudo["status"] == "pedir_marca"


async def test_marca_do_usado_na_fala_nao_vira_sem_marca() -> None:
    """SCRUM-139 (#418): "uso iphone e quero um samsung" tratava Apple como a pedida."""
    amb = await _com_fala("eu uso iphone e quero um samsung", ITENS_MIX)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    assert r.conteudo["status"] == "sem_marca" and r.conteudo["marca"] == "Samsung"


SAMSUNG_CARO = EntradaLinhaEstoque(
    sku="SAMS-S24U",
    marca="Samsung",
    modelo="Galaxy S24 Ultra",
    capacidade_gb=256,
    cor="Preto",
    condicao="novo",
    preco_pix=Decimal(6500),
    quantidade=2,
    bateria_pct=None,
)


def _linha(sku: str, marca: str, modelo: str, gb: int, cor: str, preco: int) -> EntradaLinhaEstoque:
    return EntradaLinhaEstoque(
        sku=sku,
        marca=marca,
        modelo=modelo,
        capacidade_gb=gb,
        cor=cor,
        condicao="novo",
        preco_pix=Decimal(preco),
        quantidade=2,
        bateria_pct=None,
    )


async def _loja_com_poucos_iphones() -> Ambiente:
    """So 2 modelos de iPhone: sem a marca, a sugestao de entrada completa a lista com o Samsung
    (as marcas sem ordem de lancamento vem depois dos iPhones, pelo maior preco)."""
    amb = await _com_fala("", ITENS_MIX)
    await amb.casos.atualizar_estoque(
        amb.loja_id,
        [
            _linha("IP12", "Apple", "iPhone 12", 128, "Preto", 1999),
            _linha("IP13", "Apple", "iPhone 13", 128, "Azul", 2499),
            _linha("MOTO-G34", "Motorola", "Moto G34", 128, "Azul", 900),
            SAMSUNG_CARO,
        ],
    )
    return amb


async def _turno_do_cliente(amb: Ambiente, fala: str, estado: EstadoAtendimento) -> Any:
    """Como o turno real: o gancho `marca_pedida` roda antes das ferramentas, com a fala."""
    ctx_turno = ContextoTurno(
        loja_id=amb.loja_id,
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=(fala,),
        hoje=HOJE,
        agora=datetime(2026, 12, 18, 15, 0, tzinfo=UTC),
    )
    amb.ctx = replace(amb.ctx, fala_do_cliente=fala)
    return (await marca_pedida.processar(ctx_turno, estado)).estado


async def test_so_a_marca_vale_nos_turnos_seguintes_com_orcamento() -> None:
    """EQ-464 (revisao do PR #498): "quero um iPhone" so com a marca nao entra na ficha (nenhum
    modelo); no turno seguinte ("até 1000") a fala nao tinha marca e a IA recomendou o Moto G34."""
    amb = await _com_fala("", ITENS_MIX)
    estado = await _turno_do_cliente(amb, "quero um iPhone", VAZIO)
    r = await amb.rodar("consultar_estoque", {"modelo": "iPhone"}, estado)
    assert not r.erro  # so a marca (spec 062): o resultado manda recomendar_aparelho
    r = await amb.rodar("recomendar_aparelho", {}, r.estado)
    assert r.conteudo["status"] == "precisa_orcamento"

    estado = await _turno_do_cliente(amb, "até 1000", r.estado)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "1000"}, estado)

    assert not r.erro and "Moto" not in str(r.conteudo)
    assert r.conteudo["principal"]["modelo"].startswith("iPhone")


async def test_so_a_marca_vale_na_sugestao_de_entrada_quando_ignora_o_orcamento() -> None:
    amb = await _loja_com_poucos_iphones()
    estado = await _turno_do_cliente(amb, "quero um iPhone", VAZIO)
    estado = replace(estado, perguntas_anteriores=("orcamento",))  # perguntou e ele ignorou
    estado = await _turno_do_cliente(amb, "tanto faz", estado)
    r = await amb.rodar("recomendar_aparelho", {}, estado)

    assert r.conteudo["status"] == "sugestao_de_entrada"
    assert all(o["modelo"].startswith("iPhone") for o in r.conteudo["opcoes"])
    assert "Samsung" not in r.conteudo["frase_reserva"]


async def test_marca_dita_na_1a_mensagem_vale_no_turno_do_uso() -> None:
    """Caso de 2026-12-18: "to procurando uma sugestao de iphone para minha mae" (1a mensagem) e,
    duas mensagens depois, "mais pra trabalho mesmo": a IA chamou recomendar_aparelho direto e a
    fala do turno nao tinha a marca, entao a lista vinha com todas as marcas."""
    amb = await _loja_com_poucos_iphones()
    estado = await _turno_do_cliente(
        amb, "to procurando uma sugestao de iphone para minha mae", VAZIO
    )
    estado = await _turno_do_cliente(amb, "mais pra trabalho mesmo", estado)
    r = await amb.rodar(
        "recomendar_aparelho",
        {"uso": "trabalho"},
        replace(estado, perguntas_anteriores=("orcamento",)),
    )

    assert r.conteudo["status"] == "sugestao_de_entrada"
    assert all(o["modelo"].startswith("iPhone") for o in r.conteudo["opcoes"])


async def test_modelo_da_ficha_tem_prioridade_sobre_a_marca_pedida() -> None:
    amb = await _com_fala("tanto faz", ITENS_MIX)
    ficha = VAZIO.ficha.com_interesse(modelo=ModeloAparelho.de("Moto G34", "Motorola"))
    estado = replace(IGNOROU_O_ORCAMENTO, ficha=ficha, marca_pedida="Apple")
    r = await amb.rodar("recomendar_aparelho", {}, estado)
    assert all(o["modelo"].startswith("Moto") for o in r.conteudo["opcoes"])


async def test_cor_em_portugues_na_recomendacao_e_no_upgrade() -> None:
    """Spec 037: toda cor mostrada a IA passa por `cor_ao_cliente` ("Pink" vira "rosa")."""
    itens = [
        item("IP13-128-PINK", "iPhone 13", 128, "Pink", 2399),
        item("IP13-256-PINK", "iPhone 13", 256, "Pink", 2799),
    ]
    amb = await criar_ambiente(itens)
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500", "uso": "fotos"}, VAZIO)
    assert not r.erro, r.conteudo
    assert r.conteudo["principal"]["cor"] == "rosa"

    produto = {"modelo": "iPhone 13", "capacidade": "128GB", "cor": "Pink"}
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", produto),
        ("consultar_estoque", produto),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    up = await amb.rodar("sugerir_upgrade", {}, estado)
    assert not up.erro, up.conteudo
    assert up.conteudo["upgrade"]["cor"] == "rosa"


async def test_condicao_da_ficha_vale_sem_condicao_na_entrada() -> None:
    """Spec 062 (EQ-469): "iPhone seminovo" e depois o orcamento: so aparecem seminovos."""
    itens = [*ITENS, item("IP13-NOVO", "iPhone 13", 128, "Branco", 2450, 2)]
    amb = await _amb(itens)
    ficha = VAZIO.ficha
    estado = replace(VAZIO, ficha=replace(ficha, interesse=replace(ficha.interesse, condicao=SEMI)))
    entrada = {"orcamento_max": "R$ 2.500", "condicao": None}
    r = await amb.rodar("recomendar_aparelho", entrada, estado)
    assert not r.erro, r.conteudo
    texto = _json(r.conteudo)
    assert '"novo"' not in texto
    assert "seminovo" in texto
    sem_ficha = await amb.rodar("recomendar_aparelho", entrada, VAZIO)
    assert '"novo"' in _json(sem_ficha.conteudo)


async def test_condicao_da_entrada_vence_a_da_ficha() -> None:
    amb = await _amb()
    ficha = VAZIO.ficha
    estado = replace(VAZIO, ficha=replace(ficha, interesse=replace(ficha.interesse, condicao=SEMI)))
    entrada = {"orcamento_max": "R$ 5.000", "condicao": "novo"}
    r = await amb.rodar("recomendar_aparelho", entrada, estado)
    assert not r.erro, r.conteudo
    assert '"seminovo"' not in _json(r.conteudo)


# --- aparelhos oferecidos (spec 069, EQ-528) ----------------------------------------------------


async def test_recomendacao_grava_os_oferecidos_na_ordem_da_instrucao() -> None:
    """Principal, acima e abaixo, nessa ordem, com a posicao 1..n (caso real de 2026-12-19: o
    "primeiro" e o aparelho que a IA listou primeiro)."""
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500", "uso": "fotos"}, VAZIO)
    oferecidos = [Oferecido.de_dict(d) for d in r.estado.oferecidos]
    assert [(o.sku, o.posicao) for o in oferecidos] == [
        ("IP13-128-PRETO", 1),
        ("IP13-256", 2),
        ("IP12-128", 3),
    ]
    principal = oferecidos[0]
    assert (principal.modelo, principal.capacidade_gb, principal.condicao, principal.cor) == (
        "iPhone 13",
        128,
        Condicao.SEMINOVO,
        "Preto",
    )
    assert principal.preco_pix == Decimal("2499.00")


async def test_nova_recomendacao_substitui_os_oferecidos() -> None:
    amb = await _amb()
    r1 = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500"}, VAZIO)
    r2 = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 5.000"}, r1.estado)
    assert {d["sku"] for d in r2.estado.oferecidos} != {d["sku"] for d in r1.estado.oferecidos}
    assert [d["posicao"] for d in r2.estado.oferecidos] == list(
        range(1, len(r2.estado.oferecidos) + 1)
    )


async def test_recomendacao_sem_orcamento_nao_mexe_nos_oferecidos() -> None:
    amb = await _amb()
    r1 = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500"}, VAZIO)
    r2 = await amb.rodar(
        "recomendar_aparelho",
        {"orcamento_max": None},
        replace(r1.estado, ficha=r1.estado.ficha.com(orcamento_max=None)),
    )
    assert r2.conteudo["status"] == "precisa_orcamento"
    assert r2.estado.oferecidos == r1.estado.oferecidos
