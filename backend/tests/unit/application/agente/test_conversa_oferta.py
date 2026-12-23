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
from app.application.llm import BlocoTexto, MensagemLLM, ResultadoFerramenta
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
@pytest.mark.parametrize("liga", ["com o", "lembrando que o", "mas o"])
async def test_conversa_sem_o_aviso_de_pre_avaliacao(liga: str) -> None:
    """Spec 079 (caso de 2026-12-23, no simulador): a oferta e a ficha diziam "valor
    final confirmado na loja com o aparelho em mãos". O dono pediu para tirar de toda resposta: o
    sistema nao escreve, nao manda a IA dizer e, se ela disser, tira sem perder o valor nem a
    pergunta."""

    def a_ia_escreve_o_aviso(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        pronto = _resultado(mensagens, "texto_pronto")["texto_pronto"].rstrip(".")
        return texto(
            f"{pronto}, {liga} valor final confirmado na loja com o aparelho em mãos. {PERGUNTA}"
        )

    c = await _cenario(
        [
            *_ate_o_preco_dito(),
            _chama(("b1", "registrar_compra", EM_5X), ("b2", "calcular_proposta", None)),
            a_ia_escreve_o_aviso,
            _chama(("d1", "calcular_proposta", None)),
            texto("ficha enviada pelo sistema"),
        ]
    )
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    oferta = c.canal.textos[-1]
    parcela = _valor(await _estado(c), "valor_parcela")
    assert parcela in oferta and oferta.endswith(PERGUNTA), oferta
    assert "lembrando" not in oferta and " mas" not in oferta, oferta
    await c.turno("sim")
    ficha = c.canal.textos[-1]
    assert ficha.startswith(FICHA) and "Está tudo certo" in ficha, ficha

    recebido = " ".join(
        b.conteudo
        for chamada_llm in c.llm.chamadas
        for m in chamada_llm.mensagens
        for b in m.blocos
        if isinstance(b, ResultadoFerramenta)
    )
    for dito in (*c.canal.textos, recebido, _textos_do_sistema(c, 0)):
        for aviso in ("pré-avaliação", "aparelho em mãos", "confirmado na loja"):
            assert aviso not in dito, dito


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


QUAL_COR = "Você fica com o preto ou com o Mist Blue?"
PEDE_DESCONTO = ("c1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})


def _segue(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """A IA diante do resultado de `calcular_proposta`: pergunta a cor, repassa a oferta, ou deixa
    o sistema enviar a ficha."""
    if any(r.get("status") == "confirmar_cor" for r in resultados_json(mensagens[-1])):
        return texto(QUAL_COR)
    return _repassa_o_texto_pronto_ou_segue(mensagens)


def _ate_a_cor_mais_barata() -> list[Roteiro]:
    return [*_oferta_em_5x(), _chama(PEDE_DESCONTO), _repassa_o_texto_pronto]


async def _com_a_cor_oferecida(roteiro: list[Roteiro]) -> Cenario:
    c = await _cenario([*_ate_a_cor_mais_barata(), *roteiro])
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("tem desconto?")
    assert "Na cor Preto" in c.canal.textos[-1]
    assert (await _estado(c)).oferta is None
    return c


PROPOSTA: tuple[str, str, None] = ("d1", "calcular_proposta", None)


@pytest.mark.conversa
@pytest.mark.parametrize("no_meio", [False, True])
@pytest.mark.parametrize("fala", ["sim", "fechado", "vou levar"])
async def test_sim_a_cor_mais_barata_pergunta_a_cor(fala: str, no_meio: bool) -> None:
    """Revisão do PR #515: com a oferta do azul no ar, "tem desconto?" oferece o preto, e o "sim"
    trazia a ficha do azul. Decisão do dono (2026-12-22): o código não troca o aparelho, a IA
    confirma a cor antes de seguir. Vale também com outra pergunta no meio."""
    meio = [texto(f"Tem 1 ano de garantia do fabricante. {PERGUNTA}")] if no_meio else []
    c = await _com_a_cor_oferecida(
        [
            *meio,
            _chama(PROPOSTA),
            _segue,
            _chama(
                ("e1", "confirmar_item", {"sku": "IP17-256-PRETO"}),
                ("e2", "calcular_proposta", None),
            ),
            _repassa_o_texto_pronto,
        ]
    )
    if no_meio:
        await c.turno("tem garantia?")
    await c.turno(fala)
    assert c.canal.textos[-1] == QUAL_COR
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == "Mist Blue"
    assert estado.oferta is None and estado.confirmacao is None

    await c.turno("o preto")
    resposta = c.canal.textos[-1]
    assert (await _estado(c)).ficha.interesse.cor == "Preto"
    assert "na cor preto" in resposta.lower() and resposta.endswith(PERGUNTA), resposta
    assert FICHA not in resposta


PERGUNTA_DA_COR = "Qual cor você prefere: preto ou Mist Blue?"


@pytest.mark.conversa
@pytest.mark.parametrize("chama_a_proposta", [True, False])
@pytest.mark.parametrize(
    "sem_a_cor",
    ["Perfeito, vou seguir com o seu pedido.", f"Perfeito! {PERGUNTA}"],
)
async def test_a_pergunta_da_cor_e_o_objetivo_do_turno(
    chama_a_proposta: bool, sem_a_cor: str
) -> None:
    """Revisão do PR #515, rodada 4: a ficha já tinha aparelho, o decisor descartava a pergunta da
    cor e a IA lia "envie a ficha de confirmação". O objetivo é a pergunta com as duas cores, no
    estado e no resultado da ferramenta, e a resposta que não pergunta a cor é reescrita."""
    dos_resultados: list[dict[str, Any]] = []

    def vaga(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
        dos_resultados.extend(resultados_json(mensagens[-1]))
        return texto(sem_a_cor)

    c = await _com_a_cor_oferecida(
        [*([_chama(PROPOSTA)] if chama_a_proposta else []), vaga, texto(QUAL_COR)]
    )
    antes = len(c.llm.chamadas)
    await c.turno("sim")

    lido = "\n".join(
        b.texto
        for m in c.llm.chamadas[antes].mensagens
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    )
    objetivo = lido[lido.rindex("OBJETIVO DO TURNO") :]
    assert PERGUNTA_DA_COR in objetivo and "ficha de confirmação" not in objetivo, objetivo
    assert "ainda não disse com qual cor" in objetivo
    assert "ainda não foi oferecido" not in objetivo
    if chama_a_proposta:
        resultado = str(next(r for r in dos_resultados if r.get("status") == "confirmar_cor"))
        assert PERGUNTA_DA_COR in resultado and "ficha de confirmação" not in resultado, resultado
    pedido = " ".join(
        b.texto
        for m in c.llm.chamadas[-1].mensagens
        for b in m.blocos
        if isinstance(b, BlocoTexto) and b.texto.startswith("[Sistema]")
    )
    assert PERGUNTA_DA_COR in pedido, pedido
    assert c.canal.textos[-1] == QUAL_COR


@pytest.mark.conversa
async def test_pergunta_do_cliente_com_a_cor_em_duvida_nao_manda_enviar_a_ficha() -> None:
    """ "tem garantia?": a IA responde, a pergunta da cor é opcional e não há ordem de ficha."""
    resposta = "O vendedor confirma a garantia certinho pra você."
    c = await _com_a_cor_oferecida([texto(resposta)])
    antes = len(c.llm.chamadas)
    await c.turno("tem garantia?")
    lido = "\n".join(
        b.texto
        for m in c.llm.chamadas[antes].mensagens
        for b in m.blocos
        if isinstance(b, BlocoTexto)
    )
    objetivo = lido[lido.rindex("OBJETIVO DO TURNO") :]
    assert PERGUNTA_DA_COR in objetivo and "ficha de confirmação" not in objetivo, objetivo
    assert c.canal.textos[-1] == resposta
    assert len(c.llm.chamadas) == antes + 1


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["o mais barato", "esse mais em conta", "quero o mais barato"])
async def test_o_mais_barato_escolhe_a_cor_oferecida(fala: str) -> None:
    """Revisão do PR #515, rodada 4: à pergunta das duas cores, a resposta natural é o preço."""
    c = await _com_a_cor_oferecida(
        [
            _chama(PROPOSTA),
            _segue,
            _chama(
                ("e1", "confirmar_item", {"sku": "IP17-256-PRETO"}),
                ("e2", "calcular_proposta", None),
            ),
            _repassa_o_texto_pronto,
        ]
    )
    await c.turno("sim")
    await c.turno(fala)
    assert (await _estado(c)).ficha.interesse.cor == "Preto"
    resposta = c.canal.textos[-1]
    assert "na cor preto" in resposta.lower() and resposta.endswith(PERGUNTA), resposta


@pytest.mark.conversa
@pytest.mark.parametrize(
    "fala",
    ["prefiro o azul mesmo, tem garantia?", "quero o azul. tem garantia?", "não quero o preto"],
)
async def test_ficar_com_a_cor_da_ficha_encerra_a_outra(fala: str) -> None:
    """Revisão do PR #515, rodada 3: a recusa junto de uma pergunta se perdia, e "vou levar"
    trazia o preto."""
    c = await _com_a_cor_oferecida(
        [texto(f"Tem 1 ano de garantia do fabricante. {PERGUNTA}"), _chama(PROPOSTA), _segue]
    )
    await c.turno(fala)
    assert (await _estado(c)).cor_barata_oferecida is None

    await c.turno("vou levar")
    assert (await _estado(c)).ficha.interesse.cor == "Mist Blue"
    assert "preto" not in c.canal.textos[-1].lower()
    assert "5x de" in c.canal.textos[-1]


@pytest.mark.conversa
async def test_fecho_na_cor_da_ficha_vai_direto_para_a_ficha() -> None:
    c = await _com_a_cor_oferecida([_chama(PROPOSTA), _segue])
    await c.turno("fecho no azul em 5x")
    assert c.canal.textos[-1].startswith(FICHA) and "Mist Blue" in c.canal.textos[-1]


@pytest.mark.conversa
async def test_pedido_confirmado_nao_muda_com_a_cor_mais_barata() -> None:
    """Revisão do PR #515, rodada 3: com o azul fechado, "achei caro" oferecia o preto e "beleza"
    trocava o aparelho no resumo do vendedor."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            _chama(PROPOSTA),
            _segue,
            _chama(("e1", "confirmar_pedido", None)),
            *[texto("Combinado!")] * 6,
        ]
    )
    _com_o_preto_mais_barato(c)
    for fala in (PEDIDO, QUANTO_EM_5X, "sim", "sim"):
        await c.turno(fala)
    antes = await _estado(c)
    assert antes.pedido_confirmado and antes.ficha.interesse.cor == "Mist Blue"

    await c.turno("achei caro")
    await c.turno("beleza, até amanhã")
    depois = await _estado(c)
    assert depois.pedido_confirmado
    assert depois.ficha.interesse == antes.ficha.interesse
    assert depois.confirmacao == antes.confirmacao
    assert depois.cor_barata_oferecida is None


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
    """A IA não chama a ferramenta: o gancho acrescenta a cor, e o "sim" pede a cor."""
    c = await _cenario(
        [
            *_oferta_em_5x(),
            *[texto("Entendo, é um investimento mesmo.")] * 2,
            _chama(PROPOSTA),
            _segue,
        ]
    )
    _com_o_preto_mais_barato(c)
    await c.turno(PEDIDO)
    await c.turno(QUANTO_EM_5X)
    await c.turno("achei caro")
    assert "Na cor Preto" in c.canal.textos[-1], c.canal.textos[-1]
    assert (await _estado(c)).oferta is None

    await c.turno("sim")
    assert c.canal.textos[-1] == QUAL_COR
    assert (await _estado(c)).ficha.interesse.cor == "Mist Blue"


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


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["o preto é feio", "vi o preto na outra loja por 5000"])
async def test_citar_a_cor_nao_troca_o_aparelho(fala: str) -> None:
    c = await _com_a_cor_oferecida([_chama(PROPOSTA), _segue, *[texto(QUAL_COR)] * 2])
    await c.turno(fala)
    estado = await _estado(c)
    assert estado.ficha.interesse.cor == "Mist Blue"
    assert estado.oferta is None and estado.confirmacao is None


@pytest.mark.conversa
async def test_pergunta_de_preco_com_a_cor_em_duvida_diz_a_cor() -> None:
    """A pergunta do valor é respondida, e a oferta diz de qual cor ela é."""
    c = await _com_a_cor_oferecida([_chama(PROPOSTA), _segue])
    await c.turno("quanto fica em 10x?")
    resposta = c.canal.textos[-1]
    assert "na cor mist blue" in resposta.lower() and "10x de" in resposta, resposta
    assert FICHA not in resposta


@pytest.mark.conversa
async def test_confirmar_o_aparelho_da_ficha_encerra_a_duvida() -> None:
    """O cliente fica com o primeiro sem dizer a cor: a IA confirma o aparelho da ficha e a oferta
    sai, sem perguntar a cor para sempre."""
    c = await _com_a_cor_oferecida(
        [
            _chama(PROPOSTA),
            _segue,
            _chama(
                ("e1", "confirmar_item", {"sku": "IP17-256-AZUL"}),
                ("e2", "calcular_proposta", None),
            ),
            _repassa_o_texto_pronto,
        ]
    )
    await c.turno("sim")
    assert c.canal.textos[-1] == QUAL_COR

    await c.turno("o primeiro")
    estado = await _estado(c)
    assert estado.cor_barata_oferecida is None and estado.oferta is not None
    assert "na cor mist blue" in c.canal.textos[-1].lower()
