"""EstadoAtendimento: imutabilidade, serializacao sem perda e fatos do kanban."""

from __future__ import annotations

import json
from dataclasses import FrozenInstanceError, replace
from datetime import date
from decimal import Decimal

import pytest

from app.application.agente.estado import EstadoAtendimento, estilo_da_resposta, fatos_do_lead
from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.desconto import EstadoDesconto
from app.domain.estilo import FonteEstilo, PoliticaEmoji
from app.domain.ficha import Ficha, TipoPagamento
from app.domain.kanban import FatosDoLead
from app.domain.preferencia import CampoPreferencia
from app.domain.registro import Registro
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho


def _ficha_sem_troca() -> Ficha:
    return (
        Ficha.vazia()
        .com_interesse(
            modelo=ModeloAparelho.de("iPhone 16"),
            capacidade=Capacidade(128),
            cor="Preto",
            sku_estoque_confirmado="SKU-1",
        )
        .com(tem_troca=False)
        .com_pagamento(tipo=TipoPagamento.PIX)
    )


def test_estado_vazio_e_imutavel() -> None:
    estado = EstadoAtendimento()
    assert estado.ficha == Ficha.vazia()
    assert estado.desconto == EstadoDesconto()
    assert not estado.estoque_consultado
    assert not estado.proposta_apresentada
    assert not estado.handoff_solicitado
    assert estado.motivo_handoff is None
    assert estado.ultima_proposta is None
    with pytest.raises(FrozenInstanceError):
        estado.estoque_consultado = True  # type: ignore[misc]


def test_ida_e_volta_do_estado_vazio() -> None:
    estado = EstadoAtendimento()
    assert EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict()))) == estado


def test_ida_e_volta_sem_perda_com_tudo_preenchido() -> None:
    estado = EstadoAtendimento(
        ficha=_ficha_sem_troca().com_usado(bateria_pct=79, outros_defeitos=("fone",)),
        desconto=EstadoDesconto(Dinheiro(Decimal("50.00"))),
        estoque_consultado=True,
        proposta_apresentada=True,
        handoff_solicitado=True,
        motivo_handoff="cliente quer fechar",
        ultima_proposta={"preco": "R$ 4.830,00", "alternativas": [{"parcelas": 12}]},
    )
    # passa por JSON de verdade, como no JSONB
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado


def test_de_dict_tolera_chaves_ausentes() -> None:
    assert EstadoAtendimento.de_dict({}) == EstadoAtendimento()


def test_fatos_do_lead_vazio() -> None:
    assert fatos_do_lead(EstadoAtendimento()) == FatosDoLead()


def test_aparelho_definido_exige_modelo_e_capacidade() -> None:
    so_modelo = Ficha.vazia().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))
    assert not fatos_do_lead(EstadoAtendimento(ficha=so_modelo)).aparelho_definido
    completo = so_modelo.com_interesse(capacidade=Capacidade(128))
    assert fatos_do_lead(EstadoAtendimento(ficha=completo)).aparelho_definido


def test_qualificado_vem_da_trava_de_preco() -> None:
    ficha = _ficha_sem_troca().com(data_prevista_compra=date(2026, 12, 1))
    fatos = fatos_do_lead(EstadoAtendimento(ficha=ficha, estoque_consultado=True))
    assert fatos.qualificado
    assert fatos.estoque_consultado
    assert not fatos.handoff_realizado
    assert not fatos_do_lead(EstadoAtendimento(ficha=_ficha_sem_troca())).qualificado


def test_handoff_solicitado_vira_handoff_realizado() -> None:
    estado = replace(EstadoAtendimento(), handoff_solicitado=True)
    assert fatos_do_lead(estado).handoff_realizado


def test_acordo_comeca_vazio_e_faz_ida_e_volta() -> None:
    assert EstadoAtendimento().acordo is None
    acordo = {"fechado_em": "2026-11-20T15:00:00+00:00", "aparelho": {"sku": "X"}, "pagamento": {}}
    estado = replace(EstadoAtendimento(), acordo=acordo)
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta.acordo == acordo
    assert volta == estado


def test_troca_perguntada_comeca_falsa_e_vai_e_volta() -> None:
    assert EstadoAtendimento().troca_perguntada is False
    estado = EstadoAtendimento(troca_perguntada=True)
    assert EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict()))) == estado
    assert EstadoAtendimento.de_dict({}).troca_perguntada is False


def test_campos_do_plano_b_comecam_no_padrao() -> None:
    estado = EstadoAtendimento()
    assert estado.ia_retornou is False
    assert estado.frase_retorno is None
    assert estado.reavisar_vendedor is False
    assert estado.acordo_avisado is False
    assert estado.brindes_pedidos == ()


def test_campos_do_plano_b_fazem_ida_e_volta() -> None:
    estado = EstadoAtendimento(
        ia_retornou=True,
        frase_retorno="O vendedor está ocupado agora; enquanto isso eu sigo com você.",
        reavisar_vendedor=True,
        acordo_avisado=True,
        brindes_pedidos=("capinha", "fone"),
    )
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado


def test_estado_antigo_le_com_o_padrao_dos_campos_novos() -> None:
    antigo = EstadoAtendimento(handoff_solicitado=True).para_dict()
    for chave in (
        "ia_retornou",
        "frase_retorno",
        "reavisar_vendedor",
        "acordo_avisado",
        "brindes_pedidos",
    ):
        antigo.pop(chave, None)
    lido = EstadoAtendimento.de_dict(antigo)
    assert lido == EstadoAtendimento(handoff_solicitado=True)


def test_acordo_e_handoff_realizado() -> None:
    estado = replace(EstadoAtendimento(), acordo={"fechado_em": "2026-12-04T10:00:00+00:00"})
    assert not estado.handoff_solicitado
    assert fatos_do_lead(estado).handoff_realizado


def test_campos_da_repeticao_comecam_no_padrao() -> None:
    estado = EstadoAtendimento()
    assert estado.perguntas_anteriores == ()
    assert estado.capacidade_ignorada is False


def test_campos_da_repeticao_fazem_ida_e_volta() -> None:
    estado = EstadoAtendimento(perguntas_anteriores=("capacidade", "cor"), capacidade_ignorada=True)
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado
    assert volta.perguntas_anteriores == ("capacidade", "cor")


def test_estado_gravado_antes_da_repeticao_le_com_o_padrao() -> None:
    antigo = EstadoAtendimento(handoff_solicitado=True).para_dict()
    antigo.pop("perguntas_anteriores", None)
    antigo.pop("capacidade_ignorada", None)
    lido = EstadoAtendimento.de_dict(antigo)
    assert lido.perguntas_anteriores == ()
    assert lido.capacidade_ignorada is False
    assert lido == EstadoAtendimento(handoff_solicitado=True)


def test_campos_da_troca_sem_repeticao_comecam_no_padrao() -> None:
    """Spec 015: a estimativa da troca ainda nao foi dita; nao ha resposta anterior da IA."""
    estado = EstadoAtendimento()
    assert estado.estimativa_troca_dita is False
    assert estado.ultima_resposta_ia is None


def test_campos_da_troca_sem_repeticao_fazem_ida_e_volta() -> None:
    estado = EstadoAtendimento(estimativa_troca_dita=True, ultima_resposta_ia="Fechou. R$ 1.050,00")
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado
    assert volta.estimativa_troca_dita is True and volta.ultima_resposta_ia == "Fechou. R$ 1.050,00"


def test_estado_gravado_antes_da_spec_015_le_com_o_padrao() -> None:
    antigo = EstadoAtendimento(handoff_solicitado=True).para_dict()
    antigo.pop("estimativa_troca_dita", None)
    antigo.pop("ultima_resposta_ia", None)
    lido = EstadoAtendimento.de_dict(antigo)
    assert lido.estimativa_troca_dita is False and lido.ultima_resposta_ia is None
    assert lido == EstadoAtendimento(handoff_solicitado=True)


def test_campos_da_fala_natural_comecam_no_padrao() -> None:
    """Spec 017: nenhuma cor recusada e nenhum seminovo sem bateria avisado."""
    estado = EstadoAtendimento()
    assert estado.cores_recusadas == ()
    assert estado.bateria_avisada == ()


def test_campos_da_fala_natural_fazem_ida_e_volta() -> None:
    estado = EstadoAtendimento(cores_recusadas=("preto", "branco"), bateria_avisada=("S15-XX",))
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado
    assert volta.cores_recusadas == ("preto", "branco")
    assert volta.bateria_avisada == ("S15-XX",)


def test_estado_gravado_antes_da_spec_017_le_com_o_padrao() -> None:
    antigo = EstadoAtendimento(handoff_solicitado=True).para_dict()
    antigo.pop("cores_recusadas", None)
    antigo.pop("bateria_avisada", None)
    lido = EstadoAtendimento.de_dict(antigo)
    assert lido.cores_recusadas == () and lido.bateria_avisada == ()
    assert lido == EstadoAtendimento(handoff_solicitado=True)


def test_estilo_do_turno_vai_e_volta_no_json() -> None:
    estado = replace(
        EstadoAtendimento(),
        tom_resposta="informal",
        fonte_estilo="loja",
        emoji_resposta="livre",
        uso_perguntado=True,
    )
    lido = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert lido.fonte_estilo == "loja"
    assert lido.emoji_resposta == "livre"
    assert lido.uso_perguntado is True
    assert lido == estado


def test_estado_antigo_sem_as_chaves_do_estilo_le_com_os_padroes() -> None:
    dados = EstadoAtendimento().para_dict()
    for chave in ("fonte_estilo", "emoji_resposta", "uso_perguntado"):
        dados.pop(chave)
    lido = EstadoAtendimento.de_dict(dados)
    assert lido.fonte_estilo is None
    assert lido.emoji_resposta is None
    assert lido.uso_perguntado is False
    assert estilo_da_resposta(lido) == (None, None, None)


def test_estilo_da_resposta_devolve_fonte_tom_e_emoji() -> None:
    estado = replace(
        EstadoAtendimento(), tom_resposta="informal", fonte_estilo="loja", emoji_resposta="livre"
    )
    assert estilo_da_resposta(estado) == (
        FonteEstilo.LOJA,
        Registro.INFORMAL,
        PoliticaEmoji.LIVRE,
    )


def test_estilo_da_resposta_sem_tom_do_turno_cai_no_registro_do_cliente() -> None:
    estado = replace(EstadoAtendimento(), registro_cliente="giria")
    assert estilo_da_resposta(estado) == (None, Registro.GIRIA, None)


def test_estilo_da_resposta_ignora_valor_invalido() -> None:
    estado = replace(EstadoAtendimento(), fonte_estilo="x", emoji_resposta="y", tom_resposta="z")
    assert estilo_da_resposta(estado) == (None, None, None)


def test_passo_adiado_vai_e_volta_no_json_e_estado_antigo_le_vazio() -> None:
    """EQ-389: o passo que perdeu para o nome fica no estado; estado antigo nao o tem."""
    adiado = {"passo": "oferecer_equivalente", "origem": "estoque", "detalhe": {"modelo": "X"}}
    estado = EstadoAtendimento(passo_adiado=adiado)
    assert EstadoAtendimento.de_dict(estado.para_dict()).passo_adiado == adiado
    assert EstadoAtendimento.de_dict({}).passo_adiado is None


def test_pedidos_sem_valor_comecam_no_padrao_e_fazem_ida_e_volta() -> None:
    """Spec 059 (EQ-459): a contagem do 2o pedido de preco vive no JSON da ficha, sem migration."""
    vazio = EstadoAtendimento()
    assert vazio.pedidos_sem_valor == 0
    assert vazio.pedido_valor_modelo is None
    estado = EstadoAtendimento(pedidos_sem_valor=2, pedido_valor_modelo="iPhone 16")
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta == estado


def test_estado_antigo_le_pedidos_sem_valor_como_zero() -> None:
    antigo = EstadoAtendimento().para_dict()
    antigo.pop("pedidos_sem_valor")
    antigo.pop("pedido_valor_modelo")
    lido = EstadoAtendimento.de_dict(antigo)
    assert (lido.pedidos_sem_valor, lido.pedido_valor_modelo) == (0, None)


def test_oferecidos_vao_e_voltam_no_json_e_estado_antigo_le_vazio() -> None:
    """Spec 069 (EQ-528): os aparelhos que a recomendacao ofereceu vivem no JSON do estado."""
    oferecido = {
        "sku": "IP16E-128-BRA",
        "modelo": "iPhone 16e",
        "capacidade_gb": 128,
        "condicao": "novo",
        "cor": "Branco",
        "preco_pix": "3609.05",
        "posicao": 1,
    }
    estado = EstadoAtendimento(oferecidos=(oferecido,))
    volta = EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict())))
    assert volta.oferecidos == (oferecido,)
    antigo = EstadoAtendimento().para_dict()
    antigo.pop("oferecidos")
    assert EstadoAtendimento.de_dict(antigo).oferecidos == ()
    assert EstadoAtendimento().oferecidos == ()


def _so_o_modelo() -> Ficha:
    return Ficha.vazia().com_interesse(modelo=ModeloAparelho.de("iPhone 16"))


def test_capacidade_perguntada_vai_e_volta_no_json_e_estado_antigo_le_vazio() -> None:
    """Spec 078: o campo fica no JSON do estado, sem migration."""
    estado = EstadoAtendimento(
        ficha=_so_o_modelo(),
        capacidade_perguntada=CapacidadePerguntada(
            "iPhone 16", 256, pedida_gb=512, fora=((512, "cor_recusada:rosa"),), recusada=True
        ),
    )
    assert EstadoAtendimento.de_dict(json.loads(json.dumps(estado.para_dict()))) == estado
    antigo = EstadoAtendimento().para_dict()
    del antigo["capacidade_perguntada"]
    assert EstadoAtendimento.de_dict(antigo).capacidade_perguntada is None


@pytest.mark.parametrize(
    "ficha",
    [
        _so_o_modelo().com_interesse(capacidade=Capacidade(256)),
        _so_o_modelo().com_interesse(sku_estoque_confirmado="SKU-1"),
        _so_o_modelo().com_interesse(modelo=ModeloAparelho.de("iPhone 15")),
        _so_o_modelo().com_interesse(sem_preferencia=frozenset({CampoPreferencia.CAPACIDADE})),
    ],
)
def test_capacidade_perguntada_so_existe_enquanto_esta_em_aberto(ficha: Ficha) -> None:
    perguntado = EstadoAtendimento(
        ficha=_so_o_modelo(), capacidade_perguntada=CapacidadePerguntada("iPhone 16", 256)
    )
    assert replace(perguntado, ficha=ficha).capacidade_perguntada is None
