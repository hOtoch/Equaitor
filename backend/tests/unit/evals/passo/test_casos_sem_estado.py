"""Os casos do eval de passo nao trazem o estado do atendimento gravado (spec 070, EQ-539).

Antes da spec 070 cada turno gravava no historico uma mensagem `system` "ESTADO DO ATENDIMENTO ...".
As conversas novas nao gravam mais; um caso com esses estados no historico mediria o comportamento
das conversas antigas. As outras mensagens `system` (retomada do horario, volta do vendedor) ficam.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from evals.passo.caso import carregar_casos

PREFIXO_ESTADO = "ESTADO DO ATENDIMENTO"


def _textos_system(historico: Sequence[Mapping[str, Any]]) -> list[str]:
    return [
        bloco.get("texto", "")
        for msg in historico
        if msg.get("papel") == "system"
        for bloco in msg.get("blocos", [])
    ]


def test_nenhum_historico_tem_estado_gravado() -> None:
    com_estado = {
        c.id
        for c in carregar_casos()
        if any(t.startswith(PREFIXO_ESTADO) for t in _textos_system(c.historico))
    }
    assert com_estado == set()
