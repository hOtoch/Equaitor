"""Travas do Claude Code (hook `PreToolUse`, spec 074): CD, eval pago e merge.

So biblioteca padrao. Le o pedido no stdin e libera (sem saida), pede o clique (`ask`) ou bloqueia
(`deny`). Falha fechada: o comando e classificado antes de qualquer rede, e comando perigoso que
nao da para conferir sai com codigo 2; comando comum nunca e atrapalhado.

Pega engano, nao ma-fe: script proprio ou alias escapam.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol, TextIO

LIMITE_POR_CONSULTA_S = 20
LIMITE_TOTAL_S = 45

FERRAMENTAS_DE_COMANDO = ("Bash", "Monitor", "mcp__terminal__run_in_terminal")
FERRAMENTA_AUTO_MERGE = "mcp__ccd_pr__set_auto_merge"

MOTIVO_CD = (
    "O CD só sai pelo botão do dono (GitHub > Actions > CD > Run workflow). "
    "Agente não dispara nem reexecuta o CD."
)
MOTIVO_REEXECUCAO_SEM_NUMERO = (
    "gh run rerun sem o número da execução pode reexecutar o CD, que só sai pelo botão do dono. "
    "Informe o número."
)
MOTIVO_EVAL = "Eval com a LLM real é pago: precisa do clique do dono."
MOTIVO_CONVERSAR = "conversar.py sem --fake usa a LLM real, que é paga: precisa do clique do dono."
MOTIVO_ATALHO = (
    "Merge só por gh pr merge, sem --auto, --admin, gh api nem o auto-merge do app: "
    "assim a aprovação e o CI são conferidos."
)
MOTIVO_PUSH_JUNTO = (
    "git push e gh pr merge no mesmo comando: a conferência olharia o código antigo. "
    "Rode o merge sozinho, depois do CI."
)
MOTIVO_SEM_NUMERO = "gh pr merge em outro repositório precisa do número do PR."
MOTIVO_MERGE = "PR aprovado e CI verde: o merge precisa do clique do dono."

# Texto cru que nao pode passar se a propria classificacao quebrar.
_PERIGOSO = re.compile(
    r"gh\b.*\b(merge|merges|rerun|dispatches|workflow\W+run)\b"
    r"|evals\.passo|conversar\.py|set_auto_merge",
    re.DOTALL,
)


class Acao(StrEnum):
    LIBERAR = "allow"  # sem saida: segue a permissao normal
    PEDIR = "ask"
    BLOQUEAR = "deny"


@dataclass(frozen=True)
class Decisao:
    acao: Acao
    motivo: str = ""


@dataclass(frozen=True)
class Merge:
    pr: str | None
    cwd: Path


@dataclass(frozen=True)
class Reexecucao:
    numero: str
    cwd: Path
    job: bool


Pedido = Decisao | Merge | Reexecucao


@dataclass(frozen=True)
class SituacaoPR:
    veredito: str | None
    commit_revisado: str | None
    head: str
    checks: tuple[tuple[str, str], ...]  # (nome, bucket do `gh pr checks`)
    mesmo_codigo: bool | None  # None: nao deu para buscar o commit revisado


class ConsultaPR(Protocol):
    def situacao(self, pr: str | None, cwd: Path) -> SituacaoPR: ...

    def workflow_da_execucao(self, execucao: str, cwd: Path, job: bool = False) -> str: ...


# --- leitura do comando -------------------------------------------------------------------------

_REDIRECAO = re.compile(r"&>>?|<<<|>>|>&|<&|>\||<>|>|<")
_DELIMITADOR = re.compile(r"""(-?)[ \t]*((?:'[^']*'|"[^"]*"|\\.|[^\s;&|<>()'"\\])*)""")


class _Leitor:
    """Quebra um texto de shell em comandos simples (listas de palavras).

    O que esta entre aspas e uma palavra so, o corpo de heredoc e os comentarios sao descartados e
    o interior de `$(...)` e crases vira comando. Nunca levanta erro por texto mal formado.
    """

    def __init__(self, texto: str) -> None:
        self.texto = texto
        self.i = 0
        self.comandos: list[list[str]] = []

    def ler(self, fim: str = "") -> None:
        palavras: list[str] = []
        palavra: str | None = None
        destino_de_redirecao = False
        heredocs: list[tuple[str, bool]] = []

        def fechar_palavra() -> None:
            nonlocal palavra, destino_de_redirecao
            if palavra is None:
                return
            if not destino_de_redirecao:
                palavras.append(palavra)
            palavra, destino_de_redirecao = None, False

        def fechar_comando() -> None:
            nonlocal palavras, destino_de_redirecao
            fechar_palavra()
            if palavras:
                self.comandos.append(palavras)
            palavras, destino_de_redirecao = [], False

        def juntar(trecho: str) -> None:
            nonlocal palavra
            palavra = (palavra or "") + trecho

        texto = self.texto
        while self.i < len(texto):
            c = texto[self.i]
            if c == fim:
                self.i += 1
                break
            if c in " \t\r":
                fechar_palavra()
                self.i += 1
            elif c == "\n":
                fechar_comando()
                self.i += 1
                self._pular_heredocs(heredocs)
            elif c == "\\":
                seguinte = texto[self.i + 1 : self.i + 2]
                self.i += 2
                if seguinte != "\n":
                    juntar(seguinte)
            elif c == "'":
                juntar(self._aspas_simples())
            elif c == '"':
                juntar(self._aspas_duplas())
            elif c == "`" or texto.startswith("$(", self.i):
                juntar(self._substituicao())
            elif c == "#" and palavra is None:
                final = texto.find("\n", self.i)
                self.i = len(texto) if final < 0 else final
            elif c in "<>" or texto.startswith("&>", self.i):
                if palavra is not None and palavra.isdigit():
                    palavra = None  # o "2" de "2>&1"
                fechar_palavra()
                if texto.startswith("<<", self.i) and not texto.startswith("<<<", self.i):
                    self.i += 2
                    heredocs.append(self._delimitador())
                else:
                    operador = _REDIRECAO.match(texto, self.i)
                    self.i = operador.end() if operador else self.i + 1
                    destino_de_redirecao = True
            elif c in ";&|)":
                fechar_comando()
                self.i += 1
            elif c == "(":
                fechar_comando()
                self.i += 1
                self.ler(")")
            else:
                juntar(c)
                self.i += 1
        fechar_comando()

    def _aspas_simples(self) -> str:
        final = self.texto.find("'", self.i + 1)
        final = len(self.texto) if final < 0 else final
        trecho = self.texto[self.i + 1 : final]
        self.i = final + 1
        return trecho

    def _aspas_duplas(self) -> str:
        texto, trecho = self.texto, ""
        self.i += 1
        while self.i < len(texto):
            c = texto[self.i]
            seguinte = texto[self.i + 1 : self.i + 2]
            if c == '"':
                self.i += 1
                break
            if c == "\\" and seguinte and seguinte in '"\\$`\n':
                trecho += "" if seguinte == "\n" else seguinte
                self.i += 2
            elif c == "`" or texto.startswith("$(", self.i):
                trecho += self._substituicao()
            else:
                trecho += c
                self.i += 1
        return trecho

    def _substituicao(self) -> str:
        """Le `$(...)`, `$((...))` ou crases e devolve o marcador que fica na palavra."""
        texto = self.texto
        if texto.startswith("$((", self.i):  # conta: o "<<" de dentro nao e heredoc
            final = texto.find("))", self.i)
            self.i = len(texto) if final < 0 else final + 2
        elif texto.startswith("$(", self.i):
            self.i += 2
            self.ler(")")
        else:
            final = texto.find("`", self.i + 1)
            final = len(texto) if final < 0 else final
            self.comandos += comandos(texto[self.i + 1 : final])
            self.i = final + 1
        return "$()"

    def _delimitador(self) -> tuple[str, bool]:
        achado = _DELIMITADOR.match(self.texto, self.i)
        assert achado  # o padrao aceita vazio
        self.i = achado.end()
        return re.sub(r"""['"\\]""", "", achado[2]), achado[1] == "-"

    def _pular_heredocs(self, heredocs: list[tuple[str, bool]]) -> None:
        for delimitador, tirar_tabs in heredocs:
            while self.i < len(self.texto):
                final = self.texto.find("\n", self.i)
                final = len(self.texto) if final < 0 else final
                linha = self.texto[self.i : final]
                self.i = final + 1
                if (linha.lstrip("\t") if tirar_tabs else linha) == delimitador:
                    break
        heredocs.clear()


def comandos(texto: str) -> list[list[str]]:
    leitor = _Leitor(texto)
    leitor.ler()
    return leitor.comandos


# --- classificacao (sem rede) -------------------------------------------------------------------

_ATRIBUICAO = re.compile(r"^[A-Za-z_]\w*\+?=")
_DURACAO = re.compile(r"^\d+(\.\d+)?[smhd]?$")
_MODULO = ("-m", "--module")
_PYTHON = re.compile(r"^python(\d+(\.\d+)?)?$")


def _conjunto(palavras: str) -> frozenset[str]:
    return frozenset(palavras.split())


_PALAVRAS_DO_SHELL = _conjunto("if then elif else while until do ! { }")
# Programas que rodam outro, e as opcoes deles que levam valor (`timeout -s KILL 30 gh ...`).
_INVOLUCROS = {
    "env": _conjunto("-u --unset -C --chdir"),
    "sudo": _conjunto(
        "-u --user -g --group -h --host -p --prompt -C --close-from -D --chdir -R --chroot "
        "-T --command-timeout -U --other-user -r --role -t --type"
    ),
    "nohup": _conjunto(""),
    "nice": _conjunto("-n --adjustment"),
    "time": _conjunto("-o --output -f --format"),
    "timeout": _conjunto("-s --signal -k --kill-after"),
    "stdbuf": _conjunto("-i --input -o --output -e --error"),
    "setsid": _conjunto(""),
    "command": _conjunto(""),
    "exec": _conjunto("-a"),
    "xargs": _conjunto(
        "-a --arg-file -d --delimiter -E -I -L --max-lines -n --max-args -P --max-procs "
        "-s --max-chars"
    ),
}
_SHELLS = _conjunto("bash sh zsh dash")
# Opcoes do `uv` e do `uv run` (0.13) e do `poetry` que levam valor, antes ou depois do `run`.
_VALOR_UV = _conjunto(
    "--project --directory --config-file --cache-dir --color --allow-insecure-host "
    "--with -w --with-editable --with-requirements --python -p --python-platform --env-file "
    "--extra --no-extra --group --no-group --only-group --package --no-editable-package "
    "--index --default-index --index-url -i --extra-index-url --find-links -f --index-strategy "
    "--keyring-provider --upgrade-package -P --upgrade-group --resolution --prerelease "
    "--prerelease-package --fork-strategy --exclude-newer --exclude-newer-package "
    "--no-sources-package --reinstall-package --link-mode --config-setting -C "
    "--config-settings-package --no-build-isolation-package --no-build-package "
    "--no-binary-package --refresh-package"
)
_VALOR_GH = {
    "workflow": _conjunto("-r --ref -f --raw-field -F --field -R --repo"),
    "run": _conjunto("-j --job -R --repo"),
    "pr": _conjunto(
        "-b --body -F --body-file -t --subject -A --author-email --match-head-commit -R --repo"
    ),
    "api": _conjunto(
        "-X --method -f --raw-field -F --field -H --header --input -q --jq -t --template "
        "--hostname --cache -p --preview"
    ),
}
_ROTA_DE_MERGE = re.compile(r"(pulls/[^/]+/merge|repos/[^/]+/[^/]+/merges)/?($|\?)")
_MUTACAO_DE_MERGE = re.compile(
    r"mergePullRequest|enablePullRequestAutoMerge|enqueuePullRequest|mergeBranch"
)


def _separar(
    args: Iterable[str], com_valor: frozenset[str]
) -> tuple[list[tuple[str, str]], list[str]]:
    """Separa em flags (nome, valor) e posicionais; `com_valor` sao as flags que levam valor."""
    flags: list[tuple[str, str]] = []
    posicionais: list[str] = []
    fila = iter(args)
    for arg in fila:
        if arg.startswith("--"):
            nome, igual, valor = arg.partition("=")
            if not igual and nome in com_valor:
                valor = next(fila, "")
            flags.append((nome, valor))
        elif len(arg) > 1 and arg.startswith("-"):
            for posicao, letra in enumerate(arg[1:], 1):
                nome = f"-{letra}"
                if nome in com_valor:
                    valor = arg[posicao + 1 :].removeprefix("=") or next(fila, "")
                    flags.append((nome, valor))
                    break
                flags.append((nome, ""))
        else:
            posicionais.append(arg)
    return flags, posicionais


def _sem_opcoes(palavras: list[str], com_valor: frozenset[str]) -> list[str]:
    """Tira as opcoes do comeco, com o valor das que levam valor; para no `-m`."""
    i = 0
    while i < len(palavras) and palavras[i].startswith("-") and palavras[i] not in _MODULO:
        i += 2 if palavras[i] in com_valor else 1
    return palavras[i:]


def _programa(palavras: Sequence[str]) -> tuple[str, list[str]]:
    """Programa que o comando roda de fato (sem atribuicoes, `timeout`, `uv run`) e argumentos."""
    resto = list(palavras)
    involucrado = False
    while resto:
        palavra = resto[0]
        nome = palavra.rsplit("/", 1)[-1]
        if _ATRIBUICAO.match(palavra) or palavra in _PALAVRAS_DO_SHELL:
            del resto[0]
        elif nome in _INVOLUCROS:
            involucrado = True
            resto = _sem_opcoes(resto[1:], _INVOLUCROS[nome])
        elif involucrado and _DURACAO.match(palavra):
            del resto[0]
        elif nome in ("uv", "poetry"):
            subcomando = _sem_opcoes(resto[1:], _VALOR_UV)
            if subcomando[:1] != ["run"]:
                return nome, resto[1:]
            resto = _sem_opcoes(subcomando[1:], _VALOR_UV)
            if resto and resto[0] in _MODULO:
                return "python", ["-m", *resto[1:]]
        else:
            return nome, resto[1:]
    return "", []


def _alvo_do_python(args: Sequence[str]) -> tuple[str, list[str]]:
    """Modulo do `-m` ou script que o python roda, e os argumentos dele."""
    fila = list(args)
    while fila:
        arg = fila.pop(0)
        if arg == "-m":
            return (fila.pop(0) if fila else ""), fila
        if arg.startswith("-m"):
            return arg[2:], fila
        if arg == "-c":
            break
        if arg in ("-W", "-X"):
            del fila[:1]
        elif not arg.startswith("-"):
            return arg, fila
    return "", []


def _abreviada(args: Sequence[str], flag: str, minimo: int = 3) -> bool:
    """O argparse aceita a flag abreviada (`--confirmo`, `--fa`)."""
    return any(len(a) >= minimo and flag.startswith(a) for a in args)


def _pago(programa: str, args: list[str]) -> Decisao | None:
    alvo, resto = _alvo_do_python(args) if _PYTHON.match(programa) else (programa, args)
    if alvo in ("evals.passo", "evals.passo.__main__") or alvo.endswith(
        ("evals/passo", "evals/passo/__main__.py")
    ):
        flags, _ = _separar(resto, frozenset(("--mo", "--mod", "--modo")))
        modos = [valor for nome, valor in flags if nome in ("--mo", "--mod", "--modo")]
        if _abreviada(resto, "--confirmo-custo", 4) and modos and modos[-1] != "fake":
            return Decisao(Acao.PEDIR, MOTIVO_EVAL)
    elif (
        alvo == "scripts.conversar" or alvo.rsplit("/", 1)[-1] == "conversar.py"
    ) and not _abreviada(resto, "--fake"):
        return Decisao(Acao.PEDIR, MOTIVO_CONVERSAR)
    return None


def _e_cd(workflow: str) -> bool:
    return workflow.rsplit("/", 1)[-1].lower().startswith("cd")


def _gh(args: list[str], cwd: Path) -> Pedido | None:
    _, iniciais = _separar(args, frozenset(("-R", "--repo")))
    grupo = iniciais[0] if iniciais else ""
    if grupo not in _VALOR_GH:
        return None
    flags, posicionais = _separar(args, _VALOR_GH[grupo])
    valores = dict(flags)
    if "--help" in valores:
        return None
    if grupo == "api":
        return _gh_api(args, valores, posicionais[1:])

    acao = posicionais[1] if len(posicionais) > 1 else ""
    alvo = posicionais[2] if len(posicionais) > 2 else None
    if (grupo, acao) == ("workflow", "run"):
        # Sem nome, numero ou variavel: nao da para saber se e o CD.
        if alvo is None or alvo.isdigit() or "$" in alvo or _e_cd(alvo):
            return Decisao(Acao.BLOQUEAR, MOTIVO_CD)
    elif (grupo, acao) == ("run", "rerun"):
        job = valores.get("--job") or valores.get("-j")
        if job:
            return Reexecucao(job, cwd, job=True)
        if alvo is None:
            return Decisao(Acao.BLOQUEAR, MOTIVO_REEXECUCAO_SEM_NUMERO)
        return Reexecucao(alvo, cwd, job=False)
    elif (grupo, acao) == ("pr", "merge"):
        if "-h" in valores or "--disable-auto" in valores:
            return None
        if "--auto" in valores or "--admin" in valores:
            return Decisao(Acao.BLOQUEAR, MOTIVO_ATALHO)
        repositorio = valores.get("--repo") or valores.get("-R")
        if repositorio and not (alvo and alvo.startswith("https://")):
            if not (alvo and alvo.isdigit()):
                return Decisao(Acao.BLOQUEAR, MOTIVO_SEM_NUMERO)
            alvo = f"https://github.com/{repositorio}/pull/{alvo}"
        return Merge(alvo, cwd)
    return None


def _gh_api(args: list[str], valores: dict[str, str], posicionais: list[str]) -> Decisao | None:
    rota = posicionais[0] if posicionais else ""
    tem_corpo = any(f in valores for f in ("-f", "--raw-field", "-F", "--field", "--input"))
    metodo = valores.get("--method") or valores.get("-X") or ("POST" if tem_corpo else "GET")
    if "dispatches" in rota.lower():
        return Decisao(Acao.BLOQUEAR, MOTIVO_CD)
    if metodo.upper() != "GET" and _ROTA_DE_MERGE.search(rota):
        return Decisao(Acao.BLOQUEAR, MOTIVO_ATALHO)
    if rota == "graphql" and any(_MUTACAO_DE_MERGE.search(a) for a in args):
        return Decisao(Acao.BLOQUEAR, MOTIVO_ATALHO)
    return None


def classificar(comando: str, cwd: Path) -> list[Pedido]:
    """O que no comando precisa de trava. Lista vazia: comando comum."""
    pedidos: list[Pedido] = []
    houve_push = False
    for palavras in comandos(comando):
        programa, args = _programa(palavras)
        pedido: Pedido | None = None
        if programa == "cd":
            destinos = [a for a in args if not a.startswith("-")]
            if destinos:
                cwd = cwd / Path(os.path.expandvars(destinos[0])).expanduser()
        elif programa == "eval":
            pedidos += classificar(" ".join(args), cwd)
        elif programa in _SHELLS:
            opcoes = [i for i, a in enumerate(args) if re.match(r"^-[a-z]*c[a-z]*$", a)]
            if opcoes:
                scripts = [a for a in args[opcoes[0] + 1 :] if not a.startswith("-")]
                pedidos += classificar(scripts[0] if scripts else "", cwd)
        elif programa == "git":
            _, posicionais = _separar(args, frozenset(("-C", "-c")))
            houve_push = houve_push or posicionais[:1] == ["push"]
        elif programa == "gh":
            pedido = _gh(args, cwd)
            if isinstance(pedido, Merge) and houve_push:
                pedido = Decisao(Acao.BLOQUEAR, MOTIVO_PUSH_JUNTO)
        else:
            pedido = _pago(programa, args)
        if pedido is not None:
            pedidos.append(pedido)
    return pedidos


# --- decisao ------------------------------------------------------------------------------------


def _faltas(s: SituacaoPR) -> list[str]:
    faltas = []
    if s.veredito is None:
        faltas.append("não há review com VEREDITO: no PR")
    elif s.veredito != "APROVADO":
        faltas.append(f"o último veredito é {s.veredito}")
    elif s.mesmo_codigo is None:
        faltas.append("não consegui buscar o commit revisado")
    elif not s.mesmo_codigo:
        faltas.append("o código mudou depois da aprovação (precisa de nova rodada de revisão)")
    if not s.checks:
        faltas.append("o HEAD do PR não tem nenhum check do CI")
    pendentes = [nome for nome, bucket in s.checks if bucket == "pending"]
    vermelhos = [n for n, bucket in s.checks if bucket not in ("pass", "skipping", "pending")]
    if pendentes:
        faltas.append(f"check pendente: {', '.join(pendentes)}")
    if vermelhos:
        faltas.append(f"check vermelho: {', '.join(vermelhos)}")
    return faltas


def _conferir(pedido: Pedido, consulta: ConsultaPR) -> Decisao:
    if isinstance(pedido, Decisao):
        return pedido
    if isinstance(pedido, Reexecucao):
        workflow = consulta.workflow_da_execucao(pedido.numero, pedido.cwd, pedido.job)
        return Decisao(Acao.BLOQUEAR, MOTIVO_CD) if _e_cd(workflow) else Decisao(Acao.LIBERAR)
    faltas = _faltas(consulta.situacao(pedido.pr, pedido.cwd))
    if faltas:
        return Decisao(Acao.BLOQUEAR, f"Merge bloqueado: {'; '.join(faltas)}.")
    return Decisao(Acao.PEDIR, MOTIVO_MERGE)


def _resolver(pedidos: Sequence[Pedido], consulta: ConsultaPR) -> Decisao:
    """A decisao mais forte entre os pedidos; bloqueio certo nao precisa de consulta."""
    for pedido in pedidos:
        if isinstance(pedido, Decisao) and pedido.acao is Acao.BLOQUEAR:
            return pedido
    decisoes = [_conferir(pedido, consulta) for pedido in pedidos]
    for acao in (Acao.BLOQUEAR, Acao.PEDIR):
        for decisao in decisoes:
            if decisao.acao is acao:
                return decisao
    return Decisao(Acao.LIBERAR)


def decidir(comando: str, cwd: Path, consulta: ConsultaPR) -> Decisao:
    return _resolver(classificar(comando, cwd), consulta)


# --- consulta ao GitHub e ao git ----------------------------------------------------------------

# Fora da comparacao: mudar isto depois da aprovacao nao muda o codigo do PR.
_SO_DOCUMENTACAO = ("docs", "CLAUDE.md", "context.md", ".claude/agent-memory")

Rodar = Callable[[list[str], Path], "subprocess.CompletedProcess[str]"]


class ErroNaConsulta(Exception):
    pass


def _git(args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=cwd,
        capture_output=True,
        encoding="utf-8",
        errors="surrogateescape",
        check=False,
        timeout=LIMITE_POR_CONSULTA_S,
    )


def _patch(cwd: Path, base: str, commit: str, rodar: Rodar) -> str | None:
    """O que o PR muda ate `commit`, sem a documentacao e sem a posicao dos trechos.

    Equivale ao `git patch-id`, mas sem ignorar espacos (indentacao de Python e codigo).
    """
    origem = rodar(["git", "merge-base", base, commit], cwd)
    if origem.returncode != 0:
        return None
    diff = rodar(
        [
            *("git", "diff", "--binary", "--full-index", "--no-renames", "--no-color"),
            *("--no-ext-diff", "--no-textconv", origem.stdout.strip(), commit, "--", ":(top)"),
            *(f":(top,exclude){caminho}" for caminho in _SO_DOCUMENTACAO),
        ],
        cwd,
    )
    if diff.returncode != 0:
        return None
    return "\n".join(
        "@@" if linha.startswith("@@") else linha
        for linha in diff.stdout.split("\n")
        if not linha.startswith("index ")
    )


def mesmo_codigo(
    cwd: Path, base: str, revisado: str, head: str, rodar: Rodar = _git
) -> bool | None:
    """O codigo do PR no HEAD e o que foi revisado? `None` se um dos commits nao esta aqui."""
    if revisado == head:
        return True
    antes = _patch(cwd, base, revisado, rodar)
    depois = _patch(cwd, base, head, rodar)
    if antes is None or depois is None:
        return None
    return antes == depois


class ConsultaGitHub:
    """`gh` e `git` de verdade, com limite por chamada e no total."""

    def __init__(
        self,
        executar: Callable[..., subprocess.CompletedProcess[str]] = subprocess.run,
        relogio: Callable[[], float] = time.monotonic,
    ) -> None:
        self._executar = executar
        self._relogio = relogio
        self._prazo = relogio() + LIMITE_TOTAL_S

    def _rodar(self, args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
        resta = self._prazo - self._relogio()
        if resta <= 0:
            raise ErroNaConsulta(f"a conferência passou de {LIMITE_TOTAL_S}s")
        return self._executar(
            args,
            cwd=cwd,
            capture_output=True,
            encoding="utf-8",
            errors="surrogateescape",
            check=False,
            timeout=min(LIMITE_POR_CONSULTA_S, resta),
        )

    def _saida(self, args: list[str], cwd: Path) -> str:
        proc = self._rodar(args, cwd)
        if proc.returncode != 0:
            raise ErroNaConsulta(proc.stderr.strip() or f"{args[0]} saiu com {proc.returncode}")
        return proc.stdout

    def situacao(self, pr: str | None, cwd: Path) -> SituacaoPR:
        alvo = [pr] if pr else []
        campos = "reviews,headRefOid,baseRefName,url"
        dados = json.loads(self._saida(["gh", "pr", "view", *alvo, "--json", campos], cwd))
        vereditos = sorted(
            (r for r in dados["reviews"] if r["body"].lstrip().startswith("VEREDITO:")),
            key=lambda r: r["submittedAt"],
        )
        veredito = revisado = None
        mesmo = None
        head = dados["headRefOid"]
        if vereditos:
            primeira_linha = vereditos[-1]["body"].lstrip().splitlines()[0]
            veredito = primeira_linha.removeprefix("VEREDITO:").strip()
            revisado = vereditos[-1]["commit"]["oid"]
        if veredito == "APROVADO" and revisado:
            mesmo = self._mesmo_codigo(cwd, dados["baseRefName"], revisado, head)
        return SituacaoPR(veredito, revisado, head, self._checks(dados["url"], cwd), mesmo)

    def _mesmo_codigo(self, cwd: Path, base: str, revisado: str, head: str) -> bool | None:
        if revisado == head:
            return True
        self._saida(["git", "fetch", "--quiet", "origin", base], cwd)
        for commit in (revisado, head):
            if self._rodar(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd).returncode:
                self._rodar(["git", "fetch", "--quiet", "origin", commit], cwd)
        return mesmo_codigo(cwd, f"origin/{base}", revisado, head, self._rodar)

    def _checks(self, url: str, cwd: Path) -> tuple[tuple[str, str], ...]:
        # O codigo de saida varia com o resultado dos checks: vale o que veio no JSON.
        proc = self._rodar(["gh", "pr", "checks", url, "--json", "name,bucket"], cwd)
        if proc.stdout.strip():
            return tuple((c["name"], c["bucket"]) for c in json.loads(proc.stdout))
        if "no checks reported" in proc.stderr:
            return ()
        raise ErroNaConsulta(proc.stderr.strip() or "gh pr checks não respondeu")

    def workflow_da_execucao(self, execucao: str, cwd: Path, job: bool = False) -> str:
        alvo = ["--job", execucao] if job else [execucao]
        saida = self._saida(["gh", "run", "view", *alvo, "--json", "workflowName"], cwd)
        return str(json.loads(saida)["workflowName"])


# --- hook ---------------------------------------------------------------------------------------


def _pedidos(texto: str) -> list[Pedido]:
    dados = json.loads(texto)
    ferramenta = dados.get("tool_name", "")
    if ferramenta == FERRAMENTA_AUTO_MERGE:
        return [Decisao(Acao.BLOQUEAR, MOTIVO_ATALHO)]
    if ferramenta not in FERRAMENTAS_DE_COMANDO:
        return []
    entrada = dados.get("tool_input") or {}
    # O nome do campo do terminal do app nao e contrato nosso: aceita as alternativas.
    comando = entrada.get("command") or entrada.get("cmd") or entrada.get("script") or ""
    return classificar(comando, Path(entrada.get("cwd") or dados.get("cwd") or "."))


def main(
    entrada: TextIO | None = None,
    saida: TextIO | None = None,
    erro: TextIO | None = None,
    consulta: ConsultaPR | None = None,
) -> int:
    def falhar(motivo: Exception) -> int:
        print(
            "travas: não consegui conferir este comando, então ele está bloqueado "
            f"({type(motivo).__name__}: {motivo})",
            file=erro or sys.stderr,
        )
        return 2

    texto = ""
    try:
        texto = (entrada or sys.stdin).read()
        pedidos = _pedidos(texto)
    except Exception as exc:
        return falhar(exc) if _PERIGOSO.search(texto) else 0
    if not pedidos:
        return 0
    try:
        decisao = _resolver(pedidos, consulta or ConsultaGitHub())
    except Exception as exc:
        return falhar(exc)
    if decisao.acao is not Acao.LIBERAR:
        resposta = {
            "hookEventName": "PreToolUse",
            "permissionDecision": decisao.acao.value,
            "permissionDecisionReason": decisao.motivo,
        }
        json.dump({"hookSpecificOutput": resposta}, saida or sys.stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
