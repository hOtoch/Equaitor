"""Perguntas paralelas do cliente e FAQ da loja (#107).

`antes` roda antes do LLM: extrai as perguntas do que o cliente escreveu no turno (por regras, em
`domain/intencoes.py`), grava em `estado.perguntas_abertas` (a lista vale para a rodada: cada turno
a reescreve) e entrega ao modelo uma nota com o que responder TAMBEM, na mesma mensagem: a
resposta pronta do FAQ (com os dados da loja) ou a ferramenta a chamar (brinde, desconto, e
`consultar_preco` para juros, debito e pagamento dividido: o valor sai do codigo). Pergunta
`outra` com "Outras informacoes" cadastradas manda consultar esse texto da loja.

Nao ha mais gancho de saida (spec 017): o codigo nao cola a linha do FAQ no texto da IA; a nota
manda responder e o estilo e dela. Campo da loja vazio: a nota manda dizer que o vendedor confirma.

Spec 052: a nota so informa ("o cliente tambem perguntou; a resposta e Y"), sem ordem de pergunta
nem de tamanho. Juros e debito sem aparelho na ficha devolvem o candidato `MODELO`; quem escolhe o
passo do turno e o `decidir`.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from typing import Any

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ResultadoEntrada
from app.application.config.modelos import PerfilLoja
from app.domain.intencoes import (
    FAQ,
    Pergunta,
    TipoPergunta,
    extrair_perguntas,
    responder_faq,
)
from app.domain.proximo_passo import Candidato, Passo

_ROTULO = {
    TipoPergunta.HORARIO_DIA: "horário",
    TipoPergunta.ENDERECO: "endereço",
    TipoPergunta.GARANTIA: "garantia",
    TipoPergunta.ENTREGA: "entrega",
    TipoPergunta.NOTA_FISCAL: "nota fiscal",
    TipoPergunta.MOEDA: "moeda",
}
_INSTRUCAO_FERRAMENTA = {
    TipoPergunta.BRINDE: (
        "brinde → chame `liberar_desconto('brinde_ou_beneficio')` e avise que um vendedor vai ver"
    ),
    TipoPergunta.DESCONTO: "desconto → chame `liberar_desconto('mais_desconto')`",
    TipoPergunta.PRECO: (
        "preço do celular → só com a ficha completa (`calcular_proposta`); senão diga o que falta"
    ),
    TipoPergunta.TROCA: "aparelho na troca → registre o aparelho com `registrar_usado`",
    TipoPergunta.VALOR_TROCA: (
        "valor da troca → diga uma vez o `estimativa_troca.maximo_sem_avarias` de "
        "`registrar_usado` (chame com o que já sabe do usado) como o máximo sem avarias "
        '("sem nenhuma avaria ele vale até R$ X; o valor fecha depois das perguntas"), sem o '
        "preço com troca; sem modelo e capacidade do usado o valor ainda não sai; com a "
        "avaliação já fechada, repita o `valor` que a ferramenta devolver (ele pediu)"
    ),
    TipoPergunta.FOTO: (
        "foto → chame `enviar_foto` com o SKU da cor que ele pediu (vale antes de escolher o "
        "aparelho); com `enviada` falso, diga que não tem foto dessa cor, sem mandar "
        "outra"
    ),
    TipoPergunta.JUROS: (
        "juros → chame `consultar_preco` (com as `parcelas` que ele disse) e diga só o que "
        "`cartao` devolver: com `cartao.parcela_sem_juros`, sem juros em até `parcelas` vezes de "
        "`valor_parcela` (N = `cartao.sem_juros_ate`; `acima_com_taxa` = acima disso tem a taxa "
        "do cartão); com `cartao.sem_juros_so_no`, sem juros só nessa forma; nunca "
        '"sem juros em até 1x"'
    ),
    TipoPergunta.DEBITO: (
        "débito → chame `consultar_preco` com `forma='debito'` e diga só o `debito.valor`; "
        "sem `debito` na resposta, o vendedor confirma"
    ),
    TipoPergunta.PAGAMENTO_MISTO: (
        "pagamento dividido → chame `consultar_preco` com `forma='misto'` e `entrada_pct` "
        "(ex.: metade = 50) ou `entrada` em reais; diga só o que `misto` devolver; com "
        "`misto_recusado`, explique que a loja não divide o pagamento e ofereça Pix ou cartão"
    ),
}
_SEM_APARELHO = (
    "o cliente ainda não definiu o aparelho, então a conta não tem de onde sair (o modelo é o "
    "próximo passo)"
)
_PEDEM_APARELHO = frozenset({TipoPergunta.JUROS, TipoPergunta.DEBITO})
_OUTRAS_INFORMACOES = (
    'outra pergunta → veja "Outras informações" da loja no bloco de dados; se a resposta não '
    "estiver lá, diga que o vendedor confirma, sem inventar (preço, desconto e prazo dali não "
    "valem)"
)
_SEM_DADO = "diga que o vendedor confirma esse dado, sem inventar"


def _para_dict(p: Pergunta) -> dict[str, Any]:
    return {"tipo": p.tipo.value, "dia": p.dia, "trecho": p.trecho}


@dataclass(frozen=True, slots=True)
class _PerfilDoTurno:
    """O que o FAQ le: o perfil da loja mais as moedas do pagamento (que vivem noutra tabela)."""

    perfil: PerfilLoja
    moedas: Collection[str]

    @property
    def endereco(self) -> str:
        return self.perfil.endereco

    @property
    def horarios(self) -> Mapping[str, str]:
        return self.perfil.horarios

    @property
    def horario_observacao(self) -> str:
        return self.perfil.horario_observacao

    @property
    def garantia(self) -> str | None:
        return self.perfil.garantia

    @property
    def entrega_motoboy(self) -> bool:
        return self.perfil.entrega_motoboy

    @property
    def entrega_observacao(self) -> str | None:
        return self.perfil.entrega_observacao

    @property
    def nota_fiscal(self) -> bool | None:
        return self.perfil.nota_fiscal

    @property
    def nota_fiscal_observacao(self) -> str | None:
        return self.perfil.nota_fiscal_observacao

    @property
    def garantia_novo(self) -> str | None:
        return self.perfil.garantia_novo

    @property
    def garantia_seminovo(self) -> str | None:
        return self.perfil.garantia_seminovo


def _faq(ctx: ContextoTurno) -> _PerfilDoTurno:
    return _PerfilDoTurno(ctx.perfil, tuple(m.value for m in ctx.moedas))


def _responder(p: Pergunta, ctx: ContextoTurno, estado: EstadoAtendimento) -> str | None:
    return responder_faq(p, _faq(ctx), hoje=ctx.hoje, condicao=estado.ficha.interesse.condicao)


def _item_da_nota(p: Pergunta, ctx: ContextoTurno, estado: EstadoAtendimento) -> str | None:
    if p.tipo in FAQ:
        rotulo = p.dia if p.dia is not None else _ROTULO[p.tipo]
        resposta = _responder(p, ctx, estado)
        return f"{rotulo} → {resposta if resposta is not None else _SEM_DADO}"
    if p.tipo is TipoPergunta.OUTRA and (ctx.perfil.outras_informacoes or "").strip():
        return _OUTRAS_INFORMACOES
    instrucao = _INSTRUCAO_FERRAMENTA.get(p.tipo)
    if instrucao is not None and _falta_o_aparelho(p, estado):
        return f"{instrucao}; {_SEM_APARELHO}"
    return instrucao


def _falta_o_aparelho(p: Pergunta, estado: EstadoAtendimento) -> bool:
    """Juros e debito dependem do aparelho: sem modelo na ficha, o passo e saber qual e."""
    return p.tipo in _PEDEM_APARELHO and estado.ficha.interesse.modelo is None


async def antes(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
    achadas = extrair_perguntas("\n".join(ctx.textos))
    abertas = tuple(_para_dict(p) for p in achadas)
    if abertas != estado.perguntas_abertas:
        estado = replace(estado, perguntas_abertas=abertas)
    itens = [item for p in achadas if (item := _item_da_nota(p, ctx, estado)) is not None]
    if not itens:
        return ResultadoEntrada(estado=estado)
    nota = (
        "O cliente também perguntou, e a resposta vai na mesma mensagem: " + "; ".join(itens) + "."
    )
    candidatos = (
        (Candidato(Passo.MODELO, origem="perguntas"),)
        if any(_falta_o_aparelho(p, estado) for p in achadas)
        else ()
    )
    return ResultadoEntrada(estado=estado, notas=(nota,), candidatos=candidatos)
