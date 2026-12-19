"""Ferramenta `consultar_preco`: preco do aparelho (nao da troca) com texto pronto do codigo.

A regra de quando o preco sai e do dominio (`decidir_preco`, spec 023): o preco trava em modelo +
capacidade + condicao + data da compra (nunca libera por insistencia); capacidade ou condicao em
"tanto faz" saem pela mais cara, dizendo qual (spec 037); a cor so segura o valor quando as cores
tem precos diferentes (pede, insiste uma vez e depois sai a mais cara, citando a cor em portugues).
Nao ha faixa nem dois precos; o "a partir de" so sai no 2o pedido do mesmo aparelho (spec 059).
Os valores saem de
`calcular_pagamento` (mesma conta da proposta, sem desconto nem troca): o LLM so repete o que a
ferramenta devolveu. O preco nunca sai sozinho: o texto pronto segue o metodo de vendas (atributos
+ a vista + parcelamento maximo).

Saidas (`status`): `bloqueado` (falta capacidade, condicao ou data, com o `passo` da pendencia que
ja leva a justificativa, sem valores), `pedir_cor` (lista de cores, sem valores), `a_partir_de`
(spec 059, 2o pedido com o produto aberto: o menor preco entre as opcoes que batem e o `passo` do
que falta) e `preco` (so fatos e valores; o `passo` do retorno e a avaliacao do usado, a cor, a
troca ou o pagamento, nessa ordem, e traz `assumida` quando o codigo escolheu a opcao padrao (a
mais em conta que atende o uso, spec 066), com o `motivo` (`uso` ou `sem_preferencia`);
no 2o pedido sem a data traz `data_pendente` e o `passo` e a data).

Perguntas laterais de pagamento (#253): a saida traz `cartao` (parcela e total, `sem_juros`),
`debito` (valor pela regra da loja) e, com `forma="misto"`, `misto` (entrada no Pix sem desconto e
o resto parcelado) ou `misto_recusado`. Tudo vem de `calcular_pagamento`/`parcela_ate`/
`entrada_do_misto`: o LLM so repete o que a ferramenta devolveu.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, tom_da_resposta
from app.application.agente.proposta import garantia_do_item
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.agente.troca_limite import limitar_ao_preco_de_venda
from app.application.config.modelos import ConfigPreco
from app.application.llm import DefinicaoFerramenta
from app.domain.catalogo import chave_cor
from app.domain.cores import (
    cor_ao_cliente,
    formatar_lista_cores,
    juntar_em_frase,
    lista_de_cores,
    sem_cores_recusadas,
)
from app.domain.desconto import negociado_no_teto
from app.domain.estoque import Condicao, ItemEstoque, filtrar
from app.domain.ficha import Pendencia, pendencias
from app.domain.pagamento import (
    AvisoProposta,
    Debito,
    EntradaDoMistoInvalida,
    EntradaMaisCredito,
    PagamentoError,
    ParcelaAte,
    ParcelasInvalidas,
    PixDinheiro,
    RegraDebito,
    RegrasPreco,
    calcular_pagamento,
    entrada_do_misto,
    parcela_ate,
)
from app.domain.preco_aparelho import (
    APartirDe,
    FaltaDado,
    PedirCor,
    PrecoExato,
    decidir_preco,
    deve_perguntar_uso,
    frase_assumida,
    libera_no_segundo_pedido,
    pergunta_valor_troca,
)
from app.domain.preferencia import CampoPreferencia, sem_preferencia_em
from app.domain.proximo_passo import Candidato, Passo
from app.domain.recomendacao import usos_de
from app.domain.registro import Registro
from app.domain.repeticao import AssuntoPergunta
from app.domain.troca import (
    AvaliacaoNaLoja,
    CondicaoParcial,
    TabelaTroca,
    avaliacao_fechada,
    estimar_troca,
)
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _int_opcional,
    _modelo_da_loja,
    _nome_exibicao,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)

_FALTA_CAPACIDADE = "capacidade"
_FALTA_CONDICAO = "condição"

_ENVIAR = (
    "Escreva o preço com as suas palavras, no tom do cliente, com os valores exatos do resultado: "
    "não mude, não arredonde e não faça contas. Em toda resposta com preço entram o à vista no "
    "Pix (`preco_pix`, em _negrito_) e o parcelamento (as vezes e o valor da parcela, de "
    "`parcelamento`/`cartao`; sem `cartao` a loja não parcela). `aparelho` traz o que dizer do "
    "produto (modelo, capacidade, condição, cor, bateria do seminovo e garantia da loja): cite só "
    "o que ajuda a venda, sem inventar nada além disso."
)
_USAR_COM_TROCA = (
    " O cliente já tem a troca avaliada: use SÓ os valores de `com_troca` em todo valor "
    "que disser, Pix e parcelas; nunca o preço do aparelho sem a troca. `com_troca.aparelho_usado` "
    "é o aparelho que ele dá na troca."
)
_USAR_COM_DESCONTO = (
    " O cliente já tem desconto liberado (`desconto_aplicado`): todos os valores desta resposta já "
    "saem com ele; nunca use o preço de tabela sem o desconto."
)
_SEM_VALOR_DO_USADO = (
    " A loja não mostra o valor do aparelho da troca: diga só o valor final já descontado, sem "
    "citar quanto vale o usado (só se o cliente perguntar diretamente)."
)
_USAR_SEM_JUROS = (
    " Se ele perguntar até quantas vezes dá sem juros, responda com `cartao.sem_juros_ate` e, nas "
    "lojas com parcelamento sem juros, a `cartao.parcela_sem_juros` (a parcela dele; "
    "`acima_com_taxa` = acima disso tem a taxa do cartão); com `cartao.sem_juros_so_no`, o cartão "
    'tem a taxa da maquininha e sem juros é só nessa forma (nunca "sem juros em até 1x").'
)
_BLOQUEADO = (
    "O valor ainda não sai: antes é preciso {falta}. Não cite valores nem faixas de preço, e não "
    "diga ao cliente que faltam informações nem que não dá para consultar: o objetivo do turno "
    "diz o que perguntar. Se ele pedir o preço de novo, o valor só sai depois dessa "
    "resposta.{extra}"
)
_EXTRA_DATA = " 'Ainda não sei' vale como resposta."
_EXTRA_USO = (
    " Quando ele responder, registre o uso em registrar_interesse (uso); se ele pular o "
    "assunto, não volte a ele."
)
_ENVIAR_A_PARTIR_DE = (
    "Escreva com as suas palavras que o aparelho sai a partir do `a_partir_de.preco_pix` no Pix "
    "(em _negrito_), com o valor exato: é o menor valor entre as opções que batem, não o valor "
    "final. Cite a capacidade e a condição de `a_partir_de` e a cor só se `faltam` for a cor. Sem "
    "outra pergunta que não a do objetivo do turno (o dado que falta está em `faltam`). Não cite "
    "outros valores, não faça contas e não diga que o valor não pode sair."
)
_DATA_PENDENTE = (
    " O cliente pediu o preço de novo, então o valor sai agora, mesmo sem a data da compra "
    "(`data_pendente`): a pergunta do objetivo do turno é a da data."
)
_USAR_ASSUMIDA = (
    " O sistema escolheu uma opção por ele (`assumida`): diga qual foi (`escolhida`) e que ele "
    "pode pedir a outra. Com `motivo: uso`, a escolha veio da necessidade que ele contou (diga "
    "isso); com `motivo: sem_preferencia`, foi o tanto faz dele (a mais em conta que atende o uso)."
)
_ENVIAR_PEDIR_COR = (
    "Escreva com as suas palavras as cores de `cores`, sem acrescentar nem tirar nenhuma (com "
    'duas cores, junte-as com "e"; com três ou mais, uma lista, uma cor por linha). Se vier '
    "`cor_pedida_inexistente`, diga que não temos essa cor nessa versão. A cor define o valor: "
    "não cite nenhum valor nem faixa de preço, e nunca escolha a cor pelo cliente."
)


def _faltas(itens: list[ItemEstoque]) -> list[str]:
    """O que falta para o produto estar definido: capacidade e condicao (a cor nao conta).

    Usada so por `registrar_usado` (diferenca da troca); o preco do aparelho decide por
    `decidir_preco`."""
    faltas: list[str] = []
    if len({i.capacidade for i in itens}) > 1:
        faltas.append(_FALTA_CAPACIDADE)
    if len({i.condicao for i in itens}) > 1:
        faltas.append(_FALTA_CONDICAO)
    return faltas


def _descricao(modelo: ModeloAparelho, itens: list[ItemEstoque]) -> str:
    """`iPhone 13 128GB seminovo` com o que for unico entre os itens."""
    partes = [_nome_exibicao(modelo)]
    capacidades = {i.capacidade for i in itens}
    if len(capacidades) == 1:
        partes.append(str(next(iter(capacidades))))
    condicoes = {i.condicao for i in itens}
    if len(condicoes) == 1:
        partes.append(next(iter(condicoes)).value)
    return " ".join(partes)


def _atributos(modelo: ModeloAparelho, item: ItemEstoque, citar_cor: bool = True) -> str:
    texto = f"O {_descricao(modelo, [item])}"
    if item.cor and citar_cor:
        texto += f", na cor {cor_ao_cliente(item.cor)}"
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        texto += f", com bateria em {item.bateria_pct}%"
    return texto


async def _a_vista(
    ctx: ContextoFerramentas, preco: Dinheiro, desconto: Dinheiro | None = None
) -> Dinheiro:
    """Valor a vista no Pix: a mesma conta da proposta, sem troca (e sem desconto, se nao ha)."""
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    pix = PixDinheiro()
    return calcular_pagamento(preco, desconto or zero, zero, pix, config.regras, taxas).total_pago


async def _desconto_dado(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, preco: Dinheiro
) -> Dinheiro:
    """O desconto ja liberado na conversa para o aparelho de `preco`, limitado ao teto dele (a
    mesma conta da proposta; spec 029: um novo pedido de preco sai com o desconto ja dado)."""
    if estado.desconto.liberado <= Dinheiro.zero():
        return Dinheiro.zero()
    return negociado_no_teto((await _config_preco(ctx)).politica, estado.desconto, preco)


async def _config_preco(ctx: ContextoFerramentas) -> ConfigPreco:
    config = await ctx.config.obter_preco(ctx.loja_id)
    if config is None:
        raise ErroFerramenta("A loja ainda não definiu as regras de preço. Chame o vendedor.")
    return config


async def _maior_parcelamento(
    ctx: ContextoFerramentas, preco: Dinheiro, parcelas: int | None = None
) -> ParcelaAte | None:
    """Parcelamento no cartao pela MAIOR taxa entre as bandeiras (a bandeira nunca e perguntada):
    o numero pedido (limitado ao maximo da loja) ou o maximo; None se a loja nao parcela."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.credito:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    try:
        return parcela_ate(preco, config.regras, taxas, parcelas)
    except ParcelasInvalidas:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.") from None
    except PagamentoError:
        return None


def _leve(estado: EstadoAtendimento) -> bool:
    """Cliente informal ou de giria: a frase do preco sai mais curta e solta."""
    return tom_da_resposta(estado) in (Registro.INFORMAL, Registro.GIRIA)


_PASSO_DO_USADO: dict[Pendencia, Passo] = {
    Pendencia.USADO_TELA: Passo.USADO_TELA,
    Pendencia.USADO_TRASEIRA: Passo.USADO_TRASEIRA,
    Pendencia.USADO_CARCACA: Passo.USADO_CARCACA,
    Pendencia.USADO_BATERIA: Passo.USADO_BATERIA,
}


def _passo_final(estado: EstadoAtendimento, perguntar_cor: tuple[str, ...] = ()) -> Candidato:
    """O passo que o preco implica (o preco nao e segurado), um so, nesta ordem (spec 037): a
    proxima da avaliacao do usado pela metade (spec 016, caso de 2026-12-07); a cor, quando ela
    nao muda o preco e ainda nao foi escolhida (spec 029); a troca, se ainda nao foi perguntada (a
    data ja foi respondida: o preco so sai com ela, spec 023); senao, a vista ou simulacao. A
    pergunta no tom da loja vem do decisor do turno."""
    faltando = next((p for p in pendencias(estado.ficha) if p in _PASSO_DO_USADO), None)
    if faltando is not None:
        return Candidato(_PASSO_DO_USADO[faltando], "preco")
    if perguntar_cor:
        return Candidato(Passo.COR, "preco", {"cores": ", ".join(perguntar_cor)})
    if estado.ficha.tem_troca is None:
        return Candidato(Passo.TROCA, "preco")
    return Candidato(Passo.PAGAMENTO_TIPO, "preco", {"pagamento": "vista_ou_simulacao"})


def _data_dita(estado: EstadoAtendimento) -> bool:
    """A data esta na ficha ou o cliente disse que ainda nao sabe (conta como resposta)."""
    return (
        estado.ficha.data_prevista_compra is not None
        or CampoPreferencia.DATA_COMPRA in estado.ficha.interesse.sem_preferencia
    )


def _produto_confirmado(
    estado: EstadoAtendimento, modelo: ModeloAparelho, itens: list[ItemEstoque]
) -> ItemEstoque | None:
    interesse = estado.ficha.interesse
    if interesse.modelo != modelo or interesse.sku_estoque_confirmado is None:
        return None
    return next((i for i in itens if i.sku == interesse.sku_estoque_confirmado), None)


_FORMA_DEBITO = "debito"
_FORMA_MISTO = "misto"
_PARCELAS_SEM_JUROS_MIN = 2
_MISTO_RECUSADO = "a loja não divide o pagamento"
_DEBITO_RECUSADO = "a loja não aceita débito"


@dataclass(frozen=True, slots=True)
class _Pedido:
    """O que o cliente pediu alem do preco: o debito ou o pagamento dividido (misto)."""

    forma: str | None = None
    entrada_pct: int | None = None
    entrada: Dinheiro | None = None


def _dinheiro_opcional(entrada: dict[str, Any], campo: str) -> Dinheiro | None:
    bruto = entrada.get(campo)
    if bruto is None:
        return None
    if isinstance(bruto, bool) or not isinstance(bruto, str | int | float):
        raise ErroFerramenta(f"O campo '{campo}' deve ser um valor em reais.")
    try:
        valor = Dinheiro.de(Decimal(str(bruto)) if isinstance(bruto, float) else bruto)
    except (ValueError, InvalidOperation):
        raise ErroFerramenta(f"Valor inválido em '{campo}': {bruto!r}.") from None
    if valor.negativo:
        raise ErroFerramenta(f"O campo '{campo}' não pode ser negativo.")
    return valor


def _pedido(entrada: dict[str, Any]) -> _Pedido:
    forma = _texto_opcional(entrada, "forma")
    if forma is None:
        return _Pedido()
    forma = forma.lower()
    if forma not in (_FORMA_DEBITO, _FORMA_MISTO):
        raise ErroFerramenta("A forma deve ser 'debito' ou 'misto' (ou fique em branco).")
    if forma == _FORMA_DEBITO:
        return _Pedido(forma)
    pct = _int_opcional(entrada, "entrada_pct")
    valor = _dinheiro_opcional(entrada, "entrada")
    if (pct is None) == (valor is None):
        raise ErroFerramenta(
            "No pagamento dividido, informe a entrada em `entrada_pct` (ex.: metade = 50) "
            "ou em `entrada` (valor em reais), um dos dois."
        )
    return _Pedido(forma, pct, valor)


def _data_respondida(estado: EstadoAtendimento, ctx: ContextoFerramentas) -> tuple[bool, bool]:
    """(respondida, dita agora): a data na ficha, "ainda nao sei" ja registrado, ou "ainda nao
    sei" dito nesta fala (solto, se a IA acabou de perguntar a data; senao, citando a data)."""
    if _data_dita(estado):
        return True, False
    fala = ctx.fala_do_cliente
    if fala:
        perguntou = AssuntoPergunta.DATA.value in estado.perguntas_anteriores
        if sem_preferencia_em(fala, CampoPreferencia.DATA_COMPRA, citando=not perguntou):
            return True, True
    return False, False


def _com_data_sem_saber(estado: EstadoAtendimento) -> EstadoAtendimento:
    interesse = estado.ficha.interesse
    ficha = estado.ficha.com_interesse(
        sem_preferencia=interesse.sem_preferencia | {CampoPreferencia.DATA_COMPRA}
    )
    return replace(estado, ficha=ficha)


def _chave_da_cor(item: ItemEstoque) -> str:
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _cor_inexistente(cor: str | None, itens: list[ItemEstoque]) -> bool:
    """O cliente pediu uma cor e nenhum item dessa lista a tem."""
    if not cor:
        return False
    alvo = chave_cor(cor) or cor.strip().lower()
    return not any(_chave_da_cor(i) == alvo for i in itens)


def _citar_cor(
    item: ItemEstoque,
    itens: list[ItemEstoque],
    cor: str | None,
    *,
    assumida: bool,
    confirmado: bool,
) -> bool:
    """O texto cita a cor quando ela foi escolhida (ou assumida pela mais cara) ou e a unica; com
    cores no mesmo preco e sem escolha, citar uma so sugeriria que as outras custam diferente."""
    if confirmado or assumida:
        return True
    if cor and (chave_cor(cor) or cor.strip().lower()) == _chave_da_cor(item):
        return True
    do_mesmo = [i for i in itens if i.capacidade == item.capacidade and i.condicao == item.condicao]
    return len(lista_de_cores(do_mesmo)) <= 1


async def _consultar_preco(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    pedido = _pedido(entrada)
    modelo = await _modelo_da_loja(_texto_obrigatorio(entrada, "modelo"), ctx)
    estado = _contagem_do_modelo(estado, modelo)
    capacidade: Capacidade | None = _capacidade_opcional(entrada)
    condicao = _condicao_opcional(entrada)
    parcelas = _int_opcional(entrada, "parcelas")
    if parcelas is not None and parcelas < 1:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.")
    atual = estado.ficha.interesse
    cor: str | None = None
    sem_preferencia: frozenset[CampoPreferencia] = frozenset()
    if atual.modelo == modelo:
        capacidade = capacidade or atual.capacidade
        condicao = condicao or atual.condicao
        cor = atual.cor
        sem_preferencia = atual.sem_preferencia

    todos = await ctx.estoque.buscar(ctx.loja_id, modelo)
    itens = [i for i in filtrar(todos, modelo, capacidade) if condicao in (None, i.condicao)]
    if not itens:
        raise ErroFerramenta(
            "Não há unidades disponíveis com esses critérios. Consulte o estoque com "
            "consultar_estoque e ofereça ao cliente o que existe, sem citar valores."
        )

    orcamento = estado.ficha.orcamento_max
    if orcamento is not None:
        # #109: com orcamento na ficha, so o que cabe no valor a vista chega ao modelo
        from .estoque import dentro_do_orcamento  # estoque importa deste modulo

        itens = await dentro_do_orcamento(ctx, itens, orcamento)
        if not itens:
            return _Saida(
                {
                    "status": "acima_do_orcamento",
                    "acima_do_orcamento": True,
                    "instrucao": (
                        "Nada desse modelo cabe no orçamento que o cliente informou. Não cite "
                        "valores: diga isso com honestidade e chame recomendar_aparelho para "
                        "sugerir uma opção dentro do orçamento."
                    ),
                },
                estado,
            )

    itens = sem_cores_recusadas(itens, estado.cores_recusadas)
    data_respondida, data_dita_agora = _data_respondida(estado, ctx)
    if data_dita_agora:
        estado = _com_data_sem_saber(estado)

    # item confirmado: o aparelho esta inteiro definido (capacidade, condicao e cor)
    confirmado = _produto_confirmado(estado, modelo, itens)
    candidatos = itens if confirmado is None else [confirmado]
    if confirmado is not None:
        capacidade, condicao, cor = confirmado.capacidade, confirmado.condicao, confirmado.cor

    chave = _chave_da_consulta(modelo, capacidade, condicao)
    vezes = _vezes_da_cor(estado, chave)
    perguntar_uso = deve_perguntar_uso(ctx.ritmo, estado.ficha.uso, estado.uso_perguntado)
    decisao = decidir_preco(
        candidatos,
        capacidade=capacidade,
        condicao=condicao,
        cor=cor,
        # o valor exato deste aparelho ja saiu sem a data (2o pedido, spec 059): parcelas,
        # debito e o proprio valor seguem liberados ate a data chegar (revisao do PR #497)
        data_respondida=data_respondida or _valor_ja_mostrado(estado, candidatos),
        sem_preferencia=sem_preferencia,
        vezes_cor_pedida=vezes,
        perguntar_uso=perguntar_uso,
        segundo_pedido=libera_no_segundo_pedido(estado.pedidos_sem_valor),
        usos=usos_de(estado.ficha.uso),
    )
    if isinstance(decisao, FaltaDado):
        if decisao.dado == "uso":
            estado = replace(estado, uso_perguntado=True)
        fatos, passo = _bloqueado(decisao)
        return _Saida(fatos, estado, passo)
    estado = replace(estado, vezes_cor_pedida=vezes, cor_pedida_para=chave)
    if isinstance(decisao, PedirCor):
        estado = replace(estado, vezes_cor_pedida=vezes + 1)
        saida = _pedir_cor(decisao, cor if _cor_inexistente(cor, candidatos) else None)
        return _Saida(saida, estado, Candidato(Passo.COR, "preco"))
    if isinstance(decisao, APartirDe):
        return await _a_partir_de(ctx, estado, modelo, decisao, candidatos)
    return await _preco_decidido(
        ctx,
        estado,
        modelo,
        decisao,
        candidatos,
        cor,
        confirmado is not None,
        parcelas,
        pedido,
        data_pendente=not data_respondida,
    )


def _valor_ja_mostrado(estado: EstadoAtendimento, candidatos: list[ItemEstoque]) -> bool:
    """O cliente ja viu o valor exato de um dos aparelhos desta consulta (`preco_mostrado`)."""
    mostrado = estado.preco_mostrado
    return mostrado is not None and any(i.sku == mostrado.get("sku") for i in candidatos)


def _contagem_do_modelo(estado: EstadoAtendimento, modelo: ModeloAparelho) -> EstadoAtendimento:
    """A contagem dos pedidos sem valor e por aparelho (spec 059): com outro modelo ela recomeca
    em 1 (se havia pedido); sem modelo gravado, a contagem ja feita passa a valer para este."""
    chave = _nome_exibicao(modelo)
    if estado.pedidos_sem_valor == 0 or estado.pedido_valor_modelo == chave:
        return estado
    if estado.pedido_valor_modelo is None:
        return replace(estado, pedido_valor_modelo=chave)
    return replace(
        estado, pedido_valor_modelo=chave, pedidos_sem_valor=min(estado.pedidos_sem_valor, 1)
    )


def _chave_da_consulta(
    modelo: ModeloAparelho, capacidade: Capacidade | None, condicao: Condicao | None
) -> str:
    return f"{_nome_exibicao(modelo)}|{capacidade or ''}|{condicao.value if condicao else ''}"


def _vezes_da_cor(estado: EstadoAtendimento, chave: str) -> int:
    """Quantas vezes a cor ja foi pedida para ESTA consulta (muda modelo, capacidade ou condicao:
    recomeca do zero)."""
    return estado.vezes_cor_pedida if estado.cor_pedida_para == chave else 0


def _bloqueado(falta: FaltaDado) -> tuple[dict[str, Any], Candidato]:
    """O que trava o valor, como fato; o passo leva a justificativa na mesma pergunta ("Para te
    passar o valor certinho, ...": spec 037, conversa de 2026-12-14)."""
    extra = ""
    if falta.dado == "uso":
        faltam, falta_texto = ["uso"], "saber para que o cliente vai usar o aparelho"
        extra = _EXTRA_USO
        passo = Passo.USO
    elif falta.dado == "capacidade":
        faltam, falta_texto = [_FALTA_CAPACIDADE], "a capacidade"
        passo = Passo.CAPACIDADE
    elif falta.dado == "condicao":
        faltam, falta_texto = ["condicao"], "o cliente escolher entre o novo e o seminovo"
        passo = Passo.CONDICAO
    else:
        faltam, falta_texto, extra = ["data"], "saber para quando é a compra", _EXTRA_DATA
        passo = Passo.DATA
    fatos = {
        "status": "bloqueado",
        "bloqueado": True,
        "mensagem": _BLOQUEADO.format(falta=falta_texto, extra=extra),
        "faltam": faltam,
    }
    return fatos, Candidato(passo, "preco", {"motivo": "preco"})


async def _preco_decidido(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    decisao: PrecoExato,
    itens: list[ItemEstoque],
    cor: str | None,
    confirmado: bool,
    parcelas: int | None,
    pedido: _Pedido,
    data_pendente: bool = False,
) -> _Saida:
    item = decisao.item
    citar = _citar_cor(item, itens, cor, assumida=decisao.cor_assumida, confirmado=confirmado)
    if decisao.capacidade_pelo_uso and estado.ficha.interesse.modelo == modelo:
        # a capacidade que o uso decidiu fica na ficha, como se escolhida: o decisor nao a pede
        # de novo (spec 066); o cliente que escolher outra substitui
        estado = replace(estado, ficha=estado.ficha.com_interesse(capacidade=item.capacidade))
    saida = await _preco_exato(
        ctx,
        estado,
        modelo,
        item,
        parcelas,
        pedido,
        citar,
        decisao.assumidas,
        capacidade_pelo_uso=decisao.capacidade_pelo_uso,
    )
    mostrado = {"sku": item.sku, "preco_pix": str(item.preco_pix.valor)}
    passo = _passo_final(estado, decisao.perguntar_cor)
    if data_pendente:
        # 2o pedido (spec 059): o valor saiu sem a data; a pergunta do turno e a da data
        saida["data_pendente"] = True
        saida["mensagem"] += _DATA_PENDENTE
        passo = Candidato(Passo.DATA, "preco")
    novo = replace(estado, preco_mostrado=mostrado, pedidos_sem_valor=0)
    return _Saida(saida, novo, passo)


_PASSO_DO_QUE_FALTA: dict[str, Passo] = {
    "capacidade": Passo.CAPACIDADE,
    "condicao": Passo.CONDICAO,
    "cor": Passo.COR,
}


async def _a_partir_de(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    decisao: APartirDe,
    itens: list[ItemEstoque],
) -> _Saida:
    """2o pedido com o produto aberto (spec 059): o menor preco entre as opcoes que batem, como
    dados (a IA escreve a frase; a do codigo vai em `frase_reserva`, spec 065) e sem pergunta (a do
    que falta vem do `passo`). Nao grava `preco_mostrado` e a contagem dos pedidos fica."""
    item = decisao.item
    desconto = await _desconto_dado(ctx, estado, item.preco_pix)
    a_vista = await _a_vista(ctx, item.preco_pix, desconto)
    opcao = str(item.capacidade)
    if item.condicao is Condicao.SEMINOVO:
        opcao += " seminovo"
    if decisao.falta == "cor" and item.cor:
        opcao += f", na cor {cor_ao_cliente(item.cor)}"
    texto = f"O {_nome_exibicao(modelo)} sai a partir de {destacar(str(a_vista))} no Pix ({opcao})."
    detalhe = {"cores": ", ".join(lista_de_cores(itens))} if decisao.falta == "cor" else {}
    saida: dict[str, Any] = {
        "status": "a_partir_de",
        "a_partir_de": {
            "sku": item.sku,
            "preco_pix": str(a_vista),
            "modelo": _nome_exibicao(modelo),
            "capacidade": str(item.capacidade),
            "condicao": item.condicao.value,
            "cor": cor_ao_cliente(item.cor) if item.cor and item.cor.strip() else None,
        },
        "faltam": [decisao.falta],
        FRASE_RESERVA: texto,
        "mensagem": _ENVIAR_A_PARTIR_DE,
    }
    return _Saida(saida, estado, Candidato(_PASSO_DO_QUE_FALTA[decisao.falta], "preco", detalhe))


def _pedir_cor(decisao: PedirCor, cor_inexistente: str | None) -> dict[str, Any]:
    """Cores com precos diferentes e a cor nao escolhida: a lista inteira, sem nenhum valor (a
    pergunta da cor vem do objetivo do turno)."""
    # duas cores: o vendedor fala numa frase; tres ou mais, em lista (spec 063)
    em_frase = len(decisao.cores) == 2
    lista = formatar_lista_cores(decisao.cores)
    frase_de_cores = juntar_em_frase(decisao.cores)
    tem_nas_cores = f"Tem nas cores {frase_de_cores}."
    valor_muda = (
        "O valor muda conforme a cor, então só consigo te passar o valor exato com a cor escolhida."
    )
    if cor_inexistente is not None:
        nome = cor_ao_cliente(cor_inexistente)
        if em_frase:
            cores = f"Não temos {nome} nessa versão, mas temos nas cores {frase_de_cores}."
        else:
            cores = f"Não temos {nome} nessa versão, mas temos:\n{lista}"
        texto = f"{cores}\n{valor_muda}"
    elif decisao.insistencia:
        texto = (
            "Entendo que você quer o valor, mas cada cor tem um preço diferente e só consigo te "
            "passar o valor exato com a cor escolhida. "
            + (tem_nas_cores if em_frase else f"São essas:\n{lista}")
        )
    else:
        texto = f"{tem_nas_cores}\n{valor_muda}" if em_frase else f"{valor_muda} Temos:\n{lista}"
    saida: dict[str, Any] = {
        "status": "pedir_cor",
        "cores": list(decisao.cores),
        "insistencia": decisao.insistencia,
    }
    if cor_inexistente is not None:
        saida["cor_pedida_inexistente"] = cor_ao_cliente(cor_inexistente)
    saida[FRASE_RESERVA] = texto
    saida["mensagem"] = _ENVIAR_PEDIR_COR
    return saida


def _capitalizar(frase: str) -> str:
    return frase[:1].upper() + frase[1:]


def _frase_parcelas(
    parcelamento: ParcelaAte, pedidas: int | None, leve: bool, sem_juros: bool = False
) -> str:
    """Parcelas no cartao pela maior taxa: sem numero pedido, "ate Nx de R$ X"; com numero,
    "Nx de ate R$ X"; acima do maximo da loja, diz que parcela ate o maximo. Loja que nao repassa
    a taxa acrescenta "sem juros"."""
    n, parcela = parcelamento.parcelas, parcelamento.valor_parcela
    cartao = "no cartão sem juros" if sem_juros else "no cartão"
    if pedidas is None:
        return f"até {n}x de {parcela} {cartao}"
    if parcelamento.limitada_ao_maximo:
        if leve:
            return f"até {n}x de {parcela} {cartao} (em {pedidas}x não dá)"
        return f"até {n}x de {parcela} {cartao} (em {pedidas}x não é possível)"
    return f"{n}x de até {parcela} {cartao}"


async def _debito(ctx: ContextoFerramentas, preco: Dinheiro) -> Dinheiro | None:
    """Valor no debito pela regra da loja (normal, com taxa ou com desconto); None se nao ha."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.debito:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    try:
        return calcular_pagamento(preco, zero, zero, Debito(), config.regras, taxas).total_pago
    except PagamentoError:
        return None


@dataclass(frozen=True, slots=True)
class _Misto:
    entrada_pix: Dinheiro
    parcelas: int
    valor_parcela: Dinheiro


async def _misto(
    ctx: ContextoFerramentas, preco: Dinheiro, pedido: _Pedido, parcelas: int | None
) -> _Misto | None | Dinheiro:
    """Entrada no Pix (sem desconto) e o resto no cartao pela maior taxa. None = a loja nao divide;
    um `Dinheiro` = a entrada cobre o preco todo (vira Pix total)."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if not formas.entrada_mais_credito:
        return None
    config = await _config_preco(ctx)
    try:
        entrada = entrada_do_misto(preco, pct=pedido.entrada_pct, valor=pedido.entrada)
    except EntradaDoMistoInvalida as erro:
        raise ErroFerramenta(f"Entrada inválida: {erro}") from None
    if entrada >= preco:
        return entrada
    n = (
        config.regras.max_parcelas
        if parcelas is None
        else min(parcelas, config.regras.max_parcelas)
    )
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    try:
        proposta = calcular_pagamento(
            preco, zero, zero, EntradaMaisCredito(entrada, n), config.regras, taxas
        )
    except PagamentoError:
        return None
    return _Misto(entrada, n, proposta.valor_parcela)


def _texto_da_forma(
    pedido: _Pedido, debito: Dinheiro | None, misto: _Misto | None, sem_juros: bool
) -> str | None:
    """A frase do que o cliente pediu (debito ou misto); None se a loja nao oferece."""
    if pedido.forma == _FORMA_DEBITO and debito is not None:
        return f"no débito sai por {destacar(str(debito))}"
    if pedido.forma == _FORMA_MISTO and misto is not None:
        cartao = "no cartão sem juros" if sem_juros else "no cartão"
        return (
            f"com {destacar(str(misto.entrada_pix))} de entrada no Pix, o restante fica em "
            f"{misto.parcelas}x de {misto.valor_parcela} {cartao}"
        )
    return None


def _sem_juros_ate(regras: RegrasPreco) -> int:
    """Ate quantas parcelas o cartao sai sem juros: sem repasse da taxa, todas; com repasse, o
    `sem_juros_ate` da loja (1 = a loja nao tem parcelamento sem juros)."""
    return regras.max_parcelas if not regras.repassa_taxa else regras.sem_juros_ate


def _sem_juros_em(regras: RegrasPreco, parcelas: int) -> bool:
    return not regras.repassa_taxa or (
        regras.sem_juros_ate >= _PARCELAS_SEM_JUROS_MIN and parcelas <= regras.sem_juros_ate
    )


async def _dados_sem_juros(
    ctx: ContextoFerramentas, regras: RegrasPreco, base: Dinheiro, debito_sem_taxa: bool
) -> dict[str, Any]:
    """Os dados de "ate quanto sem juros?": o N da loja com a parcela dele (sobre a base que o
    cliente paga) ou, sem parcelamento sem juros, onde nao ha juros (a taxa e da maquininha).
    Vazio quando a loja nao parcela."""
    if regras.max_parcelas <= 1:
        return {}
    ate = _sem_juros_ate(regras)
    if ate <= 1:
        return {"sem_juros_so_no": "Pix ou débito" if debito_sem_taxa else "Pix"}
    parcelamento = await _maior_parcelamento(ctx, base, ate)
    if parcelamento is None:
        return {}
    return {
        "parcela_sem_juros": {
            "parcelas": parcelamento.parcelas,
            "valor_parcela": str(parcelamento.valor_parcela),
            "acima_com_taxa": regras.repassa_taxa and parcelamento.parcelas < regras.max_parcelas,
        }
    }


def pode_dizer_o_valor_do_usado(tabela: TabelaTroca, ctx: ContextoFerramentas) -> bool:
    """Spec 028: com a opcao da loja desmarcada a IA nao diz o valor do usado por conta propria;
    so se o cliente perguntar diretamente quanto vale o aparelho dele (a fala deste turno)."""
    return tabela.mostrar_valor_troca or (
        ctx.fala_do_cliente is not None and pergunta_valor_troca(ctx.fala_do_cliente)
    )


@dataclass(frozen=True, slots=True)
class TrocaAvaliada:
    """A troca ja avaliada (avaliacao fechada pela ficha), limitada aos tetos do dominio."""

    valor: Dinheiro
    limitada: bool
    """A tabela valia mais que o menor preco de venda do modelo ou que o aparelho desejado."""
    mostrar: bool
    """A IA pode dizer o valor do usado (opcao da loja ou o cliente perguntou; spec 028)."""
    aparelho: str
    """O usado do cliente ("iPhone 12"), para a frase "a troca do seu iPhone 12" sem o valor."""

    @property
    def descricao(self) -> str:
        """Como o texto cita a troca: "a troca de R$ 1.050,00" ou, sem o valor, "a troca do X"."""
        return f"a troca de {self.valor}" if self.mostrar else f"a troca do seu {self.aparelho}"


async def troca_avaliada(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, preco_desejado: Dinheiro
) -> TrocaAvaliada | None:
    """A troca do cliente quando a avaliacao esta fechada, ja limitada ao menor preco de venda do
    modelo dele e ao preco do aparelho desejado (`preco_desejado`; spec 029). None = sem troca."""
    ficha = estado.ficha
    u = ficha.usado
    if ficha.tem_troca is not True or not avaliacao_fechada(u):
        return None
    if u.modelo is None or u.capacidade is None:
        return None
    tabela = await ctx.config.obter_troca(ctx.loja_id)
    avaliacao = estimar_troca(
        tabela,
        u.modelo,
        u.capacidade,
        CondicaoParcial(
            tela_danificada=u.tela_danificada,
            traseira_danificada=u.traseira_danificada,
            carcaca_marcada=u.carcaca_marcada,
            bateria_pct=u.bateria_pct,
            camera_ok=u.camera_ok,
            outros_defeitos=u.outros_defeitos,
            peca_trocada=u.peca_trocada,
        ),
    )
    if isinstance(avaliacao, AvaliacaoNaLoja):
        return None
    valor, limitada = await limitar_ao_preco_de_venda(
        ctx, u.modelo, u.capacidade, avaliacao.valor, preco_desejado
    )
    return TrocaAvaliada(
        valor,
        limitada,
        mostrar=pode_dizer_o_valor_do_usado(tabela, ctx),
        aparelho=_nome_exibicao(u.modelo),
    )


@dataclass(frozen=True, slots=True)
class _ComTroca:
    """O preco com a troca ja avaliada (e o desconto ja dado): a mesma conta de
    `registrar_usado.diferenca` (preco - desconto - troca, Pix pela regra da loja, cartao pela
    maior taxa)."""

    troca: Dinheiro
    pix: Dinheiro
    base: Dinheiro
    cobre: bool
    parcelamento: ParcelaAte | None
    limitada: bool = False
    """A tabela valia mais que o menor preco de venda do modelo: a troca foi limitada a ele."""
    mostrar: bool = True
    """A IA pode dizer o valor do usado (opcao da loja ou o cliente perguntou; spec 028)."""
    aparelho: str = ""
    """O usado do cliente ("iPhone 12"), para a frase "a troca do seu iPhone 12" sem o valor."""

    @property
    def descricao(self) -> str:
        """Como o texto cita a troca: "a troca de R$ 1.050,00" ou, sem o valor, "a troca do X"."""
        return f"a troca de {self.troca}" if self.mostrar else f"a troca do seu {self.aparelho}"


async def _com_troca(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    preco: Dinheiro,
    parcelas: int | None,
    desconto: Dinheiro | None = None,
) -> _ComTroca | None:
    avaliada = await troca_avaliada(ctx, estado, preco)
    if avaliada is None:
        return None
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    desconto = desconto or Dinheiro.zero()
    pix = calcular_pagamento(preco, desconto, avaliada.valor, PixDinheiro(), config.regras, taxas)
    base = (preco - desconto - avaliada.valor).nao_negativo()
    cobre = pix.aviso is AvisoProposta.TROCA_COBRE_O_VALOR or base.zerado
    parcelamento = None if cobre else await _maior_parcelamento(ctx, base, parcelas)
    return _ComTroca(
        avaliada.valor,
        pix.total_pago,
        base,
        cobre,
        parcelamento,
        avaliada.limitada,
        mostrar=avaliada.mostrar,
        aparelho=avaliada.aparelho,
    )


def _dados_do_aparelho(
    modelo: ModeloAparelho, item: ItemEstoque, citar_cor: bool, garantia: str | None
) -> dict[str, Any]:
    """O que a IA pode dizer do produto (spec 065): modelo, capacidade, condicao, a cor em
    portugues (so quando e para cita-la), a bateria do seminovo e a garantia da loja."""
    dados: dict[str, Any] = {
        "modelo": _nome_exibicao(modelo),
        "capacidade": str(item.capacidade),
        "condicao": item.condicao.value,
    }
    if item.cor and item.cor.strip() and citar_cor:
        dados["cor"] = cor_ao_cliente(item.cor)
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        dados["bateria_pct"] = item.bateria_pct
    if garantia is not None:
        dados["garantia"] = garantia
    return dados


def _dado_assumido(
    campo: CampoPreferencia, item: ItemEstoque, pelo_uso: bool = False
) -> dict[str, Any]:
    """A opcao que o sistema escolheu pelo cliente, como dado (a frase vai na reserva), com o
    `motivo` (spec 066): `uso` (a capacidade deduzida do uso) ou `sem_preferencia`."""
    motivo = "uso" if pelo_uso and campo is CampoPreferencia.CAPACIDADE else "sem_preferencia"
    if campo is CampoPreferencia.CONDICAO:
        outra = Condicao.SEMINOVO if item.condicao is Condicao.NOVO else Condicao.NOVO
        return {
            "campo": campo.value,
            "escolhida": item.condicao.value,
            "outra": outra.value,
            "motivo": motivo,
        }
    if campo is CampoPreferencia.CAPACIDADE:
        return {"campo": campo.value, "escolhida": str(item.capacidade), "motivo": motivo}
    return {"campo": campo.value, "escolhida": cor_ao_cliente(item.cor or ""), "motivo": motivo}


async def _preco_exato(
    ctx: ContextoFerramentas,
    estado: EstadoAtendimento,
    modelo: ModeloAparelho,
    item: ItemEstoque,
    parcelas: int | None = None,
    pedido: _Pedido = _Pedido(),
    citar_cor: bool = True,
    assumidas: tuple[CampoPreferencia, ...] = (),
    capacidade_pelo_uso: bool = False,
) -> dict[str, Any]:
    desconto = await _desconto_dado(ctx, estado, item.preco_pix)
    com_troca = await _com_troca(ctx, estado, item.preco_pix, parcelas, desconto)
    # o que o cliente paga de fato: com a troca avaliada e o desconto ja dado, o preco ja sai sem
    # eles (spec 029)
    base = (item.preco_pix - desconto).nao_negativo() if com_troca is None else com_troca.base
    a_vista = await _a_vista(ctx, item.preco_pix, desconto) if com_troca is None else com_troca.pix
    parcelamento = (
        await _maior_parcelamento(ctx, base, parcelas)
        if com_troca is None
        else com_troca.parcelamento
    )
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    garantia = garantia_do_item(perfil, item.condicao)
    regras = (await _config_preco(ctx)).regras
    sem_juros = parcelamento is not None and _sem_juros_em(regras, parcelamento.parcelas)
    debito = await _debito(ctx, base)
    misto = await _misto(ctx, base, pedido, parcelas) if pedido.forma == _FORMA_MISTO else None
    pix_total = isinstance(misto, Dinheiro)
    misto_parcelado = misto if isinstance(misto, _Misto) else None
    sem_juros_misto = misto_parcelado is not None and _sem_juros_em(
        regras, misto_parcelado.parcelas
    )
    da_forma = _texto_da_forma(pedido, debito, misto_parcelado, sem_juros_misto)
    # um destaque so por mensagem: o valor da forma pedida, se houver; senao o a vista
    vista = str(a_vista) if da_forma is not None else destacar(str(a_vista))
    if com_troca is not None and com_troca.cobre:
        texto = (
            f"{_atributos(modelo, item, citar_cor)}. {_capitalizar(com_troca.descricao)} cobre o "
            "valor do aparelho, então não sobra diferença a pagar; a loja confirma o fechamento"
        )
    elif _leve(estado):
        texto = "Esse" + _atributos(modelo, item, citar_cor).removeprefix("O")
        if garantia is not None:
            texto += f", com garantia ({garantia})"
        texto += ", com a troca, fica" if com_troca is not None else ", fica"
        texto += f" {vista} no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += " ou " + _frase_parcelas(parcelamento, parcelas, True, sem_juros)
    else:
        texto = _atributos(modelo, item, citar_cor)
        if garantia is not None:
            texto += f", com garantia da loja ({garantia})"
        texto += ", com a troca, sai por" if com_troca is not None else ", sai por"
        texto += f" {vista} à vista no Pix"
        if da_forma is not None:
            texto += f"; {da_forma}"
        elif pix_total:
            texto += " (com esse valor de entrada, é só pagar tudo no Pix)"
        elif parcelamento is not None:
            texto += ", e parcelamos em " + _frase_parcelas(
                parcelamento, parcelas, False, sem_juros
            )
    if com_troca is not None and not com_troca.cobre:
        texto += f". {_capitalizar(com_troca.descricao)} já está descontada"
    if desconto > Dinheiro.zero() and not (com_troca is not None and com_troca.cobre):
        texto += f". Tudo já com o desconto de {desconto}"
    assumida = ". ".join(
        frase_assumida(campo, item, pelo_uso=capacidade_pelo_uso) for campo in assumidas
    )
    if assumida:
        texto = f"{_capitalizar(assumida)}. {texto}"
    texto += "."
    mensagem = _ENVIAR + (_USAR_ASSUMIDA if assumida else "")
    saida: dict[str, Any] = {
        "status": "preco",
        "preco_pix": str(a_vista),
        "parcelamento": (
            None
            if parcelamento is None
            else {
                "parcelas": parcelamento.parcelas,
                "valor_parcela": str(parcelamento.valor_parcela),
                "limitada_ao_maximo": parcelamento.limitada_ao_maximo,
            }
        ),
        "sku": item.sku,
        "aparelho": _dados_do_aparelho(modelo, item, citar_cor, garantia),
        FRASE_RESERVA: texto,
    }
    if assumidas:
        saida["assumida"] = [
            _dado_assumido(campo, item, capacidade_pelo_uso) for campo in assumidas
        ]
    if desconto > Dinheiro.zero():
        saida["desconto_aplicado"] = str(desconto)
        mensagem += _USAR_COM_DESCONTO
    if com_troca is not None:
        saida["preco_pix_sem_troca"] = str(await _a_vista(ctx, item.preco_pix, desconto))
        # o preco cheio com a parcela dele: a parcela com troca nunca fica colada no preco sem troca
        cheio = await _maior_parcelamento(ctx, (item.preco_pix - desconto).nao_negativo(), parcelas)
        saida["sem_troca"] = {
            "pix": saida["preco_pix_sem_troca"],
            "parcelas": (
                None
                if cheio is None
                else {
                    "parcelas": cheio.parcelas,
                    "valor_parcela": str(cheio.valor_parcela),
                    "total": str(cheio.valor_parcela * cheio.parcelas),
                    "limitada_ao_maximo": cheio.limitada_ao_maximo,
                }
            ),
        }
        saida["com_troca"] = {
            "aparelho_usado": com_troca.aparelho,
            **({"troca": str(com_troca.troca)} if com_troca.mostrar else {}),
            "pix": str(com_troca.pix),
            "parcelas": (
                None
                if com_troca.parcelamento is None
                else {
                    "parcelas": com_troca.parcelamento.parcelas,
                    "valor_parcela": str(com_troca.parcelamento.valor_parcela),
                    "total": str(
                        com_troca.parcelamento.valor_parcela * com_troca.parcelamento.parcelas
                    ),
                    "limitada_ao_maximo": com_troca.parcelamento.limitada_ao_maximo,
                }
            ),
            "troca_cobre_o_aparelho": com_troca.cobre,
        }
        if com_troca.limitada:
            saida["com_troca"]["limitada_ao_preco_de_venda"] = True
        mensagem += _USAR_COM_TROCA
        if not com_troca.mostrar:
            mensagem += _SEM_VALOR_DO_USADO
    if parcelamento is not None:
        saida["cartao"] = {
            "parcelas": parcelamento.parcelas,
            "valor_parcela": str(parcelamento.valor_parcela),
            "total": str(parcelamento.valor_parcela * parcelamento.parcelas),
            "sem_juros": sem_juros,
            "sem_juros_ate": _sem_juros_ate(regras),
        }
        if parcelas is not None:
            saida["cartao"]["parcelas_pedidas"] = parcelas
        sem_juros_dados = await _dados_sem_juros(
            ctx,
            regras,
            base,
            debito_sem_taxa=debito is not None
            and regras.regra_debito in (RegraDebito.NORMAL, RegraDebito.DESCONTO),
        )
        if sem_juros_dados:
            saida["cartao"].update(sem_juros_dados)
            mensagem += _USAR_SEM_JUROS
    saida["mensagem"] = mensagem
    if debito is not None:
        saida["debito"] = {"valor": str(debito)}
    elif pedido.forma == _FORMA_DEBITO:
        saida["debito_recusado"] = _DEBITO_RECUSADO
    if pedido.forma == _FORMA_MISTO:
        if misto_parcelado is not None:
            saida["misto"] = {
                "entrada_pix": str(misto_parcelado.entrada_pix),
                "parcelas": misto_parcelado.parcelas,
                "valor_parcela": str(misto_parcelado.valor_parcela),
            }
        elif pix_total:
            saida["sugestao_pix_total"] = str(a_vista)
        else:
            saida["misto_recusado"] = _MISTO_RECUSADO
    return saida


_DEF_CONSULTAR_PRECO = DefinicaoFerramenta(
    nome="consultar_preco",
    descricao=(
        "Preço do APARELHO (não da troca): devolve só dados (valores, aparelho, parcelas) e você "
        "escreve a frase. Chame quando o cliente pedir preço, "
        "com o que ele já disse (modelo, capacidade, condição). O sistema decide e devolve um "
        "`status`: `bloqueado` (falta a capacidade, a condição ou a data da compra: nenhum "
        "valor sai no 1º pedido), `pedir_cor` "
        "(as cores têm preços diferentes: a lista sai sem valores), `a_partir_de` (o cliente "
        "pediu de novo e falta capacidade, condição ou cor: `a_partir_de` traz o menor valor "
        "entre as opções que batem, e a pergunta é a do objetivo do turno) ou `preco` (com "
        "`assumida` quando o sistema escolheu a opção mais em conta que atende o uso (a capacidade "
        "sai do uso dele: fotos, vídeos ou jogos), ou `data_pendente` quando ele "
        "pediu de novo e a data ainda falta). Escreva os valores exatos, como vieram. "
        "Com a troca já avaliada (todas as perguntas do aparelho respondidas) devolve também "
        "`com_troca` (troca, pix e parcelas já com a troca descontada): são os únicos valores a "
        "dizer. Também responde juros e débito: `cartao` "
        "(parcelas, valor_parcela, total, sem_juros, sem_juros_ate e, com parcelamento sem juros, "
        'parcela_sem_juros: a resposta de "até quanto sem juros?") e `debito.valor`; com '
        "`forma='misto'` devolve `misto` (entrada_pix, parcelas, valor_parcela) ou "
        "`misto_recusado`. Com `preco`, "
        "`aparelho` traz o que dizer do produto, `preco_pix` o valor à vista e `cartao` o "
        "parcelamento máximo: o à vista e o parcelamento entram sempre. "
        "Se o cliente pediu um número de parcelas, "
        "passe em `parcelas`: o valor sai "
        'pela maior taxa ("Nx de até R$ X"), sem perguntar a bandeira. Valores só desta '
        "ferramenta e de calcular_proposta; nunca faça contas. O valor da troca avaliada sai em "
        "`com_troca` e, com a ficha completa, em calcular_proposta."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt("Marca e modelo, ex.: 'iPhone 15 Pro Max'.", nulo=False),
            "capacidade": _txt("Capacidade que o cliente disse, ex.: '256GB'; null se não disse."),
            "condicao": _condicao_esquema(),
            "parcelas": {
                "type": ["integer", "null"],
                "description": (
                    "Número de parcelas que o cliente pediu no cartão (ex.: 10); null se ele "
                    "não pediu um número. Sem número, sai o parcelamento máximo da loja."
                ),
            },
            "forma": {
                "anyOf": [{"type": "string", "enum": ["debito", "misto"]}, {"type": "null"}],
                "description": (
                    "'debito' se ele perguntou do débito (ou do desconto no débito); 'misto' se "
                    "quer dividir o pagamento (parte no Pix, resto no cartão). null nos outros "
                    "casos."
                ),
            },
            "entrada_pct": {
                "type": ["integer", "null"],
                "description": (
                    "Só com forma='misto': percentual do preço pago de entrada no Pix "
                    "(metade = 50). Use este OU `entrada`."
                ),
            },
            "entrada": _txt(
                "Só com forma='misto': valor em reais da entrada no Pix, ex.: '2000'. "
                "Use este OU `entrada_pct`."
            ),
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_CONSULTAR_PRECO, _consultar_preco)]
