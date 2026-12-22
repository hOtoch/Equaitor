"""Composicao em memoria do agente na loja demo (sem Postgres nem Redis).

Usada pelo eval e pelo `scripts/conversar.py`: mesmas ferramentas, estoque e config reais.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from datetime import date, datetime, time
from typing import Any
from uuid import UUID, uuid4

from app.adapters.outbound.estoque.banco import FonteEstoqueLocalSql
from app.adapters.outbound.estoque.planilha import PlanilhaAdapter
from app.adapters.outbound.llm.fake import FakeLLM
from app.application.agente.conversa_portas import ConversasEmMemoria, EventosEmMemoria
from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.processar_conversa import ProcessarConversa
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.agente.turno import GanchosTurno, ganchos_padrao
from app.application.agente.turno.tipos import ContextoTurno, ResumoRodada
from app.application.canal import Canal, CanalPort
from app.application.config.casos_de_uso import CasosDeUsoConfig
from app.application.config.memoria import criar_casos_em_memoria
from app.application.llm import LLMPort
from app.application.relogio import RelogioParedeFalso
from app.domain.perfil_atendimento import PerfilAtendimento
from app.infra.composicao import hoje_brasil
from app.infra.seed import aplicar_dados
from evals.modelos import HORA_DO_EVAL


class LeitorPerfilFixo:
    """`LeitorPerfilAtivo` do eval: devolve sempre o perfil dado, para qualquer loja."""

    def __init__(self, perfil: PerfilAtendimento) -> None:
        self._perfil = perfil

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        return self._perfil


PERFIL_DO_EVAL: ContextVar[PerfilAtendimento | None] = ContextVar("perfil_do_eval", default=None)
"""Perfil de atendimento que o `montar_ambiente` aplica quando nao recebe um. O roteiro o liga
(`com_perfil_do_eval`) para rodar um caso com perfil sem mudar os executores proprios dos casos
(picadas, reset do WhatsApp), que abrem a sessao por conta propria."""


@contextmanager
def com_perfil_do_eval(perfil: PerfilAtendimento | None) -> Iterator[None]:
    token = PERFIL_DO_EVAL.set(perfil)
    try:
        yield
    finally:
        PERFIL_DO_EVAL.reset(token)


def perfil_do_eval_sem_rapport() -> PerfilAtendimento | None:
    """O perfil do eval, so se ele desliga o rapport (a loja nao espelha o jeito do cliente).
    Os casos `formal` e `giria` o leem para escolher as falas do fake e as checagens de tom."""
    perfil = PERFIL_DO_EVAL.get()
    return perfil if perfil is not None and not perfil.respostas.rapport else None


@dataclass(slots=True)
class Ambiente:
    caso: ProcessarConversa
    conversas: ConversasEmMemoria
    transcricao: RepositorioTranscricaoEmMemoria
    atendimento: RepositorioAtendimentoEmMemoria
    eventos: EventosEmMemoria
    loja_id: UUID
    lead_id: UUID
    conversa_id: UUID
    casos: CasosDeUsoConfig
    """A configuracao da loja demo (preco, pagamento, troca, estoque, perfil): os casos do eval a
    sobrepoem por aqui, sem abrir o `ProcessarConversa`."""
    rodadas: list[ResumoRodada]
    """O resumo de cada rodada do agente: as ferramentas com o resultado inteiro (o da transcricao
    e a copia que a IA leu)."""

    async def cliente_fala(self, texto: str) -> None:
        """O cliente manda uma mensagem e o agente processa o turno."""
        self.conversas.adicionar_entrada(self.conversa_id, texto)
        await self.caso(self.conversa_id)


def _ganchos_do(llm: LLMPort, reescrita: bool | None, rodadas: list[ResumoRodada]) -> GanchosTurno:
    """Com o FakeLLM roteirizado (modo fake) nao ha reescrita: as respostas sao fixas e uma
    chamada a mais consumiria a do turno seguinte; os ganchos colam a frase pronta como antes
    (spec 017). Com a LLM real vale a cadeia padrao, reescrita incluida. `reescrita` forca."""
    if reescrita is None:
        reescrita = not isinstance(llm, FakeLLM)

    async def guardar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        rodadas.append(resumo)

    ganchos = ganchos_padrao(observador=guardar)
    return ganchos if reescrita else replace(ganchos, verificadores=())


async def montar_ambiente(
    llm: LLMPort,
    canal: CanalPort,
    hoje: date | None = None,
    nome_loja: str = "Loja Demo (eval)",
    canal_origem: Canal = Canal.WEBCHAT,
    perfil_loja: Mapping[str, Any] | None = None,
    perfil_atendimento: PerfilAtendimento | None = None,
    reescrita: bool | None = None,
    hora: time = HORA_DO_EVAL,
) -> Ambiente:
    """`perfil_atendimento` (ou o do `com_perfil_do_eval`) liga a voz da loja no turno. `reescrita`:
    a IA reescreve antes da frase pronta (None = sim, menos com o FakeLLM roteirizado). `hora` e o
    instante do relogio de parede quando `hoje` e fixo (as ferramentas comparam horarios)."""
    casos = criar_casos_em_memoria()
    loja_id = await casos.criar_loja(nome_loja)
    await aplicar_dados(casos, loja_id)
    # spec 028: a loja nasce com a opcao "mostrar o valor do usado" desmarcada; o roteiro e o eval
    # conferem o valor da troca em cada canal, entao a loja do eval a liga (a opcao desmarcada
    # tem os testes proprios das ferramentas)
    tabela_troca = await casos.obter_troca(loja_id)
    await casos.config.salvar_tabela_troca(loja_id, replace(tabela_troca, mostrar_valor_troca=True))
    if perfil_loja:
        perfil = await casos.obter_perfil(loja_id)
        assert perfil is not None
        await casos.atualizar_perfil(loja_id, replace(perfil, **perfil_loja))
    conversas = ConversasEmMemoria()
    lead_id = uuid4()
    conversa_id = conversas.criar_conversa(
        loja_id=loja_id, lead_id=lead_id, canal=canal_origem, contato="eval"
    )
    transcricao = RepositorioTranscricaoEmMemoria()
    atendimento = RepositorioAtendimentoEmMemoria()
    eventos = EventosEmMemoria()
    relogio: Callable[[], date] = (lambda: hoje) if hoje else hoje_brasil
    # com a data fixa, a hora tambem: as ferramentas comparam horarios com `agora`
    parede = RelogioParedeFalso(datetime.combine(hoje, hora)) if hoje else None
    voz = perfil_atendimento or PERFIL_DO_EVAL.get()
    rodadas: list[ResumoRodada] = []
    caso = ProcessarConversa(
        conversas=conversas,
        transcricao=transcricao,
        atendimento=atendimento,
        eventos=eventos,
        llm=llm,
        catalogo=CatalogoFerramentas(),
        canais={canal_origem: canal},
        config=casos,
        estoque=PlanilhaAdapter(FonteEstoqueLocalSql(casos.estoque)),
        hoje=relogio,
        relogio_parede=parede,
        perfis=LeitorPerfilFixo(voz) if voz else None,
        ganchos=_ganchos_do(llm, reescrita, rodadas),
    )
    return Ambiente(
        caso,
        conversas,
        transcricao,
        atendimento,
        eventos,
        loja_id,
        lead_id,
        conversa_id,
        casos,
        rodadas,
    )
