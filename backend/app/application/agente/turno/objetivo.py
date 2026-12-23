"""Objetivo do turno (spec 052): a situacao que alimenta o decisor e o verificador da resposta.

Caso real de 2026-12-17: a busca no estoque mandou "terminar com uma pergunta" e o gancho do nome
mandou perguntar o nome; a IA juntou as duas ("Como posso te chamar e quer conferir esse modelo?").
Agora UM ponto escolhe o passo do turno (`domain/proximo_passo.decidir`); este modulo faz as duas
pontas no turno:

- `montar_situacao`: junta o que o turno sabe (ficha, nome, ritmo da voz, assuntos ignorados, os
  candidatos dos ganchos e das ferramentas) na `SituacaoTurno` do decisor;
- `falta`: o verificador (spec 017) do objetivo final da rodada. Sem a pergunta que o objetivo
  cobra, com pergunta onde ele a proibe, ou (spec 067) com pergunta sobre um assunto livre que nao
  e o preferido nem uma das alternativas, a IA reescreve a resposta uma vez. O codigo NUNCA cola
  nem corta a pergunta (a colagem da spec 016 acabou): se a reescrita nao resolver, a resposta sai
  como a IA escreveu e o turno grava o evento `objetivo_nao_cumprido`.

O verificador le o objetivo em `ContextoTurno.objetivo`, posto pelo laco do turno.

Spec 067 (EQ-522): o conjunto permitido e {preferido} + alternativas. `assuntos_da_pergunta` (so
palavras) reconhece os assuntos da ULTIMA pergunta real da resposta; assunto nao reconhecido passa.
Spec 068 (EQ-525): a pergunta com mais de um assunto passa se algum esta no conjunto. A
checagem so age onde o classificador nao se confunde:

- o preferido e um passo livre (`PASSOS_LIVRES`). Nos passos fixos a pergunta da IA traz palavras
  de outro assunto: `DATA_RETORNO` ("Quando posso voltar a falar com voce?" casaria DATA), o
  `ENTREGA`/`FICHA_CORRETA` ("dia", "cor"), `USADO_CAPACIDADE` ("capacidade do seu usado"), as
  opcoes do estoque ("o preto de 256 GB ou o azul?"). Neles a ordem ja vem das travas do decisor;
- nao ha mensagem pronta (o laco nunca a confere) nem pergunta proibida (`PERGUNTA_PROIBIDA`);
- o assunto nao foi trazido pelo proprio cliente nas falas do turno: se ele perguntou da troca, a
  IA responder e perguntar da troca nao e fugir do passo.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

from app.application.agente.aceite import aceita_oferta
from app.application.agente.estado import (
    EstadoAtendimento,
    estilo_da_resposta,
    forma_da_ficha,
    quer_a_que_nao_ha,
)
from app.application.agente.ferramentas.estoque import ORIGEM_DA_RECUSA
from app.application.agente.turno.cor_mais_barata import cor_em_duvida, pergunta_da_cor
from app.application.agente.turno.tipos import ContextoTurno
from app.application.agente.turno.visita import cita_o_dia, pede_a_visita
from app.domain.abertura import e_pergunta_de_cumprimento
from app.domain.assunto_pergunta import assuntos_da_pergunta
from app.domain.estilo import EstiloTurno
from app.domain.ficha import Pendencia, pendencias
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
    DUAS_CORES,
    PASSOS_LIVRES,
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
from app.domain.visita import visita_em_aberto

EVENTO_NAO_CUMPRIDO: Final = "objetivo_nao_cumprido"

SEM_PERGUNTA: Final = "sem_pergunta"
DUAS_PERGUNTAS: Final = "duas_perguntas"
PERGUNTA_PROIBIDA: Final = "pergunta_proibida"
FORA_DO_CONJUNTO: Final = "fora_do_conjunto"
SEM_A_COR: Final = "sem_a_cor"

_ASSUNTO_EM_PALAVRAS: Final[dict[Passo, str]] = {
    Passo.NOME: "o nome do cliente",
    Passo.USO: "o uso do aparelho",
    Passo.DATA: "a data da compra",
    Passo.CAPACIDADE: "a capacidade",
    Passo.CONDICAO: "novo ou seminovo",
    Passo.COR: "a cor",
    Passo.TROCA: "a troca",
    Passo.PAGAMENTO_TIPO: "a forma de pagamento",
}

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
    if estado.capacidade_perguntada is not None:
        # spec 078: "essa capacidade serve?" continua ate o cliente responder
        de_novo = (*de_novo, AssuntoPergunta.CAPACIDADE)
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


def candidato_da_ferramenta(
    nome: str, *, erro: bool, resultado: Mapping[str, Any] | None = None
) -> Candidato | None:
    """`chamar_vendedor` e `fechar_acordo` bem-sucedidos encerram a rodada: nada de pergunta. Menos
    quando o resultado diz que a conversa segue com a IA (spec 080: o atendente so foi avisado)."""
    motivo = _FERRAMENTAS_QUE_ENCERRAM.get(nome)
    if motivo is None or erro or (resultado or {}).get("conversa_segue_com_voce"):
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


def _preco_dito(estado: EstadoAtendimento) -> bool:
    """Spec 067: o preco ja saiu ao cliente. O sinal mais fiel do estado e `preco_mostrado` (gravado
    pelo `consultar_preco` quando o valor exato vai para a resposta; o turno do preco ja conta, a
    troca e o pagamento sao a pergunta natural logo depois dele) ou a proposta apresentada.
    `valores_ditos` nao serve: guarda qualquer R$ dito, tambem o orcamento do cliente repetido."""
    return estado.preco_mostrado is not None or estado.proposta_apresentada


def _dia_da_visita_dito(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    """O dia esta na fala, ou na data da compra de hoje em diante (a de uma visita passada nao
    conta), ou a hora ja foi perguntada (so se pergunta com o dia dito)."""
    data = estado.ficha.data_prevista_compra
    return (
        cita_o_dia(ctx.textos)
        or (data is not None and data >= ctx.hoje)
        or estado.hora_visita_perguntada
    )


def montar_situacao(
    ctx: ContextoTurno, estado: EstadoAtendimento, candidatos: Sequence[Candidato]
) -> SituacaoTurno:
    """A `SituacaoTurno` do decisor. `candidatos`: o que os ganchos `antes` e as ferramentas
    souberam, na ordem em que chegaram (vale o ultimo); os casos de parada (handoff, acordo e
    despedida) saem do estado e das falas deste turno."""
    nome_conhecido = bool(estado.nome_cliente) or (
        primeiro_nome_do_perfil(ctx.nome_perfil) is not None
    )
    # spec 073: no turno do pedido de visita (ou quando a `marcar_visita` pede a hora ou outro
    # horario) a pergunta do dia e da hora e cobrada, mesmo que o cliente tenha perguntado algo
    combina_a_visita = not estado.pedido_confirmado and (
        pede_a_visita(ctx.textos) or any(c.passo is Passo.HORARIO_VISITA for c in candidatos)
    )
    # spec 077: "qual das duas cores?" vale so enquanto a duvida existe (o aparelho confirmado
    # nesta rodada a encerra). Vinda do gancho ou da ferramenta ela e cobrada (o "sim" nao muda a
    # ficha, mas a pergunta nao e opcional); nos outros turnos fica no lugar de "envie a ficha"
    adiado = candidato_do_estado(estado.passo_adiado)
    duvida = cor_em_duvida(estado)
    if duvida is None:
        candidatos = [c for c in candidatos if not c.detalhe.get(DUAS_CORES)]
        if adiado is not None and adiado.detalhe.get(DUAS_CORES):
            adiado = None
    # spec 078: no turno da recusa a oferta do parecido (ou a outra capacidade) e cobrada
    cobra = combina_a_visita or any(
        c.detalhe.get(DUAS_CORES) or c.origem == ORIGEM_DA_RECUSA for c in candidatos
    )
    if duvida is not None and not candidatos and not pendencias(estado.ficha):
        candidatos = [pergunta_da_cor(estado, duvida)]
    ficha = estado.ficha
    no_ar = estado.capacidade_perguntada
    if no_ar is not None and quer_a_que_nao_ha(no_ar, ficha.interesse):
        ficha = ficha.com_interesse(capacidade=None)  # a pedida que o modelo nao tem nao a resolve
    return SituacaoTurno(
        ficha=ficha,
        nome_conhecido=nome_conhecido,
        nome_perguntado=estado.nome_perguntado,
        ritmo=ctx.voz.respostas.ritmo if ctx.voz is not None else Ritmo.DIRETO,
        uso_perguntado=estado.uso_perguntado,
        pular=pendencias_a_pular(ctx, estado),
        formas_aceitas=ctx.formas_aceitas,
        estilo=_estilo_do_estado(estado),
        candidatos=(*_candidatos_de_parada(ctx, estado), *candidatos),
        adiado=adiado,
        estoque_consultado=estado.estoque_consultado,
        oferta_no_ar=estado.oferta is not None,
        oferta_aceita=_oferta_aceita(ctx, estado),
        ficha_mostrada=estado.confirmacao is not None,
        acordo=estado.acordo is not None,
        pedido_confirmado=estado.pedido_confirmado,
        pedido_pendente=estado.pedido_antes_do_nome,
        pergunta_livre=not cobra and _pergunta_livre(ctx, estado, candidatos),
        preco_dito=_preco_dito(estado),
        visita_pedida=estado.visita_pedida,
        visita_marcada=visita_em_aberto(estado.visita, ctx.hoje),
        dia_da_visita_dito=_dia_da_visita_dito(ctx, estado),
        hora_visita_perguntada=estado.hora_visita_perguntada,
        capacidade_perguntada=estado.capacidade_perguntada,
    )


def _oferta_aceita(ctx: ContextoTurno, estado: EstadoAtendimento) -> bool:
    """O cliente aceitou, nesta fala, o valor oferecido (spec 077): o objetivo passa a ser chamar a
    proposta, que devolve a ficha."""
    if estado.oferta is None:
        return False
    return aceita_oferta("\n".join(ctx.textos), forma_da_ficha(estado))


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


def _assunto_fora_do_conjunto(
    objetivo: Objetivo, reais: Sequence[str], textos_do_cliente: Sequence[str]
) -> Passo | None:
    """O assunto livre da ultima pergunta real que justifica a reescrita (spec 068): so quando
    NENHUM assunto citado esta no conjunto (preferido ou alternativas) e algum dos citados nao foi
    trazido pelo cliente. Devolve o primeiro desses; None se a pergunta passa."""
    if objetivo.passo not in PASSOS_LIVRES or not reais:
        return None
    citados = assuntos_da_pergunta(reais[-1])
    if not citados:
        return None
    permitidos = {objetivo.passo, *(a.passo for a in objetivo.alternativas)}
    if any(c in permitidos for c in citados):
        return None
    do_cliente = {a for t in textos_do_cliente for a in assuntos_da_pergunta(t)}
    fora = [c for c in citados if c not in do_cliente]  # o que o cliente trouxe e natural
    return fora[0] if fora else None


def assunto_escolhido(objetivo: Objetivo, texto: str) -> Passo | None:
    """O assunto da ultima pergunta real da resposta que vale como perguntado (spec 067/068): o
    preferido, se a pergunta o cita; senao a primeira alternativa citada; None sem pergunta, sem
    assunto reconhecido ou fora do conjunto, e com preferido fixo (so os passos livres tem
    conjunto)."""
    if objetivo.passo not in PASSOS_LIVRES:
        return None
    reais = perguntas_reais(texto)
    citados = assuntos_da_pergunta(reais[-1]) if reais else ()
    if objetivo.passo in citados:
        return objetivo.passo
    alternativas = {a.passo for a in objetivo.alternativas}
    return next((c for c in citados if c in alternativas), None)


def passo_perguntado(objetivo: Objetivo, texto: str) -> Passo:
    """O passo que a resposta de fato perguntou: a alternativa escolhida, se houver; senao o
    preferido. E o que ganha a marca de "perguntado" (nome, uso) no fim do turno: a alternativa de
    nome ou uso perguntada nao volta como alternativa no turno seguinte."""
    escolhido = assunto_escolhido(objetivo, texto)
    return escolhido if escolhido is not None else objetivo.passo


def _pergunta_das_duas_cores(objetivo: Objetivo, reais: Sequence[str]) -> bool:
    """A pergunta fala da cor, pela palavra ou pelo nome de uma das duas ("Vamos prosseguir com essa
    oferta?" nao diz de qual)."""
    pergunta = " ".join(reais).casefold()
    nomes = [c.strip().casefold() for c in objetivo.detalhe.get("cores", "").split(",")]
    return Passo.COR in assuntos_da_pergunta(pergunta) or any(n and n in pergunta for n in nomes)


def falta_do_objetivo(
    objetivo: Objetivo, texto: str, textos_do_cliente: Sequence[str] = ()
) -> str | None:
    """O que a resposta nao cumpriu do objetivo (`SEM_PERGUNTA`, `PERGUNTA_PROIBIDA`,
    `DUAS_PERGUNTAS`,
    `FORA_DO_CONJUNTO` da spec 067 ou `SEM_A_COR` da 077); None se cumpriu. Confere a quantidade de
    perguntas e o assunto reconhecido da pergunta (so com passo livre e assunto que o cliente nao
    trouxe), nao as palavras. `textos_do_cliente`: as falas do turno."""
    if not texto.strip():
        return None
    reais = perguntas_reais(texto)
    if objetivo.proibe_pergunta and reais:
        return PERGUNTA_PROIBIDA
    if objetivo.cobra_pergunta and not reais:  # com a pergunta opcional, nao cobra
        return SEM_PERGUNTA
    if mais_de_uma_pergunta(texto):
        return DUAS_PERGUNTAS
    if _assunto_fora_do_conjunto(objetivo, reais, textos_do_cliente) is not None:
        return FORA_DO_CONJUNTO
    if (
        objetivo.cobra_pergunta
        and objetivo.detalhe.get(DUAS_CORES)
        and not _pergunta_das_duas_cores(objetivo, reais)
    ):
        return SEM_A_COR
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


def _nota_fora_do_conjunto(objetivo: Objetivo, assunto: Passo) -> str:
    permitidos = [objetivo.passo, *(a.passo for a in objetivo.alternativas)]
    em_palavras = " ou ".join(_ASSUNTO_EM_PALAVRAS[p] for p in permitidos)
    return (
        f"a sua pergunta é sobre {_ASSUNTO_EM_PALAVRAS[assunto]}, que ainda não é a hora. "
        f"Faça uma única pergunta, sobre {em_palavras}, e mantenha o resto do que já disse"
    )


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017): a nota do que a resposta nao cumpriu do objetivo do turno (pergunta
    que faltou, pergunta onde ela e proibida ou, spec 067, pergunta sobre um assunto livre fora do
    conjunto permitido); a IA reescreve a resposta, uma vez. A contagem de perguntas a mais e do
    verificador `uma_pergunta`."""
    objetivo = ctx.objetivo
    if objetivo is None:
        return None
    achada = falta_do_objetivo(objetivo, texto, ctx.textos)
    if achada == SEM_PERGUNTA:
        return _nota_sem_pergunta(objetivo)
    if achada == PERGUNTA_PROIBIDA:
        return _nota_pergunta_proibida()
    if achada == SEM_A_COR:
        return (
            "a sua pergunta não diz a cor, e falta saber com qual das duas o cliente fica. Faça "
            f'uma única pergunta, sobre isto: "{objetivo.pergunta_modelo}"'
        )
    if achada == FORA_DO_CONJUNTO:
        assunto = _assunto_fora_do_conjunto(objetivo, perguntas_reais(texto), ctx.textos)
        return None if assunto is None else _nota_fora_do_conjunto(objetivo, assunto)
    return None
