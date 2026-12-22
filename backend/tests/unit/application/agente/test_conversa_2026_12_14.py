"""Regressao da conversa real de 2026-12-14 (WhatsApp, loja demo; spec 037, EQ-251), anonimizada.

O dono mandou a conversa: o cliente perguntou "quanto ta o iphone 15 de 256?" e a IA respondeu com
5 frases e duas perguntas ("ultimas unidades", aviso de bateria do seminovo, "para quando voce pensa
em comprar" e "novo ou seminovo?"). Depois que ele disse "Novo" e "Amanha", o preco saiu com a cor
"Pink" (a lista tinha dito "rosa") e a mensagem terminou em "a vista ou simulacao?" no lugar da
pergunta da troca.

Estoque do caso: iPhone 15 256GB cor "Pink" (cadastro), novo (R$ 3.100 no Pix) e seminovo (sem
bateria cadastrada); so essa cor e essa capacidade. As ferramentas sao as reais e o FakeLLM chama
cada uma como na conversa real; o texto da IA e o que o PRD manda. (O relogio do ambiente de teste
e 2026-11-20: "amanha" vira 2026-11-21.)
"""

from __future__ import annotations

from datetime import timedelta
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.domain.estoque import Condicao

from .apoio_ferramentas import HOJE, item
from .apoio_preco import frase_do_preco
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

ITENS = [
    item("DEMO-IP15-256-PINK-NO", "iPhone 15", 256, "Pink", 3100, qtd=2),
    item(
        "DEMO-IP15-256-PINK-SE", "iPhone 15", 256, "Pink", 2500, qtd=1, condicao=Condicao.SEMINOVO
    ),
]
BASE = {"modelo": "iPhone 15", "capacidade": "256GB"}
AMANHA = (HOJE + timedelta(days=1)).isoformat()

# o que a IA respondeu de errado no turno 1 (o nome do cliente trocado por nada)
RESPOSTA_ERRADA_T1 = (
    "Boa noite. Tenho o iPhone 15 de 256GB rosa novo e seminovo, ambos com últimas unidades. "
    "No seminovo, o vendedor confirma a saúde da bateria na loja. Ainda preciso saber para quando "
    "você pensa em comprar pra passar o valor certo. Qual opção prefere, novo ou seminovo?"
)
# a mesma resposta com o pedido da data em forma de pergunta (duas perguntas na mesma mensagem)
RASCUNHO_DUAS_PERGUNTAS = RESPOSTA_ERRADA_T1.replace(
    "Ainda preciso saber para quando você pensa em comprar pra passar o valor certo.",
    "Pra quando você pensa em comprar?",
)
REESCRITA_T1 = (
    "Boa noite! Tenho o iPhone 15 256GB rosa nas condições novo e seminovo. Pra te passar o valor "
    "certinho, você prefere o novo ou o seminovo?"
)


def _chamadas(c: Cenario, rodada: int) -> list[dict[str, Any]]:
    """Resultados das ferramentas da `rodada` (indice da chamada ao LLM que as recebeu)."""
    return resultados_json(c.llm.chamadas[rodada].mensagens[-1])


async def _cenario(roteiro: list[Roteiro]) -> Cenario:
    c = await criar_cenario(roteiro, ganchos=ganchos_sem_troca_presumida(reescrita=True))
    # o estoque do caso no lugar do estoque padrao do ambiente de teste
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = list(ITENS)
    return c


async def _conversa() -> Cenario:
    return await _cenario(
        [
            # turno 1: "Boa noite quanto ta o iphone 15 de 256?"
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1a", "registrar_interesse", {**BASE, "cor": None}),
                    chamada("t1b", "consultar_estoque", {**BASE, "cor": None}),
                    chamada("t1c", "consultar_preco", BASE),
                ]
            ),
            texto(REESCRITA_T1),
            # turno 2: "Novo"
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t2a", "registrar_interesse", {**BASE, "cor": None, "condicao": "novo"}
                    ),
                    chamada("t2b", "consultar_estoque", {**BASE, "cor": None, "condicao": "novo"}),
                    chamada("t2c", "consultar_preco", {**BASE, "condicao": "novo"}),
                ]
            ),
            texto(
                "Show, o rosa é uma ótima escolha. Pra te passar o valor certinho, "
                "quando você pensa em comprar?"
            ),
            # turno 3: "Amanha"
            RespostaRoteirizada(
                chamadas=[
                    chamada("t3a", "registrar_compra", {"data_prevista": AMANHA}),
                    chamada("t3b", "consultar_preco", {**BASE, "condicao": "novo"}),
                ]
            ),
            lambda msgs: texto(_texto_pronto(msgs)),
        ]
    )


def _texto_pronto(msgs: list[Any]) -> str:
    achados = [frase_do_preco(r) for r in resultados_json(msgs[-1]) if r.get("status") == "preco"]
    # spec 065: a IA escreve a frase do preco com os dados; a pergunta e a do objetivo
    return (
        "Beleza, compra prevista pra amanhã. "
        + achados[-1]
        + " Tem algum aparelho pra dar na troca?"
    )


@pytest.mark.conversa
async def test_conversa_ponta_a_ponta_caso_2026_12_14() -> None:
    c = await _conversa()

    # turno 1: so a condicao, cor em portugues, sem ultimas unidades, bateria nem pergunta da data
    await c.turno("Boa noite quanto ta o iphone 15 de 256?")
    estoque, preco = _chamadas(c, 1)[1], _chamadas(c, 1)[2]
    assert estoque["etapa"] == "condicoes"
    assert estoque["cor_unica"] == "rosa" and "Pink" not in str(estoque)
    assert preco["status"] == "bloqueado" and preco["faltam"] == ["condicao"]
    # spec 052: o unico pedido de pergunta que volta ao LLM e o objetivo recalculado
    assert "proxima_pergunta" not in preco
    assert preco["objetivo"].startswith("OBJETIVO DO TURNO")
    assert "valores" not in preco and "R$" not in str(preco)
    t1 = c.canal.textos[-1]
    assert t1 == REESCRITA_T1
    assert t1.count("?") == 1 and t1.endswith("seminovo?")
    assert "últimas unidades" not in t1.lower() and "bateria" not in t1.lower()
    assert "quando" not in t1.lower() and "pink" not in t1.lower() and "R$" not in t1
    assert "ultimas_unidades" not in str(_chamadas(c, 1)).lower()
    assert "bateria" not in str(estoque).lower()
    assert len(c.llm.chamadas) == 2

    # turno 2: "Novo": a cor dita sem perguntar e so a pergunta da data
    await c.turno("Novo")
    estoque, preco = _chamadas(c, 3)[1], _chamadas(c, 3)[2]
    assert estoque["cor_unica"] == "rosa" and estoque["opcao"]["cor"] == "rosa"
    assert "Pink" not in str(estoque)
    assert preco["status"] == "bloqueado" and preco["faltam"] == ["data"]
    assert "proxima_pergunta" not in preco and "OBJETIVO DO TURNO" in preco["objetivo"]
    t2 = c.canal.textos[-1]
    assert "rosa" in t2 and "Pink" not in t2 and t2.count("?") == 1
    assert t2.endswith("comprar?")
    assert "cor você prefere" not in t2.lower() and "R$" not in t2
    assert len(c.llm.chamadas) == 4

    # turno 3: "Amanha": o preco com "rosa" (nunca "Pink") e a troca no fim (nao "a vista ou...")
    await c.turno("Amanha")
    preco = _chamadas(c, 5)[1]
    assert preco["status"] == "preco" and preco["preco_pix"] == "R$ 3.100,00"
    assert preco["parcelamento"] == {
        "parcelas": 18,
        "valor_parcela": "R$ 200,88",
        "limitada_ao_maximo": False,
    }
    assert "texto_pronto" not in preco
    assert preco["aparelho"]["cor"] == "rosa"  # em portugues, nunca "Pink"
    assert "Pink" not in str(preco)
    assert "troca" in preco["objetivo"]  # o passo seguinte vem do objetivo
    t3 = c.canal.textos[-1]
    assert t3.endswith("na troca?")
    assert "rosa" in t3 and "pink" not in t3.lower()
    assert "à vista ou" not in t3 and "simulação" not in t3 and "simulacao" not in t3
    assert "*R$ 3.100,00*" in t3 and "18x de R$ 200,88" in t3
    assert t3.count("?") == 1
    assert len(c.llm.chamadas) == 6


async def test_resposta_errada_do_turno_1_com_duas_perguntas_pede_reescrita() -> None:
    """O rascunho do caso real (com o pedido da data em forma de pergunta) volta a IA uma vez."""
    c = await _cenario([texto(RASCUNHO_DUAS_PERGUNTAS), texto(REESCRITA_T1)])
    await c.turno("Boa noite quanto ta o iphone 15 de 256?")

    assert len(c.llm.chamadas) == 2
    assert c.canal.textos == [REESCRITA_T1]
    nota = c.llm.chamadas[1].mensagens[-1]
    assert nota.papel == "user"
    faltas = [e.payload["faltas"] for e in c.eventos.registrados if e.tipo == "reescrita_pedida"]
    assert any("uma_pergunta" in f for f in faltas), faltas
