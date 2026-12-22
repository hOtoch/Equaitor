"""Casos de uso do painel. O dominio (`kanban`) decide se um movimento e valido."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from app.application.agente.acordo import quando_da_retirada, resumo_retirada
from app.application.agente.estado import (
    EstadoAtendimento,
    aparelho_desejado,
    fatos_do_estado,
)
from app.application.auth.modelos import Solicitante
from app.application.canal import Canal, CanalPort, MensagemSaida, TipoMensagem
from app.application.config.modelos import ErroCampo, ErrosDeValidacao
from app.application.followup import RepositorioConfigFollowup
from app.application.handoff import (
    CasosHandoff,
    ConflitoDono,
    LeadNaoEncontrado,
    ResumoHandoff,
)
from app.application.painel.eventos import EventoEtapaMudou, EventoLeadRemovido, EventoMensagemNova
from app.application.painel.portas import (
    DONO_IA,
    DONO_VENDEDOR,
    EventoRegistro,
    LeadRegistro,
    MensagemRegistro,
    RepositorioPainel,
    VistosLead,
)
from app.application.painel.publicador import PublicadorPainel, publicar_sem_falhar
from app.application.simulador.conversa_de_teste import e_conversa_de_teste
from app.domain.acesso import Papel
from app.domain.equipe import pode_ver_lead
from app.domain.ficha import pendencias
from app.domain.followup import ConfigFollowup, FatosFollowup, data_do_recontato
from app.domain.kanban import Ator, Etapa, MovimentoInvalido, mover_manual_com_evento
from app.domain.pendencia import Pendencia, pendencia_de, precisa_de_voce


class MovimentoEtapaInvalido(Exception):
    """O kanban recusou o movimento manual (regra do dominio)."""

    def __init__(self, motivo: str) -> None:
        super().__init__(motivo)
        self.motivo = motivo


@dataclass(frozen=True, slots=True)
class CardLead:
    """O que o card do kanban precisa."""

    id: UUID
    nome: str | None
    telefone: str
    canal: Canal
    etapa: Etapa
    etapa_desde: datetime
    dono: str
    """`ia` ou `vendedor:<id>`."""
    vendedor_id: UUID | None
    vendedor_nome: str | None
    aparelho_desejado: str | None
    valor_estimado: Decimal | None
    criado_em: datetime
    ultima_mensagem_em: datetime | None = None
    """Mensagem mais recente de qualquer autor; a Lista ordena por ela (`?? criado_em`)."""
    pendencia: Pendencia = field(default_factory=Pendencia.vazia)
    """O que espera um humano, para o login que pediu (vazia fora da Lista/kanban)."""


@dataclass(frozen=True, slots=True)
class ResumoPendencias:
    """As conversas que "precisam de voce" para o login: alimenta o menu e a aba (spec 047)."""

    total: int
    leads: list[UUID]
    """Da mensagem mais recente para a mais antiga."""


@dataclass(frozen=True, slots=True)
class ColunaKanban:
    etapa: Etapa
    leads: list[CardLead]

    @property
    def nome(self) -> str:
        return self.etapa.nome_exibicao


@dataclass(frozen=True, slots=True)
class RetiradaLead:
    """Retirada na loja ou entrega por motoboy combinada com o cliente (`estado.retirada`)."""

    modo: str
    """`loja` ou `motoboy`."""
    descricao: str | None
    """Frase pronta para o vendedor (a mesma do resumo do handoff)."""
    quando: str | None
    """So o momento: `sabado, 28/11, as 10h` ou o aviso de dia a combinar."""
    a_combinar: bool
    data: date | None
    hora: str | None
    periodo: str | None
    endereco: str | None
    horario_a_confirmar: bool


@dataclass(frozen=True, slots=True)
class IndicacaoLead:
    nome: str
    telefone: str


@dataclass(frozen=True, slots=True)
class FatoClienteLead:
    tipo: str
    """`para_quem`, `motivo`, `ocasiao` ou `preferencia`."""
    texto: str


@dataclass(frozen=True, slots=True)
class DetalheLead:
    card: CardLead
    ficha: dict[str, Any]
    pendencias: list[str]
    mensagens: list[MensagemRegistro]
    eventos: list[EventoRegistro]
    proposta: dict[str, Any] | None
    handoff_solicitado: bool
    motivo_handoff: str | None
    resumo_handoff: ResumoHandoff | None
    """Resumo gravado quando a IA chamou o vendedor; None se o handoff nao veio dela."""
    registro_cliente: str | None = None
    perfil_cliente: str | None = None
    nome_cliente: str | None = None
    tratamento: str | None = None
    orcamento_max: Decimal | None = None
    uso: str | None = None
    retirada: RetiradaLead | None = None
    data_retorno: date | None = None
    """Recontato combinado com o cliente (estado); None se nao houve."""
    recontato_em: date | None = None
    """Dia do recontato: `data_retorno` ou, sem ela, o derivado da data prevista da compra."""
    motivo_retorno: str | None = None
    decisor: str | None = None
    indicacoes: list[IndicacaoLead] = field(default_factory=list)
    fatos_cliente: list[FatoClienteLead] = field(default_factory=list)
    """O que o cliente contou sobre si (spec 075); so leitura, nao decide nada."""


@dataclass(frozen=True, slots=True)
class EnvioMensagem:
    mensagem: MensagemRegistro
    enviada: bool
    """False quando o canal do lead ainda nao tem adaptador (a mensagem so foi registrada)."""


def _decimal(valor: object) -> Decimal | None:
    try:
        return Decimal(str(valor)) if valor is not None else None
    except InvalidOperation:
        return None


def valor_estimado(estado: EstadoAtendimento) -> Decimal | None:
    """Total da ultima proposta (a vista ou pago); sem forma escolhida, o preco do aparelho."""
    proposta = estado.ultima_proposta
    if not proposta:
        return None
    forma = proposta.get("forma_escolhida") or {}
    for chave in ("total_pago", "valor_a_vista"):
        valor = _decimal(forma.get(chave))
        if valor is not None:
            return valor
    return _decimal(proposta.get("preco_aparelho"))


def dono_exibicao(lead: LeadRegistro) -> str:
    if lead.dono == DONO_VENDEDOR:
        # sem vendedor_id: conversa aguardando vendedor (a IA ja calou)
        return DONO_VENDEDOR if lead.vendedor_id is None else f"{DONO_VENDEDOR}:{lead.vendedor_id}"
    return DONO_IA


def card_de(lead: LeadRegistro, pendencia: Pendencia | None = None) -> CardLead:
    return CardLead(
        id=lead.id,
        nome=lead.nome,
        telefone=lead.telefone,
        canal=lead.canal,
        etapa=lead.etapa,
        etapa_desde=lead.etapa_desde,
        dono=dono_exibicao(lead),
        vendedor_id=lead.vendedor_id,
        vendedor_nome=lead.vendedor_nome,
        aparelho_desejado=aparelho_desejado(lead.estado),
        valor_estimado=valor_estimado(lead.estado),
        criado_em=lead.criado_em,
        ultima_mensagem_em=lead.ultima_mensagem_em,
        pendencia=Pendencia.vazia() if pendencia is None else pendencia,
    )


def _data_ou_none(valor: object) -> date | None:
    try:
        return date.fromisoformat(str(valor)) if valor else None
    except ValueError:
        return None


def _texto_ou_none(valor: object) -> str | None:
    return valor if isinstance(valor, str) and valor else None


def retirada_de(estado: EstadoAtendimento) -> RetiradaLead | None:
    """Mapeia `estado.retirada`; ausente (ou sem modo) = sem secao no painel."""
    bruto = estado.retirada
    if not bruto or not bruto.get("modo"):
        return None
    try:
        descricao = resumo_retirada(bruto)
        quando = quando_da_retirada(bruto)
    except (ValueError, KeyError):
        descricao = quando = None
    return RetiradaLead(
        modo=str(bruto["modo"]),
        descricao=descricao,
        quando=quando,
        a_combinar=bool(bruto.get("a_combinar")),
        data=_data_ou_none(bruto.get("data")),
        hora=_texto_ou_none(bruto.get("hora")),
        periodo=_texto_ou_none(bruto.get("periodo")),
        endereco=_texto_ou_none(bruto.get("endereco")),
        horario_a_confirmar=bool(bruto.get("horario_a_confirmar")),
    )


def indicacoes_de(estado: EstadoAtendimento) -> list[IndicacaoLead]:
    indicacoes = []
    for bruta in estado.indicacoes:
        nome = _texto_ou_none(bruta.get("nome")) or ""
        telefone = _texto_ou_none(bruta.get("telefone")) or ""
        if nome or telefone:
            indicacoes.append(IndicacaoLead(nome=nome, telefone=telefone))
    return indicacoes


def fatos_cliente_de(estado: EstadoAtendimento) -> list[FatoClienteLead]:
    return [FatoClienteLead(tipo=f.tipo.value, texto=f.texto) for f in fatos_do_estado(estado)]


def _agora() -> datetime:
    return datetime.now(UTC)


def _visivel_para(solicitante: Solicitante | None, lead: LeadRegistro) -> bool:
    """O gerente e o admin veem tudo; o vendedor, o que `pode_ver_lead` permite.

    Sem solicitante e chamada interna (comandos do cliente, depuracao): sem recorte.
    """
    if solicitante is None or solicitante.admin:
        return True
    return pode_ver_lead(
        papel=solicitante.papel,
        vendedor_do_login=solicitante.vendedor_id,
        dono=lead.dono,
        vendedor_do_lead=lead.vendedor_id,
    )


class CasosPainel:
    def __init__(
        self,
        *,
        repo: RepositorioPainel,
        publicador: PublicadorPainel,
        handoff: CasosHandoff,
        canais: Mapping[Canal, CanalPort],
        agora: Callable[[], datetime] = _agora,
        config_followup: RepositorioConfigFollowup | None = None,
        vistos: VistosLead | None = None,
    ) -> None:
        self._repo = repo
        self._publicador = publicador
        self._handoff = handoff
        self._canais = canais
        self._agora = agora
        self._config_followup = config_followup
        self._vistos = vistos

    async def _lead(
        self, loja_id: UUID, lead_id: UUID, solicitante: Solicitante | None = None
    ) -> LeadRegistro:
        """O lead da loja; o que `solicitante` nao ve da 404 (nao revela que a conversa existe)."""
        lead = await self._repo.obter_lead(loja_id, lead_id)
        if lead is None or not _visivel_para(solicitante, lead):
            raise LeadNaoEncontrado(lead_id)
        return lead

    async def exigir_visivel(
        self, loja_id: UUID, lead_id: UUID, solicitante: Solicitante | None
    ) -> None:
        """404 (`LeadNaoEncontrado`) se a conversa nao existe ou o solicitante nao a ve."""
        await self._lead(loja_id, lead_id, solicitante)

    async def _card(self, loja_id: UUID, lead_id: UUID) -> CardLead:
        return card_de(await self._lead(loja_id, lead_id))

    async def kanban(
        self, loja_id: UUID, *, solicitante: Solicitante | None = None
    ) -> list[ColunaKanban]:
        """Sempre as cinco etapas, em ordem; em cada uma, quem esta ha mais tempo vem primeiro.

        O vendedor so recebe as conversas que `pode_ver_lead` permite. Cada card leva a pendencia
        de quem pediu (spec 047).
        """
        por_etapa: dict[Etapa, list[CardLead]] = {etapa: [] for etapa in Etapa}
        visiveis = await self._visiveis(loja_id, solicitante)
        pendencias = await self._pendencias(loja_id, solicitante, visiveis)
        for lead in visiveis:
            por_etapa[lead.etapa].append(card_de(lead, pendencias.get(lead.id)))
        return [
            ColunaKanban(etapa, sorted(cards, key=lambda c: c.etapa_desde))
            for etapa, cards in por_etapa.items()
        ]

    async def _visiveis(self, loja_id: UUID, solicitante: Solicitante | None) -> list[LeadRegistro]:
        """Os leads que o login ve, sem as conversas do Simulador (spec 057)."""
        return [
            lead
            for lead in await self._repo.listar_leads(loja_id)
            if not e_conversa_de_teste(lead.canal) and _visivel_para(solicitante, lead)
        ]

    async def _pendencias(
        self, loja_id: UUID, solicitante: Solicitante | None, leads: list[LeadRegistro]
    ) -> dict[UUID, Pendencia]:
        """A pendencia de cada conversa para o login. Admin, chamada interna ou sem a porta dos
        vistos: vazia (o card sai sem selo)."""
        if solicitante is None or solicitante.admin or self._vistos is None:
            return {}
        dados = await self._vistos.dados_de_pendencia(
            loja_id,
            usuario_id=solicitante.usuario_id,
            gerente=solicitante.papel is Papel.GERENTE,
        )
        vendedor_do_login = dados.vendedor_do_login or solicitante.vendedor_id
        return {
            lead.id: pendencia_de(
                papel=solicitante.papel,
                vendedor_do_login=vendedor_do_login,
                dono=lead.dono,
                vendedor_do_lead=lead.vendedor_id,
                atribuido_em=lead.vendedor_atribuido_em,
                visto_do_login=dados.vistos_do_login.get(lead.id),
                visto_do_dono=dados.vistos_dos_donos.get(lead.id),
                dono_tem_login=lead.vendedor_id in dados.vendedores_com_login,
                mensagens_cliente=dados.mensagens_cliente.get(lead.id, ()),
            )
            for lead in leads
        }

    async def pendencias(
        self, loja_id: UUID, *, solicitante: Solicitante | None = None
    ) -> ResumoPendencias:
        """As conversas que "precisam de voce" para o login, da mais recente para a mais antiga."""
        visiveis = await self._visiveis(loja_id, solicitante)
        por_lead = await self._pendencias(loja_id, solicitante, visiveis)
        pedem = [x for x in visiveis if precisa_de_voce(por_lead.get(x.id, Pendencia.vazia()))]
        pedem.sort(key=lambda x: x.ultima_mensagem_em or x.criado_em, reverse=True)
        return ResumoPendencias(total=len(pedem), leads=[x.id for x in pedem])

    async def _visto_de_quem_atua(
        self, loja_id: UUID, lead_id: UUID, solicitante: Solicitante | None
    ) -> None:
        """Assumir e responder contam como ter visto a conversa (o admin nunca grava)."""
        if solicitante is None or solicitante.admin or self._vistos is None:
            return
        await self._vistos.marcar_visto(loja_id, lead_id, solicitante.usuario_id, self._agora())

    async def marcar_visto(
        self, loja_id: UUID, lead_id: UUID, *, solicitante: Solicitante | None = None
    ) -> None:
        """Marca que o login abriu a conversa (404 se nao a ve). O admin geral nao grava: abrir a
        conversa da Ana "vendo como loja" nao a tira do Nova dela."""
        await self._lead(loja_id, lead_id, solicitante)
        await self._visto_de_quem_atua(loja_id, lead_id, solicitante)

    async def _recontato_em(
        self, loja_id: UUID, lead: LeadRegistro, mensagens: list[MensagemRegistro]
    ) -> date | None:
        """Data do recontato: a combinada ou a derivada da compra futura (regra do dominio)."""
        estado = lead.estado
        if estado.data_retorno is not None:
            return estado.data_retorno
        if estado.ficha.data_prevista_compra is None:
            return None
        config = (
            ConfigFollowup.padrao()
            if self._config_followup is None
            else await self._config_followup.obter(loja_id)
        )
        ultima = max((m.criada_em for m in mensagens), default=lead.criado_em)
        fatos = FatosFollowup(
            etapa=lead.etapa,
            dono_e_ia=lead.dono == DONO_IA,
            ultima_mensagem_em=ultima,
            ultima_mensagem_do_cliente=bool(mensagens) and mensagens[-1].autor == "cliente",
            tentativas=0,
            ultimo_followup_em=None,
            data_retorno=None,
            data_prevista_compra=estado.ficha.data_prevista_compra,
        )
        return data_do_recontato(fatos, config)

    async def detalhe(
        self, loja_id: UUID, lead_id: UUID, *, solicitante: Solicitante | None = None
    ) -> DetalheLead:
        lead = await self._lead(loja_id, lead_id, solicitante)
        estado = lead.estado
        mensagens = await self._repo.listar_mensagens(loja_id, lead_id)
        orcamento = estado.ficha.orcamento_max
        return DetalheLead(
            card=card_de(lead),
            ficha=estado.ficha.para_dict(),
            pendencias=[p.name.lower() for p in pendencias(estado.ficha)],
            mensagens=mensagens,
            eventos=await self._repo.listar_eventos(loja_id, lead_id),
            proposta=estado.ultima_proposta,
            handoff_solicitado=estado.handoff_solicitado,
            motivo_handoff=estado.motivo_handoff,
            resumo_handoff=(
                await self._handoff.resumo_do_lead(loja_id, lead_id)
                if estado.handoff_solicitado
                else None
            ),
            registro_cliente=estado.registro_cliente,
            perfil_cliente=estado.perfil_cliente,
            nome_cliente=estado.nome_cliente,
            tratamento=estado.tratamento,
            orcamento_max=None if orcamento is None else orcamento.valor,
            uso=estado.ficha.uso,
            retirada=retirada_de(estado),
            data_retorno=estado.data_retorno,
            recontato_em=await self._recontato_em(loja_id, lead, mensagens),
            motivo_retorno=estado.motivo_retorno,
            decisor=estado.decisor,
            indicacoes=indicacoes_de(estado),
            fatos_cliente=fatos_cliente_de(estado),
        )

    async def mover_etapa(
        self,
        loja_id: UUID,
        lead_id: UUID,
        destino: Etapa,
        *,
        solicitante: Solicitante | None = None,
    ) -> CardLead:
        lead = await self._lead(loja_id, lead_id, solicitante)
        resultado = mover_manual_com_evento(lead.etapa, destino, Ator.VENDEDOR)
        if isinstance(resultado, MovimentoInvalido):
            raise MovimentoEtapaInvalido(resultado.motivo)
        _, mudou = resultado
        await self._repo.mover_etapa(
            loja_id,
            lead_id,
            mudou.para,
            {
                "de": mudou.de.value,
                "para": mudou.para.value,
                "ator": mudou.ator.value,
                "motivo": mudou.motivo,
            },
        )
        await publicar_sem_falhar(
            self._publicador,
            loja_id,
            EventoEtapaMudou(
                lead_id=lead_id,
                de=mudou.de,
                para=mudou.para,
                ator=mudou.ator.value,
                motivo=mudou.motivo,
                em=self._agora(),
            ),
        )
        return await self._card(loja_id, lead_id)

    async def resetar(
        self, loja_id: UUID, lead_id: UUID, *, solicitante: Solicitante | None = None
    ) -> None:
        """Apaga a conversa inteira: lead, mensagens e memoria da IA. Se o cliente escrever de
        novo, nasce um lead novo e a IA recomeca do zero."""
        await self._lead(loja_id, lead_id, solicitante)
        if not await self._repo.apagar_lead(loja_id, lead_id):
            raise LeadNaoEncontrado(lead_id)
        await publicar_sem_falhar(
            self._publicador, loja_id, EventoLeadRemovido(lead_id=lead_id, em=self._agora())
        )

    async def _vendedor_de(
        self, loja_id: UUID, solicitante: Solicitante | None, vendedor_id: UUID | None
    ) -> UUID:
        """Quem assume. Numa sessao de loja o `vendedor_id` do corpo e ignorado: o vendedor assume
        como ele mesmo e o gerente pelo vendedor ligado ao login (criado na primeira vez, com
        0%, fora do rodizio). Chamada interna (sem solicitante) ou admin: o vendedor informado."""
        if solicitante is None or solicitante.admin:
            if vendedor_id is None:
                raise ErrosDeValidacao([ErroCampo("vendedor_id", "Informe o vendedor que assume.")])
            return vendedor_id
        if solicitante.papel is Papel.VENDEDOR:
            if solicitante.vendedor_id is None:
                raise ErrosDeValidacao(
                    [ErroCampo("vendedor_id", "Seu acesso nao esta ligado a um vendedor.")]
                )
            return solicitante.vendedor_id
        # gerente: a sessao pode estar velha (o vinculo nasce no 1o assumir), le do banco
        ligado = await self._repo.vendedor_do_gerente(loja_id, solicitante.usuario_id)
        if ligado is None:
            raise ErrosDeValidacao([ErroCampo("vendedor_id", "Seu acesso nao e desta loja.")])
        return ligado

    async def assumir(
        self,
        loja_id: UUID,
        lead_id: UUID,
        vendedor_id: UUID | None = None,
        *,
        solicitante: Solicitante | None = None,
    ) -> CardLead:
        """Troca o dono para o vendedor (regra em `CasosHandoff`)."""
        await self._lead(loja_id, lead_id, solicitante)
        quem = await self._vendedor_de(loja_id, solicitante, vendedor_id)
        card = card_de(await self._handoff.assumir(loja_id, lead_id, quem))
        # quem assume esta com a conversa aberta: nao fica "Nova" para ele (a hora da atribuicao
        # vem do gatilho do banco, um instante antes)
        await self._visto_de_quem_atua(loja_id, lead_id, solicitante)
        return card

    async def devolver(
        self, loja_id: UUID, lead_id: UUID, *, solicitante: Solicitante | None = None
    ) -> CardLead:
        await self._lead(loja_id, lead_id, solicitante)
        return card_de(await self._handoff.devolver(loja_id, lead_id))

    async def enviar_mensagem(
        self, loja_id: UUID, lead_id: UUID, texto: str, *, solicitante: Solicitante | None = None
    ) -> EnvioMensagem:
        """Mensagem do vendedor: entrega pelo canal (se houver adaptador), registra e publica."""
        lead = await self._lead(loja_id, lead_id, solicitante)
        if lead.dono != DONO_VENDEDOR:
            raise ConflitoDono("Assuma a conversa antes de enviar mensagens como vendedor.")
        if lead.conversa_id is None:
            raise ConflitoDono("O lead ainda nao tem conversa.")
        texto = texto.strip()
        canal = self._canais.get(lead.canal)
        if canal is not None:
            await canal.enviar(
                MensagemSaida(
                    loja_id=loja_id,
                    canal=lead.canal,
                    destinatario=lead.telefone,
                    tipo=TipoMensagem.TEXTO,
                    texto=texto,
                    midia_url=None,
                )
            )
        mensagem = await self._repo.registrar_mensagem_vendedor(
            loja_id, lead.conversa_id, lead.canal, texto
        )
        await publicar_sem_falhar(
            self._publicador,
            loja_id,
            EventoMensagemNova(
                lead_id=lead_id,
                conversa_id=lead.conversa_id,
                autor=mensagem.autor,
                direcao=mensagem.direcao,
                tipo=mensagem.tipo.value,
                texto=mensagem.texto,
                midia_url=mensagem.midia_url,
                em=mensagem.criada_em,
            ),
        )
        await self._visto_de_quem_atua(loja_id, lead_id, solicitante)
        return EnvioMensagem(mensagem=mensagem, enviada=canal is not None)
