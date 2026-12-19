"""Mensagem de fechamento: montada pelo codigo, em paragrafos, com poucos emojis."""

from __future__ import annotations

from typing import Any

from app.application.agente.acordo import conteudo_para_ia, horarios_legiveis, mensagem_fechamento
from app.domain.ficha import TipoPagamento

ENDERECO = "Rua das Palmeiras, 123, Centro, Cidade Exemplo - UF, CEP 00000-000"
HORARIOS = (
    "seg: 09:00-18:00; ter: 09:00-18:00; qua: 09:00-18:00; qui: 09:00-18:00; "
    "sex: 09:00-18:00; sab: 09:00-14:00"
)
PIX = {"tipo": "email", "chave": "pix@lojademo.exemplo", "favorecido": "Loja Demo Celulares"}
OBS = "Obs.: esta é uma pré-avaliação. O valor final é confirmado na loja com o aparelho em mãos."


def _acordo(
    *,
    forma: dict[str, Any] | None = None,
    troca: dict[str, Any] | None = None,
    pix: dict[str, str] | None = PIX,
    endereco: str | None = ENDERECO,
    horarios: str | None = HORARIOS,
    pagamento: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "aparelho": {
            "sku": "IP15-256-ROSA",
            "modelo": "iPhone 15",
            "capacidade": "256GB",
            "cor": "Rosa",
            "condicao": "novo",
        },
        "troca": troca or {"status": "sem_troca", "aparelho_usado": "Sem aparelho na troca"},
        "forma_escolhida": forma
        or {"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 3.100,00"},
        "pagamento": pagamento
        or {"tipo": "pix", "parcelas": None, "bandeira": None, "entrada": None},
        "data_prevista": None,
        "informado": {"endereco": endereco, "horarios": horarios, "chave_pix": pix},
    }


def _emojis(texto: str) -> int:
    return sum(1 for ch in texto if ord(ch) >= 0x1F300)


def test_pix_sem_troca_em_paragrafos_com_poucos_emojis() -> None:
    texto = mensagem_fechamento(_acordo(), TipoPagamento.PIX)
    assert texto == (
        "Fechado! 🎉 Resumo do seu pedido: iPhone 15 lacrado de 256GB, cor rosa.\n"
        "\n"
        "Valor final: R$ 3.100,00 à vista no Pix\n"
        "\n"
        "Para pagar no Pix:\n"
        "Chave: pix@lojademo.exemplo\n"
        "Favorecido: Loja Demo Celulares\n"
        "\n"
        f"📍 {ENDERECO}\n"
        "🕘 Segunda a sexta, das 9h às 18h. Sábado, das 9h às 14h. Domingo fechado\n"
        "\n"
        "Obrigado pela preferência! Um vendedor vai continuar o atendimento com você na loja.\n"
        "\n"
        f"{OBS}"
    )
    assert _emojis(texto) <= 3
    assert "?" not in texto  # nada de pergunta no fechamento


def test_com_troca_mostra_primeiro_o_usado_e_depois_o_valor_final_descontado() -> None:
    texto = mensagem_fechamento(
        _acordo(
            forma={"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 1.350,00"},
            troca={
                "status": "avaliada",
                "valor": "R$ 2.950,00",
                "aparelho_usado": "iPhone 15 256GB",
            },
        ),
        TipoPagamento.PIX,
    )
    assert (
        "\n\nSeu iPhone 15 256GB na troca: R$ 2.950,00\n"
        "Valor final, já descontada a troca: R$ 1.350,00 à vista no Pix\n\n"
    ) in texto
    assert texto.endswith(OBS)


def test_mensagem_final_traz_a_linha_do_desconto_quando_houve() -> None:
    """Caso real de 2026-12-11: a ficha tinha "Desconto: R$ 100,00" e a final omitiu a linha."""
    acordo = _acordo(
        forma={"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 1.250,00"},
        troca={"status": "avaliada", "valor": "R$ 2.950,00", "aparelho_usado": "iPhone 15 256GB"},
    )
    acordo["desconto"] = {
        "negociado": "R$ 100,00",
        "oportunidade_unica": None,
        "total": "R$ 100,00",
    }
    texto = mensagem_fechamento(acordo, TipoPagamento.PIX)
    assert (
        "Seu iPhone 15 256GB na troca: R$ 2.950,00\n"
        "Desconto: R$ 100,00\n"
        "Valor final, já descontada a troca: R$ 1.250,00 à vista no Pix"
    ) in texto


def test_mensagem_final_sem_troca_com_desconto_e_sem_desconto() -> None:
    acordo = _acordo()
    acordo["desconto"] = {"negociado": "R$ 50,00", "oportunidade_unica": None, "total": "R$ 50,00"}
    assert "Desconto: R$ 50,00\nValor final: R$ 3.100,00 à vista no Pix" in mensagem_fechamento(
        acordo, TipoPagamento.PIX
    )
    acordo["desconto"] = {"negociado": "R$ 0,00", "oportunidade_unica": None, "total": "R$ 0,00"}
    assert "Desconto" not in mensagem_fechamento(acordo, TipoPagamento.PIX)


def test_opcao_desmarcada_a_final_diz_a_troca_descontada_sem_o_valor() -> None:
    acordo = _acordo(
        forma={"rotulo": "Pix ou dinheiro à vista", "valor_a_vista": "R$ 1.250,00"},
        troca={
            "status": "avaliada",
            "valor": "R$ 2.950,00",
            "mostrar_valor": False,
            "aparelho_usado": "iPhone 15 256GB",
        },
    )
    acordo["desconto"] = {
        "negociado": "R$ 100,00",
        "oportunidade_unica": None,
        "total": "R$ 100,00",
    }
    texto = mensagem_fechamento(acordo, TipoPagamento.PIX)
    assert "R$ 2.950,00" not in texto
    assert (
        "Troca do seu iPhone 15 256GB: já descontada\n"
        "Desconto: R$ 100,00\n"
        "Valor final, já descontada a troca: R$ 1.250,00 à vista no Pix"
    ) in texto


def test_credito_com_troca_avaliada_diz_parcelas_e_o_usado() -> None:
    texto = mensagem_fechamento(
        _acordo(
            forma={
                "rotulo": "Cartão de crédito em 12x Mastercard",
                "parcelas": 12,
                "valor_parcela": "R$ 250,00",
                "total_pago": "R$ 3.000,00",
                "taxa": "8,00%",
            },
            troca={"status": "avaliada", "valor": "R$ 900,00", "aparelho_usado": "iPhone 13 128GB"},
            pix=None,
            pagamento={
                "tipo": "credito",
                "parcelas": 12,
                "bandeira": "mastercard",
                "entrada": None,
            },
        ),
        TipoPagamento.CREDITO,
    )
    assert (
        "Seu iPhone 13 128GB na troca: R$ 900,00\n"
        "Valor final, já descontada a troca: 12x de R$ 250,00 no cartão Mastercard "
        "(total R$ 3.000,00)"
    ) in texto
    assert "Pix" not in texto


def test_entrada_via_pix_mostra_a_chave_da_entrada() -> None:
    texto = mensagem_fechamento(
        _acordo(
            forma={
                "rotulo": "Entrada de R$ 1.000,00 + cartão em 10x Visa",
                "parcelas": 10,
                "valor_parcela": "R$ 220,00",
                "total_pago": "R$ 3.200,00",
                "taxa": "6,00%",
                "entrada": "R$ 1.000,00",
            },
            pagamento={
                "tipo": "entrada_mais_credito",
                "parcelas": 10,
                "bandeira": "visa",
                "entrada": "1000.00",
            },
        ),
        TipoPagamento.ENTRADA_MAIS_CREDITO,
    )
    assert "entrada de R$ 1.000,00 + 10x de R$ 220,00 no cartão Visa" in texto
    assert "Para pagar a entrada no Pix:\nChave: pix@lojademo.exemplo" in texto


def test_debito() -> None:
    texto = mensagem_fechamento(
        _acordo(
            forma={
                "rotulo": "Débito Visa",
                "parcelas": 1,
                "valor_parcela": "R$ 3.150,00",
                "total_pago": "R$ 3.150,00",
                "taxa": "1,50%",
            },
            pix=None,
            pagamento={"tipo": "debito", "parcelas": None, "bandeira": "visa", "entrada": None},
        ),
        TipoPagamento.DEBITO,
    )
    assert "Valor final: R$ 3.150,00 no débito Visa\n" in texto


def test_troca_avaliada_na_loja_avisa_que_o_valor_nao_inclui_a_troca() -> None:
    texto = mensagem_fechamento(
        _acordo(troca={"status": "avaliacao_na_loja", "aparelho_usado": "Galaxy S21"}),
        TipoPagamento.PIX,
    )
    assert (
        "Seu Galaxy S21 será avaliado na loja. O valor abaixo não inclui a troca.\n"
        "Valor final: R$ 3.100,00 à vista no Pix"
    ) in texto


def test_sem_chave_sem_endereco_e_sem_horario_nao_inventa() -> None:
    texto = mensagem_fechamento(_acordo(pix=None, endereco=None, horarios=""), TipoPagamento.PIX)
    assert "O vendedor passa os dados do Pix na loja." in texto
    assert "O vendedor te passa o endereço da loja em seguida." in texto
    assert "📍" not in texto and "🕘" not in texto


def test_horarios_legiveis_agrupa_dias_seguidos_e_respeita_o_que_nao_entende() -> None:
    assert horarios_legiveis(HORARIOS) == (
        "Segunda a sexta, das 9h às 18h. Sábado, das 9h às 14h. Domingo fechado"
    )
    assert horarios_legiveis("seg: 09:30-18:00; ter: 09:30-18:00") == (
        "Segunda e terça, das 9h30 às 18h. Quarta a domingo fechado"
    )
    # fora do padrao (texto antigo): sai como a loja escreveu
    assert horarios_legiveis("sab: 9 às 13") == "Sab: 9 às 13"
    assert horarios_legiveis("") is None and horarios_legiveis(None) is None


def test_horarios_fora_de_ordem_saem_na_ordem_da_semana() -> None:
    """O banco devolve os dias fora de ordem (o jsonb reordena as chaves)."""
    fora_de_ordem = (
        "qua: 09:00-18:00; qui: 09:00-18:00; sab: 09:00-14:00; seg: 09:00-18:00; "
        "sex: 09:00-18:00; ter: 09:00-18:00"
    )
    assert horarios_legiveis(fora_de_ordem) == (
        "Segunda a sexta, das 9h às 18h. Sábado, das 9h às 14h. Domingo fechado"
    )


def test_conteudo_para_ia_traz_a_mensagem_pronta_para_o_cliente() -> None:
    conteudo = conteudo_para_ia(_acordo(), TipoPagamento.PIX)
    assert conteudo["mensagem_ao_cliente"] == mensagem_fechamento(_acordo(), TipoPagamento.PIX)
    assert "chamar_vendedor" in conteudo["mensagem"]


# --- retirada ou entrega combinada (#95) ----------------------------------------------------

RETIRADA_LOJA = {
    "modo": "loja",
    "a_combinar": False,
    "data": "2026-11-21",
    "hora": "10:00",
    "periodo": None,
    "endereco": None,
    "horario_a_confirmar": False,
}


def test_retirada_na_loja_vem_antes_do_endereco() -> None:
    texto = mensagem_fechamento({**_acordo(), "retirada": RETIRADA_LOJA}, TipoPagamento.PIX)
    assert (
        f"Favorecido: Loja Demo Celulares\n\n📅 Retirada: sábado, 21/11, às 10h\n\n📍 {ENDERECO}\n"
    ) in texto
    assert "Um vendedor vai continuar o atendimento com você na loja." in texto
    assert _emojis(texto) <= 5


def test_retirada_com_horario_quebrado_e_periodo() -> None:
    meia = {**RETIRADA_LOJA, "hora": "10:30"}
    assert "📅 Retirada: sábado, 21/11, às 10h30" in mensagem_fechamento(
        {**_acordo(), "retirada": meia}, TipoPagamento.PIX
    )
    periodo = {**RETIRADA_LOJA, "hora": None, "periodo": "manha"}
    assert "📅 Retirada: sábado, 21/11, de manhã (horário a combinar com o vendedor)" in (
        mensagem_fechamento({**_acordo(), "retirada": periodo}, TipoPagamento.PIX)
    )


def test_retirada_a_combinar() -> None:
    a_combinar = {**RETIRADA_LOJA, "a_combinar": True, "data": None, "hora": None}
    texto = mensagem_fechamento({**_acordo(), "retirada": a_combinar}, TipoPagamento.PIX)
    assert "📅 Retirada: dia e horário a combinar com o vendedor" in texto


def test_entrega_por_motoboy_nao_manda_o_cliente_a_loja() -> None:
    motoboy = {
        **RETIRADA_LOJA,
        "modo": "motoboy",
        "hora": None,
        "periodo": "tarde",
        "endereco": "Rua das Flores, 45",
    }
    texto = mensagem_fechamento({**_acordo(), "retirada": motoboy}, TipoPagamento.PIX)
    assert (
        "🛵 Entrega por motoboy: sábado, 21/11, à tarde, em Rua das Flores, 45\n"
        "A taxa de entrega e o horário exato são confirmados pelo vendedor."
    ) in texto
    assert ENDERECO not in texto and "🕘" not in texto
    assert "Um vendedor vai continuar o atendimento com você." in texto
    assert "pix@lojademo.exemplo" in texto  # o Pix segue na mensagem


def test_acordo_sem_retirada_nao_muda_a_mensagem() -> None:
    assert "Retirada" not in mensagem_fechamento(_acordo(), TipoPagamento.PIX)
    assert "retirada" not in conteudo_para_ia(_acordo(), TipoPagamento.PIX)


def test_fechamento_trata_o_cliente_como_ele_pediu() -> None:
    padrao = mensagem_fechamento(_acordo(), TipoPagamento.PIX)
    assert "continuar o atendimento com você na loja." in padrao
    senhor = mensagem_fechamento(_acordo(), TipoPagamento.PIX, tratamento="o senhor")
    assert "continuar o atendimento com o senhor na loja." in senhor
    assert "você" not in senhor
    senhora = mensagem_fechamento(_acordo(), TipoPagamento.PIX, tratamento="a senhora")
    assert "continuar o atendimento com a senhora na loja." in senhora
    # tratamento por nome ("Sr. Ricardo") nao muda a frase: so "o senhor"/"a senhora"
    assert mensagem_fechamento(_acordo(), TipoPagamento.PIX, tratamento="Sr. Ricardo") == padrao


def test_conteudo_para_ia_repassa_o_tratamento_para_a_mensagem() -> None:
    conteudo = conteudo_para_ia(_acordo(), TipoPagamento.PIX, tratamento="o senhor")
    assert "com o senhor na loja" in conteudo["mensagem_ao_cliente"]
