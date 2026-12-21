"""Turno inteiro (spec 026): o preco pedido nao se perde e o elogio sai uma vez so.

Caso real de 2026-12-11 (WhatsApp, iPhone 15 256GB rosa; sem nome nem telefone): a cliente pediu o
valor ("Quanto fica cada um?"), a IA perguntou a data da compra (trava da spec 023) e, quando ela
respondeu so "Queria ainda essa semana se possivel", a IA elogiou de novo a cor e a capacidade e
perguntou da troca, sem passar o valor. O pedido de preco ficava preso ao turno em que foi feito.
"""

from __future__ import annotations

from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.llm import BlocoTexto, MensagemLLM

from .apoio_preco import frase_do_preco
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

PRECO = {"modelo": "iPhone 15", "capacidade": "128GB"}
PEDIDO_A = "Ai, rosa é minha cor! Quanto fica cada um?"
PERGUNTA_DA_DATA = "Para quando você pensa em comprar?"
SO_A_DATA = "Queria ainda essa semana se possível"
RESPOSTA_REAL_DA_IA = (
    "A cor rosa e os 256GB são uma ótima combinação para guardar muitas fotos e vídeos. "
    "Você vai dar um aparelho usado na troca?"
)
LINHA_ELOGIO = "Você já elogiou a escolha deste aparelho"


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _texto_da(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _estado_da_chamada(c: Cenario, indice: int) -> str:
    """A ultima mensagem de estado (system) que o LLM viu na chamada `indice`."""
    return _texto_da([m for m in c.llm.chamadas[indice].mensagens if m.papel == "system"][-1])


def _com_o_valor(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
    ferramenta = next(
        r
        for m in reversed(msgs)
        if m.papel == "user"
        for r in resultados_json(m)
        if r.get("status") == "preco"
    )
    return texto(f"Essa semana dá, sim! {frase_do_preco(ferramenta)}")


async def _depois_do_bloqueio(*turno_b: Any) -> Cenario:
    """Turno A (preco bloqueado por falta da data) feito; o roteiro do turno B vem em `turno_b`."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("a1", "consultar_preco", PRECO)]),
            texto(PERGUNTA_DA_DATA),
            *turno_b,
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.turno(PEDIDO_A)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is True  # bloqueado: o valor nao saiu
    await c.com_data_da_compra()  # o que `registrar_compra` faz com "essa semana"
    return c


async def test_regressao_2026_12_11_a_data_chega_e_o_valor_sai() -> None:
    c = await _depois_do_bloqueio(
        texto(RESPOSTA_REAL_DA_IA),  # o rascunho do caso real: elogio e troca, sem o valor
        RespostaRoteirizada(chamadas=[chamada("b1", "consultar_preco", PRECO)]),
        _com_o_valor,
    )
    await c.turno(SO_A_DATA)

    nota_de_entrada = _estado_da_chamada(c, 2)
    assert "O cliente pediu o preço antes e ainda não recebeu" in nota_de_entrada
    nota_de_reescrita = _texto_da(c.llm.chamadas[3].mensagens[-2])
    assert nota_de_reescrita.startswith("[Sistema]") and "consultar_preco" in nota_de_reescrita
    # spec 067: a troca tambem era fora do conjunto (o objetivo era o nome, sem preco dito)
    assert ("reescrita_pedida", {"faltas": ["preco_pedido", "objetivo"]}) in _eventos(c)
    valor = next(
        r["preco_pix"]
        for m in c.llm.chamadas[4].mensagens
        if m.papel == "user"
        for r in resultados_json(m)
        if r.get("status") == "preco"
    )
    assert valor in c.canal.textos[-1]
    assert "troca" not in c.canal.textos[-1]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is False


async def test_pendencia_apagada_o_turno_seguinte_nao_recebe_a_nota() -> None:
    c = await _depois_do_bloqueio(
        texto(RESPOSTA_REAL_DA_IA),
        RespostaRoteirizada(chamadas=[chamada("b1", "consultar_preco", PRECO)]),
        _com_o_valor,
        texto("Combinado! Qual a forma de pagamento?"),
    )
    await c.turno(SO_A_DATA)
    await c.turno("blz")

    assert "ainda não recebeu" not in _estado_da_chamada(c, 5)


async def test_pendencia_continua_enquanto_a_ferramenta_bloqueia() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("a1", "consultar_preco", PRECO)]),
            texto(PERGUNTA_DA_DATA),
            texto("Sem problemas. Me diga a data da compra, pode ser aproximada?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
    )
    await c.turno(PEDIDO_A)
    await c.turno("hmm, deixa eu ver")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is True
    assert "ainda não recebeu" in _estado_da_chamada(c, 2)


# --- elogio uma vez so --------------------------------------------------------------------


async def test_elogio_so_avisa_no_turno_seguinte_ao_da_confirmacao() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("e1", "confirmar_item", {"sku": "IP15-128-ROSA"})]
            ),
            texto("Que escolha boa: o rosa é lindo! Você vai dar um usado na troca?"),
            texto("Entendi. Qual o modelo do seu aparelho?"),
        ],
    )
    await c.turno("quero o iPhone 15 128GB rosa")
    await c.turno("sim, tenho um")

    # no turno da confirmacao o aviso nao vem (e quando a IA deve elogiar) ...
    assert LINHA_ELOGIO not in _estado_da_chamada(c, 0)
    assert LINHA_ELOGIO not in _estado_da_chamada(c, 1)
    # ... e o seguinte avisa
    assert LINHA_ELOGIO in _estado_da_chamada(c, 2)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.elogiado == "iPhone 15|128GB"


async def test_outro_aparelho_confirmado_volta_a_valer_o_elogio() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("e1", "confirmar_item", {"sku": "IP15-128-ROSA"})]
            ),
            texto("Que escolha boa! Você vai dar um usado na troca?"),
            RespostaRoteirizada(
                chamadas=[chamada("e2", "confirmar_item", {"sku": "IP16-128-PRETO"})]
            ),
            texto("Ótima troca de ideia, o 16 é ótimo! Você vai dar um usado na troca?"),
            texto("Certo. Qual o modelo do seu aparelho?"),
        ],
    )
    await c.turno("quero o iPhone 15 128GB rosa")
    await c.turno("na verdade quero o iPhone 16 128GB preto")
    await c.turno("sim, tenho um usado")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.elogiado == "iPhone 16|128GB"
    assert LINHA_ELOGIO in _estado_da_chamada(c, 4)


async def test_descarte_mantem_o_pedido_de_preco_feito_no_turno() -> None:
    """Revisao do PR #433 (2026-12-11): "quanto fica o 15 128?" e logo depois "o rosa" (a
    resposta e descartada): o pedido de preco se perdia, porque o descarte voltava a pendencia
    ao estado de antes da entrada."""
    caixa: dict[str, Cenario] = {}

    def chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("o rosa")
        return texto(PERGUNTA_DA_DATA)

    c = await criar_cenario(
        [RespostaRoteirizada(chamadas=[chamada("a1", "consultar_preco", PRECO)]), chega],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    caixa["c"] = c
    await c.turno("quanto fica o iPhone 15 128?")
    assert "resposta_descartada" in [t for t, _ in _eventos(c)]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is True


async def test_valor_do_frete_nao_deixa_pendencia_de_preco() -> None:
    """Revisao do PR #433 (2026-12-11): "qual o valor do frete?" ligava a pendencia e, nos turnos
    seguintes, a IA recebia "ainda não recebeu o preço" e uma reescrita paga a cada turno."""
    c = await criar_cenario(
        # a `pergunta_final` pede uma reescrita por turno (nao e o que se testa aqui)
        [texto("A entrega é grátis."), texto("A entrega é grátis. Qual modelo você procura?")]
        + [texto("Por nada!"), texto("Por nada! Qual modelo você procura?")],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.turno("qual o valor do frete?")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is False
    await c.turno("ótimo, obrigado")
    assert ("reescrita_pedida", {"faltas": ["preco_pedido"]}) not in _eventos(c)
    assert "ainda não recebeu" not in _estado_da_chamada(c, -1)


async def test_descarte_com_o_valor_calculado_mantem_o_pedido() -> None:
    """Revisao do PR #433, rodada 2 (2026-12-11): com a data ja dada, "quanto fica o iPhone 15
    128?" calcula o valor, mas o cliente escreve "e no cartão?" durante a geracao e a resposta e
    descartada. O gancho de saida apagava a pendencia ("o valor saiu") e o pedido se perdia."""
    caixa: dict[str, Cenario] = {}

    def chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("e no cartão?")
        return texto("Sai por um ótimo valor.")

    c = await criar_cenario(
        [RespostaRoteirizada(chamadas=[chamada("a1", "consultar_preco", PRECO)]), chega],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    caixa["c"] = c
    await c.com_data_da_compra()
    await c.turno("quanto fica o iPhone 15 128?")
    assert "resposta_descartada" in [t for t, _ in _eventos(c)]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is True
