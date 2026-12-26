"""Varredura de mensagens sem resposta com Postgres real (spec 031, SCRUM-173)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.adapters.outbound.db.models import Conversa, Evento, Lead, Loja, Mensagem
from app.adapters.outbound.db.recuperacao_turno import RecuperacaoTurnoSql
from app.adapters.outbound.db.varredura import LeituraSemRespostaSql
from app.application.agendamento import AgendadorEmMemoria, RecuperarTurno, TravaEmMemoria
from app.application.canal import Canal
from app.application.relogio import RelogioFalso
from app.application.varredura_sem_resposta import VarrerSemResposta
from app.application.vigia import MENSAGEM_VIGIA
from app.domain.resiliencia import SEM_RESPOSTA_APOS

pytestmark = pytest.mark.integration

AGORA = datetime.now(UTC)
ANTES_DE = AGORA - SEM_RESPOSTA_APOS
DEPOIS_DE = AGORA - timedelta(hours=2)


@pytest.fixture
async def factory(
    db_url: str, session: AsyncSession
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    # `session` garante o banco migrado
    engine = create_async_engine(db_url)
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


async def _conversa(
    factory: async_sessionmaker[AsyncSession],
    *,
    dono: str = "ia",
    entrada_ha_min: float | None = 6,
    saida_ha_min: float | None = None,
    saida_texto: str | None = "ola",
    canal: str = "whatsapp",
) -> tuple[UUID, UUID, UUID]:
    """Devolve (loja_id, conversa_id, id da ultima entrada)."""
    async with factory() as s:
        loja = Loja(nome="L", situacao_agente="liberado")
        s.add(loja)
        await s.flush()
        lead = Lead(loja_id=loja.id, telefone="5511", canal=canal, dono=dono)
        s.add(lead)
        await s.flush()
        conversa = Conversa(loja_id=loja.id, lead_id=lead.id, canal=canal)
        s.add(conversa)
        await s.flush()
        entrada_id = UUID(int=0)
        if entrada_ha_min is not None:
            entrada = Mensagem(
                loja_id=loja.id, conversa_id=conversa.id, canal=canal, direcao="entrada",
                autor="cliente", conteudo="oi", criado_em=AGORA - timedelta(minutes=entrada_ha_min),
            )  # fmt: skip
            s.add(entrada)
            await s.flush()
            entrada_id = entrada.id
        if saida_ha_min is not None:
            s.add(
                Mensagem(
                    loja_id=loja.id,
                    conversa_id=conversa.id,
                    canal=canal,
                    direcao="saida",
                    autor="ia",
                    conteudo=saida_texto,
                    criado_em=AGORA - timedelta(minutes=saida_ha_min),
                )  # fmt: skip
            )
        await s.commit()
        return loja.id, conversa.id, entrada_id


async def _candidatas(factory: async_sessionmaker[AsyncSession], limite: int = 50) -> list[UUID]:
    async with factory() as s:
        lidas = await LeituraSemRespostaSql(s).candidatas(
            antes_de=ANTES_DE, depois_de=DEPOIS_DE, limite=limite
        )
    return [c.conversa_id for c in lidas]


async def test_acha_a_conversa_da_ia_sem_resposta_ha_mais_de_5_minutos(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    loja_id, conversa_id, _ = await _conversa(factory)
    async with factory() as s:
        (c,) = await LeituraSemRespostaSql(s).candidatas(
            antes_de=ANTES_DE, depois_de=DEPOIS_DE, limite=50
        )
    assert (c.loja_id, c.conversa_id, c.canal, c.contato) == (
        loja_id, conversa_id, Canal.WHATSAPP, "5511",
    )  # fmt: skip


async def test_conversa_com_o_vendedor_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, conversa_id, _ = await _conversa(factory, dono="vendedor")
    assert conversa_id not in await _candidatas(factory)


async def test_mensagem_recente_fica_de_fora(factory: async_sessionmaker[AsyncSession]) -> None:
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=4)
    assert conversa_id not in await _candidatas(factory)


async def test_mensagem_respondida_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=10, saida_ha_min=8)
    assert conversa_id not in await _candidatas(factory)


@pytest.mark.parametrize("aviso", [MENSAGEM_VIGIA, "Recebi sua mensagem, já te respondo"])
async def test_so_o_aviso_do_vigia_nao_conta_como_resposta(
    factory: async_sessionmaker[AsyncSession], aviso: str
) -> None:
    """Regressao (2026-12-25): o "ja te respondo" (com ou sem emoji) tirava a conversa da
    varredura, e o cliente ficava so com o aviso, sem resposta de verdade."""
    _, conversa_id, entrada_id = await _conversa(
        factory, entrada_ha_min=6, saida_ha_min=1, saida_texto=aviso
    )

    assert conversa_id in await _candidatas(factory)
    pendente = await RecuperacaoTurnoSql(factory).sem_resposta(conversa_id)
    assert pendente is not None
    assert pendente.mensagem_id == pendente.primeira.id == entrada_id


async def test_resposta_sem_texto_conta_como_resposta(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Audio ou foto do vendedor fica com `conteudo` nulo."""
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=6, saida_ha_min=1, saida_texto=None)
    assert conversa_id not in await _candidatas(factory)
    assert await RecuperacaoTurnoSql(factory).sem_resposta(conversa_id) is None


async def test_nova_mensagem_depois_da_resposta_conta(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=6, saida_ha_min=20)
    assert conversa_id in await _candidatas(factory)


async def test_conversa_sem_mensagem_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=None)
    assert conversa_id not in await _candidatas(factory)


async def test_mensagem_antiga_demais_fica_de_fora(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Historico de quando a IA estava desligada nao e respondido horas depois."""
    _, conversa_id, _ = await _conversa(factory, entrada_ha_min=60 * 3)
    assert conversa_id not in await _candidatas(factory)


async def _falha(
    factory: async_sessionmaker[AsyncSession],
    loja_id: UUID,
    conversa_id: UUID,
    mensagem_id: UUID,
    *,
    ha_min: float,
) -> None:
    async with factory() as s:
        lead_id = (await s.get(Conversa, conversa_id)).lead_id  # type: ignore[union-attr]
        s.add(
            Evento(loja_id=loja_id, lead_id=lead_id, tipo="turno_falhou",
                   payload={"mensagem_id": str(mensagem_id), "causa": "sem_resposta"},
                   criado_em=AGORA - timedelta(minutes=ha_min))
        )  # fmt: skip
        await s.commit()


async def test_depois_de_agendar_espera_nova_janela_de_5_minutos(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """O ultimo `turno_falhou` da mesma mensagem segura a conversa por mais 5 minutos."""
    loja_id, conversa_id, entrada_id = await _conversa(factory, entrada_ha_min=20)
    await _falha(factory, loja_id, conversa_id, entrada_id, ha_min=1)
    assert conversa_id not in await _candidatas(factory)


async def test_passada_a_nova_janela_volta_a_ser_candidata(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    loja_id, conversa_id, entrada_id = await _conversa(factory, entrada_ha_min=20)
    await _falha(factory, loja_id, conversa_id, entrada_id, ha_min=6)
    assert conversa_id in await _candidatas(factory)


async def test_falha_de_outra_mensagem_nao_segura_a_conversa(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    loja_id, conversa_id, _ = await _conversa(factory)
    await _falha(factory, loja_id, conversa_id, UUID(int=1), ha_min=1)
    assert conversa_id in await _candidatas(factory)


async def test_limita_o_lote_e_comeca_pela_mais_antiga(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    _, nova, _ = await _conversa(factory, entrada_ha_min=6)
    _, velha, _ = await _conversa(factory, entrada_ha_min=30)
    _, media, _ = await _conversa(factory, entrada_ha_min=15)
    assert await _candidatas(factory, limite=2) == [velha, media]
    assert nova not in await _candidatas(factory, limite=2)


async def test_varredura_ponta_a_ponta_nova_tentativa_depois_vendedor(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """1a varredura: agenda a IA; dentro da nova janela nao age; depois dela, vai ao vendedor."""

    class Guarda:
        async def ia_atende(self, loja_id: UUID, canal: Canal, contato: str) -> bool:
            return True

    class Leitura:
        async def candidatas(self, **kw: datetime | int) -> list:  # type: ignore[type-arg]
            async with factory() as s:
                return await LeituraSemRespostaSql(s).candidatas(**kw)  # type: ignore[arg-type]

    _, conversa_id, entrada_id = await _conversa(factory, entrada_ha_min=30)
    transferidas: list[UUID] = []

    async def vendedor(conversa: UUID) -> None:
        transferidas.append(conversa)

    relogio = RelogioFalso()
    agendador = AgendadorEmMemoria(relogio)
    agora = [datetime.now(UTC)]
    varredura = VarrerSemResposta(
        leitura=Leitura(),
        guarda=Guarda(),
        recuperacao=RecuperarTurno(dados=RecuperacaoTurnoSql(factory), passar_ao_vendedor=vendedor),
        agendador=agendador,
        trava=TravaEmMemoria(relogio),
        agora=lambda: agora[0],
    )

    assert await varredura() == 1  # 1a falha: a IA e chamada de novo
    assert await agendador.pendente(conversa_id) is not None
    assert transferidas == []

    assert await varredura() == 0  # o turno agendado ainda pode rodar: espera a nova janela
    assert transferidas == []

    agora[0] += SEM_RESPOSTA_APOS + timedelta(seconds=30)  # nada respondeu
    assert await varredura() == 1  # 2a falha da mesma mensagem: vendedor
    assert transferidas == [conversa_id]

    async with factory() as s:
        eventos = (
            await s.execute(select(Evento.payload).where(Evento.tipo == "turno_falhou"))
        ).scalars().all()  # fmt: skip
    assert [e["mensagem_id"] for e in eventos] == [str(entrada_id)] * 2
    assert {e["causa"] for e in eventos} == {"sem_resposta"}


async def test_mensagem_que_chegou_com_a_ia_calada_nao_e_candidata_depois_de_religar(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    """Revisao do PR #482, 2026-12-15: ao religar, a varredura respondia a mensagem das 14h50.

    O turno calado por `NAO_LIBERADA` (pausa do dono, suspensao) grava `ia_calada` com o id da
    ultima entrada consumida; a varredura nao pega essa mensagem, mas pega a seguinte.
    """
    loja_id, conversa_id, entrada_id = await _conversa(factory, entrada_ha_min=20)
    async with factory() as s:
        lead_id = (await s.get(Conversa, conversa_id)).lead_id  # type: ignore[union-attr]
        s.add(
            Evento(loja_id=loja_id, lead_id=lead_id, tipo="ia_calada",
                   payload={"mensagem_id": str(entrada_id)},
                   criado_em=AGORA - timedelta(minutes=19))
        )  # fmt: skip
        await s.commit()
    assert conversa_id not in await _candidatas(factory)  # mesmo passada a janela de 5 min

    async with factory() as s:  # o cliente escreve de novo depois de religar
        s.add(
            Mensagem(loja_id=loja_id, conversa_id=conversa_id, canal="whatsapp", direcao="entrada",
                     autor="cliente", conteudo="e ai?", criado_em=AGORA - timedelta(minutes=6))
        )  # fmt: skip
        await s.commit()
    assert conversa_id in await _candidatas(factory)
