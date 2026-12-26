"""Apontamentos de erro da IA (spec 033): tipos de saida e a porta do repositorio.

Aqui ficam os tipos de saida, as portas e os casos de uso: a loja aponta, edita, retira e lista
(`CasosApontamentosLoja`); a equipe ve a fila anonimizada, conta os pendentes e decide
(`CasosApontamentosAdmin`). Quem comita e o chamador (a rota): o repositorio so faz
`flush`/`execute`.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Protocol
from uuid import UUID

from app.application.regras_equipe import (
    RegraEquipe,
    RepositorioRegrasEquipe,
    criar_regra_conferida,
)
from app.application.relogio import RelogioParedePort
from app.domain.anonimizar import anonimizar
from app.domain.apontamentos import (
    ApontamentoInvalido,
    OrigemApontamento,
    SituacaoApontamento,
    conferir_pendente,
    decidir,
    validar_apontamento,
    validar_regra,
)

POR_PAGINA_PADRAO = 20


@dataclass(frozen=True, slots=True)
class NovoApontamento:
    loja_id: UUID
    conversa_id: UUID | None
    mensagem_id: UUID | None
    usuario_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None = None


@dataclass(frozen=True, slots=True)
class Apontamento:
    id: UUID
    loja_id: UUID
    conversa_id: UUID | None
    mensagem_id: UUID | None
    usuario_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_por: UUID | None
    decidido_em: datetime | None
    criado_em: datetime
    atualizado_em: datetime
    lead_id: UUID | None = None
    """Lead da conversa (o painel abre a conversa por ele); `None` = conversa apagada."""


@dataclass(frozen=True, slots=True)
class ApontamentoDaFila:
    """Linha da fila do admin: o apontamento mais o que falta para anonimizar e identificar.

    `nomes_lead` sao os nomes do cliente da conversa (vazio se a conversa sumiu); o caso de uso
    passa isso a `domain.anonimizar.anonimizar` antes de mostrar o texto, a correcao e o motivo.
    """

    apontamento: Apontamento
    loja_nome: str
    nomes_lead: tuple[str, ...] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class PaginaApontamentos:
    itens: list[Apontamento]
    total: int


@dataclass(frozen=True, slots=True)
class PaginaFila:
    itens: list[ApontamentoDaFila]
    total: int


@dataclass(frozen=True, slots=True)
class MensagemApontavel:
    """O que o caso de uso precisa saber da mensagem que a loja quer apontar."""

    id: UUID
    loja_id: UUID
    conversa_id: UUID
    autor: str
    conteudo: str | None
    canal: str
    """Canal da conversa (`webchat` = simulador)."""
    telefone_lead: str | None = None
    """Telefone do lead (`demo:...` = lead de demonstracao do simulador)."""


@dataclass(frozen=True, slots=True)
class Decisao:
    """Resultado de decidir: sem o texto do apontamento (o admin so ve a versao anonimizada)."""

    apontamento_id: UUID
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_em: datetime
    regra: RegraEquipe | None = None


class ApontamentoNaoEncontrado(Exception):
    def __init__(self, apontamento_id: object) -> None:
        super().__init__(f"apontamento nao encontrado: {apontamento_id}")
        self.apontamento_id = apontamento_id


class MensagemNaoEncontrada(Exception):
    """A mensagem nao existe ou e de outra loja."""

    def __init__(self, mensagem_id: object) -> None:
        super().__init__(f"mensagem nao encontrada: {mensagem_id}")
        self.mensagem_id = mensagem_id


class MensagemNaoApontavel(Exception):
    """So mensagem da IA pode ser apontada."""

    def __init__(self) -> None:
        super().__init__("So da para apontar erro em mensagem da IA.")


class LeitorMensagens(Protocol):
    async def obter(self, loja_id: UUID, mensagem_id: UUID) -> MensagemApontavel | None:
        """`None` se a mensagem nao existe ou e de outra loja."""
        ...


class RepositorioApontamentos(Protocol):
    async def criar(self, novo: NovoApontamento) -> Apontamento:
        """Grava pendente, com `criado_em` e `atualizado_em`."""
        ...

    async def obter(self, loja_id: UUID, apontamento_id: UUID) -> Apontamento | None:
        """`None` se nao existe ou e de outra loja."""
        ...

    async def obter_por_id(self, apontamento_id: UUID) -> Apontamento | None:
        """Sem filtrar a loja: so a equipe (admin geral) usa, para decidir."""
        ...

    async def atualizar_se_pendente(
        self, loja_id: UUID, apontamento_id: UUID, correcao: str, motivo: str | None
    ) -> bool:
        """Troca correcao e motivo so se ainda estiver pendente (condicional no banco)."""
        ...

    async def apagar_se_pendente(self, loja_id: UUID, apontamento_id: UUID) -> bool:
        """Retira o apontamento so se ainda estiver pendente (condicional no banco)."""
        ...

    async def decidir_se_pendente(
        self,
        apontamento_id: UUID,
        situacao: SituacaoApontamento,
        nota: str | None,
        decidido_por: UUID | None,
        decidido_em: datetime,
    ) -> bool:
        """Grava a decisao so se ainda estiver pendente (duas decisoes juntas: so uma vale)."""
        ...

    async def listar_da_loja(
        self,
        loja_id: UUID,
        *,
        situacao: SituacaoApontamento | None = None,
        conversa_id: UUID | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaApontamentos:
        """Do mais recente para o mais antigo; `total` ignora a paginacao."""
        ...

    async def listar_fila(
        self,
        *,
        loja_id: UUID | None = None,
        situacao: SituacaoApontamento | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaFila:
        """Fila geral da equipe, do mais antigo para o mais recente (quem espera ha mais tempo)."""
        ...

    async def contar_pendentes(self) -> int:
        """Pendentes de todas as lojas (o contador do menu do admin)."""
        ...


def origem_da_conversa(canal: str, telefone_lead: str | None) -> OrigemApontamento:
    """Conversa do simulador (canal `webchat` ou lead `demo:`) ou conversa real."""
    if canal == "webchat" or (telefone_lead or "").startswith("demo:"):
        return OrigemApontamento.SIMULADOR
    return OrigemApontamento.CONVERSA


class CasosApontamentosLoja:
    """A loja aponta, edita, retira (so pendente) e acompanha seus apontamentos."""

    def __init__(self, apontamentos: RepositorioApontamentos, mensagens: LeitorMensagens) -> None:
        self._apontamentos = apontamentos
        self._mensagens = mensagens

    async def apontar(
        self,
        loja_id: UUID,
        usuario_id: UUID | None,
        mensagem_id: UUID,
        correcao: str,
        motivo: str | None,
    ) -> Apontamento:
        certa, motivo_limpo = validar_apontamento(correcao, motivo)
        mensagem = await self._mensagens.obter(loja_id, mensagem_id)
        if mensagem is None:
            raise MensagemNaoEncontrada(mensagem_id)
        if mensagem.autor != "ia":
            raise MensagemNaoApontavel
        return await self._apontamentos.criar(
            NovoApontamento(
                loja_id=loja_id,
                conversa_id=mensagem.conversa_id,
                mensagem_id=mensagem.id,
                usuario_id=usuario_id,
                origem=origem_da_conversa(mensagem.canal, mensagem.telefone_lead),
                texto_original=mensagem.conteudo or "",
                correcao=certa,
                motivo=motivo_limpo,
            )
        )

    async def editar(
        self, loja_id: UUID, apontamento_id: UUID, correcao: str, motivo: str | None
    ) -> Apontamento:
        atual = await self._apontamentos.obter(loja_id, apontamento_id)
        if atual is None:
            raise ApontamentoNaoEncontrado(apontamento_id)
        conferir_pendente(atual.situacao)
        certa, motivo_limpo = validar_apontamento(correcao, motivo)
        # condicional no banco: se a equipe decidiu entre a leitura e a gravacao, nao grava
        if not await self._apontamentos.atualizar_se_pendente(
            loja_id, apontamento_id, certa, motivo_limpo
        ):
            conferir_pendente(SituacaoApontamento.RESOLVIDO)  # levanta ApontamentoTravado
        editado = await self._apontamentos.obter(loja_id, apontamento_id)
        if editado is None:  # pragma: no cover - so some se alguem apagou no meio
            raise ApontamentoNaoEncontrado(apontamento_id)
        return editado

    async def retirar(self, loja_id: UUID, apontamento_id: UUID) -> None:
        atual = await self._apontamentos.obter(loja_id, apontamento_id)
        if atual is None:
            raise ApontamentoNaoEncontrado(apontamento_id)
        conferir_pendente(atual.situacao)
        if not await self._apontamentos.apagar_se_pendente(loja_id, apontamento_id):
            conferir_pendente(SituacaoApontamento.RESOLVIDO)  # levanta ApontamentoTravado

    async def listar(
        self,
        loja_id: UUID,
        *,
        situacao: SituacaoApontamento | None = None,
        conversa_id: UUID | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaApontamentos:
        """Do mais recente ao mais antigo, com o texto original como esta (e a nota da equipe)."""
        return await self._apontamentos.listar_da_loja(
            loja_id,
            situacao=situacao,
            conversa_id=conversa_id,
            pagina=pagina,
            por_pagina=por_pagina,
        )


class CasosApontamentosAdmin:
    """A equipe (admin geral) ve a fila anonimizada, conta os pendentes e decide."""

    def __init__(
        self,
        apontamentos: RepositorioApontamentos,
        regras: RepositorioRegrasEquipe,
        relogio: RelogioParedePort,
    ) -> None:
        self._apontamentos = apontamentos
        self._regras = regras
        self._relogio = relogio

    async def fila(
        self,
        *,
        loja_id: UUID | None = None,
        situacao: SituacaoApontamento | None = None,
        pagina: int = 1,
        por_pagina: int = POR_PAGINA_PADRAO,
    ) -> PaginaFila:
        """Texto original, correcao e motivo anonimizados (nomes do lead, telefone, CPF...)."""
        bruta = await self._apontamentos.listar_fila(
            loja_id=loja_id, situacao=situacao, pagina=pagina, por_pagina=por_pagina
        )
        return PaginaFila(itens=[_anonimizado(i) for i in bruta.itens], total=bruta.total)

    async def contar_pendentes(self) -> int:
        return await self._apontamentos.contar_pendentes()

    async def decidir(
        self,
        apontamento_id: UUID,
        situacao: SituacaoApontamento,
        nota: str | None,
        regra: str | None,
        decidido_por: UUID | None,
    ) -> Decisao:
        """Decide um pendente; com `virou_regra` e texto em `regra`, cria a regra da loja.

        Tudo na transacao de quem chama (a rota comita): a regra e a decisao entram juntas ou
        nenhuma entra. Limite de 30 regras, texto de ate 300 caracteres.
        """
        atual = await self._apontamentos.obter_por_id(apontamento_id)
        if atual is None:
            raise ApontamentoNaoEncontrado(apontamento_id)
        nova_situacao, nota_validada = decidir(atual.situacao, situacao, nota)
        texto_regra = (regra or "").strip() or None
        if texto_regra is not None and nova_situacao is not SituacaoApontamento.VIROU_REGRA:
            raise ApontamentoInvalido("regra", "A regra so vale quando a decisao e vira regra")
        if texto_regra is not None:
            validar_regra(texto_regra)  # 422 antes de tocar no banco
        agora = self._relogio.agora()
        # a regra primeiro: se o limite estourar, nada foi decidido
        nova_regra: RegraEquipe | None = None
        if texto_regra is not None:
            nova_regra = await criar_regra_conferida(
                self._regras,
                atual.loja_id,
                texto_regra,
                apontamento_id=apontamento_id,
                criado_por=decidido_por,
            )
        # condicional no banco: duas decisoes juntas, so uma vale (o rollback desfaz a regra)
        if not await self._apontamentos.decidir_se_pendente(
            apontamento_id, nova_situacao, nota_validada, decidido_por, agora
        ):
            conferir_pendente(SituacaoApontamento.RESOLVIDO)  # levanta ApontamentoTravado
        return Decisao(apontamento_id, nova_situacao, nota_validada, agora, nova_regra)


def _anonimizado(item: ApontamentoDaFila) -> ApontamentoDaFila:
    nomes = item.nomes_lead
    ap = item.apontamento
    return ApontamentoDaFila(
        apontamento=replace(
            ap,
            texto_original=anonimizar(ap.texto_original, nomes),
            correcao=anonimizar(ap.correcao, nomes),
            motivo=None if ap.motivo is None else anonimizar(ap.motivo, nomes),
        ),
        loja_nome=item.loja_nome,
    )
