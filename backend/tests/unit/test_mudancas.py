"""Decisor de mudancas do CI/CD (`scripts/mudancas.py`, spec 012).

O script usa so a biblioteca padrao (roda antes do `uv sync`); aqui ele e carregado por caminho.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_CAMINHO = Path(__file__).resolve().parents[2] / "scripts" / "mudancas.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("mudancas", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


m = _carregar()
TODOS = set(m.JOBS)


# --- jobs do CI ---------------------------------------------------------------------------------


def test_so_frontend_roda_so_o_painel() -> None:
    assert m.jobs_ci(["frontend/src/app/page.tsx", "frontend/package.json"]) == {"frontend"}


def test_cada_pasta_liga_o_seu_job() -> None:
    assert m.jobs_ci(["backend/app/main.py"]) == {"backend"}
    assert m.jobs_ci(["services/erp-mock/app/main.py"]) == {"erp-mock"}
    assert m.jobs_ci([".env.example"]) == {"infra"}
    assert m.jobs_ci(["infra/docker-compose.yml"]) == {"infra"}


@pytest.mark.parametrize(
    ("arquivo", "jobs"),
    [
        # testados por tests/unit/test_receber_deploy.py (receptor = comando forçado do CD)
        ("infra/prod/receber-deploy.sh", {"backend", "infra"}),
        ("infra/prod/deploy-remoto.sh", {"backend", "infra"}),
        # testados por test_backup_sh, test_restaurar_sh, test_cloudflare_ips_sh e test_caddyfile
        ("infra/prod/backup.sh", {"backend", "infra"}),
        ("infra/prod/restaurar.sh", {"backend", "infra"}),
        ("infra/prod/cloudflare-ips.sh", {"backend", "infra"}),
        ("infra/prod/Caddyfile", {"backend", "infra"}),
        ("infra/prod/atendimento-backup.timer", {"backend", "infra"}),
        # testado por tests/unit/test_workflow_cd.py
        (".github/workflows/cd.yml", {"backend", "infra"}),
        # lido por tests/unit/test_openapi.py
        ("frontend/src/lib/api/openapi.json", {"backend", "frontend"}),
        # lido por tests/unit/domain/test_parser_sku.py
        ("services/erp-mock/app/dados/produtos.json", {"backend", "erp-mock"}),
    ],
)
def test_arquivo_fora_do_backend_testado_pelo_backend_liga_o_backend(
    arquivo: str, jobs: set[str]
) -> None:
    """Revisão do PR #266 (2026-12-06): um PR só no receptor ou no cd.yml ficava verde sem rodar
    os testes deles, e o CD instalaria o receptor novo na VPS."""
    assert m.jobs_ci([arquivo]) == jobs


@pytest.mark.parametrize(
    ("arquivo", "jobs"),
    [
        (".claude/hooks/travas.py", {"backend"}),
        (".claude/settings.json", {"backend"}),
        (".github/workflows/prova.yml", {"backend", "infra"}),
    ],
)
def test_arquivo_do_fluxo_testado_pelo_backend_liga_o_backend(arquivo: str, jobs: set[str]) -> None:
    """Spec 074: as travas e a conferencia da prova tem testes no backend."""
    assert m.jobs_ci([arquivo]) == jobs
    assert m.implantavel([arquivo]) is False


def test_retro_liga_o_backend_mesmo_sendo_md() -> None:
    """Spec 074: um teste do backend le o `docs/retro.md` de verdade."""
    assert m.jobs_ci(["docs/retro.md"]) == {"backend"}
    assert m.jobs_ci(["docs/retro.md", "docs/index.md"]) == {"backend"}
    assert m.implantavel(["docs/retro.md"]) is False
    assert m.conversa_mudou(["docs/retro.md"]) is False


@pytest.mark.parametrize(
    "arquivo",
    [
        "CLAUDE.md",
        ".claude/agents/operario.md",
        ".claude/skills/executar/SKILL.md",
        ".claude/skills/nova-task/templates/issue.md",
    ],
)
def test_instrucoes_dos_agentes_ligam_o_backend(arquivo: str) -> None:
    """Spec 074: o `test_instrucoes_agentes.py` le estes `.md`; so eles mudando, tem de rodar."""
    assert m.jobs_ci([arquivo]) == {"backend"}
    assert m.jobs_ci([arquivo, "docs/index.md"]) == {"backend"}
    assert m.implantavel([arquivo]) is False
    assert m.conversa_mudou([arquivo]) is False


@pytest.mark.parametrize(
    "arquivo",
    [".claude/agent-memory/doc-sync-onboarding/MEMORY.md", "backend/CLAUDE.md"],
)
def test_outro_md_do_fluxo_nao_liga_job(arquivo: str) -> None:
    assert m.jobs_ci([arquivo]) == set()


def test_varias_pastas_somam_jobs() -> None:
    assert m.jobs_ci(["frontend/a.ts", "backend/app/x.py"]) == {"frontend", "backend"}


def test_so_docs_nao_roda_job() -> None:
    arquivos = ["docs/apps/agente.md", "docs/specs/012-ci-enxuto-cd/prd.md", "context.md"]
    assert m.jobs_ci(arquivos) == set()
    assert m.implantavel(arquivos) is False


def test_readme_em_qualquer_pasta_nao_roda_job_nem_implanta() -> None:
    arquivos = ["README.md", "backend/README.md", "frontend/README.md", "infra/k6/README.md"]
    assert m.jobs_ci(arquivos) == set()
    assert m.implantavel(arquivos) is False


def test_md_dentro_do_app_nao_e_documentacao() -> None:
    """O prompt do agente e um .md em `backend/app/`: muda o comportamento e precisa de deploy."""
    prompt = ["backend/app/application/agente/templates/sistema_base.md"]
    assert m.jobs_ci(prompt) == {"backend"}
    assert m.implantavel(prompt) is True
    assert m.conversa_mudou(prompt) is True


def test_ci_yml_ou_o_proprio_script_roda_tudo() -> None:
    assert m.jobs_ci([".github/workflows/ci.yml"]) == TODOS
    assert m.jobs_ci(["backend/scripts/mudancas.py"]) == TODOS
    assert m.jobs_ci(["docs/x.md", ".github/workflows/ci.yml"]) == TODOS


def test_base_desconhecida_roda_tudo() -> None:
    assert m.jobs_ci(None) == TODOS
    assert m.implantavel(None) is True
    assert m.conversa_mudou(None) is True


def test_lista_vazia_nao_roda_nada() -> None:
    assert m.jobs_ci([]) == set()
    assert m.implantavel([]) is False
    assert m.conversa_mudou([]) is False


# --- implantavel --------------------------------------------------------------------------------


def test_implantavel_se_algum_arquivo_for_codigo() -> None:
    assert m.implantavel(["docs/x.md", "frontend/src/a.ts"]) is True


def test_so_docs_claude_e_github_nao_implantam() -> None:
    assert (
        m.implantavel(["docs/a.md", ".claude/agents/revisor.md", ".github/workflows/ci.yml"])
        is False
    )
    assert m.implantavel([".claude/skills/executar/SKILL.md", "docs/db.md"]) is False


def test_infra_de_deploy_implanta() -> None:
    assert m.implantavel(["infra/prod/receber-deploy.sh"]) is True


# --- a conversa da IA ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "caminho",
    [
        "backend/app/application/agente/prompt.py",
        "backend/app/application/agente/templates/sistema_base.md",
        "backend/app/application/agente/ferramentas/ficha.py",
        "backend/app/application/perfil_atendimento/testador.py",
        "backend/app/application/llm.py",
        "backend/app/adapters/outbound/llm/anthropic.py",
        "backend/app/domain/avaliacao.py",
        "backend/evals/roteiro.py",
        "backend/uv.lock",
        "backend/pyproject.toml",
    ],
)
def test_conversa_mudou_sim(caminho: str) -> None:
    assert m.conversa_mudou([caminho]) is True


@pytest.mark.parametrize(
    "caminho",
    [
        "frontend/src/app/page.tsx",
        "infra/prod/deploy-remoto.sh",
        "backend/app/application/importacao/planilha.py",
        "backend/app/application/metricas/consulta.py",
        "backend/app/adapters/inbound/http/auth.py",
        "backend/app/adapters/inbound/http/routers/estoque.py",
        "backend/scripts/mudancas.py",
        "docs/apps/agente.md",
        ".github/workflows/ci.yml",
    ],
)
def test_conversa_mudou_nao(caminho: str) -> None:
    assert m.conversa_mudou([caminho]) is False


def test_conversa_mudou_basta_um_arquivo() -> None:
    assert m.conversa_mudou(["frontend/a.ts", "backend/app/domain/preco.py"]) is True


# --- decisao do CD ------------------------------------------------------------------------------

AUTO = m.ModoRoteiro.AUTOMATICO


def test_cd_so_docs_nao_implanta() -> None:
    d = m.decidir_cd(["docs/a.md", "CLAUDE.md"], AUTO, manual=False)
    assert d.implantar is False
    assert d.roteiro is False
    assert d.motivo


def test_cd_manual_implanta_mesmo_so_docs() -> None:
    d = m.decidir_cd(["docs/a.md"], AUTO, manual=True)
    assert d.implantar is True
    assert d.roteiro is False


def test_cd_so_painel_implanta_sem_roteiro() -> None:
    d = m.decidir_cd(["frontend/src/a.tsx"], AUTO, manual=False)
    assert (d.implantar, d.roteiro) == (True, False)
    assert "conversa" in d.motivo.lower()


def test_cd_conversa_mudou_roda_roteiro() -> None:
    d = m.decidir_cd(["backend/app/domain/preco.py", "frontend/a.tsx"], AUTO, manual=False)
    assert (d.implantar, d.roteiro) == (True, True)


def test_cd_publicado_desconhecido_roda_roteiro() -> None:
    d = m.decidir_cd(None, AUTO, manual=False)
    assert (d.implantar, d.roteiro) == (True, True)


def test_cd_forcar_e_pular() -> None:
    painel = ["frontend/src/a.tsx"]
    conversa = ["backend/app/domain/preco.py"]
    assert m.decidir_cd(painel, m.ModoRoteiro.FORCAR, manual=False).roteiro is True
    assert m.decidir_cd(conversa, m.ModoRoteiro.PULAR, manual=False).roteiro is False
    assert m.decidir_cd(None, m.ModoRoteiro.PULAR, manual=True).roteiro is False
    assert m.decidir_cd(painel, m.ModoRoteiro.FORCAR, manual=True).roteiro is True


def test_cd_forcar_sem_nada_implantavel_nao_implanta() -> None:
    d = m.decidir_cd(["docs/a.md"], m.ModoRoteiro.FORCAR, manual=False)
    assert (d.implantar, d.roteiro) == (False, False)


# --- CLI, num repositorio git temporario --------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    ).stdout.strip()


def _commit(repo: Path, arquivos: dict[str, str]) -> str:
    for nome, conteudo in arquivos.items():
        destino = repo / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo)
    _git(repo, "add", "-A")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "x")
    return _git(repo, "rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    _git(r, "init", "-q")
    return r


def _rodar(repo: Path, *args: str, saida: Path | None = None) -> subprocess.CompletedProcess[str]:
    import os

    env = {k: v for k, v in os.environ.items() if k != "GITHUB_OUTPUT"}
    if saida is not None:
        env["GITHUB_OUTPUT"] = str(saida)
    return subprocess.run(
        [sys.executable, str(_CAMINHO), *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )


def _ler(texto: str) -> dict[str, str]:
    return dict(linha.split("=", 1) for linha in texto.splitlines() if "=" in linha)


def test_cli_ci_le_o_diff_do_git(repo: Path) -> None:
    base = _commit(repo, {"README.md": "a", "frontend/a.ts": "1", "backend/app/x.py": "1"})
    head = _commit(repo, {"frontend/a.ts": "2"})
    saida = _ler(_rodar(repo, "ci", "--base", base, "--head", head).stdout)
    assert saida == {
        "backend": "false",
        "frontend": "true",
        "erp-mock": "false",
        "infra": "false",
    }


def test_cli_escreve_no_github_output_quando_existe(repo: Path, tmp_path: Path) -> None:
    base = _commit(repo, {"frontend/a.ts": "1"})
    head = _commit(repo, {"backend/app/x.py": "1"})
    arquivo = tmp_path / "out.txt"
    arquivo.write_text("anterior=1\n")
    proc = _rodar(repo, "ci", "--base", base, "--head", head, saida=arquivo)
    assert proc.stdout == ""
    escrito = _ler(arquivo.read_text())
    assert escrito["anterior"] == "1"
    assert escrito["backend"] == "true"
    assert escrito["frontend"] == "false"


def test_cli_base_inexistente_vira_tudo(repo: Path) -> None:
    head = _commit(repo, {"docs/a.md": "x"})
    for base in ("", "0" * 40, "f" * 40, "nao-e-sha"):
        saida = _ler(_rodar(repo, "ci", "--base", base, "--head", head).stdout)
        assert set(saida.values()) == {"true"}, base
        assert set(saida) == TODOS

    cd = _ler(
        _rodar(repo, "cd", "--publicado", "", "--novo", head, "--roteiro", "automatico").stdout
    )
    assert cd["implantar"] == "true"
    assert cd["roteiro"] == "true"
    assert cd["motivo"]


def test_cli_cd_so_docs_nao_implanta(repo: Path) -> None:
    publicado = _commit(repo, {"backend/app/x.py": "1"})
    novo = _commit(repo, {"docs/a.md": "x"})
    saida = _ler(
        _rodar(
            repo, "cd", "--publicado", publicado, "--novo", novo, "--roteiro", "automatico"
        ).stdout
    )
    assert (saida["implantar"], saida["roteiro"]) == ("false", "false")


def test_cli_cd_manual_e_forcar(repo: Path) -> None:
    publicado = _commit(repo, {"backend/app/x.py": "1"})
    novo = _commit(repo, {"docs/a.md": "x"})
    saida = _ler(
        _rodar(
            repo, "cd", "--publicado", publicado, "--novo", novo, "--roteiro", "forcar", "--manual"
        ).stdout
    )
    assert (saida["implantar"], saida["roteiro"]) == ("true", "true")


def test_cli_cd_conversa_mudou_roda_roteiro(repo: Path) -> None:
    publicado = _commit(repo, {"frontend/a.ts": "1"})
    novo = _commit(repo, {"backend/app/domain/preco.py": "x"})
    saida = _ler(
        _rodar(
            repo, "cd", "--publicado", publicado, "--novo", novo, "--roteiro", "automatico"
        ).stdout
    )
    assert (saida["implantar"], saida["roteiro"]) == ("true", "true")
