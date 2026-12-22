"""Memoria da pessoa (spec 075, EQ-575): prova pelo trecho, assunto sensivel, limites e linhas."""

from __future__ import annotations

from dataclasses import FrozenInstanceError

import pytest

from app.domain.dinheiro import Dinheiro
from app.domain.memoria import (
    MAX_FATOS,
    MAX_TEXTO,
    POR_TIPO,
    FatoCliente,
    TipoFato,
    anotar_fato,
    assunto_sensivel,
    linhas_sobre_o_cliente,
    trecho_na_fala,
)


def _fato(tipo: TipoFato, texto: str) -> FatoCliente:
    return FatoCliente(tipo=tipo, texto=texto)


def _anotar(*novos: FatoCliente) -> tuple[FatoCliente, ...]:
    fatos: tuple[FatoCliente, ...] = ()
    for novo in novos:
        fatos = anotar_fato(fatos, novo)
    return fatos


def test_contrato_dos_tipos_e_limites() -> None:
    assert [t.value for t in TipoFato] == ["para_quem", "motivo", "ocasiao", "preferencia"]
    assert (MAX_FATOS, MAX_TEXTO) == (8, 120)
    assert POR_TIPO == {
        TipoFato.PARA_QUEM: 1,
        TipoFato.OCASIAO: 1,
        TipoFato.MOTIVO: 3,
        TipoFato.PREFERENCIA: 3,
    }
    with pytest.raises(FrozenInstanceError):
        _fato(TipoFato.MOTIVO, "trava").texto = "outro"  # type: ignore[misc]


# --- trecho_na_fala ------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("trecho", "fala"),
    [
        ("pra minha filha", "Quero um iPhone PRA minha filha!"),
        ("aniversario dela sabado", "é pro Aniversário dela, sábado"),
        ("o  meu atual\ntrava muito", "o meu atual... trava muito"),
        ("Filha.", "é pra minha filha"),
        ("sua", "é pra sua irma"),
    ],
)
def test_trecho_na_fala_ignora_acento_caixa_espaco_e_pontuacao(trecho: str, fala: str) -> None:
    assert trecho_na_fala(trecho, fala) is True


@pytest.mark.parametrize(
    ("trecho", "fala"),
    [
        ("presente para a filha", "quero um iphone"),
        ("minha filha", "é pra minha mãe"),
        ("pr", "é pra minha filha"),
        ("", "é pra minha filha"),
        ("!!!", "é pra minha filha!!!"),
        ("256", "quero o de 256"),
        ("pra minha filha", ""),
    ],
)
def test_trecho_na_fala_recusa_o_que_nao_esta_ou_e_curto(trecho: str, fala: str) -> None:
    assert trecho_na_fala(trecho, fala) is False


# --- assunto_sensivel ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "texto",
    [
        # saude
        "minha mãe está internada",
        "meu pai está no hospital",
        "ela tá muito doente",
        "é pra lembrar do remédio",
        "vou fazer uma cirurgia",
        "ela tem câncer",
        "meu filho é autista",
        "por causa de um problema de saúde",
        "tô com depressão",
        # dinheiro pessoal
        "tô desempregado",
        "perdi o emprego",
        "fui demitida",
        "cheio de dívida",
        "tô endividado",
        "meu nome está sujo",
        "tô com o nome no Serasa",
        "a empresa faliu",
        "tô sem dinheiro",
        # furos achados no doc-sync da spec 075
        "meu marido perdeu o emprego",
        "minha filha tem asma",
        "minha mãe está acamada",
        "ela tá em tratamento",
        # crise na familia
        "me separei",
        "estou separada",
        "saindo de um divórcio",
        "estou de luto",
        "meu pai morreu",
        "minha avó faleceu",
        "perdi minha mãe",
        "o celular era do meu pai que morreu",
        # religiao e politica
        "é pra filmar na igreja",
        "sou evangélico",
        "o pastor pediu",
        "é pra campanha do vereador",
        "coisa de política",
        "antes das eleições",
        # documentos
        "meu CPF é 000",
        "segue o RG",
        "perdi meus documentos",
    ],
)
def test_assunto_sensivel_barra(texto: str) -> None:
    assert assunto_sensivel(texto) is True


@pytest.mark.parametrize(
    "texto",
    [
        "o celular morreu",
        "o celular da minha mãe morreu",
        "meu iphone faleceu ontem",
        "a bateria morreu de vez",
        "minha filha tá morrendo de vontade",
        "perdi meu celular",
        "minha mãe quer foto boa",
        "é presente pra minha filha",
        "o meu atual trava muito",
        "a bateria não dura",
        "quebrou a tela",
        "o vidro tá partido",
        "a saúde da bateria tá ruim",
        "bateria com saúde 80",
        "a memória interna lotou",
        "a internet não pega direito",
        "quero dividir no cartão",
        "separei 3 mil pra isso",
        "não quero gastar mais de 3 mil",
        "recebo dia 5",
        "é presente de Natal",
        "não gosto de celular grande",
        "qual a política de troca?",
        "",
    ],
)
def test_assunto_sensivel_nao_barra_conversa_de_loja(texto: str) -> None:
    assert assunto_sensivel(texto) is False


# --- anotar_fato ---------------------------------------------------------------------------


@pytest.mark.parametrize("tipo", [TipoFato.PARA_QUEM, TipoFato.OCASIAO])
def test_anotar_fato_correcao_substitui_o_do_tipo(tipo: TipoFato) -> None:
    fatos = _anotar(
        _fato(tipo, "pra minha filha"),
        _fato(TipoFato.MOTIVO, "trava muito"),
        _fato(tipo, "pra mim"),
    )
    assert fatos == (_fato(TipoFato.MOTIVO, "trava muito"), _fato(tipo, "pra mim"))


@pytest.mark.parametrize("tipo", [TipoFato.MOTIVO, TipoFato.PREFERENCIA])
def test_anotar_fato_acumula_ate_tres_por_tipo(tipo: TipoFato) -> None:
    fatos = _anotar(
        _fato(TipoFato.PARA_QUEM, "pra mim"),
        *(_fato(tipo, f"fato {n}") for n in range(1, 5)),
    )
    assert [f.texto for f in fatos] == ["pra mim", "fato 2", "fato 3", "fato 4"]


def test_anotar_fato_repetido_nao_duplica() -> None:
    fatos = _anotar(
        _fato(TipoFato.MOTIVO, "a bateria não dura"),
        _fato(TipoFato.MOTIVO, "trava muito"),
        _fato(TipoFato.MOTIVO, "  A BATERIA nao   dura! "),
    )
    assert [f.texto for f in fatos] == ["a bateria não dura", "trava muito"]


def test_anotar_fato_mesmo_texto_em_outro_tipo_entra() -> None:
    fatos = _anotar(_fato(TipoFato.MOTIVO, "azul"), _fato(TipoFato.PREFERENCIA, "azul"))
    assert len(fatos) == 2


def test_anotar_fato_total_ate_oito_sai_o_mais_antigo() -> None:
    antigos = tuple(_fato(TipoFato.MOTIVO, f"antigo {n}") for n in range(MAX_FATOS))
    fatos = anotar_fato(antigos, _fato(TipoFato.PARA_QUEM, "pra mim"))
    assert len(fatos) == MAX_FATOS
    assert fatos[0].texto == "antigo 1"
    assert fatos[-1].texto == "pra mim"


def test_anotar_fato_corta_o_texto_e_normaliza_o_espaco() -> None:
    (longo,) = _anotar(_fato(TipoFato.MOTIVO, "a" * 200))
    assert longo.texto == "a" * MAX_TEXTO
    (espacado,) = _anotar(_fato(TipoFato.OCASIAO, "  é  pro\n Natal  "))
    assert espacado.texto == "é pro Natal"


def test_anotar_fato_texto_longo_repetido_nao_duplica() -> None:
    fatos = _anotar(_fato(TipoFato.MOTIVO, "a" * 200), _fato(TipoFato.MOTIVO, "a" * 200))
    assert len(fatos) == 1


def test_anotar_fato_vazio_nao_entra() -> None:
    assert _anotar(_fato(TipoFato.MOTIVO, "   ")) == ()


# --- linhas_sobre_o_cliente ----------------------------------------------------------------


def test_linhas_sobre_o_cliente_na_ordem_dos_tipos() -> None:
    fatos = (
        _fato(TipoFato.PREFERENCIA, "não gosto de celular grande"),
        _fato(TipoFato.OCASIAO, "aniversário dela sábado"),
        _fato(TipoFato.MOTIVO, "o meu atual trava muito"),
        _fato(TipoFato.PARA_QUEM, "minha filha"),
        _fato(TipoFato.MOTIVO, "a bateria não dura"),
    )
    assert linhas_sobre_o_cliente(fatos, "fotos", Dinheiro.de(4000)) == [
        "- Para quem: minha filha",
        "- Motivo: o meu atual trava muito",
        "- Motivo: a bateria não dura",
        "- Ocasião: aniversário dela sábado",
        "- Preferência: não gosto de celular grande",
        "- Uso: fotos",
        "- Orçamento: até R$ 4.000,00",
    ]


def test_linhas_sobre_o_cliente_so_com_uso_ou_orcamento() -> None:
    assert linhas_sobre_o_cliente((), "trabalho", None) == ["- Uso: trabalho"]
    assert linhas_sobre_o_cliente((), None, Dinheiro.de("2500,50")) == [
        "- Orçamento: até R$ 2.500,50"
    ]


@pytest.mark.parametrize("uso", [None, "", "  "])
def test_linhas_sobre_o_cliente_sem_nada_e_vazio(uso: str | None) -> None:
    assert linhas_sobre_o_cliente((), uso, None) == []
