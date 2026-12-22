"""`liberar_desconto`: brinde so anota, sem transbordo; acima do teto continua passando."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.agente.ferramentas.preco import _a_vista
from app.application.config.entradas import EntradaPagamento
from app.domain.ficha import TipoPagamento
from app.domain.proximo_passo import Passo
from app.domain.valores import Dinheiro
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    ITENS_PADRAO,
    USADO_EXEMPLO,
    Ambiente,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()


async def _com_ficha(amb: Ambiente, interesse: dict[str, Any] = INTERESSE_16) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", interesse),
        ("consultar_estoque", interesse),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    return estado


def _brinde(motivo: str) -> dict[str, Any]:
    return {"pedido": "brinde_ou_beneficio", "motivo": motivo}


async def test_brinde_anota_sem_transbordo() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", _brinde("quer uma capinha"), estado)
    assert not r.erro
    assert not r.estado.handoff_solicitado and r.estado.negociacao is None
    assert r.estado.brindes_pedidos == ("quer uma capinha",)
    assert r.estado.desconto.liberado == Dinheiro.zero()
    assert r.conteudo["status"] == "ok" and "fechar" in r.conteudo["mensagem"]


async def test_brinde_repetido_nao_duplica_e_novo_brinde_acumula() -> None:
    amb = await criar_ambiente()
    estado, _ = await amb.seq(
        VAZIO,
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("quer uma capinha")),
        ("liberar_desconto", _brinde("e um fone de brinde")),
    )
    assert estado.brindes_pedidos == ("quer uma capinha", "e um fone de brinde")
    assert not estado.handoff_solicitado


async def test_brinde_nao_mexe_no_desconto_ja_liberado() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    d = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"}, estado
    )
    liberado = d.estado.desconto.liberado
    assert liberado > Dinheiro.zero()
    r = await na_rodada(amb, "r3").rodar("liberar_desconto", _brinde("uma capinha"), d.estado)
    assert r.estado.desconto.liberado == liberado and not r.estado.handoff_solicitado


async def test_desconto_acima_do_teto_continua_passando_ao_vendedor() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    teto = (await amb.casos.obter_preco(amb.loja_id)).politica.teto  # type: ignore[union-attr]
    for n in range(10):
        r = await na_rodada(amb, f"r{n + 2}").rodar(
            "liberar_desconto", {"pedido": "mais_desconto", "motivo": "quer mais"}, estado
        )
        assert not r.erro
        estado = r.estado
        if estado.handoff_solicitado:
            break
    assert estado.handoff_solicitado and estado.motivo_handoff == "negociacao"
    assert estado.negociacao is not None and estado.negociacao["motivo"] == "acima_do_teto"
    assert estado.desconto.liberado == teto


# --- cor mais barata antes dos degraus (spec 023) -------------------------------------------------

CHAVE_16 = "iPhone 16|128GB|novo"
ROSA_MAIS_BARATA = item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4630)
PRETO_MOSTRADO = {"sku": "IP16-128-PRETO", "preco_pix": "4830.00"}
PEDIR_DESCONTO = {"pedido": "mais_desconto", "motivo": "achou caro"}
INTERESSE_PRETO = {**INTERESSE_16, "cor": "Preto"}


async def _com_cor_barata() -> Ambiente:
    return await criar_ambiente([*ITENS_PADRAO, ROSA_MAIS_BARATA])


async def _pronto_rosa(amb: Ambiente) -> str:
    a_vista = await _a_vista(amb.ctx, Dinheiro.de(4630))
    return f"Na cor Rosa ele sai por *{a_vista}* à vista."


def _preco_mostrado(estado: EstadoAtendimento, **mudancas: Any) -> EstadoAtendimento:
    return replace(estado, preco_mostrado=PRETO_MOSTRADO, **mudancas)


async def test_desconto_oferece_cor_barata_antes() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert not r.erro
    assert r.conteudo["cor_mais_barata_oferecida"] is True
    assert r.conteudo["texto_pronto"] == await _pronto_rosa(amb)
    assert r.conteudo["cor"] == "Rosa" and r.conteudo["chave"] == CHAVE_16
    assert "desconto_liberado_agora" not in r.conteudo and "mensagem_ao_cliente" not in r.conteudo
    assert r.estado.oferta_cor_barata_feita == (CHAVE_16,)
    assert r.estado.desconto.liberado == Dinheiro.zero() and not r.estado.handoff_solicitado


async def test_desconto_segue_o_degrau_depois_da_oferta() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    oferta = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    r = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, oferta.estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]
    assert r.estado.desconto.liberado > Dinheiro.zero()
    assert r.estado.oferta_cor_barata_feita == (CHAVE_16,)


async def test_antes_da_ficha_a_oferta_vem_antes_do_degrau() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(VAZIO)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert r.conteudo["cor_mais_barata_oferecida"] is True
    assert not r.estado.desconto_pedido_antes
    # spec 024: com o preco mostrado o degrau sai na hora, sem esperar a ficha
    degrau = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, r.estado)
    assert "negociacao_adiada" not in degrau.conteudo
    assert degrau.estado.desconto.liberado == Dinheiro.de(50)
    assert not degrau.estado.desconto_pedido_antes


async def test_preco_ja_da_cor_mais_barata_segue_o_fluxo_atual() -> None:
    amb = await _com_cor_barata()
    rosa = {"sku": "IP16-128-ROSA", "preco_pix": "4630.00"}
    estado = replace(await _com_ficha(amb, INTERESSE_PRETO), preco_mostrado=rosa)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]
    assert r.estado.oferta_cor_barata_feita == ()


async def test_sem_preco_mostrado_segue_o_fluxo_atual() -> None:
    amb = await _com_cor_barata()
    estado = await _com_ficha(amb, INTERESSE_PRETO)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert "cor_mais_barata_oferecida" not in r.conteudo
    assert r.conteudo["desconto_liberado_agora"]


async def test_brinde_nao_dispara_a_oferta_de_cor() -> None:
    amb = await _com_cor_barata()
    estado = _preco_mostrado(await _com_ficha(amb, INTERESSE_PRETO))
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", _brinde("uma capinha"), estado)
    assert r.conteudo.get("brinde_anotado") is True
    assert r.estado.oferta_cor_barata_feita == ()


# --- desconto antes da ficha e teto em % (spec 024) ----------------------------------------------

ITEM_5000 = item("IP17-256-AZUL", "iPhone 17", 256, "Azul", 5000)
MOSTRADO_5000 = {"sku": "IP17-256-AZUL", "preco_pix": "5000.00"}
INTERESSE_17 = {"modelo": "iPhone 17", "capacidade": "256GB", "cor": "Azul"}


def _teto_pct(amb: Ambiente, pct: str) -> None:
    """A loja informou o desconto maximo em % do preco (a config chega pela #406)."""
    original = amb.casos.obter_preco

    async def obter(loja_id: Any) -> Any:
        config = await original(loja_id)
        return replace(config, politica=replace(config.politica, teto_pct=Decimal(pct)))

    amb.casos.obter_preco = obter  # type: ignore[method-assign]


async def test_desconto_antes_da_ficha_com_preco_mostrado() -> None:
    """Rodada 4 (2026-12-09): com o preco do iPhone ja mostrado e a ficha incompleta, a IA disse
    "vejo o desconto quando a ficha estiver pronta" 5 vezes. Agora o degrau sai na hora."""
    amb = await criar_ambiente()
    estado = replace(VAZIO, preco_mostrado=PRETO_MOSTRADO)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert not r.erro
    assert "negociacao_adiada" not in r.conteudo
    assert not r.estado.desconto_pedido_antes
    assert r.estado.desconto.liberado == Dinheiro.de(50)
    assert r.conteudo["desconto_liberado_agora"] == str(Dinheiro.de(50))
    # spec 029: a vista e a parcela (sem troca avaliada, sobre o preco cheio)
    assert r.conteudo["texto_pronto"].startswith(
        f"Consigo melhorar pra você: sai por *{Dinheiro.de(4780)}* à vista ou até "
    )
    assert "no cartão" in r.conteudo["texto_pronto"]
    assert "mensagem_ao_cliente" not in r.conteudo
    assert not r.estado.handoff_solicitado


async def test_segundo_pedido_antes_da_ficha_soma_o_degrau() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, preco_mostrado=PRETO_MOSTRADO)
    um = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    dois = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, um.estado)
    assert dois.estado.desconto.liberado == Dinheiro.de(100)
    assert dois.conteudo["texto_pronto"].startswith(
        f"Consigo melhorar pra você: sai por *{Dinheiro.de(4730)}* à vista ou até "
    )


async def test_degraus_com_teto_percentual() -> None:
    """Teto 3% de um aparelho de R$ 5.000 = R$ 150: degraus de 50, 100 e 150 e, no 4o pedido,
    o vendedor (sem ficha: o preco ja foi mostrado)."""
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    _teto_pct(amb, "3")
    estado = replace(VAZIO, preco_mostrado=MOSTRADO_5000)
    liberados = []
    for n in range(3):
        r = await na_rodada(amb, f"r{n + 2}").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
        assert not r.erro and not r.estado.handoff_solicitado
        estado = r.estado
        liberados.append(estado.desconto.liberado)
    assert liberados == [Dinheiro.de(50), Dinheiro.de(100), Dinheiro.de(150)]
    quarto = await na_rodada(amb, "r5").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert quarto.estado.handoff_solicitado and quarto.estado.motivo_handoff == "negociacao"
    assert quarto.conteudo["passou_ao_vendedor"] is True
    negociacao = quarto.estado.negociacao
    assert negociacao is not None and negociacao["motivo"] == "acima_do_teto"
    assert negociacao["liberado"] == str(Dinheiro.de(150))
    assert negociacao["teto"] == str(Dinheiro.de(150))


async def test_teto_percentual_vale_na_proposta() -> None:
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    _teto_pct(amb, "3")
    estado = await _com_ficha(amb, INTERESSE_17)
    for n in range(3):
        r = await na_rodada(amb, f"r{n + 2}").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
        assert not r.erro and not r.estado.handoff_solicitado
        estado = r.estado
    assert estado.desconto.liberado == Dinheiro.de(150)  # o teto em reais seria R$ 100
    quarto = await na_rodada(amb, "r5").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert quarto.estado.handoff_solicitado
    assert quarto.estado.negociacao is not None
    assert quarto.estado.negociacao["teto"] == str(Dinheiro.de(150))


async def test_sem_pct_vale_o_teto_em_reais_antes_da_ficha() -> None:
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    estado = replace(VAZIO, preco_mostrado=MOSTRADO_5000)
    for n in range(2):
        r = await na_rodada(amb, f"r{n + 2}").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
        estado = r.estado
    assert estado.desconto.liberado == Dinheiro.de(100)
    terceiro = await na_rodada(amb, "r4").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert terceiro.estado.handoff_solicitado
    assert terceiro.estado.negociacao is not None
    assert terceiro.estado.negociacao["teto"] == str(Dinheiro.de(100))


async def test_pedido_de_desconto_na_primeira_ficha_respeita_o_pct() -> None:
    """Sem preco mostrado o pedido fica anotado; a primeira ficha traz o degrau (regra atual)."""
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    _teto_pct(amb, "3")
    antes = await na_rodada(amb, "r1").rodar("liberar_desconto", PEDIR_DESCONTO, VAZIO)
    assert antes.conteudo["negociacao_adiada"] is True and antes.estado.desconto_pedido_antes


async def test_proposta_com_teto_percentual_ainda_pode_negociar_acima_do_teto_em_reais() -> None:
    """Integracao do M35: com R$ 100 liberados, o teto em reais (R$ 100) dizia que nao dava mais
    para negociar; com 3% de R$ 5.000 o teto e R$ 150 e a proposta ainda pode negociar."""
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    _teto_pct(amb, "3")
    estado = await _com_ficha(amb, INTERESSE_17)
    for n in range(2):
        estado = (
            await na_rodada(amb, f"r{n + 2}").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
        ).estado
    r = await na_rodada(amb, "r9").rodar("calcular_proposta", {}, estado)
    assert not r.erro
    assert r.conteudo["pode_negociar_mais"] is True


async def test_desconto_do_aparelho_caro_nao_passa_do_teto_do_aparelho_barato() -> None:
    """Revisao do PR #410 (2026-12-11): R$ 150 liberados com o iPhone de R$ 5.000 mostrado (teto
    3%) e o cliente fecha um iPhone 12 de R$ 1.999: a proposta aplicava os R$ 150 (7,5%) e dizia
    "limitado ao teto da loja". O negociado fica no teto do aparelho da proposta (R$ 59,97)."""
    amb = await criar_ambiente([*ITENS_PADRAO, ITEM_5000])
    _teto_pct(amb, "3")
    estado = replace(VAZIO, preco_mostrado=MOSTRADO_5000)
    for n in range(3):
        estado = (
            await na_rodada(amb, f"r{n + 2}").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
        ).estado
    assert estado.desconto.liberado == Dinheiro.de(150)
    interesse = {
        "modelo": "iPhone 12",
        "capacidade": "128GB",
        "cor": "Preto",
        "condicao": "seminovo",
    }
    estado, rs = await amb.seq(
        estado,
        ("registrar_interesse", interesse),
        ("consultar_estoque", interesse),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    assert rs[-1].conteudo["desconto"]["negociado"] == str(Dinheiro.de("59.97"))


# --- desconto com a ficha no ar: sem reenviar a ficha (spec 028, T5) ------------------------------

PIX_HOJE = {
    **dict.fromkeys(COMPRA_HOJE_12X),
    "data_prevista": "2026-11-20",
    "tipo_pagamento": "pix",
}
SEM_USADO = {"tem_troca": False}


async def _ficha_pix(amb: Ambiente) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", INTERESSE_16),
        ("consultar_estoque", INTERESSE_16),
        ("registrar_usado", SEM_USADO),
        ("registrar_compra", PIX_HOJE),
        ("calcular_proposta", {}),
    )
    assert estado.confirmacao is not None
    return estado


async def test_desconto_com_a_ficha_no_ar_nao_refaz_a_ficha() -> None:
    """Caso de 2026-12-11: a cliente pediu um valor com a ficha no ar e a IA reenviou a ficha
    inteira com R$ 100 de desconto. Agora sai uma frase com o valor novo, sem ficha; a pergunta de
    aceite e o passo `ACEITA_OFERTA` (spec 052)."""
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert not r.erro, r.conteudo
    assert "mensagem_ao_cliente" not in r.conteudo
    assert r.estado.desconto.liberado == Dinheiro.de(50)
    assert r.estado.ficha_desatualizada is True
    assert not r.estado.pedido_confirmado and not r.estado.handoff_solicitado
    assert r.conteudo["texto_pronto"] == (
        f"Consigo melhorar pra você: à vista no Pix fica *{Dinheiro.de(4780)}*."
    )
    assert r.passo is not None and r.passo.passo is Passo.ACEITA_OFERTA
    assert r.conteudo["desconto_liberado_agora"] == str(Dinheiro.de(50))
    # o aceite da ficha antiga cai: ela nao vale para o valor novo
    assert r.estado.confirmacao is None


async def test_segundo_desconto_com_a_ficha_no_ar_diz_o_total() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    um = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    dois = await na_rodada(amb, "r3").rodar("liberar_desconto", PEDIR_DESCONTO, um.estado)
    assert dois.estado.ficha_desatualizada is True
    assert dois.conteudo["texto_pronto"] == (
        f"Consigo melhorar pra você: à vista no Pix fica *{Dinheiro.de(4730)}*."
    )


async def test_desconto_com_a_ficha_no_ar_no_cartao_diz_a_parcela() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)  # 12x no cartao, com troca
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    novo = await na_rodada(amb, "r3").rodar("calcular_proposta", {}, r.estado)
    forma = novo.conteudo["forma_escolhida"]
    assert f"{forma['parcelas']}x de" in r.conteudo["texto_pronto"]
    assert forma["valor_parcela"] in r.conteudo["texto_pronto"]
    assert "Vamos prosseguir com essa oferta" not in r.conteudo["texto_pronto"]
    assert "mensagem_ao_cliente" not in r.conteudo


async def test_aceite_do_desconto_gera_a_ficha_final_uma_vez() -> None:
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    desconto = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    # o aceite antes da ficha nova nunca fecha o pedido
    recusado = await na_rodada(amb, "r3", "sim, fechado").rodar(
        "confirmar_pedido", {}, desconto.estado
    )
    assert recusado.erro and "calcular_proposta" in recusado.conteudo["erro"]
    assert not recusado.estado.pedido_confirmado

    ficha = await na_rodada(amb, "r3", "sim, fechado").rodar(
        "calcular_proposta", {}, desconto.estado
    )
    assert not ficha.erro
    assert ficha.estado.ficha_desatualizada is False
    assert ficha.estado.confirmacao is not None and ficha.estado.confirmacao["rodada"] == "r3"
    assert "mensagem_ao_cliente" in ficha.conteudo
    assert str(Dinheiro.de(4780)) in ficha.conteudo["mensagem_ao_cliente"]

    # o "sim" a essa ficha, numa rodada seguinte, segue para o fechamento
    ok = await na_rodada(amb, "r4", "sim").rodar("confirmar_pedido", {}, ficha.estado)
    assert not ok.erro and ok.estado.pedido_confirmado


async def test_ficha_igual_nao_fica_desatualizada() -> None:
    """Pedido de desconto recusado (acima do teto) nao desatualiza a ficha."""
    amb = await criar_ambiente()
    estado = await _ficha_pix(amb)
    estado = replace(estado, ficha_desatualizada=False)
    teto = (await amb.casos.obter_preco(amb.loja_id)).politica.teto  # type: ignore[union-attr]
    estado = replace(estado, desconto=replace(estado.desconto, liberado=teto))
    r = await na_rodada(amb, "r2").rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert r.estado.handoff_solicitado
    assert r.estado.ficha_desatualizada is False


# --- spec 077: o desconto sai na forma que o cliente perguntou ------------------------------

A_VISTA_COM_DESCONTO = "se eu comprar à vista vocês fazem um desconto?"


async def _sem_pix(amb: Ambiente) -> None:
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=False,
            aceita_debito=atual.formas.debito,
            aceita_credito=atual.formas.credito,
            chave_pix_tipo=None,
            chave_pix=None,
            chave_pix_favorecido=None,
        ),
    )


async def _desconto_com_fala(
    amb: Ambiente, estado: EstadoAtendimento, fala: str, rodada: str = "r2"
) -> ResultadoFerramenta:
    r = await na_rodada(amb, rodada, fala).rodar("liberar_desconto", PEDIR_DESCONTO, estado)
    assert not r.erro, r.conteudo
    return r


async def test_desconto_a_vista_com_o_cartao_na_ficha_traz_so_o_pix() -> None:
    """Caso real de 2026-12-22 (simulador): com o valor em parcelas no ar, "se eu comprar à vista
    vocês fazem um desconto?" foi respondido de novo no cartão."""
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)  # 12x no cartao
    r = await _desconto_com_fala(amb, estado, A_VISTA_COM_DESCONTO)

    texto = r.conteudo["texto_pronto"]
    assert texto.startswith("Consigo melhorar pra você: à vista no Pix fica *")
    assert "x de" not in texto and "cartão" not in texto and "de desconto" not in texto
    assert r.estado.ficha.pagamento.tipo is TipoPagamento.PIX
    assert r.estado.ficha.pagamento.parcelas is None
    assert r.estado.oferta is not None and r.estado.oferta["rodada"] == "r2"
    assert r.estado.oferta["proposta"] == r.estado.ultima_proposta
    assert r.estado.confirmacao is None and r.estado.ficha_desatualizada

    ficha = await na_rodada(amb, "r3", "vamos").rodar("calcular_proposta", {}, r.estado)
    assert str(ficha.conteudo.get("mensagem_ao_cliente", "")).startswith("Confere seu pedido:")
    assert "à vista no Pix" in ficha.conteudo["mensagem_ao_cliente"]


async def test_desconto_em_10x_grava_as_parcelas_perguntadas() -> None:
    amb = await criar_ambiente()
    r = await _desconto_com_fala(amb, await _com_ficha(amb), "faz um desconto em 10x?")

    assert r.estado.ficha.pagamento.parcelas == 10
    assert r.conteudo["texto_pronto"].startswith("Consigo melhorar pra você: fica 10x de ")


async def test_loja_que_nao_aceita_pix_segue_a_forma_da_ficha() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    await _sem_pix(amb)
    r = await _desconto_com_fala(amb, estado, A_VISTA_COM_DESCONTO)

    assert r.estado.ficha.pagamento == estado.ficha.pagamento
    assert r.conteudo["texto_pronto"].startswith("Consigo melhorar pra você: fica 12x de ")


async def test_desconto_com_a_oferta_no_ar_vira_oferta_nova() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    oferta = await na_rodada(amb, "r2", "quanto fica?").rodar(
        "calcular_proposta", {}, replace(estado, confirmacao=None)
    )
    assert oferta.conteudo["status"] == "oferta"
    r = await _desconto_com_fala(amb, oferta.estado, "tem como melhorar?", "r3")

    assert r.passo is not None and r.passo.passo is Passo.ACEITA_OFERTA
    assert r.estado.oferta is not None and r.estado.oferta["rodada"] == "r3"
    assert not r.estado.ficha_desatualizada  # ele ainda nao tinha visto a ficha
    ficha = await na_rodada(amb, "r4", "vamos").rodar("calcular_proposta", {}, r.estado)
    assert str(ficha.conteudo.get("mensagem_ao_cliente", "")).startswith("Confere seu pedido:")


async def test_forma_registrada_antes_do_desconto_nao_tira_a_proposta_do_ar() -> None:
    """A IA pode registrar o Pix (a oferta cai com a ficha) antes de pedir o desconto."""
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    pix = replace(estado.ficha.pagamento, tipo=TipoPagamento.PIX, parcelas=None, bandeira=None)
    sem_oferta = replace(
        estado, ficha=replace(estado.ficha, pagamento=pix), confirmacao=None, oferta=None
    )
    r = await _desconto_com_fala(amb, sem_oferta, "e à vista, tem desconto?")

    assert r.estado.oferta is not None
    assert r.conteudo["texto_pronto"].startswith("Consigo melhorar pra você: à vista no Pix fica ")
