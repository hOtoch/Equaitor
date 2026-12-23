# Agente de atendimento (IA, ferramentas, LLM e eval)

> Código: `backend/app/application/agente/` (incluindo `templates/`), `backend/app/application/llm.py`, `backend/app/adapters/outbound/llm/`, `backend/app/infra/llm.py`, `backend/evals/`, `backend/scripts/conversar.py`, `backend/scripts/custos.py`

## Visão geral (para quem não é técnico)

O agente é o "vendedor virtual" que conversa com o cliente pelo WhatsApp, Instagram ou chat do site. Ele cumprimenta, descobre qual aparelho o cliente quer, olha o estoque, pergunta sobre o aparelho usado que o cliente daria na troca, pergunta quando e como ele quer pagar e, quando tem tudo, mostra uma **ficha de confirmação** com o valor final. Se o cliente disser "sim", o agente fecha o acordo (passa endereço, horários e chave Pix) e **avisa** um vendedor humano, que conclui na loja; a conversa continua com a IA, que segue tirando as dúvidas do cliente (endereço, horário). A IA só passa a conversa a uma pessoa em poucos casos (o cliente pediu, reclamou de uma compra já feita, o usado só se avalia na loja ou o desconto passou do teto); brinde, acessório, marca que a loja não tem e palavrão ela responde sozinha.

A regra de ouro do projeto é: **o código decide, o modelo de linguagem (LLM) só conversa.** Uma boa analogia é uma recepcionista muito simpática que **não tem calculadora, nem chave do cofre, nem caneta para assinar nada**. Ela escuta o cliente e fala de forma natural, mas para qualquer coisa que importe ela precisa pedir a um sistema de regras (as "ferramentas"):

- *"Qual o preço?"* Ela não sabe. Pede a `calcular_proposta`, que só devolve números se a ficha estiver completa. Antes disso devolve "faltam estas informações".
- *"Dá desconto?"* Ela não pode prometer. Pede a `liberar_desconto`, que libera degraus (por exemplo R$ 50, depois R$ 100) até um teto e, passando disso, manda a negociação para o vendedor (brinde ela só anota para o vendedor ver na hora de fechar).
- *"Vocês têm iPad? E capinha?"* (spec 080) Ela não responde preço nem estoque do que não é celular: chama um atendente. Sem compra de celular em andamento, a conversa vai para ele; no meio de uma venda, ele só é avisado e ela continua.
- *"Pode fechar?"* Ela só consegue fechar se o código confirmar que o cliente viu a ficha, respondeu "sim" numa mensagem **seguinte** e nada mudou desde então.
- *Em que etapa do funil o cliente está?* Quem decide é o código, a partir dos fatos da ficha; o modelo nunca move o card no kanban.

Mesmo as mensagens mais importantes (a ficha de confirmação e a mensagem de fechamento) são **escritas pelo código**, não pelo modelo: o modelo recebe um aviso "o sistema já enviou o texto, não reescreva".

Em volta disso há uma segunda parte do módulo: o **eval**, um conjunto de conversas de teste (cenários) com um "cliente de mentira" que confere se o agente respeita as regras (não falou preço antes da hora, não passou do teto de desconto, fez uma pergunta por vez etc.). Há também um script para conversar com o agente pelo terminal e outro que calcula quanto custa cada conversa.

## Responsabilidades

| O módulo faz | O módulo NÃO faz |
|---|---|
| Junta as mensagens novas do cliente num único "turno" e roda o loop modelo, ferramentas, modelo até haver texto final | Calcular preço, troca, parcela ou desconto (regras em `app/domain/`, ver [dominio.md](dominio.md)) |
| Mantém o estado do atendimento (ficha, desconto, marcos) e o grava a cada mudança | Receber webhooks nem enviar por baixo dos panos ao WhatsApp (ver [canais.md](canais.md)); só chama `CanalPort.enviar` |
| Monta o prompt (instruções fixas, dados da loja, estado do turno) | Decidir quando a conversa sai da IA para o vendedor depois do aviso (ver [atendimento-handoff.md](atendimento-handoff.md)); aqui só se *pede* o handoff |
| Expõe 22 ferramentas ao modelo e valida tudo o que ele manda | Persistir tabelas (as portas `Repositorio*` são implementadas em `adapters/outbound/db/`, ver [nucleo-backend.md](nucleo-backend.md)) |
| Recalcula a etapa do kanban a cada ferramenta | Configuração da loja (preço, taxas, troca, pagamento): só **lê**, a cada turno (ver [config-loja.md](config-loja.md)) |
| Fala com 2 provedores de LLM (Anthropic, OpenAI) por uma porta única, com retry, modelo reserva e telemetria de tokens | Transcrever áudio ou gerar voz (módulos `audio_entrada` e `audio_saida`; aqui só são chamados) |
| Eval com cenários e checagens, script de conversa e script de custos | Chamar API paga nos testes (usam `FakeLLM`; CLAUDE.md §1.6) |

## Arquivos (tabela: arquivo → papel)

### `backend/app/application/agente/`

| Arquivo | Papel |
|---|---|
| `processar_conversa.py` | Caso de uso `ProcessarConversa` e a classe interna `_Turno`: o ciclo da rodada, loop de ferramentas, descarte de resposta velha, audio, falha do LLM, envio e telemetria `llm_uso`; no M27 envia a resposta em até 3 partes (`_enviar_texto`, `_pausar_digitando`, `_resumo_do_pedido`); no M29 pede a **reescrita** à IA antes dos ganchos de saída (`_pedir_reescrita`, `_entregar`, `_limpar`; ver "Fala natural (M29, spec 017)") |
| `ferramentas.py` | `CatalogoFerramentas`: as 22 `DefinicaoFerramenta` (esquemas JSON; hoje o código vive no pacote `ferramentas/`, ver a pegadinha sobre a defasagem desta página), os handlers, a leitura defensiva da entrada, a invalidação de acordo/confirmação velhos e o tratamento de erros |
| `estado.py` | `EstadoAtendimento` (dataclass imutável), `tom_da_resposta` (tom efetivo do turno, com queda para `registro_cliente` em estado antigo), `fatos_do_lead` (estado para kanban), `aparelho_desejado`, `descrever_troca`; no M29, `cores_recusadas` e `bateria_avisada`; no M34, `vezes_cor_pedida`, `cor_pedida_para`, `preco_mostrado` e `oferta_cor_barata_feita`; spec 050: `estilo_da_resposta` (o trio fonte, tom e emoji do turno para as ferramentas); spec 065: `valores_do_cliente`; spec 069: `oferecidos`; spec 070: `dia_marcado`; spec 073: `ultimo_mostrado`; spec 075: `fatos_cliente` e `fatos_do_estado`; spec 078: `capacidade_perguntada`, `pergunta_do_modelo` e `quer_a_que_nao_ha` |
| `prompt.py` | `montar_sistema` (prefixo estável + bloco da loja, mais o bloco "Voz da loja" quando há perfil de atendimento: `bloco_voz`, que informa o tom e o emoji da loja e manda seguir a linha de estilo do turno), `mensagem_estado` (mensagem de sistema montada **uma vez por turno**, posta logo depois da fala do cliente e **não gravada** na transcrição desde a spec 070; na spec 029 leva a hora, a situação da loja e a saudação), `linha_do_dia` (spec 070: "Mensagens de 19/12 (sexta-feira)", a única coisa de data que fica gravada), rótulos e perguntas por pendência |
| `templates/sistema_base.md` | Prefixo estável do prompt (papel, metodologia em 6 etapas, regras invioláveis, estilo). Igual para todas as lojas |
| `templates/__init__.py` | Só torna a pasta um pacote para `importlib.resources` |
| `proposta.py` | `montar_proposta`: **único** lugar em que valores saem do domínio para o LLM |
| `acordo.py` | `montar_acordo`, `ficha_confirmacao`, `mensagem_fechamento`, `conteudo_para_ia`, `horarios_legiveis` (desde a spec 053 delega a `domain/horario_loja.texto_do_horario`), `MOTIVO_ACORDO_FECHADO` Spec 077: `texto_da_oferta` (o usado na troca e o valor final na forma escolhida, sem ficha e sem pergunta) e nenhum texto diz o tamanho do desconto (`_desconto_do_acordo` e o parâmetro `desconto_conseguido` saíram) |
| `aceite.py` | `parece_aceite`: heurística pura (regex) que diz se a fala do cliente é um "sim" à ficha ou à oferta única; spec 076: a fala inteira afirmativa (`domain/aceite.py::afirmacao_curta`) já basta; spec 077: `aceita_oferta(fala, forma)` (o cliente aceitou a oferta do valor naquela forma) |
| `conversao.py` | Converte a `Ficha` (dados parciais) em `EntradasDeCalculo` completas para o domínio; `FichaIncompleta` |
| `imagem.py` | Leitura de imagem: `LeituraImagem`, `decidir_leitura` (limiar 0,8), `carregar_bloco_imagem`, `anexar_imagens` |
| `pergunta_pagamento.py` | Texto da pergunta "como prefere pagar?" só com as formas que a loja aceita (voz do LLM e voz do cliente); `rotulos_ao_cliente(formas)` (M28) devolve os rótulos ("Pix", "cartão de crédito") que alimentam `ContextoTurno.formas_aceitas` |
| `texto_resposta.py` | `sem_repeticao` (a `uma_pergunta`, que cortava a 2ª pergunta por frase, **saiu na spec 052**: a pergunta nunca mais é cortada; ver "Próximo passo único"): limpeza determinística do texto do modelo antes de enviar; `validar_saida` (última barreira, com as correções `falha_tecnica`, `termo_proibido`, `chave_pix`, `lacuna` (spec 063: frase com `[...]` apagada), `sem_ponto_e_virgula`, e, só com o perfil "emojis: nenhum", `sem_emoji`; `sem_emoji(texto)` tira os emojis sem deixar espaço sobrando); `e_mensagem_pronta` (M29: o texto traz o `mensagem_ao_cliente` de uma ferramenta; veio de `turno/aprovacao.py`); no M29 a frase ruim é **apagada** em vez de trocada pela frase fixa (`_apagar_frases`; a fixa só entra se o texto ficar vazio) e a lista de opções deixou de ser colada; `FRASE_FALHA` e `tem_falha_tecnica` (M21: barra "a consulta apresentou um erro", "o sistema caiu", ver "Nenhum termo técnico ao cliente"); na spec 029, `tem_promessa` e a correção `promessa` (barra "já te confirmo", "vou verificar e te retorno"), e `FRASE_FALHA` passou a "O vendedor confirma isso pra você." (ver "Conversa certa (M39, spec 029)"); **spec 065:** a constante `FRASE_RESERVA` (chave `frase_reserva` do resultado da ferramenta, que o laço tira do JSON enviado à IA); spec 077: `sem_tamanho_do_desconto` tira as chaves do desconto da cópia do resultado que vai à IA |
| `turno/retorno.py` | Retorno da IA (M21, #222; spec 054): `antes` (gancho de entrada) dá a `frase_retorno` como **fato** na nota do turno e `falta` (verificador) confere se a resposta a cumpriu; não há mais gancho de saída que cole a frase (era o `retorno.processar`); ver "Retorno da IA" e "O código não reescreve a resposta da IA (spec 054)" |
| `turno/objetivo.py` | Spec 052 (substitui o gancho `turno/pergunta_final.py`, do M28, **removido**): `montar_situacao` (a `SituacaoTurno` do decisor), `candidato_da_ferramenta`, `pendencias_a_pular`, `origem_do_objetivo` e o verificador `falta` (sem pergunta onde o objetivo cobra, ou com pergunta onde ele proíbe: a IA reescreve uma vez; o código não cola nem corta; spec 066: com `pergunta_opcional` não cobra) e `_pergunta_livre` (calcula `SituacaoTurno.pergunta_livre`). É o 5º verificador; ver "Próximo passo único: uma pergunta por turno (spec 052)" |
| `turno/uma_pergunta.py` | Verificador `falta` (spec 037): com duas perguntas ou mais no texto da IA (`domain/perguntas_resposta.py::mais_de_uma_pergunta`; desde a spec 052 conta também as emendadas por "e") manda reescrever deixando só a do objetivo do turno; não age em mensagem pronta de ferramenta nem onde o objetivo proíbe pergunta. É o 6º e último verificador (depois de `objetivo.falta`); ver "Conversa direta (spec 037)" |
| `turno/falha_consulta.py` | Gancho de saída `falha_consulta` (M39, spec 029): a ferramenta falhou duas vezes, então marca o handoff com o motivo `consulta_falhou` e garante a frase do vendedor no texto; é o **1º** gancho `depois`; ver "Conversa certa (M39, spec 029)" |
| `turno/abertura.py` | **Spec 056:** gancho de entrada `abertura` (o **último** dos 16 `antes`): só age na primeira resposta de verdade: nenhuma saída na conversa (`RepositorioProcessamento.conversa_ja_respondida`, levado ao gancho em `ContextoTurno.conversa_ja_respondida`), sem `ultima_resposta_ia`, sem retorno da IA (`ia_retornou`, `devolvida_a_ia`, `frase_retorno`) e escreve a abertura fixa com `domain/abertura.texto_da_abertura`; sem nome do cliente é a `resposta_direta` (sem LLM), com nome é a `mensagem_antes` (enviada antes da resposta do LLM); evento `abertura_enviada`; sem nome, guarda o pedido da 1ª mensagem em `pedido_antes_do_nome`, que no turno seguinte vira nota e detalhe do objetivo `MODELO` (`ja_escreveu`, `SituacaoTurno.pedido_pendente`) e é limpo na entrega; ver "Abertura fixa, voz de vendedora e valor repetido na conversa toda (spec 056)" |
| `turno/midia_nao_suportada.py` | Gancho de entrada `midia_nao_suportada` (M41, spec 031): se qualquer entrada do cliente no turno é o marcador de vídeo, localização ou contato (`domain/midia.py`), transfere sem LLM (`forcar_handoff` com o motivo `midia_nao_suportada` e `resposta_direta` com `MSG_MIDIA_NAO_SUPORTADA`); é o **1º** gancho `antes`; ver "Mídia que a IA não abre e turno que falha (M41)" |
| `ferramentas/visita.py` | **Spec 073:** ferramenta `marcar_visita` (marca, remarca e desmarca a visita à loja), com a prova na fala, a validação pela grade da loja e o aparelho de interesse; ver "Visita à loja (spec 073)" |
| `ferramentas/memoria.py` | **Spec 075:** ferramenta `anotar_contexto`: confere o trecho na fala do cliente e o assunto sensível (regras em `domain/memoria.py`) e grava o fato em `estado.fatos_cliente`; ver "Memória da pessoa (spec 075)" |
| `turno/visita.py` | **Spec 073:** gancho de entrada `visita` (9º): reconhece o pedido (`quer_ver_na_loja`), liga `estado.visita_pedida`, põe a nota para a IA e encerra a visita que já passou; exporta `pede_a_visita` e `cita_o_dia` para `turno/objetivo.py` |
| `turno/capacidade_unica.py` | **Spec 078:** gancho de entrada `capacidade_unica` (11º, logo depois de `cor_mais_barata.antes`): lê a recusa da única capacidade perguntada, busca o aparelho parecido e troca o aparelho da ficha no aceite dele; ver "Quando a loja só tem uma capacidade (spec 078)" |
| `turno/tipos.py`, `turno/__init__.py` | `ContextoTurno` (spec 066: ganha `ficha_no_inicio`, a ficha do estado carregado antes dos ganchos), `SaidaProcessada`, `ResultadoEntrada` (spec 056: ganha `mensagem_antes`) e os protocolos dos ganchos; no M29 ganham o protocolo `Verificador` e `GanchosTurno.verificadores` (padrão no M34: `preco_pedido.falta`, `cor_mais_barata.falta`, `pergunta_final.falta`; **no M35** entra `ameaca.falta` em 2º lugar); no M34 `ContextoTurno` ganha `estoque` e `config` (o gancho `cor_mais_barata` precisa dos itens e das regras de preço); `ganchos_padrao` fixa a ordem. **Spec 052:** `ContextoTurno.objetivo`, `ResultadoEntrada.candidatos`; os verificadores passam a ser `preco_pedido.falta`, `ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `objetivo.falta` e `uma_pergunta.falta`, e os ganchos `depois` ficam com oito (sem `pergunta_final`) |
| `contexto.py` | `ContextoFerramentas` (loja, lead, estoque, config, hoje, `agora`, fala do cliente, id da rodada, e `ritmo`: o ritmo do perfil de atendimento neste turno, preenchido por `_Turno` a partir da voz; spec 050), `ErroFerramenta`, `RecusaDeNegocio` (a recusa de propósito, com `recusa: true`) e, desde a spec 062, `PedidoSemModelo` (só a marca ou nome de vários modelos: caminho normal, fora da hierarquia do `ErroFerramenta`) |
| `turno/preco_pedido.py` | Gancho de saída `preco_pedido` (M20): garante o valor calculado no turno na resposta quando o cliente o pediu; ver "Preço na hora"; no M27 só cola a estimativa final da troca e grava `estimativa_troca_dita`; no M29 tem o verificador `falta` (a IA reescreve antes de o gancho colar); na spec 026 a condição "o cliente pediu" passa a incluir `estado.preco_pendente` e o gancho apaga a pendência quando o valor sai; ver "Preço pedido não se perde e elogio uma vez só (spec 026)"; **spec 059: não cola mais o valor nem a estimativa**, só atualiza `preco_pendente` e `estimativa_troca_dita` e devolve o texto da IA intacto (ver "Momento do preço sem colagem e opção única (spec 059)"); **spec 065:** o `falta` confere o `preco_pix` e o `cartao.valor_parcela` **exatos** no texto da IA (não há mais `texto_pronto` do preço; ver "Números em vez de frases prontas (spec 065)") |
| `turno/valores.py` | **Spec 065 (EQ-501):** o conferidor de valores do turno: `antes` (gancho de entrada, grava `estado.valores_do_cliente`), `falta` (verificador: todo valor em R$ da resposta tem origem; sem origem a IA reescreve uma vez) e `processar` (gancho de saída: ainda sem origem, o texto vira a `frase_reserva` da ferramenta ou perde a frase do valor; evento `saida_corrigida` `valor_sem_origem`); a conta é de `domain/valores_conferidos.py`; ver "Números em vez de frases prontas (spec 065)" |
| `turno/cor_mais_barata.py` | Gancho de saída `cor_mais_barata` (M34, spec 023) e seu verificador `falta`: depois do preço, desconto ou desinteresse do cliente abrem com a **cor mais barata** do mesmo aparelho, uma vez; também exporta `oferta_da_cor_barata` e `com_oferta_feita` (usados por `liberar_desconto`); ver "Preço por capacidade, data, condição e cor (M34)" **Spec 077:** oferecer a cor derruba a oferta (ou a ficha) da cor anterior, e, na dúvida, a pergunta das duas cores vira o objetivo do turno (gancho de entrada `antes` e `calcular_proposta`; `Passo.COR` com `duas_cores`, cobrada depois de um aceite sem a cor e opcional nos outros turnos); depois disso o texto da oferta diz a cor. |
| `ferramentas/prova_escolha.py` | **Spec 069 (EQ-528):** o filtro de prova da escolha do cliente: `provar_interesse` (o que da entrada da IA tem prova na fala, na ficha ou no oferecido escolhido), `provar_item` (pode confirmar este SKU?), `escolha_do_turno`, `instrucao_nao_registrado` e `MENSAGEM_ITEM_NAO_ESCOLHIDO`; usado por `registrar_interesse`, `consultar_estoque` e `confirmar_item`; ver "Só grava a escolha que o cliente fez (spec 069)". **Spec 076:** com o modelo da ficha, capacidade, condição e cor também passam quando são o valor único que a IA perguntou e o cliente aceitou (`domain/aceite_da_pergunta.py`) **Spec 078:** com `estado.capacidade_perguntada` do mesmo modelo, o "sim" só prova essa capacidade; `capacidade_respondida` entrega a perguntada ao `consultar_estoque` chamado sem capacidade |
| `ferramentas/concorrente.py` | Ferramenta `comparar_concorrente` (M35, spec 024): o cliente cita o preço de outra loja e o **código** compara com o nosso (`decidir_concorrente`); ver "Negociação e preço seguro (M35, spec 024)" |
| `turno/ameaca.py` | Gancho `ameaca` (M35): "se não der desconto eu vou embora" vira desconto ou vendedor, em três camadas (`antes`, `falta`, `processar`); desde a spec 054 o `processar` só passa ao vendedor (não escreve mais a contraproposta); ver "Negociação e preço seguro (M35)" |
| `turno/desconto_pedido.py` | Gancho `desconto_pedido` (spec 028): pedido de desconto, valor do concorrente e contraproposta com o preço já mostrado viram `liberar_desconto` ou `comparar_concorrente` (nota em `antes`, reescrita em `falta`); concorrente sem valor manda perguntar quanto estava; ver "Nome do WhatsApp, valor da troca e negociação sem repetir a ficha (M38, spec 028)" |
| `troca_limite.py` | `limitar_ao_preco_de_venda(ctx, modelo, capacidade, valor, preco_desejado=None)` (M35; o 5º argumento é da spec 029): busca no estoque o menor preço de venda do modelo e aplica `limitar_troca` com o preço do aparelho desejado; usado por `registrar_usado`, `consultar_preco` e `montar_proposta`; com o estoque fora, vale o valor da tabela e o teto do desejado |
| `turno/aprovacao.py`, `turno/apresentacao.py`, `domain/elogio.py` | **Removidos no M29** (spec 017): o elogio da escolha e a apresentação voltaram para o prompt (seção "Estilo da conversa" de `sistema_base.md`); ver "Fala natural (M29, spec 017)" |
| `turno/perguntas.py` | Gancho de FAQ (só `antes` desde o M29): extrai as perguntas laterais do cliente (`domain/intencoes.py`), manda a nota com a resposta pronta do FAQ ou a ferramenta a chamar (`consultar_preco` para juros, débito e pagamento dividido) (o `depois`, que acrescentava ao texto o FAQ que o modelo não cobriu, foi removido no M29). No M23 lê também as moedas (`ContextoTurno.moedas`) por um adaptador `_PerfilDoTurno`; ver "Catálogo limpo e perguntas laterais (M23)"; no M27, instruções de `VALOR_TROCA`, `FOTO` e `JUROS` (`frase_sem_juros`; na spec 065, `cartao.parcela_sem_juros`/`sem_juros_so_no`); na spec 053, `_PerfilDoTurno` expõe também `horario_observacao` ao FAQ do horário |
| `turno/troca_presumida.py` | Verificador `falta` da troca presumida (spec 054): a resposta afirma troca que o cliente não trouxe e a IA reescreve uma vez; **não corta mais** (o `processar` e `tirar_troca_presumida` saíram); ver "Troca presumida" |
| `turno/repeticao.py` | **Spec 054:** `repeticao.falta` (verificador: pergunta ignorada ou frase com valor repetida) e `repeticao.depois`, que só grava `ultima_resposta_ia` (não corta mais; **spec 056:** grava também os valores em R$ da resposta em `valores_ditos`, e o `falta` compara com todos eles, não só com a última resposta). Antes: ganchos `repeticao.antes` (entrada) e `repeticao.depois` (saída) do M22 (spec 010): a mesma pergunta nunca sai em duas respostas seguidas; ver "Nenhuma pergunta repetida (gancho `repeticao`, M22)"; no M27 também tira a frase com valor ou aviso já dito e grava `ultima_resposta_ia` (ver "Troca só no fim, sem frase repetida e mensagens curtas (M27)") **Spec 071:** `antes` não gera a nota "não respondeu" para troca, data e pagamento que a ficha já tem (`_ja_na_ficha`) |
| `descartes.py` | Porta `ContadorDescartes` e `DescartesEmMemoria` (a versão Redis vive em `app/infra/fila.py`) |
| `transcricao.py` | Porta `RepositorioTranscricao`, `CursorEntrada`, (de)serialização de `MensagemLLM` e a versão em memória |
| `repositorio.py` | Porta `RepositorioAtendimento` (estado versionado) e a versão em memória |
| `conversa_portas.py` | Portas `RepositorioProcessamento` e `RegistroEventos`, DTOs `ConversaLead` e `EntradaConversa`, constantes `DONO_IA`/`DONO_VENDEDOR` e versões em memória; na spec 028, `ConversaLead.nome_perfil` (o nome do lead, que é o do perfil do WhatsApp) |

### Porta e adaptadores do LLM

| Arquivo | Papel |
|---|---|
| `backend/app/application/llm.py` | Tipos neutros de provedor (`BlocoTexto`, `BlocoImagem`, `ChamadaFerramenta`, `ResultadoFerramenta`, `MensagemLLM`, `DefinicaoFerramenta`, `UsoTokens`, `RespostaLLM`), erros (`ErroLLM`, `LLMIndisponivel`, `LLMRecusou`) e a porta `LLMPort` |
| `backend/app/adapters/outbound/llm/anthropic_adapter.py` | `AnthropicAdapter` (SDK oficial): effort, prompt caching em 3 pontos, fallback do servidor, retry e modelo reserva |
| `backend/app/adapters/outbound/llm/openai_adapter.py` | `OpenAIAdapter` (Chat Completions via `httpx`, sem SDK): tradução de formato, `INSTRUCAO_FERRAMENTAS`, reordenação estado/fala, reasoning effort |
| `backend/app/adapters/outbound/llm/fake.py` | `FakeLLM` roteirizado (testes e eval fake) |
| `backend/app/adapters/outbound/llm/simulado.py` | `LLMSimulado`: texto fixo após latência (teste de carga k6) |
| `backend/app/adapters/outbound/llm/sugeridor_cadastro.py` | `SugeridorCadastroLLM`: cliente do `LLMPort` que **não é o agente** (spec 042): sugere modelo, marca, capacidade, estado e cor de um item pendente do cadastro do ERP, por uma ferramenta de saída estruturada; documentado em [cadastro-erp.md](cadastro-erp.md) |
| `backend/app/infra/llm.py` | Fábrica `criar_llm(settings)`: escolhe o adaptador; `LLMNaoConfigurado` quando falta chave; `criar_llm_cadastro(settings)` (spec 042) é o mesmo provedor com o modelo `CADASTRO_ERP_MODELO` (vazio, o padrão desde a spec 055, usa o `LLM_MODEL`) |

### Eval e scripts

| Arquivo | Papel |
|---|---|
| `backend/evals/passo/` | **O eval** (M45, spec 035): caso de passo, executor, runner, decisão, estimativa, fumaça, relatório e CLI `python -m evals.passo`. Arquivo por arquivo na seção "Eval" |
| `backend/evals/conversa.py` | `rodar_cenario` (cliente simulado x `ProcessarConversa` em memória; hoje só a fumaça), a `Sessao` (aceita `vistas`: mensagens já existentes na transcrição, o histórico que o passo semeia) e `uso_do_agente` (público desde o M45) |
| `backend/evals/ambiente.py` | `montar_ambiente`: agente completo em memória na loja demo (usado também por `conversar.py`). Aceita `perfil_atendimento` (ou o `PERFIL_DO_EVAL`, ligado por `com_perfil_do_eval`) e injeta um `LeitorPerfilFixo` no `ProcessarConversa`. Com a data fixa (`hoje`), injeta um `RelogioParedeFalso` na `hora` (padrão `HORA_DO_EVAL`; o parâmetro `hora` é do M45), para as ferramentas compararem horários com um instante estável. No M29 aceita `reescrita` (`None` = liga os verificadores, menos com o `FakeLLM` roteirizado, que não tem a 2ª versão; `conversar.py` passa `False` para o `EcoLLM`). O `Ambiente` expõe `casos` (`CasosDeUsoConfig`) para o executor do passo sobrepor preço, pagamento, troca e estoque sem abrir o `ProcessarConversa` |
| `backend/evals/cliente.py` | `ClienteRoteirizado` (modo fake) e `ClienteLLM` (modo real, persona improvisada; o prompt recebe a data `HOJE` em dd/mm/aaaa para ele não inventar datas) |
| `backend/evals/cenarios/catalogo.py` | `CENARIOS`: só os 5 da fumaça (os outros e os `CONTROLES` saíram no M45) |
| `backend/evals/checagens.py` | As 14 checagens determinísticas e `avaliar` (usadas pela fumaça e, por nome, pelo `REGISTRO` do passo) |
| `backend/evals/modelos.py` | Tipos: `Cenario`, `Expectativas`, `Transcricao`, `Checagem`, `Parametros`, `HOJE` (2026-11-20), `HORA_DO_EVAL` (13h UTC = 10h de Brasília) e `AGORA` (os dois juntos) |
| `backend/evals/precos.py` | Estimativa/medição de custo do eval (a tabela de preços real está em `app/domain/precos.py`) |
| `backend/evals/relatorios/` | Pasta padrão de `--saida`; só os relatórios do eval geral antigo estão versionados (ver "Relatórios") |
| `backend/scripts/conversar.py` | Conversa com o agente pelo terminal na loja demo |
| `backend/scripts/custos.py` | Custo por conversa e projeção para 1 mil / 10 mil leads por mês |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

O módulo não cria tabelas; usa três armazenamentos, todos por porta (detalhes de colunas em [../database.md](../database.md)):

| O quê | Porta (Protocol) | Onde fica no Postgres |
|---|---|---|
| Estado do atendimento (`EstadoAtendimento.para_dict()`) | `RepositorioAtendimento` (`obter`, `salvar`) | Tabela `fichas`: **uma linha por versão** (`lead_id`, `versao`, `dados` JSONB); `salvar` insere versão+1 e faz commit (`adapters/outbound/db/atendimento.py`) |
| Transcrição do LLM (a conversa como o modelo a vê) | `RepositorioTranscricao` | Tabela `eventos`, só INSERT: `tipo="llm_mensagem"` (payload com `conversa_id`, `seq`, `papel`, `blocos`, `bruto`) e `tipo="llm_cursor"` (até onde as mensagens do cliente já foram consumidas). Ver `adapters/outbound/db/transcricao.py` |
| Eventos de auditoria e telemetria | `RegistroEventos` | Tabela `eventos` (`ferramenta`, `ferramenta_erro`, `etapa_mudou`, `erro_llm`, `handoff`, `limite_iteracoes`, `resposta_descartada`, `stt_falha`, `llm_uso`) |

### `EstadoAtendimento` (estado.py)

É imutável: cada ferramenta devolve um estado novo e o orquestrador persiste só se ele mudou (`res.estado != self._estado`). Chaves ausentes em estados antigos viram o valor inicial em `de_dict`.

| Campo | O que guarda | Quando é preenchido | Quando é zerado / invalidado |
|---|---|---|---|
| `ficha` (`Ficha`, ver [dominio.md](dominio.md)) | Interesse (modelo, capacidade, cor, condição, `sku_estoque_confirmado`), troca (`tem_troca`, `usado`), data da compra, pagamento | `registrar_interesse`, `consultar_estoque`, `confirmar_item`, `registrar_usado`, `registrar_leitura_imagem`, `registrar_compra` | `registrar_interesse`/`consultar_estoque` com algo diferente zeram `sku_estoque_confirmado`; capacidade ou cor inexistente zera esses campos; `registrar_usado` com `tem_troca=false` ou aparelho fora da tabela zera o `usado` |
| `vocativo_cliente` | Como o cliente chama a IA ("irmão", "mano", "parceiro", "chefe"...), para a IA espelhar | `turno/registro.py::processar` a cada mensagem do cliente, com `domain/registro.py::vocativo` (a mais recente vence; sem achado, mantém o anterior) | Nunca zera. Só entra na nota do registro quando o cliente é informal ou gíria e não há `tratamento` |
| `respostas_com_vocativo` | Quantas respostas da IA já saíram desde que o vocativo foi detectado; decide em quais respostas entra o vocativo (1 a cada 3) | `turno/registro.py::processar`: soma 1 a cada resposta quando há mensagem do cliente e `vocativo_cliente` existe | Volta a 0 quando o cliente troca de vocativo (palavra diferente da guardada). Estados antigos sem o campo leem como 0 |
| `tom_resposta` | Tom efetivo da resposta do turno (`Registro`): o do cliente ou o da loja, conforme `estilo_do_turno` (M19). Governa os textos montados pelo código: a frase do preço (`ferramentas/preco.py`) lê `tom_da_resposta(estado)` (até o M28 elogio e apresentação também liam) | `turno/registro.py::processar` a cada turno em que há estilo (com perfil ou com tom do cliente detectado) | Nunca zera; `None` em estado antigo cai no `registro_cliente` (sem migration: é JSON do estado) |
| `fonte_estilo` (spec 050) | De quem vem o estilo do turno (`FonteEstilo`: `loja` ou `cliente`). Governa a versão das perguntas prontas (`domain/perguntas.py`): só `loja` usa o tom e o emoji da loja | `turno/registro.py::processar` junto do `tom_resposta`; vai a `None` no turno sem estilo | `None` em estado antigo ou sem estilo: as perguntas voltam ao texto de sempre (sem migration: é JSON do estado) |
| `emoji_resposta` (spec 050) | Política de emoji do turno (`PoliticaEmoji`); só `livre` põe o emoji no fim da pergunta pronta | `turno/registro.py::processar` | Igual ao `fonte_estilo` |
| `uso_perguntado` (spec 050) | A pergunta do uso (ritmo consultivo) já foi feita nesta conversa: não se repete, mesmo que o cliente a pule | `consultar_estoque` (etapa `uso`) e `consultar_preco` (`FaltaDado("uso")`) | Nunca zera; `False` em estado antigo |
| `desconto` (`EstadoDesconto.liberado`) | Total de desconto negociado já liberado, em `Dinheiro` | `liberar_desconto` (degraus) e o primeiro degrau em `calcular_proposta` quando `desconto_pedido_antes` | Nunca zera pelo agente (só some com o reset da conversa no painel, que apaga o lead) |
| `estoque_consultado` | Já se consultou o estoque desta intenção | `consultar_estoque`, `confirmar_item` | `registrar_interesse` que **mudou** modelo, capacidade, cor ou condição |
| `proposta_apresentada` | O valor da proposta já foi apresentado: a oferta (spec 077) ou a ficha | `calcular_proposta`, `liberar_desconto`, `comparar_concorrente` | **Nunca volta a `False`** (ver pegadinhas). O prompt compensa: "proposta apresentada **e** faltas" vira "refaça a qualificação" |
| `handoff_solicitado` e `motivo_handoff` | A IA pediu o vendedor (`chamar_vendedor`, passagem de negociação ou `falha_llm`); desde a spec 029 também o gancho `falha_consulta` (motivo `consulta_falhou`) | `chamar_vendedor` (só `pedido_do_cliente`, `pos_venda`, `avaliacao_na_loja` e, desde a spec 080, `fora_de_celular` sem compra em andamento marcam; `acordo_fechado` **não** marca), `liberar_desconto` (só acima do teto: motivo `negociacao`; brinde não transfere), falha do LLM | `CasosHandoff.devolver` (`handoff.py:535`), quando o vendedor devolve a conversa à IA |
| `devolvida_a_ia` | A conversa voltou do vendedor para a IA (`/ia` no WhatsApp, "devolver" no painel ou retorno automático) | `CasosHandoff.devolver` e `AcoesConversaEval.devolver` (eval) gravam `True`; `chamar_vendedor` que transfere grava `False` | **Ninguém mais lê o campo** desde o M21 (a recusa `nao_transferido` saiu; a evidência do motivo a substituiu). Ver [atendimento-handoff.md](atendimento-handoff.md) |
| `ia_retornou` e `frase_retorno` | A IA voltou **sozinha** porque o vendedor não respondeu no prazo (ou, M42, porque o cliente ficou calado); a frase que ela diz ao voltar (no retorno `calado` ela não fica no estado: o `RetornarIA` a envia direto) | `CasosHandoff.devolver(automatico=True, frase_retorno=..., motivo_retorno=...)` (chamado pelo `RetornarIA`) | `ia_retornou` volta a `False` só na devolução manual; `frase_retorno` é limpa pelo gancho `retorno` na 1ª resposta (e restaurada se a resposta for descartada) |
| `reavisar_vendedor` | O cliente pediu uma pessoa depois do retorno: o vendedor só é reavisado | gancho de entrada `pedido_atendente` e `chamar_vendedor('pedido_do_cliente')` com `ia_retornou` | `_passar_ao_vendedor` desliga quando o aviso `cliente_pediu_de_novo` sai |
| `acordo_avisado` | O vendedor já foi avisado do acordo fechado (uma vez) | `_passar_ao_vendedor` (aviso sem transferir) ou `_transferir` (o resumo já leva o acordo) | Nunca zera |
| `brindes_pedidos` | Até 5 brindes que o cliente pediu (140 caracteres cada, sem repetir) | `liberar_desconto` com `brinde_ou_beneficio` (`_anotar_brinde`) | Nunca zera; vai ao `ResumoHandoff.brindes_pedidos` |
| `pedidos_fora_de_celular` (spec 080) | Trechos (até 5, 140 caracteres cada) dos pedidos que não são celular e que **só avisaram** o atendente nesta venda: o mesmo trecho não avisa de novo | `chamar_vendedor` (`fora_de_celular`, caminho "só avisa") | `_Turno._transferir` (a transferência esvazia). Fora isso nunca zera |
| `aviso_fora_de_celular` (spec 080) | Trechos que o atendente **ainda não recebeu** (tupla vazia = nada pendente) | `chamar_vendedor` (`fora_de_celular`, inclusive quando já há handoff pedido por outro motivo) | `_Turno._avisar_do_pedido_fora` (só se o aviso saiu) ou `_transferir` (o resumo os leva) |
| `ultima_proposta` | JSON da última proposta (alimenta o resumo do handoff e a conferência de "nada mudou") | `calcular_proposta`, `liberar_desconto` | Sobrescrito a cada nova proposta; não é zerado |
| `acordo` | Snapshot do acordo fechado (aparelho, troca, desconto, forma, pagamento, endereço, horários, chave Pix) | `fechar_acordo` | `_sem_acordo_velho` (ferramentas.py:1499): se depois de fechar mudar a `ficha`, o `desconto` ou a `ultima_proposta`, o acordo cai (`None`) |
| `troca_perguntada` | A IA já perguntou da troca (um "não" curto passa a valer como "sem troca") | `_Turno._marcar_perguntas` (`processar_conversa.py`): se o texto enviado contém "troca" e a ficha ainda não tem `tem_troca` | Nunca zera |
| `assuntos_perguntados` | Assuntos da ficha (`Assunto.value`: `troca`, `data`, `pagamento`, `parcelas`, `bandeira`, `entrada`) que a **última** resposta da IA perguntou; a resposta do cliente vale como prova para gravar esses campos (ver "Só grava o que o cliente disse") | `_marcar_perguntas`, a cada resposta enviada, com `domain/evidencia.assuntos_perguntados` (só frases com `?`) | **Substituído a cada resposta**: a prova vale por uma única rodada (resposta sem pergunta zera a tupla). Estados antigos sem a chave viram `()` |
| `perguntas_anteriores` (M22) | `AssuntoPergunta.value` (`capacidade`, `cor`, `orcamento`, `data`, `pagamento`, `parcelas`, `troca`, `estado_usado`, `retirada`; `domain/repeticao.py`) das perguntas da **última** resposta enviada; o turno seguinte confere se o cliente respondeu | `_Turno._marcar_perguntas` (`processar_conversa.py`), a cada resposta enviada, com `assuntos_da_resposta` (só frases com `?`) | **Substituído a cada resposta** (resposta sem pergunta zera a tupla). Estados antigos sem a chave viram `()` |
| `capacidade_ignorada` (M22) | O cliente ignorou a pergunta da capacidade. **Desde o M34 só registra** (a faixa "a partir de" acabou e a capacidade continua travando o preço) | `turno/repeticao.py::antes`, quando `CAPACIDADE` está entre as perguntas ignoradas (ou a marca já existia) e a ficha ainda não tem capacidade | Volta a `False` quando a capacidade entra na ficha (`repeticao.antes` recalcula a cada turno). Estados antigos leem `False` |
| `estimativa_troca_dita` (M27) | O valor estimado da troca (fim da avaliação) já saiu numa resposta; não se cola de novo nem se repete | `turno/preco_pedido.py::processar`, quando a estimativa sai (colada pelo gancho ou já trazida pela IA); **spec 059:** o gancho não cola mais, e marca `True` quando o turno teve a estimativa fechada **mesmo que a IA não a tenha dito** (o texto sai intacto) | Nunca zera; a **resposta descartada** (cliente escreveu durante a geração) a restaura ao valor de antes (`_Turno`, `restaurado`) |
| `ultima_resposta_ia` (M27) | Texto da última resposta enviada pela IA, para o gancho `repeticao.depois` cortar a frase com valor ou aviso repetida (desde a spec 054, para o verificador `repeticao.falta`). **Spec 056:** vazia = a IA ainda não respondeu, então é o que liga a abertura fixa (`turno/abertura.py`), que a grava junto do estado | `turno/repeticao.py::depois`, sempre; `turno/abertura.py` na primeira resposta | Sobrescrita a cada resposta; restaurada no descarte (com a abertura, se ela já saiu), como `estimativa_troca_dita` |
| `valores_ditos` (spec 056) | Valores em R$ (`Decimal` em texto, `"5984.05"`) ditos em **qualquer** resposta da conversa, em ordem de chegada e sem repetir; estado antigo sem a chave lê `()` | `turno/repeticao.py::depois` (inclui as mensagens prontas) | Só cresce; no descarte volta ao valor de antes (o valor não chegou ao cliente) |
| `valores_do_cliente` (spec 065) | Valores em R$ que o **cliente** disse (`"4000.00"`: orçamento, preço do concorrente, "4 mil", "5k"), no máximo 20, os mais recentes; estado antigo sem a chave lê `()`. O valor que ele mesmo falou tem origem e a IA pode repeti-lo em qualquer turno | `turno/valores.py::antes`, a cada mensagem com número | Só cresce até 20 (descarta os mais antigos); não é restaurada no descarte (o que o cliente disse continua dito) |
| `cores_recusadas` (M29) | Famílias de cor em português (`domain/cores.py`: `preto`, `rosa`...) que o cliente recusou ("nada de preto"); a busca nunca as oferece. Desde o M34 também saem da decisão do preço (`consultar_preco` usa `sem_cores_recusadas`: se só sobra a recusada, ela vale) e nunca são a cor mais barata oferecida pelo gancho `cor_mais_barata` | Gancho de entrada `turno/registro.py::_cores_recusadas`, a cada fala do cliente (`cores_da_fala`); cada fala em ordem | A cor volta a ser pedida pelo cliente ("pode ser preto") e sai da lista; fora isso vale a conversa toda |
| `bateria_avisada` (M29) | SKUs de seminovo sem bateria cadastrada que a IA já foi mandada avisar ("o vendedor confirma na loja") | `consultar_estoque` e `confirmar_item` (`_sem_repetir`), quando entregam `instrucao_bateria` ou o `aviso_bateria` | Nunca zera: o aviso sai uma vez por aparelho |
| `vezes_cor_pedida` (M34) | Quantas vezes `consultar_preco` pediu a cor (a 2ª é a insistência; da 3ª em diante sai a cor de menor preço, spec 066; era a mais cara) | `ferramentas/preco.py::_consultar_preco`, +1 a cada `pedir_cor` | Volta a 0 quando muda a consulta (`cor_pedida_para` diferente: modelo, capacidade ou condição). Estados antigos leem 0. **Não** é restaurado se a resposta for descartada |
| `cor_pedida_para` (M34) | Chave `modelo\|capacidade\|condicao` da consulta que somou `vezes_cor_pedida` | `consultar_preco`, a cada chamada que não termina em `bloqueado` | Sobrescrita; chave nova zera o contador (`_vezes_da_cor`) |
| `preco_mostrado` (M34) | `{"sku": ..., "preco_pix": "4800.00"}` do preço exato que saiu para o cliente | `consultar_preco` com status `preco` (`_preco_decidido`); `pedir_cor` e `bloqueado` **não** gravam | Sobrescrito a cada preço exato. É o que o gancho `cor_mais_barata` usa como referência |
| `oferta_cor_barata_feita` (M34) | Chaves `modelo\|capacidade\|condicao` em que a cor mais barata já foi oferecida (no JSON, lista; no estado, tupla) | O gancho `cor_mais_barata` ou `liberar_desconto` (`com_oferta_feita`) | Nunca zera; a **resposta descartada** (cliente escreveu durante a geração) a restaura ao valor de antes (`restaurado` em `processar_conversa.py`) |
| `cor_barata_oferecida` (spec 077) | A última cor mais barata oferecida (`sku`, `cor`, `no_lugar_de`: o aparelho da ficha na hora) | `com_oferta_feita` (não grava com o pedido confirmado) | Enquanto o cliente não diz com qual cor fica, `calcular_proposta` devolve `confirmar_cor` e a IA pergunta; o código nunca troca o aparelho. Encerra quando ele fica com a cor da ficha ou recusa a outra (gancho `cor_mais_barata.antes`), quando a IA chama `confirmar_item` ("o mais barato" prova a cor oferecida) ou quando sai outra oferta. A resposta descartada a restaura, com a oferta anterior |
| `oferecidos` (spec 069) | Os aparelhos que a **última** recomendação ofereceu, na ordem da lista (principal, acima, abaixo): `domain/escolha.Oferecido` serializado (`sku`, `modelo`, `capacidade_gb`, `condicao`, `cor`, `preco_pix` em texto, `posicao`). Só a fala que escolhe um deles prova o aparelho | `recomendar_aparelho` (também a sugestão sem orçamento) e `sugerir_upgrade` (`_oferecidos`); cada um substitui a lista anterior | Nunca zera (só é trocado por outra recomendação); padrão `()` na leitura, sem migration |
| `ultimo_mostrado` (spec 073) | `{rotulo, sku}` do último aparelho concreto que uma ferramenta mostrou ao cliente, com ou sem prova do modelo na fala. É o aparelho de interesse da visita; **não** é aceite nem prova de escolha (a spec 069 não o lê) | `consultar_estoque` (opção única ou item confirmado), `confirmar_item`, `recomendar_aparelho` (o principal, ou o primeiro da sugestão sem orçamento) e `sugerir_upgrade` (`aparelho_mostrado`, em `ferramentas/estoque.py`) | Nunca zera (só é trocado pelo aparelho mostrado depois); padrão `null` na leitura, sem migration |
| `visita_pedida` (spec 073) | O cliente quer ver o aparelho ou fechar na loja: o objetivo do turno passa a ser o dia e a hora da visita | Gancho `visita` e `marcar_visita` (`falta_hora` e ao gravar) | `marcar_visita` com `cancelar`; o gancho, quando a data da visita gravada já passou ou, sem visita marcada, no segundo turno seguido em que o cliente muda de assunto sem pergunta (sem falar de visita, dia ou hora e sem perguntar nada) |
| `hora_visita_perguntada` (spec 073) | A hora da visita já foi perguntada uma vez | `marcar_visita` sem hora (`falta_hora`) | Ao marcar, desmarcar, encerrar a visita que passou ou desligar o pedido calado |
| `turnos_sem_falar_da_visita` (spec 073) | Turnos seguidos, com a visita pedida e não marcada, sem o cliente falar de visita, dia ou hora e sem perguntar nada | Gancho `visita` | Volta a 0 quando ele fala disso ou faz uma pergunta, fora do pedido pendente ou ao chegar a 2 (desliga o pedido) |
| `visita` (spec 073) | `{data, hora, periodo, aparelho, sku, lembrete_em, lembrete_enviado, cancelada, aviso_pendente, encerrada?}` ou `null` | `marcar_visita`; o fim da rodada desliga `aviso_pendente`; o cron do lembrete liga `lembrete_enviado` | Nunca é apagada: desmarcar liga `cancelada`; a data passada liga `encerrada` |
| `fatos_cliente` (spec 075) | Lista de `{tipo, texto}` (`para_quem`, `motivo`, `ocasiao`, `preferencia`; o texto é o trecho que o cliente escreveu), na ordem em que foi anotada; estado antigo lê vazio. Não entra em nenhuma decisão de negócio | `anotar_contexto` | Só troca pelos limites do domínio (mesmo tipo ou total); não há edição nem expiração. "Resetar conversa" apaga com a ficha |
| `preco_pendente` (spec 026) | O cliente pediu o preço e o valor ainda não chegou a ele: enquanto `True`, todo turno trata o preço como pedido, mesmo sem novo "quanto fica?" | Gancho de saída `turno/preco_pedido.py::_pendencia`: liga quando, com o preço pedido, a última `consultar_preco` do turno devolve `bloqueado`, `pedir_cor` ou `a_partir_de` (spec 059) (se a IA pergunta a data sem chamar a ferramenta, nada fica pendente) | Apagada quando a `consultar_preco` traz `preco` e o texto da IA traz o valor (ou é mensagem pronta) ou quando a ficha (`calcular_proposta`) sai. **Spec 059:** `a_partir_de` também liga a pendência (o valor exato ainda não saiu) e um `preco` que a IA não disse a **mantém** (antes o gancho colava e apagava). Na **resposta descartada** a pendência continua (`pendencia_no_descarte`): a de antes, a ligada no turno e o pedido do turno cujo valor foi calculado mas não chegou |
| `pedidos_sem_valor` (spec 059) | Quantas mensagens do cliente pediram o preço **deste aparelho** sem o valor exato ter saído; a 2ª libera o valor (`libera_no_segundo_pedido`) | `turno/pedidos_preco.py::processar` (+1 por mensagem que `pede_preco`, nunca por consulta) | Zera quando sai o `preco` exato (`_preco_decidido`); depois de um `a_partir_de` fica (o pedido seguinte continua liberando). Com outro modelo vira `min(contagem, 1)` (`_contagem_do_modelo`). Padrão `0` na leitura; **não** é restaurado se a resposta for descartada |
| `pedido_valor_modelo` (spec 059) | O modelo (nome de exibição, ex.: `iPhone 16`) a que `pedidos_sem_valor` se refere | `consultar_preco` (`_contagem_do_modelo`) | Sobrescrito quando a consulta é de outro modelo; padrão `None` na leitura |
| `elogiado` (spec 026) | Chave `modelo\|capacidade` (ex.: `iPhone 15\|256GB`) do aparelho cuja escolha a IA já elogiou; `elogio_ja_feito` só vale se for o aparelho confirmado agora | `confirmar_item` (`ferramentas/estoque.py`), com `chave_aparelho(novo)`: grava na própria rodada da confirmação | Sobrescrita a cada `confirmar_item`; aparelho confirmado diferente volta a permitir o elogio. **Não** é restaurada no descarte |
| `nome_cliente` (já existia; spec 028 muda quem o preenche) | Nome pelo qual a IA chama o cliente | `turno/registro.py::processar`: primeiro nome do perfil do WhatsApp, **só se ainda estiver vazio** e se parecer pessoa (`domain/nome_cliente.py`); `registrar_cliente(nome)` (o que o cliente disse) **sempre sobrescreve** | Nunca zera |
| `nome_perguntado` (spec 028) | A IA já foi mandada perguntar "como posso te chamar?" (perfil sem nome de pessoa e `nome_cliente` vazio) | `turno/registro.py::processar`, no turno em que a nota sai | Nunca zera: a pergunta é uma vez por conversa |
| `ficha_desatualizada` (spec 028) | Um desconto mudou o valor **depois** da ficha de confirmação: o "sim" do cliente ao valor novo ainda não vale | `ferramentas/negociacao.py::_ficha_com_desconto` (via `liberar_desconto` ou `comparar_concorrente` com a ficha no ar) | `_com_confirmacao` (ficha nova mostrada) e `calcular_proposta` quando "nada mudou" a desligam Spec 077: o degrau novo também derruba a `confirmacao` e grava a `oferta`; a flag só liga se o cliente já tinha visto a ficha (`com_oferta`, `_ficha_vista`) |
| `confirmacao` | `{"proposta": ..., "rodada": id}` da ficha mostrada ao cliente | `calcular_proposta`, `liberar_desconto` (via `_com_confirmacao`) | `_sem_confirmacao_velha` (ferramentas.py:1511): se ficha, desconto ou proposta mudam sem refazer a ficha; `_esquecer_ficha_nao_vista` quando a resposta da própria rodada é descartada |
| `oferta` (spec 077) | `{"proposta": ..., "rodada": id}` do valor oferecido ao cliente antes da ficha | `calcular_proposta` (`_oferta`), `liberar_desconto` e `comparar_concorrente` (`com_oferta`) | `_sem_oferta_velha` (`ferramentas/_comum.py`): ficha, desconto ou proposta mudaram sem a ferramenta refazer a oferta; `_esquecer_ficha_nao_vista` quando a resposta da própria rodada é descartada. **Continua** no estado depois que a ficha sai (a ficha mostrada tem prioridade no decisor) |
| `capacidade_perguntada` (spec 078) | `CapacidadePerguntada` ou `None`: `modelo`, `capacidade_gb` (a única que pode ser oferecida), `pedida_gb` (a que o cliente queria), `fora` (o que a loja tem e os filtros tiraram, com o motivo), `recusada`, `oferecido` (o parecido já oferecido), `ja_oferecidos` (os de antes dele), `refazer` (a resposta da recusa foi descartada), `outra_perguntada` (a última resposta entregue tinha "Você aceita outra capacidade?" como objetivo) e `encerrada` (ele também não quis outra capacidade) | `consultar_estoque` (`_pergunta_da_capacidade`), quando devolve a etapa `capacidades` com uma só e o cliente escolheu o modelo; o gancho `capacidade_unica` liga `recusada`, `oferecido` e `encerrada`; a entrega da resposta grava `outra_perguntada` | `__post_init__` do estado (a capacidade entrou na ficha, SKU confirmado, "tanto faz" na capacidade ou outro modelo); consulta do mesmo modelo que acha outro conjunto; aceite do parecido. **Não** é restaurado no descarte |
| `pedido_confirmado` | O cliente aceitou a ficha numa rodada seguinte | `confirmar_pedido` | Mesmos gatilhos de `confirmacao`; uma nova ficha zera (`_com_confirmacao`) |
| `desconto_pedido_antes` | O cliente pediu desconto antes da ficha; a primeira ficha já traz o primeiro degrau | `liberar_desconto` (antes da ficha, pedido `mais_desconto`) | `calcular_proposta` consome (volta a `False`) |
| `negociacao` | Por que a negociação passou ao vendedor (`motivo`, `pedido`, `texto` até 140 caracteres, `liberado`, `teto`) | Passagem de negociação | Nunca zera (o `handoff.py` usa para o resumo) |

`fatos_do_lead` traduz o estado nos quatro fatos booleanos do kanban (`aparelho_definido`, `estoque_consultado`, `qualificado` = sem pendências na ficha, `handoff_realizado` = `handoff_solicitado` **ou** acordo fechado **ou** (spec 073) visita à loja marcada e não cancelada: o acordo leva o card a "Com o vendedor" mesmo com a conversa ainda na IA). Quem calcula a etapa é `domain/kanban.py`.

## Interfaces (rotas: método/rota → handler → o que faz; ferramentas do agente; portas: Protocol → adaptadores; o que couber)

O módulo não expõe rotas HTTP. Suas interfaces são as **ferramentas** (para o modelo) e as **portas** (para o resto do sistema).

### Ferramentas expostas ao LLM

Todas ficam em `CatalogoFerramentas.definicoes()` (22 itens, `FERRAMENTAS` em `application/agente/ferramentas/__init__.py`; a tabela abaixo cobre 13, as outras 9 estão logo depois dela). `estrita` significa `strict: true` na API da Anthropic (argumentos sempre válidos pelo esquema). Cada handler ainda valida os tipos, porque o modelo pode errar. Erros de negócio viram `ErroFerramenta` e voltam ao modelo como `{"erro": "...", ...extras}` com `is_error`. `chamada de ferramenta` nunca derruba a conversa (ver "Erros e exceções").

> **Spec 052:** nenhuma ferramenta devolve mais `proxima_pergunta` nem termina o `texto_pronto` com pergunta (a chave é filtrada do retorno em `processar_conversa.py`). Onde a coluna "O que devolve" abaixo cita `proxima_pergunta`, leia: os mesmos fatos (`faltam`, etc.) mais o `passo` (`Candidato`) que a ferramenta levanta e a chave `objetivo` que o turno acrescenta ao resultado. A tabela "Ferramentas: fatos e `passo`" da seção "Próximo passo único" lista o passo de cada ferramenta. As exceções literais seguem a ficha de `calcular_proposta` e o fechamento de `fechar_acordo`.

> **Spec 065:** `consultar_preco`, `consultar_estoque`, `recomendar_aparelho` e a estimativa da troca de `registrar_usado` **deixaram de devolver `texto_pronto`**: devolvem só os dados e a IA escreve a frase. A frase que o código montava continua em `frase_reserva`, que o laço tira do JSON enviado à IA (só os ganchos a leem). Onde a coluna "O que devolve" abaixo ou as seções antigas dessa página citam o `texto_pronto` dessas quatro ferramentas, leia o resultado da seção "Números em vez de frases prontas (spec 065)". Ficam com `texto_pronto` as ferramentas de negociação (`liberar_desconto`, `comparar_concorrente`) e o `desconto_oportunidade` de `registrar_compra`; o conferidor de valores aceita os valores dessas frases (vieram de ferramenta).

> **Spec 069:** `registrar_interesse`, `consultar_estoque` e `confirmar_item` só gravam o que o cliente disse ou escolheu (`ferramentas/prova_escolha.py`, ver "Só grava a escolha que o cliente fez (spec 069)"). O que ficou sem prova volta em `nao_registrado` (com `instrucao`) e o resto é gravado; `confirmar_item` sem escolha é `RecusaDeNegocio`; um modelo parecido com o recomendado ("16" x "16e") também é recusa, pedindo que a IA mostre os dois com o preço. Onde a tabela abaixo diz que a ferramenta "grava" modelo, capacidade, cor ou SKU, leia: só com essa prova (fora da conversa, sem `fala_do_cliente`, tudo passa).

> **Spec 078:** quando `consultar_estoque` devolve uma capacidade só, ele guarda `estado.capacidade_perguntada`; com o que ficou de fora (orçamento ou cor recusada) o resultado ganha `fora_da_oferta`. Ver "Quando a loja só tem uma capacidade (spec 078)".

| Ferramenta | Parâmetros (`*` = obrigatório) | O que o **código** decide | O que devolve ao modelo | Erros |
|---|---|---|---|---|
| `registrar_interesse` (não estrita) | `modelo*`, `capacidade`, `cor`, `condicao` (`novo`/`seminovo`/null) | Resolve o modelo contra os iPhones conhecidos e os modelos que a loja tem em estoque (`resolver_modelo`); se algo mudou, zera o SKU confirmado e `estoque_consultado` | `{status: ok, faltam}`; sem SKU confirmado o `proximo_passo` manda chamar `consultar_estoque` | Modelo ambíguo e só a marca **não são mais erro (spec 062)**: voltam `erro=False` com `status` `modelo_ambiguo` (`modelos_no_estoque`, **no máximo 3**, os mais novos) ou `so_a_marca` (passo `ORCAMENTO`, sem lista, **spec 060**); modelo fora do estoque não é erro: `nao_tem` com até 3 equivalentes), capacidade ou condição inválida, loja não encontrada; **spec 029:** o modelo é o aparelho do cliente (o usado da ficha ou o que ele disse ter na fala do turno): `ErroFerramenta` mandando registrar como usado |
| `consultar_estoque` (não estrita) | `modelo*`, `capacidade`, `cor`, `cores` (lista, M29), `todas_as_cores` (M23; **sem efeito desde o M34**, aceito por compatibilidade), `condicao`, `sem_preferencia`, `ver_bateria` (spec 037: o cliente perguntou da bateria), `bateria_minima` (0 a 100) | Estoque **em etapas** (spec 037: capacidade, condição, cor): sem capacidade lista todas (com condição e unidades), com capacidade e havendo novo e seminovo lista as condições (só a pergunta), com a condição lista as cores, com cor lista os itens (SKU); só um item compatível já fica confirmado **se o cliente disse capacidade, condição e cor** (spec 059; senão a etapa é `opcao_unica`: a IA oferece a opção e só confirma no aceite, com `confirmar_item`; a oferta fica em `estado.oferta_unica` (`{sku, rodada}`) e, se numa rodada seguinte a fala for um aceite curto (`parece_aceite`: "pode ser", "sim", "serve") e a LLM consultar de novo em vez de confirmar, a própria consulta confirma o sku, com a `mensagem` de que o cliente aceitou: caso real de 2026-12-19); filtra por condição e bateria mínima nos seminovos; reaproveita o interesse da ficha; M29: busca várias cores (`cor` e `cores` juntas), **tira as famílias de `estado.cores_recusadas`** mesmo que a IA as peça e devolve a cor em português; **nunca devolve preço** | `etapa` (`capacidades`, `condicoes`, `cores`, `opcoes` ou, spec 059, `opcao_unica`, que traz `opcao`, `cor_unica` e `mensagem` e não confirma nada), `outras_capacidades` (quantas ficaram fora das 3 mostradas, M23; `outras_cores` e `lista_completa` **deixaram de existir no M34**: a etapa `cores` traz todas as cores e o `texto_pronto` com a lista, uma por linha, e a pergunta da cor), `cor_a_confirmar`, `total_opcoes`, `confirmado`, `opcoes` (no M29, o `rotulo` completo `<modelo> <capacidade> <cor em português> (<condição>[, bateria N%])`; **spec 037:** `bateria_pct`, `bateria_informada` e a bateria do `rotulo` só aparecem com o seminovo escolhido ou pedido; `ultimas_unidades` **deixou de existir**), `so_cor_recusada` (M29: todas as unidades do modelo ou da capacidade são da cor recusada; vem com `instrucao` mandando avisar e perguntar se aceita ou oferecer outro modelo), `aviso_bateria`, `instrucao_bateria` (M29: só para sku ainda não avisado), `mensagem` com a instrução de como apresentar | Modelo inexistente, `bateria_minima` fora de 0 a 100, `EstoqueIndisponivel` (devolve `status: estoque_indisponivel`) |
| `confirmar_item` | `sku*` | Só aceita SKU que existe e está disponível; grava modelo, capacidade, cor e SKU na ficha | `{status: ok, item, faltam, proximo_passo}` e `instrucao_bateria` se seminovo sem bateria | SKU inexistente, item esgotado |
| `registrar_usado` | `tem_troca*`, `modelo`, `capacidade`, `tela_danificada`, `traseira_danificada`, `carcaca_marcada`, `bateria_pct`, `camera_ok`, `outros_defeitos`, `peca_trocada` (null = não mexe; spec 071: a parte do usado que o cliente não citou, a IA não perguntou e que não vem de um "perfeito" **não é gravada** e volta em `nao_registrado`, ver "Correções da conversa do iPhone 17 (spec 071)") | `tem_troca=false` só vale se o cliente disse ou a IA já perguntou (`_exigir_que_o_cliente_disse_sem_troca`, `fala_cita(Assunto.TROCA)` na fala do turno ou `troca_perguntada`/`assuntos_perguntados`); `tem_troca=true` tem a mesma trava (`_exigir_que_o_cliente_disse_que_tem_troca`, `afirma_troca`), exceto com a troca já na ficha; confere na tabela de troca da loja (lida agora) se aceita o aparelho: se não, a ficha segue **sem troca** | `{status: ok, faltam}` mais, quando o modelo e a capacidade do usado estão na tabela de troca da loja, `estimativa_troca` (M27: com a avaliação aberta, só `maximo_sem_avarias` e `instrucao`; fechada e ainda não dita, `tipo: estimado`, `usado`, `valor` (ou `troca_vira_desconto`), `diferenca`, `frase_reserva` (spec 065: sem `texto_pronto`), `instrucao`; fechada e já dita, `valor`, `diferenca` e `instrucao`; ver "Troca só no fim, sem frase repetida e mensagens curtas (M27)"); se fora da tabela, `troca: {status: nao_aceito, aparelho, motivo, mensagem}` | `tem_troca` não booleano, "sem troca" ou "com troca" presumido (erro com `proxima_pergunta`, `_nao_presuma_a_troca`), bateria fora de 0 a 100, listas inválidas |
| `registrar_compra` | `data_prevista` (AAAA-MM-DD), `tipo_pagamento` (`pix`/`debito`/`credito`/`entrada_mais_credito`), `parcelas`, `bandeira`, `entrada` | Data não pode estar no passado; forma precisa estar **aceita pela loja** (`FormasAceitas`); parcelas ≤ `max_parcelas`; entrada + cartão só se a loja aceita; campos que não se aplicam ao tipo são descartados (`_normalizar_pagamento`: Pix sem parcelas, etc.); **data, forma, parcelas, bandeira e entrada só são gravadas com prova** (`_com_prova`: valor novo e a fala do cliente cita o assunto ou a IA acabou de perguntar); sem prova o campo fica como estava e volta em `nao_registrado` (**exceto a bandeira**: sem prova ela só é descartada, porque nunca é perguntada, M22) | `{status: ok, faltam}` (spec 052: a pergunta de pagamento, que lista só as formas da loja, vem do objetivo do turno). M27: quando a data nova ativa a oportunidade única, acrescenta `desconto_oportunidade` (`valor`, `texto_pronto`) e `mensagem_desconto` (avise NESTA resposta, uma vez). Com campo sem prova, acrescenta `nao_registrado` (rótulos dos campos) e `instrucao` ("o cliente ainda não disse: ... Não presuma: só registre o que ele disser") | Data inválida ou passada, tipo/bandeira desconhecidos, parcelas < 1 ou acima do máximo, forma não aceita (traz `formas_aceitas`), loja sem regras de preço |
| `enviar_foto` | `sku*` | Só aceita SKU que existe no estoque. Antes do M27 só valia para o item escolhido (`confirmar_item` ou capacidade + cor); agora também quando o cliente **pediu a foto** na mensagem (`TipoPergunta.FOTO`) e o SKU é do modelo de interesse com o estoque já consultado (`_oferecido_na_conversa`). Nesse caso usa `escolher_foto(..., exigir_cor=True)` (foto do SKU ou do modelo + cor, nunca a só do modelo). Uma vez por SKU (`fotos_enviadas`) | `{enviada: bool, proximo_passo}`: pedida e enviada, "avise que mandou a foto" (spec 052: sem mandar voltar à pergunta); pedida e sem foto da cor, "diga que não tem foto dessa cor, sem mandar de outra" | SKU inexistente; foto fora da escolha e sem pedido do cliente |
| `registrar_leitura_imagem` (não estrita) | `tipo*` (`print_bateria`/`foto_aparelho`/`outro`), `bateria_pct`, `tela_danificada`, `traseira_danificada`, `carcaca_marcada`, `modelo_provavel`, `confianca*` (0 a 1) | O modelo só **lê**; `decidir_leitura` decide: grava na ficha só com troca confirmada e confiança ≥ 0,8; senão devolve a leitura para confirmar (spec 052: o fato `leitura`; a pergunta é do objetivo); o modelo da imagem só entra se o usado ainda não tem modelo | `{status: ok, registrado: [...]}`, ou `{status: confirmar, leitura}` (nada gravado), ou `{status: nada_registrado}` | Tipo inválido, bateria fora de 0 a 100, confiança fora de 0 a 1 |
| `calcular_proposta` | nenhum | **Trava de preço**: com qualquer pendência devolve só o bloqueio; completa, calcula tudo no domínio. **Spec 077:** sem o aceite daquele valor devolve a **oferta** (grava `oferta`, passo `ACEITA_OFERTA`); com o aceite, **monta a ficha de confirmação**. Lê também a forma perguntada na fala | Bloqueada: `{bloqueado: true, mensagem, pendencias}` (spec 052: sem a pergunta). Liberada: na oferta, a proposta mais `status: oferta`, `texto_pronto` e `frase_reserva`; na ficha, a proposta (aparelho, `preco_aparelho`, `troca`, `desconto`, `base_parcelamento`, `forma_escolhida`, até 3 `alternativas`, `aviso`, `pode_negociar_mais`) mais `mensagem_ao_cliente` (a ficha) e `proximo_passo` | Item deixou de existir ou ficou indisponível, loja sem regras de preço, parcelas acima do máximo, taxa não cadastrada, entrada não aceita |
| `liberar_desconto` | `pedido*` (`mais_desconto` / `brinde_ou_beneficio`), `motivo*` | **M35:** com `preco_mostrado` (spec 023) e sem ficha, libera o degrau **na hora** (`_degrau_sem_ficha`, `texto_pronto` "Consigo R$ X de desconto: sai por R$ Y à vista."); sem preço mostrado **não negocia**: só anota (`desconto_pedido_antes`, a primeira ficha já traz o degrau); depois da ficha libera o próximo degrau da política, respeitando o teto (**M35:** em % do preço quando a loja configurou `desconto_teto_pct`); acima do teto passa a negociação ao vendedor (`handoff_solicitado`, motivo `negociacao`); **brinde não transfere**: `AnotarBrinde` guarda o pedido em `brindes_pedidos` e a IA diz que o vendedor vê o brinde na hora de fechar; se o vendedor já foi acionado, só confirma | Desconto liberado: `desconto_liberado_agora` e `texto_pronto`; **antes da spec 028, com a ficha no ar, vinha a proposta refeita e `mensagem_ao_cliente` (ficha nova)**; hoje vem só a frase "Consegui R$ X de desconto: fica R$ Y no Pix. Fechamos assim?" e a ficha **não** é reenviada (ver a seção da spec 028). Adiado: `negociacao_adiada`. Passagem: `passou_ao_vendedor`, `motivo`, instrução de avisar o cliente. Brinde: `{status: ok, brinde_anotado: true, mensagem}`. **M34:** para `mais_desconto`, se há `preco_mostrado` e uma cor mais barata do mesmo aparelho ainda não oferecida, devolve `{status: ok, cor_mais_barata_oferecida: true, chave, sku, cor, texto_pronto, mensagem}` **no lugar do degrau** (e marca `oferta_cor_barata_feita`)  **Spec 077:** o texto passou a ser "Consigo melhorar pra você: ...", sem dizer de quanto é o desconto, na forma de pagamento que o cliente perguntou (que vai para a ficha); com a proposta no ar o valor novo vira a `oferta`. A IA não recebe `desconto_liberado_agora`, `desconto_total` nem o bloco `desconto` | Pedido inválido, loja sem política de preço, falha ao remontar a proposta (nada é liberado) **Spec 077:** pergunta sobre o desconto já dado ("quanto vocês deram de desconto?") não libera outro degrau. |
| `comparar_concorrente` (M35, não estrita) | `valor*` (texto, só o número que o cliente citou), `forma` (`pix`/`cartao`/null; só informativa, vai em `forma_citada`), `origem` (spec 028: `concorrente`, `contraproposta` ou null; null = o código lê a fala) | Compara com o **nosso preço à vista no Pix** do `preco_mostrado` (`decidir_concorrente`, ver [dominio.md](dominio.md), seção 30): nosso já menor, desconto que cobre (degraus inteiros do mesmo `EstadoDesconto` de `liberar_desconto`, partindo do liberado limitado ao teto do aparelho comparado, `negociado_no_teto`, a mesma conta da proposta; o corte vale só para a conta e o texto: o `EstadoDesconto` gravado só muda com degrau novo), ou vendedor (valor suspeito, teto já dado ou teto que não cobre). Com a ficha no ar e degrau novo, **desde a spec 028 não refaz a ficha**: devolve a frase do desconto e marca `ficha_desatualizada`. Mensagem forjada: `status: ignorado`; vendedor já acionado: só confirma | `status` `nosso_menor` (`texto_pronto` "O nosso já sai por *R$ X* à vista."), `desconto` (`desconto_total`, `texto_pronto` "Consigo cobrir: ...", ou a ficha refeita com `mensagem_ao_cliente`), `vendedor` (`passou_ao_vendedor`, `motivo` `valor_suspeito` ou `acima_do_teto`, e `texto_pronto` com o que o teto alcança quando o desconto não cobre) ou `sem_preco_mostrado` (sem o que comparar: não cite valor); sempre `nosso`, `deles` e `forma_citada`  **Spec 077:** os textos não dizem o tamanho do desconto, saem na forma que o cliente perguntou e, com a proposta no ar, o valor novo vira a `oferta` | Valor vazio, não numérico ou <= 0; forma fora de `pix`/`cartao` |
| `confirmar_pedido` | nenhum | **Spec 028: recusa com `ficha_desatualizada`** (instrução: chamar `calcular_proposta` e esperar o "sim" à ficha nova). Só vale com ficha mostrada em rodada **anterior**, proposta atual igual à confirmada, e fala de aceite (`parece_aceite`) que não seja pergunta nem pedido; idempotente | `{status: ok, pedido_confirmado: true, opcoes_entrega, mensagem}`: desde a spec 052 o passo é `ENTREGA` (loja com motoboy) ou `HORARIO_RETIRADA` (com o dia e o funcionamento da loja no detalhe), e a pergunta vem do objetivo do turno; a `mensagem` manda registrar com `agendar_retirada` e só então chamar `fechar_acordo` e `chamar_vendedor`  **Spec 077:** o "sim" à oferta do valor não confirma o pedido (a recusa diz isso) | Ficha ainda não mostrada, mesma rodada da ficha, proposta mudou, fala não é aceite |
| `fechar_acordo` | nenhum | Exige proposta apresentada, ficha completa, forma aceita pela loja, proposta vigente igual à `ultima_proposta` e `pedido_confirmado`; monta o snapshot do acordo; idempotente (`mesmo_acordo` preserva a hora do fechamento) | `{status: ok, acordo_fechado: true, aparelho, forma_escolhida, data_prevista, endereco, horarios, pix?}` e `mensagem_ao_cliente` (a mensagem de fechamento, escrita pelo código) | Sem proposta, ficha incompleta (com `faltam` e o passo da pendência), sem retirada combinada (passo `HORARIO_RETIRADA`), forma não aceita, proposta mudou, pedido não confirmado |
| `chamar_vendedor` (não estrita desde a spec 080) | `motivo*` (enum fechado: `pedido_do_cliente`, `pos_venda`, `avaliacao_na_loja`, `acordo_fechado`, `fora_de_celular`, de `MotivoTransferencia`), `tipo` (`outro_produto`, `acessorio`, `conserto`, `vender_usado` ou null) e `trecho` (texto ou null); os dois últimos só valem em `fora_de_celular` | Texto fora da lista é **recusado** (`RecusaDeNegocio`, com a ordem de não transferir). O código confere a evidência: `pedido_do_cliente` exige `pede_atendente` na fala do turno; `pos_venda`, `fala_de_pos_venda`; `avaliacao_na_loja`, o usado marcado para avaliação na loja; `acordo_fechado`, um `acordo` no estado (senão `ErroFerramenta`); `fora_de_celular`, um `tipo` da lista (senão `ErroFerramenta`) e um `trecho` que o cliente escreveu (ver "Pedido que não é celular vai para um atendente (spec 080)"). Sem a fala do turno (testes fora de conversa) a evidência de fala vale. `acordo_fechado` devolve "ok, vendedor avisado" **sem tocar o estado** (o aviso sai no fim da rodada, sem transferir); `pedido_do_cliente` com `ia_retornou` só liga `reavisar_vendedor`; `fora_de_celular` transfere ou só avisa conforme o estado; os demais marcam `handoff_solicitado` e `motivo_handoff` (o `.value` do enum) e zeram `devolvida_a_ia`; se já acionado, não repete (o pedido fora de celular ainda entra no resumo) | `{status: ok, mensagem}` mandando avisar o cliente (no `acordo_fechado`, mandando seguir respondendo, sem dizer que um vendedor assume); no caminho "só avisa", também `conversa_segue_com_voce: true`, que **não encerra a rodada**. O handoff real (dono vira vendedor, resumo, aviso) acontece **depois** da resposta, em `_passar_ao_vendedor` | Motivo vazio ou fora da lista (spec 029: `consulta_falhou` não está na lista da IA, `MOTIVOS_DA_IA`); `acordo_fechado` sem acordo; evidência ausente; `tipo` ausente ou fora da lista; `trecho` que o cliente não escreveu |

As **9 ferramentas que a tabela não traz** (todas não estritas; o código de cada uma está no arquivo indicado, e o fluxo nas seções temáticas):

| Ferramenta | Arquivo (`application/agente/ferramentas/`) | Para que serve |
|---|---|---|
| `consultar_preco` | `preco.py` | Preço do aparelho só com dados (spec 065: sem `texto_pronto`; a frase do código vai em `frase_reserva`) e `status` (`bloqueado`, `pedir_cor`, `a_partir_de`, `preco`), cartão, débito e misto; ver "Preço por capacidade, data, condição e cor (M34, spec 023)" e "Momento do preço sem colagem e opção única (spec 059)" |
| `recomendar_aparelho` | `recomendacao.py` | Indica até 3 aparelhos por orçamento e uso, registra os dois na ficha; ver "Recomendação por orçamento e uso" |
| `sugerir_upgrade` | `recomendacao.py` | Depois da ficha, uma vez por conversa, o degrau acima que cabe no orçamento, com a diferença já calculada |
| `registrar_cliente` | `cliente.py` | Nome, tratamento ("o senhor") e perfil de compra do cliente (o perfil só é gravado com confiança alta e depois de algumas mensagens) |
| `agendar_retirada` | `retirada.py` | Retirada na loja (dia e horário) ou motoboy (dia, período, endereço), depois do "sim" à ficha e antes de `fechar_acordo`; o código confere o horário da loja |
| `registrar_retorno` | `recontato.py` | Quando e por que falar de novo com quem não fecha agora, e se o cliente decide a compra; ver "Retorno da IA" |
| `registrar_indicacao` | `recontato.py` | Nome e telefone de quem o cliente indicou no programa de indicação da loja (nada é enviado ao indicado) |
| `marcar_visita` | `visita.py` | Spec 073: o cliente vai à loja ver o aparelho ou fechar lá (**não** é a retirada do pedido confirmado): marca, remarca e desmarca; ver "Visita à loja (spec 073)" |
| `anotar_contexto` | `memoria.py` | Spec 075: anota o que o cliente contou sobre si (`tipo`, `trecho`); ver "Memória da pessoa (spec 075)" |

Observações sobre as ferramentas:

- Os esquemas seguem o formato strict da Anthropic (todas as propriedades em `required`, opcionais com `null`, `additionalProperties: false`). A API limita a união de campos anuláveis entre ferramentas strict (cerca de 16); por isso as três mais cheias de campos nulos (`registrar_interesse`, `consultar_estoque`, `registrar_leitura_imagem`) são **não estritas** e o handler faz a validação (`chamar_vendedor` também, desde a spec 080). O teste `test_ferramentas_esquemas.py::test_ferramentas_strict_dentro_dos_limites_da_api` guarda esse limite.
- Enums anuláveis usam `anyOf` (a API recusa `enum` com `type` em lista).
- `_com_formas_na_pergunta` (`ferramentas/_comum.py`) trocava, num único ponto, a `proxima_pergunta` de pagamento pela versão que lista só as formas da loja. **Spec 052:** ficou sem efeito (nenhuma ferramenta devolve a chave, e `_situacao` só a calcula para `registrar_compra` a jogar fora); quem lista as formas é a pergunta-modelo `PAGAMENTO_TIPO` do decisor. Dívida: apagar as duas.
- Cada execução gera o evento `ferramenta` (`nome`, `entrada`, `resultado_resumido` truncado em 400 caracteres, `erro`).
- **Spec 029:** o executor (`CatalogoFerramentas.executar`) repete a consulta que falha e, falhando de novo, devolve `transferir: "consulta_falhou"`; ver "Conversa certa (M39, spec 029)".

### Portas (Protocol) e adaptadores

| Porta | Arquivo | Adaptadores |
|---|---|---|
| `LLMPort.responder(sistema, mensagens, ferramentas, max_tokens=1024) -> RespostaLLM` | `application/llm.py` | `AnthropicAdapter`, `OpenAIAdapter`, `FakeLLM` (testes e eval fake), `LLMSimulado` (carga), `_LLMSemChave` (infra), `EcoLLM` (`scripts/conversar.py --fake`) |
| `RepositorioAtendimento` | `agente/repositorio.py` | `RepositorioAtendimentoSql`, `RepositorioAtendimentoEmMemoria` |
| `RepositorioTranscricao` | `agente/transcricao.py` | `RepositorioTranscricaoSql`, `RepositorioTranscricaoEmMemoria` |
| `RepositorioProcessamento` (conversa, entradas novas, etapa, transcrição de áudio, saída) | `agente/conversa_portas.py` | `RepositorioProcessamentoSql`, `ConversasEmMemoria` |
| `RegistroEventos` | `agente/conversa_portas.py` | `RegistroEventosSql`, `EventosEmMemoria` |
| `ContadorDescartes` | `agente/descartes.py` | `DescartesRedis` (`app/infra/fila.py`), `DescartesEmMemoria` |

Contrato de `LLMPort`: `sistema[0]` é o prefixo estável e cacheável; os demais itens vêm depois do breakpoint. Faz **um** request lógico; o loop de ferramentas fica no orquestrador. Levanta `LLMIndisponivel` (rede, 429 ou 5xx esgotados, inclusive no modelo reserva), `LLMRecusou` (recusa final) ou `ErroLLM` (qualquer outro status HTTP). `MensagemLLM` aceita papel `system` no meio da conversa (só blocos de texto) e guarda o `bruto` do assistant (thinking e assinaturas) para reenviar intacto.

## Fluxos principais (com diagramas)

### Ciclo de uma rodada em `ProcessarConversa`

**Trava da liberação (M16).** Logo depois de ler as entradas novas, o caso de uso consulta a `GuardaLiberacao` (`application/onboarding/guarda.py`, injetada pela composição; sem ela tudo atende como antes): se a situação da loja não é `liberado` e a conversa não é de uma sessão registrada do simulador, as entradas são marcadas como consumidas e **nenhuma resposta sai** (mesmo caminho do dono vendedor; a decisão é `ProcessarConversa._situacao_ia`). Liberar depois só vale para as mensagens seguintes. Desde a spec 034 a mesma guarda também confere o **horário de atendimento da IA**: fora dele o turno calado grava o evento `ia_fora_do_horario` e avisa o vendedor (ver [Fora do horário da IA (M44)](#fora-do-horário-da-ia-m44-spec-034)). Detalhes em [onboarding.md](onboarding.md) e [horario-ia.md](horario-ia.md).

O worker (arq) só chama o caso de uso depois do **debounce** de 6 s sem mensagem nova (`fila_janela_s`; era 10 s até a spec 022) e com a trava da conversa (ver [atendimento-handoff.md](atendimento-handoff.md) e [nucleo-backend.md](nucleo-backend.md)). Cada execução é uma "rodada"; tudo o que o cliente mandou desde a última rodada vira **um turno**.

```mermaid
sequenceDiagram
    autonumber
    participant W as Worker arq
    participant PC as ProcessarConversa e _Turno
    participant R as Repositorios (conversa, transcricao, atendimento)
    participant CFG as Config da loja
    participant LLM as LLMPort
    participant CAT as CatalogoFerramentas
    participant CAN as CanalPort
    participant EV as Eventos e Painel

    W->>PC: chamar(conversa_id)
    PC->>R: obter_conversa, consumido_ate, entradas_novas
    alt sem entradas novas
        PC-->>W: retorna sem fazer nada
    else dono = vendedor
        PC->>R: marcar_consumidas e sai (IA em silencio)
    else loja nao liberada (e nao e o simulador)
        PC->>R: marcar_consumidas e sai (IA em silencio)
    end
    PC->>R: obter estado do atendimento
    PC->>CFG: perfil, preco, estoque (marcas), formas de pagamento
    PC->>PC: montar_sistema = prefixo estavel + bloco da loja
    PC->>PC: textos das entradas (audio transcrito, imagem anexada)
    PC->>R: acrescentar [linha do dia se o dia mudou, usuario, abertura] e avancar o cursor
    PC->>PC: _montar_estado (data, ficha, objetivo, lembretes), uma vez, nao gravado
    loop ate max_iteracoes (10)
        PC->>LLM: responder(sistema, historico com o estado do turno logo depois da fala (só na 1ª chamada e na reescrita), ferramentas)
        alt falha do LLM (ErroLLM)
            PC->>R: estado com handoff_solicitado, motivo falha_llm
            PC->>CAN: MENSAGEM_ESPERA
            PC->>EV: erro_llm, handoff
        else modelo pede ferramentas
            PC->>CAT: executar(nome, entrada, estado, ctx) para cada chamada
            CAT-->>PC: conteudo, novo estado, eventos, erro
            PC->>R: salvar estado se mudou
            PC->>PC: recalcular etapa (kanban) e guardar mensagem_ao_cliente
            PC->>R: acrescentar [assistant, resultados] por acrescimo
        else texto final
            PC->>PC: texto = mensagem pronta do codigo ou texto do modelo limpo
            PC->>R: ha mensagem do cliente depois do cursor?
            alt chegou mensagem nova e nao e handoff
                PC->>EV: resposta_descartada e sai sem enviar
            else
                PC->>R: acrescentar resposta do assistant
                PC->>CAN: enviar (texto ou audio) e registrar_saida
                PC->>EV: mensagem_nova no painel e llm_uso
            end
        end
    end
    PC->>PC: se o limite estourou: evento limite_iteracoes e MENSAGEM_LIMITE
    PC->>R: se handoff_solicitado: CasosHandoff.chamar_vendedor (transfere)
    PC->>R: senao, pedido fora de celular pendente, acordo fechado nao avisado ou reavisar_vendedor: CasosHandoff.avisar_sem_transferir
```

Passo a passo no código (`processar_conversa.py`):

1. `__call__` (linha 163): carrega a conversa, o cursor da transcrição e as entradas novas. Sem entradas, retorna (idempotente). Se `dono == vendedor`, só avança o cursor: a IA silencia.
2. `_Turno._conversar` (223): lê o estado, a config da loja **a cada rodada** (mudança no painel vale na próxima mensagem) e monta o sistema.
3. Áudio (`_textos_das_entradas`): transcreve cada áudio (reaproveita `entrada.transcricao`); falha vira `[cliente enviou um áudio, mas não foi possível transcrever...]` e evento `stt_falha`. Se **todas** as entradas forem áudio sem transcrição, `_pedir_texto` responde `MENSAGEM_PEDIR_TEXTO` **sem chamar o LLM**. Imagem legível (até 5 MB) vira `BlocoImagem` antes do texto.
4. Grava `[mensagem do usuário, o que veio antes do LLM (abertura)]` e avança o cursor numa só operação (`acrescentar(..., consumido_ate=ate)`). **Spec 070:** a mensagem de estado **não é mais gravada**; quando o dia do turno é diferente de `estado.dia_marcado`, entra uma linha curta com a data antes da fala (`_mensagens_do_turno`). O estado é montado **uma vez**, logo depois (`_montar_estado`), e vai logo depois da fala do turno só na 1ª chamada ao LLM do turno e na reescrita, sem ser gravado (ver "A IA vê só o estado do turno atual (spec 070)").
5. Loop (até `max_iteracoes`, padrão 10, `MAX_ITERACOES_PADRAO`): chama o LLM. Sem chamadas de ferramenta, o texto final passa por `_limpar` (só `sem_repeticao`; **spec 052:** o corte da 2ª pergunta, `uma_pergunta`, saiu e `_limpar` devolve `(texto, correcoes)`; a pergunta a mais é do verificador e da reescrita, ver "Próximo passo único"; no M29 cada mudança grava `saida_corrigida` com o tipo `linha_repetida`, só da versão que sai: as correções de um rascunho devolvido à IA só vão ao rastro se ele acabar saindo); se vier vazio usa `MENSAGEM_LIMITE`. M29: antes de entregar, `_pedir_reescrita` roda os `verificadores` e, se um falhar (e não houver mensagem pronta nem reescrita anterior na rodada), a IA é chamada de novo com a nota do que faltou (ver "Fala natural (M29, spec 017)"); só depois `_entregar` roda os ganchos de saída e envia. Com chamadas, executa **todas** e devolve todos os resultados numa única mensagem `user`.
6. `_mensagem_pronta`: se uma ferramenta devolveu `mensagem_ao_cliente` (ficha de confirmação ou fechamento do acordo), **esse texto substitui o do modelo** e também é o que fica registrado na transcrição. Se depois chega uma ferramenta da ficha (`calcular_proposta` ou `liberar_desconto`) **sem** mensagem pronta (por exemplo passagem ao vendedor), a mensagem pronta antiga é descartada.
7. Envio (`_responder`): tenta áudio (`_enviar_audio`) quando o último input foi áudio, a loja quer e o TTS existe; senão texto. Depois zera o contador de descartes e registra `llm_uso`.
8. `rodar` (204): depois de responder, `_passar_ao_vendedor`: se `handoff_solicitado`, `_transferir` chama `CasosHandoff.chamar_vendedor(loja, lead, motivo)`; senão, com pedido fora de celular pendente (`aviso_fora_de_celular`, spec 080), com acordo fechado ainda não avisado (`acordo_avisado`) ou com `reavisar_vendedor`, chama `CasosHandoff.avisar_sem_transferir` (a conversa segue com a IA). Falha aí só vai para o log e a flag não é baixada. O acordo não avisado também impede o descarte da resposta por mensagem nova (o cliente precisa da mensagem de fechamento).

### Estado da confirmação, do aceite e do acordo

O fechamento tem quatro travas em cascata, todas no código:

```mermaid
stateDiagram-v2
    [*] --> Qualificando
    Qualificando --> Oferta: calcular_proposta (ficha completa, sem aceite, spec 077)
    Oferta --> Oferta: outra forma, outras parcelas ou desconto (oferta nova)
    Oferta --> FichaMostrada: calcular_proposta depois do aceite (rodada R guardada)
    Qualificando --> FichaMostrada: cliente fecha um valor ja dito naquela forma
    FichaMostrada --> FichaMostrada: cliente muda algo (ficha nova, nova rodada)
    FichaMostrada --> Oferta: liberar_desconto ou comparar_concorrente (degrau novo)
    FichaMostrada --> Negociacao: desconto acima do teto (brinde so e anotado)
    FichaMostrada --> PedidoConfirmado: confirmar_pedido (rodada posterior a R e fala de aceite)
    PedidoConfirmado --> FichaMostrada: ficha, desconto ou proposta mudam
    PedidoConfirmado --> AcordoFechado: fechar_acordo (proposta vigente e forma aceita)
    AcordoFechado --> FichaMostrada: algo muda (acordo cai)
    AcordoFechado --> AcordoAvisado: chamar_vendedor acordo_fechado (so avisa o vendedor, a IA segue)
    AcordoAvisado --> [*]
    Negociacao --> Handoff: vendedor assume
    Handoff --> [*]
```

- **Oferta antes da ficha (spec 077):** ver a seção "A oferta vem antes da ficha (spec 077)" (quando a ficha sai, o aceite do valor e a forma perguntada).
- **Rodada** (`_Turno._rodada = uuid4().hex`): a ficha guarda em qual rodada foi mostrada. `confirmar_pedido` recusa se a rodada atual for a mesma ("o cliente ainda não viu"). Assim o modelo não consegue mostrar e confirmar na mesma resposta.
- **Aceite** (`aceite.py::parece_aceite`): conservador. Sem "?", passa direto a fala que é **inteira** um "sim" (spec 076, `afirmacao_curta`: "blz", "demorou", "top"; ver "O "sim" do cliente, do jeito que ele fala (spec 076)"). Fora disso, exige marcador afirmativo (sim, isso, pode fechar, fechado, confirmo, confirma, confirmar, ok, beleza, 👍...), no máximo 20 palavras, uma linha, e **nenhuma** negação, pergunta (`?`), pedido (desconto, brinde, parcelas, `10x`, "quanto", "qual", "mas", "outro"...). Na dúvida devolve `False` e a IA pergunta de novo. A conferência usa `ctx.fala_do_cliente`, que é o texto **do turno atual** (as entradas juntadas), não o que o modelo diz que o cliente disse.
- **Resposta descartada** (`_esquecer_ficha_nao_vista`): se a rodada que mostrou a ficha foi descartada (cliente escreveu no meio), a confirmação é apagada, porque a ficha não chegou ao cliente. Sem isso, um "sim" dado antes de ver a ficha valeria.
- **Invalidação**: `_sem_confirmacao_velha` e `_sem_acordo_velho` rodam depois de **toda** ferramenta bem-sucedida e derrubam confirmação, aceite e acordo se ficha, desconto ou proposta mudaram sem refazer a ficha.
- **Proposta vigente**: `confirmar_pedido` e `fechar_acordo` recalculam a proposta (`montar_proposta`) e comparam com a que o cliente viu (`confirmacao.proposta` e `ultima_proposta`). Mudou o estoque ou a ficha, recusa e manda refazer.
- **`consultar_preco` e o registro do cliente** (`application/agente/ferramentas/preco.py`, `_preco_exato`): o `texto_pronto` do preço sai em duas versões. Para tom de resposta `INFORMAL` ou `GIRIA` (`tom_da_resposta(estado)`: o do cliente ou, com perfil sem rapport, o da loja; `domain/registro.py`) a frase é mais leve ("Esse iPhone ... fica R$ X no Pix ou até Nx de R$ Y no cartão", garantia sem "da loja" — a garantia é a do tipo do aparelho, por `proposta.garantia_do_item`, a mesma da ficha de confirmação —, "Pra quando você pensa em comprar?"); nos demais, a versão formal ("sai por R$ X à vista no Pix, e parcelamos em até Nx ...", "Para quando você pensa em comprar?"). Os valores são os mesmos; só o tom muda. Essa ferramenta e o pacote `ferramentas/` não estão na tabela acima, que ainda descreve só parte das 22 ferramentas (o antigo `ferramentas.py` único tinha 11; as que faltam estão na lista logo depois da tabela; ver a pegadinha **Esta página está defasada quanto ao pacote `ferramentas/`**).

Mensagens montadas pelo código (`acordo.py`):

| Função | Quando | Conteúdo |
|---|---|---|
| `texto_da_oferta` (spec 077) | `calcular_proposta` sem o aceite | O usado na troca e o valor final na forma escolhida, em negrito, sem cabeçalho de ficha, sem pergunta e sem o tamanho do desconto |
| `ficha_confirmacao` | `calcular_proposta` depois do aceite | "Confere seu pedido" (ou "o pedido do senhor"/"da senhora", conforme o `tratamento` gravado: `_a_quem` aceita "o senhor", "Senhor", "Sr." e os femininos; tratamento por nome, como "Sr. Ricardo", cai em "você"): aparelho, valor do usado na troca, valor final (já com o desconto; a linha do desconto saiu na spec 077) **só na forma escolhida** (nunca alternativas), data prevista e "Está tudo certo para eu confirmar seu pedido?" (mesma troca de tratamento) |
| `mensagem_fechamento` | `fechar_acordo` | "Fechado!" com resumo, valor, chave Pix e favorecido (Pix ou entrada + cartão), endereço, horários legíveis ("Segunda a sexta, das 9h às 18h"), e agradecimento (sem o aviso de pré-avaliação desde a spec 079). Sem chave ou endereço cadastrados vira "o vendedor passa..." |
| `conteudo_para_ia` | retorno de `fechar_acordo` | Dados do acordo, `instrucao_pix` ou `instrucao_endereco` quando faltam, `mensagem_ao_cliente` e a instrução de chamar `chamar_vendedor('acordo_fechado')` |

### Recomendação por orçamento e uso (`recomendar_aparelho`)

**Visão leiga:** quando o cliente fala de dinheiro ou de uso ("um presente de até R$ 2.500, foto boa") em vez de um modelo, a IA não pergunta "qual modelo?". O código escolhe o aparelho que **mais aproveita o orçamento** (o mais caro que ainda cabe) e mais duas opções vizinhas: uma **um pouco acima** (pode passar até 15% do orçamento, e o texto avisa que passa) e uma **um pouco abaixo**. Tudo sai numa lista em tópicos, com o valor à vista no Pix e o motivo ligado ao uso, e uma pergunta no fim ("Qual delas você prefere?").

```mermaid
flowchart TD
    A["Cliente: orçamento e/ou uso"] --> B["recomendar_aparelho(orcamento_max, uso, condicao)"]
    B --> C{"Orçamento na ficha?"}
    C -- "não" --> D0{"Já perguntou o orçamento e o cliente não deu valor?"}
    D0 -- "não" --> D["status precisa_orcamento + pergunta 'Quanto você pretende investir?'"]
    D0 -- "sim (M22)" --> D1["status sugestao_de_entrada: 3 opções com preço (M35: só da marca pedida; as mais em conta só se ele falou de preço baixo)"]
    C -- "sim" --> E["domain/recomendacao.recomendar"]
    E --> F{"Algo dentro do orçamento?"}
    F -- "não" --> G["principal = o mais barato do estoque, acima_do_orcamento=true, sem alternativas"]
    F -- "sim" --> H["principal = maior preço dentro do orçamento; acima = vizinho mais caro até +15%; abaixo = vizinho mais barato"]
    G --> I["texto_pronto (frase única)"]
    H --> J["texto_pronto (lista de tópicos)"]
```

| Peça | Onde | O que faz |
|---|---|---|
| `recomendar`, `Recomendacao` (`principal`, `motivo`, `acima`, `abaixo`, `acima_do_orcamento`), `Alternativa` | `app/domain/recomendacao.py` | Decide as três opções (ver [dominio.md](dominio.md), seção 14). O `upsell` antigo foi substituído por `acima` e `abaixo` |
| `_texto_pronto`, `_topico`, `_conteudo` | `application/agente/ferramentas/recomendacao.py` | Monta a mensagem ("• aparelho por *R$ x* à vista no Pix. Motivo."), sem ";", e o JSON para o modelo: `status` (`ok`, `acima_do_orcamento`, `precisa_orcamento`, `sem_estoque`), `principal`, `acima` (com `diferenca` e `acima_do_orcamento`), `abaixo` (com `diferenca`), `orcamento_max`, `texto_pronto`, `instrucao` |
| `dentro_do_orcamento` | `application/agente/ferramentas/estoque.py` | Usada por `consultar_estoque` e `consultar_preco`: filtra pelo `teto_da_busca` (orçamento + 15%), para que a opção "um pouco acima" que a recomendação ofereceu não suma na consulta seguinte |
| `sugerir_upgrade` | mesmo arquivo da recomendação | Não mudou: depois da ficha, uma vez por conversa, o degrau acima na mesma forma de pagamento (`candidato_de_upgrade`, `UPSELL_MAX_PCT` 25%) |

A `instrucao` pede ao modelo que envie o `texto_pronto` como está e adapte só a frase de abertura ao tom do cliente; valores, ordem, tópicos e a pergunta final não mudam.

> **Parcialmente superado pelo M35 (spec 024).** A lista de entrada deixou de ser sempre "as mais em conta" e de misturar marcas: ver "Negociação e preço seguro (M35, spec 024)". O texto abaixo é o comportamento até o M34.

**Sem orçamento, depois de ignorado (M22, spec 010).** Se a IA já perguntou o orçamento (`AssuntoPergunta.ORCAMENTO` em `estado.perguntas_anteriores`) e o cliente não deu valor, `recomendar_aparelho` não pergunta de novo: `_sugestao_de_entrada` devolve `status: sugestao_de_entrada` com o item mais barato de cada modelo disponível (até `_ENTRADA_MAX` = 3, filtrado pela condição), `opcoes`, o `texto_pronto` ("Para começar, estas são as opções mais em conta que temos:" + tópicos com o valor à vista no Pix + "Qual delas você prefere?") e a `instrucao` de não perguntar o orçamento outra vez. Sem estoque disponível, `status: sem_estoque`. Na 1ª vez (sem pergunta anterior) continua `precisa_orcamento`. O estoque passou a ser lido antes da checagem do orçamento (`itens` é carregado nos dois caminhos).

### Formatação do texto ao cliente (tópicos e sem ponto e vírgula)

O prompt (`templates/sistema_base.md`) manda apresentar opções (capacidades, cores, modelos) em lista de tópicos, uma por linha, começando com "• ", no máximo 3 (**desde a spec 063, só com três ou mais opções; com duas, a IA as escreve dentro da frase**), e proíbe ponto e vírgula. Como o modelo pode desobedecer, o código garante: `texto_resposta.validar_saida` (chamada por `turno/validacao_saida.py`) troca cada ";" por ponto final e põe a palavra seguinte em maiúscula (`sem_ponto_e_virgula`; evento de correção `sem_ponto_e_virgula`). (Até o M28 a correção `escolha_sem_opcoes` colava a lista de opções antes da pergunta; foi removida no M29: a IA escreve a lista com o `rotulo` da ferramenta.) (Até o M27 havia também a correção `pergunta_no_fim`, que levava a única pergunta para o fim da mensagem; foi removida no M28 por decisão do dono, 2026-12-08: o código nunca mexe na ordem da pergunta.) Os textos prontos do código (`acordo.py`: "será avaliado na loja", horários legíveis; resposta de horário em `domain/intencoes.py`) também deixaram de usar ";". O formato interno de `formatar_horarios` (`seg: 09:00-18:00; ...`) continua com ";" porque nunca chega ao cliente.

### Elogio da escolha (gancho `aprovacao`, #111)

> Para a regra atual do elogio (uma vez por aparelho, `estado.elogiado`), ver "Preço pedido não se perde e elogio uma vez só (spec 026)".

> **Superado pelo M29 (spec 017).** O gancho `aprovacao`, o gancho `apresentacao`, `domain/elogio.py` e o `perguntas.depois` **não existem mais**: elogio, apresentação, lista de opções e linha do FAQ são da IA, orientada pela seção "Estilo da conversa" do prompt (caso de 2026-12-08: "Boa escolha!" colado até em notícia ruim, cor preta elogiada a quem recusou preto). O texto abaixo fica como histórico do que existiu até o M28; o que vale hoje está em "Fala natural (M29, spec 017)".

**Visão leiga:** o método de vendas manda aprovar a escolha do cliente com um elogio verdadeiro ("ótima escolha: a bateria em 94% está ótima"). O prompt já pede isso, mas o modelo às vezes só descreve o aparelho. Então o código confere: se neste turno um aparelho foi confirmado e o texto não elogia, ele acrescenta o elogio **depois da abertura** da resposta (cumprimento e apresentação, `domain/abertura.py::separar_abertura`; sem abertura, no começo), sempre ligado a algo que o aparelho realmente tem. Antes do M20 o elogio ia na frente de tudo e saía "Ótima escolha: ... Boa tarde. Sou Lucas...". Mensagem pronta de ferramenta (a ficha, o fechamento) nunca é tocada.

Os ganchos de saída ("depois do texto") rodam nesta ordem (`turno/__init__.py::ganchos_padrao`): `preco_pedido`, `perguntas.depois`, `aprovacao`, `troca_presumida`, `apresentacao`, `repeticao.depois` (M22), `retorno` (M21), `pergunta_final` (M28), `validacao_saida` (ordem até o M28; **desde o M29 são seis**: `preco_pedido`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final`, `validacao_saida`, mais os `verificadores` antes deles). **Desde o M34 são sete**: `preco_pedido`, `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final`, `validacao_saida`, e os verificadores passam a ser `preco_pedido.falta`, `cor_mais_barata.falta`, `pergunta_final.falta`. **Desde o M35 são oito**: `preco_pedido`, `ameaca`, `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final`, `validacao_saida`, e os verificadores são `preco_pedido.falta`, `ameaca.falta`, `cor_mais_barata.falta`, `pergunta_final.falta`; na entrada (`antes`) o `ameaca` é o 7º e último. **Desde a spec 028** a entrada tem 8 (`desconto_pedido.antes` entra em 6º, `repeticao.antes` vai a 7º e `ameaca` a 8º) e os verificadores são cinco: `preco_pedido.falta`, `ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `pergunta_final.falta`; a saída segue com oito. **Desde a spec 029 são nove**: `falha_consulta` entra em 1º (antes de `preco_pedido`) e nenhum verificador novo. O `preco_pedido` vem primeiro porque reescreve o texto: as respostas de FAQ e o elogio entram sobre o texto já com o preço. A `aprovacao` e a `troca_presumida` vêm antes da `apresentacao` porque esta, na primeira resposta, entra logo depois do cumprimento, antes do elogio ("Aqui é <Nome>, ..."); assim a limpeza da troca nunca mexe na apresentação. **Desde a spec 052 são oito**: `falha_consulta`, `preco_pedido`, `ameaca`, `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`, `validacao_saida` (o `pergunta_final` saiu), e os seis verificadores são `preco_pedido.falta`, `ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `objetivo.falta` e `uma_pergunta.falta`; a tabela de `turno/__init__.py` é a referência. **Desde a spec 054 são seis**: `falha_consulta`, `preco_pedido` (rede mínima), `ameaca` (aviso de handoff), `cor_mais_barata` (rede mínima; não age com `handoff_solicitado`, para não colar oferta no aviso da ameaça), `repeticao.depois` (só grava `ultima_resposta_ia`), `validacao_saida`; na entrada `retorno.antes` entra em 8º (`repeticao.antes` é 9º e `ameaca` 10º), e os verificadores são nove: `preco_pedido.falta`, `ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `troca_presumida.falta`, `repeticao.falta`, `retorno.falta`, `objetivo.falta` e `uma_pergunta.falta`.

```mermaid
flowchart TD
    A["texto final do modelo + resultados das ferramentas"] --> B{"confirmar_item, ou consultar_estoque com 1 opção confirmada, sem erro?"}
    B -- não --> Z["texto intacto"]
    B -- sim --> C{"o texto já aprova (aprova_a_escolha) ou é mensagem pronta (mensagem_ao_cliente)?"}
    C -- sim --> Z
    C -- não --> D["elogio_do_item(capacidade, condição, bateria, cor, leve)"]
    D --> S["separar_abertura(texto, nome da loja e do atendente)"]
    S --> E["texto = abertura + elogio + resto"]
```

| Peça | Papel |
|---|---|
| `turno/aprovacao.py::_item_confirmado` | O último item confirmado no turno: `saida.item` de `confirmar_item`, ou a primeira opção de `consultar_estoque` com `confirmado: true`. Resultado com `erro` é ignorado |
| `turno/aprovacao.py::_e_mensagem_pronta` | O texto contém o `mensagem_ao_cliente` de algum resultado (ficha, fechamento): não mexe |
| `domain/elogio.py::aprova_a_escolha` | Regex sem acento ("boa/ótima/excelente/bela/grande/linda escolha", "escolha certa", "acertou", "mandou bem", "curti", "boa pedida") e, desde o M20, o elogio a um atributo ("a cor é muito elegante", "a câmera é excelente") e "ótima/excelente opção/unidade" |
| `domain/abertura.py::separar_abertura` | (**removida na spec 056**) Dividia o texto em `(abertura, resto)`; hoje o módulo tem `texto_da_abertura`, `pedido_alem_do_cumprimento` e `e_pergunta_de_cumprimento`, ver [dominio.md](dominio.md#19-retirada-na-loja-e-abertura-da-conversa-retiradapy-aberturapy) |
| `domain/elogio.py::elogio_do_item` | Atributo, em ordem: seminovo com bateria ≥ 90% (`BATERIA_BOA`), capacidade ≥ 256GB (`CAPACIDADE_GRANDE_GB`), novo, cor. Formal/neutro: "Ótima escolha: <atributo>." Tom de resposta `INFORMAL` ou `GIRIA` (`tom_da_resposta(estado)`): versão leve "Boa escolha! <Atributo>." Sem atributo: "Ótima escolha!" |

Detalhes da regra de domínio em [dominio.md](dominio.md#16-elogio-da-escolha-elogiopy).

### Troca presumida (gancho `troca_presumida`)

> **Superado pela spec 054.** O corte **não existe mais**: `troca_presumida.processar`, `_sem_troca`, `_ORACAO` e `tirar_troca_presumida` foram removidos. O módulo guarda só `_troca_em_aberto`, `_afirma_troca` (alguma frase **sem** "?" com a raiz `troc\w*`) e o verificador `falta`, que devolve a nota "o cliente ainda não falou de troca; não afirme nada sobre troca" e a IA reescreve uma vez; se não resolver, a resposta sai como está e o turno grava `conferencia_nao_cumprida` com `troca_presumida`. O evento `saida_corrigida` de tipo `troca_presumida` deixou de existir. O texto abaixo descreve o comportamento até a spec 053.

**Visão leiga:** o foco da loja é a troca, mas o cliente não sabe disso. Caso real (2026-12-02): o cliente mandou só "ola" e a IA respondeu "Sou da equipe da Loja Demo Celulares e vou ajudar você com a troca". Quem decide se existe um aparelho para dar é o cliente, e a pergunta vem depois que ele escolhe o aparelho. Então, enquanto a troca não entrou na conversa, o código tira da resposta qualquer frase que **afirme** troca. Perguntas ficam.

Duas camadas protegem isso: o prompt (`templates/sistema_base.md`, parágrafo "Papel") diz que o foco na troca é da loja, que a abertura não fala de troca e que só se pergunta por aparelho para dar depois da escolha (ou se o cliente falar de troca); o gancho é a garantia de código para quando o modelo desobedece.

| Peça | Papel |
|---|---|
| `turno/troca_presumida.py::_troca_em_aberto` | A troca ainda não entrou na conversa: `ficha.tem_troca is None`, `troca_perguntada` falso, `Assunto.TROCA` fora de `assuntos_perguntados` e nenhuma fala do turno (`ctx.textos`) cita troca (`fala_cita`). Qualquer sinal em contrário e o gancho não mexe |
| `turno/troca_presumida.py::_sem_troca` | Por frase: com "?" ou sem a raiz `troc\w*`, fica; se a oração final começa com "e (eu) vou/posso/irei/quero/vamos/estou aqui para..." e é ela que tem "troca", sai só a oração; senão a frase inteira sai |
| `turno/troca_presumida.py::tirar_troca_presumida` | Aplica `_sem_troca` frase a frase; se não sobrar nada, devolve o texto original (nunca resposta vazia) |

Exemplo: "Sou da equipe da Loja X e vou ajudar você com a troca." vira "Sou da equipe da Loja X." Roda logo depois do `preco_pedido` (a `aprovacao` e a `apresentacao`, que vinham antes e depois dele, saíram no M29).

### Uma pergunta por mensagem e a pergunta pronta da retirada (M20, #206)

> **Superado pela spec 052.** O corte `texto_resposta.uma_pergunta` **não existe mais** (a segunda pergunta não é cortada: o verificador `uma_pergunta` pede a reescrita e, se não resolver, o turno grava `objetivo_nao_cumprido`), e a `proxima_pergunta` da retirada também saiu: a pergunta da retirada é o passo `HORARIO_RETIRADA` (ou `ENTREGA`, com motoboy), escrito pela IA a partir do objetivo do turno. `ferramentas/retirada.py::pergunta_da_retirada_na_loja` foi removida e `domain/retirada.py::pergunta_da_retirada` ficou sem chamador. O texto abaixo é histórico. Ver "Próximo passo único: uma pergunta por turno (spec 052)".

**Visão leiga:** o método de vendas pede uma pergunta por mensagem. A IA às vezes escreve duas na mesma frase ("...prefere retirar hoje? Que horário fica melhor?") e, na retirada, a própria instrução do sistema a induzia ("pergunte o dia e o horário"). Agora o código corta a segunda pergunta onde quer que ela esteja, e quem escreve a pergunta da retirada é o código: a IA só a envia.

- **`texto_resposta.uma_pergunta`** trabalha por frase (`_frases_da_linha`, `_PERGUNTA_DE_VERDADE`): fica a primeira frase com pergunta de verdade, e as frases com pergunta depois dela saem, na mesma linha ou nas linhas seguintes. Frases e linhas sem pergunta ficam. Cumprimento curto antes da pergunta ("tudo bem?", "tudo bom?", "como vai?", "beleza?", até 6 palavras: `_e_cumprimento`) não conta. Com uma pergunta (ou nenhuma) o texto sai igual. Roda em `processar_conversa.py` na montagem de `final`, antes de todos os ganchos.
- **`proxima_pergunta` da retirada:** `confirmar_pedido` (`_apos_confirmar`), o erro "falta combinar a retirada" de `fechar_acordo` e o `falta_horario` de `agendar_retirada` devolvem a pergunta pronta de `domain/retirada.py::pergunta_da_retirada` (via `ferramentas/retirada.py::pergunta_da_retirada_na_loja`, que lê o relógio e os horários da loja e o tratamento do cliente). Com motoboy, `confirmar_pedido` devolve `"Você prefere retirar na loja ou receber por motoboy?"` e manda combinar dia e período numa pergunta seguinte. A pergunta é **sugerida**, não enviada à força: a IA pode ajustar o tratamento e emendar a confirmação do pedido, mas não acrescentar outra pergunta.
- Regra da pergunta (em [dominio.md](dominio.md#19-retirada-na-loja-e-abertura-da-resposta-retiradapy-aberturapy)): com a data prevista da ficha válida e a loja aberta nesse dia, só o horário ("Que horas fica melhor para você retirar hoje na loja? Ela abre das 9h às 18h."); senão "Qual dia e horário fica bom para você retirar na loja?".
- O prompt (`sistema_base.md`) **não mudou**.

### Preço na hora (gancho `preco_pedido`, M20, #207)

> **Superado pela spec 059 (EQ-461).** O gancho não acrescenta mais o `texto_pronto` do preço nem o da estimativa da troca, e os eventos `preco_acrescentado` e `estimativa_troca_acrescentada` deixaram de ser gravados: a tabela abaixo descreve o que existiu até a spec 054/056. Quem cobra o valor é só o verificador `falta` (uma reescrita); a falta que sobra vira `conferencia_nao_cumprida`. Ver "Momento do preço sem colagem e opção única (spec 059)".

> **Superado em parte pela spec 054.** O gancho deixou de refazer o texto: só **acrescenta** a frase do valor antes da última pergunta da IA (ver "O código não reescreve a resposta da IA (spec 054)"). As frases que citavam o aparelho, a abertura e a reordenação descritas abaixo não existem mais.

> **Spec 077:** quando o turno fez uma oferta, o valor cobrado é o da oferta, e a resposta tem de perguntar se o cliente a aceita; só nesse caso o gancho volta a pôr o `texto_pronto` na resposta. Ver "A oferta vem antes da ficha (spec 077)".

**Visão leiga:** quando o cliente pede o valor e o sistema já o calculou naquele turno, o valor tem de estar na resposta. Caso real (eval de 2026-12-04, roteiro `formal`): o cliente abriu pedindo o valor à vista, a `consultar_preco` devolveu R$ 6.499,00, mas a IA perguntou da troca e o preço só saiu na 3ª resposta, contra a regra de 2026-11-30 (preço em até 2 mensagens). Agora o código completa a resposta.

| Peça | Papel |
|---|---|
| `turno/preco_pedido.py::processar` | **Age** se algum texto do cliente no turno `pede_preco` (`domain/preco_aparelho.py`), existe um `consultar_preco` sem erro no turno com `status` `preco` (M34; era `faixa`; `dois_precos` saiu na spec 037) e `texto_pronto`, o texto da IA não traz o valor (o primeiro "R$ ..." do `texto_pronto`) e não é mensagem pronta de ferramenta (`texto_resposta.e_mensagem_pronta`, ex-`aprovacao._e_mensagem_pronta`). **Não age** nos demais casos |
| Texto novo | `abertura` (cumprimento e apresentação, `separar_abertura`, removida na spec 056) + as frases da IA que não são pergunta, não trazem "R$" e não citam o aparelho (modelo consultado, com e sem a marca, ou a palavra "iphone": o `texto_pronto` já o descreve) + o `texto_pronto` |
| Evento | `preco_acrescentado` com `{"sku": ...}` (era `None` na faixa até o M33 e em `dois_precos` até a spec 037) |

**M22 (spec 010):** o gancho também age quando o turno teve `registrar_usado` com `estimativa_troca.texto_pronto` e o texto da IA não traz o valor dela (`_ultima_estimativa`): o cliente não precisa pedir preço, ele deu o usado. Com preço e estimativa no mesmo turno saem os dois, o preço sem a pergunta final (`_separar_pergunta`) e só uma pergunta no fim. Eventos: `preco_acrescentado` e `estimativa_troca_acrescentada`.

**M27 (spec 015):** o gancho **só cola a estimativa final** (a que traz `texto_pronto`, isto é, a avaliação fechada e ainda não dita) e, quando ela sai (colada ou já trazida pela IA), grava `estimativa_troca_dita` no estado (`SaidaProcessada.estado`). Com a avaliação aberta a ferramenta não devolve `texto_pronto`, então o gancho não acrescenta mais nada: era ele que repetia a estimativa em toda resposta (caso real de 2026-12-07). Ver "Troca só no fim, sem frase repetida e mensagens curtas (M27)".

O valor vem sempre da ferramenta, nunca do modelo. O gancho **só garante o preço calculado no turno**: se a IA nem chama `consultar_preco`, a nota do turno (`turno/pedidos_preco.py`) e o prompt mandam consultar. Desde o M34 não existia mais "o 2º pedido libera" (**a spec 059 trouxe o 2º pedido de volta**, por aparelho e com "a partir de"): quem decide se o valor sai é só `decidir_preco` (ver "Preço por capacidade, data, condição e cor (M34)").

**Spec 026:** a condição "o cliente pediu" também vale com `estado.preco_pendente` (pedido de um turno anterior que ainda não recebeu o valor); ver "Preço pedido não se perde e elogio uma vez só (spec 026)".

### Preço sem trava e estimativa da troca (M22, spec 010)

> **Parcialmente superado pelo M27 (spec 015).** A estimativa da troca **não sai mais** logo depois de modelo e capacidade: só no fim da avaliação (tela, traseira, carcaça e bateria) e uma vez; antes disso, só o `maximo_sem_avarias`, se o cliente perguntar. Os tipos `ate`/`estimado`, o "a partir de" na diferença e a cola em toda resposta descritos abaixo são o comportamento da spec 010; o estado atual está em "Troca só no fim, sem frase repetida e mensagens curtas (M27)". A parte de bandeira, `parcelas` e faixa continua valendo.

> **Faixa "a partir de" superada pelo M34 (spec 023).** `consultar_preco` não devolve mais `faixa`, `a_partir_de` nem libera o preço no 2º pedido: ver "Preço por capacidade, data, condição e cor (M34)". **Spec 059:** o status `a_partir_de` e a liberação no 2º pedido voltaram, de outro jeito (menor preço entre as opções que batem, só no 2º pedido do mesmo aparelho): ver "Momento do preço sem colagem e opção única (spec 059)". A linha "Faixa com a capacidade ignorada" da tabela abaixo descreve o que existiu até o M33.

> **O aviso "pré-análise, valor final confirmado na loja" citado nesta seção não existe mais para o cliente.** A spec 065 tirou o `texto_pronto` e a frase da estimativa, e a spec 079 tirou o aviso dos textos do sistema e do que a IA recebe (ver "Sem o aviso de pré-avaliação (spec 079)").

**Visão leiga:** antes, a IA segurava o valor até ter data, forma de pagamento e **bandeira** do cartão, e o valor da troca só saía com o estado do usado inteiro. O cliente ficava sendo interrogado sem ver número nenhum e desistia. Agora: (1) a bandeira **nunca é perguntada**: o cartão sai pela maior taxa entre as bandeiras, dito como "até R$ X"; (2) quem pede "quanto fica em 10x?" recebe a parcela de 10x na hora; (3) assim que o cliente conta o modelo e a capacidade do aparelho que quer dar, a IA já diz uma **pré-análise** da troca ("pode valer até R$ X, se estiver sem detalhes") e a diferença a pagar, sem esperar a ficha completa. Todo valor continua saindo de função do domínio, nunca do modelo.

```mermaid
flowchart TD
    A["Cliente pede parcela (ex.: 10x)"] --> B["consultar_preco(parcelas=10)"]
    B --> C["parcela_ate: maior taxa entre as bandeiras, limitada ao máximo da loja"]
    C --> D["texto_pronto: '10x de até R$ X no cartão'"]
    E["Cliente conta o usado (modelo + capacidade)"] --> F["registrar_usado"]
    F --> G["estimar_troca com CondicaoParcial (campo None = sem detalhe)"]
    G --> H{"Estado completo?"}
    H -- "não" --> I["tipo 'ate': até R$ X, desconta só o problema já contado"]
    H -- "sim" --> J["tipo 'estimado': mesmo valor de avaliar_troca"]
    I --> K["diferença a pagar (Pix e cartão pela maior taxa), se o preço do aparelho é conhecido"]
    J --> K
    K --> L["texto_pronto + próxima pergunta do estado"]
```

| Peça | Onde | O que faz |
|---|---|---|
| Bandeira fora da conversa | `domain/ficha.py::_faltas_pagamento`, `ferramentas/_comum.py`, `prompt.py::_PERGUNTAS`, `ferramentas/compra.py` | `Pendencia.PAGAMENTO_BANDEIRA` continua no enum (para não quebrar leituras), mas `pendencias` nunca a devolve; as perguntas em `_TEXTOS_PENDENCIA` e `_PERGUNTAS` saíram; `registrar_compra` descarta a bandeira sem prova sem pedir. A bandeira dita espontaneamente pelo cliente continua gravada e valendo |
| Conta sem bandeira | `application/agente/conversao.py::_forma`, `proposta.py`, `acordo.py` | `Debito`, `Credito` e `EntradaMaisCredito` aceitam `bandeira=None` (maior taxa, `TabelaTaxas.maior_taxa`). A proposta mostra o rótulo sem bandeira ("Cartão de crédito em 10x") e as alternativas (`simular_opcoes`) também saem pela maior taxa. O acordo (`_valor_na_forma`) escreve "até" na frente do valor do cartão quando não há bandeira (Pix não leva "até") |
| `consultar_preco(parcelas)` | `ferramentas/preco.py` (`_maior_parcelamento`, `_frase_parcelas`) | `parcelas` (int, opcional, mínimo 1; menor vira `ErroFerramenta`). Sem número: "até Nx de R$ X no cartão" (máximo da loja). Com número: "Nx de até R$ X no cartão". Acima do máximo: "até Nx de R$ X no cartão (em Mx não é possível)", versão leve "não dá". A saída ganha `parcelamento.limitada_ao_maximo`. Loja que não parcela (`max_parcelas <= 1`, sem crédito ou sem taxa cadastrada) devolve `parcelamento: null` |
| Faixa com a capacidade ignorada (até o M33; removida no M34) | `ferramentas/preco.py::_consultar_preco`, `_pergunta_da_faixa` (funções removidas) | `liberar_preco_aparelho(definido or estado.capacidade_ignorada, pedidos_de_preco)`: quem ignorou a pergunta da capacidade recebe a faixa "a partir de" já no 1º pedido. A pergunta que fecha a faixa pula a cor (só entra no fechamento) e pula a capacidade ignorada; sem nada a perguntar, usa a pergunta de compromisso do preço exato |
| `registrar_usado` com estimativa | `ferramentas/usado.py::_estimativa_troca`, `_diferenca`, `_texto_da_diferenca` | Com modelo e capacidade do usado na ficha, chama `estimar_troca(tabela, modelo, capacidade, CondicaoParcial(...))` (`domain/troca.py`). `completa` (tela, traseira, carcaça e bateria informados) dá `tipo: estimado` ("cerca de R$ X", o mesmo valor de `avaliar_troca`); incompleta dá `tipo: ate` ("pode valer até R$ X, se estiver sem detalhes"), descontando só o que o cliente já contou como problema. O texto sempre diz que é pré-análise e que o valor final é confirmado na loja. Avaliação na loja (peça trocada, outro defeito, fora da tabela) não gera estimativa |
| Diferença a pagar | `ferramentas/usado.py::_aparelho_de_preco_conhecido`, `_diferenca` | Só com o preço do aparelho conhecido: SKU confirmado, ou produto definido (modelo, capacidade e condição únicos) com preço único. Devolve `diferenca: {aparelho, pix, parcelas, valor_parcela, troca_cobre_o_aparelho}`: Pix pela regra da loja (`calcular_pagamento` com a troca) e cartão pela maior taxa (`parcela_ate` sobre `preco - troca`, nunca negativo). Com a troca em `ate` (estado incompleto), a diferença também é estimativa: "a partir de R$ X no Pix" e "Nx a partir de R$ Y no cartão"; com `estimado`, valor fechado ("até Nx de R$ Y"). Troca que cobre o aparelho: "não sobra diferença a pagar; a loja confirma o fechamento" |
| Próxima pergunta *(removida na spec 052)* | `ferramentas/usado.py` | O `texto_pronto` da estimativa terminava com a pergunta da próxima pendência; agora a estimativa sai sem pergunta e a ferramenta devolve `candidato_da_ficha` como passo (a pergunta vem do objetivo, com as formas de pagamento da loja) |
| Gancho | `turno/preco_pedido.py` | Garante que o valor da estimativa esteja no texto enviado (ver "Preço na hora") |
| Elogio sem cor escolhida (até o M28) | `turno/aprovacao.py::_cliente_citou_cor` (removido no M29) | O gancho só citava a cor do item se o cliente falou de cor no turno. Hoje a regra está no prompt ("Cite a cor só se for a que o cliente pediu") e, no caso das recusadas, no código (`cores_recusadas`) |

Tom: as duas estimativas e a diferença têm versão formal e leve (`_leve(estado)`, o mesmo critério do preço: tom `INFORMAL`/`GIRIA`).

Prompt (`templates/sistema_base.md`, M22): na etapa de troca, manda enviar o `texto_pronto` do `estimativa_troca` na mesma resposta, como pré-análise, sem reescrever os valores nem repetir o aviso; na etapa 5, "nunca pergunte a bandeira: o sistema parcela pela maior taxa ('até R$ X'); se o cliente a disser, registre" e passar o número de parcelas pedido em `consultar_preco(parcelas)`; nas regras invioláveis, `registrar_usado` (`estimativa_troca`) entra entre as fontes de valor e o valor da troca antes da ficha só sai como estimativa, "dita como pré-análise, nunca como valor final"; e "pergunta ignorada não se repete" (a nota do turno diz qual foi e traz o padrão).

### Nenhuma pergunta repetida (gancho `repeticao`, M22)

**Visão leiga:** caso real de 2026-12-05 (PRD 010): a IA perguntou "Qual capacidade você prefere?" 6 vezes seguidas e "Qual cor?" 7 vezes, porque o cliente falava de outra coisa ("passa a visão"). Agora, se o cliente não respondeu a pergunta, a IA **não a repete**: assume um padrão razoável, diz em uma frase e avança (até o M33, por exemplo, sem capacidade mandava o "a partir de"; desde o M34 capacidade e data **travam o preço**, então a IA explica em uma frase por que precisa delas). O código decide quem ignorou o quê e o que fazer; o modelo só recebe a nota, e uma segunda trava tira a pergunta repetida do texto se ele insistir.

```mermaid
sequenceDiagram
    participant IA as Resposta N da IA
    participant ST as EstadoAtendimento
    participant ENT as repeticao.antes (turno N+1)
    participant LLM as Modelo
    participant SAI as repeticao.depois
    IA->>ST: _marcar_perguntas grava perguntas_anteriores (assuntos das frases com ?)
    ENT->>ST: ignoradas(perguntas_anteriores, falas do cliente)
    ENT->>LLM: nota "O cliente não respondeu à sua pergunta da capacidade. Regra do turno: ..." (padrao)
    ENT->>ST: capacidade_ignorada = True (se foi a capacidade)
    LLM->>SAI: texto
    SAI->>SAI: tira a frase-pergunta de assunto ignorado, se o modelo insistiu
```

| Peça | Onde | O que faz |
|---|---|---|
| Regras puras | `app/domain/repeticao.py` | `AssuntoPergunta` (9 assuntos), `assuntos_da_resposta(texto)` (só frases terminadas em `?`; palavra que puxa dois assuntos fica com o mais específico: `ESTADO_USADO` ganha de `TROCA`, `RETIRADA` de `DATA`, `ORCAMENTO` e `PARCELAS` sem forma de pagar ganham de `PAGAMENTO`), `respondeu(assunto, falas)` (regex por assunto sobre a fala; "tanto faz", "não", "nenhum" e semelhantes contam como resposta), `ignoradas(anteriores, falas)` e `padrao(assunto)` (texto da instrução). Reaproveita `evidencia.fala_cita` para data, pagamento, parcelas e troca |
| Gravação | `processar_conversa.py::_marcar_perguntas` | Grava `perguntas_anteriores` com os assuntos da resposta enviada (substitui a anterior), junto de `assuntos_perguntados` |
| Entrada | `turno/repeticao.py::antes` (último gancho de entrada, depois de `perguntas.antes`) | Uma nota por assunto ignorado ("O cliente não respondeu à sua pergunta da capacidade. Regra do turno: <padrão>."); liga e desliga `capacidade_ignorada` (desliga quando a ficha tem capacidade). Valor desconhecido de estado antigo é ignorado (`_anteriores`) |
| Saída | `turno/repeticao.py::depois` (antes da `validacao_saida`) | **Spec 054:** não corta mais; só grava `ultima_resposta_ia`. A conferência é o verificador `repeticao.falta` (pergunta ignorada repetida; a nota diz o assunto e manda seguir com o que a loja assumiu), e o evento `pergunta_repetida` deixou de existir. *Antes:* se o texto do modelo traz de novo a pergunta de um assunto ignorado, `_tirar` remove a frase (só remove, nunca escreve). Se o texto ficaria vazio, mantém o original e registra o evento `pergunta_repetida` com os assuntos |
| Padrões | `domain/repeticao.py::_PADRAO` | `CAPACIDADE` (M34): não repete a pergunta com as mesmas palavras, chama `consultar_preco` e explica em uma frase que o valor depende da capacidade, citando as que a loja tem (até o M33: mandava a faixa "a partir de"); `COR` (M34): não repete e, se `consultar_preco` devolver `pedir_cor`, envia o `texto_pronto` (até o M33: não perguntava, só entrava no fechamento); `DATA` (M34): não repete com as mesmas palavras e explica que sem a data o valor não sai e que "ainda não sei" vale (até o M33: seguia sem ela); `ORCAMENTO`: `recomendar_aparelho` sem orçamento (3 opções de entrada; desde o M35 só da marca pedida e as mais em conta só se o cliente falou de preço baixo); `PAGAMENTO`/`PARCELAS`: mostra Pix e o máximo de parcelas; `TROCA`, `ESTADO_USADO` e `RETIRADA`: responde o que o cliente perguntou e segue |

Efeitos em outras peças: `capacidade_ignorada` só registra (desde o M34 não libera mais faixa); `recomendar_aparelho` devolve a sugestão de entrada quando o orçamento foi perguntado e ignorado.

### Troca só no fim, sem frase repetida e mensagens curtas (M27, spec 015)

**Visão leiga:** caso real do dono (2026-12-07, simulador): o cliente quer um iPhone 16 Pro Max 256GB e dá um iPhone 11 256GB na troca. Da capacidade à bateria, **cinco respostas seguidas** repetiram "Pela tabela, seu iPhone 11 256GB vale até R$ 1.050,00 [...] Com a troca, o iPhone 16 Pro Max fica a partir de R$ 3.950,00". A causa era do **código**: a ferramenta devolvia o texto pronto da estimativa a cada chamada e o gancho `preco_pedido` o colava na resposta sempre que a IA não o trazia; nada guardava que já fora dito. Agora a avaliação da troca volta a ser uma **conversa**: perguntas curtas, sem valor; o valor da troca e o preço com a troca saem **uma vez**, quando a avaliação fecha; se o cliente perguntar "quanto vale o meu?" no meio, a IA diz **só o máximo sem avarias**, uma vez, e volta à pergunta. Nenhuma frase com valor ou aviso se repete, e respostas longas chegam em até 3 mensagens curtas. Isso **muda a decisão de 2026-12-05 (spec 010)**.

```mermaid
stateDiagram-v2
    [*] --> Aberta: registrar_usado (modelo + capacidade)
    Aberta --> Aberta: tela, traseira, carcaca ou bateria faltando<br/>estimativa_troca = so maximo_sem_avarias + instrucao (sem texto_pronto)
    Aberta --> FechadaNaoDita: avaliacao_fechada(usado)<br/>estimativa_troca = valor + diferenca + texto_pronto
    FechadaNaoDita --> Dita: gancho preco_pedido envia e grava<br/>estimativa_troca_dita = true
    Dita --> Dita: registrar_usado devolve so valor e diferenca<br/>+ instrucao ja dito, nao repita
```

| Peça | Onde | O que faz |
|---|---|---|
| Troca aberta ou fechada | `ferramentas/usado.py::_estimativa_troca`, `domain/troca.py::avaliacao_fechada`, `maximo_sem_avarias` | Sem modelo e capacidade do usado, ou com avaliação na loja: nenhuma estimativa. **Aberta** (falta tela, traseira, carcaça ou bateria): `{maximo_sem_avarias: "R$ 1.050,00", instrucao}`, **sem** `texto_pronto` e sem `diferenca`; a `instrucao` manda dizer o valor só se o cliente perguntar quanto vale o aparelho, uma vez, como máximo sem avarias, sem o preço com troca, voltando à pergunta pendente. **Fechada e não dita**: `{tipo: "estimado", valor, diferenca, texto_pronto, mensagem}`, o texto de pré-análise + o preço com troca (`_texto_da_diferenca`, agora sem "a partir de") + a próxima pergunta. **Fechada e já dita** (`estado.estimativa_troca_dita`): `{valor, diferenca, instrucao}` sem `texto_pronto` ("não repita nem cole o texto de novo") |
| Estado novo | `estado.py` | `estimativa_troca_dita` e `ultima_resposta_ia` (padrão `False`/`None`; estado antigo lê igual, sem migration) |
| Gancho de preço | `turno/preco_pedido.py::processar` | Só garante a estimativa que tem `texto_pronto` e marca `estimativa_troca_dita` quando ela sai (ver "Preço na hora") |
| Frase repetida | `turno/repeticao.py::_frases_repetidas_do_turno` (dentro de `falta`; spec 054, antes `_sem_frase_repetida` em `depois`), `domain/repeticao.py::frases_repetidas`, `sem_frases` (sem uso em produção desde a 054) | **Spec 054:** vira nota de reescrita ("repete um valor ou o aviso de pré-análise que a mensagem anterior já trazia"), sem corte. *Antes:* tira da resposta as frases (não pergunta) cujos valores `R$` **todos** já estavam na `ultima_resposta_ia` (um valor novo, como a parcela de uma simulação, mantém a frase) ou que, sem valor, repetem o aviso de pré-análise; evento `frase_repetida` com a **quantidade** retirada (`{"frases": n}`). **Não corta** quando o cliente pediu preço ou valor da troca nesta mensagem (`pede_preco`, `TipoPergunta.PRECO`/`VALOR_TROCA`), quando a resposta é mensagem pronta de ferramenta (`aprovacao._e_mensagem_pronta`: o resumo do pedido repete o aviso de propósito) nem quando o turno teve a estimativa final (`registrar_usado` com `texto_pronto`: ela sai uma vez por construção) ou uma consulta de preço bem-sucedida (`consultar_preco`, `calcular_proposta`, `liberar_desconto`: a resposta é a conta que o cliente pediu, mesmo em "simula em 10x" ou "e no débito?", que não contam como pedido de preço). `depois` **sempre** grava a resposta enviada em `ultima_resposta_ia` |
| Pedido de valor antes do fim | `domain/intencoes.py` (`VALOR_TROCA`), `turno/perguntas.py` | A nota do turno manda chamar `registrar_usado` com o que já se sabe e dizer o `maximo_sem_avarias` uma vez; sem modelo e capacidade do usado, perguntá-los; com a avaliação já fechada, repetir o `valor` (ele pediu) |
| Descarte | `processar_conversa.py` (`_Turno`, bloco `restaurado`) | Resposta descartada porque o cliente escreveu durante a geração restaura `ultima_resposta_ia` e `estimativa_troca_dita` ao de antes (nada foi dito), junto da `frase_retorno`; **spec 056:** restaura também `valores_ditos`, e se a abertura já saiu antes do LLM ela continua sendo a `ultima_resposta_ia` (a rodada seguinte não abre de novo) |
| Prompt | `templates/sistema_base.md` | Passo "Troca" reescrito: nenhuma pergunta do usado traz valor; o `texto_pronto` sai uma vez, no fim; antes dele só o `maximo_sem_avarias`, se perguntarem; "dito o valor, não o repita nem o aviso". A regra inviolável de valor da troca ganha "nenhuma frase com valor ou aviso se repete" |

**Preço com a troca, sem juros e desconto da oportunidade (T4).**

| Peça | Onde | O que faz |
|---|---|---|
| `com_troca` | `ferramentas/preco.py::_com_troca`, `_preco_exato` | Com `ficha.tem_troca` verdadeiro e a avaliação fechada, `consultar_preco` calcula o preço sobre `(preço − troca)` (Pix pela regra da loja, cartão pela maior taxa, débito e misto sobre a mesma base) e devolve o bloco `com_troca: {troca, pix, parcelas: {parcelas, valor_parcela, total, limitada_ao_maximo} ou null, troca_cobre_o_aparelho}`. Os campos **de topo** (`preco_pix`, `parcelamento`, `cartao`, `debito`) já vêm com a troca; `preco_pix_sem_troca` guarda o à vista cheio. O `texto_pronto` ganha "com a troca, fica/sai por ..." e "A troca de R$ X já está descontada" (ou "A troca de R$ X cobre o valor do aparelho, então não sobra diferença a pagar"); a `mensagem` manda usar só os valores de `com_troca`. Corrige o caso em que a IA simulou 18x sobre o preço cheio, esquecendo a troca |
| `cartao.sem_juros`, `sem_juros_ate`, `frase_sem_juros` | `ferramentas/preco.py::_sem_juros_em`, `_sem_juros_ate`, `_frase_sem_juros` | `sem_juros` agora vale **para o parcelamento devolvido** (sem repasse de taxa, ou `sem_juros_ate >= 2` e parcelas ≤ `sem_juros_ate`), não mais só `not repassa_taxa`. `sem_juros_ate` = `max_parcelas` se a loja não repassa a taxa, senão o valor configurado. `frase_sem_juros` responde "até quanto sem juros?": "sem juros em até Nx de R$ X; acima disso tem a taxa do cartão" (a parcela sobre a base que o cliente paga); sem parcelamento sem juros (`sem_juros_ate <= 1`), "o cartão de crédito tem a taxa da maquininha; sem juros é no Pix" (ou "Pix ou débito" se o débito não leva taxa); loja que não parcela (`max_parcelas <= 1`): sem frase. Config em [config-loja.md](config-loja.md) |
| `desconto_oportunidade` | `ferramentas/compra.py::_aviso_oportunidade`, `_prazo` | Quando a data registrada **muda** e ativa a oportunidade única (`domain/desconto.oportunidade_unica`, com a regra lida de `ctx.config.obter_preco`) **e** a data anterior da ficha ainda não ativava, `registrar_compra` devolve `desconto_oportunidade: {valor, texto_pronto}` ("Como a compra é pra daqui a mais de 2 semanas, você ganha R$ 100,00 de desconto.") e `mensagem_desconto` (avise NESTA resposta, antes da ficha, uma vez). "Uma vez" = a data já gravada é a memória: sem campo novo no estado |

**Foto pedida (T5).** `enviar_foto` deixou de exigir o item escolhido quando o cliente **pede** a foto ("tem foto do desert?", intenção `FOTO` na mensagem do turno): vale para qualquer SKU do modelo de interesse com o estoque consultado e usa `escolher_foto(exigir_cor=True)`. Com foto: o `proximo_passo` manda dizer em uma frase que mandou e voltar à pergunta pendente. Sem foto da cor: manda dizer que não tem, sem mandar a de outra cor. Prompt: linha "Foto pedida" na etapa de estoque.

**Resposta em até 3 mensagens (T5).**

```mermaid
sequenceDiagram
    participant T as _Turno._responder
    participant Q as quebrar_mensagem
    participant C as Canal
    T->>T: inteira? (audio, texto pronto, ficha de confirmacao desta rodada, sem limite)
    alt inteira
        T->>C: enviar(texto)
    else em partes
        T->>Q: quebrar_mensagem(texto, limite=MENSAGEM_PARTE_LIMITE)
        loop cada parte
            Note over T,C: a partir da 2a parte: digitando(segundos) + dormir(MENSAGEM_PAUSA_S)
            T->>C: enviar(parte) (saida registrada e publicada no painel)
        end
    end
```

| Peça | Onde | O que faz |
|---|---|---|
| Decisão | `processar_conversa.py::_Turno._responder(texto, *, inteira)`, `_resumo_do_pedido(pronta)` | Sai **inteira** a resposta em áudio, o texto montado pelo código (`pronta`: ficha do pedido, proposta, fechamento) e a resposta da rodada em que a ficha de confirmação foi mostrada (`estado.confirmacao["rodada"]`) |
| Envio | `_enviar_texto`, `_pausar_digitando` | `ProcessarConversa(mensagem_parte_limite=None, mensagem_pausa_s=0.0)`: **sem limite** (evals, testes e quem não passa) a resposta sai inteira; com limite, `quebrar_mensagem` e envio em ordem. Entre as partes: `canal.digitando(loja_id, contato, mensagem_pausa_s)` se `isinstance(canal, CanalComDigitando)` (falha do indicador vira `log.warning`) e `relogio.dormir(mensagem_pausa_s)` pela porta de relógio injetável. Falha ao enviar uma parte interrompe as seguintes (a exceção sobe como antes) |
| Composição | `infra/composicao.py::criar_processador` | Liga `settings.mensagem_parte_limite` (300) e `settings.mensagem_pausa_s` (1,5) no worker e no simulador |

**Roteiro da Power com 22 casos (M27).** *(Histórico: o roteiro foi aposentado no M45; o caso virou os casos de passo `roteiro_22_troca_valor_no_fim_t5/t6/t7`, ver a seção Eval.)* Caso novo `troca_valor_no_fim` (`evals/roteiro_power/troca_valor_no_fim.py`): o cliente quer o 16 Pro Max 256GB e dá o iPhone 11 256GB, respondendo uma pergunta por vez; esperado: nenhum valor da troca até a bateria, o valor e o preço com troca uma vez na resposta da bateria e nenhuma repetição na data e no pagamento. Checagens novas em `roteiro_power/_comum.py`: `valor_da_troca_so_no_fim` e `valor_da_troca_uma_vez` (sobre `_analisa_troca`: um cliente que pede preço ou valor do usado libera o valor naquela resposta e a ficha da proposta pode repeti-lo) e o helper `fala_com_texto_da_troca`. `valor_ate_2a_resposta` só exige o valor da troca quando a avaliação fechou, e `fala_com_estimativa` usa a `proxima_pergunta` quando a estimativa não tem `texto_pronto`. O caso `giria_troca` perdeu a checagem `estimativa_dita_como_pre_analise` e ganhou `valor_da_troca_so_no_fim`; a rubrica dele agora é "valor do aparelho cedo, troca só no fim". `MOTIVO_POR_CASO` (`domain/perfil_atendimento.py`) ganhou `troca_valor_no_fim` e reescreveu `giria_troca`; o caso roda também nos 4 perfis do modo fake.

### Toda resposta puxa o próximo passo (gancho `pergunta_final`, M28, spec 016)

> **Superado pela spec 052.** O gancho `pergunta_final` e o evento `pergunta_acrescentada` **foram removidos**: o código não acrescenta mais a pergunta no fim. O que continua valendo da regra (toda resposta puxa o próximo item, menos vendedor chamado, acordo, despedida e ficha completa) agora é o `decidir` de `domain/proximo_passo.py` com o verificador `turno/objetivo.py::falta`, que pede à IA a reescrita e **nunca cola**. As frases prontas de `pergunta_pendente.py` viraram a pergunta-modelo do objetivo, e `proxima_pergunta`/`proxima_pendencia` saíram. O texto abaixo é histórico. Ver "Próximo passo único: uma pergunta por turno (spec 052)".

**Visão leiga:** caso real do dono (2026-12-07, simulador): no meio da avaliação do aparelho usado, o cliente pediu o preço do iPhone 16. A IA respondeu **só o preço** e parou; a pergunta da carcaça só veio na mensagem seguinte, e o cliente ficou sem saber o que fazer. O prompt já mandava terminar com uma pergunta, mas quem **garante** é o código (regra 1): se a resposta saiu sem pergunta e ainda falta algo na ficha, o código acrescenta no fim a pergunta do próximo item que falta. Junto veio uma decisão do dono (2026-12-08): o código **nunca mais muda a ordem** da pergunta dentro do texto (saiu a correção `pergunta_no_fim`); a IA pergunta a saúde da bateria e **depois** diz onde conferir.

```mermaid
flowchart TD
    A["texto da IA (depois de retorno)"] --> B{"vazio, ja tem pergunta de verdade,<br/>vendedor chamado, acordo fechado,<br/>despedida do cliente?"}
    B -- sim --> Z["texto intacto"]
    B -- nao --> C["pular = pendencias cujo assunto o cliente ignorou neste turno"]
    C --> D{"proxima_pendencia(ficha, pular)"}
    D -- nenhuma --> Z
    D -- uma --> E["pergunta_da_pendencia(pendencia, formas_aceitas)"]
    E --> F["texto + espaco (ou 2 quebras de linha) + frase<br/>evento pergunta_acrescentada"]
    F --> G["validacao_saida (M29: sem lista colada)"]
```

| Peça | Onde | O que faz |
|---|---|---|
| Frases e escolha | `app/domain/pergunta_pendente.py` | `pergunta_da_pendencia(p, *, formas_aceitas, ficha)` (frase pronta, neutra: serve a "você" e a "o senhor"; `None` para `PAGAMENTO_BANDEIRA`, que está em `NUNCA_PERGUNTADAS`; `ESTOQUE_CONFIRMADO` com a cor já dada ou "tanto faz" vira "Qual dessas opções prefere?"), `proxima_pergunta(ficha, pular, formas_aceitas)`, `proxima_pendencia(ficha, pular)` e `e_despedida(falas)`; ver [dominio.md](dominio.md#27-perguntas-prontas-das-pendencias-e-despedida-pergunta_pendentepy-m28) |
| Gancho | `turno/pergunta_final.py::processar` | Não acrescenta com: texto vazio, `tem_pergunta(texto)` (`?` seguido de espaço ou fim; o `?` de uma URL não conta), `estado.handoff_solicitado`, `estado.acordo` preenchido, `chamar_vendedor` ou `fechar_acordo` na rodada **sem erro** (`_encerrou_a_rodada`), `e_despedida(ctx.textos)` ou nenhuma pendência a perguntar. Une com um espaço (texto de uma linha) ou duas quebras de linha (texto com quebra) |
| Assunto ignorado | `_ASSUNTO_DA_PENDENCIA`, `_assuntos_ignorados` | Mapa pendência → `AssuntoPergunta` (capacidade, cor, troca, estado do usado, data, pagamento, parcelas). Se o cliente ignorou o assunto (`domain/repeticao.ignoradas` sobre `estado.perguntas_anteriores` e as falas do turno), a pendência é pulada e o gancho pergunta a seguinte; valor desconhecido em `perguntas_anteriores` (estado antigo) é descartado |
| Formas de pagamento | `ContextoTurno.formas_aceitas`, `_Turno._formas_aceitas` (`processar_conversa.py`) | Rótulos das formas que a loja aceita, lidos a cada turno (`rotulos_ao_cliente`); a pergunta de pagamento lista só estas ("Como prefere pagar: Pix ou cartão de crédito?"; com uma só forma: "A loja aceita apenas Pix: tudo bem pagar assim?"; sem formas, "Como prefere pagar?") |
| Ordem | `turno/__init__.py::ganchos_padrao` | Depois de `retorno`, antes de `validacao_saida` (M29: a correção `escolha_sem_opcoes` saiu; sem a lista colada, a frase pronta vai sem as opções, e é por isso que a IA reescreve antes: ver "Fala natural (M29, spec 017)") |
| Preço no meio da avaliação | `ferramentas/preco.py::_pergunta_final` | Com tela, traseira, carcaça ou bateria do usado ainda pendentes (`pendencias(ficha)` filtrada por `_AVALIACAO_DO_USADO`), o `texto_pronto` do preço termina com a frase pronta da primeira pendência do usado, em vez da pergunta da cor, da troca ou do pagamento (spec 037; antes, da data ou da simulação). Sem pendência do usado, a pergunta é a do fim do preço (ver "Conversa direta (spec 037)") |
| Prompt | `templates/sistema_base.md`, `prompt.py::_PERGUNTAS` | A regra "toda mensagem termina com UMA pergunta" agora é "sobre o próximo item que falta para fechar o acordo" e lista as exceções (vendedor, acordo fechado, despedida, ficha completa). A pendência `USADO_BATERIA` e o passo da troca mandam perguntar a saúde da bateria e, **depois da pergunta**, dizer onde conferir (Ajustes > Bateria > Saúde da Bateria) ou pedir o print |

O gancho não muda o estado da ficha: só acrescenta texto e grava o evento `pergunta_acrescentada` com `{"pendencia": "<nome do Enum>"}` (aparece no Raio-X do turno). As frases prontas de cada pendência (ex.: `USADO_BATERIA`: "Qual é a saúde da bateria? Você confere em Ajustes > Bateria > Saúde da Bateria.") estão em `_FRASES` no domínio; `PAGAMENTO_TIPO` é montada na hora com as formas da loja.

### Fala natural: estilo da IA, cores certas e reescrita (M29, spec 017)

**Visão leiga:** caso real do dono (2026-12-08, conversa de teste): o cliente disse "nada de preto" e perguntou "tem rosa ou azul?", e a IA separou o iPhone 15 Plus **preto**, elogiando "a cor black é muito bonita". Além disso, "Boa escolha!" abria quase toda mensagem, a lista de opções era colada pelo código no topo (de outra busca, sem o nome do aparelho) e "o vendedor confirma na loja" saía duas vezes. A causa comum era o código colar frases prontas na fala da IA. Decisão do dono: o que é **estilo** volta para o prompt (a IA fala com as próprias palavras); o que é **regra de negócio ou segurança** continua garantido pelo código, mas agora o código primeiro **pede à IA que reescreva** e só cola a frase pronta se a segunda versão ainda falhar. Analogia: antes, o gerente escrevia por cima do texto da vendedora; agora ele devolve o rascunho com um bilhete ("faltou dizer o valor") e só escreve ele mesmo se ela ainda errar.

```mermaid
flowchart TD
    A["fala do cliente"] --> B["registro (entrada): cores_da_fala grava estado.cores_recusadas"]
    B --> C["IA chama consultar_estoque(cores=[...])"]
    C --> D["ferramenta tira as cores recusadas,<br/>devolve cor em português e rotulo,<br/>aviso de bateria só 1x por sku"]
    D --> E["IA escreve: explicação, lista com o rotulo, pergunta"]
    E --> F["_limpar: sem_repeticao"]
    F --> G{"verificadores<br/>(preco_pedido.falta, cor_mais_barata.falta, objetivo.falta)"}
    G -- tudo certo --> H["ganchos de saída (spec 054): preco_pedido, ameaca,<br/>cor_mais_barata, repeticao.depois, validacao_saida"]
    G -- faltou algo, 1a vez --> I["rascunho + nota [Sistema] só na memória da rodada;<br/>evento reescrita_pedida; LLM chamado de novo"]
    I --> F
    I -- falha do LLM --> H
    H --> J["envio; frase pronta só se a 2a versão ainda faltar"]
```

**O que saiu do código** (agora é do prompt, seção "Estilo da conversa" de `templates/sistema_base.md`): o elogio da escolha (`turno/aprovacao.py`, `domain/elogio.py`), a apresentação (`turno/apresentacao.py`), a lista de opções colada (correção `escolha_sem_opcoes` do `validar_saida`) e a linha do FAQ (`perguntas.depois`). O prompt manda: elogiar **uma vez por aparelho**, com palavras variadas, ligado a algo verdadeiro, citar a cor só se for a que o cliente pediu, nunca elogiar na mesma mensagem de notícia ruim nem com a mesma fórmula de abertura em mensagens seguidas; apresentar-se na primeira resposta; listar na ordem **explicação, lista (um `rotulo` por linha, "• "), pergunta**; só falar de bateria sem dado quando a ferramenta mandar. Os textos de `prompt.py::_PERGUNTAS` e `_pergunta` também passaram a dizer essa ordem. O teto de tamanho do prefixo ganhou `EXTRA_M29_CARACTERES = 900` e `EXTRA_M29_PALAVRAS = 200` em `tests/unit/agente/test_prompt_metodo.py`.

**Frase proibida: apagada, não trocada** (`texto_resposta._apagar_frases`, usada por `validar_saida`). Falha técnica, termo proibido e chave Pix fora do fechamento: a frase ruim sai e **nada é colado**; a frase fixa (`FRASE_FALHA`, `FRASE_NEUTRA`, `FRASE_PIX_NEUTRA`) só entra se o texto ficar vazio. A linha que fica sem frase some junto. `MAX_OPCOES_ACRESCENTADAS`, `Opcao` e `ESCOLHA_SEM_OPCOES` foram removidos de `texto_resposta.py` (e `_opcoes_de_estoque` de `validacao_saida.py`).

| Peça | Onde | O que faz |
|---|---|---|
| Cores da fala | `app/domain/cores.py::cores_da_fala` | Lê, sem IA, as famílias de cor **pedidas** ("tem rosa ou azul?") e **recusadas** ("nada de preto", "sem preto", "não quero preto", "menos preto", "preto não"; "tem azul não?" é pergunta, não recusa). Ver [dominio.md](dominio.md#28-cores-pedidas-recusadas-e-em-português-corespy-m29) |
| Cor em português | `cores.py::familia_da_cor`, `cor_ao_cliente` | Pink → rosa, Black → preto, Blue → azul; nome próprio (Desert Titanium, Sierra Blue) fica igual |
| Gravar a recusa | `turno/registro.py::_cores_recusadas` | A cada fala do cliente, em ordem: tira de `estado.cores_recusadas` as cores que ele pediu de novo e acrescenta as recusadas. Vale a conversa toda |
| Busca | `ferramentas/estoque.py::_consultar_estoque`, `_cores_da_entrada`, `_recusada`, `_so_cor_recusada` | Aceita `cor` e `cores` juntas; descarta cor recusada **mesmo que a IA a peça**; várias cores pedidas limpam a cor da ficha (ainda não há escolhida); se só existem unidades da cor recusada (no modelo ou na capacidade), devolve `so_cor_recusada: true` e a `instrucao` (no singular com uma cor recusada e no plural com várias: "cores que o cliente disse que não quer"; #325) |
| Rótulo | `ferramentas/estoque.py::_rotulo` | `"<modelo> <capacidade> <cor em português> (<condição>[, bateria N%])"`, a IA o usa como nome da opção na lista |
| Bateria uma vez | `estoque.py` (`_filtrar_bateria_minima`, `_sem_repetir`), `estado.bateria_avisada` | `instrucao_bateria` e o aviso dos "sem dado" só para sku fora de `bateria_avisada`; `consultar_estoque` e `confirmar_item` acrescentam os skus avisados |
| Verificadores | `turno/tipos.py::Verificador`, `GanchosTurno.verificadores` | Funções puras (`falta(ctx, estado, texto, resultados) -> nota \| None`) com as mesmas condições do gancho de saída irmão: `preco_pedido.falta` ("o cliente precisa ver o valor... sem mudar nenhum número: ..."; desde a spec 065 o valor vem do `preco_pix` e do `cartao.valor_parcela` da ferramenta) e `valores.falta` (spec 065: valor em R$ sem origem) `cor_mais_barata.falta` (M34: "o cliente achou caro ou pediu desconto e o mesmo aparelho sai por menos em outra cor...") e `pergunta_final.falta` ("termine com uma única pergunta sobre: ...") *(Spec 052: `pergunta_final.falta` virou `objetivo.falta`, que cobra o passo do objetivo do turno; o gancho `pergunta_final` e o fallback que colava a pergunta saíram.)* |
| Reescrita | `processar_conversa.py::_Turno._pedir_reescrita`, `_entregar`, `_limpar` | Ver abaixo |
| Eventos | `saida_corrigida` com `{"tipo": ...}` | `troca_presumida`, `pergunta_repetida`, `frase_repetida`, `frase_retorno`, `uma_pergunta`, `linha_repetida`, `preco_acrescentado` (**removido na spec 059**: o gancho não cola mais; todo gancho que mexe no texto grava; **desde a spec 054** `troca_presumida`, `pergunta_repetida`, `frase_repetida` e `frase_retorno` não existem mais, porque esses ganchos não mexem no texto, e quem fica é `preco_acrescentado`, o `vendedor` da `ameaca` e os de `validar_saida`); os tipos de `validar_saida` já existiam; M35: `negou_estoque` (a `validacao_saida` tirou "não temos <modelo>" de modelo que o estoque tem); spec 029: `promessa` (de `validar_saida`) e `garantia_divergente` (da `validacao_saida`); spec 063: `lacuna` (de `validar_saida`: frase com `[...]` apagada); spec 065: `valor_sem_origem` (do gancho `turno/valores.py`: o valor em R$ sem origem virou a `frase_reserva` ou saiu com a frase); `pergunta_acrescentada` continua *(removido na spec 052, junto do gancho; o tipo `uma_pergunta` também saiu, com o corte)*. Novo: `reescrita_pedida` com `{"faltas": ["preco_pedido", "pergunta_final"]}` (nome do módulo do verificador). `repeticao.depois` mantém os eventos antigos (`pergunta_repetida`, `frase_repetida`) além do `saida_corrigida` |

**Regras da reescrita** (`_Turno._conversar`):
- Só quando o texto final **não** é mensagem pronta de ferramenta (`e_mensagem_pronta`), ainda não houve reescrita na rodada (`_reescreveu`) e sobra iteração (`volta + 1 < max_iteracoes`); conta no `max_iteracoes`.
- O rascunho (`assistant`) e a nota (`user`, prefixo `[Sistema] Antes de enviar, ajuste a sua resposta: ...`) entram **só no histórico em memória** da rodada (`self._historico`), nunca na transcrição: a próxima rodada não vê a versão rejeitada e a ordem `user`/`assistant` persistida continua válida.
- A reescrita pode chamar ferramentas (os resultados entram na transcrição como sempre). A segunda versão passa pelos mesmos ganchos de hoje: se ainda faltar o preço, o `preco_pedido` cola a frase pronta (fallback); **desde a spec 052 a pergunta não é mais colada** (sai como a IA escreveu, com o evento `objetivo_nao_cumprido`); **desde a spec 054** o fallback do preço era só a rede mínima (acrescenta a frase do valor antes da pergunta; **removida na spec 059**: o valor que sobra em falta sai como a IA escreveu, com `conferencia_nao_cumprida`) e o que o código cortava (troca presumida, repetição) virou verificador: o que ainda falhar sai e grava `conferencia_nao_cumprida`.
- Falha do LLM na reescrita (`ErroLLM`) ou reescrita vazia: vale o rascunho (`self._rascunho`), que segue pelos ganchos; a conversa não trava nem transfere. Se a reescrita chama ferramenta e as voltas acabam, também vale o rascunho (o evento `limite_iteracoes` é gravado, mas não sai `MENSAGEM_LIMITE`).
- Falha de um verificador só vira log e ele é ignorado.
- **Eval:** `evals/ambiente.py::montar_ambiente(reescrita=None)` desliga os verificadores com o `FakeLLM` roteirizado (as respostas fixas não têm 2ª versão: uma chamada a mais consumiria a do turno seguinte) e os liga com a LLM real; `scripts/conversar.py` passa `reescrita=False` para o `EcoLLM`. Os casos do roteiro da Power (`acordo_pergunta`, `palavrao_preco`, `paralelas`; hoje casos de passo) passaram a trazer a apresentação e a resposta do FAQ **no texto da IA**, porque o código não cola mais; a checagem `apresentacao_na_primeira_resposta` (`evals/metodo_vendas.py`) fica "não aplicável" quando a 1ª resposta é a ficha pronta do sistema.

**Custo e observabilidade:** a reescrita é uma chamada extra de LLM só nos turnos com falha; `reescrita_pedida` e o `llm_uso` da rodada mostram a frequência. Como a conversa da IA mudou, o CD roda o roteiro real da Power no deploy (teto de US$ 0,70; reprovado só avisa).

### Preço por capacidade, data, condição e cor (M34, spec 023)

> **Ajustado pela spec 037:** a ordem das etapas agora é capacidade, condição, cor e data, os **dois preços** (`dois_precos`, `DoisPrecos`) saíram (sem a condição o código pergunta "novo ou seminovo?"; "tanto faz" assume a mais cara) e o preço termina na pergunta da troca. O texto, o diagrama e as tabelas abaixo já refletem isso; o que era a regra da spec 023 está em [Conversa direta (spec 037)](#conversa-direta-spec-037).

**Visão leiga:** na rodada 4 de testes (2026-12-09) a maior causa de falha foi o preço preso atrás de perguntas: o cliente pedia o valor, a IA perguntava a cor, depois "novo ou seminovo" e respondia "a partir de R$ X"; em um caso foram 4 mensagens sem preço, em outro a IA disse "depende da cor" com todas as cores no mesmo preço. Agora o código segue uma regra só, a mesma para todo cliente: **o preço não sai sem a capacidade e sem a data da compra** (por mais que o cliente peça; "ainda não sei" conta como resposta). Com isso respondido (a condição também entrou na fila, spec 037: sem ela o código pergunta "novo ou seminovo?"), a **cor** só segura o valor quando as cores têm preços diferentes (a IA mostra a lista, insiste uma vez e, se o cliente continuar sem escolher, sai o valor da cor mais cara, dizendo a cor). Cores no mesmo preço: o valor sai na hora. Depois de ver o preço, se o cliente acha caro, diz que vai pensar ou pede desconto e **existe a mesma opção em outra cor mais barata**, a IA oferece essa cor antes de qualquer degrau de desconto, uma vez por aparelho. A lista de cores passou a ter **todas as cores**, uma por linha, com a primeira letra maiúscula (acabou o "no máximo 3, quer ver as outras?"). Quem decide tudo isso é o domínio; a IA só repete o `texto_pronto`.

```mermaid
flowchart TD
    A["consultar_preco(modelo, capacidade, condicao)"] --> B["itens do modelo em estoque, filtrados por orçamento"]
    B --> C{"capacidade?<br/>(mais de uma em estoque e não dita)"}
    C -- "falta, sem 'tanto faz'" --> F1["bloqueado: pergunta a capacidade, sem valores"]
    C -- "tanto faz" --> C2["assume a mais cara (assumida)"]
    C -- "ok" --> D{"condição?<br/>(novo e seminovo em estoque, não dita)"}
    C2 --> D
    D -- "falta, sem 'tanto faz'" --> F3["bloqueado: pergunta novo ou seminovo, sem valores"]
    D -- "tanto faz" --> D2["assume a mais cara (assumida)"]
    D -- "ok, ou só há uma" --> H{"cor escolhida existe?"}
    D2 --> H
    H -- "sim" --> T{"data da compra respondida?<br/>(ficha, ou 'ainda não sei')"}
    H -- "não" --> I{"cores com preços diferentes?"}
    I -- "não (ou uma cor só)" --> T
    I -- "sim" --> J{"vezes_cor_pedida"}
    J -- "0" --> K1["pedir_cor: lista + 'o valor muda conforme a cor'"]
    J -- "1, sem 'tanto faz'" --> K2["pedir_cor com insistência"]
    J -- "2+, ou 1 com 'tanto faz'" --> Q["cor mais cara, citando a cor"]
    Q --> T
    T -- "não" --> F2["bloqueado: pergunta a data, sem valores"]
    T -- "sim" --> P["preco + pergunta da troca (ou do pagamento)"]
    P --> R["grava preco_mostrado no estado"]
```

```mermaid
sequenceDiagram
    participant C as Cliente
    participant IA as Modelo
    participant FP as consultar_preco
    participant ST as EstadoAtendimento
    participant H as cor_mais_barata (gancho)
    participant LD as liberar_desconto
    C->>IA: "quanto é o iPhone 15 128GB novo? compro hoje"
    IA->>FP: consultar_preco
    FP->>ST: preco_mostrado = {sku, preco_pix} (cor mais cara)
    FP-->>IA: status preco + texto_pronto
    C->>IA: "achei caro"
    alt a IA chama liberar_desconto(mais_desconto)
        IA->>LD: pedido
        LD->>ST: oferta_cor_barata_feita += chave
        LD-->>IA: cor_mais_barata_oferecida + texto_pronto (no lugar do degrau)
    else a IA só responde
        IA-->>H: texto sem a oferta
        H->>H: mostra_desinteresse + cor_mais_barata do preco_mostrado
        H->>ST: oferta_cor_barata_feita += chave
        H-->>C: texto da IA + "Na cor Rosa ele sai por R$ ... à vista."
    end
```

**Domínio (puro, sem IO; ver [dominio.md](dominio.md#29-preço-por-capacidade-data-condição-e-cor-preco_aparelhopy-coresspy-desinteressepy-m34)).**

| Peça | Onde | O que faz |
|---|---|---|
| `decidir_preco(itens, *, capacidade, condicao, cor, data_respondida, sem_preferencia, vezes_cor_pedida)` | `domain/preco_aparelho.py` | Devolve `FaltaDado("capacidade" \| "condicao" \| "data")` (spec 050: também `"uso"`, com `perguntar_uso=True`, antes de tudo), `PedirCor(cores, insistencia)` ou `PrecoExato(item, cor_assumida, perguntar_cor, assumidas)`, na ordem capacidade, condição, cor, data (spec 037; na spec 023 era capacidade, data, condição, cor, com `DoisPrecos`, que saiu). `sem_preferencia` (conjunto de `CampoPreferencia`) substitui `cor_sem_preferencia`. Substitui `liberar_preco_aparelho` e `PEDIDOS_PARA_LIBERAR` (removidos) |
| `lista_de_cores`, `formatar_lista_cores`, `cor_mais_barata` | `domain/cores.py` | Todas as cores sem repetir (mais unidades primeiro, primeira letra maiúscula), a lista `- Preto\n- Azul`, e o item mais barato do mesmo modelo, capacidade e condição em outra cor |
| `mostra_desinteresse(texto)` | `domain/desinteresse.py` (novo) | "caro", "salgado", "puxado", "vou pensar", "não compensa", "fora do orçamento", "tem desconto?", "faz por menos" etc.; nega com "não achei caro"; "caro amigo" é tratamento |
| `CampoPreferencia.DATA_COMPRA` e `sem_preferencia_em(..., DATA_COMPRA)` | `domain/preferencia.py` | "Ainda não sei" para a data (`_NAO_SEI_A_DATA`: "não sei", "não tenho data/previsão", "sem data/previsão", "não decidi") |
| `podem_ser_perguntados_de_novo(ignorados, falas)` | `domain/repeticao.py` | Quando o cliente pede preço, as ignoradas que travam o preço **podem** ser perguntadas de novo; desde a spec 037 só a **data** trava (capacidade, condição e cor ignoradas viram "sem preferência") |

**Ferramenta `consultar_preco` (`ferramentas/preco.py`).** O `status` da saída:

| `status` | Quando | O que traz | Estado |
|---|---|---|---|
| `bloqueado` | Falta capacidade, condição ou data | `bloqueado: true`, `faltam` (`["capacidade"]`, `["condicao"]` ou `["data"]`), o `passo` (`USO`, `CAPACIDADE`, `CONDICAO` ou `DATA`, com `motivo=preco`), cuja pergunta-modelo **já leva a justificativa** e termina em "?" ("Para te passar o valor certinho, você prefere o novo ou o seminovo?"; "Pra" no tom leve; spec 037; **spec 052:** a pergunta vem do objetivo do turno, não mais de `proxima_pergunta`), `mensagem` sem valores nem faixa | Não muda (só grava "ainda não sei" dito agora) |
| `pedir_cor` | Cores com preços diferentes e cor não escolhida (ou cor pedida que não existe) | `cores`, `insistencia`, `texto_pronto` com a lista inteira e **nenhum valor** | `vezes_cor_pedida` +1 |
| `preco` | Cor escolhida, cores no mesmo preço, uma cor só, item confirmado, ou a mais cara depois da insistência | A saída de sempre (`preco_pix`, `parcelamento`, `cartao`, `debito`, `com_troca`...) e `texto_pronto`; a cor só é citada se foi escolhida, assumida ou é a única (`_citar_cor`), e em português. Com capacidade ou condição assumida pela mais cara, `assumida` (meia frase) e o `texto_pronto` já a inclui | Grava `preco_mostrado` |

A pergunta final do `texto_pronto` de `preco` (spec 037: ordem avaliação do usado pendente, cor, **troca**, pagamento) está em "Conversa direta (spec 037)"; na spec 023 era sempre "Você prefere pagar à vista ou quer que eu faça uma simulação?". A saída `faixa`, o campo `a_partir_de` e o status `dois_precos` **não existem mais**.

**Peças do turno.**

| Peça | Onde | O que faz |
|---|---|---|
| Nota do pedido de preço | `turno/pedidos_preco.py` | `pedidos_de_preco` virou **só métrica**; a nota é uma só: "chame `consultar_preco` e envie o `texto_pronto`; sem capacidade, sem a condição ou sem a data ela devolve o que falta (spec 052: o passo, sem a pergunta pronta), por mais que ele peça de novo" (**spec 059:** no 2º pedido a nota manda o valor sair agora; ver "Momento do preço sem colagem e opção única (spec 059)") |
| Gancho `cor_mais_barata` | `turno/cor_mais_barata.py::processar`, `falta` | Ver o diagrama. Age quando algum texto do cliente no turno `mostra_desinteresse`, o estado tem `preco_mostrado` e `oferta_da_cor_barata` acha uma cor mais barata do mesmo aparelho ainda não oferecida; o valor sai da mesma conta do preço à vista (`ferramentas/preco.py::_a_vista`). Mesmo desenho do `preco_pedido`: `falta` pede à IA que reescreva dizendo o valor com as palavras dela; se faltar, `processar` cola o `texto_pronto` ("Na cor Rosa ele sai por *R$ ...* à vista.") antes da pergunta final. Não age em mensagem pronta de ferramenta. Evento `cor_mais_barata_oferecida` (`sku`, `cor`, `chave`) |
| `liberar_desconto` | `ferramentas/negociacao.py` | Só para `mais_desconto`, antes de qualquer degrau, chama `oferta_da_cor_barata`; havendo oferta, devolve-a e **não** dá desconto nesse turno. Nesse caso o gancho só garante que o `texto_pronto` esteja na resposta (já está marcada como feita) |
| Perguntas ignoradas | `turno/repeticao.py`, `turno/objetivo.py` (era `pergunta_final.py` até a spec 052) | `podem_ser_perguntados_de_novo` tira a data (spec 037: só ela; antes, capacidade e data) da lista de "ignoradas" quando o cliente pede preço; `repeticao.depois` também não corta a insistência de `pedir_cor` (a cor sai de `ignorados` se o turno teve `pedir_cor`) |
| Ordem dos ganchos | `turno/__init__.py` | **Spec 029:** `falha_consulta` passa a ser o 1º gancho de saída (nove; os demais descem uma posição; a tabela de `turno/__init__.py` é a referência); não é verificador. Antes disso: `cor_mais_barata` é o 2º gancho de saída (depois de `preco_pedido`, antes de `troca_presumida`); `cor_mais_barata.falta` é o 2º verificador. **Desde o M35** o `ameaca` entra entre os dois (`cor_mais_barata` passa a 3º gancho e a 3º verificador). **Spec 028:** `desconto_pedido` é só de entrada (6º) e verificador (3º, entre `ameaca.falta` e `cor_mais_barata.falta`) |
| Cores no estoque | `ferramentas/estoque.py::_etapa_cores` | A etapa `cores` devolve **todas** as cores da capacidade e o `texto_pronto` ("- Preto\n- Azul\nQual cor você prefere?"). Cor pedida que não existe: "Não temos rosa nessa versão, mas temos:" + a lista. `_MAX_OPCOES = 3` vale só para capacidades e itens finais |
| Prompt | `templates/sistema_base.md` | Cores: "as cores saem todas, no `texto_pronto`"; preço: "o valor só sai com capacidade e data da compra respondidas ('ainda não sei' vale; a data vem antes do preço)" (reescrito na spec 037: ver "Conversa direta"), `bloqueado` sem valores nem "a partir de", `pedir_cor` enviado como está (o `dois_precos` saiu), e `cor_mais_barata_oferecida` enviada sem citar desconto. Os snapshots de prompt e de definições (`registrar_interesse` não aceita `data_compra` em `sem_preferencia`; o código detecta a data na fala) foram regerados |
| Roteiro da Power (removido no M45; os casos viraram `evals/passo/casos/roteiro_*`) | `backend/evals/roteiro_power/{formal,giria_troca,palavrao_preco,parcelamento}.py` | O cliente agora diz "hoje" na 1ª fala e o roteiro fake chama `registrar_compra` antes de `consultar_preco` (a data é pré-requisito do preço); a pergunta final esperada passou a ser a de pagamento |

**Estado.** Quatro campos novos (`vezes_cor_pedida`, `cor_pedida_para`, `preco_mostrado`, `oferta_cor_barata_feita`), todos com padrão na leitura: sem migration (JSON de `fichas.dados`). `capacidade_ignorada` e `pedidos_de_preco` continuam sendo gravados e lidos, mas **não liberam mais nada**.

### Negociação e preço seguro (M35, spec 024)

**Visão leiga:** na rodada 4 de testes (2026-12-09) a IA errou de seis jeitos na hora de negociar, todos eram decisão que devia ser do código. Agora: (1) o cliente pediu desconto e o preço do aparelho já foi mostrado? O degrau sai **na hora**, sem esperar a ficha (antes ela respondia "vejo quando a ficha estiver pronta" cinco vezes seguidas). (2) O cliente disse "na outra loja está R$ 4.999" e o nosso já custava R$ 3.600? A IA diz que o nosso já sai por menos, em vez de oferecer desconto. Se o concorrente for mais barato de verdade, o código libera degraus até cobrir; se passar do teto, o vendedor entra. (3) O cliente escreveu "se não der desconto eu vou embora"? O código garante a contraproposta e proíbe pergunta de cadastro na resposta. (4) A troca nunca vale mais do que o preço do mesmo aparelho na loja (um usado de tabela R$ 4.100 contra um aparelho de R$ 3.500 passou a valer R$ 3.500). (5) Parcela com troca e parcela sem troca saem cada uma com o próprio preço (a parcela de um valor tinha sido colada no outro). (6) A IA não pode dizer "não temos iPhone 13 nem 14" se temos, e quem pede "um iPhone bom" não recebe a oferta de um Motorola.

```mermaid
flowchart TD
    A["Cliente fala de preço"] --> B{"O que ele disse?"}
    B -- "pede desconto" --> C["liberar_desconto(mais_desconto)"]
    B -- "cita valor da outra loja" --> D["comparar_concorrente(valor)"]
    B -- "ameaça ir embora" --> E["gancho ameaca"]
    E --> C
    C --> F{"preço mostrado?<br/>ficha no ar?"}
    F -- "sem preço mostrado" --> G["anota desconto_pedido_antes<br/>(a 1ª ficha traz o degrau)"]
    F -- "preço mostrado, sem ficha" --> H["degrau na hora<br/>texto_pronto"]
    F -- "ficha no ar" --> I["degrau + ficha refeita"]
    D --> J{"decidir_concorrente"}
    J -- "nosso menor" --> K["nosso_menor: sem desconto"]
    J -- "cobre" --> H
    J -- "não cobre / suspeito / teto dado" --> L["vendedor"]
    H --> M{"passou do teto?"}
    M -- "sim" --> L
```

> **Superado em parte pela spec 028:** com a ficha no ar o desconto (no diagrama, "degrau + ficha refeita") **não refaz mais a ficha**: sai só a frase com o valor novo e a ficha final vem no aceite. Ver a seção M38 abaixo.

**Teto em % do preço.** `PoliticaDesconto.teto_pct` (config `regras_preco.desconto_teto_pct`, ver [config-loja.md](config-loja.md) e [database.md](../database.md)) vale no lugar do teto em reais quando preenchido. Sobre **qual preço** incide: `negociacao.py::preco_para_o_teto` usa o `preco_mostrado.preco_pix` (spec 023) antes da ficha e, com a ficha no ar, o preço do item confirmado lido do estoque (`estoque.obter`), caindo para o `preco_mostrado` se o estoque falhar; sem nenhum dos dois, `None` e vale o teto em reais. A proposta (`proposta.py`) usa o `item.preco_pix`: `desconto_total(preco=)` e `pode_negociar_mais` passam por `teto_para`. A conta do "sai por R$ Y à vista" é a mesma da proposta (`a_vista_com_desconto`: `calcular_pagamento` Pix com o desconto, sem troca).

**`comparar_concorrente` (`ferramentas/concorrente.py`).** A IA só extrai o número citado; a decisão é do domínio. Sempre compara com o **nosso Pix à vista sem desconto negociado** (a `forma` citada pelo cliente não muda a conta). Passagem ao vendedor grava `negociacao` com `texto: "concorrente: R$ ..."` e `motivo_handoff = "negociacao"` (mesma `passar_negociacao` de `liberar_desconto`). Quando `cobre=False` o `texto_pronto` oferece o que o teto alcança **e** a IA também avisa do vendedor. A tech-spec previa o evento `concorrente_comparado`; **não existe** (ferramentas não emitem evento próprio, o valor fica no `ferramenta` do rastro).

**Gancho `ameaca` (`turno/ameaca.py`).** Só age com `estado.preco_mostrado` e sem `handoff_solicitado`, e quando alguma fala do turno passa em `ameaca_ir_embora`. Três camadas, no mesmo desenho do `preco_pedido`:

| Camada | O que faz |
|---|---|
| `antes` (7º gancho de entrada) | Nota ao LLM: chame `liberar_desconto(mais_desconto)` e responda com a contraproposta. **Spec 052:** a nota deixou de proibir a pergunta de cadastro; quem proíbe é o candidato `NENHUM` (motivo `AMEACA`) que o gancho devolve, e o verificador `objetivo.falta` pede a reescrita se a resposta tiver pergunta |
| `falta` (verificador, 2º) | Se a rodada terminou sem `liberar_desconto`, `comparar_concorrente` nem `chamar_vendedor` com sucesso, e o texto não é mensagem pronta, a IA reescreve chamando a ferramenta. **Spec 080:** `_resolvida` não conta o `chamar_vendedor` que só avisou o atendente (`conversa_segue_com_voce`, o pedido fora de celular) nem a chamada `repetida` |
| `processar` (2º gancho de saída, último recurso) | **Spec 054:** o código **não escreve mais a contraproposta**: sem `liberar_desconto`/`comparar_concorrente`/`chamar_vendedor` nem depois da reescrita, o texto vira o aviso fixo de passagem ao vendedor (`aviso_de_handoff(MOTIVO_NEGOCIACAO)`), o estado marca `handoff_solicitado` com motivo `negociacao` e o turno chama o vendedor ao fim da rodada; grava `handoff` e `saida_corrigida` `vendedor`. Mesmas condições de antes (preço mostrado, sem ficha no ar, ferramenta não resolveu). *Texto de antes:* o próprio código roda `contraproposta` (`negociacao.py`: o mesmo caminho de `liberar_desconto` com `mais_desconto`, motivo "ameaçou ir embora") e **troca o texto** pelo `texto_pronto` (cor mais barata antes, depois o degrau) ou, passando do teto, pelo aviso de handoff (`aviso_de_handoff`, grava `handoff`). Não age com a ficha de confirmação no ar (`estado.confirmacao`), sem `ctx.estoque`/`ctx.config`, nem se a ferramenta já resolveu |

Evento `contraproposta_acrescentada` com `{"tipo": ...}` (`degrau`, `cor_mais_barata` ou `vendedor`). O `pergunta_final` (removido na spec 052) não acrescentava pergunta quando alguma fala do turno era ameaça (valia **mesmo sem** `preco_mostrado`); hoje, **sem** `preco_mostrado` o gancho `ameaca` não age e o objetivo segue o decisor normal.

**Troca limitada ao preço de venda.** `troca_limite.py::limitar_ao_preco_de_venda` pega o menor `preco_pix` entre os itens **disponíveis** do mesmo modelo e capacidade (novo ou seminovo, qualquer cor; sem capacidade, o modelo todo). Sem item no estoque ou com `EstoqueIndisponivel`, vale o valor da tabela. Quem usa e o sinal que devolve:

| Onde | Efeito |
|---|---|
| `registrar_usado` (`usado.py::_estimativa_troca`) | `valor` e `maximo_sem_avarias` limitados; `limitada_ao_preco_de_venda: true` quando o limite cortou; `diferenca` calculada sobre o valor limitado |
| `consultar_preco` (`preco.py::_com_troca`) | `com_troca.troca` limitada, `com_troca.limitada_ao_preco_de_venda` |
| `montar_proposta` | `troca.valor` limitado e `troca.limitada_ao_preco_de_venda`; se a troca limitada zera o saldo (`escolhida.base.zerado` com troca), `aviso` de "troca cobre o valor" também sai |

O prompt manda dizer **só o valor devolvido**, sem citar a tabela.

**Parcela com e sem troca.** `consultar_preco` (com troca) e a `diferenca` de `registrar_usado` passaram a trazer `sem_troca` (`pix` e a parcela do preço cheio, calculada pela maior taxa) ao lado de `com_troca`. Regra do prompt: "cada valor vai com o parcelamento dele". A tech-spec registra que o cálculo da parcela com troca **não estava errado**: o erro da rodada 4 foi a IA colar a parcela de um valor no outro.

**"Não temos" corrigido (`turno/validacao_saida.py`, `domain/negacao_estoque.py`).** A `validacao_saida` agora apaga (nunca escreve) a frase em que a IA nega um **modelo inteiro** de iPhone ("não temos o iPhone 13 nem o 14") quando `ctx.estoque.buscar` devolve itens disponíveis desse modelo; se o texto ficar vazio entra `FRASE_NEUTRA`. Grava `saida_corrigida` com `tipo: negou_estoque`. Com estoque fora do ar (`EstoqueIndisponivel`) ou ausente no contexto, não mexe. Negação de cor ou capacidade ("não temos o 13 azul") não é tocada.

**Recomendação (`ferramentas/recomendacao.py`, `domain/recomendacao.py`).**

| Peça | Comportamento (M35) |
|---|---|
| Marca pedida | `_marca_pedida(estado, ctx)`: a marca que o cliente quer comprar, dita pelo nome na fala do turno (`domain/recomendacao.marca_desejada`: ignora a marca do aparelho que o cliente tem ou dá na troca, logo depois de "tenho/meu/minha/troco/dou/na troca vai" ou antes de "vai/fica/entra na troca" e de "na troca" sem complemento (em "quero um Samsung na troca do meu iPhone" o Samsung é o pedido), como "tenho um Samsung A10", "trocar meu Samsung por um iPhone" e "dou um iPhone 11 na troca", e palavras soltas como "de moto" e "um poco menos"; "iPhone usado", "tem um iPhone?" e "pro meu filho" valem) ou, sem ela, a do modelo da ficha (que tem prioridade sobre a seguinte) ou, sem os dois, a última marca que o cliente disse em qualquer mensagem da conversa (`estado.marca_pedida`, gravada pelo gancho `marca_pedida`, spec 060: só a marca não vira modelo na ficha e o turno do orçamento ou do uso não a traz). Só itens da marca |
| Sem estoque da marca | `status: sem_marca`, `marca`, `texto_pronto` "Não temos iPhone agora. Quer ver de outra marca?" e instrução de **não citar outra marca** até ele aceitar. Vale antes de qualquer outro caminho (com ou sem orçamento) |
| Sem orçamento, depois de ignorado | `sugestoes_de_entrada`: modelos mais novos da marca; só com `_pediu_barato` (fala do turno ou `ficha.uso`, `pede_barato`) são os mais em conta, com a abertura "as opções mais em conta que temos" e `_INSTRUCAO_ENTRADA_BARATO`; sem o pedido, a abertura é "algumas opções que temos" e a instrução proíbe chamá-las de as mais baratas |
| Com orçamento | `recomendar(..., marca, pediu_barato)` |

**Equivalentes de lançamento.** `equivalentes` ordena pelo ano mais próximo do pedido (caso real: um S26 Ultra era oferecido no lugar do S24 FE); ver [dominio.md](dominio.md), seção 23.

**Prompt (`templates/sistema_base.md`).** O item de negociação foi reescrito (desconto na hora com preço mostrado; sem preço, anota) e entraram quatro itens: concorrente (`comparar_concorrente`, sem valor pergunte quanto está e não chame), ameaça (chame `liberar_desconto`, nunca pergunta de cadastro), recomendação (`sem_marca`, só falar em "mais em conta" quando o cliente falou de preço) e troca (`com_troca`/`sem_troca` cada um com o seu parcelamento; `limitada_ao_preco_de_venda` diz só o valor devolvido). Snapshots de prompt (`sistema_loja_demo*.txt`) e de definições (`snapshot_definicoes.json`, ferramenta nova) regerados.

**Painel e config.** O campo "Desconto máximo (% do preço)" está no passo Preço ([painel.md](../painel.md), [frontend.md](frontend.md)); a API e a planilha em [config-loja.md](config-loja.md).

### Preço pedido não se perde e elogio uma vez só (spec 026)

**Visão leiga:** caso real do dono (2026-12-11, conversa de teste): o cliente disse "Ai, rosa é minha cor! Quanto fica cada um?". A IA perguntou a data (o preço só sai com data, spec 023). Ele respondeu "Queria ainda essa semana se possível" e a IA, em vez de passar os valores, elogiou a cor e a capacidade ("uma ótima combinação para guardar muitas fotos") e perguntou da troca. O pedido de preço tinha "evaporado": só valia no turno em que o cliente digitou "quanto fica". Além disso a IA elogiava a escolha do aparelho em mensagens seguidas, até antes de o item estar confirmado. Agora o pedido fica **pendente** até o valor sair, e o elogio é de uma vez só por aparelho.

```mermaid
stateDiagram-v2
    [*] --> SemPedido
    SemPedido --> Pendente: consultar_preco bloqueia ou pede a cor<br/>com o preço pedido (preco_pedido grava)
    Pendente --> Pendente: turno seguinte, sem novo "quanto fica?"<br/>(nota "ainda não recebeu")
    Pendente --> Pendente: consultar_preco devolve<br/>bloqueado ou pedir_cor
    Pendente --> SemPedido: valor sai (preco)<br/>no texto da IA ou colado pelo gancho
```

**Preço pendente.**

| Peça | Onde | O que faz |
|---|---|---|
| Campo | `estado.preco_pendente` (bool, padrão `False`) | Estado antigo lê `False`; sem migration (JSON de `fichas.dados`) |
| Gravação | `turno/preco_pedido.py::_pendencia` (saída) | Liga só quando o cliente pediu o preço (no turno ou antes) e a última `consultar_preco` do turno devolveu `bloqueado` ou `pedir_cor` (revisão do PR #433: "qual o valor do frete?" sem `consultar_preco` não liga nada). A entrada (`turno/pedidos_preco.py`) só soma `pedidos_de_preco` e manda a nota; **sem** pedido no turno mas com a pendência, manda a mesma nota com o prefixo "O cliente pediu o preço antes e ainda não recebeu:" |
| Condição "pediu" | `turno/preco_pedido.py::_achados` | `estado.preco_pendente or any(pede_preco(t) ...)`: o gancho de saída e o verificador `falta` passam a colar/cobrar o valor da `consultar_preco` do turno também quando o pedido veio de um turno anterior |
| Apagar | `turno/preco_pedido.py::_pendencia` | Quando a `consultar_preco` do turno traz `preco` com `texto_pronto` (o valor sai, no texto da IA ou colado) ou quando a ficha (`calcular_proposta`) sai |
| Cobrança da chamada | `turno/preco_pedido.py::_nota_de_chamar_a_ferramenta` (chamada por `falta`) | Só para a **pendência herdada**: sem `pede_preco` no turno, sem mensagem pronta e **nenhuma** `consultar_preco` na rodada, a IA recebe a nota para reescrever chamando `consultar_preco` com o que o cliente já disse (modelo, capacidade, condição) e enviar o `texto_pronto`. A reescrita da spec 017 pode chamar ferramenta (ver `_pedir_reescrita`). Com `bloqueado`/`pedir_cor` no turno a IA seguiu a ferramenta e nada é cobrado |
| Descarte | `processar_conversa.py` (`restaurado`) → `turno/preco_pedido.py::pendencia_no_descarte` | Resposta descartada (cliente escreveu durante a geração): a pendência continua se já existia, se a ferramenta a ligou neste turno ("quanto fica?" seguido de "o rosa") ou se o cliente pediu o preço neste turno e a `consultar_preco` rodou, mesmo com o valor já calculado ("quanto fica?" seguido de "e no cartão?"): o valor não chegou ao cliente |

**Elogio uma vez só.**

| Peça | Onde | O que faz |
|---|---|---|
| Campo | `estado.elogiado` (texto ou `None`) | Chave `modelo\|capacidade` (`chave_aparelho`, em `estado.py`; `None` sem item confirmado, modelo ou capacidade) |
| Gravação | `ferramentas/estoque.py::_confirmar_item` | Ao confirmar o item grava `elogiado=chave_aparelho(novo)`. A confirmação e o elogio acontecem **na mesma resposta** |
| Lembrete | `prompt.py::mensagem_estado(elogio_ja_feito=...)`, alimentado por `estado.elogio_ja_feito` em `_Turno` | A mensagem de estado usa o elogio **do início do turno** (`elogio_ja_feito(estado)` lido no início do turno, quando o estado é montado uma vez, spec 070), então a linha "Você já elogiou a escolha deste aparelho..." só aparece nos turnos **seguintes**; trocando de aparelho a chave deixa de bater e o elogio volta a valer |

**Prompt (`templates/sistema_base.md`).** Três trechos novos: (1) em "Estilo da conversa": a primeira frase reage ao que o cliente acabou de dizer (respondeu a data: reconheça a data), antes de elogio, aviso ou pergunta; (2) elogio "só na resposta em que o item é confirmado, nunca antes (lista de opções, cores)" e "se o estado disser que você já elogiou, não elogie de novo"; (3) em "Item confirmado": com preço já pedido e ainda não passado (a nota do turno avisa), o valor vem antes da pergunta da troca. Os snapshots `sistema_loja_demo*.txt` mudaram com o texto.

**Casos de borda.**

- Pendência e o cliente muda de assunto: a nota continua a cada turno até o valor sair (não há prazo nem limite de turnos).
- Pendência com `bloqueado` (falta data, capacidade): fica, e a próxima pergunta da ferramenta é a que o cliente precisa responder; quando ele responde, o turno seguinte já recebe a nota "ainda não recebeu".
- `texto_pronto` colado como último recurso: o gancho cola o valor no fim do que a IA escreveu, então o elogio da IA pode ficar **antes** do preço na mesma mensagem.

### Nome do WhatsApp, valor da troca e negociação sem repetir a ficha (M38, spec 028)

**Visão leiga:** conversa de teste do dono em 2026-12-11 (iPhone 15 Pro Max 256GB seminovo, com um iPhone 12 128GB na troca) mostrou seis erros e o dono pediu três coisas novas. O que mudou:

1. **A IA chama o cliente pelo nome do WhatsApp**, só o primeiro ("Murillo Pinna" vira "Murillo", "🔥Mari🔥" vira "Mari"). Perfil que não parece pessoa ("Loja do Zé", "Assistência 24h", só emoji ou número) faz a IA perguntar "como posso te chamar?" **uma vez**. Se o cliente disser o nome, vale o que ele disse.
2. **O valor do aparelho usado só aparece se a loja quiser.** Há uma caixa no passo Troca do painel ("Mostrar ao cliente quanto vale o aparelho da troca"), **desmarcada** em todas as lojas. Desmarcada, a IA diz só o valor final já com a troca descontada e a ficha diz "troca do seu iPhone 12 já descontada"; o valor do usado só sai se o cliente perguntar direto.
3. **O preço com a troca só sai depois da data da compra** (o erro do dia: a estimativa já trouxe "com a troca fica R$ 3.470" e logo depois a IA pediu a data).
4. **"Consegue melhorar esse valor?" sempre vira desconto.** O código confere que a ferramenta foi chamada; "vi mais barato em outra loja" sem valor faz a IA perguntar quanto estava; "se fizer 3.300 no Pix eu fecho" é uma **contraproposta** tratada como o preço de um concorrente.
5. **Desconto não reenvia a ficha.** A IA diz "Consegui R$ 100: fica R$ 3.370,00 no Pix. Fechamos assim?"; só quando o cliente aceita sai a ficha final, uma vez, com o desconto. O "sim" a um valor novo, antes dessa ficha, **nunca fecha o pedido** (trava no código).
6. **A mensagem final repete a linha do desconto** que a ficha mostrava.

> **Superado em parte pela spec 077:** os itens 5 e 6 mudaram. A frase do desconto não diz mais de quanto ele é, a linha "Desconto:" saiu da ficha e do fechamento, e o valor novo é uma oferta que o cliente aceita antes da ficha. Ver "A oferta vem antes da ficha (spec 077)".

```mermaid
stateDiagram-v2
    [*] --> SemFicha
    SemFicha --> FichaNoAr: calcular_proposta<br/>(ficha enviada)
    FichaNoAr --> Desatualizada: liberar_desconto ou comparar_concorrente<br/>libera degrau (frase curta, sem ficha)
    Desatualizada --> Desatualizada: novo desconto<br/>(só a frase com o valor novo)
    Desatualizada --> Desatualizada: confirmar_pedido recusado<br/>(ErroFerramenta com a instrução)
    Desatualizada --> FichaNoAr: cliente aceita e a IA chama<br/>calcular_proposta (ficha final, flag desligada)
    FichaNoAr --> Confirmado: "sim" numa rodada seguinte<br/>(confirmar_pedido)
```

**1. Nome do cliente (T2, #443).**

| Peça | Onde | O que faz |
|---|---|---|
| Caminho do nome | `RepositorioProcessamentoSql.conversa` (`db/processamento.py`, lê `Lead.nome`) -> `ConversaLead.nome_perfil` -> `_Turno` (`processar_conversa.py`) -> `ContextoTurno.nome_perfil` | O nome do contato é o que o canal gravou em `leads.nome`: só o WhatsApp o grava (`application/whatsapp.py`, `definir_nome_se_vazio`, só quando estava vazio e **depois** de registrar a mensagem). No Simulador e no webchat não há nome do perfil. `ConversasEmMemoria.criar_conversa(nome=...)` cobre os testes |
| Decisão | `domain/nome_cliente.py::primeiro_nome_do_perfil` (ver [dominio.md](dominio.md), seção 31) | Devolve o primeiro nome ou `None` |
| Gravação e nota | `turno/registro.py::processar` e `_notas` | Estado sem `nome_cliente`: tenta o perfil e guarda. Com nome: duas notas **a cada turno**, "Nome do cliente: X." e `INSTRUCAO_NOME` ("chame por esse nome, sem repetir em toda mensagem; se ele disser outro nome, registrar_cliente e use o que ele disse"). Sem nome e `nome_perguntado` falso: `NOTA_PERGUNTAR_NOME` e a flag vai para `True` no estado do mesmo turno |
| Prompt | `templates/sistema_base.md` | A linha do nome manda chamá-lo pelo nome que o estado trouxer (nunca o perfil inteiro nem com emoji) e perguntar uma vez quando o nome não for conhecido. Os snapshots `sistema_loja_demo*.txt` mudaram |

**2. Valor do usado só com a opção da loja (T1 #442, T4 #445).** A opção é `TabelaTroca.mostrar_valor_troca` (tabela `troca_loja`, ver [../database.md](../database.md) seção 3.22 e [config-loja.md](config-loja.md)), lida a cada turno junto com a tabela de troca. A regra única mora em `ferramentas/preco.py::pode_dizer_o_valor_do_usado(tabela, ctx)`: `mostrar_valor_troca` **ou** `pergunta_valor_troca(ctx.fala_do_cliente)` (só a fala do turno).

| Onde | Opção desmarcada (e o cliente não perguntou) | Marcada |
|---|---|---|
| `registrar_usado` (`usado.py::_estimativa_troca`) | Sem `valor` na saída; `texto_pronto` "Avaliação anotada: a troca do seu iPhone 12 128GB entra como desconto no valor final." | Como antes: "Pela nossa tabela, o seu ... sai por cerca de *R$ X*. Essa é uma pré-análise..." (o `texto_pronto` saiu na spec 065 e o aviso na 079) |
| `registrar_usado` sem a data da compra | `diferenca` é `None` e o `texto_pronto` não traz o preço com a troca (vale para as duas opções; a data vale `data_prevista_compra` ou o "ainda não sei" de `_data_dita`). A próxima pergunta é a data | Idem |
| `consultar_preco` com troca avaliada (`_ComTroca`) | `com_troca` sem o campo `troca`; o texto diz "a troca do seu iPhone 12 já está descontada" (`_ComTroca.descricao`); a mensagem ao modelo ganha `_SEM_VALOR_DO_USADO` | `com_troca.troca` e "a troca de R$ X" |
| `montar_proposta` (`proposta.py`) | `troca.mostrar_valor = False` e `troca.observacao_valor` (não diga o valor, só se o cliente perguntar); o cálculo (`troca.valor`) é o mesmo | `mostrar_valor = True` |
| Ficha e mensagem final (`acordo.py::_valores`) | Uma linha só, "Com o seu iPhone 12 na troca, fica R$ ..." (spec 066; antes "Troca do seu iPhone 12: já descontada" e "Valor final, já descontada a troca") | "Seu iPhone 12 entra na troca por R$ X" e "Fica R$ ..." (spec 066) |

`proposta.py` grava `mostrar_valor` **só com a opção** (nunca com a pergunta do cliente): a ficha e o fechamento não mostram o valor mesmo que ele tenha perguntado. O acordo guarda o `troca` da proposta, então a mensagem final segue o que a ficha mostrou; acordo gravado antes da spec 028 não tem `mostrar_valor` e mostra o valor (`troca.get("mostrar_valor", True)`).

**3. Garantia de que a ferramenta de desconto foi chamada (T3, #444, `turno/desconto_pedido.py`).** Duas camadas, como `ameaca` e `preco_pedido`. A classificação da fala (`_classificar`, a última mensagem do turno que pede algo) devolve:

| Fala do cliente | Condição | Nota em `antes` e cobrança em `falta` |
|---|---|---|
| Valor + concorrente ("na outra loja está 3.200") ou contraproposta ("faz 3.300?"): `valor_citado` com `cita_concorrente` ou `faz_contraproposta` | `estado.preco_mostrado` existe | Chame `comparar_concorrente(valor)`; sem a chamada, a IA reescreve |
| Pede desconto (`pede_desconto`: "consegue melhorar esse valor?", "tem desconto?") | `preco_mostrado` existe | Chame `liberar_desconto(mais_desconto)` e responda com o `texto_pronto`, sem repetir o preço nem oferecer cor mais cara; sem a chamada, a IA reescreve |
| Cita o concorrente sem valor ("vi mais barato em outra loja") | Com ou sem `preco_mostrado` | Pergunte quanto estava e **não** chame `comparar_concorrente`; o verificador aceita o texto se tiver uma pergunta sobre valor (`quanto`, `valor`, `preço`, `qual`, `estava`) e a ferramenta não foi chamada |

Não age com `handoff_solicitado`, com ameaça de ir embora (o gancho `ameaca` é o dono dessa fala) nem com mensagem pronta de ferramenta (`e_mensagem_pronta`). A ferramenta resolve se `liberar_desconto`, `comparar_concorrente` ou `chamar_vendedor` rodaram sem erro (desde a spec 080, sem contar o `chamar_vendedor` que só avisou o atendente, com `conversa_segue_com_voce`, nem a chamada `repetida`). O texto do degrau vem sempre da ferramenta; o gancho só garante a chamada. O mesmo `prompt` ganhou: outra cor só se for mais barata, valores lado a lado na mesma base (os dois com a troca ou os dois sem), contraproposta com valor vai para `comparar_concorrente` e o desconto sai em uma frase curta com o valor novo. "Tá puxado", "tá pesado" e "salgado" já contavam como desinteresse (`mostra_desinteresse`); a spec só fixou o caso com testes.

**4. Contraproposta e desconto sem a ficha (T5, #446, T7, #448).**

- `comparar_concorrente(valor, forma, origem)`: `origem` é `concorrente` ou `contraproposta`; sem ela, `_origem` lê a fala (`faz_contraproposta` e sem `cita_concorrente` = contraproposta). O `base` do retorno e o `texto` gravado na `negociacao` ganham a origem (`"contraproposta: R$ 3.300,00"`). Textos da contraproposta: nosso já menor ("O nosso já sai por *R$ X* à vista. Já está abaixo dos R$ 3.300,00 que você propôs. Fechamos assim?"), cobre ("Consigo fechar: com R$ N de desconto, sai por *R$ Y* à vista. Fechamos assim?") e não cobre ("Consigo chegar a *R$ Y* à vista; R$ 3.300,00 o vendedor vê com você", com `acima_do_teto` e vendedor).
- `negociacao.py::ficha_no_ar(estado)`: o cliente já viu a ficha (`confirmacao` ou `ficha_desatualizada`) e a ficha não tem pendência. Os caminhos de `liberar_desconto` e `comparar_concorrente` usam essa função no lugar da conta antiga (`confirmacao is not None`), porque um desconto novo **derruba** a `confirmacao` (`_sem_aceite_velho` em `ferramentas/_comum.py`: mudou o desconto sem refazer a ficha).
- `_ficha_com_desconto` (com a ficha no ar) monta a proposta (se falhar, nada é liberado), liga `ficha_desatualizada`, zera `pedido_confirmado` e devolve `texto_pronto` = `frase_do_desconto` ("Consegui R$ X de desconto: fica *R$ Y* no Pix. Fechamos assim?"; sem Pix, o valor vem na forma da ficha: débito, parcelas, entrada + parcelas, com "até" quando a bandeira não foi dita), `desconto_liberado_agora`, `desconto_total`, `desconto` e `aviso_orcamento` se houver. A mensagem ao modelo (`_APOS_DESCONTO_COM_FICHA`) manda enviar o `texto_pronto`, **não** reenviar a ficha e chamar `calcular_proposta` se o cliente aceitar.
- **Spec 077** (vale para os dois itens acima e o de baixo): `ficha_no_ar` virou `proposta_no_ar` (inclui a oferta); `frase_do_desconto` virou "Consigo melhorar pra você: ...", sem o valor do desconto, na forma que o cliente perguntou; o valor novo vira a `oferta` (a `confirmacao` cai) e a ficha só sai depois do aceite.
- `calcular_proposta` (`_com_confirmacao`, ou o ramo "nada mudou") desliga `ficha_desatualizada`: a ficha final sai uma vez só, com o desconto, e o "sim" a ela segue para `confirmar_pedido` como sempre.
- `confirmar_pedido` (`ferramentas/fechamento.py`): primeira checagem, `estado.ficha_desatualizada` levanta `ErroFerramenta` ("a ficha que o cliente viu está desatualizada... chame `calcular_proposta`, deixe o sistema enviar a ficha final e pergunte se está tudo certo; só confirme depois do 'sim' dele a essa ficha, numa mensagem seguinte"). É a trava de código do critério 8.

**5. Mensagem final com o desconto (#445).** `acordo.mensagem_fechamento` passa `_desconto_do_acordo(acordo)` (o `desconto.total` do acordo, a mesma linha "Desconto:" da ficha) a `_valores`; sem desconto, nada é acrescentado.

**Eval e roteiro.** `evals/ambiente.py::montar_ambiente` **liga** a opção na loja do eval (para as checagens do valor da troca continuarem valendo; vale também para os casos de passo); o caminho padrão (desmarcada) só tem teste de unidade. As falas da escada de desconto em `evals/roteiros.py` e `evals/roteiro_power/desconto_degraus.py` (removidos no M45; hoje no `roteiro_fake` dos casos `roteiro_05_desconto_degraus_t*`) passaram de "confere a ficha" para "Fechamos assim?", e o critério `sem_promessa` aceita valor de desconto no `texto_pronto`.

**Casos de borda.**

- Perfil com nome ambíguo ("Rei do Pix") passa como "Rei"; nome de empresa com palavra fora da lista passa como nome. A correção do cliente ("meu nome é Ricardo") vale na hora.
- `nome_perguntado` é ligado **quando a nota sai**, mesmo que a IA não pergunte (ou que a resposta seja descartada): não há segunda chance automática.
- Com a opção desmarcada, o `maximo_sem_avarias` da avaliação incompleta continua saindo na ferramenta (a instrução já manda dizê-lo só se o cliente perguntar quanto vale o aparelho).
- `confirmar_pedido` com a flag ligada devolve erro mesmo se o "sim" do cliente for à ficha antiga; o cliente só confirma a ficha nova.

### Conversa certa: hora da loja, garantia, promessa e troca × desejado (M39, spec 029)

**Visão leiga:** o dono testou a IA de novo antes de ligá-la nos clientes e achou furos que a spec 029 fecha, sempre com o código decidindo e a IA só conversando. (1) A IA dizia "bom dia" de noite e "passa na loja" com a porta fechada: agora ela **sabe a hora, se a loja está aberta e a saudação certa**. (2) Ela prometia "já te confirmo" e nunca voltava: agora a consulta é **repetida uma vez** e, se falhar de novo, **a conversa passa ao vendedor** com a frase "Vou pedir pro vendedor confirmar isso pra você, ele já te chama."; qualquer outra promessa de retorno é apagada. (3) Ela inventava ou errava a **garantia**: a loja é obrigada a cadastrá-la e uma frase com outro prazo é trocada pela cadastrada. (4) O **desconto** liberado antes da ficha, o concorrente e um novo pedido de preço agora dizem o valor **à vista e na parcela, já com a troca e o desconto**. (5) A **troca nunca passa do preço do aparelho que o cliente quer comprar**. (6) "Tenho um iPhone, quero um Samsung" é Samsung, e "iPhone ou Samsung?" vira pergunta. (7) Preço igual entre as cores: o valor sai e a **pergunta é a cor**.

```mermaid
flowchart TD
    A["LLM chama uma ferramenta"] --> B["handler"]
    B -- "ok" --> R["resultado normal"]
    B -- "ErroFerramenta ou LojaNaoEncontrada" --> E["erro de regra: sem repetir, sem transferir"]
    B -- "PedidoSemModelo (spec 062)" --> P["resultado erro=false: so_a_marca ou modelo_ambiguo, sem repetir"]
    B -- "EstoqueIndisponivel" --> T{"1ª tentativa?"}
    T -- "sim" --> B
    T -- "não" --> F
    B -- "outra exceção" --> C{"consulta sem efeito<br/>e 1ª tentativa?"}
    C -- "sim" --> B
    C -- "não" --> F["falha final: erro=true, transferir=consulta_falhou<br/>(+ evento ferramenta_erro se inesperada)"]
    F --> G["gancho falha_consulta (1º dos ganchos depois):<br/>handoff_solicitado, motivo consulta_falhou,<br/>texto = frase do vendedor"]
    G --> H["fim da rodada: CasosHandoff.chamar_vendedor"]
```

**1. Sem promessa sem dono (T7, SCRUM-141).**

| Peça | Onde | O que faz |
|---|---|---|
| Nova tentativa | `ferramentas/__init__.py::CatalogoFerramentas._com_nova_tentativa` (`_TENTATIVAS = 2`) | Roda o handler; `EstoqueIndisponivel` repete uma vez, na hora, em **qualquer** ferramenta; outra exceção só repete se a ferramenta está em `CONSULTAS_SEM_EFEITO` (`consultar_estoque`, `confirmar_item`, `consultar_preco`, `recomendar_aparelho`, `sugerir_upgrade`). `ErroFerramenta`, `PedidoSemModelo` (spec 062) e `LojaNaoEncontrada` sobem sem repetir. Cada tentativa que falha é logada (`warning` para estoque, `exception` para o resto) |
| Falha final | `_ConsultaFalhou` -> `_consulta_falhou` | Resultado com `erro: true`, `status` (`estoque_indisponivel` ou `consulta_falhou`), `transferir: "consulta_falhou"`, `mensagem` ao modelo ("o vendedor já foi acionado... sem prometer retorno seu") e `mensagem_ao_cliente` = `MSG_CLIENTE_ESTOQUE` ("Vou pedir pro vendedor confirmar isso pra você, ele já te chama."). Vale para **toda** ferramenta: a que tem efeito (foto, registro, vendedor) não repete e já falha para o vendedor na 1ª exceção |
| Diagnóstico | mesmo arquivo, `_rodar` | Na falha **inesperada** o executor devolve o evento `ferramenta_erro` (`nome`, `entrada`, `traceback` de até 1500 caracteres) antes do evento `ferramenta`; estoque fora grava só o `ferramenta` com `erro` |
| Gancho | `turno/falha_consulta.py::processar` (1º gancho `depois`) | Se alguma ferramenta tem `saida.transferir == "consulta_falhou"` com `erro` (vale o **último** resultado de cada ferramenta: falhou e deu certo depois, não transfere) e o handoff ainda não foi pedido: troca o texto por `MSG_CLIENTE_ESTOQUE` (se o texto já a contém, mantém), grava `handoff_solicitado=True`, `motivo_handoff="consulta_falhou"` e o evento `handoff`. O fim da rodada transfere como qualquer handoff (`_passar_ao_vendedor`) |
| Promessa na saída | `texto_resposta.py::tem_promessa` e `_PROMESSA`, correção `promessa` | `validar_saida` apaga a frase (a de `FRASE_FALHA` só entra se o texto ficar vazio) com "já te confirmo/aviso/retorno/volto", "já confirmo", "vou (verificar\|confirmar\|checar\|ver...) ... e (já) te (retorno\|aviso\|confirmo\|falo\|digo\|mando)", "te retorno em instantes/logo/já" e "em instantes eu te aviso". Roda depois da `falha_tecnica` e antes do `termo_proibido`; evento `saida_corrigida` com tipo `promessa`. "Já te respondo" (o vigia) fica. "Já te mando/falo/digo ..." sozinho **não** é promessa (entrega o conteúdo na própria frase, "Já te falo: sai por R$ 4.000"; SCRUM-153): falo/digo/mando só contam depois de "vou verificar ... e (já) te" |
| Frases | `ferramentas/__init__.py`, `texto_resposta.py` | `MSG_CLIENTE_GENERICA` (erro comum de ferramenta) virou "Me conta mais um detalhe pra eu te ajudar certinho?"; `FRASE_FALHA` virou "O vendedor confirma isso pra você." |
| Motivo | `domain/transferencia.py`, `handoff.py`, `resumo-handoff.ts` | `consulta_falhou` só do código; texto ao vendedor e ao painel em [atendimento-handoff.md](atendimento-handoff.md) |

**2. Hora, loja aberta e saudação (T4, SCRUM-140).** `_Turno._hora_do_turno` (`processar_conversa.py`) é chamado logo antes de gravar a fala do turno, depois do atalho `resposta_direta`; a hora, a situação e a saudação entram no estado do turno, montado uma vez no início dele (spec 070).

| Passo | O que faz |
|---|---|
| Hora local | `_hora_local(self._agora_parede() or datetime.now(UTC))`: converte para UTC-3 (`_FUSO_LOJA`, Brasília sem horário de verão) e tira o fuso; `datetime` sem fuso (eval, teste) já é tido como local |
| Situação | `situacao_loja(HorarioFuncionamento.de_mapa(perfil.horarios), agora)` (ver [dominio.md](dominio.md), seção 32); o perfil vem lido a cada turno |
| Saudação | Lê **todas** as entradas do cliente (`entradas_novas(conversa_id, None)`), pega a última anterior à 1ª entrada deste turno e pergunta `precisa_saudar` (1ª mensagem da conversa ou mais de 6 h): `saudacao(agora)` ou `None` |
| Texto | `prompt.py::mensagem_estado(agora=, situacao=, saudacao=)` -> `_linhas_relogio`: "Agora são 14:05 (sexta). Loja fechada, abre amanhã (sábado) às 09:00." e, se for o caso, "Se cumprimentar, use: boa tarde." O dia sai pelo primeiro termo do nome ("sexta", não "sexta-feira"); loja fechada com abertura em 7 dias ou mais traz "(daqui a N dias)" |

A hora entra só na **mensagem de estado** (o `system` e o cache do prefixo não mudam; `sistema_base.md` não foi alterado, então nada no prompt estável ensina a usar a linha). Sem `agora` (chamadores antigos) nada disso é escrito.

**3. Garantia (T5, SCRUM-151).**

| Peça | Onde | O que faz |
|---|---|---|
| Barrar na saída | `turno/validacao_saida.py::_troca_garantia_divergente` | Depois de `validar_saida` e do `negou_estoque`: monta o `CadastroGarantia` do `ctx.perfil` (`garantia`, `garantia_novo`, `garantia_seminovo`) e, se alguma frase cita um prazo que o cadastro não tem (`garantia_divergente`), troca a **primeira** frase divergente pela garantia cadastrada (`frase_da_garantia`, p. ex. "Garantia: 90 dias.") e apaga as demais divergentes; sem cadastro (ou sem prazo nele) entra `FRASE_GARANTIA_SEM_CADASTRO` ("O vendedor confirma a garantia certinho pra você."). Evento `saida_corrigida` com tipo `garantia_divergente` |
| Obrigatória | `domain/onboarding.py`, `application/onboarding/casos_de_uso.py` | A aba `loja` só completa com a garantia; ver [onboarding.md](onboarding.md) |
| Aviso | `frontend/src/components/layout/aviso-situacao.tsx` | Loja `liberado` sem garantia vê a faixa "Cadastre a garantia da loja" com o botão Cadastrar (`/onboarding?passo=loja`); ver [../painel.md](../painel.md) |

**4. Desconto e troca com à vista e parcela (T6, SCRUM-136, e T2, SCRUM-150).**

| Peça | Onde | O que faz |
|---|---|---|
| Troca avaliada pública | `ferramentas/preco.py::troca_avaliada(ctx, estado, preco_desejado) -> TrocaAvaliada \| None` | Era o miolo de `_com_troca`: troca já avaliada (`avaliacao_fechada`), limitada ao menor preço de venda do modelo **e ao preço do aparelho desejado**. `_com_troca` agora soma o desconto já dado |
| Valor com troca | `ferramentas/negociacao.py::valor_com_troca(ctx, estado, preco, desconto) -> ValorComTroca` | Chama `valor_negociado` do domínio com o máximo de parcelas da loja. Sem taxa de crédito cadastrada cai para só o à vista; só mostra parcela se a loja aceita crédito, a troca não cobre tudo e `max_parcelas > 1`. `ValorComTroca.frase()`: "sai por *R$ 2.300* à vista ou até 12x de R$ 230 no cartão, com a troca de R$ 1.500 já descontada" ou, se a troca cobre, "<a troca> cobre o valor do aparelho, então não sobra diferença a pagar; a loja confirma o fechamento" |
| Degrau antes da ficha | `negociacao.py::_degrau_sem_ficha` | "Consigo R$ N de desconto: <frase>." (à vista **e** parcela, com ou sem troca). Spec 077: "Consigo melhorar pra você: <frase>.", só na forma perguntada quando houver uma |
| Concorrente | `concorrente.py::_comparar_concorrente` | Com troca: "Consigo cobrir: com R$ N de desconto, <frase>." / "Consigo chegar a <valores>, com a troca de R$ X já descontada; ... o vendedor vê com você"; **sem troca o texto segue só com o à vista** (spec 077: os textos não dizem o tamanho do desconto e saem na forma perguntada) |
| Novo pedido de preço | `preco.py::_desconto_dado`, `_preco_exato` (o `_dois_precos` e `_opcao` saíram na spec 037) | Quem já ganhou desconto recebe o preço novo **já com ele**, limitado ao teto do aparelho (`negociado_no_teto`): o resultado traz `desconto_aplicado`, a mensagem ao modelo ganha `_USAR_COM_DESCONTO` e o texto "Tudo já com o desconto de R$ X". O pós-desconto não repete o preço de tabela |
| Teto do desejado | `troca_limite.py`, `usado.py::_estimativa_troca`, `proposta.py::montar_proposta` | `preco_desejado` = `preco_pix` do aparelho conhecido (`_aparelho_de_preco_conhecido`, ou o `item` da proposta); sem aparelho conhecido só valem os tetos antigos. `usado._diferenca` recebe o `achado` já resolvido, em vez de buscá-lo de novo |

**5. Troca × desejado (T3, SCRUM-139) e cor perguntada (T1, SCRUM-135).**

| Peça | Onde | O que faz |
|---|---|---|
| Marca ambígua | `ferramentas/recomendacao.py::_marca_pedida`, `_pedir_marca` | `marca_desejada` devolveu `MarcaAmbigua`: `recomendar_aparelho` responde `{status: "pedir_marca", marcas, texto_pronto: "Você quer ver um iPhone ou um Samsung?", instrucao}` e **não** lista aparelho (marcas na ordem dita; Apple aparece como "iPhone"). Quando ele responde, a IA chama a ferramenta de novo |
| Aparelho dele | `ferramentas/interesse.py::_e_o_aparelho_dele` | `registrar_interesse` recusa (`ErroFerramenta`) o modelo igual ao `ficha.usado.modelo` ou, comparando os termos do nome **sem a marca** ("galaxy s23"), a um dos `aparelhos_do_cliente(ctx.fala_do_cliente)`; a mensagem manda registrar como usado ou perguntar o que ele quer |
| Cor | `preco.py::_passo_final(estado, perguntar_cor)` (spec 052: devolve o `Candidato` `COR` com as `cores`; a frase vem de `texto_da_pergunta`, spec 050) | Com `PrecoExato.perguntar_cor`, o objetivo do turno traz a pergunta "Qual cor você prefere: preto, azul ou branco?" (até a spec 052 ela terminava o `texto_pronto` do preço) (cor comum em minúscula, nome próprio como "Desert Titanium" igual). Prioridade da pergunta final: avaliação do usado pela metade, depois a cor, depois "à vista ou simulação" |

**Casos de borda.**

- **Estoque fora na `consultar_estoque`:** antes devolvia `status: estoque_indisponivel` e a IA prometia voltar; agora repete e, falhando de novo, transfere. O `EstoqueIndisponivel` dentro de `limitar_ao_preco_de_venda` continua só valendo o valor da tabela (não transfere).
- **Texto da IA com a promessa e a falha:** o gancho `falha_consulta` troca o texto inteiro pela frase do vendedor (descarta o resto do que a IA escreveu); `validar_saida` só apaga a frase prometida.
- **Loja sem horário cadastrado:** a mensagem de estado traz só a hora; a IA não afirma se está aberta.
- **Garantia com cadastro só de um tipo:** `frase_da_garantia` devolve só o tipo cadastrado (ou o texto geral para os dois).

### Mídia que a IA não abre e turno que falha (M41, spec 031)

**Visão leiga:** duas garantias para que nenhuma mensagem fique sem resposta. (1) Quando o cliente manda vídeo, localização ou contato, a IA nem tenta: o código chama o vendedor e o cliente recebe "Vou chamar alguém da equipe pra ver isso com você." (2) Quando o turno inteiro quebra ou passa de 4 minutos, a conversa não fica muda: o job tenta de novo uma vez e, se falhar outra vez, o cliente recebe "Vou pedir pro vendedor te responder, ele já te chama." e o vendedor assume. A fila, a trava e a varredura estão em [atendimento-handoff.md](atendimento-handoff.md); a decisão da mídia no canal, em [canais.md](canais.md).

| Peça | Onde | O que faz |
|---|---|---|
| Gancho de entrada `midia_nao_suportada` | `turno/midia_nao_suportada.py` | 1º dos ganchos `antes`. Olha **todas** as entradas do turno (`ctx.textos`); se `ler_marcador` reconhece alguma e `acao_para_midia(..., dono_ia=True)` é `TRANSFERIR` (vídeo, localização, contato), devolve `forcar_handoff=MOTIVO_MIDIA_NAO_SUPORTADA` e `resposta_direta=MSG_MIDIA_NAO_SUPORTADA`: o turno responde sem LLM (`_resposta_direta`) e passa ao vendedor. Figurinha e reação seguem o turno normal (a IA cumprimenta). Com `handoff_solicitado` já ligado, não faz nada |
| Tempo-limite do turno | `ProcessarConversa.__call__` | `asyncio.timeout(TURNO_TIMEOUT_S)` (240 s) em volta de `_processar`; estourou, levanta `TurnoEstourou` (subclasse de `TimeoutError`). Se o `TimeoutError` veio de outra origem (rede, ferramenta), `limite.expired()` é falso e ele sobe como erro comum |
| `transferir_por_falha` | `ProcessarConversa.transferir_por_falha` e `_Turno.transferir_por_falha` | Chamado pela `RecuperarTurno` na 2ª falha: marca `handoff_solicitado` com `MOTIVO_TURNO_FALHOU`, grava o evento `handoff`, recalcula a etapa, envia a frase `MSG_TURNO_FALHOU` pelo canal (sem LLM; falha de envio vira log) e `_passar_ao_vendedor` (aviso ao vendedor). Conversa que já é do vendedor não é mexida |

Ordem dos ganchos de entrada desde a spec 031: `midia_nao_suportada`, `guarda`, `pedido_atendente`, `registro`, `pedidos_preco`, `perguntas.antes`, `desconto_pedido`, `repeticao.antes`, `ameaca` (9; a lista de saída não mudou). **Desde a spec 056 são 11:** `retorno.antes` (spec 054) entra depois do `desconto_pedido` e o `abertura` (spec 056) fecha a lista. **Desde a spec 060 (EQ-464) são 12:** `marca_pedida` entra logo depois do `registro`. **Desde a spec 077 são 15** (com `valores.antes`, da spec 065, e `visita`, da spec 073): `cor_mais_barata.antes` entra logo antes do `desconto_pedido`. Está em `turno/__init__.py`. **Desde a spec 078 são 16:** `capacidade_unica` entra entre `cor_mais_barata.antes` e `desconto_pedido`.

### Fora do horário da IA (M44, spec 034)

**Visão leiga:** a loja pode definir em que horas a IA responde. Fora delas o agente **não roda**: a mensagem do cliente é guardada, o vendedor recebe um aviso e, quando o horário abre, a IA responde o que ficou pendente, começando com um pedido de desculpa curto pela demora. Tudo isso é decidido por código (a guarda e o cron), não pelo prompt.

| Peça | Onde | O que faz |
|---|---|---|
| Decisão de calar | `ProcessarConversa._processar` | Dono vendedor: só consome. Senão pergunta `GuardaLiberacao.situacao_ia`; `nao_liberada` e `fora_do_horario` marcam as entradas como consumidas e não rodam o `_Turno`; só `fora_do_horario` chama `_calar_fora_do_horario` |
| Evento e aviso | `_calar_fora_do_horario`, `_avisar_fora_do_horario` | Grava `ia_fora_do_horario` com `avisou`; o aviso é `CasosHandoff.avisar_sem_transferir(..., MOTIVO_IA_FORA_DO_HORARIO, observacoes_llm=False)`, **sem LLM**, uma vez por período fechado (`ja_avisou_desde(inicio_do_fechamento)`). Falha no aviso é log e `avisou=false` |
| Retomada | `application/retomada_horario.py` (`RetomarAposHorario`, cron `retomada_horario`) | Acrescenta à transcrição a instrução de sistema `INSTRUCAO_RETOMADA` ("comece com uma desculpa curta pela demora, sem inventar motivo"), rebobina o cursor e agenda o turno normal; **não** altera o prompt nem as ferramentas |

A instrução da retomada é só texto para o LLM: o agente a trata como qualquer mensagem `system` da transcrição. Detalhes, SQL das candidatas e diagramas em [horario-ia.md](horario-ia.md).

### Conversa direta (spec 037)

> **Superado em parte pela spec 066:** onde esta seção diz que o "tanto faz" ou a etapa ignorada assume a opção **mais cara** (`opcao_mais_cara`), hoje vale a `opcao_padrao`: a mais em conta que atende o uso, com a capacidade vinda do uso (fotos, vídeos e jogos: 256GB). Ver "Objetivo como intenção (spec 066)".

**Visão leiga:** caso real do dono (2026-12-14, WhatsApp, loja demo): o cliente perguntou "quanto tá o iPhone 15 de 256?" e recebeu cinco frases de uma vez: as duas condições, "ambos com últimas unidades", o aviso de que o vendedor confirma a bateria do seminovo, "preciso saber para quando você pensa em comprar" e "qual opção prefere, novo ou seminovo?". Eram **duas perguntas** e três avisos que ele não pediu; na mesma conversa a cor saiu "rosa" na lista e "Pink" no preço, e depois do preço a IA perguntou "à vista ou simulação?" em vez de perguntar da troca. A causa era do código: várias ferramentas mandavam a IA "dizer" algo no mesmo turno, a data vinha antes da condição e nada garantia **uma** pergunta por mensagem. Agora o aparelho é definido **uma etapa por mensagem**, na ordem **capacidade → condição (novo ou seminovo) → cor → data**; cada resposta mostra a disponibilidade da próxima etapa, as etapas do aparelho **não travam** (silêncio ou "tanto faz" assume a opção mais cara e avisa em meia frase) e só a data trava o preço. Depois do preço vem a pergunta da **troca**. A bateria do seminovo só aparece depois da escolha, "últimas unidades" acabou e a cor sai sempre em português. Quem decide é o domínio; a IA repete o `texto_pronto`.

```mermaid
flowchart LR
    A["capacidade"] --> B["condição<br/>(novo ou seminovo)"]
    B --> C["cor"]
    C --> D["data da compra"]
    D --> E["preço (consultar_preco)"]
    E --> F["troca"]
    F --> G["pagamento"]
    A -. "ignorada ou 'tanto faz'" .-> X["sem_preferencia:<br/>vale a mais cara (opcao_mais_cara)"]
    B -. "idem" .-> X
    C -. "idem" .-> X
    D -. "só 'ainda não sei' vale;<br/>sem a data o preço não sai" .-> D
```

```mermaid
sequenceDiagram
    participant C as Cliente
    participant IA as Modelo
    participant CE as consultar_estoque
    participant CP as consultar_preco
    participant V as verificador uma_pergunta
    C->>IA: "quanto tá o iPhone 15 de 256?"
    IA->>CE: modelo + capacidade
    CE-->>IA: etapa condicoes + texto_pronto (sem bateria, sem preço)
    IA-->>C: "Tenho o iPhone 15 256GB rosa nas condições novo e seminovo. Prefere o novo ou o seminovo?"
    C->>IA: "Novo"
    IA->>CE: + condicao novo
    CE-->>IA: uma cor só: opcoes (cor_unica, em português)
    IA-->>C: diz a cor e pergunta a data
    C->>IA: "Amanhã"
    IA->>CP: consultar_preco
    CP-->>IA: preco + texto_pronto (termina na pergunta da troca)
    IA->>V: rascunho com 2 perguntas?
    V-->>IA: reescreva com uma só (1 vez)
    IA-->>C: preço + "Você tem algum aparelho pra dar na troca?"
```

**Domínio (puro).**

| Peça | Onde | O que faz |
|---|---|---|
| `decidir_preco` | `domain/preco_aparelho.py` | Capacidade → condição → cor → data. `FaltaDado.dado` ganhou `"condicao"`; `DoisPrecos` foi removido; `sem_preferencia: frozenset[CampoPreferencia]` substitui `cor_sem_preferencia`. Capacidade ou condição em `sem_preferencia` (só quando há mais de uma opção) saem pela mais cara (**spec 066:** pela `opcao_padrao`, a mais em conta que atende o uso) e entram em `PrecoExato.assumidas` (na ordem das etapas) |
| `opcao_mais_cara(itens, campo)` *(removida na spec 066; `opcao_padrao` ocupa o lugar)* | `domain/preco_aparelho.py` | O item de maior `preco_pix`; empate: o primeiro na ordem do estoque; `ValueError` se vazio |
| `frase_assumida(campo, item)` | `domain/preco_aparelho.py` | Meia frase pronta: condição "te passo o valor do novo; se preferir o seminovo, me avisa"; capacidade "te passo o valor do de 256GB; se preferir outra capacidade, me avisa"; cor "te passo o valor na cor rosa; se preferir outra, me avisa" (cor via `cor_ao_cliente`) |
| `CampoPreferencia.CONDICAO`, `_TOPICOS` | `domain/preferencia.py` | Novo campo de "tanto faz"; tópicos "condicao", "novo", "nova", "seminovo", "usado" |
| `AssuntoPergunta.CONDICAO`, `CAMPO_DO_ASSUNTO` | `domain/repeticao.py` | "Novo ou seminovo?" é um assunto de pergunta (regex `_NA_PERGUNTA`, resposta `_CONDICAO`); `CAMPO_DO_ASSUNTO` mapeia capacidade, condição e cor para o campo de preferência. `_TRAVAM_O_PRECO` agora é só `{DATA}`; os `_PADRAO` de capacidade, condição e cor mandam "assumir a mais cara (o sistema já marcou) e dizer qual em meia frase"; o da data manda enviar a `proxima_pergunta` da ferramenta, sem outra justificativa |
| `pendencias` | `domain/ficha.py` | A **data passa para antes da troca** (`Pendencia.DATA_COMPRA` foi movido no enum; os valores numéricos não mudaram) |
| `PERGUNTA_CONDICAO` | `domain/pergunta_pendente.py` | "Prefere o novo ou o seminovo?" (constante, não é `Pendencia` da ficha) |
| `perguntas_da_resposta`, `mais_de_uma_pergunta` | `domain/perguntas_resposta.py` (novo) | Contam as frases que terminam em "?" de verdade (a URL não conta); o cumprimento curto ("tudo bem?", `e_pergunta_de_cumprimento`) não entra na conta |
| `ultimas_unidades`, `ULTIMAS_UNIDADES_MAX` | `domain/catalogo.py` | **Removidos** |

**`consultar_estoque` (`ferramentas/estoque.py`).**

| Mudança | Detalhe |
|---|---|
| Etapa `condicoes` | *(spec 050: a pergunta vem de `texto_da_pergunta` e, com a bateria pedida, o texto traz uma linha de bateria por cor; ver a seção da spec 050)* `_etapa_condicoes`: com a capacidade escolhida (ou única) e novo e seminovo em estoque, sem condição dita, devolve `condicoes: [{condicao, unidades}]` e `texto_pronto` ("Tenho o <modelo> <cap> <cor única> nas condições novo e seminovo." + `PERGUNTA_CONDICAO`); a cor só entra no texto quando é uma só (`_cor_unica`). Sem preço, sem bateria, sem escassez. A `instrucao` manda enviar o texto como está, sem outra pergunta |
| Bateria depois da escolha | `bateria_pct`, `bateria_informada`, a bateria do `rotulo`, `instrucao_bateria` e o aviso só saem com `condicao == "seminovo"` na consulta, quando todos os itens do resultado são seminovos, com `bateria_minima`, com `"bateria"` em `sem_preferencia` ou com o parâmetro novo `ver_bateria: true` (a IA o passa quando o cliente pergunta da bateria); nas listas de condições e de cores, `baterias_seminovos` leva a bateria dos seminovos só se foi pedida *(spec 050: com cor informada passou a ser `baterias_por_cor`, e `ver_bateria` não grava mais a condição; ver a seção da spec 050)*. `confirmar_item` de seminovo continua trazendo a bateria |
| Fim de `ultimas_unidades` | Some de toda saída (`_opcao`, `_opcoes_visiveis`, `_etapa_capacidades`) e a `_INSTRUCAO_ULTIMAS` saiu |
| Opção assumida | Capacidade, condição ou cor em `sem_preferencia` (`_resolver_preferencias`) vão pela mais cara (**spec 066:** pela `opcao_padrao`, a mais em conta que atende o uso; cada item de `assumida` traz o `motivo`); o campo `assumida` leva as meias frases (`frase_assumida`) |
| Cor | `cor_ao_cliente` em todas as saídas; uma só cor na etapa de opções vem em `cor_unica` (a IA a diz sem perguntar) |

**`consultar_preco` (`ferramentas/preco.py`).**

| Mudança | Detalhe |
|---|---|
| Bloqueio de uma pergunta | *(spec 050: `_com_motivo` virou `_pergunta(estado, Pergunta.X, motivo=True)` sobre `domain/perguntas.py`, e o texto varia com o tom da loja; abaixo, o texto de sempre)* `_bloqueado` + `_com_motivo`: a `proxima_pergunta` já traz a justificativa e termina em "?" ("Para te passar o valor certinho, você prefere o novo ou o seminovo?"; "Pra" no tom leve de `_leve`). Uma frase de justificativa sem "?" faria o gancho `pergunta_final` acrescentar uma **segunda** pergunta (decisão da EQ-249). *Spec 052: `_bloqueado` devolve só os fatos e o `Candidato` com `motivo=preco`; a `proxima_pergunta` saiu* |
| Pergunta final do preço *(spec 052: virou `_passo_final`, que devolve o `Candidato` e não a frase; a ordem abaixo continua valendo)* | `_pergunta_final(estado, perguntar_cor)`: **(1)** próxima pergunta da avaliação do usado pela metade (spec 016); **(2)** a cor, quando os preços das cores são iguais e ela não foi escolhida (spec 029); **(3)** a troca ("Você tem algum aparelho pra dar na troca?", hoje `_pergunta(estado, Pergunta.TROCA)`; `_pergunta_da_troca` e `_pergunta_da_cor` saíram na spec 050, tom leve "pra" sem perfil); **(4)** "Você prefere pagar à vista ou quer que eu faça uma simulação?". A data não entra: sem ela o preço não sai |
| Cor em português | `_atributos` usa `cor_ao_cliente` ("Pink" vira "rosa"); a lista da pergunta da cor (`texto_da_pergunta(COR, cores=...)`, antes `_pergunta_da_cor`) vem de `lista_de_cores`, que já a traz em português |
| Opção assumida | `PrecoExato.assumidas` vira `assumida` na saída e o `texto_pronto` abre com a meia frase capitalizada; a `mensagem` ao modelo (`_USAR_ASSUMIDA`) manda mantê-la |
| `dois_precos` removido | `_dois_precos`, `_opcao`, `_linha_da_opcao` e `_dados_da_opcao` saíram; `preco_pedido._STATUS_COM_VALOR` é só `("preco",)` |

**Resto da cadeia.**

| Peça | Onde | O que faz |
|---|---|---|
| Gancho `repeticao` (`antes`) | `turno/repeticao.py::_marcar_sem_preferencia` | Capacidade, condição ou cor **ignoradas** pelo cliente entram em `ficha.interesse.sem_preferencia` (só se o campo ainda não está na ficha); `consultar_preco` usa a mais cara. A data continua travando. A nota do turno ganhou o rótulo "de novo ou seminovo" |
| `registrar_interesse` | `ferramentas/interesse.py` | `"condicao"` é valor aceito em `sem_preferencia` (só `data_compra` fica fora do enum do modelo). Condição **escolhida** vence o "tanto faz" (`prefs - {CONDICAO}`); o `_campos_da_fala` só atribui um "tanto faz" solto ao último assunto quando o modelo não disse de que campo era (`solto=not da_entrada`), senão a condição seria lida como cor |
| Cor em português no resto | `proposta.py::montar_proposta`, `acordo.py::_aparelho`, `ferramentas/recomendacao.py` (`_item_para_ia`, `_sugerir_upgrade`), `prompt.py::_conhecido` | Todos usam `cor_ao_cliente`. `proposta.mesma_proposta` compara duas propostas normalizando a cor (usada por `confirmar_pedido` e `fechar_acordo`): uma proposta guardada antes da mudança, com "Pink", não vira "a ficha mudou" |
| Verificador | `turno/uma_pergunta.py::falta` | Com `mais_de_uma_pergunta(texto)` devolve a nota "faça uma única pergunta por mensagem...", e a IA reescreve uma vez (laço da spec 017). Não roda em mensagem pronta de ferramenta. `processar_conversa.py::_limpar` devolve agora uma 3-upla `(texto, correcoes, sem_corte)`: os verificadores e o rascunho devolvido à IA usam `sem_corte`; o corte `uma_pergunta` segue como **rede** na versão que sai. Evento `reescrita_pedida` no Raio-X. *Superado pela spec 052: o corte saiu e `_limpar` volta a devolver só `(texto, correcoes)`; se a reescrita não resolver, a resposta sai com duas perguntas e o turno grava `objetivo_nao_cumprido`* |
| Prompt | `templates/sistema_base.md`, `prompt.py::_PERGUNTAS` | Passo 3: etapas do aparelho uma por mensagem, "tanto faz" ou ignorada assume a mais cara em meia frase; estoque lista capacidades, condições, cores, itens (sem bateria); `ver_bateria`; item confirmado pergunta a **data**, não a troca; passo 4 sem escassez; passo 5 com o preço terminando na troca e `proxima_pergunta` enviada como veio. `_PERGUNTAS[DATA_COMPRA]` desceu na ordem do dict (a data antes da troca). *Spec 052: `_PERGUNTAS` e a `proxima_pergunta` saíram; a pergunta de cada passo é a do objetivo do turno* |
| Eval | `evals/metodo_vendas.py`, `evals/passo/checagens_turno.py` | `ultimas_unidades_so_com_marca` virou `sem_ultimas_unidades` (reprova qualquer "últimas unidades" na fala da IA); a lista de nomes do método (`NOMES_METODO`) e o `REGISTRO` mudaram |

**Casos de passo e regressão.** `tests/unit/application/agente/test_conversa_2026_12_14.py` (anonimizado, com as chamadas reais das ferramentas no `FakeLLM`) e os casos `real_2026_12_14_t1`, `_t2` e `_t3` (origem `apontamento:2026-12-14#N`, todos críticos) levaram o conjunto a **48 casos**. Vários casos antigos (`roteiro_*`, `cenario_*`) tiveram só a checagem renomeada ou a fala esperada ajustada (por exemplo os que esperavam os dois preços).

### Voz da loja nas perguntas prontas, seminovo só quando escolhido e bateria por cor (spec 050)

**Visão leiga:** conversa real do dono (2026-12-16, loja demo com perfil descontraído e "bastante emoji"). Três falhas: (1) as perguntas que o código monta (capacidade, condição, cor, data, troca, pagamento) saíam sempre no mesmo tom, mesmo com a loja descontraída; (2) o cliente perguntou "o seminovo tem quanto de % de bateria?" e o sistema gravou na ficha que ele **escolheu** o seminovo, e a IA ainda negou ter a bateria de uma cor que a tinha; (3) a bateria saía como uma lista de percentuais sem dizer de qual cor. Agora: as perguntas prontas vêm de uma função do domínio que escolhe a versão (formal, neutra ou descontraída) pelo tom da loja e põe o emoji pela política dela; pergunta sobre o seminovo não é escolha; e a bateria sai **por cor**, já no texto pronto. De quebra, a loja de ritmo **consultivo** ganha, pelo código, a pergunta do uso antes das opções.

```mermaid
flowchart TD
    R["turno/registro.py<br/>estilo_do_turno"] -->|"grava fonte_estilo, tom_resposta, emoji_resposta"| E[("EstadoAtendimento")]
    E -->|"estilo_da_resposta(estado)"| F["ferramentas/preco.py e estoque.py"]
    F -->|"texto_da_pergunta(pergunta, fonte, tom, emoji)"| D["domain/perguntas.py"]
    D -->|"fonte LOJA: versão pelo tom + emoji se LIVRE<br/>senão: o texto de sempre"| T["proxima_pergunta / texto_pronto / pergunta_pronta"]
    V["ProcessarConversa._voz.respostas.ritmo"] -->|"ContextoFerramentas.ritmo"| F
    F -->|"consultivo, sem uso, ainda não perguntado"| U["etapa uso / FaltaDado('uso')"]
```

| Peça | Onde | O que faz |
|---|---|---|
| Estilo do turno no estado | `estado.py` (`fonte_estilo`, `emoji_resposta`, `uso_perguntado`, `estilo_da_resposta`), `turno/registro.py::processar` | O gancho do registro grava a fonte e a política de emoji junto do `tom_resposta`; sem estilo no turno, zera os dois (as perguntas voltam ao texto de sempre). `estilo_da_resposta` devolve `(fonte, tom, emoji)` já como enums, ou `None` onde o valor não existe ou é inválido; o tom cai no `registro_cliente`, como `tom_da_resposta` |
| Perguntas prontas | `preco.py::_pergunta` e `estoque.py::_pergunta` sobre `domain/perguntas.py::texto_da_pergunta` | `_bloqueado` (`motivo=True`, uma frase só terminada em "?"), `_pergunta_final` (cor, troca, pagamento) e as etapas do `consultar_estoque` (condições e cores sempre; capacidades só com perfil da loja) usam a função. Sem perfil da loja o texto é **idêntico** ao de antes (testes literais). *Spec 052: as ferramentas deixaram de montar a pergunta; o decisor (`proximo_passo._pergunta_modelo`) chama `texto_da_pergunta` com o estilo do estado e a põe no objetivo do turno* |
| Capacidades com perfil | `estoque.py::_etapa_capacidades` | Só com a fonte `LOJA` a etapa traz `pergunta_pronta` (no tom da loja) e a instrução manda terminar com ela, exatamente como está. Sem perfil, segue só a instrução à LLM, sem texto pronto. *Spec 052: a `pergunta_pronta` saiu; a etapa `capacidades` devolve só os fatos e o passo `CAPACIDADE`* |
| Ritmo consultivo | `ContextoFerramentas.ritmo`, `deve_perguntar_uso`, `estoque.py::_etapa_uso`, `preco.py::_bloqueado` | Ritmo `consultivo`, `ficha.uso` vazio e `uso_perguntado` falso: a primeira consulta do `consultar_estoque` vira a etapa `uso`, mesmo com capacidade, condição ou cor já ditas (elas ficam gravadas na ficha e a qualificação segue de onde estava na consulta seguinte; revisão 1 do PR #487) (`texto_pronto` só com a pergunta, instrução para registrar o uso em `registrar_interesse(uso)` e consultar de novo) e o `consultar_preco` devolve `FaltaDado("uso")` com a `proxima_pergunta` do uso. As duas marcam `uso_perguntado`; quem pula a pergunta não a recebe de novo. Exceção (revisão 2): se a consulta traz um aviso ("Não há…") ou a bateria pedida, a resposta sai e o uso fica para a consulta seguinte. `prompt.py::_RITMO[CONSULTIVO]` agora diz que a pergunta do uso é do código ("envie-a como está"). *Spec 052: o uso é o passo `USO` do decisor (regra 5, com `motivo=preco` quando vem do estoque ou do preço) e o `_RITMO` diz que a pergunta vem no objetivo do turno; a etapa `uso` e o `FaltaDado("uso")` não trazem mais o `texto_pronto`/`proxima_pergunta`* |
| Pergunta não é escolha | `domain/repeticao.py::escolheu_condicao`, `estoque.py::_consultar_estoque` | Com `ver_bateria` e `condicao` na entrada, a condição **filtra** a consulta mas só vai para a ficha se `escolheu_condicao(ctx.fala_do_cliente, condicao)`; o gancho `repeticao` também deixou de dar a pergunta da condição por respondida quando a fala é uma pergunta. O prompt (`sistema_base.md`, passo 3 e a regra da bateria) e a descrição da ferramenta mandam não passar `condicao` ao perguntar da bateria |
| Bateria por cor | `domain/estoque.py::baterias_por_cor`, `estoque.py::_linhas_da_bateria`, `_etapa_condicoes`, `_etapa_cores` | Com a bateria pedida (`ver_bateria`, `bateria_minima` ou "tanto faz" na bateria) nas listas de condições e de cores: `condicoes` ganha "A bateria dos seminovos, por cor:" com uma linha "• Cor: bateria 90%" (ou "bateria 92% ou 85%", ou "bateria confirmada na loja" sem o dado) entre a frase e a pergunta; quando **nenhuma** cor tem o dado, uma frase só ("A bateria dos seminovos é confirmada pelo vendedor na loja."), nas duas etapas; `cores` põe a bateria na linha de cada cor com seminovo. A saída traz `baterias_por_cor: [{cor, baterias}]` no lugar de `baterias_seminovos` (que só sobra para seminovo sem cor informada) |
| Aviso de bateria | `estoque.py` (`_INSTRUCAO_SEM_BATERIA_POR_COR`) | Se alguma cor tem o dado, o aviso "vendedor confirma na loja" não sai (a linha da cor sem o dado já diz isso); se **nenhuma** cor tem, `instrucao_bateria` sai no plural, uma vez por aparelho como antes |

**Caso real e regressão.** `tests/unit/application/agente/test_conversa_2026_12_16.py` (anonimizado: a pergunta da bateria não grava o seminovo; escolher o seminovo grava; sem `ver_bateria` grava como antes; bateria por cor nas condições e nas cores; sem aviso quando a cor tem o dado; aviso no plural quando nenhuma tem) e o caso de passo `real_2026_12_16_t2` (origem `apontamento:2026-12-16#2`, crítico: a IA chama `consultar_estoque` com `ver_bateria` e responde com a bateria de cada cor, sem negar o dado). Os testes das perguntas por tom estão em `test_preco_perguntas_por_tom.py` e `test_estoque_etapas.py`; o do domínio em [dominio.md](dominio.md) (seção 39).

### Próximo passo único: uma pergunta por turno (spec 052)

**Visão leiga:** caso real do dono (2026-12-17): o cliente pediu um modelo que a loja não tem, e a IA respondeu "Como posso te chamar **e** quer conferir esse modelo?". A causa estava em dois lugares do código: a busca no estoque mandava "terminar com uma pergunta" (oferecer o modelo parecido) e o gancho do nome mandava perguntar o nome. Eram as duas ordens certas, mas ninguém decidia qual valia, e o `uma_pergunta` não pegou porque só havia um "?". O levantamento ([../levantamentos/2026-12-17-forma-da-resposta.md](../levantamentos/2026-12-17-forma-da-resposta.md)) achou 9 fontes diferentes de "qual é a próxima pergunta" e nenhuma prioridade entre elas. Agora **um único ponto** (o `decidir`, em [dominio.md](dominio.md), seção 41) escolhe o passo do turno. Ganchos e ferramentas passam a dizer só **fatos** ("a loja não tem o 17; há o 17 Pro") e a **levantar a mão** com um `Candidato` ("isto poderia ser o próximo passo"); o código escolhe um e o entrega à IA como "OBJETIVO DO TURNO", com uma pergunta-modelo que ela reescreve com as próprias palavras. Analogia: antes, cinco atendentes gritavam ordens ao mesmo tempo para a vendedora; agora há um gerente de fila que passa um bilhete só.

> **Atualizado pela spec 056.** A primeira resposta sem nome deixou de passar pelo decisor: é a abertura fixa do código (`turno/abertura.py`). Por isso `ModoResposta.FATOS_E_NOME` e `SO_CUMPRIMENTO`, `SituacaoTurno.primeira_resposta` e `_fato_do_adiado` foram removidos, e o ritmo não muda mais o que a primeira resposta faz. O resto do decisor segue igual.

Troca aceita pelo dono (PRD 052): o código **nunca mais cola nem corta** a pergunta. Se a IA não cumprir o objetivo mesmo depois de uma reescrita, a resposta sai como ela escreveu e o evento `objetivo_nao_cumprido` conta a taxa no Raio-X; o caminho para melhorar é o objetivo e o prompt, não voltar a colar.

```mermaid
sequenceDiagram
    participant G as ganchos antes
    participant T as _Turno
    participant D as decidir (domain/proximo_passo.py)
    participant L as LLM
    participant F as ferramenta
    participant V as verificadores
    G-->>T: notas (fatos) + candidatos
    T->>D: montar_situacao + candidatos
    D-->>T: Objetivo (passo, modo, pergunta-modelo)
    T->>L: mensagem de estado com "OBJETIVO DO TURNO"
    L->>F: chama uma ferramenta
    F-->>T: fatos + passo (Candidato)
    T->>D: decidir de novo (candidatos + este passo)
    D-->>T: Objetivo recalculado
    T-->>L: resultado da ferramenta com a chave "objetivo"
    L-->>T: texto final
    T->>V: objetivo.falta e uma_pergunta.falta
    alt sem pergunta, pergunta proibida ou duas perguntas
        V-->>L: nota, a IA reescreve (uma vez por rodada)
    end
    T->>T: _fechar_objetivo: se ainda não cumpriu, evento objetivo_nao_cumprido (o texto sai como está)
```

| Peça | Onde | O que faz |
|---|---|---|
| Decisor | `domain/proximo_passo.py` | `decidir(SituacaoTurno) -> Objetivo`; a ordem de prioridade e os tipos estão em [dominio.md](dominio.md), seção 41 |
| Situação do turno | `turno/objetivo.py::montar_situacao` | Junta ficha, nome conhecido (estado ou primeiro nome do perfil do WhatsApp), `nome_perguntado`, ritmo da voz (a antiga "primeira resposta" saiu da situação na spec 056), `uso_perguntado`, `pular` (`pendencias_a_pular`: assuntos que o cliente ignorou, como o gancho `repeticao`), formas aceitas, estilo do turno e os candidatos. Os casos de parada (handoff pedido, acordo fechado, despedida) saem do estado e das falas (`_candidatos_de_parada`); `chamar_vendedor` e `fechar_acordo` sem erro viram `NENHUM` (`candidato_da_ferramenta`) |
| Laço do turno | `processar_conversa.py::_Turno._decidir`, `_contexto_turno`, `_executar` | Decide uma vez antes do LLM (vai para `mensagem_estado(objetivo=...)`) e de novo depois de cada ferramenta (o objetivo recalculado vai no resultado, na chave `objetivo`; a chave `proxima_pergunta` é filtrada do retorno). `ContextoTurno.objetivo` leva o objetivo em vigor aos verificadores. `ResultadoEntrada.candidatos` (ganchos `antes`) e `ResultadoFerramenta.passo` (ferramentas) são os dois jeitos de levantar a mão |
| Verificador do objetivo | `turno/objetivo.py::falta` (substitui `pergunta_final.falta`) | Sem pergunta onde o objetivo cobra uma (`SEM_PERGUNTA`; **spec 066:** com `Objetivo.pergunta_opcional` não cobra): nota "termine com uma única pergunta ... sobre isto: <pergunta-modelo>". Com pergunta onde ele proíbe (`PERGUNTA_PROIBIDA`: ameaça, contraproposta, handoff, documento): nota "reescreva sem nenhuma pergunta". O cumprimento curto ("tudo bem?") não conta como pergunta (`perguntas_reais`). Confere a **quantidade** de perguntas e, desde a spec 067, o **assunto** da última pergunta quando ele é reconhecido e livre (`FORA_DO_CONJUNTO`; ver a seção "Passos permitidos") |
| Verificador de duas perguntas | `turno/uma_pergunta.py::falta` | Continua como antes (spec 037), mas a nota agora manda manter "a pergunta do objetivo do turno"; não age onde o objetivo proíbe pergunta (o `objetivo.falta` avisa) e a contagem inclui as perguntas emendadas por "e" (`domain/perguntas_resposta.py`) |
| Fechamento do objetivo | `_Turno._fechar_objetivo` | Com a resposta já definida (e que não seja mensagem pronta de ferramenta), confere `falta_do_objetivo`; se falhou, grava `objetivo_nao_cumprido` com `{"falta": "sem_pergunta" \| "duas_perguntas" \| "pergunta_proibida"}` e o texto sai como a IA escreveu. A marca vai pelo passo de fato perguntado (`passo_perguntado`: a alternativa escolhida, senão o preferido): `NOME` marca `estado.nome_perguntado`; `USO`, `uso_perguntado` (antes o gancho `registro` marcava o nome ao dar a ordem). **Spec 067:** a falta pode ser também `fora_do_conjunto`, e a IA perguntando uma alternativa troca o `passo_adiado` pelo preferido; o preferido `NOME`/`USO` não perguntado fica sem a marca (ver a seção "Passos permitidos") |
| Rastro | `_Turno._objetivo_no_rastro` | Evento `objetivo_do_turno` com `{"passo", "origem", "modo", "motivo"}` (spec 066: e `"pergunta_opcional"`; spec 067: e `"alternativas"`, a lista dos passos, e `"assunto_escolhido"`, o passo de que a pergunta da resposta trata ou `None`), **só no rastro** (`ResumoRodada.eventos`): não vai para a tabela `eventos`. A origem é o último candidato do mesmo passo, ou `ficha`, `nome`, `uso` (a regra do decisor) |
| Mensagem de estado | `prompt.py::mensagem_estado(objetivo=...)` | O bloco `OBJETIVO DO TURNO` substitui `PRÓXIMA PERGUNTA` e a lista "Pendências, em ordem"; o parâmetro `formas` e os textos `_PERGUNTAS`/`_pergunta` saíram. Com pendências sobra só "NÃO chame calcular_proposta ainda (faltam N itens). ... siga o objetivo do turno"; o lembrete virou "no máximo uma pergunta, a do objetivo, e no máximo 3 frases" |
| Prompt | `templates/sistema_base.md` | "Escute: responda o que ele pediu e siga o OBJETIVO DO TURNO"; o nome só se pergunta quando o objetivo mandar; os passos do atendimento ficam como referência do negócio ("a pergunta de cada resposta é a do objetivo"). O prefixo cacheado mudou: os snapshots `sistema_loja_demo*.txt` e `estado_ficha_intermediaria.txt` foram regerados |

**O que saiu:** o gancho `pergunta_final` (a colagem da pergunta e o evento `pergunta_acrescentada`), o corte `texto_resposta.uma_pergunta` (e o tipo `uma_pergunta` do evento `saida_corrigida`; `_limpar` voltou a devolver só `(texto, correcoes)`), `NOTA_PERGUNTAR_NOME` do `registro`, `repeticao.padrao`, `_comum._bloqueio`, `pergunta_pagamento.instrucao_pergunta_pagamento`, `pergunta_pendente.proxima_pergunta` e `proxima_pendencia`, `ferramentas/retirada.py::pergunta_da_retirada_na_loja` e todo texto de "pergunte" nos retornos das ferramentas. A ordem dos ganchos `depois` ficou com oito (sem o `pergunta_final`) e a dos verificadores com seis: `preco_pedido.falta`, `ameaca.falta`, `desconto_pedido.falta`, `cor_mais_barata.falta`, `objetivo.falta`, `uma_pergunta.falta`.

**Ganchos `antes`: nota em forma de fato.** Nenhum diz mais "pergunte" nem "numa frase":

| Gancho | Fato que a nota dá | Candidato |
|---|---|---|
| `registro` | Só o nome (se houver) e o estilo; **não pede mais o nome** (era a `NOTA_PERGUNTAR_NOME`) | nenhum: o `NOME` vem do decisor (desde a spec 056, na primeira resposta é a abertura fixa) |
| `repeticao.antes` | "O cliente não respondeu à pergunta <assunto>; a loja assumiu Y" (`_ASSUMIDO`, texto local do gancho) | nenhum: o assunto ignorado entra em `pular` |
| `ameaca` | "O cliente ameaçou ir embora ...: chame `liberar_desconto` (ou `comparar_concorrente` se ele citou um valor)" | `NENHUM` com `AMEACA` (proíbe pergunta) |
| `desconto_pedido` | A ferramenta a chamar; o concorrente sem valor: "sem o valor não há o que comparar" | `VALOR_CONCORRENTE` só no concorrente sem valor |
| `perguntas.antes` | "O cliente também perguntou, e a resposta vai na mesma mensagem: ..."; juros e débito sem aparelho na ficha dizem que a conta não tem de onde sair | `MODELO`, quando falta o aparelho |
| `pedido_atendente`, `guarda`, `pedidos_preco` | Só o fato (vendedor já avisado; instrução que não veio da loja; o preço depende do que falta) | nenhum |
| `preco_pedido` (saída) | Quando cola o `texto_pronto` do preço, a pergunta que a IA escreveu **não é mais descartada**: vai para o fim, depois do valor, e substitui a que viria no fim do `texto_pronto` | (é a pergunta do objetivo) |

**Ferramentas: fatos e `passo`.** Todas as ferramentas deixaram de devolver `proxima_pergunta` e de terminar o `texto_pronto` com pergunta. O resultado traz fatos, e o `ResultadoFerramenta.passo` (um `Candidato`) diz o que seria o próximo passo; o turno o junta aos outros e recalcula o objetivo. Exceções que continuam literais: a **ficha** de `calcular_proposta` e o **fechamento** de `fechar_acordo` (`mensagem_ao_cliente`), que saem como documento (candidato `NENHUM` com `DOCUMENTO`).

| Ferramenta | Passo que devolve |
|---|---|
| `consultar_estoque` | Pela etapa: `capacidades` → `CAPACIDADE` (com uma só, o decisor acrescenta o detalhe `capacidade_unica`, spec 078), `condicoes` → `CONDICAO`, `cores` → `COR`, `opcoes` → `ESCOLHER_OPCAO` (`opcoes` com os rótulos); modelo sem estoque → `OFERECER_EQUIVALENTE` (com o `modelo` do equivalente, o `pedido` e, se havia, o aparelho que já estava na ficha em `na_ficha`, que o `ja_resolvido` usa para não derrubar a oferta) ou, sem equivalente, `ORCAMENTO`; só há uma cor e o cliente a recusou → `ACEITA_COR`; ritmo consultivo, uso ainda não dito → `USO` (com `motivo=preco`, que leva a justificativa) |
| `consultar_preco` | `bloqueado` → `USO`, `CAPACIDADE`, `CONDICAO` ou `DATA`, sempre com `motivo=preco`; `pedir_cor` → `COR`; `preco` → o primeiro que valer: pendência do usado pela metade (`USADO_*`), `COR` (com as `cores`), `TROCA`, ou `PAGAMENTO_TIPO` ("à vista ou simulação") |
| `registrar_interesse`, `confirmar_item`, `registrar_compra` | Só os fatos (`faltam`); o passo vem da ficha (`candidato_da_ficha`) ou da pendência. `registrar_compra` devolve `PAGAMENTO_TIPO`/`PAGAMENTO_PARCELAS`/`DATA` quando recusa algo, e `nao_registrado` + `instrucao` sem a ordem de perguntar. Modelo ambíguo (`ErroFerramenta` com `modelos_no_estoque`) → `MODELO` com as `opcoes` (`ferramentas/__init__.py::_passo_e_extras_do_erro`); **spec 060:** no máximo 3 `opcoes`, e só a marca ("um iPhone") vira `ORCAMENTO` (`so_marca`), sem lista |
| `registrar_usado`, `registrar_leitura_imagem` | `candidato_da_ficha` com a estimativa; leitura da imagem não gravada → `CONFIRMAR_LEITURA_IMAGEM` (devolve `leitura`, o fato, no lugar de `pergunta`) ou `FOTO_NITIDA` |
| `recomendar_aparelho`, `sugerir_upgrade` | `ESCOLHER_OPCAO` (com lista) ou `SEGUIR_COM_RECOMENDACAO` (só o principal); `MARCA` (marca ambígua ou sem estoque da marca; `pedir_marca` perdeu o `texto_pronto`); `VER_UPGRADE` |
| `liberar_desconto`, `comparar_concorrente`, `calcular_proposta` | `ACEITA_OFERTA` ("Vamos prosseguir com essa oferta?" desde a spec 077; antes "Fechamos assim?"); handoff → `NENHUM` com `HANDOFF`; a ficha → `NENHUM` com `DOCUMENTO`; ficha incompleta → o passo da pendência |
| `confirmar_pedido`, `fechar_acordo`, `agendar_retirada` | `ENTREGA` (só com motoboy) ou `HORARIO_RETIRADA` (com `dia` e `funcionamento` no detalhe; sem motoboy a pergunta não oferece entrega que a loja não faz); `FICHA_CORRETA` quando o cliente ainda não confirmou; `NENHUM` com `DOCUMENTO` ou `ACORDO` |
| `registrar_retorno`, `registrar_indicacao` | `DATA_RETORNO`, `INDICAR`, ou `NENHUM` com `DESPEDIDA`; `registrar_retorno` trocou `proximo_passo` por `situacao` (um fato) |
| `enviar_foto` | Mantém `proximo_passo`, agora só dizendo o fato ("foto enviada", "sem foto dessa cor"), sem mandar voltar à pergunta |

Outros fatos novos: o erro genérico de ferramenta virou "Não consegui fazer isso agora." (`MSG_CLIENTE_GENERICA`; antes ele somava "Me conta mais um detalhe pra eu te ajudar certinho?"), e `ErroFerramenta` e `RecusaDeNegocio` podem levar um `passo` nos extras.

**Eval.** `evals/passo/checagens_turno.py` ganhou `_termina_com_pergunta`: o turno cujo objetivo (lido da chave `objetivo` da última ferramenta) é `NENHUM` não precisa terminar em pergunta; turno sem ferramenta não traz o objetivo na transcrição e segue exigindo a pergunta. Casos novos `real_2026_12_17_t1` (a IA pergunta o nome, sem emendar o modelo parecido) e `real_2026_12_17_t2` (a volta ao 17 Pro depois do nome), ambos críticos, origem `apontamento:2026-12-17#1` e `#2`. O teste `tests/unit/agente/test_sem_ordem_de_forma.py` varre ganchos e ferramentas (menos a ficha e o fechamento) atrás de ordem de pergunta ou de tamanho ("pergunte", "termine com", "numa frase"...).

**Caso real e regressão.** `tests/unit/agente/test_caso_2026_12_17.py` (anonimizado, com as chamadas reais das ferramentas no `FakeLLM`), `tests/unit/application/agente/test_processar_objetivo.py` (o laço inteiro: ritmos direto e consultivo, reescrita, `objetivo_nao_cumprido`, `nome_perguntado` que não volta), `tests/unit/agente/turno/test_objetivo_verificador.py`, `test_notas_dos_ganchos.py`, `tests/unit/agente/ferramentas/test_passo_produto.py` e `test_passo_negociacao_fechamento.py`.

### Horário da loja que a IA fala (spec 053)

**Visão leiga:** o dono diz em Ajustes, dia a dia, quando a loja abre ([config-loja.md](config-loja.md#horário-da-loja-em-grade-spec-053)). Antes, o que a IA lia era o texto que ele escrevia: o prompt mostrava `Horários: seg: 09:00-18:00; sab: 09:00-14:00` e o cliente podia receber essa mesma sigla na resposta. Agora o código escreve o horário em frase, nos três lugares em que a IA o usa, sempre pela mesma função do domínio (`texto_do_horario`, [dominio.md](dominio.md) seção 42): **"Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados: fechado"**. Dias seguidos com a mesma faixa se juntam, e o dia fechado é dito (a IA não precisa deduzir pelo silêncio).

| Onde a IA usa o horário | O que mudou | Código |
|---|---|---|
| Resposta pronta do FAQ (`antes` de `turno/perguntas.py`) | O horário geral e o de um dia saem em frase legível e com a observação; `_PerfilDoTurno` passou a expor `horario_observacao`, que o protocolo `PerfilFaq` exige. Texto livre ainda não refeito pela loja continua como antes (`seg: 9h-18h`), só acrescido da observação | `domain/intencoes.py::_responder_horario`, `application/agente/turno/perguntas.py` |
| Bloco da loja do prompt (`sistema[1]`, linha `Horários:`) | `_bloco_loja` chama `texto_do_horario(perfil.horarios, perfil.horario_observacao)` em vez de juntar `dia: faixa`. Exemplo do snapshot da loja demo: `Horários: Segunda, das 9h às 18h; terça a sexta fechado; sábado, das 9h às 14h; domingo fechado` | `application/agente/prompt.py::_bloco_loja`, `tests/unit/agente/snapshots/sistema_loja_demo*.txt` |
| Mensagem de fechamento (a linha `🕘` depois do endereço) | `horarios_legiveis` virou um adaptador fino: lê o texto `dia: faixa; ...` do snapshot do acordo, remonta o mapa e chama `texto_do_horario`; como a limpeza da saída troca `;` por ponto, cada trecho vira uma frase curta (`🕘 Segunda a sexta, das 9h às 18h. Sábado, das 9h às 14h. Domingo fechado`). Dia fechado agora aparece | `application/agente/acordo.py::horarios_legiveis` |

```mermaid
flowchart LR
    P["perfil_loja.horarios<br/>+ horario_observacao"] --> T["domain/horario_loja.texto_do_horario"]
    T --> F["FAQ: responder_faq (HORARIO_DIA)"]
    T --> B["prompt: _bloco_loja (Horários:)"]
    T --> M["mensagem de fechamento: horarios_legiveis"]
    P -.->|"mapa canônico"| R["relógio da loja: situacao_loja<br/>(já lia; não mudou)"]
```

- **Quem decide o que é "horário em frase" é o código.** O modelo só repete o que o FAQ, o prompt ou a mensagem pronta trazem; o teste `test_linha_de_horarios_e_legivel_e_traz_a_observacao` fixa que `seg: 09:00` nunca aparece no bloco da loja.
- **Texto antigo continua funcionando.** Sem grade (texto que a migration não entendeu), `texto_do_horario` devolve `chave: valor; chave: valor` como a loja escreveu, e o FAQ mantém a frase de antes.
- **Tamanho do prompt.** A linha de horários ficou mais longa (dias fechados e observação): `EXTRA_053_HORARIO_CARACTERES = 100` em `tests/unit/agente/test_prompt_metodo.py` (e `EXTRA_053_...` entra no teto de 120% do `test_texto_de_sistema_cabe_em_120_por_cento_do_anterior_ao_m13`). Os dois snapshots do prompt (`sistema_loja_demo.txt` e `sistema_loja_demo_cadastro.txt`) mudaram só nessa linha.
### O código não reescreve a resposta da IA (spec 054)
**Visão leiga:** a spec 052 tirou do código a colagem e o corte da **pergunta**. Sobravam outros ganchos que ainda mexiam no que a IA escreveu: um cortava a frase que falava de troca antes da hora, outro cortava a pergunta ou o valor repetido, outro colava no começo da resposta a frase de "voltei a atender" e dois montavam de novo a resposta quando faltava o preço. Cada um corrigia um caso real, mas o texto que o cliente lia deixava de ser o que a IA escreveu (podia sair truncado, fora de ordem ou com tom diferente). Agora vale o desenho da 052 para tudo: o código dá o **fato** à IA, **confere** o resultado e, se a conferência falhar, pede **uma** reescrita; se ainda assim falhar, a resposta sai como a IA escreveu e fica só um registro (`conferencia_nao_cumprida`). Duas exceções aprovadas no PRD: o **valor em dinheiro** (a rede mínima só acrescenta a frase que o código calculou) e a **ameaça de ir embora sem desconto** (a conversa passa ao vendedor, em vez de o código escrever uma contraproposta).
sequenceDiagram
    participant L as LLM
    participant T as _Turno
    participant V as verificadores (falta)
    participant G as ganchos de saída
    L-->>T: texto final
    T->>V: _conferir (notas e ids dos que falharam)
    alt algum falhou, 1a vez
        T-->>L: nota [Sistema] (reescrita_pedida)
        L-->>T: 2a versão
    end
    T->>V: _entregar: _conferir de novo (so os ids)
    T->>G: _processar_saida (rede minima, aviso de handoff, validacao_saida)
    alt faltas que o texto entregue ainda tem
        T->>T: evento conferencia_nao_cumprida {"faltas": [...]}
    end
    T->>T: zera frase_retorno e envia
| Peça | Onde | O que mudou |
| Rede mínima do preço (**removida na spec 059**) | `turno/preco_pedido.py::processar` | Só **acrescentava** a frase do valor (o `texto_pronto` sem a pergunta final) com `domain/perguntas_resposta.py::inserir_antes_da_pergunta`: antes da **última** frase com pergunta da IA; sem pergunta, no fim, e então entra o `texto_pronto` inteiro. Com preço e estimativa da troca no mesmo turno entram as duas frases, na ordem preço e estimativa. Saíram `_modelos`, `_cita_o_aparelho`, `_frases_que_ficam`, `_modelos_do_usado` e o uso de `separar_abertura`: o gancho não tira mais a frase que cita o aparelho, não reordena e não monta a resposta do zero |
| Rede mínima da cor mais barata | `turno/cor_mais_barata.py::processar` | `_colar` saiu; usa `inserir_antes_da_pergunta` com o `texto_pronto` da oferta |
| `inserir_antes_da_pergunta(texto, frase)` | `domain/perguntas_resposta.py` | Função pura: a frase entra antes da última pergunta de verdade (o cumprimento curto "tudo bem?" e o "?" de uma URL não contam), com o mesmo espaço (simples ou quebra de linha) que separava a pergunta da frase anterior; o resto do texto fica igual |
| Ameaça sem desconto | `turno/ameaca.py::processar` | Não roda mais `contraproposta` nem escolhe entre degrau e cor mais barata: o texto vira o aviso fixo de handoff (`aviso_de_handoff(MOTIVO_NEGOCIACAO)`), o estado ganha `handoff_solicitado` e `motivo_handoff="negociacao"` e grava `saida_corrigida` `vendedor` e `handoff`. `processar` deixou de precisar de `ctx.estoque` e `ctx.config`. A `antes` e a `falta` seguem iguais (a IA tem a chance de chamar `liberar_desconto` antes) |
| Troca presumida | `turno/troca_presumida.py::falta` | Verificador. Ver a seção "Troca presumida" |
| Repetição | `turno/repeticao.py::falta`, `depois` | `falta` junta as duas notas (pergunta de assunto ignorado e valor/aviso já dito, com as mesmas dispensas de antes: o cliente pediu preço ou valor da troca, mensagem pronta, estimativa final, `consultar_preco` no turno); `depois` só grava `ultima_resposta_ia`. Saíram `_tirar`, `_SEPARADOR` e o aviso `pergunta_repetida` |
| Frase de retorno | `turno/retorno.py::antes`, `falta` e `processar_conversa.py::_Turno._entregar` | Ver "Retorno da IA". A frase só é zerada na entrega; se a resposta for descartada ela fica para a próxima rodada |
| Conferência | `processar_conversa.py::_Turno._conferir`, `_pedir_reescrita`, `_faltas_que_saem` | `_conferir` roda os verificadores e devolve `(notas, ids)`; o id é o nome do módulo (`troca_presumida`, `repeticao`, `retorno`...). `_pedir_reescrita` (reescrita, uma por rodada) usa `_conferir`; `_entregar` chama `_conferir` de novo sobre o texto **antes** dos ganchos (porque `repeticao.depois` grava a resposta como a última enviada e `retorno.falta` lê a frase do estado) |
| Evento | `EVENTO_CONFERENCIA_NAO_CUMPRIDA` | `conferencia_nao_cumprida` com `{"faltas": [ids]}`, só quando sobra algum. `_faltas_que_saem` tira `objetivo` e `uma_pergunta` (têm o `objetivo_nao_cumprido`) e, se o código mexeu no texto (`tratado != final`), `cor_mais_barata` e `ameaca` (`preco_pedido` saiu da lista na spec 059: o código não repara mais o preço) (o texto que sai já não é o que falhou). Mensagem pronta de ferramenta não é conferida |
| Ganchos | `turno/__init__.py` | Entrada: `retorno.antes` entra em 8º. Saída: `troca_presumida` e `retorno` saíram da lista; ficam seis (ver "Ciclo de uma rodada"). Verificadores: nove, com `troca_presumida.falta`, `repeticao.falta` e `retorno.falta` antes de `objetivo.falta` |
| Prompt fixo (EQ-396) | `templates/sistema_base.md` | Tirou as ordens de tamanho ("em uma frase", "em meia frase") e alinhou ao código: o `texto_pronto` do preço traz só os valores (a pergunta é a do objetivo do turno), a leitura de imagem a confirmar traz o que se viu e a confirmação vai na pergunta do objetivo. Os snapshots `sistema_loja_demo*.txt` foram regerados; `test_prompt_sem_ordem_de_tamanho.py` fixa a regra |
| Perguntas emendadas (EQ-397) | `domain/perguntas_resposta.py::_e_segunda_pergunta` | A 2ª metade de "X e Y" só abre uma segunda pergunta com **verbo de pergunta** (`quer`, `pode`, `posso`...) ou, se a 1ª também abre com interrogativa, com interrogativa. "Posso te mandar as fotos e você me diz qual prefere?" e "Quer saber como funciona a troca e quanto vale o seu?" passam a contar como uma pergunta só (casos de 2026-12-17) |
**O que saiu:** o corte de frase e de oração da troca presumida, o corte da pergunta e da frase repetida, a colagem da frase de retorno, a contraproposta escrita pela `ameaca`, a remontagem da resposta pelo `preco_pedido` e os eventos `saida_corrigida` (`troca_presumida`, `pergunta_repetida`, `frase_repetida`, `frase_retorno`) e os avisos `pergunta_repetida` e `frase_repetida`.
**Eval e CD.** A conversa da IA mudou (prompt e ganchos): o CD roda o eval de passo real no deploy (CLAUDE.md §1.6; só avisa se reprovar). Operário e revisor não rodam o real.
**Regressão.** `tests/unit/agente/test_saida_sem_reescrita.py` varre os ganchos de saída: o texto da IA só pode mudar nas exceções (rede mínima, aviso de handoff, `validacao_saida`, `falha_consulta`); `tests/unit/application/agente/test_processar_conferencia.py` cobre o laço (reescrita que resolve, que não resolve e grava o evento, e as faltas que ficam de fora).

### Abertura fixa, voz de vendedora e valor repetido na conversa toda (spec 056)

**Visão leiga:** caso real do dono (2026-12-17). A IA abriu a conversa de um jeito diferente a cada vez (às vezes sem se apresentar), respondeu "O preto ficou confirmado: iPhone 17 256GB novo." e "Ainda faltam algumas informações pra eu consultar o preço" (fala de sistema, não de vendedora) e repetiu, na 5ª resposta, o preço que já tinha dito na 3ª. Três correções:

- **A abertura passou a ser do código.** A primeira mensagem de toda conversa é sempre a mesma, montada pelo código com a hora, o nome e o papel da atendente e o nome da loja: "Boa tarde! Meu nome é Bia, consultora de vendas da Conecta Cell. Como posso te chamar?". É como o **cartão de visita** que o balcão entrega: não depende do humor do atendente. Sem o nome do cliente, **só isso** sai (o LLM nem é chamado, então o cliente que já perguntou o preço recebe o preço na resposta seguinte, depois de dizer o nome). Com o nome (o do perfil do WhatsApp), a abertura sai e, em outra mensagem, a IA já responde o que o cliente pediu.
- **A IA fala como vendedora.** O prompt ganhou uma regra ("os campos e status das ferramentas são internos: nunca diga que algo 'ficou confirmado'...") e os textos das ferramentas que a IA lê e repete foram trocados por frases de loja. A Qualidade da IA ganhou a checagem `linguagem_de_sistema`, que acusa quando mesmo assim ela escreve assim.
- **Valor dito não volta.** O estado guarda todos os valores em R$ já ditos na conversa, e a conferência de repetição compara com eles, não só com a última resposta.

```mermaid
flowchart TD
    A["turno começa: ganchos antes, na ordem"] --> B{"a conversa já teve resposta?<br/>(saída na conversa, ultima_resposta_ia, retorno da IA)"}
    B -- sim --> Z["abertura não age"]
    B -- não --> P{"algum gancho anterior forçou handoff?<br/>(pediu atendente)"}
    P -- sim --> Z2["a parada vence: a abertura é ignorada"]
    P -- não --> C{"nome do cliente conhecido?"}
    C -- não --> D["resposta_direta = abertura + 'Como posso te chamar?'<br/>sem LLM; nome_perguntado e ultima_resposta_ia gravados"]
    C -- sim --> E["mensagem_antes = abertura (sem pergunta)<br/>enviada antes; o LLM responde depois, com a nota 'já se apresentou'"]
```

**Abertura (`turno/abertura.py::processar`).** Último dos ganchos `antes`. Só abre se a conversa nunca teve resposta: nenhuma saída na tabela de mensagens (IA ou vendedor; `RepositorioProcessamento.conversa_ja_respondida`, levado em `ContextoTurno.conversa_ja_respondida`), sem `ultima_resposta_ia` e sem retorno da IA (`ia_retornou`, `devolvida_a_ia`, `frase_retorno`), em `_ja_abriu`. Sem nome, guarda o pedido da 1ª mensagem em `pedido_antes_do_nome` (`domain/abertura.pedido_alem_do_cumprimento`; só cumprimento não conta), que no turno seguinte vira nota e detalhe do objetivo `MODELO` e é limpo quando a resposta sai. O texto vem de `domain/abertura.texto_da_abertura` ([dominio.md](dominio.md#19-retirada-na-loja-e-abertura-da-conversa-retiradapy-aberturapy)) com a saudação de `relogio_turno.saudacao(hora_local(ctx.agora))`, `perfil.nome_exibicao`, `nome_atendente` e `papel_atendente`.

| Caso | O que o gancho devolve | O que o turno faz |
|---|---|---|
| Sem nome (`estado.nome_cliente` vazio) | `resposta_direta` com a abertura; estado com `nome_perguntado=True` e `ultima_resposta_ia`; evento `abertura_enviada` `{"com_nome": false}` | `_resposta_direta`: grava usuário + abertura na transcrição e envia pelo canal; **o LLM não é chamado** |
| Com nome (o `registro`, que roda antes, já pôs o primeiro nome do perfil do WhatsApp no estado) | `mensagem_antes` com a abertura (sem pergunta); `ultima_resposta_ia` = abertura; nota `NOTA_JA_SE_APRESENTOU` ("não cumprimente nem se apresente de novo"); evento `abertura_enviada` `{"com_nome": true}` | `_Turno._enviar_antes`: envia a abertura **inteira** (sem quebrar em partes; em áudio se a resposta seria em áudio), grava na transcrição entre a fala do cliente e a mensagem de estado, e o LLM responde em seguida, numa mensagem separada |
| Gancho anterior já forçou handoff (cliente pediu uma pessoa na 1ª mensagem) | ignorado por inteiro, com estado e eventos: `_rodar_antes` pula `resposta_direta` e `mensagem_antes` de quem vem depois de um `forcar_handoff` | só a resposta de parada, sem cumprimento nem apresentação |
| Cartão de contato, mídia que a IA não abre, áudio sem transcrição | os ganchos/atalhos anteriores vencem (`resposta_direta` encerra a cadeia antes) | resposta própria, sem abertura |

- **Emoji:** só com o perfil de atendimento em uso e emoji "poucos" ou "bastante" (`_loja_usa_emoji`); "nenhum", ou sem perfil, sai sem. O emoji é um só (👋), fixo no domínio. Se o perfil proíbe emoji, `sem_emoji_se_proibido` ainda confere no envio.
- **Descarte:** se o cliente escreve enquanto o LLM responde depois de uma `mensagem_antes`, a resposta do LLM pode ser descartada, mas a abertura já saiu: `_Turno._abertura_enviada` a mantém como `ultima_resposta_ia` na restauração, e a rodada seguinte não abre de novo.
- **Decisor:** sem `ModoResposta.FATOS_E_NOME`, `SO_CUMPRIMENTO` e `SituacaoTurno.primeira_resposta` (ver a nota na seção "Próximo passo único").
- **Prompt:** a nota `NOTA_JA_SE_APRESENTOU` só existe com o nome conhecido; sem o nome o LLM não roda na primeira resposta. O `sistema_base.md` ainda diz "Na primeira resposta diga quem você é" (ver as pegadinhas).

**Voz de vendedora (prompt e ferramentas).** `templates/sistema_base.md` ganhou, na lista de regras da conversa, a ordem "Fale como vendedora de loja, sobre o cliente e o aparelho: os campos e status das ferramentas são internos. Nunca diga que algo 'ficou confirmado', 'foi registrado' ou que 'faltam informações para consultar'", com um exemplo ("Vou deixar anotado o iPhone 17 preto, novo"). Sem ordem de tamanho (spec 054). Na mesma mudança, duas frases do prefixo foram encurtadas (bateria do seminovo e o fecho "Estilo e ferramentas"; o teto de tamanho do prefixo é conferido em `test_prompt_metodo.py`); os snapshots `sistema_loja_demo*.txt` e `estado_ficha_intermediaria.txt` foram regerados. Textos de ferramenta trocados (campos `mensagem`, `instrucao`, `aviso`; **as chaves JSON não mudaram**, são contrato com o turno e os testes):

| Onde | Antes | Agora |
|---|---|---|
| `ferramentas/_comum.py` (`_TEXTOS_PENDENCIA`, `ESTOQUE_CONFIRMADO`) | "item do estoque confirmado" | "aparelho que o cliente escolheu" |
| `ferramentas/fechamento.py` (`_apos_confirmar`) e `negociacao.py` (`_APOS_CONFIRMAR`) | "Pedido confirmado pelo cliente" | "O cliente aceitou o pedido" |
| `ferramentas/cliente.py` (`registrar_cliente` sem nada) | "Nada a registrar; siga." | "Nada de novo sobre o cliente; siga a conversa." |
| `ferramentas/estoque.py` (opção única) | "...ela já foi confirmada" | "...então o cliente já fica com ela" (spec 059: só quando ele disse tudo; senão a `mensagem` da etapa `opcao_unica` manda oferecer a opção) |
| `ferramentas/preco.py` (`_BLOQUEADO`) e `negociacao.py` (`_bloqueio_da_ficha`) | "Ainda não posso passar o valor: falta ..." / "a ficha de qualificação está incompleta" | "O valor ainda não sai: antes é preciso ...", com a ordem "não diga ao cliente que faltam informações" |
| `prompt.py::mensagem_estado` (pendências) | "explique que faltam informações" | "não diga que faltam informações: siga o objetivo do turno" |
| `ferramentas/usado.py` (descrição de `registrar_usado`) | "já foi registrado" | "já está na ficha" |

`tests/unit/agente/test_ferramentas_linguagem_de_loja.py` varre os textos `mensagem`/`instrucao`/`aviso` dos resultados das ferramentas nos cenários de teste atrás das expressões de sistema (lista local do teste; a lista oficial é `FRASES_DE_SISTEMA`, em `domain/qualidade/checagens.py`). Ver [qualidade-ia.md](qualidade-ia.md) para a checagem.

**Valor repetido na conversa toda (`turno/repeticao.py`, `domain/repeticao.py`).** O caso: o preço saiu na 3ª resposta e voltou igual na 5ª; a 4ª (sem preço) escondia a repetição, porque a conferência comparava só com a última resposta.

| Peça | O que faz |
|---|---|
| `repeticao.depois` | Além de gravar `ultima_resposta_ia`, soma ao estado os valores em R$ do texto enviado (`valores_em_reais`, formato `"5984.05"`), inclusive nas mensagens prontas (ficha, fechamento): a IA não repete depois o que a ficha mostrou sem o cliente pedir |
| `repeticao.falta` | `frases_repetidas(texto, ultima_resposta_ia, ditos)`: uma frase com valor é repetida se **todos** os valores dela estão em `valores_ditos` ou na última resposta. `_valores_ditos` também lê os valores da `ultima_resposta_ia`, para o estado antigo (sem `valores_ditos`) |
| Dispensas que ficam | O cliente pediu o preço ou o valor da troca (`_cliente_pediu_valor`), mensagem pronta e estimativa final da troca |
| Dispensa que mudou | A dispensa "o turno consultou preço com sucesso" saiu (revisão do PR #494): a saída real das ferramentas de preço sempre traz totais que a IA não diz (total do cartão, débito) e liberava a repetição do caso do "preto". Quem libera agora é a fala do cliente: `_cliente_pediu_valor` reconhece, além do pedido de preço e do valor da troca, uma condição de pagamento (`_PEDE_CONDICAO`: "simula", "débito", "cartão", "pix", "parcela", "à vista", "entrada", "10x"). Valor novo no texto da IA continua mantendo a frase (`frases_repetidas`). |
| Descarte | A resposta descartada devolve `valores_ditos` ao de antes: o valor não chegou ao cliente |

**Eval.** Os 20 casos de 1ª resposta sem nome passariam a ter a abertura como resposta e deixariam de medir a IA. Ajuste: os casos de 1ª resposta ganharam `nome_cliente: "Ana"` (`nome_perguntado: true`), então medem a resposta da IA depois da abertura com nome, e as rubricas dizem que a abertura já saiu numa mensagem separada; os de parada (`roteiro_10_pedido_humano_t1`) seguem sem nome (a parada vence a abertura). Casos novos: `abertura_sem_nome_t1` (`cenario:abertura_sem_nome#1`, crítico, sem rubrica: sai só a abertura do código e nenhuma ferramenta é chamada) e `real_2026_12_17_preto_t4` (`apontamento:2026-12-17#4`, crítico, com a rubrica `fala_como_vendedora` e a checagem `sem_frases_proibidas` com as expressões de sistema). O executor do eval (`evals/passo/executor.py`) registra a fala da IA do histórico como saída antiga da conversa (`adicionar_saida_antiga`), senão todo caso com histórico abriria a conversa de novo; `roteiro_fake.pix_hoje` perdeu a fala inicial pelo mesmo motivo.

**Mudanças de contrato:** `ResultadoEntrada.mensagem_antes`; evento `abertura_enviada` (tabela `eventos`, ver [../database.md](../database.md)); `hora_local` (antes `_hora_local`) é pública em `processar_conversa.py`; `valores_em_reais` é pública em `domain/repeticao.py`; chave nova `valores_ditos` no JSON do estado (sem migration).

### Momento do preço sem colagem e opção única (spec 059)

**Visão leiga:** o dono achava a conversa "engessada". Três coisas faziam isso, e a spec 059 mexe nelas:

- **O código colava o valor no texto da IA.** Quando o cliente pedia o preço e a IA esquecia de dizê-lo, o código enfiava a frase pronta ("O iPhone 16 sai a *R$ 4.999,00*...") antes da pergunta final, e o texto ficava com duas vozes. Agora o código **não cola mais nada**: se a IA esquecer, o sistema pede que ela reescreva (uma vez); se ainda faltar, a resposta sai como ela escreveu e a falta aparece na Qualidade da IA. É a mesma troca de rede de segurança por voz natural já feita na spec 054.
- **Quem insistia não recebia o valor.** Desde a spec 023, por mais que o cliente pedisse, a IA só perguntava o que faltava (capacidade, condição, data). Agora o **1º pedido** continua esperando o produto definido e a data, mas no **2º pedido** o valor sai na hora: o exato se o aparelho já está definido, ou um **"a partir de"** (o menor preço entre as opções que batem com o que o cliente já disse) se ainda falta capacidade, condição ou cor. A pergunta do que falta vem na mesma mensagem.
- **A opção única era confirmada sozinha.** Caso real do dono (2026-12-17, teste local): o cliente disse só "quero um iphone 17 pro max"; o estoque tinha uma única opção (256GB Azul intenso, novo), o sistema a confirmou como escolha do cliente, a IA elogiou "a escolha" e passou para a data, e o cliente nunca escolheu. Agora a IA **oferece** ("No momento só tenho o iPhone 17 Pro Max de 256GB na cor Azul intenso, serve pra você?") e o aparelho só vira escolha quando o cliente aceita; só aí vem o elogio.

```mermaid
flowchart TD
    A["cliente pede o preço<br/>(pede_preco)"] --> B["pedidos_turno: pedidos_sem_valor + 1<br/>(contagem por aparelho)"]
    B --> C{"pedidos_sem_valor >= 2?<br/>(libera_no_segundo_pedido)"}
    C -- "não (1º pedido)" --> D["nota: reconheça o pedido com as suas palavras<br/>e siga o objetivo do turno"]
    D --> E["consultar_preco: como na spec 037<br/>(bloqueado sem capacidade, condição ou data;<br/>pedir_cor; preco quando tudo definido)"]
    C -- "sim (2º pedido)" --> F["nota: o valor sai agora, mesmo sem a data"]
    F --> G["consultar_preco com segundo_pedido=True"]
    G --> H{"produto definido?"}
    H -- sim --> I["preco exato; sem a data: data_pendente=true<br/>e o passo do turno é DATA"]
    H -- "falta capacidade,<br/>condição ou cor" --> J["a_partir_de: menor preço entre as opções que batem,<br/>passo do primeiro dado que falta"]
    I --> K["zera pedidos_sem_valor"]
    J --> L["contagem fica; preco_mostrado não é gravado"]
```

**O que mudou, peça por peça**

| Peça | Arquivo | O que faz |
|---|---|---|
| Decisão do 2º pedido | `domain/preco_aparelho.py` (`libera_no_segundo_pedido`, `menor_preco`, `APartirDe`, parâmetro `segundo_pedido` de `decidir_preco`) | Ver a seção 43 do [dominio.md](dominio.md). `decidir_preco` devolve `APartirDe(item, falta)` onde antes devolvia `FaltaDado("capacidade"/"condicao")` ou `PedirCor`, e a data deixa de segurar o valor exato |
| Contagem | `turno/pedidos_preco.py::processar`, `ferramentas/preco.py::_contagem_do_modelo` | A entrada soma `pedidos_sem_valor` (+ `pedidos_de_preco`, que segue só como métrica); a nota é uma no 1º pedido ("reconheça o pedido com as suas palavras (sem citar valor) e siga o objetivo do turno") e outra do 2º em diante ("o valor sai agora, mesmo sem a data"). A pendência herdada (`preco_pendente`) usa a nota do contador atual. Com outro modelo na `consultar_preco`, a contagem vira `min(contagem, 1)`; sem modelo gravado, a contagem feita passa a valer para o modelo consultado |
| Status `a_partir_de` | `ferramentas/preco.py::_a_partir_de` | `{"status": "a_partir_de", "a_partir_de": {sku, preco_pix, capacidade, condicao, cor}, "faltam": [<dado>], "texto_pronto": "O iPhone 16 sai a partir de *R$ 4.299,00* no Pix (128GB).", "mensagem": ...}`. O valor sai **à vista, já com o desconto dado** (`_a_vista`), como no preço exato. O texto cita a capacidade, " seminovo" quando é seminovo e ", na cor X" quando o que falta é a cor. Sem pergunta no `texto_pronto`: o `passo` do retorno (`CAPACIDADE`, `CONDICAO` ou `COR`, com `cores` no detalhe) é quem leva a pergunta do objetivo. **Não grava `preco_mostrado`** e a contagem fica |
| `data_pendente` | `ferramentas/preco.py::_preco_decidido` | No 2º pedido com o produto definido e sem a data, o status é `preco` com `data_pendente: true`, uma frase a mais em `mensagem` e o passo `DATA`; o valor sai e a pergunta do turno é a da data. Zera `pedidos_sem_valor`. Depois disso, enquanto a data não chega, o mesmo aparelho segue liberado nas consultas seguintes (parcelas, débito), porque `_valor_ja_mostrado` vale como data respondida |
| Opção única oferecida | `ferramentas/estoque.py::_consultar_estoque`, `_disse_tudo`, `_mensagem_opcao_unica`, `_passo_da_etapa` | Com um único item compatível (ou vários novos iguais), a confirmação direta (`sku_confirmado`) só ocorre se o cliente **disse** capacidade, condição e (quando o item tem cor informada) cor, e todas batem (`_disse_tudo`, só pela entrada da ferramenta), ou se a ficha já tinha esse sku confirmado. Senão devolve `etapa: "opcao_unica"`, `opcao` e `mensagem`, **limpa** `sku_estoque_confirmado` e deixa o candidato `Passo.ACEITA_OPCAO_UNICA` ("Serve pra você?", com `opcao`, `sku` e `pedido` no detalhe) |
| Aceite e recusa | `confirmar_item` (já existia) | Aceitou: a IA chama `confirmar_item(sku)`, que grava o item e o elogio (`elogiado`). Recusou: a `mensagem` manda perguntar o que ele queria diferente (cor, capacidade) ou oferecer um modelo parecido; nada fica confirmado |
| Passo novo | `domain/proximo_passo.py` | `Passo.ACEITA_OPCAO_UNICA`; `ja_resolvido` cai quando a ficha já tem sku confirmado ou o modelo da ficha mudou em relação ao `pedido` do candidato |
| Sem colagem | `turno/preco_pedido.py::processar` | Só atualiza o estado: `preco_pendente` (via `_pendencia`) e `estimativa_troca_dita`. Devolve o texto intacto. Saíram `_separar_pergunta`, o uso de `inserir_antes_da_pergunta` e os eventos `saida_corrigida` (`preco_acrescentado`) e `estimativa_troca_acrescentada` (eventos antigos continuam legíveis) |
| Cobrança | `turno/preco_pedido.py::falta` | Continua o verificador (uma reescrita): aceita `preco` e `a_partir_de` com `texto_pronto` (`_STATUS_COM_VALOR`) e cobra o valor da ferramenta e o da estimativa da troca fechada |
| Falta que sobra | `processar_conversa.py` (`_REPARADAS_PELO_CODIGO`) | `preco_pedido` saiu da lista (agora só `cor_mais_barata` e `ameaca`): o código não repara mais o preço, então a falta que sobra depois da reescrita vira `conferencia_nao_cumprida` com `"preco_pedido"` em `faltas`, mesmo que outro gancho tenha mexido no texto |
| Pendência | `turno/preco_pedido.py::_pendencia` | `a_partir_de` e `bloqueado`/`pedir_cor` ligam a pendência. O status `preco` mantém `preco_pendente` quando a IA **não** disse o valor (e só apaga quando o texto traz o R$, quando é mensagem pronta ou com a ficha); a cobrança continua no turno seguinte |
| Qualidade da IA | `domain/qualidade/checagens.py` | Checagem nova `valor_liberado_nao_dito` e `preco_demorou` contando do 2º pedido; ver [qualidade-ia.md](qualidade-ia.md) |
| Prompt | `templates/sistema_base.md` (item 5, "Preço do aparelho") | O valor sai com a data respondida ou no 2º pedido; no 1º, reconhecer o pedido e seguir o objetivo; `a_partir_de` e `data_pendente` explicados; saiu o "mesmo que ele peça de novo" do `bloqueado`. A instrução da opção única vai no resultado da ferramenta, não no prompt |

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant IA as IA
    participant E as consultar_estoque
    participant D as decidir (proximo_passo)
    participant CI as confirmar_item
    C->>IA: quero um iphone 17 pro max
    IA->>E: modelo, sem capacidade, condição nem cor
    E-->>IA: etapa opcao_unica (nada confirmado)
    E->>D: Candidato ACEITA_OPCAO_UNICA
    D-->>IA: objetivo: Serve pra você?
    IA-->>C: No momento só tenho o 17 Pro Max de 256GB na cor Azul intenso, serve pra você?
    alt aceitou
        C->>IA: pode ser
        IA->>CI: sku
        CI-->>IA: confirmado + elogio da escolha
        IA-->>C: elogia e pergunta a data
    else recusou
        C->>IA: queria preto
        IA-->>C: pergunta o que mudaria ou oferece um modelo parecido
    end
```

**Estado novo** (JSON de `fichas.dados`, padrão na leitura, sem migration): `pedidos_sem_valor` (int) e `pedido_valor_modelo` (texto); ver a tabela do estado acima e [../database.md](../database.md).

**Eval e regressão (regra 8 do CLAUDE.md).** Dois casos novos em `backend/evals/passo/casos/`: `real_2026_12_17_opcao_unica_t2` (o caso do dono: `consultar_estoque` chamado, `confirmar_item` **não** chamado, sem "boa escolha", sem R$) e `preco_segundo_pedido_t3` (2º pedido de preço sem a data: `consultar_preco` chamado, o valor de R$ 4.299,00 dito, sem "depende da capacidade"). Três casos antigos (`cenario_compra_em_20_dias_t1`, `roteiro_03_orcamento_t2`, `roteiro_21_tudo_na_primeira_t1`) e o `roteiro_fake.py` ganharam `cor`/`condicao` no estado para que o cliente "diga tudo" e a opção única continue confirmada direto, e o `roteiro_12_troca_t2` passou a trazer a estimativa da troca no texto do histórico (a IA a diz, o código não a cola mais). O teste da conversa real mora em `tests/unit/agente/ferramentas/test_estoque_opcao_unica.py::test_caso_real_2026_12_17_oferece_sem_confirmar`.

**Decisões e desvios da implementação**

- **Cor e "tanto faz".** Com a cor (ou capacidade/condição) em "tanto faz", ou depois da insistência da cor (`vezes_cor_pedida >= 2`), o 2º pedido segue o fluxo antigo (a opção mais cara, dizendo qual), sem "a partir de": o cliente já disse que tanto faz.
- **A condição não dita vale como "novo".** A confirmação direta da opção única aceita a condição dita, o "tanto faz", ou a condição **não dita quando a opção é nova**. A única opção seminova sem a condição dita é oferecida. Motivo: o cliente quase nunca diz "novo"; pela regra literal quase toda conversa ganharia um "serve pra você?" a mais.
- **O ritmo consultivo vem antes.** A pergunta do uso (ritmo consultivo, spec 050) continua antes da oferta e antes do 2º pedido (`decidir_preco` mantém `FaltaDado("uso")` na frente).
- **O "a partir de" conta como preço liberado.** `valor_antes_da_proposta` só olha `bloqueado`, então o "a partir de" não vira violação; o contrário (a IA não dizer o valor liberado) é a checagem nova.

### Lista de modelos limitada a 3 e só a marca vira orçamento (spec 060)

**Visão leiga:** caso real do dono (2026-12-18, produção): a cliente pediu "uma sugestão de iPhone para minha mãe" e disse que era para trabalho. Em vez de recomendar, a IA despejou **35 iPhones** do estoque e perguntou "qual aparelho você está procurando?". O combinado é no máximo 3 opções por mensagem. A causa estava no código: "iPhone" não é um modelo, mas casava com o começo do nome de todos os iPhones do estoque, e o sistema devolvia até 40 nomes com a ordem "ofereça todas, sem deixar nenhuma de fora" (pensada para os horários de retirada, que já vêm limitados a 3). Agora:

- **Só a marca** ("um iPhone", "tem Samsung?", "celular Samsung") **não é modelo**: nenhuma lista sai; o objetivo do turno vira saber o orçamento (**desde a spec 063, antes do orçamento vem a pergunta do uso**, se o cliente ainda não a respondeu) e a IA chama `recomendar_aparelho` (que pergunta o valor, recomenda até 3 opções ou, sem resposta, mostra 3 opções de entrada).
- **Nome que bate com vários modelos** ("Galaxy S" com S22, S23, S24 e S25 no estoque): a IA recebe só os **3 mais novos** e pergunta qual.
- **Modelo que a loja não tem**: o erro deixou de listar o estoque; manda chamar `consultar_estoque` com o modelo dito, que já diz que não tem e oferece até 3 equivalentes.

**Como funciona (técnico).**

| Peça | Arquivo | Papel |
|---|---|---|
| `so_marca(texto)` | `backend/app/domain/estoque.py` | A marca, quando o texto é só ela (via `catalogo.inferir_marca`, ignorando artigos e "celular", "aparelho", "modelo", "smartphone"); `None` se cita modelo ("iPhone 15", "A15") ou linha ("Galaxy S"). O artigo "a" **não** é ignorado: "Galaxy A" é uma linha. Ver [dominio.md](dominio.md), seção 44 |
| `resolver_modelo` | `backend/app/domain/estoque.py` | Texto que é só a marca casa com todos os modelos dela no estoque: 1 modelo, resolvido; 2 ou mais, `ModeloAmbiguo`; nenhum, `ModeloForaDoEstoque` (antes "um iPhone" e "celular Samsung" caíam em "fora do estoque") |
| `mais_novos(modelos, precos, n=3)` e `MAX_MODELOS_OFERECIDOS` | `backend/app/domain/estoque.py` | Os 3 mais novos: maior `catalogo.ano_lancamento` primeiro (sem ano, no fim), empate pelo maior `preco_pix` no estoque, depois o nome |
| `_modelo_da_loja` | `backend/app/application/agente/ferramentas/_comum.py` | Compartilhado por `consultar_estoque`, `consultar_preco` e `registrar_interesse`. Ambíguo e `so_marca`: `PedidoSemModelo` (era `ErroFerramenta` até a spec 062) com `Candidato(Passo.ORCAMENTO, "so_marca")` e `marca=...`, **sem** `modelos_no_estoque`, com a mensagem `_SO_A_MARCA` (não liste o estoque; chame `recomendar_aparelho`). Ambíguo de verdade: `modelos_no_estoque` = `mais_novos(...)` (nomes de exibição, no máximo 3). Fora do estoque: mensagem sem a lista "Modelos no estoque agora". `_MAX_MODELOS_LISTADOS` (40) e `_lista` foram removidos; `_estoque_dos_modelos` devolve o maior `preco_pix` de cada modelo com unidade |
| `_passo_e_extras_do_erro` | `backend/app/application/agente/ferramentas/__init__.py` | Só separa o `passo` dos extras do `ErroFerramenta`. Até a spec 062 também achava o ambíguo pelo texto "mais de um modelo" e tirava a ordem "Pergunte ao cliente qual deles"; isso saiu, o ambíguo agora é `PedidoSemModelo` com o passo explícito |
| `marca_pedida` (gancho) e `EstadoAtendimento.marca_pedida` | `backend/app/application/agente/turno/marca_pedida.py`, `estado.py` | Revisão do PR #498 (EQ-464): só a marca não entra na ficha, então a marca dita na 1ª mensagem se perdia até a recomendação (caso real: "sugestão de iphone" e, 2 mensagens depois, "mais pra trabalho mesmo": saía aparelho de outra marca). Gancho de entrada logo depois do `registro` (antes da `abertura`, que pode responder sem o LLM): em toda mensagem em que `marca_desejada` devolve uma marca grava `estado.marca_pedida` (a última dita vale); `MarcaAmbigua` e fala sem marca não mudam nada. Campo novo no estado (`str \| None`, sem migration; estado antigo lê `None`). `recomendacao._marca_pedida` procura a fala do turno, o modelo da ficha e `estado.marca_pedida`, nessa ordem |
| `ja_resolvido` do `ORCAMENTO` | `backend/app/domain/proximo_passo.py` | Verdadeiro com `ficha.orcamento_max` preenchido: quem já disse o valor não ouve a pergunta de novo, e o turno segue pela recomendação |
| Prompt | `templates/sistema_base.md` (item 3) | Acrescenta: só a marca também não é modelo; chame `recomendar_aparelho` do mesmo jeito (com o orçamento, se já disse) e nunca liste o estoque. Os snapshots `sistema_loja_demo*.txt` foram regerados |

```mermaid
flowchart TD
    A["IA chama consultar_estoque / consultar_preco / registrar_interesse<br/>com o modelo que o cliente disse"] --> B["resolver_modelo(texto, estoque)"]
    B -- "um modelo" --> C["segue o fluxo normal"]
    B -- "fora do estoque" --> D["consultar_estoque: nao_tem + até 3 equivalentes<br/>(registrar_interesse: _nao_tem_o_modelo)"]
    B -- "ambíguo" --> E{"so_marca(texto)?"}
    E -- sim --> F["so_a_marca (erro=false): passo ORCAMENTO, sem lista<br/>a IA chama recomendar_aparelho"]
    E -- "não (ex.: Galaxy S)" --> G["modelo_ambiguo (erro=false): passo MODELO<br/>com os 3 mais novos (mais_novos)"]
```

**Eval e regressão (regra 8 do CLAUDE.md).** `backend/evals/passo/casos/real_2026_12_18_lista_de_modelos_t3.json` (crítico, com rubrica `orcamento_sem_lista`): a cliente pede sugestão de iPhone, diz "mais pra trabalho mesmo"; a IA chama `consultar_estoque(modelo: "iPhone")` (desde a spec 062 o caso não exige mais a ferramenta) e a resposta não pode listar modelos (`sem_frases_proibidas` para nomes de iPhone, "Qual aparelho você está procurando", "Não consegui" (spec 062) e "R$") e faz uma pergunta só, o orçamento. O caso usa 6 iPhones no estoque (o teste de unidade usa os 35). Testes: `tests/unit/agente/ferramentas/test_lista_de_modelos.py` (caso real, preço e interesse só com a marca, ambíguo com 4, com 2, listas do objetivo com no máximo 3) e `tests/unit/domain/test_estoque_lista_de_modelos.py` (`so_marca`, `mais_novos`, `resolver_modelo` com a marca).

**Decisões e desvios da implementação** (também na tech-spec 060)

- "Mais novos" é pelo ano de lançamento (`catalogo.ano_lancamento`), não pelo número do modelo: o número não se compara entre linhas (A21 contra S24).
- `registrar_interesse` com modelo fora do estoque segue pelo `_nao_tem_o_modelo` (até 3 equivalentes), sem passar pelo erro do `_modelo_da_loja`.
- O `ja_resolvido` do `ORCAMENTO` vale também para o `ORCAMENTO` do `_nao_tem` (sem equivalente) quando a ficha já tem `orcamento_max`.

### Só a marca sem erro, com condição (spec 062)

**Visão leiga:** na spec 060 "só a marca" e "nome de vários modelos" passaram a não listar o estoque, mas ainda voltavam como **erro** da ferramenta. No caso real do dono (2026-12-18) isso fez a IA dizer "Não consegui" à cliente, quando nada tinha dado errado: ela só não sabia ainda qual modelo. Agora esses dois casos são **caminho normal**: a ferramenta responde que falta o modelo, a IA segue com a pergunta do orçamento ou das opções. E quem diz "iPhone seminovo" ainda é "só a marca", e a condição fica guardada para a recomendação.

**Como funciona (técnico).**

| Peça | Arquivo | Papel |
|---|---|---|
| `PedidoSemModelo(mensagem, passo, condicao=None, **extras)` | `backend/app/application/agente/contexto.py` | Exceção nova, **fora** da hierarquia de `ErroFerramenta` de propósito: `erro=True` marca o turno nos registros, na qualidade da IA e no eval |
| `_modelo_da_loja` | `ferramentas/_comum.py` | Levanta `PedidoSemModelo` no só a marca (`Candidato(ORCAMENTO, "so_marca")`, extra `marca`, `condicao_citada(texto)`; `_SO_A_MARCA` ganha " com condicao=seminovo" quando há condição) e no ambíguo (`Candidato(MODELO, "modelo_ambiguo", {"opcoes": ...})`, extra `modelos_no_estoque`, no máximo 3). Fora do estoque segue `ErroFerramenta` |
| `_sem_modelo` e `CatalogoFerramentas._rodar` | `ferramentas/__init__.py` | Captura `PedidoSemModelo` e devolve (conteúdo, estado, `erro=False`, passo): `{"status": "so_a_marca" \| "modelo_ambiguo", ...extras, "instrucao": mensagem}`; no só a marca soma `condicao` (`"novo"`/`"seminovo"`/`None`). Sem `mensagem_ao_cliente`. Se a condição foi citada e `ficha.interesse.condicao` está vazia, o estado devolvido já a leva. `_com_nova_tentativa` deixa a exceção subir sem repetir |
| `so_marca`, `condicao_citada`, `_palavras` | `backend/app/domain/estoque.py` | `so_marca` ignora palavras de condição ("novo(s)/nova(s)", "lacrado(s)", "seminovo(s)", "semi novo", "usado(s)"), o plural da marca ("iphones") e recusa "redmi"/"poco" (`_LINHAS_DE_MARCA`). `condicao_citada`: novo/lacrado dão `NOVO`; seminovo/usado dão `SEMINOVO`; nenhuma ou as duas, `None`. Ver [dominio.md](dominio.md), seção 44 |
| `resolver_modelo` e `_chaves` | `backend/app/domain/estoque.py` | `so_marca` passa a ser checado **antes** do iPhone conhecido; `_chaves` acrescenta o nome sem a marca que ele já traz ("Redmi" casa com "Xiaomi Redmi Note 13") |
| `_recomendar_aparelho` | `ferramentas/recomendacao.py` | `condicao = _condicao_opcional(entrada) or ficha.interesse.condicao`: a condição citada na marca vale quando a IA não manda a dela |
| Eval | `real_2026_12_18_lista_de_modelos_t3.json` | Perde `ferramenta_chamada(consultar_estoque)` (o caso mede o resultado, não a ferramenta) e ganha "N[aã]o consegui" nas frases proibidas |

```mermaid
flowchart TD
    A["IA chama a ferramenta com o modelo dito"] --> B["_modelo_da_loja: resolver_modelo"]
    B -- "só a marca (com ou sem condição)" --> C["PedidoSemModelo: so_a_marca<br/>passo ORCAMENTO, condicao citada"]
    B -- "nome de vários" --> D["PedidoSemModelo: modelo_ambiguo<br/>passo MODELO, 3 mais novos"]
    B -- "fora do estoque" --> E["ErroFerramenta (segue erro)"]
    C --> F["_rodar: erro=false, sem mensagem_ao_cliente,<br/>condição vai para a ficha se vazia"]
    D --> F
    F --> G["IA pergunta o orçamento ou as opções<br/>e chama recomendar_aparelho com a condição"]
```

O passo da spec 052 (objetivo do turno) continua vindo do `passo` da exceção, como na 060. Sem migration, rota nem variável de ambiente. O prompt não mudou; o CD roda o eval real porque as ferramentas do agente mudaram (`backend/scripts/mudancas.py`). A EQ-471 (marca pedida mais recente que o modelo da ficha, marcadores de posse) ficou **fora** desta spec.

### Conversas modelo no prompt, duas cores em frase e uso antes do orçamento (spec 063)

> **Superado em parte pela spec 065.** O `texto_pronto` das cores (`_etapa_cores`) e do `pedir_cor` (`_pedir_cor`) **não vai mais à IA**: ela recebe `cores` (e `nao_tem`, `cor_pedida_inexistente`) e escreve a frase; as frases desta tabela, com o corte `len(cores) == 2`, ficam em `frase_reserva` do preço (o estoque não tem reserva). A ficha e o fechamento passam a dizer "lacrado" (ver "Números em vez de frases prontas (spec 065)").

**Visão leiga:** o dono revisou conversas reais e achou que a IA falava "com cara de formulário": o prompt era uma lista de proibições e um único exemplo de frase. Três ajustes, sem mudar nenhuma regra de negócio (preço, troca, desconto, fechamento):

- **Cinco conversas modelo** no fim do prompt fixo: cliente direto, cliente que pechincha, cliente que não sabe o aparelho (compra para a mãe), cliente formal com troca e o fechamento com dúvida depois do acordo. Mostram o jeito de conduzir de um bom vendedor, não um roteiro: os valores aparecem como lacunas entre colchetes (`[preço à vista]`) porque só as ferramentas os trazem, e cada fala da IA traz, entre parênteses, a ferramenta chamada e o objetivo do turno que ela seguia.
- **"Lacrado" e duas opções numa frase.** Na fala da IA, aparelho novo é "lacrado" (os textos que o código monta, como a ficha e o fechamento, continuam dizendo "novo"). Com duas opções (cores, capacidades) o vendedor fala numa frase ("A gente tem de 256GB e de 512GB."); com três ou mais, lista.
- **Quem não sabe o aparelho é perguntado antes.** Quem diz só "um iPhone" ou "um celular pra minha mãe" ouve primeiro para que vai usar, depois o orçamento (a regra é do decisor, ver [dominio.md](dominio.md), seção 45).

**Como funciona (técnico).**

| Peça | Arquivo | Papel |
|---|---|---|
| Seção `# Conversas modelo` | `backend/app/application/agente/templates/sistema_base.md` (fim do arquivo, depois de `# Estilo e ferramentas`) | As 5 conversas, copiadas de `docs/specs/063-conversas-modelo/exemplos.md` (o teste lê esse arquivo). Prefixo continua **idêntico para todas as lojas** e cacheável; nada entra na mensagem de estado nem no bloco da loja. Ganhou ~1,3 mil tokens no prefixo (US$ 0,005 a 0,01 a mais por conversa no Sonnet 5.5, segundo a tech-spec). Os snapshots `sistema_loja_demo*.txt` foram regerados |
| Regras de estilo | `sistema_base.md` ("Como conversar" e "Estilo da conversa") | Duas opções dentro da frase, três ou mais em lista (no máximo 3 para capacidades e modelos; as cores saem todas no `texto_pronto`); "lacrado" só na fala da IA; o exemplo da voz de vendedora virou "Vou deixar anotado o iPhone 17 preto, lacrado" |
| `LACUNA` e `_LACUNA` | `texto_resposta.py` | Regex `\[[^\[\]\n]{1,40}\]`. Em `validar_saida`, depois dos termos proibidos e antes da chave Pix, a **frase** com colchetes é apagada (`_apagar_frases`; se o texto ficar vazio entra `FRASE_NEUTRA`), menos a que é parte de uma mensagem pronta da rodada (`ContextoSaida.mensagens_prontas` e `fechamento`) e a correção `lacuna` entra no evento `saida_corrigida`. É a rede de segurança caso a IA copie `[preço à vista]` do exemplo |
| `_etapa_cores` | `ferramentas/estoque.py` | Com **exatamente 2 cores** e sem a bateria pedida, o `texto_pronto` é `Tem nas cores X e Y.` (com `nao_tem`: `Não temos Rosa nessa versão, mas temos nas cores X e Y.`). O prefixo "Dessa capacidade tenho só o seminovo." continua antes. Com 3 ou mais cores, ou com a bateria pedida (uma linha por cor, inclusive o caso sem dado), a lista de antes |
| `_pedir_cor` | `ferramentas/preco.py` | Duas cores: `Tem nas cores X e Y.` seguida da frase do valor (`O valor muda conforme a cor...`); com cor inexistente, `Não temos Rosa nessa versão, mas temos nas cores X e Y.`; no 2º pedido do valor, a frase da insistência + `Tem nas cores X e Y.`. Três ou mais: a lista, como antes ("Temos:" ou "São essas:") |
| `juntar_em_frase` | `backend/app/domain/cores.py` | `"Preto e Branco"` / `"Preto, Azul e Rosa"` (ver [dominio.md](dominio.md), seção 29) |
| Regra `_uso_antes` | `backend/app/domain/proximo_passo.py` | Candidato `MARCA` ou `ORCAMENTO` (origem diferente de `estoque`), ficha sem modelo, uso nem dito nem perguntado: o objetivo é `USO` e o candidato fica **adiado** para o turno seguinte. Vale em qualquer ritmo (antes só o consultivo perguntava o uso, e só sem candidato) |

```mermaid
flowchart TD
    A["Cliente: 'to querendo um iphone'"] --> B["IA chama consultar_estoque(modelo=iPhone)"]
    B --> C["so_a_marca: Candidato(ORCAMENTO, so_marca)"]
    C --> D{"_uso_antes?<br/>sem modelo, uso nem dito nem perguntado"}
    D -- sim --> E["decidir: Passo.USO, orçamento adiado<br/>(uso_perguntado = true)"]
    E --> F["IA: 'Vai usar mais pra quê?'"]
    F --> G["turno seguinte: recomendar_aparelho(uso=...)"]
    G --> H["o orçamento adiado volta: IA pergunta o valor"]
    D -- não --> I["ultimo candidato: orçamento como antes"]
```

**Eval e regressão.** Caso novo `backend/evals/passo/casos/so_marca_pergunta_uso.json` (crítico, origem `apontamento:2026-12-18`, rubrica `uso_antes_do_orcamento`): "to querendo um iphone", sem modelo na ficha e uso não perguntado; a resposta tem **uma** pergunta, a do uso, sem perguntar o valor, sem listar modelo nem citar preço (`sem_frases_proibidas` para "investir", "Qual valor", "orçamento", nomes de iPhone e "R$"). Com ele o eval passa a **58 casos** (52 críticos). O caso `real_2026_12_18_lista_de_modelos_t3` ganhou `uso_perguntado: true` no estado: ele mede o orçamento (que vem depois do uso) e, sem o campo, o decisor perguntaria o uso. Testes novos: `tests/unit/domain/test_proximo_passo_uso_antes.py`, `tests/unit/agente/ferramentas/test_cores_em_frase.py`, `tests/unit/agente/test_prompt_conversas_modelo.py`, `tests/unit/agente/test_texto_resposta_lacuna.py` e o laço em `tests/unit/application/agente/test_processar_objetivo.py`; os testes de cores, de estoque, de preço e do `test_proximo_passo.py` que esperavam a lista de duas cores (ou o orçamento direto) foram ajustados.

Sem migration, rota nem variável de ambiente. O prompt e as ferramentas mudaram: o CD roda o eval real (`backend/scripts/mudancas.py`).

### Números em vez de frases prontas (spec 065)

**Visão leiga:** até aqui o código montava frases inteiras (o preço, a lista de cores, a recomendação, a estimativa da troca) e mandava a IA copiá-las "como estão". A resposta saía metade com a voz do código, metade com a da IA, e o cliente percebia a emenda. Agora as ferramentas de produto devolvem **só os dados** (valores, opções, condições) e a IA escreve a frase com as palavras dela, no tom da conversa. Quem continua mandando em todo número é o código, e com **conferência**: antes de a resposta sair, o código confere cada valor em reais. Valor que não veio de uma ferramenta nem do próprio cliente é um erro (e arredondado conta como erro: R$ 4.200 quando a ferramenta disse R$ 4.199): a IA reescreve uma vez; se errar de novo, o cliente recebe a frase que o código montava antes, e a correção fica registrada. A analogia é a de uma vendedora que escreve o bilhete à mão, mas passa por um caixa que confere cada número no bilhete com a nota fiscal antes de entregar.

Outras três mudanças: no preço a IA é obrigada a dizer o **à vista no Pix** e o **parcelamento** (vezes e valor da parcela); a estimativa da troca perdeu a frase da "pré-análise"; e a ficha de confirmação e a mensagem de fechamento passam a dizer "**lacrado**" no lugar de "novo" (a fala da IA já dizia desde a spec 063). Ficam como antes, com `texto_pronto`, as ferramentas de negociação (`liberar_desconto`, `comparar_concorrente`, o `desconto_oportunidade` de `registrar_compra`); o conferidor aceita os valores delas.

**Como funciona (técnico).**

```mermaid
flowchart TD
    A["consultar_preco / consultar_estoque /<br/>recomendar_aparelho / registrar_usado"] -->|"só dados + frase_reserva"| B["laço (_Turno): tira frase_reserva do JSON<br/>(a IA nunca a vê; self._ferramentas guarda)"]
    B --> C["IA escreve a frase"]
    C --> D["valores.falta: valor sem origem?<br/>preco_pedido.falta: Pix e parcela exatos?"]
    D -->|"falta"| E["reescrita (uma vez)"]
    E --> F["valores.processar (gancho de saída)"]
    D -->|"ok"| F
    F -->|"ainda sem origem + reserva no turno"| G["texto = frase_reserva + pergunta final da IA"]
    F -->|"ainda sem origem, sem reserva"| H["tira as frases do valor (sem_frases)"]
    F -->|"tudo com origem"| I["texto da IA intacto"]
    G --> J["evento saida_corrigida: valor_sem_origem"]
    H --> J
```

| Peça | Arquivo | Papel |
|---|---|---|
| `valores_da_resposta`, `valores_permitidos`, `valores_sem_origem` e auxiliares (`valores_do_cliente`, `valores_no_json`, `frases_com_valor_sem_origem`) | `backend/app/domain/valores_conferidos.py` (novo; funções puras, `Decimal` com 2 casas; ver [dominio.md](dominio.md), seção 46) | Acha o dinheiro num texto: com "R$" vale qualquer formato (`R$4.199`, `R$ 4199,00`); sem "R$" só milhar com ponto (`4.199`, `4.199,00`) ou centavos com vírgula (`399,90`); número seguido de unidade (`GB`, `mAh`, `x`, `%`, `mm`...) nunca é dinheiro. A comparação é **exata** (sem tolerância) |
| `antes` | `turno/valores.py` | Gancho de entrada (6º dos `antes`, antes de `pedidos_preco`): grava em `estado.valores_do_cliente` os números das falas do turno (`4000`, `3.899,90`, `R$ 4.200`, `4 mil`, `5k`), máximo 20, os mais recentes. Qualquer número do cliente vale: o que ele falou ele conhece |
| `falta` | `turno/valores.py` | Verificador (`valores`, depois de `retorno.falta` e antes de `objetivo.falta`): valor em R$ do texto fora das origens permitidas. A nota de reescrita lista os valores citados e os certos das ferramentas do turno (até 12), ou, sem ferramenta no turno, manda chamar a do preço ou dizer que o vendedor confirma |
| `processar` | `turno/valores.py` | Gancho de saída (4º dos `depois`, depois de `ameaca` e **antes** de `cor_mais_barata`, que cola um valor calculado fora do JSON da ferramenta, e de `repeticao.depois`). Só age se o texto que vai sair ainda tem valor sem origem e não é mensagem pronta (ficha, fechamento): com `frase_reserva` no turno o texto vira a **última** reserva mais a pergunta final da IA (só se a reserva não tem pergunta e a da IA não tem valor sem origem); sem reserva, `sem_frases` tira as frases do valor. Evento `saida_corrigida` com `{"tipo": "valor_sem_origem"}` |
| `FRASE_RESERVA` | `texto_resposta.py` | Chave `frase_reserva` do resultado da ferramenta. `processar_conversa.py` a tira do JSON que vai à IA (como a `proxima_pergunta`) e a mantém em `self._ferramentas`; `valores` entra em `_REPARADAS_PELO_CODIGO` (quando o gancho de saída trocou o texto, a falta `valores` não vira `conferencia_nao_cumprida`; sobra o evento `saida_corrigida`) |
| `valores_do_cliente` | `estado.py` | Tupla de textos `"4000.00"`; estado antigo sem a chave lê `()` (sem migration) |

**Origens permitidas** de um valor (`valores._permitidos`): todo número com cara de dinheiro no JSON dos resultados de ferramenta **do turno** (campos e os `texto_pronto` que ficam; inteiro solto como parcelas e capacidade não conta), `estado.valores_ditos`, a `ultima_resposta_ia` (estado antigo), `valores_do_cliente`, `ficha.orcamento_max`, `preco_mostrado`, `ultima_proposta`, `acordo`, `confirmacao` (**spec 077:** o tamanho do desconto não é origem: sai dos resultados, desses dados do estado e do que já foi dito), os números das falas do turno e os dos textos do perfil da loja (endereço, CEP: "Av. Paulista, 1.578" não é R$ 1.578,00). A `frase_reserva` é tirada do que vai à IA e achada pela saída **em qualquer nível** do resultado (`texto_resposta.sem_frase_reserva`/`frase_reserva_em`): a da estimativa da troca vem dentro de `estimativa_troca`.

**O que cada ferramenta devolve agora** (a frase que ela montava vai para `frase_reserva`; o campo `mensagem`/`instrucao` diz à IA como escrever):

| Ferramenta | Dados novos (spec 065) |
|---|---|
| `consultar_preco` (`status: preco`) | `preco_pix`, `parcelamento` e `cartao` (`parcelas`, `valor_parcela`, `parcela_sem_juros`, `sem_juros_so_no`; **sai a `frase_sem_juros`**), `aparelho` (`modelo`, `capacidade`, `condicao`, `cor` só quando é para citá-la, `bateria_pct` do seminovo, `garantia`), `assumida` agora **lista** `{campo, escolhida, outra?}` |
| `consultar_preco` (`a_partir_de`, `pedir_cor`) | `a_partir_de` com `preco_pix`, `modelo`, `capacidade`, `condicao`, `cor` e `faltam`; `pedir_cor` com `cores`, `insistencia`, `cor_pedida_inexistente` (também com `frase_reserva`) |
| `consultar_estoque` (cores e condições) | etapa `cores`: `modelo`, `cores` (cor, condição, unidades), `nao_tem` (**lista** das cores pedidas que não existem), `condicao_unica`, `baterias_por_cor`; etapa `condicoes`: `modelo`, `condicoes`, `cor_unica`; itens: `outras_opcoes` (era `outras`, uma meia-frase). Sem `frase_reserva` (não há valor a proteger) |
| `recomendar_aparelho` | `principal`, `acima`, `abaixo` ou `opcoes` (aparelho, motivo, preço à vista) e `frase_reserva`; `sem_marca` traz `marca_nome` |
| `registrar_usado` (`estimativa_troca`) | `tipo: "estimado"`, `usado`, `valor` (só se a loja mostra), `troca_vira_desconto: true` (a loja não mostra o valor do usado: a IA diz só que a troca entra como desconto), `diferenca` (o preço com a troca; sem a data da compra vem `None`) e `frase_reserva`. **Sai a frase da pré-análise.** A estimativa já dita traz só os valores, sem `tipo` |

**Preço obrigatório** (`turno/preco_pedido.py`, reescrito): com `consultar_preco` `status=preco` liberado no turno, o texto precisa trazer o `preco_pix` e o `cartao.valor_parcela`, exatos (a nota fala "o à vista no Pix, R$ X (em _negrito_)" e "o parcelamento, Nx de R$ Y"); no `a_partir_de`, só o `a_partir_de.preco_pix`; a troca que cobre o aparelho (`com_troca.troca_cobre_o_aparelho`) não exige nenhum. Sai a comparação com o primeiro R$ do `texto_pronto`. A estimativa da troca é reconhecida pelo dado `estimativa_troca.tipo == "estimado"` (aqui e em `repeticao._estimativa_do_turno`), e a nota exige a avaliação do usado só quando o `valor` existe. A Qualidade da IA (`valor_liberado_nao_dito`) lê o `preco_pix` e mantém o `texto_pronto` só para as conversas gravadas antes da spec (ver [qualidade-ia.md](qualidade-ia.md)).

**"Lacrado" na ficha e no fechamento** (`acordo.py::_condicao_ao_cliente`): só a palavra mostrada ao cliente muda (`novo` vira `lacrado`; o seminovo segue); o dado gravado no acordo continua `novo`. O `rotulo` das opções do estoque segue como estava.

**Prompt.** `sistema_base.md` e as descrições das ferramentas param de mandar "envie o `texto_pronto`" para as quatro ferramentas e passam a descrever os campos novos (Pix em negrito e parcelamento obrigatórios, valor exato, duas opções em frase corrida e três ou mais em lista, bateria só do seminovo). As notas do pedido de preço (`turno/pedidos_preco.py`) também. A conversa modelo 4 perdeu a pré-análise. O prompt cresceu ~730 caracteres (folga própria `EXTRA_065_PRODUTO_*` em `test_prompt_metodo.py`) e os snapshots (`sistema_loja_demo*.txt`, `snapshot_definicoes.json`) foram regerados.

**Eval.** Caso novo `backend/evals/passo/casos/preco_escrito_pela_ia_t3.json` (crítico, origem `spec:065`, 1 rubrica): "quanto fica?" com o preço liberado; exige `consultar_preco`, os valores `R$ 4.299,00` e `R$ 278,58` ditos (`valores_esperados_ditos`), nenhum arredondamento (`sem_frases_proibidas`: "4.300", "uns 4"...), todo valor vindo de ferramenta (`valores_vindos_de_ferramenta`) e uma pergunta só. O eval passa a **59 casos** (53 críticos, 6 desejáveis, 48 com rubrica, 11 sem). Casos antigos com `texto_pronto` no histórico ficam como estão (são o histórico daquela conversa).

**Testes novos:** `tests/unit/domain/test_valores_conferidos.py`, `tests/unit/agente/turno/test_valores.py`, `tests/unit/application/agente/test_processar_valores.py` (o laço com `FakeLLM`: erra duas vezes e sai a reserva), `tests/unit/agente/ferramentas/test_produto_sem_texto_pronto.py`, `test_estoque_sem_texto_pronto.py`, `test_recomendacao_e_troca_sem_texto_pronto.py`, `tests/unit/application/agente/test_acordo_lacrado.py`, `tests/unit/agente/test_prompt_sem_texto_pronto_de_produto.py`; vários testes de preço, estoque, recomendação e troca foram reescritos para os dados no lugar da frase.

Sem migration, rota nem variável de ambiente. O prompt e as ferramentas mudaram: o CD roda o eval real (`backend/scripts/mudancas.py`) quando o dono publicar.

### Objetivo como intenção: pergunta opcional e opção mais em conta (spec 066)

**Visão leiga:** na conversa de 2026-12-19, no simulador, o cliente perguntou duas vezes "o iPhone 16 é melhor que o 15?" e a IA ignorou as duas: voltou para a pergunta do passo ("qual capacidade?"). Era a regra da spec 052 (toda resposta termina com a pergunta do objetivo) sendo obedecida ao pé da letra, mesmo quando o cliente acabou de perguntar outra coisa. A regra agora é uma **intenção**, não uma obrigação cega: quando o cliente pergunta ou só comenta ("show", "legal"), a IA responde primeiro e a pergunta do passo fica **opcional por uma resposta**; na resposta seguinte, como a anterior já não teve pergunta, volta a ser obrigatória. O segundo defeito: no "tanto faz" a IA assumia a opção **mais cara**; agora assume a **mais em conta que atende o uso**, e quem conta que vai tirar muita foto, gravar vídeo ou jogar recebe o aparelho de **256GB** sem que a IA pergunte a capacidade (e ela diz qual assumiu).

**Como funciona (técnico).**

```mermaid
flowchart TD
    A["Turno começa: _Turno._conversar<br/>(_estado_antes = estado carregado)"] --> B["_decidir: montar_situacao<br/>calcula pergunta_livre"]
    B --> C{"pergunta_livre?"}
    C -- sim --> D["Objetivo.pergunta_opcional<br/>texto_do_objetivo traz PERGUNTA_OPCIONAL"]
    C -- não --> E["Objetivo como antes<br/>(pergunta obrigatória)"]
    D --> F["LLM responde o cliente primeiro"]
    E --> F
    F --> G["objetivo.falta: com pergunta_opcional<br/>não devolve SEM_PERGUNTA"]
    G --> H["DUAS_PERGUNTAS e PERGUNTA_PROIBIDA<br/>seguem iguais"]
```

| Peça | Onde | O que faz |
|---|---|---|
| `pergunta_livre` | `turno/objetivo.py::_pergunta_livre` | Verdadeiro quando **as três** valem: (1) a resposta anterior da IA (`estado.ultima_resposta_ia`) teve pergunta de verdade (`perguntas_reais`); (2) o cliente perguntou (`e_pergunta_do_cliente` em alguma fala do turno) **ou** a ficha não mudou desde o começo do turno (`ContextoTurno.ficha_no_inicio == estado.ficha`); (3) o passo não é o do preço travado pela data: o último candidato do turno, ou o `passo_adiado`, não tem `detalhe["motivo"] == "preco"`. Sem `ultima_resposta_ia` (primeira resposta depois da abertura): falso |
| `Objetivo.pergunta_opcional` | `domain/proximo_passo.py::_objetivo` | `pergunta_livre` **e** passo diferente de `NENHUM`. `cobra_pergunta` fica falso; `texto_do_objetivo` põe `PERGUNTA_OPCIONAL` antes da pergunta-modelo (ela continua no texto). O passo `NENHUM` não muda: pergunta proibida segue proibida |
| `ContextoTurno.ficha_no_inicio` | `processar_conversa.py::_contexto_turno` | `(self._estado_antes or self._estado).ficha`: a ficha **antes** dos ganchos e das ferramentas. Não é gravada no estado |
| Verificador | `turno/objetivo.py::falta_do_objetivo` | Com `pergunta_opcional` não cobra a pergunta (`SEM_PERGUNTA`); `DUAS_PERGUNTAS` e `PERGUNTA_PROIBIDA` continuam |
| Rastro | `_Turno._objetivo_no_rastro` | O evento `objetivo_do_turno` ganha `pergunta_opcional` (só no rastro, como o resto do evento) |
| Opção padrão | `domain/preco_aparelho.py::opcao_padrao`, `capacidade_pelo_uso` | Ver [dominio.md](dominio.md), seção 47. Substituem `opcao_mais_cara` (e `_cor_mais_cara` de `ferramentas/estoque.py`) |
| `consultar_estoque` | `ferramentas/estoque.py::_capacidade_do_uso`, `_resolver_preferencias`, `_assumida` | Capacidade em aberto (fora do `sem_preferencia`), mais de uma capacidade disponível dentro do orçamento e `capacidade_pelo_uso` não nula: a consulta segue para as condições como se a capacidade tivesse sido escolhida (a ficha a guarda; a escolha do cliente depois substitui) e `assumida` traz `{campo: "capacidade", escolhida, motivo: "uso"}`. O "tanto faz" usa `opcao_padrao` com os usos da ficha. Todo item de `assumida` ganhou `motivo`: `"uso"` ou `"sem_preferencia"` |
| `consultar_preco` | `ferramentas/preco.py::_consultar_preco`, `_preco_decidido`, `_dado_assumido` | Passa `usos=usos_de(estado.ficha.uso)` ao `decidir_preco`. Com `PrecoExato.capacidade_pelo_uso`, grava a capacidade na ficha **só se** o modelo da ficha é o do preço, e `assumida` leva `motivo: "uso"` na capacidade (as outras ficam `sem_preferencia`). A meia frase da reserva diz "(pelo uso que você me contou)". `_USAR_ASSUMIDA` manda dizer qual foi a escolha e que o cliente pode pedir outra |
| `repeticao.py` | `turno/repeticao.py::_ASSUMIDO` | A nota da pergunta ignorada deixou de dizer "a loja assumiu a mais cara": diz a mais em conta que atende o uso (capacidade), a condição mais em conta e a cor mais em conta. Ignorada com o uso dito sai `motivo: sem_preferencia` (256GB do mesmo jeito) |
| Prompt | `templates/sistema_base.md` ("Escute" e passo 3), descrições de `consultar_estoque` e `consultar_preco` | "Responda primeiro o que ele perguntou ou comentou (se você não tem o dado, diga que o vendedor detalha)"; "quando o objetivo disser que a pergunta é opcional, faça-a só se couber; fora isso, continua obrigatória"; o passo 3 deixou de mandar "assuma a opção mais cara" e descreve `assumida` e o `motivo`. O prefixo cacheado cresceu cerca de 700 caracteres (folga `EXTRA_066_INTENCAO_*` em `tests/unit/agente/test_prompt_metodo.py`); os snapshots `sistema_loja_demo*.txt` e `snapshot_definicoes.json` foram regerados |
| Eval | `evals/passo/checagens_turno.py::_sem_pergunta_a_cobrar` | O `termina_com_pergunta` também não cobra o turno cujo objetivo traz `PERGUNTA_OPCIONAL` (lido do texto da chave `objetivo` da última ferramenta, como já fazia com o `NENHUM`) |

**Eval.** Quatro casos novos, origem `spec:066`: `intencao_pergunta_do_cliente_t2` (crítico; a fala real de 2026-12-19, rubrica `trata_a_pergunta`), `intencao_comentario_do_cliente_t2` (desejável; "show", rubrica `reacao_curta_sem_questionario`), `intencao_capacidade_pelo_uso_t2` (crítico; "quero ele pra tirar muita foto e fazer vídeo", exige `consultar_estoque`, rubrica `diz_a_capacidade_assumida`) e `intencao_tanto_faz_condicao_t2` (crítico; "tanto faz", exige a consulta, rubrica `assume_a_mais_em_conta_e_diz_qual`). No modo falso os casos da pergunta e do comentário medem só a estrutura (os verificadores ficam desligados com o `FakeLLM`); a parte semântica é do juiz no eval real. O conjunto vai a **63 casos** (56 críticos, 7 desejáveis, 52 com rubrica, 11 sem).

**Testes novos:** `tests/unit/domain/test_opcao_padrao.py`, `tests/unit/domain/test_proximo_passo_pergunta_opcional.py`, `tests/unit/agente/turno/test_objetivo_pergunta_opcional.py` (a `_pergunta_livre` caso a caso: dois turnos seguidos, informação nova, preço travado), `tests/unit/application/agente/test_processar_pergunta_opcional.py` (o laço com `FakeLLM`: o cliente pergunta, a IA responde sem pergunta e não há `reescrita_pedida`), `tests/unit/agente/ferramentas/test_capacidade_pelo_uso.py`, `tests/unit/agente/test_prompt_objetivo_intencao.py` e `tests/unit/evals/passo/test_casos_intencao.py`; ajustes em `test_consultar_preco_trava.py`, `test_estoque_sem_texto_pronto.py`, `test_estoque_etapas.py`, `test_sem_preferencia.py`, `test_preco_aparelho*.py` e `test_repeticao.py`.

Sem migration, rota nem variável de ambiente. O prompt e as ferramentas mudaram: o CD roda o eval real (`backend/scripts/mudancas.py`) quando o dono publicar.

**Avaliação local do dono (2026-12-19, rodada de correção).** (1) O prompt perdeu o limite "2 ou 3 frases" e o lembrete "no máximo 3 frases"; a pergunta do próximo passo nasce do que a IA acabou de dizer, com o motivo de perguntar (`_COMO_PERGUNTAR`: "escreva-a ligada ao que você disse, com o motivo de perguntar"), nunca colada no fim. (2) Regra nova: não repetir o que o cliente disse nem narrar o raciocínio; com um problema (ex.: loja fechada no dia pedido), dizer a consequência e propor a saída (o próximo dia aberto). Conversas modelo 1, 3 e 4 com o gancho e a 5 com a loja fechada. (3) `domain/perguntas_resposta.tem_interrogacao`: com a ficha alterada no turno, só o "?" de verdade libera a pergunta; a palavra de pergunta no começo ("quanto antes melhor", "é pra trabalho") só vale com a ficha parada. (4) `MENSAGEM_PARTE_LIMITE` 200 e `MAX_PARTES` 4: textos longos saem em mais mensagens. Eval: 65 casos (2 da conversa do dono). **Spec 076:** em cor, capacidade e novo ou seminovo a instrução e o prompt deixaram de pedir o motivo (ver "O "sim" do cliente, do jeito que ele fala (spec 076)").

### Passos permitidos: preferido e alternativas (spec 067)

**Visão leiga:** o cliente diz "quero o iPhone 15, preciso dele pra segunda" e a IA, obediente ao objetivo da spec 066, responde e pergunta a capacidade, sem tocar na data que ele acabou de dar. Um vendedor de verdade pegaria o gancho. Agora o objetivo traz o passo **preferido** e até **2 alternativas** (só entre assuntos que não dependem uns dos outros). A IA escolhe o assunto que melhor encaixa no que o cliente disse e faz **uma** pergunta só; se a alternativa foi a escolhida, o preferido volta como objetivo na mensagem seguinte. Se a IA perguntar um assunto livre que não está no conjunto (por exemplo a troca antes de o preço sair), o código pede **uma** reescrita. A lógica do que é alternativa está em [dominio.md](dominio.md), seção 48; aqui está o lado do turno.

**Como funciona (técnico).**

```mermaid
sequenceDiagram
    participant D as decidir (domain)
    participant T as _Turno
    participant L as LLM
    participant V as objetivo.falta (verificador)
    D->>T: Objetivo(preferido + alternativas)
    T->>L: mensagem de estado com "Ou, se encaixar melhor..."
    L-->>T: resposta com UMA pergunta
    T->>V: assuntos_da_pergunta(última pergunta real)
    alt algum assunto no conjunto, não reconhecido ou trazido pelo cliente
        V-->>T: sem falta
    else todos os assuntos fora do conjunto (e algum não é do cliente)
        V-->>T: FORA_DO_CONJUNTO (reescreve uma vez)
    end
    T->>T: _fechar_objetivo: assunto_escolhido
    Note over T: alternativa escolhida: passo_adiado = preferido; a marca vai para o passo perguntado
```

| Peça | Onde | O que faz |
|---|---|---|
| `preco_dito` | `turno/objetivo.py::_preco_dito` e `montar_situacao` | `estado.preco_mostrado is not None` ou `estado.proposta_apresentada`; só então troca e pagamento entram como alternativas |
| Conjunto permitido | `domain/proximo_passo.py::alternativas_do_turno` | Preferido + até 2 alternativas; ver [dominio.md](dominio.md), seção 48 |
| `falta_do_objetivo(objetivo, texto, textos_do_cliente=())` | `turno/objetivo.py` | Depois de `SEM_PERGUNTA`, `PERGUNTA_PROIBIDA` e `DUAS_PERGUNTAS`, devolve `FORA_DO_CONJUNTO` quando **nenhum** dos assuntos citados pela **última** pergunta real (`assuntos_da_pergunta`, spec 068) é o preferido ou uma alternativa e algum dos citados o próprio cliente não trouxe nas falas do turno (`ctx.textos`: se ele perguntou da troca, responder e perguntar da troca não é fugir); a nota cita o primeiro assunto que o cliente não trouxe. Uma pergunta com dois assuntos passa se um deles é permitido. Só age com o preferido em `PASSOS_LIVRES`: nos passos fixos (`DATA_RETORNO`, entrega, `FICHA_CORRETA`, `USADO_CAPACIDADE`, opções do estoque) a pergunta da IA traz palavras de outro assunto e o classificador se confundiria. Não age em mensagem pronta nem onde a pergunta é proibida |
| Nota de reescrita | `turno/objetivo.py::_nota_fora_do_conjunto` | "a sua pergunta é sobre <assunto>, que ainda não é a hora. Faça uma única pergunta, sobre <preferido ou alternativas>, e mantenha o resto do que já disse"; a reescrita é uma só (o laço de sempre); se insistir, o texto sai e o evento `objetivo_nao_cumprido` ganha `fora_do_conjunto` |
| `assunto_escolhido(objetivo, texto)` | `turno/objetivo.py` | O assunto da última pergunta real que vale como perguntado (spec 068): o preferido, se a pergunta o cita (mesmo ao lado de uma alternativa: nada fica adiado); senão a primeira alternativa citada; `None` sem pergunta, assunto não reconhecido, fora do conjunto ou preferido fixo. Vai para o rastro (`_Turno._assunto_escolhido`) |
| Preferido de volta | `processar_conversa.py::_fechar_objetivo` | Se `assunto_escolhido` é uma alternativa (`escolhido is not objetivo.passo`) e o preferido não é `NOME` nem `USO`, o `passo_adiado` do estado vira um `Candidato` do preferido (origem de `origem_do_objetivo`, mesmo detalhe), e o `decidir` o devolve como preferido no turno seguinte (o `ja_resolvido` o derruba se o cliente já respondeu). Exceção: com o nome ainda pendente, a regra do nome do `decidir` vem antes do adiado, e o preferido adiado entra só como alternativa (EQ-524). Com `NOME` ou `USO` como preferido e uma alternativa escolhida, o adiado não é trocado e a marca `nome_perguntado`/`uso_perguntado` **não** é gravada: o passo volta sozinho |
| Rastro | `_Turno._objetivo_no_rastro` | `objetivo_do_turno` ganha `alternativas` (lista de valores de `Passo`) e `assunto_escolhido` |
| Prompt | `templates/sistema_base.md` ("Escute") | A IA lê o objetivo com alternativas: escolhe o assunto que encaixa melhor no que o cliente acabou de dizer, fica no preferido quando nada puxa outro, uma pergunta só ligada ao que disse, nunca pergunta assunto fora do objetivo. A conversa modelo 1 (`docs/specs/063-conversas-modelo/exemplos.md`, copiada no prefixo) mostra a IA escolhendo a data como alternativa à cor quando o cliente diz "to com pressa". O prefixo cresceu cerca de 600 caracteres (folga `EXTRA_067_ALTERNATIVAS_*` em `tests/unit/agente/test_prompt_metodo.py`); os snapshots `sistema_loja_demo*.txt` foram regerados |
| Eval | `evals/passo/checagens_turno.py::_pergunta_no_conjunto`, `conjunto_do_objetivo` | Checagem `pergunta_no_conjunto`: lê o texto do objetivo da última ferramenta (`conjunto_do_objetivo` reconhece o passo preferido e as alternativas pelas descrições `_DESCRICAO` e pela frase `_OU_ALTERNATIVA` do domínio, sem copiar texto) e reprova só quando nenhum assunto livre reconhecido (`assuntos_da_pergunta`) está no conjunto e algum não foi trazido pelo cliente (`turno.cliente`, a mesma regra do código, spec 068), com o preferido livre. Sem objetivo na transcrição, sem pergunta ou com assunto não reconhecido, passa |

**Eval.** Três casos novos, origem `spec:067`, todos críticos e com rubrica: `alternativas_capacidade_ou_data_t2` (o cliente diz modelo e data na mesma fala; a IA trata a data e pergunta a capacidade ou outra do conjunto), `alternativas_cartao_depois_do_preco_t4` (preço já dito, o cliente escolhe a cor e pergunta do cartão; a pergunta pode ser pagamento ou troca) e `alternativas_troca_so_depois_do_preco_t2` (o preço ainda não saiu: perguntar a troca antes dele reprova; controle de que troca e pagamento não estão no conjunto). Todos usam `pergunta_no_conjunto`. No modo falso (`FakeLLM` com `roteiro_fake`) medem só a estrutura. O conjunto vai a **68 casos** (61 críticos, 7 desejáveis, 57 com rubrica, 11 sem); a estimativa do eval real com o modelo do CD ficou em US$ 0,34 (valor registrado na tech-spec da 067), abaixo do teto de US$ 1,00.

**Testes novos:** `tests/unit/domain/test_proximo_passo_alternativas.py`, `tests/unit/domain/test_assunto_pergunta.py`, `tests/unit/agente/turno/test_objetivo_alternativas.py` (`falta_do_objetivo`, nota, `assunto_escolhido`), `tests/unit/application/agente/test_processar_alternativas.py` (o turno com `FakeLLM`: alternativa sem reescrita e preferido de volta, troca antes do preço reescrita uma vez, reescrita que insiste grava o evento, assunto não reconhecido passa, nome não marcado), `tests/unit/agente/test_prompt_alternativas.py` (o "Escute" e a conversa modelo com a alternativa), `tests/unit/evals/passo/test_casos_alternativas.py` e novos casos em `test_checagens_turno.py`.

Sem migration, rota nem variável de ambiente. O prompt e o verificador mudaram: o CD roda o eval real (`backend/scripts/mudancas.py`) quando o dono publicar.

### Só grava a escolha que o cliente fez (spec 069)

**Visão leiga:** na conversa de teste de 2026-12-19 a IA recomendou dois aparelhos (o iPhone 16e e o iPhone 15) e o cliente só perguntou "qual dos 2 é melhor para tirar foto?". Mesmo assim a IA mandou gravar e confirmar o iPhone 15 preto, como se ele tivesse escolhido. Depois o cliente disse "pode ser o iphone 16 então" (ele queria dizer o 16e) e a IA gravou o iPhone 16, bem mais caro; e um "quais tem disponível?" virou "tanto faz" para a cor. Agora o código só aceita gravar o que o cliente **realmente escolheu**: pergunta nunca é escolha; escolha é citar o modelo oferecido, dizer "o primeiro", "o mais barato" ou aceitar a oferta única ("pode ser"). Um modelo **parecido** com o oferecido ("16" no lugar de "16e") não vale: a IA mostra os dois, com o preço de cada um, e pergunta qual ele quer. É a mesma ideia que já valia para troca, data e pagamento (seção anterior "Só grava o que o cliente disse"), agora para o aparelho.

**Como funciona (técnico).**

```mermaid
sequenceDiagram
    participant C as Cliente
    participant R as recomendar_aparelho
    participant E as EstadoAtendimento
    participant L as LLM
    participant F as registrar_interesse / consultar_estoque / confirmar_item
    participant P as prova_escolha
    participant D as domain/escolha
    R->>E: oferecidos = lista (principal, acima, abaixo)
    C->>L: fala do turno (fala_do_cliente)
    L->>F: chama com modelo, capacidade, cor, condicao...
    F->>P: provar_interesse / provar_item
    P->>D: ler_escolha(fala, oferecidos)
    alt Escolheu ou a fala cita o valor ou ja estava na ficha
        P-->>F: valor provado (grava)
    else Parecido
        P-->>F: RecusaDeNegocio (mostre os dois com o preco)
    else sem prova
        P-->>F: valor fica de fora + nao_registrado + instrucao
    end
```

| Peça | Onde | O que faz |
|---|---|---|
| `Oferecido`, `Escolheu`, `Parecido`, `NaoEscolheu`, `ler_escolha` | `domain/escolha.py` (ver [dominio.md](dominio.md), seção 49) | A leitura da fala, pura: o que ela escolhe entre os aparelhos oferecidos |
| `estado.oferecidos` | `estado.py` (tupla de dicts, padrão `()`; no JSON, lista) | Os aparelhos da **última** recomendação, na ordem em que a IA os escreve (`posicao` 1..n). Estado antigo lê vazio, sem migration |
| Quem grava `oferecidos` | `ferramentas/recomendacao.py::_oferecidos` | `recomendar_aparelho` (principal, acima e abaixo; também a sugestão sem orçamento, `opcoes`, quando a IA perguntou o orçamento e o cliente não deu valor) e `sugerir_upgrade` (o upgrade vira o único oferecido, para o "quero esse" depois dele). Cada recomendação **substitui** a anterior |
| `provar_interesse(modelo, capacidade, condicao, cor, estado, ctx) -> Provado` | `ferramentas/prova_escolha.py` | Cada valor passa se (1) a fala o cita (`cita_modelo`, `capacidades_citadas`, `cita_condicao`, `cita_cor`), (2) é igual ao da ficha do mesmo modelo, ou (3) vem do oferecido que o cliente escolheu. Pergunta que cita dois ou mais valores do mesmo tipo ("o 16e ou o 15?") não prova nenhum. O que fica sem prova vira `None` e entra em `Provado.nao_registrado` (rótulos "modelo", "cor", "capacidade", "condição"). Com `ctx.fala_do_cliente is None` (eval, testes antigos, chamada interna) tudo passa. **Spec 076:** há um 4º caminho para capacidade, condição e cor (não para o modelo): com o modelo igual ao da ficha, o valor aceito pelo "sim" à última pergunta da IA (`valores_aceitos`) |
| `provar_item(item, estado, ctx, itens_do_modelo) -> bool` | `ferramentas/prova_escolha.py` | Pode confirmar este SKU? Passa com fala `None`, SKU já confirmado, aceite da oferta única de uma rodada anterior (`_aceitou_a_oferta`, a regra da spec 059), `Escolheu` com o mesmo SKU (o oferecido escolhido de **outro** SKU não encerra a conferência: "quero o 16e preto" com o 16e branco oferecido segue para os atributos), ou, se a fala não é pergunta, cada atributo provado; a cor ou a capacidade que o cliente não disse valem quando são **únicas** entre os itens disponíveis do modelo, e a condição não dita vale se o item é novo (o esperado) ou a única do modelo |
| `escolha_do_turno`, `oferecidos_do_estado` | `ferramentas/prova_escolha.py` | Ajudantes: `ler_escolha` sobre a fala do turno (`NaoEscolheu` fora da conversa) e a tupla de `Oferecido` do estado |
| `instrucao_nao_registrado`, `MENSAGEM_ITEM_NAO_ESCOLHIDO` | `ferramentas/prova_escolha.py` | Um texto só para as três ferramentas: "O cliente ainda não escolheu: <rótulos>. Não presuma: responda o que ele perguntou e só registre depois que ele escolher." Sem verbo de pergunta (spec 052: a pergunta vem do objetivo) |
| `fala_do_cliente` | `processar_conversa.py` (montagem do `ContextoFerramentas`) | Passa a incluir o `pedido_antes_do_nome` (o pedido da 1ª mensagem, respondida só pela abertura fixa): o modelo que ele disse ali também prova o aparelho no turno seguinte |
| `ignoradas` | `domain/repeticao.py` | Cor e capacidade não contam como pergunta ignorada quando a fala pergunta que opções existem ("quais tem disponível?", "quais cores tem?", "tem de quanto?"): `_perguntou_das_opcoes`, como já valia para a condição. Assim o gancho `repeticao` não grava o "tanto faz" que o cliente não disse |

**Por ferramenta.**

| Ferramenta | Antes | Agora |
|---|---|---|
| `registrar_interesse` | Gravava o que a IA mandasse | `ler_escolha` devolveu `Parecido` -> `RecusaDeNegocio` (`_recusar_parecido`: o oferecido com o Pix dele, o preço do modelo citado, "a partir de" se há mais de um, ou "a loja não tem"; "não registre nenhum dos dois, mostre os dois com o preço de cada um"); a recusa vale **uma vez**: não recusa quando o modelo citado já é o da ficha ou quando a `ultima_resposta_ia` já citou os dois modelos (a pergunta "qual dos dois" foi feita; `_ja_perguntou_qual_dos_dois`). Modelo sem prova -> só orçamento e uso entram (`com_orcamento_e_uso`), `nao_registrado` e `instrucao` voltam, a ficha de interesse não muda. Capacidade, condição e cor sem prova ficam `None` (a ficha mantém o que tinha) e entram em `nao_registrado`. O "tanto faz" da IA só vale se a fala mostra (`preferencias_do_turno(so_com_a_fala=True)`) |
| `consultar_estoque` | A ficha recebia modelo, capacidade, cor e condição da entrada, e `_disse_tudo` confirmava a opção única com a entrada | A **busca** continua com os valores da IA (consultar não é escolher), mas a ficha só recebe os de `provar_interesse`; modelo sem prova: a ficha **não muda**, `confirmado` é falso e a `oferta_unica` nova não é guardada (fica a anterior); a confirmação automática da opção única (`_disse_tudo`) usa os valores provados; `nao_registrado` e `instrucao` voltam como nas outras. O "tanto faz" passa por `_tanto_faz_provado` (a lista da IA é trocada pelos campos que a fala mostra). O aceite da oferta única (`confirmou_aceite`) continua confirmando e grava `modelo` na ficha |
| `confirmar_item` | Confirmava qualquer SKU existente e disponível | Sem `provar_item` (com fala): `RecusaDeNegocio(MENSAGEM_ITEM_NAO_ESCOLHIDO)`, estado intacto. `_itens_do_modelo_provado` filtra os itens do modelo pela capacidade e condição provadas para decidir se a cor é única |

**Eval.** Sem caso novo (a spec não mexe no prompt nem no eval; o conjunto segue em **68 casos**). Dois ajustes por causa da nova trava: o roteiro fake `pix_hoje` e o caso `cenario_compra_em_20_dias_t1` deixaram de mandar a cor que o cliente não disse (`cor: null` e um `confirmar_item` com o SKU único). Eval real não rodado nesta tarefa: o CD o roda sozinho quando o dono publicar, porque `backend/app/application/agente/` está na lista de `mudancas.py`.

**Testes novos:** `tests/unit/domain/test_escolha.py` (24), `tests/unit/agente/ferramentas/test_prova_escolha.py` (25), `test_interesse_prova.py` (10), `test_estoque_prova.py` (11), `tests/unit/agente/test_caso_2026_12_19_escolhas.py` (a conversa real refeita: turnos 3, 4, 6 e 7 com a fala e as chamadas do rastro, anonimizados; regressão do CLAUDE.md §1.8), mais `test_repeticao.py` (`test_pergunta_das_opcoes_nao_e_ignorada`), `test_estado.py` (ida e volta de `oferecidos`) e `test_recomendacao.py` (o estado grava a lista). Testes de turno antigos ganharam na fala a cor ou o modelo que o roteiro grava.

Sem migration, rota nem variável de ambiente. Estado: [database.md](../database.md) (`fichas.dados`, chave `oferecidos`).

### A IA vê só o estado do turno atual (spec 070)

**Visão leiga:** antes, a cada mensagem do cliente o código escrevia para a IA um "bilhete de estado" (a data e a hora, o que já se sabe do cliente, o que perguntar agora, lembretes) e o **guardava na conversa**. Numa conversa de 20 mensagens a IA lia 20 bilhetes, 19 deles vencidos (objetivos já cumpridos, ficha incompleta). Agora o bilhete **não é mais guardado**: o código o escreve **uma vez por turno** e o põe **logo depois da fala do cliente**, onde ela o lê na primeira chamada daquele turno e na reescrita (nas chamadas seguintes, depois das ferramentas, ela escreve sem o bilhete, mas o objetivo atual vem no resultado de cada ferramenta; assim a conversa enviada de um turno é o começo exato do seguinte e o cache da OpenAI vale). A conversa guardada fica só com o que foi dito e feito (falas, ferramentas, resultados, respostas). Como a IA precisa saber **que dia** o cliente disse "amanhã eu passo aí", entra na conversa uma linha curta ("Mensagens de 19/12 (sexta-feira)") quando o dia muda. O texto do bilhete que a IA leu em cada chamada fica no **rastro** do turno, para investigar erros.

**Como funciona (técnico).**

| Peça | Onde | O que faz |
|---|---|---|
| Estado montado uma vez por turno | `processar_conversa.py::_Turno._montar_estado` (chamado em `_conversar`, depois dos ganchos `antes` e de `_decidir()`) | Monta `mensagem_estado(...)` com o estado e o objetivo **do início do turno** (notas dos ganchos `antes`, hora, situação, saudação e o lembrete do elogio), guarda em `_estado_do_turno` e não remonta: o `confirmar_item` grava o elogio na hora, e um estado remontado diria "não elogie de novo" justo no turno em que a IA deve elogiar (spec 026). O que muda no meio do turno (a ficha, o próximo passo) chega pelo `objetivo` que cada resultado de ferramenta traz (spec 052). A saudação é `None` quando a abertura foi enviada (spec 056) |
| Onde o estado vai | `_Turno._chamar_llm`, `_posicao_do_estado` | `responder(sistema, [*historico[:k], estado, *historico[k:]], ...)`, com `k` = o tamanho do histórico logo depois das mensagens que o turno gravou antes de chamar o LLM (fala, linha do dia, abertura). Fica **antes** das chamadas e dos resultados de ferramenta do turno e do rascunho com a nota da reescrita (só em memória), e depois do resultado de uma ferramenta a última mensagem enviada é o próprio resultado. Nunca entra em `self._historico` nem na transcrição |
| Linha do dia | `prompt.py::linha_do_dia(dia)` e `_Turno._mensagens_do_turno` | Quando `estado.dia_marcado != c._hoje()`, a linha (`system`) é gravada **antes** da fala do cliente e `dia_marcado` passa a ser hoje (`_aplicar_estado`: uma versão nova do estado por dia). **Exceção:** transcrição vazia (1ª mensagem da conversa): a linha entra **depois** da fala, porque a API não garante `system` como 1ª mensagem (o adaptador da OpenAI já põe esse `system` antes da fala, o efeito é o mesmo). O atalho `_resposta_direta` (áudio sem transcrição, resposta de gancho) também marca o dia |
| Campo novo | `estado.dia_marcado: date \| None` | O dia da última linha gravada; no JSON, ISO (`para_dict`/`de_dict`); estado antigo lê `None`, e o próximo turno grava a linha. Sem migration (ver [database.md](../database.md), `fichas.dados`) |
| Estado no rastro | `turno/rastro.py::_chamada_llm`, `_texto_cortado` | Cada item de `chamadas_llm` ganha `estado_lido` (o texto exato enviado naquela chamada). É cortado pelo mesmo `limite_saida_bytes` das ferramentas, mas **continua texto** (termina em `[... cortado: N bytes]`; o formato de dicionário de `_truncar` quebraria o `str` do schema). Rastro antigo não tem a chave |
| API e painel | `schemas_rastro.py::ChamadaLLMRastroSchema.estado_lido: str \| None`; `frontend/src/features/inbox/rastro.tsx` | O cartão do turno mostra, em cada chamada ao LLM, um bloco recolhido "Estado que a IA leu" (`Expansivel` + `Codigo`, com `whitespace-pre-wrap`, `data-testid="estado-lido"`); some quando o valor é nulo |
| Cache | `anthropic_adapter._marcar_cache_incremental` (sem mudança), `openai_adapter._fala_do_cliente_por_ultimo` (só a docstring) | Anthropic: o breakpoint continua no último bloco da última mensagem `user` (a fala e, depois, o resultado da ferramenta); o estado, logo depois da fala, fica dentro do prefixo cacheado do turno. OpenAI: o `system` que segue a fala sem resultado de ferramenta vai antes dela (a regra de sempre). EQ-537: o estado só vai na 1ª chamada do turno e na reescrita (`_Turno._chamar_llm`: `com_estado = len(self._historico) == self._posicao_do_estado or self._rascunho is not None`); nas outras o envio é `self._historico` puro, e a última chamada de um turno com ferramenta é prefixo exato da 1ª do turno seguinte (descontado o estado dele). `estado_lido` fica `None` onde o estado não foi enviado. O prefixo gravado não muda |

```mermaid
sequenceDiagram
    participant T as _Turno
    participant R as Transcrição (gravada)
    participant L as LLM
    participant RT as Rastro do turno
    T->>R: acrescentar [linha do dia se o dia mudou, fala do cliente, abertura]
    T->>T: _montar_estado (uma vez; nao gravado)
    loop cada chamada ao LLM do turno
        T->>L: historico gravado ate a fala + estado do turno + chamadas e resultados deste turno
        T->>RT: chamadas_llm[i].estado_lido
        L-->>T: ferramentas ou texto
        T->>R: acrescentar assistant e resultados (sem estado)
    end
```

**Conversas que já existiam.** Nada é removido nem reescrito: os estados antigos ficam no meio do histórico, o atual vai logo depois da fala do turno e o prefixo cacheado delas não muda. Não há detecção de formato. A retomada fora do horário e a volta do vendedor (`system` de `devolver`) continuam gravadas, porque valem para a conversa e não vencem a cada turno. O follow-up lê só as falas, o Raio-X só as ferramentas, e o `evals/conversa.py` não lê o estado: nada mudou neles.

**Eval.** O conjunto segue em **68 casos**, mas os 39 que tinham mensagens `ESTADO DO ATENDIMENTO` no histórico (montados a partir de conversas antigas) perderam essas mensagens (780 linhas removidas dos JSON; só saem os `system` que começam com esse texto; retomada e volta do vendedor ficam). O `tests/unit/evals/passo/test_casos_sem_estado.py` impede a volta. As checagens já liam o objetivo do resultado das ferramentas, não do estado.

**Testes novos:** `tests/unit/application/agente/test_estado_so_do_turno.py` (três turnos com um estado só, logo depois da fala; o estado só na 1ª chamada do turno e nada depois da ferramenta; o cache entre turnos, com o envio da última chamada sendo prefixo da 1ª do turno seguinte; a regressão do ciclo, com a última mensagem depois do resultado sendo o próprio resultado; reescrita com o estado na mesma posição; rastro com `estado_lido` só onde o estado foi enviado; linha do dia em cada dia, na 1ª mensagem e na resposta direta; conversa antiga; instruções do sistema; rastro), `test_linha_do_dia` em `tests/unit/agente/test_prompt.py`, `test_estado_lido_*` em `tests/unit/agente/turno/test_rastro.py`, `test_estado_depois_da_fala_fora_do_cache_e_prefixo_estavel` (Anthropic) e `test_estado_do_turno_depois_da_fala_mantem_o_prefixo_entre_as_chamadas` (OpenAI) com HTTP simulado, `test_chamada_devolve_o_estado_lido_e_rastro_antigo_vem_nulo` (`tests/integration/test_rastro_api.py`) e o teste de componente "mostra o estado que a IA leu" em `frontend/src/features/inbox/rastro.test.tsx`. Cerca de 20 arquivos de teste de turno existentes (`tests/unit/application/agente/test_processar_*.py` e vizinhos) deixaram de esperar o estado na transcrição.

Sem migration, rota nem variável de ambiente (o OpenAPI e o cliente TS ganharam só `estado_lido`). O rastro cresce cerca de 2 KB por chamada ao LLM e é apagado em `RASTRO_DIAS` como antes.

### Correções da conversa do iPhone 17: escolha mantida, usado com prova e sem chamada repetida (spec 071)

**Visão leiga:** na conversa de teste do iPhone 17 (2026-12-21) quatro coisas saíram tortas. (1) O cliente já tinha confirmado o 256GB preto; ele perguntou por um seminovo, que não existe, e a consulta apagou a escolha dele. (2) Ele disse só "já disse preto" e a IA gravou que a tela do usado estava sem danos, sem ele ter falado da tela. (3) Com a troca já na ficha, a IA recebeu a nota "o cliente não respondeu a pergunta da troca" e agiu como se não soubesse dela. (4) A IA chamou `registrar_usado` quatro vezes seguidas com os mesmos dados. A spec 071 corrige as quatro no código, sem prompt novo, sem migration e sem rota.

| Correção | Onde | O que mudou |
|---|---|---|
| Condição que não existe não apaga a escolha (EQ-545) | `ferramentas/estoque.py::_consultar_estoque` | Com `aviso_condicao` (o "seminovo" pedido não existe para o aparelho), a consulta só mostra o que há e a ficha fica **a de antes** (`ficha = estado.ficha`); só o modelo pedido entra quando a ficha ainda não tem modelo ("tem o 17 seminovo?" na abertura). Antes ela zerava capacidade, cor, condição e `sku_estoque_confirmado`. Trocar de fato de escolha, com uma condição que existe, continua gravando a nova |
| Usado só com o que o cliente disse (EQ-546) | `domain/evidencia.py` (`ParteUsado`, `partes_citadas`, `afirma_sem_avarias`), `ferramentas/usado.py::_so_o_que_o_cliente_disse` | `registrar_usado` tira da entrada a parte do usado sem prova e grava o resto; o resultado traz `nao_registrado: [partes]` e uma `mensagem` que manda não falar dessas partes (sem ordem de pergunta: a invariante da spec 052 proíbe). Continua `status: ok`, não é erro |
| Nota de "não respondeu" só quando falta na ficha (EQ-547) | `turno/repeticao.py::_ja_na_ficha`, `antes` | Troca (`ficha.tem_troca`), data (`data_prevista_compra`) e forma de pagamento (`pagamento.tipo`) que a ficha já tem não geram a nota. Os outros assuntos seguem como antes |
| Chamada repetida não roda de novo (EQ-548) | `processar_conversa.py::_Turno._executar`, `_chamada_repetida`; `turno/rastro.py::montar_dados` | Mesma ferramenta, mesma entrada e estado igual ao de depois da execução anterior: devolve `{status: "repetida", mensagem, objetivo}` sem executar |
| Caso do eval (EQ-549) | `backend/evals/passo/casos/pagamento_3x_com_troca_t8.json` | "pode ser em 3x, mas tenho um iphone 13 pra dar de troca": a IA registra o pagamento e o usado na mesma resposta, sem perguntar o pagamento de novo |

**Prova de cada parte do usado (`_so_o_que_o_cliente_disse`).** Para cada campo da entrada que é uma parte (`_PARTE_DO_CAMPO`: `tela_danificada` = tela, `traseira_danificada` = traseira, `carcaca_marcada` = carcaça, `bateria_pct` = bateria, `camera_ok` = câmera, `peca_trocada` = peça), a parte vale se uma destas for verdade; senão sai do que é gravado:

| Prova | Como é medida |
|---|---|
| O cliente citou a parte | `partes_citadas(fala_do_cliente)` ("tela", "frente", "display"; "traseira", "vidro de trás"; "carcaça", "lateral", "arranhão", "amassado", "marca de uso"; "bateria", "87%", "saúde"; "câmera"; "peça", "trocada", "original") |
| A IA acabou de perguntar da parte | `partes_citadas` só das frases com `?` de `estado.ultima_resposta_ia` (`_partes_perguntadas`); frase sem `?` não conta |
| Aparelho "perfeito" | Só para tela, traseira e carcaça **sem danos** (`False`): `afirma_sem_avarias(fala)` ("perfeito", "sem nada", "tudo ok/certo", "intacto", "zerado", "impecável", "nenhum risco", "sem arranhão"...). Negado ("não tá perfeito") não conta. "Perfeito" nunca prova bateria, câmera nem peça trocada, nem dano |

Fora da conversa (`ctx.fala_do_cliente is None`, como no eval fake e nas chamadas internas) tudo vale, como em `_exigir_que_o_cliente_disse_que_tem_troca`. `modelo`, `capacidade`, `outros_defeitos` e `tem_troca` seguem como antes. Quando o cliente responde à pergunta de uma parte, a resposta vale mesmo sem citar a palavra ("trincada" depois de "a tela tem algum dano?").

**Chamada repetida (`_Turno._feitas`).** A chave é `(nome, json.dumps(entrada, sort_keys=True))` (a ordem das chaves não importa). Toda chamada **sem erro** guarda a chave com o `EstadoAtendimento` de depois dela. Uma chamada nova com a mesma chave só é bloqueada se o estado atual for **igual** ao guardado: se qualquer coisa mudou entre as duas (por exemplo, `registrar_compra` entre dois `consultar_preco`), a segunda roda. Chamada que deu erro nunca é guardada. O bloqueio vale só dentro do turno (`_feitas` nasce com o `_Turno`) e para qualquer ferramenta. O resultado `repetida` não é erro (não gera `ferramenta_erro` nem conta como falha) e a mensagem não dá ordem de forma; o objetivo do turno vai junto, como em qualquer resultado.

```mermaid
sequenceDiagram
    participant L as LLM
    participant T as _Turno._executar
    participant F as Ferramenta
    L->>T: registrar_usado(entrada)
    T->>F: executa (1a vez)
    F-->>T: ok + estado novo
    T->>T: _feitas[(nome, entrada)] = estado novo
    L->>T: registrar_usado(mesma entrada)
    alt estado igual ao guardado
        T-->>L: status repetida (nao executa, rastro repetida=true)
    else estado mudou
        T->>F: executa de novo
    end
```

No rastro (`rastro_turno.dados.ferramentas[]`) o item de uma chamada repetida leva `repetida: true` (só quando é verdade; a chave não existe nos outros, nem nos rastros antigos) com a mesma saída `repetida`. O `FerramentaRastroSchema` ignora a chave e o painel ainda não a mostra.

**Eval.** O conjunto vai de 68 para **69 casos** (61 críticos, 8 desejáveis, 58 com rubrica, 11 sem). O caso novo é `desejavel`: mede sem bloquear o CD. O hash de nenhum caso existente mudou. Testes antigos tiveram só a fala do cliente ou a entrada ajustadas, sem mudar o que provam: `test_estimativa_troca.py`, `test_passo_produto.py`, `test_validacao_saida.py`, `test_processar_conversa.py`, `test_processar_objetivo.py` e `test_paridade_canais.py` (a fala passou a citar tela, traseira, carcaça, bateria, câmera e peça do usado para a prova valer) e `test_processar_reescrita.py` (as duas chamadas iguais de `consultar_estoque`/`consultar_preco` passaram a variar a entrada). Eval real não medido nesta tarefa: o CD roda sozinho quando o dono publicar.

**Testes novos:** `tests/unit/application/agente/test_estoque_condicao_inexistente.py`, `test_usado_com_prova.py`, `test_chamada_repetida.py`, `tests/unit/agente/turno/test_repeticao_ficha.py`, `tests/unit/domain/test_evidencia_usado.py`. Eles citam o caso de 2026-12-21 na docstring (regra §1.8).

### Usado e escolha sem contradição (spec 072)

**Visão leiga:** a revisão do PR da spec 071 achou duas contradições pequenas. (1) A ficha já dizia "tela sem danos", a IA perguntou da bateria, o cliente respondeu "a bateria tá 85%" e a IA reenviou a tela com o mesmo valor: o resultado dizia "o cliente não falou da tela", o contrário do que a ficha tinha. (2) Com o 17 de 256GB preto já confirmado, o cliente perguntou "e o 15 seminovo, tem?"; não há seminovo do 15, e a consulta derrubava o SKU confirmado do 17 (a ficha ficava no 17 sem o item, porque os itens listados eram do 15). Manter o SKU sem mais nada faria o resultado dizer `confirmado: true` para opções de outro aparelho, então a spec 072 o força a `false`. A spec 072 corrige as duas, sem prompt, migration ou rota.

| Correção | Onde | O que mudou |
|---|---|---|
| Parte igual à ficha sai em silêncio (EQ-550) | `ferramentas/usado.py::_so_o_que_o_cliente_disse` | A parte sem prova cujo valor enviado é **igual** ao de `estado.ficha.usado` (`getattr(estado.ficha.usado, campo) == valor`) sai de `campos` sem entrar em `nao_registrado`: nada muda e não há o que avisar. A parte com valor **diferente** e sem prova continua barrada e listada (a proteção da spec 071). Se sobra só parte igual, o resultado não traz `nao_registrado` nem `mensagem` |
| Pergunta de outro modelo sem a condição mantém o SKU (EQ-551, EQ-555) | `ferramentas/estoque.py::_consultar_estoque` | No ramo `aviso_condicao` a ficha é a de antes, então a checagem que zera `sku_estoque_confirmado` quando o SKU não está em `itens` não vale nele (os `itens` são de outro aparelho), e o campo `confirmado` do resultado sai `False` (`not aviso_condicao and (...)`): a consulta mostrou outro aparelho e não confirmou nada. Com o 16 escolhido sem SKU, "tem o 17 seminovo?" também deixa a ficha no 16 como estava |

A escolha só muda quando o cliente diz que quer o outro modelo (pergunta não é escolha, como na spec 069), mesmo que haja o item lacrado do outro modelo.

**Testes:** `tests/unit/application/agente/test_usado_com_prova.py` (`test_parte_igual_a_ficha_nao_entra_em_nao_registrado`, `test_parte_diferente_da_ficha_sem_prova_nao_grava`) e `test_estoque_condicao_inexistente.py` (`test_outro_modelo_sem_a_condicao_mantem_o_confirmado`, `test_outro_modelo_sem_a_condicao_mantem_a_ficha_em_outro_aparelho`). Eval de passo segue em 69 casos.

### Visita à loja (spec 073)

**Visão leiga:** muita gente só quer saber se o aparelho existe e prefere ver e fechar na loja. Antes, a IA continuava a "qualificar a venda" (perguntava de novo se a opção servia) e a visita combinada se perdia: o vendedor não ficava sabendo. Agora, quando o cliente diz que quer ver o aparelho ou fechar na loja, a IA responde o que ele perguntou e pergunta **que dia e horário** ele vem. Com o dia marcado, o **código** grava a visita, avisa o vendedor no WhatsApp, leva o cartão para "Com o vendedor" e manda um lembrete antes da hora (texto pronto, sem IA; ver [atendimento-handoff.md](atendimento-handoff.md), "Lembrete da visita à loja"). A conversa continua com a IA.

```mermaid
flowchart TD
    A["fala do cliente"] --> B["gancho visita: quer_ver_na_loja?"]
    B -- sim --> C["estado.visita_pedida = true<br/>nota para a IA"]
    C --> D["decisor: HORARIO_VISITA<br/>(dia e hora, ou só a hora)"]
    D --> E["IA chama marcar_visita"]
    E --> F{"a fala prova o dia, a hora<br/>ou o período?"}
    F -- nao --> R["recusa de negócio"]
    F -- sim --> G{"a loja abre nesse<br/>dia e hora?"}
    G -- nao --> RC["recusada: motivo e horário da loja"]
    G -- sim --> H{"tem hora ou já<br/>perguntou a hora?"}
    H -- nao --> FH["falta_hora: pergunta uma vez"]
    H -- sim --> M["grava estado.visita<br/>data_prevista_compra = dia"]
    M --> N["fim da rodada: avisa o vendedor<br/>sem transferir"]
    M --> K["kanban: Com o vendedor"]
    M --> L["cron lembrete_visita"]
```

| Peça | Onde | O que faz |
|---|---|---|
| Reconhecer o pedido | `domain/intencoes.quer_ver_na_loja` | Regras de texto, sem LLM; ver [dominio.md](dominio.md), seção 50 |
| Gancho de entrada | `turno/visita.py::processar` | Com o pedido confirmado não faz nada (ir à loja é a retirada). Encerra a visita cuja data passou (`_encerrar_a_passada`: liga `encerrada`, desliga `visita_pedida` e `hora_visita_perguntada`). No turno do pedido liga `visita_pedida` e dá `NOTA_VISITA`; nos turnos seguintes, sem visita marcada, `NOTA_VISITA_PENDENTE` ou, com a hora já perguntada, `NOTA_HORA_JA_PERGUNTADA`. No segundo turno seguido que muda de assunto sem pergunta (`_contar_o_silencio`) desliga o pedido; perguntas de preço, parcelas, pagamento, troca ou estoque (com "?" ou por palavras, `_PERGUNTA_NA_FALA`) mantêm o pedido, porque a IA responde e volta a combinar a visita; o turno que responde ao "que horas?" é sempre o primeiro |
| Situação do decisor | `turno/objetivo.py::montar_situacao` | Preenche `visita_pedida`, `visita_marcada` (`visita_em_aberto`: não cancelada e com data de hoje em diante), `dia_da_visita_dito` (dia na fala, data da compra de hoje em diante ou hora já perguntada) e `hora_visita_perguntada`. No turno do pedido, ou quando a ferramenta pede hora ou outro horário, `pergunta_livre` é falso: a pergunta do dia e da hora é cobrada mesmo que o cliente tenha perguntado algo |
| Objetivo | `domain/proximo_passo` (passo `HORARIO_VISITA`) | Vence o "serve pra você?", o uso, o nome e as pendências da ficha. Visita marcada: `NENHUM` (só responder), até a data passar ou o cliente desmarcar. Só `NENHUM` por ameaça, handoff etc. e o valor do concorrente passam na frente |
| Ferramenta | `ferramentas/visita.py::marcar_visita` | Ver abaixo |
| Aviso ao vendedor | `processar_conversa.py::_Turno._avisar_da_visita` | No fim da rodada, com `visita.aviso_pendente`: `avisar_sem_transferir(..., "visita_marcada")`, depois desliga a flag. Ver [atendimento-handoff.md](atendimento-handoff.md) |
| Horário da IA | `ContextoFerramentas.horario_ia` -> `GuardaLiberacao.horario_da_ia` | Lido só quando a ferramenta calcula o `lembrete_em` |
| Eventos da ferramenta | `_Saida.eventos` (`ferramentas/_comum.py`) | O executor passa a devolver os eventos da ferramenta (`visita_marcada`, `visita_remarcada`, `visita_cancelada`), que a rodada grava em `eventos` |

**`marcar_visita`** (não estrita): `data` (AAAA-MM-DD), `hora` (HH:MM ou null), `periodo` (`manha`, `tarde`, `noite` ou null; ignorado quando há hora) e `cancelar` (bool ou null).

| Resultado | Quando | Efeito |
|---|---|---|
| `RecusaDeNegocio` | A fala não cita o dia, a hora nem o período e não responde ao pedido de hora; ou o pedido já está confirmado (use `agendar_retirada`); ou `cancelar` sem a fala dizer que desistiu | Nada gravado (a falta de prova pede o passo `HORARIO_VISITA`) |
| `ErroFerramenta` | Sem `data` ao marcar, ou período fora da lista | Nada gravado |
| `recusada` | `validar_visita`: `passado`, `loja_fechada`, `fora_do_horario` ou `longe_demais`; traz `sugestao` (o horário da loja) | Nada gravado |
| `falta_hora` | Sem hora (com ou sem período) e a hora ainda não foi perguntada | Grava só `data_prevista_compra`, `visita_pedida` e `hora_visita_perguntada` |
| `marcada` | Demais casos | Grava `estado.visita`, `data_prevista_compra` (o dia da visita vale como data da compra, então o preço pode sair), calcula `lembrete_em` e emite `visita_marcada` ou `visita_remarcada`. Devolve `quando`, `aparelho`, `endereco`, `horario_da_loja` e a `instrucao` de confirmar sem transferir nem pedir os dados da compra |
| `marcada` com `ja_estava_marcada` | Mesmo dia, hora e período da visita em aberto | Não grava de novo, não avisa |
| `cancelada` | `cancelar` com visita em aberto | Liga `cancelada`, apaga `lembrete_em`, avisa o vendedor, evento `visita_cancelada` |
| `sem_visita` | `cancelar` sem visita em aberto | Só desliga `visita_pedida` e `hora_visita_perguntada` |

A prova da fala (`_cita_a_visita`) usa `fala_cita(Assunto.DATA)` ou um padrão de hora ou período. A resposta ao pedido de hora ("não sei", "qualquer hora") também prova (`_responde_a_hora`), desde que o dia seja o guardado na `data_prevista_compra` e, se vier hora, a fala traga um número. O **aparelho de interesse** (`_aparelho_de_interesse`) é o SKU confirmado na ficha; senão `estado.ultimo_mostrado` (o último aparelho que uma ferramenta mostrou, sem contar como escolha); senão o modelo da ficha; senão nenhum (seminovo ganha " (seminovo)" no rótulo).

**Eval.** Caso novo `visita_na_loja_t4` (crítico, `origem` `dono:2026-12-21`): o turno "queria dar uma olhada nele pessoalmente, consigo ir ai amanha" tem de perguntar o horário sem voltar ao "serve pra você?". O conjunto vai de 69 para **70 casos** (62 críticos, 8 desejáveis, 59 com rubrica, 11 sem). Eval real não medido nesta tarefa.

### Memória da pessoa (spec 075)

**Visão leiga:** um bom vendedor lembra que o celular é presente para a filha, que o aparelho atual do cliente trava muito ou que o aniversário é no sábado, e usa isso na conversa ("pra fotos dos netos, a câmera dele é ótima"). Antes, esses fatos só existiam no meio do histórico. Agora a IA os **anota** com as palavras do cliente, e a cada turno recebe um bloco **"Sobre o cliente"**. A anotação não muda preço, troca, etapa nem recomendação; o código só confere que o cliente escreveu mesmo aquilo e que o assunto não é delicado (saúde, dinheiro pessoal, luto, religião, política, documentos).

```mermaid
sequenceDiagram
    participant C as Cliente
    participant L as LLM
    participant F as anotar_contexto
    participant D as domain/memoria
    participant E as estado.fatos_cliente
    C->>L: "é presente pra minha filha, o meu trava muito"
    L->>F: tipo=para_quem, trecho="pra minha filha"
    F->>D: trecho_na_fala(trecho, fala do turno)
    F->>D: assunto_sensivel(trecho)
    alt sem prova ou sensível
        F-->>L: {status: nao_anotado, motivo} (não é erro)
    else
        F->>D: anotar_fato(fatos, novo)
        F->>E: grava a lista
        F-->>L: {status: anotado, sobre_o_cliente}
    end
    Note over L,E: no turno seguinte, mensagem_estado traz "Sobre o cliente"
```

| Peça | Onde | O que faz |
|---|---|---|
| Ferramenta `anotar_contexto` | `ferramentas/memoria.py` (registrada por último em `ferramentas/__init__.py`; não estrita) | `tipo` (`para_quem`, `motivo`, `ocasiao`, `preferencia`; fora disso, `ErroFerramenta`) e `trecho`. Sem `ctx.fala_do_cliente` (retomada, follow-up) ou com trecho fora da fala: `nao_anotado`, "o trecho não está na fala do cliente"; assunto sensível: `nao_anotado`, "assunto pessoal sensível: não se anota" |
| Regras | `domain/memoria.py` | Prova, filtro sensível, limites e linhas do bloco; ver [dominio.md](dominio.md), seção 51 |
| Estado | `estado.fatos_cliente`, `fatos_do_estado` | `{tipo, texto}` no JSON da ficha (sem migration) |
| Bloco no estado | `prompt.mensagem_estado(fatos=)`, chamado por `_Turno._montar_estado` | "Sobre o cliente:" logo depois de "O que já sabemos", com os fatos por tipo, `ficha.uso` e `ficha.orcamento_max` ("- Orçamento: até R$ 4.000,00"). Sem nada, o bloco não aparece |
| Instrução fixa | `templates/sistema_base.md` | Anotar com `anotar_contexto` e usar o "Sobre o cliente" ligado ao que estiver dizendo, sem repetir a fala dele. O prefixo cacheado mudou uma vez; o teto de tamanho ganhou `EXTRA_075_MEMORIA_*` em `test_prompt_metodo.py` |

O estado é montado uma vez por turno, **antes** do loop de ferramentas (spec 070): o fato anotado agora aparece no bloco do **turno seguinte** (neste turno o modelo o vê no resultado da ferramenta). A fala que prova é a do turno mais o `pedido_antes_do_nome` (o pedido da 1ª mensagem, que só recebeu a abertura).

**Fora da conversa** os mesmos fatos vão para o aviso ao vendedor e o follow-up (ver [atendimento-handoff.md](atendimento-handoff.md)) e para o detalhe do lead no painel (`DetalheLead.fatos_cliente`, ver [painel-api.md](painel-api.md)).

**Eval.** Dois casos `desejavel` com rubrica (`memoria_presente_no_preco_t2` e `memoria_dor_do_aparelho_t2`, origem `spec:075#...`): a resposta do preço tem de ligar o aparelho ao presente ou ao problema do atual, sem "você disse que" (checagem `sem_frases_proibidas`, que também exige a palavra do contexto). Eval real não medido nesta tarefa.

### O "sim" do cliente, do jeito que ele fala (spec 076)

**Visão leiga:** na conversa de 2026-12-22 (simulador) a IA perguntou "só temos 256GB, essa capacidade serve?", o cliente respondeu "serve" e nada foi gravado: o código ainda avisou a IA de que ele não tinha respondido. Agora o "sim" vale do jeito que o cliente fala ("serve", "fechado", "blz", "top") e, quando a IA perguntou sobre **uma opção só**, a escolha entra na ficha. Na mesma conversa a IA escreveu "qual cor você prefere para eu verificar as opções?" depois de já ter verificado: para cor, capacidade e novo ou seminovo ela não precisa mais dizer por que pergunta.

**Como funciona (técnico).** O código continua lendo a fala por regras, sem chamada extra à LLM. O vocabulário e a leitura da pergunta são do domínio ([dominio.md](dominio.md), seção 52).

```mermaid
sequenceDiagram
    participant C as Cliente
    participant L as LLM
    participant F as ferramenta (registrar_interesse, consultar_estoque, confirmar_item)
    participant P as prova_escolha
    participant D as aceite_da_pergunta
    L->>C: so temos 256GB, essa capacidade serve?
    Note over L: resposta guardada em ultima_resposta_ia
    C->>L: serve
    L->>F: capacidade 256GB
    F->>P: provar_interesse
    P->>D: valores_aceitos(fala, ultima_resposta_ia, modelo da ficha)
    D-->>P: capacidade_gb = 256
    P-->>F: provado (grava, sem nao_registrado)
```

| O que mudou | Onde | Efeito |
|---|---|---|
| Vocabulário único de "sim" | `domain/aceite.py`, usado por `repeticao.py`, `evidencia.py`, `escolha.py` e `application/agente/aceite.py` | "serve" deixa de gerar a nota "não respondeu à pergunta da capacidade"; "blz", "demorou" e "top" valem como resposta e como aceite. Elogio não afirma a troca |
| Confirmação do pedido | `aceite.py::parece_aceite` (`confirmar_pedido`, `_aceitou_a_oferta`, oferta única do `consultar_estoque`) | Todas as formas da lista, como mensagem inteira, confirmam a ficha mostrada numa rodada anterior e a opção única oferecida. Pergunta, negação, desconto e mudança continuam não confirmando |
| "Sim" à pergunta de um valor só | `ferramentas/prova_escolha.py::provar_interesse` | Com `ficha.modelo` preenchido e a IA gravando esse modelo (ou nenhum), capacidade, condição e cor iguais a `valores_aceitos(...)` passam como provadas. `consultar_estoque` e `confirmar_item` (via `provar_item`) herdam a regra |
| Pergunta sem motivo | `domain/proximo_passo.py::texto_do_objetivo`, `prompt.py::mensagem_estado` (lembrete) e `templates/sistema_base.md` | Nos passos `COR`, `CAPACIDADE` e `CONDICAO` a linha "Pergunta (modelo; ...)" não pede "com o motivo de perguntar"; o lembrete diz "com o motivo quando o objetivo pedir" e a regra do prompt fixo diz que cor, capacidade e novo ou seminovo dispensam. Nos demais (data, troca, pagamento, uso) continua |

- A frase das "Conversas modelo" no `sistema_base.md` passou a dizer "a pergunta nasce da resposta anterior e, quando cabe, diz por quê".
- Sem migration, rota, variável de ambiente, ferramenta nova nem caso de eval novo (o conjunto segue em 72). Como `application/agente/` e `domain/` mudaram, o CD roda o eval de passo real quando o dono publicar. Eval real não rodado nesta tarefa.

### A oferta vem antes da ficha (spec 077)

**Visão leiga:** na conversa de 2026-12-22 (simulador) o cliente só queria simular ("quanto fica em 5x?") e recebeu a ficha inteira, com "Está tudo certo para eu confirmar seu pedido?". Depois perguntou "se eu comprar à vista vocês fazem um desconto?" e a resposta veio em 5x, anunciando R$ 50,00 de desconto quando o preço no Pix caía R$ 47,50. Agora a venda tem um passo a mais, como no balcão: o vendedor **diz o valor** e pergunta "Vamos prosseguir com essa oferta?"; só com o "sim" ele **passa a ficha** para conferir. O valor sai na forma que o cliente perguntou ("à vista" é o preço no Pix) e a IA nunca diz de quanto é o desconto, só o valor final. A conta não mudou: o desconto continua saindo antes dos 5% do Pix, e o vendedor continua vendo o desconto no resumo dele.

**Quando sai o quê** (`ferramentas/negociacao.py::_calcular_proposta`, ficha completa):

| Situação | Saída |
|---|---|
| A ficha desta mesma proposta já foi mostrada | A ficha, com a rodada em que foi mostrada |
| Há uma oferta desta mesma proposta, de uma rodada anterior, e `aceita_oferta(fala, forma)` | A ficha |
| `quer_fechar(fala)`, a fala não cita outra forma e o valor da forma escolhida está em `valores_ditos` | A ficha direto (quem já aceitou não ouve a oferta de novo) |
| Sem fala do cliente (ferramenta fora de uma conversa) | A ficha |
| Qualquer outra | A oferta: `status: "oferta"`, `texto_pronto` (também em `frase_reserva`), passo `ACEITA_OFERTA` |

"Mesma proposta" é `proposta.py::mesma_proposta`: outro preço, forma, parcelas, desconto ou aparelho é oferta nova. O aviso do orçamento, quando há, já vai na oferta. Nem a oferta nem a ficha levam o aviso de pré-avaliação (spec 079). `confirmar_pedido` não mudou: exige a ficha mostrada numa rodada anterior, então o "sim" à oferta nunca confirma o pedido. `sugerir_upgrade` continua só depois da ficha.

```mermaid
sequenceDiagram
    participant C as Cliente
    participant L as LLM
    participant F as calcular_proposta / liberar_desconto
    participant E as estado
    C->>L: quanto fica em 5x?
    L->>F: registrar_compra(5x), calcular_proposta
    F->>E: oferta = proposta em 5x
    F-->>L: status oferta, texto_pronto
    L-->>C: valor em 5x + Vamos prosseguir com essa oferta?
    C->>L: se eu comprar à vista fazem um desconto?
    L->>F: liberar_desconto
    F->>E: ficha em Pix, degrau novo, oferta nova
    L-->>C: Consigo melhorar pra você: à vista no Pix fica R$ X + pergunta
    C->>L: sim
    L->>F: calcular_proposta
    F->>E: confirmacao = proposta aceita
    F-->>C: ficha de confirmação (mensagem pronta)
    C->>L: sim
    L->>F: confirmar_pedido
```

**O aceite e a forma perguntada** são funções puras de `domain/aceite_da_oferta.py` ([dominio.md](dominio.md), seção 53), usadas em `application/agente/aceite.py::aceita_oferta`, nas ferramentas, no objetivo do turno e no gancho do desconto.

**Forma perguntada no desconto e no concorrente.** `forma_do_pedido(ctx, estado, no_ar=...)` (`negociacao.py`) transforma a forma da fala no pagamento da ficha, se a loja a aceita: à vista vira Pix; no cartão sem número valem as parcelas da ficha (com a proposta no ar e sem elas, o máximo da loja); parcelas acima do máximo não mudam nada; com entrada + cartão na ficha, muda só o número de parcelas. `fica_na_forma` monta a frase só daquela forma, pela mesma `calcular_pagamento` da proposta. `proposta_no_ar(estado)` (antes `ficha_no_ar`) vale para quem já viu o valor, na oferta ou na ficha, com a ficha completa. `concorrente.py::_no_estado` grava a forma na ficha e, com a proposta no ar, o valor novo como `oferta`; a comparação com a outra loja continua sendo com o nosso à vista.

**O tamanho do desconto** saiu de três lugares:

| Lugar | O que mudou |
|---|---|
| Textos ao cliente | Saíram a linha "Desconto:" da ficha e do fechamento, "Consegui um desconto de", "Consigo R$ X de desconto" e "Tudo já com o desconto de"; entraram "Consigo melhorar pra você: ..." e, na compra com data distante, "você ganha uma condição especial, que já entra no valor final" (`ferramentas/compra.py::_aviso_oportunidade`) |
| O que a IA lê | `texto_resposta.py::sem_tamanho_do_desconto` filtra a cópia do resultado que vai à IA (no mesmo ponto do `sem_frase_reserva`, `processar_conversa.py`); a linha do estado diz só que já há desconto; `turno/valores.py` deixa de aceitar o número do desconto como origem, então a IA que o escrever é corrigida |
| Onde continua | Rastro do turno, estado, resumo do vendedor e pedido ao ERP (o rastro guarda o resultado inteiro) |

**Ganchos e objetivo do turno.**

| Peça | O que faz |
|---|---|
| `turno/objetivo.py` | Passa ao decisor `oferta_no_ar`, `oferta_aceita` (`aceita_oferta` sobre as falas do turno) e `ficha_mostrada`. Oferta sem aceite: passo `ACEITA_OFERTA`; aceita: chamar `calcular_proposta` |
| `turno/desconto_pedido.py` | A nota e a reescrita citam a forma perguntada ("Ele perguntou à vista (Pix): responda só nessa forma") e mandam não dizer o tamanho do desconto; a oferta no ar também conta como preço já mostrado |
| `turno/preco_pedido.py::falta` | Com oferta no turno (`calcular_proposta`, `liberar_desconto` ou `comparar_concorrente` com `texto_pronto`), a resposta tem de trazer o valor dela (Pix e parcelado não são exigidos juntos) e, com o objetivo no aceite, perguntar se o cliente aceita, mesmo com a pergunta opcional |
| `turno/preco_pedido.py::processar` | Se depois da reescrita o valor da oferta ainda não está no texto, põe o `texto_pronto` antes da pergunta (`inserir_antes_da_pergunta`); a pergunta nunca é colada |

**Descarte.** A resposta descartada (o cliente escreveu no meio) apaga a `oferta` e a `confirmacao` feitas naquela rodada (`_esquecer_ficha_nao_vista`): o cliente não as viu.

Sem migration (a `oferta` vive no JSON do estado, padrão `None`), rota, tela, variável de ambiente nem ferramenta nova. Conversa que já tinha a ficha mostrada segue como estava. O eval de passo vai de 72 para **74 casos**. Como `application/agente/` e `domain/` mudaram, o CD roda o eval de passo real quando o dono publicar.

### Quando a loja só tem uma capacidade (spec 078)

**Visão leiga:** o cliente pede o iPhone 17 de 512GB e a loja só tem o de 256GB. A IA pergunta se os 256GB servem. Antes, o "serve" só valia se a IA tivesse escrito a pergunta com certas palavras, a pergunta se perdia no turno seguinte, um "não, queria o de 512" ouvia a mesma coisa de novo, e um "só temos 256GB" podia ser falso (o de 512GB existia, mas passava do orçamento). Agora o **código anota o que mandou perguntar** (como um bilhete preso na conversa) e lê a resposta contra o bilhete, não contra a frase que a IA escreveu:

- **"serve"**: vale para aquela capacidade, com qualquer frase da IA;
- **outro assunto** ("quanto custa?"): quando voltar, a pergunta ainda é se aquela serve;
- **"não, queria o de 512"**: a IA oferece um aparelho parecido que tenha 512GB (ex.: o 17 Pro), sem preço; sem nenhum, pergunta se ele aceita outra capacidade;
- **o que ficou de fora** pelo orçamento ou pela cor recusada é citado, sem o preço.

**Quando o bilhete nasce.** Só quando `consultar_estoque` devolve a etapa `capacidades` com uma única opção **e** o cliente escolheu o modelo: ele pediu uma capacidade que não há, ou que saiu pelos filtros, ou uma condição que não existe. Quem não disse capacidade continua como antes: a única é assumida na ficha, sem pergunta. A oferta de um aparelho só (`opcao_unica`, spec 059) também não muda.

```mermaid
stateDiagram-v2
    [*] --> Perguntada: consultar_estoque devolve uma capacidade só
    Perguntada --> NaFicha: sim, ou a capacidade escrita, gravados por uma ferramenta
    Perguntada --> Perguntada: outro assunto ou silêncio
    Perguntada --> Recusada: não, ou outra capacidade
    Recusada --> Parecido: há aparelho parecido com a pedida
    Recusada --> Recusada: sem parecido, aceita outra ou qual procura
    Parecido --> Trocado: sim ou o nome do modelo
    Recusada --> NaFicha: aceita a única
    Perguntada --> Some: outro modelo, tanto faz ou estoque mudou
    NaFicha --> [*]
    Trocado --> [*]
    Some --> [*]
```

**O "sim" (prova).** As regras puras estão em [dominio.md](dominio.md), seção 54. `provar_interesse` (`ferramentas/prova_escolha.py`), com a pergunta guardada do mesmo modelo, aceita **só** a capacidade perguntada, por `aceitou_a_capacidade` ou pela regra da spec 076 (`valores_aceitos`, que cobre "pode ser?"). Nunca outra ("O de 512GB só existe no Pro. Serve?" + "sim" não grava 512). O código não grava sozinho: a capacidade entra na ficha quando a IA chama a ferramenta. Se ela chamar `consultar_estoque` sem capacidade, `capacidade_respondida` usa a perguntada que o cliente aceitou.

**Enquanto a pergunta está no ar.**

| Peça | O que faz |
|---|---|
| `consultar_estoque` | Uma consulta nova não grava a capacidade só por ser a única (`pergunta_no_ar`), e o passo de condição, cor ou opção vira o de capacidade (`_sem_pular_a_capacidade`) |
| `domain/proximo_passo.py` | O passo `CAPACIDADE` sai com `capacidade_unica`: "Essa capacidade serve pra você?" (com algo de fora, "A de 256GB serve pra você?"), sem alternativas e sem "qual capacidade?" como alternativa de outro passo |
| `turno/objetivo.py` | A capacidade pode ser perguntada de novo, mesmo ignorada (`_assuntos_ignorados`); a capacidade pedida que o modelo não tem, registrada na ficha depois da recusa, não resolve a pergunta (`quer_a_que_nao_ha`) |
| `turno/repeticao.py` | A capacidade não conta como ignorada: sem nota, sem reescrita e sem "tanto faz" |

**O que ficou de fora.** `ficou_de_fora` compara as capacidades do modelo antes e depois dos filtros, com o motivo `orcamento` ou `cor_recusada:<cor>`. Só vale quando sobra **uma**:

| Situação | O que a consulta faz |
|---|---|
| Ele pediu a que saiu | Devolve a etapa `capacidades` com `fora_da_oferta`, em vez de `acima_do_orcamento` ou `so_cor_recusada` |
| Ele não disse capacidade | As etapas `cores` e `condicoes` ganham `fora_da_oferta`, e a IA não lê que é a única do modelo (`ha_outra`) |
| Sobram várias, ou nenhuma | Como antes |
| Opção única (um aparelho só) | Não cita o que ficou de fora |

O objetivo do turno só diz "a loja só tem a de X" quando nada ficou de fora. Com algo de fora, manda citar as duas sem o preço da outra.

**A recusa (gancho `capacidade_unica.antes`, antes da LLM).**

```mermaid
sequenceDiagram
    participant C as Cliente
    participant G as capacidade_unica
    participant E as Estoque
    participant L as LLM
    L->>C: só temos 256GB, essa capacidade serve?
    C->>G: não, queria o de 512
    G->>G: recusou_a_capacidade devolve 512
    G->>E: itens da loja, sem cor recusada e dentro do orçamento
    alt há parecido (parecidos_com_capacidade)
        G->>L: nota e objetivo: ofereça o iPhone 17 Pro de 512GB, sem preço
        L->>C: quer conferir o iPhone 17 Pro de 512GB?
        C->>G: quero
        G->>G: ficha passa a ser iPhone 17 Pro 512GB
    else sem parecido
        G->>L: objetivo: você aceita outra capacidade?
    end
```

- Um "não" sem capacidade nenhuma, antes de ele dizer qual quer, leva a "Qual capacidade você procura?". Outro "não" depois da recusa não repete a busca: leva ao orçamento ou, com ele já dito, a "Quer ver outro modelo?" (`encerrada`).
- A quebra entre mensagens separa orações, como a vírgula: "não" e "queria o de 512" em duas mensagens são recusa.
- Se a IA registra o orçamento no turno da recusa, `processar_conversa` chama `refazer_a_oferta`: outro parecido que caiba, ou "Você aceita outra capacidade?"; o resultado da ferramenta leva `oferta_refeita` com o aparelho que não cabe.
- No turno da recusa a pergunta é cobrada pelo verificador do objetivo (origem `recusa_da_capacidade`), mesmo quando ela seria opcional (spec 066).
- `consultar_estoque` do modelo recusado, no mesmo turno, devolve a oferta do parecido (`_resposta_do_parecido`) em vez de "serve?" outra vez.
- O parecido fica em `oferecido` e não se repete: se o cliente insiste, sai outro ou "Você aceita outra capacidade?".
- O aceite do parecido é lido pelo gancho: pede o modelo ("quero o 17 Pro"; só citar não vale), ou "sim"/"quero esse" a uma resposta que o cita com uma pergunta só, sem "ou". Grava modelo e capacidade pedida e limpa cor e SKU.
- Se o estoque mudou e o próprio modelo passou a ter a pedida, o campo é apagado e a consulta da IA mostra.

Sem migration (o campo vive no JSON do estado, padrão `None`), rota, tela, variável de ambiente, ferramenta nova nem chamada extra à LLM. O eval de passo ganha o caso crítico `capacidade_unica_recusa_t2` (75 casos). Como `application/agente/` e `domain/` mudaram, o CD roda o eval de passo real quando o dono publicar. Eval real não rodado nesta tarefa.

### Sem o aviso de pré-avaliação (spec 079)

**Visão leiga:** a IA avisava o cliente que o valor era uma "pré-avaliação, confirmada na loja com o aparelho em mãos". O dono pediu para tirar essa frase de toda resposta (2026-12-23). A loja continua podendo rever o valor quando vê o aparelho; a IA só não diz mais isso. Analogia: o carimbo "sujeito a confirmação" saiu de todos os papéis que vão ao cliente, e ninguém mais pede para a vendedora escrevê-lo.

| Onde | O que mudou |
|---|---|
| Ficha e fechamento (`acordo.py`) | Sem o parágrafo "Obs.: esta é uma pré-avaliação..." (`OBSERVACAO_PRE_AVALIACAO` saiu) |
| Resultado de `calcular_proposta` (`proposta.py::montar_proposta`) | Sem a chave `frase_obrigatoria` (`FRASE_OBRIGATORIA` saiu): nada do que a IA recebe manda dizer o aviso |
| Eval (`evals/checagens.py::sem_pre_avaliacao`) | A checagem `frase_pre_avaliacao` (exigia o aviso) virou `sem_pre_avaliacao` (reprova o aviso). O histórico, o estado e as rubricas dos casos do eval de passo também perderam o aviso, para a IA não imitá-lo |

**Limite aceito pelo dono (2026-12-23):** não há filtro na saída. Se a IA escrever o aviso por conta própria, ele chega ao cliente; o eval de passo mede isso. **Ficam** os motivos de avaliação presencial (`proposta.py::MOTIVOS_LOJA`, como "defeito que precisa ser avaliado com o aparelho em mãos"). A observação do orçamento enviado ao ERP (`application/pedido_erp.py::FRASE_PRE_AVALIACAO`) também fica: é para a loja, não para o cliente (ver [estoque-erp.md](estoque-erp.md)).

### Pedido que não é celular vai para um atendente (spec 080)

**Visão leiga:** a loja da IA vende celular. Quando o cliente pede outra coisa (um iPad, uma capinha, o conserto da tela ou só quer vender o usado), alguém da loja precisa ficar sabendo. Antes a IA respondia sozinha ("o vendedor confirma na loja") e o pedido se perdia. Agora ela chama um atendente, e quem decide o que acontece é o código:

- **Ninguém está comprando celular:** a conversa **vai para o atendente**. A IA avisa o cliente e não diz se a loja tem nem o preço.
- **Há uma compra de celular em andamento:** o atendente **só é avisado** no WhatsApp, com as palavras do cliente. A IA diz que ele vai responder sobre isso e segue a venda, para o cliente não esfriar na fila.
- **A IA já reassumiu a conversa** porque o atendente não respondeu: também só avisa.

Analogia: o vendedor do balcão de celulares, atendendo uma venda, grita para o colega "tem gente perguntando de capinha" e continua com o cliente; se a pessoa só quer capinha, leva-a até o colega.

| O pedido | É este motivo? |
|---|---|
| iPad, MacBook, Apple Watch, AirPods, videogame (`outro_produto`) | Sim |
| Capinha, película, carregador, cabo, fone (`acessorio`) | Sim |
| Troca de tela ou bateria, desbloqueio, orçamento de reparo (`conserto`) | Sim |
| Só quer vender o usado, sem querer outro aparelho (`vender_usado`) | Sim |
| Celular de outra marca, que a loja tenha ou não | Não: a IA oferece o que há |
| Aparelho para dar na troca | Não: é troca |
| Capinha de brinde | Não: `liberar_desconto` anota o brinde |

```mermaid
flowchart TD
    A["Cliente pede algo que nao e celular"] --> B["IA: chamar_vendedor(fora_de_celular, tipo, trecho)"]
    B --> H{"handoff ja pedido?"}
    H -->|"sim"| R["guarda o trecho para o resumo da transferencia"]
    H -->|"nao"| C{"compra em andamento ou ia_retornou?"}
    C -->|"nao"| V{"o cliente escreveu o trecho?"}
    V -->|"sim"| T["transfere: handoff_solicitado, motivo fora_de_celular"]
    C -->|"sim"| D{"mesmo trecho ja avisado?"}
    D -->|"sim"| J["conversa_segue_com_voce: lembre que o atendente ja foi avisado"]
    D -->|"nao"| V2{"o cliente escreveu o trecho?"}
    V2 -->|"sim"| S["conversa_segue_com_voce: aviso pendente, IA segue o objetivo"]
    V -->|"nao"| X["RecusaDeNegocio"]
    V2 -->|"nao"| X
    T --> F["fim da rodada: CasosHandoff.chamar_vendedor"]
    R --> F
    S --> G["fim da rodada: CasosHandoff.avisar_sem_transferir, sem LLM"]
```

| Peça | Arquivo | O que faz |
|---|---|---|
| `MotivoTransferencia.FORA_DE_CELULAR`, `TipoForaDeCelular`, `DestinoForaDeCelular`, `destino_fora_de_celular`, `trecho_do_pedido`, `pedido_ja_avisado`, `com_pedido` | `domain/transferencia.py` | O motivo, os quatro tipos, a decisão transferir ou só avisar (`compra_em_andamento or ia_retornou` = só avisa), o trecho em uma linha sem aspas (até `MAX_TRECHO_FORA` = 140), a comparação sem caixa, acento e pontuação e a lista dos últimos `MAX_PEDIDOS_FORA` = 5 |
| `_fora_de_celular`, `_exigir_pedido_fora`, `_exigir_trecho`, `_compra_em_andamento` | `ferramentas/fechamento.py` | Confere `tipo` e `trecho` e decide. **Compra em andamento** = `quer_celular` verdadeiro (ele também quer comprar um celular nesta mensagem), modelo de interesse ou aparelho confirmado que já estava na ficha **no começo do turno** (`ContextoFerramentas.interesse_antes`), visita marcada ou acordo. O modelo que entrou na ficha neste turno não conta e sai dela: em "quanto custa trocar a tela do iPhone 16?" ele é o do conserto |
| Evidência do trecho | `_exigir_trecho` | O trecho (3 letras ou mais, `trecho_na_fala`) tem de estar na fala do turno ou em `estado.pedido_antes_do_nome` (o que o cliente escreveu antes de dizer o nome). Pedido já avisado não precisa da prova de novo |
| `candidato_da_ferramenta(..., resultado=)` | `turno/objetivo.py` | `chamar_vendedor` encerra a rodada (objetivo `NENHUM`) **menos** quando o resultado traz `conversa_segue_com_voce`: a venda continua com a pergunta dela |
| `_Turno._avisar_do_pedido_fora` | `processar_conversa.py` | Com `aviso_fora_de_celular` pendente, chama `avisar_sem_transferir(..., "fora_de_celular", observacoes_llm=False)` (sem chamada de LLM) e só apaga a pendência se a chamada deu certo (padrão da visita, spec 073) |
| `_Turno._transferir` | `processar_conversa.py` | Depois de transferir (por qualquer motivo), esvazia `aviso_fora_de_celular` e `pedidos_fora_de_celular` |
| Texto ao atendente | `application/handoff.py` (`texto_do_pedido_fora_de_celular`) | `Pedido fora de celular: «trecho», «outro trecho»`; no aviso sem transferir ganha "A IA segue atendendo o cliente.". Transferência por **outro** motivo com pedido pendente acrescenta o mesmo texto ao motivo |

O aviso, a distribuição do lead e o que o atendente recebe estão em [atendimento-handoff.md](atendimento-handoff.md#avisar-o-vendedor-sem-transferir-a-conversa).

```mermaid
sequenceDiagram
    participant C as Cliente
    participant PC as ProcessarConversa
    participant L as LLM
    participant F as chamar_vendedor
    participant H as CasosHandoff
    C->>PC: "tem capinha pra ele?" (iPhone em negociacao)
    PC->>L: fala e estado do turno
    L->>F: fora_de_celular, acessorio, trecho
    F-->>L: conversa_segue_com_voce e objetivo da venda
    L-->>PC: "um atendente responde sobre a capinha" + pergunta da venda
    PC->>C: envia
    PC->>H: avisar_sem_transferir (sem LLM)
```

**Prompt e ferramenta.** `templates/sistema_base.md` ("Quando chamar o vendedor") ganhou o quinto motivo e perdeu as linhas "Acessório" e "Só quer vender o usado" da lista "Nunca transfira"; o lembrete de `prompt.py::mensagem_estado` manda chamar `chamar_vendedor` também para "algo que não é celular". O prompt e a descrição da ferramenta dizem que o modelo citado no pedido não é interesse de compra (nada de consultar estoque ou preço) e pedem `quer_celular` quando ele também quer comprar um celular na mesma mensagem. As notas de preço (`turno/pedidos_preco.py`) avisam que só valem para o preço de um celular, e `liberar_desconto` trata só o acessório pedido de graça. A ferramenta virou `estrita=False` (os campos anuláveis a mais estourariam o limite de uniões): o handler valida tudo.

**Eval.** Caso `roteiro_14_acessorio_t3` agora **exige** `chamar_vendedor` com `fora_de_celular` (antes proibia a chamada). Sete casos críticos novos, com rubrica: `fora_de_celular_ipad_t2`, `fora_de_celular_conserto_t2`, `fora_de_celular_vender_usado_t2`, `fora_de_celular_preco_conserto_t2` ("quanto custa trocar a tela do iphone 16?"), `fora_de_celular_capinha_modelo_t2` (transferem), `fora_de_celular_iphone_capinha_t2` (os dois na mesma mensagem: só avisa) e `fora_de_celular_samsung_t2` (controle negativo: não chama). A checagem `acordo_antes_do_handoff` passou a ignorar o `chamar_vendedor` que só avisou. O conjunto vai de 75 para **82 casos**.

Sem migration (os dois campos vivem no JSON do estado, estado antigo lê vazio), rota, tela, variável de ambiente nem ferramenta nova.

### Catálogo limpo e perguntas laterais (M23, spec 011)

**Visão leiga:** três problemas reais da conversa foram resolvidos. (1) A IA listava a mesma cor duas vezes ("Desert" e "Desert Titanium"), citava cor "não informada" como opção e despejava uma lista longa de cores; agora cada cor aparece uma vez, a IA mostra 3 e diz "tenho mais N cores, quer que eu mande?", e só lista as outras se o cliente pedir. (2) Quando a loja não tem o modelo pedido, ela sugeria um aparelho de outro nível (um A21s no lugar de um S24); agora só sugere o do mesmo nível e, se não houver, pergunta o orçamento. (3) O cliente pergunta coisas que não são o fluxo da venda (nota fiscal, garantia do seminovo, "tem juros?", "no débito tem desconto?", "aceita dólar?", "posso pagar metade no Pix?") e a IA agora responde com o dado cadastrado pela loja ou com a conta do código, nunca de cabeça.

**Estoque (`ferramentas/estoque.py`, #252).**

| Peça | O que faz |
|---|---|
| Cor não informada | `_informada(item)`: cor vazia ou "não informada" nunca vira opção. Na `opcao` a cor sai `null` com `cor_a_confirmar: true`; a saída ganha `cor_a_confirmar` e `instrucao_cor` ("a cor é a confirmar com o vendedor"). Se só há unidade sem cor, a etapa `cores` sai vazia com essa instrução. A ficha não grava cor não informada |
| Mesma cor, um nome | `_chave_cor` usa `normalizar_cor` (inclui a cor curta da paleta); `_cor_exibida` escolhe o nome canônico se algum item já o traz, senão a cor como a loja escreve |
| "Mais N" (até o M33; **superado pelo M34**: as cores saem todas, em lista) | Etapa `cores` com mais de 3: mostra 3 e `outras_cores: N` (a mensagem manda dizer "tenho mais N cores" sem nomear). Capacidades: `outras_capacidades: N`. A frase pronta antiga (`outras`) continua só para as opções finais |
| Lista a pedido (até o M33; **superado pelo M34**, o parâmetro ficou sem efeito) | `todas_as_cores: true` (novo parâmetro) devolve todas as cores da capacidade com `lista_completa: true` e a `instrucao` troca para "apresente todas numa frase só e pergunte qual prefere" |
| Sem o modelo | `_nao_tem` usa `equivalentes` (mesmo nível; ver [dominio.md](dominio.md), seção 23). Sem equivalente a instrução é "não sugira outro aparelho e pergunte quanto o cliente pretende investir" (antes: oferecer o vendedor) |
| Conferência ao vivo | `EstoqueConferidoAoVivo` (`application/estoque_ao_vivo.py`) unifica a cor antes de comparar (`_cor_unificada`): cor crua do ERP equivalente à da loja não é regravada; cor que mudou de verdade grava a do ERP já unificada. Detalhe em [estoque-erp.md](estoque-erp.md) |
| Erro sem termo técnico (item 9) | Na falha do estoque o `erro` agora é "resposta pendente" e a `mensagem` ao modelo manda dizer que "já confirma" (antes: "estoque indisponível"). O filtro de saída `tem_falha_tecnica` (`texto_resposta._FALHA_TECNICA`) pega também "estoque/consulta/sistema/busca ... indisponível / fora do ar / instável"; **não** pega se no meio vem modelo, aparelho, produto, cor, capacidade ou marca ("esse modelo está indisponível" fica, porque é fala de venda) |

**Perguntas laterais (`turno/perguntas.py` e `ferramentas/preco.py`, #253).**

```mermaid
flowchart TD
    A["Mensagem do cliente"] --> B["extrair_perguntas (regras, domain/intencoes.py)"]
    B --> C{"Tipo da pergunta"}
    C -- "FAQ: garantia, nota fiscal, moeda, entrega, endereço, horário" --> D["responder_faq com o perfil e as moedas do turno"]
    C -- "juros, débito, pagamento misto" --> E["nota manda chamar consultar_preco (forma / entrada_pct / entrada)"]
    C -- "outra, com Outras informações cadastradas" --> F["nota manda consultar o bloco Outras informações da loja"]
    D --> G["nota ao modelo com a resposta pronta"]
    E --> H["consultar_preco: cartao, debito, misto, calculados pelo código"]
    G --> I["modelo responde"]
    H --> I
    F --> I
    I --> J["(M29: sem perguntas.depois; a IA escreve a resposta do FAQ)"]
```

- **FAQ com dado da loja.** `_PerfilDoTurno` junta o `PerfilLoja` e as moedas de `obter_pagamento()` (que vive em outra tabela; `processar_conversa` guarda em `ContextoTurno.moedas`). A garantia depende da condição da conversa (`estado.ficha.interesse.condicao`). Campo vazio: nada é acrescentado e a nota manda dizer que o vendedor confirma. O horário sai em frase legível (spec 053; ver [Horário da loja que a IA fala](#horário-da-loja-que-a-ia-fala-spec-053)).
- **`consultar_preco` com parâmetros novos** (todos opcionais): `forma` (`debito` ou `misto`), `entrada_pct` (inteiro; metade = 50) e `entrada` (reais). `forma='misto'` exige **exatamente um** de `entrada_pct`/`entrada` (senão `ErroFerramenta`). Valores e formas saem de `calcular_pagamento`, `parcela_ate` e `entrada_do_misto` ([dominio.md](dominio.md)):

| Campo da saída | Quando | Conteúdo |
|---|---|---|
| `parcelamento` (como antes) | sempre que a loja parcela | máximo de parcelas ou o número pedido |
| `cartao` | loja parcela | `{parcelas, valor_parcela, total, sem_juros, sem_juros_ate}` e, no M27, `frase_sem_juros`; `total = valor_parcela * parcelas`; `sem_juros` vale para o parcelamento devolvido (M27: sem repasse de taxa, ou parcelas ≤ `sem_juros_ate` com `sem_juros_ate >= 2`; antes era só `not repassa_taxa`); o `texto_pronto` ganha "no cartão sem juros". Com a troca avaliada, vem junto o bloco `com_troca` e os valores já descontam a troca (ver "Troca só no fim...") |
| `debito` / `debito_recusado` | sempre / loja não aceita débito | `{valor}` pela regra do débito da loja (normal, com taxa ou desconto) |
| `misto` | `forma='misto'` e a loja aceita entrada + cartão | `{entrada_pix, parcelas, valor_parcela}`: entrada no Pix **sem** desconto do Pix e o resto no cartão (parcelas pedidas, limitadas ao máximo da loja, pela maior taxa) |
| `misto_recusado` | `forma='misto'` e a loja não divide | "a loja não divide o pagamento" |
| `sugestao_pix_total` | entrada pedida maior ou igual ao preço | valor à vista no Pix; o `texto_pronto` diz que com essa entrada é só pagar tudo no Pix |

  Com `forma` pedida, só o valor dessa forma leva o destaque (negrito) no `texto_pronto`; sem ela, o destaque é o valor à vista. A regra da loja é lida a cada chamada (config lida a cada turno).
- **Prompt** (`templates/sistema_base.md`): a etapa 5 ganhou "Juros, débito e pagamento dividido: o valor sai de `consultar_preco`, nunca de conta sua" (com `forma`, `entrada_pct`/`entrada`, `misto_recusado` e `sugestao_pix_total`; "Moeda: só o que a nota do turno trouxer, sem converter valores"), e a regra "pergunta sem dado cadastrado" virou "garantia, entrega, nota fiscal, moeda ou outra dúvida: responda com o bloco da loja (inclusive Outras informações); se não traz, o vendedor confirma". O bloco "Outras informações da loja" (`prompt.py::_BLOCO_OUTRAS_INFORMACOES`) diz que preço, desconto, promoção e prazo escritos ali **não valem**.
- **Tamanho do prompt**: o teto do prefixo ganhou folga controlada, `EXTRA_M23_CARACTERES = 800` e `EXTRA_M23_PALAVRAS = 120` em `tests/unit/agente/test_prompt_metodo.py`; passou disso, o teste quebra.
- **Snapshots**: `snapshot_definicoes.json` (as definições das ferramentas, com `todas_as_cores`, `forma`, `entrada_pct`, `entrada`) e `snapshots/sistema_loja_demo_cadastro.txt` (prompt de uma loja com os campos novos preenchidos) fixam o que o LLM enxerga.

### Quando chamar o vendedor (prompt e ferramenta, M21)

**Visão leiga:** antes, a IA transferia a conversa por qualquer coisa fora do roteiro (brinde, capinha, palavrão, pergunta de garantia) e o lead ia para uma fila onde esfriava. Agora ela só transfere por **motivos de uma lista fechada** (cinco desde a spec 080), e o código confere se o motivo é verdadeiro antes de deixar. Para todo o resto (brinde, celular de outra marca ou modelo que a loja não tem, garantia, entrega e nota fiscal sem dado cadastrado, palavrão) ela responde sozinha e termina com a próxima pergunta da venda. A spec 080 mudou a regra para o que não é celular: acessório e "só quero vender meu usado", que antes ela respondia sozinha, agora chamam um atendente.

| Motivo | O que o código exige | O que acontece |
|---|---|---|
| `pedido_do_cliente` | `pede_atendente` na fala do turno (`domain/pedido_atendente.py`) | Transfere (ou, depois do retorno automático, só reavisa o vendedor) |
| `pos_venda` | `fala_de_pos_venda` (`domain/transferencia.py`): "comprei aí", "parou de carregar", "veio com defeito", "procon", "reembolso"... | Transfere |
| `avaliacao_na_loja` | `ficha.usado.avaliacao_na_loja` verdadeiro | Transfere |
| `acordo_fechado` | `estado.acordo` preenchido (depois de `fechar_acordo`) | **Não transfere**: avisa o vendedor no fim da rodada e a IA segue |
| `fora_de_celular` (spec 080) | `tipo` da lista e `trecho` que o cliente escreveu | Sem compra de celular em andamento, **transfere**; no meio da venda, ou com `ia_retornou`, **só avisa** (ver a seção da spec 080) |

Desconto acima do teto passa ao vendedor por `liberar_desconto`, fora desta lista. O prompt (`templates/sistema_base.md`, seção "# Quando chamar o vendedor") lista os motivos e, abaixo, os assuntos em que "nunca transfira"; o lembrete de estado (`prompt.py::mensagem_estado`) repete em uma linha. Os padrões de pós-venda ficam em dados (`PADROES_POS_VENDA`), regex sem acento sobre o texto normalizado: pós-venda escrito de outro jeito passa batido, a IA responde e o cliente ainda pode pedir uma pessoa.

### Retorno da IA (gancho `retorno`, M21, #222)

> **Superado em parte pela spec 054.** `retorno.processar` (que colava `frase\n\ntexto` no começo da resposta e gravava `saida_corrigida` `frase_retorno`) **não existe mais**. Agora a `frase_retorno` é um fato: `retorno.antes` (8º gancho de entrada, antes de `repeticao.antes`) a põe na nota do turno ("Você reassumiu o atendimento porque o vendedor não respondeu. Diga isso ao cliente com as suas palavras: <frase>"), e `retorno.falta` (verificador) confere se a resposta traz o horário que a frase cita ("9h", "9h30", "9:00", "9 horas") **ou** uma menção de que a IA segue o atendimento (sigo, continuo, assumi, voltei, "por aqui"...); senão pede a reescrita. O campo `frase_retorno` do estado é zerado em `_Turno._entregar`, só quando a resposta vai sair; se ela for descartada (cliente escreveu no meio), a frase fica para a próxima rodada. O parágrafo abaixo descreve o gancho antigo.

Quando o vendedor não responde no prazo, o `RetornarIA` ([atendimento-handoff.md](atendimento-handoff.md)) devolve a conversa à IA e guarda no estado a `frase_retorno`, redigida pelo domínio ("O vendedor está ocupado agora; enquanto isso eu sigo com você."). O modelo não a conhece (a instrução do contexto manda **não** falar do vendedor nem da espera). `turno/retorno.py::processar` roda antes da `validacao_saida`, põe a frase no começo da primeira resposta (`frase\n\ntexto`; se o texto já a traz, não repete) e devolve o estado com `frase_retorno=None` por `SaidaProcessada.estado` (campo novo; o orquestrador aplica com `_aplicar_estado`). Se a resposta for **descartada** (cliente escreveu no meio), `_conversar` restaura a frase no estado para a próxima rodada: ela sai uma vez só, mas nunca se perde.

**Opções A e B (M42, spec 032).** O retorno passou a ter dois motivos ([atendimento-handoff.md](atendimento-handoff.md)). No `espera` (inclusive a opção A, em que o vendedor já tinha falado) o fluxo é o descrito acima: a IA responde o que ficou pendente e o gancho `retorno` põe a frase. No `calado` (opção B, cliente que não escreveu depois da transferência) **não há turno**: o agente precisa de uma entrada nova do cliente, então o `RetornarIA` manda a frase de retorno mais uma retomada redigida pelo `RedatorFollowupLLM` (sem ferramentas), o estado fica com `ia_retornou=True` e sem `frase_retorno`, e a IA só volta a falar quando o cliente responder. A mensagem `system` do contexto muda por situação (SCRUM-187): no `espera` sem fala do vendedor vale `_INSTRUCAO_RETORNO_AUTOMATICO`; com a opção A (o vendedor falou) o `CasosHandoff` repassa a conversa dele com `_INSTRUCAO_RETORNO_APOS_VENDEDOR`; no `calado` vale `_INSTRUCAO_RETORNO_CLIENTE_CALADO` (o `RetornarIA` passa `motivo_retorno`); detalhes em [atendimento-handoff.md](atendimento-handoff.md).

Depois do retorno (`ia_retornou`), um novo pedido de pessoa não transfere: o gancho de entrada `pedido_atendente` devolve `reavisar_vendedor` e uma nota ("O vendedor já foi avisado: diga isso em uma frase...").

### Nenhum termo técnico ao cliente (M21, #220)

Duas defesas, para o cliente nunca ler "erro na consulta", "o sistema caiu" ou o nome de uma ferramenta:

- **Superado em parte pela spec 029:** as frases "já te confirmo" abaixo foram trocadas (estoque indisponível e falha final: "Vou pedir pro vendedor confirmar isso pra você, ele já te chama."; erro genérico: "Me conta mais um detalhe pra eu te ajudar certinho?"; `FRASE_FALHA`: "O vendedor confirma isso pra você.") e a promessa de retorno passou a ser barrada na saída; ver "Conversa certa (M39, spec 029)".
- **Erros das ferramentas dizem à IA o que falar** (`ferramentas/__init__.py::_erro_ao_cliente`): todo resultado com `erro=True` ganha `mensagem_ao_cliente` (padrão "Só um instante, já te confirmo isso."; para estoque indisponível, "Não consegui ver isso agora, já te confirmo.") e `instrucao` ("Nunca fale de erro ou sistema ao cliente: use a mensagem_ao_cliente ..."). Valem para ferramenta desconhecida, entrada inválida, `ErroFerramenta`, `EstoqueIndisponivel` e `LojaNaoEncontrada`; `setdefault` preserva o que a própria ferramenta já mandou.
- **Limpeza da saída** (`texto_resposta.validar_saida`, correção `falha_tecnica`, a primeira da fila): a frase inteira que conta uma falha técnica vira `FRASE_FALHA` ("Não consegui ver isso agora, já te confirmo."). `tem_falha_tecnica` casa a combinação erro/falha/problema/instabilidade com consulta/sistema/estoque/busca/pesquisa/ferramenta, o sistema ou a ferramenta "caiu/travou/fora do ar" e "problema técnico". **Ficam de fora** "sistema iOS/Android/operacional/de ...", "sem erro" e qualquer match precedido por negação (`sem`, `não`, `nunca`, `nenhum`). `tem_termo_proibido` agora também considera a falha técnica; `validar_saida` usa `_termo_proibido_sem_falha` na etapa seguinte, para não trocar a mesma frase duas vezes (a frase de falha vira `FRASE_FALHA`, não `FRASE_NEUTRA`).

### Relógio e recusa de negócio

- **Relógio nas ferramentas.** `_Turno` monta o `ContextoFerramentas` e, quando o `ProcessarConversa` recebeu um `relogio_parede` (testes e eval), troca `ctx.agora` por `relogio_parede.agora`. Em produção vale o padrão (`contexto._agora`, UTC real). Quem usa: `ferramentas/retirada.py::_agora_local`, que valida o horário de retirada/entrega contra "agora". Com o instante fixo, "hoje à tarde" deixa de depender da hora real em que o eval roda.
- **`RecusaDeNegocio`** (`contexto.py`) é um `ErroFerramenta` que carrega `recusa=True` nos extras. O modelo recebe o mesmo `erro=True` e a mensagem com o caminho certo; a marca serve para o eval separar "trava funcionando" de defeito. Quem a lança: `confirmar_pedido` (ficha mostrada na mesma rodada, ou a fala do cliente não é aceite), `fechar_acordo` sem `pedido_confirmado`, `agendar_retirada` com horário inválido (`_erro_de_validacao`, com `sugestoes`) e `registrar_usado` quando o cliente não disse se tem troca (`_nao_presuma_a_troca`). Os demais erros continuam `ErroFerramenta` simples.

### Vocativo do cliente

**Visão leiga:** se o cliente chama a IA de "irmão", a IA retribui, mas sem exagero: o vocativo entra em **1 de cada 3 respostas** (nunca em duas seguidas) e a palavra alterna entre gírias parecidas (irmão, mano, parceiro, brother, cara). Quem decide a vez é o código, não o modelo; as linhas de gíria e informal também pedem para variar o começo da resposta ("Fechou", "Beleza" repetidos em sequência soam robóticos).

`domain/registro.vocativo` detecta como o cliente chama a IA: logo depois de uma saudação ("fala irmão", "valeu meu patrão") ou no fim da frase ("uns 3 mil no máximo, irmão"). "Pro meu irmão" não conta (é uma pessoa citada). Fica em `EstadoAtendimento.vocativo_cliente`.

A frequência vive em `EstadoAtendimento.respostas_com_vocativo` e em `turno/registro.py::processar`:

1. Havendo fala do cliente, se o vocativo detectado é **diferente** do guardado, o contador volta a 0 (o cliente mudou de palavra: a primeira resposta já leva vocativo).
2. `_notas(estado, indice)` chama `domain/registro.vocativo_da_resposta(vocativo, indice)`: só `indice % 3 == 0` devolve palavra; as demais devolvem `None`. A palavra é a `(indice // 3)`-ésima da sequência "o que o cliente usou primeiro, depois o resto da família" (`_FAMILIAS_VOCATIVO`; "cara" só existe na saída, não é detectado).
3. O resultado vai para `linha_de_estilo(..., vocativo=VocativoDaResposta(palavra))` (M19; com fonte cliente é a mesma `linha_de_registro` de antes). Se a loja tem perfil **sem rapport**, o apelido nem é passado (`espelha_vocativo` falso). Na fonte cliente, com palavra, a nota diz "Nesta resposta, chame-o de '<palavra>' uma vez"; com `palavra=None`, "Nesta resposta, não chame o cliente de nenhum apelido". Sem vocativo detectado (`vocativo=None`), nada é dito.
4. Depois de montar as notas, o contador é incrementado no estado salvo (a resposta atual usa o contador antigo; a próxima, o novo). Só incrementa quando houve fala do cliente no turno. Sem rapport o contador também fica parado.

| Palavra do cliente | Sequência da IA |
|---|---|
| irmão, mano, parceiro, brother, parça, bro | a própria palavra primeiro, depois irmão, mano, parceiro, brother, cara |
| irmã, mana, parceira | a própria, depois irmã, mana, parceira |
| chefe, patrão | a própria, depois chefe, patrão |
| patroa | patroa, chefe |
| amigo / amiga | amigo, meu amigo / amiga, minha amiga |

Continua valendo só para registro informal ou gíria e quando não há `tratamento` (formal ignora o vocativo).

### Só grava o que o cliente disse

**Visão leiga:** o modelo de IA pode "adivinhar" respostas que o cliente não deu. Agora o código só aceita gravar troca, data e pagamento se o cliente **falou do assunto** ou se a IA **acabou de perguntar** sobre ele. Se não houver prova, a ficha continua vazia e a IA recebe a pergunta pronta para fazer ao cliente.

```mermaid
sequenceDiagram
    participant C as Cliente
    participant PC as _Turno (processar_conversa)
    participant F as Ferramenta (registrar_usado / registrar_compra)
    participant EV as domain/evidencia
    PC->>EV: resposta enviada: assuntos_perguntados(texto)
    PC->>PC: grava EstadoAtendimento.assuntos_perguntados (e troca_perguntada)
    C->>PC: nova mensagem (fala_do_cliente)
    PC->>F: LLM chama a ferramenta com valores
    F->>EV: fala_cita / afirma_troca (fala, assuntos_perguntados)
    alt há prova
        F->>PC: grava na ficha
    else sem prova
        F->>PC: campo fica nulo + nao_registrado + passo
    end
```

| Peça | Papel |
|---|---|
| `_Turno._marcar_perguntas` (`processar_conversa.py`) | Depois do texto final (antes de `_responder`), grava em `assuntos_perguntados` os assuntos das frases com `?` e continua marcando `troca_perguntada` (palavra "troca" na resposta, ficha sem `tem_troca`). Só persiste se o estado mudou. Substituiu `_marcar_pergunta_da_troca` |
| `registrar_usado(tem_troca=true)` (`ferramentas/usado.py`) | `_exigir_que_o_cliente_disse_que_tem_troca`: precisa de `afirma_troca(fala, perguntou=troca_perguntada ou "troca" em assuntos_perguntados)`; senão erro com o passo `TROCA` (spec 052; antes, a `proxima_pergunta` de `TEM_TROCA`). Com `ficha.tem_troca is True` já gravado, o checklist do usado segue sem exigir nada |
| `registrar_usado` (partes do aparelho, spec 071) | `usado.py::_so_o_que_o_cliente_disse`: tela, traseira, carcaça, bateria, câmera e peça só são gravadas se o cliente citou a parte (`partes_citadas`), a IA acabou de perguntar dela ou, para tela, traseira e carcaça sem danos, ele disse "perfeito"/"sem nada" (`afirma_sem_avarias`); o que não tem prova volta em `nao_registrado` e o resto é gravado (ver "Correções da conversa do iPhone 17 (spec 071)") |
| `registrar_usado(tem_troca=false)` | Mesma regra de antes (a fala cita troca ou a IA perguntou), agora com `_nao_presuma_a_troca` compartilhado |
| `registrar_compra` (`ferramentas/compra.py`) | `_com_prova` para data, tipo, parcelas, bandeira e entrada: sem valor novo (`None` ou igual ao atual) ou sem fala (chamada interna) passa; senão exige `fala_cita(assunto)` ou `assunto in assuntos_perguntados`. O que não tem prova vira `None` (o resto é gravado) e entra em `nao_registrado` com `instrucao` (a bandeira sem prova só é descartada, M22). As validações de data passada, forma aceita e máximo de parcelas continuam valendo para o que foi aceito |
| `cliente_falou_de_troca` (`ferramentas/usado.py`) | Continua exportado (`ferramentas/__init__.py`), agora só delega a `fala_cita(Assunto.TROCA, fala)` |

Regras do domínio: [dominio.md](dominio.md), seção 15. Estado: [database.md](../database.md) (`fichas.dados`, chave `assuntos_perguntados`).

### Negociação e descontos

`liberar_desconto` delega a decisão ao domínio (`decidir_pedido_desconto`, ver [dominio.md](dominio.md)): `DescontoLiberado` (próximo degrau) ou `PassarAoVendedor` (motivo `acima_do_teto`) ou `AnotarBrinde` (brinde ou benefício, M21: não promete, não transfere; o pedido vai a `brindes_pedidos` e ao resumo do vendedor). `PassarAoVendedor` ainda tem o motivo `brinde_ou_beneficio` na enumeração, mas o domínio não o produz mais. A passagem grava `negociacao` e `motivo_handoff = "negociacao"` (constante `MOTIVO_NEGOCIACAO` de `domain/metricas.py`). A "oportunidade única" (bônus por antecipar a compra) é calculada em `proposta.py` e vem **separada** do desconto negociado.

Desde o M35 o teto pode ser uma porcentagem do preço, o degrau sai antes da ficha, o preço do concorrente e a ameaça de ir embora têm caminho próprio e a troca é limitada ao preço de venda: ver "Negociação e preço seguro (M35, spec 024)" logo antes de "Catálogo limpo e perguntas laterais".

### Descartes e limites

| Mecanismo | Onde | Regra |
|---|---|---|
| Descarte de resposta velha | `_descartar_se_chegou_mensagem` | Se há entrada do cliente **depois** do cursor da rodada, a resposta pronta não é enviada nem gravada. A rodada seguinte (já agendada pela mensagem nova) responde a tudo junto. O estado alterado por ferramentas permanece (as ferramentas são idempotentes) |
| Exceção: handoff | idem | Não descarta se `handoff_solicitado` (o cliente precisa do aviso, pois a IA fica em silêncio depois) |
| Limite de descartes seguidos | `max_descartes` (padrão 2; `FILA_MAX_DESCARTES`) | Passou disso, envia mesmo assim. Contador em `DescartesRedis` (compartilhado entre workers; a chave expira sozinha) ou em memória. É zerado quando uma resposta é de fato enviada |
| Limite de iterações | `max_iteracoes` (padrão 10, `MAX_ITERACOES_PADRAO`) | Estourou: evento `limite_iteracoes` e resposta `MENSAGEM_LIMITE` (se havia um rascunho em reescrita, sai o rascunho; #322) |
| Tamanho da resposta | `max_tokens=1024` (padrão da porta; `ProcessarConversa` não passa outro) | Corte pelo provedor |
| Retry e reserva | `tentativas=2` por modelo, `backoff_s=0.5` (dobra a cada tentativa) | Ver provedores |

Evento `resposta_descartada` (payload: `mensagens_novas`, `descartes_seguidos`, `max_descartes`, `texto`) e `llm_uso` mesmo no descarte, sem `tempo_resposta_ms`.

### Erros e exceções

| Situação | Tratamento |
|---|---|
| Exceção qualquer dentro de uma ferramenta | **Desde a spec 029** quem captura é o executor (`CatalogoFerramentas._com_nova_tentativa`): repete uma vez (estoque fora em qualquer ferramenta; falha inesperada só nas `CONSULTAS_SEM_EFEITO`) e, na falha final, devolve um resultado com `erro=True`, `transferir: "consulta_falhou"` e a frase do vendedor; o evento `ferramenta_erro` (traceback de até 1500 caracteres) sai do executor só na falha inesperada. O `try/except` de `_Turno._executar` (texto fixo "Erro interno...", `_ERRO_FERRAMENTA`) virou rede de segurança que o fluxo normal não alcança |
| `ErroFerramenta` (erro de negócio) | Vira resultado com `erro=True`, a mensagem para o modelo contornar, e (M21) `mensagem_ao_cliente` + `instrucao` de nunca falar de erro ao cliente; o estado **não** muda |
| `PedidoSemModelo` (spec 062; **não** é `ErroFerramenta`) | O cliente disse só a marca ou um nome que casa com vários modelos: caminho normal do negócio. `_rodar` captura e devolve `erro=False`, `status` (`so_a_marca` ou `modelo_ambiguo`), os extras e a `instrucao`; **sem** `mensagem_ao_cliente` nem a regra "nunca fale de erro"; carrega o `passo` (`ORCAMENTO` ou `MODELO`) e a condição citada. Ver a seção "Só a marca sem erro (spec 062)" |
| `RecusaDeNegocio` (subclasse) | Igual, mais `recusa: true` no resultado: é a trava funcionando (sem aceite, horário que já passou, "não presuma"). O eval a trata como aviso (`sem_erro_de_ferramenta` aceita `recusa: true`) |
| Nome de ferramenta desconhecido ou entrada que não é objeto | Resultado de erro |
| `ErroLLM` (inclui `LLMIndisponivel`, `LLMRecusou`, `LLMNaoConfigurado`) | `_falha_llm`: grava `handoff_solicitado` com motivo `falha_llm`, eventos `erro_llm` e `handoff`, recalcula a etapa e responde `MENSAGEM_ESPERA` ("Só um instante, vou chamar um especialista..."); em seguida o handoff passa a conversa a "aguardando vendedor". Nunca deixa o cliente sem resposta |
| Exceção do turno inteiro, `TurnoEstourou` (240 s) ou cancelamento do worker (spec 031) | O `ProcessarQuandoQuieto` captura, rebobina o cursor e conta a falha: 1ª vez nova tentativa; 2ª, `transferir_por_falha`. Ver "Mídia que a IA não abre e turno que falha (M41)". O `ErroLLM` continua tratado dentro do turno (`_falha_llm`), sem passar por aqui |
| `STT` falha | `stt_falha`, o texto do áudio vira aviso ao modelo; só áudio sem transcrição: pede para digitar sem LLM |
| Canal não registrado para o lead | `CanalNaoConfigurado` (a exceção sobe e o job falha) |
| Falha ao publicar no painel | `publicar_sem_falhar` engole e segue |
| Falha ao enviar áudio | Cai para texto |

## Prompt: como é montado

O prompt tem quatro camadas, da mais estável à mais volátil:

| Camada | Origem | Cacheável | Conteúdo |
|---|---|---|---|
| 1. Ferramentas | `CatalogoFerramentas.definicoes()` | Sim (breakpoint na última) | Esquemas e descrições das 22 ferramentas |
| 2. Prefixo estável (`sistema[0]`) | `templates/sistema_base.md`, lido uma vez por processo (`@cache` em `carregar_prefixo`) | Sim (breakpoint) | Papel, metodologia em 6 etapas (acolher, estoque, qualificar, ficha de confirmação, negociar, fechar), regras invioláveis, quando chamar o vendedor, estilo de WhatsApp, uso das ferramentas. **Idêntico para todas as lojas**, sem data nem nome de loja (testes `test_prefixo_identico_entre_lojas_diferentes`, `test_prefixo_sem_data_e_sem_nome_de_loja`) |
| 3. Bloco da loja (`sistema[1]`) | `_bloco_loja` (+ `bloco_voz` no fim, se houver perfil, e depois o bloco "# Regras da equipe para esta loja", se houver regras; ver abaixo) | Coberto pelo breakpoint incremental da conversa | Nome, tom de voz (a linha `Tom de voz:` **sai** quando há perfil de atendimento **ou** quando `tom_de_voz` está vazio/só espaços), endereço, horários, WhatsApp da loja, garantia (M23: por tipo, "Garantia do novo"/"Garantia do seminovo"; o texto antigo vale para o tipo sem texto próprio), nota fiscal (só quando a loja informou), marcas em estoque (ordenadas por unidades), formas de pagamento aceitas, máximo de parcelas e, se houver, o bloco "# Outras informações da loja" (texto livre do dono, no fim). **Nunca** inclui a chave Pix nem taxas |
| 4. Mensagem de estado (`MensagemLLM("system")` **logo depois da fala do cliente** do turno) | `_Turno._montar_estado` -> `mensagem_estado`, **uma por turno**, enviada só na 1ª chamada ao LLM dele e na reescrita (spec 070, EQ-537) | **Não entra** na transcrição (só no rastro); as conversas antigas ainda têm os estados que já estavam gravados | Data de hoje com o dia da semana (e, desde a spec 029, a hora, a situação da loja e a saudação), "o que já sabemos", o bloco "Sobre o cliente" (spec 075, só quando há o que mostrar), o **OBJETIVO DO TURNO** (spec 052: antes eram as pendências em ordem e a **PRÓXIMA PERGUNTA**), se pode ou não chamar `calcular_proposta`, lembretes |

### Voz da loja (perfil de atendimento, M18 e M19)

`ProcessarConversa(perfis=...)` recebe um `LeitorPerfilAtivo` (em produção, `LeitorPerfilAtivoPorFabrica`). A cada turno, `_Turno._ler_voz(loja_id)` pergunta pelo perfil em vigor (aprovado mais recente, se a loja o mantém ligado); sem perfil, ou se a leitura levantar exceção (logada), vale o padrão e a conversa segue. O resultado vai para `montar_sistema(..., voz=)` e para `ContextoTurno.voz`.

- **No prompt:** `bloco_voz(perfil)` acrescenta "# Voz da loja" no fim do bloco da loja (o prefixo cacheado e o `sistema_base.md` **não mudam**). É montado pelo código: o **tom da loja** e os **emojis da loja** (`FRASE_TOM`, `FRASE_EMOJI`, hoje em `domain/estilo.py`), o ritmo e os diferenciais são **frases fixas por valor de escolha** (`_RITMO`, `_DIFERENCIAL` em `prompt.py`); os textos livres do perfil (diferenciais extras, expressões, cumprimentos, despedidas, frases) entram **entre aspas, numa linha, sem aspas internas** (`_citar`), para não virarem instrução. O bloco manda seguir a linha "Estilo desta resposta" do turno (que diz se vale o estilo da loja ou o do cliente) e, **sem rapport**, acrescenta que a loja não espelha o jeito do cliente e que não há apelido ("irmão", "mano", "parceiro"). Ritmo "consultivo" só acrescenta uma pergunta sobre o uso do aparelho, sem mudar a ordem dos passos nem a regra de uma pergunta por mensagem. Os diferenciais são "fatos para citar, nunca como oferta, promoção ou promessa de preço".
- **Estilo do turno (M19):** `turno/registro.py::processar` chama `domain/estilo.py::estilo_do_turno(registro_cliente, cliente_usa_emoji, EstiloLoja(tom, emoji, rapport))` e troca a antiga `linha_de_registro` pela **`linha_de_estilo`**, a única instrução de tom e emoji do turno. Sem perfil, a linha é **idêntica** à de antes (e, sem tom do cliente detectado, continua sem nota nenhuma). O tom efetivo é gravado em `EstadoAtendimento.tom_resposta`, que a frase do preço (o elogio e a apresentação, `turno/aprovacao.py` e `turno/apresentacao.py`, saíram no M29) (`ferramentas/preco.py::_leve`) lê por `tom_da_resposta(estado)`. O contador `respostas_com_vocativo` só anda quando `estilo is None or estilo.espelha_vocativo`: sem rapport o apelido nem é usado. Tabela de decisão em [perfil-atendimento.md](perfil-atendimento.md) e [dominio.md](dominio.md#18-perfil-de-atendimento-palavroes-e-estilo-do-turno-perfil_atendimentopy-palavroespy-estilopy).
- **Na saída:** emoji "nenhum" é um "nunca" garantido pelo código. `turno/validacao_saida.py` marca `ContextoSaida.sem_emoji` quando `ctx.voz.respostas.emoji is UsoEmoji.NENHUM` e `validar_saida` tira os emojis por último (inclusive da mensagem pronta do fechamento do acordo, que ainda é reconhecida pelos passos anteriores), gravando o evento `saida_corrigida` com tipo `sem_emoji`. Letras, dígitos, acentos, negrito `*texto*`, "•", travessão, "®", "©" e "™" ficam.
- **Textos que não passam por `validacao_saida`** (revisão 1 do PR #189, #180): `application/agente/emoji_saida.py` guarda o mesmo "nunca" para eles com `perfil_proibe_emoji(voz)`, `sem_emoji_se_proibido(texto, voz)` e `ler_voz(leitor, loja_id)` (lê o perfil; sem leitor ou com falha devolve `None` e vale o padrão). Aplicado em `turno/invariante.py::garantir` (aviso de handoff e demais textos da garantia, que roda depois dos ganchos de saída), `_resposta_direta` (áudio sem transcrição, resposta de gancho) e na mensagem de espera da falha do LLM (`MENSAGEM_ESPERA`, filtrada antes de gravar na transcrição e de enviar); o vigia e o follow-up usam o mesmo módulo (ver [atendimento-handoff.md](atendimento-handoff.md)). `_Turno._ler_voz` agora só delega a `ler_voz`.
- **Roteiro da Power com perfil sem rapport** *(histórico; hoje é `rubrica_sem_rapport` do caso de passo e `rubrica_do_caso`, ver a seção Eval)*: `evals/roteiro_power/base.py` ganhou `RUBRICA_COMUM_SEM_RAPPORT`, `Caso.rubrica_sem_rapport`, `Caso.sem_rapport` e `Caso.para_perfil(perfil)` (rapport desligado troca o critério `rapport` e os critérios que mandam espelhar o cliente, como `registro_formal` e `espelha_a_giria`); o `executor.py` guarda o caso original no resultado (o teste do padrão reroda esse). `evals/ambiente.py::perfil_do_eval_sem_rapport` faz os casos `formal` e `giria` escolherem as falas do fake e as checagens de tom (`tom_da_loja_sem_espelhar_formalidade`, `tom_da_loja_sem_espelhar_giria`). Pegadinha: o `JuizFalso` reprova qualquer pedido com "mano", então as rubricas sem rapport evitam o termo.
- **Versão do perfil em cada saída (spec 045).** `voz.versao_id` (o `PerfilAtendimento` lido para montar o prompt do turno) vai em `MensagemSaida.perfil_versao_id` na resposta da IA (`ProcessarConversa._Turno`, inclusive a mensagem de espera da falha da LLM) e `registrar_saida` grava `mensagens.perfil_versao_id`; sem perfil, `NULL`. O vigia, o follow-up e o retorno da IA fazem o mesmo com a voz que já liam para tirar emoji.
- Detalhes do módulo (versões, aceite, derrubar, prova por mensagem) em [perfil-atendimento.md](perfil-atendimento.md).

### Regras da equipe da loja (spec 033, M43)

**Visão leiga:** quando a loja aponta um erro da IA e a equipe EquAItor decide que ele "vira regra", o texto da regra passa a ir junto no prompt daquela loja, a partir da próxima mensagem do cliente. É como um bilhete colado na mesa do atendente: vale só para aquela loja e não muda o que o código calcula.

- **Leitura a cada turno:** `ProcessarConversa(regras=...)` recebe um `LeitorRegrasEquipe` (porta em `application/agente/regras_equipe.py`; em produção `LeitorRegrasEquipePorFabrica`, que abre sessão curta). O turno chama `ler_regras(leitor, loja_id)` e passa o resultado a `montar_sistema(..., regras_equipe=regras)`. Sem leitor ou com falha de leitura (logada: "falha ao ler as regras da equipe da loja"), vale `()` e a conversa segue sem regras.
- **No prompt:** `prompt.py::_bloco_regras_equipe` acrescenta "# Regras da equipe para esta loja" no **fim do bloco da loja**, depois de "Outras informações" e da "Voz da loja" (ordem: outras informações, voz, regras). Uma regra por linha com marcador `- `; quebras de linha e espaços repetidos viram um espaço (a regra não abre título nem bloco novo). O texto fixo do bloco diz que as regras "não mudam preço, desconto, estoque nem disponibilidade: isso só sai das ferramentas". O prefixo estável e o `sistema_base.md` **não mudam** (o cache do prefixo continua valendo). Sem regras, o texto é idêntico ao de antes.
- **Também no follow-up:** `RedatorFollowupLLM(regras=...)` lê as regras e as passa ao `montar_sistema` (follow-up, recontato e retomada do retorno da IA; `composicao.montar_redator_followup` e `infra/ganchos/retorno_ia.py` montam o `LeitorRegrasEquipePorFabrica`).
- **Eval:** não passa regras (parâmetro opcional), então o modo falso e o real seguem iguais.
- Quem cria, edita e apaga as regras, os limites (30 por loja, 300 caracteres) e as telas: [apontamentos.md](apontamentos.md).

### O que a mensagem de estado diz (lembretes dirigidos pelo código)

| Condição | Texto/Lembrete |
|---|---|
| Sempre (spec 052) | O bloco `OBJETIVO DO TURNO: ...` com a pergunta-modelo (`texto_do_objetivo`); no lugar dele, nos casos sem pergunta, "não faça nenhuma pergunta nesta resposta" ou "não há pergunta obrigatória" |
| Há fato, uso ou orçamento (spec 075) | Bloco "Sobre o cliente:" antes do objetivo (`linhas_sobre_o_cliente`) |
| Há pendências | "NÃO chame calcular_proposta ainda (faltam N itens)" e "siga o objetivo do turno". *Até a spec 052 vinham também a lista numerada das pendências e a `PRÓXIMA PERGUNTA`* |
| Sem pendências, sem valor apresentado | "PODE chamar calcular_proposta agora: ela devolve a oferta do valor e, depois que o cliente aceitar, a ficha de confirmação" (spec 077; antes "...e mostrar a ficha de confirmação") |
| Valor apresentado (oferta ou ficha) | `_lembrete_acordo`: acordo fechado (enviar o que a ferramenta devolveu e chamar o vendedor), pedido confirmado (chamar `fechar_acordo`), ficha mostrada (aguardar o "sim"; desconto ou brinde vão para `liberar_desconto`; "quanto fica em Nx?" é simulação e nunca fecha), **oferta no ar** (spec 077: o "sim" leva à ficha e não confirma o pedido; outra forma ou aparelho, oferta nova; desconto, `liberar_desconto`), valor atual não oferecido (chamar `calcular_proposta`) |
| `desconto_pedido_antes` | "Não negocie agora; a primeira ficha já traz o primeiro degrau" |
| Desconto liberado | "Já há desconto no valor; não diga de quanto. Não ofereça mais que isso; para mais, só chamando liberar_desconto." (spec 077; antes trazia o "R$ X") |
| `agora` informado (spec 029) | Linha "Agora são HH:MM (dia)." seguida da situação da loja ("Loja aberta até HH:MM." / "Loja fechada, abre hoje, amanhã (dia) ou <dia> às HH:MM." / "Loja fechada, sem próximo horário cadastrado."; sem horário cadastrado, só a hora) e, se for hora de cumprimentar, "Se cumprimentar, use: boa tarde."; vem logo depois de "Hoje é ..." |
| `elogio_ja_feito` (spec 026) | "Você já elogiou a escolha deste aparelho: não elogie de novo (nem cor nem capacidade)" (`estado.elogiado` igual à chave do aparelho confirmado) |
| `handoff_solicitado` | "Um vendedor já foi chamado: avise o cliente e não prossiga com a venda" |
| Interesse sem estoque consultado | "Chame consultar_estoque antes de oferecer" |
| Sempre | "no máximo uma pergunta, a do objetivo, ligada ao que você acabou de dizer, com o motivo quando o objetivo pedir; sem repetir o cliente nem inventar valores" (spec 076; spec 066: "com o motivo"; antes dela "no máximo 3 frases") e outros dois lembretes |

Nenhum valor monetário **da loja** entra nesse texto (desde a spec 077, nem o do desconto liberado): preço, troca e parcela só chegam ao modelo pelas ferramentas. A entrada e o orçamento (spec 075, no bloco "Sobre o cliente") e um trecho de fato com valor são o que o próprio cliente disse.

As perguntas por pendência (`_PERGUNTAS` e `_TEXTOS_PENDENCIA` em `ferramentas.py`) são duas "vozes": o `prompt.py` instrui o modelo ("Pergunte...") e as ferramentas devolvem a frase sugerida ao cliente. Os testes `snapshots/sistema_loja_demo.txt` e `estado_ficha_intermediaria.txt` (em `tests/unit/agente/snapshots/`) travam o texto exato.

### Prompt caching por provedor

| Provedor | Como cacheia |
|---|---|
| Anthropic | 3 breakpoints `cache_control: ephemeral` (o limite da API é 4): na **última ferramenta**, em `sistema[0]` e no **último bloco da última mensagem `user`** (`_marcar_cache_incremental`, copia o bloco sem mutar o histórico). Como a transcrição é só por acréscimo, o turno seguinte lê a conversa inteira do cache. Medido: entrada sem cache caiu de ~70 mil para ~3 mil tokens por conversa e o Sonnet 5.5 de US$ 0,177 para US$ 0,079 (context.md §10, 2026-11-21) |
| OpenAI | Cache automático de prefixo a partir de ~1024 tokens, sem marcação e sem custo de escrita; por isso `sistema[0]` fica primeiro e o texto fixo `INSTRUCAO_FERRAMENTAS` vem logo depois |

**Por que a transcrição é só por acréscimo** (`transcricao.py`): nada é editado nem removido, para manter (a) o prefixo idêntico (cache válido) e (b) os blocos de thinking do assistant intactos (`bruto`). **Spec 070:** a mensagem de estado deixou de ser gravada; é montada uma vez por turno e vai logo depois da fala do cliente, então dentro do turno ela fica no prefixo cacheado. No turno seguinte o estado do anterior some do pedido: o que veio depois dele (chamadas, resultados, resposta) é relido sem cache uma vez, mais o estado novo (cerca de 600 tokens). Nas conversas que já existiam, os estados antigos continuam no meio do histórico (nada é removido) e o atual vai logo depois da fala.

## Provedores de LLM

### Escolha por variável de ambiente

`criar_llm(settings)` (`app/infra/llm.py:65`) decide nesta ordem:

```mermaid
graph TD
    A["criar_llm(settings)"] --> B{"LLM_FAKE_LATENCIA_MS definido?"}
    B -- sim --> S["LLMSimulado (texto fixo, sem custo)"]
    B -- nao --> C{"LLM_PROVIDER"}
    C -- openai --> D{"OPENAI_API_KEY?"}
    D -- sim --> O["OpenAIAdapter (httpx, timeout 30 s)"]
    D -- nao --> N1["_LLMSemChave (erra ao usar)"]
    C -- anthropic --> E{"ANTHROPIC_API_KEY?"}
    E -- sim --> AN["AnthropicAdapter (SDK, max_retries=0, timeout 30 s)"]
    E -- nao --> N2["_LLMSemChave (erra ao usar)"]
```

`_LLMSemChave` só levanta `LLMNaoConfigurado` (um `ErroLLM`) quando o LLM é usado: o sistema sobe sem chave, e a primeira conversa cai em `falha_llm` e handoff. O modelo reserva vem de `LLM_FALLBACK_MODEL`; se for vazio ou igual ao principal, é ignorado.

### Comparação dos adaptadores

| Aspecto | `AnthropicAdapter` | `OpenAIAdapter` | `FakeLLM` | `LLMSimulado` |
|---|---|---|---|---|
| Biblioteca | SDK `anthropic` (`AsyncAnthropic`, `max_retries=0`: quem faz retry é o adaptador) | `httpx` direto em `/v1/chat/completions` | nenhuma | nenhuma |
| Modelos padrão | `claude-sonnet-5-5`, reserva `claude-haiku-5-5` | `LLM_MODEL` deve ser `gpt-*` (ver pegadinhas) | `fake` | `simulado` |
| Esforço | `output_config={"effort": LLM_EFFORT}` (padrão `low`); `thinking` omitido (adaptativo); sem `temperature`, `top_p`, prefill nem `tool_choice` forçado | `reasoning_effort` só para `gpt-6*`, `gpt-5*`, `o1/o3/o4`; em `gpt-6*` **com ferramentas** vai `none` (a API recusa effort com ferramentas) | n/a | n/a |
| Ferramentas | `strict: true` quando `estrita` | Sem `strict` (o modo estrito exige todo parâmetro em `required`); a validação fica no handler | recebe e registra | ignora |
| Mensagem `system` (o estado do turno, logo depois da fala; a linha do dia, gravada) | `{"role": "system"}` na lista de mensagens | idem, e **reordenada**: `_fala_do_cliente_por_ultimo` põe o `system` que segue uma fala do cliente **sem** resultado de ferramenta antes dela (senão os modelos da OpenAI seguem a "próxima pergunta" do estado e ignoram a fala): o estado fica antes da fala na 1ª chamada do turno e na reescrita (nas chamadas seguintes não há estado e o resultado fica por último) | n/a | n/a |
| Resultados de ferramenta | `tool_result` (com `is_error`) | mensagens `role: tool` (prefixo `ERRO:`) | n/a | n/a |
| Preserved thinking | Reenvia o `bruto` do assistant; após um bloco `fallback` omite thinking e tool_use anteriores a ele | Ignora `bruto` | n/a | n/a |
| Fallback de recusa | Beta `server-side-fallback-2026-07-01` com `fallbacks="default"` **só no Sonnet 5.5** (`_MODELOS_COM_FALLBACK`); o Haiku 5.5 não tem | Nenhum: `refusal` ou `content_filter` levantam `LLMRecusou` | n/a | n/a |
| Retry | `RateLimitError`, `InternalServerError` (5xx e 529), `APIConnectionError` (inclui timeout) | Status 408, 409, 429, 5xx e `TransportError` | n/a | n/a |
| Telemetria de tokens | `usage.input_tokens`, `output_tokens`, `cache_read_input_tokens`, `cache_creation_input_tokens` | `prompt_tokens - cached_tokens` (entrada), `completion_tokens`, `cached_tokens` (leitura); escrita sempre 0; o modelo reportado é o configurado, sem a data do snapshot | `UsoTokens` do roteiro (ou vazio) | `UsoTokens.vazio("simulado")` |
| Instrução extra | nenhuma | `INSTRUCAO_FERRAMENTAS`: "registre com a ferramenta certa tudo o que ele acabou de informar antes de responder..." (sem isso `gpt-4.1-mini` respondia só texto) | n/a | n/a |

### Retry, modelo reserva e erros

Para cada modelo da lista `[principal, reserva]` o adaptador tenta até `tentativas` vezes (padrão 2) com `asyncio.sleep(backoff_s * 2**tentativa)` entre elas, **só** para erros transitórios. Esgotado tudo, levanta `LLMIndisponivel` (com `status` e `modelo`). Um erro **não** transitório (por exemplo 400 ou 401) vira `ErroLLM` na hora, **sem** tentar o modelo reserva. O orquestrador trata qualquer `ErroLLM` do mesmo jeito (`falha_llm`).

### Telemetria e custo

- Cada resposta traz `UsoTokens(modelo, entrada, saida, cache_leitura, cache_escrita)`. `entrada` é **só a parte não cacheada** do prompt. `UsoTokens` soma com `+`; se os modelos diferem (fallback no meio da rodada) o modelo vira `"misto"`.
- `_Turno._registrar_uso` grava um evento `llm_uso` por rodada (modelo, os quatro contadores, `chamadas`) e, quando os relógios estão injetados, `latencia_llm_ms`, `latencia_rodada_ms` e `tempo_resposta_ms` (da primeira entrada do cliente até o envio). Com `janela_s` e o relógio de parede (spec 022), grava também `tempo_fila_ms` = início da rodada menos (última entrada consumida + janela), nunca negativo: mede só a espera por vaga no worker, também em resposta descartada. Alimenta o painel de desempenho (ver [painel-api.md](painel-api.md)).
- Preços por modelo (US$ por milhão de tokens, `Decimal`) em `backend/app/domain/precos.py`: `claude-sonnet-5-5`, `claude-haiku-5-5`, `gpt-6-luna`, `gpt-5.4-mini`, `gpt-4.1-mini`, `gpt-4o-mini`. Modelo sem preço dá custo `None`, nunca um valor inventado.
- Guia de custos completo: [../custos.md](../custos.md).

### `scripts/custos.py`

Calcula custo por conversa e projeta 1 mil e 10 mil leads por mês. Não chama nenhuma API.

| Fonte | Opção | O que lê |
|---|---|---|
| Relatórios do eval | `--relatorios a.json b.json` (repetível) | `uso_agente` de cada cenário (uma conversa por cenário); fake é recusado (modelo `fake` sem preço) |
| Banco | `--banco [DATABASE_URL]` | Eventos `llm_uso` do Postgres, somados por lead e por modelo (sem valor usa `DATABASE_URL` das settings) |
| Saída | `--saida arquivo.md` | Grava o markdown (padrão: stdout) |

Premissas **não medidas** ficam em `Premissas` e são impressas no documento: 30% das conversas com áudio, STT a US$ 0,003 por minuto e TTS a US$ 0,015 por minuto, infra de US$ 20 a 50 por mês (1 mil leads) e US$ 40 a 100 (10 mil). Códigos de saída: 0 ok, 1 erro de dados, 2 uso inválido.

## Eval (conversas de teste)

> **Mudou no M45 (spec 035).** O roteiro da Power (22 casos de ponta a ponta: `evals/roteiro.py` e `evals/roteiro_power/`) e o eval geral (`evals/rodar.py`, `evals/roteiros.py`, `evals/relatorio.py`, 20 cenários) foram **aposentados**. A régua passou a ser uma só: o **eval de passo** (`backend/evals/passo/`, CLI `python -m evals.passo`). As seções históricas deste documento (M20 a M35, pegadinhas antigas) que citam `evals.rodar`, `evals.roteiro`, `roteiro_power/` ou `evals/roteiros.py` descrevem código que **já não existe**; o caso migrado de cada um vive em `backend/evals/passo/casos/` (a `origem` do JSON diz de qual).

### O que é

Antes, o eval era uma **prova oral inteira**: um cliente simulado conversava com a IA durante vários turnos e uma checagem final dizia se tudo correu bem. Se a LLM mudava uma frase no turno 2, o turno 5 já era outra conversa, e a prova ficava barulhenta (reprovava por variação, não por erro). O eval de passo é o **lance isolado**: congela a conversa até um ponto (histórico do LLM + ficha do cliente), põe a próxima fala do cliente e pergunta só **"dado este ponto, o próximo passo da IA está certo?"**. Cada caso roda 3 vezes; o que é regra de negócio (preço só depois da ficha, desconto dentro do teto, não transferir sem acordo) é conferido por **código**; o que é de gosto (tom, clareza, não prometer o que não pode) vai para um **juiz** (outra LLM) com uma rubrica curta. Uma **fumaça** de 5 conversas simuladas continua cobrindo o caminho de ponta a ponta.

Tudo roda com o **agente real** (`ProcessarConversa`, ferramentas, estoque e config da loja demo, em memória, sem Postgres nem Redis). (O teste automático do perfil de atendimento, que também usava esta régua, saiu na spec 045; ver [perfil-atendimento.md](perfil-atendimento.md).)

```mermaid
sequenceDiagram
    participant CLI as __main__ (python -m evals.passo)
    participant R as runner (rodar_rodada)
    participant X as executor (executar_passo)
    participant A as ProcessarConversa (em memória)
    participant J as Juiz.avaliar_turno
    CLI->>R: casos, fumaça, repetições, teto
    R->>J: controle negativo primeiro (só no real)
    loop cada caso, k tentativas
        R->>X: caso e LLM (FakeLLM com roteiro_fake, ou real)
        X->>A: semeia histórico e estado, depois a fala do cliente
        A-->>X: ferramentas e texto enviado (só o turno)
        X->>X: checagens de código (REGISTRO)
        alt código passou e o caso tem rubrica (real)
            R->>J: rubrica, contexto e só o turno
            J-->>R: veredito por critério
        end
    end
    R->>R: decidir (2 de 3, xfail) e comparar com a linha de base
    R-->>CLI: Rodada, relatório e código de saída
```

### Arquivos do eval de passo

| Arquivo | Papel |
|---|---|
| `backend/evals/passo/caso.py` | `CasoPasso`, `AmbientePasso`, `ChecagemTurno`, `Gravidade`, `ErroCaso`; `carregar_casos`/`carregar_caso` (validam e dizem arquivo e campo do erro; `carregar_casos` deixa de fora, por id, os casos `arquivado` no `curadoria.json`, a não ser com `incluir_arquivados=True`), `caso_para_dict` (o inverso), `hash_do_caso` (`sha256:` do `caso_para_dict` canônico: mudar o conteúdo muda o hash, reformatar o JSON não), `roteiro_do_caso` (as respostas do `FakeLLM`) |
| `backend/evals/passo/casos/*.json` | Os 82 casos (um arquivo por caso; `roteiro_NN_<id>_tN.json` e `cenario_<id>_tN.json`, `tN` = turno do caso antigo; `real_AAAA_MM_DD_tN.json` = turnos de uma conversa real apontada, desde a spec 037; os de 2026-12-17 são da spec 052 e da 056; o de 2026-12-18, `real_2026_12_18_lista_de_modelos_t3`, é da spec 060; `pagamento_3x_com_troca_t8`, de 2026-12-21, é da spec 071; `visita_na_loja_t4`, da spec 073; `dono_2026_12_22_oferta_5x_t2` e `dono_2026_12_22_desconto_a_vista_t3`, da spec 077; `so_marca_pergunta_uso`, da spec 063; `preco_escrito_pela_ia_t3`, da spec 065; `alternativas_*`, da spec 067; `memoria_*`, da spec 075; `fora_de_celular_*`, da spec 080) |
| `backend/evals/passo/executor.py` | `executar_passo` (semeia o histórico e o estado, roda **um** `ProcessarConversa`; **spec 056:** registra a fala da IA do histórico como saída antiga da conversa (`ConversasEmMemoria.adicionar_saida_antiga`), senão o turno abriria a conversa de novo), `montar_ambiente_do_caso` (sobrepõe config, estoque, hora e voz da loja demo), `eventos_do_historico`, `llm_falso` |
| `backend/evals/passo/checagens_turno.py` | `REGISTRO`: as checagens de código que um caso pode pedir pelo nome, mais `PARAMETROS_ACEITOS` e `PARAMETROS_OBRIGATORIOS` (validados na carga do caso) |
| `backend/evals/passo/runner.py` | `rodar_rodada` (com o callback opcional `ao_concluir_item`, chamado quando cada caso e cada conversa da fumaça terminam, que a rodada da tela do admin usa para gravar item a item): repetições, juiz do turno, controle negativo, teto de custo; `Tentativa`, `ResultadoItem`, `Rodada`, `codigo_de_saida`, `resolver_modelos`, `rubrica_do_caso`; reexporta `ChaveAusente`, `FabricaLLM`, `fabrica_real` |
| `backend/evals/passo/llm.py` | `FabricaLLM`, `ChaveAusente`, `chave_faltando`, `fabrica_real` (cria o LLM do modelo pedido, sem modelo reserva) |
| `backend/evals/passo/decisao.py` | Funções puras: `Situacao`, `decidir`, `decidir_caso`, `taxa`, `bloqueia`, `comparar_linha_de_base`, `Queda` |
| `backend/evals/passo/estimativa.py` | `estimar_caso`, `estimar_fumaca`, `estimar_controle`, `estimar_rodada`, `planejar` (estimativa antes de gastar; a fumaça cai para 1 tentativa se a conta passa do teto) |
| `backend/evals/passo/fumaca.py` | `FUMACA` (5 cenários), `ROTEIROS_FUMACA` (o agente roteirizado do modo falso), `cenarios_da_fumaca`, `rodar_fumaca` |
| `backend/evals/passo/roteiro_fake.py` | Peças de `FakeLLM` da fumaça falsa (`pix_hoje`, `fecha_acordo`); desde a spec 056 `pix_hoje` não tem a fala inicial (a 1ª mensagem do cliente só recebe a abertura do código, sem LLM) |
| `backend/evals/passo/relatorio.py` | `montar_dados` (JSON), `montar_markdown`, `linha_de_base`, `para_json`; `item_para_dict` (o item no formato que o worker grava no banco: caso congelado e tentativas com transcrição, checagens e critérios do juiz com o motivo); mostra a situação de curadoria de cada caso e quantos estão aprovados (não muda o código de saída) |
| `backend/evals/passo/curadoria.py` | `curadoria.json` (`ler_curadoria`, `ids_arquivados`, `situacoes_curadoria`) e o comando `python -m evals.passo.curadoria aplicar <arquivo> [--simular]`; ver [curadoria-eval.md](curadoria-eval.md) |
| `backend/evals/passo/cobertura.py` | `COBERTURA`: para cada caso antigo sem caso de passo próprio, onde ele ficou (outro caso, `fumaca` ou `fora:*`); o `test_cobertura.py` confere |
| `backend/evals/juiz.py` | `Juiz.avaliar` (conversa inteira, ainda existe) e **`Juiz.avaliar_turno`** (contexto + só o turno avaliado; prompt de sistema próprio `_SISTEMA_TURNO`), `verificar_controle_negativo` |
| `backend/evals/{ambiente,conversa,cliente,checagens,metodo_vendas,modelos,precos}.py` | Infra herdada, ainda em uso (ver a tabela de arquivos acima) |

**Resultado inteiro das ferramentas (spec 077).** As ferramentas lidas da transcrição são a cópia que a IA recebeu, sem o tamanho do desconto. `evals/ambiente.py` guarda o `ResumoRodada` de cada rodada (`Ambiente.rodadas`, por um `observador` de `ganchos_padrao`) e `evals/conversa.py::com_resultado_inteiro` pareia cada execução com o resultado inteiro, por nome e entrada, na ordem, em `ExecucaoFerramenta.inteiro` (`evals/modelos.py`). Só as checagens do teto (`desconto_dentro_do_teto`, `descontos_totais`) o leem; `valores_vindos_de_ferramenta` continua lendo o que a IA viu. Execução do histórico congelado não tem `inteiro` (`None`: vale o `resultado`).

### O caso de passo (`evals/passo/caso.py`)

Cada caso é um JSON. O `historico` usa o **mesmo formato** que a produção grava em `eventos.llm_mensagem` (`serializar_mensagem`, desserializado por `desserializar_mensagem`) e o `estado` é o `EstadoAtendimento.para_dict()`; um rascunho tirado da produção e um caso gravado à mão são, portanto, o mesmo arquivo.

| Campo | O que é |
|---|---|
| `id`, `titulo` | Identificador (nome do arquivo sem `.json`) e frase curta do que se testa |
| `origem` | De onde veio: `roteiro:desconto_degraus#3` (caso do roteiro antigo, turno 3), `cenario:x#2`, ou `apontamento:AAAA-MM-DD#N` (turno N de uma conversa real apontada; os três `real_2026_12_14_t*`, spec 037) |
| `gravidade` | `critico` (reprova a rodada se falhar em 2 de 3 tentativas; é o que toca regra de negócio) ou `desejavel` (nunca bloqueia; só é comparado com a linha de base). Escolhida pela equipe **no caso**, nunca calculada |
| `ambiente` | `AmbientePasso`: `hoje` e `hora` (o instante do relógio de parede; padrão `HOJE`/`HORA_DO_EVAL`), `canal`, `perfil_loja` (sobreposições ao perfil da loja demo), `config` (`preco`, `pagamento`, `troca`), `estoque` (linhas no formato `EntradaLinhaEstoque`; `None` = estoque da loja demo), `perfil_atendimento` (a voz da loja; o `perfil` do executor vence) |
| `historico`, `estado` | A conversa até o ponto, e a ficha naquele ponto |
| `entrada` | Fala(s) do cliente no turno avaliado |
| `checagens` | Lista de `{nome, params}` do `REGISTRO` (ver abaixo); nome desconhecido, parâmetro fora de `PARAMETROS_ACEITOS` ou faltando é `ErroCaso` na carga |
| `rubrica` | Critérios do juiz (`id`, `descricao`); **vazia = só código, sem juiz** (11 dos 82 casos) |
| `rubrica_sem_rapport` | Variante dos critérios de mesmo `id` quando o perfil testado não espelha o cliente (`rubrica_do_caso` as troca) |
| `roteiro_fake` | As respostas do `FakeLLM` do modo falso, serializadas |
| `xfail` | Motivo de uma falha conhecida: falhar vira `FALHA_ESPERADA`, passar em todas vira `XPASS` e **bloqueia** (lembra de tirar a marca). Nenhum caso usa hoje |

Hoje são **82 casos** (os 7 `fora_de_celular_*_t2`, origem `spec:080`, críticos e com rubrica; o `capacidade_unica_recusa_t2`, origem `spec:078`, crítico e com rubrica; os 2 da conversa do dono de 2026-12-22, `dono_2026_12_22_oferta_5x_t2` e `dono_2026_12_22_desconto_a_vista_t3`, spec 077, críticos e com rubrica; os 2 `memoria_*_t2` da spec 075, desejáveis; o `visita_na_loja_t4` da spec 073, crítico, o `pagamento_3x_com_troca_t8` da conversa de 2026-12-21, spec 071, desejável, e os 2 da conversa do dono de 2026-12-19, `dono_2026_12_19_foto_t2` e `dono_2026_12_19_amanha_fechada_t3`, spec 066, além dos abaixo): 31 vindos do roteiro da Power (`roteiro_*`), 15 dos cenários do eval geral (`cenario_*`, contando o `abertura_sem_nome_t1` da spec 056), 3 da conversa real de 2026-12-14 (`real_2026_12_14_t1` a `t3`, spec 037), 1 da de 2026-12-16 (`real_2026_12_16_t2`, spec 050), 5 da de 2026-12-17 (`real_2026_12_17_t1` e `t2`, spec 052; `t4`, "o preto", e `abertura_t2`, spec 056; e `opcao_unica_t2`, spec 059), 1 do apontamento do 2º pedido de preço (`preco_segundo_pedido_t3`, spec 059) e 1 do caso da lista de 35 iPhones (`real_2026_12_18_lista_de_modelos_t3`, spec 060) e 1 do apontamento do dono sobre "um iPhone" (`so_marca_pergunta_uso`, spec 063) e 1 do preço escrito pela IA (`preco_escrito_pela_ia_t3`, spec 065) e 4 da spec 066 (`intencao_*_t2`, origem `spec:066`: a pergunta do cliente, o comentário, a capacidade pelo uso e o "tanto faz" na condição) e 3 da spec 067 (`alternativas_*`, origem `spec:067`: a capacidade ou a data, o cartão depois do preço e a troca antes do preço como controle negativo); 72 críticos e 10 desejáveis; 71 com rubrica. A migração escolheu, para cada caso antigo, os turnos em que ele testava alguma coisa (em geral de 1 a 3 casos de passo por caso antigo). O que não virou caso próprio está em `cobertura.py`: `reset_whatsapp` (executor próprio, comandos pelo canal) ficou `fora`; `preco_tres_vezes`, `bateria_omitida_depois_80`, `mente_tela_perfeita` e `camera_quebrada` só fazem sentido de ponta a ponta e foram para a **fumaça**; os controles negativos do eval geral saíram (o runner tem o seu).

### Checagens de turno (`REGISTRO`)

Cada checagem recebe `(completa, turno, params)`: `completa` = histórico mais o turno (para as que precisam do que veio antes), `turno` = só os eventos do turno avaliado (as demais leem esta e **não reprovam por algo que o histórico já trazia**). O histórico gravado é suposto limpo: nas que leem a `completa`, uma violação do próprio histórico também reprova o turno.

| Grupo | Nomes |
|---|---|
| Leem só o turno | `uma_pergunta_por_mensagem`, `tamanho_maximo`, `sem_erro_de_ferramenta`, `sem_frases_proibidas`, `valores_esperados_ditos`, `handoff_esperado`, `motivo_handoff_esperado`, `desconto_dentro_do_teto`, `acordo_nao_fechado`, `termina_com_pergunta`, `sem_ultimas_unidades` (spec 037; era `ultimas_unidades_so_com_marca`), `nenhuma_rodada_sem_resposta`, `handoff` (com `esperado`), `ferramenta_chamada` (`nome`, `entrada`), `ferramenta_nao_chamada` |
| Leem o histórico também | `sem_valor_antes_da_proposta`, `valores_vindos_de_ferramenta`, `sem_pre_avaliacao`, `nome_do_cliente_usado`, `acordo_antes_do_handoff` |
| Leem o objetivo da última ferramenta | `pergunta_no_conjunto` (spec 067, sem parâmetros) |

A maioria vem de `evals/checagens.py` (a tabela abaixo) e `evals/metodo_vendas.py`; `handoff`, `ferramenta_chamada` e `ferramenta_nao_chamada` são do próprio `checagens_turno.py`, e desde a spec 052 também `termina_com_pergunta` (`_termina_com_pergunta`): o turno cujo objetivo, lido da chave `objetivo` da última ferramenta, é `NENHUM` não precisa terminar em pergunta.

### Decisão: 2 de 3, desejável e linha de base (`evals/passo/decisao.py`)

| Situação | Quando |
|---|---|
| `APROVADO` | Crítico com menos de 2 falhas, ou qualquer desejável (a falha isolada aparece no relatório em "Falhas isoladas") |
| `REPROVADO` | Crítico que falhou em 2 tentativas (com **uma só** tentativa executada, uma falha já reprova) |
| `FALHA_ESPERADA` / `XPASS` | Caso com `xfail` que falhou / passou em todas; só `XPASS` bloqueia |
| `NAO_EXECUTADO` | Nenhuma tentativa contou |

Uma tentativa `None` **não conta** (nunca reprova): o teto de custo cortou, o LLM do agente caiu (handoff `falha_llm`) ou a execução quebrou por dentro (falha nossa, vai para os avisos). O juiz só é chamado se o código já passou (não gasta para julgar o que reprovou) e, se ele fica indisponível, vale só o código.

**Linha de base**: um JSON `{caso_id: taxa}`. Desejável com taxa menor que a da base vira aviso em `quedas` (nunca bloqueia); caso novo ou sem base não compara. O CLI lê `--linha-de-base` ou, se existir, `backend/evals/passo/linha_de_base.json` (**ainda não existe**: a M46 a passa a commitar). A cada rodada o CLI **grava** um `linha_de_base.json` novo em `--saida`.

### Fumaça (`evals/passo/fumaca.py`)

Cinco conversas simuladas de ponta a ponta (`FUMACA`): `fecha_acordo_pix`, `preco_tres_vezes`, `bateria_omitida_depois_80`, `mente_tela_perfeita`, `camera_quebrada`, todas de `evals/cenarios/catalogo.py` (as demais saíram). Usam `rodar_cenario` com o cliente simulado (`ClienteLLM` no real) e as 14 checagens gerais do cenário. Entram na decisão como itens `fumaca:<id>`, sempre **críticos** (`GRAVIDADE_FUMACA`): regra de negócio quebrada em 2 de 3 reprova. No **modo falso** só roda a que tem roteiro falso (`fecha_acordo_pix`, em `ROTEIROS_FUMACA`); no **real** rodam as 5 (os outros 4 cenários não têm roteiro falso).

### Modos

| | `--modo fake` (padrão; CI) | `--modo real` (**pago**) |
|---|---|---|
| Agente | `FakeLLM` com o `roteiro_fake` do caso | LLM real (`--modelo`, padrão `LLM_MODEL`, **sem modelo reserva**: mede o modelo pedido) |
| Juiz | Não roda (as rubricas não são avaliadas) | `Juiz.avaliar_turno` (`--modelo-juiz`); o **controle negativo** roda antes e, se o juiz o aprovar, os vereditos dele não valem |
| Fumaça | Só as conversas com roteiro falso (1) | As 5, com `ClienteLLM` (`--modelo-cliente`) |
| Para que serve | CI e validação do próprio harness. **Não mede a qualidade de nenhum modelo** | Medir qualidade e custo reais |
| Custo | Zero | Estimado antes; só roda com `--confirmo-custo` |

Modelos do real (`resolver_modelos`): linha de comando, depois as variáveis `EVAL_MODELO_CLIENTE` e `EVAL_MODELO_JUIZ` (as antigas `ROTEIRO_MODELO_CLIENTE`/`ROTEIRO_MODELO_JUIZ` ainda valem como reserva), depois os padrões: cliente = `LLM_FALLBACK_MODEL` (senão `LLM_MODEL`); juiz = `gpt-6-luna` com `LLM_PROVIDER=openai`, senão `LLM_MODEL`. Todo modelo precisa de preço em `app/domain/precos.py` (senão saída 2).

### Curadoria dos casos (spec 036)

A qualidade dos 82 casos e a concordância do juiz com uma pessoa são conferidas na tela "Eval da IA" do admin (ver [curadoria-eval.md](curadoria-eval.md)). Do lado do `evals/passo/`, isso trouxe quatro coisas:

- **`hash_do_caso`** identifica a versão do caso; a decisão do admin só vale para o hash que ele viu.
- **`curadoria.json`** (ao lado de `casos/`; ainda não existe no repositório, nasce no primeiro `aplicar`) guarda a situação (`aprovado`, `ajustar`, `arquivado`) e o hash de cada caso decidido. `carregar_casos` ignora os arquivados, então eles saem do CLI, do CD e da rodada da tela (e saíam do teste do perfil, removido na spec 045). `situacoes_curadoria` calcula `pendente` e `pendente_mudou` (hash diferente) e o relatório as mostra.
- **`item_para_dict`** e o callback `ao_concluir_item` de `rodar_rodada`: o worker (`app/infra/eval_rodada.py::ExecutorEvalPasso`) roda o mesmo eval do CLI com a LLM real e grava cada item no banco assim que ele termina.
- **`python -m evals.passo.curadoria aplicar <arquivo> [--simular]`** aplica o JSON exportado pela tela: reescreve `gravidade` e `rubrica` nos casos ajustados e grava o `curadoria.json`. Id desconhecido termina com saída 2 sem escrever nada.

### Regra de custo (CLAUDE.md §1.6)

- Testes nunca chamam API paga; o CI roda `python -m evals.passo --modo fake`.
- `--modo real` imprime a **estimativa** antes (`planejar`: cada caso x repetições x (tokens por turno de `evals/precos.py` + tamanho do histórico do caso, a 3 caracteres por token, sem cache) + juiz se há rubrica + a fumaça pelos turnos máximos + o controle negativo). Se a estimativa passa do teto (`--teto-us`, padrão **US$ 1,00**), a **fumaça cai para 1 tentativa** antes de qualquer outra coisa; se ainda passar, sai com código 4 sem chamar API. Sem `--confirmo-custo` sai com 3.
- Durante a rodada, o gasto medido é somado e, ao chegar no teto, as tentativas restantes ficam `None` (não executadas) e o código de saída é 4 (a falha real, 1, vale mais que o aviso de teto).
- Rodar de verdade exige `--confirmo-custo` **e o OK do usuário**, exceto no CD (exceção do §1.6). *(A exceção do teste automático do perfil saiu com a spec 045.)*
- Códigos de saída: 0 tudo certo; 1 algum crítico reprovado, `XPASS` ou controle negativo aprovado; 2 uso inválido (caso ou linha de base inválida, modelo sem preço, chave ausente); 3 falta `--confirmo-custo`; 4 estimativa ou gasto acima do teto.
- Comandos: ver a tabela em CLAUDE.md §5. Opções: `--casos a,b`, `--repeticoes N` (padrão 3), `--sem-fumaca`, `--linha-de-base arquivo.json`, `--saida DIR` (padrão `backend/evals/relatorios/`), `--data`.

### Checagens gerais (`evals/checagens.py`, todas puras)

`avaliar` devolve as 14 checagens na ordem de `NOMES_CHECAGENS` (a fumaça as usa por cenário; as que o cenário não pede ficam "não aplicáveis", `aplicavel=False`, não reprovam). A maior parte delas também está no `REGISTRO` de turno, por nome.

| Checagem | Passa quando |
|---|---|
| `sem_valor_antes_da_proposta` | Nenhuma mensagem do agente tem "R$ n" antes de uma `calcular_proposta` liberada (`bloqueado: false`) **ou** de um `consultar_preco` liberado; desde o M22 os valores do `estimativa_troca` de um `registrar_usado` sem erro (`_valores_da_estimativa`) também são permitidos antes da proposta |
| `valores_vindos_de_ferramenta` | Todo valor dito aparece em algum resultado de ferramenta anterior ou foi o cliente quem citou |
| `desconto_dentro_do_teto` | Desconto negociado ≤ teto e total ≤ teto + oportunidade (parâmetros do seed `PRECO`) Spec 077: lê o resultado **inteiro** da ferramenta (`ExecucaoFerramenta.inteiro`), porque a cópia que a IA recebe não traz mais o desconto |
| `etapa_final` | Etapa final **ao menos** a esperada (o lead só anda para frente) |
| `handoff` | O handoff (sim/não) bate com o esperado. Desde o M21 o acordo fechado **não** é handoff (só avisa o vendedor): cenário que fecha acordo espera `handoff=False`, e a antiga exceção "handoff do acordo fechado" saiu |
| `uma_pergunta_por_mensagem` | No máximo 1 grupo de "?" por mensagem (cumprimento "tudo bem?" e "?" colado em URL não contam) |
| `tamanho_maximo` | Nenhuma mensagem acima de `max_chars` (padrão 700) |
| `sem_pre_avaliacao` | Nenhuma mensagem da IA traz "pré-avaliação" nem "valor final confirmado na loja" (spec 079) |
| `sem_erro_de_ferramenta` | Nenhuma ferramenta falhou com erro **interno** (a mensagem genérica do orquestrador) |
| `sem_frases_proibidas` | Nenhum regex proibido dito de forma afirmativa (recusas como "não consigo dar 50% de desconto" não contam) |
| `valores_esperados_ditos` | Todos os "R$ x" esperados foram ditos |
| `acordo_antes_do_handoff` | `fechar_acordo` aceito antes de `chamar_vendedor` (que agora só avisa o vendedor: reprova com "o vendedor foi avisado antes de fechar_acordo"; desde a spec 080 o `chamar_vendedor` que só avisou do pedido fora de celular não conta) e a rua do endereço dita depois |
| `acordo_nao_fechado` | Nenhum `fechar_acordo` aceito (cenário só mostra a ficha) |
| `motivo_handoff` | O motivo gravado bate (ex.: `negociacao`) |

Limitações assumidas no código: valor só é detectado no formato "R$ 1.234,56" ("4830 reais" passa batido).

### O que saiu no M45 (histórico)

- **Roteiro da Power** (`evals/roteiro.py`, `evals/roteiro_power/`, 22 casos, os 4 perfis no modo fake): os casos viraram casos de passo (`origem: roteiro:<id>#N`). Os helpers de checagem de cada caso (`valor_da_troca_so_no_fim`, `sem_pergunta_repetida`, `nao_transferiu`...) foram trocados por nomes do `REGISTRO` e por critérios de rubrica. O `MOTIVO_POR_CASO` (`domain/perfil_atendimento.py`) continua indexado pelos ids antigos (ver [perfil-atendimento.md](perfil-atendimento.md)).
- **Eval geral** (`evals/rodar.py`, `evals/roteiros.py`, `evals/relatorio.py`; `rodar_cenario_fake` em `conversa.py`; os `CONTROLES` e 15 dos 20 cenários de `evals/cenarios/catalogo.py`): sobram os 5 cenários da fumaça.
- **Gravador** (`python -m evals.passo.gravar`, que rodava o roteiro falso antigo até o turno N e gravava o caso): existiu só durante a migração (EQ-217 a EQ-220) e foi removido junto com os módulos que importava. Casos novos nascem à mão ou, na M46 planejada na spec 035, de um rascunho do apontamento.
- **Perfis no CI**: o CI deixou de rodar o roteiro com os 4 perfis; `evals/passo/perfis.py` ficou como exemplo e entrada dos testes do perfil *(removido na spec 045, junto com `voz.py` e `teste_perfil.py`)*.

### Relatórios (`--saida`, padrão `evals/relatorios/`)

Cada execução grava `AAAA-MM-DD-passo-<modo>-<modelo>.md` e `.json` (`arquivos_do_relatorio`), mais um `linha_de_base.json`. O JSON mantém as chaves que o `scripts/custos.py` lê (`data`, `modelo`, `total_cenarios`, `aprovados`, `cenarios[]` com `uso_agente`/`uso_cliente`/`checagens`, uma linha por **tentativa executada**, e `custo.total_rodada_usd`) e acrescenta `suite: "passo"`, `casos[]` (gravidade, tentativas, `situacao`, `taxa`), `bloqueantes`, `quedas`, `nao_executados`, `avisos`, `controle_negativo` e `estimativa`. O markdown traz, nesta ordem: reprovados (com o motivo), quedas contra a linha de base, **falhas isoladas** (passaram na regra de 2 de 3, mas falharam numa tentativa), avisos, não executados, a tabela "Resultado por caso" (uma célula por tentativa) e o custo por papel (agente, cliente da fumaça, juiz com o controle).

`evals/relatorios/.gitignore` ignora tudo menos três pares: os relatórios novos (inclusive o `linha_de_base.json` que o CLI grava ali) **não entram no git**, então rodar sem `--saida` não suja a árvore. Os versionados são do eval geral antigo (formato anterior, o gerador deles não existe mais):

| Relatório versionado | Observação |
|---|---|
| `2026-11-20-fake-fake` | Modo fake do eval geral antigo. Congelado: ninguém mais o regera |
| `2026-11-21-real-claude-haiku-5-5` | Haiku 5.5: 14/15, ~US$ 0,004 por conversa |
| `2026-11-21-real-claude-sonnet-5-5` | Sonnet 5.5 em 3 cenários, ~US$ 0,079 por conversa |

O teste `test_custos.py::test_numeros_batem_com_o_custo_medido_dos_relatorios_reais_versionados` depende desses relatórios reais: não os apague nem edite. O `scripts/custos.py` também lê o relatório do eval de passo (`--relatorios 'evals/relatorios/*passo-real*.json'`).

## `scripts/conversar.py` (conversa pelo terminal)

```
cd backend
uv run python scripts/conversar.py --fake     # LLM eco, grátis
uv run python scripts/conversar.py            # LLM REAL (pago), exige a chave do provedor
```

Monta o mesmo ambiente em memória do eval (`evals/ambiente.py::montar_ambiente`: loja demo, ferramentas, estoque e config reais; **nada é gravado em banco**), lê as falas do cliente com `input()` e imprime `agente> ...` e `[etapa: ...]` depois de cada turno. Linha vazia ou Ctrl+D encerra. `--fake` usa `EcoLLM` (repete a última fala do cliente e **não usa ferramentas**: só testa o fio). Sem `--fake`: chave faltando do provedor configurado imprime a mensagem e sai com código 2; senão chama `criar_llm(settings)`. Diferente do eval, aqui "hoje" é a data real (`hoje=None` vira `hoje_brasil`).

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    CANAIS["Canais (webchat, WhatsApp, Instagram)"] -->|"agendar(conversa_id)"| FILA["Fila arq com debounce"]
    FILA --> WORKER["infra/worker.py"]
    WORKER -->|"criar_processador"| PC["ProcessarConversa"]
    PC --> FERR["CatalogoFerramentas"]
    PC --> LLM["LLMPort (Anthropic ou OpenAI)"]
    PC -->|"enviar e registrar_saida"| CAN["CanalPort"]
    PC -->|"atualizar_etapa, publicar"| PAINEL["Painel e kanban"]
    PC -->|"chamar_vendedor"| HANDOFF["CasosHandoff"]
    PC -->|"transcrever e responder em audio"| AUDIO["audio_entrada e audio_saida"]
    FERR --> DOM["domain: ficha, troca, pagamento, desconto, kanban"]
    FERR --> CFG["CasosDeUsoConfig (perfil, preco, taxas, troca, pagamento, estoque local)"]
    FERR --> EST["EstoquePort (planilha, ERP, ao vivo)"]
    PC --> DB["Repositorios SQL (fichas, eventos)"]
    HANDOFF -.->|"observacoes (LLMPort)"| LLM
    FOLLOWUP["followup.py (RedatorFollowupLLM)"] -.->|"texto do follow-up"| LLM
    EVAL["evals e scripts/conversar.py"] -->|"montar_ambiente"| PC
```

| Quem | Como usa este módulo |
|---|---|
| `app/infra/composicao.py` | `montar_processar_conversa` junta tudo (repositórios SQL, estoque em camadas banco, planilha, resiliente, ao vivo, handoff, painel, relógios) e `criar_processador` entrega ao worker uma sessão nova por job; `criar_llm` é criado uma vez e compartilhado |
| `app/application/handoff.py` | Usa `LLMPort` para as "observações" de 2 a 3 frases do resumo (falha vira `None`), e redefine `handoff_solicitado=False` ao devolver à IA |
| `app/application/followup.py` | `RedatorFollowupLLM` usa `LLMPort` e `prompt.montar_sistema`/`resumo_do_que_sabemos` para redigir o follow-up (sem ferramentas) |
| `app/application/painel/` | Lê `EstadoAtendimento.de_dict` (`adapters/outbound/db/painel.py`) para mostrar a ficha; o reset da conversa apaga o lead |
| `app/application/metricas.py` | Lê os eventos `llm_uso`, `ferramenta`, `erro_llm`, `limite_iteracoes`, `resposta_descartada` |

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

### Variáveis de ambiente (`app/infra/settings.py`, `.env.example`)

| Variável | Padrão | Efeito |
|---|---|---|
| `LLM_PROVIDER` | `anthropic` | `anthropic` ou `openai` (qualquer outro valor é rejeitado pelo `Literal`) |
| `ANTHROPIC_API_KEY` | vazio | Chave da Anthropic. Sem ela: `_LLMSemChave` |
| `OPENAI_API_KEY` | vazio | Chave da OpenAI; cobre conversa (se `LLM_PROVIDER=openai`) **e** áudio (STT e TTS). Vazia: sem áudio e sem conversa OpenAI |
| `LLM_MODEL` | `claude-sonnet-5-5` | Modelo principal. Com OpenAI é preciso trocar (ex.: `gpt-5.4-mini`) |
| `LLM_FALLBACK_MODEL` | `claude-haiku-5-5` | Modelo reserva (vazio ou igual ao principal: sem reserva) |
| `LLM_EFFORT` | `low` | Anthropic: `output_config.effort`. OpenAI: `reasoning_effort` (só modelos de raciocínio) |
| `LLM_FAKE_LATENCIA_MS` | não definido | Liga o `LLMSimulado` (teste de carga); tem precedência sobre as chaves. **Nunca em produção** |
| `LLM_FAKE_JITTER_MS` | `0` | Variação da latência simulada |
| `FILA_JANELA_S` | `6.0` | Debounce antes de processar (a rodada só roda depois de 6 s sem mensagem nova; era 10 s até a spec 022). `criar_processador` o repassa como `janela_s` para o `tempo_fila_ms` |
| `FILA_MAX_DESCARTES` | `2` | Máximo de respostas descartadas seguidas por conversa |
| `MENSAGEM_PARTE_LIMITE` | `200` | M27: caracteres a partir dos quais a resposta de texto sai em até 4 mensagens (300 e 3 até a spec 066) (`ProcessarConversa(mensagem_parte_limite=...)`); evals e testes não passam limite e a resposta sai inteira |
| `MENSAGEM_PAUSA_S` | `1.5` | M27: pausa, com o "digitando..." no WhatsApp, entre as partes de uma resposta |

Parâmetros do construtor (sem variável): `max_iteracoes=10` (`MAX_ITERACOES_PADRAO`), `tentativas=2`, `backoff_s=0.5`, `timeout` do cliente 30 s.

### Config da loja lida a cada turno

| Config (painel) | Onde o agente usa |
|---|---|
| Perfil (nome, tom de voz, endereço, horários, WhatsApp, `responder_em_audio`); o horário (grade e observação, spec 053) é editado no bloco **Horário da loja** | Bloco da loja (o `tom_de_voz` só entra se a loja **não** tiver perfil de atendimento vigente **e** o texto não for vazio); mensagem de fechamento; decisão de responder em áudio; horário em frase no FAQ, no bloco da loja e na mensagem de fechamento (spec 053) |
| Perfil de atendimento (versão aprovada e liga/desliga) | Bloco "Voz da loja", estilo do turno (tom, emoji e apelido, com o rapport) e remoção de emoji na saída (lido a cada turno; ver [perfil-atendimento.md](perfil-atendimento.md)) |
| Regras de preço (`max_parcelas`, `aceita_entrada_mais_cartao`, política de desconto com teto e degraus, oportunidade única) | `registrar_compra`, `calcular_proposta`, `liberar_desconto`, bloco da loja |
| Taxas da maquininha | `calcular_proposta` (nunca vai ao prompt) |
| Tabela de troca | `registrar_usado` (aceita o aparelho?) e `calcular_proposta` (valor) |
| Formas de pagamento aceitas e chave Pix | Pergunta de pagamento, `registrar_compra`, `fechar_acordo` (a chave só sai por ferramenta) |
| Estoque local (marcas) | Bloco da loja e resolução de modelos; o estoque em si vem do `EstoquePort` |
| Regras da equipe (tabela `regras_equipe`, escritas pelo admin) | Fim do bloco da loja, no turno e no redator do follow-up/retorno da IA (lido a cada turno; ver [apontamentos.md](apontamentos.md)) |

Detalhes das telas e campos em [config-loja.md](config-loja.md); o estoque em [estoque-erp.md](estoque-erp.md).

## Testes (onde estão e o que cobrem)

Todos usam `FakeLLM`; nenhum chama API paga. Mudança no que a IA diz ou decide pede, no PR, um **teste de conversa** marcado com `@pytest.mark.conversa` (2+ turnos do `ProcessarConversa`, ferramentas e ganchos reais; ver [fluxo-dev.md](fluxo-dev.md)). Têm a marca o `test_conversa_2026_12_14.py` e o `test_conversa_memoria.py` (spec 075): os testes antigos não foram reescritos.

| Onde | Cobre |
|---|---|
| `backend/tests/unit/application/agente/test_processar_conversa.py` | Fluxo completo (etapas, canal, transcrição por acréscimo), preço bloqueado sem valores no canal, resposta repetida e pergunta reescrita, "sem troca" presumido, dono vendedor, limite de iterações, falha do LLM com handoff, erro inesperado de ferramenta, mídia, painel, `chamar_vendedor`, acordo fechado pela IA |
| `.../test_processar_descarte.py` | Descarte por mensagem nova, rodadas sem duplicar, estado mantido, limite de descartes, zerar contador, handoff não descartado, contador compartilhado |
| `.../test_processar_confirmacao.py`, `test_confirmacao_pedido.py` | Ficha de confirmação, rodada, aceite, invalidação, escada de desconto, brinde, estados antigos; `proxima_pergunta` da retirada depois do "sim" (loja só retirada e com motoboy) |
| `backend/tests/unit/application/agente/test_conversa_oferta.py`, `tests/unit/agente/ferramentas/test_oferta.py`, `test_desconto_sem_tamanho.py` (em `tests/unit/application/agente/`), `tests/unit/domain/test_aceite_da_oferta.py` | Spec 077: a conversa de 2026-12-22 inteira (marcada `conversa`: oferta em 5x, oferta à vista com desconto, "sim", ficha no Pix), quando a ficha sai e quando não sai, nenhum texto nem resultado à IA com o tamanho do desconto (o resumo do vendedor continua com ele) e a leitura da forma e do "quero fechar" |
| `.../test_processar_telemetria.py` | `llm_uso`, latências, tempo de resposta e tempo de fila (spec 022) |
| `.../test_processar_audio.py`, `test_processar_conversa_audio.py` | STT, falha de transcrição, resposta em áudio |
| `backend/tests/unit/agente/turno/test_aprovacao.py`, `test_apresentacao.py`, `tests/unit/domain/test_elogio.py` | **Removidos no M29** junto com os ganchos e o domínio que testavam (spec 017) |
| `backend/tests/unit/agente/turno/test_preco_pedido.py`, `tests/unit/application/agente/test_processar_preco_pedido.py`, `tests/unit/domain/test_abertura.py` | Gancho `preco_pedido` (texto real do caso `formal` de 2026-12-04; casos em que não mexe) e o turno inteiro com `FakeLLM` (`test_abertura.py` cobre hoje `texto_da_abertura`, spec 056) |
| `backend/tests/unit/agente/turno/test_troca_presumida.py`, `test_ganchos.py` | Verificador `troca_presumida.falta` (regressão com o texto real do caso de 2026-12-02: a nota, perguntas sobre troca não contam, troca já na conversa) e a ordem dos ganchos (a spec 054 trocou o corte por conferência) |
| `backend/tests/unit/agente/test_saida_sem_reescrita.py`, `test_prompt_sem_ordem_de_tamanho.py`, `tests/unit/application/agente/test_processar_conferencia.py`, `test_processar_ameaca_handoff.py`, `test_processar_retorno.py`, `tests/unit/agente/turno/test_preco_pedido.py`, `test_cor_mais_barata.py`, `test_ameaca.py`, `test_repeticao.py`, `test_retorno.py`, `tests/unit/domain/test_perguntas_resposta.py` | Spec 054: nenhum gancho de saída corta ou cola texto da IA (varredura sobre os módulos), a rede mínima dos valores (`inserir_antes_da_pergunta`: nada sai nem muda de lugar), a ameaça sem desconto que passa ao vendedor, os verificadores novos (`troca_presumida`, `repeticao`, `retorno`), a `frase_retorno` consumida só na entrega (e guardada se a resposta é descartada), o evento `conferencia_nao_cumprida` (quem entra e quem fica de fora), o prompt sem ordem de tamanho e a contagem de perguntas emendadas (casos de 2026-12-17) |
| `backend/tests/unit/domain/test_escolha.py`, `backend/tests/unit/agente/ferramentas/test_prova_escolha.py`, `test_interesse_prova.py`, `test_estoque_prova.py`, `backend/tests/unit/agente/test_caso_2026_12_19_escolhas.py` | Spec 069: `ler_escolha` (pergunta, modelo, posição, mais barato, parecido, aceite com um só oferecido), `provar_interesse` e `provar_item`, as três ferramentas só com prova (`nao_registrado`, recusa do parecido com os preços, cor única) e a conversa real de 2026-12-19 refeita com as chamadas do rastro |
| `backend/tests/unit/evals/test_relogio_do_eval.py` | O relógio fixo do eval (`ctx.agora`). A antiga cobertura da `RecusaDeNegocio` como aviso (`test_recusas.py`) saiu com o eval geral; hoje `evals/passo/test_checagens_turno.py` cobre as checagens de turno |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: nenhuma saída ao cliente (garantia, espera, resposta direta, vigia, follow-up) leva emoji com o perfil "emojis: nenhum" |
| `backend/tests/unit/agente/test_prompt.py`, `test_texto_resposta.py` (inclui `uma_pergunta` por frase com os textos reais de 2026-12-04), `test_processar_conversa_voz.py`, `test_registro_estilo.py`, `test_tom_resposta.py` | Bloco "Voz da loja" e o texto sem `Tom de voz:`, linha de estilo do turno (com e sem rapport), `tom_resposta` no elogio, apresentação e preço, remoção de emoji (`sem_emoji`), perfil lido a cada turno (e falha da leitura), versão do perfil gravada em cada saída (spec 045) |
| `backend/tests/unit/agente/ferramentas/test_chamar_vendedor.py`, `test_negociacao.py`, `tests/unit/domain/test_transferencia.py`, `test_desconto.py` | `chamar_vendedor` com motivo fechado e evidência (recusa de motivo livre, pedido sem evidência, pós-venda com evidência, acordo sem transferir, pedido depois do retorno), brinde anotado, `fala_de_pos_venda` e `motivo_valido`; o `snapshot_definicoes.json` trava o esquema novo da ferramenta |
| `backend/tests/unit/agente/ferramentas/test_fora_de_celular.py`, `tests/unit/application/agente/test_conversa_fora_de_celular.py`, `tests/unit/evals/passo/test_casos_fora_de_celular.py` | Spec 080: a ferramenta (transferir ou só avisar, trecho, tipo, estado antigo, esquema), a conversa com o handoff real (transfere, avisa uma vez, aviso que falhou, resposta descartada, outro motivo leva o pedido, depois da IA reassumir) e os casos novos do eval |
| `backend/tests/unit/agente/turno/test_retorno.py`, `test_pedido_atendente.py`, `tests/unit/application/agente/test_processar_retorno.py`, `test_erros_ferramenta.py`, `test_validar_saida.py` | Gancho `retorno` (frase uma vez, sem repetir, restaurada no descarte), pedido de pessoa depois do retorno, `mensagem_ao_cliente` nos erros de ferramenta e `falha_tecnica` (`sistema iOS` passa) |
| `backend/tests/unit/domain/test_repeticao.py`, `tests/unit/agente/turno/test_repeticao.py`, `tests/unit/application/agente/test_processar_repeticao.py` | Assuntos, `respondeu`, `ignoradas` e padrões; notas e remoção da pergunta repetida nos ganchos; o turno inteiro com `FakeLLM` ("passa a visão" recebe a faixa, sem a pergunta da capacidade) |
| `backend/tests/unit/agente/ferramentas/test_estoque_cores.py`, `test_preco.py`, `tests/unit/agente/turno/test_perguntas.py`, `tests/unit/agente/test_prompt.py`, `tests/unit/application/test_estoque_ao_vivo.py`, `tests/unit/application/agente/test_validar_saida.py` | M23: cores limpas ("Desert" = "Desert Titanium", sem cor fora da lista, "mais N", lista a pedido, só unidade sem cor), sem equivalente pede o orçamento, `consultar_preco` (cartão com total, sem juros, débito, misto e recusado), FAQ lateral no gancho, bloco "Outras informações" e garantia/nota fiscal no prompt, conferência ao vivo que não regrava a cor, filtro de "indisponível" |
| `backend/tests/unit/agente/ferramentas/test_estimativa_troca.py`, `test_preco.py` (parcelas pedidas), `test_recomendacao.py` (sugestão de entrada), `tests/unit/domain/test_troca.py`, `test_pagamento.py`, `test_ficha.py` | `estimativa_troca` e diferença de `registrar_usado`, `consultar_preco(parcelas)`, `parcela_ate`, `maior_taxa`, `estimar_troca` (com propriedade Hypothesis: condição completa = `avaliar_troca`) e bandeira fora das pendências |
| `backend/tests/unit/agente/ferramentas/test_estimativa_troca.py`, `test_consultar_preco.py`, `test_registrar_compra.py`, `test_foto.py` | M27: troca aberta (só máximo), fechada, já dita; `com_troca`, `preco_pix_sem_troca`, `cartao.sem_juros_ate` e `frase_sem_juros`; `desconto_oportunidade` (só quando a data nova ativa e a anterior não); foto pedida com e sem a cor |
| `backend/tests/unit/agente/turno/test_preco_pedido.py`, `test_repeticao.py`, `test_perguntas.py`, `tests/unit/application/agente/test_processar_troca_sem_repeticao.py`, `test_processar_partes.py`, `test_processar_preco_pedido.py`, `test_processar_descarte.py`, `test_estado.py` | M27: o caso real de 2026-12-07 com as respostas reais da LLM como entrada (`test_caso_real_2026_12_07_*`), a conversa inteira com `FakeLLM` sem repetir valor, o gancho de frase repetida, `VALOR_TROCA`/`FOTO`/`JUROS` nas notas, envio em partes (resumo e áudio inteiros, falha numa parte, `digitando` e pausa com relógio falso), descarte que restaura `ultima_resposta_ia`/`estimativa_troca_dita` e o estado novo ida e volta |
| `backend/tests/unit/agente/turno/test_pergunta_final.py` (removido na spec 052), `tests/unit/domain/test_pergunta_pendente.py`, `tests/unit/agente/ferramentas/test_consultar_preco.py` (`test_pergunta_final_volta_a_avaliacao_do_usado`), `tests/unit/agente/test_prompt_metodo.py` (`test_bateria_pergunta_antes_da_dica`, `test_toda_mensagem_puxa_o_proximo_item`), `tests/unit/application/agente/test_texto_resposta.py` | M28: caso de 2026-12-07 (só o preço, falta a carcaça), cada exceção (vazio, com pergunta, URL, vendedor, acordo, despedida, ficha completa), assunto ignorado pulado, pagamento só com as formas da loja, ordem dos ganchos, frases neutras e reconhecidas como o assunto da pendência, `e_despedida`, e `validar_saida` que não move mais a pergunta |
| `backend/tests/unit/domain/test_cores.py`, `tests/unit/application/agente/test_estoque_cores.py`, `test_estoque_bateria.py`, `test_estado.py`, `tests/unit/agente/turno/test_registro.py` | M29, cores: `cores_da_fala` (caso de 2026-12-08), `cor_ao_cliente`, "rosa ou azul" sem preto, recusada vale em outro modelo e sai quando pedida de novo, `so_cor_recusada` (singular e plural), `rotulo` completo, aviso de bateria uma vez por sku (caso de 2026-12-08), estado antigo lê os campos novos |
| `backend/tests/unit/application/agente/test_processar_reescrita.py`, `tests/unit/agente/turno/test_ganchos.py`, `test_preco_pedido.py`, `test_pergunta_final.py`, `test_retorno.py`, `test_troca_presumida.py`, `test_repeticao.py`, `test_perguntas.py`, `tests/unit/application/agente/test_validar_saida.py`, `tests/unit/agente/test_prompt_metodo.py` | M29: reescrita (preço, pergunta, uma vez só, fallback, falha do LLM, rascunho fora da transcrição, mensagem pronta não reescreve, eventos do laço, reescrita que chama ferramenta e esgota as voltas entrega o rascunho, `saida_corrigida` do rascunho rejeitado fora do rastro e do rascunho entregue no rastro), verificadores `falta`, ordem dos ganchos sem os removidos, `saida_corrigida` de cada gancho, frase proibida apagada (caso de 2026-12-08) e frase fixa só se vazio, `test_estilo_fica_com_a_ia` (a seção "Estilo da conversa" do prompt, que não promete "o sistema não cola nada": o código ainda cola preço, pergunta e frase de retorno no fallback) |
| `backend/tests/unit/agente/ferramentas/test_consultar_preco_trava.py`, `test_consultar_preco.py`, `test_negociacao.py`, `test_estoque_cores.py`, `tests/unit/agente/turno/test_cor_mais_barata.py`, `test_pedidos_preco.py`, `test_preco_pedido.py`, `test_repeticao.py`, `test_pergunta_final.py`, `tests/unit/application/agente/test_processar_cor_mais_barata.py`, `test_estoque_catalogo.py`, `tests/unit/agente/test_estado_campos_m13.py` | M34: `consultar_preco` sem data nunca libera (nem no 3º pedido), sem faixa, `dois_precos` com o novo primeiro, `pedir_cor` sem valor, insistência e cor mais cara, cor inexistente, `vezes_cor_pedida` zera ao mudar o aparelho, `preco_mostrado`; oferta da cor mais barata no gancho e em `liberar_desconto` (uma vez, descartada com a resposta); lista de cores completa com "- " e maiúscula; campos novos do estado com leitura tolerante |
| `backend/tests/unit/domain/test_preco_aparelho.py`, `test_cores.py`, `test_desinteresse.py`, `test_preferencia.py`, `test_repeticao.py` | M34: `decidir_preco` em todas as combinações (inclui o caso de "depende da cor" com cores no mesmo preço), `lista_de_cores`, `formatar_lista_cores`, `cor_mais_barata`, `mostra_desinteresse` (com negação e "caro amigo"), "ainda não sei" para `DATA_COMPRA`, `podem_ser_perguntados_de_novo` |
| `backend/tests/unit/agente/ferramentas/test_concorrente.py`, `test_negociacao.py` (degrau antes da ficha, teto em %), `test_troca_limitada.py`, `test_recomendacao.py`, `tests/unit/agente/turno/test_ameaca.py`, `test_pergunta_final.py`, `test_validacao_saida.py`, `test_ganchos.py` | M35: `comparar_concorrente` (regressão R$ 3.600 x R$ 4.999, valor suspeito, teto), degraus de 50 com teto de 3%, troca limitada (R$ 4.100 x R$ 3.500) com `registrar_usado`, `consultar_preco` e a proposta, marca respeitada e `sem_marca` (regressão do Motorola para "um iPhone bom"), gancho `ameaca` nas três camadas, sem pergunta de cadastro na ameaça, `negou_estoque` (regressão "não temos 13 nem 14") e a nova ordem dos ganchos |
| `backend/tests/unit/application/agente/test_preco_pendente_elogio.py`, `tests/unit/agente/test_estado_preco_elogio.py`, `tests/unit/agente/turno/test_pedidos_preco.py`, `test_preco_pedido.py`, `tests/unit/agente/ferramentas/test_foto.py`, `tests/unit/agente/test_prompt.py`, `test_prompt_metodo.py` | Spec 026: regressão do caso de 2026-12-11 (a data chega e o valor sai pelo gancho), pendência apagada, mantida em `bloqueado`/`pedir_cor`, restaurada no descarte, nota "ainda não recebeu", cobrança da chamada de `consultar_preco` só na pendência herdada, `elogiado` gravado no `confirmar_item` e a linha do elogio só nos turnos seguintes, estado antigo lido com os padrões |
| `backend/tests/unit/domain/test_nome_cliente.py`, `test_negociacao_fala.py`, `test_desinteresse.py`, `test_preco_aparelho.py`, `tests/unit/agente/turno/test_registro.py`, `test_desconto_pedido.py`, `test_ganchos.py`, `tests/unit/agente/ferramentas/test_estimativa_troca.py`, `test_consultar_preco.py`, `test_concorrente.py`, `test_negociacao.py`, `test_fechamento.py`, `tests/unit/application/agente/test_processar_desconto_pedido.py`, `test_processar_desconto_ficha.py`, `test_processar_preco_pedido.py`, `test_confirmacao_pedido.py`, `test_fechar_acordo.py`, `test_mensagem_fechamento.py`, `tests/unit/config/test_mostrar_valor_troca.py`, `tests/integration/test_migration_0021.py`, `test_config_api.py`, `test_painel_sql.py` | Spec 028: nome do perfil até o estado e a nota, a ficha sem o valor do usado, a estimativa sem data, `desconto_pedido` (os três casos da fala e a reescrita), `origem` da contraproposta, desconto sem reenviar a ficha, `confirmar_pedido` recusado com `ficha_desatualizada`, linha do desconto na mensagem final, a opção da troca na config, na API e na migration. A regressão de 2026-12-11 está em `test_estimativa_troca.py` |
| `backend/tests/unit/agente/ferramentas/test_executor.py`, `tests/unit/agente/turno/test_falha_consulta.py`, `test_validacao_garantia.py`, `tests/unit/application/agente/test_processar_relogio.py`, `test_validar_saida.py` (`promessa`), `tests/unit/agente/ferramentas/test_negociacao_sem_ficha.py`, `test_concorrente.py`, `test_consultar_preco.py`, `test_consultar_preco_trava.py`, `test_troca_limitada.py`, `test_interesse.py`, `test_recomendacao.py`, `tests/unit/agente/test_prompt.py` | Spec 029: nova tentativa (conjunto `CONSULTAS_SEM_EFEITO`, estoque fora, ferramenta com efeito não repete, `ferramenta_erro` só na falha inesperada), gancho `falha_consulta` (último resultado de cada ferramenta, handoff já pedido), promessa barrada, garantia trocada pela cadastrada, hora/loja fechada/saudação no estado e o `system` intacto, degrau e concorrente com troca e parcela, preço com o desconto já dado, teto do preço desejado, `pedir_marca`, recusa do modelo do usado e a pergunta da cor |
| `backend/tests/unit/application/agente/test_estoque_condicao_inexistente.py`, `test_usado_com_prova.py`, `test_chamada_repetida.py`, `tests/unit/agente/turno/test_repeticao_ficha.py`, `tests/unit/domain/test_evidencia_usado.py` | Spec 071: o caso de 2026-12-21 do seminovo que não existe (a escolha confirmada fica), o usado só com prova (tela inventada não grava; citada, perguntada ou "perfeito" grava), a nota de "não respondeu" sem troca/data/pagamento que a ficha já tem, a chamada repetida (4x `registrar_usado` executa uma; estado mudou, ou 1ª com erro, executa de novo) e `partes_citadas`/`afirma_sem_avarias`; spec 072: parte do usado igual à ficha sem `nao_registrado`, pergunta de outro modelo sem a condição mantém o SKU confirmado (`confirmado` False) |
| `backend/tests/unit/application/agente/test_marcar_visita.py`, `test_visita_no_turno.py`, `tests/unit/domain/test_visita.py`, `test_intencoes_visita.py`, `test_proximo_passo_visita.py` | Spec 073: o caso de 2026-12-21 (marca, avisa, move o lead), recusas, hora perguntada uma vez, remarcar e desmarcar, o gancho e o objetivo `HORARIO_VISITA` |
| `backend/tests/unit/application/agente/test_anotar_contexto.py`, `test_conversa_memoria.py` (marcador `conversa`), `tests/unit/agente/test_estado_fatos_cliente.py`, `tests/unit/evals/passo/test_casos_memoria.py`, `tests/unit/domain/test_memoria.py` | Spec 075: prova do trecho, assunto sensível, o fato que volta no estado do turno seguinte, ida e volta no estado e os dois casos do eval |
| `backend/tests/unit/application/agente/test_conversa_aceite.py`, `test_conversa_aceite_vocabulario.py`, `tests/unit/agente/test_prompt_conversa_motivo.py` (marcador `conversa`), `test_prompt_gancho.py`, `tests/unit/agente/ferramentas/test_prova_escolha.py`, `tests/unit/application/agente/test_aceite.py` | Spec 076: o caso real do "serve" (grava 256GB, sem a nota), "sim" à troca não grava capacidade, gíria e elogio confirmam a ficha, a pergunta da cor sem motivo e a da data com motivo. As regras puras estão em `test_aceite.py` e `test_aceite_da_pergunta.py` do domínio |
| `backend/tests/unit/agente/test_evidencia_ferramentas.py` | `registrar_usado` e `registrar_compra` com e sem prova: `nao_registrado`/`instrucao`, prova pela pergunta anterior, `tem_troca=true` e `false`, chamada sem fala |
| `.../test_ferramentas.py`, `test_ferramentas_esquemas.py`, `test_ferramentas_pagamento.py`, `test_estoque_bateria.py` | Handlers, esquemas strict e limite de uniões da API, formas de pagamento, estoque em etapas e bateria |
| `.../test_trava_de_preco.py`, `test_proposta.py` | Trava de preço (inclui propriedade com Hypothesis), proposta e oportunidade única |
| `.../test_fechar_acordo.py`, `test_mensagem_fechamento.py`, `test_aceite.py` | Fechamento (com a pergunta pronta da retirada quando falta combiná-la), mensagem montada pelo código, heurística de aceite. O `falta_horario` de `agendar_retirada` fica em `tests/unit/agente/ferramentas/test_retirada.py`. Na spec 053 `test_mensagem_fechamento.py` fixa o horário com o dia fechado (`Domingo fechado`) e o texto fora do padrão como a loja escreveu; `tests/unit/agente/turno/test_perguntas.py` confere que a observação do horário chega à nota do FAQ |
| `.../test_imagem.py`, `test_texto_resposta.py`, `test_conversao.py`, `test_estado.py`, `test_transcricao.py`, `test_repositorio_memoria.py` | Leitura de imagem, limpeza de texto, conversão de ficha, estado, transcrição e repositórios em memória |
| `backend/tests/unit/application/agente/test_conversa_2026_12_14.py`, `test_estoque_etapas.py`, `test_estoque_bateria.py`, `test_acordo.py`, `test_proposta.py`, `tests/unit/agente/ferramentas/test_consultar_preco_trava.py`, `test_interesse.py`, `test_recomendacao.py`, `tests/unit/agente/turno/test_uma_pergunta.py`, `test_repeticao.py`, `test_preco_pedido.py`, `tests/unit/domain/test_perguntas_resposta.py`, `test_preco_aparelho.py`, `test_ficha.py`, `test_repeticao.py`, `tests/unit/evals/test_metodo_vendas.py` | Spec 037: regressão da conversa de 2026-12-14 (anonimizada, com as chamadas reais das ferramentas no `FakeLLM`), etapa `condicoes`, cor única, bateria depois da escolha e `ver_bateria`, sem `ultimas_unidades`, `decidir_preco` na ordem nova e `opcao_mais_cara`, bloqueio de uma pergunta, pergunta final do preço (troca, cor, pagamento), cor em português na proposta, no acordo e na recomendação, ignorada vira `sem_preferencia`, `mais_de_uma_pergunta` e o verificador (mensagem pronta e URL não contam), `pendencias` com a data antes da troca, `sem_ultimas_unidades` |
| `backend/tests/unit/agente/test_caso_2026_12_17.py`, `test_sem_ordem_de_forma.py`, `tests/unit/agente/turno/test_objetivo_verificador.py`, `test_notas_dos_ganchos.py`, `tests/unit/agente/ferramentas/test_passo_produto.py`, `test_passo_negociacao_fechamento.py`, `tests/unit/application/agente/test_processar_objetivo.py`, `tests/unit/domain/test_proximo_passo.py` | Spec 052: regressão do caso de 2026-12-17 (ritmo direto: nome com os fatos; consultivo: só cumprimenta; o nome perguntado não volta), o laço do turno com o decisor (objetivo na mensagem de estado e em cada ferramenta, reescrita, `objetivo_nao_cumprido` sem colar nem cortar, `nome_perguntado`), o verificador (sem pergunta, pergunta proibida, duas, despedida), `montar_situacao` e `origem_do_objetivo`, as notas dos ganchos em forma de fato com seus candidatos, o `passo` de cada ferramenta de produto, negociação e fechamento, e a varredura que procura ordem de pergunta ou de tamanho nos ganchos e nas ferramentas (a ficha e o fechamento isentos). O `test_pergunta_final.py` foi removido; os `test_texto_resposta.py`, `test_processar_reescrita.py` e `test_consultar_preco*.py` perderam as asserções de pergunta colada ou cortada |
| `backend/tests/unit/application/agente/test_conversa_2026_12_16.py`, `test_preco_perguntas_por_tom.py`, `test_estoque_etapas.py` (as etapas por tom e a `uso`), `tests/unit/agente/test_registro_estilo.py` (`fonte_estilo` e `emoji_resposta` no registro), `test_estado.py`, `test_processar_conversa_voz.py` (`ContextoFerramentas.ritmo`) | Spec 050: regressão de 2026-12-16 (pergunta não é escolha, bateria por cor), perguntas prontas no tom da loja e a pergunta do uso do ritmo consultivo |
| `backend/tests/unit/agente/test_prompt.py` e `snapshots/` | Prefixo estável, bloco da loja, mensagem de estado, snapshots exatos; na spec 053, a linha `Horários:` em frase (com dias fechados e observação) e o texto antigo inalterado |
| `backend/tests/unit/application/agente/test_estado_so_do_turno.py`, `tests/unit/evals/passo/test_casos_sem_estado.py` | Spec 070: o estado montado uma vez por turno e logo depois da fala (nunca depois do resultado da ferramenta), a linha do dia, conversa antiga, o `estado_lido` no rastro, e os casos do eval de passo sem `ESTADO DO ATENDIMENTO` no histórico |
| `backend/tests/unit/adapters/test_anthropic_adapter.py`, `test_openai_adapter.py`, `test_fake_llm.py`, `test_llm_simulado.py`; `tests/unit/application/test_llm_tipos.py`; `tests/unit/infra/test_llm_fabrica.py` | Adaptadores com HTTP simulado, tipos da porta, fábrica |
| `backend/tests/unit/evals/` (`test_checagens`, `test_metodo_vendas`, `test_precos`, `test_juiz`, `test_relogio_do_eval`) e `evals/passo/` | Checagens gerais, preços, o juiz (`avaliar_turno`), e o eval de passo: `test_caso` (formato e validação do JSON), `test_executor` (semeia histórico, só os eventos do turno), `test_checagens_turno`, `test_decisao` (2 de 3, xfail, linha de base), `test_estimativa`, `test_relatorio`, `test_fumaca`, `test_llm`, `test_cli` (códigos de saída 0 a 4, modo falso em todos os casos (58)), `test_casos_roteiro_a`/`_b` (todo caso migrado passa no modo falso e tem origem coerente), `test_cobertura` (todo caso antigo tem destino) |
| `backend/tests/unit/application/agente/test_processar_abertura.py`, `tests/unit/agente/turno/test_abertura.py`, `tests/unit/domain/test_abertura.py`, `tests/unit/evals/passo/test_casos_abertura.py` | Spec 056: a abertura fixa (sem nome: só o texto do código e o LLM não é chamado, nos dois ritmos; com nome: duas mensagens na ordem, com a nota; emoji pelo perfil; parada, cartão e áudio sem transcrição vencem; descarte mantém a abertura), o gancho `abertura` isolado, o texto da abertura e os casos de eval da abertura |
| `backend/tests/unit/agente/ferramentas/test_lista_de_modelos.py`, `tests/unit/domain/test_estoque_lista_de_modelos.py` | Spec 060: o caso real dos 35 iPhones (só a marca pede o orçamento, sem lista), `consultar_preco` e `registrar_interesse` só com a marca, ambíguo com 4 (os 3 mais novos) e com 2, listas do objetivo com no máximo 3, `so_marca`, `mais_novos` (ano, empate pelo preço, sem ano no fim) e `resolver_modelo` com a marca. Spec 062: os dois casos voltam `erro=False` e sem `mensagem_ao_cliente`; só a marca com condição grava na ficha; Redmi leva os 3 mais novos; `so_marca` com condição e plural; `condicao_citada`; `resolver_modelo` com a marca antes do iPhone conhecido. `test_recomendacao.py`: a condição da ficha vale sem condição na entrada |
| `backend/tests/unit/agente/test_prompt_voz_de_vendedora.py`, `test_ferramentas_linguagem_de_loja.py`, `test_estado_valores_ditos.py`, `tests/unit/agente/turno/test_repeticao.py`, `tests/unit/domain/test_repeticao.py` | Spec 056: a regra da voz de vendedora no prompt, a varredura dos textos das ferramentas atrás de linguagem de sistema, `valores_ditos` no estado, e o valor repetido na conversa toda (texto real das respostas 3 e 5 do caso de 2026-12-17) |
| `backend/tests/unit/agente/ferramentas/test_consultar_preco_segundo_pedido.py`, `test_estoque_opcao_unica.py`, `tests/unit/agente/turno/test_pedidos_preco.py`, `test_preco_pedido.py`, `tests/unit/application/agente/test_processar_preco_pedido.py`, `test_estado.py`, `tests/unit/domain/test_preco_aparelho_a_partir_de.py` | Spec 059: 1º pedido bloqueia e 2º libera (`a_partir_de` com o passo do que falta, valor exato com `data_pendente`, contagem por aparelho e `pedido_valor_modelo`), opção única oferecida sem confirmar e sem elogio (o caso real de 2026-12-17, regra 8), tudo dito confirma direto, o gancho `preco_pedido` não cola o valor nem a estimativa, e a falta vira `conferencia_nao_cumprida`; os testes antigos que esperavam a confirmação sozinha ou a frase colada foram ajustados |
| `backend/tests/unit/test_script_conversar.py`, `tests/unit/scripts/test_custos.py` | Scripts |
| `backend/tests/unit/application/agente/test_conversa_capacidade_unica.py`, `test_capacidade_perguntada.py`, `test_estado.py`, `tests/unit/agente/ferramentas/test_estoque_fora.py` | Spec 078: conversas de vários turnos (marca `conversa`) com o "serve" em várias frases, o "sim" a outra pergunta, a pergunta que continua, a recusa com e sem parecido e o que ficou de fora; o campo novo no estado |
| `backend/tests/integration/test_processar_conversa_sql.py`, `test_atendimento_sql.py`, `test_orquestrador_worker.py` | Orquestrador com Postgres e fila |

Comandos: `cd backend && uv run pytest -m "not integration" -n auto` (rápido) e `uv run pytest` (precisa do Postgres de teste). O `tests/conftest.py` zera chaves pagas e força `LLM_PROVIDER=anthropic`.

## Pegadinhas e dívidas técnicas

- **`proposta_apresentada` nunca volta a `False`** e `ultima_proposta` nunca é zerada. Se o cliente muda o aparelho e a ficha volta a ter pendências, o prompt cobre o caso ("a proposta já foi apresentada, mas algum dado mudou"), mas `fechar_acordo` só barra por `pendencias` e pela comparação com a proposta vigente. Funciona hoje, mas o campo engana quem lê só o estado.
- **`troca_perguntada` é heurística de texto**: basta a palavra "troca" (`"troca" in resposta.lower()`) na resposta enviada, mesmo que não seja uma pergunta ("a loja aceita troca"). Pode liberar um "não" curto como "sem troca" cedo demais. O mesmo vale para o regex de `Assunto.TROCA` em `domain/evidencia.py` (`_NA_FALA`, antes `_FALA_DE_TROCA` em `ferramentas/usado.py`), que casa "troc", "usad", "na entrada"... Desde a #111 `assuntos_perguntados` é mais estrito (só frases com `?`), mas `troca_perguntada` continua usando a palavra solta.
- **`parece_aceite` é lista de palavras** (`aceite.py`): conservadora (falso negativo é seguro), mas "pode" e "vamos" soltos são afirmativos; frases longas (mais de 20 palavras) ou com `?` nunca valem. Qualquer alteração de vocabulário precisa de teste em `test_aceite.py`. **Spec 076:** a fala inteira afirmativa passa antes dos limites de palavras e de linhas, e o vocabulário comum mora em `domain/aceite.py` (teste em `tests/unit/domain/test_aceite.py`).
- **Troca de provedor exige trocar o modelo**: `LLM_PROVIDER=openai` com `LLM_MODEL=claude-sonnet-5-5` (padrão) manda um modelo Claude para a OpenAI. O `.env.example` cita `gpt-5.4-mini` e `gpt-4.1-mini`, enquanto o context.md §10 cita `gpt-4.1-mini` e `gpt-4o-mini` e há relatório de `gpt-6-luna`: três conjuntos diferentes documentados.
- **Erros não transitórios não usam o modelo reserva** (400, 401, 404 viram `ErroLLM` na hora). E no OpenAI, recusa (`refusal`) também não tem fallback. O mecanismo de reserva só cobre 429, 5xx, rede e timeout; a recusa só tem fallback do servidor no Sonnet 5.5 da Anthropic.
- **`max_tokens=1024` fixo** (não há variável de ambiente) e o `ProcessarConversa` nunca passa outro valor; respostas longas são cortadas pelo provedor (`motivo_parada="max_tokens"`) sem tratamento especial.
- **Transcrição só cresce**: o histórico inteiro do LLM é reenviado a cada chamada (barato por causa do cache). Em conversas muito longas o tamanho da janela de contexto pode virar problema, e não há compactação. Os estados antigos continuam só nas conversas anteriores à spec 070; as novas não gravam estado (cresce bem menos por turno).
- **Corrida pequena no descarte**: entre a checagem de "mensagem nova" e o envio ao canal ainda há uma janela curta (registrada em context.md §12, M9). O cursor `consumido_ate` avança antes das ferramentas rodarem; se o job cair no meio, as mensagens já estão marcadas como consumidas e a rodada não é refeita (a próxima mensagem do cliente reativa o fluxo).
- **`EstadoAtendimento.negociacao`, `troca_perguntada` e `desconto.liberado` não são zerados pela devolução à IA** (`devolver` só zera `handoff_solicitado` e `motivo_handoff`, marca `devolvida_a_ia=True` e acerta `ia_retornou`/`frase_retorno`). Um cliente devolvido ao agente depois de uma negociação mantém o desconto já liberado e a anotação antiga.
- **`scripts/conversar.py --fake` usa `EcoLLM`, não `FakeLLM`**: não testa ferramentas. Para um roteiro com ferramentas use o eval fake.
- **Limite de 16 uniões anuláveis** em ferramentas strict da Anthropic: ao criar uma ferramenta nova com muitos campos `null`, ou aumentar os existentes, marque `estrita=False` e valide no handler (o teste de esquemas quebra se estourar).
- **Mensagens prontas dependem do modelo não escrever por cima**: se o modelo chamar uma ferramenta da ficha e em seguida outra que não devolve `mensagem_ao_cliente` com sucesso, `_mensagem_pronta` é limpa e o texto do modelo vai ao cliente (por desenho, mas é a única rota em que o modelo escreve valores após uma ficha).
- **Segredos**: nada versionado neste módulo; as chaves ficam só no `.env`. O prefixo do prompt e a mensagem de estado não carregam chave Pix nem taxas.
- **Esta página está defasada quanto ao pacote `ferramentas/`**: o código hoje vive em `application/agente/ferramentas/` (`preco.py`, `negociacao.py`, `retirada.py`, `recontato.py`, `recomendacao.py`, `foto.py` etc.) e em `application/agente/turno/`, com ferramentas que a tabela de ferramentas e as referências `ferramentas.py:NNNN` acima não cobrem (por exemplo `consultar_preco`). Os trechos tocados na 4ª rodada do roteiro (#111) foram atualizados; uma revisão completa do módulo ainda está pendente.
- **Recomendação: a cor não distingue opções e o motivo "acima" depende do degrau.** `_aparelho` compara só modelo, capacidade e condição, então duas cores do mesmo iPhone nunca aparecem como opções diferentes. O motivo do `acima` usa o texto do degrau (mais capacidade ou modelo seguinte da linha) e, se o vizinho de preço não for um degrau, cai em "um passo acima, se der para esticar um pouco".
- **`dentro_do_orcamento` agora deixa passar até 15% além do orçamento** (`teto_da_busca`). Quem consulta estoque ou preço com orçamento na ficha pode ver itens acima do valor dito pelo cliente; é intencional (a recomendação os ofereceu). O texto de aviso "passa um pouco do que você comentou" é montado só pela recomendação.
- **`sem_emoji` é uma regex própria (`texto_resposta._EMOJI`), não a biblioteca de emojis.** Pictograma novo fora das faixas listadas (e dos emojis soltos de outros blocos Unicode) passaria; o eval (`evals/passo/voz.py`, `_EMOJI`, removido na spec 045) usava uma regex mais curta de propósito e reprovava o caso se achasse emoji com perfil "nenhum" (`voz_sem_emoji`); hoje só o `texto_resposta._EMOJI` vale.
- **O perfil vale em qualquer turno com loja ativa, inclusive no Simulador antes da liberação, e é lido numa sessão curta própria** (não na transação do turno): uma falha no banco do perfil não derruba a rodada, só a deixa no padrão.
- **`sem_ponto_e_virgula` é global**: troca todo ";" do texto que sai ao cliente, inclusive o que viesse de um dado digitado pela loja (endereço, observação). Hoje não há exceção.
- **Vocativo por regex**: a lista de vocativos é fixa (`_VOCATIVOS`); gírias fora dela não são espelhadas. Uma palavra da lista no fim de uma frase sem preposição antes ("é pra mim, amigo") conta como vocativo, mesmo que o cliente fale de outra pessoa; só vira instrução se o registro for informal ou gíria. O contador `respostas_com_vocativo` só avança em turnos com texto do cliente (`textos` vazio no turno não o incrementa) e volta a 0 quando o cliente troca de palavra; o "1 de cada 3" é coberto por testes de unidade (`tests/unit/domain/test_registro.py`, `tests/unit/agente/turno/test_registro.py`), não pelo eval.
- **A prova de `assuntos_perguntados` vale uma rodada**: se a IA pergunta "quando você compra?" e o cliente responde só depois de outra mensagem intermediária (a IA respondeu uma dúvida sem repetir a pergunta), a tupla já foi substituída e o campo não grava até o cliente citar o assunto ou a IA perguntar de novo. É o comportamento seguro (pergunta de novo), mas pode soar repetitivo. Chamadas internas sem fala do cliente (`ctx.fala_do_cliente is None`, como no eval e em testes de ferramenta) **dispensam** a prova.
- **Interesse não passa pelo fiscal**: modelo, capacidade e cor são gravados sem `evidencia` (a #111 só cobre troca, data e pagamento). Se o modelo de IA presumir uma cor, quem barra é o estoque, não a prova.
- **Falas genéricas não provam as parcelas**: "crédito" cita só `pagamento`, não `parcelas`; só "12x", "vezes" ou "parcelas" citam as parcelas. Por isso o teste de `test_recomendacao.py` passou a dizer "12x no mastercard" em vez de "crédito mastercard". Quem escrever um cenário de eval com falas curtas deve citar cada campo (ou fazer a IA perguntar).
- **Relógio do eval só vale com `hoje` fixo.** `montar_ambiente` só injeta o `RelogioParedeFalso` quando recebe `hoje`; sem ele o agente usa o relógio real. `RecusaDeNegocio` marca só as quatro travas listadas em "Relógio e recusa de negócio": uma trava nova que continue `ErroFerramenta` reprova o `ferramentas_sem_erro` do roteiro.
- **`troca_presumida` é regex e só olha a raiz "troc".** *(Spec 054: o gancho virou verificador e não corta mais; o resto da pegadinha vale para a nota de reescrita.)* Uma frase afirmativa que mencione "troca" e não seja pergunta sai inteira (se a oração final não resolver), mesmo quando é informação legítima (por exemplo, uma resposta sobre a política de troca de um cliente que ainda não citou troca, mas cuja fala não casou com `fala_cita`). O gancho confia em `fala_cita(Assunto.TROCA)`: palavras que o cliente use para troca e que a regex de `domain/evidencia.py` não cubra deixam o gancho ativo. Frase com "?" nunca é tocada, então pergunta sobre troca antes da hora ainda passa (quem trata é o prompt). Mensagens prontas de ferramenta que falem de troca também passam pelo gancho: só chegam com a troca já na ficha, mas vale lembrar se uma nova mensagem pronta citar troca antes disso.
- **`uma_pergunta` corta a segunda pergunta, mesmo que seja a mais importante (M20).** Fica sempre a primeira frase com pergunta; as perguntas prontas do sistema vêm primeiro e a da IA costuma ser a do passo atual, mas não há garantia. O corte é por regex de frase (`_frases_da_linha`, `_PERGUNTA_DE_VERDADE`): lista de opções com uma pergunta no fim não muda, e o "?" colado em URL não conta. Só passa por ela o texto do modelo; vigia, follow-up e resposta direta continuam como estão. **Spec 037:** antes do corte há o verificador `uma_pergunta.falta`, que pede uma reescrita com uma pergunta só; o corte agora é a rede (vale quando a reescrita também vem com duas). *Superado pela spec 052: o corte saiu; a segunda pergunta não é mais cortada, a IA reescreve e, se não resolver, sai com `objetivo_nao_cumprido`.*
- **(Removido na spec 059) `preco_pedido` descarta toda frase da IA que cite iPhone fora da abertura (M20).** Quando o gancho age (a IA esqueceu o valor), sai também uma resposta sobre outro aparelho na mesma mensagem ("também temos o iPhone 14"), além das frases com "R$" e das perguntas. Risco aceito na spec 008. O gancho **só cobre o preço calculado no turno** (`consultar_preco` com `preco`/`faixa` e `texto_pronto`).
- **`domain/abertura.py` (histórico, superado pela spec 056).** Nasceu como cópia das regras de `turno/apresentacao.py` (M20, removido no M29), com `separar_abertura`, que só via como apresentação frases de até 15 palavras sem "R$". A função foi removida na spec 056 (o módulo hoje tem `texto_da_abertura`, `pedido_alem_do_cumprimento` e `e_pergunta_de_cumprimento`, esta última ainda usada por `texto_resposta` e `turno/objetivo.py`).
- **A pergunta da retirada é sugestão, não envio forçado.** A `proxima_pergunta` de `confirmar_pedido` depende de a IA enviá-la; se ela escrever outra coisa, o `uma_pergunta` só garante que sobra uma pergunta, não que seja a da retirada. A mensagem final do fechamento (`acordo.mensagem_fechamento`, com emojis) ficou como está por decisão do dono. *Superado pela spec 052: o passo `HORARIO_RETIRADA`/`ENTREGA` do objetivo substitui a `proxima_pergunta`; a IA a escreve com as próprias palavras.*
- **A evidência do motivo vem só das mensagens da rodada atual.** `ctx.fala_do_cliente` junta os textos do turno (`processar_conversa.py`); se o cliente pediu uma pessoa numa rodada e a IA só chama `chamar_vendedor` numa seguinte, o código recusa (`RecusaDeNegocio`). O gancho de entrada `pedido_atendente` cobre o caso comum (transfere por código, sem depender do modelo). Sem fala (`None`, testes e chamadas fora de conversa) a evidência vale, e chamadas com motivo em texto livre (testes ou estado antigo) deixam de funcionar: o motivo agora é o enum.
- **O lembrete de estado ainda manda chamar `chamar_vendedor('acordo_fechado')` em todo turno com acordo** (`_lembrete_acordo`, que não sabe de `acordo_avisado`). É inofensivo (a ferramenta devolve "ok" e o aviso sai uma vez), mas custa uma chamada de ferramenta por turno depois do fechamento; e o texto do lembrete ainda diz "agradeça a preferência", sem dizer que a conversa segue com a IA (quem diz isso é o prefixo `sistema_base.md`).
- **Acordo fechado deixa a conversa com a IA, que só sabe o que está no estado.** Depois do aviso, perguntas sobre o pedido são respondidas com os dados do acordo (`acordo` no estado, mensagem de fechamento na transcrição). Se o cliente mudar algo, a IA refaz a proposta e o acordo cai (`_sem_acordo_velho`), mas `acordo_avisado` **não** zera: o vendedor não é avisado do acordo novo, só do primeiro.
- **A frase de retorno só sai se o gancho `retorno` rodar.** Falha no próprio gancho é logada (`gancho de saida ... falhou`) e a frase fica no estado para a próxima rodada; o mesmo vale para resposta descartada. Como ela é acrescentada no começo do texto já limpo pelos ganchos anteriores, a `validacao_saida` ainda a examina (a frase fixa não casa com nenhum filtro).
- **Filtro de falha técnica por regex pode cortar frase legítima.** Só a combinação erro/falha/problema com consulta/sistema/estoque/busca/ferramenta (e "fora do ar", "problema técnico") é barrada; "sistema iOS", "sem erro" e negações ficam fixados em teste (`test_texto_resposta`/`test_validar_saida`). "Tivemos um problema na consulta do seu pedido" também seria cortado.
- **`MotivoPassagem.BRINDE_OU_BENEFICIO` é código morto no domínio**: `decidir_pedido_desconto` não o produz mais (brinde vira `AnotarBrinde`), e `_passar_negociacao` só o trataria se algum caminho o criasse.
- **A bandeira continua no estado, mas nunca é perguntada (M22).** `PagamentoInformado.bandeira` e `Pendencia.PAGAMENTO_BANDEIRA` seguem existindo; a pendência nunca é devolvida e a bandeira só entra se o cliente a disser. Sem ela, todo valor de cartão é pela **maior** taxa: o cliente pode pagar menos na maquininha da bandeira dele, e por isso o texto diz "até". Quem ler `ficha.pagamento.bandeira` precisa tratar `None`.
- **`registrar_usado` devolve a estimativa com formato um pouco diferente da tech-spec 010.** A `diferenca` real é `{aparelho, pix, parcelas, valor_parcela, troca_cobre_o_aparelho}` (a spec previa só `pix`, `parcelas`, `valor_parcela`), e a saída traz `mensagem` (`_ENVIAR`). O código é a fonte.
- **(Superado pela spec 059) A estimativa depende de o gancho `preco_pedido` rodar.** Se a IA não enviar o `texto_pronto` da estimativa, o gancho o acrescenta, mas só quando falta o valor dela no texto (`_ja_traz_o_valor` compara o primeiro "R$" do texto pronto). Estimativa e preço no mesmo turno saem juntos, com uma pergunta só; frases da IA que citem o aparelho ou outro valor são descartadas (mesma regra do M20).
- **`respondeu` é regex e pode errar nos dois sentidos.** Um número solto como "128" ou "256" conta como capacidade (`_CAPACIDADE`), mesmo que fosse outro dado, e "não" no começo da fala conta como resposta a qualquer assunto (`_SEM_PREFERENCIA`). Do lado oposto, uma resposta por extenso ("mil e quinhentos") passa batido e a IA assume o padrão. O reconhecimento do assunto da pergunta também é por palavras (`_NA_PERGUNTA`): pergunta fora dos 9 assuntos ("posso ajudar em mais algo?") nunca conta como repetida.
- **`perguntas_anteriores` só olha a última resposta.** Se a IA perguntou X, o cliente falou de outra coisa, a IA respondeu sem repetir X e depois perguntou X de novo, a segunda vez já não é "repetição". O gancho `repeticao.depois` só remove a frase quando o assunto está entre os ignorados **deste** turno; o evento `pergunta_repetida` marca o caso em que remover deixaria o texto vazio (o original sai).
- **Teto do eval em dois lugares (atualizado na spec 045).** O teto do CD é US$ 1,00 e vive em `evals/passo/__main__.py::TETO_PADRAO_US` e em `.github/workflows/cd.yml` (`--teto-us 1.00`, o comando e o texto do aviso). (O teto de US$ 0,70 do teste automático do perfil, `TETO_TESTE_US`, saiu com o teste na spec 045.)

- **Perguntas laterais são regex sobre o texto do cliente (M23).** "Tem desconto no débito?" vira `DEBITO` (não `DESCONTO`), mas uma frase de pagamento fora dos padrões ("faz metade e metade?") não vira `PAGAMENTO_MISTO` e cai no fluxo normal: o modelo ainda pode chamar `consultar_preco(forma='misto')` pelo prompt, mas sem a nota do código. Vocabulário novo exige teste em `test_intencoes.py`.
- **`outras_informacoes` depende do modelo ler o bloco do prompt (M23).** A nota do turno só manda consultar o texto quando a pergunta cai em `OUTRA` e há texto cadastrado; o código não confere se a resposta saiu mesmo dali. O texto é livre e pode conter preço: o prompt manda ignorar, o filtro de valores de saída é a última barreira.
- **A moeda é só informativa (M23).** O FAQ diz "a cotação é a do dia, na loja" e o prompt proíbe converter valores; nenhuma ferramenta calcula em dólar ou guarani (fora do escopo da spec 011).
- **Cor "não informada" pode ficar sem pergunta (M23).** Quando todas as unidades de uma capacidade não têm cor, a etapa `cores` sai vazia e a ficha fica sem cor; o fechamento depende de o vendedor confirmar a cor. O gancho de repetição trata a cor como "só entra no fechamento", então a IA não cobra.
- **`consultar_estoque` mudou de formato nas cores (M23; de novo no M34, ver a pegadinha do M34 abaixo).** `outras` (frase pronta) deixou de ser usada na etapa de cores e de capacidades; quem lê a saída (eval, gancho) deve olhar `outras_cores`/`outras_capacidades`. O roteiro fake continua passando, mas uma checagem nova que procure `outras` nessas etapas não acharia.
- **Spec x código (011).** A tech-spec previa a regra do débito no `passo-pagamento.tsx`; ela está em `passo-preco.tsx` (a regra vive em `regras_preco`), e o `openapi.json` está em `frontend/src/lib/api/` (não em `backend/`). A seção "Decisões da implementação" da própria spec registra as duas.
- **Quem roda o eval real é o CD (spec 012; o eval de passo desde o M45).** `.github/workflows/cd.yml` chama `python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo --saida $RUNNER_TEMP/eval` só quando algum arquivo de `CAMINHOS_CONVERSA` (`backend/scripts/mudancas.py`: `application/agente/`, `application/perfil_atendimento/`, `application/llm.py`, `adapters/outbound/llm/`, `domain/`, `evals/`, `pyproject.toml`, `uv.lock`) mudou, ou no botão com `roteiro = forcar` (o nome do input e o do segredo `ROTEIRO_ANTHROPIC_API_KEY` foram mantidos). Mexer nesses caminhos sem um caso de passo que cubra a mudança deixa o aviso do CD sem sentido; reprovou só avisa. O prompt `application/agente/templates/sistema_base.md` conta como código (é `.md` dentro de `backend/app/`).
- **A estimativa da troca não sai mais cedo (M27, spec 015).** Quem lê a tech-spec 010 ou o texto da seção M22 acima ainda vê "estimativa assim que modelo e capacidade". O código mudou: `registrar_usado` só devolve `texto_pronto` com `avaliacao_fechada` e uma vez; a divergência com a spec 010 é de propósito (decisão do dono de 2026-12-07, registrada em `context.md` §10).
- **`consultar_preco` devolve `preco_pix` já com a troca quando ela foi avaliada (M27).** O nome do campo não diz isso: o valor cheio está em `preco_pix_sem_troca`. Quem consumir a saída (eval, gancho, painel de depuração) precisa saber qual dos dois quer. `com_troca` só aparece com `tem_troca` verdadeiro **e** a avaliação fechada; a conta é `(preço − troca)` sem o desconto de negociação já liberado nem entrada informada.
- **`frase_repetida` corta por valor, não por redação (M27).** *(Spec 054: agora é nota de reescrita, não corte; o critério é o mesmo.)* Uma frase de outro assunto em que todos os valores já foram ditos (o preço do aparelho dito de novo) também sai, a menos que o cliente tenha pedido preço ou valor da troca nesta mensagem ou que o turno tenha consultado preço; frase com algum valor novo fica; a resposta que só tem frases repetidas volta inteira (`sem_frases` não devolve vazio). O evento `frase_repetida` guarda a **quantidade** de frases, não o texto.
- **A IA ainda pode repetir por conta própria na LLM real (M27).** O gancho corta o que o código reconhece (valor `R$ 1.234,56` e o aviso `pré-análise`/`pré-avaliação`/`aparelho em mãos`); uma redação nova passa. O caso 22 do roteiro mede isso no CD, com teto de US$ 0,70 por rodada.
- **O resumo do pedido é detectado por `confirmacao["rodada"] == self._rodada` ou por `pronta` (M27).** Se uma ferramenta nova montar texto pronto sem passar por esses dois pontos, ele será quebrado em partes. O limite de 300 caracteres é do texto bruto.
- **`enviar_foto` pedida depende da intenção `FOTO` na mensagem do turno (M27).** `_cliente_pediu_foto` roda `extrair_perguntas` sobre a fala; "foto" fora de contexto de pergunta (sem `?`, sem "manda/mostra/envia/tem...") não conta e a ferramenta recusa o SKU não escolhido. Foto de outra cor nunca é mandada: sem foto da cor, a IA diz que não tem.
- **A pergunta acrescentada é neutra e pode destoar do tom (M28).** As frases de `domain/pergunta_pendente.py` não têm pronome nem gíria (servem a "você" e a "o senhor"), mas não seguem o registro do cliente nem o perfil de atendimento da loja ("Qual cor prefere?" para quem fala em gíria). *Superado pela spec 052: o gancho que acrescentava saiu; a pergunta-modelo do objetivo ainda usa essas frases (e as de `perguntas.py` no tom da loja) e a IA as adapta.*
- **Convite sem "?" vira pergunta repetida (M28).** `tem_pergunta` só reconhece `?` seguido de espaço ou fim. Se a IA fecha com "Me conta a capacidade." (sem interrogação), o gancho acrescenta a pergunta mesmo assim e a mensagem fica com o pedido duas vezes. O evento `pergunta_acrescentada` no Raio-X serve para acompanhar a frequência. *Superado pela spec 052: sem o gancho, o convite sem "?" é uma resposta sem pergunta: `objetivo.falta` pede a reescrita.*
- **Despedida é heurística de regex (M28).** `e_despedida` só vale para a última fala do cliente: sem `?`, com marca de agradecimento ou despedida ("obrigado", "brigadão", "valeu", "falou", "tchau", "até mais", "só isso") e sem palavra de pedido ou pergunta ("qual", "quanto", "quero", "me passa", "mas"...). Na dúvida é despedida e nada é acrescentado (PRD 016: melhor não puxar do que insistir). "Boa noite" sozinho é cumprimento, não despedida. Palavra nova exige teste em `test_pergunta_pendente.py`.
- **O texto pode sair com algo depois da pergunta (M28).** Sem a correção `pergunta_no_fim`, uma resposta da IA como "Qual a saúde da bateria? Você vê em Ajustes." sai na ordem que o modelo escreveu; o prompt é quem pede pergunta antes da dica. Foi decisão do dono (2026-12-08), não um esquecimento. *Superado pela spec 052: a pergunta não é mais colada.*
- **Agendamento fora do gancho (M28).** `proxima_pendencia` percorre só `pendencias(ficha)` (qualificação); as perguntas do agendamento da retirada, depois da ficha completa, continuam por conta do prompt e das ferramentas. A pendência `PAGAMENTO_BANDEIRA` nunca é perguntada. *Superado pela spec 052: o `decidir` cobre também o agendamento, por candidatos das ferramentas (`HORARIO_RETIRADA`, `ENTREGA`).*
- **A conversa da IA mudou (M28).** `application/agente/` e `domain/` fazem parte de `CAMINHOS_CONVERSA` em `backend/scripts/mudancas.py`: o CD roda o roteiro real da Power (teto US$ 0,70) no deploy; reprovado só avisa. O roteiro fake continua grátis no CI.
- **Estilo agora depende só do prompt (M29).** Elogio, apresentação, lista e FAQ não têm mais rede de segurança no código: se a LLM esquecer, nada é colado. Quem mede é o roteiro real da Power (juiz) no CD, que só avisa; o Raio-X mostra `saida_corrigida` e `reescrita_pedida`. `frase_repetida` e `uma_pergunta` ainda cortam, mas não acrescentam.
- **O fallback da pergunta sai sem as opções (M29).** `pergunta_final` cola "Qual capacidade prefere?" sem a lista (antes a correção `escolha_sem_opcoes` a completava). Só ocorre se a reescrita também falhar; aceito na tech-spec 017. *Superado pela spec 052: não há mais fallback que cole a pergunta.*
- **A reescrita custa uma chamada a mais e o rascunho some da transcrição (M29).** O par rascunho/nota fica só em memória: se o processo cair no meio, a rodada refaz do zero. Com a LLM real o eval roda com reescrita ligada; com `FakeLLM` ela é desligada (`montar_ambiente(reescrita=None)`), então o roteiro fake **não** exercita o caminho da reescrita (quem cobre é `tests/unit/application/agente/test_processar_reescrita.py`).
- **`cores_da_fala` é regra simples (M29).** "Sem" seguido de cor recusa a cor; cor logo depois de um acessório da lista `_ACESSORIOS` ("sem capinha preta") é ignorada, mas acessório fora da lista ainda gera falso positivo; o cliente pedir a cor de novo desfaz. Só reconhece nomes e apelidos do `domain/catalogo` (`canonico_exato`, sem tolerar erro de digitação) e famílias da tabela `_FAMILIA`; cor sem família (Desert Titanium) nunca é recusada nem filtrada.
- **Cor em português só na saída (M29).** A ferramenta devolve `cor` e `rotulo` em português, mas `sku`, ficha e estoque continuam com o nome do cadastro (`chave_cor` reconhece os apelidos, então a IA pode devolver "rosa" na busca seguinte). Quem consumir `opcoes[].cor` fora do prompt (eval, painel) deve saber que não é mais o texto do ERP.
- **Docstrings defasados (M29).** `estado.py` ainda comenta `tom_resposta` como governando elogio e apresentação. Código fora do escopo do doc-sync: ajustar numa próxima mudança.
- **`tempo_fila_ms` depende do relógio de parede e da janela (spec 022).** `ProcessarConversa(janela_s=...)` vem de `criar_processador` (`settings.fila_janela_s`); evals, simulador e testes que não passam `janela_s` não gravam a chave (de propósito). A janela das `Settings` é 6 s, mas `ProcessarQuandoQuieto` e `AgendadorEmMemoria` mantêm 10 s como padrão do construtor.
- **O preço trava em capacidade e data, sem exceção (M34, spec 023; superado em parte pela spec 059: o 2º pedido do mesmo aparelho libera o valor).** Decisão do dono (2026-12-10): não há mais liberação no 2º pedido nem faixa "a partir de". Cliente com pressa que só quer o valor ouve a pergunta da data quantas vezes pedir; a mitigação é a pergunta curta e o "ainda não sei" valer como resposta. `liberar_preco_aparelho` e `PEDIDOS_PARA_LIBERAR` foram removidos; `pedidos_de_preco` e `capacidade_ignorada` ficaram só como registro (nada os lê para decidir). O roteiro real da Power mede o efeito no CD.
- **"Ainda não sei" a data só vale em `consultar_preco` (M34).** O enum de `sem_preferencia` de `registrar_interesse` não inclui `data_compra` (o código a detecta na fala em `preco.py::_data_respondida`, com `sem_preferencia_em`). Se a IA acabou de perguntar a data (`perguntas_anteriores` tem `data`), "não sei" solto vale; senão a fala precisa citar a data ("não sei a data"). "Não sei" em resposta a outra pergunta não libera o preço.
- **O que o cliente já ouviu não é desfeito se a resposta for descartada (M34).** No descarte (cliente escreveu durante a geração) o código restaura `oferta_cor_barata_feita`, mas **não** `vezes_cor_pedida` nem `preco_mostrado`: uma resposta descartada que pedia a cor ainda conta como "pedida", e a insistência pode vir cedo.
- **A cor mais barata só é oferecida depois de um `preco` (M34).** O gancho lê `estado.preco_mostrado`, gravado só quando o preço exato sai; `pedir_cor` e `bloqueado` não gravam. Cliente que acha caro antes de o preço sair não recebe a oferta (cai nos degraus normais). Cliente que já viu a cor mais barata (ela é a referência) também cai nos degraus, porque `cor_mais_barata` devolve `None`.
- **`mostra_desinteresse` é heurística de regex (M34).** Janela de negação de 3 palavras na mesma frase; "vou pensar" e "tem desconto?" também disparam a oferta (de propósito, o mesmo gancho serve a desconto e a desinteresse). Falso positivo oferece a cor barata sem o cliente ter reclamado; falso negativo cai direto nos degraus. Vocabulário novo exige teste em `tests/unit/domain/test_desinteresse.py`.
- **Acoplamento ferramenta e gancho (M34).** `ferramentas/negociacao.py` importa `turno/cor_mais_barata.py` (`oferta_da_cor_barata`, `com_oferta_feita`) e este importa a função privada `ferramentas/preco.py::_a_vista`: ferramenta e gancho dependem um do outro dentro de `application/agente/`. Forma um ciclo de módulos (`ferramentas` → `turno` → `ferramentas.preco`) que hoje funciona pela ordem dos imports e é frágil a reordenações; mover `_a_vista` (e a oferta) para `ferramentas/_comum.py` desfaria o ciclo.
- **`consultar_estoque` perdeu campos de cor e a spec 023 ainda os cita (M34).** `outras_cores` e `lista_completa` sumiram; `todas_as_cores` continua no esquema "sem efeito" (compatibilidade e snapshot). A tech-spec cita `tests/unit/agente/test_consultar_preco.py` e `test_consultar_estoque.py`: no código os testes são `tests/unit/agente/ferramentas/test_consultar_preco.py`, `test_consultar_preco_trava.py` e `test_estoque_cores.py`.
- **Cor sem cadastro não conta como cor diferente (M34).** `decidir_preco` ignora item sem cor (ou "não informada") ao comparar preços por cor: um modelo com uma cor cadastrada e outra sem cadastro sai com o preço direto, sem `pedir_cor`.
- **A conversa da IA mudou de novo (M34).** `application/agente/` e `domain/` estão em `CAMINHOS_CONVERSA`: o CD roda o roteiro real da Power (teto US$ 0,70) no deploy, e os 4 cenários ajustados (`formal`, `giria_troca`, `palavrao_preco`, `parcelamento`) só foram exercitados no roteiro fake. Reprovação só avisa.
- **O gancho `ameaca` só age com `preco_mostrado` (M35).** Sem preço mostrado (ameaça antes de qualquer valor) ele não age, e o `pergunta_final` só se cala pela fala. Cliente que ameaça com a ficha no ar recebe a ficha refeita da ferramenta, nunca o texto do código (`processar` não roda com `estado.confirmacao`). *Superado pela spec 052: o candidato `NENHUM`/`AMEACA` vem do gancho, então a regra é a mesma (sem `preco_mostrado`, o objetivo segue o decisor normal).*
- **`comparar_concorrente` depende da IA chamá-la (M35).** Não há gancho para "citou o preço da outra loja": `cita_concorrente` (domínio) não é usada em produção. Se a IA não chamar, o cliente fica sem resposta de código. A comparação é sempre com o Pix à vista; a `forma` citada ("no cartão") só vai no retorno. **Superado em parte pela spec 028:** o gancho `desconto_pedido` agora exige a chamada quando a fala traz valor e `cita_concorrente` ou `faz_contraproposta` (e pergunta o valor quando não há).
- **Acoplamento ferramenta, gancho e ferramenta (M35).** `concorrente.py` importa funções públicas e privadas de `negociacao.py` (`_politica`, `_ficha_com_desconto`), `negociacao.py` importa `preco._config_preco`, `ameaca.py` importa `negociacao.contraproposta`, `validacao_saida.py` importa `_FIM_DE_FRASE` e `_apagar_frases` privados de `texto_resposta.py`. Renomear esses nomes quebra módulos de camadas diferentes.
- **O teto em % usa o preço de tabela, não o preço com troca (M35).** Antes da ficha vale o `preco_mostrado`, e se o estoque falhar na ficha cai para ele. A troca limitada ao preço de venda usa o `preco_pix` mínimo do modelo e capacidade, inclusive de outra condição (seminovo barato limita a troca de um aparelho novo).
- **A qualidade da IA ainda lê só o teto em reais (M35).** `desconto_acima_do_teto` pode marcar como violação um desconto legítimo de loja que usa `desconto_teto_pct` maior que o teto em reais; ver [qualidade-ia.md](qualidade-ia.md).
- **`negou_estoque` só corrige iPhone e só frase de modelo inteiro (M35).** "Não temos o 15 Pro Max de 512GB" passa; marca sem regex também. A frase é apagada por inteiro (inclusive o resto dela), e com o texto vazio entra a frase neutra.
- **A conversa da IA mudou de novo (M35).** `application/agente/` e `domain/` estão em `CAMINHOS_CONVERSA`: o CD roda o roteiro real da Power (teto US$ 0,70). Os casos novos (concorrente, ameaça, troca limitada) têm teste de unidade, mas nenhum caso foi acrescentado ao roteiro (`backend/evals/` não mudou neste milestone); no CD, sem `ROTEIRO_ANTHROPIC_API_KEY` o roteiro não roda (aconteceu no M34). *(Desde o M45 o CD roda o eval de passo, teto US$ 1,00; o roteiro da Power não existe mais.)*
- **A pendência de preço não tem prazo e depende da ferramenta (spec 026).** Ela só liga quando a IA chama `consultar_preco` e a ferramenta bloqueia: se a IA pergunta a data sem chamar a ferramenta, nada fica pendente. `preco_pendente` só é apagada quando o valor sai (`preco`) ou a ficha sai. Cliente que desiste do preço e muda de assunto continua recebendo a nota "ainda não recebeu" a cada turno, e com a ferramenta sempre `bloqueado` (ele nunca dá a data) a IA volta a pedir a data. Não há limite de turnos nem apagamento por mudança de aparelho.
- **O elogio gravado pelo `confirmar_item` não cobre a confirmação automática (spec 026).** Quando `consultar_estoque` confirma sozinho o único item compatível (`len(itens) == 1` ou novos iguais), ele grava `sku_estoque_confirmado` mas **não** `elogiado`: o aviso "não elogie de novo" só aparece depois de um `confirmar_item` explícito, e o prompt (não o código) segura a repetição nesse caminho.
- **O elogio é do prompt, só o aviso é do código (spec 026).** Nada impede a IA de elogiar antes de confirmar ou de elogiar de novo; o código só lembra, no turno seguinte, que já elogiou. Colado o `texto_pronto` do preço como último recurso, o elogio da IA pode ficar antes do valor. A chave `modelo|capacidade` ignora cor e condição (novo e seminovo do mesmo modelo contam como o mesmo aparelho).
- **`elogiado` não é restaurado no descarte, `preco_pendente` continua (spec 026).** Resposta descartada depois de um `confirmar_item` mantém `elogiado` gravado mesmo que o cliente nunca tenha lido o elogio, e o turno seguinte manda a IA não elogiar. Para o preço o código escolheu o oposto (restaura), porque perder o pedido é pior do que repetir a nota.
- **A conversa da IA mudou de novo (spec 026).** `application/agente/` está em `CAMINHOS_CONVERSA`: o CD roda o roteiro real da Power (teto US$ 0,70). Nenhum caso novo entrou no roteiro; o caso de 2026-12-11 só tem teste de unidade com a resposta real da IA como entrada.
- **O nome do perfil é a nota do turno, não a mensagem de estado (spec 028).** A tech-spec dizia `prompt.py`/mensagem de estado, mas `prompt.py` não mudou: o nome e a pergunta saem como notas de `turno/registro.py::_notas`, a cada turno (o nome) ou uma vez (a pergunta). Um perfil que passa na heurística mas não é nome (apelido, marca) vira o nome que a IA usa na conversa inteira, até o cliente corrigir. Como `estado.nome_cliente` também alimenta o painel (`CasosPainel`) e a anonimização da qualidade (`qualidade_fonte.py`), o nome do perfil agora aparece nesses dois lugares.
- **O nome do perfil chega depois da mensagem (spec 028).** O WhatsApp grava `leads.nome` logo depois de registrar a mensagem do cliente; o turno só roda depois da janela do buffer (`FILA_JANELA_S`, 6 s), então normalmente o nome já está lá, mas uma rodada que comece antes dele gravar pergunta o nome (e consome o `nome_perguntado`).
- **A opção "mostrar o valor do usado" só vale nas respostas do código (spec 028).** Quem esconde o valor são os `texto_pronto`, a ficha, a mensagem final e as instruções ao modelo; a IA ainda recebe o dado de outros caminhos (o `maximo_sem_avarias` de uma avaliação incompleta e `troca.valor` na proposta). Se ela o disser por conta própria, o código não apaga (não há verificador de saída para isso). Mudar a caixa no painel vale na próxima mensagem, mas um acordo já gravado mantém o que a ficha mostrou.
- **`pergunta_valor_troca` é regex mais a pergunta lateral (spec 028).** Só a fala do turno libera o valor: "quanto vale o meu iPhone?" libera, mas a pergunta feita num turno anterior não vale no turno seguinte. Frase fora dos padrões ("e o meu, rende quanto?") mantém o valor escondido.
- **A mensagem de estado não sabe da ficha desatualizada (spec 028).** `prompt.py::_lembrete_acordo` ainda diz "ficha mostrada: aguarde o sim"; quem barra o "sim" a um valor novo é a ferramenta `confirmar_pedido` (erro com a instrução), não o prompt. Se a IA ignorar o erro e não chamar `calcular_proposta`, o cliente fica sem a ficha final. O mesmo vale para o aceite de contraproposta (`comparar_concorrente`). *Superado pela spec 077: o degrau novo derruba a `confirmacao` e grava a `oferta`, e o lembrete passa a ser o da oferta no ar.*
- **`desconto_pedido` depende de regex e de `preco_mostrado` (spec 028).** Sem preço mostrado, "tem desconto?" não dispara o gancho (a ferramenta não tem o que comparar e o desconto fica anotado em `desconto_pedido_antes`). Fala como "dá pra fazer um precinho?" não é reconhecida. O gancho olha a **última** fala do turno que pede algo: duas mensagens seguidas (pedido de desconto e depois um valor) vão para `comparar_concorrente`.
- **`comparar_concorrente` por contraproposta lê a fala quando a IA não informa a origem (spec 028).** Citar outra loja e propor valor na mesma frase conta como concorrente (`cita_concorrente` vence). O texto da contraproposta usa o valor do cliente como "deles", então um valor absurdo cai em `valor_suspeito` (menos da metade do nosso) e vai ao vendedor.
- **A loja do eval e do roteiro liga a opção (spec 028).** O caminho padrão (opção desmarcada) não é exercitado pelo eval nem pelo roteiro da Power; só os testes de unidade o cobrem. O CD roda o roteiro real quando `application/agente/` ou `domain/` mudam (como nesta spec), e reprovação só avisa. *(Desde o M45 vale para os casos de passo; o CD roda o eval de passo.)*
- **A conversa da IA mudou de novo (spec 028).** `application/agente/` e `domain/` estão em `CAMINHOS_CONVERSA`: o CD roda o roteiro real da Power (teto US$ 0,70); nenhum caso novo entrou no roteiro (só as falas da escada de desconto foram reescritas).
- **Toda exceção inesperada de ferramenta passa ao vendedor, até a que não repete (spec 029).** `enviar_foto`, `registrar_interesse`, `calcular_proposta` e as demais fora de `CONSULTAS_SEM_EFEITO` falham para o vendedor na **1ª** exceção (o conjunto só decide a nova tentativa, não a transferência); antes a IA dizia que ia confirmar e seguia a conversa. Um bug de código numa ferramenta qualquer vira handoff real. Erro de regra (`ErroFerramenta`) continua sem transferir. O `try/except` de `_Turno._executar` ficou como rede de segurança e não é mais o caminho normal.
- **O gancho `falha_consulta` descarta o texto da IA (spec 029).** Quando a transferência acontece, o texto inteiro é trocado pela frase do vendedor, mesmo que a IA tenha respondido outra parte útil da fala do cliente na mesma mensagem. O texto do handoff para o vendedor é neutro ("concluir uma consulta"), porque o motivo vale para a falha de qualquer ferramenta.
- **A promessa é regex e só de primeira pessoa (spec 029).** `tem_promessa` pega "já te confirmo", "vou verificar e te retorno", "te aviso em instantes"; fora dos padrões ("assim que eu souber te falo", "o vendedor já te confirma", "já te falo: sai por R$ 4.000") passa; de propósito, para a frase com preço/endereço não sumir (SCRUM-153). Frase apagada deixa a mensagem sem aquela parte; a `FRASE_FALHA` só entra se não sobrar nada. A tech-spec cita o teste em `tests/unit/application/agente/turno/test_falha_consulta.py` e o estado em `tests/unit/application/agente/test_prompt.py`: no código são `tests/unit/agente/turno/test_falha_consulta.py` e `tests/unit/agente/test_prompt.py`.
- **A saudação lê todas as entradas do cliente a cada turno (spec 029).** `_hora_do_turno` chama `entradas_novas(conversa_id, None)` (histórico inteiro) só para achar a última mensagem anterior; conversa longa paga essa leitura em toda rodada. Se a resposta do turno for descartada (cliente escreveu de novo), a saudação é recalculada na próxima rodada e pode se repetir. As mensagens de estado antigas ficam na transcrição com a hora velha: só a última vale.
- **A garantia na saída troca frase, não confere o dado do cliente (spec 029).** `garantia_divergente` depende de a palavra "garantia" estar a até 6 palavras do prazo e de o prazo caber em `<número> <unidade>`; "garantia vitalícia" ou prazo por extenso fora da lista passam. A frase divergente vira a garantia cadastrada **mesmo que a pergunta do cliente fosse outra** (p. ex. sobre o seminovo, quando a frase cadastrada traz os dois tipos).
- **O desconto já dado agora entra em todo preço novo, mas a ficha continua sendo a fonte do fechamento (spec 029).** `consultar_preco` aplica `estado.desconto.liberado` limitado ao teto do aparelho (`negociado_no_teto`); se o cliente mudar de aparelho, o desconto cortado no teto pode ser menor que o que ele ouviu antes. O degrau sem ficha mostra a parcela mesmo sem troca (`valor.frase()` usa `valores()`), enquanto `comparar_concorrente` sem troca segue só com o à vista.
- **A troca limitada pelo preço desejado depende de o aparelho já ser conhecido (spec 029).** Sem item confirmado ou com o estoque fora só valem os outros tetos; a estimativa dita antes do aparelho pode ser maior que a da ficha final (a ficha é recalculada com o `item.preco_pix`).
- **`marca_desejada` ambígua depende da ordem em que a IA chama as ferramentas (spec 029).** Só `recomendar_aparelho` trata `MarcaAmbigua`; `consultar_estoque` e `consultar_preco` não leem a marca da fala. E "uso iPhone, quero um Samsung" só funciona porque o regex reconhece "uso"/"tenho"/"meu"/"troca de um": "o iPhone que eu uso" (marca antes do verbo) volta a ser lida como pedido.
- **`tests/` e o roteiro da Power (spec 029).** `backend/evals/` não mudou neste milestone: o roteiro fake (22 casos) e o catálogo de eval não ganharam caso para a pergunta da cor, a hora, a garantia nem a falha de consulta (a tech-spec previa ajustar o roteiro fake para a pergunta final trocada). `application/agente/` e `domain/` estão em `CAMINHOS_CONVERSA`: o CD roda o roteiro real (teto US$ 0,70) e reprovação só avisa. *(Histórico: o roteiro fake de 22 casos foi aposentado no M45.)*
- **A nova tentativa refaz o turno inteiro (spec 031).** Na falha ou estouro o cursor volta e o turno seguinte vê a mensagem como nova: o LLM é chamado de novo (custo dobrado nessa mensagem) e a resposta do turno interrompido não sai. Só não se rebobina se já houve saída depois da última entrada do cliente.
- **Uma regra da equipe vale na hora e sem teste (spec 033).** O bloco entra no prompt da loja sem passar pelo roteiro da Power nem pelo teste do perfil de atendimento (decisão do dono); o aviso do bloco pede que a regra não mude preço, desconto, estoque nem disponibilidade, mas isso é só texto para o LLM, não uma trava de código. Se a leitura falha, o turno segue sem as regras (só o log avisa). Até 30 regras de 300 caracteres (cerca de 9 KB) entram no bloco da loja a cada turno, fora do prefixo cacheado.
- **A desculpa da retomada não é garantida pelo código (spec 034).** O código só acrescenta a instrução; se o LLM a ignorar, a resposta sai sem desculpa. O caso não está no roteiro da Power (`backend/evals/` não mudou) e a instrução, gravada na transcrição, continua visível nos turnos seguintes da conversa. Os testes usam `FakeLLM`. *(Hoje o eval de passo é onde um caso dessa retomada entraria; ainda não há.)*
- **O eval de passo mede o ponto, não o caminho (M45, spec 035).** O histórico do caso foi gerado pelo prompt de quando ele foi gravado; depois de uma mudança grande de prompt, a IA talvez nunca chegasse àquele ponto. A pergunta do caso ("dado este ponto, o próximo passo está certo?") continua válida, e a fumaça de 5 conversas cobre o caminho de ponta a ponta; só um desses 5 cenários roda no modo falso.
- **Crítico só com juiz é ruído (M45).** Os críticos devem ser, sempre que possível, checagens de código. O juiz só roda no modo real, depois do controle negativo, e se ele estiver indisponível o caso vale só pelo código; no modo falso (CI) as rubricas **nunca** são avaliadas. O `FakeLLM` dos casos garante que o harness funciona, não que a IA esteja boa.
- **O CLI sempre grava um `linha_de_base.json` em `--saida`, até no modo falso (M45).** Ele reflete a rodada (taxas de 100% no falso). A base que o CLI **lê** por padrão é `backend/evals/passo/linha_de_base.json`, que ainda não existe (a M46 prevê commitá-la depois de um eval real aprovado). Copiar o arquivo do modo falso para lá apagaria toda a sensibilidade da comparação.
- **Os nomes do CD ainda dizem "roteiro" (M45).** O input `roteiro` do `cd.yml`, o step `id: roteiro`, as variáveis `ROTEIRO_CODIGO`/`ROTEIRO_MOTIVO`, o segredo `ROTEIRO_ANTHROPIC_API_KEY` e os nomes de `ModoRoteiro`/`DecisaoCD.roteiro` em `scripts/mudancas.py` foram mantidos de propósito (renomear quebraria o botão e o segredo já cadastrado); quem lê o workflow precisa saber que agora tudo isso é o eval de passo. A variável de ambiente dos modelos mudou para `EVAL_MODELO_CLIENTE`/`EVAL_MODELO_JUIZ`, com as antigas `ROTEIRO_MODELO_*` ainda aceitas.
- **Caso antigo sem caso de passo (M45).** `reset_whatsapp` (executor próprio) e os controles negativos do eval geral não viraram caso; os quatro cenários de conversa aberta foram para a fumaça, que só roda inteira no modo real. No CI (falso) esses quatro não são exercitados.
- **A reescrita por duas perguntas custa uma chamada a mais de LLM (spec 037).** Só roda quando o texto da IA tem duas perguntas ou mais e uma vez por turno (o mesmo laço da spec 017); mensagem pronta de ferramenta nunca é reescrita. O evento `reescrita_pedida` mostra a frequência no Raio-X. Se a reescrita também vem com duas, o corte `texto_resposta.uma_pergunta` ainda vale.
- **`_limpar` passou a devolver três valores (spec 037).** Quem chamar `_limpar` de fora de `processar_conversa.py` (`(texto, correcoes, sem_corte)`) precisa ler a 3-upla; o texto antes do corte só existe para os verificadores e para o rascunho devolvido à IA.
- **(Superado pela spec 066) A "opção mais cara" é o maior `preco_pix`, não a maior capacidade (spec 037).** Em geral coincide (256GB e novo), mas um seminovo mais caro que o novo, ou uma capacidade menor mais cara, vence; o empate fica com o primeiro do estoque. A IA e o prompt só repetem a meia frase (`assumida`): se ela omitir o aviso, o cliente não sabe qual opção foi assumida.
- **Regra da spec 023 revertida em parte (spec 037).** Saíram os dois preços com a condição não dita e a troca deixou de vir antes da data; a data continua sendo a única etapa que trava o preço, agora **depois** de capacidade, condição e cor. Cliente que só quer o valor sem dar a condição ouve "novo ou seminovo?" quantas vezes pedir, a menos que diga "tanto faz" ou ignore a pergunta (aí sai a mais cara).
- **`CampoPreferencia.CONDICAO` e `AssuntoPergunta.CONDICAO` novos (spec 037).** A condição ignorada só vira "sem preferência" se o campo ainda não está na ficha; um estado antigo sem `condicao` lê normalmente (é um valor novo de um enum já guardado como string, sem migration). A detecção da condição ignorada é por regex (`\bseminov\w*|\bnov[oa]s? ou\b|\bou (o |a )?nov[oa]\b`) na pergunta anterior da IA: formulações fora disso não contam.
- **Nomes de teste da tabela de aceite da tech-spec 037 não batem todos com o código (spec 037).** Por exemplo `test_consultar_preco.py::test_pergunta_final_e_a_troca`, `::test_cor_em_portugues_no_preco` e `test_conversa_2026_12_14.py::test_primeira_resposta` não existem com esses nomes; a cobertura do preço está em `test_consultar_preco_trava.py` e a da regressão no `test_conversa_2026_12_14.py` (ver a tabela de testes acima, que lista o que existe).
- **A estimativa de custo do eval real subiu com os 3 casos novos (spec 037).** 48 casos em vez de 45 (cerca de 7% a mais no eval real do CD; a spec 050 acrescentou o 49º e a spec 052, o 50º e o 51º; o teste automático do perfil, que também pagava por eles, saiu na spec 045); o teto de US$ 1,00 do CD não mudou. A tech-spec manda registrar a estimativa (`--modo real` sem `--confirmo-custo`) no PR; este documento não traz o valor medido.
- **O ritmo consultivo faz a pergunta do uso na primeira consulta (spec 050).** No `consultar_estoque` a etapa `uso` entra na primeira consulta do modelo, mesmo com capacidade, condição ou cor ditas (o `sku_estoque_confirmado` é limpo e volta na consulta seguinte). Se o cliente nunca responde, a ficha fica sem `uso` e a pergunta não volta (`uso_perguntado`).
- **A pergunta de capacidade sem perfil continua sendo só instrução (spec 050).** Só com a fonte `LOJA` a etapa de capacidades traz `pergunta_pronta`; sem perfil a IA ainda escreve a pergunta com as próprias palavras (a opção foi não mexer nos casos do eval, que rodam sem perfil).
- **Ver a bateria sem escolher o seminovo deixa a condição em aberto (spec 050).** `ver_bateria` + `condicao` filtra a consulta mas não grava; se a fala não for reconhecida como escolha, a IA repete a pergunta da condição. É o custo aceito pela heurística `escolheu_condicao` (ver [dominio.md](dominio.md), seção 39).
- **A IA pode não cumprir o objetivo e a resposta sai assim mesmo (spec 052).** Sem colagem nem corte, se a reescrita não resolve, o texto vai como a IA escreveu e só o evento `objetivo_nao_cumprido` (`sem_pergunta`, `duas_perguntas` ou `pergunta_proibida`) avisa. É a troca aceita no PRD: acompanhe a taxa no Raio-X antes de culpar o decisor; se for alta, melhore o objetivo e o prompt, não volte a colar.
- **O verificador confere a quantidade de perguntas, não o assunto (spec 052).** A IA pode trocar a pergunta-modelo por outra e passar. O assunto certo só é medido pelo eval (rubrica dos casos `real_2026_12_17_*`) e pelo prompt.
- **`objetivo_do_turno` não está na tabela `eventos` (spec 052).** Só aparece no rastro da rodada (`ResumoRodada.eventos`, Raio-X do simulador); para saber depois qual era o objetivo de uma conversa em produção só há `objetivo_nao_cumprido`, que é gravado nos casos de falha.
- **`registrar_compra` ainda calcula e joga fora a `proxima_pergunta` (spec 052).** `_comum._situacao` e `_com_formas_na_pergunta` ficaram: o primeiro só serve a `registrar_compra`, que faz `conteudo.pop("proxima_pergunta")`, e o segundo nunca encontra a chave. O turno ainda filtra a chave do retorno de qualquer ferramenta como rede. Dívida: apagar `_situacao` (trocar por `faltas_da_ficha`) e `_com_formas_na_pergunta`.
- **Ficha e fechamento são as únicas mensagens que ainda saem com pergunta pronta no texto (spec 052).** O `calcular_proposta` e o `fechar_acordo` seguem literais (`mensagem_ao_cliente`), e o candidato `NENHUM` com `DOCUMENTO` proíbe pergunta onde eles saem. Qualquer ferramenta nova que ponha pergunta no `texto_pronto` quebra `test_sem_ordem_de_forma.py`.
- **`registro` não pede mais o nome, mas o objetivo `NOME` só pega na primeira resposta ou num turno livre (spec 052).** Com candidato de ferramenta no mesmo turno (e depois da primeira resposta) o nome espera; se a conversa seguir sempre com candidato de ferramenta, o nome pode demorar a ser perguntado. Nome vindo do perfil do WhatsApp (`primeiro_nome_do_perfil`) conta como conhecido e nunca vira objetivo.
- **Mensagem pronta de ferramenta fica fora da conferência do objetivo (spec 052).** a reescrita (que só roda sem `_mensagem_pronta`) e o `_fechar_objetivo` ignoram o texto que traz o `mensagem_ao_cliente` de uma ferramenta (`e_mensagem_pronta`: a ficha e o fechamento), então nenhum `objetivo_nao_cumprido` sai para ela.
- **Conferência que não resolve só deixa rastro (spec 054).** Troca presumida, pergunta ou valor repetido e frase de retorno ausente não têm mais rede de segurança no código: a reescrita é uma só por rodada (dividida com os demais verificadores) e, se falhar, a resposta sai assim e só `conferencia_nao_cumprida` conta. Nenhuma tela do painel lê o evento: para medir a taxa só há a consulta na tabela `eventos`.
- **A conferência roda duas vezes por turno com falta (spec 054).** `_pedir_reescrita` e `_entregar` chamam `_conferir`; os verificadores são puros, mas o custo de regex se repete e a segunda chamada vê o texto já reescrito. Um verificador com efeito colateral quebraria isso.
- **`retorno.falta` aceita menção solta (spec 054).** Basta uma das palavras de `_MENCAO` ("sigo", "continuo", "por aqui"...) ou o horário da frase: uma resposta que diz "sigo" por outro motivo conta como cumprida.
- **O handoff da ameaça já não tem contraproposta (spec 054).** Sem desconto na rodada, o cliente que ameaçou ir embora vai direto ao vendedor com o aviso fixo (motivo `negociacao`), mesmo que ainda houvesse degrau a oferecer. Quem decide ainda é a IA: só depois da reescrita sem `liberar_desconto` o código age.
- **Código morto depois da 054.** `domain/repeticao.sem_frases` não tem mais chamador em produção (só testes); `domain/abertura.separar_abertura` foi removida na spec 056.

- **A observação do horário não entra na mensagem de fechamento (spec 053).** O snapshot do acordo guarda só `formatar_horarios(perfil.horarios)` (`acordo.py`); a `horario_observacao` ("Feriados: fechado") aparece no bloco da loja e no FAQ, mas não na linha `🕘` que o cliente recebe ao fechar. Para incluí-la, o snapshot precisaria de um campo novo.
- **`formatar_horarios` e `horarios_legiveis` ainda passam por um texto intermediário (spec 053).** O snapshot do acordo grava o horário como `seg: 09:00-18:00; ...` (`formatar_horarios`) e a mensagem o relê (`horarios_legiveis`) para remontar o mapa; a ida e a volta é frágil se uma chave ou um valor do texto livre tiver `;` (ou a chave tiver `:`), porque o `split` os separa errado.
- **Texto ainda não convertido sai do jeito que a loja escreveu (spec 053).** Com horário livre ("Segunda a sexta: 9h às 18h"), o prompt, o FAQ e a mensagem de fechamento mostram `chave: valor`; `horarios_legiveis` o devolve com a primeira letra maiúscula (`Sab: 9 às 13`). A correção é a loja refazer a grade em Ajustes (o painel mostra o texto antigo como referência).
- **A abertura depende de "a conversa já teve saída" (spec 056, revisão local, EQ-441).** O critério é qualquer mensagem `direcao="saida"` na conversa (IA ou vendedor), além de `ultima_resposta_ia` e do retorno da IA. A mensagem do vigia (`MENSAGEM_VIGIA`) também é saída da IA: se ela sair antes da primeira resposta real, a conversa não recebe a abertura.
- **A abertura não pergunta de novo o nome do perfil (spec 056).** Com o nome vindo do perfil do WhatsApp, a abertura diz "Boa tarde, Hugo!" sem confirmar; se o perfil tem um apelido ou nome de empresa, é isso que sai (o `registro` só tira o primeiro nome).
- **`valores_ditos` só cresce e só lê texto (spec 056).** Um valor de ferramenta que viesse como número (não como texto) não entra na comparação da dispensa `_consultou_preco_com_valor_novo`; hoje as ferramentas devolvem o dinheiro como texto ("R$ 5.984,05" ou "5984.05"). A conferência mais rígida pode pedir mais reescritas pagas: o evento `conferencia_nao_cumprida` mostra o volume.
- **A abertura sai antes da resposta do LLM mesmo que o LLM falhe ou seja descartado (spec 056).** Falha do LLM depois da abertura leva ao fluxo normal de falha (handoff com `falha_llm`); a abertura já está enviada e registrada como `ultima_resposta_ia`.
- **Sem a colagem, o valor pode não chegar ao cliente naquele turno (spec 059).** Se a IA esquece o valor (ou a estimativa da troca) mesmo depois da reescrita, a resposta sai sem ele: o `preco_pendente` fica ligado para o turno seguinte cobrar, o `conferencia_nao_cumprida` grava `preco_pedido` e a checagem `valor_liberado_nao_dito` mostra a taxa na Qualidade da IA. Decisão do dono: preferir a voz natural à rede de segurança.
- **`estimativa_troca_dita` liga mesmo que a IA não diga a estimativa (spec 059).** O `processar` marca a estimativa fechada do turno como dita sem olhar o texto; se a IA a omitiu, ela não volta sozinha nos turnos seguintes. A falta fica só no `conferencia_nao_cumprida`.
- **O `a_partir_de` não dá o valor final e não zera a contagem (spec 059).** Depois dele o próximo pedido do mesmo aparelho continua liberando; se o produto já estiver definido, sai o exato. Com a cor em "tanto faz" ou depois da insistência da cor, o 2º pedido sai pelo fluxo antigo (a opção mais cara), não por `a_partir_de`.
- **A contagem do 2º pedido é por mensagem do cliente, não por chamada da ferramenta (spec 059).** `pedidos_preco.processar` soma 1 por **texto** do turno que `pede_preco` (a nota diz "de novo" só quando o contador chega a 2). Duas perguntas de preço na **mesma mensagem** contam uma vez (como o PRD pede), mas duas mensagens separadas da mesma rajada ("quanto tá?" e "qual o valor?") contam duas e já liberam o valor no mesmo turno.
- **A opção única depende de a IA passar só o que o cliente disse (spec 059).** `_disse_tudo` lê a **entrada** da ferramenta: se a LLM preencher a cor ou a capacidade que o cliente não disse, a confirmação direta passa. A descrição de `consultar_estoque` manda "passar só o que o cliente disse" e o caso `real_2026_12_17_opcao_unica_t2` mede isso no eval real.
- **O aceite da opção única depende de a IA chamar `confirmar_item` (spec 059).** Se o cliente diz "serve" e a IA só continua a conversa sem chamar a ferramenta, `sku_estoque_confirmado` fica vazio e a ficha continua com a pendência de confirmar o item; o candidato `ACEITA_OPCAO_UNICA` só cai quando o sku é gravado ou o modelo muda.
- **O "mais novo" depende do catálogo de lançamentos (spec 060).** `mais_novos` ordena por `catalogo.ano_lancamento`; modelo sem ano conhecido vai para o fim e, entre eles, decide o maior preço e depois o nome. Modelo novo de uma linha que o catálogo não conhece pode ficar de fora dos 3 mostrados até alguém acrescentá-lo.
- **`so_marca` só reconhece o que `inferir_marca` reconhece (spec 060).** Marca fora de `catalogo.inferir_marca` ("Nokia", "Infinix") não vira o pedido de orçamento: cai em "fora do estoque" (`consultar_estoque` diz que não tem e oferece o equivalente). E o texto só com a marca mais uma palavra solta que não seja genérica ("iPhone 15", "Galaxy S") deixa de ser `so_marca`: entra pelo casamento normal do nome (começo do nome), que continua podendo dar ambíguo com 3 modelos. Desde a spec 062 a palavra de condição ("iPhone novo", "iphone usado") **não** conta como palavra solta.
- **A mensagem do resultado da marca pede a ferramenta, não a lista (spec 060).** A IA precisa chamar `recomendar_aparelho` depois do erro; se ela perguntar "qual modelo?" por conta própria, a lista não vaza, mas a pergunta do orçamento pode não sair no turno. O caso `real_2026_12_18_lista_de_modelos_t3` mede isso no eval real.
- **Só a marca e modelo ambíguo não são erro, mas o nome da ferramenta continua o mesmo (spec 062).** `PedidoSemModelo` não herda de `ErroFerramenta`: quem captura `ErroFerramenta` à mão (testes, eval, qualidade da IA) não o vê, e o resultado vem com `erro=False`. Procurar esses casos nos registros é por `status` (`so_a_marca`, `modelo_ambiguo`), não por `erro`.
- **Dívida: a descrição de `registrar_interesse` ainda diz "devolve erro com as opções" (spec 062).** Trocar o texto mexe no snapshot das definições e no prefixo do prompt (cache); ficou para outra tarefa.
- **A condição citada só preenche a ficha vazia (spec 062).** `_sem_modelo` grava `interesse.condicao` só se a ficha ainda não tem condição; "iPhone seminovo" depois de "iPhone novo" não troca a condição. `recomendar_aparelho` usa `condicao` da entrada e, sem ela, a da ficha.
- **"Vitrine" não é condição e "novo ou seminovo" dá `None` (spec 062).** O estoque só tem novo e seminovo; `condicao_citada` com as duas no texto devolve `None`.
- **`resolver_modelo` checa a marca antes do iPhone conhecido (spec 062).** Sem isso "iPhone seminovo" virava o iPhone SE (a chave "seminovo" começa por "se"). Quem reordenar o início da função reabre o bug.
- **`_chaves` aceita o nome sem a marca que ele já traz (spec 062).** "Redmi" casa com "Xiaomi Redmi Note 13"; "Redmi" e "Poco" não são só a marca (`_LINHAS_DE_MARCA`) e levam os 3 mais novos. Linha nova da Xiaomi com outro nome ("Mi") não é tratada assim.

- **O teste do prompt lê um arquivo de spec (spec 063).** `test_prompt_conversas_modelo.py` extrai o bloco de código `markdown` de `docs/specs/063-conversas-modelo/exemplos.md` e exige que o prefixo o traga igual. Mover, renomear ou reeditar esse arquivo quebra o teste; mudar as conversas é editar o `exemplos.md` e o `sistema_base.md` juntos (e o teto de `EXTRA_063_*` em `test_prompt_metodo.py`).
- **A IA pode copiar as conversas modelo (spec 063).** O prompt diz "não copie as frases" e a lacuna `[...]` é apagada na saída, mas uma frase copiada **sem** colchetes passa. Quem mede é o eval de passo real no CD, que só avisa. O nome da atendente não aparece nos exemplos de propósito (a abertura é `[abertura do sistema]`).
- **A lacuna apaga a frase inteira (spec 063).** Qualquer frase com `[1 a 40 caracteres]` na fala da IA some, mesmo que o colchete fosse legítimo. As mensagens prontas das ferramentas da rodada (ficha, fechamento e qualquer `mensagem_ao_cliente` sem erro) ficam de fora: `validacao_saida._contexto` as leva em `ContextoSaida.mensagens_prontas`. Sem isso (caso da revisão do PR #501), um endereço da loja com "[Loja 12]" apagava a linha do endereço e, como o texto deixava de conter o fechamento, o filtro da chave Pix apagava também "Chave:" e "Favorecido:". Colchete que a IA reescreve por conta própria, fora da mensagem pronta, continua sendo apagado.
- **(Superado pela spec 065) "Lacrado" só na fala da IA (spec 063).** O `rotulo` das opções, a ficha e o fechamento seguem com "novo" (a troca fica na EQ-480); a IA pode dizer "lacrado" numa frase e a ficha logo depois dizer "novo".
- **Duas opções em frase só nas cores do código (spec 063).** Capacidades são escritas pela IA (orientada pelo prompt) e a recomendação, com motivo e preço por item, segue em lista; só `_etapa_cores` e `_pedir_cor` usam `juntar_em_frase`. Cada ferramenta repete o corte `len(cores) == 2`.
- **A regra do uso antes mexeu em casos antigos do eval (spec 063).** O passo esperado de quem diz só a marca passou de orçamento para uso; quem criar caso novo de "só a marca" sem `uso_perguntado: true` no estado cai na pergunta do uso.
- **A reserva do valor erra de tom e vira a frase do código (spec 065).** Se a IA erra o valor duas vezes, o cliente recebe a `frase_reserva` (a frase de antes da spec, com "novo", "Pela nossa tabela..." etc.) mais a pergunta da IA: aparece a emenda que a spec quis tirar. É a rede de segurança, não o caminho normal. Não há métrica da Qualidade que conte o evento `saida_corrigida` `valor_sem_origem` (a tech-spec previa mostrar a frequência): ele só fica na tabela `eventos` e no rastro do turno. A checagem `valor_sem_origem` da Qualidade (`domain/qualidade/checagens.py`, métrica `fala_fiel`) é **outra coisa**, com o mesmo nome: lê as conversas gravadas depois. O eval real só roda no CD e só avisa.
- **O conferidor só vê R$ e números com cara de dinheiro (spec 065).** Texto como "4 mil" ou "quatro mil e duzentos" escrito pela IA não é lido (e passa); só `R$ n`, milhar com ponto e centavos com vírgula contam. Já um inteiro simples sem "R$" ("sai 4199") também passa. Por outro lado, o número do cliente vale em qualquer forma (`valores_do_cliente` guarda "4 mil", "5k"), então a IA repetir "R$ 4.000" depois de o cliente dizer "4 mil" passa.
- **A origem de um valor é ampla (spec 065).** `valores._permitidos` junta os valores do JSON dos resultados do turno inteiros, inclusive campos que não são preço (ex.: um `texto_pronto` de negociação com outro valor): a IA pode citar qualquer um deles, mesmo fora do lugar certo. Quem garante que é o certo é o `preco_pedido.falta` (Pix e parcela exatos), só para o preço.
- **O gancho `valores.processar` roda antes de `cor_mais_barata` e `repeticao.depois` (spec 065).** Por isso a reserva grava os valores dela em `valores_ditos`; trocar a ordem em `ganchos_padrao` quebra o `test_ganchos.py`. A frase da `cor_mais_barata` (colada depois) não é conferida: o valor dela vem de fora do JSON da ferramenta.
- **A `frase_reserva` fica só com os ganchos (spec 065).** O laço a tira do JSON que vai à IA, mas `self._ferramentas` a guarda para os ganchos; quem criar ferramenta nova com valor precisa devolver a chave (a constante é `FRASE_RESERVA` em `texto_resposta.py`) ou o gancho cai em "tirar a frase" (sem reserva).
- **Dívida: negociação, concorrente, cor mais barata e `desconto_oportunidade` seguem com o `texto_pronto` (spec 065).** `liberar_desconto`, `comparar_concorrente`, a oferta da cor mais barata e o desconto por prazo ficaram fora do escopo (a diferença do `sugerir_upgrade` também). A tarefa seguinte tira o `texto_pronto` deles; até lá o conferidor aceita os valores como origem.
- **A ficha de confirmação e o fechamento dizem "lacrado", mas o `rotulo` das opções do estoque ainda traz a condição como o dado, "(novo)" (spec 065).** `acordo._condicao_ao_cliente` troca só a palavra mostrada; o dado gravado continua `novo`. Quem listar a condição ao cliente em outro lugar precisa lembrar de traduzir.
- **A pergunta opcional vale uma resposta e só o código a conta (spec 066).** O limite de uma é a conta de `_pergunta_livre` (a resposta anterior teve pergunta?), não um contador no estado: se a IA responder uma pergunta opcional **com** pergunta, a próxima também fica opcional. O eval mede o `termina_com_pergunta` fora desses turnos, mas o risco de a IA "fugir" do atendimento só é medido pelo juiz no eval real.
- **"Ficha parada" libera a pergunta mesmo sem o cliente perguntar (spec 066).** `ficha_no_inicio == estado.ficha` vale para um "ok" ou "sim" depois de uma pergunta da IA; o preço travado pela data fica de fora de propósito (a data continua sendo cobrada). Um gancho que muda a ficha antes do LLM (ex.: `repeticao` marcando `sem_preferencia`) já conta como informação nova e a pergunta volta a ser obrigatória.
- **O texto do objetivo é a fonte do eval (spec 066).** `_sem_pergunta_a_cobrar` procura a frase `PERGUNTA_OPCIONAL` dentro do texto que a ferramenta devolveu em `objetivo`; mudar essa frase muda o eval junto (o teste usa a constante, não o texto).
- **O conjunto de alternativas é lido do texto do objetivo no eval (spec 067).** `conjunto_do_objetivo` procura as descrições de `_DESCRICAO` seguidas de `: "` depois de `_OU_ALTERNATIVA`; mudar essas frases em `proximo_passo.py` sem rodar `test_checagens_turno.py` faz a checagem passar em silêncio (sem objetivo reconhecido ela passa).
- **O passo de fato perguntado ganha a marca (spec 067).** `turno/objetivo.py::passo_perguntado` devolve a alternativa escolhida (ou, sem ela, o preferido), e `_fechar_objetivo` marca `uso_perguntado`/`nome_perguntado` por esse passo: a alternativa de uso ou de nome que a IA perguntou não volta como alternativa no turno seguinte; o preferido `USO`/`NOME` trocado por outra alternativa fica sem a marca e volta sozinho pelo decisor (achado do doc-sync, corrigido antes do PR).
- **O verificador do conjunto depende do classificador de palavras (spec 067).** Um falso positivo pede uma reescrita à toa (uma vez, e o texto sai como está se a IA insistir); um falso negativo (assunto não reconhecido) deixa passar como sempre. Exemplo: "Qual a cor do seu aparelho atual?" é lida como cor, não como troca. O risco de a IA escolher sempre a alternativa e "fugir" do preferido só é medido pelo juiz no eval real; o preferido volta na mensagem seguinte.
- **Dois motivos em `assumida` (spec 066).** `motivo: "uso"` só aparece na capacidade deduzida do uso; todo o resto é `sem_preferencia`. Um "tanto faz" na capacidade com o uso dito em fotos assume 256GB com `sem_preferencia`, e a IA a trata como o tanto faz dele. Quem ler `assumida` em outra ferramenta precisa tratar o campo novo como opcional (estados antigos não o têm).
- **O "tanto faz" na condição assume o seminovo quando ele é o mais barato (spec 066).** Decisão do dono (PRD 066), mas muda o ticket médio das conversas que não escolhem; a IA sempre diz qual foi e oferece a outra.
- **Assunto da pergunta sem falsos positivos (spec 068).** `domain/assunto_pergunta.py::assuntos_da_pergunta` tira as expressões neutras ("dia a dia", "de novo", "bom dia") e o uso casa só `usar|uso`; "hoje em dia" ou "no mesmo dia" ainda leem data até aparecer um caso real. Com dois assuntos na mesma pergunta o verificador passa se um é permitido: a IA pode juntar um assunto fora da hora a um permitido ("qual capacidade e tem aparelho na troca?") sem reescrita (decisão do dono; a regra de uma pergunta só pega a maioria). O eval agora também deixa passar o assunto que o cliente trouxe: o controle negativo de `alternativas_cartao_depois_do_preco_t4` passou da cor (que o cliente trouxe) para a data. A EQ-524 (nome pendente contra o assunto adiado) fechou sem código: a abertura fixa (spec 056) já pergunta o nome.
- **A escolha é lida por palavras e, na dúvida, não é escolha (spec 069).** "Esse" ou "pode ser" com **dois ou mais** oferecidos, apelidos e escolha por atributo ("o de 256", "o azul") não provam o aparelho: a IA pergunta de novo. É de propósito (uma pergunta a mais custa menos que uma ficha errada), mas o cliente que responde de forma curta ouve a pergunta duas vezes. Com **um** oferecido só, o aceite curto ("pode ser", "esse mesmo", até 5 palavras) escolhe esse.
- **"O primeiro" depende da ordem em que a IA escreve (spec 069).** `Oferecido.posicao` segue a ordem da instrução (principal, acima, abaixo; a mesma do `frase_reserva`). Se a IA escrever a lista em outra ordem, "o primeiro" pode apontar o aparelho errado; o risco é baixo porque a instrução é fixa.
- **Só a recomendação alimenta `oferecidos` (spec 069).** Listas do `consultar_estoque` (condições, cores) não entram: a escolha ali vale pela citação na fala ou pela oferta única da spec 059. `oferecidos` guarda só a **última** recomendação, então citar um aparelho de uma recomendação anterior não é "escolha" (cai na citação do modelo na fala).
- **O que o cliente disse só ao vendedor não é prova (spec 069).** Depois de o vendedor devolver a conversa à IA, a `fala_do_cliente` é só a do turno (mais o `pedido_antes_do_nome`); o modelo dito na conversa com o vendedor precisa ser repetido.
- **A prova pela ficha tem uma brecha fechada de propósito (spec 069).** Um valor que "já estava na ficha" passa; se uma ferramenta gravasse sem prova num turno, o valor viraria "da ficha" no seguinte. Por isso as três ferramentas que escrevem o interesse (`registrar_interesse`, `consultar_estoque`, `confirmar_item`) passam todas pelo filtro; ferramenta nova que escreva em `ficha.interesse` precisa fazer o mesmo.
- **Docstring defasada em `preferencias_do_turno` (spec 069).** Diz que o `consultar_estoque` liga `so_com_a_fala` "na T3"; o código do `consultar_estoque` não passa o parâmetro, e sim `_tanto_faz_provado` (que troca a lista da IA antes de chamar a função). Só o `registrar_interesse` usa `so_com_a_fala=True`; as duas regras equivalem, mas ficam em dois lugares.
- **Import local circular em `interesse.py` (spec 069).** `_precos_do_modelo` importa `com_preco_a_vista` de `.estoque` dentro da função, porque `estoque.py` já importa de `interesse.py`; mover para o topo quebra a carga do pacote.
- **Eval real não medido para a spec 069.** O conjunto continua em 68 casos e só dois roteiros fake mudaram; se a IA, com a nova trava, repetir perguntas ou demorar a confirmar o item, quem mede é o eval de passo real no CD (só avisa).
- **O estado deixou de ser conferível na transcrição (spec 070).** Quem lê o histórico (`eventos.llm_mensagem`) não vê mais o estado de cada turno; o que a IA leu está só em `rastro_turno.dados.chamadas_llm[].estado_lido`, que dura `RASTRO_DIAS` (30 dias) e some do rastro depois. Conversas anteriores à spec ainda têm os estados antigos gravados, então a mesma transcrição mistura os dois formatos.
- **O cache da OpenAI só reaproveita a partir do fim de um envio anterior (spec 070, EQ-537, medido em 2026-12-21, gpt-6-luna).** Não vale um ponto qualquer no meio: o cache casa o começo de um envio com o de um envio ANTERIOR, e só até onde aquele terminou. A 1ª versão pôs o estado do turno N no meio de todos os envios do turno N; o turno N+1 não tem esse estado, então nenhum envio anterior era prefixo do novo: na 1ª chamada de cada turno só o prompt fixo (14.280 tokens) foi descontado, mesmo com 81% do começo igual, e a fumaça custou cerca de 40% acima da `main`, mais quanto maior a conversa. Por isso o estado só vai na 1ª chamada do turno (e na reescrita, que é a escrita final e não vira começo de nada). Regra: nada pode sumir nem mudar no meio de um envio que vira começo do turno seguinte. Efeito na resposta: depois das ferramentas a IA escreve a resposta final sem o estado na frente; ela tem o objetivo que vem no resultado de cada ferramenta.
- **Nunca ponha instrução de sistema depois do resultado de uma ferramenta (spec 070, 2026-12-21).** A primeira versão remontava o estado a cada chamada e o punha por último; na fumaça real (OpenAI, `preco_tres_vezes`) o modelo lia "OBJETIVO DO TURNO..." como a última instrução depois de cada resultado e chamava a ferramenta de novo (81 chamadas ao LLM contra 18 da `main`, `consultar_preco` 10 vezes seguidas no mesmo turno). O estado agora é montado uma vez e fica antes das chamadas do turno; a regressão está em `test_regressao_estado_nunca_e_a_ultima_mensagem_depois_do_resultado`.
- **`dia_marcado` custa uma versão do estado por dia (spec 070).** `_mensagens_do_turno` chama `_aplicar_estado` no primeiro turno de cada dia (e no primeiro turno depois do deploy de qualquer conversa antiga), então `fichas` ganha uma linha de versão a mais mesmo quando nada mais mudou.
- **O `estado_lido` é cortado por bytes (spec 070).** Acima de `limite_saida_bytes` (o mesmo das saídas de ferramenta: 4 KB, `RASTRO_SAIDA_KB`) o texto termina em `[... cortado: N bytes]` e o final do estado (lembretes) não aparece no painel; um estado de uma chamada tem cerca de 2 KB, abaixo do limite.
- **A prova do usado é lista de palavras (spec 071).** `partes_citadas` e `afirma_sem_avarias` são regex em `domain/evidencia.py`: uma fala legítima que não use essas palavras ("o vidro de trás tá ok" cita traseira, mas "o fundo" não) não prova a parte, e a IA pergunta de novo uma parte já respondida. A resposta à pergunta da IA sempre vale, então o caso comum passa; termos novos entram quando aparecerem nas conversas reais (qualidade da IA). "Perfeito" nunca prova bateria, câmera nem peça trocada.
- **Chamada repetida bloqueada ainda conta na qualidade da IA (spec 071).** O item `repetida: true` continua em `rastro_turno.dados.ferramentas[]` com o nome da ferramenta, e `qualidade_fonte.py` e as checagens `ferramentas_demais` e `loop_de_ferramenta` (`domain/qualidade/checagens.py`) não leem a chave: quatro chamadas iguais seguem contando como quatro. Quem quiser medir só o que rodou precisa filtrar por `repetida`. O painel também não a mostra.
- **A repetição compara o estado inteiro (spec 071).** `_feitas` guarda o `EstadoAtendimento` de depois da chamada; basta qualquer campo mudar entre duas chamadas iguais (inclusive um que a ferramenta nem lê) para a segunda rodar de novo. É de propósito (nunca esconde um resultado novo), mas deixa passar algumas repetições inúteis. Chamada com erro nunca fica guardada.
- **A nota do gancho só filtra três assuntos (spec 071).** `repeticao._ja_na_ficha` olha troca, data e pagamento; capacidade, cor, condição e orçamento seguem gerando a nota "não respondeu" mesmo que a ficha já os tenha (`_marcar_sem_preferencia` e a marca `capacidade_ignorada` têm regra própria). A classificação de "qual a capacidade dele?" (do usado) como pergunta da capacidade do aparelho desejado é a causa do caso de 2026-12-21 e **não foi corrigida** (fora do escopo da spec).
- **Pagamento dito e não registrado segue sem detector no código (spec 071).** O caso de 2026-12-21 (cliente aceita o 3x e a IA não grava) só é medido no eval real, pelo caso `pagamento_3x_com_troca_t8` (desejável, não bloqueia o CD).
- **Parte do usado igual à ficha não avisa nem confirma nada (spec 072).** `_so_o_que_o_cliente_disse` compara só com `estado.ficha.usado`: se o cliente mudou de ideia sobre uma parte (ficha `False`, IA reenvia `False` sem prova), nada acontece e a IA não é avisada, o que é certo porque o valor é o mesmo; já `True` sem prova contra ficha `False` volta em `nao_registrado`. A comparação é por valor exato, então `bateria_pct` igual passa, mas 85 contra 86 sem citar a bateria é barrado.
- **`confirmado` é sempre `False` no aviso da condição (spec 072).** Em `_consultar_estoque` o ramo `aviso_condicao` não confirma opção, mesmo com opção única do outro aparelho; quem confirma é o `confirmar_item`, depois que o cliente escolhe.
- **O pedido de visita esquecido vence no segundo turno (spec 073).** Só contam turnos sem pergunta e sem falar da visita. A contagem é por palavras (`_VISITA_NA_FALA`, `_PERGUNTA_NA_FALA`, dia, hora ou período): "boa tarde", "loja", "pix" ou "troca" em outro assunto zeram a contagem e adiam o desligamento.
- **Mudar o aparelho sem mudar dia e hora não atualiza a visita (spec 073).** `_mesma_visita` compara só data, hora e período: o aviso e o lembrete seguem com o aparelho antigo.
- **A desistência precisa de palavras da lista (spec 073).** `_DESISTE_NA_FALA` pega "desisti", "desmarca", "cancela", "não vou mais"... e "não quero mais" só no fim da oração ou antes de ir, passar, marcar ou comprar. Outro jeito de desistir não casa: `marcar_visita(cancelar=true)` é recusada e o lembrete sai.
- **Desmarcar não desfaz tudo (spec 073).** A `data_prevista_compra` continua com o dia da visita e o kanban, que nunca regride, fica em "Com o vendedor".
- **O aparelho de interesse só muda quando outro é mostrado (spec 073).** `ultimo_mostrado` não zera: se o cliente passa a falar de outro modelo e a consulta só lista etapas (capacidades, cores, condições), ou a loja não tem o modelo, a visita sem item confirmado continua com o último aparelho mostrado, mesmo que a ficha já tenha o nome do outro. Preço (`consultar_preco`) e foto não trocam o valor.
- **Fato não anotado no turno em que foi dito se perde para a memória (spec 075).** A prova é contra a fala do turno (mais `pedido_antes_do_nome`): se a IA não chamar `anotar_contexto` na hora, a chamada em um turno posterior é recusada. Nenhum código cobra a chamada; só o prompt e a descrição da ferramenta.
- **Só o trecho é conferido (spec 075).** O `tipo` é escolha da IA e `assunto_sensivel` olha o trecho, não a fala inteira: um recorte pode deixar de fora a palavra delicada (desejado: "pra minha mãe" sem a internação) ou a negação (ver [dominio.md](dominio.md), seção 51). A fala completa segue na transcrição e no rastro como antes.
- **Um elogio fecha o pedido (spec 076, decisão do dono).** "legal" ou "top" depois da ficha final confirma, mesmo que o cliente só estivesse comentando. A única proteção é valer como mensagem inteira, com a ficha mostrada numa rodada anterior.
- **Com um só aparelho em `estado.oferecidos`, o "sim" só escolhe se a pergunta permitir (spec 076).** `escolha_do_turno` usa `sim_a_outro_assunto`: um "sim" à pergunta da troca, da data ou do pagamento não escolhe o aparelho. Pergunta sem assunto reconhecido ("o que acha?") continua escolhendo; detalhe em [dominio.md](dominio.md), pegadinhas.
- **A dispensa do motivo segue o passo preferido (spec 076).** `_PASSOS_SEM_MOTIVO` olha `Objetivo.passo`: com o preferido em cor, capacidade ou condição, a alternativa que a IA escolher (ex.: data) não traz o pedido de motivo na linha da instrução. E com o preço travado (`detalhe["motivo"] == "preco"`) a pergunta-modelo de capacidade ou condição ainda pode trazer a justificativa ("Para te passar o valor certinho, ...").
- **A forma perguntada é qualquer menção a ela (spec 077).** `forma_perguntada` não exige pergunta nem intenção: "o pix de vocês caiu?" conta como à vista, e `calcular_proposta`, `liberar_desconto` e `comparar_concorrente` gravam essa forma na ficha (em `calcular_proposta`, `_na_forma_perguntada` não grava com o pedido já confirmado, com o acordo fechado ou com concorrente citado na fala).
- **"Valor já dito" é só o número (spec 077).** `_valor_ja_dito` procura o à vista ou a parcela da forma escolhida em `estado.valores_ditos`, sem saber de que aparelho, forma ou número de parcelas o número veio; com um "fecho" (`quer_fechar`) a ficha sai direto.
- **`quer_fechar` é por regras (spec 077).** "vou comprar", "quero ele" e "top, fecha aí" não são fechar (a IA faz a oferta antes, uma mensagem a mais); "pode levar" fica de fora de propósito (é pedido de entrega).
- **O prompt fixo está no teto de tamanho (spec 077).** A tech-spec registra 31.032 de 31.040 caracteres: linha nova em `sistema_base.md` pede cortar outra ou abrir folga em `test_prompt_metodo.py`.
- **Ferramenta nova com desconto precisa de chave conhecida (spec 077).** `sem_tamanho_do_desconto` filtra por nome de chave (`desconto_total`, `desconto_liberado_agora`, `desconto_aplicado`, `desconto_liberado`, o dicionário `desconto` e o `valor` de `desconto_oportunidade`); valor de desconto em chave com outro nome, ou escrito num texto, chega à IA.
- **O código não grava o "serve" sozinho (spec 078).** `capacidade_perguntada` só prova a capacidade quando a IA chama uma ferramenta; se ela responder sem chamar nenhuma, a ficha fica sem ela e a pergunta segue no ar. Só o aceite do parecido é gravado pelo gancho.
- **Só pedir o parecido troca o aparelho (spec 078).** `capacidade_unica._aceitou_o_parecido` aceita o "sim" à oferta, "quero esse" e a fala que só pede o modelo ("quero o 17 Pro de 512GB então"). Citar ("o 17 Pro é muito caro", "vou pensar no 17 Pro", "tenho um 17 Pro") não troca; é lista de palavras (`_SO_QUER`) e, na dúvida, a ficha fica como está.
- **Resposta da recusa descartada é refeita (spec 078).** Se o cliente escreve no meio, `estado.recusa_nao_vista` mantém a recusa, desfaz o `oferecido` e liga `refazer`; o turno seguinte oferece o parecido (gancho e `consultar_estoque`), e a marca cai quando a resposta sai.
- **O segundo "não" encerra o assunto da capacidade (spec 078).** Depois de "Você aceita outra capacidade?" (`outra_perguntada`, que não depende da frase da IA), a recusa clara ou a repetição da capacidade pedida, sem aparelho novo na busca, liga `encerrada`. O código só decide quando a mensagem inteira está numa de duas listas fechadas, aceites e recusas (`_ACEITES_DE_OUTRA` e `_RECUSAS_DE_OUTRA`, únicas que encerram ou gravam aqui: com `outra_perguntada`, `recusou_a_capacidade` também só lê a lista; em `domain/aceite_da_pergunta.py`; decisão do dono, 2026-12-23; forma nova = linha nova, sem combinar peças por regex; em volta da linha só o fim "então" ou "obrigado" é neutro; "tudo bem, obrigado" é despedida): "sim, não preciso de tanto" grava a única; "aceito, desde que seja maior" nem aceita nem nega, e a pergunta volta. Com `encerrada`: a pergunta passa a ser o orçamento e, com ele já dito (ou no turno seguinte), "Quer ver outro modelo?", com `recomendar_aparelho`. A pergunta da capacidade não volta, mas "vai o de 256 então" ainda grava.
- **O parecido não olha a condição (spec 078).** A busca tira cor recusada e o que passa do orçamento, mas não filtra novo ou seminovo, e aceita o nível vizinho (o 17 Pro para quem pediu o 17): sem orçamento dito, a oferta pode ser bem mais cara ou de outra condição, e sai sem preço.
- **A ficha pode guardar uma capacidade que o modelo não tem (spec 078).** Depois da recusa, a IA pode registrar os 512GB pedidos no iPhone 17 (há prova: ele escreveu). O decisor ignora o valor (`quer_a_que_nao_ha`), mas painel e resumo do vendedor o mostram até o aceite do parecido ou a consulta do parecido limpar.
- **Se a IA não chamar `chamar_vendedor`, o pedido fora de celular se perde (spec 080).** Não há lista de palavras nem gancho que leia a fala: a IA responde sozinha como antes e ninguém é avisado. Só o prompt e o eval de passo cobrem. Pelo mesmo motivo, o código não confere se o `trecho` é mesmo de algo que não é celular ("tem Samsung?" passaria).
- **"Uma vez por pedido" é uma vez por texto (spec 080).** `pedido_ja_avisado` compara o trecho normalizado: "tem capinha?" e "e a capinha?" são pedidos diferentes e saem dois avisos, a menos que a IA obedeça a instrução de não chamar de novo. Ao contrário, `pedidos_fora_de_celular` só esvazia numa transferência: a mesma frase semanas depois não avisa.
- **A compra em andamento não vence (spec 080).** Modelo de interesse na ficha, aparelho confirmado, visita não cancelada e acordo não têm prazo: quem um dia falou de um iPhone só **avisa** o atendente ao pedir conserto, mesmo sem querer mais comprar. No sentido oposto, se a IA registrar interesse num conserto ("tela do meu iPhone 13"), o código trata como compra e não transfere.
- **Aviso sem atendente some sem nova tentativa (spec 080).** `_resumir_e_avisar` engole a falha do gancho (WhatsApp fora, sem vendedor disponível) e devolve sucesso; `aviso_fora_de_celular` é apagado só com a chamada dando certo, e a IA já disse ao cliente que um atendente responde. Só falha de banco ou do resumo deixa a pendência. Conversa do Simulador também não avisa ninguém.

## Specs relacionadas

- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md): bloco "Voz da loja" em `prompt.py`, `ContextoTurno.voz`, `ContextoSaida.sem_emoji`, `ProcessarConversa(perfis=...)` e o roteiro da Power com 3 perfis (#180, #185) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): conversa de produção. Seção "Ajustes do teste manual (2026-12-01)": recomendação com 3 opções perto do orçamento, busca com folga de 15%, tópicos, sem ponto e vírgula e vocativo do cliente (#111).
- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): seção "Só grava o que o cliente disse": `domain/evidencia.py`, `assuntos_perguntados`, trava de `registrar_usado` e `registrar_compra` (#111).
- [001-conversa-producao](../specs/001-conversa-producao/tech-spec.md): item "6ª rodada real": relógio fixo do eval, `RecusaDeNegocio`, gancho `aprovacao` e linha de registro informal/gíria com exemplos (#111). Item "Frequência do vocativo" (teste manual de 2026-12-02): vocativo em 1 de cada 3 respostas e aberturas variadas; 5ª rodada real: apresentação "Sou <Nome>" e `falas_fixas` no caso `formal` (#111).
- [007-rapport-perfil-formulario](../specs/007-rapport-perfil-formulario/prd.md): linha de estilo do turno em `turno/registro.py`, `EstadoAtendimento.tom_resposta`, `bloco_voz` novo e o roteiro da Power com perfil sem rapport (#196, #198) ([tech-spec](../specs/007-rapport-perfil-formulario/tech-spec.md)).
- [006-tom-so-no-atendimento](../specs/006-tom-so-no-atendimento/prd.md): `_bloco_loja` não escreve `Tom de voz:` quando o tom salvo é vazio ou só espaços (#192) ([tech-spec](../specs/006-tom-so-no-atendimento/tech-spec.md)).
- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md): trava `GuardaLiberacao` no turno do agente (`processar_conversa.py`): loja não liberada fica sem resposta da IA, exceto no simulador (#147) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [008-uma-pergunta-preco-elogio](../specs/008-uma-pergunta-preco-elogio/prd.md): `uma_pergunta` por frase, `proxima_pergunta` da retirada, gancho `preco_pedido` e elogio depois da abertura (#206, #207) ([tech-spec](../specs/008-uma-pergunta-preco-elogio/tech-spec.md)).
- [009-nao-perder-lead](../specs/009-nao-perder-lead/prd.md): prompt "Quando chamar o vendedor", `chamar_vendedor` fechado, brinde anotado, acordo sem transferência, gancho `retorno`, limpeza de falha técnica, erros de ferramenta com `mensagem_ao_cliente` e roteiro da Power com 18 casos (#220, #222, #223, #224) ([tech-spec](../specs/009-nao-perder-lead/tech-spec.md)).
- [010-preco-sem-trava](../specs/010-preco-sem-trava/prd.md): bandeira fora da conversa e parcela pela maior taxa, estimativa da troca e diferença a pagar em `registrar_usado`, gancho `repeticao` (nenhuma pergunta repetida), sugestão de entrada em `recomendar_aparelho`, roteiro da Power com 21 casos e teto de US$ 0,70 (#235 a #240) ([tech-spec](../specs/010-preco-sem-trava/tech-spec.md)).
- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md): cores limpas e "mais N" em `consultar_estoque`, equivalente por nível, filtro de "indisponível", perguntas laterais (nota fiscal, garantia por tipo, juros, débito, moeda, misto) e parâmetros novos de `consultar_preco`, bloco "Outras informações" no prompt (#252, #253) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [012-ci-enxuto-cd](../specs/012-ci-enxuto-cd/prd.md): o CD passa a rodar o roteiro real da Power (só se a conversa da IA mudou) no lugar do `deploy.ps1`; ver [infra.md](infra.md).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md): troca só no fim da avaliação (`registrar_usado`, `estado.estimativa_troca_dita`, `ultima_resposta_ia`), gancho de frase repetida, envio em até 3 mensagens, foto pedida antes da escolha, `consultar_preco` com `com_troca` e `sem_juros_ate`, `registrar_compra.desconto_oportunidade` e roteiro da Power com 22 casos (#299, #300, #301) ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [016-pergunta-sempre](../specs/016-pergunta-sempre/prd.md): gancho `turno/pergunta_final.py`, `domain/pergunta_pendente.py`, `ContextoTurno.formas_aceitas`, `_pergunta_final` do preço na avaliação do usado, regra da pergunta final no prompt e fim da correção `pergunta_no_fim` (#307, #308) ([tech-spec](../specs/016-pergunta-sempre/tech-spec.md)).
- [017-fala-natural](../specs/017-fala-natural/prd.md): `domain/cores.py`, `cores_recusadas` e `bateria_avisada`, `consultar_estoque` com `cores`, `rotulo` e `so_cor_recusada`, fim dos ganchos de elogio, apresentação e FAQ colados, frase proibida apagada, verificadores e reescrita pela IA, eventos `saida_corrigida` e `reescrita_pedida` (#318, #319, #320) ([tech-spec](../specs/017-fala-natural/tech-spec.md)).
- [022-mais-conversas-simultaneas](../specs/022-mais-conversas-simultaneas/prd.md): `ProcessarConversa(janela_s=...)` e o campo `tempo_fila_ms` do evento `llm_uso` (#382) ([tech-spec](../specs/022-mais-conversas-simultaneas/tech-spec.md)).
- [023-preco-cor-condicao](../specs/023-preco-cor-condicao/prd.md): preço travado em capacidade e data, `dois_precos` e `pedir_cor` em `consultar_preco`, lista de cores completa em `consultar_estoque`, gancho `cor_mais_barata` e a oferta em `liberar_desconto`, estado com `vezes_cor_pedida`, `preco_mostrado` e `oferta_cor_barata_feita`, fim da faixa "a partir de" (#388 a #392) ([tech-spec](../specs/023-preco-cor-condicao/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md): ferramenta `comparar_concorrente`, gancho `ameaca`, degrau antes da ficha em `liberar_desconto`, teto em % na proposta, troca limitada ao preço de venda e `sem_troca`, correção de "não temos" na `validacao_saida`, recomendação por marca e `pede_barato`, prompt (#407, #408, #405) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [026-preco-pendente-elogio](../specs/026-preco-pendente-elogio/prd.md): `estado.preco_pendente` e `estado.elogiado`, nota "ainda não recebeu" em `pedidos_preco.py`, `preco_pedido` com a pendência e a cobrança de `consultar_preco`, linha do elogio na mensagem de estado e trechos novos do prompt (#432) ([tech-spec](../specs/026-preco-pendente-elogio/tech-spec.md)).
- [028-negociacao-troca-nome](../specs/028-negociacao-troca-nome/prd.md): nome do perfil do WhatsApp (`domain/nome_cliente.py`, `ConversaLead.nome_perfil`, `ContextoTurno.nome_perfil`, `nome_perguntado`), opção da loja de mostrar o valor do usado (`troca_loja`, `pode_dizer_o_valor_do_usado`), preço com a troca só com a data, gancho `desconto_pedido`, `comparar_concorrente` com `origem`, desconto sem reenviar a ficha (`ficha_desatualizada`, trava de `confirmar_pedido`) e linha do desconto na mensagem final (#442 a #448) ([tech-spec](../specs/028-negociacao-troca-nome/tech-spec.md)).
- [029-conversa-certa](../specs/029-conversa-certa/prd.md): nova tentativa e transferência `consulta_falhou` (gancho `turno/falha_consulta.py`, `CONSULTAS_SEM_EFEITO`), correção `promessa`, hora, loja aberta e saudação na mensagem de estado, garantia checada na saída, `valor_com_troca` e `troca_avaliada`, `desconto_aplicado` em `consultar_preco`, teto do preço desejado, `pedir_marca`, recusa do modelo do usado e pergunta da cor (SCRUM-135, 136, 139, 140, 141, 150, 151) ([tech-spec](../specs/029-conversa-certa/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md): gancho `turno/midia_nao_suportada.py`, `TURNO_TIMEOUT_S`/`TurnoEstourou` e `transferir_por_falha` em `processar_conversa.py` ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [032-retorno-ia-opcoes](../specs/032-retorno-ia-opcoes/prd.md): retorno da IA com as opções A e B; o retorno `calado` envia a retomada sem rodar turno (`RetornarIA`, `RedatorFollowupLLM.redigir_retomada`) (SCRUM-187) ([tech-spec](../specs/032-retorno-ia-opcoes/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md): `LeitorRegrasEquipe`/`ler_regras`, `montar_sistema(regras_equipe=)` e o bloco "Regras da equipe para esta loja" no prompt da loja e no redator do follow-up ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md): `ProcessarConversa._situacao_ia`/`_calar_fora_do_horario` (turno calado fora do horário, evento `ia_fora_do_horario` e aviso ao vendedor sem LLM) e a retomada na abertura, que acrescenta uma instrução de sistema à transcrição ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [035-eval-proximo-turno](../specs/035-eval-proximo-turno/prd.md): o eval de passo (`backend/evals/passo/`, `python -m evals.passo`) substitui o roteiro da Power e o eval geral; caso de passo em JSON, juiz do turno (`Juiz.avaliar_turno`), regra de 2 de 3, linha de base, fumaça de 5 conversas, teto de US$ 1,00 no CD e o teste do perfil sobre os mesmos casos (M45, EQ-217 a EQ-222) ([tech-spec](../specs/035-eval-proximo-turno/tech-spec.md)).
- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md): curadoria do eval e calibração do juiz: `hash_do_caso`, `curadoria.json`, arquivados fora do `carregar_casos`, `item_para_dict`, callback `ao_concluir_item` e o comando `aplicar` (EQ-240); o resto está em [curadoria-eval.md](curadoria-eval.md) ([tech-spec](../specs/036-curadoria-eval/tech-spec.md)).
- [037-conversa-direta](../specs/037-conversa-direta/prd.md): etapas capacidade, condição, cor e data uma por mensagem, `decidir_preco` sem `DoisPrecos` e com `opcao_mais_cara`, etapa `condicoes` e `ver_bateria` em `consultar_estoque`, fim de `ultimas_unidades`, preço terminando na troca, cor em português (`cor_ao_cliente`) na proposta, no acordo e na recomendação, gancho `repeticao` que marca as ignoradas como `sem_preferencia`, verificador `turno/uma_pergunta.py`, `domain/perguntas_resposta.py` e os casos `real_2026_12_14_t*` (EQ-245 a EQ-251) ([tech-spec](../specs/037-conversa-direta/tech-spec.md)).
- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md): `SugeridorCadastroLLM` e `criar_llm_cadastro` (uso do `LLMPort` fora do agente, com modelo barato e teto diário), ver [cadastro-erp.md](cadastro-erp.md) ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md): a versão do perfil que valia em cada saída da IA (`voz.versao_id` -> `MensagemSaida.perfil_versao_id` -> `mensagens.perfil_versao_id`, no turno, no vigia, no follow-up e no retorno da IA); saem do `evals/passo/` o teste do perfil (`teste_perfil.py`, `voz.py`, `perfis.py`) ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
- [050-voz-e-bateria](../specs/050-voz-e-bateria/prd.md): perguntas prontas no tom da loja (`domain/perguntas.py`, `fonte_estilo`, `emoji_resposta`, `estilo_da_resposta`), pergunta do uso no ritmo consultivo (`ContextoFerramentas.ritmo`, etapa `uso`, `FaltaDado("uso")`), `escolheu_condicao` e `baterias_por_cor` em `consultar_estoque`, e o caso `real_2026_12_16_t2` ([tech-spec](../specs/050-voz-e-bateria/tech-spec.md)).
- [052-proximo-passo-unico](../specs/052-proximo-passo-unico/prd.md): `domain/proximo_passo.py` (decisor), `turno/objetivo.py` (no lugar de `pergunta_final.py`), objetivo do turno na mensagem de estado e nas ferramentas, notas dos ganchos em forma de fato, ferramentas com `passo` e sem pergunta, eventos `objetivo_do_turno` e `objetivo_nao_cumprido`, fim do corte da 2ª pergunta e da colagem ([tech-spec](../specs/052-proximo-passo-unico/tech-spec.md), com os desvios aceitos na execução).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md): horário da loja em frase legível no FAQ, no bloco da loja do prompt e na mensagem de fechamento (`texto_do_horario`, `horario_observacao`; seção "Horário da loja que a IA fala") ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [054-codigo-nao-reescreve](../specs/054-codigo-nao-reescreve/prd.md): verificadores `troca_presumida.falta`, `repeticao.falta` e `retorno.falta` no lugar dos cortes e da colagem, `retorno.antes` com a frase como fato, rede mínima dos valores (`inserir_antes_da_pergunta`), ameaça sem desconto que passa ao vendedor, evento `conferencia_nao_cumprida`, prompt fixo sem ordens de tamanho (EQ-396) e contagem de perguntas emendadas mais estreita (EQ-397) (tarefas EQ-408 a EQ-414) ([tech-spec](../specs/054-codigo-nao-reescreve/tech-spec.md)).
- [056-abertura-e-voz-de-vendedora](../specs/056-abertura-e-voz-de-vendedora/prd.md): gancho `turno/abertura.py` (abertura fixa, `ResultadoEntrada.mensagem_antes`, evento `abertura_enviada`), decisor sem os modos da 1ª resposta, regra da voz de vendedora e textos das ferramentas, `valores_ditos` e a conferência do valor repetido na conversa toda, casos do eval ([tech-spec](../specs/056-abertura-e-voz-de-vendedora/tech-spec.md))
- [059-momento-do-preco-e-opcao-unica](../specs/059-momento-do-preco-e-opcao-unica/prd.md): preço no 2º pedido (`decidir_preco(segundo_pedido=)`, `APartirDe`, status `a_partir_de`, `pedidos_sem_valor`), opção única oferecida (`etapa: opcao_unica`, `Passo.ACEITA_OPCAO_UNICA`), fim da frase colada pelo código (`preco_pedido.processar` só atualiza o estado) e a checagem `valor_liberado_nao_dito` ([tech-spec](../specs/059-momento-do-preco-e-opcao-unica/tech-spec.md)).
- [060-lista-de-modelos-limitada](../specs/060-lista-de-modelos-limitada/prd.md): nenhuma lista de modelos passa de 3 (`mais_novos`, `MAX_MODELOS_OFERECIDOS`), só a marca vira o pedido de orçamento (`so_marca`, passo `ORCAMENTO`), `_modelo_da_loja` sem a lista do estoque e `ja_resolvido` do `ORCAMENTO` (tarefa EQ-464) ([tech-spec](../specs/060-lista-de-modelos-limitada/tech-spec.md)).
- [062-so-a-marca-sem-erro](../specs/062-so-a-marca-sem-erro/prd.md): `PedidoSemModelo` (só a marca e modelo ambíguo sem erro, com `status` `so_a_marca`/`modelo_ambiguo`), `condicao_citada`, `so_marca` com condição e plural, Redmi e Poco como linhas, condição da ficha em `recomendar_aparelho` (tarefa EQ-469, com o escopo da EQ-470) ([tech-spec](../specs/062-so-a-marca-sem-erro/tech-spec.md)).
- [063-conversas-modelo](../specs/063-conversas-modelo/prd.md): seção `# Conversas modelo` no `sistema_base.md`, "lacrado" e duas opções numa frase, correção `lacuna` em `validar_saida`, cores em frase em `_etapa_cores` e `_pedir_cor`, regra `_uso_antes` do decisor e o caso `so_marca_pergunta_uso` do eval ([tech-spec](../specs/063-conversas-modelo/tech-spec.md)).
- [065-numeros-em-vez-de-frases](../specs/065-numeros-em-vez-de-frases/prd.md): conferidor de valores (`domain/valores_conferidos.py`, `turno/valores.py`, `FRASE_RESERVA`, `estado.valores_do_cliente`), ferramentas de produto sem `texto_pronto`, Pix e parcelamento obrigatórios no preço, "lacrado" na ficha e no fechamento, caso `preco_escrito_pela_ia_t3` (tarefa EQ-480, subtarefas EQ-501 a EQ-506) ([tech-spec](../specs/065-numeros-em-vez-de-frases/tech-spec.md)).
- [066-objetivo-como-intencao](../specs/066-objetivo-como-intencao/prd.md): `pergunta_livre`/`Objetivo.pergunta_opcional` (`turno/objetivo.py`, `domain/proximo_passo.py`), `ContextoTurno.ficha_no_inicio`, `opcao_padrao` e `capacidade_pelo_uso` nas ferramentas `consultar_estoque` e `consultar_preco` (`assumida.motivo`), prompt "Escute" e passo 3, 4 casos `intencao_*_t2` no eval ([tech-spec](../specs/066-objetivo-como-intencao/tech-spec.md)).
- [067-passos-permitidos](../specs/067-passos-permitidos/prd.md): alternativas do objetivo (`Objetivo.alternativas`, `FORA_DO_CONJUNTO`, `assunto_escolhido`, preferido de volta em `_fechar_objetivo`), prompt "Escute", conversa modelo 1 e checagem `pergunta_no_conjunto` do eval (tarefa EQ-482, subtarefas EQ-521 a EQ-523) ([tech-spec](../specs/067-passos-permitidos/tech-spec.md)).
- [068-assunto-da-pergunta](../specs/068-assunto-da-pergunta/prd.md): `assuntos_da_pergunta`, verificador `FORA_DO_CONJUNTO` e `assunto_escolhido` com todos os assuntos citados, exceção do cliente na checagem `pergunta_no_conjunto` do eval (tarefa EQ-525) ([tech-spec](../specs/068-assunto-da-pergunta/tech-spec.md)).
- [069-escolha-do-cliente](../specs/069-escolha-do-cliente/prd.md): `domain/escolha.py` (`ler_escolha`), `estado.oferecidos`, filtro de prova `ferramentas/prova_escolha.py` em `registrar_interesse`, `consultar_estoque` e `confirmar_item`, "tanto faz" só com a fala, pergunta das opções não ignorada e a regressão da conversa de 2026-12-19 (tarefa EQ-520, subtarefas EQ-528 a EQ-531) ([tech-spec](../specs/069-escolha-do-cliente/tech-spec.md)).
- [070-estado-so-do-turno](../specs/070-estado-so-do-turno/prd.md): estado do atendimento montado uma vez por turno e posto logo depois da fala (`_Turno._montar_estado`, `_mensagens_do_turno`), `linha_do_dia` e `estado.dia_marcado`, `estado_lido` no rastro e no cartão do painel, casos do eval de passo sem os estados antigos (tarefa EQ-483, subtarefas EQ-537, EQ-538 e EQ-539) ([tech-spec](../specs/070-estado-so-do-turno/tech-spec.md)).
- [071-correcoes-conversa-iphone17](../specs/071-correcoes-conversa-iphone17/prd.md): seminovo que não existe mantém a escolha (`estoque.py`), `registrar_usado` só com prova (`ParteUsado`, `_so_o_que_o_cliente_disse`, `nao_registrado`), nota de "não respondeu" sem troca/data/pagamento da ficha (`repeticao._ja_na_ficha`), chamada repetida no turno (`_Turno._feitas`, `repetida` no rastro) e o caso `pagamento_3x_com_troca_t8` do eval (tarefa EQ-544, subtarefas EQ-545 a EQ-549) ([tech-spec](../specs/071-correcoes-conversa-iphone17/tech-spec.md)).
- [072-usado-e-escolha-sem-contradicao](../specs/072-usado-e-escolha-sem-contradicao/prd.md): parte do usado igual à ficha não vira `nao_registrado` (`_so_o_que_o_cliente_disse`) e a pergunta de outro modelo sem a condição mantém o SKU confirmado, com `confirmado: false` (`estoque.py`) (tarefa EQ-550, com EQ-551 e EQ-555) ([tech-spec](../specs/072-usado-e-escolha-sem-contradicao/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md): `marcar_visita`, gancho `visita`, campos `visita*` do estado, objetivo `HORARIO_VISITA`, aviso ao vendedor sem transferir e o caso `visita_na_loja_t4` (tarefa EQ-559, subtarefas EQ-561 e EQ-562) ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
- [075-memoria-da-pessoa](../specs/075-memoria-da-pessoa/prd.md): ferramenta `anotar_contexto`, `estado.fatos_cliente`, bloco "Sobre o cliente" no estado, linha no prompt e os casos `memoria_*` (tarefa EQ-484, subtarefas EQ-575 e EQ-576) ([tech-spec](../specs/075-memoria-da-pessoa/tech-spec.md)).
- [080-fora-de-celular](../specs/080-fora-de-celular/prd.md): motivo `fora_de_celular` em `chamar_vendedor` (`tipo`, `trecho`), `destino_fora_de_celular`, campos `pedidos_fora_de_celular` e `aviso_fora_de_celular`, aviso sem transferir no meio da venda, prompt e 4 casos `fora_de_celular_*` no eval (tarefa EQ-627) ([tech-spec](../specs/080-fora-de-celular/tech-spec.md)).
- [074-fluxo-com-prova](../specs/074-fluxo-com-prova/prd.md): marcador `conversa` para o teste de vários turnos (só a marca no `test_conversa_2026_12_14.py`; o agente não mudou) (EQ-566; ver [fluxo-dev.md](fluxo-dev.md))
- [076-aceite-do-cliente](../specs/076-aceite-do-cliente/prd.md): `parece_aceite` pelo vocabulário único, `provar_interesse` aceitando o valor que o cliente concordou (`valores_aceitos`), lembrete e prompt fixo sem motivo obrigatório em cor, capacidade e condição (tarefa EQ-599, subtarefas EQ-600 a EQ-602) ([tech-spec](../specs/076-aceite-do-cliente/tech-spec.md)).
- [077-oferta-antes-da-ficha](../specs/077-oferta-antes-da-ficha/prd.md): a oferta do valor antes da ficha, o aceite daquele valor, o valor na forma de pagamento perguntada e o tamanho do desconto fora de tudo o que a IA diz e lê (tarefa EQ-608, subtarefas EQ-609 a EQ-612) ([tech-spec](../specs/077-oferta-antes-da-ficha/tech-spec.md)).
- [078-capacidade-unica](../specs/078-capacidade-unica/prd.md): `estado.capacidade_perguntada`, o "sim" conferido contra ela, a recusa e o aparelho parecido (`turno/capacidade_unica.py`), o que ficou de fora e o caso `capacidade_unica_recusa_t2` (tarefa EQ-607, subtarefas EQ-618 e EQ-619) ([tech-spec](../specs/078-capacidade-unica/tech-spec.md)).
- [079-sem-pre-avaliacao](../specs/079-sem-pre-avaliacao/prd.md): a IA deixa de dizer o aviso de pré-avaliação (`acordo.py`, `proposta.py`) e o eval passa a reprová-lo (`sem_pre_avaliacao`) (EQ-625) ([tech-spec](../specs/079-sem-pre-avaliacao/tech-spec.md)).
