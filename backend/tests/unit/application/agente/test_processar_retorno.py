"""A frase de retorno da IA (M21, #222; spec 054): e um FATO no estado do turno, sem colagem.

Spec 054: o codigo nao cola mais a frase na resposta. O gancho `retorno.antes` poe o fato e a frase
na mensagem de estado; a conferencia (`retorno.falta`) pede uma reescrita se a resposta nao diz
nada do retorno; a `frase_retorno` so e consumida quando a resposta e entregue (e fica se a resposta
for descartada porque o cliente escreveu de novo).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import retorno
from app.application.llm import BlocoTexto, MensagemLLM

from .apoio_processar import Cenario, criar_cenario, ganchos_sem_troca_presumida, texto

FRASE = "O vendedor está ocupado agora; enquanto isso eu sigo com você."
SEM_O_RETORNO = "Claro! Qual modelo?"
COM_O_RETORNO = "Voltei por aqui, sigo com você. Qual modelo você procura?"


def _conferindo_o_retorno() -> Any:
    """So o verificador do retorno ligado: os outros nao entram na conta do roteiro."""
    return replace(ganchos_sem_troca_presumida(), verificadores=(retorno.falta,))


async def _com_frase(roteiro: list[Roteiro], *, conferir: bool = False) -> Cenario:
    c = await criar_cenario(roteiro, ganchos=_conferindo_o_retorno() if conferir else None)
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)
    )
    return c


def _estado_do_turno(c: Cenario, chamada: int = 0) -> str:
    mensagens = [m for m in c.llm.chamadas[chamada].mensagens if m.papel == "system"]
    return "\n".join(b.texto for b in mensagens[-1].blocos if isinstance(b, BlocoTexto))


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


async def test_o_fato_vai_no_estado_do_turno_e_a_resposta_sai_sem_colagem() -> None:
    c = await _com_frase([texto(SEM_O_RETORNO), texto("Temos sim. Quer ver?")])

    await c.turno("oi, tem iphone 16?")
    await c.turno("quero o 16")

    estado_do_turno = _estado_do_turno(c)
    assert "reassumiu o atendimento" in estado_do_turno and FRASE in estado_do_turno
    # a resposta sai como a IA escreveu (nada colado), e a frase e consumida na entrega
    assert c.canal.textos == [SEM_O_RETORNO, "Temos sim. Quer ver?"]
    assert FRASE not in _estado_do_turno(c, 1)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.frase_retorno is None
    assert estado.ia_retornou is True


async def test_sem_a_frase_a_conferencia_pede_reescrita_e_a_2a_versao_sai() -> None:
    c = await _com_frase([texto(SEM_O_RETORNO), texto(COM_O_RETORNO)], conferir=True)

    await c.turno("oi, tem iphone 16?")

    assert len(c.llm.chamadas) == 2
    nota = _texto(c.llm.chamadas[1].mensagens[-2])
    assert nota.startswith("[Sistema]") and FRASE in nota
    assert ("reescrita_pedida", {"faltas": ["retorno"]}) in _eventos(c)
    assert c.canal.textos == [COM_O_RETORNO]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno is None


async def test_reescrita_que_nao_resolve_sai_sem_colagem_e_com_o_evento() -> None:
    c = await _com_frase([texto(SEM_O_RETORNO), texto(SEM_O_RETORNO)], conferir=True)

    await c.turno("oi, tem iphone 16?")

    assert c.canal.textos == [SEM_O_RETORNO]  # nada colado, nada cortado
    assert ("conferencia_nao_cumprida", {"faltas": ["retorno"]}) in _eventos(c)
    # a frase e consumida na entrega mesmo assim: nao fica cobrando para sempre
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno is None


async def test_sem_volta_para_reescrever_tambem_grava_o_evento() -> None:
    """Sem iteracao sobrando a reescrita nao cabe; a falta ainda assim fica registrada."""
    c = await criar_cenario(
        [texto(SEM_O_RETORNO)], ganchos=_conferindo_o_retorno(), max_iteracoes=1
    )
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, EstadoAtendimento(ia_retornou=True, frase_retorno=FRASE)
    )

    await c.turno("oi, tem iphone 16?")

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [SEM_O_RETORNO]
    assert "reescrita_pedida" not in c.tipos_de_evento()
    assert ("conferencia_nao_cumprida", {"faltas": ["retorno"]}) in _eventos(c)


async def test_resposta_descartada_mantem_a_frase_para_a_proxima_rodada() -> None:
    caixa: dict[str, Cenario] = {}

    def chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("e aceita pix?")
        return RespostaRoteirizada(texto="Temos o iPhone 16.")

    c = await _com_frase([chega, texto("Voltei por aqui. Aceitamos pix, sim. Quer ver?")])
    caixa["c"] = c

    await c.turno("oi, tem iphone 16?")

    assert c.canal.textos == []  # descartada: nada saiu
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno == FRASE
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()

    await c.caso(c.conversa_id)

    # a frase ainda estava no estado: o fato voltou para a mensagem de estado da proxima rodada
    assert FRASE in _estado_do_turno(c, 1)
    assert c.canal.textos == ["Voltei por aqui. Aceitamos pix, sim. Quer ver?"]
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).frase_retorno is None
