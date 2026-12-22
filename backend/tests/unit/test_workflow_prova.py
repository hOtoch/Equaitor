"""`.github/workflows/prova.yml`: confere a secao "## Prova" do PR (spec 074, EQ-566).

So le o YAML: nada aqui roda o workflow. O PyYAML le a chave `on` como `True` (YAML 1.1).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

WORKFLOWS = Path(__file__).resolve().parents[3] / ".github" / "workflows"
PROVA = WORKFLOWS / "prova.yml"


def _ler(arquivo: Path) -> dict[str, Any]:
    dados = yaml.safe_load(arquivo.read_text(encoding="utf-8"))
    assert isinstance(dados, dict)
    return dados


def _gatilhos(wf: dict[str, Any]) -> Any:
    return wf.get("on", wf.get(True))


@pytest.fixture(scope="module")
def wf() -> dict[str, Any]:
    return _ler(PROVA)


def _job(wf: dict[str, Any]) -> dict[str, Any]:
    assert len(wf["jobs"]) == 1
    return next(iter(wf["jobs"].values()))  # type: ignore[no-any-return]


def _passo_da_prova(wf: dict[str, Any]) -> dict[str, Any]:
    achados = [s for s in _job(wf)["steps"] if "prova_pr.py" in s.get("run", "")]
    assert len(achados) == 1
    return achados[0]  # type: ignore[no-any-return]


def test_roda_no_pr_inclusive_quando_o_texto_e_editado(wf: dict[str, Any]) -> None:
    gatilhos = _gatilhos(wf)
    assert set(gatilhos) == {"pull_request"}
    assert set(gatilhos["pull_request"]["types"]) == {
        "opened",
        "edited",
        "synchronize",
        "reopened",
    }


def test_so_leitura(wf: dict[str, Any]) -> None:
    assert wf["permissions"] == {"contents": "read"}
    assert "permissions" not in _job(wf)


def test_um_job_curto_chamado_prova(wf: dict[str, Any]) -> None:
    job = _job(wf)
    assert job["name"] == "Prova"
    assert job["timeout-minutes"] <= 5


def test_checkout_do_head_do_pr_com_historico(wf: dict[str, Any]) -> None:
    checkout = _job(wf)["steps"][0]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"]["fetch-depth"] == 0
    assert checkout["with"]["ref"] == "${{ github.event.pull_request.head.sha }}"


def test_corpo_entra_por_variavel_de_ambiente_nunca_no_shell(wf: dict[str, Any]) -> None:
    passo = _passo_da_prova(wf)
    assert passo["env"]["CORPO"] == "${{ github.event.pull_request.body }}"
    assert '"$CORPO"' in passo["run"]
    for s in _job(wf)["steps"]:
        assert "${{" not in s.get("run", ""), "nada do evento interpolado no shell"


def test_chama_o_script_com_base_head_e_corpo(wf: dict[str, Any]) -> None:
    passo = _passo_da_prova(wf)
    assert passo["env"]["BASE"] == "${{ github.event.pull_request.base.sha }}"
    assert passo["env"]["HEAD"] == "${{ github.event.pull_request.head.sha }}"
    run = passo["run"]
    assert "python3 backend/scripts/prova_pr.py" in run
    assert '--base "$BASE"' in run and '--head "$HEAD"' in run and "--corpo" in run
    assert "continue-on-error" not in passo and "|| true" not in run


def test_o_ci_continua_so_em_push() -> None:
    gatilhos = _gatilhos(_ler(WORKFLOWS / "ci.yml"))
    assert set(gatilhos) == {"push"}
