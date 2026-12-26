# Banco de dados (Postgres) e dados no Redis

> Código: `backend/app/adapters/outbound/db/` (modelos e repositórios), `backend/migrations/versions/` (0001 a 0033), `backend/app/adapters/outbound/barramento/`, `backend/app/adapters/outbound/auth/{sessoes,limite}.py`, `backend/app/infra/fila.py`, `backend/app/adapters/outbound/canal/enviadas.py`.

Este documento descreve **o que o sistema guarda e onde**. Para a visão de camadas do backend veja [architecture.md](architecture.md); para como as migrations são ligadas ao app veja [apps/nucleo-backend.md](apps/nucleo-backend.md).

---

## 1. Visão geral (para quem não é técnico)

O sistema tem dois "armazéns":

- **Postgres** é o **arquivo de pastas da loja**: tudo o que não pode ser perdido. Cada loja tem a sua pasta lógica (identificada por um código, o `loja_id`) e dentro dela ficam os clientes que chamaram (leads), as conversas, cada mensagem trocada, a "ficha" do que o cliente quer, o histórico de tudo o que a IA fez (eventos) e a configuração da loja (preços, taxas, tabela de troca, estoque, vendedores, logins).
- **Redis** é a **mesa do balcão**: coisas rápidas e passageiras. Quem está logado agora, quantas senhas erradas alguém digitou, a fila de conversas esperando a IA responder, avisos "ao vivo" para o painel. Se a mesa for limpa, ninguém perde dado de negócio: no máximo as pessoas precisam entrar de novo.

Analogia: o Postgres é o **arquivo morto organizado** (cada loja com a sua gaveta, trancada para as outras lojas). O Redis é o **quadro branco do balcão**, onde se anota o que está acontecendo agora e se apaga depois.

Como uma conversa vira linhas no banco (resumo):

1. O cliente manda uma mensagem. Se é a primeira vez, nasce um **lead** (o contato) e uma **conversa**; a mensagem vira uma linha em **mensagens**.
2. A IA lê a conversa, consulta o estoque e as regras da loja, e vai guardando o que entendeu numa **ficha** (cada alteração salva uma nova versão, sem apagar a anterior).
3. Tudo o que acontece (ferramenta usada, etapa do kanban que mudou, vendedor que assumiu, custo da chamada ao LLM) vira um **evento**. É a "caixa-preta" do atendimento, e dela saem as métricas do painel de desempenho.
4. O vendedor assume ou devolve a conversa: muda o **dono** do lead e isso também vira evento.

---

## 2. Diagrama ER completo

34 tabelas de negócio descritas aqui (a migration 0033 não criou tabela: só `perfil_loja.horario_observacao` e a conversão do texto antigo de `horarios`; a migration 0032 criou `leads_vistos` e acrescentou `leads.vendedor_atribuido_em` com um gatilho; a migration 0031 não criou tabela: só 3 colunas em `usuarios`, os papéis gerente/vendedor; a migration 0030 não criou tabela: reformou `perfis_atendimento` e acrescentou `mensagens.perfil_versao_id`; a migration 0029 criou `cadastro_erp_regras` e `cadastro_erp_pendentes`; a 0028 não criou tabela: só a coluna `lojas.ia_pausada`; a migration 0027 também não: só 4 colunas em `conexao_erp`; as 4 `eval_*` vieram na migration 0026, `horario_ia` veio na migration 0025, `apontamentos` e `regras_equipe` vieram na migration 0024, `troca_loja` na 0021, `credencial_erp` na 0020 e as 3 `qualidade_*` na 0016; mais `alembic_version`, controlada pelo Alembic; `rastro_turno` e `fotos_estoque`, criadas na migration 0010, ainda não têm seção neste documento: veja a pegadinha **Documentação do banco atrasada em relação à migration 0010** na seção 8). `lojas` é a raiz: todas as outras apontam para ela com `ON DELETE CASCADE`.

```mermaid
erDiagram
    lojas ||--o{ vendedores : "tem"
    lojas ||--o{ leads : "recebe"
    lojas ||--o{ conversas : "possui"
    lojas ||--o{ mensagens : "possui"
    lojas ||--o{ fichas : "possui"
    lojas ||--o{ eventos : "possui"
    lojas ||--o| perfil_loja : "configura"
    lojas ||--o| regras_preco : "configura"
    lojas ||--o| pagamento_loja : "configura"
    lojas ||--o| config_followup : "configura"
    lojas ||--o| horario_ia : "horario da IA (sem linha = 24h)"
    lojas ||--o| conexao_erp : "configura"
    lojas ||--o| credencial_erp : "chave do ERP (cifrada)"
    lojas ||--o| cadastro_erp_regras : "regras de cadastro do ERP (sem linha = padrao)"
    lojas ||--o{ cadastro_erp_pendentes : "itens do ERP que esperam a loja"
    lojas ||--o{ taxas : "configura"
    lojas ||--o{ tabela_troca : "configura"
    lojas ||--o| troca_loja : "opções da troca"
    lojas ||--o{ estoque_local : "guarda"
    lojas ||--o{ mapeamento_sku : "guarda"
    lojas ||--o{ usuarios : "tem login"
    lojas ||--o| onboarding_lojas : "respostas do onboarding"
    lojas ||--o{ perfis_atendimento : "versoes do perfil de atendimento"
    usuarios |o--o{ perfis_atendimento : "enviou (SET NULL)"
    vendedores |o--o| usuarios : "login do vendedor (SET NULL, um por vendedor)"
    perfis_atendimento |o--o{ mensagens : "versao que valia na resposta da IA (SET NULL)"
    lojas ||--o{ qualidade_conversas : "resultado da analise diaria da IA"
    qualidade_conversas ||--o{ qualidade_violacoes : "violacoes achadas (CASCADE)"
    usuarios |o--o{ qualidade_violacoes : "marcou nao e erro (SET NULL)"
    lojas ||--o{ apontamentos : "erros que a loja aponta na IA"
    lojas ||--o{ regras_equipe : "regras da equipe para a loja"
    eval_rodadas ||--o{ eval_itens : "casos executados (CASCADE)"
    eval_rodadas ||--o{ eval_marcacoes : "Concordo/Discordo (CASCADE)"
    usuarios |o--o{ eval_rodadas : "disparou (SET NULL)"
    usuarios ||--o{ eval_marcacoes : "marcou"
    usuarios ||--o{ eval_decisoes_caso : "decidiu"
    conversas |o--o{ apontamentos : "(SET NULL)"
    mensagens |o--o{ apontamentos : "(SET NULL)"
    usuarios |o--o{ apontamentos : "apontou / decidiu (SET NULL)"
    apontamentos |o--o{ regras_equipe : "originou (SET NULL)"
    vendedores |o--o{ leads : "atende (SET NULL)"
    leads ||--o{ leads_vistos : "visto por login (CASCADE)"
    usuarios ||--o{ leads_vistos : "abriu (CASCADE)"
    leads ||--o| conversas : "tem uma (indice unico)"
    conversas ||--o{ mensagens : "contem"
    leads ||--o{ fichas : "versoes da ficha"
    leads |o--o{ eventos : "historico (SET NULL)"

    lojas {
        uuid id PK
        string nome
        timestamptz criado_em
        string situacao_agente
        timestamptz onboarding_enviado_em
        bool ia_pausada
        bool perfil_atendimento_ativo
    }
    perfis_atendimento {
        uuid id PK
        uuid loja_id FK
        int numero
        string situacao
        jsonb respostas
        text motivo_recusa
        jsonb teste
        timestamptz criado_em
        timestamptz decidido_em
        timestamptz aprovado_em
        uuid enviado_por FK "SET NULL"
        timestamptz aceite_em
        text aceite_texto
    }
    onboarding_lojas {
        uuid loja_id PK
        jsonb respostas_negocio
        jsonb abas_adiadas "sem uso desde a spec 061"
        timestamptz atualizado_em
    }
    vendedores {
        uuid id PK
        uuid loja_id FK
        string nome
        string telefone
        text codigo_erp
        numeric peso_percentual
        bool ativo
    }
    leads {
        uuid id PK
        uuid loja_id FK
        string telefone
        string canal
        string etapa
        string dono
        uuid vendedor_id FK
        timestamptz vendedor_atribuido_em "gatilho; nulo = antes da 0032"
        bigint erp_cliente_id
        bigint erp_orcamento_id
    }
    leads_vistos {
        uuid lead_id PK,FK
        uuid usuario_id PK,FK
        timestamptz visto_em
    }
    conversas {
        uuid id PK
        uuid loja_id FK
        uuid lead_id FK
        string canal
    }
    mensagens {
        uuid id PK
        uuid loja_id FK
        uuid conversa_id FK
        string direcao
        string autor
        string tipo
        text conteudo
        text transcricao
        string id_externo
        uuid perfil_versao_id FK "SET NULL"
    }
    fichas {
        uuid id PK
        uuid loja_id FK
        uuid lead_id FK
        int versao
        jsonb dados
    }
    eventos {
        uuid id PK
        uuid loja_id FK
        uuid lead_id FK
        string tipo
        jsonb payload
    }
    perfil_loja {
        uuid loja_id PK
        string nome_exibicao
        jsonb horarios "formato canonico: dia -> HH:MM-HH:MM"
        string horario_observacao
        bool responder_em_audio
        bool nota_fiscal
        string garantia_novo
        string outras_informacoes
    }
    regras_preco {
        uuid loja_id PK
        int max_parcelas
        numeric desconto_teto
        numeric desconto_degrau
        numeric desconto_teto_pct
        string regra_debito
        numeric desconto_debito_pct
        int sem_juros_ate
    }
    pagamento_loja {
        uuid loja_id PK
        bool aceita_pix
        string chave_pix_tipo
        string[] moedas
    }
    taxas {
        uuid id PK
        uuid loja_id FK
        string chave
        string bandeira
        numeric taxa_pct
    }
    tabela_troca {
        uuid id PK
        uuid loja_id FK
        string marca
        string modelo
        int capacidade_gb
    }
    estoque_local {
        uuid id PK
        uuid loja_id FK
        string sku
        numeric preco_pix
        int quantidade
        bigint erp_produto_id
    }
    mapeamento_sku {
        uuid id PK
        uuid loja_id FK
        string sku_externo
    }
    config_followup {
        uuid loja_id PK
        bool ligado
        jsonb horas_por_etapa
        int retorno_ia_minutos
        bool retorno_apos_fala_vendedor
        bool retorno_cliente_calado
        int retorno_calado_minutos
    }
    horario_ia {
        uuid loja_id PK
        jsonb dias "7 itens: faixa ou null"
        timestamptz atualizado_em
    }
    conexao_erp {
        uuid loja_id PK
        string provedor
        bigint system_unit_id
        jsonb ultimo_relatorio
        boolean usar_taxas_erp
        boolean taxas_do_erp
        timestamptz taxas_sincronizadas_em
        jsonb taxas_avisos
        int ultimo_bom_importados
        timestamptz ultimo_bom_em
    }
    cadastro_erp_regras {
        uuid loja_id PK
        jsonb regras
        jsonb vistos
        timestamptz vistos_em
        date sugestoes_dia
        int sugestoes_qtd
        timestamptz atualizado_em
    }
    cadastro_erp_pendentes {
        uuid id PK
        uuid loja_id FK
        bigint erp_produto_id
        string sku
        char assinatura
        jsonb item
        jsonb motivos
        jsonb parcial
        jsonb sugestao
        string status_sugestao
        timestamptz criado_em
        timestamptz sugerido_em
    }
    credencial_erp {
        uuid loja_id PK
        string provedor
        string tipo
        bytea valor_cifrado
        timestamptz atualizada_em
    }
    troca_loja {
        uuid loja_id PK
        boolean mostrar_valor_troca
    }
    apontamentos {
        uuid id PK
        uuid loja_id FK
        uuid conversa_id FK "SET NULL"
        uuid mensagem_id FK "SET NULL"
        uuid usuario_id FK "SET NULL"
        string origem
        text texto_original "copia"
        text correcao
        text motivo
        string situacao
        text nota_equipe
        uuid decidido_por FK "SET NULL"
        timestamptz decidido_em
    }
    regras_equipe {
        uuid id PK
        uuid loja_id FK
        text texto
        uuid apontamento_id FK "SET NULL"
        uuid criado_por FK "SET NULL"
    }
    eval_rodadas {
        uuid id PK
        string situacao
        text motivo
        uuid disparada_por FK "SET NULL"
        jsonb modelos
        int total_itens
        int itens_concluidos
        int aprovados
        numeric custo_usd
        bool conta_no_limite
        jsonb avisos
        timestamptz criada_em
        timestamptz iniciada_em
        timestamptz concluida_em
    }
    eval_itens {
        uuid id PK
        uuid rodada_id FK
        string item_id
        string tipo
        text titulo
        string caso_hash
        string gravidade
        string situacao
        numeric taxa
        bool aprovado
        jsonb caso
        jsonb tentativas
    }
    eval_marcacoes {
        uuid id PK
        uuid rodada_id FK
        string item_id "sem FK"
        smallint tentativa
        string alvo
        string alvo_id
        bool concorda
        text comentario
        uuid admin_id FK
        timestamptz marcada_em
    }
    eval_decisoes_caso {
        string caso_id PK
        string caso_hash
        string situacao
        string gravidade
        jsonb rubrica
        text comentario
        uuid admin_id FK
        timestamptz atualizada_em
    }
    usuarios {
        uuid id PK
        uuid loja_id FK "nulo no admin"
        string email UK
        text senha_hash
        bool admin
        bool equipe "sem uso desde a 0017"
        string papel "gerente ou vendedor; nulo no admin"
        uuid vendedor_id FK "nulo; login ligado ao vendedor"
        text nome
    }
    qualidade_dias {
        date dia PK
        timestamptz analisado_em
        int conversas
    }
    qualidade_conversas {
        uuid id PK
        date dia
        uuid loja_id FK
        uuid lead_id "sem FK"
        uuid conversa_id "sem FK"
        string modelo
        numeric custo_usd
        bool custo_sem_base
    }
    qualidade_violacoes {
        uuid id PK
        uuid resultado_id FK
        string metrica
        string checagem
        int turno_indice
        text motivo
        jsonb trecho
        uuid nao_e_erro_por FK
        timestamptz nao_e_erro_em
    }
```

Agrupamento lógico:

| Grupo | Tabelas |
|---|---|
| Raiz (tenant) | `lojas` (inclui a situação do agente: liberado ou não) |
| Atendimento (dados "vivos") | `leads`, `conversas`, `mensagens`, `fichas`, `eventos`, `leads_vistos` (quando cada login abriu cada conversa; **sem `loja_id`**) |
| Equipe | `vendedores`, `usuarios` |
| Onboarding guiado | `onboarding_lojas` (respostas de "Sobre o seu negócio"; a coluna `abas_adiadas` ficou sem uso) |
| Perfil de atendimento | `perfis_atendimento` (versões do perfil de voz da loja; o liga/desliga fica em `lojas`) |
| Erros apontados e regras da equipe | `apontamentos` (o que a loja aponta na IA e a decisão da equipe), `regras_equipe` (regras por loja que entram no prompt) |
| Curadoria do eval (só admin) | `eval_rodadas`, `eval_itens`, `eval_marcacoes`, `eval_decisoes_caso` (rodadas do eval de passo, o que o admin marcou no juiz e a decisão por caso; **sem `loja_id`**: é da plataforma) |
| Qualidade da IA (só admin) | `qualidade_dias`, `qualidade_conversas`, `qualidade_violacoes` (resultado da análise diária das conversas reais; quem vê é o admin geral, `usuarios.admin`) |
| Configuração da loja (painel) | `perfil_loja`, `regras_preco`, `pagamento_loja`, `taxas`, `tabela_troca`, `troca_loja` (opções da troca: mostrar o valor do usado), `config_followup`, `horario_ia` (em que dias e horas a IA atende; sem linha = 24h) |
| Estoque e ERP | `estoque_local`, `mapeamento_sku`, `conexao_erp`, `credencial_erp` (a chave do ERP de cada loja, cifrada), `cadastro_erp_regras` (as regras de cadastro da loja) e `cadastro_erp_pendentes` (a fila de itens que esperam a loja) |

Convenção dos modelos (`backend/app/adapters/outbound/db/models.py`): PK `uuid` gerada no Python (`uuid.uuid4`) nas tabelas com várias linhas por loja; nas tabelas de configuração "uma linha por loja" a PK **é** o `loja_id`. Datas sempre `timestamptz`. Dinheiro sempre `Numeric` (nunca float). Os nomes de constraints seguem o `NAMING_CONVENTION` (`models.py:28`): `pk_<tabela>`, `fk_<tabela>_<coluna>_<tabela_ref>`, `ck_<tabela>_<nome>`, `ix_<coluna>`. Atenção: as UNIQUE declaradas com `name=` explícito mantêm o nome curto literal (ex.: `contato`, `loja_sku`); veja a seção 8.

---

## 3. Tabelas

Legenda das colunas: **Nulo?** = aceita NULL; **Padrão** = `server_default` do banco (ou "app" quando o padrão vem do Python).

### 3.1 `lojas`

**Para que serve:** a loja (tenant). É a raiz de tudo; apagar uma loja apaga todos os seus dados em cascata.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app (`uuid4`) | PK. É o `loja_id` usado em todas as outras tabelas. |
| `nome` | varchar(200) | não | | Nome interno da loja (diferente de `perfil_loja.nome_exibicao`). |
| `criado_em` | timestamptz | não | `now()` | Criação. |
| `situacao_agente` | varchar(30) | não | `'aguardando_onboarding'` | Se a IA atende clientes reais desta loja (migration 0011). Valores: `aguardando_onboarding`, `aguardando_liberacao`, `liberado`, `suspenso` (enum `SituacaoAgente` em `app/domain/onboarding.py`). Só `liberado` faz a IA responder (fora do simulador do painel). Veja [apps/onboarding.md](apps/onboarding.md). |
| `ia_pausada` | boolean | não | `false` | O dono desligou a IA em Ajustes (migration 0028, spec 044). **Separada de `situacao_agente`**: a IA só atende cliente real com `situacao_agente = liberado` **e** `ia_pausada = false`; `SituacaoLojasSql.definir` (liberar e suspender) nunca a toca, então a escolha do dono sobrevive a suspender e liberar de novo. Lojas existentes nasceram `false`. Escrita por `SituacaoLojasSql.definir_pausa` (`PUT /lojas/{id}/ia`); lida por `obter` (a `GuardaLiberacao`) e por `listar` (`GET /admin/lojas`). Aceita ser gravada em qualquer situação: só vale com a loja liberada. Veja [apps/onboarding.md](apps/onboarding.md). |
| `onboarding_enviado_em` | timestamptz | sim | | Quando o dono apertou "Enviar onboarding". Nunca é apagado ao liberar ou suspender (`SituacaoLojasSql.definir` com `enviado_em=None` preserva a data). |
| `perfil_atendimento_ativo` | boolean | não | `true` | O perfil de atendimento da loja está ligado? (migration 0012). Lojas existentes ficam ligadas e sem versão = padrão da Power. Escrito por `RepositorioPerfisSql.definir_ativo` (`POST .../perfil-atendimento/ativar` e `/desativar`). Veja [apps/perfil-atendimento.md](apps/perfil-atendimento.md). |

- **Chaves/índices:** `pk_lojas`.
- **Constraints:** `ck_lojas_situacao_agente_valida` (`situacao_agente IN ('aguardando_onboarding', 'aguardando_liberacao', 'liberado', 'suspenso')`).
- **FKs:** nenhuma (é a raiz).
- **Quem escreve:** `RepositorioLojasSql.criar` (`db/config.py:57`), usado por `scripts/criar_loja.py` e `app/infra/seed.py` (loja demo com `LOJA_DEMO_ID` fixo; o seed força `situacao_agente = liberado` a cada execução). Não existe `POST /lojas` (cadastro público não existe). `situacao_agente` e `onboarding_enviado_em` mudam por `SituacaoLojasSql.definir` (`db/onboarding.py`): o dono envia pelo painel (`POST /lojas/{id}/onboarding/enviar`) e a equipe libera/suspende por `scripts/liberar_loja.py`. `ia_pausada` muda só por `SituacaoLojasSql.definir_pausa`, chamado por `PUT /lojas/{id}/ia` (o dono, ou o admin ao abrir a loja).
- **Quem lê:** `RepositorioLojasSql.existe` (`db/config.py`; um `get` por PK); `RepositorioUsuariosSql` (join para trazer `Loja.nome` e `Loja.situacao_agente` junto do usuário, que alimenta `GET /auth/eu`); `SituacaoLojasSql.obter`/`listar`/`por_email` (`db/onboarding.py`; a trava `GuardaLiberacao` lê a situação **e `ia_pausada`** a cada turno; `obter` devolve `SituacaoAtual(situacao, enviado_em, pausada)`).

### 3.2 `vendedores`

**Para que serve:** pessoas da loja que recebem leads (distribuição por peso) e assumem conversas.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `nome` | varchar(200) | não | | Nome do vendedor. |
| `telefone` | varchar(32) | sim | | WhatsApp para o aviso de handoff. |
| `codigo_erp` | text | sim | | Código do vendedor no ERP (migration 0007). |
| `peso_percentual` | numeric(5,2) | não | `0` | Fatia dos leads (0 a 100); a soma dos ativos é validada na camada de config, não no banco. |
| `ativo` | boolean | não | `true` | Fora da distribuição quando `false`. |
| `criado_em` | timestamptz | não | `now()` | Também define a ordem de exibição (veja abaixo). |

- **Constraints:** `ck_vendedores_peso_valido` (`peso_percentual >= 0 AND <= 100`).
- **FKs:** `loja_id` -> `lojas.id` **CASCADE**.
- **Índices:** nenhum além da PK (listagens filtram por `loja_id` sem índice próprio; volume pequeno).
- **Referenciada por:** `leads.vendedor_id` (SET NULL) e, desde a 0031, `usuarios.vendedor_id` (SET NULL, um login por vendedor): o login do vendedor aponta para a linha daqui; ao desativar o vendedor, o login de papel `vendedor` ligado é desativado junto (`DesativarAcessosDeVendedores`). O gerente também pode ganhar uma linha aqui, com `peso_percentual = 0`, no primeiro "assumir".
- **Quem escreve:** `RepositorioVendedoresSql` (`db/config.py`): `substituir` (salva a lista do painel: cria/atualiza e **desativa** os ausentes, nunca apaga), `criar_do_erp`, `atualizar_do_erp` (sincronização de vendedores do ERP); seed (`infra/seed.py`).
- **Quem lê:** `LeitorVendedoresSql.pesos_ativos` (validação de pesos), `listar`; `AtribuicoesLeadSql` (`db/distribuicao.py`) conta leads por vendedor; `RepositorioPainelSql` faz outer join para trazer o nome do vendedor no card.
- **Pegadinha:** `substituir` define `criado_em = agora + i microssegundos` para preservar a ordem da lista enviada pelo painel.

### 3.3 `leads`

**Para que serve:** o contato (cliente) que escreveu para a loja, com sua etapa no kanban e quem o atende (IA ou vendedor). Um lead por `(loja, canal, telefone)`.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `nome` | varchar(200) | sim | | Nome do cliente (preenchido por `definir_nome_se_vazio`, truncado em 200). |
| `telefone` | varchar(32) | não | | Identificador do contato **no canal**: telefone no WhatsApp; id de sessão no webchat (chat do Simulador; a barra de depuração acha o lead por `canal='webchat'` + `telefone=<sessão>`); desde a spec 057 todo lead `webchat` é **conversa de teste** e é filtrado na leitura (Kanban, lista, Hoje, SSE e Desempenho; nada é gravado no banco para marcar isso); id do usuário no Instagram. O nome da coluna é histórico. |
| `canal` | varchar(32) | não | | `whatsapp`, `webchat`, `instagram` (valor de `Canal`). Sem CHECK no banco. |
| `etapa` | varchar(32) | não | `'novo_contato'` | Etapa do kanban, **texto livre no banco** (veja seção 8). Valores do domínio: `novo_contato`, `interesse_identificado`, `interesse_qualificado`, `com_o_vendedor`, `venda_fechada` (`app/domain/kanban.py:13`). |
| `dono` | varchar(16) | não | `'ia'` | Quem atende: `ia` ou `vendedor`. |
| `vendedor_id` | uuid | sim | | FK para `vendedores`; só preenchido quando um vendedor foi atribuído/assumiu. |
| `vendedor_atribuido_em` | timestamptz | sim | | Quando o vendedor do lead **mudou para um vendedor** (migration 0032, spec 047). Gravada pelo gatilho `leads_atribuicao`, nunca pelo código. Nulo = atribuição anterior à 0032 (sem backfill), que a pendência trata como vista. Voltar ao `NULL` (devolver para a IA) **não** apaga a hora. |
| `erp_cliente_id` | bigint | sim | | Id do cliente no ERP após a exportação do handoff (0007). |
| `erp_orcamento_id` | bigint | sim | | Id do orçamento no ERP (0007). |
| `criado_em` | timestamptz | não | `now()` | Criação. No painel é a **data de início** da conversa e a base do filtro de período (spec 081); resetar apaga o lead, então a conversa recomeça com data nova. |
| `atualizado_em` | timestamptz | não | `now()` (e `onupdate=now()` só no ORM) | Última atualização (veja pegadinha). |

- **Constraints:** `UNIQUE contato (loja_id, canal, telefone)`; `ck_leads_dono_valido` (`dono IN ('ia','vendedor')`).
- **Índices:** `pk_leads`; `ix_leads_loja_id_etapa (loja_id, etapa)` (kanban por etapa).
- **Gatilho (0032):** `leads_atribuicao`, `BEFORE UPDATE OF vendedor_id ON leads FOR EACH ROW`, chama `leads_grava_atribuicao()` (plpgsql): se `NEW.vendedor_id IS NOT NULL` e `IS DISTINCT FROM OLD.vendedor_id`, faz `NEW.vendedor_atribuido_em = now()`. Pega todos os caminhos que atribuem (distribuição, assumir, avisar sem transferir, celular da loja) sem mexer em cada um.
- **FKs:** `loja_id` -> `lojas.id` **CASCADE**; `vendedor_id` -> `vendedores.id` **SET NULL** (apagar vendedor não apaga o lead).
- **Quem escreve:**
  - `RepositorioConversasSql.obter_ou_criar` (`db/conversas.py`): `INSERT ... ON CONFLICT DO NOTHING` em `(loja_id, canal, telefone)` para tolerar duas primeiras mensagens simultâneas; `definir_nome_se_vazio`.
  - `RepositorioProcessamentoSql.atualizar_etapa` (worker/IA).
  - `RepositorioPainelSql.mover_etapa`, `definir_dono`, `apagar_lead` (painel).
  - `AtribuicoesLeadSql.atribuir` (distribuição), `VinculosErpLeadSql.gravar` (ids do ERP).
- **Quem lê:** `RepositorioProcessamentoSql.obter_conversa`, `RepositorioPainelSql._consulta_leads` (kanban/inbox; desde a 0032 traz também `vendedor_atribuido_em` e a mensagem mais recente do lead, `max(mensagens.criado_em)`), `VistosLeadSql` (pendência), `RepositorioFollowupSql.listar_candidatos`, `AtribuicoesLeadSql`, `VinculosErpLeadSql.obter`, `LeitorMetricasSql` (novos leads e funil por `etapa`).
- **Pegadinha `atualizado_em`:** o `onupdate=func.now()` é do SQLAlchemy ORM; os repositórios usam `update(Lead)...values(...)` (Core) e **não** o ORM, e não há trigger no banco. Na prática `atualizado_em` só vale o instante da criação. Não confie nele como "última atividade" (use a última `mensagens.criado_em`).

### 3.4 `conversas`

**Para que serve:** o "fio" de mensagens de um lead num canal. Há **uma conversa por lead**, garantida pelo banco desde a migration 0022 (spec 031): `obter_ou_criar` faz `INSERT ... ON CONFLICT DO NOTHING` e lê a conversa do lead, então duas primeiras mensagens simultâneas do mesmo cliente novo acabam na mesma conversa.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. É o identificador usado na fila (job `processar_conversa`) e na trava. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `lead_id` | uuid | não | | FK para `leads`. |
| `canal` | varchar(32) | não | | Canal (repetido do lead). |
| `criado_em` | timestamptz | não | `now()` | Criação. |

- **Índices:** `pk_conversas`; `ix_conversas_lead_id (lead_id)` **único** (era não único até a migration 0022).
- **FKs:** `loja_id` -> `lojas` **CASCADE**; `lead_id` -> `leads` **CASCADE**.
- **Quem escreve:** `RepositorioConversasSql.obter_ou_criar`.
- **Quem lê:** `RepositorioProcessamentoSql.obter_conversa`, `RepositorioPainelSql` (última conversa do lead via `DISTINCT ON`), `RepositorioFollowupSql`, `RepositorioTranscricaoSql._dono`.

### 3.5 `mensagens`

**Para que serve:** cada mensagem trocada (entrada do cliente; saída da IA ou do vendedor). Também guarda a transcrição de áudios do cliente.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `conversa_id` | uuid | não | | FK para `conversas`. |
| `canal` | varchar(32) | não | | Canal da mensagem. |
| `direcao` | varchar(16) | não | | `entrada` (do cliente) ou `saida` (para o cliente). |
| `autor` | varchar(16) | não | `'cliente'` | `cliente`, `ia` ou `vendedor` (migration 0003). Padrão do repositório: `cliente` na entrada, `ia` na saída. |
| `tipo` | varchar(16) | não | `'texto'` | `texto`, `audio` ou `imagem`. |
| `conteudo` | text | sim | | Texto digitado/enviado. Em áudio do cliente é o que ele digitou (normalmente vazio). |
| `midia_url` | text | sim | | URL da mídia (imagem/áudio) servida pela API (`/midias/...`). |
| `transcricao` | text | sim | | Texto do áudio do cliente (STT), gravado pelo worker depois (migration 0004). |
| `id_externo` | varchar(255) | sim | | Id da mensagem no canal (WhatsApp/Instagram); base da idempotência. |
| `perfil_versao_id` | uuid | sim | | FK `perfis_atendimento.id` (`SET NULL`; migration 0030, spec 045). A **versão do perfil de atendimento que valia** na resposta da IA, lida do mesmo perfil que montou o prompt do turno. Só a saída da IA preenche; `NULL` = sem perfil, entrada, mensagem do vendedor, ou mensagem anterior à 0030. **Sem índice** (a consulta é por mensagem, `--mensagem` do `perfil_atendimento.py`). |
| `criado_em` | timestamptz | não | `now()` | Momento da gravação. Na mensagem do vendedor pelo painel é `datetime.now(UTC)` explícito. |

- **Constraints:** `UNIQUE canal_id_externo (canal, id_externo)`; `ck_mensagens_direcao_valida`, `ck_mensagens_autor_valido`, `ck_mensagens_tipo_valido`.
- **Índices:** `pk_mensagens`; `ix_mensagens_conversa_id_criado_em (conversa_id, criado_em)`.
- **FKs:** `loja_id` -> `lojas` **CASCADE**; `conversa_id` -> `conversas` **CASCADE**; `perfil_versao_id` -> `perfis_atendimento` **SET NULL**.
- **Idempotência:** `MensagemRepositorio.inserir_se_nova` (`db/repositorios.py`) faz `INSERT ... ON CONFLICT (canal, id_externo) DO NOTHING RETURNING id` e devolve `False` quando já existia (webhook reenviado não duplica). NULLs não colidem no Postgres, então mensagens **sem** `id_externo` (saídas da IA e do vendedor pelo painel) nunca são deduplicadas.
- **Quem escreve:** `RepositorioConversasSql.registrar_entrada` e `registrar_saida_vendedor` (vendedor que digita no celular da loja, idempotente por `id_externo`); `RepositorioProcessamentoSql.registrar_saida` (resposta da IA, com `perfil_versao_id` vindo de `MensagemSaida.perfil_versao_id`) e `salvar_transcricao`; `RepositorioPainelSql.registrar_mensagem_vendedor` (vendedor pelo painel).
- **Quem lê:** `RepositorioProcessamentoSql.entradas_novas` (cursor por `(criado_em, id)`), `RepositorioPainelSql.listar_mensagens`, `RepositorioFollowupSql.listar_candidatos` (última mensagem e direção), `LeitorMetricasSql` (volume, mapa de horário), scripts `amostrar_fila.py`/`checar_contagem.py`.

### 3.6 `fichas`

**Para que serve:** o **estado do atendimento** de um lead (o que o cliente quer, troca, pagamento, desconto liberado, marcos da conversa). É **versionado**: cada `salvar` insere uma linha nova com `versao + 1`; o estado atual é a maior versão. O histórico não é apagado.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `lead_id` | uuid | não | | FK para `leads`. |
| `versao` | integer | não | `1` | Número da versão (1, 2, 3...). Calculado no INSERT por subconsulta `coalesce(max(versao),0)+1`. |
| `dados` | jsonb | não | `'{}'::jsonb` | Estado serializado (forma abaixo). |
| `criado_em` | timestamptz | não | `now()` | Quando a versão foi gravada. |

- **Constraints:** `UNIQUE lead_id_versao (lead_id, versao)` (rejeita corrida entre dois salvamentos).
- **Índices:** `pk_fichas` e o índice da UNIQUE `(lead_id, versao)`.
- **FKs:** `loja_id` -> `lojas` **CASCADE**; `lead_id` -> `leads` **CASCADE** (o reset da conversa no painel apaga o lead e leva a ficha junto).
- **Quem escreve:** `RepositorioAtendimentoSql.salvar` (`db/atendimento.py`), com commit imediato (worker e API são processos distintos). **Quem lê:** `RepositorioAtendimentoSql.obter` (versão máxima), `RepositorioPainelSql._consulta_leads` (`DISTINCT ON (lead_id) ORDER BY versao DESC`, para mostrar proposta/ficha no card).

**Forma de `dados`** (`EstadoAtendimento.para_dict`, `backend/app/application/agente/estado.py:49`; `de_dict` tolera chaves ausentes):

| Chave | Conteúdo |
|---|---|
| `ficha` | `Ficha.para_dict()` (`app/domain/ficha.py:142`): `interesse` {`modelo`, `capacidade` (GB), `cor`, `sku_estoque_confirmado`, `condicao`}; `tem_troca` (bool ou null); `usado` {`modelo`, `capacidade`, `tela_danificada`, `traseira_danificada`, `carcaca_marcada`, `bateria_pct`, `camera_ok`, `outros_defeitos` (lista), `peca_trocada`, `avaliacao_na_loja`}; `data_prevista_compra` (ISO); `pagamento` {`tipo`, `parcelas`, `bandeira` (desde o M22 quase sempre `null`: a IA nunca a pergunta e o cartão sai pela maior taxa), `entrada` (string decimal)}. |
| `desconto_liberado` | string decimal (ex.: `"150.00"`); estado da escada de desconto. |
| `estoque_consultado`, `proposta_apresentada`, `handoff_solicitado` | booleanos de marcos (alimentam o kanban via `fatos_do_lead`). Spec 077: `proposta_apresentada` liga quando o valor é apresentado, na oferta ou na ficha. |
| `motivo_handoff` | texto ou null. |
| `devolvida_a_ia` | bool (padrão `false`; `de_dict` tolera a chave ausente). `true` depois que a conversa volta à IA (devolução manual ou automática); `false` quando a transferência acontece. Desde o M21 nenhuma regra lê o campo (a antiga trava `nao_transferido` saiu). |
| `ia_retornou`, `frase_retorno` | bool (padrão `false`) e texto ou null. M21: `ia_retornou` é `true` só na devolução **automática** (vendedor sem responder no prazo); a devolução manual grava `false`. `frase_retorno` é o que a IA diz ao voltar; desde a spec 054 ela é um fato na nota do turno (`retorno.antes`) e é apagada quando a 1ª resposta é entregue (`_Turno._entregar`), não por um gancho que cola o texto. |
| `reavisar_vendedor` | bool (padrão `false`). O cliente pediu uma pessoa depois do retorno: o vendedor é reavisado sem transferir; volta a `false` quando o aviso sai. |
| `acordo_avisado` | bool (padrão `false`). O vendedor já foi avisado do acordo fechado (uma vez só). |
| `brindes_pedidos` | lista de textos (até 5, 140 caracteres cada) com os brindes que o cliente pediu; vai ao resumo do vendedor. |
| `pedidos_fora_de_celular` | lista de textos (até 5, 140 caracteres cada; spec 080): trechos do cliente sobre o que não é celular que só avisaram o atendente; o mesmo não avisa de novo. A transferência esvazia. Ausente nos estados antigos (lê vazio). |
| `aviso_fora_de_celular` | lista de textos (spec 080): trechos ainda não enviados ao atendente (vazia = nada pendente); esvaziada quando o aviso sai ou na transferência. |
| `ultima_proposta` | objeto livre (resumo JSON da última proposta; alimenta o resumo do handoff). |
| `acordo` | snapshot do acordo fechado por `fechar_acordo`, ou null (cai se algo muda). |
| `troca_perguntada` | a IA já perguntou pelo aparelho de troca. |
| `assuntos_perguntados` | lista de textos (`troca`, `data`, `pagamento`, `parcelas`, `bandeira`, `entrada`) que a última resposta da IA perguntou; prova de que a resposta do cliente vale para gravar esses campos. Substituída a cada resposta; `de_dict` tolera a chave ausente (`[]`). Sem migration (vive no JSONB). |
| `perguntas_anteriores` | lista de textos (`capacidade`, `cor`, `orcamento`, `data`, `pagamento`, `parcelas`, `troca`, `estado_usado`, `retirada`: `AssuntoPergunta`, `app/domain/repeticao.py`) das perguntas da última resposta da IA; o turno seguinte confere se o cliente respondeu (M22). Substituída a cada resposta; `de_dict` tolera a chave ausente (`[]`). Sem migration (vive no JSONB). |
| `capacidade_ignorada` | bool (padrão `false`). M22: o cliente ignorou a pergunta da capacidade. Desde o M34 só registra (a faixa "a partir de" acabou). Volta a `false` quando a capacidade entra na ficha. Sem migration. |
| `estimativa_troca_dita` | bool (padrão `false`). M27: o valor estimado da troca (fim da avaliação do usado) já saiu numa resposta; não se repete. Gravado pelo gancho `preco_pedido` (spec 059: o gancho não cola mais a estimativa, e grava `true` quando o turno teve a estimativa fechada mesmo que a IA não a tenha dito); a resposta descartada o restaura. Sem migration. |
| `ultima_resposta_ia` | texto ou null. M27: a última resposta enviada pela IA, gravada pelo gancho `repeticao.depois`; dela vem a comparação que tira a frase com valor em R$ ou aviso de pré-análise já dita. Sem migration (estado antigo lê `null`). Spec 056: vazia = a IA ainda não respondeu, o que liga a abertura fixa (`turno/abertura.py`), que a grava junto. **Spec 076:** também é o texto em que o código procura a pergunta que o "sim" do cliente aceitou (`domain/aceite_da_pergunta.py::valores_aceitos`, via `provar_interesse`). |
| `valores_ditos` | lista de textos (padrão `[]`). Spec 056: os valores em R$ (`Decimal` em texto, `"5984.05"`) ditos em qualquer resposta da conversa, gravados pelo gancho `repeticao.depois`; o verificador `repeticao.falta` compara a resposta com eles, não só com a última. A resposta descartada o restaura. Sem migration (estado antigo lê `[]`). |
| `vezes_cor_pedida`, `cor_pedida_para` | inteiro (padrão `0`) e texto ou null. M34 (spec 023): quantas vezes `consultar_preco` pediu a cor e a chave `modelo\|capacidade\|condicao` da consulta; chave nova zera o contador. Sem migration (estado antigo lê `0` e `null`). |
| `preco_mostrado` | objeto `{"sku": texto, "preco_pix": "4800.00"}` ou null. M34: o preço exato que saiu para o cliente (gravado por `consultar_preco` com `status: preco`); referência da cor mais barata. |
| `oferta_cor_barata_feita` | lista de textos `modelo\|capacidade\|condicao` (padrão `[]`). M34: aparelhos em que a cor mais barata já foi oferecida (uma vez cada); a resposta descartada a restaura. Sem migration. |
| `cor_barata_oferecida` | objeto `{"sku", "cor", "no_lugar_de"}` ou null. Spec 077: a cor mais barata oferecida, enquanto o cliente não diz com qual cor fica; até lá nem oferta nem ficha saem. Sem migration. |
| `preco_pendente` | bool (padrão `false`). Spec 026: o cliente pediu o preço e o valor ainda não saiu; ligado e apagado por `turno/preco_pedido.py` (liga quando a `consultar_preco` bloqueia, pede a cor ou, spec 059, traz o `a_partir_de` com o preço pedido; apaga quando a resposta traz o valor exato ou a ficha sai; um `preco` que a IA não disse mantém a pendência); a resposta descartada mantém a pendência. Sem migration (estado antigo lê `false`). |
| `pedidos_sem_valor`, `pedido_valor_modelo` | inteiro (padrão `0`) e texto ou null. Spec 059: quantas mensagens do cliente pediram o preço do aparelho `pedido_valor_modelo` (ex.: `iPhone 16`) sem o valor exato ter saído; a 2ª libera o valor mesmo sem a data (`libera_no_segundo_pedido`). Somado por `turno/pedidos_preco.py`; zerado por `consultar_preco` quando sai o `preco` exato (depois de um `a_partir_de` fica); com outro modelo a contagem vira `min(contagem, 1)`. Sem migration (estado antigo lê `0` e `null`). |
| `oferecidos` | lista de objetos (padrão `[]`). Spec 069: os aparelhos que a última recomendação ofereceu, na ordem da lista: `{sku, modelo, capacidade_gb, condicao, cor, preco_pix (texto), posicao}` (`domain/escolha.Oferecido`). Gravado por `recomendar_aparelho` e `sugerir_upgrade`; cada recomendação substitui a anterior; só a fala que escolhe um deles prova o aparelho. `de_dict` tolera a chave ausente. Sem migration. |
| `ultimo_mostrado` | objeto ou null (padrão `null`). Spec 073: `{rotulo, sku}` do último aparelho concreto que uma ferramenta mostrou ao cliente (`consultar_estoque`, `confirmar_item`, `recomendar_aparelho`, `sugerir_upgrade`). É o aparelho de interesse da visita, não uma escolha do cliente. Sem migration (estado antigo vale `null`) |
| `visita_pedida`, `hora_visita_perguntada` | bool (padrão `false`). Spec 073: o cliente quer ver o aparelho ou fechar na loja; a hora da visita já foi perguntada uma vez. Sem migration (estado antigo vale `false`) |
| `turnos_sem_falar_da_visita` | inteiro (padrão `0`). Spec 073: turnos seguidos, com a visita pedida e não marcada, sem o cliente falar dela; no segundo o pedido é desligado. Sem migration (estado antigo vale `0`) |
| `visita` | objeto ou null (padrão `null`). Spec 073: `{data (ISO), hora ("HH:MM" ou null), periodo (manha, tarde, noite ou null), aparelho, sku, lembrete_em (ISO sem fuso, hora da loja, ou null), lembrete_enviado, cancelada, aviso_pendente, encerrada?}`. Gravada por `marcar_visita`; o fim da rodada desliga `aviso_pendente`; o cron do lembrete liga `lembrete_enviado` numa **nova versão** da ficha (`adapters/outbound/db/lembretes_visita.py`) |
| `fatos_cliente` | lista de objetos `{tipo, texto}` (padrão `[]`). Spec 075: o que o cliente contou sobre si (`para_quem`, `motivo`, `ocasiao`, `preferencia`), o trecho dele com até 120 caracteres; no máximo 8 (`domain/memoria.py`). Gravado por `anotar_contexto`; não decide nada. Sem migration (estado antigo lê `[]`) |
| `dia_marcado` | data ISO (`AAAA-MM-DD`) ou null. Spec 070: o dia da última linha do dia (`prompt.linha_do_dia`, "Mensagens de 19/12 (sexta-feira)") gravada na transcrição do LLM; quando o dia do turno é outro, o turno grava a linha de novo e atualiza este campo (uma versão nova de `fichas` por dia). `de_dict` tolera a chave ausente (estado antigo lê null: o próximo turno grava a linha). Sem migration. |
| `elogiado` | texto `modelo\|capacidade` (ex.: `iPhone 15\|256GB`) ou null. Spec 026: aparelho cuja escolha a IA já elogiou, gravado por `confirmar_item`; a mensagem de estado do turno seguinte manda não elogiar de novo. Sem migration (estado antigo lê `null`). |
| `tom_resposta`, `fonte_estilo`, `emoji_resposta` | texto ou null cada. `tom_resposta` (M19) é o tom efetivo do turno (`Registro`); spec 050 acrescentou `fonte_estilo` (`loja` ou `cliente`, de quem vem o estilo) e `emoji_resposta` (`nunca`, `um` ou `livre`), gravados por `turno/registro.py::processar` e zerados no turno sem estilo. Escolhem a versão e o emoji das perguntas prontas (`domain/perguntas.py`). Sem migration (estado antigo lê `null`: texto de sempre). |
| `uso_perguntado` | bool (padrão `false`). Spec 050: a pergunta do uso (ritmo consultivo) já foi feita nesta conversa e não se repete; ligado por `consultar_estoque` (etapa `uso`), `consultar_preco` (`FaltaDado("uso")`) e, desde a spec 052, pelo turno quando o objetivo final da rodada é `USO` (`_Turno._fechar_objetivo`). Sem migration (estado antigo lê `false`). |
| `nome_cliente` | texto ou null. Desde a spec 028 também nasce do **nome do perfil do WhatsApp** (só o primeiro nome, sem emoji, e só se parecer pessoa: `domain/nome_cliente.py`), gravado pelo gancho `registro` quando está vazio; o `registrar_cliente(nome)` dito pelo cliente sempre sobrescreve. |
| `nome_perguntado` | bool (padrão `false`). Spec 028: a IA já foi mandada perguntar "como posso te chamar?" (perfil sem nome de pessoa); só pergunta uma vez. **Spec 052:** quem liga é o turno (`_Turno._fechar_objetivo`) quando o objetivo final da rodada é `NOME`, no lugar do gancho `registro`, que dava a ordem. Sem migration (estado antigo lê `false`). |
| `passo_adiado` | objeto ou `null` (padrão `null`). Spec 052: o passo que perdeu para o nome, o valor do concorrente, o uso ou um "sem pergunta" (`passo`, `origem`, `detalhe`), retomado no turno seguinte pelo decisor; cai quando vira o objetivo ou outro candidato o substitui. Sem migration (estado antigo lê `null`). |
| `ficha_desatualizada` | bool (padrão `false`). Spec 028: um desconto mudou o valor **depois** da ficha de confirmação; enquanto `true`, `confirmar_pedido` recusa. `liberar_desconto` liga; `calcular_proposta` desliga. Sem migration (estado antigo lê `false`). Spec 077: o degrau novo passa a apagar a `confirmacao` e gravar a `oferta`; a flag só liga se o cliente já tinha visto a ficha. |
| `confirmacao` | `{"proposta": ..., "rodada": id}` da ficha de confirmação mostrada; ou null. |
| `oferta` | `{"proposta": ..., "rodada": id}` ou null (padrão). Spec 077: o valor oferecido ao cliente antes da ficha; a ficha só sai depois do aceite dele numa rodada seguinte. Cai quando a ficha, o desconto ou a proposta mudam e quando a resposta que a fez é descartada; continua no estado depois que a ficha sai. Sem migration (vive no JSONB; `de_dict` lê estado antigo como null). |
| `capacidade_perguntada` | objeto `{"modelo", "capacidade_gb", "pedida_gb", "fora": [[512, "orcamento"]], "recusada", "oferecido", "ja_oferecidos", "refazer", "outra_perguntada", "encerrada"}` ou null (padrão). Spec 078: a única capacidade que o código mandou a IA perguntar; o "sim" e a recusa do cliente são conferidos contra ela. Some quando a capacidade entra na ficha, o modelo muda ou o estoque muda. Sem migration (estado antigo lê `null`). |
| `pedido_confirmado` | o cliente aceitou a ficha numa rodada seguinte. |
| `desconto_pedido_antes` | o cliente pediu desconto antes da ficha. |
| `negociacao` | por que a negociação passou ao vendedor (motivo, pedido, liberado, teto) ou null. |

> Os dinheiros dentro do JSON são **strings** decimais (preservam precisão); nunca float.

### 3.7 `eventos`

**Para que serve:** log de auditoria e telemetria de cada lead. É a tabela mais "polivalente": alimenta a linha do tempo do lead no painel, as métricas de desempenho (`LeitorMetricasSql`), o controle de follow-up e **também guarda a transcrição do LLM** (sem migration extra). `lead_id` é nulo quando o lead foi apagado.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK para `lojas`. |
| `lead_id` | uuid | sim | | FK para `leads` (NULL após apagar o lead). |
| `tipo` | varchar(64) | não | | Discriminador do evento (tabela abaixo). Texto livre, sem CHECK. |
| `payload` | jsonb | não | `'{}'::jsonb` | Conteúdo, depende do `tipo`. |
| `criado_em` | timestamptz | não | `now()` | Momento. Os follow-ups gravam `criado_em` explícito (relógio do chamador). |

- **Índices:** `pk_eventos`; `ix_eventos_loja_id_criado_em (loja_id, criado_em)` (métricas por período); **índice parcial** `ix_eventos_followup_lead (lead_id, criado_em) WHERE tipo = 'followup'` (0006).
- **FKs:** `loja_id` -> `lojas` **CASCADE**; `lead_id` -> `leads` **SET NULL** (o evento sobrevive ao reset do lead, ficando órfão; veja pegadinhas).
- **Quem escreve:** `RegistroEventosSql.registrar` (`db/processamento.py`, usado pelo `ProcessarConversa`), `RepositorioPainelSql.mover_etapa/definir_dono/registrar_evento` (junto da mudança no `leads`, na mesma transação), `RegistroTentativasSql.registrar` (follow-up), `RepositorioTranscricaoSql` (`llm_mensagem`/`llm_cursor`), `scripts/popular_metricas_demo.py` (dados sintéticos marcados).
- **Quem lê:** `RepositorioPainelSql.listar_eventos` (últimos 200 por lead, `LIMITE_EVENTOS`), `ultimo_evento`, a CTE `etapa_mudou` da consulta de leads (`etapa_desde`); `RepositorioFollowupSql` (conta tentativas); `RepositorioTranscricaoSql`; `LeitorMetricasSql` (SQL cru sobre `payload`); `scripts/custos.py` (`llm_uso`).

**Tipos de evento e forma do `payload`** (conferidos no código):

| `tipo` | Quem grava | `payload` |
|---|---|---|
| `llm_mensagem` | `RepositorioTranscricaoSql._gravar` | `{"conversa_id", "seq", ...}` + `serializar_mensagem(MensagemLLM)`: papel, blocos (`texto`, `imagem` {media_type, dados_base64}, `chamada_ferramenta` {id, nome, entrada}, `resultado_ferramenta` {id_chamada, conteudo, erro}) e `bruto`. Uma linha por mensagem do LLM, em ordem de `seq`; só INSERT. Desde a spec 070 a mensagem de estado do turno **não é mais gravada** aqui (ela é montada uma vez por turno e vai ao LLM logo depois da fala, só na 1ª chamada do turno e na reescrita; só a linha do dia é gravada, quando o dia muda); as conversas anteriores mantêm os estados antigos, e o texto que a IA leu em cada chamada fica no rastro (`rastro_turno.dados.chamadas_llm[].estado_lido`). |
| `llm_cursor` | idem | `{"conversa_id", "criado_em" (ISO), "id"}`: até onde as entradas do cliente já foram consumidas (vale o último por `criado_em`). |
| `llm_uso` | `ProcessarConversa._registrar_uso` | `{"modelo", "entrada", "saida", "cache_leitura", "cache_escrita", "chamadas"}` (tokens somados da rodada) + opcionais `latencia_llm_ms`, `latencia_rodada_ms`, `tempo_resposta_ms` e `tempo_fila_ms` (spec 022: espera por vaga do worker depois de a janela do debounce vencer, em ms, nunca negativa; só quando o caso de uso recebe `janela_s` e o relógio de parede; rastros antigos não têm a chave). Base do custo e da latência. |
| `ferramenta` | `CatalogoFerramentas.executar` e fallback do orquestrador | `{"nome", "entrada", "resultado_resumido", "erro" (bool)}`. |
| `ferramenta_erro` | `CatalogoFerramentas._rodar` (executor; spec 029) e, como rede de segurança, `ProcessarConversa._executar` | `{"nome", "entrada", "traceback"}` (cauda do traceback, até 1500 caracteres). Só na falha inesperada depois da nova tentativa; estoque fora não grava. |
| `ia_calada` | `ProcessarConversa._processar` quando a situação da IA é `nao_liberada` (pausa do dono, suspensão ou aguardando liberação; spec 044) | `{"mensagem_id"}`: a última entrada consumida sem resposta; a varredura de mensagens sem resposta exclui essa entrada, então liberar ou religar só vale para as mensagens seguintes. |
| `etapa_mudou` | IA (`_recalcular_etapa`) e painel (`mover_etapa`) | `{"de", "para", "ator" (ia\|vendedor\|sistema), "motivo"}`. |
| `dono_mudou` | `CasosHandoff` (assumir/devolver/chamar_vendedor) | `{"dono": "ia"\|"vendedor"\|"vendedor:<uuid>", "vendedor_id"?, "motivo"?, "origem"?}`. `origem` vale `distribuicao`, `celular_da_loja` ou, desde o M21, `retorno_automatico` (a IA voltou sozinha). O cron do retorno usa estes eventos para achar a última ida ao vendedor (consulta sem índice próprio: ver pegadinhas). O campo `motivo` só existe quando a IA chamou o vendedor; as métricas de handoff usam `payload->>'motivo'`. |
| `handoff` | `ProcessarConversa._falha_llm`, o gancho `turno/falha_consulta.py` (spec 029) e, na spec 031, o gancho `turno/midia_nao_suportada.py` e `_Turno.transferir_por_falha` | `{"motivo": "falha_llm", "erro": <nome da exceção>}`, `{"motivo": "consulta_falhou"}` (a consulta da ferramenta falhou duas vezes), `{"motivo": "midia_nao_suportada"}` (vídeo, localização ou contato) ou `{"motivo": "turno_falhou"}` (2ª falha ou estouro do turno da mesma mensagem). |
| `turno_falhou` | `RecuperacaoTurnoSql.registrar_falha` (`db/recuperacao_turno.py`; spec 031) | `{"mensagem_id": <uuid da última entrada do cliente>, "causa": "erro" \| "tempo" \| "sem_resposta"}`. A contagem de falhas de uma mensagem é o número desses eventos do lead com a mesma `mensagem_id` (a regra `decidir_apos_falha` usa isso); a varredura também o lê para não repetir a mesma mensagem a cada minuto. O cancelamento por deploy **não** grava (não é falha). Sem migration. |
| `handoff_resumo` | `CasosHandoff.chamar_vendedor` | `ResumoHandoff.para_dict()` (`app/application/handoff.py:~165`): `motivo`, `aparelho_desejado`, `troca`, `valor_troca`, `proposta`, `valor_proposta`, `forma_pagamento`, `data_prevista`, `pendencias`, `observacoes`, `gerado_em`, `cor`, `sku`, `troca_condicao`, `troca_status`, `valor_aparelho`, `desconto`, `parcelas`, `valor_parcela`, `ultimas_mensagens_cliente`, `acordo` (objeto ou null), `conversa_com_ia` (bool: o aviso não transferiu a conversa) e `brindes_pedidos` (lista). Também gravado por `avisar_sem_transferir` (acordo fechado, retorno da IA e reaviso). Valores monetários como string.; spec 075: `sobre_o_cliente` (linhas do "Sobre o cliente"; ausente nos antigos). Spec 080: o pedido fora de celular (`fora_de_celular`) vai escrito dentro de `motivo` ("Pedido fora de celular: «...»"), sem chave nova, e o aviso sem transferir grava o evento sem chamar o LLM (`observacoes` nulo) |
| `erp_handoff` | `ExportarHandoffParaErp._gravar` | `{"ok", "cliente_id", "orcamento_id", "orcamento_editado", "avisos" (lista), "erro"}`. |
| `ia_retornou` | `RetornarIA` (`application/retorno_ia.py`, via `RegistroEventosSql`) | `{"minutos_espera", "dentro_do_horario", "motivo"}`: a IA voltou a atender (M21). `motivo` (M42) vale `espera` (o cliente escreveu e ficou sem resposta no prazo, com ou sem fala anterior do vendedor) ou `calado` (opção B: ninguém escreveu depois da transferência); evento antigo não tem a chave e conta como `espera`. `minutos_espera` conta da 1ª mensagem sem resposta (`espera`) ou da transferência (`calado`). |
| `followup` | `RegistroTentativasSql.registrar` | `{"tentativa": n, "etapa": "<etapa>"}`. Cada linha é uma tentativa enviada. |
| `visita_marcada`, `visita_remarcada`, `visita_cancelada` | `ferramentas/visita.py`, gravados pela rodada (spec 073) | `{data, hora, periodo, aparelho, lembrete_em}`; o cancelamento leva só `{data, hora}` |
| `lembrete_visita` | `EnviarLembretesVisita` (spec 073) | `{data, hora, periodo, lembrete_em}`: o lembrete da visita saiu |
| `erro_llm` | `ProcessarConversa._falha_llm` | `{"tipo": <nome da exceção>, "status"?, "modelo"?}`. |
| `limite_iteracoes` | orquestrador | `{"max_iteracoes"}`. |
| `resposta_descartada` | orquestrador | `{"mensagens_novas", "descartes_seguidos", "max_descartes", "texto"}`. |
| `objetivo_nao_cumprido` | `ProcessarConversa._Turno._fechar_objetivo` (spec 052) | `{"falta": "sem_pergunta" \| "duas_perguntas" \| "pergunta_proibida" \| "fora_do_conjunto"}` (o último desde a spec 067: nenhum dos assuntos livres da pergunta é o preferido nem uma alternativa, desde a 068 lidos todos de uma vez): a resposta saiu sem cumprir o objetivo do turno mesmo depois da reescrita (o código não cola nem corta a pergunta). Gravado só na falha. O evento `objetivo_do_turno` (`{"passo", "origem", "modo", "motivo", "pergunta_opcional", "alternativas", "assunto_escolhido"}`) **não** vai para esta tabela: só para o rastro da rodada. O `pergunta_acrescentada` (M28) deixou de existir. |
| `conferencia_nao_cumprida` | `ProcessarConversa._Turno._entregar` (spec 054) | `{"faltas": [<id>, ...]}`: o texto que saiu ainda falha algum verificador (a reescrita não resolveu, ou o limite de uma por rodada já tinha sido gasto). O id é o nome do módulo do verificador: `desconto_pedido`, `troca_presumida`, `repeticao`, `retorno` (e `cor_mais_barata` ou `ameaca` só quando o código não os reparou; desde a spec 059 `preco_pedido` entra sempre que o valor, ou a estimativa da troca, faltou depois da reescrita, porque o código não o repara mais). `objetivo` e `uma_pergunta` ficam de fora: já gravam `objetivo_nao_cumprido`. Gravado só na falha. Os avisos `pergunta_repetida` e `frase_repetida` deixaram de existir. |
| `abertura_enviada` | `ProcessarConversa._Turno._rodar_antes`, a partir do gancho `turno/abertura.py` (spec 056) | `{"com_nome": bool}`: a abertura fixa da conversa saiu (`false` = só a abertura e a pergunta do nome, sem LLM; `true` = o nome já era conhecido e a abertura foi antes da resposta do LLM). Sai uma vez por conversa. |

Marca de demonstração: eventos criados por `popular_metricas_demo.py` carregam `payload.demo = true` (seção 8).

Como a transcrição é consultada (comentário em `db/transcricao.py`): `lead_id = <lead> AND tipo = 'llm_mensagem' AND payload->>'conversa_id' = <conversa> ORDER BY (payload->>'seq')::int`. O filtro por `conversa_id` é feito no JSON, não numa coluna.

### 3.8 `perfil_loja`

**Para que serve:** identidade da loja que o agente usa nas respostas (nome, tom de voz, endereço, horários, contato). Uma linha por loja (PK = `loja_id`).

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK e FK para `lojas` (CASCADE). |
| `nome_exibicao` | varchar(200) | não | | Nome que a IA usa ao falar com o cliente. |
| `tom_de_voz` | text | não | `''` | Instruções de tom (legado: o painel não pergunta mais, mas o `PUT` da aba Loja devolve o valor intacto). Não entra no prompt quando está vazio/só espaços nem quando a loja tem um perfil de atendimento vigente ([apps/perfil-atendimento.md](apps/perfil-atendimento.md)). |
| `endereco` | text | não | `''` | Endereço da loja. |
| `horarios` | jsonb | não | `'{}'::jsonb` | O horário da loja. Desde a migration 0033 (spec 053) é gravado **só no formato canônico**: `{"seg": "09:00-18:00", "sab": "09:00-13:00"}` (chaves `seg`, `ter`, `qua`, `qui`, `sex`, `sab`, `dom`; dia fechado **omitido**). Quem escreve é o `PUT /config/horario-loja`. Lojas antigas podem ainda ter texto livre (`{"Segunda a sexta": "9h às 19h"}`) quando a migration não o entendeu; o `GradeLoja.de_mapa` devolve `None` para ele. O repositório converte chaves e valores para `str`. |
| `horario_observacao` | text | não | `''` | Observação do horário (ex.: `Feriados: fechado`; até 200 caracteres na validação, não no banco). Migration 0033. A conversão do texto antigo move para cá a menção a feriado. |
| `whatsapp_contato` | varchar(32) | não | `''` | Contato exibido. |
| `responder_em_audio` | boolean | não | `true` | Se a IA responde em áudio quando o cliente manda áudio (0005). |
| `garantia` | text | **sim** | | Texto único de garantia (0010). Hoje é o **legado**: vale para o tipo (novo ou seminovo) que não tem texto próprio (`garantia_novo`/`garantia_seminovo`). Limite de 500 caracteres só na validação. |
| `entrega_motoboy` | boolean | não | `false` | A loja entrega por motoboy (0010). Sem entrega, o FAQ responde "Não fazemos entrega: a retirada é na loja." |
| `entrega_observacao` | text | **sim** | | Complemento da entrega (0010; até 300 caracteres na validação). |
| `nome_atendente` | varchar(100) | **sim** | | Nome com que a IA se apresenta (0010; até 60 na validação). |
| `papel_atendente` | varchar(100) | **sim** | | Papel do atendente, ex.: "assistente virtual" (0010; até 60 na validação). |
| `comandos_cliente_ativos` | boolean | não | `true` | `/reset` e `/ia` valem para o cliente final (0010). |
| `programa_indicacao` | text | **sim** | | Texto do programa de indicação (0010; até 500 na validação). |
| `nota_fiscal` | boolean | **sim** | | `true` = a loja emite nota fiscal, `false` = não emite, **`NULL` = não informou** (a IA não afirma nada e diz que o vendedor confirma). Migration 0015. |
| `nota_fiscal_observacao` | varchar(200) | **sim** | | Complemento ("só com CPF ou CNPJ"). 0015. |
| `garantia_novo` | varchar(300) | **sim** | | Garantia dos aparelhos novos. Vazio = vale o texto antigo `garantia`. 0015. |
| `garantia_seminovo` | varchar(300) | **sim** | | Garantia dos seminovos. Vazio = vale o texto antigo `garantia`. 0015. |
| `outras_informacoes` | varchar(1000) | **sim** | | Texto livre do dono (embalagem, estacionamento, assistência...) que entra no prompt no bloco "Outras informações da loja". Sem preço, desconto nem prazo (o prompt diz para ignorar). 0015. |

Os textos opcionais em branco viram `NULL` ao gravar (`normalizar_perfil`) e passam por limite de caracteres na validação (`LIMITES_TEXTO_PERFIL`, [apps/config-loja.md](apps/config-loja.md)); o tamanho do banco acompanha os limites dos campos novos da 0015.

- **Escreve:** `RepositorioConfigLojaSql.salvar_perfil` (o `PUT /config/perfil` do painel **preserva** `horarios` e `horario_observacao`: o horário só muda por `RepositorioHorarioLojaSql.salvar`, spec 053) e o seed. **Lê:** `obter_perfil` (a cada turno da conversa e no painel de configuração), `RepositorioHorarioLojaSql.obter` e `LeitorHorarioLojaSql.horarios` (o Desempenho lê `horarios` por SQL cru). Detalhes de regra em [apps/config-loja.md](apps/config-loja.md).

### 3.9 `regras_preco`

**Para que serve:** regras de parcelamento, Pix e escada de desconto da loja. Uma linha por loja (PK = `loja_id`). Todos os campos são obrigatórios (exceto o valor do desconto Pix).

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `max_parcelas` | integer | não | | 1 a 21. |
| `repassa_taxa` | boolean | não | | Se a taxa do cartão é repassada ao cliente. |
| `desconto_pix_tipo` | varchar(16) | não | | `nenhum`, `percentual` ou `valor`. |
| `desconto_pix_valor` | numeric(12,4) | sim | | Percentual ou valor em R$ conforme o tipo; NULL em `nenhum`. |
| `aceita_entrada_mais_cartao` | boolean | não | | Aceita entrada + cartão. |
| `desconto_teto` | numeric(12,2) | não | | Teto de desconto que a IA pode dar. |
| `desconto_degrau` | numeric(12,2) | não | | Tamanho de cada degrau da escada. |
| `desconto_teto_pct` | numeric(5,2) | **sim** | NULL | Teto de desconto em % do preço do aparelho (0019, spec 024). NULL = vale `desconto_teto` em reais (lojas existentes, sem backfill). Preenchido (0 < x <= 100, validado no domínio e na API, **sem CHECK no banco**), o teto é `preço * pct / 100` e `desconto_teto` fica só como reserva. |
| `oportunidade_ativa` | boolean | não | | Regra "oportunidade única" ligada. |
| `oportunidade_dias_minimos` | integer | não | | Dias mínimos para a oportunidade. |
| `oportunidade_valor` | numeric(12,2) | não | | Valor extra da oportunidade. |
| `oportunidade_conta_no_teto` | boolean | não | | Se o valor conta dentro do teto. |
| `regra_debito` | varchar(16) | não | `'com_taxa'` | Como o débito entra no preço (0015): `normal` (preço normal, a loja absorve a taxa), `com_taxa` (taxa do débito da maquininha, se a loja repassa a taxa; **o comportamento de antes**) ou `desconto` (X% de desconto). |
| `desconto_debito_pct` | numeric(5,2) | não | `0` | Percentual do desconto no débito. Só é `> 0` com `regra_debito = 'desconto'`; nas outras regras fica em 0. |
| `sem_juros_ate` | integer | não | `1` | Crédito em até N parcelas sem taxa (0018, spec 015). `1` = a loja não tem parcelamento sem juros (o 1x segue com a taxa de 1x, o comportamento de antes). Só muda o cálculo com `repassa_taxa = true` e valor `>= 2`; sem repasse, tudo já é sem juros. O teto (`<= max_parcelas`) é do domínio, não do banco. |

- **Constraints:** `ck_regras_preco_max_parcelas_valido`, `ck_regras_preco_desconto_pix_tipo_valido`, `ck_regras_preco_regra_debito_valida` (os 3 valores) e `ck_regras_preco_desconto_debito_pct_valido` (`0 <= pct < 100`), as duas últimas da 0015. A 0018 acrescenta `ck_regras_preco_sem_juros_ate_valido` (`sem_juros_ate >= 1`); o teto `sem_juros_ate <= max_parcelas` não é do banco, e sim de `RegrasPreco.__post_init__` (`SemJurosAcimaDoMaximo`) e da validação da config (422). O banco **não** checa a combinação regra x percentual; quem garante é o domínio (`RegrasPreco.__post_init__` levanta `DescontoDebitoInvalido`) e o repositório, que devolve 0 quando a regra não é `desconto`.
- **Escreve:** `salvar_config_preco` (upsert via ORM `get`/`add`). **Lê:** `obter_config_preco` (monta `RegrasPreco`, `PoliticaDesconto`, `RegraOportunidadeUnica`). Sem linha, o repositório devolve `None` e a camada de config aplica o padrão.

### 3.10 `pagamento_loja`

**Para que serve:** quais formas de pagamento a loja aceita e a chave Pix para envio ao cliente (migration 0008). "Entrada + cartão" fica em `regras_preco`. **Sem linha = padrão do código** (Pix, débito e crédito aceitos, sem chave); lojas antigas seguem como estavam, sem backfill.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `aceita_pix` | boolean | não | `true` | |
| `aceita_debito` | boolean | não | `true` | |
| `aceita_credito` | boolean | não | `true` | |
| `chave_pix_tipo` | varchar(16) | sim | | `cpf`, `cnpj`, `email`, `telefone` ou `aleatoria`. |
| `chave_pix` | varchar(100) | sim | | A chave. |
| `chave_pix_favorecido` | varchar(100) | sim | | Nome do favorecido. |
| `moedas` | varchar(16)[] | não | `'{}'` | Moedas aceitas **além do real** (0015): `dolar`, `guarani`, `peso`. O real é sempre aceito e nunca entra aqui. Vazio = "Aceitamos só real." A ordem gravada é a do painel (dólar, guarani, peso). Não há CHECK nos valores: a validação está em `montar_config_pagamento`. |

- **Constraints:** `ck_pagamento_loja_chave_pix_tipo_valido`; `ck_pagamento_loja_chave_pix_completa_ou_vazia` (os três campos da chave são todos nulos ou todos preenchidos).
- **Escreve:** `salvar_config_pagamento`. **Lê:** `obter_config_pagamento` (devolve `ConfigPagamento()` padrão se não há linha).

### 3.11 `taxas`

**Para que serve:** taxa do cartão por número de parcelas e bandeira. Várias linhas por loja.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `chave` | varchar(16) | não | | `'1'`..`'21'` (parcelas) ou `'debito'`. |
| `bandeira` | varchar(16) | não | | Valor de `Bandeira` (`app/domain/bandeira.py`). |
| `taxa_pct` | numeric(8,4) | sim | | Percentual. **NULL significa "igual"** (usa a taxa da Mastercard). |

- **Constraints:** `UNIQUE loja_chave_bandeira (loja_id, chave, bandeira)`; `ck_taxas_taxa_nao_negativa` (`NULL` ou `>= 0`).
- **Escreve:** `RepositorioConfigLojaSql.salvar_taxas` (apaga todas as da loja e reinsere), chamado pelo painel, pela planilha **e, desde a spec 038, pela sincronização do ERP** (`SincronizarTaxasErp`). **Lê:** `obter_taxas` (monta `TabelaTaxas`).
- **A origem da tabela não está aqui**: quem diz se ela veio do ERP ou da planilha é `conexao_erp.taxas_do_erp` (seção 3.16). Estado por loja, não por linha.

### 3.12 `tabela_troca`

**Para que serve:** quanto a loja paga por aparelho usado (troca) e os descontos por defeito. Várias linhas por loja, uma por `(marca, modelo, capacidade)`.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `posicao` | integer | não | | Ordem original da linha (preserva a ordem do upload). |
| `marca` | varchar(100) | não | | Ex.: `Apple` (as linhas Apple e "outras marcas" são separadas na leitura). |
| `modelo` | varchar(200) | não | | |
| `capacidade_gb` | integer | não | | |
| `valor_sem_detalhes` | numeric(12,2) | não | | Valor base de avaliação, sem defeitos. |
| `desconto_tela` / `desconto_tela_sem` | numeric(12,2) NULL / boolean | sim / não (`false`) | | Desconto por tela danificada. |
| `desconto_traseira` / `desconto_traseira_sem` | idem | | | Tampa traseira. |
| `desconto_carcaca` / `desconto_carcaca_sem` | idem | | | Carcaça marcada. |
| `desconto_bateria` / `desconto_bateria_sem` | idem | | | Bateria abaixo do limite. |
| `limite_bateria_pct` | integer | não | | 0 a 100; abaixo disso aplica `desconto_bateria`. |

- **Constraints:** `UNIQUE loja_modelo_cap (loja_id, marca, modelo, capacidade_gb)`; `ck_tabela_troca_limite_ok`; quatro checks `ck_tabela_troca_desconto_<x>_sem_ou_valor`: **`sem` verdadeiro implica valor NULL; `sem` falso implica valor preenchido**.
- **Semântica "SEM":** `SEM` significa que a loja **não faz** a troca nesse cenário (ex.: sem valor para tela quebrada). É um sentinela do domínio (`app/domain/troca.py: SEM`), diferente de desconto zero. No banco: coluna NULL + flag `_sem = true` (`db/config.py: _desc_para_colunas`).
- **Escreve:** `salvar_tabela_troca` (apaga e reinsere; `posicao` = índice da lista; grava também a opção em `troca_loja`, seção 3.22). **Lê:** `obter_tabela_troca` (as linhas mais a opção de `troca_loja`).

### 3.13 `estoque_local`

**Para que serve:** o estoque que o agente consulta. Pode ser preenchido por planilha (importação) ou pela sincronização com o ERP (`erp_produto_id` preenchido). Uma linha por SKU.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `posicao` | integer | não | | Ordem. |
| `sku` | varchar(100) | não | | Código único dentro da loja. |
| `modelo` | varchar(200) | não | | |
| `marca` | varchar(100) | não | | |
| `capacidade_gb` | integer | não | | |
| `cor` | varchar(100) | não | | |
| `condicao` | varchar(16) | não | | `novo` ou `seminovo`. |
| `preco_pix` | numeric(12,2) | não | | Preço à vista no Pix. |
| `quantidade` | integer | não | | `>= 0`. |
| `bateria_pct` | integer | sim | | 0 a 100; só faz sentido em seminovo. |
| `erp_produto_id` | bigint | sim | | Id do produto no ERP (0007), usado ao exportar o orçamento. |

- **Constraints:** `UNIQUE loja_sku (loja_id, sku)`; `ck_estoque_local_condicao_valida`, `ck_estoque_local_quantidade_nao_negativa`, `ck_estoque_local_bateria_ok`.
- **Escreve:** `RepositorioEstoqueLocalSql.substituir` (apaga e reinsere tudo) e `atualizar_linha` (upsert/delete de um SKU, reservando `posicao = max + 1` para o novo). Ambos pegam **trava consultiva** `pg_advisory_xact_lock(hashtextextended('estoque_local:<loja>', 0))` para serializar planilha, cron de sincronização e "sincronizar agora". **Lê:** `listar` e os adaptadores de estoque (ver [apps/estoque-erp.md](apps/estoque-erp.md)).

### 3.14 `mapeamento_sku`

**Para que serve:** tradução de SKUs externos (do ERP/planilha do cliente) para o catálogo normalizado (modelo, capacidade, cor, condição). Uma linha por SKU externo.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `posicao` | integer | não | | Ordem. |
| `sku_externo` | varchar(100) | não | | SKU como vem do sistema externo. |
| `modelo` | varchar(200) | não | | |
| `marca` | varchar(100) | não | | |
| `capacidade_gb` | integer | não | | |
| `cor` | varchar(100) | não | | |
| `condicao` | varchar(16) | não | | `novo` ou `seminovo`. |

- **Constraints:** `UNIQUE loja_sku_externo (loja_id, sku_externo)`; `ck_mapeamento_sku_condicao_valida`.
- **Escreve:** `RepositorioMapeamentoSkuSql.substituir` (apaga e reinsere; **sem** trava consultiva, ao contrário do estoque). **Lê:** `listar`.

### 3.15 `config_followup`

**Para que serve:** configuração do follow-up automático (mensagem de retomada para lead parado) por loja. Uma linha por loja. **Sem linha = `ConfigFollowup.padrao()`** (desligado).

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `ligado` | boolean | não | `false` | |
| `horas_por_etapa` | jsonb | não | `'{}'::jsonb` | Mapa `{"<etapa>": horas}`, ex.: `{"interesse_qualificado": 2}`; chaves são valores de `Etapa`; o repositório converte para `{Etapa: int}`. |
| `max_tentativas` | integer | não | `2` | 1 a 5 tentativas por rodada. |
| `intervalo_horas` | integer | não | `24` | `>= 1`; intervalo mínimo entre follow-ups. |
| `hora_inicio` | time | não | `'09:00'` | Início da janela de envio. |
| `hora_fim` | time | não | `'18:00'` | Fim da janela. |
| `max_dias_parado` | integer | não | `7` | `>= 1`; passou disso, o lead deixa de ser candidato. |
| `retorno_ia_minutos` | integer | **sim** | `5` | Minutos de espera do cliente, sem fala do vendedor, até a IA voltar a atender (migration 0014). De 2 a 60; **`NULL` = a IA nunca volta sozinha**. Vale mesmo com `ligado = false`. Linha existente ficou com 5. |
| `retorno_apos_fala_vendedor` | boolean | não | `true` | Opção A (migration 0023, M42): a IA também volta quando o vendedor já falou e o cliente escreveu depois e está sem resposta há o prazo. Linha existente ficou **ligada** (decisão do dono). Sem efeito com `retorno_ia_minutos = NULL`. |
| `retorno_cliente_calado` | boolean | não | `true` | Opção B (0023): a IA retoma o cliente que não escreveu depois da transferência (e o vendedor também não), com a loja aberta. Linha existente ficou **ligada**. Sem efeito com `retorno_ia_minutos = NULL`. |
| `retorno_calado_minutos` | integer | não | `15` | Minutos desde a transferência até a IA retomar o cliente calado (opção B). De 5 a 120 (0023). |

- **Constraints:** `ck_config_followup_max_tentativas_ok`, `..._intervalo_ok`, `..._horario_ok` (`hora_inicio < hora_fim`), `..._max_dias_ok`, `ck_config_followup_retorno_ia_ok` (`retorno_ia_minutos IS NULL OR BETWEEN 2 AND 60`, 0014), `ck_config_followup_retorno_calado_minutos_ok` (`retorno_calado_minutos BETWEEN 5 AND 120`, 0023).
- **Escreve:** `RepositorioConfigFollowupSql.salvar` (upsert nativo `ON CONFLICT DO UPDATE`). **Lê:** `obter`, `lojas_com_followup_ligado` (usado pelo cron do worker a cada 5 min) e, para o retorno da IA, `LeituraRetornoSql` (SQL cru, `LEFT JOIN config_followup`; loja sem linha usa os padrões 5, `true`, `true` e 15, a cada minuto). Veja [apps/atendimento-handoff.md](apps/atendimento-handoff.md).

### 3.16 `conexao_erp`

**Para que serve:** como a loja se conecta ao ERP (hoje só o Mercado Phone): qual unidade, o filtro, o intervalo e o resultado da última sincronização. **A chave de acesso não fica aqui**: desde a migration 0020 ela fica cifrada na tabela `credencial_erp` (seção 3.21), separada de propósito. Uma linha por loja.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `provedor` | varchar(32) | não | `'mercadophone'` | Único valor aceito hoje. |
| `system_unit_id` | bigint | não | | Unidade da loja no ERP (`> 0`). |
| `filtro_loja` | text | sim | | Filtro textual de loja dentro da unidade. |
| `ativo` | boolean | não | `false` | Sincronização ligada. |
| `intervalo_min` | integer | não | `15` | 5 a 1440 minutos entre sincronizações. |
| `exportar_handoff` | boolean | não | `false` | Exporta cliente/orçamento ao ERP no handoff. |
| `ultima_sincronizacao_em` | timestamptz | sim | | Última rodada. |
| `ultimo_status` | varchar(32) | sim | | Resultado da última rodada: `ok`, `erro` ou `chave_recusada` (o ERP recusou a chave da loja; estoque mantido). Varchar livre, sem CHECK; o valor novo não precisou de migration. |
| `ultimo_relatorio` | jsonb | sim | | Relatório da última sincronização (objeto livre; `RelatorioSincronizacao` serializado). **Não** leva o resultado das taxas: ele só vai na resposta do "Sincronizar agora" (ver `usar_taxas_erp` abaixo e [apps/estoque-erp.md](apps/estoque-erp.md)). |
| `usar_taxas_erp` | boolean | não | `true` (0027) | A loja aceita que as taxas do cartão venham do ERP (spec 038). Desligar libera a grade de taxas; as taxas já gravadas ficam. Linha antiga nasce `true`. Desde a spec 061, o botão "Puxar taxas do ERP agora" da aba Taxas religa a opção (`PuxarTaxasErp`) antes de sincronizar. |
| `taxas_do_erp` | boolean | não | `false` (0027) | A tabela `taxas` atual foi gravada pela leitura do ERP (grade só leitura, `PUT /config/taxas` dá 409). Só a sincronização liga; desligar `usar_taxas_erp` ou um ERP sem taxas desliga. |
| `taxas_sincronizadas_em` | timestamptz | sim | | Data da última leitura **boa** das taxas (a falha não a move). |
| `taxas_avisos` | jsonb | não | `'[]'::jsonb` (0027) | Lista de textos da última tentativa (o que faltou no ERP ou "Não foi possível ler as taxas do ERP: ..."). |
| `ultimo_bom_importados` | integer | sim | (0029) | Quantos aparelhos a última sincronização com `ultimo_status = 'ok'` importou. Base do alerta de queda forte (`importados * 2 < ultimo_bom_importados`). Só avança em status `ok`; a migration copiou `ultimo_relatorio->>'importados'` de quem já estava `ok`. |
| `ultimo_bom_em` | timestamptz | sim | (0029) | Quando foi essa última sincronização boa. |

- **Constraints:** `ck_conexao_erp_provedor_valido`, `ck_conexao_erp_unidade_ok`, `ck_conexao_erp_intervalo_ok`.
- **Escreve:** `RepositorioConexaoErpSql.salvar` (upsert; **não** toca nos campos de última sincronização nem nos de taxas, exceto `usar_taxas_erp`; gravar `usar_taxas_erp = false` também zera `taxas_do_erp`), `registrar_sincronizacao` e `registrar_taxas` (data, avisos e, quando `do_erp` não é `None`, `taxas_do_erp`). **Lê:** `obter`, `listar_ativas` (cron `sincronizar_erp_cron`). Veja [apps/estoque-erp.md](apps/estoque-erp.md) e [mercadophone.md](mercadophone.md).

### 3.17 `usuarios`

**Para que serve:** login do painel. O usuário de loja pertence a uma loja e a sessão leva o `loja_id`. Desde a migration 0017 também existe o **admin geral**: login **sem loja** (`loja_id` nulo, `admin = true`), de quem opera a plataforma; a sessão dele leva `loja_id = null`.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app | PK. |
| `loja_id` | uuid | **sim** (0017) | | FK (`lojas`, CASCADE). Nulo só no admin geral (CHECK abaixo). |
| `email` | varchar(320) | não | | Sempre minúsculo. |
| `senha_hash` | text | não | | Hash da senha (hasher em `adapters/outbound/auth/hasher.py`). |
| `senha_provisoria` | boolean | não | `false` | Força troca de senha no próximo acesso. |
| `ativo` | boolean | não | `true` | Login bloqueado se `false`. |
| `criado_em` | timestamptz | não | `now()` | |
| `ultimo_login_em` | timestamptz | sim | | |
| `equipe` | boolean | não | `false` | Marca da M25 (migration 0016), **sem uso no código desde a 0017**: a coluna fica no banco e mapeada em `UsuarioRow` (migration só aditiva, para o rollback do CD continuar funcionando). Sai numa limpeza futura. |
| `admin` | boolean | não | `false` | Admin geral da plataforma (migration 0017): vê as telas Lojas e "Qualidade da IA" e abre qualquer loja. Lido do banco a cada requisição do admin (não vai para a sessão): desativar (`ativo = false`) tira o acesso na hora. Criado por `scripts/admin.py`. |
| `papel` | text | sim | | `gerente` ou `vendedor` (migration 0031, spec 046). Nulo no admin geral. **Nulo num login de loja vale `gerente` na leitura** (o código antigo, no rollback do CD, cria login sem papel). O backfill da migration pôs `gerente` em todo login de loja. **Vai para a sessão** (Redis): mudar o papel exige derrubar as sessões. |
| `vendedor_id` | uuid | sim | | FK `vendedores.id` (**SET NULL**; 0031). O vendedor cadastrado ligado ao login: obrigatório no login de papel `vendedor` (criado por `CasosAcessos.dar_acesso`), opcional no gerente (nasce no primeiro "assumir" dele, com um vendedor de 0%). |
| `nome` | text | sim | | Nome do login (0031). O gerente que ainda não é vendedor usa para batizar o vendedor criado no primeiro "assumir" (cai em "Gerente"). |

- **Constraints:** `uq_usuarios_email` (UNIQUE global, não por loja); `ck_usuarios_email_minusculo` (`email = lower(email)`); `ck_usuarios_admin_sem_loja` (`(admin AND loja_id IS NULL) OR (NOT admin AND loja_id IS NOT NULL)`: admin ⇔ sem loja); `ck_usuarios_papel_valido` (`papel IS NULL OR papel IN ('gerente', 'vendedor')`; **mais frouxa que a tech-spec 046**, que também amarrava `admin` a `papel` nulo, para o rollback do CD: o código antigo cria login de loja sem papel); FK `fk_usuarios_vendedor_id_vendedores` (`vendedor_id` -> `vendedores.id`, SET NULL).
- **Índices:** `pk_usuarios`, `ix_usuarios_loja_id`, `uq_usuarios_vendedor_id` (UNIQUE parcial em `vendedor_id` `WHERE vendedor_id IS NOT NULL`: **um login por vendedor**, contando também o login inativo; `CasosAcessos.dar_acesso` solta o vínculo do inativo antes de ligar outro).
- **Observação do modelo:** não há unicidade em `loja_id`; desde a spec 046 uma loja tem **vários logins** de propósito (gerentes e vendedores). O e-mail é único no sistema todo, não por loja.
- **Escreve:** `RepositorioUsuariosSql` (`adapters/outbound/auth/usuarios.py`): `criar` (com `papel`, `vendedor_id`, `nome`; padrão `gerente`), `criar_admin`, `atualizar_senha`, `registrar_login`, `definir_ativo`; `RepositorioAcessosSql` (`adapters/outbound/auth/acessos.py`): `reativar`, `liberar_vendedor`, `desativar_de_vendedores`; `RepositorioPainelSql.vendedor_do_gerente` (liga o gerente a um vendedor novo no primeiro "assumir", com `FOR UPDATE` no login); scripts `criar_loja.py`/`redefinir_senha.py`; seed (login `demo@atendimento.local` se `SEED_SENHA_DEMO` existir). **Lê:** `obter_por_email`, `obter_por_id`, `listar_admins` (todas com **join externo** em `lojas`, porque o admin não tem loja). Veja [apps/auth.md](apps/auth.md). Esse repositório usa `flush` (a transação é fechada pelo caso de uso/unidade de trabalho), ao contrário dos repositórios do worker, que fazem commit por método.

### 3.18 `onboarding_lojas`

**Para que serve:** guarda o que o dono respondeu na aba "Sobre o seu negócio" do onboarding guiado (migration 0011; até a spec 061 também guardava as abas que ele deixava "para a reunião"). É a "ficha de entrevista" que a equipe lê antes da reunião. Uma linha por loja, criada na primeira gravação (upsert). **Sem linha = nenhuma resposta.**

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `respostas_negocio` | jsonb | não | `'{}'::jsonb` | Objeto com as 11 respostas (`atendimentos_mes`, `vendedores`, `condicao`, `marcas`, `aceita_troca`, `ticket_medio`, `erp`, `erp_outro`, `canais`, `objetivos`, `desafio`). Enums viram string e conjuntos viram lista ordenada (JSONB estável: `respostas_para_json`/`respostas_de_json` em `db/onboarding.py`). |
| `abas_adiadas` | jsonb | não | `'[]'::jsonb` | **Sem uso desde a spec 061** (o "vou ver isso na reunião" acabou): nada lê nem grava; o modelo `OnboardingLojaRow` mantém o campo e a coluna continua no banco para o rollback do CD voltar à versão anterior sem quebrar. Linhas antigas podem ter lista preenchida, ignorada. Apagar a coluna fica para uma limpeza futura. |
| `atualizado_em` | timestamptz | não | `now()` | Última gravação (o upsert reescreve com `func.now()`). |

- **Chaves/índices:** `pk_onboarding_lojas`. **FK:** `fk_onboarding_lojas_loja_id_lojas` (`loja_id` -> `lojas.id` CASCADE).
- **Escreve:** `RepositorioOnboardingSql.salvar_negocio` (`INSERT ... ON CONFLICT DO UPDATE`, só na coluna `respostas_negocio`). **Lê:** `RepositorioOnboardingSql.obter` (`populate_existing=True`, para não devolver objeto velho da sessão). Veja [apps/onboarding.md](apps/onboarding.md).
- **Sem validação no banco:** o conteúdo do JSON é validado pelo domínio (`validar_respostas`) antes de gravar; o banco aceita qualquer objeto. Valor desconhecido ao ler (enum removido do código) levanta `ValueError` em `respostas_de_json`.

### 3.19 `perfis_atendimento`

**Para que serve:** guarda as **versões do perfil de atendimento** da loja (a voz da loja por cima do método da Power: tom, emojis, ritmo, diferenciais, expressões, cumprimentos, despedidas, frases e o rapport, **tudo do formulário do dono**) e a **prova** de quem enviou e do aceite que o dono deu (migrations 0012, 0013 e 0030). Cada envio do dono cria uma linha nova; nada é editado no lugar. Desde a spec 045 a versão **nasce `aprovado` e vale na hora** (não há teste nem aprovação pela equipe); a equipe só pode derrubá-la (`recusado`). **Sem linha, ou sem nenhuma `aprovado` = vale o padrão da Power.**

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | app (`uuid4`) | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `numero` | integer | não | | Número da versão na loja (1, 2...), calculado como `max + 1` com a linha da loja travada (`SELECT ... FOR UPDATE`). |
| `situacao` | varchar(30) | não | | `aprovado`, `recusado`, `substituido` (enum `SituacaoPerfil` em `app/domain/perfil_atendimento.py`). `aprovado` = em uso (a mais recente vale); `recusado` = derrubada pela equipe, com motivo; `substituido` = uma mais nova tomou o lugar. A CHECK `ck_perfis_atendimento_situacao_valida` ainda aceita `em_teste` e `em_revisao` (só para o rollback do CD; o domínio não as grava desde a 0030). |
| `respostas` | jsonb | não | | O formulário: `tom`, `emoji`, `ritmo`, `diferenciais`, `diferenciais_extras`, `expressoes`, `cumprimentos`, `despedidas`, `frases`, `rapport` (bool). Não muda depois de criada. `respostas_de_json` aceita registro sem os campos novos (listas vazias e `rapport = true`). |
| `motivo_recusa` | text | sim | | Preenchido quando a equipe derruba a versão: o motivo digitado (o dono o vê na tela). |
| `teste` | jsonb | sim | | **Sem uso desde a spec 045**: o resultado do antigo teste automático, mantido só como histórico (a migration 0030 usa `teste->'quebrados'` para promover as pendentes). O modelo o declara, o domínio já não o lê. |
| `criado_em` | timestamptz | não | `now()` | Envio da versão. |
| `decidido_em` | timestamptz | sim | | Quando foi aprovada ou recusada. No envio novo é igual a `aprovado_em`. |
| `aprovado_em` | timestamptz | sim | | Quando passou a valer (no envio é o `agora` do caso de uso; nas promovidas pela 0030, o `now()` da migration). Escolhe qual `substituido` volta a valer quando a equipe derruba a aprovada em uso (`anterior_a_restaurar`). |
| `enviado_por` | uuid | sim | | FK `usuarios.id` (**SET NULL**; 0030). Quem enviou: o dono ou o admin geral. `NULL` nas versões anteriores à spec 045 ou se o usuário foi apagado. |
| `aceite_em` | timestamptz | sim | | Quando o dono marcou o aceite (0030). `NULL` nas versões anteriores à regra. |
| `aceite_texto` | text | sim | | O texto do aceite **que valia naquele envio** (`TEXTO_ACEITE`; 0030). Se o texto mudar um dia, a prova mostra o que o dono aceitou naquela data. |

As colunas `tentativas_teste` (padrão 0) e `conta_no_limite` (padrão `true`) do M19 **ficam sem uso** desde a spec 045: a 0030 é só aditiva e o código anterior (rollback do CD) ainda as lê.

- **Chaves/índices:** `pk_perfis_atendimento`; UNIQUE `uq_perfis_atendimento_loja_id` (`loja_id`, `numero`); `ix_perfis_atendimento_loja_id_numero` (`loja_id`, `numero DESC`, para "a versão mais recente"); `ix_perfis_atendimento_situacao` (sobrou do tempo em que a equipe listava as `em_revisao` e o worker as `em_teste` paradas; hoje nada o exige). A 0030 não criou índice.
- **FKs:** `fk_perfis_atendimento_loja_id_lojas` (`loja_id` -> `lojas.id` CASCADE); `fk_perfis_atendimento_enviado_por_usuarios` (`enviado_por` -> `usuarios.id` SET NULL). `mensagens.perfil_versao_id` aponta para esta tabela (SET NULL; seção 3.5).
- **Escreve:** `RepositorioPerfisSql.criar_versao` (já com `enviado_por`, `aceite_*` e `aprovado_em`) e `salvar` (`db/perfil_atendimento.py`; só `flush`, quem comita é a rota ou o comando); `travar_loja` faz `SELECT ... FOR UPDATE` na linha de `lojas` para serializar envios simultâneos do mesmo dono e o "derrubar" (sem coluna nem índice novo). `salvar` persiste situação, motivo, `decidido_em` e `aprovado_em`, mas **não** `respostas` nem o aceite.
- **Lê:** `versoes`/`obter` (com `LEFT JOIN usuarios` para o e-mail de quem enviou), `em_uso` (`DISTINCT ON (loja_id)` da aprovada mais recente de cada loja; lista de lojas do admin), `da_mensagem` (via `mensagens.perfil_versao_id`; comando `--mensagem`) e `LeitorPerfilAtivoSql`, que a cada turno do agente busca só a versão `aprovado` de maior `numero` (se `lojas.perfil_atendimento_ativo`) e leva o `id` junto.
- **Sem validação no banco do conteúdo dos JSON:** o domínio valida e filtra antes de gravar. Veja [apps/perfil-atendimento.md](apps/perfil-atendimento.md).
- **O M19 removeu `voz`, `divergencias` e `conversas`** (a leitura de conversas do WhatsApp saiu): a migration 0013 as converteu e apagou (seção 5).

### 3.20 `qualidade_dias`, `qualidade_conversas` e `qualidade_violacoes`

**Para que servem:** o "boletim" da IA nas conversas **reais**. Todo dia de madrugada o worker confere, só com código (sem LLM), as conversas do dia anterior contra 4 métricas (Regras respeitadas, Ferramenta certa, Fala fiel, Eficiência) e grava aqui o resultado. O admin lê pela tela `/qualidade` (migration 0016, spec 013). Ficam **90 dias** (`QUALIDADE_DIAS`); o `rastro_turno` de onde saem os dados dura 30. Veja [apps/qualidade-ia.md](apps/qualidade-ia.md).

`qualidade_dias` (um registro por dia analisado; **dia ausente = "sem análise"**, que a tela mostra como lacuna e nunca como 0%):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `dia` | date | não | | PK. Dia em `America/Sao_Paulo`. |
| `analisado_em` | timestamptz | não | `now()` | Última vez que o dia foi (re)analisado. |
| `conversas` | integer | não | `0` | Quantas conversas entraram. |

`qualidade_conversas` (uma linha por conversa e dia):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | `uuid4` / `gen_random_uuid()` | PK. |
| `dia` | date | não | | Dia analisado (Brasília). |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `lead_id` | uuid | sim | | **Sem FK**: o lead pode ser apagado no painel e o histórico fica. |
| `conversa_id` | uuid | não | | **Sem FK**, mesmo motivo. |
| `modelo` | text | sim | | Modelo mais usado nos turnos do dia. |
| `custo_usd` | numeric(12,6) | sim | | Soma do custo dos turnos do dia. |
| `custo_sem_base` | boolean | não | `false` | Verdadeiro quando não havia mediana de custo do modelo (menos de `QUALIDADE_AMOSTRA_MINIMA_CUSTO` conversas nos 30 dias anteriores) ou o custo é desconhecido: `custo_alto` não foi avaliado. |
| `analisado_em` | timestamptz | não | `now()` | |

- **Chaves/índices:** `pk_qualidade_conversas`; UNIQUE `uq_qualidade_conversas_dia_conversa_id` (`dia`, `conversa_id`); `ix_qualidade_conversas_dia_loja_id` (`dia`, `loja_id`, para resumo e série por período e loja). FK `fk_qualidade_conversas_loja_id_lojas` (CASCADE).
- **Conversa sem violação também tem linha**: ela é o denominador ("analisadas") do percentual.

`qualidade_violacoes` (uma por checagem e turno):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | `uuid4` / `gen_random_uuid()` | PK. |
| `resultado_id` | uuid | não | | FK (`qualidade_conversas`, CASCADE). |
| `metrica` | text | não | | `regras`, `ferramenta`, `fala_fiel` ou `eficiencia` (enum `Metrica`; sem CHECK no banco). |
| `checagem` | text | não | | Ex.: `acao_fantasma`, `linguagem_de_sistema`, `loop_de_ferramenta`, `valor_sem_origem`. |
| `turno_indice` | integer | sim | | Posição do turno na conversa (inclui o histórico). Nulo é aceito pelo schema. |
| `motivo` | text | não | | Frase em linguagem simples, sem dado pessoal. |
| `trecho` | jsonb | sim | | Contexto **anonimizado** do turno: `cliente`, `resposta_anterior`, `respostas`, `ferramentas` (`nome`, `entrada`, `saida`, `erro`, `recusa`, cada entrada/saída limitada a 4 KB). Guardado com a violação: o detalhe não depende do rastro (30 dias). |
| `nao_e_erro_por` | uuid | sim | | FK (`usuarios`, SET NULL): quem marcou. |
| `nao_e_erro_em` | timestamptz | sim | | Quando foi marcada "não é erro". Preenchida = a violação sai da conta dos percentuais, mas continua na lista. |

- **Índices:** `pk_qualidade_violacoes`, `ix_qualidade_violacoes_resultado_id`, `ix_qualidade_violacoes_metrica`. FKs `fk_qualidade_violacoes_resultado_id_qualidade_conversas` (CASCADE) e `fk_qualidade_violacoes_nao_e_erro_por_usuarios` (SET NULL).
- **Escreve:** `GravacaoQualidadeSql` (`db/qualidade_gravacao.py`; abre a **própria sessão e comita**, porque roda no cron): `gravar_dia` apaga o dia e regrava numa transação só, mantendo a marca "não é erro" das violações de mesma chave `(conversa_id, checagem, turno_indice)`; `apagar_anteriores_a` apaga os dias antigos (violações em cascata). `LeituraQualidadeSql` (`db/qualidade_consulta.py`; sessão da requisição) só escreve `nao_e_erro_por` e `nao_e_erro_em` (marcar e desmarcar).
- **Lê:** `LeituraQualidadeSql` (resumo, série, lista paginada, detalhe) e `GravacaoQualidadeSql.mediana_custo`. Uma conversa **passa** numa métrica quando não tem violação válida (sem `nao_e_erro_em`) dela; duas violações da mesma métrica contam uma reprovação só.
- **O passado não se reescreve sozinho:** mudar um limite (`QUALIDADE_*`) ou uma checagem não altera dias já gravados; para refazer um dia use `scripts/qualidade.py --analisar --dia AAAA-MM-DD`.

### 3.21 `credencial_erp`

**Para que serve:** guarda a **chave do Mercado Phone de cada loja**, cifrada. É o "cofre" da integração com o ERP: o dono cola a chave em Ajustes e ela entra aqui; nenhuma rota a devolve. Uma linha por loja. Fica separada de `conexao_erp` porque a chave chega **antes** da unidade (o dono cola, testa a conexão e só então escolhe a unidade, e `conexao_erp` exige `system_unit_id`) e para a chave nunca viajar dentro da entidade `ConexaoErp`.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `provedor` | varchar(32) | não | `'mercadophone'` | Único valor aceito hoje (CHECK `ck_credencial_erp_provedor_valido`, igual ao de `conexao_erp`). |
| `tipo` | varchar(16) | não | | `token_link` (token `mpl_`, vai na query `key`) ou `chave` (`mpk_`, vai no header `X-API-Key`). CHECK `ck_credencial_erp_tipo_valido`. |
| `valor_cifrado` | bytea | não | | Token **Fernet** (AES-128-CBC + HMAC) do texto da chave. Sem a `CHAVE_MESTRA_SEGREDOS` do `.env` não abre. |
| `atualizada_em` | timestamptz | não | `now()` | Última vez que a chave foi gravada (o upsert regrava). |

- **Chaves/índices:** `pk_credencial_erp` (`loja_id`) e `fk_credencial_erp_loja_id_lojas` (CASCADE). Sem outros índices (acesso sempre pela PK).
- **Escreve:** `RepositorioCredencialErpSql.salvar` (upsert `ON CONFLICT DO UPDATE`; cifra **antes** de tocar no banco, então sem chave mestra nada é gravado) e `remover` (idempotente); só `flush`, quem comita é a rota. Também o comando `scripts/migrar_chave_erp.py` (transição). **Lê:** `obter` (decifra; `CofreIndisponivel` sem chave mestra, `CredencialIlegivel` se a chave mestra mudou) e `estado` (só `tipo` e `atualizada_em`, **sem decifrar**).
- **A chave mestra nunca entra no banco** (nem em consultas SQL ou logs do Postgres), motivo de usar Fernet em Python e não `pgcrypto`.
- Veja [apps/estoque-erp.md](apps/estoque-erp.md) (seção 10) e [mercadophone.md](mercadophone.md).

### 3.22 `troca_loja`

**Para que serve:** guarda as **opções da troca de cada loja**. Hoje é uma só: "Mostrar ao cliente quanto vale o aparelho da troca" (caixa no passo Troca do painel). Desmarcada (o padrão, inclusive nas lojas que já existiam), a IA diz só o valor final com a troca já descontada e a ficha e a mensagem final falam "Com o seu iPhone 12 na troca, fica R$ ..." (texto da spec 066); o valor do usado só sai se o cliente perguntar direto. Marcada, tudo sai como antes. Fica numa tabela própria porque `tabela_troca` tem **uma linha por modelo**, e a opção é da loja inteira.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `mostrar_valor_troca` | boolean | não | `false` (servidor) | A IA pode dizer ao cliente quanto vale o aparelho da troca. |

- **Chaves/índices:** `pk_troca_loja` (`loja_id`) e `fk_troca_loja_loja_id_lojas` (CASCADE). Sem outros índices.
- **Sem linha = desmarcada** (mesma ideia de `pagamento_loja` e `config_followup`): a migration 0021 não faz backfill, então as lojas existentes seguem sem mostrar o valor do usado até o dono marcar a caixa.
- **Escreve:** `RepositorioConfigLojaSql.salvar_tabela_troca` (cria a linha na primeira gravação e atualiza depois; só `flush`, quem comita é a rota). **Lê:** `obter_tabela_troca` (`get` com `populate_existing`, para não devolver cópia velha da sessão; sem linha vira `False`) e, por ele, `TabelaTroca.mostrar_valor_troca` em todo turno do agente.
- Veja [apps/config-loja.md](apps/config-loja.md) e [apps/agente.md](apps/agente.md) (seção "Nome do WhatsApp, valor da troca e negociação sem repetir a ficha").

### 3.23 `apontamentos` e `regras_equipe`

**Para que servem:** `apontamentos` guarda os **erros que a loja aponta** numa mensagem da IA (com a resposta certa) e a **decisão da equipe** EquAItor; `regras_equipe` guarda as **regras por loja** que a equipe escreve e que a IA daquela loja passa a seguir (ver [apps/apontamentos.md](apps/apontamentos.md)). Analogia: a caixa de correções (apontamentos) e a cartilha da loja (regras). Migration 0024 (M43, spec 033).

`apontamentos`:

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | `uuid4` (Python) | PK. |
| `loja_id` | uuid | não | | FK `lojas` (CASCADE): só apagar a loja apaga o apontamento. |
| `conversa_id` | uuid | sim | | FK `conversas` (**SET NULL**). |
| `mensagem_id` | uuid | sim | | FK `mensagens` (**SET NULL**). |
| `usuario_id` | uuid | sim | | FK `usuarios` (SET NULL): quem apontou. |
| `origem` | varchar(16) | não | | `conversa` ou `simulador` (CHECK `ck_apontamentos_origem_valida`); deduzida da conversa (canal `webchat` ou telefone `demo:`). |
| `texto_original` | text | não | | **Cópia** do que a IA disse: sobrevive à conversa e à mensagem. Vazio (`""`) se a mensagem não tinha texto. |
| `correcao` | text | não | | A resposta certa (até 2000, conferido no domínio). |
| `motivo` | text | sim | | Por que a resposta está errada (até 1000). |
| `situacao` | varchar(16) | não | `'pendente'` | `pendente`, `virou_regra`, `nao_e_erro`, `resolvido` (CHECK `ck_apontamentos_situacao_valida`). |
| `nota_equipe` | text | sim | | Nota da decisão, que a loja lê (até 1000). |
| `decidido_por` | uuid | sim | | FK `usuarios` (SET NULL): o admin que decidiu. |
| `decidido_em` | timestamptz | sim | | Quando decidiu. |
| `criado_em`, `atualizado_em` | timestamptz | não | `now()` | |

- **Índices:** `ix_apontamentos_loja_id_situacao_criado_em` (`loja_id, situacao, criado_em`: a lista da loja e o filtro por situação) e `ix_apontamentos_situacao_criado_em` (`situacao, criado_em`: a fila geral e o contador de pendentes). Não há índice por `conversa_id` (a lista de uma conversa filtra pela loja).
- **Escreve:** `RepositorioApontamentosSql` (só `flush`/`execute`; quem comita é a rota). Editar, retirar e decidir são `UPDATE`/`DELETE` **condicionais a `situacao = 'pendente'`** (duas decisões juntas: só uma vale). **Lê:** `listar_da_loja` (do mais recente ao mais antigo), `listar_fila` (do mais antigo ao mais novo, com `JOIN` em `lojas` e `OUTER JOIN` em `conversas` e `leads` para o nome do cliente, usado na anonimização) e `contar_pendentes`. Desde a spec 081, toda leitura de apontamento faz `OUTER JOIN` em `conversas` para devolver o `lead_id` (não é coluna de `apontamentos`; nulo quando a conversa foi apagada).

`regras_equipe`:

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | `uuid4` (Python) | PK. |
| `loja_id` | uuid | não | | FK `lojas` (CASCADE). |
| `texto` | text | não | | A regra (1 a 300 caracteres; CHECK `ck_regras_equipe_texto_tamanho`). |
| `apontamento_id` | uuid | sim | | FK `apontamentos` (SET NULL): o apontamento que originou a regra, se houve. |
| `criado_por` | uuid | sim | | FK `usuarios` (SET NULL). |
| `criado_em`, `atualizado_em` | timestamptz | não | `now()` | Na criação e na edição o código grava `clock_timestamp()`. |

- **Índice:** `ix_regras_equipe_loja_id` (`loja_id`). O **limite de 30 regras por loja não é do banco**: `criar_regra_conferida` trava a loja (`SELECT ... FOR UPDATE` em `lojas`), conta e só então grava, então duas criações juntas não passam do limite; um `INSERT` direto pula a regra.
- **Escreve:** `RepositorioRegrasEquipeSql` (`criar`, `editar` com `UPDATE ... RETURNING`, `apagar`). **Lê:** `listar` (da mais antiga à mais nova: é a ordem em que entram no prompt) e `contar`; no turno do agente, `LeitorRegrasEquipePorFabrica.textos` (sessão curta própria, lida a cada turno).
- A FK `apontamentos.conversa_id` entrou na lista `FKS_PARA_CONVERSAS` de `tests/integration/test_migration_conversa_unica.py` (a junção de conversas da 0022 não tem nada a mover: `SET NULL`).

### 3.24 `horario_ia`

**Para que serve:** guarda **em que dias e horas a IA da loja atende** (spec 034, M44). Sem linha a IA atende 24 horas, como toda loja sempre fez: as lojas que já existiam continuam assim, sem backfill. Quando o dono escolhe "Horário próprio" em Ajustes, a loja ganha uma linha com a grade da semana. Analogia: o cartaz "aberto das 9h às 18h" na porta, com uma folha por dia da semana.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `dias` | jsonb | não | | 7 itens, **segunda a domingo** (posição 0 = segunda, como `date.weekday()`): `{"inicio": "HH:MM", "fim": "HH:MM"}` ou `null` (dia fechado). O fim é exclusivo e a faixa não passa da meia-noite. |
| `atualizado_em` | timestamptz | não | `now()` (servidor) | Última gravação (o `ON CONFLICT DO UPDATE` também a renova). |

- **Chaves/índices:** `pk_horario_ia` (`loja_id`) e `fk_horario_ia_loja_id_lojas` (CASCADE). Sem outros índices.
- **24h = sem linha:** o `PUT` em modo `24h` **apaga** a linha (`RepositorioHorarioIaSql.salvar` faz `DELETE`); em modo `proprio` faz `INSERT ... ON CONFLICT (loja_id) DO UPDATE`. Quem comita é a rota.
- **Validação no domínio, não no banco:** 7 dias, ao menos um aberto e `inicio < fim` (`HorarioIa.__post_init__`); não há CHECK nem validação do JSON no banco.
- **Escreve:** `RepositorioHorarioIaSql.salvar`. **Lê:** `obter` (`get` com `populate_existing`, para não devolver cópia velha da sessão), usado pela rota e pela `GuardaLiberacao` (a cada turno).
- Os eventos do M44 vão para `eventos` (sem coluna nova): `ia_fora_do_horario` (payload `{"avisou": bool}`) e `ia_retomou_horario` (payload `{}`). A retomada e a varredura os leem por SQL cru sobre `eventos.criado_em` (sem índice por `lead_id`, como o resto da tabela).
- Veja [apps/horario-ia.md](apps/horario-ia.md).

### 3.25 `eval_rodadas`, `eval_itens`, `eval_marcacoes` e `eval_decisoes_caso`

**Para que servem:** guardam a **curadoria do eval da IA** (spec 036): cada rodada do eval de passo que o admin disparou pela tela "Eval da IA", cada caso executado com as respostas da IA, o que o admin marcou (Concordo/Discordo) no juiz e nas checagens, e a decisão dele sobre cada caso (ver [apps/curadoria-eval.md](apps/curadoria-eval.md)). Analogia: a pasta da prova corrigida (a rodada e os itens), as anotações do professor nas margens (as marcações) e a nota final de cada questão (a decisão). **Nenhuma tem `loja_id`**: o eval é da plataforma, não de uma loja. Migration 0026.

`eval_rodadas` (uma por clique em "Rodar eval"):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | | PK. |
| `situacao` | varchar(10) | não | | `na_fila`, `rodando`, `concluida`, `parcial` ou `falhou` (CHECK `ck_eval_rodadas_situacao_valida`). |
| `motivo` | text | sim | | Por que parou: aviso do teto (`parcial`), falha (`falhou`), `interrompida` (worker reiniciado) ou `perdida na fila`. |
| `disparada_por` | uuid | sim | | FK `usuarios` (SET NULL). A tela mostra o e-mail. |
| `modelos` | jsonb | não | `'{}'` | `{agente, cliente, juiz}`. |
| `total_itens` | int | sim | | Nulo até o executor planejar a rodada. |
| `itens_concluidos`, `aprovados` | int | não | 0 | Andamento. |
| `custo_usd` | numeric(10,6) | não | 0 | Gasto medido (soma do custo das tentativas). |
| `conta_no_limite` | bool | não | `true` | `false` quando falhou sem gastar nada (`conta_no_limite` do domínio) ou quando ficou perdida na fila (a limpeza grava `false` direto). |
| `avisos` | jsonb | não | `'[]'` | Textos (ex.: fumaça com 1 tentativa). |
| `criada_em`, `iniciada_em`, `concluida_em` | timestamptz | não, sim, sim | `now()` | Datas. |

- **Índices:** `ix_eval_rodadas_criada_em` e o **índice único parcial** `uq_eval_rodadas_em_andamento` (`ON ((1)) WHERE situacao IN ('na_fila','rodando')`): garante **uma rodada por vez** mesmo com dois cliques simultâneos; o segundo `INSERT` vira `RodadaRecusada("em_andamento")` (409).
- O limite de **3 por dia** não é do banco: `PedirRodada` conta as rodadas desde a meia-noite de Brasília (as com `conta_no_limite = false` não entram).

`eval_itens` (um caso ou uma conversa da fumaça executados):

| Campo | Tipo | Nulo? | Descrição |
|---|---|---|---|
| `id` | uuid | não | PK. |
| `rodada_id` | uuid | não | FK `eval_rodadas` (CASCADE). |
| `item_id` | varchar(120) | não | Id do caso (ou da conversa da fumaça). |
| `tipo` | varchar(6) | não | `caso` ou `fumaca` (CHECK). |
| `titulo` | text | não | |
| `caso_hash` | varchar(80) | não | `sha256:...` do caso (vazio na fumaça). |
| `gravidade`, `situacao` | varchar(10), varchar(16) | não | Gravidade do caso e situação do eval (aprovado, reprovado, falha esperada...). |
| `taxa` | numeric(4,3) | sim | Parte das tentativas que passou. |
| `aprovado` | bool | não | |
| `caso` | jsonb | não | O caso congelado (histórico, estado, ambiente, entrada, checagens, rubrica). |
| `tentativas` | jsonb | não | Cada tentativa com transcrição (texto e ferramentas), checagens e critérios do juiz com o motivo (formato do `item_para_dict`). |

- **UNIQUE** `rodada_item` (`rodada_id, item_id`); a gravação é upsert.

`eval_marcacoes` (Concordo/Discordo): `id`, `rodada_id` (FK CASCADE), `item_id` (texto solto, **sem FK**), `tentativa` (smallint), `alvo` (`criterio` ou `checagem`, CHECK), `alvo_id` (id do critério ou nome da checagem), `concorda`, `comentario`, `admin_id` (FK `usuarios`, sem `ondelete`) e `marcada_em`. **UNIQUE** `rodada_item_alvo` (`rodada_id, item_id, tentativa, alvo, alvo_id`): o upsert faz valer a última marcação.

`eval_decisoes_caso` (a decisão por **caso**, não por rodada): `caso_id` varchar(120) PK, `caso_hash` (o hash que o admin viu), `situacao` (`aprovado`, `ajustar`, `arquivado`; CHECK), `gravidade` (`critico` ou `desejavel`; CHECK), `rubrica` jsonb nulo (`[{id, descricao}]`; nulo mantém a do caso), `comentario`, `admin_id` (FK `usuarios`) e `atualizada_em`. A decisão só vale enquanto o hash do caso for o mesmo.

- **Escreve:** `RepositorioEvalSql` (só `flush`; quem comita é a rota ou, no worker, o `RepositorioEvalPorSessao`, que abre uma sessão curta por chamada). **Lê:** a API do admin e o `ExportarCuradoria`.
- O `downgrade` apaga as quatro tabelas **com os dados**. Tabelas novas, nada em tabela existente: o código antigo as ignora (rollback do CD seguro).
- Veja [apps/curadoria-eval.md](apps/curadoria-eval.md).

### 3.26 `cadastro_erp_regras` e `cadastro_erp_pendentes`

**Para que serve (visão leiga):** cada loja escreve o cadastro do ERP do seu jeito. `cadastro_erp_regras` é o **caderno de regras** da loja ("ANDROID é celular", "DISPONÍVEL. está à venda", "MOTO G6 PLUS é Motorola") mais o resumo do que o ERP tem (tipos e disponibilidades vistos). `cadastro_erp_pendentes` é a **caixa de dúvidas**: os itens que o sistema não soube traduzir e esperam alguém da loja confirmar (com a sugestão da IA ao lado). Ver [apps/cadastro-erp.md](apps/cadastro-erp.md).

`cadastro_erp_regras` (uma linha por loja; **loja sem linha = regras padrão** do domínio, nada a migrar):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `loja_id` | uuid | não | | PK/FK (`lojas`, CASCADE). |
| `regras` | jsonb | não | | `RegrasCadastroErp` serializada: `tipos_celular`, `tipos_fora`, `disponiveis`, `indisponiveis` (listas de textos normalizados), `estados` (`estadoProdutoId` → condição), `capacidades` (`gbId` → GB), `modelos` (chave do modelo → modelo/marca), `correcoes` (por `erp_produto_id`, com a assinatura do item) `ignorados` (ids marcados "não é celular") e, desde a spec 049, `nomes_ignorados` (id → descrição sem números longos, para a tela mostrar o item; jsonb antigo não tem a chave e lê como vazio). |
| `vistos` | jsonb | sim | | O que a última leitura viu: tipos e disponibilidades, cada um com texto, quantidade, quantos parecem celular e até 3 exemplos (sem IMEI); e, desde a spec 049, `importados` (`erp_produto_id` → `assinatura` e `chave_modelo` de cada aparelho que entrou no estoque na leitura, base da correção de importados; jsonb antigo lê como vazio). |
| `vistos_em` | timestamptz | sim | | Quando foi essa leitura. |
| `sugestoes_dia` | date | sim | | Dia (Brasília) a que o contador abaixo se refere. |
| `sugestoes_qtd` | integer | não | `0` | Sugestões da IA gastas nesse dia (só `sugerida` e `invalida`); base do teto `CADASTRO_ERP_TETO_DIARIO`. |
| `atualizado_em` | timestamptz | não | | Última gravação. |

`cadastro_erp_pendentes` (a fila; muitas linhas por loja):

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `id` | uuid | não | | PK. |
| `loja_id` | uuid | não | | FK (`lojas`, CASCADE). |
| `erp_produto_id` | bigint | não | | Id do produto no ERP. |
| `sku` | varchar(100) | não | | SKU do item (o do ERP, ou `MP-<id>`). |
| `assinatura` | char(64) | não | | sha256 dos campos que a tradução lê (sem preço, quantidade nem bateria). Mudou = a sugestão e a correção por item deixam de valer. |
| `item` | jsonb | não | | O `ItemCadastro` completo (preço como texto decimal). |
| `motivos` | jsonb | não | | Lista de `MotivoPendencia`: `tipo_nao_classificado`, `disponibilidade_nao_classificada`, `modelo_incerto`, `marca_incerta`, `capacidade_incerta`, `estado_incerto`, `modelo_com_imei` (spec 055; vem junto com `modelo_incerto`; pendente antigo não tem o código novo e lê como antes, sem migration). |
| `parcial` | jsonb | não | | O que já estava resolvido (modelo, marca, capacidade, condição, cor), para a confirmação completar o resto. |
| `sugestao` | jsonb | sim | | Sugestão validada da IA (modelo, marca, capacidade, condição, cor). Nula sem sugestão. |
| `status_sugestao` | varchar(16) | sim | | `sugerida`, `invalida`, `erro` ou `teto` (CHECK `ck_cadastro_erp_pendentes_status_valido`); nulo = ainda não analisado. `erro` e `teto` são tentados de novo. |
| `criado_em` | timestamptz | não | | Quando o item entrou na fila (mantido enquanto a assinatura for a mesma; base do alerta de pendentes com mais de 24 h). |
| `sugerido_em` | timestamptz | sim | | Quando a IA analisou. |

- **Chaves/índices:** `pk_cadastro_erp_regras` (`loja_id`); `pk_cadastro_erp_pendentes` (`id`), `UNIQUE loja_produto (loja_id, erp_produto_id)`, índice `ix_cadastro_erp_pendentes_loja_id`; FKs CASCADE para `lojas`.
- **Escreve:** `RepositorioCadastroErpSql` (só `flush`; quem comita é a sincronização, o caso de uso ou o job de sugestão). `registrar_leitura` **substitui a fila** da loja a cada sincronização (mesmo id e mesma assinatura mantém `criado_em` e sugestão; assinatura nova zera a sugestão; quem não veio sai) e grava `vistos`; `gravar_sugestao` ignora a gravação se a assinatura já mudou.
- **Lê:** a sincronização (regras), a conferência ao vivo (regras, em sessão curta), os casos de uso e o job de sugestão (`pendentes_para_sugerir`: status nulo, `erro` ou `teto`, mais antigos primeiro).
- A migration 0029 também adiciona `ultimo_bom_importados` e `ultimo_bom_em` a `conexao_erp` (seção 3.16). Tabelas novas e colunas nulas: o código antigo as ignora (rollback do CD seguro). O `downgrade` apaga as duas tabelas **com os dados** e as duas colunas.

### 3.27 `leads_vistos`

**Para que serve:** guarda, **por login**, a última vez que a pessoa abriu cada conversa (spec 047). É o "lida" do painel: dele saem o selo "Nova" e o contador de mensagens não vistas da Lista de conversas e o número ao lado de "Conversas" no menu. É por login (e não por loja) porque abrir no celular tem de valer no computador, e porque o gerente abrir a conversa da Ana não pode tirar o "Nova" dela.

| Campo | Tipo | Nulo? | Padrão | Descrição |
|---|---|---|---|---|
| `lead_id` | uuid | não | | PK (parte 1) e FK para `leads`. |
| `usuario_id` | uuid | não | | PK (parte 2) e FK para `usuarios`. |
| `visto_em` | timestamptz | não | | Último instante em que o login abriu a conversa (o servidor grava com o relógio do caso de uso). |

- **Chaves/índices:** `pk_leads_vistos (lead_id, usuario_id)`; `ix_leads_vistos_usuario_id (usuario_id)` (a pendência de um login lê todos os vistos dele).
- **FKs:** `lead_id` -> `leads.id` **CASCADE** (o reset da conversa apaga os vistos); `usuario_id` -> `usuarios.id` **CASCADE** (apagar o login apaga os vistos dele).
- **Escreve:** `VistosLeadSql.marcar_visto` (`db/vistos.py`): `INSERT ... ON CONFLICT (lead_id, usuario_id) DO UPDATE SET visto_em = GREATEST(visto_em, novo)`, com `commit` próprio; **nunca volta no tempo**. Chamado pela rota `POST /leads/{lead}/visto` e por `assumir` e `enviar_mensagem` do painel. O admin geral nunca grava.
- **Lê:** `VistosLeadSql.dados_de_pendencia` (vistos do login; para o gerente, o visto do login do vendedor dono, juntando por `usuarios.vendedor_id = leads.vendedor_id`).
- **Sem `loja_id` (exceção à regra da seção 4):** a loja é a do lead (`leads.loja_id`); toda consulta junta com `leads` e filtra por ele. Apagar a loja continua levando os vistos, pelas cascatas do lead e do usuário.
- A migration 0032 também acrescenta `leads.vendedor_atribuido_em` e o gatilho `leads_atribuicao` (seção 3.3). Só aditiva: o código antigo ignora a tabela e a coluna (rollback do CD seguro) e o gatilho segue gravando a hora. O `downgrade` remove o gatilho, a função, a coluna e a tabela **com os dados**.

---

## 4. Multi-loja: como o isolamento por `loja_id` funciona no schema

```mermaid
graph TD
    L["lojas (id)"] -->|"CASCADE"| T1["tabelas de configuracao (PK = loja_id)"]
    L -->|"CASCADE"| T2["tabelas de listas (id + loja_id)"]
    L -->|"CASCADE"| T3["leads, conversas, mensagens, fichas, eventos"]
    L -->|"CASCADE"| T4["vendedores, usuarios (o admin geral não tem loja)"]
    T3 --> Q["Repositorios filtram por loja_id em toda consulta"]
    API["API: Depends(loja_autorizada)"] --> Q
```

Regras do schema:

1. **Todas as tabelas de negócio têm `loja_id` NOT NULL**, com FK `ON DELETE CASCADE` para `lojas.id`. Apagar uma loja remove tudo dela. Exceção: `leads_vistos` (spec 047) herda a loja pelo lead e pelo usuário; apagar a loja a leva pelas cascatas deles.
2. **Tabelas "uma linha por loja"** (`perfil_loja`, `regras_preco`, `pagamento_loja`, `config_followup`, `conexao_erp`, `credencial_erp`, `cadastro_erp_regras`, `troca_loja`, `onboarding_lojas`) usam o próprio `loja_id` como PK: o banco impede duas configurações da mesma loja.
3. **Unicidades são sempre escopadas por loja** quando fazem sentido: `leads (loja_id, canal, telefone)`, `taxas (loja_id, chave, bandeira)`, `tabela_troca (loja_id, marca, modelo, capacidade_gb)`, `estoque_local (loja_id, sku)`, `mapeamento_sku (loja_id, sku_externo)`, `perfis_atendimento (loja_id, numero)`. Exceções deliberadas: `usuarios.email` (global, porque o login é só por e-mail) e `mensagens (canal, id_externo)` (global, veja seção 8).
4. **O isolamento não é feito por Row Level Security**: não há RLS nem schema por loja. Quem garante é a **aplicação**: cada repositório recebe `loja_id` e o coloca no `WHERE` (por exemplo `Lead.id == lead_id AND Lead.loja_id == loja_id`), e as rotas `/lojas/{loja_id}` exigem `Depends(loja_autorizada)` (a sessão do usuário só vale para a própria loja; um teste de varredura quebra se uma rota ficar aberta). Os testes `tests/integration/test_isolamento_lojas.py` cobrem o vazamento entre lojas.
5. **Referências cruzadas não são validadas pelo banco entre lojas.** Exemplo: `leads.vendedor_id` aponta para `vendedores.id` sem garantir que o vendedor seja da mesma loja do lead (FK simples, não composta). A checagem é da aplicação (`RepositorioPainelSql.vendedor_existe` filtra por loja; `AtribuicoesLeadSql.atribuir` filtra o lead por loja).
6. **Chaves do Redis e tópicos do barramento** também carregam o `loja_id` quando é relevante (`painel:<loja_id>`, `webchat:<loja_id>:<sessao>`, `whatsapp:enviada:<loja_id>:<id>`, `simulador:<loja_id>:<sessao>`). As chaves de fila/trava usam o `conversa_id` (único globalmente).

---

## 5. Migrations

Ferramenta: Alembic, em `backend/migrations/`. `env.py` usa `Base.metadata` como alvo, `compare_type=True`, e aceita uma conexão já aberta (`config.attributes["connection"]`) para os testes rodarem as migrations dentro de uma conexão async. A URL vem de `sqlalchemy.url` ou, se ausente, de `get_settings().database_url`. Os IDs de revisão são sequenciais de 4 dígitos (`0001`...), e `down_revision` forma uma cadeia linear sem ramificações.

| Revisão | Arquivo | O que fez |
|---|---|---|
| 0001 | `0001_schema_inicial_multi_loja.py` | Cria `lojas`, `vendedores`, `leads` (+ `ix_leads_loja_id_etapa`), `conversas` (+ `ix_conversas_lead_id`), `eventos` (+ `ix_eventos_loja_id_criado_em`), `fichas`, `mensagens` (+ `ix_mensagens_conversa_id_criado_em`). |
| 0002 | `0002_configuracao_da_loja.py` | Cria as tabelas de configuração: `estoque_local`, `mapeamento_sku`, `perfil_loja`, `regras_preco`, `tabela_troca`, `taxas`. |
| 0003 | `0003_autor_da_mensagem.py` | Adiciona `mensagens.autor` (padrão `cliente`), faz backfill (`entrada` vira `cliente`; `saida` vira `ia`) e cria o CHECK. |
| 0004 | `0004_transcricao_audio.py` | Adiciona `mensagens.transcricao`. |
| 0005 | `0005_resposta_em_audio.py` | Adiciona `perfil_loja.responder_em_audio` (padrão `true`). |
| 0006 | `0006_followup.py` | Cria `config_followup` e o índice parcial `ix_eventos_followup_lead`. |
| 0007 | `0007_conexao_erp.py` | Cria `conexao_erp`; adiciona `estoque_local.erp_produto_id`, `vendedores.codigo_erp`, `leads.erp_cliente_id`, `leads.erp_orcamento_id`. |
| 0008 | `0008_pagamento_da_loja.py` | Cria `pagamento_loja` (sem backfill: sem linha vale o padrão do código). |
| 0009 | `0009_usuarios.py` | Cria `usuarios` (+ `ix_usuarios_loja_id`, UNIQUE de e-mail e CHECK de minúsculas). |
| 0010 | `0010_conversa_producao.py` | Conversa pronta para produção (M13): colunas novas em `perfil_loja` (garantia, entrega por motoboy, nome e papel do atendente, comandos do cliente, programa de indicação) e `config_followup` (textos por etapa, antecedência do recontato); cria `rastro_turno` e `fotos_estoque`. As colunas de `perfil_loja` estão na seção 3.8; as de `config_followup`, `rastro_turno` e `fotos_estoque` ainda não têm seção (ver **Documentação do banco atrasada em relação à migration 0010** na seção 8). |
| 0011 | `0011_onboarding_liberacao.py` | Onboarding guiado: adiciona `lojas.situacao_agente` e `lojas.onboarding_enviado_em`, o CHECK `ck_lojas_situacao_agente_valida` e cria `onboarding_lojas`. **Backfill por default em dois tempos:** a coluna nasce com default `'liberado'` (as lojas que já existem continuam atendendo no deploy) e logo depois o default passa a `'aguardando_onboarding'` (lojas novas nascem com a IA calada). O `downgrade` apaga a tabela, as duas colunas e o CHECK. |
| 0012 | `0012_perfil_atendimento.py` | Perfil de atendimento: adiciona `lojas.perfil_atendimento_ativo` (padrão `true`: lojas existentes ficam ligadas e sem versão, ou seja, no padrão da Power, o prompt não muda) e cria `perfis_atendimento` com o CHECK de situação, a UNIQUE `(loja_id, numero)` e os índices `(loja_id, numero DESC)` e `situacao`. O `downgrade` apaga a tabela e a coluna. |
| 0013 | `0013_perfil_formulario.py` | Perfil só por formulário e teste automático (M19): adiciona `tentativas_teste` (padrão 0), `conta_no_limite` (padrão `true`) e `aprovado_em` (preenchida com `decidido_em` nas linhas `aprovado`); **converte** os dados antigos para `respostas` (cumprimento e despedida viram uma lista de 1 item, até 5 frases de exemplo, expressões somadas às do formulário sem repetir até 5, `rapport = true`); `em_leitura` e `falha_leitura` viram `substituido`; troca o CHECK de `situacao` para `em_teste, em_revisao, aprovado, recusado, substituido`; **remove** `voz`, `conversas` e `divergencias`. O `downgrade` recria as três colunas (`voz` e `conversas` nulas, `divergencias` `'[]'`), mapeia `em_teste` para `em_revisao`, restaura o CHECK antigo e remove as colunas novas; os textos novos ficam em `respostas`, onde o código antigo os ignora. Só havia dados de teste e demo. |
| 0014 | `0014_retorno_ia.py` | Retorno da IA (M21): adiciona `config_followup.retorno_ia_minutos` (inteiro nulo, padrão 5 no servidor, então as lojas com linha ficam com 5) e o CHECK `ck_config_followup_retorno_ia_ok` (nulo ou de 2 a 60). `downgrade` remove o CHECK e a coluna. |
| 0015 | `0015_catalogo_cadastro.py` | Catálogo e cadastro (M23): `perfil_loja` ganha `nota_fiscal` (boolean nulo), `nota_fiscal_observacao` (varchar 200), `garantia_novo` e `garantia_seminovo` (varchar 300) e `outras_informacoes` (varchar 1000), todas nulas; `pagamento_loja` ganha `moedas` (varchar(16)[] não nulo, padrão `'{}'`); `regras_preco` ganha `regra_debito` (padrão `'com_taxa'`) e `desconto_debito_pct` (numeric 5,2, padrão 0) com dois CHECKs. **Sem backfill**: loja antiga mantém o débito como era e o texto antigo de `garantia` continua valendo. `downgrade` remove os CHECKs e as colunas. |
| 0016 | `0016_qualidade.py` | Raio-x da produção (M25): adiciona `usuarios.equipe` (boolean, padrão `false`) e cria `qualidade_dias`, `qualidade_conversas` (UNIQUE `(dia, conversa_id)`, índice `(dia, loja_id)`) e `qualidade_violacoes` (índices em `resultado_id` e `metrica`). `lead_id` e `conversa_id` ficam **sem FK**. Aditiva, sem backfill. `downgrade` apaga as 3 tabelas e a coluna. |
| 0017 | `0017_admin_geral.py` | Admin geral (M26, spec 014), só aditiva: `usuarios.admin` (boolean, padrão `false`), `usuarios.loja_id` passa a aceitar nulo e o CHECK `ck_usuarios_admin_sem_loja` liga admin a "sem loja". Os usuários de loja não mudam; a coluna `usuarios.equipe` (0016) continua no banco, sem uso. `downgrade` remove o CHECK, apaga os usuários admin, devolve `loja_id` a NOT NULL e remove `admin`. |
| 0018 | `0018_sem_juros_ate.py` | Parcelas sem juros até N (M27, spec 015), só aditiva: `regras_preco.sem_juros_ate` (integer NOT NULL, padrão 1) e o CHECK `ck_regras_preco_sem_juros_ate_valido` (`>= 1`). O padrão 1 mantém as lojas existentes como antes; o código antigo ignora a coluna (rollback do CD). O `downgrade` remove o CHECK e a coluna |
| 0019 | `0019_desconto_teto_pct.py` | Teto de desconto em % (M35, spec 024), só aditiva: `regras_preco.desconto_teto_pct` (numeric(5,2) NULL, sem CHECK). Loja existente fica com NULL e o teto em reais segue valendo; o código antigo ignora a coluna (rollback do CD). O `downgrade` apaga a coluna |
| 0020 | `0020_credencial_erp.py` | Chave do Mercado Phone por loja (M36, spec 025), só aditiva: cria `credencial_erp` (PK/FK `loja_id` CASCADE, `provedor`, `tipo`, `valor_cifrado` bytea, `atualizada_em`, dois CHECKs). **Não copia nada do `.env`**: a chave das lojas existentes entra pelo comando `scripts/migrar_chave_erp.py`. O código antigo ignora a tabela (rollback do CD). O `downgrade` derruba a tabela |
| 0021 | `0021_troca_loja.py` | Opção da troca por loja (M38, spec 028), só aditiva: cria `troca_loja` (PK/FK `loja_id` CASCADE e `mostrar_valor_troca` boolean NOT NULL, padrão `false` no servidor). **Sem backfill**: sem linha vale desmarcada, então as lojas existentes não mostram o valor do usado até o dono marcar. O código antigo ignora a tabela (rollback do CD). O `downgrade` derruba a tabela |
| 0022 | `0022_conversa_unica_por_lead.py` | Uma conversa por lead (M41, spec 031): para cada lead com mais de uma conversa, mantém a **mais recente** (`criado_em`, empate pelo maior `id`), move para ela as linhas filhas das outras (as FKs para `conversas` são lidas do `pg_constraint`, hoje `mensagens` e `rastro_turno`), **apaga** as duplicadas e troca `ix_conversas_lead_id` por índice **único**. `qualidade_conversas.conversa_id` não tem FK e não é movido. O `downgrade` volta o índice a não único; as conversas apagadas **não voltam**. O código antigo funciona com o índice único (rollback do CD) |
| 0023 | `0023_retorno_ia_opcoes.py` | Opções do retorno da IA (M42, spec 032), só aditiva: `config_followup` ganha `retorno_apos_fala_vendedor` (boolean NOT NULL, padrão `true`), `retorno_cliente_calado` (boolean NOT NULL, padrão `true`), `retorno_calado_minutos` (integer NOT NULL, padrão 15) e o CHECK `ck_config_followup_retorno_calado_minutos_ok` (5 a 120). **Backfill pelo padrão do servidor:** as lojas que já tinham linha ficam com A e B **ligadas** (decisão do dono, 2026-12-12), então o comportamento do retorno muda no deploy; o código antigo ignora as colunas (rollback seguro). `downgrade` remove o CHECK e as três colunas. |
| 0024 | `0024_apontamentos_regras_equipe.py` | Erros apontados e regras da equipe (M43, spec 033), só aditiva: cria `apontamentos` (FK `loja_id` CASCADE; `conversa_id`, `mensagem_id`, `usuario_id` e `decidido_por` `SET NULL`; CHECKs de `origem` e `situacao`; índices `(loja_id, situacao, criado_em)` e `(situacao, criado_em)`) e `regras_equipe` (FK `loja_id` CASCADE; `apontamento_id` e `criado_por` `SET NULL`; CHECK de 1 a 300 caracteres; índice `loja_id`). Tabelas novas, nada em tabela existente: o código antigo as ignora (rollback do CD seguro). O `downgrade` apaga as duas tabelas **com os dados** |
| 0025 | `0025_horario_ia.py` | Horário de atendimento da IA (M44, spec 034), só aditiva: cria `horario_ia` (PK/FK `loja_id` CASCADE, `dias` jsonb, `atualizado_em`). Sem linha = 24h, então nenhuma loja muda de comportamento. Tabela nova, nada em tabela existente: o código antigo a ignora (rollback do CD seguro). O `downgrade` apaga a tabela **com os dados** (as lojas voltam a 24h) |
| 0026 | `0026_eval_curadoria.py` | Curadoria do eval (spec 036), só aditiva: cria `eval_rodadas` (FK `disparada_por` SET NULL; CHECK de `situacao`; índice `criada_em` e índice único parcial `uq_eval_rodadas_em_andamento`), `eval_itens` (FK `rodada_id` CASCADE; CHECK de `tipo`; UNIQUE `rodada_item`), `eval_marcacoes` (FK `rodada_id` CASCADE e `admin_id`; CHECK de `alvo`; UNIQUE `rodada_item_alvo`) e `eval_decisoes_caso` (PK `caso_id`; CHECKs de `situacao` e `gravidade`; FK `admin_id`). Tabelas novas, nada em tabela existente: o código antigo as ignora (rollback do CD seguro). O `downgrade` apaga as quatro tabelas **com os dados** |
| 0027 | `0027_taxas_erp.py` | Estado das taxas do ERP (spec 038), só aditiva: `conexao_erp` ganha `usar_taxas_erp` (boolean NOT NULL, padrão `true`), `taxas_do_erp` (boolean NOT NULL, padrão `false`), `taxas_sincronizadas_em` (timestamptz nulo) e `taxas_avisos` (jsonb NOT NULL, padrão `'[]'`). Sem backfill: a próxima sincronização de cada loja preenche. O código antigo ignora as colunas (rollback do CD seguro). O `downgrade` remove as 4 colunas. A tabela `taxas` não muda |
| 0028 | `0028_ia_pausada.py` | Pausa da IA pelo dono (spec 044), só aditiva: `lojas` ganha `ia_pausada` (boolean NOT NULL, padrão `false`), então nenhuma loja existente muda de comportamento. O código antigo ignora a coluna (rollback do CD seguro). O `downgrade` remove a coluna **com os dados** (as lojas voltam a atender, mesmo as que o dono tinha desligado). **Número em disputa:** a spec 042 também planejou `0028_cadastro_erp` (outra sessão, sem PR na época): quem entrar na `main` depois renumera (`0029`) e ajusta o `down_revision` no rebase |
| 0029 | `0029_cadastro_erp.py` | Cadastro do ERP por loja (spec 042), só aditiva: cria `cadastro_erp_regras` (PK/FK `loja_id` CASCADE, `regras` jsonb, `vistos`/`vistos_em`, contador diário `sugestoes_dia`/`sugestoes_qtd`) e `cadastro_erp_pendentes` (PK `id`, FK `loja_id` CASCADE, `UNIQUE loja_produto`, índice `loja_id`, CHECK de `status_sugestao`); `conexao_erp` ganha `ultimo_bom_importados` (integer) e `ultimo_bom_em` (timestamptz), ambas nulas, **preenchidas a partir do relatório** de quem está com `ultimo_status = 'ok'`. Loja sem linha em `cadastro_erp_regras` usa as regras padrão (nada a migrar). O `downgrade` remove as colunas e as duas tabelas |
| 0030 | `0030_perfil_sem_teste.py` | Perfil vale na hora, sem teste (spec 045). `perfis_atendimento` ganha `enviado_por` (FK `usuarios` **SET NULL**), `aceite_em` e `aceite_texto` (nulas) ; **só aditiva**: `tentativas_teste`, `conta_no_limite` e `teste` ficam sem uso e a CHECK de `situacao` continua com as 5 situações, para o rollback do CD. **Promove as pendentes** (uma instrução só, por loja): a versão de maior `numero` entre as `em_teste`, as `em_revisao` e as `recusado` pelo teste automático (`aprovado_em IS NULL` e `teste->'quebrados'` não vazio), se for mais nova que a `aprovado` mais recente, vira `aprovado` (`aprovado_em = decidido_em = now()`, `motivo_recusa = NULL`) e a aprovada anterior vira `substituido`; as `em_teste` e `em_revisao` que sobrarem viram `substituido`; recusas da equipe **não** são promovidas. `mensagens` ganha `perfil_versao_id` (uuid nulo, FK `perfis_atendimento` **SET NULL**, sem índice). O `downgrade` remove as colunas novas; a promoção **não** é desfeita. O código anterior roda sobre o banco migrado (rollback do CD sem `downgrade`) |
| 0031 | `0031_papeis.py` | Logins da loja com papel (spec 046), **só aditiva**: `usuarios` ganha `papel` (text nulo, CHECK `ck_usuarios_papel_valido`: nulo ou `gerente`/`vendedor`), `vendedor_id` (uuid nulo, FK `vendedores.id` **SET NULL**, índice único parcial `uq_usuarios_vendedor_id`) e `nome` (text nulo). **Backfill:** `UPDATE usuarios SET papel = 'gerente' WHERE NOT admin` (o dono de hoje continua podendo tudo). O código anterior ignora as colunas e ainda cria login sem papel (que vale gerente na leitura), então o rollback do CD é seguro. As sessões abertas no Redis, sem `papel`, valem gerente até expirar. O `downgrade` remove o CHECK, o índice, a FK e as 3 colunas. Renumerada de 0030 para 0031 porque a spec 045 entrou antes na `main` |
| 0032 | `0032_vistos.py` | Visto por login e hora da atribuição (spec 047), **só aditiva**: cria `leads_vistos` (PK `(lead_id, usuario_id)`, FKs **CASCADE** para `leads` e `usuarios`, índice `ix_leads_vistos_usuario_id`), `leads` ganha `vendedor_atribuido_em` (timestamptz nulo, **sem backfill**: o antigo conta como visto) e nasce o gatilho `leads_atribuicao` (função plpgsql `leads_grava_atribuicao`) que grava a hora quando `vendedor_id` passa a um vendedor diferente. O código anterior ignora a tabela e a coluna, então o rollback do CD é seguro. O `downgrade` remove o gatilho, a função, a coluna e a tabela |
| 0033 | `0033_horario_loja.py` | Horário da loja em grade (spec 053), **só aditiva**: `perfil_loja` ganha `horario_observacao` (text NOT NULL, padrão `''`) e, linha a linha, converte `horarios` do texto livre para o canônico quando `converter_texto_livre` entende **tudo** (feriado vira a observação); o ilegível e o que já era canônico ficam intactos. O código anterior ignora a coluna e lê o mapa canônico (rollback do CD seguro). O `downgrade` só remove a coluna: a conversão **não** é desfeita. Importa `app.domain.horario_loja` (função pura): se ela mudar depois, a migration antiga roda com a versão nova |

**Como rodar e reverter** (CLAUDE.md §5; a partir de `backend/`):

| Ação | Comando |
|---|---|
| Aplicar tudo | `uv run alembic upgrade head` |
| Voltar tudo | `uv run alembic downgrade base` |
| Voltar uma | `uv run alembic downgrade -1` |
| Gerar a partir dos modelos | `uv run alembic revision --autogenerate -m "descricao"` |

O Postgres de desenvolvimento sobe com `bash infra/dev.sh up` (porta 5432). Em produção o deploy aplica as migrations do release (veja [deploy-vps.md](deploy-vps.md) e [apps/infra.md](apps/infra.md)).

**Convenções:**

- Toda mudança de `models.py` vem acompanhada de uma migration (o teste `test_banco.py::test_migrations_sobem_e_descem` sobe até `head`, desce até `base` e sobe de novo, comparando a lista de tabelas; **ao criar tabela nova, atualize o conjunto `TABELAS` desse teste**).
- Toda migration tem `downgrade()` funcional.
- Mudanças em dados existentes ficam na mesma migration (ex.: 0003 faz o `UPDATE` de backfill antes do CHECK).
- Constraints seguem a `NAMING_CONVENTION`; nas migrations os nomes vêm de `op.f(...)`.
- Colunas novas em tabelas existentes têm padrão no servidor ou são nulas (migrations aditivas, sem derrubar o app durante o deploy).

---

## 6. Dados no Redis

Um único Redis (`REDIS_URL`, padrão `redis://localhost:6379/0`) atende vários usos (a tabela abaixo lista cada chave). Nada aqui é fonte de verdade de negócio.

| Uso | Chave / tópico | Tipo e formato | TTL | Quem usa |
|---|---|---|---|---|
| Sessão de login | `[prefixo]sessao:<sha256(token)>` | string JSON `{"usuario_id", "loja_id", "papel", "vendedor_id"}` (`papel` e `loja_id` nulos no admin; sessão anterior à 0031 não tem `papel` e vale gerente) | `SESSAO_TTL_HORAS` x 3600 (padrão 168 h = 7 dias), **renovado a cada uso** (`renovar`) | `SessoesRedis` (`adapters/outbound/auth/sessoes.py`); cookie de sessão tem o mesmo `max_age` |
| Índice de sessões do usuário | `[prefixo]sessoes_usuario:<usuario_id>` | set de hashes de token | mesmo TTL, renovado junto | `SessoesRedis.encerrar_do_usuario` (derruba todas as sessões ao redefinir senha, com opção de manter a atual) |
| Limite de login | `[prefixo]login_falhas:<chave>` onde chave é `email:<email>` ou `ip:<ip>` | inteiro (contador via `INCR`) | `LOGIN_JANELA_MIN` x 60 (padrão 15 min), definido na primeira falha da janela | `LimiteTentativasRedis` (`limite.py`); bloqueia ao atingir `max_falhas` e devolve os segundos restantes (maior TTL entre as chaves); `limpar` apaga após login válido |
| Fila de debounce (arq) | `[prefixo]ultima_mensagem:<conversa_id>` | string com epoch em ms da última mensagem não processada | 24 h | `AgendadorArq` (`infra/fila.py`); compartilhado entre API e workers |
| Jobs do arq | chaves internas do arq (`arq:queue`, `arq:job:*`, `arq:in-progress:*`, resultados) com `job_id = [prefixo]conversa:<id>:<ts_ms>` (e sufixo `:t<hex>` em nova tentativa) | estruturas do arq | adiados por `FILA_JANELA_S` (padrão 10 s); `keep_result=0` | worker (`app/infra/worker.py`, função `processar_conversa`); `scripts/amostrar_fila.py` olha `arq:in-progress:*` |
| Trava de conversa | `[prefixo]trava:<conversa_id>` | string com token da posse (`SET NX PX`) | `FILA_TRAVA_TTL_S` (padrão 300 s desde a spec 031); **renovada** a cada `FILA_TRAVA_RENOVACAO_S` (60 s) enquanto o turno roda (compare-and-pexpire em Lua, só o dono); liberada por compare-and-delete em Lua | `TravaRedis`: garante um processamento por conversa por vez |
| Descartes seguidos | `[prefixo]descartes:<conversa_id>` | inteiro (`INCR`) | 1 h | `DescartesRedis`: conta respostas descartadas porque o cliente escreveu de novo (limite `FILA_MAX_DESCARTES`, padrão 2) |
| Eco de mensagem enviada | `whatsapp:enviada:<loja_id>:<id_whatsapp>` | string `"1"` | 1 h (`TTL_PADRAO_S`) | `RegistroEnviadasRedis` (`adapters/outbound/canal/enviadas.py`): marca ids que a própria API enviou para ignorar o eco `fromMe` do webhook; também usado ao avisar vendedor |
| Barramento (pub/sub) | canal `painel:<loja_id>` | JSON do `EventoPainel.para_dict()` (`EtapaMudou`, `MensagemNova`, `DonoMudou`, `LeadRemovido`; discriminador no campo `evento`) | não persiste (pub/sub puro; quem não está assinando perde) | `BarramentoRedis` (`barramento/redis.py`) + `PublicadorPainelBarramento`; consumido pelo SSE do painel |
| Barramento do webchat | canal `webchat:<loja_id>:<sessao>` | JSON `{"tipo", "texto", "midia_url", ...}` da saída | não persiste | `WebChatAdapter` publica; o SSE do chat do Simulador (`/lojas/<id>/simulador/sessoes/<sessao>/stream`) assina |
| Sessão do simulador | `[prefixo]simulador:<loja_id>:<sessao>` | string `"1"` | 30 dias (`TTL_PADRAO_S`), **renovado a cada `registrar`** (não a cada mensagem) | `SessoesSimuladorRedis` (`adapters/outbound/simulador/sessoes_redis.py`): `POST /lojas/{id}/simulador/sessoes` (API) registra; a trava `GuardaLiberacao` (worker, vigia, comandos) consulta `e_simulador`. Só existir a chave libera a IA numa loja ainda não liberada. Prefixo padrão vazio (`PREFIXO_SIMULADOR` em `app/infra/simulador.py`), igual em API e worker |

Notas:

- O `prefixo` das chaves de fila (`PREFIXO_FILA` em `app/infra/composicao.py:87`) é `""` em produção; **só os testes usam prefixos** (`teste:<hex>:`, fixture `prefixo_redis`) para não colidirem entre si nem com o Redis de desenvolvimento. `TravaRedis` e `RegistroEnviadasRedis` instanciados na composição usam seus prefixos padrão (a trava, vazio).
- Segurança das sessões: **só o hash SHA-256 do token** é guardado no Redis; o token em claro só existe no cookie do navegador.
- Existe também `BarramentoEmMemoria` (`barramento/memoria.py`), usado apenas em testes e em execução de processo único; não cruza processos.
- O worker (arq) tem dois crons de 5 em 5 minutos (`followup_automatico` e `sincronizar_estoque_erp`), ambos `unique=True`, e o `retorno_ia` e a `varredura_sem_resposta` (spec 031) **a cada minuto** (também `unique=True`); o estado do cron também vive no Redis do arq.

---

## 7. Banco de teste

Os testes de integração (`backend/tests/integration/`, marcados `@pytest.mark.integration`) **nunca tocam o banco de desenvolvimento**.

```mermaid
sequenceDiagram
    participant T as Teste
    participant F as fixture db_url
    participant A as Postgres de teste (porta 5433)
    T->>F: pede db_url
    F->>A: CREATE DATABASE teste_<8 hex> (AUTOCOMMIT)
    F-->>T: URL do banco novo
    T->>A: alembic upgrade head (fixture session)
    T->>A: roda o teste
    T-->>F: fim
    F->>A: DROP DATABASE IF EXISTS ... WITH (FORCE) (conexao nova)
```

- **Servidor de teste:** `TEST_DATABASE_URL` (padrão `postgresql+asyncpg://teste:teste@localhost:5433/teste`, `Settings.test_database_url`), um Postgres em `tmpfs` do `docker-compose` (CLAUDE.md §5). Redis dos testes é o mesmo `REDIS_URL`, isolado por **prefixo** de chave e nome de fila próprios por teste.
- **Fixtures** (`backend/tests/integration/conftest.py`):
  - `db_url`: conecta ao banco administrativo, cria `teste_<id>` único, entrega a URL e derruba o banco no final (com `FORCE`, usando conexão nova, porque a conexão do `CREATE` pode ter ficado ociosa por muito tempo).
  - `session`: aplica as migrations (`aplicar_migrations` roda `alembic upgrade head` por uma conexão async via `conn.run_sync`) e entrega uma `AsyncSession` ligada ao banco novo. Ou seja, **os testes exercitam o schema real das migrations**, não `create_all`.
  - `redis_pool` / `prefixo_redis`: pool arq com `ping`; pulam o teste se o Redis estiver fora.
- **Servidor fora do ar:** o teste é **pulado** (`pytest.skip`). Com `EXIGIR_INTEGRACAO=1` (usado no CI) ele **falha**, para o pipeline não ficar verde sem ter testado.
- **Testes de API de integração** usam `app.dependency_overrides[get_session]` apontando para o banco isolado; `tests/integration/lojas.py` cria lojas direto no banco (`criar_loja_no_banco`), pois não há `POST /lojas`.
- **Fixture global autouse** (`backend/tests/conftest.py`): libera `loja_autorizada` por override, exceto nos testes marcados `autenticacao_real`. O arquivo também zera as chaves de API (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `MERCADOPHONE_API_KEY`) e fixa `LLM_PROVIDER=anthropic`: **testes nunca chamam APIs pagas**. Uma segunda fixture autouse só age nos testes marcados `conversa` e exige 2 turnos (ver [apps/fluxo-dev.md](apps/fluxo-dev.md)).
- **Cobertura relevante ao banco:** `test_banco.py` (migrations sobem e descem; CRUD básico; idempotência de `(canal, id_externo)`), `test_config_repositorios.py`, `test_atendimento_sql.py`, `test_conversas_sql.py`, `test_distribuicao_sql.py`, `test_followup_sql.py`, `test_painel_sql.py`, `test_metricas_sql.py`, `test_usuarios_sql.py`, `test_isolamento_lojas.py`, `test_sessoes_redis.py`, `test_limite_tentativas_redis.py`, `test_fila_redis.py`, `test_barramento_redis.py`, `test_registro_enviadas_redis.py`, `test_seed.py`, `test_popular_metricas_demo.py`.

Comandos: `cd backend && uv run pytest -m "not integration" -n auto` (rápidos) e `uv run pytest` (tudo; exige o Postgres de teste e o Redis no ar).

---

## 8. Decisões e pegadinhas de modelagem

**Decisões**

- **`leads.etapa` é texto livre (`varchar(32)`) sem CHECK.** As etapas do kanban são regra de domínio (`Etapa` em `app/domain/kanban.py`), validadas e movimentadas pelo código; assim, mudar o funil não exige migration. Custo: o banco aceita qualquer string. Se um valor inválido entrar, `Etapa(lead.etapa)` levanta `ValueError` ao ler. `leads.dono`, ao contrário, tem CHECK (`ia`/`vendedor`) e `canal` não tem.
- **Idempotência de mensagem por `(canal, id_externo)`.** O webhook do canal pode chegar duas vezes; a UNIQUE + `ON CONFLICT DO NOTHING` descarta a repetição sem erro. `id_externo` NULL (saídas da IA e do vendedor pelo painel) não colide, então essas não são deduplicadas.
- **Ficha versionada (append-only).** Em vez de `UPDATE`, cada estado novo é uma linha (`versao + 1`); a UNIQUE `(lead_id, versao)` serve de proteção caso a fila falhe em serializar uma conversa. Lê-se sempre a maior versão.
- **Transcrição do LLM dentro de `eventos`**, sem tabela própria e sem migration (`llm_mensagem`/`llm_cursor`). É só-INSERT, preserva os blocos de thinking com assinaturas intactos. O vínculo com a conversa é pelo `payload->>'conversa_id'` (JSON), com `lead_id` como filtro.
- **Configuração com "sem linha = padrão do código"** (`pagamento_loja`, `config_followup`, e `obter_*` devolvendo `None` em perfil/preço). Evita backfill ao adicionar recursos.
- **Valores "especiais" codificados em colunas:** `SEM` da tabela de troca = coluna NULL + flag `_sem` (com CHECK de coerência); "igual" em `taxas` = `taxa_pct` NULL.
- **Dinheiro em `Numeric(12,2)`** (e `Numeric(12,4)` para o valor do desconto Pix, que pode ser percentual); no JSON, sempre string decimal. Nunca float (CLAUDE.md §6).
- **Segredos fora do banco, ou só cifrados:** senhas só em hash; tokens de sessão só em hash (Redis); a chave do ERP de cada loja fica em `credencial_erp` **cifrada com Fernet**, e a chave mestra (`CHAVE_MESTRA_SEGREDOS`) fica só no `.env` do servidor. Perder a chave mestra torna todas as chaves ilegíveis (cada dono cola de novo); não há rotação.
- **Exclusão lógica em vendedores:** vendedores ausentes da lista salva viram `ativo=false` em vez de apagados, porque leads, conversas e eventos os referenciam.
- **Transação por método nos repositórios do worker** (`commit` em cada operação: `conversas`, `processamento`, `atendimento`, `followup`, `painel`), porque API e worker são processos separados e precisam enxergar o que o outro gravou. Os repositórios de **configuração** (`config.py`), `conexao_erp`, `vinculo_erp`, `distribuicao` e `usuarios` só fazem `flush`: quem abre a unidade de trabalho (`session.unidade_de_trabalho`, commit ao sair sem erro, rollback em exceção) fecha a transação.
- **Trava consultiva por loja** (`pg_advisory_xact_lock`) em duas operações: troca do estoque (`estoque_local:<loja>`) e distribuição de leads (`distribuicao-leads:<loja>`), liberadas no commit/rollback.
- **Dados de demonstração marcados sem mudar o schema:** `scripts/popular_metricas_demo.py` cria leads com `telefone` = `demo:NNNNNN` (prefixo `demo:` que nunca é telefone real) e eventos com `payload.demo = true`; conversas e mensagens nascem presas a esses leads. `--remover` apaga eventos pela marca e leads pelo prefixo (CASCADE leva conversas e mensagens). Usa lock consultivo `popular_metricas_demo:<loja>` para evitar duas execuções simultâneas e recusa o banco de teste. Veja [desempenho.md](desempenho.md). O seed da loja demo é outra coisa: usa `LOJA_DEMO_ID` fixo e IDs fixos de vendedores, é idempotente e **não** marca os dados.

**Pegadinhas e dívidas**

- **`leads.atualizado_em` não atualiza.** O `onupdate` é só do ORM e todo o código usa `update()` do Core; não há trigger. Evite usá-lo como "última atividade".
- **`(canal, id_externo)` é global, não por loja.** Se duas lojas recebessem o mesmo `id_externo` no mesmo canal (ex.: ids de webchat gerados por cliente, ou colisão em webhooks), a segunda mensagem seria silenciosamente descartada. No WhatsApp/Instagram os ids são do provedor (únicos), mas é um acoplamento a ter em mente.
- **`eventos.lead_id` com SET NULL + reset do painel:** `apagar_lead` apaga conversas, mensagens e fichas em cascata, mas os eventos ficam órfãos (`lead_id` NULL) e continuam contando nas métricas por loja. As consultas de transcrição filtram por `lead_id`, então a transcrição do LLM de um lead apagado fica inacessível (e sem limpeza automática: cresce).
- **Consultas ao `payload` sem índice próprio.** A transcrição filtra `payload->>'conversa_id'` e ordena por `(payload->>'seq')::int` sobre `eventos` com `lead_id` + `tipo`; o único índice com `lead_id` é parcial para `tipo = 'followup'` (`ix_eventos_followup_lead`), e `ix_eventos_loja_id_criado_em` não cobre `lead_id`. Em leads com muitos eventos isso depende de varredura. As métricas fazem SQL cru sobre `payload` (`jsonb_typeof`, `payload->>'nome'`) filtrando por `loja_id` + período, coberto pelo índice `(loja_id, criado_em)`.
- **FKs não garantem coerência de loja** (veja seção 4, item 5): `leads.vendedor_id`, `mensagens.conversa_id` e `fichas.lead_id` apontam para a PK da outra tabela sem checar que o `loja_id` bate. Depende dos repositórios.
- **Nomes de UNIQUE sem prefixo da convenção.** As UNIQUE declaradas com `name=` (`contato`, `canal_id_externo`, `lead_versao`, `loja_sku`, `loja_sku_externo`, `loja_chave_bandeira`, `loja_modelo_cap`) ficam com o nome curto literal, que é também o nome do índice criado no Postgres (índices compartilham o namespace do schema). Hoje não colidem, mas um nome genérico novo pode colidir. Só `usuarios` usa `uq_usuarios_email`.
- **`conversas` é 1:N no schema, 1:1 na prática.** Nada impede várias conversas por lead; o código escolhe a mais recente (`ORDER BY criado_em DESC LIMIT 1`) em vários lugares (`DISTINCT ON`). Se algum fluxo passar a criar uma segunda conversa, o kanban e o follow-up passariam a olhar só a última.
- **`usuarios` permite vários por loja** (sem unicidade em `loja_id`), mas toda a documentação e os scripts operam com um login por loja; o aviso está no docstring do modelo (`models.py:435`).
- **`mapeamento_sku.substituir` não usa trava consultiva** (o estoque usa). Duas importações simultâneas do mapeamento da mesma loja podem bater na UNIQUE `loja_sku_externo`.
- **`telefone` guarda identificadores que não são telefone** (sessão do webchat, id do Instagram, `demo:NNNNNN`). `varchar(32)` limita o tamanho desses ids.
- **Estoque e tabela de troca são "apaga e reinsere"**: `substituir`/`salvar_*` fazem `DELETE` + `INSERT` na mesma transação; os UUIDs das linhas mudam a cada importação (nada hoje referencia `estoque_local.id` ou `tabela_troca.id`, mas qualquer FK futura para essas tabelas quebraria).
- **Redis compartilhado:** sessões, limite de login, fila e barramento dividem o mesmo Redis e o mesmo banco lógico (`/0`). Um `FLUSHDB` derruba sessões (todos precisam logar de novo), contadores de limite, fila de conversas pendentes e o cache de ecos. Dados de negócio permanecem no Postgres.
- **`ConexaoErpRow.provedor` só aceita `mercadophone`** por CHECK; adicionar outro ERP exige migration que altere a constraint.
- **Documentação do banco atrasada em relação à migration 0010**: `rastro_turno`, `fotos_estoque` e as colunas novas de `config_followup` não têm seção nas tabelas acima (só a linha da migration); as colunas de `perfil_loja` foram detalhadas na seção 3.8 no M23. Os modelos em `models.py` são a fonte até alguém detalhá-los.
- **`lojas.situacao_agente` é texto com CHECK, não enum do Postgres**, e a migration 0011 **troca o default depois de criar a coluna**: um `INSERT` direto na tabela (script, teste) sem informar a coluna cria a loja **calada** (`aguardando_onboarding`). Lojas criadas por `criar_loja.py` também nascem assim; só o seed (`demo`) força `liberado`.
- **Liberar não exige onboarding enviado no banco**: a regra (`liberar` só de `aguardando_liberacao`, ou `--forcar`) está no domínio, não em constraint. Um `UPDATE` manual pula tudo.
- **`perfis_atendimento.situacao` é texto com CHECK, não enum do Postgres** (como `lojas.situacao_agente`): situação nova exige migration que altere a constraint (a 0013 já trocou `em_leitura`/`falha_leitura` por `em_teste`; o domínio deixou de gravar `em_teste` e `em_revisao` na spec 045, mas a CHECK ainda as aceita). Desde o M19 o banco **não guarda mais texto de cliente** nessa tabela (as conversas anonimizadas saíram com a leitura). A migration 0013 apaga a `voz` lida: o downgrade não a recupera. `respostas` é JSON sem esquema: registro antigo sem os campos novos é lido com listas vazias e `rapport = true`.
- **A chave `simulador:<loja>:<sessao>` é a única "permissão" do simulador**: se o Redis for limpo (`FLUSHDB`), o Simulador do painel deixa de ser respondido numa loja não liberada até a pessoa abrir uma nova sessão (o painel guarda a sessão no navegador e não a reabre sozinho; use "Nova conversa").
- **O retorno da IA roda uma consulta sobre `eventos` e `mensagens` a cada minuto** (`LeituraRetornoSql`, M21): para cada lead com `dono = 'vendedor'` lê o `payload->>'dono'` dos `dono_mudou` e as mensagens da conversa. Filtra por `leads.dono` primeiro, então o custo cresce com o número de leads **com o vendedor**, não com o histórico da loja; mesmo assim os `eventos` do lead não têm índice (só o parcial de `followup`) e a tech-spec 009 previu criar um índice só se o `EXPLAIN` mostrasse varredura cara (não criado na 0014).
- **`mensagens` não guarda se a mensagem do vendedor foi enviada.** Não existe coluna `enviada`: toda linha com `autor = 'vendedor'` e `direcao = 'saida'` conta como "o vendedor falou" para o retorno da IA, mesmo que o canal tenha falhado na entrega. A tech-spec 009 supunha a coluna.
- **`retorno_ia_minutos` aceita `NULL` com sentido** ("a IA nunca volta"), ao contrário das outras colunas de `config_followup` (todas `NOT NULL`). O padrão de servidor 5 só vale para linha nova que omite a coluna; um `INSERT` que escreve `NULL` desliga o retorno.
- **A bandeira da ficha é nula por desenho desde o M22 (spec 010).** `fichas.dados.ficha.pagamento.bandeira` só vem preenchida se o cliente a disser sozinho; a IA não a pergunta mais e o valor do cartão usa a maior taxa entre as bandeiras (a tabela `taxas` segue por bandeira). Quem lê a ficha (painel, acordo, resumo do vendedor) precisa tratar `null` (`acordo._bandeira` devolve vazio). Sem migration.
- **`perfil_loja.nota_fiscal` é um booleano de três estados** (`NULL` = a loja não informou). Qualquer `COALESCE(nota_fiscal, false)` ou comparação `= false` trataria "não informado" como "não emite"; o código (`_linha_nota_fiscal` no prompt e `_responder_nota_fiscal` no FAQ) só afirma algo quando o valor não é nulo (M23).
- **Garantia tem dois mundos ao mesmo tempo** (M23): `garantia` (texto único antigo) e `garantia_novo`/`garantia_seminovo`. O banco aceita os três preenchidos; quem decide qual vale é `domain/intencoes.py::garantias_da_loja` (texto do tipo; vazio, usa o antigo), usada pelo FAQ, pelo prompt e, via `application/agente/proposta.py::garantia_do_item`, pelo texto do preço e pela ficha de confirmação. O painel preenche os dois campos novos com o texto antigo quando a loja só tinha ele, e ao salvar o `garantia` antigo continua guardado.
- **Um `PUT` de perfil ou de pagamento que não envia os campos novos os zera** (M23): o `PUT` substitui a linha inteira, e campo ausente do JSON assume o padrão do schema (`nota_fiscal` nulo, textos nulos, `moedas` vazio). O painel manda sempre todos os campos; um cliente antigo da API (script, integração) apagaria nota fiscal, garantias, outras informações e moedas ao salvar.
- **`pagamento_loja.moedas` é `ARRAY(varchar(16))` sem CHECK**: um valor fora de `dolar`/`guarani`/`peso` gravado por fora da API quebra a leitura (`Moeda(m)` levanta `ValueError` em `obter_config_pagamento`) e, como a config é lida a cada turno, o turno da loja passa a falhar. A API valida; um `UPDATE` manual não.
- **A regra do débito mora em `regras_preco`, não em `pagamento_loja`** (M23), embora a tela mostre o débito junto das formas de pagamento: ela é gravada pelo `PUT /config/preco`. `desconto_debito_pct` só vale com `regra_debito = 'desconto'`; o CHECK aceita `com_taxa` com percentual 5, mas o repositório ignora o percentual nesse caso.
- **`qualidade_*` guarda texto de conversa real (anonimizado) por 90 dias**: o `trecho` passa por `anonimizar` (telefone, e-mail, CPF, cartão e nomes do cliente viram `[telefone]`, `[email]`, `[cpf]`, `[cartao]`, `[cliente]`) antes de gravar, mas é heurística: um dado pessoal fora dos padrões (endereço, apelido) pode passar. Por isso só o admin geral lê (`admin_autorizada`). `lead_id`/`conversa_id` são sem FK de propósito, então não há cascata quando o lead é apagado no painel.
- **`usuarios.equipe` ficou sem uso (dívida)**: desde a 0017 nada lê nem grava a coluna (o admin é `usuarios.admin`), mas ela continua no banco e no `UsuarioRow` para o rollback do CD (o release anterior a lê e usa join interno) e para o modelo bater com o banco. Remover numa migration futura, depois que nenhum release antigo precisar dela. Quem era `equipe` perdeu o acesso à "Qualidade da IA": o admin é um login novo, sem loja.
- **`usuarios.loja_id` nulo exige cuidado em todo join**: o repositório de usuários usa `outerjoin` com `lojas`; um `JOIN` interno novo esconderia o admin. O `downgrade` da 0017 **apaga** os admins (as FKs que apontam para `usuarios.id`, como a marca "não é erro", são SET NULL).
- **`regras_preco.sem_juros_ate` tem padrão 1, e 1 significa "sem parcelamento sem juros" (M27).** Não é "sem juros no 1x": com `repassa_taxa` e valor 1, o 1x continua com a taxa de 1x, como antes da coluna. Só `>= 2` zera a taxa até N parcelas. Sem `repassa_taxa` o campo é ignorado (tudo já é sem juros) e a tela o desabilita enviando 1. O banco não tem o CHECK `sem_juros_ate <= max_parcelas`: a API valida os dois campos juntos no mesmo PUT, mas um valor gravado por fora dela (SQL direto) com `sem_juros_ate > max_parcelas` faz `RegrasPreco` levantar `SemJurosAcimaDoMaximo` ao ler a config.
- **`regras_preco.desconto_teto_pct` nulo é "sem teto em %", não "sem desconto" (M35, spec 024).** Nulo mantém o `desconto_teto` em reais; preenchido, o teto é `preço * pct / 100` e o teto em reais vira reserva (a API ainda o exige). Não há CHECK de `0 < pct <= 100`: quem garante é `PoliticaDesconto.__post_init__` (levanta `ValueError` ao ler a config) e a validação da API (422); um valor gravado por SQL direto fora da faixa derruba a leitura da config da loja. A checagem de qualidade da IA (`qualidade_fonte.py`) lê só `desconto_teto`.
- **`credencial_erp` só é segura enquanto a chave mestra estiver fora do banco e do backup do banco.** Quem tiver o dump do Postgres **e** a `CHAVE_MESTRA_SEGREDOS` lê todas as chaves; guarde a chave mestra no mesmo cofre das outras chaves do `.env`, não junto do dump. O `tipo` revela o formato (`token_link` ou `chave`), nunca o valor. Trocar a chave mestra sem recolar as chaves faz a leitura levantar `CredencialIlegivel` (a loja aparece como "chave recusada"). `conexao_erp.ultimo_status = 'chave_recusada'` não é zerado ao salvar chave nova: só a próxima sincronização o troca.
- **`troca_loja` sem linha é "desmarcada", e o `PUT` da troca sem a caixa mantém o valor gravado (spec 028).** `salvar_tabela_troca` apaga e reinsere as linhas de `tabela_troca`, mas a opção sobrevive (é outra tabela). A grade do painel só manda `mostrar_valor_troca` quando o dono mexeu na caixa (`TrocaSchema.mostrar_valor_troca` é `bool | None`: `null` mantém), e a planilha de troca **não lê nem zera** a opção. Um `PUT` que mande `false` desmarca de propósito. O GET devolve sempre `true`/`false`.
- **A varredura e a recuperação leem `eventos` por `lead_id`, `tipo` e `payload->>'mensagem_id'` sem índice próprio (spec 031).** `eventos` só tem `ix_eventos_loja_id_criado_em` e o parcial do follow-up; o `NOT EXISTS` da consulta da varredura (todo minuto) e a contagem de `registrar_falha` filtram por `lead_id`/`tipo`/JSON e podem varrer muitas linhas conforme a tabela cresce. Dívida a acompanhar: um índice parcial `(lead_id) WHERE tipo = 'turno_falhou'`, como o do follow-up.
- **A migration 0022 apaga conversas (spec 031).** A junção é irreversível e o `downgrade` não as recria; conferir antes do deploy com `SELECT lead_id, count(*) FROM conversas GROUP BY 1 HAVING count(*) > 1`.
- **As opções do retorno da IA nasceram ligadas nas lojas que já existiam (migration 0023, M42).** O `DEFAULT true` do servidor vale para a linha antiga de `config_followup`: depois do deploy, a IA volta mesmo quando o vendedor já falou (A) e retoma o cliente calado (B) em toda loja com linha. Loja sem linha usa os mesmos padrões no domínio. O dono decidiu assim em 2026-12-12; quem quiser o comportamento antigo desliga as duas caixas em Ajustes.
- **A consulta do retorno ficou maior (M42).** A CTE de `LeituraRetornoSql` agora calcula também `ultima_fala_vendedor_em`, `cliente_escreveu_desde_transferencia` e as opções da loja; segue filtrada por `leads.dono = 'vendedor'` primeiro e continua sem índice próprio em `eventos` (mesma ressalva do M21).
- **`apontamentos.texto_original` é cópia e pode ter dado do cliente (spec 033).** A loja o lê como está e o admin lê anonimizado só na API (`domain/anonimizar.py` com o nome do lead); no banco o texto fica cru, então um dump ou consulta direta mostra telefone ou nome citados pela IA. Conversa e mensagem apagadas viram `NULL` (`SET NULL`) e o apontamento continua, mas sem o nome do lead a anonimização do admin perde esse mascaramento. A mesma mensagem pode ter vários apontamentos (sem UNIQUE).
- **O limite de 30 regras e o de 300 caracteres de `regras_equipe` só valem pela aplicação (e o de 300 também por CHECK) (spec 033).** O `FOR UPDATE` em `lojas` evita a corrida entre duas criações, mas `regras_equipe` não tem constraint de contagem; script que insira direto passa do limite e todas as regras entram no prompt da loja.
- **`horario_ia.dias` é JSON sem validação no banco (spec 034).** O formato (7 itens, `HH:MM`, fim depois do início, um dia aberto) só é garantido por `HorarioIa`; uma linha escrita à mão com `dias` fora do formato quebra `RepositorioHorarioIaSql.obter` (`KeyError`/`ValueError`) e, como a `GuardaLiberacao` lê o horário a cada turno, derruba o turno daquela loja. Edite sempre pela API.
- **As tabelas `eval_*` não têm `loja_id` (spec 036).** São da plataforma, e só o admin geral as lê, pela rota `/admin/eval` (a regra 1 da seção 4 não vale para elas, como já acontece com `qualidade_dias`). `eval_marcacoes.item_id` é texto solto, sem FK para `eval_itens`: apagar uma rodada leva as marcações junto (CASCADE pela rodada), mas nada no banco impede uma marcação de um item inexistente; quem confere é o `MarcarConcordancia`.
- **A decisão do caso (`eval_decisoes_caso`) não é versionada e não acompanha a rodada (spec 036).** A PK é o `caso_id`, então a decisão nova sobrescreve a anterior; ela só vale enquanto o `caso_hash` for o do caso atual. O `curadoria.json` do repositório, e não esta tabela, é o que o eval carrega (o teste automático do perfil, que também o lia, saiu na spec 045).
- **`eval_itens` guarda ~2 MB de JSON por rodada e nada é apagado (spec 036).** Três rodadas por dia dão uns 2 GB por ano; a limpeza de rodadas antigas sem marcação é dívida declarada na spec.
- **A origem das taxas é da loja inteira, não da linha (spec 038).** `taxas` não diz de onde veio cada valor; `conexao_erp.taxas_do_erp` vale para a tabela toda. Apagar a `conexao_erp` apaga a origem e a grade volta a ser editável com os últimos valores.
- **`conexao_erp.ultimo_relatorio` não guarda o resultado das taxas (spec 038).** O `{status, avisos}` das taxas só vai na resposta do "Sincronizar agora"; o cron não o grava, e quem recarrega a tela depois vê só `taxas_avisos` (aviso da última tentativa) e `taxas_sincronizadas_em`.
- **`lojas.ia_pausada` é independente de `situacao_agente` e nenhuma constraint as relaciona (spec 044).** O banco aceita `ia_pausada = true` com a loja em qualquer situação (a regra "só atende liberada e sem pausa" está em `ia_pode_responder`/`GuardaLiberacao`). Um `UPDATE` manual em `situacao_agente` não mexe na pausa: uma loja liberada que "não responde" pode estar só pausada pelo dono. O downgrade da 0028 apaga a coluna e religa todas as IAs pausadas.
- **A fila do cadastro é derivada, não histórica (spec 042).** `cadastro_erp_pendentes` é reescrita a cada sincronização a partir do ERP: um item resolvido sai da fila, e um item que **some do ERP** também. O que a loja decidiu fica em `cadastro_erp_regras` (por tipo, texto, modelo e por item com a assinatura), não na fila.
- **`cadastro_erp_regras.regras` é um jsonb lido inteiro (spec 042).** Cada sincronização e cada conferência ao vivo o lê por completo; as chaves de texto são sempre normalizadas (minúsculas, sem acento, espaços colapsados, **pontuação mantida**: `disponivel.` ≠ `disponivel`). Não há consulta por campo nem migração entre versões do formato.
- **O contador diário da IA vive na linha de regras (spec 042).** `sugestoes_dia`/`sugestoes_qtd` só existem se a linha existir; `gravar_sugestao` cria a linha padrão se faltar. Apagar a linha de regras zera o contador do dia e volta a loja às regras padrão.
- **`conexao_erp.ultimo_bom_*` não recua (spec 042).** Só um status `ok` o atualiza; uma sequência de erros ou leituras rejeitadas mantém o último valor bom, e o alerta de queda compara sempre com ele.
- **A migration 0030 é só aditiva de propósito (spec 045).** `tentativas_teste`, `conta_no_limite` e as situações `em_teste`/`em_revisao` na CHECK ficam, sem uso, para o rollback do CD (o código anterior as lê e grava). Uma limpeza futura pode removê-las numa migration própria, depois que nenhum release anterior à 0030 puder voltar. O rollback não desfaz a promoção das versões pendentes (ficam `aprovado`).
- **`mensagens.perfil_versao_id` é a prova da voz e só vale de 2026-12-15 em diante (spec 045).** Mensagem anterior à 0030 fica `NULL`, igual à que saiu sem perfil; não há como separar as duas além da data da migration. O `SET NULL` apaga a prova se a versão for removida (hoje só o `CASCADE` da loja a remove).
- **`perfis_atendimento.enviado_por` e `aceite_*` são nulos nas versões antigas e `enviado_por` zera se o usuário for apagado (spec 045).** `aceite_em` e `aceite_texto` ficam. A coluna `teste` continua no banco sem uso, e `ix_perfis_atendimento_situacao` também.
- **`usuarios.papel` vive na sessão do Redis e não é lido a cada requisição (spec 046).** Mudar `papel`, `ativo` ou `vendedor_id` por SQL à mão não derruba a sessão aberta: o papel antigo vale até expirar (7 dias). Pelo painel e pelos casos de uso (`CasosAcessos`), toda mudança chama `encerrar_do_usuario`.
- **`papel` nulo num login de loja vale gerente (spec 046).** A CHECK `ck_usuarios_papel_valido` aceita nulo (o código anterior à 0031, no rollback do CD, cria login sem papel); toda leitura trata nulo de loja como gerente (`_papel_de`, `gerentes_ativos`). Quem filtrar `WHERE papel = 'gerente'` à mão perde esses logins.
- **O índice `uq_usuarios_vendedor_id` conta o login inativo (spec 046).** Um vendedor com login tirado ainda ocupa o vínculo; `dar_acesso` o solta (`liberar_vendedor`) antes de ligar outro login ao mesmo vendedor. Um vendedor desativado em Minha loja mantém o `vendedor_id` do login (que é desativado junto, se de papel `vendedor`).
- **O gerente cria um `vendedores` com `peso_percentual = 0` no primeiro "assumir" (spec 046).** Essa linha aparece na lista de vendedores da loja e some do rodízio (0% não entra); se o dono a remover de Minha loja > Vendedores, ela só é desativada e o login de gerente continua ligado a ela.
- **`leads_vistos` não tem `loja_id` (spec 047).** Diferente do resto, a loja vem do lead; consulta nova sobre a tabela precisa juntar com `leads` e filtrar `leads.loja_id`, senão lê vistos de outras lojas.
- **`vendedor_atribuido_em` é do gatilho e fica no banco mesmo se o vendedor sair (spec 047).** O gatilho só grava quando `vendedor_id` passa a um valor **não nulo** e diferente; devolver para a IA (`vendedor_id` nulo) não limpa a hora, e atribuir o mesmo vendedor de novo não a renova. Quem testa a regra precisa de Postgres (o gatilho não existe na porta em memória).
- **O visto de quem assume vem do relógio da aplicação, a atribuição do `now()` do banco (spec 047).** `assumir` grava a atribuição (gatilho) e o visto (`_agora()` do caso de uso) logo depois; uma diferença de relógio entre API e Postgres pode deixar a conversa recém-assumida como "Nova" por instantes.
- **Os campos da spec 049 são chaves novas dentro do jsonb, sem migration.** `regras.nomes_ignorados` e `vistos.importados` entram na leitura com `d.get(..., {})`, então linhas gravadas antes continuam válidas (teste `test_le_jsonb_antigo_sem_os_campos_da_spec_049`). `nomes_ignorados` fica vazio nos ignorados antigos e `vistos.importados` só se enche na próxima sincronização; até lá, corrigir um importado grava a correção sem assinatura.
- **`perfil_loja.horarios` só é canônico depois da 0033 e pode continuar texto livre (spec 053).** A migration converte o que entende e **deixa o resto como estava**; a loja convertida e a que refez a grade têm `{"seg": "09:00-18:00", ...}`, a ilegível ainda tem o texto antigo. Código que lê o mapa deve usar `GradeLoja.de_mapa` / `HorarioFuncionamento.de_mapa` (devolvem vazio/`None` para o texto livre), nunca assumir o formato. Não há CHECK no banco.
- **A grade vale para todo o passado (spec 053).** Não há histórico de `perfil_loja.horarios`: o ganho fora do horário do Desempenho aplica a grade de hoje aos 366 dias possíveis do período; mudar o expediente reescreve a leitura de períodos antigos.
- **A visita à loja vive só no JSON da ficha (spec 073).** Não há tabela nem coluna: o cron do lembrete lê `fichas.dados->'visita'` da versão mais alta de cada lead, sem índice, e compara `data` e `lembrete_em` como hora da loja sem fuso. Relatório ou tela de visitas vai pedir tabela própria.
- **A memória da pessoa guarda texto do cliente (spec 075).** `fichas.dados.fatos_cliente` é cópia literal de trechos da fala (dado pessoal) em cada versão do estado, e o evento `handoff_resumo` leva as linhas. "Resetar conversa" apaga a ficha (CASCADE), mas o evento fica com `lead_id` nulo (SET NULL), como já acontecia com as últimas falas.
