"""Turno inteiro do roteiro `formal`: ferramentas reais, FakeLLM e os ganchos na ordem padrao.

Eval real de 2026-12-04 (PRD 008, problemas 2 e 3): o cliente abriu pedindo o valor a vista; a IA
chamou `consultar_preco` (o valor veio) e respondeu sem ele, perguntando da troca; o elogio do
codigo entrou antes do "Boa tarde" e "A cor e muito elegante" nao foi reconhecido como elogio.
O estoque de teste tem o iPhone 13 128GB seminovo (o do caso real era o 15 Pro Max 256GB).
"""

from __future__ import annotations

from dataclasses import replace

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.llm import MensagemLLM

from .apoio_ferramentas import mostrar_valor_da_troca
from .apoio_preco import frase_do_preco
from .apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_padrao_sem_abertura,
    resultados_json,
    texto,
)

PEDIDO = "Boa tarde. Gostaria de informações sobre o iPhone 13 128 GB seminovo, valor à vista."
PRECO = {"modelo": "iPhone 13", "capacidade": "128GB", "condicao": "seminovo"}
ABERTURA = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
RESPOSTA_DA_IA = (
    f"{ABERTURA} O *iPhone 13 seminovo de 128 GB*, na cor Azul e com bateria em 88%, está entre "
    "as últimas unidades. A cor é muito elegante. Você vai dar um aparelho usado na troca?"
)


async def _cenario(resposta: str) -> Cenario:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(resposta),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.com_data_da_compra()
    perfil = await c.amb.casos.obter_perfil(c.loja_id)
    assert perfil is not None
    await c.amb.casos.atualizar_perfil(
        c.loja_id,
        replace(perfil, nome_atendente="Lucas", papel_atendente="especialista em iPhone"),
    )
    return c


async def test_turno_formal_a_ia_esqueceu_o_valor_nada_e_colado() -> None:
    """Spec 059: a IA esqueceu o valor, mesmo depois da reescrita pedida pela conferencia. O texto
    sai como a IA escreveu (sem frase colada), o turno grava `conferencia_nao_cumprida` e o pedido
    continua pendente para o proximo turno."""
    c = await _cenario(RESPOSTA_DA_IA)
    await c.turno(PEDIDO)

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-2])[0]
    assert ferramenta["status"] == "preco"

    assert c.canal.textos == [RESPOSTA_DA_IA]
    assert "R$" not in c.canal.textos[0]
    assert "saida_corrigida" not in c.tipos_de_evento()
    eventos = [(e.tipo, e.payload) for e in c.eventos.registrados]
    assert ("conferencia_nao_cumprida", {"faltas": ["preco_pedido"]}) in eventos
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is True


async def test_turno_formal_a_ia_diz_o_valor_com_as_palavras_dela() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            lambda msgs: texto(_dizer_o_valor(msgs)),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    assert len(c.canal.textos) == 1
    assert "R$" in c.canal.textos[0]
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()
    assert "saida_corrigida" not in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.preco_pendente is False


def _dizer_o_valor(msgs: list[MensagemLLM]) -> str:
    ferramenta = next(
        r
        for m in reversed(msgs)
        if m.papel == "user"
        for r in resultados_json(m)
        if r.get("status")
    )
    return f"Boa tarde. {frase_do_preco(ferramenta)}"


def _na_voz_da_ia(msgs: list[MensagemLLM]) -> str:
    """O preco com as palavras da IA (nao uma frase do codigo), so com os numeros exatos."""
    r = next(
        r
        for m in reversed(msgs)
        if m.papel == "user"
        for r in resultados_json(m)
        if r.get("status") == "preco"
    )
    assert "texto_pronto" not in r and "frase_reserva" not in r
    return (
        f"Boa tarde! Esse {r['aparelho']['modelo']} está saindo por *{r['preco_pix']}* no Pix, "
        f"e se preferir você parcela em {r['cartao']['parcelas']}x de "
        f"{r['cartao']['valor_parcela']}. "
        "Você vai dar um aparelho na troca?"
    )


async def test_turno_ia_escreve_o_preco_com_as_proprias_palavras_nao_e_cortada() -> None:
    """Spec 065: os valores exatos do resultado sao origem para o conferidor; a frase da IA sai
    inteira, sem reescrita e sem a reserva do codigo."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            lambda msgs: texto(_na_voz_da_ia(msgs)),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-2])[0]
    assert c.canal.textos == [_na_voz_da_ia(c.llm.chamadas[1].mensagens)]
    assert ferramenta["preco_pix"] in c.canal.textos[0]
    assert "reescrita_pedida" not in c.tipos_de_evento()
    assert "saida_corrigida" not in c.tipos_de_evento()
    assert "conferencia_nao_cumprida" not in c.tipos_de_evento()


async def test_turno_ia_erra_o_valor_duas_vezes_sai_a_frase_reserva_do_preco() -> None:
    errado = "Esse iPhone 13 sai por R$ 2.400,00 no Pix ou 18x de R$ 156,00. Vai dar um usado?"
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "consultar_preco", PRECO)]),
            texto(errado),
            texto(errado),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.com_data_da_compra()
    await c.turno(PEDIDO)

    saida = c.canal.textos[0]
    assert saida.startswith("O iPhone 13 128GB seminovo") and "*R$ 2.399,00*" in saida
    assert "R$ 2.400,00" not in saida and "R$ 156,00" not in saida
    assert saida.endswith("Vai dar um usado?")
    eventos = [(e.tipo, e.payload) for e in c.eventos.registrados]
    assert ("saida_corrigida", {"tipo": "valor_sem_origem"}) in eventos


async def test_turno_com_usado_completo_nao_cola_a_estimativa_da_troca() -> None:
    """Spec 015: so o fim da avaliacao (tela, traseira, carcaca e bateria) traz o valor da troca.
    Spec 059: a IA respondeu sem ele e o codigo nao o cola; a estimativa fica marcada como dita."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {
                            "tem_troca": True,
                            "modelo": "iPhone 13",
                            "capacidade": "128GB",
                            "tela_danificada": False,
                            "traseira_danificada": False,
                            "carcaca_marcada": False,
                            "bateria_pct": 90,
                        },
                    )
                ]
            ),
            texto("Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await mostrar_valor_da_troca(c.amb)  # opcao da loja ligada (spec 028)
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB, tudo perfeito, bateria em 90%.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-2])[0]
    estimativa = ferramenta["estimativa_troca"]
    assert estimativa["tipo"] == "estimado"
    saida = c.canal.textos[0]
    assert estimativa["valor"] not in saida  # spec 059: o codigo nao cola o valor da troca
    assert saida == "Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True


async def test_opcao_desmarcada_a_estimativa_sem_valor_nao_e_colada_nem_traz_o_valor() -> None:
    """Spec 028: com a opcao da loja desmarcada a estimativa nao tem R$ (o usado entra como
    desconto no valor final); o gancho nao cola de novo um texto que nao traz valor e a resposta
    enviada e a da IA, sem o valor do usado."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {
                            "tem_troca": True,
                            "modelo": "iPhone 13",
                            "capacidade": "128GB",
                            "tela_danificada": False,
                            "traseira_danificada": False,
                            "carcaca_marcada": False,
                            "bateria_pct": 90,
                        },
                    )
                ]
            ),
            texto("Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB, tudo perfeito, bateria em 90%.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-2])[0]
    estimativa = ferramenta["estimativa_troca"]
    assert estimativa["tipo"] == "estimado" and "valor" not in estimativa
    assert c.canal.textos == [
        "Boa tarde. Anotei o seu iPhone 13. Quando você pretende fazer a compra?"
    ]
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estimativa_troca_dita is True


async def test_turno_com_usado_aberto_nao_cola_valor_da_troca() -> None:
    """Spec 015: so modelo e capacidade (avaliacao aberta): nenhum valor da troca na resposta."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t1",
                        "registrar_usado",
                        {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"},
                    )
                ]
            ),
            texto(
                "Boa tarde. Anotei o seu iPhone 13. A tela dele está trincada ou com algum dano?"
            ),
        ],
        ganchos=ganchos_padrao_sem_abertura(),
    )
    await c.turno("Boa tarde, tenho um iPhone 13 de 128 GB para dar na troca.")

    ferramenta = resultados_json(c.llm.chamadas[1].mensagens[-2])[0]
    assert "texto_pronto" not in ferramenta["estimativa_troca"]
    assert "R$" not in c.canal.textos[0]
    assert "estimativa_troca_acrescentada" not in c.tipos_de_evento()
