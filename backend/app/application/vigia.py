"""Vigia do silencio (M13, #98): nenhuma mensagem do cliente fica sem resposta por mais de 5 min.

Ao registrar uma mensagem do cliente, `entrada/vigia.py` agenda um job para `VIGIA_SEGUNDOS`
depois. O job (`Vigia`) roda sob a trava da conversa e confere se alguma mensagem (da IA ou do
vendedor) saiu depois daquela entrada:

- saiu: nada a fazer;
- nao saiu, dono IA: manda a mensagem de espera (texto nosso) e grava `vigia_disparou`;
- nao saiu, dono vendedor (atribuido ou aguardando): avisa que um vendedor ja vai responder, no
  maximo 1 vez por janela (10 min) por conversa, e grava `vigia_disparou`.

Conferir e enviar acontecem sob a mesma trava, entao nunca corre junto com uma rodada da IA.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import UUID

from app.application.agendamento import TravaConversa
from app.application.agente.conversa_portas import (
    DONO_VENDEDOR,
    RegistroEventos,
    RepositorioProcessamento,
)
from app.application.agente.emoji_saida import ler_voz, sem_emoji_se_proibido
from app.application.agente.repositorio import RepositorioAtendimento
from app.application.agente.texto_resposta import sem_emoji
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.onboarding.guarda import GuardaLiberacao
from app.application.painel.eventos import EventoMensagemNova
from app.application.painel.publicador import (
    PublicadorPainel,
    PublicadorPainelNulo,
    publicar_sem_falhar,
)
from app.application.perfil_atendimento.portas import LeitorPerfilAtivo
from app.domain.metricas import EVENTO_VIGIA_DISPAROU

log = logging.getLogger(__name__)

MENSAGEM_VIGIA = "Recebi sua mensagem, já te respondo 🙂"
TEXTOS_DE_ESPERA = (MENSAGEM_VIGIA, sem_emoji(MENSAGEM_VIGIA))
"""O aviso como fica gravado (com emoji e no perfil sem emoji). Nao responde ao cliente: a varredura
e a recuperacao do turno ignoram a saida com esse texto."""
AVISO_VENDEDOR = "Um vendedor da loja já vai te responder por aqui, só um instante 🙂"
JANELA_AVISO_VENDEDOR_S = 600.0
"""No maximo 1 aviso de "o vendedor ja vai responder" por conversa a cada 10 minutos."""
TRAVA_TTL_S = 60.0


class LeituraVigia(Protocol):
    async def momento_da_entrada(self, conversa_id: UUID, mensagem_id: UUID) -> datetime | None:
        """Quando a mensagem do cliente chegou; None se ela nao existe nessa conversa."""
        ...

    async def houve_saida_apos(self, conversa_id: UUID, instante: datetime) -> bool:
        """Alguma mensagem de saida (IA ou vendedor) depois do instante?"""
        ...


def _agora_utc() -> datetime:
    return datetime.now(UTC)


class Vigia:
    """Corpo do `vigia_job(conversa_id, mensagem_id)`. Devolve False se a trava estava ocupada."""

    def __init__(
        self,
        *,
        conversas: RepositorioProcessamento,
        leitura: LeituraVigia,
        atendimento: RepositorioAtendimento,
        eventos: RegistroEventos,
        canais: Mapping[Canal, CanalPort],
        trava: TravaConversa,
        agora: Callable[[], datetime] = _agora_utc,
        painel: PublicadorPainel | None = None,
        janela_aviso_s: float = JANELA_AVISO_VENDEDOR_S,
        trava_ttl_s: float = TRAVA_TTL_S,
        guarda: GuardaLiberacao | None = None,
        perfis: LeitorPerfilAtivo | None = None,
    ) -> None:
        """`perfis`: com o perfil "emojis: nenhum" da loja em vigor, a mensagem sai sem emoji;
        sem ele (o padrao) o texto e o de sempre."""
        self._conversas = conversas
        self._leitura = leitura
        self._atendimento = atendimento
        self._eventos = eventos
        self._canais = canais
        self._trava = trava
        self._agora = agora
        self._painel = painel or PublicadorPainelNulo()
        self._janela_aviso_s = janela_aviso_s
        self._trava_ttl_s = trava_ttl_s
        self._guarda = guarda
        self._perfis = perfis

    async def __call__(self, conversa_id: UUID, mensagem_id: UUID) -> bool:
        if not await self._trava.adquirir(conversa_id, self._trava_ttl_s):
            return False  # uma rodada da IA esta rodando: o chamador tenta de novo
        try:
            await self._vigiar(conversa_id, mensagem_id)
        finally:
            await self._trava.liberar(conversa_id)
        return True

    async def _vigiar(self, conversa_id: UUID, mensagem_id: UUID) -> None:
        conversa = await self._conversas.obter_conversa(conversa_id)
        entrada_em = await self._leitura.momento_da_entrada(conversa_id, mensagem_id)
        if conversa is None or entrada_em is None:
            return
        if self._guarda is not None and not await self._guarda.ia_atende(
            conversa.loja_id, conversa.canal, conversa.contato
        ):
            return  # loja nao liberada (fora do simulador): nenhum envio automatico
        if await self._leitura.houve_saida_apos(conversa_id, entrada_em):
            return
        agora = self._agora()
        estado = await self._atendimento.obter(conversa.loja_id, conversa.lead_id)
        com_vendedor = conversa.dono == DONO_VENDEDOR
        if com_vendedor:
            ultimo = estado.aviso_vendedor_em
            if ultimo is not None and (agora - ultimo).total_seconds() < self._janela_aviso_s:
                return
            texto = AVISO_VENDEDOR
        else:
            texto = MENSAGEM_VIGIA
        voz = await ler_voz(self._perfis, conversa.loja_id)
        texto = sem_emoji_se_proibido(texto, voz)
        canal = self._canais.get(conversa.canal)
        if canal is None:
            log.warning("vigia: canal %s sem adaptador (conversa %s)", conversa.canal, conversa_id)
            return
        saida = MensagemSaida(
            loja_id=conversa.loja_id,
            canal=conversa.canal,
            destinatario=conversa.contato,
            tipo=TipoMensagem.TEXTO,
            texto=texto,
            midia_url=None,
            perfil_versao_id=voz.versao_id if voz is not None else None,
        )
        await canal.enviar(saida)
        await self._conversas.registrar_saida(conversa_id, saida)
        if com_vendedor:
            await self._atendimento.salvar(
                conversa.loja_id, conversa.lead_id, replace(estado, aviso_vendedor_em=agora)
            )
        payload: dict[str, Any] = {
            "mensagem_id": str(mensagem_id),
            "dono": "vendedor" if com_vendedor else "ia",
        }
        await self._eventos.registrar(
            conversa.loja_id, conversa.lead_id, EVENTO_VIGIA_DISPAROU, payload
        )
        await publicar_sem_falhar(
            self._painel,
            conversa.loja_id,
            EventoMensagemNova(
                lead_id=conversa.lead_id,
                conversa_id=conversa_id,
                autor="ia",
                direcao="saida",
                tipo=saida.tipo.value,
                texto=saida.texto,
                midia_url=None,
                em=agora,
            ),
        )
