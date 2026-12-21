"""Schemas da rota do rastro de turnos (#108). Dinheiro (`custo_usd`) trafega como string."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.application.painel.rastro import TurnoRastro


class MudancaEstadoSchema(BaseModel):
    campo: str = Field(description="Caminho do campo, ex.: `ficha.interesse.modelo`.")
    antes: Any = None
    depois: Any = None


class FerramentaRastroSchema(BaseModel):
    nome: str
    entrada: Any = None
    saida: Any = Field(None, description="Truncada (`truncada=true`) acima do limite em KB.")
    erro: bool = False
    latencia_ms: int | None = None
    truncada: bool = False


class ChamadaLLMRastroSchema(BaseModel):
    modelo: str | None = None
    entrada: int | None = Field(None, description="Tokens de entrada.")
    saida: int | None = Field(None, description="Tokens de saida.")
    cache_leitura: int | None = None
    cache_escrita: int | None = None
    latencia_ms: int | None = None
    custo_usd: str | None = Field(None, description="US$; nulo se o modelo nao tem preco.")
    estado_lido: str | None = Field(
        None,
        description="Estado do atendimento que a IA leu nesta chamada; nulo em rastro antigo.",
    )


class EventoRastroSchema(BaseModel):
    tipo: str
    payload: Any = None


class HandoffRastroSchema(BaseModel):
    solicitado: bool = False
    motivo: str | None = None


class TurnoRastroSchema(BaseModel):
    id: UUID
    conversa_id: UUID
    rodada: int
    criado_em: datetime
    entradas: list[str]
    estado: list[MudancaEstadoSchema]
    ferramentas: list[FerramentaRastroSchema]
    chamadas_llm: list[ChamadaLLMRastroSchema]
    texto_final: str | None = None
    saidas_enviadas: int = 0
    handoff: HandoffRastroSchema
    eventos: list[EventoRastroSchema]
    custo_usd: str | None = Field(None, description="Soma das chamadas ao LLM com preco.")
    erro: str | None = None

    @classmethod
    def de(cls, t: TurnoRastro) -> TurnoRastroSchema:
        d: dict[str, Any] = t.dados
        return cls(
            id=t.id,
            conversa_id=t.conversa_id,
            rodada=t.rodada,
            criado_em=t.criado_em,
            entradas=d.get("entradas") or [],
            estado=[MudancaEstadoSchema(**m) for m in d.get("estado") or []],
            ferramentas=[FerramentaRastroSchema(**f) for f in d.get("ferramentas") or []],
            chamadas_llm=[ChamadaLLMRastroSchema(**c) for c in d.get("chamadas_llm") or []],
            texto_final=d.get("texto_final"),
            saidas_enviadas=d.get("saidas_enviadas") or 0,
            handoff=HandoffRastroSchema(**(d.get("handoff") or {})),
            eventos=[EventoRastroSchema(**e) for e in d.get("eventos") or []],
            custo_usd=d.get("custo_usd"),
            erro=d.get("erro"),
        )


class RastroLeadSchema(BaseModel):
    turnos: list[TurnoRastroSchema] = Field(description="Do mais antigo ao mais recente.")
