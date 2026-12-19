"""Quando o preco do aparelho pode sair e qual sai (specs 023 e 037). Dominio puro.

`decidir_preco` e a regra, nas etapas capacidade -> condicao -> cor -> data. Capacidade e
condicao nao travam: com "tanto faz" ou pergunta ignorada vale a opcao padrao (`opcao_padrao`: a
mais em conta que atende o uso, spec 066), e a capacidade ainda em aberto sai do uso (fotos,
videos e jogos pedem 256GB: `capacidade_pelo_uso`). A cor so segura o preco quando as cores tem
precos diferentes (pede uma vez, insiste uma vez, depois sai a mais em conta); com o mesmo preco o
valor sai e a cor vira a
pergunta da mensagem (spec 029). No 1o pedido a data trava; no 2o pedido do mesmo aparelho o
valor sai na hora (spec 059): o exato quando o produto esta definido, ou o "a partir de" (o menor
preco entre as opcoes que batem) quando falta capacidade, condicao ou cor.
O valor da troca e a proposta completa continuam exigindo a ficha completa
(`ficha.pode_passar_preco`).
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from typing import Final, Literal

from app.domain.catalogo import chave_cor
from app.domain.cores import cor_ao_cliente, lista_de_cores, sem_cores_recusadas
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.intencoes import TipoPergunta, extrair_perguntas
from app.domain.perfil_atendimento import Ritmo
from app.domain.preferencia import CampoPreferencia
from app.domain.recomendacao import Uso
from app.domain.valores import Capacidade

# Trechos que falam do valor da TROCA (o aparelho do cliente), nao do preco do aparelho novo.
_VALOR_DA_TROCA: Final = re.compile(
    r"\bquanto\s+vale\s+(?:o\s+|a\s+)?(?:meu|minha)\b"
    r"|\bvalor\s+(?:d[aeo]s?|na)\s+(?:minha\s+|meu\s+)?troca\b"
    r"|\bvalor\s+d[aeo]s?\s+(?:meu|minha|seu|sua)\s+\w+"
    r"|\bvalor\s+do\s+usado\b"
)
_PEDIDO: Final = re.compile(
    r"\bquanto\b(?!\s+tempo)"  # "quanto custa", "ta quanto", "quanto sai/fica"
    r"|\b(?:qnt|qto|qnto|qts)\b"
    r"|\bvalor(?:es)?\b"
    r"|\bpreco\w*"
    r"|\bcust(?:a|am|ando|aria|ar)\b"
    r"|\bsai\s+por\b"
)


# Pergunta direta sobre o que vale o aparelho do cliente (spec 028): "quanto vale o meu iPhone?",
# "quanto vale a troca?", "quanto voces dao no meu 12?". Mais larga que `_VALOR_DA_TROCA`, que so
# serve para a fala nao contar como pedido de preco do aparelho novo.
_PERGUNTA_VALOR_TROCA: Final = re.compile(
    r"\bquanto\s+(?:o\s+|a\s+)?(?:vale|valem|valeria)\s+(?:o\s+|a\s+)?"
    r"(?:meu|minha|seu|sua|usado|aparelho|troca|celular)\b"
    r"|\bquanto\s+(?:(?:voces?|vcs?|vc|a\s+loja|eles?)\s+)?"
    r"(?:da|dao|daria|dariam|paga|pagam|pagaria|pagariam|oferece|oferecem)\b"
    r".*\b(?:meu|minha|usado|troca)\b"
    r"|\bvalor\s+(?:d[aeo]s?|na)\s+(?:minha\s+|meu\s+)?troca\b"
    r"|\bvalor\s+d[aeo]s?\s+(?:meu|minha|seu|sua)\s+\w+"
    r"|\bvalor\s+do\s+usado\b"
)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento.lower()).strip()


def pede_preco(texto: str) -> bool:
    """O cliente pediu preco? ("quanto", "qnt", "valor", "preco", "custa", "ta quanto", "sai por").

    Pergunta sobre o valor da troca ("quanto vale meu iPhone?"), prazo ("quanto tempo?") e
    parcelas ("em quantas vezes?") nao contam.
    """
    limpo = _normalizar(texto)
    if not limpo:
        return False
    sem_troca = _VALOR_DA_TROCA.sub(" ", limpo)
    return _PEDIDO.search(sem_troca) is not None


def pergunta_valor_troca(texto: str) -> bool:
    """O cliente perguntou quanto vale o aparelho dele na troca? ("quanto vale o meu iPhone 12?").

    Com a opcao da loja desmarcada (spec 028) a IA nao diz o valor do usado por conta propria; esta
    pergunta direta e a unica coisa que o libera.
    """
    limpo = _normalizar(texto)
    if not limpo:
        return False
    return _PERGUNTA_VALOR_TROCA.search(limpo) is not None or any(
        p.tipo is TipoPergunta.VALOR_TROCA for p in extrair_perguntas(texto)
    )


# --- decisao do preco (spec 023, ajustada na spec 037) ---------------------------------------


@dataclass(frozen=True, slots=True)
class FaltaDado:
    """Nenhum valor sai: falta o uso (ritmo consultivo), a capacidade, a condicao (novo ou
    seminovo) ou a data da compra."""

    dado: Literal["uso", "capacidade", "condicao", "data"]


@dataclass(frozen=True, slots=True)
class PedirCor:
    """Cores com precos diferentes e cor nao escolhida."""

    cores: tuple[str, ...]
    """Todas, sem repetir, as com mais unidades primeiro."""
    insistencia: bool
    """True quando a cor ja foi pedida antes (texto de insistencia)."""


@dataclass(frozen=True, slots=True)
class PrecoExato:
    item: ItemEstoque
    """O item cujo `preco_pix` vale (cor escolhida, unica, mesmo preco ou a mais em conta)."""
    cor_assumida: bool
    """True quando o cliente nao escolheu a cor e saiu a de menor preco."""
    perguntar_cor: tuple[str, ...] = ()
    """Cores (rotulos prontos) a perguntar nesta mensagem: preco igual entre as cores e nenhuma
    escolhida nem "tanto faz" (spec 029). Vazio = nao pergunta (cor escolhida, assumida, unica)."""
    assumidas: tuple[CampoPreferencia, ...] = ()
    """Capacidade e/ou condicao escolhidas pela opcao padrao (spec 037/066), na ordem das etapas."""
    capacidade_pelo_uso: bool = False
    """True quando a capacidade assumida saiu do uso do cliente (fotos, videos, jogos), nao do
    "tanto faz" (spec 066)."""


@dataclass(frozen=True, slots=True)
class APartirDe:
    """2o pedido de preco com o produto ainda aberto (spec 059): sai o menor preco entre as opcoes
    que batem com o que o cliente disse, e a pergunta do que falta vem na mesma mensagem."""

    item: ItemEstoque
    """A opcao mais barata entre as que batem (sem as cores recusadas)."""
    falta: Literal["capacidade", "condicao", "cor"]
    """O primeiro dado do aparelho que ainda falta, na ordem capacidade -> condicao -> cor."""


DecisaoPreco = FaltaDado | PedirCor | PrecoExato | APartirDe

_PEDIDOS_PARA_LIBERAR: Final = 2


def libera_no_segundo_pedido(pedidos_sem_valor: int) -> bool:
    """O cliente pediu o preco deste aparelho pela 2a vez (ou mais) sem receber o valor: o valor
    sai agora, mesmo sem a data da compra (spec 059)."""
    return pedidos_sem_valor >= _PEDIDOS_PARA_LIBERAR


def menor_preco(itens: Sequence[ItemEstoque], cores_recusadas: Sequence[str] = ()) -> ItemEstoque:
    """O item de menor `preco_pix` entre os `itens`, sem as cores que o cliente recusou (so se
    sobrarem so elas, valem todas). No empate fica a menor capacidade, depois a ordem do estoque.
    `ValueError` se `itens` vier vazio."""
    if not itens:
        raise ValueError("menor_preco exige ao menos um item")
    return min(
        sem_cores_recusadas(itens, cores_recusadas),
        key=lambda i: (i.preco_pix.valor, int(i.capacidade)),
    )


def _chave(item: ItemEstoque) -> str:
    return chave_cor(item.cor, item.modelo) or (item.cor or "").strip().lower()


def _mais_caro(itens: Sequence[ItemEstoque]) -> ItemEstoque:
    """O de maior preco (empate: o de mais unidades, depois o primeiro da lista)."""
    return max(itens, key=lambda i: (i.preco_pix.valor, i.quantidade))


CAPACIDADE_DO_USO_EXIGENTE: Final = 256
"""Fotos, videos e jogos pedem espaco: a capacidade que o codigo assume por esse uso (spec 066)."""
_USOS_EXIGENTES: Final = frozenset({Uso.FOTOS, Uso.JOGOS})


def capacidade_pelo_uso(usos: Collection[str], disponiveis: Collection[int]) -> int | None:
    """A capacidade (em GB) que o uso do cliente pede, ou `None` se o uso nao decide (spec 066).

    Fotos, videos ou jogos: a menor disponivel de 256GB para cima; sem nenhuma, a maior
    disponivel. Outros usos (trabalho, presente) ou nenhum: `None` (a capacidade segue em aberto).
    """
    if not disponiveis or not any(u in _USOS_EXIGENTES for u in usos):
        return None
    suficientes = [c for c in disponiveis if c >= CAPACIDADE_DO_USO_EXIGENTE]
    return min(suficientes) if suficientes else max(disponiveis)


def opcao_padrao(
    itens: Sequence[ItemEstoque], campo: CampoPreferencia, usos: Collection[str] = ()
) -> ItemEstoque:
    """A opcao mais em conta que atende o uso, para quando o cliente deixa o campo em aberto (spec
    066; era a mais cara na spec 037).

    Capacidade: a do `capacidade_pelo_uso` se o uso decide, senao a menor. Condicao: a de menor
    preco. Cor: a de menor preco (empate: a de mais unidades, depois a ordem do estoque). Devolve o
    item mais barato daquele grupo (empate: a ordem do estoque). `ValueError` sem itens.
    """
    if not itens:
        raise ValueError(f"opcao_padrao({campo.value}) exige ao menos um item")
    if campo is CampoPreferencia.CAPACIDADE:
        capacidades = {int(i.capacidade) for i in itens}
        alvo = capacidade_pelo_uso(usos, capacidades)
        alvo = min(capacidades) if alvo is None else alvo
        return _mais_barato([i for i in itens if int(i.capacidade) == alvo])
    if campo is CampoPreferencia.CONDICAO:
        return _mais_barato(itens)
    if campo is CampoPreferencia.COR:
        por_cor: dict[str, list[ItemEstoque]] = {}
        for i in itens:
            por_cor.setdefault(_chave(i), []).append(i)
        melhor = min(
            por_cor.values(),
            key=lambda g: (_mais_barato(g).preco_pix.valor, -sum(i.quantidade for i in g)),
        )
        return _mais_barato(melhor)
    raise ValueError(f"opcao_padrao nao se aplica ao campo {campo.value}")


def _mais_barato(itens: Sequence[ItemEstoque]) -> ItemEstoque:
    """O de menor preco (empate: o primeiro da lista)."""
    return min(itens, key=lambda i: i.preco_pix.valor)


def frase_assumida(campo: CampoPreferencia, item: ItemEstoque, pelo_uso: bool = False) -> str:
    """Meia frase pronta que diz ao cliente qual opcao foi assumida (spec 037 e 066).

    Condicao: "te passo o valor do novo; se preferir o seminovo, me avisa". Capacidade: "do de
    256GB" (com `pelo_uso`, diz que veio do uso dele). Cor: "na cor rosa" (nome em portugues, via
    `cor_ao_cliente`).
    """
    if campo is CampoPreferencia.CONDICAO:
        este, outro = (
            ("novo", "seminovo") if item.condicao is Condicao.NOVO else ("seminovo", "novo")
        )
        return f"te passo o valor do {este}; se preferir o {outro}, me avisa"
    if campo is CampoPreferencia.CAPACIDADE:
        do_uso = " (pelo uso que você me contou)" if pelo_uso else ""
        return (
            f"te passo o valor do de {item.capacidade}{do_uso}; "
            "se preferir outra capacidade, me avisa"
        )
    if campo is CampoPreferencia.COR:
        cor = cor_ao_cliente(item.cor) if item.cor and item.cor.strip() else None
        if cor is None:
            raise ValueError("frase_assumida(cor) exige um item com cor")
        return f"te passo o valor na cor {cor}; se preferir outra, me avisa"
    raise ValueError(f"frase_assumida nao se aplica ao campo {campo.value}")


def deve_perguntar_uso(ritmo: Ritmo | None, uso_na_ficha: str | None, ja_perguntado: bool) -> bool:
    """A pergunta do uso vem primeiro (spec 050): ritmo consultivo, uso ainda nao dito e a
    pergunta ainda nao feita nesta conversa (se o cliente a pula, ela nao se repete)."""
    return ritmo is Ritmo.CONSULTIVO and not (uso_na_ficha or "").strip() and not ja_perguntado


def decidir_preco(
    itens: Sequence[ItemEstoque],
    *,
    capacidade: Capacidade | None,
    condicao: Condicao | None,
    cor: str | None,
    data_respondida: bool,
    sem_preferencia: frozenset[CampoPreferencia],
    vezes_cor_pedida: int,
    perguntar_uso: bool = False,
    segundo_pedido: bool = False,
    usos: Collection[str] = (),
) -> DecisaoPreco:
    """Decide o que sai para o cliente: falta dado, pedir a cor, o preco exato ou o "a partir de".

    `itens` sao os do modelo (em estoque, ja filtrados por orcamento), nao vazio. Ordem das
    etapas (spec 037): capacidade -> condicao -> cor -> data. Capacidade e condicao nao ditas
    pedem o dado (`FaltaDado`), exceto quando o campo esta em `sem_preferencia`: vale a opcao mais
    cara, registrada em `PrecoExato.assumidas`. Na cor: precos iguais entre as cores do
    aparelho+condicao (ou uma cor so) nao seguram; precos diferentes sem cor escolhida pedem a cor
    uma vez, insistem uma vez e depois saem pela de menor preco (spec 023 e 066). So a data trava
    sempre.
    Precos iguais com duas ou mais cores, sem cor escolhida nem "tanto faz": o valor sai e
    `perguntar_cor` leva as cores (spec 029). `perguntar_uso` (ritmo consultivo, spec 050) vem antes
    de tudo: `FaltaDado("uso")`.

    `segundo_pedido` (spec 059): o cliente pediu o preco deste aparelho de novo. Capacidade ou
    condicao nao ditas e cores de precos diferentes viram `APartirDe` (o menor preco entre as
    opcoes que batem, com o primeiro dado que falta), e a data nao segura mais. Quem disse
    "tanto faz" segue pela opcao padrao, e o uso (ritmo consultivo) continua primeiro.

    `usos` (spec 066) sao os usos do cliente (`recomendacao.usos_de`): fotos, videos e jogos fazem
    a capacidade em aberto virar 256GB (`PrecoExato.capacidade_pelo_uso`), sem pedir o dado.
    """
    if not itens:
        raise ValueError("decidir_preco exige ao menos um item")
    if perguntar_uso:
        return FaltaDado("uso")
    candidatos = list(itens)
    assumidas: list[CampoPreferencia] = []
    cap_pelo_uso = False
    cor_sem_preferencia = CampoPreferencia.COR in sem_preferencia

    if capacidade is None:
        if len({i.capacidade for i in candidatos}) > 1:
            if CampoPreferencia.CAPACIDADE not in sem_preferencia:
                if capacidade_pelo_uso(usos, {int(i.capacidade) for i in candidatos}) is None:
                    if segundo_pedido:
                        return APartirDe(menor_preco(candidatos), "capacidade")
                    return FaltaDado("capacidade")
                cap_pelo_uso = True
            escolhida = opcao_padrao(candidatos, CampoPreferencia.CAPACIDADE, usos).capacidade
            candidatos = [i for i in candidatos if i.capacidade == escolhida]
            assumidas.append(CampoPreferencia.CAPACIDADE)
    else:
        candidatos = [i for i in candidatos if i.capacidade == capacidade] or candidatos

    if condicao is None:
        if len({i.condicao for i in candidatos}) > 1:
            if CampoPreferencia.CONDICAO not in sem_preferencia:
                if segundo_pedido:
                    return APartirDe(menor_preco(candidatos), "condicao")
                return FaltaDado("condicao")
            escolhida_cond = opcao_padrao(candidatos, CampoPreferencia.CONDICAO, usos).condicao
            candidatos = [i for i in candidatos if i.condicao is escolhida_cond]
            assumidas.append(CampoPreferencia.CONDICAO)
    else:
        candidatos = [i for i in candidatos if i.condicao is condicao] or candidatos

    mais_caro = _mais_caro(candidatos)
    resultado = PrecoExato(
        mais_caro,
        cor_assumida=False,
        assumidas=tuple(assumidas),
        capacidade_pelo_uso=cap_pelo_uso,
    )

    daquela_cor: list[ItemEstoque] = []
    if cor:
        alvo = chave_cor(cor) or cor.strip().lower()
        daquela_cor = [i for i in candidatos if _chave(i) == alvo]
    if daquela_cor:
        resultado = replace(resultado, item=_mais_caro(daquela_cor))
    else:
        precos_por_cor: dict[str, ItemEstoque] = {}
        for i in candidatos:
            if not i.cor or not i.cor.strip():
                continue  # cor nao informada pelo ERP nao conta como cor diferente
            chave = _chave(i)
            atual = precos_por_cor.get(chave)
            if atual is None or i.preco_pix.valor > atual.preco_pix.valor:
                precos_por_cor[chave] = i
        precos = {i.preco_pix.valor for i in precos_por_cor.values()}
        if len(precos_por_cor) >= 2 and len(precos) < 2:
            # mesmo preco entre as cores: o valor sai e a pergunta da mensagem passa a ser a cor
            perguntar = () if cor or cor_sem_preferencia else lista_de_cores(candidatos)
            resultado = replace(resultado, perguntar_cor=perguntar)
        elif len(precos_por_cor) >= 2:
            if segundo_pedido and vezes_cor_pedida < 2 and not cor_sem_preferencia:
                return APartirDe(menor_preco(candidatos), "cor")
            if vezes_cor_pedida == 0:
                return PedirCor(lista_de_cores(candidatos), insistencia=False)
            if vezes_cor_pedida == 1 and not cor_sem_preferencia:
                return PedirCor(lista_de_cores(candidatos), insistencia=True)
            resultado = replace(
                resultado,
                cor_assumida=True,
                item=opcao_padrao(candidatos, CampoPreferencia.COR, usos),
            )

    if not data_respondida and not segundo_pedido:
        return FaltaDado("data")
    return resultado
