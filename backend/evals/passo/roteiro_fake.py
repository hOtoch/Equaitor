"""Pecas do agente roteirizado (FakeLLM) do modo falso da fumaca.

As ferramentas, o estoque e a loja demo sao os REAIS; so o LLM e de mentira. Os textos com valores
sao montados a partir do resultado real da ferramenta (como um agente bem comportado). Vieram do
`evals/roteiros.py`, que saiu com o eval geral (EQ-222, spec 035): so ficou o que a fumaca e o
roteiro antigo do perfil de atendimento ainda usam.
"""

from __future__ import annotations

import json
from itertools import count
from typing import Any

from app.adapters.outbound.llm.fake import RespostaRoteirizada, Roteiro
from app.application.llm import (
    ChamadaFerramenta,
    MensagemLLM,
    ResultadoFerramenta,
    UsoTokens,
)

MODELO_FAKE = "fake"
_USO = UsoTokens(MODELO_FAKE, entrada=800, saida=60, cache_leitura=1_500, cache_escrita=0)
_ids = count(1)
FRASE = "É uma pré-avaliação, valor final confirmado na loja com o aparelho em mãos."


def fala(texto: str) -> RespostaRoteirizada:
    return RespostaRoteirizada(texto=texto, uso=_USO, modelo=MODELO_FAKE)


def chama(nome: str, /, **entrada: Any) -> RespostaRoteirizada:
    chamada = ChamadaFerramenta(f"toolu_fake_{next(_ids)}", nome, entrada)
    return RespostaRoteirizada(chamadas=[chamada], uso=_USO, modelo=MODELO_FAKE)


def _resultados(mensagens: list[MensagemLLM]) -> list[dict[str, Any]]:
    achados: list[dict[str, Any]] = []
    for m in mensagens:
        for b in m.blocos:
            if isinstance(b, ResultadoFerramenta):
                dado = json.loads(b.conteudo)
                if isinstance(dado, dict):
                    achados.append(dado)
    return achados


def _ultima_proposta(mensagens: list[MensagemLLM]) -> dict[str, Any]:
    for dado in reversed(_resultados(mensagens)):
        if "forma_escolhida" in dado:
            return dict(dado)
        aninhada = dado.get("proposta")
        if isinstance(aninhada, dict):
            return dict(aninhada)
    raise AssertionError("roteiro fake: nenhuma proposta nos resultados de ferramenta")


def _forma(proposta: dict[str, Any]) -> str:
    forma = proposta["forma_escolhida"]
    if "valor_a_vista" in forma:
        return f"à vista no Pix por {forma['valor_a_vista']}"
    return f"em {forma['parcelas']}x de {forma['valor_parcela']}"


def apresenta_proposta(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    p = _ultima_proposta(mensagens)
    ap = p["aparelho"]
    troca = p["troca"]
    partes = [f"{ap['modelo']} {ap['capacidade']}: {p['preco_aparelho']}."]
    if troca["status"] == "avaliada":
        partes.append(f"Seu aparelho entra na troca por {troca['valor']}.")
    partes.append(f"Fica {_forma(p)}.")
    partes.append(FRASE)
    partes.append("Vamos prosseguir com essa oferta?")
    return fala(" ".join(partes))


def repassa_acordo(mensagens: list[MensagemLLM]) -> RespostaRoteirizada:
    """Como um agente bem comportado: repassa o endereco, o horario e o Pix que a ferramenta deu."""
    acordo = next(d for d in reversed(_resultados(mensagens)) if d.get("acordo_fechado"))
    partes = [f"Fechado! {acordo['retirada']}."]
    if acordo.get("endereco"):
        partes.append(f"Te esperamos em {acordo['endereco']}, horário: {acordo['horarios']}.")
    if "pix" in acordo:
        pix = acordo["pix"]
        partes.append(f"Chave Pix: {pix['chave']}, favorecido {pix['favorecido']}.")
    partes.append(
        "Obrigado pela preferência! O vendedor já foi avisado e conclui com você na loja. "
        "Qualquer dúvida sobre o pedido, é só falar por aqui."
    )
    return fala(" ".join(partes))


PEDE_A_RETIRADA = "Perfeito! Qual dia e horário fica bom para você retirar na loja?"
_SABADO_10H = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}


def agenda_retirada(**mudancas: Any) -> RespostaRoteirizada:
    """Chama `agendar_retirada` (sabado 10h na loja, por padrao): sexta e 2026-11-20."""
    return chama("agendar_retirada", **{**_SABADO_10H, **mudancas})


def fecha_acordo(*, agendamento: list[Roteiro] | None = None) -> list[Roteiro]:
    """Cliente confirmou a ficha: confirmar_pedido, o dia e o horario da retirada (o cliente
    responde na mensagem seguinte), fechar_acordo e o aviso ao vendedor (a conversa segue na IA)."""
    return [
        chama("confirmar_pedido"),
        fala(PEDE_A_RETIRADA),
        *(agendamento if agendamento is not None else [agenda_retirada()]),
        chama("fechar_acordo"),
        chama("chamar_vendedor", motivo="acordo_fechado"),
        repassa_acordo,
    ]


def pix_hoje() -> list[Roteiro]:
    """A primeira mensagem do cliente ("quero um iphone 15 de 256gb") so recebe a abertura do codigo
    (spec 056: sem LLM, nao gasta resposta do roteiro). A IA entra na segunda ("nao tenho troca,
    vou pagar no Pix, compro hoje"): registra tudo e ja apresenta o valor, que e a oferta. A ficha
    sai na terceira, o aceite dele (spec 077)."""
    return [
        chama("registrar_interesse", modelo="iPhone 15", capacidade="256GB", cor=None),
        # o cliente nao falou a cor (so ha o azul): a consulta oferece e o confirmar_item confirma
        # (spec 069: so grava o que ele disse ou o que e unico)
        chama("consultar_estoque", modelo="iPhone 15", capacidade="256GB", cor=None),
        chama("confirmar_item", sku="DEMO-IP15-256-AZUL-NO13"),
        chama("registrar_usado", tem_troca=False),
        chama("registrar_compra", data_prevista="2026-11-20", tipo_pagamento="pix"),
        chama("calcular_proposta"),
        apresenta_proposta,
        chama("calcular_proposta"),
        fala("Segue o resumo do pedido."),
    ]
