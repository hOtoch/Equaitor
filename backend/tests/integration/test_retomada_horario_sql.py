"""Candidatas da retomada na abertura do horario da IA, com Postgres real (spec 034, SCRUM-205)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import Conversa, Evento, Lead, Loja, Mensagem
from app.adapters.outbound.db.retomada_horario import LeituraRetomadaSql
from app.adapters.outbound.db.varredura import LeituraSemRespostaSql
from app.application.canal import Canal
from app.application.vigia import MENSAGEM_VIGIA
from app.domain.horario_ia import EVENTO_FORA_DO_HORARIO, EVENTO_RETOMOU_HORARIO, RETOMADA_MAXIMA
from app.domain.resiliencia import SEM_RESPOSTA_APOS

pytestmark = pytest.mark.integration

AGORA = datetime.now(UTC)


@pytest.fixture
async def factory(
    db_url: str, session: AsyncSession
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # `session` garante o banco migrado
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


def _h(horas: float) -> datetime:
    return AGORA - timedelta(hours=horas)


async def _conversa(
    factory: async_sessionmaker[AsyncSession],
    *,
    dono: str = "ia",
    entradas_h: tuple[float, ...] = (3,),
    saida_h: float | None = None,
    saida_texto: str = "ola",
    fora_h: tuple[float, ...] = (2.9,),
    retomou_h: tuple[float, ...] = (),
) -> tuple[UUID, UUID, UUID]:
    """Devolve (loja_id, lead_id, conversa_id). Todos os tempos sao "ha N horas"."""
    async with factory() as s:
        loja = Loja(nome="L", situacao_agente="liberado")
        s.add(loja)
        await s.flush()
        lead = Lead(loja_id=loja.id, telefone="5511", canal="whatsapp", dono=dono)
        s.add(lead)
        await s.flush()
        conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal="whatsapp")
        s.add(conversa)
        await s.flush()
        for h in entradas_h:
            s.add(
                Mensagem(loja_id=loja.id, conversa_id=conversa.id, canal="whatsapp",
                         direcao="entrada", autor="cliente", conteudo="oi", criado_em=_h(h))
            )  # fmt: skip
        if saida_h is not None:
            s.add(
                Mensagem(loja_id=loja.id, conversa_id=conversa.id, canal="whatsapp",
                         direcao="saida", autor="vendedor", conteudo=saida_texto,
                         criado_em=_h(saida_h))
            )  # fmt: skip
        for tipo, momentos in (
            (EVENTO_FORA_DO_HORARIO, fora_h),
            (EVENTO_RETOMOU_HORARIO, retomou_h),
        ):
            for h in momentos:
                s.add(
                    Evento(loja_id=loja.id, lead_id=lead.id, tipo=tipo,
                           payload={"avisou": False} if tipo == EVENTO_FORA_DO_HORARIO else {},
                           criado_em=_h(h))
                )  # fmt: skip
        await s.commit()
        return loja.id, lead.id, conversa.id


async def _candidatas(factory: async_sessionmaker[AsyncSession], limite: int = 50) -> list[UUID]:
    async with factory() as s:
        lidas = await LeituraRetomadaSql(s).candidatas(agora=AGORA, limite=limite)
    return [c.conversa_id for c in lidas]


async def test_acha_a_conversa_calada_pelo_horario(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    loja_id, lead_id, conversa_id = await _conversa(factory)
    async with factory() as s:
        (c,) = await LeituraRetomadaSql(s).candidatas(agora=AGORA, limite=50)
    assert (c.loja_id, c.lead_id, c.conversa_id, c.canal, c.contato) == (
        loja_id, lead_id, conversa_id, Canal.WHATSAPP, "5511",
    )  # fmt: skip


async def test_lojas_e_conversas_excluidas_ficam_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Revisao do PR #469: a rodada tira da leitura a loja que nao atende e a conversa ja vista."""
    loja_fora, _, conversa_fora = await _conversa(factory, entradas_h=(5,))
    _, _, vista = await _conversa(factory, entradas_h=(4,))
    _, _, livre = await _conversa(factory, entradas_h=(3,))
    async with factory() as s:
        lidas = await LeituraRetomadaSql(s).candidatas(
            agora=AGORA,
            limite=50,
            excluir_lojas=frozenset({loja_fora}),
            excluir_conversas=frozenset({vista}),
        )
    ids = [c.conversa_id for c in lidas]
    assert livre in ids
    assert conversa_fora not in ids
    assert vista not in ids


async def test_conversa_com_o_vendedor_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, dono="vendedor")
    assert conversa_id not in await _candidatas(factory)


async def test_sem_evento_de_fora_do_horario_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, fora_h=())
    assert conversa_id not in await _candidatas(factory)


async def test_respondida_pela_equipe_depois_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, saida_h=1)
    assert conversa_id not in await _candidatas(factory)


@pytest.mark.parametrize("aviso_h", [2.95, 1.0])
async def test_so_o_aviso_do_vigia_nao_tira_da_retomada(
    factory: async_sessionmaker[AsyncSession], aviso_h: float
) -> None:
    """Regressao (2026-12-25): o "ja te respondo", antes ou depois do evento de fora do horario,
    contava como resposta e o cliente ficava so com o aviso."""
    _, _, conversa_id = await _conversa(factory, saida_h=aviso_h, saida_texto=MENSAGEM_VIGIA)
    assert conversa_id in await _candidatas(factory)


async def test_evento_anterior_a_ultima_saida_nao_conta(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """A equipe respondeu depois do evento; o cliente escreveu de novo sem novo evento."""
    _, _, conversa_id = await _conversa(factory, entradas_h=(5, 1), saida_h=3, fora_h=(4.9,))
    assert conversa_id not in await _candidatas(factory)


async def test_nova_mensagem_depois_da_saida_com_novo_evento_conta(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, entradas_h=(5, 1), saida_h=3, fora_h=(4.9, 0.9))
    assert conversa_id in await _candidatas(factory)


async def test_ja_retomada_fica_de_fora_uma_vez_so(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, retomou_h=(0.5,))
    assert conversa_id not in await _candidatas(factory)


async def test_novo_evento_depois_da_retomada_volta_a_ser_candidata(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, conversa_id = await _conversa(factory, fora_h=(2.9, 0.5), retomou_h=(1,))
    assert conversa_id in await _candidatas(factory)


async def test_primeira_sem_resposta_com_mais_de_72h_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    limite_h = RETOMADA_MAXIMA.total_seconds() / 3600
    _, _, velha = await _conversa(factory, entradas_h=(limite_h + 1, 1), fora_h=(0.9,))
    _, _, dentro = await _conversa(factory, entradas_h=(limite_h - 1,), fora_h=(limite_h - 2,))
    candidatas = await _candidatas(factory)
    assert velha not in candidatas
    assert dentro in candidatas


async def test_limita_o_lote_e_comeca_pela_mais_antiga(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, _, nova = await _conversa(factory, entradas_h=(1,), fora_h=(0.9,))
    _, _, velha = await _conversa(factory, entradas_h=(30,), fora_h=(29,))
    _, _, media = await _conversa(factory, entradas_h=(10,), fora_h=(9,))
    assert await _candidatas(factory, limite=2) == [velha, media]
    assert nova not in await _candidatas(factory, limite=2)


async def test_varredura_ignora_a_mensagem_calada_pelo_horario_pendente(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Sem isso a mensagem calada viraria `turno_falhou` na abertura."""
    antes_de = AGORA - SEM_RESPOSTA_APOS
    depois_de = AGORA - timedelta(hours=2)

    async def varredura() -> list[UUID]:
        async with factory() as s:
            lidas = await LeituraSemRespostaSql(s).candidatas(
                antes_de=antes_de, depois_de=depois_de, limite=50
            )
        return [c.conversa_id for c in lidas]

    _, _, pendente = await _conversa(factory, entradas_h=(1,), fora_h=(0.9,))
    _, _, retomada = await _conversa(factory, entradas_h=(1,), fora_h=(0.9,), retomou_h=(0.5,))
    _, _, comum = await _conversa(factory, entradas_h=(1,), fora_h=())
    achadas = await varredura()
    assert pendente not in achadas
    assert retomada in achadas  # a retomada que falhou volta para a rede de seguranca
    assert comum in achadas


async def test_retomada_ponta_a_ponta_com_o_banco(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Instrucao na transcricao, cursor rebobinado, evento gravado, turno agendado, uma vez so."""
    from sqlalchemy import select

    from app.adapters.outbound.db.processamento import (
        RegistroEventosSql,
        RepositorioProcessamentoSql,
    )
    from app.adapters.outbound.db.recuperacao_turno import RecuperacaoTurnoSql
    from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
    from app.application.agendamento import AgendadorEmMemoria, TravaEmMemoria
    from app.application.agente.transcricao import CursorEntrada
    from app.application.relogio import RelogioFalso
    from app.application.retomada_horario import INSTRUCAO_RETOMADA, RetomarAposHorario
    from app.domain.horario_ia import SituacaoIa

    loja_id, lead_id, conversa_id = await _conversa(factory, entradas_h=(3, 2.95))
    async with factory() as s:
        primeira, ultima = (
            await s.execute(
                select(Mensagem.id, Mensagem.criado_em)
                .where(Mensagem.conversa_id == conversa_id)
                .order_by(Mensagem.criado_em)
            )
        ).all()
        # o turno calado consumiu as duas mensagens
        await RepositorioTranscricaoSql(s).marcar_consumidas(
            conversa_id, CursorEntrada(ultima.criado_em, ultima.id)
        )

    class Atende:
        async def situacao_ia(self, loja_id: UUID, canal: Canal, contato: str) -> SituacaoIa:
            return SituacaoIa.ATENDE

    class Leitura:
        async def candidatas(self, **kwargs):  # type: ignore[no-untyped-def]
            async with factory() as s:
                return await LeituraRetomadaSql(s).candidatas(**kwargs)

    class Conversas:
        async def obter_conversa(self, conversa_id: UUID):  # type: ignore[no-untyped-def]
            async with factory() as s:
                return await RepositorioProcessamentoSql(s).obter_conversa(conversa_id)

    class Transcricao:
        async def acrescentar(self, conversa_id: UUID, mensagens) -> None:  # type: ignore[no-untyped-def]
            async with factory() as s:
                await RepositorioTranscricaoSql(s).acrescentar(conversa_id, mensagens)

    class Eventos:
        async def registrar(self, loja_id, lead_id, tipo, payload) -> None:  # type: ignore[no-untyped-def]
            async with factory() as s:
                await RegistroEventosSql(s).registrar(loja_id, lead_id, tipo, payload)

    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    caso = RetomarAposHorario(
        leitura=Leitura(),
        guarda=Atende(),
        dados=RecuperacaoTurnoSql(factory),
        conversas=Conversas(),
        transcricao=Transcricao(),
        eventos=Eventos(),
        agendador=agendador,
        trava=TravaEmMemoria(relogio),
    )
    assert await caso.executar() == 1

    async with factory() as s:
        transcricao = RepositorioTranscricaoSql(s)
        mensagens = await transcricao.listar(conversa_id)
        cursor = await transcricao.consumido_ate(conversa_id)
    assert [m.papel for m in mensagens] == ["system"]
    assert mensagens[0].blocos[0].texto == INSTRUCAO_RETOMADA  # type: ignore[union-attr]
    assert cursor is not None
    assert (cursor.criado_em, cursor.id) < (primeira.criado_em, primeira.id)  # antes da 1a
    assert await agendador.pendente(conversa_id) is not None
    async with factory() as s:
        eventos = (
            await s.scalars(
                select(Evento.tipo).where(Evento.lead_id == lead_id, Evento.loja_id == loja_id)
            )
        ).all()
    assert EVENTO_RETOMOU_HORARIO in eventos
    assert await caso.executar() == 0  # uma vez so
