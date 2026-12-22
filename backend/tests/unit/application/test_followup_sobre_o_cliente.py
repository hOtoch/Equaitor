"""Spec 075 (EQ-577): o contexto do redator do follow-up traz "SOBRE O CLIENTE"."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.canal import Canal
from app.application.config.memoria import criar_casos_em_memoria
from app.application.followup import CandidatoFollowup, RedatorFollowupLLM
from app.application.llm import BlocoTexto
from app.domain.ficha import Ficha
from app.domain.kanban import Etapa
from app.domain.valores import Dinheiro
from app.infra.seed import aplicar_dados

AGORA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)


async def _contexto(estado: EstadoAtendimento, redacao: str) -> str:
    """O que o redator manda ao LLM (falso) para o lead com este estado."""
    casos = criar_casos_em_memoria()
    loja_id = await casos.criar_loja("Loja Teste")
    await aplicar_dados(casos, loja_id)
    atendimento = RepositorioAtendimentoEmMemoria()
    lead_id = uuid4()
    await atendimento.salvar(loja_id, lead_id, estado)
    llm = FakeLLM([RespostaRoteirizada(texto="Oi! Ainda posso te ajudar?")])
    redator = RedatorFollowupLLM(
        llm=llm,
        config=casos,
        atendimento=atendimento,
        transcricao=RepositorioTranscricaoEmMemoria(),
        agora=lambda: AGORA,
    )
    candidato = CandidatoFollowup(
        loja_id=loja_id,
        lead_id=lead_id,
        conversa_id=uuid4(),
        canal=Canal.WEBCHAT,
        contato="x",
        etapa=Etapa.INTERESSE_QUALIFICADO,
        dono="ia",
        ultima_mensagem_em=AGORA - timedelta(hours=3),
        ultima_mensagem_do_cliente=False,
        tentativas=0,
        ultimo_followup_em=None,
    )
    if redacao == "followup":
        await redator.redigir(candidato, tentativa=1, max_tentativas=2)
    elif redacao == "recontato":
        await redator.redigir_recontato(candidato)
    else:
        await redator.redigir_retomada(candidato)
    (mensagem,) = llm.chamadas[0].mensagens
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


@pytest.mark.parametrize("redacao", ["followup", "recontato", "retomada"])
async def test_contexto_do_redator_traz_sobre_o_cliente(redacao: str) -> None:
    estado = EstadoAtendimento(
        ficha=Ficha.vazia().com(uso="fotos", orcamento_max=Dinheiro(Decimal(4000))),
        fatos_cliente=({"tipo": "para_quem", "texto": "pra minha filha"},),
    )

    contexto = await _contexto(estado, redacao)

    assert (
        "SOBRE O CLIENTE (só para você, não repita em lista):\n"
        "- Para quem: pra minha filha\n"
        "- Uso: fotos\n"
    ) in contexto
    assert contexto.index("SOBRE O CLIENTE") < contexto.index("ÚLTIMAS MENSAGENS")


async def test_orcamento_fica_fora_do_contexto_do_followup() -> None:
    """O redator nao cita valor (`texto_tem_valor` descartaria o follow-up): sem orcamento."""
    estado = EstadoAtendimento(
        ficha=Ficha.vazia().com(uso="fotos", orcamento_max=Dinheiro(Decimal(4000))),
    )

    contexto = await _contexto(estado, "followup")

    assert "- Uso: fotos" in contexto
    assert "Orçamento" not in contexto
    assert "4.000" not in contexto


async def test_sem_linhas_o_contexto_nao_tem_o_bloco() -> None:
    contexto = await _contexto(EstadoAtendimento(), "followup")

    assert "SOBRE O CLIENTE" not in contexto
