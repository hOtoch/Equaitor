"""Mensagens picadas na fila REAL (arq + Redis): 3 mensagens em sequencia viram 1 resposta so.

Caso 13 do roteiro da Power ("3 mensagens seguidas em 5 s"). O debounce e o mesmo do producao
(`ProcessarQuandoQuieto` + `AgendadorArq` + `TravaRedis`), com a janela encolhida para o teste
rodar em segundos: as 3 mensagens chegam dentro da janela, cada uma empurra o prazo, e so o job da
ultima processa. O LLM e o FakeLLM (nunca chama API paga).
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import AsyncIterator
from uuid import UUID

import httpx
import pytest
from arq.connections import ArqRedis
from arq.worker import Worker, func
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.canal.webchat import topico_webchat
from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.models import Lead
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agendamento import ProcessarQuandoQuieto
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import BlocoTexto, ChamadaFerramenta, MensagemLLM
from app.application.onboarding import SessoesSimuladorEmMemoria
from app.infra.composicao import criar_processador
from app.infra.dependencias import get_agendar, get_barramento, get_session, get_sessoes_simulador
from app.infra.fila import FUNCAO_PROCESSAR, AgendadorArq, RelogioParede, TravaRedis
from app.infra.seed import LOJA_DEMO_ID, semear
from app.infra.settings import get_settings
from app.main import app
from tests.integration.conftest import aplicar_migrations

pytestmark = pytest.mark.integration

# sessoes do simulador registradas pelos testes (o chat web so aceita sessao registrada)
SESSOES = SessoesSimuladorEmMemoria()
JANELA = 0.8
INTERVALO = 0.25  # 3 mensagens em 0,5 s: dentro da janela, como "3 em 5 s" com a janela de 10 s
FALAS = ["oi", "quero um iphone 16", "de 128gb, preto"]


@pytest.fixture
async def ambiente(
    db_url: str, redis_pool: ArqRedis, prefixo_redis: str
) -> AsyncIterator[tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession], AgendadorArq, str]]:
    await aplicar_migrations(db_url)
    await semear(db_url)
    engine = create_async_engine(db_url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    fila = f"{prefixo_redis}fila"
    agendador = AgendadorArq(redis_pool, janela_s=JANELA, prefixo=prefixo_redis, nome_fila=fila)

    async def _sessao() -> AsyncIterator[AsyncSession]:
        async with factory() as s:
            yield s

    app.dependency_overrides[get_session] = _sessao
    app.dependency_overrides[get_barramento] = lambda: BarramentoRedis(redis_pool)
    app.dependency_overrides[get_agendar] = lambda: agendador.agendar
    app.dependency_overrides[get_sessoes_simulador] = lambda: SESSOES
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as c:
        yield c, factory, agendador, fila
    app.dependency_overrides.clear()
    await engine.dispose()


def _worker(
    redis_pool: ArqRedis,
    factory: async_sessionmaker[AsyncSession],
    agendador: AgendadorArq,
    fila: str,
    prefixo: str,
    llm: FakeLLM,
) -> Worker:
    processar = criar_processador(
        factory,
        redis=redis_pool,
        settings=get_settings(),
        llm=llm,
        barramento=BarramentoRedis(redis_pool),
    )
    caso = ProcessarQuandoQuieto(
        agendador=agendador,
        trava=TravaRedis(redis_pool, prefixo=prefixo),
        relogio=RelogioParede(),
        processar=processar,
        janela_s=JANELA,
        espera_trava_s=0.1,
    )

    async def processar_conversa(ctx: dict[str, object], conversa_id: str) -> None:
        await caso(UUID(conversa_id))

    return Worker(
        functions=[func(processar_conversa, name=FUNCAO_PROCESSAR, keep_result=0)],
        redis_pool=redis_pool,
        queue_name=fila,
        burst=False,  # roda DURANTE o envio: o debounce so vale com o worker de olho na fila
        poll_delay=0.05,
        handle_signals=False,
    )


def _textos_do_cliente(mensagens: list[MensagemLLM]) -> str:
    return " ".join(
        b.texto
        for m in mensagens
        if m.papel == "user"
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    )


async def _ja_respondeu(factory: async_sessionmaker[AsyncSession]) -> None:
    """Spec 056: a 1a resposta sem nome e a abertura fixa (sem LLM); este teste mira a rodada
    unica das tres mensagens, entao o estado ja diz que a IA respondeu antes."""
    async with factory() as s:
        lead_id = (await s.execute(select(Lead.id))).scalar_one()
        await RepositorioAtendimentoSql(s).salvar(
            LOJA_DEMO_ID, lead_id, EstadoAtendimento(ultima_resposta_ia="Oi! Qual iPhone?")
        )


async def test_tres_mensagens_seguidas_viram_uma_resposta_unica_e_completa(
    ambiente: tuple[httpx.AsyncClient, async_sessionmaker[AsyncSession], AgendadorArq, str],
    redis_pool: ArqRedis,
    prefixo_redis: str,
) -> None:
    cliente, factory, agendador, fila = ambiente
    sessao = "sessao-picadas"
    produto = {"modelo": "iPhone 16", "capacidade": "128GB", "cor": "Preto"}
    llm = FakeLLM(
        [
            RespostaRoteirizada(
                chamadas=[
                    ChamadaFerramenta("t1", "registrar_interesse", produto),
                    ChamadaFerramenta("t2", "consultar_estoque", produto),
                ]
            ),
            RespostaRoteirizada(
                # spec 067: a troca antes do preco e assunto fora do conjunto (pediria reescrita);
                # a data e o proximo passo depois do item separado
                texto="Oi! Sou o Lucas, da Loja Demo. Separei o iPhone 16 128GB Preto. "
                "Pra quando você pensa em comprar?"
            ),
        ]
    )

    recebidas: list[dict[str, object]] = []
    chegou = asyncio.Event()
    ouvinte = BarramentoRedis(redis_pool).assinar(topico_webchat(LOJA_DEMO_ID, sessao))

    async def _coletar() -> None:
        async for msg in ouvinte:
            recebidas.append(msg)
            chegou.set()

    coleta = asyncio.create_task(_coletar())
    await asyncio.sleep(0.3)  # da tempo do SUBSCRIBE chegar ao Redis

    worker = _worker(redis_pool, factory, agendador, fila, prefixo_redis, llm)
    rodando = asyncio.create_task(worker.main())
    await SESSOES.registrar(LOJA_DEMO_ID, sessao)
    for n, texto in enumerate(FALAS):
        r = await cliente.post(
            f"/lojas/{LOJA_DEMO_ID}/simulador/sessoes/{sessao}/mensagens",
            json={"id_cliente": f"m{n}", "tipo": "texto", "texto": texto},
        )
        assert r.status_code == 202
        if n == 0:
            await _ja_respondeu(factory)
        await asyncio.sleep(INTERVALO)

    try:
        async with asyncio.timeout(15):
            await chegou.wait()
        await asyncio.sleep(JANELA + 0.5)  # uma 2a resposta (debounce quebrado) chegaria agora
    finally:
        # `Worker.close()` usa SIGUSR1 (nao existe no Windows): cancela a tarefa e fecha o pool
        for tarefa in (rodando, coleta):
            tarefa.cancel()
            with contextlib.suppress(asyncio.CancelledError, TimeoutError, RedisError):
                await tarefa
        with contextlib.suppress(Exception):
            await worker.pool.aclose(close_connection_pool=True)

    # uma resposta so, a de uma rodada so (2 chamadas ao LLM: ferramentas + texto)
    assert len(recebidas) == 1, recebidas
    assert "iPhone 16 128GB Preto" in str(recebidas[0]["texto"])
    assert len(llm.chamadas) == 2
    # completa: o LLM viu as tres mensagens juntas, na mesma rodada
    visto = _textos_do_cliente(llm.chamadas[0].mensagens)
    for texto in FALAS:
        assert texto in visto
    async with factory() as s:
        lead = (await s.execute(select(Lead))).scalar_one()
    assert lead.etapa == "interesse_identificado"
