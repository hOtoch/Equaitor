"""Chamada repetida no turno nao roda de novo (spec 071, EQ-548).

Caso real de 2026-12-21 (turno 9, fala "256 tbm"): a IA chamou `registrar_usado` com os mesmos
dados (iPhone 13, 256GB, tem_troca true, o resto nulo) quatro vezes seguidas, todas com o mesmo
resultado: 6 chamadas ao LLM e o turno custou o dobro. Mesma ferramenta, mesma entrada e estado
igual ao de depois da execucao anterior: nao executa, devolve `status: repetida`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.ferramentas._comum import _Saida
from app.application.agente.turno import ContextoTurno, ResumoRodada
from app.application.agente.turno.rastro import montar_dados
from app.application.llm import ResultadoFerramenta

from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

USADO_REPETIDO = {
    "modelo": "iPhone 13",
    "capacidade": "256GB",
    "tem_troca": True,
    "tela_danificada": None,
    "traseira_danificada": None,
    "carcaca_marcada": None,
    "bateria_pct": None,
    "camera_ok": None,
}


class _Observador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.resumos.append(resumo)


class _CatalogoDeTeste(CatalogoFerramentas):
    """Ferramentas falsas que contam quantas vezes foram de fato executadas."""

    def __init__(self) -> None:
        super().__init__()
        self.execucoes: list[str] = []
        self._falhou_uma_vez = False
        self._handlers["consulta"] = self._consulta
        self._handlers["muda_ficha"] = self._muda_ficha
        self._handlers["falha_uma_vez"] = self._falha_uma_vez

    async def _consulta(
        self, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
    ) -> _Saida:
        self.execucoes.append("consulta")
        return _Saida({"status": "ok", "preco": "4830"}, estado)

    async def _muda_ficha(
        self, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
    ) -> _Saida:
        self.execucoes.append("muda_ficha")
        return _Saida({"status": "registrado"}, replace(estado, estoque_consultado=True))

    async def _falha_uma_vez(
        self, entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
    ) -> _Saida:
        self.execucoes.append("falha_uma_vez")
        if not self._falhou_uma_vez:
            self._falhou_uma_vez = True
            raise ErroFerramenta("Falta um dado.")
        return _Saida({"status": "ok"}, estado)


def _chama(*chamadas: tuple[str, str, dict[str, Any]]) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada(i, n, e) for i, n, e in chamadas])


async def _cenario(
    roteiro: list[RespostaRoteirizada], catalogo: CatalogoFerramentas | None = None
) -> tuple[Cenario, _Observador]:
    obs = _Observador()
    base = ganchos_sem_troca_presumida()
    c = await criar_cenario(roteiro, catalogo=catalogo, ganchos=replace(base, observador=obs))
    return c, obs


def _resultados(c: Cenario) -> list[dict[str, Any]]:
    """Todos os resultados de ferramenta enviados a IA no turno, na ordem."""
    ultima = c.llm.chamadas[-1].mensagens
    saida: list[dict[str, Any]] = []
    for m in ultima:
        if m.papel == "user" and any(isinstance(b, ResultadoFerramenta) for b in m.blocos):
            saida.extend(resultados_json(m))
    return saida


async def test_caso_2026_12_21_registrar_usado_quatro_vezes_executa_uma() -> None:
    chamadas_iguais = [_chama((f"t{i}", "registrar_usado", USADO_REPETIDO)) for i in range(1, 5)]
    c, obs = await _cenario([*chamadas_iguais, texto("Anotei! Qual a bateria?")])
    await c.turno("256 tbm, tenho um iPhone 13 pra dar na troca")

    (resumo,) = obs.resumos
    assert [f["nome"] for f in resumo.ferramentas] == ["registrar_usado"] * 4
    assert [bool(f.get("repetida")) for f in resumo.ferramentas] == [False, True, True, True]
    for f in resumo.ferramentas[1:]:
        assert f["erro"] is False
        assert f["saida"]["status"] == "repetida"
    # o resultado repetido vai a IA com a mensagem e o objetivo do turno
    resultados = _resultados(c)
    assert [r.get("status") for r in resultados[1:]] == ["repetida"] * 3
    assert "Não chame de novo" in resultados[1]["mensagem"]
    assert "objetivo" in resultados[1]
    # o rastro leva `repetida` so nas tres ultimas
    dados = montar_dados(resumo)
    assert [f.get("repetida", False) for f in dados["ferramentas"]] == [False, True, True, True]
    # sem evento de erro de ferramenta
    assert "ferramenta_erro" not in c.tipos_de_evento()


async def test_so_executa_uma_vez_e_conta_as_execucoes() -> None:
    catalogo = _CatalogoDeTeste()
    c, _ = await _cenario(
        [
            _chama(("t1", "consulta", {"modelo": "iPhone 16"})),
            _chama(("t2", "consulta", {"modelo": "iPhone 16"})),
            _chama(("t3", "consulta", {"modelo": "iPhone 15"})),  # entrada diferente: executa
            texto("Pronto."),
        ],
        catalogo,
    )
    await c.turno("quanto e o 16?")

    assert catalogo.execucoes == ["consulta", "consulta"]


async def test_ordem_das_chaves_da_entrada_nao_importa() -> None:
    catalogo = _CatalogoDeTeste()
    c, obs = await _cenario(
        [
            _chama(("t1", "consulta", {"a": 1, "b": 2})),
            _chama(("t2", "consulta", {"b": 2, "a": 1})),
            texto("Pronto."),
        ],
        catalogo,
    )
    await c.turno("oi")

    assert catalogo.execucoes == ["consulta"]
    assert obs.resumos[0].ferramentas[1]["repetida"] is True


async def test_estado_mudou_entre_as_duas_executa_de_novo() -> None:
    """consulta -> registro (muda a ficha) -> a mesma consulta: a 2a consulta executa."""
    catalogo = _CatalogoDeTeste()
    c, obs = await _cenario(
        [
            _chama(("t1", "consulta", {"modelo": "iPhone 16"})),
            _chama(("t2", "muda_ficha", {})),
            _chama(("t3", "consulta", {"modelo": "iPhone 16"})),
            _chama(("t4", "consulta", {"modelo": "iPhone 16"})),  # esta sim e repetida
            texto("Pronto."),
        ],
        catalogo,
    )
    await c.turno("quanto e o 16?")

    assert catalogo.execucoes == ["consulta", "muda_ficha", "consulta"]
    assert [bool(f.get("repetida")) for f in obs.resumos[0].ferramentas] == [
        False,
        False,
        False,
        True,
    ]


async def test_primeira_com_erro_a_segunda_igual_executa() -> None:
    catalogo = _CatalogoDeTeste()
    c, obs = await _cenario(
        [
            _chama(("t1", "falha_uma_vez", {"x": 1})),
            _chama(("t2", "falha_uma_vez", {"x": 1})),
            _chama(("t3", "falha_uma_vez", {"x": 1})),  # a 2a deu certo: esta e repetida
            texto("Pronto."),
        ],
        catalogo,
    )
    await c.turno("oi")

    assert catalogo.execucoes == ["falha_uma_vez", "falha_uma_vez"]
    fs = obs.resumos[0].ferramentas
    assert [f["erro"] for f in fs] == [True, False, False]
    assert [bool(f.get("repetida")) for f in fs] == [False, False, True]


async def test_vale_para_qualquer_ferramenta_e_so_dentro_do_turno() -> None:
    catalogo = _CatalogoDeTeste()
    c, _ = await _cenario(
        [
            _chama(("t1", "consulta", {"modelo": "iPhone 16"})),
            texto("Custa 4830."),
            _chama(("t2", "consulta", {"modelo": "iPhone 16"})),  # outro turno: executa
            texto("Continua 4830."),
        ],
        catalogo,
    )
    await c.turno("quanto e o 16?")
    await c.turno("e o 16 ainda?")

    assert catalogo.execucoes == ["consulta", "consulta"]
