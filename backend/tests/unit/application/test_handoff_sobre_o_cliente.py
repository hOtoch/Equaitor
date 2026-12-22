"""Spec 075 (EQ-577): o "Sobre o cliente" no resumo do handoff e no WhatsApp ao vendedor."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from app.application.agente.acordo import MOTIVO_ACORDO_FECHADO
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.canal import Canal
from app.application.config.entradas import EntradaVendedor
from app.application.config.memoria import MemoriaVendedores
from app.application.distribuicao_memoria import MemoriaAtribuicoes
from app.application.distribuir_lead import DistribuirLead
from app.application.handoff import (
    MOTIVO_VISITA_MARCADA,
    CasosHandoff,
    ResumoHandoff,
    montar_resumo_estruturado,
)
from app.application.notificar_vendedor import (
    NotificarVendedorNoHandoff,
    ServicosDaDistribuicao,
)
from app.application.painel.memoria import PublicadorEmMemoria, RepositorioPainelEmMemoria
from app.domain.ficha import Ficha
from app.domain.valores import Dinheiro

AGORA = datetime(2026, 11, 20, 15, 0, tzinfo=UTC)
FATOS = (
    {"tipo": "motivo", "texto": "o meu atual trava muito"},
    {"tipo": "para_quem", "texto": "pra minha filha"},
)
BLOCO = (
    "Sobre o cliente:\n"
    "- Para quem: pra minha filha\n"
    "- Motivo: o meu atual trava muito\n"
    "- Uso: fotos\n"
    "- Orçamento: até R$ 4.000,00\n"
)
ACORDO = {
    "fechado_em": AGORA.isoformat(),
    "forma_escolhida": {"rotulo": "Pix à vista", "total_pago": "4830.00"},
}
VISITA = {"data": "2026-11-21", "hora": "10:00", "aparelho": "iPhone 16 128GB"}


def _estado(**campos: object) -> EstadoAtendimento:
    ficha = Ficha.vazia().com(uso="fotos", orcamento_max=Dinheiro(Decimal(4000)))
    base: dict[str, object] = {"ficha": ficha, "fatos_cliente": FATOS}
    base.update(campos)
    return EstadoAtendimento(**base)  # type: ignore[arg-type]


def test_resumo_traz_as_linhas_sobre_o_cliente() -> None:
    resumo = montar_resumo_estruturado(_estado(), motivo="x", agora=AGORA)

    assert resumo.sobre_o_cliente == [
        "- Para quem: pra minha filha",
        "- Motivo: o meu atual trava muito",
        "- Uso: fotos",
        "- Orçamento: até R$ 4.000,00",
    ]
    assert ResumoHandoff.de_dict(resumo.para_dict()) == resumo


def test_resumo_sem_fatos_uso_nem_orcamento_vem_vazio() -> None:
    resumo = montar_resumo_estruturado(EstadoAtendimento(), motivo="x", agora=AGORA)

    assert resumo.sobre_o_cliente == []


def test_resumo_gravado_antes_da_chave_continua_legivel() -> None:
    antigo = montar_resumo_estruturado(_estado(), motivo="x", agora=AGORA).para_dict()
    antigo.pop("sobre_o_cliente")

    assert ResumoHandoff.de_dict(antigo).sobre_o_cliente == []


# --- ate o WhatsApp do vendedor -----------------------------------------------------------------


class _Gateway:
    def __init__(self) -> None:
        self.textos: list[str] = []

    async def enviar_texto(self, loja_id: UUID, numero: str, texto: str) -> str | None:
        self.textos.append(texto)
        return None


class _Registro:
    async def registrar(self, loja_id: UUID, id_whatsapp: str) -> None:
        return None


async def _aviso_ao_vendedor(estado: EstadoAtendimento, motivo: str, *, com_ia: bool) -> str:
    """Do estado do lead ate o texto que sai no WhatsApp do vendedor."""
    loja = uuid4()
    repo = RepositorioPainelEmMemoria()
    atendimento = RepositorioAtendimentoEmMemoria()
    vendedores = MemoriaVendedores()
    atribuicoes = MemoriaAtribuicoes()
    publicador = PublicadorEmMemoria()
    gateway = _Gateway()
    (vendedor,) = await vendedores.substituir(
        loja, [EntradaVendedor(None, "Carla", "(11) 98888-1111", Decimal(100), True)]
    )
    repo.adicionar_vendedor(loja, vendedor.id, "Carla")
    lead = repo.adicionar_lead(loja, telefone="5511977776666", canal=Canal.WHATSAPP, estado=estado)
    atribuicoes.criar_lead(loja, lead)
    await atendimento.salvar(loja, lead, estado)

    @asynccontextmanager
    async def abrir() -> AsyncIterator[ServicosDaDistribuicao]:
        yield ServicosDaDistribuicao(
            distribuir=DistribuirLead(vendedores, atribuicoes),
            repo=repo,
            vendedores=vendedores,
        )

    casos = CasosHandoff(
        repo=repo,
        publicador=publicador,
        transcricao=RepositorioTranscricaoEmMemoria(),
        atendimento=atendimento,
        aviso=NotificarVendedorNoHandoff(
            abrir=abrir,
            gateway=gateway,
            registro=_Registro(),
            publicador=publicador,
            url_painel="https://painel.loja.exemplo",
        ),
        agora=lambda: AGORA,
    )
    if com_ia:
        await casos.avisar_sem_transferir(loja, lead, motivo, observacoes_llm=False)
    else:
        await casos.chamar_vendedor(loja, lead, motivo)
    (texto,) = gateway.textos
    return texto


@pytest.mark.parametrize(
    ("motivo", "extra", "com_ia"),
    [
        ("pedido_do_cliente", {}, False),
        (MOTIVO_ACORDO_FECHADO, {"acordo": ACORDO}, True),
        (MOTIVO_VISITA_MARCADA, {"visita": VISITA}, True),
    ],
    ids=["handoff", "acordo", "visita"],
)
async def test_vendedor_recebe_o_sobre_o_cliente(
    motivo: str, extra: dict[str, object], com_ia: bool
) -> None:
    texto = await _aviso_ao_vendedor(_estado(**extra), motivo, com_ia=com_ia)

    assert BLOCO in texto
    assert texto.count("o meu atual trava muito") == 1
    assert texto.count("fotos") == 1 and texto.count("R$ 4.000") == 1


async def test_aviso_sem_fatos_uso_nem_orcamento_nao_tem_o_trecho() -> None:
    texto = await _aviso_ao_vendedor(EstadoAtendimento(), "pedido_do_cliente", com_ia=False)

    assert "Sobre o cliente" not in texto
