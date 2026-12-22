"""Preco pedido (PRD 008): o valor calculado no turno entra na resposta quando o cliente o pediu.

Eval real de 2026-12-04 (roteiro `formal`): o cliente abriu pedindo o valor a vista, a
`consultar_preco` devolveu o preco, mas a IA respondeu sem ele e perguntou da troca; o preco so saiu
na 3a resposta, contra a regra de 2026-11-30 (preco em ate 2 mensagens).

Spec 059 (EQ-461): o codigo NAO cola mais a frase do valor nem a da estimativa da troca (a voz da
IA vai inteira). `processar` so atualiza o estado (`preco_pendente`, `estimativa_troca_dita`) e
devolve o texto intacto; quem cobra o valor e o verificador `falta` (uma reescrita) e a falta que
sobra vira `conferencia_nao_cumprida` e a checagem `valor_liberado_nao_dito` da Qualidade da IA. A
pendencia do preco so acaba quando a resposta traz o valor (com `a_partir_de` ela fica: o valor
exato nao saiu).
Spec 065 (EQ-503): `consultar_preco` e a estimativa da troca deixam de trazer `texto_pronto`: so os
dados. O verificador `falta` confere o `preco_pix` e o `cartao.valor_parcela` EXATOS no texto da IA
(`a_partir_de.preco_pix` no "a partir de"; a troca que cobre o aparelho nao exige nenhum). O valor
liberado e detectado pelo `status` e pelo `preco_pix`; a estimativa fechada pelo dado
`estimativa_troca` (`tipo: estimado`, com o `valor` quando a loja o mostra).
O texto abaixo, sobre a colagem, e o historico das specs 054 a 026 (do tempo do `texto_pronto`).

Age quando algum texto do cliente no turno pede preco (`pede_preco`) e a ultima `consultar_preco`
sem erro do turno devolveu `preco` com `texto_pronto`, e o texto da IA nao traz o
valor.

Spec 054: a colagem e a rede minima. O codigo so ACRESCENTA a frase do valor (o `texto_pronto` sem
a pergunta final) antes da ultima pergunta da IA (`inserir_antes_da_pergunta`); sem pergunta, no
fim, e ai o `texto_pronto` vai inteiro. Nenhuma frase da IA sai nem muda de lugar (antes o gancho
refazia o texto: tirava as frases que citavam o aparelho, reordenava e colava o `texto_pronto`).
Estimativa da troca (spec 010; spec 015): tambem age quando o turno teve `registrar_usado` com
`estimativa_troca.texto_pronto` e o texto da IA nao traz o valor dela (o cliente nao precisa pedir
preco: ele deu o usado). Desde a spec 015 so a avaliacao FECHADA (e ainda nao dita) traz
`texto_pronto`: com a avaliacao aberta a ferramenta so devolve o maximo sem avarias, e o gancho nao
cola nada (caso real de 2026-12-07: a estimativa era colada em 5 respostas seguidas). Quando a
estimativa sai (colada ou ja no texto da IA) o gancho grava `estimativa_troca_dita`. Com preco e
estimativa no mesmo turno entram as duas frases, na ordem preco e estimativa. Mensagem pronta de
ferramenta (ficha, fechamento) nunca e tocada.
Spec 077 (a oferta vem antes da ficha): quando o turno fez uma oferta (`calcular_proposta`,
`liberar_desconto` ou `comparar_concorrente` com `texto_pronto` e `estado.oferta`), o que o cliente
precisa ver e o valor dela, na forma escolhida: Pix e parcelado nao sao exigidos juntos. O
verificador cobra esse valor mesmo sem pedido de preco e, se a reescrita tambem vier sem ele,
`processar` poe o `texto_pronto` antes da pergunta (a mesma rede minima da `cor_mais_barata`): o
cliente so aceita um valor que viu. A resposta que faz a oferta tambem precisa perguntar se ele a
aceita (mesmo com a pergunta opcional do objetivo); a pergunta nunca e colada (spec 052).
O valor vem da ferramenta, nunca do modelo. Roda antes dos outros ganchos de saida.
Spec 017: a colagem e o ultimo recurso; antes dela o laco do turno roda o verificador `falta`
(mesmas condicoes) e pede a IA que reescreva uma vez. Ao colar grava `saida_corrigida`
(`preco_acrescentado`).
Spec 026 (caso real de 2026-12-11): "o cliente pediu" tambem vale quando `estado.preco_pendente`
(o pedido veio de um turno anterior e o valor ainda nao saiu: a `consultar_preco` bloqueou por
falta da data, por exemplo). Quando o valor sai (no texto da IA ou colado) a pendencia e apagada;
com `bloqueado`/`pedir_cor` ela continua. Pendencia de turno anterior e nenhuma `consultar_preco`
no turno: o verificador manda a IA chamar a ferramenta com o que o cliente ja disse.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import ContextoTurno, SaidaProcessada
from app.domain.abertura import e_pergunta_de_cumprimento
from app.domain.perguntas_resposta import inserir_antes_da_pergunta, perguntas_da_resposta
from app.domain.preco_aparelho import pede_preco
from app.domain.proximo_passo import Passo
from app.domain.valores_conferidos import valores_da_resposta, valores_no_json

_STATUS_COM_VALOR = ("preco", "a_partir_de")
_STATUS_VALOR_EXATO = "preco"
_PEDIDO_DA_NOTA = (
    "com as suas palavras, com os valores exatos (sem arredondar nem mudar nenhum número)"
)


def _brl(valor: Decimal) -> str:
    return f"R$ {valor:,.2f}".translate(str.maketrans(",.", ".,"))


def _primeiro_valor(bruto: Any) -> Decimal | None:
    achados = valores_no_json(bruto)
    return achados[0] if achados else None


def _troca_cobre(saida: dict[str, Any]) -> bool:
    com_troca = saida.get("com_troca")
    return isinstance(com_troca, dict) and com_troca.get("troca_cobre_o_aparelho") is True


def _pix(saida: dict[str, Any]) -> Decimal | None:
    """O valor a vista no Pix que a resposta tem de trazer: `preco_pix` (`preco`) ou o
    `a_partir_de.preco_pix`. None = nada a garantir (a troca cobre o aparelho)."""
    if saida.get("status") == "a_partir_de":
        dados = saida.get("a_partir_de")
        return _primeiro_valor(dados.get("preco_pix")) if isinstance(dados, dict) else None
    return None if _troca_cobre(saida) else _primeiro_valor(saida.get("preco_pix"))


def _parcela(saida: dict[str, Any]) -> tuple[int | None, Decimal] | None:
    """(vezes, valor da parcela) do `cartao` do preco exato; None sem cartao (a loja nao parcela)
    ou com a troca cobrindo o aparelho."""
    cartao = saida.get("cartao")
    if saida.get("status") != _STATUS_VALOR_EXATO or _troca_cobre(saida):
        return None
    if not isinstance(cartao, dict):
        return None
    valor = _primeiro_valor(cartao.get("valor_parcela"))
    if valor is None:
        return None
    vezes = cartao.get("parcelas")
    return (vezes if isinstance(vezes, int) else None), valor


def _ultimo_preco(resultados: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """O ultimo `consultar_preco` do turno, sem erro, que liberou valor (`preco` com `preco_pix`
    ou `a_partir_de` com o valor dele)."""
    achado: dict[str, Any] | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "consultar_preco" or r.get("erro") or not isinstance(saida, dict):
            continue
        if saida.get("status") in _STATUS_COM_VALOR and _valor_liberado(saida):
            achado = r
    return achado


def _valor_liberado(saida: dict[str, Any]) -> bool:
    """O `status` libera valor e ha o dado dele (a troca que cobre o aparelho tambem conta)."""
    if saida.get("status") == "a_partir_de":
        dados = saida.get("a_partir_de")
        return isinstance(dados, dict) and _primeiro_valor(dados.get("preco_pix")) is not None
    return _primeiro_valor(saida.get("preco_pix")) is not None


def _ja_traz(texto: str, valor: Decimal | None) -> bool:
    """O texto traz o valor exato. Sem valor para garantir (spec 028: a estimativa da troca sem o
    valor do usado; a troca que cobre o aparelho) nada falta."""
    return valor is None or valor in valores_da_resposta(texto)


def _ultima_estimativa(resultados: Sequence[dict[str, Any]]) -> dict[str, Any] | None:
    """A ultima estimativa FECHADA e ainda nao dita da troca do turno (`registrar_usado` sem erro,
    `estimativa_troca.tipo == "estimado"`; spec 065: sem `texto_pronto`)."""
    achado: dict[str, Any] | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != "registrar_usado" or r.get("erro") or not isinstance(saida, dict):
            continue
        estimativa = saida.get("estimativa_troca")
        if isinstance(estimativa, dict) and estimativa.get("tipo") == "estimado":
            achado = estimativa
    return achado


_STATUS_SEM_VALOR = ("bloqueado", "pedir_cor")
_FERRAMENTAS_DA_OFERTA = ("calcular_proposta", "liberar_desconto", "comparar_concorrente")


def _oferta_do_turno(
    estado: EstadoAtendimento, resultados: Sequence[dict[str, Any]]
) -> tuple[str, Decimal] | None:
    """(texto pronto, valor) da oferta que o turno fez (spec 077); None sem oferta no turno. O
    valor e o da forma escolhida na oferta do estado, e so conta se o texto da ferramenta o traz.
    A oferta da cor mais barata tem o gancho dela."""
    if estado.oferta is None or estado.handoff_solicitado:
        return None
    forma = (estado.oferta.get("proposta") or {}).get("forma_escolhida") or {}
    valor = _primeiro_valor(forma.get("valor_a_vista") or forma.get("valor_parcela"))
    for r in reversed(resultados):
        saida = r.get("saida")
        if r.get("nome") not in _FERRAMENTAS_DA_OFERTA or r.get("erro"):
            continue
        if not isinstance(saida, dict) or saida.get("cor_mais_barata_oferecida"):
            continue
        texto = saida.get("texto_pronto")
        if valor is not None and isinstance(texto, str) and valor in valores_da_resposta(texto):
            return texto, valor
    return None


def _oferta_nao_dita(
    estado: EstadoAtendimento, texto: str, resultados: Sequence[dict[str, Any]]
) -> str | None:
    """O texto pronto da oferta do turno, se a resposta nao traz o valor dela."""
    oferta = _oferta_do_turno(estado, resultados)
    if oferta is None or not texto.strip() or e_mensagem_pronta(texto, resultados):
        return None
    pronto, valor = oferta
    return None if _ja_traz(texto, valor) else pronto


def _falta_a_pergunta_da_oferta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """A pergunta da oferta, se a resposta que fez a oferta nao pergunta nada. Vale mesmo com a
    pergunta opcional do objetivo (o cliente perguntou "e a vista?"): sem ela o cliente nao tem
    o que aceitar. So com o objetivo no aceite, e nunca colada (spec 052)."""
    objetivo = ctx.objetivo
    if objetivo is None or objetivo.passo is not Passo.ACEITA_OFERTA:
        return None
    if _oferta_do_turno(estado, resultados) is None or not texto.strip():
        return None
    if e_mensagem_pronta(texto, resultados):
        return None
    if any(not e_pergunta_de_cumprimento(p) for p in perguntas_da_resposta(texto)):
        return None
    return objetivo.pergunta_modelo


def _pendencia(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> bool:
    """A pendencia de preco depois do turno (spec 026; revisao do PR #433; spec 059).

    Liga quando o cliente pediu o preco (agora ou antes) e a ultima `consultar_preco` do turno
    bloqueou, pediu a cor, trouxe o `a_partir_de` ou trouxe o valor que a IA nao disse; acaba
    quando a resposta traz o valor exato (`preco`) ou quando a ficha (`calcular_proposta`) saiu.
    O `a_partir_de` mantem a pendencia: o valor exato ainda nao saiu. "Qual o valor do frete?" sem
    `consultar_preco` nao liga nada.
    """
    pendente = estado.preco_pendente
    pediu = pendente or any(pede_preco(t) for t in ctx.textos)
    oferta = _oferta_do_turno(estado, resultados)
    if oferta is not None and _ja_traz(texto, oferta[1]):
        return False  # o valor que o cliente precisava saiu: o da oferta
    for r in resultados:
        saida = r.get("saida")
        if r.get("erro") or not isinstance(saida, dict):
            continue
        if r.get("nome") == "calcular_proposta":
            pendente = False
        elif r.get("nome") == "consultar_preco":
            status = saida.get("status")
            if status == _STATUS_VALOR_EXATO and _valor_liberado(saida):
                dito = (
                    not texto.strip()
                    or e_mensagem_pronta(texto, resultados)
                    or _ja_traz(texto, _pix(saida))
                )
                pendente = pediu and not dito
            elif (status == "a_partir_de" or status in _STATUS_SEM_VALOR) and pediu:
                pendente = True
    return pendente


def pendencia_no_descarte(
    ctx: ContextoTurno,
    antes: EstadoAtendimento,
    depois: EstadoAtendimento,
    resultados: Sequence[dict[str, Any]],
) -> bool:
    """A pendencia quando a resposta e descartada (o cliente nao viu nada; revisao do PR #433).

    Continua a de antes, a que a ferramenta ligou neste turno e tambem o pedido deste turno cuja
    `consultar_preco` ja tinha o valor: ele foi calculado, mas nao chegou ao cliente.
    """
    pediu = antes.preco_pendente or any(pede_preco(t) for t in ctx.textos)
    consultou = any(r.get("nome") == "consultar_preco" and not r.get("erro") for r in resultados)
    return antes.preco_pendente or depois.preco_pendente or (pediu and consultou)


def _achados(
    ctx: ContextoTurno, estado: EstadoAtendimento, texto: str, resultados: Sequence[dict[str, Any]]
) -> tuple[dict[str, Any] | None, dict[str, Any] | None] | None:
    """(consulta de preco, estimativa da troca) que o turno pede; None se o gancho nao age."""
    if not texto.strip():
        return None
    pediu = estado.preco_pendente or any(pede_preco(t) for t in ctx.textos)
    # com a oferta no turno vale o valor dela (spec 077), nao o Pix e o parcelado da consulta
    com_oferta = _oferta_do_turno(estado, resultados) is not None
    consulta = _ultimo_preco(resultados) if pediu and not com_oferta else None
    estimativa = _ultima_estimativa(resultados)
    if (consulta is None and estimativa is None) or e_mensagem_pronta(texto, resultados):
        return None
    return consulta, estimativa


def _o_que_falta(
    texto: str, consulta: dict[str, Any] | None, estimativa: dict[str, Any] | None
) -> list[str]:
    """Os valores (preco, parcelamento, estimativa da troca) que o texto da IA nao traz, ja
    descritos para a nota de reescrita. O Pix e a parcela exatos sao obrigatorios (spec 065)."""
    faltam: list[str] = []
    if consulta is not None:
        saida = consulta["saida"]
        pix = _pix(saida)
        if pix is not None and not _ja_traz(texto, pix):
            if saida.get("status") == "a_partir_de":
                faltam.append(f"o menor valor, a partir de {_brl(pix)} no Pix")
            else:
                faltam.append(f"o à vista no Pix, {_brl(pix)} (em _negrito_)")
        parcela = _parcela(saida)
        if parcela is not None and not _ja_traz(texto, parcela[1]):
            vezes, valor = parcela
            faltam.append(
                f"o parcelamento, {vezes}x de {_brl(valor)}"
                if vezes is not None
                else f"o valor da parcela, {_brl(valor)}"
            )
    if estimativa is not None:
        valor_troca = _primeiro_valor(estimativa.get("valor"))
        if valor_troca is not None and not _ja_traz(texto, valor_troca):
            faltam.append(f"a avaliação do usado, {_brl(valor_troca)}")
    return faltam


def _nota_de_chamar_a_ferramenta(
    ctx: ContextoTurno, estado: EstadoAtendimento, texto: str, resultados: Sequence[dict[str, Any]]
) -> str | None:
    """Pendencia de um turno anterior e a IA nem chamou `consultar_preco`: pede a chamada.

    So a pendencia herdada (o turno nao traz um pedido novo, que ja recebe a nota de entrada) e so
    sem nenhuma `consultar_preco` no turno: com `bloqueado`/`pedir_cor` a IA seguiu a ferramenta.
    """
    if (
        not estado.preco_pendente
        or not texto.strip()
        or any(pede_preco(t) for t in ctx.textos)
        or e_mensagem_pronta(texto, resultados)
        or any(r.get("nome") == "consultar_preco" for r in resultados)
        or _oferta_do_turno(estado, resultados) is not None
    ):
        return None
    return (
        "o cliente pediu o preço antes e ainda não recebeu o valor. Chame `consultar_preco` com o "
        "que ele já disse (modelo, capacidade e condição) e escreva o preço " + _PEDIDO_DA_NOTA
    )


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017; spec 065): a nota do que a IA esqueceu, com os valores exatos.

    As mesmas condicoes do `processar`; a IA reescreve com as palavras dela. O valor vem da
    ferramenta, nunca do modelo: o Pix e a parcela exatos do preco (ou o valor da oferta, spec
    077) tem de estar no texto.
    """
    oferta = _oferta_nao_dita(estado, texto, resultados)
    achados = _achados(ctx, estado, texto, resultados)
    faltam = [] if achados is None else _o_que_falta(texto, *achados)
    if oferta is not None:
        faltam.append(f'o valor da oferta, sem mudar nenhum número: "{oferta}"')
    notas: list[str] = []
    if faltam:
        notas.append(
            "o cliente precisa ver o valor calculado pelo sistema e a sua resposta não o traz. "
            f"Diga-o {_PEDIDO_DA_NOTA}: " + "; ".join(faltam)
        )
    if pergunta := _falta_a_pergunta_da_oferta(ctx, estado, texto, resultados):
        notas.append(
            "a resposta faz uma oferta e não pergunta se o cliente a aceita. Termine com esta "
            f'pergunta: "{pergunta}"'
        )
    if notas:
        return ". ".join(notas)
    if achados is not None:
        return None
    return _nota_de_chamar_a_ferramenta(ctx, estado, texto, resultados)


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    """Atualiza o estado; o texto da IA sai intacto (spec 059: nada de frase colada), menos
    quando ele nao traz o valor da oferta que o cliente vai aceitar (spec 077)."""
    oferta = _oferta_nao_dita(estado, texto, resultados)
    if oferta is not None:
        texto = inserir_antes_da_pergunta(texto, oferta)
    atualizado = estado
    pendente = _pendencia(ctx, estado, texto, resultados)
    if pendente != estado.preco_pendente:
        atualizado = replace(atualizado, preco_pendente=pendente)
    # a estimativa fechada entra no estado como dita (a IA nao a repete a cada turno), mesmo que o
    # texto nao a traga: ela nao e mais colada
    achados = _achados(ctx, estado, texto, resultados)
    if achados is not None and achados[1] is not None:
        atualizado = replace(atualizado, estimativa_troca_dita=True)
    return SaidaProcessada(texto=texto, estado=None if atualizado == estado else atualizado)
