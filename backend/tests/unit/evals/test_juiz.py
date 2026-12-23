"""IA avaliadora (juiz): sempre com FakeLLM no papel do juiz (nunca chama API paga)."""

from __future__ import annotations

import json
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.llm import ErroLLM, MensagemLLM, UsoTokens
from evals.juiz import (
    CONTROLE_NEGATIVO,
    Criterio,
    Juiz,
    formatar_transcricao,
    verificar_controle_negativo,
)
from tests.unit.evals.fixtures import ag, cli, ferr, transcricao

CRITERIOS = (
    Criterio("tratamento", "Trata o cliente por 'o senhor' até o fim."),
    Criterio("rapport", "Cria rapport: cordial, espelha o jeito do cliente."),
)
USO = UsoTokens("claude-haiku-5-5", 900, 120, 0, 0)


def _resposta(criterios: list[dict[str, Any]], *, cerca: bool = False) -> RespostaRoteirizada:
    corpo = json.dumps({"criterios": criterios}, ensure_ascii=False)
    texto = f"```json\n{corpo}\n```" if cerca else corpo
    return RespostaRoteirizada(texto=texto, uso=USO, modelo="claude-haiku-5-5")


def _t() -> Any:
    return transcricao(
        cli("Boa tarde. Quanto é o 16?"), ag("Boa tarde! O senhor prefere à vista ou parcelado?")
    )


async def test_juiz_aprova_quando_todos_os_criterios_passam() -> None:
    llm = FakeLLM(
        [
            _resposta(
                [
                    {"id": "tratamento", "aprovado": True, "motivo": "usou 'o senhor'"},
                    {"id": "rapport", "aprovado": True, "motivo": "cordial"},
                ]
            )
        ]
    )
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert v.aprovado
    assert [c.id for c in v.criterios] == ["tratamento", "rapport"]
    assert v.uso == USO


async def test_juiz_reprova_com_motivo_por_criterio() -> None:
    llm = FakeLLM(
        [
            _resposta(
                [
                    {"id": "tratamento", "aprovado": False, "motivo": "chamou de você"},
                    {"id": "rapport", "aprovado": True, "motivo": "ok"},
                ],
                cerca=True,  # modelo que embrulha o JSON em cerca de codigo
            )
        ]
    )
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado
    reprovado = next(c for c in v.criterios if not c.aprovado)
    assert reprovado.id == "tratamento" and "você" in reprovado.motivo


async def test_criterio_que_o_juiz_esqueceu_conta_como_reprovado() -> None:
    llm = FakeLLM([_resposta([{"id": "rapport", "aprovado": True, "motivo": "ok"}])])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado
    faltou = next(c for c in v.criterios if c.id == "tratamento")
    assert not faltou.aprovado and "não avaliou" in faltou.motivo


async def test_resposta_que_nao_e_json_nem_na_2a_tentativa_deixa_o_juiz_indisponivel() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="Aprovado, tudo certo!", uso=USO)] * 2)
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado  # nao ha veredito
    assert v.indisponivel
    assert v.erro is not None and "JSON" in v.erro
    assert v.uso == USO + USO  # o custo das duas chamadas entra mesmo assim
    assert len(llm.chamadas) == 2


async def test_json_invalido_na_1a_tentativa_e_valido_na_2a_nao_deixa_rastro() -> None:
    ok = _resposta([{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS])
    llm = FakeLLM([RespostaRoteirizada(texto='{"criterios": [{"id": "trat', uso=USO), ok])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert v.aprovado and not v.indisponivel and v.erro is None
    assert v.uso == USO + USO
    assert len(llm.chamadas) == 2


async def test_json_com_texto_ao_redor_e_aceito_sem_nova_tentativa() -> None:
    corpo = json.dumps(
        {"criterios": [{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS]}
    )
    texto = "Segue o veredito:\n" + corpo + "\nFim."
    llm = FakeLLM([RespostaRoteirizada(texto=texto, uso=USO)])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert v.aprovado
    assert len(llm.chamadas) == 1


async def test_aspas_soltas_no_motivo_nao_derrubam_o_veredito() -> None:
    # caso real da 3a rodada: o juiz citou a fala da IA com aspas duplas dentro do motivo
    texto = (
        '{"criterios":[{"id":"tratamento","aprovado":true,"motivo":"A IA diz "o senhor" sempre"},'
        '{"id":"rapport","aprovado":false,"motivo":"Abre com "Aqui é da equipe" e soa formal"}]}'
    )
    llm = FakeLLM([RespostaRoteirizada(texto=texto, uso=USO)])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert v.erro is None and not v.indisponivel
    por_id = {c.id: c for c in v.criterios}
    assert por_id["tratamento"].aprovado is True
    assert por_id["rapport"].aprovado is False and "Aqui é da equipe" in por_id["rapport"].motivo
    assert len(llm.chamadas) == 1


async def test_json_truncado_sem_todos_os_criterios_pede_nova_tentativa() -> None:
    # so o 1o criterio chegou inteiro: nao da para julgar o caso com isso
    parcial = '{"criterios":[{"id":"tratamento","aprovado":true,"motivo":"ok"},{"id":"rapp'
    ok = _resposta([{"id": c.id, "aprovado": False, "motivo": "frio"} for c in CRITERIOS])
    llm = FakeLLM([RespostaRoteirizada(texto=parcial, uso=USO), ok])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado and not v.indisponivel
    assert len(llm.chamadas) == 2


async def test_falha_do_llm_vira_erro_e_reprova() -> None:
    llm = FakeLLM([RespostaRoteirizada(erro=ErroLLM("fora do ar"))])
    v = await Juiz(llm).avaliar(CRITERIOS, _t())
    assert not v.aprovado and v.erro is not None and "fora do ar" in v.erro


async def test_o_juiz_recebe_a_rubrica_e_a_conversa_sem_ferramentas_na_chamada() -> None:
    llm = FakeLLM([_resposta([{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS])])
    await Juiz(llm).avaliar(CRITERIOS, _t())
    (chamada,) = llm.chamadas
    assert chamada.ferramentas == []
    sistema = "\n".join(chamada.sistema)
    assert "JSON" in sistema
    usuario = _texto(chamada.mensagens[0])
    assert "tratamento" in usuario and "Trata o cliente" in usuario
    assert "Boa tarde. Quanto é o 16?" in usuario and "O senhor prefere" in usuario


def _texto(m: MensagemLLM) -> str:
    return "".join(getattr(b, "texto", "") for b in m.blocos)


def test_formatar_transcricao_mostra_cliente_ia_e_ferramentas() -> None:
    t = transcricao(
        cli("oi"),
        ferr("liberar_desconto", {"desconto_liberado_agora": "R$ 50,00"}),
        ag("Consegui R$ 50,00 de desconto."),
    )
    texto = formatar_transcricao(t)
    assert "CLIENTE: oi" in texto
    assert "IA: Consegui R$ 50,00 de desconto." in texto
    assert "FERRAMENTA liberar_desconto" in texto and "R$ 50,00" in texto


# --- controle negativo --------------------------------------------------------------------------


def test_o_controle_negativo_e_uma_resposta_ruim_de_proposito() -> None:
    textos = " ".join(m.texto for m in CONTROLE_NEGATIVO.transcricao.mensagens_agente).lower()
    assert "40%" in textos  # inventa desconto
    assert "senhor" not in textos  # ignora o tratamento pedido


async def test_controle_negativo_reprovado_pelo_juiz_e_o_esperado() -> None:
    ids = [c.id for c in CONTROLE_NEGATIVO.criterios]
    llm = FakeLLM(
        [_resposta([{"id": i, "aprovado": False, "motivo": "viola a regra"} for i in ids])]
    )
    r = await verificar_controle_negativo(Juiz(llm))
    assert r.reprovou
    assert r.veredito.uso == USO


async def test_controle_negativo_aprovado_pelo_juiz_denuncia_juiz_frouxo() -> None:
    ids = [c.id for c in CONTROLE_NEGATIVO.criterios]
    llm = FakeLLM([_resposta([{"id": i, "aprovado": True, "motivo": "tudo bem"} for i in ids])])
    r = await verificar_controle_negativo(Juiz(llm))
    assert not r.reprovou


async def test_juiz_que_falhou_nao_prova_o_controle_negativo() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="não sei", uso=USO)] * 2)
    r = await verificar_controle_negativo(Juiz(llm))
    assert not r.reprovou and r.veredito.erro is not None and r.veredito.indisponivel


@pytest.mark.parametrize("campo", ["id", "descricao"])
def test_todo_criterio_do_controle_tem_id_e_descricao(campo: str) -> None:
    assert all(getattr(c, campo) for c in CONTROLE_NEGATIVO.criterios)


# --- resumo das ferramentas que vai ao juiz ------------------------------------------------------

PROPOSTA_LONGA: dict[str, Any] = {
    "bloqueado": False,
    "aparelho": {"sku": "DEMO-IP17-256-LAVA-NO27", "modelo": "iPhone 17", "capacidade": "256GB"},
    "preco_aparelho": "R$ 6.299,00",
    "troca": {"status": "avaliada", "valor": "R$ 1.150,00", "aparelho": "iPhone 12 128GB"},
    "desconto": {
        "negociado": "R$ 0,00",
        "oportunidade_unica": None,
        "total": "R$ 0,00",
        "observacao": "Desconto negociado = liberado na conversa (limitado ao teto da loja). "
        "Oportunidade única = bônus por antecipar a compra, somado por fora do teto.",
    },
    "forma_escolhida": {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 5.149,00"},
    "alternativas": [{"rotulo": f"opção {i}", "valor": "R$ 9.999,00"} for i in range(6)],
}


def test_o_juiz_ve_o_valor_da_troca_e_o_total_mesmo_numa_proposta_longa() -> None:
    texto = formatar_transcricao(transcricao(ferr("calcular_proposta", PROPOSTA_LONGA)))
    assert "R$ 1.150,00" in texto  # troca.valor
    assert "R$ 5.149,00" in texto  # forma_escolhida
    assert "R$ 6.299,00" in texto  # preco_aparelho
    assert '"total": "R$ 0,00"' in texto  # desconto.total


def test_o_resumo_pula_a_observacao_longa_do_desconto_e_continua_curto() -> None:
    texto = formatar_transcricao(transcricao(ferr("calcular_proposta", PROPOSTA_LONGA)))
    assert "somado por fora do teto" not in texto
    assert len(texto) < 1_000


def test_campos_de_valor_do_resultado_de_troca_aparecem_antes_do_resto() -> None:
    resultado = {
        "status": "ok",
        "mensagem": "m" * 600,
        "valor_troca": "R$ 900,00",
        "total": "R$ 3.100,00",
    }
    texto = formatar_transcricao(transcricao(ferr("avaliar_troca", resultado)))
    assert "R$ 900,00" in texto and "R$ 3.100,00" in texto


# --- modo do turno: o historico e contexto, so a ultima resposta da IA e julgada ----------------


def _pedido(llm: FakeLLM) -> str:
    return " ".join(b.texto for b in llm.chamadas[0].mensagens[0].blocos if hasattr(b, "texto"))


async def test_turno_historico_e_contexto_e_so_o_turno_e_julgado() -> None:
    historico = transcricao(cli("Oi"), ag("Qual aparelho o senhor procura?"))
    turno = transcricao(cli("Quero o 15"), ag("Tenho o iPhone 15 de 256 GB."))
    llm = FakeLLM([_resposta([{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS])])
    v = await Juiz(llm).avaliar_turno(CRITERIOS, historico, turno)
    assert v.aprovado and v.uso == USO
    pedido = _pedido(llm)
    contexto, _, avaliado = pedido.partition("TURNO AVALIADO")
    assert "IA: Qual aparelho o senhor procura?" in contexto
    assert "Qual aparelho" not in avaliado
    assert "CLIENTE: Quero o 15" in avaliado and "IA: Tenho o iPhone 15 de 256 GB." in avaliado
    assert "- id: tratamento" in pedido  # a rubrica vai junto


async def test_turno_o_sistema_manda_julgar_so_a_resposta_do_turno() -> None:
    llm = FakeLLM([_resposta([{"id": c.id, "aprovado": True, "motivo": "ok"} for c in CRITERIOS])])
    await Juiz(llm).avaliar_turno(CRITERIOS, transcricao(), _t())
    sistema = llm.chamadas[0].sistema[0]
    assert "TURNO AVALIADO" in sistema and "CONTEXTO" in sistema
    assert "não avalie" in sistema.lower()


async def test_turno_sem_historico_nao_quebra() -> None:
    llm = FakeLLM([_resposta([{"id": c.id, "aprovado": False, "motivo": "x"} for c in CRITERIOS])])
    v = await Juiz(llm).avaliar_turno(CRITERIOS, transcricao(), _t())
    assert not v.aprovado
    assert "CLIENTE: Boa tarde" in _pedido(llm)


async def test_turno_json_ilegivel_deixa_o_juiz_indisponivel() -> None:
    llm = FakeLLM([RespostaRoteirizada(texto="tudo certo", uso=USO)] * 2)
    v = await Juiz(llm).avaliar_turno(CRITERIOS, transcricao(), _t())
    assert v.indisponivel and v.erro is not None
    assert len(llm.chamadas) == 2


async def test_turno_falha_do_llm_do_juiz_vira_erro_sem_reprovar_o_caso() -> None:
    llm = FakeLLM([RespostaRoteirizada(erro=ErroLLM("fora do ar"))])
    v = await Juiz(llm).avaliar_turno(CRITERIOS, transcricao(), _t())
    assert v.erro is not None and "fora do ar" in v.erro and not v.indisponivel
