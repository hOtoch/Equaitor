"""Spec 052 (EQ-394): as ferramentas de negociacao, fechamento e recontato devolvem so fatos e o
`passo` candidato (quem escolhe e o `decidir`); nenhuma ordem de pergunta nem de tamanho no retorno.

Casos de origem: 2026-12-17, "Como posso te chamar e quer conferir esse modelo?" (duas ordens de
pergunta no mesmo turno) e a familia de ordens "uma frase", "siga com a proxima pergunta".
"""

from __future__ import annotations

import json
import re
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import pytest

from app.application.agente.contexto import ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import (
    MSG_CLIENTE_GENERICA,
    CatalogoFerramentas,
    ResultadoFerramenta,
)
from app.application.agente.ferramentas._comum import _Saida
from app.application.config.entradas import EntradaPagamento
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.proximo_passo import Candidato, MotivoSemPergunta, Passo
from app.domain.valores import Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    ITENS_PADRAO,
    USADO_EXEMPLO,
    Ambiente,
    agendar,
    confirmar,
    criar_ambiente,
    item,
    na_rodada,
)

VAZIO = EstadoAtendimento()
AGORA_UTC = datetime(2026, 11, 20, 13, 0, tzinfo=UTC)  # sexta, 10h em Sao Paulo

# ordem de pergunta ou de tamanho: nada disso pode voltar de ferramenta (a ficha e o fechamento
# literais ficam de fora, e so a `mensagem_ao_cliente` deles)
_ORDEM = re.compile(
    r"\bpergunte\b|\bpergunta ao cliente\b|\bpeça ao cliente\b|\bpeça\b|pr[óo]xima pergunta"
    r"|proxima_pergunta|uma pergunta|\b(uma|duas|meia) frases?\b|termine com"
    r"|ofereça ao cliente estas",
    re.IGNORECASE,
)


def _sem_ordem(r: ResultadoFerramenta) -> None:
    conteudo = {k: v for k, v in r.conteudo.items() if k != "mensagem_ao_cliente"}
    texto = json.dumps(conteudo, ensure_ascii=False)
    assert _ORDEM.search(texto) is None, texto
    pronto = r.conteudo.get("texto_pronto")
    if pronto is not None:
        assert not str(pronto).rstrip().endswith("?"), pronto


def _passo(r: ResultadoFerramenta) -> Candidato:
    assert r.passo is not None, r.conteudo
    return r.passo


async def _com_ficha(amb: Ambiente, interesse: dict[str, Any] = INTERESSE_16) -> EstadoAtendimento:
    estado, _ = await amb.seq(
        VAZIO,
        ("registrar_interesse", interesse),
        ("consultar_estoque", interesse),
        ("registrar_usado", USADO_EXEMPLO),
        ("registrar_compra", COMPRA_HOJE_12X),
        ("calcular_proposta", {}),
    )
    return estado


async def _pedido_confirmado(amb: Ambiente, *, motoboy: bool = False) -> EstadoAtendimento:
    if motoboy:
        perfil = await amb.casos.obter_perfil(amb.loja_id)
        assert perfil is not None
        await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, entrega_motoboy=True))
    return await confirmar(amb, await _com_ficha(amb))


def _com_relogio(amb: Ambiente) -> Ambiente:
    return replace(amb, ctx=replace(amb.ctx, agora=lambda: AGORA_UTC))


# --- calcular_proposta --------------------------------------------------------------------


async def test_ficha_incompleta_devolve_a_pendencia_como_passo_sem_pergunta() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("calcular_proposta", {}, VAZIO)
    assert r.conteudo["bloqueado"] is True
    assert "proxima_pergunta" not in r.conteudo
    assert _passo(r).passo is Passo.MODELO
    _sem_ordem(r)


async def test_ficha_pronta_e_documento_literal() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("calcular_proposta", {}, (await _com_ficha(amb)))
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.DOCUMENTO
    assert r.conteudo["mensagem_ao_cliente"].rstrip().endswith("?")  # a ficha continua literal
    _sem_ordem(r)


# --- liberar_desconto ---------------------------------------------------------------------


async def test_desconto_com_ficha_no_ar_aceita_oferta_e_o_texto_nao_pergunta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "achou caro"}, estado
    )
    assert not r.erro
    c = _passo(r)
    assert c.passo is Passo.ACEITA_OFERTA
    pronto = r.conteudo["texto_pronto"]
    assert pronto.startswith("Consigo melhorar pra você: fica ") and "de desconto" not in pronto
    assert "Vamos prosseguir com essa oferta" not in pronto
    _sem_ordem(r)


async def test_desconto_sem_ficha_com_preco_mostrado_nao_cobra_pergunta() -> None:
    amb = await criar_ambiente()
    estado = replace(VAZIO, preco_mostrado={"sku": "IP16-128-PRETO", "preco_pix": "4830.00"})
    r = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "achou caro"}, estado
    )
    assert not r.erro and r.conteudo["texto_pronto"].startswith("Consigo ")
    assert r.passo is None
    _sem_ordem(r)


async def test_desconto_antes_do_preco_so_anota() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "quer desconto"}, VAZIO
    )
    assert r.conteudo["negociacao_adiada"] is True and r.passo is None
    _sem_ordem(r)


async def test_cor_mais_barata_primeiro_aceita_oferta_com_a_cor() -> None:
    amb = await criar_ambiente(
        [*ITENS_PADRAO, item("IP16-128-ROSA", "iPhone 16", 128, "Rosa", 4630)]
    )
    estado = replace(
        await _com_ficha(amb, {**INTERESSE_16, "cor": "Preto"}),
        preco_mostrado={"sku": "IP16-128-PRETO", "preco_pix": "4830.00"},
    )
    r = await na_rodada(amb, "r2").rodar(
        "liberar_desconto", {"pedido": "mais_desconto", "motivo": "achou caro"}, estado
    )
    assert r.conteudo["cor_mais_barata_oferecida"] is True
    c = _passo(r)
    assert c.passo is Passo.ACEITA_OFERTA and c.detalhe == {"cor": "Rosa"}
    _sem_ordem(r)


async def test_desconto_acima_do_teto_passa_ao_vendedor_sem_pergunta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = None
    for n in range(10):
        r = await na_rodada(amb, f"r{n + 2}").rodar(
            "liberar_desconto", {"pedido": "mais_desconto", "motivo": "quer mais"}, estado
        )
        estado = r.estado
        if estado.handoff_solicitado:
            break
    assert r is not None and r.conteudo["passou_ao_vendedor"] is True
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.HANDOFF
    _sem_ordem(r)


async def test_brinde_anotado_nao_manda_perguntar() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "liberar_desconto", {"pedido": "brinde_ou_beneficio", "motivo": "quer uma capinha"}, VAZIO
    )
    assert r.conteudo["brinde_anotado"] is True
    _sem_ordem(r)


async def test_vendedor_ja_acionado_e_handoff() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "liberar_desconto",
        {"pedido": "mais_desconto", "motivo": "quer mais"},
        replace(VAZIO, handoff_solicitado=True),
    )
    assert _passo(r).motivo is MotivoSemPergunta.HANDOFF


# --- comparar_concorrente -----------------------------------------------------------------

_TETO_150 = Decimal("3")


async def _amb_concorrente(preco: int = 3470) -> tuple[Ambiente, dict[str, str]]:
    sku = "IP17-256-AZUL"
    amb = await criar_ambiente([*ITENS_PADRAO, item(sku, "iPhone 17", 256, "Azul", preco)])
    original = amb.casos.obter_preco

    async def obter(loja_id: Any) -> Any:
        config = await original(loja_id)
        return replace(config, politica=replace(config.politica, teto_pct=_TETO_150))

    amb.casos.obter_preco = obter  # type: ignore[method-assign]
    return amb, {"sku": sku, "preco_pix": f"{preco}.00"}


async def test_concorrente_sem_preco_mostrado_nao_manda_perguntar() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("comparar_concorrente", {"valor": "4500", "forma": "pix"}, VAZIO)
    assert r.conteudo["status"] == "sem_preco_mostrado"
    _sem_ordem(r)


async def test_concorrente_nosso_menor_com_contraproposta_aceita_oferta() -> None:
    amb, mostrado = await _amb_concorrente()
    r = await na_rodada(amb, "r2", "se fizer 3.600 eu fecho").rodar(
        "comparar_concorrente",
        {"valor": "3600", "forma": "pix", "origem": "contraproposta"},
        replace(VAZIO, preco_mostrado=mostrado),
    )
    assert r.conteudo["status"] == "nosso_menor"
    assert _passo(r).passo is Passo.ACEITA_OFERTA
    assert "Vamos prosseguir com essa oferta" not in r.conteudo["texto_pronto"]
    _sem_ordem(r)


async def test_concorrente_nosso_menor_sem_ficha_nao_cobra_pergunta() -> None:
    amb, mostrado = await _amb_concorrente()
    r = await na_rodada(amb, "r2", "na outra loja ta 4.999").rodar(
        "comparar_concorrente",
        {"valor": "4999", "forma": "pix"},
        replace(VAZIO, preco_mostrado=mostrado),
    )
    assert r.conteudo["status"] == "nosso_menor" and r.passo is None
    _sem_ordem(r)


async def test_concorrente_coberto_com_desconto_e_contraproposta_aceita_oferta() -> None:
    amb, mostrado = await _amb_concorrente()
    r = await na_rodada(amb, "r2", "se fizer 3.420 eu fecho").rodar(
        "comparar_concorrente",
        {"valor": "3420", "forma": "pix", "origem": "contraproposta"},
        replace(VAZIO, preco_mostrado=mostrado),
    )
    assert r.conteudo["status"] == "desconto"
    assert r.conteudo["texto_pronto"] == (f"Consigo fechar: sai por *{Dinheiro.de(3420)}* à vista.")
    assert _passo(r).passo is Passo.ACEITA_OFERTA
    _sem_ordem(r)


async def test_concorrente_com_ficha_no_ar_aceita_oferta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2", "na outra loja ta mais barato").rodar(
        "comparar_concorrente", {"valor": "4700", "forma": "pix"}, estado
    )
    assert r.conteudo["status"] in {"desconto", "vendedor"}, r.conteudo
    if r.conteudo["status"] == "desconto":
        assert _passo(r).passo is Passo.ACEITA_OFERTA
    _sem_ordem(r)


async def test_concorrente_acima_do_teto_passa_ao_vendedor() -> None:
    amb, mostrado = await _amb_concorrente(5000)
    r = await na_rodada(amb, "r2", "na outra loja ta 4.500").rodar(
        "comparar_concorrente",
        {"valor": "4500", "forma": "pix"},
        replace(VAZIO, preco_mostrado=mostrado),
    )
    assert r.conteudo["status"] == "vendedor"
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.HANDOFF
    _sem_ordem(r)


# --- confirmar_pedido, fechar_acordo, chamar_vendedor -------------------------------------


async def test_confirmar_pedido_sem_motoboy_combina_o_horario_da_retirada() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r-sim", "sim, pode fechar").rodar("confirmar_pedido", {}, estado)
    assert not r.erro and "proxima_pergunta" not in r.conteudo
    c = _passo(r)
    assert c.passo is Passo.HORARIO_RETIRADA
    assert c.detalhe.get("dia") == "hoje"
    assert "9h" in c.detalhe.get("funcionamento", "")
    _sem_ordem(r)


async def test_confirmar_pedido_com_motoboy_pergunta_a_entrega() -> None:
    amb = _com_relogio(await criar_ambiente())
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, entrega_motoboy=True))
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r-sim", "sim").rodar("confirmar_pedido", {}, estado)
    assert not r.erro
    assert _passo(r).passo is Passo.ENTREGA
    assert r.conteudo["opcoes_entrega"] == ["retirada na loja", "entrega por motoboy"]
    _sem_ordem(r)


async def test_confirmar_pedido_na_mesma_rodada_da_ficha_volta_a_ficha_correta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await amb.rodar("confirmar_pedido", {}, estado)  # a ficha foi mostrada nesta rodada
    assert r.erro and r.conteudo["recusa"] is True
    assert "passo" not in r.conteudo
    assert _passo(r).passo is Passo.FICHA_CORRETA
    _sem_ordem(r)


async def test_confirmar_pedido_com_fala_que_nao_e_aceite_volta_a_ficha_correta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await na_rodada(amb, "r2", "e se eu pagar no pix?").rodar("confirmar_pedido", {}, estado)
    assert r.erro and r.conteudo["recusa"] is True
    assert _passo(r).passo is Passo.FICHA_CORRETA
    _sem_ordem(r)


async def test_confirmar_pedido_sem_ficha_mostrada_nao_manda_perguntar() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("confirmar_pedido", {}, VAZIO)
    assert r.erro
    _sem_ordem(r)


async def test_fechar_acordo_ok_e_documento_literal() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await agendar(amb, await _pedido_confirmado(amb))
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert not r.erro, r.conteudo
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.DOCUMENTO
    _sem_ordem(r)


async def test_fechar_acordo_sem_retirada_devolve_o_passo_da_entrega() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _pedido_confirmado(amb)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and "proxima_pergunta" not in r.conteudo
    assert _passo(r).passo is Passo.HORARIO_RETIRADA
    _sem_ordem(r)


async def test_fechar_acordo_com_ficha_incompleta_devolve_a_pendencia() -> None:
    amb = await criar_ambiente()
    estado = replace(
        await _com_ficha(amb), ficha=(await _com_ficha(amb)).ficha.com(data_prevista_compra=None)
    )
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and r.conteudo["faltam"] == ["data prevista da compra"]
    assert "proxima_pergunta" not in r.conteudo
    assert _passo(r).passo is Passo.DATA
    _sem_ordem(r)


async def test_fechar_acordo_sem_o_sim_do_cliente_volta_a_ficha_correta() -> None:
    amb = await criar_ambiente()
    estado = await _com_ficha(amb)
    r = await amb.rodar("fechar_acordo", {}, estado)
    assert r.erro and r.conteudo["recusa"] is True
    assert _passo(r).passo is Passo.FICHA_CORRETA
    _sem_ordem(r)


@pytest.mark.parametrize(
    ("motivo", "fala", "esperado"),
    [
        ("pedido_do_cliente", "quero falar com um atendente", MotivoSemPergunta.HANDOFF),
        ("pos_venda", "comprei ai e o aparelho parou de funcionar", MotivoSemPergunta.HANDOFF),
    ],
)
async def test_chamar_vendedor_e_handoff(
    motivo: str, fala: str, esperado: MotivoSemPergunta
) -> None:
    amb = na_rodada(await criar_ambiente(), "r1", fala)
    r = await amb.rodar("chamar_vendedor", {"motivo": motivo}, VAZIO)
    assert not r.erro
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is esperado
    _sem_ordem(r)


async def test_chamar_vendedor_depois_do_acordo_e_acordo() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "chamar_vendedor",
        {"motivo": "acordo_fechado"},
        replace(VAZIO, acordo={"fechado_em": "2026-11-20T15:00:00"}),
    )
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.ACORDO
    _sem_ordem(r)


async def test_chamar_vendedor_ja_avisado_continua_handoff() -> None:
    amb = na_rodada(await criar_ambiente(), "r1", "quero falar com um atendente")
    r = await amb.rodar(
        "chamar_vendedor", {"motivo": "pedido_do_cliente"}, replace(VAZIO, handoff_solicitado=True)
    )
    assert _passo(r).motivo is MotivoSemPergunta.HANDOFF
    _sem_ordem(r)


# --- agendar_retirada ---------------------------------------------------------------------

_LOJA = {
    "modo": "loja",
    "data": "2026-11-21",
    "hora": None,
    "periodo": None,
    "endereco_entrega": None,
    "sem_data": False,
}


async def test_falta_horario_devolve_o_passo_com_os_horarios_da_loja() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _pedido_confirmado(amb)
    r = await amb.rodar("agendar_retirada", _LOJA, estado)
    assert r.conteudo["status"] == "falta_horario"
    assert "proxima_pergunta" not in r.conteudo
    c = _passo(r)
    assert c.passo is Passo.HORARIO_RETIRADA
    assert c.detalhe["dia"] == "amanhã" and "9h" in c.detalhe["funcionamento"]
    _sem_ordem(r)


async def test_horario_recusado_devolve_as_opcoes_como_fato() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _pedido_confirmado(amb)
    r = await amb.rodar(
        "agendar_retirada", {**_LOJA, "data": "2026-11-22", "hora": "10:00"}, estado
    )
    assert r.erro and r.conteudo["recusa"] is True and r.conteudo["sugestoes"]
    assert "passo" not in r.conteudo
    c = _passo(r)
    assert c.passo is Passo.HORARIO_RETIRADA and c.detalhe["opcoes"]
    _sem_ordem(r)


async def test_retirada_agendada_nao_cobra_pergunta() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _pedido_confirmado(amb)
    r = await amb.rodar("agendar_retirada", {**_LOJA, "hora": "10:00"}, estado)
    assert not r.erro and r.passo is None
    _sem_ordem(r)


async def test_motoboy_sem_endereco_ou_periodo_nao_manda_perguntar() -> None:
    amb = _com_relogio(await criar_ambiente())
    estado = await _pedido_confirmado(amb, motoboy=True)
    sem_endereco = await amb.rodar(
        "agendar_retirada",
        {**_LOJA, "modo": "motoboy", "hora": None, "periodo": "tarde"},
        estado,
    )
    sem_periodo = await amb.rodar(
        "agendar_retirada",
        {**_LOJA, "modo": "motoboy", "endereco_entrega": "Rua das Flores, 45, Centro"},
        estado,
    )
    assert sem_endereco.erro and sem_periodo.erro
    _sem_ordem(sem_endereco)
    _sem_ordem(sem_periodo)


# --- registrar_compra ---------------------------------------------------------------------


async def test_compra_sem_prova_devolve_a_pendencia_como_passo() -> None:
    amb = na_rodada(await criar_ambiente(), "r1", "quero o iphone 16")
    r = await amb.rodar(
        "registrar_compra",
        {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None},
        VAZIO,
    )
    assert "nao_registrado" in r.conteudo and "proxima_pergunta" not in r.conteudo
    assert _passo(r).passo in {Passo.DATA, Passo.PAGAMENTO_TIPO}
    _sem_ordem(r)


async def test_compra_com_prova_so_registra() -> None:
    amb = await criar_ambiente()  # sem fala: chamada interna, vale
    r = await amb.rodar("registrar_compra", COMPRA_HOJE_12X, VAZIO)
    assert r.conteudo["status"] == "ok" and "proxima_pergunta" not in r.conteudo
    assert r.passo is None
    _sem_ordem(r)


async def test_compra_com_forma_recusada_pela_loja_devolve_o_passo_do_pagamento() -> None:
    amb = await criar_ambiente()
    atual = await amb.casos.obter_pagamento(amb.loja_id)
    await amb.casos.atualizar_pagamento(
        amb.loja_id,
        EntradaPagamento(
            aceita_pix=False,
            aceita_debito=atual.formas.debito,
            aceita_credito=atual.formas.credito,
            chave_pix_tipo=None,
            chave_pix=None,
            chave_pix_favorecido=None,
        ),
    )
    r = await amb.rodar(
        "registrar_compra",
        {**COMPRA_HOJE_12X, "tipo_pagamento": "pix", "parcelas": None, "bandeira": None},
        VAZIO,
    )
    assert r.erro
    assert _passo(r).passo is Passo.PAGAMENTO_TIPO
    _sem_ordem(r)


async def test_compra_com_data_passada_devolve_o_passo_da_data() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_compra", {**COMPRA_HOJE_12X, "data_prevista": "2026-11-01"}, VAZIO
    )
    assert r.erro and _passo(r).passo is Passo.DATA
    _sem_ordem(r)


# --- registrar_retorno e indicacao --------------------------------------------------------


async def test_retorno_do_decisor_sem_data_combina_a_data() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar("registrar_retorno", {"decisor": "sim"}, VAZIO)
    assert "proximo_passo" not in r.conteudo
    assert _passo(r).passo is Passo.DATA_RETORNO
    _sem_ordem(r)


async def test_retorno_de_quem_nao_decide_com_programa_indica() -> None:
    amb = await criar_ageambiente_com_programa()
    r = await amb.rodar("registrar_retorno", {"decisor": "nao"}, VAZIO)
    assert _passo(r).passo is Passo.INDICAR
    assert r.conteudo["programa_indicacao"]
    _sem_ordem(r)


async def criar_ageambiente_com_programa() -> Ambiente:
    amb = await criar_ambiente()
    perfil = await amb.casos.obter_perfil(amb.loja_id)
    assert perfil is not None
    await amb.casos.atualizar_perfil(amb.loja_id, replace(perfil, programa_indicacao="Indique."))
    return amb


async def test_retorno_com_data_combinada_so_agradece() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_retorno", {"data": "2026-12-05", "motivo": "compra_futura"}, VAZIO
    )
    c = _passo(r)
    assert c.passo is Passo.NENHUM and c.motivo is MotivoSemPergunta.DESPEDIDA
    _sem_ordem(r)


async def test_retorno_com_data_passada_devolve_o_passo_da_data() -> None:
    amb = await criar_ambiente()
    r = await amb.rodar(
        "registrar_retorno", {"data": "2026-11-01", "motivo": "compra_futura"}, VAZIO
    )
    assert r.erro and _passo(r).passo is Passo.DATA_RETORNO
    _sem_ordem(r)


async def test_registrar_cliente_nao_manda_perguntar() -> None:
    amb = await criar_ambiente()
    for entrada in (
        {"nome": "Ana", "tratamento": None, "perfil": None, "confianca": None},
        {"nome": None, "tratamento": None, "perfil": None, "confianca": None},
    ):
        _sem_ordem(await amb.rodar("registrar_cliente", entrada, VAZIO))


async def test_registrar_indicacao_nao_manda_perguntar() -> None:
    amb = await criar_ageambiente_com_programa()
    r = await amb.rodar("registrar_indicacao", {"nome": "Bia", "telefone": "11988887777"}, VAZIO)
    assert not r.erro
    _sem_ordem(r)


# --- catalogo: o passo da ferramenta chega ao resultado; o erro nao vira pergunta ---------


class _Falsa(CatalogoFerramentas):
    def __init__(self, handler: Any) -> None:
        super().__init__()
        self._handlers["falsa"] = handler


async def _executar(handler: Any) -> ResultadoFerramenta:
    amb = await criar_ambiente()
    return await _Falsa(handler).executar("falsa", {}, VAZIO, amb.ctx)


async def test_catalogo_copia_o_passo_da_saida_para_o_resultado() -> None:
    candidato = Candidato(Passo.COR, "falsa", {"cores": "preto, azul"})

    async def handler(*_: Any) -> _Saida:
        return _Saida({"status": "ok"}, VAZIO, candidato)

    r = await _executar(handler)
    assert not r.erro and r.passo is candidato
    assert "passo" not in r.conteudo


async def test_catalogo_sem_passo_na_saida_deixa_o_resultado_sem_passo() -> None:
    async def handler(*_: Any) -> _Saida:
        return _Saida({"status": "ok"}, VAZIO)

    assert (await _executar(handler)).passo is None


async def test_erro_com_passo_nos_extras_leva_o_passo_e_nao_o_expoe() -> None:
    candidato = Candidato(Passo.DATA, "falsa")

    async def handler(*_: Any) -> _Saida:
        raise ErroFerramenta("Essa data já passou.", passo=candidato, data="x")

    r = await _executar(handler)
    assert r.erro and r.passo is candidato
    assert "passo" not in r.conteudo and r.conteudo["data"] == "x"


async def test_erro_generico_nao_e_pergunta() -> None:
    async def handler(*_: Any) -> _Saida:
        raise RuntimeError("quebrou")

    r = await _executar(handler)
    assert "?" not in MSG_CLIENTE_GENERICA
    assert "?" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert "nunca fale de erro" in r.conteudo["instrucao"].lower()


async def test_modelo_ambiguo_vira_o_passo_modelo_com_as_opcoes() -> None:
    def galaxy(sku: str, nome: str, preco: int) -> Any:
        base = item(sku, nome, 128, "Preto", preco)
        return replace(base, modelo=ModeloAparelho.de(nome, "Samsung"))

    estoque = [galaxy("SS-S22", "Galaxy S22", 2500), galaxy("SS-S23", "Galaxy S23", 3000)]
    amb = await criar_ambiente(estoque)
    linhas = [
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in estoque
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)
    r = await amb.rodar(
        "registrar_interesse", {"modelo": "galaxy s", "capacidade": None, "cor": None}, VAZIO
    )
    assert not r.erro  # spec 062: modelo ambíguo não é erro
    assert "mensagem_ao_cliente" not in r.conteudo
    c = _passo(r)
    assert c.passo is Passo.MODELO
    assert "Galaxy S22" in c.detalhe["opcoes"] and "Galaxy S23" in c.detalhe["opcoes"]
    assert "modelos_no_estoque" in r.conteudo and "passo" not in r.conteudo
    assert _ORDEM.search(json.dumps(r.conteudo, ensure_ascii=False)) is None
