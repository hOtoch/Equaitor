"""Lembrete da visita a loja (spec 073, EQ-563): quem recebe, uma vez so, sem LLM.

Caso de 2026-12-21: o cliente combinou "amanha as 15" e nada foi registrado nem lembrado.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest

from app.application.agendamento import TravaEmMemoria
from app.application.agente.transcricao import RepositorioTranscricaoEmMemoria
from app.application.canal import Canal, MensagemSaida, TipoMensagem
from app.application.lembrete_visita import (
    EVENTO_LEMBRETE_VISITA,
    EnviarLembretesVisita,
    LembreteDevido,
)
from app.application.llm import BlocoTexto
from app.application.painel.eventos import EventoPainel
from app.domain.kanban import Etapa

# 13:00 na loja (UTC-3) do dia 22/12/2026
AGORA = datetime(2026, 12, 22, 16, 0, tzinfo=UTC)
ENDERECO = "Rua Voluntários da Pátria, 1450, loja 3, em Santana"
APARELHO = "iPhone 17 Pro 256GB Cosmic Orange"


def _visita(**mudancas: Any) -> dict[str, Any]:
    visita = {
        "data": "2026-12-22",
        "hora": "15:00",
        "periodo": None,
        "aparelho": APARELHO,
        "sku": "IPH17PRO-256",
        "lembrete_em": "2026-12-22T13:00:00",
        "lembrete_enviado": False,
        "cancelada": False,
        "aviso_pendente": False,
    }
    return {**visita, **mudancas}


def _devido(**mudancas: Any) -> LembreteDevido:
    base = LembreteDevido(
        loja_id=uuid4(),
        lead_id=uuid4(),
        conversa_id=uuid4(),
        canal=Canal.WEBCHAT,
        contato="5511999990000",
        dono="ia",
        etapa=Etapa.COM_O_VENDEDOR,
        nome_cliente="Ana",
        nome_perfil=None,
        visita=_visita(),
        endereco=ENDERECO,
    )
    return replace(base, **mudancas)


class Repositorio:
    """Devolve tudo o que tem (quem decide e o caso de uso); `marcar_enviado` grava no dict."""

    def __init__(self, *devidos: LembreteDevido) -> None:
        self.itens = list(devidos)
        self.marcados: list[UUID] = []
        self.consultas: list[datetime] = []
        self.mudou_no_caminho = False

    async def devidos(self, agora: datetime) -> list[LembreteDevido]:
        self.consultas.append(agora)
        return list(self.itens)

    async def marcar_enviado(self, loja_id: UUID, lead_id: UUID, visita: dict[str, Any]) -> bool:
        for i, item in enumerate(self.itens):
            if (item.loja_id, item.lead_id) == (loja_id, lead_id):
                if self.mudou_no_caminho or item.visita != visita or visita["lembrete_enviado"]:
                    return False
                self.itens[i] = replace(item, visita={**visita, "lembrete_enviado": True})
                self.marcados.append(lead_id)
                return True
        return False


class Canais:
    def __init__(self, *, quebra_para: str | None = None) -> None:
        self.enviadas: list[MensagemSaida] = []
        self.registradas: list[tuple[UUID, MensagemSaida]] = []
        self.quebra_para = quebra_para

    async def enviar(self, msg: MensagemSaida) -> None:
        if msg.destinatario == self.quebra_para:
            raise RuntimeError("canal fora do ar")
        self.enviadas.append(msg)

    async def registrar_saida(self, conversa_id: UUID, msg: MensagemSaida) -> None:
        self.registradas.append((conversa_id, msg))


class Eventos:
    def __init__(self) -> None:
        self.registrados: list[tuple[UUID, UUID, str, dict[str, Any]]] = []

    async def registrar(
        self, loja_id: UUID, lead_id: UUID, tipo: str, payload: dict[str, Any]
    ) -> None:
        self.registrados.append((loja_id, lead_id, tipo, payload))


class Painel:
    def __init__(self) -> None:
        self.publicados: list[EventoPainel] = []

    async def publicar(self, loja_id: UUID, evento: EventoPainel) -> None:
        self.publicados.append(evento)


class Guarda:
    def __init__(self, liberada: bool = True) -> None:
        self.liberada = liberada

    async def loja_liberada(self, loja_id: UUID) -> bool:
        return self.liberada


class Relogio:
    def __init__(self) -> None:
        self.segundos = 0.0

    def agora(self) -> float:
        return self.segundos


class Cenario:
    def __init__(
        self,
        *devidos: LembreteDevido,
        agora: datetime = AGORA,
        liberada: bool = True,
        quebra_para: str | None = None,
    ) -> None:
        self.agora = agora
        self.repo = Repositorio(*devidos)
        self.canais = Canais(quebra_para=quebra_para)
        self.transcricao = RepositorioTranscricaoEmMemoria()
        self.eventos = Eventos()
        self.painel = Painel()
        self.trava = TravaEmMemoria(Relogio())
        self.caso = EnviarLembretesVisita(
            visitas=self.repo,
            guarda=Guarda(liberada),
            saidas=self.canais,
            transcricao=self.transcricao,
            eventos=self.eventos,
            canais={Canal.WEBCHAT: self.canais},
            agora=lambda: self.agora,
            painel=self.painel,
            trava=self.trava,
        )

    async def nada_foi_enviado(self) -> None:
        assert await self.caso() == 0
        assert self.canais.enviadas == []
        assert self.canais.registradas == []
        assert self.eventos.registrados == []
        assert self.repo.marcados == []


async def test_manda_o_lembrete_na_hora_como_mensagem_da_ia_e_grava_o_evento() -> None:
    devido = _devido()
    c = Cenario(devido)

    assert await c.caso() == 1

    texto = (
        "Oi, Ana! Passando pra lembrar da sua visita hoje às 15h pra ver o "
        f"{APARELHO}. Estamos na {ENDERECO}. Até já!"
    )
    (saida,) = c.canais.enviadas
    assert saida.texto == texto
    assert (saida.loja_id, saida.destinatario) == (devido.loja_id, devido.contato)
    assert (saida.canal, saida.tipo) == (Canal.WEBCHAT, TipoMensagem.TEXTO)
    assert c.canais.registradas == [(devido.conversa_id, saida)]
    (mensagem,) = await c.transcricao.listar(devido.conversa_id)
    assert mensagem.papel == "assistant"
    assert mensagem.blocos == [BlocoTexto(texto)]
    assert c.repo.marcados == [devido.lead_id]
    assert c.eventos.registrados == [
        (
            devido.loja_id,
            devido.lead_id,
            EVENTO_LEMBRETE_VISITA,
            {
                "data": "2026-12-22",
                "hora": "15:00",
                "periodo": None,
                "lembrete_em": "2026-12-22T13:00:00",
            },
        )
    ]
    assert EVENTO_LEMBRETE_VISITA == "lembrete_visita"
    assert len(c.painel.publicados) == 1
    # o banco compara `lembrete_em` (hora da loja, sem fuso) com a hora da loja
    assert c.repo.consultas == [datetime(2026, 12, 22, 13, 0)]


async def test_rodar_de_novo_um_minuto_depois_nao_manda_outro() -> None:
    c = Cenario(_devido())
    assert await c.caso() == 1

    c.agora = AGORA + timedelta(minutes=1)

    assert await c.caso() == 0
    assert len(c.canais.enviadas) == 1
    assert len(c.eventos.registrados) == 1


@pytest.mark.parametrize(
    "devido",
    [
        pytest.param(_devido(visita=_visita(cancelada=True)), id="visita-cancelada"),
        pytest.param(_devido(visita=_visita(lembrete_enviado=True)), id="ja-enviado"),
        pytest.param(_devido(visita=_visita(lembrete_em=None)), id="sem-lembrete"),
        pytest.param(
            _devido(visita=_visita(lembrete_em="2026-12-22T13:01:00")), id="lembrete-no-futuro"
        ),
        pytest.param(_devido(dono="vendedor"), id="ia-desligada-no-lead"),
        pytest.param(_devido(etapa=Etapa.VENDA_FECHADA), id="venda-ja-fechada"),
    ],
)
async def test_nao_manda_o_lembrete(devido: LembreteDevido) -> None:
    await Cenario(devido).nada_foi_enviado()


async def test_ia_suspensa_ou_fora_do_horario_na_loja_nao_manda() -> None:
    await Cenario(_devido(), liberada=False).nada_foi_enviado()


@pytest.mark.parametrize(
    ("visita", "agora"),
    [
        pytest.param(_visita(), AGORA + timedelta(hours=2), id="na-hora-da-visita"),
        pytest.param(_visita(), AGORA + timedelta(days=1), id="no-dia-seguinte"),
        pytest.param(
            _visita(hora=None, periodo="tarde"),
            AGORA + timedelta(hours=5),
            id="periodo-acabou",
        ),
        pytest.param(_visita(hora=None), AGORA + timedelta(days=1), id="so-o-dia-ja-passou"),
    ],
)
async def test_lembrete_atrasado_alem_da_visita_nao_sai(
    visita: dict[str, Any], agora: datetime
) -> None:
    """O texto fala em "hoje": com o worker parado, nao sai depois da visita."""
    await Cenario(_devido(visita=visita), agora=agora).nada_foi_enviado()


@pytest.mark.parametrize(
    ("visita", "trecho"),
    [
        (_visita(hora=None, periodo="tarde"), "sua visita hoje à tarde"),
        (_visita(hora=None, aparelho=None), "sua visita hoje."),
    ],
)
async def test_visita_com_so_o_periodo_ou_o_dia(visita: dict[str, Any], trecho: str) -> None:
    c = Cenario(_devido(visita=visita))

    assert await c.caso() == 1
    assert trecho in (c.canais.enviadas[0].texto or "")


@pytest.mark.parametrize(
    ("nome", "perfil", "abertura"),
    [
        (None, "Bruno Souza", "Oi, Bruno!"),
        (None, "Loja do Zé 24h", "Oi!"),
        ("Carla", "Bruno Souza", "Oi, Carla!"),
    ],
)
async def test_nome_dito_na_conversa_ou_o_do_perfil(
    nome: str | None, perfil: str | None, abertura: str
) -> None:
    c = Cenario(_devido(nome_cliente=nome, nome_perfil=perfil))

    await c.caso()

    assert (c.canais.enviadas[0].texto or "").startswith(f"{abertura} Passando")


async def test_conversa_em_atendimento_espera_a_proxima_rodada() -> None:
    devido = _devido()
    c = Cenario(devido)
    await c.trava.adquirir(devido.conversa_id, 60)

    await c.nada_foi_enviado()

    await c.trava.liberar(devido.conversa_id)
    assert await c.caso() == 1
    assert await c.trava.adquirir(devido.conversa_id, 60)  # o envio devolveu a trava


async def test_visita_que_mudou_no_caminho_nao_recebe_o_lembrete_velho() -> None:
    c = Cenario(_devido())
    c.repo.mudou_no_caminho = True

    await c.nada_foi_enviado()


async def test_canal_desconhecido_nao_gasta_o_lembrete() -> None:
    await Cenario(_devido(canal=Canal.WHATSAPP)).nada_foi_enviado()


async def test_falha_no_envio_nao_repete_e_nao_atrapalha_os_outros() -> None:
    quebrado = _devido(contato="5511000000000")
    bom = _devido()
    c = Cenario(quebrado, bom, quebra_para=quebrado.contato)

    assert await c.caso() == 1

    assert [m.destinatario for m in c.canais.enviadas] == [bom.contato]
    assert [e[1] for e in c.eventos.registrados] == [bom.lead_id]
    # marcado antes do envio: na duvida, nao repete a mensagem ao cliente
    assert c.repo.marcados == [quebrado.lead_id, bom.lead_id]
    assert await c.caso() == 0
