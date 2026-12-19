"""Spec 066 (EQ-516): o prompt fixo e as descricoes das ferramentas dizem o comportamento novo.

Caso real de 2026-12-19 (simulador): depois da recomendacao, o cliente perguntou duas vezes se o
iPhone 16 e melhor que o 15 e a IA nao respondeu: voltou para a pergunta do objetivo do turno. E o
"tanto faz" assumia a opcao mais cara. Agora a pergunta do cliente vem primeiro, a pergunta do
objetivo e opcional quando o objetivo disser, e o codigo assume a opcao mais em conta que atende o
uso (a capacidade sai do uso: fotos, videos e jogos).
"""

from __future__ import annotations

import re

from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.prompt import carregar_prefixo


def _escute() -> str:
    prefixo = carregar_prefixo()
    return prefixo.split("- Escute:")[1].split("\n- ")[0]


def _passo3() -> str:
    prefixo = carregar_prefixo()
    return prefixo.split("3. Entender o que ele precisa.")[1].split("\n   - ")[0]


def _definicao(nome: str) -> str:
    return next(d.descricao for d in CatalogoFerramentas().definicoes() if d.nome == nome)


def test_escute_manda_responder_a_pergunta_do_cliente_primeiro() -> None:
    escute = _escute()
    assert "responda primeiro" in escute
    assert "perguntou ou comentou" in escute


def test_escute_diz_que_a_pergunta_do_objetivo_so_e_opcional_quando_o_objetivo_disser() -> None:
    escute = _escute()
    assert "opcional" in escute
    # fora disso, a pergunta do objetivo continua
    assert "continua" in escute or "obrigatória" in escute


def test_prompt_nao_manda_assumir_a_opcao_mais_cara() -> None:
    prefixo = carregar_prefixo().lower()
    assert "mais cara" not in prefixo
    assert "mais caro" not in prefixo


def test_passo3_assume_a_opcao_mais_em_conta_que_atende_o_uso() -> None:
    passo3 = _passo3()
    assert "mais em conta" in passo3
    assert "atende o uso" in passo3
    assert "pode pedir outra" in passo3 or "me avisa" in passo3


def test_passo3_deduz_a_capacidade_pelo_uso_e_diz_qual_foi_assumida() -> None:
    passo3 = _passo3()
    assert re.search(r"fotos.*v[ií]deos.*jogos", passo3)
    assert "assumida" in passo3
    assert "pelo uso" in passo3


def test_regra_antiga_da_pergunta_ignorada_assume_o_padrao_em_conta() -> None:
    prefixo = carregar_prefixo()
    regra = prefixo.split("- Pergunta ignorada não se repete:")[1].split("\n")[0]
    assert "opção mais em conta" in regra


def test_descricoes_das_ferramentas_dizem_a_opcao_mais_em_conta_e_o_uso() -> None:
    for nome in ("consultar_estoque", "consultar_preco"):
        descricao = _definicao(nome)
        assert "mais cara" not in descricao, nome
        assert "mais em conta" in descricao, nome
        assert "uso" in descricao, nome


def test_instrucao_da_assumida_no_preco_distingue_o_motivo() -> None:
    from app.application.agente.ferramentas import preco

    texto = preco._USAR_ASSUMIDA
    assert "mais cara" not in texto
    assert "motivo" in texto
    assert "uso" in texto and "sem_preferencia" in texto
