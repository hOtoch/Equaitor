"""Quando a IA pode transferir a conversa: motivos validos, fala de pos-venda e o pedido que nao e
celular (spec 080). Funcoes puras.

Os padroes de pos-venda ficam em dados (`PADROES_POS_VENDA`), faceis de ajustar sem mexer na regra.
"""

from __future__ import annotations

import re
import unicodedata
from enum import StrEnum


class MotivoTransferencia(StrEnum):
    PEDIDO_DO_CLIENTE = "pedido_do_cliente"
    POS_VENDA = "pos_venda"
    AVALIACAO_NA_LOJA = "avaliacao_na_loja"
    ACORDO_FECHADO = "acordo_fechado"
    FORA_DE_CELULAR = "fora_de_celular"
    """O cliente pediu algo que nao e celular (spec 080): transfere ou so avisa o atendente."""
    CONSULTA_FALHOU = "consulta_falhou"
    """So do codigo: a consulta da ferramenta falhou duas vezes (spec 029). A IA nao a usa."""


MOTIVOS_DA_IA: tuple[MotivoTransferencia, ...] = tuple(
    m for m in MotivoTransferencia if m is not MotivoTransferencia.CONSULTA_FALHOU
)
"""Os motivos que a IA pode dar a `chamar_vendedor` (o enum da ferramenta e `motivo_valido`)."""


class TipoForaDeCelular(StrEnum):
    """O que o cliente pediu que nao e celular. Celular de qualquer marca, troca e brinde nao
    entram."""

    OUTRO_PRODUTO = "outro_produto"
    ACESSORIO = "acessorio"
    CONSERTO = "conserto"
    VENDER_USADO = "vender_usado"


class DestinoForaDeCelular(StrEnum):
    TRANSFERIR = "transferir"
    SO_AVISAR = "so_avisar"


def destino_fora_de_celular(
    *, compra_em_andamento: bool, ia_retornou: bool
) -> DestinoForaDeCelular:
    """No meio de uma compra de celular, ou depois de a IA ter reassumido porque o atendente nao
    respondeu, transferir deixaria o cliente sem resposta: o atendente so e avisado."""
    if compra_em_andamento or ia_retornou:
        return DestinoForaDeCelular.SO_AVISAR
    return DestinoForaDeCelular.TRANSFERIR


MAX_PEDIDOS_FORA = 5
MAX_TRECHO_FORA = 140


def trecho_do_pedido(trecho: str) -> str:
    """O trecho do cliente como vai ao atendente: uma linha, sem as aspas das pontas, curto."""
    return " ".join(trecho.split()).strip(" «»\"'")[:MAX_TRECHO_FORA].rstrip()


def pedido_ja_avisado(trecho: str, avisados: tuple[str, ...]) -> bool:
    """O mesmo pedido, sem olhar caixa, acento ou pontuacao."""
    chave = _normalizar(trecho_do_pedido(trecho))
    return bool(chave) and any(_normalizar(p) == chave for p in avisados)


def com_pedido(pedidos: tuple[str, ...], trecho: str) -> tuple[str, ...]:
    """Os pedidos com o novo no fim (repetido nao entra), so os ultimos `MAX_PEDIDOS_FORA`."""
    novo = trecho_do_pedido(trecho)
    if not novo or pedido_ja_avisado(novo, pedidos):
        return pedidos
    return (*pedidos, novo)[-MAX_PEDIDOS_FORA:]


PADROES_POS_VENDA: tuple[str, ...] = (
    # compra ja feita na loja ("o que comprei ai", "comprei aqui na loja", "comprei com voces")
    r"\b(?:comprei|adquiri|peguei)\s+(?:ai|aqui|ae|na\s+loja|com\s+voces|de\s+voces)\b",
    # defeito do aparelho
    r"\b(?:parou|para|parando)\s+de\s+(?:funcionar|carregar|ligar|ler|ouvir|tocar)\b",
    r"\bnao\s+(?:liga|carrega|funciona)\s+mais\b",
    r"\b(?:veio|vem|chegou)\s+com\s+defeito\b",
    # reclamacao e cobranca formal
    r"\b(?:reclamar|reclamacao|reclamei|reclamando)\b",
    r"\b(?:procon|reclame\s+aqui|processar|advogado|justica)\b",
    r"\b(?:reembolso|estorno)\b",
)
_REGEX_POS_VENDA = tuple(re.compile(p) for p in PADROES_POS_VENDA)


def _normalizar(texto: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", sem_acento.lower()).split())


def fala_de_pos_venda(texto: str) -> bool:
    """Reclamacao ou problema com compra ja feita ("comprei ai", "parou de", "procon")."""
    normal = _normalizar(texto)
    return bool(normal) and any(r.search(normal) for r in _REGEX_POS_VENDA)


def motivo_valido(texto: str) -> MotivoTransferencia | None:
    """O motivo dado a `chamar_vendedor` e um dos permitidos a IA? (None = recusar)."""
    chave = _normalizar(texto).replace(" ", "_")
    for motivo in MOTIVOS_DA_IA:
        if chave == motivo.value:
            return motivo
    return None
