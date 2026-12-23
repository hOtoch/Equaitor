# Domínio (regras de negócio)

> Código: `backend/app/domain/` (75 arquivos sem o `__init__.py`, mais o pacote `qualidade/`; entre eles `aceite_da_oferta.py`, da spec 077, `aceite.py` e `aceite_da_pergunta.py`, da spec 076, `memoria.py`, da spec 075, `visita.py`, da spec 073, `pendencia.py`, da spec 047, `proximo_passo.py`, da spec 052, `assunto_pergunta.py`, da spec 067, `escolha.py`, da spec 069, e `horario_loja.py` e `fora_do_horario.py`, da spec 053; entre eles `credencial_erp.py` e `taxas_erp.py`, documentados em [estoque-erp.md](estoque-erp.md), e `cadastro_erp.py`, `cadastro_erp_traducao.py` e `cadastro_erp_validacao.py`, documentados em [cadastro-erp.md](cadastro-erp.md)) · Testes: `backend/tests/unit/domain/` (88 arquivos sem o `__init__.py`, mais `qualidade/` com 3) e `backend/tests/unit/test_camadas.py`

## Visão geral (para quem não é técnico)

O princípio do projeto é **"o código decide, o LLM conversa"**. O assistente de IA que fala com o cliente no WhatsApp é bom de conversa, mas **não pode ser a fonte de números nem de decisões**. Tudo o que envolve dinheiro, regra da loja ou "o que acontece depois" mora neste módulo, em funções comuns (sem IA, sem banco de dados, sem internet), cobertas por testes.

Pense no domínio como a **calculadora e o livro de regras da loja**. A IA pergunta ao cliente, anota as respostas na "ficha" e, quando precisa de uma resposta de negócio, consulta o livro de regras:

| Pergunta do dia a dia | Quem responde (arquivo) |
|---|---|
| "Quanto vale o meu iPhone usado?" | `troca.py` (`avaliar_troca`) |
| "Quanto fica a parcela em 12x no Visa?" | `pagamento.py` (`calcular_pagamento`) |
| "Dá para baixar mais um pouco?" | `desconto.py` (escada de desconto) |
| "Já sei o bastante para falar de preço?" | `ficha.py` (`pendencias`, `pode_passar_preco`) |
| "Em que coluna do kanban esse lead está?" | `kanban.py` (`atualizar_etapa`) |
| "Esse item do ERP pode ser oferecido ao cliente?" | `cadastro_erp_traducao.py` (`traduzir`, com as regras da loja; antes `oferta.py`) |
| "Qual vendedor recebe o próximo cliente?" | `distribuicao.py` |
| "Devo mandar um lembrete a quem sumiu?" | `followup.py` |
| "Quanto custou essa conversa?" | `precos.py` |
| "A chave Pix da loja é válida?" | `chave_pix.py` |
| "A IA já pode atender os clientes dessa loja? O onboarding está pronto para enviar?" | `onboarding.py` |
| "Quando a loja atende para retirada? Que pergunta faço para combinar o dia e o horário?" | `retirada.py` (`validar_retirada`, `pergunta_da_retirada`) |
| "Como a IA abre a conversa (cumprimento, apresentação e pergunta do nome)?" | `abertura.py` (`texto_da_abertura`) |
| "A IA pode transferir a conversa por esse motivo? A fala do cliente é de pós-venda?" | `transferencia.py` (`motivo_valido`, `fala_de_pos_venda`) |
| "O vendedor não respondeu, ou o cliente ficou calado: a IA já deve voltar? Por quê? Que frase ela diz?" | `retorno_ia.py` (`decidir_retorno`, `MotivoRetorno`, `loja_aberta`, `frase_retorno`) |
| "Como a loja gosta de falar com o cliente? Esta frase pode entrar no perfil? Qual tom e emoji vale nesta resposta?" | `perfil_atendimento.py`, `palavroes.py`, `estilo.py` |
| "A loja está aberta agora? Bom dia, boa tarde ou boa noite? Já é hora de cumprimentar de novo?" | `relogio_turno.py` (`situacao_loja`, `saudacao`, `precisa_saudar`) |
| "A loja tem garantia cadastrada? Esta frase da IA cita um prazo diferente do cadastro?" | `garantia.py` (`garantia_cadastrada`, `garantia_divergente`) |
| "A mensagem do cliente ficou sem resposta: tento de novo ou chamo o vendedor?" | `resiliencia.py` (`decidir_apos_falha`) |
| "O cliente mandou vídeo, localização, contato, figurinha ou reação: o que faço?" | `midia.py` (`acao_para_midia`, `marcador`) |
| "A loja apontou um erro da IA: pode editar? a equipe pode decidir? cabe mais uma regra?" | `apontamentos.py` (`decidir`, `pode_editar`, `conferir_limite_regras`) |
| "A IA atende neste horário? Desde quando o horário está fechado? (spec 034)" | `horario_ia.py` (`ia_no_horario`, `inicio_do_fechamento`) |
| "Esta conversa está esperando por mim? É nova para o vendedor? Quantas mensagens ele ainda não viu? (spec 047)" | `pendencia.py` (`pendencia_de`, `precisa_de_voce`) |
| "Em que dias e horas a loja abre? Como digo isso ao cliente? O horário que a loja escreveu antes dá para converter? (spec 053)" | `horario_loja.py` (`GradeLoja`, `converter_texto_livre`, `texto_do_horario`) |
| "Quantas conversas a IA atendeu enquanto a loja estava fechada, e o que saiu delas? (spec 053)" | `fora_do_horario.py` (`resumir_fora_do_horario`, `fora_do_horario`, `espera_ate_abrir`) |
| "O cliente disse que sim? E sim a quê? (spec 076)" | `aceite.py` (`afirmacao_curta`), `aceite_da_pergunta.py` (`valores_aceitos`) |
| "Aceitou ou recusou a única capacidade? Que aparelho parecido oferecer? (spec 078)" | `aceite_da_pergunta.py` (`aceitou_a_capacidade`, `recusou_a_capacidade`), `catalogo.py` (`parecidos_com_capacidade`) |
| "Que forma de pagamento ele perguntou? Ele quer fechar? (spec 077)" | `aceite_da_oferta.py` (`forma_perguntada`, `quer_fechar`) |

Fluxo resumido de uma venda, do ponto de vista do domínio:

1. O cliente diz o que quer. A IA **anota na ficha** (`ficha.py`). A ficha vai sendo preenchida aos poucos.
2. Enquanto faltar alguma informação, a **trava de qualificação** (`pode_passar_preco`) impede a IA de falar preço. A função `pendencias` diz exatamente o que perguntar a seguir.
3. Com a ficha completa, o código calcula: valor da troca (se houver), desconto liberado, e a parcela conforme a bandeira e as taxas da maquininha.
4. Se o cliente pede mais desconto, a **escada de desconto** libera um degrau de cada vez (ex.: R$ 50, depois R$ 100) até o teto; passou do teto, a conversa vai para o vendedor. Brinde é só anotado para o vendedor.
5. A cada mensagem, o **kanban** recalcula a etapa do lead a partir de fatos (nunca por "achismo" do LLM).

Tudo em dinheiro usa o tipo `Dinheiro` (sempre `Decimal` com 2 casas, arredondando "meio para cima"). **Nunca `float`.**

## Responsabilidades

- Ser a **única fonte de verdade** das regras de negócio de `context.md` §3 (troca, taxas, preço/desconto, ficha, kanban).
- Oferecer tipos imutáveis (`frozen dataclass`) e funções **puras**: mesma entrada, mesma saída, sem IO, sem relógio escondido (data/hora entram como parâmetro).
- Representar resultados e erros de negócio com **tipos** (ex.: `AvaliacaoNaLoja(motivo)`, `PassarAoVendedor`, `ParcelasAcimaDoMaximo`) em vez de textos soltos.
- **Não** importar nada do resto do projeto (`application`, `adapters`, `infra`) nem bibliotecas de infraestrutura. O `import-linter` quebra o CI se isso acontecer (contratos em `backend/pyproject.toml`, linhas ~65-80; teste auxiliar em `backend/tests/unit/test_camadas.py`).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/valores.py` | Fachada pública dos value objects: reexporta `Dinheiro`, `Bandeira`, `Capacidade`, `ModeloAparelho`, `MODELOS_IPHONE` |
| `backend/app/domain/dinheiro.py` | `Dinheiro`: valor monetário imutável (Decimal, 2 casas, `ROUND_HALF_UP`), parse pt-BR, formatação `R$ 2.310,00` |
| `backend/app/domain/bandeira.py` | `Bandeira` (enum) + `Bandeira.parse` tolerante ("Master", "American Express") |
| `backend/app/domain/aparelho.py` | `Capacidade` (GB inteiro), lista canônica `MODELOS_IPHONE` e `ModeloAparelho` (normaliza texto livre) |
| `backend/app/domain/troca.py` | Avaliação do aparelho usado: tabela de troca, descontos por problema, motivos de "avaliação na loja" e, desde o M22, `estimar_troca` (estimativa com o estado parcial do usado); no M27, `avaliacao_fechada` (a ficha do usado tem tudo o que se pergunta) e `maximo_sem_avarias` (o "até R$ X" com o aparelho perfeito); no M35, `limitar_troca` (a troca nunca passa do menor preço de venda do modelo); na spec 028, `TabelaTroca.mostrar_valor_troca` (opção da loja: a IA pode dizer o valor do usado; padrão `False`); na spec 029, `limitar_troca` ganha o 2º teto, o preço do aparelho desejado (seção 32) |
| `backend/app/domain/pagamento.py` | Pix/débito/crédito/entrada+cartão, tabela de taxas por bandeira, `Proposta`, `simular_opcoes`, desde o M22 a maior taxa sem bandeira (`maior_taxa`, `parcela_ate`) e, desde o M23, a regra do débito (`RegraDebito`) e a entrada do pagamento misto (`entrada_do_misto`); no M27, `RegrasPreco.sem_juros_ate` (crédito sem taxa até N parcelas) e `SemJurosAcimaDoMaximo`; no M31, `ExemploPreco` e `exemplo_preco` (o "Como o cliente vai ver" do painel); na spec 029, `valor_negociado` e `ValorNegociado` (à vista e parcela com desconto e troca; seção 32) |
| `backend/app/domain/desconto.py` | Escada de desconto (`PoliticaDesconto`), pedido do cliente, passagem ao vendedor, `AnotarBrinde` (M21), oportunidade única; no M35, teto em % do preço (`teto_pct`, `teto_para`) e `decidir_concorrente`; ver a seção 30 |
| `backend/app/domain/negociacao_fala.py` | Falas de negociação do cliente (M35, spec 024): `ameaca_ir_embora` e `cita_concorrente`; na spec 028, `valor_citado` e `faz_contraproposta` e a reexportação de `pede_desconto`; ver as seções 30 e 31 |
| `backend/app/domain/negacao_estoque.py` | Os modelos de iPhone que uma frase da IA diz não ter (`modelos_negados`, M35); ver a seção 30 |
| `backend/app/domain/ficha.py` | Ficha de qualificação parcial, `Pendencia`, trava `pode_passar_preco`, (de)serialização JSON |
| `backend/app/domain/formas_pagamento.py` | `FormasAceitas`: quais formas de pagamento a loja aceita |
| `backend/app/domain/kanban.py` | Etapas do funil, `calcular_etapa`, movimento manual, evento `EtapaMudou` |
| `backend/app/domain/estoque.py` | `ItemEstoque`, `Condicao`, `MapeamentoSku`, `filtrar`, `resolver_modelo`; na spec 060, `so_marca`, `mais_novos` e `MAX_MODELOS_OFERECIDOS` (seção 44); na spec 062, `condicao_citada` e `so_marca` com condição (seção 44); na spec 050, `BateriaDaCor` e `baterias_por_cor` (seção 39) |
| `backend/app/domain/oferta.py` | `motivo_nao_ofertavel`: regra de quando um item de ERP pode ir ao agente. **Sem uso em produção desde a spec 042** (o Mercado Phone passou a usar `cadastro_erp_traducao.traduzir`); o `MotivoDescarte` e o `PRECO_MINIMO_OFERTAVEL` continuam em uso |
| `backend/app/domain/parser_sku.py` | Parser heurístico da descrição de produto do ERP ("IPH 15 PRO 256 TIT NAT") |
| `backend/app/domain/distribuicao.py` | Distribuição de leads por porcentagem (algoritmo de déficit) |
| `backend/app/domain/followup.py` | Decisão de follow-up automático (quem recebe e quando), horário comercial; `ConfigFollowup.retorno_ia_minutos` (prazo do retorno da IA, M21) e, no M42, as opções `retorno_apos_fala_vendedor`, `retorno_cliente_calado` e `retorno_calado_minutos` |
| `backend/app/domain/retorno_ia.py` | Retorno da IA depois do transbordo (M21; opções A e B no M42): `SituacaoEspera`, `MotivoRetorno`, `decidir_retorno`, `loja_aberta`, `frase_retorno`, `ESPERA_MAXIMA` e as constantes do prazo; ver a seção 20 |
| `backend/app/domain/transferencia.py` | Quando a IA pode transferir (M21): `MotivoTransferencia`, `motivo_valido`, `fala_de_pos_venda`, `PADROES_POS_VENDA`; na spec 029, o motivo `consulta_falhou` (só do código) e `MOTIVOS_DA_IA`; ver as seções 21 e 32 |
| `backend/app/domain/metricas.py` | `Periodo` (fuso de São Paulo), `razao`, `variacao_pct`, `taxa_cache`, classificação do motivo de handoff; na spec 031, os motivos `midia_nao_suportada` e `turno_falhou` contam como falha técnica |
| `backend/app/domain/resiliencia.py` | Mensagem sem resposta (spec 031): `decidir_apos_falha`, `AposFalha`, `MAX_TENTATIVAS_POR_MENSAGEM`, `SEM_RESPOSTA_APOS`, `MSG_TURNO_FALHOU`; ver a seção 33 |
| `backend/app/domain/midia.py` | Mídia que a IA não abre (spec 031): `TipoNaoSuportado`, `AcaoMidia`, `marcador`, `ler_marcador`, `nome_do_tipo`, `acao_para_midia`; ver a seção 33 |
| `backend/app/domain/apontamentos.py` | Erros apontados pela loja e regras da equipe (spec 033): `SituacaoApontamento`, `OrigemApontamento`, limites, validações, `decidir`, `conferir_pendente`, `conferir_limite_regras`; documentado em [apontamentos.md](apontamentos.md) |
| `backend/app/domain/horario_ia.py` | Horário de atendimento da IA (spec 034): `FaixaIa`, `HorarioIa`, `HorarioIaInvalido`, `SituacaoIa`, `ia_no_horario`, `inicio_do_fechamento`, `RETOMADA_MAXIMA`, `EVENTO_FORA_DO_HORARIO`, `EVENTO_RETOMOU_HORARIO` |
| `backend/app/domain/horario_loja.py` | Horário de funcionamento da loja em grade (spec 053): `GradeLoja`, `HorarioLojaInvalido`, `converter_texto_livre`, `texto_do_horario`, `faixa_legivel`; ver a seção 42 |
| `backend/app/domain/fora_do_horario.py` | Ganho fora do horário (spec 053): `RespostaIa`, `HandoffIa`, `ResumoForaDoHorario`, `resumir_fora_do_horario`, `fora_do_horario`, `espera_ate_abrir`; ver a seção 42 |
| `backend/app/domain/precos.py` | Preço por modelo de LLM (US$/milhão de tokens) e `custo_usd` |
| `backend/app/domain/chave_pix.py` | Validação e normalização da chave Pix da loja (CPF, CNPJ, e-mail, telefone, aleatória) |
| `backend/app/domain/conexao_erp.py` | `ConexaoErp` (config da integração com Mercado Phone; desde a spec 038 também o estado das taxas do ERP) e `sincronizacao_vencida` |
| `backend/app/domain/taxas_erp.py` | `FormaPagamentoErp`, `TaxasDoErp` e `montar_taxas_erp`: classifica as formas de pagamento do ERP pelo nome e monta a `TabelaTaxas` da loja (spec 038; regras em [estoque-erp.md](estoque-erp.md#11-taxas-da-maquininha-vindas-do-erp-spec-038)) |
| `backend/app/domain/cadastro_erp.py` | Tipos do cadastro do ERP por loja (spec 042): `ItemCadastro`, `RegrasCadastroErp` (com `padrao()`), `Pendente`, `AparelhoTraduzido`, `Descartado`, as decisões da loja, `SugestaoCadastro`, `AlertaErp`, `VistosErp`. Só dados, sem lógica. Ver [cadastro-erp.md](cadastro-erp.md) |
| `backend/app/domain/cadastro_erp_traducao.py` | `traduzir(item, regras)` (aparelho, pendente ou descarte), `aplicar_decisao`, `assinatura`, `chave_modelo`, `marca_do_nome`, `parece_celular` e os extratores de estado e capacidade da descrição (spec 042) |
| `backend/app/domain/cadastro_erp_validacao.py` | `validar_sugestao`, `pode_sugerir`, `caiu_mais_da_metade`, `avaliar_alertas` (spec 042) |
| `backend/app/domain/recomendacao.py` | Venda consultiva: `parse_orcamento`, `recomendar` (principal perto do orçamento + `acima`, só como degrau real, e `abaixo`), `teto_da_busca`, `candidato_de_upgrade`; ver a seção 14; na spec 029, `marca_desejada` devolve `MarcaAmbigua` com duas marcas e `aparelhos_do_cliente` lê o que ele já tem (seção 32) |
| `backend/app/domain/catalogo.py` | Catálogo da loja (`ultimas_unidades` saiu na spec 037): `normalizar_cor` (cor canônica, inclusive a cor curta da paleta), `canonico_exato` e `familia_da_canonica` (M29, usadas por `cores.py`), `faixa_do_modelo` (nível), `ano_lancamento` e `equivalentes` (o que oferecer quando a loja não tem o modelo); ver a seção 23. Spec 078: `parecidos_com_capacidade` |
| `backend/app/domain/registro.py` | Registro do cliente (formal, neutro, informal, gíria), perfil, emoji, `vocativo`, `vocativo_da_resposta` (1 a cada 3 respostas) e `linha_de_registro` (a nota do turno, com exemplos de escrita informal e gíria); ver a seção 14 |
| `backend/app/domain/cores.py` | Cor na conversa (M29): `familia_da_cor`, `cor_ao_cliente` (cor em português) e `cores_da_fala` (cores pedidas e recusadas pelo cliente); ver a seção 28. No M34: `lista_de_cores`, `formatar_lista_cores` e `cor_mais_barata` (seção 29). Spec 063: `juntar_em_frase` (duas opções numa frase; seção 45). **`domain/elogio.py` foi removido no M29** (a seção 16 ficou como histórico) |
| `backend/app/domain/retirada.py` | Retirada na loja e entrega por motoboy: `HorarioFuncionamento`, `validar_retirada`, `validar_periodo`, `validar_entrega` e, desde o M20, `pergunta_da_retirada` (a pergunta pronta); ver a seção 19 |
| `backend/app/domain/visita.py` | Visita do cliente à loja (spec 073): `Visita`, `PeriodoVisita`, `RecusaVisita`, `validar_visita`, `visita_em_aberto`, `momento_do_lembrete`, `limite_da_visita`, `texto_do_lembrete`; ver a seção 50 |
| `backend/app/domain/abertura.py` | Spec 056: `texto_da_abertura` (o texto fixo da primeira resposta: saudação da hora, apresentação e a pergunta do nome), `EMOJI_DE_CUMPRIMENTO`, `pedido_alem_do_cumprimento` (o pedido da 1ª mensagem, sem o cumprimento; `None` se só houve cumprimento) e `e_pergunta_de_cumprimento`; `separar_abertura` e seus helpers **saíram**; ver a seção 19 |
| `backend/app/domain/intencoes.py` | `extrair_perguntas` (o que o cliente quer saber, por regras), `responder_faq` (resposta do FAQ com os dados da loja, inclusive nota fiscal e moeda) e `garantias_da_loja` (garantia por tipo); ver a seção 13; no M27, `VALOR_TROCA` e `FOTO` (ver a seção 13); na spec 073, `quer_ver_na_loja` (seção 50) |
| `backend/app/domain/evidencia.py` | Prova de que o cliente informou um campo da ficha: `Assunto`, `fala_cita`, `assuntos_perguntados`, `afirma_troca`; spec 071: `ParteUsado`, `partes_citadas`, `afirma_sem_avarias`; ver a seção 15 |
| `backend/app/domain/aceite.py` | Spec 076: o vocabulário de "sim" do cliente, um lugar só (`GrupoAceite`, `grupos_do_aceite`, `afirmacao_curta`, `MARCADORES_DE_RESPOSTA`, `MARCADORES_DE_ACEITE`); ver a seção 52 |
| `backend/app/domain/aceite_da_pergunta.py` | Spec 076: o valor único (capacidade, condição, cor) que a IA perguntou e o cliente aceitou (`ValoresAceitos`, `valores_aceitos`) e o "sim" que responde a outro assunto (`sim_a_outro_assunto`); ver a seção 52. Spec 078: `CapacidadePerguntada`, `aceitou_a_capacidade`, `recusou_a_capacidade`, `aceitou_outra_capacidade` e `negou_outra_capacidade` (seção 54) |
| `backend/app/domain/aceite_da_oferta.py` | Spec 077: o que o cliente diz sobre a oferta do valor: a forma de pagamento perguntada (`FormaPerguntada`, `PedidoDeForma`, `forma_perguntada`, `sem_a_forma`) e se ele quer fechar (`quer_fechar`); ver a seção 53. Número solto ("em 5") é parcela, salvo data, prazo ou coisa contada ("em 10/01", "em 2 lojas") |
| `backend/app/domain/onboarding.py` | Onboarding guiado e liberação do agente: `SituacaoAgente`, as 11 `Aba`s (10 obrigatórias e 1 opcional), `RespostasNegocio`, `avaliar_abas`, transições `enviar`/`liberar`/`suspender`, `ia_pode_responder` (com a pausa do dono, spec 044); na spec 029, a garantia vira pendência da aba `loja` (`PENDENCIA_GARANTIA`); ver as seções 17 e 32 e [onboarding.md](onboarding.md) |
| `backend/app/domain/perfil_atendimento.py` | Perfil de atendimento da loja (a voz por cima do método da Power), só por formulário: enums, `RespostasAtendimento` (com `cumprimentos`, `despedidas`, `frases`, `rapport`), `VersaoPerfil` e suas transições (`recusar`, `substituir`), filtros, `perfil_vigente`, o aceite do dono (`TEXTO_ACEITE`, `exigir_aceite`); sem teste automático nem limite diário desde a spec 045; ver a seção 18 e [perfil-atendimento.md](perfil-atendimento.md) |
| `backend/app/domain/repeticao.py` | Perguntas repetidas (M22): `AssuntoPergunta`, `assuntos_da_resposta`, `respondeu`, `cita_cor`, `ignoradas`, `padrao`; ver a seção 22; no M27, `frases_repetidas` e `sem_frases` (ver a seção 22); no M34, `podem_ser_perguntados_de_novo`; na spec 037, `AssuntoPergunta.CONDICAO` e `CAMPO_DO_ASSUNTO`; na spec 050, `escolheu_condicao` e a condição respondida só quando não é pergunta (seção 39) |
| `backend/app/domain/preco_aparelho.py` | Quando e qual preço do aparelho sai: `pede_preco` (o cliente pediu preço) e, no M34, `decidir_preco` com `FaltaDado`, `DoisPrecos`, `PedirCor` e `PrecoExato` (na spec 037 sem `DoisPrecos`, com `opcao_mais_cara` e `frase_assumida`); ver as seções 29 e 36. `liberar_preco_aparelho` e `PEDIDOS_PARA_LIBERAR` foram removidos no M34; na spec 028, `pergunta_valor_troca` (o cliente perguntou quanto vale o aparelho dele); na spec 029, `PrecoExato.perguntar_cor` (preço igual entre as cores: o valor sai e a cor vira a pergunta; seção 32); na spec 059, `APartirDe`, `menor_preco`, `libera_no_segundo_pedido` e o parâmetro `segundo_pedido` de `decidir_preco` (seção 43); na spec 066, `opcao_padrao` e `capacidade_pelo_uso` no lugar de `opcao_mais_cara`, e o parâmetro `usos` de `decidir_preco` (seção 47) |
| `backend/app/domain/preferencia.py` | "Tanto faz" do cliente por campo (`CampoPreferencia`: `cor`, `capacidade`, `bateria`, `data_compra` (M34) e `condicao` (spec 037)) e `sem_preferencia_em`; "ainda não sei" para a data conta como resposta |
| `backend/app/domain/desinteresse.py` | `mostra_desinteresse(texto)` (M34): reclamação de preço, "vou pensar" ou pedido de desconto na fala do cliente; ver a seção 29. Na spec 028, `pede_desconto(texto)`: só o pedido explícito de desconto (seção 31) Spec 077: `pergunta_do_desconto_dado(texto)`, a pergunta sobre o desconto que já saiu, que não conta como pedido nem como desinteresse |
| `backend/app/domain/nome_cliente.py` | `primeiro_nome_do_perfil(perfil)` (spec 028): o primeiro nome do perfil do WhatsApp, sem emoji, ou `None` se o perfil não parece pessoa; ver a seção 31 |
| `backend/app/domain/relogio_turno.py` | Relógio do turno (spec 029): `situacao_loja` (`LojaAberta`, `LojaFechada` ou `None`), `saudacao` e `precisa_saudar`; ver a seção 32 |
| `backend/app/domain/garantia.py` | Garantia da loja (spec 029): `CadastroGarantia`, `garantia_cadastrada`, `garantia_divergente` e `frase_da_garantia`; ver a seção 32 |
| `backend/app/domain/mensagem_partes.py` | `quebrar_mensagem`: a resposta da IA em até 4 mensagens curtas (M27, seção 26; 3 até a spec 066) |
| `backend/app/domain/foto.py` | Foto do aparelho: `Foto`, chaves de comparação (`chave_modelo`, `chave_sku`, `chave_destino`), `LIMITE_FOTOS_POR_ITEM` (3 por destino) e `escolher_foto` (SKU, depois modelo + cor, depois modelo; no M27, `exigir_cor`); seção 26 |
| `backend/app/domain/pergunta_pendente.py` | Perguntas prontas das pendências da ficha e `e_despedida` (M28): `pergunta_da_pendencia`, `e_despedida`, `NUNCA_PERGUNTADAS` e, na spec 037, `PERGUNTA_CONDICAO`; na spec 052 as frases viraram a pergunta-modelo do decisor `proximo_passo.py` e `proxima_pergunta`/`proxima_pendencia` saíram; ver as seções 27 e 41 |
| `backend/app/domain/proximo_passo.py` | Spec 052: o decisor do próximo passo do turno. `Passo`, `MotivoSemPergunta`, `Candidato`, `ModoResposta`, `SituacaoTurno`, `Objetivo`, `decidir`, `texto_do_objetivo`, `candidato_da_ficha`, `passo_da_pendencia`. A correção do eval real (2026-12-17) acrescentou o passo adiado (`SituacaoTurno.adiado`, `Objetivo.adiado`: o que perdeu para o nome, o concorrente ou o uso volta no turno seguinte, e o fato do equivalente entra no objetivo do nome), `MotivoSemPergunta.PROPOSTA` (ficha completa: chame `calcular_proposta`), `FICHA_CORRETA` com a proposta já apresentada (spec 077: agora só com a ficha mostrada; com o valor só oferecido, `ACEITA_OFERTA`, seção 53) e a orientação "chame consultar_estoque antes" (`Objetivo.consultar_estoque_antes`) e as opções sugeridas pela ferramenta (`detalhe.opcoes`) com "ofereça todas estas opções"; na spec 066, `SituacaoTurno.pergunta_livre`, `Objetivo.pergunta_opcional` e `PERGUNTA_OPCIONAL` (a pergunta do objetivo fica opcional quando o cliente perguntou ou comentou; seção 47); na spec 067, `PASSOS_LIVRES`, `MAX_ALTERNATIVAS`, `Alternativa`, `Objetivo.alternativas`, `SituacaoTurno.preco_dito` e `alternativas_do_turno` (seção 48); ver as seções 41, 47 e 48. Spec 078: `SituacaoTurno.capacidade_perguntada`, `detalhe_da_capacidade` e `texto_de_fora` (seção 54) |
| `backend/app/domain/assunto_pergunta.py` | Spec 067: `assunto_da_pergunta(texto) -> Passo \| None`, de que passo livre (capacidade, condição, cor, data, troca, pagamento, uso ou nome) a pergunta da IA trata, só por palavras. Spec 068: `assuntos_da_pergunta(texto) -> tuple[Passo, ...]` devolve todos os assuntos citados, sem as expressões neutras. Ver a seção 48 |
| `backend/app/domain/perguntas.py` | Spec 050: `Pergunta` e `texto_da_pergunta` (as perguntas prontas da qualificação no tom e no emoji do turno); ver a seção 39. **Não confundir** com `perguntas_resposta.py` (conta perguntas) nem com `pergunta_pendente.py` (frases por pendência da ficha) |
| `backend/app/domain/perguntas_resposta.py` | Spec 037: `perguntas_da_resposta` e `mais_de_uma_pergunta` (quantas perguntas de verdade a resposta da IA faz); desde a spec 052 duas orações interrogativas emendadas por " e " contam como duas (spec 054, EQ-397: a 2ª só conta com verbo de pergunta, ou interrogativa quando a 1ª também abre com uma); spec 054: `inserir_antes_da_pergunta(texto, frase)`, a função pura da rede mínima dos valores; base dos verificadores `turno/uma_pergunta.py` e `turno/objetivo.py`; spec 066: `e_pergunta_do_cliente(texto)` (a fala do cliente pergunta algo); ver as seções 36, 41 e 47 |
| `backend/app/domain/estilo.py` | Estilo do turno: `estilo_do_turno` (tom do cliente combinado com o perfil da loja), `linha_de_estilo`, `FRASE_TOM`, `FRASE_EMOJI`; ver a seção 18 |
| `backend/app/domain/palavroes.py` | Lista fixa de palavrões e `tem_palavrao` (por palavra inteira); ver a seção 18 |
| `backend/app/domain/anonimizar.py` | `anonimizar(texto, nomes)`: telefone, e-mail, CPF (validado pelos dígitos), cartão e nomes do cliente viram `[telefone]`, `[email]`, `[cpf]`, `[cartao]`, `[cliente]`; não mexe em valores `R$` (M25); ver a seção 24 |
| `backend/app/domain/qualidade/{modelos,checagens,agregacao}.py` | Qualidade da IA nas conversas reais (M25): tipos (`Metrica`, `ConversaAnalisada`, `TurnoAnalisado`, `Violacao`, `Limites`), as checagens das 4 métricas e a agregação em % por metrica; ver a seção 24 e [qualidade-ia.md](qualidade-ia.md) |
| `backend/app/domain/acesso.py` | Quem passa numa rota de loja (M26): `Escrita` (`SO_LOJA`, `ADMIN_ALTERA`), `decidir_acesso_loja` e, desde a spec 046, `Papel` e `Area`; ver a seção 25 |
| `backend/app/domain/equipe.py` | Regras da equipe da loja (spec 046): `pode_ver_lead` e `pode_remover_gerente`; ver a seção 25 |
| `backend/app/domain/pendencia.py` | O que espera um humano numa conversa, para quem está logado (spec 047): `Pendencia`, `pendencia_de`, `precisa_de_voce`; ver a seção 40 |
| `backend/app/domain/__init__.py` | Vazio |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

O domínio não conhece tabelas; os adaptadores de banco traduzem de/para estes tipos. Os principais mapeamentos (detalhe em [../database.md](../database.md)):

| Tipo do domínio | Onde é persistido |
|---|---|
| `Ficha` | JSONB, via `Ficha.para_dict` / `Ficha.de_dict` (estado da conversa) |
| `Etapa` | coluna `leads.etapa` (valor str do enum: `novo_contato` ... `venda_fechada`) |
| `ConexaoErp` | tabela de conexão ERP (adaptador `adapters/outbound/db/conexao_erp.py`) |
| `ConfigFollowup` | config de follow-up da loja (adaptador `adapters/outbound/db/followup.py`) |
| `ChavePix` | config da loja (adaptador `adapters/outbound/db/config.py`) |
| Tabela de troca, taxas, regras de preço, política de desconto | config da loja (planilhas-modelo importadas; ver [config-loja.md](config-loja.md)) |

### Dinheiro e Decimal

`Dinheiro` (`backend/app/domain/dinheiro.py`) é um `dataclass(frozen, order, slots)` com um único campo `valor: Decimal`, sempre arredondado a 2 casas com `ROUND_HALF_UP` no `__post_init__`.

| Regra | Exemplo (dos testes, `test_dinheiro.py`) |
|---|---|
| Meio centavo sobe | `0.005 -> 0.01`, `2.675 -> 2.68`, `-0.005 -> -0.01` |
| `float` é proibido | `Dinheiro.de(1.5)` e `bool` levantam `TypeError` |
| Parse pt-BR | `"R$ 2.310,50"`, `"2.310,50"`, `"2310,5"`, `"1.234.567,89"`, `"-R$ 10,00"` |
| Ponto sem vírgula: milhar só se for `N.NNN` com N != 0 | `"2.310" = 2310`, mas `"2310.50" = 2310,50` e `"0.005" = 0,01` |
| Formatação | `str(Dinheiro.de("2310")) == "R$ 2.310,00"`; negativo: `-R$ 1.500,00` |
| Multiplicação por `Decimal`/`int` | `4830 * Decimal("1.1054") = 5339.08` |
| Divisão só por `int`, com arredondamento | `100 / 3 = 33.33`; divisão por zero levanta `ZeroDivisionError` |
| Soma de vários | `Dinheiro.somar(iterável)` (vazio = zero) |
| Utilidades | `nao_negativo()` (negativo vira zero), `negativo`, `zerado`, `abs`, `-d`, comparação e ordenação |

Regra do projeto (CLAUDE.md §6): dinheiro sempre `Decimal`, `ROUND_HALF_UP`, nunca `float`. Percentuais (taxas) também são `Decimal`.

### Outros value objects

- **`Bandeira`** (`bandeira.py`): `mastercard`, `visa`, `elo`, `hipercard`, `amex`. `Bandeira.parse("American Express")` -> `AMEX`; texto desconhecido levanta `ValueError`.
- **`Capacidade`** (`aparelho.py`): subclasse de `int` em GB. Aceita `"128GB"`, `"128 gb"`, `"64"` (sem unidade = GB), `"1TB"` (= 1024), `"0,5TB"`-> 512. `str()` volta como `128GB` ou `1TB`. Zero/negativo/não inteiro: `ValueError`; `float` e `bool`: `TypeError`.
- **`ModeloAparelho`** (`aparelho.py`): `(marca, nome, conhecido)`. `ModeloAparelho.de("iphone15 pro max")` -> nome canônico `iPhone 15 Pro Max`, `conhecido=True`. Qualquer "SE" vira `iPhone SE (2ª ou 3ª geração)`. Apple fora da lista (ex.: lançamento novo) ou outra marca: nome em title case, `conhecido=False`. A lista `MODELOS_IPHONE` vai do iPhone 8 ao 17 Pro Max.

## Interfaces (rotas: método/rota → handler → o que faz; ferramentas do agente; portas: Protocol → adaptadores; o que couber)

O domínio **não expõe rotas, ferramentas nem portas**. Sua "interface" é o conjunto de funções puras abaixo, chamadas pela camada `application` (principalmente `backend/app/application/agente/`). Cada regra a seguir traz: a regra em linguagem leiga, o exemplo numérico tirado dos testes, as funções/tipos e os casos de borda.

### 1. Troca do aparelho usado (`troca.py`) — context.md §3.1

**Em linguagem leiga.** A loja tem uma tabela com uma linha por *modelo + capacidade*: o valor do aparelho "sem detalhes" e quanto abate para cada problema (tela, traseira, carcaça marcada, bateria fraca). O valor da troca é o valor base menos os abatimentos dos problemas que o cliente relatou. Se o caso foge do que a tabela sabe avaliar (peça trocada, defeito de câmera, outra marca sem tabela...), o agente **não inventa**: diz que a avaliação é feita na loja.

**Exemplo (teste `test_exemplo_oficial`).** iPhone 16 128GB, base R$ 3.100, tela trincada (-R$ 600) e bateria em 79% com limite de 80% (-R$ 190): `3.100 - 600 - 190 = R$ 2.310`. Com a bateria **exatamente** em 80% não há desconto de bateria; em 79% há.

**Funções e tipos.**

| Item | Papel |
|---|---|
| `LinhaTroca` | uma linha da tabela: modelo, capacidade, `valor_sem_detalhes`, quatro descontos, `limite_bateria_pct` |
| `TabelaTroca` | `linhas_apple` + `linhas_outras_marcas` (aba "Outras marcas"); `buscar(modelo, capacidade)` |
| `SEM` / `DescontoTroca` | sentinela "a loja não dá valor pelo WhatsApp para esse problema"; `DescontoTroca = Dinheiro | SEM` |
| `CondicaoUsado` | estado do usado; `bateria_pct` precisa estar em 0..100 (senão `ValueError`); `camera_ok=True`, `outros_defeitos=()`, `peca_trocada=False` por padrão |
| `avaliar_troca(tabela, modelo, capacidade, condicao)` | devolve `ValorTroca(valor, descontos_aplicados)` **ou** `AvaliacaoNaLoja(motivo)` |
| `CondicaoParcial` (M22) | estado do usado **como a conversa tem até agora**: todo campo é `None` (ainda não informado); `bateria_pct` valida 0..100; `completa` = tela, traseira, carcaça e bateria informados |
| `estimar_troca(tabela, modelo, capacidade, condicao_parcial)` (M22) | devolve `EstimativaTroca(valor, completa, descontos_aplicados)` **ou** `AvaliacaoNaLoja(motivo)`. Mesma precedência de `avaliar_troca` (as duas usam `_valor_da_linha`), mas só desconta o que foi **informado** como problema; o que falta (inclusive bateria `None`) conta como "sem detalhe". Parcial = "até R$ X"; com a condição completa o valor é **igual** ao de `avaliar_troca` (propriedade testada com Hypothesis) |
| `motivo_fora_da_tabela(tabela, modelo, capacidade)` | checa, **sem olhar o estado**, se a tabela avalia aquele modelo/capacidade; permite não perguntar o estado de um aparelho que vai para a loja de qualquer jeito |
| `MotivoLoja` (enum) | `SEM_VALOR_WHATSAPP`, `OUTRO_DEFEITO`, `PECA_TROCADA`, `OUTRA_MARCA`, `MODELO_FORA_DA_TABELA`, `VALOR_NAO_POSITIVO`, `CAPACIDADE_ABAIXO_DA_TABELA` |

**Precedência das checagens** (a primeira que falhar vence; documentada no docstring de `troca.py`):

1. peça já trocada -> `PECA_TROCADA`
2. câmera com defeito ou `outros_defeitos` -> `OUTRO_DEFEITO`
3. modelo sem linha na tabela -> `OUTRA_MARCA` (marca != Apple) ou `MODELO_FORA_DA_TABELA` (Apple)
4. capacidade menor que todas da tabela -> `CAPACIDADE_ABAIXO_DA_TABELA`
5. algum problema **relatado** com desconto `SEM` -> `SEM_VALOR_WHATSAPP`
6. valor final <= 0 -> `VALOR_NAO_POSITIVO`

**Casos de borda (todos testados).**

- Capacidade que não existe na tabela usa a **maior capacidade que seja menor ou igual** à informada (`buscar`: `max` entre as `<=`). Acima de todas usa a maior; abaixo de todas vai para a loja.
- `SEM` em problema que o cliente **não** tem é ignorado (ex.: traseira `SEM`, mas traseira intacta). `SEM` em bateria só vale se a bateria estiver abaixo do limite.
- Desconto `0` não desconta e **não aparece** em `descontos_aplicados`.
- Valor zero ou negativo (descontos somam mais que a base) -> loja.
- Outra marca só é avaliada se houver linha na aba "Outras marcas"; com tabela mas modelo ausente continua `OUTRA_MARCA`.
- Câmera, outros defeitos e peça trocada **não são perguntados**: o padrão assume "sem esse problema" e só entram se o cliente contar.
- **Estimativa (M22).** Em `estimar_troca`, `camera_ok=None` não é defeito (só `False` é); `peca_trocada` e `outros_defeitos` mandam para a loja como em `avaliar_troca`. Quem decide o texto é a ferramenta `registrar_usado` (ver [agente.md](agente.md)); desde o M27 ela só diz o valor da troca quando `avaliacao_fechada(usado)` e, antes disso, só o `maximo_sem_avarias`.
- **Fim da avaliação e máximo sem avarias (M27, spec 015).** `avaliacao_fechada(usado: UsadoInformado) -> bool` é verdadeira quando modelo, capacidade, tela, traseira, carcaça e bateria já foram informados (câmera, outros defeitos e peça trocada não entram). `maximo_sem_avarias(tabela, modelo, capacidade) -> Dinheiro | None` é o `estimar_troca` com `CondicaoParcial()` vazia, ou seja, o "até R$ X" da tabela com o aparelho perfeito; `None` quando a tabela não dá valor (`AvaliacaoNaLoja`). `troca.py` passou a importar `UsadoInformado` de `ficha.py` (domínio importa domínio).

### 2. Pagamento, taxas da maquininha e parcelas (`pagamento.py`) — context.md §3.2 e §3.3

**Em linguagem leiga.** Cada forma de pagar tem seu cálculo. À vista (Pix/dinheiro) pode ter desconto. Débito e crédito passam pela maquininha, que cobra uma taxa por número de parcelas e por bandeira; a loja pode repassar essa taxa ao cliente ou absorvê-la. Há ainda "entrada + cartão". O valor que entra no cálculo (a **base**) é sempre: `preço - desconto - troca - entrada`, nunca abaixo de zero.

**Fórmula.** `parcela = base * (1 + taxa/100) / n`, com **um único arredondamento no fim** (`_parcelar`). Sem repasse de taxa: `parcela = base / n`.

**Exemplos (testes de `test_pagamento.py`).**

| Caso | Conta | Resultado |
|---|---|---|
| 12x Mastercard (exemplo oficial) | `4.830 * 1,1054 / 12` (taxa 10,54%) | parcela **R$ 444,92**; `total_pago = 444,92 * 12 = R$ 5.339,04` |
| Sem repasse de taxa, 12x | `4.830 / 12` | R$ 402,50; total R$ 4.830 |
| Preço 5.000, desconto 100, troca 70, 1x | base `4.830`; `4.830 * 1,0344` | parcela R$ 4.996,15 |
| Entrada + cartão: preço 5.000, troca 500, entrada 1.000, 10x | base `3.500`; `3.500 * 1,0959 / 10` | parcela R$ 383,57; total `1.000 + 383,57 * 10` |
| Pix com desconto de 5% | `4.830 - 5%` | total R$ 4.588,50 |
| Pix com desconto em valor de R$ 150 | `4.830 - 150` | R$ 4.680 (desconto em valor nunca passa da base: preço 100 com desconto 150 dá R$ 0) |
| Débito Mastercard (taxa 1,99%) | `1.000 * 1,0199` | R$ 1.019,90 (Visa a 1,89%: R$ 1.018,90) |
| Troca maior que o preço | preço 3.000, troca 4.000 | base 0, parcela 0 e `aviso = TROCA_COBRE_O_VALOR` |
| Desconto Pix no cartão | 5% Pix, 1x crédito de 1.000 | **não vale**: parcela R$ 1.034,40 |

**Tipos.**

| Tipo | Papel |
|---|---|
| `TabelaTaxas` | taxa em `Decimal` por `(parcelas 1..21 ou "debito", Bandeira)`. Ausente ou `None` = "igual": usa a taxa da `MASTERCARD`. Sem referência Mastercard: `TaxaNaoCadastrada`. `maior_taxa(chave)` (M22) devolve a **maior** taxa entre as 5 bandeiras (as "iguais" entram como a da Mastercard) |
| `RegrasPreco` | `max_parcelas`, `repassa_taxa`, `desconto_pix`, `aceita_entrada_mais_cartao` e, desde o M23, `regra_debito` (padrão `com_taxa`) e `desconto_debito_pct` (padrão 0). O `__post_init__` recusa percentual diferente de 0 fora da regra `desconto` e fora de 0..100 (exclusivo) com ela (`DescontoDebitoInvalido`). **M27:** `sem_juros_ate` (padrão 1; `1` = a loja não tem parcelamento sem juros): o `__post_init__` exige `1 <= sem_juros_ate <= max_parcelas` (`SemJurosAcimaDoMaximo`, que também é `ValueError`); `calcular_pagamento` zera a taxa do crédito em `n` parcelas quando `sem_juros_ate >= 2` e `n <= sem_juros_ate` (valor = base / n, `ROUND_HALF_UP`), só para parcelas inteiras (não vale para `"debito"`); sem `repassa_taxa` a taxa já é 0, então o campo não muda nada. `parcela_ate` herda a regra por chamar `calcular_pagamento` |
| `RegraDebito` (M23) | `NORMAL`: o débito sai pelo preço normal (a loja absorve a taxa da maquininha, mesmo que repasse a taxa do cartão); `COM_TAXA`: taxa do débito da maquininha, se a loja repassa a taxa (o comportamento de antes e o padrão das lojas antigas); `DESCONTO`: `base * (1 - pct/100)`, `ROUND_HALF_UP`, sobre a base (preço menos desconto, troca e entrada) |
| `entrada_do_misto(preco, pct=None, valor=None)` (M23) | Entrada, no Pix e **sem o desconto do Pix**, do pagamento misto ("metade no Pix" = `pct=50`; "R$ 1.000 no Pix" = `valor`), limitada a `[0, preço]`. Exige exatamente um dos dois (`EntradaDoMistoInvalida` com os dois, nenhum ou percentual não inteiro). Quem calcula o resto é `calcular_pagamento` com `EntradaMaisCredito(entrada, parcelas)` |
| `DescontoPixNenhum` / `DescontoPixPercentual(0..100)` / `DescontoPixValor(>=0)` | "o preço à vista já é o Pix", ou % ou R$ de desconto no Pix |
| `PixDinheiro`, `Debito(bandeira=None)`, `Credito(parcelas, bandeira=None)`, `EntradaMaisCredito(entrada, parcelas, bandeira=None)` | formas de pagamento **completas** (`FormaPagamento`). Desde o M22 a bandeira é opcional: `None` = a **maior taxa** entre as bandeiras (a IA não pergunta a bandeira); com bandeira, o cálculo é o de antes |
| `Proposta` | `forma`, `base`, `entrada`, `total_pago`, `parcelas`, `valor_parcela`, `taxa_aplicada_pct`, `aviso` |
| `AvisoProposta.TROCA_COBRE_O_VALOR` | a troca (mais desconto/entrada) cobre todo o aparelho |
| `calcular_pagamento(preco, desconto, troca, forma, regras, taxas)` | calcula a proposta de **uma** forma |
| `simular_opcoes(preco, desconto, troca, regras, taxas, bandeira=None)` | Pix + crédito em 1x, 10x, 12x e `max_parcelas` (sem duplicatas, só até o máximo). Com `max_parcelas=18`: Pix, 1x, 10x, 12x, 18x; com 10: Pix, 1x, 10x; com 12: Pix, 1x, 10x, 12x. Sem bandeira (padrão desde o M22, antes era Mastercard) a taxa é a maior entre as bandeiras |
| `ParcelaAte` e `parcela_ate(base, regras, taxas, parcelas=None)` (M22) | parcela de crédito pela **maior taxa**, sem desconto nem troca: o número pedido (limitado a `max_parcelas`, com `limitada_ao_maximo=True` se o cliente pediu mais) ou o máximo da loja. Devolve `None` se a loja não parcela (`max_parcelas <= 1`) ou não há taxa cadastrada; `ParcelasInvalidas` se o número pedido for menor que 1 ou não inteiro |
| `ExemploPreco` e `exemplo_preco(preco, regras, taxas, *, aceita_debito)` (M31, spec 019) | o preço de exemplo nas formas da loja, sem desconto, troca nem bandeira: `pix` (`PixDinheiro`), `debito` (só se `aceita_debito`; `None` se falta a taxa do débito com taxa), `parcela_maxima` (`parcela_ate`, maior taxa), `sem_juros` (só com `repassa_taxa` e `sem_juros_ate >= 2`: N parcelas de preço/N, `limitada_ao_maximo=False`) e `depende_de_taxas` (repassa a taxa e falta taxa para o crédito com `max_parcelas > 1`, ou para o débito). **Nunca levanta `TaxaNaoCadastrada`** (vira `None` + `depende_de_taxas`); quem valida entrada e preço é o caso de uso de config ([config-loja.md](config-loja.md)). Testes em `backend/tests/unit/test_exemplo_preco.py` (fora de `tests/unit/domain/`) |

**Erros tipados** (todos herdam de `PagamentoError`): `ParcelasInvalidas` (fora de 1..21, ou não-inteiro/bool), `ParcelasAcimaDoMaximo` (acima do `max_parcelas` da loja), `EntradaNaoAceita` (loja não aceita entrada + cartão), `EntradaInvalida` (entrada negativa), `TaxaNaoCadastrada`, `DescontoDebitoInvalido` e `EntradaDoMistoInvalida` (M23); `SemJurosAcimaDoMaximo` (M27).

**Casos de borda.**

- `total_pago` de crédito é `entrada + valor_parcela * parcelas` (o que o cliente de fato desembolsa, já com o arredondamento da parcela), por isso pode diferir em centavos de `base * (1+taxa)`.
- Com `repassa_taxa=False` a tabela de taxas **nem é consultada** (nem `TaxaNaoCadastrada` ocorre) e `taxa_aplicada_pct = 0`.
- Pix devolve `parcelas=1`, `valor_parcela == total_pago` e taxa 0.
- **Débito (M23):** com `NORMAL` e `DESCONTO` a tabela de taxas **nem é consultada** e a taxa aplicada é 0, como no Pix (`parcelas=1`, `valor_parcela == total_pago`); só `COM_TAXA` consulta a taxa do débito (`TaxaNaoCadastrada` se faltar). A regra vale para todo débito calculado por `calcular_pagamento`, inclusive o da proposta final (`calcular_proposta`), não só o da pergunta lateral. O desconto do débito não acumula com o desconto do Pix.
- A entrada é descontada da base antes de parcelar; entrada maior que o restante zera a base (com aviso), em vez de gerar valor negativo.

### 3. Desconto em escada e oportunidade única (`desconto.py`) — context.md §3.3

**Em linguagem leiga.** A loja define um **teto** de desconto por cliente (ex.: R$ 100) liberado em **degraus** (ex.: de R$ 50 em R$ 50). Cada vez que o cliente pede "mais desconto", o código libera o próximo degrau. Quando o teto já foi entregue, a IA **para de negociar e passa ao vendedor**. Se o cliente pede brinde ou benefício, a IA **não promete nem transfere**: o domínio manda só **anotar** o pedido para o vendedor ver na hora de fechar (M21). Separadamente existe a **oportunidade única**: se o cliente só vai comprar daqui a muitos dias, a loja oferece um valor extra para antecipar a compra.

**Exemplos (`test_desconto.py`).**

- Teto 100, degrau 50: 1º pedido -> `DescontoLiberado(total=R$ 50)`; 2º -> `R$ 100`; 3º -> `PassarAoVendedor(ACIMA_DO_TETO, liberado=R$ 100)`.
- Teto 120, degrau 50: libera 50, 100 e 120 (último degrau parcial).
- Degrau maior que o teto: libera só o teto. Teto zero: vai ao vendedor no primeiro pedido.
- Brinde/benefício a qualquer momento (liberado 0, 50 ou 100): `AnotarBrinde(liberado)` (antes do M21 era `PassarAoVendedor(BRINDE_OU_BENEFICIO, liberado)`).
- Oportunidade única com `dias_minimos=14`: data prevista a **14** dias **não** dispara; a **15** dispara (é "mais de N dias"). Data passada ou hoje: `None`. Regra inativa: `None`.

**Funções e tipos.**

| Item | Papel |
|---|---|
| `PoliticaDesconto(teto, degrau, teto_pct=None)` | `degrau > 0` e `teto >= 0`, senão `ValueError`. **M35:** `teto_pct` opcional (`Decimal`, `0 < pct <= 100`, senão `ValueError`); `teto_para(preco)` devolve o teto em reais ou, com `teto_pct` e preço, `preco * pct / 100` (2 casas, `ROUND_HALF_UP`) |
| `EstadoDesconto(liberado)` | imutável: cada liberação gera novo estado (guardado por lead na conversa) |
| `liberar_proximo(politica, estado, preco=None)` | `(novo_estado, total)` ou `TetoAtingido(total)`; o `preco` (M35) escolhe o teto em % |
| `decidir_pedido_desconto(politica, estado, pedido, preco=None)` | `DescontoLiberado(estado, total)`, `PassarAoVendedor(motivo, liberado)` (só `ACIMA_DO_TETO`) ou `AnotarBrinde(liberado)` |
| `PedidoCliente` | `MAIS_DESCONTO`, `BRINDE_OU_BENEFICIO` |
| `MotivoPassagem` | `ACIMA_DO_TETO` (`"acima_do_teto"`), `BRINDE_OU_BENEFICIO` (continua na enumeração, mas a decisão não o produz mais) |
| `RegraOportunidadeUnica(ativa, dias_minimos, valor, conta_no_teto=False)` | parâmetros validados (`dias_minimos >= 0`, `valor >= 0`) |
| `oportunidade_unica(data_prevista, hoje, regra)` | `Dinheiro` ou `None` |
| `negociado_no_teto(politica, estado, preco)` | O liberado na conversa limitado a `teto_para(preco)`: degraus liberados num aparelho caro não valem inteiros num mais barato (revisão do PR #410). A proposta mostra este valor como `negociado` |
| `desconto_total(politica, estado, oportunidade, regra, preco=None)` | `negociado_no_teto + oportunidade`; se `conta_no_teto=True` a soma é limitada ao teto (`teto_para(preco)` desde o M35), senão a oportunidade soma **por fora** do teto |
| `decidir_concorrente(nosso, deles, politica, estado)` (M35) | `NossoJaEMenor`, `CobrirComDesconto(estado, total, cobre)` ou `ConcorrenteAoVendedor(motivo)`; ver a seção 30 |

Premissa registrada no context.md: "data da compra" = quando o cliente **pretende** comprar.

### 4. Ficha de qualificação e trava de preço (`ficha.py`) — context.md §3.4

**Em linguagem leiga.** A ficha é o "formulário" que a IA preenche durante a conversa: aparelho desejado, troca (sim/não e estado do usado), data prevista da compra e forma de pagamento. **Preço só sai quando a ficha está completa.** A função `pendencias` devolve a lista do que falta, na ordem natural de pergunta (desde a spec 037, a data da compra antes da troca).

**Estrutura.** `Ficha` (imutável) agrega:

| Bloco | Campos (todos opcionais; `None` = ainda não informado) |
|---|---|
| `InteresseInformado` | `modelo`, `capacidade`, `cor` (opcional), `sku_estoque_confirmado`, `condicao` (novo/seminovo, opcional) |
| `tem_troca` | `None` = não perguntado; `True`/`False` |
| `UsadoInformado` | `modelo`, `capacidade`, `tela_danificada`, `traseira_danificada`, `carcaca_marcada`, `bateria_pct`, `camera_ok`, `outros_defeitos` (`None` = não perguntado, `()` = nenhum), `peca_trocada`, `avaliacao_na_loja` |
| `data_prevista_compra` | `date` |
| `PagamentoInformado` | `tipo` (`TipoPagamento`: pix, debito, credito, entrada_mais_credito), `parcelas`, `bandeira`, `entrada` |

**Regras da trava (`pendencias`).**

| Pendência (`Pendencia`) | Quando falta |
|---|---|
| `APARELHO_MODELO`, `APARELHO_CAPACIDADE` | modelo/capacidade do desejado ausentes |
| `ESTOQUE_CONFIRMADO` | sem `sku_estoque_confirmado` |
| `DATA_COMPRA` | sem data prevista (**spec 037:** vem antes da troca; os valores numéricos do enum não mudaram) |
| `TEM_TROCA` | `tem_troca is None` |
| `USADO_MODELO`, `USADO_CAPACIDADE`, `USADO_TELA`, `USADO_TRASEIRA`, `USADO_CARCACA`, `USADO_BATERIA` | só se `tem_troca is True` |
| `PAGAMENTO_TIPO` | sem tipo |
| `PAGAMENTO_PARCELAS` | tipo crédito ou entrada+crédito sem parcelas |
| `PAGAMENTO_BANDEIRA` | **nunca** (desde o M22 a bandeira não é exigida nem perguntada; o membro continua no enum para não quebrar leituras, mas `pendencias` não o devolve) |
| `PAGAMENTO_ENTRADA` | tipo entrada+crédito sem entrada |

`pode_passar_preco(ficha)` = `not pendencias(ficha)`.

**Casos de borda (testados em `test_ficha.py`).**

- "Sem troca" é resposta válida: com `tem_troca=False`, dados do usado já informados são **ignorados** e não geram pendência.
- Cor e `condicao` do desejado **não são obrigatórias**. Câmera, outros defeitos e peça trocada **nunca** geram pendência.
- Usado com `avaliacao_na_loja=True` **e** modelo informado dispensa as perguntas de estado (tela, traseira, carcaça, bateria): o valor sai na loja.
- `bateria_pct=0` e `entrada=0` contam como **informados** (a checagem é `is None`, não "falsy").
- Preencher campos nunca adiciona pendências (propriedade verificada com Hypothesis).
- Atualização imutável: `com_interesse(**)`, `com_usado(**)`, `com_pagamento(**)` e `com(tem_troca=, data_prevista_compra=)` devolvem nova ficha; `None` explícito apaga o campo; campo desconhecido levanta `TypeError`. O `com` usa a sentinela `...` (Ellipsis) para distinguir "não mexer" de "apagar".
- Serialização JSON-friendly: `para_dict()` / `de_dict()` (ida e volta sem perda; preserva a diferença entre `None` e `()`; `entrada` vira string; dict incompleto vira ficha parcial).

#### Formas de pagamento aceitas pela loja (`formas_pagamento.py`)

`FormasAceitas(pix, debito, credito, entrada_mais_credito)` diz quais `TipoPagamento` a loja aceita. `FormasAceitas.de(pix=, debito=, credito=, entrada_mais_cartao=)` aplica a regra "entrada + cartão parcela no crédito": `entrada_mais_credito = entrada_mais_cartao and credito`. A fonte única do "aceita entrada + cartão" é `RegrasPreco.aceita_entrada_mais_cartao`. `aceita(tipo)` e `tipos()` (ordem: Pix, débito, crédito, entrada+cartão). Padrão: tudo ligado, exceto entrada+cartão.

### 5. Kanban (`kanban.py`) — context.md §3.5

**Em linguagem leiga.** O quadro do painel tem cinco colunas. O lead anda sozinho para a direita conforme o que o código observa na conversa; **nunca anda sozinho para trás** e **nunca chega sozinho em "Venda fechada"** (só o vendedor marca).

| Etapa (`Etapa`) | Valor gravado em `leads.etapa` | Gatilho |
|---|---|---|
| Novo contato | `novo_contato` | primeira mensagem (estado inicial) |
| Interesse identificado | `interesse_identificado` | aparelho definido **e** estoque consultado |
| Interesse qualificado | `interesse_qualificado` | ficha completa (`pode_passar_preco`) **e** os dois fatos acima |
| Com o vendedor | `com_o_vendedor` | handoff realizado |
| Venda fechada | `venda_fechada` | só o vendedor, manualmente |

**Funções e tipos.**

| Item | Papel |
|---|---|
| `Etapa` (`StrEnum`) | `.ordem` (0..4) e `.nome_exibicao` ("Novo contato", ...) |
| `FatosDoLead` | `aparelho_definido`, `estoque_consultado`, `qualificado`, `handoff_realizado`, `venda_fechada` (**ignorado** no cálculo automático) |
| `calcular_etapa(atual, fatos)` | `max(atual, alvo)`: nunca regride, nunca fecha venda |
| `atualizar_etapa(atual, fatos, ator=SISTEMA)` | `(nova, EtapaMudou | None)`; evento só se mudou |
| `mover_manual(atual, destino, ator)` | `Etapa` ou `MovimentoInvalido(motivo)` |
| `mover_manual_com_evento(...)` | idem, mas devolve também o `EtapaMudou` |
| `Ator` | `IA`, `VENDEDOR`, `SISTEMA` |
| `EtapaMudou(de, para, ator, motivo)` | evento de domínio |

**Regras do movimento manual** (testes de `test_kanban.py`): só `Ator.VENDEDOR` move (IA/sistema recebem `MovimentoInvalido`); mover para a própria etapa é inválido; **sair** de `VENDA_FECHADA` é inválido (etapa final); o vendedor pode mover para frente ou para trás (ex.: `COM_O_VENDEDOR -> NOVO_CONTATO` é válido) e pode marcar `VENDA_FECHADA`.

```mermaid
stateDiagram-v2
    [*] --> NOVO_CONTATO: primeira mensagem
    NOVO_CONTATO --> INTERESSE_IDENTIFICADO: aparelho definido e estoque consultado
    NOVO_CONTATO --> INTERESSE_QUALIFICADO: ficha completa (com os fatos acima)
    INTERESSE_IDENTIFICADO --> INTERESSE_QUALIFICADO: ficha completa (pode_passar_preco)
    NOVO_CONTATO --> COM_O_VENDEDOR: handoff
    INTERESSE_IDENTIFICADO --> COM_O_VENDEDOR: handoff
    INTERESSE_QUALIFICADO --> COM_O_VENDEDOR: handoff
    COM_O_VENDEDOR --> VENDA_FECHADA: vendedor marca (manual)
    INTERESSE_QUALIFICADO --> VENDA_FECHADA: vendedor marca (manual)
    COM_O_VENDEDOR --> NOVO_CONTATO: vendedor move para tras (manual)
    VENDA_FECHADA --> [*]: etapa final (sem saida)
```

Legenda: as transições "automáticas" (primeiras linhas) são as de `calcular_etapa`/`atualizar_etapa` (só para frente); as marcadas "manual" são de `mover_manual` (apenas `Ator.VENDEDOR`). Pelo movimento manual o vendedor pode ir de qualquer etapa para qualquer outra diferente, exceto saindo de `VENDA_FECHADA`; o diagrama mostra só os casos principais.

### 6. Estoque, oferta e parser de SKU

#### `estoque.py`

- `ItemEstoque` (imutável): `sku`, `modelo`, `capacidade`, `cor`, `condicao` (`Condicao.NOVO|SEMINOVO`), `preco_pix`, `quantidade`, `bateria_pct`, `desatualizado`. Validações: quantidade >= 0; `bateria_pct` só para seminovo e dentro de 0..100 (`ValueError`). `disponivel` = `quantidade > 0`. `desatualizado` é marcado pelo decorator de resiliência quando o dado veio de cache/fallback (ver [estoque-erp.md](estoque-erp.md)).
- `MapeamentoSku`: traduz um SKU externo do ERP para `(modelo, capacidade, cor, condicao)`.
- `filtrar(itens, modelo, capacidade=None, cor=None)`: só itens **disponíveis** do modelo; cor ignora acento e caixa e exclui item sem cor quando a cor é filtrada; preserva a ordem.
- `resolver_modelo(texto, modelos_do_estoque)`: iPhone conhecido vale sempre (mesmo sem estoque, `ModeloResolvido`). Outro texto casa com os modelos do estoque, com ou sem a marca na frente; **nome exato** tem prioridade sobre **começo do nome**; mais de um candidato -> `ModeloAmbiguo(candidatos)` (o cliente escolhe); nenhum -> `ModeloForaDoEstoque`. **Spec 060:** texto que é só a marca (`so_marca`: "iPhone", "um iphone", "celular Samsung") casa com **todos** os modelos dela no estoque (1 modelo: resolvido; 2 ou mais: `ModeloAmbiguo`; nenhum: `ModeloForaDoEstoque`); ver a seção 44. **Spec 062:** o `so_marca` é checado **antes** do iPhone conhecido (senão "iPhone seminovo" virava o iPhone SE) e `_chaves` aceita o nome sem a marca que ele já traz ("Redmi" casa com "Xiaomi Redmi Note 13").

#### `oferta.py` — "esse item do ERP pode ir ao agente?"

`motivo_nao_ofertavel(...)` recebe tipos primitivos (o adaptador traduz o item cru) e devolve o **primeiro** `MotivoDescarte` aplicável, ou `None` se o item é ofertável. Ordem de avaliação: `NAO_E_CELULAR`, `INDISPONIVEL`, `SEM_QUANTIDADE` (<= 0), `SEM_MODELO` (vazio ou só espaços), `MARCA_NAO_IDENTIFICADA`, `SEM_CAPACIDADE`, `ESTADO_NAO_INFORMADO`, `SEM_PRECO`. O enum ainda tem `ITEM_MALFORMADO` e `SKU_DUPLICADO` (este "vale o primeiro" e não é decidido por esta função; é usado pelo adaptador/relatório).

Exemplo (teste): preço **R$ 0,01 conta como "sem preço"** (ERPs usam 0,01 para "ainda não precificado"; constante `PRECO_MINIMO_OFERTAVEL`), R$ 0,02 já é ofertável. Item que não é celular prevalece sobre todos os outros defeitos.

#### `parser_sku.py` — parser da descrição do ERP

`interpretar_descricao("IPH 15 PRO 256 TIT NAT")` devolve `SugestaoMapeamento(modelo, capacidade, cor, condicao, bateria_pct, confianca)` ou `None` (não é iPhone, ex.: acessório). Heurística pura:

- Descarta se alguma palavra é acessório (`CAPA`, `CARREGADOR`, `PELICULA`, `AIRPODS`, `WATCH`...).
- Exige prefixo `IPHONE`/`IPH`/`IP` (com `APPLE` opcional) e então modelo (`15`, `16E`, `XR`, `XS MAX`, `AIR`...) e sufixo (`PRO`, `PRO MAX`/`PM`, `PLUS`, `MINI`).
- Capacidade: primeiro número que seja uma capacidade válida (16, 32, 64, 128, 256, 512, 1024; `1T`/`1TB` = 1024). Cor: dicionário de cores comerciais ("TIT NAT" -> Titânio Natural, "MEIA-NOITE", "PRETO ESPACIAL"...).
- Condição: `SEMINOVO` se aparecer `SEMINOVO` ou `SN`, senão `NOVO`. `BAT 87` -> `bateria_pct=87` **só para seminovo**; `BAT 150` é ignorado.
- **Confiança ALTA** apenas se modelo é conhecido **e** capacidade **e** cor foram identificadas; senão `BAIXA` (ex.: `"IPH 15 128"` sem cor). O adaptador só usa o parser como fallback com confiança alta; com baixa vira apenas sugestão no onboarding.
- O teste valida o parser contra **todo** o seed do ERP simulado (`services/erp-mock/app/dados/produtos.json`, 39 SKUs de iPhone + acessórios).

### 7. Distribuição de leads entre vendedores (`distribuicao.py`)

**Em linguagem leiga.** A loja define uma porcentagem por vendedor (ex.: 50/30/20). O próximo cliente vai para quem está **mais abaixo da sua cota** naquele momento.

**Algoritmo (déficit).** Elegível = ativo, disponível e `peso > 0`. `peso_alvo = peso / soma dos pesos dos elegíveis` (os pesos não precisam somar 100); `participação = atribuídos / total atribuído entre os elegíveis`. Vence o maior `peso_alvo - participação`; a comparação é feita **sem divisão** (multiplica por `soma * total`), logo é exata. Desempate: maior peso e depois menor `id`. A ordem da lista de candidatos não influencia.

**Exemplos (`test_distribuicao.py`).** 1.000 leads com pesos 50/30/20 -> exatamente 500/300/200; primeiro lead vai para o maior peso; inativo ou indisponível nunca recebe e **a contagem dele não distorce** a proporção dos demais; vendedor novo (ausente do mapa) conta 0; mudar o peso afeta só os próximos leads.

**Tipos.** `Candidato(id, peso, ativo, disponivel)` (`.elegivel`), `escolher_vendedor(candidatos, atribuidos) -> UUID | SemVendedorDisponivel(motivo)`. `MotivoSemVendedor`: `SEM_CANDIDATOS`, `NENHUM_ATIVO_DISPONIVEL`, `PESOS_ZERADOS`. A **janela** de contagem (`atribuidos`) é definida pela camada de aplicação (ver [atendimento-handoff.md](atendimento-handoff.md)).

### 8. Follow-up automático (`followup.py`)

**Em linguagem leiga.** Se o cliente parou de responder, a IA pode mandar lembretes educados, mas só em horário comercial, poucas vezes e só enquanto o lead é "da IA". O código decide **quem** recebe e **quando**; o LLM só redige o texto.

`decidir_followup(config, fatos, agora)` devolve `DecisaoFollowup(enviar, motivo, tentativa)`. Ordem das checagens (a primeira que barrar define o `MotivoEspera`):

| # | Condição | Motivo |
|---|---|---|
| 1 | `config.ligado` é falso | `DESLIGADO` |
| 2 | dono da conversa não é a IA | `DONO_VENDEDOR` |
| 3 | etapa sem horas configuradas | `ETAPA_NAO_CONFIGURADA` |
| 4 | última mensagem foi do cliente | `AGUARDANDO_IA` |
| 5 | `tentativas >= max_tentativas` | `MAXIMO_DE_TENTATIVAS` |
| 6 | parado há mais de `max_dias_parado` | `ABANDONADO` |
| 7 | parado há menos que as horas da etapa | `AINDA_NAO_PARADO` |
| 8 | último follow-up há menos de `intervalo_horas` | `INTERVALO` |
| 9 | fora do horário comercial | `FORA_DO_HORARIO` |
| - | tudo certo | `enviar=True`, `tentativa = tentativas + 1` |

**Exemplos (testes).** Etapa qualificada com 2 h configuradas: parado 3 h recebe; parado 1h59 espera; parado **exatamente** 2 h recebe. Segunda tentativa só depois de 24 h do primeiro follow-up (23 h espera). Meio-dia de São Paulo (15:00 UTC) está dentro; 19:00 BRT espera; 07:00 BRT espera e às 09:00 envia (início inclusivo, fim exclusivo: 18:00 já é fora).

**Config (`ConfigFollowup`).** `ligado` (padrão `False`), `horas_por_etapa` (só `NOVO_CONTATO`, `INTERESSE_IDENTIFICADO`, `INTERESSE_QUALIFICADO`; `COM_O_VENDEDOR`/`VENDA_FECHADA` levantam `ConfigFollowupInvalida`; horas >= 1), `max_tentativas` (1..5, padrão 2), `intervalo_horas` (>= 1, padrão 24), `hora_inicio`/`hora_fim` (padrão 09:00-18:00, início < fim), `max_dias_parado` (>= 1, padrão 7), `retorno_ia_minutos` (M21: `None` ou de `RETORNO_IA_MIN_MINUTOS` 2 a `RETORNO_IA_MAX_MINUTOS` 60, padrão `RETORNO_IA_PADRAO_MINUTOS` 5; fora disso `ConfigFollowupInvalida("retorno_ia_minutos", ...)`; `None` = a IA nunca volta sozinha; **não** depende de `ligado`: vale mesmo com o follow-up desligado). `ConfigFollowup.padrao()`: desligada; ao ligar, qualificado em 2 h e identificado em 24 h. `ConfigFollowupInvalida` carrega `campo` e `mensagem` (usado pelo painel/API).

**Detalhes.** `agora` precisa ter fuso (naive levanta `ValueError`). O horário usa o fuso fixo `FUSO_LOJA` = UTC-3 (sem DST desde 2019). `FatosFollowup.tentativas` conta os follow-ups enviados **depois** da última mensagem do cliente: quando ele responde, o ciclo recomeça.

### 9. Métricas (`metricas.py`)

Funções puras usadas pelo painel de desempenho (ver [painel-api.md](painel-api.md) e [../desempenho.md](../desempenho.md)).

| Item | Regra |
|---|---|
| `Periodo(de, ate)` | intervalo de dias com os dois extremos **incluídos**, no fuso de São Paulo (UTC-3 fixo, nome `America/Sao_Paulo`); `de > ate` levanta `ValueError`. `.dias`, `.inicio` (00:00 de `de`), `.fim_exclusivo` (00:00 do dia seguinte a `ate`), `.listar_dias()`, `.anterior()` (mesmo tamanho, termina na véspera). Ex.: 2026-11-09 em São Paulo começa em 03:00 UTC |
| `razao(num, den)` | `None` quando `den == 0` (nunca inventa zero) |
| `variacao_pct(atual, anterior)` | 1 casa, `ROUND_HALF_UP`. 150 contra 100 = `50.0`; 1 contra 3 = `-66.7`; zero contra zero = `0.0`; `anterior == 0` e `atual != 0` = `None`; falta um lado = `None` |
| `taxa_cache(entrada, cache_leitura, cache_escrita)` | `lido / (entrada + lido + escrito)`. 500/9000/500 = `0.9`; tudo zero = `None` |
| `MotivoHandoff` + `classificar_motivo_handoff(texto)` | classifica o motivo gravado no handoff. Motivos do sistema são exatos (`acordo_fechado`, `falha_llm`, `consulta_falhou`, `midia_nao_suportada` e `turno_falhou` (todos em `FALHA_TECNICA`), `negociacao`); o resto é texto livre da IA reconhecido por trechos (`pediu`, `falar com`, `atendente`, `humano`, `pessoa`...) -> `PEDIDO_CLIENTE`; senão `OUTROS` |

### 10. Preços por modelo de LLM (`precos.py`)

`PRECOS` mapeia o nome do modelo para `Preco(entrada, saida, cache_leitura, cache_escrita)` em **US$ por milhão de tokens**. Modelos cadastrados: `claude-sonnet-5-5` (2,00 / 10,00 / 0,10 / 2,50), `claude-haiku-5-5` (0,10 / 0,50 / 0,01 / 0,125), `gpt-6-luna` (0,10 / 0,50 / 0,01 / 0,125), `gpt-5.4-mini`, `gpt-4.1-mini`, `gpt-4o-mini` (os da OpenAI não cobram escrita de cache).

- `custo_de_tokens(preco, entrada, saida, cache_leitura, cache_escrita)` soma as quatro parcelas e divide por 1.000.000, em `Decimal`, **sem arredondar** (só na apresentação).
- `custo_usd(modelo, ...)` devolve `None` se o modelo não tem preço (nunca inventa).
- Exemplos: `1.000.000 entrada + 100.000 saída + 2.000.000 cache lido + 400.000 cache escrito` no Sonnet = `2,00 + 1,00 + 0,20 + 1,00 = US$ 4,20`; `489/174/10.764/885` tokens = `US$ 0,0060069`.

Usado por `backend/app/application/metricas.py` (custo por conversa); ver também [../custos.md](../custos.md).

### 11. Chave Pix da loja (`chave_pix.py`)

`montar_chave_pix(tipo, chave, favorecido)` valida e **normaliza**, devolvendo `ChavePix(tipo, chave, favorecido)` ou levantando `ChavePixInvalida` com **todos** os erros por campo de uma vez (`.erros` = tuplas `(campo, mensagem)`).

| Tipo (`TipoChavePix`) | Validação | Normalização (exemplo dos testes) |
|---|---|---|
| `cpf` | 11 dígitos, dígitos verificadores, rejeita repetidos (`111.111.111-11`) | `529.982.247-25` -> `52998224725` |
| `cnpj` | 14 caracteres, DV; **aceita CNPJ alfanumérico** (letras A..Z valem `ord - 48`) | só os caracteres da chave, maiúsculas |
| `email` | regex simples, até 77 caracteres | minúsculas (`Pix@LojaDemo.Exemplo` -> `pix@lojademo.exemplo`) |
| `telefone` | DDD válido (sem zero), celular (9 + 8 dígitos) ou fixo (8 dígitos começando em 2-5); `+` só com `55` | `(11) 91234-5678` e `5511912345678` -> `+5511912345678`; fixo `(11) 3123-4567` -> `+551131234567` |
| `aleatoria` | UUID 8-4-4-4-12 | minúsculas |

Favorecido é obrigatório (aparado) e tem no máximo 100 caracteres. Tipo desconhecido gera erro no campo `tipo`. Os testes garantem que uma chave não é "confundida" entre tipos. Usado pela validação de config da loja (`application/config/validacao.py`).

### 12. Conexão com o ERP (`conexao_erp.py`)

`ConexaoErp(loja_id, system_unit_id, filtro_loja, ativo, intervalo_min, exportar_handoff, provedor, ultima_sincronizacao_em, ultimo_status, ultimo_relatorio, usar_taxas_erp, taxas_do_erp, taxas_sincronizadas_em, taxas_avisos)` descreve a que unidade do Mercado Phone a loja aponta e como sincroniza. **A chave de acesso não faz parte do domínio** (fica no ambiente do servidor; uma chave pode cobrir várias unidades).

Validações (`ConexaoErpInvalida(campo, mensagem)`): provedor só `mercadophone`; `system_unit_id > 0`; `intervalo_min` entre **5 e 1440** (padrão 15). `filtro_loja` vazio ou só espaços vira `None`; o texto é aparado.

Os quatro campos de taxas (spec 038) são estado, não validação: `usar_taxas_erp` (padrão `True`: a loja aceita que as taxas venham do ERP), `taxas_do_erp` (a tabela atual foi gravada pela leitura do ERP), `taxas_sincronizadas_em` e `taxas_avisos` (tupla de textos). Quem os preenche é `SincronizarTaxasErp`; o domínio de pagamento (`pagamento.py`) **não muda**: só recebe a `TabelaTaxas` de sempre. A função pura `montar_taxas_erp` (módulo `taxas_erp.py`) e a tabela de regras estão em [estoque-erp.md](estoque-erp.md#11-taxas-da-maquininha-vindas-do-erp-spec-038).

`sincronizacao_vencida(conexao, agora, tolerancia_s=60)`: verdadeiro se nunca sincronizou, ou se passou `intervalo_min - tolerancia`. A tolerância existe porque o cron roda de 5 em 5 minutos e a rodada anterior leva segundos: com intervalo 15, 14 min já está vencida, 10 min não; 14min50s também vence (o próximo tick não pode ser pulado). Detalhes da integração: [estoque-erp.md](estoque-erp.md) e [../mercadophone.md](../mercadophone.md).

### 13. Perguntas do cliente e FAQ (`intencoes.py`)

**Visão leiga:** antes de o modelo responder, o código lê a mensagem do cliente e anota o que ele quer saber (horário de um dia, endereço, garantia, entrega, nota fiscal, moeda, brinde, desconto, preço, troca, juros, débito, pagamento dividido). Os seis primeiros (`FAQ`: horário, endereço, garantia, entrega, nota fiscal e moeda) o código responde sozinho com os dados da loja, então o modelo não inventa. Juros, débito e pagamento dividido não têm texto fixo: a conta sai da ferramenta `consultar_preco`.

`extrair_perguntas(texto) -> list[Pergunta]` devolve as perguntas na ordem em que aparecem, sem repetição (`Pergunta(tipo, dia, trecho)`; `TipoPergunta`: `horario_dia`, `endereco`, `garantia`, `entrega`, `brinde`, `desconto`, `preco`, `troca` e, desde o M23, `nota_fiscal`, `juros`, `debito`, `moeda`, `pagamento_misto`, além de `outra`). Só conta frase com jeito de pergunta (`?` ou palavra de pergunta, `_RE_CUE`): "não tenho troca, compro hoje" não é pergunta. **Exceção** (`_RE_VIR_BUSCAR`, `backend/app/domain/intencoes.py:108`): o plano de vir à loja num dia ("quero buscar no domingo", "vou retirar amanhã", "passo na loja sábado") vira `HORARIO_DIA` daquele dia **mesmo sem `?`**, porque se a loja não abre nesse dia o cliente precisa saber. Quem consome é `application/agente/turno/perguntas.py`.

**M27 (spec 015).** Dois tipos novos em `TipoPergunta`: `VALOR_TROCA` ("quanto vale o meu", "quanto dá no meu", "quanto pega o meu ...", "meu ... vale"; `_RE_TIPOS`) e `FOTO` ("foto", "fotinha", "imagem"). `VALOR_TROCA` suprime o `PRECO` na mesma frase (como débito, juros, misto e desconto: o preço do aparelho não é o que ele quer), e `_RE_CUE` passou a aceitar "manda/mande/mostra/mostre/envia/envie", "quero ver" e "queria ver" ("manda foto do desert" é pergunta). Quem usa: `turno/perguntas.py` (instruções de ferramenta) e `ferramentas/foto.py` (`_cliente_pediu_foto`); ver [agente.md](agente.md).

**M23 (spec 011).**

- **Tipos novos e como saem do texto** (`_RE_TIPOS`, sobre texto sem acento): `NOTA_FISCAL` ("nota fiscal", "nf-e", "cupom fiscal", "emitem nota"), `JUROS` ("juros", "acréscimo", "taxa do cartão/crédito/parcelas/maquininha"), `DEBITO` ("débito"), `MOEDA` ("dólar", "guarani", "pesos", "euro", "moeda estrangeira", "peso argentino/chileno/uruguaio") e `PAGAMENTO_MISTO` ("metade no pix", "parte no pix, parte no cartão", "entrada no pix e o resto no cartão", "dividir entre pix e cartão").
- **Duas exceções para não confundir**: com `DEBITO`, `JUROS` ou `PAGAMENTO_MISTO` na mesma frase, o `PRECO` não sai (a pergunta de pagamento já manda chamar `consultar_preco`); e "desconto no débito" **não** vira `DESCONTO` (é pergunta da regra do débito, não pedido de negociação).
- **`responder_faq(pergunta, perfil, hoje=, condicao=)`** ganhou a `condicao` (novo/seminovo da conversa). `PerfilFaq` ganhou `nota_fiscal`, `nota_fiscal_observacao`, `garantia_novo`, `garantia_seminovo` e `moedas`.
  - **Garantia** (`garantias_da_loja`, também usada pelo prompt): com a condição conhecida, o texto do tipo; campo do tipo vazio usa o texto antigo `garantia`; sem a condição (None), as duas, juntas num só texto se os dois valem o antigo. Rótulos: `Garantia`, `Garantia do novo`, `Garantia do seminovo`. Nada cadastrado devolve `None` (o vendedor confirma).
  - **Nota fiscal**: "Sim, emitimos nota fiscal." ou "Não emitimos nota fiscal.", mais a observação; `nota_fiscal` nulo devolve `None`.
  - **Moeda**: "Aceitamos real, dólar e guarani; a cotação é a do dia, na loja." ou "Aceitamos só real." Nunca converte valor.
- **`resposta_cobre`** (o texto do modelo já traz a resposta?) ganhou os casos de garantia por tipo (compara as palavras do texto sem o rótulo), nota fiscal (menciona "nota"/"nf" e a negação bate com o cadastro) e moeda (cita todas as moedas aceitas, ou "só real"/"não aceitamos" quando não há extras).

- **Spec 053 (horário em frase).** `responder_faq` do `HORARIO_DIA` passou a ler também `PerfilFaq.horario_observacao` (propriedade nova do protocolo). Com a grade canônica (`GradeLoja.de_mapa` entende o mapa), o horário geral sai em frase legível, `Nosso horário: Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados: fechado.` (`texto_do_horario` mais a observação), e o de um dia diz `No sábado nosso horário é das 9h às 13h.` (`faixa_legivel`; dia fechado continua `a loja não abre`). Texto livre que a loja ainda não refez continua como antes (`seg: 9h-18h, sab: 9h-13h.`), só ganhando a observação no fim, se houver. `resposta_cobre` não mudou: continua conferindo as horas citadas.

### 14. Recomendação por orçamento e vocativo (`recomendacao.py`, `registro.py`)

**Visão leiga:** se o cliente diz quanto quer gastar, o código escolhe o aparelho que mais aproveita esse valor e mais duas opções: uma um pouco acima (passa do orçamento em no máximo 15%) e uma um pouco abaixo. E se o cliente chama o atendente de "irmão" ou "mano", a IA passa a chamá-lo assim também, em 1 de cada 3 respostas e alternando gírias parecidas.

- `parse_orcamento` aceita "até 2.500", "2,5 mil", "3k"; abaixo de R$ 100 é erro (`ORCAMENTO_MINIMO`).
- `recomendar(itens, orcamento_max, uso, condicao, marca=None, pediu_barato=False) -> Recomendacao | None` (os itens já vêm com o preço à vista no Pix; `marca` e `pediu_barato` são do M35, ver a seção 30):
  - **principal**: o de maior preço dentro do orçamento; empate: o modelo mais novo (`_chave_principal`), depois o novo. Uso `fotos` prefere 128 GB ou mais (`CAPACIDADE_MINIMA_FOTOS`); "presente" não filtra mais só novos.
  - **acima** (mudou no M23): só existe como **degrau real** do principal, ou seja, o mesmo aparelho com a capacidade seguinte ou o modelo logo acima da mesma linha (o mais barato dos dois), até `ACIMA_DO_ORCAMENTO_MAX_PCT` (15%) além do orçamento (`_degrau_real_acima`, que ignora o limite de 25% do upsell: `limitar_upsell=False`). Sem degrau, fica vazio: acabou o "qualquer aparelho mais caro" que sugeria geração anterior como passo acima, e `_MOTIVO_ACIMA_GERAL` deixou de existir; o motivo vem do degrau (`Upsell`). **abaixo**: o vizinho de preço logo abaixo (`_mais_barato_proximo`). Cada opção é um aparelho diferente (modelo, capacidade e condição; a cor não conta). Os motivos são ligados ao uso (`_MOTIVO_PRINCIPAL`, `_MOTIVO_ABAIXO`).
  - Nada dentro do orçamento: o principal é o mais barato do estoque, `acima_do_orcamento=True`, sem alternativas.
- `teto_da_busca(orcamento)` = orçamento × 1,15: o limite da busca de estoque, para a opção "um pouco acima" continuar aparecendo.
- `candidato_de_upgrade` (depois da ficha) não mudou; `UPSELL_MAX_PCT` (25%) vale só para ele. `Upsell` continua existindo para esse caso.
- `registro.vocativo(texto)`: acha o vocativo (`_VOCATIVOS`: irmão, irmã, mano, mana, parceiro/a, parça, brother, bro, amigo/a, chefe, patrão/patroa) logo depois de uma saudação ou no fim da frase; ignora "pro meu irmão" (`_ANTES_DE_PESSOA`). `linha_de_registro(..., vocativo=)` recebe um `VocativoDaResposta(palavra)` (não mais a string) e só o usa para registro informal ou gíria e sem `tratamento`.
- **Frequência do vocativo**: `vocativo_da_resposta(vocativo, indice)` devolve a palavra só quando `indice % RESPOSTAS_POR_VOCATIVO == 0` (3), senão `None`; a palavra alterna pela família de gírias parecidas (`_FAMILIAS_VOCATIVO`, `_FAMILIA_DA_PALAVRA`; a palavra do cliente vem primeiro e "cara" só aparece na saída). `VocativoDaResposta(palavra)` diz "o cliente tem vocativo; esta é a palavra da vez (ou nenhuma)". Com palavra, a nota pede "chame-o de '<palavra>' uma vez"; com `None`, pede para não usar apelido. As linhas base de gíria e informal (`_BASE_REGISTRO`) agora também pedem para variar o começo da resposta. Quem guarda o índice é `EstadoAtendimento.respostas_com_vocativo` (ver [agente.md](agente.md)).

### 15. Evidência: só grava o que o cliente disse (`evidencia.py`)

**Visão leiga:** o modelo de IA às vezes "adivinha" respostas que o cliente não deu (no teste manual de 2026-12-01, com "quero o cinza" a IA gravou que havia troca e perguntou o modelo do usado). Este arquivo é o **fiscal**: antes de um campo novo entrar na ficha, o código confere se o cliente falou do assunto ou se a IA acabou de perguntar sobre ele. Sem prova, o campo fica vazio e a pergunta é refeita.

Funções puras sobre texto (sem acento e sem caixa, `_normalizar`), em `backend/app/domain/evidencia.py`:

| Item | O que faz |
|---|---|
| `Assunto` (`StrEnum`) | `troca`, `data`, `pagamento`, `parcelas`, `bandeira`, `entrada`. O `.value` é o que vai gravado em `EstadoAtendimento.assuntos_perguntados` |
| `fala_cita(assunto, fala)` | A fala do cliente toca no assunto? Usa `_NA_FALA` (regex por assunto: "compro hoje", "dia 15", "sábado" para `data`; "pix", "12x", "à vista" para `pagamento`; "visa", "master" para `bandeira`; "entrada", "sinal" para `entrada`; "troc", "usad", "pra dar" para `troca`). "Quero o cinza" não cita nenhum |
| `assuntos_perguntados(resposta)` | Os assuntos das frases terminadas em `?` da resposta da IA (`_FRASE`, `_NA_PERGUNTA`): "quando", "como vai pagar", "em quantas vezes", "qual a bandeira", "qual o valor da entrada", "troca/usado". Só frases com `?` contam: o cliente vai responder a elas |
| `afirma_troca(fala, *, perguntou)` | O cliente disse que **tem** aparelho para a troca? Negativa ("não tenho", "sem troca") nunca conta (`_NEGA_TROCA`). Vale se citou a troca, se disse "tenho um iPhone..." (`_TENHO_APARELHO`) ou, quando a IA perguntou da troca (`perguntou=True`), se respondeu "sim"/"tenho"/"pode ser" ou o próprio aparelho (`_AFIRMA`, `_APARELHO`). **Spec 076:** com `perguntou=True` também vale a fala que é inteira um "sim" (`afirmacao_curta(fala, com_elogio=False)`: "serve", "blz", "demorou"); um elogio sozinho ("top", "legal") não afirma a troca (seção 52) |
| `ParteUsado` (`StrEnum`, spec 071) | `tela`, `traseira`, `carcaca`, `bateria`, `camera`, `peca`: as partes do aparelho usado que `registrar_usado` grava |
| `partes_citadas(texto)` (spec 071) | As partes que o texto cita, sem acento e sem caixa (`_PARTES`): "tela"/"frente"/"display"; "traseira"/"traseiro"/"vidro de trás"/"atrás"; "carcaça"/"lateral"/"arranhão"/"amassado"/"marca de uso"; "bateria"/"87%"/"saúde"; "câmera"; "peça"/"trocada"/"original". Devolve `frozenset[ParteUsado]` |
| `afirma_sem_avarias(fala)` (spec 071) | Fala genérica de aparelho sem nada ("perfeito", "sem nada", "tudo ok/certo", "intacto", "zerado", "impecável", "nenhum risco/defeito", "sem arranhão/trincado/marca/amassado/dano", "defeito nenhum"). Negada ("não tá perfeito", `_NEGA_SEM_AVARIAS`) é falso. Só prova tela, traseira e carcaça sem danos, na aplicação |

Quem usa (a decisão de gravar é da aplicação, o domínio só diz se há prova): `application/agente/ferramentas/usado.py` (`registrar_usado`), `compra.py` (`registrar_compra`) e `processar_conversa.py` (`_marcar_perguntas`). O fluxo completo e as respostas ao modelo estão em [agente.md](agente.md), seção "Só grava o que o cliente disse".

Interesse (modelo, capacidade, cor) **não** passa por este fiscal: o estoque confirma o item e o "tanto faz" tem regra própria.

### 16. Elogio da escolha (`elogio.py`)

> **Removido no M29 (spec 017).** `domain/elogio.py`, o gancho `turno/aprovacao.py` e o teste `test_elogio.py` não existem mais: o elogio da escolha voltou para o prompt (seção "Estilo da conversa"), onde a IA o escreve com palavras variadas. O texto abaixo é só histórico; ver [agente.md](agente.md#fala-natural-estilo-da-ia-cores-certas-e-reescrita-m29-spec-017).

**Visão leiga:** o método de vendas pede aprovar a escolha do cliente com um elogio que seja verdade. Este arquivo monta essa frase a partir do que o aparelho tem de fato (bateria alta, bastante espaço, ser novo ou a cor) e reconhece se a IA já elogiou, para não repetir.

Funções puras, sem IO (`backend/app/domain/elogio.py`; o gancho que as usa é `application/agente/turno/aprovacao.py`, ver [agente.md](agente.md#elogio-da-escolha-gancho-aprovacao-111)):

| Item | O que faz |
|---|---|
| `BATERIA_BOA` (90), `CAPACIDADE_GRANDE_GB` (256) | Limiares dos atributos |
| `aprova_a_escolha(texto)` | O texto já aprova ("boa/ótima/excelente/bela/grande/linda escolha", "escolha certa", "acertou", "mandou bem", "curti", "boa pedida")? Sem acento e sem caixa. Desde o M20 também vale o elogio a um atributo (`_APROVA_ATRIBUTO`: cor, câmera, bateria, tela, armazenamento, memória, desempenho, design, acabamento ou visual, até 3 palavras antes de um adjetivo como "elegante", "linda", "excelente": "a cor é muito elegante") e "ótima/excelente/bela/linda/boa opção/unidade" ou "ótimo/excelente/belo/lindo aparelho/modelo/produto". "Boa opção de parcelamento" não vale |
| `elogio_do_item(*, capacidade_gb, condicao, bateria_pct, cor, leve=False)` | Atributo, na ordem: seminovo com bateria ≥ 90% ("a bateria em 94% está ótima"), ≥ 256GB ("os 256GB dão espaço de sobra"), novo ("ele é novo, sem uso nenhum"), a cor. Normal: "Ótima escolha: <atributo>." Leve (`leve=True`, cliente informal ou gíria): "Boa escolha! <Atributo>." Sem atributo: "Ótima escolha!" / "Boa escolha!" |

Na linha de registro (`registro._BASE_REGISTRO`), informal e gíria agora trazem exemplos ("pra", "tá", "beleza"; "show" no informal, "fechou" na gíria) e o que evitar ("Olá", "disponível", "gostaria", frases de formulário); a gíria ainda pede para repetir as palavras do cliente.

### 17. Onboarding guiado e liberação do agente (`onboarding.py`)

**Visão leiga:** é o "regulamento da porta da loja". Decide se a IA já pode falar com clientes reais (só depois que a equipe libera), quais abas do onboarding estão prontas, o que ainda falta para o dono poder enviar e quem pode mexer nas respostas. A tela só mostra o que estas funções dizem.

| Item | O que faz |
|---|---|
| `SituacaoAgente` | `aguardando_onboarding`, `aguardando_liberacao`, `liberado`, `suspenso` (bate com o CHECK de `lojas.situacao_agente`) |
| `Aba`, `ABAS_OPCIONAIS`, `ABAS_OBRIGATORIAS`, `ROTULOS_ABA` | As 11 abas na ordem de exibição (`atendimento` fica entre `whatsapp` e `revisao`); desde a spec 061 nenhuma aba pode ficar "para a reunião" (`ABAS_ADIAVEIS` saiu); `atendimento` é opcional (`ABAS_OPCIONAIS`): nunca é pendência nem conta no progresso |
| `RespostasNegocio` + enums (`FaixaAtendimentos`, `FaixaVendedores`, `Condicao`, `Marca`, `FaixaTicket`, `Erp`, `CanalAtendimento`, `Objetivo`) | As 11 respostas de "Sobre o seu negócio", todas opcionais (salvar parcial vale). Atenção: `onboarding.Condicao` (`novos`/`seminovos`/`ambos`) **não** é o `estoque.Condicao` (`novo`/`seminovo`) |
| `validar_respostas`, `faltantes_negocio` | Coerência (`erp_outro` obrigatório com ERP "outro", textos até 100 e 500 caracteres) e rótulos das perguntas sem resposta (`desafio` é opcional) |
| `FatosOnboarding`, `avaliar_abas` -> `EstadoAba` | Com o checklist da configuração, as respostas, o WhatsApp (`None` = não deu para consultar) e a situação, devolve `completa` e `pendencias` de cada aba (spec 061: `EstadoAba` perdeu `adiada` e `adiavel`, e `FatosOnboarding` perdeu `adiadas`; `completa = not pendencias`, só os dados contam). As pendências do WhatsApp são `PENDENCIA_WHATSAPP_DESCONECTADO` ("conecte o número da loja") e `PENDENCIA_WHATSAPP_SEM_CONSULTA`. `FatosOnboarding.perfil_atendimento_enviado` alimenta a aba opcional `atendimento` |
| `pendencias_envio` | Uma frase por pendência com o nome da aba na frente (`"Taxas: preencha as taxas do cartão"`) |
| `enviar`, `liberar`, `suspender` | Transições; erros tipados `OnboardingIncompleto(pendencias)`, `TransicaoInvalida(situacao, acao)`, `LiberacaoSemEnvio` |
| `ia_pode_responder(situacao, e_simulador=, pausada=False)` | O simulador responde sempre; senão, `pausada` (o dono desligou a IA em Ajustes, `lojas.ia_pausada`, spec 044) cala; senão só `situacao is LIBERADO`: a regra que a trava `GuardaLiberacao` aplica |
| `negocio_editavel` | A aba "Sobre o seu negócio" só edita em `aguardando_onboarding` e `aguardando_liberacao` |

Quem usa: `application/onboarding/`, adaptadores `db/onboarding.py` e `inbound/http/{onboarding,schemas_onboarding}.py`, `application/auth` (`situacao_agente` na identidade) e `scripts/liberar_loja.py`. Fluxos, rotas e pegadinhas em [onboarding.md](onboarding.md).

### 18. Perfil de atendimento, palavrões e estilo do turno (`perfil_atendimento.py`, `palavroes.py`, `estilo.py`)

**Visão leiga:** é o "manual de sotaque" da loja. O dono escolhe como a equipe fala (formal ou descontraído, com ou sem emoji, direto ou consultivo, diferenciais, expressões, cumprimentos, despedidas, frases) e se a IA **acompanha o jeito de cada cliente** (rapport). O domínio decide o que pode entrar no prompt, **exige o aceite do dono** para a versão valer (desde a spec 045 ela vale na hora, sem teste) e, a cada resposta, **qual estilo vale**: o do cliente ou o da loja. A LLM só recebe a linha pronta; filtros, limites, decisões e transições são código.

| Item | O que faz |
|---|---|
| `TomPartida`, `UsoEmoji`, `Ritmo`, `Diferencial` | Opções do formulário (`formal/neutro/descontraido`, `nenhum/poucos/bastante`, `direto/consultivo`, quatro diferenciais fixos) |
| `SituacaoPerfil` | `aprovado`, `recusado`, `substituido` (`em_teste` e `em_revisao` saíram na spec 045; `em_leitura` e `falha_leitura` no M19) |
| `RespostasAtendimento`, `PerfilAtendimento` | O formulário (tom, emoji, ritmo, diferenciais, extras, expressões, `cumprimentos`, `despedidas`, `frases`, `rapport`, padrão `true`) e o perfil (frozen, sem IO; `versao_id: UUID | None = None`, preenchido pelo leitor para gravar a versão em cada mensagem da IA). `VozExtraida`, `combinar`, `divergencias` e `expressoes_efetivas` **saíram** com a leitura de conversas |
| `VersaoPerfil`, `NovaVersao` | Versão com `aprovado_em`, `enviado_por`, `aceite_em`, `aceite_texto` e `enviado_por_email` (só leitura); a `NovaVersao` nasce `aprovado` com o aceite |
| `TEXTO_ACEITE`, `AceiteAusente`, `exigir_aceite(aceite)` | O texto que o dono marca para enviar; `exigir_aceite(False)` levanta `AceiteAusente` (422 no caminho `aceite`) |
| `validar_respostas` | Quantidade e tamanho (até 3 extras de 60, 5 expressões de 30, 3 cumprimentos e 3 despedidas de 80, 5 frases de 140); recusa valor, promoção e palavrão em todos, e dígito em tudo menos nos extras; texto repetido conta uma vez; erro de item no caminho `frases.2`; devolve `ErroCampo` (de `onboarding`) |
| `frase_aceitavel`, `expressao_aceitavel` | Recusam dígito, `R$`, palavras de promoção (grátis, desconto, promoção, brinde, oferta, "só hoje", "últimas unidades"), nome proibido e texto vazio ou acima de 140 (frase) / 30 (expressão) caracteres |
| `tem_palavrao(texto)` (`palavroes.py`) | Lista fixa (~80 termos, minúsculas e sem acento), casada por **palavra inteira**: "cuscuz" e "custo" passam, "cu" não. "rola" e "pau" ficam de fora de propósito |
| `recusar`, `substituir` | Transições; `recusar` só aceita `aprovado` (a versão em uso) e exige motivo; `substituir` não aceita `recusado` nem `substituido`; `TransicaoPerfilInvalida` quando a situação não permite. Saiu o `aprovar` da equipe |
| `anterior_a_restaurar(versoes)` | A `substituido` aprovada por último (maior `(aprovado_em, numero)`): volta a valer quando a equipe derruba a aprovada em uso |
| `perfil_vigente(versoes, ativo)` | A versão `aprovado` de maior número, se o perfil da loja estiver ativo, como `PerfilAtendimento(respostas, versao_id)`; senão `None` (vale o padrão) |
| `estilo_do_turno(registro_cliente, cliente_usa_emoji, loja)` (`estilo.py`) | Decide o `EstiloTurno` (`tom`, `emoji` como `PoliticaEmoji`, `fonte` loja/cliente, `espelha_vocativo`). Sem perfil: segue o cliente (ou `None`, sem nota, se não há tom detectado). Com rapport: cliente neutro/sem tom = loja; formal, informal ou gíria = cliente (loja "sem emoji" continua sem). Sem rapport: sempre a loja e sem apelido |
| `linha_de_estilo(estilo, loja=, tratamento=, vocativo=)` | A frase que o turno recebe. Fonte cliente: **idêntica** a `linha_de_registro` (prompt igual ao de antes sem perfil); fonte loja: "Estilo desta resposta (o da loja): <tom>. <emoji>" mais o tratamento pedido ou o apelido do turno. Exige `loja` na fonte loja (`ValueError`) |
| `FRASE_TOM`, `FRASE_EMOJI`, `TOM_DA_LOJA` | Frases fixas por valor (usadas por `bloco_voz`) e a tradução do tom da loja para `Registro` (`descontraido` = informal) |

Quem usa: `application/perfil_atendimento/`, `application/agente/prompt.py` (`bloco_voz`, `FRASE_TOM`, `FRASE_EMOJI`), `application/agente/turno/registro.py` (`estilo_do_turno`, `linha_de_estilo`), `turno/validacao_saida.py` (`UsoEmoji.NENHUM`), adaptadores `db/perfil_atendimento.py` e `evals/passo/` (`caso.py`, `executor.py`, só o caminho `perfil` do `executar_passo`). `perfil_atendimento.py` importa só `domain/{onboarding,palavroes}.py`; `estilo.py` importa `perfil_atendimento` e `registro`. Fluxos, rotas e pegadinhas em [perfil-atendimento.md](perfil-atendimento.md).

### 19. Retirada na loja e abertura da conversa (`retirada.py`, `abertura.py`)

**Visão leiga:** `retirada.py` responde "a loja atende nesse dia e horário?" e, desde o M20, também **escreve a pergunta** que a IA envia para combinar a retirada. `abertura.py` (spec 056) **escreve a primeira mensagem da conversa**: "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?". Antes a IA improvisava a apresentação e às vezes a esquecia; agora o texto é sempre o mesmo, montado pelo código. (Até a spec 056 a função `separar_abertura` reconhecia o cumprimento e a apresentação de uma resposta da IA para o código colar uma frase depois deles; sem chamador desde a spec 054, ela e seus helpers foram removidos.)

Funções puras, sem IO, em hora local da loja (datetimes sem fuso):

| Item | O que faz |
|---|---|
| `validar_retirada`, `validar_periodo`, `validar_entrega` (`retirada.py`) | Validam o dia/horário (retirada na loja) ou o dia/período (motoboy) contra os horários da loja, a antecedência (`ANTECEDENCIA_MIN_PADRAO` 30 min) e o prazo (`MAX_DIAS_PADRAO` 30 dias) e sugerem até `MAX_SUGESTOES` (3) alternativas. Loja sem horários aceita a data e deixa o horário para o vendedor. Quem usa: `application/agente/ferramentas/retirada.py` |
| `pergunta_da_retirada(data_prevista, agora, horarios, tratamento=None)` | A pergunta pronta, sempre exatamente uma. Com a data prevista válida (não passou, a loja tem horário cadastrado, abre nesse dia e, se for hoje, ainda não fechou): "Que horas fica melhor para <quem> retirar <hoje / amanhã / no dia 10/12> na loja? Ela abre das 9h às 18h." (horas como "9h" e "18h30"). Senão: "Qual dia e horário fica bom para <quem> retirar na loja?". `<quem>` é "o senhor" (tratamento "o senhor", "senhor", "sr", "sr."), "a senhora" (equivalentes) ou "você" |
| `texto_da_abertura(*, saudacao, loja, atendente, papel, nome_cliente, com_emoji) -> str` (`abertura.py`, spec 056) | Pura. `saudacao` ("bom dia", "boa tarde" ou "boa noite", de `relogio_turno.saudacao`) ganha a primeira letra maiúscula; com `nome_cliente`, "Boa tarde, Hugo!". Apresentação: "Meu nome é <atendente>, <papel> da <loja>." (o papel que já cita a loja não a repete; sem papel vira "da equipe da <loja>"; **sem artigo antes do nome**, porque o código não adivinha gênero); sem atendente, "Aqui é da equipe da <loja>." (sem nome nem papel). Com `com_emoji`, um emoji fixo (`EMOJI_DE_CUMPRIMENTO`, 👋) fecha a apresentação. **Sem nome do cliente termina em "Como posso te chamar?"**; com nome não pergunta nada. Quem usa: o gancho `turno/abertura.py` |
| `e_pergunta_de_cumprimento(frase)` (`abertura.py`) | `True` para "tudo bem/bom/certo?", "como vai?", "beleza?" (com "você"/"o senhor" opcional), até 6 palavras. Também usada por `perguntas_resposta.py` e `turno/objetivo.py`, para o cumprimento não contar como pergunta |
| `pedido_alem_do_cumprimento(textos) -> str | None` (`abertura.py`, spec 056) | Junta as mensagens do turno da abertura e devolve o que o cliente pediu (cortado em 300 caracteres), ou `None` quando só houve cumprimento ("oi", "bom dia, tudo bem?"). O gancho `abertura` guarda o resultado em `pedido_antes_do_nome` |

Quem usa `e_pergunta_de_cumprimento`: `perguntas_resposta.py` e `turno/objetivo.py`. Quem usa `texto_da_abertura`: o gancho `turno/abertura.py` ([agente.md](agente.md#abertura-fixa-voz-de-vendedora-e-valor-repetido-na-conversa-toda-spec-056)). **Spec 052:** `pergunta_da_retirada` ficou **sem chamador em produção** (a pergunta da retirada agora é o passo `HORARIO_RETIRADA`, com o dia e o funcionamento como detalhe, ver a seção 41); só os testes a usam. Fluxo completo em [agente.md](agente.md#uma-pergunta-por-mensagem-e-a-pergunta-pronta-da-retirada-m20-206).

### 20. Retorno da IA depois do transbordo (`retorno_ia.py`, M21; opções A e B no M42)

**Visão leiga:** o cliente pediu uma pessoa, mas o vendedor não apareceu. Este módulo responde às perguntas do plano B: "a IA já deve voltar, e por quê?" e "o que a IA diz ao voltar?". É o código que decide e que escreve a frase; o modelo só a entrega. Desde o M42 a loja escolhe se a IA também volta quando o vendedor já tinha falado (opção A) e se ela retoma o cliente que ficou calado depois da transferência (opção B).

| Item | O que faz |
|---|---|
| `SituacaoEspera(dono_vendedor, transferido_em, ultima_fala_vendedor_em, primeira_espera_em, cliente_escreveu_desde_transferencia, prazo_min, apos_fala_vendedor, cliente_calado, prazo_calado_min)` | O que o banco sabe da conversa (montado por `LeituraRetornoSql`). `transferido_em` = ida mais recente ao vendedor (NULL = sem evento); `ultima_fala_vendedor_em` = última fala do vendedor desde a última devolução à IA; `primeira_espera_em` = 1ª mensagem do cliente sem resposta depois do maior entre a transferência e a fala do vendedor; `prazo_min = None` = a IA nunca volta sozinha (desliga A e B). Substitui o `vendedor_falou_desde_transferencia` do M21 |
| `MotivoRetorno` (`ESPERA = "espera"`, `CALADO = "calado"`) | Por que a IA volta; vai no evento `ia_retornou` (`motivo`) |
| `decidir_retorno(situacao, agora, horarios)` | Devolve o motivo ou `None`. `ESPERA`: dono vendedor, prazo não nulo, há `primeira_espera_em`, `prazo <= agora - primeira_espera_em <= ESPERA_MAXIMA` (**inclusive** nos dois lados: exatamente no prazo volta) e (o vendedor não falou **ou** `apos_fala_vendedor`). `CALADO`: opção B ligada, nenhuma fala do vendedor, cliente não escreveu desde a transferência, `transferido_em` conhecido, `prazo_calado_min <= agora - transferido_em <= ESPERA_MAXIMA` e `loja_aberta`. Substitui `deve_retornar` (removida) |
| `loja_aberta(horarios, agora)` | A loja atende agora (`faixa.abre <= hora < faixa.fecha`)? Sem horário cadastrado conta como aberta; dia sem faixa, fechada |
| `ESPERA_MAXIMA` (12 h) | Espera/transferência mais velha que isso não volta (cron parado, deploy, loja liberada de novo). Substitui `JANELA_MARGEM_MIN` (prazo + 60 min) |
| `frase_retorno(horarios, agora)` | Dentro do horário: "O vendedor está ocupado agora; enquanto isso eu sigo com você." Fora, usa a **próxima abertura** (hoje, amanhã ou "na segunda"/"no sábado"...): "O vendedor te responde quando a loja abrir, amanhã às 9h; enquanto isso eu sigo com você." Sem horário cadastrado (ou sem dia aberto nos próximos 7 dias): "O vendedor te responde assim que puder; ..." Minutos só aparecem se diferentes de zero ("9h30") |
| `PRAZO_PADRAO_MIN` 5, `PRAZO_MIN` 2, `PRAZO_MAX` 60 | Os mesmos limites de `ConfigFollowup.retorno_ia_minutos` (definidos nos dois arquivos) |

As opções moram em `ConfigFollowup` (`domain/followup.py`): `retorno_apos_fala_vendedor` e `retorno_cliente_calado` (padrão `True`) e `retorno_calado_minutos` (padrão 15; `RETORNO_CALADO_MIN_MINUTOS` 5 a `RETORNO_CALADO_MAX_MINUTOS` 120, `ConfigFollowupInvalida("retorno_calado_minutos", ...)` fora da faixa).

Tudo em **hora local da loja** (datetime sem fuso, como `retirada.py`); quem converte do UTC é `application/retorno_ia.py`. Usa `HorarioFuncionamento` de `retirada.py`. Fluxo completo em [atendimento-handoff.md](atendimento-handoff.md).

### 21. Motivos de transferência (`transferencia.py`, M21)

**Visão leiga:** a IA só pode chamar o vendedor por cinco motivos. Este arquivo guarda a lista, a regra que reconhece uma fala de **pós-venda** (reclamação de compra já feita), para o código conferir o que o modelo alega, e, desde a spec 080, a decisão do pedido que **não é celular**: passar a conversa ao atendente ou só avisá-lo.

| Item | O que faz |
|---|---|
| `MotivoTransferencia` | `StrEnum`: `pedido_do_cliente`, `pos_venda`, `avaliacao_na_loja`, `acordo_fechado`, `fora_de_celular` (spec 080) e, desde a spec 029, `consulta_falhou` (só do código; `MOTIVOS_DA_IA` é a lista sem ele, que a ferramenta `chamar_vendedor` e `motivo_valido` usam) |
| `motivo_valido(texto)` | Normaliza (sem acento, minúsculas, espaços viram `_`) e devolve o `MotivoTransferencia`, ou `None` (recusar) |
| `fala_de_pos_venda(texto)` | `True` se a fala (normalizada) casa algum padrão de `PADROES_POS_VENDA`: "comprei/adquiri/peguei aí|aqui|na loja|com vocês", "parou/para/parando de funcionar|carregar|ligar|ler|ouvir|tocar", "não liga/carrega/funciona mais", "veio/vem/chegou com defeito", reclamar/reclamação, procon/reclame aqui/processar/advogado/justiça, reembolso/estorno |
| `TipoForaDeCelular` (spec 080) | `outro_produto`, `acessorio`, `conserto`, `vender_usado`. Celular de qualquer marca, troca e brinde não entram |
| `destino_fora_de_celular(*, compra_em_andamento, ia_retornou)` | `DestinoForaDeCelular.SO_AVISAR` se há compra em andamento ou a IA já reassumiu (transferir deixaria o cliente sem resposta); senão `TRANSFERIR`. Quem define "compra em andamento" é a ferramenta ([agente.md](agente.md#pedido-que-não-é-celular-vai-para-um-atendente-spec-080)) |
| `trecho_do_pedido(trecho)` | Uma linha, sem as aspas das pontas, até `MAX_TRECHO_FORA` (140) caracteres |
| `pedido_ja_avisado(trecho, avisados)` e `com_pedido(pedidos, trecho)` | Comparação sem caixa, acento e pontuação; `com_pedido` não repete e guarda os últimos `MAX_PEDIDOS_FORA` (5) |

Os padrões ficam em **dados** (tupla de regex), fáceis de ajustar sem mexer na regra. A conferência dos demais motivos (`pede_atendente`, `avaliacao_na_loja`, acordo e, no `fora_de_celular`, o trecho escrito pelo cliente) é feita pela ferramenta `chamar_vendedor` ([agente.md](agente.md)).

### 22. Perguntas repetidas (`repeticao.py`, M22)

**Visão leiga:** a IA perguntava a mesma coisa de novo quando o cliente não respondia (a capacidade 6 vezes, a cor 7). Este arquivo é o "fiscal de perguntas": reconhece sobre **qual assunto** é cada pergunta que a IA fez, confere se o cliente respondeu e diz o que fazer em vez de repetir. Quem usa as decisões é o gancho `turno/repeticao.py` (ver [agente.md](agente.md)).

| Item | O que faz |
|---|---|
| `AssuntoPergunta` (`StrEnum`) | `capacidade`, `condicao` (spec 037: "novo ou seminovo?"), `cor`, `orcamento`, `data`, `pagamento`, `parcelas`, `troca`, `estado_usado`, `retirada`. O `.value` vai gravado em `EstadoAtendimento.perguntas_anteriores` |
| `assuntos_da_resposta(texto)` | Assuntos das frases terminadas em `?` (regex `_NA_PERGUNTA` sobre o texto sem acento), sem repetir, na ordem do enum dentro de cada frase. Quando uma palavra puxa dois assuntos, fica o mais específico (`ESTADO_USADO` sobre `TROCA`, `RETIRADA` sobre `DATA`, `ORCAMENTO` sobre `PAGAMENTO`; `PARCELAS` sem forma de pagar tira `PAGAMENTO`) |
| `respondeu(assunto, falas)` | Alguma fala do cliente traz o dado do assunto: capacidade (64/128/256/512, "1 tera", "256gb"), nome de cor, valor ("R$", "5 mil"), `fala_cita` de `evidencia.py` para data, pagamento e parcelas, `fala_cita` ou `afirma_troca` para troca, palavras de estado (tela, bateria, %, arranhado) e dia/hora para a retirada. Negativa ("não", "nenhum"), "tanto faz" e fala **inteira** afirmativa ("sim", "tem sim", "isso mesmo", "pode ser", "ok, pode"; `_AFIRMATIVA`) contam como resposta em qualquer assunto; "tem desconto no pix?" é outra pergunta e não conta. No estado do usado também "inteira", "intacta", "perfeita", "ok" e número de bateria ("87", "87%", "está com 85"; "iPhone 13" e "o de 128" não). **Spec 076:** além de `_AFIRMATIVA`, conta `afirmacao_curta(fala)` (todo o vocabulário, inclusive elogio, em qualquer assunto; seção 52) |
| `cita_cor(fala)` | A fala traz o nome de uma cor ("quero o azul"); "sim" ou "tanto faz a cor" não. Era usado pelo elogio (`turno/aprovacao.py`, removido no M29); hoje **sem uso** na aplicação (a leitura de cores da fala é `domain/cores.py::cores_da_fala`) |
| `ignoradas(anteriores, falas)` | Assuntos perguntados na última resposta da IA e não respondidos nas falas do turno (sem repetir) |
| `padrao(assunto)` *(removida na spec 052)* | Era a instrução do padrão a assumir (`_PADRAO`) no texto da nota do turno. Saiu: a nota agora é um fato (`_ASSUMIDO` em `turno/repeticao.py`, "o cliente não respondeu; a loja assumiu Y") e o assunto ignorado entra em `pular` na `SituacaoTurno` do decisor. As regras do M34 e da spec 037 (capacidade, condição e cor assumem a mais cara; a data segue travando) continuam valendo, só que como fato |
| `podem_ser_perguntados_de_novo(ignorados, falas)` (M34) | Dos assuntos ignorados, devolve a data (`_TRAVAM_O_PRECO`; até a spec 037 também a capacidade) quando alguma fala do cliente `pede_preco`; senão `()`. O gancho `repeticao` e o `pergunta_final` os tiram da lista de ignorados, para a pergunta poder sair de novo (sem ela o preço não sai) |

Importa de `evidencia.py` (`Assunto`, `fala_cita`, `afirma_troca`): é a única dependência interna nova do domínio. Desde a spec 076 importa também de `aceite.py` (`MARCADORES_DE_RESPOSTA`, `afirmacao_curta`).

**Frase repetida (M27, spec 015).** Além da pergunta, agora o fiscal olha **frase com valor ou aviso**. Caso real de 2026-12-07: da resposta 14 à 20 a IA repetiu a estimativa da troca, com a redação diferente a cada vez; por isso o critério é o valor e o aviso, não o texto igual.

| Item | O que faz |
|---|---|
| `valores_em_reais(texto) -> set[Decimal]` (spec 056, era privada) | Os valores `R$` do texto, como `Decimal` (`R$ 5.984,05` vira `5984.05`); o critério da repetição, também usado por `turno/repeticao.py` para gravar os valores ditos |
| `frases_repetidas(resposta, anterior, ditos=frozenset()) -> tuple[str, ...]` | Frases da `resposta` (cortadas por quebra de linha e por `.`, `!`, `?`) que **não** são pergunta e (a) citam um valor `R$` que já estava na `anterior` **ou em `ditos`** (spec 056: os valores de qualquer resposta anterior da conversa; a frase só é repetida se **todos** os valores dela já foram ditos, um valor novo a mantém; comparação **numérica**, `R$ 1.050` = `R$ 1.050,00`) ou (b) trazem o aviso de pré-análise (`pré-análise`, `pré-avaliação`, `aparelho em mãos`) quando a `anterior` também o trazia. `anterior` vazia ou `None` e sem `ditos` = nada repetido |
| `sem_frases(resposta, frases) -> str` | A resposta sem essas frases, com espaços e linhas arrumados. Se não sobrar texto (`\w`), devolve a resposta **original**: melhor repetir do que mandar vazio |

### 23. Catálogo: cor, nível e equivalentes (`catalogo.py`, M23)

**Visão leiga:** o ERP da loja escreve a cor de qualquer jeito ("Desert", "Desert Titanium", "Titânio Deserto", "preto", "Black"). O catálogo ensina o sistema que isso é a mesma cor, para o cliente não ouvir "temos Desert e Desert Titanium" como se fossem duas. E quando o cliente pede um aparelho que a loja não tem, o catálogo escolhe o que oferecer no lugar: só um aparelho do **mesmo nível** (entrada, intermediário ou topo), de qualquer marca, do lançamento mais novo para o mais antigo (desde a spec 073, a marca do aparelho pedido vem primeiro). Antes disso, um Galaxy S24 fora do estoque podia receber como "equivalente" um A21s, aparelho de entrada de outro ano.

| Peça | O que faz |
|---|---|
| `normalizar_cor(texto, modelo=None) -> CorNormalizada` | Nome canônico (o oficial do fabricante) a partir de texto livre: aliases em português/inglês/abreviações (`_ALIASES`), erro de digitação por distância de edição e a paleta oficial do modelo Apple (`_PALETA_APPLE`; cor genérica como "Black" vira a da paleta da mesma família, "Black Titanium" no 16 Pro). **M23:** cor curta da paleta. Cor desconhecida cujas palavras estão contidas em **uma única** cor da paleta do modelo vira essa cor ("Desert" vira "Desert Titanium"); em duas ou mais ("Titanium" sozinho) ou sem paleta do modelo, continua desconhecida. Idempotente. Cor desconhecida nunca é inventada nem corrigida à força |
| `SEM_COR` (`"não informada"`) | Marcador de cor que o ERP não informou. Não é cor desconhecida e não vai para o relatório; a ferramenta de estoque não a oferece como opção |
| `faixa_do_modelo(modelo) -> Faixa \| None` | Nível pelo nome (`Faixa.ENTRADA`, `INTERMEDIARIO`, `TOPO`), por regras por marca (`_REGRAS_FAIXA`) e gerais (`_REGRAS_GERAIS`). **M23:** devolve `None` (nível desconhecido) para marca sem regra própria que não casa nas regras gerais; marca com regras que não casa em nenhuma segue intermediária |
| `ano_lancamento(modelo) -> int \| None` | Ano estimado pelo nome (M23): iPhone N = 2008 + N (SE, XR, XS, X, Air, 16e e 6 a 8 por tabela `_ANO_APPLE`); Galaxy S e Note (S10 e anteriores = 2009 + N; S20 em diante = 2000 + NN), Z Fold/Flip (2018 + N); Galaxy A e M = 2019 + último dígito (A55 = 2024, A21s = 2020; A0x = 2018 + dígito); Moto G, Edge, Redmi Note, Xiaomi e Pixel por regra. Tab e nome desconhecido devolvem `None` |
| `equivalentes(modelo_pedido, itens, limite=3)` | Até 3 itens (um por modelo), só **disponíveis**, nunca o próprio modelo, só do mesmo nível do pedido, de qualquer marca, **a marca do pedido primeiro (spec 073)** e, dentro de cada grupo, ordenados pelo **ano de lançamento mais próximo do ano do modelo pedido** (**M35**; até o M34 era do mais novo para o mais antigo; empate pelo menor preço Pix; ano desconhecido por último, depois pelo nome; pedido de ano desconhecido mantém a ordem antiga, do mais novo ao mais antigo). Nível do pedido desconhecido, ou nenhum aparelho do mesmo nível: lista vazia |
| `parecidos_com_capacidade(pedido, capacidade, itens, limite=3)` (spec 078) | Como `equivalentes`, mas só itens com a `capacidade` pedida e aceitando também o **nível vizinho** (o iPhone 17 é intermediário e o 17 Pro é topo). Ordem: marca do pedido, mesmo nível, nível vizinho e, por fim, a ordem de `equivalentes`. As duas funções usam `_mais_parecidos` |
| `canonico_exato(texto) -> str \| None` (M29) | Nome canônico só se o texto é **exatamente** um nome ou apelido conhecido (sem tolerar erro de digitação), para ler a fala do cliente sem confundir uma palavra qualquer com cor |
| `familia_da_canonica(canonico) -> str \| None` (M29) | Família em português ('preto', 'rosa') de uma cor canônica; `None` sem família ('Desert Titanium', 'Ultramarine'). O M29 acrescentou à tabela `_FAMILIA` Graphite, Red, Yellow, Pink, Orange, Cosmic Orange, Silver e Sage |

Regras de nível (M23): **Apple** `Pro` e `Pro Max` = topo; SE, mini, XR, XS, X, 6 a 8, 11, 10 e modelos "e" = entrada; o resto (base, Plus, Air) = intermediário. **Samsung**: `FE` = intermediário; Ultra, Fold, Flip, Z, Note e S seguido de número = topo (Tab fica de fora); A4x a A9x = intermediário; A0x a A3x, M e F = entrada. **Xiaomi** Redmi e Poco = entrada.

```mermaid
flowchart TD
    A["Cliente pede um modelo que a loja não tem"] --> B["equivalentes(modelo_pedido, itens)"]
    B --> C{"faixa_do_modelo do pedido conhecida?"}
    C -- "não" --> V["[] (nada a oferecer)"]
    C -- "sim" --> D["itens disponíveis, outro modelo, mesma faixa"]
    D --> E["um por modelo (o de mais unidades)"]
    E --> F["ordena: marca do pedido primeiro, depois ano mais próximo (sem ano por último)"]
    F --> G["até 3 equivalentes"]
    V --> H["agente: não sugere outro aparelho e pergunta o orçamento"]
    G --> I["agente: oferece o equivalente do mesmo nível"]
```

Quem consome: `application/agente/ferramentas/estoque.py` (cores, equivalentes), `turno/capacidade_unica.py` (parecidos, spec 078), `application/estoque_ao_vivo.py` (`normalizar_cor` para a cor unificada) e o mapeamento do ERP ([estoque-erp.md](estoque-erp.md)).

### 24. Qualidade da IA: checagens e anonimização (`qualidade/`, `anonimizar.py`, M25)

**Visão leiga:** é o "fiscal" que lê, depois do expediente, o que a IA fez com clientes de verdade e confere uma lista de regras: falou valor antes da hora? passou do teto de desconto? disse "já avisei o vendedor" sem ter transferido? Não é uma IA conferindo outra IA: são funções de código, com teste, que olham os registros do turno (o que o cliente disse, o que as ferramentas devolveram, o que a IA respondeu). Antes de guardar um trecho para a equipe ler, outra função troca telefone, e-mail, CPF, cartão e o nome do cliente por marcadores.

| Peça | O que faz |
|---|---|
| `Metrica` | `regras`, `ferramenta`, `fala_fiel`, `eficiencia` (o `tom` entra na M27) |
| `ConversaAnalisada`, `TurnoAnalisado`, `FerramentaTurno` | A conversa já montada pela fonte (adaptador); turno com `do_dia=False` é histórico: dá contexto, nunca gera violação. `FerramentaTurno.saida_disponivel=False` = saída truncada no rastro e não recuperada (o `valor_sem_origem` pula o turno) |
| `avaliar_conversa(conversa, limites, mediana_custo)` | Roda as 13 checagens (`valor_antes_da_proposta`, `valor_liberado_nao_dito` (spec 059), `desconto_acima_do_teto`, `mais_de_uma_pergunta`, `ferramenta_com_erro`, `loop_de_ferramenta`, `valor_sem_origem`, `acao_fantasma`, `linguagem_de_sistema` (spec 056), `preco_demorou`, `ferramentas_demais`, `pergunta_repetida`, `custo_alto`) e devolve `ResultadoConversa` (violações, custo do dia, modelo, `custo_sem_base`) |
| `Limites` | `respostas_ate_o_preco=2`, `ferramentas_por_turno=4`, `repeticoes_loop=2`, `fator_custo=2`, `amostra_minima_custo=20` (vêm das settings `QUALIDADE_*`) |
| `ValorMetrica.percentual`, `mediana`, `aprovada` | Percentual com 1 casa e `ROUND_HALF_UP` (`None` sem conversa analisada, nunca 0 ou 100); uma conversa passa na métrica quando não tem violação válida dela |
| `anonimizar(texto, nomes)` | Telefone, e-mail, CPF (só se os dígitos verificadores batem; 11 dígitos que não são CPF viram `[telefone]`), cartão (reusa `guarda_entrada.mascarar_cartao`) e nomes (palavra inteira, sem caixa nem acento, "Maria da Silva" vira um `[cliente]` só) |

Regras de projeto: **na dúvida a checagem não acusa**; no máximo uma violação por (checagem, turno); o domínio **reaproveita** `preco_aparelho.pede_preco`, `repeticao` e `guarda_entrada` mas **não importa `evals`** (as checagens do eval continuam separadas até a M28). `acao_fantasma` usa padrões fechados sem acento e ignora negação e pergunta. `linguagem_de_sistema` (spec 056, métrica `fala_fiel`) acusa a IA que narra o sistema ("ficou confirmado", "foi registrado", "registrei no sistema", "no sistema", "faltam informações para consultar"): a lista fixa é `FRASES_DE_SISTEMA` (regex sobre o texto sem acento), não acusa pergunta nem negação ("não foi registrado nada") nem "sistema operacional/iOS/Android".

Quem consome: `application/qualidade/` (a análise diária monta e anonimiza os trechos; a consulta calcula os percentuais). Ver [qualidade-ia.md](qualidade-ia.md).

### 25. Acesso às rotas de loja (`acesso.py`, M26)

**Visão leiga:** é o "porteiro" que decide quem entra em cada porta de uma loja. O login da loja só entra na própria loja e, desde a spec 046, tem um papel: o **gerente** entra em tudo e o **vendedor** só nas portas do atendimento (conversas, tempo real, apontar erro), e mesmo ali só vê as conversas dele (`pode_ver_lead`). O admin da plataforma (login sem loja) entra em qualquer uma para **olhar**, e para **mexer** só nas portas marcadas como liberadas a ele; conversas, kanban e WhatsApp ficam só para a loja.

| Função / tipo | O que faz |
|---|---|
| `Escrita` (`StrEnum`) | `SO_LOJA` (conversas, kanban, métricas: o admin só lê; o WhatsApp saiu daqui na spec 051) e `ADMIN_ALTERA` (configurações, ERP, follow-up, onboarding, perfil, estoque, vendedores, simulador) |
| `Papel` (`StrEnum`) e `Area` (`StrEnum`) | `Papel`: `GERENTE`, `VENDEDOR`. `Area`: `GERENTE` (padrão: config, desempenho, onboarding, simulador...) e `EQUIPE` (gerente e vendedor: conversas, SSE, apontar erro) |
| `pode_ver_lead(*, papel, vendedor_do_login, dono, vendedor_do_lead) -> bool` (`equipe.py`) | Gerente: sempre. Vendedor: o lead com o `vendedor_id` dele; ou sem vendedor e com a IA (`dono == "ia"`); ou sem vendedor e aguardando (`dono == "vendedor"`). O resto, não |
| `pode_remover_gerente(gerentes_ativos, alvo) -> bool` (`equipe.py`) | Falso só se `alvo` é o único gerente ativo: a loja nunca fica sem gerente |
| `decidir_acesso_loja(*, loja_da_url, loja_da_sessao, papel, admin_ativo, metodo, escrita, area) -> bool` | Sessão **com** loja: só a própria (`loja_da_sessao == loja_da_url`) e, se o `papel` é `VENDEDOR`, só na `Area.EQUIPE` (papel `None` = sessão antiga, vale gerente). Sessão **sem** loja: recusa se não é admin ativo; `GET`/`HEAD` passam sempre; escrita só com `Escrita.ADMIN_ALTERA` |

Pura, sem IO: a dependência `loja_autorizada` / `loja_autorizada_admin_altera` (`infra/dependencias.py`) busca a sessão e confere o admin no banco, e chama esta função. Ver [auth.md](auth.md).

### 26. Partes da mensagem e foto do aparelho (`mensagem_partes.py`, `foto.py`, M27)

**Visão leiga:** no WhatsApp, um bloco de texto grande cansa. `quebrar_mensagem` é a "tesoura" que corta a resposta da IA em até 4 mensagens (3 até a spec 066), sem estragar uma lista, um valor ou a pergunta do final. `foto.py` é o "arquivo de fotos": diz qual foto mostrar para o aparelho do cliente; no M27 ele ganhou o caso "o cliente pediu a foto de uma cor", em que a foto do modelo sem a cor certa não serve.

| Item | O que faz |
|---|---|
| `quebrar_mensagem(texto, *, limite=200, max_partes=4) -> tuple[str, ...]` (300 e 3 até a spec 066) | Texto até `limite` volta inteiro (`(texto,)`). Senão corta por **parágrafo** (`\n\n`), depois por **linha** e por fim por **frase**, juntando vizinhos enquanto couberem no limite e mantendo o separador original. Nunca parte uma linha de lista (`•`, `-`, `*`, `1.`, `1)`), nem a lista inteira (o cabeçalho que termina em `:` fica junto dos itens, mesmo acima do limite), nem um valor `R$`. Passou de `max_partes`, o excedente vai colado na **última** parte, onde também fica a pergunta final. Nunca devolve parte vazia. `LIMITE_PARTE = 300` e `MAX_PARTES = 3` |
| `escolher_foto(item, fotos, *, exigir_cor=False) -> Foto | None` | A foto mais específica do item: SKU, depois modelo + cor, depois só o modelo (foto de outro SKU nunca serve; no mesmo nível, a de menor `ordem`). Com `exigir_cor=True` (o cliente pediu a foto de uma cor) só valem SKU ou modelo + cor: a foto só do modelo seria de outra cor |
| `chave_modelo`, `chave_sku`, `chave_destino`, `LIMITE_FOTOS_POR_ITEM` | Chaves de comparação sem acento/caixa e o limite de 3 fotos por destino (SKU, ou modelo + cor, ou modelo) |

Quem usa: `ProcessarConversa._enviar_texto` (partes) e `ferramentas/foto.py` (foto); ver [agente.md](agente.md).

### 27. Perguntas prontas das pendências e despedida (`pergunta_pendente.py`, M28)

**Visão leiga:** é o "roteiro de perguntas" da ficha. Para cada coisa que ainda falta saber do cliente (capacidade, cor, se tem troca, tela do usado, bateria, pagamento...) existe uma frase pronta, escrita de forma neutra para servir a quem é tratado por "você" e a quem é tratado por "o senhor". *(Spec 052: o gancho `pergunta_final` saiu; hoje as frases são a pergunta-modelo que o decisor `proximo_passo.py` põe no objetivo do turno e a IA reescreve com as próprias palavras, ver a seção 41.)* O gancho `pergunta_final` ([agente.md](agente.md)) usava este arquivo para nunca deixar a resposta da IA terminar sem rumo. O arquivo também sabe reconhecer quando o cliente está se despedindo ("obrigado, valeu"): aí ninguém puxa mais pergunta.

| Item | O que faz |
|---|---|
| `NUNCA_PERGUNTADAS` | `{Pendencia.PAGAMENTO_BANDEIRA}`: a bandeira o cliente cita sozinho; nunca vira pergunta |
| `PERGUNTA_CONDICAO` | Spec 037: "Prefere o novo ou o seminovo?". Constante do domínio: a condição não é `Pendencia` da ficha, mas tem frase pronta (usada por `consultar_estoque` na etapa `condicoes`) e assunto próprio em `repeticao.py` |
| `pergunta_da_pendencia(p, *, formas_aceitas=()) -> str \| None` | A frase pronta de `_FRASES` (ex.: `APARELHO_CAPACIDADE` "Qual capacidade prefere?", `USADO_CARCACA` "A carcaça tem marcas ou amassados?", `DATA_COMPRA` "Para quando pensa em comprar?"); `None` para a bandeira. `USADO_BATERIA` pergunta **antes** da dica ("Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria."). `PAGAMENTO_TIPO` lista só as `formas_aceitas` (rótulos prontos): "Como prefere pagar: A, B ou C?", com uma só "A loja aceita apenas X: tudo bem pagar assim?", sem nenhuma "Como prefere pagar?" |
| `proxima_pergunta(ficha, *, pular=(), formas_aceitas=())` *(removida na spec 052)* | A escolha da primeira pendência passou a ser do `decidir` (`proximo_passo.py`, regra 6) |
| `proxima_pendencia(ficha, *, pular=())` *(removida na spec 052)* | Idem; o equivalente é `proximo_passo._primeira_pendencia`, que também pula `NUNCA_PERGUNTADAS` |
| `e_despedida(falas) -> bool` | A última fala do cliente é agradecimento ou despedida: sem `?`, com uma marca (`obrigad*`, `brigad*`, `obg`, `valeu`, `vlw`, `falou`, `tchau`, `abraço`, `até mais/logo/amanhã...`, `só isso`) e sem palavra de pedido ou pergunta (`_PEDIDO`: qual, quanto, como, quero, me passa, mas...), sem acento e sem caixa. "Boa noite" sozinho não é despedida; na dúvida, despedida (PRD 016) |

Quem usa (spec 052): `domain/proximo_passo.py` (`pergunta_da_pendencia` como pergunta-modelo dos passos da ficha) e `application/agente/turno/objetivo.py` (`e_despedida`). Domínio puro (importa só `domain/ficha.py`).

### 28. Cores pedidas, recusadas e em português (`cores.py`, M29)

**Visão leiga:** quem lê a fala do cliente é o código, não a IA. Caso real de 2026-12-08: o cliente disse "nada de preto" e perguntou "tem rosa ou azul?"; a IA separou o preto. Agora o código entende que **preto está recusado** e que **rosa e azul foram pedidos**, lembra da recusa a conversa toda e ainda traduz as cores do cadastro (Pink vira "rosa"). Nome próprio da Apple (Desert Titanium) fica como está.

Funções puras, sem IO (`backend/app/domain/cores.py`; as famílias vêm de `domain/catalogo`):

| Item | O que faz |
|---|---|
| `familia_da_cor(cor) -> str \| None` | Família em português de uma cor do cadastro ou da fala ('Pink'/'rosa' → 'rosa', 'Black'/'Space Black'/'preta' → 'preto', 'Sierra Blue' → 'azul'); `None` se não há família ou a cor não foi informada |
| `cor_ao_cliente(cor) -> str` | O nome que o cliente lê: a família se o nome do cadastro é a cor comum (`_EM_PORTUGUES`: Black, White, Blue, Red, Green, Yellow, Pink, Purple, Orange, Silver, Gold, Gray, Graphite); nome próprio ('Desert Titanium', 'Sierra Blue') fica igual |
| `CoresDaFala(pedidas, recusadas)` | Tuplas de famílias, na ordem em que apareceram |
| `cores_da_fala(fala) -> CoresDaFala` | Tokeniza sem acento. Recusa: "sem", "menos", "exceto", "tirando", "nada de", "não quero/quer/queria/gosto/gosta/curto/curte/aceito/aceita/pode/ser/precisa" seguidos de cores (também na 3ª pessoa: "a mãe dele não gosta de preto") (lista com "ou/nem/e": "nada de preto nem branco"; o verbo só é enfeite antes da 1ª cor: depois dela, "quero"/"pode ser" fecha a recusa e a cor seguinte é pedida, "nada de preto e quero rosa" → rosa pedida; logo depois de "nem" o verbo continua a recusa, "não quero preto nem quero branco" → as duas recusadas), e "preto não" quando o "não" fecha a frase. **Não** é recusa a pergunta "tem azul não?" nem "azul não tem?" (`_NAO_TEM`). Cor de acessório ("sem capinha preta", "capa azul", "película da cor preta": `_ACESSORIOS`, com "de/da/do/na/no/cor" no meio) não é pedida nem recusada. Uma cor recusada nunca conta como pedida na mesma fala. "tanto faz" → vazio |

Quem usa: `application/agente/turno/registro.py` (grava `estado.cores_recusadas`) e `application/agente/ferramentas/estoque.py` (`familia_da_cor`, `cor_ao_cliente`). Fluxo completo em [agente.md](agente.md#fala-natural-estilo-da-ia-cores-certas-e-reescrita-m29-spec-017).

### 29. Preço por capacidade, data, condição e cor (`preco_aparelho.py`, `cores.py`, `desinteresse.py`, M34)

**Visão leiga:** é o "porteiro do preço". Antes o preço saía quando o cliente insistia duas vezes, ou como uma faixa "a partir de". Agora o porteiro tem uma regra fixa: sem a capacidade e sem a data da compra, **nenhum valor** sai (**spec 037:** nem sem a condição, novo ou seminovo, que passou para antes da data). Com tudo respondido, decide se pede a cor (quando a cor muda o valor) ou se já diz o preço exato; os dois preços da época do M34 saíram. Detalhes da spec 037 na seção 36. **Spec 059:** o 2º pedido do mesmo aparelho libera o valor e volta o "a partir de" (menor preço entre as opções que batem); ver a seção 43. Ao lado dele há o "organizador de cores" (lista todas, acha a mais barata) e o "detector de desinteresse" ("achei caro", "vou pensar", "tem desconto?"). Quem chama é a ferramenta `consultar_preco` e o gancho `cor_mais_barata` (ver [agente.md](agente.md#preço-por-capacidade-data-condição-e-cor-m34-spec-023)).

| Item | O que faz |
|---|---|
| `decidir_preco(itens, *, capacidade, condicao, cor, data_respondida, sem_preferencia, vezes_cor_pedida, perguntar_uso=False, segundo_pedido=False, usos=()) -> DecisaoPreco` | (**Spec 066:** onde diz "a mais cara"/`opcao_mais_cara` aqui vale `opcao_padrao`, a mais em conta que atende o uso, e a capacidade em aberto com `usos` de fotos, vídeos ou jogos sai por `capacidade_pelo_uso`; seção 47.) Função pura, `itens` não vazio (senão `ValueError`). Com `perguntar_uso` (spec 050) devolve `FaltaDado("uso")` antes de tudo. Ordem (spec 037): **capacidade** (mais de uma em estoque e não dita: `FaltaDado("capacidade")`), **condição** (não dita e há novo e seminovo: `FaltaDado("condicao")`), **cor**, **data** (`data_respondida` falso: `FaltaDado("data")`). Capacidade e condição em `sem_preferencia` saem pela mais cara (`opcao_mais_cara`) e voltam em `PrecoExato.assumidas`. Cor escolhida que existe: `PrecoExato`. Cores com o mesmo preço, ou só uma cor, ou nenhuma informada: `PrecoExato` do mais caro. Preços diferentes sem cor escolhida: `vezes_cor_pedida == 0` → `PedirCor(insistencia=False)` (mesmo com "tanto faz"); `== 1` sem "tanto faz" → `PedirCor(insistencia=True)`; `>= 2`, ou `1` com "tanto faz" → `PrecoExato(mais cara, cor_assumida=True)` |
| `FaltaDado`, `PedirCor`, `PrecoExato` | `dataclass(frozen=True, slots=True)`; `DecisaoPreco` é a união dos três (`DoisPrecos` saiu na spec 037). `FaltaDado.dado` é `"capacidade"`, `"condicao"` ou `"data"` (spec 050: também `"uso"`, ver a seção 39); `PedirCor.cores` vem de `lista_de_cores`; `PrecoExato` tem `item`, `cor_assumida`, `perguntar_cor` (spec 029) e `assumidas` (spec 037) |
| `lista_de_cores(itens) -> tuple[str, ...]` | Todas as cores informadas, sem repetir (`chave_cor`: "Black" e "Preto" são uma só), no nome que o cliente lê (`cor_ao_cliente`) e com a primeira letra maiúscula ("rosa" → "Rosa"; "Desert Titanium" fica igual); mais unidades primeiro, empate pela ordem de entrada. Cor não informada não entra |
| `formatar_lista_cores(cores) -> str` | `"- Preto\n- Azul\n- Rosa"` |
| `juntar_em_frase(opcoes) -> str` | Spec 063: `"Preto e Branco"` (duas), `"Preto, Azul e Rosa"` (três ou mais), uma opção sai como está, vazio dá `""`. Quem decide usar a frase (só com **duas** opções) são as ferramentas (seção 45) |
| `cor_mais_barata(itens, referencia) -> ItemEstoque \| None` | Mesmo modelo, capacidade e condição da referência, de outra cor e com `preco_pix` **menor**; a mais barata, ou `None` |
| `mostra_desinteresse(texto) -> bool` | Sem acento nem caixa. Verdadeiro para adjetivo de preço (`caro`, `salgado`, `puxado`, `pesado`, `preço/valor alto`, `tá muito caro/alto`), expressões inteiras (`vou pensar`, `não compensa`, `fora do orçamento`, `faz por menos`, `consegue melhorar`, `último preço`...) e pedido de desconto (`desconto`, `abaixa`, `abatimento`). Falso quando o cliente nega até 3 palavras antes na mesma frase ("não achei caro", "sem desconto mesmo") e para "caro amigo" (tratamento) |
| `CampoPreferencia.DATA_COMPRA` | "Ainda não sei" a data (`não sei`, `não tenho data/previsão`, `sem data/previsão`, `não decidi`) conta como resposta; fica fora do enum de `registrar_interesse` (só o código a detecta, na `consultar_preco`) |

Dependências: `preco_aparelho.py` importa `cores.py` (`lista_de_cores`) e `catalogo.py` (`chave_cor`); `cores.py` passou a importar `estoque.py` (`ItemEstoque`); `repeticao.py` importa `preco_aparelho.pede_preco`. O valor da troca e a proposta completa continuam exigindo a ficha completa (`ficha.pode_passar_preco`): a trava do M34 é só do preço do **aparelho**.

### 30. Negociação e preço seguro (`desconto.py`, `negociacao_fala.py`, `negacao_estoque.py`, `troca.py`, `recomendacao.py`, M35)

**Visão leiga:** a rodada 4 de testes (2026-12-09) mostrou cinco furos na conversa de preço, e o M35 fecha todos no código. (1) O teto de desconto passa a poder ser uma **porcentagem do preço** (3% de um aparelho de R$ 5.000 = R$ 150), em vez de um valor fixo em reais para qualquer aparelho. (2) Quando o cliente diz "na outra loja está R$ X", o código compara com o **nosso** preço: se o nosso já é menor, diz isso, em vez de oferecer desconto; se é maior, libera degraus até cobrir ou até o teto e, se não der, chama o vendedor. Valor absurdo (menos da metade do nosso) vai direto ao vendedor. (3) "Se não der desconto eu vou embora" é lido pelo código e vira contraproposta, nunca outra pergunta de cadastro. (4) A **troca nunca vale mais que o aparelho** que a loja vende: o usado é limitado ao menor preço de venda do mesmo modelo e capacidade. (5) A IA não pode dizer "não temos iPhone 13" quando temos, e quem pede "um iPhone" não recebe Motorola.

| Item | Onde | O que faz |
|---|---|---|
| `PoliticaDesconto.teto_pct`, `teto_para(preco)` | `desconto.py` | O teto em % do preço (arredondado `ROUND_HALF_UP`, 2 casas) ou, sem `teto_pct` ou sem preço, o `teto` em reais (comportamento de antes). `liberar_proximo`, `decidir_pedido_desconto` e `desconto_total` recebem o `preco` opcional e passam por ele. Degrau parcial no fim: teto de 3% sobre R$ 5.000 = R$ 150 com degrau de R$ 50 libera 50, 100 e 150; sobre R$ 4.999 o teto é R$ 149,97 e o último degrau é parcial |
| `decidir_concorrente(nosso, deles, politica, estado)` | `desconto.py` | Ordem: nosso <= deles: `NossoJaEMenor`; deles abaixo de **metade** do nosso (`_FRACAO_SUSPEITA` = 2): `ConcorrenteAoVendedor("valor_suspeito")`; o que já foi liberado já cobre (`nosso - liberado <= deles`): `CobrirComDesconto(cobre=True)` sem liberar mais; teto já dado e não cobre: `ConcorrenteAoVendedor("acima_do_teto")`; senão libera **degraus inteiros** a partir de `estado.liberado` até cobrir (`cobre=True`) ou até o `teto_para(nosso)` (`cobre=False`: oferece o que liberou e também chama o vendedor) |
| `ameaca_ir_embora(texto)` | `negociacao_fala.py` | Sem acento nem caixa. "vou comprar/procurar/fechar/buscar em/na/no/com/de outro lugar/outra loja/concorrente", "vou desistir/cancelar" e "deixa pra lá" sempre contam; "vou embora" só com contexto de compra na fala (`desconto`, `caro`, `preço`, `parcela`, `senão`, `proposta`...): "vou embora às 18h" é só um aviso. Negador (`não`, `nem`, `nunca`, `jamais`) até 3 palavras antes, na mesma oração, anula ("não vou comprar em outro lugar") |
| `cita_concorrente(texto)` | `negociacao_fala.py` | "outra loja/revenda/lugar", "concorrente/concorrência", "no site", nomes de varejistas (Mercado Livre, Magalu, Amazon, Shopee, Americanas, Fast Shop, Casas Bahia, Kabum, Ponto Frio), "mais barato no/na/em/lá" e "lá na/no X" (menos "minha casa", "roça", "escola", "trabalho"...). ~~Não é chamada por nenhum código de produção~~ (superado pela spec 028: o gancho `desconto_pedido` e `concorrente._origem` a usam; seção 31) |
| `limitar_troca(valor, precos_venda_do_modelo)` | `troca.py` | `min(valor, menores preços)`; sem preço de venda, vale o valor da tabela. A busca dos preços é de `application/agente/troca_limite.py` |
| `modelos_negados(frase)` | `negacao_estoque.py` | Os modelos que a frase diz **não ter** ("não temos/tenho/trabalhamos com/vendemos/possuímos/dispomos de iPhone 13 nem 14"). Só conta o **modelo inteiro**: "não temos o 13 na cor azul" ou "de 256GB" nega cor ou capacidade e devolve vazio, assim como qualquer sobra que não seja "no momento", "agora", "hoje" etc. Só iPhone (8 a 17, X, XR, XS, Air, 16e, com sufixo Pro, Pro Max, Plus, Mini); modelo sem `conhecido` devolve vazio |
| `pede_barato(texto)` | `recomendacao.py` | "barato", "mais/bem/algo/aparelho/celular/preço/valor/opção em conta", "econômico", "simples", "acessível", "preço baixo", "menor preço", "gastar pouco/o mínimo", "não quero/posso/vou gastar muito"; "não quero um barato" não conta |
| `da_marca(itens, marca)` | `recomendacao.py` | Itens da marca (sem diferenciar maiúsculas); sem marca, todos. `_disponiveis` aceita a `marca` |
| `recomendar(..., marca, pediu_barato)` | `recomendacao.py` | Só itens da marca pedida (alternativas inclusive). Sem orçamento e `pediu_barato`, o principal é o **mais barato** (antes sempre o mais caro dentro do uso) |
| `sugestoes_de_entrada(itens, condicao, marca, pediu_barato, maximo=3)` | `recomendacao.py` | Sem orçamento, depois de ignorada a pergunta: o item mais barato de até 3 modelos, só da marca. Com `pediu_barato`, os mais em conta; sem o pedido, os **modelos mais novos** (`_chave_principal`; marca sem ano fica pelo maior preço). Substitui `_mais_em_conta` e `_ENTRADA_MAX` da ferramenta |
| `equivalentes` | `catalogo.py` | Ordem pelo ano mais próximo do pedido (ver a seção 23; desde a spec 073 a marca do pedido vem antes) |

Dependências: `negacao_estoque.py` importa `aparelho.py`; `negociacao_fala.py` só importa `desinteresse.pede_desconto` (reexporta, spec 028); `desconto.py` só `valores.py`. Todas puras.

### 31. Nome do cliente, pedido de desconto e contraproposta (`nome_cliente.py`, `negociacao_fala.py`, `desinteresse.py`, `preco_aparelho.py`, `troca.py`, M38)

**Visão leiga:** quatro pequenos "leitores" que o código usa para não deixar a IA adivinhar. (1) O **nome**: o WhatsApp entrega o nome do perfil ("🔥Mari🔥", "Murillo Pinna", "Loja do Zé"); o código só aceita o primeiro nome de quem **parece uma pessoa** e devolve "Mari" ou "Murillo"; "Loja do Zé", "Assistência 24h" ou só um número viram "sem nome" e a IA pergunta uma vez "como posso te chamar?". (2) O **pedido de desconto**: "consegue melhorar esse valor?", "tem desconto?", "faz por menos" são reconhecidos, mas "achei caro" e "vou pensar" não (esses são desinteresse, outro caminho). (3) O **valor que o cliente disse**: "se fizer 3.300 no Pix eu fecho hoje" tem um preço (3.300) e um verbo de proposta (faz/fizer/fecho): é uma **contraproposta**; "3.470 tá puxado" tem preço mas não é proposta. (4) A **opção da loja** de mostrar ou não quanto vale o aparelho da troca: desmarcada, a IA só diz o valor se o cliente perguntar direto ("quanto vale o meu iPhone?").

| Item | Onde | O que faz |
|---|---|---|
| `primeiro_nome_do_perfil(perfil) -> str \| None` | `nome_cliente.py` | `None` para perfil vazio, com **dígito** ou `@`, com palavra de empresa (`loja`, `store`, `assistência`, `celulares`, `ltda`, `oficial`, `imports`, `iphone`, `apple`...) ou genérica (`pai`, `mãe`, `meu`, `cliente`, `whatsapp`, `bot`...), comparadas sem acento e também por pedaço de palavra com hífen ou apóstrofo. Títulos (`dr`, `sra`, `prof`, `dona`, `seu`...) são pulados. A primeira palavra de letras precisa ter de 2 a 30 letras (senão `None`); devolve capitalizada (`MARI` e `mari` viram `Mari`; `McDonald` e `D'Ávila` ficam como vieram). Emoji e símbolos não são letras, então somem. Só letras Unicode: `\w` sem dígito e sem `_` |
| `pede_desconto(texto) -> bool` | `desinteresse.py` (reexportada por `negociacao_fala.py`) | Sem acento nem caixa. Verdadeiro para as sequências de `_PEDIDOS_DE_DESCONTO` (`faz por menos`, `faz mais barato`, `consegue melhorar/baixar`, `dá pra abaixar/baixar`, `tem como baixar/melhorar`, `melhorar/baixar o/esse preço/valor`, `último preço`, `melhor preço`) e para as palavras `desconto`, `descontinho`, `abaixa`, `abaixar`, `abatimento` **não negadas** (a mesma janela de negação do `mostra_desinteresse`: "sem desconto mesmo" e "não quero desconto" não contam). **Não** conta reclamação ("achei caro", "tá puxado") nem "vou pensar": esses ficam em `mostra_desinteresse` |
| `valor_citado(texto) -> Decimal \| None` | `negociacao_fala.py` | Um preço escrito (por prioridade de padrão, ver as pegadinhas): "4 mil", "R$ 4.999", "4.500", "3800,50". Só vale de **R$ 300 para cima** e ignora capacidade ("256 GB"), parcelas ("12x"), porcentagem e `mAh`. Quem lê o número é o código, nunca a IA |
| `faz_contraproposta(texto) -> bool` | `negociacao_fala.py` | `valor_citado` não nulo **e** um verbo de proposta (`faz`, `fizer`, `fecha`, `fecho`, `chega`, `consegue`, `deixa`, `pago`, `paga`, `topa`, `levo`...). "3.470 tá puxado" e "o preço é 3.470?" não são proposta. Não é proposta (revisão do PR #453): fala com entrada, parcela ("10x de 350", "12 vezes"), "o resto"/"o restante", ou com pagamento dividido: dois preços diferentes na fala ("1500 no pix e 2000 no cartão", "2 mil no pix e 1500 no cartão"; cada trecho conta uma vez, "N mil" incluído) ou o mesmo preço em duas formas de pagamento ("1500 no pix e 1500 no cartão"); a proposta repetida ("faz 3300? 3300 no pix eu fecho") continua sendo uma só; capacidade não é preço ("o de 512", "o 512", e 512/1024/2048 sem "R$", ponto ou "mil") |
| `pergunta_valor_troca(texto) -> bool` | `preco_aparelho.py` | O cliente perguntou quanto vale o **aparelho dele** na troca ("quanto vale o meu iPhone 12?", "quanto vocês dão no meu?", "valor da troca", "valor do usado"); também aceita `TipoPergunta.VALOR_TROCA` de `intencoes.py`. É a **única** coisa que libera o valor do usado quando a opção da loja está desmarcada |
| `TabelaTroca.mostrar_valor_troca` | `troca.py` | Opção da loja (`troca_loja`), padrão `False`. É dado de configuração: o domínio só carrega o campo; quem decide o texto é a aplicação (ver [agente.md](agente.md)) |

Dependências: `nome_cliente.py` não importa nada do projeto; `negociacao_fala.py` passou a importar `desinteresse.py`; `preco_aparelho.py` passou a importar `intencoes.py` (`TipoPergunta`, `extrair_perguntas`). Todas puras.

Quem usa: `application/agente/turno/registro.py` (`primeiro_nome_do_perfil`), `turno/desconto_pedido.py` (`pede_desconto`, `valor_citado`, `cita_concorrente`, `faz_contraproposta`), `ferramentas/concorrente.py` (`faz_contraproposta`, `cita_concorrente`) e `ferramentas/preco.py` (`pergunta_valor_troca`).

### 32. Hora da loja, garantia, conta com desconto e troca e marca ambígua (`relogio_turno.py`, `garantia.py`, `pagamento.py`, `troca.py`, `recomendacao.py`, `preco_aparelho.py`, `transferencia.py`, `onboarding.py`, M39)

**Visão leiga:** o dono testou a IA e achou sete furos. O que o código passou a decidir sozinho: (1) **que horas são e se a loja está aberta** (a IA dizia "bom dia" às 22h e prometia "passa na loja" com a porta fechada); (2) **qual é a garantia** (a IA inventava "90 dias" quando a loja não cadastrou, ou dizia outro prazo); (3) **quanto o cliente paga com desconto e troca**, à vista e na parcela, numa conta só (antes o degrau de desconto e o concorrente só falavam do à vista e esqueciam a troca); (4) **a troca nunca passa do preço do aparelho que ele quer comprar** (o iPhone 11 de R$ 2.000 não abate um aparelho de R$ 1.800 acima do que ele custa); (5) **qual marca o cliente quer comprar** ("tenho um iPhone, quero um Samsung" é Samsung; "iPhone ou Samsung?" é uma pergunta de volta); (6) **quando a cor precisa ser perguntada** (cores com o mesmo preço: o valor sai e a pergunta da mensagem passa a ser a cor); (7) **quando passar ao vendedor** depois de a consulta falhar duas vezes.

| Item | Onde | O que faz |
|---|---|---|
| `situacao_loja(horarios, agora) -> SituacaoLoja` | `relogio_turno.py` | `horarios` é o `HorarioFuncionamento` de `retirada.py` (o mesmo mapa `perfil_loja.horarios`); `agora` é hora local sem fuso. Sem nenhum dia legível: `None` ("não dá para afirmar"). Entre abrir (inclusive) e fechar (exclusive): `LojaAberta(fecha_as)`. Antes de abrir no mesmo dia: `LojaFechada(abre_em=hoje)`. Depois de fechar ou em dia sem faixa: procura nos **7 dias seguintes** o próximo com horário (`LojaFechada(abre_em)`); sem nenhum: `LojaFechada(None)`. **Feriados ficam de fora** |
| `saudacao(agora) -> str` | `relogio_turno.py` | "bom dia" das 5h às 11h59, "boa tarde" das 12h às 17h59, "boa noite" no resto (inclusive madrugada antes das 5h) |
| `precisa_saudar(anterior_em, atual_em) -> bool` | `relogio_turno.py` | Verdadeiro sem mensagem anterior do cliente ou com mais de `INTERVALO_SAUDACAO` (6 h) desde ela (`>`, não `>=`) |
| `CadastroGarantia(geral, novo, seminovo)` | `garantia.py` | Os três campos de `perfil_loja` (`garantia`, `garantia_novo`, `garantia_seminovo`); `textos()` lista os não vazios |
| `garantia_cadastrada(c) -> bool` | `garantia.py` | `True` com o texto geral, **ou** com os dois (novo **e** seminovo). Só o novo ou só o seminovo não basta |
| `garantia_divergente(frase, c) -> bool` | `garantia.py` | A frase cita um prazo ("N dia/semana/mês/ano", número em algarismos ou por extenso até "noventa") a **até 6 palavras** da palavra "garantia" (`PALAVRAS_DE_DISTANCIA`, antes ou depois) que nenhum campo do cadastro tem. Tudo vira dias (dia 1, semana 7, mês 30, ano 360), então "1 ano" e "12 meses" são o mesmo prazo. Sem cadastro, ou com texto sem prazo ("garantia de fábrica"), qualquer prazo dito junto de "garantia" diverge. "A bateria dura 1 dia" passa (longe da palavra) |
| `frase_da_garantia(c) -> str \| None` | `garantia.py` | A garantia cadastrada em frase pronta, pelo `garantias_da_loja` da `intencoes.py`: "Garantia: 90 dias." (texto igual para os dois tipos) ou "Garantia do novo: 1 ano. Garantia do seminovo: 90 dias."; `None` sem cadastro |
| `valor_negociado(preco, desconto, troca, regras, taxas, parcelas_max) -> ValorNegociado` | `pagamento.py` | A mesma conta de `calcular_pagamento`: `a_vista` (Pix com a regra da loja), `parcelas` (o menor entre `parcelas_max` e `regras.max_parcelas`, no mínimo 1), `valor_parcela` (crédito, maior taxa, sem bandeira) e `troca_cobre` (a base do Pix zerou: nada a pagar). Levanta `TaxaNaoCadastrada` se faltar a taxa do crédito (quem chama cai para só o à vista) |
| `limitar_troca(valor, menor_preco_do_usado, preco_desejado=None)` | `troca.py` | O menor entre o valor da tabela, o menor preço de venda do modelo do usado e o preço do aparelho desejado (`None` = sem aquele teto). O 2º argumento aceita `Dinheiro`, uma lista de `Dinheiro` (o chamador antigo, spec 024) ou `None` |
| `marca_desejada(texto) -> str \| MarcaAmbigua \| None` | `recomendacao.py` | Tira da fala o que é do cliente (o regex `_DO_CLIENTE` agora cobre "uso iPhone", "tinha", "meu celular atual é um iPhone 11" e "na troca de um iPhone", com o modelo colado: "iPhone 11", "s23 ultra") e olha as marcas que sobraram: uma só devolve o nome; **duas ou mais diferentes** devolvem `MarcaAmbigua(marcas)` na ordem dita; nenhuma, `None`. Antes devolvia a primeira da lista fixa |
| `aparelhos_do_cliente(texto) -> tuple[str, ...]` | `recomendacao.py` | Os aparelhos que ele disse ter ou dar na troca, como escreveu (sem acento, minúsculo): "iphone 11", "galaxy s23 ultra"; só a marca ("tenho um iPhone") vem sem modelo |
| `PrecoExato.perguntar_cor` | `preco_aparelho.py` | `decidir_preco` com 2+ cores de **mesmo preço** e sem cor escolhida nem "tanto faz": devolve o `PrecoExato` **com** as cores a perguntar (`lista_de_cores`); com cor escolhida ou cor única, vazio. Preços diferentes seguem como antes (`PedirCor`, insiste uma vez, depois a mais cara) |
| `MotivoTransferencia.CONSULTA_FALHOU` e `MOTIVOS_DA_IA` | `transferencia.py` | Motivo só do código (a consulta falhou duas vezes); fora de `MOTIVOS_DA_IA`, então a IA não o dá a `chamar_vendedor` e `motivo_valido("consulta_falhou")` devolve `None` |
| `FatosOnboarding.garantia_cadastrada` e `PENDENCIA_GARANTIA` | `onboarding.py` | A aba `loja` ganha a pendência `"Garantia"` (junto com as do item `perfil` do checklist) enquanto `garantia_cadastrada` for falso; `pendencias_envio` a mostra como "Loja: Garantia" |

Dependências: `relogio_turno.py` importa só `retirada.py`; `garantia.py` importa só `intencoes.py`. Puras, sem IO.

Quem usa: `application/agente/processar_conversa.py` e `prompt.py` (relógio), `turno/validacao_saida.py` (`garantia_divergente`, `frase_da_garantia`), `application/onboarding/casos_de_uso.py` (`garantia_cadastrada`), `ferramentas/{negociacao,concorrente,preco,usado,recomendacao,interesse}.py` e `turno/falha_consulta.py`. Fluxos em [agente.md](agente.md).

### 33. Mensagem sem resposta e mídia que a IA não abre (`resiliencia.py`, `midia.py`, M41)

**Visão leiga:** o dono não aceita que a primeira mensagem de um cliente fique sem resposta. Duas regras novas, simples e sem IA, decidem o que fazer quando algo dá errado: (1) se a IA falhou ou demorou demais numa mensagem, ela tenta **mais uma vez**; se falhar de novo, a conversa vai para o vendedor com uma frase fixa ao cliente; (2) se o cliente manda um vídeo, uma localização ou um contato (coisas que a IA não consegue ler), o código manda o vendedor assumir na hora, sem gastar uma chamada ao LLM. Figurinha e reação só merecem resposta quando são a primeira coisa que o cliente manda (a IA cumprimenta).

| Item | Onde | O que faz |
|---|---|---|
| `decidir_apos_falha(falhas_na_mensagem) -> AposFalha` | `resiliencia.py` | `falhas_na_mensagem` conta a falha que acabou de acontecer (1 = a primeira). Menos de `MAX_TENTATIVAS_POR_MENSAGEM` (2): `NOVA_TENTATIVA`; 2 ou mais: `VENDEDOR`. Zero também dá nova tentativa |
| `SEM_RESPOSTA_APOS` | `resiliencia.py` | `timedelta(minutes=5)`: quanto tempo a mensagem pode ficar sem resposta antes de a varredura agir |
| `MSG_TURNO_FALHOU` | `resiliencia.py` | Frase fixa ao cliente na 2ª falha: "Vou pedir pro vendedor te responder, ele já te chama." |
| `TipoNaoSuportado` | `midia.py` | `VIDEO`, `LOCALIZACAO`, `CONTATO`, `FIGURINHA`, `REACAO` |
| `marcador(tipo)` / `ler_marcador(texto)` | `midia.py` | O texto gravado no lugar da mídia (`[cliente enviou um vídeo]`, `[cliente enviou uma localização]`, `[cliente enviou um contato]`, `[cliente enviou uma figurinha]`, `[cliente reagiu a uma mensagem]`) e o inverso (aceita espaço nas pontas; texto comum devolve `None`) |
| `nome_do_tipo(tipo)` | `midia.py` | "vídeo", "localização", "contato"... para a frase ao vendedor |
| `acao_para_midia(tipo, *, primeira_mensagem, dono_ia) -> AcaoMidia` | `midia.py` | Vídeo, localização, contato: `TRANSFERIR` (IA atende) ou `AVISAR` (vendedor atende; aviso sem nova transferência). Figurinha e reação: `ATENDER` se for a 1ª mensagem do cliente, senão `IGNORAR` (independe do dono) |

Puras, sem IO (`resiliencia.py` e `midia.py` não importam nada do projeto). Quem usa: `application/agendamento.py` e `application/varredura_sem_resposta.py` (a regra de falha), `application/whatsapp.py` e `application/agente/turno/midia_nao_suportada.py` (a mídia), `application/handoff.py` (`ler_marcador`/`nome_do_tipo` para o texto ao vendedor). A frase `MSG_MIDIA_NAO_SUPORTADA` ("Vou chamar alguém da equipe pra ver isso com você.") mora no gancho, não no domínio. Fluxo completo em [atendimento-handoff.md](atendimento-handoff.md) e [canais.md](canais.md).

### 34. Erros apontados e regras da equipe (`apontamentos.py`, M43)

**Visão leiga:** quando a loja diz "essa resposta da IA está errada", o código precisa decidir três coisas sem LLM: o que a loja pode escrever (resposta certa obrigatória, tamanhos máximos), quando o apontamento ainda pode ser mexido (só enquanto a equipe não decidiu) e quantas regras uma loja pode ter (30, de até 300 caracteres). O módulo é puro e o fluxo completo está em [apontamentos.md](apontamentos.md).

| Item | O que faz |
|---|---|
| `validar_apontamento(correcao, motivo)` | Corta espaços; correção vazia levanta `ApontamentoInvalido("correcao", ...)`; motivo em branco vira `None`; acima de 2000 (correção) ou 1000 (motivo) caracteres, 422 |
| `validar_regra(texto)` | Vazio ou acima de 300 caracteres levanta `ApontamentoInvalido("regra", ...)` |
| `conferir_limite_regras(quantidade_atual)` | `LimiteDeRegras` com 30 ou mais |
| `decidir(atual, nova, nota)` | Só de `pendente` para `virou_regra`, `nao_e_erro` ou `resolvido` (`pendente` como destino é `ApontamentoInvalido("situacao")`); fora de pendente, `ApontamentoTravado`. Devolve a nota validada (até 1000) |
| `pode_editar(situacao)` / `conferir_pendente(situacao)` | Editar e retirar só valem pendentes |

Sem IO e sem imports do projeto (só `enum`). A anonimização da fila do admin não é daqui: usa `domain/anonimizar.py`.

### 35. Horário de atendimento da IA (`horario_ia.py`, M44)

**Visão leiga:** a loja diz em que dias e horas a IA responde. O domínio só sabe responder duas perguntas, sem relógio próprio (a hora local vem de fora): "a IA atende agora?" e "desde quando o horário está fechado?" (para o aviso ao vendedor sair uma vez por período fechado, e não a cada mensagem).

| Item | O que faz |
|---|---|
| `FaixaIa(inicio, fim)` | Uma janela no mesmo dia; o início é inclusivo e o fim exclusivo (às 18:00 em ponto já está fechado) |
| `HorarioIa(dias)` | `None` = 24h; senão 7 posições (0 = segunda, como `date.weekday()`), cada uma com uma faixa ou `None` (fechado). Valida no `__post_init__`: 7 dias (`dias`), `inicio < fim` (`dias[i].fim`), ao menos um dia aberto (`dias`); erro é `HorarioIaInvalido(campo, mensagem)` |
| `ia_no_horario(h, agora)` | `agora` é a hora local (naive); 24h sempre atende |
| `inicio_do_fechamento(h, agora)` | Fim da última janela antes de `agora` (procura até 8 dias para trás); `None` em 24h ou se a IA está no horário |
| `SituacaoIa` | `ATENDE`, `NAO_LIBERADA`, `FORA_DO_HORARIO` (o que a `GuardaLiberacao` devolve) |
| `RETOMADA_MAXIMA`, `EVENTO_FORA_DO_HORARIO`, `EVENTO_RETOMOU_HORARIO` | 72 h e os dois eventos do lead |

Sem IO e sem imports do projeto. Detalhes do fluxo em [horario-ia.md](horario-ia.md).

### 36. Curadoria do eval (`eval_curadoria.py`, spec 036)

**Visão leiga:** o admin confere se o juiz do eval acerta e decide quais casos valem. As contas dessa conferência (a nota de concordância, "o dataset está pronto?", "pode rodar mais uma rodada hoje?") são funções puras, com teste, e não ficam na tela nem no banco. Visão do módulo inteiro em [curadoria-eval.md](curadoria-eval.md).

| Item | O que faz |
|---|---|
| `concordancia(marcacoes)` | `concordo / (concordo + discordo)` com 2 casas e `ROUND_HALF_UP`; só marcações de `CRITERIO` entram (checagem de código é determinística); sem marcação, `taxa = None` |
| `situacao_curadoria(decisao, hash_atual)` | `PENDENTE` sem decisão, `PENDENTE_MUDOU` se o hash da decisão não é o do caso de hoje, senão a situação decidida |
| `tentativa_revisada`, `caso_revisado` | Todos os critérios do juiz e as checagens aplicáveis marcados; o caso conta se alguma tentativa **válida** está revisada |
| `golden_pronto(itens, decisoes, marcacoes)` | `Prontidao(pronto, faltas)`: casos não arquivados todos `APROVADO` e revisados, concordância ≥ 0,90 sobre a razão exata (`CONCORDANCIA_MINIMA`) e uma rodada existente; as faltas são `caso_pendente`, `caso_sem_revisao`, `concordancia_baixa` e `sem_rodada` |
| `pode_rodar`, `conta_no_limite`, `rodadas_no_limite`, `inicio_do_dia` | Uma rodada por vez e no máximo `LIMITE_RODADAS_DIA` (3) por dia de Brasília; `FALHOU` com custo 0 não conta |
| Tipos | `SituacaoRodada`, `SituacaoCaso`, `SituacaoCuradoria`, `AlvoMarcacao`, `Gravidade`, `Marcacao`, `DecisaoCaso`, `CriterioRubrica`, `Concordancia`, `Falta`, `Prontidao`, `Permissao`; constante `TETO_RODADA_US` (1,00) |

Sem IO; importa só `app.domain.metricas` (o `FUSO` de Brasília).

### 37. Conversa direta: mais cara, condição e uma pergunta por mensagem (`preco_aparelho.py`, `preferencia.py`, `repeticao.py`, `ficha.py`, `pergunta_pendente.py`, `perguntas_resposta.py`, spec 037)

**Visão leiga:** o aparelho passa a ser definido uma etapa por mensagem (capacidade, condição, cor, data), e o que o cliente deixa em aberto não trava: com "tanto faz" ou silêncio, o código escolhe a opção **mais cara** (**superado pela spec 066:** hoje é a mais em conta que atende o uso; seção 47) e o cliente é avisado em meia frase ("te passo o valor do novo; se preferir o seminovo, me avisa"). Além disso o domínio agora sabe contar quantas perguntas a resposta da IA faz, para o sistema pedir uma reescrita quando vierem duas. Fluxo completo em [agente.md](agente.md#conversa-direta-spec-037).

| Item | O que faz |
|---|---|
| `opcao_mais_cara(itens, campo) -> ItemEstoque` *(removida na spec 066; `opcao_padrao` ocupa o lugar)* | O item de maior `preco_pix`; empate: o primeiro na ordem do estoque; `ValueError` com a lista vazia. `campo` (`CampoPreferencia`) só rotula a etapa na mensagem de erro; a escolha é sempre pelo preço |
| `frase_assumida(campo, item, pelo_uso=False) -> str` | (spec 066: `pelo_uso` acrescenta "(pelo uso que você me contou)" à capacidade.) Meia frase pronta: condição ("te passo o valor do novo; se preferir o seminovo, me avisa"), capacidade ("te passo o valor do de 256GB; se preferir outra capacidade, me avisa") ou cor ("te passo o valor na cor rosa; se preferir outra, me avisa", com `cor_ao_cliente`). `ValueError` para outro campo ou para cor sem cor |
| `CampoPreferencia.CONDICAO` | "Tanto faz" na condição; tópicos em `_TOPICOS`: `condicao`, `novo`, `nova`, `seminovo`, `usado` |
| `AssuntoPergunta.CONDICAO`, `CAMPO_DO_ASSUNTO` | Assunto "novo ou seminovo?" (a pergunta é reconhecida por `seminov*`, "novo(a)(s) ou" e "ou (o\|a) novo(a)"; a resposta, por `novo`, `seminovo`, `usado`, `lacrado`); `CAMPO_DO_ASSUNTO` liga capacidade, condição e cor ao campo de preferência que o gancho `repeticao` grava quando o cliente os ignora. A data **não** está no mapa: segue travando |
| `pendencias(ficha)` | A data da compra vem antes da troca |
| `perguntas_da_resposta(texto) -> list[str]` | As frases que terminam em "?" (com aspas ou parênteses depois ainda fechando a mesma pergunta) seguido de espaço ou do fim do texto; a frase acaba em ponto, "!" ou "?" seguidos de espaço, ou em quebra de linha. O "?" de uma URL (`a?id=3`) não conta. **Spec 052:** uma frase com duas orações interrogativas emendadas por " e " (as duas abrem como pergunta) conta como duas |
| `mais_de_uma_pergunta(texto) -> bool` | Duas perguntas ou mais, sem contar o cumprimento curto (`abertura.e_pergunta_de_cumprimento`). **Não confundir** com `domain/qualidade/checagens.py::mais_de_uma_pergunta` (checagem da qualidade da IA, que recebe uma `ConversaAnalisada` e devolve violações): mesmo nome, regra e assinatura diferentes |

Remoções: `ultimas_unidades` e `ULTIMAS_UNIDADES_MAX` (`catalogo.py`) e `DoisPrecos` (`preco_aparelho.py`).

### 38. Cadastro do ERP por loja (`cadastro_erp.py`, `cadastro_erp_traducao.py`, `cadastro_erp_validacao.py`, spec 042)

Cada loja escreve o cadastro do ERP do seu jeito; o domínio decide, **com as regras da loja**, se um item vira aparelho, **pendente** (a loja confirma) ou descarte. Funções puras, sem IO; o adaptador do ERP só converte o item cru em `ItemCadastro`.

| Função | O que decide |
|---|---|
| `traduzir(item, regras)` | Ordem: ignorado, acessório/peça/serviço, tipo (celular/fora/desconhecido que parece celular), quantidade, preço, disponibilidade, modelo e marca, capacidade, estado, cor. Qualquer dúvida em tipo, disponibilidade, modelo, marca, capacidade ou estado vira `Pendente` com os motivos; cor nunca é pendência |
| `aplicar_decisao(regras, decisao, item)` | Transforma `Confirmar`, `NaoECelular`, `VoltarParaFila`, `ClassificarTipo`, `ClassificarDisponibilidade` e `Corrigir` em regras novas (devolve outra instância) |
| `assinatura(item)` | sha256 dos campos que a tradução lê (sem preço, quantidade nem bateria); se mudar, a correção e a sugestão daquele item deixam de valer |
| `chave_modelo`, `marca_do_nome`, `capacidade_da_descricao`, `estado_da_descricao` | Extratores: a chave tira IMEI, números de 8+ dígitos, capacidade, RAM/ROM, estado e cor; capacidade e estado da descrição só valem sem ambiguidade |
| `validar_sugestao`, `pode_sugerir`, `caiu_mais_da_metade`, `avaliar_alertas` | Conferem a sugestão da IA campo a campo (modelo até 80 caracteres e sem número de 8+ dígitos; marca da lista; capacidade conhecida), o teto diário, a queda de mais da metade e os alertas (`nada_importado`, `queda_forte`, `pendentes_antigos` com mais de 24 h) |

`RegrasCadastroErp.padrao()` reproduz o comportamento de antes (tipo `celular`, "disponivel para venda"). Detalhes, diagramas e pegadinhas em [cadastro-erp.md](cadastro-erp.md).

### 39. Perguntas no tom da loja, bateria por cor e condição só quando escolhida (`perguntas.py`, `estoque.py`, `repeticao.py`, `preco_aparelho.py`, spec 050)

**Visão leiga:** três correções vindas de uma conversa real (2026-12-16). (1) As perguntas prontas da qualificação (capacidade, condição, cor, data, troca, pagamento) saíam sempre no mesmo tom, mesmo quando o dono tinha pedido uma loja descontraída com muito emoji; agora o código escolhe a versão formal, neutra ou descontraída e põe o emoji pela política da loja. (2) O cliente perguntou "o seminovo tem quanto de % de bateria?" e o sistema entendeu que ele **escolheu** o seminovo; agora pergunta não é escolha. (3) A bateria dos seminovos passou a sair **por cor** ("White Titanium: bateria 90%"), em vez de uma lista solta de percentuais que a IA negava ter. No ritmo "consultivo" da loja, o código também faz a pergunta do uso antes das opções.

| Item | O que faz |
|---|---|
| `Pergunta` (`StrEnum`) | `USO`, `CAPACIDADE`, `CONDICAO`, `COR`, `DATA`, `TROCA`, `PAGAMENTO` |
| `texto_da_pergunta(pergunta, *, fonte, tom, emoji, motivo=False, cores=()) -> str` | Fonte do estilo diferente de `LOJA` (sem perfil, ou rapport seguindo o cliente): o texto de sempre ("Pra" para o cliente informal ou de gíria, "Para" para os outros; igual ao que `preco.py` e `estoque.py` montavam). Fonte `LOJA`: a coluna vem do tom (`FORMAL` formal; `INFORMAL` e `GIRIA` descontraído; o resto neutro), e o emoji fixo da pergunta entra no fim **só na política `LIVRE`** (nas demais a IA cuida do emoji do resto da mensagem). `motivo` traz a justificativa na mesma frase ("Para te passar o valor certinho, ..."), usada no bloqueio do preço |
| `escolheu_condicao(fala, condicao) -> bool` | A fala escolhe a condição ("quero o seminovo", "vou de novo", "seminovo") e não só a cita numa pergunta ("o seminovo tem quanto de bateria?") nem a nega ("não quero usado"). Verbo de escolha vence a palavra de pergunta; negação nas 3 palavras antes da condição anula. **Na dúvida, `False`**: a IA repete a pergunta da condição (custa uma mensagem), em vez de assumir uma escolha que o cliente não fez. `respondeu` (gancho `repeticao`) também deixou de contar pergunta sobre a condição como resposta, e `ignoradas` não a conta como pergunta ignorada (`_perguntou_da_condicao`): sem "tanto faz", sem nota de "assuma a mais cara" e sem apagar a pergunta da etapa. A análise de qualidade (`qualidade/checagens.py`) usa a mesma regra |
| `BateriaDaCor(cor, baterias)`, `baterias_por_cor(itens)` | Bateria dos seminovos disponíveis por cor: percentuais distintos do maior para o menor; `baterias` vazia = a cor tem seminovo mas o cadastro não traz o dado. Ordem das cores = a de `lista_de_cores` (mais unidades primeiro, contando todos os itens); o nome é o que o cliente lê ("Preto", "White Titanium"). Cor não informada não entra |
| `deve_perguntar_uso(ritmo, uso_na_ficha, ja_perguntado)` e `FaltaDado("uso")` | Ritmo `CONSULTIVO`, uso ainda não dito e pergunta ainda não feita nesta conversa: o código faz a pergunta do uso primeiro (`decidir_preco(perguntar_uso=True)` devolve `FaltaDado("uso")`). Se o cliente pula a pergunta, ela não se repete |

`domain/estoque.py` importa `catalogo` e `cores` **dentro** de `baterias_por_cor` (eles importam `estoque`; no topo fecharia o ciclo). Quem monta os textos e grava o estado é a camada de aplicação: ver [agente.md](agente.md#voz-da-loja-nas-perguntas-prontas-seminovo-só-quando-escolhido-e-bateria-por-cor-spec-050).

### 40. Pendência humana da conversa (`pendencia.py`, spec 047)

**Visão leiga:** quem atende deixa a aba Conversas aberta o dia todo e precisa ver, sem procurar, **o que está esperando por ele**. O domínio responde, para cada conversa e **para quem está olhando**, três perguntas: ela é **nova** para mim (me atribuíram e eu ainda não abri)? Quantas mensagens do cliente chegaram **depois** da última vez que a abri? A IA chamou um vendedor e **ninguém assumiu**? É como a caixa de entrada do e-mail: o número e o selo são de cada pessoa, não da conversa. Se o gerente abre a conversa da Ana, ela continua "Nova" para a Ana.

| Item | O que faz |
|---|---|
| `Pendencia` (`frozen dataclass`) | `nova` (bool), `nao_vistas` (int), `aguardando_sem_vendedor` (bool) e `nova_do_vendedor` (bool, só para o gerente). `Pendencia.vazia()` é tudo falso/zero |
| `pendencia_de(*, papel, vendedor_do_login, dono, vendedor_do_lead, atribuido_em, visto_do_login, visto_do_dono, dono_tem_login, mensagens_cliente, admin=False) -> Pendencia` | `admin`: sempre vazia. `aguardando_sem_vendedor` = `dono == "vendedor"` e nenhum vendedor atribuído (vale para todos). `minha` = o vendedor do login é o do lead; só nas minhas: `nova` = há `atribuido_em` e o login não abriu depois dele (`visto` nulo ou anterior); `nao_vistas` = mensagens do cliente **depois do maior** entre `atribuido_em` e o visto do login (sem nenhum dos dois, nada conta). `nova_do_vendedor` = gerente, conversa de outro vendedor **com login ativo**, e esse login ainda não abriu depois da atribuição |
| `precisa_de_voce(p) -> bool` | `nova` ou `nao_vistas > 0` ou `aguardando_sem_vendedor`. A `nova_do_vendedor` **não** entra (é informação do gerente, não tarefa dele): fica de fora do bloco "Precisa de você" e do número do menu |

Regras de borda: `atribuido_em` nulo (atribuição anterior à migration 0032, sem backfill) conta como **vista**, para ninguém começar o dia com dezenas de "Nova" do passado; o visto do login nunca é de outro login; o admin geral nunca tem pendência. O papel entra como `Papel` de [`acesso.py`](#25-acesso-às-rotas-de-loja-acessopy-m26). Quem alimenta a função (consultas por loja) e os endpoints estão em [painel-api.md](painel-api.md#pendência-humana-e-visto-spec-047); o desenho do visto no banco, em [database.md](../database.md).

### 41. Próximo passo único do turno (`proximo_passo.py`, spec 052)

**Visão leiga:** caso real do dono (2026-12-17): o cliente pediu um modelo que a loja não tem, e a IA respondeu "Como posso te chamar **e** quer conferir esse modelo?". Duas ordens de pergunta chegaram juntas à IA: a busca no estoque mandou "terminar com uma pergunta" (oferecer o modelo parecido) e o gancho do nome mandou perguntar o nome. Cada regra do turno dava a sua ordem, sem prioridade entre elas, e a IA juntou as duas. Agora existe **um único ponto** que escolhe o que a resposta persegue neste turno, o `decidir`. Pense num **gerente de fila**: os ganchos e as ferramentas só levantam a mão e dizem "eu sei de algo que pode ser o próximo passo" (um `Candidato`, um dado, não um texto); quem escolhe é o gerente, numa ordem de prioridade fixa e testada. O código decide **o que** perguntar; a IA decide **como** escrever (o objetivo traz uma pergunta-modelo, e ela adapta as palavras sem mudar o assunto).

Funções e tipos puros, sem IO (`backend/app/domain/proximo_passo.py`):

| Item | O que faz |
|---|---|
| `Passo` (`StrEnum`) | Os 35 passos possíveis. Pessoa: `NOME`, `USO`. Aparelho: `MODELO`, `CAPACIDADE`, `CONDICAO`, `COR`, `ESCOLHER_OPCAO`, `ACEITA_OPCAO_UNICA` (spec 059: "Serve pra você?", a loja só tem uma opção), `OFERECER_EQUIVALENTE`, `ACEITA_COR`, `ORCAMENTO`, `MARCA`, `SEGUIR_COM_RECOMENDACAO`. Compra: `DATA`, `TROCA`, `PAGAMENTO_TIPO`, `PAGAMENTO_PARCELAS`, `PAGAMENTO_ENTRADA`. Usado: `USADO_MODELO`, `USADO_CAPACIDADE`, `USADO_TELA`, `USADO_TRASEIRA`, `USADO_CARCACA`, `USADO_BATERIA`, `CONFIRMAR_LEITURA_IMAGEM`, `FOTO_NITIDA`. Negociação e fechamento: `VALOR_CONCORRENTE`, `ACEITA_OFERTA` ("Vamos prosseguir com essa oferta?" desde a spec 077; antes "Fechamos assim?"), `VER_UPGRADE`, `FICHA_CORRETA`, `ENTREGA`, `HORARIO_RETIRADA`. Depois da venda: `DATA_RETORNO`, `INDICAR`. E `NENHUM` (nada a perguntar) |
| `MotivoSemPergunta` | Por que o passo é `NENHUM`: `AMEACA`, `HANDOFF`, `ACORDO`, `DESPEDIDA`, `CONTRAPROPOSTA`, `DOCUMENTO` (a ficha e o fechamento, que saem literais). `_PROIBEM_PERGUNTA` = `AMEACA`, `CONTRAPROPOSTA`, `HANDOFF` e `DOCUMENTO`: aí a resposta **não pode** ter pergunta; `ACORDO`, `DESPEDIDA` e `NENHUM` sem motivo só não cobram pergunta (ela é permitida) |
| `Candidato(passo, origem, detalhe, motivo)` | O que uma ferramenta ou gancho sabe sobre o próximo passo. `origem` é só rastro e teste (`"estoque"`, `"desconto_pedido"`). `detalhe` (mapa de texto) traz os fatos que a pergunta precisa: `modelo` (oferecer o equivalente), `cor` (aceitar a cor), `cores` (a lista "preto, azul, branco" da pergunta da cor), `opcoes`, `motivo="preco"` (a pergunta leva a justificativa "Para te passar o valor certinho, ...") e `pagamento="vista_ou_simulacao"`; o resto só vai para o texto do objetivo. `motivo` só vale com o passo `NENHUM` |
| `ModoResposta` | Só `NORMAL`. **Spec 056:** `FATOS_E_NOME` e `SO_CUMPRIMENTO` (a primeira resposta sem nome, por ritmo) **saíram**: essa resposta agora é a abertura fixa do código (seção 19), sem LLM. O campo `Objetivo.modo` continua, para o rastro |
| `SituacaoTurno` | A entrada do decisor: `ficha`, `nome_conhecido` (nome no estado **ou** primeiro nome do perfil do WhatsApp), `nome_perguntado`, `ritmo` (da voz da loja; sem perfil, `DIRETO`), `uso_perguntado`, `oferta_no_ar`, `oferta_aceita` e `ficha_mostrada` (spec 077; `proposta_apresentada` saiu da situação), `pular` (pendências cujo assunto o cliente ignorou), `formas_aceitas`, `estilo` (tom e emoji da pergunta-modelo, spec 050) e `candidatos` |
| `Objetivo` | A saída: `passo`, `modo`, `pergunta_modelo` (no tom do turno; `None` com `NENHUM`), `detalhe` e `motivo`. `pergunta_opcional` (spec 066); `cobra_pergunta` = passo diferente de `NENHUM` **e** sem `pergunta_opcional`; `proibe_pergunta` = `NENHUM` com um dos motivos que proíbem |
| `decidir(situacao) -> Objetivo` | A ordem de prioridade abaixo |
| `texto_do_objetivo(objetivo) -> str` | O bloco que o LLM lê, na mensagem de estado e no resultado de cada ferramenta: "OBJETIVO DO TURNO: <descrição do passo> (<detalhe>)." e a linha `Pergunta (modelo; adapte as palavras sem mudar o assunto e não faça outra pergunta): "<pergunta-modelo>"`. Com `NENHUM` e pergunta proibida: "...; não faça nenhuma pergunta nesta resposta."; sem proibição: "...não há pergunta obrigatória.". **Spec 076:** a instrução da pergunta-modelo pede "com o motivo de perguntar" (`_COMO_PERGUNTAR`), exceto quando o passo preferido é `COR`, `CAPACIDADE` ou `CONDICAO` (`_PASSOS_SEM_MOTIVO`, `_COMO_PERGUNTAR_SEM_MOTIVO`) |
| `candidato_da_ficha(ficha, origem) -> Candidato \| None` | O candidato da primeira pendência que vale perguntar; `None` com a ficha completa. É o que as ferramentas devolvem quando o próximo passo é só "o que falta na ficha" |
| `passo_da_pendencia(pendencia, ficha) -> Passo` | O passo que cobre a pendência (`APARELHO_MODELO` vira `MODELO`, `ESTOQUE_CONFIRMADO` vira `COR`, `TEM_TROCA` vira `TROCA`...). Com a cor já dada, ou "tanto faz" na cor, o que falta do estoque é `ESCOLHER_OPCAO` |
| `ja_resolvido(candidato, ficha) -> bool` | EQ-389 (revisão do PR #490): diz se a ficha já responde o que o candidato perguntaria (`COR`/`ESCOLHER_OPCAO` com o sku confirmado, `CAPACIDADE`, `CONDICAO`, `OFERECER_EQUIVALENTE` só quando a ficha tem um modelo diferente do `pedido` e do `na_ficha` do candidato (o aparelho que a ficha tinha quando a oferta nasceu; o `consultar_estoque` grava o iPhone conhecido sem estoque antes de oferecer o equivalente; sem `pedido` a oferta nunca cai), `USO`, `ORCAMENTO` com `ficha.orcamento_max` preenchido (spec 060: quem já disse o valor não ouve a pergunta de novo), e os passos de pendência quando ela sumiu de `pendencias(ficha)`). O `decidir` descarta, antes das regras, os candidatos novos e o passo adiado já resolvidos; `ACEITA_OFERTA`, `HORARIO_RETIRADA`, `FICHA_CORRETA`, `VALOR_CONCORRENTE` e `NENHUM` nunca contam como resolvidos |

**Ordem de prioridade do `decidir`** (a primeira regra que vale ganha):

```mermaid
flowchart TD
    A["SituacaoTurno"] --> B{"algum candidato NENHUM?<br/>(ameaça, handoff, acordo,<br/>despedida, contraproposta, documento)"}
    B -- sim --> N0["NENHUM, com o motivo"]
    B -- não --> C{"candidato VALOR_CONCORRENTE?"}
    C -- sim --> V["VALOR_CONCORRENTE (o nome espera)"]
    C -- não --> E{"há candidatos?"}
    E -- sim --> E2{"cliente sem modelo, candidato<br/>ORCAMENTO ou MARCA, uso nem dito<br/>nem perguntado? (spec 063)"}
    E2 -- sim --> US0["USO (o candidato fica adiado)"]
    E2 -- não --> U["o ÚLTIMO candidato que chegou"]
    E -- não --> F{"nome pendente e (uso ou pendência a perguntar)?"}
    F -- sim --> NM2["NOME (modo NORMAL)"]
    F -- não --> G{"consultivo, uso não dito nem perguntado,<br/>aparelho ainda não escolhido?"}
    G -- sim --> US["USO"]
    G -- não --> H{"primeira pendência da ficha<br/>(sem pular, sem NUNCA_PERGUNTADAS)?"}
    H -- sim --> P["o passo da pendência"]
    H -- não --> K{"ficha completa (spec 077)"}
    K -- "acordo ou pedido confirmado" --> N1["NENHUM sem motivo<br/>(pode perguntar, não é cobrada)"]
    K -- "ficha mostrada" --> FC["FICHA_CORRETA"]
    K -- "oferta no ar sem aceite" --> AO["ACEITA_OFERTA"]
    K -- "oferta aceita ou ainda não feita" --> PR["NENHUM, motivo PROPOSTA<br/>(chamar calcular_proposta)"]
```

- **O nome nunca bloqueia nem insiste.** **Spec 056:** a primeira resposta sem nome é a abertura fixa (`turno/abertura.py`, que já grava `nome_perguntado`), então o decisor não tem mais a regra "na primeira resposta o nome ganha dos candidatos" nem os modos dela: o nome só vira objetivo no primeiro turno livre (por exemplo, a parada na 1ª mensagem, quando a abertura não saiu). Nome já perguntado (`nome_perguntado`) nunca mais vira objetivo.
- **Vale o último candidato.** Os ganchos `antes` entram primeiro e as ferramentas, na ordem em que rodaram; a de depois vence. Os casos de parada (handoff, acordo e despedida) saem do estado e das falas do turno (`turno/objetivo.py::_candidatos_de_parada`), e `chamar_vendedor` e `fechar_acordo` bem-sucedidos viram candidatos `NENHUM` (menos o `chamar_vendedor` que só avisou o atendente, com `conversa_segue_com_voce`, spec 080).
- **Pergunta-modelo: uma tabela só**, em três fontes. (1) `_DA_FICHA`: a frase pronta da pendência (`pergunta_pendente.pergunta_da_pendencia`, sem tom próprio: modelo do usado, capacidade do usado, tela, traseira, carcaça, bateria, parcelas e entrada). (2) `_COM_TOM`: as perguntas com versão formal, neutra e descontraída de `perguntas.py` (uso, capacidade, condição, cor, data, troca; `motivo=True` com `detalhe["motivo"] == "preco"`; `cores` com `detalhe["cores"]`). (3) frases fixas (`_FRASES_FIXAS`: "Como posso te chamar?" (formal: "Como posso lhe chamar?"), orçamento, marca, "Fechamos assim?", "Qual valor você viu na outra loja?", ficha correta, entrega, horário da retirada (com `opcoes` no detalhe: "Qual dessas opções fica melhor para você?"), retorno, indicação) e as montadas na hora (`OFERECER_EQUIVALENTE` "Quer conferir o <modelo>?", `ACEITA_COR` "Aceita a cor <cor>?", `ESCOLHER_OPCAO` "Qual dessas opções prefere?", `PAGAMENTO_TIPO` com as formas da loja, ou a versão "à vista ou simulação" do `perguntas.py`).
- **A pergunta do `NOME`** sai formal só com o tom `formal`. A "Como posso te chamar?" da abertura é fixa (`texto_da_abertura`), sem versão formal.

**Verificação de quantas perguntas** (`perguntas_resposta.py`): desde a spec 052 uma frase com duas orações interrogativas ligadas por " e " conta como **duas** perguntas ("Como posso te chamar e quer conferir esse modelo?"). Só divide quando as **duas** metades abrem como pergunta (palavra interrogativa ou verbo de pergunta: `_ABRE_PERGUNTA`) e a segunda tem pelo menos 2 palavras (**spec 054, EQ-397:** a segunda metade tem de abrir com **verbo de pergunta** (`_ABRE_SEGUNDA_VERBO`: quer, pode, posso...), ou com interrogativa **se a primeira também abre com uma** (`_e_segunda_pergunta`); "Posso te mandar as fotos e você me diz qual prefere?" e "Quer saber como funciona a troca e quanto vale o seu?" são uma pergunta só, porque a segunda metade só completa o pedido da primeira); "Qual cor e capacidade?" e "..., mas posso te mostrar o 17 Pro e quer conferir?" continuam sendo uma. Quem usa o decisor, o verificador do objetivo e o que o turno faz com o resultado: [agente.md](agente.md#próximo-passo-único-uma-pergunta-por-turno-spec-052).

**`inserir_antes_da_pergunta(texto, frase)`** (spec 054, `perguntas_resposta.py`): a `frase` entra antes da **última** frase que termina em pergunta de verdade (o cumprimento curto "tudo bem?" e o "?" de uma URL não contam); sem pergunta, vai no fim. O resto do texto fica idêntico (mesma ordem, mesmas frases) e a frase leva o mesmo espaço (simples ou quebra de linha) que separava a pergunta da anterior. Quem usa: `turno/preco_pedido.py` e `turno/cor_mais_barata.py`, a rede mínima do valor em dinheiro ([agente.md](agente.md#o-código-não-reescreve-a-resposta-da-ia-spec-054)).

### 42. Horário da loja em grade e ganho fora do horário (`horario_loja.py`, `fora_do_horario.py`, spec 053)

**Visão leiga:** até a spec 053 o horário da loja era um texto que cada dono escrevia do seu jeito ("Segunda a sexta: 9h às 19h; Domingo e feriados: Fechado") e que o código só lia em parte. Agora é uma **agenda de 7 dias** (aberto ou fechado, hora de abrir e de fechar) mais uma observação curta. O domínio cuida de quatro coisas: validar a agenda, **converter o texto antigo** quando dá para entender tudo, **escrever o horário em frase** para o cliente ("Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado") e **contar o que a IA atendeu com a loja fechada**. Tudo puro, sem IO. A tela e a rota estão em [config-loja.md](config-loja.md) e [painel.md](../painel.md); a conta do Desempenho, em [painel-api.md](painel-api.md) e [../desempenho.md](../desempenho.md).

**`horario_loja.py`** (importa só `retirada.FaixaHorario`):

| Item | O que faz |
|---|---|
| `GradeLoja(dias, observacao)` | `dias` = 7 posições (0 = segunda, como `date.weekday()`), cada uma `FaixaHorario` ou `None` (fechado). Valida no `__post_init__`: 7 dias (`dias`), `abre < fecha` (`dias[i].fim`: "deve ser depois do início"), ao menos um dia aberto (`dias`), observação com no máximo 200 caracteres depois do `strip` (`observacao`). Erro é `HorarioLojaInvalido(campo, mensagem)`, com o nome do campo como a API e o painel o usam (`dias[3].fim`) |
| `GradeLoja.para_mapa()` | O formato canônico gravado em `perfil_loja.horarios`: `{"seg": "09:00-18:00", "sab": "09:00-13:00"}` (dia fechado fica de fora) |
| `GradeLoja.de_mapa(mapa, observacao="")` | A grade de um mapa canônico, ou `None` se o mapa está vazio, se alguma chave não é `seg`..`dom`, se algum valor foge de `HH:MM-HH:MM` ou se a grade resultante não passa na validação. É o teste "isto é grade ou ainda é texto livre?" |
| `converter_texto_livre(mapa)` | Conversão **conservadora** do texto antigo: devolve a grade equivalente **só se entende tudo**; qualquer dúvida devolve `None` e o texto antigo fica intacto. Entende chaves como `Segunda a sexta`, `Seg a Sex`, `seg-sex`, `Sábado`, `Domingo e feriados`, `Todos os dias`; valores como `9h às 19h`, `9h-18h`, `09:00 - 18:00`, `9:30 às 18h`, `Fechado`/`Folga`/`Sem atendimento`. Dia não citado fica fechado; dia citado duas vezes, intervalo invertido, hora inválida ou chave desconhecida são ambiguidade (`None`). Feriado vira a observação (`Feriados: fechado` ou `Feriados: 9h às 13h`); dois trechos de feriado, `None`. O mapa já canônico volta como a grade equivalente |
| `texto_do_horario(mapa, observacao="")` | O horário em frase para o cliente e para o prompt. Canônico: dias seguidos com a mesma faixa se juntam (`Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado`), com a observação depois de um ponto (`... domingo fechado. Feriados: fechado`). Fora do padrão: `chave: valor; chave: valor` como a loja escreveu (mais a observação) |
| `faixa_legivel(faixa)` | `das 9h às 18h`; com minutos, `das 9h30 às 18h` |

```mermaid
flowchart TD
    A["perfil_loja.horarios (dia -> texto)"] --> B{"GradeLoja.de_mapa entende?"}
    B -- sim --> C["grade canônica"]
    B -- não --> D{"converter_texto_livre entende tudo?"}
    D -- sim --> E["grade + observação (migration 0033 grava o canônico)"]
    D -- não --> F["texto antigo intacto<br/>(a loja vê o aviso e refaz a grade)"]
    C --> G["texto_do_horario: frase para o cliente e o prompt"]
    E --> G
    F --> H["texto_do_horario: 'chave: valor' como foi escrito"]
```

**`fora_do_horario.py`** (importa `metricas.FUSO`, `relogio_turno.situacao_loja` e `retirada.HorarioFuncionamento`): funções puras sobre as respostas da IA do período e a grade **atual** da loja (não há histórico de horários: a grade de hoje vale para o passado). Os instantes chegam em UTC e são lidos em hora local (`FUSO`, UTC-3 fixo) antes de comparar com a grade, que não tem fuso.

| Item | O que faz |
|---|---|
| `RespostaIa(conversa_id, lead_id, enviada_em, cliente_em)` | Uma mensagem de saída da IA (`autor='ia'`) e a última mensagem do cliente antes dela (`None` se não houve) |
| `HandoffIa(lead_id, em)` | A IA passou o lead ao vendedor (evento `dono_mudou` com motivo) |
| `fora_do_horario(horarios, instante)` | A loja estava fechada no instante? Usa `situacao_loja`: a hora de abrir conta como aberta; a de fechar, como fora. Grade sem nenhum dia legível: `False` (não dá para afirmar que estava fechada) |
| `espera_ate_abrir(horarios, instante)` | Do instante até a próxima abertura; `None` se a loja estava aberta, sem grade ou sem próxima abertura |
| `resumir_fora_do_horario(horarios, respostas, leads_com_acordo, handoffs) -> ResumoForaDoHorario` | `conversas` (com ao menos uma resposta da IA fora do horário; várias na mesma conversa contam uma vez), `acordos` (leads dessas conversas com acordo, distintos), `prontos_vendedor` (leads com passagem ao vendedor em instante fora do horário, distintos), `espera_media` (da 1ª resposta fora do horário até a próxima abertura, média por conversa) e `tempo_resposta_medio` (da última mensagem do cliente até essa 1ª resposta). Médias sem amostra são `None` |

Quem usa: `application/horario_loja.py` (`ConfigurarHorarioLoja`, a validação do `PUT`), a migration `0033_horario_loja` (`converter_texto_livre`), `application/agente/prompt.py` e `application/agente/acordo.py` (`texto_do_horario`), `intencoes.py` (FAQ do horário; seção 13) e `application/metricas.py` (`resumir_fora_do_horario`). Fluxos em [config-loja.md](config-loja.md#horário-da-loja-em-grade-spec-053) e [agente.md](agente.md#horário-da-loja-que-a-ia-fala-spec-053).

### 43. Preço no 2º pedido, "a partir de" e opção única (`preco_aparelho.py`, `proximo_passo.py`, `qualidade/checagens.py`, spec 059)

**Visão leiga:** o "porteiro do preço" (seção 29) ganhou uma regra para quem insiste. No **1º pedido** ele segue como antes: sem produto definido e sem a data da compra, nenhum valor. No **2º pedido** do mesmo aparelho, ele libera o valor na hora: o exato se o produto está definido, ou um **"a partir de"** (o item mais barato entre os que batem com o que o cliente já disse) se ainda falta capacidade, condição ou cor. Ao lado, o decisor do próximo passo (seção 41) ganhou o passo "Serve pra você?" para a **opção única** (a loja só tem um aparelho que bate com o pedido; antes o sistema a confirmava sozinho). E a fiscal da Qualidade (seção 24) passou a acusar quando o sistema liberou o valor e a IA não o disse, já que o código não cola mais a frase do valor.

| Item | O que faz |
|---|---|
| `libera_no_segundo_pedido(pedidos_sem_valor) -> bool` | Verdadeiro com 2 ou mais pedidos do aparelho sem o valor exato ter saído (`_PEDIDOS_PARA_LIBERAR = 2`). A contagem é do estado do turno (`pedidos_sem_valor`), não do domínio |
| `menor_preco(itens, cores_recusadas=()) -> ItemEstoque` | O item de menor `preco_pix` entre `itens`, sem as cores que o cliente recusou (`sem_cores_recusadas`; se só sobram as recusadas, valem todas). Empate: a menor capacidade, depois a ordem do estoque. Lista vazia: `ValueError` |
| `APartirDe(item, falta)` | `dataclass(frozen=True, slots=True)`; `falta` é `"capacidade"`, `"condicao"` ou `"cor"` (o primeiro dado do aparelho que ainda falta, nessa ordem). `DecisaoPreco` passou a ser `FaltaDado \| PedirCor \| PrecoExato \| APartirDe` |
| `decidir_preco(..., segundo_pedido=False)` | Com `segundo_pedido=True`: capacidade ou condição não ditas (e sem "tanto faz") e cores de preços diferentes (com `vezes_cor_pedida < 2` e sem "tanto faz" na cor) viram `APartirDe` no lugar de `FaltaDado`/`PedirCor`; a **data não segura** mais (`PrecoExato` sai sem `data_respondida`). `FaltaDado("uso")` (ritmo consultivo) continua primeiro, e "tanto faz" segue pela `opcao_padrao` (spec 066; era a `opcao_mais_cara`, spec 037) |
| `Passo.ACEITA_OPCAO_UNICA` (`proximo_passo.py`) | Pergunta-modelo fixa "Serve pra você?" (`_SERVE_A_OPCAO_UNICA`, sem versão por tom). `detalhe`: `opcao` (a frase "iPhone 17 Pro Max de 256GB na cor Azul intenso"), `sku` e `pedido` (o modelo pedido). `ja_resolvido` cai com o sku confirmado na ficha ou quando o modelo da ficha mudou em relação ao `pedido` |
| `valor_liberado_nao_dito(c) -> list[Violacao]` (`qualidade/checagens.py`) | Métrica `regras`. Acusa o turno do dia em que o cliente pediu o preço (nele, ou antes sem valor dito desde então), houve `consultar_preco` sem erro com `status` `preco` ou `a_partir_de` e o valor liberado (`_valor_liberado`; desde a spec 065 o `preco_pix` ou o `a_partir_de.preco_pix`, e o `texto_pronto` com R$ só nas conversas antigas), houve resposta enviada e **nenhuma** resposta traz R$. Handoff zera o pedido pendente |
| `preco_demorou` (mudança) | Passa a contar a partir do **2º** pedido sem valor (`pedidos >= 2`): o 1º pode esperar o produto definido e a data. Handoff zera a contagem; o R$ na resposta encerra a espera |

Dependências: `preco_aparelho.py` passou a importar `sem_cores_recusadas` de `cores.py` (já era dependência); `proximo_passo.py` e `qualidade/checagens.py` não ganharam import novo. O valor do "a partir de" sai à vista, **já com o desconto dado**, mas essa conta é da ferramenta (`consultar_preco::_a_partir_de`), não do domínio.

### 44. Lista de modelos limitada a 3 e só a marca (`estoque.py`, `proximo_passo.py`, spec 060)

**Visão leiga:** caso real do dono (2026-12-18): a cliente pediu sugestão de iPhone e a IA listou 35 modelos de uma vez. O domínio ganhou duas funções para que isso não se repita: uma que reconhece quando o cliente disse **só a marca** (não é um modelo, então a IA pergunta o orçamento e recomenda) e outra que, quando o nome bate com vários modelos de verdade, escolhe os **3 mais novos** para oferecer.

| Item | O que faz |
|---|---|
| `MAX_MODELOS_OFERECIDOS: Final = 3` | Teto de qualquer lista de modelos que a IA recebe |
| `so_marca(texto) -> str \| None` | A marca, quando o texto é só ela. Normaliza (sem acento, minúsculas), tira artigos e palavras genéricas (`um`, `uma`, `de`, `celular`, `aparelho`, `modelo`, `smartphone`...; o artigo "a" **fica**, porque "Galaxy A" é uma linha) e usa `catalogo.inferir_marca` no conjunto e em cada palavra: só vale se todas apontam a mesma marca. "iPhone 15", "Galaxy S" e "A15" devolvem `None`. O import de `catalogo` é local à função (o `catalogo` importa `estoque`; evita o ciclo) |
| `mais_novos(modelos, precos, n=3) -> list[ModeloAparelho]` | Sem repetir, ordena por `catalogo.ano_lancamento` (maior primeiro; sem ano, no fim), empate pelo maior preço no estoque (`precos`; sem preço, por último) e depois pelo nome; devolve os `n` primeiros. Três ordenações estáveis, do critério menos importante ao mais. O número do modelo não serve: não se compara entre linhas (A21 e S24) |
| `condicao_citada(texto) -> Condicao \| None` | Spec 062: a condição dita junto do aparelho. "novo", "lacrado" (e plurais/femininos) dão `NOVO`; "seminovo", "semi novo", "usado" dão `SEMINOVO`; nenhuma, ou as duas no texto, `None` |
| `so_marca` (mudança da 062) | Ignora também as palavras de condição ("iPhone seminovo", "iPhone novo", "iphone usado") e o plural da marca ("iphones"); "Redmi" e "Poco" (`_LINHAS_DE_MARCA`) são linhas, não só a marca: devolvem `None` |
| `resolver_modelo` (mudança) | Texto que é `so_marca` casa com todos os modelos da marca no estoque antes de tentar o casamento pelo nome (e, desde a 062, antes do iPhone conhecido) |
| `ja_resolvido(Candidato(ORCAMENTO, ...), ficha)` | Verdadeiro com `ficha.orcamento_max` (ver seção 41) |

Quem usa: `ferramentas/_comum.py::_modelo_da_loja`, chamado por `consultar_estoque`, `consultar_preco` e `registrar_interesse` (ver [agente.md](agente.md), seção "Lista de modelos limitada a 3 e só a marca vira orçamento (spec 060)"). Dependências: `estoque.py` passou a importar `catalogo` (de dentro das funções); nenhuma dependência nova de pacote.

### 45. Uso antes do orçamento e duas opções numa frase (`proximo_passo.py`, `cores.py`, spec 063)

**Visão leiga:** o dono refez no simulador a conversa de quem diz só "um iPhone": a IA perguntava logo "quanto você quer investir?". Um bom vendedor primeiro descobre **para que** a pessoa vai usar o aparelho (foto, jogo, trabalho) e só depois fala de valor. A regra agora é do código: se o cliente ainda não sabe o aparelho, a pergunta do uso vem antes do orçamento e da marca, em qualquer ritmo da loja. E quando há **duas** cores a escolher, o texto sai numa frase ("Tem nas cores Preto e Branco.") em vez de uma lista de dois itens.

| Item | O que faz |
|---|---|
| `_uso_antes(situacao, candidato) -> bool` (`proximo_passo.py`, privada) | Verdadeiro quando o candidato é `MARCA`, ou `ORCAMENTO` de origem diferente de `"estoque"`, **e** a ficha não tem modelo (`ficha.interesse.modelo is None`), **e** o uso não foi dito (`ficha.uso` vazio) **e** não foi perguntado (`uso_perguntado`). O `ORCAMENTO` de origem `estoque` (o cliente sabia o modelo e a loja não tem) fica de fora: ali o orçamento continua sendo a pergunta certa |
| `decidir` (regra nova, entre a do concorrente e a do último candidato) | Com candidatos, se `_uso_antes(s, ultimo)`, devolve `Passo.USO` com `adiado=ultimo`. O `_fechar_objetivo` marca `uso_perguntado` quando o objetivo final é `USO`; no turno seguinte o passo adiado volta pela regra do passo adiado (ou vem de novo da ferramenta) |
| `juntar_em_frase(opcoes) -> str` (`cores.py`) | Ver seção 29. Só monta o texto; usada por `consultar_estoque` e `consultar_preco` (ver [agente.md](agente.md), seção "Conversas modelo no prompt, duas cores em frase e uso antes do orçamento (spec 063)") |

Ordem de prioridade do `decidir` agora: parada (`NENHUM`), valor do concorrente, **uso antes do orçamento ou da marca**, último candidato, nome, uso no ritmo consultivo, passo adiado ou primeira pendência. Sem migration, sem dependência nova.

### 46. Conferidor de valores em reais (`valores_conferidos.py`, `qualidade/checagens.py`, spec 065)

**Visão leiga:** a IA passou a escrever as frases de preço com as palavras dela, mas o **número** continua sendo do código. Este arquivo é o "fiscal de números": dado o texto que a IA escreveu, diz quais valores em reais aparecem nele e quais deles **não vieram** de uma ferramenta nem do próprio cliente. Conta exata, sem arredondar: se a ferramenta disse R$ 4.199,00 e a IA escreveu R$ 4.200,00, o segundo é erro.

| Função (`backend/app/domain/valores_conferidos.py`) | O que faz |
|---|---|
| `valores_da_resposta(texto) -> tuple[Decimal, ...]` | Os valores do texto, na ordem (repetidos ficam), `Decimal` com 2 casas. Com "R$" vale qualquer formato (`R$ 4.199,00`, `R$4199`, `R$ 399,9`); sem "R$" só número com cara de dinheiro: milhar com ponto (`4.199`, `4.199,00`) ou centavos com vírgula (`399,90`). Nunca `128GB`, `12x`, `87%`, `iPhone 15`, `14:30`: número colado numa unidade (`mah`, `gb`, `tb`, `mb`, `mp`, `hz`, `khz`, `ghz`, `kg`, `mm`, `cm`, `w`, `m`, `x`, `%`, `polegadas`) não é dinheiro |
| `valores_permitidos(*fontes) -> frozenset[Decimal]` | Junta fontes em `Decimal`: um `Decimal`, o decimal em texto do JSON (`"4199.00"`) ou um texto com R$ (`"R$ 4.199,00"`); o que não parece dinheiro é ignorado |
| `valores_sem_origem(texto, permitidos) -> tuple[Decimal, ...]` | Os valores do texto que não estão em `permitidos`, exatos e sem repetir |
| `valores_do_cliente(fala)` | Os números que o **cliente** disse: `4000`, `3.899,90`, `R$ 4.200`, `4 mil`, `5k` (o `_EM_MIL` multiplica por 1000). Qualquer número vale |
| `valores_no_json(dados)` | Os valores das folhas de um JSON (resultado de ferramenta, estado): texto decimal puro ou com R$, `float`/`Decimal`; inteiro solto (parcelas, capacidade) e booleano não |
| `frases_com_valor_sem_origem(texto, permitidos)` | As frases (cortadas em quebra de linha e em `. ! ?`) com valor sem origem; é o que `turno/valores.py` tira quando não há `frase_reserva` |

Quem usa: `application/agente/turno/valores.py` (conferência e saída corrigida) e `turno/preco_pedido.py` (Pix e parcela exatos). Ver [agente.md](agente.md), seção "Números em vez de frases prontas (spec 065)".

**Qualidade da IA.** `qualidade/checagens.py::_valor_liberado` (usada por `valor_liberado_nao_dito`, seção 43) deixou de depender do `texto_pronto` do preço: `consultar_preco` sem erro, com `status` `preco` e o `preco_pix` com R$, ou `a_partir_de` com `a_partir_de.preco_pix`. O `texto_pronto` com R$ continua valendo só para as conversas gravadas antes da spec 065.

Sem migration, sem dependência nova. O arquivo é puro (só `re`, `decimal`, `typing`).

### 47. Pergunta opcional e opção padrão mais em conta (`proximo_passo.py`, `perguntas_resposta.py`, `preco_aparelho.py`, spec 066)

**Visão leiga:** dois defeitos reais da conversa de 2026-12-19 no simulador. (1) O cliente perguntou duas vezes "o iPhone 16 é melhor que o 15?" e a IA não respondeu: voltou direto para a pergunta do próximo passo. Um bom vendedor responde o que o cliente perguntou antes de seguir o roteiro. (2) No "tanto faz", a IA assumia a opção **mais cara**, o que parece empurrar o cliente. Agora o código diz à IA que, quando o cliente perguntou ou só comentou, a pergunta do passo é **opcional** (uma vez só), e a opção que ele deixa em aberto é a **mais em conta que atenda o uso** (quem vai tirar muita foto, gravar vídeo ou jogar precisa de espaço: 256GB).

| Item | O que faz |
|---|---|
| `e_pergunta_do_cliente(texto) -> bool` (`perguntas_resposta.py`) | A fala pergunta algo: tem "?" seguido de espaço ou do fim (o "?" de URL, `a?id=3`, não conta) **ou** começa, depois de uma saudação curta (`oi`, `olá`, `opa`, `e aí`, `bom dia`, `mas`...), com palavra de pergunta (`qual`, `quanto`, `como`, `onde`, `quando`, `tem`, `é`, `será`, `por que`, `e o/a/os/as`). Heurística: "é isso" e "tem desconto" contam como pergunta (falso positivo só libera a pergunta uma vez) |
| `SituacaoTurno.pergunta_livre` | Entrada nova do decisor, calculada pelo turno (`turno/objetivo.py::_pergunta_livre`): ver o fluxo abaixo |
| `Objetivo.pergunta_opcional` | `pergunta_livre and passo is not NENHUM` (o passo `NENHUM` não muda: proibida continua proibida). Com ela, `cobra_pergunta` é falso: o verificador não cobra a pergunta |
| `PERGUNTA_OPCIONAL` | Frase que `texto_do_objetivo` põe antes da pergunta-modelo: "Responda primeiro o que o cliente perguntou ou comentou; a pergunta abaixo é opcional nesta resposta: faça-a só se couber." A pergunta-modelo continua no texto |
| `capacidade_pelo_uso(usos, disponiveis) -> int \| None` | Fotos (inclui vídeos) ou jogos: a menor capacidade disponível de `CAPACIDADE_DO_USO_EXIGENTE` (256) para cima; sem nenhuma, a maior. Outros usos (trabalho, presente) ou nenhum, ou sem disponíveis: `None` (a capacidade segue em aberto) |
| `opcao_padrao(itens, campo, usos=()) -> ItemEstoque` | Substitui `opcao_mais_cara`. Capacidade: a de `capacidade_pelo_uso` se o uso decide, senão a menor. Condição: a de menor `preco_pix`. Cor: a de menor preço (empate: a de mais unidades). Dentro do grupo escolhido, o de menor preço (empate: ordem do estoque). `ValueError` sem itens ou com campo que não seja capacidade, condição ou cor |
| `decidir_preco(..., usos=())` e `PrecoExato.capacidade_pelo_uso` | Capacidade em aberto, fora do `sem_preferencia`, com `capacidade_pelo_uso` não nula: não pede o dado nem vira `APartirDe`; assume a capacidade e marca `capacidade_pelo_uso=True` em `PrecoExato`. A cor assumida depois da insistência agora é a de `opcao_padrao` (menor preço), e não a mais cara. Com a cor de mesmo preço (ou uma só) segue `_mais_caro`, que é indiferente porque os preços são iguais |
| `frase_assumida(campo, item, pelo_uso=False)` | Com `pelo_uso`, a capacidade diz "(pelo uso que você me contou)" |

```mermaid
flowchart TD
    A["Fala do cliente chega"] --> B{"Resposta anterior da IA<br/>teve pergunta?"}
    B -- "não (ou 1ª resposta)" --> X["pergunta_livre = falso<br/>a pergunta do objetivo é obrigatória"]
    B -- sim --> C{"Cliente perguntou<br/>(e_pergunta_do_cliente)<br/>ou a ficha não mudou?"}
    C -- "não: deu informação nova" --> X
    C -- sim --> D{"Passo é o do preço<br/>travado pela data?"}
    D -- sim --> X
    D -- não --> E["pergunta_livre = verdadeiro<br/>Objetivo.pergunta_opcional"]
    E --> F["IA responde primeiro; a pergunta só se couber"]
    F --> G["Próxima resposta: a anterior já não teve pergunta,<br/>então volta a cobrar (limite de uma)"]
```

`pergunta_livre` é montado em `turno/objetivo.py::montar_situacao` com a ficha do começo do turno (`ContextoTurno.ficha_no_inicio`), a fala do cliente, `estado.ultima_resposta_ia` e o motivo do passo (`detalhe["motivo"] == "preco"`: o último candidato do turno, ou o `passo_adiado`). Ver [agente.md](agente.md), seção "Objetivo como intenção (spec 066)".

Remoção: `opcao_mais_cara` (`preco_aparelho.py`) e `_cor_mais_cara` (`ferramentas/estoque.py`). Sem migration, sem dependência nova; `preco_aparelho.py` passou a importar `Uso` de `recomendacao.py`.

### 48. Passos permitidos: preferido e alternativas (`proximo_passo.py`, `assunto_pergunta.py`, spec 067)

**Visão leiga:** até a spec 066 o código escolhia **um** passo por turno e a IA tinha de perguntar exatamente aquilo, mesmo quando o cliente acabava de falar de outra coisa (ele diz "preciso dele pra segunda" e a IA ignora a data para perguntar a capacidade). Agora o código continua mandando o passo **preferido**, mas junta até **2 alternativas**: assuntos que não dependem um do outro (nome, uso, data, a próxima etapa do aparelho e, só depois do preço, troca e forma de pagamento). A IA lê o cliente e escolhe o assunto que encaixa melhor; se nada puxa outro, fica no preferido. Continua sendo **uma pergunta só**. O que tem ordem (o preço, o usado, escolher uma opção do estoque) não ganha alternativa: o código segue travando. Pense num garçom que tem na mão três perguntas possíveis (o ponto da carne, a bebida, a sobremesa) e escolhe a que combina com o que o cliente acabou de dizer, mas nunca pergunta a sobremesa antes de o prato sair.

| Item | O que faz |
|---|---|
| `PASSOS_LIVRES` | `NOME`, `USO`, `DATA`, `CAPACIDADE`, `CONDICAO`, `COR`, `TROCA` e `PAGAMENTO_TIPO`: os passos que a IA pode perguntar em qualquer ordem entre si, como preferido ou como alternativa. Os demais (`MODELO`, `MARCA`, `ORCAMENTO`, escolha de opção, usado, `DATA_RETORNO`, entrega, paradas...) são travados |
| `MAX_ALTERNATIVAS` | 2 |
| `Alternativa(passo, pergunta_modelo)` | Um passo livre que pode ser perguntado no lugar do preferido, com a pergunta-modelo no tom do turno (a mesma tabela de `perguntas.py`, sem a justificativa do preço) |
| `Objetivo.alternativas` | `tuple[Alternativa, ...]`, vazio por padrão. `_objetivo` o preenche com `alternativas_do_turno(s, preferido)` |
| `SituacaoTurno.preco_dito` | Entrada nova, com padrão `False`, montada por `turno/objetivo.py::_preco_dito`: `estado.preco_mostrado is not None` ou `estado.proposta_apresentada`. Não usa `valores_ditos`, que guarda qualquer R$ dito (inclusive o orçamento do cliente repetido) |
| `alternativas_do_turno(s, preferido)` | Até 2 passos livres pendentes, na ordem natural, diferentes do preferido. Vazio se o preferido não é livre ou vem do preço travado pela data (`detalhe["motivo"] == "preco"`), e quando só se confirma a única capacidade da loja (`detalhe["capacidade_unica"]`, spec 076): a pergunta-modelo vira "Essa capacidade serve pra você?" |
| `assuntos_da_pergunta(texto) -> tuple[Passo, ...]` (`assunto_pergunta.py`, spec 068) | Todos os assuntos livres que a pergunta cita, pelas palavras inteiras, sem acento e em minúsculas, na ordem natural e sem repetir; antes de procurar tira as expressões neutras `_NEUTRAS` ("dia a dia", "de novo", "bom dia"), que traziam palavra de passo ("dia" = data, "novo" = condição) sem tratar dele. `USO` casa só `usar\|uso` ("pra que"/"para que" saíram: aparecem em justificativas). Sem palavra conhecida: `()` |
| `assunto_da_pergunta(texto) -> Passo \| None` | O primeiro de `assuntos_da_pergunta`, ou `None` (spec 067, mantida para quem só precisa de um assunto) |
| `texto_do_objetivo` | Com alternativas, acrescenta a linha `_OU_ALTERNATIVA` ("Ou, se encaixar melhor no que ele disse, pergunte sobre (UM assunto só, uma pergunta só nesta resposta): ...") com cada assunto (`_DESCRICAO`) e a pergunta-modelo; sem alternativas o texto é idêntico ao de antes |

**Quem entra como alternativa** (`alternativas_do_turno`, na ordem natural `CAPACIDADE, CONDICAO, COR, DATA, TROCA, PAGAMENTO_TIPO, USO, NOME`; fica quem tem pergunta-modelo e não está em `pular`):

| Passo | Entra quando |
|---|---|
| `CAPACIDADE` | modelo na ficha, capacidade em aberto (fora do `sem_preferencia`) e item do estoque ainda não confirmado |
| `CONDICAO` ou `COR` | só com a capacidade já resolvida e se for o candidato do estoque **deste turno** (o último dos dois); com o preferido numa etapa do aparelho, nenhuma outra etapa entra (nunca duas etapas no conjunto) |
| `DATA` | modelo conhecido e `Pendencia.DATA_COMPRA` em aberto |
| `TROCA`, `PAGAMENTO_TIPO` | só com `preco_dito` e a pendência em aberto |
| `USO` | as condições do uso de hoje (`_quer_uso`): ritmo consultivo, uso nem dito nem perguntado, aparelho ainda não escolhido |
| `NOME` | nome não conhecido e não perguntado |

```mermaid
flowchart TD
    A["decidir: passo preferido (regras de sempre)"] --> B{"Preferido é livre<br/>e não é o preço travado?"}
    B -- não --> X["alternativas = vazio<br/>a ordem segue travada"]
    B -- sim --> C["_livres_pendentes: nome, uso, data,<br/>próxima etapa do aparelho,<br/>troca e pagamento só com preco_dito"]
    C --> D["tira o preferido, o que a ficha já resolveu<br/>e os assuntos de pular"]
    D --> E["até 2, na ordem natural<br/>Objetivo.alternativas"]
    E --> F["texto_do_objetivo: pergunta preferida<br/>mais 'Ou, se encaixar melhor...'"]
```

**Spec 068 (assunto sem falsos positivos).** Os falsos positivos da 067 ("usar o celular no dia a dia" lido como data, "te mando de novo as opções de cor" como condição, "o preto de 256GB ou o azul?" como só capacidade, "pra que eu já te passe o valor" como uso) pediam reescrita sem motivo. Agora quem confere lê todos os assuntos: a pergunta passa se **algum** é o preferido ou uma alternativa, e só reescreve quando nenhum é permitido e algum dos citados não foi trazido pelo cliente.

Quem usa: `application/agente/turno/objetivo.py` (monta `preco_dito`, confere o conjunto e reconhece o assunto escolhido) e `processar_conversa.py` (guarda o preferido como adiado quando a IA pergunta uma alternativa). Ver [agente.md](agente.md), seção "Passos permitidos: preferido e alternativas (spec 067)". Sem migration, sem dependência nova. `assunto_pergunta.py` é puro (só `re`, `unicodedata` e `Passo`).

### 49. Escolha do cliente entre os aparelhos oferecidos (`escolha.py`, `repeticao.py`, spec 069)

**Visão leiga:** quando a IA recomenda dois ou três aparelhos, o cliente pode perguntar, comparar ou escolher. Só a escolha vale para a ficha. Este arquivo é o "leitor de escolha" da loja: olha a frase do cliente e diz se ele **escolheu um** dos aparelhos oferecidos ("pode ser o 16e", "o primeiro", "o mais barato"), se citou um modelo **parecido** com o oferecido ("iPhone 16" quando o oferecido era o "iPhone 16e") ou se **não escolheu** (perguntou, comparou, citou dois). Uma pergunta como "qual dos 2 é melhor?" nunca é escolha. Na dúvida, não é escolha: é melhor perguntar de novo do que gravar o aparelho errado. Quem usa o resultado é o filtro de prova das ferramentas (ver [agente.md](agente.md), "Só grava a escolha que o cliente fez (spec 069)").

**Como funciona (técnico).** Tudo puro, sem IO e sem LLM (`re`, `unicodedata` e o próprio domínio).

| Item | O que faz |
|---|---|
| `Oferecido` | `sku`, `modelo` (nome canônico), `capacidade_gb`, `condicao`, `cor`, `preco_pix` (`Decimal`), `posicao` (1 = primeiro da lista); `para_dict`/`de_dict` (o `preco_pix` vai em texto) para o estado |
| `Escolheu(oferecido)`, `Parecido(citado, oferecido)`, `NaoEscolheu`, `Escolha` | O resultado de `ler_escolha` |
| `e_pergunta(fala)` | Verdadeiro quando há "?" ou palavra de pergunta (quanto, qual, quais, tem, melhor, diferença, "me fala", foto...) **e não há aceite** ("pode ser", "quero", "prefiro", "vou de/no", "fico com", "levo", "gostei", "bora", "manda"). Com aceite a fala é escolha mesmo com "?" ("pode ser o 16e?"). "Quero saber/ver/comparar..." não conta como aceite; "manda foto/preço" também não |
| `cita_modelo(fala, modelo)` | Palavra inteira: "16e" cita o iPhone 16e; "16" cita o iPhone 16 e **não** o 16e, 16 Pro, 16 Plus (sufixo pro/plus/max/mini ou "e" colado). "15 dias", "12 vezes", "R$ 16" e "16gb" não citam modelo. "SE" só casa o iPhone SE. Modelo de outra marca: o nome inteiro **ou** o nome sem as primeiras palavras, sempre a partir do token principal (o primeiro com dígito; se for só dígitos, com a palavra de antes): "s24" cita o "Galaxy S24", "g84" o "Moto G84", "note 13" o "Redmi Note 13"; "8" não cita o "Pixel 8" e "13 pro" não cita o "Redmi Note 13 Pro". O sufixo de rede do cadastro (4G/5G) é opcional na fala ("poco x5" e "x5" citam o "POCO X5 5G"), um sufixo diferente do cadastro é outro item ("a07 5g" não cita o "Galaxy A07 4G"), mas cadastro sem sufixo aceita a fala com ele ("a15 5g" cita o "Galaxy A15") e "5g" sozinho não cita nada; com palavra inteira e sem sufixo de outro modelo depois (ultra, plus, pro, max, mini, fe, lite, edge, neo, "+": "s24" não cita o "S24 Ultra") |
| `modelos_citados(fala)` | Os iPhones (`MODELOS_IPHONE`) que a fala cita |
| `capacidades_citadas`, `cita_capacidade` | "256gb", "256 giga", "1tb" (= 1024) e o número solto só se for capacidade comum (64, 128, 256, 512, 1024) |
| `cita_condicao` | "novo/lacrado" ou "seminovo/usado", sem "não/nunca/nem/sem/nada" nas 3 palavras antes |
| `cita_cor(fala, cor, modelo)` | Pela família ("preto" para "Black"/"Space Black", via `cores.py`) ou pelo nome do cadastro (`chave_cor`), sem a cor recusada ("nada de preto") |
| `ler_escolha(fala, oferecidos)` | Pergunta, fala vazia ou sem oferecidos: `NaoEscolheu`. Senão junta os achados: um só modelo citado entre os oferecidos (refinado por capacidade, condição e cor ditas), posição ("o primeiro", "a segunda", "o último", "opção 2") e "o mais barato / mais em conta / menor preço". Se todos apontam o mesmo SKU: `Escolheu`; se apontam SKUs diferentes ou o cliente cita mais de um modelo oferecido: `NaoEscolheu`. Sem achado: `Parecido` quando cita um iPhone que é só o começo do nome de um oferecido e não é oferecido ("16" x "16e", `_bases_do_modelo`); com **um** só oferecido, aceite curto (até 5 palavras) escolhe esse; senão `NaoEscolheu`. **Spec 076:** com um só oferecido, também escolhe a fala que é inteira um "sim" (`afirmacao_curta`, sem limite de palavras e inclusive elogio; seção 52) |
| `ignoradas` (`repeticao.py`) | Ganhou a exceção das opções: `_perguntou_das_opcoes` ("quais tem disponível?", "quais cores tem?", "tem de quanto?", "que capacidades...") isenta a cor e a capacidade da lista de perguntas ignoradas (a condição já tinha a sua). Evita que o gancho `repeticao` grave "tanto faz" sem o cliente dizer (caso de 2026-12-19) |

```mermaid
flowchart TD
    A["fala do cliente + aparelhos oferecidos"] --> B{"vazia, sem oferecidos<br/>ou e_pergunta?"}
    B -- sim --> N["NaoEscolheu"]
    B -- nao --> C["modelo citado, posicao, mais barato"]
    C --> D{"achou?"}
    D -- "todos no mesmo SKU" --> E["Escolheu"]
    D -- "SKUs diferentes" --> N
    D -- nao --> F{"cita modelo oferecido<br/>(mais de um)?"}
    F -- sim --> N
    F -- nao --> G{"iPhone que e so o comeco<br/>do nome de um oferecido?"}
    G -- sim --> P["Parecido"]
    G -- nao --> H{"um oferecido so<br/>e aceite curto ou<br/>fala inteira afirmativa?"}
    H -- sim --> E
    H -- nao --> N
```

Sem migration, sem dependência nova. `escolha.py` importa só `aceite` (spec 076), `aparelho`, `catalogo`, `cores`, `estoque` e (dentro de `cita_cor`) `valores`.

### 50. Visita à loja: pedido, validação e lembrete (`visita.py`, `intencoes.py`, `proximo_passo.py`, spec 073)

**Visão leiga:** quando o cliente diz "quero dar uma olhada pessoalmente", a regra da loja é levá-lo até lá: perguntar o dia e a hora, conferir se a loja estará aberta e lembrá-lo antes. Este pedaço decide, sem IA, o que é um pedido de visita, se o horário serve e quando o lembrete sai.

| Peça | O que faz |
|---|---|
| `quer_ver_na_loja(fala)` (`intencoes.py`) | "dar uma olhada" só com a ida ("ir/passar aí", "ir até lá", "dar uma passada aí") ou com "pessoalmente/de perto/ao vivo/na loja" (nesse segundo caso não vale o pedido à loja, "se tem" ou "no preço", nem foto, vídeo, site ou lista), "ver pessoalmente/na loja/ao vivo", "ir aí ver", "prefiro pessoalmente", "posso ir aí". "Fechar/comprar/resolver/acertar" só conta com o lugar ou a presença ligados ao verbo: "fechar na loja", "comprar aí na loja", "na loja eu fecho", "fechar pessoalmente", "vou aí amanhã pra fechar"; um "aí/lá" solto não conta ("aí sim, quero comprar", "dá pra fechar aí por 5 mil?"). Não pega a pergunta de horário nem a retirada ("vou aí buscar"). A oração que nega a ida ("não vou poder ir") não conta |
| `Visita`, `PeriodoVisita` (`manha`, `tarde`, `noite`) | Data, hora ou período, rótulo do aparelho e SKU; hora local da loja, sem fuso |
| `validar_visita(visita, agora, grade)` | Usa as regras da retirada (`validar_retirada`, `validar_periodo`, sem antecedência mínima): devolve a própria `Visita` ou `RecusaVisita(motivo, sugestao)`, com `motivo` `passado`, `loja_fechada`, `fora_do_horario` ou `longe_demais`. Sem hora nem período vale o último minuto do dia aberto. Sem grade cadastrada não confere o horário, só o passado e o prazo |
| `visita_em_aberto(dados, hoje)` | Gravada, não cancelada e com data de hoje em diante (compara só a data) |
| `limite_da_visita(visita)` | A hora, o fim do período (12h, 18h, 23h) ou 23h59 |
| `momento_do_lembrete(visita, horario_ia, agora=None)` | 2h antes da hora (visita antes das 11h: 9h do dia); só período: 9h, 13h ou 18h; só o dia: 9h. Fora do horário da IA, vai para a próxima abertura, se ainda for antes do limite. `None` se não houver momento antes do limite ou, com `agora`, se o momento já passou ou faltam menos de 30 min para a hora marcada |
| `texto_do_lembrete(nome, visita, endereco)` | Texto fixo: "Oi, Nome! Passando pra lembrar da sua visita hoje às 15h pra ver o X. Estamos na Rua Y. Até já!"; o que faltar (nome, aparelho, endereço, hora) sai da frase |
| `Passo.HORARIO_VISITA` (`proximo_passo.py`) | Pergunta "Que dia e horário fica bom para você vir à loja?" ou, com o dia dito (`detalhe["dia_dito"]`), "Que horas fica bom para você?" |
| `_objetivo_da_visita` | Regra 2b do `decidir`, depois do `NENHUM` e do valor do concorrente: `visita_pedida` e pedido não confirmado. Marcada: `NENHUM`. Candidato `HORARIO_VISITA` da ferramenta vence; hora já perguntada e dia dito: `NENHUM`; senão pergunta o dia e a hora |

`SituacaoTurno` ganhou `visita_pedida`, `visita_marcada`, `dia_da_visita_dito` e `hora_visita_perguntada` (todos `False` por padrão).

### 51. Memória da pessoa: o que o cliente conta sobre si (`memoria.py`, spec 075)

**Visão leiga:** é o caderninho do vendedor: para quem é o celular, por que a troca, uma data ou ocasião e gostos pessoais, escritos com as palavras do cliente. As regras daqui dizem o que pode ser anotado (só o que ele escreveu, nunca assunto delicado) e quanto cabe. Nada disso decide preço, etapa ou troca.

| Peça | O que faz |
|---|---|
| `TipoFato` | `para_quem`, `motivo`, `ocasiao`, `preferencia`; a ordem é a das linhas do bloco |
| `FatoCliente(tipo, texto)` | O trecho do cliente, só com os espaços normalizados (acento e caixa originais) |
| `trecho_na_fala(trecho, fala)` | Sem acento, caixa nem pontuação, o trecho (pelo menos 3 letras) é substring da fala |
| `assunto_sensivel(texto)` | Lista de padrões: saúde, doença, internação e remédio; desemprego, dívida e falência; separação, luto e morte de pessoa; religião; política; CPF, RG, CNH, identidade, passaporte e documentos. "O celular morreu" e "saúde da bateria" são tirados antes da conferência |
| `anotar_fato(fatos, novo)` | Texto cortado em `MAX_TEXTO` (120). Mesmo tipo e texto não duplica. `POR_TIPO`: 1 para `para_quem` e `ocasiao` (o novo substitui), 3 para `motivo` e `preferencia` (sai o mais antigo do tipo). `MAX_FATOS` = 8 no total |
| `linhas_sobre_o_cliente(fatos, uso, orcamento_max)` | "- Para quem: ...", "- Motivo: ...", "- Ocasião: ...", "- Preferência: ...", depois "- Uso: ..." e "- Orçamento: até R$ ..."; sem nada, lista vazia |

Quem chama: `anotar_contexto` e `prompt.mensagem_estado` ([agente.md](agente.md)), o resumo do handoff, o follow-up e o detalhe do lead.

### 52. O "sim" do cliente e o valor que ele aceitou (`aceite.py`, `aceite_da_pergunta.py`, spec 076)

**Visão leiga:** caso real de 2026-12-22 (simulador). A IA disse "desse modelo só temos 256GB, essa capacidade serve para o presente?" e o cliente respondeu "serve". A capacidade não entrou na ficha (o código só gravava o que o cliente escrevia com todas as letras) e a IA ainda recebeu o aviso de que ele não tinha respondido, porque havia quatro listas de "sim" que discordavam. Agora existe **um dicionário de "sim"** que as quatro regras consultam, e um segundo leitor que olha a **última pergunta da IA**: se ela perguntou sobre uma opção só e o cliente concordou, aquele valor conta como escolhido. Se a pergunta tinha duas opções, era aberta ou era sobre outro assunto, esse leitor não grava nada: perguntar de novo custa menos que gravar o que o cliente não escolheu.

**O vocabulário (`aceite.py`).** Puro (`re`, `unicodedata`), não importa nenhuma das regras que o usam.

| Grupo (`GrupoAceite`) | Formas (sem acento e sem caixa no código) |
|---|---|
| `DIRETO` | sim, ok, okay, okey, beleza, pode ser, pode sim, dá sim, isso, isso mesmo, claro, certo, tenho, serve, atende, fechado, fechou, tá bom, está bom, tá ótimo, está ótimo, perfeito, com certeza, combinado, positivo, essa mesma, esse mesmo, quero, vou querer, por mim tudo bem, e os emojis 👍 ✅ 👌 🤝 🙌 🤙 💪 |
| `GIRIA` | ss, simm, blz, uhum, aham, bora, demorou, de boa, tranquilo, suave, show, tmj |
| `ELOGIO` | top, legal, massa, ótimo, ótima, maravilha, adorei |

| Peça | O que faz |
|---|---|
| `grupos_do_aceite(fala) -> frozenset[GrupoAceite]` | Os grupos da fala quando ela **inteira** é afirmação. Pode haver enchimento em volta ("então", "por favor", "por gentileza", "pfv", "pf", "obrigado", "obrigada", "obg", "valeu", "pra mim", "para mim"), que sozinho não afirma nada. Letra repetida vale ("simmm", "blzz"; "isso" exige os dois "s"), tom de pele do emoji é ignorado. Qualquer outra palavra, "?" ou negação: vazio |
| `afirmacao_curta(fala, *, com_elogio=True) -> bool` | A fala inteira é um "sim". Com `com_elogio=False`, elogio sozinho não conta ("top, sim" ainda conta) |
| `MARCADORES_DE_RESPOSTA`, `MARCADORES_DE_ACEITE` | Pedaços de regex das formas que valem **no meio** de uma frase ("sim, tá tudo certo"): resposta a pergunta (`sim\|isso\|tenho\|claro\|uhum\|aham`) e aceite do que foi mostrado (`sim\|isso\|bora\|fechado\|fechou\|serve\|beleza\|ok\|okay`) |

**Quem usa o vocabulário.** Cada regra soma o vocabulário às formas que já tinha; as antigas continuam valendo.

| Regra | Onde | Além do vocabulário, também aceita | Elogio conta? |
|---|---|---|---|
| Pergunta respondida | `repeticao.py::_respondeu_uma` | A fala inteira de `_AFIRMATIVA` (marcadores de resposta, "s", "tem", "exato", "pode", "ser", "blz", "certo", "certinho", "mesmo", "tá", "está", "senhor") | Sim |
| Troca afirmada (só com `perguntou=True`) | `evidencia.py::afirma_troca` | No meio da frase: marcadores de resposta, "vou dar", "quero dar", "bora", "pode ser"; ou o nome de um aparelho | **Não** |
| Escolha do único oferecido | `escolha.py::ler_escolha` | Até 5 palavras: marcadores de aceite, "esse", "essa", "pode", "quero" no começo, ou os verbos de `_ACEITE` | Sim |
| Aceite da ficha e da oferta única | `application/agente/aceite.py::parece_aceite` | No meio de fala curta: marcadores de aceite, "pode", "confirmo", "correto", "perfeito", "combinado", "tudo certo" e outros, sem negação nem pedido | Sim (como mensagem inteira) |

**O valor aceito (`aceite_da_pergunta.py`).** `valores_aceitos(fala, ultima_resposta, modelo) -> ValoresAceitos(capacidade_gb, condicao, cor)`. `modelo` é o da ficha; na dúvida, tudo vazio.

```mermaid
flowchart TD
    A["fala do cliente + ultima resposta da IA"] --> B{"a fala inteira e um sim?"}
    B -- nao --> V["ValoresAceitos vazio"]
    B -- sim --> C{"a resposta tem exatamente<br/>uma pergunta?"}
    C -- nao --> V
    C -- sim --> D{"a ultima oracao oferece o aparelho<br/>e nao ha outro assunto?"}
    D -- nao --> V
    D -- sim --> E{"a resposta cita outro modelo<br/>(ou outra marca, com iPhone na ficha)?"}
    E -- sim --> V
    E -- nao --> F["a pergunta cita valor: so os dela;<br/>nomeia o atributo: so ele, unico na resposta;<br/>generica: os unicos da resposta, se a frase<br/>logo antes oferece um valor"]
```

- **Pergunta que oferece** (`_oracao_da_oferta`): reconhecida pela forma da última oração ("[o de 256GB] te atende?", "quer o preto?", "pode ser?", "tudo bem?"), com todas as palavras conhecidas. "Você tem cor preferida?" não prova nada.
- **"Essa condição serve?"** é novo ou seminovo; "condição" em outra frase continua sendo o estado do usado.
- **O trecho antes da pergunta também tem de ser oferta** (`_e_oferta`): toda palavra dele é conhecida ("só temos o de 256GB preto no momento"). "Vou ver se chega o de 512GB, pode ser?" e "já verifico o de 512GB, tudo bem?" não provam valor, e o valor citado fora de uma oferta anula o do mesmo atributo.
- **`sim_a_outro_assunto(fala, ultima_resposta)`**, do mesmo módulo: a fala é só um "sim" e a pergunta era da troca, da data ou do pagamento; `escolha_do_turno` então não escolhe o único oferecido. "Esse mesmo" e a pergunta que oferece o aparelho ("quer levar esse em 12 vezes?") continuam escolhendo, menos na pergunta da troca, em que "esse" pode ser o aparelho do cliente.
- **O que descarta a pergunta:** "qual", "quanto", "quando", "como", "onde", "o que", " ou " (`_NAO_E_DE_SIM_OU_NAO`); visita, entrega, hoje, amanhã, vendedor, foto, preço, valor e desconto (`_OUTRO_ASSUNTO`); o aparelho do cliente ("seu iPhone", `_DO_CLIENTE`); ou assunto de `assuntos_da_resposta` fora de capacidade, condição e cor.
- **O texto é limpo antes** (`_SEM_VALOR`, `_afirmados`): saem preço em R$, "12 meses", "4G/5G", memória RAM e a cor de capa, película e cabo; não contam os trechos que negam ("não temos de 512GB", "esgotado", "acabou") nem os que falam do aparelho do cliente.
- **Um valor por atributo** (`_unico`): dois valores do mesmo atributo não provam nenhum. A pergunta que cita valores prova só os citados, e a que nomeia o atributo prova só ele: "Só tenho 256GB preto. Essa cor serve?" aceita a cor, não a capacidade; "Só tenho 256GB preto. Serve?" aceita as duas. "Preto" e "black" contam como uma cor só (`chave_cor`).
- **Quem chama:** só `ferramentas/prova_escolha.py::provar_interesse` ([agente.md](agente.md), "O "sim" do cliente, do jeito que ele fala (spec 076)"). O **modelo** não tem essa prova.

Sem migration, sem dependência externa nova, sem chamada a LLM.

### 53. A oferta antes da ficha: forma perguntada e vontade de fechar (`aceite_da_oferta.py`, `proximo_passo.py`, spec 077)

**Visão leiga:** antes de mandar a ficha do pedido, a IA agora diz o valor e pergunta se o cliente segue com ele. Para isso o código precisa de duas leituras da fala: **de que forma de pagamento o cliente está falando** ("em 5x", "e à vista?") e se ele **já quer fechar** ("fecho no pix", "vou levar"). Na dúvida as duas respondem "não sei", e a IA pergunta.

| Item | O que faz |
|---|---|
| `FormaPerguntada` | `A_VISTA` ("à vista", "no pix", "em dinheiro"), `DEBITO` e `CREDITO` ("em 5x", "parcelado em 5 vezes", "pode ser em 5") |
| `PedidoDeForma(forma, parcelas=None)` | A forma citada e, no cartão, o número de parcelas |
| `forma_perguntada(fala) -> PedidoDeForma \| None` | A única forma citada. `None` sem forma, com duas ("à vista ou em 5x?"), com dois números de parcelas, negada ("sem parcelar") ou com entrada (entrada + cartão não é forma perguntável). "À vista no débito" é débito. Sem acento nem caixa |
| `sem_a_forma(fala, forma) -> str \| None` | A fala sem as menções à forma da oferta; `None` se cita outra forma, outras parcelas ou entrada |
| `quer_fechar(fala) -> bool` | Verbo de fechar ("fecho", "vou levar", "pode fechar", "fico com ele", "fechado"). Falso com "?", negação, condição ou adiamento ("se", "mas", "depois", "talvez"), pergunta sem "?" ("quanto", "tem como"), brinde junto, desconto, contraproposta ou concorrente. Só a forma ("pix") não é fechar |

Quem junta as duas com o vocabulário de "sim" é `application/agente/aceite.py::aceita_oferta`: `parece_aceite` sobre a fala sem a forma da própria oferta ("pode ser em 5x" aceita a oferta em 5x; "pode ser em 10x" não), ou `quer_fechar`.

**No decisor (`proximo_passo.py`).** `SituacaoTurno` ganhou `oferta_no_ar`, `oferta_aceita` e `ficha_mostrada` (`proposta_apresentada` saiu), e a pergunta-modelo de `ACEITA_OFERTA` virou "Vamos prosseguir com essa oferta?" em todos os usos do passo, inclusive na cor mais barata. A regra da ficha completa (`_ficha_completa`): com acordo ou pedido confirmado, `NENHUM`; ficha mostrada, `FICHA_CORRETA`; oferta no ar sem aceite, `ACEITA_OFERTA`; aceita ou ainda não feita, `NENHUM` com o motivo `PROPOSTA` (chamar `calcular_proposta`, que devolve a oferta ou a ficha). Quando cada uma sai: [agente.md](agente.md), "A oferta vem antes da ficha (spec 077)".

### 54. A única capacidade: aceite, recusa e o que ficou de fora (`aceite_da_pergunta.py`, `proximo_passo.py`, spec 078)

**Visão leiga:** quando só dá para oferecer uma capacidade, o código anota o que mandou perguntar e, na resposta do cliente, decide três coisas: ele **aceitou**, ele **recusou** (e qual quer), ou falou de outra coisa. Na dúvida, não grava.

`CapacidadePerguntada(modelo, capacidade_gb, pedida_gb=None, fora=(), recusada=False, oferecido=None, ja_oferecidos=(), refazer=False, outra_perguntada=False, encerrada=False)`; `fora` é uma tupla de `(capacidade, motivo)`, com o motivo `"orcamento"` ou `"cor_recusada:<cor>"`.

| Função | O que decide |
|---|---|
| `aceitou_a_capacidade(fala, ultima_resposta, p) -> bool` | A fala é um "sim" curto (`afirmacao_curta`); a resposta tem **uma** pergunta, sem "ou", que não fala de outro assunto nem do aparelho do cliente, e não cita outro modelo; a pergunta é "serve / atende / te agrada / funciona?" e ela, ou a frase logo antes, cita a capacidade. "Essa capacidade serve?" dispensa o número se a resposta não oferece outra. Depois da recusa vale também "você aceita outra capacidade?". "Essa cor serve?" não conta, e as formas vagas ("pode ser?", "tudo bem?") ficam com `valores_aceitos` (seção 52) |
| `aceitou_outra_capacidade`, `negou_outra_capacidade` (mesmos argumentos, `-> bool`) | A resposta a "você aceita outra capacidade?", só com `p.outra_perguntada`. As duas vêm de `_leitura_de_outra`, que só decide quando a mensagem **inteira** (`_chave`: sem acento, com a pedida como `PEDIDA` e a única como `UNICA`) está numa das listas fechadas `_ACEITES_DE_OUTRA` e `_RECUSAS_DE_OUTRA`, ou é um `afirmacao_curta` sem despedida. O fim "então" ou "obrigado" é neutro (no aceite, só depois de uma linha da lista ou de `_SIM_EXPLICITO`), e pergunta só vale em `_ACEITES_EM_PERGUNTA` ("por que não?"); fora disso, nem uma nem outra. Com `outra_perguntada`, `recusou_a_capacidade` também só recusa pela lista. Só o aceite exige ainda uma resposta que não cita outro modelo e a pergunta reconhecida (`_aceita_outra`: "aceita outra capacidade?", "aceita o de 256GB?", "topa ver com menos espaço?"; "aceita essa capacidade?" só quando a resposta fala da única). `aceitou_a_capacidade` devolve `True` no aceite e `recusou_a_capacidade`, `False` |
| `recusou_a_capacidade(fala, ultima_resposta, p) -> int \| None \| False` | `False`: não recusou. `None`: recusou sem dizer qual quer. `int`: a capacidade que ele quer (compare com `is False`). Outra capacidade citada sem aceite conta se a IA não passou a perguntar outra coisa; o "não" curto ("não serve", "é pouco") exige a pergunta da capacidade. Valores em dinheiro são tirados antes; orações sobre o aparelho dele ("o meu é de 128") e outro modelo citado não recusam |
| `parecidos_com_capacidade` | Ver a seção 23 |

```mermaid
flowchart TD
    A["fala do cliente + última resposta"] --> B{"cita outro modelo?"}
    B -- sim --> F["False"]
    B -- não --> C{"aceita a capacidade guardada?"}
    C -- sim --> F
    C -- não --> D{"cita outra capacidade?"}
    D -- "sim, e a IA não mudou de assunto" --> Q["a capacidade que ele quer"]
    D -- "sim, mas a IA perguntou outra coisa" --> F
    D -- não --> E{"negação curta à pergunta da capacidade?"}
    E -- sim --> N["None"]
    E -- não --> F
```

**No decisor (`proximo_passo.py`).** `SituacaoTurno.capacidade_perguntada` vale enquanto a capacidade está em aberto (`_capacidade_em_aberto`). O passo `CAPACIDADE` leva `detalhe_da_capacidade(p)` (`capacidade_unica`, `fora`, `recusada`, `pedida`, `oferecido`; nunca preço). A pergunta-modelo é "Essa capacidade serve pra você?"; com algo de fora, "A de 256GB serve pra você?"; recusada, "Você aceita outra capacidade?" ou, sem pedida, "Qual capacidade você procura?"; encerrada, o passo vira `MODELO` com "Quer ver outro modelo?". `_sobre_a_capacidade_unica` escreve o que a IA lê e só diz "a loja só tem" quando `fora` está vazio. `OFERECER_EQUIVALENTE` com `detalhe["capacidade"]` pergunta "Quer conferir o <modelo> de <capacidade>?". Quem liga tudo ao turno: [agente.md](agente.md), "Quando a loja só tem uma capacidade (spec 078)".

## Fluxos principais (com diagramas)

### Como as funções de domínio se encadeiam até a proposta

A montagem real está em `backend/app/application/agente/proposta.py` (`montar_proposta`, linhas ~120-230); o domínio só fornece as peças. A ordem é:

```mermaid
graph TD
    A["Ficha (ficha.py)"] --> B{"pode_passar_preco?"}
    B -- "nao: pendencias()" --> C["IA pergunta o que falta"]
    B -- sim --> D["Item de estoque confirmado (estoque.py, preco_pix)"]
    A --> E{"tem_troca?"}
    E -- sim --> F["avaliar_troca (troca.py)"]
    E -- nao --> G["troca = zero"]
    F -- ValorTroca --> H["troca = valor"]
    F -- "AvaliacaoNaLoja(motivo)" --> I["troca = zero e avisa: valor so na loja"]
    A --> J["data_prevista_compra"]
    J --> K["oportunidade_unica (desconto.py)"]
    L["EstadoDesconto (degraus ja liberados)"] --> M["desconto_total"]
    K --> M
    D --> N["calcular_pagamento (pagamento.py)"]
    H --> N
    G --> N
    I --> N
    M --> N
    O["RegrasPreco + TabelaTaxas + forma de pagamento da ficha"] --> N
    N --> P["Proposta: base, parcela, total_pago, aviso"]
    N --> Q["simular_opcoes: alternativas Pix 1x 10x 12x max"]
    P --> R["Resposta ao cliente (LLM so redige)"]
    Q --> R
```

Pedido de "mais desconto" durante a conversa:

```mermaid
sequenceDiagram
    participant Cli as Cliente
    participant IA as Agente (LLM)
    participant Fer as Ferramenta (application)
    participant Dom as domain.desconto
    Cli->>IA: "consegue um desconto melhor?"
    IA->>Fer: pedir desconto
    Fer->>Dom: decidir_pedido_desconto(politica, estado, MAIS_DESCONTO)
    alt ainda ha degrau
        Dom-->>Fer: DescontoLiberado(estado novo, total)
        Fer-->>IA: total liberado (ex.: R$ 50)
    else teto atingido
        Dom-->>Fer: PassarAoVendedor(ACIMA_DO_TETO, liberado)
        Fer-->>IA: passar ao vendedor (handoff)
    else brinde ou beneficio
        Dom-->>Fer: AnotarBrinde(liberado)
        Fer-->>IA: brinde anotado, sem transferir
    end
    IA-->>Cli: resposta natural
```

### Etapa do kanban a cada turno

`backend/app/application/agente/processar_conversa.py` (~linha 501) chama `atualizar_etapa(etapa_atual, fatos_do_lead(estado), Ator.IA)`; `fatos_do_lead` (em `application/agente/estado.py`) monta `FatosDoLead` com `aparelho_definido = modelo e capacidade na ficha`, `estoque_consultado`, `qualificado = pode_passar_preco(ficha)` e `handoff_realizado = handoff_solicitado`. Se a etapa mudou, o evento `EtapaMudou` é registrado e a etapa é gravada.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    subgraph application
        AG["agente: ferramentas, proposta, estado, processar_conversa"]
        CFG["config: modelos, validacao, casos_de_uso, conexao_erp"]
        FU["followup, distribuir_lead, notificar_vendedor, handoff"]
        MET["metricas"]
        EST["estoque_erp"]
    end
    subgraph adapters
        DB["outbound/db: painel, processamento, followup, conexao_erp, config, metricas"]
        ERP["outbound/mercadophone, estoque/erp_simulado, planilhas"]
        HTTP["inbound/http: painel, followup, conexao_erp, metricas"]
    end
    DOM["domain (puro, sem IO)"]
    AG --> DOM
    CFG --> DOM
    FU --> DOM
    MET --> DOM
    EST --> DOM
    DB --> DOM
    ERP --> DOM
    HTTP --> DOM
```

| Módulo do domínio | Quem usa (exemplos reais) |
|---|---|
| `troca`, `pagamento`, `desconto` | `application/agente/proposta.py`, `application/agente/ferramentas.py`; `estimar_troca` e `parcela_ate` também em `ferramentas/usado.py` e `ferramentas/preco.py` (M22) |
| `cores` | `application/agente/turno/registro.py`, `application/agente/ferramentas/estoque.py`, `ferramentas/preco.py`, `turno/cor_mais_barata.py` (M34) |
| `preco_aparelho`, `desinteresse` | `application/agente/ferramentas/preco.py` (`decidir_preco`, `libera_no_segundo_pedido`), `turno/preco_pedido.py`, `turno/pedidos_preco.py` (`libera_no_segundo_pedido`), `turno/cor_mais_barata.py`; `desinteresse` só no gancho `cor_mais_barata` (M34) |
| `abertura` | `application/agente/turno/abertura.py` (`texto_da_abertura`, spec 056), `turno/objetivo.py` e `perguntas_resposta.py` (`e_pergunta_de_cumprimento`) |
| `retirada` | `application/agente/ferramentas/retirada.py` (`validar_*`, `pergunta_da_retirada`), `ferramentas/fechamento.py` (via `pergunta_da_retirada_na_loja`) |
| `evidencia` | `application/agente/ferramentas/usado.py`, `ferramentas/compra.py`, `processar_conversa.py` |
| `aceite`, `aceite_da_pergunta` | `aceite`: `domain/{repeticao,evidencia,escolha,aceite_da_pergunta}.py` e `application/agente/aceite.py`; `aceite_da_pergunta`: `application/agente/ferramentas/prova_escolha.py` (spec 076) e, desde a spec 078, `estado.py`, `ferramentas/estoque.py`, `turno/capacidade_unica.py` e `domain/proximo_passo.py` |
| `repeticao` | `application/agente/turno/repeticao.py`, `ferramentas/recomendacao.py`, `processar_conversa.py` (`_marcar_perguntas`) |
| `ficha`, `kanban` | `application/agente/estado.py`, `processar_conversa.py`, `conversa_portas.py`, adaptadores `db/painel.py`, `db/processamento.py`, schemas do painel |
| `formas_pagamento` | `application/agente/pergunta_pagamento.py`, `prompt.py`, `application/config/*` |
| `oferta`, `parser_sku` | `application/estoque_erp.py`, `adapters/outbound/mercadophone/mapear.py`, `adapters/outbound/estoque/erp_simulado.py` (desde a spec 042 o Mercado Phone usa só `MotivoDescarte` e `PRECO_MINIMO_OFERTAVEL` de `oferta` e `ACESSORIOS`/`CORES_RE` de `parser_sku`, agora públicos) |
| `cadastro_erp`, `cadastro_erp_traducao`, `cadastro_erp_validacao` | `application/cadastro_erp*.py`, `application/sugerir_cadastro.py`, `application/estoque_erp.py`, `adapters/outbound/mercadophone/{mapear,fonte,conferencia}.py`, `adapters/outbound/db/cadastro_erp.py`, `adapters/outbound/llm/sugeridor_cadastro.py`, `scripts/cadastro_erp.py` |
| `distribuicao` | `application/distribuir_lead.py`, `notificar_vendedor.py` |
| `followup` | `application/followup.py`, `followup_memoria.py`, `adapters/outbound/db/followup.py`, `adapters/inbound/http/followup.py` |
| `retorno_ia` | `application/retorno_ia.py` (`RetornarIA`), `adapters/outbound/db/retorno_ia.py` (`PRAZO_PADRAO_MIN`, `SituacaoEspera`) |
| `transferencia` | `application/agente/ferramentas/fechamento.py` (`chamar_vendedor`), `application/handoff.py` (textos dos motivos) e `application/agente/processar_conversa.py` (aviso do pedido fora de celular) |
| `metricas`, `precos` | `application/metricas.py`, `application/handoff.py`, `adapters/outbound/db/metricas.py`, schemas de métricas |
| `chave_pix` | `application/config/modelos.py`, `validacao.py`, `adapters/outbound/db/config.py` |
| `conexao_erp` | `application/config/conexao_erp.py`, `adapters/outbound/mercadophone/*`, `db/conexao_erp.py`, HTTP `conexao_erp.py` |
| `horario_loja` | `application/horario_loja.py`, `application/agente/{prompt,acordo}.py` (`texto_do_horario`), `domain/intencoes.py`, `migrations/versions/0033_horario_loja.py` |
| `fora_do_horario` | `application/metricas.py` (`resumir_fora_do_horario`, via `MetricasAgente`) |
| `onboarding` | `application/onboarding/*`, `application/auth/*`, `adapters/outbound/db/onboarding.py`, `adapters/inbound/http/{onboarding,schemas_onboarding,auth,erros}.py`, `scripts/liberar_loja.py` |

Dependências **internas** do domínio (só entre arquivos do próprio `app.domain`): `repeticao`, `evidencia` e `escolha` importam `aceite` (spec 076); `aceite_da_oferta` importa `desinteresse` e `negociacao_fala` (spec 077); `proximo_passo` importa `aceite_da_pergunta` e `valores` (spec 078); `aceite_da_pergunta` importa `aceite`, `catalogo`, `cores`, `escolha`, `estoque`, `perguntas_resposta`, `repeticao` e `valores`; `valores` reexporta `aparelho`, `bandeira`, `dinheiro`; `ficha` importa `estoque.Condicao`; `formas_pagamento` importa `ficha.TipoPagamento`; `followup` importa `kanban.Etapa`; `horario_loja` importa `retirada.FaixaHorario`; `intencoes` importa `horario_loja`; `fora_do_horario` importa `metricas.FUSO`, `relogio_turno` e `retirada`; `oferta` e `parser_sku` importam `estoque`/`valores`. Documentos relacionados: [agente.md](agente.md), [atendimento-handoff.md](atendimento-handoff.md), [estoque-erp.md](estoque-erp.md), [config-loja.md](config-loja.md), [painel-api.md](painel-api.md), [../architecture.md](../architecture.md).

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

O domínio **não lê variáveis de ambiente nem banco**. Os parâmetros chegam como argumentos, vindos da **configuração da loja** (lida a cada turno da conversa, CLAUDE.md §6):

| Parâmetro | Tipo do domínio | Vem de |
|---|---|---|
| Tabela de troca (Apple e outras marcas) | `TabelaTroca` | planilha-modelo importada |
| Taxas da maquininha | `TabelaTaxas` | planilha-modelo importada |
| Máx. de parcelas, repassa taxa, desconto Pix, aceita entrada + cartão | `RegrasPreco` | config de preço da loja |
| Teto e degrau do desconto | `PoliticaDesconto` | config de preço da loja |
| Oportunidade única (ativa, dias, valor, conta no teto) | `RegraOportunidadeUnica` | config de preço da loja |
| Formas aceitas | `FormasAceitas` | config da loja |
| Chave Pix | `ChavePix` | config da loja |
| Follow-up | `ConfigFollowup` | config da loja (painel) |
| Conexão ERP | `ConexaoErp` | config da loja (painel) |
| Pesos dos vendedores | `Candidato.peso` | cadastro de vendedores |
| Preço dos modelos de LLM | `PRECOS` | **constante no código** (`precos.py`), não configurável |

O modelo de LLM efetivamente usado vem de `LLM_MODEL`/`LLM_FALLBACK_MODEL` (ver [agente.md](agente.md)); `precos.py` só traduz esse nome em custo.

## Testes (onde estão e o que cobrem)

Todos em `backend/tests/unit/domain/` (rápidos, sem IO, rodam com `cd backend && uv run pytest -m "not integration" -n auto`). Há propriedades com **Hypothesis** em vários.

| Arquivo | Cobre |
|---|---|
| `test_memoria.py` | Spec 075: prova do trecho, assuntos sensíveis e controles negativos, limites e substituição, linhas do bloco |
| `test_aceite.py`, `test_aceite_da_pergunta.py` | Spec 076: a tabela dos três grupos vale em todas as regras (`test_todas_as_regras_concordam`), elogio não afirma a troca, pergunta, negação e ressalva não são "sim"; o que prova e o que não prova em `valores_aceitos` (duas opções, pergunta aberta, outro assunto, valor negado, outro modelo); spec 078: `aceitou_a_capacidade` e `recusou_a_capacidade` com as frases do PRD |
| `test_aceite_da_oferta.py` | Spec 077: fechar e simular, forma única, duas formas, negação e entrada |
| `test_perfil_atendimento.py`, `test_palavroes.py`, `test_estilo.py` | Filtros, validação dos campos novos e palavrões, `exigir_aceite`, transições, `perfil_vigente` (com `versao_id`) e restauração do anterior; tabela de verdade do estilo do turno (sem perfil a linha é igual à de `linha_de_registro`) |
| `test_dinheiro.py` | arredondamento half-up, parse pt-BR, formatação, operadores, `float` rejeitado, propriedades de soma/subtração |
| `test_aparelho.py`, `test_capacidade.py`, `test_bandeira.py` | normalização de modelo, `Capacidade` (GB/TB), `Bandeira.parse` |
| `test_troca.py` | `limitar_troca` (M35: nunca acima do menor preço de venda; sem preço vale a tabela), exemplo oficial (R$ 2.310), limite de bateria, `SEM`, capacidade mais próxima, todas as precedências, outras marcas; `estimar_troca` (parcial desconta só o contado, sem estado = valor sem detalhes, completa = `avaliar_troca` com Hypothesis) |
| `test_pagamento.py` | exemplo oficial 12x (R$ 444,92), sem repasse, entrada + cartão, Pix (% e valor), débito, bandeira "igual", troca maior que o preço, `simular_opcoes`; `maior_taxa`, crédito sem bandeira pela maior taxa e `parcela_ate` (número pedido, acima do máximo, loja sem parcelamento); regra do débito (normal, com taxa, desconto, percentual inválido) e `entrada_do_misto` |
| `test_desconto.py` | escada 50/100, teto não múltiplo do degrau, teto zero, brinde anotado (`AnotarBrinde`), oportunidade única (14 vs 15 dias), `conta_no_teto`, propriedades (nunca passa do teto); M35: `teto_pct` e `teto_para`, degraus com teto em %, `desconto_total(preco=)` e `decidir_concorrente` (caso real de R$ 3.600 x R$ 4.999) |
| `test_negociacao_fala.py`, `test_negacao_estoque.py` | M35: `ameaca_ir_embora` ("vou embora" só com contexto de compra, negação, "deixa pra lá") e `cita_concorrente`; `modelos_negados` (modelo inteiro x cor ou capacidade, lista "13 nem 14", só iPhone) |
| `test_nome_cliente.py`, `test_negociacao_fala.py`, `test_desinteresse.py`, `test_preco_aparelho.py` | Spec 028: `primeiro_nome_do_perfil` ("Murillo Pinna" vira "Murillo", "🔥Mari🔥" vira "Mari", empresa, dígito, só emoji e uma letra viram `None`), `valor_citado` e `faz_contraproposta` ("se fizer 3.300 no Pix eu fecho" sim, "3.470 tá puxado" não, capacidade e parcela ignoradas), `pede_desconto` e os casos de desinteresse de 2026-12-11 ("tá puxado", "tá pesado", "salgado"), `pergunta_valor_troca` |
| `test_relogio_turno.py`, `test_garantia.py`, `test_pagamento.py`, `test_troca.py`, `test_recomendacao.py`, `test_preco_aparelho.py`, `test_onboarding.py`, `test_transferencia.py` | Spec 029: `situacao_loja` (aberta, antes de abrir, depois de fechar, dia sem faixa, sem cadastro), `saudacao` e `precisa_saudar` (limite de 6 h); `garantia_divergente` (1 ano = 12 meses, número por extenso, prazo longe da palavra passa, sem cadastro diverge), `garantia_cadastrada` e `frase_da_garantia`; `valor_negociado` (à vista, parcela, troca que cobre); `limitar_troca` com o preço do desejado; `marca_desejada` com frases reais (`MarcaAmbigua`) e `aparelhos_do_cliente`; `perguntar_cor`; pendência "Garantia"; `MOTIVOS_DA_IA` |
| `test_ficha.py` | pendências em ordem, sem troca, usado na loja, campos por tipo de pagamento (a bandeira não é pendência), atualização imutável, JSON ida e volta, propriedades |
| `test_repeticao.py` | assuntos da resposta (só frases com `?`), `respondeu` por assunto, `ignoradas` (o `padrao` saiu na spec 052); M27: `frases_repetidas` (valor igual em formatos diferentes, aviso de pré-análise, pergunta nunca entra, anterior vazia; spec 056: `ditos` — valor dito numa resposta mais antiga, valor novo que mantém a frase) e `sem_frases` (devolve a original se não sobra texto) |
| `test_escolha.py` | Spec 069: pergunta x aceite (`e_pergunta`), `cita_modelo` (16 x 16e x 16 Pro, "15 dias"), capacidade, cor recusada, `ler_escolha` (modelo, posição, mais barato, parecido, aceite curto com um só oferecido, dois citados) e ida e volta de `Oferecido`; `test_repeticao.py` ganhou `test_pergunta_das_opcoes_nao_e_ignorada` |
| `test_pergunta_pendente.py` | M28: toda pendência perguntável tem frase com uma pergunta, a bandeira nunca, bateria pergunta antes da dica, frases neutras (sem "senhor" nem gíria) e reconhecidas pelo assunto da pendência (`assuntos_da_resposta`), pagamento com as formas aceitas (várias, uma, nenhuma), `proxima_pergunta` na ordem, com `pular` e com ficha completa, `e_despedida` e `nao_e_despedida` parametrizados; spec 052: sem `proxima_pergunta` nem `proxima_pendencia` |
| `test_mensagem_partes.py`, `test_foto.py` | M27: `quebrar_mensagem` (cabe = inteira, parágrafo/linha/frase, lista e valor inteiros, excedente na última, pergunta na última, sem parte vazia) e `escolher_foto` com `exigir_cor` |
| `test_formas_pagamento.py` | formas aceitas e regra de entrada + crédito |
| `test_catalogo.py` | `normalizar_cor` (aliases, paleta do modelo, cor curta e a ambígua, idempotência), `faixa_do_modelo` e `ano_lancamento` parametrizados, nível desconhecido, `equivalentes` (mesmo nível, ordem por ano, sem ano por último, S24 nunca traz A21s; M35: ano mais próximo do pedido, caso do S24 FE); spec 078: `parecidos_com_capacidade` |
| `test_intencoes.py`, `test_recomendacao.py` | Spec 053: horário do FAQ em frase legível (geral, de um dia, com observação, texto antigo inalterado, `resposta_cobre` com as horas da grade); extração das perguntas (nota fiscal, juros, débito, moeda, misto; "desconto no débito" não é negociação), `responder_faq` (garantia por tipo e texto antigo, nota fiscal, moeda) e `resposta_cobre`; `recomendar` com `acima` só por degrau real (geração anterior nunca é "passo acima") |
| `test_kanban.py` | derivação da etapa, não regressão, venda fechada, movimento manual, eventos, propriedade da cadeia |
| `test_estoque.py` | `ItemEstoque`, `filtrar`, `resolver_modelo` (ambiguidade, exato vs prefixo) |
| `test_estoque_lista_de_modelos.py` | Spec 062 acrescentou `so_marca` com condição e plural, Redmi/Poco, `condicao_citada` e `resolver_modelo` com a marca antes do iPhone conhecido. Spec 060: `so_marca` ("iPhone", "um iphone", "Samsung", "celular samsung" → marca; "iPhone 15", "Galaxy S", "A15" → `None`), `mais_novos` (os 3 mais novos, empate pelo preço, sem ano no fim, sem repetir) e `resolver_modelo` com só a marca |
| `test_oferta.py` | cada motivo de descarte, precedência, R$ 0,01 |
| `test_parser_sku.py` | os 39 SKUs do seed do `erp-mock` + acessórios + confiança baixa |
| `test_distribuicao.py` | 1.000 leads 50/30/20, desempate, inativos, pesos, mudança de peso |
| `test_followup.py` | todas as esperas, limites exatos, fuso, horário, config inválida, prazo do retorno (`retorno_ia_minutos`: 2 a 60, `None`) e as opções do M42 (padrões, `retorno_calado_minutos` de 5 a 120) |
| `test_retorno_ia.py`, `test_transferencia.py` | `decidir_retorno` (volta após o prazo, não volta antes, prazo `None`, dono IA; M42: opções A e B, janela de 12 h, `CALADO` fora do horário e sem horário cadastrado, opções desligadas iguais ao M21), frases dentro e fora do horário, "amanhã às 9h", sem horário; motivos válidos, `fala_de_pos_venda` parametrizada (e o que **não** é pós-venda); spec 080: a tabela de `destino_fora_de_celular`, o trecho limpo e curto, o pedido repetido e o limite de 5 |
| `test_metricas.py`, `test_precos.py` | período em UTC-3, variação %, taxa de cache, classificação de motivo, custo em `Decimal` |
| `test_evidencia.py` | `fala_cita` por assunto, `assuntos_perguntados` (só frases com `?`), `afirma_troca` (negativa, "tenho um iPhone", "sim" depois da pergunta) |
| `test_evidencia_usado.py` | Spec 071: `partes_citadas` (cada parte e o que não cita nada) e `afirma_sem_avarias` (as expressões e a negação) |
| `test_preco_aparelho.py`, `test_desinteresse.py` | M34: `decidir_preco` (sem data nunca libera, sem capacidade pede capacidade, cores no mesmo preço saem direto, cores com preços diferentes pedem a cor, insistência e "tanto faz" → cor mais cara) e `mostra_desinteresse` (negação, "caro amigo", pedido de desconto). `test_preco_aparelho.py` mantém os casos de `pede_preco`. Spec 037: a ordem capacidade, condição, cor, data (`test_condicao_antes_da_data`, `test_data_trava`), `opcao_mais_cara` e `frase_assumida`; os testes de `DoisPrecos` foram reescritos |
| `test_preferencia.py` | `sem_preferencia_em` e, no M34, "ainda não sei" para `DATA_COMPRA`; spec 037: `CONDICAO` |
| `test_perguntas.py` | Spec 050: as 7 perguntas nas 3 colunas de tom, o emoji por política (`LIVRE` põe, as outras não), o texto de hoje sem perfil (literal, caractere a caractere), `motivo` e a lista de cores |
| `test_perguntas_resposta.py` | Spec 037: `perguntas_da_resposta` e `mais_de_uma_pergunta` (URL não conta, cumprimento não conta, aspas e parênteses depois do "?"); spec 066: `e_pergunta_do_cliente` (com e sem "?", saudação curta e "mas" antes da palavra de pergunta, "?" de URL não conta); spec 052: as perguntas emendadas por "e" (caso de 2026-12-17) contam como duas, e "Qual cor e capacidade?" continua uma |
| `test_opcao_padrao.py` | Spec 066: `capacidade_pelo_uso` (fotos, vídeos e jogos pedem a menor de 256GB para cima, sem nenhuma a maior; trabalho, presente e sem uso dão `None`), `opcao_padrao` por campo (capacidade pelo uso ou a menor, condição de menor preço, cor de menor preço com empate pela de mais unidades), lista vazia e campo inválido levantam `ValueError`, `frase_assumida(pelo_uso=)` e `decidir_preco(usos=)` com `PrecoExato.capacidade_pelo_uso` |
| `test_proximo_passo_pergunta_opcional.py` | Spec 066: `pergunta_livre` vira `Objetivo.pergunta_opcional` (só com passo diferente de `NENHUM`), `cobra_pergunta` falso com ela, `PERGUNTA_OPCIONAL` no `texto_do_objetivo` antes da pergunta-modelo |
| `test_preco_aparelho_a_partir_de.py` | Spec 059: `libera_no_segundo_pedido` (0, 1 e 2 pedidos), `menor_preco` (o mais barato, empate na menor capacidade, cor recusada fora, só recusadas usa todas, lista vazia levanta), `decidir_preco(segundo_pedido=True)` (sem capacidade, condição ou com cores de preços diferentes vira `APartirDe`; a ordem capacidade, condição, cor; a data não segura; o uso continua primeiro; "tanto faz" segue pela opção padrão (spec 066: a mais em conta); produto definido é o mesmo exato de antes) |
| `test_proximo_passo.py` | Spec 052: `decidir` (a ordem de prioridade regra a regra, o caso de 2026-12-17 nos ritmos direto e consultivo (spec 056: sem os modos da 1ª resposta), nome do perfil do WhatsApp nunca vira `NOME`, o último candidato vence, `pular`), a pergunta-modelo de cada passo nos três tons, `texto_do_objetivo`, `candidato_da_ficha` e `passo_da_pendencia`; spec 076: `test_motivo_so_quando_faz_sentido` (sem motivo em cor, capacidade e condição) |
| `test_proximo_passo_alternativas.py`, `test_assunto_pergunta.py` | Spec 067: contrato de `PASSOS_LIVRES` e `MAX_ALTERNATIVAS`; `alternativas_do_turno` (ordem natural, até 2, o preferido nunca é alternativa de si mesmo, `NOME` só se não conhecido nem perguntado, `DATA` exige o modelo, troca e pagamento só com `preco_dito`, só a próxima etapa do aparelho, `pular` e `ja_resolvido` respeitados, sem alternativas com preço travado, usado, escolha de opção, concorrente e paradas); `texto_do_objetivo` com a linha das alternativas e idêntico sem elas; `assunto_da_pergunta` por assunto (palavras inteiras, sem acento, "se chama" é nome) e `None` sem palavra conhecida; spec 068: `assuntos_da_pergunta` ("dia a dia" é uso, "bom dia" e "de novo" não são data nem condição, cor e capacidade na mesma pergunta, "pra que eu já te passe" não é uso, ordem natural sem repetir, `()` sem assunto); spec 078: a única capacidade sem alternativas em qualquer turno e o texto do objetivo com o que ficou de fora |
| `test_proximo_passo_uso_antes.py` | Spec 063: `_uso_antes` pelo `decidir` (só a marca e a recomendação sem orçamento: uso, com o orçamento adiado; `MARCA` e `ORCAMENTO` de origem `recomendacao`; modelo na ficha, uso dito ou perguntado e `ORCAMENTO` de origem `estoque` não mudam; o adiado volta no turno seguinte) |
| `test_cores.py` | M34: `lista_de_cores` (sem repetir, maiúscula, ordem por unidades), `formatar_lista_cores`, `cor_mais_barata`; spec 063: `juntar_em_frase` (uma, duas, três e vazio); M29: `cores_da_fala` (caso de 2026-12-08: "nada de preto" e "tem rosa ou azul?"; "tem azul não?" não recusa; "preto nem branco"; verbo depois da cor recusada fecha a recusa, `test_verbo_depois_da_cor_recusada_fecha_a_recusa`), `familia_da_cor`, `cor_ao_cliente` (Pink/Black/Blue em português, Desert Titanium igual) |
| `test_resiliencia.py`, `test_midia.py` | M41: `decidir_apos_falha` (1ª nova tentativa, 2ª e além vendedor), as constantes da spec; marcadores de ida e volta, `acao_para_midia` por tipo e dono, `nome_do_tipo` e os motivos novos como falha técnica |
| `test_retirada.py` | Validação de retirada, período e entrega e `pergunta_da_retirada` (só o horário, tratamento, hoje/amanhã/data, horário com minutos, casos genéricos) |
| `test_abertura.py` | `texto_da_abertura` (spec 056: a tabela de exemplos da tech-spec, com e sem nome, sem atendente, papel que cita a loja, emoji, saudação maiúscula) e `e_pergunta_de_cumprimento`; os testes de `separar_abertura` saíram com a função |
| `test_chave_pix.py`, `test_conexao_erp.py` | normalizações e validações, vencimento da sincronização |
| `test_cadastro_erp_{tipos,traducao,validacao}.py` | Cadastro do ERP por loja (spec 042): tipos e regras padrão, cada regra da tradução, `chave_modelo`, `aplicar_decisao`, regressão do caso real da Laviola (2026-12-15), validação da sugestão, teto e alertas |
| `test_taxas_erp.py` | `montar_taxas_erp` (spec 038): classificação pelo nome, bandeira, maior taxa entre duplicadas, preenchimento das 5 bandeiras, parcelas inválidas e avisos |
| `test_horario_loja.py`, `test_fora_do_horario.py` | Spec 053: a grade (7 dias, ao menos um aberto, fecha depois de abrir, observação até 200), `de_mapa` e o que fica fora do canônico, `converter_texto_livre` (o exemplo real com feriado, variações de chave e de hora, o que não converte), `texto_do_horario` (canônico com e sem observação, meia hora, texto antigo como foi escrito); o ganho fora do horário (limites de abrir e fechar, hora local e não UTC, espera até abrir, uma conversa conta uma vez, acordos e prontos só de leads das conversas fora, médias sem amostra) |
| `test_pendencia.py` | `pendencia_de` (spec 047): tabela da Nova (sem visto, visto antes e depois da atribuição, atribuição antiga), contagem das mensagens do cliente depois do marco, "Sem vendedor", `nova_do_vendedor` só para o gerente com login, visto de outro login não conta, admin vazio, `precisa_de_voce` |
| `test_acesso.py`, `test_equipe.py` | `decidir_acesso_loja` (com a tabela papel × área × método), `pode_ver_lead` e `pode_remover_gerente`; `decidir_acesso_loja`: dono da própria loja e de outra, admin lendo, admin escrevendo em `ADMIN_ALTERA` e `SO_LOJA`, sessão sem loja que não é admin, `HEAD` e métodos em minúsculas |
| `qualidade/test_valor_liberado_nao_dito.py` | Spec 059 e 065: `valor_liberado_nao_dito` (spec 065: lê o `preco_pix` e o `a_partir_de.preco_pix`, e ainda o `texto_pronto` das conversas antigas; acusa quando o cliente pediu o preço, a ferramenta liberou `preco` ou `a_partir_de` com R$ e a resposta não o diz; não acusa com o valor dito, sem pedido, pedido antigo já atendido, `texto_pronto` sem valor, ferramenta com erro, turno sem resposta ou fora do dia; pedido de turno anterior sem valor dito desde então acusa) |
| `test_valores_conferidos.py` | Spec 065: `valores_da_resposta` (com e sem R$, milhar, centavos, formatos `R$4.199` e `R$ 4199,00`; nunca `128GB`, `12x`, `87%`, `iPhone 15`, hora e data), `valores_permitidos`, `valores_sem_origem` (`test_arredondado_nao_bate`), `valores_do_cliente` ("4 mil", "5k") e `valores_no_json` (inteiro solto não vale) |
| `test_anonimizar.py`, `qualidade/test_checagens.py`, `qualidade/test_agregacao.py` | Anonimização (CPF validado, nomes sem acento, `R$` preservado) e as checagens da qualidade da IA (positivos, negativos, recusa de negócio, saída indisponível, limites), agregação e mediana |

`backend/tests/unit/test_camadas.py` e o `lint-imports` (CI) garantem a regra de camadas.

## Pegadinhas e dívidas técnicas

- **Divergência (capacidade fora da tabela).** `context.md` §3.1 diz "capacidade que não está na tabela -> menor capacidade mais próxima". No código (`TabelaTroca.buscar`) é a **maior capacidade menor ou igual** à informada; capacidade **menor que todas** da tabela não usa a menor linha, vai para a loja (`CAPACIDADE_ABAIXO_DA_TABELA`). O context não menciona esse motivo.
- **Funcionalidades fora do §3 do context.md.** Distribuição por porcentagem, follow-up, métricas, chave Pix, conexão ERP, parser de SKU, oferta, preços de LLM e `conta_no_teto` da oportunidade única existem no código mas não estão descritos em §3 (aparecem em decisões/status). Quem alterar uma regra deve conferir `context.md` §10 e §12 também.
- **Kanban: regressão manual e re-derivação.** `calcular_etapa` usa `max(atual, alvo)`; se o vendedor puxar um lead para trás manualmente enquanto os fatos (ex.: `handoff_realizado`) continuam verdadeiros, o próximo turno da IA pode reavançar a etapa (inferência da leitura do código; vale um teste de aplicação). Também: `FatosDoLead.venda_fechada` existe mas é deliberadamente ignorado no cálculo.
- **`aparelho_definido` exige modelo E capacidade** (definido em `application/agente/estado.py::fatos_do_lead`), enquanto `context.md` §3.5 só diz "aparelho desejado definido".
- **`Pendencia` tem numeração com buracos** (11 a 13 não existem; vai de 10 a 14). Os valores não são persistidos pela ficha (que guarda os dados, não as pendências), mas não use o valor numérico como contrato.
- **Dois fusos constantes duplicados.** `followup.FUSO_LOJA` e `metricas.FUSO` são o mesmo UTC-3 fixo, definidos separadamente. Se o Brasil voltar ao horário de verão, é preciso trocar nos dois (e no `AT TIME ZONE` do Postgres).
- **Parse de dinheiro ambíguo.** `Dinheiro.de("2.310")` é **2310** (milhar pt-BR), mas `"2.5"` é 2,50 e `"0.005"` é 0,01. Para valores vindos de JSON/Decimal use `Decimal`; só passe string livre quando for texto de cliente/planilha pt-BR.
- **`PRECOS` é um dict mutável global** em `precos.py` (preços embutidos no código, conferir periodicamente com os provedores; comentário no código marca `gpt-6-luna` como "informado em 2026-11-23"). Modelo sem preço retorna `None` e some do custo, sem erro.
- **Classificação de motivo de handoff por trecho.** `classificar_motivo_handoff` reconhece trechos amplos (`pessoa`, `falar com`, `humano`); uma frase livre da IA que contenha essas palavras por outro motivo é classificada como `PEDIDO_CLIENTE`. `MotivoHandoff` mora em `metricas.py` embora seja um conceito de handoff.
- **`MotivoDescarte.ITEM_MALFORMADO` e `SKU_DUPLICADO`** não são produzidos por `motivo_nao_ofertavel`; são aplicados por quem chama (adaptador/relatório). Ao procurar "quem decide", olhe também `application/estoque_erp.py` e `adapters/outbound/mercadophone/mapear.py`.
- **`simular_opcoes` ignora entrada** e usa só crédito; as alternativas de uma proposta "entrada + cartão" são calculadas **sem entrada** (a aplicação já avisa isso em `observacao_alternativas`).
- **`total_pago` pode diferir em centavos** do cálculo "contínuo" por causa do arredondamento da parcela (12x de R$ 444,92 = R$ 5.339,04, enquanto `4.830 * 1,1054` = R$ 5.339,08). É intencional (`total = entrada + parcela * n`), mas pode confundir conferência manual.
- **Acoplamento interno.** `formas_pagamento.py` depende de `ficha.TipoPagamento` e `ficha.py` de `estoque.Condicao`; o enum de pagamento poderia viver em módulo próprio se a ficha crescer.
- **`evidencia.py` é heurística de regex**: falso negativo (o cliente disse e a regex não casa, como uma data por extenso fora da lista) só faz a IA perguntar de novo, é seguro; falso positivo deixa passar um valor sem prova real. `Assunto.DATA` aceita palavras soltas como "mes", "agora", "logo" e "semana", e `Assunto.PAGAMENTO` aceita "link" e "entrada". `_APARELHO` casa até um número solto ("12"), mas só vale quando a IA perguntou da troca (`perguntou=True`). Ajustou o vocabulário? Atualize `test_evidencia.py`.
- **`elogio.py` deixou de existir (M29).** Os limiares de bateria e capacidade e a regex de aprovação saíram do código junto com o gancho; o elogio é do prompt.
- **`abertura.py` (histórico, superado pela spec 056):** o antigo `separar_abertura` copiava as regras do gancho `turno/apresentacao.py` (removido no M29) e foi removido junto com seus helpers; o módulo hoje tem `texto_da_abertura`, `pedido_alem_do_cumprimento` e `e_pergunta_de_cumprimento`.
- **`pergunta_da_retirada` só escreve a pergunta**: quem decide se ela é enviada é a IA (`proxima_pergunta` é sugestão). O "hoje" e o "já fechou" dependem do `agora` que o chamador passa (o relógio das ferramentas, `_agora_local`).
- **Dois `Condicao` no domínio**: `onboarding.Condicao` (resposta do dono sobre o que a loja vende: novos, seminovos, ambos) e `estoque.Condicao` (estado de um aparelho: novo, seminovo). Importe sempre pelo módulo certo.
- **O domínio de onboarding conhece os nomes do checklist** (`perfil`, `vendedores`, `regras_preco`, `pagamento`, `taxas`, `tabela_troca`, `estoque`, `mapeamento_sku`) como strings (`_POR_CHECKLIST`). Renomear uma chave em `application/config` sem mexer aqui faz a aba parecer sempre pendente (`checklist.get(chave, False)`).
- **`fala_de_pos_venda` é regex sobre texto normalizado**: falso negativo (pós-venda escrito de outro jeito) só faz a IA responder em vez de transferir, e o cliente ainda pode pedir uma pessoa; falso positivo ("comprei aí e adorei") transfere sem necessidade. Ajuste `PADROES_POS_VENDA`, não a regra.
- **O prazo do retorno tem limites duplicados**: 2, 60 e 5 existem em `domain/retorno_ia.py` (`PRAZO_MIN`/`MAX`/`PADRAO`), em `domain/followup.py` (`RETORNO_IA_*`), na CHECK da migration 0014 e no front (`frontend/src/features/configuracoes/followup.ts`). Mudou um? Mude todos.
- **O domínio do retorno não conhece fuso**: `decidir_retorno`, `loja_aberta` e `frase_retorno` recebem datetimes **sem fuso** em hora local da loja; quem converte do UTC é `application/retorno_ia.py` (`_FUSO_LOJA`, UTC-3 fixo, sem fuso por loja). Passar um datetime com fuso misturado com um sem fuso levanta `TypeError` na subtração.
- **Sem bandeira, o valor é o teto, não o preço exato (M22).** `calcular_pagamento` com `bandeira=None` usa `maior_taxa`; o cliente que paga numa bandeira de taxa menor paga menos. Por isso todo texto do cartão sem bandeira diz "até". `simular_opcoes` deixou de assumir Mastercard como padrão: quem chamava sem bandeira e esperava a taxa da Mastercard agora recebe a maior.
- **`estimar_troca` aceita condição que `avaliar_troca` recusaria.** A condição parcial pode estar quase vazia (tudo `None`): o valor é o "sem detalhes" da tabela. Só `completa` (tela, traseira, carcaça e bateria) diferencia estimativa de valor da tabela; `camera_ok`, `outros_defeitos` e `peca_trocada` não entram em `completa`.
- **`repeticao.py` é heurística de regex, como `evidencia.py`.** Falso positivo de `respondeu` (um número solto vira capacidade; "não" no começo vale para qualquer assunto) faz a IA seguir sem a informação; falso negativo faz a IA assumir o padrão e avançar. Os dois são seguros (a IA nunca fica presa), mas o padrão pode contrariar o que o cliente quis dizer. Vocabulário novo exige teste em `test_repeticao.py`.

- **O nível e o ano de um modelo saem de regex sobre o nome (M23).** `faixa_do_modelo` e `ano_lancamento` não têm tabela de produtos: um modelo novo que as regras não conhecem fica sem ano (vai por último) ou, em marca sem regra própria, sem nível, e então **não gera equivalente** (de propósito: melhor não sugerir do que sugerir errado). Lançamento de linha nova (um Galaxy S27, um iPhone 18) é coberto pelas fórmulas, mas uma linha com outro padrão de nome exige regra e teste parametrizado em `test_catalogo.py`.
- **`faixa_do_modelo` passou a devolver `None` (M23).** Quem comparar o nível com `<`/`-` sem tratar `None` quebra; hoje só `equivalentes` o usa, e a única comparação é de igualdade (`faixa_do_modelo(i.modelo) is not faixa`).
- **Débito `NORMAL` ignora a taxa mesmo com `repassa_taxa=True` (M23).** É decisão do dono ao escolher "preço normal" no painel (a loja absorve), mas pode surpreender quem lê a conta do cartão e a do débito lado a lado: o cartão repassa a taxa, o débito não.
- **`entrada_do_misto` não aplica o desconto do Pix na entrada (M23)**, como o `EntradaMaisCredito` já fazia: "metade no Pix" é metade do preço de tabela, não do preço à vista com desconto.
- **`sem_juros_ate = 1` não é "1x sem juros" (M27).** É o valor que significa "a loja não tem parcelamento sem juros": `calcular_pagamento` só zera a taxa com `sem_juros_ate >= 2`, então o 1x do crédito segue com a taxa de 1x como antes da spec 015. Quem ler o campo como "sem juros até N" sem esse detalhe dirá "sem juros em até 1x" (o prompt e `frase_sem_juros` tratam esse caso).
- **`frases_repetidas` é regex sobre o texto, como `repeticao.py` (M27).** O aviso é detectado por `pré-análise`/`pré-avaliação`/`aparelho em mãos`; uma redação nova do aviso ("confirmamos em loja") passa batido. Valor só é lido no formato `R$ 1.234,56` ("mil e cem reais" não conta). A frase também some se tiver o mesmo valor de **qualquer** frase da resposta anterior (ex.: o preço do aparelho dito de novo sem o cliente pedir): é o comportamento desejado, mas não distingue "valor da troca" de "valor do aparelho".
- **`quebrar_mensagem` conta caracteres, não o tamanho na tela (M27).** O limite de 300 vale para o texto bruto, com marcação (`*negrito*`); e o excedente de `max_partes` pode deixar a última parte bem maior que o limite.
- **`e_despedida` e `_FRASES` são texto fixo (M28).** A despedida é regex (marca de agradecimento sem palavra de pedido): na dúvida conta como despedida e nada é acrescentado; e as frases prontas não seguem o tom do cliente nem o perfil da loja. Frase nova de pendência precisa ser reconhecida pelo assunto certo em `repeticao.assuntos_da_resposta` (o teste `test_a_frase_e_reconhecida_como_o_assunto_da_pendencia` cobre).
- **`cores_da_fala` é regra de regex e vocabulário fechado (M29).** Só entende nomes e apelidos do `catalogo` (`canonico_exato`, sem tolerar erro de digitação) que tenham família; "sem" + cor sempre recusa; cor logo depois de um acessório da lista `_ACESSORIOS` ("sem capinha preta") é ignorada, mas acessório fora da lista ainda pode virar pedido (o cliente pedir a cor de novo desfaz a recusa). Cor sem família (Desert Titanium) nunca é recusada. Ao incluir uma cor nova no cadastro, acrescente-a a `_FAMILIA` (catalogo) e, se for cor comum, a `_EM_PORTUGUES` (cores).
- **A trava do preço é só do aparelho e é função pura, mas a "data respondida" vem de fora (M34).** `decidir_preco` recebe `data_respondida` já calculado; quem lê a ficha, o "ainda não sei" e a fala é `consultar_preco` (aplicação). Mudar o vocabulário do "ainda não sei" (`_NAO_SEI_A_DATA` em `preferencia.py`) não muda `decidir_preco`, e vice-versa.
- **`mostra_desinteresse` e `cores_da_fala` são regex de vocabulário fechado (M34).** "Vou pensar", "tem desconto?" e "caro" disparam a oferta da cor mais barata; frase fora da lista ("tá puxadinho") não. Negação por janela de 3 palavras: "não, achei caro" (vírgula no meio) conta como desinteresse. Palavra nova exige teste em `test_desinteresse.py`.
- **`cores.py` agora importa `estoque.py` (M34).** `lista_de_cores` e `cor_mais_barata` recebem `ItemEstoque`; a regra do `import-linter` (domínio não importa fora de `app.domain`) continua valendo, mas `estoque.py` não pode importar `cores.py` (ciclo).
- **`cita_concorrente` existe mas ninguém a chama (M35).** O gancho `ameaca` só usa `ameaca_ir_embora`; a decisão de chamar `comparar_concorrente` é da IA, pelo prompt, e `cita_concorrente` ficou só com testes. Se a IA não chamar a ferramenta quando o cliente cita o preço da outra loja, nenhum gancho garante a resposta.
- **`ameaca_ir_embora` e `pede_barato` são regex (M35).** Frase fora dos padrões ("então eu vou dar uma olhada por aí") não dispara o gancho nem a lista "mais em conta"; vocabulário novo exige teste em `test_negociacao_fala.py` ou `test_recomendacao.py`. A janela de negação é de 3 palavras na mesma oração.
- **`modelos_negados` só cobre iPhone (M35).** Marca nova no catálogo precisa de regex própria; negação de Samsung ou Motorola passa batida pelo gancho `negou_estoque`.
- **Teto em % e `desconto_teto` em reais convivem (M35).** `PoliticaDesconto` sempre exige o `teto` em reais (>= 0); com `teto_pct` ele é só reserva (a API, o painel e a planilha ainda o gravam). Quem lê `politica.teto` diretamente ignora o %: a checagem `desconto_acima_do_teto` da qualidade da IA (`domain/qualidade/checagens.py`, alimentada por `adapters/outbound/db/qualidade_fonte.py`) ainda usa só o teto em reais.
- **`cita_concorrente` deixou de ser código morto (spec 028).** A pegadinha do M35 acima ficou superada: o gancho `turno/desconto_pedido.py` e `ferramentas/concorrente.py::_origem` a leem. Continua regex: "vi mais barato" sem nenhum dos padrões não dispara a pergunta do valor.
- **`valor_citado` pega um só preço, por prioridade de padrão (spec 028).** A ordem é "N mil", "R$ N", número com ponto de milhar e número solto, não a posição na frase: "vi a R$ 3.200 e quero por 3.000" devolve 3.200; um número de 3 a 6 dígitos que não seja capacidade, parcela, porcentagem ou `mAh` conta ("iPhone 15 Pro 1024" sem unidade seria lido como preço). O piso de R$ 300 evita capacidade e modelo, mas não protege contra CEP ou ano.
- **"512" só é preço com "R$" (spec 028).** `valor_citado` descarta 512/1024/2048 escritos sem "R$", ponto de milhar ou "mil" (são capacidade); com o piso de R$ 300, nenhum outro número de capacidade passa como preço.
- **Contraproposta com parcelas fica com a IA (spec 028).** `faz_contraproposta` descarta qualquer fala com parcela, entrada ou pagamento dividido, então "faz 3.300 em 10x?" não passa por `comparar_concorrente` (que compara com o Pix à vista): a IA responde como antes da M38.
- **`primeiro_nome_do_perfil` é lista, não modelo (spec 028).** Nome raro que coincida com uma palavra da lista de empresa ou genérica ("Cell", "Mobile", "Amor") vira `None` e a IA pergunta; apelido sem cara de empresa ("Rei do Pix") passa como "Rei". Perfil só com título e sem outra palavra ("Dr.") devolve `None`.
- **`garantia_divergente` é regex de prazo, não entende a frase (spec 029).** Só confere "<número> <unidade>" perto da palavra "garantia" (até 6 palavras, antes ou depois). Número por extenso fora da lista (`vinte`, `quarenta e cinco`), "um mês e meio", "garantia de 3x" e "garantia vitalícia" não são lidos: passam sem conferência. Uma frase que cita um prazo verdadeiro de outro assunto perto da palavra ("o prazo para trocar é 7 dias, e a garantia cobre defeito") diverge e é trocada. O mês vale 30 dias e o ano 360: "1 ano" casa com "12 meses", mas não com "365 dias".
- **A garantia obrigatória só barra o envio do onboarding (spec 029).** `garantia_cadastrada` exige o texto geral **ou** novo e seminovo juntos; loja que só preencheu um dos dois tipos fica com a pendência. Loja que já estava `liberado` não volta de situação: só vê o aviso no painel; a IA não tem prazo para dizer e a `validacao_saida` troca qualquer prazo que ela escreva por "o vendedor confirma a garantia".
- **`situacao_loja` não conhece feriado, intervalo de almoço nem fuso (spec 029).** Cada dia tem uma faixa só (`HorarioFuncionamento`); o domínio recebe hora de parede já convertida. Horário cadastrado ilegível conta como "sem cadastro" (`None`) e a IA não afirma nada. A busca do próximo dia vai até 7 dias à frente.
- **`marca_desejada` devolve um tipo a mais e o aparelho do cliente é lista de padrões (spec 029).** Quem chamar e esperar texto ou `None` precisa tratar `MarcaAmbigua` (hoje só `ferramentas/recomendacao.py` chama). O que é "do cliente" só é reconhecido depois de um verbo de posse (`tenho`, `uso`, `meu`...) ou perto de "na troca": "Samsung é o que eu uso, quero um iPhone" (marca antes do verbo) devolve `MarcaAmbigua` (Samsung, Apple) em vez de só Apple. Conferido rodando a função.
- **`limitar_troca` tem dois formatos de chamada (spec 029).** O 2º argumento aceita `Dinheiro`, lista ou `None` para não quebrar o chamador da spec 024; o código novo passa o menor preço de venda (`Dinheiro`) e o `preco_desejado`.
- **O marcador de mídia é texto comum no banco (spec 031).** `[cliente enviou um vídeo]` é gravado como `tipo="texto"` em `mensagens.texto`; o painel e o vendedor o veem como uma mensagem normal e o LLM o lê como fala do cliente (a figurinha como 1ª mensagem chega ao LLM assim). `ler_marcador` só reconhece o texto exato (com `strip`): um cliente que digite a frase igual aciona a transferência.
- **"Primeira mensagem" da figurinha é "ainda não há mensagem do cliente" (spec 031).** Quem decide é `ProcessarMensagemWhatsApp._situacao`, olhando as mensagens do lead; o domínio só recebe o booleano. Sem a leitura montada (testes), assume "não é a primeira" e ignora.
- **`decidir_apos_falha` não conhece a causa (spec 031).** Erro do turno, estouro de tempo e varredura contam igual; o evento `turno_falhou` guarda a `causa`, mas a regra só usa a contagem por `mensagem_id`.
- **O prazo da opção B tem limites duplicados (M42).** 5, 120 e 15 existem em `domain/followup.py` (`RETORNO_CALADO_*`), na CHECK `ck_config_followup_retorno_calado_minutos_ok` (migration 0023 e `models.py`) e no front (`followup.ts`). Mudou um? Mude todos.
- **O recorte de 12 h é feito no SQL e no domínio (M42).** `LeituraRetornoSql` usa `ESPERA_MAXIMA` (como `espera_maxima_s`) para só entregar espera e transferência com menos de 12 h, e `decidir_retorno` confere de novo. Mexer só no domínio não muda quem vira candidata.
- **Assumir sem escrever não conta como fala do vendedor (M42).** `ultima_fala_vendedor_em` só vem de mensagem do vendedor; com o cliente calado, o vendedor que apenas assumiu continua sujeito ao `CALADO`.
- **"Mais cara" é só o maior `preco_pix` (spec 037).** `opcao_mais_cara` não olha capacidade nem condição para desempatar: um seminovo mais caro que o novo, ou uma capacidade menor mais cara, é a escolhida; o empate fica com o primeiro do estoque.
- **Dois `mais_de_uma_pergunta` no domínio (spec 037).** `domain/perguntas_resposta.py` (conta perguntas de um texto, para o verificador do turno) e `domain/qualidade/checagens.py` (checagem da qualidade sobre uma conversa analisada) usam o mesmo nome com regras diferentes; sempre importe pelo caminho completo.
- **`texto_da_pergunta` e as constantes antigas coexistem (spec 050).** `domain/perguntas.py` guarda a pergunta da condição de hoje em `_CONDICAO_DE_HOJE`, igual a `pergunta_pendente.PERGUNTA_CONDICAO`, que o código de produção não usa mais (só testes e a regressão de 2026-12-16): mudar a frase exige mudar os dois lugares. O `_leve` também existe duas vezes (`domain/perguntas.py` sobre o `Registro`; `ferramentas/preco.py` sobre o estado, ainda usado por `usado.py`).
- **`escolheu_condicao` é heurística de fala (spec 050).** Lê só palavras ("seminov*", "usad*", "novo", "lacrad*"), verbos de escolha e palavras de pergunta; "seminovo tem?" no sentido de "quero seminovo, tem?" cai em `False` de propósito. A tabela de falas de `test_repeticao.py` fixa os casos conhecidos.
- **Os emojis das perguntas são fixos (spec 050).** Um por pergunta (`_EMOJI`), sem variação; trocar exige mexer no código.
- **`DONO_VENDEDOR` repete o literal do dono (spec 047).** `domain/pendencia.py` define `DONO_VENDEDOR = "vendedor"`, a mesma string que `leads.dono` guarda (o domínio não importa a camada de aplicação); renomear o dono exige mexer nos dois lugares.
- **O decisor só confere a quantidade de perguntas, não o assunto (spec 052).** `Objetivo.pergunta_modelo` é um modelo: a IA pode escrever outra pergunta e o verificador (`turno/objetivo.py`) só vê se há uma, nenhuma ou duas. Se a IA perguntar outra coisa, quem pega é o eval (rubrica) e o prompt.
- **A divisão por " e " é heurística (spec 052).** `_ABRE_PERGUNTA` é uma lista de palavras e verbos que abrem pergunta; uma abertura fora da lista (ex.: "Rola de ...") não é dividida e escapa da contagem. Acrescentar a palavra na lista e o teste em `test_perguntas_resposta.py`. *Spec 054:* a 2ª metade usa a lista mais curta `_ABRE_SEGUNDA_VERBO` (só verbos de pergunta); "voce" e interrogativa sozinhas na 2ª metade deixam de dividir, então "Como posso ajudar e qual aparelho você procura?" ainda divide (as duas abrem com interrogativa), mas "Posso te ajudar e você quer ver o preço?" já não divide.
- **`pergunta_da_retirada` ficou sem chamador (spec 052).** A pergunta da retirada virou o passo `HORARIO_RETIRADA` (frase fixa "Qual horário fica bom para você retirar?" mais o dia e o funcionamento como detalhe, que a IA usa para adaptar); `domain/retirada.py::pergunta_da_retirada` só tem teste. Mesma coisa para `pergunta_pendente.PERGUNTA_CONDICAO`, que já estava sem uso desde a spec 050.

- **A conversão do texto antigo só aceita o que entende por inteiro (spec 053).** `converter_texto_livre` devolve `None` diante de qualquer dúvida (chave ou valor desconhecido, dia citado duas vezes, hora inválida, dois trechos de feriado) e a migration não toca a linha; o dono vê o texto antigo e refaz a grade. Frases como "9h às 19h (sem fechar para almoço)" ou "só com hora marcada" não convertem. A lista de chaves e valores vive nas regex de `horario_loja.py`; acrescentar um jeito de escrever exige o caso no `test_horario_loja.py`.
- **Dois lugares escrevem o horário em frase (spec 053).** `texto_do_horario` (prompt, FAQ, mensagem de fechamento) separa os trechos por `;`, e `acordo.horarios_legiveis` o transforma em frases separadas por ponto, porque a limpeza de saída da mensagem ao cliente troca `;` por ponto. Mexer no separador de `texto_do_horario` quebra o formato da mensagem de fechamento (testado em `test_mensagem_fechamento.py`).
- **A grade de hoje vale para o passado (spec 053).** `fora_do_horario` aplica a grade atual a respostas de até 366 dias; não há histórico de horários, e feriados e a observação não entram na conta (loja "fechada por feriado" conta como aberta).
- **`fora_do_horario` e `ia_no_horario` são regras diferentes (spec 053).** A primeira usa o expediente da loja (`perfil_loja.horarios`, seção 42); a segunda, o horário em que a IA fala (`horario_ia`, seção 35). Nenhuma lê a outra.
- **A lista de siglas dos dias está repetida (spec 053).** `horario_loja._DIAS` e `retirada._DIAS` são duas tuplas iguais (`seg`..`dom`, índice = `date.weekday()`), e o canônico gravado por uma é lido pela outra (`HorarioFuncionamento.de_mapa`); nada garante isso por tipo, só os testes.
- **A abertura fixa é texto do código, sem versão por tom (spec 056).** `texto_da_abertura` não lê o tom da loja nem o registro do cliente: só o emoji varia (com o perfil de atendimento "poucos" ou "bastante", ver `turno/abertura.py`). A saudação vem da hora local do turno (`relogio_turno.saudacao`); um cliente que escreve às 23h59 e é atendido (por exemplo, na retomada da abertura do horário da IA) na manhã seguinte recebe o "bom dia" da hora do envio. O texto "Meu nome é <atendente>" depende do que a loja cadastrou em `perfil_loja.nome_atendente` e `papel_atendente`; um papel com a loja dentro ("consultora da Conecta Cell") não a repete, mas um papel com outro nome de loja a repete.
- **`estoque.py` e `catalogo.py` se importam em círculo (spec 060).** `catalogo` importa `estoque`; por isso `so_marca` e `mais_novos` importam `inferir_marca` e `ano_lancamento` de dentro da função. Mover o import para o topo do módulo quebra a carga.
- **`so_marca` e `mais_novos` dependem das tabelas do `catalogo` (spec 060).** Marca desconhecida do `inferir_marca` não vira pedido de orçamento, e modelo sem `ano_lancamento` vai para o fim dos 3 mostrados.
- **A ordem em `resolver_modelo` importa (spec 062).** O `so_marca` vem antes do `ModeloAparelho.de(texto)` (iPhone conhecido): a chave "seminovo" começa por "se" e casaria com o iPhone SE. Palavra nova de condição entra em `_NOVO`/`_SEMINOVO`; "vitrine" não é condição.
- **`_uso_antes` vale em qualquer ritmo, não só no consultivo (spec 063).** A regra `_quer_uso` (uso antes do preço, ritmo consultivo) continua existindo e só roda sem candidatos; a nova roda **com** candidato `ORCAMENTO`/`MARCA`. Quem mexer em uma precisa olhar a outra, para o uso não ser perguntado duas vezes (o `uso_perguntado` é a trava das duas).
- **`_uso_antes` lê `origem != "estoque"` (spec 063).** É a string do rastro do candidato, não um tipo: quem renomear a origem do `ORCAMENTO` do "modelo fora do estoque" (`ferramentas/estoque.py`) reabre o bug de perguntar o uso a quem já tinha dito o modelo.
- **`juntar_em_frase` não decide quando usar frase (spec 063).** O corte "duas opções = frase, três ou mais = lista" está em cada ferramenta (`len(cores) == 2`); uma terceira ferramenta que liste opções precisa repetir a regra.
- **O conferidor de valores é exato e só lê dinheiro (spec 065).** `valores_sem_origem` não tem tolerância: R$ 4.200 contra 4199.00 é erro. Texto por extenso ("quatro mil", "4 mil") escrito pela IA não é lido; só o cliente tem o `_EM_MIL`. Um inteiro sem "R$" e sem milhar ou centavos ("sai 4199") também não conta. Mudar a regex `_DINHEIRO` mexe no `turno/valores.py`, no `turno/preco_pedido.py` e no `valores_em_reais` de `repeticao.py` (que tem o parser dele).
- **`e_pergunta_do_cliente` é heurística de começo de frase (spec 066).** "É isso", "tem desconto" e "é" sozinhos contam como pergunta; "show" e "quero o preto" não. O custo do erro é baixo nos dois sentidos (falso positivo libera a pergunta uma vez; falso negativo mantém a cobrança de antes), mas uma palavra de pergunta nova precisa entrar em `_ABRE_PERGUNTA_DO_CLIENTE`.
- **"Ficha parada" também libera a pergunta (spec 066).** `pergunta_livre` vale com `perguntou or ficha_no_inicio == ficha`: um "ok" ou "sim" que não muda nada na ficha, depois de uma pergunta da IA, deixa a pergunta do próximo passo opcional por uma resposta. A ficha do começo do turno é a do estado carregado, antes dos ganchos: se um gancho a mudou (ex.: `repeticao` marcando `sem_preferencia`), já conta como informação nova.
- **`opcao_padrao` não olha o uso na condição nem na cor (spec 066).** Só a capacidade usa `usos`; o "tanto faz" na condição assume o seminovo quando ele é o mais barato, o que baixa o ticket (decisão do dono no PRD 066).
- **`assunto_da_pergunta` é lista de palavras, não entende frase (spec 067).** "Cor" casa com "Qual a cor do seu aparelho atual?" (a troca) e "novo" com "o seu aparelho novo"; mais de um assunto na pergunta: vence o primeiro da ordem natural (capacidade, condição, cor, data, troca, pagamento, uso, nome). Por isso o verificador só age com o preferido livre e deixa passar o assunto `None`. Acrescentar a palavra na lista de `_ORDEM` e o caso em `test_assunto_pergunta.py`. Desde a spec 068 o uso casa só `usar|uso` ("pra que"/"para que" saíram da lista).
- **`preco_dito` olha o estado, não a resposta (spec 067).** Vale `preco_mostrado` (gravado pelo `consultar_preco` quando o valor exato vai ao cliente) ou `proposta_apresentada`; um preço citado só pela IA fora dessas ferramentas não libera troca e pagamento como alternativas.
- **Expressão neutra nova entra em `_NEUTRAS` (spec 068).** A lista é curta de propósito ("dia a dia", "de novo", "bom dia") e cresce por caso real; "hoje em dia" e "no mesmo dia" ainda casam data. Com a pergunta de dois assuntos o verificador passa se um é permitido: "qual capacidade e já tem aparelho pra troca?" antes do preço não é reescrita (decisão do dono; a regra de uma pergunta só pega a maioria dos casos com dois pontos de interrogação). `assunto_da_pergunta` continua existindo, mas o verificador e o eval usam `assuntos_da_pergunta`.
- **A leitura da escolha é lista de palavras (spec 069).** `e_pergunta` e `ler_escolha` não entendem frase: "esse" com dois oferecidos, apelidos e "o de 256" não escolhem (`NaoEscolheu`), e uma palavra como "tem" ou "melhor" numa fala sem aceite a faz pergunta mesmo quando ela é escolha ("o 16e tem que ser branco"). O custo é uma pergunta a mais da IA, de propósito.
- **O número solto só vale como capacidade se for comum (spec 069).** `capacidades_citadas` aceita "256" sem unidade (64, 128, 256, 512, 1024), mas não "300"; um "128" dito por outro motivo também conta como capacidade (`capacidades_citadas("128")` devolve `{128}`). O modelo "16"/"15"/"12" é recusado quando vem seguido de "dias", "vezes", "x", "reais", "gb", "%" ou precedido de "dia"/"R$".
- **"Parecido" só olha o começo do nome (spec 069).** `_bases_do_modelo` compara a chave sem espaços ("16" é começo de "16e" e de "16pro"); iPhone SE fica de fora. Um modelo que não é começo de nenhum oferecido e não foi oferecido (ex.: o cliente cita o 14 quando foram oferecidos o 16e e o 15) não é `Parecido` nem `Escolheu`: cai em `NaoEscolheu` e a prova segue pela citação na fala.
- **`escolha.py` importa `valores` dentro de `cita_cor` (spec 069).** O comentário do código diz "evita puxar o aparelho para o topo do módulo"; não conferi se mover o import para o topo quebra a carga (`escolha.py` já importa `aparelho` no topo), então trate como cuidado, não como regra comprovada.
- **`partes_citadas` é lista de palavras (spec 071).** Mesma natureza de `evidencia.py`: falso negativo só faz a IA perguntar de novo uma parte do usado; falso positivo ("original" em outro contexto vale como peça, "%" solto como bateria) deixa gravar uma parte que o cliente não descreveu. `afirma_sem_avarias` aceita "perfeito" mesmo dito de outra coisa ("o celular novo é perfeito"); a aplicação só o usa para tela, traseira e carcaça sem danos.
- **`quer_ver_na_loja` é por regras (spec 073).** "Dar uma olhada" sem ida nem "pessoalmente" não conta ("queria dar uma olhada nele" sozinho fica de fora), e uma frase de visita fora das regras também não; o contrário (um falso positivo) é limitado pelo desligamento do pedido depois de dois turnos que mudam de assunto sem pergunta (ver [agente.md](agente.md)).
- **`visita_em_aberto` compara só a data (spec 073).** No dia marcado, depois da hora, a visita ainda conta como marcada.
- **A prova do fato é substring, sem limite de palavra (spec 075).** `trecho_na_fala` aceita "gosto de celular grande" dentro de "não gosto de celular grande" (o sentido se inverte) e "ana" dentro de "banana".
- **O filtro de assunto sensível é lista de palavras e erra para os dois lados (spec 075).** Pode deixar passar uma doença ou um aperto financeiro com palavras fora da lista ("meu marido perdeu o emprego", "tem asma" e "acamada" entraram na integração); são barrados "app de saúde", "preciso abrir documentos pesados" e "meu voto é no azul". Termo novo entra com teste em `test_memoria.py`.
- **`uso` entra no bloco "Sobre o cliente" sem o filtro sensível (spec 075).** É texto livre da IA gravado pelas ferramentas de interesse; vai ao estado, ao aviso ao vendedor e ao follow-up como está.
- **Correção de `motivo` e `preferencia` não apaga o antigo (spec 075).** O PRD diz que o fato corrigido do mesmo tipo é trocado; o código (como a tech-spec) só substitui em `para_quem` e `ocasiao`, e acumula até 3 nos outros dois. Fato repetido também não volta a ser o mais novo.
- **`MAX_FATOS` nunca corta hoje (spec 075).** A soma de `POR_TIPO` é 8, igual a `MAX_FATOS`.
- **`ler_escolha` sozinha não olha a pergunta (spec 069 e 076).** Com um oferecido, ela devolve `Escolheu` para qualquer fala afirmativa. Quem barra o "sim" a outro assunto ("Tem aparelho para dar na troca?") é `aceite_da_pergunta.sim_a_outro_assunto`, chamada em `prova_escolha.escolha_do_turno`; pergunta sem assunto reconhecido ainda escolhe.
- **O vocabulário único não engole as listas antigas (spec 076).** "pode fechar", "tudo certo" e "isso aí" confirmam a ficha (`parece_aceite`) mas não são `afirmacao_curta`, então não provam valor em `valores_aceitos`; "pode fechar" e "tudo certo" também não contam como resposta em `respondeu`. Forma nova de "sim" entra em `_VOCABULARIO` (`aceite.py`), não na regex de uma regra, com o caso em `test_aceite.py`.
- **Elogio "responde" a pergunta sem gravar nada (spec 076).** "top" à pergunta da troca conta como respondida (`respondeu`), então não há nota de "não respondeu", mas `afirma_troca` é falso e a ficha fica sem a troca. O decisor volta a perguntar porque a pendência continua.
- **`valores_aceitos` só conhece algumas formas de oferecer (spec 076).** Pergunta nova entra em `_SERVE`, `_QUER` ou `_TUDO_BEM`; palavra nova da oferta, em `_DE_OFERTA`. "Fechamos assim?" e "Quer que eu separe?" não provam nada, e uma pergunta com "hoje", "preço" ou "valor" é descartada mesmo quando é sobre a capacidade. Errar para o lado de perguntar de novo é de propósito.
- **`aceite_da_oferta.py` importa nomes privados de `negociacao_fala.py` (spec 077).** `_NEGADORES` e `_negada`: mudar um deles muda também a leitura da forma perguntada e do "quero fechar".
- **A docstring de `decidir` sobrou da versão anterior (spec 077).** A regra 7 termina com "Proposta apresentada sem sinal de oferta continua `FICHA_CORRETA`", mas `_ficha_completa` não lê mais a proposta apresentada: sem ficha mostrada nem oferta no ar o passo é `NENHUM` com `PROPOSTA`.
- **Ler a recusa é ler texto livre (spec 078).** `recusou_a_capacidade` é uma pilha de regex: forma nova de dizer "não" que não esteja em `_NEGACAO_CURTA` ou `_REJEITA` vira "não recusou" e a pergunta se repete. Frase nova entra com o caso em `test_aceite_da_pergunta.py`.
- **`aceitou_a_capacidade` não lê "pode ser?" (spec 078).** Só a forma "serve / atende / te agrada / funciona" (e "aceita outra?" depois da recusa); o resto depende de `valores_aceitos` reconhecer a oferta.

## Specs relacionadas

- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): seção "Ajustes do teste manual (2026-12-01)": `recomendar` com `acima`/`abaixo`, `ACIMA_DO_ORCAMENTO_MAX_PCT`, `teto_da_busca` e `vocativo` (#111).
- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): seção "Só grava o que o cliente disse": `domain/evidencia.py` (#111).
- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): item "6ª rodada real": `domain/elogio.py` e a linha de registro informal/gíria com exemplos (#111).
- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md): `domain/onboarding.py`, regras do onboarding e da liberação do agente (#144) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md): `domain/perfil_atendimento.py` e a aba opcional em `domain/onboarding.py` (#178, #179, #184; o `exportacao_whatsapp.py` da época saiu no M19) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [007-rapport-perfil-formulario](../specs/007-rapport-perfil-formulario/prd.md): `domain/estilo.py`, `domain/palavroes.py`, campos novos, rapport e decisão do teste em `domain/perfil_atendimento.py` (#194, #195, #200) ([tech-spec](../specs/007-rapport-perfil-formulario/tech-spec.md)).
- [008-uma-pergunta-preco-elogio](../specs/008-uma-pergunta-preco-elogio/prd.md): `domain/abertura.py`, `pergunta_da_retirada` em `domain/retirada.py` e o elogio a atributo em `domain/elogio.py` (#206, #207) ([tech-spec](../specs/008-uma-pergunta-preco-elogio/tech-spec.md)).
- [009-nao-perder-lead](../specs/009-nao-perder-lead/prd.md): `domain/retorno_ia.py`, `domain/transferencia.py`, `AnotarBrinde` em `domain/desconto.py` e `retorno_ia_minutos` em `domain/followup.py` (#218, #219) ([tech-spec](../specs/009-nao-perder-lead/tech-spec.md)).
- [010-preco-sem-trava](../specs/010-preco-sem-trava/prd.md): `maior_taxa`, `parcela_ate` e bandeira opcional em `domain/pagamento.py`, `CondicaoParcial` e `estimar_troca` em `domain/troca.py`, `domain/repeticao.py` e a bandeira fora das pendências de `domain/ficha.py` (#235, #236) ([tech-spec](../specs/010-preco-sem-trava/tech-spec.md)).
- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md): `domain/catalogo.py` (cor curta da paleta, níveis corrigidos, `ano_lancamento`, `equivalentes` por nível), `domain/recomendacao.py` (passo acima só por degrau real), `domain/pagamento.py` (`RegraDebito`, `entrada_do_misto`) e `domain/intencoes.py` (nota fiscal, juros, débito, moeda, misto, garantia por tipo) (#248, #249, #250, #253) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md): `domain/qualidade/` (modelos, checagens das 4 métricas, agregação) e `domain/anonimizar.py` (#273) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md): `domain/acesso.py` (`Escrita`, `decidir_acesso_loja`; seção 25) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md): `quebrar_mensagem` (`domain/mensagem_partes.py`), `frases_repetidas`/`sem_frases`, `avaliacao_fechada` e `maximo_sem_avarias`, `RegrasPreco.sem_juros_ate`, `escolher_foto(exigir_cor)` e as intenções `VALOR_TROCA`/`FOTO` (#297, #298; seções 1, 2, 13, 22 e 26) ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [016-pergunta-sempre](../specs/016-pergunta-sempre/prd.md): `domain/pergunta_pendente.py` (frases prontas das pendências, `proxima_pendencia`, `e_despedida`; seção 27) (#308) ([tech-spec](../specs/016-pergunta-sempre/tech-spec.md)).
- [017-fala-natural](../specs/017-fala-natural/prd.md): `domain/cores.py` (cores pedidas, recusadas e em português; seção 28), `canonico_exato` e `familia_da_canonica` em `domain/catalogo.py` e a remoção de `domain/elogio.py` (#318, #319) ([tech-spec](../specs/017-fala-natural/tech-spec.md)).
- [019-onboarding-capitulos](../specs/019-onboarding-capitulos/prd.md): `ExemploPreco` e `exemplo_preco` em `domain/pagamento.py` (o "Como o cliente vai ver" das regras de preço; #353) ([tech-spec](../specs/019-onboarding-capitulos/tech-spec.md)).
- [023-preco-cor-condicao](../specs/023-preco-cor-condicao/prd.md): `decidir_preco` e a trava do preço (`domain/preco_aparelho.py`), `lista_de_cores`, `formatar_lista_cores` e `cor_mais_barata` (`domain/cores.py`), `domain/desinteresse.py`, `CampoPreferencia.DATA_COMPRA` e `podem_ser_perguntados_de_novo` (seção 29) (#388, #389) ([tech-spec](../specs/023-preco-cor-condicao/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md): `teto_pct`, `teto_para` e `decidir_concorrente` em `domain/desconto.py`, `domain/negociacao_fala.py`, `domain/negacao_estoque.py`, `limitar_troca` em `domain/troca.py`, equivalente de lançamento mais próximo em `domain/catalogo.py` e marca e `pede_barato` em `domain/recomendacao.py`; seção 30 (#403, #404, #405) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [028-negociacao-troca-nome](../specs/028-negociacao-troca-nome/prd.md): `domain/nome_cliente.py`, `pede_desconto`, `valor_citado`, `faz_contraproposta`, `pergunta_valor_troca` e `TabelaTroca.mostrar_valor_troca` (seção 31) (#442 a #446) ([tech-spec](../specs/028-negociacao-troca-nome/tech-spec.md)).
- [029-conversa-certa](../specs/029-conversa-certa/prd.md): `domain/relogio_turno.py`, `domain/garantia.py`, `valor_negociado`, teto do preço desejado em `limitar_troca`, `MarcaAmbigua` e `aparelhos_do_cliente`, `PrecoExato.perguntar_cor`, motivo `consulta_falhou` e a garantia como pendência do onboarding (seção 32) (SCRUM-135, 136, 139, 140, 141, 150, 151) ([tech-spec](../specs/029-conversa-certa/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md): `domain/resiliencia.py` (regra única de falha), `domain/midia.py` (mídia que a IA não abre), motivos `midia_nao_suportada` e `turno_falhou` em `domain/metricas.py` (seção 33) ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [032-retorno-ia-opcoes](../specs/032-retorno-ia-opcoes/prd.md): `domain/retorno_ia.py` (`decidir_retorno`, `MotivoRetorno`, `loja_aberta`, `ESPERA_MAXIMA`; `deve_retornar` removida) e as opções do retorno em `ConfigFollowup` (SCRUM-186) ([tech-spec](../specs/032-retorno-ia-opcoes/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md): `domain/apontamentos.py` (situações, limites, validações e a transição de decisão; seção 34) ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md): `domain/horario_ia.py` (`HorarioIa`, `ia_no_horario`, `inicio_do_fechamento`, `SituacaoIa`, eventos e `RETOMADA_MAXIMA`) ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md): `domain/eval_curadoria.py` (concordância do juiz, situação por hash, `golden_pronto`, limite de rodadas; seção 36) ([tech-spec](../specs/036-curadoria-eval/tech-spec.md)).
- [037-conversa-direta](../specs/037-conversa-direta/prd.md): `opcao_mais_cara`, `frase_assumida`, `decidir_preco` sem `DoisPrecos` e com a condição, `CampoPreferencia.CONDICAO`, `AssuntoPergunta.CONDICAO`, `pendencias` com a data antes da troca, `PERGUNTA_CONDICAO`, `domain/perguntas_resposta.py` e o fim de `ultimas_unidades` (seção 37) ([tech-spec](../specs/037-conversa-direta/tech-spec.md)).
- [038-taxas-erp](../specs/038-taxas-erp/prd.md): `domain/taxas_erp.py` (`montar_taxas_erp`) e os campos de estado das taxas em `ConexaoErp` ([tech-spec](../specs/038-taxas-erp/tech-spec.md)).
- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md): `domain/cadastro_erp*.py` (tradução pelas regras da loja, `aplicar_decisao`, validação da sugestão e alertas) e `ACESSORIOS`/`CORES_RE` públicos em `parser_sku` ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md): `domain/equipe.py` (`pode_ver_lead`, `pode_remover_gerente`) e `Papel`/`Area` em `domain/acesso.py` (seção 25) ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [050-voz-e-bateria](../specs/050-voz-e-bateria/prd.md): `domain/perguntas.py` (`texto_da_pergunta`), `escolheu_condicao`, `baterias_por_cor` e `decidir_preco(perguntar_uso=)` com `FaltaDado("uso")` (seção 39) ([tech-spec](../specs/050-voz-e-bateria/tech-spec.md)).
- [047-conversas-atendente](../specs/047-conversas-atendente/prd.md): `domain/pendencia.py` (`Pendencia`, `pendencia_de`, `precisa_de_voce`; seção 40) ([tech-spec](../specs/047-conversas-atendente/tech-spec.md)).
- [052-proximo-passo-unico](../specs/052-proximo-passo-unico/prd.md): `domain/proximo_passo.py` (o decisor `decidir`, `Candidato`, `Objetivo`, `texto_do_objetivo`; seção 41), `perguntas_da_resposta` com as perguntas emendadas por "e", a remoção de `proxima_pergunta`, `proxima_pendencia` e `repeticao.padrao` ([tech-spec](../specs/052-proximo-passo-unico/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md): `domain/horario_loja.py` (`GradeLoja`, `converter_texto_livre`, `texto_do_horario`, `faixa_legivel`), `domain/fora_do_horario.py` (`resumir_fora_do_horario`; seção 42) e o horário do FAQ em frase legível em `domain/intencoes.py` ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [054-codigo-nao-reescreve](../specs/054-codigo-nao-reescreve/prd.md): `perguntas_resposta.inserir_antes_da_pergunta` e a contagem de perguntas emendadas mais estreita (`_e_segunda_pergunta`) (tarefas EQ-397 e EQ-409) ([tech-spec](../specs/054-codigo-nao-reescreve/tech-spec.md)).
- [056-abertura-e-voz-de-vendedora](../specs/056-abertura-e-voz-de-vendedora/prd.md): `texto_da_abertura` e `EMOJI_DE_CUMPRIMENTO` (`domain/abertura.py`; `separar_abertura` removida), `valores_em_reais` público e `frases_repetidas(..., ditos)` (`domain/repeticao.py`), checagem `linguagem_de_sistema` (`domain/qualidade/checagens.py`) e o decisor sem os modos da primeira resposta (`domain/proximo_passo.py`) ([tech-spec](../specs/056-abertura-e-voz-de-vendedora/tech-spec.md))
- [059-momento-do-preco-e-opcao-unica](../specs/059-momento-do-preco-e-opcao-unica/prd.md): `APartirDe`, `menor_preco`, `libera_no_segundo_pedido`, `decidir_preco(segundo_pedido=)`, `Passo.ACEITA_OPCAO_UNICA`, checagem `valor_liberado_nao_dito` e `preco_demorou` a partir do 2º pedido (seção 43) ([tech-spec](../specs/059-momento-do-preco-e-opcao-unica/tech-spec.md)).
- [060-lista-de-modelos-limitada](../specs/060-lista-de-modelos-limitada/prd.md): `so_marca`, `mais_novos`, `MAX_MODELOS_OFERECIDOS`, `resolver_modelo` com a marca e `ja_resolvido` do `ORCAMENTO` (seção 44) ([tech-spec](../specs/060-lista-de-modelos-limitada/tech-spec.md)).
- [061-taxas-do-erp-e-sem-reuniao](../specs/061-taxas-do-erp-e-sem-reuniao/prd.md): `domain/onboarding.py` sem `ABAS_ADIAVEIS`, sem `FatosOnboarding.adiadas` e sem `EstadoAba.adiada`/`adiavel` (`completa` = só os dados).
- [062-so-a-marca-sem-erro](../specs/062-so-a-marca-sem-erro/prd.md): `condicao_citada`, `so_marca` com condição e plural, Redmi/Poco como linhas e `resolver_modelo` com a marca antes do iPhone conhecido (seção 44) ([tech-spec](../specs/062-so-a-marca-sem-erro/tech-spec.md)).
- [063-conversas-modelo](../specs/063-conversas-modelo/prd.md): `juntar_em_frase` (`domain/cores.py`) e a regra `_uso_antes` do `decidir` (`domain/proximo_passo.py`; seção 45) ([tech-spec](../specs/063-conversas-modelo/tech-spec.md)).
- [065-numeros-em-vez-de-frases](../specs/065-numeros-em-vez-de-frases/prd.md): `domain/valores_conferidos.py` (conferidor de valores; seção 46) e `_valor_liberado` da Qualidade pelo `preco_pix` (tarefa EQ-480) ([tech-spec](../specs/065-numeros-em-vez-de-frases/tech-spec.md)).
- [066-objetivo-como-intencao](../specs/066-objetivo-como-intencao/prd.md): `e_pergunta_do_cliente`, `SituacaoTurno.pergunta_livre`, `Objetivo.pergunta_opcional`, `PERGUNTA_OPCIONAL`, `opcao_padrao` e `capacidade_pelo_uso` no lugar de `opcao_mais_cara`, `decidir_preco(usos=)` (seção 47) ([tech-spec](../specs/066-objetivo-como-intencao/tech-spec.md)).
- [067-passos-permitidos](../specs/067-passos-permitidos/prd.md): `PASSOS_LIVRES`, `Alternativa`, `Objetivo.alternativas`, `SituacaoTurno.preco_dito`, `alternativas_do_turno` e `domain/assunto_pergunta.py` (`assunto_da_pergunta`; seção 48) (tarefa EQ-482, subtarefa EQ-521) ([tech-spec](../specs/067-passos-permitidos/tech-spec.md)).
- [068-assunto-da-pergunta](../specs/068-assunto-da-pergunta/prd.md): `assuntos_da_pergunta` e as expressões neutras em `domain/assunto_pergunta.py` (seção 48) (tarefa EQ-525) ([tech-spec](../specs/068-assunto-da-pergunta/tech-spec.md)).
- [069-escolha-do-cliente](../specs/069-escolha-do-cliente/prd.md): `domain/escolha.py` (`ler_escolha`, `cita_modelo`, `e_pergunta`, `Oferecido`) e a exceção das opções em `ignoradas` (`domain/repeticao.py`; seção 49) (tarefa EQ-520, subtarefa EQ-528 e EQ-529) ([tech-spec](../specs/069-escolha-do-cliente/tech-spec.md)).
- [071-correcoes-conversa-iphone17](../specs/071-correcoes-conversa-iphone17/prd.md): `ParteUsado`, `partes_citadas` e `afirma_sem_avarias` em `domain/evidencia.py` (seção 15) (tarefa EQ-544, subtarefa EQ-546) ([tech-spec](../specs/071-correcoes-conversa-iphone17/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md): `domain/visita.py`, `quer_ver_na_loja`, `Passo.HORARIO_VISITA` e os equivalentes da mesma marca primeiro (seções 23 e 50) (tarefa EQ-559, subtarefa EQ-560) ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
- [075-memoria-da-pessoa](../specs/075-memoria-da-pessoa/prd.md): `domain/memoria.py` (seção 51) (tarefa EQ-484, subtarefa EQ-575) ([tech-spec](../specs/075-memoria-da-pessoa/tech-spec.md)).
- [076-aceite-do-cliente](../specs/076-aceite-do-cliente/prd.md): `domain/aceite.py` (vocabulário único de "sim"), `domain/aceite_da_pergunta.py` (`valores_aceitos`; seção 52) e a pergunta sem motivo em cor, capacidade e condição (`domain/proximo_passo.py`) (tarefa EQ-599, subtarefas EQ-600 a EQ-602) ([tech-spec](../specs/076-aceite-do-cliente/tech-spec.md)).
- [077-oferta-antes-da-ficha](../specs/077-oferta-antes-da-ficha/prd.md): `domain/aceite_da_oferta.py` (`forma_perguntada`, `quer_fechar`), a oferta no decisor e a pergunta "Vamos prosseguir com essa oferta?" (`domain/proximo_passo.py`; seção 53) (tarefa EQ-608, subtarefa EQ-609) ([tech-spec](../specs/077-oferta-antes-da-ficha/tech-spec.md)).
- [078-capacidade-unica](../specs/078-capacidade-unica/prd.md): `CapacidadePerguntada`, `aceitou_a_capacidade`, `recusou_a_capacidade`, `parecidos_com_capacidade` e o passo `CAPACIDADE` com a capacidade guardada (seções 23 e 54) (tarefa EQ-607, subtarefa EQ-617) ([tech-spec](../specs/078-capacidade-unica/tech-spec.md)).
- [080-fora-de-celular](../specs/080-fora-de-celular/prd.md): `FORA_DE_CELULAR`, `TipoForaDeCelular`, `destino_fora_de_celular` e os auxiliares do trecho em `domain/transferencia.py` (seção 21) (tarefa EQ-627) ([tech-spec](../specs/080-fora-de-celular/tech-spec.md)).
