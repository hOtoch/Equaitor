"""Contexto de execucao das ferramentas e o erro amigavel que elas devolvem ao LLM."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Any
from uuid import UUID

from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.estoque import EstoquePort
from app.application.fotos import RepositorioFotos
from app.domain.estoque import Condicao
from app.domain.ficha import InteresseInformado
from app.domain.horario_ia import HorarioIa
from app.domain.perfil_atendimento import Ritmo
from app.domain.proximo_passo import Candidato


def _agora() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class ContextoFerramentas:
    """Tudo que as ferramentas precisam de fora: loja, lead, estoque, config (lida a cada turno)."""

    loja_id: UUID
    lead_id: UUID
    estoque: EstoquePort
    config: CasosDeUsoConfig
    hoje: date
    agora: Callable[[], datetime] = _agora
    """Relogio do fechamento do acordo (injetavel nos testes)."""
    fala_do_cliente: str | None = None
    """O que o cliente escreveu neste turno (o codigo confere o que o modelo diz que ele disse).
    None: ferramenta rodando fora de uma conversa (testes isolados), sem essa conferencia."""
    rodada: str | None = None
    """Id da rodada (uma execucao de `ProcessarConversa`). A ficha de confirmacao guarda a rodada em
    que foi mostrada: o aceite so vale numa rodada POSTERIOR, depois de o cliente ver a ficha."""
    enviar_imagem: Callable[[str], Awaitable[None]] | None = None
    """Envia uma imagem (URL da midia) ao cliente pelo canal (None fora de uma conversa)."""
    fotos: RepositorioFotos | None = None
    """Fotos do estoque (porta da #127). None enquanto nao houver repositorio ligado."""
    ritmo: Ritmo | None = None
    """O ritmo do perfil de atendimento da loja neste turno (None = sem perfil): o consultivo faz
    a pergunta do uso antes da capacidade (spec 050)."""
    horario_ia: Callable[[], Awaitable[HorarioIa | None]] | None = None
    """O horario de atendimento da IA da loja (lido so quando a ferramenta precisa; None = sem
    horario, 24h): o lembrete da visita nao sai com a IA fechada (spec 073)."""
    interesse_antes: InteresseInformado | None = None
    """O interesse da ficha no comeco do turno: o modelo que so apareceu na mensagem de agora pode
    ser o do aparelho a consertar ou a vender (spec 080). None = fora de uma conversa."""


class ErroFerramenta(Exception):
    """Entrada invalida ou situacao que o LLM precisa contornar; vira `erro=True` com mensagem."""

    def __init__(self, mensagem: str, **extras: Any) -> None:
        super().__init__(mensagem)
        self.extras = extras


class RecusaDeNegocio(ErroFerramenta):
    """O codigo recusou de proposito por uma regra de negocio (o cliente nao aceitou a ficha, o
    horario ja passou, o cliente nao disse aquilo): o LLM tentou cedo demais e recebe o caminho
    certo. Vai com `recusa: true` no resultado, para o eval separar trava de defeito."""

    def __init__(self, mensagem: str, **extras: Any) -> None:
        super().__init__(mensagem, recusa=True, **extras)


class PedidoSemModelo(Exception):
    """O cliente nao disse um modelo so (so a marca, ou um nome que casa com varios): caminho
    normal do negocio, nao e erro. Vira resultado com `erro=False`, sem frase ao cliente, com o
    passo (spec 062). Fora da hierarquia do `ErroFerramenta` de proposito."""

    def __init__(
        self, mensagem: str, passo: Candidato, condicao: Condicao | None = None, **extras: Any
    ) -> None:
        super().__init__(mensagem)
        self.passo = passo
        self.condicao = condicao
        self.extras = extras
