"""Transcricao SQL e o fluxo do `ProcessarConversa` com Postgres real e FakeLLM."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.audio.stt_fake import STTFake
from app.adapters.outbound.barramento.memoria import BarramentoEmMemoria
from app.adapters.outbound.canal.webchat import WebChatAdapter, topico_webchat
from app.adapters.outbound.db.atendimento import RepositorioAtendimentoSql
from app.adapters.outbound.db.conversas import RepositorioConversasSql
from app.adapters.outbound.db.models import Evento, Lead, Mensagem
from app.adapters.outbound.db.transcricao import RepositorioTranscricaoSql
from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.adapters.outbound.midia.disco import ArmazenamentoMidiaDisco
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.processar_conversa import PREFIXO_AUDIO_TRANSCRITO
from app.application.agente.transcricao import CursorEntrada
from app.application.audio_entrada import TranscreverAudio
from app.application.canal import Canal, MensagemEntrada, TipoMensagem
from app.application.llm import (
    BlocoTexto,
    ChamadaFerramenta,
    LLMIndisponivel,
    MensagemLLM,
    ResultadoFerramenta,
)
from app.infra.composicao import montar_processar_conversa
from app.infra.seed import LOJA_DEMO_ID, semear

pytestmark = pytest.mark.integration

HOJE = date(2026, 11, 20)
BRUTO = [
    {"type": "thinking", "thinking": "hmm", "signature": "c2ln"},
    {"type": "text", "text": "ok"},
]


async def _conversa(session: AsyncSession, loja_id: UUID, contato: str = "s1") -> tuple[UUID, UUID]:
    return await RepositorioConversasSql(session).obter_ou_criar(loja_id, Canal.WEBCHAT, contato)


async def _ja_respondeu(session: AsyncSession, loja_id: UUID, lead_id: UUID) -> None:
    """Spec 056: a 1a resposta sem nome e a abertura fixa (sem LLM). Estes testes miram o resto
    do turno, entao o estado ja diz que a IA respondeu antes."""
    await RepositorioAtendimentoSql(session).salvar(
        loja_id, lead_id, EstadoAtendimento(ultima_resposta_ia="Oi! Qual iPhone você procura?")
    )


async def _entrada(
    session: AsyncSession, loja_id: UUID, conversa_id: UUID, texto: str, contato: str = "s1"
) -> None:
    await RepositorioConversasSql(session).registrar_entrada(
        conversa_id,
        MensagemEntrada(
            loja_id, Canal.WEBCHAT, uuid4().hex, contato, TipoMensagem.TEXTO, texto, None,
            datetime.now(UTC),
        ),
    )  # fmt: skip


async def test_transcricao_sql_ordem_cursor_e_ida_e_volta(session: AsyncSession) -> None:
    await semear(session.bind.url.render_as_string(hide_password=False))  # type: ignore[union-attr]
    _, conversa = await _conversa(session, LOJA_DEMO_ID)
    repo = RepositorioTranscricaoSql(session)
    assert await repo.listar(conversa) == []
    assert await repo.consumido_ate(conversa) is None

    m1 = [MensagemLLM("user", [BlocoTexto("oi")]), MensagemLLM("system", [BlocoTexto("ESTADO")])]
    cursor = CursorEntrada(datetime(2026, 11, 20, 12, 0, 0, 123456, tzinfo=UTC), uuid4())
    await repo.acrescentar(conversa, m1, consumido_ate=cursor)
    m2 = [
        MensagemLLM("assistant", [ChamadaFerramenta("t1", "x", {"a": 1})], bruto=BRUTO),
        MensagemLLM("user", [ResultadoFerramenta("t1", "{}", False)]),
    ]
    await repo.acrescentar(conversa, m2)
    assert await repo.listar(conversa) == [*m1, *m2]
    assert await repo.consumido_ate(conversa) == cursor
    c2 = CursorEntrada(datetime(2026, 11, 21, tzinfo=UTC), uuid4())
    await repo.marcar_consumidas(conversa, c2)
    assert await repo.consumido_ate(conversa) == c2
    assert len(await repo.listar(conversa)) == 4

    # outra conversa nao se mistura
    _, outra = await _conversa(session, LOJA_DEMO_ID, "s2")
    assert await repo.listar(outra) == []
    # nunca ha edicao: so inserts, sequenciais
    eventos = (
        (await session.execute(select(Evento.payload).where(Evento.tipo == "llm_mensagem")))
        .scalars()
        .all()
    )
    assert sorted(e["seq"] for e in eventos) == [1, 2, 3, 4]


def _texto(m: MensagemLLM) -> str:
    return " ".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


async def test_fluxo_com_banco_real_e_fake_llm(db_url: str, session: AsyncSession) -> None:
    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _ja_respondeu(session, LOJA_DEMO_ID, lead_id)
    await _entrada(session, LOJA_DEMO_ID, conversa, "oi, quero um iphone 16 128")
    await _entrada(session, LOJA_DEMO_ID, conversa, "de preferencia preto")
    interesse = {"modelo": "iPhone 16", "capacidade": "128GB", "cor": None}
    llm = FakeLLM(
        [
            RespostaRoteirizada(
                chamadas=[
                    ChamadaFerramenta("t1", "registrar_interesse", interesse),
                    ChamadaFerramenta("t2", "consultar_estoque", interesse),
                ]
            ),
            RespostaRoteirizada(texto="Temos sim! Pra quando você pensa em comprar?"),
            RespostaRoteirizada(texto="Fechado, e como pretende pagar?"),
        ]
    )
    barramento = BarramentoEmMemoria()
    publicadas = barramento.assinar(topico_webchat(LOJA_DEMO_ID, "s1"))
    caso = montar_processar_conversa(
        session, llm=llm, canais={Canal.WEBCHAT: WebChatAdapter(barramento)}, hoje=lambda: HOJE
    )
    await caso(conversa)

    msg = await anext(publicadas)
    # spec 017: o codigo nao cola mais a apresentacao; o texto sai como a IA escreveu
    assert msg["texto"] == "Temos sim! Pra quando você pensa em comprar?"
    # as duas entradas viraram UM turno user
    primeiro = llm.chamadas[0].mensagens
    # spec 070: 1a mensagem da conversa -> a linha do dia vem depois da fala; o estado do turno,
    # logo depois dela
    assert [m.papel for m in primeiro] == ["user", "system", "system"]
    assert len(primeiro[0].blocos) == 2
    assert _texto(primeiro[1]).startswith("Mensagens de ")
    assert _texto(primeiro[2]).startswith("ESTADO DO ATENDIMENTO")

    etapa = (await session.execute(select(Lead.etapa).where(Lead.id == lead_id))).scalar_one()
    assert etapa == "interesse_identificado"
    saidas = (
        (await session.execute(select(Mensagem).where(Mensagem.direcao == "saida"))).scalars().all()
    )
    assert [s.conteudo for s in saidas] == [msg["texto"]]
    tipos = (await session.execute(select(Evento.tipo))).scalars().all()
    for esperado in ("llm_mensagem", "ferramenta", "etapa_mudou", "llm_uso"):
        assert esperado in tipos
    # a composicao real injeta os relogios: o llm_uso nasce com as tres latencias
    uso = (
        (await session.execute(select(Evento.payload).where(Evento.tipo == "llm_uso")))
        .scalars()
        .first()
    )
    assert uso is not None
    for campo in ("latencia_llm_ms", "latencia_rodada_ms", "tempo_resposta_ms"):
        assert isinstance(uso[campo], int) and uso[campo] >= 0
    fer = (
        (await session.execute(select(Evento.payload).where(Evento.tipo == "ferramenta")))
        .scalars()
        .all()
    )
    assert fer and all(p["erro"] is False for p in fer)

    # segundo turno: o historico e a reproducao exata + novidades; nada reprocessado
    await caso(conversa)
    await _entrada(session, LOJA_DEMO_ID, conversa, "nao tenho troca")
    await caso(conversa)
    anterior = llm.chamadas[1].mensagens
    ultimo = llm.chamadas[2].mensagens

    # spec 070: tirando o estado do turno de cada chamada, a seguinte reproduz o que ja estava
    # gravado; nada do estado vai para o banco
    def sem_estado(msgs: list[MensagemLLM]) -> list[MensagemLLM]:
        return [m for m in msgs if not _texto(m).startswith("ESTADO DO ATENDIMENTO")]

    assert sem_estado(ultimo)[: len(sem_estado(anterior))] == sem_estado(anterior)
    # EQ-537: o estado vai so na 1a chamada do turno e na reescrita
    por_chamada = [len(c.mensagens) - len(sem_estado(c.mensagens)) for c in llm.chamadas]
    # chamadas: 1a do turno 1, depois da ferramenta, 1a do turno 2 e a reescrita do turno 2
    assert por_chamada == [1, 0, 1, 1]
    gravada = await RepositorioTranscricaoSql(session).listar(conversa)
    assert gravada == sem_estado(gravada)


async def test_primeira_mensagem_sem_nome_sai_a_abertura_sem_llm_com_banco_real(
    db_url: str, session: AsyncSession
) -> None:
    """Spec 056: a 1a resposta e o texto fixo do codigo; o LLM nao e chamado e o estado grava o
    nome perguntado, a abertura vira a ultima resposta e a mensagem sai no canal e no banco."""
    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _entrada(session, LOJA_DEMO_ID, conversa, "boa tarde, quanto ta o iphone 17?")
    llm = FakeLLM([])
    barramento = BarramentoEmMemoria()
    publicadas = barramento.assinar(topico_webchat(LOJA_DEMO_ID, "s1"))
    caso = montar_processar_conversa(
        session, llm=llm, canais={Canal.WEBCHAT: WebChatAdapter(barramento)}, hoje=lambda: HOJE
    )
    await caso(conversa)

    msg = await anext(publicadas)
    assert msg["texto"].endswith("Como posso te chamar?")
    assert llm.chamadas == []
    estado = await RepositorioAtendimentoSql(session).obter(LOJA_DEMO_ID, lead_id)
    assert estado.nome_perguntado is True
    assert estado.ultima_resposta_ia == msg["texto"]
    saidas = (
        (await session.execute(select(Mensagem).where(Mensagem.direcao == "saida"))).scalars().all()
    )
    assert [s.conteudo for s in saidas] == [msg["texto"]]
    tipos = (await session.execute(select(Evento.tipo))).scalars().all()
    assert "abertura_enviada" in tipos


async def test_falha_do_llm_com_banco_real_faz_handoff(db_url: str, session: AsyncSession) -> None:
    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _ja_respondeu(session, LOJA_DEMO_ID, lead_id)
    await _entrada(session, LOJA_DEMO_ID, conversa, "oi")
    barramento = BarramentoEmMemoria()
    publicadas = barramento.assinar(topico_webchat(LOJA_DEMO_ID, "s1"))
    llm = FakeLLM([RespostaRoteirizada(erro=LLMIndisponivel("fora"))])
    caso = montar_processar_conversa(
        session, llm=llm, canais={Canal.WEBCHAT: WebChatAdapter(barramento)}, hoje=lambda: HOJE
    )
    await caso(conversa)
    assert "especialista" in str(await anext(publicadas))
    etapa = (await session.execute(select(Lead.etapa).where(Lead.id == lead_id))).scalar_one()
    assert etapa == "com_o_vendedor"
    # handoff: a conversa fica aguardando vendedor, com o resumo gravado
    lead = (await session.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
    await session.refresh(lead)
    assert (lead.dono, lead.vendedor_id) == ("vendedor", None)
    resumo = (
        await session.execute(
            select(Evento.payload).where(Evento.lead_id == lead_id, Evento.tipo == "handoff_resumo")
        )
    ).scalar_one()
    assert resumo["motivo"].startswith(
        "A IA teve uma falha técnica e passou o atendimento para você."
    )
    assert resumo["ultimas_mensagens_cliente"] == ["oi"]
    assert resumo["observacoes"] is None
    assert resumo["pendencias"]


async def test_chamar_vendedor_com_banco_real_passa_o_dono_e_avisa_o_gancho(
    db_url: str, session: AsyncSession
) -> None:
    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _ja_respondeu(session, LOJA_DEMO_ID, lead_id)
    await _entrada(session, LOJA_DEMO_ID, conversa, "o iphone que comprei aí parou de carregar")
    llm = FakeLLM(
        [
            RespostaRoteirizada(
                chamadas=[ChamadaFerramenta("t1", "chamar_vendedor", {"motivo": "pos_venda"})]
            ),
            RespostaRoteirizada(texto="Já chamei um vendedor para você."),
            RespostaRoteirizada(texto="Cliente pediu atendimento humano."),  # resumo
        ]
    )
    avisos: list[tuple[UUID, UUID, object]] = []

    class Aviso:
        async def handoff_solicitado(self, loja_id: UUID, lead_id: UUID, resumo: object) -> None:
            avisos.append((loja_id, lead_id, resumo))

    caso = montar_processar_conversa(
        session,
        llm=llm,
        canais={Canal.WEBCHAT: WebChatAdapter(BarramentoEmMemoria())},
        aviso_handoff=Aviso(),
        hoje=lambda: HOJE,
    )
    await caso(conversa)

    lead = (await session.execute(select(Lead).where(Lead.id == lead_id))).scalar_one()
    await session.refresh(lead)
    assert (lead.dono, lead.vendedor_id) == ("vendedor", None)
    assert len(avisos) == 1 and avisos[0][:2] == (LOJA_DEMO_ID, lead_id)
    resumo = (
        await session.execute(
            select(Evento.payload).where(Evento.lead_id == lead_id, Evento.tipo == "handoff_resumo")
        )
    ).scalar_one()
    assert resumo["motivo"].startswith("Pós-venda")
    assert resumo["observacoes"] == "Cliente pediu atendimento humano."
    # a IA calou: nova mensagem do cliente nao gera chamada ao LLM
    await _entrada(session, LOJA_DEMO_ID, conversa, "alguem?")
    await caso(conversa)
    assert len(llm.chamadas) == 3


async def test_audio_do_cliente_e_transcrito_e_salvo_na_mensagem(
    db_url: str, session: AsyncSession, tmp_path: Path
) -> None:
    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _ja_respondeu(session, LOJA_DEMO_ID, lead_id)
    nome = await ArmazenamentoMidiaDisco(tmp_path).salvar(b"audio", "audio/ogg")
    await RepositorioConversasSql(session).registrar_entrada(
        conversa,
        MensagemEntrada(
            LOJA_DEMO_ID, Canal.WEBCHAT, uuid4().hex, "s1", TipoMensagem.AUDIO, None,
            f"http://api.local/midias/{nome}", datetime.now(UTC),
        ),
    )  # fmt: skip
    llm = FakeLLM([RespostaRoteirizada(texto="Temos sim!")])
    barramento = BarramentoEmMemoria()
    caso = montar_processar_conversa(
        session,
        llm=llm,
        canais={Canal.WEBCHAT: WebChatAdapter(barramento)},
        hoje=lambda: HOJE,
        transcrever_audio=TranscreverAudio(
            STTFake("tem iphone 16?"), ArmazenamentoMidiaDisco(tmp_path)
        ),
    )
    await caso(conversa)

    textos = [b.texto for b in llm.chamadas[0].mensagens[0].blocos if isinstance(b, BlocoTexto)]
    assert textos == [f"{PREFIXO_AUDIO_TRANSCRITO} tem iphone 16?"]
    assert (
        await session.execute(select(Mensagem.transcricao).where(Mensagem.tipo == "audio"))
    ).scalar_one() == "tem iphone 16?"


async def test_falha_no_llm_rebobina_cursor(db_url: str, session: AsyncSession) -> None:
    """O LLM cai no meio do turno (erro que nao e `ErroLLM`): a mensagem do cliente, ja dada como
    lida pelo cursor, volta a ser nova e a nova tentativa responde, uma vez (spec 031, risco 2)."""
    from app.adapters.outbound.db.processamento import RepositorioProcessamentoSql
    from app.adapters.outbound.db.recuperacao_turno import RecuperacaoTurnoSql
    from app.adapters.outbound.db.session import criar_engine, criar_session_factory
    from app.application.agendamento import (
        AgendadorEmMemoria,
        ProcessarQuandoQuieto,
        RecuperarTurno,
        TravaEmMemoria,
    )
    from app.application.agente.turno import GanchosTurno
    from app.application.relogio import RelogioFalso

    await semear(db_url)
    lead_id, conversa = await _conversa(session, LOJA_DEMO_ID)
    await _entrada(session, LOJA_DEMO_ID, conversa, "oi")
    llm = FakeLLM(
        [
            RespostaRoteirizada(erro=RuntimeError("conexao caiu")),  # type: ignore[arg-type]
            RespostaRoteirizada(texto="Oi! Como posso ajudar?"),
        ]
    )
    barramento = BarramentoEmMemoria()
    publicadas = barramento.assinar(topico_webchat(LOJA_DEMO_ID, "s1"))

    async def processar(conversa_id: UUID) -> None:
        try:
            # sem a garantia de saida: o erro chega ao agendamento
            await montar_processar_conversa(
                session,
                llm=llm,
                canais={Canal.WEBCHAT: WebChatAdapter(barramento)},
                hoje=lambda: HOJE,
                ganchos=GanchosTurno(),
            )(conversa_id)
        except BaseException:
            await session.rollback()
            raise

    async def vendedor(conversa_id: UUID) -> None:
        raise AssertionError("a 1a falha nao chama o vendedor")

    engine = criar_engine(db_url)
    try:
        relogio = RelogioFalso(inicio=1000.0)
        agendador = AgendadorEmMemoria(relogio, janela_s=4.0)
        caso = ProcessarQuandoQuieto(
            agendador=agendador,
            trava=TravaEmMemoria(relogio),
            relogio=relogio,
            processar=processar,
            janela_s=4.0,
            recuperacao=RecuperarTurno(
                dados=RecuperacaoTurnoSql(criar_session_factory(engine)),
                passar_ao_vendedor=vendedor,
            ),
        )
        repo = RepositorioProcessamentoSql(session)
        transcricao = RepositorioTranscricaoSql(session)
        await agendador.agendar(conversa)
        relogio.avancar(4.0)

        await caso(conversa)  # 1a rodada: o LLM cai

        # a mensagem nao esta dada como lida: segue depois do cursor
        assert (
            len(await repo.entradas_novas(conversa, await transcricao.consumido_ate(conversa))) == 1
        )
        falhas = (
            await session.execute(
                select(Evento.payload).where(
                    Evento.lead_id == lead_id, Evento.tipo == "turno_falhou"
                )
            )
        ).scalars().all()  # fmt: skip
        assert [f["causa"] for f in falhas] == ["erro"]
        assert await agendador.pendente(conversa) is not None  # reagendada

        relogio.avancar(4.0)
        await caso(conversa)  # nova tentativa

        assert (await anext(publicadas))["texto"] == "Oi! Como posso ajudar?"
        assert await agendador.pendente(conversa) is None
        assert await repo.entradas_novas(conversa, await transcricao.consumido_ate(conversa)) == []
        saidas = (
            await session.execute(
                select(Mensagem.id).where(
                    Mensagem.conversa_id == conversa, Mensagem.direcao == "saida"
                )
            )
        ).all()
        assert len(saidas) == 1  # respondeu uma vez
    finally:
        await engine.dispose()
