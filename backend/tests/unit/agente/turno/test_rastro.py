"""Rastro do turno (#108): coletor puro, observador com FakeLLM e robustez da gravacao."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, GanchosTurno, ResumoRodada
from app.application.agente.turno.rastro import (
    LIMITE_SAIDA_BYTES,
    _limpar_texto,
    criar_observador,
    mascarar_cartao,
    montar_dados,
)
from app.application.config.modelos import PerfilLoja
from app.domain.precos import custo_usd
from tests.unit.application.agente.apoio_processar import (
    INTERESSE_16,
    chamada,
    criar_cenario,
    texto,
)

CARTAO = "4111 1111 1111 1111"


class RastroEmMemoria:
    def __init__(self) -> None:
        self.gravados: list[dict[str, Any]] = []
        self.falhar = False

    async def gravar(
        self, *, loja_id: UUID, lead_id: UUID, conversa_id: UUID, dados: dict[str, Any]
    ) -> None:
        if self.falhar:
            raise ConnectionError("banco fora do ar")
        self.gravados.append(
            {"loja_id": loja_id, "lead_id": lead_id, "conversa_id": conversa_id, "dados": dados}
        )

    async def apagar_anteriores_a(self, limite: datetime) -> int:
        return 0


def _resumo(**campos: Any) -> ResumoRodada:
    base: dict[str, Any] = {
        "entradas": ("oi",),
        "estado_antes": EstadoAtendimento(),
        "estado_depois": EstadoAtendimento(),
        "ferramentas": (),
        "chamadas_llm": (),
        "texto_final": "Ola!",
        "saidas_enviadas": 1,
        "handoff_solicitado": False,
        "motivo_handoff": None,
        "eventos": (),
        "erro": None,
    }
    base.update(campos)
    return ResumoRodada(**base)


def _ctx() -> ContextoTurno:
    return ContextoTurno(
        loja_id=UUID(int=1),
        lead_id=UUID(int=2),
        conversa_id=UUID(int=3),
        perfil=PerfilLoja("Loja", "simpatico", "", {}, ""),
        textos=("oi",),
        hoje=date(2026, 1, 1),
        agora=datetime(2026, 1, 1, tzinfo=UTC),
    )


# --- mascara de cartao -----------------------------------------------------------------------


def test_mascara_cartao_com_espacos_hifens_e_colado() -> None:
    assert CARTAO not in mascarar_cartao(f"meu cartao {CARTAO} validade 12/30")
    assert "4111111111111111" not in mascarar_cartao("4111111111111111")
    assert "4111-1111-1111-1111" not in mascarar_cartao("4111-1111-1111-1111")
    assert "[cartao]" in mascarar_cartao(f"cartao {CARTAO}")


def test_mascara_preserva_numeros_comuns() -> None:
    assert mascarar_cartao("iPhone 16 128GB por R$ 4830,00") == "iPhone 16 128GB por R$ 4830,00"
    assert mascarar_cartao("fone 11 99999-8888") == "fone 11 99999-8888"


# --- coletor ---------------------------------------------------------------------------------


def test_dados_trazem_entradas_texto_final_e_saidas() -> None:
    dados = montar_dados(_resumo(entradas=("oi", "tudo bem?")))
    assert dados["entradas"] == ["oi", "tudo bem?"]
    assert dados["texto_final"] == "Ola!"
    assert dados["saidas_enviadas"] == 1
    assert dados["erro"] is None
    json.dumps(dados)  # tudo serializavel


def test_dados_mostram_so_o_que_mudou_no_estado() -> None:
    depois = EstadoAtendimento(proposta_apresentada=True, handoff_solicitado=True)
    dados = montar_dados(_resumo(estado_depois=depois))
    mudancas = {m["campo"]: (m["antes"], m["depois"]) for m in dados["estado"]}
    assert mudancas["proposta_apresentada"] == (False, True)
    assert mudancas["handoff_solicitado"] == (False, True)
    assert "estoque_consultado" not in mudancas


def test_diff_da_ficha_usa_o_caminho_do_campo() -> None:
    from app.domain.aparelho import Capacidade, ModeloAparelho

    ficha = EstadoAtendimento().ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 16", "Apple"), capacidade=Capacidade(128)
    )
    dados = montar_dados(_resumo(estado_depois=EstadoAtendimento(ficha=ficha)))
    campos = [m["campo"] for m in dados["estado"]]
    assert any(c.startswith("ficha.") for c in campos)


def test_ferramenta_leva_nome_entrada_saida_erro_e_latencia() -> None:
    f = {
        "nome": "consultar_estoque",
        "entrada": {"modelo": "iPhone 16"},
        "saida": {"opcoes": [{"sku": "A1"}]},
        "erro": False,
        "latencia_ms": 42,
    }
    dados = montar_dados(_resumo(ferramentas=(f,)))
    assert dados["ferramentas"] == [
        {
            "nome": "consultar_estoque",
            "entrada": {"modelo": "iPhone 16"},
            "saida": {"opcoes": [{"sku": "A1"}]},
            "erro": False,
            "latencia_ms": 42,
            "truncada": False,
        }
    ]


def test_saida_grande_da_ferramenta_e_truncada() -> None:
    grande = {"itens": ["x" * 100] * 500}
    f = {"nome": "t", "entrada": {}, "saida": grande, "erro": False, "latencia_ms": None}
    dados = montar_dados(_resumo(ferramentas=(f,)), limite_saida_bytes=1000)
    item = dados["ferramentas"][0]
    assert item["truncada"] is True
    assert len(json.dumps(item["saida"]).encode()) < 1500
    assert item["saida"]["tamanho_bytes"] > 1000
    assert "previa" in item["saida"]


def test_limite_padrao_da_saida_e_de_alguns_kb() -> None:
    assert 1024 <= LIMITE_SAIDA_BYTES <= 16 * 1024


def test_imagem_em_base64_fica_so_a_referencia() -> None:
    f = {
        "nome": "t",
        "entrada": {},
        "saida": {"midia": "data:image/png;base64," + "A" * 5000, "url": "/midias/a.png"},
        "erro": False,
        "latencia_ms": None,
    }
    item = montar_dados(_resumo(ferramentas=(f,)))["ferramentas"][0]
    assert "AAAA" not in json.dumps(item)
    assert item["saida"]["url"] == "/midias/a.png"


def test_nenhum_cartao_em_lugar_nenhum_do_rastro() -> None:
    dados = montar_dados(
        _resumo(
            entradas=(f"paga no {CARTAO}",),
            texto_final=f"anotei {CARTAO}",
            ferramentas=(
                {
                    "nome": "t",
                    "entrada": {"obs": CARTAO},
                    "saida": {"msg": [f"cartao {CARTAO}"]},
                    "erro": False,
                    "latencia_ms": 1,
                },
            ),
            eventos=(("x", {"detalhe": CARTAO}),),
            erro=f"Falha com {CARTAO}",
        )
    )
    bruto = json.dumps(dados, ensure_ascii=False)
    assert CARTAO not in bruto
    assert "4111111111111111" not in bruto.replace(" ", "")


def test_chamadas_ao_llm_com_tokens_cache_latencia_e_custo() -> None:
    chamadas = (
        {
            "modelo": "claude-sonnet-5-5",
            "entrada": 1000,
            "saida": 200,
            "cache_leitura": 5000,
            "cache_escrita": 0,
            "latencia_ms": 900,
        },
        {
            "modelo": "modelo-sem-preco",
            "entrada": 10,
            "saida": 10,
            "cache_leitura": 0,
            "cache_escrita": 0,
            "latencia_ms": None,
        },
    )
    dados = montar_dados(_resumo(chamadas_llm=chamadas))
    c1, c2 = dados["chamadas_llm"]
    esperado = custo_usd("claude-sonnet-5-5", 1000, 200, 5000, 0)
    assert esperado is not None
    assert Decimal(c1["custo_usd"]) == esperado
    assert c1["cache_leitura"] == 5000 and c1["latencia_ms"] == 900
    assert c2["custo_usd"] is None
    assert Decimal(dados["custo_usd"]) == esperado


def test_estado_lido_vai_em_cada_chamada() -> None:
    """Spec 070: o texto do estado que a IA leu em cada chamada, na ordem; sem ele, None."""
    chamadas = (
        {"modelo": "m", "estado_lido": "ESTADO DO ATENDIMENTO\nprimeiro"},
        {"modelo": "m", "estado_lido": "ESTADO DO ATENDIMENTO\nsegundo"},
        {"modelo": "m"},
    )
    dados = montar_dados(_resumo(chamadas_llm=chamadas))
    assert [c["estado_lido"] for c in dados["chamadas_llm"]] == [
        "ESTADO DO ATENDIMENTO\nprimeiro",
        "ESTADO DO ATENDIMENTO\nsegundo",
        None,
    ]


def test_estado_lido_truncado() -> None:
    """O estado lido e cortado pelo mesmo limite das ferramentas, mas continua texto (o schema da
    API e o painel leem `str`), com o tamanho original no fim."""
    grande = "ESTADO DO ATENDIMENTO\n" + "x" * 3000
    dados = montar_dados(
        _resumo(chamadas_llm=({"modelo": "m", "estado_lido": grande},)), limite_saida_bytes=1000
    )
    lido = dados["chamadas_llm"][0]["estado_lido"]
    assert isinstance(lido, str)
    assert lido.startswith("ESTADO DO ATENDIMENTO")
    corpo, rodape = lido.rsplit("\n", 1)
    assert len(corpo.encode()) <= 1000
    assert rodape == f"[... cortado: {len(grande.encode())} bytes]"


def test_estado_lido_nao_vaza_cartao() -> None:
    dados = montar_dados(
        _resumo(chamadas_llm=({"modelo": "m", "estado_lido": f"pagou com {CARTAO}"},))
    )
    assert "4111" not in dados["chamadas_llm"][0]["estado_lido"]


def test_sem_modelo_com_preco_o_custo_da_rodada_e_nulo() -> None:
    assert montar_dados(_resumo())["custo_usd"] is None


def test_eventos_handoff_e_erro_entram_no_rastro() -> None:
    dados = montar_dados(
        _resumo(
            handoff_solicitado=True,
            motivo_handoff="quer falar",
            eventos=(("resposta_descartada", {"motivo": "mensagem nova"}), ("handoff", {})),
            erro="RuntimeError: boom",
            texto_final=None,
            saidas_enviadas=0,
        )
    )
    assert [e["tipo"] for e in dados["eventos"]] == ["resposta_descartada", "handoff"]
    assert dados["handoff"] == {"solicitado": True, "motivo": "quer falar"}
    assert dados["erro"] == "RuntimeError: boom"
    assert dados["texto_final"] is None


# --- observador ------------------------------------------------------------------------------


async def test_observador_grava_a_rodada_no_contexto_certo() -> None:
    porta = RastroEmMemoria()
    await criar_observador(porta)(_ctx(), _resumo())
    (g,) = porta.gravados
    assert (g["loja_id"], g["lead_id"], g["conversa_id"]) == (UUID(int=1), UUID(int=2), UUID(int=3))
    assert g["dados"]["texto_final"] == "Ola!"


async def test_observador_nunca_levanta_se_a_gravacao_falha(
    caplog: pytest.LogCaptureFixture,
) -> None:
    porta = RastroEmMemoria()
    porta.falhar = True
    with caplog.at_level(logging.ERROR):
        await criar_observador(porta)(_ctx(), _resumo())
    assert "banco fora do ar" in " ".join(r.getMessage() + str(r.exc_info) for r in caplog.records)


async def test_rodada_com_ferramentas_gera_rastro_completo() -> None:
    porta = RastroEmMemoria()
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_interesse", INTERESSE_16)]),
            texto(f"Anotei o iPhone 16 128GB. Seu cartao {CARTAO}?"),
        ],
        ganchos=GanchosTurno(observador=criar_observador(porta)),
    )
    await c.turno(f"quero um iphone 16 128, cartao {CARTAO}")

    (g,) = porta.gravados
    assert g["lead_id"] == c.lead_id and g["conversa_id"] == c.conversa_id
    dados = g["dados"]
    assert dados["entradas"] == ["quero um iphone 16 128, cartao [cartao]"]
    assert [f["nome"] for f in dados["ferramentas"]] == ["registrar_interesse"]
    assert dados["ferramentas"][0]["entrada"] == INTERESSE_16
    assert any(m["campo"].startswith("ficha.") for m in dados["estado"])
    assert len(dados["chamadas_llm"]) == 2
    assert dados["saidas_enviadas"] == 1
    assert "ferramenta" in [e["tipo"] for e in dados["eventos"]]
    assert CARTAO not in json.dumps(dados, ensure_ascii=False)


async def test_falha_na_gravacao_do_rastro_nao_impede_a_resposta() -> None:
    porta = RastroEmMemoria()
    porta.falhar = True
    c = await criar_cenario(
        [texto("Oi, tudo bem?")], ganchos=GanchosTurno(observador=criar_observador(porta))
    )
    await c.turno("oi")
    assert c.canal.textos == ["Oi, tudo bem?"]
    assert porta.gravados == []


def test_rastro_tambem_esconde_cvv_e_validade_do_cartao() -> None:
    """Reaproveita a mascara da guarda de entrada (#99): CVV e validade nao ficam no rastro."""
    texto = _limpar_texto(f"cartao {CARTAO} validade 12/29 cvv 123")
    assert "1111 1111" not in texto
    assert "12/29" not in texto
    assert "123" not in texto
