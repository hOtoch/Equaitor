"""Ferramentas `consultar_estoque` e `confirmar_item`."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from typing import Any

from app.application.agente.aceite import parece_aceite
from app.application.agente.contexto import (
    ContextoFerramentas,
    ErroFerramenta,
    RecusaDeNegocio,
)
from app.application.agente.estado import (
    EstadoAtendimento,
    chave_aparelho,
    pergunta_do_modelo,
    quer_a_que_nao_ha,
)
from app.application.config.modelos import LojaNaoEncontrada
from app.application.llm import DefinicaoFerramenta
from app.domain.aceite_da_pergunta import (
    CapacidadePerguntada,
    recusou_a_capacidade,
)
from app.domain.catalogo import (
    chave_cor,
    equivalentes,
    inferir_marca,
    normalizar_cor,
)
from app.domain.cores import cor_ao_cliente, familia_da_cor
from app.domain.escolha import cita_modelo
from app.domain.estoque import (
    BateriaDaCor,
    Condicao,
    ItemEstoque,
    ModeloForaDoEstoque,
    ModeloResolvido,
    baterias_por_cor,
    filtrar,
    resolver_modelo,
)
from app.domain.pagamento import PixDinheiro, calcular_pagamento
from app.domain.preco_aparelho import capacidade_pelo_uso, deve_perguntar_uso, opcao_padrao
from app.domain.preferencia import CampoPreferencia, resolver_sem_preferencia, sem_preferencia_em
from app.domain.proximo_passo import (
    Candidato,
    Passo,
    detalhe_da_capacidade,
    texto_de_fora,
)
from app.domain.recomendacao import formatar_orcamento, teto_da_busca, usos_de
from app.domain.repeticao import escolheu_condicao
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _bool,
    _bool_opcional,
    _capacidade_opcional,
    _condicao_esquema,
    _condicao_opcional,
    _int_opcional,
    _modelo_da_loja,
    _modelos_em_estoque,
    _nome_exibicao,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)
from .interesse import (
    _aplicar_interesse,
    _campos_da_entrada,
    faltas_da_ficha,
    preferencias_do_turno,
    sem_preferencia_esquema,
)
from .preco import _config_preco
from .prova_escolha import (
    MENSAGEM_ITEM_NAO_ESCOLHIDO,
    ROTULO_CAPACIDADE,
    ROTULO_CONDICAO,
    ROTULO_COR,
    capacidade_respondida,
    instrucao_nao_registrado,
    provar_interesse,
    provar_item,
)


async def itens_da_loja(ctx: ContextoFerramentas) -> list[ItemEstoque]:
    """Todo o estoque disponivel, da fonte viva (um `buscar` por modelo que a loja trabalha)."""
    modelos = await _modelos_em_estoque(ctx)
    listas = await asyncio.gather(*(ctx.estoque.buscar(ctx.loja_id, m) for m in modelos))
    por_sku = {i.sku: i for lista in listas for i in lista}
    return list(por_sku.values())


async def com_preco_a_vista(
    ctx: ContextoFerramentas, itens: list[ItemEstoque]
) -> list[ItemEstoque]:
    """Os mesmos itens com `preco_pix` = o valor a vista que o cliente paga (a regra da #105).

    E o valor que se compara com o orcamento do cliente; os itens de entrada nao sao alterados.
    """
    if not itens:
        return []
    config = await _config_preco(ctx)
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    return [
        replace(
            i,
            preco_pix=calcular_pagamento(
                i.preco_pix, zero, zero, PixDinheiro(), config.regras, taxas
            ).total_pago,
        )
        for i in itens
    ]


async def dentro_do_orcamento(
    ctx: ContextoFerramentas, itens: list[ItemEstoque], orcamento: Dinheiro
) -> list[ItemEstoque]:
    """So os itens cujo valor a vista cabe no orcamento do cliente com a folga da opcao "um pouco
    acima" (`teto_da_busca`, 15%): o que a recomendacao oferece a busca tambem acha. Ordem mantida.
    """
    teto = teto_da_busca(orcamento)
    a_vista = await com_preco_a_vista(ctx, itens)
    return [i for i, av in zip(itens, a_vista, strict=True) if av.preco_pix <= teto]


async def filtrar_pelo_pedido(
    ctx: ContextoFerramentas, itens: list[ItemEstoque], estado: EstadoAtendimento
) -> tuple[list[ItemEstoque], list[ItemEstoque]]:
    """(sem as cores que o cliente recusou, desses os que cabem no orcamento dele)."""
    sem_recusada = [i for i in itens if not _recusada(i, estado.cores_recusadas)]
    orcamento = estado.ficha.orcamento_max
    if orcamento is None or not sem_recusada:
        return sem_recusada, sem_recusada
    return sem_recusada, await dentro_do_orcamento(ctx, sem_recusada, orcamento)


def ficou_de_fora(
    da_loja: list[ItemEstoque], sem_recusada: list[ItemEstoque], dentro: list[ItemEstoque]
) -> tuple[tuple[int, str], ...]:
    """As capacidades de um modelo que a loja tem e os filtros tiraram (spec 078), com o motivo:
    "cor_recusada:<cores>" ou "orcamento". Pelos dois motivos, vale o da cor, que e verdade."""
    sobraram = {int(i.capacidade) for i in dentro}
    na_cor_aceita = {int(i.capacidade) for i in sem_recusada}
    fora: list[tuple[int, str]] = []
    for gb in sorted({int(i.capacidade) for i in da_loja} - sobraram):
        if gb in na_cor_aceita:
            fora.append((gb, "orcamento"))
            continue
        cores = dict.fromkeys(
            cor_ao_cliente(i.cor or "") for i in da_loja if int(i.capacidade) == gb
        )
        fora.append((gb, f"cor_recusada:{_e(list(cores))}"))
    return tuple(fora)


ORIGEM_DA_RECUSA = "recusa_da_capacidade"
"""A origem do candidato do turno em que o cliente recusa a capacidade: a pergunta e cobrada."""


def _nome_do_oferecido(nome: str) -> str:
    """O parecido guardado (nome do catalogo) como o cliente le, com a marca."""
    marca = inferir_marca(nome)
    return _nome_exibicao(ModeloAparelho.de(nome, marca)) if marca else nome


def passo_do_parecido(pedido: str, modelo: str, capacidade_gb: int) -> Candidato:
    """Oferecer o aparelho parecido que tem a capacidade que o cliente quer (spec 078)."""
    detalhe = {
        "modelo": _nome_do_oferecido(modelo),
        "capacidade": str(Capacidade(capacidade_gb)),
        "pedido": pedido,
    }
    return Candidato(Passo.OFERECER_EQUIVALENTE, ORIGEM_DA_RECUSA, detalhe)


def fatos_do_parecido(p: CapacidadePerguntada, modelo: str) -> str:
    """O que a IA le junto com a oferta do parecido: sem preco, e sem dizer que a loja nao tem o
    que so ficou de fora."""
    assert p.pedida_gb is not None
    capacidade = Capacidade(p.pedida_gb)
    modelo = _nome_do_oferecido(modelo)
    fora = ""
    if p.fora:
        fora = f" Do {p.modelo}, {texto_de_fora(p.fora)}: a loja tem, diga isso sem o preço."
    return (
        f"O cliente não quer a de {Capacidade(p.capacidade_gb)} do {p.modelo}: ofereça o {modelo} "
        f"de {capacidade}, o aparelho parecido com essa capacidade. Não fale de preço agora; se "
        f"ele topar, chame consultar_estoque com o {modelo}.{fora}"
    )


_ACIMA_DO_ORCAMENTO = (
    "Nada do que o cliente pediu cabe no orçamento que ele informou ({orcamento}). Não cite "
    "valores nem ofereça esse aparelho: diga com honestidade que passa do que ele comentou; o "
    "que cabe vem de recomendar_aparelho. Se o cliente disser que pode passar do "
    "orçamento, registre o novo teto (ou 'sem limite') com registrar_interesse e consulte de novo."
)


def _acima_do_orcamento(orcamento: Dinheiro) -> dict[str, Any]:
    return {
        "status": "ok",
        "total_opcoes": 0,
        "confirmado": False,
        "acima_do_orcamento": True,
        "mensagem": "Nenhuma opção deste pedido cabe no orçamento do cliente.",
        "instrucao": _ACIMA_DO_ORCAMENTO.format(orcamento=formatar_orcamento(orcamento)),
    }


_MAX_OPCOES = 3
"""Opcoes (sku) e capacidades por resposta; o resto vira `outras_opcoes` e `outras_capacidades`.
Cores nao tem limite: vao todas em `cores` (spec 023)."""

_COMO_LISTAR = (
    "Com duas opções, diga as duas juntas, em frase corrida, como o vendedor fala; com três ou "
    "mais, escreva a lista em tópicos, uma por linha. A pergunta da etapa vem no fim, a do "
    "objetivo do turno."
)
_INSTRUCAO_ATE_3 = (
    "Regra desta resposta (vale mais que qualquer orientação de listar todas): apresente no "
    "máximo 3 opções, as listadas. Se houver `outras_opcoes` ou `outras_capacidades` (quantas "
    "ficaram de fora), diga ao cliente que existem mais, sem listar mais nada e sem esconder que "
    f"existem. {_COMO_LISTAR}"
)
_INSTRUCAO_CORES = (
    "`cores` traz todas as cores da capacidade: use todas, não corte a lista e não invente cor "
    "que não esteja nela; a cor que aparece em mais de uma condição entra uma vez só. Se vier "
    "`nao_tem`, diga que não tem essa(s) cor(es) nessa versão e então diga as que existem. Se "
    "vier `condicao_unica: seminovo`, diga antes que dessa capacidade só tem o seminovo. "
    + _COMO_LISTAR
)
_BATERIA_POR_COR_NAS_CORES = (
    " O cliente pediu a bateria: com `baterias_por_cor`, ponha a bateria de cada cor na linha dela "
    "(uma linha por cor, mesmo com duas cores); cor sem percentual (lista vazia) é bateria "
    "confirmada pelo vendedor na loja."
)
_BATERIA_POR_COR_NAS_CONDICOES = (
    " O cliente pediu a bateria: depois da frase, uma linha por cor com a bateria dos seminovos "
    "(`baterias_por_cor`); cor sem percentual (lista vazia) é bateria confirmada pelo vendedor na "
    "loja."
)

_COR_A_CONFIRMAR = (
    "A cor deste aparelho não veio do cadastro: diga ao cliente que a cor é a confirmar com o "
    'vendedor ("cor a confirmar com o vendedor"); não cite cor nem invente.'
)
_INSTRUCAO_USO = (
    "Antes das capacidades falta saber para que o cliente vai usar o aparelho: não liste as "
    "capacidades nem detalhes do aparelho agora, elas vêm na consulta seguinte. Quando ele "
    "responder, registre o uso em registrar_interesse (uso) e chame consultar_estoque de novo "
    "para listar as capacidades; se ele pular o assunto, siga sem voltar a ele."
)
_INSTRUCAO_CONDICOES = (
    "`condicoes` traz o que há na capacidade (novo e seminovo): diga em frase corrida, com o "
    "modelo, a capacidade e, se vier `cor_unica`, a cor. Não acrescente detalhe do aparelho: a "
    "próxima etapa vem depois da escolha. A pergunta da etapa vem no fim, a do objetivo do turno."
)


def _condicao_do_rotulo(condicao: Condicao, bateria_pct: int | None, bateria: bool) -> str:
    if bateria and condicao is Condicao.SEMINOVO and bateria_pct is not None:
        return f"{condicao.value}, bateria {bateria_pct}%"
    return condicao.value


def _rotulo(item: ItemEstoque, bateria: bool = False) -> str:
    """O nome completo da opção para a lista: '<modelo> <capacidade> <cor> (<condição>[, bateria
    N%])', com a cor em português; sem cor informada, sem a cor. A bateria só entra com
    `bateria` (seminovo escolhido, bateria pedida ou mínima: spec 037)."""
    cor = f" {cor_ao_cliente(item.cor or '')}" if _informada(item) else ""
    condicao = _condicao_do_rotulo(item.condicao, item.bateria_pct, bateria)
    return f"{_nome_exibicao(item.modelo)} {item.capacidade}{cor} ({condicao})"


def rotulo_do_aparelho(
    modelo: str, capacidade_gb: int | None, cor: str | None, condicao: Condicao | None = None
) -> str:
    """`iPhone 16 128GB Preto`, com " (seminovo)" quando for: o aparelho no aviso da visita."""
    partes = [modelo]
    if capacidade_gb is not None:
        partes.append(f"{capacidade_gb}GB")
    if cor:
        partes.append(cor)
    if condicao is Condicao.SEMINOVO:
        partes.append("(seminovo)")
    return " ".join(partes)


def aparelho_mostrado(item: ItemEstoque) -> dict[str, Any]:
    """O `estado.ultimo_mostrado` do item: o registro do que o cliente viu, nunca uma escolha."""
    cor = item.cor if _informada(item) else None
    rotulo = rotulo_do_aparelho(item.modelo.nome, int(item.capacidade), cor, item.condicao)
    return {"rotulo": rotulo, "sku": item.sku}


def _opcao(item: ItemEstoque, bateria: bool = True) -> dict[str, Any]:
    """Item para o LLM: sem preco, de proposito. `bateria`: mostra a bateria do seminovo (so
    depois de o cliente escolher o seminovo ou pedir a bateria, spec 037)."""
    opcao: dict[str, Any] = {
        "sku": item.sku,
        "modelo": item.modelo.nome,
        "capacidade": str(item.capacidade),
        "cor": cor_ao_cliente(item.cor or "") if _informada(item) else None,
        "condicao": item.condicao.value,
        "rotulo": _rotulo(item, bateria),
    }
    if not _informada(item):
        opcao["cor_a_confirmar"] = True
    if bateria and item.condicao is Condicao.SEMINOVO:
        # sem o dado, `null` explicito: o LLM nao pode inventar nem travar procurando
        opcao["bateria_pct"] = item.bateria_pct
        opcao["bateria_informada"] = item.bateria_pct is not None
    if item.desatualizado:
        opcao["dados_desatualizados"] = True
    return opcao


_INSTRUCAO_SEM_BATERIA = (
    "O vendedor confirma a saúde da bateria deste seminovo na loja: diga isso ao cliente; não "
    "invente percentual."
)


_INSTRUCAO_SEM_BATERIA_POR_COR = (
    "O vendedor confirma na loja a saúde da bateria destes seminovos (nenhuma cor traz o dado no "
    "cadastro): diga ao cliente; não invente percentual."
)


def _nenhuma_com_o_dado(baterias: tuple[BateriaDaCor, ...]) -> bool:
    return bool(baterias) and not any(b.baterias for b in baterias)


def _sem_bateria(item: ItemEstoque) -> bool:
    return item.condicao is Condicao.SEMINOVO and item.bateria_pct is None


def _filtrar_bateria_minima(
    itens: list[ItemEstoque], minima: int, avisados: frozenset[str] = frozenset()
) -> tuple[list[ItemEstoque], str | None, list[str]]:
    """Seminovos com bateria conhecida >= minima (novos ficam; sem dado nao entram no filtro).

    Sem nenhum que atenda devolve o de maior bateria conhecida; sem nenhuma bateria conhecida
    nao filtra (a resposta nunca fica vazia por falta do dado). Devolve tambem o aviso e os skus
    sem dado que ele cita: o aviso so fala dos que ainda nao foram avisados (`avisados`).
    """
    seminovos = [i for i in itens if i.condicao is Condicao.SEMINOVO]
    if not seminovos:
        return itens, None, []
    sem_dado = [i for i in seminovos if _sem_bateria(i) and i.sku not in avisados]
    conhecidos = [i for i in seminovos if i.bateria_pct is not None]
    avisos: list[str] = []
    if sem_dado:
        n = len(sem_dado)
        plural = "seminovos" if n > 1 else "seminovo"
        avisos.append(f"Há {n} {plural} cuja saúde da bateria o vendedor confirma na loja.")
    citados = [i.sku for i in sem_dado]
    if not conhecidos:
        return itens, " ".join(avisos), citados
    atendem = [i for i in conhecidos if (i.bateria_pct or 0) >= minima]
    if atendem:
        mantidos = atendem
    else:
        melhor = max(conhecidos, key=lambda i: i.bateria_pct or 0)
        mantidos = [melhor]
        avisos.insert(
            0,
            f"Não há seminovo com bateria de {minima}% ou mais; o melhor disponível tem "
            f"{melhor.bateria_pct}%. Ofereça uma alternativa (esse seminovo, o novo ou o vendedor "
            "confirmar na loja) e siga a conversa.",
        )
    escolhidos = {i.sku for i in mantidos}
    resultado = [i for i in itens if i.condicao is not Condicao.SEMINOVO or i.sku in escolhidos]
    return resultado, " ".join(avisos), citados


def _ordem_condicao(condicao: Condicao) -> int:
    return 0 if condicao is Condicao.NOVO else 1


def _resumo_capacidades(itens: list[ItemEstoque]) -> list[dict[str, Any]]:
    """Todas as capacidades em ordem crescente, com condicoes e unidades. Sem preco."""
    por_cap: dict[Capacidade, dict[Condicao, int]] = {}
    for i in itens:
        unidades = por_cap.setdefault(i.capacidade, {})
        unidades[i.condicao] = unidades.get(i.condicao, 0) + i.quantidade
    return [
        {
            "capacidade": str(cap),
            "condicoes": [
                {"condicao": c.value, "unidades": n}
                for c, n in sorted(por_cap[cap].items(), key=lambda par: _ordem_condicao(par[0]))
            ],
        }
        for cap in sorted(por_cap)
    ]


def _e(frases: list[str]) -> str:
    """'a', 'a e b', 'a, b e c'."""
    return frases[0] if len(frases) == 1 else ", ".join(frases[:-1]) + " e " + frases[-1]


def _resumo_cores(itens: list[ItemEstoque]) -> list[dict[str, Any]]:
    """Cores (por condicao), das com mais unidades para as com menos. Sem preco nem sku."""
    por_cor: dict[tuple[str, Condicao], list[ItemEstoque]] = {}
    for i in itens:
        if not _informada(i):
            continue  # cor que o ERP nao informou nao e opcao para o cliente
        por_cor.setdefault((_chave_cor(i), i.condicao), []).append(i)
    somadas = [
        (cond, cor_ao_cliente(_cor_exibida(grupo)), sum(i.quantidade for i in grupo))
        for (_, cond), grupo in por_cor.items()
    ]
    ordenadas = sorted(somadas, key=lambda s: -s[2])  # estavel: empate = ordem do estoque
    return [{"cor": cor, "condicao": cond.value, "unidades": n} for cond, cor, n in ordenadas]


def _informada(item: ItemEstoque) -> bool:
    """O ERP informou a cor (vazio e "não informada" nao contam)."""
    return bool(item.cor) and normalizar_cor(item.cor or "", item.modelo).informada


def _cor_exibida(itens: list[ItemEstoque]) -> str:
    """O nome da cor que o cliente le: o canonico se algum item ja o traz ('Desert Titanium' junto
    de 'Desert'), senao a cor como a loja a escreve."""
    for i in itens:
        if i.cor and normalizar_cor(i.cor, i.modelo).nome == " ".join(i.cor.split()):
            return " ".join(i.cor.split())
    return itens[0].cor or ""


def _chave_cor(item: ItemEstoque) -> str:
    """Mesma cor para o cliente: ignora idioma, caixa e erro de digitacao ('Preto' = 'Black').

    Toda cor nao informada tem a mesma chave vazia (e a mesma "opcao": nenhuma).
    """
    if not _informada(item):
        return ""
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _por_cor(
    itens: list[ItemEstoque], cores: list[str], modelo: ModeloAparelho
) -> list[ItemEstoque]:
    """So as unidades de alguma das cores pedidas; sem cor pedida, todas."""
    if not cores:
        return itens
    alvos = {chave_cor(c, modelo) for c in cores}
    return [i for i in itens if i.cor is not None and _chave_cor(i) in alvos]


def _recusada(item: ItemEstoque, recusadas: tuple[str, ...]) -> bool:
    """A cor da unidade e de uma familia que o cliente recusou ("nada de preto")."""
    return _informada(item) and familia_da_cor(item.cor or "") in recusadas


def _cores_da_entrada(entrada: dict[str, Any], modelo: ModeloAparelho) -> list[str]:
    """As cores que o cliente pediu: `cor` e `cores` juntas, sem repetir a mesma cor."""
    valor = entrada.get("cores")
    if valor is None:
        extras: list[Any] = []
    elif isinstance(valor, str):
        extras = [valor]
    elif isinstance(valor, list):
        extras = valor
    else:
        raise ErroFerramenta("O campo 'cores' deve ser uma lista de cores (ex.: ['rosa', 'azul']).")
    if not all(isinstance(c, str) for c in extras):
        raise ErroFerramenta("O campo 'cores' deve ser uma lista de textos, ex.: ['rosa', 'azul'].")
    unica = _texto_opcional(entrada, "cor")
    pedidas: dict[str, str] = {}
    for c in [*([unica] if unica else []), *extras]:
        texto = c.strip()
        if texto:
            pedidas.setdefault(chave_cor(texto, modelo) or texto.lower(), texto)
    return list(pedidas.values())


_SO_COR_RECUSADA = (
    "Neste modelo só tem {cores}, {cor_que} o cliente disse que não quer. Não trate {essa} "
    "como se fosse a escolha dele: diga que nesse modelo só tem {essa}. Se ele preferir outro "
    "modelo, chame consultar_estoque com o modelo que ele escolher."
)


def _so_cor_recusada(removidos: list[ItemEstoque], estado: EstadoAtendimento) -> _Saida:
    nomes = list(dict.fromkeys(cor_ao_cliente(i.cor or "") for i in removidos))
    uma = len(nomes) == 1
    conteudo = {
        "status": "ok",
        "total_opcoes": 0,
        "confirmado": False,
        "so_cor_recusada": True,
        "mensagem": "Só há unidades da cor que o cliente recusou.",
        "instrucao": _SO_COR_RECUSADA.format(
            cores=_e(nomes),
            cor_que="cor que" if uma else "cores que",
            essa="essa cor" if uma else "essas cores",
        ),
    }
    passo = Candidato(Passo.ACEITA_COR, "estoque", {"cor": _e(nomes)})
    return _Saida(conteudo, replace(estado, estoque_consultado=True), passo)


def _ordem_opcoes(itens: list[ItemEstoque]) -> list[ItemEstoque]:
    """Novos primeiro; seminovos da maior bateria para a menor (sem dado por ultimo)."""
    return sorted(
        itens,
        key=lambda i: (
            _ordem_condicao(i.condicao),
            -(i.bateria_pct if i.bateria_pct is not None else -1),
        ),
    )


def _outra_opcao(item: ItemEstoque, bateria: bool = True) -> dict[str, Any]:
    """Uma opcao que ficou de fora da lista (so fatos): a condicao e, do seminovo com a bateria
    a mostrar, a bateria (`None` = o vendedor confirma na loja)."""
    outra: dict[str, Any] = {"condicao": item.condicao.value}
    if bateria and item.condicao is Condicao.SEMINOVO:
        outra["bateria_pct"] = item.bateria_pct
    return outra


def _assumida(campo: CampoPreferencia, item: ItemEstoque, motivo: str) -> dict[str, Any]:
    """O que o codigo escolheu pelo cliente (spec 037 e 066), so como dado: o campo, a escolha,
    na condicao a outra (que ele pode pedir) e o `motivo` (`"uso"`: deduzida do uso dele;
    `"sem_preferencia"`: o "tanto faz" ou a etapa ignorada)."""
    if campo is CampoPreferencia.CONDICAO:
        outra = Condicao.SEMINOVO if item.condicao is Condicao.NOVO else Condicao.NOVO
        return {
            "campo": "condicao",
            "escolhida": item.condicao.value,
            "outra": outra.value,
            "motivo": motivo,
        }
    if campo is CampoPreferencia.CAPACIDADE:
        return {"campo": "capacidade", "escolhida": str(item.capacidade), "motivo": motivo}
    if campo is CampoPreferencia.COR:
        return {"campo": "cor", "escolhida": cor_ao_cliente(item.cor or ""), "motivo": motivo}
    raise ValueError(f"assumida nao se aplica ao campo {campo.value}")


def _aviso_de_fora(fora: str) -> str:
    return (
        f"A loja também tem o que ficou de fora ({fora}): cite sem preço e não diga que não tem. "
    )


def _com_o_que_ficou_de_fora(
    etapa: dict[str, Any], fora: tuple[tuple[int, str], ...]
) -> dict[str, Any]:
    """Cores ou condicoes da unica capacidade que sobrou, quando ele nao disse qual queria: a outra
    vai junto, com o motivo (spec 078). A opcao unica (spec 059) fica como esta."""
    if etapa.get("etapa") not in ("cores", "condicoes"):
        return etapa
    texto = texto_de_fora(fora)
    mensagem = f"{_aviso_de_fora(texto)}{etapa.get('mensagem', '')}"
    return {**etapa, "fora_da_oferta": texto, "mensagem": mensagem}


def _etapa_capacidades(
    itens: list[ItemEstoque], aviso: str = "", fora: tuple[tuple[int, str], ...] = ()
) -> dict[str, Any]:
    """As capacidades do modelo (ate 3, ordem crescente): so fatos; quem pergunta e o objetivo.
    `fora`: o que a loja tem e os filtros tiraram (spec 078), sem preco."""
    todas = _resumo_capacidades(itens)
    resto = len(todas) - _MAX_OPCOES
    quais = "as capacidades do modelo"
    de_fora: dict[str, Any] = {}
    if fora:
        quais = "as capacidades que atendem ao pedido dele"
        de_fora = {"fora_da_oferta": texto_de_fora(fora)}
        aviso += _aviso_de_fora(de_fora["fora_da_oferta"])
    return {
        "etapa": "capacidades",
        "capacidades": todas[:_MAX_OPCOES],
        **({"outras_capacidades": resto} if resto > 0 else {}),
        **de_fora,
        "mensagem": (
            f"{aviso}Estas são {quais}; não escolha por ele. Depois chame "
            "consultar_estoque com a capacidade escolhida."
        ),
    }


def _etapa_uso() -> dict[str, Any]:
    """Ritmo consultivo (spec 050): antes das capacidades, o uso, tratado uma vez."""
    return {"etapa": "uso", "mensagem": _INSTRUCAO_USO}


def _etapa_cores(
    itens: list[ItemEstoque],
    capacidade: Capacidade,
    aviso: str = "",
    unica: bool = False,
    nao_tem: list[str] | None = None,
    condicao_unica: Condicao | None = None,
    baterias: tuple[BateriaDaCor, ...] = (),
) -> dict[str, Any]:
    """Todas as cores da capacidade, so como dado (`cores`: cor, condicao e unidades; a IA monta a
    frase ou a lista, spec 065). `nao_tem`: a(s) cor(es) que o cliente pediu e nao existe(m).
    `condicao_unica`: so ha uma condicao e o cliente nao a disse. A bateria por cor e
    `baterias_por_cor`, acrescentada pela consulta quando o cliente a pediu (spec 050)."""
    ja_dito = "Esta é a única capacidade do modelo; avise o cliente. " if unica else ""
    todas = _resumo_cores(itens)
    if not todas:
        # so ha unidade sem cor informada: nao ha cor para oferecer
        return {
            "etapa": "cores",
            "capacidade": str(capacidade),
            "cores": [],
            "cor_a_confirmar": True,
            "instrucao_cor": _COR_A_CONFIRMAR,
            "mensagem": (
                f"{aviso}{ja_dito}Não há cor para listar da capacidade {capacidade}: siga a "
                "instrucao_cor e o atendimento."
            ),
        }
    etapa: dict[str, Any] = {
        "etapa": "cores",
        "modelo": _nome_exibicao(itens[0].modelo),
        "capacidade": str(capacidade),
        "cores": todas,
        "mensagem": (
            f"{aviso}{ja_dito}Estas são todas as cores da capacidade {capacidade}. "
            "Depois que ele escolher, chame consultar_estoque de novo com a capacidade e a cor "
            "escolhidas."
        ),
    }
    if nao_tem:
        etapa["nao_tem"] = list(nao_tem)
    if condicao_unica is not None:
        etapa["condicao_unica"] = condicao_unica.value
    return etapa


def _cor_unica(itens: list[ItemEstoque]) -> str | None:
    """A cor (em portugues) quando os itens tem uma cor informada so; senao None."""
    informadas = [i for i in itens if _informada(i)]
    if not informadas or len({_chave_cor(i) for i in informadas}) != 1:
        return None
    return cor_ao_cliente(_cor_exibida(informadas))


def _etapa_condicoes(
    itens: list[ItemEstoque],
    capacidade: Capacidade,
    aviso: str = "",
) -> dict[str, Any]:
    """Novo e seminovo na capacidade escolhida (spec 037), so como dado: o modelo, a capacidade, as
    condicoes com as unidades e a cor, quando e uma so. Sem preco, sem escassez. A bateria por cor
    (se o cliente a pediu) e `baterias_por_cor`, acrescentada pela consulta (spec 050)."""
    unidades: dict[Condicao, int] = {}
    for i in itens:
        unidades[i.condicao] = unidades.get(i.condicao, 0) + i.quantidade
    etapa: dict[str, Any] = {
        "etapa": "condicoes",
        "modelo": _nome_exibicao(itens[0].modelo),
        "capacidade": str(capacidade),
        "condicoes": [
            {"condicao": c.value, "unidades": n}
            for c, n in sorted(unidades.items(), key=lambda par: _ordem_condicao(par[0]))
        ],
        "mensagem": (
            f"{aviso}Estas são as condições disponíveis. Depois que ele escolher, "
            "chame consultar_estoque de novo com a capacidade e a condição escolhidas."
        ),
    }
    if (cor := _cor_unica(itens)) is not None:
        etapa["cor_unica"] = cor
    return etapa


def _pergunta_da_capacidade(
    antes: CapacidadePerguntada | None,
    modelo: ModeloAparelho,
    disponiveis: list[ItemEstoque],
    pedida: Capacidade | None = None,
    *,
    perguntou: bool = False,
    fora: tuple[tuple[int, str], ...] = (),
) -> CapacidadePerguntada | None:
    """A pergunta guardada depois de uma consulta do `modelo` (spec 078). `perguntou`: a consulta
    devolve a etapa das capacidades; com uma so, ela e a nova pergunta (`pedida`: a que o cliente
    queria e nao ha; `fora`: o que os filtros tiraram), sem perder a recusa da mesma capacidade. A
    pergunta antiga do mesmo modelo cai quando a loja deixa de ter so ela."""
    capacidades = {int(i.capacidade) for i in filtrar(disponiveis, modelo)}
    do_modelo = antes is not None and pergunta_do_modelo(antes, modelo)
    if perguntou and len(capacidades) == 1:
        gb = next(iter(capacidades))
        pedida_gb = None if pedida is None or int(pedida) == gb else int(pedida)
        nova = CapacidadePerguntada(modelo.nome, gb, pedida_gb=pedida_gb, fora=fora)
        if antes is None or not do_modelo or antes.capacidade_gb != gb:
            return nova
        return replace(
            nova,
            pedida_gb=pedida_gb or antes.pedida_gb,
            recusada=antes.recusada,
            oferecido=antes.oferecido,
            ja_oferecidos=antes.ja_oferecidos,
            refazer=antes.refazer,
            outra_perguntada=antes.outra_perguntada,
            encerrada=antes.encerrada,
        )
    if antes is not None and do_modelo:
        return replace(antes, fora=fora) if capacidades == {antes.capacidade_gb} else None
    return antes


_PASSOS_DEPOIS_DA_CAPACIDADE = (Passo.CONDICAO, Passo.COR, Passo.ESCOLHER_OPCAO)


def _recusou_agora(estado: EstadoAtendimento, ctx: ContextoFerramentas) -> str | None:
    """O parecido a oferecer, quando a fala deste turno e a recusa da capacidade perguntada. Ja
    oferecido (a ultima resposta o cita) nao se oferece de novo."""
    p = estado.capacidade_perguntada
    fala = ctx.fala_do_cliente
    if p is None or not p.recusada or p.oferecido is None or p.pedida_gb is None or fala is None:
        return None
    if p.refazer:
        return p.oferecido  # a resposta da recusa nao saiu: a oferta e a deste turno
    if cita_modelo(estado.ultima_resposta_ia or "", p.oferecido):
        return None
    if recusou_a_capacidade(fala, estado.ultima_resposta_ia, p) is False:
        return None
    return p.oferecido


def _resposta_do_parecido(
    estado: EstadoAtendimento, p: CapacidadePerguntada, oferecido: str
) -> _Saida:
    """A consulta do modelo recusado, no turno da recusa: o mesmo passo do gancho, em vez de
    "serve?" outra vez. A ficha nao guarda a capacidade que o modelo nao tem."""
    assert p.pedida_gb is not None
    ficha = estado.ficha
    if quer_a_que_nao_ha(p, ficha.interesse):
        ficha = ficha.com_interesse(capacidade=None)
    conteudo = {
        "status": "ok",
        "total_opcoes": 0,
        "confirmado": False,
        "mensagem": f"Há o {_nome_do_oferecido(oferecido)} de {Capacidade(p.pedida_gb)}.",
        "instrucao": fatos_do_parecido(p, oferecido),
    }
    novo = replace(estado, ficha=ficha, estoque_consultado=True)
    return _Saida(conteudo, novo, passo_do_parecido(p.modelo, oferecido, p.pedida_gb))


async def _consultar_estoque(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """Estoque em etapas: capacidades, depois cores, depois as opcoes (sku) do que ele escolheu."""
    texto_modelo = _texto_obrigatorio(entrada, "modelo")
    resolucao = resolver_modelo(texto_modelo, await _modelos_em_estoque(ctx))
    if isinstance(resolucao, ModeloResolvido):
        modelo = resolucao.modelo
    elif isinstance(resolucao, ModeloForaDoEstoque):
        # a loja nao trabalha com esse modelo: diz que nao tem e oferece um equivalente
        pedido = ModeloAparelho.de(texto_modelo, inferir_marca(texto_modelo) or "Outra")
        sem_modelo = {"status": "ok", "total_opcoes": 0, "confirmado": False}
        fatos, oferta = await _nao_tem(pedido, texto_modelo, ctx, estado.ficha.interesse.modelo)
        sem_modelo.update(fatos)
        perguntada = _pergunta_da_capacidade(estado.capacidade_perguntada, pedido, [])
        novo = replace(estado, estoque_consultado=True, capacidade_perguntada=perguntada)
        return _Saida(sem_modelo, novo, oferta)
    else:
        modelo = await _modelo_da_loja(texto_modelo, ctx)  # ambiguo: levanta o erro com as opcoes
    # spec 078: sem a capacidade na chamada, vale a perguntada que o cliente aceitou
    capacidade = _capacidade_opcional(entrada) or capacidade_respondida(modelo, estado, ctx)
    capacidade_da_entrada = capacidade
    recusadas = estado.cores_recusadas
    # a cor recusada nao e pedida de novo pela IA: sai das cores que a busca vai procurar
    pedidas = [c for c in _cores_da_entrada(entrada, modelo) if familia_da_cor(c) not in recusadas]
    varias = len(pedidas) > 1
    cor = pedidas[0] if len(pedidas) == 1 else None
    cor_da_entrada = cor
    condicao = _condicao_opcional(entrada)
    condicao_da_entrada = condicao
    bateria_minima = _int_opcional(entrada, "bateria_minima")
    _bool_opcional(entrada, "todas_as_cores")  # aceito por compatibilidade, sem efeito (spec 023)
    ver_bateria = bool(_bool_opcional(entrada, "ver_bateria"))
    if bateria_minima is not None and not 0 <= bateria_minima <= 100:
        raise ErroFerramenta(
            "A bateria mínima deve estar entre 0 e 100 (%). Confirme com o cliente."
        )
    atual = estado.ficha.interesse
    cor_da_ficha = atual.cor if familia_da_cor(atual.cor or "") not in recusadas else None
    # a prova da escolha (spec 069): consultar nao e escolher, entao a busca segue os valores da IA;
    # a ficha e a confirmacao da opcao unica so valem o que o cliente disse ou escolheu
    provado = provar_interesse(
        modelo, capacidade_da_entrada, condicao_da_entrada, cor_da_entrada, estado, ctx
    )
    modelo_provado = provado.modelo is not None
    entrada_prefs, sem_prova_prefs = _tanto_faz_provado(entrada, ctx.fala_do_cliente)
    prefs = preferencias_do_turno(
        entrada_prefs, estado.ficha, ctx, modelo, capacidade, cor, bateria_minima
    )
    if atual.modelo == modelo:
        if CampoPreferencia.CAPACIDADE not in prefs:
            capacidade = capacidade or atual.capacidade
        if CampoPreferencia.COR not in prefs and not varias:
            cor = cor or cor_da_ficha
        condicao = condicao or atual.condicao
    capacidade_pedida = capacidade
    # spec 078: com a pergunta no ar, "so ha esta capacidade" nao e a escolha do cliente
    pergunta_no_ar = (
        estado.capacidade_perguntada is not None
        and pergunta_do_modelo(estado.capacidade_perguntada, modelo)
        and CampoPreferencia.CAPACIDADE not in prefs
    )
    if CampoPreferencia.BATERIA in prefs:
        bateria_minima = None

    todos = await ctx.estoque.buscar(ctx.loja_id, modelo)
    sem_recusada, dentro = await filtrar_pelo_pedido(ctx, todos, estado)
    removidos = [i for i in todos if _recusada(i, recusadas)]
    fora = ficou_de_fora(todos, sem_recusada, dentro)
    sobra_uma = len({i.capacidade for i in filtrar(dentro, modelo)}) == 1
    # spec 078: a pedida saiu pelos filtros e sobra uma: a consulta segue para ela, com o motivo
    pedida_saiu = (
        sobra_uma
        and capacidade is not None
        and int(capacidade) in {gb for gb, _ in fora}
        and CampoPreferencia.CAPACIDADE not in prefs
    )
    no_ar = estado.capacidade_perguntada
    if (
        (oferecido := _recusou_agora(estado, ctx)) is not None
        and no_ar is not None
        and pergunta_do_modelo(no_ar, modelo)
        and not any(int(i.capacidade) == no_ar.pedida_gb for i in filtrar(dentro, modelo))
    ):
        return _resposta_do_parecido(estado, no_ar, oferecido)
    orcamento = estado.ficha.orcamento_max
    if (
        not pedida_saiu
        and any(capacidade in (None, i.capacidade) for i in removidos)
        and not any(capacidade in (None, i.capacidade) for i in sem_recusada)
    ):
        # so ha unidades da cor recusada (no modelo ou na capacidade pedida)
        perguntada = _pergunta_da_capacidade(no_ar, modelo, sem_recusada, fora=fora)
        return _so_cor_recusada(removidos, replace(estado, capacidade_perguntada=perguntada))
    if not pedida_saiu and orcamento is not None and sem_recusada:
        # a busca filtra antes do LLM: nada alem do teto do cliente com a folga de 15%
        pedidos = [
            i for i in filtrar(sem_recusada, modelo, capacidade) if condicao in (None, i.condicao)
        ]
        if not dentro or (pedidos and not any(i in dentro for i in pedidos)):
            perguntada = _pergunta_da_capacidade(no_ar, modelo, dentro, fora=fora)
            novo = replace(estado, estoque_consultado=True, capacidade_perguntada=perguntada)
            return _Saida(_acima_do_orcamento(orcamento), novo)
    todos = dentro
    # so com uma capacidade sobrando ha o risco de a IA dizer que a loja "so tem" ela
    de_fora = fora if sobra_uma else ()
    if pedida_saiu:
        # a pedida nao esta no que sobra: nao filtra por ela, pela cor nem pela condicao
        capacidade, cor, condicao, pedidas, varias = None, None, None, [], False
    aviso_condicao = ""
    if condicao is not None and not any(
        i.condicao is condicao and (capacidade is None or i.capacidade == capacidade)
        for i in filtrar(todos, modelo)
    ):
        # o cliente quer novo/seminovo e nao ha: avisa e mostra o que existe
        da_cap = f" {capacidade}" if capacidade else ""
        aviso_condicao = f"Não há {condicao.value}{da_cap} deste modelo. "
        condicao, capacidade, cor = None, None, None
    itens = [
        i
        for i in _por_cor(
            filtrar(todos, modelo, capacidade), pedidas if varias else [cor] if cor else [], modelo
        )
        if condicao in (None, i.condicao)
    ]
    aviso_bateria: str | None = None
    avisados = frozenset(estado.bateria_avisada)
    citados_no_aviso: list[str] = []
    if bateria_minima is not None and itens:
        itens, aviso_bateria, citados_no_aviso = _filtrar_bateria_minima(
            itens, bateria_minima, avisados
        )

    resolvidos = prefs if itens else frozenset()
    assumidas: list[tuple[CampoPreferencia, ItemEstoque]] = []
    cap_pelo_uso: Capacidade | None = None
    if capacidade is None and CampoPreferencia.CAPACIDADE not in prefs:
        itens, capacidade, assumida_uso = _capacidade_do_uso(itens, estado)
        if assumida_uso is not None:
            assumidas.append((CampoPreferencia.CAPACIDADE, assumida_uso))
            cap_pelo_uso = capacidade
    if resolvidos:
        itens, das_preferencias = _resolver_preferencias(
            itens, resolvidos, estado, capacidade, condicao, cor, varias
        )
        assumidas.extend(das_preferencias)
    # a bateria so aparece depois de o seminovo ser o escolhido (ou o unico), ou se o cliente
    # a pediu (bateria_minima, "tanto faz" na bateria ou ver_bateria): spec 037
    bateria_pedida = (
        ver_bateria or bateria_minima is not None or CampoPreferencia.BATERIA in resolvidos
    )
    bateria = bateria_pedida or (
        bool(itens) and all(i.condicao is Condicao.SEMINOVO for i in itens)
    )
    condicao_dita = condicao is not None
    # a condicao so e gravada se o cliente a escolheu: "o seminovo tem quanto de bateria?" filtra
    # a consulta, mas nao e a escolha do seminovo (regressao de 2026-12-16)
    pergunta_da_bateria = (
        ver_bateria
        and condicao_da_entrada is not None
        and not escolheu_condicao(ctx.fala_do_cliente or "", condicao_da_entrada)
    )
    baterias_cor = baterias_por_cor(itens) if bateria_pedida else ()

    # so o que o cliente disse (ou escolheu) entra na ficha; o que a IA mandou sem prova fica fora
    gravar_capacidade = (
        None if capacidade_da_entrada is not None and provado.capacidade is None else capacidade
    )
    gravar_cor = None if cor_da_entrada is not None and provado.cor is None else cor
    gravar_condicao = (
        None if condicao_da_entrada is not None and provado.condicao is None else condicao
    )
    if modelo_provado:
        ficha, _ = _aplicar_interesse(
            estado.ficha,
            modelo,
            gravar_capacidade,
            gravar_cor,
            None if pergunta_da_bateria else gravar_condicao,
            prefs,
        )
    else:
        ficha = estado.ficha
    if aviso_condicao:
        # a condicao pedida nao existe: a consulta so mostra o que ha, nada do que o cliente
        # escolheu muda (caso de 2026-12-21: o "seminovo" apagou o 256GB preto confirmado). Com a
        # ficha ainda sem modelo, o que o cliente acabou de pedir entra (revisao 1 do PR 509)
        ficha = estado.ficha
        if modelo_provado and ficha.interesse.modelo is None:
            ficha = ficha.com_interesse(modelo=modelo)
    elif varias or (cor is None and ficha.interesse.cor != cor_da_ficha):
        # varias cores pedidas (ainda nao ha uma escolhida) ou cor da ficha que o cliente recusou
        ficha = ficha.com_interesse(cor=None)
    confirmado = ficha.interesse.sku_estoque_confirmado
    if not aviso_condicao and confirmado is not None and confirmado not in {i.sku for i in itens}:
        # no aviso da condicao a ficha e a de antes, e os itens sao de outro aparelho (EQ-551)
        ficha = ficha.com_interesse(sku_estoque_confirmado=None)

    etapa: dict[str, Any]
    passo: Candidato | None = None
    oferta_unica: ItemEstoque | None = None
    confirmou_aceite = False
    # a consulta traz algo a dizer ao cliente ("Não há...", a bateria pedida): a pergunta do uso
    # do consultivo fica para a consulta seguinte, para nao calar a resposta (revisao 2 do PR 487)
    tem_resposta = bool(aviso_condicao) or bateria_pedida or aviso_bateria is not None
    if not todos:
        etapa, passo = await _nao_tem(
            modelo, _nome_exibicao(modelo), ctx, estado.ficha.interesse.modelo
        )
    elif pedida_saiu:
        ficha = ficha.com_interesse(capacidade=None, cor=None, sku_estoque_confirmado=None)
        etapa = _etapa_capacidades(filtrar(todos, modelo), fora=de_fora)
        tem_resposta = True
    elif aviso_condicao:
        etapa = _etapa_capacidades(filtrar(todos, modelo), aviso_condicao, de_fora)
    elif capacidade is not None and not any(i.capacidade == capacidade for i in todos):
        # a capacidade pedida nao existe: diz quais existem e nao grava a escolha
        ficha = ficha.com_interesse(capacidade=None, cor=None, sku_estoque_confirmado=None)
        aviso = f"Não há {capacidade} disponível deste modelo. "
        etapa = _etapa_capacidades(todos, aviso, de_fora)
        tem_resposta = True
    elif not itens:
        # a capacidade existe, mas nao nessa cor
        tem_resposta = True
        ficha = ficha.com_interesse(cor=None, sku_estoque_confirmado=None)
        da_capacidade = [
            i
            for i in todos
            if capacidade in (None, i.capacidade) and condicao in (None, i.condicao)
        ]
        faltou = pedidas if pedidas else [str(cor)]
        if capacidade is not None:
            etapa = _etapa_cores(
                da_capacidade,
                capacidade,
                f"Não há a cor {_e(faltou)} nessa capacidade. ",
                nao_tem=faltou,
                baterias=baterias_cor,
            )
        else:
            etapa, unica = _etapa_apos_filtros(
                da_capacidade,
                None,
                aviso=f"Não há a cor {_e(faltou)} neste modelo. ",
                nao_tem=faltou,
                condicao_dita=condicao_dita,
                baterias=baterias_cor,
                ha_outra=bool(fora),
            )
            if unica is not None and not pergunta_no_ar:
                ficha = ficha.com_interesse(capacidade=unica)
    elif len(itens) == 1 or _novos_iguais(itens):
        i = itens[0]
        ja_aceita = estado.ficha.interesse.sku_estoque_confirmado == i.sku
        aceitou_oferta = not ja_aceita and _aceitou_a_oferta(i, estado, ctx)
        if (
            ja_aceita
            or aceitou_oferta
            or (
                modelo_provado
                and _disse_tudo(i, provado.capacidade, provado.condicao, provado.cor, prefs)
            )
        ):
            confirmou_aceite = ja_aceita or aceitou_oferta
            ficha = ficha.com_interesse(
                modelo=i.modelo,
                capacidade=i.capacidade,
                cor=i.cor if _informada(i) else None,
                sku_estoque_confirmado=i.sku,
            )
            etapa = {
                "sku_confirmado": i.sku,
                "mensagem": _ACEITOU_A_OFERTA
                if aceitou_oferta
                else (
                    "Só existe uma opção compatível, então o cliente já fica com ela: diga qual "
                    "é (a cor, se houver)."
                ),
            }
        else:
            # o cliente nao escolheu: a opcao e oferecida e so vira escolha no aceite
            # (confirmar_item). Caso real de 2026-12-17
            ficha = ficha.com_interesse(sku_estoque_confirmado=None)
            oferta_unica = i
            etapa = {
                "etapa": "opcao_unica",
                "mensagem": _mensagem_opcao_unica(i),
            }
    else:
        etapa, unica = _etapa_apos_filtros(
            itens,
            capacidade,
            condicao_dita=condicao_dita,
            baterias=baterias_cor,
            ha_outra=bool(fora),
        )
        if unica is not None and not pergunta_no_ar:
            ficha = ficha.com_interesse(capacidade=unica)

    if de_fora and capacidade_pedida is None:
        etapa = _com_o_que_ficou_de_fora(etapa, de_fora)
    if de_fora and etapa.get("etapa") == "capacidades":
        # o objetivo leva o motivo mesmo sem a pergunta guardada (modelo que ele nao disse)
        unica_gb = int(filtrar(todos, modelo)[0].capacidade)
        sem_guardar = CapacidadePerguntada(modelo.nome, unica_gb, fora=de_fora)
        passo = Candidato(Passo.CAPACIDADE, "estoque", detalhe_da_capacidade(sem_guardar))

    perguntada = estado.capacidade_perguntada
    if not modelo_provado and not confirmou_aceite:
        ficha = estado.ficha  # o cliente nao escolheu este modelo: a consulta nao muda a ficha
    else:
        perguntada = _pergunta_da_capacidade(
            perguntada,
            modelo,
            todos,
            capacidade_pedida,
            perguntou=etapa.get("etapa") == "capacidades",
            fora=fora,
        )
    if (
        todos
        and not tem_resposta
        and deve_perguntar_uso(ctx.ritmo, ficha.uso, estado.uso_perguntado)
    ):
        # ritmo consultivo: a primeira consulta (esta ou a do preco) pergunta o uso, uma vez so
        # (spec 050), mesmo que o cliente ja tenha dito capacidade, condicao ou cor: a escolha dita
        # fica na ficha e a qualificacao segue de onde estava na consulta seguinte
        ficha = ficha.com_interesse(sku_estoque_confirmado=None)
        return _Saida(
            {"status": "ok", "total_opcoes": len(itens), "confirmado": False, **_etapa_uso()},
            replace(
                estado,
                ficha=ficha,
                estoque_consultado=True,
                uso_perguntado=True,
                capacidade_perguntada=perguntada,
            ),
            # a pergunta do uso leva a justificativa ("Para te indicar a melhor opção, ...")
            Candidato(Passo.USO, "estoque", {"motivo": "preco"}),
        )
    uso_perguntado = estado.uso_perguntado

    conteudo: dict[str, Any] = {
        "status": "ok",
        "total_opcoes": len(itens),
        "confirmado": not aviso_condicao
        and (modelo_provado or confirmou_aceite)
        and ficha.interesse.sku_estoque_confirmado is not None,
        **etapa,
    }
    if "etapa" not in conteudo:
        conteudo.update(_opcoes_visiveis(itens, bateria))
    exibidos = _ordem_opcoes(itens)[:_MAX_OPCOES] if "opcoes" in conteudo else []
    if "sku_confirmado" in conteudo:
        exibidos = [i for i in itens if i.sku == conteudo["sku_confirmado"]]
        conteudo["opcao"] = _opcao(exibidos[0], bateria)
    if oferta_unica is not None:
        exibidos = [oferta_unica]
        conteudo["opcao"] = _opcao(oferta_unica, bateria)
    # o que o cliente passa a ver (confirmado ou oferecido), com ou sem prova do modelo: e o
    # aparelho de interesse da visita (spec 073)
    ultimo_mostrado = estado.ultimo_mostrado
    if "sku_confirmado" in conteudo or oferta_unica is not None:
        ultimo_mostrado = aparelho_mostrado(exibidos[0])
    if (
        "sku_confirmado" in conteudo
        or oferta_unica is not None
        or conteudo.get("etapa") == "opcoes"
    ):
        cor_unica = _cor_unica(itens)
        if cor_unica is not None:
            conteudo["cor_unica"] = cor_unica
    passo = passo or _passo_da_etapa(conteudo, oferta_unica)
    _instrucao_de_opcoes(conteudo)
    # a bateria dos seminovos que a lista (de cores ou de condicoes) nao detalha, so quando pedida
    listagem = conteudo.get("etapa") in ("cores", "condicoes")
    por_cor = bool(bateria_pedida and listagem and baterias_cor)
    if bateria_pedida and listagem:
        if por_cor:
            conteudo["baterias_por_cor"] = [
                {"cor": b.cor, "baterias": list(b.baterias)} for b in baterias_cor
            ]
        elif baterias := _baterias_dos_seminovos(itens):
            conteudo["baterias_seminovos"] = baterias  # sem cor informada: so a lista anonima
        exibidos = [i for i in itens if i.condicao is Condicao.SEMINOVO]
        if por_cor:
            conteudo["instrucao"] = conteudo.get("instrucao", "") + (
                _BATERIA_POR_COR_NAS_CORES
                if conteudo["etapa"] == "cores"
                else _BATERIA_POR_COR_NAS_CONDICOES
            )
            if _nenhuma_com_o_dado(baterias_cor):
                conteudo["bateria_confirmada_na_loja"] = True
    if assumidas:
        conteudo["assumida"] = [
            _assumida(
                c,
                i,
                "uso"
                if cap_pelo_uso is not None and c is CampoPreferencia.CAPACIDADE
                else "sem_preferencia",
            )
            for c, i in assumidas
        ]
    if any(not _informada(i) for i in exibidos):
        conteudo["cor_a_confirmar"] = True
        conteudo["instrucao_cor"] = _COR_A_CONFIRMAR
    # o aviso da bateria sem dado sai uma vez por aparelho (sku): quem ja foi avisado nao repete
    a_avisar = [i.sku for i in exibidos if bateria and _sem_bateria(i) and i.sku not in avisados]
    if por_cor and any(b.baterias for b in baterias_cor):
        a_avisar = []  # a linha da cor sem o dado ja diz que o vendedor confirma na loja
    if a_avisar:
        conteudo["instrucao_bateria"] = (
            _INSTRUCAO_SEM_BATERIA_POR_COR if por_cor else _INSTRUCAO_SEM_BATERIA
        )
    if aviso_bateria:
        conteudo["aviso_bateria"] = aviso_bateria
    novos_avisados = _sem_repetir(estado.bateria_avisada, [*a_avisar, *citados_no_aviso])
    if resolvidos and (instrucao := _instrucao_preferencia(resolvidos)):
        conteudo["instrucao_preferencia"] = instrucao
    sem_prova = list(dict.fromkeys([*provado.nao_registrado, *sem_prova_prefs]))
    if sem_prova and not confirmou_aceite:
        conteudo["nao_registrado"] = sem_prova
        conteudo["instrucao"] = " ".join(
            t for t in (conteudo.get("instrucao"), instrucao_nao_registrado(sem_prova)) if t
        )
    if confirmou_aceite or modelo_provado:
        oferta_guardada = (
            {"sku": oferta_unica.sku, "rodada": ctx.rodada} if oferta_unica is not None else None
        )
    else:
        oferta_guardada = estado.oferta_unica  # oferta de um modelo que ele nao escolheu: nao vale
    novo = replace(
        estado,
        ficha=ficha,
        estoque_consultado=True,
        bateria_avisada=novos_avisados,
        uso_perguntado=uso_perguntado,
        oferta_unica=oferta_guardada,
        ultimo_mostrado=ultimo_mostrado,
        capacidade_perguntada=perguntada,
    )
    return _Saida(conteudo, novo, _sem_pular_a_capacidade(passo, modelo, estado, novo, ctx))


def _sem_pular_a_capacidade(
    passo: Candidato | None,
    modelo: ModeloAparelho,
    antes: EstadoAtendimento,
    novo: EstadoAtendimento,
    ctx: ContextoFerramentas,
) -> Candidato | None:
    """Spec 078: a consulta nao pula a capacidade que o cliente ainda nao respondeu nem, no turno
    da recusa, troca a oferta do parecido por outra pergunta (tambem a consulta do proprio
    parecido)."""
    p = novo.capacidade_perguntada
    if p is None or passo is None:
        return passo
    depois = passo.passo in _PASSOS_DEPOIS_DA_CAPACIDADE
    if pergunta_do_modelo(p, modelo):
        # recusada, o "serve?" da opcao unica seria a mesma pergunta de novo
        if depois or (p.recusada and passo.passo is Passo.ACEITA_OPCAO_UNICA):
            unica_gb = str(Capacidade(p.capacidade_gb))
            return Candidato(Passo.CAPACIDADE, "estoque", {"capacidade_unica": unica_gb})
    elif depois and (oferecido := _recusou_agora(antes, ctx)) == modelo.nome:
        assert p.pedida_gb is not None
        return passo_do_parecido(p.modelo, oferecido, p.pedida_gb)
    return passo


_ROTULO_DO_CAMPO = {
    CampoPreferencia.COR: ROTULO_COR,
    CampoPreferencia.CAPACIDADE: ROTULO_CAPACIDADE,
    CampoPreferencia.CONDICAO: ROTULO_CONDICAO,
}


def _tanto_faz_provado(
    entrada: dict[str, Any], fala: str | None
) -> tuple[dict[str, Any], tuple[str, ...]]:
    """O "tanto faz" que a IA mandou so vale o que a fala mostra (spec 069): a lista dela e
    substituida pelos campos que o cliente deixou a criterio. Devolve a entrada ajustada e os
    rotulos do que ficou de fora. Sem fala (fora da conversa) nada muda."""
    pedidos = _campos_da_entrada(entrada)
    if fala is None or not pedidos:
        return entrada, ()
    provados = {c for c in pedidos if sem_preferencia_em(fala, c)}
    fora = tuple(
        _ROTULO_DO_CAMPO[c]
        for c in CampoPreferencia
        if c in pedidos - provados and c in _ROTULO_DO_CAMPO
    )
    return {**entrada, "sem_preferencia": sorted(c.value for c in provados) or None}, fora


_ACEITOU_A_OFERTA = (
    "O cliente aceitou a única opção que você ofereceu: ela já está separada para ele. Não "
    "ofereça de novo nem volte à capacidade ou à cor; siga o objetivo do turno."
)


def _aceitou_a_oferta(
    item: ItemEstoque, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> bool:
    """A fala do cliente e um aceite curto ("pode ser", "sim", "serve") da opcao unica que a IA
    ofereceu numa rodada ANTERIOR. A LLM pode ler o "pode ser" como "tanto faz" e consultar de
    novo em vez de chamar `confirmar_item`: o codigo confirma (caso real de 2026-12-19)."""
    oferta = estado.oferta_unica or {}
    return (
        oferta.get("sku") == item.sku
        and oferta.get("rodada") != ctx.rodada
        and parece_aceite(ctx.fala_do_cliente or "")
    )


def _disse_tudo(
    item: ItemEstoque,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,
    prefs: frozenset[CampoPreferencia],
) -> bool:
    """O cliente disse (na entrada da ferramenta) a capacidade, a condicao e, se o item tem cor
    informada, a cor, e todas batem com a unica opcao. "Tanto faz" tambem e dizer, e a condicao nao
    dita vale quando a opcao e nova (o esperado). So assim a opcao unica vira escolha sem ele
    aceitar (spec 059)."""
    capacidade_ok = CampoPreferencia.CAPACIDADE in prefs or capacidade == item.capacidade
    # o novo e o esperado: quem nao diz a condicao e tem so o novo a escolher nao precisa dizer
    condicao_ok = (
        CampoPreferencia.CONDICAO in prefs
        or condicao is item.condicao
        or (condicao is None and item.condicao is Condicao.NOVO)
    )
    cor_ok = (
        not _informada(item)
        or CampoPreferencia.COR in prefs
        or (cor is not None and chave_cor(cor, item.modelo) == _chave_cor(item))
    )
    return capacidade_ok and condicao_ok and cor_ok


def _frase_da_opcao(item: ItemEstoque) -> str:
    """ "iPhone 17 Pro Max de 256GB na cor Azul intenso" (seminovo, quando for)."""
    cor = f" na cor {cor_ao_cliente(item.cor or '')}" if _informada(item) else ""
    seminovo = " seminovo" if item.condicao is Condicao.SEMINOVO else ""
    return f"{_nome_exibicao(item.modelo)} de {item.capacidade}{cor}{seminovo}"


def _mensagem_opcao_unica(item: ItemEstoque) -> str:
    return (
        f"A loja só tem uma opção compatível: {_frase_da_opcao(item)}. Ofereça só essa, como a "
        'disponibilidade do momento ("No momento só tenho..."), e veja com ele se serve. '
        "Ele ainda não escolheu nada: não elogie nem trate como escolha dele. Se aceitar, chame "
        f"confirmar_item com o sku {item.sku}. Se recusar, descubra o que ele queria diferente "
        "(cor, capacidade) ou ofereça um modelo parecido do estoque."
    )


def _passo_da_etapa(
    conteudo: dict[str, Any], oferta_unica: ItemEstoque | None = None
) -> Candidato | None:
    """O passo que a etapa devolvida implica (a pergunta e do objetivo do turno)."""
    etapa = conteudo.get("etapa")
    if etapa == "opcao_unica" and oferta_unica is not None:
        return Candidato(
            Passo.ACEITA_OPCAO_UNICA,
            "estoque",
            {
                "opcao": _frase_da_opcao(oferta_unica),
                "sku": oferta_unica.sku,
                "pedido": oferta_unica.modelo.nome,
            },
        )
    if etapa == "capacidades":
        capacidades = conteudo.get("capacidades", [])
        unica = len(capacidades) == 1 and not conteudo.get("outras_capacidades")
        detalhe = {"capacidade_unica": str(capacidades[0]["capacidade"])} if unica else {}
        return Candidato(Passo.CAPACIDADE, "estoque", detalhe)
    if etapa == "condicoes":
        return Candidato(Passo.CONDICAO, "estoque")
    if etapa == "cores" and conteudo.get("cores"):
        return Candidato(Passo.COR, "estoque")
    if etapa == "opcoes":
        rotulos = "; ".join(str(o["rotulo"]) for o in conteudo.get("opcoes", []))
        return Candidato(Passo.ESCOLHER_OPCAO, "estoque", {"opcoes": rotulos} if rotulos else {})
    return None


def _sem_repetir(atuais: tuple[str, ...], novos: list[str]) -> tuple[str, ...]:
    return tuple(dict.fromkeys([*atuais, *novos]))


_NOME_DO_CAMPO = {
    CampoPreferencia.COR: "a cor",
    CampoPreferencia.CAPACIDADE: "o armazenamento",
    CampoPreferencia.CONDICAO: "a condição",
    CampoPreferencia.BATERIA: "a bateria",
}


def _capacidade_do_uso(
    itens: list[ItemEstoque], estado: EstadoAtendimento
) -> tuple[list[ItemEstoque], Capacidade | None, ItemEstoque | None]:
    """Capacidade em aberto e o uso do cliente decide (fotos, videos e jogos: 256GB, spec 066): o
    codigo assume a capacidade e a consulta segue para as condicoes, como se ela tivesse sido
    escolhida. Devolve os itens dessa capacidade, ela e o item que a escolheu; sem o que deduzir,
    os itens como vieram."""
    restantes = [i for i in itens if i.disponivel]
    orcamento = estado.ficha.orcamento_max
    if orcamento is not None:
        restantes = [i for i in restantes if i.preco_pix <= orcamento] or restantes
    capacidades = {int(i.capacidade) for i in restantes}
    if len(capacidades) < 2:
        return itens, None, None
    alvo = capacidade_pelo_uso(usos_de(estado.ficha.uso), capacidades)
    if alvo is None:
        return itens, None, None
    escolhido = opcao_padrao(restantes, CampoPreferencia.CAPACIDADE, usos_de(estado.ficha.uso))
    return (
        [i for i in itens if i.capacidade == escolhido.capacidade],
        escolhido.capacidade,
        escolhido,
    )


def _resolver_preferencias(
    itens: list[ItemEstoque],
    campos: frozenset[CampoPreferencia],
    estado: EstadoAtendimento,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,
    varias: bool,
) -> tuple[list[ItemEstoque], list[tuple[CampoPreferencia, ItemEstoque]]]:
    """O cliente disse "tanto faz" (ou ignorou a pergunta): o codigo escolhe a opcao padrao (spec
    066: a mais em conta que atende o uso) na capacidade, na condicao e na cor; na bateria, a
    maior. So resolve o que ficou em aberto nesta consulta. Devolve os itens que sobram e, por campo
    assumido, o item que ele escolheu (para o dado `assumida`)."""
    restantes = [i for i in itens if i.disponivel]
    if not restantes:
        return itens, []
    orcamento = estado.ficha.orcamento_max
    if orcamento is not None:
        restantes = [i for i in restantes if i.preco_pix <= orcamento] or restantes
    assumidas: list[tuple[CampoPreferencia, ItemEstoque]] = []
    usos = usos_de(estado.ficha.uso)
    if (
        CampoPreferencia.CAPACIDADE in campos
        and capacidade is None
        and len({i.capacidade for i in restantes}) > 1
    ):
        escolhido = opcao_padrao(restantes, CampoPreferencia.CAPACIDADE, usos)
        restantes = [i for i in restantes if i.capacidade == escolhido.capacidade]
        assumidas.append((CampoPreferencia.CAPACIDADE, escolhido))
    if (
        CampoPreferencia.CONDICAO in campos
        and condicao is None
        and len({i.condicao for i in restantes}) > 1
    ):
        escolhido = opcao_padrao(restantes, CampoPreferencia.CONDICAO, usos)
        restantes = [i for i in restantes if i.condicao is escolhido.condicao]
        assumidas.append((CampoPreferencia.CONDICAO, escolhido))
    cores = {_chave_cor(i) for i in restantes if _informada(i)}
    if CampoPreferencia.COR in campos and cor is None and not varias and len(cores) > 1:
        escolhido = opcao_padrao(
            [i for i in restantes if _informada(i)], CampoPreferencia.COR, usos
        )
        restantes = [i for i in restantes if _chave_cor(i) == _chave_cor(escolhido)]
        assumidas.append((CampoPreferencia.COR, escolhido))
    if CampoPreferencia.BATERIA in campos:
        resolvido = resolver_sem_preferencia(restantes, {CampoPreferencia.BATERIA})
        restantes = [resolvido] if isinstance(resolvido, ItemEstoque) else resolvido or restantes
    return restantes, assumidas


def _instrucao_preferencia(campos: frozenset[CampoPreferencia]) -> str:
    nomes = [_NOME_DO_CAMPO[c] for c in CampoPreferencia if c in campos and c in _NOME_DO_CAMPO]
    if not nomes:
        return ""
    texto = _e(nomes)
    return (
        f"O cliente deixou {texto} a seu critério (tanto faz) e o sistema já escolheu: não volte "
        "a esse assunto. Aceite a resposta e diga ao cliente o que foi separado (se vier "
        "`assumida`, diga qual foi a opção e que ele pode pedir a outra)."
    )


def _opcoes_visiveis(itens: list[ItemEstoque], bateria: bool = True) -> dict[str, Any]:
    """Ate 3 opcoes (novos primeiro, seminovos pela bateria) e, se sobrar, as que ficaram de fora
    em `outras_opcoes` (so condicao e bateria)."""
    ordenados = _ordem_opcoes(itens)
    visiveis: dict[str, Any] = {"opcoes": [_opcao(i, bateria) for i in ordenados[:_MAX_OPCOES]]}
    if resto := ordenados[_MAX_OPCOES:]:
        visiveis["outras_opcoes"] = [_outra_opcao(i, bateria) for i in resto]
    return visiveis


def _baterias_dos_seminovos(itens: list[ItemEstoque]) -> list[int | None]:
    """A bateria de cada seminovo (maior primeiro; `None` = sem dado), para a lista que nao
    detalha as opcoes quando o cliente pediu a bateria."""
    valores = [i.bateria_pct for i in itens if i.condicao is Condicao.SEMINOVO]
    return sorted(valores, key=lambda b: -(b if b is not None else -1))


def _instrucao_de_opcoes(conteudo: dict[str, Any]) -> None:
    """Orienta o LLM (ate 3, `outras`, lista pronta) quando o resultado lista opcoes."""
    if conteudo.get("etapa") == "condicoes":
        conteudo["instrucao"] = _INSTRUCAO_CONDICOES
        return
    if conteudo.get("etapa") == "cores" and conteudo.get("cores"):
        conteudo["instrucao"] = _INSTRUCAO_CORES
        return
    listadas = [
        *conteudo.get("capacidades", []),
        *conteudo.get("cores", []),
        *conteudo.get("opcoes", []),
    ]
    if not listadas:
        return
    conteudo["instrucao"] = _INSTRUCAO_ATE_3


def _como_item(linha: Any) -> ItemEstoque:
    return ItemEstoque(
        sku=linha.sku,
        modelo=linha.modelo,
        capacidade=linha.capacidade,
        cor=linha.cor,
        condicao=linha.condicao,
        preco_pix=linha.preco_pix,
        quantidade=linha.quantidade,
        bateria_pct=linha.bateria_pct,
    )


async def _nao_tem(
    pedido: ModeloAparelho,
    citado: str,
    ctx: ContextoFerramentas,
    na_ficha: ModeloAparelho | None = None,
) -> tuple[dict[str, Any], Candidato]:
    """A loja nao tem o modelo: `nao_tem` + ate 3 equivalentes (sem preco), so fatos e proibicoes,
    e o passo: oferecer o primeiro equivalente (ou, sem ele, saber o orcamento). `na_ficha` e o
    aparelho que a ficha tinha antes da consulta: vai no passo para o decisor nao confundi-lo com
    uma escolha feita depois da oferta (revisao do PR #490)."""
    try:
        linhas = await ctx.config.obter_estoque(ctx.loja_id)
    except LojaNaoEncontrada:
        linhas = []
    achados = equivalentes(pedido, [_como_item(linha) for linha in linhas])
    lista = [{"modelo": _nome_exibicao(i.modelo), "marca": i.modelo.marca} for i in achados]
    if lista:
        instrucao = (
            f"A loja não tem {citado}. Diga isso com clareza, sem inventar estoque. Há o "
            "equivalente (mesmo nível) listado em `equivalentes`. Não fale de preço agora; se o "
            "cliente topar, chame consultar_estoque com o modelo equivalente."
        )
        detalhe = {"modelo": lista[0]["modelo"], "pedido": pedido.nome}
        if na_ficha is not None and na_ficha.nome.casefold() != pedido.nome.casefold():
            detalhe["na_ficha"] = na_ficha.nome
        passo = Candidato(Passo.OFERECER_EQUIVALENTE, "estoque", detalhe)
    else:
        instrucao = (
            f"A loja não tem {citado} e não há aparelho do mesmo nível no estoque agora. Diga "
            "isso com clareza e não sugira outro aparelho: a busca do que cabe depende do "
            "orçamento do cliente."
        )
        passo = Candidato(Passo.ORCAMENTO, "estoque")
    fatos = {
        "nao_tem": True,
        "modelo_pedido": citado,
        "equivalentes": lista,
        "mensagem": "Modelo indisponível na loja.",
        "instrucao": instrucao,
    }
    return fatos, passo


def _novos_iguais(itens: list[ItemEstoque]) -> bool:
    """Todos novos, mesma capacidade e cor: sao a mesma opcao para o cliente (sem bateria)."""
    return all(i.condicao is Condicao.NOVO for i in itens) and (
        len({(i.capacidade, _chave_cor(i)) for i in itens}) == 1
    )


def _etapa_apos_filtros(
    itens: list[ItemEstoque],
    capacidade: Capacidade | None,
    aviso: str = "",
    nao_tem: list[str] | None = None,
    condicao_dita: bool = True,
    baterias: tuple[BateriaDaCor, ...] = (),
    ha_outra: bool = False,
) -> tuple[dict[str, Any], Capacidade | None]:
    """Varios itens compativeis: capacidades se ainda houver mais de uma, depois condicoes (novo e
    seminovo, se o cliente nao disse e ha os dois), depois cores.

    Devolve a etapa e, se o modelo so tem uma capacidade (nao ha o que escolher), qual e.
    `ha_outra`: a loja tem outra que os filtros tiraram, entao a IA nao le que e a unica do
    modelo (spec 078).
    """
    unica: Capacidade | None = None
    if capacidade is None:
        capacidades = {i.capacidade for i in itens}
        if len(capacidades) > 1:
            return _etapa_capacidades(itens, aviso), None
        capacidade = unica = next(iter(capacidades))
    condicoes = {i.condicao for i in itens}
    if len(condicoes) > 1 and not condicao_dita:
        return _etapa_condicoes(itens, capacidade, aviso), unica
    if len({_chave_cor(i) for i in itens}) > 1:
        etapa_cores = _etapa_cores(
            itens,
            capacidade,
            aviso,
            unica=unica is not None and not ha_outra,
            nao_tem=nao_tem,
            condicao_unica=next(iter(condicoes))
            if len(condicoes) == 1 and not condicao_dita
            else None,
            baterias=baterias,
        )
        return etapa_cores, unica
    etapa = {
        "etapa": "opcoes",
        **_opcoes_visiveis(itens),
        "mensagem": (
            f"{aviso}Há mais de uma opção da mesma cor: mostre as listadas ao cliente e use "
            "confirmar_item com o sku escolhido."
        ),
    }
    return etapa, unica


_PROXIMO_PASSO_ITEM_CONFIRMADO = (
    "Não invente atributo do item. Chame enviar_foto uma vez por aparelho, e a aprovação da "
    "escolha vale mesmo que não haja foto."
)


async def _itens_do_modelo_provado(
    item: ItemEstoque, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> list[ItemEstoque]:
    """Os itens disponiveis do modelo do item, ja filtrados pela capacidade e pela condicao que o
    cliente provou: sobre eles se decide se a cor (ou a capacidade) e unica (`provar_item`)."""
    provado = provar_interesse(item.modelo, item.capacidade, item.condicao, None, estado, ctx)
    itens = [i for i in await ctx.estoque.buscar(ctx.loja_id, item.modelo) if i.disponivel]
    if provado.capacidade is not None:
        itens = [i for i in itens if i.capacidade == item.capacidade]
    if provado.condicao is not None:
        itens = [i for i in itens if i.condicao is item.condicao]
    return itens


async def _confirmar_item(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    sku = _texto_obrigatorio(entrada, "sku")
    item = await ctx.estoque.obter(ctx.loja_id, sku)
    if item is None:
        raise ErroFerramenta(
            f"O sku '{sku}' não existe no estoque. "
            "Use apenas um sku devolvido por consultar_estoque."
        )
    if not item.disponivel:
        raise ErroFerramenta(
            "Esse item está esgotado. Consulte o estoque e ofereça outra opção ao cliente."
        )
    if ctx.fala_do_cliente is not None and not provar_item(
        item, estado, ctx, await _itens_do_modelo_provado(item, estado, ctx)
    ):
        # o cliente ainda nao escolheu este aparelho (spec 069, caso real de 2026-12-19)
        raise RecusaDeNegocio(MENSAGEM_ITEM_NAO_ESCOLHIDO)
    ficha = estado.ficha.com_interesse(
        modelo=item.modelo,
        capacidade=item.capacidade,
        cor=item.cor,
        sku_estoque_confirmado=item.sku,
    )
    conteudo = {
        "status": "ok",
        "item": _opcao(item),
        "proximo_passo": _PROXIMO_PASSO_ITEM_CONFIRMADO,
        **faltas_da_ficha(ficha),
    }
    avisados = estado.bateria_avisada
    if _sem_bateria(item) and item.sku not in avisados:
        conteudo["instrucao_bateria"] = _INSTRUCAO_SEM_BATERIA
        avisados = _sem_repetir(avisados, [item.sku])
    novo = replace(
        estado,
        ficha=ficha,
        estoque_consultado=True,
        bateria_avisada=avisados,
        ultimo_mostrado=aparelho_mostrado(item),
        cor_barata_oferecida=None,  # o cliente disse com qual aparelho fica (spec 077)
    )
    # o elogio da escolha sai na resposta deste turno; o turno seguinte avisa que ja foi feito
    return _Saida(conteudo, replace(novo, elogiado=chave_aparelho(novo)))


_DEF_CONSULTAR_ESTOQUE = DefinicaoFerramenta(
    nome="consultar_estoque",
    descricao=(
        "Consulta o estoque do modelo em etapas, uma por vez, e devolve só dados: você escreve "
        "a frase. Sem capacidade: devolve as "
        "capacidades (ordem crescente, com condição e unidades). "
        "Com capacidade, sem condição, havendo novo e seminovo: etapa condicoes, com as "
        "condições (`condicoes`). Com a condição e sem cor: devolve as "
        "cores (`cores`: cor, condição e unidades). Etapa com uma opção só (uma cor só, uma "
        "condição só): a consulta diz qual é; diga ao cliente. Com capacidade, condição e cor: "
        "devolve os itens para ele escolher com confirmar_item. Se o cliente pediu mais de uma "
        "cor ('rosa ou azul'), passe todas em cores: a consulta traz só elas. A cor que o cliente "
        "recusou ('nada de preto') o sistema já guarda e nunca devolve; se vier so_cor_recusada, "
        "o modelo só tem essa cor: diga isso. "
        "Cada opção traz o rotulo completo (modelo, capacidade, cor em português, condição e, "
        "se pedida, bateria): use-o como o nome da opção na lista. Passe só o que o cliente "
        "disse (capacidade, condição, cor): não complete com o que a consulta mostrou. Só "
        "existindo um item compatível e ele tendo dito capacidade, condição e cor, o item já é "
        "confirmado; senão a consulta devolve etapa opcao_unica: ofereça a opção e confirme com "
        "confirmar_item só quando ele aceitar. "
        "Se o cliente disse que quer novo ou seminovo, passe condicao: a consulta traz só "
        "essa condição (e lembra dela nas próximas). Perguntar do seminovo ('tem quanto de "
        "bateria?', 'o novo tem garantia?') não é escolher: não passe condicao. A bateria do "
        "seminovo só vem depois de ele escolher o seminovo; se perguntar da bateria, passe "
        "ver_bateria: true, sem condicao: a consulta traz a bateria de cada cor em "
        "`baterias_por_cor`. Se ele pediu "
        "bateria mínima em um seminovo, passe bateria_minima: a consulta filtra pelos que têm "
        "bateria cadastrada e avisa dos sem dado ou da falta de um que atenda (siga o aviso e "
        "a instrucao_bateria). "
        "Se o cliente disser 'tanto faz' para cor, capacidade ou bateria, passe o campo em "
        "sem_preferencia (ex.: ['cor']): o sistema escolhe a opção mais em conta que atende o "
        "uso dele (na bateria, a maior) e o assunto já está resolvido. Se ele contou o uso "
        "(fotos, vídeos ou jogos) e a capacidade segue em aberto, o sistema assume a capacidade "
        "pelo uso. Vindo `assumida` (cada item traz o `motivo`: `uso` ou `sem_preferencia`), "
        "diga o que foi escolhido e que ele pode pedir outra. "
        "Se o cliente informou um orçamento, não lista o que passa dele (acima_do_orcamento: "
        "diga isso e use recomendar_aparelho). "
        "Condições e cores: use todas as cores de `cores`, sem cortar a lista; `nao_tem` (nas "
        "cores) é a lista das cores pedidas que não existem. Se a loja não tem o modelo, o "
        "resultado traz `nao_tem: true` e os equivalentes. Capacidades e opções: "
        "apresente até 3 opções, as listadas; se vier `outras_opcoes` ou "
        "`outras_capacidades` (quantas ficaram de fora), diga que há mais, sem listar. "
        "NUNCA devolve valores: para falar de dinheiro use calcular_proposta. Se a consulta "
        "não funcionar, diga ao cliente que você já confirma (sem falar de erro ou sistema) "
        "e tente de novo depois."
    ),
    esquema_json=_objeto(
        {
            "modelo": _txt("Marca e modelo, ex.: 'iPhone 15' ou 'Galaxy A07'.", nulo=False),
            "capacidade": _txt(
                "Capacidade que o cliente escolheu, ex.: '256GB'; null para listar todas as "
                "capacidades do modelo."
            ),
            "cor": _txt("Cor que o cliente escolheu; null para listar as cores."),
            "cores": {
                "type": ["array", "null"],
                "items": {"type": "string"},
                "description": (
                    "Todas as cores que o cliente pediu quando são várias, ex.: ['rosa', "
                    "'azul'] para 'tem rosa ou azul?'; null se ele não pediu cor ou pediu uma só "
                    "(use cor). Não passe a cor que ele recusou."
                ),
            },
            "todas_as_cores": _bool(
                "Sem efeito: a consulta já devolve todas as cores da capacidade. Não precisa "
                "passar."
            ),
            "condicao": _condicao_esquema(),
            "sem_preferencia": sem_preferencia_esquema(),
            "ver_bateria": _bool(
                "O cliente perguntou da bateria; true para ver a bateria dos seminovos, por cor. "
                "Não passe condicao junto: perguntar da bateria não escolhe o seminovo."
            ),
            "bateria_minima": {
                "type": ["integer", "null"],
                "description": (
                    "Saúde mínima da bateria em % (0 a 100) que o cliente pediu para "
                    "seminovo; null se ele não pediu."
                ),
            },
        }
    ),
    estrita=False,
)

_DEF_CONFIRMAR_ITEM = DefinicaoFerramenta(
    nome="confirmar_item",
    descricao=(
        "Confirma na ficha o item que o cliente escolheu entre as opções devolvidas por "
        "consultar_estoque. Só aceita um sku que exista no estoque e esteja disponível; "
        "nunca invente um sku."
    ),
    esquema_json=_objeto({"sku": _txt("sku exatamente como veio do estoque.", nulo=False)}),
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_CONSULTAR_ESTOQUE, _consultar_estoque),
    Ferramenta(_DEF_CONFIRMAR_ITEM, _confirmar_item),
]
