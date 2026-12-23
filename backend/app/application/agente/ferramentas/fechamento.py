"""Ferramentas `confirmar_pedido`, `fechar_acordo` e `chamar_vendedor`."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import Any

from app.application.agente.aceite import parece_aceite
from app.application.agente.acordo import (
    MOTIVO_ACORDO_FECHADO,
    conteudo_para_ia,
    entrega_por_motoboy,
    mesmo_acordo,
    montar_acordo,
)
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento, visita_marcada
from app.application.agente.proposta import mesma_proposta, montar_proposta
from app.application.config.modelos import PerfilLoja
from app.application.llm import DefinicaoFerramenta
from app.domain.ficha import pendencias
from app.domain.memoria import trecho_na_fala
from app.domain.pedido_atendente import pede_atendente
from app.domain.proximo_passo import Candidato, MotivoSemPergunta, Passo, candidato_da_ficha
from app.domain.transferencia import (
    MOTIVOS_DA_IA,
    DestinoForaDeCelular,
    MotivoTransferencia,
    TipoForaDeCelular,
    com_pedido,
    destino_fora_de_celular,
    fala_de_pos_venda,
    motivo_valido,
    pedido_ja_avisado,
    trecho_do_pedido,
)

from ._comum import (
    _TEXTOS_PENDENCIA,
    Ferramenta,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _txt,
)
from .compra import _exigir_forma_aceita
from .negociacao import candidato_handoff
from .retirada import passo_do_horario_da_retirada


def _passo_da_entrega(
    ctx: ContextoFerramentas, estado: EstadoAtendimento, perfil: PerfilLoja | None, origem: str
) -> Candidato:
    """O passo para combinar a retirada ou a entrega. Loja com motoboy: o cliente escolhe a forma
    (`ENTREGA`); sem motoboy so ha retirada, entao falta o horario dela (`HORARIO_RETIRADA`)."""
    if perfil is not None and perfil.entrega_motoboy:
        return Candidato(
            Passo.ENTREGA, origem, {"opcoes": "retirada na loja ou entrega por motoboy"}
        )
    return passo_do_horario_da_retirada(ctx, perfil, estado.ficha.data_prevista_compra, origem)


def _ficha_correta(origem: str) -> Candidato:
    return Candidato(Passo.FICHA_CORRETA, origem)


async def _apos_confirmar(ctx: ContextoFerramentas, estado: EstadoAtendimento) -> _Saida:
    """Pedido confirmado: o proximo passo e combinar a retirada ou a entrega da loja."""
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    motoboy = perfil is not None and perfil.entrega_motoboy
    opcoes = ["retirada na loja"] + (["entrega por motoboy"] if motoboy else [])
    depois = (
        "Escolhida a forma (retirada na loja ou motoboy), falta combinar o dia e o período (ou o "
        "horário). "
        if motoboy
        else "Só há retirada na loja. "
    )
    conteudo: dict[str, Any] = {
        "status": "ok",
        "pedido_confirmado": True,
        "opcoes_entrega": opcoes,
        "mensagem": (
            f"O cliente aceitou o pedido. Falta combinar como ele recebe o aparelho. {depois}"
            "Registre com agendar_retirada; só então chame fechar_acordo e depois "
            f"chamar_vendedor com motivo '{MOTIVO_ACORDO_FECHADO}' (só avisa o vendedor: a "
            "conversa segue com você)."
        ),
    }
    if motoboy and perfil is not None and perfil.entrega_observacao:
        conteudo["observacao_da_loja"] = perfil.entrega_observacao
    return _Saida(conteudo, estado, _passo_da_entrega(ctx, estado, perfil, "confirmar_pedido"))


async def _confirmar_pedido(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O cliente aceitou a ficha? So vale com a ficha mostrada numa rodada ANTERIOR, a proposta
    atual igual a confirmada e uma fala de aceite (que nao seja pergunta nem pedido)."""
    if estado.ficha_desatualizada:
        raise ErroFerramenta(
            "A ficha que o cliente viu está desatualizada: o valor mudou depois dela. O 'sim' "
            "dele à oferta do valor novo ainda não confirma o pedido. Chame calcular_proposta: o "
            "sistema envia a ficha final, e o pedido só se confirma depois do 'sim' dele a essa "
            "ficha, numa mensagem seguinte."
        )
    conf = estado.confirmacao
    if conf is None or pendencias(estado.ficha):
        raise ErroFerramenta(
            "A ficha de confirmação ainda não foi mostrada ao cliente: o 'sim' dele à oferta do "
            "valor não confirma o pedido. Chame calcular_proposta: com o aceite o sistema envia a "
            "ficha, e o pedido só se confirma depois do 'sim' dele a ela, numa mensagem seguinte."
        )
    if estado.pedido_confirmado:
        return await _apos_confirmar(ctx, estado)
    if conf.get("rodada") == ctx.rodada:
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou: a ficha foi mostrada agora, nesta mesma rodada. "
            "Aguarde a resposta dele.",
            passo=_ficha_correta("confirmar_pedido"),
        )
    if not mesma_proposta(await montar_proposta(ctx, estado), conf.get("proposta")):
        raise ErroFerramenta(
            "A ficha mudou desde a que o cliente viu. Chame calcular_proposta: o sistema refaz a "
            "oferta do valor e, depois do aceite, envia a ficha nova."
        )
    if ctx.fala_do_cliente is not None and not parece_aceite(ctx.fala_do_cliente):
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou: a fala dele não é um aceite (é pergunta, pedido de "
            "desconto ou mudança). Responda o que ele disse.",
            passo=_ficha_correta("confirmar_pedido"),
        )
    novo = replace(estado, pedido_confirmado=True)
    return await _apos_confirmar(ctx, novo)


async def _fechar_acordo(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O codigo decide se da para fechar: proposta apresentada e vigente, ficha completa, forma
    aceita pela loja e pedido confirmado pelo cliente. Grava o acordo e devolve endereco, horarios
    e (no Pix) a chave da loja."""
    if not estado.proposta_apresentada or estado.ultima_proposta is None:
        raise ErroFerramenta(
            "Ainda não há proposta apresentada ao cliente. Chame calcular_proposta: vem a oferta "
            "do valor e, depois do aceite, a ficha; o acordo só fecha depois que ele confirmar."
        )
    faltas = pendencias(estado.ficha)
    if faltas:
        raise ErroFerramenta(
            "A ficha está incompleta, não dá para fechar o acordo. Falta: "
            + ", ".join(_TEXTOS_PENDENCIA[p][0] for p in faltas)
            + ".",
            faltam=[_TEXTOS_PENDENCIA[p][0] for p in faltas],
            passo=candidato_da_ficha(estado.ficha, "fechar_acordo"),
        )
    tipo = estado.ficha.pagamento.tipo
    assert tipo is not None  # sem pendencias, a forma de pagamento esta na ficha
    await _exigir_forma_aceita(tipo, ctx)
    if not mesma_proposta(await montar_proposta(ctx, estado), estado.ultima_proposta):
        raise ErroFerramenta(
            "A proposta mudou desde a última que o cliente viu (a ficha ou o estoque mudou). "
            "Chame calcular_proposta: vem a oferta nova e, depois do aceite, a ficha; o acordo só "
            "fecha depois que ele confirmar."
        )
    if not estado.pedido_confirmado:
        raise RecusaDeNegocio(
            "O cliente ainda não confirmou a ficha do pedido. O aceite da oferta não basta: "
            "chame calcular_proposta para a ficha e, só depois do 'sim' dele a ela numa mensagem "
            "seguinte, chame confirmar_pedido e então fechar_acordo.",
            passo=_ficha_correta("fechar_acordo"),
        )
    perfil = await ctx.config.obter_perfil(ctx.loja_id)
    if estado.retirada is None:
        raise ErroFerramenta(
            "Falta combinar a retirada ou a entrega: chame agendar_retirada (com o dia e o "
            "horário que o cliente escolher) antes de fechar o acordo.",
            passo=_passo_da_entrega(ctx, estado, perfil, "fechar_acordo"),
        )
    if entrega_por_motoboy(estado.retirada) and not (perfil and perfil.entrega_motoboy):
        raise ErroFerramenta(
            "A loja não faz mais entrega por motoboy: avise o cliente que só há retirada na "
            "loja e chame agendar_retirada com modo 'loja'."
        )
    acordo = montar_acordo(
        estado,
        estado.ultima_proposta,
        perfil=perfil,
        pagamento=await ctx.config.obter_pagamento(ctx.loja_id),
        fechado_em=ctx.agora(),
    )
    if estado.acordo is not None and mesmo_acordo(estado.acordo, acordo):
        acordo["fechado_em"] = estado.acordo["fechado_em"]  # idempotente: nada mudou
    return _Saida(
        conteudo_para_ia(acordo, tipo, estado.tratamento),
        replace(estado, acordo=acordo),
        Candidato(Passo.NENHUM, "fechar_acordo", motivo=MotivoSemPergunta.DOCUMENTO),
    )


_ACORDO_AVISADO: dict[str, Any] = {
    "status": "ok",
    "mensagem": (
        "Ok, o vendedor foi avisado do acordo. A conversa segue com você: continue respondendo "
        "as dúvidas do cliente (endereço, horário, forma de pagamento) e não diga que um "
        "vendedor vai assumir."
    ),
}
_VENDEDOR_JA_AVISADO: dict[str, Any] = {
    "status": "ok",
    "mensagem": (
        "O vendedor já foi avisado de que o cliente quer falar com uma pessoa. Diga isso ao "
        "cliente e siga ajudando com o que ele perguntar."
    ),
}
_MOTIVOS_TEXTO = ", ".join(m.value for m in MOTIVOS_DA_IA)


def _recusar(mensagem: str) -> RecusaDeNegocio:
    return RecusaDeNegocio(
        f"{mensagem} Não transfira: responda o que o cliente perguntou e siga a conversa.",
    )


def _fala_confere(ctx: ContextoFerramentas, confere: Callable[[str], bool]) -> bool:
    """A fala do turno tem a evidencia? Sem a fala (ferramenta fora de uma conversa), vale."""
    return ctx.fala_do_cliente is None or confere(ctx.fala_do_cliente)


def _exigir_evidencia(
    motivo: MotivoTransferencia, estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> None:
    """O codigo confere o que o modelo alega: so transfere com a evidencia do motivo."""
    if motivo is MotivoTransferencia.ACORDO_FECHADO and estado.acordo is None:
        raise ErroFerramenta(
            "Ainda não há acordo fechado: o motivo 'acordo_fechado' só vale depois de "
            "fechar_acordo, que exige o 'sim' do cliente à ficha do pedido. Siga o fluxo: "
            "calcular_proposta, ficha, confirmação do cliente, confirmar_pedido e fechar_acordo."
        )
    if motivo is MotivoTransferencia.PEDIDO_DO_CLIENTE and not _fala_confere(ctx, pede_atendente):
        raise _recusar("O cliente não pediu para falar com uma pessoa nesta mensagem.")
    if motivo is MotivoTransferencia.POS_VENDA and not _fala_confere(ctx, fala_de_pos_venda):
        raise _recusar(
            "A mensagem do cliente não é sobre uma compra já feita (defeito ou reclamação)."
        )
    if motivo is MotivoTransferencia.AVALIACAO_NA_LOJA and not estado.ficha.usado.avaliacao_na_loja:
        raise _recusar("O aparelho do cliente não está marcado para avaliação na loja.")


_TIPOS_FORA = ", ".join(t.value for t in TipoForaDeCelular)
_SEGUE_COM_VOCE = "conversa_segue_com_voce"
"""Chave do resultado que so avisou o atendente: a rodada segue com o objetivo da venda."""


def _exigir_pedido_fora(entrada: dict[str, Any]) -> str:
    """O trecho do pedido fora de celular, depois de conferir o tipo."""
    if entrada.get("tipo") not in {t.value for t in TipoForaDeCelular}:
        raise ErroFerramenta(
            f"Em '{MotivoTransferencia.FORA_DE_CELULAR.value}' informe 'tipo', um destes: "
            f"{_TIPOS_FORA}. Celular de qualquer marca, troca e brinde não entram."
        )
    return _texto_obrigatorio(entrada, "trecho")


def _exigir_trecho(trecho: str, estado: EstadoAtendimento, ctx: ContextoFerramentas) -> None:
    """O cliente escreveu o trecho neste turno ou antes de dizer o nome?"""
    antes = estado.pedido_antes_do_nome or ""
    if trecho_na_fala(trecho, antes) or _fala_confere(ctx, lambda f: trecho_na_fala(trecho, f)):
        return
    raise RecusaDeNegocio(
        "O trecho não está no que o cliente escreveu. Se ele pediu mesmo, chame de novo copiando "
        "as palavras dele em 'trecho'. Se não pediu, não transfira e siga a conversa."
    )


def _compra_em_andamento(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> bool:
    """Ha um celular sendo comprado: ele tambem quer um nesta mensagem, ou ja havia modelo ou
    aparelho na ficha, visita marcada ou acordo. O modelo que entrou na ficha neste turno nao
    conta: em "quanto custa trocar a tela do iphone 16?" ele e o do conserto."""
    interesse = ctx.interesse_antes or estado.ficha.interesse
    return (
        entrada.get("quer_celular") is True
        or interesse.modelo is not None
        or interesse.sku_estoque_confirmado is not None
        or visita_marcada(estado)
        or estado.acordo is not None
    )


def _com_o_pendente(estado: EstadoAtendimento, trecho: str) -> EstadoAtendimento:
    return replace(estado, aviso_fora_de_celular=com_pedido(estado.aviso_fora_de_celular, trecho))


def _fora_de_celular(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """Spec 080: o codigo confere o trecho e decide entre transferir e so avisar o atendente (o
    aviso sai ao fim da rodada, por `aviso_fora_de_celular`)."""
    trecho = _exigir_pedido_fora(entrada)
    em_compra = _compra_em_andamento(entrada, estado, ctx)
    destino = destino_fora_de_celular(compra_em_andamento=em_compra, ia_retornou=estado.ia_retornou)
    so_avisa = destino is DestinoForaDeCelular.SO_AVISAR
    if so_avisa and pedido_ja_avisado(trecho, estado.pedidos_fora_de_celular):
        return _Saida(
            {
                "status": "ok",
                _SEGUE_COM_VOCE: True,
                "mensagem": (
                    "O atendente já foi avisado deste pedido. Lembre o cliente disso e siga o "
                    "objetivo do turno."
                ),
            },
            estado,
        )
    _exigir_trecho(trecho, estado, ctx)
    trecho = trecho_do_pedido(trecho)
    if not em_compra and ctx.interesse_antes is not None:
        # o modelo citado no pedido nao e o aparelho desejado: sai da ficha e do resumo
        estado = replace(estado, ficha=replace(estado.ficha, interesse=ctx.interesse_antes))
    novo = _com_o_pendente(estado, trecho)
    if so_avisa:
        return _Saida(
            {
                "status": "ok",
                _SEGUE_COM_VOCE: True,
                "mensagem": (
                    "O atendente será avisado e a conversa segue com você. Diga numa frase que um "
                    "atendente vai responder sobre isso (sem dizer se a loja tem nem o preço) e "
                    "siga o objetivo do turno. Se o cliente voltar a este assunto, lembre que o "
                    "atendente já foi avisado e não chame de novo."
                ),
            },
            replace(novo, pedidos_fora_de_celular=com_pedido(novo.pedidos_fora_de_celular, trecho)),
        )
    return _Saida(
        {
            "status": "ok",
            "mensagem": (
                "Atendente acionado. Avise o cliente que um atendente vai continuar o atendimento "
                "em instantes e responder sobre isso. Não diga se a loja tem nem o preço."
            ),
        },
        replace(
            novo,
            handoff_solicitado=True,
            motivo_handoff=MotivoTransferencia.FORA_DE_CELULAR.value,
            devolvida_a_ia=False,
        ),
        candidato_handoff("chamar_vendedor"),
    )


async def _chamar_vendedor(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    texto = _texto_obrigatorio(entrada, "motivo")
    motivo = motivo_valido(texto)
    if estado.handoff_solicitado:
        if motivo is MotivoTransferencia.FORA_DE_CELULAR:
            # a conversa ja vai ao vendedor: o pedido entra no resumo da transferencia
            trecho = _exigir_pedido_fora(entrada)
            _exigir_trecho(trecho, estado, ctx)
            estado = _com_o_pendente(estado, trecho)
        return _Saida(
            {"status": "ok", "mensagem": "O vendedor já foi acionado e vai continuar a conversa."},
            estado,
            candidato_handoff("chamar_vendedor"),
        )
    if motivo is None:
        raise _recusar(
            f"Motivo inválido. Use só um destes: {_MOTIVOS_TEXTO}. Assunto fora do escopo, "
            "brinde, garantia, entrega, celular de outra marca ou um palavrão não são motivo "
            "para transferir."
        )
    if motivo is MotivoTransferencia.FORA_DE_CELULAR:
        return _fora_de_celular(entrada, estado, ctx)
    _exigir_evidencia(motivo, estado, ctx)
    if motivo is MotivoTransferencia.ACORDO_FECHADO:
        # o aviso ao vendedor sai ao fim da rodada (`acordo_avisado`), sem tirar a conversa da IA
        return _Saida(
            dict(_ACORDO_AVISADO),
            estado,
            Candidato(Passo.NENHUM, "chamar_vendedor", motivo=MotivoSemPergunta.ACORDO),
        )
    if motivo is MotivoTransferencia.PEDIDO_DO_CLIENTE and estado.ia_retornou:
        # a IA voltou sozinha depois de esperar: o pedido de novo so avisa o vendedor
        return _Saida(
            dict(_VENDEDOR_JA_AVISADO),
            replace(estado, reavisar_vendedor=True),
            candidato_handoff("chamar_vendedor"),
        )
    novo = replace(
        estado, handoff_solicitado=True, motivo_handoff=motivo.value, devolvida_a_ia=False
    )
    return _Saida(
        {
            "status": "ok",
            "mensagem": (
                "Vendedor acionado. Avise o cliente que um vendedor da loja vai "
                "continuar o atendimento em instantes."
            ),
        },
        novo,
        candidato_handoff("chamar_vendedor"),
    )


_DEF_CONFIRMAR_PEDIDO = DefinicaoFerramenta(
    nome="confirmar_pedido",
    descricao=(
        "Registra que o cliente CONFIRMOU a ficha do pedido (calcular_proposta a devolve "
        "depois do aceite da oferta e o sistema a envia; o 'sim' à oferta não vale aqui). Só "
        "funciona numa rodada posterior à da ficha, com o "
        "'sim' do cliente (sim, pode fechar, confirmo...) e a ficha inalterada; pergunta, "
        "pedido de desconto ou mudança não contam. Depois chame fechar_acordo. Se recusar, "
        "siga a instrução do erro."
    ),
    esquema_json=_objeto({}),
)

_DEF_FECHAR_ACORDO = DefinicaoFerramenta(
    nome="fechar_acordo",
    descricao=(
        "Fecha o acordo com o cliente. Chame só depois de confirmar_pedido (o cliente disse "
        "'sim' à ficha numa mensagem seguinte). O sistema só fecha com a ficha confirmada, "
        "proposta apresentada, ficha completa e forma aceita pela loja (senão devolve o que "
        "falta). Devolve a "
        "mensagem_ao_cliente pronta (valor final, endereço, horários e, no Pix, a chave e o "
        "favorecido), que o sistema envia como a resposta do turno; depois chame "
        f"chamar_vendedor com motivo '{MOTIVO_ACORDO_FECHADO}' (só avisa o vendedor: a "
        "conversa segue com você, que continua respondendo as dúvidas do cliente com os "
        "dados do acordo). Nunca invente endereço, horário ou chave Pix. Se o "
        "cliente mudar algo depois, refaça a proposta e feche de novo."
    ),
    esquema_json=_objeto({}),
)

_DEF_CHAMAR_VENDEDOR = DefinicaoFerramenta(
    nome="chamar_vendedor",
    descricao=(
        "Aciona um vendedor humano (atendente) da loja, só com um destes motivos: "
        "'pedido_do_cliente' (ele pediu para falar com uma pessoa nesta mensagem), 'pos_venda' "
        "(defeito ou reclamação de uma compra já feita), 'avaliacao_na_loja' (o aparelho dele só "
        f"pode ser avaliado na loja), '{MOTIVO_ACORDO_FECHADO}' (depois de fechar_acordo; avisa o "
        "vendedor e a conversa segue com você) ou 'fora_de_celular' (ele pediu algo que não é "
        "celular: outro produto, como iPad, MacBook, Apple Watch, AirPods ou videogame; acessório, "
        "como capinha, película, carregador, cabo ou fone; conserto ou assistência; ou só quer "
        "vender o usado, sem querer outro aparelho). Em 'fora_de_celular' mande 'tipo' e 'trecho' "
        "(as palavras do cliente, copiadas); celular de qualquer marca, aparelho para a troca e "
        "brinde não são esse motivo. O modelo citado no pedido ('tela do iPhone 11', 'capinha pro "
        "iPhone 15') não é interesse de compra: não registre nem consulte estoque ou preço, chame "
        "direto. Se ele também quer comprar um celular, mande 'quer_celular' true. O "
        "sistema transfere ou só avisa o atendente: siga o que o resultado disser. O "
        "sistema confere a mensagem do cliente: sem a evidência do "
        "motivo, recusa. Não chame por brinde, garantia, entrega, celular de outra marca, "
        "palavrão ou assunto fora do escopo: responda você. Não chame só porque o cliente quer "
        "fechar: conduza com fechar_acordo. Ao transferir, avise o cliente que um vendedor "
        "continuará o atendimento (no motivo acordo_fechado não diga isso: a conversa segue "
        "com você)."
    ),
    esquema_json=_objeto(
        {
            "motivo": {
                "type": "string",
                "enum": [m.value for m in MOTIVOS_DA_IA],
                "description": "Motivo do acionamento (um dos valores permitidos).",
            },
            "tipo": {
                "anyOf": [
                    {"type": "string", "enum": [t.value for t in TipoForaDeCelular]},
                    {"type": "null"},
                ],
                "description": "Só em fora_de_celular: o que ele pediu; nos outros motivos, null.",
            },
            "trecho": _txt(
                "Só em fora_de_celular: o trecho que o cliente escreveu pedindo, copiado; nos "
                "outros motivos, null."
            ),
            "quer_celular": {
                "type": ["boolean", "null"],
                "description": (
                    "Só em fora_de_celular: true se na mesma mensagem ele também quer comprar um "
                    "celular ('quero um iPhone 15 e uma capinha'); senão, null."
                ),
            },
        }
    ),
    # o codigo confere motivo, tipo e trecho; fora do strict para nao estourar o limite de unioes
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_CONFIRMAR_PEDIDO, _confirmar_pedido),
    Ferramenta(_DEF_FECHAR_ACORDO, _fechar_acordo),
    Ferramenta(_DEF_CHAMAR_VENDEDOR, _chamar_vendedor),
]
