"""`parece_aceite`: o cliente aceitou a ficha de confirmacao? (funcao pura, sem IO)

`aceita_oferta` (spec 077): o cliente aceitou a oferta do valor, naquela forma de pagamento?

Conservadora de proposito: na duvida devolve False e a IA pergunta de novo. Aceite e uma fala
que e toda um "sim" (`domain/aceite`, spec 076: "blz", "demorou", "top") ou uma fala curta com um
marcador afirmativo (sim, isso, pode fechar, fechado, confirmo, serve, ok, 👍...) que nao e
pergunta, nao nega e nao pede desconto, brinde ou mudanca.
"""

from __future__ import annotations

import re
import unicodedata

from app.domain.aceite import MARCADORES_DE_ACEITE, afirmacao_curta
from app.domain.aceite_da_oferta import PedidoDeForma, quer_fechar, sem_a_forma

_MAX_PALAVRAS = 20
_EMOJIS = ("👍", "✅", "👌", "🤝", "🙌", "🤙", "💪")
_AFIRMATIVOS = re.compile(
    rf"\b({MARCADORES_DE_ACEITE}|pode|confirmo|confirmado|confirma|confirmar|certo|correto|"
    r"okey|perfeito|show|combinado|aceito|vamos|topo|positivo|tudo certo|ta bom|esta bom|"
    r"esta certo)\b"
)
_NEGATIVOS = re.compile(r"\b(nao|nunca|jamais|errado|incorreto|ainda nao)\b")
_PEDIDOS = re.compile(
    r"desconto|descont|abat|brinde|capinha|pelicula|carregador|fone|de graca|negoci|"
    r"mais barato|abaix|baix|menos|caro|melhor preco|\bmas\b|porem|so que|so se|na verdade|"
    r"mudar|muda\b|alterar|trocar|outro|outra|parcel|\b\d{1,2} ?x\b|"
    r"quanto|qual|quais|como|quando|onde|cade|tem |tem$|da pra|posso|\be se\b|\bse for\b"
)


def _normalizar(fala: str) -> str:
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFKD", fala.lower()) if not unicodedata.combining(c)
    )
    return re.sub(r"[^\w\s?]", " ", sem_acento)


def parece_aceite(fala: str) -> bool:
    """True se a fala do cliente soa como aceite da ficha (sem acento e sem caixa)."""
    if "?" in fala or not fala.strip():
        return False
    if afirmacao_curta(fala):
        return True
    texto = " ".join(_normalizar(fala).split())
    afirma = any(e in fala for e in _EMOJIS) or _AFIRMATIVOS.search(texto) is not None
    if not afirma:
        return False
    if len(texto.split()) > _MAX_PALAVRAS or "\n" in fala.strip():
        return False
    return _NEGATIVOS.search(texto) is None and _PEDIDOS.search(texto) is None


def aceita_oferta(fala: str, forma: PedidoDeForma | None) -> bool:
    """`parece_aceite`, tirando da fala a forma da propria oferta ("pode ser em 5x" aceita a oferta
    em 5x; "pode ser em 10x" nao), ou `quer_fechar` com a mesma forma ou sem forma."""
    resto = sem_a_forma(fala, forma)
    if resto is None:
        return False
    return quer_fechar(fala) or parece_aceite(resto)
