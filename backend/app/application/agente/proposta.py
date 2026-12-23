"""Montagem da proposta: unico lugar onde valores saem do dominio para o LLM.

So e chamada com a ficha completa (a trava fica em `ferramentas.calcular_proposta`). Devolve
um JSON curto com tudo formatado em pt-BR e os rotulos que separam desconto negociado de
oportunidade unica.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.conversao import entradas_de_calculo
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.troca_limite import limitar_ao_preco_de_venda
from app.application.config.modelos import PerfilLoja
from app.domain.cores import cor_ao_cliente
from app.domain.desconto import desconto_total, negociado_no_teto, oportunidade_unica
from app.domain.estoque import Condicao
from app.domain.intencoes import garantias_da_loja
from app.domain.pagamento import (
    Credito,
    Debito,
    EntradaMaisCredito,
    EntradaNaoAceita,
    FormaPagamento,
    PagamentoError,
    ParcelasAcimaDoMaximo,
    ParcelasInvalidas,
    PixDinheiro,
    Proposta,
    TaxaNaoCadastrada,
    calcular_pagamento,
    simular_opcoes,
)
from app.domain.troca import (
    AvaliacaoNaLoja,
    MotivoLoja,
    ValorTroca,
    avaliar_troca,
    motivo_fora_da_tabela,
)
from app.domain.valores import Bandeira, Dinheiro

MOTIVOS_LOJA: dict[MotivoLoja, str] = {
    MotivoLoja.SEM_VALOR_WHATSAPP: "esse tipo de problema só é avaliado presencialmente",
    MotivoLoja.OUTRO_DEFEITO: "defeito que precisa ser avaliado com o aparelho em mãos",
    MotivoLoja.PECA_TROCADA: "peça já trocada precisa ser avaliada com o aparelho em mãos",
    MotivoLoja.OUTRA_MARCA: "aparelho de outra marca é avaliado na loja",
    MotivoLoja.MODELO_FORA_DA_TABELA: "modelo fora da tabela de troca, avaliado na loja",
    MotivoLoja.VALOR_NAO_POSITIVO: "o aparelho precisa ser avaliado na loja",
    MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA: "capacidade fora da tabela de troca, avaliada na loja",
}
_PROBLEMAS = {
    "tela": "tela danificada",
    "traseira": "vidro traseiro danificado",
    "carcaca": "carcaça marcada",
    "bateria": "bateria abaixo do limite",
}
_OBSERVACAO_SEM_VALOR_DO_USADO = (
    "A loja não mostra o valor do aparelho da troca: não diga quanto vale o usado (só se o "
    "cliente perguntar diretamente); a ficha já diz que a troca está descontada."
)
_AVISO_TROCA_COBRE = (
    "O valor da troca cobre o valor do aparelho: não há saldo a pagar no cartão. "
    "Confirme o restante com o vendedor."
)


def texto_da_garantia(garantia: str | None) -> str | None:
    """A garantia cadastrada, sem espaco nem ponto final sobrando; None se nao ha."""
    limpo = (garantia or "").strip().rstrip(".").strip()
    return limpo or None


def garantia_do_item(perfil: PerfilLoja | None, condicao: Condicao) -> str | None:
    """A garantia que vale para o aparelho: a do tipo (novo/seminovo) ou, sem ela, o texto antigo.

    Mesma regra do FAQ e do prompt (`garantias_da_loja`; revisao do PR #255)."""
    if perfil is None:
        return None
    achadas = garantias_da_loja(
        garantia=perfil.garantia,
        garantia_novo=perfil.garantia_novo,
        garantia_seminovo=perfil.garantia_seminovo,
        condicao=condicao,
    )
    return texto_da_garantia(achadas[0][1]) if achadas else None


def _pct(valor: Decimal) -> str:
    return f"{valor:.2f}".replace(".", ",") + "%"


def _bandeira(b: Bandeira | None) -> str:
    """Bandeira com espaco na frente; vazio quando a forma nao tem bandeira (maior taxa)."""
    return "" if b is None else " " + b.value.title()


def _rotulo(forma: FormaPagamento) -> str:
    match forma:
        case PixDinheiro():
            return "Pix ou dinheiro à vista"
        case Debito(bandeira=b):
            return f"Débito{_bandeira(b)}"
        case Credito(parcelas=n, bandeira=b):
            return f"Cartão de crédito em {n}x{_bandeira(b)}"
        case EntradaMaisCredito(entrada=e, parcelas=n, bandeira=b):
            return f"Entrada de {e} + cartão em {n}x{_bandeira(b)}"


def _descrever(p: Proposta) -> dict[str, Any]:
    texto: dict[str, Any] = {"rotulo": _rotulo(p.forma)}
    if isinstance(p.forma, PixDinheiro):
        texto["valor_a_vista"] = str(p.total_pago)
        return texto
    texto["parcelas"] = p.parcelas
    texto["valor_parcela"] = str(p.valor_parcela)
    texto["total_pago"] = str(p.total_pago)
    texto["taxa"] = _pct(p.taxa_aplicada_pct)
    if isinstance(p.forma, EntradaMaisCredito):
        texto["entrada"] = str(p.entrada)
    return texto


def _prioridade(p: Proposta, maximo: int) -> int:
    if isinstance(p.forma, PixDinheiro):
        return 0
    if p.parcelas == maximo:
        return 1
    return {10: 2, 12: 3, 1: 4}.get(p.parcelas, 5)


def _erro_pagamento(exc: PagamentoError) -> ErroFerramenta:
    if isinstance(exc, ParcelasAcimaDoMaximo):
        return ErroFerramenta(
            f"A loja parcela em no máximo {exc.maximo}x. Peça ao cliente outra quantidade."
        )
    if isinstance(exc, ParcelasInvalidas):
        return ErroFerramenta("Quantidade de parcelas inválida. Peça ao cliente outra quantidade.")
    if isinstance(exc, EntradaNaoAceita):
        return ErroFerramenta("A loja não aceita entrada mais parcelas no cartão.")
    if isinstance(exc, TaxaNaoCadastrada):
        return ErroFerramenta(
            "A loja não tem a taxa dessa forma de pagamento cadastrada. Chame o vendedor."
        )
    return ErroFerramenta("Não foi possível calcular essa forma de pagamento. Chame o vendedor.")


def _com_a_cor_do_cliente(proposta: Mapping[str, Any] | None) -> Mapping[str, Any] | None:
    aparelho = (proposta or {}).get("aparelho")
    if proposta is None or not isinstance(aparelho, Mapping) or not aparelho.get("cor"):
        return proposta
    return {**proposta, "aparelho": {**aparelho, "cor": cor_ao_cliente(str(aparelho["cor"]))}}


def mesma_proposta(atual: Mapping[str, Any] | None, guardada: Mapping[str, Any] | None) -> bool:
    """A proposta recalculada e igual a que o cliente viu? Spec 037: a cor passou a sair em
    portugues ("Pink" -> "rosa"); uma proposta guardada antes disso (conversa em andamento) tem a
    cor do cadastro e nao pode virar "a ficha mudou" so por causa do nome."""
    return _com_a_cor_do_cliente(atual) == _com_a_cor_do_cliente(guardada)


async def montar_proposta(ctx: ContextoFerramentas, estado: EstadoAtendimento) -> dict[str, Any]:
    """Calcula a proposta da ficha COMPLETA. Levanta `ErroFerramenta`/`EstoqueIndisponivel`."""
    entradas = entradas_de_calculo(estado.ficha)
    preco_cfg = await ctx.config.obter_preco(ctx.loja_id)
    if preco_cfg is None:
        raise ErroFerramenta("A loja ainda não definiu as regras de preço. Chame o vendedor.")
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    tabela = await ctx.config.obter_troca(ctx.loja_id)

    item = await ctx.estoque.obter(ctx.loja_id, entradas.sku)
    if item is None or not item.disponivel:
        raise ErroFerramenta(
            "O item confirmado não está mais disponível. Consulte o estoque de novo "
            "e confirme outra opção com o cliente."
        )

    # troca
    troca = Dinheiro.zero()
    troca_info: dict[str, Any]
    if entradas.usado is None:
        troca_info = {"status": "sem_troca"}
    else:
        u = entradas.usado
        avaliacao: ValorTroca | AvaliacaoNaLoja
        if u.condicao is None or u.capacidade is None:
            fora = motivo_fora_da_tabela(tabela, u.modelo, u.capacidade)
            avaliacao = AvaliacaoNaLoja(fora or MotivoLoja.MODELO_FORA_DA_TABELA)
        else:
            avaliacao = avaliar_troca(tabela, u.modelo, u.capacidade, u.condicao)
        if isinstance(avaliacao, ValorTroca):
            # nunca acima do menor preco de venda do mesmo modelo e capacidade (spec 024) nem do
            # preco do aparelho comprado (spec 029)
            troca, limitada = await limitar_ao_preco_de_venda(
                ctx, u.modelo, u.capacidade, avaliacao.valor, item.preco_pix
            )
            troca_info = {
                "status": "avaliada",
                "valor": str(troca),
                "descontos_aplicados": [
                    {"problema": _PROBLEMAS.get(nome, nome), "desconto": str(d)}
                    for nome, d in avaliacao.descontos_aplicados
                ],
            }
            # opcao da loja (spec 028): a ficha e a mensagem final leem daqui se o valor do usado
            # aparece; o calculo (`valor`) e o mesmo nos dois casos
            troca_info["mostrar_valor"] = tabela.mostrar_valor_troca
            if not tabela.mostrar_valor_troca:
                troca_info["observacao_valor"] = _OBSERVACAO_SEM_VALOR_DO_USADO
            if limitada:
                troca_info["limitada_ao_preco_de_venda"] = True
        else:
            assert isinstance(avaliacao, AvaliacaoNaLoja)
            troca_info = {
                "status": "avaliacao_na_loja",
                "motivo": MOTIVOS_LOJA[avaliacao.motivo],
                "observacao": (
                    "O valor do aparelho usado só sai na loja, com ele em mãos. "
                    "Esta proposta foi calculada SEM a troca."
                ),
            }

    # desconto: negociado (degraus liberados) e oportunidade unica ficam separados
    regras, politica, regra_op = preco_cfg.regras, preco_cfg.politica, preco_cfg.oportunidade
    oportunidade = oportunidade_unica(entradas.data_compra, ctx.hoje, regra_op)
    desconto = desconto_total(
        politica, estado.desconto, oportunidade, regra_op, preco=item.preco_pix
    )
    negociado = negociado_no_teto(politica, estado.desconto, item.preco_pix)
    observacao = (
        "Desconto negociado = liberado na conversa (limitado ao teto da loja). "
        "Oportunidade única = bônus por antecipar a compra"
        + (", contado dentro do teto." if regra_op.conta_no_teto else ", somado por fora do teto.")
    )

    try:
        escolhida = calcular_pagamento(
            item.preco_pix, desconto, troca, entradas.forma, regras, taxas
        )
    except PagamentoError as exc:
        raise _erro_pagamento(exc) from exc

    # sem bandeira (a regra: nunca perguntada) as alternativas tambem saem pela maior taxa
    bandeira: Bandeira | None = getattr(entradas.forma, "bandeira", None)
    try:
        opcoes = simular_opcoes(item.preco_pix, desconto, troca, regras, taxas, bandeira)
    except PagamentoError:
        opcoes = []
    alternativas = sorted(
        (o for o in opcoes if o.forma != escolhida.forma),
        key=lambda o: _prioridade(o, regras.max_parcelas),
    )[:3]

    # a troca limitada ao preco de venda pode igualar o aparelho: saldo zero tambem e "cobre"
    troca_cobre = escolhida.aviso is not None or (not troca.zerado and escolhida.base.zerado)
    conteudo: dict[str, Any] = {
        "bloqueado": False,
        "aparelho": {
            "sku": item.sku,
            "modelo": item.modelo.nome,
            "capacidade": str(item.capacidade),
            "cor": cor_ao_cliente(item.cor) if item.cor else item.cor,
            "condicao": item.condicao.value,
            "bateria_pct": item.bateria_pct,
        },
        "preco_aparelho": str(item.preco_pix),
        "troca": troca_info,
        "desconto": {
            "negociado": str(negociado),
            "oportunidade_unica": None if oportunidade is None else str(desconto - negociado),
            "total": str(desconto),
            "observacao": observacao,
        },
        "base_parcelamento": str(escolhida.base),
        "forma_escolhida": _descrever(escolhida),
        "alternativas": [_descrever(a) for a in alternativas],
        "aviso": _AVISO_TROCA_COBRE if troca_cobre else None,
        "pode_negociar_mais": negociado < politica.teto_para(item.preco_pix),
    }
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = garantia_do_item(perfil, item.condicao)
    if garantia is not None:
        conteudo["garantia"] = garantia  # a ficha de confirmacao repete o que a loja cadastrou
    if isinstance(entradas.forma, EntradaMaisCredito):
        conteudo["observacao_alternativas"] = "As alternativas foram calculadas sem entrada."
    return conteudo
