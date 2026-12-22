"""Decisor do proximo passo do turno (spec 052, EQ-390): uma unica decisao por turno.

Caso real de 2026-12-17 (anonimizado): loja no ritmo "direto", sem nome no WhatsApp, o cliente
perguntou pelo iPhone 18 Pro Max; o estoque quis oferecer o 17 Pro "terminando com uma pergunta" e
o gancho do nome mandou perguntar o nome. A IA juntou as duas ordens numa frase so. Agora so o
`decidir` escolhe, e a ordem de prioridade abaixo resolve qualquer disputa.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from app.domain import proximo_passo as modulo
from app.domain.estilo import EstiloTurno, FonteEstilo, PoliticaEmoji
from app.domain.estoque import Condicao
from app.domain.ficha import Ficha, Pendencia, TipoPagamento
from app.domain.perfil_atendimento import Ritmo
from app.domain.pergunta_pendente import NUNCA_PERGUNTADAS
from app.domain.perguntas import Pergunta, texto_da_pergunta
from app.domain.preferencia import CampoPreferencia
from app.domain.proximo_passo import (
    Candidato,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    SituacaoTurno,
    candidato_da_ficha,
    decidir,
    ja_resolvido,
    texto_do_objetivo,
)
from app.domain.registro import Registro
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

EQUIVALENTE = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 17 Pro"})
# o mesmo, com o modelo que o cliente pediu e a loja nao tem (a regra do `ja_resolvido` usa)
_EQUIVALENTE_DO_17 = Candidato(
    Passo.OFERECER_EQUIVALENTE,
    "estoque",
    {"modelo": "iPhone 17 Pro", "pedido": "iPhone 18 Pro Max"},
)


def _situacao(**campos: object) -> SituacaoTurno:
    base: dict[str, object] = {
        "ficha": Ficha(),
        "nome_conhecido": True,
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


def _ficha_so_falta_data() -> Ficha:
    return (
        Ficha()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(256),
            sku_estoque_confirmado="IP16-256-WHITE",
        )
        .com(tem_troca=False)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )


def _ficha_completa() -> Ficha:
    return _ficha_so_falta_data().com(data_prevista_compra=date(2026, 12, 20))


def _estilo(tom: Registro, fonte: FonteEstilo = FonteEstilo.LOJA) -> EstiloTurno:
    return EstiloTurno(tom=tom, emoji=PoliticaEmoji.NUNCA, fonte=fonte, espelha_vocativo=False)


# --- o caso de 2026-12-17 --------------------------------------------------------------------


def test_caso_2026_12_17_nome_desconhecido_nao_ganha_do_candidato() -> None:
    """Spec 056: a 1a resposta sem nome e a abertura fixa (gancho `abertura`), nao um objetivo.
    O decisor nao tem mais o modo "fatos e nome" nem o "so cumprimento": com nome desconhecido
    e ainda nao perguntado (caso raro: a rodada parou antes da abertura) o candidato do turno
    vence, e o nome so volta no primeiro turno livre, como sempre."""
    for ritmo in Ritmo:
        o = decidir(
            _situacao(
                nome_conhecido=False,
                nome_perguntado=False,
                ritmo=ritmo,
                candidatos=(EQUIVALENTE,),
            )
        )
        assert o.passo is Passo.OFERECER_EQUIVALENTE
        assert o.modo is ModoResposta.NORMAL


def test_nome_nunca_perguntado_com_candidato_deixa_o_candidato() -> None:
    o = decidir(_situacao(nome_conhecido=False, candidatos=(EQUIVALENTE,), ritmo=Ritmo.CONSULTIVO))
    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert o.adiado is None  # nada perde para o nome: ele nao e mais pedido na 1a resposta


def test_nao_ha_mais_modos_da_primeira_resposta() -> None:
    assert [m.value for m in ModoResposta] == ["normal"]
    assert "primeira_resposta" not in SituacaoTurno.__slots__


def test_nome_do_perfil_nao_pergunta() -> None:
    for ritmo in Ritmo:
        o = decidir(
            _situacao(
                nome_conhecido=True,
                ritmo=ritmo,
                uso_perguntado=True,
                candidatos=(EQUIVALENTE,),
            )
        )
        assert o.passo is not Passo.NOME
    assert decidir(_situacao(candidatos=(EQUIVALENTE,))).passo is (Passo.OFERECER_EQUIVALENTE)


def test_nome_ja_perguntado_nunca_mais_nome() -> None:
    sit = _situacao(
        nome_conhecido=False,
        nome_perguntado=True,
        ficha=_ficha_so_falta_data(),
    )
    assert decidir(sit).passo is Passo.DATA
    sem_pendencia = _situacao(nome_conhecido=False, nome_perguntado=True, ficha=_ficha_completa())
    assert decidir(sem_pendencia).passo is Passo.NENHUM


def test_nome_adiado_volta_no_primeiro_turno_livre() -> None:
    # depois do concorrente sem valor (regra 2), o nome vem no proximo turno sem candidato
    sem_candidato = _situacao(nome_conhecido=False, ficha=_ficha_so_falta_data())
    o = decidir(sem_candidato)
    assert o.passo is Passo.NOME
    assert o.modo is ModoResposta.NORMAL


def test_nome_adiado_perde_para_candidato_de_ferramenta() -> None:
    sit = _situacao(nome_conhecido=False, candidatos=(EQUIVALENTE,))
    assert decidir(sit).passo is Passo.OFERECER_EQUIVALENTE


def test_sem_nome_e_sem_nada_a_perguntar_nao_cobra_nome() -> None:
    # ficha completa: nada a perguntar, e o nome nao e cobrado fora da 1a resposta
    sit = _situacao(nome_conhecido=False, ficha=_ficha_completa())
    assert decidir(sit).passo is Passo.NENHUM


# --- prioridade ------------------------------------------------------------------------------


def test_valor_do_concorrente_na_primeira_resposta_sem_nome() -> None:
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "concorrente")
    sit = _situacao(
        nome_conhecido=False,
        candidatos=(EQUIVALENTE, concorrente),
    )
    o = decidir(sit)
    assert o.passo is Passo.VALOR_CONCORRENTE
    assert o.modo is ModoResposta.NORMAL
    # e o nome vem no proximo turno livre
    proximo = decidir(_situacao(nome_conhecido=False, ficha=_ficha_so_falta_data()))
    assert proximo.passo is Passo.NOME


def test_ameaca_nao_pergunta_nada() -> None:
    ameaca = Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA)
    sit = _situacao(
        nome_conhecido=False,
        ficha=_ficha_so_falta_data(),
        candidatos=(EQUIVALENTE, Candidato(Passo.VALOR_CONCORRENTE, "concorrente"), ameaca),
    )
    o = decidir(sit)
    assert o.passo is Passo.NENHUM
    assert o.proibe_pergunta
    assert not o.cobra_pergunta
    assert o.pergunta_modelo is None
    assert o.motivo is MotivoSemPergunta.AMEACA


@pytest.mark.parametrize(
    ("motivo", "proibe"),
    [
        (MotivoSemPergunta.AMEACA, True),
        (MotivoSemPergunta.CONTRAPROPOSTA, True),
        (MotivoSemPergunta.HANDOFF, True),
        (MotivoSemPergunta.DOCUMENTO, True),
        (MotivoSemPergunta.ACORDO, False),
        (MotivoSemPergunta.DESPEDIDA, False),
    ],
)
def test_motivos_que_proibem_pergunta(motivo: MotivoSemPergunta, proibe: bool) -> None:
    o = decidir(_situacao(candidatos=(Candidato(Passo.NENHUM, "x", motivo=motivo),)))
    assert o.passo is Passo.NENHUM
    assert o.proibe_pergunta is proibe
    assert not o.cobra_pergunta


def test_ultimo_candidato_do_turno_vale() -> None:
    primeiro = Candidato(Passo.ACEITA_COR, "desconto_pedido", {"cor": "Azul"})
    sit = _situacao(candidatos=(primeiro, EQUIVALENTE))
    assert decidir(sit).passo is Passo.OFERECER_EQUIVALENTE
    assert decidir(_situacao(candidatos=(EQUIVALENTE, primeiro))).passo is Passo.ACEITA_COR


def test_candidato_vence_a_pendencia_da_ficha() -> None:
    sit = _situacao(ficha=_ficha_so_falta_data(), candidatos=(EQUIVALENTE,))
    o = decidir(sit)
    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert o.detalhe == {"modelo": "iPhone 17 Pro"}
    assert o.pergunta_modelo is not None and "iPhone 17 Pro" in o.pergunta_modelo


def test_uso_no_consultivo_vem_antes_da_pendencia() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, ficha=Ficha())
    o = decidir(sit)
    assert o.passo is Passo.USO
    assert o.pergunta_modelo is not None


def test_uso_nao_repete_nem_vale_no_direto_nem_com_uso_na_ficha() -> None:
    assert decidir(_situacao(ritmo=Ritmo.DIRETO)).passo is Passo.MODELO
    assert decidir(_situacao(ritmo=Ritmo.CONSULTIVO, uso_perguntado=True)).passo is Passo.MODELO
    ficha_com_uso = Ficha().com(uso="fotos")
    assert decidir(_situacao(ritmo=Ritmo.CONSULTIVO, ficha=ficha_com_uso)).passo is Passo.MODELO


def test_uso_so_com_aparelho_ainda_nao_escolhido() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, ficha=_ficha_so_falta_data())
    assert decidir(sit).passo is Passo.DATA


def test_consultivo_com_nome_depois_do_nome_pergunta_o_uso() -> None:
    sit = _situacao(ritmo=Ritmo.CONSULTIVO, nome_conhecido=True, nome_perguntado=True)
    assert decidir(sit).passo is Passo.USO


def test_pendencia_da_ficha_ordem_natural() -> None:
    assert decidir(_situacao(ficha=Ficha())).passo is Passo.MODELO
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert decidir(_situacao(ficha=ficha)).passo is Passo.CAPACIDADE
    ficha = ficha.com_interesse(capacidade=Capacidade(256))
    o = decidir(_situacao(ficha=ficha))
    assert o.passo is Passo.COR
    ficha = ficha.com_interesse(cor="Preto")
    assert decidir(_situacao(ficha=ficha)).passo is Passo.ESCOLHER_OPCAO


def test_pular_ignora_a_pendencia_e_vai_para_a_seguinte() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(256))
    assert decidir(_situacao(ficha=ficha)).passo is Passo.COR
    sit = _situacao(ficha=ficha, pular=frozenset({Pendencia.ESTOQUE_CONFIRMADO}))
    assert decidir(sit).passo is Passo.DATA


def test_sem_pendencia_nenhum_sem_motivo() -> None:
    o = decidir(_situacao(ficha=_ficha_completa(), proposta_apresentada=True, acordo=True))
    assert o.passo is Passo.NENHUM
    assert o.motivo is None
    assert not o.cobra_pergunta
    assert not o.proibe_pergunta


def test_nunca_perguntadas_sao_puladas(monkeypatch: pytest.MonkeyPatch) -> None:
    bandeira = next(iter(NUNCA_PERGUNTADAS))
    monkeypatch.setattr(modulo, "pendencias", lambda _ficha: [bandeira])
    assert decidir(_situacao()).passo is Passo.NENHUM
    monkeypatch.setattr(modulo, "pendencias", lambda _ficha: [bandeira, Pendencia.DATA_COMPRA])
    assert decidir(_situacao()).passo is Passo.DATA


# --- a pergunta-modelo e o tom ---------------------------------------------------------------


def test_data_pendente_com_a_pergunta_no_tom_do_estilo() -> None:
    ficha = _ficha_so_falta_data()
    esperado = {
        Registro.FORMAL: "Quando pretende fazer a compra?",
        Registro.NEUTRO: "Quando você pensa em comprar?",
        Registro.INFORMAL: "Quando você tá pensando em comprar?",
    }
    for tom, frase in esperado.items():
        o = decidir(_situacao(ficha=ficha, estilo=_estilo(tom)))
        assert o.passo is Passo.DATA
        assert o.pergunta_modelo == frase
        assert o.pergunta_modelo == texto_da_pergunta(
            Pergunta.DATA, fonte=FonteEstilo.LOJA, tom=tom, emoji=PoliticaEmoji.NUNCA
        )


def test_sem_estilo_usa_o_texto_de_sempre() -> None:
    o = decidir(_situacao(ficha=_ficha_so_falta_data(), estilo=None))
    assert o.pergunta_modelo == texto_da_pergunta(Pergunta.DATA, fonte=None, tom=None, emoji=None)


def test_candidato_de_data_com_motivo_do_preco() -> None:
    cand = Candidato(Passo.DATA, "preco", {"motivo": "preco"})
    o = decidir(_situacao(candidatos=(cand,), estilo=_estilo(Registro.NEUTRO)))
    assert o.pergunta_modelo == "Para te passar o valor certinho, quando você pensa em comprar?"


def test_cor_com_a_lista_das_cores_do_candidato() -> None:
    cand = Candidato(Passo.COR, "estoque", {"cores": "preto, azul, branco"})
    o = decidir(_situacao(candidatos=(cand,), estilo=_estilo(Registro.NEUTRO)))
    assert o.pergunta_modelo == "Qual cor você prefere: preto, azul ou branco?"


def test_pagamento_lista_so_as_formas_aceitas() -> None:
    ficha = (
        _ficha_so_falta_data().com_pagamento(tipo=None).com(data_prevista_compra=date(2026, 12, 20))
    )
    o = decidir(_situacao(ficha=ficha, formas_aceitas=("Pix", "cartão de crédito")))
    assert o.passo is Passo.PAGAMENTO_TIPO
    assert o.pergunta_modelo == "Como prefere pagar: Pix ou cartão de crédito?"


def test_toda_pergunta_do_objetivo_tem_so_um_interrogativo() -> None:
    for passo in Passo:
        if passo is Passo.NENHUM:
            continue
        o = decidir(_situacao(candidatos=(Candidato(passo, "teste"),)))
        assert o.pergunta_modelo is not None, passo
        assert o.pergunta_modelo.count("?") == 1, passo


# --- o texto que o LLM le --------------------------------------------------------------------


def test_texto_do_nome_no_primeiro_turno_livre() -> None:
    o = decidir(_situacao(nome_conhecido=False, ficha=_ficha_so_falta_data()))
    texto = texto_do_objetivo(o)
    assert texto.startswith("OBJETIVO DO TURNO: saber como chamar o cliente")
    assert '"Como posso te chamar?"' in texto
    assert "ligada ao que você disse, com o motivo de perguntar" in texto
    assert "sem mudar o assunto" in texto
    # spec 056: os modos "fatos e nome" e "so cumprimento" nao existem mais
    assert "responda com fatos" not in texto and "só cumprimente" not in texto


@pytest.mark.parametrize(
    ("passo", "pede_motivo"),
    [
        (Passo.COR, False),
        (Passo.CAPACIDADE, False),
        (Passo.CONDICAO, False),
        (Passo.DATA, True),
        (Passo.TROCA, True),
        (Passo.PAGAMENTO_TIPO, True),
        (Passo.USO, True),
    ],
)
def test_motivo_so_quando_faz_sentido(passo: Passo, pede_motivo: bool) -> None:
    """Spec 076 (conversa de 2026-12-22, simulador): a IA escreveu "Qual cor voce prefere para eu
    verificar as opcoes?" depois de ja ter verificado. A instrucao do turno mandava sempre dar o
    motivo, e para cor, capacidade e novo ou seminovo nao ha motivo natural."""
    o = decidir(_situacao(candidatos=(Candidato(passo, "teste"),)))
    assert o.passo is passo

    texto = texto_do_objetivo(o)
    (instrucao,) = [x for x in texto.splitlines() if x.startswith("Pergunta (modelo")]
    assert "escreva-a ligada ao que você disse" in instrucao
    assert "sem mudar o assunto" in instrucao
    assert ("motivo" in instrucao) is pede_motivo


def test_texto_nenhum_que_proibe() -> None:
    o = decidir(
        _situacao(candidatos=(Candidato(Passo.NENHUM, "ameaca", motivo=MotivoSemPergunta.AMEACA),))
    )
    texto = texto_do_objetivo(o)
    assert "não faça nenhuma pergunta nesta resposta" in texto
    assert "Pergunta (modelo" not in texto


def test_texto_nenhum_sem_motivo() -> None:
    sit = _situacao(ficha=_ficha_completa(), proposta_apresentada=True, pedido_confirmado=True)
    texto = texto_do_objetivo(decidir(sit))
    assert "não há pergunta obrigatória" in texto
    assert "Pergunta (modelo" not in texto


def test_texto_traz_o_detalhe_do_candidato() -> None:
    texto = texto_do_objetivo(decidir(_situacao(candidatos=(EQUIVALENTE,))))
    assert "iPhone 17 Pro" in texto
    assert "Pergunta (modelo; escreva-a ligada ao que você disse" in texto


def test_objetivo_e_imutavel() -> None:
    o = decidir(_situacao())
    assert isinstance(o, Objetivo)
    with pytest.raises(AttributeError):
        o.passo = Passo.NOME  # type: ignore[misc]


# --- candidato da ficha (atalho das ferramentas) ---------------------------------------------


def test_candidato_da_ficha_e_a_primeira_pendencia_que_vale_perguntar() -> None:
    c = candidato_da_ficha(Ficha(), "teste")
    assert c is not None and c.passo is Passo.MODELO and c.origem == "teste"


# --- o passo adiado, o fato do vencido e o fluxo da ficha (EQ-389, eval real da spec 052) ----


def test_candidato_que_perdeu_para_o_nome_vira_adiado() -> None:
    """Caso 2026-12-17: o equivalente adiado de um turno anterior cede ao nome, que nunca foi
    perguntado (primeiro turno livre), e o objetivo o guarda."""
    o = decidir(_situacao(nome_conhecido=False, adiado=EQUIVALENTE, ficha=_ficha_so_falta_data()))
    assert o.passo is Passo.NOME
    assert o.adiado == EQUIVALENTE


def test_candidato_que_perdeu_para_o_valor_do_concorrente_vira_adiado() -> None:
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "concorrente")
    o = decidir(_situacao(candidatos=(EQUIVALENTE, concorrente)))
    assert o.passo is Passo.VALOR_CONCORRENTE
    assert o.adiado == EQUIVALENTE


def test_adiado_do_turno_anterior_volta_quando_nao_ha_candidato_novo() -> None:
    """O cliente respondeu "Rafael" e nenhuma ferramenta rodou: segue de onde estava."""
    o = decidir(_situacao(adiado=EQUIVALENTE, ficha=_ficha_so_falta_data()))
    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert o.detalhe == {"modelo": "iPhone 17 Pro"}
    assert o.pergunta_modelo == "Quer conferir o iPhone 17 Pro?"
    assert o.adiado is None  # o passo adiado foi cumprido: nada a guardar


def test_candidato_novo_do_turno_ganha_do_adiado() -> None:
    novo = Candidato(Passo.CAPACIDADE, "estoque")
    o = decidir(_situacao(adiado=EQUIVALENTE, candidatos=(novo,)))
    assert o.passo is Passo.CAPACIDADE
    assert o.adiado is None


def test_adiado_vence_a_pendencia_da_ficha() -> None:
    o = decidir(_situacao(adiado=EQUIVALENTE, ficha=Ficha()))
    assert o.passo is Passo.OFERECER_EQUIVALENTE


def test_adiado_segue_guardado_enquanto_o_nome_ou_o_uso_vem_antes() -> None:
    # consultivo: o nome ja foi dado e o uso ainda nao foi perguntado; o equivalente espera
    o = decidir(_situacao(adiado=EQUIVALENTE, ritmo=Ritmo.CONSULTIVO))
    assert o.passo is Passo.USO
    assert o.adiado == EQUIVALENTE
    # o valor do concorrente ainda sem resposta no turno seguinte: o adiado continua guardado
    concorrente = Candidato(Passo.VALOR_CONCORRENTE, "concorrente")
    o2 = decidir(_situacao(adiado=EQUIVALENTE, candidatos=(concorrente,)))
    assert o2.passo is Passo.VALOR_CONCORRENTE
    assert o2.adiado == EQUIVALENTE


def test_ficha_completa_sem_proposta_manda_chamar_a_proposta() -> None:
    o = decidir(_situacao(ficha=_ficha_completa(), proposta_apresentada=False))
    assert o.passo is Passo.NENHUM
    assert o.motivo is MotivoSemPergunta.PROPOSTA
    assert not o.cobra_pergunta
    assert not o.proibe_pergunta
    texto = texto_do_objetivo(o)
    assert "a ficha está completa: chame calcular_proposta e envie a ficha de confirmação" in texto
    assert "ela já traz a pergunta" in texto
    assert "Pergunta (modelo" not in texto


def test_ficha_completa_com_proposta_apresentada_confirma_a_ficha() -> None:
    o = decidir(_situacao(ficha=_ficha_completa(), proposta_apresentada=True))
    assert o.passo is Passo.FICHA_CORRETA
    assert o.cobra_pergunta
    assert o.pergunta_modelo == "Está tudo certo para eu confirmar seu pedido?"


def test_ficha_completa_com_acordo_ou_pedido_confirmado_nao_cobra_nada() -> None:
    for campo in ("acordo", "pedido_confirmado"):
        o = decidir(_situacao(ficha=_ficha_completa(), proposta_apresentada=True, **{campo: True}))
        assert o.passo is Passo.NENHUM
        assert o.motivo is None


# --- spec 077: a oferta vem antes da ficha -------------------------------------------------------


@pytest.mark.parametrize(
    ("campos", "passo", "motivo"),
    [
        ({}, Passo.NENHUM, MotivoSemPergunta.PROPOSTA),
        ({"oferta_no_ar": True}, Passo.ACEITA_OFERTA, None),
        ({"oferta_no_ar": True, "proposta_apresentada": True}, Passo.ACEITA_OFERTA, None),
        (
            {"oferta_no_ar": True, "oferta_aceita": True},
            Passo.NENHUM,
            MotivoSemPergunta.PROPOSTA,
        ),
        (
            {"oferta_no_ar": True, "oferta_aceita": True, "proposta_apresentada": True},
            Passo.NENHUM,
            MotivoSemPergunta.PROPOSTA,
        ),
        ({"ficha_mostrada": True}, Passo.FICHA_CORRETA, None),
        ({"ficha_mostrada": True, "oferta_no_ar": True}, Passo.FICHA_CORRETA, None),
        ({"oferta_no_ar": True, "acordo": True}, Passo.NENHUM, None),
        ({"ficha_mostrada": True, "pedido_confirmado": True}, Passo.NENHUM, None),
    ],
)
def test_ficha_completa_oferta_antes_da_ficha(
    campos: dict[str, bool], passo: Passo, motivo: MotivoSemPergunta | None
) -> None:
    o = decidir(_situacao(ficha=_ficha_completa(), **campos))
    assert (o.passo, o.motivo) == (passo, motivo)
    assert o.alternativas == ()


def test_campos_da_oferta_nascem_falsos() -> None:
    s = _situacao()
    assert (s.oferta_no_ar, s.oferta_aceita, s.ficha_mostrada) == (False, False, False)


def test_oferta_no_ar_pergunta_se_prossegue() -> None:
    """Spec 077 (2026-12-22): a pergunta da oferta substitui "Fechamos assim?"."""
    o = decidir(_situacao(ficha=_ficha_completa(), oferta_no_ar=True))
    assert o.pergunta_modelo == "Vamos prosseguir com essa oferta?"
    assert texto_do_objetivo(o).startswith("OBJETIVO DO TURNO: saber se o cliente aceita a oferta")


def test_chamar_a_proposta_pode_devolver_a_oferta() -> None:
    texto = texto_do_objetivo(decidir(_situacao(ficha=_ficha_completa())))
    assert texto.startswith("OBJETIVO DO TURNO: a ficha está completa: chame calcular_proposta")
    assert "ou a oferta do valor, se for o que ela devolver" in texto


@pytest.mark.parametrize(
    ("ficha", "passo"),
    [
        (
            Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")),
            Passo.CAPACIDADE,
        ),
        (
            Ficha().com_interesse(
                modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(256)
            ),
            Passo.COR,
        ),
        (
            Ficha().com_interesse(
                modelo=ModeloAparelho.de("iPhone 16"), capacidade=Capacidade(256), cor="Preto"
            ),
            Passo.ESCOLHER_OPCAO,
        ),
    ],
)
def test_passo_de_estoque_da_ficha_sem_consulta_manda_consultar_antes(
    ficha: Ficha, passo: Passo
) -> None:
    o = decidir(_situacao(ficha=ficha, estoque_consultado=False))
    assert o.passo is passo
    texto = texto_do_objetivo(o)
    assert "chame consultar_estoque com o que o cliente já disse" in texto
    assert "a pergunta vem das opções que ela devolver" in texto
    # com o estoque ja consultado, a orientacao some
    ja = decidir(_situacao(ficha=ficha, estoque_consultado=True))
    assert "consultar_estoque" not in texto_do_objetivo(ja)


def test_passo_de_estoque_vindo_de_candidato_nao_manda_consultar() -> None:
    cap = Candidato(Passo.CAPACIDADE, "estoque")
    o = decidir(_situacao(candidatos=(cap,), estoque_consultado=False))
    assert "consultar_estoque" not in texto_do_objetivo(o)


# --- opcoes sugeridas pela ferramenta (eval real de 2026-12-17) ------------------------------


def test_opcoes_sugeridas_viram_orientacao_de_oferecer_todas() -> None:
    """Eval real de 2026-12-17 (`cenario_retirada_loja_fechada_t4`): sem a orientacao "ofereca
    estas opcoes" que o `agendar_retirada` dava antes, a IA omitiu uma das sugestoes da loja."""
    c = Candidato(
        Passo.HORARIO_RETIRADA,
        "agendar_retirada",
        {"opcoes": "sábado, 21/11; segunda, 23/11; terça, 24/11"},
    )
    o = decidir(_situacao(candidatos=(c,)))
    texto = texto_do_objetivo(o)
    assert o.passo is Passo.HORARIO_RETIRADA
    assert "Ofereça todas estas opções" in texto
    assert "terça, 24/11" in texto


# --- o que a ficha ja resolveu nao vira objetivo (EQ-389, revisao do PR #490, 2026-12-17) ---------

_CAPACIDADE = Candidato(Passo.CAPACIDADE, "estoque")
_COR = Candidato(Passo.COR, "estoque", {"cores": "Branco, Azul"})


def _ficha_com(**interesse: object) -> Ficha:
    return Ficha().com_interesse(**interesse)


@pytest.mark.parametrize(
    ("candidato", "ficha"),
    [
        (_COR, _ficha_com(sku_estoque_confirmado="IP17P-256-AZUL", cor="Azul")),
        (
            Candidato(Passo.ESCOLHER_OPCAO, "estoque", {"opcoes": "a, b"}),
            _ficha_com(sku_estoque_confirmado="IP17P-256-AZUL"),
        ),
        (_CAPACIDADE, _ficha_com(capacidade=Capacidade(256))),
        (
            _CAPACIDADE,
            _ficha_com(sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE})),
        ),
        (Candidato(Passo.CONDICAO, "estoque"), _ficha_com(condicao=Condicao.SEMINOVO)),
        (Candidato(Passo.CONDICAO, "estoque"), _ficha_com(sku_estoque_confirmado="X")),
        (_EQUIVALENTE_DO_17, _ficha_com(modelo=ModeloAparelho.de("iPhone 16"))),
        (Candidato(Passo.USO, "gancho"), Ficha().com(uso="trabalho")),
        (Candidato(Passo.MODELO, "ficha"), _ficha_com(modelo=ModeloAparelho.de("iPhone 16"))),
        (Candidato(Passo.DATA, "estoque"), Ficha().com(data_prevista_compra=date(2026, 12, 20))),
        (Candidato(Passo.TROCA, "estoque"), Ficha().com(tem_troca=False)),
        (Candidato(Passo.USADO_MODELO, "ficha"), Ficha().com(tem_troca=False)),
        (
            Candidato(Passo.USADO_BATERIA, "ficha"),
            Ficha().com(tem_troca=True).com_usado(bateria_pct=88),
        ),
        (
            Candidato(Passo.PAGAMENTO_TIPO, "ficha"),
            Ficha().com_pagamento(tipo=TipoPagamento.PIX),
        ),
        (
            Candidato(Passo.PAGAMENTO_PARCELAS, "ficha"),
            Ficha().com_pagamento(tipo=TipoPagamento.PIX),
        ),
        (
            Candidato(Passo.PAGAMENTO_ENTRADA, "ficha"),
            Ficha().com_pagamento(tipo=TipoPagamento.PIX),
        ),
    ],
)
def test_ja_resolvido_pela_ficha(candidato: Candidato, ficha: Ficha) -> None:
    assert modulo.ja_resolvido(candidato, ficha) is True


@pytest.mark.parametrize(
    "candidato",
    [
        _COR,
        _CAPACIDADE,
        Candidato(Passo.CONDICAO, "estoque"),
        EQUIVALENTE,
        Candidato(Passo.USO, "gancho"),
        Candidato(Passo.DATA, "estoque"),
        Candidato(Passo.TROCA, "estoque"),
        Candidato(Passo.PAGAMENTO_TIPO, "ficha"),
    ],
)
def test_nao_resolvido_com_a_ficha_vazia(candidato: Candidato) -> None:
    assert modulo.ja_resolvido(candidato, Ficha()) is False


@pytest.mark.parametrize(
    "passo",
    [
        Passo.ACEITA_OFERTA,
        Passo.HORARIO_RETIRADA,
        Passo.FICHA_CORRETA,
        Passo.VALOR_CONCORRENTE,
        Passo.ACEITA_COR,
        Passo.ENTREGA,
        Passo.NENHUM,
    ],
)
def test_passo_sem_relacao_com_a_ficha_nunca_e_resolvido(passo: Passo) -> None:
    assert modulo.ja_resolvido(Candidato(passo, "x"), _ficha_completa()) is False


def test_adiado_resolvido_pela_ficha_cai_e_o_decisor_segue() -> None:
    """Caso da revisao: a cor adiada atras do nome; o cliente escolheu e o sku saiu confirmado."""
    ficha = _ficha_so_falta_data()
    o = decidir(_situacao(adiado=_COR, ficha=ficha))
    assert o.passo is Passo.DATA
    assert o.adiado is None


def test_adiado_resolvido_nao_fica_guardado_atras_do_nome() -> None:
    ficha = _ficha_so_falta_data()
    o = decidir(_situacao(adiado=_COR, ficha=ficha, nome_conhecido=False))
    assert o.passo is Passo.NOME
    assert o.adiado is None


def test_equivalente_adiado_cai_quando_o_cliente_escolhe_outro_modelo() -> None:
    ficha = _ficha_com(modelo=ModeloAparelho.de("iPhone 16"))
    o = decidir(_situacao(adiado=_EQUIVALENTE_DO_17, ficha=ficha))
    assert o.passo is not Passo.OFERECER_EQUIVALENTE
    assert o.adiado is None


def test_regra_4_ignora_candidato_de_ferramenta_ja_resolvido_na_mesma_rodada() -> None:
    """Duas ferramentas na rodada: a 1a deu CAPACIDADE, a 2a gravou a capacidade na ficha. O
    ultimo candidato util (a cor) vale; CAPACIDADE nao volta."""
    ficha = _ficha_com(capacidade=Capacidade(256))
    o = decidir(_situacao(ficha=ficha, candidatos=(_COR, _CAPACIDADE)))
    assert o.passo is Passo.COR
    o2 = decidir(_situacao(ficha=ficha, candidatos=(_CAPACIDADE,)))
    assert o2.passo is not Passo.CAPACIDADE


def test_candidato_resolvido_nao_vira_adiado_do_nome() -> None:
    ficha = _ficha_com(capacidade=Capacidade(256))
    o = decidir(_situacao(ficha=ficha, nome_conhecido=False, candidatos=(_CAPACIDADE,)))
    assert o.passo is Passo.NOME
    assert o.adiado is None


def test_parada_continua_valendo_mesmo_com_candidato_resolvido() -> None:
    parada = Candidato(Passo.NENHUM, "handoff", motivo=MotivoSemPergunta.HANDOFF)
    o = decidir(
        _situacao(ficha=_ficha_com(capacidade=Capacidade(256)), candidatos=(parada, _CAPACIDADE))
    )
    assert o.passo is Passo.NENHUM
    assert o.motivo is MotivoSemPergunta.HANDOFF


# --- equivalente x modelo pedido (revisao do PR #490, rodada 2) ------------------------------

_PEDIDO_17 = Candidato(
    Passo.OFERECER_EQUIVALENTE, "estoque", {"modelo": "iPhone 16 Pro", "pedido": "iPhone 17 Pro"}
)


def test_equivalente_nao_cai_com_o_modelo_pedido_na_ficha() -> None:
    """Revisao do PR #490 (rodada 2, 2026-12-17): o `consultar_estoque` grava o iPhone conhecido
    que a loja nao tem antes de oferecer o equivalente; esse modelo na ficha nao e uma escolha."""
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 17 Pro"))
    assert not ja_resolvido(_PEDIDO_17, ficha)
    o = decidir(_situacao(ficha=ficha, candidatos=(_PEDIDO_17,)))
    assert o.passo is Passo.OFERECER_EQUIVALENTE
    assert "pedido" not in texto_do_objetivo(o)


def test_equivalente_com_o_modelo_pedido_fica_adiado_atras_do_nome() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 17 Pro"))
    o = decidir(_situacao(ficha=ficha, nome_conhecido=False, adiado=_PEDIDO_17))
    assert o.passo is Passo.NOME
    assert o.adiado == _PEDIDO_17


def test_equivalente_cai_quando_o_cliente_escolhe_outro_aparelho() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15"))
    assert ja_resolvido(_PEDIDO_17, ficha)


def test_equivalente_nao_cai_com_o_aparelho_que_ja_estava_na_ficha() -> None:
    """Revisao do PR #490 (rodada 3): o modelo que ja estava na ficha quando a oferta nasceu nao e
    uma escolha nova; so um terceiro aparelho derruba o equivalente."""
    oferta = Candidato(
        Passo.OFERECER_EQUIVALENTE,
        "estoque",
        {"modelo": "iPhone 16 Pro", "pedido": "Galaxy S24 Ultra", "na_ficha": "iPhone 16"},
    )
    assert not ja_resolvido(oferta, Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16")))
    assert ja_resolvido(oferta, Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 15")))
    assert "na_ficha" not in texto_do_objetivo(decidir(_situacao(candidatos=(oferta,))))


def test_horario_da_retirada_com_opcoes_pergunta_qual_das_opcoes() -> None:
    """Eval real de 2026-12-17 (spec 054, `cenario_retirada_loja_fechada_t4`): com as opcoes que o
    `agendar_retirada` sugeriu, a pergunta "Qual horario fica bom?" levava a IA a perguntar em
    aberto; a pergunta-modelo passa a ser qual das opcoes o cliente prefere."""
    c = Candidato(
        Passo.HORARIO_RETIRADA, "agendar_retirada", {"opcoes": "sábado, 21/11; segunda, 23/11"}
    )
    o = decidir(_situacao(candidatos=(c,)))
    assert o.pergunta_modelo is not None and "dessas opções" in o.pergunta_modelo
    sem = decidir(_situacao(candidatos=(Candidato(Passo.HORARIO_RETIRADA, "agendar_retirada"),)))
    assert sem.pergunta_modelo == "Qual horário fica bom para você retirar?"


# --- o pedido que o cliente escreveu antes de dizer o nome (EQ-435) --------------------------

_PEDIDO = "boa noite, quanto ta o iphone 17 pro max?"


def test_pedido_pendente_vai_no_detalhe_do_objetivo_do_modelo() -> None:
    """Caso real de 2026-12-17: a abertura respondeu a 1a mensagem sem registrar nada; no turno
    seguinte o objetivo nao pode mandar perguntar o aparelho que o cliente ja disse."""
    o = decidir(_situacao(pedido_pendente=_PEDIDO))
    assert o.passo is Passo.MODELO
    assert o.detalhe["ja_escreveu"] == _PEDIDO
    texto = texto_do_objetivo(o)
    assert f"ele já escreveu: «{_PEDIDO}»" in texto
    assert "registre" in texto


def test_sem_pedido_pendente_o_objetivo_do_modelo_e_o_de_sempre() -> None:
    o = decidir(_situacao())
    assert "ja_escreveu" not in o.detalhe
    assert texto_do_objetivo(o).startswith(
        "OBJETIVO DO TURNO: saber qual aparelho o cliente procura."
    )


def test_pedido_pendente_so_conta_no_passo_do_modelo() -> None:
    o = decidir(_situacao(ficha=_ficha_so_falta_data(), pedido_pendente=_PEDIDO))
    assert o.passo is Passo.DATA
    assert "ja_escreveu" not in o.detalhe


# --- a opcao unica oferecida (spec 059, EQ-460) -----------------------------------------------

_OPCAO_UNICA = Candidato(
    Passo.ACEITA_OPCAO_UNICA,
    "estoque",
    {
        "opcao": "iPhone 17 Pro Max de 256GB na cor Azul intenso",
        "sku": "IP17PM-256-AZUL",
        "pedido": "iPhone 17 Pro Max",
    },
)


def test_aceita_opcao_unica_pergunta_se_serve() -> None:
    """Caso de 2026-12-17: o cliente pediu so o modelo e a loja tem uma opcao: o objetivo e
    oferecer e perguntar se serve, sem tratar como escolha."""
    o = decidir(_situacao(candidatos=(_OPCAO_UNICA,)))
    assert o.passo is Passo.ACEITA_OPCAO_UNICA
    assert o.pergunta_modelo == "Serve pra você?"
    texto = texto_do_objetivo(o)
    assert "iPhone 17 Pro Max de 256GB na cor Azul intenso" in texto
    assert '"Serve pra você?"' in texto


def test_aceita_opcao_unica_resolvida_com_sku() -> None:
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 17 Pro Max"), sku_estoque_confirmado="IP17PM-256-AZUL"
    )
    assert ja_resolvido(_OPCAO_UNICA, ficha)
    o = decidir(_situacao(ficha=ficha, candidatos=(_OPCAO_UNICA,)))
    assert o.passo is not Passo.ACEITA_OPCAO_UNICA


def test_aceita_opcao_unica_resolvida_com_o_modelo_mudado() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert ja_resolvido(_OPCAO_UNICA, ficha)


def test_aceita_opcao_unica_nao_resolvida_com_o_mesmo_modelo_sem_sku() -> None:
    ficha = Ficha().com_interesse(modelo=ModeloAparelho.de("iPhone 17 Pro Max"))
    assert not ja_resolvido(_OPCAO_UNICA, ficha)
    assert not ja_resolvido(_OPCAO_UNICA, Ficha())


def test_aceita_opcao_unica_adiada_cai_quando_ele_aceita() -> None:
    ficha = _ficha_so_falta_data()
    o = decidir(_situacao(adiado=_OPCAO_UNICA, ficha=ficha))
    assert o.passo is Passo.DATA
    assert o.adiado is None


def test_orcamento_resolvido_com_orcamento_max() -> None:
    """EQ-464: quem ja disse o valor nao ouve a pergunta do orcamento de novo."""
    candidato = Candidato(Passo.ORCAMENTO, "so_marca")
    assert ja_resolvido(candidato, Ficha().com(orcamento_max=Dinheiro(Decimal("3000")))) is True
    assert ja_resolvido(candidato, Ficha()) is False


def test_orcamento_dito_derruba_o_candidato_do_orcamento_no_decisor() -> None:
    candidato = Candidato(Passo.ORCAMENTO, "so_marca")
    ficha = Ficha().com(orcamento_max=Dinheiro(Decimal("3000")))
    assert decidir(_situacao(ficha=ficha, candidatos=(candidato,))).passo is not Passo.ORCAMENTO
    # sem orcamento e com o uso ja perguntado, a pergunta do orcamento vale (spec 063)
    assert decidir(_situacao(candidatos=(candidato,), uso_perguntado=True)).passo is Passo.ORCAMENTO
