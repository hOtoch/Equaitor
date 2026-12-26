"""Consulta da varredura de mensagens sem resposta (spec 031, SCRUM-173).

Uma consulta so. Candidata = conversa do lead com `dono = 'ia'` cuja ULTIMA entrada (a mais recente
das de `direcao = 'entrada'`, vistas apenas dentro da janela `depois_de`) e mais velha que
`antes_de` e que:

- nao tem saida (IA ou vendedor) depois dela; o aviso de espera do vigia ("ja te respondo") nao
  conta como resposta;
- nao tem evento `turno_falhou` dessa mesma mensagem mais novo que `antes_de`: a varredura (ou um
  turno que falhou) ja agiu ha pouco e o turno agendado ainda pode estar a caminho. Passada a janela
  sem resposta, a conversa volta a ser candidata e a regra unica conta a falha seguinte;
- nao tem mensagem calada pelo horario da IA pendente de retomada (`ia_fora_do_horario` depois da
  ultima saida, sem `ia_retomou_horario` depois dele, spec 034): a retomada da abertura cuida dela
  e a varredura nao pode transforma-la em `turno_falhou`;
- nao tem `ia_calada` dessa mesma mensagem (spec 044): o turno a consumiu com a IA calada por pausa,
  suspensao ou falta de liberacao; ao religar, a IA responde so as mensagens seguintes.

Ordem: a mais antiga primeiro, no maximo `limite`. A "situacao da loja" (IA liberada e ligada) nao
entra aqui: quem decide e a `GuardaLiberacao`, a mesma do turno.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.adapters.outbound.db.retomada_horario import (
    CONDICAO_PENDENTE_NA_VARREDURA,
    PARAMETROS_EVENTOS,
    SAIDA_E_RESPOSTA,
)
from app.application.canal import Canal
from app.application.varredura_sem_resposta import CandidataSemResposta

_CONSULTA = text(
    """
WITH ultima AS (
    SELECT DISTINCT ON (m.conversa_id) m.conversa_id, m.id, m.criado_em
    FROM mensagens m
    WHERE m.direcao = 'entrada' AND m.criado_em > CAST(:depois_de AS timestamptz)
    ORDER BY m.conversa_id, m.criado_em DESC, m.id DESC
)
SELECT c.loja_id, c.id, c.canal, l.telefone
FROM ultima u
JOIN conversas c ON c.id = u.conversa_id
JOIN leads l ON l.id = c.lead_id
WHERE l.dono = 'ia'
  AND u.criado_em <= CAST(:antes_de AS timestamptz)
  AND NOT EXISTS (
      SELECT 1 FROM mensagens s
       WHERE s.conversa_id = c.id AND s.direcao = 'saida' AND s.criado_em > u.criado_em
         AND """
    + SAIDA_E_RESPOSTA
    + """)
  AND NOT EXISTS (
      SELECT 1 FROM eventos e
       WHERE e.lead_id = l.id AND e.tipo = 'turno_falhou'
         AND e.payload->>'mensagem_id' = CAST(u.id AS text)
         AND e.criado_em > CAST(:antes_de AS timestamptz))
  AND NOT EXISTS (
      SELECT 1 FROM eventos e
       WHERE e.lead_id = l.id AND e.tipo = 'ia_calada'
         AND e.payload->>'mensagem_id' = CAST(u.id AS text))
  AND NOT """
    + CONDICAO_PENDENTE_NA_VARREDURA
    + """
ORDER BY u.criado_em, u.id
LIMIT :limite
"""
)


class LeituraSemRespostaSql:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def candidatas(
        self, *, antes_de: datetime, depois_de: datetime, limite: int
    ) -> list[CandidataSemResposta]:
        linhas = (
            await self._session.execute(
                _CONSULTA,
                {
                    "antes_de": antes_de,
                    "depois_de": depois_de,
                    "limite": limite,
                    **PARAMETROS_EVENTOS,
                },
            )
        ).all()
        await self._session.commit()  # fecha a transacao de leitura
        return [
            CandidataSemResposta(loja_id, conversa_id, Canal(canal), telefone)
            for loja_id, conversa_id, canal, telefone in linhas
        ]
