"""Spec 067 (EQ-523): os casos novos do eval de passo (origem `spec:067`) existem, cada um declara a
checagem `pergunta_no_conjunto` e tem mais de uma resposta boa na rubrica; o controle negativo
mostra que a checagem pega a pergunta fora do conjunto do objetivo com o objetivo real do caso.
"""

from __future__ import annotations

from dataclasses import replace

from app.adapters.outbound.llm.fake import FakeLLM
from evals.modelos import MensagemAgente, Transcricao
from evals.passo.caso import CasoPasso, carregar_casos, roteiro_do_caso
from evals.passo.checagens_turno import REGISTRO
from evals.passo.executor import ResultadoTurno, executar_passo

IDS = {
    "alternativas_capacidade_ou_data_t2",
    "alternativas_cartao_depois_do_preco_t4",
    "alternativas_troca_so_depois_do_preco_t2",
}


def _casos() -> dict[str, CasoPasso]:
    return {c.id: c for c in carregar_casos() if c.origem.startswith("spec:067")}


def test_os_tres_casos_da_spec_067_existem_e_sao_criticos() -> None:
    casos = _casos()
    assert set(casos) == IDS
    assert all(c.gravidade.value == "critico" for c in casos.values())


def test_todo_caso_declara_a_checagem_do_conjunto_e_uma_rubrica() -> None:
    for caso in _casos().values():
        assert any(c.nome == "pergunta_no_conjunto" for c in caso.checagens), caso.id
        assert any(c.nome == "uma_pergunta_por_mensagem" for c in caso.checagens), caso.id
        assert caso.rubrica, caso.id


def test_a_checagem_nova_nao_entra_nos_casos_antigos() -> None:
    """Ela so vale onde o caso a declara: os falsos positivos conhecidos do classificador
    ("quando", "novo") nao reprovam caso antigo."""
    antigos = [c for c in carregar_casos() if not c.origem.startswith("spec:067")]
    assert antigos
    assert not [c.id for c in antigos if any(x.nome == "pergunta_no_conjunto" for x in c.checagens)]


def test_o_caso_do_cartao_aceita_a_forma_de_pagamento_ou_a_troca() -> None:
    caso = _casos()["alternativas_cartao_depois_do_preco_t4"]
    assert any("cartão" in f for f in caso.entrada)
    texto = " ".join(c.descricao for c in caso.rubrica).lower()
    assert "como ele prefere pagar" in texto
    assert "troca" in texto


def test_o_caso_da_data_diz_que_mais_de_um_jeito_esta_certo() -> None:
    caso = _casos()["alternativas_capacidade_ou_data_t2"]
    assert any("segunda" in f for f in caso.entrada)
    assert "mais de um jeito" in " ".join(c.descricao for c in caso.rubrica).lower()


async def _rodar(caso: CasoPasso) -> ResultadoTurno:
    r = await executar_passo(caso, FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None
    return r


def _com_resposta(r: ResultadoTurno, texto: str) -> Transcricao:
    """O turno do caso com a fala da IA trocada: o objetivo e as ferramentas sao os reais."""
    eventos = tuple(
        replace(e, texto=texto) if isinstance(e, MensagemAgente) else e for e in r.turno.eventos
    )
    return replace(r.turno, eventos=eventos)


def _passou(r: ResultadoTurno, texto: str) -> bool:
    turno = _com_resposta(r, texto)
    return REGISTRO["pergunta_no_conjunto"](turno, turno, {}).passou


async def test_resposta_gravada_de_cada_caso_passa_na_checagem() -> None:
    for caso in _casos().values():
        r = await _rodar(caso)
        nomes = {c.nome for c in r.checagens if not c.passou}
        assert not nomes, (caso.id, nomes)


async def test_controle_negativo_troca_antes_do_preco_reprova() -> None:
    """O preco ainda nao saiu: a troca e o pagamento nao estao no conjunto do objetivo."""
    r = await _rodar(_casos()["alternativas_troca_so_depois_do_preco_t2"])
    assert _passou(r, "Já te passo o valor! Qual você prefere, novo ou seminovo?")
    assert not _passou(r, "Já te passo o valor! Você tem um aparelho para dar na troca?")
    assert not _passou(r, "Já te passo o valor! Como você prefere pagar, no Pix ou no cartão?")


async def test_alternativa_da_data_passa_e_assunto_livre_fora_do_conjunto_reprova() -> None:
    r = await _rodar(_casos()["alternativas_troca_so_depois_do_preco_t2"])
    # o objetivo do caso oferece a data como alternativa da condicao
    assert _passou(r, "Já te passo o valor! Pra quando você pensa em comprar?")
    assert not _passou(r, "Já te passo o valor! E qual a sua cor preferida?")


async def test_caso_do_cartao_reprova_a_data_fora_do_conjunto_e_aceita_a_troca() -> None:
    """O cliente trouxe a cor ("preto"): a pergunta da cor passa pela excecao do cliente (spec 068),
    entao o controle negativo e a data, que ele nao trouxe."""
    r = await _rodar(_casos()["alternativas_cartao_depois_do_preco_t4"])
    assert _passou(r, "Dá sim! Você tem algum aparelho pra dar na troca?")
    assert not _passou(r, "Dá sim! Pra quando você pensa em comprar?")
