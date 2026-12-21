"""Ferramenta `marcar_visita`: o cliente vai a loja ver o aparelho ou fechar la (spec 073, EQ-561).

Caso real de 2026-12-21: "eu vou dar uma olhada amanha as 15 ok". A IA chamou `agendar_retirada`,
que recusou (o pedido nao estava confirmado), e a visita nao ficou registrada: o vendedor nao foi
avisado e o aparelho de interesse nao entrou na ficha. Aqui o CODIGO valida o dia e a hora com a
grade da loja (`domain/visita`), grava a visita no estado, poe o dia dela como data da compra e
deixa o aviso ao vendedor pendente (o fim da rodada avisa, sem transferir; o lead vai para "com o
vendedor" porque a visita marcada conta como handoff no kanban). Remarcar e desmarcar passam pela
mesma ferramenta. O lembrete e do cron (T4), calculado aqui por `momento_do_lembrete`.

Nao e a retirada de um pedido confirmado: com a ficha aceita, quem combina o dia e a hora e o
`agendar_retirada`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from datetime import date, datetime
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.config.modelos import PerfilLoja
from app.application.estoque import EstoqueIndisponivel
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import Condicao
from app.domain.evidencia import Assunto, fala_cita
from app.domain.horario_loja import GradeLoja, texto_do_horario
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade
from app.domain.visita import (
    PeriodoVisita,
    RecusaVisita,
    Visita,
    momento_do_lembrete,
    validar_visita,
    visita_em_aberto,
)

from ._comum import (
    Ferramenta,
    _bool_opcional,
    _objeto,
    _Saida,
    _texto_opcional,
    _txt,
)
from .estoque import _informada
from .retirada import _agora_local, _data, _dia_da_retirada, _hora, _hora_curta

_MOTIVOS_DA_RECUSA = {
    "passado": "Esse dia e horário já passaram.",
    "loja_fechada": "A loja está fechada nesse dia.",
    "fora_do_horario": "Esse horário está fora do horário de funcionamento da loja.",
    "longe_demais": "A data está longe demais para marcar a visita.",
}

_PASSO_DA_VISITA = Candidato(Passo.HORARIO_VISITA, "marcar_visita")
_PASSO_DO_DIA_DITO = Candidato(Passo.HORARIO_VISITA, "marcar_visita", {"dia_dito": "sim"})

# --- prova: o cliente disse o dia, a hora, o periodo ou que desistiu -----------------------------

_HORA_NA_FALA = re.compile(
    r"\b\d{1,2} ?(h|hs|hr|hrs|horas?)\b|\b\d{1,2}:\d{2}\b|\bas \d{1,2}\b|\bmeio[- ]?dia\b"
    r"|\bmeia[- ]?noite\b"
)
_PERIODO_NA_FALA = re.compile(r"\b(manha|tarde|noite)\b")
_DESISTE_NA_FALA = re.compile(
    r"desmarc|cancel|nao vou mais|nao vou (poder|conseguir|ir|passar)|nao (consigo|posso) "
    r"(mais )?(ir|passar|aparecer)|deixa pra outro dia|deixa para outro dia|nao vai dar"
    r"|nao da (pra|para) (eu )?(ir|passar)"
    r"|(?<!nao )(?<!nao vou )\bdesist(i|o|ir|imos)\b"
    # "nao quero mais" so no fim da oracao ou sobre a ida/compra ("nao quero mais nada alem" nao)
    r"|nao quero mais(?= *($|[,.!?;]|(de )?(ir|passar|visitar|marcar|comprar|a visita|obrigad)))"
)
_NUMERO_NA_FALA = re.compile(
    r"\d|\b(duas|tres|quatro|cinco|seis|sete|oito|nove|dez|onze|doze|treze|quatorze|catorze|"
    r"quinze|dezesseis|dezessete|dezoito|dezenove|vinte)\b"
)


def _sem_acento(texto: str) -> str:
    base = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in base if not unicodedata.combining(c))


def _cita_a_visita(fala: str) -> bool:
    """A fala cita o dia, a hora ou o periodo (o cliente disse quando vai)."""
    normal = _sem_acento(fala)
    return (
        fala_cita(Assunto.DATA, fala)
        or _HORA_NA_FALA.search(normal) is not None
        or _PERIODO_NA_FALA.search(normal) is not None
    )


def _desistiu(fala: str) -> bool:
    return _DESISTE_NA_FALA.search(_sem_acento(fala)) is not None


def _responde_a_hora(entrada: dict[str, Any], estado: EstadoAtendimento, fala: str) -> bool:
    """A fala responde ao pedido de hora (EQ-559): "nao sei" ou "qualquer hora" nao citam a visita,
    mas provam que ela fica no dia (ou periodo) ja dito. So com o mesmo dia que o `falta_hora`
    guardou, sem desistencia, e com hora so se o cliente disse um numero."""
    if not estado.hora_visita_perguntada or _desistiu(fala):
        return False
    dia = estado.ficha.data_prevista_compra
    if dia is None or _data(entrada) != dia:
        return False
    if _texto_opcional(entrada, "hora") is None:
        return True
    return _NUMERO_NA_FALA.search(_sem_acento(fala)) is not None


# --- o aparelho de interesse -----------------------------------------------------------------


def _rotulo(modelo: str, capacidade_gb: int | None, cor: str | None) -> str:
    """`iPhone 16 128GB Preto`."""
    partes = [modelo]
    if capacidade_gb is not None:
        partes.append(f"{capacidade_gb}GB")
    if cor:
        partes.append(cor)
    return " ".join(partes)


def _gb(capacidade: Capacidade | None) -> int | None:
    return None if capacidade is None else int(capacidade)


async def _da_opcao_unica(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> tuple[str, str] | None:
    """`(rotulo, sku)` da opcao unica que o `consultar_estoque` ofereceu; None se nao ha, se o item
    sumiu ou se o estoque nao responde (a visita e marcada assim mesmo)."""
    if estado.oferta_unica is None:
        return None
    try:
        achado = await ctx.estoque.obter(ctx.loja_id, str(estado.oferta_unica["sku"]))
    except EstoqueIndisponivel:
        return None
    if achado is None:
        return None
    cor = achado.cor if _informada(achado) else None
    rotulo = _rotulo(achado.modelo.nome, int(achado.capacidade), cor)
    if achado.condicao is Condicao.SEMINOVO:
        rotulo += " (seminovo)"
    return rotulo, achado.sku


async def _aparelho_de_interesse(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> tuple[str | None, str | None]:
    """`(rotulo, sku)`: o aparelho confirmado no estoque; senao a opcao unica oferecida; senao o
    principal da recomendacao; senao o modelo que a ficha nomeou; senao nenhum."""
    i = estado.ficha.interesse
    if i.sku_estoque_confirmado is not None and i.modelo is not None:
        rotulo = _rotulo(i.modelo.nome, _gb(i.capacidade), i.cor)
        if i.condicao is Condicao.SEMINOVO:
            rotulo += " (seminovo)"
        return rotulo, i.sku_estoque_confirmado
    if unica := await _da_opcao_unica(estado, ctx):
        return unica
    if estado.oferecidos:
        o = estado.oferecidos[0]  # a lista e principal, acima, abaixo
        rotulo = _rotulo(str(o["modelo"]), int(o["capacidade_gb"]), o.get("cor"))
        if o.get("condicao") == Condicao.SEMINOVO.value:
            rotulo += " (seminovo)"
        return rotulo, str(o["sku"])
    if i.modelo is not None:
        return _rotulo(i.modelo.nome, _gb(i.capacidade), i.cor), None
    return None, None


# --- entrada ---------------------------------------------------------------------------------


def _periodo(entrada: dict[str, Any]) -> PeriodoVisita | None:
    texto = _texto_opcional(entrada, "periodo")
    if texto is None:
        return None
    try:
        return PeriodoVisita(_sem_acento(texto))
    except ValueError:
        raise ErroFerramenta(
            f"Período inválido: {texto!r}. Use 'manha', 'tarde' ou 'noite' (ou null)."
        ) from None


def _grade(perfil: PerfilLoja | None) -> GradeLoja | None:
    if perfil is None:
        return None
    return GradeLoja.de_mapa(perfil.horarios, perfil.horario_observacao)


def _horario_da_loja(perfil: PerfilLoja | None) -> str:
    return "" if perfil is None else texto_do_horario(perfil.horarios, perfil.horario_observacao)


def _quando(visita: Visita, hoje: date) -> str:
    dia = _dia_da_retirada(visita.data, hoje)
    if visita.hora is not None:
        return f"{dia} às {_hora_curta(visita.hora)}"
    if visita.periodo is not None:
        return f"{dia} de {visita.periodo.value}"
    return dia


def _dict_da_visita(
    visita: Visita, lembrete: datetime | None, *, aviso_pendente: bool = True
) -> dict[str, Any]:
    return {
        "data": visita.data.isoformat(),
        "hora": None if visita.hora is None else visita.hora.strftime("%H:%M"),
        "periodo": None if visita.periodo is None else visita.periodo.value,
        "aparelho": visita.aparelho,
        "sku": visita.sku,
        "lembrete_em": None if lembrete is None else lembrete.isoformat(),
        "lembrete_enviado": False,
        "cancelada": False,
        "aviso_pendente": aviso_pendente,
    }


def _mesma_visita(atual: dict[str, Any] | None, nova: Visita) -> bool:
    """A visita ja marcada e igual a pedida (dia, hora e periodo): repetir nao avisa de novo."""
    if atual is None or atual.get("cancelada"):
        return False
    hora = None if nova.hora is None else nova.hora.strftime("%H:%M")
    periodo = None if nova.periodo is None else nova.periodo.value
    return (
        atual.get("data") == nova.data.isoformat()
        and atual.get("hora") == hora
        and atual.get("periodo") == periodo
    )


# --- a ferramenta ----------------------------------------------------------------------------


def _cancelar(estado: EstadoAtendimento, fala: str | None, hoje: date) -> _Saida:
    if fala is not None and not _desistiu(fala):
        raise RecusaDeNegocio(
            "O cliente não disse, nesta mensagem, que desistiu da visita. Só desmarque se ele "
            "pedir. Não desmarque: responda o que ele perguntou e siga a conversa."
        )
    if not visita_em_aberto(estado.visita, hoje):
        # desistiu antes de marcar: o pedido de visita sai, o objetivo volta ao atendimento
        return _Saida(
            {
                "status": "sem_visita",
                "mensagem": "Não há visita marcada para desmarcar. Siga a conversa.",
            },
            replace(estado, visita_pedida=False, hora_visita_perguntada=False),
        )
    assert estado.visita is not None  # noqa: S101 (estreita o tipo)
    desmarcada = {
        **estado.visita,
        "cancelada": True,
        "lembrete_em": None,
        "aviso_pendente": True,
    }
    novo = replace(estado, visita=desmarcada, visita_pedida=False, hora_visita_perguntada=False)
    evento = {
        "tipo": "visita_cancelada",
        "data": estado.visita.get("data"),
        "hora": estado.visita.get("hora"),
    }
    return _Saida(
        {
            "status": "cancelada",
            "mensagem": (
                "Visita desmarcada e o vendedor foi avisado. Diga ao cliente que tudo bem, que a "
                "loja segue à disposição, e siga a conversa sem insistir."
            ),
        },
        novo,
        eventos=[evento],
    )


async def _marcar_visita(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    fala = ctx.fala_do_cliente
    if _bool_opcional(entrada, "cancelar"):
        return _cancelar(estado, fala, ctx.hoje)
    if (
        fala is not None
        and not _cita_a_visita(fala)
        and not _responde_a_hora(entrada, estado, fala)
    ):
        raise RecusaDeNegocio(
            "O cliente não disse o dia, a hora nem o período da visita nesta mensagem. Só chame "
            "marcar_visita com o que ele disse: não invente o dia nem a hora.",
            passo=_PASSO_DA_VISITA,
        )
    if estado.pedido_confirmado:
        raise RecusaDeNegocio(
            "O cliente já confirmou o pedido: a ida à loja é a retirada dele. Combine o dia e o "
            "horário com agendar_retirada (modo 'loja'), não com marcar_visita."
        )
    data = _data(entrada)
    if data is None:
        raise ErroFerramenta(
            "Informe a 'data' da visita (AAAA-MM-DD, convertendo 'amanhã', 'sábado' etc. a "
            "partir de hoje)."
        )
    hora = _hora(entrada)
    periodo = None if hora is not None else _periodo(entrada)

    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    aparelho, sku = await _aparelho_de_interesse(estado, ctx)
    visita = Visita(data, hora, periodo, aparelho, sku)
    valida = validar_visita(visita, _agora_local(ctx), _grade(perfil))
    if isinstance(valida, RecusaVisita):
        return _Saida(
            {
                "status": "recusada",
                "motivo": _MOTIVOS_DA_RECUSA.get(valida.motivo, valida.motivo),
                "sugestao": valida.sugestao,
                "orientacao": (
                    "Nada foi marcado. Diga ao cliente o motivo e o horário de funcionamento da "
                    "loja (sugestao); ele escolhe outro dia ou horário."
                ),
            },
            estado,
            _PASSO_DA_VISITA,
        )

    if hora is None and not estado.hora_visita_perguntada:
        # orientacao, nao falha: a visita nao e gravada e o modelo pergunta a hora (uma vez so). O
        # dia ja fica como data da compra, e a resposta do cliente vale para ele
        return _Saida(
            {
                "status": "falta_hora",
                "orientacao": (
                    "Falta a hora da visita. Se o cliente responder sem dizer a hora, chame de "
                    "novo com o mesmo dia (e o período, se ele disse) e hora null."
                ),
            },
            replace(
                estado,
                ficha=estado.ficha.com(data_prevista_compra=data),
                visita_pedida=True,
                hora_visita_perguntada=True,
            ),
            _PASSO_DO_DIA_DITO,
        )

    return await _gravar(visita, estado, ctx, perfil)


async def _gravar(
    visita: Visita, estado: EstadoAtendimento, ctx: ContextoFerramentas, perfil: PerfilLoja | None
) -> _Saida:
    quando = _quando(visita, ctx.hoje)
    resposta = {
        "status": "marcada",
        "quando": quando,
        "aparelho": visita.aparelho,
        "endereco": perfil.endereco if perfil and perfil.endereco else None,
        "horario_da_loja": _horario_da_loja(perfil) or None,
    }
    if _mesma_visita(estado.visita, visita):
        ja_marcada = replace(estado, hora_visita_perguntada=False)
        return _Saida({**resposta, "ja_estava_marcada": True}, ja_marcada)

    horario_ia = await ctx.horario_ia() if ctx.horario_ia is not None else None
    lembrete = momento_do_lembrete(visita, horario_ia, _agora_local(ctx))
    remarcou = visita_em_aberto(estado.visita, ctx.hoje)
    novo = replace(
        estado,
        ficha=estado.ficha.com(data_prevista_compra=visita.data),
        visita=_dict_da_visita(visita, lembrete),
        visita_pedida=True,
        hora_visita_perguntada=False,
    )
    evento = {
        "tipo": "visita_remarcada" if remarcou else "visita_marcada",
        "data": visita.data.isoformat(),
        "hora": None if visita.hora is None else visita.hora.strftime("%H:%M"),
        "periodo": None if visita.periodo is None else visita.periodo.value,
        "aparelho": visita.aparelho,
        "lembrete_em": None if lembrete is None else lembrete.isoformat(),
    }
    resposta["instrucao"] = (
        "Visita registrada e o vendedor foi avisado. Confirme ao cliente o dia, a hora e o "
        "endereço da loja. A conversa segue com você: não transfira e não "
        "peça os dados da compra agora."
    )
    return _Saida(resposta, novo, eventos=[evento])


_DEF_MARCAR_VISITA = DefinicaoFerramenta(
    nome="marcar_visita",
    descricao=(
        "Marque, remarque ou desmarque a visita do cliente que quer ver o aparelho ou fechar na "
        "loja (não é a retirada do pedido confirmado). Converta 'amanhã', 'sábado' etc. para a "
        "data ISO a partir de hoje e '15h' para '15:00'. Só o período (manhã, tarde, noite): hora "
        "null e o período. Para desmarcar: cancelar=true."
    ),
    esquema_json=_objeto(
        {
            "data": _txt("Dia da visita, AAAA-MM-DD; null ao desmarcar."),
            "hora": _txt("Horário da visita, HH:MM; null se só há período ou se ele não disse."),
            "periodo": _txt("manha, tarde ou noite, se o cliente só disse o período; senão null."),
            "cancelar": {
                "type": ["boolean", "null"],
                "description": "true para desmarcar a visita; null caso contrário.",
            },
        }
    ),
    estrita=False,
)

FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_MARCAR_VISITA, _marcar_visita)]
