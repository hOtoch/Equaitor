"""Orquestrador + FakeLLM: ficha de confirmacao, simulacao de parcelas e escada de desconto."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.kanban import Etapa
from app.domain.valores import Dinheiro

from .apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    Cenario,
    chamada,
    criar_cenario,
    resultados_json,
    texto,
)

SEM_TROCA = {"tem_troca": False}
RETIRADA = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}
COMPRA_SEM_PARCELAS = {**COMPRA_HOJE_12X, "parcelas": None}


def _chamadas(*itens: tuple[str, str, dict[str, Any] | None]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(i, n, e) for i, n, e in itens])


def _ate_perguntar_parcelas() -> list[Roteiro]:
    return [
        _chamadas(
            ("a1", "registrar_interesse", INTERESSE_16),
            ("a2", "consultar_estoque", INTERESSE_16),
            ("a3", "registrar_usado", SEM_TROCA),
            ("a4", "registrar_compra", COMPRA_SEM_PARCELAS),
        ),
        texto("Em quantas parcelas?"),
    ]


_PRIMEIRA = "quero o iphone 16 128 preto, não tenho troca, crédito mastercard, compro hoje"
_PERGUNTA_DA_OFERTA = "Vamos prosseguir com essa oferta?"


def _a_oferta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """A IA repassa o texto pronto da oferta e faz a pergunta que o objetivo pede (spec 077)."""
    oferta = next(r for r in resultados_json(mensagens[-1]) if r.get("status") == "oferta")
    assert _PERGUNTA_DA_OFERTA in oferta["objetivo"]
    return texto(f"{oferta['texto_pronto']} {_PERGUNTA_DA_OFERTA}")


def _oferta_em_10x() -> list[Roteiro]:
    return [
        *_ate_perguntar_parcelas(),
        _chamadas(
            ("b1", "registrar_compra", {**COMPRA_SEM_PARCELAS, "parcelas": 10}),
            ("b2", "calcular_proposta", None),
        ),
        _a_oferta,
    ]


async def _com_a_oferta_na_tela(*depois: Roteiro) -> Cenario:
    c = await criar_cenario([*_oferta_em_10x(), *depois])
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 10x?")
    return c


async def _relato_10x() -> Cenario:
    """O relato real: 'quanto fica em 10x?' fechava o acordo na hora. Hoje vem a oferta, e o
    aceite dela traz a ficha (spec 077): `textos[1]` e a oferta e `textos[2]`, a ficha."""
    c = await _com_a_oferta_na_tela(
        _chamadas(("b3", "calcular_proposta", None)),
        texto("Fechado! 🎉 Resumo do seu pedido. Um vendedor vai continuar o atendimento."),
    )
    await c.turno("vamos")
    return c


@pytest.mark.conversa
async def test_quanto_fica_em_5x_traz_a_oferta_o_sim_traz_a_ficha_e_o_outro_confirma() -> None:
    """Caso real de 2026-12-22 (simulador, anonimizado): "quanto fica em 5x?" recebia a ficha
    inteira com "Esta tudo certo para eu confirmar seu pedido?"."""
    c = await criar_cenario(
        [
            *_ate_perguntar_parcelas(),
            _chamadas(
                ("b1", "registrar_compra", {**COMPRA_SEM_PARCELAS, "parcelas": 5}),
                ("b2", "calcular_proposta", None),
            ),
            _a_oferta,
            _chamadas(("c1", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
            _chamadas(("d1", "confirmar_pedido", None)),
            texto("Combinado!"),
        ]
    )
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 5x?")
    oferta = c.canal.textos[1]
    assert "5x de" in oferta and oferta.endswith(_PERGUNTA_DA_OFERTA), oferta
    assert "Confere seu pedido" not in oferta and "tudo certo" not in oferta
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.oferta is not None and estado.confirmacao is None

    antes = len(c.llm.chamadas)
    await c.turno("sim")
    assert "chame calcular_proposta" in _objetivo_do_estado(c, antes)  # o codigo leu o aceite
    assert c.canal.textos[2].startswith("Confere seu pedido:") and "5x de" in c.canal.textos[2]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.confirmacao is not None and not estado.pedido_confirmado

    await c.turno("sim, está certo")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_confirmado


async def test_pergunta_depois_da_oferta_mantem_o_objetivo_no_aceite() -> None:
    c = await _com_a_oferta_na_tela(texto("A garantia é de 1 ano. Vamos prosseguir?"))
    antes = len(c.llm.chamadas)
    await c.turno("qual a garantia?")
    assert "saber se o cliente aceita a oferta" in _objetivo_do_estado(c, antes)


def _objetivo_do_estado(c: Cenario, indice: int) -> str:
    """O bloco "OBJETIVO DO TURNO" que a IA recebeu na chamada `indice`."""
    estado = next(
        b.texto
        for m in reversed(c.llm.chamadas[indice].mensagens)
        if m.papel == "system"
        for b in m.blocos
        if isinstance(b, BlocoTexto) and "OBJETIVO DO TURNO" in b.texto
    )
    return estado[estado.index("OBJETIVO DO TURNO") :]


async def test_o_sim_a_oferta_nao_confirma_o_pedido() -> None:
    c = await _com_a_oferta_na_tela(
        _chamadas(("c1", "confirmar_pedido", None)), texto("Só um instante.")
    )
    await c.turno("sim")
    recusa = resultados_json(c.llm.chamadas[-1].mensagens[-1])[0]
    assert "oferta" in recusa["erro"] and "calcular_proposta" in recusa["erro"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.pedido_confirmado and estado.acordo is None


async def test_quanto_fica_em_10x_mostra_a_oferta_e_depois_do_sim_a_ficha_sem_fechar() -> None:
    c = await _relato_10x()
    assert c.canal.textos[1].endswith(_PERGUNTA_DA_OFERTA)
    ficha = c.canal.textos[2]
    assert ficha.startswith("Confere seu pedido:")
    assert "10x de" in ficha
    assert "Fechado" not in ficha
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.acordo is None
    assert not estado.handoff_solicitado
    assert estado.confirmacao is not None and not estado.pedido_confirmado
    assert c.etapa() is Etapa.INTERESSE_QUALIFICADO
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_modelo_que_tenta_fechar_na_mesma_rodada_da_ficha_e_barrado() -> None:
    c = await _com_a_oferta_na_tela(
        _chamadas(
            ("b3", "calcular_proposta", None),
            ("b4", "confirmar_pedido", None),
            ("b5", "fechar_acordo", None),
            ("b6", "chamar_vendedor", {"motivo": "acordo_fechado"}),
        ),
        texto("Fechado! 🎉 Um vendedor vai continuar o atendimento."),
    )
    await c.turno("sim")
    assert c.canal.textos[2].startswith("Confere seu pedido:")  # o texto do modelo cai
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.acordo is None and not estado.handoff_solicitado
    assert not estado.pedido_confirmado
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_sim_na_rodada_seguinte_confirma_fecha_e_avisa_o_vendedor_sem_transferir() -> None:
    c = await _relato_10x()
    c.llm._roteiro.extend(
        [
            _chamadas(
                ("c1", "confirmar_pedido", None),
                ("c1b", "agendar_retirada", RETIRADA),
                ("c2", "fechar_acordo", None),
                ("c3", "chamar_vendedor", {"motivo": "acordo_fechado"}),
            ),
            texto("Pronto!"),
            texto("Cliente fechou."),  # observacoes do resumo
        ]
    )
    await c.turno("sim, pode fechar")
    assert c.canal.textos[3].startswith("Fechado! 🎉")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_confirmado and estado.acordo is not None
    assert not estado.handoff_solicitado and estado.acordo_avisado
    assert c.etapa() is Etapa.COM_O_VENDEDOR
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_mudar_as_parcelas_apos_a_ficha_gera_nova_ficha_e_o_sim_antigo_nao_vale() -> None:
    c = await _relato_10x()
    c.llm._roteiro.extend(
        [
            # o cliente muda para 12x: oferta nova (e o modelo tenta confirmar na hora: barrado)
            _chamadas(
                ("c1", "registrar_compra", {**COMPRA_SEM_PARCELAS, "parcelas": 12}),
                ("c2", "calcular_proposta", None),
                ("c3", "confirmar_pedido", None),
            ),
            _a_oferta,
            _chamadas(("c4", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
            _chamadas(("d1", "confirmar_pedido", None)),
            texto("Confirmado."),
        ]
    )
    await c.turno("pode ser em 12x")
    assert "12x de" in c.canal.textos[3] and c.canal.textos[3].endswith(_PERGUNTA_DA_OFERTA)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.confirmacao is None and not estado.pedido_confirmado
    await c.turno("vamos")
    assert c.canal.textos[4].startswith("Confere seu pedido:") and "12x de" in c.canal.textos[4]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.confirmacao is not None and not estado.pedido_confirmado
    await c.turno("sim")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_confirmado


def _diz_o_valor_novo(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """A IA repassa o valor novo do desconto: sem ele o código o poria na resposta (spec 077)."""
    return texto(resultados_json(mensagens[-1])[0]["texto_pronto"])


async def test_escada_de_desconto_50_100_e_depois_vendedor_com_negociacao() -> None:
    c = await criar_cenario(
        [
            *_ate_perguntar_parcelas(),
            _chamadas(
                ("b1", "registrar_compra", {**COMPRA_SEM_PARCELAS, "parcelas": 10}),
                ("b2", "calcular_proposta", None),
            ),
            _a_oferta,
            _chamadas(("b3", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
            _chamadas(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
            _diz_o_valor_novo,
            _chamadas(("d1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "mais"})),
            _diz_o_valor_novo,
            _chamadas(("e1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "de novo"})),
            texto("Vou chamar um vendedor para continuar a negociação com você."),
            texto("Cliente quer mais desconto."),  # observacoes do resumo
        ]
    )
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 10x?")
    await c.turno("vamos")
    await c.turno("tem desconto?")
    # spec 028: o desconto com a ficha no ar nao reenvia a ficha (so a IA responde, com o texto
    # pronto da ferramenta)
    resultado = resultados_json(c.llm.chamadas[-1].mensagens[-1])[0]
    assert resultado["texto_pronto"].startswith("Consigo melhorar pra você: fica 10x de ")
    assert c.canal.textos[3] == resultado["texto_pronto"]
    await c.turno("só isso? faz mais um pouco")
    assert c.canal.textos[4].startswith("Consigo melhorar pra você: ")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.desconto.liberado == Dinheiro.zero() + Dinheiro.de("100")
    assert estado.ficha_desatualizada
    await c.turno("ainda quero mais")
    assert c.canal.textos[5].startswith("Vou chamar um vendedor")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "negociacao"
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None
    assert "negociação" in resumo.motivo.lower()
    assert "R$ 100,00" in resumo.motivo and "de novo" in resumo.motivo


async def test_brinde_so_anota_e_a_ia_segue() -> None:
    c = await criar_cenario(
        [
            *_ate_perguntar_parcelas(),
            _chamadas(
                ("b1", "registrar_compra", {**COMPRA_SEM_PARCELAS, "parcelas": 10}),
                ("b2", "calcular_proposta", None),
            ),
            texto("segue"),
            _chamadas(
                (
                    "c1",
                    "liberar_desconto",
                    {"pedido": "brinde_ou_beneficio", "motivo": "quer uma capinha"},
                )
            ),
            texto("O brinde o vendedor vê na hora de fechar. Seguimos com o pedido?"),
        ]
    )
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 10x?")
    await c.turno("ganho uma capinha de brinde?")
    assert c.canal.textos[2].startswith("O brinde o vendedor vê")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.handoff_solicitado
    assert estado.brindes_pedidos == ("quer uma capinha",)
    assert estado.desconto.liberado == Dinheiro.zero()
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_desconto_pedido_antes_da_proposta_nao_e_negociado_e_entra_na_primeira_ficha() -> (
    None
):
    c = await criar_cenario(
        [
            _chamadas(
                ("a1", "registrar_interesse", INTERESSE_16),
                ("a2", "consultar_estoque", INTERESSE_16),
                ("a3", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"}),
            ),
            texto("Já vejo o desconto quando fecharmos a ficha. Você tem aparelho na troca?"),
            _chamadas(
                ("b1", "registrar_usado", SEM_TROCA),
                ("b2", "registrar_compra", {**COMPRA_HOJE_12X, "parcelas": 10}),
                ("b3", "calcular_proposta", None),
            ),
            _a_oferta,
            _chamadas(("c1", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
        ]
    )
    await c.turno("quero o iphone 16 128 preto, tem desconto?")
    assert "Confere" not in c.canal.textos[0]
    await c.turno("não tenho troca, crédito mastercard 10x, compro hoje")
    await c.turno("vamos")
    for resposta in c.canal.textos[1:]:  # a oferta e a ficha ja com o degrau, sem dizer de quanto
        assert "esconto" not in resposta and "R$ 50,00" not in resposta
    assert c.canal.textos[2].startswith("Confere seu pedido:")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.handoff_solicitado


async def test_resposta_descartada_derruba_a_oferta_que_o_cliente_nao_viu() -> None:
    caixa: dict[str, Cenario] = {}

    def chega_no_meio(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("sim")
        return texto("segue")

    c = await criar_cenario([*_oferta_em_10x()[:-1], chega_no_meio])
    caixa["c"] = c
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 10x?")  # o "sim" chega antes de a oferta sair: descarta
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.oferta is None and estado.confirmacao is None
    assert len(c.canal.textos) == 1


async def test_resposta_descartada_derruba_a_ficha_que_o_cliente_nao_viu() -> None:
    caixa: dict[str, Cenario] = {}

    def chega_no_meio(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("sim")
        return texto("segue")

    c = await criar_cenario(
        [*_oferta_em_10x(), _chamadas(("c1", "calcular_proposta", None)), chega_no_meio]
    )
    caixa["c"] = c
    await c.turno(_PRIMEIRA)
    await c.turno("quanto fica em 10x?")
    await c.turno("vamos")  # o "sim" chega antes de a ficha sair: descarta
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.confirmacao is None and not estado.pedido_confirmado
    assert estado.oferta is not None  # a oferta, de uma rodada anterior, o cliente viu
    assert len(c.canal.textos) == 2  # a pergunta das parcelas e a oferta


async def test_apos_confirmar_devolve_so_fatos_da_retirada() -> None:
    """O `confirmar_pedido` devolve os fatos; quem escolhe a pergunta e o `decidir` (spec 052)."""
    c = await _relato_10x()
    c.llm._roteiro.extend([_chamadas(("c1", "confirmar_pedido", None)), texto("Combinado!")])
    await c.turno("sim, pode fechar")
    resultado = resultados_json(c.llm.chamadas[-1].mensagens[-1])[0]
    assert resultado["pedido_confirmado"] is True
    # spec 052: a pergunta da retirada nao volta mais como `proxima_pergunta`; o objetivo e o
    # unico pedido de pergunta (o passo da retirada vem da ferramenta, T5 da spec 052)
    assert "proxima_pergunta" not in resultado
    assert resultado["objetivo"].startswith("OBJETIVO DO TURNO")
    assert "o dia e o horário" not in resultado["mensagem"]
    assert "pergunte" not in resultado["mensagem"].lower()
    assert "agendar_retirada" in resultado["mensagem"]


async def test_apos_confirmar_com_motoboy() -> None:
    c = await _relato_10x()
    perfil = await c.amb.casos.obter_perfil(c.loja_id)
    assert perfil is not None
    await c.amb.casos.atualizar_perfil(c.loja_id, replace(perfil, entrega_motoboy=True))
    c.llm._roteiro.extend([_chamadas(("c1", "confirmar_pedido", None)), texto("Combinado!")])
    await c.turno("sim, pode fechar")
    resultado = resultados_json(c.llm.chamadas[-1].mensagens[-1])[0]
    assert "proxima_pergunta" not in resultado
    assert resultado["objetivo"].startswith("OBJETIVO DO TURNO")
    assert resultado["opcoes_entrega"] == ["retirada na loja", "entrega por motoboy"]
