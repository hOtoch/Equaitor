"""Proximo passo do turno (spec 052, etapa 1): UM ponto do codigo escolhe o que a resposta persegue.

Caso real de 2026-12-17: a busca no estoque mandou "terminar com uma pergunta" (oferecer o modelo
parecido) e o gancho do nome mandou perguntar o nome; a IA juntou as duas ("Como posso te chamar e
quer conferir esse modelo?"). Cada regra do turno dava a sua ordem de pergunta, sem prioridade.

Agora ganchos e ferramentas devolvem `Candidato` (dado, nao texto) e so o `decidir` escolhe, numa
ordem de prioridade fixa e testada. O codigo decide O QUE perguntar; o LLM decide COMO escrever:
o `Objetivo` traz a pergunta-modelo no tom da loja (`perguntas.py`, spec 050) e das pendencias da
ficha (`pergunta_pendente.py`), e o LLM adapta as palavras sem mudar o assunto.

Spec 067 (EQ-521): alem do passo preferido, o `Objetivo` traz ate 2 `alternativas` entre os passos
livres (`PASSOS_LIVRES`: nao dependem um do outro). A IA le o cliente e escolhe a que encaixa; o
codigo continua mandando o preferido e travando o que tem ordem (preco, usado, escolha de opcao...).

Dominio puro: sem IO e sem importar a camada de aplicacao.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Final

from app.domain.aceite_da_pergunta import CapacidadePerguntada
from app.domain.estilo import EstiloTurno
from app.domain.ficha import Ficha, Pendencia, pendencias
from app.domain.perfil_atendimento import Ritmo
from app.domain.pergunta_pendente import NUNCA_PERGUNTADAS, pergunta_da_pendencia
from app.domain.perguntas import Pergunta, texto_da_pergunta
from app.domain.preferencia import CampoPreferencia
from app.domain.valores import Capacidade


class Passo(StrEnum):
    NOME = "nome"
    USO = "uso"
    ORCAMENTO = "orcamento"
    MARCA = "marca"
    OFERECER_EQUIVALENTE = "oferecer_equivalente"
    ACEITA_COR = "aceita_cor"
    MODELO = "modelo"
    CAPACIDADE = "capacidade"
    CONDICAO = "condicao"
    COR = "cor"
    ESCOLHER_OPCAO = "escolher_opcao"
    ACEITA_OPCAO_UNICA = "aceita_opcao_unica"  # "Serve pra você?", a loja só tem uma opção
    SEGUIR_COM_RECOMENDACAO = "seguir_com_recomendacao"
    DATA = "data"
    TROCA = "troca"
    USADO_MODELO = "usado_modelo"
    USADO_CAPACIDADE = "usado_capacidade"
    USADO_TELA = "usado_tela"
    USADO_TRASEIRA = "usado_traseira"
    USADO_CARCACA = "usado_carcaca"
    USADO_BATERIA = "usado_bateria"
    CONFIRMAR_LEITURA_IMAGEM = "confirmar_leitura_imagem"
    FOTO_NITIDA = "foto_nitida"
    PAGAMENTO_TIPO = "pagamento_tipo"
    PAGAMENTO_PARCELAS = "pagamento_parcelas"
    PAGAMENTO_ENTRADA = "pagamento_entrada"
    VALOR_CONCORRENTE = "valor_concorrente"
    ACEITA_OFERTA = "aceita_oferta"  # "Vamos prosseguir com essa oferta?", cor mais barata
    VER_UPGRADE = "ver_upgrade"
    FICHA_CORRETA = "ficha_correta"
    ENTREGA = "entrega"
    HORARIO_RETIRADA = "horario_retirada"
    HORARIO_VISITA = "horario_visita"  # spec 073: dia e hora da visita a loja
    DATA_RETORNO = "data_retorno"
    INDICAR = "indicar"
    NENHUM = "nenhum"


PASSOS_LIVRES: Final[frozenset[Passo]] = frozenset(
    {
        Passo.NOME,
        Passo.USO,
        Passo.DATA,
        Passo.CAPACIDADE,
        Passo.CONDICAO,
        Passo.COR,
        Passo.TROCA,
        Passo.PAGAMENTO_TIPO,
    }
)
"""Spec 067: passos que a IA pode perguntar em qualquer ordem entre si (so como preferido ou
alternativa; as travas de preco, troca e etapas do aparelho continuam valendo)."""

MAX_ALTERNATIVAS: Final = 2


class MotivoSemPergunta(StrEnum):
    AMEACA = "ameaca"
    HANDOFF = "handoff"
    ACORDO = "acordo"
    DESPEDIDA = "despedida"
    CONTRAPROPOSTA = "contraproposta"
    DOCUMENTO = "documento"  # ficha/fechamento literal
    PROPOSTA = "proposta"  # ficha completa: falta chamar a proposta (oferta do valor ou ficha)


_PROIBEM_PERGUNTA: Final = frozenset(
    {
        MotivoSemPergunta.AMEACA,
        MotivoSemPergunta.CONTRAPROPOSTA,
        MotivoSemPergunta.HANDOFF,
        MotivoSemPergunta.DOCUMENTO,
    }
)


@dataclass(frozen=True, slots=True)
class Candidato:
    """O que uma ferramenta ou gancho sabe sobre o proximo passo; so o `decidir` escolhe.

    `detalhe` (chaves conhecidas): `modelo` (oferecer o equivalente), `cor` (aceitar a cor),
    `cores` (lista "preto, azul, branco" da pergunta da cor), `opcoes`, `opcao` e `sku` (a unica
    opcao oferecida, com `pedido` = o modelo que o cliente pediu), `motivo="preco"` (a
    pergunta leva a justificativa "Para te passar o valor certinho, ...") e `pagamento=
    "vista_ou_simulacao"`. O resto vai so para o texto do objetivo.
    """

    passo: Passo
    origem: str  # "estoque", "desconto_pedido"... (rastro e testes)
    detalhe: Mapping[str, str] = field(default_factory=dict)
    motivo: MotivoSemPergunta | None = None  # so com passo NENHUM


class ModoResposta(StrEnum):
    """Spec 056: a 1a resposta sem nome e a abertura fixa do codigo (`domain/abertura`), entao os
    modos "fatos e nome" e "so cumprimento" (spec 052) sairam. Fica so o normal; o campo
    `Objetivo.modo` continua para o rastro e para quem o le."""

    NORMAL = "normal"


@dataclass(frozen=True, slots=True)
class SituacaoTurno:
    ficha: Ficha
    nome_conhecido: bool  # estado.nome_cliente ou primeiro_nome_do_perfil(...)
    nome_perguntado: bool
    ritmo: Ritmo  # da voz da loja; sem perfil = DIRETO
    uso_perguntado: bool
    pular: frozenset[Pendencia]  # assuntos ignorados (repeticao)
    formas_aceitas: tuple[str, ...]
    estilo: EstiloTurno | None  # tom/emoji da pergunta-modelo (spec 050)
    candidatos: tuple[Candidato, ...]
    adiado: Candidato | None = None
    """O passo que perdeu para o nome ou para o valor do concorrente num turno anterior: entra como
    o candidato mais antigo e volta quando nada mais novo disputa."""
    estoque_consultado: bool = False
    oferta_no_ar: bool = False
    """Spec 077: o valor foi oferecido e o cliente ainda vai dizer se segue com ele."""
    oferta_aceita: bool = False
    """Spec 077: o cliente aceitou o valor; falta a ficha."""
    ficha_mostrada: bool = False
    """Spec 077: a ficha desta proposta ja saiu; falta o cliente confirmar."""
    acordo: bool = False
    pedido_confirmado: bool = False
    pergunta_livre: bool = False
    """Spec 066: o cliente perguntou ou so comentou (nada novo na ficha), a resposta anterior da IA
    teve pergunta e o passo nao e o do preco travado: a pergunta do objetivo fica opcional."""
    preco_dito: bool = False
    """Spec 067: o preco ja saiu ao cliente neste atendimento; so entao a troca e o tipo de
    pagamento entram como alternativas."""
    visita_pedida: bool = False
    """Spec 073: o cliente quer ver o aparelho ou fechar na loja (`quer_ver_na_loja`); enquanto a
    visita nao esta marcada, o objetivo e combinar o dia e a hora dela."""
    visita_marcada: bool = False
    """A visita esta marcada (e nao cancelada): o objetivo e so responder o cliente."""
    dia_da_visita_dito: bool = False
    """O cliente ja disse o dia da visita: a pergunta passa a ser so a hora."""
    hora_visita_perguntada: bool = False
    """A hora da visita ja foi perguntada uma vez: com o dia dito, nao se pergunta de novo."""
    pedido_pendente: str | None = None
    """O que o cliente escreveu antes de dizer o nome, quando a 1a mensagem foi respondida so pela
    abertura (EQ-435): o objetivo do modelo diz o que ele ja escreveu, para a IA registrar antes de
    perguntar."""
    capacidade_perguntada: CapacidadePerguntada | None = None
    """Spec 078: a unica capacidade que o codigo mandou perguntar; enquanto a capacidade estiver em
    aberto, o passo `CAPACIDADE` pergunta se ela serve."""


@dataclass(frozen=True, slots=True)
class Alternativa:
    """Spec 067: um passo livre que a IA pode perguntar no lugar do preferido, com a pergunta-modelo
    no tom do turno."""

    passo: Passo
    pergunta_modelo: str


@dataclass(frozen=True, slots=True)
class Objetivo:
    passo: Passo
    modo: ModoResposta
    pergunta_modelo: str | None  # no tom do turno; None com NENHUM
    detalhe: Mapping[str, str]
    motivo: MotivoSemPergunta | None
    adiado: Candidato | None = None
    """O candidato que perdeu (para o nome, o concorrente...) e fica para o proximo turno; o turno
    o guarda no estado (`passo_adiado`). None quando nada ficou para depois."""
    consultar_estoque_antes: bool = False
    """Passo de estoque vindo da ficha com o estoque ainda nao consultado: o texto manda chamar
    `consultar_estoque` antes (orientacao de fluxo)."""

    pergunta_opcional: bool = False
    """Spec 066: a IA responde primeiro o que o cliente perguntou ou comentou e so faz a pergunta
    do passo se couber (so com passo diferente de `NENHUM`)."""

    alternativas: tuple[Alternativa, ...] = ()
    """Spec 067: ate `MAX_ALTERNATIVAS` passos livres que a IA pode perguntar no lugar do preferido
    (ver `alternativas_do_turno`); vazio com passo travado ou parada."""

    @property
    def cobra_pergunta(self) -> bool:
        return self.passo is not Passo.NENHUM and not self.pergunta_opcional

    @property
    def proibe_pergunta(self) -> bool:
        return self.passo is Passo.NENHUM and self.motivo in _PROIBEM_PERGUNTA


# --- pergunta-modelo: uma tabela so -----------------------------------------------------------

_DA_FICHA: Final[dict[Passo, Pendencia]] = {
    Passo.MODELO: Pendencia.APARELHO_MODELO,
    Passo.USADO_MODELO: Pendencia.USADO_MODELO,
    Passo.USADO_CAPACIDADE: Pendencia.USADO_CAPACIDADE,
    Passo.USADO_TELA: Pendencia.USADO_TELA,
    Passo.USADO_TRASEIRA: Pendencia.USADO_TRASEIRA,
    Passo.USADO_CARCACA: Pendencia.USADO_CARCACA,
    Passo.USADO_BATERIA: Pendencia.USADO_BATERIA,
    Passo.PAGAMENTO_PARCELAS: Pendencia.PAGAMENTO_PARCELAS,
    Passo.PAGAMENTO_ENTRADA: Pendencia.PAGAMENTO_ENTRADA,
}
"""Passos cuja pergunta e a frase pronta da pendencia (`pergunta_pendente`, sem tom proprio)."""

_COM_TOM: Final[dict[Passo, Pergunta]] = {
    Passo.USO: Pergunta.USO,
    Passo.CAPACIDADE: Pergunta.CAPACIDADE,
    Passo.CONDICAO: Pergunta.CONDICAO,
    Passo.COR: Pergunta.COR,
    Passo.DATA: Pergunta.DATA,
    Passo.TROCA: Pergunta.TROCA,
}
"""Passos cuja pergunta tem versao formal, neutra e descontraida (`perguntas.py`, spec 050)."""

_ESCOLHA_DA_OPCAO: Final = "Qual dessas opções prefere?"  # a mesma de `pergunta_pendente`
_SERVE_A_OPCAO_UNICA: Final = "Serve pra você?"
_SERVE_A_CAPACIDADE_UNICA: Final = "Essa capacidade serve pra você?"
_ACEITA_OUTRA_CAPACIDADE: Final = "Você aceita outra capacidade?"
_QUAL_CAPACIDADE: Final = "Qual capacidade você procura?"
_OUTRO_MODELO: Final = "Quer ver outro modelo?"
_FRASES_FIXAS: Final[dict[Passo, str]] = {
    Passo.NOME: "Como posso te chamar?",
    Passo.ORCAMENTO: "Qual valor você pretende investir?",
    Passo.MARCA: "Você tem preferência de marca?",
    Passo.SEGUIR_COM_RECOMENDACAO: "Posso seguir com essa recomendação?",
    Passo.CONFIRMAR_LEITURA_IMAGEM: "Confere essa leitura da imagem?",
    Passo.FOTO_NITIDA: "Consegue mandar outra foto, mais nítida?",
    Passo.VALOR_CONCORRENTE: "Qual valor você viu na outra loja?",
    Passo.ACEITA_OFERTA: "Vamos prosseguir com essa oferta?",
    Passo.VER_UPGRADE: "Quer ver a opção de upgrade?",
    Passo.FICHA_CORRETA: "Está tudo certo para eu confirmar seu pedido?",
    Passo.ENTREGA: "Prefere retirar na loja ou receber em casa?",
    Passo.HORARIO_RETIRADA: "Qual horário fica bom para você retirar?",
    Passo.HORARIO_VISITA: "Que dia e horário fica bom para você vir à loja?",
    Passo.DATA_RETORNO: "Quando posso voltar a falar com você?",
    Passo.INDICAR: "Você conhece alguém que também esteja procurando um aparelho?",
}
_NOME_FORMAL: Final = "Como posso lhe chamar?"
_HORA_DA_VISITA: Final = "Que horas fica bom para você?"  # o dia ja foi dito


def _cores_do_detalhe(detalhe: Mapping[str, str]) -> tuple[str, ...]:
    return tuple(c.strip() for c in detalhe.get("cores", "").split(",") if c.strip())


def _pergunta_modelo(passo: Passo, detalhe: Mapping[str, str], s: SituacaoTurno) -> str | None:
    """A pergunta-modelo do passo no tom do turno; None so no `NENHUM`."""
    if passo is Passo.NENHUM:
        return None
    if passo is Passo.HORARIO_RETIRADA and detalhe.get("opcoes"):
        # a ferramenta sugeriu dias e horarios: a pergunta e qual deles (eval real de 2026-12-17)
        return "Qual dessas opções fica melhor para você?"
    if passo is Passo.CAPACIDADE and detalhe.get("capacidade_unica"):
        if detalhe.get("recusada"):
            # sem saber qual ele quer, pergunta-se qual (PRD 078, regra 3)
            return _ACEITA_OUTRA_CAPACIDADE if detalhe.get("pedida") else _QUAL_CAPACIDADE
        if detalhe.get("fora"):  # a mensagem cita as duas: a pergunta diz qual delas
            return f"A de {detalhe['capacidade_unica']} serve pra você?"
        return _SERVE_A_CAPACIDADE_UNICA
    if passo is Passo.MODELO and detalhe.get(OUTRO_MODELO):
        return _OUTRO_MODELO
    estilo = s.estilo
    fonte, tom, emoji = (
        (estilo.fonte, estilo.tom, estilo.emoji) if estilo is not None else (None, None, None)
    )
    if passo in _COM_TOM:
        return texto_da_pergunta(
            _COM_TOM[passo],
            fonte=fonte,
            tom=tom,
            emoji=emoji,
            motivo=detalhe.get("motivo") == "preco",
            cores=_cores_do_detalhe(detalhe) if passo is Passo.COR else (),
        )
    if passo is Passo.NOME:
        formal = tom is not None and tom.value == "formal"
        return _NOME_FORMAL if formal else _FRASES_FIXAS[Passo.NOME]
    if passo is Passo.PAGAMENTO_TIPO:
        if detalhe.get("pagamento") == "vista_ou_simulacao":
            return texto_da_pergunta(Pergunta.PAGAMENTO, fonte=fonte, tom=tom, emoji=emoji)
        return pergunta_da_pendencia(Pendencia.PAGAMENTO_TIPO, formas_aceitas=s.formas_aceitas)
    if passo in _DA_FICHA:
        return pergunta_da_pendencia(_DA_FICHA[passo], formas_aceitas=s.formas_aceitas)
    if passo is Passo.ESCOLHER_OPCAO:
        return _ESCOLHA_DA_OPCAO
    if passo is Passo.ACEITA_OPCAO_UNICA:
        return _SERVE_A_OPCAO_UNICA
    if passo is Passo.HORARIO_VISITA and detalhe.get("dia_dito"):
        return _HORA_DA_VISITA
    if passo is Passo.OFERECER_EQUIVALENTE:
        modelo = detalhe.get("modelo")
        if modelo and (capacidade := detalhe.get("capacidade")):
            modelo = f"{modelo} de {capacidade}"  # spec 078: o parecido da recusa
        return f"Quer conferir o {modelo}?" if modelo else "Quer conferir esse modelo?"
    if passo is Passo.ACEITA_COR:
        cor = detalhe.get("cor")
        return f"Aceita a cor {cor}?" if cor else "Aceita outra cor?"
    return _FRASES_FIXAS[passo]


# --- decisor ----------------------------------------------------------------------------------

_PASSO_DA_PENDENCIA: Final[dict[Pendencia, Passo]] = {
    Pendencia.APARELHO_MODELO: Passo.MODELO,
    Pendencia.APARELHO_CAPACIDADE: Passo.CAPACIDADE,
    Pendencia.ESTOQUE_CONFIRMADO: Passo.COR,
    Pendencia.DATA_COMPRA: Passo.DATA,
    Pendencia.TEM_TROCA: Passo.TROCA,
    Pendencia.USADO_MODELO: Passo.USADO_MODELO,
    Pendencia.USADO_CAPACIDADE: Passo.USADO_CAPACIDADE,
    Pendencia.USADO_TELA: Passo.USADO_TELA,
    Pendencia.USADO_TRASEIRA: Passo.USADO_TRASEIRA,
    Pendencia.USADO_CARCACA: Passo.USADO_CARCACA,
    Pendencia.USADO_BATERIA: Passo.USADO_BATERIA,
    Pendencia.PAGAMENTO_TIPO: Passo.PAGAMENTO_TIPO,
    Pendencia.PAGAMENTO_PARCELAS: Passo.PAGAMENTO_PARCELAS,
    Pendencia.PAGAMENTO_ENTRADA: Passo.PAGAMENTO_ENTRADA,
}


def _capacidade_em_aberto(s: SituacaoTurno) -> CapacidadePerguntada | None:
    """A capacidade perguntada que ainda vale: o cliente nao a resolveu nem mudou de modelo."""
    p = s.capacidade_perguntada
    i = s.ficha.interesse
    if (
        p is None
        or i.capacidade is not None
        or CampoPreferencia.CAPACIDADE in i.sem_preferencia
        or i.sku_estoque_confirmado is not None
        or (i.modelo is not None and i.modelo.nome.casefold() != p.modelo.casefold())
    ):
        return None
    return p


OUTRO_MODELO: Final = "outro_modelo"
"""Marca no detalhe do `MODELO` (spec 078): ele recusou a unica capacidade deste modelo e tambem
nao aceita outra; o que resta e outro aparelho."""


def _motivo_de_fora(motivo: str) -> str:
    tipo, _, cor = motivo.partition(":")
    if tipo == "orcamento":
        return "passa do orçamento dele"
    if tipo == "cor_recusada" and cor:
        return f"só tem em {cor}, cor que ele não quer"
    return "não atende ao que ele pediu"


def texto_de_fora(fora: tuple[tuple[int, str], ...]) -> str:
    """ "a de 512GB passa do orcamento dele": o que a loja tem e ficou de fora, sem preco."""
    return "; ".join(f"a de {Capacidade(gb)} {_motivo_de_fora(motivo)}" for gb, motivo in fora)


def detalhe_da_capacidade(p: CapacidadePerguntada) -> dict[str, str]:
    """O que o objetivo leva da capacidade perguntada (nunca o preco do que ficou de fora)."""
    detalhe = {"capacidade_unica": str(Capacidade(p.capacidade_gb))}
    if p.fora:
        detalhe["fora"] = texto_de_fora(p.fora)
    if p.recusada:
        detalhe["recusada"] = "sim"
        if p.pedida_gb is not None:
            detalhe["pedida"] = str(Capacidade(p.pedida_gb))
            if p.oferecido:
                detalhe["oferecido"] = f"{p.oferecido} de {detalhe['pedida']}"
    return detalhe


def _objetivo(
    s: SituacaoTurno,
    passo: Passo,
    *,
    detalhe: Mapping[str, str] | None = None,
    motivo: MotivoSemPergunta | None = None,
    adiado: Candidato | None = None,
    da_ficha: bool = False,
) -> Objetivo:
    d = dict(detalhe or {})
    if passo is Passo.CAPACIDADE and (perguntada := _capacidade_em_aberto(s)):
        if perguntada.encerrada:  # venha de onde vier, a pergunta que ele ja negou nao volta
            passo, da_ficha = Passo.MODELO, False
            d = {OUTRO_MODELO: perguntada.modelo}
        else:
            d.update(detalhe_da_capacidade(perguntada))
    if passo is Passo.MODELO and s.pedido_pendente:
        d["ja_escreveu"] = s.pedido_pendente
    preferido = Objetivo(
        passo=passo,
        modo=ModoResposta.NORMAL,
        pergunta_modelo=_pergunta_modelo(passo, d, s),
        detalhe=d,
        motivo=motivo,
        adiado=adiado,
        pergunta_opcional=s.pergunta_livre and passo is not Passo.NENHUM,
        consultar_estoque_antes=(
            da_ficha and passo in _PASSOS_DE_ESTOQUE and not s.estoque_consultado
        ),
    )
    return replace(preferido, alternativas=alternativas_do_turno(s, preferido))


_PASSOS_DE_ESTOQUE: Final = frozenset(
    {Passo.CAPACIDADE, Passo.CONDICAO, Passo.COR, Passo.ESCOLHER_OPCAO}
)


def passo_da_pendencia(p: Pendencia, ficha: Ficha) -> Passo:
    """O passo que cobre a pendencia; com a cor ja dada (ou "tanto faz"), o que falta do estoque
    e escolher a opcao."""
    if p is Pendencia.ESTOQUE_CONFIRMADO:
        i = ficha.interesse
        if i.cor is not None or CampoPreferencia.COR in i.sem_preferencia:
            return Passo.ESCOLHER_OPCAO
    return _PASSO_DA_PENDENCIA[p]


def _primeira_pendencia(ficha: Ficha, pular: Collection[Pendencia]) -> Pendencia | None:
    return next(
        (p for p in pendencias(ficha) if p not in pular and p not in NUNCA_PERGUNTADAS), None
    )


def candidato_da_ficha(ficha: Ficha, origem: str) -> Candidato | None:
    """O candidato da primeira pendencia que vale perguntar; None com a ficha completa. E o que as
    ferramentas devolvem quando o proximo passo e so o que falta na ficha."""
    pendencia = _primeira_pendencia(ficha, ())
    return None if pendencia is None else Candidato(passo_da_pendencia(pendencia, ficha), origem)


_DA_PENDENCIA_DO_PASSO: Final[dict[Passo, Pendencia]] = {
    **_DA_FICHA,
    Passo.DATA: Pendencia.DATA_COMPRA,
    Passo.TROCA: Pendencia.TEM_TROCA,
    Passo.PAGAMENTO_TIPO: Pendencia.PAGAMENTO_TIPO,
}
"""Passos de pendencia: resolvidos quando a pendencia some de `pendencias(ficha)`."""


DUAS_CORES: Final = "duas_cores"
"""Marca no detalhe do `COR` (spec 077): a ficha ja tem aparelho, mas outra cor foi oferecida e o
cliente nao disse com qual fica. O aparelho confirmado nao resolve esse passo; quem sabe que a
duvida acabou e o turno (`montar_situacao`), que tira o candidato."""


def ja_resolvido(c: Candidato, ficha: Ficha) -> bool:
    """O candidato pergunta algo que a ficha ja responde (EQ-389, revisao do PR #490).

    Um passo adiado, ou um candidato de uma ferramenta anterior da mesma rodada, pode ter sido
    resolvido depois (o cliente escolheu a cor, a outra ferramenta gravou a capacidade...): voltar
    a perguntar o que ele acabou de dizer e pior que nao perguntar. Passos sem relacao com a ficha
    (`ACEITA_OFERTA`, `HORARIO_RETIRADA`, `FICHA_CORRETA`, `VALOR_CONCORRENTE`, `NENHUM`...) nunca
    contam como resolvidos."""
    i = ficha.interesse
    passo = c.passo
    if c.detalhe.get(DUAS_CORES):
        return False
    if passo in (Passo.COR, Passo.ESCOLHER_OPCAO):
        return i.sku_estoque_confirmado is not None
    if passo is Passo.CAPACIDADE:
        return i.capacidade is not None or CampoPreferencia.CAPACIDADE in i.sem_preferencia
    if passo is Passo.CONDICAO:
        return (
            i.condicao is not None
            or CampoPreferencia.CONDICAO in i.sem_preferencia
            or i.sku_estoque_confirmado is not None
        )
    if passo is Passo.OFERECER_EQUIVALENTE:
        # so cai quando o cliente escolheu OUTRO aparelho depois da oferta: nem o modelo pedido (o
        # consultar_estoque grava o iPhone conhecido antes de ver o estoque) nem o que ja estava na
        # ficha quando a oferta nasceu (`na_ficha`) contam como escolha. Sem `pedido` nao ha como
        # saber, e a oferta fica
        pedido = c.detalhe.get("pedido")
        if pedido is None or i.modelo is None:
            return False
        ja_sabidos = {pedido.casefold(), c.detalhe.get("na_ficha", "").casefold()}
        return i.modelo.nome.casefold() not in ja_sabidos
    if passo is Passo.ACEITA_OPCAO_UNICA:
        # cai quando o cliente aceitou (sku confirmado) ou foi para outro modelo (spec 059)
        pedido = c.detalhe.get("pedido")
        mudou = (
            pedido is not None
            and i.modelo is not None
            and i.modelo.nome.casefold() != (pedido.casefold())
        )
        return i.sku_estoque_confirmado is not None or mudou
    if passo is Passo.USO:
        return bool((ficha.uso or "").strip())
    if passo is Passo.ORCAMENTO:
        return ficha.orcamento_max is not None  # spec 060: quem ja disse o valor nao ouve de novo
    pendencia = _DA_PENDENCIA_DO_PASSO.get(passo)
    return pendencia is not None and pendencia not in pendencias(ficha)


def _quer_uso(s: SituacaoTurno) -> bool:
    """Ritmo consultivo, uso ainda nao dito nem perguntado e aparelho ainda nao escolhido."""
    return (
        s.ritmo is Ritmo.CONSULTIVO
        and not s.uso_perguntado
        and not (s.ficha.uso or "").strip()
        and s.ficha.interesse.sku_estoque_confirmado is None
    )


def _uso_antes(s: SituacaoTurno, candidato: Candidato) -> bool:
    """Spec 063 (EQ-490): o cliente ainda nao sabe o aparelho, entao o uso vem antes do orcamento
    ou da marca, em qualquer ritmo. Vale com candidato `ORCAMENTO` ou `MARCA` (menos o `ORCAMENTO`
    de origem `estoque`: o cliente sabia o modelo, a loja e que nao tem), ficha sem modelo e uso
    nem dito nem perguntado."""
    return (
        (
            candidato.passo is Passo.MARCA
            or (candidato.passo is Passo.ORCAMENTO and candidato.origem != "estoque")
        )
        and s.ficha.interesse.modelo is None
        and not (s.ficha.uso or "").strip()
        and not s.uso_perguntado
    )


_ORDEM_DAS_ALTERNATIVAS: Final = (
    Passo.CAPACIDADE,
    Passo.CONDICAO,
    Passo.COR,
    Passo.DATA,
    Passo.TROCA,
    Passo.PAGAMENTO_TIPO,
    Passo.USO,
    Passo.NOME,
)
"""A ordem natural dos passos livres (a mesma do `assunto_da_pergunta`): as etapas do aparelho, a
data, a troca e o pagamento (a ordem da ficha), o uso e, por ultimo, o nome."""

_ETAPAS_DO_APARELHO: Final = (Passo.CAPACIDADE, Passo.CONDICAO, Passo.COR)

_PENDENCIA_DO_LIVRE: Final[dict[Passo, Pendencia]] = {
    Passo.CAPACIDADE: Pendencia.APARELHO_CAPACIDADE,
    Passo.COR: Pendencia.ESTOQUE_CONFIRMADO,
    Passo.DATA: Pendencia.DATA_COMPRA,
    Passo.TROCA: Pendencia.TEM_TROCA,
    Passo.PAGAMENTO_TIPO: Pendencia.PAGAMENTO_TIPO,
}


def _livres_pendentes(s: SituacaoTurno) -> dict[Passo, Mapping[str, str]]:
    """Os passos livres que ainda valem uma pergunta neste turno, com o detalhe do candidato (a
    lista de cores, por exemplo). So UMA etapa do aparelho: a capacidade em aberto, ou a condicao
    ou a cor que o estoque trouxe neste turno."""
    ficha = s.ficha
    i = ficha.interesse
    em_aberto = set(pendencias(ficha))
    pendentes: dict[Passo, Mapping[str, str]] = {}
    if i.modelo is not None:
        if (
            i.capacidade is None
            and CampoPreferencia.CAPACIDADE not in i.sem_preferencia
            and i.sku_estoque_confirmado is None
        ):
            if _capacidade_em_aberto(s) is None:  # "qual?" com uma so nunca sai (spec 078)
                pendentes[Passo.CAPACIDADE] = {}
        else:
            do_estoque = [c for c in s.candidatos if c.passo in (Passo.CONDICAO, Passo.COR)]
            if do_estoque:
                pendentes[do_estoque[-1].passo] = do_estoque[-1].detalhe
        if Pendencia.DATA_COMPRA in em_aberto:
            pendentes[Passo.DATA] = {}
    if s.preco_dito:
        if Pendencia.TEM_TROCA in em_aberto:
            pendentes[Passo.TROCA] = {}
        if Pendencia.PAGAMENTO_TIPO in em_aberto:
            pendentes[Passo.PAGAMENTO_TIPO] = {}
    if _quer_uso(s):
        pendentes[Passo.USO] = {}
    if not s.nome_conhecido and not s.nome_perguntado:
        pendentes[Passo.NOME] = {}
    return {
        passo: detalhe
        for passo, detalhe in pendentes.items()
        if _PENDENCIA_DO_LIVRE.get(passo) not in s.pular
    }


def alternativas_do_turno(s: SituacaoTurno, preferido: Objetivo) -> tuple[Alternativa, ...]:
    """Spec 067: ate `MAX_ALTERNATIVAS` passos livres pendentes, na ordem natural, diferentes do
    preferido. Vazio quando o preferido nao e livre (usado, escolha de opcao, concorrente,
    paradas...), vem do preco travado (`detalhe["motivo"] == "preco"`), e a confirmacao da unica
    capacidade da loja (`detalhe["capacidade_unica"]`, spec 076: a IA fundia os dois assuntos numa
    pergunta) ou nao ha outro livre pendente.

    Regras: `NOME` (nao conhecido e nao perguntado); `USO` (as condicoes do uso de hoje:
    consultivo, nem dito nem perguntado, aparelho ainda nao escolhido); so a PROXIMA etapa do
    aparelho (nunca duas: com o preferido na etapa do aparelho, nenhuma outra entra); `DATA`
    (modelo conhecido, data em aberto); `TROCA` e `PAGAMENTO_TIPO` so com `preco_dito`. O que a
    ficha ja resolveu e os assuntos de `pular` ficam de fora.
    """
    if preferido.passo not in PASSOS_LIVRES or preferido.detalhe.get("motivo") == "preco":
        return ()
    if preferido.detalhe.get("capacidade_unica") or preferido.detalhe.get(DUAS_CORES):
        return ()
    s = replace(s, candidatos=tuple(c for c in s.candidatos if not ja_resolvido(c, s.ficha)))
    pendentes = _livres_pendentes(s)
    if preferido.passo in _ETAPAS_DO_APARELHO:
        pendentes = {p: d for p, d in pendentes.items() if p not in _ETAPAS_DO_APARELHO}
    alternativas: list[Alternativa] = []
    for passo in _ORDEM_DAS_ALTERNATIVAS:
        if passo not in pendentes or passo is preferido.passo:
            continue
        pergunta = _pergunta_modelo(passo, pendentes[passo], s)
        if pergunta is not None:
            alternativas.append(Alternativa(passo, pergunta))
    return tuple(alternativas[:MAX_ALTERNATIVAS])


def decidir(s: SituacaoTurno) -> Objetivo:
    """O passo do turno. A primeira regra que vale ganha:

    1. um candidato `NENHUM` (ameaca, handoff, acordo, despedida, contraproposta, documento);
    2. o valor do concorrente (o nome espera);
    2b. a visita a loja pedida (spec 073) e o pedido ainda nao confirmado: o dia e a hora da visita,
       ou nada a perguntar com a visita marcada (vence o uso, o ultimo candidato e a ficha);
    3. o uso antes do orcamento ou da marca, quando o cliente ainda nao sabe o aparelho (spec 063:
       o candidato `ORCAMENTO` ou `MARCA`, sem modelo na ficha, uso nem dito nem perguntado; o
       candidato fica adiado e volta no turno seguinte);
    4. o ultimo candidato das ferramentas e ganchos deste turno;
    5. o uso, no ritmo consultivo;
    6. o passo adiado de um turno anterior, ou a primeira pendencia da ficha (sem `pular` nem
       `NUNCA_PERGUNTADAS`);
    7. a ficha completa (spec 077, a oferta vem antes da ficha): com acordo ou pedido confirmado,
       `NENHUM` sem motivo; ficha mostrada, `FICHA_CORRETA`; oferta no ar sem aceite,
       `ACEITA_OFERTA`; oferta aceita ou ainda nao feita, `NENHUM` pedindo a proposta.

    Antes de tudo, cai o candidato (novo ou adiado) que a ficha ja resolveu (`ja_resolvido`).

    O candidato que perde para o nome ou para o concorrente volta no `Objetivo.adiado` (o turno o
    guarda): o atendimento segue de onde estava, sem perder o passo (caso 2026-12-17). O nome que
    ficou para depois (pela regra 2) ou que nunca foi perguntado volta no primeiro turno livre:
    sem candidato, quando haveria o uso, o passo adiado ou uma pendencia a perguntar. Nome ja
    perguntado nunca mais vira objetivo.
    """
    # o que a ficha ja resolveu nao e mais objetivo: nem o candidato novo nem o adiado
    s = replace(
        s,
        candidatos=tuple(c for c in s.candidatos if not ja_resolvido(c, s.ficha)),
        adiado=None if s.adiado is None or ja_resolvido(s.adiado, s.ficha) else s.adiado,
    )
    for c in s.candidatos:
        if c.passo is Passo.NENHUM:
            return _objetivo(s, Passo.NENHUM, detalhe=c.detalhe, motivo=c.motivo, adiado=s.adiado)
    # o ultimo candidato novo do turno que nao e parada nem o concorrente: o que pode perder
    novos = [c for c in s.candidatos if c.passo is not Passo.VALOR_CONCORRENTE]
    vencido = novos[-1] if novos else s.adiado
    for c in s.candidatos:
        if c.passo is Passo.VALOR_CONCORRENTE:
            return _objetivo(s, c.passo, detalhe=c.detalhe, adiado=vencido)
    if s.visita_pedida and not s.pedido_confirmado:
        return _objetivo_da_visita(s)
    pede_nome = not s.nome_conhecido and not s.nome_perguntado
    if s.candidatos:
        ultimo = s.candidatos[-1]
        if _uso_antes(s, ultimo):
            return _objetivo(s, Passo.USO, adiado=ultimo)
        return _objetivo(s, ultimo.passo, detalhe=ultimo.detalhe)
    pendencia = _primeira_pendencia(s.ficha, s.pular)
    uso = _quer_uso(s)
    if pede_nome and (uso or pendencia is not None or s.adiado is not None):
        return _objetivo(s, Passo.NOME, adiado=s.adiado)
    if uso:
        return _objetivo(s, Passo.USO, adiado=s.adiado)
    if s.adiado is not None:
        return _objetivo(s, s.adiado.passo, detalhe=s.adiado.detalhe)
    if pendencia is not None:
        return _objetivo(s, passo_da_pendencia(pendencia, s.ficha), da_ficha=True)
    return _ficha_completa(s)


def _objetivo_da_visita(s: SituacaoTurno) -> Objetivo:
    """Spec 073 (caso de 2026-12-21): o cliente quer ver o aparelho ou fechar na loja. O objetivo
    e o dia e a hora da visita, e isso vence o "serve pra voce?" e as pendencias da ficha (a venda
    se fecha na loja). Visita marcada, ou hora ja perguntada com o dia dito: nada a perguntar.

    EQ-562: o candidato `HORARIO_VISITA` e a `marcar_visita` pedindo nesta rodada a hora (que ela
    acabou de marcar como perguntada) ou outro horario (recusado): essa pergunta ainda sai, com o
    detalhe da ferramenta."""
    if s.visita_marcada:
        return _objetivo(s, Passo.NENHUM)
    da_ferramenta = [c for c in s.candidatos if c.passo is Passo.HORARIO_VISITA]
    if da_ferramenta:
        return _objetivo(s, Passo.HORARIO_VISITA, detalhe=da_ferramenta[-1].detalhe)
    if s.hora_visita_perguntada and s.dia_da_visita_dito:
        return _objetivo(s, Passo.NENHUM)
    detalhe = {"dia_dito": "sim"} if s.dia_da_visita_dito else None
    return _objetivo(s, Passo.HORARIO_VISITA, detalhe=detalhe)


def _ficha_completa(s: SituacaoTurno) -> Objetivo:
    """Regra 7: nada a perguntar da ficha. Com o acordo fechado ou o pedido confirmado, o fluxo
    segue pelas ferramentas de fechamento (nenhuma pergunta cobrada). Com a ficha mostrada, o
    objetivo e confirmar; com o valor oferecido e sem resposta, o aceite dele (spec 077); com o
    valor aceito, ou ainda nao oferecido, chamar a proposta."""
    if s.acordo or s.pedido_confirmado:
        return _objetivo(s, Passo.NENHUM)
    if s.ficha_mostrada:
        return _objetivo(s, Passo.FICHA_CORRETA)
    if s.oferta_no_ar and not s.oferta_aceita:
        return _objetivo(s, Passo.ACEITA_OFERTA)
    return _objetivo(s, Passo.NENHUM, motivo=MotivoSemPergunta.PROPOSTA)


# --- o texto que o LLM le ---------------------------------------------------------------------

_DESCRICAO: Final[dict[Passo, str]] = {
    Passo.NOME: "saber como chamar o cliente",
    Passo.USO: "saber para que o cliente vai usar o aparelho",
    Passo.ORCAMENTO: "saber quanto o cliente pretende investir",
    Passo.MARCA: "saber se o cliente tem preferência de marca",
    Passo.OFERECER_EQUIVALENTE: "oferecer o modelo equivalente que a loja tem",
    Passo.ACEITA_COR: "saber se o cliente aceita a cor disponível",
    Passo.MODELO: "saber qual aparelho o cliente procura",
    Passo.CAPACIDADE: "saber a capacidade de armazenamento que o cliente quer",
    Passo.CONDICAO: "saber se o cliente quer novo ou seminovo",
    Passo.COR: "saber qual cor o cliente prefere",
    Passo.ESCOLHER_OPCAO: "o cliente escolher entre as opções mostradas",
    Passo.ACEITA_OPCAO_UNICA: (
        "saber se a única opção que a loja tem serve ao cliente (ele ainda não escolheu nada)"
    ),
    Passo.SEGUIR_COM_RECOMENDACAO: "saber se o cliente quer seguir com a recomendação",
    Passo.DATA: "saber para quando o cliente pensa em comprar",
    Passo.TROCA: "saber se o cliente tem aparelho para dar na troca",
    Passo.USADO_MODELO: "saber o modelo do aparelho usado",
    Passo.USADO_CAPACIDADE: "saber a capacidade do aparelho usado",
    Passo.USADO_TELA: "saber o estado da tela do aparelho usado",
    Passo.USADO_TRASEIRA: "saber o estado do vidro traseiro do aparelho usado",
    Passo.USADO_CARCACA: "saber o estado da carcaça do aparelho usado",
    Passo.USADO_BATERIA: "saber a saúde da bateria do aparelho usado",
    Passo.CONFIRMAR_LEITURA_IMAGEM: "confirmar com o cliente o que foi lido na imagem",
    Passo.FOTO_NITIDA: "pedir uma foto mais nítida",
    Passo.PAGAMENTO_TIPO: "saber como o cliente prefere pagar",
    Passo.PAGAMENTO_PARCELAS: "saber em quantas parcelas o cliente quer pagar",
    Passo.PAGAMENTO_ENTRADA: "saber o valor da entrada",
    Passo.VALOR_CONCORRENTE: "saber o valor que o concorrente cobra",
    Passo.ACEITA_OFERTA: "saber se o cliente aceita a oferta",
    Passo.VER_UPGRADE: "saber se o cliente quer ver a opção de upgrade",
    Passo.FICHA_CORRETA: "o cliente confirmar que a ficha está correta",
    Passo.ENTREGA: "saber se o cliente retira na loja ou recebe em casa",
    Passo.HORARIO_RETIRADA: "combinar o horário da retirada",
    Passo.HORARIO_VISITA: "combinar o dia e o horário da visita à loja",
    Passo.DATA_RETORNO: "combinar quando voltar a falar com o cliente",
    Passo.INDICAR: "pedir a indicação de alguém",
}
_DESCRICAO_SEM_PERGUNTA: Final[dict[MotivoSemPergunta, str]] = {
    MotivoSemPergunta.AMEACA: "o cliente ameaçou ir embora: faça a contraproposta",
    MotivoSemPergunta.CONTRAPROPOSTA: "faça a contraproposta",
    MotivoSemPergunta.HANDOFF: "o vendedor foi chamado: avise o cliente",
    MotivoSemPergunta.DOCUMENTO: "o documento do pedido sai como está",
    MotivoSemPergunta.ACORDO: "o acordo está fechado",
    MotivoSemPergunta.PROPOSTA: (
        "a ficha está completa: chame calcular_proposta e envie a ficha de confirmação "
        "(ela já traz a pergunta), ou a oferta do valor, se for o que ela devolver"
    ),
    MotivoSemPergunta.DESPEDIDA: "o cliente está se despedindo: despeça-se sem puxar assunto novo",
}
PERGUNTA_OPCIONAL: Final = (
    "Responda primeiro o que o cliente perguntou ou comentou; a pergunta abaixo é opcional nesta "
    "resposta: faça-a só se couber."
)
_COMO_PERGUNTAR: Final = (
    "Pergunta (modelo; escreva-a ligada ao que você disse, com o motivo de perguntar, nas suas "
    "palavras e sem mudar o assunto): "
)
_COMO_PERGUNTAR_SEM_MOTIVO: Final = (
    "Pergunta (modelo; escreva-a ligada ao que você disse, nas suas palavras e sem mudar o "
    "assunto): "
)
_PASSOS_SEM_MOTIVO: Final = frozenset({Passo.COR, Passo.CAPACIDADE, Passo.CONDICAO})
"""Spec 076 (caso de 2026-12-22): para estas perguntas nao ha motivo natural, e pedir um fazia a
IA inventar ("para eu verificar as opcoes", depois de ja ter verificado)."""


_ANTES_DO_ESTOQUE: Final = (
    "Antes, chame consultar_estoque com o que o cliente já disse; a pergunta vem das opções que "
    "ela devolver."
)


def _detalhe_legivel(detalhe: Mapping[str, str]) -> str:
    itens = [
        f"{k}: {v}"
        for k, v in detalhe.items()
        if k
        not in {
            "motivo",
            "pagamento",
            "opcoes",
            "pedido",
            "na_ficha",
            "ja_escreveu",
            "dia_dito",
            "capacidade_unica",
            "fora",
            "recusada",
            "pedida",
            "oferecido",
            DUAS_CORES,
            OUTRO_MODELO,
        }
    ]
    return f" ({'; '.join(itens)})" if itens else ""


def _sobre_a_capacidade_unica(detalhe: Mapping[str, str]) -> str:
    """Spec 076 e 078: o que a IA le sobre a unica capacidade. So diz "a loja so tem" quando nada
    ficou de fora."""
    unica = detalhe["capacidade_unica"]
    fora = detalhe.get("fora")
    fim = "sem outra escolha na pergunta"
    if detalhe.get("recusada"):
        pedida = detalhe.get("pedida")
        porque = ""
        if fora:
            porque = f"; ficou de fora: {fora}. Diga isso, sem o preço do que ficou de fora"
        if oferecido := detalhe.get("oferecido"):
            porque += f"; já foi oferecido o {oferecido}: não ofereça de novo"
        elif pedida and not fora:
            porque = f"; não há a de {pedida} para oferecer, nem em aparelho parecido. Diga isso"
        veja = (
            "veja se aceita outra capacidade"
            if pedida
            else ("pergunte qual capacidade ele procura")
        )
        return f"ele não quis a de {unica}{porque}; {veja}, {fim}"
    if fora:
        return (
            f"para o que ele pediu, a opção é a de {unica}; ficou de fora: {fora}. Cite as duas, "
            f"sem o preço do que ficou de fora, e veja se a de {unica} serve, {fim}"
        )
    return f"a loja só tem a de {unica}: veja se serve, {fim}"


def _linhas_do_nenhum(o: Objetivo) -> Sequence[str]:
    if o.proibe_pergunta:
        assert o.motivo is not None
        return (
            f"OBJETIVO DO TURNO: {_DESCRICAO_SEM_PERGUNTA[o.motivo]}; "
            "não faça nenhuma pergunta nesta resposta.",
        )
    if o.motivo is MotivoSemPergunta.PROPOSTA:
        return (f"OBJETIVO DO TURNO: {_DESCRICAO_SEM_PERGUNTA[o.motivo]}.",)
    quando = f"{_DESCRICAO_SEM_PERGUNTA[o.motivo]}; " if o.motivo is not None else ""
    return (f"OBJETIVO DO TURNO: {quando}não há pergunta obrigatória.",)


_OU_ALTERNATIVA: Final = (
    "Ou, se encaixar melhor no que ele disse, pergunte sobre (UM assunto só, uma pergunta só "
    "nesta resposta): "
)


def _alternativas_em_texto(o: Objetivo) -> str:
    """Spec 067: as alternativas depois da pergunta do preferido; sem alternativas, nada (o texto
    fica igual ao de antes)."""
    if not o.alternativas:
        return ""
    itens = "; ".join(f'{_DESCRICAO[a.passo]}: "{a.pergunta_modelo}"' for a in o.alternativas)
    return f"\n{_OU_ALTERNATIVA}{itens}."


def texto_do_objetivo(o: Objetivo) -> str:
    """O bloco que o LLM le (mensagem de estado e resultado de ferramenta)."""
    if o.passo is Passo.NENHUM:
        return "\n".join(_linhas_do_nenhum(o))
    descricao = _DESCRICAO[o.passo]
    if o.detalhe.get("capacidade_unica"):
        descricao += f" ({_sobre_a_capacidade_unica(o.detalhe)})"
    if recusado := o.detalhe.get(OUTRO_MODELO):
        descricao = (
            f"saber se o cliente quer ver outro modelo (ele não quis o {recusado} na capacidade "
            "que há; não pergunte da capacidade de novo; se ele topar ou já tiver dito quanto quer "
            "gastar, chame recomendar_aparelho)"
        )
    cabeca = f"OBJETIVO DO TURNO: {descricao}{_detalhe_legivel(o.detalhe)}"
    if ja_escreveu := o.detalhe.get("ja_escreveu"):
        # EQ-435: o pedido da 1a mensagem (respondida so pela abertura) ainda nao foi registrado
        cabeca += (
            f" (ele já escreveu: «{ja_escreveu}»; registre o que ele disse com as ferramentas "
            "antes de perguntar)"
        )
    cabeca += "."
    if o.consultar_estoque_antes:
        cabeca += f"\n{_ANTES_DO_ESTOQUE}"
    if opcoes := o.detalhe.get("opcoes"):
        # as sugestoes vem da ferramenta (horarios, modelos): a IA oferece todas, sem escolher
        cabeca += (
            f"\nAs opções que a loja tem: {opcoes}. "
            "Ofereça todas estas opções, sem deixar nenhuma de fora."
        )
    opcional = f"\n{PERGUNTA_OPCIONAL}" if o.pergunta_opcional else ""
    como = _COMO_PERGUNTAR_SEM_MOTIVO if o.passo in _PASSOS_SEM_MOTIVO else _COMO_PERGUNTAR
    return f'{cabeca}{opcional}\n{como}"{o.pergunta_modelo}"{_alternativas_em_texto(o)}'
