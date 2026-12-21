"""Rastro de cada turno (#108): observador da rodada que grava o que aconteceu, sempre ligado.

O coletor (`montar_dados`) e puro: recebe o `ResumoRodada` e devolve o JSON do rastro, ja sem
numero de cartao, com as saidas das ferramentas truncadas e sem imagens (so a referencia da
midia). O observador grava pela `RastroPort` e NUNCA levanta: falha na gravacao vira log.
`observar` e o no-op padrao dos ganchos (testes sem banco); a composicao injeta o de SQL.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from decimal import Decimal
from typing import Any, Protocol
from uuid import UUID

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno.tipos import ContextoTurno, ObservadorRodada, ResumoRodada
from app.domain.guarda_entrada import mascarar_cartao as mascarar_entrada
from app.domain.precos import custo_usd

log = logging.getLogger(__name__)

LIMITE_SAIDA_BYTES = 4 * 1024
"""Tamanho maximo (JSON) da entrada/saida de cada ferramenta no rastro."""

_CANDIDATO_CARTAO = re.compile(r"(?<!\d)\d(?:[ -]?\d){12,18}(?!\d)")
_IMAGEM_EM_LINHA = re.compile(r"data:(?:image|audio|video)/[\w.+-]+;base64,[A-Za-z0-9+/=]+")


class RastroPort(Protocol):
    async def gravar(
        self, *, loja_id: UUID, lead_id: UUID, conversa_id: UUID, dados: dict[str, Any]
    ) -> None: ...

    async def apagar_anteriores_a(self, limite: datetime) -> int:
        """Apaga os rastros criados antes de `limite`; devolve quantos."""
        ...


async def observar(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
    """Observador padrao dos ganchos: nao grava nada (a composicao injeta o de SQL)."""
    return None


def _luhn(digitos: str) -> bool:
    soma = 0
    for i, c in enumerate(reversed(digitos)):
        n = int(c)
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        soma += n
    return soma % 10 == 0


def _mascarar_candidato(m: re.Match[str]) -> str:
    digitos = re.sub(r"\D", "", m.group(0))
    if 13 <= len(digitos) <= 19 and (_luhn(digitos) or len(digitos) in (15, 16)):
        return "[cartao]"
    return m.group(0)


def mascarar_cartao(texto: str) -> str:
    """Troca sequencias que parecem numero de cartao (13 a 19 digitos) por `[cartao]`."""
    return _CANDIDATO_CARTAO.sub(_mascarar_candidato, texto)


def _limpar_texto(texto: str) -> str:
    # a mascara propria (mais agressiva no numero) e depois a da guarda de entrada (#99), que
    # tambem esconde CVV e validade
    return mascarar_entrada(mascarar_cartao(_IMAGEM_EM_LINHA.sub("[midia omitida]", texto)))


def _limpar(valor: Any) -> Any:
    """Copia JSON-segura: textos sem cartao nem midia embutida; o resto vira texto."""
    if isinstance(valor, str):
        return _limpar_texto(valor)
    if valor is None or isinstance(valor, bool | int | float):
        return valor
    if isinstance(valor, dict):
        return {str(k): _limpar(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [_limpar(v) for v in valor]
    return _limpar_texto(str(valor))


def _truncar(valor: Any, limite: int) -> tuple[Any, bool]:
    limpo = _limpar(valor)
    texto = json.dumps(limpo, ensure_ascii=False)
    tamanho = len(texto.encode())
    if tamanho <= limite:
        return limpo, False
    return {
        "truncado": True,
        "tamanho_bytes": tamanho,
        "previa": texto.encode()[:limite].decode(errors="ignore"),
    }, True


def _texto_cortado(valor: str, limite: int) -> str:
    """Como `_truncar`, mas o resultado continua texto (o schema e o painel leem `str`)."""
    bruto = _limpar_texto(valor).encode()
    if len(bruto) <= limite:
        return bruto.decode()
    return bruto[:limite].decode(errors="ignore") + f"\n[... cortado: {len(bruto)} bytes]"


def _achatar(dados: dict[str, Any], prefixo: str = "") -> dict[str, Any]:
    achatado: dict[str, Any] = {}
    for chave, valor in dados.items():
        caminho = f"{prefixo}{chave}"
        if isinstance(valor, dict) and valor:
            achatado.update(_achatar(valor, f"{caminho}."))
        else:
            achatado[caminho] = valor
    return achatado


def _mudancas_de_estado(
    antes: EstadoAtendimento, depois: EstadoAtendimento
) -> list[dict[str, Any]]:
    a, d = _achatar(antes.para_dict()), _achatar(depois.para_dict())
    return [
        {"campo": campo, "antes": _limpar(a.get(campo)), "depois": _limpar(d.get(campo))}
        for campo in sorted(a.keys() | d.keys())
        if a.get(campo) != d.get(campo)
    ]


def _chamada_llm(c: dict[str, Any], limite: int) -> tuple[dict[str, Any], Decimal | None]:
    custo = custo_usd(
        str(c.get("modelo")),
        int(c.get("entrada") or 0),
        int(c.get("saida") or 0),
        int(c.get("cache_leitura") or 0),
        int(c.get("cache_escrita") or 0),
    )
    item = {
        "modelo": c.get("modelo"),
        "entrada": c.get("entrada"),
        "saida": c.get("saida"),
        "cache_leitura": c.get("cache_leitura"),
        "cache_escrita": c.get("cache_escrita"),
        "latencia_ms": c.get("latencia_ms"),
        "custo_usd": None if custo is None else str(custo),
        # spec 070: o estado que a IA leu nesta chamada (cortado pelo limite das ferramentas)
        "estado_lido": (
            None if c.get("estado_lido") is None else _texto_cortado(c["estado_lido"], limite)
        ),
    }
    return item, custo


def montar_dados(
    resumo: ResumoRodada, *, limite_saida_bytes: int = LIMITE_SAIDA_BYTES
) -> dict[str, Any]:
    """O JSON do rastro de uma rodada (so tipos de JSON; sem cartao nem imagem)."""
    ferramentas = []
    for f in resumo.ferramentas:
        entrada, cortada_e = _truncar(f.get("entrada"), limite_saida_bytes)
        saida, cortada_s = _truncar(f.get("saida"), limite_saida_bytes)
        item: dict[str, Any] = {
            "nome": f.get("nome"),
            "entrada": entrada,
            "saida": saida,
            "erro": bool(f.get("erro")),
            "latencia_ms": f.get("latencia_ms"),
            "truncada": cortada_e or cortada_s,
        }
        if f.get("repetida"):
            item["repetida"] = True  # spec 071: a chamada nao rodou de novo
        ferramentas.append(item)
    chamadas: list[dict[str, Any]] = []
    custos: list[Decimal] = []
    for c in resumo.chamadas_llm:
        item, custo = _chamada_llm(c, limite_saida_bytes)
        chamadas.append(item)
        if custo is not None:
            custos.append(custo)
    return {
        "entradas": [_limpar_texto(t) for t in resumo.entradas],
        "estado": _mudancas_de_estado(resumo.estado_antes, resumo.estado_depois),
        "ferramentas": ferramentas,
        "chamadas_llm": chamadas,
        "texto_final": None if resumo.texto_final is None else _limpar_texto(resumo.texto_final),
        "saidas_enviadas": resumo.saidas_enviadas,
        "handoff": {"solicitado": resumo.handoff_solicitado, "motivo": resumo.motivo_handoff},
        "eventos": [
            {"tipo": tipo, "payload": _truncar(payload, limite_saida_bytes)[0]}
            for tipo, payload in resumo.eventos
        ],
        "custo_usd": str(sum(custos, Decimal(0))) if custos else None,
        "erro": None if resumo.erro is None else _limpar_texto(resumo.erro),
    }


def criar_observador(
    porta: RastroPort, *, limite_saida_bytes: int = LIMITE_SAIDA_BYTES
) -> ObservadorRodada:
    """Observador que grava o rastro da rodada pela `porta`; qualquer falha so vira log."""

    async def rastro(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        try:
            dados = montar_dados(resumo, limite_saida_bytes=limite_saida_bytes)
            await porta.gravar(
                loja_id=ctx.loja_id,
                lead_id=ctx.lead_id,
                conversa_id=ctx.conversa_id,
                dados=dados,
            )
        except Exception:
            log.exception("falha ao gravar o rastro do turno (conversa %s)", ctx.conversa_id)

    return rastro
