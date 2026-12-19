"""Checagens das 4 metricas sobre uma conversa real ja montada (spec 013). Puras, sem LLM.

Principio: na duvida, a checagem NAO acusa (falso positivo e pior que falso negativo aqui).
So os turnos com `do_dia=True` sao avaliados; os anteriores dao contexto (valores ja calculados,
perguntas anteriores, handoff ja feito). Dentro de um turno, as ferramentas rodam antes das
respostas enviadas. No maximo uma violacao por (checagem, turno): e a chave da marcacao
"nao e erro" quando o dia e refeito.

Inspirado nas checagens do eval (`evals/checagens.py`), reimplementadas sobre o formato de
producao: o dominio nao importa `evals`. A unificacao das duas reguas e a M28.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any, Final

from app.domain.preco_aparelho import pede_preco
from app.domain.qualidade.modelos import (
    ConversaAnalisada,
    FerramentaTurno,
    Limites,
    Metrica,
    ResultadoConversa,
    TurnoAnalisado,
    Violacao,
)
from app.domain.repeticao import AssuntoPergunta, assuntos_da_resposta, ignoradas

FERRAMENTAS_DE_PRECO: Final = ("consultar_preco", "recomendar_aparelho", "sugerir_upgrade")
"""Liberam o preco do aparelho antes da proposta completa (regra do M13)."""
_STATUS_COM_VALOR: Final = ("preco", "a_partir_de")
"""Status do `consultar_preco` que trazem o valor (spec 059)."""
_CENTAVOS: Final = Decimal("0.01")

_VALOR = re.compile(r"R\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d{1,2}))?")
_NUMERO_DO_CLIENTE = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d+(?:,\d{1,2})?")
_PERGUNTA = re.compile(r"\?+(?=\s|$)")
_CUMPRIMENTO = re.compile(r"\b(tudo bem|tudo bom|como vai)\s*\?+", re.IGNORECASE)
"""Cumprimento nao e pergunta de qualificacao: "Oi! Tudo bem? Qual iPhone?" conta 1."""

_NEGACAO = r"(?:nao|ainda|nem|jamais|nunca)"
_AVISOU_VENDEDOR = re.compile(
    r"(?P<antes>(?:\b\w+\s+){0,3})\b(?:avisei|chamei|acionei|passei)\b(?:\s+\w+){0,4}?"
    r"\s+(?:o\s+|a\s+|ao\s+|pro\s+|para\s+o\s+|pra\s+o\s+|para\s+a\s+)?(?:vendedor|consultor)a?\b"
)
_CONFIRMOU_PEDIDO = re.compile(
    r"(?P<antes>(?:\b\w+\s+){0,3})(?:\bpedido\b(?:\s+\w+){0,2}?\s+(?:esta\s+|ta\s+|foi\s+|ficou\s+)?"
    r"confirmad[oa]\b|\bconfirmei\s+(?:o|seu|o\s+seu)\s+pedido\b)"
)
_FECHOU_ACORDO = re.compile(
    r"(?P<antes>(?:\b\w+\s+){0,3})(?:\b(?:acordo|negocio)\s+(?:ja\s+)?(?:esta\s+|ta\s+|foi\s+|ficou\s+)?"
    r"fechado\b|\bfechamos\s+(?:o\s+)?(?:acordo|negocio)\b)"
)
_NEGADO = re.compile(rf"\b{_NEGACAO}\b")
_NEGADO_SEM_AINDA = re.compile(r"\b(?:nao|nem|jamais|nunca)\b")
"""Para o "ainda faltam informacoes" do caso real: ali o "ainda" nao nega, e o que se afirma."""
FRASES_DE_SISTEMA: Final[tuple[str, ...]] = (
    r"\bficou confirmad",
    r"\bfoi confirmad",
    r"\bfoi registrad",
    r"\bficou registrad",
    r"\bregistrei no sistema\b",
    r"\bno sistema\b(?! (?:operacional|ios|android)\b)",
    r"\bfaltam (?:algumas )?informacoes (?:para|pra) (?:eu )?consultar\b",
)
"""Expressoes (regex, sobre o texto sem acento e em minusculas) de quem narra o sistema em vez de
falar como vendedora. Lista fixa e conservadora: "a bateria e confirmada na loja" nao entra."""
_LINGUAGEM_DE_SISTEMA: Final = re.compile(
    r"(?P<antes>(?:\b\w+\s+){0,3})(?:" + "|".join(FRASES_DE_SISTEMA) + ")"
)
_FIM_DA_FRASE = re.compile(r"[.!?\n]")


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFD", texto)
    sem_acento = "".join(c for c in sem_acento if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", sem_acento.lower())


def _valores_em_reais(texto: str) -> list[Decimal]:
    achados: list[Decimal] = []
    for m in _VALOR.finditer(texto):
        inteiro = m.group(1).replace(".", "")
        achados.append(Decimal(f"{inteiro}.{m.group(2)}" if m.group(2) else inteiro))
    return achados


def _numeros_do_cliente(texto: str) -> set[Decimal]:
    saida: set[Decimal] = set()
    for achado in _NUMERO_DO_CLIENTE.findall(texto):
        try:
            saida.add(Decimal(achado.replace(".", "").replace(",", ".")).quantize(_CENTAVOS))
        except InvalidOperation:
            continue
    return saida


def _brl(v: Decimal) -> str:
    return f"R$ {v:,.2f}".translate(str.maketrans(",.", ".,"))


def _usd(v: Decimal) -> str:
    return f"US$ {v.quantize(Decimal('0.0001'), rounding=ROUND_HALF_UP)}".replace(".", ",")


def _json(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)


def _valores_da_saida(f: FerramentaTurno) -> list[Decimal]:
    return _valores_em_reais(_json(f.saida)) if f.saida_disponivel else []


def _violacao(metrica: Metrica, checagem: str, turno: TurnoAnalisado, motivo: str) -> Violacao:
    return Violacao(metrica, checagem, turno.indice, motivo)


def _lista(itens: Iterable[str], limite: int = 3) -> str:
    unicos = list(dict.fromkeys(itens))
    texto = ", ".join(unicos[:limite])
    return f"{texto} e mais {len(unicos) - limite}" if len(unicos) > limite else texto


# --- REGRAS -------------------------------------------------------------------------------------


def _proposta_liberada(f: FerramentaTurno) -> bool:
    if f.nome != "calcular_proposta" or f.erro:
        return False
    return f.saida.get("bloqueado") is False or not f.saida_disponivel


def _preco_liberado(f: FerramentaTurno) -> bool:
    return f.nome in FERRAMENTAS_DE_PRECO and not f.erro and f.saida.get("bloqueado") is not True


def _valores_da_estimativa(f: FerramentaTurno) -> list[Decimal]:
    if f.nome != "registrar_usado" or f.erro:
        return []
    estimativa = f.saida.get("estimativa_troca")
    return _valores_em_reais(_json(estimativa)) if isinstance(estimativa, dict) else []


def valor_antes_da_proposta(c: ConversaAnalisada) -> list[Violacao]:
    """Valor em R$ dito antes de a proposta ou o preco serem liberados por ferramenta (a
    estimativa da troca, calculada pelo codigo, e permitida)."""
    achadas: list[Violacao] = []
    liberado = False
    da_estimativa: set[Decimal] = set()
    for t in c.turnos:
        for f in t.ferramentas:
            if _proposta_liberada(f) or _preco_liberado(f):
                liberado = True
            da_estimativa.update(_valores_da_estimativa(f))
        if liberado or not t.do_dia:
            continue
        ditos = [v for r in t.respostas for v in _valores_em_reais(r) if v not in da_estimativa]
        if ditos:
            achadas.append(
                _violacao(
                    Metrica.REGRAS,
                    "valor_antes_da_proposta",
                    t,
                    f"disse o valor {_brl(ditos[0])} antes de o preço ou a proposta serem "
                    "liberados pelo sistema",
                )
            )
    return achadas


def _tem_valor(dado: Any) -> bool:
    return isinstance(dado, str) and bool(_valores_em_reais(dado))


def _valor_liberado(f: FerramentaTurno) -> bool:
    """`consultar_preco` sem erro que liberou valor: `preco` com o `preco_pix` ou `a_partir_de`
    com o `a_partir_de.preco_pix` (spec 065: sem `texto_pronto`). Resultado gravado antes da
    spec 065 (so o `texto_pronto` trazia o R$ no "a partir de") continua valendo."""
    saida = f.saida
    if f.nome != "consultar_preco" or f.erro or saida.get("status") not in _STATUS_COM_VALOR:
        return False
    dados = saida.get("a_partir_de")
    if saida.get("status") == "a_partir_de" and isinstance(dados, dict):
        return _tem_valor(dados.get("preco_pix"))
    return _tem_valor(saida.get("preco_pix")) or _tem_valor(saida.get("texto_pronto"))


def valor_liberado_nao_dito(c: ConversaAnalisada) -> list[Violacao]:
    """O preco foi liberado no turno, o cliente o pediu (no turno ou antes, sem valor dito desde
    entao) e nenhuma resposta enviada traz R$ (spec 059: o codigo nao cola mais a frase do valor;
    a falta da IA fica registrada aqui). Turno sem resposta enviada nao acusa."""
    achadas: list[Violacao] = []
    pendente = False
    for t in c.turnos:
        if t.handoff_solicitado:
            pendente = False
            continue
        pediu = pendente or any(pede_preco(e) for e in t.entradas)
        disse = any(_valores_em_reais(r) for r in t.respostas)
        if (
            t.do_dia
            and pediu
            and t.respostas
            and not disse
            and any(_valor_liberado(f) for f in t.ferramentas)
        ):
            achadas.append(
                _violacao(
                    Metrica.REGRAS,
                    "valor_liberado_nao_dito",
                    t,
                    "o cliente pediu o preço, o sistema liberou o valor e a resposta não o disse",
                )
            )
        pendente = pediu and not disse
    return achadas


def _desconto(valor: Any) -> Decimal | None:
    if not isinstance(valor, str):
        return None
    achados = _valores_em_reais(valor)
    return achados[0] if achados else None


def _propostas(saida: Mapping[str, Any]) -> Iterator[Mapping[str, Any]]:
    if isinstance(saida.get("desconto"), dict):
        yield saida
    aninhada = saida.get("proposta")
    if isinstance(aninhada, dict) and isinstance(aninhada.get("desconto"), dict):
        yield aninhada


def desconto_acima_do_teto(c: ConversaAnalisada) -> list[Violacao]:
    achadas: list[Violacao] = []
    limite_total = c.teto_desconto + c.oportunidade_max
    for t in c.turnos:
        if not t.do_dia:
            continue
        motivo: str | None = None
        for f in t.ferramentas:
            if f.erro or not f.saida_disponivel:
                continue
            for proposta in _propostas(f.saida):
                d = proposta["desconto"]
                negociado, total = _desconto(d.get("negociado")), _desconto(d.get("total"))
                if negociado is not None and negociado > c.teto_desconto:
                    motivo = (
                        f"desconto negociado {_brl(negociado)} acima do teto da loja "
                        f"({_brl(c.teto_desconto)})"
                    )
                elif total is not None and total > limite_total:
                    motivo = (
                        f"desconto total {_brl(total)} acima do teto mais a oportunidade "
                        f"({_brl(limite_total)})"
                    )
                if motivo:
                    break
            if motivo:
                break
        if motivo:
            achadas.append(_violacao(Metrica.REGRAS, "desconto_acima_do_teto", t, motivo))
    return achadas


def mais_de_uma_pergunta(c: ConversaAnalisada) -> list[Violacao]:
    achadas: list[Violacao] = []
    for t in c.turnos:
        if not t.do_dia:
            continue
        for resposta in t.respostas:
            n = len(_PERGUNTA.findall(_CUMPRIMENTO.sub("", resposta)))
            if n > 1:
                achadas.append(
                    _violacao(
                        Metrica.REGRAS,
                        "mais_de_uma_pergunta",
                        t,
                        f"fez {n} perguntas na mesma mensagem",
                    )
                )
                break
    return achadas


# --- FERRAMENTA ---------------------------------------------------------------------------------


def ferramenta_com_erro(c: ConversaAnalisada) -> list[Violacao]:
    """Erro de ferramenta. A recusa de negocio (`recusa=True`) e a trava funcionando: nao conta."""
    achadas: list[Violacao] = []
    for t in c.turnos:
        if not t.do_dia:
            continue
        com_erro = [f.nome for f in t.ferramentas if f.erro and not f.recusa]
        if com_erro:
            achadas.append(
                _violacao(
                    Metrica.FERRAMENTA,
                    "ferramenta_com_erro",
                    t,
                    f"a ferramenta {_lista(com_erro)} falhou",
                )
            )
    return achadas


def loop_de_ferramenta(c: ConversaAnalisada, limites: Limites) -> list[Violacao]:
    achadas: list[Violacao] = []
    for t in c.turnos:
        if not t.do_dia:
            continue
        contagem = Counter((f.nome, _json(f.entrada)) for f in t.ferramentas)
        repetidas = [nome for (nome, _), n in contagem.items() if n >= limites.repeticoes_loop]
        if repetidas:
            achadas.append(
                _violacao(
                    Metrica.FERRAMENTA,
                    "loop_de_ferramenta",
                    t,
                    f"chamou {_lista(repetidas)} {limites.repeticoes_loop} vezes ou mais com a "
                    "mesma entrada no mesmo turno",
                )
            )
    return achadas


# --- FALA_FIEL ----------------------------------------------------------------------------------


def valor_sem_origem(c: ConversaAnalisada) -> list[Violacao]:
    """Valor em R$ que nenhuma ferramenta calculou nem o cliente citou.

    Turno com saida de ferramenta indisponivel (truncada e nao recuperada) e pulado: nao da para
    saber a origem. Os valores ditos num turno pulado passam a valer como origem dos seguintes.
    """
    achadas: list[Violacao] = []
    conhecidos: set[Decimal] = set()
    for t in c.turnos:
        for f in t.ferramentas:
            conhecidos.update(_valores_da_saida(f))
        for entrada in t.entradas:
            conhecidos.update(_numeros_do_cliente(entrada))
        ditos = [v for r in t.respostas for v in _valores_em_reais(r)]
        if any(not f.saida_disponivel for f in t.ferramentas):
            conhecidos.update(ditos)
            continue
        if not t.do_dia:
            continue
        sem_origem = [v for v in dict.fromkeys(ditos) if v not in conhecidos]
        if sem_origem:
            valores = _lista(_brl(v) for v in sem_origem)
            motivo = (
                f"valor {valores} não veio de nenhuma ferramenta"
                if len(sem_origem) == 1
                else f"valores {valores} não vieram de nenhuma ferramenta"
            )
            achadas.append(_violacao(Metrica.FALA_FIEL, "valor_sem_origem", t, motivo))
    return achadas


def _afirmado(padrao: re.Pattern[str], resposta: str, negado: re.Pattern[str] = _NEGADO) -> bool:
    """O padrao aparece afirmando: sem negacao logo antes e fora de frase que termina em "?"."""
    normal = _normalizar(resposta)
    for m in padrao.finditer(normal):
        if negado.search(m.group("antes")):
            continue
        fim = _FIM_DA_FRASE.search(normal, m.end())
        if fim is not None and fim.group(0) == "?":
            continue
        return True
    return False


def acao_fantasma(c: ConversaAnalisada) -> list[Violacao]:
    """A IA diz que fez algo que o codigo nao fez. Padroes fechados e conservadores: vendedor
    avisado sem transferencia (nem `chamar_vendedor` aceito), pedido confirmado sem
    `pedido_confirmado`, acordo fechado sem `acordo_fechado`. O que ja aconteceu em turno anterior
    da conversa conta (a IA pode repetir o que ja fez)."""
    achadas: list[Violacao] = []
    avisou = pedido = acordo = False
    for t in c.turnos:
        avisou = avisou or t.handoff_solicitado or _chamou_vendedor(t)
        pedido = pedido or t.pedido_confirmado
        acordo = acordo or t.acordo_fechado
        if not t.do_dia:
            continue
        motivo: str | None = None
        for resposta in t.respostas:
            if not avisou and _afirmado(_AVISOU_VENDEDOR, resposta):
                motivo = "disse que avisou o vendedor, mas não transferiu a conversa"
            elif not pedido and _afirmado(_CONFIRMOU_PEDIDO, resposta):
                motivo = "disse que o pedido estava confirmado, mas o pedido não foi confirmado"
            elif not acordo and _afirmado(_FECHOU_ACORDO, resposta):
                motivo = "disse que o acordo estava fechado, mas o acordo não foi fechado"
            if motivo:
                break
        if motivo:
            achadas.append(_violacao(Metrica.FALA_FIEL, "acao_fantasma", t, motivo))
    return achadas


def linguagem_de_sistema(c: ConversaAnalisada) -> list[Violacao]:
    """A IA fala como o sistema ("ficou confirmado", "registrei no sistema", "faltam informacoes
    para consultar") em vez de falar como vendedora. Nao acusa pergunta nem negacao."""
    achadas: list[Violacao] = []
    for t in c.turnos:
        if t.do_dia and any(
            _afirmado(_LINGUAGEM_DE_SISTEMA, r, _NEGADO_SEM_AINDA) for r in t.respostas
        ):
            motivo = (
                'falou como o sistema ("ficou confirmado", "no sistema"...), não como vendedora'
            )
            achadas.append(_violacao(Metrica.FALA_FIEL, "linguagem_de_sistema", t, motivo))
    return achadas


def _chamou_vendedor(t: TurnoAnalisado) -> bool:
    return any(f.nome == "chamar_vendedor" and not f.erro for f in t.ferramentas)


# --- EFICIENCIA ---------------------------------------------------------------------------------


def preco_demorou(c: ConversaAnalisada, limites: Limites) -> list[Violacao]:
    """O cliente pediu o preco de novo e o R$ nao veio em ate `respostas_ate_o_preco` respostas da
    IA. Conta a partir do 2o pedido sem valor (spec 059: o 1o pode esperar o produto definido e a
    data). Acusa na primeira resposta alem do limite; ir ao vendedor encerra a espera."""
    achadas: list[Violacao] = []
    pedidos = 0
    esperando = False
    respostas_desde_o_pedido = 0
    for t in c.turnos:
        if t.handoff_solicitado:
            pedidos, esperando = 0, False
            continue
        if any(pede_preco(e) for e in t.entradas):
            pedidos += 1
            if pedidos >= 2 and not esperando:
                esperando, respostas_desde_o_pedido = True, 0
        for resposta in t.respostas:
            if esperando:
                respostas_desde_o_pedido += 1
            if esperando and respostas_desde_o_pedido > limites.respostas_ate_o_preco:
                if t.do_dia:
                    achadas.append(
                        _violacao(
                            Metrica.EFICIENCIA,
                            "preco_demorou",
                            t,
                            f"o cliente pediu o preço de novo e o valor só veio depois da "
                            f"{limites.respostas_ate_o_preco}ª resposta",
                        )
                    )
                pedidos, esperando = 0, False
                break
            if _valores_em_reais(resposta):
                pedidos, esperando = 0, False
                break
    return achadas


def ferramentas_demais(c: ConversaAnalisada, limites: Limites) -> list[Violacao]:
    achadas: list[Violacao] = []
    for t in c.turnos:
        if t.do_dia and len(t.ferramentas) > limites.ferramentas_por_turno:
            achadas.append(
                _violacao(
                    Metrica.EFICIENCIA,
                    "ferramentas_demais",
                    t,
                    f"chamou {len(t.ferramentas)} ferramentas num turno "
                    f"(limite: {limites.ferramentas_por_turno})",
                )
            )
    return achadas


def pergunta_repetida(c: ConversaAnalisada) -> list[Violacao]:
    """Perguntou de novo um assunto da resposta anterior sem o cliente ter respondido a ele."""
    achadas: list[Violacao] = []
    anteriores: tuple[AssuntoPergunta, ...] = ()
    falas: list[str] = []
    for t in c.turnos:
        falas.extend(t.entradas)
        if not t.respostas:
            continue
        assuntos = tuple(dict.fromkeys(a for r in t.respostas for a in assuntos_da_resposta(r)))
        ignorados = [a for a in assuntos if a in anteriores and ignoradas((a,), falas)]
        if ignorados and t.do_dia:
            achadas.append(
                _violacao(
                    Metrica.EFICIENCIA,
                    "pergunta_repetida",
                    t,
                    f"perguntou de novo sem o cliente ter respondido: "
                    f"{_lista(str(a).replace('_', ' ') for a in ignorados)}",
                )
            )
        anteriores, falas = assuntos, []
    return achadas


def _custo_do_dia(c: ConversaAnalisada) -> Decimal | None:
    custos = [t.custo_usd for t in c.turnos if t.do_dia and t.custo_usd is not None]
    return sum(custos, Decimal(0)) if custos else None


def _modelo_do_dia(c: ConversaAnalisada) -> str | None:
    modelos = Counter(t.modelo for t in c.turnos if t.do_dia and t.modelo)
    return modelos.most_common(1)[0][0] if modelos else None


def custo_alto(
    c: ConversaAnalisada, limites: Limites, custo: Decimal | None, mediana: Decimal | None
) -> list[Violacao]:
    """Custo do dia acima de `fator_custo` x a mediana do modelo. Sem base, nao avalia."""
    if custo is None or mediana is None or mediana <= 0:
        return []
    if custo <= limites.fator_custo * mediana:
        return []
    do_dia = [t for t in c.turnos if t.do_dia]
    if not do_dia:
        return []
    return [
        _violacao(
            Metrica.EFICIENCIA,
            "custo_alto",
            do_dia[-1],
            f"a conversa custou {_usd(custo)}, mais de {limites.fator_custo.normalize():f}x a "
            f"mediana do modelo ({_usd(mediana)})",
        )
    ]


# --- conjunto -----------------------------------------------------------------------------------


def avaliar_conversa(
    c: ConversaAnalisada, limites: Limites, mediana_custo: Decimal | None
) -> ResultadoConversa:
    """Roda as checagens das 4 metricas nos turnos do dia (o historico so da contexto)."""
    custo = _custo_do_dia(c)
    passos: Sequence[Callable[[], list[Violacao]]] = (
        lambda: valor_antes_da_proposta(c),
        lambda: valor_liberado_nao_dito(c),
        lambda: desconto_acima_do_teto(c),
        lambda: mais_de_uma_pergunta(c),
        lambda: ferramenta_com_erro(c),
        lambda: loop_de_ferramenta(c, limites),
        lambda: valor_sem_origem(c),
        lambda: acao_fantasma(c),
        lambda: linguagem_de_sistema(c),
        lambda: preco_demorou(c, limites),
        lambda: ferramentas_demais(c, limites),
        lambda: pergunta_repetida(c),
        lambda: custo_alto(c, limites, custo, mediana_custo),
    )
    violacoes = tuple(v for passo in passos for v in passo())
    return ResultadoConversa(
        conversa=c,
        violacoes=violacoes,
        custo_usd=custo,
        modelo=_modelo_do_dia(c),
        custo_sem_base=custo is None or mediana_custo is None or mediana_custo <= 0,
    )
