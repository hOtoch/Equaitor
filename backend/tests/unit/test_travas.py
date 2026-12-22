"""Travas do Claude Code (`.claude/hooks/travas.py`, spec 074): CD, eval pago e merge.

Os comandos perigosos sao so texto entregue ao script: nada e executado. A consulta ao GitHub e
falsa e nenhum teste usa rede. O script usa so a biblioteca padrao e e carregado por caminho.
"""

from __future__ import annotations

import importlib.util
import io
import json
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_RAIZ = Path(__file__).resolve().parents[3]
_CAMINHO = _RAIZ / ".claude" / "hooks" / "travas.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("travas", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


t = _carregar()

CWD = Path("/repo")
VERDES = (("Backend", "pass"), ("Frontend", "skipping"))


def _situacao(**mudancas: object):
    campos: dict[str, object] = {
        "veredito": "APROVADO",
        "commit_revisado": "a" * 40,
        "head": "a" * 40,
        "checks": VERDES,
        "mesmo_codigo": True,
    }
    return t.SituacaoPR(**(campos | mudancas))


class ConsultaFalsa:
    def __init__(self, situacao=None, workflow: str = "CI", erro: Exception | None = None):
        self._situacao = situacao or _situacao()
        self._workflow = workflow
        self._erro = erro
        self.prs: list[tuple[str | None, Path]] = []
        self.execucoes: list[tuple[str, bool]] = []

    def situacao(self, pr: str | None, cwd: Path):
        self.prs.append((pr, cwd))
        if self._erro:
            raise self._erro
        return self._situacao

    def workflow_da_execucao(self, execucao: str, cwd: Path, job: bool = False) -> str:
        self.execucoes.append((execucao, job))
        if self._erro:
            raise self._erro
        return self._workflow


class ConsultaProibida:
    """Comando comum nunca chega na rede."""

    def situacao(self, pr, cwd):
        raise AssertionError("consultou o GitHub sem precisar")

    def workflow_da_execucao(self, execucao, cwd, job=False):
        raise AssertionError("consultou o GitHub sem precisar")


# --- CD -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "comando",
    [
        "gh workflow run cd.yml",
        "gh workflow run CD",
        'gh workflow run "CD" --ref main',
        "gh workflow run --ref main cd.yml -f roteiro=pular",
        "gh workflow run cd-teste",
        "gh workflow run .github/workflows/cd.yml",
        "gh workflow run",
        "gh workflow run 123456",
        'gh workflow run "$WORKFLOW"',
        "gh -R dono/repo workflow run cd.yml",
        "/usr/bin/gh workflow run cd.yml",
        "cd backend && gh workflow run cd.yml",
        "true || GH_TOKEN=x gh workflow run cd.yml 2>&1 | tail -3",
        "echo ok\ngh workflow run cd.yml",
        "ls # um comentario\ngh workflow run cd.yml",
        "cat <<EOF > x.md\ntexto\nEOF\ngh workflow run cd.yml",
        "gh workflow \\\n  run cd.yml",
        'bash -c "gh workflow run cd.yml"',
        "bash -lc 'cd backend; gh workflow run cd.yml'",
        "eval 'gh workflow run cd.yml'",
        "echo $(gh workflow run cd.yml)",
        'echo "saida: $(gh workflow run cd.yml)"',
        "URL=`gh workflow run cd.yml`",
        "if true; then gh workflow run cd.yml; fi",
        "nohup timeout 30 gh workflow run cd.yml > /tmp/x &",
        "timeout -s KILL 30 gh workflow run cd.yml",
        "timeout --signal=KILL -k 5 30 gh workflow run cd.yml",
        "env -u X gh workflow run cd.yml",
        "sudo -u root gh workflow run cd.yml",
        "nice -n 10 gh workflow run cd.yml",
        "stdbuf -oL gh workflow run cd.yml",
        "echo cd.yml | xargs -I {} gh workflow run cd.yml",
        "gh api repos/dono/repo/actions/workflows/cd.yml/dispatches -f ref=main",
        "gh api --method POST /repos/dono/repo/dispatches -f event_type=x",
    ],
)
def test_cd_bloqueado(comando: str) -> None:
    decisao = t.decidir(comando, CWD, ConsultaProibida())
    assert decisao.acao is t.Acao.BLOQUEAR
    assert "botão" in decisao.motivo


@pytest.mark.parametrize(
    ("comando", "execucao", "job"),
    [
        ("gh run rerun 111", "111", False),
        ("gh run rerun 111 --failed", "111", False),
        ("gh run rerun --debug 111", "111", False),
        ("gh run rerun --job 222", "222", True),
    ],
)
def test_rerun_do_cd_bloqueado(comando: str, execucao: str, job: bool) -> None:
    consulta = ConsultaFalsa(workflow="CD")
    decisao = t.decidir(comando, CWD, consulta)
    assert decisao.acao is t.Acao.BLOQUEAR
    assert consulta.execucoes == [(execucao, job)]


def test_rerun_do_ci_liberado() -> None:
    assert t.decidir("gh run rerun 111", CWD, ConsultaFalsa(workflow="CI")).acao is t.Acao.LIBERAR


def test_rerun_sem_numero_bloqueado() -> None:
    assert t.decidir("gh run rerun", CWD, ConsultaProibida()).acao is t.Acao.BLOQUEAR


# --- eval pago ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "comando",
    [
        "uv run python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo --saida out",
        "cd backend && python3 -m evals.passo --confirmo-custo --modo=real",
        "uv run python -m evals.passo --modo real --confirmo",
        'uv run python -m evals.passo --modo "$MODO" --confirmo-custo',
        "uv run -m evals.passo --modo real --confirmo-custo",
        "cd backend && uv run python scripts/conversar.py",
        "python backend/scripts/conversar.py",
        "uv run --env-file ../.env scripts/conversar.py",
        "timeout 60 uv run python -u scripts/conversar.py",
        "uv --directory backend run python -m evals.passo --modo real --confirmo-custo",
        "uv --project backend run python -m evals.passo --modo real --confirmo-custo",
        "uv --directory=/abs/backend -q run python scripts/conversar.py",
        "uv run --directory backend --no-group dev python scripts/conversar.py",
        "uv run --index-strategy first-index python scripts/conversar.py",
        "timeout -s KILL 60 uv --directory backend run python scripts/conversar.py",
        "poetry -C backend run python scripts/conversar.py",
        "printf 'oi\\n' | uv run python scripts/conversar.py",
        "bash -c 'uv run python scripts/conversar.py'",
    ],
)
def test_eval_real_pede_clique(comando: str) -> None:
    decisao = t.decidir(comando, CWD, ConsultaProibida())
    assert decisao.acao is t.Acao.PEDIR
    assert "pag" in decisao.motivo


# --- comando comum ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "comando",
    [
        "git status -sb",
        'git commit -m "fix: gh pr merge sem aprovação"',
        "git commit -m \"$(cat <<'EOF'\ngh pr merge --admin\ngh workflow run cd.yml\nEOF\n)\"",
        "cat <<'EOF' > x.md\ngh pr merge 5\nuv run python scripts/conversar.py\nEOF",
        'grep -rn "gh pr merge" .claude',
        "grep -rn 'gh workflow run cd.yml' docs",
        "echo 'a; gh pr merge 5'",
        "ls # gh pr merge 5",
        'grep x <<< "gh pr merge"',
        "echo $((1 << 2))\nls",
        "gh pr view 5 --json reviews",
        "gh pr checks 5 --watch",
        "gh pr create --title 'gh pr merge' --body 'gh workflow run cd.yml'",
        "gh workflow list",
        "gh workflow view cd.yml",
        "gh run list --workflow cd.yml",
        "gh workflow run ci.yml",
        "gh api repos/dono/repo/pulls/5/merge",
        "gh api repos/dono/repo/issues -f title='dispatches'",
        "gh pr merge --help",
        "gh pr merge 5 --disable-auto",
        "uv run python -m evals.passo --modo fake",
        "uv run python -m evals.passo --modo real --teto-us 1.00",
        "uv run python -m evals.passo --confirmo-custo",
        "uv run python scripts/conversar.py --fake",
        "uv --directory backend run python scripts/conversar.py --fake",
        "uv --directory backend run ruff check scripts/conversar.py",
        "uv --directory backend sync",
        "uv --version",
        "timeout -s KILL 30 gh pr view 5",
        "cat backend/scripts/conversar.py",
        "uv run ruff check scripts/conversar.py",
        "uv run pytest tests/unit/test_script_conversar.py",
        "echo 'aspas sem fechar",
        "",
    ],
)
def test_comando_comum_liberado(comando: str) -> None:
    decisao = t.decidir(comando, CWD, ConsultaProibida())
    assert decisao == t.Decisao(t.Acao.LIBERAR)


# --- merge --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("mudancas", "trecho"),
    [
        ({"veredito": None, "commit_revisado": None}, "VEREDITO"),
        ({"veredito": "REPROVADO"}, "REPROVADO"),
        ({"mesmo_codigo": False}, "nova rodada"),
        ({"mesmo_codigo": None}, "commit revisado"),
        ({"checks": (("Backend", "pending"),)}, "Backend"),
        ({"checks": (("Backend", "pass"), ("Frontend", "fail"))}, "Frontend"),
        ({"checks": (("Backend", "cancel"),)}, "Backend"),
        ({"checks": ()}, "nenhum check"),
    ],
)
def test_merge_bloqueado(mudancas: dict[str, object], trecho: str) -> None:
    consulta = ConsultaFalsa(_situacao(**mudancas))
    decisao = t.decidir("gh pr merge 5 --rebase --delete-branch", CWD, consulta)
    assert decisao.acao is t.Acao.BLOQUEAR
    assert trecho in decisao.motivo


@pytest.mark.parametrize(
    "comando",
    [
        "gh pr merge 5 --auto --rebase",
        "gh pr merge 5 --admin",
        "gh pr merge --admin=true 5",
        "gh api -X PUT repos/dono/repo/pulls/5/merge",
        "gh api --method=PUT /repos/dono/repo/pulls/5/merge",
        "gh api repos/dono/repo/pulls/5/merge -XPUT",
        "gh api repos/dono/repo/merges -f base=main -f head=x",
        "gh api graphql -f query='mutation { mergePullRequest(input: {}) { x } }'",
        "gh api graphql -f query='mutation { enablePullRequestAutoMerge(input: {}) { x } }'",
        "git push && gh pr merge 5 --rebase",
    ],
)
def test_merge_por_atalho_bloqueado(comando: str) -> None:
    assert t.decidir(comando, CWD, ConsultaFalsa()).acao is t.Acao.BLOQUEAR


def test_merge_aprovado_pede_clique() -> None:
    consulta = ConsultaFalsa()
    decisao = t.decidir("gh pr merge 511 --rebase --delete-branch", CWD, consulta)
    assert decisao.acao is t.Acao.PEDIR
    assert consulta.prs == [("511", CWD)]


def test_check_pulado_conta_como_verde() -> None:
    consulta = ConsultaFalsa(_situacao(checks=(("Frontend", "skipping"),)))
    assert t.decidir("gh pr merge 5", CWD, consulta).acao is t.Acao.PEDIR


@pytest.mark.parametrize(
    ("comando", "pr", "cwd"),
    [
        ("gh pr merge", None, CWD),
        ("gh pr merge --rebase -d", None, CWD),
        ("gh pr merge -b 'texto 7' 5", "5", CWD),
        ("gh pr merge --subject=x -rd 5", "5", CWD),
        ("gh pr merge 5 > /tmp/saida.txt 2>&1", "5", CWD),
        ("gh pr merge task/074-x --rebase", "task/074-x", CWD),
        ("gh pr merge -R dono/repo 5", "https://github.com/dono/repo/pull/5", CWD),
        ("cd /outro/wt && gh pr merge", None, Path("/outro/wt")),
        ("cd .worktrees/eq-1; gh pr merge", None, CWD / ".worktrees/eq-1"),
    ],
)
def test_merge_usa_o_pr_e_a_pasta_do_comando(comando: str, pr: str | None, cwd: Path) -> None:
    consulta = ConsultaFalsa()
    assert t.decidir(comando, CWD, consulta).acao is t.Acao.PEDIR
    assert consulta.prs == [(pr, cwd)]


def test_merge_em_outro_repositorio_sem_numero_bloqueado() -> None:
    consulta = ConsultaFalsa()
    assert t.decidir("gh pr merge -R dono/repo", CWD, consulta).acao is t.Acao.BLOQUEAR


def test_bloqueio_vence_pedido_de_clique() -> None:
    comando = "uv run python scripts/conversar.py; gh workflow run cd.yml"
    assert t.decidir(comando, CWD, ConsultaProibida()).acao is t.Acao.BLOQUEAR


# --- ferramentas e saida do hook ----------------------------------------------------------------


def _rodar_main(entrada: object, consulta=None) -> tuple[int, str, str]:
    saida, erro = io.StringIO(), io.StringIO()
    texto = entrada if isinstance(entrada, str) else json.dumps(entrada)
    codigo = t.main(io.StringIO(texto), saida, erro, consulta or ConsultaProibida())
    return codigo, saida.getvalue(), erro.getvalue()


def _entrada(comando: str, ferramenta: str = "Bash", **extra: object) -> dict[str, object]:
    return {
        "hook_event_name": "PreToolUse",
        "tool_name": ferramenta,
        "tool_input": {"command": comando, **extra},
        "cwd": str(CWD),
    }


def _decisao(saida: str) -> str:
    dados = json.loads(saida)["hookSpecificOutput"]
    assert dados["hookEventName"] == "PreToolUse"
    assert dados["permissionDecisionReason"]
    return dados["permissionDecision"]


def test_comando_comum_sai_calado() -> None:
    assert _rodar_main(_entrada("git status")) == (0, "", "")


@pytest.mark.parametrize("ferramenta", ["Bash", "Monitor", "mcp__terminal__run_in_terminal"])
def test_bloqueio_vira_deny_em_toda_ferramenta_de_comando(ferramenta: str) -> None:
    codigo, saida, _ = _rodar_main(_entrada("gh workflow run cd.yml", ferramenta))
    assert codigo == 0
    assert _decisao(saida) == "deny"


def test_eval_real_vira_ask() -> None:
    _, saida, _ = _rodar_main(_entrada("uv run python scripts/conversar.py"))
    assert _decisao(saida) == "ask"


def test_terminal_do_app_usa_a_pasta_do_pedido() -> None:
    consulta = ConsultaFalsa()
    entrada = _entrada("gh pr merge", "mcp__terminal__run_in_terminal", cwd="/outro/wt")
    _rodar_main(entrada, consulta)
    assert consulta.prs == [(None, Path("/outro/wt"))]


@pytest.mark.parametrize("ligar", [True, False])
def test_auto_merge_do_app_bloqueado(ligar: bool) -> None:
    entrada = {
        "tool_name": "mcp__ccd_pr__set_auto_merge",
        "tool_input": {"enabled": ligar, "url": "https://github.com/d/r/pull/5"},
        "cwd": str(CWD),
    }
    codigo, saida, _ = _rodar_main(entrada)
    assert codigo == 0
    assert _decisao(saida) == "deny"


@pytest.mark.parametrize(
    "entrada",
    [
        {"tool_name": "Read", "tool_input": {"file_path": "/x/gh pr merge"}},
        {"tool_name": "Monitor", "tool_input": {"ws": {"url": "wss://x"}}},
        {"tool_name": "Bash", "tool_input": None},
        [],
        "isto nao e json",
    ],
)
def test_entrada_sem_comando_nao_atrapalha(entrada: object) -> None:
    assert _rodar_main(entrada)[:2] == (0, "")


# --- falha fechada ------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "comando",
    ["gh pr merge 5", "gh run rerun 111"],
)
def test_falha_da_consulta_bloqueia(comando: str) -> None:
    consulta = ConsultaFalsa(erro=TimeoutError("GitHub fora do ar"))
    codigo, saida, erro = _rodar_main(_entrada(comando), consulta)
    assert codigo == 2
    assert saida == ""
    assert "não consegui conferir" in erro


@pytest.mark.parametrize(
    ("comando", "codigo"),
    [("gh pr merge 5", 2), ("gh workflow run cd.yml", 2), ("git status", 0)],
)
def test_erro_da_propria_trava_so_bloqueia_comando_perigoso(
    monkeypatch: pytest.MonkeyPatch, comando: str, codigo: int
) -> None:
    def quebrar(*_: object) -> None:
        raise RuntimeError("defeito")

    monkeypatch.setattr(t, "classificar", quebrar)
    assert _rodar_main(_entrada(comando))[0] == codigo


def test_entrada_quebrada_com_comando_perigoso_bloqueia() -> None:
    assert _rodar_main('{"tool_input": {"command": "gh pr merge 5"')[0] == 2


# --- consulta real, com o gh falso --------------------------------------------------------------


class GhFalso:
    def __init__(self, reviews: list[dict[str, object]], checks: str, codigo_checks: int = 0):
        self.pr = {
            "reviews": reviews,
            "headRefOid": "b" * 40,
            "baseRefName": "main",
            "url": "https://github.com/dono/repo/pull/5",
        }
        self.checks = checks
        self.codigo_checks = codigo_checks
        self.chamadas: list[list[str]] = []
        self.limites: list[float] = []

    def __call__(self, args: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        self.chamadas.append(args)
        self.limites.append(kw["timeout"])  # type: ignore[arg-type]
        if args[:3] == ["gh", "pr", "view"]:
            return subprocess.CompletedProcess(args, 0, json.dumps(self.pr), "")
        if args[:3] == ["gh", "pr", "checks"]:
            erro = "" if self.checks else "no checks reported on the 'x' branch"
            return subprocess.CompletedProcess(args, self.codigo_checks, self.checks, erro)
        if args[:3] == ["gh", "run", "view"]:
            return subprocess.CompletedProcess(args, 0, '{"workflowName": "CD"}', "")
        return subprocess.CompletedProcess(args, 0, "", "")


def _review(corpo: str, commit: str, quando: str) -> dict[str, object]:
    return {"body": corpo, "commit": {"oid": commit}, "submittedAt": quando}


def test_consulta_usa_o_ultimo_veredito() -> None:
    gh = GhFalso(
        [
            _review("VEREDITO: REPROVADO\nRodada: 1", "a" * 40, "2026-12-21T10:00:00Z"),
            _review("VEREDITO: APROVADO\nRodada: 2", "b" * 40, "2026-12-21T11:00:00Z"),
            _review("um comentario qualquer", "c" * 40, "2026-12-21T12:00:00Z"),
        ],
        json.dumps([{"name": "Backend", "bucket": "pass"}]),
    )
    situacao = t.ConsultaGitHub(gh).situacao("5", CWD)
    assert situacao.veredito == "APROVADO"
    assert situacao.commit_revisado == situacao.head == "b" * 40
    assert situacao.mesmo_codigo is True
    assert situacao.checks == (("Backend", "pass"),)


def test_consulta_sem_checks_e_sem_veredito() -> None:
    gh = GhFalso([], "", codigo_checks=1)
    situacao = t.ConsultaGitHub(gh).situacao(None, CWD)
    assert (situacao.veredito, situacao.commit_revisado, situacao.checks) == (None, None, ())


def test_consulta_que_falha_levanta_erro() -> None:
    def fora_do_ar(args: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 1, "", "error connecting to api.github.com")

    with pytest.raises(t.ErroNaConsulta, match="api.github.com"):
        t.ConsultaGitHub(fora_do_ar).situacao("5", CWD)


def test_consulta_do_workflow_da_execucao() -> None:
    gh = GhFalso([], "[]")
    assert t.ConsultaGitHub(gh).workflow_da_execucao("222", CWD, job=True) == "CD"
    assert gh.chamadas[0] == ["gh", "run", "view", "--job", "222", "--json", "workflowName"]


def test_consulta_limita_20s_por_chamada_e_45s_no_total() -> None:
    agora = [0.0]
    gh = GhFalso([], "[]")

    def lento(args: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        agora[0] += 18
        return gh(args, **kw)

    consulta = t.ConsultaGitHub(lento, relogio=lambda: agora[0])
    consulta.workflow_da_execucao("1", CWD)
    consulta.workflow_da_execucao("2", CWD)
    consulta.workflow_da_execucao("3", CWD)
    assert gh.limites == [20, 20, 9]
    with pytest.raises(t.ErroNaConsulta):
        consulta.workflow_da_execucao("4", CWD)


# --- o script e o settings.json -----------------------------------------------------------------


def _configuracao() -> dict[str, object]:
    return json.loads((_RAIZ / ".claude" / "settings.json").read_text(encoding="utf-8"))


def test_settings_liga_a_trava_nas_ferramentas_de_comando() -> None:
    (grupo,) = _configuracao()["hooks"]["PreToolUse"]  # type: ignore[index]
    assert grupo["matcher"].split("|") == [
        "Bash",
        "Monitor",
        "mcp__terminal__run_in_terminal",
        "mcp__ccd_pr__set_auto_merge",
    ]
    (hook,) = grupo["hooks"]
    assert hook["type"] == "command"
    assert hook["timeout"] == 60
    assert '"$CLAUDE_PROJECT_DIR/.claude/hooks/travas.py"' in hook["command"]


def _rodar_hook(
    projeto: Path, comando: str, caminho: str | None = None
) -> subprocess.CompletedProcess[str]:
    hook = _configuracao()["hooks"]["PreToolUse"][0]["hooks"][0]["command"]  # type: ignore[index]
    ambiente = os.environ | {"CLAUDE_PROJECT_DIR": str(projeto)}
    if caminho is not None:
        ambiente["PATH"] = caminho
    return subprocess.run(
        ["/bin/sh", "-c", hook],
        input=json.dumps(_entrada(comando) | {"cwd": str(_RAIZ)}),
        capture_output=True,
        text=True,
        env=ambiente,
        check=False,
    )


def test_hook_bloqueia_de_ponta_a_ponta() -> None:
    proc = _rodar_hook(_RAIZ, "gh workflow run cd.yml")
    assert proc.returncode == 0
    assert _decisao(proc.stdout) == "deny"


def test_hook_sem_gh_bloqueia_o_merge(tmp_path: Path) -> None:
    (tmp_path / "python3").symlink_to(sys.executable)
    proc = _rodar_hook(_RAIZ, "gh pr merge 5", caminho=str(tmp_path))
    assert proc.returncode == 2
    assert "não consegui conferir" in proc.stderr


def test_branch_sem_o_script_nao_trava_nada(tmp_path: Path) -> None:
    proc = _rodar_hook(tmp_path, "git status")
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "", "")
