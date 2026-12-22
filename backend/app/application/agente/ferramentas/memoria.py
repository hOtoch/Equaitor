"""Ferramenta `anotar_contexto` (spec 075): o que o cliente conta sobre si.

Quem decide e o codigo: o trecho precisa estar na fala do cliente neste turno e nao pode ser
assunto sensivel. O que nao se anota nao e erro: o LLM recebe o motivo e segue a conversa.
Nenhum fato entra em decisao de negocio.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from app.application.agente.contexto import ContextoFerramentas, ErroFerramenta
from app.application.agente.estado import EstadoAtendimento, fatos_do_estado
from app.application.llm import DefinicaoFerramenta
from app.domain.memoria import (
    FatoCliente,
    TipoFato,
    anotar_fato,
    assunto_sensivel,
    trecho_na_fala,
)

from ._comum import Ferramenta, _objeto, _Saida, _texto_obrigatorio, _txt

_FORA_DA_FALA = "o trecho não está na fala do cliente"
_SENSIVEL = "assunto pessoal sensível: não se anota"
_TIPOS = [t.value for t in TipoFato]


def _tipo(entrada: dict[str, Any]) -> TipoFato:
    texto = _texto_obrigatorio(entrada, "tipo")
    try:
        return TipoFato(texto.lower())
    except ValueError:
        raise ErroFerramenta(f"Tipo inválido: {texto!r}. Use um de: {', '.join(_TIPOS)}.") from None


async def _anotar_contexto(
    entrada: dict[str, Any], estado: EstadoAtendimento, ctx: ContextoFerramentas
) -> _Saida:
    tipo = _tipo(entrada)
    trecho = _texto_obrigatorio(entrada, "trecho")
    if ctx.fala_do_cliente is None or not trecho_na_fala(trecho, ctx.fala_do_cliente):
        return _Saida({"status": "nao_anotado", "motivo": _FORA_DA_FALA}, estado)
    if assunto_sensivel(trecho):
        return _Saida({"status": "nao_anotado", "motivo": _SENSIVEL}, estado)
    fatos = anotar_fato(fatos_do_estado(estado), FatoCliente(tipo, trecho))
    anotados = [{"tipo": f.tipo.value, "texto": f.texto} for f in fatos]
    return _Saida(
        {"status": "anotado", "sobre_o_cliente": anotados},
        replace(estado, fatos_cliente=tuple(dict(f) for f in anotados)),
    )


_DEF_ANOTAR_CONTEXTO = DefinicaoFerramenta(
    nome="anotar_contexto",
    descricao=(
        "Anota o que o cliente contou sobre ele (para quem é, por que troca, ocasião, "
        "preferência), com o trecho da fala."
    ),
    esquema_json=_objeto(
        {
            "tipo": {
                "type": "string",
                "enum": _TIPOS,
                "description": "motivo = por que troca ou o problema do aparelho atual.",
            },
            "trecho": _txt("O que o cliente escreveu, com as palavras dele.", nulo=False),
        }
    ),
    estrita=False,
)


FERRAMENTAS: list[Ferramenta] = [Ferramenta(_DEF_ANOTAR_CONTEXTO, _anotar_contexto)]
