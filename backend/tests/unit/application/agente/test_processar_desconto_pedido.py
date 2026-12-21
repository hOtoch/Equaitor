"""Turno inteiro (ProcessarConversa, ferramentas reais, FakeLLM): spec 028, T3.

Caso de 2026-12-11 (iPhone 15 Pro Max seminovo com um iPhone 12 na troca, preco ja mostrado):
"Consegue melhorar esse valor?" foi respondido repetindo o preco e oferecendo uma cor MAIS CARA,
sem chamar `liberar_desconto`. O verificador `desconto_pedido.falta` devolve o rascunho a IA com a
nota; na reescrita ela chama a ferramenta e responde com o `texto_pronto` do degrau.
"""

from __future__ import annotations

from dataclasses import replace

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.llm import BlocoTexto, MensagemLLM

from .apoio_ferramentas import item
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

MOSTRADO = {"sku": "IP15PM-256-SEMI", "preco_pix": "3470.00"}
RASCUNHO_RUIM = (
    "O valor com a troca é R$ 3.470,00. Se preferir, na cor Titânio Natural ele sai por "
    "R$ 3.790,00. Quer seguir?"
)


async def _cenario(*roteiro: RespostaRoteirizada) -> Cenario:
    # sem a `cor_mais_barata` e a `pergunta_final` (outros ganchos) para isolar o verificador
    padrao = ganchos_padrao_sem_abertura()
    ganchos = replace(
        padrao,
        depois=(),
        verificadores=tuple(v for v in padrao.verificadores if v.__module__.endswith("pedido")),
    )
    c = await criar_cenario(list(roteiro), ganchos=ganchos)
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [
        item("IP15PM-256-SEMI", "iPhone 15 Pro Max", 256, "Preto", 3470),
    ]
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, replace(EstadoAtendimento(), preco_mostrado=MOSTRADO)
    )
    return c


def _nota(c: Cenario, chamada_n: int) -> str:
    m: MensagemLLM = c.llm.chamadas[chamada_n].mensagens[-2]  # [-1] e o estado do turno
    return "\n".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


async def test_pedido_de_desconto_sem_ferramenta_vira_reescrita_com_liberar_desconto() -> None:
    c = await _cenario(
        texto(RASCUNHO_RUIM),
        RespostaRoteirizada(
            chamadas=[
                chamada("t1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})
            ]
        ),
        texto("Consegui um desconto para você. Fechamos assim?"),
    )
    await c.turno("Consegue melhorar esse valor?")

    assert len(c.llm.chamadas) == 3
    nota = _nota(c, 1)
    assert nota.startswith("[Sistema]") and "liberar_desconto" in nota
    # a primeira chamada ja leva a nota de entrada ao LLM (gancho `antes`)
    assert c.canal.textos == ["Consegui um desconto para você. Fechamos assim?"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.desconto.liberado.valor > 0
    assert resultados_json(c.llm.chamadas[2].mensagens[-2])[0]["texto_pronto"]
    assert ("reescrita_pedida", {"faltas": ["desconto_pedido"]}) in [
        (e.tipo, e.payload) for e in c.eventos.registrados
    ]


async def test_pedido_de_desconto_com_a_ferramenta_chamada_nao_pede_reescrita() -> None:
    c = await _cenario(
        RespostaRoteirizada(
            chamadas=[
                chamada("t1", "liberar_desconto", {"pedido": "mais_desconto", "motivo": "pediu"})
            ]
        ),
        texto("Consegui um desconto para você. Fechamos assim?"),
    )
    await c.turno("Consegue melhorar esse valor?")

    assert len(c.llm.chamadas) == 2
    assert "reescrita_pedida" not in c.tipos_de_evento()


async def test_concorrente_sem_valor_sem_pergunta_vira_reescrita_perguntando_o_valor() -> None:
    c = await _cenario(
        texto("Entendo! Nosso preço é muito bom. Quer seguir?"),
        texto("Entendo! Quanto estava na outra loja?"),
    )
    await c.turno("vi mais barato em outra loja")

    assert len(c.llm.chamadas) == 2
    assert "quanto" in _nota(c, 1)
    assert c.canal.textos == ["Entendo! Quanto estava na outra loja?"]
