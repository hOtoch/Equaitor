"""Candidatas da retomada na abertura do horario da IA (spec 034, SCRUM-205).

Uma consulta so. Candidata = conversa de lead com `dono = 'ia'` em que:

- a ULTIMA entrada do cliente (vista so dentro de `RETOMADA_MAXIMA`) nao tem saida (IA ou vendedor)
  depois dela (o aviso de espera do vigia, "ja te respondo", nao conta como saida);
- ha `ia_fora_do_horario` depois da ultima saida (sem saida, qualquer um) que nao tem
  `ia_retomou_horario` depois dele (a retomada acontece uma vez por evento);
- a primeira entrada sem resposta (a 1a depois da ultima saida) tem no maximo `RETOMADA_MAXIMA`.

Ordem: a primeira mensagem sem resposta mais antiga primeiro, no maximo `limite`, fora das lojas e
conversas excluidas (a rodada tira da leitura seguinte a loja que nao atende agora). Se a IA atende
agora ou nao e decisao da `GuardaLiberacao`, no caso de uso.
"""

from __future__ import annotations

from datetime import datetime
from typing import Final
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.canal import Canal
from app.application.retomada_horario import CandidataRetomada
from app.application.vigia import TEXTOS_DE_ESPERA
from app.domain.horario_ia import EVENTO_FORA_DO_HORARIO, EVENTO_RETOMOU_HORARIO, RETOMADA_MAXIMA

SAIDA_E_RESPOSTA: Final = "(s.conteudo = ANY(CAST(:avisos_espera AS text[]))) IS NOT TRUE"
"""A saida `s` responde ao cliente: nao e o aviso de espera do vigia (sem texto, como audio e foto,
e resposta). Usa o parametro `:avisos_espera`."""

_PENDENTE_DE_RETOMADA: Final = """
EXISTS (
    SELECT 1 FROM eventos f
     WHERE f.lead_id = {lead} AND f.tipo = :ev_fora
       AND f.criado_em > {ultima_saida}
       AND NOT EXISTS (
           SELECT 1 FROM eventos r
            WHERE r.lead_id = {lead} AND r.tipo = :ev_retomou AND r.criado_em > f.criado_em))
"""

_CONSULTA = text(
    """
WITH ultima AS (
    SELECT DISTINCT ON (m.conversa_id) m.conversa_id, m.criado_em
    FROM mensagens m
    WHERE m.direcao = 'entrada' AND m.criado_em >= CAST(:desde AS timestamptz)
    ORDER BY m.conversa_id, m.criado_em DESC, m.id DESC
),
alvo AS (
    SELECT c.id AS conversa_id, c.loja_id, c.lead_id, c.canal, l.telefone,
           u.criado_em AS ultima_entrada_em,
           COALESCE((SELECT max(s.criado_em) FROM mensagens s
                      WHERE s.conversa_id = c.id AND s.direcao = 'saida'
                        AND """
    + SAIDA_E_RESPOSTA
    + """),
                    '-infinity'::timestamptz) AS ultima_saida_em
    FROM ultima u
    JOIN conversas c ON c.id = u.conversa_id
    JOIN leads l ON l.id = c.lead_id
    WHERE l.dono = 'ia'
),
espera AS (
    SELECT a.*,
           (SELECT min(m.criado_em) FROM mensagens m
             WHERE m.conversa_id = a.conversa_id AND m.direcao = 'entrada'
               AND m.criado_em > a.ultima_saida_em) AS primeira_em
    FROM alvo a
    WHERE a.ultima_saida_em <= a.ultima_entrada_em
)
SELECT e.loja_id, e.lead_id, e.conversa_id, e.canal, e.telefone
FROM espera e
WHERE e.primeira_em >= CAST(:desde AS timestamptz)
  AND NOT (e.loja_id = ANY(CAST(:excluir_lojas AS uuid[])))
  AND NOT (e.conversa_id = ANY(CAST(:excluir_conversas AS uuid[])))
  AND """
    + _PENDENTE_DE_RETOMADA.format(lead="e.lead_id", ultima_saida="e.ultima_saida_em")
    + """
ORDER BY e.primeira_em, e.conversa_id
LIMIT :limite
"""
)

CONDICAO_PENDENTE_NA_VARREDURA: Final = _PENDENTE_DE_RETOMADA.format(
    lead="l.id",
    ultima_saida=(
        "COALESCE((SELECT max(s.criado_em) FROM mensagens s "
        "WHERE s.conversa_id = c.id AND s.direcao = 'saida' AND "
        + SAIDA_E_RESPOSTA
        + "), '-infinity'::timestamptz)"
    ),
)
"""Mesma regra de `pendente de retomada`, para a varredura de mensagens sem resposta ignorar a
conversa (alias `l` = leads, `c` = conversas). Usa os `PARAMETROS_EVENTOS`."""

PARAMETROS_EVENTOS: Final[dict[str, str | list[str]]] = {
    "ev_fora": EVENTO_FORA_DO_HORARIO,
    "ev_retomou": EVENTO_RETOMOU_HORARIO,
    "avisos_espera": list(TEXTOS_DE_ESPERA),
}


class LeituraRetomadaSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def candidatas(
        self,
        *,
        agora: datetime,
        limite: int,
        excluir_lojas: frozenset[UUID] = frozenset(),
        excluir_conversas: frozenset[UUID] = frozenset(),
    ) -> list[CandidataRetomada]:
        linhas = (
            await self._session.execute(
                _CONSULTA,
                {
                    **PARAMETROS_EVENTOS,
                    "desde": agora - RETOMADA_MAXIMA,
                    "limite": limite,
                    "excluir_lojas": [str(i) for i in excluir_lojas],
                    "excluir_conversas": [str(i) for i in excluir_conversas],
                },
            )
        ).all()
        await self._session.commit()  # fecha a transacao de leitura
        return [
            CandidataRetomada(loja_id, lead_id, conversa_id, Canal(canal), telefone)
            for loja_id, lead_id, conversa_id, canal, telefone in linhas
        ]
