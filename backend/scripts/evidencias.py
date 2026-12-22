"""Publica os prints de um PR na branch órfã `evidencias` e imprime o markdown (spec 074).

Só biblioteca padrão. Usa os comandos internos do git com um índice temporário: não troca de
branch e não mexe na árvore de trabalho. A branch só guarda imagens e não entra na `main`.

    python3 backend/scripts/evidencias.py --spec 074 lista.png detalhe.webp

Saída: 0 ok, 1 o git falhou (rede, push recusado), 2 uso errado ou arquivo recusado.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from collections.abc import Sequence
from pathlib import Path
from urllib.parse import quote

BRANCH = "evidencias"
TAMANHO_MAXIMO = 2 * 1024 * 1024
EXTENSOES = (".png", ".jpg", ".webp")

_ORIGEM = re.compile(
    r"(?:https://(?:[^@/]+@)?|ssh://git@|git@)github\.com[:/]([^/]+/[^/]+?)(?:\.git)?/?"
)


class ErroUso(Exception):
    """Pedido que não dá para publicar."""


def dono_e_repo(url: str) -> str:
    achado = _ORIGEM.fullmatch(url)
    if not achado:
        # A URL não vai na mensagem: ela pode trazer um token.
        raise ErroUso("o origin não é um repositório do GitHub")
    return achado.group(1)


def _e_imagem(caminho: Path) -> bool:
    with caminho.open("rb") as arquivo:
        inicio = arquivo.read(12)
    match caminho.suffix.lower():
        case ".png":
            return inicio.startswith(b"\x89PNG\r\n\x1a\n")
        case ".jpg":
            return inicio.startswith(b"\xff\xd8\xff")
        case ".webp":
            return inicio[:4] == b"RIFF" and inicio[8:] == b"WEBP"
    return False


def _validar(imagens: Sequence[Path]) -> None:
    for imagem in imagens:
        if not imagem.is_file():
            raise ErroUso(f"{imagem}: arquivo não encontrado")
        if not _e_imagem(imagem):
            raise ErroUso(f"{imagem}: não é uma imagem {', '.join(EXTENSOES)}")
        if imagem.stat().st_size > TAMANHO_MAXIMO:
            raise ErroUso(f"{imagem}: passa de 2 MB")
    if len({imagem.name for imagem in imagens}) != len(imagens):
        raise ErroUso("há duas imagens com o mesmo nome de arquivo")


def _git(*args: str, indice: Path | None = None) -> str:
    env = {**os.environ, "GIT_INDEX_FILE": str(indice)} if indice else None
    saida = subprocess.run(["git", *args], check=True, capture_output=True, text=True, env=env)
    return saida.stdout.strip()


def _gravar(spec: str, imagens: Sequence[Path]) -> None:
    ref = f"refs/heads/{BRANCH}"
    remoto = _git("ls-remote", "origin", ref)
    pai = remoto.split()[0] if remoto else None
    if pai:
        _git("fetch", "--quiet", "--no-tags", "origin", ref)

    with tempfile.TemporaryDirectory() as pasta:
        indice = Path(pasta) / "index"
        _git("read-tree", pai or "--empty", indice=indice)
        for imagem in imagens:
            blob = _git("hash-object", "-w", "--no-filters", str(imagem.resolve()))
            entrada = f"100644,{blob},{spec}/{imagem.name}"
            _git("update-index", "--add", "--cacheinfo", entrada, indice=indice)
        arvore = _git("write-tree", indice=indice)

    if pai and arvore == _git("rev-parse", f"{pai}^{{tree}}"):
        return
    pais = ["-p", pai] if pai else []
    commit = _git("commit-tree", arvore, *pais, "-m", f"evidências da spec {spec}")
    # Sem --force: se outra publicação entrou no meio, o push é recusado e basta rodar de novo.
    _git("push", "--quiet", "origin", f"{commit}:{ref}")


def publicar(spec: str, imagens: Sequence[Path]) -> list[str]:
    """Grava as imagens em `<spec>/` na branch de evidências e devolve o markdown de cada uma."""
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", spec):
        raise ErroUso(f"spec inválida: {spec!r} (ex.: 074)")
    _validar(imagens)
    repo = dono_e_repo(_git("config", "--get", "remote.origin.url"))
    _gravar(spec, imagens)
    base = f"https://github.com/{repo}/blob/{BRANCH}/{spec}"
    return [f"![{i.stem}]({base}/{quote(i.name)}?raw=true)" for i in imagens]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Publica prints na branch de evidências.")
    parser.add_argument("--spec", required=True, help="número da spec, ex.: 074")
    parser.add_argument("imagens", nargs="+", type=Path)
    args = parser.parse_args(argv)

    try:
        linhas = publicar(args.spec, args.imagens)
    except ErroUso as erro:
        print(f"evidencias: {erro}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as erro:
        print(f"evidencias: o git falhou: {erro.stderr.strip()}", file=sys.stderr)
        return 1
    print("\n".join(linhas))
    return 0


if __name__ == "__main__":
    sys.exit(main())
