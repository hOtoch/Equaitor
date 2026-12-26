"""Dubles em memoria das portas de apontamentos e regras da equipe (testes unitarios; sem IO)."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from app.application.apontamentos import (
    Apontamento,
    ApontamentoDaFila,
    MensagemApontavel,
    NovoApontamento,
    PaginaApontamentos,
    PaginaFila,
)
from app.application.regras_equipe import RegraEquipe
from app.domain.apontamentos import SituacaoApontamento

INICIO = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)


class ApontamentosEmMemoria:
    def __init__(self) -> None:
        self.itens: dict[UUID, Apontamento] = {}
        self.lojas: dict[UUID, str] = {}
        self.nomes_lead: dict[UUID, tuple[str, ...]] = {}  # por conversa_id
        self.leads: dict[UUID, UUID] = {}  # conversa_id -> lead_id (o join do SQL)
        self._n = 0

    async def criar(self, novo: NovoApontamento) -> Apontamento:
        self._n += 1
        momento = INICIO + timedelta(minutes=self._n)
        ap = Apontamento(
            id=uuid4(),
            loja_id=novo.loja_id,
            conversa_id=novo.conversa_id,
            mensagem_id=novo.mensagem_id,
            usuario_id=novo.usuario_id,
            origem=novo.origem,
            texto_original=novo.texto_original,
            correcao=novo.correcao,
            motivo=novo.motivo,
            situacao=SituacaoApontamento.PENDENTE,
            nota_equipe=None,
            decidido_por=None,
            decidido_em=None,
            criado_em=momento,
            atualizado_em=momento,
            lead_id=None if novo.conversa_id is None else self.leads.get(novo.conversa_id),
        )
        self.itens[ap.id] = ap
        return ap

    async def obter(self, loja_id: UUID, apontamento_id: UUID) -> Apontamento | None:
        ap = self.itens.get(apontamento_id)
        return ap if ap is not None and ap.loja_id == loja_id else None

    async def obter_por_id(self, apontamento_id: UUID) -> Apontamento | None:
        return self.itens.get(apontamento_id)

    async def atualizar_se_pendente(
        self, loja_id: UUID, apontamento_id: UUID, correcao: str, motivo: str | None
    ) -> bool:
        ap = await self.obter(loja_id, apontamento_id)
        if ap is None or ap.situacao is not SituacaoApontamento.PENDENTE:
            return False
        self.itens[ap.id] = replace(ap, correcao=correcao, motivo=motivo)
        return True

    async def apagar_se_pendente(self, loja_id: UUID, apontamento_id: UUID) -> bool:
        ap = await self.obter(loja_id, apontamento_id)
        if ap is None or ap.situacao is not SituacaoApontamento.PENDENTE:
            return False
        del self.itens[ap.id]
        return True

    async def decidir_se_pendente(
        self,
        apontamento_id: UUID,
        situacao: SituacaoApontamento,
        nota: str | None,
        decidido_por: UUID | None,
        decidido_em: datetime,
    ) -> bool:
        ap = self.itens.get(apontamento_id)
        if ap is None or ap.situacao is not SituacaoApontamento.PENDENTE:
            return False
        self.itens[ap.id] = replace(
            ap,
            situacao=situacao,
            nota_equipe=nota,
            decidido_por=decidido_por,
            decidido_em=decidido_em,
        )
        return True

    async def listar_da_loja(
        self,
        loja_id: UUID,
        *,
        situacao: SituacaoApontamento | None = None,
        conversa_id: UUID | None = None,
        pagina: int = 1,
        por_pagina: int = 20,
    ) -> PaginaApontamentos:
        todos = [
            a
            for a in self.itens.values()
            if a.loja_id == loja_id
            and (situacao is None or a.situacao is situacao)
            and (conversa_id is None or a.conversa_id == conversa_id)
        ]
        todos.sort(key=lambda a: a.criado_em, reverse=True)
        inicio = (pagina - 1) * por_pagina
        return PaginaApontamentos(itens=todos[inicio : inicio + por_pagina], total=len(todos))

    async def listar_fila(
        self,
        *,
        loja_id: UUID | None = None,
        situacao: SituacaoApontamento | None = None,
        pagina: int = 1,
        por_pagina: int = 20,
    ) -> PaginaFila:
        todos = [
            a
            for a in self.itens.values()
            if (loja_id is None or a.loja_id == loja_id)
            and (situacao is None or a.situacao is situacao)
        ]
        todos.sort(key=lambda a: a.criado_em)
        inicio = (pagina - 1) * por_pagina
        itens = [
            ApontamentoDaFila(
                apontamento=a,
                loja_nome=self.lojas.get(a.loja_id, "Loja"),
                nomes_lead=self.nomes_lead.get(a.conversa_id, ()) if a.conversa_id else (),
            )
            for a in todos[inicio : inicio + por_pagina]
        ]
        return PaginaFila(itens=itens, total=len(todos))

    async def contar_pendentes(self) -> int:
        return sum(1 for a in self.itens.values() if a.situacao is SituacaoApontamento.PENDENTE)


class MensagensEmMemoria:
    def __init__(self) -> None:
        self.itens: dict[UUID, MensagemApontavel] = {}

    def adicionar(self, mensagem: MensagemApontavel) -> MensagemApontavel:
        self.itens[mensagem.id] = mensagem
        return mensagem

    async def obter(self, loja_id: UUID, mensagem_id: UUID) -> MensagemApontavel | None:
        m = self.itens.get(mensagem_id)
        return m if m is not None and m.loja_id == loja_id else None


class RegrasEmMemoria:
    def __init__(self) -> None:
        self.itens: dict[UUID, RegraEquipe] = {}
        self.travadas: list[UUID] = []
        self._n = 0

    async def travar_loja(self, loja_id: UUID) -> None:
        self.travadas.append(loja_id)

    async def listar(self, loja_id: UUID) -> list[RegraEquipe]:
        return [r for r in self.itens.values() if r.loja_id == loja_id]

    async def contar(self, loja_id: UUID) -> int:
        return len(await self.listar(loja_id))

    async def criar(
        self,
        loja_id: UUID,
        texto: str,
        *,
        apontamento_id: UUID | None = None,
        criado_por: UUID | None = None,
    ) -> RegraEquipe:
        self._n += 1
        momento = INICIO + timedelta(minutes=self._n)
        regra = RegraEquipe(uuid4(), loja_id, texto, apontamento_id, criado_por, momento, momento)
        self.itens[regra.id] = regra
        return regra

    async def editar(self, loja_id: UUID, regra_id: UUID, texto: str) -> RegraEquipe | None:
        regra = self.itens.get(regra_id)
        if regra is None or regra.loja_id != loja_id:
            return None
        self.itens[regra_id] = replace(regra, texto=texto)
        return self.itens[regra_id]

    async def apagar(self, loja_id: UUID, regra_id: UUID) -> bool:
        regra = self.itens.get(regra_id)
        if regra is None or regra.loja_id != loja_id:
            return False
        del self.itens[regra_id]
        return True


class LojasEmMemoria:
    def __init__(self, *existentes: UUID) -> None:
        self.ids = set(existentes)

    async def criar(self, nome: str) -> UUID:
        novo = uuid4()
        self.ids.add(novo)
        return novo

    async def existe(self, loja_id: UUID) -> bool:
        return loja_id in self.ids
