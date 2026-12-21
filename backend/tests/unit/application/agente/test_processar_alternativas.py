"""Turno inteiro com as alternativas do objetivo (spec 067, EQ-522).

O objetivo traz o preferido (CAPACIDADE) e uma alternativa (DATA). A IA pode perguntar a data no
lugar da capacidade: nao ha reescrita, o rastro grava o assunto escolhido e a capacidade volta como
preferido na mensagem seguinte (`passo_adiado`). Pergunta sobre um assunto livre fora do conjunto
(a troca antes do preco) pede UMA reescrita; assunto que o classificador nao reconhece passa.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ResumoRodada
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from app.domain.valores import ModeloAparelho

from .apoio_processar import Cenario, criar_cenario, ganchos_sem_troca_presumida, texto

PERGUNTA_DA_CAPACIDADE = "Qual capacidade você prefere?"
PERGUNTA_DA_DATA = "Para quando você pensa em comprar?"
PERGUNTA_DA_TROCA = "Você tem um aparelho para dar na troca?"
SEM_ASSUNTO_RECONHECIDO = "O que mais te interessa nesse aparelho?"


class _Observador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.resumos.append(resumo)

    def rastro(self, rodada: int) -> dict[str, Any]:
        (payload,) = [p for t, p in self.resumos[rodada].eventos if t == "objetivo_do_turno"]
        return payload


def _ganchos(observador: _Observador) -> Any:
    base = ganchos_sem_troca_presumida(reescrita=True)
    sem_registro = tuple(g for g in base.antes if g.__module__.rsplit(".", 1)[-1] != "registro")
    return replace(base, antes=sem_registro, observador=observador)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _estados(c: Cenario, chamada_n: int) -> str:
    msgs = c.llm.chamadas[chamada_n].mensagens
    blocos = [
        _texto(m) for m in msgs if m.papel == "system" and "ESTADO DO ATENDIMENTO" in _texto(m)
    ]
    return blocos[-1]


async def _cenario(respostas: list[Any], obs: _Observador) -> Cenario:
    """Modelo conhecido, capacidade e data em aberto, nome conhecido: preferido CAPACIDADE, com a
    data como alternativa (a troca so entra depois do preco)."""
    c = await criar_cenario(respostas, ganchos=_ganchos(obs))
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    ficha: Ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, replace(estado, nome_cliente="Marina", ficha=ficha)
    )
    return c


async def _estado(c: Cenario) -> EstadoAtendimento:
    return await c.atendimento.obter(c.loja_id, c.lead_id)


async def test_o_estado_oferece_a_alternativa_e_o_rastro_traz_o_conjunto() -> None:
    obs = _Observador()
    c = await _cenario([texto(PERGUNTA_DA_CAPACIDADE)], obs)
    await c.turno("quero o iphone 16")

    assert "pergunte sobre" in _estados(c, 0) and "para quando" in _estados(c, 0)
    rastro = obs.rastro(0)
    assert rastro["passo"] == "capacidade"
    assert rastro["alternativas"] == ["data"]
    assert rastro["assunto_escolhido"] == "capacidade"  # perguntou o preferido


async def test_alternativa_nao_pede_reescrita_e_o_preferido_volta_no_turno_seguinte() -> None:
    obs = _Observador()
    c = await _cenario(
        [
            texto(f"Bom modelo. {PERGUNTA_DA_DATA}"),
            texto(f"Anotei. {PERGUNTA_DA_CAPACIDADE}"),
        ],
        obs,
    )
    await c.turno("quero o iphone 16, vou comprar logo")

    assert len(c.llm.chamadas) == 1  # sem reescrita
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]
    rastro = obs.rastro(0)
    assert rastro["passo"] == "capacidade" and rastro["assunto_escolhido"] == "data"
    depois = await _estado(c)
    assert depois.passo_adiado is not None and depois.passo_adiado["passo"] == "capacidade"

    await c.turno("semana que vem")

    assert "saber a capacidade de armazenamento" in _estados(c, 1)
    assert obs.rastro(1)["passo"] == "capacidade"
    assert obs.rastro(1)["assunto_escolhido"] == "capacidade"
    assert (await _estado(c)).passo_adiado is None  # o preferido foi perguntado: nada fica adiado


async def test_preferido_perguntado_nao_deixa_nada_adiado() -> None:
    obs = _Observador()
    c = await _cenario([texto(PERGUNTA_DA_CAPACIDADE)], obs)
    await c.turno("quero o iphone 16")

    assert (await _estado(c)).passo_adiado is None


async def test_troca_antes_do_preco_pede_uma_reescrita() -> None:
    obs = _Observador()
    c = await _cenario(
        [texto(f"Bom modelo. {PERGUNTA_DA_TROCA}"), texto(PERGUNTA_DA_CAPACIDADE)], obs
    )
    await c.turno("quero o iphone 16")

    assert len(c.llm.chamadas) == 2
    nota = _texto(c.llm.chamadas[1].mensagens[-2])
    assert "sobre a troca" in nota and "ainda não é a hora" in nota
    assert ("reescrita_pedida", {"faltas": ["objetivo"]}) in _eventos(c)
    assert c.canal.textos == [PERGUNTA_DA_CAPACIDADE]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_reescrita_que_insiste_no_assunto_sai_como_esta_e_grava_o_evento() -> None:
    obs = _Observador()
    resposta = f"Bom modelo. {PERGUNTA_DA_TROCA}"
    c = await _cenario([texto(resposta), texto(resposta)], obs)
    await c.turno("quero o iphone 16")

    assert c.canal.textos == [resposta]  # nada colado nem cortado
    assert ("objetivo_nao_cumprido", {"falta": "fora_do_conjunto"}) in _eventos(c)
    assert obs.rastro(0)["assunto_escolhido"] is None
    assert (await _estado(c)).passo_adiado is None  # nenhuma alternativa foi escolhida


async def test_assunto_nao_reconhecido_passa() -> None:
    obs = _Observador()
    c = await _cenario([texto(SEM_ASSUNTO_RECONHECIDO)], obs)
    await c.turno("quero o iphone 16")

    assert len(c.llm.chamadas) == 1
    assert c.canal.textos == [SEM_ASSUNTO_RECONHECIDO]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]
    assert obs.rastro(0)["assunto_escolhido"] is None


async def test_alternativa_no_lugar_do_nome_nao_marca_o_nome_como_perguntado() -> None:
    """O nome nao foi perguntado: sem a marca ele volta no turno seguinte (nao fica no adiado,
    que so guarda passos que a ficha sabe resolver)."""
    obs = _Observador()
    c = await _cenario([texto(f"Bom modelo. {PERGUNTA_DA_CAPACIDADE}")], obs)
    estado = await _estado(c)
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, nome_cliente=None))
    await c.turno("quero o iphone 16")

    rastro = obs.rastro(0)
    assert rastro["passo"] == "nome" and rastro["alternativas"][0] == "capacidade"
    assert rastro["assunto_escolhido"] == "capacidade"
    depois = await _estado(c)
    assert depois.nome_perguntado is False
    assert depois.passo_adiado is None


class _VozConsultiva:
    """Ritmo consultivo: o uso entra como passo do turno (preferido ou alternativa)."""

    async def perfil_ativo(self, loja_id: Any) -> PerfilAtendimento:
        respostas = RespostasAtendimento(
            tom=TomPartida.NEUTRO,
            emoji=UsoEmoji.NENHUM,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
        )
        return PerfilAtendimento(respostas=respostas)


async def test_uso_no_dia_a_dia_marca_uso_perguntado() -> None:
    """Caso real de 2026-12-20: "usar o celular no dia a dia" era lido como data (a pergunta do
    uso nao ganhava a marca `uso_perguntado` e o uso voltava a ser perguntado)."""
    obs = _Observador()
    c = await _cenario([texto("Bom modelo. Como você vai usar o celular no dia a dia?")], obs)
    c.caso._perfis = _VozConsultiva()
    await c.turno("quero o iphone 16")

    assert len(c.llm.chamadas) == 1  # sem reescrita
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]
    assert obs.rastro(0)["assunto_escolhido"] == "uso"
    assert (await _estado(c)).uso_perguntado is True


async def test_preferido_citado_nao_adia() -> None:
    """A pergunta cita a alternativa (data) e o preferido (capacidade): vale o preferido e nada
    fica adiado."""
    obs = _Observador()
    c = await _cenario(
        [texto("Bom modelo. Qual capacidade você prefere e pra quando pensa em comprar?")], obs
    )
    await c.turno("quero o iphone 16")

    assert obs.rastro(0)["assunto_escolhido"] == "capacidade"
    assert (await _estado(c)).passo_adiado is None
