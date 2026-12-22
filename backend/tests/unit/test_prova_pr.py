"""`scripts/prova_pr.py`: a secao "## Prova" do corpo do PR (spec 074, EQ-566).

O script usa so a biblioteca padrao (roda no runner sem `uv sync`); aqui ele e carregado por
caminho. Nada usa rede: o git roda em pasta temporaria.
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_CAMINHO = Path(__file__).resolve().parents[2] / "scripts" / "prova_pr.py"
RAIZ_REPO = Path(__file__).resolve().parents[3]


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("prova_pr", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


p = _carregar()

TESTE_SIMPLES = "backend/tests/unit/test_x.py::test_simples"
TESTE_CONVERSA = "backend/tests/unit/test_x.py::test_dois_turnos"
TESTE_TELA = "frontend/src/app/lista/page.test.tsx"
PRINT = "![Lista](https://github.com/dono/repo/blob/evidencias/074/lista.png?raw=true)"

SEM_EXIGENCIAS = p.Exigencias(tabela=False, conversa=False, tela=False)
SO_TABELA = p.Exigencias(tabela=True, conversa=False, tela=False)
COM_CONVERSA = p.Exigencias(tabela=True, conversa=True, tela=False)
COM_TELA = p.Exigencias(tabela=True, conversa=False, tela=True)


@pytest.fixture
def raiz(tmp_path: Path) -> Path:
    arquivo = tmp_path / "backend" / "tests" / "unit" / "test_x.py"
    arquivo.parent.mkdir(parents=True)
    arquivo.write_text(
        "import pytest\n\n\n"
        "def test_simples():\n    pass\n\n\n"
        "@pytest.mark.conversa\n"
        "async def test_dois_turnos():\n    pass\n\n\n"
        "class TestGrupo:\n"
        "    def test_metodo(self):\n        pass\n\n\n"
        "@pytest.mark.conversa\n"
        "class TestMarcada:\n"
        "    async def test_metodo(self):\n        pass\n",
        encoding="utf-8",
    )
    (arquivo.parent / "test_modulo.py").write_text(
        "import pytest\n\n"
        "pytestmark = [pytest.mark.asyncio, pytest.mark.conversa]\n\n\n"
        "async def test_do_modulo():\n    pass\n",
        encoding="utf-8",
    )
    tela = tmp_path / TESTE_TELA
    tela.parent.mkdir(parents=True)
    tela.write_text("test('x', () => {})\n", encoding="utf-8")
    return tmp_path


def _corpo(
    teste: str = f"`{TESTE_SIMPLES}`",
    *,
    criterio: str = "A marca pedida vale no turno seguinte",
    prova: str = "red: 1 failed; green: 1 passed",
    conversa: str | None = None,
    tela: str | None = None,
) -> str:
    linhas = [
        "Resumo do PR.",
        "",
        "## Prova",
        "| Tarefa | Critério | Teste | Prova |",
        "|---|---|---|---|",
        f"| EQ-1 | {criterio} | {teste} | {prova} |",
        "",
    ]
    if conversa is not None:
        linhas.append(f"- **Conversa:** {conversa}")
    if tela is not None:
        linhas.append(f"- **Tela:** {tela}")
    return "\n".join([*linhas, "", "## Outra seção", "texto"])


# --- o que os arquivos exigem -------------------------------------------------------------------


@pytest.mark.parametrize(
    "arquivo",
    [
        "backend/app/main.py",
        "backend/app/application/agente/templates/sistema_base.md",
        "infra/prod/backup.sh",
        ".claude/settings.json",
        ".claude/hooks/travas.py",
        ".github/workflows/ci.yml",
    ],
)
def test_codigo_exige_tabela(arquivo: str) -> None:
    assert p.exigencias(["docs/a.md", arquivo]).tabela is True


@pytest.mark.parametrize(
    "arquivos",
    [
        ["docs/apps/agente.md", "docs/specs/074-x/prd.md", "docs/img/fluxo.png"],
        ["docs/retro.md"],
        ["CLAUDE.md", "context.md", "backend/README.md", ".claude/skills/executar/SKILL.md"],
        [],
    ],
)
def test_so_documentacao_nao_exige_nada(arquivos: list[str]) -> None:
    assert p.exigencias(arquivos) == SEM_EXIGENCIAS


@pytest.mark.parametrize(
    "arquivo",
    [
        "backend/app/application/agente/processar_conversa.py",
        "backend/app/application/agente/templates/sistema_base.md",
        "backend/app/application/perfil_atendimento/modelos.py",
        "backend/app/application/llm.py",
        "backend/app/adapters/outbound/llm/anthropic.py",
        "backend/app/domain/preco.py",
    ],
)
def test_arquivo_da_conversa_exige_conversa(arquivo: str) -> None:
    assert p.exigencias([arquivo]).conversa is True


@pytest.mark.parametrize(
    "arquivo",
    [
        "backend/evals/passo/casos/a.yaml",
        "backend/pyproject.toml",
        "backend/uv.lock",
        "backend/app/adapters/inbound/http/auth.py",
        "frontend/src/app/page.tsx",
    ],
)
def test_arquivo_fora_da_conversa_nao_exige_conversa(arquivo: str) -> None:
    assert p.exigencias([arquivo]).conversa is False


@pytest.mark.parametrize(
    "arquivo",
    ["frontend/src/app/lista/page.tsx", "frontend/src/app/globals.css"],
)
def test_tela_e_tsx_ou_css(arquivo: str) -> None:
    assert p.exigencias([arquivo]).tela is True


@pytest.mark.parametrize(
    "arquivo",
    [
        "frontend/src/app/lista/page.test.tsx",
        "frontend/src/features/eval/__tests__/apoio.tsx",
        "frontend/src/lib/api/client.ts",
        "frontend/vitest.config.mts",
    ],
)
def test_teste_e_codigo_sem_tela_nao_exigem_print(arquivo: str) -> None:
    exigidas = p.exigencias([arquivo])
    assert exigidas.tela is False
    assert exigidas.tabela is True


# --- tabela -------------------------------------------------------------------------------------


def test_codigo_sem_tabela_falha(raiz: Path) -> None:
    for corpo in ("", "Só um resumo.", "## Prova\nfiz os testes"):
        achados = p.problemas(corpo, SO_TABELA, raiz)
        assert achados, corpo
        texto = "\n".join(achados)
        assert "## Prova" in texto and "tabela" in texto
        assert "Critério" in texto and "Teste" in texto


def test_tabela_completa_passa(raiz: Path) -> None:
    assert p.problemas(_corpo(), SO_TABELA, raiz) == []


def test_so_documentacao_passa(raiz: Path) -> None:
    exigidas = p.exigencias(["docs/a.md", "CLAUDE.md"])
    assert p.problemas("", exigidas, raiz) == []


def test_tabela_sem_linhas_falha(raiz: Path) -> None:
    corpo = "## Prova\n| Tarefa | Critério | Teste | Prova |\n|---|---|---|---|\n"
    assert p.problemas(corpo, SO_TABELA, raiz)


@pytest.mark.parametrize(
    ("campo", "nome"),
    [("criterio", "critério"), ("teste", "teste"), ("prova", "prova")],
)
@pytest.mark.parametrize("vazio", ["", "—", "-"])
def test_linha_sem_um_dos_campos_falha(raiz: Path, campo: str, nome: str, vazio: str) -> None:
    achados = p.problemas(_corpo(**{campo: vazio}), SO_TABELA, raiz)
    assert len(achados) == 1
    assert nome in achados[0].lower() and "linha 1" in achados[0]


@pytest.mark.parametrize(
    "teste",
    [
        "backend/tests/unit/test_nao_existe.py::test_simples",
        "backend/tests/unit/test_x.py::test_nao_existe",
        "backend/tests/unit/test_x.py::TestGrupo::test_outro",
        "backend/tests/unit/test_x.py",
        "frontend/src/app/sumiu.test.tsx",
        "test_simples",
        "../fora.py::test_x",
    ],
)
def test_teste_inexistente_falha_dizendo_qual(raiz: Path, teste: str) -> None:
    achados = p.problemas(_corpo(f"`{teste}`"), SO_TABELA, raiz)
    assert len(achados) == 1
    assert teste in achados[0]


def test_um_teste_inexistente_entre_dois_e_apontado(raiz: Path) -> None:
    teste = f"`{TESTE_SIMPLES}`, `backend/tests/unit/test_x.py::test_sumiu`"
    achados = p.problemas(_corpo(teste), SO_TABELA, raiz)
    assert len(achados) == 1
    assert "test_sumiu" in achados[0]


@pytest.mark.parametrize(
    "teste",
    [
        TESTE_SIMPLES,  # sem crases
        f"`{TESTE_SIMPLES}[caso-a]`",  # parametrizado
        "`backend/tests/unit/test_x.py::TestGrupo::test_metodo`",
        f"`{TESTE_TELA}`",
        f"`{TESTE_TELA}::mostra a lista`",
        f"`{TESTE_SIMPLES}` (usa o `FakeLLM`)",
    ],
)
def test_formas_validas_de_citar_o_teste(raiz: Path, teste: str) -> None:
    assert p.problemas(_corpo(teste), SO_TABELA, raiz) == []


def test_pipe_escapado_fica_na_mesma_celula(raiz: Path) -> None:
    corpo = _corpo(criterio=r"Aceita novo \| seminovo")
    assert p.problemas(corpo, SO_TABELA, raiz) == []


@pytest.mark.parametrize(
    ("abre", "fecha"),
    [("<!--", "-->"), ("```markdown", "```")],
)
def test_exemplo_comentado_ou_em_bloco_de_codigo_nao_conta(
    raiz: Path, abre: str, fecha: str
) -> None:
    corpo = f"{abre}\n{_corpo()}\n{fecha}\n"
    assert p.problemas(corpo, SO_TABELA, raiz)


def test_quebra_de_linha_do_windows(raiz: Path) -> None:
    corpo = _corpo(conversa=f"`{TESTE_CONVERSA}`").replace("\n", "\r\n")
    assert p.problemas(corpo, COM_CONVERSA, raiz) == []


def test_tabela_fora_da_secao_prova_nao_conta(raiz: Path) -> None:
    corpo = _corpo().replace("## Prova", "## Notas")
    assert p.problemas(corpo, SO_TABELA, raiz)


# --- conversa -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "conversa",
    [None, "", f"`{TESTE_SIMPLES}`", "não se aplica", "não se aplica:", "não se aplica: <motivo>"],
)
def test_conversa_exige_teste_marcado(raiz: Path, conversa: str | None) -> None:
    achados = p.problemas(_corpo(conversa=conversa), COM_CONVERSA, raiz)
    assert len(achados) == 1
    assert "Conversa" in achados[0] and "conversa" in achados[0]


@pytest.mark.parametrize(
    "conversa",
    [
        f"`{TESTE_CONVERSA}`",
        "`backend/tests/unit/test_x.py::TestMarcada::test_metodo`",
        "`backend/tests/unit/test_modulo.py::test_do_modulo`",
        "não se aplica: só renomeia uma variável",
        "Não se aplica: só renomeia uma variável",
    ],
)
def test_conversa_atendida(raiz: Path, conversa: str) -> None:
    assert p.problemas(_corpo(conversa=conversa), COM_CONVERSA, raiz) == []


def test_conversa_com_teste_inexistente_diz_qual(raiz: Path) -> None:
    ref = "backend/tests/unit/test_x.py::test_sumiu"
    achados = p.problemas(_corpo(conversa=f"`{ref}`"), COM_CONVERSA, raiz)
    assert len(achados) == 1 and ref in achados[0]


def test_conversa_nao_exigida_e_ignorada(raiz: Path) -> None:
    assert p.problemas(_corpo(conversa="qualquer coisa"), SO_TABELA, raiz) == []


def test_o_teste_de_conversa_do_repositorio_e_reconhecido() -> None:
    ref = (
        "backend/tests/unit/application/agente/test_conversa_2026_12_14.py"
        "::test_conversa_ponta_a_ponta_caso_2026_12_14"
    )
    corpo = _corpo(f"`{ref}`", conversa=f"`{ref}`")
    assert p.problemas(corpo, COM_CONVERSA, RAIZ_REPO) == []


# --- tela ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tela",
    [
        None,
        "",
        "conferida no navegador",
        "![Lista](https://exemplo.com/lista.png)",
        "![Lista](https://github.com/dono/repo/blob/main/074/lista.png?raw=true)",
        "[link](https://github.com/dono/repo/blob/evidencias/074/lista.png)",
        "não se aplica:",
    ],
)
def test_tela_exige_print(raiz: Path, tela: str | None) -> None:
    achados = p.problemas(_corpo(tela=tela), COM_TELA, raiz)
    assert len(achados) == 1
    assert "Tela" in achados[0] and "evidencias" in achados[0]


@pytest.mark.parametrize(
    "tela",
    [
        PRINT,
        "![a](https://github.com/outro-dono/Outro.Repo/blob/evidencias/074/a.webp?raw=true)",
        "![a](https://raw.githubusercontent.com/dono/repo/evidencias/074/a.png)",
        f"\n\n  {PRINT}",
        "não se aplica: só muda o nome de uma prop",
    ],
)
def test_tela_atendida(raiz: Path, tela: str) -> None:
    assert p.problemas(_corpo(tela=tela), COM_TELA, raiz) == []


def test_print_no_campo_de_conversa_nao_vale_como_tela(raiz: Path) -> None:
    corpo = _corpo(conversa=f"não se aplica: nada {PRINT}")
    assert p.problemas(corpo, COM_TELA, raiz)


def test_sem_secao_lista_tudo_que_falta(raiz: Path) -> None:
    tudo = p.Exigencias(tabela=True, conversa=True, tela=True)
    texto = "\n".join(p.problemas("", tudo, raiz))
    assert "tabela" in texto and "Conversa" in texto and "Tela" in texto


# --- bordas da leitura --------------------------------------------------------------------------


@pytest.mark.parametrize(
    "conversa",
    [
        "não se aplica: só renomeia\n\nNota: ver `docs/apps/agente.md`.",
        f"`{TESTE_CONVERSA}`\n\nDetalhes em `docs/apps/agente.md`.",
        f"\n  `{TESTE_CONVERSA}`",
    ],
)
def test_texto_depois_do_campo_nao_faz_parte_dele(raiz: Path, conversa: str) -> None:
    assert p.problemas(_corpo(conversa=conversa), COM_CONVERSA, raiz) == []


def test_varios_prints_em_lista(raiz: Path) -> None:
    assert p.problemas(_corpo(tela=f"\n- {PRINT}\n- {PRINT}"), COM_TELA, raiz) == []


def test_todas_as_tabelas_da_secao_sao_conferidas(raiz: Path) -> None:
    segunda = (
        "\n| Tarefa | Critério | Teste | Prova |\n|---|---|---|---|\n"
        "| EQ-2 | outro | `backend/tests/unit/test_x.py::test_sumiu` | ok |\n"
    )
    corpo = _corpo().replace("\n## Outra seção", segunda + "\n## Outra seção")
    achados = p.problemas(corpo, SO_TABELA, raiz)
    assert len(achados) == 1
    assert "test_sumiu" in achados[0] and "linha 2" in achados[0]


# --- CLI ----------------------------------------------------------------------------------------


def _git(repo: Path, *args: str) -> str:
    base = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false"]
    proc = subprocess.run([*base, *args], cwd=repo, capture_output=True, text=True, check=True)
    return proc.stdout.strip()


def _commit(repo: Path, arquivos: dict[str, str]) -> str:
    for nome, conteudo in arquivos.items():
        destino = repo / nome
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text(conteudo, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "c")
    return _git(repo, "rev-parse", "HEAD")


def _rodar(repo: Path, corpo: str, base: str, head: str) -> subprocess.CompletedProcess[str]:
    arquivo = repo.parent / "corpo.md"
    arquivo.write_text(corpo, encoding="utf-8")
    return subprocess.run(
        [sys.executable, str(_CAMINHO), "--base", base, "--head", head, "--corpo", str(arquivo)],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    pasta = tmp_path / "repo"
    pasta.mkdir()
    _git(pasta, "init", "-q", "-b", "main")
    return pasta


def test_cli_falta_prova_sai_1_e_diz_o_que_falta(repo: Path) -> None:
    base = _commit(repo, {"README.md": "a"})
    head = _commit(repo, {"backend/app/domain/x.py": "1"})
    proc = _rodar(repo, "Sem tabela.", base, head)
    assert proc.returncode == 1
    assert "tabela" in proc.stderr and "Conversa" in proc.stderr


def test_cli_prova_completa_sai_0(repo: Path) -> None:
    base = _commit(repo, {"README.md": "a"})
    head = _commit(repo, {"backend/tests/unit/test_x.py": "def test_simples():\n    pass\n"})
    proc = _rodar(repo, _corpo(), base, head)
    assert proc.returncode == 0, proc.stderr


def test_cli_so_documentacao_sai_0(repo: Path) -> None:
    base = _commit(repo, {"README.md": "a"})
    head = _commit(repo, {"docs/a.md": "x"})
    assert _rodar(repo, "", base, head).returncode == 0


def test_cli_compara_com_o_ancestral_comum(repo: Path) -> None:
    """A `main` andou depois que a branch saiu: o codigo dela nao e do PR."""
    _commit(repo, {"README.md": "a"})
    _git(repo, "checkout", "-q", "-b", "pr")
    head = _commit(repo, {"docs/a.md": "x"})
    _git(repo, "checkout", "-q", "main")
    base = _commit(repo, {"backend/app/x.py": "1"})
    _git(repo, "checkout", "-q", "pr")
    assert _rodar(repo, "", base, head).returncode == 0


def test_cli_codigo_movido_para_docs_ainda_pede_tabela(repo: Path) -> None:
    conteudo = "linha\n" * 20
    base = _commit(repo, {"backend/scripts/x.py": conteudo})
    (repo / "docs").mkdir()
    _git(repo, "mv", "backend/scripts/x.py", "docs/x.py")
    _git(repo, "commit", "-q", "-m", "mv")
    head = _git(repo, "rev-parse", "HEAD")
    assert _rodar(repo, "", base, head).returncode == 1


def test_cli_commit_desconhecido_sai_2(repo: Path) -> None:
    head = _commit(repo, {"README.md": "a"})
    assert _rodar(repo, "", "0" * 40, head).returncode == 2


def test_cli_uso_errado_sai_2(repo: Path) -> None:
    proc = subprocess.run(
        [sys.executable, str(_CAMINHO)], cwd=repo, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 2
