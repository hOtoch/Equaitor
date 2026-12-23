"""Envio da resposta em ate 3 mensagens curtas (spec 015, T5).

Caso real de 2026-12-07 (simulador, loja demo): a resposta 14 da IA (estimativa da troca + preco
com troca + pergunta da tela) saia numa parede de texto so; o dono pediu mensagens menores. O
resumo do pedido (resposta 30) tem que sair inteiro, e o audio nao e partido.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from app.adapters.outbound.audio.tts_fake import TTSFake
from app.adapters.outbound.llm.fake import RespostaRoteirizada
from app.application.audio_saida import ResponderEmAudio
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.relogio import RelogioFalso

from ..test_audio_saida import ArmazenamentoMemoria
from .apoio_processar import (
    COMPRA_HOJE_12X,
    INTERESSE_16,
    CanalEmMemoria,
    Cenario,
    chamada,
    criar_cenario,
    texto,
)

# Resposta 14 do caso real (anonimizada: sem nome nem telefone): 1 paragrafo de ~400 caracteres.
RESPOSTA_14 = (
    "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 se estiver sem detalhes. "
    "É uma boa troca, e o vendedor confere tudo com você na hora da entrega. "
    "Com a troca, o iPhone 16 Pro Max 256GB novo fica a partir de R$ 3.950,00 no Pix "
    "ou 18x a partir de R$ 255,96 no cartão. "
    "A tela dele está trincada ou com algum dano?"
)
PERGUNTA_14 = "A tela dele está trincada ou com algum dano?"

TRES_PARAGRAFOS = (
    "O iPhone 16 Pro Max 256GB novo é um dos mais pedidos, com câmera excelente e bateria "
    "que dura o dia todo, ótimo para quem usa muito o celular no trabalho e nas redes sociais.\n\n"
    "Ele chega com a bateria nova e a nota fiscal da loja, e a gente confere o aparelho "
    "com você na hora da retirada, sem pressa e sem cobrança de nada a mais por isso.\n\n"
    "Você pretende dar um aparelho usado na troca?"
)


class RelogioComLog(RelogioFalso):
    def __init__(self, log: list[tuple[str, Any]]) -> None:
        super().__init__()
        self._log = log

    async def dormir(self, segundos: float) -> None:
        self._log.append(("pausa", segundos))
        await super().dormir(segundos)


class CanalComDigitando(CanalEmMemoria):
    """Canal do WhatsApp: tem `digitando`. `falha_no_envio`: numero do envio que falha (1, 2...)."""

    def __init__(self, log: list[tuple[str, Any]], falha_no_envio: int | None = None) -> None:
        super().__init__()
        self.log = log
        self._falha = falha_no_envio
        self._envios = 0

    async def enviar(self, msg: MensagemSaida) -> None:
        self._envios += 1
        if self._envios == self._falha:
            raise RuntimeError("canal fora do ar")
        self.log.append(("enviar", msg.texto))
        await super().enviar(msg)

    async def digitando(self, loja_id: UUID, destinatario: str, segundos: float) -> None:
        self.log.append(("digitando", segundos))


class CanalSemDigitando(CanalEmMemoria):
    """Webchat e Instagram: so `enviar`."""


async def _cenario(
    respostas: list[Any],
    canal: CanalPort | None = None,
    *,
    parte_limite: int | None = 300,
    pausa_s: float = 1.5,
    log: list[tuple[str, Any]] | None = None,
    **extra: Any,
) -> Cenario:
    return await criar_cenario(
        respostas,
        relogio=RelogioComLog(log if log is not None else []),
        canais={Canal.WEBCHAT: canal} if canal is not None else None,
        parte_limite=parte_limite,
        pausa_s=pausa_s,
        **extra,
    )


async def test_resposta_longa_sai_em_partes_com_digitando_entre_elas() -> None:
    log: list[tuple[str, Any]] = []
    canal = CanalComDigitando(log)
    c = await _cenario([texto(TRES_PARAGRAFOS)], canal, log=log)

    await c.turno("quero saber do iphone 16 pro max")

    enviadas = canal.textos
    assert 2 <= len(enviadas) <= 3
    assert " ".join(" ".join(enviadas).split()) == " ".join(TRES_PARAGRAFOS.split())  # nada some
    assert enviadas[-1].endswith("troca?")  # a pergunta fica na ultima
    assert all(not p.rstrip().endswith("?") for p in enviadas[:-1])
    # antes de cada parte depois da primeira: digitando e pausa, nessa ordem
    esperado: list[tuple[str, Any]] = [("enviar", enviadas[0])]
    for parte in enviadas[1:]:
        esperado += [("digitando", 1.5), ("pausa", 1.5), ("enviar", parte)]
    assert log == esperado
    # cada parte e uma saida registrada e publicada no painel
    assert [m.texto for _, m in c.conversas.saidas] == enviadas
    publicadas = [e.texto for _, e in c.painel.publicados if getattr(e, "direcao", None) == "saida"]
    assert publicadas == enviadas


async def test_resposta_ate_o_limite_sai_em_uma_so_sem_digitando_nem_pausa() -> None:
    log: list[tuple[str, Any]] = []
    canal = CanalComDigitando(log)
    curta = "Temos o iPhone 16 em 128GB por R$ 4.830,00 no Pix. Qual cor você prefere?"
    c = await _cenario([texto(curta)], canal, log=log)

    await c.turno("tem iphone 16?")

    assert canal.textos == [curta]
    assert log == [("enviar", curta)]


async def test_caso_real_2026_12_07_resposta_14_sai_em_2_mensagens() -> None:
    assert len(RESPOSTA_14) > 300
    log: list[tuple[str, Any]] = []
    canal = CanalComDigitando(log)
    c = await _cenario([texto(RESPOSTA_14)], canal, log=log)

    await c.turno("256gb")

    assert len(canal.textos) == 2
    assert canal.textos[-1] == PERGUNTA_14
    assert "R$ 1.050,00" in canal.textos[0] and "R$ 3.950,00" in canal.textos[0]
    assert [e for e, _ in log] == ["enviar", "digitando", "pausa", "enviar"]


async def test_canal_sem_digitando_recebe_as_partes_em_ordem_e_sem_erro() -> None:
    """Webchat (simulador do painel) e Instagram: as partes saem, sem o indicador."""
    canal = CanalSemDigitando()
    c = await _cenario([texto(RESPOSTA_14)], canal)

    await c.turno("256gb")

    assert len(canal.textos) == 2
    assert canal.textos[-1] == PERGUNTA_14
    assert c.relogio.dormidos == [1.5]  # a pausa vale em qualquer canal
    publicadas = [e.texto for _, e in c.painel.publicados if getattr(e, "direcao", None) == "saida"]
    assert publicadas == canal.textos


async def test_falha_no_indicador_de_digitando_nao_interrompe_as_partes() -> None:
    class DigitandoQuebrado(CanalComDigitando):
        async def digitando(self, loja_id: UUID, destinatario: str, segundos: float) -> None:
            raise RuntimeError("evolution fora do ar")

    canal = DigitandoQuebrado([])
    c = await _cenario([texto(RESPOSTA_14)], canal)

    await c.turno("256gb")

    assert len(canal.textos) == 2


async def test_falha_na_segunda_parte_interrompe_as_seguintes_sem_duplicar() -> None:
    log: list[tuple[str, Any]] = []
    canal = CanalComDigitando(log, falha_no_envio=2)
    c = await _cenario([texto(TRES_PARAGRAFOS)], canal, parte_limite=200, log=log)

    with pytest.raises(RuntimeError):
        await c.turno("quero saber do iphone 16 pro max")

    assert len(canal.textos) == 1  # so a primeira saiu; a 3a nao
    assert [m.texto for _, m in c.conversas.saidas] == canal.textos
    assert len(set(canal.textos)) == len(canal.textos)
    # nada reenviado depois: uma nova rodada sem mensagem nova do cliente nao manda nada
    await c.caso(c.conversa_id)
    assert len(canal.textos) == 1


async def test_audio_sai_inteiro_em_uma_so_saida() -> None:
    audio = ResponderEmAudio(TTSFake(), ArmazenamentoMemoria(), base_midia="http://api.local")
    canal = CanalComDigitando([])
    c = await _cenario([texto(RESPOSTA_14)], canal, audio_saida=audio)
    c.conversas.adicionar_entrada(
        c.conversa_id, None, tipo="audio", midia_url="http://api.local/midias/x.webm"
    )

    await c.caso(c.conversa_id)

    assert [m.tipo for m in canal.enviadas] == [TipoMensagem.AUDIO]
    assert c.relogio.dormidos == []


async def test_resumo_do_pedido_sai_inteiro_mesmo_acima_do_limite() -> None:
    """Resposta 30 do caso real: 'Confere seu pedido:' e a ficha toda numa mensagem so."""
    log: list[tuple[str, Any]] = []
    canal = CanalComDigitando(log)
    c = await _cenario(
        [
            RespostaRoteirizada(
                chamadas=[
                    chamada("a1", "registrar_interesse", INTERESSE_16),
                    chamada("a2", "consultar_estoque", INTERESSE_16),
                    chamada("a3", "registrar_usado", {"tem_troca": False}),
                    chamada("a4", "registrar_compra", {**COMPRA_HOJE_12X, "parcelas": 10}),
                    chamada("a5", "calcular_proposta", None),
                ]
            ),
            texto("Vamos fechar?"),
            RespostaRoteirizada(chamadas=[chamada("a6", "calcular_proposta", None)]),
            texto("Segue o resumo."),
        ],
        canal,
        parte_limite=60,  # menor que a ficha
        log=log,
    )

    await c.turno("quero o iphone 16 128 preto, nao tenho troca, credito em 10x, compro hoje")

    log.clear()
    antes = len(canal.textos)  # a oferta do 1o turno pode sair em partes
    await c.turno("sim")

    ficha = canal.textos[antes:]
    assert len(ficha) == 1
    assert ficha[0].startswith("Confere seu pedido:")
    assert len(ficha[0]) > 60
    assert [e for e, _ in log] == ["enviar"]


async def test_sem_limite_configurado_a_resposta_sai_inteira() -> None:
    """Quem nao configura o limite (evals, testes antigos) segue com 1 mensagem."""
    canal = CanalComDigitando([])
    c = await _cenario([texto(RESPOSTA_14)], canal, parte_limite=None)

    await c.turno("256gb")

    assert canal.textos == [RESPOSTA_14]
