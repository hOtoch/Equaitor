"""`consultar_preco` com a trava da spec 023: sem faixa, pedir a cor (issue #390) e, desde a spec
037, a condição como etapa (os dois preços saíram).

Rodada 4 de testes (2026-12-09): o cliente Dominante ficou 4 mensagens sem preço, a IA pedindo a
cor; o cliente Analítico recebeu só "a partir de R$ X" (a faixa contava como falha); em outro caso
a IA disse "depende da cor" com as cores no mesmo preço. Agora o preço trava em modelo +
capacidade + condição + data; a cor só segura o valor quando muda o preço.
"""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import date
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import preco
from app.domain.estoque import Condicao
from app.domain.pagamento import PixDinheiro, calcular_pagamento
from app.domain.preferencia import CampoPreferencia
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    Ambiente,
    criar_ambiente,
    item,
    sem_valores,
)

SEMI = Condicao.SEMINOVO
ITENS = [
    # iPhone 15 128GB: novo com as duas cores no mesmo preco; seminovo de uma cor so
    item("IP15-128-NOVO-PRETO", "iPhone 15", 128, "Preto", 5499, 3),
    item("IP15-128-NOVO-AZUL", "iPhone 15", 128, "Azul", 5499, 2),
    item("IP15-128-SEMI-PRETO", "iPhone 15", 128, "Preto", 4299, 1, SEMI, 90),
    item("IP15-256-NOVO-PRETO", "iPhone 15", 256, "Preto", 6499, 2),
    # iPhone 14 128GB novo: cores com precos diferentes
    item("IP14-128-NOVO-PRETO", "iPhone 14", 128, "Preto", 5499, 3),
    item("IP14-128-NOVO-ROSA", "iPhone 14", 128, "Rosa", 5299, 2),
    # iPhone 13: um item so
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
]
IP15_128 = {"modelo": "iPhone 15", "capacidade": "128GB"}
IP15_128_NOVO = IP15_128 | {"condicao": "novo"}
IP14_128_NOVO = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}
DATA = date(2026, 12, 12)


async def _amb() -> Ambiente:
    return await criar_ambiente(ITENS)


def _estado(
    modelo: str | None = None,
    *,
    capacidade: int | None = None,
    condicao: Condicao | None = None,
    cor: str | None = None,
    data: bool = True,
    sem_preferencia: frozenset[CampoPreferencia] = frozenset(),
    **campos: Any,
) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha
    if data:
        ficha = ficha.com(data_prevista_compra=DATA)
    if modelo is not None:
        ficha = ficha.com_interesse(
            modelo=ModeloAparelho.de(modelo),
            capacidade=None if capacidade is None else Capacidade(capacidade),
            condicao=condicao,
            cor=cor,
            sem_preferencia=sem_preferencia,
        )
    return EstadoAtendimento(ficha=ficha, **campos)


async def _passo(amb: Ambiente, entrada: dict[str, Any], estado: EstadoAtendimento) -> Candidato:
    """O `passo` do retorno (a copia para o `ResultadoFerramenta` e do catalogo, spec 052)."""
    saida = await preco.FERRAMENTAS[0].handler(entrada, estado, amb.ctx)
    assert saida.passo is not None, saida.conteudo
    return saida.passo


def _so_fatos_do_bloqueio(c: dict[str, Any]) -> None:
    """Spec 037 (conversa de 2026-12-14) e spec 052: o bloqueio nao manda perguntar nem dar o
    tamanho da resposta; diz o que trava e proibe citar valor. A pergunta, com a justificativa
    na mesma frase, e do objetivo do turno (o `passo` leva `motivo="preco"`)."""
    assert "proxima_pergunta" not in c
    assert "não cite valores" in c["mensagem"].lower()
    assert "só essa frase" not in c["mensagem"]
    assert "outras perguntas" not in c["mensagem"]


async def _pix(amb: Ambiente, base: int) -> Dinheiro:
    return (await _conta(amb, base, PixDinheiro())).total_pago


async def _conta(amb: Ambiente, base: int, forma: Any) -> Any:
    cfg = await amb.casos.obter_preco(amb.loja_id)
    taxas = await amb.casos.obter_taxas(amb.loja_id)
    assert cfg is not None
    zero = Dinheiro.zero()
    return calcular_pagamento(Dinheiro(Decimal(base)), zero, zero, forma, cfg.regras, taxas)


# --- data: trava total -------------------------------------------------------------------------


@pytest.mark.parametrize("pedidos", [0, 1])
async def test_sem_data_bloqueia_no_primeiro_pedido(pedidos: int) -> None:
    """Spec 023: sem a data da compra o valor nao sai por insistencia (rodada 4, 2026-12-09: o
    preco saia por insistencia, nao por decisao). Spec 059: so o 2o pedido do mesmo aparelho
    libera (`test_consultar_preco_segundo_pedido.py`); ate la a data trava."""
    amb = await _amb()
    estado = _estado("iPhone 15", capacidade=128, data=False, pedidos_sem_valor=pedidos)
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "bloqueado"
    assert c["bloqueado"] is True
    assert c["faltam"] == ["data"]
    sem_valores(c)
    _so_fatos_do_bloqueio(c)
    passo = await _passo(amb, IP15_128_NOVO, estado)
    assert passo.passo is Passo.DATA


async def test_a_data_bloqueada_leva_a_justificativa_no_passo() -> None:
    """Spec 037 e 052: a pergunta da data nasce com a justificativa na mesma frase (o tom vem do
    estilo do turno, no decisor)."""
    amb = await _amb()
    passo = await _passo(amb, IP15_128_NOVO, _estado(data=False))
    assert (passo.passo, passo.detalhe) == (Passo.DATA, {"motivo": "preco"})


async def test_ainda_nao_sei_a_data_conta_como_respondida() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 14",
        capacidade=128,
        data=False,
        sem_preferencia=frozenset({CampoPreferencia.DATA_COMPRA}),
    )
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, estado)
    assert r.conteudo["status"] == "pedir_cor"


async def test_ainda_nao_sei_dito_na_fala_libera_e_fica_registrado() -> None:
    """A IA perguntou a data e o cliente disse "ainda nao sei": conta como resposta e nao volta a
    ser perguntada (fica na ficha)."""
    amb = await _amb()
    estado = _estado("iPhone 14", capacidade=128, data=False, perguntas_anteriores=("data",))
    ctx = replace(amb.ctx, fala_do_cliente="ainda não sei")
    r = await amb.catalogo.executar("consultar_preco", IP14_128_NOVO, estado, ctx)
    assert r.conteudo["status"] == "pedir_cor"
    assert CampoPreferencia.DATA_COMPRA in r.estado.ficha.interesse.sem_preferencia


async def test_nao_sei_sem_a_pergunta_da_data_nao_libera() -> None:
    amb = await _amb()
    estado = _estado("iPhone 15", capacidade=128, data=False)
    ctx = replace(amb.ctx, fala_do_cliente="não sei, quanto é?")
    r = await amb.catalogo.executar("consultar_preco", IP15_128_NOVO, estado, ctx)
    assert r.conteudo["status"] == "bloqueado"


async def test_bloqueado_nao_altera_o_estado() -> None:
    amb = await _amb()
    estado = _estado(data=False)
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    assert r.estado == estado


# --- capacidade: sem faixa ---------------------------------------------------------------------


@pytest.mark.parametrize("ignorada", [False, True])
async def test_sem_faixa(ignorada: bool) -> None:
    """Rodada 4 (2026-12-09): o Analitico recebeu so "a partir de R$ X". Sem capacidade nao sai
    valor nenhum, nem faixa, mesmo se o cliente ignorou a pergunta antes."""
    amb = await _amb()
    estado = _estado(data=True, pedidos_de_preco=3, capacidade_ignorada=ignorada)
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, estado)
    assert not r.erro, r.conteudo
    c = r.conteudo
    assert c["status"] == "bloqueado"
    assert c["faltam"] == ["capacidade"]
    assert "a partir de" not in json.dumps(c, ensure_ascii=False).lower()
    sem_valores(c)
    _so_fatos_do_bloqueio(c)
    assert (await _passo(amb, {"modelo": "iPhone 15"}, estado)).passo is Passo.CAPACIDADE


async def test_capacidade_unica_nao_precisa_ser_dita() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 13"}, _estado())
    assert r.conteudo["status"] == "preco"


# --- condicao nao dita: bloqueia com a pergunta da condicao (spec 037) -------------------------


async def test_condicao_nao_dita_bloqueia_com_a_pergunta_da_condicao() -> None:
    """Spec 037 (caso de 2026-12-14): antes saiam os dois precos (spec 023); agora a condicao e
    uma etapa, perguntada antes da data, e nenhum valor sai."""
    amb = await _amb()
    for data in (True, False):
        estado = _estado("iPhone 15", capacidade=128, data=data)
        r = await amb.rodar("consultar_preco", IP15_128, estado)
        assert not r.erro, r.conteudo
        c = r.conteudo
        assert c["status"] == "bloqueado"
        assert c["faltam"] == ["condicao"]
        sem_valores(c)
        _so_fatos_do_bloqueio(c)
        assert (await _passo(amb, IP15_128, estado)).passo is Passo.CONDICAO


async def test_condicao_bloqueada_nao_grava_preco_mostrado() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128, _estado("iPhone 15", capacidade=128))
    assert r.estado.preco_mostrado is None


async def test_condicao_bloqueia_mesmo_com_cores_de_precos_diferentes() -> None:
    amb = await criar_ambiente(
        [
            item("A-NOVO-PRETO", "iPhone 12", 64, "Preto", 3000),
            item("A-NOVO-ROSA", "iPhone 12", 64, "Rosa", 2800),
            item("A-SEMI", "iPhone 12", 64, "Preto", 2500, 1, SEMI, 85),
        ]
    )
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 12"}, _estado())
    assert r.conteudo["status"] == "bloqueado"
    assert r.conteudo["faltam"] == ["condicao"]


async def test_condicao_sem_preferencia_vale_a_mais_em_conta() -> None:
    """Spec 066: o "tanto faz" na condicao assume a de menor preco (o seminovo), nao a mais cara."""
    amb = await _amb()
    estado = _estado(
        "iPhone 15", capacidade=128, sem_preferencia=frozenset({CampoPreferencia.CONDICAO})
    )
    r = await amb.rodar("consultar_preco", IP15_128, estado)
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["preco_pix"] == str(await _pix(amb, 4299))


async def test_so_uma_condicao_em_estoque_nao_gera_dois_precos() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 13"}, _estado())
    assert r.conteudo["status"] == "preco"


async def test_condicao_dita_nao_gera_dois_precos() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado())
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["preco_pix"] == str(await _pix(amb, 5499))


# --- cor: so segura quando muda o preco --------------------------------------------------------


async def test_cores_no_mesmo_preco_sai_o_valor_sem_cor_escolhida() -> None:
    """Rodada 4 (2026-12-09): a IA disse "depende da cor" com Preto e Azul no mesmo preco."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado())
    c = r.conteudo
    assert c["status"] == "preco"
    assert c["preco_pix"] == str(await _pix(amb, 5499))
    assert "depende" not in json.dumps(c, ensure_ascii=False).lower()
    assert "na cor" not in c["frase_reserva"]  # o cliente nao escolheu: nao cita uma cor


async def test_pergunta_final_e_a_cor() -> None:
    """M39 (2026-12-11): com as cores no mesmo preco, a pergunta da mensagem e a cor, no lugar de
    "a vista ou simulacao" (uma pergunta por mensagem)."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado())
    texto = r.conteudo["frase_reserva"]
    assert "?" not in texto and texto.endswith(".")
    assert "à vista ou" not in texto
    assert "**Preto" not in texto
    passo = await _passo(amb, IP15_128_NOVO, _estado())
    assert passo.passo is Passo.COR
    assert sorted(c.lower() for c in passo.detalhe["cores"].split(", ")) == ["azul", "preto"]


async def test_cor_dita_sem_pergunta() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado("iPhone 15", cor="Preto"))
    texto = r.conteudo["frase_reserva"]
    assert "Qual cor" not in texto and "?" not in texto
    passo = await _passo(amb, IP15_128_NOVO, _estado("iPhone 15", cor="Preto"))
    assert passo.passo is Passo.TROCA


async def test_tanto_faz_na_cor_sem_pergunta() -> None:
    amb = await _amb()
    estado = _estado("iPhone 15", sem_preferencia=frozenset({CampoPreferencia.COR}))
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    assert "Qual cor" not in r.conteudo["frase_reserva"]


async def test_cor_unica_nao_pergunta_a_cor() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128 | {"condicao": "seminovo"}, _estado())
    assert "Qual cor" not in r.conteudo["frase_reserva"]


async def test_pedir_cor_sem_valor() -> None:
    """Rodada 4 (2026-12-09): Dominante, 4 mensagens sem preco pedindo a cor. Com cores de preco
    diferente a lista sai inteira e o aviso diz por que a cor e necessaria; nenhum valor."""
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, _estado())
    c = r.conteudo
    assert c["status"] == "pedir_cor"
    texto = c["frase_reserva"]
    assert texto.startswith("Tem nas cores Preto e Rosa.")
    assert "cor" in texto.lower() and "valor" in texto.lower()
    assert "?" not in texto
    assert "R$" not in json.dumps(c, ensure_ascii=False)
    assert "preco_pix" not in c


async def test_pedir_cor_soma_uma_vez() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, _estado())
    assert r.estado.vezes_cor_pedida == 1


async def test_segunda_vez_insiste_e_a_terceira_sai_a_mais_em_conta_com_a_cor() -> None:
    amb = await _amb()
    r1 = await amb.rodar("consultar_preco", IP14_128_NOVO, _estado())
    r2 = await amb.rodar("consultar_preco", IP14_128_NOVO, r1.estado)
    assert r2.conteudo["status"] == "pedir_cor"
    assert r2.conteudo["frase_reserva"] != r1.conteudo["frase_reserva"]
    assert "Tem nas cores Preto e Rosa." in r2.conteudo["frase_reserva"]
    assert "R$" not in json.dumps(r2.conteudo, ensure_ascii=False)
    assert r2.estado.vezes_cor_pedida == 2
    r3 = await amb.rodar("consultar_preco", IP14_128_NOVO, r2.estado)
    c = r3.conteudo
    assert c["status"] == "preco"
    assert c["preco_pix"] == str(await _pix(amb, 5299))  # spec 066: a cor de menor preco
    assert "na cor rosa" in c["frase_reserva"]


async def test_tanto_faz_depois_da_primeira_pergunta_sai_a_mais_em_conta() -> None:
    amb = await _amb()
    r1 = await amb.rodar("consultar_preco", IP14_128_NOVO, _estado())
    estado = r1.estado
    ficha = estado.ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 14"),
        sem_preferencia=frozenset({CampoPreferencia.COR}),
    )
    r2 = await amb.rodar("consultar_preco", IP14_128_NOVO, replace(estado, ficha=ficha))
    assert r2.conteudo["status"] == "preco"
    assert "na cor rosa" in r2.conteudo["frase_reserva"]


async def test_cor_escolhida_vale_o_preco_daquela_cor() -> None:
    amb = await _amb()
    estado = _estado("iPhone 14", capacidade=128, condicao=Condicao.NOVO, cor="Rosa")
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, estado)
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["preco_pix"] == str(await _pix(amb, 5299))
    assert "na cor rosa" in r.conteudo["frase_reserva"]


async def test_cor_inexistente_diz_que_nao_tem_e_lista_todas() -> None:
    """Rodada 4 (2026-12-09): o Influente pediu rosa/lilas sem receber as alternativas."""
    amb = await _amb()
    estado = _estado("iPhone 14", capacidade=128, condicao=Condicao.NOVO, cor="lilás")
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, estado)
    c = r.conteudo
    assert c["status"] == "pedir_cor"
    assert "Não temos lilás nessa versão, mas temos nas cores Preto e Rosa." in c["frase_reserva"]


async def test_vezes_da_cor_zera_quando_muda_a_condicao_ou_a_capacidade() -> None:
    amb = await criar_ambiente(
        [
            item("A-N-PRETO", "iPhone 12", 64, "Preto", 3000),
            item("A-N-ROSA", "iPhone 12", 64, "Rosa", 2800),
            item("A-S-PRETO", "iPhone 12", 64, "Preto", 2500, 1, SEMI, 85),
            item("A-S-ROSA", "iPhone 12", 64, "Rosa", 2300, 1, SEMI, 85),
            item("B-N-PRETO", "iPhone 12", 128, "Preto", 3500),
            item("B-N-ROSA", "iPhone 12", 128, "Rosa", 3300),
        ]
    )
    base = {"modelo": "iPhone 12", "capacidade": "64GB"}
    r1 = await amb.rodar("consultar_preco", base | {"condicao": "novo"}, _estado())
    r2 = await amb.rodar("consultar_preco", base | {"condicao": "novo"}, r1.estado)
    assert r2.estado.vezes_cor_pedida == 2  # insistiu
    # trocou a condicao: volta a pedir (sem insistencia) e o contador recomeca
    r3 = await amb.rodar("consultar_preco", base | {"condicao": "seminovo"}, r2.estado)
    assert r3.conteudo["status"] == "pedir_cor"
    assert r3.estado.vezes_cor_pedida == 1
    # trocou a capacidade
    r4 = await amb.rodar(
        "consultar_preco",
        {"modelo": "iPhone 12", "capacidade": "128GB", "condicao": "novo"},
        r2.estado,
    )
    assert r4.conteudo["status"] == "pedir_cor"
    assert r4.estado.vezes_cor_pedida == 1


# --- preco exato: o que fica gravado -----------------------------------------------------------


async def test_preco_exato_grava_o_preco_mostrado() -> None:
    """#392 le `preco_mostrado` para oferecer a cor mais barata."""
    amb = await _amb()
    estado = _estado("iPhone 14", capacidade=128, condicao=Condicao.NOVO, cor="Preto")
    r = await amb.rodar("consultar_preco", IP14_128_NOVO, estado)
    assert r.estado.preco_mostrado == {"sku": "IP14-128-NOVO-PRETO", "preco_pix": "5499.00"}


async def test_item_confirmado_sai_pelo_preco_exato() -> None:
    amb = await _amb()
    estado = _estado("iPhone 14", capacidade=128, condicao=Condicao.NOVO)
    ficha = estado.ficha.com_interesse(sku_estoque_confirmado="IP14-128-NOVO-ROSA")
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 14"}, replace(estado, ficha=ficha))
    assert r.conteudo["status"] == "preco"
    assert r.conteudo["sku"] == "IP14-128-NOVO-ROSA"
    assert r.estado.preco_mostrado == {"sku": "IP14-128-NOVO-ROSA", "preco_pix": "5299.00"}


async def test_a_vista_vem_da_mesma_conta_da_proposta() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 13"}, _estado())
    assert r.conteudo["preco_pix"] == str(await _pix(amb, 2399))


async def test_cor_recusada_nao_conta_na_decisao_do_preco() -> None:
    """Revisao do PR #393 (2026-12-10): o cliente disse "nada de preto" e o iPhone 14 128GB novo
    tem Preto (R$ 5.499) e Rosa (R$ 5.299). A cor recusada entrava na decisao: a IA pedia a cor
    com o Preto na lista e, depois de insistir, passava o preco do Preto. Sem ela so sobra a
    Rosa, e o valor sai ja na 1a consulta."""
    amb = await _amb()
    estado = _estado(cores_recusadas=("preto",))

    r = await amb.rodar("consultar_preco", IP14_128_NOVO, estado)

    assert r.conteudo["status"] == "preco"
    assert r.conteudo["preco_pix"] == str(await _pix(amb, 5299))
    assert "Preto" not in r.conteudo["frase_reserva"]


async def test_so_a_cor_recusada_em_estoque_segue_com_ela() -> None:
    """Sem outra cor, a recusada continua valendo (mesmo criterio do consultar_estoque)."""
    amb = await _amb()
    estado = _estado(cores_recusadas=("azul",))

    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 13", "capacidade": "128GB"}, estado)

    assert r.conteudo["status"] == "preco"


# --- pergunta final: avaliacao -> cor -> troca -> pagamento (spec 037, EQ-249) ------------------


def _com_troca(estado: EstadoAtendimento, tem_troca: bool | None) -> EstadoAtendimento:
    return replace(estado, ficha=estado.ficha.com(tem_troca=tem_troca))


async def test_caso_pink_diz_rosa_e_termina_na_troca() -> None:
    """Conversa de 2026-12-14 (simulador): o cliente pediu o iPhone novo, a condicao e a data ja
    estavam ditas, e o preco saiu "na cor Pink" (a lista dizia "rosa") terminando em "a vista ou
    simulacao?", sem perguntar da troca."""
    amb = await criar_ambiente([item("IP17-256-PINK", "iPhone 17", 256, "Pink", 8999)])
    estado = _estado("iPhone 17", capacidade=256, condicao=Condicao.NOVO, cor="Pink")
    pedido = {"modelo": "iPhone 17", "capacidade": "256GB", "condicao": "novo"}
    r = await amb.rodar("consultar_preco", pedido, estado)
    assert r.conteudo["status"] == "preco"
    texto = r.conteudo["frase_reserva"]
    assert "na cor rosa" in texto
    assert "Pink" not in texto
    assert "?" not in texto
    passo = await _passo(amb, pedido, estado)
    assert passo.passo is Passo.TROCA


async def test_texto_do_preco_no_tom_leve_nao_traz_pergunta() -> None:
    amb = await _amb()
    estado = _estado("iPhone 15", cor="Preto", registro_cliente="informal")
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    assert "?" not in r.conteudo["frase_reserva"]
    assert (await _passo(amb, IP15_128_NOVO, estado)).passo is Passo.TROCA


async def test_sem_troca_pergunta_o_pagamento() -> None:
    amb = await _amb()
    estado = _com_troca(_estado("iPhone 15", cor="Preto"), False)
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    assert "?" not in r.conteudo["frase_reserva"]
    passo = await _passo(amb, IP15_128_NOVO, estado)
    assert (passo.passo, passo.detalhe) == (
        Passo.PAGAMENTO_TIPO,
        {"pagamento": "vista_ou_simulacao"},
    )


async def test_cores_no_mesmo_preco_a_cor_vem_antes_da_troca() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado())
    texto = r.conteudo["frase_reserva"]
    assert "troca" not in texto and "?" not in texto
    assert (await _passo(amb, IP15_128_NOVO, _estado())).passo is Passo.COR


async def test_avaliacao_do_usado_pela_metade_vem_antes_da_cor_e_da_troca() -> None:
    amb = await _amb()
    estado = _com_troca(_estado(), True)
    estado = replace(
        estado,
        ficha=estado.ficha.com_usado(
            modelo=ModeloAparelho.de("iPhone 12"), capacidade=Capacidade(64), tela_danificada=False
        ),
    )
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, estado)
    texto = r.conteudo["frase_reserva"]
    assert "Qual cor" not in texto and "?" not in texto
    assert (await _passo(amb, IP15_128_NOVO, estado)).passo is Passo.USADO_TRASEIRA


# --- opcao assumida (spec 037): "tanto faz" ou pergunta ignorada --------------------------------


async def test_condicao_sem_preferencia_assume_a_mais_em_conta_e_diz_qual() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 15",
        capacidade=128,
        cor="Preto",
        sem_preferencia=frozenset({CampoPreferencia.CONDICAO}),
    )
    r = await amb.rodar("consultar_preco", IP15_128, estado)
    c = r.conteudo
    assert c["status"] == "preco"
    assert c["preco_pix"] == str(await _pix(amb, 4299))
    assert c["assumida"] == [
        {
            "campo": "condicao",
            "escolhida": "seminovo",
            "outra": "novo",
            "motivo": "sem_preferencia",
        }
    ]
    assert "Te passo o valor do seminovo; se preferir o novo, me avisa." in c["frase_reserva"]
    assert "?" not in c["frase_reserva"]
    assert (await _passo(amb, IP15_128, estado)).passo is Passo.TROCA
    assert "assumida" in c["mensagem"].lower() or "opção" in c["mensagem"]


async def test_assumida_no_texto_sem_assumir_nada_nao_traz_a_chave() -> None:
    amb = await _amb()
    r = await amb.rodar("consultar_preco", IP15_128_NOVO, _estado("iPhone 15", cor="Preto"))
    assert "assumida" not in r.conteudo
    assert "me avisa" not in r.conteudo["frase_reserva"]


async def test_capacidade_e_condicao_sem_preferencia_dizem_as_duas() -> None:
    amb = await _amb()
    estado = _estado(
        "iPhone 15",
        cor="Preto",
        sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE, CampoPreferencia.CONDICAO}),
    )
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, estado)
    c = r.conteudo
    assert c["status"] == "preco"
    # spec 066: a menor capacidade (128GB) e, nela, a condicao de menor preco (o seminovo)
    assert c["preco_pix"] == str(await _pix(amb, 4299))
    assert {"campo": "capacidade", "escolhida": "128GB", "motivo": "sem_preferencia"} in c[
        "assumida"
    ]
    assert [a["campo"] for a in c["assumida"]] == ["capacidade", "condicao"]
