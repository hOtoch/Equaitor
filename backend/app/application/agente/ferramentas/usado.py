"""Ferramentas `registrar_usado` e `registrar_leitura_imagem`."""

from __future__ import annotations

import re
from dataclasses import replace
from typing import Any

from app.application.agente.acordo import destacar
from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta, RecusaDeNegocio
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.imagem import LeituraImagem, TipoImagem, decidir_leitura
from app.application.agente.texto_resposta import FRASE_RESERVA
from app.application.agente.troca_limite import limitar_ao_preco_de_venda
from app.application.estoque import EstoqueIndisponivel
from app.application.llm import DefinicaoFerramenta
from app.domain.estoque import ItemEstoque, filtrar
from app.domain.evidencia import (
    Assunto,
    ParteUsado,
    afirma_sem_avarias,
    afirma_troca,
    fala_cita,
    partes_citadas,
)
from app.domain.ficha import Ficha, UsadoInformado
from app.domain.pagamento import AvisoProposta, PixDinheiro, calcular_pagamento, parcela_ate
from app.domain.proximo_passo import Candidato, Passo, candidato_da_ficha
from app.domain.troca import (
    AvaliacaoNaLoja,
    CondicaoParcial,
    MotivoLoja,
    TabelaTroca,
    avaliacao_fechada,
    estimar_troca,
    maximo_sem_avarias,
    motivo_fora_da_tabela,
)
from app.domain.valores import Dinheiro, ModeloAparelho

from ._comum import (
    Ferramenta,
    _bool,
    _bool_opcional,
    _capacidade_opcional,
    _int_opcional,
    _nome_exibicao,
    _objeto,
    _Saida,
    _texto_obrigatorio,
    _texto_opcional,
    _txt,
)
from .interesse import faltas_da_ficha
from .preco import (
    _data_dita,
    _descricao,
    _faltas,
    _leve,
    _produto_confirmado,
    pode_dizer_o_valor_do_usado,
)

_MARCAS_OUTRAS = {
    "samsung": "Samsung",
    "motorola": "Motorola",
    "xiaomi": "Xiaomi",
    "lg": "LG",
    "huawei": "Huawei",
    "asus": "Asus",
    "oneplus": "OnePlus",
    "realme": "Realme",
    "oppo": "Oppo",
    "google": "Google",
}


def _modelo_usado(texto: str) -> ModeloAparelho:
    primeira, _, resto = texto.partition(" ")
    marca = _MARCAS_OUTRAS.get(primeira.lower())
    try:
        if marca is not None and resto.strip():
            return ModeloAparelho.de(resto, marca)
        return ModeloAparelho.de(texto)
    except ValueError:
        raise ErroFerramenta("Informe o modelo do aparelho usado.") from None


def cliente_falou_de_troca(fala: str) -> bool:
    """O cliente mencionou troca/usado nesta mensagem (sem acento e sem caixa)."""
    return fala_cita(Assunto.TROCA, fala)


def _nao_presuma_a_troca() -> RecusaDeNegocio:
    return RecusaDeNegocio(
        "O cliente ainda não disse se tem aparelho para dar na troca: não presuma e só registre "
        "depois que ele responder."
    )


def _perguntou_da_troca(estado: EstadoAtendimento) -> bool:
    return estado.troca_perguntada or Assunto.TROCA.value in estado.assuntos_perguntados


def _exigir_que_o_cliente_disse_sem_troca(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> None:
    """ "Sem troca" so vale se o cliente disse: a IA ja perguntou ou ele falou de troca agora.

    O modelo as vezes presume que nao ha troca e pula a pergunta; aqui o codigo recusa.
    """
    if ctx.fala_do_cliente is None or _perguntou_da_troca(estado):
        return
    if cliente_falou_de_troca(ctx.fala_do_cliente):
        return
    raise _nao_presuma_a_troca()


def _exigir_que_o_cliente_disse_que_tem_troca(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> None:
    """ "Tem troca" tambem precisa de prova (teste manual, 2026-12-01: "quero o cinza" virou
    troca): o cliente falou de troca, ou a IA perguntou e ele respondeu sim ou com o aparelho.
    Com a troca ja na ficha, o checklist do usado segue sem exigir nada."""
    if ctx.fala_do_cliente is None or estado.ficha.tem_troca is True:
        return
    if afirma_troca(ctx.fala_do_cliente, perguntou=_perguntou_da_troca(estado)):
        return
    raise _nao_presuma_a_troca()


_PARTE_DO_CAMPO: dict[str, ParteUsado] = {
    "tela_danificada": ParteUsado.TELA,
    "traseira_danificada": ParteUsado.TRASEIRA,
    "carcaca_marcada": ParteUsado.CARCACA,
    "bateria_pct": ParteUsado.BATERIA,
    "camera_ok": ParteUsado.CAMERA,
    "peca_trocada": ParteUsado.PECA,
}
_SEM_AVARIAS_VALE = frozenset({ParteUsado.TELA, ParteUsado.TRASEIRA, ParteUsado.CARCACA})
_FRASE_COM_PERGUNTA = re.compile(r"[^.!?\n]*\?")


def _partes_perguntadas(estado: EstadoAtendimento) -> frozenset[ParteUsado]:
    """As partes do usado de que a IA perguntou na ultima resposta (frases com "?")."""
    perguntas = " ".join(_FRASE_COM_PERGUNTA.findall(estado.ultima_resposta_ia or ""))
    return partes_citadas(perguntas)


def _so_o_que_o_cliente_disse(
    campos: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> list[str]:
    """Tira de `campos` a parte do usado sem prova e devolve o nome das tiradas (spec 071).

    Caso real de 2026-12-21: o cliente disse "ja disse preto" e a IA gravou "tela sem danos". Uma
    parte vale se o cliente a citou, se a IA acabou de perguntar dela, ou, para tela, traseira e
    carcaca sem danos, se ele disse que o aparelho esta "perfeito"/"sem nada". Parte sem prova com o
    mesmo valor que a ficha ja tem sai em silencio (nao entra em `nao_registrado`, EQ-550). Fora
    da conversa (`fala_do_cliente` None), tudo vale.
    """
    fala = ctx.fala_do_cliente
    if fala is None:
        return []
    citadas = partes_citadas(fala)
    perguntadas = _partes_perguntadas(estado)
    sem_nada = afirma_sem_avarias(fala)
    tiradas: list[str] = []
    for campo, parte in _PARTE_DO_CAMPO.items():
        if campo not in campos or parte in citadas or parte in perguntadas:
            continue
        if sem_nada and parte in _SEM_AVARIAS_VALE and campos[campo] is False:
            continue
        igual_a_ficha = getattr(estado.ficha.usado, campo) == campos.pop(campo)
        if not igual_a_ficha:
            # valor igual ao que a ficha ja tem: nada muda e nao ha o que avisar (EQ-550)
            tiradas.append(parte.value)
    return tiradas


async def _registrar_usado(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    tem_troca = entrada.get("tem_troca")
    if not isinstance(tem_troca, bool):
        raise ErroFerramenta("O campo 'tem_troca' é obrigatório (verdadeiro ou falso).")
    if not tem_troca:
        _exigir_que_o_cliente_disse_sem_troca(estado, ctx)
        ficha = replace(estado.ficha.com(tem_troca=False), usado=UsadoInformado())
        return _Saida({"status": "ok", **faltas_da_ficha(ficha)}, replace(estado, ficha=ficha))

    _exigir_que_o_cliente_disse_que_tem_troca(estado, ctx)
    campos: dict[str, Any] = {}
    texto_modelo = _texto_opcional(entrada, "modelo")
    if texto_modelo is not None:
        campos["modelo"] = _modelo_usado(texto_modelo)
    capacidade = _capacidade_opcional(entrada)
    if capacidade is not None:
        campos["capacidade"] = capacidade
    for nome in (
        "tela_danificada",
        "traseira_danificada",
        "carcaca_marcada",
        "camera_ok",
        "peca_trocada",
    ):
        valor = _bool_opcional(entrada, nome)
        if valor is not None:
            campos[nome] = valor
    bateria = _int_opcional(entrada, "bateria_pct")
    if bateria is not None:
        if not 0 <= bateria <= 100:
            raise ErroFerramenta(
                "A saúde da bateria deve estar entre 0 e 100 (%). Confirme com o cliente."
            )
        campos["bateria_pct"] = bateria
    defeitos = entrada.get("outros_defeitos")
    if defeitos is not None:
        if not isinstance(defeitos, list) or not all(isinstance(d, str) for d in defeitos):
            raise ErroFerramenta("O campo 'outros_defeitos' deve ser uma lista de textos.")
        campos["outros_defeitos"] = tuple(d.strip() for d in defeitos if d.strip())

    nao_registrado = _so_o_que_o_cliente_disse(campos, estado, ctx)
    ficha = estado.ficha.com(tem_troca=True).com_usado(**campos)
    tabela = await ctx.config.obter_troca(ctx.loja_id)
    motivo = _fora_da_tabela(ficha, tabela)
    if motivo is not None:
        return _troca_nao_aceita(estado, ficha, motivo)
    ficha = ficha.com_usado(avaliacao_na_loja=False)
    novo = replace(estado, ficha=ficha)
    conteudo: dict[str, Any] = {"status": "ok", **faltas_da_ficha(ficha)}
    if nao_registrado:
        conteudo["nao_registrado"] = nao_registrado
        conteudo["mensagem"] = (
            f"O cliente não falou de {', '.join(nao_registrado)}: isso não foi gravado. Não diga "
            "nada sobre essas partes: perguntar delas é do objetivo do turno."
        )
    estimativa = await _estimativa_troca(novo, tabela, ctx)
    passo = None
    if estimativa is not None:
        conteudo["estimativa_troca"] = estimativa
        if estimativa.get("tipo") == "estimado":
            # a estimativa saia com a pergunta da proxima pendencia colada: agora e o passo dela
            passo = candidato_da_ficha(ficha, "usado")
    return _Saida(conteudo, novo, passo)


_MOTIVOS_RECUSA: dict[MotivoLoja, str] = {
    MotivoLoja.MODELO_FORA_DA_TABELA: "modelo fora da tabela de troca da loja",
    MotivoLoja.OUTRA_MARCA: "a loja não tem essa marca na tabela de troca",
    MotivoLoja.CAPACIDADE_ABAIXO_DA_TABELA: "capacidade fora da tabela de troca da loja",
}


def _fora_da_tabela(ficha: Ficha, tabela: TabelaTroca) -> MotivoLoja | None:
    """O codigo confere na tabela da loja (lida agora) se ela aceita esse usado na troca."""
    u = ficha.usado
    if u.modelo is None:
        return None
    return motivo_fora_da_tabela(tabela, u.modelo, u.capacidade)


# --- estimativa da troca e diferenca a pagar (spec 010): todo valor sai do dominio -------------


async def _aparelho_de_preco_conhecido(
    estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> tuple[ItemEstoque, str] | None:
    """O aparelho desejado quando o preco ja e conhecido: SKU confirmado, ou produto definido
    (modelo com capacidade e condicao unicas) de preco unico. Senao None (sem diferenca)."""
    interesse = estado.ficha.interesse
    modelo = interesse.modelo
    if modelo is None:
        return None
    try:
        todos = await ctx.estoque.buscar(ctx.loja_id, modelo)
    except EstoqueIndisponivel:
        return None
    itens = [
        i
        for i in filtrar(todos, modelo, interesse.capacidade)
        if interesse.condicao in (None, i.condicao)
    ]
    if not itens:
        return None
    item = _produto_confirmado(estado, modelo, itens)
    if item is None and not _faltas(itens) and len({i.preco_pix for i in itens}) == 1:
        item = itens[0]
    return None if item is None else (item, _descricao(modelo, [item]))


async def _diferenca(
    estado: EstadoAtendimento,
    troca: Dinheiro,
    ctx: ContextoFerramentas,
    achado: tuple[ItemEstoque, str] | None,
) -> dict[str, Any] | None:
    """Diferenca a pagar no Pix (regra da loja) e no cartao (maior taxa): a mesma conta da
    proposta, sobre (preco - troca) sem ficar negativo."""
    config = await ctx.config.obter_preco(ctx.loja_id)
    if achado is None or config is None:
        return None
    item, descricao = achado
    taxas = await ctx.config.obter_taxas(ctx.loja_id)
    zero = Dinheiro.zero()
    pix = calcular_pagamento(item.preco_pix, zero, troca, PixDinheiro(), config.regras, taxas)
    base = (item.preco_pix - troca).nao_negativo()
    cobre = pix.aviso is AvisoProposta.TROCA_COBRE_O_VALOR or base.zerado
    parcelas = None
    formas = (await ctx.config.obter_pagamento(ctx.loja_id)).formas
    if formas.credito and not cobre:
        parcelas = parcela_ate(base, config.regras, taxas)
    # o preco cheio ao lado, com a parcela dele: a parcela da diferenca nunca fica colada no
    # preco sem troca (caso de 2026-12-09)
    cheio = calcular_pagamento(item.preco_pix, zero, zero, PixDinheiro(), config.regras, taxas)
    parcelas_cheio = parcela_ate(item.preco_pix, config.regras, taxas) if formas.credito else None
    return {
        "aparelho": descricao,
        "pix": str(pix.total_pago),
        "parcelas": None if parcelas is None else parcelas.parcelas,
        "valor_parcela": None if parcelas is None else str(parcelas.valor_parcela),
        "troca_cobre_o_aparelho": cobre,
        "sem_troca": {
            "pix": str(cheio.total_pago),
            "parcelas": None if parcelas_cheio is None else parcelas_cheio.parcelas,
            "valor_parcela": None if parcelas_cheio is None else str(parcelas_cheio.valor_parcela),
        },
    }


def _texto_da_diferenca(dif: dict[str, Any], leve: bool) -> str:
    """O preco com a troca (avaliacao fechada: o valor da troca e definitivo para a pre-analise)."""
    aparelho = dif["aparelho"]
    if dif["troca_cobre_o_aparelho"]:
        return (
            f"A troca cobre o valor do {aparelho}, então não sobra diferença a pagar; a loja "
            "confirma o fechamento."
        )
    pix = destacar(dif["pix"])
    parcela = "" if dif["parcelas"] is None else f"até {dif['parcelas']}x de {dif['valor_parcela']}"
    if leve:
        texto = f"Com a troca, o {aparelho} fica {pix} no Pix"
        if parcela:
            texto += f" ou {parcela} no cartão"
    else:
        texto = f"Com a troca, o {aparelho} sai por {pix} à vista no Pix"
        if parcela:
            texto += f", e parcelamos em {parcela} no cartão"
    return texto + "."


_INSTRUCAO_MAXIMO = (
    "Não diga este valor por conta própria: o valor da troca só sai no fim da avaliação (tela, "
    "traseira, carcaça e bateria). Use só se o cliente perguntar quanto vale o aparelho dele, "
    "uma vez, como o máximo sem avarias, sem o preço com troca."
)
_INSTRUCAO_ESTIMATIVA = (
    "A avaliação fechou: diga ao cliente, com as suas palavras, quanto vale o aparelho dele (o "
    "`valor`, junto do nome em `usado`) e, se vier `diferenca`, o preço do aparelho com a troca "
    "(Pix e parcelas, como vieram). Se `troca_vira_desconto` for true, não cite o valor do usado: "
    "diga só que a troca entra como desconto no valor final. Sem `diferenca`, não fale de preço "
    "com a troca (a data da compra ainda falta). Só os valores desta ferramenta, sem fazer contas."
)
_INSTRUCAO_JA_DITA = "Estes valores já foram ditos ao cliente: não repita nem cole o texto de novo."


async def _estimativa_troca(
    estado: EstadoAtendimento, tabela: TabelaTroca, ctx: ContextoFerramentas
) -> dict[str, Any] | None:
    """O que a ferramenta devolve da troca (spec 015; antes a estimativa saia a cada chamada, e o
    caso real de 2026-12-07 a repetiu em 5 respostas seguidas):

    - avaliacao aberta: so o maximo sem avarias (a IA so o diz se o cliente perguntar);
    - avaliacao fechada e ainda nao dita (`tipo: estimado`): os dados (nome do usado, valor,
      diferenca com a data dita) e a `frase_reserva`; a IA escreve a frase (spec 065, decisao do
      dono de 2026-12-19: a frase da pre-analise saiu da estimativa) e o gancho `preco_pedido`
      garante o valor na resposta e marca como dito;
    - fechada e ja dita: so os valores, sem frase.

    Sem modelo e capacidade na tabela, ou com avaliacao na loja, nao ha estimativa.
    """
    u = estado.ficha.usado
    if u.modelo is None or u.capacidade is None:
        return None
    res = estimar_troca(
        tabela,
        u.modelo,
        u.capacidade,
        CondicaoParcial(
            tela_danificada=u.tela_danificada,
            traseira_danificada=u.traseira_danificada,
            carcaca_marcada=u.carcaca_marcada,
            bateria_pct=u.bateria_pct,
            camera_ok=u.camera_ok,
            outros_defeitos=u.outros_defeitos,
            peca_trocada=u.peca_trocada,
        ),
    )
    if isinstance(res, AvaliacaoNaLoja):
        return None
    # o aparelho desejado, quando o preco ja e conhecido: a troca nunca passa dele (spec 029)
    achado = await _aparelho_de_preco_conhecido(estado, ctx)
    desejado = None if achado is None else achado[0].preco_pix
    if not avaliacao_fechada(u):
        maximo = maximo_sem_avarias(tabela, u.modelo, u.capacidade)
        if maximo is None:
            return None
        maximo, limitada = await limitar_ao_preco_de_venda(
            ctx, u.modelo, u.capacidade, maximo, desejado
        )
        saida: dict[str, Any] = {"maximo_sem_avarias": str(maximo), "instrucao": _INSTRUCAO_MAXIMO}
        if limitada:
            saida["limitada_ao_preco_de_venda"] = True
        return saida
    # a troca nunca passa do menor preco de venda do mesmo modelo e capacidade na loja, nem do
    # preco do aparelho desejado
    valor_troca, limitada = await limitar_ao_preco_de_venda(
        ctx, u.modelo, u.capacidade, res.valor, desejado
    )
    sinal: dict[str, Any] = {"limitada_ao_preco_de_venda": True} if limitada else {}
    # o preco com a troca so sai com a data da compra (caso real de 2026-12-11: saiu antes dela e a
    # IA pediu a data logo depois); o preco do aparelho ja segue essa trava (spec 023)
    diferenca = await _diferenca(estado, valor_troca, ctx, achado) if _data_dita(estado) else None
    dizer_o_valor = pode_dizer_o_valor_do_usado(tabela, ctx)
    valor = {"valor": str(valor_troca)} if dizer_o_valor else {}
    if estado.estimativa_troca_dita:
        return {**valor, **sinal, "diferenca": diferenca, "instrucao": _INSTRUCAO_JA_DITA}
    leve = _leve(estado)
    nome = f"{_nome_exibicao(u.modelo)} {u.capacidade}"
    if not dizer_o_valor:
        # sem o valor do usado: ele entra como desconto no valor final (opcao da loja desmarcada)
        texto = f"Avaliação anotada: a troca do seu {nome} entra como desconto no valor final."
    elif leve:
        texto = f"Pela tabela, o seu {nome} sai por uns {destacar(str(valor_troca))}."
    else:
        texto = f"Pela nossa tabela, o seu {nome} sai por cerca de {destacar(str(valor_troca))}."
    if diferenca is not None:
        texto += " " + _texto_da_diferenca(diferenca, leve)
    return {
        "tipo": "estimado",
        "usado": nome,
        **valor,
        **({} if dizer_o_valor else {"troca_vira_desconto": True}),
        **sinal,
        "diferenca": diferenca,
        FRASE_RESERVA: texto,
        "instrucao": _INSTRUCAO_ESTIMATIVA,
    }


def _troca_nao_aceita(estado: EstadoAtendimento, ficha: Ficha, motivo: MotivoLoja) -> _Saida:
    """Aparelho fora da tabela de troca: a loja nao aceita, e a ficha segue SEM troca."""
    u = ficha.usado
    assert u.modelo is not None
    nome = u.modelo.nome if u.modelo.marca == "Apple" else f"{u.modelo.marca} {u.modelo.nome}"
    aparelho = f"{nome} {u.capacidade}" if u.capacidade is not None else nome
    sem_troca = replace(ficha.com(tem_troca=False), usado=UsadoInformado())
    conteudo: dict[str, Any] = {
        "status": "ok",
        "troca": {
            "status": "nao_aceito",
            "aparelho": aparelho,
            "motivo": _MOTIVOS_RECUSA[motivo],
            "mensagem": (
                f"A loja não aceita o {aparelho} na troca. Avise o cliente que a loja não aceita "
                "esse aparelho na troca; o estado dele não importa mais. O atendimento continua "
                "sem troca; se o cliente tiver outro aparelho para dar, registre com "
                "registrar_usado."
            ),
        },
        **faltas_da_ficha(sem_troca),
    }
    return _Saida(conteudo, replace(estado, ficha=sem_troca))


async def _registrar_leitura_imagem(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    """O LLM so le a imagem; `decidir_leitura` (codigo) diz se grava ou manda confirmar."""
    texto_tipo = _texto_obrigatorio(entrada, "tipo")
    try:
        tipo = TipoImagem(texto_tipo.lower())
    except ValueError:
        validos = ", ".join(t.value for t in TipoImagem)
        raise ErroFerramenta(
            f"Tipo de imagem inválido: {texto_tipo!r}. Use um de: {validos}."
        ) from None
    bateria = _int_opcional(entrada, "bateria_pct")
    if bateria is not None and not 0 <= bateria <= 100:
        raise ErroFerramenta(
            "A saúde da bateria deve estar entre 0 e 100 (%). Se não estiver legível, "
            "use null: o print precisa ser mais nítido."
        )
    confianca = entrada.get("confianca")
    if (
        isinstance(confianca, bool)
        or not isinstance(confianca, int | float)
        or not 0 <= confianca <= 1
    ):
        raise ErroFerramenta("O campo 'confianca' deve ser um número entre 0 e 1.")
    texto_modelo = _texto_opcional(entrada, "modelo_provavel")
    leitura = LeituraImagem(
        tipo=tipo,
        bateria_pct=bateria,
        tela_danificada=_bool_opcional(entrada, "tela_danificada"),
        traseira_danificada=_bool_opcional(entrada, "traseira_danificada"),
        carcaca_marcada=_bool_opcional(entrada, "carcaca_marcada"),
        modelo=_modelo_usado(texto_modelo) if texto_modelo is not None else None,
        confianca=float(confianca),
    )
    decisao = decidir_leitura(estado.ficha, leitura)
    if decisao.gravado:
        conteudo: dict[str, Any] = {
            "status": "ok",
            "registrado": list(decisao.campos),
            **faltas_da_ficha(decisao.ficha),
        }
        return _Saida(conteudo, replace(estado, ficha=decisao.ficha))
    if decisao.pergunta is not None:
        # "Pela imagem, parece que X. <pergunta>?": a leitura e o fato; a pergunta e do objetivo
        lido = decisao.pergunta.rpartition(". ")[0] or decisao.pergunta
        return _Saida(
            {
                "status": "confirmar",
                "leitura": lido,
                "mensagem": (
                    "Nada foi gravado na ficha. Só registre com registrar_usado se o cliente "
                    "confirmar a leitura."
                ),
            },
            estado,
            Candidato(Passo.CONFIRMAR_LEITURA_IMAGEM, "imagem"),
        )
    return _Saida(
        {
            "status": "nada_registrado",
            "mensagem": (
                "Não deu para aproveitar a imagem. Uma foto ou print mais nítido resolve (para a "
                "bateria: Ajustes > Bateria > Saúde da Bateria); a informação também pode vir "
                "por texto."
            ),
        },
        estado,
        Candidato(Passo.FOTO_NITIDA, "imagem"),
    )


_DEF_REGISTRAR_USADO = DefinicaoFerramenta(
    nome="registrar_usado",
    descricao=(
        "Registra na ficha o aparelho usado que o cliente dará na troca, ou que ele não tem "
        "troca (tem_troca=false). Só use tem_troca=false quando o cliente disser que não tem "
        "aparelho para a troca; nunca presuma. Pode ser chamada várias vezes, conforme o "
        "cliente responde: "
        "preencha só o que foi dito e use null no resto (null não apaga o que já está "
        "na ficha). bateria_pct é a saúde da bateria de 0 a 100. camera_ok, "
        "outros_defeitos e peca_trocada não são perguntados: preencha só se o cliente contar "
        "por conta própria (null no resto). Devolve só dados: com a avaliação fechada, a "
        "`estimativa_troca` traz o aparelho, o valor da troca e a diferença a pagar, e você "
        "escreve a frase."
    ),
    esquema_json=_objeto(
        {
            "tem_troca": _bool("true se vai dar um aparelho na troca; false se não.", nulo=False),
            "modelo": _txt("Modelo do aparelho usado; null se não informado."),
            "capacidade": _txt("Capacidade do usado, ex.: '128GB'; null se não informada."),
            "tela_danificada": _bool("Tela/vidro frontal trincado ou danificado?"),
            "traseira_danificada": _bool("Vidro traseiro trincado ou danificado?"),
            "carcaca_marcada": _bool("Carcaça com marcas ou amassados?"),
            "bateria_pct": {
                "type": ["integer", "null"],
                "description": "Saúde da bateria em %, de 0 a 100; null se não informada.",
            },
            "camera_ok": _bool("Só se o cliente contar: a câmera funciona?"),
            "outros_defeitos": {
                "type": ["array", "null"],
                "items": {"type": "string"},
                "description": (
                    "Só se o cliente contar: outros defeitos (Face ID, alto-falante...); "
                    "null se ele não falou nada."
                ),
            },
            "peca_trocada": _bool("Só se o cliente contar: alguma peça já foi trocada?"),
        }
    ),
)

_DEF_REGISTRAR_LEITURA_IMAGEM = DefinicaoFerramenta(
    nome="registrar_leitura_imagem",
    descricao=(
        "Use quando o cliente mandar uma imagem: registra o que VOCÊ enxergou nela. tipo: "
        "print_bateria (tela de Ajustes > Bateria > Saúde da Bateria), foto_aparelho ou "
        "outro. Preencha só o que está visível e legível; use null no resto (um vidro "
        "traseiro que não aparece na foto é null, nunca false). modelo_provavel só se "
        "der para identificar. confianca de 0 a 1 é o quanto você tem certeza da leitura "
        "(imagem borrada, cortada ou número duvidoso = baixa). O sistema decide: com "
        "confiança alta grava na ficha do aparelho usado; com baixa devolve "
        "status=confirmar e a `leitura` a confirmar com o cliente antes de gravar. "
        "Nunca informe valores ao cliente a partir da imagem."
    ),
    esquema_json=_objeto(
        {
            "tipo": {
                "type": "string",
                "enum": [t.value for t in TipoImagem],
                "description": "O que a imagem mostra.",
            },
            "bateria_pct": {
                "type": ["integer", "null"],
                "description": "Saúde da bateria em %, lida do print; null se não visível.",
            },
            "tela_danificada": _bool("Tela trincada ou danificada? null se não visível."),
            "traseira_danificada": _bool(
                "Vidro traseiro trincado ou danificado? null se não visível."
            ),
            "carcaca_marcada": _bool("Carcaça com marcas ou amassados? null se não visível."),
            "modelo_provavel": _txt("Modelo provável do aparelho; null se incerto."),
            "confianca": {
                "type": "number",
                "description": "Certeza da leitura, de 0 (nenhuma) a 1 (total).",
            },
        }
    ),
    # Campos anulaveis: sem strict para caber no limite de unioes da API (o handler valida).
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [
    Ferramenta(_DEF_REGISTRAR_USADO, _registrar_usado),
    Ferramenta(_DEF_REGISTRAR_LEITURA_IMAGEM, _registrar_leitura_imagem),
]
