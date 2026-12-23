"""Limpeza deterministica do texto do modelo antes de ir ao cliente.

O modelo as vezes devolve a mesma frase duas vezes na mesma resposta (visto com gpt-4.1-mini).
Aqui o codigo tira a repeticao: o texto inteiro dobrado e linhas iguais seguidas. A pergunta
a mais NAO se corta (spec 052): a IA reescreve e, se nao resolver, o evento do objetivo avisa.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any


def _metade_repetida(texto: str) -> str | None:
    """`X X` (separado por espaco/quebra) -> `X`; None se o texto nao e uma repeticao."""
    for n in range(2, 4):
        partes = re.split(r"\s+", texto)
        if len(partes) % n:
            continue
        tamanho = len(partes) // n
        blocos = [" ".join(partes[i * tamanho : (i + 1) * tamanho]) for i in range(n)]
        if len(set(blocos)) == 1:
            return blocos[0]
    return None


def sem_repeticao(texto: str) -> str:
    """Remove o texto dobrado e linhas iguais seguidas (mesmo com linha em branco no meio)."""
    linhas: list[str] = []
    ultima: str | None = None
    for linha in texto.split("\n"):
        conteudo = linha.strip()
        if conteudo and conteudo == ultima:
            while linhas and not linhas[-1].strip():
                linhas.pop()
            continue
        linhas.append(linha)
        if conteudo:
            ultima = conteudo
    limpo = "\n".join(linhas).strip()
    unica = _metade_repetida(limpo)
    return limpo if unica is None else unica


FRASE_RESERVA = "frase_reserva"
"""Chave do resultado da ferramenta com a frase do valor montada pelo codigo (spec 065). Nunca vai
a IA (o laco a tira do JSON enviado, como a `proxima_pergunta`); o gancho `valores` a usa quando a
IA erra o valor mesmo depois da reescrita. Pode vir aninhada (a estimativa da troca a traz dentro de
`estimativa_troca`): por isso `sem_frase_reserva` e `frase_reserva_em` olham em profundidade."""


def sem_frase_reserva(valor: Any) -> Any:
    """O resultado sem a `frase_reserva` em nenhum nivel (o que vai a IA)."""
    if isinstance(valor, dict):
        return {k: sem_frase_reserva(v) for k, v in valor.items() if k != FRASE_RESERVA}
    if isinstance(valor, list):
        return [sem_frase_reserva(v) for v in valor]
    return valor


_CHAVES_DO_DESCONTO = frozenset(
    {"desconto_total", "desconto_liberado_agora", "desconto_aplicado", "desconto_liberado"}
)


def sem_tamanho_do_desconto(valor: Any) -> Any:
    """Copia do resultado sem o tamanho do desconto em nenhum nivel (spec 077, EQ-610): a IA so
    fala do valor final. O original (rastro, estado, resumo do vendedor) fica inteiro.

    Saem as chaves do desconto, o bloco `desconto` da proposta (dicionario) e o `valor` do
    `desconto_oportunidade`. O `desconto` em texto de `troca.descontos_aplicados` e o abatimento
    por avaria do usado, nao o da negociacao: fica."""
    if isinstance(valor, list):
        return [sem_tamanho_do_desconto(v) for v in valor]
    if not isinstance(valor, dict):
        return valor
    limpo: dict[str, Any] = {}
    for chave, v in valor.items():
        if chave in _CHAVES_DO_DESCONTO or (chave == "desconto" and isinstance(v, dict)):
            continue
        if chave == "desconto_oportunidade" and isinstance(v, dict):
            v = {k: x for k, x in v.items() if k != "valor"}
        limpo[chave] = sem_tamanho_do_desconto(v)
    return limpo


def frase_reserva_em(valor: Any) -> str | None:
    """A ultima `frase_reserva` (nao vazia) do resultado, em qualquer nivel."""
    achada: str | None = None
    if isinstance(valor, dict):
        for k, v in valor.items():
            if k == FRASE_RESERVA:
                if isinstance(v, str) and v.strip():
                    achada = v.strip()
            else:
                achada = frase_reserva_em(v) or achada
    elif isinstance(valor, list):
        for v in valor:
            achada = frase_reserva_em(v) or achada
    return achada


def e_mensagem_pronta(texto: str, resultados: Sequence[dict[str, Any]]) -> bool:
    """O texto e a mensagem pronta de uma ferramenta (ficha, fechamento): o codigo nao mexe."""
    for r in resultados:
        saida = r.get("saida")
        pronta = saida.get("mensagem_ao_cliente") if isinstance(saida, dict) else None
        if isinstance(pronta, str) and pronta.strip() and pronta.strip() in texto:
            return True
    return False


# --- validacao da saida (#102) ------------------------------------------------------------
#
# Ultima barreira antes do cliente: o codigo nao deixa sair campo vazio virado texto, erro
# interno, nome de ferramenta nem a chave Pix fora do fechamento. A frase ruim e APAGADA (spec 017:
# trocar por uma frase fixa duplicava o que a IA ja dizia); a frase fixa so entra se o texto ficar
# vazio. Tudo deterministico e sem IO; o gancho `turno/validacao_saida.py` monta o contexto.

TERMO_PROIBIDO = "termo_proibido"
CHAVE_PIX = "chave_pix"
PRE_AVALIACAO = "pre_avaliacao"
SEM_PONTO_E_VIRGULA = "sem_ponto_e_virgula"
SEM_EMOJI = "sem_emoji"
FALHA_TECNICA = "falha_tecnica"
PROMESSA = "promessa"
LACUNA = "lacuna"

FRASE_NEUTRA = "O vendedor confirma esse detalhe na loja."
FRASE_FALHA = "O vendedor confirma isso pra você."
FRASE_PIX_NEUTRA = "O vendedor passa os dados do Pix na loja."

_FIM_DE_FRASE = re.compile(r"(?<=[.!?])\s+")

# lacuna das conversas modelo do prompt ("[preço à vista]", spec 063): valor que so as ferramentas
# trazem; se a IA a copiar literal, a frase some. 1 a 40 caracteres, sem quebra de linha.
_LACUNA = re.compile(r"\[[^\[\]\n]{1,40}\]")

# campo vazio que virou texto (o dado nao veio e o modelo repassou a falta ao cliente)
_CAMPO_VAZIO = re.compile(
    r"n[ãa]o\s+(?:\w+\s+){0,3}cadastrad[oa]s?"
    r"|n[ãa]o\s+cadastrou"
    r"|sem\s+(?:\w+\s+){0,2}cadastrad[oa]s?"
    r"|sem\s+percentual"
    r"|\b(?:null|none|undefined|nan)\b",
    re.IGNORECASE,
)
# erro interno, JSON, o sistema falando de si mesmo
_VAZAMENTO_TECNICO = re.compile(
    r"erro\s+interno|erro\s+no\s+sistema|falha\s+interna|internal\s+server"
    r"|(?:ocorreu|houve|deu)\s+(?:um\s+)?erro|mensagem\s+de\s+erro"
    r"|traceback|\bexception\b|\bstack\s*trace\b"
    r"|\bstatus\s*(?:code\s*)?[45]\d\d\b"
    r"|\bjson\b"
    r"|o\s+sistema\s+(?:informou|disse|retornou|devolveu|respondeu)"
    r"|a\s+ferramenta\s+(?:informou|disse|retornou|devolveu|respondeu)",
    re.IGNORECASE,
)
# nome de classe de erro (ValueError): so com maiuscula, por isso fora do IGNORECASE
_CLASSE_DE_ERRO = re.compile(r"\b[A-Z]\w*(?:Error|Exception)\b")
# snake_case solto (calcular_proposta, chamar_vendedor): nunca e texto de cliente
_NOME_DE_FERRAMENTA = re.compile(r"(?<![\w@./:-])[a-z]{2,}(?:_[a-z0-9]+)+(?![\w@])")


# falha tecnica contada ao cliente ("a consulta ao estoque apresentou um erro", "o sistema caiu"):
# so a combinacao de erro/falha/problema com consulta/sistema/estoque/busca/ferramenta, ou o
# sistema/ferramenta dito fora do ar. "Sistema iOS", "sem erro" e "sistema de camera" ficam.
_ALVO = (
    r"(?:consulta|sistema(?!\s+(?:ios|android|operacional|de\b))|estoque|busca|pesquisa|ferramenta)"
)
_PROBLEMA = r"(?:erro|falha|problema|instabilidade)s?"
# o assunto do estoque que "ficou indisponivel" (nosso estoque, a consulta, a busca); o produto
# indisponivel ("esse modelo esta indisponivel no estoque") e fala de venda e fica
_FORA = (
    r"(?:indispon[ií]ve(?:l|is)|indisponibilidade|fora\s+do\s+ar|inst[aá]ve(?:l|is)"
    r"|(?:com|em)\s+(?:uma\s+)?instabilidade)"
)
_PALAVRA_DE_PRODUTO = (
    r"(?!(?:modelo|modelos|aparelho|aparelhos|produto|produtos|item|itens|cor|cores|capacidade"
    r"|iphone|galaxy|samsung|xiaomi|motorola)\b)"
)
_FALHA_TECNICA = re.compile(
    rf"\b{_PROBLEMA}\s+(?:\w+\s+){{0,2}}?(?:na|no|em|de|do|da|com|ao|à)\s+(?:\w+\s+){{0,2}}?{_ALVO}\b"
    rf"|\b{_ALVO}\s+(?:\w+\s+){{0,3}}?(?:apresentou|deu|teve|retornou|gerou|acusou|mostrou)"
    rf"\s+(?:um\s+|uma\s+)?{_PROBLEMA}\b"
    rf"|\b{_ALVO}\s+(?:{_PALAVRA_DE_PRODUTO}\w+\s+){{0,3}}?{_FORA}"
    r"|\bsistema\s+(?:\w+\s+)?(?:caiu|travou|falhou|ca[ií]do|inst[aá]vel|offline|indispon[ií]vel"
    r"|fora\b)"
    r"|\b(?:ferramenta|consulta|busca)\s+(?:\w+\s+){0,2}?(?:falhou|travou|caiu)\b"
    r"|\bfora\s+do\s+ar\b"
    r"|\b(?:problemas?|dificuldades?)\s+t[eé]cnic[oa]s?\b",
    re.IGNORECASE,
)
_NEGACAO_ANTES = re.compile(r"\b(?:sem|n[ãa]o|nenhum|nunca)\b(?:\s+\w+)?\s*$", re.IGNORECASE)


def tem_falha_tecnica(frase: str) -> bool:
    """A frase conta ao cliente uma falha tecnica ("a consulta apresentou um erro")."""
    for m in _FALHA_TECNICA.finditer(frase):
        if re.search(r"\b(?:sem|n[ãa]o|nunca)\b", m.group(0), re.IGNORECASE):
            continue
        if _NEGACAO_ANTES.search(frase[: m.start()]):
            continue
        return True
    return False


# promessa de retorno que ninguem cumpre ("ja te confirmo", "vou verificar e te retorno", "vou
# confirmar e te aviso", "te retorno em instantes"): a IA nao volta sozinha depois da rodada. Quem
# confirma e o vendedor (frase do codigo) ou a propria resposta. "Ja te respondo" (vigia) fica.
# "Ja te mando/falo/digo ..." entrega o conteudo na propria frase ("Ja te falo: sai por R$ 4.000",
# SCRUM-153): so conta como promessa depois de "vou verificar e ...", sem nada para entregar.
_VERBO_DE_CONSULTA = r"(?:verificar|confirmar|checar|conferir|consultar|ver|olhar|pesquisar|buscar)"
_VERBO_DE_RETORNO = r"(?:retorno|aviso|confirmo|volto)"
_VERBO_DE_RETORNO_APOS_CONSULTA = r"(?:retorno|aviso|confirmo|volto|falo|digo|mando)"
_PROMESSA = re.compile(
    rf"\bj[aá]\s+te\s+{_VERBO_DE_RETORNO}\b"
    r"|\bj[aá]\s+(?:confirmo|volto|retorno)\b"
    rf"|\bvou\s+(?:\w+\s+){{0,2}}?{_VERBO_DE_CONSULTA}\b(?:\s+\w+){{0,5}}?\s+e\s+"
    rf"(?:j[aá]\s+)?(?:te\s+)?{_VERBO_DE_RETORNO_APOS_CONSULTA}\b"
    rf"|\bte\s+{_VERBO_DE_RETORNO}\s+(?:aqui\s+)?(?:em\s+(?:instantes|breve|alguns\s+minutos)"
    r"|logo|j[aá]|daqui\s+a\s+pouco)\b"
    rf"|\bem\s+(?:instantes|breve)\s+(?:eu\s+)?(?:te\s+)?{_VERBO_DE_RETORNO}\b",
    re.IGNORECASE,
)


def tem_promessa(frase: str) -> bool:
    """A frase promete um retorno ("ja te confirmo", "vou verificar e te retorno")."""
    return _PROMESSA.search(frase) is not None


# aviso de pre-avaliacao (spec 079): o dono nao quer que a IA o diga. Sai a frase que so traz o
# aviso; na frase que tambem traz o valor, sai so o trecho. "Avaliado com o aparelho em maos" (o
# motivo de a troca ir para a loja) e "a bateria e confirmada na loja" ficam.
_PRE = r"pr[eé][ -]?(?:avalia[cç][aã]o|an[aá]lise)"
_NA_LOJA = r"(?:na|em|pela)\s+loja"
_EM_MAOS = r"(?:,?\s*com\s+o\s+(?:seu\s+)?aparelho\s+(?:em|na)\s+m[aã]os?)"
_VALOR_CONFIRMADO = (
    r"(?:o\s+)?(?:valor|pre[cç]o)(?:\s+final|\s+da\s+troca)?\s+(?:(?:é|e|ser[aá]|sendo|fica|s[oó]\s+é)\s+)?"
    rf"confirmado\s+(?:pelo\s+vendedor\s+)?{_NA_LOJA}{_EM_MAOS}?"
)
_LOJA_CONFIRMA = (
    r"(?:(?:na\s+loja,?\s+)?(?:a\s+loja|o\s+vendedor|a\s+gente)\s+confirma"
    r"|(?:na\s+loja,?\s+)?confirmamos)(?:"
    rf"\s+(?:o\s+)?(?:valor|pre[cç]o)(?:\s+final)?(?!\s+(?:d[aeo]s?|final)\b)"
    rf"(?:\s+{_NA_LOJA})?{_EM_MAOS}?|{_EM_MAOS})"
)
_SUJEITO_A_CONFIRMAR = (
    r"sujeit[oa]\s+(?:a|à)\s+(?:confirma[cç][aã]o|avalia[cç][aã]o)"
    rf"(?:\s+{_NA_LOJA}{_EM_MAOS}?|{_EM_MAOS})"
)
_TRECHO_DO_AVISO = re.compile(
    rf"\s*\({_PRE}\)"
    rf"|^na\s+{_PRE},?\s+"
    rf"|[,:]?\s*\b(?:numa|(?:como|em|por)(?:\s+uma)?)\s+{_PRE}(?=[\s,.:;!)]|$)"
    rf"(?:\s+que\s+a\s+loja\s+confirma{_EM_MAOS}?)?"
    rf"|[,:]?\s*\b(?:e\s+|com\s+|sendo\s+)?(?:{_VALOR_CONFIRMADO}|{_LOJA_CONFIRMA}"
    rf"|{_SUJEITO_A_CONFIRMAR})",
    re.IGNORECASE,
)
_AVISO_DE_PRE_AVALIACAO = re.compile(
    rf"\b{_PRE}\b|\b{_VALOR_CONFIRMADO}|\b{_LOJA_CONFIRMA}|\b{_SUJEITO_A_CONFIRMAR}",
    re.IGNORECASE,
)


_SO_PRE = re.compile(rf"\b{_PRE}\b", re.IGNORECASE)


def tem_pre_avaliacao(texto: str) -> bool:
    """O texto traz o aviso de pre-avaliacao (o eval usa para reprovar)."""
    return _AVISO_DE_PRE_AVALIACAO.search(texto) is not None


def _sem_o_trecho(frase: str) -> str:
    """A frase sem o aviso; vazia quando ela so traz o aviso (nem valor em R$ nem pergunta)."""
    if _AVISO_DE_PRE_AVALIACAO.search(frase) is None:
        return frase
    if "R$" not in frase and "?" not in frase:
        return ""
    limpa = _TRECHO_DO_AVISO.sub("", frase).replace("()", "")
    # a palavra no meio da frase ("esse valor é uma pré-avaliação, tudo bem?") vira "estimativa"
    limpa = re.sub(r"\s+(?=[.,!?])", "", _SO_PRE.sub("estimativa", limpa)).strip(" ,:")
    return limpa[:1].upper() + limpa[1:]


def sem_pre_avaliacao(texto: str) -> str:
    """O texto sem o aviso "pre-avaliacao, valor final confirmado na loja" (spec 079)."""
    if _AVISO_DE_PRE_AVALIACAO.search(texto) is None:
        return texto
    linhas: list[str] = []
    for linha in texto.split("\n"):
        if _AVISO_DE_PRE_AVALIACAO.search(linha) is None:
            linhas.append(linha)
            continue
        frases = [_sem_o_trecho(f) for f in _FIM_DE_FRASE.split(linha.strip())]
        if mantida := " ".join(f for f in frases if f and f != "Obs.:"):
            linhas.append(mantida)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()


def tem_campo_vazio_no_texto(frase: str) -> bool:
    """A frase repassa a falta de um dado ("sem percentual cadastrado", "None")."""
    return _CAMPO_VAZIO.search(frase) is not None


def tem_termo_proibido(frase: str) -> bool:
    """Campo vazio, erro interno, JSON, o sistema informou, falha tecnica ou nome de ferramenta."""
    return (
        tem_falha_tecnica(frase)
        or _CAMPO_VAZIO.search(frase) is not None
        or _VAZAMENTO_TECNICO.search(frase) is not None
        or _CLASSE_DE_ERRO.search(frase) is not None
        or _NOME_DE_FERRAMENTA.search(frase) is not None
    )


@dataclass(frozen=True, slots=True)
class ContextoSaida:
    """O que o codigo sabe da rodada e a validacao precisa."""

    chaves_pix: tuple[str, ...] = ()
    """Chaves Pix da loja ja conhecidas pela rodada ou pelo acordo."""
    fechamento: str | None = None
    """A mensagem pronta do `fechar_acordo` desta rodada: so nela a chave Pix pode sair."""
    mensagens_prontas: tuple[str, ...] = ()
    """Mensagens prontas das ferramentas da rodada (ficha, fechamento): a lacuna nao as toca, porque
    trazem dados da loja e do estoque que podem ter colchetes (revisao do PR #501)."""
    sem_emoji: bool = False
    """O perfil da loja diz "emojis: nenhum": o codigo tira todo emoji, ate da mensagem pronta."""


@dataclass(frozen=True, slots=True)
class SaidaValidada:
    texto: str
    correcoes: tuple[str, ...] = ()
    """Tipos das correcoes, na ordem (`falha_tecnica`, `promessa`, `termo_proibido`,
    `pre_avaliacao`, `lacuna`, `chave_pix`, `sem_ponto_e_virgula`, `sem_emoji`)."""


def _termo_proibido_sem_falha(frase: str) -> bool:
    return (
        _CAMPO_VAZIO.search(frase) is not None
        or _VAZAMENTO_TECNICO.search(frase) is not None
        or _CLASSE_DE_ERRO.search(frase) is not None
        or _NOME_DE_FERRAMENTA.search(frase) is not None
    )


def _apagar_frases(texto: str, ruim: Callable[[str], bool], fixa: str) -> tuple[str, bool]:
    """Apaga cada frase que `ruim` aponta; a frase `fixa` so entra se o texto ficar vazio.

    A linha que fica sem nenhuma frase some junto, sem deixar linha em branco a mais.
    """
    linhas: list[str] = []
    mudou = False
    for linha in texto.split("\n"):
        if not linha.strip():
            linhas.append(linha)
            continue
        frases = _FIM_DE_FRASE.split(linha)
        mantidas = [f for f in frases if not ruim(f)]
        if len(mantidas) == len(frases):
            linhas.append(linha)
            continue
        mudou = True
        if mantidas:
            indentacao = linha[: len(linha) - len(linha.lstrip())]
            linhas.append(indentacao + " ".join(mantidas))
    if not mudou:
        return texto, False
    limpo = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas)).strip()
    return limpo or fixa, True


# Emoji: o que o codigo trata como emoji (ver `tests/unit/agente/test_texto_resposta.py`).
# Faixas de pictogramas, bandeiras, simbolos/dingbats e os emojis soltos de outros blocos, mais o
# ZWJ, o seletor de emoji, a marca de teclado e as tags de bandeira regional. Letras, digitos,
# acentos, "*", "•", travessao, setas comuns, "®", "©" e "™" ficam.
_EMOJI = (
    "[\U0001f000-\U0001faff"  # pictogramas, emoticons, bandeiras, cartas, extensoes
    "\u2600-\u27bf"  # simbolos diversos e dingbats
    "\u2b05-\u2b07\u2b1b\u2b1c\u2b50\u2b55\u2934\u2935"
    "\u231a\u231b\u2328\u23cf\u23e9-\u23fa\u24c2\u25aa\u25ab\u25b6\u25c0\u25fb-\u25fe"
    "\u203c\u2049\u3030\u303d\u3297\u3299"
    "\u200d\ufe0f\u20e3\U000e0020-\U000e007f]"
)
_EMOJI_ISOLADO = re.compile(rf"[0-9#*](?=[\uFE0F]?\u20E3)|{_EMOJI}")
_EMOJI_EM_SEQUENCIA = re.compile(
    rf"(?P<antes>[ \t]*)(?:{_EMOJI_ISOLADO.pattern})(?:[ \t]*(?:{_EMOJI_ISOLADO.pattern}))*"
    r"(?P<depois>[ \t]*)"
)
_FECHA_FRASE = ".,!?;:)]}"


def _trocar_emoji(m: re.Match[str]) -> str:
    texto, i, j = m.string, m.start(), m.end()
    antes = texto[i - 1] if i > 0 else "\n"
    depois = texto[j] if j < len(texto) else "\n"
    if antes == "\n" or depois == "\n":
        return ""
    if m.group("antes") or m.group("depois"):
        return "" if depois in _FECHA_FRASE else " "
    return " " if antes.isalnum() and depois.isalnum() else ""


def sem_emoji(texto: str) -> str:
    """Tira os emojis, sem deixar espaco sobrando nem linha em branco no lugar.

    "Oi 😍!" vira "Oi!". O negrito do WhatsApp (`*texto*`), o marcador "• ", os acentos e as
    quebras de linha ficam como estao.
    """
    if _EMOJI_ISOLADO.search(texto) is None:
        return texto
    limpo = _EMOJI_EM_SEQUENCIA.sub(_trocar_emoji, texto)
    limpo = "\n".join(linha.rstrip() for linha in limpo.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", limpo).strip()


def _so_alfanumerico(texto: str) -> str:
    return re.sub(r"\W+", "", texto.lower())


_ROTULO_PIX = re.compile(r"^\W*(?:chave(?:\s+pix)?|favorecido)\s*[:\-]", re.IGNORECASE)
_PARECE_CHAVE = re.compile(
    r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"  # e-mail
    r"|\b[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\b"  # chave aleatoria
    r"|\b\d{3}\.\d{3}\.\d{3}-\d{2}\b"  # CPF formatado
    r"|\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b",  # CNPJ formatado
    re.IGNORECASE,
)
_FALA_DE_PIX = re.compile(r"\bpix\b|\bchave\b", re.IGNORECASE)


def _frase_com_chave_pix(chaves: tuple[str, ...]) -> Callable[[str], bool]:
    conhecidas = tuple(n for n in (_so_alfanumerico(c) for c in chaves) if len(n) >= 6)

    def ruim(frase: str) -> bool:
        if _ROTULO_PIX.search(frase):
            return True
        corpo = _so_alfanumerico(frase)
        if any(chave in corpo for chave in conhecidas):
            return True
        return _FALA_DE_PIX.search(frase) is not None and _PARECE_CHAVE.search(frase) is not None

    return ruim


_PONTO_E_VIRGULA = re.compile(r"\s*;(\s*)(\S?)")


def sem_ponto_e_virgula(texto: str) -> str:
    """Cada ";" vira ponto final, e a palavra seguinte comeca com maiuscula (pedido do dono)."""

    def trocar(m: re.Match[str]) -> str:
        espaco = m.group(1) or " "
        return f".{espaco}{m.group(2).upper()}"

    return _PONTO_E_VIRGULA.sub(trocar, texto)


def _lacuna_fora_das_prontas(prontas: tuple[str, ...]) -> Callable[[str], bool]:
    """A frase tem lacuna e nao e parte de uma mensagem pronta do codigo."""

    def tem(frase: str) -> bool:
        trecho = frase.strip()
        return _LACUNA.search(frase) is not None and not any(trecho in p for p in prontas)

    return tem


def validar_saida(texto: str, contexto: ContextoSaida | None = None) -> SaidaValidada:
    """Barra o que nao pode chegar ao cliente e devolve o texto corrigido e o que foi feito.

    0. falha tecnica contada ao cliente ("a consulta ao estoque apresentou um erro", "o sistema
       caiu"): a frase inteira e apagada (correcao `falha_tecnica`);
    0b. promessa de retorno ("ja te confirmo", "vou verificar e te retorno"): a frase e apagada
       (correcao `promessa`; o texto vazio vira `FRASE_FALHA`: o vendedor confirma);
    1. termos proibidos (campo vazio, erro interno, JSON, nome de ferramenta): a frase inteira
       e apagada;
    1a. aviso de pre-avaliacao ("valor final confirmado na loja com o aparelho em maos"): sai o
       aviso, e o valor e a pergunta da mesma frase ficam (correcao `pre_avaliacao`, spec 079);
    1b. lacuna entre colchetes ("[preco a vista]", copiada das conversas modelo do prompt): a
       frase e apagada (correcao `lacuna`), menos a que e parte de uma mensagem pronta do codigo
       (`contexto.mensagens_prontas` e `contexto.fechamento`);
    2. chave Pix: so sai na mensagem pronta do `fechar_acordo`; em qualquer outra saida a frase
       (ou a linha "Chave:"/"Favorecido:") e apagada.
    Em cada passo, se o texto ficar vazio, entra a frase fixa do passo (`FRASE_FALHA`,
    `FRASE_NEUTRA`, `FRASE_PIX_NEUTRA`); sobrando texto, nenhuma frase e colada (spec 017, caso de
    2026-12-08). Depois, todo ponto e virgula vira ponto final (`sem_ponto_e_virgula`). O codigo
    nunca cola lista de opcoes nem muda a ordem da pergunta: estilo e da IA.
    Com `contexto.sem_emoji` (perfil "emojis: nenhum"), o ultimo passo tira os emojis (`sem_emoji`),
    tambem das mensagens prontas do codigo. O negrito do WhatsApp (`*texto*`) nao e tocado.
    """
    contexto = contexto or ContextoSaida()
    correcoes: list[str] = []

    texto, mudou = _apagar_frases(texto, tem_falha_tecnica, FRASE_FALHA)
    if mudou:
        correcoes.append(FALHA_TECNICA)

    texto, mudou = _apagar_frases(texto, tem_promessa, FRASE_FALHA)
    if mudou:
        correcoes.append(PROMESSA)

    texto, mudou = _apagar_frases(texto, _termo_proibido_sem_falha, FRASE_NEUTRA)
    if mudou:
        correcoes.append(TERMO_PROIBIDO)

    sem_aviso = sem_pre_avaliacao(texto)
    if sem_aviso != texto:
        texto = sem_aviso or FRASE_NEUTRA
        correcoes.append(PRE_AVALIACAO)

    prontas = tuple(
        m.strip() for m in (*contexto.mensagens_prontas, contexto.fechamento or "") if m.strip()
    )
    texto, mudou = _apagar_frases(texto, _lacuna_fora_das_prontas(prontas), FRASE_NEUTRA)
    if mudou:
        correcoes.append(LACUNA)

    e_fechamento = contexto.fechamento is not None and contexto.fechamento.strip() in texto
    if not e_fechamento:
        texto, mudou = _apagar_frases(
            texto, _frase_com_chave_pix(contexto.chaves_pix), FRASE_PIX_NEUTRA
        )
        if mudou:
            correcoes.append(CHAVE_PIX)

    sem_pv = sem_ponto_e_virgula(texto)
    if sem_pv != texto:
        texto = sem_pv
        correcoes.append(SEM_PONTO_E_VIRGULA)

    if contexto.sem_emoji:
        # por ultimo: a mensagem pronta do fechamento ainda e reconhecida nos passos de cima
        sem = sem_emoji(texto)
        if sem != texto:
            texto = sem
            correcoes.append(SEM_EMOJI)

    return SaidaValidada(texto=texto, correcoes=tuple(correcoes))
