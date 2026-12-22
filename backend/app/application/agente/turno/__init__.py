"""Ganchos do turno do agente: tipos e a ORDEM FIXA em que os modulos rodam.

| Gancho | Ordem | Modulo (dono) |
|---|---|---|
| antes do LLM | 1 | `midia_nao_suportada` (spec 031) |
| | 2 | `guarda` (#99) |
| | 3 | `pedido_atendente` (#98) |
| | 4 | `registro` (#100) |
| | 5 | `marca_pedida` (spec 060; grava a ultima marca dita) |
| | 6 | `valores.antes` (spec 065; grava os valores que o cliente disse) |
| | 7 | `pedidos_preco` (#105) |
| | 8 | `perguntas.antes` (#107) |
| | 9 | `visita` (spec 073; pedido de ver o aparelho ou fechar na loja) |
| | 10 | `cor_mais_barata.antes` (spec 077; o aceite ou a recusa da cor oferecida) |
| | 11 | `capacidade_unica` (spec 078; a recusa da unica capacidade e o parecido) |
| | 12 | `desconto_pedido` (spec 028) |
| | 13 | `retorno.antes` (#222, spec 054) |
| | 14 | `repeticao.antes` (spec 010) |
| | 15 | `ameaca` (spec 024) |
| | 16 | `abertura` (spec 056; so na 1a resposta da conversa) |
| depois do texto | 1 | `falha_consulta` (spec 029) |
| | 2 | `preco_pedido` (PRD 008; rede minima, spec 054) |
| | 3 | `ameaca` (spec 024; aviso de handoff, spec 054) |
| | 4 | `valores.processar` (spec 065; valor sem origem: frase de reserva ou tira a frase) |
| | 5 | `cor_mais_barata` (spec 023; rede minima, spec 054) |
| | 6 | `repeticao.depois` (spec 010; so grava `ultima_resposta_ia`) |
| | 7 | `validacao_saida` (#102) |
| fim da rodada (garantia) | - | `invariante` (#98) |
| fim da rodada (observador) | - | `rastro` (#108) |

Spec 017 (T3): antes dos ganchos `depois`, o laco roda os `verificadores` (`preco_pedido.falta`,
`ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `troca_presumida.falta`,
`repeticao.falta`, `retorno.falta` (spec 054), `valores.falta` (spec 065: valor em R$ sem origem),
`objetivo.falta` (spec 052), `uma_pergunta.falta` (spec 037)); se o texto da IA falhar, ela
reescreve uma vez. Spec 052: a pergunta nunca e colada
nem cortada; se a reescrita nao resolver, a resposta sai como a IA escreveu e o turno grava o
evento `objetivo_nao_cumprido`.

Spec 054: nenhum gancho `depois` corta ou cola texto da IA. Excecoes: a rede minima dos valores
(`preco_pedido`, `cor_mais_barata`: so acrescentam a frase do valor, antes da pergunta), a
`validacao_saida`, a `falha_consulta` e o aviso fixo de handoff da `ameaca`. Troca presumida,
repeticao e retorno viram conferencia: o verificador pede a reescrita e, se ela nao resolver (ou
nao houver volta), a resposta sai como esta e o turno grava `conferencia_nao_cumprida`. A
`frase_retorno` e um fato (`retorno.antes`) consumido na entrega da resposta, nao no gancho.

Spec 017: elogio da escolha, apresentacao, lista de opcoes e linha do FAQ sairam do codigo (os
ganchos `aprovacao`, `apresentacao` e `perguntas.depois`): estilo e da IA, pelo prompt.

Cada modulo comeca no-op. O `ProcessarConversa` roda os ganchos; um gancho que levanta excecao so
vira log e nao derruba a rodada.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.agente.turno.tipos import (
    ContextoTurno,
    Eventos,
    GarantiaSaida,
    ObservadorRodada,
    ProcessadorEntrada,
    ProcessadorSaida,
    ResultadoEntrada,
    ResumoRodada,
    SaidaProcessada,
    Verificador,
)


@dataclass(frozen=True, slots=True)
class GanchosTurno:
    antes: tuple[ProcessadorEntrada, ...] = ()
    depois: tuple[ProcessadorSaida, ...] = ()
    garantia: GarantiaSaida | None = None
    observador: ObservadorRodada | None = None
    verificadores: tuple[Verificador, ...] = ()
    """Conferem o texto final da IA antes dos ganchos `depois`; falhou = uma reescrita pedida."""


def ganchos_padrao(*, observador: ObservadorRodada | None = None) -> GanchosTurno:
    """Os ganchos na ordem fixa. `observador` troca o do rastro (a composicao injeta o de SQL)."""
    # import tardio: os modulos importam os tipos deste pacote
    from app.application.agente.turno import (
        abertura,
        ameaca,
        capacidade_unica,
        cor_mais_barata,
        desconto_pedido,
        falha_consulta,
        guarda,
        invariante,
        marca_pedida,
        midia_nao_suportada,
        objetivo,
        pedido_atendente,
        pedidos_preco,
        perguntas,
        preco_pedido,
        rastro,
        registro,
        repeticao,
        retorno,
        troca_presumida,
        uma_pergunta,
        validacao_saida,
        valores,
        visita,
    )

    return GanchosTurno(
        antes=(
            midia_nao_suportada.processar,
            guarda.processar,
            pedido_atendente.processar,
            registro.processar,
            marca_pedida.processar,
            valores.antes,
            pedidos_preco.processar,
            perguntas.antes,
            visita.processar,
            cor_mais_barata.antes,
            capacidade_unica.antes,
            desconto_pedido.antes,
            retorno.antes,
            repeticao.antes,
            ameaca.antes,
            abertura.processar,
        ),
        depois=(
            falha_consulta.processar,
            preco_pedido.processar,
            ameaca.processar,
            valores.processar,
            cor_mais_barata.processar,
            repeticao.depois,
            validacao_saida.processar,
        ),
        garantia=invariante.garantir,
        observador=observador or rastro.observar,
        verificadores=(
            preco_pedido.falta,
            ameaca.falta,
            desconto_pedido.falta,
            cor_mais_barata.falta,
            troca_presumida.falta,
            repeticao.falta,
            retorno.falta,
            valores.falta,
            objetivo.falta,
            uma_pergunta.falta,
        ),
    )


__all__ = [
    "ContextoTurno",
    "Eventos",
    "GanchosTurno",
    "GarantiaSaida",
    "ObservadorRodada",
    "ProcessadorEntrada",
    "ProcessadorSaida",
    "ResultadoEntrada",
    "ResumoRodada",
    "SaidaProcessada",
    "Verificador",
    "ganchos_padrao",
]
