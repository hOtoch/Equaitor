"""Decide, pela lista de arquivos alterados, o que o CI roda e o que o CD publica (spec 012).

So biblioteca padrao: roda com `python3` no runner, antes do `uv sync`, e nao importa nada de `app`.
As funcoes sao puras (recebem a lista de arquivos); a CLI chama o git e escreve `chave=valor` em
`$GITHUB_OUTPUT` (ou no stdout, fora do GitHub).

    python3 backend/scripts/mudancas.py ci --base <sha|vazio> --head <sha>
    python3 backend/scripts/mudancas.py cd --publicado <sha|vazio> --novo <sha> \
        --roteiro automatico|forcar|pular [--manual]

`arquivos=None` significa "base desconhecida": tudo mudou.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

JOBS = ("backend", "frontend", "erp-mock", "infra")

# Prefixos por job (pasta ou arquivo inteiro).
CAMINHOS_JOB: dict[str, tuple[str, ...]] = {
    # backend/ e os arquivos de fora que so os testes do backend conferem: tudo de infra/prod
    # (receptor, deploy, Caddyfile, backup, restauracao, IPs da Cloudflare e units), o cd.yml
    # (test_workflow_cd.py), o openapi do painel (test_openapi.py), os dados do ERP simulado
    # (test_parser_sku.py), as travas do Claude Code (test_travas*.py), o prova.yml
    # (test_workflow_prova.py), o docs/retro.md (test_retro.py) e as instrucoes dos agentes
    # (test_instrucoes_agentes.py).
    "backend": (
        "backend/",
        "infra/prod/",
        ".github/workflows/cd.yml",
        ".github/workflows/prova.yml",
        ".claude/hooks/",
        ".claude/settings.json",
        ".claude/skills/",
        ".claude/agents/",
        "CLAUDE.md",
        "docs/retro.md",
        "frontend/src/lib/api/openapi.json",
        "services/erp-mock/app/dados/",
    ),
    "frontend": ("frontend/",),
    "erp-mock": ("services/erp-mock/",),
    "infra": ("infra/", ".env.example", ".github/workflows/"),
}

# Mudou um destes: o proprio CI ou a logica que decide o CI mudou, entao todos os jobs rodam.
CAMINHOS_TUDO: tuple[str, ...] = (".github/workflows/ci.yml", "backend/scripts/mudancas.py")

# .md que um teste le de verdade (arquivo ou pasta, a partir da raiz): nao e texto solto para o
# CI (segue sem implantar).
MD_TESTADO: tuple[str, ...] = ("docs/retro.md", "CLAUDE.md", ".claude/skills/", ".claude/agents/")

# "Conversa da IA" (lista versionada; pastas inteiras): mexer aqui pode mudar o que o agente diz.
CAMINHOS_CONVERSA: tuple[str, ...] = (
    "backend/app/application/agente/",
    "backend/app/application/perfil_atendimento/",
    "backend/app/application/llm.py",
    "backend/app/adapters/outbound/llm/",
    "backend/app/domain/",
    "backend/evals/",
    "backend/pyproject.toml",
    "backend/uv.lock",
)

# Nao implantavel: o deploy e pulado se TODOS os arquivos casarem com isto.
# "*.md" = qualquer .md em qualquer pasta, salvo dentro de CODIGO_COM_MD.
NAO_IMPLANTAVEL: tuple[str, ...] = ("docs/", ".claude/", ".github/", "*.md")

# Pastas onde um .md e codigo, nao documentacao: o prompt do agente
# (`backend/app/application/agente/templates/sistema_base.md`) muda o comportamento
# e precisa de deploy.
CODIGO_COM_MD: tuple[str, ...] = ("backend/app/",)


class ModoRoteiro(StrEnum):
    AUTOMATICO = "automatico"
    FORCAR = "forcar"
    PULAR = "pular"


@dataclass(frozen=True)
class DecisaoCD:
    implantar: bool
    roteiro: bool
    motivo: str  # texto curto em portugues para o resumo da execucao


def _casa(caminho: str, padrao: str) -> bool:
    if padrao.startswith("*"):
        return caminho.endswith(padrao[1:])
    return caminho.startswith(padrao)


def _e_documentacao(caminho: str) -> bool:
    if caminho.startswith(CODIGO_COM_MD):
        return False
    return any(_casa(caminho, p) for p in NAO_IMPLANTAVEL)


def jobs_ci(arquivos: Sequence[str] | None) -> set[str]:
    """Jobs do CI que precisam rodar. `None` (base desconhecida) liga todos."""
    if arquivos is None:
        return set(JOBS)
    jobs: set[str] = set()
    for caminho in arquivos:
        if caminho in CAMINHOS_TUDO:
            return set(JOBS)
        md_solto = caminho.endswith(".md") and not caminho.startswith(MD_TESTADO)
        if md_solto and not caminho.startswith(CODIGO_COM_MD):
            continue  # texto solto (README, docs): nenhum job testa isso
        for job, prefixos in CAMINHOS_JOB.items():
            if caminho.startswith(prefixos):
                jobs.add(job)
    return jobs


def implantavel(arquivos: Sequence[str] | None) -> bool:
    """Ha algo para publicar? Falso so se todos os arquivos forem documentacao/meta."""
    if arquivos is None:
        return True
    return any(not _e_documentacao(c) for c in arquivos)


def conversa_mudou(arquivos: Sequence[str] | None) -> bool:
    """Algum arquivo mexe na conversa da IA (e portanto vale rodar o roteiro real)?"""
    if arquivos is None:
        return True
    return any(c.startswith(CAMINHOS_CONVERSA) for c in arquivos)


def decidir_cd(arquivos: Sequence[str] | None, modo: ModoRoteiro, manual: bool) -> DecisaoCD:
    """Publica? Roda o roteiro real antes? O botao manual sempre publica; forcar/pular mandam."""
    if not manual and not implantavel(arquivos):
        return DecisaoCD(False, False, "nada a publicar: só documentação e configuração do fluxo")
    if modo is ModoRoteiro.FORCAR:
        return DecisaoCD(True, True, "roteiro forçado pelo botão")
    if modo is ModoRoteiro.PULAR:
        return DecisaoCD(True, False, "roteiro pulado pelo botão")
    if arquivos is None:
        return DecisaoCD(True, True, "commit publicado desconhecido: roteiro roda por segurança")
    if conversa_mudou(arquivos):
        return DecisaoCD(True, True, "a conversa da IA mudou: roteiro roda")
    return DecisaoCD(True, False, "roteiro pulado: a conversa da IA não mudou")


# --- CLI ----------------------------------------------------------------------------------------


def _git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=False)


def arquivos_alterados(base: str, head: str) -> list[str] | None:
    """`git diff --name-only base head`; `None` se a base for vazia, zeros ou irresolvivel."""
    base = base.strip()
    if not base or set(base) == {"0"}:
        return None
    if _git("cat-file", "-e", f"{base}^{{commit}}").returncode != 0:
        return None
    proc = _git("diff", "--name-only", base, head)
    if proc.returncode != 0:
        return None
    return [linha for linha in proc.stdout.splitlines() if linha]


def _emitir(saidas: dict[str, str]) -> None:
    linhas = "".join(f"{chave}={valor}\n" for chave, valor in saidas.items())
    destino = os.environ.get("GITHUB_OUTPUT")
    if destino:
        with open(destino, "a", encoding="utf-8") as arq:
            arq.write(linhas)
    else:
        sys.stdout.write(linhas)


def _booleano(valor: bool) -> str:
    return "true" if valor else "false"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    sub = parser.add_subparsers(dest="comando", required=True)

    ci = sub.add_parser("ci", help="jobs do CI que devem rodar")
    ci.add_argument("--base", default="")
    ci.add_argument("--head", required=True)

    cd = sub.add_parser("cd", help="decisao do deploy automatico")
    cd.add_argument("--publicado", default="")
    cd.add_argument("--novo", required=True)
    cd.add_argument("--roteiro", choices=[m.value for m in ModoRoteiro], default="automatico")
    cd.add_argument("--manual", action="store_true")

    args = parser.parse_args(argv)
    if args.comando == "ci":
        jobs = jobs_ci(arquivos_alterados(args.base, args.head))
        _emitir({job: _booleano(job in jobs) for job in JOBS})
    else:
        arquivos = arquivos_alterados(args.publicado, args.novo)
        decisao = decidir_cd(arquivos, ModoRoteiro(args.roteiro), args.manual)
        _emitir(
            {
                "implantar": _booleano(decisao.implantar),
                "roteiro": _booleano(decisao.roteiro),
                "motivo": decisao.motivo,
            }
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
