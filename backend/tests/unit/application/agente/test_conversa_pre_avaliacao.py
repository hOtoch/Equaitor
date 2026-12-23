"""O filtro do aviso de pre-avaliacao nao apaga resposta legitima (spec 079, revisao do PR #517).

Ferramentas e ganchos reais; LLM fake.
"""

from __future__ import annotations

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada

from .apoio_processar import chamada, criar_cenario, ganchos_padrao_sem_abertura, texto


@pytest.mark.conversa
async def test_vendedor_confirma_o_valor_continua_respondendo_o_cliente() -> None:
    """O preco que o codigo nao tem e o da entrega: a IA responde que o vendedor confirma o valor
    (e o que o proprio sistema manda dizer), e o cliente recebe a frase inteira."""
    airpods = "Sobre o AirPods Max, o vendedor confirma o valor com você."
    entrega = (
        "A entrega é por motoboy, e o vendedor confirma o valor e o horário com você. "
        "Qual iPhone você procura?"
    )
    c = await criar_cenario(
        [
            texto("O AirPods Max sai por R$ 2.590,00."),  # inventado: o sistema pede a reescrita
            texto(airpods),
            texto(entrega),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("e quanto custa o airpods max?")
    assert airpods in c.canal.textos[-1]
    await c.turno("quanto custa a entrega?")
    assert c.canal.textos[-1] == entrega


@pytest.mark.conversa
async def test_motivo_da_avaliacao_na_loja_chega_ao_cliente() -> None:
    usado = {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB", "peca_trocada": True}
    c = await criar_cenario(
        [
            texto("Oi! Qual iPhone você procura?"),
            RespostaRoteirizada(chamadas=[chamada("a1", "registrar_usado", usado)]),
            texto(
                "Como a tela do seu iPhone já foi trocada, a loja confirma o valor com o aparelho "
                "em mãos. Qual iPhone você procura?"
            ),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("oi")
    await c.turno("tenho um iphone 13 128gb com a tela trocada, quanto vale?")
    resposta = c.canal.textos[-1]
    assert "tela do seu iPhone já foi trocada, a avaliação dele é feita na loja." in resposta
    assert "aparelho em mãos" not in resposta and "Qual iPhone você procura?" in resposta
