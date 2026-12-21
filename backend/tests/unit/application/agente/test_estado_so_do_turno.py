"""Spec 070 (EQ-483, T1): a IA le so o estado do turno atual.

Antes, o estado era gravado na transcricao a cada turno e, numa conversa longa, a IA lia dezenas
de estados vencidos. Agora o estado e montado UMA vez por turno e vai logo depois da fala do
cliente (e da linha do dia e da abertura, se houver); nada dele e gravado. Quando o dia muda, uma
linha curta do dia entra na transcricao.

EQ-537 (2a correcao do PR #508): o estado vai so na 1a chamada do turno e na reescrita. Medido na
OpenAI real em 2026-12-21: o cache so reaproveita o comeco de um envio a partir de onde um envio
ANTERIOR terminou; com o estado no meio de todos os envios do turno, nenhum envio anterior era
prefixo do turno seguinte (81% do comeco igual, mas so o prompt fixo foi descontado). O texto do
estado lido vai para o rastro so onde ele foi enviado.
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
from app.application.llm import BlocoTexto, MensagemLLM, ResultadoFerramenta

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


async def test_tres_turnos_um_estado_logo_depois_da_fala_e_nada_gravado() -> None:
    c = await criar_cenario([texto("Oi!"), texto("Temos sim."), texto("Qual cor?")])
    for fala in ("oi", "tem o 16?", "pode ser"):
        await c.turno(fala)

    for chamada_llm in c.llm.chamadas:
        assert len(_estados(chamada_llm.mensagens)) == 1
    ultima = c.llm.chamadas[-1].mensagens
    # turno sem ferramenta: [... turnos antigos, fala, ESTADO]
    assert _e_estado(ultima[-1])
    assert ultima[-2].papel == "user" and "pode ser" in _txt(ultima[-2])
    gravada = await c.transcricao.listar(c.conversa_id)
    assert _estados(gravada) == []


async def test_estado_so_na_primeira_chamada_do_turno_com_ferramenta() -> None:
    """1a chamada: [fala, linha do dia, ESTADO]; depois da ferramenta, o envio e so o historico
    (chamada da IA e resultado), sem estado."""
    c = await criar_cenario(
        [
            _chama("t1", "registrar_interesse", INTERESSE_16),
            texto("Anotado!"),
        ]
    )
    await c.turno("quero o 16 preto de 128")

    primeira, segunda = (x.mensagens for x in c.llm.chamadas)
    assert len(_estados(primeira)) == 1
    assert _e_estado(primeira[-1]) and primeira[0].papel == "user"
    assert _estados(segunda) == []
    # [fala, linha do dia, chamada da IA, resultado]: a 1a chamada sem o estado e prefixo da 2a
    sem_estado = [m for m in primeira if not _e_estado(m)]
    assert segunda[: len(sem_estado)] == sem_estado
    assert [m.papel for m in segunda[-2:]] == ["assistant", "user"]


async def test_cache_entre_turnos_ultimo_envio_e_prefixo_do_turno_seguinte() -> None:
    """Medicao de 2026-12-21 (fumaca real, OpenAI, gpt-6-luna): o cache so reaproveita o comeco de
    um envio a partir do fim de um envio ANTERIOR. Com o estado do turno N no meio de todos os
    envios do turno N, e sem ele no turno N+1, nenhum envio anterior era prefixo do novo: a 1a
    chamada de cada turno descontou so o prompt fixo (14.280 tokens) e cobrou a conversa inteira,
    mesmo com 81% do comeco igual. O envio da ultima chamada de um turno com ferramenta tem de ser
    prefixo exato da 1a chamada do turno seguinte, descontado o estado do turno seguinte."""
    c = await criar_cenario(
        [
            _chama("t1", "registrar_interesse", INTERESSE_16),
            texto("Anotado!"),
            texto("Qual cor?"),
        ]
    )
    await c.turno("quero o 16 preto de 128")
    await c.turno("pode ser")

    ultima_do_turno_1 = c.llm.chamadas[1].mensagens
    primeira_do_turno_2 = c.llm.chamadas[2].mensagens
    assert len(_estados(primeira_do_turno_2)) == 1
    sem_estado = [m for m in primeira_do_turno_2 if not _e_estado(m)]
    assert sem_estado[: len(ultima_do_turno_1)] == ultima_do_turno_1


async def test_regressao_estado_nunca_e_a_ultima_mensagem_depois_do_resultado() -> None:
    """Caso 2026-12-21 (fumaca real, OpenAI, conversa `preco_tres_vezes`): com o estado remontado
    no FIM a cada chamada, o modelo lia "OBJETIVO DO TURNO..." como a ultima instrucao depois do
    resultado da ferramenta e chamava a ferramenta de novo: 81 chamadas ao LLM contra 18 da
    `main` (`consultar_preco` 10 vezes seguidas no mesmo turno, ate o limite de iteracoes).
    Depois de um resultado de ferramenta, a ultima mensagem enviada e o proprio resultado."""
    c = await criar_cenario(
        [
            _chama("t1", "registrar_interesse", INTERESSE_16),
            _chama("t2", "registrar_interesse", INTERESSE_16),
            texto("Anotado!"),
        ]
    )
    await c.turno("quero o 16 preto de 128")

    assert len(c.llm.chamadas) == 3
    for chamada_llm in c.llm.chamadas[1:]:
        ultima = chamada_llm.mensagens[-1]
        assert ultima.papel == "user"
        assert any(isinstance(b, ResultadoFerramenta) for b in ultima.blocos)
        assert not _e_estado(ultima)
        assert _estados(chamada_llm.mensagens) == []


async def test_reescrita_leva_o_estado_na_mesma_posicao() -> None:
    """A reescrita e a escrita final: o envio dela nao vira comeco de nada, entao o estado vai
    de novo, na posicao `k` (logo depois da fala), antes do rascunho e da nota."""
    c = await criar_cenario(
        [
            texto("Boa tarde! Seja bem-vindo à Loja Demo."),
            texto("Boa tarde! Seja bem-vindo à Loja Demo. Qual aparelho você procura?"),
        ],
        ganchos=ganchos_sem_troca_presumida(reescrita=True),
    )
    await c.turno("oi, boa tarde")

    assert len(c.llm.chamadas) == 2  # o rascunho sem pergunta pediu a reescrita
    primeira, segunda = (x.mensagens for x in c.llm.chamadas)
    assert len(_estados(segunda)) == 1
    assert segunda.index(_estados(segunda)[0]) == primeira.index(_estados(primeira)[0])
    # o rascunho e a nota ficam depois do estado, so em memoria
    assert [m.papel for m in segunda[-2:]] == ["assistant", "user"]
    assert _e_estado(segunda[-3])
    gravada = await c.transcricao.listar(c.conversa_id)
    assert _estados(gravada) == []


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
    # o estado vai logo depois da fala do turno: [linha do dia, fala, ESTADO]; na 1a mensagem da
    # conversa, [fala, linha do dia, ESTADO]
    primeira = c.llm.chamadas[0].mensagens
    assert [_txt(m)[:13] for m in primeira[:2]] == ["oi", linha_do_dia(DIA_1)[:13]]
    assert _e_estado(primeira[2])
    terceira = c.llm.chamadas[2].mensagens
    assert _txt(terceira[-3]) == linha_do_dia(DIA_2)
    assert "e hoje?" in _txt(terceira[-2]) and _e_estado(terceira[-1])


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
    # o novo vai logo depois da fala do turno; o antigo nao se mexe
    assert _e_estado(enviadas[-1]) and enviadas[-1] is not antigo
    assert "voltei" in _txt(enviadas[-2])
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


async def test_rastro_com_o_estado_lido_so_onde_foi_enviado() -> None:
    obs = _Observador()
    base = ganchos_sem_troca_presumida()
    c = await criar_cenario(
        [_chama("t1", "registrar_interesse", INTERESSE_16), texto("Anotado!")],
        ganchos=replace(base, observador=obs),
    )
    await c.turno("quero o 16 preto de 128")

    (resumo,) = obs.resumos
    lidos = [x["estado_lido"] for x in resumo.chamadas_llm]
    assert lidos == [_txt(_estados(c.llm.chamadas[0].mensagens)[0]), None]
    dados = montar_dados(resumo)
    assert [x["estado_lido"] for x in dados["chamadas_llm"]] == lidos


async def test_rastro_da_reescrita_tem_o_estado() -> None:
    obs = _Observador()
    base = ganchos_sem_troca_presumida(reescrita=True)
    c = await criar_cenario(
        [
            texto("Boa tarde! Seja bem-vindo à Loja Demo."),
            texto("Boa tarde! Seja bem-vindo à Loja Demo. Qual aparelho você procura?"),
        ],
        ganchos=replace(base, observador=obs),
    )
    await c.turno("oi, boa tarde")

    (resumo,) = obs.resumos
    lidos = [x["estado_lido"] for x in resumo.chamadas_llm]
    assert lidos == [_txt(_estados(x.mensagens)[0]) for x in c.llm.chamadas]


def _chama(id_: str, nome: str, entrada: dict[str, Any]) -> Any:
    return RespostaRoteirizada(chamadas=[chamada(id_, nome, entrada)])
