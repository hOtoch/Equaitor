"""Turno inteiro com a pergunta opcional (spec 066, EQ-514).

Caso real de 2026-12-19 (simulador): depois da recomendacao (iPhone 16e e iPhone 15), o cliente
perguntou "o iphone 16 e melhor ne? a camera dele" e depois "mas o iphone 16 e melhor que o 15?";
a IA ignorou a pergunta duas vezes para cumprir o objetivo (data, capacidade). Agora, quando o
cliente pergunta ou so comenta, a resposta sem pergunta passa UMA vez; na seguinte o codigo volta
a cobrar a pergunta (limite de uma).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ResultadoEntrada, ResumoRodada
from app.domain.ficha import Ficha
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import ModeloAparelho

from .apoio_processar import Cenario, criar_cenario, ganchos_sem_troca_presumida, texto

RECOMENDACAO = "Tenho o iPhone 16e e o iPhone 15. Qual deles prefere?"
PERGUNTA_1 = "o iphone 16 é melhor ne? a camera dele"
PERGUNTA_2 = "mas o iphone 16 é melhor que o 15?"
SEM_PERGUNTA = "O 16 tem câmera melhor, sim."
SEM_PERGUNTA_2 = "O 16 também é mais rápido."
COM_PERGUNTA = "O 16 tem câmera melhor. Qual capacidade prefere?"


class _Observador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.resumos.append(resumo)

    def opcionais(self) -> list[bool]:
        """O `pergunta_opcional` do evento `objetivo_do_turno` de cada rodada."""
        return [
            p["pergunta_opcional"]
            for r in self.resumos
            for t, p in r.eventos
            if t == "objetivo_do_turno"
        ]


def _ganchos(observador: _Observador, *, antes: tuple[Any, ...] = ()) -> Any:
    base = ganchos_sem_troca_presumida(reescrita=True)
    sem_registro = tuple(g for g in base.antes if g.__module__.rsplit(".", 1)[-1] != "registro")
    return replace(base, antes=(*sem_registro, *antes), observador=observador)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _do_tipo(c: Cenario, tipo: str) -> list[dict[str, Any]]:
    return [p for t, p in _eventos(c) if t == tipo]


async def _com_ficha(c: Cenario, *, ultima: str | None = RECOMENDACAO) -> None:
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    await c.atendimento.salvar(
        c.loja_id,
        c.lead_id,
        replace(estado, nome_cliente="Marina", ficha=ficha, ultima_resposta_ia=ultima),
    )


async def test_cliente_pergunta_e_a_ia_responde_sem_pergunta_nao_pede_reescrita() -> None:
    obs = _Observador()
    c = await criar_cenario([texto(SEM_PERGUNTA)], ganchos=_ganchos(obs))
    await _com_ficha(c)

    await c.turno(PERGUNTA_1)

    assert len(c.llm.chamadas) == 1
    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]
    assert obs.opcionais() == [True]
    assert c.canal.textos == [SEM_PERGUNTA]


async def test_a_mensagem_de_estado_diz_que_a_pergunta_e_opcional() -> None:
    obs = _Observador()
    c = await criar_cenario([texto(SEM_PERGUNTA)], ganchos=_ganchos(obs))
    await _com_ficha(c)

    await c.turno(PERGUNTA_1)

    blocos = [
        b.texto
        for m in c.llm.chamadas[0].mensagens
        if m.papel == "system"
        for b in m.blocos
        if hasattr(b, "texto")
    ]
    estado = next(t for t in blocos if "OBJETIVO DO TURNO" in t)
    assert "opcional" in estado and "responda primeiro" in estado.lower()


async def test_so_comentou_a_ia_responde_sem_pergunta() -> None:
    obs = _Observador()
    c = await criar_cenario([texto("Fico feliz que tenha gostado!")], ganchos=_ganchos(obs))
    await _com_ficha(c)

    await c.turno("show")

    assert "reescrita_pedida" not in [t for t, _ in _eventos(c)]
    assert obs.opcionais() == [True]


async def test_no_turno_seguinte_sem_pergunta_de_novo_cobra_a_reescrita() -> None:
    obs = _Observador()
    c = await criar_cenario(
        [texto(SEM_PERGUNTA), texto(SEM_PERGUNTA_2), texto(COM_PERGUNTA)], ganchos=_ganchos(obs)
    )
    await _com_ficha(c)

    await c.turno(PERGUNTA_1)
    await c.turno(PERGUNTA_2)

    # turno 1: 1 chamada, sem reescrita; turno 2: a anterior saiu sem pergunta, entao cobra
    assert len(c.llm.chamadas) == 3
    assert _do_tipo(c, "reescrita_pedida") == [{"faltas": ["objetivo"]}]
    assert obs.opcionais() == [True, False]
    assert c.canal.textos == [SEM_PERGUNTA, COM_PERGUNTA]


async def test_resposta_anterior_sem_pergunta_cobra_logo() -> None:
    obs = _Observador()
    c = await criar_cenario([texto(SEM_PERGUNTA), texto(COM_PERGUNTA)], ganchos=_ganchos(obs))
    await _com_ficha(c, ultima="Temos o iPhone 16e e o iPhone 15.")

    await c.turno(PERGUNTA_1)

    assert _do_tipo(c, "reescrita_pedida") == [{"faltas": ["objetivo"]}]
    assert obs.opcionais() == [False]


async def test_informacao_nova_na_ficha_cobra() -> None:
    async def registra_a_capacidade(
        ctx: ContextoTurno, estado: EstadoAtendimento
    ) -> ResultadoEntrada:
        from app.domain.valores import Capacidade

        ficha = estado.ficha.com_interesse(capacidade=Capacidade(256))
        return ResultadoEntrada(estado=replace(estado, ficha=ficha))

    obs = _Observador()
    c = await criar_cenario(
        [texto(SEM_PERGUNTA), texto(COM_PERGUNTA)],
        ganchos=_ganchos(obs, antes=(registra_a_capacidade,)),
    )
    await _com_ficha(c)

    await c.turno("quero o de 256")

    assert _do_tipo(c, "reescrita_pedida") == [{"faltas": ["objetivo"]}]
    assert obs.opcionais() == [False]


async def test_preco_travado_pela_data_cobra() -> None:
    async def preco_travado(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        cand = Candidato(Passo.DATA, "preco", {"motivo": "preco"})
        return ResultadoEntrada(estado=estado, candidatos=(cand,))

    obs = _Observador()
    c = await criar_cenario(
        [texto(SEM_PERGUNTA), texto("O valor sai pela data. Para quando pensa em comprar?")],
        ganchos=_ganchos(obs, antes=(preco_travado,)),
    )
    await _com_ficha(c)

    await c.turno("quanto fica o 16?")

    assert _do_tipo(c, "reescrita_pedida") == [{"faltas": ["objetivo"]}]
    assert obs.opcionais() == [False]
