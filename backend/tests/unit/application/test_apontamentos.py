"""Casos de uso de apontamentos (spec 033): loja aponta e acompanha; equipe ve a fila e decide."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from app.application.apontamentos import (
    ApontamentoNaoEncontrado,
    CasosApontamentosAdmin,
    CasosApontamentosLoja,
    MensagemApontavel,
    MensagemNaoApontavel,
    MensagemNaoEncontrada,
)
from app.application.relogio import RelogioParedeFalso
from app.domain.apontamentos import (
    LIMITE_REGRAS,
    ApontamentoInvalido,
    ApontamentoTravado,
    LimiteDeRegras,
    OrigemApontamento,
    SituacaoApontamento,
)
from tests.unit.application.memoria_apontamentos import (
    ApontamentosEmMemoria,
    MensagensEmMemoria,
    RegrasEmMemoria,
)

LOJA = uuid4()
OUTRA_LOJA = uuid4()
USUARIO = uuid4()
EQUIPE = uuid4()
CONVERSA = uuid4()
TEXTO_IA = "Temos o iPhone 15 por R$ 5.000"


def _mensagem(
    loja: UUID = LOJA,
    autor: str = "ia",
    canal: str = "whatsapp",
    telefone: str | None = "5511999990000",
    conteudo: str | None = TEXTO_IA,
) -> MensagemApontavel:
    return MensagemApontavel(
        id=uuid4(),
        loja_id=loja,
        conversa_id=CONVERSA,
        autor=autor,
        conteudo=conteudo,
        canal=canal,
        telefone_lead=telefone,
    )


class Cenario:
    def __init__(self) -> None:
        self.apontamentos = ApontamentosEmMemoria()
        self.mensagens = MensagensEmMemoria()
        self.regras = RegrasEmMemoria()
        self.relogio = RelogioParedeFalso()
        self.loja = CasosApontamentosLoja(self.apontamentos, self.mensagens)
        self.admin = CasosApontamentosAdmin(self.apontamentos, self.regras, self.relogio)

    async def apontado(self, **extra: object) -> UUID:
        mensagem = self.mensagens.adicionar(_mensagem())
        ap = await self.loja.apontar(
            LOJA, USUARIO, mensagem.id, "Não temos o 15, só o 14", "Sem estoque"
        )
        return ap.id


@pytest.fixture
def c() -> Cenario:
    return Cenario()


# --- loja: apontar ------------------------------------------------------------------------


async def test_apontar_mensagem_da_ia_salva_pendente_com_tudo(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(_mensagem())

    ap = await c.loja.apontar(
        LOJA, USUARIO, mensagem.id, "  Não temos o 15, só o 14  ", "  Sem estoque "
    )

    assert ap.situacao is SituacaoApontamento.PENDENTE
    assert (ap.loja_id, ap.conversa_id, ap.mensagem_id, ap.usuario_id) == (
        LOJA,
        CONVERSA,
        mensagem.id,
        USUARIO,
    )
    assert ap.texto_original == TEXTO_IA
    assert ap.correcao == "Não temos o 15, só o 14"
    assert ap.motivo == "Sem estoque"
    assert ap.origem is OrigemApontamento.CONVERSA


async def test_origem_simulador_pelo_canal_webchat(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(_mensagem(canal="webchat"))
    ap = await c.loja.apontar(LOJA, USUARIO, mensagem.id, "certo", None)
    assert ap.origem is OrigemApontamento.SIMULADOR


async def test_origem_simulador_pelo_telefone_demo(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(_mensagem(telefone="demo:abc"))
    ap = await c.loja.apontar(LOJA, USUARIO, mensagem.id, "certo", None)
    assert ap.origem is OrigemApontamento.SIMULADOR


async def test_correcao_obrigatoria(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(_mensagem())
    with pytest.raises(ApontamentoInvalido) as erro:
        await c.loja.apontar(LOJA, USUARIO, mensagem.id, "   ", None)
    assert erro.value.campo == "correcao"
    assert c.apontamentos.itens == {}


@pytest.mark.parametrize("autor", ["cliente", "vendedor"])
async def test_so_mensagem_da_ia_pode_ser_apontada(c: Cenario, autor: str) -> None:
    mensagem = c.mensagens.adicionar(_mensagem(autor=autor))
    with pytest.raises(MensagemNaoApontavel):
        await c.loja.apontar(LOJA, USUARIO, mensagem.id, "certo", None)


async def test_mensagem_de_outra_loja_ou_inexistente_nao_e_encontrada(c: Cenario) -> None:
    de_outra = c.mensagens.adicionar(_mensagem(loja=OUTRA_LOJA))
    with pytest.raises(MensagemNaoEncontrada):
        await c.loja.apontar(LOJA, USUARIO, de_outra.id, "certo", None)
    with pytest.raises(MensagemNaoEncontrada):
        await c.loja.apontar(LOJA, USUARIO, uuid4(), "certo", None)


async def test_mesma_mensagem_apontada_duas_vezes_gera_dois(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(_mensagem())
    a = await c.loja.apontar(LOJA, USUARIO, mensagem.id, "um", None)
    b = await c.loja.apontar(LOJA, uuid4(), mensagem.id, "dois", None)
    assert a.id != b.id
    assert (await c.loja.listar(LOJA)).total == 2


# --- loja: editar, retirar, listar --------------------------------------------------------


async def test_editar_pendente_troca_correcao_e_motivo(c: Cenario) -> None:
    ap_id = await c.apontado()
    ap = await c.loja.editar(LOJA, ap_id, "  Só temos o 14 ", None)
    assert ap.correcao == "Só temos o 14" and ap.motivo is None


async def test_editar_com_correcao_vazia_nao_grava(c: Cenario) -> None:
    ap_id = await c.apontado()
    with pytest.raises(ApontamentoInvalido) as erro:
        await c.loja.editar(LOJA, ap_id, "", "motivo")
    assert erro.value.campo == "correcao"
    assert c.apontamentos.itens[ap_id].correcao == "Não temos o 15, só o 14"


async def test_editar_ou_retirar_decidido_e_travado(c: Cenario) -> None:
    ap_id = await c.apontado()
    await c.admin.decidir(ap_id, SituacaoApontamento.NAO_E_ERRO, "Está certo", None, EQUIPE)

    with pytest.raises(ApontamentoTravado):
        await c.loja.editar(LOJA, ap_id, "outra", None)
    with pytest.raises(ApontamentoTravado):
        await c.loja.retirar(LOJA, ap_id)
    assert ap_id in c.apontamentos.itens


async def test_editar_ou_retirar_de_outra_loja_ou_inexistente(c: Cenario) -> None:
    ap_id = await c.apontado()
    with pytest.raises(ApontamentoNaoEncontrado):
        await c.loja.editar(OUTRA_LOJA, ap_id, "x", None)
    with pytest.raises(ApontamentoNaoEncontrado):
        await c.loja.retirar(OUTRA_LOJA, ap_id)
    with pytest.raises(ApontamentoNaoEncontrado):
        await c.loja.retirar(LOJA, uuid4())


async def test_retirar_pendente_apaga(c: Cenario) -> None:
    ap_id = await c.apontado()
    await c.loja.retirar(LOJA, ap_id)
    assert c.apontamentos.itens == {}


async def test_listar_filtra_por_situacao_e_conversa_e_so_da_loja(c: Cenario) -> None:
    a = await c.apontado()
    b = await c.apontado()
    await c.admin.decidir(a, SituacaoApontamento.RESOLVIDO, "ok", None, EQUIPE)
    de_outra = c.mensagens.adicionar(_mensagem(loja=OUTRA_LOJA))
    await c.loja.apontar(OUTRA_LOJA, USUARIO, de_outra.id, "x", None)

    todos = await c.loja.listar(LOJA)
    assert todos.total == 2
    assert [i.id for i in todos.itens] == [b, a]  # mais recente primeiro
    pendentes = await c.loja.listar(LOJA, situacao=SituacaoApontamento.PENDENTE)
    assert [i.id for i in pendentes.itens] == [b]
    assert (await c.loja.listar(LOJA, conversa_id=uuid4())).total == 0
    assert (await c.loja.listar(LOJA, conversa_id=CONVERSA)).total == 2


async def test_loja_ve_decisao_e_nota(c: Cenario) -> None:
    ap_id = await c.apontado()
    await c.admin.decidir(ap_id, SituacaoApontamento.RESOLVIDO, "  Já corrigido  ", None, EQUIPE)
    [item] = (await c.loja.listar(LOJA)).itens
    assert item.situacao is SituacaoApontamento.RESOLVIDO
    assert item.nota_equipe == "Já corrigido"
    assert item.texto_original == TEXTO_IA  # a loja ve o proprio texto, sem anonimizar


# --- admin: fila e contador ---------------------------------------------------------------


async def test_fila_anonimiza_texto_correcao_e_motivo(c: Cenario) -> None:
    mensagem = c.mensagens.adicionar(
        _mensagem(conteudo="Oi Maria Souza, me chama em 11 98888-7777")
    )
    await c.loja.apontar(
        LOJA, USUARIO, mensagem.id, "Não chame a Maria pelo telefone 11 98888-7777", "Maria pediu"
    )
    c.apontamentos.nomes_lead[CONVERSA] = ("Maria Souza",)
    c.apontamentos.lojas[LOJA] = "Loja A"

    pagina = await c.admin.fila()

    [item] = pagina.itens
    assert item.loja_nome == "Loja A"
    ap = item.apontamento
    assert ap.texto_original == "Oi [cliente], me chama em [telefone]"
    assert ap.correcao == "Não chame a [cliente] pelo telefone [telefone]"
    assert ap.motivo == "[cliente] pediu"
    assert item.nomes_lead == ()
    # o original continua guardado
    assert "Maria" in next(iter(c.apontamentos.itens.values())).texto_original


async def test_fila_filtra_por_loja_e_situacao_do_mais_antigo_ao_mais_novo(c: Cenario) -> None:
    a = await c.apontado()
    b = await c.apontado()
    de_outra = c.mensagens.adicionar(_mensagem(loja=OUTRA_LOJA))
    await c.loja.apontar(OUTRA_LOJA, USUARIO, de_outra.id, "x", None)
    await c.admin.decidir(a, SituacaoApontamento.NAO_E_ERRO, None, None, EQUIPE)

    assert [i.apontamento.id for i in (await c.admin.fila(loja_id=LOJA)).itens] == [a, b]
    pendentes = await c.admin.fila(loja_id=LOJA, situacao=SituacaoApontamento.PENDENTE)
    assert [i.apontamento.id for i in pendentes.itens] == [b]
    assert (await c.admin.fila()).total == 3


async def test_contador_de_pendentes(c: Cenario) -> None:
    a = await c.apontado()
    await c.apontado()
    assert await c.admin.contar_pendentes() == 2
    await c.admin.decidir(a, SituacaoApontamento.RESOLVIDO, None, None, EQUIPE)
    assert await c.admin.contar_pendentes() == 1


# --- admin: decidir -----------------------------------------------------------------------


async def test_decidir_grava_situacao_nota_quem_e_quando(c: Cenario) -> None:
    ap_id = await c.apontado()

    decisao = await c.admin.decidir(
        ap_id, SituacaoApontamento.NAO_E_ERRO, "  O preço estava certo ", None, EQUIPE
    )

    assert decisao.situacao is SituacaoApontamento.NAO_E_ERRO
    assert decisao.nota_equipe == "O preço estava certo"
    assert decisao.regra is None
    gravado = c.apontamentos.itens[ap_id]
    assert gravado.decidido_por == EQUIPE
    assert gravado.decidido_em == c.relogio.agora()


async def test_vira_regra_com_texto_cria_a_regra_da_loja_ligada_ao_apontamento(
    c: Cenario,
) -> None:
    ap_id = await c.apontado()

    decisao = await c.admin.decidir(
        ap_id,
        SituacaoApontamento.VIROU_REGRA,
        "Virou regra",
        "  Nunca ofereça modelo sem estoque.  ",
        EQUIPE,
    )

    assert decisao.situacao is SituacaoApontamento.VIROU_REGRA
    assert decisao.regra is not None
    assert decisao.regra.texto == "Nunca ofereça modelo sem estoque."
    [regra] = await c.regras.listar(LOJA)
    assert (regra.apontamento_id, regra.criado_por) == (ap_id, EQUIPE)
    assert c.regras.travadas == [LOJA]  # serializou a loja antes de contar


async def test_vira_regra_sem_texto_decide_sem_criar_regra(c: Cenario) -> None:
    ap_id = await c.apontado()
    decisao = await c.admin.decidir(ap_id, SituacaoApontamento.VIROU_REGRA, None, "  ", EQUIPE)
    assert decisao.regra is None
    assert await c.regras.listar(LOJA) == []


async def test_regra_so_com_vira_regra(c: Cenario) -> None:
    ap_id = await c.apontado()
    with pytest.raises(ApontamentoInvalido) as erro:
        await c.admin.decidir(ap_id, SituacaoApontamento.RESOLVIDO, None, "uma regra", EQUIPE)
    assert erro.value.campo == "regra"
    assert c.apontamentos.itens[ap_id].situacao is SituacaoApontamento.PENDENTE


async def test_regra_acima_de_300_caracteres_nao_decide(c: Cenario) -> None:
    ap_id = await c.apontado()
    with pytest.raises(ApontamentoInvalido) as erro:
        await c.admin.decidir(ap_id, SituacaoApontamento.VIROU_REGRA, None, "x" * 301, EQUIPE)
    assert erro.value.campo == "regra"
    assert c.apontamentos.itens[ap_id].situacao is SituacaoApontamento.PENDENTE


async def test_limite_de_30_regras_nao_decide_e_deixa_pendente(c: Cenario) -> None:
    for i in range(LIMITE_REGRAS):
        await c.regras.criar(LOJA, f"regra {i}")
    ap_id = await c.apontado()

    with pytest.raises(LimiteDeRegras):
        await c.admin.decidir(ap_id, SituacaoApontamento.VIROU_REGRA, None, "mais uma", EQUIPE)

    assert c.apontamentos.itens[ap_id].situacao is SituacaoApontamento.PENDENTE
    assert await c.regras.contar(LOJA) == LIMITE_REGRAS


async def test_decidir_de_novo_e_travado(c: Cenario) -> None:
    ap_id = await c.apontado()
    await c.admin.decidir(ap_id, SituacaoApontamento.RESOLVIDO, None, None, EQUIPE)
    with pytest.raises(ApontamentoTravado):
        await c.admin.decidir(ap_id, SituacaoApontamento.NAO_E_ERRO, None, None, EQUIPE)


async def test_decidir_para_pendente_e_invalido(c: Cenario) -> None:
    ap_id = await c.apontado()
    with pytest.raises(ApontamentoInvalido) as erro:
        await c.admin.decidir(ap_id, SituacaoApontamento.PENDENTE, None, None, EQUIPE)
    assert erro.value.campo == "situacao"


async def test_decidir_inexistente(c: Cenario) -> None:
    with pytest.raises(ApontamentoNaoEncontrado):
        await c.admin.decidir(uuid4(), SituacaoApontamento.RESOLVIDO, None, None, EQUIPE)


async def test_decisao_perdida_para_outra_decisao_na_corrida_e_travada(c: Cenario) -> None:
    """Duas decisoes juntas: a condicional no banco deixa so uma valer (a outra recebe 409)."""
    ap_id = await c.apontado()
    original = c.apontamentos.decidir_se_pendente

    async def perde_a_corrida(*args: object, **kwargs: object) -> bool:
        await original(  # type: ignore[arg-type]
            ap_id, SituacaoApontamento.RESOLVIDO, None, None, c.relogio.agora()
        )
        return await original(*args, **kwargs)  # type: ignore[arg-type]

    c.apontamentos.decidir_se_pendente = perde_a_corrida  # type: ignore[method-assign]
    with pytest.raises(ApontamentoTravado):
        await c.admin.decidir(ap_id, SituacaoApontamento.NAO_E_ERRO, None, None, EQUIPE)


async def test_lead_da_conversa_chega_a_loja_e_a_fila_sem_afrouxar_a_anonimizacao(
    c: Cenario,
) -> None:
    lead = uuid4()
    c.apontamentos.leads[CONVERSA] = lead
    c.apontamentos.nomes_lead[CONVERSA] = ("Maria Souza",)
    mensagem = c.mensagens.adicionar(_mensagem())
    criado = await c.loja.apontar(LOJA, USUARIO, mensagem.id, "Chame a Maria Souza", None)

    da_loja = await c.loja.listar(LOJA)
    (da_fila,) = (await c.admin.fila()).itens

    assert criado.lead_id == lead
    assert da_loja.itens[0].lead_id == lead
    assert da_fila.apontamento.lead_id == lead
    assert da_fila.apontamento.correcao == "Chame a [cliente]"
