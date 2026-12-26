# Atendimento: handoff, distribuição, follow-up e agendamento

> Código: `backend/app/application/{handoff,distribuir_lead,distribuicao_memoria,notificar_vendedor,retorno_ia,followup,followup_memoria,agendamento,varredura_sem_resposta,relogio}.py`, `backend/app/adapters/inbound/http/{followup,schemas_followup}.py`, `backend/app/adapters/outbound/db/{retorno_ia,recuperacao_turno,varredura}.py`, `backend/app/infra/ganchos/retorno_ia.py`

## Visão geral (para quem não é técnico)

Este módulo cuida do "vai e vem" entre a IA e as pessoas da loja, e do ritmo das conversas:

1. **Handoff (passagem de bastão).** A IA conduz o cliente até um ponto em que precisa de um humano, e **só por um motivo da lista fechada** (cliente pediu uma pessoa, reclamação de compra já feita, usado que só se avalia na loja, desconto acima do teto, pedido de algo que não é celular, ou falha técnica da IA). Ela então "chama o vendedor": a conversa passa a ficar com a pessoa, a IA fica em silêncio, e o vendedor recebe um **resumo pronto** (o que o cliente quer, troca, proposta, o que falta, últimas falas). Quando o vendedor terminar, ele pode **devolver** a conversa à IA, que continua de onde parou sem repetir perguntas. Brinde, celular de outra marca, palavrão e assunto fora do escopo **não** transferem (a IA responde); o **acordo fechado** só **avisa** o vendedor, e a conversa segue com a IA. O pedido que não é celular (spec 080) transfere quando não há compra em andamento; no meio da venda só avisa.
2. **Plano B do transbordo (M21).** Se o cliente fica esperando e o vendedor não responde dentro do prazo da loja (padrão 5 minutos), a IA **volta sozinha**: diz que o vendedor está ocupado (ou quando a loja abre), responde o que ficou sem resposta e avisa o vendedor de novo. Assim o lead não esfria no silêncio.
3. **Distribuição de leads.** Quando há vários vendedores, cada novo lead vai para um deles respeitando a **porcentagem** que o dono da loja definiu (por exemplo 60% / 40%). Quem decide é o código, com uma fórmula justa e determinística.
4. **Aviso ao vendedor no WhatsApp.** Assim que o lead é atribuído, o vendedor recebe uma mensagem no WhatsApp pessoal com o resumo e um link que abre a conversa no painel.
5. **Follow-up automático.** Se o cliente some no meio da conversa, a IA manda **uma** mensagem curta para retomar (poucas vezes, só em horário comercial, só enquanto o lead é da IA). Quem decide *quem* e *quando* é o código; o LLM só redige o texto.
6. **Espera entre mensagens (debounce).** Cliente costuma mandar várias mensagens seguidas ("oi", "queria um iphone", "o 15"). O sistema espera alguns segundos de silêncio e só então responde, uma vez, a tudo.
7. **Primeira mensagem garantida (M41).** Nenhuma mensagem do cliente pode ficar sem resposta. Se a IA falha ou demora demais, ela tenta de novo uma vez; na segunda falha, o vendedor assume com uma frase fixa ao cliente. Se o cliente manda vídeo, localização ou contato, o vendedor assume na hora. Uma varredura a cada minuto pega o que escapou (fila que caiu, worker reiniciado).
8. **Relógio injetado.** O tempo nunca é lido direto da máquina nas regras de negócio: passa-se um relógio que, nos testes, é falso e avança sozinho. Assim, testar "o cliente sumiu por 26 horas" leva milissegundos.

Analogia: a IA é a recepcionista; o handoff é ela chamando um consultor e entregando uma ficha resumida (se o consultor não aparece em alguns minutos, a recepcionista volta ao balcão e avisa o cliente); a distribuição é o sorteio justo de qual consultor atende; o follow-up é o lembrete gentil "ainda está por aí?"; o debounce é esperar o cliente terminar de falar antes de responder.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Quem é o dono da conversa (`ia` ou `vendedor`): assumir, devolver (manual ou automático), chamar o vendedor, avisar o vendedor sem transferir | `application/handoff.py` (`CasosHandoff`) |
| Retorno automático da IA quando o vendedor não responde no prazo e, desde o M42, quando o cliente fica esperando calado (opções A e B da loja) | `application/retorno_ia.py` (`RetornarIA`); decisão e frase em `backend/app/domain/retorno_ia.py`; leitura SQL em `adapters/outbound/db/retorno_ia.py`; cron em `infra/worker.py` e `infra/ganchos/retorno_ia.py` |
| Montar o resumo do handoff (parte estruturada determinística + observações opcionais do LLM) | `application/handoff.py` (`montar_resumo_estruturado`, `ResumoHandoff`) |
| Encadear ações depois do handoff (avisar o vendedor, depois exportar ao ERP) sem que uma falha derrube as outras | `application/handoff.py` (`GanchosHandoff`) |
| Escolher o vendedor por porcentagem (cálculo no domínio; orquestração aqui) | `application/distribuir_lead.py`; regra em `backend/app/domain/distribuicao.py` |
| Atribuir o dono, avisar o vendedor no WhatsApp com o resumo | `application/notificar_vendedor.py` |
| Follow-up: achar leads parados, decidir (domínio), redigir (LLM), enviar, registrar | `application/followup.py`; regra em `backend/app/domain/followup.py` |
| Configuração do follow-up (rotas REST) | `adapters/inbound/http/{followup,schemas_followup}.py` |
| Debounce por conversa e trava de processamento (a trava é renovada enquanto o turno roda) | `application/agendamento.py` |
| Turno que falha, estoura o tempo ou é cancelado: rebobinar o cursor, contar a falha, nova tentativa e depois o vendedor | `application/agendamento.py` (`RecuperarTurno`, `ProcessarQuandoQuieto`), `adapters/outbound/db/recuperacao_turno.py`; regra em `domain/resiliencia.py` |
| Varredura de mensagens sem resposta há 5 min (rede de segurança da fila) | `application/varredura_sem_resposta.py`, `adapters/outbound/db/varredura.py`; cron em `infra/worker.py` |
| Portas de relógio e relógios falsos de teste | `application/relogio.py` |

## Arquivos (arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/handoff.py` | `CasosHandoff` (`assumir`, `devolver(automatico=, frase_retorno=)`, `chamar_vendedor`, `avisar_sem_transferir`, `resumo_do_lead`), `ResumoHandoff` (com `conversa_com_ia` e `brindes_pedidos`), constantes `MOTIVO_IA_RETORNOU`/`MOTIVO_CLIENTE_PEDIU_DE_NOVO`/`ORIGEM_RETORNO_AUTOMATICO`, `AcordoFechado`, `GanchosHandoff`, porta `AoSolicitarHandoff`, exceções `LeadNaoEncontrado`/`VendedorNaoEncontrado`/`ConflitoDono` |
| `backend/app/application/distribuir_lead.py` | `DistribuirLead.executar`; portas `ListaVendedores` e `AtribuicoesLead` (`travar_loja`, `vendedor_atribuido`, `contar_por_vendedor`, `atribuir`, `atribuir_sem_dono`); `executar` grava só `vendedor_id` (`atribuir_sem_dono`) |
| `backend/app/application/distribuicao_memoria.py` | `MemoriaAtribuicoes`: implementação em memória (testes); também tem `atribuir_sem_dono` |
| `backend/app/application/notificar_vendedor.py` | `NotificarVendedorNoHandoff` (gancho real; com `resumo.conversa_com_ia` só atribui o vendedor e avisa, sem mudar o dono), `montar_mensagem_vendedor`, `formatar_brl`, `numero_whatsapp` |
| `backend/app/application/retorno_ia.py` | `RetornarIA` (corpo do retorno de UMA conversa, sob a trava), portas `LeituraRetorno` (`candidatas`, `situacao`), `DevolucaoAutomatica`, `LeitorPerfil` e `RedatorRetomada` (o que ele usa do `RedatorFollowup`); evento `EVENTO_IA_RETORNOU`; `_retomar` e `_redigir_retomada` (retorno `CALADO`, M42) |
| `backend/app/adapters/outbound/db/retorno_ia.py` | `LeituraRetornoSql`: uma consulta (CTE) com os candidatos ao retorno e a situação de uma conversa (espera, última fala do vendedor, transferência e as opções da loja) |
| `backend/app/infra/ganchos/retorno_ia.py` | `criar_cron`: monta o executor do `retorno_ia_cron` (sessão nova por conversa, Redis, canais, trava, handoff e, desde o M42, o redator da retomada reais; `composicao.montar_redator_followup`) |
| `backend/app/application/followup.py` | `EnviarFollowups`, `ConfigurarFollowup`, `RedatorFollowupLLM` (com `redigir_retomada`, M42), `CandidatoFollowup`, portas `RepositorioConfigFollowup`/`RepositorioFollowup`/`RegistroTentativas`/`RegistroSaida`/`RedatorFollowup` |
| `backend/app/application/followup_memoria.py` | `ConfigFollowupEmMemoria`, `FollowupEmMemoria` (testes) |
| `backend/app/application/lembrete_visita.py` | Spec 073: `EnviarLembretesVisita` (uma rodada do cron), `LembreteDevido`, portas `RepositorioLembretesVisita` e `GuardaDoLembrete`, evento `lembrete_visita` |
| `backend/app/adapters/outbound/db/lembretes_visita.py` | `RepositorioLembretesVisitaSql`: visitas vencidas lidas de `fichas.dados` e `marcar_enviado` (nova versão da ficha, atômico) |
| `backend/app/application/agendamento.py` | Portas `AgendadorConversas`/`TravaConversa` (esta com `renovar`); `ProcessarQuandoQuieto` (renova a trava, recupera o turno que falha); `RecuperarTurno`, `SemResposta`, porta `DadosDoTurno`; `AgendadorEmMemoria`, `TravaEmMemoria` |
| `backend/app/application/varredura_sem_resposta.py` | `VarrerSemResposta` (uma rodada da varredura), `CandidataSemResposta`, portas `LeituraSemResposta`, `GuardaIA`, `RegraDeRecuperacao`; constantes `IDADE_MAXIMA` (2 h), `LIMITE_POR_RODADA` (20), `CAUSA_SEM_RESPOSTA` |
| `backend/app/adapters/outbound/db/recuperacao_turno.py` | `RecuperacaoTurnoSql` (`DadosDoTurno` + `EntradaPendente`: `sem_resposta`, `rebobinar`, `registrar_falha`, `entrada_pendente`, sessão curta por chamada) e `EntradaPendenteSql` (a mesma consulta na sessão da requisição) |
| `backend/app/adapters/outbound/db/varredura.py` | `LeituraSemRespostaSql`: uma consulta (CTE) com as conversas da IA cuja última entrada do cliente está sem saída há mais de 5 min (o aviso de espera do vigia não conta como saída) |
| `backend/app/application/relogio.py` | Portas `RelogioPort` (monotônico) e `RelogioParedePort` (UTC); `RelogioFalso`, `RelogioParedeFalso` |
| `backend/app/adapters/inbound/http/followup.py` | `GET`/`PUT /lojas/{loja_id}/config/followup` |
| `backend/app/adapters/inbound/http/schemas_followup.py` | `FollowupSchema` (entrada e saída) |

Arquivos de apoio fora do escopo, mas essenciais para entender: `backend/app/domain/distribuicao.py` (algoritmo de déficit), `backend/app/domain/followup.py` (`decidir_followup`), `backend/app/adapters/outbound/db/{distribuicao,followup}.py` (SQL), `backend/app/infra/fila.py` (`AgendadorArq`, `TravaRedis`), `backend/app/infra/worker.py` (cron), `backend/app/infra/relogio.py` (relógios reais). Ver [dominio.md](dominio.md) e [nucleo-backend.md](nucleo-backend.md).

## Entidades e dados

| Dado | Onde | Observação |
|---|---|---|
| `leads.dono` | `leads` | `ia` ou `vendedor`. "Aguardando vendedor" = `dono=vendedor` **sem** `vendedor_id` |
| `leads.vendedor_id` | `leads` | Vendedor atribuído; é o que a distribuição conta |
| `leads.vendedor_atribuido_em` | `leads` | Quando o vendedor mudou (spec 047): **gravada por um gatilho do Postgres** (`leads_atribuicao`, migration 0032) em toda atribuição (distribuição, assumir, avisar sem transferir, celular da loja); não é gravada por este módulo. O painel a usa para o selo "Nova" ([painel-api.md](painel-api.md#pendência-humana-e-visto-spec-047)) |
| `vendedores` | tabela | `peso_percentual` (0 a 100), `ativo`, `telefone` (para o aviso). Pesos não precisam somar 100 |
| `eventos` tipo `dono_mudou` | `eventos` | Auditoria de cada troca de dono (`origem`: `distribuicao`, `celular_da_loja`, `retorno_automatico`; ou vazio quando vem do painel). O retorno automático lê estes eventos para achar a última ida ao vendedor |
| `eventos` tipo `ia_retornou` | `eventos` | Uma linha quando a IA volta sozinha: `{minutos_espera, dentro_do_horario, motivo}` (`RetornarIA`); `motivo` = `espera` ou `calado` (M42; os eventos antigos não têm a chave e valem `espera`) |
| `eventos` tipo `handoff_resumo` | `eventos` | Payload = `ResumoHandoff.para_dict()`; o último é lido por `resumo_do_lead` |
| `eventos` tipo `followup` | `eventos` | Uma linha por tentativa (`tentativa`, `etapa`), com `criado_em` explícito; é o histórico de tentativas |
| `eventos` tipo `lembrete_visita` | `eventos` | Um por lembrete enviado (`data`, `hora`, `periodo`, `lembrete_em`) (spec 073) |
| `estado.visita` | estado do atendimento | A visita à loja marcada pela ferramenta `marcar_visita` ([agente.md](agente.md)); `lembrete_em` e `data` são hora da loja, sem fuso |
| `config_followup` | tabela (`ConfigFollowupRow`) | Uma linha por loja (`ligado`, `horas_por_etapa` JSON, `max_tentativas`, `intervalo_horas`, `hora_inicio`, `hora_fim`, `max_dias_parado`, textos por etapa, antecedência do recontato e, desde a migration 0014, `retorno_ia_minutos`: 2 a 60, padrão 5, `NULL` = a IA nunca volta sozinha; e, desde a migration 0023, `retorno_apos_fala_vendedor`, `retorno_cliente_calado` e `retorno_calado_minutos`, as opções A e B). Loja sem linha usa os padrões do domínio (5, `true`, `true`, 15) também no retorno da IA |
| `estado.handoff_solicitado`, `estado.motivo_handoff` | estado do atendimento (JSON versionado) | Marcados pela ferramenta `chamar_vendedor` (motivo fechado, em `.value`) ou pela falha do LLM; lidos por `ProcessarConversa._passar_ao_vendedor` |
| `estado.aviso_fora_de_celular`, `estado.pedidos_fora_de_celular` | estado do atendimento | Spec 080: trechos do pedido fora de celular ainda não enviados ao atendente e os que já só avisaram (não avisam de novo). A transferência esvazia os dois |
| `estado.devolvida_a_ia` | estado do atendimento (JSON versionado) | `CasosHandoff.devolver` grava `True`; `chamar_vendedor` que transfere de verdade grava `False`. **Hoje ninguém lê o campo** (a trava `nao_transferido` saiu no M21: ver Pegadinhas) |
| `estado.ia_retornou`, `estado.frase_retorno` | estado do atendimento | `devolver(automatico=True)` grava `ia_retornou=True` e a frase de retorno; a devolução manual grava `ia_retornou=False` e `frase_retorno=None`. Desde a spec 054 a frase vai ao agente como fato (`turno/retorno.py::antes`) e é consumida na entrega da resposta (`_Turno._entregar`), uma vez |
| `estado.reavisar_vendedor` | estado do atendimento | O cliente pediu uma pessoa depois do retorno: liga a flag; `_passar_ao_vendedor` avisa o vendedor sem transferir e a desliga |
| `estado.acordo_avisado` | estado do atendimento | O vendedor já foi avisado do acordo fechado (uma vez só) |
| `estado.brindes_pedidos` | estado do atendimento | Até 5 pedidos de brinde (140 caracteres cada), sem repetir; vão ao `ResumoHandoff.brindes_pedidos` |
| Chaves Redis `ultima_mensagem:{id}`, `trava:{id}` | Redis | Debounce e trava (ver Fluxos) |

Esquema completo em [../database.md](../database.md).

## Interfaces

### Rotas HTTP do escopo

| Método e rota | Handler | O que faz |
|---|---|---|
| `GET /lojas/{loja_id}/config/followup` | `obter_followup` | Lê a configuração; sem gravação anterior devolve o padrão (desligado; qualificado 2 h, interesse identificado 24 h) |
| `PUT /lojas/{loja_id}/config/followup` | `atualizar_followup` | Valida (`ConfigurarFollowup.atualizar`) e grava; erros de validação voltam por campo (`ErrosDeValidacao`) |

O router declara `dependencies=[Depends(loja_autorizada)]` (regra do `CLAUDE.md` §6). Campos de `FollowupSchema`: `ligado`, `horas_por_etapa` (etapa do kanban -> horas), `max_tentativas` (1 a 5), `intervalo_horas`, `hora_inicio`/`hora_fim` (`HH:MM`, fuso de Brasília), `max_dias_parado`, `textos_etapas`, `recontato_antecedencia_dias` e `retorno_ia_minutos` (inteiro de 2 a 60, ou `null` = "a IA nunca volta sozinha"; fora disso, 422 no campo `retorno_ia_minutos`; padrão 5) e, desde o M42, `retorno_apos_fala_vendedor` (bool, padrão `true`: opção A), `retorno_cliente_calado` (bool, padrão `true`: opção B) e `retorno_calado_minutos` (inteiro de 5 a 120, padrão 15; fora disso, 422 no campo).

As rotas que **disparam** o handoff manual ficam no painel ([painel-api.md](painel-api.md)): `POST /lojas/{loja_id}/leads/{lead_id}/assumir` (corpo `vendedor_id` opcional e **ignorado em sessão de loja**: assume o vendedor do login; ver [painel-api.md](painel-api.md)) e `POST .../leads/{lead_id}/devolver`, que chamam `CasosHandoff.assumir`/`devolver` via `CasosPainel`. A distribuição de porcentagens é configurada em `GET/PUT /lojas/{loja_id}/config/vendedores` ([config-loja.md](config-loja.md)).

### Ferramenta do agente

| Ferramenta | Definida em | Efeito |
|---|---|---|
| `chamar_vendedor(motivo, tipo, trecho, quer_celular)` | `application/agente/ferramentas/fechamento.py` (`_chamar_vendedor`) | `motivo` é um **enum fechado** (`MotivoTransferencia`, `domain/transferencia.py`): `pedido_do_cliente`, `pos_venda`, `avaliacao_na_loja`, `acordo_fechado` e, desde a spec 080, `fora_de_celular` (com `tipo`, `trecho` e `quer_celular`, só nesse motivo: sem compra em andamento transfere; com compra ou `ia_retornou` só avisa, com `conversa_segue_com_voce: true`; ver [agente.md](agente.md#pedido-que-não-é-celular-vai-para-um-atendente-spec-080)). Na spec 029 o enum ganhou `consulta_falhou`, só do código: a ferramenta oferece `MOTIVOS_DA_IA` (sem ele). Texto fora da lista (ou brinde, garantia, entrega, celular de outra marca, palavrão) é recusado (`RecusaDeNegocio`, `recusa: true`) com a ordem de não transferir. O **código confere a evidência** do motivo: `pedido_do_cliente` exige `pede_atendente` na fala do turno; `pos_venda`, `fala_de_pos_venda`; `avaliacao_na_loja`, `ficha.usado.avaliacao_na_loja`; `acordo_fechado`, um `acordo` no estado (senão `ErroFerramenta`). Efeito: `acordo_fechado` devolve "ok, vendedor avisado" **sem tocar o estado** (o aviso sai ao fim da rodada, ver fluxo); `pedido_do_cliente` com `estado.ia_retornou` só liga `reavisar_vendedor`; os demais marcam `handoff_solicitado=True` e `motivo_handoff`. Idempotente. Não passa a conversa ao vendedor na hora: isso acontece **depois** da resposta ao cliente (ver fluxo) |

### Portas (Protocol) e implementações

| Porta | Definida em | Implementações |
|---|---|---|
| `AoSolicitarHandoff.handoff_solicitado(loja_id, lead_id, resumo)` | `handoff.py` | `NotificarVendedorNoHandoff`, `ExportarHandoffParaErp` ([estoque-erp.md](estoque-erp.md)), `GanchosHandoff` (composição), `AoSolicitarHandoffNulo` |
| `AtribuicoesLead`, `ListaVendedores` | `distribuir_lead.py` | `AtribuicoesLeadSql`, `RepositorioVendedoresSql`; `MemoriaAtribuicoes` (testes). `atribuir` delega a `atribuir_sem_dono` (só `leads.vendedor_id`) |
| `LeituraRetorno` (`candidatas`, `situacao`) | `retorno_ia.py` | `LeituraRetornoSql` (`adapters/outbound/db/retorno_ia.py`) |
| `DevolucaoAutomatica` (`devolver`, `avisar_sem_transferir`), `LeitorPerfil` | `retorno_ia.py` | `CasosHandoff`; `CasosDeUsoConfig` (`obter_perfil`, para os horários) |
| `RepositorioConfigFollowup`, `RepositorioFollowup`, `RegistroTentativas`, `RegistroSaida` | `followup.py` | `RepositorioConfigFollowupSql`, `RepositorioFollowupSql`, `RegistroTentativasSql`, `RepositorioProcessamentoSql`; `ConfigFollowupEmMemoria`/`FollowupEmMemoria` |
| `RedatorFollowup` | `followup.py` | `RedatorFollowupLLM` |
| `AgendadorConversas`, `TravaConversa` (com `renovar(conversa_id, ttl_s)`: só o dono renova) | `agendamento.py` | `AgendadorArq`, `TravaRedis` (`infra/fila.py`, renovação por Lua compare-and-pexpire); `AgendadorEmMemoria`, `TravaEmMemoria` |
| `DadosDoTurno` (`sem_resposta`, `rebobinar`, `registrar_falha`) | `agendamento.py` | `RecuperacaoTurnoSql` |
| `EntradaPendente` (`entrada_pendente`) | `canal.py` | `RecuperacaoTurnoSql`, `EntradaPendenteSql` |
| `LeituraSemResposta`, `GuardaIA`, `RegraDeRecuperacao` | `varredura_sem_resposta.py` | `LeituraSemRespostaSql`; a `GuardaLiberacao` do turno (`montar_guarda`); `RecuperarTurno` |
| `RelogioPort`, `RelogioParedePort` | `relogio.py` | `RelogioSistema`, `RelogioParedeSistema` (`infra/relogio.py`), `RelogioParede` (epoch, `infra/fila.py`); `RelogioFalso`, `RelogioParedeFalso` |

## Fluxos principais

### Handoff: quem assume e quem devolve

```mermaid
stateDiagram-v2
  [*] --> IA: lead novo (dono ia)
  IA --> AguardandoVendedor: chamar_vendedor (IA) ou falha do LLM
  IA --> Vendedor_pausa: vendedor responde pelo celular da loja (fromMe)
  AguardandoVendedor --> VendedorAtribuido: distribuicao por porcentagem (gancho)
  AguardandoVendedor --> VendedorAtribuido: assumir (vendedor no painel)
  VendedorAtribuido --> IA: devolver (painel)
  AguardandoVendedor --> IA: devolver (painel)
  AguardandoVendedor --> IA: retorno automatico (prazo vencido, cron)
  VendedorAtribuido --> IA: retorno automatico (prazo vencido, cron)
  Vendedor_pausa --> IA: devolver (painel)
  Vendedor_pausa --> VendedorAtribuido: assumir (painel)
```

Legenda do estado no banco: `IA` = `dono=ia`; `AguardandoVendedor` = `dono=vendedor`, `vendedor_id` vazio; `VendedorAtribuido` = `dono=vendedor`, `vendedor_id` preenchido; `Vendedor_pausa` = pausa provisória do celular (`dono=vendedor`, `vendedor_id` preservado se já houvesse; veja [canais.md](canais.md)). Alguns avisos **não** mudam o dono: o acordo fechado, o reaviso do cliente depois do retorno e o pedido fora de celular no meio da venda (spec 080) só **avisam** o vendedor (`avisar_sem_transferir`), e o lead fica `dono=ia` **com** `vendedor_id` preenchido (estado novo: o card mostra o vendedor, a IA segue respondendo). Enquanto `dono=vendedor`, o worker consome as mensagens do cliente e **não responde** (`ProcessarConversa.__call__`, `application/agente/processar_conversa.py:173`).

Regras de `assumir` (`CasosHandoff.assumir`): exige vendedor existente na loja; se já é do mesmo vendedor, devolve sem publicar de novo; se é de **outro** vendedor, `ConflitoDono("A conversa ja esta com outro vendedor.")`. Aceita também a conversa "aguardando vendedor" e a pausa do celular. `devolver` só vale se `dono=vendedor` (senão `ConflitoDono("A conversa ja esta com a IA.")`).

### Handoff pedido pela IA (do clique ao WhatsApp do vendedor)

```mermaid
sequenceDiagram
  participant Cli as Cliente
  participant IA as ProcessarConversa (worker)
  participant H as CasosHandoff.chamar_vendedor
  participant LLM as LLM (so observacoes)
  participant G as GanchosHandoff
  participant N as NotificarVendedorNoHandoff
  participant D as DistribuirLead
  participant WA as Evolution (WhatsApp do vendedor)
  Cli->>IA: pede uma pessoa, reclama de compra feita, pede desconto acima do teto ou algo que nao e celular
  IA->>IA: ferramenta chamar_vendedor(motivo fechado) confere a evidencia e marca handoff_solicitado
  IA->>Cli: responde (aviso de que o vendedor vai continuar)
  IA->>H: _passar_ao_vendedor(motivo)
  H->>H: dono = vendedor sem vendedor_id (limpa vendedor antigo), publica DonoMudou
  H->>H: monta resumo estruturado (so le estado e mensagens)
  H->>LLM: 2 a 3 frases de observacoes (falha ou vazio = None)
  H->>H: grava evento handoff_resumo
  H->>G: handoff_solicitado(loja, lead, resumo)
  G->>N: gancho 1 (avisar o vendedor)
  N->>D: transacao propria: travar_loja, ja atribuido? senao escolher_vendedor
  D-->>N: vendedor_id ou SemVendedorDisponivel
  N->>N: definir_dono(vendedor:id, origem distribuicao), commit solta a trava
  N->>N: publica DonoMudou (card mostra quem atende)
  N->>WA: enviar_texto(resumo + link do painel); registra id (RegistroEnviadas)
  G->>G: gancho 2 (exportar ao ERP, depois da atribuicao)
```

Detalhes que importam:

- **A IA responde primeiro, o handoff vem depois** (`ProcessarConversa.rodar`: `_conversar` e então `_passar_ao_vendedor`). Falha no handoff é logada e engolida: a conversa já respondeu ao cliente.
- **Motivos** (`motivo`), traduzidos por `_motivo_legivel` para texto que o vendedor entende (o motivo que a IA grava é o `.value` do enum, nunca frase livre; o texto livre só sobra em dados antigos):

| Motivo | Quem gera | Texto no resumo |
|---|---|---|
| `acordo_fechado` | IA, após `fechar_acordo` (só avisa; a conversa segue com a IA) | "Acordo fechado pela IA: cliente vai à loja em <data> para concluir; confira os detalhes abaixo." Com `conversa_com_ia`, acrescenta "A IA segue tirando as dúvidas do cliente." (precisa do bloco `acordo` no estado; senão o motivo passa direto) |
| `pedido_do_cliente` | IA (ferramenta) ou gancho de turno `pedido_atendente` | "O cliente pediu para falar com uma pessoa." |
| `pos_venda` | IA, com `fala_de_pos_venda` na mensagem | "Pós-venda: o cliente fala de uma compra já feita ou fez uma reclamação." |
| `avaliacao_na_loja` | IA, com o usado marcado para avaliação na loja | "O usado precisa de avaliação na loja e o cliente quer seguir." |
| `fora_de_celular` | IA (ferramenta, spec 080), com o trecho que o cliente escreveu; transfere sem compra em andamento e só avisa no meio da venda | "Pedido fora de celular: «trecho», «outro»" (`texto_do_pedido_fora_de_celular`; sem trecho pendente, "Pedido fora de celular."). No aviso sem transferir, "A IA segue atendendo o cliente." Uma transferência por outro motivo, com pedido ainda não enviado, acrescenta esse texto ao motivo |
| `ia_retornou` | `RetornarIA`, ao devolver a conversa à IA | "O cliente esperou sem resposta e a IA voltou a atender. Assuma pelo painel quando puder." |
| `cliente_pediu_de_novo` | `_passar_ao_vendedor`, quando `reavisar_vendedor` | "O cliente pediu de novo para falar com uma pessoa. A IA segue atendendo até você assumir." |
| `negociacao` | Ferramenta de desconto quando o cliente pede mais do que o teto (brinde **não** gera mais este motivo: só é anotado) | "Negociação: o cliente pediu mais desconto ... Desconto já liberado pela IA: ... (teto da IA: ...). Proposta atual: ... A IA parou aqui: siga com o cliente." |
| `falha_llm` | `ProcessarConversa._falha_llm` quando o LLM está indisponível | "A IA teve uma falha técnica e passou o atendimento para você. O cliente estava em <etapa>; falta: ..." (até 3 pendências + "e mais N") |
| `consulta_falhou` | O código, quando uma consulta de ferramenta falha duas vezes (spec 029; gancho `turno/falha_consulta.py`; **nunca** dada pela IA) | "A IA não conseguiu concluir uma consulta e prometeu que você confirma. Confirme com o cliente." (`_TEXTO_MOTIVO_FECHADO` de `handoff.py`; o painel mostra "A IA não conseguiu concluir uma consulta: confirme com o cliente", `resumo-handoff.ts`) |
| `midia_nao_suportada` | O código (gancho `turno/midia_nao_suportada.py`, ou `ProcessarMensagemWhatsApp` com o vendedor atendendo, que só avisa) quando o cliente manda vídeo, localização ou contato (spec 031; **nunca** dada pela IA) | "O cliente mandou algo que a IA não consegue abrir (vídeo). Veja a conversa e responda." (o tipo vem do marcador da última mensagem do cliente: `(vídeo)`, `(localização)`, `(contato)`; sem marcador, sem o parêntese). O painel mostra "O cliente mandou algo que a IA não consegue abrir (vídeo, localização ou contato): veja a conversa e responda" |
| `turno_falhou` | O código, na 2ª falha ou estouro de tempo do turno da mesma mensagem (`ProcessarConversa.transferir_por_falha`, spec 031) | "A IA não conseguiu responder à última mensagem do cliente depois de duas tentativas. Responda o cliente pelo painel." O painel mostra "A IA não conseguiu responder à última mensagem do cliente: responda você pelo painel" |
| qualquer outro texto | IA (texto livre) | Passa direto |

- **Resumo (`ResumoHandoff`) é determinístico**: `montar_resumo_estruturado` só lê o estado (ficha, `ultima_proposta`, `acordo`) e as mensagens; **nenhum valor é calculado aqui** (vêm do domínio via `ultima_proposta`) e nada monetário é decidido pelo LLM. O único trecho de LLM é `observacoes` (até 600 caracteres, `max_tokens=300`, sem ferramentas; se o LLM falha, devolve vazio ou pede ferramenta, vira `None`). Conteúdo: motivo, aparelho desejado (com aviso "bateria não cadastrada" em seminovo sem dado), cor, SKU, "Sobre o cliente" (`sobre_o_cliente`, spec 075: fatos, uso e orçamento, linhas prontas de `linhas_sobre_o_cliente`), troca e condição do usado, `troca_status` (`avaliada`/`avaliacao_na_loja`/`sem_troca`), valores (aparelho, troca, desconto, proposta, parcelas), forma de pagamento, data prevista, pendências da ficha, últimas 3 falas do cliente (140 caracteres cada) o `AcordoFechado` (forma, total, data, endereço, horários, chave Pix), `conversa_com_ia` (o aviso não transferiu a conversa) e `brindes_pedidos` (o que o cliente quis levar de brinde: a IA só anota, o vendedor decide). Serialização com `para_dict`/`de_dict`, tolerante a resumos antigos sem os campos novos.
- **Chamada repetida**: se `lead.dono` já é `vendedor`, `chamar_vendedor` não troca o dono nem republica `DonoMudou`, mas ainda grava novo resumo e roda os ganchos; o gancho de aviso retorna cedo se já há vendedor atribuído.
- **Falha de gancho nunca desfaz o handoff**: `GanchosHandoff` captura exceção de cada gancho, loga e segue para o próximo. A ordem importa: o ERP vê a atribuição feita pelo aviso.

### Devolver à IA

```mermaid
sequenceDiagram
  participant V as Vendedor (painel)
  participant H as CasosHandoff.devolver
  participant T as Transcricao da IA
  participant E as Estado do atendimento
  V->>H: POST .../devolver
  H->>H: dono == vendedor? senao ConflitoDono
  H->>T: acrescenta (por acrescimo) mensagem system: instrucao de continuar sem repetir perguntas + o que foi dito com o vendedor
  H->>E: limpa handoff_solicitado e motivo_handoff; marca devolvida_a_ia=true
  H->>H: definir_dono(ia); publica DonoMudou
```

**Devolução automática** (`devolver(automatico=True, frase_retorno=..., motivo_retorno=...)`, usada só pelo `RetornarIA`): acrescenta à transcrição uma mensagem `system` cuja instrução o **código** escolhe pela situação (SCRUM-187, correção da revisão do PR #467): (1) retorno normal, sem fala do vendedor: `_INSTRUCAO_RETORNO_AUTOMATICO` (o vendedor não respondeu no prazo; responda ao que ficou sem resposta); (2) opção A, com fala do vendedor: `_INSTRUCAO_RETORNO_APOS_VENDEDOR` mais a conversa do atendimento humano, montada como na devolução manual (falas do vendedor depois da última fala da IA e as do cliente até o cursor; o `RetornarIA` rebobina o cursor antes do `devolver`, então o que o vendedor já respondeu entra e o que ficou sem resposta continua sendo o `user` do próximo turno); (3) `motivo_retorno=CALADO` (opção B): `_INSTRUCAO_RETORNO_CLIENTE_CALADO` (o cliente não escreveu e o sistema já retomou o assunto; siga dali), sem conversa. Em todas, a IA **não** fala do vendedor nem do tempo de espera (o sistema já avisa). Sem `motivo_retorno`, vale a espera. O estado ganha `ia_retornou=True` e a `frase_retorno`; o evento `dono_mudou` leva `origem: retorno_automatico`. No retorno `CALADO` (M42) a `frase_retorno` vai `None` (o `RetornarIA` a envia direto ao cliente).

A mensagem de contexto (devolução manual) inclui as falas do **vendedor** e as do cliente já consumidas desde a última fala da IA; entradas do cliente ainda não consumidas ficam de fora (viram a mensagem `user` do próximo turno, sem duplicar). A instrução manda registrar com a ferramenta certa qualquer dado novo passado ao vendedor antes de perguntar de novo. Se o vendedor não trocou mensagens, o texto diz isso.

### Avisar o vendedor sem transferir a conversa

`CasosHandoff.avisar_sem_transferir(loja_id, lead_id, motivo)` faz o mesmo que o `chamar_vendedor` **menos** a troca de dono: monta o resumo (com `conversa_com_ia=True`), grava `handoff_resumo` e roda os ganchos. `NotificarVendedorNoHandoff`, vendo `conversa_com_ia`, aproveita o `vendedor_id` que o lead já tem (ou distribui um, gravando **só** `vendedor_id` via `atribuir_sem_dono`), **não** chama `definir_dono`, **não** publica `DonoMudou` e avisa o vendedor no WhatsApp mesmo que o lead já tivesse vendedor (no handoff comum, lead já atribuído não é avisado de novo). Quem usa:

| Quando | Motivo | Quem chama |
|---|---|---|
| Acordo fechado (`fechar_acordo` aceito) e `acordo_avisado` ainda falso | `acordo_fechado` | `_Turno._passar_ao_vendedor`, no fim da rodada; marca `acordo_avisado=True` se o aviso saiu |
| Cliente pediu uma pessoa depois do retorno automático (`reavisar_vendedor`) | `cliente_pediu_de_novo` | idem; desliga `reavisar_vendedor` se o aviso saiu |
| A IA voltou sozinha | `ia_retornou` | `RetornarIA` |
| Cliente escreveu com a IA fora do horário (spec 034) | `ia_fora_do_horario` | `ProcessarConversa._avisar_fora_do_horario`, uma vez por período fechado; chama com `observacoes_llm=False` (só o resumo estruturado, **sem LLM**) |
| Visita à loja marcada, remarcada ou desmarcada (spec 073) | `visita_marcada` | `_Turno._avisar_da_visita`, no fim da rodada, com `estado.visita.aviso_pendente`; desliga a flag |
| Pedido fora de celular no meio da venda, ou depois de a IA reassumir (spec 080) | `fora_de_celular` | `_Turno._avisar_do_pedido_fora`, no fim da rodada, com `estado.aviso_fora_de_celular`; `observacoes_llm=False` (**sem LLM**); apaga a pendência se a chamada deu certo |

O motivo legível da visita é montado por `texto_do_aviso_da_visita` (`handoff.py`): "Cliente vai à loja ver o <aparelho> em dd/mm às hh:mm." (só período: "de manhã", "à tarde", "à noite"; sem aparelho: "(aparelho ainda não definido)"; desmarcada: "Cliente desmarcou a visita."). Como o acordo, a visita não grava evento `handoff`, então não entra na contagem de handoffs do Desempenho.

Falha ao avisar vira log e a flag **não** é baixada (o próximo turno tenta de novo). Se o `handoff_solicitado` está ligado na mesma rodada, vale a transferência normal e o aviso do acordo é marcado como já enviado (o resumo da transferência já leva o acordo). Enquanto o acordo não foi avisado, a IA **não descarta** a resposta por mensagem nova do cliente (precisa entregar a mensagem de fechamento).

### Retorno automático da IA (M21; opções A e B no M42)

**Visão leiga:** o cliente pediu uma pessoa, a conversa foi ao vendedor, a IA ficou em silêncio e o vendedor não apareceu. O lead esfriava. A cada minuto o sistema confere e a IA volta a atender sozinha em dois casos: o cliente **escreveu e está sem resposta** há mais que o prazo da loja (motivo `ESPERA`) ou o cliente **ficou calado e ninguém falou** depois da transferência (motivo `CALADO`, a opção B). O dono da loja escolhe em Ajustes o que vale (tabela abaixo; tela em [../painel.md](../painel.md)).

```mermaid
sequenceDiagram
  participant C as Cron arq retorno_ia (a cada minuto)
  participant L as LeituraRetornoSql
  participant R as RetornarIA
  participant T as TravaRedis (conversa)
  participant D as decidir_retorno / frase_retorno (dominio)
  participant H as CasosHandoff
  participant Q as Fila (AgendadorArq)
  participant X as RedatorFollowupLLM e canal
  C->>L: candidatas(agora)
  loop cada conversa candidata
    C->>R: retornar(conversa_id) (sessao nova)
    R->>T: adquirir (ocupada = tenta no proximo minuto)
    R->>L: situacao(conversa_id) (relida sob a trava)
    R->>D: decidir_retorno(situacao, agora local, horarios) = ESPERA, CALADO ou nada
    R->>R: GuardaLiberacao.ia_atende? (loja fora do simulador: nada)
    R->>R: so ESPERA: rebobina o cursor da transcricao
    R->>H: devolver(automatico=True, frase_retorno) (CALADO: sem frase)
    R->>H: avisar_sem_transferir(motivo ia_retornou)
    R->>R: evento ia_retornou (com o motivo)
    alt ESPERA
      R->>Q: agendar(conversa) (a IA responde o que ficou pendente)
    else CALADO
      R->>X: frase de retorno mais a retomada redigida, enviada ao cliente (sem turno)
    end
    R->>T: liberar
  end
```

**Opções da loja (M42, spec 032)** — guardadas em `config_followup` (migration 0023); lojas que já existiam nasceram com A e B **ligadas** (decisão do dono, 2026-12-12):

| Opção | Campo | Padrão | O que faz |
|---|---|---|---|
| Prazo | `retorno_ia_minutos` | 5 (2 a 60) | Minutos de espera do cliente sem resposta. `NULL` = "nunca volta": **desliga também A e B** |
| A: volta mesmo que o vendedor já tenha falado | `retorno_apos_fala_vendedor` | `true` | O vendedor falou, o cliente escreveu depois e está sem resposta há o prazo: a IA volta. Cada mensagem sem resposta depois da última fala do vendedor reabre o prazo. Desligada, vendedor que falou impede o retorno de vez (como no M21) |
| B: retoma o cliente calado | `retorno_cliente_calado` | `true` | Ninguém escreveu depois da transferência (nem cliente nem vendedor), passou `retorno_calado_minutos` e a loja está aberta: a IA avisa e retoma o assunto |
| Prazo de B | `retorno_calado_minutos` | 15 (5 a 120) | Minutos contados da **transferência** (não da última mensagem) |

```mermaid
flowchart TD
  I["conversa com dono vendedor"] --> N{"prazo = NULL (nunca volta)?"}
  N -- sim --> X["nada"]
  N -- nao --> E{"ha mensagem do cliente sem resposta (primeira_espera_em)?"}
  E -- sim --> F{"vendedor nao falou, ou opcao A ligada?"}
  F -- sim --> P{"espera entre o prazo e 12 h?"}
  P -- sim --> ESP["ESPERA: a IA volta e responde o pendente"]
  P -- nao --> B
  F -- nao --> B
  E -- nao --> B{"opcao B, vendedor calado, cliente calado, transferencia entre o prazo de B e 12 h, loja aberta agora?"}
  B -- sim --> CAL["CALADO: a IA volta, avisa e retoma o assunto"]
  B -- nao --> X
```

Regras (todas no código, conferidas):

- **Quem é candidata** (`LeituraRetornoSql`, uma CTE; filtro grosso): `leads.dono = 'vendedor'` e prazo não nulo. Para cada conversa a consulta calcula: `transferido_em` (1º `dono_mudou` para `vendedor*` depois do último para `ia`; sem evento, NULL = "desde sempre"), `ultima_fala_vendedor_em` (última mensagem de autor `vendedor`, direção `saida`, depois da **última devolução à IA**, para contar a fala pelo celular da loja que provoca a pausa e é gravada antes do `dono_mudou`), `primeira_espera_em` (1ª mensagem do cliente depois do maior entre `transferido_em`, `ultima_fala_vendedor_em` e `agora - 12 h`) e `cliente_escreveu_desde_transferencia`. Entra se (`ESPERA`) há `primeira_espera_em`, o vendedor não falou **ou** a opção A está ligada, e a espera já passou do prazo; ou (`CALADO`) a opção B está ligada, o vendedor não falou, o cliente não escreveu desde a transferência (que existe), o prazo de B venceu e a transferência tem no máximo 12 h. Sem linha em `config_followup` valem os padrões do domínio. Ordena por `COALESCE(primeira_espera_em, transferido_em)`.
- **A janela é de 12 h (`ESPERA_MAXIMA`), não mais "prazo + 60 min".** Espera mais velha que 12 h não é retomada nem respondida (histórico no 1º minuto depois do deploy, cron parado, loja liberada de novo), mas não prende a conversa: mensagem nova do cliente abre uma espera nova, contada dela. `situacao(conversa, agora)` usa a mesma janela, para o `RetornarIA` não recusar o que o cron aceitou.
- **Decisão** (`domain/retorno_ia.py`, `decidir_retorno(situacao, agora, horarios)` devolve `MotivoRetorno.ESPERA`, `CALADO` ou `None`): só com dono vendedor e prazo não nulo. `ESPERA` quando `prazo <= agora - primeira_espera_em <= 12 h` e (o vendedor não falou ou `apos_fala_vendedor`); senão `CALADO` quando valem as condições da opção B e `loja_aberta(horarios, agora)` (sem horário cadastrado conta como aberta). Os dois são excludentes na prática (`CALADO` exige que o cliente não tenha escrito desde a transferência). O domínio trabalha em hora local da loja (UTC-3 fixo, `_local` em `application/retorno_ia.py`).
- **Só a opção B espera a loja abrir.** O `ESPERA` volta mesmo fora do horário, com a frase "O vendedor te responde quando a loja abrir, ..."; o `CALADO` fora do horário fica pendente e sai quando a loja abre, se a transferência ainda tem menos de 12 h.
- **Retorno `CALADO`** (`RetornarIA._retomar`, `_redigir_retomada`): devolve a conversa **sem** frase no estado, avisa o vendedor (`avisar_sem_transferir`, motivo `ia_retornou`), grava `ia_retornou` com `motivo: calado` e **envia ao cliente** `frase_retorno` + a retomada redigida pelo `RedatorFollowupLLM.redigir_retomada` (LLM sem ferramentas, ficha e últimas mensagens, voz da loja; no máximo 2 frases, uma pergunta simples, sem valores). A mensagem é gravada como saída da IA (`RegistroSaida`), entra na transcrição do LLM e vai ao painel (`EventoMensagemNova`). **Não agenda turno** (o agente precisa de entrada nova do cliente) e **não rebobina o cursor** (não há mensagem pendente). Se o redator falha, devolve vazio ou cita valor (`texto_tem_valor`), vai só a frase; se falha o envio ou o canal não existe, só log (a conversa já é da IA).
- **O "Assumir" sem escrever não zera a espera**: assumir uma conversa que já estava "aguardando vendedor" não é uma ida nova, e o vendedor só conta como "falou" se **mandou mensagem**. Vendedor que assume e fica calado perde a conversa para a IA no prazo.
- **A espera não é zerada pela IA.** O aviso do vigia ("Recebi sua mensagem, já te respondo") e o follow-up são saídas da IA e não contam como resposta: `primeira_espera_em` olha só mensagens do **cliente**.
- **`mensagens` não guarda se a mensagem do vendedor foi realmente enviada** (não há coluna `enviada`; a tech-spec 009 supunha uma). **Toda** fala do vendedor gravada pelo painel conta como "o vendedor falou", mesmo que o canal tenha falhado: o retorno não acontece nesse caso.
- **Frase de retorno** (`frase_retorno(horarios, agora)`, o domínio redige, o LLM só entrega): dentro do horário, "O vendedor está ocupado agora; enquanto isso eu sigo com você."; fora, "O vendedor te responde quando a loja abrir, <hoje|amanhã|na segunda...> às <9h>; enquanto isso eu sigo com você."; sem horário cadastrado (ou sem dia aberto em 7 dias), "O vendedor te responde assim que puder; ...". Fica em `estado.frase_retorno` e, desde a spec 054, ela **não é mais colada**: `retorno.antes` a põe na nota do turno para a IA dizer com as palavras dela, `retorno.falta` confere (o horário da frase ou uma menção de que a IA segue o atendimento) e a frase é limpa do estado quando a resposta é entregue; se a resposta for **descartada** por mensagem nova, a frase fica no estado para a próxima rodada ([agente.md](agente.md#o-código-não-reescreve-a-resposta-da-ia-spec-054)).
- **Cursor da transcrição rebobinado.** Com o dono vendedor, as mensagens do cliente foram marcadas como consumidas (a IA ficava calada). Para a IA responder a elas, `_rebobinar_cursor` volta o cursor para 1 microssegundo antes da 1ª mensagem sem resposta. Se `devolver` levanta `ConflitoDono` (o vendedor devolveu antes), o cursor é restaurado.
- **Concorrência.** `RetornarIA` roda sob a `TravaRedis` da conversa (TTL de 60 s, mesmo prefixo `PREFIXO_FILA` do processamento); trava ocupada = `False` e o minuto seguinte tenta. Relê a situação sob a trava e `devolver` exige `dono = vendedor`, então um vendedor que fala no mesmo segundo vence.
- **Guarda da liberação.** Loja que não está `liberado` (e conversa que não é do simulador) não recebe retorno automático ([onboarding.md](onboarding.md)).
- **Falhas isoladas.** Falha ao avisar o vendedor é só log (a IA já voltou); falha numa conversa não impede as outras.
- **No máximo um retorno por espera**: depois do retorno a conversa vira `dono=ia`; só volta a ser candidata se for transferida de novo (no `CALADO`, uma vez por transferência).
- **Pedido de pessoa depois do retorno não transfere** (`estado.ia_retornou`): `pedido_atendente.processar` (e a ferramenta) liga `reavisar_vendedor`, a IA diz em uma frase que o vendedor já foi avisado e `_passar_ao_vendedor` o avisa com `cliente_pediu_de_novo`.

Em testes: `tests/unit/domain/test_retorno_ia.py` (inclui `test_opcao_a_*`, `test_opcao_b_*`, `test_espera_ate_12h`, `test_nunca_desliga_tudo`), `tests/unit/application/test_retorno_ia.py` (relógio e portas falsas; `test_calado_*`) e `tests/integration/test_retorno_ia_sql.py` / `test_retorno_ia_cron.py` (SQL e cron reais; `test_cron_cliente_calado_envia_frase_e_retomada_e_nao_agenda`).

### Distribuição de leads por porcentagem

O algoritmo é o do domínio (`escolher_vendedor`, `backend/app/domain/distribuicao.py`), puro e determinístico:

- **Elegível** = `ativo` e `disponivel` e `peso > 0`. Quem não é elegível não recebe e **não entra** no total da proporção.
- Para cada elegível: `peso_alvo = peso / soma_pesos_elegiveis` e `participacao = leads_atribuidos / total_atribuido_aos_elegiveis`. Recebe o maior **déficit** (`peso_alvo - participacao`). A comparação é feita escalando por `soma * total` em `Decimal` (sem divisão, sem erro de arredondamento).
- Empate: maior peso; depois, menor id (`UUID.int`). A ordem dos candidatos não influencia.
- Sem candidatos, nenhum ativo/disponível ou pesos zerados: devolve `SemVendedorDisponivel(motivo)` (`sem_candidatos`, `nenhum_ativo_disponivel`, `pesos_zerados`) e o lead segue "aguardando vendedor".

`DistribuirLead.executar` (a orquestração):

1. `travar_loja`: `pg_advisory_xact_lock(hashtextextended('distribuicao-leads:<loja>', 0))`, dura até o commit/rollback do chamador (serializa distribuições concorrentes da mesma loja; lojas não se bloqueiam).
2. Se o lead já tem vendedor, devolve esse (idempotente).
3. Lê pesos **a cada chamada** (mudança no painel vale para o próximo lead), conta `leads` por `vendedor_id` na loja (todo o histórico) e escolhe.
4. `atribuir_sem_dono` grava só `leads.vendedor_id` (`atribuir` apenas delega a ele); quem muda o `dono` é o gancho, e só quando a conversa de fato vai ao vendedor.

`NotificarVendedorNoHandoff` abre uma **sessão própria e curta** (`abrir`: commit ao sair) para distribuir e definir o dono, e só **depois de fechada** envia o WhatsApp: nenhuma chamada HTTP segura a trava da loja.

### Aviso ao vendedor no WhatsApp

**Conversa do Simulador não mobiliza ninguém (spec 057).** `NotificarVendedorNoHandoff.handoff_solicitado` confere `e_conversa_de_teste(lead.canal)` logo depois de achar o lead e sai: não sorteia vendedor, não grava `vendedor_id`, não publica `DonoMudou` e não manda WhatsApp (só um log). O handoff em si continua: `chamar_vendedor` já pôs o dono em "aguardando vendedor" (sem id) antes do gancho, e a exportação ao ERP não mudou.

Mensagem montada por `montar_mensagem_vendedor` (só formata o que o resumo trouxe): "Novo cliente esperando atendimento", cliente (nome ou "sem nome"), contato (`+<dígitos>`, só se o canal é WhatsApp), motivo, aparelho/cor/SKU, o trecho "Sobre o cliente:" (spec 075; só quando há linhas; substituiu a linha "Orçamento: ... · Usa para: ..."), troca (com condição e valor, ou "avaliação na loja"), proposta e valores, pagamento, data prevista, bloco "Acordo fechado" (forma, total, data, endereço, horário, chave Pix), pendências, últimas mensagens do cliente, observações e `Abrir no painel: <PAINEL_URL>/conversas?lead=<id>`. Valores com `formatar_brl` (`ROUND_HALF_UP`, `R$ 1.234,56`). O "Sobre o cliente" vai em todo aviso que passa por aqui (handoff, acordo, visita, fora do horário).

O número do vendedor passa por `numero_whatsapp`: só dígitos; 10 ou 11 dígitos recebem o DDI `55`; 12 ou mais seguem como estão; menos que 10 vira `None`. O envio usa a **instância WhatsApp da própria loja** (`WhatsAppGateway.enviar_texto`) e registra o id em `RegistroEnviadas` para o eco `fromMe` não virar "vendedor pelo celular".

Tolerâncias (todas não fatais, apenas log): lead não encontrado; sem vendedor disponível (fica aguardando); vendedor sem telefone válido (atribuído, mas não avisado); falha no envio (atribuído, não avisado).

### Follow-up automático

```mermaid
sequenceDiagram
  participant C as Cron arq (a cada 5 min, unique)
  participant E as EnviarFollowups
  participant Cfg as RepositorioConfigFollowup
  participant R as RepositorioFollowup
  participant D as decidir_followup (dominio)
  participant Tr as TravaRedis
  participant Re as RedatorFollowupLLM
  participant Ca as CanalPort
  C->>E: followup_cron -> followups()
  E->>Cfg: lojas_com_followup_ligado
  loop cada loja
    E->>R: listar_candidatos(etapas, parado_antes_de = agora - menor horas configurada)
    loop cada candidato
      E->>D: decidir(config, fatos, agora)
      alt nao enviar
        D-->>E: motivo de espera
      else enviar (tentativa n)
        E->>Tr: adquirir(conversa) (ocupada = tenta na proxima rodada)
        E->>Re: redigir (None = nao envia)
        E->>E: registra evento followup ANTES do envio
        E->>Ca: enviar texto
        E->>E: registrar_saida, acrescenta na transcricao, publica EventoMensagemNova
        E->>Tr: liberar
      end
    end
  end
```

Decisão (`decidir_followup`, `backend/app/domain/followup.py`), na ordem; o primeiro "espera" vence:

| # | Condição | `MotivoEspera` |
|---|---|---|
| 1 | Follow-up desligado na loja | `desligado` |
| 2 | Dono não é a IA | `dono_vendedor` |
| 3 | Etapa sem horas configuradas (só valem `novo_contato`, `interesse_identificado`, `interesse_qualificado`) | `etapa_nao_configurada` |
| 4 | Última mensagem é do cliente (a IA ainda vai responder) | `aguardando_ia` |
| 5 | `tentativas >= max_tentativas` (tentativas = follow-ups **depois** da última fala do cliente; se ele responde, o ciclo recomeça) | `maximo_de_tentativas` |
| 6 | Parado há mais de `max_dias_parado` dias | `abandonado` |
| 7 | Parado há menos que as horas da etapa | `ainda_nao_parado` |
| 8 | Último follow-up há menos que `intervalo_horas` | `intervalo` |
| 9 | Fora do horário comercial (`hora_inicio` inclusivo, `hora_fim` exclusivo, fuso fixo UTC-3) | `fora_do_horario` |

Caso contrário: `enviar=True` com `tentativa = tentativas + 1`.

Observações de execução:

- **Loja não liberada = nenhum follow-up.** `EnviarFollowups` consulta `GuardaLiberacao.loja_liberada(loja)` em cada loja com follow-up ligado e devolve 0 se a situação não for `liberado` ou se o dono desligou a IA em Ajustes (`ia_pausada`, spec 044) (aqui o simulador **não** vale: lead de teste não recebe follow-up). Ver [onboarding.md](onboarding.md).
- **Texto** redigido por `RedatorFollowupLLM` com o prompt do sistema da loja (`montar_sistema`), um resumo "o que já sabemos" da ficha, o bloco "SOBRE O CLIENTE" (spec 075, `_sobre_o_cliente`: fatos e uso, **sem o orçamento**, porque `texto_tem_valor` descartaria o texto) e as últimas 6 mensagens; a instrução pede até 2 frases, sem preços, descontos, prazos ou disponibilidade, tom da loja e, na última tentativa, "deixe a porta aberta". Sem ferramentas (`max_tokens=300`). `ErroLLM` vira "não envia agora".
- **Voz da loja e emoji (M18).** `EnviarFollowups`, `RedatorFollowupLLM` e o `Vigia` recebem `perfis: LeitorPerfilAtivo | None` (ligado a `LeitorPerfilAtivoPorFabrica` em `criar_followups` e `ganchos/vigia.criar_job`). O redator passa a voz ao `montar_sistema`; com o perfil "emojis: nenhum", a instrução da reabordagem deixa de sugerir "UM emoji" e diz "não use emoji" (o recontato também), e **todo** texto enviado sai sem emoji: o da LLM e o modelo fixo `textos_etapas` da loja (`_sem_emoji_do_perfil`). O vigia aplica o mesmo filtro em "Recebi sua mensagem, já te respondo" e no aviso do vendedor. Sem perfil (o padrão) nada muda; falha ao ler o perfil vale o padrão. Ver [perfil-atendimento.md](perfil-atendimento.md).
- **Texto**, no canal do lead; a reabordagem (etapa 1) vira nota de voz só para loja com voz ligada (`audio` + `loja_com_voz`). Canal sem adaptador no mapa é pulado em silêncio.
- **Trava por conversa**: usa a mesma `TravaRedis` do processamento (`_TRAVA_TTL_S = 120`), então nunca colide com o agente respondendo.
- **Registro antes do envio**: o evento `followup` é gravado antes de `canal.enviar`. Na dúvida, prefere **não repetir** a mensagem ao cliente (ao custo de gastar uma tentativa se o envio falhar).
- Uma exceção em um lead ou loja é logada e não impede os demais. A rodada devolve quantos follow-ups enviou (`followup_cron` loga).
- `listar_candidatos` (SQL) pega a conversa mais recente de cada lead, a última mensagem, as tentativas e o último follow-up, e faz `commit` ao final (encerra a transação de leitura).

### Agendamento e espera entre mensagens (debounce)

```mermaid
sequenceDiagram
  participant Ent as Entrada (canal)
  participant Ag as AgendadorArq (Redis + arq)
  participant J as Job processar_conversa
  participant PQ as ProcessarQuandoQuieto
  participant Tr as TravaRedis
  participant P as ProcessarConversa
  Ent->>Ag: agendar(conversa) grava ultima_mensagem e enfileira job (defer = FILA_JANELA_S)
  Note over Ag: cada mensagem nova = novo job (id conversa:id:ts_ms)
  J->>PQ: executar(conversa)
  PQ->>Ag: pendente? None = nada novo, sai
  alt passou menos que a janela desde a ultima mensagem
    PQ->>Ag: reagendar(janela - decorrido)
  else quieto
    PQ->>Tr: adquirir(conversa, ttl)
    alt trava ocupada
      PQ->>Ag: reagendar(1 s, nova_tentativa=True)
    else
      PQ->>P: processar(conversa)
      PQ->>Tr: liberar
      PQ->>Ag: concluir(ate) (so se nao chegou mensagem mais nova)
    end
  end
```

Por que assim (`backend/app/infra/fila.py`, docstring): o arq ignora job duplicado com o mesmo `_job_id` e só apaga a chave ao terminar; um id fixo por conversa perderia a mensagem que chega durante o processamento. Por isso o id é `conversa:{id}:{ts_ms}` (por última mensagem): reenfileirar a mesma mensagem é ignorado, e quando um job antigo dispara e vê mensagem mais nova, `reagendar` cai no id do job mais novo (já existente). Só o job da última mensagem processa. O estado "última mensagem não processada" fica em Redis (`ultima_mensagem:{id}`, expira em 24 h) porque API e worker são processos diferentes. A trava é `SET NX PX` com token por posse e liberação por compare-and-delete em Lua.

Também ligado a essa espera: se o cliente escrever **durante** a geração da resposta, o agente pode descartar a resposta e reprocessar; o limite (`FILA_MAX_DESCARTES`, `DescartesRedis`) é do módulo do agente ([agente.md](agente.md)).

### Turno que falha, estoura o tempo ou é cancelado (M41, spec 031)

**Visão leiga:** antes, se o turno da IA quebrava (erro do LLM, ferramenta, banco) ou passava de 5 minutos, a mensagem do cliente podia ficar "lida" (o cursor já tinha avançado) e sem resposta nenhuma. Agora o sistema devolve a mensagem para a fila e conta a falha: na 1ª vez a IA tenta de novo; na 2ª, o cliente recebe "Vou pedir pro vendedor te responder, ele já te chama." e a conversa vai ao vendedor (motivo `turno_falhou`, com o aviso de sempre). Deploy no meio do turno não conta como falha: o job é rodado de novo pelo arq.

```mermaid
sequenceDiagram
  participant PQ as ProcessarQuandoQuieto
  participant P as ProcessarConversa
  participant RT as RecuperarTurno
  participant DB as RecuperacaoTurnoSql
  participant Ag as AgendadorArq
  PQ->>PQ: adquire a trava (ttl 300 s) e inicia a renovação (a cada 60 s)
  PQ->>P: processar(conversa) com tempo-limite de 240 s
  alt turno termina
    PQ->>Ag: concluir(ate)
  else erro ou TurnoEstourou (causa erro ou tempo)
    PQ->>PQ: renovação cancelada, trava liberada
    PQ->>RT: apos_falha(conversa, causa)
    RT->>DB: sem_resposta(conversa)
    alt já houve saída depois da última entrada
      RT-->>PQ: None (respondida): conclui
    else sem resposta
      RT->>DB: registrar_falha (evento turno_falhou) e rebobinar (cursor para antes da 1a entrada sem resposta)
      alt 1ª falha da mensagem
        RT-->>PQ: NOVA_TENTATIVA
        PQ->>Ag: reagendar(janela, nova_tentativa=True)
      else 2ª falha
        RT->>P: transferir_por_falha (frase fixa ao cliente, handoff turno_falhou)
        RT-->>PQ: VENDEDOR
        PQ->>Ag: concluir(ate)
      end
    end
  else CancelledError (deploy)
    PQ->>RT: apos_cancelamento (shield): só rebobina, sem evento
    PQ-->>PQ: repropaga o cancelamento (o arq roda o job de novo)
  end
```

| Peça | Detalhe |
|---|---|
| Tempo-limite interno | `ProcessarConversa.__call__` roda `_processar` dentro de `asyncio.timeout(TURNO_TIMEOUT_S)` (240 s); estourou, levanta `TurnoEstourou` (subclasse de `TimeoutError`). Timeout de outra origem (rede, ferramenta) segue como erro comum. O `job_timeout` do arq é 300 s: a nossa camada recebe um erro comum e ainda tem tempo de recuperar |
| Causa | `ProcessarQuandoQuieto._recuperar`: `TimeoutError` = `tempo`, qualquer outra exceção = `erro` (constantes `CAUSA_TEMPO`/`CAUSA_ERRO`) |
| Contagem de falhas | Número de eventos `turno_falhou` da mesma `mensagem_id` (a última entrada do cliente) para o lead; `payload = {"mensagem_id", "causa": "erro" \| "tempo" \| "sem_resposta"}`. Sem migration |
| Rebobinar | `RecuperacaoTurnoSql.rebobinar` grava um cursor novo (`llm_cursor`) 1 microssegundo antes da 1ª entrada sem resposta, só se o cursor atual estiver depois dele (como o retorno da IA) |
| "Sem resposta" | A conversa tem entrada do cliente e **nenhuma saída** (IA ou vendedor) com `criado_em` maior que o da última entrada. O aviso de espera do vigia (`TEXTOS_DE_ESPERA`, `application/vigia.py`) não conta como saída. Se houve saída, a conversa está respondida e nada é rebobinado (evita reenviar o que já saiu) |
| Sem `recuperacao` | `ProcessarQuandoQuieto` sem `recuperacao` (testes) deixa o erro subir como antes |
| Falha ao recuperar | Se a própria recuperação levanta, loga e relança o erro original (o arq decide, como antes) |
| Trava | `fila_trava_ttl_s` 300 s; `_renovar_enquanto_roda` renova a cada `fila_trava_renovacao_s` (60 s) com `TravaConversa.renovar`; se a trava foi perdida, loga e para de renovar (o turno segue) |

### Varredura de mensagens sem resposta (M41, spec 031)

**Visão leiga:** é a rede de segurança. Se a fila (Redis) cair entre gravar a mensagem e agendar o turno, ou o worker reiniciar, a mensagem pode ficar esquecida. A cada minuto o worker procura conversas da IA em que o cliente falou, ninguém respondeu e já passaram 5 minutos, e aplica a mesma regra de falha: a 1ª vez a IA é chamada de novo; se a mensagem já teve uma nova tentativa, o vendedor assume.

```mermaid
flowchart TD
  C["cron varredura_sem_resposta (a cada minuto, unique, timeout 240 s)"] --> V["VarrerSemResposta"]
  V --> L["LeituraSemRespostaSql.candidatas: dono = ia, ultima entrada entre 2 h e 5 min atras, sem saida depois (o aviso do vigia nao conta), sem turno_falhou recente da mesma mensagem (maximo 20, a mais antiga primeiro)"]
  L --> G{"ia_atende? (GuardaLiberacao: loja liberada e IA ligada)"}
  G -- "nao" --> X["ignora"]
  G -- "sim" --> T{"trava da conversa (ttl 120 s)"}
  T -- "ocupada" --> Y["proximo minuto (o turno responde ou falha)"]
  T -- "livre" --> R["RecuperarTurno.apos_falha(causa sem_resposta)"]
  R -- "None" --> Z["foi respondida no meio do caminho"]
  R -- "NOVA_TENTATIVA" --> A["agendar(conversa): a IA responde"]
  R -- "VENDEDOR" --> W["conversa passada ao vendedor (frase fixa + aviso)"]
```

- **Não reprocessa a mesma mensagem a cada minuto**: o `turno_falhou` que a regra grava segura a conversa por mais 5 minutos (a consulta ignora a mensagem cujo último `turno_falhou` é mais novo que o limite). Se o turno agendado não responder, a varredura seguinte conta a falha 2 e o vendedor assume.
- **Só mensagens com menos de 2 h** (`IDADE_MAXIMA`): histórico de quando a IA estava desligada (mensagem consumida sem resposta) não vira atendimento horas depois, ao liberar a loja.
- **Conversa com o vendedor** não entra (a consulta exige `dono = 'ia'`); o vendedor calado é do retorno da IA.
- **Mensagem que chegou com a IA calada não é respondida ao religar (spec 044)**: quando a situação é `nao_liberada` (pausa do dono, suspensão ou aguardando liberação), o turno consome as entradas e grava o evento `ia_calada` (payload `{"mensagem_id"}` da última entrada consumida); a consulta ignora a conversa cuja última entrada tem `ia_calada` (comparando o `mensagem_id`). Sem isso, a guarda deixaria de pular ao religar e `RecuperarTurno.apos_falha` rebobinaria o cursor para a mensagem antiga. A mensagem seguinte é outra `mensagem_id` e volta a valer.
- Cada conversa tem `try/except` próprio: uma que falha não derruba o lote. O cron devolve quantas tratou.
- **Mensagem repetida pelo canal**: separado da varredura, `ReceberMensagem` (com `pendencia`) reagenda a entrada duplicada que ainda não foi atendida (está depois do cursor); a já atendida só é ignorada. Ver [canais.md](canais.md).

### Lembrete da visita à loja (spec 073)

**Visão leiga:** o cliente marcou de passar na loja. No dia, pouco antes da hora, a loja manda sozinha uma mensagem curta lembrando dele, com o endereço. O texto é fixo (escrito pelo código), então não custa nada, e sai uma vez só.

```mermaid
sequenceDiagram
    participant W as worker (cron, a cada minuto)
    participant U as EnviarLembretesVisita
    participant DB as Postgres
    participant C as canal
    W->>U: lembrete_visita_cron
    U->>DB: devidos(agora em Brasília)
    loop cada visita vencida
        U->>U: dono=ia, etapa != venda_fechada, ainda no ponto
        U->>U: loja_liberada (liberada, sem pausa, no horário da IA)
        U->>DB: trava da conversa, marcar_enviado (nova versão da ficha)
        U->>C: enviar(texto_do_lembrete)
        U->>DB: saída, transcrição (assistant), evento lembrete_visita
        U-->>U: publica MensagemNova no painel
    end
```

- **Quando vence:** o `lembrete_em` é calculado na hora da marcação (`domain/visita.momento_do_lembrete`, ver [dominio.md](dominio.md), seção 50), com o horário da IA daquele momento; depois, o envio ainda passa pela guarda.
- **Não sai:** visita desmarcada ou já lembrada; lead com o vendedor (`dono != ia`) ou em `venda_fechada`; loja não liberada, pausada ou fora do horário da IA (tenta na rodada seguinte); e depois da visita (`limite_da_visita`), porque o texto fala em "hoje".
- **Uma vez só:** `marcar_enviado` roda **antes** do envio e só grava se a `visita` atual é igual à lida (se o cliente remarcou no meio, não grava). Com um turno rodando na conversa, a trava impede e o lembrete espera a próxima rodada.
- **Nome:** o dito na conversa (`nome_cliente`) ou o primeiro nome do perfil do canal. Canais: WhatsApp e webchat (`_criar_canais`).

### Relógio injetado

Três "relógios" diferentes convivem, cada um para um fim:

| Relógio | Tipo | Para quê | Real | Falso (testes) |
|---|---|---|---|---|
| `RelogioPort` | `agora() -> float` (monotônico) + `dormir(s)` | Medir intervalos (latência do LLM, duração da rodada) | `RelogioSistema` (`time.monotonic`) | `RelogioFalso` (`dormir` avança sem esperar e registra) |
| `RelogioParedePort` | `agora() -> datetime` UTC | Comparar com horários gravados (telemetria do agente) | `RelogioParedeSistema` | `RelogioParedeFalso` (`avancar`, `definir`) |
| `RelogioParede` (`infra/fila.py`) | epoch `float` (`time.time()`) | Debounce: comparável entre API e worker, ao contrário do monotônico | `RelogioParede` | `RelogioFalso` serve (mesma interface) |

Handoff e follow-up usam um `agora: Callable[[], datetime]` injetado (padrão `datetime.now(UTC)` / `agora_utc` em `composicao.py:468`), o que permite testar "parado há 26 h" sem esperar. `decidir_followup` exige `agora` com fuso (`ValueError` caso contrário).

## Integração com outros módulos

```mermaid
graph TD
  AG["agente: ferramenta chamar_vendedor, _passar_ao_vendedor, _falha_llm"] --> HO["CasosHandoff"]
  PA["painel-api: assumir, devolver"] --> HO
  CRONR["worker: retorno_ia_cron"] --> RIA["RetornarIA"]
  CRONV["worker: varredura_sem_resposta_cron"] --> VSR["VarrerSemResposta"]
  VSR --> REC["RecuperarTurno"]
  VSR --> FILA3["AgendadorArq e TravaRedis"]
  PQ2["ProcessarQuandoQuieto: turno falhou ou estourou"] --> REC
  REC --> AG
  RIA --> HO
  RIA --> LRS["LeituraRetornoSql"]
  RIA --> DRI["domain/retorno_ia: decidir_retorno, frase_retorno"]
  RIA -->|"so CALADO"| RED["RedatorFollowupLLM.redigir_retomada"]
  RIA -->|"so CALADO"| CP2["CanalPort (envia a retomada)"]
  RIA --> FILA2["AgendadorArq (a IA responde o pendente)"]
  CAN["canais: fromMe -> PausarIAProvisorio"] -.-> HO
  HO --> RES["ResumoHandoff (evento handoff_resumo)"]
  HO --> GA["GanchosHandoff"]
  GA --> NV["NotificarVendedorNoHandoff"]
  GA --> ERP["ExportarHandoffParaErp (estoque-erp)"]
  NV --> DI["DistribuirLead"]
  DI --> DOM["domain/distribuicao.escolher_vendedor"]
  NV --> WA["WhatsAppGateway (canais)"]
  NV --> PUB["PublicadorPainel (DonoMudou)"]
  CRON["worker: followup_cron"] --> EF["EnviarFollowups"]
  EF --> DF["domain/followup.decidir_followup"]
  EF --> LLM["LLMPort (so redige)"]
  EF -->|"sem emoji se o perfil proibe; leva a versao do perfil na saida"| PERF["perfil-atendimento: LeitorPerfilAtivo"]
  EF --> CP["CanalPort (canais)"]
  CFG["config-loja: vendedores e pesos"] --> DI
  FILA["canais -> AgendadorArq"] --> PQ["ProcessarQuandoQuieto"] --> AG
```

- O `varredura_sem_resposta_cron` e o job `processar_conversa` compartilham a **mesma** `RecuperarTurno` (montada por `composicao.criar_recuperacao_turno` em `iniciar`, `ctx["recuperacao"]`); a passagem ao vendedor usa `montar_processar_conversa(...).transferir_por_falha` com o gancho de aviso real.
- O `retorno_ia_cron` monta o `CasosHandoff` **com** o gancho de aviso real (`composicao.criar_gancho_handoff`), ao contrário do painel: é assim que o vendedor é avisado do retorno.
- O agente usa `CasosHandoff` através da porta que o `ProcessarConversa` recebe (`c._handoff`); a composição está em `infra/composicao.py` (`montar_casos_handoff`, `montar_aviso_handoff`, `montar_gancho_handoff`, `criar_gancho_handoff`) e o worker injeta `criar_gancho_handoff` em `criar_processador`.
- Em produção, `get_casos_painel` usa `montar_casos_painel`, que cria `CasosHandoff` **sem** gancho de aviso (`aviso=None` -> `AoSolicitarHandoffNulo`): assumir/devolver pelo painel não avisam ninguém, o que é esperado, pois o aviso só vale no `chamar_vendedor`.
- O resumo gravado também alimenta a tela do lead no painel ([painel-api.md](painel-api.md)) e a exportação ao ERP ([estoque-erp.md](estoque-erp.md)).

## Configuração

| Item | Onde | Efeito |
|---|---|---|
| `PAINEL_URL` (`Settings.painel_url`) | `.env` | Base do link `/conversas?lead=<id>` do aviso ao vendedor (padrão `http://localhost:3000`) |
| `FILA_JANELA_S` | `.env` | Debounce, padrão 6 s (era 10 s até a spec 022) |
| `FILA_TRAVA_TTL_S` | `.env` | TTL da trava de conversa, padrão 300 s (cobre o turno inteiro; era 120 s até a spec 031) |
| `FILA_TRAVA_RENOVACAO_S` | `.env` | De quanto em quanto tempo o turno renova a trava, padrão 60 s |
| `FILA_MAX_DESCARTES` | `.env` | Respostas descartadas por mensagem nova durante a geração (módulo do agente) |
| Cron `followup_automatico` | `infra/worker.py` | Minutos múltiplos de 5, `unique=True`, `timeout=300`, sem `run_at_startup` |
| Cron `retorno_ia` (`retorno_ia_cron`) | `infra/worker.py` | **A cada minuto** (sem `minute=` o arq roda todo minuto), `unique=True`, `timeout=120`, `keep_result=0`, sem `run_at_startup`; hook `ctx["retorno_ia"]`. Devolve quantas conversas tratou. O prazo de 5 min vira, na prática, de 5 a 6 min |
| Cron `varredura_sem_resposta` (`varredura_sem_resposta_cron`) | `infra/worker.py` | **A cada minuto**, `unique=True`, `timeout=240`, `keep_result=0`, sem `run_at_startup`; hook `ctx["varredura_sem_resposta"]`. Devolve quantas conversas tratou |
| `job_timeout` do worker e `timeout` do job `processar_conversa` | `infra/worker.py` | 300 s explícitos (o turno tem o tempo-limite interno de 240 s, `TURNO_TIMEOUT_S`, constante em `processar_conversa.py`, sem env) |
| Pesos dos vendedores | painel -> `config/vendedores` | `peso_percentual`, `ativo`, `telefone`; lidos a cada lead |
| Config do follow-up | painel -> `config/followup` | `ligado` (padrão **desligado**), `horas_por_etapa`, `max_tentativas` (padrão 2, máx. 5), `intervalo_horas` (padrão 24), `hora_inicio`/`hora_fim` (09:00 a 18:00), `max_dias_parado` (padrão 7), `retorno_ia_minutos` (padrão 5; 2 a 60; vazio = a IA nunca volta sozinha), `retorno_apos_fala_vendedor` (padrão ligado), `retorno_cliente_calado` (padrão ligado) e `retorno_calado_minutos` (padrão 15; 5 a 120), editável na tela de follow-up de Configurações |
| `EVOLUTION_*`, `API_PUBLICA_URL` | `.env` | Necessárias para o aviso ao vendedor (instância WhatsApp da loja conectada); ver [canais.md](canais.md) |
| `LLM_*`, `ANTHROPIC_API_KEY` | `.env` | Redação do follow-up e das observações do resumo |

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/application/test_handoff.py` | Assumir/devolver (dono, conflitos, evento `DonoMudou`, devolução automática), `avisar_sem_transferir` (mantém o dono), contexto da devolução sem duplicar, `chamar_vendedor`, resumo estruturado completo/sem LLM, motivos legíveis, acordo, seminovo sem bateria, serialização ida e volta e compatibilidade com resumos antigos |
| `backend/tests/unit/application/test_retorno_ia.py`, `backend/tests/unit/domain/test_retorno_ia.py`, `backend/tests/unit/domain/test_transferencia.py` | `RetornarIA` (devolve, agenda, avisa, trava ocupada, cursor rebobinado e restaurado, guarda; M42: retorno `calado` com envio, sem LLM, valor no texto, fora do horário, opção desligada, conflito de dono, falha no envio); `decidir_retorno` e as frases; motivos válidos e `fala_de_pos_venda` |
| `backend/tests/unit/infra/test_worker_retorno.py` | Cron `retorno_ia` a cada minuto, hook do `ctx` |
| `backend/tests/unit/application/test_ganchos_handoff.py` | Ordem dos ganchos e isolamento de falhas |
| `backend/tests/unit/application/test_notificar_vendedor.py` | Texto do aviso, normalização do telefone, falhas não fatais |
| `backend/tests/unit/application/test_handoff_sobre_o_cliente.py`, `test_followup_sobre_o_cliente.py` | Spec 075: "Sobre o cliente" no resumo e no aviso; bloco no contexto do follow-up sem o orçamento |
| `backend/tests/unit/application/test_distribuir_lead.py`, `backend/tests/unit/domain/test_distribuicao.py` | Orquestração com `MemoriaAtribuicoes`; algoritmo de déficit, empates, inelegíveis |
| `backend/tests/unit/application/test_followup.py`, `backend/tests/unit/domain/test_followup.py` | Rodada completa com relógio falso, redator, trava; regras de decisão e horário comercial |
| `backend/tests/unit/agente/test_emoji_todas_as_saidas.py` | Regressão #180: follow-up (LLM e modelo fixo) e vigia sem emoji com o perfil "emojis: nenhum" |
| `backend/tests/unit/application/test_agendamento.py` | Debounce, reagendamento, trava ocupada, `AgendadorEmMemoria`; M41: renovação da trava, estouro de tempo (rebobina e reagenda), 2ª falha vai ao vendedor, conversa já respondida, cancelamento só rebobina e repropaga, falha da recuperação |
| `backend/tests/unit/application/test_varredura_sem_resposta.py`, `backend/tests/unit/infra/test_worker_varredura.py` | M41: `VarrerSemResposta` (nova tentativa, vendedor na 2ª, loja desligada, trava ocupada, respondida no meio, falha isolada, limite do lote) e o cron a cada minuto |
| `backend/tests/unit/application/agente/test_processar_turno_falhou.py` | M41: tempo-limite do turno (`TurnoEstourou`, cancelamento de fora não vira estouro), `transferir_por_falha` |
| `backend/tests/unit/infra/test_worker_followup.py` | Cron a cada 5 minutos, hook do `ctx` |
| `backend/tests/unit/application/test_lembrete_visita.py`, `backend/tests/unit/infra/test_worker_lembrete_visita.py`, `backend/tests/integration/test_lembretes_visita_sql.py` | Spec 073: quando sai e quando não sai, uma vez só, o cron e o SQL das visitas |
| `backend/tests/integration/test_distribuicao_sql.py` | Contagem, atribuição (inclusive `atribuir_sem_dono`) e trava por loja no Postgres |
| `backend/tests/integration/test_retorno_ia_sql.py`, `test_retorno_ia_cron.py`, `test_config_followup.py` | Candidatas no Postgres (assumir sem falar, vendedor que falou, prazo por loja), cron de ponta a ponta e a coluna `retorno_ia_minutos` |
| `backend/tests/integration/test_notificar_vendedor_sql.py` | Gancho real com SQL e gateway falso |
| `backend/tests/integration/test_followup_sql.py`, `test_followup_api.py` | Candidatos/tentativas no Postgres e rotas de configuração |
| `backend/tests/integration/test_fila_redis.py` | `AgendadorArq`/`TravaRedis` reais (Redis), inclusive `renovar` (só o dono) |
| `backend/tests/integration/test_recuperacao_turno_sql.py`, `test_varredura_sql.py`, `test_processar_conversa_sql.py` | M41: `sem_resposta`, `rebobinar`, `registrar_falha`, `entrada_pendente` e a consulta da varredura no Postgres; falha do LLM rebobina o cursor |

## Pegadinhas e dívidas técnicas

- **"Disponível" é sempre verdadeiro.** `DistribuirLead.executar` monta `Candidato(..., disponivel=True)` com o comentário "Divida: o schema nao tem horario por vendedor" (`distribuir_lead.py:62`). Distribuição não considera escala, folga ou horário.
- **A contagem da distribuição é de todo o histórico** (`contar_por_vendedor` não tem janela). Um vendedor novo (0 atribuídos) recebe a fila toda até alcançar a proporção; reativar ou mudar pesos não "zera" o placar. Leads reatribuídos contam só para o vendedor atual.
- **Resumo de handoff por reenvio pode regravar.** `chamar_vendedor` grava um novo evento `handoff_resumo` a cada chamada, mesmo se o lead já é do vendedor; `resumo_do_lead` lê o mais recente.
- **Pausa pelo celular não é handoff.** O `fromMe` usa `PausarIAProvisorio` (muda o dono sem resumo, aviso nem distribuição); a docstring de `get_pausar_ia` (`infra/dependencias.py`) diz que "sera religada ao handoff (#32)". Ver [canais.md](canais.md).
- **Assumir/devolver pelo painel sem aviso nem ERP**: `montar_casos_painel` não injeta o gancho. Só o handoff pedido pela IA distribui, avisa e exporta.
- **Aviso depende do WhatsApp da loja conectado**: o texto ao vendedor sai pela instância da própria loja; se a Evolution está fora ou desconectada o aviso é perdido (apenas log) e não há nova tentativa. O vendedor ainda vê o lead no painel (dono atribuído).
- **Follow-up gasta a tentativa mesmo se o envio falhar** (o evento é gravado antes). Decisão consciente (evitar duplicar mensagem ao cliente), mas pode deixar um lead sem o follow-up que "deveria" ter.
- **Follow-up só em WhatsApp e webchat.** `_criar_canais` não tem Instagram; lead de canal sem adaptador é pulado sem log. Também **só texto**, mesmo se o cliente falava por áudio.
- **Fuso fixo UTC-3** (`FUSO_LOJA`): sem horário de verão desde 2019, mas lojas fora do horário de Brasília (ex.: Acre, Fernando de Noronha) têm o horário comercial deslocado. Não há fuso por loja.
- **Horas do 1º follow-up são por etapa, mas o corte do SQL usa a menor delas** (`min(horas_por_etapa)`): lead em etapa de horas maiores aparece como candidato cedo e é filtrado pelo domínio (`ainda_nao_parado`); correto, porém consulta mais leads do que o necessário.
- **Três relógios** (monotônico, parede `datetime`, parede epoch) e `agora: Callable` soltos em composição: ao testar algo de tempo, confira qual deles o código usa. `RelogioParede` de `infra/fila.py` não é o `RelogioParedeSistema` de `infra/relogio.py`.
- **`chamar_vendedor` marca o estado, não muda o dono na hora**: entre a ferramenta e `_passar_ao_vendedor` a IA ainda responde ao cliente; se o processo cair nesse intervalo, o estado diz `handoff_solicitado=True` mas o `dono` continua `ia` (a conversa só passa ao vendedor na próxima rodada que chamar `_passar_ao_vendedor`, que depende de novas mensagens do cliente).
- **`devolvida_a_ia` virou campo morto (M21).** Antes, depois de `devolver` a IA recusava `chamar_vendedor` (`status: nao_transferido`) até o cliente pedir uma pessoa. A trava saiu: hoje quem barra transferência indevida é a **evidência do motivo** conferida pelo código (`_exigir_evidencia`). `CasosHandoff.devolver` ainda grava `True` e a transferência grava `False`, mas nada mais lê o campo. Pode ser removido numa limpeza futura (o estado antigo continua legível).
- **`MemoriaAtribuicoes`/`FollowupEmMemoria` vivem em `application/`**, apesar de serem fakes de teste (conveniência de arquitetura: o `import-linter` permite, pois não importam adapters). Não os use em produção.
- **`ia_retornou` só volta a `false` na devolução manual.** Depois do retorno automático, qualquer novo `pedido_do_cliente` só **reavisa** o vendedor (`reavisar_vendedor`), nunca transfere, até alguém devolver manualmente pelo painel. Cada novo pedido manda outro aviso `cliente_pediu_de_novo` (não há limite nem intervalo). Reclamação de compra feita (`pos_venda`) e avaliação na loja continuam transferindo.
- **Fala do vendedor pelo celular da loja (`fromMe`) também impede o retorno.** `ProcessarMensagemWhatsApp._do_celular` grava `registrar_saida_vendedor` (`autor='vendedor'`, `direcao='saida'`) e pausa a IA; para o cron, essa mensagem é uma fala do vendedor. Ecos de mensagens que a própria IA enviou não entram (`_e_eco`). Ver [canais.md](canais.md). **Desde o M42 isso vale só com a opção A desligada;** com ela ligada (padrão), a fala não impede o retorno, apenas fixa o ponto de onde o prazo é contado.
- **PUT de follow-up sem `retorno_ia_minutos` reativa o padrão 5.** O campo tem padrão no schema: um cliente da API antigo (ou script) que omite o campo transforma "a IA nunca volta" em 5 minutos. A tela do painel sempre envia o campo.
- **Lead `dono=ia` com `vendedor_id` preenchido é estado normal** (acordo fechado e retorno). Quem assumia "dono ia sem vendedor" nas consultas (ex.: a distribuição conta por `vendedor_id`) precisa lembrar disso; o kanban usa `fatos_do_lead` (`handoff_realizado = handoff_solicitado or acordo is not None or visita marcada`, a última desde a spec 073), então o lead com acordo ou visita vai a "Com o vendedor" mesmo com a IA respondendo.
- **A tech-spec 009 previu `mensagens.enviada`, que não existe.** O código usa só `autor='vendedor'` e `direcao='saida'` (ver Retorno automático). Atualizar a spec ou criar a coluna é decisão do orquestrador.
- **O prazo conta da 1ª mensagem do cliente sem resposta** desde a última ida ao vendedor (`primeira_espera_em`), como diz a dica do campo (`followup-config.tsx`); o vendedor que fala impede o retorno de vez, não reinicia o prazo. **Superado em parte pelo M42:** com a opção A ligada (padrão) o vendedor que fala não impede mais o retorno: o prazo recomeça na 1ª mensagem do cliente depois da última fala dele.
- **`consulta_falhou` transfere de verdade e conta como falha técnica nas métricas (spec 029, SCRUM-155).** O gancho de saída `falha_consulta` marca `handoff_solicitado` com esse motivo, então a conversa vira "aguardando vendedor" e o vendedor é avisado como em qualquer handoff. Quem gera o texto do cliente é o código ("Vou pedir pro vendedor confirmar isso pra você, ele já te chama."). `domain/metricas.py::classificar_motivo_handoff` conhece `acordo_fechado`, `falha_llm`, `consulta_falhou` (ambos em Falha técnica), `negociacao` e pedido do cliente; `pos_venda` e `avaliacao_na_loja` contam em "Outros" na tela de Desempenho. O texto do resumo é neutro ("concluir uma consulta"), porque o motivo vale para a falha de qualquer ferramenta. O aviso fixo ao cliente (`aviso_de_handoff`) usa a categoria, então, se a rodada fechar sem texto, sai o aviso de problema técnico.
- **A varredura e a recuperação contam falhas por `mensagem_id` da última entrada (spec 031).** Se o cliente escreve outra mensagem depois da falha, a nova entrada é outra `mensagem_id` e a contagem recomeça (uma conversa pode ter muitas falhas no total sem nunca chegar ao vendedor). Intencional: cada mensagem tem direito a uma nova tentativa.
- **Rebobinar pode reenviar o que já saiu, só se não houver saída depois da última entrada (spec 031).** A regra "sem resposta" é "nenhuma saída depois da última entrada do cliente, sem contar o aviso de espera do vigia"; um turno que caiu depois de enviar parte da resposta conta como respondido e não é refeito.
- **A varredura só vê as últimas 2 h (spec 031).** Mensagem sem resposta há mais tempo que isso (ex.: loja com a IA desligada, liberada horas depois) não é retomada; é do vendedor ou do follow-up.
- **`TURNO_TIMEOUT_S` (240 s) não é configurável por env (spec 031).** Fica em `processar_conversa.py` e precisa continuar menor que o `job_timeout` (300 s) e que `fila_trava_ttl_s`; o teste `test_tempo_limite_do_turno_e_menor_que_o_do_job_do_arq` guarda o primeiro.
- **A trava perdida durante o turno só gera log (spec 031).** Se a renovação percebe que a trava venceu (outro worker adquiriu), loga e para; o turno continua e pode haver duas respostas. O TTL de 300 s e a renovação de 60 s tornam isso raro.
- **A instrução do retorno automático depende do motivo e de o vendedor ter falado (SCRUM-187).** `_INSTRUCAO_RETORNO_AUTOMATICO` ("o vendedor não respondeu") só vale quando o vendedor não falou; com a opção A a transcrição leva `_INSTRUCAO_RETORNO_APOS_VENDEDOR` e a conversa dele, e no `CALADO` a `_INSTRUCAO_RETORNO_CLIENTE_CALADO`. A frase fixa "O vendedor está ocupado agora" (gancho de saída) ainda sai mesmo quando o vendedor já tinha falado.
- **A opção A passa por cima de um vendedor que já estava atendendo (M42).** Com A ligada, o vendedor que respondeu e depois ficou calado perde a conversa para a IA `prazo` minutos depois da próxima mensagem do cliente. Para a IA parar, o vendedor **assume** de novo pelo painel. As lojas que já existiam ganharam A e B ligadas na migration 0023 (decisão do dono): o comportamento mudou no deploy sem a loja pedir.
- **`candidatas` não olha o horário da loja (M42).** O filtro SQL deixa passar o `CALADO` fora do horário; quem recusa é o `decidir_retorno`, sob a trava e depois de `obter_perfil`. Uma conversa nessa situação é relida **a cada minuto** até a loja abrir ou a transferência passar de 12 h (custo pequeno, mas repetido).
- **O `CALADO` só tem uma chance (M42).** `devolver` vem antes do envio: se o canal falha, o redator falha ou não há canal, só há log e a conversa já é `dono=ia`; ela não volta a ser candidata e a IA só age se o cliente escrever.
- **A retomada do `CALADO` gasta LLM real (M42).** Uma chamada do `RedatorFollowupLLM` (mesmo modelo do follow-up, sem ferramentas) por conversa retomada, sem teto próprio; testes usam redator falso. A mensagem passa só pelo `texto_tem_valor` (valor em reais) e pela regra de emoji do perfil, não pelos ganchos de saída do turno.
- **`PUT /config/followup` sem os campos novos volta aos padrões (M42).** Como `retorno_ia_minutos`, os três campos têm padrão no schema (`true`, `true`, 15): um cliente da API antigo que os omite religa A e B. A tela do painel sempre envia os três.
- **`ganchos/retorno_ia.py` chama `composicao._criar_canais` (função privada) (M42).** Precisa dos canais reais para enviar o `CALADO`; o acoplamento com o nome privado é o mesmo do worker e quebra se ele for renomeado.
- **O redator do follow-up e da retomada do retorno da IA também lê as regras da equipe (spec 033).** `RedatorFollowupLLM(regras=)` chama `ler_regras` a cada texto e passa o resultado a `montar_sistema(..., regras_equipe=)` (follow-up, recontato e a retomada do `CALADO`, montados por `composicao.montar_redator_followup`, `criar_followups` e `ganchos/retorno_ia.criar_cron`). Uma regra mal escrita pela equipe vale então também para esses textos, sem teste pago. Ver [apontamentos.md](apontamentos.md).
- **Fora do horário da IA tudo o que é automático cala (spec 034).** Vigia, varredura de mensagens sem resposta, retorno da IA (`RetornarIA`, `ia_atende`) e follow-up (`loja_liberada`) passam pela `GuardaLiberacao`, que devolve `fora_do_horario` fora da faixa da loja; o retorno do vendedor volta a valer na abertura pelas regras dele. A varredura também ignora a conversa com `ia_fora_do_horario` pendente de retomada (senão a mensagem calada viraria `turno_falhou`); a retomada da abertura (`RetomarAposHorario`) não passa pela `RecuperarTurno` e não conta falha. Ver [horario-ia.md](horario-ia.md).
- **A hora da atribuição não passa por este módulo (spec 047).** Nenhum caso de uso daqui grava `vendedor_atribuido_em`: o gatilho `leads_atribuicao` faz isso quando `vendedor_id` passa a um vendedor diferente. Quem trocar o jeito de atribuir (por exemplo, apagar e recriar o `vendedor_id` na mesma transação) precisa lembrar que o gatilho olha só a mudança do valor; e o `assumir` do painel marca a conversa como vista pelo próprio login logo depois (`CasosPainel._visto_de_quem_atua`), para quem assume não ficar "Nova".
- **O handoff do Simulador fica "aguardando vendedor", sem ninguém atribuído (spec 057).** Como o gancho sai cedo, ninguém é sorteado e o lead de teste não aparece em nenhuma lista; o retorno automático da IA, o follow-up e a varredura continuam valendo para ele como antes (só o aviso e a distribuição saíram).
- **O aviso da visita pode se perder sem nova tentativa (spec 073).** `_resumir_e_avisar` engole a falha do gancho (WhatsApp fora, sem vendedor disponível) e devolve sucesso, então `aviso_pendente` é desligado. A flag só fica ligada se o resumo ou o banco falharem.
- **A mensagem ao vendedor de uma visita usa o cabeçalho genérico (spec 073).** `montar_mensagem_vendedor` sempre começa com "Novo cliente esperando atendimento.", também na remarcação e na desmarcação.
- **Cada aviso de visita gasta uma chamada de LLM (spec 073).** `avisar_sem_transferir` mantém o padrão `observacoes_llm=True`, como no acordo. Só o lembrete é sem custo.
- **O lembrete se perde se o envio falhar (spec 073).** A visita é marcada como lembrada antes do envio, de propósito, para nunca repetir.
- **Quem desistiu da compra sem usar as palavras de desmarcar ainda recebe o lembrete (spec 073).** O PRD previa não enviar a quem desistiu ou pediu para parar; o código só olha a visita cancelada, o dono da conversa, a etapa e a guarda.
- **A consulta do lembrete varre `fichas` a cada minuto (spec 073).** O filtro é em `dados->'visita'` sem índice; o custo cresce com o número de versões de ficha.
- **As observações do resumo não recebem os fatos (spec 075).** `CasosHandoff._observacoes` continua mandando ao LLM só `perfil_de_compra` (orçamento e uso); os fatos só chegam a ele se estiverem nas últimas mensagens. `ResumoHandoff.sobre_o_cliente` também não está no `ResumoHandoffSchema`: o "Resumo do handoff" do painel não o mostra (o painel usa o quadro próprio do detalhe).
- **Um fato com valor pode derrubar o follow-up (spec 075).** O bloco tira o orçamento, mas não o valor que esteja dentro de um trecho ("até 3 mil" anotado como preferência); se o redator repetir o número, `texto_tem_valor` descarta o texto e nada sai naquela rodada.
- **O aviso fora de celular no meio da venda também distribui e exporta (spec 080).** `avisar_sem_transferir` roda os dois ganchos: o lead sem vendedor ganha um (`vendedor_id`, com o selo "Nova" para ele) e, com `exportar_handoff` ligado, o ERP recebe cliente e orçamento, ainda que o pedido seja só uma capinha. Não grava evento `handoff` (fora do Desempenho) e não move o cartão. A transferência por `fora_de_celular` conta em "Outros" no Desempenho.
- **O aviso fora de celular pode se perder (spec 073 e 080).** Como o da visita, sem vendedor disponível ou com o WhatsApp fora a flag é apagada mesmo assim. E usa o cabeçalho genérico "Novo cliente esperando atendimento.", ainda que a IA siga atendendo.
- **O aviso no meio da venda não aparece no painel (spec 080).** `CasosPainel` só lê o `handoff_resumo` com `estado.handoff_solicitado` (`application/painel/casos_de_uso.py`), que o aviso sem transferir não liga: o pedido só chega pelo WhatsApp do atendente (e está nas mensagens da conversa). Se o WhatsApp falhar, não há outro lugar que o liste.
- **O prazo do vigia conta da chegada ao sistema, não da hora do WhatsApp.** O aviso "Recebi sua mensagem, já te respondo" só sai se nada foi respondido depois da mensagem do cliente, e `AgendarVigia` (`application/entrada/vigia.py`) agenda essa checagem para `VIGIA_SEGUNDOS` (padrão 300 = 5 min) depois de registrar a mensagem, sem descontar `recebida_em`. Descontando, uma mensagem entregue com atraso maior que o prazo dava espera zero e o aviso saía na hora, junto da resposta da IA. Em troca, numa entrega atrasada o cliente pode esperar pelo aviso mais que o prazo desde o envio. O aviso **não** conta como resposta na varredura de mensagens sem resposta (também 5 min, `SEM_RESPOSTA_APOS`; `adapters/outbound/db/varredura.py`) nem em `RecuperacaoTurnoSql.sem_resposta` nem na retomada da abertura do horário (`retomada_horario.py`): mesmo depois dele a varredura faz a IA tentar de novo e, na 2ª falha, passa ao vendedor. O aviso é reconhecido pelo texto gravado (`TEXTOS_DE_ESPERA`: `MENSAGEM_VIGIA` com e sem emoji); quem mudar `MENSAGEM_VIGIA` deixa de reconhecer os avisos antigos (só importa por até 2 h na varredura, `IDADE_MAXIMA`, e 72 h na retomada, `RETOMADA_MAXIMA`).

## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md): follow-up e vigia do silêncio respeitam a liberação do agente (`followup.py`, `vigia.py`, #147) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md): o "nunca emoji" do perfil vale também no follow-up e no vigia (`perfis`, #180) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [009-nao-perder-lead](../specs/009-nao-perder-lead/prd.md): retorno automático da IA (`RetornarIA`, cron `retorno_ia`), `avisar_sem_transferir`, motivos fechados de `chamar_vendedor` e prazo `retorno_ia_minutos` (#218 a #224) ([tech-spec](../specs/009-nao-perder-lead/tech-spec.md)).
- [029-conversa-certa](../specs/029-conversa-certa/prd.md): motivo `consulta_falhou` (nova tentativa da consulta e passagem ao vendedor quando falha duas vezes) em `handoff.py` e `domain/transferencia.py` (SCRUM-141) ([tech-spec](../specs/029-conversa-certa/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md): trava renovada, `RecuperarTurno` (nova tentativa e depois o vendedor), varredura de mensagens sem resposta, motivos `midia_nao_suportada` e `turno_falhou` em `handoff.py` ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [032-retorno-ia-opcoes](../specs/032-retorno-ia-opcoes/prd.md): opções A e B do retorno da IA (`retorno_apos_fala_vendedor`, `retorno_cliente_calado`, `retorno_calado_minutos`), janela de 12 h, `decidir_retorno` e o retorno `CALADO` com a retomada do `RedatorFollowupLLM` (SCRUM-186, SCRUM-187, SCRUM-188) ([tech-spec](../specs/032-retorno-ia-opcoes/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md): `RedatorFollowupLLM` lê as regras da equipe da loja e as põe no prompt do follow-up e da retomada do retorno da IA.
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md): motivo `ia_fora_do_horario` e `observacoes_llm=False` em `avisar_sem_transferir`, varredura que ignora a mensagem calada pelo horário, retorno da IA, vigia e follow-up calados fora do horário ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md): `Vigia`, `EnviarFollowups` e `RetornarIA` gravam a versão do perfil de atendimento que valia em cada saída (`MensagemSaida.perfil_versao_id`); o `EnviarFollowups` lê a voz uma vez por envio e o `RetornarIA` ganhou `perfis_ativos` opcional ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md): quem assume vem do login (vendedor: ele mesmo; gerente: um vendedor com 0% criado na primeira vez, fora do rodízio da distribuição); `CasosHandoff` não mudou ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [047-conversas-atendente](../specs/047-conversas-atendente/prd.md): `leads.vendedor_atribuido_em` (gatilho da migration 0032) alimenta o selo "Nova" de quem recebe a conversa; o código de handoff não mudou ([tech-spec](../specs/047-conversas-atendente/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md) — nenhuma mudança de código aqui: o retorno da IA continua lendo `perfil_loja.horarios` por `obter_perfil`, mas com a migration 0033 o mapa das lojas convertidas passa a ser o formato canônico que o `HorarioFuncionamento` lê, então `loja_aberta` e `frase_retorno` deixam de tratar essas lojas como "sem horário" ([config-loja.md](config-loja.md#horário-da-loja-em-grade-spec-053)) ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [057-simulador-fora-do-painel](../specs/057-simulador-fora-do-painel/prd.md): `NotificarVendedorNoHandoff` sai cedo para conversa de teste (sem distribuir, sem `DonoMudou`, sem WhatsApp) ([tech-spec](../specs/057-simulador-fora-do-painel/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md): aviso `visita_marcada` sem transferir e o lembrete da visita (`EnviarLembretesVisita`, cron `lembrete_visita`) (tarefa EQ-559, subtarefas EQ-561 e EQ-563) ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
- [080-fora-de-celular](../specs/080-fora-de-celular/prd.md): motivo `fora_de_celular` no resumo (`texto_do_pedido_fora_de_celular`) e o aviso sem transferir no meio da venda (tarefa EQ-627) ([tech-spec](../specs/080-fora-de-celular/tech-spec.md)).
- [075-memoria-da-pessoa](../specs/075-memoria-da-pessoa/prd.md): "Sobre o cliente" no `ResumoHandoff`, no aviso ao vendedor e no contexto do follow-up (tarefa EQ-484, subtarefa EQ-577) ([tech-spec](../specs/075-memoria-da-pessoa/tech-spec.md)).
