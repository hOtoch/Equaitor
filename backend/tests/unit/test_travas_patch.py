"""A aprovacao vale enquanto o codigo do PR nao muda (`travas.py`, spec 074).

Git de verdade numa pasta temporaria, sem remoto e sem rede.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_CAMINHO = Path(__file__).resolve().parents[3] / ".claude" / "hooks" / "travas.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("travas_patch", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


t = _carregar()

CODIGO = "def preco(x):\n    if x:\n        x = x + 1\n        x = x * 2\n    return x\n"


class Repo:
    def __init__(self, pasta: Path) -> None:
        self.pasta = pasta
        self.git("init", "--quiet", "--initial-branch=main")
        self.gravar("app/preco.py", "def preco(x):\n    return x\n")
        self.gravar("app/outro.py", "A = 1\n")
        self.commit("base")
        self.git("checkout", "--quiet", "-b", "pr")
        self.gravar("app/preco.py", CODIGO)
        self.revisado = self.commit("feature")

    def git(self, *args: str) -> str:
        proc = subprocess.run(
            ["git", *args], cwd=self.pasta, capture_output=True, text=True, check=True
        )
        return proc.stdout.strip()

    def gravar(self, caminho: str, texto: str | bytes) -> None:
        destino = self.pasta / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(texto.encode() if isinstance(texto, str) else texto)

    def commit(self, mensagem: str) -> str:
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", mensagem)
        return self.git("rev-parse", "HEAD")

    def avancar_main(self) -> None:
        self.git("checkout", "--quiet", "main")
        self.gravar("app/outro.py", "A = 2\n")
        self.commit("main andou")
        self.git("checkout", "--quiet", "pr")

    def mesmo(self, revisado: str | None = None, cwd: Path | None = None) -> bool | None:
        head = self.git("rev-parse", "HEAD")
        return t.mesmo_codigo(cwd or self.pasta, "main", revisado or self.revisado, head)


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Repo:
    for chave, valor in {
        "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Teste",
        "GIT_AUTHOR_EMAIL": "teste@exemplo.test",
        "GIT_COMMITTER_NAME": "Teste",
        "GIT_COMMITTER_EMAIL": "teste@exemplo.test",
    }.items():
        monkeypatch.setenv(chave, valor)
    return Repo(tmp_path)


@pytest.mark.parametrize(
    "arquivo",
    ["docs/apps/preco.md", "CLAUDE.md", "context.md", ".claude/agent-memory/doc-sync/x.md"],
)
def test_commit_so_de_documentacao_mantem_a_aprovacao(repo: Repo, arquivo: str) -> None:
    repo.gravar(arquivo, "texto\n")
    repo.commit("docs")
    assert repo.mesmo() is True


def test_documentacao_e_ignorada_mesmo_de_dentro_de_uma_subpasta(repo: Repo) -> None:
    repo.gravar("docs/x.md", "texto\n")
    repo.commit("docs")
    assert repo.mesmo(cwd=repo.pasta / "app") is True


def test_rebase_sem_mudar_o_codigo_mantem_a_aprovacao(repo: Repo) -> None:
    repo.avancar_main()
    repo.git("rebase", "--quiet", "main")
    assert repo.git("rev-parse", "HEAD") != repo.revisado
    assert repo.mesmo() is True


@pytest.mark.parametrize(
    ("arquivo", "texto"),
    [
        ("app/preco.py", CODIGO + "\nB = 2\n"),
        ("app/novo.py", "B = 2\n"),
        ("app/vazio.py", ""),
        (".claude/hooks/travas.py", "x = 1\n"),
        ("backend/app/docs/x.py", "x = 1\n"),
        ("app/logo.png", b"\x89PNG\x00\x01"),
    ],
)
def test_codigo_alterado_derruba_a_aprovacao(repo: Repo, arquivo: str, texto: str | bytes) -> None:
    repo.gravar(arquivo, texto)
    repo.commit("depois da aprovacao")
    assert repo.mesmo() is False


def test_mudar_so_a_indentacao_derruba_a_aprovacao(repo: Repo) -> None:
    repo.gravar("app/preco.py", CODIGO.replace("        x = x * 2", "    x = x * 2"))
    repo.commit("dedent")
    assert repo.mesmo() is False


def test_binario_alterado_depois_da_aprovacao(repo: Repo) -> None:
    repo.gravar("app/logo.png", b"\x89PNG\x00\x01")
    revisado = repo.commit("imagem")
    repo.gravar("app/logo.png", b"\x89PNG\x00\x02")
    repo.commit("outra imagem")
    assert repo.mesmo(revisado) is False


def test_rebase_que_muda_o_codigo_derruba_a_aprovacao(repo: Repo) -> None:
    repo.avancar_main()
    repo.git("rebase", "--quiet", "main")
    repo.gravar("app/preco.py", CODIGO + "\nB = 2\n")
    repo.git("add", "-A")
    repo.git("commit", "--quiet", "--amend", "--no-edit")
    assert repo.mesmo() is False


def test_commit_revisado_que_nao_existe(repo: Repo) -> None:
    assert repo.mesmo("f" * 40) is None
