"""Gancho `valores` (spec 065, EQ-501): o valor em reais da resposta precisa de origem.

Origem permitida: o resultado das ferramentas do turno, `valores_ditos`, o que o cliente disse
(`valores_do_cliente` e as falas do turno), o orcamento da ficha, `preco_mostrado` e
`ultima_proposta`. Valor sem origem: o verificador pede a reescrita; se continuar, a saida troca a
resposta pela `frase_reserva` da ferramenta (com a pergunta da IA) ou tira a frase do valor.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.agente.turno import ContextoTurno, ResultadoEntrada, valores
from app.application.config.modelos import PerfilLoja
from app.domain.dinheiro import Dinheiro

RESERVA = "O iPhone 15 128GB lacrado sai por *R$ 4.199,00* à vista no Pix, ou 12x de R$ 399,90."


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or ("quanto custa o iPhone 15?",),
        hoje=date(2026, 12, 19),
        agora=datetime(2026, 12, 19, 15, 0, tzinfo=UTC),
    )


def _preco(**mudancas: Any) -> dict[str, Any]:
    saida: dict[str, Any] = {
        "status": "preco",
        "preco_pix": "4199.00",
        "cartao": {"parcelas": 12, "valor_parcela": "399.90"},
        FRASE_RESERVA: RESERVA,
    }
    saida.update(mudancas)
    return {"nome": "consultar_preco", "entrada": {}, "saida": saida, "erro": False}


# --- verificador `falta` ---------------------------------------------------------------------


async def test_valor_da_ferramenta_passa() -> None:
    texto = "Sai por R$ 4.199,00 no Pix, ou 12x de R$ 399,90. Qual cor você prefere?"
    assert await valores.falta(_ctx(), EstadoAtendimento(), texto, [_preco()]) is None


async def test_valor_arredondado_falta_e_a_nota_traz_os_valores_certos() -> None:
    texto = "Sai por R$ 4.200,00 no Pix. Qual cor você prefere?"
    nota = await valores.falta(_ctx(), EstadoAtendimento(), texto, [_preco()])
    assert nota is not None
    assert "R$ 4.200,00" in nota
    assert "R$ 4.199,00" in nota and "R$ 399,90" in nota


async def test_sem_valor_na_resposta_nao_falta_nada() -> None:
    texto = "O iPhone 15 de 128GB, em 12x, tem bateria em 87%. Que horas você passa? Às 14:30?"
    assert await valores.falta(_ctx(), EstadoAtendimento(), texto, [_preco()]) is None


async def test_valor_sem_nenhuma_ferramenta_falta() -> None:
    nota = await valores.falta(_ctx(), EstadoAtendimento(), "Sai por R$ 4.199,00.", [])
    assert nota is not None


async def test_orcamento_dito_pelo_cliente_neste_turno_passa() -> None:
    texto = "Entendi, com R$ 4.000,00 a gente encontra uma opção. Qual cor você prefere?"
    ctx = _ctx("meu orçamento é 4000")
    assert await valores.falta(ctx, EstadoAtendimento(), texto, []) is None


async def test_preco_do_concorrente_dito_neste_turno_passa() -> None:
    texto = "Entendo, o outro lugar está em R$ 3.899,90. Posso olhar o que consigo fazer."
    ctx = _ctx("na outra loja está R$ 3.899,90")
    assert await valores.falta(ctx, EstadoAtendimento(), texto, []) is None


async def test_valor_do_cliente_de_turno_anterior_passa() -> None:
    estado = EstadoAtendimento(valores_do_cliente=("4000.00",))
    texto = "Dentro dos seus R$ 4.000,00 temos o iPhone 13."
    assert await valores.falta(_ctx("e o 13?"), estado, texto, []) is None


async def test_orcamento_da_ficha_passa() -> None:
    ficha = EstadoAtendimento().ficha.com(orcamento_max=Dinheiro(Decimal("4500.00")))
    estado = EstadoAtendimento(ficha=ficha)
    texto = "Dentro do seu teto de R$ 4.500,00 cabe o iPhone 13."
    assert await valores.falta(_ctx("e o 13?"), estado, texto, []) is None


async def test_valor_ja_dito_passa() -> None:
    estado = EstadoAtendimento(valores_ditos=("4199.00",))
    texto = "Lembrando: R$ 4.199,00 no Pix. Posso reservar?"
    assert await valores.falta(_ctx("pode reservar"), estado, texto, []) is None


async def test_preco_mostrado_e_ultima_proposta_passam() -> None:
    estado = EstadoAtendimento(
        preco_mostrado={"sku": "IP15", "preco_pix": "4199.00"},
        ultima_proposta={"total": "3950.00", "parcelas": 12},
    )
    texto = "O de tabela era R$ 4.199,00 e a proposta ficou em R$ 3.950,00."
    assert await valores.falta(_ctx("e agora?"), estado, texto, []) is None


async def test_nao_confere_mensagem_pronta_em_texto_vazio() -> None:
    assert await valores.falta(_ctx(), EstadoAtendimento(), "  ", []) is None


# --- gancho de entrada `antes` ---------------------------------------------------------------


async def test_antes_grava_os_valores_das_falas_do_cliente() -> None:
    r = await valores.antes(
        _ctx("meu orçamento é 4.000", "o outro cobra R$ 3.899,90"), EstadoAtendimento()
    )
    assert isinstance(r, ResultadoEntrada)
    assert "4000.00" in r.estado.valores_do_cliente
    assert "3899.90" in r.estado.valores_do_cliente


async def test_antes_sem_valor_nao_mexe_no_estado() -> None:
    estado = EstadoAtendimento(valores_do_cliente=("4000.00",))
    r = await valores.antes(_ctx("quero o preto"), estado)
    assert r == ResultadoEntrada(estado=estado)


async def test_antes_guarda_no_maximo_20_os_mais_recentes() -> None:
    antigos = tuple(f"{1000 + i}.00" for i in range(20))
    estado = EstadoAtendimento(valores_do_cliente=antigos)
    r = await valores.antes(_ctx("agora R$ 9.999,00"), estado)
    assert len(r.estado.valores_do_cliente) == 20
    assert r.estado.valores_do_cliente[-1] == "9999.00"
    assert "1000.00" not in r.estado.valores_do_cliente


async def test_antes_nao_repete_o_valor_ja_gravado() -> None:
    estado = EstadoAtendimento(valores_do_cliente=("4000.00",))
    r = await valores.antes(_ctx("sigo em 4000"), estado)
    assert r.estado.valores_do_cliente.count("4000.00") == 1


# --- gancho de saida `processar` -------------------------------------------------------------


async def test_saida_sem_valor_errado_nao_mexe() -> None:
    texto = "Sai por R$ 4.199,00 no Pix. Qual cor você prefere?"
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [_preco()])
    assert saida.texto == texto and saida.eventos == () and saida.estado is None


async def test_saida_com_reserva_troca_o_texto_e_mantem_a_pergunta_da_ia() -> None:
    texto = "Fica por R$ 4.200,00 no Pix, um ótimo negócio! Qual cor você prefere?"
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [_preco()])
    assert saida.texto == f"{RESERVA} Qual cor você prefere?"
    assert saida.eventos == (("saida_corrigida", {"tipo": "valor_sem_origem"}),)


async def test_saida_com_reserva_sem_pergunta_da_ia_so_a_reserva() -> None:
    texto = "Fica por R$ 4.200,00 no Pix."
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [_preco()])
    assert saida.texto == RESERVA


async def test_saida_a_pergunta_com_valor_sem_origem_nao_fica() -> None:
    texto = "Fica por R$ 4.200,00. Que tal pagar R$ 1.000,00 de entrada?"
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [_preco()])
    assert saida.texto == RESERVA


async def test_saida_reserva_com_pergunta_propria_nao_junta_outra() -> None:
    reserva = RESERVA + " Para quando você pensa em comprar?"
    resultado = _preco(**{FRASE_RESERVA: reserva})
    texto = "Fica por R$ 4.200,00. Qual cor você prefere?"
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [resultado])
    assert saida.texto == reserva


async def test_saida_usa_a_ultima_reserva_do_turno() -> None:
    primeira = _preco(**{FRASE_RESERVA: "O iPhone 13 sai por R$ 2.999,00."})
    texto = "Fica por R$ 4.200,00."
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [primeira, _preco()])
    assert saida.texto == RESERVA


async def test_saida_sem_reserva_tira_so_a_frase_do_valor_sem_origem() -> None:
    texto = "Ótima escolha! Fica por R$ 4.200,00 no Pix. Qual cor você prefere?"
    resultado = {
        "nome": "listar_cores",
        "entrada": {},
        "saida": {"cores": ["Preto"]},
        "erro": False,
    }
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [resultado])
    assert saida.texto == "Ótima escolha! Qual cor você prefere?"
    assert saida.eventos == (("saida_corrigida", {"tipo": "valor_sem_origem"}),)


async def test_saida_sem_reserva_e_sem_como_tirar_deixa_o_texto() -> None:
    texto = "Fica por R$ 4.200,00 no Pix."
    saida = await valores.processar(_ctx(), EstadoAtendimento(), texto, [])
    assert saida.texto == texto and saida.eventos == ()


async def test_saida_nunca_toca_a_mensagem_pronta() -> None:
    ficha = "Resumo do pedido: total R$ 9.999,00 em 3x."
    resultado = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": ficha, FRASE_RESERVA: RESERVA},
        "erro": False,
    }
    saida = await valores.processar(_ctx(), EstadoAtendimento(), ficha, [resultado])
    assert saida.texto == ficha and saida.eventos == ()


async def test_saida_valor_do_cliente_nao_e_corrigido() -> None:
    texto = "Com R$ 4.000,00 conseguimos algo. Qual cor você prefere?"
    saida = await valores.processar(
        _ctx("meu orçamento é 4000"), replace(EstadoAtendimento()), texto, [_preco()]
    )
    assert saida.texto == texto


# --- estado ------------------------------------------------------------------------------------


def test_estado_grava_e_le_os_valores_do_cliente_e_estado_antigo_le_igual() -> None:
    estado = EstadoAtendimento(valores_do_cliente=("4000.00", "3899.90"))
    assert EstadoAtendimento.de_dict(estado.para_dict()).valores_do_cliente == (
        "4000.00",
        "3899.90",
    )
    antigo = estado.para_dict()
    del antigo["valores_do_cliente"]
    assert EstadoAtendimento.de_dict(antigo).valores_do_cliente == ()


# --- regressoes da revisao do PR #503 (rodada 1, 2026-12-19) -----------------------------------


def _ctx_com_endereco(endereco: str, *textos: str) -> ContextoTurno:
    return replace(_ctx(*textos), perfil=PerfilLoja("Loja Demo", "Lucas", endereco, {}, ""))


async def test_endereco_da_loja_com_milhar_nao_e_valor_sem_origem() -> None:
    """Revisao do PR #503 (rodada 1): o endereco da loja vem do perfil no prompt; com milhar
    ("Av. Paulista, 1.578") ou CEP ("01.310-100") ele era lido como R$ 1.578,00 sem origem, e a
    saida cortava o texto no "Av."."""
    ctx = _ctx_com_endereco("Av. Paulista, 1.578 - CEP 01.310-100", "onde fica a loja?")
    texto = "A loja fica na Av. Paulista, 1.578, CEP 01.310-100. Quer passar aqui amanhã?"
    assert await valores.falta(ctx, EstadoAtendimento(), texto, []) is None
    saida = await valores.processar(ctx, EstadoAtendimento(), texto, [])
    assert saida.texto == texto
    assert not saida.eventos


async def test_reserva_aninhada_da_estimativa_da_troca_e_achada() -> None:
    """Revisao do PR #503 (rodada 1): a `frase_reserva` da estimativa fica dentro de
    `estimativa_troca`; a saida tem de acha-la (antes caia em "tirar a frase")."""
    reserva = "Pela nossa tabela, o seu iPhone 13 128GB sai por cerca de *R$ 2.000,00*."
    usado = {
        "nome": "registrar_usado",
        "entrada": {},
        "saida": {
            "status": "ok",
            "estimativa_troca": {
                "tipo": "estimado",
                "usado": "iPhone 13 128GB",
                "valor": "R$ 2.000,00",
                FRASE_RESERVA: reserva,
            },
        },
        "erro": False,
    }
    texto = "O seu iPhone 13 sai por R$ 2.100,00 na troca. Pra quando você pensa em comprar?"
    saida = await valores.processar(_ctx("tenho um iphone 13"), EstadoAtendimento(), texto, [usado])
    assert saida.texto == f"{reserva} Pra quando você pensa em comprar?"
