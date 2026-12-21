"""`registrar_usado`: estimativa da troca e diferenca a pagar (spec 010, T4; spec 015, T3).

Spec 010 (2026-12-05): o valor saia assim que modelo e capacidade eram conhecidos. Caso real de
2026-12-07 (spec 015): isso repetiu "Pela tabela, seu iPhone 11 256GB vale ate R$ 1.050,00 [...]
Com a troca, o iPhone 16 Pro Max fica a partir de R$ 3.950,00" em 5 respostas seguidas. Decisao do
dono: o valor da troca e o preco com troca saem UMA vez, no fim da avaliacao (tela, traseira,
carcaca e bateria informadas). Antes, so o maximo sem avarias, e so se o cliente pedir.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import usado
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha
from app.domain.pagamento import PixDinheiro, calcular_pagamento, parcela_ate
from app.domain.proximo_passo import Passo
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
)

ITENS = [
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 5000),
    item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
    item("IP15-256-PRETO", "iPhone 15", 256, "Preto", 4800),
    item("IP11-64-PRETO", "iPhone 11", 64, "Preto", 1000),
]
USADO_13 = {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"}
COMPLETO = {
    **USADO_13,
    "tela_danificada": False,
    "traseira_danificada": False,
    "carcaca_marcada": False,
    "bateria_pct": 90,
}


def _linha(modelo: str, capacidade: int, valor: int) -> EntradaLinhaTroca:
    return EntradaLinhaTroca(
        marca="Apple",
        modelo=modelo,
        capacidade_gb=capacidade,
        valor_sem_detalhes=Decimal(valor),
        desconto_tela=Decimal(380),
        desconto_tela_sem=False,
        desconto_traseira=Decimal(200),
        desconto_traseira_sem=False,
        desconto_carcaca=Decimal(150),
        desconto_carcaca_sem=False,
        desconto_bateria=Decimal(100),
        desconto_bateria_sem=False,
        limite_bateria_pct=80,
    )


async def _amb(*linhas: EntradaLinhaTroca, mostrar: bool = True) -> Ambiente:
    """`mostrar=True` e a opcao da loja ligada ("como hoje"); a loja nova nasce desmarcada."""
    amb = await criar_ambiente(ITENS)
    await amb.casos.atualizar_troca(amb.loja_id, linhas or (_linha("iPhone 13", 128, 2000),))
    await mostrar_valor_da_troca(amb, mostrar)
    return amb


def _estado_com_aparelho(
    sku: str | None = "IP16-128-PRETO", *, data: bool = True, **interesse: Any
) -> EstadoAtendimento:
    """O cliente ja disse para quando e a compra (`data=True`): o preco com a troca pode sair."""
    campos: dict[str, Any] = {
        "modelo": ModeloAparelho.de("iPhone 16"),
        "capacidade": None,
        "sku_estoque_confirmado": sku,
        **interesse,
    }
    ficha = Ficha().com_interesse(**campos)
    if data:
        ficha = ficha.com(data_prevista_compra=date(2026, 12, 20))
    return EstadoAtendimento(ficha=ficha)


async def _pix_e_parcela(amb: Ambiente, preco: int, troca: int) -> tuple[Dinheiro, Any]:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    proposta = calcular_pagamento(
        Dinheiro(Decimal(preco)), zero, Dinheiro(Decimal(troca)), PixDinheiro(), cfg.regras, taxas
    )
    base = (Dinheiro(Decimal(preco)) - Dinheiro(Decimal(troca))).nao_negativo()
    return proposta.total_pago, parcela_ate(base, cfg.regras, taxas)


async def test_avaliacao_aberta_so_traz_o_maximo_sem_avarias() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", USADO_13, EstadoAtendimento())
    assert not r.erro, r.conteudo
    est = r.conteudo["estimativa_troca"]
    assert est["maximo_sem_avarias"] == "R$ 2.000,00"
    assert "texto_pronto" not in est and "frase_reserva" not in est
    assert "valor" not in est and "diferenca" not in est
    assert "só se o cliente perguntar" in est["instrucao"]
    # o que falta na ficha continua como fato; a pergunta e do objetivo do turno (spec 052)
    assert r.conteudo["faltam"] and "proxima_pergunta" not in r.conteudo


async def test_aberta_com_aparelho_definido_nao_traz_diferenca_nem_preco_com_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", USADO_13, _estado_com_aparelho())
    est = r.conteudo["estimativa_troca"]
    assert set(est) == {"maximo_sem_avarias", "instrucao"}
    assert "R$ 3" not in str(est)


@pytest.mark.parametrize(
    "campos",
    [
        {"tela_danificada": False},
        {"tela_danificada": False, "traseira_danificada": False},
        {"tela_danificada": False, "traseira_danificada": False, "carcaca_marcada": False},
        {"tela_danificada": False, "traseira_danificada": False, "bateria_pct": 90},
    ],
)
async def test_aberta_em_qualquer_etapa_do_caso_real_nunca_traz_texto_pronto(
    campos: dict[str, Any],
) -> None:
    """Caso real de 2026-12-07: capacidade, tela, traseira e carcaca nao trazem valor da troca."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", {**USADO_13, **campos}, _estado_com_aparelho())
    est = r.conteudo["estimativa_troca"]
    assert "texto_pronto" not in est
    assert "mensagem" not in est


async def test_maximo_sem_avarias_ignora_o_que_o_cliente_ja_contou() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {**USADO_13, "tela_danificada": True}, EstadoAtendimento()
    )
    assert r.conteudo["estimativa_troca"]["maximo_sem_avarias"] == "R$ 2.000,00"


async def test_fechada_traz_o_bloco_completo_uma_vez() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, EstadoAtendimento())
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert est["valor"] == "R$ 2.000,00"
    assert est["usado"] == "iPhone 13 128GB"  # o nome do usado, para a IA escrever a frase
    assert "texto_pronto" not in est and "mensagem" not in est
    assert "troca_vira_desconto" not in est
    # a frase da pré-análise saiu da estimativa (decisão do dono, 2026-12-19): nem dado, nem reserva
    texto = est["frase_reserva"]
    assert "R$ 2.000,00" in texto
    assert "pré-análise" not in texto and "pré-análise" not in str(est)
    assert "Essa é uma" not in texto
    assert "suas palavras" in est["instrucao"] or "com as suas" in est["instrucao"]


async def test_fechada_sem_pergunta_no_texto_e_o_passo_da_proxima_pendencia() -> None:
    """Spec 052: a estimativa deixa de terminar com a pergunta do estado; ela vira o `passo`."""
    amb = await _amb()
    saida = await usado.FERRAMENTAS[0].handler(
        COMPLETO, _estado_com_aparelho(capacidade=Capacidade(128)), amb.ctx
    )
    texto = saida.conteudo["estimativa_troca"]["frase_reserva"]
    assert "?" not in texto and texto.endswith(".")
    assert "proxima_pergunta" not in saida.conteudo
    assert saida.passo is not None
    assert saida.passo.passo is Passo.PAGAMENTO_TIPO


async def test_fechada_com_defeito_desconta() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado",
        {**COMPLETO, "tela_danificada": True, "bateria_pct": 79},
        EstadoAtendimento(),
    )
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert est["valor"] == "R$ 1.520,00"


async def test_fechada_e_ja_dita_so_traz_os_valores() -> None:
    """A estimativa ja saiu (`estimativa_troca_dita`): nada de texto pronto para colar de novo."""
    amb = await _amb()
    estado = replace(_estado_com_aparelho(), estimativa_troca_dita=True)
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 2.000,00"
    assert est["diferenca"] is not None
    assert "texto_pronto" not in est and "mensagem" not in est
    assert "não repita" in est["instrucao"]


async def test_a_ferramenta_nao_marca_a_estimativa_como_dita() -> None:
    """Quem marca e o gancho `preco_pedido`, quando o texto sai (a ferramenta nao sabe se saiu)."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho())
    assert r.estado.estimativa_troca_dita is False


async def test_diferenca_com_preco_conhecido() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {**COMPLETO, "tela_danificada": True}, _estado_com_aparelho()
    )
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 1.620,00"
    pix, parcela = await _pix_e_parcela(amb, 5000, 1620)
    assert parcela is not None
    dif = est["diferenca"]
    assert dif["pix"] == str(pix)
    assert dif["parcelas"] == parcela.parcelas
    assert dif["valor_parcela"] == str(parcela.valor_parcela)
    assert "texto_pronto" not in est
    texto = est["frase_reserva"]
    assert str(pix) in texto
    assert f"até {parcela.parcelas}x de {parcela.valor_parcela}" in texto


async def test_diferenca_com_produto_definido_de_preco_unico() -> None:
    """Sem SKU confirmado, mas o modelo tem uma capacidade e um preco so: o preco e conhecido."""
    amb = await _amb()
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"), capacidade=None, sku_estoque_confirmado=None
    )
    estado = EstadoAtendimento(ficha=ficha.com(data_prevista_compra=date(2026, 12, 20)))
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    pix, _ = await _pix_e_parcela(amb, 5000, 2000)
    assert r.conteudo["estimativa_troca"]["diferenca"]["pix"] == str(pix)


async def test_sem_preco_unico_nao_ha_diferenca() -> None:
    """iPhone 15 tem 128GB e 256GB com precos diferentes e nada confirmado: sem diferenca."""
    amb = await _amb()
    estado = EstadoAtendimento(
        ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15"), capacidade=None)
    )
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    assert r.conteudo["estimativa_troca"]["diferenca"] is None


async def test_troca_maior_que_o_aparelho_diferenca_zero() -> None:
    amb = await _amb(_linha("iPhone 13", 128, 2000))
    estado = _estado_com_aparelho(
        sku="IP11-64-PRETO", modelo=ModeloAparelho.de("iPhone 11"), capacidade=None
    )
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    est = r.conteudo["estimativa_troca"]
    # a tabela diz R$ 2.000, mas a troca nunca passa do aparelho de R$ 1.000 (spec 029)
    assert est["valor"] == "R$ 1.000,00"
    assert est["limitada_ao_preco_de_venda"] is True
    dif = est["diferenca"]
    assert dif["pix"] == str(Dinheiro.zero())
    assert dif["parcelas"] is None and dif["valor_parcela"] is None
    assert dif["troca_cobre_o_aparelho"] is True
    assert "cobre" in est["frase_reserva"]
    assert "-" not in est["frase_reserva"]


async def test_fora_da_tabela_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado",
        {"tem_troca": True, "modelo": "iPhone 14", "capacidade": "128GB"},
        EstadoAtendimento(),
    )
    assert "estimativa_troca" not in r.conteudo
    assert r.conteudo["troca"]["status"] == "nao_aceito"


async def test_avaliacao_na_loja_sem_estimativa() -> None:
    """Peca trocada: o valor sai na loja, sem estimativa (comportamento atual)."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", {**USADO_13, "peca_trocada": True}, EstadoAtendimento())
    assert "estimativa_troca" not in r.conteudo
    assert r.estado.ficha.tem_troca is True


async def test_so_modelo_sem_capacidade_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "registrar_usado", {"tem_troca": True, "modelo": "iPhone 13"}, EstadoAtendimento()
    )
    assert "estimativa_troca" not in r.conteudo


async def test_sem_troca_sem_estimativa() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", {"tem_troca": False}, EstadoAtendimento())
    assert "estimativa_troca" not in r.conteudo


async def test_texto_leve_e_formal() -> None:
    amb = await _amb()
    formal = _estado_com_aparelho()
    leve = replace(formal, registro_cliente="informal")
    entrada = {**COMPLETO, "tela_danificada": True}
    texto_formal = (await amb.rodar("registrar_usado", entrada, formal)).conteudo[
        "estimativa_troca"
    ]["frase_reserva"]
    texto_leve = (await amb.rodar("registrar_usado", entrada, leve)).conteudo["estimativa_troca"][
        "frase_reserva"
    ]
    assert "à vista no Pix" in texto_formal
    assert "à vista" not in texto_leve and "no Pix ou " in texto_leve
    assert len(texto_leve) < len(texto_formal)


async def test_diferenca_com_estado_completo_e_valor_fechado() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho())
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert "a partir de" not in est["frase_reserva"]


# --- spec 028, T4: preco com troca so com a data; valor do usado conforme a opcao da loja ---------


async def test_regressao_2026_12_11_estimativa_sem_data_nao_traz_o_preco_com_a_troca() -> None:
    """Caso real de 2026-12-11 (anonimizado): iPhone 12 128GB na troca (pre-analise R$ 1.030,00) e
    iPhone 15 Pro Max 256GB seminovo; a estimativa saiu "com a troca, R$ 3.470,00 no Pix ou 18x de
    R$ 224,86" ANTES de a cliente dizer a data da compra, e a IA pediu a data logo depois."""
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho(data=False))
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert est["diferenca"] is None
    texto = est["frase_reserva"]
    assert "Com a troca" not in texto and "com a troca" not in texto
    assert "R$ 3" not in texto and "R$ 5" not in texto  # nenhum preco do aparelho
    assert "parcel" not in texto.lower()
    # a data da compra e o assunto seguinte: o passo, nao o fim do texto
    assert "?" not in texto and "proxima_pergunta" not in r.conteudo


async def test_estimativa_com_a_data_traz_o_preco_com_a_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho(data=True))
    est = r.conteudo["estimativa_troca"]
    assert est["diferenca"] is not None
    assert "Com a troca" in est["frase_reserva"]


async def test_cliente_que_nao_sabe_a_data_conta_como_data_dita() -> None:
    """ "Ainda nao sei" e resposta (mesma regra da trava de preco do aparelho)."""
    from app.domain.preferencia import CampoPreferencia

    amb = await _amb()
    estado = _estado_com_aparelho(
        data=False, sem_preferencia=frozenset({CampoPreferencia.DATA_COMPRA})
    )
    est = (await amb.rodar("registrar_usado", COMPLETO, estado)).conteudo["estimativa_troca"]
    assert est["diferenca"] is not None


async def test_sem_a_data_a_estimativa_ja_dita_tambem_nao_traz_a_diferenca() -> None:
    amb = await _amb()
    estado = replace(_estado_com_aparelho(data=False), estimativa_troca_dita=True)
    est = (await amb.rodar("registrar_usado", COMPLETO, estado)).conteudo["estimativa_troca"]
    assert est["diferenca"] is None


async def test_opcao_desmarcada_estimativa_nao_traz_o_valor_do_usado() -> None:
    amb = await _amb(mostrar=False)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho(data=False))
    est = r.conteudo["estimativa_troca"]
    texto = est["frase_reserva"]
    assert "R$ 2.000,00" not in texto and "pré-análise" not in texto
    assert "iPhone 13 128GB" in texto and "entra como desconto no valor final" in texto
    assert "valor" not in est  # nem a chave com o valor: a IA nao pode dizer o que nao sabe
    assert "R$ 2.000,00" not in str(est)
    assert est["troca_vira_desconto"] is True and est["usado"] == "iPhone 13 128GB"
    assert "?" not in texto


async def test_opcao_desmarcada_com_a_data_traz_so_o_valor_final_com_a_troca() -> None:
    amb = await _amb(mostrar=False)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho())
    est = r.conteudo["estimativa_troca"]
    pix, _ = await _pix_e_parcela(amb, 5000, 2000)
    texto = est["frase_reserva"]
    assert str(pix) in texto
    assert "R$ 2.000,00" not in texto and "R$ 2.000,00" not in str(est)
    assert est["diferenca"]["pix"] == str(pix)


async def test_opcao_desmarcada_troca_que_cobre_o_aparelho_nao_diz_o_valor() -> None:
    amb = await _amb(mostrar=False)
    estado = _estado_com_aparelho(
        sku="IP11-64-PRETO", modelo=ModeloAparelho.de("iPhone 11"), capacidade=None
    )
    est = (await amb.rodar("registrar_usado", COMPLETO, estado)).conteudo["estimativa_troca"]
    assert "cobre" in est["frase_reserva"]
    assert "R$ 2.000,00" not in est["frase_reserva"]


async def test_opcao_desmarcada_estimativa_ja_dita_tambem_esconde_o_valor() -> None:
    amb = await _amb(mostrar=False)
    estado = replace(_estado_com_aparelho(), estimativa_troca_dita=True)
    est = (await amb.rodar("registrar_usado", COMPLETO, estado)).conteudo["estimativa_troca"]
    assert "valor" not in est and "R$ 2.000,00" not in str(est)


async def test_opcao_desmarcada_se_o_cliente_perguntar_o_valor_sai() -> None:
    """Decisao do dono (2026-12-11): perguntou diretamente quanto vale o aparelho dele, a IA diz o
    valor da pre-analise."""
    amb = await _amb(mostrar=False)
    amb.ctx = replace(
        amb.ctx,
        fala_do_cliente="quanto vale o meu iPhone 13? tela, traseira, carcaça ok e bateria 90%",
    )
    estado = _estado_com_aparelho(data=False)
    estado = replace(estado, ficha=estado.ficha.com(tem_troca=True))
    r = await amb.rodar("registrar_usado", COMPLETO, estado)
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 2.000,00"
    assert "R$ 2.000,00" in est["frase_reserva"] and "pré-análise" not in est["frase_reserva"]
    # perguntar de novo com a estimativa ja dita: o valor tambem sai
    ja_dita = _estado_com_aparelho()
    ja_dita = replace(ja_dita, ficha=ja_dita.ficha.com(tem_troca=True), estimativa_troca_dita=True)
    est = (await amb.rodar("registrar_usado", COMPLETO, ja_dita)).conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 2.000,00"


async def test_opcao_marcada_traz_o_valor_do_usado_como_antes() -> None:
    amb = await _amb(mostrar=True)
    est = (await amb.rodar("registrar_usado", COMPLETO, _estado_com_aparelho(data=False))).conteudo[
        "estimativa_troca"
    ]
    assert est["valor"] == "R$ 2.000,00"
    assert "R$ 2.000,00" in est["frase_reserva"] and "pré-análise" not in est["frase_reserva"]
    assert "Com a troca" not in est["frase_reserva"]  # a data ainda falta
