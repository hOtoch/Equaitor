"""Verificador `uma_pergunta` (spec 037, item 10): so uma pergunta por mensagem.

Caso real de 2026-12-14 (PRD 037): a IA perguntou "para quando voce pensa em comprar" e, na mesma
mensagem, "qual opcao prefere, novo ou seminovo?". O verificador pede a reescrita (uma
vez, pelo laco da spec 017) mantendo so a pergunta do objetivo do turno. Spec 052: o codigo nao
corta nem reescreve texto; se a reescrita nao resolver, sai como a IA escreveu, com o evento
`objetivo_nao_cumprido`. Duas oracoes interrogativas emendadas por "e" contam como duas.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, uma_pergunta
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto
from app.domain.ficha import Ficha
from app.domain.proximo_passo import ModoResposta, MotivoSemPergunta, Objetivo, Passo
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    criar_cenario,
    ganchos_sem_troca_presumida,
    texto,
)

DUAS = "Qual cor você prefere? E pra quando seria a compra?"


def _ctx(objetivo: Objetivo | None = None) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja(
            nome_exibicao="Loja", tom_de_voz="", endereco="Rua A", horarios={}, whatsapp_contato=""
        ),
        textos=("quero um iphone 16",),
        hoje=date(2026, 12, 14),
        agora=datetime(2026, 12, 14, 15, 0, tzinfo=UTC),
        objetivo=objetivo,
    )


async def _falta(
    texto_ia: str, resultados: Sequence[dict[str, Any]] = (), objetivo: Objetivo | None = None
) -> str | None:
    return await uma_pergunta.falta(
        _ctx(objetivo), EstadoAtendimento(ficha=Ficha()), texto_ia, tuple(resultados)
    )


async def test_duas_perguntas_pedem_a_reescrita() -> None:
    nota = await _falta(DUAS)
    assert nota is not None
    assert "pergunta" in nota and "mantenha só a pergunta do objetivo" in nota


async def test_perguntas_emendadas_por_e_pedem_a_reescrita() -> None:
    """Caso de 2026-12-17: "Como posso te chamar e quer conferir esse modelo?" sao duas."""
    nota = await _falta("Temos o 17 Pro. Como posso te chamar e quer conferir esse modelo?")
    assert nota is not None


async def test_onde_o_objetivo_proibe_pergunta_quem_avisa_e_o_objetivo() -> None:
    proibe = Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, MotivoSemPergunta.CONTRAPROPOSTA)
    assert await _falta(DUAS, objetivo=proibe) is None


async def test_o_caso_real_de_2026_12_14() -> None:
    nota = await _falta(
        "Perfeito! Para quando você pensa em comprar? E qual opção prefere, novo ou seminovo?"
    )
    assert nota is not None


async def test_uma_pergunta_so_nao_pede() -> None:
    assert await _falta("Qual cor você prefere?") is None


async def test_pergunta_seguida_de_afirmacao_nao_pede() -> None:
    assert await _falta("Qual a bateria? Você confere em Ajustes > Bateria.") is None


async def test_interrogacao_de_url_nao_conta() -> None:
    assert await _falta("Veja https://loja.com/p?id=3 e https://loja.com/q?id=4. Qual cor?") is None


async def test_mensagem_pronta_de_ferramenta_nao_pede() -> None:
    pronta = "Confirma pra mim? Posso fechar assim? Responda sim."
    resultado = {
        "nome": "montar_ficha",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": pronta},
        "erro": None,
        "latencia_ms": None,
    }
    assert await _falta(f"Tudo certo! {pronta}", [resultado]) is None
    assert await _falta(pronta, [resultado]) is None


async def test_texto_vazio_nao_pede() -> None:
    assert await _falta("   ") is None


def test_registrado_depois_do_verificador_do_objetivo() -> None:
    nomes = [(v.__module__.rsplit(".", 1)[-1], v.__name__) for v in ganchos_padrao().verificadores]
    assert nomes.index(("uma_pergunta", "falta")) == nomes.index(("objetivo", "falta")) + 1
    assert all(modulo != "pergunta_final" for modulo, _ in nomes)


async def test_cumprimento_antes_da_pergunta_nao_conta() -> None:
    """Como no `uma_pergunta` do texto (e na checagem da qualidade): "tudo bem?" e cortesia."""
    assert await _falta("Oi, tudo bem? Qual aparelho você procura?") is None


# --- turno inteiro: a reescrita, sem corte (spec 037, spec 052) -------------------------------

PRIMEIRA_FALA = "Oi, boa tarde"
UMA = "Qual aparelho você procura?"


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _tipos_corrigidos(c: Cenario) -> list[str]:
    return [p["tipo"] for t, p in _eventos(c) if t == "saida_corrigida"]


def _texto_da(mensagem: Any) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


async def _turno(*roteiro: Any) -> Cenario:
    c = await criar_cenario(list(roteiro), ganchos=ganchos_sem_troca_presumida(reescrita=True))
    await c.turno(PRIMEIRA_FALA)
    return c


async def test_turno_duas_perguntas_levam_a_uma_reescrita() -> None:
    """Caso de 2026-12-14: o rascunho com 2 perguntas volta a IA, inteiro, e sai a reescrita."""
    c = await _turno(texto(DUAS), texto(UMA))

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [UMA]
    nota = c.llm.chamadas[1].mensagens[-2]
    assert nota.papel == "user" and _texto_da(nota).startswith("[Sistema]")
    rascunho = c.llm.chamadas[1].mensagens[-3]
    assert rascunho.papel == "assistant" and _texto_da(rascunho) == DUAS  # inteiro, sem corte
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)
    assert "uma_pergunta" not in _tipos_corrigidos(c)


async def test_turno_reescrita_ainda_com_duas_perguntas_sai_sem_corte_e_com_evento() -> None:
    """Spec 052: a 2a versao ainda com 2 perguntas sai como a IA escreveu (nada e cortado), sem
    3a chamada, e o evento `objetivo_nao_cumprido` conta."""
    c = await _turno(texto(DUAS), texto(DUAS))

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [DUAS]
    assert [t for t, _ in _eventos(c)].count("reescrita_pedida") == 1
    assert ("objetivo_nao_cumprido", {"falta": "duas_perguntas"}) in _eventos(c)
    assert "uma_pergunta" not in _tipos_corrigidos(c)


async def test_turno_perguntas_emendadas_levam_a_reescrita() -> None:
    """Caso de 2026-12-17: duas oracoes interrogativas emendadas por "e" sao duas perguntas."""
    emendadas = "Temos o 17 Pro. Como posso te chamar e quer conferir esse modelo?"
    c = await _turno(texto(emendadas), texto("Temos o 17 Pro. Como posso te chamar?"))

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == ["Temos o 17 Pro. Como posso te chamar?"]
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)


async def test_turno_uma_pergunta_so_uma_chamada() -> None:
    c = await _turno(texto(UMA))

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [UMA]
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]


async def test_turno_sem_reescrita_nada_e_cortado() -> None:
    """Sem verificadores (o padrao dos outros testes de turno) o texto tambem sai inteiro."""
    c = await criar_cenario([texto(DUAS)], ganchos=ganchos_sem_troca_presumida())
    await c.turno(PRIMEIRA_FALA)

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [DUAS]
    assert _tipos_corrigidos(c) == []
