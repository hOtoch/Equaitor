"""Contagem dos pedidos de preco (feita pelo CODIGO, nunca pelo LLM) e o aviso para consultar.

Cada mensagem do cliente em que `pede_preco` e verdadeira soma 1 em `pedidos_de_preco` (metrica) e
em `pedidos_sem_valor` (spec 059: a 2a vez que ele pede o preco do mesmo aparelho libera o valor,
mesmo sem a data; a `consultar_preco` zera quando o valor exato sai e recomeca com outro modelo).
A nota vai para a mensagem de estado do turno: no 1o pedido manda reconhecer e seguir o objetivo,
a partir do 2o manda chamar a ferramenta, que decide o que sai (capacidade, data, condicao e cor).

Spec 026 (caso real de 2026-12-11): o pedido nao se perde. Quem liga e apaga `preco_pendente` e
o gancho de saida `preco_pedido` (liga quando a `consultar_preco` bloqueia ou pede a cor; revisao
do PR #433); aqui, com a pendencia e sem novo "quanto fica?", a mesma nota volta com o aviso de
que o cliente ja pediu, ate o valor sair.
"""

from __future__ import annotations

from dataclasses import replace

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.preco_aparelho import libera_no_segundo_pedido, pede_preco

_SO_DE_CELULAR = (
    " Isto vale para o preço de um celular: preço de acessório, conserto ou outro produto é "
    "`chamar_vendedor` com 'fora_de_celular', sem consultar preço."
)
_NOTA = (
    "O cliente pediu o preço: reconheça o pedido com as suas palavras (sem citar valor) e siga o "
    "objetivo do turno. Chame `consultar_preco` com o que ele já disse e escreva o preço com os "
    "dados que ela devolver. "
    "Quem decide é a ferramenta: sem capacidade, sem a condição ou sem a data da compra ela "
    "devolve o que falta, sem valores; se a cor muda o valor, a lista de cores."
) + _SO_DE_CELULAR
_NOTA_SEGUNDO_PEDIDO = (
    "O cliente pediu o preço de novo: chame `consultar_preco` com o que ele já disse, o valor "
    "sai agora, mesmo sem a data da compra; escreva o preço com os dados que ela devolver (se "
    'faltar capacidade, condição ou cor, vem o "a partir de"). Se for outro aparelho, a '
    "ferramenta decide."
) + _SO_DE_CELULAR


def _nota(estado: EstadoAtendimento) -> str:
    return _NOTA_SEGUNDO_PEDIDO if libera_no_segundo_pedido(estado.pedidos_sem_valor) else _NOTA


async def processar(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    pedidos = sum(1 for texto in ctx.textos if pede_preco(texto))
    if pedidos == 0:
        if estado.preco_pendente:
            nota = f"O cliente pediu o preço antes e ainda não recebeu: {_nota(estado)}"
            return ResultadoEntrada(estado=estado, notas=(nota,))
        return ResultadoEntrada(estado=estado)
    novo = replace(
        estado,
        pedidos_de_preco=estado.pedidos_de_preco + pedidos,
        pedidos_sem_valor=estado.pedidos_sem_valor + pedidos,
    )
    return ResultadoEntrada(estado=novo, notas=(_nota(novo),))
