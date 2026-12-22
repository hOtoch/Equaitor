"""Alternativas do decisor (spec 067, EQ-521): o codigo manda o preferido e ate 2 passos livres
que a IA pode perguntar no lugar dele, se encaixarem melhor no que o cliente disse."""

from __future__ import annotations

from datetime import date

import pytest

from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.perfil_atendimento import Ritmo
from app.domain.preferencia import CampoPreferencia
from app.domain.proximo_passo import (
    MAX_ALTERNATIVAS,
    PASSOS_LIVRES,
    Alternativa,
    Candidato,
    MotivoSemPergunta,
    Passo,
    SituacaoTurno,
    alternativas_do_turno,
    decidir,
    texto_do_objetivo,
)
from app.domain.valores import Capacidade, ModeloAparelho


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15")),
        "nome_conhecido": False,
        "nome_perguntado": False,
        "ritmo": Ritmo.DIRETO,
        "uso_perguntado": False,
        "pular": frozenset(),
        "formas_aceitas": (),
        "estilo": None,
        "candidatos": (),
    }
    base.update(campos)
    return SituacaoTurno(**base)  # type: ignore[arg-type]


_CAPACIDADE_DO_ESTOQUE = Candidato(Passo.CAPACIDADE, "estoque")


def _passos(o: object) -> list[Passo]:
    return [a.passo for a in o.alternativas]  # type: ignore[attr-defined]


def test_contrato_dos_passos_livres() -> None:
    assert (
        frozenset(
            {
                Passo.NOME,
                Passo.USO,
                Passo.DATA,
                Passo.CAPACIDADE,
                Passo.CONDICAO,
                Passo.COR,
                Passo.TROCA,
                Passo.PAGAMENTO_TIPO,
            }
        )
        == PASSOS_LIVRES
    )
    assert MAX_ALTERNATIVAS == 2


def test_capacidade_preferida_data_e_nome_em_aberto() -> None:
    """Criterio: preferido CAPACIDADE, modelo conhecido, data e nome em aberto."""
    o = decidir(_situacao(candidatos=(_CAPACIDADE_DO_ESTOQUE,)))

    assert o.passo is Passo.CAPACIDADE
    assert _passos(o) == [Passo.DATA, Passo.NOME]
    assert all(isinstance(a, Alternativa) and a.pergunta_modelo for a in o.alternativas)


def test_ate_duas_alternativas() -> None:
    o = decidir(_situacao(ritmo=Ritmo.CONSULTIVO))  # nome, uso e data pendentes

    assert o.passo is Passo.NOME or o.passo is Passo.USO or o.passo is Passo.CAPACIDADE
    assert len(o.alternativas) <= MAX_ALTERNATIVAS
    assert o.passo not in _passos(o)


def test_o_preferido_nunca_e_alternativa_de_si_mesmo() -> None:
    for ritmo in Ritmo:
        o = decidir(_situacao(ritmo=ritmo))
        assert o.passo not in _passos(o)


def test_pergunta_modelo_da_alternativa_e_a_da_tabela_de_perguntas() -> None:
    o = decidir(_situacao(candidatos=(_CAPACIDADE_DO_ESTOQUE,)))
    por_passo = {a.passo: a.pergunta_modelo for a in o.alternativas}

    assert por_passo[Passo.DATA] == "Quando você pensa em comprar?"
    assert por_passo[Passo.NOME] == "Como posso te chamar?"


def test_sem_outro_livre_pendente_nao_ha_alternativas() -> None:
    o = decidir(
        _situacao(
            nome_conhecido=True,
            ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15")),
            pular=frozenset(),
        )
    )
    # data ainda aberta: ha uma alternativa; com a data dada, nenhuma
    assert _passos(o) == [Passo.DATA]
    ficha = (
        Ficha()
        .com_interesse(modelo=ModeloAparelho.de("iPhone 15"))
        .com(data_prevista_compra=date(2026, 12, 25))
    )
    o2 = decidir(_situacao(nome_conhecido=True, ficha=ficha))
    assert o2.passo is Passo.CAPACIDADE
    assert o2.alternativas == ()


def test_nome_perguntado_ou_conhecido_nao_e_alternativa() -> None:
    assert Passo.NOME not in _passos(decidir(_situacao(nome_conhecido=True)))
    assert Passo.NOME not in _passos(decidir(_situacao(nome_perguntado=True)))


def test_data_exige_modelo_conhecido() -> None:
    o = decidir(_situacao(ficha=Ficha()))

    assert o.passo is Passo.NOME or o.passo is Passo.MODELO or o.passo is Passo.USO
    assert Passo.DATA not in _passos(o)


# --- passos travados: sem alternativas ---------------------------------------------------------


def test_preco_travado_pela_data_nao_tem_alternativas() -> None:
    """O candidato da data com `motivo=preco` (o cliente pediu o valor) segue sozinho."""
    c = Candidato(Passo.DATA, "preco", {"motivo": "preco"})
    o = decidir(_situacao(candidatos=(c,)))

    assert o.passo is Passo.DATA
    assert o.alternativas == ()


@pytest.mark.parametrize(
    "candidato",
    [
        Candidato(Passo.USADO_BATERIA, "troca"),
        Candidato(Passo.USADO_MODELO, "troca"),
        Candidato(Passo.ESCOLHER_OPCAO, "estoque", {"opcoes": "A; B"}),
        Candidato(Passo.ACEITA_OPCAO_UNICA, "estoque"),
        Candidato(Passo.VALOR_CONCORRENTE, "concorrente"),
        Candidato(Passo.ACEITA_OFERTA, "desconto"),
        Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"}),
        Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA),
        Candidato(Passo.NENHUM, "handoff", motivo=MotivoSemPergunta.HANDOFF),
    ],
)
def test_passos_travados_ou_paradas_nao_tem_alternativas(candidato: Candidato) -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15")).com(tem_troca=True)
    o = decidir(_situacao(ficha=ficha, candidatos=(candidato,)))

    assert o.passo is candidato.passo
    assert o.alternativas == ()


def test_ficha_completa_e_parada_nao_tem_alternativas() -> None:
    ficha = _ficha_so_troca_e_pagamento().com(tem_troca=False).com_pagamento(tipo=TipoPagamento.PIX)
    o = decidir(_situacao(ficha=ficha, acordo=True, nome_conhecido=True, preco_dito=True))

    assert o.passo is Passo.NENHUM
    assert o.alternativas == ()


def test_alternativas_do_turno_com_preferido_nao_livre_devolve_vazio() -> None:
    s = _situacao()
    o = decidir(s)
    nao_livre = Candidato(Passo.MARCA, "x")
    o_marca = decidir(_situacao(candidatos=(nao_livre,)))

    assert o_marca.passo is Passo.MARCA
    assert alternativas_do_turno(s, o_marca) == ()
    assert alternativas_do_turno(s, o) == o.alternativas


# --- troca e pagamento so depois do preco -----------------------------------------------------


def _ficha_so_troca_e_pagamento() -> Ficha:
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 15"),
            capacidade=Capacidade(128),
            sku_estoque_confirmado="IP15-128",
        )
        .com(data_prevista_compra=date(2026, 12, 25))
    )


def test_troca_e_pagamento_nao_aparecem_sem_preco_dito() -> None:
    o = decidir(_situacao(nome_conhecido=True, ficha=_ficha_so_troca_e_pagamento()))

    assert o.passo is Passo.TROCA
    assert o.alternativas == ()


def test_troca_e_pagamento_aparecem_com_preco_dito() -> None:
    ficha = _ficha_so_troca_e_pagamento().com(tem_troca=False)
    o = decidir(_situacao(nome_conhecido=True, ficha=ficha, preco_dito=True))

    assert o.passo is Passo.PAGAMENTO_TIPO
    # com o preco dito, a troca pendente vira alternativa quando o preferido e outro livre
    ficha2 = _ficha_so_troca_e_pagamento()
    o2 = decidir(_situacao(nome_conhecido=True, ficha=ficha2, preco_dito=True))
    assert o2.passo is Passo.TROCA
    assert _passos(o2) == [Passo.PAGAMENTO_TIPO]


def test_preco_dito_com_nome_em_aberto() -> None:
    o = decidir(
        _situacao(
            ficha=_ficha_so_troca_e_pagamento(),
            preco_dito=True,
        )
    )
    # o nome vence o preferido (ainda nao perguntado); troca e pagamento entram como alternativas
    assert o.passo is Passo.NOME
    assert _passos(o) == [Passo.TROCA, Passo.PAGAMENTO_TIPO]


def test_troca_nao_e_alternativa_sem_preco_dito_mesmo_com_o_nome_preferido() -> None:
    o = decidir(_situacao(ficha=_ficha_so_troca_e_pagamento()))

    assert o.passo is Passo.NOME
    assert o.alternativas == ()


# --- so a proxima etapa do aparelho -----------------------------------------------------------

_COR_DO_ESTOQUE = Candidato(Passo.COR, "estoque", {"cores": "preto, azul"})
_CONDICAO_DO_ESTOQUE = Candidato(Passo.CONDICAO, "estoque")


def _ficha_com_capacidade() -> Ficha:
    return Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15"), capacidade=Capacidade(128))


def test_cor_preferida_capacidade_e_condicao_nao_aparecem() -> None:
    o = decidir(_situacao(ficha=_ficha_com_capacidade(), candidatos=(_COR_DO_ESTOQUE,)))

    assert o.passo is Passo.COR
    assert Passo.CAPACIDADE not in _passos(o)
    assert Passo.CONDICAO not in _passos(o)
    assert _passos(o) == [Passo.DATA, Passo.NOME]


def test_cor_preferida_com_capacidade_ainda_em_aberto_so_conta_uma_etapa() -> None:
    o = decidir(
        _situacao(
            ficha=Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15")),
            candidatos=(_COR_DO_ESTOQUE,),
        )
    )

    assert o.passo is Passo.COR
    assert Passo.CAPACIDADE not in _passos(o)


def test_condicao_preferida_nao_traz_outra_etapa_do_aparelho() -> None:
    o = decidir(_situacao(ficha=_ficha_com_capacidade(), candidatos=(_CONDICAO_DO_ESTOQUE,)))

    assert o.passo is Passo.CONDICAO
    assert Passo.COR not in _passos(o)
    assert Passo.CAPACIDADE not in _passos(o)


def test_capacidade_preferida_nao_traz_condicao_nem_cor() -> None:
    o = decidir(_situacao(candidatos=(_COR_DO_ESTOQUE, _CONDICAO_DO_ESTOQUE)))

    assert o.passo is Passo.CONDICAO  # o ultimo candidato do turno
    assert Passo.CAPACIDADE not in _passos(o)
    assert Passo.COR not in _passos(o)


def test_data_preferida_traz_a_proxima_etapa_do_aparelho() -> None:
    """Capacidade em aberto, a data e o preferido (candidato): a capacidade e a alternativa."""
    c = Candidato(Passo.DATA, "x")
    o = decidir(_situacao(nome_conhecido=True, candidatos=(c,)))

    assert o.passo is Passo.DATA
    assert _passos(o) == [Passo.CAPACIDADE]


def test_capacidade_sem_preferencia_nao_e_alternativa() -> None:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 15"),
        sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE}),
    )
    c = Candidato(Passo.DATA, "x")
    o = decidir(_situacao(nome_conhecido=True, ficha=ficha, candidatos=(c,)))

    assert Passo.CAPACIDADE not in _passos(o)


def test_candidato_do_estoque_ja_resolvido_nao_vira_alternativa() -> None:
    ficha = _ficha_com_capacidade().com_interesse(sku_estoque_confirmado="IP15-128")
    c = Candidato(Passo.DATA, "x")
    o = decidir(
        _situacao(
            nome_conhecido=True,
            ficha=ficha,
            candidatos=(_COR_DO_ESTOQUE, c),
        )
    )

    assert o.passo is Passo.DATA
    assert Passo.COR not in _passos(o)


# --- uso -------------------------------------------------------------------------------------


def test_uso_no_ritmo_consultivo_e_alternativa() -> None:
    c = Candidato(Passo.DATA, "x")
    o = decidir(_situacao(nome_conhecido=True, ritmo=Ritmo.CONSULTIVO, candidatos=(c,)))

    assert o.passo is Passo.DATA
    assert Passo.USO in _passos(o)


def test_uso_no_ritmo_direto_nao_e_alternativa() -> None:
    c = Candidato(Passo.DATA, "x")
    o = decidir(_situacao(nome_conhecido=True, ritmo=Ritmo.DIRETO, candidatos=(c,)))

    assert Passo.USO not in _passos(o)


def test_uso_ja_dito_ou_perguntado_nao_e_alternativa() -> None:
    c = Candidato(Passo.DATA, "x")
    perguntado = decidir(
        _situacao(nome_conhecido=True, ritmo=Ritmo.CONSULTIVO, uso_perguntado=True, candidatos=(c,))
    )
    dito = decidir(
        _situacao(
            nome_conhecido=True,
            ritmo=Ritmo.CONSULTIVO,
            ficha=Ficha().com(uso="fotos").com_interesse(modelo=ModeloAparelho.de("iPhone 15")),
            candidatos=(c,),
        )
    )

    assert Passo.USO not in _passos(perguntado)
    assert Passo.USO not in _passos(dito)


# --- assuntos ignorados ---------------------------------------------------------------------


def test_assunto_pulado_nao_e_alternativa() -> None:
    from app.domain.ficha import Pendencia

    o = decidir(_situacao(pular=frozenset({Pendencia.DATA_COMPRA})))

    assert Passo.DATA not in _passos(o)


# --- texto do objetivo ------------------------------------------------------------------------


def test_texto_oferece_as_alternativas_com_as_perguntas_modelo() -> None:
    o = decidir(_situacao())
    texto = texto_do_objetivo(o)

    assert "Ou, se encaixar melhor no que ele disse, pergunte sobre" in texto
    for a in o.alternativas:
        assert f'"{a.pergunta_modelo}"' in texto
    # as alternativas vem depois da pergunta-modelo do preferido
    assert texto.index(str(o.pergunta_modelo)) < texto.index("Ou, se encaixar melhor")
    assert "uma pergunta só" in texto


def test_texto_sem_alternativas_fica_como_hoje() -> None:
    o = decidir(
        _situacao(ficha=Ficha(), nome_conhecido=True, candidatos=(Candidato(Passo.MARCA, "x"),))
    )
    texto = texto_do_objetivo(o)

    assert o.alternativas == ()
    assert "Ou, se encaixar melhor" not in texto
    assert texto.endswith(f'"{o.pergunta_modelo}"')


def test_texto_com_pergunta_opcional_mantem_as_duas_linhas() -> None:
    o = decidir(_situacao(pergunta_livre=True))
    texto = texto_do_objetivo(o)

    assert "opcional" in texto
    assert "Ou, se encaixar melhor" in texto


# --- uma capacidade so em estoque (caso real de 2026-12-22, spec 076) --------------------------


def test_capacidade_unica_pergunta_se_serve_e_nao_oferece_outro_assunto() -> None:
    """Simulador, 2026-12-22: a loja so tinha o de 256GB, o objetivo perguntava "qual capacidade?"
    com a data como alternativa, e a IA fundiu os dois: "essa capacidade atende ou prefere que eu
    veja para quando voce precisa dele?"."""
    unica = Candidato(Passo.CAPACIDADE, "estoque", {"capacidade_unica": "256GB"})
    o = decidir(_situacao(nome_conhecido=True, candidatos=(unica,)))
    assert o.passo is Passo.CAPACIDADE
    assert o.pergunta_modelo == "Essa capacidade serve pra você?"
    assert o.alternativas == ()
    texto = texto_do_objetivo(o)
    assert "a loja só tem a de 256GB" in texto
    assert "capacidade_unica" not in texto


def test_varias_capacidades_continuam_com_a_data_de_alternativa() -> None:
    o = decidir(_situacao(nome_conhecido=True, candidatos=(_CAPACIDADE_DO_ESTOQUE,)))
    assert "qual capacidade" in (o.pergunta_modelo or "").lower()
    assert _passos(o) == [Passo.DATA]


# --- a capacidade perguntada continua valendo (spec 078, EQ-617) --------------------------------

_P256 = CapacidadePerguntada("iPhone 15", 256)


@pytest.mark.parametrize(
    "campos",
    [
        {},  # da ficha
        {"estoque_consultado": True},
        {"adiado": _CAPACIDADE_DO_ESTOQUE},
        {"candidatos": (_CAPACIDADE_DO_ESTOQUE,)},
        {"candidatos": (Candidato(Passo.CAPACIDADE, "preco", {"motivo": "preco"}),)},
        {"pergunta_livre": True},
        {"preco_dito": True},
    ],
)
def test_capacidade_unica_sem_alternativas_em_qualquer_turno(campos: dict[str, object]) -> None:
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=_P256, **campos))

    assert o.passo is Passo.CAPACIDADE
    assert o.pergunta_modelo == "Essa capacidade serve pra você?"
    assert o.alternativas == ()
    texto = texto_do_objetivo(o)
    assert "a loja só tem a de 256GB" in texto
    assert "capacidade_unica" not in texto
    assert "qual capacidade" not in texto.lower()


def test_capacidade_recusada_pergunta_se_aceita_outra() -> None:
    p = CapacidadePerguntada("iPhone 15", 256, pedida_gb=512, recusada=True)
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p))

    assert o.passo is Passo.CAPACIDADE
    assert o.pergunta_modelo == "Você aceita outra capacidade?"
    assert o.alternativas == ()
    texto = texto_do_objetivo(o)
    assert "512GB" in texto
    assert "recusada" not in texto
    assert "pedida" not in texto


@pytest.mark.parametrize(
    ("fora", "motivo"),
    [
        (((512, "orcamento"),), "a de 512GB passa do orçamento dele"),
        (((512, "cor_recusada:rosa"),), "a de 512GB só tem em rosa, cor que ele não quer"),
    ],
)
@pytest.mark.parametrize("recusada", [False, True])
def test_texto_diz_o_que_ficou_de_fora_sem_dizer_que_a_loja_so_tem(
    fora: tuple[tuple[int, str], ...], motivo: str, recusada: bool
) -> None:
    p = CapacidadePerguntada("iPhone 15", 256, pedida_gb=512, fora=fora, recusada=recusada)
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p))
    texto = texto_do_objetivo(o)

    if not recusada:  # com duas capacidades no texto, a pergunta diz qual delas
        assert o.pergunta_modelo == "A de 256GB serve pra você?"
    assert motivo in texto
    assert "256GB" in texto
    assert "só tem a de" not in texto
    assert "sem o preço" in texto
    assert "(fora:" not in texto  # o detalhe cru nao vai para a IA


def test_duas_fora_saem_as_duas_com_o_motivo_de_cada_uma() -> None:
    p = CapacidadePerguntada(
        "iPhone 15", 128, fora=((512, "orcamento"), (1024, "cor_recusada:rosa"))
    )
    texto = texto_do_objetivo(decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p)))

    assert "a de 512GB passa do orçamento dele" in texto
    assert "a de 1TB só tem em rosa" in texto


@pytest.mark.parametrize(
    "ficha",
    [
        Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15"), capacidade=Capacidade(256)),
        Ficha().com_interesse(
            modelo=ModeloAparelho.de("iPhone 15"),
            sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE}),
        ),
    ],
)
def test_capacidade_resolvida_na_ficha_derruba_o_passo(ficha: Ficha) -> None:
    o = decidir(
        _situacao(
            ficha=ficha,
            nome_conhecido=True,
            capacidade_perguntada=_P256,
            candidatos=(_CAPACIDADE_DO_ESTOQUE,),
            adiado=_CAPACIDADE_DO_ESTOQUE,
        )
    )

    assert o.passo is not Passo.CAPACIDADE
    assert Passo.CAPACIDADE not in _passos(o)


def test_pergunta_guardada_de_outro_modelo_nao_vale() -> None:
    p = CapacidadePerguntada("iPhone 13", 256)
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p))

    assert "qual capacidade" in (o.pergunta_modelo or "").lower()


def test_com_outro_preferido_a_capacidade_nao_vira_alternativa() -> None:
    """Com uma capacidade so, "qual capacidade?" nunca sai, nem como alternativa do nome."""
    nome = Candidato(Passo.NOME, "nome")
    o = decidir(_situacao(capacidade_perguntada=_P256, candidatos=(nome,)))

    assert o.passo is Passo.NOME
    assert Passo.CAPACIDADE not in _passos(o)


def test_recusada_sem_nenhuma_pedida_pergunta_qual_capacidade() -> None:
    """PRD 078, regra 3: so "nao", sem citar capacidade."""
    p = CapacidadePerguntada("iPhone 15", 256, recusada=True)
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p))

    assert o.pergunta_modelo == "Qual capacidade você procura?"
    texto = texto_do_objetivo(o)
    assert "pergunte qual capacidade ele procura" in texto
    assert "outra capacidade" not in texto


def test_recusada_com_parecido_ja_oferecido_nao_diz_que_nao_ha() -> None:
    p = CapacidadePerguntada(
        "iPhone 15", 256, pedida_gb=512, recusada=True, oferecido="iPhone 15 Pro"
    )
    o = decidir(_situacao(nome_conhecido=True, capacidade_perguntada=p))

    assert o.pergunta_modelo == "Você aceita outra capacidade?"
    texto = texto_do_objetivo(o)
    assert "já foi oferecido o iPhone 15 Pro de 512GB" in texto
    assert "parecido" not in texto
    assert "oferecido:" not in texto


def test_oferta_do_parecido_diz_a_capacidade() -> None:
    candidato = Candidato(
        Passo.OFERECER_EQUIVALENTE,
        "recusa_da_capacidade",
        {"modelo": "iPhone 15 Pro", "capacidade": "512GB", "pedido": "iPhone 15"},
    )
    o = decidir(_situacao(nome_conhecido=True, candidatos=(candidato,)))

    assert o.pergunta_modelo == "Quer conferir o iPhone 15 Pro de 512GB?"
