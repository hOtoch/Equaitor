"""Lembrete da visita no Postgres (spec 073): a visita vive em `fichas.dados -> 'visita'`.

So a versao atual da ficha vale (a de maior `versao` do lead). `lembrete_em` e `data` sao a hora
da loja, sem fuso, e sao comparados com a hora da loja que o caso de uso manda.

`marcar_enviado` segue o resto do estado: grava uma NOVA versao com `lembrete_enviado` ligado, num
comando so e apenas se a visita atual ainda e a que o lembrete leu. Duas rodadas ao mesmo tempo
disputam a mesma versao (unica por lead): so uma grava.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.canal import Canal
from app.application.lembrete_visita import LembreteDevido
from app.domain.kanban import Etapa

_DEVIDOS = text(
    """
SELECT f.loja_id, f.lead_id, c.id, c.canal, l.telefone, l.dono, l.etapa,
       f.dados->>'nome_cliente', l.nome, f.dados->'visita', p.endereco
FROM fichas f
JOIN leads l ON l.id = f.lead_id
JOIN conversas c ON c.lead_id = l.id
LEFT JOIN perfil_loja p ON p.loja_id = f.loja_id
WHERE f.dados->'visita'->>'lembrete_enviado' = 'false'
  AND f.dados->'visita'->>'cancelada' = 'false'
  AND f.dados->'visita'->>'data' >= :hoje
  AND CAST(f.dados->'visita'->>'lembrete_em' AS timestamp) <= :agora
  AND NOT EXISTS (
      SELECT 1 FROM fichas n WHERE n.lead_id = f.lead_id AND n.versao > f.versao)
ORDER BY f.dados->'visita'->>'lembrete_em', f.lead_id
"""
)

_MARCAR = text(
    """
INSERT INTO fichas (id, loja_id, lead_id, versao, dados)
SELECT :id, f.loja_id, f.lead_id, f.versao + 1,
       jsonb_set(f.dados, '{visita,lembrete_enviado}', CAST('true' AS jsonb))
FROM (
    SELECT loja_id, lead_id, versao, dados FROM fichas
     WHERE loja_id = :loja_id AND lead_id = :lead_id
     ORDER BY versao DESC
     LIMIT 1
) f
WHERE f.dados->'visita' = CAST(:visita AS jsonb)
ON CONFLICT (lead_id, versao) DO NOTHING
RETURNING id
"""
)


class RepositorioLembretesVisitaSql:
    def __init__(self, session: AsyncSession) -> None:
        self._s = session

    async def devidos(self, agora: datetime) -> list[LembreteDevido]:
        linhas = (
            await self._s.execute(_DEVIDOS, {"agora": agora, "hoje": agora.date().isoformat()})
        ).all()
        await self._s.commit()  # fecha a transacao de leitura
        return [
            LembreteDevido(
                loja_id=loja_id,
                lead_id=lead_id,
                conversa_id=conversa_id,
                canal=Canal(canal),
                contato=telefone,
                dono=dono,
                etapa=Etapa(etapa),
                nome_cliente=nome_cliente,
                nome_perfil=nome_perfil,
                visita=visita,
                endereco=endereco,
            )
            for (
                loja_id, lead_id, conversa_id, canal, telefone, dono, etapa, nome_cliente,
                nome_perfil, visita, endereco,
            ) in linhas
        ]  # fmt: skip

    async def marcar_enviado(self, loja_id: UUID, lead_id: UUID, visita: dict[str, Any]) -> bool:
        gravou = (
            await self._s.execute(
                _MARCAR,
                {
                    "id": uuid.uuid4(),
                    "loja_id": loja_id,
                    "lead_id": lead_id,
                    "visita": json.dumps(visita),
                },
            )
        ).first()
        await self._s.commit()
        return gravou is not None
