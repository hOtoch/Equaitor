"""Turno inteiro da troca (spec 015): o valor sai uma vez, no fim da avaliacao, e nunca se repete.

Spec 054: o codigo nao corta mais a frase repetida. Quem garante que o valor nao se repete e a
conferencia (`repeticao.falta`): a IA reescreve uma vez; se repetir de novo, sai como escreveu e o
turno grava `conferencia_nao_cumprida`.

Caso real de 2026-12-07 (simulador, loja demo): cliente quer o iPhone 16 Pro Max 256GB e da um
iPhone 11 256GB na troca. Da capacidade a carcaca, 5 respostas seguidas repetiram "Pela tabela,
seu iPhone 11 256GB vale ate R$ 1.050,00 [...] Com a troca, o iPhone 16 Pro Max fica a partir de
R$ 3.950,00 [...]" porque `registrar_usado` devolvia o `texto_pronto` e o gancho o colava a cada
resposta. Aqui, ferramentas reais, FakeLLM e os ganchos padrao; o estoque tem o iPhone 16 128GB.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import repeticao
from app.application.config.entradas import EntradaLinhaTroca
from app.domain.ficha import Ficha
from app.domain.valores import Capacidade, ModeloAparelho

from .apoio_ferramentas import mostrar_valor_da_troca
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

VALOR_TROCA = "R$ 1.050,00"
PRECO_COM_TROCA = "R$ 3.780,00"  # iPhone 16 128GB (R$ 4.830,00) menos a troca
USADO = {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"}


def _usado(**campos: object) -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("u", "registrar_usado", {**USADO, **campos})])


REESCRITA_SEM_O_VALOR = (
    "Fechou, janeiro como referência. Com a troca, o iPhone 16 128GB fica R$ 3.780,00 no Pix. "
    "Como você prefere pagar?"
)


async def _cenario(*, conferencia: bool = False, reescrita: str | None = None) -> Cenario:
    """`conferencia`: so o verificador `repeticao.falta` ligado (os outros nao entram na conta do
    roteiro); `reescrita`: a 2a versao da IA no turno 7."""
    roteiro = [
        # 1. "Um iphone 11" (so o modelo)
        RespostaRoteirizada(
            chamadas=[chamada("u0", "registrar_usado", {"tem_troca": True, "modelo": "iPhone 11"})]
        ),
        texto("Beleza, você vai dar um iPhone 11 na troca. Qual a capacidade dele?"),
        # 2. "256gb": o caso real colava o valor aqui
        _usado(),
        texto("Fechou, iPhone 11 de 256GB. A tela dele está trincada ou com algum dano?"),
        # 3-5. tela, traseira e carcaca: "Nao"
        _usado(tela_danificada=False),
        texto("Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"),
        _usado(traseira_danificada=False),
        texto("Fechou, o vidro traseiro tá sem danos. A carcaça tem marcas ou amassados?"),
        _usado(carcaca_marcada=False),
        texto("A carcaça também tá sem marcas. Qual a saúde da bateria dele?"),
        # 6. "92%": fim da avaliacao; a IA diz o valor da troca com as palavras dela (spec 059: o
        # codigo nao cola mais a frase pronta)
        _usado(bateria_pct=92),
        texto(
            "Com a bateria em 92%, anotei tudo. Pela tabela, seu iPhone 11 256GB vale cerca de "
            "R$ 1.050,00, como pré-análise: a loja confirma com o aparelho em mãos. "
            "Quando você pretende fazer a compra?"
        ),
        # 7. "mes que vem": a IA repete o valor por conta propria (como a LLM real repetia)
        texto(
            "Fechou, janeiro como referência. Pela tabela, seu iPhone 11 256GB vale R$ 1.050,00, "
            "como pré-análise, e a loja confirma com o aparelho em mãos. Com a troca, o iPhone 16 "
            "128GB fica R$ 3.780,00 no Pix. Como você prefere pagar?"
        ),
    ]
    if reescrita is not None:
        roteiro.append(texto(reescrita))
    ganchos = replace(ganchos_sem_troca_presumida(), verificadores=(repeticao.falta,))
    c = await criar_cenario(roteiro, ganchos=ganchos if conferencia else None)
    await mostrar_valor_da_troca(c.amb)  # opcao da loja ligada (spec 028): o valor do usado sai
    await c.amb.casos.atualizar_troca(
        c.loja_id,
        (
            EntradaLinhaTroca(
                marca="Apple",
                modelo="iPhone 11",
                capacidade_gb=256,
                valor_sem_detalhes=Decimal(1050),
                desconto_tela=Decimal(380),
                desconto_tela_sem=False,
                desconto_traseira=Decimal(200),
                desconto_traseira_sem=False,
                desconto_carcaca=Decimal(150),
                desconto_carcaca_sem=False,
                desconto_bateria=Decimal(100),
                desconto_bateria_sem=False,
                limite_bateria_pct=80,
            ),
        ),
    )
    ficha = Ficha().com_interesse(
        modelo=ModeloAparelho.de("iPhone 16"),
        capacidade=Capacidade(128),
        sku_estoque_confirmado="IP16-128-PRETO",
    )
    await c.atendimento.salvar(
        c.loja_id, c.lead_id, EstadoAtendimento(ficha=ficha, troca_perguntada=True)
    )
    return c


async def _falas(c: Cenario) -> None:
    for fala in ("Um iphone 11", "256gb", "Nao", "Nao", "Nao", "92%", "Mes que vem"):
        await c.turno(fala)


async def test_valor_da_troca_so_na_resposta_da_bateria_e_a_repeticao_pede_reescrita() -> None:
    """Caso real de 2026-12-07: a IA repetiu o valor da troca e o aviso na resposta da data. Agora a
    conferencia pede a reescrita (nada e cortado pelo codigo); a 2a versao, sem o valor, sai."""
    c = await _cenario(conferencia=True, reescrita=REESCRITA_SEM_O_VALOR)
    await _falas(c)

    respostas = c.canal.textos
    assert len(respostas) == 7
    # da capacidade a carcaca: nenhum valor da troca nem preco com troca
    for r in respostas[:5]:
        assert "R$" not in r, r
    # fim da avaliacao: valor estimado, uma vez, sem o aviso; o preco com troca so sai depois
    # da data da compra (spec 028, caso de 2026-12-11)
    final = respostas[5]
    assert VALOR_TROCA in final and PRECO_COM_TROCA not in final
    assert "pré-análise" not in final  # spec 079: o codigo tira o aviso
    assert final.rstrip().endswith("?") and final.count("?") == 1
    # a resposta da data repetiu o valor e o aviso: reescrita pedida, a 2a versao sai como a IA a
    # escreveu (o preco com a troca e informacao nova e fica)
    assert respostas[6] == REESCRITA_SEM_O_VALOR
    assert ("reescrita_pedida", {"faltas": ["repeticao"]}) in [
        (e.tipo, e.payload) for e in c.eventos.registrados
    ]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()


async def test_valor_repetido_depois_da_reescrita_sai_inteiro_e_o_evento_conta() -> None:
    """Spec 054: a reescrita tambem repetiu o valor. O codigo nao corta: sai o texto da IA e o
    turno grava `conferencia_nao_cumprida`."""
    repetida = (
        "Fechou, janeiro. Pela tabela, seu iPhone 11 256GB vale R$ 1.050,00, como pré-análise, e a "
        "loja confirma com o aparelho em mãos. Com a troca, o iPhone 16 128GB fica R$ 3.780,00 no "
        "Pix. Como você prefere pagar?"
    )
    c = await _cenario(conferencia=True, reescrita=repetida)
    await _falas(c)

    assert VALOR_TROCA in c.canal.textos[6] and "pré-análise" not in c.canal.textos[6]
    assert c.canal.textos[6].startswith("Fechou, janeiro. Pela tabela")
    assert c.tipos_de_evento().count("reescrita_pedida") == 1
    eventos = [(e.tipo, e.payload) for e in c.eventos.registrados]
    assert ("conferencia_nao_cumprida", {"faltas": ["repeticao"]}) in eventos
    corrigidas = [p["tipo"] for t, p in eventos if t == "saida_corrigida"]
    assert set(corrigidas) == {"pre_avaliacao"}  # so o aviso (spec 079); o valor repetido fica


async def test_estimativa_marcada_como_dita_so_no_fim_e_ferramenta_para_de_colar() -> None:
    c = await _cenario()
    for fala in ("Um iphone 11", "256gb", "Nao", "Nao", "Nao"):
        await c.turno(fala)
        estado = await c.atendimento.obter(c.loja_id, c.lead_id)
        assert estado.estimativa_troca_dita is False

    await c.turno("92%")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()  # spec 059: nada e colado


async def test_o_resultado_da_ferramenta_na_avaliacao_aberta_nao_tem_texto_pronto() -> None:
    c = await _cenario()
    await c.turno("Um iphone 11")
    await c.turno("256gb")
    ferramenta = resultados_json(c.llm.chamadas[3].mensagens[-1])[0]
    est = ferramenta["estimativa_troca"]
    assert est["maximo_sem_avarias"] == VALOR_TROCA
    assert "texto_pronto" not in est
