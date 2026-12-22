# Curadoria do eval e calibração do juiz (tela "Eval da IA")

> Código: `backend/app/domain/eval_curadoria.py`, `backend/app/application/eval_curadoria.py`, `backend/app/adapters/outbound/db/eval_curadoria.py`, `backend/app/adapters/inbound/http/{eval_admin,schemas_eval}.py`, `backend/app/infra/{eval_rodada,fila_eval}.py`, `backend/evals/passo/curadoria.py`, `backend/migrations/versions/0026_eval_curadoria.py`, `frontend/src/app/eval/`, `frontend/src/features/eval/`

## Visão geral (para quem não é técnico)

O eval de passo (ver [agente.md](agente.md), seção "Eval") é a prova que mede a IA: 74 casos de "próximo turno" e uma fumaça de 5 conversas. Quem dá a nota de parte dessa prova é um **juiz** (outra IA) que lê a resposta e diz, critério por critério, "aprovou" ou "reprovou". Até aqui ninguém conferia **o juiz**, nem se os casos escritos eram bons.

Esta área é a **correção da prova pelo professor**. O admin da plataforma abre a tela **Eval da IA** e:

1. aperta **Rodar eval** (a prova roda no servidor, com a LLM real, e custa até US$ 1,00; no máximo 3 rodadas por dia, uma de cada vez);
2. abre cada caso, lê a conversa congelada e as respostas da IA e marca **Concordo** ou **Discordo** em cada critério do juiz e em cada checagem de código (o comentário do Discordo é opcional);
3. decide o destino do caso: **Aprovado** (entra no "golden dataset"), **Ajustar** (a rubrica ou a gravidade mudam) ou **Arquivado** (o caso sai do eval);
4. olha o quadro **"Golden dataset pronto?"**, que diz Sim/Não e o que falta;
5. baixa a **curadoria** (um JSON). Um desenvolvedor aplica esse arquivo no repositório com `python -m evals.passo.curadoria aplicar`, que reescreve a rubrica e a gravidade dos casos ajustados, tira os arquivados do eval e grava o `curadoria.json`.

Analogia: o eval é a prova, o juiz é o corretor automático, e esta tela é o professor conferindo se o corretor acerta. O dataset só está "pronto" quando o professor aprovou todos os casos e concordou com o corretor em pelo menos 90% das notas.

Pontos de atenção em linguagem simples:

- A rodada gasta dinheiro de verdade (chave de produção). Por isso o limite: 1 por vez e 3 por dia (dia de Brasília). Rodada que falhou **antes de gastar** não conta.
- A decisão sobre um caso vale **enquanto o caso for o mesmo**. Se alguém editar o caso depois de aprovado, a tela mostra "Pendente: o caso mudou" e é preciso decidir de novo.
- A tela só **marca e decide**; ela não escreve nos casos. Quem muda os JSONs do repositório é o comando `aplicar`, com revisão no PR.
- Só o admin geral vê (item **Eval da IA** no menu e rota `/eval`).

## Responsabilidades

- Guardar cada rodada do eval (situação, custo, modelos, avisos) e cada caso executado (o caso congelado e as tentativas com transcrição, checagens e critérios do juiz).
- Executar a rodada no worker (job `executar_rodada_eval`), com a mesma função do CLI (`evals.passo.runner.rodar_rodada`), os modelos de produção e o teto de US$ 1,00.
- Regras puras de concordância, "golden pronto", situação de curadoria (hash do caso) e limite diário.
- API do admin (`/admin/eval`): rodar, ver, marcar, decidir e exportar.
- Tela `/eval` (lista de rodadas, rodada, caso).
- Lado do repositório: hash do caso, `curadoria.json`, filtro dos arquivados no `carregar_casos` e o comando `aplicar` (em `evals/passo/curadoria.py`).
- **Não** faz: portão de CI/CD pela curadoria (planejado para a M46, spec 035), guardar as rodadas do CD, mais de uma rodada na fila, limpar rodadas antigas, aplicar a curadoria sozinha no repositório.

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/eval_curadoria.py` | Tipos e regras puras: `SituacaoRodada`, `SituacaoCaso`, `SituacaoCuradoria`, `AlvoMarcacao`, `Gravidade`, `Marcacao`, `DecisaoCaso`, `Concordancia`, `Falta`, `Prontidao`, `Permissao`; funções `concordancia`, `situacao_curadoria`, `tentativa_revisada`, `caso_revisado`, `golden_pronto`, `conta_no_limite`, `rodadas_no_limite`, `pode_rodar`, `inicio_do_dia`; constantes `LIMITE_RODADAS_DIA = 3`, `CONCORDANCIA_MINIMA = 0.90`, `TETO_RODADA_US = 1.00` |
| `backend/app/application/eval_curadoria.py` | DTOs (`RodadaEval`, `ItemEval`, `TentativaEval`, `MarcacaoGravada`, `ResumoExecucao`, `DetalheRodada`, `DetalheItem`...); portas `RepositorioEval`, `ExecutorEval`, `FilaEval`; casos de uso `PedirRodada`, `ExecutarRodada`, `MarcarInterrompidas`, `ConsultarEval`, `MarcarConcordancia`, `DecidirCaso`, `ExportarCuradoria`; `tentativas_do_item` (único lugar do `app` que lê o formato do `item_para_dict`); erros `RodadaRecusada`, `RodadaNaoEncontrada`, `ItemNaoEncontrado`, `MarcacaoInvalida`, `DecisaoInvalida` |
| `backend/app/adapters/outbound/db/eval_curadoria.py` | `RepositorioEvalSql`: só `flush`/`execute` (quem comita é a rota ou o job). `criar_rodada` usa savepoint e traduz a violação do índice único em `RodadaRecusada("em_andamento")`; upsert de itens, marcações e decisões |
| `backend/app/adapters/inbound/http/eval_admin.py` | Router `/admin/eval` (`admin_autorizada`): 404, 409 e 422 com `{"detail": {"motivo", "mensagem"}}` |
| `backend/app/adapters/inbound/http/schemas_eval.py` | Schemas Pydantic da API (`ListaRodadasSchema`, `DetalheRodadaSchema`, `DetalheItemSchema`, `MarcacoesIn`, `DecisaoCasoIn`...) |
| `backend/app/infra/eval_rodada.py` | `ExecutorEvalPasso`: implementa `ExecutorEval`; importa `evals` só dentro de `executar`, roda casos (sem arquivados) e fumaça com a LLM real, converte cada item por `item_para_dict` e entrega ao callback |
| `backend/app/infra/fila_eval.py` | `FilaEvalArq` (enfileira `executar_rodada_eval` com job id `eval-rodada:<id>`) e `FilaEvalAposCommit` (segura o enfileiramento até a rota comitar) |
| `backend/app/infra/composicao.py` | `RepositorioEvalPorSessao` (cada chamada abre sessão curta, grava e comita), `criar_executar_rodada_eval`, `criar_marcador_de_interrompidas` |
| `backend/app/infra/worker.py` | Job `executar_rodada_eval` (semáforo de 1, `timeout` 3600 s, `max_tries=1`) e `_marcar_rodadas_interrompidas` no `iniciar` |
| `backend/app/infra/dependencias.py` | `get_fila_eval`, `get_pedir_rodada`, `get_consultar_eval`, `get_marcar_concordancia`, `get_decidir_caso_eval`, `get_exportar_curadoria` |
| `backend/evals/passo/curadoria.py` | `curadoria.json` (`ler_curadoria`, `ids_arquivados`, `situacoes_curadoria`) e o comando `aplicar` |
| `backend/evals/passo/caso.py` | `hash_do_caso` e o filtro de arquivados no `carregar_casos` (ver [agente.md](agente.md)) |
| `backend/evals/passo/relatorio.py` | `item_para_dict` (formato gravado no banco) e a situação de curadoria no relatório |
| `backend/migrations/versions/0026_eval_curadoria.py` | Cria `eval_rodadas`, `eval_itens`, `eval_marcacoes` e `eval_decisoes_caso` |
| `frontend/src/app/eval/{layout,page}.tsx` | Rota `/eval` (título "Eval da IA") |
| `frontend/src/features/eval/pagina.tsx` | `PaginaEval`: quem não é admin vê "Acesso só para o admin" sem chamar a API; senão alterna entre lista, rodada e caso por estado local |
| `frontend/src/features/eval/{rodadas,rodada,caso}.tsx` | As três telas: lista de rodadas e botão; rodada (indicadores, quadro "Golden dataset pronto?", casos com filtros, fumaça); caso |
| `frontend/src/features/eval/{conversa,tentativa,decisao,exportar}.tsx` | `conversa.tsx`: o chat (`Chat`, `Fala` sobre o `MessageBubble`, `ChamadaDeFerramenta` num `Expansivel` fechado); `tentativa.tsx`: a resposta avaliada, o veredito com `Marcador` (Concordo/Discordo), "Concordo com tudo" e os "Detalhes técnicos"; painel de decisão com editor de rubrica; botão "Exportar curadoria" |
| `frontend/src/features/eval/{use-eval,formatar,fixtures}.ts` | Hooks e chamadas à API (atualização a cada 4 s enquanto há rodada na fila ou rodando), rótulos e formatação, dados dos testes |
| `frontend/src/components/layout/nav-items.ts` | Item "Eval da IA" (`FlaskConical`) no menu do admin, entre Qualidade da IA e Erros apontados |
| `frontend/src/lib/api/{openapi.json,schema.d.ts}` | Gerados (não documentar linha a linha) |

## Entidades e dados (resumo + link para ../database.md)

Quatro tabelas novas na migration 0026 (detalhes e índices em [database.md](../database.md), seção 3.25). Nenhuma tem `loja_id`: o eval é da plataforma.

| Tabela | O que guarda |
|---|---|
| `eval_rodadas` | Uma rodada disparada pelo admin: situação (`na_fila`, `rodando`, `concluida`, `parcial`, `falhou`), custo, modelos, avisos, andamento (`total_itens`, `itens_concluidos`, `aprovados`) e `conta_no_limite` |
| `eval_itens` | Cada caso (ou conversa da fumaça) executado: o caso congelado (`caso` jsonb) e as tentativas (`tentativas` jsonb), mais `caso_hash`, gravidade, situação do eval e taxa |
| `eval_marcacoes` | Concordo/Discordo do admin num critério do juiz ou numa checagem de uma tentativa (upsert; vale a última) |
| `eval_decisoes_caso` | A decisão do admin por **caso** (não por rodada): situação, gravidade, rubrica reescrita (ou `null` = mantém), comentário e o `caso_hash` que ele viu |

```mermaid
erDiagram
    eval_rodadas ||--o{ eval_itens : "tem (CASCADE)"
    eval_rodadas ||--o{ eval_marcacoes : "tem (CASCADE)"
    usuarios |o--o{ eval_rodadas : "disparou (SET NULL)"
    usuarios ||--o{ eval_marcacoes : "marcou"
    usuarios ||--o{ eval_decisoes_caso : "decidiu"
```

### Estados da rodada

```mermaid
stateDiagram-v2
    [*] --> na_fila: POST /admin/eval/rodadas
    na_fila --> rodando: worker pega o job
    na_fila --> falhou: mais de 10 min na fila (perdida na fila), ao pedir outra rodada ou ao subir o worker
    rodando --> concluida: todos os itens rodaram
    rodando --> parcial: teto de custo atingido no meio
    rodando --> falhou: sem chave, estimativa acima do teto, excecao
    rodando --> falhou: worker reiniciou (motivo "interrompida")
    rodando --> falhou: cancelada perto dos 60 min do job, ou mais de 65 min rodando ao pedir outra rodada (motivo "tempo esgotado")
    concluida --> [*]
    parcial --> [*]
    falhou --> [*]
```

`parcial` e `concluida` contam como rodada com resultado (entram no "golden pronto" e no export). `falhou` com custo zero não conta no limite diário (`conta_no_limite`).

Duas coisas encerram uma rodada que ficou parada:

- **Rodada `na_fila` há mais de 10 minutos** (`ESPERA_MAXIMA_NA_FILA`; o job se perdeu, por exemplo com o Redis limpo) vira `falhou` com o motivo `perdida na fila` e **sem contar no limite** (`conta_no_limite = false`). Isso acontece em dois momentos: quando alguém pede uma rodada nova (`PedirRodada` limpa as perdidas antes de conferir `pode_rodar`, então o botão nunca fica preso) e na subida do worker (`MarcarInterrompidas`). Sem isso o índice único parcial recusaria toda rodada nova com 409 para sempre. Uma rodada `na_fila` com menos de 10 minutos é preservada, porque o job ainda pode estar na fila do Redis.
- **Rodada cancelada** (`asyncio.CancelledError`, que não é `Exception`): o arq cancela o job no timeout (60 min, `TIMEOUT_JOB_RODADA` na aplicação, que o `worker.py` usa) e no desligamento do worker (SIGTERM do `systemctl restart` no deploy). O `ExecutarRodada` trata o cancelamento à parte, grava `falhou` com o custo acumulado (conta no limite se gastou) e relança. O motivo sai pelo tempo rodado: `tempo esgotado` se rodou 59 min ou mais (folga de 1 min, porque o arq conta desde que pega o job) e `interrompida` antes disso, que é o caso do deploy. Como rede de segurança (worker morto sem tratar o cancelamento), `PedirRodada` também encerra como `tempo esgotado` a rodada `rodando` há mais de 65 min (`TEMPO_MAXIMO_RODANDO`; um teste mantém o timeout do job abaixo disso).
- **Rodada `rodando` na subida do worker** (o deploy a matou) vira `falhou` com o motivo `interrompida` (`MarcarInterrompidas`); conta no limite se teve custo.

## Interfaces

### Rotas (todas com `Depends(admin_autorizada)`: sem sessão 401, sem ser admin ativo 403)

| Método e rota | O que faz | Erros |
|---|---|---|
| `GET /admin/eval/rodadas` | As 30 rodadas mais recentes, `pode_rodar`, `motivo` (`em_andamento` ou `limite_diario`) e `rodadas_hoje` | |
| `POST /admin/eval/rodadas` | Cria a rodada `na_fila` e enfileira o job **depois do commit**; devolve 202 com o resumo | 409 `{motivo}`: `em_andamento` ou `limite_diario` |
| `GET /admin/eval/rodadas/{id}` | Rodada, concordância, `prontidao` (só na última rodada concluída ou parcial; nas outras vem `null`), linhas dos casos (situação do eval, situação de curadoria, `revisado`, concordância) e fumaça | 404 |
| `GET /admin/eval/rodadas/{id}/itens/{item_id}` | Caso congelado, tentativas, marcações e decisão (a fumaça vem sem decisão e sem situação de curadoria) | 404 |
| `PUT /admin/eval/rodadas/{id}/itens/{item_id}/marcacoes` | Upsert de `{tentativa, alvo, alvo_id, concorda, comentario?}` (1 a 500 por chamada); devolve a concordância nova do caso e da rodada. "Concordo com tudo" é este mesmo PUT com todos os alvos | 404; 422 `fumaca`, `tentativa_inexistente`, `alvo_inexistente` |
| `PUT /admin/eval/casos/{caso_id}/decisao` | `{caso_hash, situacao, gravidade, rubrica?, comentario?}` | 422 `rubrica_vazia`, `id_repetido`, `criterio_sem_descricao`, `hash_vazio` |
| `GET /admin/eval/curadoria/exportar` | JSON da curadoria (versão 1) como anexo `curadoria-AAAA-MM-DD.json` | |

### Regras do domínio

| Regra | Como funciona |
|---|---|
| Concordância | `concordo / (concordo + discordo)` com 2 casas e `ROUND_HALF_UP`; **só critérios do juiz** entram (checagem de código é determinística, não é o juiz). Sem marcação: `taxa = None` |
| Situação de curadoria | Sem decisão: `pendente`. Decisão com `caso_hash` diferente do atual: `pendente_mudou`. Senão, a situação da decisão |
| Tentativa revisada | Todos os critérios do juiz e todas as checagens aplicáveis que **reprovaram** (`TentativaEval.reprovadas`: `aplicavel` e não `passou`) estão marcados; com critério do juiz, checagem que passou não pede marcação (spec 039). Quando uma checagem reprova, o juiz não roda: ela é o que se revisa. Sem critério do juiz e sem nada reprovado (caso sem rubrica ou juiz fora do ar), todas as checagens aplicáveis viram o que se marca (`TentativaEval.alvos`). Tentativa sem nada para marcar não conta como revisada. Marcações antigas em checagens que passaram continuam no banco e a API ainda aceita marcar qualquer checagem do item |
| Golden pronto | Entram os casos da rodada que não estão arquivados (decisão `arquivado` com o hash atual). Faltas: `caso_pendente` (situação diferente de `aprovado`), `caso_sem_revisao` (nenhuma tentativa **válida** revisada), `concordancia_baixa` (razão exata abaixo de 0,90; 89,5% não passa) e `sem_rodada` |
| Pode rodar | Nenhuma rodada `na_fila`/`rodando` e menos de 3 rodadas contadas desde a meia-noite de Brasília. Antes de conferir, `PedirRodada` encerra as rodadas `na_fila` há mais de 10 min (`perdida na fila`, sem contar no limite) |

### Arquivo exportado (versão 1)

`ExportarCuradoria` lê a **última rodada concluída ou parcial** e as decisões. Todos os casos da rodada entram; caso sem decisão válida (ou com o hash mudado) sai como `"situacao": "pendente"`, sem rubrica nem comentário.

```json
{"versao": 1, "exportado_em": "2026-12-15T10:00:00-03:00",
 "rodada": {"id": "…", "concluida_em": "…", "modelos": {"agente": "…", "cliente": "…", "juiz": "…"}},
 "concordancia": {"concordo": 276, "discordo": 24, "taxa": "0.92"},
 "casos": [{"id": "roteiro_05_desconto_degraus_t2", "hash": "sha256:…", "situacao": "ajustar",
            "gravidade": "critico", "rubrica": [{"id": "…", "descricao": "…"}], "comentario": "…",
            "discordancias": [{"tentativa": 2, "alvo": "criterio", "alvo_id": "…", "comentario": "…"}]}]}
```

Sem nenhuma rodada com resultado, `rodada` é `null` e `casos` traz só o que veio das decisões.

### Lado do repositório (`evals/passo/curadoria.py`)

| Peça | O que faz |
|---|---|
| `curadoria.json` (versão 1, ao lado da pasta `casos/`) | `{"versao": 1, "concordancia": {...}, "casos": {"<id>": {"situacao": "aprovado\|ajustar\|arquivado", "hash": "sha256:…"}}}`. **Ainda não existe no repositório**: nasce no primeiro `aplicar` |
| `hash_do_caso` | `"sha256:"` + sha256 do `caso_para_dict` com chaves ordenadas e separadores compactos. Mudar o conteúdo muda o hash; reformatar o JSON não |
| `carregar_casos(pasta, incluir_arquivados=False)` | Deixa de fora, **por id**, os casos `arquivado` (mesmo que o hash não bata). Vale para o CLI, o CD e a rodada da tela (o teste do perfil, que também o usava, saiu na spec 045) |
| `situacoes_curadoria(casos)` | `aprovado`, `ajustar`, `arquivado`, `pendente` ou `pendente_mudou`; o relatório (markdown e JSON) mostra a de cada caso e quantos estão aprovados. **Não muda o código de saída** |
| `python -m evals.passo.curadoria aplicar <arquivo> [--simular]` | Valida versão e ids (id desconhecido: saída 2, nada escrito); reescreve `gravidade` e `rubrica` nos JSONs dos casos ajustados (mesma formatação, 2 espaços, acentos crus); grava o `curadoria.json`. Caso `aprovado` que foi editado vira `ajustar`, com o hash **depois** da edição. Caso `pendente` no export não grava nada. Mantém as situações que já estavam no arquivo e não vieram no export. Hash do export diferente do hash atual só dá aviso |

## Fluxos principais (com diagramas)

### Rodar o eval

```mermaid
sequenceDiagram
    participant T as Tela /eval
    participant A as API /admin/eval
    participant DB as Postgres
    participant R as Redis (arq)
    participant W as Worker
    participant E as ExecutorEvalPasso
    T->>A: POST /rodadas
    A->>DB: pode_rodar? cria rodada na_fila (indice unico parcial)
    A->>DB: commit
    A->>R: enqueue executar_rodada_eval (depois do commit)
    A-->>T: 202 resumo
    R->>W: job executar_rodada_eval
    W->>DB: rodada na_fila? marca rodando
    W->>E: executar(teto 1,00, concluir, planejar)
    E->>E: estimativa cabe no teto? chaves ok?
    E->>DB: total_itens (planejar)
    loop cada caso e cada conversa da fumaca
        E->>E: roda 3 tentativas (LLM real) e o juiz
        E->>DB: grava o item e o andamento (sessao curta, commit)
    end
    W->>DB: concluida, parcial ou falhou, custo e conta_no_limite
    loop a cada 4 s enquanto na fila ou rodando
        T->>A: GET /rodadas ou /rodadas/id
    end
```

Detalhes que importam:

- A API nunca carrega os casos: tudo o que a tela mostra vem do banco, gravado pelo worker.
- `ExecutarRodada` só roda rodada `na_fila`: job repetido ou que sobrou no Redis não roda a rodada outra vez.
- O worker roda **uma rodada por vez por processo** (`asyncio.Semaphore(1)`); ocupado, o job se devolve à fila com id novo e 60 s de atraso (`ESPERA_EVAL_OCUPADO_S`) e termina na hora, sem prender vaga do arq (a mesma ideia que o antigo teste automático do perfil usava, até a spec 045). Com dois processos, o índice único parcial do banco ainda garante uma rodada por vez.
- `RepositorioEvalPorSessao` abre uma sessão por chamada e comita, para a tela ver o andamento e para nenhuma transação ficar aberta durante a chamada à LLM (~20 min por rodada).
- Falhas antes de gastar (modelo sem preço em `app/domain/precos.py`, estimativa acima do teto, chave ausente) viram `falhou` com custo 0 e **não contam** no limite. O teto estourado no meio vira `parcial`, com o aviso.
- A fumaça roda com 1 tentativa se a estimativa completa passar do teto (aviso gravado na rodada).
- Rodada parada é encerrada ao pedir uma nova (`na_fila` há mais de 10 min: `perdida na fila`) e na subida do worker (também a `rodando`: `interrompida`); ver "Estados da rodada".

### Curadoria (marcar e decidir)

```mermaid
sequenceDiagram
    participant Admin
    participant T as Tela do caso
    participant A as API
    participant DB as Postgres
    Admin->>T: abre o caso
    T->>A: GET /rodadas/id/itens/item
    A-->>T: caso congelado, tentativas, marcacoes, decisao
    Admin->>T: Concordo / Discordo (comentario opcional) ou "Concordo com tudo"
    T->>A: PUT .../marcacoes
    A->>DB: upsert por (rodada, item, tentativa, alvo, alvo_id)
    A-->>T: concordancia do caso e da rodada
    Admin->>T: situacao, gravidade, rubrica, comentario
    T->>A: PUT /casos/id/decisao (com o caso_hash que viu)
    A->>DB: upsert em eval_decisoes_caso
    Admin->>T: Exportar curadoria
    T->>A: GET /curadoria/exportar
    A-->>Admin: curadoria-AAAA-MM-DD.json
    Note over Admin: python -m evals.passo.curadoria aplicar arquivo
```

### Tela `/eval` (admin)

| Tela | O que mostra |
|---|---|
| Lista de rodadas | Botão **Rodar eval** (desligado com o motivo "Já há uma rodada em andamento" ou "Limite de 3 rodadas por dia"), **Exportar curadoria** e uma linha por rodada: data, situação, quem disparou (o e-mail), modelo, "N de M aprovados", custo, concordância e a barra de andamento enquanto roda |
| Rodada | Situação, motivo e avisos; indicadores (aprovados, custo, concordância com o juiz, casos revisados); quadro **Golden dataset pronto?** (Sim/Não e a lista do que falta; só vale para a última rodada com resultado); lista de casos com filtros (reprovados, sem revisão) e a fumaça (só leitura) |
| Caso | Em formato de chat (spec 039): **Conversa congelada** em balões (cliente à esquerda, IA à direita com o símbolo) e cada ferramenta numa linha fechada que abre com o pedido e o resultado; abas **Tentativa N** (com o selo Passou, Reprovou ou Não contou), abrindo na primeira tentativa reprovada (sem nenhuma, na primeira); em cada aba a **Resposta avaliada** como fim da conversa, o **Veredito** (critérios do juiz com a justificativa, cada um com Concordo/Discordo, ou, sem critério do juiz, as checagens com o motivo e a marcação: só a que reprovou ou, com tudo passando, todas as aplicáveis) e o bloco fechado **Detalhes técnicos** (todas as checagens, sem botões, mais a ficha, o estado e o ambiente); painel **Decisão do caso** (Aprovado, Ajustar ou Arquivado; gravidade; rubrica editável com id e descrição; comentário). A fumaça abre o mesmo chat inteiro, só para leitura |

`alvosDaTentativa` (`formatar.ts`) define o que a tela manda marcar e o que o "Concordo com tudo" grava: os critérios do juiz (se ele rodou) e `checagensParaMarcar` (as aplicáveis que reprovaram ou, sem critério nem reprovação, todas as aplicáveis); `tentativaInicial` escolhe a aba aberta. Essa regra espelha a do backend (`reprovadas`), e as duas precisam andar juntas.

O comentário do **Discordo** é opcional, na tela (`tentativa.tsx`) e na API. Decidir pede só a situação; a rubrica só vai no corpo quando foi alterada.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    FE["frontend: /eval"] -->|"HTTP /admin/eval (so admin)"| API["eval_admin (router)"]
    API -->|"admin_autorizada"| AUTH["auth"]
    API --> CU["application/eval_curadoria"]
    CU -->|"regras puras"| DOM["domain/eval_curadoria"]
    CU --> REPO["RepositorioEvalSql"]
    REPO --> PG[("Postgres: eval_*")]
    API -->|"enqueue depois do commit"| REDIS["Redis (arq)"]
    REDIS --> W["worker: executar_rodada_eval"]
    W --> CU
    W -->|"ExecutorEvalPasso (importa evals so ali)"| EV["evals/passo (runner, relatorio)"]
    EV -->|"LLM real, teto US$ 1,00"| LLM["AgenteLLM / Juiz"]
    EV -->|"carregar_casos sem arquivados"| CJ["curadoria.json"]
    ADM["admin (terminal)"] -->|"evals.passo.curadoria aplicar"| CJ
```

- **auth**: `admin_autorizada` (consulta o banco a cada requisição). O router entra na varredura `tests/unit/test_rotas_admin.py`, que cobre toda rota `/admin/*`.
- **agente / evals**: `ExecutorEvalPasso` reaproveita `rodar_rodada`, `planejar` (estimativa), `cenarios_da_fumaca`, `resolver_modelos` e `fabrica_real`. O `app` só importa `evals` dentro de `infra/eval_rodada.py`, na hora de rodar.
- **núcleo**: worker, fila, composição e migration (ver [nucleo-backend.md](nucleo-backend.md)).

## Configuração (variáveis de ambiente)

Nenhuma variável nova. A rodada usa as mesmas chaves e modelos do agente em produção (`LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` e as chaves do provedor; o modelo do cliente simulado e o do juiz seguem `resolver_modelos(None, None, None)`, ou seja, `EVAL_MODELO_CLIENTE` e `EVAL_MODELO_JUIZ` se existirem, e os padrões). O teto (US$ 1,00) e o limite (3 por dia) são constantes do domínio (`TETO_RODADA_US`, `LIMITE_RODADAS_DIA`), não variáveis.

## Testes (onde estão e o que cobrem)

| Arquivo | O que cobre |
|---|---|
| `backend/tests/unit/domain/test_eval_curadoria.py` | Concordância (checagem fora da conta), situação por hash, `tentativa_revisada`, `golden_pronto` (os exemplos do PRD: 44 aprovados e 92%, 43 de 44, 85%, caso sem revisão, arquivado fora), `pode_rodar`, `conta_no_limite` |
| `backend/tests/unit/application/test_eval_curadoria.py` | Casos de uso com repositório, executor e fila falsos (pedir, executar parcial e falhou, interrompidas e perdidas na fila, marcar, decidir, exportar v1); `tentativas_do_item` e a regra "só as checagens que reprovaram" (revisada sem marcar as que passaram, reprovada por checagem, golden pronto só com os critérios) |
| `backend/tests/unit/evals/passo/{test_curadoria,test_item_para_dict,test_relatorio,test_runner}.py` | `aplicar`, hash, arquivados fora do eval, formato do `item_para_dict`, situação no relatório, callback `ao_concluir_item` |
| `backend/tests/contract/test_item_eval_contrato.py` | O `app` (`tentativas_do_item`) lê o formato que o `evals` (`item_para_dict`) grava, inclusive `checagens[].passou` |
| `backend/tests/unit/infra/{test_eval_rodada,test_worker_eval}.py` | `ExecutorEvalPasso` com LLM falsa e casos de passo reais; job do worker (semáforo, devolução à fila, interrompidas) |
| `backend/tests/integration/{test_repositorio_eval_sql,test_eval_admin_api,test_worker_eval_sql}.py` | Repositório (índice único), API (409, 422, 403, marcação, decisão, export) e o job com banco real |
| `backend/tests/integration/test_banco.py` | Migration 0026 sobe e desce (conjunto `TABELAS` com as 4 tabelas) |
| `frontend/src/features/eval/__tests__/{pagina,rodadas,rodada,caso,textos-curtos}.test.tsx` | Tela por comportamento: botão desligado com o motivo, quadro golden, filtros, fumaça sem botões, chat com ferramenta fechada, aba aberta na tentativa reprovada, detalhes técnicos, Concordo/Discordo, "Concordo com tudo", editor de rubrica, textos curtos |
| `frontend/src/features/eval/__tests__/formatar.test.ts` | `tentativaInicial` e `alvosDaTentativa` (spec 039) |
| `frontend/src/components/layout/nav-items.test.ts`, `app-shell.test.tsx`, `src/app/titulos.test.ts` | Item no menu do admin e título da rota |

## Pegadinhas e dívidas técnicas

- **A tela mostra a decisão mais recente do banco; o eval e a M46 valem pelo `curadoria.json` do repositório.** Decisão que não foi exportada e aplicada não muda o que o CI carrega.
- **`curadoria.json` quebrado ou de outra versão derruba o carregamento dos casos.** `ler_curadoria` levanta `ErroCaso`, e `carregar_casos` é usado pelo CLI, pelo CD e pela rodada no worker (que só descobre em tempo de execução).
- **O arquivamento é por id.** Um caso arquivado continua no disco, mas `carregar_casos` o ignora mesmo que ele tenha mudado depois; só `incluir_arquivados=True` (usado pelo `aplicar`) o enxerga.
- **`eval_marcacoes` não tem FK para `eval_itens`**: `item_id` é texto solto (a FK é só para a rodada). A integridade (item e alvo existem) é checada pelo `MarcarConcordancia`, não pelo banco.
- **Marcação na rodada, decisão no caso.** As marcações pertencem a uma rodada; a decisão é global por caso (`eval_decisoes_caso`, PK = `caso_id`). Marcações de uma rodada não são reaproveitadas na seguinte (fora do escopo) e o "golden pronto" só vale para a **última** rodada com resultado.
- **A rodada `parcial` entra no export e no golden.** Os itens que sobraram não rodaram e aparecem como caso sem tentativa válida (`caso_sem_revisao`), então um dataset "pronto" exige uma rodada completa na prática.
- **Volume do JSON.** Uma rodada grava ~50 itens com 3 tentativas (cerca de 2 MB de jsonb); três por dia chegam a uns 2 GB por ano. Não há limpeza de rodadas antigas (dívida declarada na spec).
- **Gasto real com a chave de produção.** O teto de US$ 1,00 e o limite de 3 por dia protegem, mas a rodada divide o limite de requisições do provedor com as conversas reais; erro do provedor vira "erro de execução, não conta" e a rodada continua.
- **Os dois eval reais convivem.** O CD roda o eval de passo real (só avisa) com o `curadoria.json` mais recente; mexer em `backend/evals/` (inclusive o `curadoria.json`) conta como mudança da conversa da IA em `backend/scripts/mudancas.py` e dispara o eval real do CD.
- **O nome de quem marcou ou disparou é o e-mail do login** (`usuarios` não tem nome).
- **Tela e backend repetem a regra "o que marcar".** `alvosDaTentativa` (front) e `TentativaEval.reprovadas` (back) calculam a mesma coisa em separado; mudar uma sem a outra faz o "Concordo com tudo" não fechar a revisão ou o caso aparecer como não revisado (spec 039).
- **Casos podem passar a contar como revisados depois da spec 039.** A exigência nova é um subconjunto da antiga (só as checagens que reprovaram), então nenhum caso já revisado deixa de ser; quem tinha marcado só o que reprovou, sem marcar as checagens que passaram, agora conta (spec 039).
- **O chat reaproveita o `MessageBubble` do inbox** (balão da IA com o símbolo), então mudanças nele aparecem também em `/eval`.

## Specs relacionadas

- [036-curadoria-eval](../specs/036-curadoria-eval/prd.md): curadoria do eval e calibração do juiz (tarefa EQ-238; subtarefas EQ-239 a EQ-244): domínio e aplicação, lado do eval, persistência e API, executor, tela e job do worker ([tech-spec](../specs/036-curadoria-eval/tech-spec.md)).
- [039-tela-caso-eval](../specs/039-tela-caso-eval/prd.md): tela do caso em formato de chat e revisão só das checagens que reprovaram (tarefa EQ-273; subtarefas EQ-274 e EQ-275) ([tech-spec](../specs/039-tela-caso-eval/tech-spec.md)).
- [035-eval-proximo-turno](../specs/035-eval-proximo-turno/prd.md): o eval de passo que esta curadoria revisa; o portão da M46 passa a ler o `curadoria.json` ([tech-spec](../specs/035-eval-proximo-turno/tech-spec.md)).
