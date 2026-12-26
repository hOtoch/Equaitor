"""RepositorioApontamentosSql contra Postgres real (spec 033)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.apontamentos import RepositorioApontamentosSql
from app.adapters.outbound.db.config import RepositorioLojasSql
from app.adapters.outbound.db.models import Conversa, Lead, Mensagem, UsuarioRow
from app.application.apontamentos import NovoApontamento
from app.domain.apontamentos import OrigemApontamento, SituacaoApontamento

pytestmark = pytest.mark.integration

AGORA = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


@dataclass
class Cenario:
    loja_id: uuid.UUID
    lead_id: uuid.UUID
    conversa_id: uuid.UUID
    mensagem_id: uuid.UUID
    usuario_id: uuid.UUID


async def _cenario(
    session: AsyncSession, nome: str = "Loja A", lead: str = "Maria Souza"
) -> Cenario:
    loja_id = await RepositorioLojasSql(session).criar(nome)
    novo_lead = Lead(
        loja_id=loja_id, nome=lead, telefone=f"55{uuid.uuid4().int % 10**9}", canal="webchat"
    )
    session.add(novo_lead)
    await session.flush()
    conversa = Conversa(loja_id=loja_id, lead_id=novo_lead.id, canal="webchat")
    session.add(conversa)
    await session.flush()
    mensagem = Mensagem(
        loja_id=loja_id,
        conversa_id=conversa.id,
        canal="webchat",
        direcao="saida",
        autor="ia",
        conteudo="Temos o iPhone 15 por R$ 5.000",
    )
    usuario = UsuarioRow(loja_id=loja_id, email=f"{uuid.uuid4().hex[:8]}@loja.com", senha_hash="x")
    session.add_all([mensagem, usuario])
    await session.flush()
    await session.commit()
    return Cenario(loja_id, novo_lead.id, conversa.id, mensagem.id, usuario.id)


def _novo(c: Cenario, **extra: object) -> NovoApontamento:
    base: dict[str, object] = {
        "loja_id": c.loja_id,
        "conversa_id": c.conversa_id,
        "mensagem_id": c.mensagem_id,
        "usuario_id": c.usuario_id,
        "origem": OrigemApontamento.CONVERSA,
        "texto_original": "Temos o iPhone 15 por R$ 5.000",
        "correcao": "Não temos o 15 em estoque, só o 14",
        "motivo": "Sem estoque",
    }
    base.update(extra)
    return NovoApontamento(**base)  # type: ignore[arg-type]


async def _criar_em(
    repo: RepositorioApontamentosSql,
    session: AsyncSession,
    c: Cenario,
    minutos: int,
    **extra: object,
) -> uuid.UUID:
    """Cria e fixa `criado_em` para o teste de ordem nao depender do relogio."""
    ap = await repo.criar(_novo(c, **extra))
    await session.execute(
        text("UPDATE apontamentos SET criado_em = :t WHERE id = :id"),
        {"t": AGORA + timedelta(minutes=minutos), "id": ap.id},
    )
    await session.commit()
    return ap.id


async def test_criar_grava_pendente_com_tudo(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)

    ap = await repo.criar(_novo(c))
    await session.commit()

    lido = await repo.obter(c.loja_id, ap.id)
    assert lido == ap
    assert ap.situacao is SituacaoApontamento.PENDENTE
    assert ap.origem is OrigemApontamento.CONVERSA
    assert (ap.loja_id, ap.conversa_id, ap.mensagem_id, ap.usuario_id) == (
        c.loja_id,
        c.conversa_id,
        c.mensagem_id,
        c.usuario_id,
    )
    assert ap.texto_original == "Temos o iPhone 15 por R$ 5.000"
    assert ap.correcao == "Não temos o 15 em estoque, só o 14"
    assert ap.motivo == "Sem estoque"
    assert ap.nota_equipe is None and ap.decidido_por is None and ap.decidido_em is None
    assert ap.criado_em is not None and ap.atualizado_em is not None


async def test_obter_de_outra_loja_ou_inexistente_e_none(session: AsyncSession) -> None:
    a = await _cenario(session, "A")
    b = await _cenario(session, "B")
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(a))
    await session.commit()

    assert await repo.obter(b.loja_id, ap.id) is None
    assert await repo.obter(a.loja_id, uuid.uuid4()) is None


async def test_atualizar_so_enquanto_pendente(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(c))
    await session.commit()

    assert await repo.atualizar_se_pendente(c.loja_id, ap.id, "Nova correção", None)
    lido = await repo.obter(c.loja_id, ap.id)
    assert lido is not None
    assert (lido.correcao, lido.motivo) == ("Nova correção", None)
    assert lido.atualizado_em >= ap.atualizado_em

    await repo.decidir_se_pendente(ap.id, SituacaoApontamento.NAO_E_ERRO, "ok", c.usuario_id, AGORA)
    assert not await repo.atualizar_se_pendente(c.loja_id, ap.id, "Tarde demais", "x")
    final = await repo.obter(c.loja_id, ap.id)
    assert final is not None and final.correcao == "Nova correção"


async def test_atualizar_de_outra_loja_nao_mexe(session: AsyncSession) -> None:
    a = await _cenario(session, "A")
    b = await _cenario(session, "B")
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(a))
    await session.commit()

    assert not await repo.atualizar_se_pendente(b.loja_id, ap.id, "invasor", None)
    assert not await repo.apagar_se_pendente(b.loja_id, ap.id)
    lido = await repo.obter(a.loja_id, ap.id)
    assert lido is not None and lido.correcao == "Não temos o 15 em estoque, só o 14"


async def test_apagar_so_enquanto_pendente(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    pendente = await repo.criar(_novo(c))
    decidido = await repo.criar(_novo(c))
    await repo.decidir_se_pendente(decidido.id, SituacaoApontamento.RESOLVIDO, None, None, AGORA)
    await session.commit()

    assert await repo.apagar_se_pendente(c.loja_id, pendente.id)
    assert await repo.obter(c.loja_id, pendente.id) is None
    assert not await repo.apagar_se_pendente(c.loja_id, decidido.id)
    assert await repo.obter(c.loja_id, decidido.id) is not None
    assert not await repo.apagar_se_pendente(c.loja_id, uuid.uuid4())


async def test_decidir_grava_situacao_nota_e_quem_decidiu(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(c))
    await session.commit()

    assert await repo.decidir_se_pendente(
        ap.id, SituacaoApontamento.VIROU_REGRA, "Virou regra", c.usuario_id, AGORA
    )
    lido = await repo.obter(c.loja_id, ap.id)
    assert lido is not None
    assert lido.situacao is SituacaoApontamento.VIROU_REGRA
    assert lido.nota_equipe == "Virou regra"
    assert lido.decidido_por == c.usuario_id
    assert lido.decidido_em == AGORA

    # segunda decisao nao vale (a primeira ganha)
    assert not await repo.decidir_se_pendente(
        ap.id, SituacaoApontamento.NAO_E_ERRO, "outra", None, AGORA
    )
    final = await repo.obter(c.loja_id, ap.id)
    assert final is not None and final.situacao is SituacaoApontamento.VIROU_REGRA


async def test_listar_da_loja_filtra_ordena_e_pagina(session: AsyncSession) -> None:
    a = await _cenario(session, "A")
    b = await _cenario(session, "B")
    outra_conversa = Conversa(
        loja_id=a.loja_id,
        lead_id=(await _novo_lead(session, a.loja_id)),
        canal="webchat",
    )
    session.add(outra_conversa)
    await session.commit()
    repo = RepositorioApontamentosSql(session)
    id1 = await _criar_em(repo, session, a, 1)
    id2 = await _criar_em(repo, session, a, 2, conversa_id=outra_conversa.id, mensagem_id=None)
    id3 = await _criar_em(repo, session, a, 3)
    await _criar_em(repo, session, b, 4)
    await repo.decidir_se_pendente(id2, SituacaoApontamento.NAO_E_ERRO, "n", None, AGORA)
    await session.commit()

    tudo = await repo.listar_da_loja(a.loja_id)
    assert [x.id for x in tudo.itens] == [id3, id2, id1]  # mais recente primeiro
    assert tudo.total == 3

    pend = await repo.listar_da_loja(a.loja_id, situacao=SituacaoApontamento.PENDENTE)
    assert [x.id for x in pend.itens] == [id3, id1]
    assert pend.total == 2

    da_conversa = await repo.listar_da_loja(a.loja_id, conversa_id=outra_conversa.id)
    assert [x.id for x in da_conversa.itens] == [id2]

    pag1 = await repo.listar_da_loja(a.loja_id, pagina=1, por_pagina=2)
    pag2 = await repo.listar_da_loja(a.loja_id, pagina=2, por_pagina=2)
    assert [x.id for x in pag1.itens] == [id3, id2]
    assert [x.id for x in pag2.itens] == [id1]
    assert pag1.total == pag2.total == 3


async def _novo_lead(
    session: AsyncSession, loja_id: uuid.UUID, nome: str | None = None
) -> uuid.UUID:
    lead = Lead(
        loja_id=loja_id, nome=nome, telefone=f"55{uuid.uuid4().int % 10**9}", canal="webchat"
    )
    session.add(lead)
    await session.flush()
    return lead.id


async def test_fila_geral_filtra_por_loja_e_situacao_com_nomes_do_lead(
    session: AsyncSession,
) -> None:
    a = await _cenario(session, "Loja A", "Maria Souza")
    b = await _cenario(session, "Loja B", "João Lima")
    repo = RepositorioApontamentosSql(session)
    id_a = await _criar_em(repo, session, a, 1)
    id_b = await _criar_em(repo, session, b, 2)
    id_b2 = await _criar_em(repo, session, b, 3)
    await repo.decidir_se_pendente(id_b2, SituacaoApontamento.RESOLVIDO, None, None, AGORA)
    await session.commit()

    fila = await repo.listar_fila()
    assert [i.apontamento.id for i in fila.itens] == [id_a, id_b, id_b2]  # mais antigo primeiro
    assert fila.total == 3
    por_id = {i.apontamento.id: i for i in fila.itens}
    assert (por_id[id_a].loja_nome, por_id[id_a].nomes_lead) == ("Loja A", ("Maria Souza",))
    assert (por_id[id_b].loja_nome, por_id[id_b].nomes_lead) == ("Loja B", ("João Lima",))

    so_b = await repo.listar_fila(loja_id=b.loja_id)
    assert [i.apontamento.id for i in so_b.itens] == [id_b, id_b2]

    pendentes = await repo.listar_fila(situacao=SituacaoApontamento.PENDENTE)
    assert [i.apontamento.id for i in pendentes.itens] == [id_a, id_b]
    assert pendentes.total == 2

    pagina2 = await repo.listar_fila(pagina=2, por_pagina=2)
    assert [i.apontamento.id for i in pagina2.itens] == [id_b2]
    assert pagina2.total == 3


async def test_fila_sem_nome_de_lead_ou_conversa(session: AsyncSession) -> None:
    c = await _cenario(session, "Loja A", "Maria")
    repo = RepositorioApontamentosSql(session)
    sem_conversa = await repo.criar(_novo(c, conversa_id=None, mensagem_id=None))
    await session.commit()

    fila = await repo.listar_fila()
    (item,) = fila.itens
    assert item.apontamento.id == sem_conversa.id
    assert item.nomes_lead == ()


async def test_contar_pendentes_de_todas_as_lojas(session: AsyncSession) -> None:
    a = await _cenario(session, "A")
    b = await _cenario(session, "B")
    repo = RepositorioApontamentosSql(session)
    assert await repo.contar_pendentes() == 0
    await repo.criar(_novo(a))
    await repo.criar(_novo(b))
    decidido = await repo.criar(_novo(b))
    await repo.decidir_se_pendente(decidido.id, SituacaoApontamento.NAO_E_ERRO, None, None, AGORA)
    await session.commit()

    assert await repo.contar_pendentes() == 2


async def test_fks_set_null_preservam_o_apontamento(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(c))
    await repo.decidir_se_pendente(ap.id, SituacaoApontamento.NAO_E_ERRO, "ok", c.usuario_id, AGORA)
    await session.commit()

    # apagar a conversa leva as mensagens junto (cascade) e o usuario some tambem
    await session.execute(text("DELETE FROM conversas WHERE id = :id"), {"id": c.conversa_id})
    await session.execute(text("DELETE FROM usuarios WHERE id = :id"), {"id": c.usuario_id})
    await session.commit()

    lido = await repo.obter(c.loja_id, ap.id)
    assert lido is not None
    assert (lido.conversa_id, lido.mensagem_id, lido.usuario_id, lido.decidido_por) == (
        None,
        None,
        None,
        None,
    )
    assert lido.texto_original == "Temos o iPhone 15 por R$ 5.000"
    assert lido.correcao == "Não temos o 15 em estoque, só o 14"


async def test_apagar_a_loja_leva_os_apontamentos(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(c))
    await session.commit()

    await session.execute(text("DELETE FROM lojas WHERE id = :id"), {"id": c.loja_id})
    await session.commit()

    assert await repo.obter(c.loja_id, ap.id) is None


async def test_check_recusa_origem_e_situacao_invalidas(session: AsyncSession) -> None:
    from sqlalchemy.exc import IntegrityError

    c = await _cenario(session)
    sql = (
        "INSERT INTO apontamentos (id, loja_id, origem, texto_original, correcao, situacao) "
        "VALUES (:id, :loja, :origem, 't', 'c', :situacao)"
    )
    for origem, situacao in (("zap", "pendente"), ("conversa", "outra")):
        with pytest.raises(IntegrityError):
            await session.execute(
                text(sql),
                {"id": uuid.uuid4(), "loja": c.loja_id, "origem": origem, "situacao": situacao},
            )
        await session.rollback()


async def test_todas_as_leituras_trazem_o_lead_da_conversa(session: AsyncSession) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)

    criado = await repo.criar(_novo(c))
    await session.commit()

    obtido = await repo.obter(c.loja_id, criado.id)
    por_id = await repo.obter_por_id(criado.id)
    (da_loja,) = (await repo.listar_da_loja(c.loja_id)).itens
    (da_fila,) = (await repo.listar_fila()).itens
    assert criado.lead_id == c.lead_id
    assert obtido is not None and obtido.lead_id == c.lead_id
    assert por_id is not None and por_id.lead_id == c.lead_id
    assert da_loja.lead_id == c.lead_id
    assert da_fila.apontamento.lead_id == c.lead_id


async def test_conversa_apagada_deixa_o_lead_nulo_e_o_erro_na_lista(
    session: AsyncSession,
) -> None:
    c = await _cenario(session)
    repo = RepositorioApontamentosSql(session)
    ap = await repo.criar(_novo(c))
    await session.commit()

    await session.execute(text("DELETE FROM conversas WHERE id = :id"), {"id": c.conversa_id})
    await session.commit()

    obtido = await repo.obter(c.loja_id, ap.id)
    por_id = await repo.obter_por_id(ap.id)
    da_loja = await repo.listar_da_loja(c.loja_id)
    fila = await repo.listar_fila()
    assert obtido is not None and obtido.lead_id is None
    assert por_id is not None and por_id.lead_id is None
    assert [(x.id, x.lead_id) for x in da_loja.itens] == [(ap.id, None)]
    assert [(i.apontamento.id, i.apontamento.lead_id) for i in fila.itens] == [(ap.id, None)]
    assert da_loja.total == fila.total == 1
