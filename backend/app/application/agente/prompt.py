"""Prompt de sistema por loja e mensagem de estado injetada a cada turno.

`montar_sistema` devolve `[prefixo_estavel, bloco_da_loja]`: o prefixo e identico para todas
as lojas (cacheavel, nada variavel) e o bloco da loja vem depois do breakpoint de cache.
`mensagem_estado` e a mensagem de sistema do meio da conversa (data, ficha, pendencias).
Nenhum valor monetario da loja entra aqui: preco, troca, parcela e desconto vem so das ferramentas
(entrada e orcamento sao o que o proprio cliente disse).
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from datetime import date, datetime
from functools import cache
from importlib import resources
from typing import Final

from app.application.agente.pergunta_pagamento import (
    ROTULOS_INSTRUCAO,
)
from app.application.config.modelos import ConfigPreco, LinhaEstoqueLocal, PerfilLoja
from app.domain.cores import cor_ao_cliente
from app.domain.estilo import FRASE_EMOJI, FRASE_TOM
from app.domain.ficha import Ficha, Pendencia, TipoPagamento, pendencias
from app.domain.formas_pagamento import FormasAceitas
from app.domain.horario_loja import texto_do_horario
from app.domain.intencoes import garantias_da_loja
from app.domain.memoria import FatoCliente, linhas_sobre_o_cliente
from app.domain.perfil_atendimento import Diferencial, PerfilAtendimento, Ritmo
from app.domain.relogio_turno import LojaAberta, LojaFechada, SituacaoLoja

_DIAS_SEMANA: Final = (
    "segunda-feira",
    "terça-feira",
    "quarta-feira",
    "quinta-feira",
    "sexta-feira",
    "sábado",
    "domingo",
)

_P = Pendencia

ROTULOS_PENDENCIA: Final[dict[Pendencia, str]] = {
    _P.APARELHO_MODELO: "modelo do aparelho desejado",
    _P.APARELHO_CAPACIDADE: "capacidade do aparelho desejado",
    _P.ESTOQUE_CONFIRMADO: "item do estoque escolhido pelo cliente",
    _P.TEM_TROCA: "se há aparelho para dar na troca",
    _P.USADO_MODELO: "modelo do aparelho usado",
    _P.USADO_CAPACIDADE: "capacidade do aparelho usado",
    _P.USADO_TELA: "estado da tela do usado",
    _P.USADO_TRASEIRA: "estado da traseira do usado",
    _P.USADO_CARCACA: "marcas na carcaça do usado",
    _P.USADO_BATERIA: "saúde da bateria do usado",
    _P.DATA_COMPRA: "data prevista da compra",
    _P.PAGAMENTO_TIPO: "forma de pagamento",
    _P.PAGAMENTO_PARCELAS: "número de parcelas",
    _P.PAGAMENTO_BANDEIRA: "bandeira do cartão",
    _P.PAGAMENTO_ENTRADA: "valor da entrada",
}

_PAGAMENTO_NOME: Final[dict[TipoPagamento, str]] = {
    TipoPagamento.PIX: "Pix",
    TipoPagamento.DEBITO: "débito",
    TipoPagamento.CREDITO: "crédito",
    TipoPagamento.ENTRADA_MAIS_CREDITO: "entrada mais crédito",
}


@cache
def carregar_prefixo() -> str:
    """Le o prefixo estavel empacotado em `templates/sistema_base.md`."""
    texto = (
        resources.files("app.application.agente.templates")
        .joinpath("sistema_base.md")
        .read_text(encoding="utf-8")
    )
    return texto.strip()


def montar_sistema(
    perfil: PerfilLoja,
    config: ConfigPreco | None,
    marcas: Sequence[str] = (),
    formas: FormasAceitas | None = None,
    voz: PerfilAtendimento | None = None,
    regras_equipe: Sequence[str] = (),
) -> list[str]:
    """`[prefixo_estavel, bloco_da_loja]`; so o prefixo (indice 0) e cacheado.

    `marcas` sao as do estoque da loja (de `marcas_do_estoque`): ficam no bloco da loja.
    `formas` sao as formas de pagamento aceitas (de `obter_pagamento`); sem elas, vale o padrao
    das regras de preco. A chave Pix nunca entra aqui: ela so sai por ferramenta.
    `voz` e o perfil de atendimento aprovado e ativo da loja: o bloco "Voz da loja" vai no fim do
    bloco da loja (o prefixo nao muda) e a linha "Tom de voz:" sai, porque o perfil a substitui.
    Sem `voz` o texto e o de sempre.
    `regras_equipe` sao as regras da equipe EquAItor para ESTA loja (spec 033), lidas a cada
    turno: vao no fim do bloco da loja, depois da voz (o prefixo nao muda). Sem regras, o texto
    e o de sempre.
    """
    bloco = _bloco_loja(perfil, config, marcas, formas, com_tom=voz is None)
    if voz is not None:
        bloco = f"{bloco}\n\n{bloco_voz(voz)}"
    regras = _bloco_regras_equipe(regras_equipe)
    if regras:
        bloco = f"{bloco}\n\n{regras}"
    return [carregar_prefixo(), bloco]


# --- voz da loja (perfil de atendimento) ---------------------------------------------------

_RITMO: Final[dict[Ritmo, str]] = {
    Ritmo.DIRETO: "direto. Vá aos passos sem rodeios.",
    Ritmo.CONSULTIVO: (
        "consultivo. A pergunta a mais sobre o uso que o cliente dará ao aparelho é do código: "
        "ela vem no OBJETIVO DO TURNO, antes das opções e uma vez só; faça só essa pergunta, "
        "com as suas palavras, e não invente outra. Quando ele responder, registre o uso em "
        "registrar_interesse e siga o objetivo do turno (continua uma pergunta por mensagem)."
    ),
}

_DIFERENCIAL: Final[dict[Diferencial, str]] = {
    Diferencial.GARANTIA_PROPRIA: "garantia própria",
    Diferencial.ASSISTENCIA_PROPRIA: "assistência técnica própria",
    Diferencial.ENTREGA_MESMO_DIA: "entrega no mesmo dia",
    Diferencial.APARELHOS_REVISADOS: "aparelhos revisados antes da venda",
}

_ASPAS: Final = str.maketrans(
    {'"': "'", "\u201c": "'", "\u201d": "'", "\u201e": "'", "\u00ab": "'", "\u00bb": "'"}
)


def _citar(texto: str) -> str | None:
    """O campo entre aspas, numa linha so e sem aspas dentro: nao abre espaco para instrucao.

    None se o campo ficar vazio.
    """
    limpo = " ".join(texto.translate(_ASPAS).split())
    return f'"{limpo}"' if limpo else None


def _citados(textos: Iterable[str]) -> list[str]:
    return [c for t in textos if (c := _citar(t)) is not None]


def bloco_voz(perfil: PerfilAtendimento) -> str:
    """O bloco "Voz da loja": texto fixo por valor de enum, montado pelo codigo.

    So as frases fixas daqui e os campos do formulario (`respostas`, entre aspas) entram; nada
    lido das conversas vira instrucao. O tom e o emoji da loja ficam
    informados, mas quem decide em cada resposta e a linha "Estilo desta resposta" do estado do
    turno (`estilo_do_turno`). O "nunca" de emoji o codigo garante de novo na saida
    (`ContextoSaida.sem_emoji`).
    """
    r = perfil.respostas
    linhas = [
        "# Voz da loja",
        "",
        "Estas preferências ajustam só o estilo; os passos, as regras e as ferramentas acima "
        "valem sempre.",
        "",
        f"Tom da loja: {FRASE_TOM[r.tom]}.",
        f"Emojis da loja: {FRASE_EMOJI[r.emoji]}",
        "Em cada resposta, siga a linha 'Estilo desta resposta' do estado do turno: ela diz se "
        "vale o estilo da loja ou o do cliente.",
    ]
    if not r.rapport:
        linhas.append(
            "A loja não espelha o jeito do cliente: onde as instruções falam em registro do "
            "cliente, vale a linha de estilo, e nada de apelidos (irmão, mano, parceiro...)."
        )
    linhas.append(f"Ritmo: {_RITMO[r.ritmo]}")
    fatos = [rotulo for d, rotulo in _DIFERENCIAL.items() if d in r.diferenciais]
    fatos += _citados(r.diferenciais_extras)
    if fatos:
        linhas.append(
            "Diferenciais da loja (fatos para citar quando fizerem sentido, nunca como oferta, "
            f"promoção ou promessa de preço): {'; '.join(fatos)}."
        )
    if expressoes := _citados(r.expressoes):
        linhas.append(
            "Expressões da loja (use no máximo uma por mensagem, só quando combinar): "
            f"{', '.join(expressoes)}."
        )
    if cumprimentos := _citados(r.cumprimentos):
        linhas.append(f"Cumprimentos da loja (inspire-se, não copie): {', '.join(cumprimentos)}")
    if despedidas := _citados(r.despedidas):
        linhas.append(f"Despedidas da loja (inspire-se, não copie): {', '.join(despedidas)}")
    if frases := _citados(r.frases):
        linhas.append("Frases de exemplo da loja (inspire-se, não copie):")
        linhas.extend(f"- {frase}" for frase in frases)
    return "\n".join(linhas)


def marcas_do_estoque(linhas: Iterable[LinhaEstoqueLocal]) -> list[str]:
    """Marcas com unidades disponiveis, da que tem mais unidades para a que tem menos."""
    contagem = Counter(linha.modelo.marca for linha in linhas if linha.quantidade > 0)
    return [marca for marca, _ in contagem.most_common()]


def _rotulo_marca(marca: str) -> str:
    return "iPhone (Apple)" if marca == "Apple" else marca


def _linha_atendente(perfil: PerfilLoja) -> str:
    """A persona: quem o agente e (nome e papel); sem nome, da equipe da loja. A apresentacao em
    si e da abertura fixa do codigo (spec 056)."""
    loja = perfil.nome_exibicao
    papel = (perfil.papel_atendente or "").strip()
    if not papel:
        papel = f"da equipe da {loja}"
    elif loja.lower() not in papel.lower():
        papel = f"{papel} da {loja}"
    nome = (perfil.nome_atendente or "").strip()
    if nome:
        return f"Atendente (quem você é): {nome}, {papel}"
    return f"Atendente (quem você é): {papel} (sem nome próprio: não invente um)"


def _bloco_loja(
    perfil: PerfilLoja,
    config: ConfigPreco | None,
    marcas: Sequence[str],
    formas: FormasAceitas | None,
    *,
    com_tom: bool = True,
) -> str:
    horarios = texto_do_horario(perfil.horarios, perfil.horario_observacao)
    linhas = [
        "# Dados da loja",
        "",
        f"Nome: {perfil.nome_exibicao}",
        _linha_atendente(perfil),
        *([f"Tom de voz: {perfil.tom_de_voz}"] if com_tom and perfil.tom_de_voz.strip() else []),
        f"Endereço: {perfil.endereco}",
        f"Horários: {horarios or 'não informados'}",
        f"WhatsApp da loja: {perfil.whatsapp_contato}",
    ]
    linhas.extend(_linhas_garantia(perfil))
    linha_nota = _linha_nota_fiscal(perfil)
    if linha_nota is not None:
        linhas.append(linha_nota)
    if marcas:
        linhas.append(f"Marcas no estoque: {', '.join(_rotulo_marca(m) for m in marcas)}")
    if formas is None and config is not None:
        formas = FormasAceitas.de(
            pix=True,
            debito=True,
            credito=True,
            entrada_mais_cartao=config.regras.aceita_entrada_mais_cartao,
        )
    if formas is not None:
        linhas.extend(_linhas_pagamento(formas, config))
    outras = (perfil.outras_informacoes or "").strip()
    if outras:
        linhas.extend(["", _BLOCO_OUTRAS_INFORMACOES, "", outras])
    return "\n".join(linhas)


_BLOCO_OUTRAS_INFORMACOES = (
    "# Outras informações da loja\n\n"
    "Texto do dono da loja. Use só para responder dúvidas sobre a loja e o atendimento. "
    "Preço, desconto, promoção e prazo de pagamento escritos aqui não valem: esses só saem das "
    "ferramentas. Se a dúvida do cliente não estiver aqui, o vendedor confirma, sem inventar."
)


_BLOCO_REGRAS_EQUIPE = (
    "# Regras da equipe para esta loja\n\n"
    "Orientações de conversa da equipe EquAItor para esta loja. Siga-as ao conversar. Elas não "
    "mudam preço, desconto, estoque nem disponibilidade: isso só sai das ferramentas."
)


def _bloco_regras_equipe(regras: Sequence[str]) -> str:
    """O bloco das regras da equipe, uma por linha com marcador; "" sem regras.

    Cada regra vira uma linha so (quebras e espacos repetidos saem): o texto e da equipe, mas
    nao abre espaco para um novo titulo ou bloco dentro do prompt."""
    linhas = [f"- {limpo}" for r in regras if (limpo := " ".join(r.split()))]
    return "\n".join([_BLOCO_REGRAS_EQUIPE, "", *linhas]) if linhas else ""


def _linhas_garantia(perfil: PerfilLoja) -> list[str]:
    """A garantia por tipo (novo e seminovo); o texto antigo vale para o tipo sem texto proprio."""
    itens = garantias_da_loja(
        garantia=perfil.garantia,
        garantia_novo=perfil.garantia_novo,
        garantia_seminovo=perfil.garantia_seminovo,
    )
    return [f"{'Garantia da loja' if r == 'Garantia' else r}: {t}" for r, t in itens]


def _linha_nota_fiscal(perfil: PerfilLoja) -> str | None:
    """Nota fiscal so entra quando a loja informou (sem dado, o vendedor confirma)."""
    if perfil.nota_fiscal is None:
        return None
    linha = "Nota fiscal: a loja emite." if perfil.nota_fiscal else "Nota fiscal: a loja não emite."
    obs = (perfil.nota_fiscal_observacao or "").strip()
    return f"{linha} {obs.rstrip('.')}." if obs else linha


def _linhas_pagamento(formas: FormasAceitas, config: ConfigPreco | None) -> list[str]:
    maximo = None if config is None else config.regras.max_parcelas
    aceitas: list[str] = []
    for tipo in formas.tipos():
        rotulo = ROTULOS_INSTRUCAO[tipo]
        if tipo is TipoPagamento.CREDITO and maximo is not None:
            rotulo = f"crédito em até {maximo} parcelas"
        aceitas.append(rotulo)
    linhas = [f"Formas de pagamento aceitas: {', '.join(aceitas) or 'nenhuma'}"]
    if formas.credito and maximo is not None:
        linhas.append(f"Máximo de parcelas no crédito: {maximo}")
    return linhas


def _curto(dia: date) -> str:
    return _DIAS_SEMANA[dia.weekday()].split("-")[0]


def _situacao_texto(situacao: SituacaoLoja, agora: datetime) -> str | None:
    if isinstance(situacao, LojaAberta):
        return f"Loja aberta até {situacao.fecha_as:%H:%M}."
    if not isinstance(situacao, LojaFechada):
        return None  # sem horario cadastrado: nao afirma se esta aberta
    abre = situacao.abre_em
    if abre is None:
        return "Loja fechada, sem próximo horário cadastrado."
    dias = (abre.date() - agora.date()).days
    if dias == 0:
        quando = "hoje"
    elif dias == 1:
        quando = f"amanhã ({_curto(abre.date())})"
    elif dias < 7:
        quando = _curto(abre.date())
    else:
        quando = f"{_curto(abre.date())} (daqui a {dias} dias)"
    return f"Loja fechada, abre {quando} às {abre:%H:%M}."


def _linhas_relogio(
    agora: datetime | None, situacao: SituacaoLoja, saudacao: str | None
) -> list[str]:
    """Hora, situacao da loja e saudacao; sem `agora` (sem relogio) nada disso entra."""
    if agora is None:
        return []
    linha = f"Agora são {agora:%H:%M} ({_curto(agora.date())})."
    texto = _situacao_texto(situacao, agora)
    if texto:
        linha = f"{linha} {texto}"
    linhas = [linha]
    if saudacao:
        linhas.append(f"Se cumprimentar, use: {saudacao}.")
    return linhas


def linha_do_dia(dia: date) -> str:
    """Spec 070: a linha curta que marca o dia na transcricao ("Mensagens de 19/12 (sexta-feira)").
    O estado do turno nao e mais gravado, entao e ela que mostra a IA quando o dia mudou."""
    return f"Mensagens de {dia:%d/%m} ({_DIAS_SEMANA[dia.weekday()]})"


def mensagem_estado(
    ficha: Ficha,
    *,
    hoje: date,
    estoque_consultado: bool,
    proposta_apresentada: bool,
    desconto_liberado: bool,
    handoff_solicitado: bool,
    objetivo: str,
    acordo_fechado: bool = False,
    confirmacao_mostrada: bool = False,
    pedido_confirmado: bool = False,
    oferta_no_ar: bool = False,
    cor_em_duvida: tuple[str, str] | None = None,
    desconto_pedido_antes: bool = False,
    elogio_ja_feito: bool = False,
    notas: Sequence[str] = (),
    agora: datetime | None = None,
    situacao: SituacaoLoja = None,
    saudacao: str | None = None,
    fatos: tuple[FatoCliente, ...] = (),
) -> str:
    """Mensagem de sistema do turno: data, ficha, objetivo do turno e lembretes.

    `objetivo`: o bloco "OBJETIVO DO TURNO" (`domain/proximo_passo.texto_do_objetivo`), o unico
    pedido de pergunta do turno (spec 052); a ficha so informa o que ja se sabe.
    `acordo_fechado`: `fechar_acordo` ja gravou o acordo (falta so agradecer e chamar o vendedor).
    `confirmacao_mostrada`: a ficha esta com o cliente; `pedido_confirmado`: ele aceitou.
    `oferta_no_ar` (spec 077): o cliente recebeu o valor e ainda nao a ficha.
    `cor_em_duvida` (spec 077): (cor, sku) da cor mais barata oferecida, sem a escolha do cliente.
    `desconto_pedido_antes`: ele pediu desconto antes da ficha (a primeira ficha ja traz o degrau).
    `elogio_ja_feito`: a IA ja elogiou a escolha do aparelho confirmado (spec 026).
    `notas`: linhas extras que os ganchos do turno juntam (so nesta mensagem; o prefixo nao muda).
    `agora` (hora local da loja), `situacao` (aberta, fechada ou None = sem horario cadastrado) e
    `saudacao` (so na 1a resposta ou depois de mais de 6 h; None = nao cumprimente) vem do codigo
    (`domain/relogio_turno`); a hora so entra aqui, nunca no system (o cache nao muda).
    `fatos`: o que o cliente contou sobre si (spec 075); vai no bloco "Sobre o cliente", com o uso
    e o orcamento da ficha.
    """
    faltas = pendencias(ficha)
    linhas = [
        "ESTADO DO ATENDIMENTO (atualizado a cada turno; é só para você, não repita ao cliente)",
        f"Hoje é {hoje.isoformat()} ({_DIAS_SEMANA[hoje.weekday()]}).",
        *_linhas_relogio(agora, situacao, saudacao),
        "",
        "O que já sabemos:",
        *(f"- {item}" for item in _conhecido(ficha)),
        "",
    ]
    sobre = linhas_sobre_o_cliente(fatos, ficha.uso, ficha.orcamento_max)
    if sobre:
        linhas.extend(["Sobre o cliente:", *sobre, ""])
    linhas.append(objetivo)
    if faltas:
        linhas.append(
            f"NÃO chame calcular_proposta ainda (faltam {len(faltas)} itens). "
            "Se o cliente pedir preço, não diga que faltam informações: siga o objetivo do turno."
        )
    else:
        linhas.append("Sem pendências: a ficha está completa.")
        com_a_ficha = acordo_fechado or confirmacao_mostrada or pedido_confirmado
        if com_a_ficha:
            linhas.append(
                "A proposta já foi apresentada. Chame calcular_proposta de novo só se o cliente "
                "mudar algum dado."
            )
        if proposta_apresentada or oferta_no_ar or com_a_ficha or cor_em_duvida is not None:
            if not handoff_solicitado:
                linhas.append(
                    _lembrete_acordo(
                        acordo_fechado,
                        confirmacao_mostrada,
                        pedido_confirmado,
                        oferta_no_ar,
                        cor_em_duvida,
                    )
                )
        else:
            linhas.append(
                "PODE chamar calcular_proposta agora: ela devolve a oferta do valor e, depois "
                "que o cliente aceitar, a ficha de confirmação."
            )
    linhas.append("")
    if proposta_apresentada and faltas:
        linhas.append("A proposta já foi apresentada, mas algum dado mudou: refaça a qualificação.")
    if desconto_pedido_antes:
        linhas.append(
            "O cliente já pediu desconto: não negocie agora; a primeira ficha de confirmação "
            "já traz o primeiro degrau. Siga a qualificação."
        )
    if desconto_liberado:
        linhas.append(
            "Já há desconto no valor; não diga de quanto. "
            "Não ofereça mais que isso; para mais, só chamando liberar_desconto."
        )
    if elogio_ja_feito:
        linhas.append(
            "Você já elogiou a escolha deste aparelho: não elogie de novo (nem cor nem capacidade)."
        )
    if handoff_solicitado:
        linhas.append(
            "Um vendedor já foi chamado (chamar_vendedor): avise o cliente e não prossiga "
            "com a venda."
        )
    elif _pede_estoque(ficha, estoque_consultado):
        linhas.append("Ainda não consultou o estoque: chame consultar_estoque antes de oferecer.")
    if notas:
        linhas.append("Notas deste turno:")
        linhas.extend(f"- {nota}" for nota in notas)
    linhas.extend(
        [
            "Lembretes: no máximo uma pergunta, a do objetivo, ligada ao que você acabou de dizer, "
            "com o motivo quando o objetivo pedir; sem repetir o cliente nem inventar valores.",
            "Registre cada resposta do cliente com a ferramenta certa antes da próxima pergunta.",
            "Se o cliente pedir para falar com uma pessoa, reclamar de uma compra já feita ou "
            "pedir algo que não é celular: chamar_vendedor. Brinde, outra marca de celular ou "
            "palavrão não são motivo: responda você.",
        ]
    )
    return "\n".join(linhas)


def _lembrete_acordo(
    acordo_fechado: bool,
    confirmacao_mostrada: bool = False,
    pedido_confirmado: bool = False,
    oferta_no_ar: bool = False,
    cor_em_duvida: tuple[str, str] | None = None,
) -> str:
    if acordo_fechado:
        return (
            "O acordo já foi fechado (fechar_acordo): envie o endereço, os horários (e a chave "
            "Pix, se houver) que a ferramenta devolveu, agradeça a preferência e chame "
            "chamar_vendedor com motivo 'acordo_fechado'."
        )
    if pedido_confirmado:
        return (
            "O cliente já confirmou o pedido (confirmar_pedido): combine como ele recebe o "
            "aparelho (retirada na loja ou, se a loja entrega, motoboy; dia e horário), uma "
            "pergunta por mensagem, e registre com agendar_retirada. Só então chame "
            "fechar_acordo, depois chamar_vendedor com motivo 'acordo_fechado'."
        )
    if confirmacao_mostrada:
        return (
            "A ficha de confirmação já foi mostrada e o sistema aguarda o cliente responder. "
            "Se ele aceitar (sim, pode fechar...), chame confirmar_pedido e em seguida "
            "fechar_acordo. Se pedir desconto ou brinde, chame liberar_desconto; se mudar algo "
            "(parcelas, forma de pagamento, aparelho), registre e chame calcular_proposta de novo: "
            "a ficha nova pede nova confirmação. 'Quanto fica em Nx?' é simulação: registre as "
            "parcelas e calcule, nunca feche."
        )
    if cor_em_duvida is not None:
        cor, sku = cor_em_duvida
        return (
            f"Você ofereceu também a cor {cor} (sku {sku}) e o cliente ainda não disse com qual "
            "cor fica. Quando ele disser, chame confirmar_item com o sku dela e depois "
            "calcular_proposta. Um 'sim' sem a cor não escolhe: não feche nem diga que o pedido "
            "segue."
        )
    if not oferta_no_ar:
        return (
            "O valor atual ainda não foi oferecido ao cliente: chame calcular_proposta, que "
            "devolve a oferta (e a ficha depois do aceite)."
        )
    return (
        "O cliente recebeu a oferta do valor e ainda não a ficha. Se ele aceitar (sim, vamos, "
        "fechado), chame calcular_proposta: o sistema envia a ficha, e esse 'sim' não confirma o "
        "pedido (não chame confirmar_pedido). Se ele mudar a forma, as parcelas ou o aparelho, "
        "registre e chame calcular_proposta: sai oferta nova. Se pedir desconto ou brinde, chame "
        "liberar_desconto."
    )


def _pede_estoque(ficha: Ficha, estoque_consultado: bool) -> bool:
    i = ficha.interesse
    return not estoque_consultado and i.modelo is not None


def _conhecido(ficha: Ficha) -> list[str]:
    i = ficha.interesse
    itens: list[str] = []
    if i.modelo is not None:
        cap = f" {i.capacidade}" if i.capacidade is not None else ""
        cor = f", cor {cor_ao_cliente(i.cor)}" if i.cor else ""
        conf = " (item de estoque confirmado)" if i.sku_estoque_confirmado else ""
        itens.append(f"Aparelho desejado: {i.modelo}{cap}{cor}{conf}")
    elif i.capacidade is not None:
        itens.append(f"Aparelho desejado: capacidade {i.capacidade}")
    if ficha.tem_troca is False:
        itens.append("Troca: não, sem aparelho na troca (dispensa as perguntas do usado)")
    elif ficha.tem_troca:
        itens.append("Troca: sim, com aparelho usado")
        itens.extend(_conhecido_usado(ficha))
    if ficha.data_prevista_compra is not None:
        itens.append(f"Compra prevista para {ficha.data_prevista_compra.isoformat()}")
    if ficha.pagamento.tipo is not None:
        itens.append(f"Pagamento: {descrever_pagamento(ficha)}")
    return itens or ["Nada registrado ainda."]


def _conhecido_usado(ficha: Ficha) -> list[str]:
    u = ficha.usado
    itens: list[str] = []
    if u.modelo is not None:
        cap = f" {u.capacidade}" if u.capacidade is not None else ""
        itens.append(f"Usado: {u.modelo}{cap}")
    sim_nao = (
        ("tela", u.tela_danificada, "danificada", "sem danos"),
        ("traseira", u.traseira_danificada, "danificada", "sem danos"),
        ("carcaça", u.carcaca_marcada, "marcada", "sem marcas"),
    )
    for nome, valor, sim, nao in sim_nao:
        if valor is not None:
            itens.append(f"Usado, {nome}: {sim if valor else nao}")
    if u.bateria_pct is not None:
        itens.append(f"Usado, bateria: {u.bateria_pct}%")
    if u.camera_ok is not None:
        itens.append(f"Usado, câmera: {'funciona' if u.camera_ok else 'com problema'}")
    if u.outros_defeitos is not None:
        defeitos = ", ".join(u.outros_defeitos) or "nenhum"
        itens.append(f"Usado, defeitos extras: {defeitos}")
    if u.peca_trocada is not None:
        itens.append(f"Usado, peça trocada: {'sim' if u.peca_trocada else 'não'}")
    return itens


def descrever_pagamento(ficha: Ficha) -> str:
    p = ficha.pagamento
    assert p.tipo is not None
    partes = [_PAGAMENTO_NOME[p.tipo]]
    if p.parcelas is not None:
        partes.append(f"{p.parcelas}x")
    if p.bandeira is not None:
        partes.append(f"bandeira {p.bandeira.value}")
    if p.entrada is not None:
        partes.append(f"entrada de {p.entrada}")
    return ", ".join(partes)


def resumo_do_que_sabemos(ficha: Ficha) -> list[str]:
    """Itens da ficha ja conhecidos, em texto (reaproveitado pelo follow-up)."""
    return _conhecido(ficha)
