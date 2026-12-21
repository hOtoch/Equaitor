"""Turno inteiro (spec 017, T3): a IA reescreve antes de o codigo colar a frase pronta.

Caso real de 2026-12-08 (PRD 017, itens 5 e 8): o preco pedido e a pergunta do proximo passo eram
colados pelo codigo e o texto deixava de soar como a IA. Agora o laco devolve o rascunho a IA com
uma nota do que faltou (uma reescrita por rodada); so se a segunda versao ainda falhar os ganchos
colam a frase pronta, como antes. O rascunho e a nota ficam so na memoria da rodada.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas, ResultadoFerramenta
from app.application.agente.turno import ContextoTurno, GanchosTurno
from app.application.llm import BlocoTexto, ErroLLM, MensagemLLM

from .apoio_preco import frase_do_preco
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

PEDIDO = "Boa tarde. Gostaria de informações sobre o iPhone 13 128 GB seminovo, valor à vista."
PRECO = {"modelo": "iPhone 13", "capacidade": "128GB", "condicao": "seminovo"}
RASCUNHO_SEM_VALOR = (
    "Boa tarde. O iPhone 13 seminovo de 128 GB está entre as últimas unidades. "
    "Você vai dar um aparelho usado na troca?"
)
PRIMEIRA_FALA = "Oi, boa tarde"
RASCUNHO_SEM_PERGUNTA = "Boa tarde! Seja bem-vindo à Loja Demo."
REESCRITA_COM_PERGUNTA = "Boa tarde! Seja bem-vindo à Loja Demo. Qual aparelho você procura?"


def _com_o_valor(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
    """A segunda versao da IA: traz o texto pronto da ferramenta, com as palavras dela."""
    ferramenta = next(
        r
        for m in reversed(msgs)
        if m.papel == "user"
        for r in resultados_json(m)
        if r.get("status")
    )
    return texto(f"Boa tarde! {frase_do_preco(ferramenta)}")


def _sem_o_valor(_msgs: list[MensagemLLM]) -> RespostaRoteirizada:
    return texto("Boa tarde! Ainda tenho esse modelo. Você vai dar um aparelho na troca?")


async def _preco(*depois: Any, **opcoes: Any) -> Cenario:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(RASCUNHO_SEM_VALOR),
            *depois,
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
        **opcoes,
    )
    await c.com_data_da_compra()
    return c


async def _com_nome(c: Cenario) -> None:
    """O nome ja e conhecido: o objetivo do turno vem da ficha, nao do nome (spec 052)."""
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, nome_cliente="Marina"))


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _tipos_corrigidos(c: Cenario) -> list[str]:
    return [p["tipo"] for t, p in _eventos(c) if t == "saida_corrigida"]


def _texto_da(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _preco_da_ferramenta(c: Cenario) -> dict[str, Any]:
    return resultados_json(c.llm.chamadas[1].mensagens[-1])[0]


def _valor_da_ferramenta(c: Cenario) -> str:
    """O Pix exato do resultado: a nota da reescrita o cita (spec 065: sem `texto_pronto`)."""
    return str(_preco_da_ferramenta(c)["preco_pix"])


# --- reescreve ---------------------------------------------------------------------------


async def test_reescreve_preco() -> None:
    c = await _preco(_com_o_valor)
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 3
    pronto = frase_do_preco(_preco_da_ferramenta(c))
    # a segunda versao sai como a IA escreveu: sem frase colada, o valor uma vez so
    assert c.canal.textos == [f"Boa tarde! {pronto}"]
    nota = c.llm.chamadas[2].mensagens[-1]
    rascunho = c.llm.chamadas[2].mensagens[-2]
    assert nota.papel == "user" and _texto_da(nota).startswith("[Sistema]")
    assert _valor_da_ferramenta(c) in _texto_da(nota)
    assert rascunho.papel == "assistant" and _texto_da(rascunho) == RASCUNHO_SEM_VALOR
    assert ("reescrita_pedida", {"faltas": ["preco_pedido"]}) in _eventos(c)
    assert "preco_acrescentado" not in _tipos_corrigidos(c)


async def test_reescreve_pergunta() -> None:
    c = await criar_cenario(
        [texto(RASCUNHO_SEM_PERGUNTA), texto(REESCRITA_COM_PERGUNTA)],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await _com_nome(c)
    await c.turno(PRIMEIRA_FALA)

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [REESCRITA_COM_PERGUNTA]
    nota = _texto_da(c.llm.chamadas[1].mensagens[-1])
    # spec 052: a pergunta cobrada e a do objetivo do turno (nome ja sabido, ficha vazia)
    assert nota.startswith("[Sistema]") and "Qual aparelho está procurando?" in nota
    assert ("reescrita_pedida", {"faltas": ["objetivo"]}) in _eventos(c)
    assert "pergunta_acrescentada" not in [t for t, _ in _eventos(c)]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_preco_e_pergunta_faltando_viram_uma_reescrita_so() -> None:
    """Dois verificadores falham no mesmo rascunho: uma reescrita, as duas faltas na nota."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto("Boa tarde! Ainda tenho esse modelo."),
            _com_o_valor,
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await _com_nome(c)
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 3
    assert ("reescrita_pedida", {"faltas": ["preco_pedido", "objetivo"]}) in _eventos(c)
    nota = _texto_da(c.llm.chamadas[2].mensagens[-1])
    # spec 052: o objetivo e recalculado depois do consultar_preco (o passo da troca)
    assert _valor_da_ferramenta(c) in nota and "para dar na troca?" in nota


# --- uma vez so e fallback ------------------------------------------------------------------


async def test_uma_vez_so() -> None:
    """A segunda versao ainda sem o valor: nao ha terceira chamada."""
    c = await _preco(_sem_o_valor)
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 3
    assert [t for t, _ in _eventos(c)].count("reescrita_pedida") == 1


async def test_falta_depois_da_reescrita_vira_conferencia_nao_cumprida() -> None:
    """Spec 059: a segunda versao ainda sem o valor sai como a IA escreveu (nada colado) e o turno
    grava `conferencia_nao_cumprida` com `preco_pedido`."""
    c = await _preco(_sem_o_valor)
    await c.turno(PEDIDO)

    assert c.canal.textos == [
        "Boa tarde! Ainda tenho esse modelo. Você vai dar um aparelho na troca?"
    ]
    assert "preco_acrescentado" not in _tipos_corrigidos(c)
    assert ("conferencia_nao_cumprida", {"faltas": ["preco_pedido"]}) in _eventos(c)


async def test_falha_llm_usa_rascunho() -> None:
    """Erro do LLM na reescrita: sai o rascunho da IA, sem valor colado, sem transferir ao
    vendedor."""
    c = await _preco(RespostaRoteirizada(erro=ErroLLM("fora do ar")))
    await c.turno(PEDIDO)

    assert c.canal.textos == [RASCUNHO_SEM_VALOR]
    assert "preco_acrescentado" not in _tipos_corrigidos(c)
    assert "erro_llm" not in [t for t, _ in _eventos(c)]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado is False


async def test_reescrita_vazia_usa_rascunho() -> None:
    c = await _preco(texto("   "))
    await c.turno(PEDIDO)

    assert c.canal.textos == [RASCUNHO_SEM_VALOR]


async def test_reescrita_pode_chamar_ferramenta() -> None:
    c = await _preco(
        # entrada diferente da 1a chamada: a igual, com o estado igual, seria repetida (spec 071)
        RespostaRoteirizada(chamadas=[chamada("t2", "consultar_preco", {**PRECO, "parcelas": 12})]),
        _com_o_valor,
    )
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 4
    assert c.canal.textos[0].startswith("Boa tarde! ")
    assert [t for t, _ in _eventos(c)].count("reescrita_pedida") == 1


async def test_sem_iteracao_sobrando_nao_reescreve() -> None:
    """Com `max_iteracoes` no limite a reescrita nao cabe: sai o rascunho da IA, sem colagem."""
    c = await _preco(max_iteracoes=2)
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [RASCUNHO_SEM_VALOR]
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]
    assert "limite_iteracoes" not in [t for t, _ in _eventos(c)]


# --- fora da transcricao -----------------------------------------------------------------------


async def test_rascunho_fora_da_transcricao() -> None:
    c = await _preco(_com_o_valor)
    await c.turno(PEDIDO)

    guardadas = await c.transcricao.listar(c.conversa_id)
    todos = "\n".join(_texto_da(m) for m in guardadas)
    assert RASCUNHO_SEM_VALOR not in todos
    assert "[Sistema]" not in todos
    ultima = guardadas[-1]
    assert ultima.papel == "assistant" and _texto_da(ultima) == c.canal.textos[0]
    # a ordem user/assistant continua valida
    papeis = [m.papel for m in guardadas if m.papel != "system"]
    assert all(a != b for a, b in zip(papeis, papeis[1:], strict=False))


# --- mensagem pronta ---------------------------------------------------------------------------

FECHAMENTO = "Fechado! Resumo do seu pedido: iPhone 13 128GB. Um vendedor continua com você."


class _CatalogoComFechamento(CatalogoFerramentas):
    async def executar(  # type: ignore[override]
        self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
    ) -> ResultadoFerramenta:
        return ResultadoFerramenta({"mensagem_ao_cliente": FECHAMENTO}, estado)


async def test_mensagem_pronta_nao_reescreve() -> None:
    async def sempre_falta(
        ctx: ContextoTurno, estado: EstadoAtendimento, texto_: str, resultados: Any
    ) -> str | None:
        return "falta tudo"

    c = await criar_cenario(
        [RespostaRoteirizada(chamadas=[chamada("t1", "fechar_acordo")]), texto("ok")],
        catalogo=_CatalogoComFechamento(),
        ganchos=GanchosTurno(verificadores=(sempre_falta,)),
    )
    await c.turno("fechado")

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [FECHAMENTO]
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]


async def test_verificador_que_levanta_excecao_nao_derruba_a_rodada() -> None:
    async def quebra(
        ctx: ContextoTurno, estado: EstadoAtendimento, texto_: str, resultados: Any
    ) -> str | None:
        raise RuntimeError("bug")

    c = await criar_cenario([texto("Oi!")], ganchos=GanchosTurno(verificadores=(quebra,)))
    await c.turno("oi")

    assert c.canal.textos == ["Oi!"]


# --- eventos do laco -----------------------------------------------------------------------------


async def test_eventos_do_laco() -> None:
    c = await criar_cenario(
        [
            texto("Temos o 13. Qual cor você prefere? Qual capacidade?"),
            texto("Anotado.\nAnotado.\nPosso ajudar em mais algo?"),
            texto("Tudo certo!"),
        ],
        ganchos=GanchosTurno(),
    )
    await c.turno("oi")
    # spec 052: a 2a pergunta nao e mais cortada; so o evento do objetivo conta
    assert c.canal.textos == ["Temos o 13. Qual cor você prefere? Qual capacidade?"]
    assert _tipos_corrigidos(c) == []

    await c.turno("ok")
    assert c.canal.textos[-1] == "Anotado.\nPosso ajudar em mais algo?"
    assert _tipos_corrigidos(c) == ["linha_repetida"]

    await c.turno("beleza")  # texto limpo: nenhum evento novo
    assert _tipos_corrigidos(c) == ["linha_repetida"]


# --- pos-revisao do PR #321 ------------------------------------------------------------------


async def test_reescrita_que_chama_ferramenta_na_penultima_volta_entrega_o_rascunho() -> None:
    """#322: a reescrita chamou ferramenta e o laco acabou; sai o rascunho da IA (spec 059: sem
    valor colado), nao a mensagem de limite."""
    c = await _preco(
        RespostaRoteirizada(chamadas=[chamada("t2", "consultar_preco", PRECO)]),
        max_iteracoes=3,
    )
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 3
    assert c.canal.textos == [RASCUNHO_SEM_VALOR]
    assert "preco_acrescentado" not in _tipos_corrigidos(c)


RASCUNHO_REPETIDO = (
    "Boa tarde. O iPhone 13 seminovo de 128 GB está disponível.\n"
    "Boa tarde. O iPhone 13 seminovo de 128 GB está disponível.\n"
    "Você vai dar um aparelho na troca?"
)


async def test_correcao_do_rascunho_rejeitado_nao_fica_no_rastro() -> None:
    """#323: o rascunho tinha uma linha repetida (tirada pelo codigo), mas quem saiu foi a
    reescrita limpa; o evento `linha_repetida` do rascunho nao vai para o rastro."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(RASCUNHO_REPETIDO),
            _com_o_valor,
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    assert len(c.llm.chamadas) == 3
    assert "linha_repetida" not in _tipos_corrigidos(c)


async def test_correcao_do_rascunho_entregue_fica_no_rastro() -> None:
    """#323: a reescrita falhou e saiu o rascunho: a correcao dele e registrada."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(RASCUNHO_REPETIDO),
            RespostaRoteirizada(erro=ErroLLM("fora do ar")),
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    assert _tipos_corrigidos(c).count("linha_repetida") == 1
