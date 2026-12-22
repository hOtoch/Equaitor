"""Prova da escolha do cliente: o que a IA manda gravar tem origem na fala dele? (spec 069, EQ-528)

Mesmo padrao do `_com_prova` do `registrar_compra`. Caso real de 2026-12-19: a IA gravou e confirmou
aparelhos, cores e condicoes que o cliente nao escolheu ("qual dos 2 e melhor?" virou o iPhone 15
preto). Cada valor so e gravado se: a fala cita; e igual ao da ficha (do mesmo modelo); vem do
aparelho oferecido que o cliente escolheu (`domain/escolha.ler_escolha`); ou e o valor unico que a
IA perguntou e o cliente aceitou (`domain/aceite_da_pergunta`, spec 076). Com a capacidade unica
guardada (`estado.capacidade_perguntada`, spec 078), o "sim" so prova ela, qualquer que tenha sido a
frase da IA. O que fica sem prova volta em `nao_registrado`, com a instrucao de nao presumir. Fala
`None` (fora da conversa: eval, testes antigos, chamada interna) deixa tudo passar, como o
`_com_prova`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from app.application.agente.aceite import parece_aceite
from app.application.agente.contexto import ContextoFerramentas
from app.application.agente.estado import EstadoAtendimento, pergunta_do_modelo
from app.domain.aceite_da_pergunta import (
    ValoresAceitos,
    aceitou_a_capacidade,
    recusou_a_capacidade,
    sim_a_outro_assunto,
    valores_aceitos,
)
from app.domain.catalogo import chave_cor
from app.domain.cores import cores_da_fala
from app.domain.escolha import (
    Escolha,
    Escolheu,
    NaoEscolheu,
    Oferecido,
    capacidades_citadas,
    cita_condicao,
    cita_cor,
    cita_modelo,
    e_pergunta,
    escolhe_o_mais_barato,
    ler_escolha,
    modelos_citados,
)
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, ModeloAparelho

ROTULO_MODELO = "modelo"
ROTULO_COR = "cor"
ROTULO_CAPACIDADE = "capacidade"
ROTULO_CONDICAO = "condição"


@dataclass(frozen=True, slots=True)
class Provado:
    """O que da entrada da IA tem prova; o que nao tem vira `None` e entra em `nao_registrado`."""

    modelo: ModeloAparelho | None
    """None = sem prova (nao grava interesse nenhum)."""
    capacidade: Capacidade | None
    condicao: Condicao | None
    cor: str | None
    nao_registrado: tuple[str, ...]
    """Rotulos do que a IA mandou e nao tem prova: "modelo", "cor", "capacidade", "condição"."""


def oferecidos_do_estado(estado: EstadoAtendimento) -> tuple[Oferecido, ...]:
    return tuple(Oferecido.de_dict(d) for d in estado.oferecidos)


def escolha_do_turno(estado: EstadoAtendimento, ctx: ContextoFerramentas) -> Escolha:
    """O que a fala deste turno escolhe entre os oferecidos; `NaoEscolheu` fora da conversa e
    quando ela e so um "sim" a uma pergunta de outro assunto ("tem aparelho para a troca?")."""
    if ctx.fala_do_cliente is None or sim_a_outro_assunto(
        ctx.fala_do_cliente, estado.ultima_resposta_ia
    ):
        return NaoEscolheu()
    return ler_escolha(ctx.fala_do_cliente, oferecidos_do_estado(estado))


def _ambiguo_em_pergunta(fala: str, quantos_citados: int) -> bool:
    """Pergunta que cita mais de um valor do mesmo tipo ("o 16e ou o 15?") nao escolhe nenhum."""
    return quantos_citados > 1 and e_pergunta(fala)


def _modelo_citado(fala: str, modelo: ModeloAparelho) -> bool:
    if not cita_modelo(fala, modelo.nome):
        return False
    return not _ambiguo_em_pergunta(fala, len(modelos_citados(fala)))


def _capacidade_citada(fala: str, capacidade: Capacidade) -> bool:
    citadas = capacidades_citadas(fala)
    return int(capacidade) in citadas and not _ambiguo_em_pergunta(fala, len(citadas))


def _condicao_citada(fala: str, condicao: Condicao) -> bool:
    if not cita_condicao(fala, condicao):
        return False
    quantas = sum(cita_condicao(fala, c) for c in Condicao)
    return not _ambiguo_em_pergunta(fala, quantas)


def _cor_citada(fala: str, cor: str, modelo: ModeloAparelho | None) -> bool:
    if not cita_cor(fala, cor, None if modelo is None else modelo.nome):
        return False
    return not _ambiguo_em_pergunta(fala, len(cores_da_fala(fala).pedidas))


def provar_interesse(
    modelo: ModeloAparelho | None,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,
    estado: EstadoAtendimento,
    ctx: ContextoFerramentas,
) -> Provado:
    """Cada valor passa se a fala cita, se e igual ao da ficha (do mesmo modelo), se vem do
    oferecido que o cliente escolheu e e igual ao dele ou, com o modelo da ficha, se e o valor que o
    cliente aceitou na pergunta da IA (o modelo nao tem essa prova). Valor que a IA nao mandou
    (`None`) fica `None` sem aviso."""
    fala = ctx.fala_do_cliente
    if fala is None:
        return Provado(modelo, capacidade, condicao, cor, ())
    ficha = estado.ficha.interesse
    escolha = escolha_do_turno(estado, ctx)
    escolhido = escolha.oferecido if isinstance(escolha, Escolheu) else None
    base = modelo or ficha.modelo
    mesmo_modelo_da_ficha = ficha.modelo is None or modelo is None or modelo == ficha.modelo
    aceitos = ValoresAceitos()
    if ficha.modelo is not None and base == ficha.modelo:
        aceitos = valores_aceitos(fala, estado.ultima_resposta_ia, ficha.modelo.nome)
    capacidade_aceita = aceitos.capacidade_gb
    perguntada = estado.capacidade_perguntada
    if perguntada is not None and base is not None and pergunta_do_modelo(perguntada, base):
        # spec 078: com a pergunta guardada, o "sim" so vale para ela, nunca para outra
        aceitou = capacidade_aceita == perguntada.capacidade_gb or aceitou_a_capacidade(
            fala, estado.ultima_resposta_ia, perguntada
        )
        capacidade_aceita = perguntada.capacidade_gb if aceitou else None

    def da_ficha(novo: object, atual: object) -> bool:
        return mesmo_modelo_da_ficha and atual is not None and novo == atual

    sem: dict[str, bool] = {}

    modelo_ok = modelo is None or (
        modelo == ficha.modelo
        or _modelo_citado(fala, modelo)
        or (escolhido is not None and escolhido.modelo == modelo.nome)
    )
    cor_ok = cor is None or (
        (
            mesmo_modelo_da_ficha
            and ficha.cor is not None
            and chave_cor(cor, base) == chave_cor(ficha.cor, base)
        )
        or _cor_citada(fala, cor, base)
        or (
            escolhido is not None
            and escolhido.cor is not None
            and chave_cor(cor, base) == chave_cor(escolhido.cor, base)
        )
        or (aceitos.cor is not None and chave_cor(cor, base) == chave_cor(aceitos.cor, base))
    )
    capacidade_ok = capacidade is None or (
        da_ficha(capacidade, ficha.capacidade)
        or _capacidade_citada(fala, capacidade)
        or (escolhido is not None and escolhido.capacidade_gb == int(capacidade))
        or int(capacidade) == capacidade_aceita
    )
    condicao_ok = condicao is None or (
        da_ficha(condicao, ficha.condicao)
        or _condicao_citada(fala, condicao)
        or (escolhido is not None and escolhido.condicao is condicao)
        or condicao is aceitos.condicao
    )
    sem[ROTULO_MODELO] = not modelo_ok
    sem[ROTULO_COR] = not cor_ok
    sem[ROTULO_CAPACIDADE] = not capacidade_ok
    sem[ROTULO_CONDICAO] = not condicao_ok
    return Provado(
        modelo if modelo_ok else None,
        capacidade if capacidade_ok else None,
        condicao if condicao_ok else None,
        cor if cor_ok else None,
        tuple(rotulo for rotulo, falta in sem.items() if falta),
    )


def capacidade_respondida(
    modelo: ModeloAparelho, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> Capacidade | None:
    """A capacidade perguntada (spec 078) que a fala deste turno aceita ou escreve, para a consulta
    que a IA faz sem passar a capacidade; `None` sem pergunta guardada do modelo ou com recusa."""
    perguntada = estado.capacidade_perguntada
    fala = ctx.fala_do_cliente
    if (
        perguntada is None
        or fala is None
        or not pergunta_do_modelo(perguntada, modelo)
        or recusou_a_capacidade(fala, estado.ultima_resposta_ia, perguntada) is not False
    ):
        return None
    gb = Capacidade(perguntada.capacidade_gb)
    return provar_interesse(modelo, gb, None, None, estado, ctx).capacidade


def _aceitou_a_oferta(
    item: ItemEstoque, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> bool:
    """Aceite curto ("pode ser") da opcao unica que a IA ofereceu numa rodada ANTERIOR (a mesma
    regra do `consultar_estoque`, caso real de 2026-12-19)."""
    oferta = estado.oferta_unica or {}
    return (
        oferta.get("sku") == item.sku
        and oferta.get("rodada") != ctx.rodada
        and parece_aceite(ctx.fala_do_cliente or "")
    )


def _unico[T](valores: Sequence[T]) -> bool:
    return len(set(valores)) <= 1


def provar_item(
    item: ItemEstoque,
    estado: EstadoAtendimento,
    ctx: ContextoFerramentas,
    itens_do_modelo: Sequence[ItemEstoque],
) -> bool:
    """Pode confirmar este sku? Fala `None`; ja confirmado; aceite da oferta unica; "o mais
    barato" para a cor mais barata oferecida; o oferecido
    escolhido com o mesmo sku (de outro sku segue para os atributos); ou cada atributo do item
    provado (a pergunta nao conta), valendo tambem a cor e a capacidade unicas entre os itens do
    modelo (`itens_do_modelo`: os disponiveis do modelo, ja filtrados pelo que o cliente provou).
    A condicao nao dita vale quando o item e novo (o esperado, como no `consultar_estoque`) ou
    quando e a unica do modelo."""
    fala = ctx.fala_do_cliente
    if fala is None or estado.ficha.interesse.sku_estoque_confirmado == item.sku:
        return True
    if _aceitou_a_oferta(item, estado, ctx):
        return True
    # spec 077: "o mais barato", com a cor mais barata em duvida
    if (estado.cor_barata_oferecida or {}).get("sku") == item.sku and escolhe_o_mais_barato(fala):
        return True
    escolha = escolha_do_turno(estado, ctx)
    if isinstance(escolha, Escolheu) and escolha.oferecido.sku == item.sku:
        return True
    # outro sku (o oferecido escolhido em outra cor, ou outro item): so pelos atributos provados
    if e_pergunta(fala):
        return False
    provado = provar_interesse(item.modelo, item.capacidade, item.condicao, item.cor, estado, ctx)
    if provado.modelo is None:
        return False
    if (
        provado.condicao is None
        and item.condicao is not Condicao.NOVO  # o novo e o esperado quando ele nao diz
        and not _unico([i.condicao for i in itens_do_modelo])
    ):
        return False
    if provado.capacidade is None and not _unico([int(i.capacidade) for i in itens_do_modelo]):
        return False
    if provado.cor is None and item.cor is not None:
        cores = [chave_cor(i.cor, i.modelo) for i in itens_do_modelo if i.cor]
        return _unico(cores)
    return True


def instrucao_nao_registrado(rotulos: Sequence[str]) -> str:
    """O que ficou de fora, como fato: o texto unico das ferramentas que gravam so com prova.
    Sem ordem de pergunta (spec 052: a pergunta vem do objetivo do turno)."""
    return (
        f"O cliente ainda não escolheu: {', '.join(rotulos)}. Não presuma: responda o que ele "
        "perguntou e só registre depois que ele escolher."
    )


MENSAGEM_ITEM_NAO_ESCOLHIDO = (
    "O cliente ainda não escolheu este aparelho. Não presuma: responda o que ele perguntou e só "
    "confirme o item depois que ele escolher."
)
