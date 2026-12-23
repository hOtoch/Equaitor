"""Estado do atendimento de um lead: ficha + desconto + marcos da conversa (imutavel).

E o que as ferramentas leem e devolvem; o orquestrador persiste via `RepositorioAtendimento`.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any, Self

from app.domain.aceite_da_oferta import FormaPerguntada, PedidoDeForma
from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.desconto import EstadoDesconto
from app.domain.estilo import FonteEstilo, PoliticaEmoji
from app.domain.ficha import Ficha, InteresseInformado, TipoPagamento, pode_passar_preco
from app.domain.kanban import FatosDoLead
from app.domain.memoria import FatoCliente, TipoFato
from app.domain.preferencia import CampoPreferencia
from app.domain.registro import Registro
from app.domain.valores import Dinheiro, ModeloAparelho


def _como[E: StrEnum](tipo: type[E], valor: str | None) -> E | None:
    try:
        return None if valor is None else tipo(valor)
    except ValueError:
        return None


def _datahora_para_str(valor: datetime | None) -> str | None:
    return None if valor is None else valor.isoformat()


def _datahora_de_str(valor: str | None) -> datetime | None:
    return None if valor is None else datetime.fromisoformat(valor)


def _data_de_str(valor: str | None) -> date | None:
    return None if valor is None else date.fromisoformat(valor)


def _capacidade_perguntada_de_dict(dados: dict[str, Any] | None) -> CapacidadePerguntada | None:
    if not dados:
        return None
    fora = tuple((int(gb), str(motivo)) for gb, motivo in dados.get("fora") or ())
    return CapacidadePerguntada(
        modelo=dados["modelo"],
        capacidade_gb=int(dados["capacidade_gb"]),
        pedida_gb=dados.get("pedida_gb"),
        fora=fora,
        recusada=bool(dados.get("recusada", False)),
        oferecido=dados.get("oferecido"),
        ja_oferecidos=tuple(dados.get("ja_oferecidos") or ()),
        refazer=bool(dados.get("refazer", False)),
        outra_perguntada=bool(dados.get("outra_perguntada", False)),
        encerrada=bool(dados.get("encerrada", False)),
    )


def recusa_nao_vista(
    antes: CapacidadePerguntada | None, agora: CapacidadePerguntada | None
) -> CapacidadePerguntada | None:
    """A resposta foi descartada (spec 078): a recusa do cliente fica, mas o que o codigo respondeu
    a ela neste turno (o parecido, a outra pergunta) ainda nao foi visto e sai no proximo."""
    if agora is None or not agora.recusada or agora.encerrada or agora == antes:
        return agora
    if antes is None:
        return replace(agora, oferecido=None, ja_oferecidos=(), refazer=True)
    return replace(
        agora, oferecido=antes.oferecido, ja_oferecidos=antes.ja_oferecidos, refazer=True
    )


def pergunta_do_modelo(p: CapacidadePerguntada, modelo: ModeloAparelho) -> bool:
    """A capacidade perguntada (spec 078) e deste modelo."""
    return p.modelo.casefold() == modelo.nome.casefold()


def quer_a_que_nao_ha(p: CapacidadePerguntada, interesse: InteresseInformado) -> bool:
    """A ficha guarda a capacidade que o cliente pediu na recusa e o modelo perguntado nao tem (a IA
    a registrou): a pergunta segue no ar (spec 078)."""
    return (
        p.recusada and interesse.capacidade is not None and int(interesse.capacidade) == p.pedida_gb
    )


def _em_aberto(p: CapacidadePerguntada, interesse: InteresseInformado) -> bool:
    """A capacidade nao entrou na ficha (nem pelo item confirmado, nem pelo "tanto faz") e o
    modelo e o mesmo."""
    return (
        (interesse.capacidade is None or quer_a_que_nao_ha(p, interesse))
        and interesse.sku_estoque_confirmado is None
        and CampoPreferencia.CAPACIDADE not in interesse.sem_preferencia
        and (interesse.modelo is None or pergunta_do_modelo(p, interesse.modelo))
    )


@dataclass(frozen=True, slots=True)
class EstadoAtendimento:
    ficha: Ficha = field(default_factory=Ficha.vazia)
    desconto: EstadoDesconto = field(default_factory=EstadoDesconto)
    estoque_consultado: bool = False
    proposta_apresentada: bool = False
    handoff_solicitado: bool = False
    motivo_handoff: str | None = None
    ultima_proposta: dict[str, Any] | None = None
    """Resumo JSON da ultima proposta (alimenta o resumo do handoff)."""
    acordo: dict[str, Any] | None = None
    """Snapshot do acordo fechado por `fechar_acordo` (None ate a IA fechar; cai se algo muda)."""
    troca_perguntada: bool = False
    """A IA ja perguntou ao cliente se ele tem aparelho para a troca (resposta curta vale)."""
    assuntos_perguntados: tuple[str, ...] = ()
    """Assuntos da ficha (`domain/evidencia.Assunto`) que a ULTIMA resposta da IA perguntou: a
    resposta do cliente vale como prova para gravar esses campos."""
    confirmacao: dict[str, Any] | None = None
    """Ficha de confirmacao mostrada ao cliente: `{"proposta": ..., "rodada": id da rodada}`.
    Cai quando a ficha, o desconto ou a proposta mudam."""
    oferta: dict[str, Any] | None = None
    """Spec 077: o valor oferecido ao cliente antes da ficha: `{"proposta": ..., "rodada": id}`. A
    ficha so sai depois do aceite dele numa rodada seguinte. Cai, como a `confirmacao`, quando a
    ficha, o desconto ou a proposta mudam."""
    pedido_confirmado: bool = False
    """O cliente aceitou a ficha numa rodada seguinte (`confirmar_pedido`); libera o fechamento."""
    desconto_pedido_antes: bool = False
    """O cliente pediu desconto antes da ficha: a primeira ficha ja traz o primeiro degrau."""
    negociacao: dict[str, Any] | None = None
    """Por que a negociacao passou ao vendedor: motivo, pedido do cliente, liberado e teto."""
    # --- campos do M13 (cada um com o seu dono na tech-spec 001; aqui so ha o contrato) ---
    registro_cliente: str | None = None
    tom_resposta: str | None = None
    """Tom efetivo da resposta do turno (`Registro`): o do cliente ou o da loja (`estilo_do_turno`).
    Governa os textos montados pelo codigo (frase do preco)."""
    fonte_estilo: str | None = None
    """De quem vem o estilo do turno (`FonteEstilo`); None sem estilo (estado antigo
    ou turno sem perfil nem tom do cliente). Governa a versao das perguntas prontas."""
    emoji_resposta: str | None = None
    """Politica de emoji do turno (`PoliticaEmoji`); None sem estilo."""
    uso_perguntado: bool = False
    """A pergunta do uso (ritmo consultivo) ja foi feita nesta conversa: nao se repete."""
    perfil_cliente: str | None = None
    nome_cliente: str | None = None
    tratamento: str | None = None
    vocativo_cliente: str | None = None
    """Como o cliente chama a IA ("irmão", "mano"): o codigo detecta e a IA espelha."""
    respostas_com_vocativo: int = 0
    """Respostas da IA desde que o vocativo foi detectado (so 1 de cada 3 leva vocativo)."""
    mensagens_cliente: int = 0
    """Mensagens do cliente na conversa (conta o `turno/registro`; o perfil so vale depois de 2)."""
    trocas_de_perfil: int = 0
    """Vezes que o perfil comportamental ja foi trocado por outro (no maximo uma por conversa)."""
    cliente_usa_emoji: bool = False
    """O cliente ja escreveu emoji: libera um emoji pontual (nunca para o registro formal)."""
    pedidos_de_preco: int = 0
    perguntas_abertas: tuple[dict[str, Any], ...] = ()
    upgrade_oferecido: bool = False
    retirada: dict[str, Any] | None = None
    fotos_enviadas: tuple[str, ...] = ()
    """SKUs cujas fotos ja foram enviadas ao cliente."""
    dia_marcado: date | None = None
    """Spec 070: o dia da ultima linha do dia gravada na transcricao (`prompt.linha_do_dia`);
    None = nenhuma ainda (estado antigo): o proximo turno grava."""
    data_retorno: date | None = None
    motivo_retorno: str | None = None
    decisor: str | None = None
    indicacoes: tuple[dict[str, Any], ...] = ()
    ultima_mensagem_ia_em: datetime | None = None
    aviso_vendedor_em: datetime | None = None
    devolvida_a_ia: bool = False
    """A conversa voltou do vendedor para a IA (`/ia` ou o painel): so volta ao vendedor com um
    novo pedido de pessoa ou com o acordo fechado (`chamar_vendedor` decide)."""
    # --- plano B do transbordo (spec 009): todos com padrao, estado antigo le igual ---
    ia_retornou: bool = False
    """True so na devolucao automatica (prazo vencido); a devolucao manual grava False."""
    frase_retorno: str | None = None
    """Frase do retorno da IA, consumida na 1a resposta depois dele."""
    reavisar_vendedor: bool = False
    """O cliente pediu uma pessoa depois do retorno: avisa o vendedor sem transferir."""
    acordo_avisado: bool = False
    """O vendedor ja foi avisado do acordo fechado (uma vez so)."""
    brindes_pedidos: tuple[str, ...] = ()
    """Brindes e beneficios que o cliente pediu (vao ao resumo do vendedor)."""
    # --- pedido que nao e celular (spec 080): com padrao, estado antigo le igual ---
    pedidos_fora_de_celular: tuple[str, ...] = ()
    """Trechos dos pedidos que so avisaram o atendente nesta venda: o mesmo nao avisa de novo. A
    transferencia esvazia."""
    aviso_fora_de_celular: tuple[str, ...] = ()
    """Trechos que o atendente ainda nao recebeu (vazio = nada pendente): o fim da rodada avisa (ou
    a transferencia os leva no resumo) e esvazia."""
    # --- nenhuma pergunta repetida (spec 010): todos com padrao, estado antigo le igual ---
    perguntas_anteriores: tuple[str, ...] = ()
    """`AssuntoPergunta.value` das perguntas da ULTIMA resposta enviada (substituido a cada
    resposta); o turno seguinte confere se o cliente respondeu."""
    capacidade_ignorada: bool = False
    """O cliente ignorou a pergunta da capacidade. Desde a spec 023 nao libera mais nada (a faixa
    "a partir de" acabou), so e gravado. Volta a False quando a capacidade entra na ficha."""
    # --- troca sem repeticao (spec 015): todos com padrao, estado antigo le igual ---
    estimativa_troca_dita: bool = False
    """O valor estimado da troca (fim da avaliacao) ja saiu numa resposta: nao se cola de novo."""
    ultima_resposta_ia: str | None = None
    """Texto da ultima resposta da IA (gravado pelo gancho `repeticao`): a frase com valor ou
    aviso que ja foi dita nao volta na resposta seguinte."""
    valores_ditos: tuple[str, ...] = ()
    """Valores em R$ (Decimal em texto, "5984.05") ditos em QUALQUER resposta da conversa (gravado
    pelo gancho `repeticao`, spec 056): o valor que ja saiu nao volta sem o cliente pedir."""
    valores_do_cliente: tuple[str, ...] = ()
    """Valores que o cliente disse (Decimal em texto, "4000.00": orcamento, preco do concorrente),
    no maximo 20, os mais recentes (gravado pelo gancho `valores`, spec 065): o valor que ele
    mesmo falou tem origem e a IA pode repeti-lo em qualquer turno."""
    # --- fala natural (spec 017): todos com padrao, estado antigo le igual ---
    cores_recusadas: tuple[str, ...] = ()
    """Familias de cor (`domain/cores`) que o cliente recusou ("nada de preto"): a busca nao as
    oferece ate ele pedir a cor de novo (o gancho `registro` grava e desfaz)."""
    bateria_avisada: tuple[str, ...] = ()
    """SKUs de seminovo sem bateria cadastrada que a IA ja foi mandada avisar ("o vendedor
    confirma na loja"): o aviso sai uma vez por aparelho."""
    # --- preco por data, condicao e cor (spec 023): todos com padrao, estado antigo le igual ---
    vezes_cor_pedida: int = 0
    """Vezes que `consultar_preco` pediu a cor (a 2a e a insistencia; depois sai a mais cara).
    Zera quando muda modelo, capacidade ou condicao."""
    cor_pedida_para: str | None = None
    """Chave `modelo|capacidade|condicao` da consulta que somou `vezes_cor_pedida`: quando a chave
    muda, o contador volta a zero."""
    preco_mostrado: dict[str, Any] | None = None
    """O preco exato que saiu para o cliente: `{"sku": ..., "preco_pix": "4800.00"}`."""
    oferta_cor_barata_feita: tuple[str, ...] = ()
    """Chaves `modelo|capacidade|condicao` em que a cor mais barata ja foi oferecida (uma vez)."""
    cor_barata_oferecida: dict[str, Any] | None = None
    """A ultima cor mais barata oferecida: `{"sku", "cor", "no_lugar_de"}` (o aparelho da ficha
    na hora). Enquanto o cliente nao diz com qual cor fica, nem oferta nem ficha saem (spec
    077)."""
    # --- preco pedido e elogio uma vez so (spec 026): todos com padrao, estado antigo le igual ---
    preco_pendente: bool = False
    """O cliente pediu o preco e o valor ainda nao saiu (`preco`): enquanto estiver
    True, cada turno trata o preco como pedido, mesmo sem um novo "quanto fica?"."""
    elogiado: str | None = None
    """Chave `modelo|capacidade` do aparelho cuja escolha a IA ja elogiou (gravada no
    `confirmar_item`); o turno seguinte avisa a IA de que nao elogie de novo."""
    # --- nome do WhatsApp e negociacao sem repetir a ficha (spec 028): todos com padrao ---
    nome_perguntado: bool = False
    """A IA ja foi mandada perguntar como pode chamar o cliente (so uma vez por conversa)."""
    passo_adiado: dict[str, Any] | None = None
    """O passo do atendimento que perdeu para o nome ou para o valor do concorrente (spec 052,
    EQ-389): `{"passo", "origem", "detalhe"}`. O turno seguinte o retoma; cai quando cumprido ou
    quando uma ferramenta traz outro passo."""
    pedido_antes_do_nome: str | None = None
    """O que o cliente escreveu na 1a mensagem, respondida so pela abertura do codigo (sem nome,
    sem LLM; spec 056, EQ-435): o turno seguinte o entrega a IA para registrar e responder, e o
    campo cai quando essa resposta sai."""
    ficha_desatualizada: bool = False
    """O desconto mudou o valor depois da ficha de confirmacao: o aceite do cliente ainda nao vale
    ate sair a ficha nova (`liberar_desconto` marca; `calcular_proposta` desmarca)."""
    # --- preco no 2o pedido (spec 059): ambos com padrao, estado antigo le igual ---
    pedidos_sem_valor: int = 0
    """Mensagens do cliente que pediram o preco enquanto o valor DAQUELE aparelho nao saiu (a 2a
    libera o valor; `consultar_preco` zera quando sai o preco exato; depois de um "a partir de"
    a contagem fica)."""
    pedido_valor_modelo: str | None = None
    """O modelo a que `pedidos_sem_valor` se refere; com outro modelo na `consultar_preco`, a
    contagem recomeca em 1."""
    # --- marca pedida (spec 060, EQ-464): com padrao, estado antigo le igual ---
    marca_pedida: str | None = None
    """A ultima marca que o cliente disse querer ("Apple" de "um iPhone"), gravada pelo gancho
    `marca_pedida` a cada mensagem. So a marca nao vira modelo na ficha, entao e ela que mantem a
    recomendacao e a sugestao de entrada na marca dos turnos seguintes (sem a marca na fala)."""
    # --- aceite da opcao unica (regressao do PR #501): com padrao, estado antigo le igual ---
    oferta_unica: dict[str, Any] | None = None
    """A unica opcao que o `consultar_estoque` ofereceu: `{"sku", "rodada"}`. Um aceite curto
    ("pode ser", "sim") numa rodada seguinte confirma esse sku, mesmo que a LLM chame a consulta
    de novo em vez de `confirmar_item` (caso real de 2026-12-19)."""
    # --- ultimo aparelho mostrado (spec 073, EQ-559): com padrao, estado antigo le igual ---
    ultimo_mostrado: dict[str, Any] | None = None
    """O ultimo aparelho concreto que uma ferramenta mostrou ao cliente (opcao unica ou confirmada
    da consulta, `confirmar_item`, principal da recomendacao, upgrade): `{"rotulo", "sku"}`. E o
    aparelho de interesse da visita. NAO e aceite nem prova de escolha (spec 069)."""
    # --- escolha do cliente (spec 069, EQ-528): com padrao, estado antigo le igual ---
    oferecidos: tuple[dict[str, Any], ...] = ()
    """Os aparelhos que a ULTIMA recomendacao ofereceu, na ordem da lista (principal, acima, abaixo;
    `domain/escolha.Oferecido` serializado). So a fala que escolhe um deles prova o aparelho."""
    # --- visita a loja (spec 073, EQ-561): todos com padrao, estado antigo le igual ---
    visita_pedida: bool = False
    """O cliente quer ver o aparelho ou fechar na loja (o gancho de entrada liga; `marcar_visita`
    liga ao marcar e desliga ao desmarcar)."""
    hora_visita_perguntada: bool = False
    """A hora da visita ja foi perguntada uma vez (`falta_hora`, sem hora com ou sem periodo): a
    resposta seguinte marca com o dia ou o periodo. Marcar ou desmarcar a visita desliga."""
    turnos_sem_falar_da_visita: int = 0
    """Turnos seguidos, com a visita pedida e nao marcada, sem o cliente falar de visita, dia ou
    hora: no segundo o gancho desliga o pedido (EQ-559)."""
    visita: dict[str, Any] | None = None
    """A visita marcada: `{"data": ISO, "hora": "HH:MM"|None, "periodo": str|None, "aparelho": str|
    None, "sku": str|None, "lembrete_em": ISO datetime|None, "lembrete_enviado": bool, "cancelada":
    bool, "aviso_pendente": bool}`. `aviso_pendente`: o vendedor ainda nao foi avisado desta
    marcacao, remarcacao ou desmarcacao (o fim da rodada avisa e desliga). `encerrada`: a data
    da visita passou (o gancho marca uma vez e desliga os sinais)."""
    # --- memoria da pessoa (spec 075, EQ-575): com padrao, estado antigo le igual ---
    fatos_cliente: tuple[dict[str, str], ...] = ()
    """O que o cliente contou sobre si: `{"tipo": TipoFato, "texto": trecho dele}`, na ordem em que
    foi anotado (`domain/memoria`). Nao entra em nenhuma decisao de negocio."""
    # --- capacidade unica (spec 078, EQ-618): com padrao, estado antigo le igual ---
    capacidade_perguntada: CapacidadePerguntada | None = None
    """A unica capacidade que a `consultar_estoque` mandou perguntar: o "sim" e a recusa sao
    conferidos contra ela, nao contra a frase da IA. So existe enquanto a capacidade esta em aberto
    (`__post_init__`): cai quando ela entra na ficha ou o modelo muda."""

    def __post_init__(self) -> None:
        p = self.capacidade_perguntada
        if p is not None and not _em_aberto(p, self.ficha.interesse):
            object.__setattr__(self, "capacidade_perguntada", None)

    def para_dict(self) -> dict[str, Any]:
        return {
            "ficha": self.ficha.para_dict(),
            "desconto_liberado": str(self.desconto.liberado.valor),
            "estoque_consultado": self.estoque_consultado,
            "proposta_apresentada": self.proposta_apresentada,
            "handoff_solicitado": self.handoff_solicitado,
            "motivo_handoff": self.motivo_handoff,
            "ultima_proposta": self.ultima_proposta,
            "acordo": self.acordo,
            "troca_perguntada": self.troca_perguntada,
            "assuntos_perguntados": list(self.assuntos_perguntados),
            "confirmacao": self.confirmacao,
            "oferta": self.oferta,
            "pedido_confirmado": self.pedido_confirmado,
            "desconto_pedido_antes": self.desconto_pedido_antes,
            "negociacao": self.negociacao,
            "registro_cliente": self.registro_cliente,
            "tom_resposta": self.tom_resposta,
            "fonte_estilo": self.fonte_estilo,
            "emoji_resposta": self.emoji_resposta,
            "uso_perguntado": self.uso_perguntado,
            "perfil_cliente": self.perfil_cliente,
            "nome_cliente": self.nome_cliente,
            "tratamento": self.tratamento,
            "vocativo_cliente": self.vocativo_cliente,
            "respostas_com_vocativo": self.respostas_com_vocativo,
            "mensagens_cliente": self.mensagens_cliente,
            "trocas_de_perfil": self.trocas_de_perfil,
            "cliente_usa_emoji": self.cliente_usa_emoji,
            "pedidos_de_preco": self.pedidos_de_preco,
            "perguntas_abertas": [dict(p) for p in self.perguntas_abertas],
            "upgrade_oferecido": self.upgrade_oferecido,
            "retirada": self.retirada,
            "fotos_enviadas": list(self.fotos_enviadas),
            "dia_marcado": None if self.dia_marcado is None else self.dia_marcado.isoformat(),
            "data_retorno": None if self.data_retorno is None else self.data_retorno.isoformat(),
            "motivo_retorno": self.motivo_retorno,
            "decisor": self.decisor,
            "indicacoes": [dict(i) for i in self.indicacoes],
            "ultima_mensagem_ia_em": _datahora_para_str(self.ultima_mensagem_ia_em),
            "aviso_vendedor_em": _datahora_para_str(self.aviso_vendedor_em),
            "devolvida_a_ia": self.devolvida_a_ia,
            "ia_retornou": self.ia_retornou,
            "frase_retorno": self.frase_retorno,
            "reavisar_vendedor": self.reavisar_vendedor,
            "acordo_avisado": self.acordo_avisado,
            "brindes_pedidos": list(self.brindes_pedidos),
            "pedidos_fora_de_celular": list(self.pedidos_fora_de_celular),
            "aviso_fora_de_celular": list(self.aviso_fora_de_celular),
            "perguntas_anteriores": list(self.perguntas_anteriores),
            "capacidade_ignorada": self.capacidade_ignorada,
            "estimativa_troca_dita": self.estimativa_troca_dita,
            "ultima_resposta_ia": self.ultima_resposta_ia,
            "valores_ditos": list(self.valores_ditos),
            "valores_do_cliente": list(self.valores_do_cliente),
            "cores_recusadas": list(self.cores_recusadas),
            "bateria_avisada": list(self.bateria_avisada),
            "vezes_cor_pedida": self.vezes_cor_pedida,
            "cor_pedida_para": self.cor_pedida_para,
            "preco_mostrado": self.preco_mostrado,
            "oferta_cor_barata_feita": list(self.oferta_cor_barata_feita),
            "cor_barata_oferecida": self.cor_barata_oferecida,
            "preco_pendente": self.preco_pendente,
            "elogiado": self.elogiado,
            "nome_perguntado": self.nome_perguntado,
            "passo_adiado": self.passo_adiado,
            "pedido_antes_do_nome": self.pedido_antes_do_nome,
            "ficha_desatualizada": self.ficha_desatualizada,
            "pedidos_sem_valor": self.pedidos_sem_valor,
            "pedido_valor_modelo": self.pedido_valor_modelo,
            "marca_pedida": self.marca_pedida,
            "oferta_unica": self.oferta_unica,
            "ultimo_mostrado": self.ultimo_mostrado,
            "oferecidos": [dict(o) for o in self.oferecidos],
            "visita_pedida": self.visita_pedida,
            "hora_visita_perguntada": self.hora_visita_perguntada,
            "turnos_sem_falar_da_visita": self.turnos_sem_falar_da_visita,
            "visita": self.visita,
            "fatos_cliente": [dict(f) for f in self.fatos_cliente],
            "capacidade_perguntada": None
            if self.capacidade_perguntada is None
            else asdict(self.capacidade_perguntada),
        }

    @classmethod
    def de_dict(cls, dados: dict[str, Any]) -> Self:
        """Inverso de `para_dict`; chaves ausentes viram o valor inicial."""
        liberado = dados.get("desconto_liberado")
        return cls(
            ficha=Ficha.de_dict(dados.get("ficha") or {}),
            desconto=EstadoDesconto(
                Dinheiro.zero() if liberado is None else Dinheiro(Decimal(liberado))
            ),
            estoque_consultado=bool(dados.get("estoque_consultado", False)),
            proposta_apresentada=bool(dados.get("proposta_apresentada", False)),
            handoff_solicitado=bool(dados.get("handoff_solicitado", False)),
            motivo_handoff=dados.get("motivo_handoff"),
            ultima_proposta=dados.get("ultima_proposta"),
            acordo=dados.get("acordo"),
            troca_perguntada=bool(dados.get("troca_perguntada", False)),
            assuntos_perguntados=tuple(dados.get("assuntos_perguntados") or ()),
            confirmacao=dados.get("confirmacao"),
            oferta=dados.get("oferta") or None,
            pedido_confirmado=bool(dados.get("pedido_confirmado", False)),
            desconto_pedido_antes=bool(dados.get("desconto_pedido_antes", False)),
            negociacao=dados.get("negociacao"),
            registro_cliente=dados.get("registro_cliente"),
            tom_resposta=dados.get("tom_resposta"),
            fonte_estilo=dados.get("fonte_estilo"),
            emoji_resposta=dados.get("emoji_resposta"),
            uso_perguntado=bool(dados.get("uso_perguntado", False)),
            perfil_cliente=dados.get("perfil_cliente"),
            nome_cliente=dados.get("nome_cliente"),
            tratamento=dados.get("tratamento"),
            vocativo_cliente=dados.get("vocativo_cliente"),
            respostas_com_vocativo=int(dados.get("respostas_com_vocativo") or 0),
            mensagens_cliente=int(dados.get("mensagens_cliente") or 0),
            trocas_de_perfil=int(dados.get("trocas_de_perfil") or 0),
            cliente_usa_emoji=bool(dados.get("cliente_usa_emoji", False)),
            pedidos_de_preco=int(dados.get("pedidos_de_preco") or 0),
            perguntas_abertas=tuple(dict(p) for p in dados.get("perguntas_abertas") or ()),
            upgrade_oferecido=bool(dados.get("upgrade_oferecido", False)),
            retirada=dados.get("retirada"),
            fotos_enviadas=tuple(dados.get("fotos_enviadas") or ()),
            dia_marcado=_data_de_str(dados.get("dia_marcado")),
            data_retorno=_data_de_str(dados.get("data_retorno")),
            motivo_retorno=dados.get("motivo_retorno"),
            decisor=dados.get("decisor"),
            indicacoes=tuple(dict(i) for i in dados.get("indicacoes") or ()),
            ultima_mensagem_ia_em=_datahora_de_str(dados.get("ultima_mensagem_ia_em")),
            aviso_vendedor_em=_datahora_de_str(dados.get("aviso_vendedor_em")),
            devolvida_a_ia=bool(dados.get("devolvida_a_ia", False)),
            ia_retornou=bool(dados.get("ia_retornou", False)),
            frase_retorno=dados.get("frase_retorno"),
            reavisar_vendedor=bool(dados.get("reavisar_vendedor", False)),
            acordo_avisado=bool(dados.get("acordo_avisado", False)),
            brindes_pedidos=tuple(dados.get("brindes_pedidos") or ()),
            pedidos_fora_de_celular=tuple(dados.get("pedidos_fora_de_celular") or ()),
            aviso_fora_de_celular=tuple(dados.get("aviso_fora_de_celular") or ()),
            perguntas_anteriores=tuple(dados.get("perguntas_anteriores") or ()),
            capacidade_ignorada=bool(dados.get("capacidade_ignorada", False)),
            estimativa_troca_dita=bool(dados.get("estimativa_troca_dita", False)),
            ultima_resposta_ia=dados.get("ultima_resposta_ia"),
            valores_ditos=tuple(dados.get("valores_ditos") or ()),
            valores_do_cliente=tuple(dados.get("valores_do_cliente") or ()),
            cores_recusadas=tuple(dados.get("cores_recusadas") or ()),
            bateria_avisada=tuple(dados.get("bateria_avisada") or ()),
            vezes_cor_pedida=int(dados.get("vezes_cor_pedida") or 0),
            cor_pedida_para=dados.get("cor_pedida_para"),
            preco_mostrado=dados.get("preco_mostrado"),
            oferta_cor_barata_feita=tuple(dados.get("oferta_cor_barata_feita") or ()),
            cor_barata_oferecida=dados.get("cor_barata_oferecida") or None,
            preco_pendente=bool(dados.get("preco_pendente", False)),
            elogiado=dados.get("elogiado"),
            nome_perguntado=bool(dados.get("nome_perguntado", False)),
            passo_adiado=dados.get("passo_adiado") or None,
            pedido_antes_do_nome=dados.get("pedido_antes_do_nome") or None,
            ficha_desatualizada=bool(dados.get("ficha_desatualizada", False)),
            pedidos_sem_valor=int(dados.get("pedidos_sem_valor") or 0),
            pedido_valor_modelo=dados.get("pedido_valor_modelo") or None,
            marca_pedida=dados.get("marca_pedida") or None,
            oferta_unica=dados.get("oferta_unica") or None,
            ultimo_mostrado=dados.get("ultimo_mostrado") or None,
            oferecidos=tuple(dict(o) for o in dados.get("oferecidos") or ()),
            visita_pedida=bool(dados.get("visita_pedida", False)),
            hora_visita_perguntada=bool(dados.get("hora_visita_perguntada", False)),
            turnos_sem_falar_da_visita=int(dados.get("turnos_sem_falar_da_visita", 0)),
            visita=dados.get("visita") or None,
            fatos_cliente=tuple(dict(f) for f in dados.get("fatos_cliente") or ()),
            capacidade_perguntada=_capacidade_perguntada_de_dict(
                dados.get("capacidade_perguntada")
            ),
        )


_FORMA_DO_TIPO = {
    TipoPagamento.PIX: FormaPerguntada.A_VISTA,
    TipoPagamento.DEBITO: FormaPerguntada.DEBITO,
    TipoPagamento.CREDITO: FormaPerguntada.CREDITO,
}


def forma_da_ficha(estado: EstadoAtendimento) -> PedidoDeForma | None:
    """A forma de pagamento da ficha (a mesma da `oferta` no ar), como o aceite a compara (spec
    077); None sem forma ou com entrada + cartao, que o cliente nao pergunta por uma palavra so."""
    pagamento = estado.ficha.pagamento
    forma = None if pagamento.tipo is None else _FORMA_DO_TIPO.get(pagamento.tipo)
    if forma is None:
        return None
    parcelas = pagamento.parcelas if forma is FormaPerguntada.CREDITO else None
    return PedidoDeForma(forma, parcelas)


def tom_da_resposta(estado: EstadoAtendimento) -> str | None:
    """O tom da resposta: o efetivo do turno; estado antigo (sem ele) cai no registro do cliente."""
    return estado.tom_resposta or estado.registro_cliente


def estilo_da_resposta(
    estado: EstadoAtendimento,
) -> tuple[FonteEstilo | None, Registro | None, PoliticaEmoji | None]:
    """O estilo do turno para as ferramentas: (fonte, tom, emoji); None onde nao ha (estado antigo
    ou valor invalido). O tom cai no registro do cliente, como `tom_da_resposta`."""
    return (
        _como(FonteEstilo, estado.fonte_estilo),
        _como(Registro, tom_da_resposta(estado)),
        _como(PoliticaEmoji, estado.emoji_resposta),
    )


def fatos_do_estado(estado: EstadoAtendimento) -> tuple[FatoCliente, ...]:
    """Os fatos sobre o cliente no tipo do dominio; item sem texto ou de tipo desconhecido sai."""
    return tuple(
        FatoCliente(tipo, texto)
        for fato in estado.fatos_cliente
        if (tipo := _como(TipoFato, fato.get("tipo"))) is not None and (texto := fato.get("texto"))
    )


def visita_marcada(estado: EstadoAtendimento) -> bool:
    """Ha uma visita a loja marcada e nao cancelada (spec 073)."""
    return estado.visita is not None and not estado.visita.get("cancelada", False)


def fatos_do_lead(estado: EstadoAtendimento) -> FatosDoLead:
    """Fatos para o kanban, derivados do estado (nunca decididos pelo LLM). A visita marcada conta
    como o cliente nas maos do vendedor (spec 073): o lead vai para "com o vendedor"."""
    interesse = estado.ficha.interesse
    return FatosDoLead(
        aparelho_definido=interesse.modelo is not None and interesse.capacidade is not None,
        estoque_consultado=estado.estoque_consultado,
        qualificado=pode_passar_preco(estado.ficha),
        handoff_realizado=(
            estado.handoff_solicitado or estado.acordo is not None or visita_marcada(estado)
        ),
    )


def aparelho_desejado(estado: EstadoAtendimento) -> str | None:
    """`iPhone 16 128GB` (ou so o modelo); None sem modelo na ficha."""
    i = estado.ficha.interesse
    if i.modelo is None:
        return None
    return f"{i.modelo.nome} {i.capacidade}" if i.capacidade is not None else i.modelo.nome


def chave_aparelho(estado: EstadoAtendimento) -> str | None:
    """`iPhone 15|256`: o aparelho confirmado no estoque (modelo e capacidade); None sem item."""
    i = estado.ficha.interesse
    if i.sku_estoque_confirmado is None or i.modelo is None or i.capacidade is None:
        return None
    return f"{i.modelo.nome}|{i.capacidade}"


def elogio_ja_feito(estado: EstadoAtendimento) -> bool:
    """A IA ja elogiou a escolha do aparelho que esta confirmado agora (spec 026)."""
    chave = chave_aparelho(estado)
    return chave is not None and chave == estado.elogiado


def descrever_troca(estado: EstadoAtendimento) -> str | None:
    """`iPhone 13 128GB`, "Sem aparelho na troca" ou None se ainda nao se sabe."""
    ficha = estado.ficha
    if ficha.tem_troca is None:
        return None
    if ficha.tem_troca is False:
        return "Sem aparelho na troca"
    u = ficha.usado
    if u.modelo is None:
        return "Aparelho usado (modelo ainda não informado)"
    return f"{u.modelo.nome} {u.capacidade}" if u.capacidade is not None else u.modelo.nome
