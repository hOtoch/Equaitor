"""Ferramentas do agente. O LLM conversa e chama estas funcoes; o CODIGO decide.

A trava de preco vive em `calcular_proposta`: com a ficha incompleta ela devolve so as
pendencias (nunca um valor). `consultar_estoque` nunca devolve preco. O estado e imutavel:
cada execucao devolve um novo `EstadoAtendimento`; persistir e registrar eventos fica com o
orquestrador.
"""

from __future__ import annotations

import json
import logging
import traceback
from dataclasses import replace
from typing import Any

from app.application.agente.aceite import parece_aceite
from app.application.agente.contexto import (
    ContextoFerramentas,
    ErroFerramenta,
    PedidoSemModelo,
)
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.proposta import FRASE_OBRIGATORIA
from app.application.config.modelos import LojaNaoEncontrada
from app.application.estoque import EstoqueIndisponivel
from app.application.llm import DefinicaoFerramenta
from app.domain.proximo_passo import Candidato
from app.domain.transferencia import MotivoTransferencia

from . import (
    cliente,
    compra,
    concorrente,
    estoque,
    fechamento,
    foto,
    interesse,
    memoria,
    negociacao,
    preco,
    recomendacao,
    recontato,
    retirada,
    usado,
    visita,
)
from ._comum import (
    Ferramenta,
    ResultadoFerramenta,
    _com_formas_na_pergunta,
    _Handler,
    _Saida,
    _sem_acordo_velho,
    _sem_confirmacao_velha,
)
from .usado import cliente_falou_de_troca

__all__ = [
    "FRASE_OBRIGATORIA",
    "CatalogoFerramentas",
    "ContextoFerramentas",
    "ErroFerramenta",
    "Ferramenta",
    "ResultadoFerramenta",
    "cliente_falou_de_troca",
    "parece_aceite",
]

log = logging.getLogger(__name__)

_RESUMO_MAX = 400

# Erros das ferramentas: o LLM recebe a frase pronta para o cliente (sem termo tecnico) e a ordem de
# nunca falar de erro ou sistema (M21, #220). So vai em resultado com `erro=True`.
INSTRUCAO_SEM_TERMO_TECNICO = (
    "Nunca fale de erro ou sistema ao cliente: use a mensagem_ao_cliente (ou algo parecido, "
    "curto e natural), sem citar valores, e siga a conversa."
)
# Sem promessa sem dono (spec 029): a consulta que falha e repetida uma vez; falhando de novo, o
# gancho `turno/falha_consulta` passa a conversa ao vendedor e o cliente recebe esta frase.
MSG_CLIENTE_ESTOQUE = "Vou pedir pro vendedor confirmar isso pra você, ele já te chama."
MSG_CLIENTE_GENERICA = "Não consegui fazer isso agora."
"""So o fato, sem pergunta: o objetivo do turno (spec 052) continua o mesmo."""
_TENTATIVAS = 2  # a primeira e uma nova tentativa
_TRACEBACK_MAX = 1500

# Consultas so de leitura (estoque, preco, recomendacao): a falha inesperada delas e repetida uma
# vez. Ferramenta que envia foto, registra ou chama o vendedor nunca repete (duplicaria o efeito);
# `EstoqueIndisponivel` repete em qualquer uma. Na duvida, a ferramenta fica fora do conjunto.
CONSULTAS_SEM_EFEITO = frozenset(
    {
        "consultar_estoque",
        "confirmar_item",
        "consultar_preco",
        "recomendar_aparelho",
        "sugerir_upgrade",
    }
)

# Ordem fixa das definicoes oferecidas ao LLM (cache do prefixo: nunca reordenar). Primeiro as
# ferramentas que ja existiam, na ordem de sempre; depois as dos modulos reservados.
_ORDEM_ORIGINAL = (
    "registrar_interesse",
    "consultar_estoque",
    "confirmar_item",
    "registrar_usado",
    "registrar_compra",
    "registrar_leitura_imagem",
    "calcular_proposta",
    "liberar_desconto",
    "confirmar_pedido",
    "fechar_acordo",
    "chamar_vendedor",
)


def _juntar(*grupos: list[Ferramenta]) -> list[Ferramenta]:
    todas = {f.definicao.nome: f for grupo in grupos for f in grupo}
    originais = [todas[nome] for nome in _ORDEM_ORIGINAL]
    novas = [f for f in todas.values() if f.definicao.nome not in _ORDEM_ORIGINAL]
    return originais + novas


FERRAMENTAS: list[Ferramenta] = _juntar(
    interesse.FERRAMENTAS,
    estoque.FERRAMENTAS,
    usado.FERRAMENTAS,
    compra.FERRAMENTAS,
    negociacao.FERRAMENTAS,
    fechamento.FERRAMENTAS,
    cliente.FERRAMENTAS,
    preco.FERRAMENTAS,
    recomendacao.FERRAMENTAS,
    retirada.FERRAMENTAS,
    foto.FERRAMENTAS,
    recontato.FERRAMENTAS,
    concorrente.FERRAMENTAS,
    visita.FERRAMENTAS,
    memoria.FERRAMENTAS,
)


def _erro_ao_cliente(
    conteudo: dict[str, Any], mensagem: str = MSG_CLIENTE_GENERICA
) -> dict[str, Any]:
    """O conteudo de erro com a frase para o cliente e a instrucao; o que ja veio fica."""
    conteudo.setdefault("mensagem_ao_cliente", mensagem)
    conteudo.setdefault("instrucao", INSTRUCAO_SEM_TERMO_TECNICO)
    return conteudo


def _passo_e_extras_do_erro(
    exc: ErroFerramenta,
) -> tuple[str, dict[str, Any], Candidato | None]:
    """A mensagem, os extras (sem o `passo`) e o passo que o erro carrega."""
    extras = dict(exc.extras)
    passo = extras.pop("passo", None)
    return str(exc), extras, passo


def _sem_modelo(
    exc: PedidoSemModelo, estado: EstadoAtendimento
) -> tuple[dict[str, Any], EstadoAtendimento]:
    """O pedido sem modelo (so a marca ou varios modelos) como resultado, nao como erro (spec 062).

    `status`, os extras e a `instrucao`; nenhuma `mensagem_ao_cliente`. A condicao que o cliente
    citou ("iPhone seminovo") vai para a ficha, se ela ainda nao tem uma."""
    so_a_marca = "marca" in exc.extras
    status = "so_a_marca" if so_a_marca else "modelo_ambiguo"
    citada = {"condicao": None if exc.condicao is None else exc.condicao.value}
    conteudo = {
        "status": status,
        **exc.extras,
        **(citada if so_a_marca else {}),
        "instrucao": str(exc),
    }
    interesse = estado.ficha.interesse
    if exc.condicao is not None and interesse.condicao is None:
        ficha = replace(estado.ficha, interesse=replace(interesse, condicao=exc.condicao))
        estado = replace(estado, ficha=ficha)
    return conteudo, estado


class _ConsultaFalhou(Exception):
    """A ferramenta falhou nas duas tentativas (estoque fora ou falha inesperada)."""

    def __init__(self, estoque: bool, rastro: str | None = None) -> None:
        super().__init__("consulta falhou")
        self.estoque = estoque
        self.rastro = rastro
        """O traceback da falha inesperada (None quando foi o estoque fora)."""


def _consulta_falhou(estoque: bool) -> dict[str, Any]:
    """O resultado das duas falhas: o sinal `transferir` e a frase do vendedor para o cliente."""
    return _erro_ao_cliente(
        {
            "erro": "resposta pendente",
            "status": "estoque_indisponivel" if estoque else "consulta_falhou",
            "transferir": MotivoTransferencia.CONSULTA_FALHOU.value,
            "mensagem": (
                "Não consegui confirmar isso agora e o vendedor já foi acionado. Diga ao cliente "
                "só a mensagem_ao_cliente, sem citar valores e sem prometer retorno seu."
            ),
        },
        MSG_CLIENTE_ESTOQUE,
    )


def _resumir(conteudo: dict[str, Any]) -> str:
    texto = json.dumps(conteudo, ensure_ascii=False)
    return texto if len(texto) <= _RESUMO_MAX else texto[: _RESUMO_MAX - 1] + "…"


class CatalogoFerramentas:
    """Definicoes oferecidas ao LLM e execucao delas (sem excecao para erro do LLM)."""

    def __init__(self) -> None:
        self._handlers: dict[str, _Handler] = {f.definicao.nome: f.handler for f in FERRAMENTAS}

    def definicoes(self) -> list[DefinicaoFerramenta]:
        return [f.definicao for f in FERRAMENTAS]

    async def executar(
        self,
        nome: str,
        entrada: dict[str, Any],
        estado: EstadoAtendimento,
        ctx: ContextoFerramentas,
    ) -> ResultadoFerramenta:
        conteudo, novo, erro, antes, passo = await self._rodar(nome, entrada, estado, ctx)
        evento = {
            "tipo": "ferramenta",
            "nome": nome,
            "entrada": entrada,
            "resultado_resumido": _resumir(conteudo),
            "erro": erro,
        }
        return ResultadoFerramenta(conteudo, novo, [*antes, evento], erro, passo)

    @staticmethod
    async def _com_nova_tentativa(
        nome: str,
        handler: _Handler,
        entrada: dict[str, Any],
        estado: EstadoAtendimento,
        ctx: ContextoFerramentas,
    ) -> tuple[_Saida, dict[str, Any]]:
        """Roda a ferramenta; estoque fora repete uma vez, na hora, em qualquer ferramenta.

        A falha inesperada so repete nas consultas de `CONSULTAS_SEM_EFEITO`; nas demais (foto,
        registro, vendedor) a primeira falha ja e a final. Erro de regra (`ErroFerramenta`) e loja
        inexistente sobem sem repetir. Na falha final, levanta `_ConsultaFalhou` (o executor
        devolve o sinal de transferencia).
        """
        for tentativa in range(1, _TENTATIVAS + 1):
            try:
                saida = await handler(entrada, estado, ctx)
                return saida, await _com_formas_na_pergunta(saida, ctx)
            except (ErroFerramenta, PedidoSemModelo, LojaNaoEncontrada):
                raise
            except Exception as exc:
                estoque = isinstance(exc, EstoqueIndisponivel)
                if estoque:
                    log.warning(
                        "ferramenta %s: estoque indisponivel (tentativa %d)", nome, tentativa
                    )
                else:
                    log.exception("ferramenta %s falhou (tentativa %d)", nome, tentativa)
                repete = estoque or nome in CONSULTAS_SEM_EFEITO
                if tentativa == _TENTATIVAS or not repete:
                    rastro = None if estoque else traceback.format_exc()[-_TRACEBACK_MAX:]
                    raise _ConsultaFalhou(estoque, rastro) from exc
        raise AssertionError("inalcancavel")  # pragma: no cover

    async def _rodar(
        self,
        nome: str,
        entrada: dict[str, Any],
        estado: EstadoAtendimento,
        ctx: ContextoFerramentas,
    ) -> tuple[dict[str, Any], EstadoAtendimento, bool, list[dict[str, Any]], Candidato | None]:
        handler = self._handlers.get(nome)
        if handler is None:
            desconhecida = {"erro": f"Ferramenta desconhecida: {nome}."}
            return _erro_ao_cliente(desconhecida), estado, True, [], None
        if not isinstance(entrada, dict):
            erro = {"erro": "A entrada da ferramenta deve ser um objeto JSON."}
            return _erro_ao_cliente(erro), estado, True, [], None
        try:
            saida, conteudo = await self._com_nova_tentativa(nome, handler, entrada, estado, ctx)
        except PedidoSemModelo as pedido:
            conteudo_sem_modelo, estado_sem_modelo = _sem_modelo(pedido, estado)
            return conteudo_sem_modelo, estado_sem_modelo, False, [], pedido.passo
        except ErroFerramenta as exc:
            mensagem, extras, passo = _passo_e_extras_do_erro(exc)
            return _erro_ao_cliente({"erro": mensagem, **extras}), estado, True, [], passo
        except _ConsultaFalhou as falha:
            eventos: list[dict[str, Any]] = []
            if falha.rastro is not None:
                # o diagnostico que o painel e a qualidade da IA leem (antes gravado pelo turno)
                eventos.append(
                    {
                        "tipo": "ferramenta_erro",
                        "nome": nome,
                        "entrada": entrada,
                        "traceback": falha.rastro,
                    }
                )
            return _consulta_falhou(falha.estoque), estado, True, eventos, None
        except LojaNaoEncontrada:
            erro = {"erro": "Loja não encontrada. Chame o vendedor."}
            return _erro_ao_cliente(erro), estado, True, [], None
        novo = _sem_confirmacao_velha(estado, saida.estado)
        return conteudo, _sem_acordo_velho(estado, novo), False, list(saida.eventos), saida.passo
