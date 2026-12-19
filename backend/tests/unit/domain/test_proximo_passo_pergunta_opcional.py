"""Pergunta opcional do objetivo do turno (spec 066, EQ-514).

Caso real de 2026-12-19 (simulador): depois da recomendacao (iPhone 16e e iPhone 15), o cliente
perguntou "o iphone 16 e melhor ne? a camera dele" e depois "mas o iphone 16 e melhor que o 15?";
a IA ignorou a pergunta duas vezes para cumprir o objetivo (data, capacidade). Agora o decisor
recebe `pergunta_livre` e o objetivo sai com a pergunta opcional: responde primeiro, pergunta so se
couber.
"""

from __future__ import annotations

from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import (
    PERGUNTA_OPCIONAL,
    Candidato,
    MotivoSemPergunta,
    Passo,
    SituacaoTurno,
    decidir,
    texto_do_objetivo,
)
from app.domain.valores import ModeloAparelho


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")),
        "nome_conhecido": True,
        "nome_perguntado": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": True,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (),
    }
    base.update(campos)
    return SituacaoTurno(**base)  # type: ignore[arg-type]


def test_pergunta_livre_deixa_a_pergunta_opcional() -> None:
    o = decidir(_situacao(pergunta_livre=True))

    assert o.passo is not Passo.NENHUM
    assert o.pergunta_opcional
    assert not o.cobra_pergunta


def test_sem_pergunta_livre_cobra_como_sempre() -> None:
    o = decidir(_situacao())

    assert not o.pergunta_opcional
    assert o.cobra_pergunta


def test_texto_traz_a_frase_antes_da_pergunta_modelo() -> None:
    o = decidir(_situacao(pergunta_livre=True))
    texto = texto_do_objetivo(o)

    assert PERGUNTA_OPCIONAL in texto
    assert o.pergunta_modelo is not None
    assert texto.index(PERGUNTA_OPCIONAL) < texto.index(o.pergunta_modelo)
    assert "responda primeiro" in PERGUNTA_OPCIONAL.lower()
    assert "opcional" in PERGUNTA_OPCIONAL


def test_texto_sem_pergunta_livre_nao_menciona_a_opcao() -> None:
    assert PERGUNTA_OPCIONAL not in texto_do_objetivo(decidir(_situacao()))


def test_candidato_de_ferramenta_tambem_fica_opcional() -> None:
    equivalente = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 15"})
    o = decidir(_situacao(pergunta_livre=True, candidatos=(equivalente,)))

    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert o.pergunta_opcional


def test_passo_nenhum_nao_muda() -> None:
    despedida = Candidato(Passo.NENHUM, "despedida", motivo=MotivoSemPergunta.DESPEDIDA)
    o = decidir(_situacao(pergunta_livre=True, candidatos=(despedida,)))

    assert o.passo is Passo.NENHUM
    assert not o.pergunta_opcional
    assert PERGUNTA_OPCIONAL not in texto_do_objetivo(o)


def test_pergunta_proibida_continua_proibida() -> None:
    ameaca = Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA)
    o = decidir(_situacao(pergunta_livre=True, candidatos=(ameaca,)))

    assert o.proibe_pergunta
    assert not o.pergunta_opcional
