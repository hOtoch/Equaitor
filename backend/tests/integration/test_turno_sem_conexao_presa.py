"""O turno nao segura conexao do banco enquanto a IA pensa (spec 022).

Caso de 2026-12-09: teste do dono no simulador com 30+ conversas ao mesmo tempo, 277 respostas,
38,6 s de espera media e o worker no pico de 10 jobs (o padrao do arq). Com 40 jobs e um pool de
15 conexoes por processo, uma conexao emprestada durante os ~8 s da chamada ao LLM travaria o
pool. Aqui o LLM espiao le `engine.pool.checkedout()` DENTRO de `responder`: tem de ser 0.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.canal.webchat import WebChatAdapter, topico_webchat
from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.onboarding import SituacaoLojasSql
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.application.llm import ChamadaFerramenta, RespostaLLM
from app.application.onboarding import GuardaLiberacao, SessoesSimuladorEmMemoria
from app.infra.composicao import montar_processar_conversa
from app.infra.seed import LOJA_DEMO_ID, semear

pytestmark = pytest.mark.integration

HOJE = date(2026, 12, 9)


class _LLMEspiao(FakeLLM):
    """FakeLLM que anota quantas conexoes do pool estao emprestadas dentro de cada chamada."""

    def __init__(self, roteiro: list[RespostaRoteirizada], session: AsyncSession) -> None:
        super().__init__(roteiro)
        self._engine = session.bind
        self.emprestadas: list[int] = []

    async def responder(self, *args: Any, **kwargs: Any) -> RespostaLLM:
        self.emprestadas.append(self._engine.pool.checkedout())  # type: ignore[union-attr]
        return await super().responder(*args, **kwargs)


async def test_turno_nao_segura_conexao_do_banco_durante_o_llm(
    db_url: str, session: AsyncSession
) -> None:
    await semear(db_url)
    lead_id, conversa = await RepositorioConversasSql(session).obter_ou_criar(
        LOJA_DEMO_ID, Canal.WEBCHAT, "s1"
    )
    # spec 056: a 1a resposta sem nome e a abertura fixa (sem LLM); aqui a IA ja respondeu antes
    await RepositorioAtendimentoSql(session).salvar(
        LOJA_DEMO_ID, lead_id, EstadoAtendimento(ultima_resposta_ia="Oi! Qual iPhone?")
    )
    await RepositorioConversasSql(session).registrar_entrada(
        conversa,
        MensagemEntrada(
            LOJA_DEMO_ID, Canal.WEBCHAT, uuid4().hex, "s1", TipoMensagem.TEXTO,
            "oi, quero um iphone 16 128", None, datetime.now(UTC),
        ),
    )  # fmt: skip
    interesse = {"modelo": "iPhone 16", "capacidade": "128GB", "cor": None}
    llm = _LLMEspiao(
        [
            RespostaRoteirizada(
                chamadas=[
                    ChamadaFerramenta("t1", "registrar_interesse", interesse),
                    ChamadaFerramenta("t2", "consultar_estoque", interesse),
                ]
            ),
            RespostaRoteirizada(texto="Temos sim! Pra quando você pensa em comprar?"),
        ],
        session,
    )
    barramento = BarramentoEmMemoria()
    publicadas = barramento.assinar(topico_webchat(LOJA_DEMO_ID, "s1"))
    simulador = SessoesSimuladorEmMemoria()
    await simulador.registrar(LOJA_DEMO_ID, "s1")
    caso = montar_processar_conversa(
        session,
        llm=llm,
        canais={Canal.WEBCHAT: WebChatAdapter(barramento)},
        hoje=lambda: HOJE,
        guarda=GuardaLiberacao(SituacaoLojasSql(session), simulador),  # a leitura real da guarda
    )

    await caso(conversa)

    assert await anext(publicadas)  # a resposta saiu
    assert len(llm.emprestadas) >= 2  # a rodada com ferramenta e a resposta em texto
    assert llm.emprestadas == [0] * len(llm.emprestadas)
