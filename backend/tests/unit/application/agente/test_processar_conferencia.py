"""Turno inteiro da conferencia (spec 054, EQ-414): o codigo nao corta nem cola, confere.

Troca presumida, pergunta repetida e valor repetido: o verificador pede UMA reescrita; se a 2a
versao ainda falha (ou nao havia volta), a resposta sai como a IA escreveu, sem corte e sem
colagem, e o turno grava `conferencia_nao_cumprida` com o id de cada verificador que falhou.

Caso real de 2026-12-02 (troca presumida): o cliente mandou so "ola" e a IA abriu com "vou ajudar
voce com a troca". Antes o gancho cortava a frase; agora a IA reescreve. Caso real de 2026-12-05
(pergunta repetida: "Qual capacidade voce prefere?" varias vezes) e de 2026-12-07 (valor da troca
repetido em 5 respostas seguidas), com o mesmo desenho.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import GanchosTurno, repeticao, troca_presumida
from app.application.llm import BlocoTexto, MensagemLLM

from .apoio_processar import (
    Cenario,
    criar_cenario,
    ganchos_sem_troca_presumida,
    texto,
)

# a resposta real da IA (sem dados de cliente) e a versao certa
PRESUMIU_A_TROCA = (
    "Olá! Sou da equipe da Loja Demo Celulares e vou ajudar você com a troca. "
    "Qual aparelho está procurando?"
)
SEM_A_TROCA = "Olá! Sou da equipe da Loja Demo Celulares. Qual aparelho está procurando?"

PERGUNTA_REPETIDA = "Beleza, vou olhar aqui. Qual capacidade você prefere?"
SEM_PERGUNTA_REPETIDA = "Beleza, vou olhar aqui. Já adianto que tem unidades na loja."

ULTIMA_COM_VALOR = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00, como pré-análise, e a loja confirma "
    "com o aparelho em mãos. Quando você pretende comprar?"
)
VALOR_REPETIDO = (
    "Fechou, janeiro. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00, como pré-análise, "
    "e a loja confirma com o aparelho em mãos. Como você prefere pagar?"
)
# spec 079: o codigo tira so o aviso de pre-avaliacao; a frase do valor fica
VALOR_REPETIDO_SEM_O_AVISO = (
    "Fechou, janeiro. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00. "
    "Como você prefere pagar?"
)
SEM_VALOR_REPETIDO = "Fechou, janeiro. Como você prefere pagar?"


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _com(*verificadores: Any) -> GanchosTurno:
    return replace(ganchos_sem_troca_presumida(), verificadores=tuple(verificadores))


async def _cenario(
    roteiro: list[Any], ganchos: GanchosTurno, estado: EstadoAtendimento | None = None, **kw: Any
) -> Cenario:
    c = await criar_cenario(roteiro, ganchos=ganchos, **kw)
    inicial = estado or EstadoAtendimento()
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(inicial, nome_cliente="Marina"))
    return c


# --- troca presumida -------------------------------------------------------------------------


async def test_troca_presumida_na_cadeia_padrao_pede_reescrita_e_a_2a_versao_sai() -> None:
    """Substitui o caso real de 2026-12-02 com todos os ganchos: nada e cortado pelo codigo."""
    c = await _cenario(
        [texto(PRESUMIU_A_TROCA), texto(SEM_A_TROCA)], ganchos_sem_troca_presumida(reescrita=True)
    )
    await c.turno("ola")

    assert len(c.llm.chamadas) == 2
    nota = _texto(c.llm.chamadas[1].mensagens[-1])
    assert nota.startswith("[Sistema]") and "troca" in nota
    assert ("reescrita_pedida", {"faltas": ["troca_presumida"]}) in _eventos(c)
    assert c.canal.textos == [SEM_A_TROCA]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()
    assert "saida_corrigida" not in c.tipos_de_evento()


async def test_troca_presumida_que_a_reescrita_nao_resolve_sai_sem_corte_e_com_o_evento() -> None:
    c = await _cenario(
        [texto(PRESUMIU_A_TROCA), texto(PRESUMIU_A_TROCA)],
        ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.turno("ola")

    assert len(c.llm.chamadas) == 2  # uma reescrita so
    assert c.canal.textos == [PRESUMIU_A_TROCA]  # inteira: nem a oracao nem a frase sao cortadas
    assert ("conferencia_nao_cumprida", {"faltas": ["troca_presumida"]}) in _eventos(c)
    assert "saida_corrigida" not in c.tipos_de_evento()


# --- pergunta repetida -----------------------------------------------------------------------


def _ignorou_a_capacidade() -> EstadoAtendimento:
    return EstadoAtendimento(perguntas_anteriores=("capacidade",))


async def test_pergunta_repetida_pede_reescrita() -> None:
    c = await _cenario(
        [texto(PERGUNTA_REPETIDA), texto(SEM_PERGUNTA_REPETIDA)],
        _com(repeticao.falta),
        _ignorou_a_capacidade(),
    )
    await c.turno("passa a visão")

    assert ("reescrita_pedida", {"faltas": ["repeticao"]}) in _eventos(c)
    nota = _texto(c.llm.chamadas[1].mensagens[-1])
    assert "capacidade" in nota
    assert c.canal.textos == [SEM_PERGUNTA_REPETIDA]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()


async def test_pergunta_repetida_depois_da_reescrita_sai_inteira_com_o_evento() -> None:
    c = await _cenario(
        [texto(PERGUNTA_REPETIDA), texto(PERGUNTA_REPETIDA)],
        _com(repeticao.falta),
        _ignorou_a_capacidade(),
    )
    await c.turno("passa a visão")

    assert c.canal.textos == [PERGUNTA_REPETIDA]  # a pergunta nao e cortada
    assert ("conferencia_nao_cumprida", {"faltas": ["repeticao"]}) in _eventos(c)


# --- valor repetido --------------------------------------------------------------------------


async def test_valor_repetido_pede_reescrita_e_nao_e_cortado() -> None:
    c = await _cenario(
        [texto(VALOR_REPETIDO), texto(VALOR_REPETIDO)],
        _com(repeticao.falta),
        EstadoAtendimento(ultima_resposta_ia=ULTIMA_COM_VALOR),
    )
    await c.turno("mes que vem")

    assert ("reescrita_pedida", {"faltas": ["repeticao"]}) in _eventos(c)
    assert c.canal.textos == [VALOR_REPETIDO_SEM_O_AVISO]  # a frase do valor continua la
    assert ("conferencia_nao_cumprida", {"faltas": ["repeticao"]}) in _eventos(c)


async def test_valor_repetido_e_a_reescrita_sem_o_valor_sai_sem_evento() -> None:
    c = await _cenario(
        [texto(VALOR_REPETIDO), texto(SEM_VALOR_REPETIDO)],
        _com(repeticao.falta),
        EstadoAtendimento(ultima_resposta_ia=ULTIMA_COM_VALOR),
    )
    await c.turno("mes que vem")

    assert c.canal.textos == [SEM_VALOR_REPETIDO]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()


# --- sem volta para reescrever / varios verificadores / o evento so conta o que sai -----------


async def test_sem_volta_para_reescrever_o_evento_ainda_registra_a_falta() -> None:
    c = await _cenario([texto(PRESUMIU_A_TROCA)], _com(troca_presumida.falta), max_iteracoes=1)
    await c.turno("ola")

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [PRESUMIU_A_TROCA]
    assert "reescrita_pedida" not in c.tipos_de_evento()
    assert ("conferencia_nao_cumprida", {"faltas": ["troca_presumida"]}) in _eventos(c)


async def test_varias_faltas_no_mesmo_texto_vao_num_evento_so() -> None:
    ruim = "Vou ajudar você com a troca. Qual capacidade você prefere?"
    c = await _cenario(
        [texto(ruim), texto(ruim)],
        _com(troca_presumida.falta, repeticao.falta),
        _ignorou_a_capacidade(),
    )
    await c.turno("passa a visão")

    assert c.canal.textos == [ruim]
    assert (
        _eventos(c).count(
            ("conferencia_nao_cumprida", {"faltas": ["troca_presumida", "repeticao"]})
        )
        == 1
    )


async def test_texto_que_passa_na_conferencia_nao_grava_evento() -> None:
    c = await _cenario([texto(SEM_A_TROCA)], ganchos_sem_troca_presumida(reescrita=True))
    await c.turno("ola")

    assert c.canal.textos == [SEM_A_TROCA]
    assert "reescrita_pedida" not in c.tipos_de_evento()
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()
