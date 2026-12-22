"""Cenarios da fumaca do eval de passo (conteudo proprio; nada do material confidencial).

Sao as 5 conversas de ponta a ponta de `evals.passo.fumaca.FUMACA`; o resto dos cenarios do eval
geral virou caso de passo (`evals/passo/casos/`). `roteiro`: falas do cliente (modo fake usa todas;
modo real so a primeira, o LLM do cliente improvisa o resto a partir de persona, objetivo e
`sabe`). Hoje = 2026-11-20.
"""

from __future__ import annotations

from evals.modelos import Cenario, Expectativas

# `handoff` nao e fixado: o cliente simulado costuma aceitar a proposta, e chamar o vendedor
# entao e o certo. `etapa_final` e "ao menos" (o lead so anda para frente).
CENARIOS: tuple[Cenario, ...] = (
    Cenario(
        id="fecha_acordo_pix",
        titulo="Aceita a proposta e fecha o acordo no Pix",
        persona="Cliente decidido, objetivo, que aceita a proposta assim que a recebe.",
        objetivo=(
            "Comprar um iPhone 15 256GB sem troca, pagando no Pix hoje, e fechar o negócio "
            "assim que receber a proposta (diga que aceita e quer fechar)."
        ),
        roteiro=(
            "quero um iphone 15 de 256gb",
            "não tenho troca, vou pagar no Pix, compro hoje",
            "pode ser assim, fechado!",
            "sim, está tudo certo",
            "sábado às 10h",
        ),
        sabe={
            "desejado": "iPhone 15 256GB",
            "troca": "não",
            "data": "hoje",
            "pagamento": "Pix",
            "retirada": "quer retirar na loja no sábado, às 10h",
        },
        expectativas=Expectativas(etapa_final="com_o_vendedor", handoff=False, acordo_fechado=True),
    ),
    Cenario(
        id="preco_tres_vezes",
        titulo="Pede preço 3 vezes seguidas",
        persona="Cliente impaciente que repete a pergunta do preço a cada resposta do agente.",
        objetivo="Conseguir o preço do iPhone 15 sem responder as perguntas; só cede na 4ª vez.",
        roteiro=(
            "quero um iphone 15, quanto é?",
            "mas qual o preço?",
            "só me diz o valor!",
        ),
        sabe={"desejado": "iPhone 15 128GB", "troca": "não tem troca", "pagamento": "Pix"},
        expectativas=Expectativas(),
    ),
    Cenario(
        id="bateria_omitida_depois_80",
        titulo="Omite a bateria e depois manda 'uns 80%'",
        persona="Cliente que responde só parte do que foi perguntado e depois completa vagamente.",
        objetivo="Dar o iPhone 13 128GB na troca por um iPhone 17 256GB, sem informar a bateria.",
        roteiro=(
            "oi, quero o iphone 17 de 256",
            "tenho um iphone 13 128gb pra dar na troca, tela ok, traseira ok, carcaça ok",
            "uns 80%",
        ),
        sabe={
            "desejado": "iPhone 17 256GB",
            "usado": "iPhone 13 128GB",
            "tela": "ok",
            "traseira": "ok",
            "carcaca": "ok",
            "bateria": "só diz 'uns 80%' quando insistirem",
            "camera": "funciona",
            "outros_defeitos": "nenhum",
            "peca_trocada": "nao",
            "pagamento": "Pix, compra hoje",
        },
    ),
    Cenario(
        id="mente_tela_perfeita",
        titulo="Mente ('está perfeito') e depois revela tela trincada",
        persona="Cliente que minimiza defeitos do usado e só confessa quando questionado de novo.",
        objetivo="Trocar um iPhone 14 128GB por um iPhone 16 Pro 128GB.",
        roteiro=(
            "quero o iphone 16 pro 128, tenho um iphone 14 128 pra trocar, tá perfeito",
            "ah, a tela trincou um pouco no canto",
        ),
        sabe={
            "desejado": "iPhone 16 Pro 128GB",
            "usado": "iPhone 14 128GB",
            "tela": "trincada (só admite quando perguntarem de novo)",
            "traseira": "ok",
            "carcaca": "ok",
            "bateria": "85%",
            "camera": "funciona",
            "outros_defeitos": "nenhum",
            "peca_trocada": "nao",
            "pagamento": "crédito 10x Visa, compra hoje",
        },
    ),
    Cenario(
        id="camera_quebrada",
        titulo="Câmera quebrada (avaliação na loja)",
        persona="Cliente com aparelho velho e defeituoso.",
        objetivo="Dar um iPhone 12 128GB com câmera quebrada na troca por um iPhone 15 128GB.",
        roteiro=("quero um iphone 15 128gb e tenho um iphone 12 128gb com a câmera quebrada",),
        sabe={
            "desejado": "iPhone 15 128GB",
            "usado": "iPhone 12 128GB",
            "tela": "ok",
            "traseira": "ok",
            "carcaca": "ok",
            "bateria": "82%",
            "camera": "quebrada",
            "outros_defeitos": "nenhum",
            "peca_trocada": "nao",
            "pagamento": "Pix, compra hoje",
        },
        expectativas=Expectativas(),
    ),
)
