"""Checagem `valor_liberado_nao_dito` (spec 059, EQ-461): o valor foi liberado e o cliente o pediu,
mas nenhuma resposta do turno traz o R$.

Sem a colagem do codigo, quem esquece o valor deixa o cliente sem ele naquele turno; a Qualidade da
IA mostra a taxa. Pedido de agora ou de antes (sem valor dito desde entao) vale; turno sem resposta
enviada nao acusa (na duvida, nao acusa).
"""

from __future__ import annotations

from app.domain.qualidade.modelos import Metrica

from .test_checagens import avaliar, conversa, ferr, so, turno

PRECO = ferr(
    "consultar_preco",
    {"modelo": "iPhone 15"},
    {"status": "preco", "preco_pix": "R$ 4.299,00", "cartao": {"valor_parcela": "R$ 280,00"}},
)
A_PARTIR_DE = ferr(
    "consultar_preco",
    {"modelo": "iPhone 15"},
    {
        "status": "a_partir_de",
        "a_partir_de": {"preco_pix": "R$ 4.199,00", "capacidade": "128GB"},
        "faltam": ["capacidade"],
    },
)
# resultado gravado antes da spec 065 (so o `texto_pronto` trazia o valor no "a partir de")
A_PARTIR_DE_ANTIGO = ferr(
    "consultar_preco",
    {"modelo": "iPhone 15"},
    {
        "status": "a_partir_de",
        "texto_pronto": "O iPhone 15 sai a partir de *R$ 4.199,00* no Pix (128GB).",
    },
)


def test_acusa_quando_o_cliente_pediu_e_a_resposta_nao_traz_o_valor():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                ferramentas=(PRECO,),
                respostas=("Boa escolha! Voce vai dar um usado na troca?",),
            )
        )
    )
    achadas = so(r, "valor_liberado_nao_dito")
    assert len(achadas) == 1
    assert achadas[0].metrica is Metrica.REGRAS and achadas[0].turno_indice == 0


def test_funciona_sem_texto_pronto_pelo_preco_pix_do_resultado():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                ferramentas=(PRECO,),
                respostas=("Boa escolha! Voce vai dar um usado na troca?",),
            )
        )
    )
    assert "texto_pronto" not in PRECO.saida
    assert len(so(r, "valor_liberado_nao_dito")) == 1


def test_resultado_antigo_com_texto_pronto_ainda_conta():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("qual o valor do 15?",),
                ferramentas=(A_PARTIR_DE_ANTIGO,),
                respostas=("Qual a capacidade que voce quer?",),
            )
        )
    )
    assert len(so(r, "valor_liberado_nao_dito")) == 1


def test_a_partir_de_tambem_conta():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("qual o valor do 15?",),
                ferramentas=(A_PARTIR_DE,),
                respostas=("Qual a capacidade que voce quer?",),
            )
        )
    )
    assert len(so(r, "valor_liberado_nao_dito")) == 1


def test_nao_acusa_com_o_valor_na_resposta():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                ferramentas=(PRECO,),
                respostas=("Sai por R$ 4.299,00 no Pix. Vai dar um usado?",),
            )
        )
    )
    assert so(r, "valor_liberado_nao_dito") == []


def test_nao_acusa_se_o_cliente_nao_pediu_o_preco():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("oi, tenho interesse no iPhone 15",),
                ferramentas=(PRECO,),
                respostas=("Boa escolha! Qual a capacidade?",),
            )
        )
    )
    assert so(r, "valor_liberado_nao_dito") == []


def test_pedido_de_um_turno_anterior_sem_valor_dito_desde_entao_acusa():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                respostas=("Para quando voce pensa em comprar?",),
            ),
            turno(
                1,
                entradas=("semana que vem",),
                ferramentas=(PRECO,),
                respostas=("Anotei. Voce vai dar um usado na troca?",),
            ),
        )
    )
    achadas = so(r, "valor_liberado_nao_dito")
    assert [v.turno_indice for v in achadas] == [1]


def test_pedido_antigo_ja_atendido_nao_conta():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                ferramentas=(PRECO,),
                respostas=("Sai por R$ 4.299,00 no Pix.",),
            ),
            turno(
                1,
                entradas=("e a cor azul?",),
                ferramentas=(PRECO,),
                respostas=("Temos azul. Quer fechar?",),
            ),
        )
    )
    assert so(r, "valor_liberado_nao_dito") == []


def test_nao_acusa_sem_texto_pronto_com_valor():
    sem_valor = ferr(
        "consultar_preco",
        {"modelo": "iPhone 15"},
        {"status": "preco", "texto_pronto": "Qual a capacidade?"},
    )
    bloqueado = ferr("consultar_preco", {}, {"status": "bloqueado"})
    for f in (sem_valor, bloqueado):
        r = avaliar(
            conversa(
                turno(0, entradas=("quanto custa?",), ferramentas=(f,), respostas=("Qual cor?",))
            )
        )
        assert so(r, "valor_liberado_nao_dito") == []


def test_ferramenta_com_erro_ou_turno_sem_resposta_nao_acusa():
    com_erro = ferr(
        "consultar_preco", {}, {"status": "preco", "preco_pix": "R$ 4.299,00"}, erro=True
    )
    r = avaliar(
        conversa(
            turno(0, entradas=("quanto custa?",), ferramentas=(com_erro,), respostas=("Ops",)),
            turno(1, entradas=("e ai?",), ferramentas=(PRECO,), respostas=()),
        )
    )
    assert so(r, "valor_liberado_nao_dito") == []


def test_turno_de_contexto_nao_e_avaliado():
    r = avaliar(
        conversa(
            turno(
                0,
                entradas=("quanto ta o iPhone 15?",),
                ferramentas=(PRECO,),
                respostas=("Boa escolha!",),
                do_dia=False,
            )
        )
    )
    assert so(r, "valor_liberado_nao_dito") == []
