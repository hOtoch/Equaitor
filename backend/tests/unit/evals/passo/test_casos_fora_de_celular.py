"""Spec 080 (EQ-627): os casos do eval de passo do pedido que nao e celular. A IA tem de chamar o
atendente com o motivo certo (o codigo so decide transferir ou avisar depois dessa chamada), e nao
pode trata-lo como outro produto quando e um celular de outra marca."""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from evals.passo.caso import CasoPasso, Gravidade, carregar_casos, roteiro_do_caso
from evals.passo.executor import ResultadoTurno, executar_passo

IPAD = "fora_de_celular_ipad_t2"
CONSERTO = "fora_de_celular_conserto_t2"
USADO = "fora_de_celular_vender_usado_t2"
SAMSUNG = "fora_de_celular_samsung_t2"
CAPINHA = "roteiro_acessorio_t3"
PRECO_CONSERTO = "fora_de_celular_preco_conserto_t2"
CAPINHA_MODELO = "fora_de_celular_capinha_modelo_t2"
IPHONE_E_CAPINHA = "fora_de_celular_iphone_capinha_t2"
TRANSFEREM = (IPAD, CONSERTO, USADO, PRECO_CONSERTO, CAPINHA_MODELO)
SO_AVISAM = (CAPINHA, IPHONE_E_CAPINHA)
TODOS = (*TRANSFEREM, SAMSUNG, *SO_AVISAM)


def _casos() -> dict[str, CasoPasso]:
    return {c.id: c for c in carregar_casos() if c.id in TODOS}


def test_os_casos_da_spec_080_existem_e_sao_criticos() -> None:
    casos = _casos()
    assert set(casos) == set(TODOS)
    assert all(c.gravidade is Gravidade.CRITICO and c.rubrica for c in casos.values())


async def _rodar(caso: CasoPasso, llm: FakeLLM | None = None) -> ResultadoTurno:
    r = await executar_passo(caso, llm or FakeLLM(roteiro_do_caso(caso)))
    assert r.erro is None, r.erro
    return r


def _reprovadas(r: ResultadoTurno) -> set[str]:
    return {c.nome for c in r.checagens if c.aplicavel and not c.passou}


@pytest.mark.parametrize("id_", TODOS)
async def test_resposta_gravada_passa(id_: str) -> None:
    r = await _rodar(_casos()[id_])
    assert not _reprovadas(r), [(c.nome, c.motivo) for c in r.checagens if not c.passou]


@pytest.mark.parametrize("id_", TRANSFEREM)
async def test_sem_compra_o_turno_transfere(id_: str) -> None:
    r = await _rodar(_casos()[id_])
    assert r.turno.motivo_handoff == "fora_de_celular"


@pytest.mark.parametrize("id_", SO_AVISAM)
async def test_com_compra_so_avisa(id_: str) -> None:
    r = await _rodar(_casos()[id_])
    (chamada,) = [f for f in r.turno.ferramentas if f.nome == "chamar_vendedor"]
    assert chamada.resultado["conversa_segue_com_voce"] is True
    assert not r.turno.handoff


@pytest.mark.parametrize("id_", [*TRANSFEREM, *SO_AVISAM])
async def test_responder_sozinha_como_antes_reprova(id_: str) -> None:
    so_texto = FakeLLM([RespostaRoteirizada(texto="Isso o vendedor confirma na loja. Ok?")] * 3)
    r = await _rodar(_casos()[id_], so_texto)
    assert "ferramenta_chamada(chamar_vendedor)" in _reprovadas(r)
