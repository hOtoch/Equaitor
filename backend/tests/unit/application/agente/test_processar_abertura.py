"""Abertura fixa na primeira resposta, no turno inteiro (spec 056, EQ-435).

Cadeia padrao de ganchos (com o `registro` e a `abertura`) e FakeLLM: nenhuma chamada paga.
O relogio de parede do cenario marca 15h em Brasilia (18h UTC): a saudacao e "boa tarde".
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.processar_conversa import MENSAGEM_PEDIR_TEXTO
from app.application.audio_entrada import TranscreverAudio
from app.application.config.modelos import PerfilLoja
from app.application.llm import BlocoTexto, MensagemLLM
from app.application.midia import ConteudoMidia
from app.application.relogio import RelogioParedeFalso
from app.domain.abertura import EMOJI_DE_CUMPRIMENTO
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)

from .apoio_processar import Cenario, chamada, criar_cenario, ganchos_sem_troca_presumida, texto

_PERFIL = PerfilLoja(
    "Conecta Cell",
    "simpático",
    "",
    {},
    "",
    nome_atendente="Bia",
    papel_atendente="consultora de vendas",
)
_SEM_NOME = "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?"
_COM_NOME = "Boa tarde, Hugo! Meu nome é Bia, consultora de vendas da Conecta Cell."
_PRIMEIRA_FALA = "boa tarde, quanto ta o iphone 17?"


class _Armazenamento:
    async def salvar(self, dados: bytes, tipo_mime: str) -> str:
        raise NotImplementedError

    async def ler(self, nome: str) -> ConteudoMidia | None:
        return ConteudoMidia(b"audio", "audio/ogg")


class _Leitor:
    def __init__(self, voz: PerfilAtendimento | None) -> None:
        self.voz = voz

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        return self.voz


def _voz(emoji: UsoEmoji = UsoEmoji.NENHUM, ritmo: Ritmo = Ritmo.DIRETO) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=TomPartida.NEUTRO, emoji=emoji, ritmo=ritmo, diferenciais=frozenset()
        )
    )


async def _cenario(
    roteiro: list[Any] | None = None,
    *,
    voz: PerfilAtendimento | None = None,
    nome_contato: str | None = None,
    parede: datetime = datetime(2026, 12, 17, 18, 0, tzinfo=UTC),
    **kwargs: Any,
) -> Cenario:
    c = await criar_cenario(
        roteiro or [],
        ganchos=ganchos_sem_troca_presumida(abertura=True),
        parede=RelogioParedeFalso(parede),
        nome_contato=nome_contato,
        **kwargs,
    )
    await c.amb.casos.config.salvar_perfil(c.loja_id, _PERFIL)
    c.caso._perfis = _Leitor(voz)
    return c


def _tipos(c: Cenario) -> list[str]:
    return c.tipos_de_evento()


def _eventos(c: Cenario, tipo: str) -> list[Any]:
    return [e.payload for e in c.eventos.registrados if e.tipo == tipo]


def _texto(m: MensagemLLM) -> str:
    return "\n".join(b.texto for b in m.blocos if isinstance(b, BlocoTexto))


def _estado_do_turno(llm: FakeLLM, n: int = 0) -> str:
    msgs = [_texto(m) for m in llm.chamadas[n].mensagens if m.papel == "system"]
    return "\n".join(t for t in msgs if "ESTADO DO ATENDIMENTO" in t)


# --- sem nome: so a abertura, sem LLM --------------------------------------------------------


@pytest.mark.parametrize("ritmo", [Ritmo.DIRETO, Ritmo.CONSULTIVO])
async def test_primeira_mensagem_sem_nome_sai_so_a_abertura(ritmo: Ritmo) -> None:
    c = await _cenario(voz=_voz(ritmo=ritmo))
    await c.turno(_PRIMEIRA_FALA)

    assert c.canal.textos == [_SEM_NOME]
    assert c.llm.chamadas == []  # nenhuma chamada ao LLM
    assert _eventos(c, "abertura_enviada") == [{"com_nome": False}]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.nome_perguntado is True
    assert estado.ultima_resposta_ia == _SEM_NOME
    transcrito = await c.transcricao.listar(c.conversa_id)
    # a linha do dia (spec 070) entra depois da 1a fala da conversa
    assert [m.papel for m in transcrito] == ["user", "system", "assistant"]
    assert _texto(transcrito[-1]) == _SEM_NOME


async def test_a_abertura_com_nome_sai_numa_mensagem_so_mesmo_com_limite_de_partes() -> None:
    c = await _cenario([texto("Temos sim!")], nome_contato="Hugo", parte_limite=30)
    await c.turno(_PRIMEIRA_FALA)
    assert c.canal.textos == [_COM_NOME, "Temos sim!"]


# --- depois da abertura: o cliente diz o nome ------------------------------------------------


async def test_depois_da_abertura_nome_ja_perguntado() -> None:
    """Caso real de 2026-12-17 (anonimizado): "boa tarde, quanto ta o iphone 17?" sem nome. A
    abertura sai sem LLM; na mensagem seguinte ("sou o Hugo") o objetivo e o da qualificacao
    (o aparelho, depois a data), nunca o do nome: o nome ja foi perguntado."""
    c = await _cenario(
        [
            texto("Prazer, Hugo! Qual iPhone 17 você procura?"),
        ]
    )
    await c.turno(_PRIMEIRA_FALA)
    assert c.llm.chamadas == []
    await c.turno("sou o Hugo")

    assert len(c.llm.chamadas) == 1
    estado_msg = _estado_do_turno(c.llm)
    assert "saber como chamar o cliente" not in estado_msg
    assert "Como posso te chamar" not in estado_msg
    assert "Qual aparelho está procurando?" in estado_msg
    assert c.canal.textos == [_SEM_NOME, "Prazer, Hugo! Qual iPhone 17 você procura?"]
    # a abertura nao se repete na segunda mensagem
    assert len(_eventos(c, "abertura_enviada")) == 1


async def test_conversa_do_preco_depois_do_nome_segue_a_trava_da_data() -> None:
    """Na 2a mensagem a IA registra o aparelho do preco: o objetivo passa pela qualificacao
    (capacidade, data) como sempre e o nome nunca volta."""
    c = await _cenario(
        [
            _registrar("Hugo", "iPhone 16", "128GB"),
            texto(
                "Prazer, Hugo! O 16 de 128 GB tem em estoque. Para quando você pensa em comprar?"
            ),
        ]
    )
    await c.turno(_PRIMEIRA_FALA)
    await c.turno("sou o Hugo, quero o 16 de 128")

    for n in range(len(c.llm.chamadas)):
        assert "saber como chamar o cliente" not in _estado_do_turno(c.llm, n)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.nome_cliente == "Hugo"


def _registrar(nome: str, modelo: str, capacidade: str) -> Any:
    return RespostaRoteirizada(
        chamadas=[
            chamada(
                "c1",
                "registrar_cliente",
                {"nome": nome, "tratamento": None, "perfil": None, "confianca": None},
            ),
            chamada(
                "c2",
                "registrar_interesse",
                {"modelo": modelo, "capacidade": capacidade, "cor": None},
            ),
        ]
    )


# --- nome do WhatsApp: duas mensagens --------------------------------------------------------


async def test_nome_conhecido_abertura_e_resposta_separadas() -> None:
    c = await _cenario([texto("Temos sim! Qual capacidade você prefere?")], nome_contato="Hugo")
    await c.turno(_PRIMEIRA_FALA)

    assert c.canal.textos == [_COM_NOME, "Temos sim! Qual capacidade você prefere?"]
    assert len(c.llm.chamadas) == 1
    estado_msg = _estado_do_turno(c.llm)
    assert "Você já se apresentou numa mensagem separada" in estado_msg
    assert _eventos(c, "abertura_enviada") == [{"com_nome": True}]
    # a abertura esta na transcricao como fala da IA, antes da resposta do LLM
    historico = c.llm.chamadas[0].mensagens
    assistentes = [_texto(m) for m in historico if m.papel == "assistant"]
    assert assistentes == [_COM_NOME]
    # na 2a mensagem nao ha abertura de novo
    await c.turno("e o 17 pro?")
    assert len(_eventos(c, "abertura_enviada")) == 1


# --- o emoji segue o perfil ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("voz", "com_emoji"),
    [
        (None, False),
        (_voz(UsoEmoji.NENHUM), False),
        (_voz(UsoEmoji.POUCOS), True),
        (_voz(UsoEmoji.BASTANTE), True),
    ],
)
async def test_emoji_segue_o_perfil(voz: PerfilAtendimento | None, com_emoji: bool) -> None:
    c = await _cenario(voz=voz)
    await c.turno(_PRIMEIRA_FALA)
    assert (EMOJI_DE_CUMPRIMENTO in c.canal.textos[0]) is com_emoji


# --- os casos de parada vencem ----------------------------------------------------------------


async def test_pedido_de_atendente_na_primeira_vence() -> None:
    c = await _cenario([texto("Já chamei alguém da equipe para falar com você.")])
    await c.turno("quero falar com um atendente")

    assert "abertura_enviada" not in _tipos(c)
    assert c.canal.textos == ["Já chamei alguém da equipe para falar com você."]
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado is True
    assert estado.nome_perguntado is False


async def test_cartao_vence() -> None:
    c = await _cenario()
    await c.turno("meu cartao e 4111 1111 1111 1111")

    assert "abertura_enviada" not in _tipos(c)
    assert c.llm.chamadas == []
    assert len(c.canal.textos) == 1 and "dados de cartão" in c.canal.textos[0]


async def test_midia_nao_suportada_vence() -> None:
    from app.domain.midia import TipoNaoSuportado, marcador

    c = await _cenario()
    await c.turno(marcador(TipoNaoSuportado.VIDEO))

    assert "abertura_enviada" not in _tipos(c)
    assert c.canal.textos == ["Vou chamar alguém da equipe pra ver isso com você."]


async def test_audio_sem_transcricao_vence() -> None:
    c = await _cenario(transcrever=TranscreverAudio(None, _Armazenamento()))  # sem STT
    c.conversas.adicionar_entrada(c.conversa_id, None, tipo="audio", midia_url="http://x/a.ogg")
    await c.caso(c.conversa_id)

    assert "abertura_enviada" not in _tipos(c)
    assert c.canal.textos == [MENSAGEM_PEDIR_TEXTO]
    assert c.llm.chamadas == []


# --- 2a mensagem ------------------------------------------------------------------------------


async def test_segunda_mensagem_nao_abre_de_novo() -> None:
    c = await _cenario([texto("Qual aparelho você procura?")])
    await c.turno("oi")
    await c.turno("tem iphone?")

    assert c.canal.textos[0] == _SEM_NOME
    assert len(c.canal.textos) == 2
    assert len(_eventos(c, "abertura_enviada")) == 1


async def test_estado_gravado_nao_perde_a_marca_da_abertura() -> None:
    c = await _cenario()
    await c.turno("oi")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert isinstance(estado, EstadoAtendimento)
    assert replace(estado).ultima_resposta_ia == _SEM_NOME


async def test_descarte_da_resposta_nao_faz_a_abertura_sair_de_novo() -> None:
    """Com o nome conhecido a abertura sai antes do LLM; se a resposta do LLM e descartada (o
    cliente escreveu no meio), a abertura ja foi enviada e a rodada seguinte nao a repete."""
    caixa: dict[str, Cenario] = {}

    def _chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("e o 17 pro?")
        return RespostaRoteirizada(texto="Temos o iPhone 17.")

    c = await _cenario([_chega, texto("Temos o 17 Pro sim.")], nome_contato="Hugo")
    caixa["c"] = c
    await c.turno(_PRIMEIRA_FALA)

    assert c.canal.textos == [_COM_NOME]  # so a abertura: a resposta do LLM foi descartada
    assert "resposta_descartada" in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.ultima_resposta_ia == _COM_NOME

    await c.caso(c.conversa_id)
    assert c.canal.textos == [_COM_NOME, "Temos o 17 Pro sim."]
    assert len(_eventos(c, "abertura_enviada")) == 1


# --- o pedido da 1a mensagem nao se perde depois da abertura (EQ-435) --------------------------


def _so_registrar_nome(nome: str) -> RespostaRoteirizada:
    return RespostaRoteirizada(
        chamadas=[
            chamada(
                "c1",
                "registrar_cliente",
                {"nome": nome, "tratamento": None, "perfil": None, "confianca": None},
            )
        ]
    )


async def test_caso_2026_12_17_pedido_da_primeira_mensagem_chega_ao_turno_seguinte() -> None:
    """Caso real do dono (2026-12-17, local, loja demo, ritmo direto, sem nome do WhatsApp; cliente
    anonimizado): "boa noite, quanto ta o iphone 17 pro max?" foi respondido pela abertura (sem
    LLM) e nada a registrou na ficha. Em "sou o hugo" a mensagem de estado dizia "Nada ainda: e o
    inicio da conversa" e o objetivo mandava perguntar qual aparelho; a IA so chamou
    `registrar_cliente` e perguntou o aparelho que o cliente ja tinha dito."""
    pedido = "boa noite, quanto ta o iphone 17 pro max?"
    c = await _cenario(
        [
            _so_registrar_nome("Hugo"),
            texto("Prazer, Hugo! Qual capacidade do iPhone 17 Pro Max você quer?"),
            texto("Tenho sim."),
        ],
        parede=datetime(2026, 12, 17, 23, 0, tzinfo=UTC),  # 20h em Brasilia: boa noite
    )
    await c.turno(pedido)
    assert c.canal.textos[0].startswith("Boa noite! Meu nome é Bia")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_antes_do_nome == pedido

    await c.turno("sou o hugo")
    estado_msg = _estado_do_turno(c.llm, 0)
    assert "início da conversa" not in estado_msg
    assert "Nada registrado ainda." in estado_msg
    assert f"Antes de dizer o nome, o cliente escreveu: «{pedido}»" in estado_msg
    assert "Registre o que ele pediu com as ferramentas e responda a isso" in estado_msg
    objetivo = next(
        linha for linha in estado_msg.splitlines() if linha.startswith("OBJETIVO DO TURNO")
    )
    assert f"ele já escreveu: «{pedido}»" in objetivo
    # o pedido foi tratado: o campo e limpo e o turno seguinte nao o repete
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_antes_do_nome is None
    await c.turno("e o de 256?")
    ultimo = [_texto(m) for m in c.llm.chamadas[2].mensagens if m.papel == "system"][-1]
    assert "Antes de dizer o nome" not in ultimo


async def test_so_cumprimento_na_primeira_mensagem_nao_guarda_pedido() -> None:
    c = await _cenario()
    await c.turno("oi, tudo bem?")
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_antes_do_nome is None


async def test_com_nome_conhecido_nao_ha_pedido_pendente() -> None:
    """A abertura com nome vai antes da resposta do LLM, que ja ve a 1a mensagem: nada fica
    pendente."""
    c = await _cenario([texto("Temos sim! Qual capacidade?")], nome_contato="Hugo")
    await c.turno(_PRIMEIRA_FALA)
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_antes_do_nome is None
    assert "Antes de dizer o nome" not in _estado_do_turno(c.llm)


async def test_pedido_pendente_sobrevive_ao_descarte_da_resposta() -> None:
    """Se a resposta do turno seguinte e descartada (o cliente escreveu de novo), o pedido ainda
    nao foi tratado: a proxima rodada volta a trazer a nota."""
    caixa: dict[str, Cenario] = {}

    def _chega(_: list[MensagemLLM]) -> RespostaRoteirizada:
        caixa["c"].cliente_diz("o de 256")
        return RespostaRoteirizada(texto="Qual capacidade?")

    c = await _cenario([_chega, texto("Tenho o de 256.")])
    caixa["c"] = c
    await c.turno(_PRIMEIRA_FALA)
    await c.turno("sou o Hugo")
    assert "resposta_descartada" in c.tipos_de_evento()
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.pedido_antes_do_nome == _PRIMEIRA_FALA
    await c.caso(c.conversa_id)
    assert f"«{_PRIMEIRA_FALA}»" in _estado_do_turno(c.llm, 1)


# --- depois da abertura a IA nao cumprimenta (EQ-442) -----------------------------------------


async def test_com_a_abertura_antes_do_llm_a_mensagem_de_estado_nao_traz_a_saudacao() -> None:
    """Com o nome conhecido a abertura ja cumprimentou numa mensagem separada: a linha "Se
    cumprimentar, use: ..." fica de fora, mas a hora da loja continua."""
    c = await _cenario([texto("Temos sim! Qual capacidade você prefere?")], nome_contato="Hugo")
    await c.turno(_PRIMEIRA_FALA)
    estado_msg = _estado_do_turno(c.llm)
    assert "Se cumprimentar" not in estado_msg
    assert "Agora são" in estado_msg


async def test_depois_da_abertura_sem_nome_a_mensagem_de_estado_nao_traz_a_saudacao() -> None:
    c = await _cenario([texto("Prazer, Hugo! Qual capacidade você prefere?")])
    await c.turno(_PRIMEIRA_FALA)
    await c.turno("sou o hugo")
    assert "Se cumprimentar" not in _estado_do_turno(c.llm)


# --- a abertura so na 1a resposta de verdade, nunca no meio da conversa (EQ-441) ---------------


async def _responde_o_vendedor_antes(c: Cenario) -> None:
    """O vendedor ja atendeu esta conversa pelo celular ou pelo painel (saida na tabela)."""
    c.conversas.adicionar_saida_antiga(c.conversa_id)


async def test_conversa_nova_recebe_a_abertura() -> None:
    c = await _cenario()
    await c.turno(_PRIMEIRA_FALA)
    assert c.canal.textos == [_SEM_NOME]


async def test_resposta_antiga_da_ia_sem_ultima_resposta_no_estado_nao_abre() -> None:
    """Conversa cuja ultima resposta da IA e anterior a 2026-12-07 (o campo `ultima_resposta_ia`
    nao existia): o estado nao a lembra, mas a tabela de mensagens tem a saida."""
    c = await _cenario([texto("Temos o 17 Pro sim. Qual capacidade?")])
    await _responde_o_vendedor_antes(c)
    assert (await c.atendimento.obter(c.loja_id, c.lead_id)).ultima_resposta_ia is None
    await c.turno("e o 17 pro?")
    assert c.canal.textos == ["Temos o 17 Pro sim. Qual capacidade?"]
    assert "abertura_enviada" not in _tipos(c)


async def test_conversa_so_do_vendedor_devolvida_a_ia_nao_abre() -> None:
    c = await _cenario([texto("Claro! Qual capacidade você quer?")], dono="vendedor")
    c.vendedor_diz("Oi, aqui é o João, da loja.")
    await _responde_o_vendedor_antes(c)
    c.conversas.definir_dono(c.lead_id, "ia")
    await c.turno("quero o 17 pro")
    assert c.canal.textos == ["Claro! Qual capacidade você quer?"]
    assert "abertura_enviada" not in _tipos(c)


async def test_retorno_da_ia_nao_abre() -> None:
    """Prazo do vendedor vencido: a IA volta (`ia_retornou`, `frase_retorno`) e a conversa segue,
    sem apresentacao nova, mesmo com o estado antigo sem `ultima_resposta_ia`."""
    c = await _cenario([texto("Voltei por aqui. Qual capacidade você quer?")])
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    await c.atendimento.salvar(
        c.loja_id,
        c.lead_id,
        replace(estado, ia_retornou=True, frase_retorno="Voltei por aqui."),
    )
    await c.turno("e aí, tem o 17?")
    assert "abertura_enviada" not in _tipos(c)
    assert not c.canal.textos[0].startswith("Boa tarde!")
