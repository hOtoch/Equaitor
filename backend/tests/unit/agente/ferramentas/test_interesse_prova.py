"""`registrar_interesse` so grava o que o cliente escolheu (spec 069, EQ-529).

Casos reais de 2026-12-19 (anonimizados): a IA recomendou o iPhone 16e 128GB branco novo e o
iPhone 15 128GB preto seminovo; "qual dos 2 e melhor para tirar foto?" gravou modelo, cor,
capacidade e condicao; "pode ser o iphone 16 entao" gravou o iPhone 16 (que custa bem mais e
estourava o orcamento); "quais tem disponivel?" (pergunta da cor) virou "tanto faz".
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.prova_escolha import instrucao_nao_registrado
from app.application.config.modelos import LinhaEstoqueLocal
from app.domain.escolha import Oferecido
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho
from tests.unit.application.agente.apoio_ferramentas import Ambiente, criar_ambiente

IP16E = Oferecido(
    "IP16E-128-BRA", "iPhone 16e", 128, Condicao.NOVO, "Branco", Decimal("3609.05"), 1
)
IP15 = Oferecido(
    "IP15-128-PRE-SN", "iPhone 15", 128, Condicao.SEMINOVO, "Preto", Decimal("3324.05"), 2
)
M16E = ModeloAparelho.de("iPhone 16e")


def _item(
    sku: str, modelo: str, gb: int, cor: str, preco: str, condicao: Condicao = Condicao.NOVO
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de(modelo),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal(preco)),
        quantidade=2,
        bateria_pct=90 if condicao is Condicao.SEMINOVO else None,
    )


ITENS = [
    _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco", "3609.05"),
    _item("IP16E-128-PRE", "iPhone 16e", 128, "Preto", "3609.05"),
    _item("IP15-128-PRE-SN", "iPhone 15", 128, "Preto", "3324.05", Condicao.SEMINOVO),
    _item("IP16-128-PRE", "iPhone 16", 128, "Preto", "4899.00"),
]

VAZIO = EstadoAtendimento()
OFERECIDOS = (IP16E.para_dict(), IP15.para_dict())


def _estado(**campos: object) -> EstadoAtendimento:
    return replace(VAZIO, oferecidos=OFERECIDOS, **campos)  # type: ignore[arg-type]


async def _amb(fala: str | None, itens: list[ItemEstoque] | None = None) -> Ambiente:
    amb = await criar_ambiente(ITENS if itens is None else itens)
    amb.ctx = replace(amb.ctx, fala_do_cliente=fala)
    return amb


async def test_pergunta_de_comparacao_nao_grava_nada() -> None:
    """2026-12-19: "qual dos 2 e melhor para tirar foto?" gravou o 16e branco 128GB novo."""
    amb = await _amb("qual dos 2 é melhor para tirar foto?")
    estado = _estado()

    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 16e", "cor": "Branco", "capacidade": "128GB", "condicao": "novo"},
        estado,
    )

    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo is None
    assert r.estado.ficha.interesse.cor is None
    assert r.estado.ficha.interesse.capacidade is None
    assert r.estado.ficha.interesse.condicao is None
    assert set(r.conteudo["nao_registrado"]) == {"modelo", "cor", "capacidade", "condição"}
    assert r.conteudo["instrucao"] == instrucao_nao_registrado(r.conteudo["nao_registrado"])
    assert "proximo_passo" not in r.conteudo


async def test_modelo_sem_prova_ainda_grava_orcamento_e_uso() -> None:
    amb = await _amb("qual dos 2 é melhor para tirar foto? tenho uns 4 mil")

    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 16e", "orcamento_max": "4 mil", "uso": "tirar foto"},
        _estado(),
    )

    assert r.estado.ficha.interesse.modelo is None
    assert r.estado.ficha.orcamento_max == Dinheiro(Decimal("4000"))
    assert r.estado.ficha.uso == "tirar foto"
    assert r.conteudo["nao_registrado"] == ["modelo"]


async def test_modelo_parecido_pergunta_qual_dos_dois_com_os_precos() -> None:
    """2026-12-19: "pode ser o iphone 16 entao" (o 16e estava recomendado) gravou o iPhone 16."""
    amb = await _amb("pode ser o iphone 16 então")
    estado = _estado()

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16"}, estado)

    assert r.erro
    assert r.conteudo.get("recusa") is True
    msg = r.conteudo["erro"]
    assert "iPhone 16e" in msg and "iPhone 16 " in msg + " "
    assert "R$ 3.609,05" in msg
    assert "R$ 4.899,00" in msg
    assert "qual dos dois" in msg
    assert r.estado == estado


_RESPOSTA_QUAL_DOS_DOIS = (
    "O iPhone 16e custa R$ 3.609,05 no Pix e o iPhone 16 custa R$ 4.899,00 no Pix. "
    "Qual dos dois você quer?"
)


@pytest.mark.parametrize(
    "fala",
    ["iphone 16", "o iphone 16 mesmo", "o iphone 16, mesmo sendo mais caro"],
)
async def test_resposta_a_pergunta_qual_dos_dois_grava_o_iphone_16(fala: str) -> None:
    """Revisao 1 do PR 507: a recusa do modelo parecido vale uma vez. Depois que a IA perguntou
    "qual dos dois" (a resposta anterior cita o 16 e o 16e), a resposta do cliente grava."""
    amb = await _amb(fala)
    estado = _estado(ultima_resposta_ia=_RESPOSTA_QUAL_DOS_DOIS)

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16"}, estado)

    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("iPhone 16")


async def test_modelo_parecido_ainda_recusa_se_a_ia_nao_perguntou_qual_dos_dois() -> None:
    amb = await _amb("pode ser o iphone 16 então")
    estado = _estado(ultima_resposta_ia="Recomendo o iPhone 16e e o iPhone 15. Algum te agrada?")

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16"}, estado)

    assert r.erro and r.conteudo.get("recusa") is True


async def test_cliente_fica_com_o_16_depois_do_upgrade_para_o_16_pro() -> None:
    """Revisao 1 do PR 507: ficha com o iPhone 16 confirmado e o 16 Pro oferecido (upgrade); "vou
    ficar com o 16 mesmo" e o modelo da ficha: nao e parecido a recusar."""
    pro = Oferecido(
        "IP16PRO-128-PRE", "iPhone 16 Pro", 128, Condicao.NOVO, "Preto", Decimal("6000"), 1
    )
    m16 = ModeloAparelho.de("iPhone 16")
    amb = await _amb("não, vou ficar com o 16 mesmo")
    estado = replace(
        VAZIO,
        oferecidos=(pro.para_dict(),),
        ficha=VAZIO.ficha.com_interesse(modelo=m16, capacidade=Capacidade(128)),
    )

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16"}, estado)

    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo == m16


async def test_modelo_parecido_que_a_loja_nao_tem() -> None:
    amb = await _amb("pode ser o iphone 16 então", [i for i in ITENS if i.sku != "IP16-128-PRE"])

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16e"}, _estado())

    assert r.erro and r.conteudo.get("recusa") is True
    assert "não tem o iPhone 16" in r.conteudo["erro"]
    assert "R$ 3.609,05" in r.conteudo["erro"]


async def test_aceitar_o_oferecido_vale_para_capacidade_condicao_e_cor() -> None:
    amb = await _amb("pode ser o iphone 16e")

    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 16e", "cor": "Branco", "capacidade": "128GB", "condicao": "novo"},
        _estado(),
    )

    assert not r.erro, r.conteudo
    i = r.estado.ficha.interesse
    assert (i.modelo, i.capacidade, i.condicao, i.cor) == (
        M16E,
        Capacidade(128),
        Condicao.NOVO,
        "Branco",
    )
    assert "nao_registrado" not in r.conteudo


async def test_modelo_citado_mas_cor_inventada_fica_de_fora() -> None:
    amb = await _amb("quero o iphone 16e")

    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 16e", "cor": "Preto", "capacidade": "128GB"},
        VAZIO,
    )

    assert r.estado.ficha.interesse.modelo == M16E
    assert r.estado.ficha.interesse.cor is None
    assert r.estado.ficha.interesse.capacidade is None
    assert r.conteudo["nao_registrado"] == ["cor", "capacidade"]
    assert "proximo_passo" in r.conteudo


async def test_valor_sem_prova_mantem_o_da_ficha() -> None:
    amb = await _amb("quero o iphone 16e")
    ficha = VAZIO.ficha.com_interesse(modelo=M16E, capacidade=Capacidade(128), cor="Branco")
    estado = replace(VAZIO, ficha=ficha)

    r = await amb.rodar("registrar_interesse", {"modelo": "iPhone 16e", "cor": "Preto"}, estado)

    assert r.estado.ficha.interesse.cor == "Branco"
    assert r.conteudo["nao_registrado"] == ["cor"]


async def test_tanto_faz_da_ia_sem_o_tanto_faz_na_fala_nao_grava() -> None:
    """2026-12-19: "quais tem disponivel?" era a pergunta da cor e virou "tanto faz"."""
    amb = await _amb("quais tem disponível?")
    ficha = VAZIO.ficha.com_interesse(modelo=M16E, capacidade=Capacidade(128))
    estado = replace(VAZIO, ficha=ficha)

    r = await amb.rodar(
        "registrar_interesse", {"modelo": "iPhone 16e", "sem_preferencia": ["cor"]}, estado
    )

    assert not r.erro, r.conteudo
    assert not r.estado.ficha.interesse.sem_preferencia


async def test_tanto_faz_na_fala_grava_o_campo() -> None:
    amb = await _amb("tanto faz a cor")
    ficha = VAZIO.ficha.com_interesse(modelo=M16E, capacidade=Capacidade(128))
    estado = replace(VAZIO, ficha=ficha)

    r = await amb.rodar(
        "registrar_interesse", {"modelo": "iPhone 16e", "sem_preferencia": ["cor"]}, estado
    )

    assert {c.value for c in r.estado.ficha.interesse.sem_preferencia} == {"cor"}


async def test_sem_fala_tudo_passa_como_antes() -> None:
    amb = await _amb(None)

    r = await amb.rodar(
        "registrar_interesse",
        {"modelo": "iPhone 16e", "cor": "Preto", "capacidade": "128GB", "sem_preferencia": ["cor"]},
        _estado(),
    )

    assert not r.erro
    assert r.estado.ficha.interesse.modelo == M16E
    assert r.estado.ficha.interesse.capacidade == Capacidade(128)
    assert "nao_registrado" not in r.conteudo


async def test_modelo_de_outra_marca_pelo_nome_curto_grava_modelo_e_cor() -> None:
    """Revisao 1 do PR 507: "quero o s24 preto" (sem o "Galaxy") cita o Galaxy S24 do estoque;
    antes da correcao a citacao exigia o nome inteiro e nada era gravado."""
    itens = [
        ItemEstoque(
            sku="SS-S24-PRE",
            modelo=ModeloAparelho.de("Galaxy S24", "Samsung"),
            capacidade=Capacidade(256),
            cor="Preto",
            condicao=Condicao.NOVO,
            preco_pix=Dinheiro(Decimal("3200")),
            quantidade=1,
        ),
        *ITENS,
    ]
    amb = await _amb("quero o s24 preto", itens)
    linhas = [  # o catalogo de modelos da loja vem do estoque local
        LinhaEstoqueLocal(
            i.sku, i.modelo, i.capacidade, i.cor or "", i.condicao, i.preco_pix, i.quantidade, None
        )
        for i in itens
    ]
    await amb.casos.estoque.substituir(amb.loja_id, linhas)

    r = await amb.rodar("registrar_interesse", {"modelo": "Galaxy S24", "cor": "Preto"}, VAZIO)

    assert not r.erro, r.conteudo
    assert r.estado.ficha.interesse.modelo == ModeloAparelho.de("Galaxy S24", "Samsung")
    assert r.estado.ficha.interesse.cor == "Preto"
    assert "nao_registrado" not in r.conteudo
