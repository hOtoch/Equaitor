"""Confere a secao "## Prova" do corpo do PR contra os arquivos alterados (spec 074).

So biblioteca padrao: roda com `python3` no runner (`.github/workflows/prova.yml`), sem `uv sync`,
e nao importa nada de `app`. A decisao fica em funcoes puras (`exigencias` e `problemas`, que so
le os arquivos de teste citados); a CLI chama o git.

    python3 backend/scripts/prova_pr.py --base <sha> --head <sha> --corpo <arquivo>

Saida: 0 ok, 1 falta prova, 2 uso (argumento, arquivo do corpo ou commit que nao da para ler).
"""

from __future__ import annotations

import argparse
import ast
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

_SCRIPTS = str(Path(__file__).resolve().parent)
if _SCRIPTS not in sys.path:
    sys.path.append(_SCRIPTS)

from mudancas import CAMINHOS_CONVERSA, CODIGO_COM_MD  # noqa: E402

# Mudam o que o CD roda, mas nao o que a IA diz: nao pedem teste de conversa.
FORA_DA_CONVERSA = ("backend/evals/", "backend/pyproject.toml", "backend/uv.lock")

COLUNAS = ("critério", "teste", "prova")
CAMPOS = ("Conversa", "Tela")

FALTA_TABELA = (
    "Falta a tabela de prova: o corpo do PR precisa da seção ## Prova com a tabela "
    "| Tarefa | Critério | Teste | Prova | e ao menos uma linha."
)
FALTA_CONVERSA = (
    "Falta a prova de conversa: o PR muda a conversa da IA. Na seção ## Prova, escreva "
    "`- **Conversa:**` com um teste marcado com `conversa` "
    "(`backend/tests/...py::test_x`) ou com `não se aplica: <motivo>`."
)
FALTA_TELA = (
    "Falta a prova de tela: o PR muda uma tela do painel. Na seção ## Prova, escreva "
    "`- **Tela:**` com ao menos um print da branch `evidencias` "
    "(`![nome](https://github.com/<dono>/<repo>/blob/evidencias/...?raw=true)`) "
    "ou com `não se aplica: <motivo>`."
)

_CAMPO = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\*\*)?(Conversa|Tela)(?:\*\*)?\s*:(?:\*\*)?(.*)$", re.IGNORECASE
)
# linha que ainda e do campo: vazia, recuada, ou um print/teste solto ou em item de lista
_CONTINUA = re.compile(r"^(?:\s*$|\s+|(?:[-*]\s+)?[!`])")
_NAO_SE_APLICA = re.compile(r"^[`*_]*n[ãa]o se aplica\s*:(.*)$", re.IGNORECASE)
_PRINT = re.compile(
    r"!\[[^\]]*\]\(\s*https://"
    r"(?:github\.com/[^/\s)]+/[^/\s)]+/(?:blob|raw)/evidencias/"
    r"|raw\.githubusercontent\.com/[^/\s)]+/[^/\s)]+/(?:refs/heads/)?evidencias/)"
    r"[^\s)]+\)"
)


@dataclass(frozen=True)
class Exigencias:
    tabela: bool
    conversa: bool
    tela: bool


# --- o que os arquivos exigem -------------------------------------------------------------------


def _e_documentacao(caminho: str) -> bool:
    if caminho.startswith(CODIGO_COM_MD):
        return False
    return caminho.startswith("docs/") or caminho.endswith(".md")


def _e_da_conversa(caminho: str) -> bool:
    if _e_documentacao(caminho) or caminho.startswith(FORA_DA_CONVERSA):
        return False
    return caminho.startswith(CAMINHOS_CONVERSA)


def _e_tela(caminho: str) -> bool:
    if not caminho.startswith("frontend/src/") or not caminho.endswith((".tsx", ".css")):
        return False
    return not (".test." in caminho or ".spec." in caminho or "/__tests__/" in caminho)


def exigencias(arquivos: Sequence[str]) -> Exigencias:
    return Exigencias(
        tabela=any(not _e_documentacao(a) for a in arquivos),
        conversa=any(_e_da_conversa(a) for a in arquivos),
        tela=any(_e_tela(a) for a in arquivos),
    )


# --- leitura do corpo ---------------------------------------------------------------------------


def _secao_prova(corpo: str) -> list[str]:
    """Linhas da secao "## Prova", sem comentarios HTML nem blocos de codigo (sao exemplos)."""
    corpo = re.sub(r"<!--.*?-->", "", corpo.replace("\r\n", "\n"), flags=re.DOTALL)
    secao: list[str] = []
    dentro = em_bloco = False
    for linha in corpo.split("\n"):
        if linha.lstrip().startswith(("```", "~~~")):
            em_bloco = not em_bloco
            continue
        if em_bloco:
            continue
        if re.match(r"^#{1,2}\s", linha):
            dentro = bool(re.match(r"^##\s+Prova\s*$", linha, re.IGNORECASE))
            continue
        if dentro:
            secao.append(linha)
    return secao


def _celulas(linha: str) -> list[str]:
    miolo = linha.strip().removeprefix("|")
    if miolo.endswith("|") and not miolo.endswith("\\|"):
        miolo = miolo[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", miolo)]


def _linhas_da_tabela(secao: Sequence[str]) -> list[dict[str, str]]:
    """Linhas de dados das tabelas com as colunas Criterio, Teste e Prova."""
    cabecalho: list[str] | None = None
    linhas: list[dict[str, str]] = []
    for linha in secao:
        if not linha.strip().startswith("|"):
            cabecalho = None  # a tabela acabou
            continue
        celulas = _celulas(linha)
        if cabecalho is None:
            nomes = [c.strip("* ").lower().replace("criterio", "critério") for c in celulas]
            if set(COLUNAS) <= set(nomes):
                cabecalho = nomes
        elif not all(re.fullmatch(r":?-+:?", c) for c in celulas):
            linhas.append(dict(zip(cabecalho, celulas, strict=False)))
    return linhas


def _campos(secao: Sequence[str]) -> dict[str, str]:
    """Texto de `Conversa:` e `Tela:`, incluindo as linhas que continuam o campo."""
    campos: dict[str, list[str]] = {nome: [] for nome in CAMPOS}
    atual: str | None = None
    for linha in secao:
        achado = _CAMPO.match(linha)
        if achado:
            atual = achado.group(1).capitalize()
            campos[atual] = [achado.group(2)]
        elif atual and _CONTINUA.match(linha):
            campos[atual].append(linha)
        else:
            atual = None
    return {nome: "\n".join(linhas).strip() for nome, linhas in campos.items()}


def _nao_se_aplica(texto: str) -> bool:
    """`não se aplica: <motivo>`, com motivo de verdade (o modelo `<motivo>` nao vale)."""
    achado = _NAO_SE_APLICA.match(texto.split("\n")[0])
    if not achado:
        return False
    motivo = achado.group(1).strip(" `*_.-")
    return bool(motivo) and not (motivo.startswith("<") and motivo.endswith(">"))


def _referencias(texto: str) -> list[str]:
    """Testes citados: o que esta entre crases (ou solto) e parece caminho ou nome de teste."""
    trechos = re.findall(r"`([^`]+)`", texto) or texto.split()
    limpos = [t.strip().lstrip("(").rstrip(",;.)") for t in trechos]
    refs = [t for t in limpos if "/" in t or "::" in t or t.startswith("test_")]
    return refs or [texto.strip()]


# --- conferencia dos testes citados -------------------------------------------------------------


def _e_marca_conversa(no: ast.expr) -> bool:
    if isinstance(no, ast.List | ast.Tuple):
        return any(_e_marca_conversa(item) for item in no.elts)
    if isinstance(no, ast.Call):
        no = no.func
    if not isinstance(no, ast.Attribute) or no.attr != "conversa":
        return False
    pai = no.value
    return (isinstance(pai, ast.Attribute) and pai.attr == "mark") or (
        isinstance(pai, ast.Name) and pai.id == "mark"
    )


def _tem_pytestmark(corpo: Sequence[ast.stmt]) -> bool:
    for no in corpo:
        if isinstance(no, ast.Assign):
            alvos, valor = no.targets, no.value
        elif isinstance(no, ast.AnnAssign) and no.value is not None:
            alvos, valor = [no.target], no.value
        else:
            continue
        nomeado = any(isinstance(a, ast.Name) and a.id == "pytestmark" for a in alvos)
        if nomeado and _e_marca_conversa(valor):
            return True
    return False


def _marcado_no_python(arquivo: Path, nomes: Sequence[str]) -> bool | None:
    """`None` se a funcao (ou `Classe::metodo`) nao existe; senao, se tem o marcador `conversa`."""
    try:
        modulo = ast.parse(arquivo.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError):
        return None
    corpo: list[ast.stmt] = modulo.body
    marcado = _tem_pytestmark(corpo)
    for posicao, nome in enumerate(nomes):
        ultimo = posicao == len(nomes) - 1
        tipos = (ast.FunctionDef, ast.AsyncFunctionDef) if ultimo else (ast.ClassDef,)
        no = next((n for n in corpo if isinstance(n, tipos) and n.name == nome), None)
        if not isinstance(no, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return None
        marcado = marcado or any(_e_marca_conversa(d) for d in no.decorator_list)
        marcado = marcado or (isinstance(no, ast.ClassDef) and _tem_pytestmark(no.body))
        corpo = no.body
    return marcado


def _problema_do_teste(ref: str, raiz: Path, *, conversa: bool) -> str | None:
    caminho, _, resto = ref.partition("::")
    arquivo = (raiz / caminho).resolve()
    if not arquivo.is_relative_to(raiz.resolve()) or not arquivo.is_file():
        return (
            f"o teste `{ref}` não existe: arquivo não encontrado "
            "(o caminho é a partir da raiz do repositório)"
        )
    if arquivo.suffix != ".py":
        return (
            f"o teste `{ref}` não é Python: a prova de conversa é do backend" if conversa else None
        )
    nomes = [n.split("[")[0] for n in resto.split("::")] if resto else []
    if not nomes:
        return f"o teste `{ref}` não diz a função: use `arquivo.py::test_x`"
    marcado = _marcado_no_python(arquivo, nomes)
    if marcado is None:
        return f"o teste `{ref}` não existe: função não encontrada no arquivo"
    if conversa and not marcado:
        return f"o teste `{ref}` não tem o marcador `conversa` (`@pytest.mark.conversa`)"
    return None


# --- decisao ------------------------------------------------------------------------------------


def _problemas_da_tabela(secao: Sequence[str], raiz: Path) -> list[str]:
    linhas = _linhas_da_tabela(secao)
    if not linhas:
        return [FALTA_TABELA]
    achados: list[str] = []
    for numero, linha in enumerate(linhas, start=1):
        for coluna in COLUNAS:
            if not linha.get(coluna, "").strip(" -—–`."):
                achados.append(f"Tabela de prova, linha {numero}: falta o campo {coluna}.")
        teste = linha.get("teste", "")
        if not teste.strip(" -—–`."):
            continue
        for ref in _referencias(teste):
            problema = _problema_do_teste(ref, raiz, conversa=False)
            if problema:
                achados.append(f"Tabela de prova, linha {numero}: {problema}.")
    return achados


def _problemas_da_conversa(texto: str, raiz: Path) -> list[str]:
    if _nao_se_aplica(texto):
        return []
    refs = [r for r in _referencias(texto) if "::" in r or "/" in r]
    if not refs:
        return [FALTA_CONVERSA]
    achados = (_problema_do_teste(r, raiz, conversa=True) for r in refs)
    return [f"Conversa: {problema}." for problema in achados if problema]


def problemas(corpo: str, exigidas: Exigencias, raiz: Path) -> list[str]:
    """O que falta no corpo do PR (lista vazia: prova completa)."""
    secao = _secao_prova(corpo)
    campos = _campos(secao)
    achados: list[str] = []
    if exigidas.tabela:
        achados += _problemas_da_tabela(secao, raiz)
    if exigidas.conversa:
        achados += _problemas_da_conversa(campos["Conversa"], raiz)
    if exigidas.tela and not (_nao_se_aplica(campos["Tela"]) or _PRINT.search(campos["Tela"])):
        achados.append(FALTA_TELA)
    return achados


# --- CLI ----------------------------------------------------------------------------------------


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--base", required=True, help="commit da branch de destino")
    parser.add_argument("--head", required=True, help="commit do PR")
    parser.add_argument("--corpo", required=True, type=Path, help="arquivo com o corpo do PR")
    args = parser.parse_args(argv)
    try:
        corpo = args.corpo.read_text(encoding="utf-8")
        raiz = Path(_git("rev-parse", "--show-toplevel").strip())
        # tres pontos: so o que o PR trouxe desde o ancestral comum; sem deteccao de renomeacao,
        # para o caminho antigo de um arquivo movido tambem contar
        diff = _git("diff", "--name-only", "--no-renames", "-z", f"{args.base}...{args.head}")
    except (OSError, UnicodeDecodeError, subprocess.CalledProcessError) as erro:
        detalhe = getattr(erro, "stderr", "") or str(erro)
        sys.stderr.write(f"Não consegui conferir a prova: {detalhe.strip()}\n")
        return 2
    achados = problemas(corpo, exigencias([a for a in diff.split("\0") if a]), raiz)
    if not achados:
        sys.stdout.write("Prova conferida.\n")
        return 0
    sys.stderr.write("".join(f"- {a}\n" for a in achados))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
