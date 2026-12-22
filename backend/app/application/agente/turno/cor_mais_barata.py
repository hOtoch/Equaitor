"""Cor mais barata (spec 023): depois do preco, o desconto ou o desinteresse abrem com a outra cor.

Caso de origem (rodada 4, 2026-12-09): o cliente viu o preco da cor mais cara, disse que achou caro
e a IA foi direto aos degraus de desconto, sem avisar que a mesma opcao (modelo, capacidade e
condicao) saia por menos em outra cor. A regra e do codigo, nao do prompt (CLAUDE.md 1.1):

- Quando um texto do cliente no turno mostra desinteresse ou pede desconto (`mostra_desinteresse`)
  e o estado tem o `preco_mostrado`, o gancho busca a cor mais barata do mesmo aparelho
  (`cor_mais_barata`) e, se ela existe e a chave `modelo|capacidade|condicao` ainda nao esta em
  `oferta_cor_barata_feita`, garante na resposta o `texto_pronto` ("Na cor Rosa ele sai por R$ ...
  a vista."), com o valor calculado pela mesma conta do preco a vista da `consultar_preco`.
- A oferta sai UMA vez por aparelho e vem ANTES dos degraus: `liberar_desconto` chama a mesma
  `oferta_da_cor_barata` e, havendo oferta, devolve-a no lugar do degrau (e marca como feita). Nesse
  caso o gancho nao decide nada: so garante que o texto da ferramenta esta na resposta.
- Mesmo desenho do `preco_pedido`: o verificador `falta` pede a IA que diga o valor com as palavras
  dela; se ainda assim faltar, `processar` acrescenta so a frase do `texto_pronto` com
  `inserir_antes_da_pergunta` (spec 054: antes da ultima pergunta da IA, sem mexer no resto).
  Mensagem pronta de ferramenta (ficha, fechamento) nunca e tocada.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, replace
from decimal import InvalidOperation
from typing import Any

from app.application.agente.aceite import aceita_oferta
from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.preco import _a_vista
from app.application.agente.texto_resposta import e_mensagem_pronta
from app.application.agente.turno.tipos import (
    ContextoTurno,
    ResultadoEntrada,
    SaidaProcessada,
)
from app.application.estoque import EstoqueIndisponivel
from app.domain.aceite_da_oferta import forma_perguntada, quer_fechar
from app.domain.cores import (
    cor_ao_cliente,
    cor_mais_barata,
    cores_da_fala,
    familia_da_cor,
    lista_de_cores,
)
from app.domain.desinteresse import mostra_desinteresse
from app.domain.estoque import ItemEstoque
from app.domain.ficha import pendencias
from app.domain.perguntas_resposta import inserir_antes_da_pergunta
from app.domain.proximo_passo import DUAS_CORES, Candidato, Passo

EVENTO_OFERECIDA = "cor_mais_barata_oferecida"
_VALOR = re.compile(r"R\$\s*[\d.,]+")
_FERRAMENTA = "liberar_desconto"


@dataclass(frozen=True, slots=True)
class OfertaCorBarata:
    chave: str
    sku: str
    cor: str
    texto_pronto: str

    def para_dict(self) -> dict[str, Any]:
        """O que `liberar_desconto` devolve ao modelo (e o gancho le de volta do resultado)."""
        return {
            "cor_mais_barata_oferecida": True,
            "chave": self.chave,
            "sku": self.sku,
            "cor": self.cor,
            "texto_pronto": self.texto_pronto,
        }


def chave_do_aparelho(item: ItemEstoque) -> str:
    """A chave da oferta feita: o aparelho sem a cor, `modelo|capacidade|condicao`."""
    return f"{item.modelo.nome}|{item.capacidade}|{item.condicao.value}"


async def oferta_da_cor_barata(
    ctx: ContextoFerramentas, estado: EstadoAtendimento
) -> OfertaCorBarata | None:
    """A oferta da cor mais barata do aparelho cujo preco foi mostrado; None se nao ha preco
    mostrado, a oferta ja foi feita para o aparelho, o preco ja e o da cor mais barata ou a conta
    nao fecha (estoque fora, loja sem regras de preco). Nao muda o estado."""
    mostrado = estado.preco_mostrado
    sku = mostrado.get("sku") if mostrado else None
    if not isinstance(sku, str):
        return None
    try:
        referencia = await ctx.estoque.obter(ctx.loja_id, sku)
        if referencia is None or chave_do_aparelho(referencia) in estado.oferta_cor_barata_feita:
            return None
        todos = await ctx.estoque.buscar(ctx.loja_id, referencia.modelo)
        # cor recusada ("nada de rosa") nunca e oferecida (revisao do PR #393)
        aceitos = [
            i for i in todos if not (i.cor and familia_da_cor(i.cor) in estado.cores_recusadas)
        ]
        barata = cor_mais_barata(aceitos, referencia)
        cores = lista_de_cores([barata]) if barata is not None else ()
        if barata is None or not cores:
            return None
        a_vista = await _a_vista(ctx, barata.preco_pix)
    except (EstoqueIndisponivel, ErroFerramenta, InvalidOperation):
        return None
    texto = f"Na cor {cores[0]} ele sai por {destacar(str(a_vista))} à vista."
    return OfertaCorBarata(chave_do_aparelho(referencia), barata.sku, cores[0], texto)


def com_oferta_feita(estado: EstadoAtendimento, oferta: OfertaCorBarata) -> EstadoAtendimento:
    """Marca a cor como oferecida. O proximo "sim" pode ser a ela: a oferta (ou a ficha) da cor
    anterior deixa de valer, e a cor fica em duvida ate o cliente dizer qual e (spec 077, PR #515).
    Com o pedido ja confirmado nada disso muda."""
    novo = replace(estado, oferta_cor_barata_feita=(*estado.oferta_cor_barata_feita, oferta.chave))
    if estado.pedido_confirmado or estado.acordo is not None:
        return novo
    return replace(
        novo,
        cor_barata_oferecida={
            "sku": oferta.sku,
            "cor": oferta.cor,
            "no_lugar_de": _aparelho_da_ficha(estado),
        },
        oferta=None,
        confirmacao=None,
        ficha_desatualizada=estado.confirmacao is not None or estado.ficha_desatualizada,
    )


def _aparelho_da_ficha(estado: EstadoAtendimento) -> str:
    i = estado.ficha.interesse
    return f"{i.modelo.nome if i.modelo else None}|{i.capacidade}|{i.cor}"


def cor_em_duvida(estado: EstadoAtendimento) -> dict[str, Any] | None:
    """A cor mais barata oferecida, enquanto o cliente nao disse com qual fica. O aparelho da ficha
    que mudou (a IA registrou a escolha) resolve a duvida. O codigo nunca troca o aparelho."""
    oferecida = estado.cor_barata_oferecida
    if oferecida is None or oferecida.get("no_lugar_de") != _aparelho_da_ficha(estado):
        return None
    return oferecida


def pergunta_da_cor(estado: EstadoAtendimento, oferecida: dict[str, Any]) -> Candidato:
    """O passo "qual das duas cores?", com a oferecida e a da ficha."""
    atual = estado.ficha.interesse.cor
    cores = [str(oferecida["cor"]), *([cor_ao_cliente(atual)] if atual else [])]
    return Candidato(Passo.COR, "cor_mais_barata", {"cores": ", ".join(cores), DUAS_CORES: "sim"})


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    """A resposta do cliente a cor oferecida (spec 077). Ficar com a cor da ficha, ou recusar a
    oferecida, encerra a duvida, mesmo junto de uma pergunta; um "sim" ou "vou levar" sem dizer a
    cor faz a IA perguntar qual das duas."""
    if estado.cor_barata_oferecida is None:
        return ResultadoEntrada(estado=estado)
    encerrada = replace(estado, cor_barata_oferecida=None)
    oferecida = cor_em_duvida(estado)
    if oferecida is None:
        return ResultadoEntrada(estado=encerrada)
    fala = "\n".join(ctx.textos)
    familia = familia_da_cor(str(oferecida["cor"]))
    da_ficha = familia_da_cor(estado.ficha.interesse.cor or "")
    cores = cores_da_fala(fala)
    # duas cores da mesma familia (dois azuis): "o azul" nao diz qual
    fica = da_ficha is not None and da_ficha != familia and cores.pedidas == (da_ficha,)
    if familia in cores.recusadas or fica:
        return ResultadoEntrada(estado=encerrada)
    if cores.pedidas or pendencias(estado.ficha):
        return ResultadoEntrada(estado=estado)
    if quer_fechar(fala) or aceita_oferta(fala, forma_perguntada(fala)):
        return ResultadoEntrada(estado=estado, candidatos=(pergunta_da_cor(estado, oferecida),))
    return ResultadoEntrada(estado=estado)


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return re.sub(r"[\s*_]+", " ", sem_acento).strip()


def _ja_traz_o_valor(texto: str, texto_pronto: str) -> bool:
    valor = _VALOR.search(texto_pronto)
    return valor is not None and _normalizar(valor.group()) in _normalizar(texto)


def _da_ferramenta(resultados: Sequence[dict[str, Any]]) -> OfertaCorBarata | None:
    """A oferta que `liberar_desconto` fez neste turno (ja marcada como feita no estado)."""
    achada: OfertaCorBarata | None = None
    for r in resultados:
        saida = r.get("saida")
        if r.get("nome") != _FERRAMENTA or r.get("erro") or not isinstance(saida, dict):
            continue
        if saida.get("cor_mais_barata_oferecida") is not True:
            continue
        campos = [saida.get(c) for c in ("chave", "sku", "cor", "texto_pronto")]
        if all(isinstance(c, str) and c for c in campos):
            achada = OfertaCorBarata(*campos)  # type: ignore[arg-type]
    return achada


async def _decidir(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> tuple[OfertaCorBarata, bool] | None:
    """(oferta, ja marcada no estado); None se o gancho nao age neste turno."""
    if not texto.strip() or e_mensagem_pronta(texto, resultados):
        return None
    da_ferramenta = _da_ferramenta(resultados)
    if da_ferramenta is not None:
        return da_ferramenta, True
    if estado.preco_mostrado is None or ctx.estoque is None or ctx.config is None:
        return None
    if not any(mostra_desinteresse(t) for t in ctx.textos):
        return None
    ferramentas = ContextoFerramentas(
        loja_id=ctx.loja_id,
        lead_id=ctx.lead_id,
        estoque=ctx.estoque,
        config=ctx.config,
        hoje=ctx.hoje,
    )
    oferta = await oferta_da_cor_barata(ferramentas, estado)
    return (oferta, False) if oferta is not None else None


async def falta(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> str | None:
    """Verificador (spec 017): a nota da cor mais barata que a IA esqueceu de oferecer.

    As mesmas condicoes do `processar`; a IA reescreve com as palavras dela antes de o gancho
    colar o texto pronto. O valor vem do codigo, nunca do modelo.
    """
    decisao = await _decidir(ctx, estado, texto, resultados)
    if decisao is None or _ja_traz_o_valor(texto, decisao[0].texto_pronto):
        return None
    return (
        "o cliente achou caro ou pediu desconto e o mesmo aparelho sai por menos em outra cor. "
        "Antes de falar de desconto, ofereça essa cor com as suas palavras, sem mudar nenhum "
        f'número: "{decisao[0].texto_pronto}"'
    )


async def processar(
    ctx: ContextoTurno,
    estado: EstadoAtendimento,
    texto: str,
    resultados: Sequence[dict[str, Any]],
) -> SaidaProcessada:
    if estado.handoff_solicitado:
        # a rodada ja passou ao vendedor (ex.: a ameaca sem desconto trocou o texto pelo aviso
        # fixo): nenhuma oferta entra no aviso (revisao do PR #492)
        return SaidaProcessada(texto=texto)
    decisao = await _decidir(ctx, estado, texto, resultados)
    if decisao is None:
        return SaidaProcessada(texto=texto)
    oferta, ja_marcada = decisao
    evento = (EVENTO_OFERECIDA, {"sku": oferta.sku, "cor": oferta.cor, "chave": oferta.chave})
    novo_estado = None if ja_marcada else com_oferta_feita(estado, oferta)
    if _ja_traz_o_valor(texto, oferta.texto_pronto):
        return SaidaProcessada(texto=texto, eventos=(evento,), estado=novo_estado)
    return SaidaProcessada(
        texto=inserir_antes_da_pergunta(texto, oferta.texto_pronto),
        eventos=(evento,),
        estado=novo_estado,
    )
