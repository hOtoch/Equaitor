"""Gancho `preco_pedido`: o cliente pediu o preco e o valor calculado no turno entra na resposta.

Eval real de 2026-12-04 (roteiro `formal`, PRD 008, problema 2): o cliente abriu com "Boa tarde.
Gostaria de informacoes sobre o iPhone 15 Pro Max 256 GB seminovo, valor a vista.".
`consultar_preco` devolveu R$ 6.499,00 (o `texto_pronto` de entao), mas a IA respondeu sem o valor e
perguntou da troca; o preco so saiu na 3a resposta (regra de 2026-11-30: preco em ate 2 mensagens).

Spec 059 (EQ-461): o codigo NAO cola mais a frase do valor nem a da estimativa da troca. O gancho so
atualiza o estado; quem cobra o valor e o verificador `falta` (uma reescrita) e, se a IA esquecer
mesmo assim, a resposta sai como esta e a falta fica registrada na Qualidade da IA.
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, SaidaProcessada, preco_pedido
from app.application.config.modelos import PerfilLoja

PEDIDO = (
    "Boa tarde. Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, valor à vista."
)
PIX = "R$ 6.499,00"
PARCELA = "R$ 415,36"
ABERTURA = "Boa tarde. Sou Lucas, especialista em iPhone da Loja Demo Celulares."
RESPOSTA_DA_IA = (
    f"{ABERTURA} O *iPhone 15 Pro Max seminovo de 256 GB*, na cor Titânio Azul e com bateria em "
    "89%, está entre as últimas unidades. A cor é muito elegante. "
    "Você vai dar um aparelho usado na troca?"
)


def _ctx(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, ""),
        textos=textos or (PEDIDO,),
        hoje=date(2026, 12, 4),
        agora=datetime(2026, 12, 4, 15, 0, tzinfo=UTC),
    )


def _preco(**mudancas: Any) -> dict[str, Any]:
    saida = {
        "status": "preco",
        "preco_pix": PIX,
        "cartao": {"parcelas": 18, "valor_parcela": PARCELA},
        "sku": "IP15PM-256-SEMI-AZUL",
    }
    saida.update(mudancas)
    return {
        "nome": "consultar_preco",
        "entrada": {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB"},
        "saida": saida,
        "erro": False,
    }


async def _rodar(texto: str, resultados: list[dict[str, Any]], *textos: str) -> SaidaProcessada:
    return await preco_pedido.processar(_ctx(*textos), EstadoAtendimento(), texto, resultados)


async def test_processar_nao_cola_preco() -> None:
    """Spec 059: a IA esqueceu o valor; o texto sai igual, sem frase colada e sem evento."""
    saida = await _rodar(RESPOSTA_DA_IA, [_preco()])
    assert saida.texto == RESPOSTA_DA_IA
    assert "R$" not in saida.texto
    assert saida.eventos == ()


async def test_cumprimento_com_pergunta_fica_na_abertura() -> None:
    """Revisao 1 do PR #208: "Oi, tudo certo?" era descartado como pergunta da IA."""
    texto = (
        "Oi, tudo certo? Sou Lucas, especialista da Loja Demo Celulares. "
        "O iPhone 15 Pro Max está entre as últimas unidades. Você vai dar um usado na troca?"
    )
    saida = await _rodar(texto, [_preco()])
    assert saida.texto == texto


async def test_sem_pergunta_da_ia_nada_e_colado() -> None:
    texto = "Boa escolha, esse modelo é muito pedido."
    saida = await _rodar(texto, [_preco()])
    assert saida.texto == texto and saida.eventos == ()


async def test_preco_nao_dito_nao_e_colado() -> None:
    """Spec 059: a IA nao trouxe o valor e o codigo deixa o texto como esta."""
    r = _preco(preco_pix="R$ 5.499,00", sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual a capacidade que você quer?"
    assert saida.eventos == ()


async def test_status_dois_precos_antigo_nao_entra_mais() -> None:
    r = _preco(status="dois_precos", preco_pix="R$ 5.499,00", sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual a capacidade que você quer?"


async def test_preco_com_o_valor_ja_na_resposta_nao_cola() -> None:
    r = _preco(preco_pix="R$ 5.499,00", sku=None)
    resposta = "O novo sai por R$ 5.499,00 à vista. Você tem algum aparelho para dar na troca?"
    saida = await _rodar(resposta, [r], "quanto custa o iphone 15?")
    assert saida.texto == resposta


async def test_faixa_antiga_nao_entra_mais() -> None:
    r = _preco(status="faixa", sku=None)
    saida = await _rodar("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual a capacidade que você quer?"


async def test_pedir_cor_nao_entra() -> None:
    r = _preco(status="pedir_cor", cores=["Preto", "Rosa"], sku=None)
    saida = await _rodar("Qual cor você quer?", [r], "quanto custa o iphone 15?")
    assert saida.texto == "Qual cor você quer?"


async def test_usa_o_ultimo_consultar_preco_sem_erro() -> None:
    velho = _preco(preco_pix="R$ 1,00")
    erro = {"nome": "consultar_preco", "entrada": {}, "saida": {"erro": "x"}, "erro": True}
    nota = await _falta("Posso ajudar?", [velho, _preco(), erro])
    assert nota is not None and "R$ 6.499,00" in nota and "R$ 1,00" not in nota


@pytest.mark.parametrize(
    ("caso", "texto", "resultados", "textos"),
    [
        ("preco_nao_liberado", RESPOSTA_DA_IA, [_preco(status="bloqueado")], ()),
        ("sem_consultar_preco", RESPOSTA_DA_IA, [], ()),
        ("erro_na_ferramenta", RESPOSTA_DA_IA, [{**_preco(), "erro": True}], ()),
        ("cliente_nao_pediu_preco", RESPOSTA_DA_IA, [_preco()], ("Oi, tudo bem?",)),
        (
            "valor_ja_no_texto",
            "Sai por *R$ 6.499,00* no Pix. Você vai dar um usado na troca?",
            [_preco()],
            (),
        ),
        ("texto_vazio", "  ", [_preco()], ()),
    ],
)
async def test_nao_mexe(
    caso: str, texto: str, resultados: list[dict[str, Any]], textos: tuple[str, ...]
) -> None:
    saida = await _rodar(texto, resultados, *textos)
    assert saida.texto == texto and saida.eventos == ()
    # bloqueado com o preco pedido: o texto fica, mas a pendencia liga (revisao do PR #433)
    esperado = caso == "preco_nao_liberado"
    assert (saida.estado is not None and saida.estado.preco_pendente) is esperado


async def test_mensagem_pronta_de_ferramenta_nao_mexe() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _rodar(ficha, [_preco(), pronta]) == SaidaProcessada(texto=ficha)


async def test_frase_com_outro_valor_nao_e_cortada() -> None:
    """Spec 054: o codigo nao corta mais nada do texto da IA; a conferencia do valor e da
    `validacao_saida`, fora deste gancho."""
    texto = "Sai por R$ 5.000,00 hoje. Vai dar um usado?"
    saida = await _rodar(texto, [_preco()])
    assert saida.texto == texto


# --- estimativa da troca (spec 010, T4; spec 015, T3) ---

ABERTA = {
    "maximo_sem_avarias": "R$ 2.000,00",
    "instrucao": "Não diga este valor; use só se o cliente perguntar.",
}


def _usado(**mudancas: Any) -> dict[str, Any]:
    estimativa = {
        "tipo": "estimado",
        "valor": "R$ 2.000,00",
        "diferenca": None,
    }
    estimativa.update(mudancas)
    return {
        "nome": "registrar_usado",
        "entrada": {"tem_troca": True, "modelo": "iPhone 13", "capacidade": "128GB"},
        "saida": {"status": "ok", "estimativa_troca": estimativa},
        "erro": False,
    }


def _usado_aberto() -> dict[str, Any]:
    return {
        "nome": "registrar_usado",
        "entrada": {"tem_troca": True, "modelo": "iPhone 11", "capacidade": "256GB"},
        "saida": {"status": "ok", "estimativa_troca": dict(ABERTA)},
        "erro": False,
    }


async def test_processar_nao_cola_estimativa() -> None:
    """Spec 059: a IA respondeu sem o valor da troca; nada e colado e a estimativa continua
    marcada como dita (a IA nao repete a cobranca a cada turno)."""
    resposta = f"{ABERTURA} Anotei a bateria. Quando você pretende fazer a compra?"
    saida = await _rodar(resposta, [_usado()], "bateria em 90%")
    assert saida.texto == resposta
    assert saida.eventos == ()
    assert saida.estado is not None and saida.estado.estimativa_troca_dita is True


async def test_estimativa_ja_no_texto_nao_mexe_no_texto_mas_marca_como_dita() -> None:
    texto = "O seu iPhone 13 vale cerca de R$ 2.000,00. Quando você pretende comprar?"
    saida = await _rodar(texto, [_usado()], "bateria em 90%")
    assert saida.texto == texto and saida.eventos == ()
    assert saida.estado is not None and saida.estado.estimativa_troca_dita is True


async def test_estimativa_ja_dita_ou_com_erro_nao_mexe() -> None:
    """Estimativa ja dita (sem `tipo: estimado`: so os valores e a instrucao), com erro ou
    ausente: o gancho nao age."""
    texto = "Anotei. A tela dele está trincada?"
    ja_dita = {
        "nome": "registrar_usado",
        "entrada": {},
        "saida": {"status": "ok", "estimativa_troca": {"valor": "R$ 2.000,00", "diferenca": None}},
        "erro": False,
    }
    assert await _rodar(texto, [ja_dita], "troca") == SaidaProcessada(texto=texto)
    assert await _rodar(texto, [{**_usado(), "erro": True}], "troca") == SaidaProcessada(
        texto=texto
    )
    sem_estimativa = {**_usado(), "saida": {"status": "ok"}}
    assert await _rodar(texto, [sem_estimativa], "troca") == SaidaProcessada(texto=texto)


async def test_preco_e_estimativa_no_mesmo_turno_nao_colam_nada() -> None:
    texto = "Anotei o seu usado. Qual a saúde da bateria?"
    saida = await _rodar(texto, [_preco(), _usado()], PEDIDO)
    assert saida.texto == texto and saida.eventos == ()


# --- caso real de 2026-12-07: as respostas 14 a 20 repetiam a estimativa -------------------

# respostas reais da IA (transcricao do caso, sem dado de cliente), como entrada do gancho
RESPOSTAS_REAIS_DA_IA = {
    14: (
        "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. É só uma "
        "pré-análise, a loja confirma o valor com o aparelho em mãos. Com a troca, o iPhone 16 "
        "Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no "
        "cartão. A tela dele está trincada ou com algum dano?"
    ),
    16: (
        "Beleza, a tela tá sem danos. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se "
        "estiver sem detalhes, como pré-análise, e a loja confirma com o aparelho em mãos. Com a "
        "troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix ou 18x a "
        "partir de R$ 255,96 no cartão. O vidro traseiro tá trincado ou danificado?"
    ),
    20: (
        "A carcaça também tá sem marcas ou amassados. Pela tabela, seu iPhone 11 256GB vale até "
        "R$ 1.050,00 se estiver sem detalhes, como pré-análise, e a loja confirma com o "
        "aparelho em mãos. Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de "
        "R$ 3.950,00 no Pix ou 18x a partir de R$ 255,96 no cartão. Qual a saúde da bateria dele "
        "em Ajustes > Bateria > Saúde da Bateria?"
    ),
}


@pytest.mark.parametrize("n", sorted(RESPOSTAS_REAIS_DA_IA))
async def test_caso_real_2026_12_07_avaliacao_aberta_nao_cola_nada(n: int) -> None:
    """Caso de 2026-12-07 (simulador, loja demo): do "256gb" a carcaca, `registrar_usado`
    devolvia o `texto_pronto` e o gancho o colava a cada resposta. Agora a avaliacao aberta so
    traz o maximo sem avarias, sem `texto_pronto`: o gancho nao acrescenta nada, e o estado nao
    marca a estimativa como dita."""
    resposta = RESPOSTAS_REAIS_DA_IA[n]
    saida = await _rodar(resposta, [_usado_aberto()], "Nao")
    assert saida == SaidaProcessada(texto=resposta)
    assert saida.estado is None


async def test_caso_real_2026_12_07_sem_valor_da_ia_nada_e_colado() -> None:
    """Mesmo quando a IA responde so a pergunta (sem valor), a avaliacao aberta fica sem valor."""
    resposta = "Beleza, a tela tá sem danos. O vidro traseiro tá trincado ou danificado?"
    saida = await _rodar(resposta, [_usado_aberto()], "Nao")
    assert saida.texto == resposta
    assert "R$" not in saida.texto


# --- verificador `falta` (spec 017, T3): o que faltou, para a IA reescrever ---


async def _falta(texto: str, resultados: list[dict[str, Any]], *textos: str) -> str | None:
    return await preco_pedido.falta(_ctx(*textos), EstadoAtendimento(), texto, resultados)


async def test_falta_o_valor_pedido_devolve_a_nota_com_os_valores_exatos() -> None:
    nota = await _falta(RESPOSTA_DA_IA, [_preco()])
    assert nota is not None
    assert PIX in nota and PARCELA in nota and "18x" in nota
    assert "texto_pronto" not in nota


async def test_falta_none_com_o_valor_no_texto() -> None:
    texto = "Sai por *R$ 6.499,00* no Pix ou 18x de R$ 415,36. Você vai dar um usado na troca?"
    assert await _falta(texto, [_preco()]) is None


async def test_falta_o_parcelamento_quando_so_o_pix_saiu() -> None:
    texto = "Sai por *R$ 6.499,00* no Pix. Você vai dar um usado na troca?"
    nota = await _falta(texto, [_preco()])
    assert nota is not None and PARCELA in nota and "18x" in nota and PIX not in nota


async def test_falta_o_pix_quando_so_a_parcela_saiu() -> None:
    texto = "Parcelamos em 18x de R$ 415,36. Você vai dar um usado na troca?"
    nota = await _falta(texto, [_preco()])
    assert nota is not None and PIX in nota and PARCELA not in nota


@pytest.mark.parametrize(
    "texto",
    [
        "Sai por *R$ 6.500,00* no Pix ou 18x de R$ 415,36. Vai dar um usado?",  # Pix arredondado
        "Sai por *R$ 6.499,00* no Pix ou 18x de R$ 415,00. Vai dar um usado?",  # parcela errada
    ],
)
async def test_falta_valor_arredondado_conta_como_ausente(texto: str) -> None:
    assert await _falta(texto, [_preco()]) is not None


@pytest.mark.parametrize(
    "texto",
    [
        "Sai por 6.499,00 no Pix ou 18x de 415,36. Vai dar um usado?",  # sem "R$"
        "Sai por R$6.499 no Pix ou 18x de R$415,36. Vai dar um usado?",  # sem espaco nem centavos
    ],
)
async def test_falta_aceita_o_valor_exato_em_outro_formato(texto: str) -> None:
    assert await _falta(texto, [_preco()]) is None


async def test_falta_loja_sem_cartao_so_cobra_o_pix() -> None:
    r = _preco()
    del r["saida"]["cartao"]
    assert await _falta("Sai por R$ 6.499,00 no Pix. Vai dar um usado?", [r]) is None
    nota = await _falta(RESPOSTA_DA_IA, [r])
    assert nota is not None and PIX in nota


async def test_falta_troca_que_cobre_o_aparelho_nao_cobra_pix_nem_parcela() -> None:
    r = _preco(preco_pix="R$ 0,00", com_troca={"troca_cobre_o_aparelho": True})
    del r["saida"]["cartao"]
    assert await _falta("A sua troca cobre o aparelho. Vai ao balcão?", [r]) is None


async def test_falta_a_estimativa_da_troca() -> None:
    nota = await _falta("Anotei a bateria. Quando pretende comprar?", [_usado()], "bateria em 90%")
    assert nota is not None and "R$ 2.000,00" in nota
    assert "texto_pronto" not in nota


async def test_falta_com_preco_e_estimativa_cita_so_o_que_nao_veio() -> None:
    texto = "Sai por *R$ 6.499,00* no Pix ou 18x de R$ 415,36. Você vai dar um usado na troca?"
    nota = await _falta(texto, [_preco(), _usado()])
    assert nota is not None and "R$ 2.000,00" in nota and "6.499" not in nota


@pytest.mark.parametrize(
    ("caso", "texto", "resultados", "textos"),
    [
        ("preco_nao_liberado", RESPOSTA_DA_IA, [_preco(status="bloqueado")], ()),
        ("sem_consultar_preco", RESPOSTA_DA_IA, [], ()),
        ("erro_na_ferramenta", RESPOSTA_DA_IA, [{**_preco(), "erro": True}], ()),
        ("cliente_nao_pediu_preco", RESPOSTA_DA_IA, [_preco()], ("Oi, tudo bem?",)),
        ("texto_vazio", "  ", [_preco()], ()),
        ("avaliacao_aberta", "Anotei. Qual a bateria?", [_usado_aberto()], ()),
    ],
)
async def test_falta_none_quando_o_gancho_nao_age(
    caso: str, texto: str, resultados: list[dict[str, Any]], textos: tuple[str, ...]
) -> None:
    assert await _falta(texto, resultados, *textos) is None


async def test_falta_none_com_mensagem_pronta_de_ferramenta() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await _falta(ficha, [_preco(), pronta]) is None


def _a_partir_de() -> dict[str, Any]:
    return {
        "nome": "consultar_preco",
        "entrada": {"modelo": "iPhone 15"},
        "saida": {
            "status": "a_partir_de",
            "a_partir_de": {"preco_pix": "R$ 4.299,00", "capacidade": "128GB"},
            "faltam": ["capacidade"],
        },
        "erro": False,
    }


async def test_a_partir_de_tambem_e_cobrado_pelo_verificador() -> None:
    """Spec 059 (contrato da T1): `a_partir_de` e um status com valor, como `preco`."""
    r = _a_partir_de()
    nota = await _falta("Qual a capacidade que você quer?", [r], "quanto custa o iphone 15?")
    assert nota is not None and "R$ 4.299,00" in nota
    ok = await _falta("Sai a partir de R$ 4.299,00. Qual a capacidade?", [r], "quanto custa?")
    assert ok is None


async def test_a_partir_de_mantem_a_pendencia_mesmo_com_o_valor_no_texto() -> None:
    """O valor exato ainda nao saiu: o pedido continua pendente."""
    r = _a_partir_de()
    saida = await _rodar("Sai a partir de R$ 4.299,00. Qual a capacidade?", [r], "quanto custa?")
    assert saida.texto == "Sai a partir de R$ 4.299,00. Qual a capacidade?"
    assert saida.estado is not None and saida.estado.preco_pendente is True


# --- caso real de 2026-12-11: o preco pedido nao se perde (spec 026) ------------------------

# A cliente pediu o valor de dois iPhone 15 ("Ai, rosa e minha cor! Quanto fica cada um?"), a
# `consultar_preco` bloqueou por falta da data da compra e a IA perguntou a data. No turno seguinte
# ela respondeu so "Queria ainda essa semana se possivel": sem novo "quanto fica?" o pedido se
# perdia e a IA elogiou de novo a cor e a capacidade e perguntou da troca, sem passar o valor.
RESPOSTA_REAL_DA_IA_2026_12_11 = (
    "A cor rosa e os 256GB são uma ótima combinação para guardar muitas fotos e vídeos. "
    "Você vai dar um aparelho usado na troca?"
)
SO_A_DATA = "Queria ainda essa semana se possível"
PENDENTE = EstadoAtendimento(preco_pendente=True)


def _preco_novo() -> dict[str, Any]:
    return _preco(
        preco_pix="R$ 5.499,00", cartao={"parcelas": 18, "valor_parcela": "R$ 356,34"}, sku=None
    )


async def _rodar_pendente(
    texto: str, resultados: list[dict[str, Any]], estado: EstadoAtendimento = PENDENTE
) -> SaidaProcessada:
    return await preco_pedido.processar(_ctx(SO_A_DATA), estado, texto, resultados)


async def test_regressao_2026_12_11_pendencia_sem_o_valor_continua_e_nada_e_colado() -> None:
    """Spec 059: a IA esqueceu o valor; o texto sai igual e o pedido continua pendente (o
    proximo turno cobra de novo)."""
    saida = await _rodar_pendente(RESPOSTA_REAL_DA_IA_2026_12_11, [_preco_novo()])
    assert saida.texto == RESPOSTA_REAL_DA_IA_2026_12_11
    assert saida.eventos == ()
    assert saida.estado is None or saida.estado.preco_pendente is True


async def test_pendencia_com_o_valor_ja_no_texto_apaga_sem_colar() -> None:
    resposta = "Essa semana dá. O novo sai por R$ 5.499,00 à vista. Qual a bateria do seu usado?"
    saida = await _rodar_pendente(resposta, [_preco_novo()])
    assert saida.texto == resposta
    assert saida.estado is not None and saida.estado.preco_pendente is False


async def test_preco_simples_com_o_valor_na_resposta_apaga_a_pendencia() -> None:
    resposta = "Fica R$ 6.499,00 no Pix. Você vai dar um aparelho usado na troca?"
    saida = await _rodar_pendente(resposta, [_preco()])
    assert saida.texto == resposta
    assert saida.estado is not None and saida.estado.preco_pendente is False


@pytest.mark.parametrize(
    "resultado",
    [
        _preco(status="bloqueado", preco_pix=None, sku=None),
        _preco(status="pedir_cor", preco_pix=None, cores=["Preto", "Rosa"], sku=None),
    ],
)
async def test_bloqueado_ou_pedir_cor_mantem_a_pendencia(resultado: dict[str, Any]) -> None:
    saida = await _rodar_pendente("Qual a data da compra?", [resultado])
    assert saida.texto == "Qual a data da compra?"
    assert saida.estado is None or saida.estado.preco_pendente is True


async def test_sem_a_ferramenta_a_pendencia_fica() -> None:
    saida = await _rodar_pendente(RESPOSTA_REAL_DA_IA_2026_12_11, [])
    assert saida.estado is None or saida.estado.preco_pendente is True


async def test_pendencia_apagada_com_estimativa_no_mesmo_turno_guarda_os_dois() -> None:
    resposta = "Anotei. O novo sai por R$ 5.499,00. Qual a saúde da bateria?"
    saida = await _rodar_pendente(resposta, [_preco_novo(), _usado()])
    assert saida.estado is not None
    assert saida.estado.preco_pendente is False
    assert saida.estado.estimativa_troca_dita is True


async def test_falta_pendencia_sem_consultar_preco_manda_chamar_a_ferramenta() -> None:
    nota = await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, [])
    assert nota is not None
    assert "consultar_preco" in nota and "texto_pronto" not in nota
    assert "suas palavras" in nota


async def test_falta_pendencia_com_a_ferramenta_chamada_nao_cobra_a_chamada() -> None:
    # bloqueado/pedir_cor: a IA seguiu a ferramenta (pergunta ou lista de cores)
    bloqueado = _preco(status="bloqueado", preco_pix=None, sku=None)
    assert await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, "Qual a data?", [bloqueado]) is None


async def test_falta_com_preco_na_ferramenta_e_fora_do_texto_cobra_o_valor_pela_pendencia() -> None:
    nota = await preco_pedido.falta(
        _ctx(SO_A_DATA), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, [_preco_novo()]
    )
    assert nota is not None and "R$ 5.499,00" in nota and "R$ 356,34" in nota


async def test_falta_sem_pendencia_e_sem_pedido_nao_cobra() -> None:
    assert (
        await preco_pedido.falta(
            _ctx(SO_A_DATA), EstadoAtendimento(), RESPOSTA_REAL_DA_IA_2026_12_11, []
        )
        is None
    )


async def test_falta_pedido_do_proprio_turno_sem_ferramenta_fica_so_com_a_nota_de_entrada() -> None:
    """O pedido novo ja recebe a nota de entrada; a cobranca da ferramenta e so para a pendencia
    que vem de um turno anterior (evita reescrita a cada "quanto custa o frete?")."""
    assert (
        await preco_pedido.falta(_ctx(PEDIDO), PENDENTE, RESPOSTA_REAL_DA_IA_2026_12_11, []) is None
    )


async def test_falta_mensagem_pronta_nao_cobra() -> None:
    ficha = "Confere seu pedido:\n\niPhone 15 Pro Max 256GB.\n\nEstá tudo certo?"
    pronta = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"bloqueado": False, "mensagem_ao_cliente": ficha},
        "erro": False,
    }
    assert await preco_pedido.falta(_ctx(SO_A_DATA), PENDENTE, ficha, [pronta]) is None


async def test_bloqueado_com_pedido_no_turno_liga_a_pendencia() -> None:
    """Revisao do PR #433: a pendencia so liga quando a `consultar_preco` do turno bloqueia ou
    pede a cor, com o cliente pedindo o preco."""
    bloqueado = _preco(status="bloqueado", preco_pix=None, sku=None)
    saida = await preco_pedido.processar(
        _ctx(PEDIDO), EstadoAtendimento(), "Para quando é a compra?", [bloqueado]
    )
    assert saida.estado is not None and saida.estado.preco_pendente is True


async def test_pedido_sem_consultar_preco_nao_liga_a_pendencia() -> None:
    saida = await preco_pedido.processar(
        _ctx("qual o valor do frete?"), EstadoAtendimento(), "A entrega é grátis.", []
    )
    assert saida.estado is None or saida.estado.preco_pendente is False


async def test_ficha_da_proposta_apaga_a_pendencia() -> None:
    """Revisao do PR #433: a ficha (`calcular_proposta`) ja traz o valor; a pendencia acaba."""
    ficha = {
        "nome": "calcular_proposta",
        "entrada": {},
        "saida": {"mensagem_ao_cliente": "Ficha: total R$ 5.000,00"},
        "erro": False,
    }
    saida = await _rodar_pendente("Ficha: total R$ 5.000,00", [ficha])
    assert saida.estado is not None and saida.estado.preco_pendente is False
