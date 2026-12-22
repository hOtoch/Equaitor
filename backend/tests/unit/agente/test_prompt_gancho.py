"""Spec 066, rodada de correcao C1 (EQ-516): a pergunta do proximo passo nasce do que a IA acabou
de dizer, com o motivo, e a resposta nao tem limite de frases nem repete o cliente.

Caso real (avaliacao do dono, 2026-12-19, loja demo): depois de responder "qual dos 2 e melhor
para foto?" a IA colou "Quando voce pensa em comprar?" sem ligacao; e, com o cliente dizendo
"amanha" (domingo, loja fechada), escreveu "A compra e para amanha, domingo, mas a loja estara
fechada", repetindo o cliente em vez de propor outro dia. A causa era a instrucao: "2 ou 3 frases"
no prompt fixo, "no maximo 3 frases" no lembrete da mensagem de estado e uma pergunta-modelo que
nao pedia ligacao nem motivo. O codigo nao cola pergunta nenhuma.
"""

from __future__ import annotations

import re
from datetime import date

from app.application.agente.prompt import carregar_prefixo, mensagem_estado
from app.domain.ficha import Ficha
from app.domain.proximo_passo import (
    _COMO_PERGUNTAR,
    PERGUNTA_OPCIONAL,
)


def _antes_das_conversas() -> str:
    return carregar_prefixo().split("# Conversas modelo", 1)[0]


def test_prompt_fixo_sem_limite_de_frases() -> None:
    prefixo = carregar_prefixo()
    assert "2 ou 3 frases" not in prefixo
    assert not re.search(r"\b(2|3|duas|tr[eê]s)\s+frases", prefixo)
    assert "em português do Brasil" in prefixo  # o resto da regra continua


def test_prompt_fixo_pede_a_pergunta_ligada_ao_que_foi_dito_com_o_motivo() -> None:
    antes = _antes_das_conversas()
    inicio = antes.index("# Como conversar")
    regras = antes[inicio : antes.index("# Estilo da conversa")]
    assert "nasce do que você acabou de dizer" in regras
    assert "motivo" in regras
    assert "nunca colada no fim" in regras


def test_prompt_fixo_manda_nao_repetir_o_cliente_nem_narrar_o_raciocinio() -> None:
    regras = _antes_das_conversas()
    assert "não repita o que o cliente disse" in regras.lower()
    assert "raciocínio" in regras
    assert "consequência" in regras and "saída" in regras


def test_lembrete_da_mensagem_de_estado_sem_limite_de_frases() -> None:
    estado = mensagem_estado(
        Ficha(),
        hoje=date(2026, 12, 19),
        estoque_consultado=False,
        proposta_apresentada=False,
        desconto_liberado=False,
        handoff_solicitado=False,
        objetivo="OBJETIVO DO TURNO: nenhuma pergunta.",
    )
    assert "no máximo uma pergunta" in estado  # a pergunta unica fica
    assert "frases" not in estado.split("Lembretes:", 1)[1].split("\n", 1)[0]


def test_como_perguntar_pede_pergunta_ligada_ao_que_foi_dito_com_o_motivo() -> None:
    assert "ligada ao que você disse" in _COMO_PERGUNTAR
    assert "motivo" in _COMO_PERGUNTAR
    assert "sem mudar o assunto" in _COMO_PERGUNTAR
    assert "não faça outra pergunta" not in _COMO_PERGUNTAR


def test_pergunta_opcional_continua_coerente() -> None:
    assert "responda primeiro" in PERGUNTA_OPCIONAL.lower()
    assert "opcional" in PERGUNTA_OPCIONAL


def test_conversas_modelo_mostram_o_gancho_e_a_loja_fechada() -> None:
    bloco = carregar_prefixo().split("# Conversas modelo", 1)[1]
    assert "gancho" in bloco  # a anotacao do objetivo do turno diz que a pergunta nasce da resposta
    assert re.search(r"loja fechada|loja não abre|fechada (amanhã|no domingo)", bloco, re.I)


def test_prompt_fixo_dispensa_o_motivo_em_cor_capacidade_e_condicao() -> None:
    """Spec 076 (conversa de 2026-12-22): "Qual cor voce prefere para eu verificar as opcoes?",
    depois de a IA ja ter verificado. O prompt fixo mandava sempre dizer o motivo."""
    regras = _antes_das_conversas()
    regra = regras.split("- A pergunta do próximo passo", 1)[1].split("\n", 1)[0]
    assert "(cor, capacidade e novo ou seminovo dispensam)" in regra


def test_lembrete_so_pede_o_motivo_quando_o_objetivo_pedir() -> None:
    estado = mensagem_estado(
        Ficha(),
        hoje=date(2026, 12, 22),
        estoque_consultado=False,
        proposta_apresentada=False,
        desconto_liberado=False,
        handoff_solicitado=False,
        objetivo="OBJETIVO DO TURNO: nenhuma pergunta.",
    )
    lembrete = estado.split("Lembretes:", 1)[1].split("\n", 1)[0]
    assert "com o motivo quando o objetivo pedir" in lembrete
