"""Spec 067 (EQ-523): o prompt fixo explica as alternativas do objetivo do turno.

O decisor manda o passo preferido e ate 2 alternativas (assuntos livres que nao dependem um do
outro); o prompt diz a IA como usar: escolher a que encaixa no que o cliente acabou de dizer (o
preferido quando nada puxa outro assunto), uma pergunta so, e nunca um assunto fora do objetivo.
Quem trava e confere e o codigo (EQ-521/EQ-522); aqui so o texto.
"""

from __future__ import annotations

import re
from pathlib import Path

from app.application.agente.prompt import carregar_prefixo
from app.domain.perguntas_resposta import mais_de_uma_pergunta
from app.domain.proximo_passo import _OU_ALTERNATIVA

EXEMPLOS = Path(__file__).resolve().parents[4] / "docs/specs/063-conversas-modelo/exemplos.md"


def _escute() -> str:
    return carregar_prefixo().split("- Escute:")[1].split("\n- ")[0]


def test_escute_explica_as_alternativas_do_objetivo() -> None:
    escute = _escute()
    assert "alternativas" in escute
    # a frase que o objetivo traz para abrir as alternativas e a que o prompt cita
    assert "Ou, se encaixar melhor" in _OU_ALTERNATIVA
    assert "encaixa melhor" in escute


def test_escute_manda_escolher_pelo_que_o_cliente_disse_e_o_preferido_na_duvida() -> None:
    escute = _escute()
    assert "acabou de dizer" in escute
    assert "preferido" in escute
    assert "nada puxa" in escute


def test_escute_mantem_uma_pergunta_so_e_proibe_assunto_fora_do_objetivo() -> None:
    escute = _escute()
    assert "No máximo UMA pergunta" in escute
    assert "ligada ao que você disse" in escute
    assert re.search(r"nunca pergunte (um )?assunto (que )?(fora|não esteja)", escute)
    assert "objetivo" in escute.split("nunca pergunte")[1]


def _bloco() -> str:
    texto = EXEMPLOS.read_text(encoding="utf-8")
    achado = re.search(r"```markdown\n(.*?)\n```\n?$", texto, re.DOTALL)
    assert achado is not None
    return achado.group(1)


def test_uma_conversa_modelo_mostra_a_ia_escolhendo_a_alternativa() -> None:
    linhas = _bloco().split("\n")
    achadas = [
        i for i, linha in enumerate(linhas) if linha.startswith("(") and "alternativa" in linha
    ]
    assert achadas, "nenhum exemplo com a alternativa do objetivo"
    for i in achadas:
        fala = next(linha for linha in linhas[i + 1 :] if linha.startswith("Você:"))
        assert not mais_de_uma_pergunta(fala), fala
        assert fala.rstrip().endswith("?"), fala


def test_o_exemplo_da_alternativa_esta_no_prefixo() -> None:
    assert _bloco().strip() in carregar_prefixo()
