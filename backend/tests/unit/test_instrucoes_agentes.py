"""Instrucoes dos agentes (skills, agentes e `CLAUDE.md`) no fluxo com prova (spec 074, EQ-569).

Os textos sao lidos de verdade: comando que nao existe mais, script citado que sumiu ou modelo de
corpo de PR que o CI recusa quebram aqui, e nao no meio de uma tarefa.
"""

from __future__ import annotations

import importlib.util
import re
import sys
import textwrap
from pathlib import Path
from types import ModuleType

import pytest

RAIZ = Path(__file__).resolve().parents[3]

SKILLS_E_AGENTES = sorted(
    str(p.relative_to(RAIZ))
    for pasta in (".claude/skills", ".claude/agents")
    for p in (RAIZ / pasta).rglob("*.md")
)
INSTRUCOES = [*SKILLS_E_AGENTES, "CLAUDE.md"]

EXECUTAR = ".claude/skills/executar/SKILL.md"

_MERGE_PUBLICA = re.compile(
    r"publica sozinh|deploy autom[áa]tico|\bmerge\b[^.;\n]{0,80}?(?<!não )\bpublica\b",
    re.IGNORECASE,
)
_SCRIPT = re.compile(
    r"(?<![\w./-])((?:backend/)?scripts/[\w-]+\.py|\.claude/hooks/[\w-]+\.py|infra/[\w./-]+\.sh)"
)
_MODULO = re.compile(r"python3? -m ([a-z_][\w.]*\w)")


def _ler(caminho: str) -> str:
    return (RAIZ / caminho).read_text(encoding="utf-8")


def _sem_marcacao(texto: str) -> str:
    return texto.replace("*", "").replace("`", "")


def test_as_instrucoes_foram_encontradas() -> None:
    assert EXECUTAR in SKILLS_E_AGENTES
    assert ".claude/agents/operario.md" in SKILLS_E_AGENTES


# --- nada desatualizado -------------------------------------------------------------------------


@pytest.mark.parametrize("arquivo", INSTRUCOES)
def test_nao_cita_o_eval_antigo(arquivo: str) -> None:
    assert "evals.roteiro" not in _ler(arquivo)


@pytest.mark.parametrize("arquivo", INSTRUCOES)
def test_nao_manda_editar_o_corpo_com_gh_pr_edit(arquivo: str) -> None:
    """PR #512, 2026-12-21: com o `gh` 2.72 o `gh pr edit` falha e nao edita o PR."""
    assert "gh pr edit <n>" not in _ler(arquivo)


@pytest.mark.parametrize("arquivo", INSTRUCOES)
def test_nao_diz_que_o_merge_publica(arquivo: str) -> None:
    achado = _MERGE_PUBLICA.search(_sem_marcacao(_ler(arquivo)))
    assert achado is None, achado and achado.group(0)


@pytest.mark.parametrize(
    "frase",
    [
        "O merge na main publica sozinho",
        "O deploy automático do merge (com o OK do dono) é o fluxo normal",
        "depois do merge o CD publica a versão",
    ],
)
def test_o_detector_pega_o_texto_antigo(frase: str) -> None:
    assert _MERGE_PUBLICA.search(frase)


@pytest.mark.parametrize("arquivo", INSTRUCOES)
def test_scripts_citados_existem(arquivo: str) -> None:
    texto = _ler(arquivo)
    faltam = [
        script
        for script in sorted(set(_SCRIPT.findall(texto)))
        if not ((RAIZ / script).is_file() or (RAIZ / "backend" / script).is_file())
    ]
    for modulo in sorted(set(_MODULO.findall(texto))):
        caminho = RAIZ / "backend" / Path(*modulo.split("."))
        if not (caminho.with_suffix(".py").is_file() or (caminho / "__main__.py").is_file()):
            faltam.append(modulo)
    assert faltam == []


# --- o modelo de corpo de PR da /executar -------------------------------------------------------


def _carregar_prova_pr() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "prova_pr_das_instrucoes", RAIZ / "backend" / "scripts" / "prova_pr.py"
    )
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


prova = _carregar_prova_pr()

TUDO = prova.Exigencias(tabela=True, conversa=True, tela=True)
TESTE = "backend/tests/unit/test_instrucoes_agentes.py::test_modelo_de_pr_passa_na_prova"
TESTE_CONVERSA = (
    "backend/tests/unit/application/agente/test_conversa_2026_12_14.py"
    "::test_conversa_ponta_a_ponta_caso_2026_12_14"
)
PRINT = "![tela](https://github.com/dono/repo/blob/evidencias/074/tela.png?raw=true)"

MARCA_TESTE = "<arquivo>::<teste>"
MARCA_CONVERSA = "<arquivo>::<teste de conversa>"
MARCA_PRINT = "<markdown do evidencias.py>"


def _modelo_de_pr() -> str:
    blocos = re.findall(r"^([ \t]*)```markdown\n(.*?)^\1```", _ler(EXECUTAR), re.M | re.S)
    modelos = [textwrap.dedent(corpo) for _, corpo in blocos if "## Prova" in corpo]
    assert len(modelos) == 1, "a /executar tem um modelo de corpo de PR com ## Prova"
    return modelos[0]


def test_modelo_de_pr_passa_na_prova() -> None:
    modelo = _modelo_de_pr()
    for marca in (MARCA_TESTE, MARCA_CONVERSA, MARCA_PRINT):
        assert marca in modelo
    preenchido = (
        modelo.replace(MARCA_TESTE, TESTE)
        .replace(MARCA_CONVERSA, TESTE_CONVERSA)
        .replace(MARCA_PRINT, PRINT)
    )
    assert prova.problemas(preenchido, TUDO, RAIZ) == []


def test_modelo_de_pr_aceita_nao_se_aplica() -> None:
    preenchido = (
        _modelo_de_pr()
        .replace(MARCA_TESTE, TESTE)
        .replace(f"`{MARCA_CONVERSA}`", "não se aplica: só renomeia")
        .replace(MARCA_PRINT, "não se aplica: nada muda na tela")
    )
    assert prova.problemas(preenchido, TUDO, RAIZ) == []


def test_modelo_de_pr_sem_preencher_nao_passa() -> None:
    achados = "\n".join(prova.problemas(_modelo_de_pr(), TUDO, RAIZ))
    for trecho in ("Tabela de prova", "Conversa", "prova de tela"):
        assert trecho in achados


# --- o fluxo novo -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arquivo", "trechos"),
    [
        (".claude/skills/nova-task/SKILL.md", ["marcador `conversa`"]),
        (".claude/skills/nova-task/templates/issue.md", ["`conversa`", "evals.passo --modo fake"]),
        (".claude/skills/nova-task/templates/tech-spec.md", ["conversa"]),
        (".claude/agents/operario.md", ["pytest.mark.conversa", "evals.passo --modo fake"]),
        (
            EXECUTAR,
            [
                "evals.passo --modo fake",
                "backend/scripts/evidencias.py",
                "backend/scripts/retro.py registrar",
                "backend/scripts/retro.py tarefa",
                "docs(retro)",
                "pos-revisao",
                "gh pr merge <número> --rebase --delete-branch",
            ],
        ),
        (".claude/skills/revisar/SKILL.md", ["## Prova", "não se aplica"]),
        (".claude/agents/revisor.md", ["## Prova", "não se aplica"]),
        (
            "CLAUDE.md",
            [
                ".claude/hooks/travas.py",
                "prova.yml",
                "bypassPermissions",
                "scripts/prova_pr.py",
                "scripts/evidencias.py",
                "scripts/retro.py",
            ],
        ),
    ],
)
def test_instrucao_cita_o_fluxo_com_prova(arquivo: str, trechos: list[str]) -> None:
    texto = _ler(arquivo)
    assert [t for t in trechos if t not in texto] == []


def test_prints_saem_antes_de_abrir_o_pr() -> None:
    texto = _ler(EXECUTAR)
    assert texto.index("backend/scripts/evidencias.py") < texto.index("gh pr create")
