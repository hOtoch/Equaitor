"""Repeticao de perguntas: assunto das perguntas da IA e se o cliente respondeu (regras puras).

Spec 010: a mesma pergunta nunca sai em duas respostas seguidas. Se a IA perguntou X e o cliente
nao respondeu, a resposta seguinte nao pergunta X de novo: a loja assume um padrao e avanca. O
reconhecimento e por assunto (capacidade, cor, ...), nao por texto exato, e so olha as frases
com "?" da resposta da IA. Pergunta fora dos assuntos ("posso ajudar em mais algo?") nao conta.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Collection, Sequence
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from app.domain.aceite import MARCADORES_DE_RESPOSTA, afirmacao_curta
from app.domain.estoque import Condicao
from app.domain.evidencia import Assunto, afirma_troca, fala_cita
from app.domain.preco_aparelho import pede_preco
from app.domain.preferencia import CampoPreferencia


def _normalizar(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


class AssuntoPergunta(StrEnum):
    CAPACIDADE = "capacidade"
    CONDICAO = "condicao"
    """"Novo ou seminovo?" (spec 037)."""
    COR = "cor"
    ORCAMENTO = "orcamento"
    DATA = "data"
    PAGAMENTO = "pagamento"
    PARCELAS = "parcelas"
    TROCA = "troca"
    ESTADO_USADO = "estado_usado"
    RETIRADA = "retirada"


_FRASE = re.compile(r"[^.!?\n]*\?")

_NA_PERGUNTA: dict[AssuntoPergunta, re.Pattern[str]] = {
    AssuntoPergunta.CAPACIDADE: re.compile(
        r"capacidade|armazenamento|memoria|\bgb\b|\bgigas?\b|\btera\b|\b(64|128|256|512)\b"
    ),
    AssuntoPergunta.CONDICAO: re.compile(r"\bseminov\w*|\bnov[oa]s? ou\b|\bou (o |a )?nov[oa]\b"),
    AssuntoPergunta.COR: re.compile(r"\bcor(es)?\b"),
    AssuntoPergunta.ORCAMENTO: re.compile(
        r"orcamento|invest|gastar|budget|faixa de (valor|preco)|valor (maximo|em mente)|"
        r"quanto.{0,25}\b(pagar|gastar|investir)"
    ),
    AssuntoPergunta.DATA: re.compile(r"\b(quando|data|que dia|prazo|pra quando|para quando)\b"),
    AssuntoPergunta.PAGAMENTO: re.compile(
        r"\b(pagar|pagamento|pix|debito|credito|cartao|a vista|forma de pag\w*)\b"
    ),
    AssuntoPergunta.PARCELAS: re.compile(r"\b(vezes|parcel\w*)\b"),
    AssuntoPergunta.TROCA: re.compile(r"troc|usad|aparelho (para|pra) dar|dar (o|um|seu)"),
    AssuntoPergunta.ESTADO_USADO: re.compile(
        r"\b(tela|bateria|arranh\w*|risc\w*|trinc\w*|amassad\w*|saude|condicao|condicoes|"
        r"estado do (seu|aparelho|usado|iphone))\b"
    ),
    AssuntoPergunta.RETIRADA: re.compile(
        r"retirar|retirada|buscar|\bhorario\b|que horas|passar na loja|vir (na|a) loja|"
        r"ir (na|a) loja"
    ),
}

CAMPO_DO_ASSUNTO: dict[AssuntoPergunta, CampoPreferencia] = {
    AssuntoPergunta.CAPACIDADE: CampoPreferencia.CAPACIDADE,
    AssuntoPergunta.CONDICAO: CampoPreferencia.CONDICAO,
    AssuntoPergunta.COR: CampoPreferencia.COR,
}
"""Assuntos que nao travam o preco: ignorados, viram "sem preferencia" e vale a mais cara."""

_FORMA_DE_PAGAR = re.compile(r"\b(pix|debito|credito|cartao|a vista|forma de pag\w*)\b")

_SEM_PREFERENCIA = re.compile(
    r"^\W*(?:tambem\s+|ainda\s+)?(nao|nenhum|nenhuma|nada)\b|"
    r"\b(tanto faz|qualquer (um|uma|uns|cor|capacidade|valor|modelo|dia|hora|horario)|"
    r"nao (sei|importa|tenho|quero|vou|faz diferenca)|indiferente|sem preferencia|"
    r"pode ser qualquer)\b"
)

"""A negativa vale no comeco da fala, tambem como "tambem nao" (caso de 2026-12-07, revisao do PR
#309: "tambem nao, mas me fale o valor..." respondeu a pergunta do vidro traseiro)."""

_PALAVRA_AFIRMATIVA = (
    rf"({MARCADORES_DE_RESPOSTA}|s|tem|exato|pode|ser|ok|okay|blz|beleza|certo|"
    r"certinh[oa]|mesmo|ta|esta|senhora?)"
)
_AFIRMATIVA = re.compile(rf"^\W*{_PALAVRA_AFIRMATIVA}(\W+{_PALAVRA_AFIRMATIVA})*\W*$")
"""Resposta a pergunta de sim/nao ("A tela esta trincada?" -> "sim"; "Pode ser o preto?" ->
"pode ser"): vale para qualquer assunto, como a negativa de `_SEM_PREFERENCIA`. So a fala inteira
afirmativa conta: "tem desconto no pix?" e outra pergunta, nao resposta (revisao do PR #241). As
formas de dizer "sim" que sao a mensagem inteira vem de `domain/aceite` (spec 076)."""

_CAPACIDADE = re.compile(
    r"\b(64|128|256|512)(?!\d)|\b\d ?(tb|tera)\b|\b\d{2,4} ?(gb|gigas?|giga)\b"
)
_NOME_DE_COR = (
    r"\b(preto|preta|black|branc[oa]|white|azul|vermelh[oa]|verde|rosa|amarel[oa]|ro[xs]o|"
    r"roxa|lilas|laranja|cinza|prata|dourad[oa]|grafite|titanio|natural|deserto|"
    r"meia.noite|estelar|midnight|starlight|ultramarino|teal)\b"
)
_COR = re.compile(rf"{_NOME_DE_COR}|\bcor\b")
_CONDICAO = re.compile(r"\b(novo|nova|novos|seminov\w*|usad[oa]s?|lacrad[oa])\b")
_VALOR = re.compile(
    r"r\$ ?\d|\b\d+([.,]\d+)? ?(mil|k)\b|\b\d{1,3}(\.\d{3})+\b|\b\d{4,6}\b|\b\d+ ?reais\b"
)
_ESTADO_USADO = re.compile(
    r"\b(tela|bateria|saude|arranh\w*|risc\w*|trinc\w*|amassad\w*|quebrad\w*|detalhes?|"
    r"perfeit[oa]|impecavel|conservad\w*|novinh[oa]|zerad[oa]|inteir[oa]|intact[oa]|normal|ok)\b|"
    r"\b\d{2,3} ?%|\b(com|em|ta|esta)\W+\d{2,3}\b|^\W*\d{2,3}\W*$"
)
"""Numero solto so vale como bateria ("87", "87%", "esta com 85"): "iPhone 13" e "o de 128" nao."""
_HORA = re.compile(r"\b\d{1,2} ?(h|hs|hrs?|horas?)\b|\b\d{1,2}:\d{2}\b|\b(manha|tarde|noite)\b")
_DIA = re.compile(r"\b(retir\w+|busc\w+|passo|vou (ai|la|passar)|ja ja)\b")


def assuntos_da_resposta(texto: str) -> tuple[AssuntoPergunta, ...]:
    """Assuntos das frases terminadas em '?' (sem repetir, na ordem em que aparecem)."""
    achados: list[AssuntoPergunta] = []
    for frase in _FRASE.findall(_normalizar(texto)):
        for assunto in _assuntos_da_frase(frase):
            if assunto not in achados:
                achados.append(assunto)
    return tuple(achados)


def _assuntos_da_frase(frase: str) -> list[AssuntoPergunta]:
    achados = {a for a, p in _NA_PERGUNTA.items() if p.search(frase)}
    # A mesma palavra puxa dois assuntos: fica o mais especifico da frase.
    if AssuntoPergunta.ESTADO_USADO in achados:
        achados.discard(AssuntoPergunta.TROCA)
    if AssuntoPergunta.RETIRADA in achados:
        achados.discard(AssuntoPergunta.DATA)
    if AssuntoPergunta.ORCAMENTO in achados:
        achados.discard(AssuntoPergunta.PAGAMENTO)
    if AssuntoPergunta.PARCELAS in achados and not _FORMA_DE_PAGAR.search(frase):
        achados.discard(AssuntoPergunta.PAGAMENTO)
    return [a for a in AssuntoPergunta if a in achados]


_VERBO_DE_ESCOLHA = re.compile(
    r"\b(quero|queria|prefiro|pode ser|vou (de|no|na|com|levar|querer)|fico com|ficar com|"
    r"levo|vou levar|manda|fecha|bora)\b"
)
_PALAVRA_DE_PERGUNTA = re.compile(
    r"\b(quanto|quantos|quanta|quantas|qual|quais|como|onde|quando|tem|temos|tinha|existe|"
    r"porque|por que|o que)\b|%"
)
_NEGACAO = frozenset({"nao", "nunca", "nem", "sem", "nada"})
_PALAVRAS_DA_CONDICAO: dict[Condicao, re.Pattern[str]] = {
    Condicao.NOVO: re.compile(r"\b(novo|nova|novos|lacrad[oa]s?)\b"),
    Condicao.SEMINOVO: re.compile(r"\b(seminov\w*|usad[oa]s?)\b"),
}


def _e_pergunta(normal: str) -> bool:
    """Pergunta, nao escolha: termina em '?' ou tem palavra de pergunta, sem verbo de escolha."""
    if _VERBO_DE_ESCOLHA.search(normal):
        return False
    return "?" in normal or _PALAVRA_DE_PERGUNTA.search(normal) is not None


def _citada_sem_negar(normal: str, palavras: re.Pattern[str]) -> bool:
    """A condicao aparece na fala sem um "nao"/"nada de" nas 3 palavras antes dela."""
    for achado in palavras.finditer(normal):
        antes = re.findall(r"[a-z]+", normal[: achado.start()])[-3:]
        if not _NEGACAO.intersection(antes):
            return True
    return False


def escolheu_condicao(fala: str, condicao: Condicao) -> bool:
    """O cliente ESCOLHEU a condicao ("quero o seminovo", "vou de novo", "seminovo"); pergunta
    sobre ela ("o seminovo tem quanto de bateria?") nao e escolha. Na duvida, False: a IA repete
    a pergunta da condicao, o que custa uma mensagem; assumir uma escolha que o cliente nao fez
    custaria mais (regressao de 2026-12-16)."""
    normal = _normalizar(fala)
    if not _citada_sem_negar(normal, _PALAVRAS_DA_CONDICAO[condicao]):
        return False
    return not _e_pergunta(normal)


def cita_cor(fala: str) -> bool:
    """A fala traz o nome de uma cor ("quero o azul"); "sim" ou "tanto faz a cor" nao."""
    return re.search(_NOME_DE_COR, _normalizar(fala)) is not None


def _respondeu_uma(assunto: AssuntoPergunta, fala: str) -> bool:
    normal = _normalizar(fala)
    if _SEM_PREFERENCIA.search(normal) or _AFIRMATIVA.search(normal) or afirmacao_curta(fala):
        return True
    if assunto is AssuntoPergunta.CAPACIDADE:
        return _CAPACIDADE.search(normal) is not None
    if assunto is AssuntoPergunta.CONDICAO:
        # "o seminovo tem quanto de bateria?" cita a condicao mas nao a escolhe
        return _CONDICAO.search(normal) is not None and not _e_pergunta(normal)
    if assunto is AssuntoPergunta.COR:
        return _COR.search(normal) is not None
    if assunto is AssuntoPergunta.ORCAMENTO:
        return _VALOR.search(normal) is not None
    if assunto is AssuntoPergunta.DATA:
        return fala_cita(Assunto.DATA, fala)
    if assunto is AssuntoPergunta.PAGAMENTO:
        return fala_cita(Assunto.PAGAMENTO, fala)
    if assunto is AssuntoPergunta.PARCELAS:
        return fala_cita(Assunto.PARCELAS, fala)
    if assunto is AssuntoPergunta.TROCA:
        return fala_cita(Assunto.TROCA, fala) or afirma_troca(fala, perguntou=True)
    if assunto is AssuntoPergunta.ESTADO_USADO:
        return _ESTADO_USADO.search(normal) is not None
    return (
        fala_cita(Assunto.DATA, fala)
        or _HORA.search(normal) is not None
        or _DIA.search(normal) is not None
    )


def respondeu(assunto: AssuntoPergunta, falas: Sequence[str]) -> bool:
    """Alguma fala do cliente traz o dado do assunto ("256gb", "preto", "uns 5 mil", "compro
    hoje", "10x", ...). Negativa e "tanto faz" tambem contam: o cliente respondeu, so nao tem
    preferencia."""
    return any(_respondeu_uma(assunto, f) for f in falas)


_TRAVAM_O_PRECO: frozenset[AssuntoPergunta] = frozenset({AssuntoPergunta.DATA})


def podem_ser_perguntados_de_novo(
    ignorados: Sequence[AssuntoPergunta], falas: Sequence[str]
) -> tuple[AssuntoPergunta, ...]:
    """Os ignorados cuja pergunta pode sair de novo: so a data trava o preco (spec 023; capacidade,
    condicao e cor deixaram de travar na spec 037), e o cliente que pede o preco sem dar o dado
    precisa ouvir de novo o que falta."""
    if not any(pede_preco(f) for f in falas):
        return ()
    return tuple(a for a in ignorados if a in _TRAVAM_O_PRECO)


def _perguntou_da_condicao(falas: Sequence[str]) -> bool:
    """Alguma fala cita a condicao em forma de pergunta ("o seminovo tem quanto de bateria?")."""
    normais = [_normalizar(f) for f in falas]
    return any(_CONDICAO.search(n) is not None and _e_pergunta(n) for n in normais)


_PERGUNTA_DAS_OPCOES = re.compile(
    r"\bquais\b.*\b(tem|temos|tinha|disponiv\w*|cores?|capacidades?|opcoes|opcao|gb|gigas?)\b|"
    r"\b(que|quais) (cores?|capacidades?|tamanhos?|opcoes|memorias?)\b|"
    r"\btem de quanto\b|\bde quanto (tem|temos)\b|\bcores? (tem|temos|disponiv\w*)\b|"
    r"\b(tem|temos) (em )?(que|quais|outr[ao]s?) (cores?|capacidades?)\b|\bdisponiv\w*"
)


def _perguntou_das_opcoes(falas: Sequence[str]) -> bool:
    """Alguma fala pergunta que opcoes existem ("quais tem disponivel?", "quais cores tem?", "tem
    de quanto?"): nao escolhe cor nem capacidade, mas tambem nao ignora a pergunta."""
    normais = [_normalizar(f) for f in falas]
    return any(_PERGUNTA_DAS_OPCOES.search(n) is not None and _e_pergunta(n) for n in normais)


def ignoradas(
    anteriores: Sequence[AssuntoPergunta], falas: Sequence[str]
) -> tuple[AssuntoPergunta, ...]:
    """Perguntados na ultima resposta da IA e nao respondidos nas falas deste turno. A pergunta da
    condicao que o cliente devolveu com uma pergunta sobre ela nao conta como ignorada (nem como
    "tanto faz"): a IA responde e repete a pergunta (regressao de 2026-12-16). Vale o mesmo para a
    cor e a capacidade quando ele pergunta que opcoes existem ("quais tem disponivel?"; caso real
    de 2026-12-19, spec 069)."""
    nao_respondidos: list[AssuntoPergunta] = []
    for assunto in anteriores:
        if assunto in nao_respondidos or respondeu(assunto, falas):
            continue
        if assunto is AssuntoPergunta.CONDICAO and _perguntou_da_condicao(falas):
            continue  # o cliente nao escolheu, mas tambem nao ignorou: perguntou dela
        if assunto in (AssuntoPergunta.COR, AssuntoPergunta.CAPACIDADE) and _perguntou_das_opcoes(
            falas
        ):
            continue  # perguntou que opcoes existem: a IA responde e repete a pergunta
        nao_respondidos.append(assunto)
    return tuple(nao_respondidos)


# --- frase repetida (spec 015) ---------------------------------------------------------------
# Caso real de 2026-12-07: da resposta 14 a 20 a IA repetiu a estimativa da troca, com a redacao
# diferente a cada vez. O criterio e o valor em R$ e o aviso de pre-analise, nao o texto igual.

_SENTENCA = re.compile(r"(?<=[.!?])\s+")
_VALOR_REAIS = re.compile(r"r\$\s*(\d[\d.]*(?:,\d+)?)")
_AVISO = re.compile(r"pre.?(analise|avaliacao)|aparelho em maos|com o aparelho (em|na) maos?")


def _frases(texto: str) -> list[str]:
    """Frases do texto (cortadas em quebra de linha e depois em . ! ?), sem vazias."""
    frases: list[str] = []
    for linha in texto.splitlines():
        frases.extend(f.strip() for f in _SENTENCA.split(linha) if f.strip())
    return frases


def valores_em_reais(texto: str) -> set[Decimal]:
    """Os valores em R$ do texto ("R$ 5.984,05" -> Decimal("5984.05")): o criterio da repeticao."""
    achados: set[Decimal] = set()
    for bruto in _VALOR_REAIS.findall(_normalizar(texto)):
        try:
            achados.add(Decimal(bruto.replace(".", "").replace(",", ".")))
        except InvalidOperation:
            continue
    return achados


def frases_repetidas(
    resposta: str,
    anterior: str | None,
    ditos: Collection[Decimal] = frozenset(),
) -> tuple[str, ...]:
    """Frases da `resposta` (que nao sao perguntas) que ja foram ditas: citam um valor em R$ e
    todos os valores dela estao em `ditos` (os valores de qualquer resposta anterior da conversa,
    spec 056) ou na `anterior` (um valor novo mantem a frase), ou, sem valor, trazem o aviso de
    pre-analise / "aparelho em maos" que a `anterior` tambem tinha.

    A pergunta nunca entra aqui (as perguntas repetidas sao do gancho de `assuntos_da_resposta`).
    """
    tem_anterior = bool(anterior and anterior.strip())
    if not tem_anterior and not ditos:
        return ()
    normal_anterior = _normalizar(anterior) if anterior and tem_anterior else ""
    valores_anteriores = valores_em_reais(normal_anterior) | set(ditos)
    tinha_aviso = _AVISO.search(normal_anterior) is not None
    repetidas: list[str] = []
    for frase in _frases(resposta):
        if "?" in frase or frase in repetidas:
            continue
        normal = _normalizar(frase)
        valores = valores_em_reais(normal)
        # com valor: so e repeticao se todos ja foram ditos (valor novo = informacao nova)
        if (valores and valores <= valores_anteriores) or (
            not valores and tinha_aviso and _AVISO.search(normal)
        ):
            repetidas.append(frase)
    return tuple(repetidas)


def sem_frases(resposta: str, frases: Sequence[str]) -> str:
    """A `resposta` sem as `frases` (arrumando espacos e linhas). Se nao sobrar texto, devolve a
    resposta original: melhor repetir do que mandar vazio."""
    texto = resposta
    for frase in frases:
        texto = texto.replace(frase, "")
    texto = re.sub(r"[ \t]+", " ", texto)
    texto = re.sub(r" ?\n ?", "\n", texto)
    texto = re.sub(r"\n{3,}", "\n\n", texto).strip()
    if not re.search(r"\w", texto):
        return resposta
    return texto
