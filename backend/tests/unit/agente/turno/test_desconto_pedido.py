"""Gancho `desconto_pedido` (spec 028, T3): pedido de desconto, concorrente e contraproposta.

Caso de 2026-12-11 (iPhone 15 Pro Max 256GB seminovo com um iPhone 12 128GB na troca, preco com a
troca R$ 3.470,00 no Pix, ja mostrado):

- "Consegue melhorar esse valor?" foi respondido repetindo o preco e oferecendo outra cor MAIS
  CARA, sem chamar `liberar_desconto`;
- "vi mais barato em outra loja", sem valor, foi ignorado (a regra manda perguntar quanto estava);
- "se fizer 3.300 no Pix eu fecho hoje" (contraproposta com valor) saiu sem comparacao.

O codigo garante a ferramenta (nota antes e verificador depois); a IA so conversa.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, desconto_pedido, ganchos_padrao
from app.application.config.modelos import PerfilLoja
from tests.unit.application.agente.apoio_ferramentas import HOJE

MOSTRADO = {"sku": "IP15PM-256-SEMI", "preco_pix": "3470.00"}
MELHORAR = "Consegue melhorar esse valor?"
SEM_VALOR = "vi mais barato em outra loja"
CONTRAPROPOSTA = "se fizer 3.300 no Pix eu fecho hoje"
CONCORRENTE_COM_VALOR = "na outra loja está R$ 3.200"
OUTRA_COR_MAIS_CARA = "Na cor Titânio Natural ele sai por R$ 3.790,00 à vista."


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or (MELHORAR,),
        hoje=HOJE,
        agora=datetime(2026, 12, 11, 15, 0, tzinfo=UTC),
    )


def _estado(mostrado: dict[str, Any] | None = MOSTRADO, **mudancas: Any) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), preco_mostrado=mostrado, **mudancas)


def _rodou(nome: str, **extra: Any) -> dict[str, Any]:
    return {"nome": nome, "entrada": {}, "saida": {}, "erro": False, "latencia_ms": None, **extra}


# --- antes: a nota para a IA ---------------------------------------------------------------------


async def test_pedido_de_desconto_com_preco_mostrado_manda_chamar_liberar_desconto() -> None:
    r = await desconto_pedido.antes(_ctx(MELHORAR), _estado())
    assert len(r.notas) == 1
    assert "liberar_desconto" in r.notas[0] and "mais_desconto" in r.notas[0]
    assert "outra cor" in r.notas[0] and "mais barata" in r.notas[0]
    assert r.estado == _estado() and r.forcar_handoff is None


async def test_pedido_de_desconto_sem_preco_mostrado_nao_ha_nota() -> None:
    assert (await desconto_pedido.antes(_ctx(MELHORAR), _estado(None))).notas == ()


async def test_vendedor_ja_chamado_nao_ha_nota() -> None:
    r = await desconto_pedido.antes(_ctx(MELHORAR), _estado(handoff_solicitado=True))
    assert r.notas == ()


async def test_fala_neutra_nao_ha_nota() -> None:
    for fala in ("quero o iPhone 15", "3.470 tá puxado", "vou pensar", "sem desconto mesmo"):
        assert (await desconto_pedido.antes(_ctx(fala), _estado())).notas == (), fala


async def test_fala_de_pagamento_ou_capacidade_nao_vira_contraproposta() -> None:
    """Revisao do PR #453 (rodada 1): 'fecho o de 512', '1.500 no pix e o resto no cartao' e
    '10x de 350' iam para comparar_concorrente como valor suspeito e o cliente ia ao vendedor."""
    for fala in (
        "fecho o de 512 hoje",
        "posso pagar 1000 de entrada?",
        "pago 1.500 no pix e o resto no cartão",
        "consegue fazer em 10x de 350?",
        "pago 1500 no pix e 2000 no cartão",
        "pago 1.500 no pix e o restante no cartão",
        "levo o 512",
        "pago 2 mil no pix e 1500 no cartão",
        "pago 1500 no pix e 1500 no cartão",
    ):
        assert (await desconto_pedido.antes(_ctx(fala), _estado())).notas == (), fala


async def test_concorrente_sem_valor_vira_fato_e_candidato() -> None:
    r = await desconto_pedido.antes(_ctx(SEM_VALOR), _estado())
    assert len(r.notas) == 1
    assert "concorrente sem dizer o valor" in r.notas[0] and "não chame" in r.notas[0]


async def test_concorrente_sem_valor_vale_mesmo_sem_preco_mostrado() -> None:
    r = await desconto_pedido.antes(_ctx(SEM_VALOR), _estado(None))
    assert len(r.notas) == 1 and "sem dizer o valor" in r.notas[0]


async def test_concorrente_com_valor_manda_chamar_comparar_concorrente() -> None:
    r = await desconto_pedido.antes(_ctx(CONCORRENTE_COM_VALOR), _estado())
    assert len(r.notas) == 1
    assert "comparar_concorrente" in r.notas[0] and "3200" in r.notas[0]


async def test_contraproposta_com_valor_manda_chamar_comparar_concorrente() -> None:
    r = await desconto_pedido.antes(_ctx(CONTRAPROPOSTA), _estado())
    assert len(r.notas) == 1
    assert "comparar_concorrente" in r.notas[0] and "3300" in r.notas[0]
    assert "liberar_desconto" not in r.notas[0]


async def test_concorrente_com_valor_sem_preco_mostrado_nao_ha_nota() -> None:
    assert (await desconto_pedido.antes(_ctx(CONTRAPROPOSTA), _estado(None))).notas == ()


# --- falta: o verificador pede a reescrita com a ferramenta --------------------------------------


async def test_falta_pede_liberar_desconto_quando_a_ia_repetiu_preco_e_ofereceu_cor_cara() -> None:
    """Caso de 2026-12-11: sem chamar `liberar_desconto`, a IA ofereceu a cor mais cara."""
    nota = await desconto_pedido.falta(_ctx(MELHORAR), _estado(), OUTRA_COR_MAIS_CARA, [])
    assert nota is not None and "liberar_desconto" in nota and "mais_desconto" in nota


async def test_falta_nao_pede_se_a_ferramenta_ja_rodou() -> None:
    for nome in ("liberar_desconto", "comparar_concorrente", "chamar_vendedor"):
        nota = await desconto_pedido.falta(_ctx(MELHORAR), _estado(), "ok", [_rodou(nome)])
        assert nota is None, nome


async def test_falta_pede_de_novo_se_a_ferramenta_deu_erro() -> None:
    resultados = [_rodou("liberar_desconto", erro=True)]
    assert await desconto_pedido.falta(_ctx(MELHORAR), _estado(), "ok", resultados) is not None


async def test_aviso_fora_de_celular_nao_conta_como_resposta_ao_desconto() -> None:
    """Spec 080: `chamar_vendedor` que so avisou o atendente (ou repetido) nao trata o desconto."""
    so_avisou = _rodou("chamar_vendedor", saida={"conversa_segue_com_voce": True})
    repetida = _rodou("chamar_vendedor", repetida=True)
    for resultado in (so_avisou, repetida):
        nota = await desconto_pedido.falta(_ctx(MELHORAR), _estado(), "ok", [resultado])
        assert nota is not None and "liberar_desconto" in nota


async def test_falta_nao_age_sem_pedido_sem_preco_ou_com_vendedor() -> None:
    assert await desconto_pedido.falta(_ctx("oi"), _estado(), "oi", []) is None
    assert await desconto_pedido.falta(_ctx(MELHORAR), _estado(None), "oi", []) is None
    assert (
        await desconto_pedido.falta(_ctx(MELHORAR), _estado(handoff_solicitado=True), "oi", [])
        is None
    )


async def test_falta_nao_toca_mensagem_pronta_de_ferramenta() -> None:
    ficha = "Resumo do pedido: iPhone 15 Pro Max"
    resultados = [_rodou("calcular_proposta", saida={"mensagem_ao_cliente": ficha})]
    assert await desconto_pedido.falta(_ctx(MELHORAR), _estado(), ficha, resultados) is None


async def test_falta_contraproposta_pede_comparar_concorrente_com_o_valor() -> None:
    nota = await desconto_pedido.falta(_ctx(CONTRAPROPOSTA), _estado(), "Posso ver.", [])
    assert nota is not None and "comparar_concorrente" in nota and "3300" in nota


async def test_falta_concorrente_com_valor_pede_comparar_concorrente() -> None:
    nota = await desconto_pedido.falta(_ctx(CONCORRENTE_COM_VALOR), _estado(), "Hum.", [])
    assert nota is not None and "comparar_concorrente" in nota


async def test_falta_concorrente_sem_valor_pede_a_pergunta_do_valor() -> None:
    nota = await desconto_pedido.falta(_ctx(SEM_VALOR), _estado(), "Entendo, o preço é bom.", [])
    assert nota is not None and "quanto" in nota


async def test_falta_concorrente_sem_valor_aceita_texto_que_pergunta() -> None:
    texto = "Entendo! Quanto estava na outra loja?"
    assert await desconto_pedido.falta(_ctx(SEM_VALOR), _estado(), texto, []) is None


async def test_falta_concorrente_sem_valor_nao_deixa_chamar_a_comparacao() -> None:
    """Sem o valor nao ha o que comparar: a chamada seria inventar o numero."""
    resultados = [_rodou("comparar_concorrente")]
    nota = await desconto_pedido.falta(_ctx(SEM_VALOR), _estado(), "Fechamos?", resultados)
    assert nota is not None and "quanto" in nota


async def test_pedido_de_desconto_ganha_do_concorrente_sem_valor() -> None:
    fala = "vi mais barato em outra loja, consegue melhorar?"
    r = await desconto_pedido.antes(_ctx(fala), _estado())
    assert "liberar_desconto" in r.notas[0]


async def test_ameaca_de_ir_embora_fica_so_com_o_gancho_da_ameaca() -> None:
    r = await desconto_pedido.antes(_ctx("se nao der desconto eu vou embora"), _estado())
    assert r.notas == ()


def test_ordem_nos_ganchos_padrao() -> None:
    g = ganchos_padrao()
    antes = [x.__module__.rsplit(".", 1)[-1] for x in g.antes]
    assert antes.index("desconto_pedido") < antes.index("repeticao") < antes.index("ameaca")
    verificadores = [v.__module__.rsplit(".", 1)[-1] for v in g.verificadores]
    assert verificadores.index("ameaca") < verificadores.index("desconto_pedido")
    assert verificadores.index("desconto_pedido") < verificadores.index("cor_mais_barata")


# --- spec 077 (EQ-612): a forma perguntada e o desconto sem tamanho ------------------------------

SEM_TAMANHO = "Não diga de quanto é o desconto"
OFERTA_NO_AR = {
    "proposta": {"forma_escolhida": {"parcelas": 5, "valor_parcela": "R$ 755,01"}},
    "rodada": "r1",
}


@pytest.mark.parametrize(
    ("fala", "forma"),
    [
        # a fala do caso de 2026-12-22: o desconto foi calculado em 5x, a forma da ficha
        ("se eu comprar a vista voces fazem um desconto?", "à vista (Pix)"),
        ("tem desconto no pix?", "à vista (Pix)"),
        ("faz um desconto em 5x?", "em 5x no cartão"),
        ("tem desconto no cartão?", "no cartão"),
        ("consegue um desconto no débito?", "no débito"),
    ],
)
async def test_nota_cita_a_forma_que_o_cliente_perguntou(fala: str, forma: str) -> None:
    r = await desconto_pedido.antes(_ctx(fala), _estado())
    assert f"perguntou {forma}" in r.notas[0], r.notas[0]
    assert SEM_TAMANHO in r.notas[0]


@pytest.mark.parametrize("fala", [MELHORAR, "tem desconto à vista ou em 5x?"])
async def test_nota_sem_forma_unica_nao_inventa_forma(fala: str) -> None:
    r = await desconto_pedido.antes(_ctx(fala), _estado())
    assert "perguntou" not in r.notas[0] and SEM_TAMANHO in r.notas[0]


async def test_nota_de_comparar_tambem_manda_nao_dizer_o_tamanho() -> None:
    r = await desconto_pedido.antes(_ctx("faz 3.300 no pix?"), _estado())
    assert "comparar_concorrente" in r.notas[0] and SEM_TAMANHO in r.notas[0]
    assert "perguntou à vista (Pix)" in r.notas[0]


async def test_falta_tambem_manda_a_forma_e_nao_dizer_o_tamanho() -> None:
    for fala in ("tem desconto a vista?", "faz 3.300 a vista?"):
        nota = await desconto_pedido.falta(_ctx(fala), _estado(), "Posso ver.", [])
        assert nota is not None and "perguntou à vista (Pix)" in nota, fala
        assert "sem dizer de quanto é o desconto" in nota


async def test_com_a_oferta_no_ar_o_preco_ja_foi_mostrado() -> None:
    """A oferta é o preço que o cliente viu, mesmo sem `consultar_preco` antes dela."""
    estado = _estado(None, oferta=OFERTA_NO_AR)
    r = await desconto_pedido.antes(_ctx(MELHORAR), estado)
    assert "liberar_desconto" in r.notas[0]
