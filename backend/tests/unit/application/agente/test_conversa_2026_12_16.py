"""Regressao da conversa real de 2026-12-16 (WhatsApp, loja demo; spec 050, EQ-356), anonimizada.

O cliente perguntou "o seminovo tem quanto de % de bateria?" quando a IA ainda esperava a escolha
entre novo e seminovo. A LLM chamou `consultar_estoque` com `condicao: seminovo` e `ver_bateria`, e
o codigo gravou o seminovo na ficha como se ele o tivesse escolhido. A bateria saiu anonima
(`baterias_seminovos`, "deste seminovo"): a IA negou o dado e, na mensagem seguinte, deu 90% do
White Titanium.

Estoque do caso: iPhone 16 Pro Max 256GB em 4 cores; as 3 primeiras com seminovo e bateria, a
Desert Titanium com seminovo sem o dado. As ferramentas sao as reais.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas import ResultadoFerramenta
from app.application.agente.turno import ContextoTurno, repeticao
from app.application.config.modelos import PerfilLoja
from app.domain.estoque import Condicao

from .apoio_ferramentas import Ambiente, criar_ambiente, item, na_rodada

S = Condicao.SEMINOVO
MODELO = "iPhone 16 Pro Max"
ITENS = [
    item("N-WHITE", MODELO, 256, "White Titanium", 9000, qtd=3),
    item("S-WHITE", MODELO, 256, "White Titanium", 7600, qtd=1, condicao=S, bateria=90),
    item("N-NATURAL", MODELO, 256, "Natural Titanium", 9000, qtd=2),
    item("S-NATURAL", MODELO, 256, "Natural Titanium", 7500, qtd=1, condicao=S, bateria=87),
    item("N-BLACK", MODELO, 256, "Black Titanium", 9000, qtd=2),
    item("S-BLACK", MODELO, 256, "Black Titanium", 7700, qtd=1, condicao=S, bateria=100),
    item("N-DESERT", MODELO, 256, "Desert Titanium", 9000, qtd=1),
    item("S-DESERT", MODELO, 256, "Desert Titanium", 7400, qtd=1, condicao=S),
]
BASE = {"modelo": MODELO, "capacidade": "256GB"}
PERGUNTA = "o seminovo tem quanto de % de bateria?"


async def _no_turno_da_pergunta(
    fala: str, entrada: dict[str, Any]
) -> tuple[ResultadoFerramenta, Ambiente]:
    base = await criar_ambiente(ITENS)
    # o interesse entra num turno anterior, em que o cliente disse o modelo e a capacidade
    antes = na_rodada(base, "rodada-0", "quero o iphone 16 pro max de 256gb")
    estado, _ = await antes.seq(
        EstadoAtendimento(), ("registrar_interesse", {**BASE, "cor": None, "condicao": None})
    )
    amb = na_rodada(base, "rodada-1", fala)
    return await amb.rodar("consultar_estoque", entrada, estado), amb


async def test_pergunta_da_bateria_nao_escolhe_o_seminovo() -> None:
    """A LLM passou `condicao: seminovo` com `ver_bateria`: a condicao filtra, mas nao e gravada."""
    r, _ = await _no_turno_da_pergunta(
        PERGUNTA, {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.condicao is None
    assert r.conteudo["etapa"] == "cores"  # a consulta continua so com os seminovos


async def test_escolher_o_seminovo_grava_a_condicao() -> None:
    r, _ = await _no_turno_da_pergunta(
        "quero o seminovo", {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO


async def test_sem_ver_bateria_a_condicao_grava_como_antes() -> None:
    r, _ = await _no_turno_da_pergunta("quero o seminovo", {**BASE, "condicao": "seminovo"})
    assert r.estado.ficha.interesse.condicao is Condicao.SEMINOVO


async def test_bateria_por_cor_na_etapa_da_condicao() -> None:
    """Sem `condicao` (o prompt manda omitir com `ver_bateria`): as 4 cores, cada uma com a sua
    bateria, e a pergunta da condicao repetida no fim."""
    r, _ = await _no_turno_da_pergunta(PERGUNTA, {**BASE, "ver_bateria": True})
    assert r.conteudo["etapa"] == "condicoes"
    assert r.conteudo["baterias_por_cor"] == [
        {"cor": "White Titanium", "baterias": [90]},
        {"cor": "Natural Titanium", "baterias": [87]},
        {"cor": "Black Titanium", "baterias": [100]},
        {"cor": "Desert Titanium", "baterias": []},
    ]
    assert "baterias_seminovos" not in r.conteudo
    # spec 065: sem frase pronta; a IA escreve uma linha por cor a partir de `baterias_por_cor`
    assert "texto_pronto" not in r.conteudo
    assert "uma linha por cor" in r.conteudo["instrucao"]
    assert "?" not in r.conteudo["instrucao"]  # so os fatos; a pergunta e do objetivo (052)
    assert "bateria_confirmada_na_loja" not in r.conteudo  # tres cores trazem o dado
    assert r.estado.ficha.interesse.condicao is None


async def test_bateria_por_cor_na_etapa_das_cores() -> None:
    r, _ = await _no_turno_da_pergunta(
        PERGUNTA, {**BASE, "condicao": "seminovo", "ver_bateria": True}
    )
    assert "texto_pronto" not in r.conteudo
    por_cor = {b["cor"]: b["baterias"] for b in r.conteudo["baterias_por_cor"]}
    assert por_cor["White Titanium"] == [90]
    assert por_cor["Desert Titanium"] == []  # sem o dado: o vendedor confirma na loja
    assert "?" not in r.conteudo["instrucao"]


async def test_sem_aviso_de_bateria_quando_a_cor_tem_o_dado() -> None:
    """A IA negou a bateria de uma cor que a tinha: com o dado em alguma cor nao sai a instrucao
    de "o vendedor confirma", e so a cor sem o dado vem com a lista de baterias vazia."""
    r, _ = await _no_turno_da_pergunta(PERGUNTA, {**BASE, "ver_bateria": True})
    assert "instrucao_bateria" not in r.conteudo
    assert "bateria_confirmada_na_loja" not in r.conteudo
    sem_o_dado = [b["cor"] for b in r.conteudo["baterias_por_cor"] if not b["baterias"]]
    assert sem_o_dado == ["Desert Titanium"]
    assert r.estado.bateria_avisada == ()


async def test_nenhuma_cor_com_o_dado_manda_avisar_no_plural() -> None:
    sem_dado = [i for i in ITENS if i.condicao is not S] + [
        item(f"S-{n}", MODELO, 256, c, 7500, qtd=1, condicao=S)
        for n, c in enumerate(["White Titanium", "Black Titanium"])
    ]
    amb = na_rodada(await criar_ambiente(sem_dado), "rodada-1", PERGUNTA)
    r = await amb.rodar("consultar_estoque", {**BASE, "ver_bateria": True}, EstadoAtendimento())
    assert "seminovos" in r.conteudo["instrucao_bateria"]
    assert "deste seminovo" not in json.dumps(r.conteudo, ensure_ascii=False)
    assert len(r.estado.bateria_avisada) == 2
    # PRD 050, borda "nenhuma cor tem o dado": um fato so (`bateria_confirmada_na_loja`)
    assert r.conteudo["bateria_confirmada_na_loja"] is True
    assert "texto_pronto" not in r.conteudo


def _ctx_do_turno(*textos: str) -> ContextoTurno:
    return ContextoTurno(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        perfil=PerfilLoja("Loja Demo", "", "Rua A, 1", {}, ""),
        textos=textos,
        hoje=date(2026, 12, 16),
        agora=datetime(2026, 12, 16, 13, 0, tzinfo=UTC),
    )


async def test_pergunta_da_bateria_nao_vira_tanto_faz_no_turno_real() -> None:
    """Revisao da rodada 1 do PR 487: com `perguntas_anteriores = ["condicao"]` (a IA tinha
    perguntado "novo ou seminovo?"), o gancho `repeticao.antes` tratava a pergunta da bateria como
    pergunta ignorada: gravava `sem_preferencia = {condicao}`, mandava a nota de "assuma a mais
    cara", a ferramenta devolvia so as cores do novo e o `depois` apagava a pergunta da condicao."""
    ctx = _ctx_do_turno(PERGUNTA)
    amb = na_rodada(await criar_ambiente(ITENS), "rodada-1", PERGUNTA)
    estado, _ = await amb.seq(
        EstadoAtendimento(perguntas_anteriores=("condicao",)),
        ("registrar_interesse", {**BASE, "cor": None, "condicao": None}),
    )

    entrada = await repeticao.antes(ctx, estado)
    assert entrada.notas == ()
    assert not entrada.estado.ficha.interesse.sem_preferencia

    r = await amb.rodar("consultar_estoque", {**BASE, "ver_bateria": True}, entrada.estado)
    assert r.conteudo["etapa"] == "condicoes"
    assert "assumida" not in r.conteudo
    assert len(r.conteudo["baterias_por_cor"]) == 4

    assert "texto_pronto" not in r.conteudo
    texto = "Tenho nas condições novo e seminovo. O seminovo tem bateria de 87% a 100%."
    saida = await repeticao.depois(ctx, entrada.estado, texto, [])
    assert saida.texto == texto
