"""Varredura (spec 054, EQ-414): nenhum gancho `depois` corta ou cola texto da IA fora das excecoes.

Cada gancho de saida da cadeia padrao roda, um a um, sobre cenarios em que o codigo ANTES cortava
ou colava (troca presumida, pergunta repetida, valor repetido, frase de retorno, ameaca sem
desconto...). O texto que sai tem de ser o que entrou, exceto:

- `cor_mais_barata` (rede minima da oferta): so ACRESCENTA a frase da oferta; todas as frases
  originais continuam, na mesma ordem. O `preco_pedido` deixou de colar o valor (spec 059, EQ-461):
  ele nao esta em nenhuma excecao, o texto sai sempre como entrou;
- `validacao_saida` (invariantes de conteudo: emoji, garantia, negacao de estoque);
- `falha_consulta` (o aviso fixo da consulta que falhou duas vezes);
- `ameaca`: ou nada, ou a troca pelo aviso fixo de handoff (`aviso_de_handoff(negociacao)`).

Quem quiser outra excecao precisa mexer aqui, de proposito.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from typing import Any
from uuid import uuid4

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import ContextoTurno, ganchos_padrao
from app.application.agente.turno.invariante import aviso_de_handoff
from app.application.config.modelos import PerfilLoja
from app.domain.metricas import MOTIVO_NEGOCIACAO
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente, item

# --- as excecoes ---------------------------------------------------------------------------

SO_ACRESCENTA = frozenset({"cor_mais_barata"})
LIVRES = frozenset({"validacao_saida", "falha_consulta"})
TROCA_POR_AVISO = frozenset({"ameaca"})

_FRASES = re.compile(r"[^.!?]+[.!?]*\s*")

# --- cenarios ------------------------------------------------------------------------------


def _perfil() -> PerfilLoja:
    return PerfilLoja("Loja Demo Celulares", "Lucas", "Rua A, 1", {}, "")


@dataclass(frozen=True)
class Cenario:
    nome: str
    textos: tuple[str, ...]
    texto: str
    estado: EstadoAtendimento = field(default_factory=EstadoAtendimento)
    resultados: tuple[dict[str, Any], ...] = ()


def _preco_da_ferramenta() -> dict[str, Any]:
    return {
        "nome": "consultar_preco",
        "entrada": {"modelo": "iPhone 15 Pro Max", "capacidade": "256GB"},
        "saida": {
            "status": "preco",
            "preco_pix": "R$ 6.499,00",
            "sku": "IP15PM-256-SEMI-AZUL",
            "cartao": {"parcelas": 18, "valor_parcela": "R$ 415,36"},
        },
        "erro": False,
    }


ULTIMA_COM_VALOR = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00, como pré-análise, e a loja confirma "
    "com o aparelho em mãos. Quando você pretende comprar?"
)

CENARIOS: tuple[Cenario, ...] = (
    Cenario(
        "troca presumida (caso de 2026-12-02)",
        ("ola",),
        "Olá! Sou da equipe da Loja Demo Celulares e vou ajudar você com a troca. "
        "Qual marca e modelo você procura?",
    ),
    Cenario(
        "pergunta repetida (caso de 2026-12-05)",
        ("passa a visão",),
        "Beleza, vou olhar aqui. Qual capacidade você prefere?",
        EstadoAtendimento(perguntas_anteriores=("capacidade",)),
    ),
    Cenario(
        "valor repetido (caso de 2026-12-07)",
        ("mes que vem",),
        "Fechou, janeiro. Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00, como "
        "pré-análise, e a loja confirma com o aparelho em mãos. Como você prefere pagar?",
        EstadoAtendimento(ultima_resposta_ia=ULTIMA_COM_VALOR),
    ),
    Cenario(
        "frase de retorno ausente",
        ("oi, tem iphone 16?",),
        "Claro! Qual modelo?",
        EstadoAtendimento(
            ia_retornou=True,
            frase_retorno="O vendedor está ocupado agora; enquanto isso eu sigo com você.",
        ),
    ),
    Cenario(
        "ameaca de ir embora sem a ferramenta",
        ("se nao der desconto eu vou embora",),
        "Entendo. Posso ver o que consigo. Qual forma de pagamento você prefere?",
        EstadoAtendimento(preco_mostrado={"sku": "IP15-128-PRETO", "preco_pix": "4299.00"}),
    ),
    Cenario(
        "preco pedido e a IA esqueceu o valor",
        ("Gostaria de informações sobre o iPhone 15 Pro Max 256 GB seminovo, valor à vista.",),
        "Boa tarde. Sou Lucas, da Loja Demo Celulares. O iPhone 15 Pro Max está entre as últimas "
        "unidades. A cor é muito elegante. Você vai dar um aparelho usado na troca?",
        resultados=(_preco_da_ferramenta(),),
    ),
    Cenario(
        "achei caro e ha cor mais barata",
        ("achei caro",),
        "Entendo, é um investimento mesmo. Posso ver isso com você. Quer seguir com ele?",
        EstadoAtendimento(preco_mostrado={"sku": "IP15-128-PRETO", "preco_pix": "4299.00"}),
    ),
    Cenario(
        "texto comum de apresentacao",
        ("oi",),
        "Olá! Sou o Lucas, da Loja Demo Celulares. Qual aparelho você procura?",
    ),
    Cenario(
        "troca em aberto afirmada, com duas frases sobre ela",
        ("quero um iphone 16",),
        "Temos o iPhone 16. A loja faz troca do seu usado. Aceitamos troca de qualquer marca. "
        "Quer ver as cores?",
    ),
)

ITENS = [
    item("IP15-128-PRETO", "iPhone 15", 128, "Preto", 4299),
    item("IP15-128-ROSA", "iPhone 15", 128, "Rosa", 4199),
]


def _ctx(cenario: Cenario, amb: Ambiente) -> ContextoTurno:
    return ContextoTurno(
        loja_id=amb.loja_id,
        lead_id=amb.lead_id,
        conversa_id=uuid4(),
        perfil=_perfil(),
        textos=cenario.textos,
        hoje=date(2026, 12, 10),
        agora=datetime(2026, 12, 10, 15, 0, tzinfo=UTC),
        estoque=amb.ctx.estoque,
        config=amb.casos,
    )


def _nome(gancho: Any) -> str:
    return str(gancho.__module__).rsplit(".", 1)[-1]


def _frases(texto: str) -> list[str]:
    return [f.strip() for f in _FRASES.findall(texto) if f.strip()]


def _so_acrescenta(original: str, novo: str) -> bool:
    """Todas as frases originais continuam, na mesma ordem (pode haver frases a mais)."""
    restantes = iter(_frases(novo))
    return all(any(frase == achada for achada in restantes) for frase in _frases(original))


async def test_nenhum_gancho_depois_corta_ou_cola_fora_das_excecoes() -> None:
    amb = await criar_ambiente(ITENS)
    mudaram: dict[str, int] = {}
    for gancho in ganchos_padrao().depois:
        nome = _nome(gancho)
        for cenario in CENARIOS:
            saida = await gancho(
                _ctx(cenario, amb), cenario.estado, cenario.texto, cenario.resultados
            )
            if saida.texto == cenario.texto:
                continue
            mudaram[nome] = mudaram.get(nome, 0) + 1
            onde = f"{nome} em '{cenario.nome}'"
            if nome in SO_ACRESCENTA:
                assert _so_acrescenta(cenario.texto, saida.texto), onde
            elif nome in TROCA_POR_AVISO:
                assert saida.texto == aviso_de_handoff(MOTIVO_NEGOCIACAO), onde
                assert saida.estado is not None and saida.estado.handoff_solicitado, onde
            else:
                assert nome in LIVRES, f"{onde} mudou o texto: {saida.texto!r}"
    # sanidade: o corpus exercita de fato as excecoes que mexem no texto
    assert not mudaram.get("preco_pedido"), "o preco_pedido nao cola mais o valor (spec 059)"
    assert mudaram.get("cor_mais_barata"), "o corpus nao exercita a rede minima da cor"
    assert mudaram.get("ameaca"), "o corpus nao exercita o aviso de handoff da ameaca"


async def test_a_cadeia_inteira_encadeada_tambem_nao_corta() -> None:
    """Os ganchos um depois do outro (como no turno): nas frases do caso de troca, nada some."""
    amb = await criar_ambiente(ITENS)
    cenario = CENARIOS[0]
    texto = cenario.texto
    estado: EstadoAtendimento = cenario.estado
    for gancho in ganchos_padrao().depois:
        if _nome(gancho) in LIVRES:
            continue
        saida = await gancho(
            _ctx(replace(cenario, estado=estado), amb), estado, texto, cenario.resultados
        )
        texto = saida.texto
        if saida.estado is not None:
            estado = saida.estado
    assert texto == cenario.texto


def test_as_frases_originais_sao_vistas_pela_funcao_de_acrescimo() -> None:
    """A propria varredura: sumir uma frase ou trocar a ordem reprova; acrescentar nao."""
    base = "Oi. Tudo bem? Quer ver?"
    assert _so_acrescenta(base, "Oi. Custa R$ 10,00. Tudo bem? Quer ver?")
    assert not _so_acrescenta(base, "Oi. Quer ver?")
    assert not _so_acrescenta(base, "Tudo bem? Oi. Quer ver?")


def test_as_excecoes_sao_so_as_combinadas() -> None:
    assert {"cor_mais_barata"} == SO_ACRESCENTA
    assert {"validacao_saida", "falha_consulta"} == LIVRES
    assert {"ameaca"} == TROCA_POR_AVISO
