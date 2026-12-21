"""Composicao: monta o `ProcessarConversa` real (SQL + LLM + estoque + canal) e o agendador.

API e worker compartilham `criar_agendador` (mesmo prefixo de chaves e mesma janela).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from typing import Any
from uuid import UUID

from arq.connections import ArqRedis
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.audio.stt_openai import STTOpenAI
from app.adapters.outbound.audio.stt_openai import criar_cliente_http as criar_cliente_openai
from app.adapters.outbound.audio.tts_openai import TTSOpenAI
from app.adapters.outbound.audio.tts_openai import criar_cliente_http as criar_cliente_tts
from app.adapters.outbound.barramento.painel import PublicadorPainelBarramento
from app.adapters.outbound.barramento.redis import BarramentoRedis
from app.adapters.outbound.canal.enviadas import RegistroEnviadasRedis
from app.adapters.outbound.canal.evolution import EvolutionAdapter
from app.adapters.outbound.canal.evolution_api import EvolutionGateway, criar_cliente_http
from app.adapters.outbound.canal.webchat import WebChatAdapter
from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.cadastro_erp import RepositorioCadastroErpSql
from app.adapters.outbound.db.conexao_erp import RepositorioConexaoErpSql
from app.adapters.outbound.db.config import (
    RepositorioConfigLojaSql,
    RepositorioEstoqueLocalSql,
    RepositorioLojasSql,
    RepositorioMapeamentoSkuSql,
    RepositorioVendedoresSql,
)
from app.adapters.outbound.db.distribuicao import AtribuicoesLeadSql
from app.adapters.outbound.db.eval_curadoria import RepositorioEvalSql
from app.adapters.outbound.db.followup import (
    RegistroTentativasSql,
    RepositorioConfigFollowupSql,
    RepositorioFollowupSql,
)
from app.adapters.outbound.db.horario_ia import RepositorioHorarioIaSql
from app.adapters.outbound.db.horario_ia_eventos import LeituraAvisoForaDoHorarioSql
from app.adapters.outbound.db.leitor_regras_equipe import LeitorRegrasEquipePorFabrica
from app.adapters.outbound.db.lembretes_visita import RepositorioLembretesVisitaSql
from app.adapters.outbound.db.onboarding import RepositorioOnboardingSql, SituacaoLojasSql
from app.adapters.outbound.db.painel import RepositorioPainelSql
from app.adapters.outbound.db.perfil_atendimento import LeitorPerfilAtivoPorFabrica
from app.adapters.outbound.db.processamento import RegistroEventosSql, RepositorioProcessamentoSql
from app.adapters.outbound.db.qualidade_fonte import FonteConversasSql
from app.adapters.outbound.db.qualidade_gravacao import GravacaoQualidadeSql
from app.adapters.outbound.db.recuperacao_turno import RecuperacaoTurnoSql
from app.adapters.outbound.db.retomada_horario import LeituraRetomadaSql
from app.adapters.outbound.db.session import unidade_de_trabalho
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.adapters.outbound.db.varredura import LeituraSemRespostaSql
from app.adapters.outbound.db.vinculo_erp import VinculosErpLeadSql
from app.adapters.outbound.db.vistos import VistosLeadSql
from app.adapters.outbound.estoque.banco import FonteEstoqueLocalSql
from app.adapters.outbound.estoque.planilha import PlanilhaAdapter
from app.adapters.outbound.mercadophone.cliente import ProvedorCliente
from app.adapters.outbound.mercadophone.conferencia import (
    ConferenciaItemMercadoPhone,
    RegrasDaLoja,
)
from app.adapters.outbound.mercadophone.pedido import PedidoMercadoPhone
from app.adapters.outbound.midia.disco import ArmazenamentoMidiaDisco
from app.adapters.outbound.simulador.sessoes_redis import SessoesSimuladorRedis
from app.application.agendamento import RecuperarTurno, TravaConversa
from app.application.agente.conversa_portas import ConversaLead
from app.application.agente.descartes import ContadorDescartes
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.processar_conversa import (
    MAX_ITERACOES_PADRAO,
    ProcessarConversa,
)
from app.application.agente.regras_equipe import LeitorRegrasEquipe
from app.application.agente.turno import GanchosTurno, ganchos_padrao
from app.application.audio_entrada import STTPort, TranscreverAudio
from app.application.audio_saida import ResponderEmAudio
from app.application.canal import BarramentoMensagens, Canal, CanalPort
from app.application.config.casos_de_uso import AoDesativarVendedores, CasosDeUsoConfig
from app.application.config.portas import SemIntegracaoEstoque
from app.application.distribuir_lead import DistribuirLead
from app.application.entrada import AposRegistrar, PreprocessadorEntrada
from app.application.entrada import mascarar as mascarar_entrada
from app.application.estoque import EstoquePort
from app.application.estoque_ao_vivo import EstoqueConferidoAoVivo
from app.application.estoque_erp import FontesErpPorLoja, SincronizarEstoqueErp
from app.application.estoque_resiliente import EstoqueResiliente
from app.application.eval_curadoria import (
    ExecutarRodada,
    ExecutorEval,
    ItemEval,
    MarcacaoGravada,
    MarcarInterrompidas,
    RodadaEval,
)
from app.application.exportar_handoff_erp import ExportarHandoffParaErp, ServicosDaExportacao
from app.application.followup import EnviarFollowups, RedatorFollowupLLM
from app.application.fotos import RepositorioFotos
from app.application.handoff import AoSolicitarHandoff, CasosHandoff, GanchosHandoff
from app.application.lembrete_visita import EnviarLembretesVisita
from app.application.llm import LLMPort, MensagemLLM
from app.application.midia import ArmazenamentoMidia
from app.application.notificar_vendedor import NotificarVendedorNoHandoff, ServicosDaDistribuicao
from app.application.onboarding import CasosOnboarding, GuardaLiberacao
from app.application.onboarding.conexao import ConexaoWhatsappGateway
from app.application.painel.casos_de_uso import CasosPainel
from app.application.painel.publicador import PublicadorPainel, PublicadorPainelNulo
from app.application.pedido_erp import PedidoPort
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.application.qualidade.analisar import AnalisarDia
from app.application.retomada_horario import CandidataRetomada, RetomarAposHorario
from app.application.taxas_erp import FontesTaxasPorLoja, SincronizarTaxasErp
from app.application.varredura_sem_resposta import (
    CandidataSemResposta,
    VarrerSemResposta,
)
from app.application.whatsapp import RegistroEnviadas, WhatsAppGateway
from app.domain.eval_curadoria import DecisaoCaso, Marcacao
from app.domain.horario_ia import SituacaoIa
from app.domain.qualidade.modelos import Limites
from app.infra.eval_rodada import ExecutorEvalPasso
from app.infra.fila import AgendadorArq, DescartesRedis, RelogioParede, TravaRedis
from app.infra.ganchos import comandos as ganchos_comandos
from app.infra.ganchos import fotos as ganchos_fotos
from app.infra.ganchos import rastro as ganchos_rastro
from app.infra.ganchos import vigia as ganchos_vigia
from app.infra.llm import criar_llm
from app.infra.mercadophone import (
    FontesErpMercadoPhone,
    RegrasCadastroPorFabrica,
    clientes_por_loja,
)
from app.infra.perfil_atendimento import ConsultaPerfilSql
from app.infra.relogio import RelogioParedeSistema, RelogioSistema
from app.infra.settings import Settings, get_settings
from app.infra.simulador import PREFIXO_SIMULADOR

log = logging.getLogger(__name__)

PREFIXO_FILA = ""
"""Prefixo das chaves da fila; API e worker precisam usar o mesmo."""

_BRASILIA = timezone(timedelta(hours=-3))  # sem DST desde 2019; evita depender do tzdata


def hoje_brasil() -> date:
    return datetime.now(UTC).astimezone(_BRASILIA).date()


def criar_agendador(redis: ArqRedis, settings: Settings | None = None) -> AgendadorArq:
    settings = settings or get_settings()
    return AgendadorArq(redis, janela_s=settings.fila_janela_s, prefixo=PREFIXO_FILA)


def montar_guarda(
    session: AsyncSession, redis: Redis, prefixo: str = PREFIXO_SIMULADOR
) -> GuardaLiberacao:
    """Trava da IA: so responde com a loja liberada (ou no simulador autenticado do painel)."""
    return GuardaLiberacao(
        SituacaoLojasSql(session),
        SessoesSimuladorRedis(redis, prefixo=prefixo),
        RepositorioHorarioIaSql(session),
    )


def montar_casos_onboarding(session: AsyncSession, gateway: WhatsAppGateway) -> CasosOnboarding:
    return CasosOnboarding(
        RepositorioOnboardingSql(session),
        SituacaoLojasSql(session),
        montar_casos_config(session),
        ConexaoWhatsappGateway(gateway),
        RelogioParedeSistema(),
        ConsultaPerfilSql(session),
    )


def criar_ganchos_entrada(
    factory: async_sessionmaker[AsyncSession], settings: Settings | None = None
) -> tuple[tuple[PreprocessadorEntrada, ...], tuple[AposRegistrar, ...]]:
    """Ganchos do `ReceberMensagem` na ordem fixa: `(preprocessadores, apos_registrar)`.

    Antes de registrar: comandos (#103) -> mascarar (#99). Depois de registrar: vigia (#98).
    """
    settings = settings or get_settings()
    return (
        (ganchos_comandos.criar(factory, settings), mascarar_entrada.processar),
        (ganchos_vigia.criar(factory, settings),),
    )


def montar_casos_config(
    session: AsyncSession, *, ao_desativar_vendedores: AoDesativarVendedores | None = None
) -> CasosDeUsoConfig:
    return CasosDeUsoConfig(
        ao_desativar_vendedores=ao_desativar_vendedores,
        lojas=RepositorioLojasSql(session),
        config=RepositorioConfigLojaSql(session),
        estoque=RepositorioEstoqueLocalSql(session),
        mapeamento=RepositorioMapeamentoSkuSql(session),
        vendedores=RepositorioVendedoresSql(session),
        integracao=SemIntegracaoEstoque(),
        conexoes_erp=RepositorioConexaoErpSql(session),
    )


def montar_distribuir_lead(session: AsyncSession) -> DistribuirLead:
    """Distribuicao de leads por porcentagem sobre uma sessao.

    Nao faz commit: o chamador (handoff) commita; a trava por loja dura ate la.
    """
    return DistribuirLead(RepositorioVendedoresSql(session), AtribuicoesLeadSql(session))


def montar_aviso_handoff(
    factory: async_sessionmaker[AsyncSession],
    *,
    gateway: WhatsAppGateway,
    registro: RegistroEnviadas,
    publicador: PublicadorPainel,
    settings: Settings | None = None,
) -> NotificarVendedorNoHandoff:
    """Gancho do handoff: distribui o lead, atribui o dono e avisa o vendedor no WhatsApp.

    A distribuicao roda numa sessao PROPRIA (commit ao fim; a trava da loja nao dura durante o
    envio HTTP), por isso recebe a `factory` e nao a sessao do atendimento.
    """
    settings = settings or get_settings()

    @asynccontextmanager
    async def abrir() -> AsyncIterator[ServicosDaDistribuicao]:
        async with factory() as session:
            try:
                yield ServicosDaDistribuicao(
                    distribuir=montar_distribuir_lead(session),
                    repo=RepositorioPainelSql(session),
                    vendedores=RepositorioVendedoresSql(session),
                )
                await session.commit()  # solta a trava da loja (tambem sem mudancas)
            except BaseException:
                await session.rollback()
                raise

    return NotificarVendedorNoHandoff(
        abrir=abrir,
        gateway=gateway,
        registro=registro,
        publicador=publicador,
        url_painel=settings.painel_url,
    )


def criar_aviso_handoff(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: Redis,
    barramento: BarramentoMensagens | None = None,
    settings: Settings | None = None,
) -> NotificarVendedorNoHandoff:
    """`montar_aviso_handoff` com Evolution, registro de enviadas e painel em tempo real reais."""
    settings = settings or get_settings()
    return montar_aviso_handoff(
        factory,
        gateway=criar_gateway_whatsapp(settings),
        registro=RegistroEnviadasRedis(redis),
        publicador=PublicadorPainelBarramento(barramento or BarramentoRedis(redis)),
        settings=settings,
    )


def criar_provedor_cliente_erp(
    factory: async_sessionmaker[AsyncSession], settings: Settings | None = None
) -> ProvedorCliente:
    """Cliente do Mercado Phone DA LOJA (chave dela, lida do banco a cada uso); None sem chave.

    O cache de clientes e um so por fabrica de sessoes: conferencia, pedido e sincronizacao do
    mesmo processo o dividem.
    """
    return clientes_por_loja(factory, settings).para_loja


async def _sem_cliente(loja_id: UUID) -> None:
    return None


def criar_pedido_erp(
    factory: async_sessionmaker[AsyncSession], *, provedor: ProvedorCliente | None = None
) -> PedidoPort:
    """Pedido no Mercado Phone com a chave da loja; loja sem chave falha com erro tipado."""
    return PedidoMercadoPhone(provedor or criar_provedor_cliente_erp(factory))


def montar_exportar_handoff_erp(
    factory: async_sessionmaker[AsyncSession], *, pedido: PedidoPort | None = None
) -> ExportarHandoffParaErp:
    """Gancho que exporta o lead ao ERP (cliente + orcamento); so age com `exportar_handoff` ligado.

    Sessoes proprias e curtas (ler; depois gravar ids e evento): a chamada ao ERP nao segura
    transacao.
    """

    @asynccontextmanager
    async def abrir() -> AsyncIterator[ServicosDaExportacao]:
        async with factory() as session:
            try:
                yield ServicosDaExportacao(
                    conexoes=RepositorioConexaoErpSql(session),
                    repo=RepositorioPainelSql(session),
                    vendedores=RepositorioVendedoresSql(session),
                    estoque=RepositorioEstoqueLocalSql(session),
                    vinculos=VinculosErpLeadSql(session),
                )
                await session.commit()
            except BaseException:
                await session.rollback()
                raise

    return ExportarHandoffParaErp(abrir=abrir, pedido=pedido or criar_pedido_erp(factory))


def montar_gancho_handoff(
    factory: async_sessionmaker[AsyncSession],
    *,
    gateway: WhatsAppGateway,
    registro: RegistroEnviadas,
    publicador: PublicadorPainel,
    pedido: PedidoPort | None = None,
    settings: Settings | None = None,
) -> GanchosHandoff:
    """Gancho completo do handoff: avisa o vendedor e, DEPOIS da atribuicao, exporta ao ERP."""
    return GanchosHandoff(
        [
            montar_aviso_handoff(
                factory,
                gateway=gateway,
                registro=registro,
                publicador=publicador,
                settings=settings,
            ),
            montar_exportar_handoff_erp(factory, pedido=pedido),
        ]
    )


def criar_gancho_handoff(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: Redis,
    barramento: BarramentoMensagens | None = None,
    settings: Settings | None = None,
) -> GanchosHandoff:
    """`montar_gancho_handoff` com Evolution, painel em tempo real e Mercado Phone reais."""
    settings = settings or get_settings()
    return GanchosHandoff(
        [
            criar_aviso_handoff(factory, redis=redis, barramento=barramento, settings=settings),
            montar_exportar_handoff_erp(factory),
        ]
    )


def montar_casos_handoff(
    session: AsyncSession,
    *,
    publicador: PublicadorPainel,
    llm: LLMPort | None = None,
    aviso: AoSolicitarHandoff | None = None,
) -> CasosHandoff:
    """Handoff em SQL. `aviso` e o gancho `AoSolicitarHandoff` (nulo por padrao)."""
    return CasosHandoff(
        repo=RepositorioPainelSql(session),
        publicador=publicador,
        transcricao=RepositorioTranscricaoSql(session),
        atendimento=RepositorioAtendimentoSql(session),
        llm=llm,
        aviso=aviso,
    )


def criar_gateway_whatsapp(settings: Settings | None = None) -> EvolutionGateway:
    """Cliente da Evolution (um `httpx.AsyncClient` por chamada: o dono decide o ciclo de vida)."""
    settings = settings or get_settings()
    return EvolutionGateway(
        criar_cliente_http(settings.evolution_api_url, settings.evolution_api_key),
        webhook_url=settings.evolution_webhook_url,
        webhook_token=settings.evolution_webhook_token,
    )


def criar_canal_whatsapp(
    gateway: WhatsAppGateway, registro: RegistroEnviadas, settings: Settings | None = None
) -> EvolutionAdapter:
    settings = settings or get_settings()
    return EvolutionAdapter(
        gateway,
        registro,
        armazenamento=ArmazenamentoMidiaDisco(settings.midia_dir),
        base_midia=settings.api_publica_url,
    )


def criar_transcritor(
    settings: Settings | None = None, stt: STTPort | None = None
) -> TranscreverAudio:
    """Transcricao do audio de entrada: STT da OpenAI (sem chave, toda tentativa vira falha)."""
    settings = settings or get_settings()
    stt = stt or STTOpenAI(
        criar_cliente_openai(), api_key=settings.openai_api_key, modelo=settings.stt_model
    )
    return TranscreverAudio(stt, ArmazenamentoMidiaDisco(settings.midia_dir))


def criar_resposta_em_audio(settings: Settings | None = None) -> ResponderEmAudio | None:
    """TTS da OpenAI + midia em disco; `None` (so texto) quando nao ha `OPENAI_API_KEY`."""
    settings = settings or get_settings()
    if not settings.openai_api_key:
        return None
    tts = TTSOpenAI(
        criar_cliente_tts(),
        api_key=settings.openai_api_key,
        modelo=settings.tts_model,
        voz=settings.tts_voz,
    )
    return ResponderEmAudio(
        tts, ArmazenamentoMidiaDisco(settings.midia_dir), base_midia=settings.api_publica_url
    )


def montar_casos_painel(
    session: AsyncSession,
    barramento: BarramentoMensagens,
    *,
    whatsapp: CanalPort | None = None,
) -> CasosPainel:
    """Painel: leitura/gravacao em SQL, eventos pelo barramento e envio por webchat/WhatsApp."""
    canais: dict[Canal, CanalPort] = {Canal.WEBCHAT: WebChatAdapter(barramento)}
    if whatsapp is not None:
        canais[Canal.WHATSAPP] = whatsapp
    publicador = PublicadorPainelBarramento(barramento)
    return CasosPainel(
        repo=RepositorioPainelSql(session),
        publicador=publicador,
        handoff=montar_casos_handoff(session, publicador=publicador),
        canais=canais,
        config_followup=RepositorioConfigFollowupSql(session),
        vistos=VistosLeadSql(session),
    )


def montar_estoque_do_agente(
    session: AsyncSession,
    casos: CasosDeUsoConfig,
    cliente_erp: ProvedorCliente = _sem_cliente,
    regras_cadastro: RegrasDaLoja | None = None,
) -> EstoquePort:
    """Estoque do agente: conferencia ao vivo (por fora) -> resiliente (cache) -> banco.

    A conferencia fica por fora da resiliencia para o cache de 60 s nao esconde-la; so age com
    conexao do ERP ativa e chave da loja, senao o comportamento e o de sempre. As regras de
    cadastro da loja vem de `regras_cadastro` (producao: sessao curta, `RegrasCadastroPorFabrica`);
    sem ele, le pela sessao do turno.
    """
    resiliente = EstoqueResiliente(
        PlanilhaAdapter(FonteEstoqueLocalSql(casos.estoque)), RelogioParede()
    )
    return EstoqueConferidoAoVivo(
        resiliente,
        ConferenciaItemMercadoPhone(
            RepositorioConexaoErpSql(session),
            cliente_erp,
            regras_cadastro or RepositorioCadastroErpSql(session).obter_regras,
        ),
        casos.estoque,
        commit=session.commit,
    )


def montar_processar_conversa(
    session: AsyncSession,
    *,
    llm: LLMPort,
    canais: Mapping[Canal, CanalPort],
    painel: PublicadorPainel | None = None,
    aviso_handoff: AoSolicitarHandoff | None = None,
    hoje: Callable[[], date] = hoje_brasil,
    transcrever_audio: TranscreverAudio | None = None,
    max_iteracoes: int = MAX_ITERACOES_PADRAO,
    midia: ArmazenamentoMidia | None = None,
    audio_saida: ResponderEmAudio | None = None,
    cliente_erp: ProvedorCliente = _sem_cliente,
    regras_cadastro: RegrasDaLoja | None = None,
    descartes: ContadorDescartes | None = None,
    max_descartes: int = 2,
    ganchos: GanchosTurno | None = None,
    fotos: RepositorioFotos | None = None,
    guarda: GuardaLiberacao | None = None,
    perfis: LeitorPerfilAtivo | None = None,
    regras: LeitorRegrasEquipe | None = None,
    mensagem_parte_limite: int | None = None,
    mensagem_pausa_s: float = 0.0,
    janela_s: float | None = None,
) -> ProcessarConversa:
    """Caso de uso real sobre uma sessao: estoque = banco -> planilha -> resiliente -> ao vivo."""
    casos = montar_casos_config(session)
    estoque = montar_estoque_do_agente(session, casos, cliente_erp, regras_cadastro)
    return ProcessarConversa(
        conversas=RepositorioProcessamentoSql(session),
        transcricao=RepositorioTranscricaoSql(session),
        atendimento=RepositorioAtendimentoSql(session),
        eventos=RegistroEventosSql(session),
        llm=llm,
        catalogo=CatalogoFerramentas(),
        canais=canais,
        config=casos,
        estoque=estoque,
        hoje=hoje,
        painel=painel,
        handoff=montar_casos_handoff(
            session,
            publicador=painel or PublicadorPainelNulo(),
            llm=llm,
            aviso=aviso_handoff,
        ),
        transcrever_audio=transcrever_audio,
        max_iteracoes=max_iteracoes,
        midia=midia,
        audio_saida=audio_saida,
        descartes=descartes,
        max_descartes=max_descartes,
        relogio=RelogioSistema(),
        relogio_parede=RelogioParedeSistema(),
        ganchos=ganchos,
        fotos=fotos,
        guarda=guarda,
        avisos_fora_do_horario=LeituraAvisoForaDoHorarioSql(session),
        perfis=perfis,
        regras=regras,
        mensagem_parte_limite=mensagem_parte_limite,
        mensagem_pausa_s=mensagem_pausa_s,
        janela_s=janela_s,
    )


def criar_processador(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: Redis,
    settings: Settings | None = None,
    llm: LLMPort | None = None,
    barramento: BarramentoMensagens | None = None,
    aviso_handoff: AoSolicitarHandoff | None = None,
    stt: STTPort | None = None,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[UUID], Awaitable[None]]:
    """`processar(conversa_id)` do worker: uma sessao nova por job, LLM/canal compartilhados."""
    settings = settings or get_settings()
    llm = llm or criar_llm(settings)
    barramento = barramento or BarramentoRedis(redis)
    canais = _criar_canais(redis, barramento, settings)
    painel = PublicadorPainelBarramento(barramento)
    midia = ArmazenamentoMidiaDisco(settings.midia_dir)
    transcrever = criar_transcritor(settings, stt)
    audio_saida = criar_resposta_em_audio(settings)
    descartes = DescartesRedis(redis, prefixo=PREFIXO_FILA)
    ganchos = ganchos_padrao(observador=ganchos_rastro.criar(factory, settings))
    fotos = ganchos_fotos.criar(factory, settings)
    perfis = LeitorPerfilAtivoPorFabrica(factory)  # sessao curta: falha aqui nao suja o turno
    regras = LeitorRegrasEquipePorFabrica(factory)  # idem; lida a cada turno
    cliente_erp = criar_provedor_cliente_erp(factory, settings)
    regras_cadastro = RegrasCadastroPorFabrica(factory)  # sessao curta, como a credencial

    async def processar(conversa_id: UUID) -> None:
        async with factory() as session:
            try:
                await montar_processar_conversa(
                    session,
                    llm=llm,
                    canais=canais,
                    painel=painel,
                    aviso_handoff=aviso_handoff,
                    midia=midia,
                    transcrever_audio=transcrever,
                    audio_saida=audio_saida,
                    descartes=descartes,
                    max_descartes=settings.fila_max_descartes,
                    ganchos=ganchos,
                    fotos=fotos,
                    guarda=montar_guarda(session, redis, prefixo_simulador),
                    perfis=perfis,
                    regras=regras,
                    mensagem_parte_limite=settings.mensagem_parte_limite,
                    mensagem_pausa_s=settings.mensagem_pausa_s,
                    janela_s=settings.fila_janela_s,
                    cliente_erp=cliente_erp,
                    regras_cadastro=regras_cadastro,
                )(conversa_id)
            except BaseException:
                await session.rollback()
                raise

    return processar


def criar_recuperacao_turno(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: Redis,
    settings: Settings | None = None,
    llm: LLMPort | None = None,
    barramento: BarramentoMensagens | None = None,
    aviso_handoff: AoSolicitarHandoff | None = None,
) -> RecuperarTurno:
    """Recuperacao do turno que falhou (spec 031): dados no Postgres e, na 2a falha da mesma
    mensagem, a transferencia ao vendedor com a frase fixa ao cliente."""
    settings = settings or get_settings()
    llm = llm or criar_llm(settings)
    barramento = barramento or BarramentoRedis(redis)
    canais = _criar_canais(redis, barramento, settings)
    painel = PublicadorPainelBarramento(barramento)

    async def passar_ao_vendedor(conversa_id: UUID) -> None:
        async with factory() as session:
            try:
                await montar_processar_conversa(
                    session, llm=llm, canais=canais, painel=painel, aviso_handoff=aviso_handoff
                ).transferir_por_falha(conversa_id)
            except BaseException:
                await session.rollback()
                raise

    return RecuperarTurno(dados=RecuperacaoTurnoSql(factory), passar_ao_vendedor=passar_ao_vendedor)


def criar_varredura_sem_resposta(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: ArqRedis,
    settings: Settings | None = None,
    recuperacao: RecuperarTurno | None = None,
    aviso_handoff: AoSolicitarHandoff | None = None,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[], Awaitable[int]]:
    """`executar()` do `varredura_sem_resposta_cron` (spec 031, SCRUM-173): a rede de seguranca
    da fila. Usa a mesma regra de recuperacao do job (`recuperacao`; sem ela, monta a real), a
    guarda de liberacao do turno, a fila e a trava da conversa. Cada leitura abre sessao curta."""
    settings = settings or get_settings()
    if recuperacao is None:
        barramento = BarramentoRedis(redis)
        if aviso_handoff is None:
            aviso_handoff = criar_gancho_handoff(
                factory, redis=redis, barramento=barramento, settings=settings
            )
        recuperacao = criar_recuperacao_turno(
            factory,
            redis=redis,
            settings=settings,
            barramento=barramento,
            aviso_handoff=aviso_handoff,
        )

    class _Leitura:
        async def candidatas(
            self, *, antes_de: datetime, depois_de: datetime, limite: int
        ) -> list[CandidataSemResposta]:
            async with factory() as session:
                return await LeituraSemRespostaSql(session).candidatas(
                    antes_de=antes_de, depois_de=depois_de, limite=limite
                )

    class _Guarda:
        async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
            async with factory() as session:
                guarda = montar_guarda(session, redis, prefixo_simulador)
                return await guarda.ia_atende(loja_id, canal, contato)

    return VarrerSemResposta(
        leitura=_Leitura(),
        guarda=_Guarda(),
        recuperacao=recuperacao,
        agendador=criar_agendador(redis, settings),
        trava=TravaRedis(redis, prefixo=PREFIXO_FILA),
    )


def criar_retomada_horario(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: ArqRedis,
    settings: Settings | None = None,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[], Awaitable[int]]:
    """`executar()` do `retomada_horario_cron` (spec 034, SCRUM-205): na abertura do horario da IA,
    responde as conversas que calaram fora dele. Usa a guarda do turno, o rebobinar do cursor da
    recuperacao (sem contar falha), a fila e a trava da conversa. Cada acesso abre sessao curta."""
    settings = settings or get_settings()

    class _Leitura:
        async def candidatas(
            self,
            *,
            agora: datetime,
            limite: int,
            excluir_lojas: frozenset[UUID] = frozenset(),
            excluir_conversas: frozenset[UUID] = frozenset(),
        ) -> list[CandidataRetomada]:
            async with factory() as session:
                return await LeituraRetomadaSql(session).candidatas(
                    agora=agora,
                    limite=limite,
                    excluir_lojas=excluir_lojas,
                    excluir_conversas=excluir_conversas,
                )

    class _Guarda:
        async def situacao_ia(self, loja_id: UUID, canal: Canal, contato: str) -> SituacaoIa:
            async with factory() as session:
                guarda = montar_guarda(session, redis, prefixo_simulador)
                return await guarda.situacao_ia(loja_id, canal, contato)

    class _Conversas:
        async def obter_conversa(self, conversa_id: UUID) -> ConversaLead | None:
            async with factory() as session:
                return await RepositorioProcessamentoSql(session).obter_conversa(conversa_id)

    class _Transcricao:
        async def acrescentar(self, conversa_id: UUID, mensagens: list[MensagemLLM]) -> None:
            async with factory() as session:
                await RepositorioTranscricaoSql(session).acrescentar(conversa_id, mensagens)

    class _Eventos:
        async def registrar(
            self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
        ) -> None:
            async with factory() as session:
                await RegistroEventosSql(session).registrar(loja_id, lead_id, tipo, payload)

    caso = RetomarAposHorario(
        leitura=_Leitura(),
        guarda=_Guarda(),
        dados=RecuperacaoTurnoSql(factory),
        conversas=_Conversas(),
        transcricao=_Transcricao(),
        eventos=_Eventos(),
        agendador=criar_agendador(redis, settings),
        trava=TravaRedis(redis, prefixo=PREFIXO_FILA),
    )
    return caso.executar


def agora_utc() -> datetime:
    return datetime.now(UTC)


def limites_de_qualidade(settings: Settings) -> Limites:
    """Limites das checagens da qualidade da IA (vem do `.env`: mudar nao exige codigo)."""
    return Limites(
        respostas_ate_o_preco=settings.qualidade_respostas_ate_o_preco,
        ferramentas_por_turno=settings.qualidade_ferramentas_por_turno,
        repeticoes_loop=settings.qualidade_repeticoes_loop,
        fator_custo=settings.qualidade_fator_custo,
        amostra_minima_custo=settings.qualidade_amostra_minima_custo,
    )


def criar_analise_de_qualidade(
    factory: async_sessionmaker[AsyncSession], settings: Settings
) -> AnalisarDia:
    """`AnalisarDia` real: fonte e gravacao no Postgres, checagens por codigo (sem LLM)."""
    return AnalisarDia(
        fonte=FonteConversasSql(factory),
        gravacao=GravacaoQualidadeSql(factory),
        limites=limites_de_qualidade(settings),
    )


def montar_redator_followup(
    session: AsyncSession,
    *,
    llm: LLMPort,
    agora: Callable[[], datetime] = agora_utc,
    perfis: LeitorPerfilAtivo | None = None,
    regras: LeitorRegrasEquipe | None = None,
) -> RedatorFollowupLLM:
    """O redator de mensagens ao cliente parado (follow-up, recontato e retomada do retorno da IA):
    LLM sem ferramentas, ficha e ultimas mensagens da conversa, voz da loja."""
    return RedatorFollowupLLM(
        llm=llm,
        config=montar_casos_config(session),
        atendimento=RepositorioAtendimentoSql(session),
        transcricao=RepositorioTranscricaoSql(session),
        agora=agora,
        perfis=perfis,
        regras=regras,
    )


def montar_enviar_followups(
    session: AsyncSession,
    *,
    llm: LLMPort,
    canais: Mapping[Canal, CanalPort],
    painel: PublicadorPainel | None = None,
    trava: TravaConversa | None = None,
    agora: Callable[[], datetime] = agora_utc,
    guarda: GuardaLiberacao | None = None,
    perfis: LeitorPerfilAtivo | None = None,
    regras: LeitorRegrasEquipe | None = None,
) -> EnviarFollowups:
    """Rodada de follow-up automatico sobre uma sessao (SQL + LLM so para redigir o texto)."""
    followups = RepositorioFollowupSql(session)
    return EnviarFollowups(
        configs=RepositorioConfigFollowupSql(session),
        leads=followups,
        redator=montar_redator_followup(
            session, llm=llm, agora=agora, perfis=perfis, regras=regras
        ),
        tentativas=RegistroTentativasSql(session),
        saidas=RepositorioProcessamentoSql(session),
        transcricao=RepositorioTranscricaoSql(session),
        canais=canais,
        agora=agora,
        painel=painel,
        trava=trava,
        guarda=guarda,
        perfis=perfis,
    )


class RepositorioEvalPorSessao:
    """`RepositorioEval` do job do worker: cada chamada abre uma sessao curta, grava e comita.

    O `RepositorioEvalSql` so faz flush; o job precisa que a tela veja o andamento (a rodada leva
    ~20 min) e nao pode segurar transacao aberta durante a chamada a LLM. Por isso nenhuma sessao
    sobrevive a uma chamada (mesma ideia do `LeitorPerfilAtivoPorFabrica`).
    """

    def __init__(self, factory: async_sessionmaker[AsyncSession]) -> None:
        self._factory = factory

    async def criar_rodada(self, disparada_por: UUID, total_itens: int | None) -> RodadaEval:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).criar_rodada(disparada_por, total_itens)

    async def rodadas(self, limite: int = 30) -> list[RodadaEval]:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).rodadas(limite)

    async def rodadas_desde(self, inicio: datetime) -> list[RodadaEval]:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).rodadas_desde(inicio)

    async def em_andamento(self) -> bool:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).em_andamento()

    async def atualizar_rodada(self, rodada_id: UUID, **campos: Any) -> None:
        async with unidade_de_trabalho(self._factory) as s:
            await RepositorioEvalSql(s).atualizar_rodada(rodada_id, **campos)

    async def gravar_item(self, rodada_id: UUID, item: ItemEval) -> None:
        async with unidade_de_trabalho(self._factory) as s:
            await RepositorioEvalSql(s).gravar_item(rodada_id, item)

    async def rodada(self, rodada_id: UUID) -> RodadaEval | None:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).rodada(rodada_id)

    async def itens(self, rodada_id: UUID) -> list[ItemEval]:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).itens(rodada_id)

    async def item(self, rodada_id: UUID, item_id: str) -> ItemEval | None:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).item(rodada_id, item_id)

    async def marcacoes(self, rodada_id: UUID) -> list[MarcacaoGravada]:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).marcacoes(rodada_id)

    async def gravar_marcacoes(
        self, rodada_id: UUID, marcacoes: Sequence[Marcacao], admin_id: UUID
    ) -> None:
        async with unidade_de_trabalho(self._factory) as s:
            await RepositorioEvalSql(s).gravar_marcacoes(rodada_id, marcacoes, admin_id)

    async def decisoes(self) -> dict[str, DecisaoCaso]:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).decisoes()

    async def gravar_decisao(self, decisao: DecisaoCaso, admin_id: UUID) -> None:
        async with unidade_de_trabalho(self._factory) as s:
            await RepositorioEvalSql(s).gravar_decisao(decisao, admin_id)

    async def ultima_rodada_concluida(self) -> RodadaEval | None:
        async with unidade_de_trabalho(self._factory) as s:
            return await RepositorioEvalSql(s).ultima_rodada_concluida()


def criar_executar_rodada_eval(
    factory: async_sessionmaker[AsyncSession],
    *,
    executor: ExecutorEval | None = None,
) -> Callable[[UUID], Awaitable[None]]:
    """`executar(rodada_id)` do job `executar_rodada_eval` (spec 036): o `ExecutarRodada` com o
    repositorio de sessao curta, o executor real (LLM de producao, teto `TETO_RODADA_US`) e o
    relogio. `executor` existe para os testes."""
    caso = ExecutarRodada(
        RepositorioEvalPorSessao(factory), executor or ExecutorEvalPasso(), RelogioParedeSistema()
    )
    return caso.executar


def criar_marcador_de_interrompidas(
    factory: async_sessionmaker[AsyncSession],
) -> Callable[[], Awaitable[int]]:
    """`marcar()` da subida do worker: a rodada que estava `RODANDO` (o deploy a matou) vira
    `FALHOU` com o motivo "interrompida". Devolve quantas marcou."""
    return MarcarInterrompidas(RepositorioEvalPorSessao(factory), RelogioParedeSistema()).executar


def criar_followups(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: ArqRedis,
    settings: Settings | None = None,
    llm: LLMPort | None = None,
    barramento: BarramentoMensagens | None = None,
    agora: Callable[[], datetime] = agora_utc,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[], Awaitable[int]]:
    """`followups()` do cron do worker: uma sessao nova por rodada; devolve quantos enviou."""
    settings = settings or get_settings()
    llm = llm or criar_llm(settings)
    barramento = barramento or BarramentoRedis(redis)
    canais = _criar_canais(redis, barramento, settings)
    painel = PublicadorPainelBarramento(barramento)
    perfis = LeitorPerfilAtivoPorFabrica(factory)  # sessao curta, como a do turno
    regras = LeitorRegrasEquipePorFabrica(factory)

    async def followups() -> int:
        async with factory() as session:
            try:
                return await montar_enviar_followups(
                    session,
                    llm=llm,
                    canais=canais,
                    painel=painel,
                    trava=TravaRedis(redis),
                    agora=agora,
                    guarda=montar_guarda(session, redis, prefixo_simulador),
                    perfis=perfis,
                    regras=regras,
                )()
            except BaseException:
                await session.rollback()
                raise

    return followups


def criar_lembretes_visita(
    factory: async_sessionmaker[AsyncSession],
    *,
    redis: ArqRedis,
    settings: Settings | None = None,
    barramento: BarramentoMensagens | None = None,
    canais: Mapping[Canal, CanalPort] | None = None,
    agora: Callable[[], datetime] = agora_utc,
    prefixo_simulador: str = PREFIXO_SIMULADOR,
) -> Callable[[], Awaitable[int]]:
    """`lembretes()` do `lembrete_visita_cron` (spec 073): uma sessao nova por rodada; devolve
    quantos lembretes enviou. Texto fixo, sem LLM. `canais` existe para os testes."""
    settings = settings or get_settings()
    barramento = barramento or BarramentoRedis(redis)
    canais = canais or _criar_canais(redis, barramento, settings)
    painel = PublicadorPainelBarramento(barramento)

    async def lembretes() -> int:
        async with factory() as session:
            try:
                return await EnviarLembretesVisita(
                    visitas=RepositorioLembretesVisitaSql(session),
                    guarda=montar_guarda(session, redis, prefixo_simulador),
                    saidas=RepositorioProcessamentoSql(session),
                    transcricao=RepositorioTranscricaoSql(session),
                    eventos=RegistroEventosSql(session),
                    canais=canais,
                    agora=agora,
                    painel=painel,
                    trava=TravaRedis(redis, prefixo=PREFIXO_FILA),
                )()
            except BaseException:
                await session.rollback()
                raise

    return lembretes


def _criar_canais(
    redis: Redis, barramento: BarramentoMensagens, settings: Settings
) -> dict[Canal, CanalPort]:
    return {
        Canal.WEBCHAT: WebChatAdapter(barramento),
        Canal.WHATSAPP: criar_canal_whatsapp(
            criar_gateway_whatsapp(settings), RegistroEnviadasRedis(redis), settings
        ),
    }


def montar_sincronizar_estoque_erp(
    session: AsyncSession,
    fontes: FontesErpPorLoja,
    *,
    agora: Callable[[], datetime] = agora_utc,
    fontes_taxas: FontesTaxasPorLoja | None = None,
) -> SincronizarEstoqueErp:
    """Sincronizacao do estoque do ERP sobre uma sessao; o caso de uso commita por loja.

    Com `fontes_taxas` (spec 038), cada sincronizacao le tambem as taxas da maquininha do ERP,
    depois do estoque. Sem elas (`None`), as taxas nao sao sincronizadas.
    """
    conexoes = RepositorioConexaoErpSql(session)
    taxas = (
        None
        if fontes_taxas is None
        else SincronizarTaxasErp(
            conexoes,
            RepositorioConfigLojaSql(session),
            fontes_taxas,
            agora=agora,
            commit=session.commit,
            rollback=session.rollback,
        )
    )
    return SincronizarEstoqueErp(
        conexoes,
        RepositorioEstoqueLocalSql(session),
        fontes,
        RepositorioCadastroErpSql(session),
        relogio=RelogioSistema(),
        agora=agora,
        commit=session.commit,
        rollback=session.rollback,
        taxas=taxas,
    )


def criar_sincronizador_erp(
    factory: async_sessionmaker[AsyncSession],
    *,
    fontes: FontesErpPorLoja | None = None,
    fontes_taxas: FontesTaxasPorLoja | None = None,
    agora: Callable[[], datetime] = agora_utc,
) -> Callable[[], Awaitable[int]]:
    """`sincronizar()` do cron do worker: uma sessao nova por rodada; devolve quantas lojas rodou.

    Cada loja le o ERP com a chave dela; loja sem chave fica de fora da rodada (sem erro).
    """
    if fontes is None:
        mercadophone = FontesErpMercadoPhone(criar_provedor_cliente_erp(factory))
        origem: FontesErpPorLoja = mercadophone
        fontes_taxas = fontes_taxas or mercadophone
    else:
        origem = fontes

    async def sincronizar() -> int:
        async with factory() as session:
            try:
                resultados = await montar_sincronizar_estoque_erp(
                    session, origem, agora=agora, fontes_taxas=fontes_taxas
                ).sincronizar_vencidas()
            except BaseException:
                await session.rollback()
                raise
        for r in resultados:
            log.info(
                "estoque do ERP: loja %s %s (%s)", r.loja_id, r.status, r.relatorio.get("erro", "")
            )
        return len(resultados)

    return sincronizar
