"""Ferramentas de produto (spec 052, EQ-393): o retorno traz so fatos e o `passo` que o caso
implicava; nenhuma ordem de pergunta ou de tamanho, e nenhum `texto_pronto` termina em "?".

Caso de 2026-12-17: o `_nao_tem` do estoque mandava "ofereca o equivalente numa frase, terminando
com uma pergunta" e o gancho do nome mandava perguntar o nome; a IA juntou as duas ("Como posso te
chamar e quer conferir esse modelo?"). Aqui cada caso das ferramentas de produto devolve um
`Candidato` (dado, nao texto); quem pergunta e o objetivo do turno (`decidir`).

Os testes chamam o handler da ferramenta: o `passo` esta em `_Saida` (a copia para o
`ResultadoFerramenta` e do catalogo).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from datetime import date
from typing import Any

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import estoque, preco, recomendacao, usado
from app.application.agente.ferramentas._comum import Ferramenta, _Saida
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.estoque import Condicao
from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import Ritmo
from app.domain.preferencia import CampoPreferencia
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

VAZIO = EstadoAtendimento()
SEMI = Condicao.SEMINOVO

# Ordens de forma que as ferramentas nao dao mais (so o objetivo do turno manda perguntar).
_ORDENS = re.compile(
    r"pergunte|perguntar ao|termine com|terminando com|numa frase|em uma frase|meia frase|"
    r"duas frases|exatamente como|como está|sem outra pergunta|sem outras perguntas|"
    r"pergunta pendente|próxima pergunta|proxima_pergunta|pergunta_pronta|elogio curto|"
    r"uma pergunta|faça só a pergunta|\benvie\b",
    re.IGNORECASE,
)


def _textos(valor: Any) -> Iterator[str]:
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for chave, v in valor.items():
            yield str(chave)
            yield from _textos(v)
    elif isinstance(valor, list | tuple):
        for v in valor:
            yield from _textos(v)


def sem_ordem_de_forma(saida: _Saida) -> None:
    """Nem o retorno traz ordem de pergunta ou de tamanho, nem o `texto_pronto` termina em "?"."""
    for texto in _textos(saida.conteudo):
        achou = _ORDENS.search(texto)
        assert achou is None, f"ordem de forma {achou.group(0)!r} em: {texto}"  # type: ignore[union-attr]
    pronto = saida.conteudo.get("texto_pronto")
    if isinstance(pronto, str):
        assert not pronto.rstrip().endswith("?"), pronto
        assert "?" not in pronto, pronto
    assert "proxima_pergunta" not in json.dumps(saida.conteudo)


def _passo(saida: _Saida) -> Candidato:
    assert saida.passo is not None, saida.conteudo
    return saida.passo


def _handler(modulo: Any, nome: str) -> Ferramenta:
    return next(f for f in modulo.FERRAMENTAS if f.definicao.nome == nome)


async def _rodar(
    amb: Ambiente,
    modulo: Any,
    nome: str,
    entrada: dict[str, Any],
    estado: EstadoAtendimento = VAZIO,
    *,
    fala: str | None = None,
    ritmo: Ritmo | None = None,
) -> _Saida:
    ctx = replace(amb.ctx, fala_do_cliente=fala)
    if ritmo is not None:
        ctx = replace(ctx, ritmo=ritmo)
    saida = await _handler(modulo, nome).handler(entrada, estado, ctx)
    sem_ordem_de_forma(saida)
    return saida


async def _ambiente(itens: list[Any]) -> Ambiente:
    amb = await criar_ambiente(itens)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    return amb


def _consulta(**entrada: Any) -> dict[str, Any]:
    return {"modelo": "iPhone 16", "capacidade": None, "cor": None, **entrada}


# --- estoque: o caso de 2026-12-17 e as etapas ---------------------------------------------------

LOJA_IPHONE = [
    item("P16PM", "iPhone 16 Pro Max", 256, "Black Titanium", 9000, qtd=2),
    item("P16", "iPhone 16 Pro", 256, "Black Titanium", 8000, qtd=2),
    item("P15", "iPhone 15 Pro", 256, "Natural Titanium", 7000, qtd=2),
    item("I16", "iPhone 16", 128, "Black", 4800, qtd=2),
]


async def test_caso_2026_12_17_nao_tem_com_equivalente_so_fatos_e_oferecer_equivalente() -> None:
    """O 17 Pro nao existe na loja: o retorno traz o equivalente, "nao invente estoque, nao fale de
    preco agora" e o passo `OFERECER_EQUIVALENTE`, sem ordem de pergunta nem de tamanho."""
    amb = await _ambiente(LOJA_IPHONE)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(modelo="iPhone 17 Pro"))
    c = saida.conteudo
    assert c["nao_tem"] is True
    assert c["equivalentes"][0]["modelo"] == "iPhone 16 Pro"
    assert "sem inventar estoque" in c["instrucao"]
    assert "preço agora" in c["instrucao"]
    passo = _passo(saida)
    assert passo.passo is Passo.OFERECER_EQUIVALENTE
    assert passo.detalhe == {"modelo": "iPhone 16 Pro", "pedido": "iPhone 17 Pro"}
    assert passo.origem == "estoque"


async def _objetivo_com_nome(saida: _Saida) -> Passo:
    from app.domain.perfil_atendimento import Ritmo
    from app.domain.proximo_passo import SituacaoTurno, decidir

    sit = SituacaoTurno(
        ficha=saida.estado.ficha,
        nome_conhecido=True,
        nome_perguntado=True,
        ritmo=Ritmo.DIRETO,
        uso_perguntado=False,
        pular=frozenset(),
        formas_aceitas=(),
        estilo=None,
        candidatos=(_passo(saida),),
    )
    return decidir(sit).passo


async def test_modelo_fora_do_estoque_com_outro_aparelho_ja_na_ficha_oferece_o_equivalente() -> (
    None
):
    """Revisao do PR #490 (rodada 3, 2026-12-17): a ficha ja tinha o iPhone 16 e o cliente pede um
    modelo que a loja nao trabalha; esse caminho nao grava o pedido na ficha, e o iPhone 16 de
    antes nao e uma escolha feita depois da oferta: o objetivo e oferecer o equivalente."""
    from app.application.agente.ferramentas import interesse
    from app.domain.aparelho import ModeloAparelho
    from app.domain.ficha import Ficha

    amb = await _ambiente(LOJA_IPHONE)
    antes = replace(VAZIO, ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")))
    pelo_estoque = await _rodar(
        amb, estoque, "consultar_estoque", _consulta(modelo="Galaxy S24 Ultra"), antes
    )
    assert await _objetivo_com_nome(pelo_estoque) is Passo.OFERECER_EQUIVALENTE
    entrada = {"modelo": "Galaxy S24 Ultra", "capacidade": None, "cor": None}
    pelo_interesse = await _rodar(amb, interesse, "registrar_interesse", entrada, antes)
    assert await _objetivo_com_nome(pelo_interesse) is Passo.OFERECER_EQUIVALENTE


async def test_iphone_conhecido_sem_estoque_o_equivalente_vira_o_objetivo() -> None:
    """Revisao do PR #490 (rodada 2, 2026-12-17): o iPhone 17 Pro e conhecido, entao a ferramenta
    grava o modelo pedido na ficha antes de devolver o equivalente; o decisor nao pode tratar
    isso como escolha do cliente e cair na capacidade de um aparelho que a loja nao tem."""
    from app.domain.perfil_atendimento import Ritmo
    from app.domain.proximo_passo import SituacaoTurno, decidir

    amb = await _ambiente(LOJA_IPHONE)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(modelo="iPhone 17 Pro"))
    ficha: Ficha = saida.estado.ficha
    base = {
        "ficha": ficha,
        "nome_perguntado": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": False,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (_passo(saida),),
    }
    com_nome = decidir(SituacaoTurno(nome_conhecido=True, **base))
    assert com_nome.passo is Passo.OFERECER_EQUIVALENTE
    sem_nome = decidir(SituacaoTurno(nome_conhecido=False, **base))
    # spec 056: o nome e da abertura fixa; sem nome o equivalente continua sendo o objetivo
    assert sem_nome.passo is Passo.OFERECER_EQUIVALENTE
    assert sem_nome.adiado is None


async def test_registrar_interesse_de_modelo_fora_do_estoque_tambem_oferece_equivalente() -> None:
    from app.application.agente.ferramentas import interesse

    amb = await _ambiente(LOJA_IPHONE)
    entrada = {"modelo": "Samsung S24 Ultra", "capacidade": None, "cor": None}
    saida = await _rodar(amb, interesse, "registrar_interesse", entrada)
    assert saida.conteudo["status"] == "nao_tem"
    assert _passo(saida).passo is Passo.OFERECER_EQUIVALENTE


async def test_nao_tem_sem_equivalente_pede_o_orcamento() -> None:
    amb = await _ambiente([])
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(modelo="Moto G84"))
    assert saida.conteudo["equivalentes"] == []
    assert "não sugira outro aparelho" in saida.conteudo["instrucao"]
    assert _passo(saida).passo is Passo.ORCAMENTO


async def test_so_a_cor_recusada_aceita_a_cor() -> None:
    itens = [item("I16-PRETO", "iPhone 16", 128, "Black", 4800)]
    amb = await _ambiente(itens)
    estado = replace(VAZIO, cores_recusadas=frozenset({"preto"}))
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(), estado)
    assert saida.conteudo["so_cor_recusada"] is True
    passo = _passo(saida)
    assert passo.passo is Passo.ACEITA_COR
    assert passo.detalhe == {"cor": "preto"}


async def test_etapa_das_capacidades_so_fatos() -> None:
    itens = [
        item("I16-128", "iPhone 16", 128, "Preto", 4830),
        item("I16-256", "iPhone 16", 256, "Preto", 5430),
        item("I16-512", "iPhone 16", 512, "Preto", 7230),
    ]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta())
    assert saida.conteudo["etapa"] == "capacidades"
    assert "pergunta_pronta" not in saida.conteudo
    assert _passo(saida).passo is Passo.CAPACIDADE


async def test_etapa_do_uso_no_ritmo_consultivo() -> None:
    itens = [item("I16-128", "iPhone 16", 128, "Preto", 4830)]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(), ritmo=Ritmo.CONSULTIVO)
    assert saida.conteudo["etapa"] == "uso"
    assert "texto_pronto" not in saida.conteudo
    passo = _passo(saida)
    assert passo.passo is Passo.USO
    assert passo.detalhe == {
        "motivo": "preco"
    }  # a pergunta leva a justificativa ("Para te indicar")


async def test_etapa_das_cores_lista_sem_a_pergunta() -> None:
    itens = [
        item("I16-128-P", "iPhone 16", 128, "Preto", 4830),
        item("I16-128-B", "iPhone 16", 128, "Branco", 4830),
    ]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(capacidade="128GB"))
    c = saida.conteudo
    assert c["etapa"] == "cores"
    assert "texto_pronto" not in c
    assert [x["cor"] for x in c["cores"]] == ["preto", "branco"]
    assert _passo(saida).passo is Passo.COR


async def test_etapa_das_condicoes_so_os_fatos() -> None:
    itens = [
        item("I16-128-N", "iPhone 16", 128, "Preto", 4830),
        item("I16-128-S", "iPhone 16", 128, "Preto", 4100, condicao=SEMI, bateria=90),
    ]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(capacidade="128GB"))
    c = saida.conteudo
    assert c["etapa"] == "condicoes"
    assert "texto_pronto" not in c
    assert (c["modelo"], c["capacidade"], c["cor_unica"]) == ("iPhone 16", "128GB", "preto")
    assert _passo(saida).passo is Passo.CONDICAO


async def test_condicoes_com_bateria_pedida_trazem_a_bateria_por_cor() -> None:
    itens = [
        item("I16-128-N", "iPhone 16", 128, "Preto", 4830),
        item("I16-128-S", "iPhone 16", 128, "Preto", 4100, condicao=SEMI, bateria=90),
    ]
    amb = await _ambiente(itens)
    saida = await _rodar(
        amb, estoque, "consultar_estoque", _consulta(capacidade="128GB", ver_bateria=True)
    )
    assert "texto_pronto" not in saida.conteudo
    assert saida.conteudo["baterias_por_cor"] == [{"cor": "Preto", "baterias": [90]}]
    assert _passo(saida).passo is Passo.CONDICAO


async def test_varias_opcoes_da_mesma_cor_escolher_a_opcao() -> None:
    itens = [
        item("S1", "iPhone 13", 128, "Azul", 2399, condicao=SEMI, bateria=88),
        item("S2", "iPhone 13", 128, "Azul", 2299, condicao=SEMI, bateria=82),
    ]
    amb = await _ambiente(itens)
    entrada = _consulta(modelo="iPhone 13", capacidade="128GB", condicao="seminovo")
    saida = await _rodar(amb, estoque, "consultar_estoque", entrada)
    assert saida.conteudo["etapa"] == "opcoes"
    assert _passo(saida).passo is Passo.ESCOLHER_OPCAO


async def test_item_unico_confirmado_nao_traz_ordem_nem_passo() -> None:
    itens = [item("I16-128-P", "iPhone 16", 128, "Preto", 4830)]
    amb = await _ambiente(itens)
    saida = await _rodar(
        amb, estoque, "consultar_estoque", _consulta(capacidade="128GB", cor="Preto")
    )
    assert saida.conteudo["sku_confirmado"] == "I16-128-P"
    assert saida.passo is None


async def test_item_unico_oferecido_traz_o_passo_e_nenhuma_ordem_de_forma() -> None:
    """Spec 059: sem a cor dita, a unica opcao e oferecida: o passo `ACEITA_OPCAO_UNICA` leva a
    pergunta (o retorno nao manda perguntar nada)."""
    itens = [item("I16-128-P", "iPhone 16", 128, "Preto", 4830)]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(capacidade="128GB"))
    assert saida.conteudo["etapa"] == "opcao_unica"
    passo = _passo(saida)
    assert passo.passo is Passo.ACEITA_OPCAO_UNICA
    assert passo.detalhe["sku"] == "I16-128-P"


async def test_assumida_e_instrucao_de_preferencia_sem_ordem_de_tamanho() -> None:
    itens = [
        item("I16-128-P", "iPhone 16", 128, "Preto", 4830),
        item("I16-128-B", "iPhone 16", 128, "Branco", 4900),
    ]
    amb = await _ambiente(itens)
    entrada = _consulta(capacidade="128GB", sem_preferencia=["cor"])
    saida = await _rodar(amb, estoque, "consultar_estoque", entrada)
    assert "assumida" in saida.conteudo
    assert "instrucao_preferencia" in saida.conteudo


async def test_bateria_sem_dado_e_cor_a_confirmar_seguem_como_fatos() -> None:
    itens = [item("S12", "iPhone 12", 128, "Preto", 1999, qtd=1, condicao=SEMI)]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "consultar_estoque", _consulta(modelo="iPhone 12"))
    assert "instrucao_bateria" in saida.conteudo
    assert "não invente percentual" in saida.conteudo["instrucao_bateria"]


async def test_confirmar_item_sem_elogio_e_sem_proxima_pergunta() -> None:
    itens = [item("I16-128-P", "iPhone 16", 128, "Preto", 4830)]
    amb = await _ambiente(itens)
    saida = await _rodar(amb, estoque, "confirmar_item", {"sku": "I16-128-P"})
    texto = saida.conteudo["proximo_passo"]
    assert "enviar_foto" in texto
    assert "não invente atributo" in texto.lower()
    assert "elogio" not in texto.lower()
    assert "faltam" in saida.conteudo
    assert saida.passo is None


# --- preco ---------------------------------------------------------------------------------------

ITENS_PRECO = [
    item("IP15-128-NOVO-PRETO", "iPhone 15", 128, "Preto", 5499, 3),
    item("IP15-128-NOVO-AZUL", "iPhone 15", 128, "Azul", 5499, 2),
    item("IP15-128-SEMI-PRETO", "iPhone 15", 128, "Preto", 4299, 1, SEMI, 90),
    item("IP15-256-NOVO-PRETO", "iPhone 15", 256, "Preto", 6499, 2),
    item("IP14-128-NOVO-PRETO", "iPhone 14", 128, "Preto", 5499, 3),
    item("IP14-128-NOVO-ROSA", "iPhone 14", 128, "Rosa", 5299, 2),
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
]
DATA = date(2026, 12, 12)


def _estado_preco(
    modelo: str,
    *,
    capacidade: int | None = None,
    condicao: Condicao | None = None,
    cor: str | None = None,
    data: bool = True,
    tem_troca: bool | None = None,
    **campos: Any,
) -> EstadoAtendimento:
    ficha: Ficha = VAZIO.ficha
    if data:
        ficha = ficha.com(data_prevista_compra=DATA)
    ficha = ficha.com(tem_troca=tem_troca).com_interesse(
        modelo=ModeloAparelho.de(modelo),
        capacidade=None if capacidade is None else Capacidade(capacidade),
        condicao=condicao,
        cor=cor,
    )
    return EstadoAtendimento(ficha=ficha, **campos)


async def _preco(entrada: dict[str, Any], estado: EstadoAtendimento, **kw: Any) -> _Saida:
    amb = await criar_ambiente(ITENS_PRECO)
    return await _rodar(amb, preco, "consultar_preco", entrada, estado, **kw)


@pytest.mark.parametrize(
    ("estado", "entrada", "faltam", "esperado"),
    [
        (
            _estado_preco("iPhone 15", data=False),
            {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"},
            ["data"],
            Passo.DATA,
        ),
        (
            _estado_preco("iPhone 15"),
            {"modelo": "iPhone 15", "capacidade": None, "condicao": "novo"},
            ["capacidade"],
            Passo.CAPACIDADE,
        ),
        (
            _estado_preco("iPhone 15", capacidade=128),
            {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": None},
            ["condicao"],
            Passo.CONDICAO,
        ),
    ],
)
async def test_preco_bloqueado_devolve_a_pendencia_que_trava(
    estado: EstadoAtendimento, entrada: dict[str, Any], faltam: list[str], esperado: Passo
) -> None:
    saida = await _preco(entrada, estado)
    c = saida.conteudo
    assert c["status"] == "bloqueado"
    assert c["faltam"] == faltam
    assert "não cite valores" in c["mensagem"].lower()
    passo = _passo(saida)
    assert passo.passo is esperado
    assert passo.detalhe == {"motivo": "preco"}  # "Para te passar o valor certinho, ..."


async def test_preco_bloqueado_pelo_uso_no_ritmo_consultivo() -> None:
    estado = _estado_preco("iPhone 15", capacidade=128, condicao=Condicao.NOVO)
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado, ritmo=Ritmo.CONSULTIVO)
    assert saida.conteudo["faltam"] == ["uso"]
    passo = _passo(saida)
    assert passo.passo is Passo.USO
    assert passo.detalhe == {"motivo": "preco"}


async def test_pedir_cor_lista_sem_a_pergunta_e_passo_da_cor() -> None:
    estado = _estado_preco("iPhone 14", capacidade=128, condicao=Condicao.NOVO)
    entrada = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    c = saida.conteudo
    assert c["status"] == "pedir_cor"
    assert "Preto" in c["frase_reserva"] and "Rosa" in c["frase_reserva"]
    assert _passo(saida).passo is Passo.COR


async def test_pedir_cor_com_cor_inexistente_e_na_insistencia_tambem_sem_pergunta() -> None:
    estado = _estado_preco("iPhone 14", capacidade=128, condicao=Condicao.NOVO, cor="Verde")
    entrada = {"modelo": "iPhone 14", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    assert saida.conteudo["status"] == "pedir_cor"
    assert "Não temos" in saida.conteudo["frase_reserva"]
    insistente = _estado_preco(
        "iPhone 14", capacidade=128, condicao=Condicao.NOVO, vezes_cor_pedida=1
    )
    insistente = replace(
        insistente, cor_pedida_para="iPhone 14|128GB|novo"
    )  # a mesma consulta, 2a vez
    saida = await _preco(entrada, insistente)
    assert saida.conteudo["insistencia"] is True
    assert _passo(saida).passo is Passo.COR


async def test_preco_sem_troca_perguntada_o_passo_e_a_troca() -> None:
    estado = _estado_preco("iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto")
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    c = saida.conteudo
    assert c["status"] == "preco"
    assert c["frase_reserva"].endswith(".")
    assert _passo(saida).passo is Passo.TROCA


async def test_preco_com_cores_no_mesmo_preco_o_passo_e_a_cor_com_a_lista() -> None:
    estado = _estado_preco("iPhone 15", capacidade=128, condicao=Condicao.NOVO)
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    assert saida.conteudo["status"] == "preco"
    passo = _passo(saida)
    assert passo.passo is Passo.COR
    assert {c.lower() for c in passo.detalhe["cores"].split(", ")} == {"preto", "azul"}


async def test_preco_com_a_troca_resolvida_o_passo_e_o_pagamento() -> None:
    estado = _estado_preco(
        "iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto", tem_troca=False
    )
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    passo = _passo(saida)
    assert passo.passo is Passo.PAGAMENTO_TIPO
    assert passo.detalhe == {"pagamento": "vista_ou_simulacao"}


async def test_preco_no_meio_da_avaliacao_do_usado_o_passo_e_a_proxima_do_usado() -> None:
    """Caso de 2026-12-07: o preco saiu com a avaliacao do usado pela metade."""
    estado = _estado_preco(
        "iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto", tem_troca=True
    )
    ficha = estado.ficha.com_usado(
        modelo=ModeloAparelho.de("iPhone 11"),
        capacidade=Capacidade(128),
        tela_danificada=False,
        traseira_danificada=False,
    )
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, replace(estado, ficha=ficha))
    assert saida.conteudo["status"] == "preco"
    assert _passo(saida).passo is Passo.USADO_CARCACA


async def test_preco_com_a_vista_e_parcelas_mantem_os_valores_de_hoje() -> None:
    estado = _estado_preco(
        "iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto", tem_troca=False
    )
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, estado)
    pronto = saida.conteudo["frase_reserva"]
    assert saida.conteudo["preco_pix"] in pronto
    assert "no cartão" in pronto
    assert "Você prefere pagar" not in pronto
    assert "à vista" in pronto
    assert saida.conteudo["mensagem"]


async def test_preco_no_sem_preferencia_da_data_nao_pergunta() -> None:
    estado = _estado_preco(
        "iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto", tem_troca=False
    )
    ficha = estado.ficha.com_interesse(
        sem_preferencia=frozenset({CampoPreferencia.DATA_COMPRA}),
    )
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    saida = await _preco(entrada, replace(estado, ficha=ficha))
    assert saida.conteudo["status"] == "preco"


# --- usado ---------------------------------------------------------------------------------------


async def test_registrar_usado_estimativa_sem_pergunta_e_passo_da_proxima_pendencia() -> None:
    amb = await criar_ambiente(ITENS_PRECO)
    estado = _estado_preco("iPhone 15", capacidade=128, condicao=Condicao.NOVO, cor="Preto")
    ficha = estado.ficha.com_interesse(sku_estoque_confirmado="IP15-128-NOVO-PRETO")
    estado = replace(estado, ficha=ficha, troca_perguntada=True)
    entrada = {
        "tem_troca": True,
        "modelo": "iPhone 11",
        "capacidade": "128GB",
        "tela_danificada": False,
        "traseira_danificada": False,
        "carcaca_marcada": False,
        "bateria_pct": 90,
        "camera_ok": None,
        "outros_defeitos": None,
        "peca_trocada": None,
    }
    saida = await _rodar(
        amb,
        usado,
        "registrar_usado",
        entrada,
        estado,
        fala="tenho um iphone 11 de troca, tela, traseira e carcaça ok e bateria 90%",
    )
    estimativa = saida.conteudo["estimativa_troca"]
    assert estimativa["tipo"] == "estimado"
    assert "texto_pronto" not in estimativa
    assert "troca" in estimativa["frase_reserva"]
    assert estimativa["frase_reserva"].rstrip().endswith(".")
    assert "proxima_pergunta" not in saida.conteudo
    assert saida.passo is not None
    assert saida.passo.passo is Passo.PAGAMENTO_TIPO


async def test_registrar_usado_aparelho_fora_da_tabela_sem_ordem_de_pergunta() -> None:
    amb = await criar_ambiente(ITENS_PRECO)
    estado = replace(_estado_preco("iPhone 15", capacidade=128), troca_perguntada=True)
    entrada = {
        "tem_troca": True,
        "modelo": "Samsung Galaxy S8",
        "capacidade": "64GB",
        "tela_danificada": None,
        "traseira_danificada": None,
        "carcaca_marcada": None,
        "bateria_pct": None,
        "camera_ok": None,
        "outros_defeitos": None,
        "peca_trocada": None,
    }
    saida = await _rodar(amb, usado, "registrar_usado", entrada, estado, fala="tenho um s8")
    assert saida.conteudo["troca"]["status"] == "nao_aceito"
    assert "a loja não aceita" in saida.conteudo["troca"]["mensagem"]


async def test_nao_presuma_a_troca_nao_manda_perguntar() -> None:
    from app.application.agente.contexto import RecusaDeNegocio

    amb = await criar_ambiente(ITENS_PRECO)
    entrada = {"tem_troca": False}
    with pytest.raises(RecusaDeNegocio) as erro:
        await _handler(usado, "registrar_usado").handler(
            entrada, VAZIO, replace(amb.ctx, fala_do_cliente="quero o preto")
        )
    assert "não presuma" in str(erro.value)
    assert "pergunte" not in str(erro.value).lower()
    assert "proxima_pergunta" not in erro.value.extras


async def test_leitura_da_imagem_com_baixa_confianca_confirma_a_leitura() -> None:
    amb = await criar_ambiente(ITENS_PRECO)
    estado = replace(_estado_preco("iPhone 15", capacidade=128, tem_troca=True))
    entrada = {
        "tipo": "print_bateria",
        "bateria_pct": 87,
        "tela_danificada": None,
        "traseira_danificada": None,
        "carcaca_marcada": None,
        "modelo_provavel": None,
        "confianca": 0.4,
    }
    saida = await _rodar(amb, usado, "registrar_leitura_imagem", entrada, estado)
    c = saida.conteudo
    assert c["status"] == "confirmar"
    assert "87%" in c["leitura"]
    assert "?" not in c["leitura"]
    assert _passo(saida).passo is Passo.CONFIRMAR_LEITURA_IMAGEM


async def test_leitura_da_imagem_sem_troca_confirmada_tambem_confirma() -> None:
    amb = await criar_ambiente(ITENS_PRECO)
    entrada = {
        "tipo": "print_bateria",
        "bateria_pct": 87,
        "tela_danificada": None,
        "traseira_danificada": None,
        "carcaca_marcada": None,
        "modelo_provavel": None,
        "confianca": 0.95,
    }
    saida = await _rodar(amb, usado, "registrar_leitura_imagem", entrada, VAZIO)
    assert saida.conteudo["status"] == "confirmar"
    assert _passo(saida).passo is Passo.CONFIRMAR_LEITURA_IMAGEM


async def test_leitura_da_imagem_ilegivel_pede_foto_nitida() -> None:
    amb = await criar_ambiente(ITENS_PRECO)
    entrada = {
        "tipo": "outro",
        "bateria_pct": None,
        "tela_danificada": None,
        "traseira_danificada": None,
        "carcaca_marcada": None,
        "modelo_provavel": None,
        "confianca": 0.2,
    }
    saida = await _rodar(amb, usado, "registrar_leitura_imagem", entrada, VAZIO)
    assert saida.conteudo["status"] == "nada_registrado"
    assert _passo(saida).passo is Passo.FOTO_NITIDA


# --- recomendacao e upgrade ----------------------------------------------------------------------

ITENS_REC = [
    item("IP12-128", "iPhone 12", 128, "Preto", 1999, 1, SEMI, 85),
    item("IP13-128-AZUL", "iPhone 13", 128, "Azul", 2399, 2, SEMI, 88),
    item("IP13-128-PRETO", "iPhone 13", 128, "Preto", 2499, 1, SEMI, 92),
    item("IP13-256", "iPhone 13", 256, "Estelar", 2799, 1, SEMI, 86),
    item("IP14-128", "iPhone 14", 128, "Meia-noite", 2999, 2, SEMI, 90),
    item("IP15-128", "iPhone 15", 128, "Rosa", 4199, 3),
    item("IP16-128", "iPhone 16", 128, "Preto", 4830, 5),
]


async def _recomendar(
    entrada: dict[str, Any], estado: EstadoAtendimento = VAZIO, **kw: Any
) -> _Saida:
    amb = await criar_ambiente(ITENS_REC)
    return await _rodar(amb, recomendacao, "recomendar_aparelho", entrada, estado, **kw)


async def test_recomendacao_sem_orcamento_pede_o_orcamento() -> None:
    saida = await _recomendar({"orcamento_max": None, "uso": None, "condicao": None})
    assert saida.conteudo["status"] == "precisa_orcamento"
    assert "pergunte" not in json.dumps(saida.conteudo, ensure_ascii=False).lower()
    assert _passo(saida).passo is Passo.ORCAMENTO


async def test_recomendacao_em_lista_escolher_a_opcao() -> None:
    saida = await _recomendar({"orcamento_max": "2500", "uso": None, "condicao": None})
    c = saida.conteudo
    assert c["status"] == "ok"
    assert "texto_pronto" not in c and c["frase_reserva"].count("•") >= 2
    assert _passo(saida).passo is Passo.ESCOLHER_OPCAO


async def test_recomendacao_so_o_principal_seguir_com_a_recomendacao() -> None:
    saida = await _recomendar({"orcamento_max": "1900", "uso": None, "condicao": None})
    c = saida.conteudo
    assert c["status"] == "acima_do_orcamento"
    assert "texto_pronto" not in c and c["frase_reserva"].rstrip().endswith(".")
    assert _passo(saida).passo is Passo.SEGUIR_COM_RECOMENDACAO


async def test_recomendacao_sugestao_de_entrada_escolher_a_opcao() -> None:
    estado = replace(VAZIO, perguntas_anteriores=("orcamento",))
    saida = await _recomendar({"orcamento_max": None, "uso": None, "condicao": None}, estado)
    assert saida.conteudo["status"] == "sugestao_de_entrada"
    assert _passo(saida).passo is Passo.ESCOLHER_OPCAO


async def test_recomendacao_sem_a_marca_pedida_o_passo_e_a_marca() -> None:
    saida = await _recomendar(
        {"orcamento_max": "2500", "uso": None, "condicao": None}, fala="quero um samsung"
    )
    assert saida.conteudo["status"] == "sem_marca"
    assert saida.conteudo["marca_nome"] == "Samsung"
    assert "texto_pronto" not in saida.conteudo
    assert _passo(saida).passo is Passo.MARCA


async def test_recomendacao_com_duas_marcas_o_passo_e_a_marca() -> None:
    saida = await _recomendar(
        {"orcamento_max": "2500", "uso": None, "condicao": None},
        fala="quero um iphone ou um samsung",
    )
    assert saida.conteudo["status"] == "pedir_marca"
    assert "texto_pronto" not in saida.conteudo
    passo = _passo(saida)
    assert passo.passo is Passo.MARCA
    assert passo.detalhe == {"marcas": "iPhone ou Samsung"}


async def test_sugerir_upgrade_so_fatos_e_ver_o_upgrade() -> None:
    from app.application.agente.ferramentas import negociacao  # noqa: F401  (a ficha vem do fluxo)

    amb = await criar_ambiente(ITENS_REC)
    estado = VAZIO
    r = await amb.rodar(
        "registrar_interesse",
        {
            "modelo": "iPhone 13",
            "capacidade": "128GB",
            "cor": "Azul",
            "condicao": None,
            "sem_preferencia": None,
            "orcamento_max": "3000",
            "uso": "fotos",
        },
        estado,
    )
    estado = r.estado
    r = await amb.rodar("confirmar_item", {"sku": "IP13-128-AZUL"}, estado)
    estado = r.estado
    r = await amb.rodar(
        "registrar_usado", {"tem_troca": False}, replace(estado, troca_perguntada=True)
    )
    estado = r.estado
    r = await amb.rodar(
        "registrar_compra",
        {
            "data_prevista": date(2026, 11, 20).isoformat(),
            "tipo_pagamento": "pix",
            "parcelas": None,
            "bandeira": None,
            "entrada": None,
        },
        estado,
    )
    estado = r.estado
    r = await amb.rodar("calcular_proposta", {}, estado)
    assert not r.erro, r.conteudo
    estado = r.estado
    saida = await _rodar(amb, recomendacao, "sugerir_upgrade", {}, estado)
    c = saida.conteudo
    assert c["status"] == "ok"
    if c["upgrade"] is not None:
        assert "pergunte" not in c["mensagem"].lower()
        assert _passo(saida).passo is Passo.VER_UPGRADE
    else:
        assert saida.passo is None


# --- foto ----------------------------------------------------------------------------------------


async def test_enviar_foto_sem_elogio_curto_nem_volte_a_pergunta() -> None:
    from app.application.agente.ferramentas import foto

    amb = await criar_ambiente(ITENS_REC)
    estado = replace(
        VAZIO,
        ficha=VAZIO.ficha.com_interesse(
            modelo=ModeloAparelho.de("iPhone 13"), sku_estoque_confirmado="IP13-128-AZUL"
        ),
    )
    saida = await _rodar(amb, foto, "enviar_foto", {"sku": "IP13-128-AZUL"}, estado)
    assert saida.conteudo["enviada"] is False  # sem fonte de fotos no ambiente
    assert "proximo_passo" in saida.conteudo
