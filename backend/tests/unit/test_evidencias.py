"""Publicação dos prints na branch `evidencias` (`scripts/evidencias.py`, spec 074).

O remoto é um repositório nu em pasta temporária. A URL configurada é a de um repositório do
GitHub que não existe, reescrita para a pasta por `url.<pasta>.insteadOf`; `GIT_ALLOW_PROTOCOL`
impede qualquer acesso à rede.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_CAMINHO = Path(__file__).resolve().parents[2] / "scripts" / "evidencias.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("evidencias", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


e = _carregar()

URL = "https://github.com/dono-teste/repo-teste.git"
PNG = b"\x89PNG\r\n\x1a\n" + b"conteudo"
JPG = b"\xff\xd8\xff\xe0" + b"conteudo"
WEBP = b"RIFF\x10\x00\x00\x00WEBPVP8 conteudo"


def _git(pasta: Path, *args: str) -> str:
    saida = subprocess.run(["git", *args], cwd=pasta, check=True, capture_output=True, text=True)
    return saida.stdout.strip()


def _clonar(pasta: Path, remoto: Path) -> Path:
    pasta.mkdir()
    _git(pasta, "init", "-q", "-b", "main")
    _git(pasta, "config", "user.name", "Teste")
    _git(pasta, "config", "user.email", "teste@example.invalid")
    _git(pasta, "config", "commit.gpgsign", "false")
    _git(pasta, "remote", "add", "origin", URL)
    _git(pasta, "config", f"url.{remoto}.insteadOf", URL)
    return pasta


@pytest.fixture(autouse=True)
def _isolar_git(monkeypatch: pytest.MonkeyPatch) -> None:
    for nome in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")


@pytest.fixture
def remoto(tmp_path: Path) -> Path:
    pasta = tmp_path / "remoto.git"
    pasta.mkdir()
    _git(pasta, "init", "-q", "--bare", "-b", "main")
    return pasta


@pytest.fixture
def repo(tmp_path: Path, remoto: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pasta = _clonar(tmp_path / "trabalho", remoto)
    (pasta / "codigo.py").write_text("x = 1\n")
    _git(pasta, "add", "codigo.py")
    _git(pasta, "commit", "-q", "-m", "inicial")
    monkeypatch.chdir(pasta)
    return pasta


def _imagem(pasta: Path, nome: str, conteudo: bytes = PNG) -> Path:
    pasta.mkdir(exist_ok=True)
    caminho = pasta / nome
    caminho.write_bytes(conteudo)
    return caminho


def _no_remoto(remoto: Path) -> list[str]:
    return _git(remoto, "ls-tree", "-r", "--name-only", "evidencias").splitlines()


def _publicar(*imagens: Path, spec: str = "074") -> int:
    return e.main(["--spec", spec, *[str(i) for i in imagens]])


def _estado(repo: Path) -> tuple[str, str, str, str]:
    return (
        _git(repo, "rev-parse", "HEAD"),
        _git(repo, "branch", "--show-current"),
        _git(repo, "status", "--porcelain", "--untracked-files=all"),
        _git(repo, "diff", "--cached"),
    )


def test_publica_na_branch_orfa_e_imprime_o_markdown(
    tmp_path: Path, repo: Path, remoto: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lista = _imagem(tmp_path / "prints", "lista.png")

    assert _publicar(lista) == 0

    assert _no_remoto(remoto) == ["074/lista.png"]
    assert _git(remoto, "rev-list", "--count", "evidencias") == "1"
    assert capsys.readouterr().out == (
        "![lista](https://github.com/dono-teste/repo-teste/blob/evidencias/074/lista.png?raw=true)\n"
    )


def test_segunda_publicacao_preserva_as_imagens_da_primeira(
    tmp_path: Path, repo: Path, remoto: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    prints = tmp_path / "prints"
    assert _publicar(_imagem(prints, "a.png")) == 0

    outro = _clonar(tmp_path / "outro", remoto)
    monkeypatch.chdir(outro)
    assert _publicar(_imagem(prints, "b.jpg", JPG), spec="075") == 0

    assert _no_remoto(remoto) == ["074/a.png", "075/b.jpg"]
    assert _git(remoto, "rev-list", "--count", "evidencias") == "2"


def test_republicar_o_mesmo_print_nao_cria_commit(tmp_path: Path, repo: Path, remoto: Path) -> None:
    imagem = _imagem(tmp_path / "prints", "a.webp", WEBP)

    assert _publicar(imagem) == 0
    assert _publicar(imagem) == 0

    assert _git(remoto, "rev-list", "--count", "evidencias") == "1"


def test_a_arvore_de_trabalho_nao_muda(tmp_path: Path, repo: Path) -> None:
    (repo / "codigo.py").write_text("x = 2\n")
    (repo / "preparado.py").write_text("y = 1\n")
    _git(repo, "add", "preparado.py")
    (repo / "solto.txt").write_text("rascunho\n")
    imagem = _imagem(tmp_path / "prints", "a.png")
    antes = _estado(repo)

    assert _publicar(imagem) == 0

    assert _estado(repo) == antes
    assert (repo / "codigo.py").read_text() == "x = 2\n"


def test_nome_com_espaco_sai_codificado_na_url(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _publicar(_imagem(tmp_path / "prints", "tela (1).png")) == 0

    assert "/074/tela%20%281%29.png?raw=true)" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("nome", "conteudo"),
    [
        ("notas.txt", b"texto"),
        ("falsa.png", b"texto com nome de imagem"),
        ("grande.png", PNG + b"0" * (2 * 1024 * 1024)),
    ],
)
def test_arquivo_recusado_nao_publica_nada(
    tmp_path: Path,
    repo: Path,
    remoto: Path,
    capsys: pytest.CaptureFixture[str],
    nome: str,
    conteudo: bytes,
) -> None:
    boa = _imagem(tmp_path / "prints", "boa.png")

    assert _publicar(boa, _imagem(tmp_path / "prints", nome, conteudo)) == 2

    assert _git(remoto, "for-each-ref") == ""
    saida = capsys.readouterr()
    assert nome in saida.err
    assert saida.out == ""


def test_exatamente_2_mb_passa(tmp_path: Path, repo: Path) -> None:
    conteudo = PNG + b"0" * (2 * 1024 * 1024 - len(PNG))

    assert _publicar(_imagem(tmp_path / "prints", "limite.png", conteudo)) == 0


def test_arquivo_que_nao_existe_e_recusado(tmp_path: Path, repo: Path) -> None:
    assert _publicar(tmp_path / "sumiu.png") == 2


def test_dois_arquivos_com_o_mesmo_nome_sao_recusados(tmp_path: Path, repo: Path) -> None:
    a = _imagem(tmp_path / "um", "tela.png")
    b = _imagem(tmp_path / "dois", "tela.png")

    assert _publicar(a, b) == 2


@pytest.mark.parametrize("spec", ["../fora", "074/x", ""])
def test_spec_invalida_e_recusada(tmp_path: Path, repo: Path, spec: str) -> None:
    assert _publicar(_imagem(tmp_path / "prints", "a.png"), spec=spec) == 2


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/dono/repo.git",
        "https://github.com/dono/repo",
        "https://usuario:segredo@github.com/dono/repo.git",
        "git@github.com:dono/repo.git",
        "ssh://git@github.com/dono/repo.git/",
    ],
)
def test_dono_e_repositorio_saem_da_url_do_origin(url: str) -> None:
    assert e.dono_e_repo(url) == "dono/repo"


@pytest.mark.parametrize("url", ["/tmp/remoto.git", "https://gitlab.com/dono/repo.git"])
def test_origin_fora_do_github_e_recusado(url: str) -> None:
    with pytest.raises(e.ErroUso):
        e.dono_e_repo(url)


def test_remoto_fora_do_ar_sai_1_sem_markdown(
    tmp_path: Path, repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(repo, "config", "--remove-section", f"url.{tmp_path / 'remoto.git'}")
    _git(repo, "config", f"url.{tmp_path / 'nao-existe.git'}.insteadOf", URL)

    assert _publicar(_imagem(tmp_path / "prints", "a.png")) == 1

    assert capsys.readouterr().out == ""
