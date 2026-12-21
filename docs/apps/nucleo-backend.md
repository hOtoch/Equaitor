# Núcleo do backend (API, composição, fila, worker, banco)

> Código: `backend/app/main.py`, `backend/app/infra/` (`composicao.py`, `dependencias.py`, `fila.py`, `worker.py`, `settings.py`, `seed.py` + `seed_data/`, `relogio.py`, `llm.py`, `mercadophone.py`), `backend/app/adapters/outbound/cripto/` (cofre Fernet, ver [estoque-erp.md](estoque-erp.md)), `backend/app/adapters/outbound/db/` (repositórios e sessão; `credencial_erp.py` pertence a [estoque-erp.md](estoque-erp.md) e `cadastro_erp.py` (e, em `infra/`, `cadastro_erp.py` e `sugestao_cadastro.py`) a [cadastro-erp.md](cadastro-erp.md); `onboarding.py` e `simulador.py` pertencem a [onboarding.md](onboarding.md) e [simulador.md](simulador.md), e `perfil_atendimento.py` a [perfil-atendimento.md](perfil-atendimento.md); `qualidade_{fonte,gravacao,consulta}.py` e `infra/ganchos/qualidade.py` a [qualidade-ia.md](qualidade-ia.md); `apontamentos.py`, `regras_equipe.py`, `leitor_regras_equipe.py` e `mensagens_apontaveis.py` a [apontamentos.md](apontamentos.md) e `vistos.py` a [painel-api.md](painel-api.md); `horario_ia.py`, `horario_ia_eventos.py` e `retomada_horario.py` a [horario-ia.md](horario-ia.md); `eval_curadoria.py` e, em `infra/`, `eval_rodada.py` e `fila_eval.py` a [curadoria-eval.md](curadoria-eval.md)), `backend/app/adapters/inbound/health.py`, `backend/migrations/`, `backend/scripts/{amostrar_fila,analisar_carga,checar_contagem}.py`

## Visão geral (para quem não é técnico)

Pense no sistema como uma **loja com um balcão e uma cozinha**:

- O **balcão** é a **API** (`main.py`). Ela recebe tudo o que chega de fora: a mensagem do cliente no WhatsApp ou no chat web, um clique do vendedor no painel, um login. O balcão é rápido e não "pensa": anota o pedido e responde logo.
- A **cozinha** é o **worker** (`worker.py`). É um processo separado que pega os pedidos anotados e prepara a resposta: chama o agente de IA, consulta o estoque, grava a conversa, manda a mensagem de volta. Ele também tem **tarefas com horário** (como um relógio de parede na cozinha): a cada 5 minutos manda follow-up aos clientes que sumiram e sincroniza o estoque com o ERP, e **a cada minuto** devolve à IA a conversa em que o vendedor não respondeu no prazo.
- A **fila** (`fila.py`, Redis) é o **quadro de comandas** entre o balcão e a cozinha. Ela tem uma esperteza: se o cliente manda 4 mensagens picadas em 10 segundos ("oi", "tem iphone", "128", "preto"), a cozinha espera o cliente "calar" por alguns segundos e responde **uma vez só**, e nunca dois cozinheiros trabalham na mesma conversa ao mesmo tempo.
- O **banco de dados** (Postgres) é o **caderno** onde tudo fica registrado. Cada "repositório" em `adapters/outbound/db/` é uma página especializada desse caderno (leads, mensagens, configuração da loja, follow-up...).
- A **composição** (`infra/composicao.py`) é o **gerente que monta o time**: decide qual funcionário real (adaptador) ocupa cada vaga (porta) — por exemplo "a vaga de mensageiro do WhatsApp é ocupada pela Evolution API", "a vaga de cérebro é ocupada pelo Claude". Nos testes, o gerente escala funcionários de mentira (fakes) para as mesmas vagas, de graça.
- O **seed** cria a **Loja Demo** (com preços, taxas, tabela de troca, estoque e vendedores prontos) para qualquer pessoa conseguir ver o sistema funcionando em minutos.

Fluxo resumido de uma mensagem: cliente escreve → API grava e agenda → (espera a janela de debounce) → worker acorda, pega a "trava" da conversa, roda o agente → resposta sai pelo canal e o painel é avisado em tempo real.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Criar o app FastAPI, CORS, handlers de erro, OpenAPI, montar os routers | `backend/app/main.py` |
| Ler configuração do ambiente/`.env` (tipada, com padrões) | `backend/app/infra/settings.py` |
| Dizer **qual adaptador implementa cada porta** e montar os casos de uso (composition root) | `backend/app/infra/composicao.py` |
| Entregar dependências às rotas (`Depends`): sessão do banco, casos de uso, Redis, sessão de login, autorização por loja | `backend/app/infra/dependencias.py` |
| Fila de debounce por conversa, trava distribuída, contador de descartes (arq + Redis) | `backend/app/infra/fila.py` |
| Processo worker: jobs `processar_conversa`, `vigia` e `executar_rodada_eval` + crons (follow-up, retorno da IA, sincronização do ERP, limpeza de rastros e varredura das mensagens sem resposta) | `backend/app/infra/worker.py` |
| Fábricas de clientes externos (LLM, Mercado Phone) | `backend/app/infra/llm.py`, `backend/app/infra/mercadophone.py` |
| Relógios reais (monotônico e de parede) | `backend/app/infra/relogio.py` |
| Dados de demonstração (loja demo + login demo) | `backend/app/infra/seed.py`, `backend/app/infra/seed_data/` |
| Persistência SQL: engine, sessão, repositórios, modelos | `backend/app/adapters/outbound/db/` |
| Endpoint de saúde | `backend/app/adapters/inbound/health.py` |
| Versionar o schema (Alembic) | `backend/migrations/`, `backend/alembic.ini` |
| Diagnóstico de fila/carga | `backend/scripts/{amostrar_fila,analisar_carga,checar_contagem}.py` |

## Arquivos (tabela: arquivo → papel)

### API e infraestrutura

| Arquivo | Papel |
|---|---|
| `backend/app/main.py` | Instancia `FastAPI(title="Agente de Atendimento Mobile")`, adiciona `CORSMiddleware`, chama `registrar_handlers` e `registrar_openapi`, inclui 30 routers (os 14 antigos, mais `onboarding_router`, `simulador_router`, `fotos_router` e `perfil_atendimento_router`, este logo depois do `painel_router`, e, logo depois do `auth_router`, `admin_router`, `admin_operacao_router` e `qualidade_router`; na M26 o `equipe_router` da M25 virou os dois routers `admin*`; na M43, `apontamentos_admin_router` e `apontamentos_router`, logo depois do `qualidade_router`; na M44, o `horario_ia_router`, logo depois do `followup_router`; na spec 036, o `eval_admin_router`, logo depois do `apontamentos_admin_router`; na spec 044, o `ia_loja_router`, logo depois do `horario_ia_router`; na spec 049, o `cadastro_erp_router`, logo depois do `conexao_erp_router`; na spec 046, o `acessos_router`, logo depois do `admin_router`; na spec 047, o `painel_visto_router`, o `router_visto` de `painel.py`, logo depois do `painel_router`; na spec 053, o `horario_loja_router`, logo depois do `horario_ia_router`). **Não há `lifespan`** (ver Pegadinhas). |
| `backend/app/adapters/inbound/health.py` | `GET /health` → `{"status": "ok", "versao": ...}`. Sem checar banco nem Redis. |
| `backend/app/infra/settings.py` | Classe `Settings` (pydantic-settings) + `get_settings()` com `lru_cache`. Lê `../.env` e `.env`. |
| `backend/app/infra/composicao.py` (609 linhas) | Composition root: `montar_*` (recebem a sessão/dependências já prontas) e `criar_*` (constroem tudo a partir de `Settings`/Redis). `montar_redator_followup` (M42) monta o `RedatorFollowupLLM` e é usado pelo follow-up e pela retomada do retorno da IA. |
| `backend/app/infra/dependencias.py` (745 linhas) | Providers do FastAPI (`get_*`), sessão por requisição (`get_session`), `get_lojas_antes_do_stream` (sessão fechada antes de um stream SSE), autenticação (`sessao_atual`, `loja_autorizada`, `loja_autorizada_equipe`, `loja_autorizada_equipe_admin_altera`, `loja_autorizada_admin_altera`, `admin_autorizada`, `get_usuarios_da_autorizacao`), `get_casos_acessos`, `get_casos_config` (liga o gancho que desativa o login do vendedor removido) e `get_abrir_sessao` (sessões curtas fora do ciclo da requisição, usadas pelo filtro do SSE do painel), `get_consultar_depuracao` (monta o `ConsultarDepuracao` do Simulador; o adaptador `_PainelDepuracao` delega a `CasosPainel` e `RepositorioPainelSql`, ver [simulador.md](simulador.md)). |
| `backend/app/infra/fila.py` | `AgendadorArq`, `TravaRedis`, `DescartesRedis`, `RelogioParede`, constante `FUNCAO_PROCESSAR`. Docstring de topo explica a decisão sobre `_job_id`/`_defer_by`. |
| `backend/app/infra/worker.py` | `WorkerSettings` do arq, `iniciar`/`encerrar`, `processar_conversa`, `followup_cron`, `retorno_ia_cron` (M21: devolve a conversa à IA quando o vendedor não responde; M42: também retoma o cliente calado; executor em `infra/ganchos/retorno_ia.py`), `varredura_sem_resposta_cron` (spec 031: mensagem do cliente sem resposta há 5 min; executor em `composicao.criar_varredura_sem_resposta`), `retomada_horario_cron` (spec 034: na abertura do horário da IA, responde as conversas caladas; executor em `composicao.criar_retomada_horario`, ver [horario-ia.md](horario-ia.md)), `sincronizar_erp_cron`, `sugerir_cadastro_erp_cron` (spec 042, [cadastro-erp.md](cadastro-erp.md)), (e `vigia_job`/`limpar_rastros_cron`, do M13) e `analisar_qualidade_cron` (M25: análise diária da qualidade da IA; executor em `infra/ganchos/qualidade.py`, ver [qualidade-ia.md](qualidade-ia.md)).; `lembrete_visita_cron` (spec 073: lembrete das visitas à loja, a cada minuto) |
| `backend/app/infra/perfil_atendimento.py` | Só `ConsultaPerfilSql` (o onboarding pergunta se a loja tem versão do perfil; ver [perfil-atendimento.md](perfil-atendimento.md)). Desde a spec 045 não há fila, job nem varredura do perfil (saíram `FilaTesteArq`, `FilaTesteAposCommit` e os executores) e `infra/teste_perfil.py` foi removido. |
| `backend/app/infra/llm.py` | `criar_llm(settings)`: escolhe `LLMSimulado` / `OpenAIAdapter` / `AnthropicAdapter` / `_LLMSemChave`. |
| `backend/app/infra/mercadophone.py` | `ClientesMercadoPhonePorLoja` (um cliente do ERP por loja: lê a chave cifrada da loja a cada uso, cache por loja + hash), `FontesErpMercadoPhone`, `clientes_por_loja(fabrica_sessao)`. Sem chave (ou sem chave mestra) o cliente é `None`. Ver [estoque-erp.md](estoque-erp.md). |
| `backend/app/infra/relogio.py` | `RelogioSistema` (monotônico, `RelogioPort`) e `RelogioParedeSistema` (UTC, `RelogioParedePort`). |
| `backend/app/infra/seed.py` | CLI `python -m app.infra.seed`; `LOJA_DEMO_ID`, `EMAIL_DEMO`, `semear()`. A loja demo é sempre `situacao_agente = liberado` (cria e corrige a cada execução). |
| `backend/app/infra/situacao_lojas.py`, `backend/app/infra/simulador.py` | `SituacaoLojasPorFabrica` (situação da loja com sessão curta por consulta) e `PREFIXO_SIMULADOR` (prefixo das sessões do simulador no Redis). Documentados em [onboarding.md](onboarding.md). |
| `backend/app/infra/seed_data/*.py` | Dados da loja demo: `perfil`, `preco`, `pagamento`, `taxas`, `troca`, `estoque`, `vendedores`. |

### Repositórios SQL (`backend/app/adapters/outbound/db/`)

| Arquivo | Classes | O que faz |
|---|---|---|
| `session.py` | `criar_engine`, `criar_session_factory`, `unidade_de_trabalho` | Engine async (`pool_pre_ping=True`), `async_sessionmaker(expire_on_commit=False)`, context manager commit/rollback (hoje só usado em testes/scripts). |
| `models.py` | `Base` + 17 tabelas (mais `onboarding_lojas`, `rastro_turno`, `fotos_estoque` e `perfis_atendimento` nas migrations 0010 a 0013, e `qualidade_dias`, `qualidade_conversas` e `qualidade_violacoes` na 0016, `credencial_erp` na 0020, `troca_loja` na 0021, `apontamentos` e `regras_equipe` na 0024, `horario_ia` na 0025 e `eval_rodadas`, `eval_itens`, `eval_marcacoes` e `eval_decisoes_caso` na 0026 (as `Eval*Row`) na 0027, 4 colunas novas em `conexao_erp` (taxas do ERP) na 0028, `lojas.ia_pausada`; e, na 0029, `cadastro_erp_regras` e `cadastro_erp_pendentes` (`CadastroErpRegrasRow`, `CadastroErpPendenteRow`) mais `ultimo_bom_importados` e `ultimo_bom_em` em `conexao_erp`; na 0030, `perfis_atendimento` ganhou `enviado_por`, `aceite_em` e `aceite_texto` (`tentativas_teste` e `conta_no_limite` ficaram sem uso) e `mensagens` ganhou `perfil_versao_id`; na 0031, `usuarios` ganhou `papel`, `vendedor_id` e `nome`; na 0032, `LeadVisto` (`leads_vistos`) e `leads.vendedor_atribuido_em`; na 0033, `PerfilLojaRow.horario_observacao`; `usuarios` ganhou `equipe`) | Modelos SQLAlchemy 2.x, com `NAMING_CONVENTION` para índices/constraints. Schema detalhado em [../database.md](../database.md). |
| `repositorios.py` | `MensagemRepositorio` | `inserir_se_nova(...)`: `INSERT ... ON CONFLICT DO NOTHING` em `(canal, id_externo)`; devolve `False` se a mensagem já existia (idempotência de webhook). `autor` padrão: `cliente` na entrada, `ia` na saída. |
| `conversas.py` | `RepositorioConversasSql` | Porta de entrada: `obter_ou_criar(loja, canal, contato)` (lead + conversa, corrida resolvida com `ON CONFLICT`), `registrar_entrada`, `registrar_saida_vendedor` (mensagem digitada no celular da loja), `definir_nome_se_vazio`. Commita a cada método. |
| `processamento.py` | `RepositorioProcessamentoSql`, `RegistroEventosSql` | O que o orquestrador do agente usa: `obter_conversa`, `entradas_novas` (cursor `(criado_em, id)`), `atualizar_etapa`, `salvar_transcricao` (áudio), `registrar_saida`; eventos de auditoria. Commita a cada método. |
| `transcricao.py` | `RepositorioTranscricaoSql` | Histórico do LLM guardado **dentro de `eventos`** (`tipo="llm_mensagem"` e `"llm_cursor"`, `conversa_id` no payload JSONB). Só INSERT. Ver formato na docstring do arquivo. |
| `atendimento.py` | `RepositorioAtendimentoSql` | Estado/ficha do atendimento: `obter` (última versão) e `salvar` (insere `versao+1`, histórico preservado). |
| `painel.py` | `RepositorioPainelSql` | Leituras do painel (leads com ficha mais recente via `DISTINCT ON`, mensagens, eventos até `LIMITE_EVENTOS=200`) e gravações com evento de auditoria: `mover_etapa`, `definir_dono`, `registrar_evento`, `registrar_mensagem_vendedor`, `apagar_lead`; desde a spec 047 a consulta dos leads traz `vendedor_atribuido_em` e a mensagem mais recente (`max(mensagens.criado_em)`). |
| `vistos.py` | `VistosLeadSql` | Visto por login e dados da pendência (spec 047): `marcar_visto` (upsert com `GREATEST`, `commit` próprio) e `dados_de_pendencia` (uma consulta por tipo de dado, por loja). Montado em `montar_casos_painel`. |
| `config.py` | `RepositorioLojasSql`, `RepositorioConfigLojaSql`, `RepositorioHorarioLojaSql` (spec 053), `RepositorioEstoqueLocalSql`, `RepositorioMapeamentoSkuSql`, `LeitorVendedoresSql`, `RepositorioVendedoresSql` | Configuração da loja (perfil, preço, pagamento, taxas, tabela de troca), estoque local, mapeamento de SKU e vendedores. Só `flush`: **quem chama commita**. |
| `followup.py` | `RepositorioConfigFollowupSql`, `RepositorioFollowupSql`, `RegistroTentativasSql` | Config por loja, candidatos a follow-up (subqueries correlacionadas sobre a última mensagem) e registro de tentativa como evento `followup`. |
| `distribuicao.py` | `AtribuicoesLeadSql` | Distribuição de leads: `travar_loja` (`pg_advisory_xact_lock` por loja), `contar_por_vendedor`, `atribuir`. |
| `conexao_erp.py` | `RepositorioConexaoErpSql` | Uma linha por loja em `conexao_erp`: `obter`, `salvar` (upsert), `registrar_sincronizacao`, `registrar_taxas` (spec 038), `listar_ativas`. |
| `credencial_erp.py` | `RepositorioCredencialErpSql` | Uma linha por loja em `credencial_erp` (chave do Mercado Phone cifrada): `obter` (decifra), `estado` (sem decifrar), `salvar` (upsert), `remover`; só `flush`. Detalhes em [estoque-erp.md](estoque-erp.md). |
| `vinculo_erp.py` | `VinculosErpLeadSql` | `leads.erp_cliente_id` / `erp_orcamento_id`: `obter` e `gravar`. |
| `onboarding.py` | `RepositorioOnboardingSql`, `SituacaoLojasSql` | Respostas do onboarding (upsert em `onboarding_lojas`), situação do agente e data de envio em `lojas`; listagem e busca por e-mail do dono para o comando `liberar_loja`. Ver [onboarding.md](onboarding.md). |
| `metricas.py` | `LeitorMetricasSql`, `LeitorHorarioLojaSql` | SQL puro (`text`) agregando `eventos`/`leads`/`mensagens`; recorte por dia no fuso `America/Sao_Paulo`; p95 com `percentile_cont`. Desde a spec 053, `atividade_ia` traz as respostas da IA do período (com a última mensagem do cliente antes de cada uma) para o ganho fora do horário, e `LeitorHorarioLojaSql` lê só `perfil_loja.horarios`. |

### Migrations e scripts

| Arquivo | Papel |
|---|---|
| `backend/alembic.ini` | `script_location = %(here)s/migrations`; sem URL fixa. |
| `backend/migrations/env.py` | Alembic async; `target_metadata = Base.metadata`, `compare_type=True`; URL vem de `sqlalchemy.url` ou de `get_settings().database_url`. |
| `backend/migrations/versions/0001..0033_*.py` | Trinta e três revisões lineares (ver tabela em "Migrations"). |
| `backend/scripts/amostrar_fila.py` | Amostra a fila arq no Redis e as mensagens no banco a cada segundo em CSV. |
| `backend/scripts/analisar_carga.py` | Cruza saída do k6, log da Evolution falsa e CSV da fila e resume o teste de carga. |
| `backend/scripts/checar_contagem.py` | Confere o que o k6 enviou contra o banco (perdidas, duplicadas, inesperadas) e, desde a spec 031, `checar_respostas` (função pura): toda mensagem do cliente tem uma saída ou um evento `handoff` gravado na mesma hora ou depois, e cada lead tem uma conversa só. Testado em `backend/tests/unit/scripts/test_checar_contagem.py`. |

## Entidades e dados

Este módulo não define regras de negócio; ele **persiste** as entidades do domínio. As 17 tabelas (`lojas`, `vendedores`, `leads`, `conversas`, `mensagens`, `fichas`, `eventos`, `perfil_loja`, `regras_preco`, `pagamento_loja`, `taxas`, `tabela_troca`, `estoque_local`, `mapeamento_sku`, `config_followup`, `conexao_erp`, `usuarios`) estão descritas em [../database.md](../database.md). Pontos de projeto que nascem aqui:

- **Multi-loja**: `loja_id` em todas as tabelas de negócio; todo repositório filtra por ele.
- **Tabela `eventos` como "caixa de ferramentas"**: guarda auditoria (`etapa_mudou`, `dono_mudou`), tentativas de follow-up (`followup`) e a **transcrição do LLM** (`llm_mensagem`, `llm_cursor`) sem migration própria.
- **Fichas versionadas**: cada `salvar` do estado cria uma linha nova (`versao+1`, `UNIQUE(lead_id, versao)`).
- **Idempotência**: `UNIQUE(canal, id_externo)` em `mensagens` + `ON CONFLICT DO NOTHING`.
- **Chaves de Redis** (não são tabelas): `ultima_mensagem:{conversa}` (24 h), `trava:{conversa}` (TTL `FILA_TRAVA_TTL_S`, renovada a cada `FILA_TRAVA_RENOVACAO_S`), `descartes:{conversa}` (1 h), além das chaves internas do arq (`arq:queue`, `arq:in-progress:*`).

## Interfaces

### Routers incluídos em `main.py` (ordem real)

| Router | Origem | Escopo |
|---|---|---|
| `health_router` | `adapters/inbound/health.py` | `GET /health` |
| `auth_router` | `adapters/inbound/http/auth.py` | login/logout/sessão ([auth.md](auth.md)) |
| `admin_router` | `http/admin.py` | `GET /admin/lojas`, só admin geral ([auth.md](auth.md)) |
| `admin_operacao_router` | `http/admin_operacao.py` | `/admin/lojas/...` (criar loja, liberar, suspender, redefinir senha, ver e derrubar o perfil em uso), só admin ([onboarding.md](onboarding.md)) |
| `qualidade_router` | `http/qualidade.py` | `/admin/qualidade/*`, só admin ([qualidade-ia.md](qualidade-ia.md)) |
| `eval_admin_router` | `http/eval_admin.py` | `/admin/eval/*` (rodar, ver, marcar, decidir e exportar a curadoria do eval), só admin ([curadoria-eval.md](curadoria-eval.md)); registrado depois do `apontamentos_admin_router` |
| `apontamentos_admin_router` | `http/apontamentos_admin.py` | `/admin/apontamentos*` e `/admin/lojas/{id}/regras-equipe*`, só admin ([apontamentos.md](apontamentos.md)) |
| `apontamentos_router` | `http/apontamentos.py` | `/lojas/{id}/apontamentos*` e `/lojas/{id}/regras-equipe`, só o login da loja escreve ([apontamentos.md](apontamentos.md)) |
| `config_router` | `http/config.py` | configuração da loja ([config-loja.md](config-loja.md)) |
| `followup_router` | `http/followup.py` | follow-up ([atendimento-handoff.md](atendimento-handoff.md)) |
| `fotos_router` | `http/fotos.py` | fotos do estoque (M13; ainda sem documento próprio) |
| `conexao_erp_router`, `vendedores_erp_router` | `http/conexao_erp.py`, `http/vendedores_erp.py` | ERP ([estoque-erp.md](estoque-erp.md)) |
| `cadastro_erp_router` | `http/cadastro_erp.py` | telas do cadastro do ERP: `/lojas/{id}/cadastro-erp*` ([cadastro-erp.md](cadastro-erp.md)) |
| `importacao_router`, `importacao_loja_router` | `http/importacao.py` | modelos e importação xlsx |
| `onboarding_router` | `http/onboarding.py` | onboarding guiado: `/lojas/{id}/onboarding*` ([onboarding.md](onboarding.md)) |
| `simulador_router` | `http/simulador.py` | `POST /lojas/{id}/simulador/sessoes` ([onboarding.md](onboarding.md)) e `GET .../sessoes/{sessao}/depuracao` ([simulador.md](simulador.md)) |
| `webchat_router` | `http/webchat.py` | chat web do Simulador, autenticado, sob `/lojas/{id}/simulador` ([canais.md](canais.md)) |
| `painel_router` | `http/painel.py` (inclui o SSE) | kanban, inbox ([painel-api.md](painel-api.md)) |
| `painel_visto_router` | `http/painel.py` (`router_visto`) | só `POST /leads/{lead_id}/visto`, com a guarda que o admin geral também passa (spec 047) |
| `metricas_router` | `http/metricas.py` | desempenho do agente |
| `midias_router` | `http/midias.py` | servir mídias |
| `whatsapp_router`, `whatsapp_loja_router` | `http/whatsapp.py` | webhook da Evolution e conexão por loja |

O **Instagram não é montado** (só existe `adapters/inbound/instagram/normalizar.py` e o adaptador de saída): ver [../instagram.md](../instagram.md).

### Middlewares e handlers

- `CORSMiddleware`: `allow_origins=get_settings().origens_cors` (lida **na importação** do módulo), `allow_credentials=True`, métodos e headers `*`. Com cookie de sessão, a origem precisa ser exata (sem `*`).
- `registrar_handlers(app)` (`http/erros.py`): traduz `ErrosDeValidacao`, `RequestValidationError` (sem devolver o `input`), `CredenciaisInvalidas` (401), `MuitasTentativas` (429), etc.
- `registrar_openapi(app)`: personaliza o OpenAPI exportado para gerar o cliente TypeScript.

### Portas → adaptadores (quem implementa o quê, e como é escolhido)

| Porta (Protocol) | Definida em | Adaptador real | Como é escolhido (arquivo) |
|---|---|---|---|
| `LLMPort` | `application/llm.py` | `AnthropicAdapter` / `OpenAIAdapter` / `LLMSimulado` / `_LLMSemChave` | `infra/llm.py:criar_llm`: `LLM_FAKE_LATENCIA_MS` definido → simulado (precedência total); `LLM_PROVIDER=openai` → OpenAI; senão Anthropic; sem chave → `_LLMSemChave` (falha só ao usar) |
| `CanalPort` (webchat) | `application/canal.py` | `WebChatAdapter(barramento)` | `composicao._criar_canais` / `montar_casos_painel`; chave `Canal.WEBCHAT` |
| `CanalPort` (WhatsApp) | `application/canal.py` | `EvolutionAdapter(gateway, registro, armazenamento, base_midia)` | `criar_canal_whatsapp`; chave `Canal.WHATSAPP` |
| `WhatsAppGateway` | `application/whatsapp.py` | `EvolutionGateway` (httpx) | `criar_gateway_whatsapp(settings)` |
| `RegistroEnviadas` | `application/whatsapp.py` | `RegistroEnviadasRedis` | `composicao` e `dependencias.get_registro_enviadas` |
| `BarramentoMensagens` | `application/canal.py` | `BarramentoRedis` (pub/sub entre processos) | `dependencias.get_barramento`; no worker, criado em `criar_processador` |
| `PublicadorPainel` | `application/painel/publicador.py` | `PublicadorPainelBarramento`; `PublicadorPainelNulo` quando não há painel | `composicao` |
| `AgendadorConversas` / `TravaConversa` | `application/agendamento.py` | `AgendadorArq` / `TravaRedis` (em memória nos testes) | `composicao.criar_agendador`; `worker.iniciar` |
| `ContadorDescartes` | `application/agente/descartes.py` | `DescartesRedis` | `composicao.criar_processador` |
| `RelogioPort` / `RelogioParedePort` | `application/relogio.py` | `RelogioSistema` / `RelogioParedeSistema` (`RelogioFalso`/`RelogioParedeFalso` nos testes) | `montar_processar_conversa` |
| `EstoquePort` | `application/estoque.py` | `PlanilhaAdapter(FonteEstoqueLocalSql)` → `EstoqueResiliente` → `EstoqueConferidoAoVivo` | `montar_estoque_do_agente` |
| `FonteEstoqueErp` / `FontesErpPorLoja` | `application/estoque_erp.py` | `FonteEstoqueMercadoPhone` / `FontesErpMercadoPhone` (chave da loja) | `criar_sincronizador_erp`, `dependencias.get_fontes_erp` |
| `CofreSegredos` / `RepositorioCredencialErp` | `application/config/credencial_erp.py` | `CofreFernet` / `RepositorioCredencialErpSql` | `dependencias.get_cofre_segredos`, `get_gerenciar_credencial_erp`, `infra/mercadophone.py` |
| `PedidoPort` | `application/pedido_erp.py` | `PedidoMercadoPhone` (cliente da loja; loja sem chave falha tipada) | `criar_pedido_erp` |
| `LeitorVendedoresErp` | `application/config/vendedores_erp.py` | `LeitorVendedoresMercadoPhone`; `...NaoConfigurado` quando a loja não tem chave | `dependencias.get_leitor_vendedores_erp` (por `loja_id`) |
| `STTPort` / TTS | `application/audio_entrada.py`, `audio_saida.py` | `STTOpenAI`, `TTSOpenAI` | `criar_transcritor`; `criar_resposta_em_audio` (`None` sem `OPENAI_API_KEY`) |
| `ArmazenamentoMidia` | `application/midia.py` | `ArmazenamentoMidiaDisco(MIDIA_DIR)` | `composicao` e `dependencias` |
| `GeradorModelo` / leitor xlsx | `application/importacao/portas.py` | `GeradorModeloXlsx`, `LeitorXlsx` | `dependencias` |
| Repositórios (config, painel, conversas, followup, métricas, ERP, usuários) | `application/...` | `Repositorio*Sql` / `LeitorMetricasSql` / `AtribuicoesLeadSql` / `VinculosErpLeadSql` | `composicao.montar_*` e `dependencias.get_*` |
| Perfil de atendimento: `RepositorioPerfis`, `LeitorPerfilAtivo` | `application/perfil_atendimento/portas.py` | `RepositorioPerfisSql`, `LeitorPerfilAtivoPorFabrica` | `composicao.criar_processador` (leitor; o mesmo leitor vai ao vigia, ao follow-up e ao retorno da IA); `dependencias.get_casos_perfil_dono` |
| Onboarding: `RepositorioOnboarding`, `SituacaoLojas`, `SessoesSimulador`, `ConexaoWhatsapp`, `ChecklistLoja` | `application/onboarding/portas.py` | `RepositorioOnboardingSql`, `SituacaoLojasSql` / `SituacaoLojasPorFabrica`, `SessoesSimuladorRedis`, `ConexaoWhatsappGateway`, `CasosDeUsoConfig` | `composicao.montar_casos_onboarding`, `montar_guarda`; `dependencias.get_casos_onboarding`, `get_sessoes_simulador` |
| Auth: `HasherSenha`, `Sessoes`, `LimiteTentativas`, `RepositorioUsuarios`, `VerificadorHumano` | `application/auth/portas.py` | `HasherSenhaArgon2`, `SessoesRedis`, `LimiteTentativasRedis`, `RepositorioUsuariosSql`, `TurnstileCloudflare` (só com `TURNSTILE_SECRET`) | `dependencias` |

```mermaid
graph LR
    subgraph Aplicacao["application (portas)"]
        LLM[LLMPort]
        CAN[CanalPort]
        EST[EstoquePort]
        AGE[AgendadorConversas / TravaConversa]
        BAR[BarramentoMensagens]
        PED[PedidoPort / FonteEstoqueErp]
        REP["Repositorios (Protocol)"]
        REL[RelogioPort]
    end
    subgraph Composicao["infra/composicao.py + dependencias.py"]
        COMP["montar_* / criar_* / get_*"]
    end
    subgraph Real["Adaptadores reais"]
        ANT[AnthropicAdapter / OpenAIAdapter]
        EVO[EvolutionAdapter + WebChatAdapter]
        PLA["PlanilhaAdapter -> Resiliente -> AoVivo"]
        ARQ[AgendadorArq + TravaRedis]
        RED[BarramentoRedis]
        MP[MercadoPhone MCP]
        SQL["Repositorio*Sql (Postgres)"]
        RS[RelogioSistema]
    end
    COMP --> LLM
    COMP --> CAN
    COMP --> EST
    COMP --> AGE
    COMP --> BAR
    COMP --> PED
    COMP --> REP
    COMP --> REL
    LLM -.-> ANT
    CAN -.-> EVO
    EST -.-> PLA
    AGE -.-> ARQ
    BAR -.-> RED
    PED -.-> MP
    REP -.-> SQL
    REL -.-> RS
```

## Fluxos principais

### Ciclo de vida da API

Não há `lifespan`: o app "sobe" apenas importando `app.main`. Tudo o que é caro é criado **sob demanda e cacheado** com `lru_cache`.

```mermaid
sequenceDiagram
    participant U as uvicorn
    participant M as app.main
    participant S as get_settings (lru_cache)
    participant D as dependencias
    participant R as Rota
    U->>M: import app.main
    M->>S: Settings() le env + ../.env
    M->>M: CORS, handlers, OpenAPI, 30 routers
    Note over U,M: sem lifespan: nada conecta no startup
    R->>D: Depends(get_session)
    D->>D: _factory() cria engine+sessionmaker 1 vez
    D-->>R: AsyncSession por requisicao
    R->>R: caso de uso grava e chama session.commit()
    Note over D: erro na rota -> rollback e re-raise
    R->>D: Depends(get_agendar) -> _redis_arq() 1 vez
    D-->>R: AgendadorArq.agendar (so enfileira)
```

Convenção de sessão (`dependencias.get_session`): **uma sessão por requisição**; quem grava chama `await session.commit()` antes de responder; em exceção, `rollback` e re-raise. A engine, o `Redis`, o `ArqRedis` e o gateway da Evolution são singletons por processo (`@lru_cache`).

**Exceção: rotas SSE.** O escopo padrão de uma dependência com `yield` é "request": o FastAPI só fecha a sessão (e devolve a conexão ao pool) quando a resposta termina, e um stream SSE só termina quando a aba fecha. Por isso `GET /lojas/{loja}/eventos` usa `get_lojas_antes_do_stream` (`dependencias.py`), que depende de `get_session` com `Depends(..., scope="function")`: a sessão fecha quando a função da rota retorna (com o `StreamingResponse` já criado), antes de o stream começar. O mesmo vale para `get_usuarios_da_autorizacao` (a conferência do admin em `loja_autorizada`), que também roda antes do stream. O stream só fala com o Redis; o banco é usado apenas na checagem inicial `lojas.existe` (e o filtro do SSE (de todo papel desde a spec 057) abre uma sessão curta por evento com `get_abrir_sessao`, que a fecha logo, sem segurar conexão com o stream aberto). O stream do chat do Simulador (`GET /lojas/{loja}/simulador/sessoes/{sessao}/stream`) nem isso: só confere login e sessão do simulador, ambos no Redis.

### Autorização por loja

`sessao_atual` lê o cookie `sessao`, consulta `SessoesRedis`, **renova o TTL** e devolve `SessaoAtual`; sem cookie/sessão válida levanta `SessaoInvalida` (401). `loja_autorizada`, `loja_autorizada_equipe` e `loja_autorizada_admin_altera` comparam a loja da URL com a da sessão (`LojaNaoAutorizada` → 403) e, desde a spec 046, o papel (a primeira e a terceira recusam o vendedor); a sessão do admin geral vem sem loja e só passa pela regra `decidir_acesso_loja` (lê sempre; escreve só nas rotas `admin_altera`). Desde a spec 047 há uma quarta, `loja_autorizada_equipe_admin_altera` (equipe da loja e o admin geral que também escreve), usada só pelo `router_visto` do painel. Todo router com `/lojas/{loja_id}` declara uma delas (um teste de varredura quebra se esquecerem ou se uma escrita nova ficar aberta ao admin). As rotas `/admin/*` usam `admin_autorizada`. Detalhes em [auth.md](auth.md).

### Mensagem do cliente: da API ao worker

```mermaid
sequenceDiagram
    participant C as Cliente
    participant API as API (webhook/webchat)
    participant DB as Postgres
    participant Q as Redis (arq)
    participant W as Worker
    participant AG as ProcessarConversa
    C->>API: mensagem
    API->>DB: obter_ou_criar lead+conversa, registrar_entrada (idempotente), commit
    API->>Q: agendar: SET ultima_mensagem + enqueue_job(conversa:ID:ts_ms, defer=janela)
    API-->>C: 200 rapido
    Q->>W: job processar_conversa apos FILA_JANELA_S
    W->>Q: pendente()? (ha mensagem mais nova? reagenda)
    W->>Q: trava SET NX PX (ocupada? reagenda +1s com id novo)
    W->>AG: ctx.processar(conversa_id) com sessao nova
    AG->>DB: le/grava ficha, transcricao, saida
    AG-->>C: resposta pelo canal (Evolution/webchat) + evento SSE ao painel
    W->>Q: liberar trava (Lua compare-and-delete) e concluir()
```

Decisões de `infra/fila.py` (resumidas da docstring do arquivo):

- O arq **não substitui** job adiado nem reaproveita `_job_id` enquanto o job roda; por isso o id é `conversa:{id}:{ts_ms}` (determinístico por conversa + última mensagem). Reenfileirar a mesma mensagem é ignorado (idempotência); mensagem nova cria job novo.
- O estado "última mensagem não processada" fica em `ultima_mensagem:{id}` (Redis), compartilhado entre API e workers. `concluir(ate)` só apaga a chave se o valor ainda for o processado (script Lua), então uma mensagem que chegou durante o processamento não se perde.
- `TravaRedis`: `SET NX PX` com token por posse, liberação por compare-and-delete em Lua; o token fica em memória do objeto (`_tokens`), então a mesma instância precisa adquirir e liberar. Desde a spec 031 também `renovar(conversa_id, ttl_s)`: compare-and-`pexpire` em Lua (`_LUA_RENOVAR`), devolve `False` se não for o dono ou se a trava venceu; o `ProcessarQuandoQuieto` a chama a cada 60 s enquanto o turno roda.
- `DescartesRedis`: conta respostas descartadas porque o cliente escreveu durante a geração (limite `FILA_MAX_DESCARTES`); chave expira em 1 h.
- Lógica "quando quieto" (`ProcessarQuandoQuieto`, em `application/agendamento.py`): `pendente` → se `decorrido < janela` reagenda; se não obtém trava reagenda +1 s (`nova_tentativa=True`); processa; libera; `concluir`.

### Ciclo de vida do worker

```mermaid
graph TD
    A["arq app.infra.worker.WorkerSettings"] --> B["on_startup: iniciar(ctx)"]
    B --> B1{"ctx tem 'processar'?"}
    B1 -- "nao (producao)" --> B2["criar_engine + session_factory + BarramentoRedis + criar_processador + criar_gancho_handoff + criar_recuperacao_turno"]
    B1 -- "sim (testes)" --> B3["usa o hook injetado, sem banco"]
    B2 --> B4["ctx.caso = ProcessarQuandoQuieto(AgendadorArq, TravaRedis, RelogioParede, processar, recuperacao)"]
    B3 --> B4
    B4 --> J["job processar_conversa(conversa_id)"]
    B4 --> C1["cron followup_automatico: minutos 0,5,...,55"]
    B4 --> C2["cron sincronizar_estoque_erp: minutos 0,5,...,55"]
    B4 --> C8["cron sugerir_cadastro_erp: minutos 0,5,...,55"]
    B4 --> C4["cron retorno_ia: a cada minuto"]
    B4 --> C6["cron varredura_sem_resposta: a cada minuto"]
    B4 --> C7["cron retomada_horario: a cada minuto"]
    B4 --> C9["cron lembrete_visita: a cada minuto"]
    B4 --> C5["cron analisar_qualidade: 07h UTC (04h Brasilia)"]
    B4 --> J3["job executar_rodada_eval(rodada_id): 1 por vez no processo"]
    B --> B5["marcar_interrompidas: rodada do eval rodando ou perdida na fila vira falhou"]
    C1 --> F["criar_followups na 1a rodada, 1 sessao por rodada"]
    C2 --> E["criar_sincronizador_erp: cada loja com a chave dela; loja sem chave e pulada"]
    C8 --> SC["sugestao_cadastro.criar_sugestao_cadastro_erp na 1a rodada: 1 sessao por rodada"]
    C4 --> R["ganchos.retorno_ia.criar_cron na 1a rodada: 1 sessao por conversa"]
    C6 --> VR["composicao.criar_varredura_sem_resposta na 1a rodada (com ctx.recuperacao do worker)"]
    C7 --> RH["composicao.criar_retomada_horario na 1a rodada: 1 sessao por acesso"]
    C9 --> LV["composicao.criar_lembretes_visita na 1a rodada: 1 sessao por rodada"]
    C5 --> Q["ganchos.qualidade.criar_rotina_diaria na 1a rodada: analisa ontem e limpa os 90 dias"]
    J --> Z["on_shutdown: encerrar() -> engine.dispose()"]
```

| Item do `WorkerSettings` | Valor | Observação |
|---|---|---|
| `functions` | `func(processar_conversa, name="processar_conversa", keep_result=0, timeout=300)` | Nome fixo `FUNCAO_PROCESSAR`, usado pelo `AgendadorArq` na API. |
| `functions` (eval) | `func(executar_rodada_eval, name="executar_rodada_eval", keep_result=0, timeout=3600, max_tries=1)` | Job sob demanda da curadoria do eval (spec 036): `ExecutarRodada` com `ExecutorEvalPasso` (LLM real, teto US$ 1,00, ~20 min), via `ctx["executar_rodada_eval"]` (padrão `composicao.criar_executar_rodada_eval`, repositório de sessão curta). Só executa rodada `na_fila`. Um por vez por processo (`ctx["semaforo_rodada_eval"]`); ocupado, volta à fila com id novo e 60 s de atraso. Ver [curadoria-eval.md](curadoria-eval.md). |
| cron `followup_automatico` | minutos `0,5,10,...,55`, `unique=True`, `timeout=300`, `run_at_startup=False` | `followup_cron` devolve quantas mensagens enviou. |
| cron `retorno_ia` (`retorno_ia_cron`) | **a cada minuto** (sem `minute=`), `unique=True`, `keep_result=0`, `timeout=120`, `run_at_startup=False` | `RetornarIA` para cada conversa candidata (motivo `espera` ou `calado`, M42); devolve quantas tratou. Na 1ª rodada monta o redator da retomada (`composicao.montar_redator_followup`) e os canais. Hook `ctx["retorno_ia"]`. Ver [atendimento-handoff.md](atendimento-handoff.md). |
| cron `varredura_sem_resposta` (`varredura_sem_resposta_cron`) | **a cada minuto**, `unique=True`, `keep_result=0`, `timeout=240`, `run_at_startup=False` | `VarrerSemResposta` (spec 031): conversas da IA com a mensagem do cliente sem resposta há mais de 5 min; devolve quantas tratou. Hook `ctx["varredura_sem_resposta"]`; usa `ctx["recuperacao"]` se o `iniciar` a montou. Ver [atendimento-handoff.md](atendimento-handoff.md). |
| cron `retomada_horario` (`retomada_horario_cron`) | **a cada minuto**, `unique=True`, `keep_result=0`, `timeout=240`, `run_at_startup=False` | `RetomarAposHorario` (spec 034): conversas da IA caladas pelo horário, no máximo 20 por rodada; devolve quantas retomou. Ver [horario-ia.md](horario-ia.md) |
| cron `lembrete_visita` (`lembrete_visita_cron`) | **a cada minuto**, `unique=True`, `keep_result=0`, `timeout=240`, `run_at_startup=False` | `EnviarLembretesVisita` (spec 073): texto fixo, sem LLM, uma vez só; devolve quantos enviou. Hook `ctx["lembrete_visita"]` (padrão `composicao.criar_lembretes_visita`). Ver [atendimento-handoff.md](atendimento-handoff.md) |
| cron `analisar_qualidade` (`analisar_qualidade_cron`) | `hour=7, minute=0` (UTC = 04h de Brasília), `unique=True`, `keep_result=0`, `timeout=1800`, `run_at_startup=False` | Analisa as conversas reais do dia anterior (sem LLM) e apaga a análise com mais de `QUALIDADE_DIAS`; a limpeza roda mesmo se a análise falhar. Devolve quantas conversas analisou. Hook `ctx["analisar_qualidade"]`. Ver [qualidade-ia.md](qualidade-ia.md). |
| cron `sincronizar_estoque_erp` | idem, `timeout=600` | Cada loja só roda quando o `intervalo_min` dela venceu. |
| cron `sugerir_cadastro_erp` (`sugerir_cadastro_erp_cron`) | minutos `0,5,...,55`, `unique=True`, `keep_result=0`, `timeout=300`, `run_at_startup=False` | `SugerirPendentes` (spec 042): sugestão da IA (`CADASTRO_ERP_MODELO`, ou `LLM_MODEL` se vazio) para os pendentes do cadastro do ERP, com teto diário por loja; hook `ctx["sugerir_cadastro_erp"]`, padrão `sugestao_cadastro.criar_sugestao_cadastro_erp`. Ver [cadastro-erp.md](cadastro-erp.md). |
| `on_startup` / `on_shutdown` | `iniciar` / `encerrar` | `encerrar` só faz `dispose` da engine criada pelo worker. O `iniciar` também chama `_marcar_rodadas_interrompidas` (`ctx["marcar_interrompidas"]`, padrão `composicao.criar_marcador_de_interrompidas`; só se houver `factory`): a rodada do eval `rodando` vira `falhou` ("interrompida") e a `na_fila` há mais de 10 min vira `falhou` ("perdida na fila", sem contar no limite; o `PedirRodada` faz a mesma limpeza das perdidas); erro vai para o log e não derruba o worker. |
| `redis_settings` | `RedisSettings.from_dsn(get_settings().redis_url)` | Avaliado na importação do módulo. |
| `max_jobs` | `get_settings().worker_max_jobs` (40; env `WORKER_MAX_JOBS`) | Conversas atendidas ao mesmo tempo por worker; avaliado na importação, como o `redis_settings` (spec 022). Antes valia o padrão do arq (10). |
| `job_timeout` | `300` | Explícito desde a spec 031 (mesmo valor do padrão do arq): o turno pode durar até 5 min; o tempo-limite interno do turno é 240 s (`TURNO_TIMEOUT_S`). |
| `queue_name` | **não definido** | Vale o padrão do arq (fila `arq:queue`). |

Os hooks `ctx["processar"]`, `ctx["followup"]`, `ctx["sincronizar_erp"]`, `ctx["executar_rodada_eval"]`, `ctx["marcar_interrompidas"]`, `ctx["retorno_ia"]`, `ctx["varredura_sem_resposta"]`, `ctx["retomada_horario"]`, `ctx["lembrete_visita"]`, `ctx["recuperacao"]` e `ctx["analisar_qualidade"]` e `ctx["sugerir_cadastro_erp"]` permitem injetar fakes nos testes antes do startup (`tests/unit/infra/test_composicao.py`, `test_worker_*.py`).

### Composição de uma conversa (o que `criar_processador` monta)

```mermaid
graph TD
    CP["criar_processador(factory, redis, settings)"] --> LLM["criar_llm(settings)"]
    CP --> CAN["_criar_canais: WebChatAdapter + EvolutionAdapter"]
    CP --> PAI["PublicadorPainelBarramento"]
    CP --> MID["ArmazenamentoMidiaDisco"]
    CP --> STT["criar_transcritor (STTOpenAI)"]
    CP --> TTS["criar_resposta_em_audio (None sem chave)"]
    CP --> DES["DescartesRedis"]
    CP --> MSG["settings.mensagem_parte_limite e mensagem_pausa_s (M27)"]
    CP --> JOB["processar(conversa_id): abre sessao nova"]
    JOB --> MPC["montar_processar_conversa(session, ...)"]
    MPC --> CFG["montar_casos_config"]
    MPC --> EST["montar_estoque_do_agente: Planilha -> Resiliente -> AoVivo"]
    MPC --> HAN["montar_casos_handoff(aviso_handoff)"]
    MPC --> REPOS["RepositorioProcessamentoSql, Transcricao, Atendimento, RegistroEventosSql"]
```

Uma **sessão nova por job** (`async with factory()`); em exceção, `rollback` e re-raise. LLM, canais e barramento são compartilhados entre jobs do processo.

**Trava da liberação** (`montar_guarda`): o `ProcessarConversa` e o `EnviarFollowups` recebem uma `GuardaLiberacao` (situação da loja em SQL + sessões do simulador no Redis) montada sobre a sessão do job; o gancho dos comandos do cliente (`infra/ganchos/comandos.py`) monta a sua com `SituacaoLojasPorFabrica`, e o vigia (`infra/ganchos/vigia.py`) com `montar_guarda`. Loja que não está `liberado` fica sem resposta automática (exceto o simulador). Desde a spec 034 a `montar_guarda` também injeta o `RepositorioHorarioIaSql`, então fora do horário da IA o turno, a vigia, a varredura e o retorno ficam calados; o gancho dos comandos do cliente não injeta o horário (só usa `ia_liberada`). Ver [onboarding.md](onboarding.md) e [horario-ia.md](horario-ia.md).

**Gancho de handoff** (`criar_gancho_handoff`): `GanchosHandoff([aviso ao vendedor, exportação ao ERP])`, nessa ordem — a exportação roda **depois** da atribuição do vendedor. O aviso (`montar_aviso_handoff`) usa **sessão própria** com commit ao fim (solta a trava de distribuição da loja antes do envio HTTP); a exportação (`montar_exportar_handoff_erp`) usa sessões curtas e a chamada ao ERP não segura transação. Só age com `conexao_erp.exportar_handoff` ligado (desligado por padrão); loja sem chave do Mercado Phone (ou com chave só de leitura) faz o `PedidoPort` falhar com `FalhaPedidoErp` tipada.

**Estoque do agente** (`montar_estoque_do_agente`): `EstoqueConferidoAoVivo` por fora do `EstoqueResiliente` (cache de ~60 s) para o cache não esconder a conferência do SKU no ERP antes da proposta. Só age com conexão ERP ativa **e** chave da loja (`ProvedorCliente` injetado por `criar_processador`); senão o comportamento é o de sempre (banco → planilha → resiliente).

### Seed da Loja Demo

`uv run python -m app.infra.seed [--database-url ...]` roda **numa única transação**:

1. `_garantir_loja`: cria/renomeia a loja com `LOJA_DEMO_ID = 00000000-0000-4000-8000-00000000de30` (nome em `seed_data/perfil.py:NOME_LOJA`).
2. `_gravar_vendedores`: valida os pesos (`validar_pesos_vendedores`) e grava direto no ORM (upsert por id). Vendedores extras da loja demo são **desativados**, não apagados.
3. `aplicar_dados`: perfil, preço, pagamento, taxas, troca e estoque passam pelos **casos de uso** (`CasosDeUsoConfig`), com a mesma validação do painel.
4. `_garantir_usuario_demo`: cria `demo@atendimento.local` com a senha de `SEED_SENHA_DEMO` (hash Argon2). Sem a variável, pula e avisa no stderr. Se o usuário já existe, **não recria nem troca a senha**.
5. Calcula o checklist de onboarding e imprime o resumo.

A loja demo é forçada a `situacao_agente = liberado` (na criação e em toda execução), para a demonstração atender sem passar pelo onboarding.

É idempotente: rodar de novo atualiza valores sem duplicar (`tests/integration/test_seed.py`).

### Migrations (Alembic)

| Revisão | Conteúdo |
|---|---|
| `0001` | schema inicial multi-loja |
| `0002` | configuração da loja (perfil, preço, taxas, troca, estoque, mapeamento SKU) |
| `0003` | autor da mensagem (`cliente`/`ia`/`vendedor`) |
| `0004` | transcrição do áudio na mensagem |
| `0005` | responder em áudio (opção por loja) |
| `0006` | follow-up automático (config por loja) |
| `0007` | conexão com o ERP (Mercado Phone) e colunas de vínculo em `leads` |
| `0008` | formas de pagamento aceitas e chave Pix |
| `0009` | usuários (login por loja) |
| `0010` | conversa pronta para produção (M13): colunas de perfil e follow-up, `rastro_turno`, `fotos_estoque` |
| `0011` | onboarding guiado: `lojas.situacao_agente`, `lojas.onboarding_enviado_em`, `onboarding_lojas` |
| `0012` | perfil de atendimento: `lojas.perfil_atendimento_ativo` e `perfis_atendimento` |
| `0013` | perfil só por formulário: converte `voz` em campos de `respostas`, remove `voz`/`conversas`/`divergencias`, acrescenta `tentativas_teste`, `conta_no_limite`, `aprovado_em` e a situação `em_teste` (as duas primeiras sem uso desde a 0030) |
| `0014` | retorno da IA (M21): `config_followup.retorno_ia_minutos` (inteiro, nulo = a IA nunca volta; padrão 5; CHECK de 2 a 60) |
| `0015` | catálogo e cadastro (M23): `perfil_loja` (nota fiscal, garantia do novo e do seminovo, outras informações), `pagamento_loja.moedas` e `regras_preco.regra_debito`/`desconto_debito_pct`, todas com padrão ou nulas, sem backfill |
| `0016` | raio-x da produção (M25): `usuarios.equipe` e as tabelas `qualidade_dias`, `qualidade_conversas` e `qualidade_violacoes` (aditiva, sem backfill) |
| `0017` | admin geral (M26): `usuarios.admin`, `usuarios.loja_id` nulo e o CHECK `ck_usuarios_admin_sem_loja` (aditiva; `usuarios.equipe` fica sem uso) |
| `0018` | parcelas sem juros até N (M27): `regras_preco.sem_juros_ate` (padrão 1) e o CHECK `ck_regras_preco_sem_juros_ate_valido` (aditiva; o código antigo ignora a coluna) |
| `0019` | teto de desconto em % (M35): `regras_preco.desconto_teto_pct` (numeric(5,2) nulo, sem CHECK; aditiva, o código antigo ignora a coluna) |
| `0020` | chave do Mercado Phone por loja (M36): tabela `credencial_erp` (`loja_id` PK/FK CASCADE, `provedor`, `tipo`, `valor_cifrado` bytea, `atualizada_em`; aditiva, o código antigo a ignora; não copia nada do `.env`, a transição é o comando `migrar_chave_erp.py`) |
| `0021` | opção da troca por loja (M38, spec 028): tabela `troca_loja` (`loja_id` PK/FK CASCADE, `mostrar_valor_troca` boolean NOT NULL, padrão `false`; aditiva, sem backfill: sem linha vale desmarcada; o código antigo a ignora) |
| `0022` | uma conversa por lead (M41, spec 031): junta as conversas duplicadas (mantém a mais recente, move as filhas, apaga as outras) e troca `ix_conversas_lead_id` por índice **único**; o `downgrade` só volta o índice a não único (as conversas apagadas não voltam) |
| `0023` | opções do retorno da IA (M42, spec 032): `config_followup.retorno_apos_fala_vendedor` e `retorno_cliente_calado` (boolean NOT NULL, padrão `true`: as lojas existentes ficam com as opções **ligadas**) e `retorno_calado_minutos` (integer NOT NULL, padrão 15, CHECK de 5 a 120); aditiva, o `downgrade` remove o CHECK e as colunas |
| `0024` | erros apontados e regras da equipe (M43, spec 033): tabelas `apontamentos` e `regras_equipe` (FKs de conversa, mensagem e usuários em `SET NULL`; CHECKs de situação, origem e tamanho da regra); só tabelas novas, o código antigo as ignora; o `downgrade` apaga as duas com os dados |
| `0025` | horário de atendimento da IA (M44, spec 034): tabela `horario_ia` (`loja_id` PK/FK CASCADE, `dias` jsonb, `atualizado_em`); sem linha = 24h; só tabela nova, o código antigo a ignora; o `downgrade` apaga a tabela |
| `0026` | curadoria do eval (spec 036): tabelas `eval_rodadas` (índice único parcial `uq_eval_rodadas_em_andamento`: uma rodada por vez), `eval_itens`, `eval_marcacoes` e `eval_decisoes_caso`; só tabelas novas, o código antigo as ignora; o `downgrade` apaga as quatro com os dados |
| `0027` | estado das taxas do ERP (spec 038): 4 colunas em `conexao_erp` (`usar_taxas_erp` padrão `true`, `taxas_do_erp` padrão `false`, `taxas_sincronizadas_em`, `taxas_avisos` jsonb `[]`); só aditiva, o código antigo as ignora (rollback do CD seguro). Número 0027 também estava planejado para a M46 (EQ-229): quem entrar depois precisa do próximo livre |
| `0028` | pausa da IA pelo dono (spec 044): `lojas.ia_pausada` boolean, padrão `false`; só aditiva, o código antigo a ignora (rollback do CD seguro).: quem entrar depois renumera e ajusta o `down_revision` |
| `0029` | cadastro do ERP por loja (spec 042): cria `cadastro_erp_regras` (uma linha por loja: regras jsonb, vistos, contador diário da IA) e `cadastro_erp_pendentes` (fila; `UNIQUE (loja_id, erp_produto_id)`, CHECK de `status_sugestao`) e adiciona `ultimo_bom_importados`/`ultimo_bom_em` a `conexao_erp` (preenchidas do relatório de quem está `ok`); só aditiva, o código antigo as ignora (rollback do CD seguro). Se a EQ-229 (M46) entrar antes com `0028`, renumerar |
| `0030` | perfil vale na hora, sem teste (spec 045): `perfis_atendimento` ganha `enviado_por` (FK `usuarios`, SET NULL), `aceite_em` e `aceite_texto`, fica só aditiva (`tentativas_teste`, `conta_no_limite` e a CHECK com 5 situações ficam, sem uso, para o rollback do CD) e as versões pendentes (`em_teste`, `em_revisao`, recusadas pelo teste) são promovidas; `mensagens.perfil_versao_id` (FK SET NULL). Ver [../database.md](../database.md) |
| `0031` | logins com papel (spec 046), só aditiva: `usuarios` ganha `papel` (CHECK: nulo, `gerente` ou `vendedor`), `vendedor_id` (FK `vendedores` SET NULL + índice único parcial) e `nome`; backfill `papel = 'gerente'` em todo login de loja; `downgrade` remove as três colunas |
| `0032` | visto por login (spec 047), só aditiva: cria `leads_vistos` (PK `(lead_id, usuario_id)`, FKs CASCADE, índice por `usuario_id`), `leads` ganha `vendedor_atribuido_em` (sem backfill) e nasce o gatilho `leads_atribuicao` (função plpgsql) que grava a hora quando `vendedor_id` passa a um vendedor diferente; `downgrade` remove gatilho, função, coluna e tabela |
| `0033` | horário da loja em grade (spec 053), só aditiva: `perfil_loja.horario_observacao` (text NOT NULL, padrão vazio) e conversão linha a linha do texto livre de `horarios` para o formato canônico, quando `converter_texto_livre` entende tudo (importa `app.domain.horario_loja`); o `downgrade` só remove a coluna, a conversão não é desfeita |

Como funciona:

- **Gerar**: `cd backend && uv run alembic revision --autogenerate -m "..."`. O `env.py` compara `Base.metadata` (de `adapters/outbound/db/models.py`) com o banco (`compare_type=True`). A `NAMING_CONVENTION` do `Base` dá nomes estáveis a índices e constraints (`pk_`, `fk_`, `uq_`, `ix_`, `ck_`); nas migrations aparecem como `op.f("...")`. Os arquivos seguem `NNNN_slug.py` com `revision`/`down_revision` encadeados à mão (`"0009"` → `"0008"`). Revise sempre o autogerado.
- **Rodar**: `cd backend && uv run alembic upgrade head` (`downgrade base` desfaz tudo). Banco = `DATABASE_URL` do `.env`. Em produção, o `infra/prod/deploy-remoto.sh` roda `uv run --no-sync alembic upgrade head` a cada release (ver [infra.md](infra.md) e [../deploy-vps.md](../deploy-vps.md)); o teste de carga (`infra/k6/rodar_carga.sh`) também migra a pilha isolada.
- **Testes**: `tests/integration/conftest.py` cria **um banco Postgres isolado por teste** e aplica as migrations passando a conexão em `cfg.attributes["connection"]` (o `env.py` detecta e roda dentro dela). `test_banco.py::test_migrations_sobem_e_descem` garante `upgrade head` + `downgrade base`.
- **Nunca** altere o schema pelo ORM sem migration: a API e o worker não criam tabelas.

### Scripts de diagnóstico de fila e carga

Usados com o teste de carga do k6 (`bash infra/k6/rodar_carga.sh`, ver [infra.md](infra.md); a carga usa `LLM_FAKE_LATENCIA_MS`, sem custo):

| Script | Para quê | Como roda |
|---|---|---|
| `scripts/amostrar_fila.py` | CSV por segundo com `t, zcard, prontos, em_execucao, entradas, saidas` (fila `arq:queue`, chaves `arq:in-progress:*`, contagem em `mensagens`) até SIGINT/SIGTERM | `uv run python scripts/amostrar_fila.py --redis-url ... --database-url ... --saida fila.csv [--intervalo 1]` |
| `scripts/analisar_carga.py` | Resume ingestão (k6), fila, throughput do worker e latência até a resposta, cruzando NDJSON do k6, `--summary-export`, log da Evolution falsa (`stub_evolution.py`) e o CSV acima | `--k6-json --k6-resumo --stub-log --fila-csv --fim-carga` |
| `scripts/checar_contagem.py` | Compara ids de WhatsApp enviados pelo k6 com `mensagens.id_externo`. Exit 1 se houver **perdida** (2xx e não está no banco), **duplicada** ou **inesperada**; 5xx/timeout não conta como perda (a Evolution reenviaria) | `--k6-json --database-url --loja-id --prefixo carga-` |

`amostrar_fila.py` assume o nome de fila padrão do arq (`arq:queue`) e que `PREFIXO_FILA` é vazio.

## Integração com outros módulos

```mermaid
graph TD
    NUC["nucleo-backend (main, composicao, dependencias, fila, worker, db)"]
    CAN["canais: webhooks, webchat, Evolution"] --> NUC
    PAIN["painel-api, config-loja, auth, atendimento-handoff, estoque-erp (routers)"] --> NUC
    NUC -->|"monta"| AGE["agente (ProcessarConversa, LLM)"]
    NUC -->|"monta"| DOM["application + domain (portas e regras)"]
    NUC -->|"implementa repositorios"| DB[("Postgres")]
    NUC -->|"fila, trava, sessao, pub/sub"| RED[("Redis")]
    NUC -->|"adaptadores"| EXT["Evolution, Anthropic/OpenAI, Mercado Phone"]
    INFRA["infra/ (compose, deploy, k6)"] -->|"sobe e roda"| NUC
```

- Os **routers** (`adapters/inbound/http/*`) só conhecem os `get_*` de `dependencias.py`; não instanciam adaptadores.
- O **agente** ([agente.md](agente.md)) é montado por `montar_processar_conversa`; o domínio ([dominio.md](dominio.md)) nunca é importado por este módulo para decidir regra de negócio.
- A regra de camadas é verificada pelo `import-linter` (`backend/pyproject.toml`): `domain` não importa `application`/`adapters`/`infra`; `application` não importa `adapters`/`infra`; `domain` e `application` não importam `sqlalchemy`, `httpx`, `fastapi`, `anthropic`, `redis`, `arq`, `argon2`, `openpyxl`. **`infra` é o único lugar autorizado a conhecer tudo** (é a raiz de composição). Teste: `tests/unit/test_camadas.py`.

## Configuração

Fonte: `backend/app/infra/settings.py`. Lê variáveis de ambiente e os arquivos `../.env` (rodando de `backend/`) e `.env` (rodando da raiz); variável de ambiente vence o arquivo; chaves desconhecidas são ignoradas (`extra="ignore"`). O modelo é `lru_cache`: mudar o `.env` exige reiniciar o processo. O `.env.example` na raiz deve acompanhar esta tabela.

| Variável | Padrão | Para quê |
|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://atendimento:atendimento@localhost:5432/atendimento` | Postgres da API, do worker, do seed e do Alembic. |
| `TEST_DATABASE_URL` | `postgresql+asyncpg://teste:teste@localhost:5433/teste` | Banco de teste (tmpfs, porta 5433); testes de integração são pulados se estiver fora. |
| `REDIS_URL` | `redis://localhost:6379/0` | Fila arq, trava, sessões de login, pub/sub, limite de login. |
| `FILA_JANELA_S` | `6.0` | Debounce: segundos sem mensagem nova antes de processar (era 10 até a spec 022). |
| `WORKER_MAX_JOBS` | `40` | `Field(ge=1)`: valor 0, negativo ou texto faz o `Settings` recusar e o worker não sobe. Vagas de conversa por worker. |
| `FILA_MAX_DESCARTES` | `2` | Respostas seguidas descartáveis porque o cliente escreveu durante a geração; passado o limite, sai mesmo assim. |
| `MENSAGEM_PARTE_LIMITE` | `200` | M27: caracteres a partir dos quais a resposta da IA sai em até 4 mensagens (300 e 3 até a spec 066); `criar_processador` o passa a `montar_processar_conversa(mensagem_parte_limite=...)`. |
| `MENSAGEM_PAUSA_S` | `1.5` | M27: pausa (com o "digitando...") entre as partes (`mensagem_pausa_s`). |
| `FILA_TRAVA_TTL_S` | `300.0` | Validade da trava da conversa (expira se o worker morrer); cobre o turno inteiro (era 120 s até a spec 031). |
| `FILA_TRAVA_RENOVACAO_S` | `60.0` | De quanto em quanto tempo o turno renova a trava enquanto roda (spec 031). |
| `LLM_PROVIDER` | `anthropic` | `anthropic` ou `openai`. |
| `LLM_MODEL` | `claude-sonnet-5-5` | Modelo principal (use `gpt-*` com `openai`). |
| `LLM_FALLBACK_MODEL` | `claude-haiku-5-5` | Modelo reserva; ignorado se igual ao principal (`_reserva`). |
| `LLM_EFFORT` | `low` | Effort (Anthropic) / `reasoning_effort` (OpenAI). |
| `CADASTRO_ERP_MODELO` / `CADASTRO_ERP_TETO_DIARIO` | vazio (usa `LLM_MODEL`) / `200` | Modelo e teto diário por loja da sugestão do cadastro do ERP (spec 042; vazio = o modelo da conversa, spec 055); se definido, o modelo precisa ser do `LLM_PROVIDER` e ter preço em `domain/precos.py`. Ver [cadastro-erp.md](cadastro-erp.md). |
| `ANTHROPIC_API_KEY` | vazio | Sem chave: `_LLMSemChave` (erro tipado só ao usar). |
| `OPENAI_API_KEY` | vazio | LLM (se `openai`), STT e TTS. Sem ela: sem áudio (pede texto e responde em texto). |
| `LLM_FAKE_LATENCIA_MS` / `LLM_FAKE_JITTER_MS` | `None` / `0` | **Só teste de carga**: LLM simulado, tem precedência sobre as chaves. Nunca em produção. |
| `STT_MODEL` / `TTS_MODEL` / `TTS_VOZ` | `gpt-4o-mini-transcribe` / `gpt-4o-mini-tts` / `cedar` | Áudio ([../audio.md](../audio.md)). |
| `MIDIA_DIR` / `MIDIA_MAX_BYTES` | `./.midias` / `10485760` | Pasta (relativa ao cwd) e limite por arquivo das mídias. |
| `API_PUBLICA_URL` | `http://localhost:8000` | Prefixo público das `midia_url` de mídia que chega pelo WhatsApp. |
| `EVOLUTION_API_URL` / `EVOLUTION_API_KEY` | `http://localhost:8080` / `troque-esta-chave` | Cliente da Evolution. |
| `EVOLUTION_WEBHOOK_URL` | `http://host.docker.internal:8000/webhooks/evolution` | URL do webhook vista de dentro do container da Evolution. |
| `EVOLUTION_WEBHOOK_TOKEN` | `troque-este-token` | Segredo em `X-Webhook-Token` (ou `?token=`). |
| `WHATSAPP_ECO_GRACA_S` | `0.5` | Espera antes de tratar um `fromMe` desconhecido como do vendedor. |
| `PAINEL_URL` | `http://localhost:3000` | Base do link `/conversas?lead=<id>` enviado ao vendedor no handoff. |
| `MERCADOPHONE_MCP_URL` | `https://platform.mercadophone.tech/mcp/platform/` | Servidor MCP do ERP (não é segredo). |
| `CHAVE_MESTRA_SEGREDOS` | vazio | Chave Fernet que cifra as chaves do Mercado Phone por loja (`credencial_erp`). Sem ela (ou inválida) o cofre fica indisponível: salvar chave dá 409 e o ERP de todas as lojas fica desligado (a API sobe normalmente). Perdê-la = todos colarem a chave de novo. A `MERCADOPHONE_API_KEY` única saiu das settings (M36). Ver [../mercadophone.md](../mercadophone.md). |
| `SESSAO_TTL_HORAS` | `168` | Validade da sessão de login (renovada a cada uso) e do cookie. |
| `COOKIE_SECURE` | `false` | `Secure` no cookie; ligar em produção (HTTPS). |
| `LOGIN_MAX_FALHAS_EMAIL` / `LOGIN_MAX_FALHAS_IP` / `LOGIN_JANELA_MIN` | `5` / `20` / `15` | Limite de tentativas de login. |
| `CONFIAR_PROXY` | `false` | Usa o IP de `X-Real-IP` (o Caddy o sobrescreve sempre) e, sem ele, o de `X-Forwarded-For` (só atrás de proxy, ex.: Caddy). |
| `TURNSTILE_SECRET` | vazio | Segredo do Turnstile (Cloudflare) para conferir o login no servidor; vazio = sem verificação (`get_verificador_humano` devolve `None`). Ver [auth.md](auth.md). |
| `QUALIDADE_DIAS`, `QUALIDADE_RESPOSTAS_ATE_O_PRECO`, `QUALIDADE_FERRAMENTAS_POR_TURNO`, `QUALIDADE_REPETICOES_LOOP`, `QUALIDADE_FATOR_CUSTO`, `QUALIDADE_AMOSTRA_MINIMA_CUSTO` | `90`, `2`, `4`, `2`, `2`, `20` | Retenção (dias) e limites das checagens da qualidade da IA (M25). Detalhe de cada uma em [qualidade-ia.md](qualidade-ia.md). |
| `SEED_SENHA_DEMO` | `None` | Senha do login `demo@atendimento.local`; sem valor o seed pula o usuário. |
| `CORS_ORIGINS` | `http://localhost:3000` | Origens do painel separadas por vírgula (`origens_cors`). |

Constantes de código que também mudam o comportamento: `PREFIXO_FILA = ""` (`composicao.py`; API e worker devem usar o mesmo), `_EXPIRA_ULTIMA_S = 24 h`, `_EXPIRA_DESCARTES_S = 1 h` (`fila.py`), `_TIMEOUT_S = 30` do LLM (`llm.py`), `LIMITE_EVENTOS = 200` (`db/painel.py`), fuso de Brasília fixo `UTC-3` em `hoje_brasil()`.

Como subir (ver CLAUDE.md §5): API `cd backend && uv run uvicorn app.main:app --host 0.0.0.0 --reload --reload-dir app --timeout-graceful-shutdown 3`; worker `cd backend && uv run arq app.infra.worker.WorkerSettings`; em produção, units systemd em `infra/prod/atendimento-{api,worker}.service`.

## Testes

| Onde | O que cobre |
|---|---|
| `backend/tests/unit/test_servidor.py` | `uvicorn app.main:app` sobe de verdade e `/health` responde. |
| `backend/tests/unit/test_health.py`, `test_cors.py`, `test_cors_credenciais.py` | Health, origens CORS por padrão/ambiente, `Allow-Credentials` no preflight. |
| `backend/tests/unit/test_settings.py` | Padrões e leitura do ambiente (modelos, banco, mídia, Evolution, STT/TTS, Mercado Phone). |
| `backend/tests/unit/test_camadas.py` | O pacote real respeita os contratos do `import-linter` e imports proibidos quebram o lint. |
| `backend/tests/unit/test_rotas_protegidas.py` | Varredura: nenhuma rota `/lojas/{loja_id}` fica sem `loja_autorizada`. |
| `backend/tests/unit/test_openapi.py` | O OpenAPI exportado não pode ficar defasado. |
| `backend/tests/unit/infra/test_composicao.py` | Worker injeta o processador real ou respeita o hook; `get_agendar` usa prefixo/janela do worker; gancho de handoff compõe aviso + exportação ERP; sem chave do ERP falha tipada e sem rede; estoque confere ao vivo por fora da resiliência. |
| `backend/tests/unit/infra/test_worker_followup.py`, `test_worker_erp.py`, `test_worker_retorno.py` | Crons a cada 5 min (e o do retorno a cada minuto), `unique`, hooks do `ctx`, montagem única do executor real, aviso único sem chave. |
| `backend/tests/unit/infra/test_worker_lembrete_visita.py` | Cron `lembrete_visita` (spec 073): registro e hook do `ctx` |
| `backend/tests/unit/infra/test_llm_fabrica.py`, `test_mercadophone_fabrica.py`, `test_seed_dados.py` | Fábrica de LLM, fábrica do Mercado Phone e dados do seed. |
| `backend/tests/unit/infra/test_analisar_carga.py`, `test_checar_contagem.py` | Lógica dos scripts de carga. |
| `backend/tests/integration/test_banco.py` | Migrations sobem e descem; CRUD de lead; idempotência de mensagem. |
| `backend/tests/integration/test_fila_redis.py` | Trava (token, TTL, dono antigo), agendador (deduplicação, `concluir`), ponta a ponta "3 mensagens → 1 processamento", descartes. |
| `backend/tests/integration/test_orquestrador_worker.py` | API enfileira e worker processa separadamente; POST no webchat vira resposta no tópico. |
| `backend/tests/integration/test_seed.py` | Idempotência, atualização, exemplos oficiais de troca e parcela, checklist 100 %. |
| `backend/tests/integration/test_*_sql.py`, `test_config_repositorios.py`, `test_isolamento_lojas.py` | Cada repositório SQL e o isolamento entre lojas. |

Rodar: `cd backend && uv run pytest -m "not integration" -n auto` (rápido, sem IO; `-n auto` paraleliza com `pytest-xdist`, dependência de dev, ~15 s; a integração roda serial, no CI) ou `uv run pytest` (precisa do Postgres de teste na 5433 e do Redis). Os testes nunca chamam APIs pagas: `tests/conftest.py` zera `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MERCADOPHONE_API_KEY` e força `LLM_PROVIDER=anthropic`.

## Pegadinhas e dívidas técnicas

- **Rota SSE nunca usa dependência de banco com escopo de requisição.** `Depends(get_session)` (ou `get_lojas`, `get_casos_painel` etc., que dependem dele) segura a conexão do pool até o stream acabar. A engine usa o pool padrão do SQLAlchemy (5 + 10 de overflow): ~12 abas abertas do chat web/painel esgotaram o pool em produção (2026-12-02) e toda rota com banco, inclusive o webhook da Evolution, passou a dar 500. Rota de stream deve usar `get_lojas_antes_do_stream` (escopo `function`) e nada mais que toque o banco; se precisar de outra dependência com banco, crie uma variante com `scope="function"`. Os testes `test_sse_nao_segura_conexao_do_banco_enquanto_o_stream_esta_aberto` (`tests/integration/test_chat_simulador_api.py`, `test_painel_api.py`) conferem que o pool não tem conexão emprestada com o stream aberto. Nada impede uma rota SSE nova de voltar ao `get_lojas`: não há teste de varredura para isso.
- **Sem `lifespan` e sem fechamento de recursos.** Engine da API, `Redis`, `ArqRedis`, o `EvolutionGateway` (`_gateway_whatsapp`) e o `ClienteMercadoPhone` (`httpx.AsyncClient`) são `lru_cache` e nunca são fechados no shutdown; o worker só faz `engine.dispose()` (não fecha o gateway da Evolution nem o cliente do MCP). Inócuo com `--timeout-graceful-shutdown 3`, mas é dívida.
- **Duas convenções de transação nos repositórios.** `conversas.py`, `processamento.py`, `transcricao.py`, `atendimento.py`, `painel.py`, `followup.py` e `metricas.py` **commitam dentro do método** (o worker é outro processo e precisa enxergar o que a API gravou). `config.py`, `distribuicao.py`, `vinculo_erp.py` e `conexao_erp.py` só fazem `flush`/`execute`: **o chamador commita**. Misturar os dois na mesma sessão exige atenção; `RepositorioEstoqueLocalSql` e a distribuição ainda usam `pg_advisory_xact_lock`, que só é liberado no commit/rollback.
- **Settings lidas na importação.** `main.py` (CORS) e `worker.py` (`redis_settings`) chamam `get_settings()` ao importar; `lru_cache` impede mudar o `.env` sem reiniciar. Testes que mudam `CORS_ORIGINS` precisam limpar o cache.
- **`TravaRedis(redis)` do worker não passa `prefixo`**, enquanto `criar_agendador` usa `PREFIXO_FILA`. Hoje ambos são `""` e batem por coincidência; se alguém mudar `PREFIXO_FILA`, a trava e o agendador deixam de compartilhar o espaço de chaves (e `DescartesRedis` usa `PREFIXO_FILA`).
- **`TravaRedis` guarda o token na instância.** Adquirir numa instância e liberar em outra não libera (`_tokens` vazio). No worker é uma única instância; cuidado ao refatorar.
- **Dois relógios de "agora" parecidos.** `RelogioSistema` (monotônico, `infra/relogio.py`) e `RelogioParede` (epoch, `infra/fila.py`). O debounce **precisa** do de parede (comparável entre processos); usar o monotônico ali seria um bug silencioso.
- **Duplicação `criar_gancho_handoff` x `montar_gancho_handoff`.** `criar_gancho_handoff` (produção) monta a mesma lista que `montar_gancho_handoff` sem chamá-lo (este só é usado em um teste de integração). Alterar a ordem/itens do gancho em um não afeta o outro.
- **`get_pausar_ia` ainda é `PausarIAProvisorio`** (`dependencias.py`; docstring "sera religada ao handoff (#32)"): pausa só troca dono para vendedor e emite `DonoMudou`.
- **Instagram não está montado em `main.py`**; existem normalizador e adaptador de saída, mas nenhum router ([../instagram.md](../instagram.md)).
- **`/health` é raso**: não toca Postgres nem Redis, então não serve como readiness real.
- **Transcrição do LLM dentro de `eventos`** (`tipo=llm_mensagem`, `conversa_id` só no payload JSONB): sem índice dedicado em `payload->>'conversa_id'` e sem `conversa_id` coluna; cresce com o tempo e entra nas consultas de auditoria/métricas (que filtram por `tipo`, não os confundem, mas pagam o volume).
- **Defaults inseguros de segredos** em `Settings`: `EVOLUTION_API_KEY="troque-esta-chave"` e `EVOLUTION_WEBHOOK_TOKEN="troque-este-token"` valem se o `.env` não os definir; o `.env.example` (versionado) traz `SEED_SENHA_DEMO=demo-senha-dev-123` e as senhas de dev do Postgres. O `.env` real nunca é versionado (só `.env.example`). Em produção sobrescreva tudo.
- **Worker sem `job_timeout` explícito (superado pela spec 031).** Hoje o `job_timeout` é 300 s explícito, a trava vale 300 s e é renovada a cada 60 s e o turno tem tempo-limite interno de 240 s. Antes valia o padrão do arq (300 s) e o `fila_trava_ttl_s` (120 s) era menor que o timeout do job, então a trava podia expirar antes de o job ser abortado.
- **Followup e sincronização do ERP compartilham o mesmo minuto de disparo** (`0,5,...,55`) e cada um monta sua própria `LLM`/sessão; a primeira rodada cria engine/factory se `ctx` ainda não tiver (compartilhados via `ctx["factory"]`).
- **`unidade_de_trabalho` (`db/session.py`) não é usada pelo código de produção** (API e worker abrem a sessão e fazem commit/rollback manualmente).
- **`hoje_brasil()` usa UTC-3 fixo** (sem DST desde 2019); se o Brasil voltar ao horário de verão, quebra.
- **`scripts/amostrar_fila.py` e o `analisar_carga.py` são acoplados** ao formato interno do arq (`arq:queue`, `arq:in-progress:*`) e ao CSV; mudar a versão do arq pode exigir ajuste.
- **Duas composições da `GuardaLiberacao` com o mesmo prefixo**: API (`get_sessoes_simulador`) e worker (`montar_guarda`) usam `PREFIXO_SIMULADOR`; mudar um sem o outro cala o simulador. O gancho dos comandos mantém um `Redis` próprio (`_redis_da_guarda`, `lru_cache`, nunca fechado), como os demais singletons (ver a dívida **Sem `lifespan` e sem fechamento de recursos**).
- **O worker importa `evals` (M19; hoje só pela rodada do eval).** O teste do perfil que usava `evals.passo.teste_perfil` saiu na spec 045. Quem ainda carrega `evals` na hora é a rodada do eval (`ExecutorEvalPasso` em `infra/eval_rodada.py`, spec 036; importação tardia, a API não os carrega): o release da VPS leva `backend/evals/` e os JSONs de `evals/passo/casos/`; renomear ou mover `evals/passo/` quebra a rodada só em tempo de execução. Ver [curadoria-eval.md](curadoria-eval.md).
- **A rodada do eval é o job longo que gasta LLM fora do atendimento.** Desde a spec 045 o perfil não gasta mais LLM no worker. A `executar_rodada_eval` ocupa uma vaga do arq por uns 20 min (US$ 1,00 por rodada); as outras rodadas voltam para a fila a cada 60 s. Um job `testar_perfil_atendimento` que ainda estiver na fila do Redis no deploy da 0030 é descartado pelo arq (função desconhecida).
- **O cron `analisar_qualidade` monta a rotina de forma preguiçosa** (`ctx["analisar_qualidade"]`, na primeira rodada às 04h de Brasília, como `retorno_ia`) e lê `QUALIDADE_*` de `get_settings()` (com `lru_cache`): mudar o `.env` só vale depois de reiniciar o worker. Se o worker estiver parado às 07h UTC o dia fica sem análise e não há reexecução automática (ver [qualidade-ia.md](qualidade-ia.md)).

- **40 vagas dividem 15 conexões do banco (spec 022).** `criar_engine` não define `pool_size`/`max_overflow` (padrão do SQLAlchemy: 5 + 10). Funciona porque o turno não segura conexão enquanto o LLM responde (teste `tests/integration/test_turno_sem_conexao_presa.py` lê `engine.pool.checkedout()` dentro de `responder` e exige 0); código novo que abra transação em volta da chamada ao LLM trava o pool no pico. O `max_jobs` é lido na importação de `worker.py`: mudar `WORKER_MAX_JOBS` exige reiniciar o worker. Cada vaga ocupa uma chamada ao LLM: confira o limite de requisições da conta antes de subir o valor.
- **Dois lugares montam a recuperação do turno (spec 031).** O worker cria `ctx["recuperacao"]` em `iniciar` (junto do `processar` real) e o cron `varredura_sem_resposta` a reaproveita; sem ela (testes ou `iniciar` não rodado) `criar_varredura_sem_resposta` monta uma própria, com um segundo gancho de handoff. Em teste que injeta `ctx["processar"]`, `ctx["recuperacao"]` não existe e o `ProcessarQuandoQuieto` roda sem recuperação (o erro sobe como antes).
- **`TURNO_TIMEOUT_S` (240 s) mora em `processar_conversa.py`, não em `Settings` (spec 031).** Precisa continuar menor que o `job_timeout` (300 s) e que `fila_trava_ttl_s`; mudar um sem o outro quebra a garantia de que a nossa camada recebe o erro antes de o arq matar o job.
- **Três pontos montam o leitor de regras da equipe (spec 033).** `criar_processador`, `criar_followups` e `ganchos/retorno_ia.criar_cron` instanciam cada um o seu `LeitorRegrasEquipePorFabrica`; quem criar um quarto caminho que chame `montar_sistema` precisa passar `regras=` (sem o parâmetro, o texto sai sem as regras e nada avisa). A API ganhou também `get_casos_apontamentos_loja`, `get_casos_apontamentos_admin` e `get_casos_regras_equipe` em `dependencias.py`.

## Como adicionar uma porta/adaptador novo

Padrão real do código (exemplo seguido por `LLMPort`, `PedidoPort`, `FonteEstoqueErp`, `RegistroEnviadas`). Siga **TDD** (CLAUDE.md §1): teste falhando primeiro.

1. **Defina a porta em `application/`** (nunca em `adapters`): um `typing.Protocol` pequeno, com tipos e erros do próprio módulo (ex.: `PedidoPort.registrar_handoff(conexao, dados) -> RegistroErp`, erro tipado `FalhaPedidoErp`). `application` só importa `domain` e não pode importar `sqlalchemy`, `httpx`, `redis`, etc. (o `import-linter` quebra o CI).
2. **Escreva o fake/em-memória junto da porta** quando for útil para testes (como `AgendadorEmMemoria`, `RelogioFalso`) e escreva primeiro os testes do caso de uso contra ele.
3. **Crie o adaptador real em `adapters/outbound/<area>/`** (ou `adapters/outbound/db/` para repositórios SQL: classe `RepositorioXSql(session)`, filtrando sempre por `loja_id`; defina e documente se o método commita ou só faz `flush`). Adaptadores HTTP recebem o `httpx.AsyncClient` por construtor e têm testes com HTTP simulado.
4. **Se a porta tiver vários adaptadores, escreva uma suíte de contrato** em `backend/tests/contract/` que rode contra todos (padrão do estoque).
5. **Ligue na composição** (`infra/composicao.py`):
   - para algo que depende de sessão do banco, crie `montar_<coisa>(session, ...)` (recebe tudo pronto, ótimo para testes de integração);
   - para algo que o worker/cron usa, crie `criar_<coisa>(factory, redis=..., settings=...)` que abre **uma sessão por job/rodada**, faz `rollback` em exceção e devolve um callable;
   - para clientes externos configuráveis, crie uma fábrica em `infra/` (como `llm.py`/`mercadophone.py`): sem credencial devolva um objeto "desligado" que falha com erro tipado só quando usado (nunca derrube o startup).
6. **Exponha às rotas em `infra/dependencias.py`** com um `get_<coisa>` (use `Annotated[..., Depends(...)]`; reaproveite `get_session`; singletons caros com `@lru_cache`). Os routers dependem só dos `get_*`, nunca instanciam o adaptador.
7. **Variáveis de ambiente novas** entram em `Settings` (com padrão, tipo e docstring), em `.env.example` e na tabela de Configuração deste documento; teste o padrão em `tests/unit/test_settings.py`.
8. **Tabela nova?** Adicione o modelo em `models.py`, gere a migration (`alembic revision --autogenerate`), revise, e confira `upgrade head`/`downgrade base`. Atualize [../database.md](../database.md).
9. **Teste a composição** em `tests/unit/infra/test_composicao.py` (hook injetado / adaptador certo escolhido) e, se for rota de loja, confirme `dependencies=[Depends(loja_autorizada)]` (o teste de varredura cobre).
10. **Worker**: se virar tarefa periódica, adicione um `cron(...)` em `WorkerSettings` (com `unique=True`, `keep_result=0` e `timeout`) e um hook em `ctx` (`ctx["<nome>"]`) para os testes injetarem fake, como `followup_cron`/`sincronizar_erp_cron`.
11. Se o componente muda a ordem de montagem de **API e worker**, lembre que os dois processos têm composições separadas (`dependencias.py` x `worker.iniciar`/`composicao.criar_*`): ajuste os dois e o `PREFIXO_FILA` quando houver chaves Redis novas.

## Specs relacionadas

- [007-rapport-perfil-formulario](../specs/007-rapport-perfil-formulario/prd.md) — migration 0013, job `testar_perfil_atendimento` e cron `varrer_testes_perfil` no worker, `infra/teste_perfil.py` (o worker passa a importar `evals`) e `get_fila_teste_perfil` (#197) ([tech-spec](../specs/007-rapport-perfil-formulario/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md) — migration 0012, repositórios `db/perfil_atendimento.py`, `infra/perfil_atendimento.py`, job `ler_perfil_atendimento` no worker (substituído no M19), router `perfil_atendimento` e composição do leitor de perfil (#182, #184) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — migration 0011, repositórios `db/onboarding.py`, `GuardaLiberacao` na composição e dependências, routers `onboarding` e `simulador`, seed `liberado` (#146 a #148) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [009-nao-perder-lead](../specs/009-nao-perder-lead/prd.md) — migration 0014, cron `retorno_ia` no worker e `infra/ganchos/retorno_ia.py` (#219, #222) ([tech-spec](../specs/009-nao-perder-lead/tech-spec.md)).
- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md) — migration 0015 e as colunas novas de `perfil_loja`, `pagamento_loja` e `regras_preco` (#251) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md) — migration 0016 (`usuarios.equipe` e `qualidade_*`), routers `equipe` e `qualidade`, cron `analisar_qualidade` e settings `QUALIDADE_*` (#274, #275, #276) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md) — migration 0017 (`usuarios.admin`, `loja_id` nulo), routers `admin` e `admin_operacao` no lugar de `equipe`, handlers de erro com `codigo` e dependências `admin_autorizada`/`loja_autorizada_admin_altera` (#285 a #287) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md) — migration 0018 (`regras_preco.sem_juros_ate`), settings `MENSAGEM_PARTE_LIMITE` e `MENSAGEM_PAUSA_S` e a ligação em `criar_processador`/`montar_processar_conversa` (M27) ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [022-mais-conversas-simultaneas](../specs/022-mais-conversas-simultaneas/prd.md) — `Settings.worker_max_jobs` (`WORKER_MAX_JOBS`), `WorkerSettings.max_jobs`, janela do debounce de 6 s e `janela_s` repassado por `criar_processador`/`montar_processar_conversa` (#382) ([tech-spec](../specs/022-mais-conversas-simultaneas/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md) — migration 0019 (`regras_preco.desconto_teto_pct`) (M35) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [025-chave-erp-por-loja](../specs/025-chave-erp-por-loja/prd.md) — migration 0020 (`credencial_erp`), `infra/mercadophone.py` (fábrica por loja), `CHAVE_MESTRA_SEGREDOS` nas settings, `get_cofre_segredos` e novos providers em `dependencias.py` (M36) ([tech-spec](../specs/025-chave-erp-por-loja/tech-spec.md)).
- [027-cloudflare-protecao-backup](../specs/027-cloudflare-protecao-backup/prd.md) — `TURNSTILE_SECRET` em `Settings`, `get_verificador_humano` em `dependencias.py` e o `X-Real-IP` do `CONFIAR_PROXY` (#437) ([tech-spec](../specs/027-cloudflare-protecao-backup/tech-spec.md)).
- [028-negociacao-troca-nome](../specs/028-negociacao-troca-nome/prd.md) — migration 0021 (`troca_loja`), `TrocaLojaRow` em `models.py`, `RepositorioConfigLojaSql.obter/salvar_tabela_troca` com a opção e `Lead.nome` na consulta de `RepositorioProcessamentoSql.conversa` (M38) ([tech-spec](../specs/028-negociacao-troca-nome/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md) — migration 0022 (conversa única por lead), `TravaRedis.renovar`, `fila_trava_ttl_s`/`fila_trava_renovacao_s`, `job_timeout` e o cron `varredura_sem_resposta` no worker, `criar_recuperacao_turno`/`criar_varredura_sem_resposta` na composição ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [032-retorno-ia-opcoes](../specs/032-retorno-ia-opcoes/prd.md) — migration 0023 (opções do retorno da IA em `config_followup`), `composicao.montar_redator_followup` e o redator, os canais e o painel passados ao `RetornarIA` em `infra/ganchos/retorno_ia.py` ([tech-spec](../specs/032-retorno-ia-opcoes/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md) — migration 0024 (`apontamentos`, `regras_equipe`), `ApontamentoRow`/`RegraEquipeRow` em `models.py`, os dois routers novos em `main.py`, os `get_casos_*` em `dependencias.py` e o `LeitorRegrasEquipePorFabrica` passado nas três composições ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md) — migration 0025 (`horario_ia`), `HorarioIaRow` em `models.py`, o `horario_ia_router` em `main.py`, `get_configurar_horario_ia` em `dependencias.py`, o `RepositorioHorarioIaSql` na `montar_guarda`, `criar_retomada_horario` e o cron `retomada_horario` no worker ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [035-eval-proximo-turno](../specs/035-eval-proximo-turno/prd.md) — `infra/teste_perfil.py` passa a importar `evals.passo` (casos de passo) no lugar de `evals.rodar`/`evals.roteiro_power` (M45, EQ-221) ([tech-spec](../specs/035-eval-proximo-turno/tech-spec.md)).
- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md) — migration 0026 (`eval_*`), `Eval*Row` em `models.py`, o `eval_admin_router` em `main.py`, `get_pedir_rodada` e companhia em `dependencias.py`, `RepositorioEvalPorSessao`, `criar_executar_rodada_eval` e `criar_marcador_de_interrompidas` em `composicao.py` e o job `executar_rodada_eval` no `worker.py` ([tech-spec](../specs/036-curadoria-eval/tech-spec.md)).
- [038-taxas-erp](../specs/038-taxas-erp/prd.md) — migration 0027 (colunas de taxas em `conexao_erp`), `ConexaoErpRow` em `models.py`, `RepositorioConexaoErpSql.registrar_taxas`, `get_fontes_taxas_erp`/`get_sincronizar_estoque_erp` em `dependencias.py` e `montar_sincronizar_estoque_erp(fontes_taxas=...)`/`criar_sincronizador_erp` em `composicao.py` ([tech-spec](../specs/038-taxas-erp/tech-spec.md)).
- [044-ia-liga-desliga](../specs/044-ia-liga-desliga/prd.md) — migration 0028 (`lojas.ia_pausada`), `Loja.ia_pausada` em `models.py`, `ia_loja_router` em `main.py` e `get_casos_ia_loja` em `dependencias.py` ([tech-spec](../specs/044-ia-liga-desliga/tech-spec.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md) — migration 0030, `perfis_atendimento` sem teste e `mensagens.perfil_versao_id` em `models.py`, fim do job `testar_perfil_atendimento` e do cron `varrer_testes_perfil` no worker, fim de `infra/teste_perfil.py` e da fila do perfil ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md) — migration 0029 (`cadastro_erp_*` e colunas `ultimo_bom_*`), `CadastroErp*Row` em `models.py`, cron `sugerir_cadastro_erp` no `WorkerSettings`, `RepositorioCadastroErpSql` na `montar_sincronizar_estoque_erp` e `RegrasCadastroPorFabrica` em `criar_processador`, settings `CADASTRO_ERP_*` e `criar_llm_cadastro` ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md) — migration 0031 (`usuarios.papel`, `vendedor_id`, `nome`), `acessos_router` em `main.py`, `loja_autorizada_equipe`, `get_casos_acessos`, `get_casos_config` (gancho de desativar o login do vendedor removido) e `get_abrir_sessao` em `dependencias.py` ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [047-conversas-atendente](../specs/047-conversas-atendente/prd.md) — migration 0032 (`leads_vistos`, `leads.vendedor_atribuido_em` e o gatilho), `LeadVisto` em `models.py`, `VistosLeadSql` na composição (`montar_casos_painel`), `painel_visto_router` em `main.py` e `loja_autorizada_equipe_admin_altera` em `dependencias.py` ([tech-spec](../specs/047-conversas-atendente/tech-spec.md)).
- [049-telas-cadastro-erp](../specs/049-telas-cadastro-erp/prd.md) — o `cadastro_erp_router` em `main.py`, `get_casos_cadastro_erp` e `get_alertas_cadastro` em `dependencias.py`, `montar_casos_cadastro_erp` com os casos novos em `infra/cadastro_erp.py` e os handlers de erro com `codigo` em `http/erros.py`; sem migration nem settings novas ([tech-spec](../specs/049-telas-cadastro-erp/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md) — migration 0033 (`perfil_loja.horario_observacao` e a conversão do texto antigo), `PerfilLojaRow` em `models.py`, o `horario_loja_router` em `main.py` (30 routers), `LeitorHorarioLojaSql` na fiação de `get_metricas_agente` em `dependencias.py` ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [055-correcoes-cadastro-erp](../specs/055-correcoes-cadastro-erp/prd.md) — `CADASTRO_ERP_MODELO` passa a padrão vazio (usa `LLM_MODEL`; `settings.py` e `criar_llm_cadastro` em `infra/llm.py`) (tarefa EQ-424, subtarefa EQ-426) ([tech-spec](../specs/055-correcoes-cadastro-erp/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md) — cron `lembrete_visita` e `composicao.criar_lembretes_visita` (sem migration, sem variável nova) ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
