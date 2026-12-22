"""Valores conferidos (spec 065, EQ-501): o cliente nunca ve um valor em reais sem origem.

A IA escreve as frases de preco; o numero vem do codigo. Todo valor da resposta tem de estar entre
as origens permitidas (`domain/valores_conferidos`, conta exata: arredondado e errado):

- todo valor no JSON dos resultados de ferramenta do turno (campos e os `texto_pronto` que ficam);
- `estado.valores_ditos` (o que a IA ja disse; estado antigo: a `ultima_resposta_ia`),
  `preco_mostrado`, `ultima_proposta`, o acordo e a ficha de confirmacao;
- o que o cliente falou: as falas do turno, `estado.valores_do_cliente` e `ficha.orcamento_max`;
- os numeros dos textos do perfil da loja (endereco, CEP...), que vao ao prompt.

O tamanho do desconto NAO e origem (spec 077): sai dos resultados e do estado (as chaves que a IA
nao recebe) e do que ja foi dito. Continua valendo o que o cliente disse, o que vem escrito num
`texto_pronto` do turno e o mesmo numero vindo de outro dado.

Tres partes, na ordem do turno:

- `antes` (entrada): grava em `estado.valores_do_cliente` os valores das falas do turno (maximo 20,
  os mais recentes), para o orcamento ou o preco do concorrente dito hoje valer nos proximos turnos;
- `falta` (verificador): valor sem origem pede UMA reescrita, com os valores certos na nota;
- `processar` (saida): se o texto que vai sair ainda tem valor sem origem, ele vira a ultima
  `frase_reserva` do turno (o que a ferramenta montou) mais a pergunta final da IA, se houver e se
  ela nao tiver valor sem origem; sem reserva no turno, saem so as frases do valor sem origem.
  Grava `saida_corrigida` (`valor_sem_origem`). Mensagem pronta (ficha, fechamento) nunca e tocada.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import fields, replace
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import (
    e_mensagem_pronta,
    frase_reserva_em,
    sem_tamanho_do_desconto,
)
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada, SaidaProcessada
from app.domain.abertura import e_pergunta_de_cumprimento
from app.domain.perguntas_resposta import perguntas_da_resposta
from app.domain.repeticao import sem_frases
from app.domain.valores_conferidos import (
    frases_com_valor_sem_origem,
    valores_da_resposta,
    valores_do_cliente,
    valores_no_json,
    valores_permitidos,
    valores_sem_origem,
)

EVENTO = "saida_corrigida"
TIPO = "valor_sem_origem"
MAX_VALORES_DO_CLIENTE = 20
_MAX_NA_NOTA = 12


def _valores_das_ferramentas(resultados: Sequence[dict[str, Any]]) -> frozenset[Decimal]:
    achados: list[Decimal] = []
    for r in resultados:
        achados.extend(valores_no_json(sem_tamanho_do_desconto(r.get("saida"))))
    return frozenset(achados)


def _valores_do_perfil(ctx: ContextoTurno) -> list[Decimal]:
    """Os numeros "com cara de dinheiro" dos textos do perfil da loja (endereco, CEP, garantia...):
    eles vao ao prompt e nao sao valor sem origem ("Av. Paulista, 1.578" nao e R$ 1.578,00)."""
    achados: list[Decimal] = []
    for campo in fields(ctx.perfil):
        valor = getattr(ctx.perfil, campo.name)
        textos = valor.values() if isinstance(valor, Mapping) else [valor]
        for texto in textos:
            if isinstance(texto, str):
                achados.extend(valores_da_resposta(texto))
    return achados


def _permitidos(
    ctx: ContextoTurno, estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]]
) -> frozenset[Decimal]:
    """Todas as origens permitidas para um valor da resposta."""
    ficha = estado.ficha.orcamento_max
    do_cliente = [v for fala in ctx.textos for v in valores_do_cliente(fala)]
    do_estado = (estado.preco_mostrado, estado.ultima_proposta, estado.acordo, estado.confirmacao)
    limpos = [sem_tamanho_do_desconto(dados) for dados in do_estado]
    # o tamanho do desconto (o do estado e o que saiu dos dados acima) nao vale nem como ja dito
    do_desconto = {estado.desconto.liberado.valor}
    for inteiro, limpo in zip(do_estado, limpos, strict=True):
        do_desconto.update(set(valores_no_json(inteiro)) - set(valores_no_json(limpo)))
    # estado antigo (sem `valores_ditos` gravado): a ultima resposta da IA tambem vale
    ditos = valores_permitidos(
        estado.valores_ditos, valores_da_resposta(estado.ultima_resposta_ia or "")
    )
    return valores_permitidos(
        _valores_das_ferramentas(resultados),
        ditos - do_desconto,
        estado.valores_do_cliente,
        [] if ficha is None else [ficha.valor],
        *(valores_no_json(dados) for dados in limpos),
        do_cliente,
        _valores_do_perfil(ctx),
    )


def _brl(valor: Decimal) -> str:
    return f"R$ {valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _ultima_reserva(resultados: Sequence[dict[str, Any]]) -> str | None:
    """A `frase_reserva` da ultima ferramenta do turno que a devolveu (sem erro), em qualquer nivel
    do resultado (a da estimativa da troca vem dentro de `estimativa_troca`)."""
    achada: str | None = None
    for r in resultados:
        if r.get("erro"):
            continue
        achada = frase_reserva_em(r.get("saida")) or achada
    return achada


def _pergunta_final(texto: str, permitidos: frozenset[Decimal]) -> str | None:
    """A ultima pergunta de verdade do texto da IA, se ela mesma nao traz valor sem origem."""
    for pergunta in reversed(perguntas_da_resposta(texto)):
        if e_pergunta_de_cumprimento(pergunta):
            continue
        return None if valores_sem_origem(pergunta, permitidos) else pergunta
    return None


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    """Grava os valores que o cliente disse neste turno (maximo 20, os mais recentes)."""
    novos = [f"{v:.2f}" for fala in ctx.textos for v in valores_do_cliente(fala)]
    if not novos:
        return ResultadoEntrada(estado=estado)
    juntos = [v for v in estado.valores_do_cliente if v not in novos] + list(dict.fromkeys(novos))
    gravados = tuple(juntos[-MAX_VALORES_DO_CLIENTE:])
    if gravados == estado.valores_do_cliente:
        return ResultadoEntrada(estado=estado)
    return ResultadoEntrada(estado=replace(estado, valores_do_cliente=gravados))


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador: a nota de reescrita quando a resposta traz valor sem origem."""
    if not texto.strip():
        return None
    sem_origem = valores_sem_origem(texto, _permitidos(ctx, estado, resultados))
    if not sem_origem:
        return None
    citados = ", ".join(_brl(v) for v in sem_origem)
    certos = sorted(_valores_das_ferramentas(resultados))[:_MAX_NA_NOTA]
    if certos:
        orientacao = (
            "use só os valores que as ferramentas devolveram neste turno, exatos e sem "
            "arredondar: " + ", ".join(_brl(v) for v in certos)
        )
    else:
        orientacao = (
            "não cite valor que nenhuma ferramenta devolveu: chame a ferramenta do preço ou "
            "diga que o vendedor confirma o valor"
        )
    return (
        f"a sua resposta traz {citados}, valor que não veio de nenhuma ferramenta nem foi dito "
        f"pelo cliente. Corrija: {orientacao}"
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    """Saida: o texto que vai sair ainda tem valor sem origem? Reserva da ferramenta (com a
    pergunta da IA) ou, sem reserva, tira as frases do valor. Mensagem pronta nunca e tocada."""
    if not texto.strip() or e_mensagem_pronta(texto, resultados):
        return SaidaProcessada(texto=texto)
    permitidos = _permitidos(ctx, estado, resultados)
    if not valores_sem_origem(texto, permitidos):
        return SaidaProcessada(texto=texto)
    reserva = _ultima_reserva(resultados)
    if reserva is not None:
        pergunta = None if perguntas_da_resposta(reserva) else _pergunta_final(texto, permitidos)
        novo = reserva if pergunta is None else f"{reserva} {pergunta}"
    else:
        novo = sem_frases(texto, frases_com_valor_sem_origem(texto, permitidos))
    if novo == texto:
        return SaidaProcessada(texto=texto)
    return SaidaProcessada(texto=novo, eventos=((EVENTO, {"tipo": TIPO}),))
