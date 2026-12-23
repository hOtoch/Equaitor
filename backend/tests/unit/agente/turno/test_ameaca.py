"""Gancho `ameaca` (spec 024): "se nao der desconto eu vou embora" passa ao vendedor.

Caso da rodada 4 (2026-12-09): o cliente escreveu "se nao der desconto eu vou embora" com o preco
do iPhone ja mostrado e a IA respondeu com outra pergunta de cadastro ("para quando pensa em
comprar?"). Spec 054: o codigo nao escreve a contraproposta; sem o desconto da IA, vai ao vendedor.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ameaca, ganchos_padrao
from app.application.agente.turno.ameaca import EVENTO
from app.application.agente.turno.invariante import aviso_de_handoff
from app.application.config.modelos import PerfilLoja
from app.domain.metricas import MOTIVO_NEGOCIACAO
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    HOJE,
    ITENS_PADRAO,
    Ambiente,
    criar_ambiente,
    item,
)

AMEACA = "se nao der desconto eu vou embora"
MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4830.00"}
PERGUNTA_DE_CADASTRO = "Para quando você pensa em comprar o aparelho?"
ROSA_MAIS_BARATA = item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4630)


async def _amb(itens: Any = None) -> Ambiente:
    return await criar_ambiente(itens, hoje=HOJE)


def _ctx(amb: Ambiente | None, *textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=amb.loja_id if amb else uuid4(),
        lead_id=amb.lead_id if amb else uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or (AMEACA,),
        hoje=HOJE,
        agora=datetime(2026, 12, 10, 15, 0, tzinfo=UTC),
        estoque=amb.ctx.estoque if amb else None,
        config=amb.casos if amb else None,
    )


def _estado(mostrado: dict[str, Any] | None = MOSTRADO, **mudancas: Any) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), preco_mostrado=mostrado, **mudancas)


def _rodou(nome: str, **extra: Any) -> dict[str, Any]:
    return {"nome": nome, "entrada": {}, "saida": {}, "erro": False, "latencia_ms": None, **extra}


# --- antes: a nota para a IA ---------------------------------------------------------------------


async def test_ameaca_com_preco_mostrado_manda_chamar_liberar_desconto() -> None:
    r = await ameaca.antes(_ctx(None), _estado())
    assert len(r.notas) == 1
    assert "liberar_desconto" in r.notas[0] and "cadastro" not in r.notas[0]
    assert "comparar_concorrente" in r.notas[0]
    assert r.estado == _estado() and r.forcar_handoff is None


async def test_ameaca_sem_preco_mostrado_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None), _estado(None))
    assert r.notas == ()


async def test_sem_ameaca_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None, "tem desconto?"), _estado())
    assert r.notas == ()


async def test_vendedor_ja_chamado_nao_ha_nota() -> None:
    r = await ameaca.antes(_ctx(None), _estado(handoff_solicitado=True))
    assert r.notas == ()


async def test_vou_embora_sem_contexto_de_compra_nao_e_ameaca() -> None:
    r = await ameaca.antes(_ctx(None, "tenho que ir, vou embora as 18h"), _estado())
    assert r.notas == ()


# --- falta: o verificador pede a reescrita com a ferramenta --------------------------------------


async def test_falta_pede_chamar_liberar_desconto() -> None:
    nota = await ameaca.falta(_ctx(None), _estado(), "Qual a data da compra?", [])
    assert nota is not None and "liberar_desconto" in nota


async def test_falta_nao_pede_se_a_ferramenta_ja_rodou() -> None:
    for nome in ("liberar_desconto", "comparar_concorrente", "chamar_vendedor"):
        nota = await ameaca.falta(_ctx(None), _estado(), "ok", [_rodou(nome)])
        assert nota is None, nome


async def test_falta_pede_de_novo_se_a_ferramenta_deu_erro() -> None:
    nota = await ameaca.falta(_ctx(None), _estado(), "ok", [_rodou("liberar_desconto", erro=True)])
    assert nota is not None


async def test_aviso_fora_de_celular_nao_conta_como_resposta_a_ameaca() -> None:
    """Spec 080: `chamar_vendedor` que so avisou o atendente (ou repetido) nao trata a ameaca."""
    so_avisou = _rodou("chamar_vendedor", saida={"conversa_segue_com_voce": True})
    repetida = _rodou("chamar_vendedor", repetida=True)
    for resultado in (so_avisou, repetida):
        assert await ameaca.falta(_ctx(None), _estado(), "ok", [resultado]) is not None


async def test_falta_nao_age_sem_ameaca_nem_preco() -> None:
    assert await ameaca.falta(_ctx(None, "oi"), _estado(), "oi", []) is None
    assert await ameaca.falta(_ctx(None), _estado(None), "oi", []) is None


# --- processar: a garantia em codigo -------------------------------------------------------------


async def test_ameaca_sem_ferramenta_passa_ao_vendedor_com_o_aviso_fixo() -> None:
    """Spec 054: o codigo nao escreve mais a contraproposta; sem o desconto da IA, o vendedor."""
    amb = await _amb()
    saida = await ameaca.processar(_ctx(amb), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert saida.texto == aviso_de_handoff(MOTIVO_NEGOCIACAO)
    assert saida.estado is not None
    assert saida.estado.handoff_solicitado and saida.estado.motivo_handoff == "negociacao"
    assert saida.estado.desconto.liberado == Dinheiro.zero()
    assert [e[0] for e in saida.eventos] == [EVENTO, "handoff"]
    assert saida.eventos[0][1] == {"tipo": "vendedor"}
    assert saida.eventos[1][1] == {"motivo": "negociacao"}


async def test_ameaca_nao_escreve_oferta_nem_degrau_mesmo_com_cor_mais_barata_e_degrau() -> None:
    amb = await _amb([*ITENS_PADRAO, ROSA_MAIS_BARATA])
    saida = await ameaca.processar(_ctx(amb), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert saida.texto == aviso_de_handoff(MOTIVO_NEGOCIACAO)
    assert "Rosa" not in saida.texto and "Consigo" not in saida.texto
    assert saida.estado is not None and not saida.estado.oferta_cor_barata_feita
    assert saida.estado.desconto.liberado == Dinheiro.zero()


async def test_ameaca_sem_estoque_ou_config_tambem_passa_ao_vendedor() -> None:
    """O handoff nao depende do estoque: nao ha mais contraproposta a calcular."""
    saida = await ameaca.processar(_ctx(None), _estado(), PERGUNTA_DE_CADASTRO, [])
    assert saida.texto == aviso_de_handoff(MOTIVO_NEGOCIACAO)
    assert saida.estado is not None and saida.estado.handoff_solicitado


async def test_com_a_ferramenta_ja_chamada_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Consigo R$ 50,00 de desconto. Fechamos?"
    saida = await ameaca.processar(_ctx(amb), _estado(), texto, [_rodou("liberar_desconto")])
    assert saida.texto == texto and saida.estado is None and saida.eventos == ()


async def test_sem_ameaca_ou_sem_preco_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Para quando você pensa em comprar?"
    assert (await ameaca.processar(_ctx(amb, "oi"), _estado(), texto, [])).texto == texto
    assert (await ameaca.processar(_ctx(amb), _estado(None), texto, [])).texto == texto


async def test_com_vendedor_ja_chamado_o_texto_fica() -> None:
    amb = await _amb()
    texto = "Um vendedor vai te atender."
    estado = _estado(handoff_solicitado=True)
    assert (await ameaca.processar(_ctx(amb), estado, texto, [])).texto == texto


async def test_ficha_na_tela_nao_e_trocada_pelo_codigo() -> None:
    """Com a ficha de confirmacao no ar, so a reescrita da IA (verificador) refaz a ficha."""
    amb = await _amb()
    estado = _estado(confirmacao={"proposta": {}, "rodada": "r1"})
    texto = "Posso ver com o vendedor."
    assert (await ameaca.processar(_ctx(amb), estado, texto, [])).texto == texto


def test_ordem_do_gancho_entre_o_preco_e_a_cor_mais_barata() -> None:
    g = ganchos_padrao()
    nomes = [x.__module__.rsplit(".", 1)[-1] for x in g.depois]
    assert nomes.index("preco_pedido") < nomes.index("ameaca") < nomes.index("cor_mais_barata")
    # a abertura (spec 056) e a ultima da cadeia; a ameaca vem logo antes
    assert g.antes[-2].__module__.rsplit(".", 1)[-1] == "ameaca"
    assert "ameaca" in [v.__module__.rsplit(".", 1)[-1] for v in g.verificadores]
