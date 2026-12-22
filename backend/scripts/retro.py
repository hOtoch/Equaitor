"""Retro das revisões: conta os tipos de bloqueante por PR em `docs/retro.md` (spec 074).

Só biblioteca padrão. O script só diz quais tipos pedem tarefa; quem cria no Jira é o orquestrador.

    python3 backend/scripts/retro.py registrar --pr N [--tipo slug[=descrição]]...
    python3 backend/scripts/retro.py tarefa --tipo slug --chave EQ-<k>

Sem `--tipo`, o PR entra como "sem bloqueantes". A descrição só vale para um tipo novo.
Saída: 0 ok, 2 uso errado ou documento ilegível (nada é escrito).
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Sequence
from dataclasses import dataclass, replace
from pathlib import Path

ARQUIVO = Path(__file__).resolve().parents[2] / "docs" / "retro.md"

CABECALHO = "| Tipo | Descrição | PRs | Situação |"
SECAO_SEM = "## PRs sem bloqueantes"
OBSERVANDO = "observando"

_SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
_LINHA = re.compile(rf"\| `({_SLUG.pattern})` \| ([^|]+) \| (#\d+(?:, #\d+)*) \| ([^|]+) \|")


class ErroRetro(Exception):
    """Tipo, chave ou documento que não dá para registrar."""


@dataclass(frozen=True)
class Tipo:
    slug: str
    descricao: str
    prs: tuple[int, ...]
    situacao: str

    def linha(self) -> str:
        prs = ", ".join(f"#{n}" for n in self.prs)
        return f"| `{self.slug}` | {self.descricao} | {prs} | {self.situacao} |"


def _faixa(linhas: list[str]) -> tuple[int, int]:
    """Índices das linhas de dados da tabela dos tipos."""
    if CABECALHO not in linhas:
        raise ErroRetro(f"não achei a tabela dos tipos ({CABECALHO})")
    inicio = linhas.index(CABECALHO) + 2
    fim = inicio
    while fim < len(linhas) and linhas[fim].startswith("|"):
        fim += 1
    return inicio, fim


def _tipo(linha: str) -> Tipo:
    achado = _LINHA.fullmatch(linha)
    if not achado:
        raise ErroRetro(f"linha da tabela fora do formato: {linha}")
    slug, descricao, prs, situacao = achado.groups()
    numeros = tuple(int(n) for n in re.findall(r"\d+", prs))
    return Tipo(slug, descricao.strip(), numeros, situacao.strip())


def ler_tipos(tabela: str) -> list[Tipo]:
    linhas = tabela.splitlines()
    inicio, fim = _faixa(linhas)
    return [_tipo(linha) for linha in linhas[inicio:fim]]


def _trocar_tabela(tabela: str, tipos: Sequence[Tipo]) -> str:
    linhas = tabela.splitlines()
    inicio, fim = _faixa(linhas)
    linhas[inicio:fim] = [t.linha() for t in tipos]
    return "\n".join(linhas) + "\n"


def _sem_bloqueantes(tabela: str, pr: int) -> str:
    linha = f"- #{pr}: sem bloqueantes"
    linhas = tabela.rstrip("\n").splitlines()
    if linha in linhas:
        return tabela
    if SECAO_SEM not in linhas:
        linhas += ["", SECAO_SEM]
    fim = linhas.index(SECAO_SEM) + 1
    while fim < len(linhas) and not linhas[fim].startswith("## "):
        fim += 1
    while not linhas[fim - 1]:
        fim -= 1
    if linhas[fim - 1] == SECAO_SEM:
        linhas.insert(fim, "")
        fim += 1
    linhas.insert(fim, linha)
    return "\n".join(linhas) + "\n"


def registrar(tabela: str, pr: int, tipos: Sequence[str]) -> tuple[str, list[str]]:
    """Anota os bloqueantes do PR. Devolve a tabela nova e os tipos que pedem tarefa."""
    if not tipos:
        return _sem_bloqueantes(tabela, pr), []
    atuais = {t.slug: t for t in ler_tipos(tabela)}
    pedem: list[str] = []
    for item in dict.fromkeys(tipos):
        slug, _, descricao = item.partition("=")
        descricao = descricao.strip() or "(sem descrição)"
        if not _SLUG.fullmatch(slug) or "|" in descricao or "\n" in descricao:
            raise ErroRetro(f"tipo inválido: {item!r} (use slug-assim ou slug-assim=descrição)")
        tipo = atuais.get(slug) or Tipo(slug, descricao, (), OBSERVANDO)
        if pr not in tipo.prs:
            tipo = replace(tipo, prs=(*tipo.prs, pr))
        atuais[slug] = tipo
        if tipo.situacao == OBSERVANDO and len(tipo.prs) >= 2 and slug not in pedem:
            pedem.append(slug)
    return _trocar_tabela(tabela, list(atuais.values())), pedem


def anotar_tarefa(tabela: str, slug: str, chave: str) -> str:
    """Grava a tarefa criada no Jira para um tipo: ele deixa de pedir outra."""
    if not re.fullmatch(r"EQ-\d+", chave):
        raise ErroRetro(f"chave inválida: {chave!r} (esperado EQ-<k>)")
    tipos = ler_tipos(tabela)
    if slug not in {t.slug for t in tipos}:
        raise ErroRetro(f"tipo desconhecido: {slug!r}")
    novos = [replace(t, situacao=f"tarefa {chave}") if t.slug == slug else t for t in tipos]
    return _trocar_tabela(tabela, novos)


def _pr(valor: str) -> int:
    numero = int(valor)
    if numero <= 0:
        raise argparse.ArgumentTypeError("o número do PR é positivo")
    return numero


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Retro das revisões (docs/retro.md).")
    parser.add_argument("--arquivo", type=Path, default=ARQUIVO)
    acoes = parser.add_subparsers(dest="acao", required=True)
    p_registrar = acoes.add_parser("registrar", help="anota os bloqueantes de um PR")
    p_registrar.add_argument("--pr", type=_pr, required=True)
    p_registrar.add_argument("--tipo", action="append", default=[])
    p_tarefa = acoes.add_parser("tarefa", help="anota a tarefa do Jira de um tipo")
    p_tarefa.add_argument("--tipo", required=True)
    p_tarefa.add_argument("--chave", required=True)
    args = parser.parse_args(argv)

    try:
        texto = args.arquivo.read_text(encoding="utf-8")
        pedem: list[str] = []
        if args.acao == "tarefa":
            novo = anotar_tarefa(texto, args.tipo, args.chave)
        else:
            novo, pedem = registrar(texto, args.pr, args.tipo)
    except (ErroRetro, OSError) as erro:
        print(f"retro: {erro}", file=sys.stderr)
        return 2
    args.arquivo.write_text(novo, encoding="utf-8")
    for slug in pedem:
        print(f"pede tarefa no Jira (pos-revisao): {slug}")
    if not pedem:
        print("registrado; nenhum tipo pede tarefa")
    return 0


if __name__ == "__main__":
    sys.exit(main())
