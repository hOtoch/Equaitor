"""Ganchos do turno: ordem fixa, notas, resposta direta, handoff forcado, garantia e observador."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.turno import (
    ContextoTurno,
    GanchosTurno,
    ResultadoEntrada,
    ResumoRodada,
    SaidaProcessada,
    ganchos_padrao,
)
from app.application.llm import (
    BlocoTexto,
    DefinicaoFerramenta,
    MensagemLLM,
    RespostaLLM,
)
from tests.unit.application.agente.apoio_processar import (
    INTERESSE_16,
    chamada,
    criar_cenario,
    texto,
)


def _blocos_texto(mensagem: MensagemLLM) -> str:
    return "\n".join(b.texto for b in mensagem.blocos if isinstance(b, BlocoTexto))


def _mensagem_de_estado(llm: FakeLLM, chamada_n: int = 0) -> str:
    sistema = [m for m in llm.chamadas[chamada_n].mensagens if m.papel == "system"]
    return _blocos_texto(sistema[-1])


class Gravador:
    """Gancho de teste: registra a ordem de chamada e devolve o resultado configurado."""

    def __init__(self, nome: str, ordem: list[str], resultado: dict[str, Any] | None = None):
        self.nome = nome
        self.ordem = ordem
        self.resultado = resultado or {}
        self.estados: list[EstadoAtendimento] = []
        self.contextos: list[ContextoTurno] = []

    async def __call__(self, ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        self.ordem.append(self.nome)
        self.estados.append(estado)
        self.contextos.append(ctx)
        return ResultadoEntrada(estado=estado, **self.resultado)


# --- ordem fixa e modulos no-op ----------------------


def _nome(gancho: Any) -> str:
    modulo = gancho.__module__.rsplit(".", 1)[-1]
    return f"{modulo}.{gancho.__name__}" if modulo in ("perguntas", "repeticao") else modulo


def test_ordem_fixa_dos_ganchos() -> None:
    g = ganchos_padrao()
    assert [_nome(x) for x in g.antes] == [
        "midia_nao_suportada",
        "guarda",
        "pedido_atendente",
        "registro",
        "marca_pedida",
        "valores",
        "pedidos_preco",
        "perguntas.antes",
        "visita",
        "cor_mais_barata",
        "capacidade_unica",
        "desconto_pedido",
        "retorno",
        "repeticao.antes",
        "ameaca",
        "abertura",
    ]
    assert [_nome(x) for x in g.depois] == [
        "falha_consulta",
        "preco_pedido",
        "ameaca",
        "valores",
        "cor_mais_barata",
        "repeticao.depois",
        "validacao_saida",
    ]
    assert g.garantia is not None and _nome(g.garantia) == "invariante"
    assert g.observador is not None and _nome(g.observador) == "rastro"


def test_verificadores_padrao_sao_os_valores_a_ameaca_a_conferencia_e_as_perguntas() -> None:
    """Spec 017: a reescrita verifica o preco, a contraproposta da ameaca (spec 024), o pedido de
    desconto/concorrente (spec 028), a oferta da cor mais barata (spec 023); spec 054: a troca
    presumida, a repeticao e o retorno; e por ultimo (a ordem importa) o objetivo e a pergunta."""
    g = ganchos_padrao()
    assert [(_nome(v), v.__name__) for v in g.verificadores] == [
        ("preco_pedido", "falta"),
        ("ameaca", "falta"),
        ("desconto_pedido", "falta"),
        ("cor_mais_barata", "falta"),
        ("troca_presumida", "falta"),
        ("repeticao.falta", "falta"),
        ("retorno", "falta"),
        ("valores", "falta"),
        ("objetivo", "falta"),
        ("uma_pergunta", "falta"),
    ]
    assert GanchosTurno().verificadores == ()


async def test_modulos_no_op_nao_mudam_nada() -> None:
    g = ganchos_padrao()
    # spec 056: com a IA ja tendo respondido, a `abertura` tambem e no-op
    estado = EstadoAtendimento(pedidos_de_preco=2, ultima_resposta_ia="Oi! Qual iPhone?")
    c = await criar_cenario([])
    ctx = ContextoTurno(
        loja_id=c.loja_id,
        lead_id=c.lead_id,
        conversa_id=c.conversa_id,
        perfil=(await c.amb.casos.obter_perfil(c.loja_id)) or _perfil(),
        textos=("oi",),
        hoje=__import__("datetime").date(2026, 1, 1),
        agora=__import__("datetime").datetime(2026, 1, 1),
    )
    for gancho in g.antes:
        if _nome(gancho) == "registro":
            continue  # a #100 grava o registro do cliente: coberto em test_registro.py
        r = await gancho(ctx, estado)
        assert r == ResultadoEntrada(estado=estado)
    for saida in g.depois:
        s = await saida(ctx, estado, "texto", [])
        if _nome(saida) == "repeticao.depois":
            # spec 015: so grava a resposta enviada (`ultima_resposta_ia`), sem mexer no texto
            assert s == SaidaProcessada(
                texto="texto", estado=replace(estado, ultima_resposta_ia="texto")
            )
            continue
        assert s == SaidaProcessada(texto="texto")
    resumo = _resumo_vazio(estado)
    # a garantia so age quando a rodada nao respondeu (o caso dela esta em test_invariante.py)
    respondida = replace(resumo, texto_final="Oi!", saidas_enviadas=1)
    assert g.garantia is not None and await g.garantia(ctx, respondida) is None
    assert g.observador is not None and await g.observador(ctx, resumo) is None


def _perfil() -> Any:
    from app.application.config.modelos import PerfilLoja

    return PerfilLoja("nossa loja", "simpático", "", {}, "")


def _resumo_vazio(estado: EstadoAtendimento) -> ResumoRodada:
    return ResumoRodada(
        entradas=(),
        estado_antes=estado,
        estado_depois=estado,
        ferramentas=(),
        chamadas_llm=(),
        texto_final=None,
        saidas_enviadas=0,
        handoff_solicitado=False,
        motivo_handoff=None,
        eventos=(),
        erro=None,
    )


async def test_com_os_ganchos_padrao_a_resposta_da_ia_nao_ganha_apresentacao_colada() -> None:
    """Spec 017: a apresentacao nao e colada na resposta da IA. Spec 056: a abertura e a 1a
    resposta (mensagem do codigo, sem LLM); na seguinte o texto da IA sai como veio."""
    c = await criar_cenario([texto("Oi! Qual iPhone você procura?")], ganchos=ganchos_padrao())
    await c.turno("oi")
    assert len(c.canal.textos) == 1 and c.canal.textos[0].endswith("Como posso te chamar?")
    assert c.llm.chamadas == []
    await c.turno("Marina")
    assert c.canal.textos[1:] == ["Oi! Qual iPhone você procura?"]
    assert len(c.llm.chamadas) == 1


async def test_item_confirmado_sem_elogio_nao_ganha_elogio_colado() -> None:
    """Caso real de 2026-12-08 (anonimizado): "Boa escolha!" era colado pelo codigo em quase toda
    mensagem, ate na que dava noticia ruim. Agora o texto da IA sai como veio."""
    item = {"sku": "x", "capacidade": "128GB", "condicao": "seminovo", "bateria_pct": 77}
    resultados = [{"nome": "confirmar_item", "saida": {"item": item}, "erro": False}]
    texto_ia = (
        "Olhei no estoque e essa é a única opção rosa do iPhone 15 Plus 128GB seminovo, com "
        "bateria em 77%. Quer manter essa opção ou prefere que eu veja outro modelo?"
    )
    c = await criar_cenario([])
    ctx = ContextoTurno(
        loja_id=c.loja_id,
        lead_id=c.lead_id,
        conversa_id=c.conversa_id,
        perfil=(await c.amb.casos.obter_perfil(c.loja_id)) or _perfil(),
        textos=("quero o rosa",),
        hoje=__import__("datetime").date(2026, 12, 8),
        agora=__import__("datetime").datetime(2026, 12, 8),
    )
    texto_final = texto_ia
    for gancho in ganchos_padrao().depois:
        if _nome(gancho) == "repeticao.depois":
            continue
        texto_final = (
            await gancho(ctx, EstadoAtendimento(mensagens_cliente=1), texto_final, resultados)
        ).texto
    assert texto_final == texto_ia


# --- antes do LLM ----------------------


async def test_processadores_de_entrada_rodam_em_ordem_e_encadeiam_o_estado() -> None:
    ordem: list[str] = []
    a = Gravador("a", ordem)
    b = Gravador("b", ordem)

    async def muda_estado(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        ordem.append("muda")
        return ResultadoEntrada(estado=replace(estado, pedidos_de_preco=7))

    c3 = Gravador("c", ordem)
    c = await criar_cenario([texto("ok")], ganchos=GanchosTurno(antes=(a, b, muda_estado, c3)))  # type: ignore[arg-type]
    await c.turno("oi")

    assert ordem == ["a", "b", "muda", "c"]
    assert c3.estados[0].pedidos_de_preco == 7  # o estado do anterior chega ao seguinte
    assert c3.contextos[0].textos == ("oi",)
    assert c3.contextos[0].loja_id == c.loja_id and c3.contextos[0].lead_id == c.lead_id
    assert c3.contextos[0].conversa_id == c.conversa_id
    salvo = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert salvo.pedidos_de_preco == 7  # estado alterado pelo gancho e persistido


async def test_notas_entram_na_mensagem_de_estado_e_o_prefixo_nao_muda() -> None:
    base = await criar_cenario([texto("ok")])
    await base.turno("oi")

    ordem: list[str] = []
    g = GanchosTurno(
        antes=(
            Gravador("a", ordem, {"notas": ("O cliente já pediu preço 2 vezes.",)}),
            Gravador("b", ordem, {"notas": ("Trate por Dona Maria.",)}),
        )
    )
    c = await criar_cenario([texto("ok")], ganchos=g)
    await c.turno("oi")

    msg = _mensagem_de_estado(c.llm)
    assert "O cliente já pediu preço 2 vezes." in msg
    assert "Trate por Dona Maria." in msg
    assert msg.index("2 vezes") < msg.index("Dona Maria")  # na ordem dos ganchos
    # o prefixo estavel (sistema e ferramentas) e identico ao de uma rodada sem notas
    assert c.llm.chamadas[0].sistema == base.llm.chamadas[0].sistema
    assert c.llm.chamadas[0].ferramentas == base.llm.chamadas[0].ferramentas
    assert "O cliente já pediu" not in _mensagem_de_estado(base.llm)


async def test_resposta_direta_envia_sem_chamar_o_llm() -> None:
    ordem: list[str] = []
    depois = Gravador("depois", ordem)
    g = GanchosTurno(
        antes=(
            Gravador("a", ordem, {"resposta_direta": "Segue o cartão do contato."}),
            depois,
        )
    )
    c = await criar_cenario([], ganchos=g)  # roteiro vazio: qualquer chamada ao LLM estoura
    await c.turno("me manda o contato")

    assert c.llm.chamadas == []
    assert c.canal.textos == ["Segue o cartão do contato."]
    assert ordem == ["a"]  # a resposta direta encerra a cadeia
    historico = await c.transcricao.listar(c.conversa_id)
    assert _blocos_texto(historico[-1]) == "Segue o cartão do contato."
    # a mensagem do cliente foi consumida: nao reprocessa
    await c.caso(c.conversa_id)
    assert len(c.canal.enviadas) == 1


async def test_eventos_do_gancho_viram_eventos_da_conversa() -> None:
    g = GanchosTurno(
        antes=(Gravador("a", [], {"eventos": (("guarda_disparou", {"motivo": "x"}),)}),)
    )
    c = await criar_cenario([texto("ok")], ganchos=g)
    await c.turno("oi")
    assert "guarda_disparou" in c.tipos_de_evento()
    ev = next(e for e in c.eventos.registrados if e.tipo == "guarda_disparou")
    assert ev.payload == {"motivo": "x"}


async def test_forcar_handoff_chama_o_vendedor_e_o_texto_da_rodada_avisa() -> None:
    g = GanchosTurno(antes=(Gravador("a", [], {"forcar_handoff": "pediu_atendente"}),))
    c = await criar_cenario(
        [
            texto("Vou chamar um especialista para você 🙂"),
            texto("Cliente pediu atendente."),  # resumo do handoff
        ],
        ganchos=g,
    )
    await c.turno("quero falar com uma pessoa")

    assert c.canal.textos == ["Vou chamar um especialista para você 🙂"]
    assert "Um vendedor já foi chamado" in _mensagem_de_estado(c.llm)
    lead = c.painel_repo.leads[c.lead_id]
    assert lead.dono == "vendedor"
    resumo = await c.handoff.resumo_do_lead(c.loja_id, c.lead_id)
    assert resumo is not None and resumo.motivo == "pediu_atendente"
    estado = await c.atendimento.obter(c.loja_id, c.lead_id)
    assert estado.handoff_solicitado and estado.motivo_handoff == "pediu_atendente"


# --- depois do texto ----------------------


async def test_processadores_de_saida_rodam_em_ordem_antes_de_enviar() -> None:
    recebido: list[tuple[str, str, Sequence[dict[str, Any]]]] = []

    async def p1(ctx: ContextoTurno, estado: EstadoAtendimento, texto_: str, res: Any) -> Any:
        recebido.append(("p1", texto_, list(res)))
        return SaidaProcessada(texto=texto_ + " [1]", eventos=(("saida_ajustada", {"n": 1}),))

    async def p2(ctx: ContextoTurno, estado: EstadoAtendimento, texto_: str, res: Any) -> Any:
        recebido.append(("p2", texto_, list(res)))
        return SaidaProcessada(texto=texto_ + " [2]")

    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_interesse", INTERESSE_16)]),
            texto("Anotei."),
        ],
        ganchos=GanchosTurno(depois=(p1, p2)),
    )
    await c.turno("quero um iphone 16 128")

    assert c.canal.textos == ["Anotei. [1] [2]"]
    assert [r[:2] for r in recebido] == [("p1", "Anotei."), ("p2", "Anotei. [1]")]
    nomes = [r["nome"] for r in recebido[0][2]]
    assert nomes == ["registrar_interesse"]
    assert "saida_ajustada" in c.tipos_de_evento()
    # a transcricao guarda o que o cliente realmente viu
    historico = await c.transcricao.listar(c.conversa_id)
    assert _blocos_texto(historico[-1]) == "Anotei. [1] [2]"


async def test_excecao_num_gancho_so_vira_log(caplog: pytest.LogCaptureFixture) -> None:
    async def quebra_entrada(ctx: ContextoTurno, estado: EstadoAtendimento) -> ResultadoEntrada:
        raise RuntimeError("gancho de entrada quebrou")

    async def quebra_saida(ctx: ContextoTurno, estado: EstadoAtendimento, t: str, r: Any) -> Any:
        raise RuntimeError("gancho de saida quebrou")

    async def quebra_observador(ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        raise RuntimeError("observador quebrou")

    async def quebra_garantia(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
        raise RuntimeError("garantia quebrou")

    g = GanchosTurno(
        antes=(quebra_entrada,),
        depois=(quebra_saida,),
        garantia=quebra_garantia,
        observador=quebra_observador,
    )
    c = await criar_cenario([texto("Oi!")], ganchos=g)
    with caplog.at_level(logging.ERROR):
        await c.turno("oi")

    assert c.canal.textos == ["Oi!"]
    mensagens = " ".join(r.getMessage() + str(r.exc_info) for r in caplog.records)
    for trecho in (
        "de entrada quebrou",
        "de saida quebrou",
        "observador quebrou",
        "garantia quebrou",
    ):
        assert trecho in mensagens


# --- fim da rodada ----------------------


class ObservadorGravador:
    def __init__(self) -> None:
        self.resumos: list[ResumoRodada] = []
        self.contextos: list[ContextoTurno] = []

    async def __call__(self, ctx: ContextoTurno, resumo: ResumoRodada) -> None:
        self.contextos.append(ctx)
        self.resumos.append(resumo)


async def test_observador_recebe_o_resumo_de_uma_rodada_normal() -> None:
    obs = ObservadorGravador()
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_interesse", INTERESSE_16)]),
            texto("Anotei, o iPhone 16 128GB."),
        ],
        ganchos=GanchosTurno(observador=obs),
    )
    await c.turno("quero um iphone 16 128")

    assert len(obs.resumos) == 1
    r = obs.resumos[0]
    assert r.entradas == ("quero um iphone 16 128",)
    assert r.erro is None
    assert r.texto_final == "Anotei, o iPhone 16 128GB."
    assert r.saidas_enviadas == 1
    assert [f["nome"] for f in r.ferramentas] == ["registrar_interesse"]
    assert r.ferramentas[0]["erro"] is False
    assert r.ferramentas[0]["entrada"] == INTERESSE_16
    assert "latencia_ms" in r.ferramentas[0]
    assert len(r.chamadas_llm) == 2
    assert {"modelo", "entrada", "saida", "cache_leitura", "cache_escrita"} <= set(
        r.chamadas_llm[0]
    )
    assert r.estado_antes.ficha.interesse.modelo is None
    assert r.estado_depois.ficha.interesse.modelo is not None
    assert r.handoff_solicitado is False and r.motivo_handoff is None
    assert "ferramenta" in [tipo for tipo, _ in r.eventos]
    assert obs.contextos[0].textos == ("quero um iphone 16 128",)


async def test_observador_ve_o_handoff_da_rodada() -> None:
    obs = ObservadorGravador()
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "chamar_vendedor", {"motivo": "pedido_do_cliente"})]
            ),
            texto("Vou chamar um vendedor."),
            texto("resumo"),
        ],
        ganchos=GanchosTurno(observador=obs),
    )
    await c.turno("quero falar com um atendente")
    assert obs.resumos[0].handoff_solicitado is True
    assert obs.resumos[0].motivo_handoff == "pedido_do_cliente"


class _LLMQueQuebra(FakeLLM):
    async def responder(
        self,
        sistema: list[str],
        mensagens: list[MensagemLLM],
        ferramentas: list[DefinicaoFerramenta],
        max_tokens: int = 1024,
    ) -> RespostaLLM:
        raise RuntimeError("explodiu no meio da rodada")


async def test_excecao_na_rodada_garantia_envia_e_observador_recebe_o_erro() -> None:
    obs = ObservadorGravador()
    vistos: list[ResumoRodada] = []

    async def garantia(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
        vistos.append(resumo)
        return (
            "Desculpe, tive um problema. Já te respondo." if resumo.saidas_enviadas == 0 else None
        )

    c = await criar_cenario(
        [], llm_cls=_LLMQueQuebra, ganchos=GanchosTurno(garantia=garantia, observador=obs)
    )
    await c.turno("oi")  # nao propaga: a garantia respondeu ao cliente

    assert c.canal.textos == ["Desculpe, tive um problema. Já te respondo."]
    assert vistos[0].erro is not None and "RuntimeError" in vistos[0].erro
    assert vistos[0].saidas_enviadas == 0
    assert len(obs.resumos) == 1
    r = obs.resumos[0]
    assert r.erro is not None and "explodiu no meio da rodada" in r.erro
    assert r.texto_final == "Desculpe, tive um problema. Já te respondo."  # reflete a garantia
    assert r.saidas_enviadas == 1
    assert len(c.conversas.saidas) == 1  # registrada como saida da conversa


async def test_excecao_sem_texto_da_garantia_continua_propagando() -> None:
    obs = ObservadorGravador()
    c = await criar_cenario([], llm_cls=_LLMQueQuebra, ganchos=GanchosTurno(observador=obs))
    c.cliente_diz("oi")
    with pytest.raises(RuntimeError, match="explodiu"):
        await c.caso(c.conversa_id)
    assert obs.resumos[0].erro is not None  # o observador viu mesmo assim


async def test_garantia_pode_enviar_texto_numa_rodada_sem_erro() -> None:
    async def garantia(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
        return "Texto garantido." if resumo.erro is None else None

    c = await criar_cenario([texto("Oi!")], ganchos=GanchosTurno(garantia=garantia))
    await c.turno("oi")
    assert c.canal.textos == ["Oi!", "Texto garantido."]


async def test_resposta_descartada_nao_aciona_a_garantia() -> None:
    chamou: list[ResumoRodada] = []

    async def garantia(ctx: ContextoTurno, resumo: ResumoRodada) -> str | None:
        chamou.append(resumo)
        return "NAO DEVERIA SAIR"

    obs = ObservadorGravador()

    def chega_mensagem(_: list[MensagemLLM]) -> RespostaRoteirizada:
        c.cliente_diz("e outra coisa")  # o cliente escreve enquanto o LLM responde
        return texto("resposta velha")

    c = await criar_cenario(
        [chega_mensagem], ganchos=GanchosTurno(garantia=garantia, observador=obs)
    )
    await c.turno("oi")

    assert c.canal.enviadas == []  # descartada
    assert chamou == []
    assert len(obs.resumos) == 1  # o observador ainda registra a rodada
    assert "resposta_descartada" in [tipo for tipo, _ in obs.resumos[0].eventos]
    assert obs.resumos[0].saidas_enviadas == 0


# --- contexto das ferramentas ----------------------


async def test_ferramentas_recebem_enviar_imagem_e_fotos() -> None:
    from app.application.agente.contexto import ContextoFerramentas
    from app.application.agente.ferramentas import CatalogoFerramentas
    from app.application.canal import TipoMensagem
    from app.application.fotos import RepositorioFotos
    from app.application.llm import ResultadoFerramenta

    class CatalogoEspiao(CatalogoFerramentas):
        ctx: ContextoFerramentas | None = None

        async def executar(self, nome: str, entrada: Any, estado: Any, ctx: Any) -> Any:
            self.ctx = ctx
            return await super().executar(nome, entrada, estado, ctx)

    class FotosFalsas:
        pass

    fotos: RepositorioFotos = FotosFalsas()
    catalogo = CatalogoEspiao()
    c = await criar_cenario(
        [
            RespostaRoteirizada(chamadas=[chamada("t1", "registrar_interesse", INTERESSE_16)]),
            texto("ok"),
        ],
        catalogo=catalogo,
        fotos=fotos,
    )
    await c.turno("oi")

    assert catalogo.ctx is not None
    assert catalogo.ctx.fotos is fotos
    assert catalogo.ctx.enviar_imagem is not None
    await catalogo.ctx.enviar_imagem("http://x/foto.jpg")
    ultima = c.canal.enviadas[-1]
    assert ultima.tipo is TipoMensagem.IMAGEM and ultima.midia_url == "http://x/foto.jpg"
    assert ResultadoFerramenta  # import usado so para tipar o cenario
