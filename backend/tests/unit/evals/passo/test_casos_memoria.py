"""Spec 075 (EQ-576): os casos do eval de passo da memoria da pessoa. A IA deve ligar o que diz ao
que o cliente contou (o presente, o problema do aparelho atual), sem papaguear. A checagem de
codigo pega a resposta que nao retoma e a que diz "voce disse que"."""

from __future__ import annotations

from dataclasses import replace

from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.estado import EstadoAtendimento, fatos_do_estado
from app.domain.memoria import TipoFato
from evals.modelos import MensagemAgente, Transcricao
from evals.passo.caso import CasoPasso, carregar_casos, roteiro_do_caso
from evals.passo.checagens_turno import REGISTRO
from evals.passo.executor import ResultadoTurno, executar_passo

PRESENTE = "memoria_presente_no_preco_t2"
DOR = "memoria_dor_do_aparelho_t2"


def _casos() -> dict[str, CasoPasso]:
    return {c.id: c for c in carregar_casos() if c.origem.startswith("spec:075")}


def _fatos(caso: CasoPasso) -> dict[TipoFato, str]:
    estado = EstadoAtendimento.de_dict(dict(caso.estado))
    return {f.tipo: f.texto for f in fatos_do_estado(estado)}


def test_os_dois_casos_da_spec_075_existem_e_sao_desejaveis() -> None:
    casos = _casos()
    assert set(casos) == {PRESENTE, DOR}
    assert all(c.gravidade.value == "desejavel" for c in casos.values())
    assert all(c.rubrica for c in casos.values())
    assert "filha" in _fatos(casos[PRESENTE])[TipoFato.PARA_QUEM]
    assert "trava" in _fatos(casos[DOR])[TipoFato.MOTIVO]


def test_a_rubrica_pede_a_ligacao_sem_voce_disse() -> None:
    for caso in _casos().values():
        texto = " ".join(c.descricao for c in caso.rubrica).lower()
        assert "liga" in texto and "você disse que" in texto, caso.id


async def _rodar(caso: CasoPasso) -> ResultadoTurno:
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None, r.erro
    return r


def _reprovadas(caso: CasoPasso, r: ResultadoTurno, resposta: str) -> set[str]:
    """As checagens do caso que reprovam com a fala da IA trocada (ferramentas reais)."""
    eventos = tuple(
        replace(e, texto=resposta) if isinstance(e, MensagemAgente) else e for e in r.turno.eventos
    )
    turno: Transcricao = replace(r.turno, eventos=eventos)
    return {
        c.nome
        for c in caso.checagens
        if c.nome == "sem_frases_proibidas" and not REGISTRO[c.nome](turno, turno, c.params).passou
    }


async def test_resposta_gravada_de_cada_caso_passa() -> None:
    for caso in _casos().values():
        r = await _rodar(caso)
        reprovadas = {(c.nome, c.motivo) for c in r.checagens if c.aplicavel and not c.passou}
        assert not reprovadas, (caso.id, reprovadas)


async def test_resposta_que_nao_retoma_o_contexto_reprova() -> None:
    secas = "Sai por R$ 4.199,00 no Pix. Tem algum aparelho pra dar na troca?"
    for caso in _casos().values():
        r = await _rodar(caso)
        assert _reprovadas(caso, r, secas) == {"sem_frases_proibidas"}, caso.id


async def test_resposta_que_papagueia_reprova() -> None:
    papagaio = {
        PRESENTE: "Você disse que é presente pra sua filha. Tem aparelho pra dar na troca?",
        DOR: "Como você falou, o seu trava muito. Tem aparelho pra dar na troca?",
    }
    for id_, caso in _casos().items():
        r = await _rodar(caso)
        assert _reprovadas(caso, r, papagaio[id_]) == {"sem_frases_proibidas"}, id_


async def test_a_dor_nova_dita_no_turno_e_anotada() -> None:
    r = await _rodar(_casos()[DOR])
    anotou = [f for f in r.turno.ferramentas if f.nome == "anotar_contexto"]
    assert anotou and not anotou[0].erro
    assert anotou[0].resultado["status"] == "anotado"
