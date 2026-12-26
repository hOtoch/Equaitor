"""Vigia do silencio: agendamento no gancho e checagem de 60 s (fila em memoria, relogio fixo)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.application.agendamento import TravaEmMemoria
from app.application.agente.conversa_portas import (
    DONO_IA,
    DONO_VENDEDOR,
    ConversasEmMemoria,
    EventosEmMemoria,
)
from app.application.agente.repositorio import RepositorioAtendimentoEmMemoria
from app.application.canal import Canal, MensagemEntrada, MensagemSaida, TipoMensagem
from app.application.entrada.vigia import (
    VIGIA_SEGUNDOS_PADRAO,
    AgendadorVigiaEmMemoria,
    AgendarVigia,
    id_do_job,
)
from app.application.onboarding import (
    GuardaLiberacao,
    SessoesSimuladorEmMemoria,
    SituacaoLojasEmMemoria,
)
from app.application.relogio import RelogioFalso, RelogioParedeFalso
from app.application.vigia import AVISO_VENDEDOR, MENSAGEM_VIGIA, Vigia
from app.domain.onboarding import SituacaoAgente
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from app.infra.settings import Settings
from tests.unit.application.agente.apoio_processar import CanalEmMemoria

LOJA = uuid4()
LEAD = uuid4()


class ConversasComHorario(ConversasEmMemoria):
    """Conversas em memoria que tambem sabem quando cada saida foi gravada (a `LeituraVigia`)."""

    def __init__(self, parede: RelogioParedeFalso | None = None) -> None:
        super().__init__()
        self.parede = parede or RelogioParedeFalso(self._relogio)
        self.horarios: list[datetime] = []

    async def registrar_saida(self, conversa_id: UUID, msg: MensagemSaida) -> None:
        await super().registrar_saida(conversa_id, msg)
        self.horarios.append(self.parede.agora())

    def saida_externa(self, quando: datetime) -> None:
        """O vendedor (ou a IA) respondeu em `quando`."""
        self.horarios.append(quando)

    async def momento_da_entrada(self, conversa_id: UUID, mensagem_id: UUID) -> datetime | None:
        conversa = self._conversas.get(conversa_id)
        for e in conversa.entradas if conversa else ():
            if e.id == mensagem_id:
                return e.criado_em
        return None

    async def houve_saida_apos(self, conversa_id: UUID, instante: datetime) -> bool:
        return any(h > instante for h in self.horarios)


class LocalizadorFalso:
    def __init__(self) -> None:
        self.ids: dict[str, UUID] = {}

    async def id_da_entrada(self, conversa_id: UUID, msg: MensagemEntrada) -> UUID | None:
        return self.ids.get(msg.id_externo)


@dataclass
class Ambiente:
    conversas: ConversasComHorario
    conversa_id: UUID
    canal: CanalEmMemoria
    eventos: EventosEmMemoria
    atendimento: RepositorioAtendimentoEmMemoria
    trava: TravaEmMemoria
    relogio: RelogioFalso
    vigia: Vigia

    def entrada(self) -> tuple[UUID, datetime]:
        e = self.conversas.adicionar_entrada(self.conversa_id, "oi")
        return e.id, e.criado_em

    def agora(self, quando: datetime) -> None:
        self.conversas.parede.definir(quando)

    def tipos(self) -> list[str]:
        return [e.tipo for e in self.eventos.registrados]


def _ambiente(
    dono: str = DONO_IA,
    guarda: GuardaLiberacao | None = None,
    perfis: object | None = None,
) -> Ambiente:
    conversas = ConversasComHorario()
    conversa_id = conversas.criar_conversa(
        loja_id=LOJA, lead_id=LEAD, canal=Canal.WEBCHAT, contato="sessao-1", dono=dono
    )
    canal = CanalEmMemoria()
    eventos = EventosEmMemoria()
    atendimento = RepositorioAtendimentoEmMemoria()
    relogio = RelogioFalso()
    trava = TravaEmMemoria(relogio)
    vigia = Vigia(
        conversas=conversas,
        leitura=conversas,
        atendimento=atendimento,
        eventos=eventos,
        canais={Canal.WEBCHAT: canal},
        trava=trava,
        agora=conversas.parede.agora,
        guarda=guarda,
        perfis=perfis,  # type: ignore[arg-type]
    )
    return Ambiente(conversas, conversa_id, canal, eventos, atendimento, trava, relogio, vigia)


# --- a checagem -----------------------------------------------------------------------------


async def test_entrada_sem_saida_em_60s_manda_a_mensagem_padrao_e_grava_o_evento() -> None:
    a = _ambiente()
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    assert await a.vigia(a.conversa_id, mensagem_id) is True

    assert a.canal.textos == [MENSAGEM_VIGIA]
    assert a.tipos() == ["vigia_disparou"]
    payload = a.eventos.registrados[0].payload
    assert payload == {"mensagem_id": str(mensagem_id), "dono": "ia"}
    assert len(a.conversas.saidas) == 1  # a saida entra no historico da conversa


async def test_saida_antes_do_vigia_nao_faz_nada() -> None:
    a = _ambiente()
    mensagem_id, chegou = a.entrada()
    a.conversas.saida_externa(chegou + timedelta(seconds=25))  # a IA respondeu
    a.agora(chegou + timedelta(seconds=60))

    assert await a.vigia(a.conversa_id, mensagem_id) is True

    assert a.canal.enviadas == []
    assert a.tipos() == []


async def test_resposta_do_vendedor_tambem_conta_como_saida() -> None:
    a = _ambiente(DONO_VENDEDOR)
    mensagem_id, chegou = a.entrada()
    a.conversas.saida_externa(chegou + timedelta(seconds=40))  # o vendedor respondeu
    a.agora(chegou + timedelta(seconds=60))

    await a.vigia(a.conversa_id, mensagem_id)

    assert a.canal.enviadas == []
    assert a.tipos() == []


async def test_mesma_mensagem_checada_duas_vezes_avisa_uma_vez_so() -> None:
    a = _ambiente()
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    await a.vigia(a.conversa_id, mensagem_id)
    a.agora(chegou + timedelta(seconds=65))
    await a.vigia(a.conversa_id, mensagem_id)  # reentrega do job

    assert a.canal.textos == [MENSAGEM_VIGIA]
    assert a.tipos() == ["vigia_disparou"]


async def test_dono_vendedor_aguardando_recebe_o_aviso_no_maximo_um_por_janela() -> None:
    a = _ambiente(DONO_VENDEDOR)
    m1, t1 = a.entrada()
    a.agora(t1 + timedelta(seconds=60))
    await a.vigia(a.conversa_id, m1)

    assert a.canal.textos == [AVISO_VENDEDOR]
    assert a.tipos() == ["vigia_disparou"]
    assert a.eventos.registrados[0].payload["dono"] == "vendedor"
    estado = await a.atendimento.obter(LOJA, LEAD)
    assert estado.aviso_vendedor_em == t1 + timedelta(seconds=60)

    # outra mensagem 5 min depois, ainda sem resposta: dentro da janela de 10 min, nao avisa
    a.conversas._relogio = t1 + timedelta(minutes=5)
    m2, t2 = a.entrada()
    a.agora(t2 + timedelta(seconds=60))
    await a.vigia(a.conversa_id, m2)
    assert a.canal.textos == [AVISO_VENDEDOR]
    assert a.tipos() == ["vigia_disparou"]

    # passada a janela (10 min desde o ultimo aviso), avisa de novo
    a.conversas._relogio = t1 + timedelta(minutes=15)
    m3, t3 = a.entrada()
    a.agora(t3 + timedelta(seconds=60))
    await a.vigia(a.conversa_id, m3)
    assert a.canal.textos == [AVISO_VENDEDOR, AVISO_VENDEDOR]
    assert a.tipos() == ["vigia_disparou", "vigia_disparou"]


async def test_dono_ia_nao_tem_limite_de_aviso_por_janela() -> None:
    a = _ambiente()
    m1, t1 = a.entrada()
    a.agora(t1 + timedelta(seconds=60))
    await a.vigia(a.conversa_id, m1)
    a.conversas._relogio = t1 + timedelta(minutes=2)
    m2, t2 = a.entrada()
    a.agora(t2 + timedelta(seconds=60))
    await a.vigia(a.conversa_id, m2)
    assert a.canal.textos == [MENSAGEM_VIGIA, MENSAGEM_VIGIA]


async def test_trava_ocupada_adia_e_nao_envia() -> None:
    a = _ambiente()
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    assert await a.trava.adquirir(a.conversa_id, 120.0)  # uma rodada da IA esta rodando

    assert await a.vigia(a.conversa_id, mensagem_id) is False
    assert a.canal.enviadas == []

    await a.trava.liberar(a.conversa_id)
    assert await a.vigia(a.conversa_id, mensagem_id) is True
    assert a.canal.textos == [MENSAGEM_VIGIA]


async def test_trava_e_liberada_mesmo_se_o_envio_falhar() -> None:
    a = _ambiente()

    class CanalQueFalha:
        async def enviar(self, msg: MensagemSaida) -> None:
            raise RuntimeError("canal fora do ar")

    a.vigia = Vigia(
        conversas=a.conversas,
        leitura=a.conversas,
        atendimento=a.atendimento,
        eventos=a.eventos,
        canais={Canal.WEBCHAT: CanalQueFalha()},
        trava=a.trava,
        agora=a.conversas.parede.agora,
    )
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    with pytest.raises(RuntimeError, match="canal fora do ar"):
        await a.vigia(a.conversa_id, mensagem_id)
    assert await a.trava.adquirir(a.conversa_id, 10.0)  # nao ficou presa
    assert a.tipos() == []


async def test_conversa_ou_mensagem_inexistente_nao_faz_nada() -> None:
    a = _ambiente()
    assert await a.vigia(uuid4(), uuid4()) is True
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    assert await a.vigia(a.conversa_id, uuid4()) is True
    assert a.canal.enviadas == [] and a.tipos() == []
    assert mensagem_id  # a mensagem real continua valendo


# --- o gancho que agenda --------------------------------------------------------------------


def _msg(id_externo: str, recebida_em: datetime) -> MensagemEntrada:
    return MensagemEntrada(
        loja_id=LOJA,
        canal=Canal.WEBCHAT,
        id_externo=id_externo,
        remetente="sessao-1",
        tipo=TipoMensagem.TEXTO,
        texto="oi",
        midia_url=None,
        recebida_em=recebida_em,
    )


def test_prazo_padrao_do_vigia_e_de_5_minutos() -> None:
    """Decisao do dono (2026-12-25): era 60 s."""
    assert VIGIA_SEGUNDOS_PADRAO == 300.0
    assert Settings.model_fields["vigia_segundos"].default == VIGIA_SEGUNDOS_PADRAO


async def test_gancho_agenda_a_checagem_para_60s_depois_da_mensagem() -> None:
    parede = RelogioParedeFalso()
    localizar, fila = LocalizadorFalso(), AgendadorVigiaEmMemoria()
    mensagem_id = uuid4()
    localizar.ids["ext-1"] = mensagem_id
    gancho = AgendarVigia(localizar=localizar, agendador=fila, vigia_segundos=60.0)
    conversa_id = uuid4()

    await gancho(conversa_id, _msg("ext-1", parede.agora()))

    assert fila.jobs == {id_do_job(mensagem_id): (conversa_id, mensagem_id, 60.0)}


async def test_gancho_mensagem_entregue_com_atraso_nao_dispara_o_aviso_na_hora() -> None:
    """Regressao (conversa de 2026-12, reportada em 2026-12-25): "Recebi sua mensagem, ja te
    respondo" saiu junto da resposta da IA, no mesmo minuto da mensagem do cliente. A espera
    descontava a hora do WhatsApp: entregue com 60 s ou mais de atraso, ela virava zero."""
    parede = RelogioParedeFalso()
    localizar, fila = LocalizadorFalso(), AgendadorVigiaEmMemoria()
    localizar.ids["ext-1"] = mensagem_id = uuid4()
    gancho = AgendarVigia(localizar=localizar, agendador=fila, vigia_segundos=60.0)

    await gancho(uuid4(), _msg("ext-1", parede.agora() - timedelta(seconds=90)))

    assert fila.jobs[id_do_job(mensagem_id)][2] == 60.0


async def test_gancho_e_idempotente_pela_mensagem() -> None:
    parede = RelogioParedeFalso()
    localizar, fila = LocalizadorFalso(), AgendadorVigiaEmMemoria()
    localizar.ids["ext-1"] = uuid4()
    gancho = AgendarVigia(localizar=localizar, agendador=fila)
    conversa_id = uuid4()

    await gancho(conversa_id, _msg("ext-1", parede.agora()))
    await gancho(conversa_id, _msg("ext-1", parede.agora()))  # reentrega do webhook

    assert len(fila.jobs) == 1


async def test_gancho_sem_a_mensagem_gravada_nao_agenda() -> None:
    fila = AgendadorVigiaEmMemoria()
    gancho = AgendarVigia(localizar=LocalizadorFalso(), agendador=fila)
    await gancho(uuid4(), _msg("desconhecida", datetime.now().astimezone()))
    assert fila.jobs == {}


async def test_do_gancho_ao_job_a_mensagem_sem_resposta_recebe_o_aviso() -> None:
    a = _ambiente()
    localizar, fila = LocalizadorFalso(), AgendadorVigiaEmMemoria()
    gancho = AgendarVigia(localizar=localizar, agendador=fila, vigia_segundos=60.0)
    sem_resposta, chegou = a.entrada()
    com_resposta, chegou2 = a.entrada()
    localizar.ids["a"], localizar.ids["b"] = sem_resposta, com_resposta
    await gancho(a.conversa_id, _msg("a", chegou))
    await gancho(a.conversa_id, _msg("b", chegou2))
    a.conversas.saida_externa(chegou2 + timedelta(seconds=20))  # a IA respondeu so a segunda
    a.agora(chegou2 + timedelta(seconds=61))

    assert await fila.rodar(a.vigia) == 2

    # a primeira entrada tambem ficou coberta pela resposta que saiu depois dela
    assert a.canal.enviadas == []


def _guarda(situacao: SituacaoAgente, *, simulador: bool = False) -> GuardaLiberacao:
    situacoes = SituacaoLojasEmMemoria()
    situacoes.adicionar(LOJA, "Loja", "d@x.com", situacao)
    sessoes = SessoesSimuladorEmMemoria()
    if simulador:
        sessoes.sessoes.add((LOJA, "sessao-1"))
    return GuardaLiberacao(situacoes, sessoes)


@pytest.mark.parametrize("dono", [DONO_IA, DONO_VENDEDOR])
async def test_nao_envia_loja_nao_liberada(dono: str) -> None:
    a = _ambiente(dono, _guarda(SituacaoAgente.AGUARDANDO_LIBERACAO))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    assert await a.vigia(a.conversa_id, mensagem_id) is True

    assert a.canal.enviadas == []
    assert a.tipos() == []
    assert a.conversas.saidas == []


async def test_vigia_da_sessao_do_simulador_envia_mesmo_sem_liberacao() -> None:
    a = _ambiente(DONO_IA, _guarda(SituacaoAgente.AGUARDANDO_LIBERACAO, simulador=True))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    await a.vigia(a.conversa_id, mensagem_id)
    assert a.canal.textos == [MENSAGEM_VIGIA]


async def test_vigia_envia_com_a_loja_liberada() -> None:
    a = _ambiente(DONO_IA, _guarda(SituacaoAgente.LIBERADO))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    await a.vigia(a.conversa_id, mensagem_id)
    assert a.canal.textos == [MENSAGEM_VIGIA]


async def test_vigia_cala_com_a_ia_fora_do_horario() -> None:
    """Spec 034 (SCRUM-203): o turno calado pelo horario nao manda nem a mensagem da vigia."""
    from .apoio_horario_ia import FORA, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario

    a = _ambiente(DONO_IA, guarda_com_horario(LOJA, SEGUNDA_A_SEXTA_9_18, Relogio(FORA)))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    assert await a.vigia(a.conversa_id, mensagem_id) is True

    assert a.canal.enviadas == []
    assert a.tipos() == []


async def test_vigia_envia_com_a_ia_dentro_do_horario() -> None:
    from .apoio_horario_ia import DENTRO, SEGUNDA_A_SEXTA_9_18, Relogio, guarda_com_horario

    a = _ambiente(DONO_IA, guarda_com_horario(LOJA, SEGUNDA_A_SEXTA_9_18, Relogio(DENTRO)))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))
    await a.vigia(a.conversa_id, mensagem_id)
    assert a.canal.textos == [MENSAGEM_VIGIA]


class _LeitorDeVoz:
    def __init__(self, perfil: PerfilAtendimento | None) -> None:
        self.perfil = perfil

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        return self.perfil


def _voz(versao: UUID | None) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.DESCONTRAIDO,
            emoji=UsoEmoji.POUCOS,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
        ),
        versao_id=versao,
    )


@pytest.mark.parametrize("dono", [DONO_IA, DONO_VENDEDOR])
async def test_aviso_leva_a_versao(dono: str) -> None:
    """EQ-326 (spec 045): o aviso do vigia grava a versao do perfil em vigor."""
    versao = uuid4()
    a = _ambiente(dono=dono, perfis=_LeitorDeVoz(_voz(versao)))
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    assert await a.vigia(a.conversa_id, mensagem_id) is True

    assert [m.perfil_versao_id for m in a.canal.enviadas] == [versao]
    assert [m.perfil_versao_id for _, m in a.conversas.saidas] == [versao]


async def test_aviso_sem_perfil_sai_sem_versao() -> None:
    a = _ambiente()
    mensagem_id, chegou = a.entrada()
    a.agora(chegou + timedelta(seconds=60))

    await a.vigia(a.conversa_id, mensagem_id)

    assert [m.perfil_versao_id for m in a.canal.enviadas] == [None]
