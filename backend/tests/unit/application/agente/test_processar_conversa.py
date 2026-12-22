"""Orquestrador da conversa: E2E com FakeLLM roteirizado, ferramentas reais, tudo em memoria."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.processar_conversa import (
    MAX_ITERACOES_PADRAO,
    MENSAGEM_ESPERA,
    MENSAGEM_LIMITE,
)
from app.application.llm import (
    BlocoTexto,
    LLMIndisponivel,
    LLMRecusou,
    MensagemLLM,
    ResultadoFerramenta,
    UsoTokens,
)
from app.domain.kanban import Etapa

from .apoio_ferramentas import mostrar_valor_da_troca
from .apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    USADO_EXEMPLO,
    LLMComBruto,
    chamada,
    criar_cenario,
    resultados_json,
    texto,
)

DETALHES_DO_USADO = (
    "tela trincada, traseira e carcaça sem nada, bateria 79, câmera ok e nenhuma peça trocada"
)


def _roteiro_completo() -> list[Any]:
    return [
        # turno 1
        RespostaRoteirizada(
            chamadas=[
                chamada("t1", "registrar_interesse", INTERESSE_16),
                chamada("t2", "consultar_estoque", INTERESSE_16),
            ]
        ),
        texto("Ótima escolha! Temos o iPhone 16 128GB. Você tem aparelho para dar na troca?"),
        # turno 2
        RespostaRoteirizada(chamadas=[chamada("t3", "registrar_usado", USADO_EXEMPLO)]),
        # a estimativa da troca (R$ 2.310,00 pela tabela) ja esta no texto: o gancho nao mexe
        texto(
            "Anotado! Pela tabela, o seu usado sai por cerca de R$ 2.310,00, numa pré-análise "
            "que a loja confirma. Quando pretende comprar e como vai pagar?"
        ),
        # turno 3
        RespostaRoteirizada(chamadas=[chamada("t4", "registrar_compra", COMPRA_HOJE_12X)]),
        texto("Perfeito, já tenho tudo para montar sua proposta."),
        # turno 4
        RespostaRoteirizada(chamadas=[chamada("t5", "calcular_proposta")]),
        texto("Aqui está a proposta para você."),
    ]


def _estado_msg(msgs: list[MensagemLLM]) -> list[MensagemLLM]:
    return [
        m
        for m in msgs
        if m.papel == "system"
        and isinstance(m.blocos[0], BlocoTexto)
        and m.blocos[0].texto.startswith("ESTADO DO ATENDIMENTO")
    ]


def _sem_estado(msgs: list[MensagemLLM]) -> list[MensagemLLM]:
    """O que ficou gravado: o estado do turno vai so ao LLM (spec 070)."""
    estados = _estado_msg(msgs)
    return [m for m in msgs if not any(m is e for e in estados)]


async def test_fluxo_completo_etapas_canal_e_transcricao_por_acrescimo() -> None:
    c = await criar_cenario(_roteiro_completo(), llm_cls=LLMComBruto)
    await mostrar_valor_da_troca(c.amb)  # opcao da loja ligada (spec 028): o texto diz o usado
    assert c.etapa() is Etapa.NOVO_CONTATO

    await c.turno("oi, quero um iphone 16 128 preto")
    assert c.etapa() is Etapa.INTERESSE_IDENTIFICADO
    # o texto ja aprova a escolha: nenhum gancho mexe e o `bruto` (thinking) fica intacto
    assert c.canal.textos == [
        "Ótima escolha! Temos o iPhone 16 128GB. Você tem aparelho para dar na troca?"
    ]
    assert c.canal.enviadas[0].destinatario == "sessao-1"
    assert c.canal.enviadas[0].loja_id == c.loja_id

    await c.turno(f"tenho um iphone 16 128 com a {DETALHES_DO_USADO}")
    assert c.etapa() is Etapa.INTERESSE_IDENTIFICADO

    await c.turno("compro hoje, 12x no mastercard")
    assert c.etapa() is Etapa.INTERESSE_QUALIFICADO

    await c.turno("e quanto fica?")
    assert c.etapa() is Etapa.INTERESSE_QUALIFICADO
    assert len(c.canal.enviadas) == 4

    # cada request e a reproducao exata do anterior mais mensagens novas (so acrescimo)
    anteriores: list[MensagemLLM] = []
    for chamada_recebida in c.llm.chamadas:
        msgs = _sem_estado(chamada_recebida.mensagens)  # spec 070: o estado do turno nao e gravado
        assert msgs[: len(anteriores)] == anteriores
        anteriores = msgs
    # os `bruto` (thinking + assinatura) reaparecem intactos nos requests seguintes
    ultimo = _sem_estado(c.llm.chamadas[-1].mensagens)
    brutos = [m.bruto for m in ultimo if m.papel == "assistant"]
    assert brutos and all(b is not None and b[0]["type"] == "thinking" for b in brutos)
    assert brutos[0] == [
        {"type": "thinking", "thinking": "pensando 1", "signature": "assinatura-1"},
        {
            "type": "tool_use",
            "id": "t1",
            "name": "registrar_interesse",
            "input": INTERESSE_16,
        },
        {"type": "tool_use", "id": "t2", "name": "consultar_estoque", "input": INTERESSE_16},
    ]
    # transcricao final == o que o ultimo request viu + a resposta final do assistente
    final = await c.transcricao.listar(c.conversa_id)
    assert final[: len(ultimo)] == ultimo
    assert final[-1].papel == "assistant"

    # spec 070: o estado do turno nao e gravado; EQ-537: so a 1a chamada do turno o recebe
    # (logo depois da fala); as chamadas depois das ferramentas sao o historico puro
    assert _estado_msg(final) == []
    por_chamada = [len(_estado_msg(r.mensagens)) for r in c.llm.chamadas]
    assert por_chamada[0] == 1 and max(por_chamada) == 1
    assert sum(por_chamada) < len(por_chamada)  # ha chamadas sem estado (depois de ferramenta)
    assert "ESTADO DO ATENDIMENTO" in c.llm.chamadas[0].mensagens[-1].blocos[0].texto  # type: ignore[union-attr]
    assert c.llm.chamadas[0].mensagens[-1].papel == "system"
    # a ficha foi gravada
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.estoque_consultado and estado.ficha.interesse.capacidade is not None

    tipos = c.tipos_de_evento()
    assert tipos.count("etapa_mudou") == 2
    assert tipos.count("ferramenta") == 5
    assert tipos.count("llm_uso") == 4
    # o ultimo turno chamou calcular_proposta com ficha completa: trava liberada
    r = resultados_json(c.llm.chamadas[-1].mensagens[-1])[0]
    assert r["bloqueado"] is False


async def test_ferramentas_da_mesma_resposta_voltam_numa_unica_mensagem_user() -> None:
    c = await criar_cenario(_roteiro_completo()[:2])
    await c.turno("oi, quero um iphone 16 128")
    segunda = c.llm.chamadas[1].mensagens
    ultimo = segunda[-1]
    assert ultimo.papel == "user"
    assert [b.id_chamada for b in ultimo.blocos if isinstance(b, ResultadoFerramenta)] == [
        "t1",
        "t2",
    ]
    assert segunda[-2].papel == "assistant"


async def test_preco_antecipado_e_bloqueado_e_nenhum_valor_sai_pelo_canal() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "calcular_proposta")]),
            texto("Antes preciso saber qual iPhone você procura. Qual modelo?"),
        ]
    )
    await c.turno("quanto custa o iphone 16?")
    resultado = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert resultado["bloqueado"] is True
    assert c.etapa() is Etapa.NOVO_CONTATO
    assert all("R$" not in t for t in c.canal.textos)
    assert len(c.canal.enviadas) == 1


async def test_resposta_repetida_pelo_modelo_sai_uma_vez_so() -> None:
    frase = "Você não vai dar aparelho usado na troca. Quando pretende fazer a compra?"
    c = await criar_cenario([texto(f"{frase}\n{frase}")])
    await c.turno("nao")
    assert c.canal.textos == [frase]


async def test_pergunta_reescrita_pelo_modelo_sai_inteira_e_o_evento_avisa() -> None:
    """Spec 052: o codigo nao corta mais a 2a pergunta (antes: "vai ao cliente uma vez so"). Sem
    verificadores (aqui) o texto sai como a IA escreveu e o evento `objetivo_nao_cumprido`
    conta; com eles ela reescreve (ver test_uma_pergunta.py)."""
    primeira = "Temos 128GB, 256GB e 512GB. Qual dessas capacidades você prefere?"
    texto_ia = f"{primeira}\nQual capacidade você prefere: 128GB ou 256GB?"
    c = await criar_cenario([texto(texto_ia)])
    await c.turno("quero um iphone 15 pro")
    assert c.canal.textos == [texto_ia]
    eventos = [(e.tipo, e.payload) for e in c.eventos.registrados]
    assert ("objetivo_nao_cumprido", {"falta": "duas_perguntas"}) in eventos


async def test_sem_troca_presumido_e_recusado_e_depois_da_pergunta_vale() -> None:
    """Caso real: "o seminovo" e o modelo registra sem troca; o codigo recusa ate perguntar."""
    sem_troca = {"tem_troca": False}
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_usado", sem_troca)]),
            texto("Anotado! Você vai dar algum aparelho usado na troca?"),
            # turno 2: o cliente responde so "nao"
            RespostaRoteirizada(chamadas=[chamada("t2", "registrar_usado", sem_troca)]),
            texto("Certo! Quando pretende fazer a compra?"),
        ]
    )
    await c.turno("o seminovo")
    resultado = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert "não presuma" in resultado["erro"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.tem_troca is None
    assert estado.troca_perguntada  # a resposta enviada perguntou da troca

    await c.turno("nao")
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).ficha.tem_troca is False


async def test_resposta_sem_falar_de_troca_nao_marca_a_pergunta() -> None:
    c = await criar_cenario([texto("Temos 128GB e 256GB. Qual capacidade você prefere?")])
    await c.turno("quero um iphone 16")
    assert not (await c.atendimento.obter(c.loja_id, c.lead_id)).troca_perguntada


async def test_troca_presumida_e_recusada_e_a_resposta_marca_o_que_foi_perguntado() -> None:
    """Teste manual (2026-12-01): "quero o cinza" e a IA gravou troca e pediu o modelo do usado."""
    troca = {"tem_troca": True, "modelo": "iPhone 12"}
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_usado", troca)]),
            texto("Ótima escolha! Você vai dar algum aparelho usado na troca?"),
            RespostaRoteirizada(chamadas=[chamada("t2", "registrar_usado", troca)]),
            texto("Anotado! Para quando você pensa em comprar?"),
        ]
    )
    await c.turno("quero o cinza")
    resultado = resultados_json(c.llm.chamadas[1].mensagens[-1])[0]
    assert "não presuma" in resultado["erro"]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.tem_troca is None
    assert estado.assuntos_perguntados == ("troca",)

    await c.turno("sim, um iphone 12")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ficha.tem_troca is True
    assert estado.assuntos_perguntados == ("data",)  # vale so a ultima resposta


async def test_dono_vendedor_ia_nao_responde_e_marca_como_consumidas() -> None:
    c = await criar_cenario([texto("nao deveria")], dono="vendedor")
    await c.turno("oi")
    assert c.llm.chamadas == []
    assert c.canal.enviadas == []
    assert await c.transcricao.listar(c.conversa_id) == []
    # devolvido a IA: o que o vendedor ja atendeu nao volta a ser respondido
    c.conversas.definir_dono(c.lead_id, "ia")
    await c.caso(c.conversa_id)
    assert c.llm.chamadas == []
    await c.turno("e agora?")
    assert len(c.llm.chamadas) == 1
    user = c.llm.chamadas[0].mensagens[0]
    assert [b.texto for b in user.blocos if isinstance(b, BlocoTexto)] == ["e agora?"]


async def test_sem_entradas_novas_e_idempotente() -> None:
    c = await criar_cenario([texto("Oi! Qual iPhone você procura?")])
    await c.turno("oi")
    await c.caso(c.conversa_id)
    await c.caso(c.conversa_id)
    assert len(c.llm.chamadas) == 1
    assert len(c.canal.enviadas) == 1


@pytest.mark.parametrize("erro", [LLMIndisponivel("fora"), LLMRecusou("cyber")])
async def test_falha_total_do_llm_faz_handoff(erro: Exception) -> None:
    c = await criar_cenario([RespostaRoteirizada(erro=erro)])  # type: ignore[arg-type]
    await c.turno("oi, quero um iphone")
    assert c.canal.textos == [MENSAGEM_ESPERA]
    assert c.etapa() is Etapa.COM_O_VENDEDOR
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "falha_llm"
    tipos = c.tipos_de_evento()
    assert "etapa_mudou" in tipos and "handoff" in tipos
    assert len(c.conversas.saidas) == 1


async def test_limite_de_iteracoes_responde_com_seguranca() -> None:
    laco = [RespostaRoteirizada(chamadas=[chamada(f"t{i}", "calcular_proposta")]) for i in range(6)]
    c = await criar_cenario(laco, max_iteracoes=6)
    await c.turno("preco?")
    assert len(c.llm.chamadas) == 6
    assert c.canal.textos == [MENSAGEM_LIMITE]
    assert "limite_iteracoes" in c.tipos_de_evento()
    # a resposta segura tambem entra na transcricao, para o modelo saber o que o cliente viu
    final = await c.transcricao.listar(c.conversa_id)
    assert final[-1].papel == "assistant"


async def test_oito_voltas_de_ferramenta_ainda_terminam_com_o_texto_do_modelo() -> None:
    assert MAX_ITERACOES_PADRAO == 10
    laco = [RespostaRoteirizada(chamadas=[chamada(f"t{i}", "calcular_proposta")]) for i in range(8)]
    c = await criar_cenario([*laco, texto("Fechado! Qual iPhone você procura?")])
    await c.turno("compara o 15 com o 16")
    assert len(c.llm.chamadas) == 9
    assert MENSAGEM_LIMITE not in c.canal.textos
    assert "limite_iteracoes" not in c.tipos_de_evento()


async def test_duas_mensagens_antes_do_processamento_viram_um_turno() -> None:
    c = await criar_cenario([texto("Oi! Qual iPhone você procura?")])
    c.cliente_diz("oi")
    c.cliente_diz("quero um iphone 16")
    await c.caso(c.conversa_id)
    msgs = c.llm.chamadas[0].mensagens
    # a fala (as duas mensagens juntas), a linha do dia (1a mensagem da conversa) e o estado
    assert [m.papel for m in msgs] == ["user", "system", "system"]
    assert [b.texto for b in msgs[0].blocos if isinstance(b, BlocoTexto)] == [
        "oi",
        "quero um iphone 16",
    ]
    assert len(c.canal.enviadas) == 1


async def test_erro_inesperado_de_ferramenta_vira_tool_result_de_erro_e_segue() -> None:
    class Quebrado(CatalogoFerramentas):
        async def executar(self, *args: Any, **kwargs: Any) -> Any:
            raise RuntimeError("boom secreto")

    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_interesse", INTERESSE_16)]),
            texto("Tive um probleminha, pode repetir?"),
        ],
        catalogo=Quebrado(),
    )
    await c.turno("quero iphone 16")
    bloco = c.llm.chamadas[1].mensagens[-1].blocos[0]
    assert isinstance(bloco, ResultadoFerramenta) and bloco.erro
    assert "boom" not in bloco.conteudo
    assert c.canal.textos == ["Tive um probleminha, pode repetir?"]
    erros = [e for e in c.eventos.registrados if e.tipo == "ferramenta_erro"]
    assert len(erros) == 1 and "boom secreto" in json.dumps(erros[0].payload)


async def test_midia_vira_texto_provisorio() -> None:
    c = await criar_cenario([texto("Recebi! Pode escrever o que precisa?")])
    c.conversas.adicionar_entrada(c.conversa_id, None, tipo="audio")
    c.conversas.adicionar_entrada(c.conversa_id, "e essa foto", tipo="imagem")
    await c.caso(c.conversa_id)
    textos = [b.texto for b in c.llm.chamadas[0].mensagens[0].blocos if isinstance(b, BlocoTexto)]
    assert textos[0] == "[cliente enviou um áudio]"
    assert textos[1].startswith("[cliente enviou uma imagem]") and "e essa foto" in textos[1]


async def test_uso_de_tokens_e_registrado() -> None:
    uso = UsoTokens("fake", 10, 5, 100, 20)
    c = await criar_cenario([RespostaRoteirizada(texto="Oi!", uso=uso)])
    await c.turno("oi")
    ev = [e for e in c.eventos.registrados if e.tipo == "llm_uso"]
    assert len(ev) == 1
    assert ev[0].payload["entrada"] == 10 and ev[0].payload["cache_leitura"] == 100
    assert ev[0].payload["modelo"] == "fake"


async def test_publica_no_painel_a_etapa_do_agente_e_a_mensagem_da_ia() -> None:
    c = await criar_cenario(_roteiro_completo()[:2])
    await c.turno("oi, quero um iphone 16 128")

    publicados = [(loja, ev) for loja, ev in c.painel.publicados]
    assert all(loja == c.loja_id for loja, _ in publicados)
    nomes = [ev.nome for _, ev in publicados]
    assert nomes == ["EtapaMudou", "MensagemNova"]

    etapa = publicados[0][1]
    assert (etapa.de, etapa.para, etapa.ator) == (  # type: ignore[union-attr]
        Etapa.NOVO_CONTATO,
        Etapa.INTERESSE_IDENTIFICADO,
        "ia",
    )
    assert etapa.lead_id == c.lead_id  # type: ignore[union-attr]
    msg = publicados[1][1]
    assert (msg.autor, msg.direcao, msg.tipo) == ("ia", "saida", "texto")  # type: ignore[union-attr]
    assert msg.texto == c.canal.textos[0]  # type: ignore[union-attr]
    assert msg.conversa_id == c.conversa_id  # type: ignore[union-attr]


async def test_dono_vendedor_nao_publica_nada_nem_responde() -> None:
    c = await criar_cenario([], dono="vendedor")
    await c.turno("alguem ai?")
    assert c.painel.publicados == []
    assert c.canal.enviadas == []


async def test_falha_no_painel_nao_derruba_o_turno() -> None:
    c = await criar_cenario(_roteiro_completo()[:2])
    c.painel.falhar = True
    await c.turno("oi, quero um iphone 16 128")
    assert len(c.canal.enviadas) == 1
    assert c.etapa() is Etapa.INTERESSE_IDENTIFICADO


# --- handoff: a IA chama o vendedor e depois recebe a conversa de volta -------------------------


async def test_chamar_vendedor_passa_a_conversa_para_aguardando_vendedor() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "chamar_vendedor", {"motivo": "pedido_do_cliente"})]
            ),
            texto("Vou chamar um vendedor para você 🙂"),
            texto("Cliente quer fechar. Sem objeções. Passar ao vendedor."),  # resumo do handoff
        ]
    )
    await c.turno("quero falar com um atendente")

    assert c.canal.textos == ["Vou chamar um vendedor para você 🙂"]
    lead = c.painel_repo.leads[c.lead_id]
    assert lead.dono == "vendedor" and lead.vendedor_id is None
    donos = [e for _, e in c.painel.publicados if e.nome == "DonoMudou"]
    assert len(donos) == 1 and donos[0].dono == "vendedor"  # type: ignore[union-attr]
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None and resumo.motivo == "O cliente pediu para falar com uma pessoa."
    assert resumo.observacoes == "Cliente quer fechar. Sem objeções. Passar ao vendedor."
    # a IA fica em silencio dali em diante
    chamadas_antes = len(c.llm.chamadas)
    await c.turno("alguem ai?")
    assert len(c.llm.chamadas) == chamadas_antes
    assert len(c.canal.enviadas) == 1


def _resumos(c: Any) -> list[Any]:
    return [e for e in c.painel_repo.eventos_de(c.lead_id) if e.tipo == "handoff_resumo"]


def _diz_o_endereco(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
    """Como um agente bem comportado: repassa o que `fechar_acordo` devolveu."""
    acordo = next(
        r for m in reversed(msgs) for r in resultados_json(m) if r.get("acordo_fechado") is True
    )
    return texto(
        f"Fechado! Te esperamos em {acordo['endereco']}, horário: {acordo['horarios']}. "
        "Obrigado pela preferência!"
    )


async def test_acordo_fechado_avisa_o_vendedor_sem_transferir_e_a_ia_segue() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                ]
            ),
            RespostaRoteirizada(chamadas=[chamada("t3", "registrar_usado", USADO_EXEMPLO)]),
            RespostaRoteirizada(chamadas=[chamada("t4", "registrar_compra", COMPRA_HOJE_12X)]),
            RespostaRoteirizada(chamadas=[chamada("t5", "calcular_proposta")]),
            texto("Pré-avaliação, confirmada na loja. Vamos prosseguir com essa oferta?"),
            RespostaRoteirizada(chamadas=[chamada("t5b", "calcular_proposta")]),
            texto("ficha enviada pelo sistema"),
            # turno 2: o cliente aceita a ficha e a IA pergunta o dia e o horario da retirada
            RespostaRoteirizada(chamadas=[chamada("t6", "confirmar_pedido")]),
            texto("Perfeito! Qual dia e horário fica bom para você retirar na loja?"),
            # turno 3: o cliente escolhe; a IA agenda e fecha
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t6a",
                        "agendar_retirada",
                        {
                            "modo": "loja",
                            "data": "2026-11-21",
                            "hora": "10:00",
                            "periodo": None,
                            "endereco_entrega": None,
                            "sem_data": False,
                        },
                    )
                ]
            ),
            RespostaRoteirizada(chamadas=[chamada("t6b", "fechar_acordo")]),
            RespostaRoteirizada(
                chamadas=[chamada("t7", "chamar_vendedor", {"motivo": "acordo_fechado"})]
            ),
            _diz_o_endereco,
            texto("Cliente aceitou a proposta e vai à loja."),  # observacoes do resumo
            texto("Fica na Rua das Palmeiras, 123, te esperamos sábado às 10h."),
        ]
    )
    await c.turno(
        "quero o iphone 16 preto de 128, tenho um 13 pra troca "
        f"({DETALHES_DO_USADO}), 12x no master, compro hoje"
    )
    assert len(c.canal.textos) == 1
    assert c.canal.textos[0].endswith("Vamos prosseguir com essa oferta?")
    await c.turno("sim")
    # o codigo manda a ficha de confirmacao, nao o texto do modelo
    assert c.canal.textos[1].startswith("Confere seu pedido:")
    assert not (await c.atendimento.obter(c.loja_id, c.lead_id)).handoff_solicitado

    await c.turno("fechado, pode ser assim!")
    assert "retirar na loja" in c.canal.textos[2]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_confirmado and estado.acordo is None and not estado.handoff_solicitado

    await c.turno("sábado às 10h")

    assert len(c.canal.textos) == 4
    resposta = c.canal.textos[3]
    # o codigo manda a mensagem de fechamento pronta, nao o texto do modelo
    assert not resposta.startswith("Fechado! Te esperamos")
    assert "\n\n📍 Rua das Palmeiras, 123" in resposta
    assert "🕘 Segunda a sexta, das 9h às 18h" in resposta
    assert "📅 Retirada: sábado, 21/11, às 10h" in resposta
    assert "preferência" in resposta
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.acordo is not None and not estado.handoff_solicitado
    assert estado.acordo_avisado
    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    assert not [e for _, e in c.painel.publicados if e.nome == "DonoMudou"]

    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None
    assert resumo.motivo.startswith(
        "Acordo fechado pela IA: cliente vai retirar na loja (sábado, 21/11, às 10h)"
    )
    assert resumo.acordo is not None
    assert resumo.acordo.descricao_retirada == "Retirada na loja: sábado, 21/11, às 10h"
    assert resumo.conversa_com_ia is True
    assert resumo.acordo.forma == "Cartão de crédito em 12x Mastercard"
    assert resumo.acordo.endereco.startswith("Rua das Palmeiras, 123")  # type: ignore[union-attr]
    assert resumo.valor_proposta is not None  # exportacao ao ERP segue usando a ultima proposta
    # a conversa segue com a IA: responde a duvida seguinte e o vendedor nao e avisado de novo
    await c.turno("qual o endereço mesmo?")
    assert c.canal.textos[-1].startswith("Fica na Rua das Palmeiras")
    assert len(_resumos(c)) == 1


async def test_reaviso_sem_transferir_depois_do_retorno_da_ia() -> None:
    c = await criar_cenario(
        [
            texto("Já avisei o vendedor, e enquanto isso sigo com você. Qual iPhone você quer?"),
            texto("Cliente pediu uma pessoa de novo."),  # observacoes do resumo
            texto("Avisei de novo o vendedor. Qual iPhone você quer?"),
            texto("Cliente insiste."),  # observacoes do resumo
        ]
    )
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    await c.atendimento.salvar(c.loja_id, c.lead_id, replace(estado, ia_retornou=True))

    await c.turno("quero falar com uma pessoa")

    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert not estado.handoff_solicitado and not estado.reavisar_vendedor
    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    assert c.canal.textos == [
        "Já avisei o vendedor, e enquanto isso sigo com você. Qual iPhone você quer?"
    ]
    (resumo,) = _resumos(c)
    assert resumo.payload["motivo"].startswith("O cliente pediu de novo para falar com uma pessoa")
    # um novo pedido avisa de novo (o vendedor nao fica sem saber), sem transferir
    await c.turno("alô, quero falar com um atendente")
    assert len(_resumos(c)) == 2
    assert c.painel_repo.leads[c.lead_id].dono == "ia"


async def test_transbordo_normal_continua_transferindo_e_nao_reavisa() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "chamar_vendedor", {"motivo": "pos_venda"})]
            ),
            texto("Vou chamar um vendedor para ver isso com você 🙂"),
            texto("Cliente com defeito."),  # observacoes do resumo
        ]
    )
    await c.turno("o iphone que comprei aí parou de carregar")

    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    (resumo,) = _resumos(c)
    assert resumo.payload["motivo"].startswith("Pós-venda")
    assert resumo.payload["conversa_com_ia"] is False


async def test_estado_do_turno_lembra_de_fechar_o_acordo_depois_da_proposta() -> None:
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("t1", "registrar_interesse", INTERESSE_16),
                    chamada("t2", "consultar_estoque", INTERESSE_16),
                    chamada("t3", "registrar_usado", USADO_EXEMPLO),
                    chamada("t4", "registrar_compra", COMPRA_HOJE_12X),
                    chamada("t5", "calcular_proposta"),
                ]
            ),
            texto("Vamos prosseguir com essa oferta?"),
            RespostaRoteirizada(chamadas=[chamada("t6", "calcular_proposta")]),
            texto("Proposta enviada."),
            texto("ok"),
        ]
    )
    await c.turno(
        "quero o 16 preto de 128, tenho um 16 pra dar na troca "
        f"({DETALHES_DO_USADO}), compro hoje em 12x no mastercard"
    )
    await c.turno("pode ser")  # o aceite da oferta traz a ficha
    await c.turno("ok")
    ultima = c.llm.chamadas[-1].mensagens
    estados = [
        b.texto
        for m in ultima
        if m.papel == "system"
        for b in m.blocos
        if isinstance(b, BlocoTexto) and b.texto.startswith("ESTADO DO ATENDIMENTO")
    ]
    assert "fechar_acordo" in estados[-1]


async def test_falha_do_llm_tambem_passa_para_aguardando_vendedor_com_resumo() -> None:
    c = await criar_cenario([RespostaRoteirizada(erro=LLMIndisponivel("fora"))])
    # no banco real a entrada do cliente ja esta no historico do painel; aqui espelhamos a mao
    c.painel_repo.adicionar_mensagem(c.lead_id, autor="cliente", texto="oi, quero um iphone")
    await c.turno("oi, quero um iphone")

    assert c.canal.textos == [MENSAGEM_ESPERA]
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None
    assert resumo.motivo.startswith("A IA teve uma falha técnica e passou o atendimento para você.")
    assert resumo.ultimas_mensagens_cliente == ["oi, quero um iphone"]
    assert resumo.observacoes is None  # o LLM tambem estava fora (roteiro esgotado)
    assert resumo.pendencias  # estrutura sempre presente


async def test_devolver_a_ia_nao_repete_pergunta_ja_respondida_ao_vendedor() -> None:
    vistos: dict[str, Any] = {}

    def segundo_turno(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
        vistos["contexto_1"] = list(msgs)
        return RespostaRoteirizada(
            chamadas=[
                chamada("t2", "registrar_interesse", {**INTERESSE_16, "cor": None}),
            ]
        )

    def depois_de_registrar(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
        return texto("Combinado, seguimos daqui! Quer ver as opções no estoque?")

    def terceiro_turno(msgs: list[MensagemLLM]) -> RespostaRoteirizada:
        vistos["contexto_3"] = list(msgs)
        return texto("Certo!")

    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "chamar_vendedor", {"motivo": "pedido_do_cliente"})]
            ),
            texto("Vou chamar um vendedor 🙂"),
            texto("Cliente pediu ajuda."),  # resumo do handoff
            segundo_turno,
            depois_de_registrar,
            terceiro_turno,
        ]
    )
    await c.turno("oi, quero falar com uma pessoa")
    assert c.painel_repo.leads[c.lead_id].dono == "vendedor"

    # o vendedor assume, conversa e o cliente responde o que a ficha pede (qual iPhone)
    await c.handoff.assumir(c.loja_id, c.lead_id, _vendedor(c))
    c.vendedor_diz("Oi! Qual iPhone você procura?")
    c.cliente_diz_ao_vendedor("Quero o iPhone 16 de 128GB")
    await c.caso(c.conversa_id)  # IA em silencio: so marca como consumida
    assert len(c.llm.chamadas) == 3  # tool, resposta e resumo

    await c.handoff.devolver(c.loja_id, c.lead_id)
    assert c.painel_repo.leads[c.lead_id].dono == "ia"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado is False

    await c.turno("e aí? pode ser o iphone 16 de 128gb")

    contexto = vistos["contexto_1"]
    sistemas = [
        "".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))
        for m in contexto
        if m.papel == "system"
    ]
    devolucao = next(t for t in sistemas if "devolveu a conversa" in t)
    assert "Vendedor: Oi! Qual iPhone você procura?" in devolucao
    assert "Cliente: Quero o iPhone 16 de 128GB" in devolucao
    assert "não repita" in devolucao.lower()
    # a instrucao vem antes da mensagem do cliente e do estado do turno
    papeis = [m.papel for m in contexto]
    assert papeis.index("system") < len(papeis) - 2
    ultimo_user = contexto[-2]
    assert ultimo_user.papel == "user"
    assert [b.texto for b in ultimo_user.blocos if isinstance(b, BlocoTexto)] == [
        "e aí? pode ser o iphone 16 de 128gb"
    ]
    # o estado do turno nao manda mais perguntar o que ja foi respondido nem diz "vendedor chamado"
    estado_msg = sistemas[-1]
    assert "Um vendedor já foi chamado" not in estado_msg

    # no turno seguinte a ficha ja tem o iPhone que o cliente disse ao vendedor: o OBJETIVO DO
    # TURNO nao e mais o modelo/capacidade
    await c.turno("sim")
    ultimo_estado = [
        "".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))
        for m in vistos["contexto_3"]
        if m.papel == "system"
    ][-1]
    assert "PRÓXIMA PERGUNTA" not in ultimo_estado
    objetivo = ultimo_estado.split("OBJETIVO DO TURNO:")[1].split("\nNÃO chame")[0]
    assert "qual aparelho" not in objetivo.lower()
    assert "cor" in objetivo.lower()  # avancou para o passo seguinte da ficha


def _vendedor(c: Any) -> Any:
    from uuid import uuid4

    vendedor = uuid4()
    c.painel_repo.adicionar_vendedor(c.loja_id, vendedor, "Carla")
    return vendedor


async def test_marcas_do_estoque_da_loja_chegam_ao_bloco_da_loja() -> None:
    from app.application.config.modelos import LinhaEstoqueLocal
    from app.domain.estoque import Condicao
    from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

    c = await criar_cenario([texto("Oi! Qual aparelho você procura?")])
    linhas = [
        LinhaEstoqueLocal(
            "SS-1",
            ModeloAparelho.de("Galaxy S23", "Samsung"),
            Capacidade(256),
            "Preto",
            Condicao.NOVO,
            Dinheiro.de(1000),
            1,
            None,
        ),
        LinhaEstoqueLocal(
            "IP-1",
            ModeloAparelho.de("iPhone 15"),
            Capacidade(128),
            "Preto",
            Condicao.NOVO,
            Dinheiro.de(3000),
            1,
            None,
        ),
    ]
    await c.amb.casos.estoque.substituir(c.loja_id, linhas)
    await c.turno("oi")
    bloco_da_loja = c.llm.chamadas[0].sistema[1]
    assert "Samsung" in bloco_da_loja and "iPhone" in bloco_da_loja
