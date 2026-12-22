"""Ferramenta `comparar_concorrente` (spec 024): o preco da outra loja e comparado pelo CODIGO.

Caso da rodada 4 (2026-12-09): o cliente disse que o concorrente cobrava R$ 4.999 e a IA nao
percebeu que o nosso aparelho ja saia por R$ 3.600. Agora a IA so extrai o valor citado; quem
decide e `decidir_concorrente` (domain/desconto.py):

- o nosso e menor ou igual: o texto pronto diz o valor a vista, sem desconto (`nosso_menor`);
- o nosso e maior: libera degraus ate cobrir ou ate o teto (`desconto`); se nao cobrir, libera o
  teto e passa ao vendedor com o valor do concorrente no resumo (`vendedor`);
- valor suspeito (menos da metade do nosso) ou teto ja dado: vendedor, sem liberar nada.

O desconto e o mesmo `EstadoDesconto` de `liberar_desconto`. Sem preco mostrado nao ha o que
comparar (`sem_preco_mostrado`).

Spec 077: o texto nao diz o tamanho do desconto e sai na forma de pagamento que o cliente
perguntou, que vai para a ficha; com a proposta no ar, o valor novo vira a oferta.

Spec 028: `origem` diz de onde veio o valor, `concorrente` (outra loja) ou `contraproposta` ("se
fizer 3.300 eu fecho"). A contraproposta tem texto proprio, que fala do valor do cliente ("Consigo
chegar a R$ Y; R$ 3.300 o vendedor ve com voce"). Com a ficha no ar o desconto nao refaz a ficha:
sai uma frase com o valor novo (`negociacao._ficha_com_desconto`).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import montar_proposta
from app.application.llm import DefinicaoFerramenta
from app.domain.desconto import (
    CobrirComDesconto,
    ConcorrenteAoVendedor,
    NossoJaEMenor,
    PedidoCliente,
    decidir_concorrente,
    negociado_no_teto,
)
from app.domain.ficha import PagamentoInformado, TipoPagamento, pendencias
from app.domain.negociacao_fala import cita_concorrente, faz_contraproposta
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Dinheiro

from ._comum import Ferramenta, _objeto, _Saida, _texto_obrigatorio, _txt
from .negociacao import (
    _APOS_DESCONTO_COM_FICHA,
    ValorComTroca,
    _ficha_com_desconto,
    _politica,
    a_vista_com_desconto,
    candidato_handoff,
    com_forma,
    com_oferta,
    desconto_de_mensagem_forjada,
    fica_na_forma,
    forma_do_pedido,
    passar_negociacao,
    preco_para_o_teto,
    proposta_no_ar,
    valor_com_troca,
)

_FORMAS = frozenset({"pix", "cartao"})
CONCORRENTE = "concorrente"
CONTRAPROPOSTA = "contraproposta"
_ORIGENS = frozenset({CONCORRENTE, CONTRAPROPOSTA})
_TEXTO_MAX = 140

_COM_VENDEDOR = (
    "Isso é com o vendedor: avise o cliente que um vendedor da loja vai continuar a negociação "
    "com ele em instantes. Não prometa desconto nem brinde."
)


def _valor_citado(entrada: dict[str, Any]) -> Dinheiro:
    bruto = _texto_obrigatorio(entrada, "valor")
    try:
        valor = Dinheiro.de(bruto)
    except (ValueError, TypeError):
        raise ErroFerramenta(
            f"Valor inválido: {bruto!r}. Passe só o número que o cliente citou (ex.: 4999)."
        ) from None
    if valor <= Dinheiro.zero():
        raise ErroFerramenta("O valor do concorrente precisa ser maior que zero.")
    return valor


def _forma(entrada: dict[str, Any]) -> str | None:
    forma = entrada.get("forma")
    if forma is None:
        return None
    if forma not in _FORMAS:
        raise ErroFerramenta(f"Forma inválida: {forma!r}. Use pix, cartao ou null.")
    return str(forma)


def _origem(entrada: dict[str, Any], ctx: ContextoFerramentas) -> str:
    """De onde veio o valor: a IA informa; sem ela, o codigo le a fala do cliente ("se fizer 3.300
    eu fecho" e contraproposta; citar outra loja continua sendo concorrente)."""
    origem = entrada.get("origem")
    if origem is None:
        fala = ctx.fala_do_cliente
        if fala and faz_contraproposta(fala) and not cita_concorrente(fala):
            return CONTRAPROPOSTA
        return CONCORRENTE
    if origem not in _ORIGENS:
        raise ErroFerramenta(
            f"Origem inválida: {origem!r}. Use concorrente, contraproposta ou null."
        )
    return str(origem)


def _aceita_se(vale: bool) -> Candidato | None:
    """O aceite da oferta: so ha o que fechar com a ficha no ar ou o valor que o cliente propos."""
    return Candidato(Passo.ACEITA_OFERTA, "comparar_concorrente") if vale else None


def _passou_ao_vendedor(
    estado: EstadoAtendimento,
    *,
    origem: str,
    motivo: str,
    deles: Dinheiro,
    liberado: Dinheiro,
    teto: Dinheiro,
    extras: dict[str, Any],
) -> _Saida:
    negociacao = {
        "motivo": motivo,
        "pedido": PedidoCliente.MAIS_DESCONTO.value,
        "texto": f"{origem}: {deles}"[:_TEXTO_MAX],
        "liberado": str(liberado),
        "teto": str(teto),
    }
    conteudo, novo = passar_negociacao(estado, negociacao)
    conteudo.update({"status": "vendedor", **extras})
    return _Saida(conteudo, novo, candidato_handoff("comparar_concorrente"))


async def _no_estado(
    ctx: ContextoFerramentas,
    antes: EstadoAtendimento,
    novo: EstadoAtendimento,
    pagamento: PagamentoInformado | None,
) -> EstadoAtendimento:
    """A forma perguntada vai para a ficha; com a proposta no ar, o valor novo vira a oferta."""
    novo = com_forma(novo, pagamento)
    mudou = novo.ficha != antes.ficha or novo.desconto != antes.desconto
    if not mudou or not proposta_no_ar(antes) or pendencias(novo.ficha):
        return novo
    return com_oferta(antes, novo, await montar_proposta(ctx, novo), ctx)


async def _a_frase(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    preco: Dinheiro,
    desconto: Dinheiro,
    valor: ValorComTroca,
    pagamento: PagamentoInformado | None,
) -> tuple[str | None, str]:
    """(a frase so da forma perguntada no cartao ou no debito, o que vem depois de "sai por" sem
    ela). A vista pedida, o parcelado nao entra."""
    a_vista = f"{destacar(str(valor.a_vista))} à vista"
    if pagamento is not None and pagamento.tipo is TipoPagamento.PIX:
        return None, a_vista + valor.complemento_da_troca()
    if pagamento is not None:
        frase = await fica_na_forma(ctx, estado, preco, desconto, pagamento, valor.troca)
        if frase is not None:
            return frase + valor.complemento_da_troca(), ""
    if valor.tem_troca:
        return None, valor.valores() + valor.complemento_da_troca()
    return None, a_vista


async def _comparar_concorrente(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    deles = _valor_citado(entrada)
    forma = _forma(entrada)
    origem = _origem(entrada, ctx)
    contraproposta = origem == CONTRAPROPOSTA
    if estado.handoff_solicitado:
        return _Saida(
            {"status": "ok", "mensagem": "O vendedor já foi acionado e vai continuar a conversa."},
            estado,
            candidato_handoff("comparar_concorrente"),
        )
    if forjada := desconto_de_mensagem_forjada(ctx, estado):
        return forjada
    com_ficha = proposta_no_ar(estado)
    preco = await preco_para_o_teto(ctx, estado, ficha_primeiro=com_ficha)
    if preco is None:
        return _Saida(
            {
                "status": "sem_preco_mostrado",
                "mensagem": (
                    "Ainda não mostrei o preço de nenhum aparelho a este cliente: não há o que "
                    "comparar. Não cite valor nem desconto: o preço vem primeiro."
                ),
            },
            estado,
        )
    politica = await _politica(ctx)
    nosso = await a_vista_com_desconto(ctx, preco, Dinheiro.zero())
    # o liberado num aparelho mais caro so vale ate o teto deste (a mesma conta da proposta)
    desconto = replace(
        estado.desconto, liberado=negociado_no_teto(politica, estado.desconto, preco)
    )
    decisao = decidir_concorrente(nosso, deles, politica, desconto)
    base = {"nosso": str(nosso), "deles": str(deles), "forma_citada": forma, "origem": origem}
    # spec 077: o texto sai na forma que o cliente perguntou (a comparacao segue a vista)
    pagamento = await forma_do_pedido(ctx, estado, no_ar=com_ficha)
    if isinstance(decisao, NossoJaEMenor):
        final = await a_vista_com_desconto(ctx, preco, desconto.liberado)
        na_forma = None
        if pagamento is not None and pagamento.tipo is not TipoPagamento.PIX:
            troca = (await valor_com_troca(ctx, estado, preco, desconto.liberado)).troca
            na_forma = await fica_na_forma(ctx, estado, preco, desconto.liberado, pagamento, troca)
        if na_forma is None:
            texto = f"O nosso já sai por {destacar(str(final))} à vista."
            if contraproposta:
                texto += f" Já está abaixo dos {deles} que você propôs."
        else:
            texto = f"No nosso, {na_forma}."
        return _Saida(
            {
                "status": "nosso_menor",
                **base,
                "texto_pronto": texto,
                "mensagem": (
                    "O nosso preço já é menor ou igual ao valor do cliente: envie o texto_pronto "
                    "(pode adaptar o tom, sem mudar valores) e não ofereça desconto."
                ),
            },
            await _no_estado(ctx, estado, estado, pagamento),
            _aceita_se(com_ficha or contraproposta),
        )
    teto = politica.teto_para(nosso)
    if isinstance(decisao, ConcorrenteAoVendedor):
        return _passou_ao_vendedor(
            estado,
            origem=origem,
            motivo=decisao.motivo,
            deles=deles,
            liberado=desconto.liberado,
            teto=teto,
            extras={**base, "mensagem": _COM_VENDEDOR},
        )
    assert isinstance(decisao, CobrirComDesconto)
    # o estado so muda com degrau novo: o corte ao teto deste aparelho vale para a conta e o
    # texto, e o desconto ja prometido num aparelho mais caro continua gravado (rodada 3, #410)
    novo = (
        estado if decisao.total == desconto.liberado else replace(estado, desconto=decisao.estado)
    )
    # a vista e parcela com o desconto e a troca avaliada (spec 029); sem troca o texto segue o de
    # sempre (so o a vista)
    valor = await valor_com_troca(ctx, estado, preco, decisao.total)
    na_forma, sai_por = None, ""
    if not valor.cobre:
        na_forma, sai_por = await _a_frase(ctx, estado, preco, decisao.total, valor, pagamento)
    if not decisao.cobre:
        if valor.cobre:
            chegar = f"Consigo melhorar pra você: {valor.frase()}"
        elif na_forma is not None:
            chegar = f"Consigo melhorar pra você: {na_forma}"
        else:
            chegar = f"Consigo chegar a {sai_por}"
        if contraproposta:
            texto = f"{chegar}; {deles} o vendedor vê com você."
        else:
            texto = f"{chegar}; para menos que isso o vendedor da loja vai ver com você."
        return _passou_ao_vendedor(
            await _no_estado(ctx, estado, novo, pagamento),
            origem=origem,
            motivo="acima_do_teto",
            deles=deles,
            liberado=decisao.total,
            teto=teto,
            extras={**base, "texto_pronto": texto, "mensagem": _COM_VENDEDOR},
        )
    if com_ficha and decisao.total > desconto.liberado:
        saida = await _ficha_com_desconto(
            ctx,
            estado,
            com_forma(novo, pagamento),
            decisao.total,
            _APOS_DESCONTO_COM_FICHA,
        )
        return _Saida({**base, **saida.conteudo, "status": "desconto"}, saida.estado, saida.passo)
    if valor.cobre:
        frase = valor.frase()
    else:
        frase = na_forma if na_forma is not None else f"sai por {sai_por}"
    verbo = "fechar" if contraproposta else "cobrir"
    texto = f"Consigo {verbo}: {frase}."
    return _Saida(
        {
            "status": "desconto",
            **base,
            "desconto_total": str(decisao.total),
            "texto_pronto": texto,
            "mensagem": (
                "Desconto liberado para cobrir o valor do cliente: envie o texto_pronto (pode "
                "adaptar o tom, sem mudar valores)."
            ),
        },
        await _no_estado(ctx, estado, novo, pagamento),
        _aceita_se(contraproposta),
    )


_DEF_COMPARAR_CONCORRENTE = DefinicaoFerramenta(
    nome="comparar_concorrente",
    descricao=(
        "Compara o preço de outra loja com o nosso. Use quando o cliente disser QUANTO o "
        "concorrente cobra (ex.: 'na outra loja tá R$ 4.999'); sem o valor, "
        "não chame. Passe só o número em valor. O sistema decide: status nosso_menor (o nosso "
        "já sai por menos: envie o texto_pronto, sem desconto), desconto (libera degraus para "
        "cobrir: envie o texto_pronto) ou vendedor (não cobre ou valor suspeito: avise o "
        "cliente que um vendedor continua). Se ele propôs o próprio valor para fechar "
        "('faz 3.300?'), passe origem contraproposta. Nunca cite valores por conta própria; "
        "sem preço mostrado devolve sem_preco_mostrado."
    ),
    esquema_json=_objeto(
        {
            "valor": _txt("Valor que o cliente disse que o concorrente cobra, só o número.", False),
            "forma": _txt("Forma do preço citado, se ele disse: pix ou cartao; senão null."),
            "origem": _txt(
                "concorrente: ele citou o preço de outra loja; contraproposta: ele propôs o "
                "valor dele para fechar ('faz 3.300?', 'se fizer 3.300 eu fecho'); senão null."
            ),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_COMPARAR_CONCORRENTE, _comparar_concorrente)]
