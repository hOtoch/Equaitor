"""Marcador `conversa`: o teste marcado precisa de 2 ou mais turnos (spec 074, EQ-566).

Roda um pytest interno com a fixture de `tests/conftest.py` e o orquestrador de verdade
(FakeLLM, tudo em memoria).
"""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[2]

CABECALHO = """\
import pytest

from tests.unit.application.agente.apoio_processar import criar_cenario, texto
"""


@pytest.fixture
def projeto(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> pytest.Pytester:
    monkeypatch.setenv("PYTHONPATH", str(BACKEND_DIR))
    monkeypatch.setenv("PYTHONIOENCODING", "utf-8")
    pytester.makeini("[pytest]\nasyncio_mode = auto\nmarkers =\n    conversa: conversa\n")
    pytester.makeconftest("from tests.conftest import _conversa_com_dois_turnos  # noqa: F401\n")
    return pytester


def _rodar(projeto: pytest.Pytester, corpo: str) -> pytest.RunResult:
    projeto.makepyfile(test_marcado=CABECALHO + corpo)
    return projeto.runpytest_subprocess("-p", "no:cacheprovider")


def _turnos(n: int, *, marcado: bool = True) -> str:
    marca = "@pytest.mark.conversa\n" if marcado else ""
    respostas = ", ".join('texto("Oi!")' for _ in range(n))
    falas = "".join(f'    await c.turno("oi {i}")\n' for i in range(n))
    return f"\n\n{marca}async def test_c():\n    c = await criar_cenario([{respostas}])\n{falas}"


def test_marcado_com_um_turno_falha(projeto: pytest.Pytester) -> None:
    resultado = _rodar(projeto, _turnos(1))
    assert resultado.ret != 0
    resultado.stdout.fnmatch_lines(["*conversa*2*turnos*1*"])


def test_marcado_em_funcao_isolada_falha(projeto: pytest.Pytester) -> None:
    resultado = _rodar(projeto, "\n\n@pytest.mark.conversa\ndef test_c():\n    assert 1 + 1 == 2\n")
    assert resultado.ret != 0
    resultado.stdout.fnmatch_lines(["*conversa*2*turnos*0*"])


def test_marcado_com_dois_turnos_passa(projeto: pytest.Pytester) -> None:
    resultado = _rodar(projeto, _turnos(2))
    assert resultado.ret == 0, resultado.stdout.str()
    resultado.assert_outcomes(passed=1)


def test_sem_marca_um_turno_passa(projeto: pytest.Pytester) -> None:
    resultado = _rodar(projeto, _turnos(1, marcado=False))
    assert resultado.ret == 0, resultado.stdout.str()
    resultado.assert_outcomes(passed=1)


def test_a_contagem_nao_vaza_de_um_teste_para_o_outro(projeto: pytest.Pytester) -> None:
    um = _turnos(1).replace("test_c", "test_um")
    dois = _turnos(1).replace("test_c", "test_outro")
    resultado = _rodar(projeto, um + dois)
    resultado.assert_outcomes(passed=2, errors=2)


def test_marcador_registrado_no_pyproject() -> None:
    dados = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    marcas = dados["tool"]["pytest"]["ini_options"]["markers"]
    assert any(m.startswith("conversa:") for m in marcas)
