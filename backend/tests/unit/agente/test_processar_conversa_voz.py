"""O turno com perfil de atendimento (M18, #180): voz no prompt e "emojis: nenhum" pelo codigo.

Cenario em memoria com `FakeLLM`: nenhuma chamada paga.
"""

from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

from app.adapters.outbound.llm.fake import FakeLLM, RespostaRoteirizada
from app.application.agente.prompt import bloco_voz, carregar_prefixo
from app.application.llm import ErroLLM
from app.domain.perfil_atendimento import (
    PerfilAtendimento,
    RespostasAtendimento,
    Ritmo,
    TomPartida,
    UsoEmoji,
)
from tests.unit.application.agente.apoio_processar import (
    Cenario,
    chamada,
    criar_cenario,
    resultados_json,
    texto,
)


class LeitorFalso:
    """`LeitorPerfilAtivo` em memoria: o que `perfil` guardar e o que o turno le."""

    def __init__(self, perfil: PerfilAtendimento | None) -> None:
        self.perfil = perfil
        self.lidos: list[UUID] = []

    async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
        self.lidos.append(loja_id)
        return self.perfil


def _perfil(
    emoji: UsoEmoji = UsoEmoji.NENHUM,
    tom: TomPartida = TomPartida.DESCONTRAIDO,
    rapport: bool = True,
) -> PerfilAtendimento:
    return PerfilAtendimento(
        respostas=RespostasAtendimento(
            tom=tom,
            emoji=emoji,
            ritmo=Ritmo.CONSULTIVO,
            diferenciais=frozenset(),
            expressoes=("bora",),
            cumprimentos=("Fala, tudo bem?",),
            rapport=rapport,
        )
    )


def _sistema(llm: FakeLLM, n: int = 0) -> list[str]:
    return list(llm.chamadas[n].sistema)


def _eventos(c: Cenario, tipo: str) -> list[object]:
    return [e.payload for e in c.eventos.registrados if e.tipo == tipo]


async def test_perfil_sem_emoji() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.NENHUM))
    await c.turno("oi 😀😀 tem iphone?")
    assert c.canal.textos == ["Oi! Tudo bem?"]
    assert _eventos(c, "saida_corrigida") == [{"tipo": "sem_emoji"}]


async def test_perfil_com_emoji_poucos_nao_remove() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.POUCOS))
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Tudo bem? 😍"]
    assert _eventos(c, "saida_corrigida") == []


async def test_sem_perfil_nada_muda() -> None:
    c = await criar_cenario([texto("Oi! Tudo bem? 😍")])
    await c.turno("oi")
    assert c.canal.textos == ["Oi! Tudo bem? 😍"]
    sistema = _sistema(c.llm)
    assert "Voz da loja" not in sistema[1]
    assert "Tom de voz:" in sistema[1]


async def test_perfil_ativo_entra_no_bloco_da_loja_e_o_prefixo_nao_muda() -> None:
    perfil = _perfil(UsoEmoji.POUCOS)
    c = await criar_cenario([texto("Oi!")])
    leitor = LeitorFalso(perfil)
    c.caso._perfis = leitor
    await c.turno("oi")
    sistema = _sistema(c.llm)
    assert sistema[0] == carregar_prefixo()
    assert sistema[1].endswith(bloco_voz(perfil))
    assert "Tom de voz:" not in sistema[1]
    assert leitor.lidos == [c.loja_id]


async def test_perfil_desativado_usa_padrao() -> None:
    """Aprovado num turno e `None` (desativado) no seguinte: o sistema volta ao padrao."""
    c = await criar_cenario([texto("Oi, tudo bem? 😍"), texto("Tudo bem? 😍")])
    leitor = LeitorFalso(_perfil(UsoEmoji.NENHUM))
    c.caso._perfis = leitor
    await c.turno("oi")
    leitor.perfil = None  # o dono desativou
    await c.turno("tem iphone?")
    assert c.canal.textos == ["Oi, tudo bem?", "Tudo bem? 😍"]
    primeiro, segundo = _sistema(c.llm, 0), _sistema(c.llm, 1)
    assert "Voz da loja" in primeiro[1]
    assert "Voz da loja" not in segundo[1]
    assert "Tom de voz:" in segundo[1]
    assert segundo[0] == primeiro[0]
    assert len(leitor.lidos) == 2  # lido a cada turno


async def test_falha_ao_ler_o_perfil_vale_o_padrao() -> None:
    class Quebrado:
        async def perfil_ativo(self, loja_id: UUID) -> PerfilAtendimento | None:
            raise RuntimeError("banco fora")

    c = await criar_cenario([texto("Oi, tudo bem? 😍")])
    c.caso._perfis = Quebrado()
    await c.turno("oi")
    assert c.canal.textos == ["Oi, tudo bem? 😍"]
    assert "Voz da loja" not in _sistema(c.llm)[1]


def _estado_do_turno(llm: FakeLLM, n: int = 0) -> str:
    from app.application.llm import BlocoTexto

    sistema = [m for m in llm.chamadas[n].mensagens if m.papel == "system"]
    return "\n".join(b.texto for b in sistema[-1].blocos if isinstance(b, BlocoTexto))


async def test_bloco_novo_cita_os_textos_do_formulario_e_manda_seguir_a_linha_de_estilo() -> None:
    c = await criar_cenario([texto("Oi!")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.POUCOS))
    await c.turno("oi")
    loja = _sistema(c.llm)[1]
    assert '"Fala, tudo bem?"' in loja
    assert "siga a linha 'Estilo desta resposta'" in loja
    assert "não espelha o jeito do cliente" not in loja


async def test_sem_rapport_o_bloco_diz_que_a_loja_nao_espelha() -> None:
    c = await criar_cenario([texto("Oi!")])
    c.caso._perfis = LeitorFalso(_perfil(rapport=False))
    await c.turno("fala irmão, tem iphone?")
    loja = _sistema(c.llm)[1]
    assert "não espelha o jeito do cliente" in loja
    estado = _estado_do_turno(c.llm)
    assert "Estilo desta resposta (o da loja)" in estado
    assert "irmão" not in estado


async def test_com_rapport_e_cliente_neutro_a_nota_do_turno_e_a_da_loja() -> None:
    c = await criar_cenario([texto("Oi!")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.POUCOS, TomPartida.DESCONTRAIDO))
    await c.turno("oi, quero um iphone 13")
    estado = _estado_do_turno(c.llm)
    assert "Estilo desta resposta (o da loja)" in estado
    assert "seja cordial e direto, sem gíria. Não use emoji." not in estado


async def test_sem_perfil_a_nota_do_turno_e_a_de_sempre() -> None:
    c = await criar_cenario([texto("Oi!")])
    await c.turno("oi, quero um iphone 13")
    assert "Estilo desta resposta" not in _estado_do_turno(c.llm)


async def test_saida_leva_a_versao_do_perfil() -> None:
    """EQ-326 (spec 045): toda saida da IA grava a versao do perfil que montou o prompt."""
    versao = uuid4()
    c = await criar_cenario([texto("Oi, tudo bem?")])
    c.caso._perfis = LeitorFalso(replace(_perfil(UsoEmoji.POUCOS), versao_id=versao))
    await c.turno("oi")
    assert c.canal.enviadas
    assert {m.perfil_versao_id for m in c.canal.enviadas} == {versao}


async def test_mensagem_de_espera_da_falha_da_llm_leva_a_versao() -> None:
    versao = uuid4()
    c = await criar_cenario([RespostaRoteirizada(erro=ErroLLM("fora"))])
    c.caso._perfis = LeitorFalso(replace(_perfil(UsoEmoji.POUCOS), versao_id=versao))
    await c.turno("oi, quero um iphone")
    assert [m.perfil_versao_id for m in c.canal.enviadas] == [versao]


async def test_sem_perfil_saida_sem_versao() -> None:
    c = await criar_cenario([texto("Oi, tudo bem?")])
    await c.turno("oi")
    assert c.canal.enviadas
    assert {m.perfil_versao_id for m in c.canal.enviadas} == {None}


async def test_perfil_sem_versao_no_leitor_grava_nulo() -> None:
    """O perfil do leitor em memoria (sem `versao_id`) nao inventa versao."""
    c = await criar_cenario([texto("Oi!")])
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.POUCOS))
    await c.turno("oi")
    assert {m.perfil_versao_id for m in c.canal.enviadas} == {None}


async def test_a_versao_gravada_e_a_do_turno_mesmo_se_o_leitor_mudar_depois() -> None:
    """A versao vem do perfil lido no turno, sem consulta nova na hora de gravar."""
    v1, v2 = uuid4(), uuid4()
    c = await criar_cenario([texto("Oi!")])
    leitor = LeitorFalso(replace(_perfil(UsoEmoji.POUCOS), versao_id=v1))
    c.caso._perfis = leitor
    await c.turno("oi")
    leitor.perfil = replace(_perfil(UsoEmoji.POUCOS), versao_id=v2)
    assert {m.perfil_versao_id for m in c.canal.enviadas} == {v1}
    assert len(leitor.lidos) == 1


async def test_ritmo_consultivo_do_perfil_chega_as_ferramentas_do_turno() -> None:
    """Spec 050: o ritmo da voz do turno vai para o contexto das ferramentas; o consultar_estoque
    com o modelo devolve a etapa do uso (a pergunta pronta, no tom da loja) antes da capacidade."""
    c = await criar_cenario(
        [
            RespostaRoteirizada(
                chamadas=[chamada("t1", "consultar_estoque", {"modelo": "iPhone 16"})]
            ),
            texto("ok"),
        ]
    )
    c.caso._perfis = LeitorFalso(_perfil(UsoEmoji.BASTANTE, TomPartida.DESCONTRAIDO))
    await c.turno("quero um iphone 16")
    ultima = c.llm.chamadas[1].mensagens[-1]
    (resultado,) = resultados_json(ultima)
    assert resultado["etapa"] == "uso"
    assert "texto_pronto" not in resultado  # a pergunta no tom da loja vem do decisor (spec 052)
