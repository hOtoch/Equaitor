"""Prompt reescrito com o metodo de vendas da Power (#110), nas nossas palavras. Sem API paga."""

from __future__ import annotations

import re
from dataclasses import replace
from datetime import date

from app.application.agente.prompt import carregar_prefixo, montar_sistema
from app.application.config.modelos import PerfilLoja
from app.domain.ficha import Ficha
from tests.unit.agente.test_prompt import (
    config_demo,
    estado,
    ficha_intermediaria,
    perfil_demo,
)

# Tamanho do texto de sistema (prefixo + bloco da loja demo) antes do M13, no commit 5263caa,
# medido em caracteres e palavras. O teto da issue e 120% disso.
BASE_CARACTERES = 10653 + 339
BASE_PALAVRAS = 1721 + 52
TETO = 1.2
# M21 (#224): "Quando chamar o vendedor" ganhou os motivos fechados e o que fazer em vez de
# transferir (brinde, acessorio, marca, dado nao cadastrado, palavrao, so vender o usado). O
# acrescimo e fixo, para o teto de 120% continuar valendo para o resto do prompt.
EXTRA_M21_CARACTERES = 1100
EXTRA_M21_PALAVRAS = 200
# M22 (#240, spec 010): a estimativa da troca antes da ficha, o parcelamento pedido, a bandeira
# que nunca se pergunta e a pergunta ignorada que nao se repete.
EXTRA_M22_CARACTERES = 800
EXTRA_M22_PALAVRAS = 130
# M23 (#253, spec 011): juros, debito, pagamento dividido (`consultar_preco`) e moeda, e a regra
# de responder com o que o bloco da loja traz (nota fiscal, garantia, outras informacoes).
EXTRA_M23_CARACTERES = 800
EXTRA_M23_PALAVRAS = 120
# M27 (#299, spec 015): valor da troca so no fim (maximo sem avarias se pedir, sem repetir), foto
# da cor pedida, "sem juros ate", preco com a troca e o aviso do desconto da oportunidade unica.
EXTRA_M27_CARACTERES = 1200
EXTRA_M27_PALAVRAS = 190
# M28 (#307, spec 016): toda mensagem termina com a pergunta do proximo item que falta (com as 4
# excecoes) e a bateria pergunta antes de dizer onde conferir.
EXTRA_M28_CARACTERES = 250
EXTRA_M28_PALAVRAS = 40
# M29 (spec 017): elogio, apresentacao, lista e aviso de bateria saem do codigo e viram a secao
# "Estilo da conversa" do prompt.
EXTRA_M29_CARACTERES = 900
EXTRA_M29_PALAVRAS = 200
# M34 (spec 023): preco travado em capacidade e data (sem faixa), dois precos, lista de cores
# pronta e a oferta da cor mais barata na negociacao.
EXTRA_M34_CARACTERES = 600
EXTRA_M34_PALAVRAS = 100
# M35 (spec 024): desconto na hora com o preco mostrado, concorrente (`comparar_concorrente`),
# ameaca de ir embora, marca sem estoque (`sem_marca`), "mais em conta" so a pedido e a parcela de
# cada valor (com e sem troca).
EXTRA_M35_CARACTERES = 1000
EXTRA_M35_PALAVRAS = 170
# Spec 026: a primeira frase reage ao cliente, o elogio so na confirmacao do item e, com preco
# pedido e nao passado, o valor vem antes da pergunta da troca.
EXTRA_M36_CARACTERES = 250
EXTRA_M36_PALAVRAS = 40
# Spec 028 (T3): desconto em frase curta sem a ficha, cor alternativa so mais barata, valores na
# mesma base, contraproposta com valor e a regra do nome do cliente.
EXTRA_M38_NEGOCIACAO_CARACTERES = 500
EXTRA_M38_NEGOCIACAO_PALAVRAS = 90
# Spec 037: etapas do aparelho uma por mensagem (capacidade, condicao, cor, data), opcao mais cara
# assumida em meia frase, troca depois do preco, bateria so depois da escolha, sem "ultimas
# unidades" e uma pergunta so por mensagem.
EXTRA_M37_CARACTERES = 850
EXTRA_M37_PALAVRAS = 160
# Spec 050 (EQ-356): perguntar da bateria do seminovo nao escolhe o seminovo (sem `condicao`) e a
# bateria vem por cor no `texto_pronto`.
EXTRA_050_BATERIA_CARACTERES = 150
EXTRA_050_BATERIA_PALAVRAS = 30
# Spec 053 (EQ-406): a linha "Horarios:" do bloco da loja sai em frase legivel (dias fechados e
# observacao incluidos) em vez de `seg: 09:00-18:00`.
EXTRA_053_HORARIO_CARACTERES = 100
EXTRA_053_HORARIO_PALAVRAS = 20
# Spec 063 (EQ-488): 5 conversas modelo no fim do prefixo (cada fala da IA com a ferramenta e o
# objetivo do turno), mais "lacrado" na fala da IA e duas opcoes numa frase.
EXTRA_063_EXEMPLOS_CARACTERES = 6300
EXTRA_063_EXEMPLOS_PALAVRAS = 1050
# Spec 065 (EQ-506): o preco, o estoque, a recomendacao e a estimativa da troca saem so com dados e
# a IA escreve a frase: valor exato, Pix e parcelamento obrigatorios, os campos novos de cada
# ferramenta. Saem as instrucoes de copiar o `texto_pronto` e a pre-analise.
EXTRA_065_PRODUTO_CARACTERES = 350
EXTRA_065_PRODUTO_PALAVRAS = 85
# Spec 066 (EQ-516): a pergunta do cliente vem primeiro (a do objetivo e opcional quando o objetivo
# disser), o "tanto faz" assume a opcao mais em conta que atende o uso e a capacidade sai do uso.
EXTRA_066_INTENCAO_CARACTERES = 700
EXTRA_066_INTENCAO_PALAVRAS = 120
# Spec 066, rodada de correcao C1 (EQ-516): sem limite de frases, a pergunta nasce da resposta com o
# motivo, nao repetir o cliente nem narrar, loja fechada no dia pedido vira o proximo dia aberto, e
# as conversas modelo mostram o gancho e a loja fechada.
EXTRA_066_GANCHO_CARACTERES = 1150
EXTRA_066_GANCHO_PALAVRAS = 210
# Spec 067 (EQ-523): o "Escute" explica as alternativas do objetivo (escolher o assunto que encaixa
# no que o cliente disse, uma pergunta so, nada fora do objetivo) e uma conversa modelo mostra a IA
# escolhendo a alternativa.
EXTRA_067_ALTERNATIVAS_CARACTERES = 600
EXTRA_067_ALTERNATIVAS_PALAVRAS = 100
# Spec 075 (EQ-576): a linha da memoria da pessoa (anotar com `anotar_contexto` e usar o "Sobre o
# cliente" do estado sem repetir a fala).
EXTRA_075_MEMORIA_CARACTERES = 250
EXTRA_075_MEMORIA_PALAVRAS = 40


def ficha_com_so_a_bateria_faltando() -> Ficha:
    """So a bateria falta entre o que se pergunta agora: a data (que vem antes da troca, spec
    037) ja foi dada."""
    return (
        ficha_intermediaria()
        .com(data_prevista_compra=date(2026, 12, 20))
        .com_usado(carcaca_marcada=True)
    )


def _sistema_demo() -> list[str]:
    return montar_sistema(perfil_demo(), config_demo())


# --- orcamento de tokens ------------------------------------------------------------------


def test_texto_de_sistema_cabe_em_120_por_cento_do_anterior_ao_m13() -> None:
    prefixo, bloco = _sistema_demo()
    teto = (
        BASE_CARACTERES * TETO
        + EXTRA_M21_CARACTERES
        + EXTRA_M22_CARACTERES
        + EXTRA_M23_CARACTERES
        + EXTRA_M27_CARACTERES
        + EXTRA_M28_CARACTERES
        + EXTRA_M29_CARACTERES
        + EXTRA_M34_CARACTERES
        + EXTRA_M35_CARACTERES
        + EXTRA_M36_CARACTERES
        + EXTRA_M38_NEGOCIACAO_CARACTERES
        + EXTRA_M37_CARACTERES
        + EXTRA_050_BATERIA_CARACTERES
        + EXTRA_053_HORARIO_CARACTERES
        + EXTRA_063_EXEMPLOS_CARACTERES
        + EXTRA_065_PRODUTO_CARACTERES
        + EXTRA_066_INTENCAO_CARACTERES
        + EXTRA_066_GANCHO_CARACTERES
        + EXTRA_067_ALTERNATIVAS_CARACTERES
        + EXTRA_075_MEMORIA_CARACTERES
    )
    assert len(prefixo) + len(bloco) <= teto, (
        f"sistema com {len(prefixo) + len(bloco)} caracteres; teto {teto:.0f}"
    )


def test_palavras_do_sistema_cabem_em_120_por_cento_do_anterior_ao_m13() -> None:
    # sem contador de tokens offline nos testes: palavras sao a aproximacao (tokens ~ 1,3 x)
    prefixo, bloco = _sistema_demo()
    palavras = len(prefixo.split()) + len(bloco.split())
    teto = (
        BASE_PALAVRAS * TETO
        + EXTRA_M21_PALAVRAS
        + EXTRA_M22_PALAVRAS
        + EXTRA_M23_PALAVRAS
        + EXTRA_M27_PALAVRAS
        + EXTRA_M28_PALAVRAS
        + EXTRA_M29_PALAVRAS
        + EXTRA_M34_PALAVRAS
        + EXTRA_M35_PALAVRAS
        + EXTRA_M36_PALAVRAS
        + EXTRA_M38_NEGOCIACAO_PALAVRAS
        + EXTRA_M37_PALAVRAS
        + EXTRA_050_BATERIA_PALAVRAS
        + EXTRA_053_HORARIO_PALAVRAS
        + EXTRA_063_EXEMPLOS_PALAVRAS
        + EXTRA_065_PRODUTO_PALAVRAS
        + EXTRA_066_INTENCAO_PALAVRAS
        + EXTRA_066_GANCHO_PALAVRAS
        + EXTRA_067_ALTERNATIVAS_PALAVRAS
        + EXTRA_075_MEMORIA_PALAVRAS
    )
    assert palavras <= teto, f"{palavras} palavras; teto {teto:.0f}"


def test_prefixo_continua_estavel_entre_chamadas_e_lojas() -> None:
    outra = replace(perfil_demo(), nome_exibicao="Outra", nome_atendente="Lia")
    assert montar_sistema(perfil_demo(), None)[0] == montar_sistema(outra, config_demo())[0]
    assert carregar_prefixo() == _sistema_demo()[0]


# --- os 7 passos ---------------------------------------------------------------------------


def test_os_sete_passos_aparecem_em_ordem() -> None:
    prefixo = carregar_prefixo()
    titulos = [
        "1. Abordagem",
        "2. Apresentação",
        "3. Entender",
        "4. Desejo e escassez",
        "5. Compromisso, preço e condições",
        "6. Fechamento",
        "7. Próximo cliente",
    ]
    posicoes = [prefixo.index(t) for t in titulos]
    assert posicoes == sorted(posicoes)


def test_rapport_escuta_ativa_e_pergunta_no_fim() -> None:
    prefixo = carregar_prefixo()
    assert "Crie vínculo" in prefixo
    assert "responda primeiro o que ele perguntou ou comentou" in prefixo
    assert "siga o OBJETIVO DO TURNO" in prefixo
    assert "No máximo UMA pergunta em toda a mensagem, a do objetivo" in prefixo
    assert "nome" in prefixo
    assert "`registrar_cliente(" in prefixo


def test_honestidade_sobre_ser_assistente_virtual() -> None:
    prefixo = carregar_prefixo()
    assert "assistente virtual" in prefixo


def test_tom_da_loja_e_o_limite_e_o_registro_do_cliente_tem_prioridade() -> None:
    prefixo = carregar_prefixo()
    assert "tom de voz da loja é o limite" in prefixo
    assert "têm prioridade" in prefixo


def test_necessidade_foto_e_aprovacao_da_escolha() -> None:
    prefixo = carregar_prefixo()
    assert "como pode ajudar" in prefixo
    assert "`enviar_foto(sku)`" in prefixo
    assert "elogio curto e verdadeiro" in prefixo
    assert "`recomendar_aparelho(" in prefixo
    assert "`sem_preferencia`" in prefixo


def test_estoque_ate_3_opcoes_e_outras_nao_tem() -> None:
    prefixo = carregar_prefixo()
    assert "no máximo 3 opções" in prefixo
    assert "`outras_opcoes`" in prefixo and "`outras`" not in prefixo
    assert "`nao_tem`" in prefixo and "equivalente" in prefixo
    # a orientacao antiga de listar todas as capacidades nao existe mais
    assert "TODAS" not in prefixo


def test_compromisso_antes_do_valor_e_preco_no_formato_do_metodo() -> None:
    prefixo = carregar_prefixo()
    passo5 = prefixo.split("5. Compromisso, preço e condições")[1].split("6. Fechamento")[0]
    assert "para quando é a compra" in passo5
    assert "compromisso antes do valor" in passo5
    assert "`consultar_preco(" in passo5 and "devolve só dados" in passo5
    assert "não segure" in passo5
    assert "garantia da loja" in passo5
    assert "referência" in passo5 and "recontato" in passo5
    assert "`sugerir_upgrade()`" in passo5 and "uma única vez" in passo5


def test_fechamento_agenda_e_cliente_que_nao_agenda_vira_retorno_ou_indicacao() -> None:
    prefixo = carregar_prefixo()
    passo6 = prefixo.split("6. Fechamento")[1].split("7. Próximo cliente")[0]
    assert "ainda nesta semana" in passo6
    assert "`agendar_retirada(" in passo6
    assert "`registrar_retorno(" in passo6
    assert "`registrar_indicacao(" in passo6
    assert "quem decide" in passo6


# --- estilo: exemplos por registro, emoji, negrito, cartao --------------------------------


def test_prompt_nao_manda_a_ia_se_apresentar_nem_traz_exemplos_de_abertura() -> None:
    """Spec 056 (EQ-442): a abertura e do codigo (`turno/abertura`). Caso real de 2026-12-17: a IA,
    no 2o turno, ainda se reapresentava ("Sou a Bia, consultora de vendas...") porque o prompt
    mandava "na primeira resposta se apresente"."""
    prefixo = carregar_prefixo()
    minusculo = prefixo.lower()
    assert "exemplos de abertura" not in minusculo
    assert "na primeira resposta" not in minusculo
    assert "se apresente (" not in minusculo
    assert "diga quem você é" not in minusculo
    assert "<atendente>" not in prefixo
    assert "nome e o papel de especialista" not in prefixo
    assert "você nunca se apresenta" in prefixo
    assert "A abertura já saiu pelo sistema" in prefixo


def test_emoji_espelha_o_cliente_e_nao_ha_regra_por_genero() -> None:
    prefixo = carregar_prefixo()
    assert "mais solto se o cliente usa emoji, nenhum se ele é formal" in prefixo
    assert "Nunca deduza nada pelo nome" in prefixo
    minusculo = prefixo.lower()
    for palavra in ("mulher", "homem", "feminin", "masculin", "gênero", "genero", "emocional"):
        assert palavra not in minusculo, palavra


def test_negrito_do_whatsapp_com_no_maximo_um_destaque() -> None:
    prefixo = carregar_prefixo()
    assert "`*assim*`" in prefixo
    assert "no máximo um destaque por mensagem" in prefixo


def test_linha_inviolavel_de_cartao() -> None:
    prefixo = carregar_prefixo()
    assert "Nunca peça nem aceite número de cartão, CVV ou senha" in prefixo


def test_prefixo_cita_as_ferramentas_novas_do_m13() -> None:
    prefixo = carregar_prefixo()
    for nome in (
        "registrar_cliente",
        "consultar_preco",
        "recomendar_aparelho",
        "sugerir_upgrade",
        "enviar_foto",
        "agendar_retirada",
        "registrar_retorno",
        "registrar_indicacao",
        "sem_preferencia",
    ):
        assert nome in prefixo, nome


def test_prefixo_nao_copia_exemplos_nem_nomes_do_material_de_referencia() -> None:
    # revisao final contra o PDF e do orquestrador; aqui so as marcas mais obvias
    prefixo = carregar_prefixo().lower()
    for trecho in ("fulano", "biel", "pessoas compram de pessoas", "natural titânio"):
        assert trecho not in prefixo, trecho
    assert not re.search(r"R\$\s*\d", prefixo)


# --- persona no bloco da loja --------------------------------------------------------------


def _linha_atendente(perfil: PerfilLoja) -> str:
    bloco = montar_sistema(perfil, None)[1]
    return next(x for x in bloco.splitlines() if x.startswith("Atendente"))


def test_persona_com_nome_e_papel() -> None:
    perfil = replace(
        perfil_demo(), nome_atendente="Lucas", papel_atendente="especialista em iPhone"
    )
    assert _linha_atendente(perfil) == (
        "Atendente (quem você é): Lucas, especialista em iPhone da Loja Demo Celulares"
    )


def test_persona_so_com_nome_vira_da_equipe_da_loja() -> None:
    perfil = replace(perfil_demo(), nome_atendente="Lucas")
    assert _linha_atendente(perfil).endswith("Lucas, da equipe da Loja Demo Celulares")


def test_persona_vazia_diz_da_equipe_da_loja_e_proibe_inventar_nome() -> None:
    linha = _linha_atendente(perfil_demo())
    assert "da equipe da Loja Demo Celulares" in linha
    assert "sem nome próprio" in linha


def test_persona_so_com_papel_nao_inventa_nome() -> None:
    perfil = replace(perfil_demo(), papel_atendente="gerente")
    linha = _linha_atendente(perfil)
    assert "gerente da Loja Demo Celulares" in linha and "sem nome próprio" in linha


def test_papel_que_ja_cita_a_loja_nao_repete_o_nome_dela() -> None:
    perfil = replace(
        perfil_demo(), nome_atendente="Ana", papel_atendente="gerente da Loja Demo Celulares"
    )
    assert _linha_atendente(perfil).count("Loja Demo Celulares") == 1


def test_garantia_da_loja_entra_no_bloco_so_quando_cadastrada() -> None:
    assert "Garantia" not in montar_sistema(perfil_demo(), None)[1]
    perfil = replace(perfil_demo(), garantia="90 dias no seminovo")
    assert "Garantia da loja: 90 dias no seminovo" in montar_sistema(perfil, None)[1]


# --- definicoes das ferramentas ------------------------------------------------------------


def _descricao(nome: str) -> str:
    from app.application.agente.ferramentas import CatalogoFerramentas

    return next(d.descricao for d in CatalogoFerramentas().definicoes() if d.nome == nome)


def test_descricao_de_consultar_estoque_nao_manda_apresentar_todas() -> None:
    descricao = _descricao("consultar_estoque")
    assert "apresente todas" not in descricao.lower()
    assert "TODAS" not in descricao
    assert "até 3 opções" in descricao and "outras" in descricao
    assert "nunca ofereça só uma opção" not in descricao.lower()


def test_bateria_pergunta_antes_da_dica() -> None:
    """Caso de 2026-12-07 (spec 016): a pergunta da bateria vem antes da dica de onde conferir."""
    msg = estado(ficha_com_so_a_bateria_faltando())
    assert "PRÓXIMA PERGUNTA" not in msg
    linha = next(x for x in msg.splitlines() if x.startswith("Pergunta (modelo"))
    assert "saúde da bateria" in linha
    assert "Ajustes > Bateria > Saúde da Bateria" in linha
    assert linha.index("saúde da bateria") < linha.index("Ajustes > Bateria")
    assert "registrar_leitura_imagem" in carregar_prefixo()  # o print vai pela ferramenta


def test_a_conducao_e_do_objetivo_do_turno() -> None:
    """Spec 052: sai "toda mensagem termina com UMA pergunta"; o objetivo diz se pergunta."""
    prefixo = carregar_prefixo()
    assert "toda mensagem termina com UMA pergunta" not in prefixo
    assert "o próximo item que falta para fechar o acordo" not in prefixo
    linha = next(x for x in prefixo.splitlines() if "OBJETIVO DO TURNO" in x and "Escute" in x)
    assert "nesta resposta não se pergunta nada" in linha
    assert "proxima_pergunta" not in prefixo


def test_estilo_fica_com_a_ia() -> None:
    """Spec 017: elogio, apresentacao, lista e aviso de bateria saem do codigo e vao para o prompt
    (caso de 2026-12-08: "Boa escolha!" colado ate em noticia ruim, lista colada no topo)."""
    prefixo = carregar_prefixo()
    estilo = prefixo.split("# Estilo da conversa")[1].split("# Passos do atendimento")[0]
    # elogio: uma vez por aparelho, variado, verdadeiro, cor so se pedida, nunca em noticia ruim
    assert "uma vez por aparelho" in estilo
    assert "palavras variadas" in estilo
    assert "algo verdadeiro" in estilo
    assert "só se for a que o cliente pediu" in estilo
    assert "nunca em mensagem com notícia ruim" in estilo
    assert "mesma fórmula de abertura" in estilo
    # apresentacao: e do sistema (abertura fixa, spec 056)
    assert "você nunca se apresenta" in estilo
    # explicacao -> lista (rotulo, uma por linha, "• ") -> pergunta
    assert "primeiro a explicação" in estilo
    assert "`rotulo`" in estilo and '"• "' in estilo
    assert "por fim a pergunta" in estilo
    # bateria sem dado so quando a ferramenta mandar avisar; cor como a ferramenta devolve
    assert "só se a ferramenta mandar avisar" in estilo
    assert "do jeito que a ferramenta devolve" in estilo  # spec 037: e sempre o mesmo nome
    # o codigo nao cola mais: nao ha instrucao para "o sistema acrescenta" elogio ou apresentacao
    assert "o sistema acrescenta" not in prefixo
    # #326: o sistema ainda cola preco, pergunta e frase de retorno no fallback; o prompt nao
    # promete "nada"
    assert "não cola nada" not in estilo
    assert "não cola elogio, apresentação nem lista" in estilo


def test_negociacao_desconto_curto_cor_mais_barata_mesma_base_e_contraproposta() -> None:
    """Spec 028 (T3), caso de 2026-12-11: pedido de desconto sem a ficha, sem cor mais cara e com
    os valores na mesma base; contraproposta com valor vai para `comparar_concorrente`."""
    prefixo = carregar_prefixo()
    assert "sem reenviar a ficha" in prefixo
    assert "Outra cor só se for mais barata" in prefixo
    assert "na mesma base" in prefixo
    assert 'Contraproposta com valor ("faz 3.300?")' in prefixo
    assert "Sem o valor, pergunte quanto está e não chame" in prefixo


def test_nome_do_cliente_vem_do_estado_e_sem_nome_pergunta_uma_vez() -> None:
    prefixo = carregar_prefixo()
    assert "nome que a mensagem de estado trouxer" in prefixo
    assert "só o pergunte quando o objetivo do turno mandar" in prefixo
    assert "pergunte uma vez como pode chamá-lo" not in prefixo


def test_sem_ultimas_unidades() -> None:
    """Spec 037: a IA nunca fala de "ultimas unidades" (passos 4 e 6) e `dois_precos` saiu."""
    prefixo = carregar_prefixo().lower()
    assert "últimas unidades" not in prefixo
    assert "ultimas_unidades" not in prefixo
    assert "dois_precos" not in prefixo


def test_etapas_do_aparelho_uma_por_mensagem_na_ordem_nova() -> None:
    prefixo = carregar_prefixo()
    assert "modelo, capacidade e cor, nessa ordem" not in prefixo
    assert "capacidade, condição, cor e data da compra, nessa ordem" in prefixo
    assert "uma etapa por mensagem" in prefixo
    assert "opção mais em conta que atende o uso" in prefixo  # spec 066: era a mais cara
    assert "diga qual foi na resposta" in prefixo


def test_troca_depois_do_preco() -> None:
    prefixo = carregar_prefixo()
    # o item confirmado pergunta a data, nao a troca (a antiga "trocar ou compra completa")
    assert "trocar o aparelho atual ou compra completa" not in prefixo
    confirmado = prefixo.split("Item confirmado:")[1].split("Troca: siga as pendências")[0]
    assert "a data" in confirmado and "não a troca" in confirmado
    passo5 = prefixo.split("5. Compromisso, preço e condições")[1].split("6. Fechamento")[0]
    preco = passo5.split("Preço do aparelho:")[1].split("Juros, débito")[0]
    # spec 054: o texto pronto traz so os valores; a troca entra depois do valor, pelo objetivo
    assert "depois do valor, a troca" in preco
    assert "pergunta da troca" not in preco


def test_bateria_so_depois_da_escolha_do_seminovo() -> None:
    prefixo = carregar_prefixo()
    assert "`ver_bateria: true`" in prefixo
    assert "com a bateria nos seminovos" not in prefixo


def test_responda_o_que_ele_pediu_e_faca_uma_pergunta() -> None:
    prefixo = carregar_prefixo()
    assert "nada de avisos que ele não pediu" in prefixo


def test_bloqueio_do_preco_envia_a_pergunta_como_veio() -> None:
    """Spec 037: a pergunta do bloqueio ja traz a justificativa; a IA nao a repete. Spec 052: a
    pergunta e a do objetivo do turno (nao mais a `proxima_pergunta` da ferramenta)."""
    prefixo = carregar_prefixo()
    assert "faça só a pergunta do objetivo do turno (ela já diz por que precisa)" in prefixo
    assert "mantenha-a como está no `texto_pronto`" not in prefixo


def test_oferta_antes_da_ficha_sem_o_tamanho_do_desconto() -> None:
    """Spec 077 (caso de 2026-12-22: "quanto fica em 5x?" recebia a ficha e o desconto saía como
    "R$ 50,00"): o prompt manda oferta, aceite e só então a ficha, e as conversas modelo perguntam
    "Vamos prosseguir com essa oferta?"."""
    prefixo = carregar_prefixo()
    regras, exemplos = prefixo.split("# Conversas modelo", 1)
    oferta = regras.split("Oferta e ficha:")[1].split("\n")[0]
    assert "`status: oferta`" in oferta and "Aceito o valor" in oferta
    assert oferta.index("`status: oferta`") < oferta.index("ficha de confirmação")
    assert '"e à vista?" = Pix' in oferta
    assert "nem diga de quanto ele é" in regras
    assert "Vamos prosseguir com essa oferta?" in exemplos
    assert "Fechamos" not in prefixo
