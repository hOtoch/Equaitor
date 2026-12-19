"""Gancho das perguntas do cliente: grava as abertas e avisa o modelo (a IA responde o FAQ)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao, perguntas
from app.application.config.entradas import EntradaPagamento
from app.application.config.modelos import Moeda, PerfilLoja
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.estoque import Condicao
from tests.unit.application.agente.apoio_processar import criar_cenario, texto

HORARIOS = {"seg": "09:00-18:00", "sab": "09:00-14:00"}
DOMINGO = date(2026, 11, 22)


def _perfil(**kw: Any) -> PerfilLoja:
    base: dict[str, Any] = {
        "nome_exibicao": "Loja Demo",
        "tom_de_voz": "",
        "endereco": "Rua das Palmeiras, 123, Centro",
        "horarios": HORARIOS,
        "whatsapp_contato": "",
    }
    base.update(kw)
    return PerfilLoja(**base)


def _ctx(
    *textos: str, perfil: PerfilLoja | None = None, moedas: tuple[Moeda, ...] = ()
) -> ContextoTurno:
    return ContextoTurno(
        moedas=moedas,
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=perfil or _perfil(),
        textos=textos,
        hoje=DOMINGO,
        agora=datetime(2026, 11, 22, 12, 0, tzinfo=UTC),
    )


def _ferramenta(nome: str) -> dict[str, Any]:
    return {"nome": nome, "entrada": {}, "saida": "{}", "erro": None, "latencia_ms": None}


# --- antes: grava as perguntas e avisa o modelo ---------------------------------------------------


async def test_antes_grava_as_perguntas_e_lista_o_que_responder() -> None:
    r = await perguntas.antes(_ctx("dá para buscar domingo? tem brinde?"), EstadoAtendimento())

    tipos = [(p["tipo"], p["dia"]) for p in r.estado.perguntas_abertas]
    assert tipos == [("horario_dia", "domingo"), ("brinde", None)]
    assert len(r.notas) == 1
    nota = r.notas[0]
    assert "No domingo a loja não abre." in nota
    assert "liberar_desconto" in nota and "brinde_ou_beneficio" in nota
    assert "também perguntou" in nota
    assert "uma pergunta" not in nota  # a pergunta do turno e do objetivo (spec 052)


async def test_antes_passa_a_observacao_do_horario_ao_faq() -> None:
    """EQ-406: a grade vira frase legivel e a observacao do horario chega na nota do turno."""
    perfil = _perfil(
        horarios={"seg": "09:00-18:00", "sab": "09:00-13:00"},
        horario_observacao="Feriados: fechado",
    )
    r = await perguntas.antes(_ctx("que horas vocês abrem?", perfil=perfil), EstadoAtendimento())
    assert "Segunda, das 9h às 18h" in r.notas[0]
    assert "Feriados: fechado" in r.notas[0]


async def test_antes_instrui_cada_tipo_sem_faq() -> None:
    r = await perguntas.antes(
        _ctx("tem desconto? quanto custa? aceita meu iphone 12 na troca?"), EstadoAtendimento()
    )
    nota = r.notas[0]
    assert "mais_desconto" in nota
    assert "calcular_proposta" in nota
    assert "registrar_usado" in nota


async def test_antes_pergunta_de_faq_sem_dado_manda_o_vendedor_confirmar() -> None:
    r = await perguntas.antes(
        _ctx("tem garantia?", perfil=_perfil(garantia=None)), EstadoAtendimento()
    )
    nota = r.notas[0].lower()
    assert "vendedor" in nota and "confirma" in nota
    assert "cadastr" not in nota and "não informado" not in nota


async def test_antes_com_garantia_cadastrada_traz_a_frase() -> None:
    perfil = _perfil(garantia="90 dias no seminovo, 1 ano no novo")
    r = await perguntas.antes(_ctx("tem garantia?", perfil=perfil), EstadoAtendimento())
    assert "Garantia: 90 dias no seminovo, 1 ano no novo." in r.notas[0]


async def test_antes_sem_perguntas_limpa_as_da_rodada_anterior() -> None:
    antigo = replace(EstadoAtendimento(), perguntas_abertas=({"tipo": "brinde", "dia": None},))
    r = await perguntas.antes(_ctx("quero o iphone 15 de 256gb"), antigo)
    assert r.estado.perguntas_abertas == ()
    assert r.notas == ()


async def test_antes_sem_perguntas_nao_mexe_no_estado() -> None:
    estado = EstadoAtendimento()
    r = await perguntas.antes(_ctx("oi, bom dia"), estado)
    assert r.estado is estado and r.notas == ()


async def test_antes_junta_as_mensagens_do_turno() -> None:
    r = await perguntas.antes(_ctx("oi", "tem garantia?", "e brinde?"), EstadoAtendimento())
    assert [p["tipo"] for p in r.estado.perguntas_abertas] == ["garantia", "brinde"]


async def test_antes_pergunta_outra_nao_gera_nota() -> None:
    r = await perguntas.antes(_ctx("o iphone tem face id?"), EstadoAtendimento())
    assert [p["tipo"] for p in r.estado.perguntas_abertas] == ["outra"]
    assert r.notas == ()


# --- depois: o codigo nao cola mais a linha do FAQ (spec 017) -------------------------------------


def _estado_com(*abertas: dict[str, Any]) -> EstadoAtendimento:
    return replace(EstadoAtendimento(), perguntas_abertas=abertas)


DOMINGO_ABERTA = {"tipo": "horario_dia", "dia": "domingo", "trecho": "dá para buscar domingo?"}


def test_depois_nao_existe() -> None:
    """Spec 017: a linha do FAQ nao e mais colada pelo codigo; a IA responde com a nota do turno."""
    assert not hasattr(perguntas, "depois")
    nomes = [g.__module__.rsplit(".", 1)[-1] + "." + g.__name__ for g in ganchos_padrao().depois]
    assert "perguntas.depois" not in nomes


# --- no turno completo (FakeLLM) --------------------------------------------------------------


def _blocos(m: MensagemLLM) -> str:
    return "\n".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


async def test_turno_pergunta_nao_coberta_nao_cola_nada() -> None:
    """Pergunta de FAQ que a IA nao respondeu: o codigo nao acrescenta a linha (estilo e da IA);
    a nota do turno (`antes`) e quem avisa o modelo."""
    c = await criar_cenario([texto("Tenho o iPhone 15 256GB. Você vai dar um aparelho na troca?")])
    await c.turno("dá para buscar domingo?")

    assert c.canal.textos == ["Tenho o iPhone 15 256GB. Você vai dar um aparelho na troca?"]
    assert "domingo" in "\n".join(
        _blocos(m) for m in c.llm.chamadas[0].mensagens if m.papel == "system"
    )  # a mensagem de estado avisou o modelo
    assert "faq_acrescentada" not in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert [p["tipo"] for p in estado.perguntas_abertas] == ["horario_dia"]


async def test_turno_pergunta_ja_coberta_nao_duplica() -> None:
    c = await criar_cenario([texto("No domingo a loja não abre. Qual iPhone você procura?")])
    await c.turno("dá para buscar domingo?")
    assert c.canal.textos == ["No domingo a loja não abre. Qual iPhone você procura?"]


async def test_turno_sem_pergunta_nao_muda_a_resposta() -> None:
    c = await criar_cenario([texto("Oi! Qual iPhone você procura?")])
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Qual iPhone você procura?"]


# --- #253: perguntas laterais ---------------------------------------------------------------------


def _com_condicao(condicao: Condicao) -> EstadoAtendimento:
    base = EstadoAtendimento()
    return replace(base, ficha=base.ficha.com_interesse(condicao=condicao))


async def test_antes_garantia_usa_a_condicao_do_aparelho_da_ficha() -> None:
    perfil = _perfil(garantia_novo="1 ano de fábrica", garantia_seminovo="90 dias")
    r = await perguntas.antes(
        _ctx("tem garantia?", perfil=perfil), _com_condicao(Condicao.SEMINOVO)
    )
    assert "Garantia do seminovo: 90 dias." in r.notas[0]
    assert "fábrica" not in r.notas[0]


async def test_antes_garantia_sem_condicao_traz_as_duas() -> None:
    perfil = _perfil(garantia_novo="1 ano de fábrica", garantia_seminovo="90 dias")
    r = await perguntas.antes(_ctx("tem garantia?", perfil=perfil), EstadoAtendimento())
    assert "1 ano de fábrica" in r.notas[0] and "90 dias" in r.notas[0]


async def test_antes_nota_fiscal_responde_com_o_cadastro() -> None:
    perfil = _perfil(nota_fiscal=True, nota_fiscal_observacao="Emitimos na hora")
    r = await perguntas.antes(_ctx("vocês emitem nota?", perfil=perfil), EstadoAtendimento())
    assert "Sim, emitimos nota fiscal. Emitimos na hora." in r.notas[0]


async def test_antes_nota_fiscal_sem_dado_manda_o_vendedor_confirmar() -> None:
    r = await perguntas.antes(_ctx("emite nota fiscal?"), EstadoAtendimento())
    nota = r.notas[0].lower()
    assert "vendedor" in nota and "confirma" in nota


async def test_antes_moeda_responde_com_as_moedas_do_pagamento() -> None:
    ctx = _ctx("aceita dólar?", moedas=(Moeda.DOLAR, Moeda.GUARANI))
    r = await perguntas.antes(ctx, EstadoAtendimento())
    assert "Aceitamos real, dólar e guarani; a cotação é a do dia, na loja." in r.notas[0]


async def test_antes_moeda_sem_moedas_extras_diz_so_real() -> None:
    r = await perguntas.antes(_ctx("aceita dólar?"), EstadoAtendimento())
    assert "Aceitamos só real." in r.notas[0]


async def test_antes_juros_debito_e_misto_mandam_chamar_consultar_preco() -> None:
    for fala, trecho in [
        ("tem juros?", "consultar_preco"),
        ("tem desconto no débito?", "forma='debito'"),
        ("dá pra pagar metade no pix e metade no cartão?", "forma='misto'"),
    ]:
        r = await perguntas.antes(_ctx(fala), EstadoAtendimento())
        assert trecho in r.notas[0], fala
    # o desconto no debito nao vira pedido de desconto
    r = await perguntas.antes(_ctx("tem desconto no débito?"), EstadoAtendimento())
    assert "liberar_desconto" not in r.notas[0]


async def test_antes_outra_com_outras_informacoes_manda_consultar_o_cadastro() -> None:
    perfil = _perfil(outras_informacoes="Vem na caixa lacrada, com cabo e manual.")
    r = await perguntas.antes(_ctx("vem com a caixa original?", perfil=perfil), EstadoAtendimento())
    nota = r.notas[0]
    assert "Outras informações" in nota
    assert "vendedor confirma" in nota


async def test_antes_outra_sem_outras_informacoes_continua_sem_nota() -> None:
    r = await perguntas.antes(_ctx("vem com a caixa original?"), EstadoAtendimento())
    assert r.notas == ()
    r = await perguntas.antes(
        _ctx("vem com a caixa original?", perfil=_perfil(outras_informacoes="  ")),
        EstadoAtendimento(),
    )
    assert r.notas == ()


async def test_turno_moeda_pelo_pagamento_da_loja() -> None:
    c = await criar_cenario([texto("Anotado! Qual iPhone você procura?")])
    atual = await c.amb.casos.obter_pagamento(c.loja_id)
    chave = atual.chave_pix
    await c.amb.casos.atualizar_pagamento(
        c.loja_id,
        EntradaPagamento(
            aceita_pix=True,
            aceita_debito=True,
            aceita_credito=True,
            chave_pix_tipo=chave.tipo.value if chave else None,
            chave_pix=chave.chave if chave else None,
            chave_pix_favorecido=chave.favorecido if chave else None,
            moedas=("dolar", "guarani"),
        ),
    )
    await c.turno("aceita dólar?")
    # spec 017: a resposta do FAQ vai na nota do turno; o codigo nao cola nada no texto da IA
    assert c.canal.textos == ["Anotado! Qual iPhone você procura?"]
    nota = "\n".join(_blocos(m) for m in c.llm.chamadas[0].mensagens if m.papel == "system")
    assert "Aceitamos real, dólar e guarani" in nota
    assert "cotação é a do dia, na loja" in nota


# --- VALOR_TROCA, FOTO e JUROS com "sem juros ate" (spec 015, caso real de 2026-12-07) ---------


async def test_antes_valor_da_troca_manda_o_maximo_sem_avarias_uma_vez() -> None:
    """ "Quanto vale o meu?" antes do fim da avaliacao: so o maximo sem avarias, uma vez, sem o
    preco com troca, e a IA volta a pergunta pendente. Nao vale a instrucao de PRECO ("so com a
    ficha completa")."""
    r = await perguntas.antes(_ctx("quanto vale o meu?"), EstadoAtendimento())
    (nota,) = r.notas
    assert "maximo_sem_avarias" in nota
    assert "uma vez" in nota
    assert "sem o preço com troca" in nota
    assert "pergunta pendente" not in nota
    assert "pergunte" not in nota.lower()
    assert "ficha completa" not in nota and "calcular_proposta" not in nota


async def test_antes_foto_manda_chamar_enviar_foto_com_o_sku_da_cor_pedida() -> None:
    r = await perguntas.antes(_ctx("Tem foto do desert?"), EstadoAtendimento())
    (nota,) = r.notas
    assert "enviar_foto" in nota
    assert "SKU" in nota and "cor" in nota
    assert "antes de escolher" in nota
    assert "não tem foto dessa cor" in nota


async def test_antes_juros_manda_usar_os_dados_sem_juros_do_cartao() -> None:
    """Spec 065: `cartao.frase_sem_juros` saiu do `consultar_preco`; a nota aponta os dados
    (`cartao.parcela_sem_juros` ou `cartao.sem_juros_so_no`) e a IA escreve."""
    r = await perguntas.antes(_ctx("da pra parcelar ate quanto sem juros?"), EstadoAtendimento())
    (nota,) = r.notas
    assert "frase_sem_juros" not in nota
    assert "cartao.parcela_sem_juros" in nota
    assert "cartao.sem_juros_so_no" in nota
    assert "cartao.sem_juros_ate" in nota
    assert "em até 1x" in nota  # nunca dito (a loja sem parcelamento sem juros)
