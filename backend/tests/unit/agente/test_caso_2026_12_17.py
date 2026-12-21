"""Regressao do caso real de 2026-12-17 (WhatsApp, loja demo; spec 052, EQ-395), anonimizada.

O cliente, sem nome no perfil do WhatsApp, abriu a conversa com "ola, boa noite quanto ta o iphone
18 pro max branco?". A loja nao tem o 18 Pro Max, so o 17 Pro. A busca no estoque mandou "ofereca
o equivalente numa frase, terminando com uma pergunta" e o gancho do nome mandou perguntar o nome:
duas ordens de pergunta no mesmo turno, sem prioridade. A IA juntou as duas numa frase so ("Boa
noite! Nao temos o iPhone 18 Pro Max na loja, mas posso te mostrar o iPhone 17 Pro, que e o
equivalente mais proximo. Como posso te chamar e quer conferir esse modelo?"), e o codigo nao
percebeu duas perguntas na mesma frase (a contagem so olhava as interrogacoes).

Agora um objetivo so decide a pergunta do turno (`domain/proximo_passo.decidir`) e o verificador
conta a pergunta emendada por "e" como duas. A ferramenta devolve o equivalente como fato, sem
ordem de pergunta.

Spec 056 (EQ-435): a 1a resposta sem nome nao e mais um objetivo ("fatos e nome", "so cumprimento"):
e a abertura fixa do codigo, sem LLM. O cliente responde o nome e o atendimento segue pelo
equivalente, sem perguntar o nome de novo. Os testes da 1a resposta abaixo foram reescritos para
isso; o caso real continua o mesmo.

Turno inteiro com `FakeLLM` e as ferramentas reais: nenhuma chamada paga.
"""

from __future__ import annotations

import re
from typing import Any
from uuid import UUID

import pytest

from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.llm import BlocoTexto, MensagemLLM
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from tests.unit.application.agente.apoio_ferramentas import item
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    ganchos_sem_troca_presumida,
    resultados_json,
    texto,
)

FALA = "ola, boa noite quanto ta o iphone 18 pro max branco?"
# a resposta real da IA, palavra por palavra (sem dados do cliente)
RESPOSTA_REAL = (
    "Boa noite! Não temos o iPhone 18 Pro Max na loja, mas posso te mostrar o iPhone 17 Pro, "
    "que é o equivalente mais próximo. Como posso te chamar e quer conferir esse modelo?"
)
SO_FATOS = (
    "Boa noite! Não temos o iPhone 18 Pro Max na loja, mas temos o iPhone 17 Pro, o equivalente "
    "mais próximo. Como posso te chamar?"
)
CONSULTA = {"modelo": "iPhone 18 Pro Max", "capacidade": None, "cor": "Branco"}

# ordem de pergunta ou de tamanho: nada disso pode voltar da ferramenta nem do estado do turno
ORDEM = re.compile(
    r"pergunte|termine com|terminando com|numa frase|em uma frase|meia frase|duas frases|"
    r"uma pergunta só|proxima_pergunta",
    re.IGNORECASE,
)


class _LeitorDePerfil:
    def __init__(self, perfil: PerfilAtendimento) -> None:
        self.perfil = perfil

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento:
        return self.perfil


def _perfil(ritmo: Ritmo) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.NEUTRO,
            emoji=UsoEmoji.NENHUM,
            ritmo=ritmo,
            diferenciais=frozenset(),
            expressoes=(),
            cumprimentos=(),
            rapport=False,
        )
    )


def _texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _sem_o_objetivo(conteudo: str) -> str:
    """O texto sem o bloco do objetivo (ele e o unico que manda perguntar, e com as palavras do
    decisor: "pergunte o nome" no ritmo consultivo)."""
    return re.sub(r"OBJETIVO DO TURNO:.*\nPergunta \(modelo.*", "", conteudo)


def _estado_do_turno(c: Cenario, n: int = 0) -> str:
    estados = [
        _texto(m)
        for m in c.llm.chamadas[n].mensagens
        if m.papel == "system" and "ESTADO DO ATENDIMENTO" in _texto(m)
    ]
    return estados[-1]  # o do turno (o historico pode ter os dos turnos anteriores)


def _eventos(c: Cenario) -> list[tuple[str, dict[str, Any]]]:
    return [(e.tipo, e.payload) for e in c.eventos.registrados]


async def _cenario(
    roteiro: list[Any],
    *,
    ritmo: Ritmo | None = None,
    reescrita: bool = False,
    abertura: bool = False,
) -> Cenario:
    """Loja com o 17 Pro (e sem o 18 Pro Max); a cliente nao tem nome no WhatsApp."""
    c = await criar_cenario(
        roteiro,
        ganchos=ganchos_sem_troca_presumida(reescrita=reescrita, abertura=abertura),
    )
    fonte = c.amb.ctx.estoque._fonte  # type: ignore[attr-defined]
    fonte._itens[c.loja_id] = [
        item("IP17P-256-BRANCO", "iPhone 17 Pro", 256, "Branco", 9000, qtd=2),
        item("IP17P-256-AZUL", "iPhone 17 Pro", 256, "Azul", 9000, qtd=1),
        item("IP16-128-PRETO", "iPhone 16", 128, "Preto", 4830),
    ]
    if ritmo is not None:
        c.caso._perfis = _LeitorDePerfil(_perfil(ritmo))
    return c


def _busca() -> RespostaRoteirizada:
    return RespostaRoteirizada(chamadas=[chamada("t1", "consultar_estoque", CONSULTA)])


# --- a primeira resposta e a abertura; depois o atendimento segue ---------------------------------


@pytest.mark.parametrize("ritmo", [None, Ritmo.DIRETO, Ritmo.CONSULTIVO])
async def test_a_primeira_resposta_sem_nome_e_a_abertura_sem_llm(ritmo: Ritmo | None) -> None:
    c = await _cenario([], ritmo=ritmo, abertura=True)
    await c.turno(FALA)

    assert c.llm.chamadas == []
    assert len(c.canal.textos) == 1
    assert c.canal.textos[0].endswith("Como posso te chamar?")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.nome_perguntado is True


async def test_o_nome_respondido_segue_pelo_equivalente_sem_perguntar_o_nome() -> None:
    """PRD: depois da abertura o cliente responde "Rafael" e o atendimento volta ao pedido da 1a
    mensagem: oferecer o 17 Pro. O equivalente chega como fato, sem ordem de pergunta ou de
    tamanho, e o objetivo e um so (nao ha segundo pedido de pergunta no retorno)."""
    c = await _cenario(
        [_busca(), texto("Prazer, Rafael! Quer conferir o iPhone 17 Pro?")], abertura=True
    )
    await c.turno(FALA)
    await c.turno("Rafael")

    estado = _estado_do_turno(c, 0)
    assert "OBJETIVO DO TURNO" in estado and "PRÓXIMA PERGUNTA" not in estado
    assert "saber como chamar o cliente" not in estado
    assert ORDEM.search(_sem_o_objetivo(estado)) is None, estado

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["nao_tem"] is True
    assert resultado["equivalentes"][0]["modelo"] == "iPhone 17 Pro"
    assert ORDEM.search(str({k: v for k, v in resultado.items() if k != "objetivo"})) is None, (
        resultado
    )
    objetivo = resultado["objetivo"]
    assert "oferecer o modelo equivalente que a loja tem" in objetivo
    assert '"Quer conferir o iPhone 17 Pro?"' in objetivo
    assert "Como posso te chamar" not in objetivo
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]
    depois = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert depois.passo_adiado is None


async def test_a_resposta_real_da_ia_pede_reescrita_e_nao_e_cortada() -> None:
    """A pergunta emendada ("Como posso te chamar e quer conferir esse modelo?") conta como duas:
    reescrita pedida; se a IA repetir, sai inteira (nada e cortado) e o evento mostra a falta."""
    c = await _cenario([_busca(), texto(RESPOSTA_REAL), texto(RESPOSTA_REAL)], reescrita=True)
    await c.turno(FALA)

    assert len(c.llm.chamadas) == 3  # busca, resposta, reescrita
    nota = _texto(c.llm.chamadas[2].mensagens[-1])
    assert "uma pergunta" in nota
    assert ("reescrita_pedida", {"faltas": ["uma_pergunta"]}) in _eventos(c)
    assert c.canal.textos == [RESPOSTA_REAL]  # inteira, sem corte
    assert ("objetivo_nao_cumprido", {"falta": "duas_perguntas"}) in _eventos(c)
    assert "saida_corrigida" not in [t for t, _ in _eventos(c)]


async def test_a_reescrita_com_uma_pergunta_so_sai_sem_evento() -> None:
    c = await _cenario([_busca(), texto(RESPOSTA_REAL), texto(SO_FATOS)], reescrita=True)
    await c.turno(FALA)

    assert c.canal.textos == [SO_FATOS]
    assert "objetivo_nao_cumprido" not in [t for t, _ in _eventos(c)]


async def test_cor_escolhida_na_2a_mensagem_leva_a_data_e_nunca_ao_nome() -> None:
    """Revisao do PR #490, 2026-12-17: "Ana, o azul" com o item unico confirmado. O objetivo que
    voltou ao LLM era "saber qual cor o cliente prefere"; pela ficha o que falta e a data. Com a
    abertura (spec 056) o nome ja foi perguntado antes: o objetivo vai direto a data."""
    c = await _cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada(
                        "t2",
                        "consultar_estoque",
                        {"modelo": "iPhone 17 Pro", "capacidade": "256GB", "cor": "Azul"},
                    )
                ]
            ),
            texto("Perfeito, Ana! O azul ficou separado. Para quando pensa em comprar?"),
        ],
        abertura=True,
    )
    await c.turno("boa noite, quero o iphone 17 pro 256")
    assert c.llm.chamadas == []  # so a abertura

    await c.turno("Ana, o azul")

    (resultado,) = resultados_json(c.llm.chamadas[1].mensagens[-1])
    assert resultado["confirmado"] is True
    objetivo = resultado["objetivo"]
    assert "qual cor" not in objetivo, objetivo
    assert "saber como chamar" not in objetivo, objetivo
    assert "saber para quando o cliente pensa em comprar" in objetivo, objetivo
    e2 = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert e2.ficha.interesse.sku_estoque_confirmado == "IP17P-256-AZUL"
    assert e2.passo_adiado is None
