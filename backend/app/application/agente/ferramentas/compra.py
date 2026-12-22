"""Ferramenta `registrar_compra`.

So grava o que o cliente disse (`domain/evidencia`): cada campo novo precisa de prova, o cliente
citou o assunto na mensagem ou a IA acabou de perguntar sobre ele. Sem prova, o campo fica nulo,
volta em `nao_registrado` e o passo candidato e o da pendencia (o `decidir` escolhe a pergunta).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.pergunta_pagamento import (
    ROTULOS_INSTRUCAO,
    rotulos_aceitos,
)
from app.application.llm import DefinicaoFerramenta
from app.domain.desconto import RegraOportunidadeUnica, oportunidade_unica
from app.domain.evidencia import Assunto, fala_cita
from app.domain.ficha import Pendencia, TipoPagamento
from app.domain.proximo_passo import Candidato, Passo, passo_da_pendencia
from app.domain.valores import Bandeira, Dinheiro

from ._comum import (
    _TEXTOS_PENDENCIA,
    _TIPOS_PAGAMENTO,
    Ferramenta,
    _int_opcional,
    _objeto,
    _Saida,
    _situacao,
    _texto_opcional,
    _txt,
)


def _normalizar_pagamento(
    tipo: TipoPagamento | None,
    parcelas: int | None,
    bandeira: Bandeira | None,
    entrada: Dinheiro | None,
) -> dict[str, Any]:
    """Descarta campos que nao se aplicam ao tipo (ex.: parcelas no Pix)."""
    if tipo is TipoPagamento.PIX:
        parcelas = bandeira = entrada = None
    elif tipo is TipoPagamento.DEBITO:
        parcelas = entrada = None
    elif tipo is TipoPagamento.CREDITO:
        entrada = None
    return {"tipo": tipo, "parcelas": parcelas, "bandeira": bandeira, "entrada": entrada}


async def _exigir_forma_aceita(tipo: TipoPagamento, ctx: ContextoFerramentas) -> None:
    """O dominio decide: forma desligada pela loja e recusada, e o erro lista as aceitas."""
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if formas.aceita(tipo):
        return
    aceitas = rotulos_aceitos(formas)
    if aceitas:
        oferta = f"Formas aceitas: {', '.join(aceitas)}."
    else:
        oferta = "A loja não tem forma de pagamento configurada. Chame o vendedor."
    raise ErroFerramenta(
        f"A loja não aceita {ROTULOS_INSTRUCAO[tipo]} como forma de pagamento. {oferta}",
        formas_aceitas=[t.value for t in formas.tipos()],
        passo=Candidato(Passo.PAGAMENTO_TIPO, "forma_recusada"),
    )


def _com_prova(
    assunto: Assunto, novo: object, atual: object, estado: EstadoAtendimento, fala: str | None
) -> bool:
    """O valor pode ser gravado? Nada novo, sem a fala (chamada interna), o cliente citou o
    assunto ou a IA acabou de perguntar sobre ele."""
    if novo is None or novo == atual or fala is None:
        return True
    return fala_cita(assunto, fala) or assunto.value in estado.assuntos_perguntados


def _rotulo(pendencia: Pendencia) -> str:
    return _TEXTOS_PENDENCIA[pendencia][0]


_DIAS_SEMANA = 7


def _prazo(dias: int) -> str:
    """ "2 semanas" para multiplos de 7 ("1 semana" no singular), senao "N dias"."""
    if dias >= _DIAS_SEMANA and dias % _DIAS_SEMANA == 0:
        semanas = dias // _DIAS_SEMANA
        return "1 semana" if semanas == 1 else f"{semanas} semanas"
    return f"{dias} dias"


def _aviso_oportunidade(
    nova: date, anterior: date | None, hoje: date, regra: RegraOportunidadeUnica
) -> dict[str, Any] | None:
    """Aviso do desconto da oportunidade unica, so quando a data NOVA ativa a regra e a data que
    estava na ficha ainda nao ativava (uma vez por conversa: sem campo novo no estado, a data ja
    gravada e a memoria do aviso)."""
    valor = oportunidade_unica(nova, hoje, regra)
    if valor is None:
        return None
    if anterior is not None and oportunidade_unica(anterior, hoje, regra) is not None:
        return None
    return {
        "valor": str(valor),
        "texto_pronto": (
            f"Como a compra é pra daqui a mais de {_prazo(regra.dias_minimos)}, "
            "você ganha uma condição especial, que já entra no valor final."
        ),
    }


async def _registrar_compra(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    ficha = estado.ficha

    data: date | None = None
    texto_data = _texto_opcional(entrada, "data_prevista")
    if texto_data is not None:
        try:
            data = date.fromisoformat(texto_data)
        except ValueError:
            raise ErroFerramenta(
                f"Data inválida: {texto_data!r}. "
                "Use o formato AAAA-MM-DD (converta o que o cliente disse)."
            ) from None
        if data < ctx.hoje:
            raise ErroFerramenta(
                "Essa data já passou.", passo=Candidato(Passo.DATA, "registrar_compra")
            )

    tipo: TipoPagamento | None = None
    texto_tipo = _texto_opcional(entrada, "tipo_pagamento")
    if texto_tipo is not None:
        try:
            tipo = TipoPagamento(texto_tipo.lower())
        except ValueError:
            validos = ", ".join(t.value for t in TipoPagamento)
            raise ErroFerramenta(
                f"Tipo de pagamento inválido: {texto_tipo!r}. Use um de: {validos}."
            ) from None

    parcelas = _int_opcional(entrada, "parcelas")
    if parcelas is not None and parcelas < 1:
        raise ErroFerramenta("O número de parcelas deve ser pelo menos 1.")

    bandeira: Bandeira | None = None
    texto_bandeira = _texto_opcional(entrada, "bandeira")
    if texto_bandeira is not None:
        try:
            bandeira = Bandeira.parse(texto_bandeira)
        except ValueError:
            validas = ", ".join(b.value for b in Bandeira)
            raise ErroFerramenta(
                f"Bandeira desconhecida: {texto_bandeira!r}. Bandeiras aceitas: {validas}."
            ) from None

    valor_entrada: Dinheiro | None = None
    bruto = entrada.get("entrada")
    if bruto is not None:
        if isinstance(bruto, bool) or not isinstance(bruto, str | int):
            raise ErroFerramenta("O campo 'entrada' deve ser um valor em reais (texto).")
        try:
            valor_entrada = Dinheiro.de(bruto)
        except ValueError:
            raise ErroFerramenta(f"Valor de entrada inválido: {bruto!r}.") from None
        if valor_entrada.negativo:
            raise ErroFerramenta("A entrada não pode ser negativa.")

    atual = ficha.pagamento
    data_anterior = ficha.data_prevista_compra
    fala = ctx.fala_do_cliente
    sem_prova: list[str] = []
    pendencias_sem_prova: list[Pendencia] = []

    def _sem_prova(pendencia: Pendencia) -> None:
        sem_prova.append(_rotulo(pendencia))
        pendencias_sem_prova.append(pendencia)

    if not _com_prova(Assunto.DATA, data, ficha.data_prevista_compra, estado, fala):
        data = None
        _sem_prova(Pendencia.DATA_COMPRA)
    if not _com_prova(Assunto.PAGAMENTO, tipo, atual.tipo, estado, fala):
        tipo = None
        _sem_prova(Pendencia.PAGAMENTO_TIPO)
    if not _com_prova(Assunto.PARCELAS, parcelas, atual.parcelas, estado, fala):
        parcelas = None
        _sem_prova(Pendencia.PAGAMENTO_PARCELAS)
    if not _com_prova(Assunto.BANDEIRA, bandeira, atual.bandeira, estado, fala):
        bandeira = None  # a bandeira nunca e perguntada: sem prova, so descarta
    if not _com_prova(Assunto.ENTRADA, valor_entrada, atual.entrada, estado, fala):
        valor_entrada = None
        _sem_prova(Pendencia.PAGAMENTO_ENTRADA)

    if tipo is not None:
        await _exigir_forma_aceita(tipo, ctx)

    tipo_efetivo = tipo or atual.tipo
    if parcelas is not None or tipo_efetivo is TipoPagamento.ENTRADA_MAIS_CREDITO:
        preco = await ctx.config.obter_preco(ctx.loja_id)
        if preco is None:
            raise ErroFerramenta("A loja ainda não definiu as regras de preço. Chame o vendedor.")
        if parcelas is not None and parcelas > preco.regras.max_parcelas:
            raise ErroFerramenta(
                f"A loja parcela em no máximo {preco.regras.max_parcelas}x.",
                passo=Candidato(Passo.PAGAMENTO_PARCELAS, "registrar_compra"),
            )
        if (
            tipo_efetivo is TipoPagamento.ENTRADA_MAIS_CREDITO
            and not preco.regras.aceita_entrada_mais_cartao
        ):
            raise ErroFerramenta("A loja não aceita entrada mais parcelas no cartão.")

    if data is not None:
        ficha = ficha.com(data_prevista_compra=data)
    ficha = ficha.com_pagamento(
        **_normalizar_pagamento(
            tipo_efetivo,
            parcelas if parcelas is not None else atual.parcelas,
            bandeira or atual.bandeira,
            valor_entrada if valor_entrada is not None else atual.entrada,
        )
    )
    conteudo: dict[str, Any] = {"status": "ok", **_situacao(ficha)}
    conteudo.pop("proxima_pergunta", None)  # quem pergunta e o `decidir` (spec 052)
    passo: Candidato | None = None
    if sem_prova:
        conteudo["nao_registrado"] = sem_prova
        conteudo["instrucao"] = (
            f"O cliente ainda não disse: {', '.join(sem_prova)}. Não presuma: só registre "
            "depois que ele responder."
        )
        passo = Candidato(passo_da_pendencia(pendencias_sem_prova[0], ficha), "registrar_compra")
    if data is not None and data != data_anterior:
        config = await ctx.config.obter_preco(ctx.loja_id)
        aviso = (
            None
            if config is None
            else _aviso_oportunidade(data, data_anterior, ctx.hoje, config.oportunidade)
        )
        if aviso is not None:
            conteudo["desconto_oportunidade"] = aviso
            conteudo["mensagem_desconto"] = (
                "A data ativa o desconto da oportunidade única: avise o cliente NESTA resposta, "
                "com o texto_pronto de desconto_oportunidade, antes da ficha de confirmação, sem "
                "dizer de quanto é o desconto. Avise uma vez só."
            )
    return _Saida(conteudo, replace(estado, ficha=ficha), passo)


_DEF_REGISTRAR_COMPRA = DefinicaoFerramenta(
    nome="registrar_compra",
    descricao=(
        "Registra na ficha a data prevista da compra e a forma de pagamento. Pode ser chamada "
        "aos poucos; use null no que o cliente ainda não disse (o sistema não grava o que ele não "
        "falou e devolve em nao_registrado). data_prevista em AAAA-MM-DD (não pode "
        "ser no passado). tipo_pagamento: pix, debito, credito ou entrada_mais_credito. "
        "Parcelas respeitam o máximo da loja; devolve erro amigável se algo for inválido."
    ),
    esquema_json=_objeto(
        {
            "data_prevista": _txt("Quando pretende comprar, AAAA-MM-DD; null se não informada."),
            # Enum anulavel vai em anyOf: a API recusa `enum` com `type` em lista.
            "tipo_pagamento": {
                "anyOf": [{"type": "string", "enum": _TIPOS_PAGAMENTO}, {"type": "null"}],
                "description": "Forma de pagamento; null se não informada.",
            },
            "parcelas": {
                "type": ["integer", "null"],
                "description": "Número de parcelas no cartão; null se não se aplica.",
            },
            "bandeira": _txt("Bandeira do cartão (Mastercard, Visa, Elo...); null se não dita."),
            "entrada": _txt("Valor da entrada em reais, ex.: '1000'; null se não houver."),
        }
    ),
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_COMPRA, _registrar_compra),
]
