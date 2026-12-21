"""Lembrete da visita com Postgres real: consulta, marcacao e envio de ponta a ponta (073)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from arq.connections import ArqRedis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.lembretes_visita import RepositorioLembretesVisitaSql
from app.adapters.outbound.db.models import (
    Conversa,
    Evento,
    Ficha,
    Lead,
    Loja,
    Mensagem,
    PerfilLojaRow,
)
from app.application.agente.estado import EstadoAtendimento
from app.application.canal import Canal, MensagemSaida
from app.domain.kanban import Etapa
from app.infra import composicao

pytestmark = pytest.mark.integration

# 13:00 na loja (UTC-3) do dia 22/12/2026
AGORA = datetime(2026, 12, 22, 16, 0, tzinfo=UTC)
AGORA_LOCAL = datetime(2026, 12, 22, 13, 0)
ENDERECO = "Rua Voluntários da Pátria, 1450"


class CanalFalso:
    def __init__(self) -> None:
        self.enviadas: list[MensagemSaida] = []

    async def enviar(self, msg: MensagemSaida) -> None:
        self.enviadas.append(msg)


def _visita(**mudancas: Any) -> dict[str, Any]:
    visita = {
        "data": "2026-12-22",
        "hora": "15:00",
        "periodo": None,
        "aparelho": "iPhone 17 Pro 256GB",
        "sku": "IPH17PRO-256",
        "lembrete_em": "2026-12-22T13:00:00",
        "lembrete_enviado": False,
        "cancelada": False,
        "aviso_pendente": False,
    }
    return {**visita, **mudancas}


async def _loja(session: AsyncSession) -> UUID:
    loja = Loja(nome="L", situacao_agente="liberado")
    session.add(loja)
    await session.flush()
    session.add(PerfilLojaRow(loja_id=loja.id, nome_exibicao="L", endereco=ENDERECO))
    await session.commit()
    return loja.id


async def _lead(
    session: AsyncSession,
    loja_id: UUID,
    visita: dict[str, Any] | None,
    *,
    telefone: str = "5511999990000",
) -> tuple[UUID, UUID]:
    lead = Lead(
        loja_id=loja_id,
        nome="Perfil Do Canal",
        telefone=telefone,
        canal="webchat",
        etapa=Etapa.COM_O_VENDEDOR.value,
    )
    session.add(lead)
    await session.flush()
    conversa = Conversa(loja_id=loja_id, lead_id=lead.id, canal="webchat")
    session.add(conversa)
    await session.commit()
    await _salvar(session, loja_id, lead.id, visita)
    return lead.id, conversa.id


async def _salvar(
    session: AsyncSession, loja_id: UUID, lead_id: UUID, visita: dict[str, Any] | None
) -> None:
    await RepositorioAtendimentoSql(session).salvar(
        loja_id,
        lead_id,
        EstadoAtendimento(nome_cliente="Ana", mensagens_cliente=4, visita=visita),
    )


async def test_devidos_traz_a_visita_com_o_contato_o_nome_e_o_endereco(
    session: AsyncSession,
) -> None:
    loja = await _loja(session)
    lead_id, conversa_id = await _lead(session, loja, _visita())

    (devido,) = await RepositorioLembretesVisitaSql(session).devidos(AGORA_LOCAL)

    assert (devido.loja_id, devido.lead_id, devido.conversa_id) == (loja, lead_id, conversa_id)
    assert (devido.canal, devido.contato) == (Canal.WEBCHAT, "5511999990000")
    assert (devido.dono, devido.etapa) == ("ia", Etapa.COM_O_VENDEDOR)
    assert (devido.nome_cliente, devido.nome_perfil) == ("Ana", "Perfil Do Canal")
    assert devido.visita == _visita()
    assert devido.endereco == ENDERECO


async def test_devidos_ignora_o_que_nao_esta_no_ponto(session: AsyncSession) -> None:
    loja = await _loja(session)
    ignoradas = [
        None,
        _visita(lembrete_em="2026-12-22T13:01:00"),
        _visita(cancelada=True),
        _visita(lembrete_enviado=True),
        _visita(lembrete_em=None),
        _visita(data="2026-12-21", lembrete_em="2026-12-21T13:00:00"),
    ]
    for n, visita in enumerate(ignoradas):
        await _lead(session, loja, visita, telefone=f"55119000000{n}")
    # so a versao atual vale: o cliente desmarcou depois
    lead_id, _ = await _lead(session, loja, _visita(), telefone="5511911111111")
    await _salvar(session, loja, lead_id, _visita(cancelada=True, lembrete_em=None))

    assert await RepositorioLembretesVisitaSql(session).devidos(AGORA_LOCAL) == []


async def test_marcar_enviado_grava_nova_versao_sem_perder_o_resto_e_so_uma_vez(
    session: AsyncSession,
) -> None:
    loja = await _loja(session)
    lead_id, _ = await _lead(session, loja, _visita())
    repo = RepositorioLembretesVisitaSql(session)

    assert await repo.marcar_enviado(loja, lead_id, _visita()) is True
    assert await repo.marcar_enviado(loja, lead_id, _visita()) is False

    estado = await RepositorioAtendimentoSql(session).obter(loja, lead_id)
    assert estado.visita == _visita(lembrete_enviado=True)
    assert (estado.nome_cliente, estado.mensagens_cliente) == ("Ana", 4)
    versoes = select(func.count()).select_from(Ficha).where(Ficha.lead_id == lead_id)
    assert (await session.execute(versoes)).scalar_one() == 2
    assert await repo.devidos(AGORA_LOCAL) == []


async def test_marcar_enviado_recusa_a_visita_que_mudou(session: AsyncSession) -> None:
    loja = await _loja(session)
    lead_id, _ = await _lead(session, loja, _visita())
    remarcada = _visita(hora="17:00", lembrete_em="2026-12-22T15:00:00")
    await _salvar(session, loja, lead_id, remarcada)

    repo = RepositorioLembretesVisitaSql(session)

    assert await repo.marcar_enviado(loja, lead_id, _visita()) is False
    estado = await RepositorioAtendimentoSql(session).obter(loja, lead_id)
    assert estado.visita == remarcada


async def test_marcar_enviado_e_da_loja_certa(session: AsyncSession) -> None:
    loja = await _loja(session)
    outra = await _loja(session)
    lead_id, _ = await _lead(session, loja, _visita())

    repo = RepositorioLembretesVisitaSql(session)

    assert await repo.marcar_enviado(outra, lead_id, _visita()) is False


async def test_cron_de_ponta_a_ponta_manda_uma_vez_sem_llm(
    session: AsyncSession, redis_pool: ArqRedis, monkeypatch: pytest.MonkeyPatch
) -> None:
    def sem_llm(*_: Any, **__: Any) -> None:
        raise AssertionError("o lembrete nao chama LLM")

    monkeypatch.setattr(composicao, "criar_llm", sem_llm)
    factory = async_sessionmaker(session.bind, expire_on_commit=False)
    loja = await _loja(session)
    lead_id, conversa_id = await _lead(session, loja, _visita())
    canal = CanalFalso()
    agora = [AGORA]
    rodar = composicao.criar_lembretes_visita(
        factory, redis=redis_pool, canais={Canal.WEBCHAT: canal}, agora=lambda: agora[0]
    )

    assert await rodar() == 1
    agora[0] += timedelta(minutes=1)
    assert await rodar() == 0

    (saida,) = canal.enviadas
    assert saida.texto is not None
    assert "hoje às 15h" in saida.texto and ENDERECO in saida.texto
    session.expire_all()
    (mensagem,) = (
        (await session.execute(select(Mensagem).where(Mensagem.conversa_id == conversa_id)))
        .scalars()
        .all()
    )
    assert (mensagem.direcao, mensagem.autor, mensagem.conteudo) == ("saida", "ia", saida.texto)
    # a transcricao da IA tambem e um evento (`llm_mensagem`)
    do_lembrete = select(Evento.payload).where(
        Evento.lead_id == lead_id, Evento.tipo == "lembrete_visita"
    )
    (payload,) = (await session.execute(do_lembrete)).scalars().all()
    assert payload["lembrete_em"] == "2026-12-22T13:00:00"
    estado = await RepositorioAtendimentoSql(session).obter(loja, lead_id)
    assert estado.visita is not None and estado.visita["lembrete_enviado"] is True
