"""O prompt fixo traz as 5 conversas modelo (spec 063, T1).

O texto aprovado pelo dono mora em `docs/specs/063-conversas-modelo/exemplos.md` (o bloco
```markdown); o teste le o arquivo e confere que o prefixo estavel o traz como esta. Cada fala da
IA ("Voce:") vem depois de uma linha com o objetivo do turno, e nenhum valor em reais entra nos
exemplos: o preco vem das ferramentas.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.application.agente.prompt import carregar_prefixo
from app.domain.perguntas_resposta import mais_de_uma_pergunta

EXEMPLOS = Path(__file__).resolve().parents[4] / "docs/specs/063-conversas-modelo/exemplos.md"


def _bloco_da_spec() -> str:
    texto = EXEMPLOS.read_text(encoding="utf-8")
    achado = re.search(r"```markdown\n(.*?)\n```\n?$", texto, re.DOTALL)
    assert achado is not None, "bloco markdown de exemplos.md nao encontrado"
    return achado.group(1).strip()


def test_prefixo_traz_o_bloco_de_exemplos_como_esta() -> None:
    assert _bloco_da_spec() in carregar_prefixo()


def test_bloco_vai_no_fim_do_prefixo() -> None:
    prefixo = carregar_prefixo()
    assert prefixo.index("# Estilo e ferramentas") < prefixo.index("# Conversas modelo")
    assert prefixo.rstrip().endswith(_bloco_da_spec().rstrip())


def test_cinco_conversas() -> None:
    bloco = _bloco_da_spec()
    assert len(re.findall(r"^## \d\. ", bloco, re.MULTILINE)) == 5


def test_exemplos_sem_valor_em_reais() -> None:
    bloco = carregar_prefixo().split("# Conversas modelo", 1)[1]
    assert not re.search(r"R\$\s*\d", bloco)


def test_toda_fala_da_ia_vem_depois_de_uma_linha_com_o_objetivo() -> None:
    bloco = carregar_prefixo().split("# Conversas modelo", 1)[1]
    falas = 0
    for conversa in re.split(r"^## ", bloco, flags=re.MULTILINE)[1:]:
        linhas = conversa.split("\n")
        for i, linha in enumerate(linhas):
            if not linha.startswith("Você:"):
                continue
            falas += 1
            anterior = linhas[i - 1]
            assert anterior.startswith("(") and "objetivo" in anterior, linha
    assert falas >= 20


def test_abertura_do_sistema_sem_nome_de_atendente() -> None:
    bloco = carregar_prefixo().split("# Conversas modelo", 1)[1]
    assert "[abertura do sistema" in bloco
    assert "Bia" not in bloco


def test_prompt_orienta_lacrado_na_fala_da_ia() -> None:
    prefixo = carregar_prefixo()
    antes = prefixo.split("# Conversas modelo", 1)[0]
    assert re.search(r"aparelho novo é .lacrado.", antes)
    assert "o 15 Pro Max lacrado" in antes
    # spec 065: so a ficha e o fechamento (documentos do sistema) seguem como vieram
    assert "só a ficha e o fechamento, que são do sistema, seguem como vieram" in antes
    assert "os textos do sistema seguem como vieram" not in antes


def test_duas_opcoes_numa_frase_tres_ou_mais_em_lista() -> None:
    antes = carregar_prefixo().split("# Conversas modelo", 1)[0]
    inicio = antes.index("Ao apresentar opções")
    regra = antes[inicio : antes.index("\n", inicio)]
    assert "duas opções" in regra and "frase" in regra
    assert "três ou mais" in regra and "lista" in regra
    assert "no máximo 3" in regra


def test_nenhuma_fala_da_ia_com_duas_perguntas() -> None:
    """Revisao do PR #504 (rodada 2): a conversa modelo 5 (loja fechada no dia pedido) ensinava
    "Podemos combinar na segunda...? ... que horario fica bom pra voce?", duas perguntas na mesma
    mensagem, contra a regra de uma pergunta por mensagem que o codigo cobra."""
    bloco = carregar_prefixo().split("# Conversas modelo", 1)[1]
    falas = [linha for linha in bloco.split("\n") if linha.startswith("Você:")]
    assert falas
    assert [f for f in falas if mais_de_uma_pergunta(f)] == []
