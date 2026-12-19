"""`consultar_preco` com o perfil da loja e o ritmo consultivo (spec 050, EQ-357; spec 052, EQ-393).

Na spec 050 as perguntas do bloqueio (capacidade, condicao, data) e do fim do preco (cor, troca,
pagamento) saiam do `consultar_preco` na versao do tom da loja. Na spec 052 a ferramenta deixou de
perguntar: devolve o `passo` (com `motivo="preco"` no bloqueio) e quem monta a pergunta no tom da
loja, com emoji so na politica `livre`, e o decisor do turno (`domain/proximo_passo.py`, testado
em `tests/unit/domain/test_proximo_passo.py`). No ritmo consultivo, o primeiro passo e o uso, uma
vez so.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import preco
from app.domain.estoque import Condicao
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade, ModeloAparelho

from .apoio_ferramentas import Ambiente, criar_ambiente, item

ITENS = [
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4199),
    item("IP15-256-PRETO", "iPhone 15", 256, "Preto", 4899),
    item("IP15-128-SEMI", "iPhone 15", 128, "Preto", 3500, condicao=Condicao.SEMINOVO, bateria=90),
]
DATA = date(2026, 12, 16)


def _estado(
    *,
    capacidade: int | None = None,
    condicao: Condicao | None = None,
    data: bool = True,
    **campos: object,
) -> EstadoAtendimento:
    ficha = EstadoAtendimento().ficha
    if data:
        ficha = ficha.com(data_prevista_compra=DATA)
    ficha = ficha.com_interesse(
        modelo=ModeloAparelho.de("iPhone 15"),
        capacidade=None if capacidade is None else Capacidade(capacidade),
        condicao=condicao,
    )
    return EstadoAtendimento(ficha=ficha, **campos)  # type: ignore[arg-type]


def _loja(tom: str, emoji: str) -> dict[str, object]:
    return {"fonte_estilo": "loja", "tom_resposta": tom, "emoji_resposta": emoji}


async def _amb(ritmo: Ritmo | None = None) -> Ambiente:
    amb = await criar_ambiente(ITENS)
    return replace(amb, ctx=replace(amb.ctx, ritmo=ritmo))


async def _passo(amb: Ambiente, entrada: dict[str, str], estado: EstadoAtendimento) -> Candidato:
    saida = await preco.FERRAMENTAS[0].handler(entrada, estado, amb.ctx)
    assert "proxima_pergunta" not in saida.conteudo
    assert saida.passo is not None, saida.conteudo
    return saida.passo


async def test_bloqueio_com_o_perfil_da_loja_devolve_so_o_passo_com_a_justificativa() -> None:
    amb = await _amb()
    for loja in (_loja("informal", "livre"), _loja("formal", "nunca")):
        passo = await _passo(amb, {"modelo": "iPhone 15"}, _estado(**loja))
        assert (passo.passo, passo.detalhe) == (Passo.CAPACIDADE, {"motivo": "preco"})


async def test_bloqueio_da_condicao_e_da_data_com_o_perfil_da_loja() -> None:
    amb = await _amb()
    loja = _loja("informal", "livre")
    passo = await _passo(amb, {"modelo": "iPhone 15", "capacidade": "128GB"}, _estado(**loja))
    assert (passo.passo, passo.detalhe) == (Passo.CONDICAO, {"motivo": "preco"})
    entrada = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    passo = await _passo(amb, entrada, _estado(data=False, **loja))
    assert (passo.passo, passo.detalhe) == (Passo.DATA, {"motivo": "preco"})


async def test_sem_perfil_o_passo_e_o_mesmo() -> None:
    amb = await _amb()
    for campos in ({}, {"registro_cliente": "giria"}):
        passo = await _passo(amb, {"modelo": "iPhone 15"}, _estado(**campos))
        assert passo.passo is Passo.CAPACIDADE


async def test_o_fim_do_preco_com_o_perfil_da_loja_nao_traz_pergunta() -> None:
    """Preco com a troca ainda nao perguntada: o passo e a troca; o texto sai so com os fatos."""
    amb = await _amb()
    pedido = {"modelo": "iPhone 15", "capacidade": "128GB", "condicao": "novo"}
    estado = _estado(capacidade=128, condicao=Condicao.NOVO, **_loja("informal", "livre"))
    saida = await preco.FERRAMENTAS[0].handler(pedido, estado, amb.ctx)
    assert saida.conteudo["status"] == "preco"
    assert "?" not in saida.conteudo["frase_reserva"]
    assert saida.passo is not None and saida.passo.passo is Passo.TROCA

    ficha = _estado().ficha.com(tem_troca=False)
    estado = EstadoAtendimento(
        ficha=ficha.com_interesse(capacidade=Capacidade(128), condicao=Condicao.NOVO),
        **_loja("formal", "nunca"),  # type: ignore[arg-type]
    )
    saida = await preco.FERRAMENTAS[0].handler(pedido, estado, amb.ctx)
    assert "?" not in saida.conteudo["frase_reserva"]
    assert saida.passo is not None and saida.passo.passo is Passo.PAGAMENTO_TIPO


async def test_consultivo_o_primeiro_passo_e_o_uso_uma_vez() -> None:
    """Consultivo com uso nao dito: o bloqueio e o uso, uma vez; depois a capacidade."""
    amb = await _amb(Ritmo.CONSULTIVO)
    estado = _estado(**_loja("informal", "livre"))
    saida = await preco.FERRAMENTAS[0].handler({"modelo": "iPhone 15"}, estado, amb.ctx)
    c = saida.conteudo
    assert c["status"] == "bloqueado"
    assert c["faltam"] == ["uso"]
    assert saida.passo is not None
    assert (saida.passo.passo, saida.passo.detalhe) == (Passo.USO, {"motivo": "preco"})
    assert saida.estado.uso_perguntado is True

    r2 = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, saida.estado)
    assert r2.conteudo["faltam"] == ["capacidade"]


async def test_consultivo_com_uso_na_ficha_nao_pergunta() -> None:
    amb = await _amb(Ritmo.CONSULTIVO)
    estado = _estado()
    # trabalho nao decide a capacidade (spec 066: fotos, videos e jogos deduzem 256GB)
    estado = replace(estado, ficha=estado.ficha.com(uso="trabalho"))
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, estado)
    assert r.conteudo["faltam"] == ["capacidade"]


async def test_direto_nao_pergunta_o_uso() -> None:
    amb = await _amb(Ritmo.DIRETO)
    r = await amb.rodar("consultar_preco", {"modelo": "iPhone 15"}, _estado())
    assert r.conteudo["faltam"] == ["capacidade"]
