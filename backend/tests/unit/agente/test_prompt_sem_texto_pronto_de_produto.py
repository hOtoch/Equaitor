"""O prompt fixo e as descricoes das ferramentas de produto sem `texto_pronto` (spec 065, EQ-506).

Depois das ondas 1 e 2, `consultar_preco`, `consultar_estoque`, `recomendar_aparelho` e a estimativa
da troca (`registrar_usado`) devolvem so dados, e a IA escreve a frase. O texto que a IA le nao pode
mais mandar "envie o `texto_pronto` como esta": so a negociacao (desconto, concorrente, cor mais
barata, desconto da oportunidade) e a ficha e o fechamento seguem com frase pronta.
"""

from __future__ import annotations

import re

import pytest

from app.application.agente.ferramentas import CatalogoFerramentas
from app.application.agente.prompt import carregar_prefixo

FERRAMENTAS_DE_PRODUTO = (
    "consultar_preco",
    "consultar_estoque",
    "recomendar_aparelho",
    "registrar_usado",
)
# Onde o `texto_pronto` continua valendo no prompt: a negociacao e o desconto da oportunidade.
NEGOCIACAO = (
    "desconto_oportunidade",
    "liberar_desconto",
    "cor_mais_barata_oferecida",
    "concorrente",
)


def _frases(texto: str) -> list[str]:
    return [f for f in re.split(r"(?<=[.;:])\s+|\n", texto) if f.strip()]


def _descricao(nome: str) -> str:
    return next(d.descricao for d in CatalogoFerramentas().definicoes() if d.nome == nome)


def test_nenhuma_instrucao_manda_copiar_texto_pronto_de_produto() -> None:
    prefixo = carregar_prefixo().split("# Conversas modelo", 1)[0]
    # janela de cada `texto_pronto`: a frase com ele e a anterior (o assunto vem antes)
    linhas = prefixo.splitlines()
    for linha in linhas:
        frases = _frases(linha)
        for i, frase in enumerate(frases):
            if "texto_pronto" not in frase:
                continue
            contexto = " ".join(frases[max(0, i - 1) : i + 1])
            assert any(n in contexto for n in NEGOCIACAO), (
                f"o prompt ainda manda usar o texto_pronto fora da negociacao: {frase!r}"
            )


@pytest.mark.parametrize(
    "trecho",
    [
        "`consultar_preco(modelo, capacidade, condicao)` e envie",
        "envie o `texto_pronto` que ela devolver",
        "(envie o `texto_pronto` como está, com a lista inteira)",
        "as cores saem todas, no `texto_pronto`",
        "vem por cor no `texto_pronto`",
        "`estimativa_troca` com `texto_pronto`",
        "mantenha-a como está no `texto_pronto`",
        "se vier `outras`,",
        "o `texto_pronto` da `estimativa_troca`",
        "`frase_sem_juros`",
        "frase_reserva",
    ],
)
def test_trechos_antigos_sairam_do_prompt(trecho: str) -> None:
    assert trecho not in carregar_prefixo()


@pytest.mark.parametrize("nome", FERRAMENTAS_DE_PRODUTO)
def test_descricao_da_ferramenta_de_produto_sem_texto_pronto(nome: str) -> None:
    descricao = _descricao(nome)
    assert "texto_pronto" not in descricao and "texto pronto" not in descricao.lower()
    assert "frase_reserva" not in descricao


@pytest.mark.parametrize("nome", FERRAMENTAS_DE_PRODUTO)
def test_descricao_diz_que_devolve_dados_e_a_ia_escreve(nome: str) -> None:
    descricao = _descricao(nome).lower()
    assert "dados" in descricao
    assert "você escreve" in descricao or "escreva" in descricao


def test_prompt_traz_valor_exato_pix_e_parcelamento_no_preco() -> None:
    prefixo = carregar_prefixo()
    preco = prefixo.split("Preço do aparelho:")[1].split("Juros, débito")[0]
    assert "exatos" in preco and "nunca arredonde" in preco
    assert "à vista no Pix" in preco and "negrito" in preco
    assert "parcelamento" in preco and "valor da parcela" in preco
    assert "sempre" in preco


def test_prompt_traz_duas_opcoes_em_frase_e_tres_ou_mais_em_lista() -> None:
    antes = carregar_prefixo().split("# Conversas modelo", 1)[0]
    inicio = antes.index("Ao apresentar opções")
    regra = antes[inicio : antes.index("\n", inicio)]
    assert "duas opções" in regra and "dentro da frase" in regra
    assert "três ou mais" in regra and "lista" in regra
    assert "texto_pronto" not in regra


def test_prompt_traz_bateria_e_garantia_quando_ajudam() -> None:
    prefixo = carregar_prefixo()
    preco = prefixo.split("Preço do aparelho:")[1].split("Juros, débito")[0]
    assert "bateria" in preco and "garantia" in preco


def test_estoque_no_prompt_usa_os_campos_novos() -> None:
    prefixo = carregar_prefixo()
    assert "`outras_opcoes`" in prefixo
    assert "`nao_tem`" in prefixo
    assert "a loja não tem o modelo" in prefixo


def test_conversa_modelo_4_sem_a_pre_analise() -> None:
    bloco = carregar_prefixo().split("## 4.", 1)[1].split("## 5.", 1)[0]
    assert "valor final confirmado na loja" not in bloco
    assert "pré-análise" not in bloco
    assert "[preço com a troca]" in bloco


def test_prompt_nao_manda_dizer_pre_analise() -> None:
    prefixo = carregar_prefixo()
    assert "pré-análise" not in prefixo
    assert "valor final na loja" not in prefixo


async def test_nota_do_pedido_de_preco_nao_manda_enviar_texto_pronto() -> None:
    """A nota que o gancho `pedidos_preco` poe no turno repetia "envie o `texto_pronto`" e
    contradizia o prompt: ela tambem escreve o preco com os dados."""
    from app.application.agente.turno import pedidos_preco

    assert "texto_pronto" not in pedidos_preco._NOTA
    assert "texto_pronto" not in pedidos_preco._NOTA_SEGUNDO_PEDIDO
