# Erros apontados pela loja e regras da equipe

> Código: `backend/app/domain/apontamentos.py`, `backend/app/application/{apontamentos,regras_equipe}.py`, `backend/app/application/agente/regras_equipe.py`, `backend/app/adapters/outbound/db/{apontamentos,regras_equipe,leitor_regras_equipe,mensagens_apontaveis}.py`, `backend/app/adapters/inbound/http/{apontamentos,apontamentos_admin,schemas_apontamentos}.py`, `backend/migrations/versions/0024_apontamentos_regras_equipe.py`, `frontend/src/app/{erros-apontados,apontamentos}/`, `frontend/src/features/{apontamentos,apontamentos-admin}/`, `frontend/src/features/configuracoes/regras-equipe.tsx`

## Visão geral (para quem não é técnico)

A IA da loja vai errar de vez em quando: dizer que tem um aparelho que não tem, soar seca demais, esquecer um combinado. Antes, a loja só tinha o WhatsApp da equipe para reclamar, e a reclamação se perdia. Agora ela **aponta o erro na própria mensagem**: clica em **"Apontar erro"** embaixo da fala da IA (em Conversas ou no Simulador), escreve **a resposta certa** (obrigatória) e, se quiser, **por que** a resposta estava errada.

Analogia: é a **caixa de correções** da escola. O aluno (a loja) marca a frase errada do caderno e escreve a certa; o professor (a equipe EquAItor) lê a pilha, responde com um bilhete e, quando a correção vale para sempre, **escreve uma regra** na cartilha daquela loja. A IA **não aprende sozinha**: ela só passa a seguir o que a equipe escreveu como regra, a partir da próxima mensagem.

O caminho de um erro:

1. A loja aponta. O apontamento nasce **pendente** e a mensagem ganha o selo "Apontado · em análise".
2. Enquanto está pendente, a loja pode **editar** ou **retirar**.
3. A equipe (admin geral) vê a fila em **Erros apontados** (menu do admin, com o número de pendentes) e decide: **Vira regra**, **Não é erro** ou **Já resolvido**, com uma **nota** que a loja lê. Depois de decidido, **trava** (a loja não edita nem retira).
4. Se virou regra, a equipe já escreve o texto (até 300 caracteres). A regra entra na lista da loja, que aparece **só para leitura** em Ajustes (bloco **Regras da equipe**, que mostra quantas regras há), e a IA daquela loja a segue na próxima mensagem. Nenhuma outra loja a recebe.

Em qualquer ponto do caminho, quem lê o erro (a loja ou a equipe) pode clicar em **Ver conversa** e cair na conversa, já na mensagem apontada e destacada, para entender o contexto (spec 081; passo a passo em [../painel.md](../painel.md)).

Quem pode o quê:

| Quem | Pode |
|---|---|
| Gerente da loja | Apontar, editar e retirar (só pendente), ver os apontamentos com a decisão e a nota, ver as regras da equipe |
| Vendedor da loja (spec 046) | **Apontar** e **ler** os apontamentos, mas só das conversas que ele vê (as dele, as da IA e as aguardando sem vendedor). **Não edita nem retira** e não lê as regras da equipe (são rotas do gerente) |
| Admin geral (equipe EquAItor) | Ver a fila (texto **anonimizado**), decidir, criar/editar/apagar as regras de qualquer loja. **Não aponta**: ao tentar, recebe 403 (a equipe cria a regra direto) |
| A IA | Segue as regras da equipe da loja que está atendendo |

Pontos de atenção em linguagem simples:

- A regra é **só conversa**. O texto do prompt avisa que ela não muda preço, desconto, estoque nem disponibilidade: isso continua saindo das ferramentas e do código.
- **Não passa por teste pago** (decisão do dono, SCRUM-142): a regra vale na hora, sem rodar o eval de passo. Uma regra mal escrita pode piorar a conversa daquela loja até alguém apagá-la.
- O texto original da IA fica **copiado** no apontamento: ele sobrevive mesmo que a conversa ou a mensagem sejam apagadas.

## Responsabilidades

- Guardar o apontamento (loja, conversa, mensagem, autor, origem, texto original, correção, motivo) e a decisão da equipe (situação, nota, quem, quando).
- Validar tamanhos e a transição de situação (só decide, edita e retira quem está **pendente**) por código puro (`domain/apontamentos.py`).
- Dar à loja a API de apontar, editar, retirar, listar e ler as regras; dar ao admin a fila anonimizada, o contador de pendentes, a decisão e o CRUD das regras.
- Entregar as regras ao prompt do agente a cada turno (e ao redator do follow-up e da retomada do retorno da IA).
- Painel da loja (botão, selo, lista, regras só leitura) e painel do admin (fila, decisão, editor de regras, contador no menu), com o **Ver conversa** nos dois.
- Devolver em cada apontamento o `lead_id` da conversa, para o painel abri-la.
- **Não faz:** aprendizado automático, busca de correções parecidas, e-mail de aviso, regra global para todas as lojas, teste pago por regra.

## Arquivos (arquivo → papel)

### Backend

| Arquivo | Papel |
|---|---|
| `backend/app/domain/apontamentos.py` | `SituacaoApontamento` (`pendente`, `virou_regra`, `nao_e_erro`, `resolvido`), `OrigemApontamento` (`conversa`, `simulador`), limites (`TAMANHO_MAX_CORRECAO` 2000, `TAMANHO_MAX_MOTIVO` 1000, `TAMANHO_MAX_NOTA` 1000, `LIMITE_REGRAS` 30, `TAMANHO_MAX_REGRA` 300), `validar_apontamento`, `validar_regra`, `conferir_limite_regras`, `pode_editar`, `conferir_pendente`, `decidir`; exceções `ApontamentoInvalido(campo, mensagem)`, `ApontamentoTravado`, `LimiteDeRegras` |
| `backend/app/application/apontamentos.py` | Tipos (`Apontamento`, `NovoApontamento`, `ApontamentoDaFila`, `PaginaApontamentos`, `PaginaFila`, `MensagemApontavel`, `Decisao`), portas `LeitorMensagens` e `RepositorioApontamentos`, `Apontamento.lead_id` (lead da conversa; `None` = apagada), `origem_da_conversa`, casos `CasosApontamentosLoja` (apontar, editar, retirar, listar) e `CasosApontamentosAdmin` (fila anonimizada, contar pendentes, decidir) |
| `backend/app/application/regras_equipe.py` | `RegraEquipe`, porta `RepositorioRegrasEquipe`, `criar_regra_conferida` (valida, trava a loja, confere o limite e grava), `CasosRegrasEquipe` (listar para a loja, listar, criar, editar, apagar), `RegraNaoEncontrada` |
| `backend/app/application/agente/regras_equipe.py` | Porta `LeitorRegrasEquipe` (só `textos(loja_id)`) e `ler_regras` (sem leitor ou com falha de leitura, devolve `()` e loga) |
| `backend/app/application/agente/prompt.py` | `montar_sistema(..., regras_equipe=())` e `_bloco_regras_equipe` (o bloco "# Regras da equipe para esta loja") |
| `backend/app/application/agente/processar_conversa.py` | Lê as regras a cada turno (`ler_regras(c._regras, loja_id)`) e as passa ao `montar_sistema` |
| `backend/app/application/followup.py` | `RedatorFollowupLLM` também lê as regras (follow-up, recontato e retomada do retorno da IA) |
| `backend/app/adapters/outbound/db/models.py` | `ApontamentoRow` e `RegraEquipeRow` |
| `backend/app/adapters/outbound/db/apontamentos.py` | `RepositorioApontamentosSql`: criar, obter, `atualizar_se_pendente`, `apagar_se_pendente`, `decidir_se_pendente` (UPDATE/DELETE condicionais no banco), `listar_da_loja`, `listar_fila`, `contar_pendentes`. Toda leitura passa por `_com_lead()` (`OUTER JOIN` em `conversas`) para trazer o `lead_id`; `criar` relê a linha por ela |
| `backend/app/adapters/outbound/db/regras_equipe.py` | `RepositorioRegrasEquipeSql`: `travar_loja` (`SELECT ... FOR UPDATE` em `lojas`), listar, contar, criar, editar, apagar |
| `backend/app/adapters/outbound/db/leitor_regras_equipe.py` | `LeitorRegrasEquipePorFabrica`: abre uma sessão curta por chamada (falha de leitura não suja a transação do turno) |
| `backend/app/adapters/outbound/db/mensagens_apontaveis.py` | `LeitorMensagensApontaveisSql`: a mensagem (da loja), o canal da conversa e o telefone do lead; `lead_da_conversa` e `lead_da_mensagem` (o lead dono, para o recorte do vendedor) |
| `backend/app/adapters/inbound/http/apontamentos.py` | Router de loja `/lojas/{loja_id}`, **sem** guarda no `APIRouter` (spec 046): cada rota declara a sua. `POST` e `GET /apontamentos` usam `loja_autorizada_equipe` (o vendedor também); editar, retirar e `GET /regras-equipe` usam `loja_autorizada` (só gerente) |
| `backend/app/adapters/inbound/http/apontamentos_admin.py` | Router `/admin` (`admin_autorizada`) |
| `backend/app/adapters/inbound/http/schemas_apontamentos.py` | Schemas Pydantic e conversões (`apontamento_para_schema`, `fila_para_schema`, `decisao_para_schema`, `regra_para_schema`) |
| `backend/app/adapters/inbound/http/erros.py` | Handlers dos erros novos (tabela em "Erros da API") |
| `backend/app/infra/dependencias.py` | `get_casos_apontamentos_loja`, `get_casos_apontamentos_admin`, `get_casos_regras_equipe` |
| `backend/app/infra/composicao.py`, `backend/app/infra/ganchos/retorno_ia.py` | Montam o `LeitorRegrasEquipePorFabrica` e o passam ao processador do turno (`criar_processador`), ao follow-up (`criar_followups`) e à retomada do retorno da IA |
| `backend/app/main.py` | Registra `apontamentos_admin_router` e `apontamentos_router` (depois do `qualidade_router`) |
| `backend/migrations/versions/0024_apontamentos_regras_equipe.py` | Cria `apontamentos` e `regras_equipe` |

### Frontend

| Arquivo | Papel |
|---|---|
| `frontend/src/features/apontamentos/apontamentos-da-mensagem.tsx` | O que aparece embaixo de uma mensagem da IA: botão "Apontar erro", e para cada apontamento o selo, a resposta certa, a nota da equipe e Editar/Retirar |
| `frontend/src/features/apontamentos/formulario-apontamento.tsx`, `acoes-apontamento.tsx`, `selo-apontamento.tsx` | Janela do formulário (resposta certa e motivo, com contador), Editar/Retirar e o selo da situação |
| `frontend/src/features/apontamentos/use-apontamentos.ts`, `api.ts`, `tipos.ts` | Hook que carrega os apontamentos da conversa e expõe `apontar`/`editar`/`retirar`; chamadas à API; tipos, rótulos e tons das situações |
| `frontend/src/features/apontamentos/casar-mensagens.ts` | `casarMensagensDaIa`: liga as respostas que o chat do simulador mostra (ids locais) às mensagens gravadas (ids reais) |
| `frontend/src/features/apontamentos/erros-apontados.tsx` | Tela da loja `/erros-apontados`: lista paginada com filtro de situação e, em cada item, **Ver conversa** ou "Conversa apagada" |
| `frontend/src/features/inbox/conversa.tsx`, `inbox.tsx` | Ligam o "Apontar erro" nas mensagens da IA em Conversas (props `lojaId` e `cliente`) |
| `frontend/src/features/simulador/chat-web.tsx`, `frontend/src/app/simulador/page.tsx` | Ligam o "Apontar erro" nas respostas do simulador (prop `mensagensDaConversa`, que vem da depuração) |
| `frontend/src/features/configuracoes/regras-equipe.tsx` | Painel "Regras da equipe" em Ajustes (só leitura, `RegrasPainel`), aberto pelo bloco da grade (grupo Sua IA); `RegrasEquipe` (o cartão antigo) não é mais usado na página (spec 041) |
| `frontend/src/features/apontamentos-admin/apontamentos.tsx` | Tela do admin `/apontamentos`: filtros (loja, situação; abre em "Pendentes"), tabela, paginação |
| `frontend/src/features/apontamentos-admin/detalhe-apontamento.tsx` | Gaveta com o caso, o **Ver conversa** (entra na loja do erro e navega) e o formulário de decisão (nota, regra opcional, três botões) |
| `frontend/src/lib/endereco-conversas.ts` | Monta `/conversas?lead=&mensagem=`, o destino do **Ver conversa** ([frontend.md](frontend.md#período-e-endereço-de-conversas-spec-081)) |
| `frontend/src/features/apontamentos-admin/editor-regras.tsx` | Gaveta com as regras da loja escolhida (criar, editar, apagar, contador "n de 30") |
| `frontend/src/features/apontamentos-admin/use-apontamentos-admin.ts`, `use-pendentes.ts`, `pagina.tsx`, `formatar.ts` | Hooks e chamadas do admin; `usePendentes` (contador do menu); a página que bloqueia quem não é admin; rótulos e limites |
| `frontend/src/app/erros-apontados/`, `frontend/src/app/apontamentos/` | Rotas (`layout.tsx` com o título "Erros apontados" e `page.tsx`) |
| `frontend/src/components/layout/nav-items.ts`, `app-shell.tsx` | Itens de menu (loja e admin) e o contador de pendentes no item do admin |

## Entidades e dados (resumo; detalhes em [../database.md](../database.md), seção 3.23)

- **`apontamentos`**: uma linha por erro apontado. Guarda a **cópia** do texto da IA (`texto_original`), a `correcao`, o `motivo`, a `situacao` e a decisão (`nota_equipe`, `decidido_por`, `decidido_em`). Conversa, mensagem e usuários são `SET NULL`; só apagar a loja apaga o apontamento.
- **`regras_equipe`**: uma linha por regra (`texto` de 1 a 300 caracteres), por loja, ligada (opcionalmente) ao apontamento que a originou. O limite de 30 por loja é do domínio, não do banco.

```mermaid
stateDiagram-v2
    [*] --> pendente: a loja aponta
    pendente --> pendente: a loja edita
    pendente --> [*]: a loja retira (apaga a linha)
    pendente --> virou_regra: equipe decide
    pendente --> nao_e_erro: equipe decide
    pendente --> resolvido: equipe decide
    virou_regra --> [*]
    nao_e_erro --> [*]
    resolvido --> [*]
```

O `lead_id` que as respostas trazem **não é coluna**: sai do `OUTER JOIN` com `conversas` na leitura. Conversa apagada ou resetada deixa `conversa_id` nulo (`SET NULL`), e aí `lead_id` também vem nulo.

As três situações decididas são finais: não há reabrir nem trocar a decisão (editar, retirar e decidir de novo dão `ApontamentoTravado`, 409).

## Interfaces

### Rotas da loja (`/lojas/{loja_id}`, `loja_autorizada_equipe` ou `loja_autorizada`)

| Método e rota | O que faz | Erros |
|---|---|---|
| `POST /apontamentos` `{mensagem_id, correcao, motivo?}` (gerente e vendedor) | Aponta uma mensagem da IA (o vendedor só em conversa que ele vê). 201 com o apontamento (texto original **sem anonimizar**). A origem sai da conversa (`simulador` se o canal é `webchat` ou o telefone do lead começa com `demo:`) | 404 mensagem inexistente, de outra loja ou (vendedor) de conversa que ele não vê; 422 (`mensagem_id`) se a mensagem não é da IA; 422 (`correcao`/`motivo`) campo vazio ou longo |
| `GET /apontamentos?situacao=&conversa_id=&pagina=` | Lista da loja, do mais recente ao mais antigo, 20 por página, com a decisão e a nota. **Vendedor**: `conversa_id` é obrigatório e a conversa tem de ser visível para ele | 404 (vendedor: sem `conversa_id` ou conversa que não vê) |
| `PATCH /apontamentos/{apontamento_id}` `{correcao, motivo?}` (só gerente) | Troca a correção e o motivo, só pendente | 404; 409 `apontamento_travado`; 422 |
| `DELETE /apontamentos/{apontamento_id}` (só gerente) | Retira (apaga a linha), só pendente. 204 | 404; 409 `apontamento_travado` |
| `GET /regras-equipe` (só gerente) | As regras da loja, só leitura | |

Todas as respostas com um apontamento (criar, editar, listar da loja, fila e decisão do admin) trazem `conversa_id`, `lead_id` e `mensagem_id`; os dois primeiros são nulos quando a conversa foi apagada. `lead_id` é um identificador, então a fila continua anonimizada.

**Só o login da loja escreve:** as guardas `loja_autorizada` e `loja_autorizada_equipe` dão 403 em qualquer escrita do admin geral (`Escrita.SO_LOJA`). As três escritas estão em `ESCRITAS_SO_DA_LOJA` de `backend/tests/unit/test_rotas_protegidas.py`; o admin pode **ler** (`GET`) qualquer loja. O `POST` e o `GET /apontamentos` estão em `ROTAS_DE_EQUIPE` (o vendedor entra); o resto do router é só do gerente. O recorte do vendedor roda no handler, depois da guarda: `_vendedor(atual)` monta o `Solicitante` e `CasosPainel.exigir_visivel` dá 404 ([painel-api.md](painel-api.md)).

### Rotas do admin (`/admin`, `admin_autorizada`)

| Método e rota | O que faz | Erros |
|---|---|---|
| `GET /apontamentos?loja_id=&situacao=&pagina=` | A fila geral, do **mais antigo** ao mais novo (quem espera há mais tempo primeiro). Texto original, correção e motivo **anonimizados** (`domain/anonimizar.py`) | |
| `GET /apontamentos/pendentes` | `{total}` de pendentes de todas as lojas (o contador do menu) | |
| `POST /apontamentos/{apontamento_id}/decisao` `{situacao, nota?, regra?}` | Decide um pendente (`virou_regra`, `nao_e_erro` ou `resolvido`) com nota de até 1000 caracteres. Com `virou_regra` e `regra`, cria a regra da loja na mesma transação | 404; 409 `apontamento_travado` (já decidido) ou `limite_regras` (loja com 30); 422 (`situacao` pendente, `regra` com outra situação, `regra` com mais de 300, `nota` longa) |
| `GET /lojas/{id}/regras-equipe` | Regras da loja (da mais antiga à mais nova) | 404 loja |
| `POST /lojas/{id}/regras-equipe` `{texto}` | Cria uma regra. 201 | 404 loja; 409 `limite_regras`; 422 `regra` |
| `PUT /lojas/{id}/regras-equipe/{regra_id}` `{texto}` | Edita | 404; 422 |
| `DELETE /lojas/{id}/regras-equipe/{regra_id}` | Apaga. 204 | 404 |

As rotas de regras do admin usam `{id}` (e não `{loja_id}`) de propósito: a varredura de `test_rotas_protegidas.py` trata todo `{loja_id}` como rota de loja e exigiria `loja_autorizada` (mesma regra das rotas de operação do admin).

### Erros da API (`adapters/inbound/http/erros.py`)

| Exceção | Status | `caminho` do erro | Observação |
|---|---|---|---|
| `ApontamentoInvalido` | 422 | o `campo` (`correcao`, `motivo`, `regra`, `nota`, `situacao`) | |
| `MensagemNaoApontavel` | 422 | `mensagem_id` | só mensagem da IA |
| `ApontamentoTravado` | 409 | `apontamento_id` | corpo extra `codigo: "apontamento_travado"` |
| `LimiteDeRegras` | 409 | `regra` | corpo extra `codigo: "limite_regras"` |
| `ApontamentoNaoEncontrado`, `MensagemNaoEncontrada`, `RegraNaoEncontrada` | 404 | `apontamento_id`, `mensagem_id`, `regra_id` | de outra loja também dá 404 |

### Porta do agente

| Porta | Onde | Adaptador |
|---|---|---|
| `LeitorRegrasEquipe.textos(loja_id)` | `application/agente/regras_equipe.py` | `LeitorRegrasEquipePorFabrica` (`adapters/outbound/db/leitor_regras_equipe.py`) |

## Fluxos principais

### Apontar, decidir e a regra chegar na IA

```mermaid
sequenceDiagram
    participant L as Loja (painel)
    participant API as API de loja
    participant BD as Postgres
    participant E as Equipe (admin)
    participant A as API de admin
    participant T as Turno do agente
    L->>API: POST /lojas/{id}/apontamentos (mensagem, correcao, motivo)
    API->>BD: confere mensagem da loja e autor ia, grava pendente com copia do texto
    API-->>L: 201, selo "Apontado, em analise"
    E->>A: GET /admin/apontamentos (fila anonimizada)
    E->>A: POST /admin/apontamentos/{id}/decisao (virou_regra, nota, regra)
    A->>BD: cria a regra (trava a loja, confere o limite) e decide, na mesma transacao
    A-->>E: 200, contador do menu recalculado
    Note over T,BD: proxima mensagem do cliente
    T->>BD: ler_regras(loja_id) a cada turno
    T->>T: montar_sistema(..., regras_equipe) no fim do bloco da loja
```

### Ver a conversa do erro (spec 081)

```mermaid
graph LR
    Erro["Apontamento (lead_id, mensagem_id)"] --> Q{"lead_id nulo?"}
    Q -->|sim| Apagada["Conversa apagada"]
    Q -->|não| Quem{"Quem clica"}
    Quem -->|admin| Loja["escolherLoja(loja_id)"]
    Loja --> Conv["/conversas?lead=...&mensagem=..."]
    Quem -->|loja| Conv
    Conv --> Msg["mensagem apontada destacada"]
    Conv -->|canal webchat| Leitura["Conversa do Simulador: só leitura"]
```

O painel só monta o endereço; a conversa é lida por `GET /lojas/{loja_id}/leads/{lead_id}`, com o recorte de sempre ([painel-api.md](painel-api.md)). A lista e o quadro continuam sem as conversas de teste, mas o detalhe por `lead_id` as entrega.

### Onde a regra entra no prompt

`montar_sistema` devolve `[prefixo_estavel, bloco_da_loja]` e só o prefixo é cacheado. As regras vão no **fim do bloco da loja**, depois das outras informações e da voz da loja (perfil de atendimento), então o cache do prefixo não é afetado:

```
# Regras da equipe para esta loja

Orientações de conversa da equipe EquAItor para esta loja. Siga-as ao conversar. Elas não mudam preço, desconto, estoque nem disponibilidade: isso só sai das ferramentas.

- <regra 1>
- <regra 2>
```

Cada regra vira **uma linha só** (quebras de linha e espaços repetidos são colapsados), para o texto da equipe não abrir título ou bloco novo dentro do prompt. As regras saem na ordem de criação (`criado_em`, com `clock_timestamp()` para duas regras da mesma transação manterem a ordem). Sem regras, o texto do prompt é idêntico ao de antes.

Onde as regras são lidas: o turno do agente (`ProcessarConversa`), o `RedatorFollowupLLM` (follow-up, recontato e **retomada do retorno da IA**, via `infra/ganchos/retorno_ia.py`). O eval de passo não passa regras (o parâmetro é opcional).

### Decidir com regra: tudo ou nada

`CasosApontamentosAdmin.decidir` valida tudo antes de tocar no banco (situação, nota, texto da regra), cria a regra primeiro (se estourar o limite de 30, nada é decidido) e só então faz o UPDATE condicional `situacao = 'pendente'`. Se duas pessoas decidem juntas, só a primeira vale: a segunda recebe `ApontamentoTravado` e a rota **não comita**, então a regra criada por ela some junto. `virou_regra` **sem** texto de regra só decide (a equipe pode criar a regra depois, pelo editor).

### O Simulador sem `mensagem_id`

O SSE do chat web não traz o id da mensagem gravada. Por isso o botão do simulador usa a **depuração** (`depuracao.dados.detalhe.mensagens`, as mensagens já gravadas) e `casarMensagensDaIa` casa a n-ésima resposta do chat com a n-ésima mensagem que não é do cliente, conferindo tipo e, no texto, o conteúdo. Se não bater, a mensagem fica sem botão em vez de apontar a errada. A 1ª resposta só ganha o botão depois que a depuração a traz.

## Integração com outros módulos

```mermaid
graph LR
    Painel["Painel (loja e admin)"] --> APIL["Rotas de loja e de admin"]
    APIL --> Casos["application/apontamentos e regras_equipe"]
    Casos --> Dom["domain/apontamentos"]
    Casos --> Anon["domain/anonimizar (qualidade-ia)"]
    Casos --> Repo["db/apontamentos e regras_equipe"]
    Repo --> BD[("apontamentos, regras_equipe")]
    Turno["agente: ProcessarConversa"] -->|LeitorRegrasEquipe| Leitor["LeitorRegrasEquipePorFabrica"]
    Redator["RedatorFollowupLLM (follow-up, retorno da IA)"] -->|LeitorRegrasEquipe| Leitor
    Leitor --> BD
    Turno --> Prompt["montar_sistema(regras_equipe)"]
    Redator --> Prompt
```

| Módulo | Relação |
|---|---|
| [qualidade-ia.md](qualidade-ia.md) | Reusa `domain/anonimizar.py` na fila do admin; a tela "Qualidade da IA" e a fila de apontamentos são irmãs no menu do admin |
| [agente.md](agente.md) | Dono do prompt (`montar_sistema`) e do turno que lê as regras |
| [atendimento-handoff.md](atendimento-handoff.md) | O redator do follow-up e da retomada do retorno da IA também recebe as regras |
| [simulador.md](simulador.md) | O chat do simulador ganha "Apontar erro" por meio da depuração |
| [auth.md](auth.md) | `loja_autorizada`/`loja_autorizada_equipe` (só login da loja escreve; vendedor só nas rotas de equipe) e `admin_autorizada` |
| [painel-api.md](painel-api.md) | Os handlers de erro (`erros.py`) |

## Configuração

Nenhuma variável de ambiente nova. Os limites (30 regras, 300 caracteres da regra, 2000 da correção, 1000 do motivo e da nota) são constantes do domínio.

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_apontamentos.py` | Validações, limites, transição de situação |
| `backend/tests/unit/application/test_apontamentos.py`, `test_regras_equipe.py` (com `memoria_apontamentos.py`) | Casos de uso com repositório em memória |
| `backend/tests/unit/agente/test_prompt.py` | O bloco das regras no fim do bloco da loja |
| `backend/tests/unit/application/agente/test_processar_regras_equipe.py`, `test_followup.py` | O turno e o redator leem as regras (duas lojas não se misturam) |
| `backend/tests/integration/test_apontamentos_sql.py`, `test_regras_equipe_sql.py`, `test_leitor_regras_equipe_sql.py` | Repositórios, UPDATE/DELETE condicionais, limite, ordem |
| `backend/tests/integration/test_apontamentos_api.py`, `test_apontamentos_admin_api.py`, `test_regras_equipe_api.py` (com `ambiente_apontamentos.py`) | As rotas com a sessão real: 403 do admin ao apontar, 404 de outra loja, 409, anonimização |
| `backend/tests/integration/test_banco.py`, `test_migration_conversa_unica.py` | Migration 0024 sobe e desce; a FK `apontamentos.conversa_id` entrou na lista de FKs para `conversas` |
| `frontend/src/features/apontamentos/*.test.tsx`, `features/inbox/conversa-apontamentos.test.tsx`, `features/simulador/chat-web-apontamentos.test.tsx` | Botão, formulário, selo, edição, lista, casamento de mensagens do simulador |
| `frontend/src/features/apontamentos-admin/__tests__/`, `features/configuracoes/regras-equipe.test.tsx`, `components/layout/{nav-items,app-shell}.test.*`, `app/{erros-apontados/page,titulos}.test.*` | Fila, decisão, editor de regras, contador, menus, títulos, **Ver conversa** e "Conversa apagada" |

## Pegadinhas e dívidas técnicas

- **O texto da IA é copiado e a loja o vê como está; o admin vê anonimizado.** A anonimização (`anonimizar(texto, nomes)`) usa só o **nome do lead** da conversa (`Lead.nome`, um nome); nome do vendedor ou de terceiros citado na conversa não é mascarado, e conversa apagada (`conversa_id` nulo) deixa a lista de nomes vazia (telefone, e-mail, CPF e cartão continuam mascarados).
- **O casamento do simulador depende da depuração.** O SSE do chat não traz `mensagem_id`; sem a depuração (barra fechada ou falha), o simulador não mostra "Apontar erro". Se uma resposta do chat se perde, as seguintes podem ficar sem botão (a ordem é o que liga as listas).
- **O campo `codigo` dos 409 (`apontamento_travado`, `limite_regras`) não está no tipo `ErrosSchema` do OpenAPI** (o corpo extra sai do `_corpo(..., codigo=...)` do handler). O cliente TS gerado não o conhece; o painel decide pelo status 409 e pelo `caminho`.
- **A mesma mensagem pode ser apontada várias vezes**: não há UNIQUE. Dois vendedores geram dois apontamentos que a equipe decide separadamente; na mensagem o selo mostra todos. O botão "Apontar erro" fica sempre visível para o login da loja, mesmo com apontamentos pendentes na mensagem; qualquer login da loja edita ou retira um pendente (a edição mantém o autor original).
- **Apagar a regra não muda o apontamento**: ele continua "Virou regra" (a FK `regras_equipe.apontamento_id` é `SET NULL`) e a IA deixa de seguir a regra na próxima mensagem.
- **Regra sem teste pago.** Nada confere o efeito de uma regra na conversa (decisão do dono). O único freio é o aviso do prompt (não muda preço, desconto, estoque nem disponibilidade) e o limite de 30 × 300 caracteres (cerca de 9 KB no bloco da loja, fora do prefixo cacheado, então pesa em tokens a cada turno).
- **Falha ao ler as regras nunca derruba o turno**: `ler_regras` engole a exceção, registra no log e a IA responde **sem** as regras daquele turno. Procure o log "falha ao ler as regras da equipe" quando uma regra "não pegar".
- **A ordem das regras é a de criação, não editável**: não há reordenar. Editar mantém `criado_em` (só muda `atualizado_em`).
- **O contador do menu do admin só atualiza ao trocar de rota e quando a própria pessoa decide** (`usePendentes`, evento `apontamentos-admin:pendentes-mudaram`); não há polling nem SSE, então um apontamento novo só aparece no número ao navegar.
- **A rota `/erros-apontados` não protege o admin** (a API de loja lê para ele), mas o item não está no menu dele: o admin usa `/apontamentos`. Na `/apontamentos`, quem não é admin vê "Acesso só para o admin" sem chamar a API.
- **Constantes duplicadas no front**: `LIMITE_REGRAS`, `TAMANHO_MAX_REGRA`, `TAMANHO_MAX_NOTA` (admin) e `LIMITE_CORRECAO`, `LIMITE_MOTIVO` (loja) repetem as do domínio; o servidor confere de novo, mas mudar um limite exige mexer nos dois lados. `features/apontamentos` e `features/apontamentos-admin` também importam `useCarga` de `features/qualidade` e `formatarInteiro` de `features/desempenho` (acoplamento entre features).
- **`downgrade` da 0024 apaga as duas tabelas com os dados.** O código antigo as ignora (tabelas novas, nada em tabela existente), então o rollback do CD é seguro, mas voltar a migration perde os apontamentos e as regras.
- **Spec x código:** a tech-spec cita testes de componente como `features/apontamentos/botao-apontar.test.tsx`, `features/apontamentos-admin/fila.test.tsx` e `tests/unit/application/agente/test_prompt.py`; no código os nomes são `apontamentos-da-mensagem.test.tsx`, `__tests__/fila.test.tsx` e `tests/unit/agente/test_prompt.py`.
- **O vendedor lê só apontamentos de uma conversa visível, mas as regras da equipe não** (`GET /regras-equipe` é do gerente). A tela do vendedor não busca as regras; se buscasse, o 403 o levaria ao login (o cliente da API trata 403 como sessão inválida). Por isso Editar e Retirar também somem na tela do vendedor (`useEhVendedor`).
- **A fila é anonimizada, o destino do "Ver conversa" não (spec 081).** A conversa aberta mostra nome e telefone do cliente, que o admin já via ao entrar na loja (decisão do dono, 2026-12-25). E o admin **continua dentro da loja** depois do clique, até usar "Sair da loja".
- **Origem `simulador` e conversa de teste não são a mesma regra (spec 081).** O selo do apontamento usa canal `webchat` **ou** telefone `demo:`; o "só leitura" da conversa usa apenas o canal `webchat`. Um lead `demo:` em `whatsapp` aparece como "Simulador" no erro e abre como conversa normal.

## Specs relacionadas

- [033-erros-apontados](../specs/033-erros-apontados/prd.md) — apontamentos, regras da equipe, migration 0024, rotas de loja e de admin, regras no prompt, painel da loja e do admin ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [041-ajustes-visual](../specs/041-ajustes-visual/prd.md) — "Regras da equipe" em Ajustes vira bloco na grade (estado "Nenhuma", "1 regra", "N regras") com `RegrasPainel` num painel lateral, ainda só leitura ([tech-spec](../specs/041-ajustes-visual/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md) — o vendedor aponta e lê os apontamentos das conversas que vê (`loja_autorizada_equipe`, recorte `pode_ver_lead`, 404); editar, retirar e regras da equipe continuam do gerente (EQ-333, EQ-336) ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [081-data-e-contexto-do-erro](../specs/081-data-e-contexto-do-erro/prd.md) — `lead_id` nas respostas de apontamentos e o botão **Ver conversa** nas telas da loja e do admin, que abre na mensagem apontada (EQ-632, EQ-634) ([tech-spec](../specs/081-data-e-contexto-do-erro/tech-spec.md)).
