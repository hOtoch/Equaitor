"""Tipos dos ganchos do turno (contrato da tech-spec 001, secao "Ganchos do turno (T2)").

Vivem aqui, e nao no `__init__`, para os modulos dos ganchos poderem importa-los sem ciclo.
O pacote reexporta tudo.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol
from uuid import UUID

from app.application.agente.estado import EstadoAtendimento
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.modelos import Moeda, PerfilLoja
from app.application.estoque import EstoquePort
from app.domain.ficha import Ficha
from app.domain.perfil_atendimento import PerfilAtendimento
from app.domain.proximo_passo import Candidato, Objetivo

Eventos = tuple[tuple[str, dict[str, Any]], ...]
"""Eventos da conversa como `(tipo, payload)`; o turno os registra."""


@dataclass(frozen=True, slots=True)
class ContextoTurno:
    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    perfil: PerfilLoja
    textos: tuple[str, ...]
    """O que o cliente escreveu neste turno (audios ja transcritos), um item por mensagem."""
    hoje: date
    agora: datetime
    voz: PerfilAtendimento | None = None
    """O perfil de atendimento em vigor neste turno (aprovado e ativo), ou None = padrao."""
    moedas: tuple[Moeda, ...] = ()
    """Moedas aceitas alem do real (do pagamento da loja); o FAQ de moeda le daqui."""
    formas_aceitas: tuple[str, ...] = ()
    """Formas de pagamento da loja, em rotulos para o cliente ("Pix", "cartão de crédito"); a
    pergunta-modelo de pagamento do objetivo do turno (spec 052) lista so estas. Vazio = aberta."""
    estoque: EstoquePort | None = None
    """Estoque da loja, para o gancho que precisa dos itens (`cor_mais_barata`, spec 023)."""
    config: CasosDeUsoConfig | None = None
    """Config da loja (regras de preco e taxas), lida a cada turno; vai com o `estoque`."""
    nome_perfil: str | None = None
    """Nome do perfil do contato (o do WhatsApp), do jeito que chegou: o gancho `registro` tira o
    primeiro nome (`domain/nome_cliente`). None = canal sem nome."""
    conversa_ja_respondida: bool = False
    """A conversa ja tem alguma mensagem de saida (IA ou vendedor), lida da tabela de mensagens
    (EQ-441): a abertura so sai na primeira resposta de verdade, mesmo que o estado nao lembre."""
    objetivo: Objetivo | None = None
    """O objetivo do turno em vigor (spec 052), posto pelo laco: os verificadores o conferem."""
    ficha_no_inicio: Ficha | None = None
    """A ficha do estado carregado no comeco da rodada (spec 066), antes dos ganchos e das
    ferramentas: se a ficha de agora e igual, o cliente nao deu informacao nova. None fora do
    laco."""


@dataclass(frozen=True, slots=True)
class ResultadoEntrada:
    estado: EstadoAtendimento
    notas: tuple[str, ...] = ()
    """Linhas extras na mensagem de estado do turno (o prefixo estavel nao muda)."""
    resposta_direta: str | None = None
    """O codigo responde sem chamar o LLM (ex.: cartao de contato)."""
    mensagem_antes: str | None = None
    """Spec 056: texto que o codigo envia antes da resposta do LLM, numa mensagem separada (a
    abertura com o nome do cliente ja conhecido). O LLM ainda responde depois."""
    forcar_handoff: str | None = None
    """Motivo; o turno chama o vendedor e o texto da rodada avisa o cliente."""
    eventos: Eventos = ()
    candidatos: tuple[Candidato, ...] = ()
    """O que os ganchos sabem sobre o proximo passo (spec 052); so o `decidir` escolhe."""


class ProcessadorEntrada(Protocol):
    async def __call__(self, ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada: ...


@dataclass(frozen=True, slots=True)
class SaidaProcessada:
    texto: str
    eventos: Eventos = ()
    estado: EstadoAtendimento | None = None
    """Estado novo, quando o gancho consome algo dele (ex.: a frase de retorno da IA)."""


class ProcessadorSaida(Protocol):
    async def __call__(
        self,
        ctx: ContextoTurno,
        estado: EstadoAtendimento,
        texto: str,
        resultados: Sequence[dict[str, Any]],
    ) -> SaidaProcessada:
        """`resultados`: uma entrada por ferramenta rodada no turno, no formato de
        `ResumoRodada.ferramentas` (`nome`, `entrada`, `saida`, `erro`, `latencia_ms`)."""
        ...


class Verificador(Protocol):
    """Confere o texto final da IA ANTES de os ganchos de saida colarem uma frase pronta (spec 017).

    Devolve a nota do que faltou (a IA reescreve o rascunho com ela) ou None se o texto esta certo.
    Puro: o mesmo teste do gancho de saida correspondente, sem mudar texto nem estado.
    """

    async def __call__(
        self,
        ctx: ContextoTurno,
        estado: EstadoAtendimento,
        texto: str,
        resultados: Sequence[dict[str, Any]],
    ) -> str | None: ...


@dataclass(frozen=True, slots=True)
class ResumoRodada:
    entradas: tuple[str, ...]
    estado_antes: EstadoAtendimento
    estado_depois: EstadoAtendimento
    ferramentas: tuple[dict[str, Any], ...]
    """Por ferramenta: `nome`, `entrada`, `saida` (conteudo devolvido ao LLM), `erro`, `latencia_ms`
    (None sem relogio injetado)."""
    chamadas_llm: tuple[dict[str, Any], ...]
    """Por chamada: `modelo`, `entrada`, `saida`, `cache_leitura`, `cache_escrita`,
    `latencia_ms`."""
    texto_final: str | None
    saidas_enviadas: int
    handoff_solicitado: bool
    motivo_handoff: str | None
    eventos: Eventos
    """Todos os eventos registrados na rodada (inclui `resposta_descartada`)."""
    erro: str | None


class GarantiaSaida(Protocol):
    """Devolve o texto a enviar quando a rodada nao enviou nada (ou None)."""

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> str | None: ...


class ObservadorRodada(Protocol):
    """Registra a rodada. Nao envia nada."""

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None: ...
