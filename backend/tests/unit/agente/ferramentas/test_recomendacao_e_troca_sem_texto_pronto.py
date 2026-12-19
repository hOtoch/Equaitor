"""Spec 065 (EQ-505): recomendacao e estimativa da troca so com dados.

A IA escreve a lista (aparelho, motivo, preco a vista) e a frase da troca; o resultado da ferramenta
traz os dados e a `frase_reserva` (a frase de hoje, que so entra se a IA errar um valor duas vezes
e que o laco tira do JSON enviado a IA). Decisao do dono (2026-12-19): a frase da pre-analise saiu
da estimativa (nem dado, nem reserva). O calculo e a escolha nao mudam: so a forma do resultado.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.agente.turno import repeticao
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.estoque import Condicao
from app.domain.ficha import Ficha
from app.domain.valores import ModeloAparelho
from app.domain.valores_conferidos import valores_no_json
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    mostrar_valor_da_troca,
)

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO
ITENS = [
    item("IP12-128", "iPhone 12", 128, "Preto", 1999, 1, SEMI, 85),
    item("IP13-128-PRETO", "iPhone 13", 128, "Preto", 2499, 1, SEMI, 92),
    item("IP13-256", "iPhone 13", 256, "Estelar", 2799, 1, SEMI, 86),
    item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 5000, 5),
]


def _sem_a_frase(conteudo: dict[str, Any]) -> dict[str, Any]:
    """O que a IA recebe: o laco tira `frase_reserva` do JSON (processar_conversa)."""
    return {k: v for k, v in conteudo.items() if k != FRASE_RESERVA}


async def _amb(itens: Any = None) -> Ambiente:
    return await criar_ambiente(ITENS if itens is None else itens)


# --- recomendar_aparelho ---------------------------------------------------------------------


async def test_recomendacao_com_lista_traz_dados_e_reserva_sem_texto_pronto() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500", "uso": "fotos"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "ok"
    assert "texto_pronto" not in c
    assert c[FRASE_RESERVA].count("•") == 3  # a frase de hoje, so como reserva
    for chave in ("principal", "acima", "abaixo"):
        dado = c[chave]
        assert dado["preco_pix"].startswith("R$ ") and dado["modelo"] and dado["motivo"]
        assert dado["capacidade"] and dado["cor"] and dado["condicao"]
    assert c["principal"]["preco_pix"] == "R$ 2.499,00"
    assert c["acima"]["diferenca"] == "R$ 300,00" and c["abaixo"]["diferenca"] == "R$ 500,00"
    assert c["orcamento_max"] == "R$ 2.500"
    assert "suas palavras" in c["instrucao"] and "um aparelho por linha" in c["instrucao"]
    assert "texto_pronto" not in c["instrucao"]


async def test_os_precos_da_recomendacao_sao_origem_para_o_conferidor_sem_a_reserva() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500"}, VAZIO)
    origens = set(valores_no_json(_sem_a_frase(r.conteudo)))
    assert {Decimal("2499.00"), Decimal("2799.00"), Decimal("1999.00")} <= origens
    assert Decimal("300.00") in origens and Decimal("500.00") in origens


async def test_recomendacao_so_com_o_principal() -> None:
    amb = await _amb([item("IP12-128", "iPhone 12", 128, "Preto", 1999, 1, SEMI, 85)])
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 2.500"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "ok" and "acima" not in c and "abaixo" not in c
    assert "texto_pronto" not in c and "*R$ 1.999,00*" in c[FRASE_RESERVA]
    assert "texto_pronto" not in c["instrucao"]


async def test_recomendacao_acima_do_orcamento() -> None:
    amb = await _amb()
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "R$ 1.000", "uso": "fotos"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "acima_do_orcamento" and c["aviso"]
    assert "texto_pronto" not in c and "texto_pronto" not in c["aviso"]
    assert "*R$ 1.999,00*" in c[FRASE_RESERVA]
    assert c["principal"]["preco_pix"] == "R$ 1.999,00"


async def test_sugestao_de_entrada_traz_as_opcoes_e_a_reserva() -> None:
    amb = await _amb()
    r = await amb.rodar(
        "recomendar_aparelho",
        {"uso": "fotos"},
        EstadoAtendimento(perguntas_anteriores=("orcamento",)),
    )
    c = r.conteudo
    assert c["status"] == "sugestao_de_entrada"
    assert "texto_pronto" not in c and c[FRASE_RESERVA].count("•") == len(c["opcoes"])
    assert all(o["preco_pix"].startswith("R$ ") and o["modelo"] for o in c["opcoes"])
    assert "texto_pronto" not in c["instrucao"] and "suas palavras" in c["instrucao"]


async def test_sem_marca_sem_texto_pronto_e_sem_aparelho() -> None:
    amb = await _amb()
    amb.ctx = replace(amb.ctx, fala_do_cliente="quero um Samsung")
    r = await amb.rodar("recomendar_aparelho", {"orcamento_max": "2500"}, VAZIO)
    c = r.conteudo
    assert c["status"] == "sem_marca" and c["marca"] == "Samsung"
    assert "texto_pronto" not in c and "R$" not in str(c)  # sem preco: nao ha reserva
    assert "texto_pronto" not in c["instrucao"]


@pytest.mark.parametrize(
    ("entrada", "estado", "fala"),
    [
        ({"uso": "fotos"}, VAZIO, None),  # precisa_orcamento
        ({"orcamento_max": "2500"}, VAZIO, "iphone ou samsung?"),  # pedir_marca
    ],
)
async def test_status_sem_valor_nao_tem_texto_pronto(
    entrada: dict[str, Any], estado: EstadoAtendimento, fala: str | None
) -> None:
    amb = await _amb()
    if fala:
        amb.ctx = replace(amb.ctx, fala_do_cliente=fala)
    r = await amb.rodar("recomendar_aparelho", entrada, estado)
    assert "texto_pronto" not in r.conteudo and "texto_pronto" not in str(r.conteudo)


# --- registrar_usado: a estimativa da troca --------------------------------------------------

COMPLETO = {
    "tem_troca": True,
    "modelo": "iPhone 13",
    "capacidade": "128GB",
    "tela_danificada": False,
    "traseira_danificada": False,
    "carcaca_marcada": False,
    "bateria_pct": 90,
}


def _linha() -> EntradaLinhaTroca:
    return EntradaLinhaTroca(
        marca="Apple",
        modelo="iPhone 13",
        capacidade_gb=128,
        valor_sem_detalhes=Decimal(2000),
        desconto_tela=Decimal(380),
        desconto_tela_sem=False,
        desconto_traseira=Decimal(200),
        desconto_traseira_sem=False,
        desconto_carcaca=Decimal(150),
        desconto_carcaca_sem=False,
        desconto_bateria=Decimal(100),
        desconto_bateria_sem=False,
        limite_bateria_pct=80,
    )


async def _amb_troca(*, mostrar: bool = True) -> Ambiente:
    amb = await criar_ambiente(ITENS)
    await amb.casos.atualizar_troca(amb.loja_id, (_linha(),))
    await mostrar_valor_da_troca(amb, mostrar)
    return amb


def _estado(*, data: bool = True, **extra: Any) -> EstadoAtendimento:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=None,
        sku_estoque_confirmado="IP16-128-PRETO",
    )
    if data:
        ficha = ficha.com(data_prevista_compra=date(2026, 12, 20))
    return EstadoAtendimento(ficha=ficha, **extra)


async def test_estimativa_sem_texto_pronto_nem_pre_analise_com_os_dados() -> None:
    amb = await _amb_troca()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    est = r.conteudo["estimativa_troca"]
    assert est["tipo"] == "estimado"
    assert "texto_pronto" not in est and "mensagem" not in est
    assert est["usado"] == "iPhone 13 128GB"
    assert est["valor"] == "R$ 2.000,00"
    assert est["diferenca"]["pix"] == "R$ 3.000,00" and est["diferenca"]["aparelho"]
    assert est["diferenca"]["valor_parcela"].startswith("R$ ")
    # a frase da pre-analise nao e dado nem reserva
    assert "análise" not in str(est)
    assert "R$ 2.000,00" in est[FRASE_RESERVA] and "Pela nossa tabela" in est[FRASE_RESERVA]
    assert "Com a troca" in est[FRASE_RESERVA]
    assert "suas palavras" in est["instrucao"]


async def test_os_valores_da_estimativa_sao_origem_sem_a_reserva() -> None:
    amb = await _amb_troca()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    est = _sem_a_frase(r.conteudo["estimativa_troca"])
    origens = set(valores_no_json(est))
    assert Decimal("2000.00") in origens  # o valor da troca
    assert Decimal("3000.00") in origens  # o preco com a troca no Pix
    assert Decimal("5000.00") in origens  # o preco sem a troca, ao lado


async def test_estimativa_sem_a_data_nao_traz_o_preco_com_a_troca() -> None:
    amb = await _amb_troca()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado(data=False))
    est = r.conteudo["estimativa_troca"]
    assert est["diferenca"] is None and "Com a troca" not in est[FRASE_RESERVA]
    assert "texto_pronto" not in est


async def test_estimativa_sem_o_valor_do_usado_vira_desconto_e_nao_cita_o_valor() -> None:
    amb = await _amb_troca(mostrar=False)
    r = await amb.rodar("registrar_usado", COMPLETO, _estado(data=False))
    est = r.conteudo["estimativa_troca"]
    assert "valor" not in est and "R$ 2.000,00" not in str(est)
    assert est["usado"] == "iPhone 13 128GB" and est["troca_vira_desconto"] is True
    assert "entra como desconto" in est[FRASE_RESERVA]
    assert "texto_pronto" not in est


async def test_estimativa_ja_dita_so_traz_os_valores_sem_reserva() -> None:
    amb = await _amb_troca()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado(estimativa_troca_dita=True))
    est = r.conteudo["estimativa_troca"]
    assert est["valor"] == "R$ 2.000,00" and FRASE_RESERVA not in est
    assert "texto_pronto" not in est and "tipo" not in est


async def test_a_proxima_pendencia_vira_o_passo_com_a_estimativa_sem_texto_pronto() -> None:
    amb = await _amb_troca()
    r = await amb.rodar("registrar_usado", COMPLETO, _estado())
    assert r.passo is not None  # a estimativa final continua dando o passo da proxima pendencia


# --- gancho de repeticao -----------------------------------------------------------------------


def _usado_do_turno(estimativa: Any) -> list[dict[str, Any]]:
    return [
        {
            "nome": "registrar_usado",
            "entrada": {},
            "saida": {"estimativa_troca": estimativa},
            "erro": False,
        }
    ]


def test_gancho_reconhece_a_estimativa_sem_texto_pronto() -> None:
    estimativa = {"tipo": "estimado", "usado": "iPhone 13 128GB", "valor": "R$ 2.000,00"}
    assert repeticao._estimativa_do_turno(_usado_do_turno(estimativa)) is True


def test_gancho_nao_confunde_maximo_nem_estimativa_ja_dita_nem_erro() -> None:
    assert (
        repeticao._estimativa_do_turno(_usado_do_turno({"maximo_sem_avarias": "R$ 2.000,00"}))
        is False
    )
    assert repeticao._estimativa_do_turno(_usado_do_turno({"valor": "R$ 2.000,00"})) is False
    com_erro = _usado_do_turno({"tipo": "estimado", "valor": "R$ 2.000,00"})
    com_erro[0]["erro"] = True
    assert repeticao._estimativa_do_turno(com_erro) is False
