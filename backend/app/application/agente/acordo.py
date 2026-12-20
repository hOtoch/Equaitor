"""Fechamento do acordo: o snapshot gravado no estado e o que a IA repassa ao cliente.

Tudo aqui e deterministico: os valores vem da `ultima_proposta` (calculada pelo dominio), a
forma de pagamento vem da ficha e endereco, horarios e chave Pix vem da config da loja. A IA so
repassa o que `conteudo_para_ia` devolve; nunca inventa nada disso.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, date, datetime
from typing import Any

from app.application.agente.estado import EstadoAtendimento, descrever_troca
from app.application.config.modelos import PagamentoLoja, PerfilLoja
from app.domain.cores import cor_ao_cliente
from app.domain.ficha import TipoPagamento
from app.domain.horario_loja import texto_do_horario
from app.domain.valores import Dinheiro

MOTIVO_ACORDO_FECHADO = "acordo_fechado"

_PIX_NA_LOJA = (
    "Os dados do Pix são passados pelo vendedor na loja: avise o cliente disso. "
    "Nunca tente inventar chave nem favorecido."
)
_SEM_ENDERECO = (
    "A loja não cadastrou o endereço: avise que o vendedor passa o endereço em seguida. "
    "Nunca tente inventar."
)


def formatar_horarios(horarios: Mapping[str, str]) -> str:
    """`seg: 09:00-18:00; sab: 09:00-14:00` (vazio se a loja nao informou)."""
    return "; ".join(f"{dia}: {faixa}" for dia, faixa in horarios.items())


def paga_via_pix(tipo: TipoPagamento) -> bool:
    """Pix, ou entrada de entrada + cartao (a entrada e paga na loja/Pix)."""
    return tipo in (TipoPagamento.PIX, TipoPagamento.ENTRADA_MAIS_CREDITO)


def _chave_pix(tipo: TipoPagamento, pagamento: PagamentoLoja) -> dict[str, str] | None:
    chave = pagamento.chave_pix
    if chave is None or not paga_via_pix(tipo) or not pagamento.formas.pix:
        return None
    return {"tipo": chave.tipo.value, "chave": chave.chave, "favorecido": chave.favorecido}


def montar_acordo(
    estado: EstadoAtendimento,
    proposta: Mapping[str, Any],
    *,
    perfil: PerfilLoja | None,
    pagamento: PagamentoLoja,
    fechado_em: datetime,
) -> dict[str, Any]:
    """Snapshot do acordo (so tipos JSON). Precisa da ficha completa e da proposta vigente."""
    ficha = estado.ficha
    p = ficha.pagamento
    assert p.tipo is not None, "ficha completa tem forma de pagamento"
    data = ficha.data_prevista_compra
    desconto = proposta.get("desconto") or {}
    troca = dict(proposta.get("troca") or {})
    troca["aparelho_usado"] = descrever_troca(estado) if ficha.tem_troca else None
    return {
        "fechado_em": fechado_em.astimezone(UTC).isoformat(),
        "aparelho": dict(proposta.get("aparelho") or {}),
        "preco_aparelho": proposta.get("preco_aparelho"),
        "troca": troca,
        "desconto": {k: desconto.get(k) for k in ("negociado", "oportunidade_unica", "total")},
        "desconto_liberado": str(estado.desconto.liberado),
        "forma_escolhida": dict(proposta.get("forma_escolhida") or {}),
        "pagamento": {
            "tipo": p.tipo.value,
            "parcelas": p.parcelas,
            "bandeira": None if p.bandeira is None else p.bandeira.value,
            "entrada": None if p.entrada is None else str(p.entrada),
        },
        "data_prevista": None if data is None else data.isoformat(),
        "retirada": None if estado.retirada is None else dict(estado.retirada),
        "informado": {
            "endereco": perfil.endereco if perfil else None,
            "horarios": formatar_horarios(perfil.horarios) if perfil else None,
            "chave_pix": _chave_pix(p.tipo, pagamento),
        },
    }


def mesmo_acordo(a: Mapping[str, Any] | None, b: Mapping[str, Any]) -> bool:
    """Igual ignorando a hora do fechamento (chamar de novo nao muda nada)."""
    if a is None:
        return False
    return {k: v for k, v in a.items() if k != "fechado_em"} == {
        k: v for k, v in b.items() if k != "fechado_em"
    }


def _data_br(iso: str | None) -> str | None:
    return None if iso is None else date.fromisoformat(iso).strftime("%d/%m/%Y")


def _hora(h: str, m: str) -> str:
    return f"{int(h)}h" if m == "00" else f"{int(h)}h{m}"


def horarios_legiveis(horarios: str | None) -> str | None:
    """`seg: 09:00-18:00; ...; sab: 09:00-14:00` -> `Segunda a sexta, das 9h às 18h; sábado, ...`.

    Delega a `texto_do_horario` (a regra vive no dominio). O que nao estiver no formato padrao
    sai como a loja escreveu. Mensagem ao cliente nao leva ponto e virgula (a limpeza de saida o
    troca por ponto): cada trecho vira uma frase curta.
    """
    if not horarios or not horarios.strip():
        return None
    mapa: dict[str, str] = {}
    for item in horarios.split(";"):
        dia, sep, faixa = item.partition(":")
        if sep:
            mapa[dia.strip()] = faixa.strip()
    trechos = [t.strip() for t in texto_do_horario(mapa).split(";") if t.strip()]
    return ". ".join(t[:1].upper() + t[1:] for t in trechos) or None


_NOMES_DIA = ("segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo")
_PERIODO_TEXTO = {"manha": "de manhã", "tarde": "à tarde", "noite": "à noite"}
A_COMBINAR = "dia e horário a combinar com o vendedor"
AVISO_TAXA_E_HORARIO = "A taxa de entrega e o horário exato são confirmados pelo vendedor."


def entrega_por_motoboy(retirada: Mapping[str, Any] | None) -> bool:
    return retirada is not None and retirada.get("modo") == "motoboy"


def quando_da_retirada(retirada: Mapping[str, Any]) -> str:
    """`sábado, 29/11, às 10h`, `sábado, 29/11, à tarde` ou o aviso de dia a combinar."""
    if retirada.get("a_combinar") or not retirada.get("data"):
        return A_COMBINAR
    dia = date.fromisoformat(retirada["data"])
    texto = f"{_NOMES_DIA[dia.weekday()]}, {dia:%d/%m}"
    if retirada.get("hora"):
        h, m = str(retirada["hora"]).split(":")
        texto += f", às {_hora(h, m)}"
    elif retirada.get("periodo"):
        texto += f", {_PERIODO_TEXTO[retirada['periodo']]}"
        if not entrega_por_motoboy(retirada):
            texto += " (horário a combinar com o vendedor)"
    if retirada.get("horario_a_confirmar"):
        texto += " (o vendedor confirma o horário)"
    return texto


def resumo_retirada(retirada: Mapping[str, Any] | None) -> str | None:
    """Uma frase para o vendedor e o painel: quando e onde o cliente recebe o aparelho."""
    if not retirada:
        return None
    quando = quando_da_retirada(retirada)
    if entrega_por_motoboy(retirada):
        return f"Entrega por motoboy: {quando}, em {retirada.get('endereco')}"
    return f"Retirada na loja: {quando}"


def _linha_retirada(retirada: Mapping[str, Any]) -> str:
    quando = quando_da_retirada(retirada)
    if not entrega_por_motoboy(retirada):
        return f"📅 Retirada: {quando}"
    endereco = retirada.get("endereco")
    return f"🛵 Entrega por motoboy: {quando}, em {endereco}\n{AVISO_TAXA_E_HORARIO}"


def _bandeira(acordo: Mapping[str, Any]) -> str:
    bandeira = (acordo.get("pagamento") or {}).get("bandeira")
    return f" {str(bandeira).title()}" if bandeira else ""


def _valor_na_forma(acordo: Mapping[str, Any], tipo: TipoPagamento) -> str:
    """Sem bandeira (nunca e perguntada) o cartao sai pela maior taxa: o valor vai como "ate"."""
    forma = acordo["forma_escolhida"]
    bandeira = _bandeira(acordo)
    ate = "" if bandeira else "até "
    if tipo is TipoPagamento.PIX:
        return f"{forma['valor_a_vista']} à vista no Pix"
    if tipo is TipoPagamento.DEBITO:
        return f"{ate}{forma['total_pago']} no débito{bandeira}"
    parcelado = f"{forma['parcelas']}x de {ate}{forma['valor_parcela']} no cartão{bandeira}"
    if tipo is TipoPagamento.ENTRADA_MAIS_CREDITO:
        parcelado = f"entrada de {forma['entrada']} + {parcelado}"
    return f"{parcelado} (total {ate}{forma['total_pago']})"


def _condicao_ao_cliente(condicao: object) -> str:
    """Como o texto do cliente chama a condicao: o dado `novo` vira "lacrado" (spec 065); o
    seminovo segue seminovo. So a palavra muda; o valor gravado no acordo continua `novo`."""
    return "lacrado" if str(condicao) == "novo" else str(condicao)


def _aparelho(acordo: Mapping[str, Any]) -> str:
    ap = acordo["aparelho"]
    texto = f"{ap['modelo']} {_condicao_ao_cliente(ap['condicao'])} de {ap['capacidade']}"
    return f"{texto}, cor {cor_ao_cliente(str(ap['cor']))}" if ap.get("cor") else texto


def destacar(texto: str) -> str:
    """Negrito do WhatsApp (`*texto*`): o painel e o chat publico renderizam o mesmo marcador."""
    return f"*{texto}*"


def _desconto_do_acordo(acordo: Mapping[str, Any]) -> str | None:
    """O desconto total do acordo (a mesma linha "Desconto:" da ficha), None se nao houve."""
    total = (acordo.get("desconto") or {}).get("total")
    if isinstance(total, str) and total != str(Dinheiro.zero()):
        return total
    return None


def _valores(
    acordo: Mapping[str, Any],
    tipo: TipoPagamento,
    desconto: str | None = None,
    *,
    destaque: bool = False,
) -> str:
    """O usado na troca, o desconto e o valor final (ja com a troca descontada): com o valor
    visivel, "Seu X entra na troca por R$ ..." e "Fica ..."; sem ele, uma linha so, "Com o seu X
    na troca, fica ...".

    `destaque` poe o valor final em negrito (um destaque por mensagem, como manda o metodo).
    Acordo sem `mostrar_valor` (gravado antes da spec 028) mostra o valor, como sempre foi.
    """
    troca = acordo.get("troca") or {}
    usado = troca.get("aparelho_usado")
    valor = _valor_na_forma(acordo, tipo)
    if destaque:
        valor = destacar(valor)
    linha_desconto = [] if desconto is None else [f"Desconto: {desconto}"]
    if troca.get("status") == "avaliada":
        # avaliacao local do dono (2026-12-19): sem "ja descontada" repetido nem cara de formulario
        if troca.get("mostrar_valor", True):
            return "\n".join(
                [
                    f"Seu {usado} entra na troca por {troca['valor']}",
                    *linha_desconto,
                    f"Fica {valor}",
                ]
            )
        return "\n".join([*linha_desconto, f"Com o seu {usado} na troca, fica {valor}"])
    if troca.get("status") == "avaliacao_na_loja":
        return "\n".join(
            [
                f"Seu {usado} será avaliado na loja. O valor abaixo não inclui a troca.",
                *linha_desconto,
                f"Valor final: {valor}",
            ]
        )
    return "\n".join([*linha_desconto, f"Valor final: {valor}"])


OBSERVACAO_PRE_AVALIACAO = (
    "Obs.: esta é uma pré-avaliação. O valor final é confirmado na loja com o aparelho em mãos."
)


_SENHOR = ("o senhor", "senhor", "sr", "sr.")
_SENHORA = ("a senhora", "senhora", "sra", "sra.")


def _a_quem(tratamento: str | None) -> str:
    """Como a frase chama o cliente: "você", ou "o senhor"/"a senhora" quando ele pediu
    (o modelo grava "Senhor", "Sr." ou "o senhor"; tratamento por nome, como "Sr. Ricardo",
    nao muda a frase)."""
    chave = (tratamento or "").strip().lower()
    if chave in _SENHOR:
        return "o senhor"
    if chave in _SENHORA:
        return "a senhora"
    return "você"


def _seu_pedido(tratamento: str | None) -> str:
    """ "seu pedido", ou "o pedido do senhor"/"o pedido da senhora"."""
    quem = _a_quem(tratamento)
    if quem == "você":
        return "seu pedido"
    return "o pedido do senhor" if quem == "o senhor" else "o pedido da senhora"


def mensagem_fechamento(
    acordo: Mapping[str, Any], tipo: TipoPagamento, tratamento: str | None = None
) -> str:
    """A mensagem que vai ao cliente quando o acordo fecha: valor, Pix, endereco e horarios.

    Montada pelo codigo (nada de valor ou dado da loja escrito pelo modelo), em paragrafos e com
    poucos emojis. So usa o que esta no acordo; o que a loja nao cadastrou vira aviso. A
    observacao de pre-avaliacao fecha a mensagem.
    """
    informado = acordo["informado"]
    paragrafos = [
        f"Fechado! 🎉 Resumo do seu pedido: {_aparelho(acordo)}.",
        _valores(acordo, tipo, _desconto_do_acordo(acordo)),
    ]

    if paga_via_pix(tipo):
        chave = informado["chave_pix"]
        if chave is None:
            paragrafos.append("O vendedor passa os dados do Pix na loja.")
        else:
            alvo = "a entrada " if tipo is TipoPagamento.ENTRADA_MAIS_CREDITO else ""
            paragrafos.append(
                f"Para pagar {alvo}no Pix:\nChave: {chave['chave']}\n"
                f"Favorecido: {chave['favorecido']}"
            )

    retirada = acordo.get("retirada")
    motoboy = entrega_por_motoboy(retirada)
    if retirada:
        paragrafos.append(_linha_retirada(retirada))
    if not motoboy:  # na entrega por motoboy o cliente nao vai a loja
        loja: list[str] = []
        if informado["endereco"]:
            loja.append(f"📍 {informado['endereco']}")
        else:
            loja.append("O vendedor te passa o endereço da loja em seguida.")
        horarios = horarios_legiveis(informado["horarios"])
        if horarios:
            loja.append(f"🕘 {horarios}")
        paragrafos.append("\n".join(loja))

    na_loja = "" if motoboy else " na loja"
    paragrafos.append(
        "Obrigado pela preferência! Um vendedor vai continuar o atendimento com "
        f"{_a_quem(tratamento)}{na_loja}."
    )
    paragrafos.append(OBSERVACAO_PRE_AVALIACAO)
    return "\n\n".join(paragrafos)


def ficha_confirmacao(
    estado: EstadoAtendimento,
    proposta: Mapping[str, Any],
    *,
    desconto_conseguido: str | None = None,
) -> str:
    """A ficha que o cliente confere ANTES de fechar: aparelho, troca, desconto, valor final.

    Montada pelo codigo, no mesmo estilo de `mensagem_fechamento`: so a forma de pagamento
    escolhida (nunca as alternativas) e nenhum valor fora da proposta. `desconto_conseguido`
    marca que o desconto saiu agora (primeiro degrau pedido antes da ficha, ou um pedido na
    negociacao); a frase diz o TOTAL acumulado da proposta, o mesmo da linha "Desconto:", nunca o
    degrau (50 e depois 100 viram "R$ 100,00").
    """
    ficha = estado.ficha
    tipo = ficha.pagamento.tipo
    assert tipo is not None, "ficha completa tem forma de pagamento"
    troca = dict(proposta.get("troca") or {})
    troca["aparelho_usado"] = descrever_troca(estado) if ficha.tem_troca else None
    visao = {
        "aparelho": proposta.get("aparelho") or {},
        "forma_escolhida": proposta.get("forma_escolhida") or {},
        "troca": troca,
        "pagamento": {
            "bandeira": None if ficha.pagamento.bandeira is None else ficha.pagamento.bandeira.value
        },
    }
    desconto = (proposta.get("desconto") or {}).get("total")
    tem_desconto = isinstance(desconto, str) and desconto != str(Dinheiro.zero())
    paragrafos = [f"Confere {_seu_pedido(estado.tratamento)}:"]
    if desconto_conseguido is not None:
        total = desconto if tem_desconto else desconto_conseguido
        paragrafos.append(f"Consegui um desconto de {total} para {_a_quem(estado.tratamento)}.")
    paragrafos.append(f"{_aparelho(visao)}.")
    paragrafos.append(_valores(visao, tipo, desconto if tem_desconto else None, destaque=True))
    data = ficha.data_prevista_compra
    if data is not None:
        paragrafos.append(f"Data prevista da compra: {data.strftime('%d/%m/%Y')}")
    garantia = proposta.get("garantia")
    if isinstance(garantia, str) and garantia:
        paragrafos.append(f"Garantia da loja: {garantia}")
    paragrafos.append(OBSERVACAO_PRE_AVALIACAO)
    paragrafos.append(f"Está tudo certo para eu confirmar {_seu_pedido(estado.tratamento)}?")
    return "\n\n".join(paragrafos)


def conteudo_para_ia(
    acordo: Mapping[str, Any], tipo: TipoPagamento, tratamento: str | None = None
) -> dict[str, Any]:
    """O retorno da ferramenta: os dados do acordo e a mensagem pronta que o sistema envia."""
    informado = acordo["informado"]
    chave = informado["chave_pix"]
    retirada = acordo.get("retirada")
    motoboy = entrega_por_motoboy(retirada)
    envio = "os dados da entrega" if motoboy else "o endereço e os horários da loja"
    conteudo: dict[str, Any] = {
        "status": "ok",
        "acordo_fechado": True,
        "aparelho": acordo["aparelho"],
        "forma_escolhida": acordo["forma_escolhida"],
        "data_prevista": _data_br(acordo["data_prevista"]),
        "endereco": None if motoboy else informado["endereco"],
        "horarios": None if motoboy else informado["horarios"],
    }
    resumo = resumo_retirada(retirada)
    if resumo is not None:
        conteudo["retirada"] = resumo
    if informado["endereco"] is None and not motoboy:
        conteudo["instrucao_endereco"] = _SEM_ENDERECO
    if paga_via_pix(tipo):
        if chave is not None:
            conteudo["pix"] = chave
            alvo = "da entrada" if tipo is TipoPagamento.ENTRADA_MAIS_CREDITO else "do pagamento"
            envio += f", mais a chave Pix e o favorecido {alvo}"
        else:
            conteudo["instrucao_pix"] = _PIX_NA_LOJA
    conteudo["mensagem_ao_cliente"] = mensagem_fechamento(acordo, tipo, tratamento)
    conteudo["mensagem"] = (
        f"Acordo fechado. O sistema envia ao cliente a mensagem_ao_cliente ({envio}, o valor "
        "final e o agradecimento) como a resposta deste turno: não reescreva esses dados. Agora "
        f"chame chamar_vendedor com motivo '{MOTIVO_ACORDO_FECHADO}'."
    )
    return conteudo
