"""Turno inteiro com o objetivo do turno (spec 052, T2).

Caso real de 2026-12-17: a busca no estoque mandou "terminar com uma pergunta" e o gancho do nome
mandou perguntar o nome; a IA juntou as duas ("Como posso te chamar e quer conferir esse
modelo?"). Agora UM objetivo (`domain/proximo_passo.decidir`) e o unico pedido de pergunta que a
IA recebe: no estado do turno e no retorno de cada ferramenta. O verificador so pede a reescrita;
nada e colado nem cortado, e o evento `objetivo_nao_cumprido` conta o que sobrou.

Os ganchos aqui nao incluem o `registro` (o gancho do nome e da tarefa T3): o objetivo `NOME`
e decidido e marcado pelo turno.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas, ResultadoFerramenta
from app.application.agente.turno import (
    ContextoTurno,
    ResultadoEntrada,
    ResumoRodada,
)
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.proximo_passo import Candidato, Passo

from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

PRIMEIRA_FALA = "Oi, boa tarde, tem o iPhone 17 Pro?"
DUAS_EMENDADAS = "Temos o 17 Pro. Como posso te chamar e quer conferir esse modelo?"
SO_FATOS = "Temos o iPhone 17 Pro de 256 GB."
COM_NOME = "Temos o iPhone 17 Pro de 256 GB. Como posso te chamar?"


class _Observador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.resumos.append(resumo)


def _ganchos(*, reescrita: bool = True, observador: Any = None, antes: tuple[Any, ...] = ()) -> Any:
    base = ganchos_sem_troca_presumida(reescrita=reescrita)
    sem_registro = tuple(g for g in base.antes if g.__module__.rsplit(".", 1)[-1] != "registro")
    return replace(base, antes=(*sem_registro, *antes), observador=observador or base.observador)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _estados_do_turno(c: Cenario, chamada_n: int = 0) -> list[str]:
    msgs = c.llm.chamadas[chamada_n].mensagens
    return [_texto(m) for m in msgs if m.papel == "system" and "ESTADO DO ATENDIMENTO" in _texto(m)]


# --- o estado do turno ---


async def test_o_estado_tem_um_unico_bloco_de_objetivo_e_nenhuma_proxima_pergunta() -> None:
    c = await criar_cenario([texto(COM_NOME)], ganchos=_ganchos())
    await c.turno(PRIMEIRA_FALA)

    (estado,) = _estados_do_turno(c)
    assert estado.count("OBJETIVO DO TURNO") == 1
    assert "PRÓXIMA PERGUNTA" not in estado
    # nome desconhecido e nunca perguntado (sem o gancho `abertura`): o objetivo e o nome
    assert "saber como chamar o cliente" in estado
    assert '"Como posso te chamar?"' in estado


async def test_nome_conhecido_o_objetivo_vem_da_ficha() -> None:
    c = await criar_cenario([texto("Qual aparelho você procura?")], ganchos=_ganchos())
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, nome_cliente="Marina"))
    await c.turno("oi")

    (msg,) = _estados_do_turno(c)
    assert "Qual aparelho está procurando?" in msg
    assert "OBJETIVO DO TURNO" in msg and "PRÓXIMA PERGUNTA" not in msg


# --- o retorno das ferramentas ---


class _CatalogoComPasso(CatalogoFerramentas):
    """Ferramenta falsa que sabe o proximo passo (spec 052) e ainda devolve a `proxima_pergunta`
    antiga, que o turno tira do que vai ao LLM."""

    def __init__(self, passo: Candidato | None) -> None:
        self._passo = passo

    async def executar(  # type: ignore[override]
        self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
    ) -> ResultadoFerramenta:
        return ResultadoFerramenta(
            {"status": "nao_tem", "proxima_pergunta": "Qual cor prefere?"},
            replace(estado, nome_cliente="Marina"),
            passo=self._passo,
        )


async def test_ferramenta_com_passo_devolve_o_objetivo_recalculado() -> None:
    equivalente = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})]),
            texto("A loja não tem esse. Quer conferir o iPhone 17 Pro?"),
        ],
        catalogo=_CatalogoComPasso(equivalente),
        ganchos=_ganchos(),
    )
    await c.turno(PRIMEIRA_FALA)

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["status"] == "nao_tem"
    assert "proxima_pergunta" not in resultado  # uma fonte so
    # a ferramenta gravou o nome: o objetivo recalculado e o do passo dela
    assert "oferecer o modelo equivalente" in resultado["objetivo"]
    assert "Quer conferir o iPhone 17 Pro?" in resultado["objetivo"]


async def test_ferramenta_sem_passo_traz_o_objetivo_da_ficha() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})]),
            texto("Qual aparelho você procura?"),
        ],
        catalogo=_CatalogoComPasso(None),
        ganchos=_ganchos(),
    )
    await c.turno(PRIMEIRA_FALA)

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["objetivo"].startswith("OBJETIVO DO TURNO")
    assert "Qual aparelho está procurando?" in resultado["objetivo"]


async def test_vale_o_ultimo_candidato_do_turno() -> None:
    primeiro = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
    segundo = Candidato(Passo.ACEITA_COR, "estoque", {"cor": "Azul"})

    class _Dois(_CatalogoComPasso):
        def __init__(self) -> None:
            self._n = 0

        async def executar(  # type: ignore[override]
            self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
        ) -> ResultadoFerramenta:
            self._n += 1
            self._passo = primeiro if self._n == 1 else segundo
            return await super().executar(nome, entrada, estado, ctx)

    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})]),
            RespostaRoteirizada(chamadas=[chamada("t2", "consultar_estoque", {"cor": "Azul"})]),
            texto("Aceita a cor Azul?"),
        ],
        catalogo=_Dois(),
        ganchos=_ganchos(),
    )
    await c.turno(PRIMEIRA_FALA)

    (r1,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    (r2,) = resultados_json(c.llm.chamadas[2].mensagens[-1])
    assert "Quer conferir o iPhone 17 Pro?" in r1["objetivo"]
    assert "Aceita a cor Azul?" in r2["objetivo"]


# --- o candidato dos ganchos `antes` ---


async def test_candidato_do_gancho_antes_vira_o_objetivo_do_estado() -> None:
    async def gancho(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        return ResultadoEntrada(
            estado=estado, candidatos=(Candidato(Passo.VALOR_CONCORRENTE, "teste"),)
        )

    c = await criar_cenario(
        [texto("Qual valor você viu na outra loja?")], ganchos=_ganchos(antes=(gancho,))
    )
    await c.turno("o vizinho faz mais barato")

    (estado,) = _estados_do_turno(c)
    assert "o concorrente cobra" in estado  # a excecao do PRD: o nome espera


# --- a verificacao: reescreve, nunca cola nem corta ---


async def test_sem_pergunta_pede_a_reescrita_e_se_falhar_nada_e_colado() -> None:
    c = await criar_cenario([texto(SO_FATOS), texto(SO_FATOS)], ganchos=_ganchos())
    await c.turno(PRIMEIRA_FALA)

    assert len(c.llm.chamadas) == 2
    nota = _texto(c.llm.chamadas[1].mensagens[-1])
    assert 'sobre isto: "Como posso te chamar?"' in nota
    assert ("reescrita_pedida", {"faltas": ["objetivo"]}) in _eventos(c)
    assert c.canal.textos == [SO_FATOS]  # nada colado
    assert ("objetivo_nao_cumprido", {"falta": "sem_pergunta"}) in _eventos(c)
    assert "pergunta_acrescentada" not in [t for t, _ in _eventos(c)]


async def test_sem_pergunta_reescrita_certa_nao_grava_o_evento() -> None:
    c = await criar_cenario([texto(SO_FATOS), texto(COM_NOME)], ganchos=_ganchos())
    await c.turno(PRIMEIRA_FALA)

    assert c.canal.textos == [COM_NOME]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_duas_perguntas_emendadas_pedem_reescrita_e_se_falhar_nada_e_cortado() -> None:
    c = await criar_cenario([texto(DUAS_EMENDADAS), texto(DUAS_EMENDADAS)], ganchos=_ganchos())
    await c.turno(PRIMEIRA_FALA)

    assert len(c.llm.chamadas) == 2
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)
    assert c.canal.textos == [DUAS_EMENDADAS]  # inteira
    assert ("objetivo_nao_cumprido", {"falta": "duas_perguntas"}) in _eventos(c)
    assert "saida_corrigida" not in [t for t, _ in _eventos(c)]


async def test_pergunta_onde_o_objetivo_proibe_pede_reescrita_e_grava_o_evento() -> None:
    async def gancho(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        from app.domain.proximo_passo import MotivoSemPergunta

        cand = Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA)
        return ResultadoEntrada(estado=estado, candidatos=(cand,))

    com_pergunta = "Faço um desconto a menos. Fechamos assim?"
    c = await criar_cenario(
        [texto(com_pergunta), texto(com_pergunta)], ganchos=_ganchos(antes=(gancho,))
    )
    await c.turno("se nao der desconto eu vou embora")

    nota = _texto(c.llm.chamadas[1].mensagens[-1])
    assert "nenhuma pergunta" in nota
    assert c.canal.textos == [com_pergunta]
    assert ("objetivo_nao_cumprido", {"falta": "pergunta_proibida"}) in _eventos(c)


async def test_mensagem_pronta_de_ferramenta_nao_e_conferida() -> None:
    pronta = "Fechado! Resumo do seu pedido: iPhone 17 Pro 256GB. Posso confirmar?"

    class _Fechamento(CatalogoFerramentas):
        async def executar(  # type: ignore[override]
            self, nome: str, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: Any
        ) -> ResultadoFerramenta:
            return ResultadoFerramenta({"mensagem_ao_cliente": pronta}, estado)

    c = await criar_cenario(
        [RespostaRoteirizada(chamadas=[chamada("t1", "fechar_acordo", {})]), texto("ok")],
        catalogo=_Fechamento(),
        ganchos=_ganchos(),
    )
    await c.turno("fechado")

    assert c.canal.textos == [pronta]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


# --- o nome perguntado ---


async def test_objetivo_nome_marca_nome_perguntado_depois_da_rodada() -> None:
    c = await criar_cenario([texto(COM_NOME)], ganchos=_ganchos())
    antes = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert antes.nome_perguntado is False

    await c.turno(PRIMEIRA_FALA)

    depois = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert depois.nome_perguntado is True


async def test_nome_perguntado_nao_vira_objetivo_de_novo() -> None:
    c = await criar_cenario(
        [texto(COM_NOME), texto("Qual aparelho você procura?")], ganchos=_ganchos()
    )
    await c.turno(PRIMEIRA_FALA)
    await c.turno("Marina")

    estados = [_estados_do_turno(c, n)[-1] for n in (0, 1)]
    assert "como chamar o cliente" in estados[0] or "o nome" in estados[0]
    assert "o nome" not in estados[1] and "Como posso te chamar?" not in estados[1]


async def test_resposta_descartada_nao_marca_o_nome_como_perguntado() -> None:
    caixa: dict[str, Cenario] = {}

    def chega_mensagem(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("e aceita pix?")
        return RespostaRoteirizada(texto=COM_NOME)

    c = await criar_cenario([chega_mensagem], ganchos=_ganchos())
    caixa["c"] = c
    await c.turno(PRIMEIRA_FALA)

    assert c.canal.textos == []  # descartada: o cliente nao viu a pergunta
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).nome_perguntado is False


# --- o rastro ---


async def test_o_rastro_grava_o_objetivo_do_turno() -> None:
    obs = _Observador()
    c = await criar_cenario([texto(COM_NOME)], ganchos=_ganchos(observador=obs))
    await c.turno(PRIMEIRA_FALA)

    (resumo,) = obs.resumos
    (payload,) = [p for t, p in resumo.eventos if t == "objetivo_do_turno"]
    assert payload["passo"] == "nome" and payload["origem"] == "nome"
    assert payload["modo"] == "normal"  # spec 056: so ha o modo normal
    # so no rastro: a tabela de eventos nao ganha uma linha por turno
    assert "objetivo_do_turno" not in [t for t, _ in _eventos(c)]


async def test_o_rastro_do_passo_vindo_da_ferramenta_cita_a_origem() -> None:
    equivalente = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
    obs = _Observador()
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})]),
            texto("A loja não tem esse. Quer conferir o iPhone 17 Pro?"),
        ],
        catalogo=_CatalogoComPasso(equivalente),
        ganchos=_ganchos(observador=obs),
    )
    await c.turno(PRIMEIRA_FALA)

    (payload,) = [p for t, p in obs.resumos[0].eventos if t == "objetivo_do_turno"]
    assert payload["passo"] == "oferecer_equivalente" and payload["origem"] == "estoque"


# --- o uso antes do orcamento (spec 063, EQ-490) ---


async def test_so_a_marca_pergunta_o_uso_e_o_orcamento_volta_no_turno_seguinte() -> None:
    """Apontamento do dono (2026-12-18): "um iPhone" (so a marca) ouvia o orcamento; agora o uso
    vem antes, o orcamento fica adiado e volta quando o uso ja foi perguntado."""
    so_marca = Candidato(Passo.ORCAMENTO, "so_marca")
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", {})]),
            texto("Pra que você vai usar mais, fotos, jogos ou trabalho?"),
            RespostaRoteirizada(chamadas=[chamada("t2", "consultar_estoque", {})]),
            texto("Pra trabalho eu te ajudo. Qual valor você pretende investir?"),
        ],
        catalogo=_CatalogoComPasso(so_marca),
        ganchos=_ganchos(),
    )
    await c.turno("quero um iphone")

    (r1,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert "saber para que o cliente vai usar" in r1["objetivo"]
    depois = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert depois.uso_perguntado is True
    assert depois.passo_adiado is not None and depois.passo_adiado["passo"] == "orcamento"

    await c.turno("trabalho")

    (r2,) = resultados_json(c.llm.chamadas[3].mensagens[-1])
    assert "saber quanto o cliente pretende investir" in r2["objetivo"]
    final = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert final.passo_adiado is None
