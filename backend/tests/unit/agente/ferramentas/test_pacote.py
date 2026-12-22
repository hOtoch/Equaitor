"""Contrato do pacote de ferramentas: definicoes identicas ao snapshot e modulos reservados."""

from __future__ import annotations

import dataclasses
import importlib
import json
from pathlib import Path

import pytest

from app.application.agente.ferramentas import CatalogoFerramentas, Ferramenta

SNAPSHOT = Path(__file__).parent / "snapshot_definicoes.json"

MODULOS_MOVIDOS = {
    "interesse": ["registrar_interesse"],
    "estoque": ["consultar_estoque", "confirmar_item"],
    "usado": ["registrar_usado", "registrar_leitura_imagem"],
    "compra": ["registrar_compra"],
    "negociacao": ["calcular_proposta", "liberar_desconto"],
    "concorrente": ["comparar_concorrente"],
    "fechamento": ["confirmar_pedido", "fechar_acordo", "chamar_vendedor"],
    "preco": ["consultar_preco"],
    "cliente": ["registrar_cliente"],
    "recontato": ["registrar_retorno", "registrar_indicacao"],
    "foto": ["enviar_foto"],
    "retirada": ["agendar_retirada"],
    "recomendacao": ["recomendar_aparelho", "sugerir_upgrade"],
    "visita": ["marcar_visita"],
    "memoria": ["anotar_contexto"],
}
MODULOS_RESERVADOS: list[str] = []


def test_definicoes_identicas_ao_snapshot_de_antes_da_mudanca() -> None:
    esperado = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    # as ferramentas novas do M13 entram DEPOIS das de sempre (ordem do cache do prefixo)
    atual = [dataclasses.asdict(d) for d in CatalogoFerramentas().definicoes()]
    assert [d["nome"] for d in atual[: len(esperado)]] == [d["nome"] for d in esperado]
    assert atual[: len(esperado)] == esperado


def test_a_ferramenta_nova_entra_no_fim_da_lista() -> None:
    """Spec 075: o prefixo cacheado so ganha no fim; a ordem das que ja existiam nao muda."""
    assert CatalogoFerramentas().definicoes()[-1].nome == "anotar_contexto"


@pytest.mark.parametrize("modulo", MODULOS_RESERVADOS)
def test_modulos_reservados_comecam_vazios(modulo: str) -> None:
    mod = importlib.import_module(f"app.application.agente.ferramentas.{modulo}")
    assert mod.FERRAMENTAS == []


@pytest.mark.parametrize(("modulo", "nomes"), MODULOS_MOVIDOS.items())
def test_cada_modulo_declara_as_suas_ferramentas(modulo: str, nomes: list[str]) -> None:
    mod = importlib.import_module(f"app.application.agente.ferramentas.{modulo}")
    assert all(isinstance(f, Ferramenta) for f in mod.FERRAMENTAS)
    assert sorted(f.definicao.nome for f in mod.FERRAMENTAS) == sorted(nomes)
