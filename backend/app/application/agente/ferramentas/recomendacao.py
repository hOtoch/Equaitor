"""Ferramentas `recomendar_aparelho` e `sugerir_upgrade`: venda consultiva decidida pelo codigo.

`recomendar_aparelho`: com o orcamento (e o uso) do cliente o dominio escolhe o aparelho que mais se
aproxima do teto e os dois vizinhos de preco (um pouco acima, ate 15% alem do teto, e um pouco
abaixo); o codigo devolve so os dados (aparelho, motivo, preco a vista) e a IA escreve a lista com
as palavras dela; a frase de hoje fica em `frase_reserva` (spec 065; a pergunta vem do `passo` e do
objetivo do turno, spec 052). Sem orcamento o passo e o orcamento; se o cliente ja ignorou essa
pergunta (spec 010) devolve 3 opcoes, com preco, em vez de repetir: as mais em conta so se ele
falou de preco baixo (spec 024).
Marca pedida (na fala ou na ficha): so itens dela; sem estoque da marca, o status diz isso e o passo
e a marca (`sem_marca`), sem listar outra marca. A marca do aparelho que ele ja tem ou da na
troca nao conta; duas marcas pedidas sem nada que as separe (`MarcaAmbigua`) viram o passo da marca
(`pedir_marca`), sem listar aparelho (SCRUM-139).
`sugerir_upgrade`: depois da primeira ficha, uma vez por conversa, calcula a proposta do degrau
acima na MESMA forma de pagamento (sem gravar) e devolve a diferenca.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import montar_proposta
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.llm import DefinicaoFerramenta
from app.domain.cores import cor_ao_cliente
from app.domain.escolha import Oferecido
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Ficha, pendencias
from app.domain.proximo_passo import Candidato, Passo
from app.domain.recomendacao import (
    Alternativa,
    MarcaAmbigua,
    Recomendacao,
    Upsell,
    candidato_de_upgrade,
    da_marca,
    formatar_orcamento,
    marca_desejada,
    pede_barato,
    recomendar,
    sugestoes_de_entrada,
)
from app.domain.repeticao import AssuntoPergunta
from app.domain.valores import Dinheiro

from ._comum import (
    Ferramenta,
    _condicao_esquema,
    _condicao_opcional,
    _nome_exibicao,
    _objeto,
    _Saida,
)
from .estoque import aparelho_mostrado, com_preco_a_vista, itens_da_loja
from .interesse import com_orcamento_e_uso, orcamento_esquema, uso_esquema

_INSTRUCAO = (
    "Escreva a lista com as suas palavras, um aparelho por linha (o principal primeiro, depois "
    "o um pouco acima e o mais em conta), cada um com o modelo, o motivo e o preço à vista "
    "(preco_pix) exato, sem fazer contas. Se acima_do_orcamento=true, diga com honestidade que "
    "passa um pouco do que ele comentou. Quando ele escolher, chame registrar_interesse com o "
    "modelo (capacidade e cor) e depois consultar_estoque."
)
_INSTRUCAO_SO_PRINCIPAL = (
    "Apresente a opção com as suas palavras: o motivo ligado ao uso e o preço à vista "
    "(preco_pix) exato, sem fazer contas. Quando ele escolher, chame registrar_interesse com o "
    "modelo (capacidade e cor) e depois consultar_estoque."
)
_INSTRUCAO_ENTRADA = (
    "O cliente não disse quanto quer investir e o assunto do orçamento não volta: escreva a "
    "lista com as suas palavras, um aparelho por linha, com o preço à vista (preco_pix) exato "
    "no Pix; não faça contas. Não as apresente como as mais baratas: ele não falou de preço. "
    "Quando ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e depois "
    "consultar_estoque."
)
_INSTRUCAO_ENTRADA_BARATO = (
    "O cliente não disse quanto quer investir, mas pediu algo mais em conta, e o assunto do "
    "orçamento não volta: escreva a lista das opções mais em conta do estoque com as suas "
    "palavras, um aparelho por linha, com o preço à vista (preco_pix) exato no Pix; não faça "
    "contas. Quando ele escolher, chame registrar_interesse com o modelo (capacidade e cor) e "
    "depois consultar_estoque."
)
_INSTRUCAO_SEM_MARCA = (
    "A loja não tem a marca que o cliente pediu (diga isso a ele). Não ofereça nem cite "
    "aparelho de outra marca até ele dizer se aceita. Se aceitar, chame esta ferramenta de novo "
    "(ou consultar_estoque) com a marca que ele escolher."
)
_INSTRUCAO_PEDIR_MARCA = (
    "O cliente citou mais de uma marca e o sistema não escolhe por ele. Não liste nem recomende "
    "aparelho antes da resposta. Quando ele disser a marca, chame esta ferramenta de novo."
)
_SEM_ESTOQUE: dict[str, Any] = {
    "status": "sem_estoque",
    "mensagem": (
        "Não há aparelho disponível com esses critérios agora. Avise o cliente, sem citar "
        "valores, e ofereça chamar o vendedor."
    ),
}
_MOTIVO_ENTRADA = "uma opção de entrada"
_AVISO_ACIMA = (
    "Nada do estoque cabe no orçamento do cliente ({orcamento}): este é o mais em conta que a "
    "loja tem. Diga isso com honestidade, sem empurrar."
)


def _item_para_ia(item: ItemEstoque, motivo: str) -> dict[str, Any]:
    """Item para o LLM. `preco_pix` e o primeiro campo: o 1o valor "R$" do resultado e o dele."""
    saida: dict[str, Any] = {
        "preco_pix": str(item.preco_pix),
        "sku": item.sku,
        "modelo": _nome_exibicao(item.modelo),
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor) if item.cor else item.cor,
        "condicao": item.condicao.value,
    }
    if item.condicao is Condicao.SEMINOVO:
        saida["bateria_pct"] = item.bateria_pct
    saida["motivo"] = motivo
    return saida


def _alternativa_para_ia(
    alt: Alternativa, principal: ItemEstoque, orcamento: Dinheiro, acima: bool
) -> dict[str, Any]:
    diferenca = (
        alt.item.preco_pix - principal.preco_pix
        if acima
        else principal.preco_pix - alt.item.preco_pix
    )
    saida = {**_item_para_ia(alt.item, alt.motivo), "diferenca": str(diferenca)}
    if acima:
        saida["acima_do_orcamento"] = alt.item.preco_pix > orcamento
    return saida


def _descricao(item: ItemEstoque) -> str:
    """`iPhone 13 128GB seminovo (bateria em 88%)`."""
    texto = f"{_nome_exibicao(item.modelo)} {item.capacidade} {item.condicao.value}"
    if item.condicao is Condicao.SEMINOVO and item.bateria_pct is not None:
        texto += f" (bateria em {item.bateria_pct}%)"
    return texto


def _frase(motivo: str) -> str:
    return motivo[:1].upper() + motivo[1:]


def _topico(item: ItemEstoque, motivo: str, extra: str = "") -> str:
    preco = destacar(str(item.preco_pix))
    return f"• {_descricao(item)} por {preco} à vista no Pix. {_frase(motivo)}{extra}."


def _frase_reserva(rec: Recomendacao, orcamento: Dinheiro) -> str:
    """A frase de reserva da recomendacao (spec 065), sem ponto e virgula e sem pergunta.

    So entra se a IA errar um valor duas vezes: a lista normal e escrita por ela.

    Com alternativas: uma lista em topicos (principal, um pouco acima, mais em conta), cada uma
    com o aparelho, o valor a vista em negrito (`*R$ x*`) e o motivo. So o principal: uma frase.
    Os valores sao os da saida da ferramenta (nada e calculado pelo modelo).
    """
    principal = rec.principal
    preco = destacar(str(principal.preco_pix))
    if rec.acima_do_orcamento:
        return (
            f"Dentro dos {formatar_orcamento(orcamento)} que você comentou não temos nada no "
            f"estoque agora. O mais em conta é o {_descricao(principal)}, que sai por {preco} "
            "à vista no Pix."
        )
    if rec.acima is None and rec.abaixo is None:
        return (
            f"Eu indico o {_descricao(principal)}: {rec.motivo}. "
            f"Ele sai por {preco} à vista no Pix."
        )
    linhas = [
        f"Para os {formatar_orcamento(orcamento)} que você comentou, separei estas opções:",
        _topico(principal, rec.motivo),
    ]
    if rec.acima is not None:
        passa = rec.acima.item.preco_pix > orcamento
        extra = ", e passa um pouco do que você comentou" if passa else ""
        linhas.append(_topico(rec.acima.item, rec.acima.motivo, extra))
    if rec.abaixo is not None:
        linhas.append(_topico(rec.abaixo.item, rec.abaixo.motivo))
    return "\n".join(linhas)


def _conteudo(rec: Recomendacao, orcamento: Dinheiro) -> dict[str, Any]:
    conteudo: dict[str, Any] = {
        "status": "acima_do_orcamento" if rec.acima_do_orcamento else "ok",
        "principal": _item_para_ia(rec.principal, rec.motivo),
    }
    if rec.acima is not None:
        conteudo["acima"] = _alternativa_para_ia(rec.acima, rec.principal, orcamento, True)
    if rec.abaixo is not None:
        conteudo["abaixo"] = _alternativa_para_ia(rec.abaixo, rec.principal, orcamento, False)
    if rec.acima_do_orcamento:
        conteudo["aviso"] = _AVISO_ACIMA.format(orcamento=formatar_orcamento(orcamento))
    conteudo["orcamento_max"] = formatar_orcamento(orcamento)
    conteudo[FRASE_RESERVA] = _frase_reserva(rec, orcamento)
    tem_lista = rec.acima is not None or rec.abaixo is not None
    conteudo["instrucao"] = _INSTRUCAO if tem_lista else _INSTRUCAO_SO_PRINCIPAL
    return conteudo


def _oferecidos(itens: list[ItemEstoque]) -> tuple[dict[str, Any], ...]:
    """Os aparelhos da lista, na ordem em que a IA a escreve (posicao 1..n), para o estado: so a
    fala que escolhe um deles prova o aparelho (spec 069)."""
    return tuple(
        Oferecido(
            sku=i.sku,
            modelo=i.modelo.nome,
            capacidade_gb=int(i.capacidade),
            condicao=i.condicao,
            cor=i.cor,
            preco_pix=i.preco_pix.valor,
            posicao=n,
        ).para_dict()
        for n, i in enumerate(itens, 1)
    )


def _passo_da_recomendacao(rec: Recomendacao) -> Candidato:
    """Com a lista, o cliente escolhe; so com o principal, ele topa ou nao seguir com ele."""
    if rec.acima is None and rec.abaixo is None:
        return Candidato(Passo.SEGUIR_COM_RECOMENDACAO, "recomendacao")
    return Candidato(Passo.ESCOLHER_OPCAO, "recomendacao")


def _sugestao_de_entrada(
    itens: list[ItemEstoque],
    condicao: Condicao | None,
    marca: str | None,
    pediu_barato: bool,
) -> tuple[dict[str, Any], Candidato | None]:
    """Sem orcamento: opcoes com preco em vez de perguntar o orcamento de novo (spec 010).

    So a marca pedida; "mais em conta" so se o cliente falou de preco baixo (spec 024). O codigo
    escolhe e devolve os dados (e a frase de reserva); a IA escreve a lista."""
    escolhidos = sugestoes_de_entrada(itens, condicao, marca, pediu_barato)
    if not escolhidos:
        return _SEM_ESTOQUE, None
    abertura = (
        "Para começar, estas são as opções mais em conta que temos:"
        if pediu_barato
        else "Para começar, estas são algumas opções que temos:"
    )
    linhas = [abertura]
    linhas.extend(
        f"• {_descricao(i)} por {destacar(str(i.preco_pix))} à vista no Pix." for i in escolhidos
    )
    conteudo = {
        "status": "sugestao_de_entrada",
        "opcoes": [_item_para_ia(i, _MOTIVO_ENTRADA) for i in escolhidos],
        FRASE_RESERVA: "\n".join(linhas),
        "instrucao": _INSTRUCAO_ENTRADA_BARATO if pediu_barato else _INSTRUCAO_ENTRADA,
    }
    return conteudo, Candidato(Passo.ESCOLHER_OPCAO, "recomendacao")


def _marca_pedida(estado: EstadoAtendimento, ctx: ContextoFerramentas) -> str | MarcaAmbigua | None:
    """A marca que o cliente pediu: a da fala do turno ("um iPhone bom"), a do modelo da ficha ou a
    ultima que ele disse em qualquer mensagem (`estado.marca_pedida`, gravada pelo gancho
    `marca_pedida`: so a marca nao vira modelo na ficha e o turno do orcamento ou do uso nao a
    traz).

    `MarcaAmbigua`: ele citou duas marcas ("iPhone ou Samsung?") e o codigo nao escolhe."""
    if ctx.fala_do_cliente:
        achada = marca_desejada(ctx.fala_do_cliente)
        if achada is not None:
            return achada
    modelo = estado.ficha.interesse.modelo
    return estado.marca_pedida if modelo is None else modelo.marca


def _pediu_barato(ficha: Ficha, ctx: ContextoFerramentas) -> bool:
    """O cliente falou de preco baixo neste turno (ou no uso que contou, "algo barato")?"""
    return any(t and pede_barato(t) for t in (ctx.fala_do_cliente, ficha.uso))


def _sem_a_marca(marca: str) -> tuple[dict[str, Any], Candidato]:
    nome = _nome_da_marca(marca)
    conteudo = {
        "status": "sem_marca",
        "marca": marca,
        "marca_nome": nome,
        "instrucao": _INSTRUCAO_SEM_MARCA,
    }
    return conteudo, Candidato(Passo.MARCA, "recomendacao", {"sem_estoque_da_marca": nome})


def _nome_da_marca(marca: str) -> str:
    return "iPhone" if marca == "Apple" else marca


def _pedir_marca(ambigua: MarcaAmbigua) -> tuple[dict[str, Any], Candidato]:
    nomes = [_nome_da_marca(m) for m in ambigua.marcas]
    conteudo = {
        "status": "pedir_marca",
        "marcas": list(ambigua.marcas),
        "instrucao": _INSTRUCAO_PEDIR_MARCA,
    }
    return conteudo, Candidato(Passo.MARCA, "recomendacao", {"marcas": " ou ".join(nomes)})


async def _recomendar_aparelho(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    ficha = com_orcamento_e_uso(estado.ficha, entrada)
    # a condicao que o cliente citou ("iPhone seminovo") vale quando a IA nao manda a dela (062)
    condicao = _condicao_opcional(entrada) or ficha.interesse.condicao
    novo = replace(estado, ficha=ficha)
    orcamento = ficha.orcamento_max
    itens = await com_preco_a_vista(ctx, await itens_da_loja(ctx))
    marca = _marca_pedida(novo, ctx)
    if isinstance(marca, MarcaAmbigua):
        fatos, passo = _pedir_marca(marca)  # nao escolhe a primeira
        return _Saida(fatos, novo, passo)
    pediu_barato = _pediu_barato(ficha, ctx)
    if marca is not None and not da_marca([i for i in itens if i.disponivel], marca):
        fatos, passo = _sem_a_marca(marca)  # nao lista outra marca sem ele aceitar
        return _Saida(fatos, novo, passo)
    if orcamento is None:
        if AssuntoPergunta.ORCAMENTO.value in estado.perguntas_anteriores:
            # a IA perguntou o orcamento e o cliente nao deu valor: sugere em vez de repetir
            sugestao, passo_da_sugestao = _sugestao_de_entrada(itens, condicao, marca, pediu_barato)
            if "opcoes" in sugestao:
                por_sku = {i.sku: i for i in itens}
                opcoes = [por_sku[o["sku"]] for o in sugestao["opcoes"]]
                novo = replace(
                    novo,
                    oferecidos=_oferecidos(opcoes),
                    ultimo_mostrado=aparelho_mostrado(opcoes[0]),
                )
            return _Saida(sugestao, novo, passo_da_sugestao)
        return _Saida(
            {
                "status": "precisa_orcamento",
                "mensagem": (
                    "Ainda não sei o orçamento do cliente, então não indico nenhum aparelho "
                    "nem cito valores. Com a resposta dele, chame esta ferramenta de novo."
                ),
            },
            novo,
            Candidato(Passo.ORCAMENTO, "recomendacao"),
        )
    rec = recomendar(itens, orcamento, ficha.uso, condicao, marca, pediu_barato)
    if rec is None:
        return _Saida(_SEM_ESTOQUE, novo)
    lista = [rec.principal]
    lista.extend(a.item for a in (rec.acima, rec.abaixo) if a is not None)
    novo = replace(
        novo, oferecidos=_oferecidos(lista), ultimo_mostrado=aparelho_mostrado(rec.principal)
    )
    return _Saida(_conteudo(rec, orcamento), novo, _passo_da_recomendacao(rec))


# --- sugerir_upgrade ------------------------------------------------------------------------


def _quanto_a_mais(antes: dict[str, Any], depois: dict[str, Any]) -> tuple[str, str]:
    """(diferenca, novo valor) na MESMA forma de pagamento, com os numeros da proposta."""
    if "valor_a_vista" in antes:
        dif = Dinheiro.de(depois["valor_a_vista"]) - Dinheiro.de(antes["valor_a_vista"])
        return _sinal(dif, "no Pix"), depois["valor_a_vista"]
    parcelas = int(depois.get("parcelas") or 1)
    if parcelas > 1:
        dif = Dinheiro.de(depois["valor_parcela"]) - Dinheiro.de(antes["valor_parcela"])
        return _sinal(dif, f"por parcela em {parcelas}x"), depois["valor_parcela"]
    onde = "no débito" if str(depois.get("rotulo", "")).startswith("Débito") else "no cartão em 1x"
    dif = Dinheiro.de(depois["total_pago"]) - Dinheiro.de(antes["total_pago"])
    return _sinal(dif, onde), depois["total_pago"]


def _sinal(diferenca: Dinheiro, onde: str) -> str:
    return f"{'+' if not diferenca.negativo else ''}{diferenca} {onde}"


def _recusa(motivo: str) -> ErroFerramenta:
    return ErroFerramenta(f"Não ofereça upgrade agora: {motivo}")


async def _sugerir_upgrade(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    if estado.upgrade_oferecido:
        raise _recusa("o upgrade já foi oferecido nesta conversa (só uma vez). Siga com a ficha.")
    if estado.confirmacao is None or pendencias(estado.ficha):
        raise _recusa(
            "só depois que a ficha de confirmação foi mostrada ao cliente. Chame "
            "calcular_proposta primeiro."
        )
    if estado.pedido_confirmado or estado.acordo is not None or estado.handoff_solicitado:
        raise _recusa("o cliente já confirmou o pedido (ou a conversa já passou ao vendedor).")
    ficha = estado.ficha
    sku = ficha.interesse.sku_estoque_confirmado
    assert sku is not None  # sem pendencias, o item esta confirmado
    atual = await ctx.estoque.obter(ctx.loja_id, sku)
    if atual is None or not atual.disponivel:
        raise ErroFerramenta(
            "O item da ficha não está mais disponível. Consulte o estoque de novo e confirme "
            "outra opção com o cliente."
        )
    candidato = await _candidato(ctx, estado, atual)
    if candidato is None:
        return _Saida(_sem_upgrade(), estado)
    item = candidato.item
    hipotetica = ficha.com_interesse(
        modelo=item.modelo,
        capacidade=item.capacidade,
        cor=item.cor,
        sku_estoque_confirmado=item.sku,
    )
    try:
        antes = (await montar_proposta(ctx, estado))["forma_escolhida"]
        depois = (await montar_proposta(ctx, replace(estado, ficha=hipotetica)))["forma_escolhida"]
    except ErroFerramenta:
        return _Saida(_sem_upgrade(), estado)  # o candidato saiu do estoque: nao oferece
    diferenca, novo_valor = _quanto_a_mais(antes, depois)
    upgrade = {
        "sku": item.sku,
        "modelo": _nome_exibicao(item.modelo),
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor) if item.cor else item.cor,
        "condicao": item.condicao.value,
        **({"bateria_pct": item.bateria_pct} if item.condicao is Condicao.SEMINOVO else {}),
        "tipo": candidato.tipo,
        "motivo": candidato.motivo,
        "forma_de_pagamento": depois["rotulo"],
        "diferenca": diferenca,
        "novo_valor": novo_valor,
    }
    conteudo = {
        "status": "ok",
        "upgrade": upgrade,
        "mensagem": (
            "Ofereça o upgrade UMA vez: ligue o motivo ao que o cliente vai fazer com o "
            "aparelho e diga só a diferença (como veio). Se aceitar: confirmar_item com o sku "
            "do upgrade e calcular_proposta (nova ficha). Se recusar, siga com a ficha atual "
            "sem insistir."
        ),
    }
    return _Saida(
        conteudo,
        # o upgrade e o unico aparelho oferecido: o aceite ("quero esse") o escolhe (spec 069)
        replace(
            estado,
            upgrade_oferecido=True,
            oferecidos=_oferecidos([item]),
            ultimo_mostrado=aparelho_mostrado(item),
        ),
        Candidato(Passo.VER_UPGRADE, "upgrade"),
    )


async def _candidato(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, atual: ItemEstoque
) -> Upsell | None:
    """O degrau acima do item da ficha, com o valor a vista comparado ao orcamento."""
    todos = await itens_da_loja(ctx)
    por_sku = {i.sku: i for i in todos}
    mapeados = await com_preco_a_vista(ctx, todos)
    atual_av = (await com_preco_a_vista(ctx, [atual]))[0]
    achado = candidato_de_upgrade(mapeados, atual_av, estado.ficha.uso, estado.ficha.orcamento_max)
    if achado is None:
        return None
    return replace(achado, item=por_sku[achado.item.sku])


def _sem_upgrade() -> dict[str, Any]:
    return {
        "status": "ok",
        "upgrade": None,
        "mensagem": (
            "Não há uma opção melhor que caiba para este cliente. Siga com a ficha atual, sem "
            "falar de upgrade."
        ),
    }


_DEF_RECOMENDAR = DefinicaoFerramenta(
    nome="recomendar_aparelho",
    descricao=(
        "Indica o aparelho certo para o cliente que fala de orçamento ou de uso em vez de um "
        "modelo (ex.: 'um presente de até R$ 2.500, foto boa'). O sistema escolhe o aparelho "
        "que mais se aproxima do orçamento e mais duas opções (uma um pouco acima, até 15% além "
        "do orçamento, e uma mais em conta), com preço à vista no Pix e o motivo ligado ao uso. "
        "Devolve só dados (`principal`, `acima`, `abaixo`): você escreve a recomendação. "
        "O modelo não é pré-requisito. Registra o "
        "orçamento e o uso na ficha. Sem "
        "orçamento (nem na ficha) não indica nada (status precisa_orcamento); se o cliente já "
        "ignorou o assunto (não deu valor), devolve 3 opções do estoque (as mais em conta só se "
        "ele pediu algo barato), com preço, em `opcoes`. Só da "
        "marca que ele pediu; sem estoque dela (status sem_marca, com `marca_nome`) diga que a "
        "loja não tem e não cite outra marca. "
        "Valores só desta ferramenta."
    ),
    esquema_json=_objeto(
        {
            "orcamento_max": orcamento_esquema(),
            "uso": uso_esquema(),
            "condicao": _condicao_esquema(),
        }
    ),
    estrita=False,
)

_DEF_SUGERIR_UPGRADE = DefinicaoFerramenta(
    nome="sugerir_upgrade",
    descricao=(
        "Depois que a ficha de confirmação foi mostrada, e UMA vez por conversa, procura um "
        "degrau acima do aparelho escolhido (mais armazenamento ou o modelo logo acima) que caiba "
        "no orçamento. Devolve a diferença já calculada na mesma forma de pagamento (ex.: '+R$ "
        "32,10 por parcela em 10x'), ou upgrade=null se não há opção. Antes da ficha, ou de "
        "novo, é recusada. Se o cliente aceitar: confirmar_item com o sku e calcular_proposta."
    ),
    esquema_json=_objeto({}),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_RECOMENDAR, _recomendar_aparelho),
    Ferramenta(_DEF_SUGERIR_UPGRADE, _sugerir_upgrade),
]
