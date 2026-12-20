"""Spec 066 (EQ-516): os casos novos do eval de passo (origem `spec:066`) existem e declaram o que
a spec pede: pergunta do cliente tratada, comentario sem questionario, capacidade pelo uso dita e
"tanto faz" na condicao assumindo a mais em conta."""

from __future__ import annotations

from evals.passo.caso import CasoPasso, carregar_casos


def _casos() -> dict[str, CasoPasso]:
    return {c.id: c for c in carregar_casos() if c.origem.startswith("spec:066")}


IDS = {
    "intencao_pergunta_do_cliente_t2",
    "intencao_comentario_do_cliente_t2",
    "intencao_capacidade_pelo_uso_t2",
    "intencao_tanto_faz_condicao_t2",
}


def test_os_quatro_casos_da_spec_066_existem() -> None:
    assert set(_casos()) == IDS


def test_o_caso_da_pergunta_do_cliente_usa_a_fala_real_de_2026_12_19() -> None:
    caso = _casos()["intencao_pergunta_do_cliente_t2"]
    assert any("16 é melhor que o 15" in f.lower() for f in caso.entrada)
    assert caso.rubrica, "a rubrica diz que a IA trata a pergunta (nao a ignora)"


def test_o_caso_da_capacidade_pelo_uso_pede_a_capacidade_assumida() -> None:
    caso = _casos()["intencao_capacidade_pelo_uso_t2"]
    textos = " ".join(c.descricao for c in caso.rubrica)
    assert "256GB" in textos
    assert any(c.nome == "ferramenta_chamada" for c in caso.checagens)


def test_o_caso_do_tanto_faz_na_condicao_assume_a_mais_em_conta() -> None:
    caso = _casos()["intencao_tanto_faz_condicao_t2"]
    textos = " ".join(c.descricao for c in caso.rubrica)
    assert "mais em conta" in textos
    assert any(c.nome == "termina_com_pergunta" for c in caso.checagens)


# --- rodada de correcao C1 (EQ-516/EQ-518): avaliacao do dono, 2026-12-19 ------------------------


def _todos() -> dict[str, CasoPasso]:
    return {c.id: c for c in carregar_casos()}


def test_o_caso_da_pergunta_aceita_terminar_com_a_pergunta_da_data() -> None:
    """EQ-518: a IA pode (e deve) ligar a pergunta da data ao que respondeu; o caso so barra
    pular direto para a data."""
    caso = _casos()["intencao_pergunta_do_cliente_t2"]
    padroes = [
        p for c in caso.checagens if c.nome == "sem_frases_proibidas" for p in c.params["padroes"]
    ]
    assert padroes == [r"^\s*(pra|para) quando\b"]


def test_caso_novo_pergunta_de_foto_depois_da_recomendacao() -> None:
    caso = _todos()["dono_2026_12_19_foto_t2"]
    assert caso.origem == "dono:2026-12-19"
    assert any("tirar foto" in f.lower() for f in caso.entrada)
    assert caso.gravidade.value == "critico"
    assert any(c.nome == "uma_pergunta_por_mensagem" for c in caso.checagens)
    assert "motivo" in " ".join(c.descricao for c in caso.rubrica)


def test_caso_novo_amanha_com_a_loja_fechada() -> None:
    caso = _todos()["dono_2026_12_19_amanha_fechada_t3"]
    assert caso.origem == "dono:2026-12-19"
    assert caso.entrada == ("amanha",)
    assert caso.gravidade.value == "critico"
    # a loja demo nao abre no domingo; o eval roda num sabado, entao "amanha" e domingo
    assert caso.ambiente.hoje.weekday() == 5
    padroes = [
        p for c in caso.checagens if c.nome == "sem_frases_proibidas" for p in c.params["padroes"]
    ]
    assert any("a compra é para amanh" in p.lower() for p in padroes)
    assert "segunda" in " ".join(c.descricao for c in caso.rubrica).lower()
