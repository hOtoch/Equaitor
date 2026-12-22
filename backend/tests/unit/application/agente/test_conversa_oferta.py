"""A oferta vem antes da ficha (spec 077, EQ-612), na conversa inteira.

Caso real de 2026-12-22 (simulador, anonimizado): iPhone 17 256 GB azul (Mist Blue) lacrado, troca
de um iPhone 13 Pro Max 128 GB sem danos com 89% de bateria, compra na semana seguinte, preço já
dito no Pix e em 12x. Depois disso:

- "quanto fica em 5x?" recebeu a ficha inteira, pedindo a confirmação do pedido;
- "se eu comprar a vista voces fazem um desconto?" foi respondido em 5x, com "R$ 50,00 de
  desconto" (no Pix o preço caía só R$ 47,50);
- "mas e a vista?" recebeu outra ficha.

Ferramentas, ganchos e verificadores reais; LLM fake.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.ficha import TipoPagamento
from app.domain.valores import Dinheiro
from app.domain.valores_conferidos import valores_da_resposta
from app.infra.seed_data.preco import PRECO

from .apoio_ferramentas import item
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

PERGUNTA = "Vamos prosseguir com essa oferta?"
FICHA = "Confere seu pedido:"
PEDIDO = (
    "quero o iphone 17 256gb azul lacrado. tenho um iphone 13 pro max 128gb pra dar na troca, "
    "sem nenhum dano, bateria 89%. vou comprar semana que vem. quanto fica?"
)
QUANTO_EM_5X = "quanto fica em 5x?"
DESCONTO_A_VISTA = "se eu comprar a vista voces fazem um desconto?"
E_A_VISTA = "mas e a vista?"

INTERESSE = {"modelo": "iPhone 17", "capacidade": "256GB", "cor": "Mist Blue"}
USADO = {
    "tem_troca": True,
    "modelo": "iPhone 13 Pro Max",
    "capacidade": "128GB",
    "tela_danificada": False,
    "traseira_danificada": False,
    "carcaca_marcada": False,
    "bateria_pct": 89,
    "camera_ok": True,
    "outros_defeitos": [],
    "peca_trocada": False,
}
SEMANA_QUE_VEM = {
    "data_prevista": "2026-11-27",
    "tipo_pagamento": None,
    "parcelas": None,
    "bandeira": None,
    "entrada": None,
}
EM_5X = {**SEMANA_QUE_VEM, "tipo_pagamento": "credito", "parcelas": 5}
NO_PIX = {**SEMANA_QUE_VEM, "tipo_pagamento": "pix"}


def _chama(*chamadas: tuple[str, str, dict[str, Any] | None]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(i, nome, dados) for i, nome, dados in chamadas])


def _resultado(mensagens: list[MensagemLLM], chave: str) -> dict[str, Any]:
    return next(r for r in resultados_json(mensagens[-1]) if chave in r)


def _o_preco(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """A IA diz o preço no Pix e em 12x, como na conversa real."""
    preco = _resultado(mensagens, "cartao")
    cartao = preco["cartao"]
    return texto(
        f"No Pix fica {preco['preco_pix']} ou {cartao['parcelas']}x de "
        f"{cartao['valor_parcela']} no cartão. Como você prefere pagar?"
    )


def _repassa_o_texto_pronto(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    return texto(f"{_resultado(mensagens, 'texto_pronto')['texto_pronto']} {PERGUNTA}")


def _repassa_o_texto_pronto_ou_segue(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """Com a oferta, repassa; com a ficha, o sistema troca o texto por ela."""
    if any("texto_pronto" in r for r in resultados_json(mensagens[-1])):
        return _repassa_o_texto_pronto(mensagens)
    return texto("ficha enviada pelo sistema")


def _ate_o_preco_dito() -> list[Roteiro]:
    return [
        _chama(
            ("a1", "registrar_interesse", INTERESSE),
            ("a2", "consultar_estoque", INTERESSE),
            ("a3", "registrar_usado", USADO),
            ("a4", "registrar_compra", SEMANA_QUE_VEM),
            ("a5", "consultar_preco", INTERESSE),
        ),
        _o_preco,
    ]


def _oferta_em_5x() -> list[Roteiro]:
    return [
        *_ate_o_preco_dito(),
        _chama(("b1", "registrar_compra", EM_5X), ("b2", "calcular_proposta", None)),
        _repassa_o_texto_pronto,
    ]


async def _cenario(roteiro: list[Roteiro]) -> Cenario:
    """A loja do caso: até 12x, 5% de desconto no Pix e o aparelho no estoque."""
    c = await criar_cenario(roteiro, ganchos=ganchos_padrao_sem_abertura())
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [item("IP17-256-AZUL", "iPhone 17", 256, "Mist Blue", 6299)]
    await c.amb.casos.atualizar_preco(
        c.loja_id,
        replace(
            PRECO,
            max_parcelas=12,
            desconto_pix_tipo="percentual",
            desconto_pix_valor=Decimal(5),
        ),
    )
    return c


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


def _valor(estado: EstadoAtendimento, chave: str) -> str:
    assert estado.oferta is not None
    return str(estado.oferta["proposta"]["forma_escolhida"][chave])


def _textos_do_sistema(c: Cenario, desde: int) -> str:
    return " ".join(
        b.texto
        for chamada_llm in c.llm.chamadas[desde:]
        for m in chamada_llm.mensagens
        if m.papel == "system"
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    )


@pytest.mark.conversa
async def test_oferta_antes_da_ficha() -> None:
    """O caso de 2026-12-22 repetido: oferta em 5x, oferta à vista com o desconto (sem dizer de
    quanto), "sim", e só então a ficha no Pix; só outro "sim" confirma o pedido."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "à vista"})),
            _repassa_o_texto_pronto,
            _chama(("d1", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
            _chama(("e1", "confirmar_pedido", None)),
            texto("Combinado!"),
        ]
    )
    await c.turno(PEDIDO)
    preco_dito = c.canal.textos[-1]
    assert "No Pix fica R$" in preco_dito and "12x de" in preco_dito

    await c.turno(QUANTO_EM_5X)
    oferta_5x = c.canal.textos[-1]
    assert "5x de" in oferta_5x and oferta_5x.endswith(PERGUNTA), oferta_5x
    assert FICHA not in oferta_5x and "tudo certo" not in oferta_5x
    assert (await _estado(c)).confirmacao is None

    antes = len(c.llm.chamadas)
    await c.turno(DESCONTO_A_VISTA)
    a_vista = c.canal.textos[-1]
    estado = await _estado(c)
    no_pix = _valor(estado, "valor_a_vista")
    assert estado.ficha.pagamento.tipo is TipoPagamento.PIX
    assert no_pix in a_vista and a_vista.endswith(PERGUNTA), a_vista
    assert "5x" not in a_vista and FICHA not in a_vista
    assert "R$ 50,00" not in a_vista and "R$ 47,50" not in a_vista
    # o à vista com o desconto sai abaixo do que foi dito antes dele
    assert Dinheiro.de(no_pix).valor < valores_da_resposta(preco_dito)[0]
    nota = _textos_do_sistema(c, antes)
    assert "perguntou à vista (Pix)" in nota and "Não diga de quanto é o desconto" in nota

    await c.turno("sim")
    ficha = c.canal.textos[-1]
    assert ficha.startswith(FICHA) and no_pix in ficha and "5x" not in ficha, ficha
    assert not (await _estado(c)).pedido_confirmado

    await c.turno("sim")
    assert (await _estado(c)).pedido_confirmado
    assert not any("R$ 50,00" in t for t in c.canal.textos)


@pytest.mark.conversa
@pytest.mark.parametrize("a_ia_corrige", [True, False], ids=["reescreve", "ignora_a_reescrita"])
async def test_a_vista_responde_so_o_pix(a_ia_corrige: bool) -> None:
    """Oferta em 5x e "mas e a vista?": a resposta traz o valor no Pix, sem ficha. A IA que escreve
    sem o valor e sem a pergunta recebe o pedido de reescrita; se ignorar, o código põe o valor
    (a pergunta nunca é colada, spec 052)."""
    sem_valor = "No Pix também dá pra fazer, e costuma compensar."
    pronto: list[str] = []

    def vaga(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        pronto.append(_resultado(mensagens, "texto_pronto")["texto_pronto"])
        return texto(sem_valor)

    def reescrita(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        return texto(f"{pronto[0]} {PERGUNTA}" if a_ia_corrige else sem_valor)

    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "registrar_compra", NO_PIX), ("c2", "calcular_proposta", None)),
            vaga,
            reescrita,
        ]
    )
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)

    antes = len(c.llm.chamadas)
    await c.turno(E_A_VISTA)

    resposta = c.canal.textos[-1]
    estado = await _estado(c)
    no_pix = _valor(estado, "valor_a_vista")
    assert no_pix in resposta, resposta
    assert "5x" not in resposta and FICHA not in resposta
    assert estado.confirmacao is None
    pedido_de_reescrita = " ".join(
        b.texto
        for m in c.llm.chamadas[-1].mensagens
        for b in m.blocos
        if isinstance(b, BlocoTexto) and b.texto.startswith("[Sistema]")
    )
    assert no_pix in pedido_de_reescrita and PERGUNTA in pedido_de_reescrita
    assert len(c.llm.chamadas) == antes + 3  # ferramentas, resposta e uma reescrita
    if a_ia_corrige:
        assert resposta.endswith(PERGUNTA)
    else:
        assert resposta == f"{sem_valor} {pronto[0]}"


def _com_o_preto_mais_barato(c: Cenario) -> None:
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id].append(item("IP17-256-PRETO", "iPhone 17", 256, "Preto", 6000))


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("fala", "cor"),
    [
        ("sim", "Preto"),
        ("fechado", "Preto"),
        ("quero o preto", "Preto"),
        ("não, prefiro o azul", "Mist Blue"),
        ("fecho no azul em 5x", "Mist Blue"),
    ],
)
async def test_sim_a_cor_mais_barata_nao_aceita_a_oferta_antiga(fala: str, cor: str) -> None:
    """Revisão do PR #515: com a oferta do azul no ar, "tem desconto?" oferece o preto; o "sim"
    trazia a ficha do azul, no preço antigo. Agora leva ao preto, com oferta nova."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
            _repassa_o_texto_pronto,
            _chama(("d1", "calcular_proposta", None)),
            _repassa_o_texto_pronto_ou_segue,
        ]
    )
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    do_azul = _valor(await _estado(c), "valor_parcela")

    await c.turno("tem desconto?")
    assert "Na cor Preto" in c.canal.textos[-1]
    assert (await _estado(c)).oferta is None

    await c.turno(fala)
    resposta = c.canal.textos[-1]
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == cor
    if cor == "Preto":
        assert FICHA not in resposta and resposta.endswith(PERGUNTA), resposta
        assert _valor(estado, "valor_parcela") != do_azul
        assert estado.confirmacao is None
    elif fala.startswith("fecho"):
        assert resposta.startswith(FICHA) and "Mist Blue" in resposta  # valor do azul ja dito
    else:
        assert FICHA not in resposta and _valor(estado, "valor_parcela") == do_azul


@pytest.mark.conversa
async def test_quanto_deram_de_desconto_nao_libera_outro() -> None:
    """Tabela do PRD 077 (revisão do PR #515): a pergunta sobre o desconto já dado liberava mais um
    degrau. Mesmo com a IA chamando a ferramenta, o valor não muda."""
    ja_e_o_final = "Esse valor já é o final, com a melhor condição que consigo."
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "à vista"})),
            _repassa_o_texto_pronto,
            _chama(("d1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "x"})),
            texto(f"{ja_e_o_final} {PERGUNTA}"),
        ]
    )
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno(DESCONTO_A_VISTA)
    antes = await _estado(c)
    chamadas = len(c.llm.chamadas)

    await c.turno("quanto vocês deram de desconto?")
    depois = await _estado(c)
    assert depois.desconto == antes.desconto
    assert depois.oferta == antes.oferta
    assert c.canal.textos[-1] == f"{ja_e_o_final} {PERGUNTA}"
    assert len(c.llm.chamadas) == chamadas + 2  # sem pedido de reescrita
    assert "o valor que você já passou é o final" in _textos_do_sistema(c, chamadas)


@pytest.mark.conversa
async def test_cor_mais_barata_pelo_gancho_tambem_derruba_a_oferta() -> None:
    """A IA não chama a ferramenta: o gancho acrescenta a cor, e o "sim" vale para ela."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            *[texto("Entendo, é um investimento mesmo.")] * 2,
            _chama(("d1", "calcular_proposta", None)),
            _repassa_o_texto_pronto_ou_segue,
        ]
    )
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("achei caro")
    assert "Na cor Preto" in c.canal.textos[-1], c.canal.textos[-1]
    assert (await _estado(c)).oferta is None

    await c.turno("sim")
    assert (await _estado(c)).ficha.interesse.cor == "Preto"
    assert FICHA not in c.canal.textos[-1] and c.canal.textos[-1].endswith(PERGUNTA)


async def test_cor_mais_barata_descartada_devolve_a_oferta() -> None:
    """A mensagem com a cor não saiu (o cliente escreveu no meio): a oferta que ele viu vale."""
    caixa: list[Cenario] = []

    def _o_cliente_escreve(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa[0].cliente_diz("oi?")
        return _repassa_o_texto_pronto(mensagens)

    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
            _o_cliente_escreve,
        ]
    )
    caixa.append(c)
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    antes = await _estado(c)

    await c.turno("tem desconto?")
    assert "resposta_descartada" in c.tipos_de_evento()
    depois = await _estado(c)
    assert antes.oferta is not None and depois.oferta == antes.oferta
    assert depois.cor_barata_oferecida is None


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["fecho em 10 hoje", "pode ser em 10 né", "sim, em 10 pra mim"])
async def test_outras_parcelas_nao_aceitam_a_oferta_em_5x(fala: str) -> None:
    """Revisão do PR #515, rodada 2: saía a ficha em 5x; o certo é a oferta em 10x."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "calcular_proposta", None)),
            _repassa_o_texto_pronto_ou_segue,
        ]
    )
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno(fala)
    resposta = c.canal.textos[-1]
    assert "10x de" in resposta and resposta.endswith(PERGUNTA), resposta
    assert FICHA not in resposta


def _com_pergunta_no_meio(resposta_do_meio: str) -> list[Roteiro]:
    return [
        *_oferta_em_5x(),
        _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
        _repassa_o_texto_pronto,
        texto(resposta_do_meio),
        _chama(("d1", "calcular_proposta", None)),
        _repassa_o_texto_pronto_ou_segue,
    ]


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["vou levar", "fecho", "sim", "quero o preto"])
async def test_cor_mais_barata_segue_em_aberto_depois_de_outra_pergunta(fala: str) -> None:
    """Revisão do PR #515, rodada 2: com "tem garantia?" no meio, "vou levar" trazia a ficha do
    azul, no preço antigo. A cor oferecida vale até o cliente aceitar, recusar ou ouvir outra."""
    c = await _cenario(_com_pergunta_no_meio(f"Tem 1 ano de garantia do fabricante. {PERGUNTA}"))
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("tem desconto?")
    await c.turno("tem garantia?")
    assert (await _estado(c)).cor_barata_oferecida is not None

    await c.turno(fala)
    resposta = c.canal.textos[-1]
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == "Preto"
    assert FICHA not in resposta and resposta.endswith(PERGUNTA), resposta
    assert "na cor preto" in resposta.lower(), resposta
    assert estado.cor_barata_oferecida is None


@pytest.mark.conversa
@pytest.mark.parametrize(
    "fala", ["o preto é feio", "vi o preto na outra loja por 5000", "quanto fica em 10x?"]
)
async def test_citar_a_cor_nao_troca_o_aparelho(fala: str) -> None:
    """Sem aceite, o aparelho não muda, a ficha não sai, e a oferta diz de que cor ela é."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})),
            _repassa_o_texto_pronto,
            _chama(("d1", "calcular_proposta", None)),
            _repassa_o_texto_pronto_ou_segue,
            *[texto(f"Certo. {PERGUNTA}")] * 2,
        ]
    )
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("tem desconto?")
    await c.turno(fala)
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == "Mist Blue"
    assert estado.confirmacao is None
    if "10x" in fala:
        assert "na cor mist blue" in c.canal.textos[-1].lower(), c.canal.textos[-1]


@pytest.mark.conversa
async def test_sim_a_outro_assunto_nao_troca_a_cor() -> None:
    """A última pergunta da IA foi da troca: o "sim" responde a ela, não à cor."""
    c = await _cenario(
        _com_pergunta_no_meio("Tem 1 ano de garantia. Você tem outro aparelho para dar na troca?")
    )
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("tem desconto?")
    await c.turno("tem garantia?")
    await c.turno("sim")
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == "Mist Blue" and estado.confirmacao is None
