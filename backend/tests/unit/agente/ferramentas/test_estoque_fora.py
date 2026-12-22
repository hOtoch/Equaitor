"""O que ficou de fora pelo orcamento ou pela cor recusada (spec 078, EQ-619): a consulta nunca
deixa a IA dizer que a loja nao tem o que ela tem. So ferramentas reais, sem LLM.
"""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.proximo_passo import Passo
from app.domain.valores import Capacidade, Dinheiro
from tests.unit.application.agente.apoio_ferramentas import criar_ambiente, item, na_rodada

_17 = "iPhone 17"
_256 = [
    item("IP17-256-PRETO", _17, 256, "Preto", 6299),
    item("IP17-256-BRANCO", _17, 256, "Branco", 6299),
]
_512_PRETO = item("IP17-512-PRETO", _17, 512, "Preto", 11000)
_512_ROSA = item("IP17-512-ROSA", _17, 512, "Rosa", 6500)
_PEDE_512: dict[str, Any] = {"modelo": _17, "capacidade": "512GB", "cor": None}
_SEM_CAPACIDADE: dict[str, Any] = {"modelo": _17, "capacidade": None, "cor": None}


def _estado(*, orcamento: int | None = None, recusadas: tuple[str, ...] = ()) -> EstadoAtendimento:
    estado = EstadoAtendimento(cores_recusadas=recusadas)
    if orcamento is None:
        return estado
    return replace(estado, ficha=estado.ficha.com(orcamento_max=Dinheiro(Decimal(orcamento))))


async def _consulta(
    itens: list[ItemEstoque],
    entrada: dict[str, Any],
    estado: EstadoAtendimento,
    fala: str = "quero o iphone 17 de 512gb",
) -> ResultadoFerramenta:
    base = await criar_ambiente(itens)
    return await na_rodada(base, "r1", fala).rodar("consultar_estoque", entrada, estado)


def _sem_preco_do_que_ficou_de_fora(r: ResultadoFerramenta) -> None:
    conteudo = json.dumps(r.conteudo, ensure_ascii=False)
    assert "R$" not in conteudo
    assert "11000" not in conteudo and "11.000" not in conteudo


async def test_a_pedida_acima_do_orcamento_vai_com_o_motivo() -> None:
    r = await _consulta([*_256, _512_PRETO], _PEDE_512, _estado(orcamento=7000))

    assert r.conteudo["etapa"] == "capacidades"
    assert [c["capacidade"] for c in r.conteudo["capacidades"]] == ["256GB"]
    assert r.conteudo["fora_da_oferta"] == "a de 512GB passa do orçamento dele"
    assert "acima_do_orcamento" not in r.conteudo
    assert "Não há 512GB" not in r.conteudo["mensagem"]
    _sem_preco_do_que_ficou_de_fora(r)
    assert r.estado.capacidade_perguntada == CapacidadePerguntada(
        _17, 256, pedida_gb=512, fora=((512, "orcamento"),)
    )
    assert r.estado.ficha.interesse.capacidade is None
    assert r.passo is not None and r.passo.passo is Passo.CAPACIDADE
    assert r.passo.detalhe["fora"] == "a de 512GB passa do orçamento dele"


async def test_a_pedida_so_na_cor_recusada_vai_com_o_motivo() -> None:
    r = await _consulta([*_256, _512_ROSA], _PEDE_512, _estado(recusadas=("rosa",)))

    assert r.conteudo["etapa"] == "capacidades"
    assert "só tem em rosa" in r.conteudo["fora_da_oferta"]
    assert "so_cor_recusada" not in r.conteudo
    assert r.estado.capacidade_perguntada == CapacidadePerguntada(
        _17, 256, pedida_gb=512, fora=((512, "cor_recusada:rosa"),)
    )


async def test_pelos_dois_motivos_sai_um_so() -> None:
    """So em rosa e, ainda por cima, acima do orcamento: dizer a cor e verdade."""
    caro = item("IP17-512-ROSA-CARO", _17, 512, "Rosa", 11000)
    r = await _consulta([*_256, caro], _PEDE_512, _estado(orcamento=7000, recusadas=("rosa",)))

    assert r.estado.capacidade_perguntada is not None
    assert r.estado.capacidade_perguntada.fora == ((512, "cor_recusada:rosa"),)


async def test_sem_capacidade_pedida_segue_o_fluxo_e_cita_o_que_saiu() -> None:
    """Ele nao disse qual queria: a consulta segue como antes (a unica entra na ficha), mas a IA
    nao le que ela e a unica do modelo e recebe a outra, com o motivo."""
    r = await _consulta(
        [*_256, _512_PRETO], _SEM_CAPACIDADE, _estado(orcamento=7000), "quero o iphone 17"
    )

    assert r.conteudo["etapa"] == "cores"
    assert r.conteudo["fora_da_oferta"] == "a de 512GB passa do orçamento dele"
    assert "a de 512GB passa do orçamento dele" in r.conteudo["mensagem"]
    assert "única capacidade" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert r.estado.ficha.interesse.capacidade == Capacidade(256)
    _sem_preco_do_que_ficou_de_fora(r)


async def test_a_capacidade_que_ele_escolheu_nao_cita_a_outra() -> None:
    r = await _consulta(
        [*_256, _512_PRETO],
        {**_PEDE_512, "capacidade": "256GB"},
        _estado(orcamento=7000),
        "quero o iphone 17 de 256gb",
    )

    assert "fora_da_oferta" not in r.conteudo


async def test_modelo_que_o_cliente_nao_disse_leva_o_motivo_no_passo() -> None:
    """Sem pergunta guardada (ele nao citou o modelo), o objetivo ainda nao pode dizer que a loja
    "so tem" a de 256GB."""
    r = await _consulta([*_256, _512_PRETO], _PEDE_512, _estado(orcamento=7000), "o que tem?")

    assert r.estado.capacidade_perguntada is None
    assert r.passo is not None
    assert r.passo.detalhe["fora"] == "a de 512GB passa do orçamento dele"


async def test_condicao_pedida_nao_vira_nao_ha_da_capacidade_que_existe() -> None:
    """Pediu o 512GB seminovo, que existe acima do orcamento: nada de "nao ha seminovo"."""
    semi = item("IP17-512-SEMI", _17, 512, "Preto", 11000, condicao=Condicao.SEMINOVO, bateria=90)
    r = await _consulta(
        [*_256, semi],
        {**_PEDE_512, "condicao": "seminovo"},
        _estado(orcamento=7000),
        "quero o iphone 17 de 512gb seminovo",
    )

    assert r.conteudo["etapa"] == "capacidades"
    assert "Não há" not in r.conteudo["mensagem"]
    assert r.conteudo["fora_da_oferta"] == "a de 512GB passa do orçamento dele"


async def test_nada_sobrando_no_orcamento_segue_como_antes() -> None:
    r = await _consulta([*_256, _512_PRETO], _PEDE_512, _estado(orcamento=2000))

    assert r.conteudo["acima_do_orcamento"] is True
    assert "fora_da_oferta" not in r.conteudo


async def test_varias_sobrando_segue_como_antes() -> None:
    mais = item("IP17-128-PRETO", _17, 128, "Preto", 5999)
    r = await _consulta([mais, *_256, _512_PRETO], _PEDE_512, _estado(orcamento=7000))

    assert r.conteudo["acima_do_orcamento"] is True
    assert "Não há" not in json.dumps(r.conteudo, ensure_ascii=False)


async def test_cor_recusada_com_varias_sobrando_segue_como_antes() -> None:
    mais = item("IP17-128-PRETO", _17, 128, "Preto", 5999)
    r = await _consulta([mais, *_256, _512_ROSA], _PEDE_512, _estado(recusadas=("rosa",)))

    assert r.conteudo["so_cor_recusada"] is True


async def test_capacidade_que_nao_existe_continua_sem_motivo() -> None:
    r = await _consulta(list(_256), _PEDE_512, _estado(orcamento=7000))

    assert "Não há 512GB" in r.conteudo["mensagem"]
    assert "fora_da_oferta" not in r.conteudo
    assert r.estado.ficha.interesse.capacidade is None
    assert r.estado.capacidade_perguntada == CapacidadePerguntada(_17, 256, pedida_gb=512)


async def test_tanto_faz_grava_sem_dizer_que_e_a_unica_capacidade() -> None:
    r = await _consulta(
        [*_256, _512_PRETO],
        {**_SEM_CAPACIDADE, "sem_preferencia": ["capacidade"]},
        _estado(orcamento=7000),
        "quero o iphone 17, a capacidade tanto faz",
    )

    assert "única capacidade" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert r.estado.ficha.interesse.capacidade in (None, Capacidade(256))
    assert r.estado.capacidade_perguntada is None


@pytest.mark.parametrize("campo", ["recusada", "pedida_gb", "oferecido"])
async def test_consulta_nova_nao_perde_o_que_o_cliente_ja_respondeu(campo: str) -> None:
    respondida = CapacidadePerguntada(
        _17, 256, pedida_gb=512, recusada=True, oferecido="iPhone 17 Pro"
    )
    estado = replace(
        _estado(),
        ficha=_estado().ficha.com_interesse(modelo=_256[0].modelo),
        capacidade_perguntada=respondida,
    )

    r = await _consulta(list(_256), _SEM_CAPACIDADE, estado, "quanto custa?")

    assert r.estado.capacidade_perguntada is not None
    assert getattr(r.estado.capacidade_perguntada, campo) == getattr(respondida, campo)
