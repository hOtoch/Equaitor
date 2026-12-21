"""Spec 070 (EQ-483, T1): a IA le so o estado do turno atual.

Antes, o estado era gravado na transcricao a cada turno e, numa conversa longa, a IA lia dezenas
de estados vencidos. Agora o estado e montado a CADA CHAMADA ao LLM, com o estado e o objetivo em
vigor, e vai no FIM das mensagens enviadas; nada dele e gravado. Quando o dia muda, uma linha
curta do dia entra na transcricao. O texto do estado lido por cada chamada vai para o rastro.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.prompt import linha_do_dia
from app.application.agente.turno import ContextoTurno, ResultadoEntrada, ResumoRodada
from app.application.agente.turno.rastro import montar_dados
from app.application.llm import BlocoTexto, MensagemLLM

from .apoio_processar import (
    INTERESSE_16,
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    texto,
)

MARCA = "ESTADO DO ATENDIMENTO"
DIA_1 = date(2026, 12, 19)
DIA_2 = date(2026, 12, 20)


class _Observador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.resumos.append(resumo)


def _txt(m: MensagemLLM) -> str:
    return "\n".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


def _e_estado(m: MensagemLLM) -> bool:
    return m.papel == "system" and _txt(m).startswith(MARCA)


def _estados(msgs: list[MensagemLLM]) -> list[MensagemLLM]:
    return [m for m in msgs if _e_estado(m)]


def _linhas_do_dia(msgs: list[MensagemLLM]) -> list[str]:
    return [_txt(m) for m in msgs if m.papel == "system" and _txt(m).startswith("Mensagens de ")]


def _no_dia(c: Cenario, dia: date) -> None:
    c.caso._hoje = lambda: dia


async def test_tres_turnos_um_estado_no_fim() -> None:
    c = await criar_cenario([texto("Oi!"), texto("Temos sim."), texto("Qual cor?")])
    for fala in ("oi", "tem o 16?", "pode ser"):
        await c.turno(fala)

    ultima = c.llm.chamadas[-1].mensagens
    assert len(_estados(ultima)) == 1
    assert _e_estado(ultima[-1])
    gravada = await c.transcricao.listar(c.conversa_id)
    assert _estados(gravada) == []


async def test_estado_atualizado_depois_da_ferramenta() -> None:
    c = await criar_cenario(
        [
            _chama("t1", "registrar_interesse", INTERESSE_16),
            texto("Anotado!"),
        ]
    )
    await c.turno("quero o 16 preto de 128")

    primeira, segunda = (_txt(_estados(x.mensagens)[-1]) for x in c.llm.chamadas)
    assert "preto" not in primeira.lower().split("o que já sabemos")[1].split("o que falta")[0]
    assert "preto" in segunda.lower().split("o que já sabemos")[1].split("o que falta")[0]
    for chamada_llm in c.llm.chamadas:
        assert len(_estados(chamada_llm.mensagens)) == 1
        assert _e_estado(chamada_llm.mensagens[-1])
    # o resultado da ferramenta fica ANTES do estado
    assert c.llm.chamadas[1].mensagens[-2].papel == "user"


async def test_reescrita_estado_no_fim() -> None:
    c = await criar_cenario(
        [
            texto("Boa tarde! Seja bem-vindo à Loja Demo."),
            texto("Boa tarde! Seja bem-vindo à Loja Demo. Qual aparelho você procura?"),
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.turno("oi, boa tarde")

    assert len(c.llm.chamadas) == 2  # o rascunho sem pergunta pediu a reescrita
    segunda = c.llm.chamadas[1].mensagens
    assert [m.papel for m in segunda[-3:-1]] == ["assistant", "user"]
    assert _e_estado(segunda[-1])
    assert len(_estados(segunda)) == 1


async def test_linha_do_dia_antes_da_primeira_fala_de_cada_dia() -> None:
    c = await criar_cenario([texto("a"), texto("b"), texto("c"), texto("d")])
    _no_dia(c, DIA_1)
    await c.turno("oi")  # 1a mensagem da conversa: a linha entra depois da fala
    await c.turno("tem o 16?")  # mesmo dia: sem linha nova
    _no_dia(c, DIA_2)
    await c.turno("e hoje?")  # dia novo: a linha vem antes da fala
    await c.turno("ok")

    gravada = await c.transcricao.listar(c.conversa_id)
    assert _linhas_do_dia(gravada) == [linha_do_dia(DIA_1), linha_do_dia(DIA_2)]
    falas = [m for m in gravada if m.papel == "user"]
    i_fala_1 = gravada.index(falas[0])
    assert _txt(gravada[i_fala_1 + 1]) == linha_do_dia(DIA_1)  # depois da 1a fala da conversa
    i_fala_3 = gravada.index(falas[2])
    assert _txt(gravada[i_fala_3 - 1]) == linha_do_dia(DIA_2)  # antes da 1a fala do dia 2
    assert gravada[0].papel == "user"  # a API nao recebe `system` como 1a mensagem
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.dia_marcado == DIA_2
    # a IA tambem viu a linha do dia na chamada do turno
    assert _linhas_do_dia(c.llm.chamadas[2].mensagens) == [
        linha_do_dia(DIA_1),
        linha_do_dia(DIA_2),
    ]


async def test_linha_do_dia_na_resposta_direta() -> None:
    """Turnos sem LLM (resposta direta de um gancho) tambem marcam o dia."""

    async def direto(ctx: Any, estado: EstadoAtendimento) -> ResultadoEntrada:
        return ResultadoEntrada(estado, resposta_direta="Pode me mandar por texto?")

    c = await criar_cenario([], ganchos=replace(ganchos_sem_troca_presumida(), antes=(direto,)))
    _no_dia(c, DIA_1)
    await c.turno("oi")
    _no_dia(c, DIA_2)
    await c.turno("alo")

    gravada = await c.transcricao.listar(c.conversa_id)
    assert _linhas_do_dia(gravada) == [linha_do_dia(DIA_1), linha_do_dia(DIA_2)]
    falas = [m for m in gravada if m.papel == "user"]
    assert _txt(gravada[gravada.index(falas[1]) - 1]) == linha_do_dia(DIA_2)
    assert gravada[0].papel == "user"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.dia_marcado == DIA_2


async def test_conversa_antiga_mantem_os_estados() -> None:
    c = await criar_cenario([texto("Oi de novo!")])
    antigo = MensagemLLM("system", [BlocoTexto(f"{MARCA} (velho)\nHoje é 2026-11-01.")])
    await c.transcricao.acrescentar(
        c.conversa_id,
        [
            MensagemLLM("user", [BlocoTexto("oi")]),
            antigo,
            MensagemLLM("assistant", [BlocoTexto("a")]),
        ],
    )
    await c.turno("voltei")

    enviadas = c.llm.chamadas[0].mensagens
    assert antigo in enviadas  # o antigo fica onde estava
    assert len(_estados(enviadas)) == 2
    assert _e_estado(enviadas[-1]) and enviadas[-1] is not antigo
    gravada = await c.transcricao.listar(c.conversa_id)
    assert _estados(gravada) == [antigo]  # nenhum novo gravado


async def test_instrucoes_do_sistema_continuam() -> None:
    c = await criar_cenario([texto("Voltei!")])
    instrucao = MensagemLLM("system", [BlocoTexto("[Sistema] O vendedor devolveu a conversa.")])
    await c.transcricao.acrescentar(
        c.conversa_id,
        [MensagemLLM("user", [BlocoTexto("oi")]), instrucao],
    )
    await c.turno("e ai?")

    enviadas = c.llm.chamadas[0].mensagens
    assert instrucao in enviadas
    gravada = await c.transcricao.listar(c.conversa_id)
    assert instrucao in gravada


async def test_rastro_com_o_estado_lido() -> None:
    obs = _Observador()
    base = ganchos_sem_troca_presumida()
    c = await criar_cenario(
        [_chama("t1", "registrar_interesse", INTERESSE_16), texto("Anotado!")],
        ganchos=replace(base, observador=obs),
    )
    await c.turno("quero o 16 preto de 128")

    (resumo,) = obs.resumos
    lidos = [x["estado_lido"] for x in resumo.chamadas_llm]
    assert lidos == [_txt(_estados(x.mensagens)[-1]) for x in c.llm.chamadas]
    assert lidos[0] != lidos[1]
    dados = montar_dados(resumo)
    assert [x["estado_lido"] for x in dados["chamadas_llm"]] == lidos


def _chama(id_: str, nome: str, entrada: dict[str, Any]) -> Any:
    return RespostaRoteirizada(chamadas=[chamada(id_, nome, entrada)])
