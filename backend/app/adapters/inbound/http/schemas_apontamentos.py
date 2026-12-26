"""Schemas da API de erros apontados e regras da equipe (spec 033)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.apontamentos import (
    Apontamento,
    ApontamentoDaFila,
    Decisao,
    PaginaApontamentos,
    PaginaFila,
)
from app.application.regras_equipe import RegraEquipe
from app.domain.apontamentos import OrigemApontamento, SituacaoApontamento


class ApontarIn(BaseModel):
    """O limite de tamanho e a correcao obrigatoria vem do dominio (422 com o `caminho`)."""

    mensagem_id: UUID
    correcao: str = Field(description="A resposta certa (obrigatória).")
    motivo: str | None = Field(default=None, description="Por que a resposta está errada.")


class EditarApontamentoIn(BaseModel):
    correcao: str
    motivo: str | None = None


class ApontamentoSchema(BaseModel):
    """Apontamento como a loja vê: o texto original sem anonimizar e a nota da equipe."""

    id: UUID
    conversa_id: UUID | None
    lead_id: UUID | None = Field(description="Lead da conversa; nulo se ela foi apagada.")
    mensagem_id: UUID | None
    usuario_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_em: datetime | None
    criado_em: datetime
    atualizado_em: datetime


class PaginaApontamentosSchema(BaseModel):
    itens: list[ApontamentoSchema]
    total: int
    pagina: int
    por_pagina: int


class ApontamentoDaFilaSchema(BaseModel):
    """Linha da fila da equipe: texto, correção e motivo anonimizados."""

    id: UUID
    loja_id: UUID
    loja_nome: str
    conversa_id: UUID | None
    lead_id: UUID | None = Field(description="Lead da conversa; nulo se ela foi apagada.")
    mensagem_id: UUID | None
    origem: OrigemApontamento
    texto_original: str
    correcao: str
    motivo: str | None
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_em: datetime | None
    criado_em: datetime


class PaginaFilaSchema(BaseModel):
    itens: list[ApontamentoDaFilaSchema]
    total: int
    pagina: int
    por_pagina: int


class PendentesSchema(BaseModel):
    total: int


class RegraEquipeIn(BaseModel):
    """Até 300 caracteres e no máximo 30 por loja (o domínio confere: 422 e 409)."""

    texto: str


class RegraEquipeSchema(BaseModel):
    id: UUID
    texto: str
    apontamento_id: UUID | None
    criado_em: datetime
    atualizado_em: datetime


class DecisaoIn(BaseModel):
    situacao: SituacaoApontamento = Field(description="`virou_regra`, `nao_e_erro` ou `resolvido`.")
    nota: str | None = Field(default=None, description="Aparece para a loja (até 1000).")
    regra: str | None = Field(
        default=None,
        description="Só com `virou_regra`: cria a regra da loja (até 300; limite de 30).",
    )


class DecisaoSchema(BaseModel):
    apontamento_id: UUID
    situacao: SituacaoApontamento
    nota_equipe: str | None
    decidido_em: datetime
    regra: RegraEquipeSchema | None


def apontamento_para_schema(a: Apontamento) -> ApontamentoSchema:
    return ApontamentoSchema(
        id=a.id,
        conversa_id=a.conversa_id,
        lead_id=a.lead_id,
        mensagem_id=a.mensagem_id,
        usuario_id=a.usuario_id,
        origem=a.origem,
        texto_original=a.texto_original,
        correcao=a.correcao,
        motivo=a.motivo,
        situacao=a.situacao,
        nota_equipe=a.nota_equipe,
        decidido_em=a.decidido_em,
        criado_em=a.criado_em,
        atualizado_em=a.atualizado_em,
    )


def pagina_para_schema(
    pagina: PaginaApontamentos, numero: int, por_pagina: int
) -> PaginaApontamentosSchema:
    return PaginaApontamentosSchema(
        itens=[apontamento_para_schema(a) for a in pagina.itens],
        total=pagina.total,
        pagina=numero,
        por_pagina=por_pagina,
    )


def _linha_da_fila(item: ApontamentoDaFila) -> ApontamentoDaFilaSchema:
    a = item.apontamento
    return ApontamentoDaFilaSchema(
        id=a.id,
        loja_id=a.loja_id,
        loja_nome=item.loja_nome,
        conversa_id=a.conversa_id,
        lead_id=a.lead_id,
        mensagem_id=a.mensagem_id,
        origem=a.origem,
        texto_original=a.texto_original,
        correcao=a.correcao,
        motivo=a.motivo,
        situacao=a.situacao,
        nota_equipe=a.nota_equipe,
        decidido_em=a.decidido_em,
        criado_em=a.criado_em,
    )


def fila_para_schema(pagina: PaginaFila, numero: int, por_pagina: int) -> PaginaFilaSchema:
    return PaginaFilaSchema(
        itens=[_linha_da_fila(i) for i in pagina.itens],
        total=pagina.total,
        pagina=numero,
        por_pagina=por_pagina,
    )


def regra_para_schema(r: RegraEquipe) -> RegraEquipeSchema:
    return RegraEquipeSchema(
        id=r.id,
        texto=r.texto,
        apontamento_id=r.apontamento_id,
        criado_em=r.criado_em,
        atualizado_em=r.atualizado_em,
    )


def decisao_para_schema(d: Decisao) -> DecisaoSchema:
    return DecisaoSchema(
        apontamento_id=d.apontamento_id,
        situacao=d.situacao,
        nota_equipe=d.nota_equipe,
        decidido_em=d.decidido_em,
        regra=None if d.regra is None else regra_para_schema(d.regra),
    )
