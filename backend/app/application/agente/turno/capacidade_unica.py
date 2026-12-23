"""Gancho `capacidade_unica` (spec 078, EQ-619): a recusa da unica capacidade e o aparelho parecido.

Quem responde "nao, queria o de 512" a "so temos o de 256GB, serve?" ouvia a mesma pergunta. O
codigo le a recusa contra a pergunta guardada (`estado.capacidade_perguntada`), antes do LLM:

- com a capacidade que ele quer (a citada agora ou a `pedida_gb`), busca o parecido no estoque, sem
  as cores recusadas e dentro do orcamento: achou, o objetivo e oferece-lo (sem preco); nao achou, a
  pergunta passa a ser se aceita outra capacidade;
- sem nenhuma capacidade pedida, a pergunta passa a ser qual ele procura;
- um "nao" sem capacidade a quem ja recusou nao repete a busca nem a oferta: depois de "aceita
  outra capacidade?", o assunto se encerra (`encerrada`): a pergunta passa a ser o orcamento, ou, se
  ele ja o disse, outro modelo;
- o orcamento que a IA registra no mesmo turno refaz a busca (`refazer_a_oferta`);
- se a resposta da recusa foi descartada (`refazer`), o turno seguinte a refaz;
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
from app.application.agente.estado import EstadoAtendimento, quer_a_que_nao_ha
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
    aceitou_a_capacidade,
    negou_outra_capacidade,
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
_SO_QUER: Final = re.compile(
    r"(?:\s*\b(?:sim|ok|beleza|entao|ta|bom|quero|vou|querer|queria|prefiro|pode|ser|levar|levo|fico|"
    r"com|manda|esse|essa|mesmo|o|a|de|da|do|por|favor|gb|giga|gigas)\b)*\s*"
)
"""O que sobra de "quero o 17 pro de 512gb entao" sem o nome do aparelho e a capacidade."""
_QUER: Final = re.compile(r"\b(?:quero|querer|queria|prefiro|pode ser|levar|levo|fico|manda)\b")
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


def _quer_o_modelo(fala: str, p: CapacidadePerguntada, *, oferecido_agora: bool) -> bool:
    """A fala so pede o parecido pelo nome. "O 17 pro e caro" ou "tenho um 17 pro" so o citam; o
    nome sozinho vale como resposta a oferta, nao a outra pergunta."""
    assert p.oferecido is not None
    if not cita_modelo(fala, p.oferecido):
        return False
    do_aparelho = {*_normalizar(p.oferecido).split(), str(p.pedida_gb), f"{p.pedida_gb}gb"}
    normal = _normalizar(fala)
    sobra = " ".join(t for t in normal.split() if t not in do_aparelho)
    return _SO_QUER.fullmatch(sobra) is not None and (
        oferecido_agora or _QUER.search(normal) is not None
    )


def _aceitou_o_parecido(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool:
    """O cliente ficou com o parecido oferecido: pede o modelo dele, ou diz "sim" a oferta. Na
    duvida, False: o aparelho da ficha nao muda."""
    if p.oferecido is None or p.pedida_gb is None:
        return False
    normal = _normalizar(fala)
    if "?" in normal or _NEGACAO.search(normal):
        return False
    if capacidades_citadas(fala) - {p.pedida_gb}:
        return False  # "vai o de 256 entao"
    oferecido_agora = _ofereceu(ultima_resposta, p.oferecido, p.pedida_gb) and not (
        sim_a_outro_assunto("sim", ultima_resposta)
    )
    if modelos_citados(fala):
        return _quer_o_modelo(fala, p, oferecido_agora=oferecido_agora)
    return (afirmacao_curta(fala) or _QUERO_ESSE.search(normal) is not None) and oferecido_agora


def _ficou_com_a_unica(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool:
    return p.capacidade_gb in capacidades_citadas(fala) or aceitou_a_capacidade(
        fala, ultima_resposta, p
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


def _encerrar(estado: EstadoAtendimento, p: CapacidadePerguntada) -> ResultadoEntrada:
    """Ele tambem nao quer outra capacidade: vem o orcamento, uma vez. Com o orcamento ja dito o
    decisor o descarta e fica a CAPACIDADE, que encerrada vira "quer ver outro modelo?"."""
    outro_modelo = Candidato(Passo.CAPACIDADE, ORIGEM_DA_RECUSA)
    orcamento = Candidato(Passo.ORCAMENTO, ORIGEM_DA_RECUSA)
    ja_encerrada = estado.capacidade_perguntada is not None and (
        estado.capacidade_perguntada.encerrada
    )
    return ResultadoEntrada(
        estado=replace(estado, capacidade_perguntada=replace(p, encerrada=True)),
        candidatos=(outro_modelo,) if ja_encerrada else (outro_modelo, orcamento),
    )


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
    negou = negou_outra_capacidade(fala, estado.ultima_resposta_ia, p)
    if p.refazer and not (querida or _ficou_com_a_unica(fala, estado.ultima_resposta_ia, p)):
        querida = p.pedida_gb  # a resposta da recusa nao chegou a ele: sai agora
    elif not querida and p.recusada and p.pedida_gb is not None and (querida is None or negou):
        return _encerrar(estado, p)
    elif querida is False or (querida is None and p.recusada):
        return ResultadoEntrada(estado=estado)
    pedida = querida if querida is not None else p.pedida_gb
    recusada = replace(
        p,
        recusada=True,
        encerrada=pedida == p.pedida_gb and (p.encerrada or negou),
        pedida_gb=pedida,
        oferecido=p.oferecido if pedida == p.pedida_gb else None,
        ja_oferecidos=p.ja_oferecidos if pedida == p.pedida_gb else (),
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
            if i.modelo.nome not in (recusada.oferecido, *recusada.ja_oferecidos)
        ),
        None,
    )
    if achado is None and recusada.encerrada:
        return _encerrar(estado, recusada)
    if achado is None:
        return ResultadoEntrada(
            estado=replace(estado, capacidade_perguntada=recusada), candidatos=(pergunta,)
        )
    vistos = recusada.ja_oferecidos
    if recusada.oferecido is not None:
        vistos = (*vistos, recusada.oferecido)
    recusada = replace(recusada, oferecido=achado, ja_oferecidos=vistos, encerrada=False)
    return ResultadoEntrada(
        estado=replace(estado, capacidade_perguntada=recusada),
        notas=(fatos_do_parecido(recusada, achado),),
        candidatos=(passo_do_parecido(p.modelo, achado, pedida),),
    )


async def refazer_a_oferta(
    ctx: ContextoTurno, antes_do_turno: EstadoAtendimento, estado: EstadoAtendimento
) -> ResultadoEntrada:
    """A resposta a recusa, de novo, com o orcamento que a IA registrou depois do gancho: o parecido
    escolhido antes pode passar do valor. Parte da pergunta como estava no inicio do turno."""
    p = estado.capacidade_perguntada
    if p is None or antes_do_turno.capacidade_perguntada is None:
        return ResultadoEntrada(estado=estado)
    ficha = estado.ficha
    if quer_a_que_nao_ha(p, ficha.interesse):
        ficha = ficha.com_interesse(capacidade=None)
    inicio = replace(
        estado, ficha=ficha, capacidade_perguntada=antes_do_turno.capacidade_perguntada
    )
    return await antes(ctx, inicio)
