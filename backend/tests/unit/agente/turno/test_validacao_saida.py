"""Gancho `validacao_saida`: monta o contexto da rodada e grava `saida_corrigida`.

Spec 017: nao cola mais a lista de opcoes; a frase proibida e apagada."""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import FRASE_NEUTRA, FRASE_PIX_NEUTRA
from app.application.agente.turno import ContextoTurno, validacao_saida
from app.application.config.modelos import PerfilLoja
from tests.unit.application.agente.apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    chamada,
    criar_cenario,
    texto,
)

CHAVE = "pix@lojademo.exemplo"

_PERFIL = PerfilLoja(
    nome_exibicao="Loja",
    tom_de_voz="amigavel",
    endereco="Rua A, 1",
    horarios={},
    whatsapp_contato="5511999990000",
)


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=_PERFIL,
        textos=("oi",),
        hoje=date(2026, 11, 20),
        agora=datetime(2026, 11, 20, tzinfo=UTC),
    )


def _cores(n: int) -> dict[str, Any]:
    cores = ["Preto", "Branco", "Azul", "Rosa", "Verde", "Roxo"][:n]
    return {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {
            "status": "ok",
            "etapa": "cores",
            "capacidade": "128GB",
            "cores": [{"cor": c, "condicao": "novo", "unidades": 1} for c in cores],
        },
        "erro": False,
        "latencia_ms": None,
    }


# --- gancho direto ------------------------------------------------------------------------


async def test_sem_nada_a_corrigir_devolve_o_texto_e_nenhum_evento() -> None:
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), "Oi! Tudo bem?", ())
    assert saida.texto == "Oi! Tudo bem?"
    assert saida.eventos == ()


async def test_nao_cola_lista_de_cores_nem_grava_evento() -> None:
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Qual delas você prefere?", (_cores(6),)
    )
    assert saida.texto == "Qual delas você prefere?"
    assert saida.eventos == ()


async def test_nao_cola_lista_de_opcoes_de_estoque_caso_2026_12_08() -> None:
    """Caso real de 2026-12-08 (anonimizado): duas opcoes e "qual voce prefere?" sem a lista."""
    opcoes = {
        "nome": "consultar_estoque",
        "entrada": {},
        "saida": {
            "status": "ok",
            "etapa": "opcoes",
            "opcoes": [
                {"sku": "A", "modelo": "iPhone 15 Plus", "capacidade": "128GB", "cor": "Pink",
                 "condicao": "seminovo", "bateria_pct": 100},
                {"sku": "B", "modelo": "iPhone 15 Plus", "capacidade": "128GB", "cor": "Pink",
                 "condicao": "seminovo"},
            ],
        },
        "erro": False,
        "latencia_ms": None,
    }  # fmt: skip
    t = "Boa escolha! A cor blue é muito bonita. Qual dessas opções você prefere?"
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), t, (opcoes,))
    assert saida.texto == t
    assert "•" not in saida.texto and "*" not in saida.texto
    assert saida.eventos == ()


async def test_termo_proibido_e_trocado_e_grava_evento() -> None:
    saida = await validacao_saida.processar(
        _ctx(), EstadoAtendimento(), "Esse aparelho está sem percentual cadastrado.", ()
    )
    assert saida.texto == FRASE_NEUTRA
    assert saida.eventos == (("saida_corrigida", {"tipo": "termo_proibido"}),)


async def test_frase_proibida_some_quando_sobra_texto_caso_2026_12_08() -> None:
    """Caso real de 2026-12-08 (anonimizado): a frase "sem percentual cadastrado" foi trocada pela
    frase fixa e duplicou o que a IA ja dizia (o vendedor confirma a bateria na loja)."""
    t = (
        "Achei o iPhone 15 Plus azul, mas a saúde da bateria precisa ser confirmada pelo "
        "vendedor na loja. Esse aparelho está sem percentual cadastrado. Qual você prefere?"
    )
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), t, ())
    assert FRASE_NEUTRA not in saida.texto and "cadastrado" not in saida.texto
    assert saida.texto.endswith("na loja. Qual você prefere?")
    assert saida.eventos == (("saida_corrigida", {"tipo": "termo_proibido"}),)


async def test_chave_do_acordo_do_estado_e_barrada_em_outra_saida() -> None:
    estado = EstadoAtendimento(
        acordo={"informado": {"chave_pix": {"tipo": "email", "chave": CHAVE, "favorecido": "X"}}}
    )
    saida = await validacao_saida.processar(
        _ctx(), estado, f"Reenviando a chave: {CHAVE}. Obrigado!", ()
    )
    assert CHAVE not in saida.texto
    assert saida.texto == "Obrigado!"
    assert saida.eventos == (("saida_corrigida", {"tipo": "chave_pix"}),)


# --- orquestrador com FakeLLM ---------------------------------------------------------------


async def test_orquestrador_nao_cola_lista_das_capacidades() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "consultar_estoque", {"modelo": "iPhone 16"})]
            ),
            texto("Tenho o iPhone 16 por aqui. Qual delas você prefere?"),
        ]
    )
    await c.turno("quero um iphone 16")
    assert c.canal.textos == ["Tenho o iPhone 16 por aqui. Qual delas você prefere?"]
    assert "saida_corrigida" not in c.tipos_de_evento()


async def test_orquestrador_erro_interno_nao_chega_ao_cliente() -> None:
    c = await criar_cenario([texto("Ocorreu um erro interno. Quer ver outro modelo?")])
    await c.turno("oi")
    assert c.canal.textos == ["Quer ver outro modelo?"]  # a frase some; a fixa so entra se vazio
    assert "saida_corrigida" in c.tipos_de_evento()


async def test_orquestrador_chave_pix_antes_do_acordo_e_barrada() -> None:
    c = await criar_cenario([texto(f"Pode pagar agora na chave Pix {CHAVE}, combinado?")])
    await c.turno("quero pagar")
    (resposta,) = c.canal.textos
    assert CHAVE not in resposta
    assert resposta == f"{FRASE_PIX_NEUTRA}"
    evento = next(e for e in c.eventos.registrados if e.tipo == "saida_corrigida")
    assert evento.payload == {"tipo": "chave_pix"}


RETIRADA = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}


async def test_orquestrador_fechamento_no_pix_leva_a_chave() -> None:
    pix = {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                    chamada("t3", "registrar_usado", USADO_EXEMPLO),
                    chamada("t4", "registrar_compra", pix),
                    chamada("t5", "calcular_proposta"),
                ]
            ),
            texto("Vamos prosseguir com essa oferta?"),
            RespostaRoteirizada(chamadas=[chamada("t5b", "calcular_proposta")]),
            texto("Aqui está a proposta."),
            RespostaRoteirizada(chamadas=[chamada("t6", "confirmar_pedido")]),
            RespostaRoteirizada(chamadas=[chamada("t6a", "agendar_retirada", RETIRADA)]),
            RespostaRoteirizada(chamadas=[chamada("t7", "fechar_acordo")]),
            RespostaRoteirizada(
                chamadas=[chamada("t8", "chamar_vendedor", {"motivo": "acordo_fechado"})]
            ),
            texto("Fechado!"),
            texto("Cliente fechou no Pix."),  # observacoes do resumo
        ]
    )
    await c.turno(
        "quero o iphone 16 128 preto, tenho um 13 pra troca (tela trincada, traseira e carcaça sem "
        "nada, bateria 79, câmera ok, nenhuma peça trocada), no pix, compro hoje"
    )
    assert CHAVE not in c.canal.textos[0]
    await c.turno("sim")
    assert c.canal.textos[1].startswith("Confere seu pedido:") and CHAVE not in c.canal.textos[1]
    await c.turno("sim, pode fechar")
    fechamento = c.canal.textos[2]
    assert f"Chave: {CHAVE}" in fechamento
    assert "Favorecido:" in fechamento
    assert "saida_corrigida" not in c.tipos_de_evento()


async def test_orquestrador_fechar_acordo_sem_confirmar_pedido_continua_recusando() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                    chamada("t3", "registrar_usado", USADO_EXEMPLO),
                    chamada("t4", "registrar_compra", COMPRA_HOJE_12X),
                    chamada("t5", "calcular_proposta"),
                    chamada("t6", "fechar_acordo"),
                ]
            ),
            texto("Segue a ficha."),
        ]
    )
    await c.turno("quero tudo, compro hoje")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.acordo is None
    assert CHAVE not in "".join(c.canal.textos)


# --- "nao temos <modelo>" com o modelo no estoque (spec 024, T6, issue #408) ---------------


def _ctx_com_estoque(*itens: Any) -> ContextoTurno:
    from dataclasses import replace

    from app.adapters.outbound.estoque.memoria import FonteEstoqueEmMemoria
    from app.adapters.outbound.estoque.planilha import PlanilhaAdapter

    base = _ctx()
    fonte = FonteEstoqueEmMemoria({base.loja_id: list(itens)})
    return replace(base, estoque=PlanilhaAdapter(fonte))


def _it(sku: str, modelo: str, qtd: int = 2) -> Any:
    from tests.unit.application.agente.apoio_ferramentas import item

    return item(sku, modelo, 128, "Preto", 3000, qtd=qtd)


async def test_negacao_de_modelo_disponivel_sai() -> None:
    """Caso de 2026-12-09 (rodada 4): "nao temos iPhone 13 nem 14" com os dois no estoque."""
    ctx = _ctx_com_estoque(_it("A", "iPhone 13"), _it("B", "iPhone 14"))
    t = "Entendi! Não temos iPhone 13 nem 14. Qual você prefere?"
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), t, ())
    assert saida.texto == "Entendi! Qual você prefere?"
    assert saida.eventos == (("saida_corrigida", {"tipo": "negou_estoque"}),)


async def test_negacao_de_modelo_realmente_ausente_e_mantida() -> None:
    ctx = _ctx_com_estoque(_it("A", "iPhone 13"))
    t = "No momento não temos o iPhone 15 Pro Max. Quer ver o iPhone 13?"
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), t, ())
    assert saida.texto == t
    assert saida.eventos == ()


async def test_modelo_sem_unidade_no_estoque_conta_como_ausente() -> None:
    ctx = _ctx_com_estoque(_it("A", "iPhone 13", qtd=0))
    t = "Não temos o iPhone 13 agora."
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), t, ())
    assert saida.texto == t and saida.eventos == ()


async def test_estoque_fora_do_ar_nao_corrige() -> None:
    from dataclasses import replace

    from tests.unit.application.agente.apoio_ferramentas import EstoqueFora

    ctx = replace(_ctx(), estoque=EstoqueFora())
    t = "Não temos iPhone 13 nem 14. Qual você prefere?"
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), t, ())
    assert saida.texto == t and saida.eventos == ()


async def test_sem_estoque_no_contexto_nao_corrige() -> None:
    t = "Não temos iPhone 13 nem 14. Qual você prefere?"
    saida = await validacao_saida.processar(_ctx(), EstadoAtendimento(), t, ())
    assert saida.texto == t and saida.eventos == ()


async def test_negacao_de_cor_do_modelo_disponivel_fica() -> None:
    ctx = _ctx_com_estoque(_it("A", "iPhone 13"))
    t = "Não temos o iPhone 13 na cor azul. Tenho o preto."
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), t, ())
    assert saida.texto == t and saida.eventos == ()


async def test_so_a_negacao_vira_frase_neutra() -> None:
    ctx = _ctx_com_estoque(_it("A", "iPhone 13"))
    saida = await validacao_saida.processar(ctx, EstadoAtendimento(), "Não temos iPhone 13.", ())
    assert saida.texto == FRASE_NEUTRA
    assert saida.eventos == (("saida_corrigida", {"tipo": "negou_estoque"}),)
