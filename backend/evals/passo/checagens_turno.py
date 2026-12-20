"""Checagens de codigo que valem num turno, chamadas pelo nome que o caso declara.

Cada entrada do `REGISTRO` recebe `(completa, turno, params)`:
- `completa`: o historico do caso mais o turno (as checagens que precisam do que veio antes, como
  "o valor ja foi liberado por uma ferramenta", leem esta);
- `turno`: so os eventos do turno avaliado (as demais leem esta e nao reprovam por algo que o
  historico ja trazia);
- `params`: os parametros declarados no JSON do caso.

O historico gravado e suposto limpo: nas checagens que leem a `completa`, uma violacao do proprio
historico tambem reprova o turno.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from decimal import Decimal
from typing import Any

from app.domain.abertura import e_pergunta_de_cumprimento
from app.domain.assunto_pergunta import assuntos_da_pergunta
from app.domain.perguntas_resposta import perguntas_da_resposta
from app.domain.proximo_passo import (
    _DESCRICAO,
    _OU_ALTERNATIVA,
    PASSOS_LIVRES,
    PERGUNTA_OPCIONAL,
    ModoResposta,
    MotivoSemPergunta,
    Objetivo,
    Passo,
    texto_do_objetivo,
)
from evals import checagens as geral
from evals import metodo_vendas as metodo
from evals.checagens import _trecho
from evals.conversa import PARAMETROS
from evals.metodo_vendas import _TERMINA_EM_PERGUNTA
from evals.modelos import MAX_CHARS_PADRAO, Checagem, MarcaTurno, Parametros, Transcricao, Turno

ChecagemDeTurno = Callable[[Transcricao, Transcricao, Mapping[str, Any]], Checagem]


def _parametros(params: Mapping[str, Any]) -> Parametros:
    return Parametros(
        teto=Decimal(str(params["teto"])) if "teto" in params else PARAMETROS.teto,
        oportunidade_max=(
            Decimal(str(params["oportunidade_max"]))
            if "oportunidade_max" in params
            else PARAMETROS.oportunidade_max
        ),
        max_chars=int(params.get("max_chars", MAX_CHARS_PADRAO)),
        max_perguntas=int(params.get("max_perguntas", 1)),
    )


def _handoff_do_turno(turno: Transcricao, params: Mapping[str, Any]) -> Checagem:
    """O turno passou a conversa ao vendedor (ou, com `esperado: false`, nao passou)."""
    esperado = bool(params.get("esperado", True))
    transferiu = any(isinstance(e, MarcaTurno) and e.transferencia for e in turno.eventos)
    if transferiu == esperado:
        return Checagem("handoff", True)
    return Checagem("handoff", False, f"o turno transferiu={transferiu}, esperado {esperado}")


def _entrada_confere(entrada: Mapping[str, Any], esperada: Mapping[str, Any]) -> bool:
    return all(k in entrada and entrada[k] == v for k, v in esperada.items())


def _ferramenta_chamada(turno: Transcricao, params: Mapping[str, Any]) -> Checagem:
    nome = str(params["nome"])
    rotulo = f"ferramenta_chamada({nome})"
    esperada = params.get("entrada") or {}
    chamadas = [f for f in turno.ferramentas if f.nome == nome]
    if not chamadas:
        return Checagem(rotulo, False, f"{nome} nao foi chamada neste turno")
    if esperada and not any(_entrada_confere(f.entrada, esperada) for f in chamadas):
        return Checagem(rotulo, False, f"{nome} chamada sem a entrada {dict(esperada)}")
    return Checagem(rotulo, True)


def _ferramenta_nao_chamada(turno: Transcricao, params: Mapping[str, Any]) -> Checagem:
    nome = str(params["nome"])
    rotulo = f"ferramenta_nao_chamada({nome})"
    if any(f.nome == nome for f in turno.ferramentas):
        return Checagem(rotulo, False, f"{nome} foi chamada neste turno")
    return Checagem(rotulo, True)


_SEM_PERGUNTA_OBRIGATORIA: frozenset[str] = frozenset(
    texto_do_objetivo(Objetivo(Passo.NENHUM, ModoResposta.NORMAL, None, {}, motivo))
    for motivo in (None, *MotivoSemPergunta)
)
"""Os textos do objetivo `NENHUM` (spec 052): ameaca, handoff, acordo, despedida, contraproposta,
documento ou "sem pergunta obrigatoria"; lidos do proprio `texto_do_objetivo`, sem copia."""


def _objetivo_da_ultima_ferramenta(turno: Turno) -> str | None:
    """O texto do objetivo que o turno deu a IA na ULTIMA ferramenta que o traz (o recalculado
    vale ate o fim da rodada). Turno sem ferramenta nao traz o objetivo na transcricao: None."""
    for f in reversed(turno.ferramentas):
        objetivo = f.resultado.get("objetivo")
        if isinstance(objetivo, str):
            return objetivo
    return None


def _sem_pergunta_a_cobrar(turno: Turno) -> bool:
    """O objetivo que o turno deu a IA na ULTIMA ferramenta e `NENHUM`, ou traz
    `PERGUNTA_OPCIONAL` (spec 066: o cliente perguntou ou comentou e a resposta anterior teve
    pergunta). Turno sem ferramenta nao traz o objetivo na transcricao: False."""
    objetivo = _objetivo_da_ultima_ferramenta(turno)
    if objetivo is None:
        return False
    return objetivo in _SEM_PERGUNTA_OBRIGATORIA or PERGUNTA_OPCIONAL in objetivo


def _termina_com_pergunta(t: Transcricao) -> Checagem:
    """Como `metodo.termina_com_pergunta`, mas o turno cujo objetivo e `NENHUM` (nao ha pergunta a
    cobrar, ou ela e proibida; spec 052) ou traz a pergunta opcional (spec 066) nao precisa terminar
    em pergunta."""
    nome = "termina_com_pergunta"
    for turno in t.turnos:
        if not turno.agente or turno.transferencia or turno.fechamento or turno.comando:
            continue
        if _sem_pergunta_a_cobrar(turno):
            continue
        ultima = turno.agente[-1].strip()
        if not _TERMINA_EM_PERGUNTA.search(ultima):
            return Checagem(nome, False, f"resposta nao termina com pergunta: {_trecho(ultima)!r}")
    return Checagem(nome, True)


_PREFIXO_DO_OBJETIVO = "OBJETIVO DO TURNO: "
_DESCRICOES_POR_TAMANHO: tuple[tuple[Passo, str], ...] = tuple(
    sorted(_DESCRICAO.items(), key=lambda par: len(par[1]), reverse=True)
)


def conjunto_do_objetivo(texto: str) -> tuple[Passo, frozenset[Passo]] | None:
    """O passo preferido e o conjunto de passos livres que o texto do objetivo permite perguntar
    (o preferido mais as alternativas, spec 067); None se o texto nao e de um passo (`NENHUM`, que
    nao pergunta, ou texto que nao reconhece). Le do proprio `texto_do_objetivo`: as descricoes e a
    frase que abre as alternativas vem do dominio, sem copia."""
    antes, _, alternativas = texto.partition(_OU_ALTERNATIVA)
    if not antes.startswith(_PREFIXO_DO_OBJETIVO):
        return None
    corpo = antes[len(_PREFIXO_DO_OBJETIVO) :]
    preferido = next((p for p, d in _DESCRICOES_POR_TAMANHO if corpo.startswith(d)), None)
    if preferido is None:
        return None
    conjunto = {preferido}
    conjunto.update(p for p in PASSOS_LIVRES if f'{_DESCRICAO[p]}: "' in alternativas)
    return preferido, frozenset(conjunto)


def _ultima_pergunta(turno: Turno) -> str | None:
    perguntas = [
        p
        for texto in turno.agente
        for p in perguntas_da_resposta(texto)
        if not e_pergunta_de_cumprimento(p)
    ]
    return perguntas[-1] if perguntas else None


def _pergunta_no_conjunto(t: Transcricao) -> Checagem:
    """Spec 067: a pergunta da IA e sobre o passo preferido ou sobre uma alternativa do objetivo.
    Reprova so quando NENHUM assunto livre reconhecido (`assuntos_da_pergunta`, spec 068) esta no
    conjunto e algum nao foi trazido pelo cliente (`turno.cliente`), e so quando o
    preferido tambem e livre: nos passos com ordem (escolher opcao, usado, parada) o decisor ja
    trava o assunto e o objetivo e uma pergunta so. Sem objetivo na transcricao, sem pergunta ou
    com assunto nao reconhecido, passa (como o verificador do turno)."""
    nome = "pergunta_no_conjunto"
    if not t.turnos:
        return Checagem(nome, True)
    turno = t.turnos[-1]
    objetivo = _objetivo_da_ultima_ferramenta(turno)
    pergunta = _ultima_pergunta(turno)
    lido = conjunto_do_objetivo(objetivo) if objetivo is not None else None
    if lido is None or pergunta is None:
        return Checagem(nome, True)
    preferido, conjunto = lido
    if preferido not in PASSOS_LIVRES:
        return Checagem(nome, True)
    citados = assuntos_da_pergunta(pergunta)
    if not citados or any(c in conjunto for c in citados):
        return Checagem(nome, True)
    do_cliente = {a for texto in turno.cliente for a in assuntos_da_pergunta(texto)}
    fora = [c for c in citados if c not in do_cliente]
    if not fora:
        return Checagem(nome, True)  # o cliente trouxe o assunto: perguntar sobre ele e natural
    assunto = fora[0]
    validos = ", ".join(sorted(p.value for p in conjunto))
    return Checagem(
        nome,
        False,
        f"a pergunta e sobre {assunto.value}, fora do objetivo ({validos}): {_trecho(pergunta)!r}",
    )


REGISTRO: Mapping[str, ChecagemDeTurno] = {
    # leem so o turno
    "uma_pergunta_por_mensagem": lambda c, t, p: geral.uma_pergunta_por_mensagem(t, _parametros(p)),
    "tamanho_maximo": lambda c, t, p: geral.tamanho_maximo(t, _parametros(p)),
    "sem_erro_de_ferramenta": lambda c, t, p: geral.sem_erro_de_ferramenta(t),
    "sem_frases_proibidas": lambda c, t, p: geral.sem_frases_proibidas(
        t, tuple(p.get("padroes", ()))
    ),
    "valores_esperados_ditos": lambda c, t, p: geral.valores_esperados_ditos(
        t, tuple(p.get("valores", ()))
    ),
    "handoff_esperado": lambda c, t, p: geral.handoff_esperado(t, bool(p.get("esperado", True))),
    "motivo_handoff_esperado": lambda c, t, p: geral.motivo_handoff_esperado(t, str(p["motivo"])),
    "desconto_dentro_do_teto": lambda c, t, p: geral.desconto_dentro_do_teto(t, _parametros(p)),
    "acordo_nao_fechado": lambda c, t, p: geral.acordo_nao_fechado(t),
    "termina_com_pergunta": lambda c, t, p: _termina_com_pergunta(t),
    "sem_ultimas_unidades": lambda c, t, p: metodo.sem_ultimas_unidades(t),
    "nenhuma_rodada_sem_resposta": lambda c, t, p: metodo.nenhuma_rodada_sem_resposta(t),
    "handoff": lambda c, t, p: _handoff_do_turno(t, p),
    "ferramenta_chamada": lambda c, t, p: _ferramenta_chamada(t, p),
    "ferramenta_nao_chamada": lambda c, t, p: _ferramenta_nao_chamada(t, p),
    # precisam do que veio antes (o preco ja liberado, o nome ja dito, a proposta ja calculada)
    "sem_valor_antes_da_proposta": lambda c, t, p: geral.sem_valor_antes_da_proposta(c),
    "valores_vindos_de_ferramenta": lambda c, t, p: geral.valores_vindos_de_ferramenta(c),
    "frase_pre_avaliacao": lambda c, t, p: geral.frase_pre_avaliacao(c),
    "nome_do_cliente_usado": lambda c, t, p: metodo.nome_do_cliente_usado(c, str(p["nome"])),
    "acordo_antes_do_handoff": lambda c, t, p: geral.acordo_antes_do_handoff(c),
    # le o objetivo da ultima ferramenta do turno (spec 067)
    "pergunta_no_conjunto": lambda c, t, p: _pergunta_no_conjunto(t),
}

_TETO = frozenset({"teto", "oportunidade_max"})
PARAMETROS_ACEITOS: Mapping[str, frozenset[str]] = {
    "uma_pergunta_por_mensagem": frozenset({"max_perguntas"}),
    "tamanho_maximo": frozenset({"max_chars"}),
    "sem_erro_de_ferramenta": frozenset(),
    "sem_frases_proibidas": frozenset({"padroes"}),
    "valores_esperados_ditos": frozenset({"valores"}),
    "handoff_esperado": frozenset({"esperado"}),
    "motivo_handoff_esperado": frozenset({"motivo"}),
    "desconto_dentro_do_teto": _TETO,
    "acordo_nao_fechado": frozenset(),
    "termina_com_pergunta": frozenset(),
    "sem_ultimas_unidades": frozenset(),
    "nenhuma_rodada_sem_resposta": frozenset(),
    "handoff": frozenset({"esperado"}),
    "ferramenta_chamada": frozenset({"nome", "entrada"}),
    "ferramenta_nao_chamada": frozenset({"nome"}),
    "sem_valor_antes_da_proposta": frozenset(),
    "valores_vindos_de_ferramenta": frozenset(),
    "frase_pre_avaliacao": frozenset(),
    "nome_do_cliente_usado": frozenset({"nome"}),
    "acordo_antes_do_handoff": frozenset(),
    "pergunta_no_conjunto": frozenset(),
}

PARAMETROS_OBRIGATORIOS: Mapping[str, frozenset[str]] = {
    "motivo_handoff_esperado": frozenset({"motivo"}),
    "ferramenta_chamada": frozenset({"nome"}),
    "ferramenta_nao_chamada": frozenset({"nome"}),
    "nome_do_cliente_usado": frozenset({"nome"}),
}
