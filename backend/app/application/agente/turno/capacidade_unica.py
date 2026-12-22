"""Gancho `capacidade_unica` (spec 078, EQ-619): a recusa da unica capacidade e o aparelho parecido.

Quem responde "nao, queria o de 512" a "so temos o de 256GB, serve?" ouvia a mesma pergunta. O
codigo le a recusa contra a pergunta guardada (`estado.capacidade_perguntada`), antes do LLM:

- com a capacidade que ele quer (a citada agora ou a `pedida_gb`), busca o parecido no estoque, sem
  as cores recusadas e dentro do orcamento: achou, o objetivo e oferece-lo (sem preco); nao achou, a
  pergunta passa a ser se aceita outra capacidade;
- sem nenhuma capacidade pedida, a pergunta passa a ser qual ele procura;
- um "nao" sem capacidade a quem ja recusou nao repete a busca nem a oferta;
- o "sim" (ou "quero o 17 Pro") a oferta do parecido troca o aparelho da ficha, com a capacidade que
  ele ja tinha dito. "Sim" a outra pergunta nao troca nada.

O estoque so e lido quando ha a pergunta guardada e uma recusa (ou o aceite do parecido).
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import replace
from typing import Final

from app.application.agente.contexto import ContextoFerramentas
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.estoque import (
    ORIGEM_DA_RECUSA,
    fatos_do_parecido,
    ficou_de_fora,
    filtrar_pelo_pedido,
    itens_da_loja,
    passo_do_parecido,
)
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.domain.aceite import afirmacao_curta
from app.domain.aceite_da_pergunta import (
    CapacidadePerguntada,
    recusou_a_capacidade,
    sim_a_outro_assunto,
)
from app.domain.catalogo import inferir_marca, parecidos_com_capacidade
from app.domain.escolha import capacidades_citadas, cita_modelo, modelos_citados
from app.domain.estoque import ItemEstoque
from app.domain.perguntas_resposta import perguntas_da_resposta
from app.domain.proximo_passo import Candidato, Passo
from app.domain.valores import Capacidade, ModeloAparelho

_QUERO_ESSE: Final = re.compile(
    r"\b(?:quero|vou querer|vou levar|fico com|pode ser|manda) (?:ess[ea]|ele|ela)\b"
    r"|^(?:sim )?(?:quero|pode) (?:ver|conferir|mostrar)(?: sim)?$"
)
_NEGACAO: Final = re.compile(r"\b(?:nao|nem|nunca)\b")
_OUTRA_ESCOLHA: Final = re.compile(r"\bou\b|\boutr[oa] (?:capacidade|memoria|armazenamento)\b")


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^\w\s?]", " ", sem_acento).split())


def _ofereceu(ultima_resposta: str | None, modelo: str, capacidade_gb: int) -> bool:
    """A ultima resposta da IA cita o parecido e faz uma pergunta so, sem outra escolha."""
    if not ultima_resposta or not cita_modelo(ultima_resposta, modelo):
        return False
    perguntas = perguntas_da_resposta(ultima_resposta)
    return (
        len(perguntas) == 1
        and _OUTRA_ESCOLHA.search(_normalizar(perguntas[0])) is None
        and not capacidades_citadas(perguntas[0]) - {capacidade_gb}
    )


def _aceitou_o_parecido(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool:
    """O cliente ficou com o parecido oferecido: cita o modelo dele, ou diz "sim" a oferta. Na
    duvida, False: o aparelho da ficha nao muda."""
    if p.oferecido is None or p.pedida_gb is None:
        return False
    normal = _normalizar(fala)
    if "?" in normal or _NEGACAO.search(normal):
        return False
    if capacidades_citadas(fala) - {p.pedida_gb}:
        return False  # "vai o de 256 entao"
    if cita_modelo(fala, p.oferecido):
        return True
    if modelos_citados(fala):
        return False  # outro aparelho
    return (
        (afirmacao_curta(fala) or _QUERO_ESSE.search(normal) is not None)
        and not sim_a_outro_assunto(fala, ultima_resposta)
        and _ofereceu(ultima_resposta, p.oferecido, p.pedida_gb)
    )


def _modelo(nome: str, itens: list[ItemEstoque]) -> ModeloAparelho:
    achado = next((i.modelo for i in itens if i.modelo.nome.casefold() == nome.casefold()), None)
    return achado or ModeloAparelho.de(nome, inferir_marca(nome) or "Outra")


def _ferramentas(ctx: ContextoTurno) -> ContextoFerramentas | None:
    if ctx.estoque is None or ctx.config is None:
        return None
    return ContextoFerramentas(
        loja_id=ctx.loja_id,
        lead_id=ctx.lead_id,
        estoque=ctx.estoque,
        config=ctx.config,
        hoje=ctx.hoje,
    )


async def _ficar_com_o_parecido(
    fctx: ContextoFerramentas, estado: EstadoAtendimento, oferecido: str, capacidade_gb: int
) -> EstadoAtendimento:
    ficha = estado.ficha.com_interesse(
        modelo=_modelo(oferecido, await itens_da_loja(fctx)),
        capacidade=Capacidade(capacidade_gb),
        cor=None,
        sku_estoque_confirmado=None,
    )
    return replace(estado, ficha=ficha, capacidade_perguntada=None, estoque_consultado=False)


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    p = estado.capacidade_perguntada
    fctx = _ferramentas(ctx)
    if p is None or fctx is None:
        return ResultadoEntrada(estado=estado)
    fala = "\n".join(ctx.textos)
    if _aceitou_o_parecido(fala, estado.ultima_resposta_ia, p):
        assert p.oferecido is not None and p.pedida_gb is not None
        novo = await _ficar_com_o_parecido(fctx, estado, p.oferecido, p.pedida_gb)
        return ResultadoEntrada(estado=novo)
    querida = recusou_a_capacidade(fala, estado.ultima_resposta_ia, p)
    if querida is False or (querida is None and p.recusada):
        return ResultadoEntrada(estado=estado)
    pedida = querida if querida is not None else p.pedida_gb
    recusada = replace(
        p,
        recusada=True,
        pedida_gb=pedida,
        oferecido=p.oferecido if pedida == p.pedida_gb else None,
    )
    pergunta = Candidato(Passo.CAPACIDADE, ORIGEM_DA_RECUSA)
    if pedida is None:  # "nao", sem nunca ter dito qual: a pergunta e qual ele procura
        return ResultadoEntrada(
            estado=replace(estado, capacidade_perguntada=recusada), candidatos=(pergunta,)
        )

    da_loja = await itens_da_loja(fctx)
    sem_recusada, dentro = await filtrar_pelo_pedido(fctx, da_loja, estado)
    modelo = _modelo(p.modelo, da_loja)
    if any(i.modelo == modelo and int(i.capacidade) == pedida for i in dentro):
        # o estoque mudou e o proprio modelo tem a pedida: a consulta da IA mostra
        return ResultadoEntrada(estado=replace(estado, capacidade_perguntada=None))
    fora = ficou_de_fora(
        [i for i in da_loja if i.modelo == modelo],
        [i for i in sem_recusada if i.modelo == modelo],
        [i for i in dentro if i.modelo == modelo],
    )
    recusada = replace(recusada, fora=tuple(f for f in fora if f[0] != p.capacidade_gb))
    achado = next(
        (
            i.modelo.nome
            for i in parecidos_com_capacidade(modelo, Capacidade(pedida), dentro)
            if i.modelo.nome != recusada.oferecido
        ),
        None,
    )
    if achado is None:
        return ResultadoEntrada(
            estado=replace(estado, capacidade_perguntada=recusada), candidatos=(pergunta,)
        )
    recusada = replace(recusada, oferecido=achado)
    return ResultadoEntrada(
        estado=replace(estado, capacidade_perguntada=recusada),
        notas=(fatos_do_parecido(recusada, achado),),
        candidatos=(passo_do_parecido(p.modelo, achado, pedida),),
    )
