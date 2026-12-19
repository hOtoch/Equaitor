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
        "ferramenta_nao_chamada", "handoff",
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
