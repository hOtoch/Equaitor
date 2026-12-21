"""Worker arq. Comando (a partir de backend/): `uv run arq app.infra.worker.WorkerSettings`.

`processar_conversa` aplica o debounce e a trava (`ProcessarQuandoQuieto`) e chama o hook
`ctx["processar"]`: por padrao o `ProcessarConversa` real (`composicao.criar_processador`);
testes injetam o proprio hook (ex.: com FakeLLM) em `ctx` antes do startup.

`followup_cron` (a cada 5 min) manda o follow-up automatico aos leads parados via o hook
`ctx["followup"]` (por padrao `composicao.criar_followups`, montado na primeira rodada).

`sincronizar_erp_cron` (a cada 5 min) sincroniza o estoque das lojas com ERP ativo cujo intervalo
venceu, via `ctx["sincronizar_erp"]` (por padrao `composicao.criar_sincronizador_erp`).

`sugerir_cadastro_erp_cron` (spec 042, a cada 5 min) pede a sugestao da IA para os pendentes do
cadastro do ERP (teto diario por loja), via `ctx["sugerir_cadastro_erp"]` (por padrao
`sugestao_cadastro.criar_sugestao_cadastro_erp`).

`vigia_job(conversa_id, mensagem_id)` (M13, #98) confere se a mensagem do cliente foi respondida,
via `ctx["vigia"]` (por padrao `ganchos.vigia.criar_job`); `limpar_rastros_cron` (M13, #108)
apaga os rastros vencidos, via `ctx["limpar_rastros"]` (por padrao
`ganchos.rastro.criar_limpeza`). Ambos comecam no-op.

`analisar_qualidade_cron` (M25, #275, 07h UTC = 04h de Brasilia) analisa as conversas reais do dia
anterior (checagens por codigo, sem LLM) e apaga o resultado com mais de `QUALIDADE_DIAS`, via
`ctx["analisar_qualidade"]` (por padrao `ganchos.qualidade.criar_rotina_diaria`).

`retorno_ia_cron` (M21, #222, a cada minuto) devolve a conversa a IA quando o vendedor nao
respondeu no prazo da loja, via `ctx["retorno_ia"]` (por padrao `ganchos.retorno_ia.criar_cron`).

`retomada_horario_cron` (spec 034, a cada minuto) responde, na abertura do horario da IA, as
conversas que calaram fora dele (ate 72 h), via `ctx["retomada_horario"]` (por padrao
`composicao.criar_retomada_horario`).

`varredura_sem_resposta_cron` (spec 031, a cada minuto) acha a conversa da IA com a mensagem do
cliente sem resposta ha mais de 5 min e aplica a regra unica de recuperacao (nova tentativa e,
na 2a, o vendedor), via `ctx["varredura_sem_resposta"]` (por padrao
`composicao.criar_varredura_sem_resposta`, com `ctx["recuperacao"]` se o processar real existir).

`lembrete_visita_cron` (spec 073, a cada minuto) manda o lembrete das visitas a loja que chegaram
na hora (texto fixo, sem LLM, uma vez so), via `ctx["lembrete_visita"]` (por padrao
`composicao.criar_lembretes_visita`).

`executar_rodada_eval(rodada_id)` (spec 036) roda a rodada do botao "Rodar eval" do admin (o
`ExecutarRodada` com a LLM real, ~20 min), via `ctx["executar_rodada_eval"]` (por padrao
`composicao.criar_executar_rodada_eval`; o repositorio abre uma sessao curta e comita a cada
gravacao, para a tela ver o andamento). Uma rodada por vez por processo, devolvida a fila quando
ocupado; `timeout` de 1 h e sem nova tentativa do arq. Na subida
(`iniciar`) a rodada que ficou `RODANDO` vira `FALHOU` ("interrompida") via
`ctx["marcar_interrompidas"]`; falha ali vai para o log e nao derruba o worker.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from arq import cron
from arq.connections import RedisSettings
from arq.worker import func

from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.db.session import criar_engine, criar_session_factory
from app.application.agendamento import ProcessarQuandoQuieto
from app.application.eval_curadoria import TIMEOUT_JOB_RODADA
from app.infra.composicao import (
    PREFIXO_FILA,
    criar_agendador,
    criar_executar_rodada_eval,
    criar_followups,
    criar_gancho_handoff,
    criar_lembretes_visita,
    criar_marcador_de_interrompidas,
    criar_processador,
    criar_recuperacao_turno,
    criar_retomada_horario,
    criar_sincronizador_erp,
    criar_varredura_sem_resposta,
)
from app.infra.fila import FUNCAO_PROCESSAR, RelogioParede, TravaRedis
from app.infra.fila_eval import FUNCAO_EXECUTAR_RODADA_EVAL
from app.infra.ganchos import qualidade as ganchos_qualidade
from app.infra.ganchos import rastro as ganchos_rastro
from app.infra.ganchos import retorno_ia as ganchos_retorno_ia
from app.infra.ganchos import vigia as ganchos_vigia
from app.infra.settings import get_settings
from app.infra.sugestao_cadastro import criar_sugestao_cadastro_erp

log = logging.getLogger(__name__)


async def iniciar(ctx: dict[str, Any]) -> None:
    """Monta o caso de uso. `ctx["processar"]` ja presente substitui o orquestrador real."""
    settings = get_settings()
    redis = ctx["redis"]
    if "processar" not in ctx:
        engine = criar_engine(settings.database_url)
        ctx["engine"] = engine
        factory = criar_session_factory(engine)
        ctx["factory"] = factory
        barramento = BarramentoRedis(redis)
        aviso_handoff = criar_gancho_handoff(
            factory, redis=redis, barramento=barramento, settings=settings
        )
        ctx["processar"] = criar_processador(
            factory,
            redis=redis,
            settings=settings,
            barramento=barramento,
            aviso_handoff=aviso_handoff,
        )
        # turno que falha ou estoura: nova tentativa e, na 2a falha, o vendedor (spec 031)
        ctx["recuperacao"] = criar_recuperacao_turno(
            factory,
            redis=redis,
            settings=settings,
            barramento=barramento,
            aviso_handoff=aviso_handoff,
        )
    ctx["caso"] = ProcessarQuandoQuieto(
        agendador=criar_agendador(redis, settings),
        trava=TravaRedis(redis),
        relogio=RelogioParede(),
        processar=ctx["processar"],
        janela_s=settings.fila_janela_s,
        trava_ttl_s=settings.fila_trava_ttl_s,
        renovacao_trava_s=settings.fila_trava_renovacao_s,
        recuperacao=ctx.get("recuperacao"),
    )
    await _marcar_rodadas_interrompidas(ctx)


async def _marcar_rodadas_interrompidas(ctx: dict[str, Any]) -> None:
    """A rodada do eval que estava `RODANDO` quando o worker caiu vira `FALHOU` ("interrompida").
    Sem hook e sem `factory` (testes que injetam o `processar`) nao ha banco para olhar."""
    if "marcar_interrompidas" not in ctx:
        if "factory" not in ctx:
            return
        ctx["marcar_interrompidas"] = criar_marcador_de_interrompidas(ctx["factory"])
    try:
        marcadas: int = await ctx["marcar_interrompidas"]()
    except Exception:
        log.exception("nao consegui marcar as rodadas do eval interrompidas")
        return
    if marcadas:
        log.warning("rodada(s) do eval interrompida(s) pelo reinicio do worker: %s", marcadas)


async def followup_cron(ctx: dict[str, Any]) -> int:
    """Rodada do follow-up automatico. Devolve quantas mensagens enviou."""
    if "followup" not in ctx:
        settings = get_settings()
        if "factory" not in ctx:
            engine = criar_engine(settings.database_url)
            ctx["engine"] = engine
            ctx["factory"] = criar_session_factory(engine)
        ctx["followup"] = criar_followups(ctx["factory"], redis=ctx["redis"], settings=settings)
    enviados: int = await ctx["followup"]()
    if enviados:
        log.info("follow-up automatico: %s mensagem(ns) enviada(s)", enviados)
    return enviados


async def sincronizar_erp_cron(ctx: dict[str, Any]) -> int:
    """Rodada da sincronizacao do estoque do ERP. Devolve quantas lojas sincronizou."""
    if "sincronizar_erp" not in ctx:
        settings = get_settings()
        if "factory" not in ctx:
            engine = criar_engine(settings.database_url)
            ctx["engine"] = engine
            ctx["factory"] = criar_session_factory(engine)
        ctx["sincronizar_erp"] = criar_sincronizador_erp(ctx["factory"])
    sincronizadas: int = await ctx["sincronizar_erp"]()
    if sincronizadas:
        log.info("sincronizacao do ERP: %s loja(s) sincronizada(s)", sincronizadas)
    return sincronizadas


async def sugerir_cadastro_erp_cron(ctx: dict[str, Any]) -> int:
    """Rodada da sugestao da IA para os pendentes do cadastro do ERP (spec 042).

    Devolve quantas sugestoes validas gravou.
    """
    if "sugerir_cadastro_erp" not in ctx:
        _garantir_factory(ctx)
        ctx["sugerir_cadastro_erp"] = criar_sugestao_cadastro_erp(
            ctx["factory"], settings=get_settings()
        )
    sugeridas: int = await ctx["sugerir_cadastro_erp"]()
    if sugeridas:
        log.info("cadastro do ERP: %s sugestao(oes) da IA gravada(s)", sugeridas)
    return sugeridas


def _garantir_factory(ctx: dict[str, Any]) -> None:
    if "factory" not in ctx:
        engine = criar_engine(get_settings().database_url)
        ctx["engine"] = engine
        ctx["factory"] = criar_session_factory(engine)


async def vigia_job(ctx: dict[str, Any], conversa_id: str, mensagem_id: str) -> None:
    """Vigia do silencio da IA para uma mensagem do cliente (agendado pelo gancho pos-registro)."""
    if "vigia" not in ctx:
        _garantir_factory(ctx)
        ctx["vigia"] = ganchos_vigia.criar_job(ctx["factory"], get_settings())
    await ctx["vigia"](UUID(conversa_id), UUID(mensagem_id))


async def limpar_rastros_cron(ctx: dict[str, Any]) -> int:
    """Limpeza diaria dos rastros de turno vencidos. Devolve quantos apagou."""
    if "limpar_rastros" not in ctx:
        _garantir_factory(ctx)
        ctx["limpar_rastros"] = ganchos_rastro.criar_limpeza(ctx["factory"], get_settings())
    apagados: int = await ctx["limpar_rastros"]()
    if apagados:
        log.info("limpeza do rastro: %s rastro(s) apagado(s)", apagados)
    return apagados


async def retorno_ia_cron(ctx: dict[str, Any]) -> int:
    """Rodada do retorno da IA (a cada minuto). Devolve quantas conversas tratou."""
    if "retorno_ia" not in ctx:
        _garantir_factory(ctx)
        ctx["retorno_ia"] = ganchos_retorno_ia.criar_cron(
            ctx["factory"], get_settings(), redis=ctx["redis"]
        )
    tratadas: int = await ctx["retorno_ia"]()
    if tratadas:
        log.info("retorno da IA: %s conversa(s) tratada(s)", tratadas)
    return tratadas


async def varredura_sem_resposta_cron(ctx: dict[str, Any]) -> int:
    """Rodada da varredura de mensagens sem resposta (a cada minuto). Devolve quantas conversas
    tratou."""
    if "varredura_sem_resposta" not in ctx:
        _garantir_factory(ctx)
        # `ctx["recuperacao"]` so existe quando o `processar` real foi montado em `iniciar`
        ctx["varredura_sem_resposta"] = criar_varredura_sem_resposta(
            ctx["factory"],
            redis=ctx["redis"],
            settings=get_settings(),
            recuperacao=ctx.get("recuperacao"),
        )
    tratadas: int = await ctx["varredura_sem_resposta"]()
    if tratadas:
        log.info("varredura sem resposta: %s conversa(s) tratada(s)", tratadas)
    return tratadas


async def retomada_horario_cron(ctx: dict[str, Any]) -> int:
    """Retomada na abertura do horario da IA (a cada minuto, spec 034). Devolve quantas conversas
    retomou."""
    if "retomada_horario" not in ctx:
        _garantir_factory(ctx)
        ctx["retomada_horario"] = criar_retomada_horario(
            ctx["factory"], redis=ctx["redis"], settings=get_settings()
        )
    retomadas: int = await ctx["retomada_horario"]()
    if retomadas:
        log.info("retomada do horario: %s conversa(s) retomada(s)", retomadas)
    return retomadas


async def lembrete_visita_cron(ctx: dict[str, Any]) -> int:
    """Lembrete das visitas a loja (a cada minuto, spec 073). Devolve quantos enviou."""
    if "lembrete_visita" not in ctx:
        _garantir_factory(ctx)
        ctx["lembrete_visita"] = criar_lembretes_visita(
            ctx["factory"], redis=ctx["redis"], settings=get_settings()
        )
    enviados: int = await ctx["lembrete_visita"]()
    if enviados:
        log.info("lembrete da visita: %s mensagem(ns) enviada(s)", enviados)
    return enviados


async def analisar_qualidade_cron(ctx: dict[str, Any]) -> int:
    """Analise diaria da qualidade da IA (04h de Brasilia): ontem + limpeza. Devolve quantas
    conversas analisou."""
    if "analisar_qualidade" not in ctx:
        _garantir_factory(ctx)
        ctx["analisar_qualidade"] = ganchos_qualidade.criar_rotina_diaria(
            ctx["factory"], get_settings()
        )
    analisadas: int = await ctx["analisar_qualidade"]()
    return analisadas


ESPERA_EVAL_OCUPADO_S = 60  # com outra rodada rodando, o job volta para a fila depois disso
TIMEOUT_EXECUTAR_RODADA_EVAL_S = int(TIMEOUT_JOB_RODADA.total_seconds())


async def executar_rodada_eval(ctx: dict[str, Any], rodada_id: str) -> None:
    """Executa a rodada do eval (so se estiver `NA_FILA`; o `ExecutarRodada` ignora as outras).

    Uma por vez neste processo: ocupado, o job se devolve a fila com id novo e termina na hora
    (nao prender vaga do arq nem gastar o `timeout` do job).
    """
    if "executar_rodada_eval" not in ctx:
        _garantir_factory(ctx)
        ctx["executar_rodada_eval"] = criar_executar_rodada_eval(ctx["factory"])
    semaforo: asyncio.Semaphore = ctx.setdefault("semaforo_rodada_eval", asyncio.Semaphore(1))
    if semaforo.locked():
        await ctx["redis"].enqueue_job(
            FUNCAO_EXECUTAR_RODADA_EVAL,
            rodada_id,
            _job_id=f"{PREFIXO_FILA}eval-rodada:{rodada_id}:espera:{uuid4().hex}",
            _defer_by=timedelta(seconds=ESPERA_EVAL_OCUPADO_S),
        )
        return
    async with semaforo:
        await ctx["executar_rodada_eval"](UUID(rodada_id))


async def encerrar(ctx: dict[str, Any]) -> None:
    engine = ctx.get("engine")
    if engine is not None:
        await engine.dispose()


async def processar_conversa(ctx: dict[str, Any], conversa_id: str) -> None:
    await ctx["caso"](UUID(conversa_id))


class WorkerSettings:
    functions = [
        func(processar_conversa, name=FUNCAO_PROCESSAR, keep_result=0, timeout=300),
        func(vigia_job, name="vigia", keep_result=0),
        func(
            executar_rodada_eval,
            name=FUNCAO_EXECUTAR_RODADA_EVAL,
            keep_result=0,
            timeout=TIMEOUT_EXECUTAR_RODADA_EVAL_S,
            max_tries=1,
        ),
    ]
    cron_jobs = [
        cron(
            followup_cron,
            name="followup_automatico",
            minute=set(range(0, 60, 5)),
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=300,
        ),
        cron(
            sincronizar_erp_cron,
            name="sincronizar_estoque_erp",
            minute=set(range(0, 60, 5)),
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=600,
        ),
        cron(
            sugerir_cadastro_erp_cron,
            name="sugerir_cadastro_erp",
            minute=set(range(0, 60, 5)),
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=300,
        ),
        cron(
            retorno_ia_cron,
            name="retorno_ia",
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=120,
        ),
        cron(
            varredura_sem_resposta_cron,
            name="varredura_sem_resposta",
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=240,
        ),
        cron(
            retomada_horario_cron,
            name="retomada_horario",
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=240,
        ),
        cron(
            lembrete_visita_cron,
            name="lembrete_visita",
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=240,
        ),
        cron(
            limpar_rastros_cron,
            name="limpar_rastros",
            hour=3,
            minute=30,
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=300,
        ),
        cron(
            analisar_qualidade_cron,
            name="analisar_qualidade",
            hour=7,  # UTC: 04h em Brasilia (a VPS roda em UTC e o dia analisado nao depende disso)
            minute=0,
            run_at_startup=False,
            unique=True,
            keep_result=0,
            timeout=1800,
        ),
    ]
    on_startup = iniciar
    on_shutdown = encerrar
    redis_settings = RedisSettings.from_dsn(get_settings().redis_url)
    max_jobs = get_settings().worker_max_jobs  # lido no import, como o redis_settings
    job_timeout = 300  # explicito: o turno da conversa pode durar ate 5 min (a trava cobre isso)
