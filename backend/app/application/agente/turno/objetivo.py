"""Objetivo do turno (spec 052): a situacao que alimenta o decisor e o verificador da resposta.

Caso real de 2026-12-17: a busca no estoque mandou "terminar com uma pergunta" e o gancho do nome
mandou perguntar o nome; a IA juntou as duas ("Como posso te chamar e quer conferir esse modelo?").
Agora UM ponto escolhe o passo do turno (`domain/proximo_passo.decidir`); este modulo faz as duas
pontas no turno:

- `montar_situacao`: junta o que o turno sabe (ficha, nome, ritmo da voz, assuntos ignorados, os
  candidatos dos ganchos e das ferramentas) na `SituacaoTurno` do decisor;
- `falta`: o verificador (spec 017) do objetivo final da rodada. Sem a pergunta que o objetivo
  cobra, ou com pergunta onde ele a proibe, a IA reescreve a resposta uma vez. O codigo NUNCA cola
  nem corta a pergunta (a colagem da spec 016 acabou): se a reescrita nao resolver, a resposta sai
  como a IA escreveu e o turno grava o evento `objetivo_nao_cumprido`.

O verificador le o objetivo em `ContextoTurno.objetivo`, posto pelo laco do turno.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Final

from app.application.agente.estado import EstadoAtendimento, estilo_da_resposta
from app.application.agente.turno.tipos import ContextoTurno
from app.domain.abertura import e_pergunta_de_cumprimento
from app.domain.estilo import EstiloTurno
from app.domain.ficha import Pendencia
from app.domain.nome_cliente import primeiro_nome_do_perfil
from app.domain.perfil_atendimento import Ritmo
from app.domain.pergunta_pendente import e_despedida
from app.domain.perguntas_resposta import (
    e_pergunta_do_cliente,
    mais_de_uma_pergunta,
    perguntas_da_resposta,
    tem_interrogacao,
)
from app.domain.proximo_passo import (
    Candidato,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    SituacaoTurno,
)
from app.domain.repeticao import (
    AssuntoPergunta,
    ignoradas,
    podem_ser_perguntados_de_novo,
)

EVENTO_NAO_CUMPRIDO: Final = "objetivo_nao_cumprido"

SEM_PERGUNTA: Final = "sem_pergunta"
DUAS_PERGUNTAS: Final = "duas_perguntas"
PERGUNTA_PROIBIDA: Final = "pergunta_proibida"

_ASSUNTO_DA_PENDENCIA: Final[dict[Pendencia, AssuntoPergunta]] = {
    Pendencia.APARELHO_CAPACIDADE: AssuntoPergunta.CAPACIDADE,
    Pendencia.ESTOQUE_CONFIRMADO: AssuntoPergunta.COR,
    Pendencia.TEM_TROCA: AssuntoPergunta.TROCA,
    Pendencia.USADO_TELA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_TRASEIRA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_CARCACA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.USADO_BATERIA: AssuntoPergunta.ESTADO_USADO,
    Pendencia.DATA_COMPRA: AssuntoPergunta.DATA,
    Pendencia.PAGAMENTO_TIPO: AssuntoPergunta.PAGAMENTO,
    Pendencia.PAGAMENTO_PARCELAS: AssuntoPergunta.PARCELAS,
}
_FERRAMENTAS_QUE_ENCERRAM: Final = {
    "chamar_vendedor": MotivoSemPergunta.HANDOFF,
    "fechar_acordo": MotivoSemPergunta.ACORDO,
}


# --- a situacao do turno ----------------------------------------------------------------------


def _assuntos_ignorados(
    ctx: ContextoTurno, estado: EstadoAtendimento
) -> frozenset[AssuntoPergunta]:
    anteriores: list[AssuntoPergunta] = []
    for valor in estado.perguntas_anteriores:
        try:
            anteriores.append(AssuntoPergunta(valor))
        except ValueError:
            continue  # estado antigo com assunto que nao existe mais
    ignorados = ignoradas(anteriores, ctx.textos)
    # spec 023: capacidade e data travam o preco; quem pede o preco ouve de novo o que falta
    de_novo = podem_ser_perguntados_de_novo(ignorados, ctx.textos)
    return frozenset(a for a in ignorados if a not in de_novo)


def pendencias_a_pular(ctx: ContextoTurno, estado: EstadoAtendimento) -> frozenset[Pendencia]:
    """As pendencias cujo assunto o cliente ignorou neste turno (spec 010): o decisor pula."""
    ignorados = _assuntos_ignorados(ctx, estado)
    return frozenset(p for p, a in _ASSUNTO_DA_PENDENCIA.items() if a in ignorados)


def _estilo_do_estado(estado: EstadoAtendimento) -> EstiloTurno | None:
    """O estilo do turno que o `registro` gravou no estado (tom, emoji e fonte)."""
    fonte, tom, emoji = estilo_da_resposta(estado)
    if fonte is None or tom is None or emoji is None:
        return None
    return EstiloTurno(tom=tom, emoji=emoji, fonte=fonte, espelha_vocativo=False)


def _candidatos_de_parada(ctx: ContextoTurno, estado: EstadoAtendimento) -> tuple[Candidato, ...]:
    """Os casos em que o turno nao pergunta, lidos do estado: handoff, acordo e despedida."""
    achados: list[Candidato] = []
    if estado.handoff_solicitado:
        achados.append(
            Candidato(Passo.NENHUM, "handoff", motivo=MotivoSemPergunta.HANDOFF),
        )
    if estado.acordo is not None:
        achados.append(Candidato(Passo.NENHUM, "acordo", motivo=MotivoSemPergunta.ACORDO))
    if e_despedida(ctx.textos):
        achados.append(Candidato(Passo.NENHUM, "despedida", motivo=MotivoSemPergunta.DESPEDIDA))
    return tuple(achados)


def candidato_da_ferramenta(nome: str, *, erro: bool) -> Candidato | None:
    """`chamar_vendedor` e `fechar_acordo` bem-sucedidos encerram a rodada: nada de pergunta."""
    motivo = _FERRAMENTAS_QUE_ENCERRAM.get(nome)
    if motivo is None or erro:
        return None
    return Candidato(Passo.NENHUM, nome, motivo=motivo)


def candidato_do_estado(dados: dict[str, Any] | None) -> Candidato | None:
    """O passo adiado que o estado guarda (`passo_adiado`) como candidato; estado antigo, ou com
    passo que nao existe mais, devolve None."""
    if not dados:
        return None
    try:
        passo = Passo(dados["passo"])
    except (KeyError, ValueError):
        return None
    detalhe = {str(k): str(v) for k, v in (dados.get("detalhe") or {}).items()}
    return Candidato(passo, str(dados.get("origem", "adiado")), detalhe)


def candidato_para_o_estado(c: Candidato | None) -> dict[str, Any] | None:
    """Inverso de `candidato_do_estado`: o que o estado guarda do passo adiado."""
    if c is None:
        return None
    return {"passo": c.passo.value, "origem": c.origem, "detalhe": dict(c.detalhe)}


def _pergunta_livre(
    ctx: ContextoTurno, estado: EstadoAtendimento, candidatos: Sequence[Candidato]
) -> bool:
    """Spec 066: o cliente perguntou ou so comentou, a resposta anterior da IA teve pergunta (a
    pergunta opcional vale uma resposta seguida) e o passo nao e o do preco travado pela data.

    Com a ficha mudando no turno (informacao nova), so o "?" conta como pergunta do cliente: "e
    pra trabalho" e "quanto antes melhor" abrem com palavra de pergunta mas sao resposta
    (EQ-517)."""
    if not perguntas_reais(estado.ultima_resposta_ia or ""):
        return False
    inicio = ctx.ficha_no_inicio
    nada_novo = inicio is not None and inicio == estado.ficha
    ficha_mudou = inicio is not None and not nada_novo
    pergunta = tem_interrogacao if ficha_mudou else e_pergunta_do_cliente
    perguntou = any(pergunta(t) for t in ctx.textos)
    if not (perguntou or nada_novo):
        return False
    do_passo = candidatos[-1] if candidatos else candidato_do_estado(estado.passo_adiado)
    return do_passo is None or do_passo.detalhe.get("motivo") != "preco"


def montar_situacao(
    ctx: ContextoTurno, estado: EstadoAtendimento, candidatos: Sequence[Candidato]
) -> SituacaoTurno:
    """A `SituacaoTurno` do decisor. `candidatos`: o que os ganchos `antes` e as ferramentas
    souberam, na ordem em que chegaram (vale o ultimo); os casos de parada (handoff, acordo e
    despedida) saem do estado e das falas deste turno."""
    nome_conhecido = bool(estado.nome_cliente) or (
        primeiro_nome_do_perfil(ctx.nome_perfil) is not None
    )
    return SituacaoTurno(
        ficha=estado.ficha,
        nome_conhecido=nome_conhecido,
        nome_perguntado=estado.nome_perguntado,
        ritmo=ctx.voz.respostas.ritmo if ctx.voz is not None else Ritmo.DIRETO,
        uso_perguntado=estado.uso_perguntado,
        pular=pendencias_a_pular(ctx, estado),
        formas_aceitas=ctx.formas_aceitas,
        estilo=_estilo_do_estado(estado),
        candidatos=(*_candidatos_de_parada(ctx, estado), *candidatos),
        adiado=candidato_do_estado(estado.passo_adiado),
        estoque_consultado=estado.estoque_consultado,
        proposta_apresentada=estado.proposta_apresentada,
        acordo=estado.acordo is not None,
        pedido_confirmado=estado.pedido_confirmado,
        pedido_pendente=estado.pedido_antes_do_nome,
        pergunta_livre=_pergunta_livre(ctx, estado, candidatos),
    )


def origem_do_objetivo(objetivo: Objetivo, candidatos: Sequence[Candidato]) -> str:
    """De onde veio o passo (rastro): o ultimo candidato do mesmo passo, ou a regra do decisor."""
    for c in reversed(candidatos):
        if c.passo is objetivo.passo and (objetivo.passo is not Passo.NENHUM or c.motivo):
            return c.origem
    if objetivo.passo is Passo.NENHUM:
        return "nenhum"
    return objetivo.passo.value if objetivo.passo in (Passo.NOME, Passo.USO) else "ficha"


# --- o verificador ----------------------------------------------------------------------------


def perguntas_reais(texto: str) -> list[str]:
    """As perguntas da resposta, sem o cumprimento curto ("tudo bem?"), que e cortesia."""
    return [p for p in perguntas_da_resposta(texto) if not e_pergunta_de_cumprimento(p)]


def falta_do_objetivo(objetivo: Objetivo, texto: str) -> str | None:
    """O que a resposta nao cumpriu do objetivo (`SEM_PERGUNTA`, `PERGUNTA_PROIBIDA` ou
    `DUAS_PERGUNTAS`); None se cumpriu. Confere so a quantidade de perguntas, nao as palavras."""
    if not texto.strip():
        return None
    reais = perguntas_reais(texto)
    if objetivo.proibe_pergunta and reais:
        return PERGUNTA_PROIBIDA
    if objetivo.cobra_pergunta and not reais:  # com a pergunta opcional, nao cobra
        return SEM_PERGUNTA
    if mais_de_uma_pergunta(texto):
        return DUAS_PERGUNTAS
    return None


def _nota_sem_pergunta(objetivo: Objetivo) -> str:
    return (
        "a resposta não termina com uma pergunta e ainda falta algo no atendimento. Termine com "
        f'uma única pergunta, com as suas palavras, sobre isto: "{objetivo.pergunta_modelo}"'
    )


def _nota_pergunta_proibida() -> str:
    return (
        "a resposta tem uma pergunta, mas agora não se pergunta nada ao cliente. Reescreva sem "
        "nenhuma pergunta, mantendo o resto do que já disse"
    )


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017): a nota do que a resposta nao cumpriu do objetivo do turno (pergunta
    que faltou ou pergunta onde ela e proibida); a IA reescreve a resposta, uma vez. A contagem
    de perguntas a mais e do verificador `uma_pergunta`."""
    objetivo = ctx.objetivo
    if objetivo is None:
        return None
    achada = falta_do_objetivo(objetivo, texto)
    if achada == SEM_PERGUNTA:
        return _nota_sem_pergunta(objetivo)
    if achada == PERGUNTA_PROIBIDA:
        return _nota_pergunta_proibida()
    return None
