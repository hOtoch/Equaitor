"""`registrar_usado` so grava a parte do usado que o cliente disse (spec 071, T2).

Caso real de 2026-12-21 (turno 10): a troca (iPhone 13 256GB) ja estava registrada e a ultima
resposta da IA perguntou a cor do aparelho desejado. O cliente escreveu "já disse preto"; a IA
chamou `registrar_usado` com `tela_danificada: false` e respondeu "a tela está sem danos". O
cliente nunca falou da tela. Aqui o codigo grava so a parte que o cliente citou, respondeu (a IA
perguntou dela) ou deu como "sem nada" (tela, traseira e carcaca; a bateria nunca).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.domain.ficha import UsadoInformado

from .apoio_ferramentas import Ambiente, criar_ambiente

PERGUNTA_COR = (
    "Entendi, o iPhone 13 também é de 256GB. Pra seguir com o iPhone 17, qual cor você prefere: "
    "preto ou Mist Blue?"
)
BASE = {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "256GB"}


def _estado(ultima: str | None = None) -> EstadoAtendimento:
    base = EstadoAtendimento()
    ficha = base.ficha.com(tem_troca=True).com_usado(modelo=None)
    return replace(base, ficha=ficha, ultima_resposta_ia=ultima, troca_perguntada=True)


def _fala(amb: Ambiente, fala: str | None) -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, fala_do_cliente=fala))


async def _rodar(
    fala: str | None, entrada: dict[str, Any], ultima: str | None = None
) -> tuple[Any, UsadoInformado]:
    amb = _fala(await criar_ambiente(), fala)
    r = await amb.rodar("registrar_usado", entrada, _estado(ultima))
    assert not r.erro, r.conteudo
    return r, r.estado.ficha.usado


async def test_tela_inventada_nao_grava() -> None:
    r, usado = await _rodar(
        "já disse preto", {**BASE, "tela_danificada": False}, ultima=PERGUNTA_COR
    )
    assert usado.tela_danificada is None
    assert usado.modelo is not None and usado.capacidade is not None  # o resto grava
    assert r.conteudo["status"] == "ok"
    assert r.conteudo["nao_registrado"] == ["tela"]
    assert r.conteudo["mensagem"] == (
        "O cliente não falou de tela: isso não foi gravado. Não diga nada sobre essas partes: "
        "perguntar delas é do objetivo do turno."
    )


async def test_bateria_citada_grava() -> None:
    r, usado = await _rodar("a bateria tá 87%", {**BASE, "bateria_pct": 87})
    assert usado.bateria_pct == 87
    assert "nao_registrado" not in r.conteudo


async def test_resposta_a_pergunta_da_tela_grava() -> None:
    r, usado = await _rodar(
        "não", {**BASE, "tela_danificada": False}, ultima="Beleza. A tela tem algum trinco?"
    )
    assert usado.tela_danificada is False
    assert "nao_registrado" not in r.conteudo


async def test_so_a_frase_com_interrogacao_conta_como_pergunta() -> None:
    """A tela citada numa afirmacao da IA nao e pergunta dela."""
    r, usado = await _rodar(
        "não",
        {**BASE, "tela_danificada": False},
        ultima="Anotei a tela do seu 13. Qual cor você prefere?",
    )
    assert usado.tela_danificada is None
    assert r.conteudo["nao_registrado"] == ["tela"]


async def test_perfeito_vale_para_tres_partes_e_nao_bateria() -> None:
    r, usado = await _rodar(
        "meu 13 tá perfeito, sem nada",
        {
            **BASE,
            "tela_danificada": False,
            "traseira_danificada": False,
            "carcaca_marcada": False,
            "bateria_pct": 100,
        },
    )
    assert usado.tela_danificada is False
    assert usado.traseira_danificada is False
    assert usado.carcaca_marcada is False
    assert usado.bateria_pct is None
    assert r.conteudo["nao_registrado"] == ["bateria"]


async def test_perfeito_nao_prova_dano() -> None:
    """ "Sem nada" so vale para "sem danos" (False): tela danificada precisa ser dita."""
    r, usado = await _rodar("tá perfeito", {**BASE, "tela_danificada": True})
    assert usado.tela_danificada is None
    assert r.conteudo["nao_registrado"] == ["tela"]


async def test_tela_trincada_depois_da_pergunta_grava_danificada() -> None:
    r, usado = await _rodar(
        "tá trincada", {**BASE, "tela_danificada": True}, ultima="A tela tem algum trinco?"
    )
    assert usado.tela_danificada is True
    assert "nao_registrado" not in r.conteudo


async def test_negacao_nao_vale_como_sem_avarias() -> None:
    r, usado = await _rodar("não tá perfeito", {**BASE, "tela_danificada": False})
    assert usado.tela_danificada is None
    assert r.conteudo["nao_registrado"] == ["tela"]


async def test_sem_fala_grava_como_antes() -> None:
    r, usado = await _rodar(
        None, {**BASE, "tela_danificada": False, "bateria_pct": 90, "camera_ok": True}
    )
    assert usado.tela_danificada is False
    assert usado.bateria_pct == 90
    assert usado.camera_ok is True
    assert "nao_registrado" not in r.conteudo


async def test_varias_partes_sem_prova_listadas_na_mensagem() -> None:
    r, usado = await _rodar(
        "já disse preto",
        {**BASE, "tela_danificada": False, "camera_ok": True, "peca_trocada": False},
    )
    assert usado.camera_ok is None and usado.peca_trocada is None
    assert r.conteudo["nao_registrado"] == ["tela", "camera", "peca"]
    assert "tela, camera, peca" in r.conteudo["mensagem"]


async def test_outros_defeitos_e_modelo_ficam_como_estao() -> None:
    r, usado = await _rodar("já disse preto", {**BASE, "outros_defeitos": ["Face ID"]})
    assert usado.outros_defeitos == ("Face ID",)
    assert usado.modelo is not None
    assert "nao_registrado" not in r.conteudo


async def _rodar_com_ficha(
    fala: str, entrada: dict[str, Any], ultima: str | None = None, **usado: Any
) -> tuple[Any, UsadoInformado]:
    amb = _fala(await criar_ambiente(), fala)
    base = _estado(ultima)
    estado = replace(base, ficha=base.ficha.com_usado(**usado))
    r = await amb.rodar("registrar_usado", entrada, estado)
    assert not r.erro, r.conteudo
    return r, r.estado.ficha.usado


async def test_parte_igual_a_ficha_nao_entra_em_nao_registrado() -> None:
    """Revisao do PR 509 (spec 071): a ficha ja tinha `tela_danificada=False`, a IA perguntou da
    bateria, o cliente disse "a bateria tá 85%" e a IA reenviou a tela com o mesmo valor. O
    resultado dizia "o cliente nao falou de tela", contradizendo a ficha. Parte sem prova e igual
    ao que ja esta na ficha sai em silencio."""
    r, usado = await _rodar_com_ficha(
        "a bateria tá 85%",
        {**BASE, "tela_danificada": False, "bateria_pct": 85},
        ultima="E a bateria, quantos por cento está?",
        tela_danificada=False,
    )
    assert usado.bateria_pct == 85
    assert usado.tela_danificada is False
    assert "nao_registrado" not in r.conteudo
    assert "mensagem" not in r.conteudo


async def test_parte_diferente_da_ficha_sem_prova_nao_grava() -> None:
    r, usado = await _rodar_com_ficha(
        "já disse preto", {**BASE, "tela_danificada": True}, tela_danificada=False
    )
    assert usado.tela_danificada is False
    assert r.conteudo["nao_registrado"] == ["tela"]
