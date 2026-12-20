"""Turno inteiro (spec 065, EQ-501): a IA erra o valor, reescreve, erra de novo e sai a reserva.

Ferramentas e FakeLLM de teste; os ganchos na ordem padrao (com os verificadores, que pedem a
reescrita). A `frase_reserva` da ferramenta nunca chega ao LLM.
"""

from __future__ import annotations

import json
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas, ResultadoFerramenta
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.agente.turno import ganchos_padrao

from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

RESERVA = "O iPhone 15 128GB lacrado sai por *R$ 4.199,00* à vista no Pix, ou 12x de R$ 399,90."
CERTO = "Sai por R$ 4.199,00 no Pix, ou 12x de R$ 399,90. Quer ver mais detalhes?"
ERRADO = "Sai por R$ 4.200,00 no Pix, ou 12x de R$ 400,00. Quer ver mais detalhes?"
OUTRO_ERRADO = "Fica em R$ 4.150,00 no Pix. Quer ver mais detalhes?"


class _CatalogoDePreco(CatalogoFerramentas):
    async def executar(  # type: ignore[override]
        self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
    ) -> ResultadoFerramenta:
        conteudo = {
            "status": "preco",
            "preco_pix": "4199.00",
            "cartao": {"parcelas": 12, "valor_parcela": "399.90"},
            FRASE_RESERVA: RESERVA,
        }
        return ResultadoFerramenta(conteudo, estado)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


async def _cenario(*respostas_finais: str) -> Cenario:
    return await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco")]),
            *[texto(r) for r in respostas_finais],
        ],
        catalogo=_CatalogoDePreco(),
        ganchos=ganchos_padrao_sem_abertura(),
    )


async def test_erra_o_valor_duas_vezes_sai_a_reserva_com_a_pergunta_da_ia() -> None:
    c = await _cenario(ERRADO, OUTRO_ERRADO)
    await c.turno("quanto custa o iPhone 15 128GB lacrado?")

    assert c.canal.textos == [f"{RESERVA} Quer ver mais detalhes?"]
    eventos = _eventos(c)
    # spec 065 (EQ-503): o preco pedido tambem cobra o Pix e a parcela exatos
    assert ("reescrita_pedida", {"faltas": ["preco_pedido", "valores"]}) in eventos
    assert ("saida_corrigida", {"tipo": "valor_sem_origem"}) in eventos
    # o codigo reparou o texto: nao sobra "conferencia nao cumprida" para os valores
    assert not any(t == "conferencia_nao_cumprida" and "valores" in p["faltas"] for t, p in eventos)


async def test_a_frase_reserva_nunca_vai_ao_llm() -> None:
    c = await _cenario(ERRADO, OUTRO_ERRADO)
    await c.turno("quanto custa o iPhone 15 128GB lacrado?")

    resultados = [
        r
        for ch in c.llm.chamadas
        for m in ch.mensagens
        if m.papel == "user"
        for r in resultados_json(m)
    ]
    assert resultados  # a ferramenta chegou a IA, sem a reserva
    enviado = json.dumps(resultados, ensure_ascii=False)
    assert FRASE_RESERVA not in enviado
    assert "lacrado sai por" not in enviado


async def test_acerta_na_reescrita_o_texto_da_ia_sai_intacto() -> None:
    c = await _cenario(ERRADO, CERTO)
    await c.turno("quanto custa o iPhone 15 128GB lacrado?")

    assert c.canal.textos == [CERTO]
    tipos = c.tipos_de_evento()
    assert "reescrita_pedida" in tipos
    assert "saida_corrigida" not in tipos


async def test_acerta_de_primeira_nao_pede_reescrita() -> None:
    c = await _cenario(CERTO)
    await c.turno("quanto custa o iPhone 15 128GB lacrado?")

    assert c.canal.textos == [CERTO]
    assert "reescrita_pedida" not in c.tipos_de_evento()


async def test_valor_do_cliente_grava_no_estado_e_passa_no_turno_seguinte() -> None:
    c = await criar_cenario(
        [
            texto("Entendi, com R$ 4.000,00 dá para olhar o iPhone 13. Quer ver mais detalhes?"),
            texto("Dentro dos seus R$ 4.000,00 temos o iPhone 13. Quer ver mais detalhes?"),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("meu orçamento é 4000")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert "4000.00" in estado.valores_do_cliente
    await c.turno("e o iPhone 13?")

    assert len(c.canal.textos) == 2
    assert "R$ 4.000,00" in c.canal.textos[0] and "R$ 4.000,00" in c.canal.textos[1]
    assert "saida_corrigida" not in c.tipos_de_evento()
    faltas = [f for t, p in _eventos(c) if t == "reescrita_pedida" for f in p["faltas"]]
    assert "valores" not in faltas


def test_valores_esta_nos_ganchos_padrao() -> None:
    g = ganchos_padrao()
    nomes = [v.__module__.rsplit(".", 1)[-1] for v in g.verificadores]
    assert "valores" in nomes
    assert "valores" in [x.__module__.rsplit(".", 1)[-1] for x in g.antes]
    modulos_saida = [x.__module__.rsplit(".", 1)[-1] for x in g.depois]
    # antes da `repeticao.depois` (grava os valores ditos) e antes da `cor_mais_barata`, que cola
    # o valor da oferta calculado pelo codigo (esse valor nao passa pela conferencia)
    assert modulos_saida.index("valores") < modulos_saida.index("cor_mais_barata")
    assert modulos_saida.index("valores") < modulos_saida.index("repeticao")


# --- regressao da revisao do PR #503 (rodada 1, 2026-12-19) ------------------------------------

RESERVA_TROCA = "Pela nossa tabela, o seu iPhone 13 128GB sai por cerca de *R$ 2.000,00*."


class _CatalogoDaTroca(CatalogoFerramentas):
    async def executar(  # type: ignore[override]
        self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
    ) -> ResultadoFerramenta:
        conteudo = {
            "status": "ok",
            "estimativa_troca": {
                "tipo": "estimado",
                "usado": "iPhone 13 128GB",
                "valor": "R$ 2.000,00",
                FRASE_RESERVA: RESERVA_TROCA,
            },
        }
        return ResultadoFerramenta(conteudo, estado)


async def test_a_reserva_aninhada_da_estimativa_nunca_vai_ao_llm_e_e_usada() -> None:
    """Revisao do PR #503 (rodada 1): a `frase_reserva` da estimativa da troca fica dentro de
    `estimativa_troca`; o laco so tirava a do nivel de cima (a frase ia inteira a IA) e a saida
    nunca a achava."""
    errado = "O seu iPhone 13 sai por R$ 2.100,00 na troca. Pra quando você pensa em comprar?"
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_usado")]),
            texto(errado),
            texto(errado),
        ],
        catalogo=_CatalogoDaTroca(),
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("tenho um iphone 13 128gb")

    resultados = [
        r
        for ch in c.llm.chamadas
        for m in ch.mensagens
        if m.papel == "user"
        for r in resultados_json(m)
    ]
    assert resultados
    enviado = json.dumps(resultados, ensure_ascii=False)
    assert FRASE_RESERVA not in enviado
    assert "Pela nossa tabela" not in enviado
    assert c.canal.textos == [f"{RESERVA_TROCA} Pra quando você pensa em comprar?"]
    assert ("saida_corrigida", {"tipo": "valor_sem_origem"}) in _eventos(c)
