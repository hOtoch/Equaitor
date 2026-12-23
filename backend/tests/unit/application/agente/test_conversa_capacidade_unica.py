"""Conversa da capacidade unica (spec 078, EQ-618): o sistema guarda o que mandou perguntar e
confere o "sim" contra esse dado, nao contra as palavras da frase da IA. Ferramentas e ganchos
reais, LLM fake.
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.config.entradas import EntradaLinhaEstoque
from app.application.llm import MensagemLLM
from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.estoque import ItemEstoque
from app.domain.proximo_passo import PERGUNTA_OPCIONAL
from app.domain.valores import Capacidade, ModeloAparelho

from . import apoio_ferramentas
from .apoio_ferramentas import item
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

_MODELO = "iPhone 16"
_PEDIU_512: dict[str, Any] = {"modelo": _MODELO, "capacidade": "512GB", "cor": None}
_PEDE_256: dict[str, Any] = {"modelo": _MODELO, "capacidade": "256GB", "cor": None}
_SEM_CAPACIDADE: dict[str, Any] = {"modelo": _MODELO, "capacidade": None, "cor": None}
_PERGUNTA_GUARDADA = "Essa capacidade serve pra você?"
_ALTERNATIVA = "Ou, se encaixar melhor no que ele disse"
_PEDIDO = "quero o iphone 16 de 512gb para dar de presente"
_SO_256 = "Desse modelo só temos o de 256GB. Essa capacidade serve?"


@pytest.fixture(autouse=True)
def _so_o_de_256(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        apoio_ferramentas,
        "ITENS_PADRAO",
        [
            item("IP16-256-PRETO", _MODELO, 256, "Preto", 5430),
            item("IP16-256-BRANCO", _MODELO, 256, "Branco", 5430),
        ],
    )


def _consulta(id_: str, entrada: dict[str, Any]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(id_, "consultar_estoque", entrada)])


def _registra(id_: str, entrada: dict[str, Any]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(id_, "registrar_interesse", entrada)])


def _pede_512() -> RespostaRoteirizada:
    return RespostaRoteirizada(
        chamadas=[
            chamada("a1", "registrar_interesse", _PEDIU_512),
            chamada("a2", "consultar_estoque", _PEDIU_512),
        ]
    )


async def _conversa(pergunta_da_ia: str, *depois: RespostaRoteirizada) -> Cenario:
    """Turno 1: o cliente pede 512GB, so ha 256GB e a IA pergunta. `depois`: o roteiro dos turnos
    seguintes."""
    c = await criar_cenario(
        [_pede_512(), texto(pergunta_da_ia), *depois],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    await c.turno(_PEDIDO)
    assert (await _estado(c)).ficha.interesse.capacidade is None
    return c


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


def _mensagem_de_estado(c: Cenario, chamada_llm: int) -> str:
    """A mensagem de estado que a IA leu no inicio do turno (a ultima de sistema)."""
    ultima = [m for m in c.llm.chamadas[chamada_llm].mensagens if m.papel == "system"][-1]
    return " ".join(getattr(b, "texto", "") for b in ultima.blocos)


def _resultado(c: Cenario, chamada_llm: int) -> dict[str, Any]:
    """O ultimo resultado de ferramenta que a IA leu nessa chamada."""
    return resultados_json(c.llm.chamadas[chamada_llm].mensagens[-1])[-1]


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("frase", "resposta"),
    [
        ("Infelizmente só temos o de 256GB. Essa capacidade serve?", "serve"),
        ("Por enquanto só temos 256GB. Serve pra você?", "blz"),
        ("Encontrei o iPhone 16 de 256GB aqui. Te atende?", "atende sim"),
    ],
)
async def test_serve_grava_com_qualquer_frase(frase: str, resposta: str) -> None:
    """PRD 078, regra 1: a frase da IA nao precisa estar numa lista de palavras."""
    c = await _conversa(frase, _registra("b1", _PEDE_256), texto("Anotado! Qual cor?"))
    assert _PERGUNTA_GUARDADA in _resultado(c, 1)["objetivo"]

    await c.turno(resposta)

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert estado.capacidade_perguntada is None
    assert "nao_registrado" not in _resultado(c, 3)


@pytest.mark.conversa
async def test_serve_com_consulta_sem_capacidade_grava() -> None:
    """A IA pode so consultar o estoque de novo, sem passar a capacidade."""
    c = await _conversa(
        "Infelizmente só temos o de 256GB. Essa capacidade serve?",
        _consulta("b1", _SEM_CAPACIDADE),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("serve")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert _PERGUNTA_GUARDADA not in _resultado(c, 3)["objetivo"]


@pytest.mark.conversa
async def test_capacidade_escrita_com_consulta_sem_capacidade_grava() -> None:
    """PRD 078, casos de borda: "quero o de 256 entao" grava, como hoje."""
    c = await _conversa(_SO_256, _consulta("b1", _SEM_CAPACIDADE), texto("Qual cor você prefere?"))

    await c.turno("quero o de 256 então")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["256 não serve", "não, queria o de 512"])
async def test_recusa_com_consulta_sem_capacidade_nao_grava(fala: str) -> None:
    c = await _conversa(_SO_256, _consulta("b1", _SEM_CAPACIDADE), texto("Entendi."))

    await c.turno(fala)

    assert (await _estado(c)).ficha.interesse.capacidade is None


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("pergunta", "gravada"),
    [
        ("O de 256GB sai por R$ 5.430,00. Tem aparelho para dar na troca?", _PEDE_256),
        ("Só temos o de 256GB. Serve, ou quer ver outro modelo?", _PEDE_256),
        ("O de 512GB só existe no Pro. Serve?", _PEDIU_512),
        ("O de 512GB só existe no Pro. Serve?", _PEDE_256),
        ("Só temos o de 256GB. Essa capacidade serve?", _PEDIU_512),  # a IA manda outra
    ],
)
async def test_sim_a_outra_pergunta_nao_grava(pergunta: str, gravada: dict[str, Any]) -> None:
    """PRD 078, regra 1 (linhas que nao gravam) e casos de borda."""
    c = await _conversa(pergunta, _registra("b1", gravada), texto("Certo!"))

    await c.turno("sim")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade is None
    assert _resultado(c, 3)["nao_registrado"] == ["capacidade"]
    assert estado.capacidade_perguntada is not None


@pytest.mark.conversa
async def test_quanto_custa_mantem_a_pergunta() -> None:
    """Caso real de 2026-12-22: quem nao respondia ouvia "qual capacidade?" com a data como
    alternativa, e a IA juntava as duas perguntas."""
    c = await _conversa(
        _SO_256,
        texto("Já te passo o valor. Essa capacidade serve?"),
        texto("Claro, sem pressa."),
        _registra("d1", _PEDE_256),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("quanto custa?")

    lido = _mensagem_de_estado(c, 2)
    assert _PERGUNTA_GUARDADA in lido
    assert _ALTERNATIVA not in lido
    assert "não respondeu à pergunta da capacidade" not in lido
    assert "assumiu a capacidade" not in lido

    await c.turno("vou ver aqui")

    lido = _mensagem_de_estado(c, 3)
    assert _PERGUNTA_GUARDADA in lido
    assert _ALTERNATIVA not in lido
    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade is None
    assert not estado.ficha.interesse.sem_preferencia

    await c.turno("serve")
    # a ultima resposta nao perguntou nada: o "serve" solto nao grava
    assert (await _estado(c)).ficha.interesse.capacidade is None
    assert _PERGUNTA_GUARDADA in _mensagem_de_estado(c, 4)


@pytest.mark.conversa
@pytest.mark.parametrize("entrada", [_SEM_CAPACIDADE, _PEDE_256])
async def test_consulta_no_quanto_custa_nao_grava_e_mantem_a_pergunta(
    entrada: dict[str, Any],
) -> None:
    """A consulta nova, com uma capacidade so, nao grava a escolha que o cliente nao fez nem troca
    a pergunta pela da cor."""
    c = await _conversa(
        _SO_256,
        _consulta("b1", entrada),
        texto("Temos no preto e no branco. Essa capacidade serve?"),
        _registra("c1", _PEDE_256),
        texto("Anotado! Qual cor você prefere?"),
    )

    await c.turno("quanto custa?")

    objetivo = _resultado(c, 3)["objetivo"]
    assert _PERGUNTA_GUARDADA in objetivo
    assert _ALTERNATIVA not in objetivo
    assert (await _estado(c)).ficha.interesse.capacidade is None

    await c.turno("serve")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_conversa_do_presente() -> None:
    """Caso real de 2026-12-22 (simulador, anonimizado): pedido na 1a mensagem (respondida pela
    abertura), o nome no 2o turno, "so temos 256GB, essa capacidade serve para o presente?" e
    "serve"."""
    c = await criar_cenario(
        [
            _pede_512(),
            texto(
                "Não, desse modelo só temos *256GB* no momento. "
                "Essa capacidade serve para o presente?"
            ),
            _registra("b1", _PEDE_256),
            texto("Perfeito! Qual cor você prefere?"),
        ],
        ganchos=ganchos_sem_troca_presumida(abertura=True),
    )

    await c.turno(_PEDIDO)
    await c.turno("Ana")

    assert _PERGUNTA_GUARDADA in _resultado(c, 1)["objetivo"]
    assert _ALTERNATIVA not in _resultado(c, 1)["objetivo"]

    await c.turno("serve")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert "nao_registrado" not in _resultado(c, 3)
    assert "não respondeu à pergunta da capacidade" not in _mensagem_de_estado(c, 2)


# --- a recusa e o que ficou de fora (EQ-619) ------------------------------------------------------

_17 = "iPhone 17"
_17_PRO = "iPhone 17 Pro"
_PEDE_17_512: dict[str, Any] = {"modelo": _17, "capacidade": "512GB", "cor": None}
_PEDE_17_256: dict[str, Any] = {"modelo": _17, "capacidade": "256GB", "cor": None}
_SO_O_17: dict[str, Any] = {"modelo": _17, "capacidade": None, "cor": None}
_PRO_512: dict[str, Any] = {"modelo": _17_PRO, "capacidade": "512GB", "cor": None}
_ITENS_17 = [
    item("IP17-256-PRETO", _17, 256, "Preto", 6299),
    item("IP17-256-BRANCO", _17, 256, "Branco", 6299),
]
_ITEM_PRO_512 = item("IP17P-512-AZUL", _17_PRO, 512, "Azul", 10999)
_OFERECER = "oferecer o modelo equivalente que a loja tem"
_PERGUNTA_DO_PARECIDO = "Quer conferir o iPhone 17 Pro de 512GB?"
_ACEITA_OUTRA = "Você aceita outra capacidade?"
_QUAL_CAPACIDADE = "Qual capacidade você procura?"
_OFERTA_DO_PRO = "Tenho o iPhone 17 Pro com 512GB. Quer conferir?"


async def _estoque_da_loja(c: Cenario, itens: list[ItemEstoque]) -> None:
    """A config da loja com o mesmo estoque da fonte, como em producao."""
    await c.amb.casos.atualizar_estoque(
        c.loja_id,
        [
            EntradaLinhaEstoque(
                sku=i.sku,
                marca=i.modelo.marca,
                modelo=i.modelo.nome,
                capacidade_gb=int(i.capacidade),
                cor=i.cor or "",
                condicao=i.condicao.value,
                preco_pix=i.preco_pix.valor,
                quantidade=i.quantidade,
                bateria_pct=i.bateria_pct,
            )
            for i in itens
        ],
    )


async def _recusa_o_256(
    monkeypatch: pytest.MonkeyPatch,
    itens: list[ItemEstoque],
    *depois: RespostaRoteirizada,
    fala: str = "não, queria o de 512",
) -> Cenario:
    """Turno 1: pede o iPhone 17 de 512GB, so ha 256GB. Turno 2: a recusa. `depois`: o roteiro a
    partir do turno da recusa (as respostas do LLM de indice 2 em diante)."""
    monkeypatch.setattr(apoio_ferramentas, "ITENS_PADRAO", itens)
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", _PEDE_17_512),
                    chamada("a2", "consultar_estoque", _PEDE_17_512),
                ]
            ),
            texto(_SO_256),
            *depois,
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    await _estoque_da_loja(c, itens)
    await c.turno("quero o iphone 17 de 512gb")
    await c.turno(fala)
    return c


@pytest.mark.conversa
@pytest.mark.parametrize(
    "antes_do_texto",
    [
        [],
        [_consulta("b1", _PEDE_17_512)],
        [_consulta("b1", _SO_O_17)],
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("b1", "registrar_interesse", _PEDE_17_512),
                    chamada("b2", "consultar_estoque", _PEDE_17_512),
                ]
            )
        ],
        [_registra("b1", _PEDE_17_512)],
        [_consulta("b1", _PRO_512)],
    ],
    ids=[
        "sem_ferramenta",
        "consulta_512",
        "consulta_sem_capacidade",
        "registra_e_consulta",
        "so_registra",
        "consulta_o_parecido",
    ],
)
async def test_recusa_oferece_o_parecido(
    monkeypatch: pytest.MonkeyPatch, antes_do_texto: list[RespostaRoteirizada]
) -> None:
    """PRD 078, regra 3: "nao, queria o de 512" leva ao aparelho parecido com 512GB, com ou sem a
    IA chamar ferramenta."""
    c = await _recusa_o_256(
        monkeypatch, [*_ITENS_17, _ITEM_PRO_512], *antes_do_texto, texto(_OFERTA_DO_PRO)
    )

    lido = _mensagem_de_estado(c, 2)
    assert _OFERECER in lido
    assert _PERGUNTA_DO_PARECIDO in lido
    assert PERGUNTA_OPCIONAL not in lido
    assert _PERGUNTA_GUARDADA not in lido
    assert "Não fale de preço" in lido
    if antes_do_texto:
        chamada_final = len(c.llm.chamadas) - 1
        objetivo = _resultado(c, chamada_final)["objetivo"]
        assert _PERGUNTA_DO_PARECIDO in objetivo
        assert _PERGUNTA_GUARDADA not in objetivo

    estado = await _estado(c)
    assert estado.capacidade_perguntada == CapacidadePerguntada(
        _17, 256, pedida_gb=512, recusada=True, oferecido=_17_PRO
    )


@pytest.mark.conversa
@pytest.mark.parametrize("aceite", ["sim", "quero esse", "quero o 17 pro", "pode ser"])
async def test_aceita_o_parecido_e_a_capacidade_vai_junto(
    monkeypatch: pytest.MonkeyPatch, aceite: str
) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512],
        texto(_OFERTA_DO_PRO),
        _consulta("c1", {"modelo": _17_PRO, "capacidade": None, "cor": None}),
        texto("Separei o de 512GB. Para quando você quer?"),
    )

    await c.turno(aceite)

    interesse = (await _estado(c)).ficha.interesse
    assert interesse.modelo is not None and interesse.modelo.nome == _17_PRO
    assert interesse.capacidade == Capacidade(512)
    assert _ACEITA_OUTRA not in _mensagem_de_estado(c, 3)
    assert _PERGUNTA_GUARDADA not in _resultado(c, 4)["objetivo"]


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["não", "quanto custa?", "não quero o 17 pro", "vou pensar"])
async def test_nao_ou_silencio_nao_repete_o_parecido(
    monkeypatch: pytest.MonkeyPatch, fala: str
) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512],
        texto(_OFERTA_DO_PRO),
        texto("Entendi."),
    )

    await c.turno(fala)

    lido = _mensagem_de_estado(c, 3)
    assert _OFERECER not in lido
    assert _PERGUNTA_DO_PARECIDO not in lido
    assert _ACEITA_OUTRA in lido
    assert "já foi oferecido o iPhone 17 Pro de 512GB" in lido
    assert "nem em aparelho parecido" not in lido
    interesse = (await _estado(c)).ficha.interesse
    assert interesse.modelo is not None and interesse.modelo.nome == _17
    assert interesse.capacidade is None


@pytest.mark.conversa
async def test_volta_para_o_de_256_depois_do_parecido(monkeypatch: pytest.MonkeyPatch) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512],
        texto(_OFERTA_DO_PRO),
        _registra("c1", _PEDE_17_256),
        texto("Anotado! Qual cor?"),
    )

    await c.turno("tá, vai o de 256 então")

    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade == Capacidade(256)
    assert estado.capacidade_perguntada is None


@pytest.mark.conversa
@pytest.mark.parametrize(
    "antes_do_texto", [[], [_consulta("b1", _PEDE_17_512)]], ids=["sem_ferramenta", "consulta"]
)
async def test_recusa_sem_parecido(
    monkeypatch: pytest.MonkeyPatch, antes_do_texto: list[RespostaRoteirizada]
) -> None:
    """Sem nenhum parecido: pergunta se aceita outra capacidade, e o "sim" grava a unica."""
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        *antes_do_texto,
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        _consulta("c1", _SO_O_17),
        texto("Anotado! Qual cor você prefere?"),
    )

    lido = _mensagem_de_estado(c, 2)
    assert _ACEITA_OUTRA in lido
    assert _OFERECER not in lido
    assert PERGUNTA_OPCIONAL not in lido
    if antes_do_texto:
        assert _ACEITA_OUTRA in _resultado(c, 3)["objetivo"]

    await c.turno("sim")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_nao_sem_dizer_qual_pergunta_a_capacidade(monkeypatch: pytest.MonkeyPatch) -> None:
    """PRD 078, regra 3: so "nao", sem nenhuma capacidade pedida antes (pediu uma condicao que nao
    ha, e o modelo so tem 256GB)."""
    monkeypatch.setattr(apoio_ferramentas, "ITENS_PADRAO", _ITENS_17)
    c = await criar_cenario(
        [
            _consulta("a1", {**_SO_O_17, "condicao": "seminovo"}),
            texto("Seminovo não tenho; do iPhone 17 tenho o de 256GB. A de 256GB serve?"),
            texto("Entendi. Qual capacidade você procura?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    await _estoque_da_loja(c, _ITENS_17)

    await c.turno("quero o iphone 17 seminovo")
    assert (await _estado(c)).capacidade_perguntada == CapacidadePerguntada(_17, 256)
    await c.turno("não")

    lido = _mensagem_de_estado(c, 2)
    assert _QUAL_CAPACIDADE in lido
    assert _ACEITA_OUTRA not in lido
    assert _PERGUNTA_GUARDADA not in lido


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("de_512", "fala", "motivo"),
    [
        (
            item("IP17-512-PRETO", _17, 512, "Preto", 11000),
            "quero o iphone 17 de 512gb, até 7 mil",
            "a de 512GB passa do orçamento dele",
        ),
        (
            item("IP17-512-ROSA", _17, 512, "Rosa", 11000),
            "quero o iphone 17 de 512gb, nada de rosa",
            "a de 512GB só tem em rosa, cor que ele não quer",
        ),
    ],
    ids=["orcamento", "cor_recusada"],
)
async def test_fora_do_orcamento_cita_as_duas(
    monkeypatch: pytest.MonkeyPatch, de_512: ItemEstoque, fala: str, motivo: str
) -> None:
    """PRD 078, regra 4: a IA recebe as duas capacidades e o motivo, sem o preco do que saiu."""
    monkeypatch.setattr(apoio_ferramentas, "ITENS_PADRAO", [*_ITENS_17, de_512])
    pede = {**_PEDE_17_512, "orcamento_max": 7000 if "7 mil" in fala else None}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", pede),
                    chamada("a2", "consultar_estoque", _PEDE_17_512),
                ]
            ),
            texto("O de 512GB fica de fora; tenho o de 256GB. A de 256GB serve pra você?"),
            _registra("b1", _PEDE_17_256),
            texto("Anotado! Qual cor você prefere?"),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )

    await c.turno(fala)

    lido = _resultado(c, 1)
    assert lido["fora_da_oferta"] == motivo
    assert motivo in lido["objetivo"]
    assert "A de 256GB serve pra você?" in lido["objetivo"]
    assert "só tem a de" not in lido["objetivo"]
    assert "11000" not in json.dumps(lido, ensure_ascii=False)
    assert "11.000" not in json.dumps(lido, ensure_ascii=False)

    await c.turno("serve")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_recusa_do_que_passa_do_orcamento_nao_diz_que_nao_tem(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A de 512GB do proprio 17 passa do orcamento e o Pro de 512GB cabe: oferece o Pro e a IA
    fica sabendo que o 17 de 512GB existe."""
    monkeypatch.setattr(
        apoio_ferramentas,
        "ITENS_PADRAO",
        [
            *_ITENS_17,
            item("IP17-512-PRETO", _17, 512, "Preto", 11000),
            item("IP17P-512-AZUL", _17_PRO, 512, "Azul", 7500),
        ],
    )
    pede = {**_PEDE_17_512, "orcamento_max": 7000}
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", pede),
                    chamada("a2", "consultar_estoque", _PEDE_17_512),
                ]
            ),
            texto("A de 256GB serve pra você?"),
            texto(_OFERTA_DO_PRO),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )

    await c.turno("quero o iphone 17 de 512gb, até 7 mil")
    await c.turno("não, queria o de 512")

    lido = _mensagem_de_estado(c, 2)
    assert _PERGUNTA_DO_PARECIDO in lido
    assert "a de 512GB passa do orçamento dele" in lido
    assert "11.000" not in lido and "11000" not in lido


@pytest.mark.conversa
async def test_insistir_na_pedida_depois_da_oferta_nao_repete_o_parecido(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A consulta nao pode desfazer o objetivo do gancho e oferecer o mesmo aparelho de novo."""
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512],
        texto(_OFERTA_DO_PRO),
        _consulta("c1", _PEDE_17_512),
        texto("Do 17 só tenho 256GB livre. Você aceita outra capacidade?"),
    )

    await c.turno("não, queria o de 512 mesmo")

    objetivo = _resultado(c, 4)["objetivo"]
    assert _ACEITA_OUTRA in objetivo
    assert _PERGUNTA_DO_PARECIDO not in objetivo


@pytest.mark.conversa
async def test_parecido_de_outra_marca_vai_com_a_marca(monkeypatch: pytest.MonkeyPatch) -> None:
    galaxy = replace(
        item("S25-512-PRETO", "Galaxy S25", 512, "Preto", 5999),
        modelo=ModeloAparelho.de("Galaxy S25", "Samsung"),
    )
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, galaxy],
        texto("Tenho o Samsung Galaxy S25 com 512GB. Quer conferir?"),
        texto("Separei."),
    )

    assert "Quer conferir o Samsung Galaxy S25 de 512GB?" in _mensagem_de_estado(c, 2)

    await c.turno("sim")

    modelo = (await _estado(c)).ficha.interesse.modelo
    assert modelo is not None and (modelo.nome, modelo.marca) == ("Galaxy S25", "Samsung")


@pytest.mark.conversa
@pytest.mark.parametrize(
    ("resposta", "fala"),
    [
        (_OFERTA_DO_PRO, "o 17 pro é muito caro"),
        (_OFERTA_DO_PRO, "vou pensar no 17 pro"),
        ("O iPhone 17 Pro é lindo. Você tem aparelho para dar na troca?", "o 17 pro"),
        ("O iPhone 17 Pro é lindo. Você tem aparelho para dar na troca?", "tenho um 17 pro"),
    ],
)
async def test_citar_o_parecido_nao_e_ficar_com_ele(
    monkeypatch: pytest.MonkeyPatch, resposta: str, fala: str
) -> None:
    c = await _recusa_o_256(
        monkeypatch, [*_ITENS_17, _ITEM_PRO_512], texto(resposta), texto("Entendi.")
    )

    await c.turno(fala)

    interesse = (await _estado(c)).ficha.interesse
    assert interesse.modelo is not None and interesse.modelo.nome == _17


@pytest.mark.conversa
async def test_quero_o_17_pro_vale_mesmo_depois_de_outra_pergunta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512],
        texto("O iPhone 17 Pro tem 512GB. Você tem aparelho para dar na troca?"),
        texto("Certo!"),
    )

    await c.turno("quero o 17 pro de 512gb então")

    interesse = (await _estado(c)).ficha.interesse
    assert interesse.modelo is not None and interesse.modelo.nome == _17_PRO
    assert interesse.capacidade == Capacidade(512)


@pytest.mark.conversa
@pytest.mark.parametrize("com_consulta", [False, True])
async def test_oferta_descartada_do_parecido_sai_no_turno_seguinte(
    monkeypatch: pytest.MonkeyPatch, com_consulta: bool
) -> None:
    """O cliente escreveu de novo e a resposta com o parecido nao saiu: ele ainda nao o viu."""
    caixa: list[Cenario] = []

    def _o_cliente_escreve(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa[0].cliente_diz("oi?")
        return texto(_OFERTA_DO_PRO)

    monkeypatch.setattr(apoio_ferramentas, "ITENS_PADRAO", [*_ITENS_17, _ITEM_PRO_512])
    c = await criar_cenario(
        [
            _consulta("a1", _PEDE_17_512),
            texto(_SO_256),
            _o_cliente_escreve,
            *([_consulta("c1", _PEDE_17_512)] if com_consulta else []),
            texto(_OFERTA_DO_PRO),
            texto("Certo."),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    caixa.append(c)
    await _estoque_da_loja(c, [*_ITENS_17, _ITEM_PRO_512])
    await c.turno("quero o iphone 17 de 512gb")
    await c.turno("não, queria o de 512")
    assert "resposta_descartada" in c.tipos_de_evento()
    if len(c.llm.chamadas) == 3:  # a mensagem nova espera a rodada seguinte
        await c.caso(c.conversa_id)

    assert _PERGUNTA_DO_PARECIDO in _mensagem_de_estado(c, 3)
    if com_consulta:
        assert _PERGUNTA_DO_PARECIDO in _resultado(c, 4)["objetivo"]

    # entregue, a oferta nao se repete
    await c.turno("vou ver")
    assert _PERGUNTA_DO_PARECIDO not in _mensagem_de_estado(c, len(c.llm.chamadas) - 1)


@pytest.mark.conversa
async def test_segundo_nao_nao_repete_a_pergunta_da_outra_capacidade(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Sem parecido e sem aceitar outra capacidade: o orcamento, como quando a loja nao tem o
    modelo nem um equivalente."""
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        texto("Entendi. Qual valor você pretende investir?"),
    )

    await c.turno("não")

    lido = _mensagem_de_estado(c, 3)
    assert "Qual valor você pretende investir?" in lido
    assert _ACEITA_OUTRA not in lido


_OUTRO_MODELO = "Quer ver outro modelo?"


@pytest.mark.conversa
@pytest.mark.parametrize("com_consulta", [False, True])
async def test_recusa_em_duas_mensagens_oferece_o_parecido(
    monkeypatch: pytest.MonkeyPatch, com_consulta: bool
) -> None:
    """Revisao do PR #516: "nao" e "queria o de 512" em mensagens separadas, no mesmo turno."""
    itens = [*_ITENS_17, _ITEM_PRO_512]
    monkeypatch.setattr(apoio_ferramentas, "ITENS_PADRAO", itens)
    c = await criar_cenario(
        [
            _consulta("a1", _PEDE_17_512),
            texto(_SO_256),
            *([_consulta("b1", _PEDE_17_512)] if com_consulta else []),
            texto(_OFERTA_DO_PRO),
        ],
        ganchos=ganchos_sem_troca_presumida(),
        nome_contato="Ana",
    )
    await _estoque_da_loja(c, itens)
    await c.turno("quero o iphone 17 de 512gb")

    c.cliente_diz("não")
    await c.turno("queria o de 512")

    assert _PERGUNTA_DO_PARECIDO in _mensagem_de_estado(c, 2)
    if com_consulta:
        assert _PERGUNTA_DO_PARECIDO in _resultado(c, 3)["objetivo"]


@pytest.mark.conversa
async def test_segundo_nao_com_orcamento_dito_oferece_outro_modelo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Revisao do PR #516: com o orcamento ja na ficha, "aceita outra capacidade?" voltava em todos
    os turnos."""
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        _registra("b1", {**_SO_O_17, "orcamento_max": 7000}),
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        texto("Entendi. Quer ver outro modelo?"),
        _consulta("d1", _SO_O_17),
        texto("Tudo bem! Fico à disposição."),
        texto("Certo."),
        fala="não, queria o de 512, até 7 mil",
    )
    assert (await _estado(c)).ficha.orcamento_max is not None

    await c.turno("não")
    lido = _mensagem_de_estado(c, 4)
    assert _OUTRO_MODELO in lido
    assert PERGUNTA_OPCIONAL not in lido
    assert _ACEITA_OUTRA not in lido

    await c.turno("não")
    assert _ACEITA_OUTRA not in _mensagem_de_estado(c, 5)
    assert _ACEITA_OUTRA not in _resultado(c, 6)["objetivo"]  # nem consultando de novo
    assert (await _estado(c)).ficha.interesse.capacidade is None


@pytest.mark.conversa
async def test_segundo_nao_sem_orcamento_nao_volta_a_capacidade_depois_da_resposta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        texto("Entendi. Qual valor você pretende investir?"),
        _registra("d1", {**_SO_O_17, "orcamento_max": 7000}),
        texto("Quer ver outro modelo?"),
        texto("Vou te mostrar."),
    )
    await c.turno("não")
    assert "Qual valor você pretende investir?" in _mensagem_de_estado(c, 3)

    await c.turno("uns 7 mil")
    objetivo = _resultado(c, 5)["objetivo"]
    assert _OUTRO_MODELO in objetivo
    assert "recomendar_aparelho" in objetivo
    assert _ACEITA_OUTRA not in _mensagem_de_estado(c, 4)

    await c.turno("sim")  # outro modelo: nao aceita os 256GB
    estado = await _estado(c)
    assert estado.ficha.interesse.capacidade is None
    assert _ACEITA_OUTRA not in _mensagem_de_estado(c, 6)


@pytest.mark.conversa
async def test_depois_do_segundo_nao_ainda_pode_ficar_com_a_de_256(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        texto("Entendi. Qual valor você pretende investir?"),
        _consulta("d1", _PEDE_17_256),
        texto("Anotado! Qual cor você prefere?"),
    )
    await c.turno("não")
    await c.turno("tá, vai o de 256 então")

    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


_ITEM_GALAXY_512 = replace(
    item("S25-512-PRETO", "Galaxy S25", 512, "Preto", 5999),
    modelo=ModeloAparelho.de("Galaxy S25", "Samsung"),
)
_COM_8_MIL: dict[str, Any] = {**_PEDE_17_512, "orcamento_max": 8000}


@pytest.mark.conversa
@pytest.mark.parametrize(
    "chamadas",
    [
        [("registrar_interesse", _COM_8_MIL)],
        [("registrar_interesse", _COM_8_MIL), ("consultar_estoque", _PEDE_17_512)],
        [("consultar_estoque", _PEDE_17_512), ("registrar_interesse", _COM_8_MIL)],
    ],
    ids=["so_registra", "registra_e_consulta", "consulta_e_registra"],
)
@pytest.mark.parametrize("cabe_outro", [False, True], ids=["nada_cabe", "outro_cabe"])
async def test_orcamento_dito_na_recusa_refaz_a_oferta(
    monkeypatch: pytest.MonkeyPatch, chamadas: list[tuple[str, dict[str, Any]]], cabe_outro: bool
) -> None:
    """Revisao do PR #516: o gancho escolhia o 17 Pro antes de a IA registrar "ate 8 mil", e a
    oferta acima do orcamento seguia (PRD 078, casos de borda)."""
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512, *([_ITEM_GALAXY_512] if cabe_outro else [])],
        RespostaRoteirizada(
            chamadas=[chamada(f"b{i}", nome, e) for i, (nome, e) in enumerate(chamadas)]
        ),
        texto("Entendi."),
        fala="não, queria o de 512, posso pagar até 8 mil",
    )

    objetivo = _resultado(c, 3)["objetivo"]
    assert _PERGUNTA_DO_PARECIDO not in objetivo
    assert (
        "Quer conferir o Samsung Galaxy S25 de 512GB?" if cabe_outro else _ACEITA_OUTRA
    ) in objetivo
    p = (await _estado(c)).capacidade_perguntada
    assert p is not None
    assert p.recusada
    assert p.oferecido == ("Galaxy S25" if cabe_outro else None)
    ultimos = resultados_json(c.llm.chamadas[3].mensagens[-1])
    assert any("iPhone 17 Pro não cabe" in r.get("oferta_refeita", "") for r in ultimos)


@pytest.mark.conversa
@pytest.mark.parametrize("com_orcamento", [False, True], ids=["sem_orcamento", "com_orcamento"])
@pytest.mark.parametrize("com_pro", [False, True], ids=["sem_parecido", "com_parecido"])
@pytest.mark.parametrize(
    "fala",
    ["não, quero o de 512 mesmo", "só 512", "não aceito outra capacidade", "não quero outra"],
)
async def test_toda_negativa_a_outra_capacidade_encerra_o_assunto(
    monkeypatch: pytest.MonkeyPatch, fala: str, com_pro: bool, com_orcamento: bool
) -> None:
    """Revisao do PR #516, 2a rodada: so o "nao" sozinho encerrava; repetir a capacidade ou negar
    com as palavras da pergunta a fazia voltar em todos os turnos."""
    registra = [_registra("b1", {**_SO_O_17, "orcamento_max": 15000})] if com_orcamento else []
    outra = texto("Não tenho com 512GB. Você aceita outra capacidade?")
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, *([_ITEM_PRO_512] if com_pro else [])],
        *registra,
        *([texto(_OFERTA_DO_PRO)] if com_pro else []),
        outra,
        texto("Entendi. Quer ver outro modelo?"),
        texto("Entendi. Quer ver outro modelo?"),
        texto("Certo."),
        fala="não, queria o de 512" + (", até 15 mil" if com_orcamento else ""),
    )
    if com_pro:
        await c.turno("não, queria o 17 mesmo, de 512")  # ao parecido: "outra" ainda nao saiu
        assert _ACEITA_OUTRA in _mensagem_de_estado(c, len(c.llm.chamadas) - 1)

    for i in range(3):
        await c.turno(fala)
        lido = _mensagem_de_estado(c, len(c.llm.chamadas) - 1)
        assert _ACEITA_OUTRA not in lido
        esperada = "Qual valor você pretende investir?" if not (com_orcamento or i) else None
        assert (esperada or _OUTRO_MODELO) in lido
    assert (await _estado(c)).ficha.interesse.capacidade is None


@pytest.mark.conversa
async def test_outra_capacidade_diferente_da_pedida_busca_de_novo(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pro_1tb = item("IP17P-1TB-AZUL", _17_PRO, 1024, "Azul", 12999)
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, pro_1tb],
        texto("Não tenho com 512GB. Você aceita outra capacidade?"),
        texto("Tenho o 17 Pro com 1TB. Quer conferir?"),
    )
    await c.turno("não, queria 1tb então")

    assert "Quer conferir o iPhone 17 Pro de 1TB?" in _mensagem_de_estado(c, 3)


@pytest.mark.conversa
@pytest.mark.parametrize(
    "chamada_da_ia", [_registra("c1", _PEDE_17_256), _consulta("c1", _SO_O_17)]
)
@pytest.mark.parametrize(
    "fala",
    ["aceito", "sim, não preciso de tanto", "se não tiver o de 512 pode ser", "claro, por que não"],
)
async def test_aceite_com_nao_na_frase_fica_com_a_de_256(
    monkeypatch: pytest.MonkeyPatch, fala: str, chamada_da_ia: RespostaRoteirizada
) -> None:
    """Revisao do PR #516, 3a rodada: ele aceitava a de 256GB e a IA passava a outro modelo."""
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        texto("Não tenho com 512GB. Você aceita outra capacidade do iPhone 17?"),
        chamada_da_ia,
        texto("Anotado! Qual cor você prefere?"),
    )
    await c.turno(fala)

    lido = _mensagem_de_estado(c, 3)
    assert _OUTRO_MODELO not in lido
    assert "Qual valor você pretende investir?" not in lido
    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_na_duvida_a_pergunta_volta_e_o_sim_ainda_grava(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pergunta = texto("Não tenho com 512GB. Você aceita outra capacidade?")
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        pergunta,
        pergunta,
        _registra("d1", _PEDE_17_256),
        texto("Anotado! Qual cor você prefere?"),
    )
    await c.turno("não sei ainda")
    assert _ACEITA_OUTRA in _mensagem_de_estado(c, 3)

    await c.turno("sim")
    assert (await _estado(c)).ficha.interesse.capacidade == Capacidade(256)


@pytest.mark.conversa
async def test_dois_parecidos_saem_uma_vez_cada(monkeypatch: pytest.MonkeyPatch) -> None:
    """3a rodada: so o ultimo oferecido era lembrado, e os dois se alternavam sem fim."""
    c = await _recusa_o_256(
        monkeypatch,
        [*_ITENS_17, _ITEM_PRO_512, _ITEM_GALAXY_512],
        texto(_OFERTA_DO_PRO),
        texto("Tenho o Samsung Galaxy S25 com 512GB. Quer conferir?"),
        texto("Você aceita outra capacidade?"),
        texto("Entendi."),
    )
    assert _PERGUNTA_DO_PARECIDO in _mensagem_de_estado(c, 2)
    await c.turno("não, quero o 17 de 512")
    assert "Quer conferir o Samsung Galaxy S25 de 512GB?" in _mensagem_de_estado(c, 3)
    await c.turno("não, quero o 17 de 512")
    assert _ACEITA_OUTRA in _mensagem_de_estado(c, 4)
    await c.turno("não, quero o 17 de 512")
    lido = _mensagem_de_estado(c, 5)
    assert _PERGUNTA_DO_PARECIDO not in lido
    assert _ACEITA_OUTRA not in lido


@pytest.mark.conversa
@pytest.mark.parametrize(
    "chamada_da_ia", [_registra("c1", _PEDE_17_256), _consulta("c1", _SO_O_17)]
)
@pytest.mark.parametrize(
    ("pergunta", "fala"),
    [
        ("Você aceita outra capacidade?", "aceito, desde que seja maior"),
        ("Você aceita outra capacidade?", "sim, outro modelo"),
        ("Você aceita outra capacidade?", "beleza, vou pensar"),
        ("Quer que eu veja outra cor?", "sim"),
        ("Você aceita outra capacidade?", "não queria o de 512, pode ser"),
        ("Você aceita outra capacidade?", "ok, menos de 512"),
        ("Você aceita outra capacidade?", "quero maior"),
        ("O de 512GB só tem em rosa. Você aceita essa capacidade?", "sim"),
        ("Você aceita outra capacidade para o iPhone 17 Pro?", "sim"),
    ],
)
async def test_aceite_com_ressalva_nao_grava_a_de_256(
    monkeypatch: pytest.MonkeyPatch, pergunta: str, fala: str, chamada_da_ia: RespostaRoteirizada
) -> None:
    """Revisao do PR #516, 4a rodada: bastava uma palavra de aceite na frase. O sistema so decide
    quando entende a mensagem inteira (decisao do dono, 2026-12-23)."""
    c = await _recusa_o_256(
        monkeypatch,
        _ITENS_17,
        texto(f"Não tenho com 512GB. {pergunta}"),
        chamada_da_ia,
        texto("Entendi. Você aceita outra capacidade?"),
    )
    await c.turno(fala)

    assert (await _estado(c)).ficha.interesse.capacidade is None
    assert _ACEITA_OUTRA in _resultado(c, 4)["objetivo"]


@pytest.mark.conversa
@pytest.mark.parametrize("fala", ["não, queria maior", "não, quero mais memória"])
async def test_nao_queria_maior_oferece_o_parecido(
    monkeypatch: pytest.MonkeyPatch, fala: str
) -> None:
    """Revisao do PR #516, 6a rodada: a recusa se perdia, e "essa capacidade serve?" voltava."""
    c = await _recusa_o_256(
        monkeypatch, [*_ITENS_17, _ITEM_PRO_512], texto(_OFERTA_DO_PRO), fala=fala
    )
    assert _PERGUNTA_DO_PARECIDO in _mensagem_de_estado(c, 2)
