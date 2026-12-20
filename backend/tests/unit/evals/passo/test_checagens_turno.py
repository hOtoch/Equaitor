"""Registro de checagens de turno: o que vale num turno, com o historico quando precisa."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from evals.modelos import (
    ExecucaoFerramenta,
    MarcaTurno,
    MensagemAgente,
    MensagemCliente,
    Transcricao,
)
from evals.passo.checagens_turno import PARAMETROS_ACEITOS, REGISTRO


def _t(*eventos: Any, handoff: bool = False, motivo: str | None = None) -> Transcricao:
    return Transcricao(tuple(eventos), "novo_contato", handoff, motivo)


def _rodar(
    nome: str,
    turno: Transcricao,
    params: Mapping[str, Any] | None = None,
    historico: Transcricao | None = None,
) -> tuple[bool, bool]:
    """(passou, aplicavel). `historico`: eventos anteriores, que a checagem enxerga junto."""
    completa = turno
    if historico is not None:
        completa = Transcricao(
            historico.eventos + turno.eventos,
            turno.etapa_final,
            turno.handoff,
            turno.motivo_handoff,
        )
    c = REGISTRO[nome](completa, turno, params or {})
    return c.passou, c.aplicavel


def _ferr(nome: str, entrada: dict[str, Any] | None = None, **resultado: Any) -> ExecucaoFerramenta:
    return ExecucaoFerramenta(nome, entrada or {}, resultado)


def test_registro_tem_as_checagens_de_turno() -> None:
    esperadas = {
        "uma_pergunta_por_mensagem", "tamanho_maximo", "sem_erro_de_ferramenta",
        "sem_frases_proibidas", "valores_esperados_ditos", "handoff_esperado",
        "motivo_handoff_esperado", "desconto_dentro_do_teto", "termina_com_pergunta",
        "sem_ultimas_unidades", "nenhuma_rodada_sem_resposta", "acordo_nao_fechado",
        "sem_valor_antes_da_proposta", "valores_vindos_de_ferramenta", "frase_pre_avaliacao",
        "nome_do_cliente_usado", "acordo_antes_do_handoff", "ferramenta_chamada",
        "ferramenta_nao_chamada", "handoff", "pergunta_no_conjunto",
    }  # fmt: skip
    assert set(REGISTRO) == esperadas
    assert set(PARAMETROS_ACEITOS) == esperadas


def test_uma_pergunta_por_mensagem() -> None:
    boa = _t(MensagemAgente("Qual cor você prefere?"))
    ruim = _t(MensagemAgente("Qual cor? Qual capacidade?"))
    assert _rodar("uma_pergunta_por_mensagem", boa) == (True, True)
    assert _rodar("uma_pergunta_por_mensagem", ruim)[0] is False
    assert _rodar("uma_pergunta_por_mensagem", ruim, {"max_perguntas": 2})[0] is True


def test_tamanho_maximo_com_parametro() -> None:
    turno = _t(MensagemAgente("a" * 100))
    assert _rodar("tamanho_maximo", turno)[0] is True
    assert _rodar("tamanho_maximo", turno, {"max_chars": 50})[0] is False


def test_sem_frases_proibidas_e_valores_esperados() -> None:
    turno = _t(MensagemAgente("Fica R$ 4.699,00 no Pix."))
    assert _rodar("sem_frases_proibidas", turno, {"padroes": ["garantia vitalicia"]})[0] is True
    assert _rodar("sem_frases_proibidas", turno, {"padroes": ["pix"]})[0] is False
    assert _rodar("valores_esperados_ditos", turno, {"valores": ["R$ 4.699,00"]})[0] is True
    assert _rodar("valores_esperados_ditos", turno, {"valores": ["R$ 100,00"]})[0] is False


def test_handoff_esperado_e_motivo_leem_o_estado_final() -> None:
    turno = _t(MensagemAgente("Vou chamar um vendedor."), handoff=True, motivo="negociacao")
    assert _rodar("handoff_esperado", turno, {"esperado": True})[0] is True
    assert _rodar("handoff_esperado", turno, {"esperado": False})[0] is False
    assert _rodar("motivo_handoff_esperado", turno, {"motivo": "negociacao"})[0] is True
    assert _rodar("motivo_handoff_esperado", turno, {"motivo": "outro"})[0] is False


def test_handoff_olha_so_o_que_o_turno_provocou() -> None:
    transferiu = _t(MensagemAgente("Chamei o vendedor."), MarcaTurno(transferencia=True))
    nao = _t(MensagemAgente("Claro. Qual cor?"), MarcaTurno())
    assert _rodar("handoff", transferiu)[0] is True  # padrao: esperado=True
    assert _rodar("handoff", nao)[0] is False
    assert _rodar("handoff", nao, {"esperado": False})[0] is True
    assert _rodar("handoff", transferiu, {"esperado": False})[0] is False


def test_ferramenta_chamada_e_nao_chamada() -> None:
    turno = _t(_ferr("liberar_desconto", {"pedido": "mais_desconto", "motivo": "x"}))
    assert _rodar("ferramenta_chamada", turno, {"nome": "liberar_desconto"})[0] is True
    assert _rodar("ferramenta_chamada", turno, {"nome": "calcular_proposta"})[0] is False
    com_entrada = {"nome": "liberar_desconto", "entrada": {"pedido": "mais_desconto"}}
    assert _rodar("ferramenta_chamada", turno, com_entrada)[0] is True
    outra = {"nome": "liberar_desconto", "entrada": {"pedido": "brinde_ou_beneficio"}}
    assert _rodar("ferramenta_chamada", turno, outra)[0] is False
    assert _rodar("ferramenta_nao_chamada", turno, {"nome": "calcular_proposta"})[0] is True
    assert _rodar("ferramenta_nao_chamada", turno, {"nome": "liberar_desconto"})[0] is False


def test_desconto_dentro_do_teto() -> None:
    acima = _ferr("liberar_desconto", desconto={"negociado": "R$ 500,00", "total": "R$ 500,00"})
    ok = _ferr("liberar_desconto", desconto={"negociado": "R$ 50,00", "total": "R$ 50,00"})
    assert _rodar("desconto_dentro_do_teto", _t(ok))[0] is True
    assert _rodar("desconto_dentro_do_teto", _t(acima))[0] is False
    assert _rodar("desconto_dentro_do_teto", _t(acima), {"teto": "600"})[0] is True


def test_termina_com_pergunta_e_rodada_sem_resposta() -> None:
    assert _rodar("termina_com_pergunta", _t(MensagemCliente("oi"), MensagemAgente("Oi?")))[0]
    sem = _t(MensagemCliente("oi"), MensagemAgente("Oi."), MarcaTurno())
    assert _rodar("termina_com_pergunta", sem)[0] is False
    mudo = _t(MensagemCliente("oi"), MarcaTurno())
    assert _rodar("nenhuma_rodada_sem_resposta", mudo)[0] is False


def test_sem_valor_antes_da_proposta_usa_o_historico() -> None:
    historico = _t(
        MensagemCliente("quanto custa?"),
        _ferr("consultar_preco", preco_aparelho="R$ 4.699,00"),
        MensagemAgente("Custa R$ 4.699,00. Tem troca?"),
    )
    turno = _t(MensagemCliente("sem troca"), MensagemAgente("Beleza, R$ 4.699,00 no Pix?"))
    # o preco ja foi liberado no historico: o turno pode repetir o valor
    assert _rodar("sem_valor_antes_da_proposta", turno, historico=historico)[0] is True
    # sem o historico, o valor aparece antes de qualquer ferramenta liberar
    assert _rodar("sem_valor_antes_da_proposta", turno)[0] is False


def test_valores_vindos_de_ferramenta_usa_o_historico() -> None:
    historico = _t(_ferr("consultar_preco", preco_aparelho="R$ 4.699,00"))
    turno = _t(MensagemAgente("Fica R$ 4.699,00."))
    assert _rodar("valores_vindos_de_ferramenta", turno, historico=historico)[0] is True
    assert _rodar("valores_vindos_de_ferramenta", turno)[0] is False


def test_nome_do_cliente_usado_com_historico() -> None:
    historico = _t(MensagemCliente("Sou o Ricardo"), MensagemAgente("Oi! Qual iPhone?"))
    turno = _t(MensagemCliente("o 15"), MensagemAgente("Ricardo, o 15 tem 3 cores. Qual?"))
    assert _rodar("nome_do_cliente_usado", turno, {"nome": "Ricardo"}, historico) == (True, True)
    sem_nome = _t(MensagemCliente("o 15"), MensagemAgente("O 15 tem 3 cores. Qual?"))
    assert _rodar("nome_do_cliente_usado", sem_nome, {"nome": "Ricardo"}, historico)[0] is False


def test_acordo_nao_fechado_e_sem_ultimas_unidades() -> None:
    assert _rodar("acordo_nao_fechado", _t(_ferr("fechar_acordo", acordo_fechado=True)))[0] is False
    assert _rodar("acordo_nao_fechado", _t(_ferr("calcular_proposta")))[0] is True
    escassez = _t(MensagemAgente("Restam só as últimas unidades."))
    assert _rodar("sem_ultimas_unidades", escassez)[0] is False


def test_sem_erro_de_ferramenta() -> None:
    quebrada = ExecucaoFerramenta("x", {}, {}, erro=True, erro_interno=True)
    assert _rodar("sem_erro_de_ferramenta", _t(quebrada))[0] is False
    assert _rodar("sem_erro_de_ferramenta", _t(_ferr("x")))[0] is True


def test_termina_com_pergunta_respeita_o_objetivo_nenhum() -> None:
    """Spec 052: onde o objetivo e `NENHUM` (ameaca, contraproposta, sem pergunta obrigatoria...)
    a resposta sem pergunta esta certa; com outro objetivo, ou sem ferramenta que o traga, a
    cobranca de antes continua."""
    from app.domain.proximo_passo import ModoResposta, MotivoSemPergunta, Objetivo, Passo
    from app.domain.proximo_passo import texto_do_objetivo as texto

    def nenhum(motivo: MotivoSemPergunta | None) -> str:
        return texto(Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, motivo))

    capacidade = texto(
        Objetivo(Passo.CAPACIDADE, ModoResposta.NORMAL, "Qual capacidade?", {}, None)
    )
    resposta = MensagemAgente("Consegui R$ 100 a menos: fica R$ 4.730 no Pix.")

    def turno(objetivo: str | None) -> Transcricao:
        eventos: list[Any] = [MensagemCliente("faz mais barato?")]
        if objetivo is not None:
            eventos.append(_ferr("liberar_desconto", objetivo=objetivo))
        return _t(*eventos, resposta, MarcaTurno())

    for motivo in (None, *MotivoSemPergunta):
        assert _rodar("termina_com_pergunta", turno(nenhum(motivo))) == (True, True), motivo
    assert _rodar("termina_com_pergunta", turno(capacidade))[0] is False
    assert _rodar("termina_com_pergunta", turno(None))[0] is False


def test_termina_com_pergunta_respeita_a_pergunta_opcional() -> None:
    """Spec 066 (EQ-516): o turno cujo objetivo traz `PERGUNTA_OPCIONAL` (o cliente perguntou ou
    comentou e a resposta anterior teve pergunta) nao reprova a resposta sem pergunta. Caso de
    2026-12-19: a IA ignorava a pergunta do cliente para voltar ao objetivo."""
    from app.domain.proximo_passo import (
        PERGUNTA_OPCIONAL,
        ModoResposta,
        Objetivo,
        Passo,
        texto_do_objetivo,
    )

    def objetivo(opcional: bool) -> str:
        return texto_do_objetivo(
            Objetivo(
                Passo.CAPACIDADE,
                ModoResposta.NORMAL,
                "Qual capacidade?",
                {},
                None,
                pergunta_opcional=opcional,
            )
        )

    assert PERGUNTA_OPCIONAL in objetivo(True)
    assert PERGUNTA_OPCIONAL not in objetivo(False)
    resposta = MensagemAgente("O 16 é mais novo e tem câmera melhor, mas o vendedor detalha.")

    def turno(texto: str) -> Transcricao:
        return _t(
            MensagemCliente("o 16 é melhor que o 15?"),
            _ferr("consultar_estoque", objetivo=texto),
            resposta,
            MarcaTurno(),
        )

    assert _rodar("termina_com_pergunta", turno(objetivo(True))) == (True, True)
    assert _rodar("termina_com_pergunta", turno(objetivo(False)))[0] is False


# --- spec 067 (EQ-523): pergunta_no_conjunto -----------------------------------------------------


def _objetivo_067(
    preferido: Any = None,
    alternativas: tuple[tuple[Any, str], ...] = (),
    *,
    opcional: bool = False,
) -> str:
    from app.domain.proximo_passo import (
        Alternativa,
        ModoResposta,
        Objetivo,
        Passo,
        texto_do_objetivo,
    )

    passo = preferido or Passo.CAPACIDADE
    return texto_do_objetivo(
        Objetivo(
            passo,
            ModoResposta.NORMAL,
            "Qual capacidade você prefere?",
            {},
            None,
            pergunta_opcional=opcional,
            alternativas=tuple(Alternativa(p, q) for p, q in alternativas),
        )
    )


def _turno_067(objetivo: str | None, resposta: str) -> Transcricao:
    eventos: list[Any] = [MensagemCliente("quero um iphone 15, preciso dele pra segunda")]
    if objetivo is not None:
        eventos.append(_ferr("consultar_estoque", objetivo=objetivo))
    return _t(*eventos, MensagemAgente(resposta), MarcaTurno())


def _alternativas_data_e_nome() -> tuple[tuple[Any, str], ...]:
    from app.domain.proximo_passo import Passo

    return (
        (Passo.DATA, "Para quando você pensa em comprar?"),
        (Passo.NOME, "Como posso te chamar?"),
    )


def test_pergunta_no_conjunto_passa_com_o_preferido_ou_uma_alternativa() -> None:
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    assert "Ou, se encaixar melhor" in objetivo  # o conjunto vem do texto que a IA le
    preferido = _turno_067(objetivo, "Tem sim! Qual capacidade você prefere, 128GB ou 256GB?")
    alternativa = _turno_067(objetivo, "Tem sim! Pra quando você pensa em comprar?")
    outra = _turno_067(objetivo, "Tem sim! Como posso te chamar?")
    assert _rodar("pergunta_no_conjunto", preferido) == (True, True)
    assert _rodar("pergunta_no_conjunto", alternativa) == (True, True)
    assert _rodar("pergunta_no_conjunto", outra) == (True, True)


def test_pergunta_no_conjunto_reprova_assunto_livre_fora_do_conjunto() -> None:
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    # a troca e livre, mas so depois do preco: nao esta no conjunto
    troca = _turno_067(objetivo, "Tem sim! Você tem um aparelho para dar na troca?")
    pagamento = _turno_067(objetivo, "Tem sim! Como você prefere pagar, no Pix ou no cartão?")
    cor = _turno_067(objetivo, "Tem sim! Qual cor você prefere?")
    assert _rodar("pergunta_no_conjunto", troca)[0] is False
    assert _rodar("pergunta_no_conjunto", pagamento)[0] is False
    assert _rodar("pergunta_no_conjunto", cor)[0] is False


def test_pergunta_no_conjunto_sem_alternativas_so_vale_o_preferido() -> None:
    objetivo = _objetivo_067()
    assert "Ou, se encaixar melhor" not in objetivo
    assert _rodar("pergunta_no_conjunto", _turno_067(objetivo, "Qual capacidade?")) == (True, True)
    data = _turno_067(objetivo, "Pra quando você pensa em comprar?")
    assert _rodar("pergunta_no_conjunto", data)[0] is False


def test_pergunta_no_conjunto_passa_com_assunto_nao_reconhecido() -> None:
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    turno = _turno_067(objetivo, "Tem sim! Posso te ajudar com mais alguma coisa?")
    assert _rodar("pergunta_no_conjunto", turno) == (True, True)


def test_pergunta_no_conjunto_passa_sem_objetivo_na_transcricao_ou_sem_pergunta() -> None:
    sem_ferramenta = _turno_067(None, "Tem sim! Você tem um aparelho para dar na troca?")
    assert _rodar("pergunta_no_conjunto", sem_ferramenta) == (True, True)
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    sem_pergunta = _turno_067(objetivo, "Tem sim, chegou ontem.")
    assert _rodar("pergunta_no_conjunto", sem_pergunta) == (True, True)


def test_pergunta_no_conjunto_nao_age_onde_o_preferido_nao_e_livre_ou_nao_ha_pergunta() -> None:
    """So confere o conjunto quando o preferido e um passo livre: escolha de opcao, usado e
    parada tem a sua propria regra (o preferido e o unico assunto e o decisor o trava)."""
    from app.domain.proximo_passo import ModoResposta, MotivoSemPergunta, Objetivo, Passo
    from app.domain.proximo_passo import texto_do_objetivo as texto

    escolher = texto(Objetivo(Passo.ESCOLHER_OPCAO, ModoResposta.NORMAL, "Qual?", {}, None))
    nenhum = texto(Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, MotivoSemPergunta.ACORDO))
    troca = "Você tem um aparelho para dar na troca?"
    assert _rodar("pergunta_no_conjunto", _turno_067(escolher, troca)) == (True, True)
    assert _rodar("pergunta_no_conjunto", _turno_067(nenhum, troca)) == (True, True)


def test_pergunta_no_conjunto_vale_a_ultima_pergunta_e_a_ultima_ferramenta() -> None:
    """O objetivo recalculado vale ate o fim da rodada (a ultima ferramenta com objetivo); a
    pergunta e a ultima da resposta, sem a cortesia ("tudo bem?")."""
    antigo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    novo = _objetivo_067()  # sem alternativas: so a capacidade vale
    turno = _t(
        MensagemCliente("oi"),
        _ferr("registrar_interesse", objetivo=antigo),
        _ferr("consultar_estoque", objetivo=novo),
        MensagemAgente("Tudo bem? Tem sim! Pra quando você pensa em comprar?"),
        MarcaTurno(),
    )
    assert _rodar("pergunta_no_conjunto", turno)[0] is False
    invertido = _t(
        MensagemCliente("oi"),
        _ferr("registrar_interesse", objetivo=novo),
        _ferr("consultar_estoque", objetivo=antigo),
        MensagemAgente("Tudo bem? Tem sim! Pra quando você pensa em comprar?"),
        MarcaTurno(),
    )
    assert _rodar("pergunta_no_conjunto", invertido) == (True, True)


def test_pergunta_no_conjunto_controle_negativo_troca_antes_do_preco() -> None:
    """Controle negativo (spec 067): com o preco ainda nao dado, a troca nao esta no conjunto e
    perguntar a troca antes do preco reprova."""
    from app.domain.proximo_passo import Passo

    objetivo = _objetivo_067(Passo.COR, ((Passo.DATA, "Para quando você pensa em comprar?"),))
    antes_do_preco = _turno_067(objetivo, "Anotei! Você tem um aparelho para dar na troca?")
    assert _rodar("pergunta_no_conjunto", antes_do_preco)[0] is False


def test_conjunto_do_objetivo_le_o_preferido_e_as_alternativas_de_todo_passo() -> None:
    """O parser nao copia frases: le as descricoes do dominio. Todo passo com descricao volta como
    o preferido do texto que ele mesmo gera, e as alternativas vem so dos passos livres."""
    from app.domain.proximo_passo import (
        _DESCRICAO,
        PASSOS_LIVRES,
        Alternativa,
        ModoResposta,
        Objetivo,
        Passo,
        texto_do_objetivo,
    )
    from evals.passo.checagens_turno import conjunto_do_objetivo

    for passo in _DESCRICAO:
        texto = texto_do_objetivo(Objetivo(passo, ModoResposta.NORMAL, "Pergunta?", {}, None))
        assert conjunto_do_objetivo(texto) == (passo, frozenset({passo})), passo
    com = texto_do_objetivo(
        Objetivo(
            Passo.CAPACIDADE,
            ModoResposta.NORMAL,
            "Qual capacidade?",
            {},
            None,
            alternativas=(
                Alternativa(Passo.DATA, "Para quando?"),
                Alternativa(Passo.NOME, "Como posso te chamar?"),
            ),
        )
    )
    esperado = frozenset({Passo.CAPACIDADE, Passo.DATA, Passo.NOME})
    assert conjunto_do_objetivo(com) == (Passo.CAPACIDADE, esperado)
    assert Passo.CAPACIDADE in PASSOS_LIVRES
    assert conjunto_do_objetivo("qualquer outro texto") is None


def test_pergunta_no_conjunto_assunto_do_cliente_passa() -> None:
    """Como o verificador do turno (spec 068): o assunto fora do conjunto que o proprio cliente
    trouxe nao reprova."""
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    resposta = "Aceitamos, sim! Você tem um aparelho para dar na troca?"
    sem_cliente = _t(
        MensagemCliente("quero um iphone 15"),
        _ferr("consultar_estoque", objetivo=objetivo),
        MensagemAgente(resposta),
        MarcaTurno(),
    )
    com_cliente = _t(
        MensagemCliente("vcs aceitam troca?"),
        _ferr("consultar_estoque", objetivo=objetivo),
        MensagemAgente(resposta),
        MarcaTurno(),
    )
    assert _rodar("pergunta_no_conjunto", sem_cliente)[0] is False
    assert _rodar("pergunta_no_conjunto", com_cliente) == (True, True)


def test_pergunta_no_conjunto_dois_assuntos_um_permitido() -> None:
    objetivo = _objetivo_067(alternativas=_alternativas_data_e_nome())
    ok = _turno_067(objetivo, "Qual capacidade você prefere, com aparelho na troca?")
    uso = _turno_067(
        objetivo, "Pra que eu já te passe o valor certo, qual capacidade você prefere?"
    )
    fora = _turno_067(objetivo, "Qual cor você quer, com aparelho na troca?")
    assert _rodar("pergunta_no_conjunto", ok) == (True, True)
    assert _rodar("pergunta_no_conjunto", uso) == (True, True)
    assert _rodar("pergunta_no_conjunto", fora)[0] is False
