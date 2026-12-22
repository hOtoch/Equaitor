"""Filtro de prova da escolha do cliente (spec 069, EQ-528).

Caso real de 2026-12-19: a IA gravou modelo, cor, capacidade e condicao que o cliente nao disse
(e confirmou os dois aparelhos oferecidos) depois de "qual dos 2 e melhor para tirar foto?".
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from app.application.agente.contexto import ContextoFerramentas
from app.application.agente.estado import EstadoAtendimento
from app.application.agente.ferramentas.prova_escolha import (
    instrucao_nao_registrado,
    provar_interesse,
    provar_item,
)
from app.domain.escolha import Oferecido
from app.domain.estoque import Condicao, ItemEstoque
from app.domain.ficha import Ficha
from app.domain.valores import Capacidade, Dinheiro, ModeloAparelho

IP16E_ESCOLHA = Oferecido(
    "IP16E-128-BRA", "iPhone 16e", 128, Condicao.NOVO, "Branco", Decimal("3609.05"), 1
)
IP15_ESCOLHA = Oferecido(
    "IP15-128-PRE-SN", "iPhone 15", 128, Condicao.SEMINOVO, "Preto", Decimal("3324.05"), 2
)
M16E = ModeloAparelho.de("iPhone 16e")
M15 = ModeloAparelho.de("iPhone 15")


def _item(
    sku: str, modelo: str, gb: int, cor: str, condicao: Condicao = Condicao.NOVO
) -> ItemEstoque:
    return ItemEstoque(
        sku=sku,
        modelo=ModeloAparelho.de(modelo),
        capacidade=Capacidade(gb),
        cor=cor,
        condicao=condicao,
        preco_pix=Dinheiro(Decimal("3609.05")),
        quantidade=2,
        bateria_pct=90 if condicao is Condicao.SEMINOVO else None,
    )


def _ctx(fala: str | None, rodada: str = "r2") -> ContextoFerramentas:
    return ContextoFerramentas(
        loja_id=uuid4(),
        lead_id=uuid4(),
        estoque=None,  # type: ignore[arg-type]
        config=None,  # type: ignore[arg-type]
        hoje=date(2026, 12, 19),
        fala_do_cliente=fala,
        rodada=rodada,
    )


def _estado(*, ficha: Ficha | None = None, **campos: object) -> EstadoAtendimento:
    base = EstadoAtendimento(
        ficha=ficha or Ficha.vazia(),
        oferecidos=(IP16E_ESCOLHA.para_dict(), IP15_ESCOLHA.para_dict()),
    )
    return replace(base, **campos)  # type: ignore[arg-type]


def test_fala_none_deixa_tudo_passar() -> None:
    p = provar_interesse(M15, Capacidade(128), Condicao.SEMINOVO, "Preto", _estado(), _ctx(None))
    assert (p.modelo, p.capacidade, p.condicao, p.cor) == (
        M15,
        Capacidade(128),
        Condicao.SEMINOVO,
        "Preto",
    )
    assert p.nao_registrado == ()


def test_pergunta_nao_grava_nada() -> None:
    """Caso real de 2026-12-19: a pergunta de comparacao nao escolheu nada."""
    p = provar_interesse(
        M15,
        Capacidade(128),
        Condicao.SEMINOVO,
        "Preto",
        _estado(),
        _ctx("qual dos 2 é melhor para tirar foto?"),
    )
    assert (p.modelo, p.capacidade, p.condicao, p.cor) == (None, None, None, None)
    assert p.nao_registrado == ("modelo", "cor", "capacidade", "condição")


def test_pergunta_que_cita_os_dois_modelos_nao_prova_nenhum() -> None:
    p = provar_interesse(M16E, None, None, None, _estado(), _ctx("o 16e ou o 15, qual dura mais?"))
    assert p.modelo is None
    assert p.nao_registrado == ("modelo",)


def test_pergunta_que_cita_um_modelo_prova_o_modelo() -> None:
    """Primeira mensagem: "o iphone 16e de 256 custa quanto?" registra o interesse."""
    p = provar_interesse(
        M16E, Capacidade(256), None, None, _estado(), _ctx("o iphone 16e de 256 custa quanto?")
    )
    assert p.modelo == M16E
    assert p.capacidade == Capacidade(256)


def test_modelo_de_outra_marca_com_sufixo_de_rede_prova_pelo_nome_curto() -> None:
    """Revisao 2 do PR 507: "quero o poco x5" prova o "POCO X5 5G" (ninguem diz o 5G)."""
    poco = ModeloAparelho.de("POCO X5 5G")
    p = provar_interesse(poco, None, None, None, EstadoAtendimento(), _ctx("quero o poco x5"))
    assert p.modelo == poco
    assert p.nao_registrado == ()
    sem_prova = provar_interesse(
        poco, None, None, None, EstadoAtendimento(), _ctx("voces tem algum 5g?")
    )
    assert sem_prova.modelo is None
    assert sem_prova.nao_registrado == ("modelo",)


def test_valor_citado_na_fala_passa_e_o_resto_fica_de_fora() -> None:
    """A IA manda a cor "Branco" e o cliente so falou o modelo (sem aparelho oferecido)."""
    p = provar_interesse(
        M16E, None, None, "Branco", EstadoAtendimento(), _ctx("quero o iphone 16e 256gb")
    )
    assert p.modelo == M16E
    assert p.cor is None
    assert p.nao_registrado == ("cor",)


def test_cor_citada_na_fala_passa() -> None:
    p = provar_interesse(M16E, None, None, "White", _estado(), _ctx("quero o 16e branco"))
    assert p.cor == "White"
    assert p.nao_registrado == ()


def test_igual_ao_da_ficha_passa() -> None:
    ficha = Ficha.vazia().com_interesse(
        modelo=M15, capacidade=Capacidade(256), condicao=Condicao.NOVO, cor="Rosa"
    )
    p = provar_interesse(
        M15, Capacidade(256), Condicao.NOVO, "rosa", _estado(ficha=ficha), _ctx("pode ser")
    )
    assert (p.modelo, p.capacidade, p.condicao) == (M15, Capacidade(256), Condicao.NOVO)
    assert p.cor == "rosa"
    assert p.nao_registrado == ()


def test_igual_ao_da_ficha_de_outro_modelo_nao_vale() -> None:
    """ "Na verdade quero o 15": a capacidade da ficha era do 16e."""
    ficha = Ficha.vazia().com_interesse(modelo=M16E, capacidade=Capacidade(256))
    p = provar_interesse(
        M15, Capacidade(256), None, None, _estado(ficha=ficha), _ctx("na verdade quero o 15")
    )
    assert p.modelo == M15
    assert p.capacidade is None
    assert p.nao_registrado == ("capacidade",)


def test_valor_do_oferecido_escolhido_passa() -> None:
    p = provar_interesse(
        M16E, Capacidade(128), Condicao.NOVO, "Branco", _estado(), _ctx("pode ser o 16e")
    )
    assert (p.modelo, p.capacidade, p.condicao, p.cor) == (
        M16E,
        Capacidade(128),
        Condicao.NOVO,
        "Branco",
    )
    assert p.nao_registrado == ()


def test_valor_diferente_do_oferecido_escolhido_nao_passa() -> None:
    p = provar_interesse(
        M16E, Capacidade(256), Condicao.SEMINOVO, "Preto", _estado(), _ctx("pode ser o 16e")
    )
    assert p.modelo == M16E
    assert (p.capacidade, p.condicao, p.cor) == (None, None, None)
    assert p.nao_registrado == ("cor", "capacidade", "condição")


def test_oferecido_pela_posicao() -> None:
    p = provar_interesse(
        M15, Capacidade(128), Condicao.SEMINOVO, "Preto", _estado(), _ctx("gostei do segundo")
    )
    assert p.modelo == M15 and p.cor == "Preto" and p.condicao is Condicao.SEMINOVO


def test_valor_nao_informado_nao_vira_nao_registrado() -> None:
    p = provar_interesse(None, None, None, None, _estado(), _ctx("oi"))
    assert p.nao_registrado == ()


def test_sem_fala_e_sem_prova_do_modelo_parecido() -> None:
    """ "pode ser o iphone 16 entao": o 16 e citado, o `ler_escolha` diz Parecido (a ferramenta
    recusa antes); o filtro so olha o que a fala cita."""
    m16 = ModeloAparelho.de("iPhone 16")
    p = provar_interesse(m16, None, None, None, _estado(), _ctx("pode ser o iphone 16 então"))
    assert p.modelo == m16


def _so_temos_256() -> EstadoAtendimento:
    """A IA perguntou de um valor so (caso real de 2026-12-22); a capacidade da ficha esta vazia."""
    return EstadoAtendimento(
        ficha=Ficha.vazia().com_interesse(modelo=M16E),
        ultima_resposta_ia=(
            "Não, desse modelo só temos *256GB* preto. Essa capacidade serve para o presente?"
        ),
    )


def test_valor_aceito_na_pergunta_da_ia_passa() -> None:
    """Spec 076: "serve" a pergunta de um valor so prova a capacidade e a cor perguntadas."""
    p = provar_interesse(M16E, Capacidade(256), None, "Black", _so_temos_256(), _ctx("serve"))
    assert (p.modelo, p.capacidade, p.cor) == (M16E, Capacidade(256), "Black")
    assert p.nao_registrado == ()


def test_valor_diferente_do_perguntado_nao_passa() -> None:
    p = provar_interesse(M16E, Capacidade(128), None, "White", _so_temos_256(), _ctx("serve"))
    assert (p.capacidade, p.cor) == (None, None)
    assert p.nao_registrado == ("cor", "capacidade")


def test_valor_aceito_nao_vale_para_outro_modelo() -> None:
    p = provar_interesse(M15, Capacidade(256), None, None, _so_temos_256(), _ctx("serve"))
    assert (p.modelo, p.capacidade) == (None, None)
    assert p.nao_registrado == ("modelo", "capacidade")


def test_item_do_valor_aceito_na_pergunta_da_ia() -> None:
    """`provar_item` herda a regra, porque chama `provar_interesse`."""
    item = _item("IP16E-256-PRE", "iPhone 16e", 256, "Preto")
    outro = _item("IP16E-128-PRE", "iPhone 16e", 128, "Preto")
    assert provar_item(item, _so_temos_256(), _ctx("serve"), [item, outro])
    assert not provar_item(outro, _so_temos_256(), _ctx("serve"), [item, outro])


# --- provar_item ------------------------------------------------------------------------------


def test_item_fala_none_passa() -> None:
    item = _item("IP15-128-PRE-SN", "iPhone 15", 128, "Preto", Condicao.SEMINOVO)
    assert provar_item(item, _estado(), _ctx(None), [item])


def test_item_sem_escolha_e_falso() -> None:
    """A pergunta de comparacao nao confirma nenhum dos dois."""
    for item in (
        _item("IP15-128-PRE-SN", "iPhone 15", 128, "Preto", Condicao.SEMINOVO),
        _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco"),
    ):
        assert not provar_item(
            item, _estado(), _ctx("qual dos 2 é melhor para tirar foto?"), [item]
        )


def test_item_ja_confirmado_passa() -> None:
    item = _item("IP15-128-PRE-SN", "iPhone 15", 128, "Preto", Condicao.SEMINOVO)
    ficha = Ficha.vazia().com_interesse(sku_estoque_confirmado=item.sku)
    assert provar_item(item, _estado(ficha=ficha), _ctx("qual é melhor?"), [item])


def test_item_do_oferecido_escolhido_passa() -> None:
    item = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    assert provar_item(item, _estado(), _ctx("pode ser o 16e"), [item])


def test_item_de_outro_oferecido_nao_passa() -> None:
    outro = _item("IP15-128-PRE-SN", "iPhone 15", 128, "Preto", Condicao.SEMINOVO)
    assert not provar_item(outro, _estado(), _ctx("pode ser o 16e"), [outro])


@pytest.mark.parametrize(
    "fala",
    [
        "quero o 16e preto",
        "pode ser o 16e, mas na cor preta",
        "gostei do primeiro, mas em preto",
    ],
)
def test_item_do_modelo_oferecido_em_outra_cor_passa_pelos_atributos(fala: str) -> None:
    """Revisao 1 do PR 507: o cliente escolhe o 16e oferecido (branco) mas pede o preto; o sku do
    preto e de outro item do MESMO modelo e vale pela conferencia dos atributos (modelo e cor
    ditos; capacidade e condicao vem do oferecido escolhido)."""
    preto = _item("IP16E-128-PRE", "iPhone 16e", 128, "Preto")
    branco = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    assert provar_item(preto, _estado(), _ctx(fala), [preto, branco])


def test_item_pelo_aceite_da_oferta_unica() -> None:
    item = _item("IP13-128-AZUL", "iPhone 13", 128, "Azul")
    estado = replace(EstadoAtendimento(), oferta_unica={"sku": item.sku, "rodada": "r1"})
    assert provar_item(item, estado, _ctx("pode ser", rodada="r2"), [item])
    assert not provar_item(item, estado, _ctx("pode ser", rodada="r1"), [item])  # mesma rodada
    assert not provar_item(item, estado, _ctx("quero ver outras", rodada="r2"), [item])


def test_item_por_atributos_provados_com_cor_e_capacidade_unicas() -> None:
    """ "Quero o 16e": so existe o 16e 128 branco no estoque: a cor e a capacidade vem dele."""
    item = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    estado = EstadoAtendimento()  # sem oferecidos
    assert provar_item(item, estado, _ctx("quero o iphone 16e"), [item])


def test_item_por_atributos_nao_vale_com_duas_cores() -> None:
    preto = _item("IP16E-128-PRE", "iPhone 16e", 128, "Preto")
    branco = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    estado = EstadoAtendimento()
    assert not provar_item(branco, estado, _ctx("quero o iphone 16e"), [preto, branco])
    assert provar_item(branco, estado, _ctx("quero o iphone 16e branco"), [preto, branco])


def test_item_por_atributos_nao_vale_com_duas_capacidades() -> None:
    a = _item("A", "iPhone 16e", 128, "Branco")
    b = _item("B", "iPhone 16e", 256, "Branco")
    estado = EstadoAtendimento()
    assert not provar_item(a, estado, _ctx("quero o iphone 16e"), [a, b])
    assert provar_item(a, estado, _ctx("quero o iphone 16e 128gb"), [a, b])


def test_item_por_atributos_nao_vale_em_pergunta() -> None:
    item = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    assert not provar_item(
        item, EstadoAtendimento(), _ctx("o iphone 16e tem quanto de bateria?"), [item]
    )


def test_item_sem_modelo_citado_nem_na_ficha_nao_passa() -> None:
    item = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    assert not provar_item(item, EstadoAtendimento(), _ctx("tanto faz"), [item])


def test_instrucao_do_nao_registrado() -> None:
    texto = instrucao_nao_registrado(("cor", "capacidade"))
    assert texto.startswith("O cliente ainda não escolheu: cor, capacidade.")
    assert "Não presuma" in texto
    assert "pergunte" not in texto.lower()  # spec 052: ferramenta nao dita pergunta
    assert texto == (
        "O cliente ainda não escolheu: cor, capacidade. Não presuma: responda o que ele "
        "perguntou e só registre depois que ele escolher."
    )


@pytest.mark.parametrize("fala", ["sim", "tenho", "top", "blz"])
def test_sim_a_outro_assunto_nao_escolhe_o_unico_oferecido(fala: str) -> None:
    """Integracao da spec 076: com um so aparelho recomendado, o "sim" a pergunta da troca nao e a
    escolha do aparelho."""
    estado = _estado(
        oferecidos=(IP16E_ESCOLHA.para_dict(),),
        ultima_resposta_ia="O iPhone 16e de 128GB sai por R$ 3.609,05. Tem aparelho para dar na "
        "troca?",
    )
    provado = provar_interesse(M16E, Capacidade(128), None, "Branco", estado, _ctx(fala))
    assert provado.capacidade is None and provado.cor is None
    item = _item("IP16E-128-BRA", "iPhone 16e", 128, "Branco")
    assert not provar_item(item, estado, _ctx(fala), [item])


@pytest.mark.parametrize(
    "resposta", ["Te indico o iPhone 16e. O que acha?", "O 16e branco serve pra você?"]
)
def test_sim_a_oferta_continua_escolhendo_o_unico_oferecido(resposta: str) -> None:
    estado = _estado(oferecidos=(IP16E_ESCOLHA.para_dict(),), ultima_resposta_ia=resposta)
    provado = provar_interesse(M16E, Capacidade(128), None, "Branco", estado, _ctx("fechado"))
    assert provado.capacidade == Capacidade(128) and provado.cor == "Branco"
