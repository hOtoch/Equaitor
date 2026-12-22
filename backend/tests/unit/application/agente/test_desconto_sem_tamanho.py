"""Tamanho do desconto fora dos textos e do que a IA le (spec 077, EQ-610).

Caso real de 2026-12-22 (simulador, anonimizado): o cliente perguntou "se eu comprar a vista voces
fazem um desconto?" e a IA respondeu "Consigo liberar R$ 50,00 de desconto"; o preco no Pix caiu
R$ 47,50 (o desconto sai antes dos 5% do Pix). Decisao do dono: nada de dizer de quanto e o
desconto, so o valor final. O numero continua no rastro, no estado e no resumo do vendedor.

Ferramentas e ganchos reais, LLM fake.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import sem_tamanho_do_desconto
from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada
from app.application.handoff import montar_resumo_estruturado
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.valores import Dinheiro

from .apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    Ambiente,
    agendar,
    criar_ambiente,
    item,
    na_rodada,
)
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

VAZIO = EstadoAtendimento()
INTERESSE = {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB", "cor": "Preto"}
PIX_HOJE = {
    **dict.fromkeys(COMPRA_HOJE_12X),
    "data_prevista": "2026-11-20",
    "tipo_pagamento": "pix",
}
DAQUI_A_DOIS_MESES = {**PIX_HOJE, "data_prevista": "2027-01-20"}
MOSTRADO = {"sku": "IP15PM-256-SEMI", "preco_pix": "3470.00"}

_CHAVES_DO_DESCONTO = (
    "desconto_total",
    "desconto_liberado_agora",
    "desconto_aplicado",
    "desconto_liberado",
)


async def _ficha_mostrada(amb: Ambiente, *, antes: bool = False) -> Any:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
    )
    if antes:
        estado = replace(estado, desconto_pedido_antes=True)
    return await amb.rodar("calcular_proposta", {}, estado)


async def _acordo_com_desconto() -> tuple[str, str, EstadoAtendimento]:
    """A ficha com o desconto e a mensagem de fechamento, mais o estado no fim."""
    amb = await criar_ambiente()
    r = await _ficha_mostrada(amb)
    d = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "x"}, r.estado
    )
    f = await na_rodada(amb, "r3").rodar("calcular_proposta", {}, d.estado)
    sim = await na_rodada(amb, "r4", "sim").rodar("confirmar_pedido", {}, f.estado)
    com_retirada = await agendar(amb, sim.estado)
    fim = await na_rodada(amb, "r4", "sim").rodar("fechar_acordo", {}, com_retirada)
    assert not fim.erro, fim.conteudo
    return (
        f.conteudo["mensagem_ao_cliente"],
        fim.conteudo["mensagem_ao_cliente"],
        fim.estado,
    )


async def test_ficha_e_fechamento_dizem_so_o_valor_final() -> None:
    ficha, fechamento, estado = await _acordo_com_desconto()
    final = estado.ultima_proposta
    assert final is not None and final["desconto"]["total"] == "R$ 50,00"
    for msg in (ficha, fechamento):
        assert "desconto" not in msg.lower()
        assert "R$ 50,00" not in msg
        assert final["forma_escolhida"]["valor_parcela"] in msg


async def test_desconto_pedido_antes_da_ficha_nao_diz_o_valor() -> None:
    r = await _ficha_mostrada(await criar_ambiente(), antes=True)
    assert r.estado.desconto.liberado == Dinheiro(Decimal(50))
    msg = r.conteudo["mensagem_ao_cliente"]
    assert "desconto" not in msg.lower() and "R$ 50,00" not in msg


async def test_aviso_da_compra_antecipada_nao_diz_o_valor() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("registrar_compra", {"data_prevista": "2027-01-20"}, VAZIO)
    aviso = r.conteudo["desconto_oportunidade"]
    assert aviso["texto_pronto"].endswith(
        "você ganha uma condição especial, que já entra no valor final."
    )
    assert "R$" not in aviso["texto_pronto"]
    assert "não mude o valor" not in r.conteudo["mensagem_desconto"]


def test_filtro_tira_o_tamanho_do_desconto_em_qualquer_nivel() -> None:
    avaria = [{"problema": "tela trincada", "desconto": "R$ 300,00"}]
    original: dict[str, Any] = {
        "status": "ok",
        "desconto_total": "R$ 100,00",
        "desconto_liberado_agora": "R$ 50,00",
        "desconto": {"negociado": "R$ 100,00", "total": "R$ 100,00"},
        "troca": {"descontos_aplicados": avaria},
        "desconto_oportunidade": {"valor": "R$ 100,00", "texto_pronto": "condição especial"},
        "estimativa_troca": {"desconto_aplicado": "R$ 50,00", "preco_pix": "R$ 3.000,00"},
        "itens": [{"proposta": {"desconto": {"total": "R$ 1,00"}, "preco": "R$ 2,00"}}],
    }
    assert sem_tamanho_do_desconto(original) == {
        "status": "ok",
        # o desconto de avaria do usado nao e o da negociacao: fica
        "troca": {"descontos_aplicados": avaria},
        "desconto_oportunidade": {"texto_pronto": "condição especial"},
        "estimativa_troca": {"preco_pix": "R$ 3.000,00"},
        "itens": [{"proposta": {"preco": "R$ 2,00"}}],
    }
    # copia: o resultado original (o do rastro) nao muda
    assert original["desconto"]["total"] == "R$ 100,00"
    assert original["desconto_oportunidade"]["valor"] == "R$ 100,00"


async def test_resumo_do_vendedor() -> None:
    _, _, estado = await _acordo_com_desconto()
    resumo = montar_resumo_estruturado(
        estado, motivo="acordo_fechado", agora=datetime(2026, 11, 20, tzinfo=UTC)
    )
    assert resumo.desconto == Decimal("50.00")
    assert resumo.acordo is not None
    assert estado.acordo is not None and estado.acordo["desconto"]["total"] == "R$ 50,00"


# --- o turno inteiro --------------------------------------------------------------------------


async def _cenario(roteiro: list[Roteiro], rodadas: list[ResumoRodada]) -> Cenario:
    """Ficha no ar de um seminovo de R$ 3.470,00 no Pix; o observador guarda o rastro."""

    async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        rodadas.append(resumo)

    c = await criar_cenario(
        roteiro, ganchos=replace(ganchos_padrao_sem_abertura(), observador=observar)
    )
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [item("IP15PM-256-SEMI", "iPhone 15 Pro Max", 256, "Preto", 3470)]
    estado, _ = await c.amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE),
        ("consultar_estoque", INTERESSE),
        ("registrar_usado", {"tem_troca": False}),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, preco_mostrado=MOSTRADO))
    return c


def _chama(*chamadas: tuple[str, str, dict[str, Any]]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(i, nome, dados) for i, nome, dados in chamadas])


def _textos_do_sistema(c: Cenario, indice: int) -> str:
    return " ".join(
        b.texto
        for m in c.llm.chamadas[indice].mensagens
        if m.papel == "system"
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    )


def _diz_a_oferta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """A IA diz o valor da oferta: sem ele a resposta voltaria para ser reescrita (spec 077)."""
    oferta = next(r for r in resultados_json(mensagens[-1]) if r.get("status") == "oferta")
    return texto(f"{oferta['texto_pronto']} Vamos prosseguir com essa oferta?")


@pytest.mark.conversa
async def test_a_ia_nao_recebe_o_tamanho_do_desconto_e_o_rastro_fica_inteiro() -> None:
    rodadas: list[ResumoRodada] = []
    c = await _cenario(
        [
            _chama(
                ("a1", "registrar_compra", DAQUI_A_DOIS_MESES),
                ("a2", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"}),
                ("a3", "consultar_preco", INTERESSE),
                ("a4", "calcular_proposta", {}),
            ),
            _diz_a_oferta,
            texto("Claro, pode ver com calma. Vamos prosseguir com essa oferta?"),
        ],
        rodadas,
    )
    await c.turno("vou comprar dia 20/01 no pix, faz um desconto?")
    await c.turno("vou pensar um pouco")

    enviados = [
        r
        for chamada_llm in c.llm.chamadas
        for m in chamada_llm.mensagens
        for r in resultados_json(m)
    ]
    assert len(enviados) >= 4
    for resultado in enviados:
        assert sem_tamanho_do_desconto(resultado) == resultado
        assert not any(chave in str(resultado) for chave in _CHAVES_DO_DESCONTO)
        assert "'desconto':" not in str(resultado)

    brutos = {f["nome"]: f["saida"] for f in rodadas[0].ferramentas}
    assert brutos["registrar_compra"]["desconto_oportunidade"]["valor"]
    assert brutos["liberar_desconto"]["desconto_total"] == "R$ 50,00"
    assert brutos["liberar_desconto"]["desconto_liberado_agora"] == "R$ 50,00"
    assert brutos["consultar_preco"]["desconto_aplicado"] == "R$ 50,00"
    assert brutos["calcular_proposta"]["desconto"]["negociado"] == "R$ 50,00"

    # o estado do turno seguinte avisa do desconto sem o numero
    estado_do_turno = _textos_do_sistema(c, len(c.llm.chamadas) - 1)
    assert "Já há desconto no valor; não diga de quanto" in estado_do_turno
    assert "liberar_desconto" in estado_do_turno
    assert "R$ 50,00" not in estado_do_turno


_COM_O_TAMANHO = "Fica R$ 3.420,00 no Pix, já com os R$ 50,00 de desconto. Vamos fechar?"
_PEDE = ("a1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})


@pytest.mark.conversa
@pytest.mark.parametrize(
    "primeiro_turno",
    [
        [
            _chama(_PEDE),
            texto("Consigo melhorar pra você: fica R$ 3.420,00 no Pix. Vamos prosseguir?"),
        ],
        # o numero ja foi dito antes (conversa em andamento, ou o texto_pronto da ferramenta):
        # no turno seguinte nem o historico vale como origem
        [
            _chama(_PEDE),
            texto("Consegui R$ 50,00 de desconto: fica R$ 3.420,00 no Pix. Vamos prosseguir?"),
        ],
        # o desconto na proposta e na oferta gravadas no estado tambem nao e origem
        [
            _chama(_PEDE, ("a2", "calcular_proposta", {})),
            texto("Consigo melhorar pra você. Vamos prosseguir com essa oferta?"),
        ],
    ],
    ids=["so_no_estado", "ja_dito", "na_oferta"],
)
async def test_resposta_com_o_tamanho_do_desconto_e_corrigida(
    primeiro_turno: list[Roteiro],
) -> None:
    c = await _cenario([*primeiro_turno, texto(_COM_O_TAMANHO), texto(_COM_O_TAMANHO)], [])
    await c.turno("faz um desconto no pix?")

    await c.turno("e quanto ficou mesmo?")

    assert "50,00" not in c.canal.textos[-1]
    assert "valor que não veio de nenhuma ferramenta" in _textos_da_reescrita(c)


def _textos_da_reescrita(c: Cenario) -> str:
    return " ".join(
        b.texto for m in c.llm.chamadas[-1].mensagens for b in m.blocos if isinstance(b, BlocoTexto)
    )


@pytest.mark.conversa
async def test_numero_que_o_cliente_disse_continua_valendo() -> None:
    resposta = "Os R$ 50,00 que você pediu já entram: fica R$ 3.420,00 no Pix. Vamos fechar?"
    c = await _cenario(
        [
            _chama(("a1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
            texto("Consigo melhorar pra você: fica R$ 3.420,00 no Pix. Vamos prosseguir?"),
            texto(resposta),
        ],
        [],
    )
    await c.turno("tira 50 reais pra mim?")
    await c.turno("e quanto ficou mesmo?")
    assert c.canal.textos[-1] == resposta
