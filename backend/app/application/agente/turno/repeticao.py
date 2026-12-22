"""Gancho `repeticao` (spec 010; spec 015): nem a mesma pergunta nem a mesma frase saem em duas
respostas seguidas.

Caso real de 2026-12-05 (PRD 010): "Qual capacidade voce prefere?" 6 vezes seguidas, "Qual cor?" 7
vezes: o cliente nao respondeu e a IA perguntou de novo. O codigo decide e garante:

- `antes` (entrada): compara as perguntas da ultima resposta enviada (`estado.perguntas_anteriores`)
  com o que o cliente escreveu neste turno (`domain/repeticao.ignoradas`). Para cada assunto
  ignorado a nota do turno e um fato ("o cliente nao respondeu; a loja assumiu Y", spec 052: o
  assunto ignorado entra em `pular` pela situacao do turno e o decisor escolhe o passo, sem ordem
  de pergunta nem de tamanho aqui; spec 071: troca, data e forma de pagamento que a ficha ja tem
  nao geram nota). Com a capacidade ignorada
  grava `capacidade_ignorada` (so registro: desde a spec 023 a faixa "a partir de" acabou e o
  preco continua travado na capacidade); a marca cai quando a capacidade entra na ficha. Com a
  capacidade unica perguntada (`estado.capacidade_perguntada`, spec 078) a capacidade nao e
  ignorada: a pergunta continua valendo.
- `falta` (verificador, spec 054): se o texto repete a pergunta de um assunto ignorado
  (`perguntas_anteriores` mais `ignoradas`) ou uma frase com valor em R$ ou o aviso de pre-analise
  que ja estavam na ultima resposta da IA (`estado.ultima_resposta_ia`) ou em QUALQUER resposta
  anterior da conversa (`estado.valores_ditos`, spec 056; criterio em
  `domain/repeticao.frases_repetidas`), devolve a nota para a IA reescrever. Caso real de
  2026-12-07: 5 respostas seguidas repetiram "Pela tabela, seu iPhone 11 256GB vale ate R$
  1.050,00 [...] Com a troca [...] R$ 3.950,00". Nao confere quando o cliente pediu preco ou o
  valor da troca nesta mensagem, quando a resposta e uma mensagem pronta de ferramenta (o resumo
  do pedido repete o aviso de proposito), nem a estimativa final da troca, que sai uma vez por
  construcao. A nota nao dita tamanho nem frase.
- `depois` (saida, antes da `validacao_saida`): nao corta mais o texto (antes da spec 054 tirava a
  frase-pergunta e as frases repetidas). Grava a resposta enviada em `ultima_resposta_ia` e
  acrescenta os valores em R$ dela (mensagens prontas inclusive) a `valores_ditos`. Caso real de
  2026-12-17: o preco saiu na 3a resposta e voltou igual na 5a; a 4a (sem preco) escondia a
  repeticao da comparacao so com a ultima.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.domain.intencoes import TipoPergunta, extrair_perguntas
from app.domain.preco_aparelho import pede_preco
from app.domain.repeticao import (
    CAMPO_DO_ASSUNTO,
    AssuntoPergunta,
    assuntos_da_resposta,
    frases_repetidas,
    ignoradas,
    podem_ser_perguntados_de_novo,
    valores_em_reais,
)

_ROTULO: dict[AssuntoPergunta, str] = {
    AssuntoPergunta.CAPACIDADE: "da capacidade",
    AssuntoPergunta.CONDICAO: "de novo ou seminovo",
    AssuntoPergunta.COR: "da cor",
    AssuntoPergunta.ORCAMENTO: "do orçamento",
    AssuntoPergunta.DATA: "da data",
    AssuntoPergunta.PAGAMENTO: "da forma de pagamento",
    AssuntoPergunta.PARCELAS: "das parcelas",
    AssuntoPergunta.TROCA: "da troca",
    AssuntoPergunta.ESTADO_USADO: "do estado do usado",
    AssuntoPergunta.RETIRADA: "da retirada",
}

_ASSUMIDO: dict[AssuntoPergunta, str] = {
    AssuntoPergunta.CAPACIDADE: (
        "a loja assumiu a capacidade mais em conta que atende o uso (o sistema já marcou: "
        "consultar_preco usa essa)"
    ),
    AssuntoPergunta.CONDICAO: (
        "a loja assumiu a condição mais em conta (o sistema já marcou: consultar_preco usa essa)"
    ),
    AssuntoPergunta.COR: (
        "a loja assumiu a cor mais em conta (o sistema já marcou); se consultar_preco devolver "
        "pedir_cor (a cor muda o valor), o resultado dela é o que vale"
    ),
    AssuntoPergunta.ORCAMENTO: (
        "a loja segue sem o orçamento: recomendar_aparelho funciona sem ele, com iPhones de "
        "entrada e o preço"
    ),
    AssuntoPergunta.DATA: (
        "sem a data o valor do aparelho não sai; 'ainda não sei' vale como resposta"
    ),
    AssuntoPergunta.PAGAMENTO: (
        "a loja segue sem a forma de pagamento: vale o valor no Pix e o máximo de parcelas no "
        "cartão"
    ),
    AssuntoPergunta.PARCELAS: "a loja assumiu o máximo de parcelas no cartão",
    AssuntoPergunta.TROCA: "a loja segue sem saber da troca: o preço sai sem ela",
    AssuntoPergunta.ESTADO_USADO: (
        "o estado do usado segue em aberto: vale o valor 'até' da troca"
    ),
    AssuntoPergunta.RETIRADA: "a retirada segue em aberto",
}


def _anteriores(estado: EstadoAtendimento) -> tuple[AssuntoPergunta, ...]:
    """Os assuntos gravados; valor desconhecido (estado antigo) e ignorado."""
    achados: list[AssuntoPergunta] = []
    for valor in estado.perguntas_anteriores:
        try:
            achados.append(AssuntoPergunta(valor))
        except ValueError:
            continue
    return tuple(achados)


def _ignorados(ctx: ContextoTurno, estado: EstadoAtendimento) -> tuple[AssuntoPergunta, ...]:
    """Spec 078: com a capacidade unica perguntada e em aberto, a capacidade nao conta como
    ignorada: nada de "tanto faz", de nota nem de reescrita; a pergunta continua valendo."""
    ignorados = ignoradas(_anteriores(estado), ctx.textos)
    if estado.capacidade_perguntada is None:
        return ignorados
    return tuple(a for a in ignorados if a is not AssuntoPergunta.CAPACIDADE)


def _marcar_sem_preferencia(
    estado: EstadoAtendimento, ignorados: tuple[AssuntoPergunta, ...]
) -> EstadoAtendimento:
    """Spec 037: capacidade, condicao ou cor ignoradas nao travam: entram em
    `ficha.interesse.sem_preferencia` e `consultar_preco` usa a opcao mais em conta que atende o
    uso (o codigo decide, nao o prompt). So marca o que ainda falta na ficha; a data continua
    travando."""
    interesse = estado.ficha.interesse
    ja_na_ficha = {
        AssuntoPergunta.CAPACIDADE: interesse.capacidade,
        AssuntoPergunta.CONDICAO: interesse.condicao,
        AssuntoPergunta.COR: interesse.cor,
    }
    novos = {
        CAMPO_DO_ASSUNTO[a] for a in ignorados if a in CAMPO_DO_ASSUNTO and ja_na_ficha[a] is None
    }
    if not novos or novos <= interesse.sem_preferencia:
        return estado
    ficha = estado.ficha.com_interesse(sem_preferencia=interesse.sem_preferencia | novos)
    return replace(estado, ficha=ficha)


def _ja_na_ficha(estado: EstadoAtendimento, assunto: AssuntoPergunta) -> bool:
    """Spec 071: o assunto cuja informacao a ficha ja tem nao vira nota "nao respondeu" (caso de
    2026-12-21: troca na ficha e a nota dizia que a loja seguia sem saber dela). So troca, data e
    forma de pagamento; os outros assuntos seguem como antes."""
    ficha = estado.ficha
    if assunto is AssuntoPergunta.TROCA:
        return ficha.tem_troca is not None
    if assunto is AssuntoPergunta.DATA:
        return ficha.data_prevista_compra is not None
    if assunto is AssuntoPergunta.PAGAMENTO:
        return ficha.pagamento.tipo is not None
    return False


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    ignorados = _ignorados(ctx, estado)
    if estado.ficha.interesse.capacidade is not None:
        marca = False
    else:
        marca = estado.capacidade_ignorada or AssuntoPergunta.CAPACIDADE in ignoradas(
            _anteriores(estado), ctx.textos
        )
    if marca != estado.capacidade_ignorada:
        estado = replace(estado, capacidade_ignorada=marca)
    estado = _marcar_sem_preferencia(estado, ignorados)
    notas = tuple(
        f"O cliente não respondeu à pergunta {_ROTULO[a]}; {_ASSUMIDO[a]}."
        for a in ignorados
        if not _ja_na_ficha(estado, a)
    )
    return ResultadoEntrada(estado=estado, notas=notas)


_PEDE_CONDICAO = re.compile(
    r"\b(?:simul\w*|debito|credito|cartao|pix|parcel\w*|a vista|avista|entrada|\d{1,2} ?x)\b"
)
"""O cliente pergunta por uma condicao de pagamento ("simula em 10x", "e no debito?"): a conta
nova pode repetir valores ja ditos (o preco, a troca descontada). Revisao do PR #494: e a fala do
cliente que libera, nao o resultado da ferramenta (que sempre traz totais que a IA nao disse)."""


def _sem_acento(texto: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn"
    )


def _cliente_pediu_valor(ctx: ContextoTurno) -> bool:
    """O cliente pediu preco, o valor do usado ou uma condicao de pagamento nesta mensagem: o
    valor pode se repetir."""
    if any(pede_preco(t) for t in ctx.textos):
        return True
    if any(_PEDE_CONDICAO.search(_sem_acento(t)) for t in ctx.textos):
        return True
    tipos = {p.tipo for p in extrair_perguntas("\n".join(ctx.textos))}
    return bool(tipos & {TipoPergunta.PRECO, TipoPergunta.VALOR_TROCA})


def _estimativa_do_turno(resultados: Sequence[dict[str, Any]]) -> bool:
    """O turno teve a estimativa final da troca (`registrar_usado` com `estimativa_troca` do tipo
    `estimado`, a que ainda nao foi dita; a ja dita traz so os valores, sem o `tipo`)."""
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "registrar_usado" or r.get("erro") or not isinstance(saida, dict):
            continue
        estimativa = saida.get("estimativa_troca")
        if isinstance(estimativa, dict) and estimativa.get("tipo") == "estimado":
            return True
    return False


def _decimais(textos: Sequence[str]) -> set[Decimal]:
    achados: set[Decimal] = set()
    for texto in textos:
        try:
            achados.add(Decimal(texto))
        except InvalidOperation:
            continue
    return achados


def _valores_ditos(estado: EstadoAtendimento) -> set[Decimal]:
    """Os valores ja ditos na conversa: os gravados e os da ultima resposta (estado antigo)."""
    return _decimais(estado.valores_ditos) | valores_em_reais(estado.ultima_resposta_ia or "")


def _frases_repetidas_do_turno(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> tuple[str, ...]:
    """As frases com valor ou aviso ja ditos que o texto repete sem motivo."""
    ditos = _valores_ditos(estado)
    if (
        _cliente_pediu_valor(ctx)
        or e_mensagem_pronta(texto, resultados)
        or _estimativa_do_turno(resultados)
    ):
        return ()
    return frases_repetidas(texto, estado.ultima_resposta_ia, ditos)


def _pediu_a_cor(resultados: Sequence[dict[str, Any]]) -> bool:
    """`consultar_preco` devolveu `pedir_cor` neste turno."""
    return any(
        r.get("nome") == "consultar_preco"
        and isinstance(r.get("saida"), dict)
        and r["saida"].get("status") == "pedir_cor"
        for r in resultados
    )


def _perguntas_repetidas(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> tuple[AssuntoPergunta, ...]:
    """Os assuntos ignorados pelo cliente que o texto pergunta de novo."""
    ignorados = _ignorados(ctx, estado)
    de_novo = podem_ser_perguntados_de_novo(ignorados, ctx.textos)
    ignorados = tuple(a for a in ignorados if a not in de_novo)
    if _pediu_a_cor(resultados):
        # spec 023: a cor muda o valor e a insistencia e do codigo (`pedir_cor`), nao do modelo
        ignorados = tuple(a for a in ignorados if a is not AssuntoPergunta.COR)
    if not ignorados:
        return ()
    achados = set(assuntos_da_resposta(texto)) & set(ignorados)
    return tuple(a for a in ignorados if a in achados)


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 054): a nota de reescrita quando o texto repete a pergunta de um assunto
    que o cliente ignorou ou uma frase com valor (ou o aviso de pre-analise) que ja foi dita."""
    if not texto.strip():
        return None
    notas: list[str] = []
    perguntas = _perguntas_repetidas(ctx, estado, texto, resultados)
    if perguntas:
        assuntos = ", ".join(_ROTULO[a] for a in perguntas)
        notas.append(
            f"o cliente não respondeu à pergunta {assuntos} e a sua resposta a faz de novo; "
            "não pergunte isso outra vez e siga com o que a loja assumiu"
        )
    if _frases_repetidas_do_turno(ctx, estado, texto, resultados):
        notas.append(
            "a sua resposta repete um valor ou o aviso de pré-análise que a mensagem anterior já "
            "trazia e o cliente não pediu o valor de novo; diga só o que for novo"
        )
    return "; além disso, ".join(notas) if notas else None


async def depois(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    """Nao corta mais o texto (spec 054): a conferencia e o `falta`. Grava a resposta enviada e os
    valores em R$ dela (spec 056; roda tambem para a mensagem pronta)."""
    novos = sorted(valores_em_reais(texto) - _decimais(estado.valores_ditos))
    ditos = estado.valores_ditos + tuple(f"{v:.2f}" for v in novos)
    return SaidaProcessada(
        texto=texto, estado=replace(estado, ultima_resposta_ia=texto, valores_ditos=ditos)
    )
