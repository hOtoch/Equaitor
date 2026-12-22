"""Retro das revisões (`scripts/retro.py`, spec 074).

Conta os tipos de bloqueante por PR em `docs/retro.md` e diz quais pedem tarefa no Jira.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

_RAIZ = Path(__file__).resolve().parents[3]
_CAMINHO = _RAIZ / "backend" / "scripts" / "retro.py"


def _carregar() -> ModuleType:
    spec = importlib.util.spec_from_file_location("retro", _CAMINHO)
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = modulo
    spec.loader.exec_module(modulo)
    return modulo


r = _carregar()

DOC = """# Retro

Texto de apresentação que não pode sumir.

## Tipos de bloqueante

| Tipo | Descrição | PRs | Situação |
|---|---|---|---|
| `estado-perdido` | O dado some no turno seguinte | #10 | observando |
| `com-tarefa` | Já tem tarefa | #10 | tarefa EQ-9 |
| `com-checagem` | Já tem checagem | #10, #11 | checagem `tests/unit/test_x.py` |

## PRs sem bloqueantes

- #12: sem bloqueantes
"""


def _linha(tabela: str, slug: str) -> str:
    linhas = [li for li in tabela.splitlines() if li.startswith(f"| `{slug}` |")]
    assert len(linhas) == 1, f"{slug}: {linhas}"
    return linhas[0]


# --- registrar -----------------------------------------------------------------------------------


def test_tipo_repetido_em_outro_pr_pede_tarefa() -> None:
    nova, pedem = r.registrar(DOC, 20, ["estado-perdido"])

    assert pedem == ["estado-perdido"]
    assert _linha(nova, "estado-perdido") == (
        "| `estado-perdido` | O dado some no turno seguinte | #10, #20 | observando |"
    )


def test_tipo_duas_vezes_no_mesmo_pr_conta_uma() -> None:
    nova, pedem = r.registrar(DOC, 20, ["novo-tipo", "novo-tipo"])

    assert pedem == []
    assert "| #20 | observando |" in _linha(nova, "novo-tipo")


def test_registrar_de_novo_o_mesmo_pr_nao_soma() -> None:
    nova, pedem = r.registrar(DOC, 10, ["estado-perdido"])

    assert pedem == []
    assert nova == DOC


@pytest.mark.parametrize("slug", ["com-tarefa", "com-checagem"])
def test_tipo_com_tarefa_ou_checagem_so_soma(slug: str) -> None:
    nova, pedem = r.registrar(DOC, 20, [slug])

    assert pedem == []
    antes = _linha(DOC, slug).split("|")
    depois = _linha(nova, slug).split("|")
    assert depois[3].strip().endswith("#20")
    assert depois[4] == antes[4]


def test_tipo_novo_entra_no_fim_da_tabela_com_a_descricao() -> None:
    nova, pedem = r.registrar(DOC, 20, ["texto-errado=Texto livre mal lido"])

    assert pedem == []
    linhas = nova.splitlines()
    i = linhas.index("| `texto-errado` | Texto livre mal lido | #20 | observando |")
    assert linhas[i - 1].startswith("| `com-checagem` |")
    assert "Texto de apresentação que não pode sumir." in nova
    assert "- #12: sem bloqueantes" in nova


def test_pr_sem_bloqueantes_registra_uma_linha() -> None:
    nova, pedem = r.registrar(DOC, 20, [])

    assert pedem == []
    assert nova == DOC.rstrip("\n") + "\n- #20: sem bloqueantes\n"
    assert r.registrar(nova, 20, []) == (nova, [])


def test_primeiro_pr_sem_bloqueantes_quando_a_secao_esta_vazia() -> None:
    vazio = DOC.replace("- #12: sem bloqueantes\n", "")

    nova, _ = r.registrar(vazio, 20, [])

    assert nova.endswith("## PRs sem bloqueantes\n\n- #20: sem bloqueantes\n")


@pytest.mark.parametrize("tipo", ["Com Espaço", "a|b", "", "slug=com | barra"])
def test_tipo_invalido_e_recusado(tipo: str) -> None:
    with pytest.raises(r.ErroRetro):
        r.registrar(DOC, 20, [tipo])


def test_documento_sem_a_tabela_e_recusado() -> None:
    with pytest.raises(r.ErroRetro):
        r.registrar("# Retro\n", 20, ["estado-perdido"])


# --- tarefa --------------------------------------------------------------------------------------


def test_anotar_a_tarefa_para_de_pedir() -> None:
    nova = r.anotar_tarefa(DOC, "estado-perdido", "EQ-700")

    assert _linha(nova, "estado-perdido").endswith("| tarefa EQ-700 |")
    assert r.registrar(nova, 20, ["estado-perdido"])[1] == []


@pytest.mark.parametrize(("slug", "chave"), [("nao-existe", "EQ-700"), ("estado-perdido", "700")])
def test_anotar_tarefa_invalida_e_recusado(slug: str, chave: str) -> None:
    with pytest.raises(r.ErroRetro):
        r.anotar_tarefa(DOC, slug, chave)


# --- CLI -----------------------------------------------------------------------------------------


@pytest.fixture
def arquivo(tmp_path: Path) -> Path:
    caminho = tmp_path / "retro.md"
    caminho.write_text(DOC, encoding="utf-8")
    return caminho


def test_cli_registrar_grava_e_diz_quem_pede_tarefa(
    arquivo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo = r.main(
        ["--arquivo", str(arquivo), "registrar", "--pr", "20", "--tipo", "estado-perdido"]
    )

    assert codigo == 0
    assert "#10, #20" in arquivo.read_text(encoding="utf-8")
    saida = capsys.readouterr().out
    assert "estado-perdido" in saida
    assert "tarefa" in saida


def test_cli_registrar_sem_tipo(arquivo: Path) -> None:
    assert r.main(["--arquivo", str(arquivo), "registrar", "--pr", "20"]) == 0
    assert "- #20: sem bloqueantes" in arquivo.read_text(encoding="utf-8")


def test_cli_tarefa(arquivo: Path) -> None:
    args = ["tarefa", "--tipo", "estado-perdido", "--chave", "EQ-700"]

    assert r.main(["--arquivo", str(arquivo), *args]) == 0
    assert "| tarefa EQ-700 |" in arquivo.read_text(encoding="utf-8")


def test_cli_erro_sai_2_sem_mexer_no_arquivo(arquivo: Path) -> None:
    args = ["tarefa", "--tipo", "nao-existe", "--chave", "EQ-700"]

    assert r.main(["--arquivo", str(arquivo), *args]) == 2
    assert arquivo.read_text(encoding="utf-8") == DOC


# --- o documento do repositório ------------------------------------------------------------------


def test_documento_do_repositorio_e_legivel() -> None:
    texto = r.ARQUIVO.read_text(encoding="utf-8")

    tipos = r.ler_tipos(texto)

    assert r.ARQUIVO == _RAIZ / "docs" / "retro.md"
    assert len({t.slug for t in tipos}) == len(tipos) > 0
    for tipo in tipos:
        assert tipo.descricao and tipo.prs, tipo.slug
        assert tipo.situacao == "observando" or tipo.situacao.startswith(
            ("tarefa EQ-", "checagem ")
        )
    teste_isolado = next(t for t in tipos if t.slug == "teste-isolado")
    assert teste_isolado.situacao.startswith("checagem ")
    r.registrar(texto, 999999, [])
