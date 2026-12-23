# CLAUDE.md — Agente de Atendimento Mobile

> 📚 **Documentação do sistema: [`docs/index.md`](docs/index.md)** — arquitetura, banco, painel e um documento por módulo (estado atual do código).

Leia **`context.md`** antes de qualquer trabalho: é a fonte da verdade do plano, das regras de negócio, das decisões e do status.
Para entender uma área do código, comece pelo documento dela em `docs/` (mais barato que ler o código inteiro).
Repositório: https://github.com/hOtoch/Agente-atendimento-mobile (privado): código, PR e CI/CD. Backlog = Jira, projeto **EQ** (EquAItor) em https://otochpower.atlassian.net (ver §2, "Jira").

---

## 1. Regras inegociáveis

1. **O código decide, o LLM conversa.** Preço, troca, parcelas, desconto, trava de qualificação e etapa do kanban são funções do domínio com testes. Nunca delegar cálculo ou decisão de negócio ao prompt.
2. **TDD sempre**: teste falhando (red) → implementação mínima (green) → refatoração (refactor). Nenhum código de produção sem teste que o exija.
3. **Clean Architecture / Ports & Adapters.** `domain` não importa nada do projeto nem faz IO; `application` importa só `domain` e define portas (`typing.Protocol`); `adapters` e `infra` implementam portas. O `import-linter` no CI quebra o build se a regra for violada.
4. **Design system no frontend.** Nada de cor, espaçamento ou fonte hardcoded: só tokens (CSS variables) e componentes de `frontend/src/components/ui` (base shadcn/ui). `DESIGN.md` é a fonte da verdade visual. Componente novo reutilizável vai para o design system, não para a feature.
5. **1 spec = 1 branch = 1 PR. 1 tarefa = 1 commit.** Toda task começa por uma spec aprovada (`/nova-task`).
6. **Testes nunca chamam APIs pagas** (LLM, STT, TTS). Usar fakes (`FakeLLM` etc.). Eval/execução com LLM real só com OK explícito do usuário, informando custo estimado antes. Exceção autorizada pelo dono (2026-12-06, spec 012): o CD (`.github/workflows/cd.yml`) roda o eval de passo (72 casos de próximo turno + a fumaça de 5 conversas, spec 035) com LLM real, com chave própria e limite de gasto no provedor, **só quando a conversa da IA mudou** (lista em `backend/scripts/mudancas.py`) ou quando o dono escolhe "forçar" no botão manual, com teto de US$ 1,00 por rodada (a CLI para antes de gastar se a estimativa passar do teto; o teto subiu de US$ 0,70 para US$ 1,00 por decisão do dono em 2026-12-14, spec 035, porque o eval de passo tem mais casos que o roteiro antigo de 22; a estimativa com o modelo do CD é ~US$ 0,75). Eval reprovado só avisa, não bloqueia o deploy. Operário e revisor nunca disparam o CD (botão manual) nem o eval real: os testes dos workflows só leem o YAML. (A exceção do teste automático do perfil de atendimento em produção, spec 007, saiu na spec 045 em 2026-12-15: o perfil vale na hora, sem chamada paga.)
7. **Confidencialidade**: o material do benchmark e os formulários recebidos não entram no repositório nem em prompts. O método de vendas da Power (PDF em `docs/`, excluído do git por `.git/info/exclude`) pode orientar o prompt e as mensagens prontas, sempre com as nossas palavras (decisão do dono, 2026-11-30): nunca commitado, nunca citado literalmente. Telas e prompts são nossos.
8. **Todo caso de erro reportado pelo dono vira teste de regressão** (decisão do dono, 2026-12-02). Conversa, tela ou log específico que ele mandar com erro: antes de corrigir, escreva um teste que reproduz aquele caso com os dados reais (anonimizados: sem telefone ou nome de cliente) e que falha sem a correção; ele entra no mesmo PR da correção e cita o caso (data e o que aconteceu) na docstring. Erro de comportamento da LLM: o teste fixa a parte que o código controla (gancho do turno, prompt, ferramenta) com a resposta real da LLM como entrada; se só der para pegar com a LLM real, o caso entra no eval de passo (`backend/evals/passo/casos/`).

---

## 2. Fluxo de desenvolvimento (SDD + TDD, multiagente)

Papéis:
- **Orquestrador** = a sessão principal, com **Opus 5.5, effort high** (escolha o modelo e o esforço na sessão). Entrevista, escreve a spec, publica as tarefas no Jira, distribui, integra, testa, abre o PR e conduz a revisão. Não implementa issue.
- **Operário** = `.claude/agents/operario.md` (Sonnet 5.5, effort high). Um por issue, numa worktree própria, TDD e 1 commit.
- **Revisor** = `.claude/agents/revisor.md` (Opus 5.5, effort high, só leitura + testes). Contexto novo a cada rodada, sem o raciocínio de quem implementou.
- **Doc-sync** = `.claude/agents/doc-sync-onboarding.md` (Sonnet 5.5, effort high, só `.md`, memória de projeto em `.claude/agent-memory/doc-sync-onboarding/`). Atualiza `docs/` a partir do diff.

| Etapa | Skill | Saída | Portão |
|---|---|---|---|
| 1. Entrevista → PRD → tech-spec | `/nova-task <pedido>` | `docs/specs/NNN-slug/{prd,tech-spec}.md` | o usuário aprova o PRD e depois a tech-spec (loop até aprovar) |
| 2. Publicar | `/nova-task` (fase 4) | no Jira: uma tarefa, com subtarefas por onda quando é grande; branch e commit `docs(spec)` | — |
| 3. Implementar | `/executar <tarefa>` | operários em paralelo por onda, cherry-pick, bateria rápida | bateria rápida e CI verdes |
| 3b. Documentar | `/executar` (agente `doc-sync-onboarding`) | `docs/` atualizado pelo diff, commit `docs(onboarding)`; prints das telas mudadas; PR com a seção `## Prova` | só `.md` de docs alterados; check `Prova` verde |
| 4. Revisar | `/revisar <PR>` (chamada pela `/executar`) | veredito no PR (`VEREDITO: APROVADO/REPROVADO`) | só BLOQUEANTE reprova; até 3 rodadas, depois escala para o usuário |
| 4b. Retro | `/executar` | tipos dos bloqueantes em `docs/retro.md`, commit `docs(retro)`; na 2ª vez do mesmo tipo, tarefa `pos-revisao` | não segura o merge |
| 5. Avaliar no local | `/executar` (fim) | projeto rodando no local com a branch do PR, screenshot | o dono avalia e pede ajuste ou dá o OK (decisão do dono, 2026-12-15) |
| 6. Merge | `/executar` (fim) | `gh pr merge --rebase --delete-branch` (não publica: o deploy é o botão manual do CD) | veredito APROVADO + CI verde + OK do dono na avaliação local + clique dele na trava |

Regras do fluxo:
- **SDD**: a spec em `docs/specs/` é a fonte da verdade da task. Mudou algo no caminho? Atualiza a spec no mesmo PR.
- **Prova** (spec 074): todo PR que muda código traz no corpo a seção `## Prova` (critério → teste → prova; modelo na `/executar`). Mudou o que a IA diz ou decide: teste com `@pytest.mark.conversa` (2+ turnos, ferramentas e ganchos reais, LLM fake). Mudou tela: prints na branch `evidencias`. Ou `não se aplica: <motivo>`, que o revisor confere.
- **Travas** (`.claude/hooks/travas.py`, hook `PreToolUse`): disparar ou reexecutar o CD é bloqueado; eval ou conversa com LLM real pede o clique do dono; `gh pr merge` sem veredito APROVADO válido ou sem CI verde é bloqueado e, com tudo certo, pede o clique. Elas pegam engano, não má-fé: não contorne. O fluxo não roda em `bypassPermissions` (o pedido de clique não é garantido nesse modo).
- **Tarefa simples ou com subtarefas**: subtarefas em ondas quando há partes paralelizáveis, fases dependentes, ou mais de ~400 linhas / 2 módulos (critério completo na `/nova-task`). Prefira tarefas que caibam numa semana: no máximo 3 ondas; passou disso, divida em duas tarefas.
- **Nunca empilhar specs**: toda branch de trabalho parte da `origin/main` atualizada. Spec nova só começa depois que o PR da anterior entrou na `main` (aprovou e o dono deu o OK no local → merge). Com a `main` andando por baixo de uma branch, cada rebase vira conflito.
- **Contratos primeiro**: interface compartilhada entre tarefas paralelas é criada numa onda anterior.
- **Arquivos (posse)**: duas issues da mesma onda nunca mexem no mesmo arquivo; `pyproject.toml`/`uv.lock`, migrations, `openapi.json` e cliente TS têm um dono por onda.
- **Worktrees à mão** em `.worktrees/` (NÃO usar `isolation: "worktree"` do Agent: o orquestrador escolhe o SHA base e o nome da branch de cada operário). As worktrees não recebem `.env`: os testes usam os valores padrão (banco de teste na 5433) e nenhuma chave paga. Remova a worktree assim que a issue for integrada.
- O CI (`.github/workflows/ci.yml`) roda só em `push` (sem `pull_request`: um push com PR aberto roda uma vez) e é o único lugar onde a bateria roda inteira (pytest com integração, build). Um job `mudancas` (`backend/scripts/mudancas.py`) filtra por pasta: só roda o job das pastas que mudaram (`backend/`, `frontend/`, `services/erp-mock/`, `infra/`); job **pulado conta como verde** (nas branches a base é o merge-base com a `main`). Operário roda só os testes do que mexeu; a integração roda a bateria rápida (`pytest -m "not integration" -n auto`, sem build); o revisor confere o CI do PR e só roda localmente o que a conferência pedir. Exceção ao "só em `push`": `.github/workflows/prova.yml` (check `Prova`, segundos, só leitura) roda em `pull_request`, inclusive quando só o corpo do PR é editado. Os `.md` de `.claude/skills/`, `.claude/agents/` e o `CLAUDE.md` ligam o job Backend (um teste os lê).
- **CD** (`.github/workflows/cd.yml`, ambiente `producao` do GitHub, restrito à `main`): **só pelo botão manual** (Actions > CD > Run workflow; decisão do dono, 2026-12-19, spec 064: ele testa no local e publica quando decidir). O merge na `main` não publica. O botão publica o `ref` escolhido (padrão `main`; um commit antigo volta de versão) e roda o eval de passo real só se a conversa da IA mudou em relação ao que está no ar, ou quando o dono escolhe forçar/pular (§1.6). Orquestrador, operário e revisor nunca apertam o botão. Detalhes e passo único do dono na VPS em `docs/deploy-vps.md`.
- O GitHub não deixa aprovar o próprio PR (mesma conta): o revisor publica o veredito com `gh pr review <n> --comment`; o merge depende do veredito da rodada mais recente.
- **Revisão enxuta**: só BLOQUEANTE reprova e gera nova rodada. IMPORTANTE e SUGESTÃO viram tarefa no Jira com o label `pos-revisao` (citada no PR) e não seguram o merge.

### Jira (backlog, desde 2026-12-11)
Decisão do dono (2026-12-11): issues e milestones saíram do GitHub para o Jira; o GitHub fica só com código, PR e CI/CD. Reorganizado em 2026-12-14 (decisão do dono): backlog único, sem épicos, tarefas com subtarefas e sprints semanais.
- **Onde**: site `otochpower.atlassian.net` (cloudId `4cb3732b-b76c-46d3-be49-3f67e89f2442`), projeto `EQ` (era `SCRUM` até 2026-12-14; as chaves antigas `SCRUM-<k>` continuam abrindo e redirecionam), quadro do projeto EquAItor (id 1). Acesso pelo conector Atlassian (ferramentas `createJiraIssue`, `editJiraIssue`, `getJiraIssue`, `searchJiraIssuesUsingJql`, `transitionJiraIssue`, `addOrEditJiraIssueComment`; o resto, como `createJiraIssueLink` e `manageJiraSprint`, por `discover` + `executeRead`/`executeWrite`/`executeDestructive`). Carregue com `ToolSearch` antes de usar.
- **Estrutura** (sem épicos):
  - **Backlog** = tudo que não está numa sprint. Qualquer ideia entra como **Tarefa** com o label `ideia` (sem spec, texto livre). Ao passar pela `/nova-task`, a tarefa perde o label `ideia` e ganha a spec.
  - **Tarefa** = uma entrega com spec, 1 branch e 1 PR. Tarefa pequena é feita inteira por um operário (1 commit).
  - **Subtarefa** (tipo Subtask, campo `parent` = a tarefa) = uma parte de uma tarefa grande, feita por um operário (1 commit). A ordem vem do label `onda-N`. A barra de progresso da tarefa mostra quanto já foi feito.
  - **Sprint = 1 semana**, com nome `Semana DD/MM` e um objetivo de uma frase, montada pelo dono na revisão semanal. A subtarefa vai junto com a tarefa para a sprint; por isso a tarefa precisa caber numa semana.
- **Labels**: módulo (`backend`, `frontend`, `dominio`, `agente`, `integracao`, `infra`, `docs`), `ideia`, `pos-revisao` (dívida de revisão), `cliente-<nome>` e `onda-N` (só em subtarefa). O agrupamento por assunto é pelos labels. Dependência entre subtarefas = linha `Depende de: EQ-<k>` na descrição e vínculo "Blocks".
- **Prioridade** = campo Prioridade do Jira (`Highest`, `High`, `Medium`, `Low`), não label. Tarefa nova nasce `Medium`; a revisão semanal ajusta.
- **Revisão semanal** (segunda de manhã, com o dono): 1) fechar a sprint anterior (o que não terminou volta ao backlog ou passa para a próxima); 2) triagem das tarefas com `ideia` e das `pos-revisao` novas: prioridade, ou descartar; 3) montar a sprint da semana com objetivo e começá-la. Filtros úteis: `project = EQ AND labels = ideia AND statusCategory != Done`; `project = EQ AND sprint is EMPTY AND issuetype != Subtask AND statusCategory != Done ORDER BY priority DESC, created DESC`.
- **Status** (o orquestrador move; operário e revisor não mexem no Jira): `Backlog` (publicada) → `Em desenvolvimento` (operário lançado; a tarefa-mãe entra junto com a 1ª subtarefa) → `Em análise` (PR aberto, revisão rodando) → `PR reprovado` (veredito REPROVADO; volta a `Em análise` na rodada seguinte) → `Concluído` (merge na `main`; a tarefa-mãe também). Tarefa executada fora da sprint ativa entra nela ao começar (`manageJiraSprint` `addIssues`, parâmetro `issueIdsOrKeys`), com um aviso ao usuário.
- **No texto**: nos commits, PRs e specs a tarefa é citada pela chave (`EQ-12`; o commit de um operário cita a subtarefa dele), com link `https://otochpower.atlassian.net/browse/EQ-12` no PR. Não há `Closes`: quem fecha é o orquestrador, no merge.
- **Transição**: as issues abertas do GitHub foram migradas (label `github-<N>` no Jira). Commits e specs antigos citam `SCRUM-<k>` e `M<NN>`: não reescreva, os links redirecionam. A spec 035 já virou o formato novo: M45 = tarefa EQ-228 e M46 = tarefa EQ-229, com as partes como subtarefas (as branches `milestone/m45-…` e `milestone/m46-…` continuam com esse nome). Dali em diante não se criam épicos nem números `M<NN>`.
- **Doc-sync uma vez por PR**: roda na `/executar` antes de abrir o PR. Correção de revisão que muda algo documentado leva a linha do doc no próprio commit `fix(...)`, sem rodar o agente de novo.
- **Documentação sem conflito**: seções que só crescem (pegadinhas, dívidas, decisões) usam lista com marcadores, nunca numerada; item novo entra no fim da lista.

### ⚠ OBRIGATÓRIO: sincronização da documentação
**Ao finalizar QUALQUER alteração de código neste repositório, a última etapa é rodar o agente `doc-sync-onboarding`**
(`.claude/agents/doc-sync-onboarding.md`) para atualizar `docs/` e o resumo no `CLAUDE.md` com o que mudou. Vale para toda
mudança: tabelas/colunas/migrations, rotas, ferramentas e prompt do agente, portas e adaptadores, tarefas do worker, eventos SSE,
integrações, variáveis de ambiente, telas do painel, scripts, Docker/CI/deploy. **Nenhuma tarefa de código está concluída antes disso.**
- No fluxo: a `/executar` roda o agente uma vez, antes de abrir o PR. Nas correções da `/revisar`, o próprio commit `fix(...)` ajusta a linha do doc afetada.
- Fora do fluxo (correção avulsa): rode o agente informando o intervalo de commits e commite `docs(onboarding): ...`.
- Papéis: **specs** (`docs/specs/`) = o que foi pedido e aprovado; **docs** = o que existe hoje; **`context.md`** = plano, decisões e status.
  O agente só edita docs (e a tabela §5 e o link do topo do `CLAUDE.md`); specs e `context.md` são do orquestrador.

## 3. Brief do operário
Está em `.claude/agents/operario.md` (regras, TDD, formato do commit e do relatório). O prompt de cada operário leva só a tarefa do Jira, a worktree, o SHA base e a pasta da spec (ver `/executar`).

## 4. Brief do revisor
Está em `.claude/agents/revisor.md` (conferência do CI, checklist, classificação BLOQUEANTE/IMPORTANTE/SUGESTÃO e formato do veredito). O prompt de cada rodada leva só fatos verificáveis (ver `/revisar`).

---

## 5. Comandos

> **Ambiente único no WSL** (decisão do dono, 2026-12-03): o repositório de desenvolvimento fica em `~/projetos/ps-power` (ext4 do WSL; no Windows, `\\wsl$\<distro>\root\projetos\ps-power`). Git, `uv`, Node 24 (`nvm use 24`; o Node 20 quebra o vitest), Docker, API, worker e painel rodam todos no WSL; o navegador do Windows abre `localhost:3000`/`8000` normalmente.
> Nunca desenvolva em `/mnt/d` (drvfs): a bateria rápida levava 11 min ali e leva menos de 1 min no ext4. Não misture binários: `node_modules` e `.venv` instalados pelo Windows não servem no WSL (e vice-versa).
> Docker: se o daemon estiver parado, `service docker start` (se o init falhar com erro de `ulimit`, `nohup dockerd >> /var/log/docker.log 2>&1 &`). A API roda no WSL, então o webhook da Evolution usa `host-gateway` (padrão do `infra/dev.sh`).

| O quê | Comando |
|---|---|
| Subir infra local | `bash infra/dev.sh up` (também: `down`, `logs [servico]`, `ps`, `reset`) |
| Smoke da infra | `bash infra/smoke.sh` |
| Migrations | `cd backend && uv run alembic upgrade head` (`downgrade base`, `revision --autogenerate -m "..."`) |
| Subir API | `cd backend && uv run uvicorn app.main:app --host 0.0.0.0 --reload --reload-dir app --timeout-graceful-shutdown 3` (0.0.0.0 para a Evolution, no Docker, alcançar o webhook; `--reload-dir app` ignora edições em testes/docs e o timeout evita que o reload trave esperando os streams SSE do painel/webchat) |
| Subir worker (agente, rodada do eval pedida na tela "Eval da IA" e crons: follow-up, retorno da IA, varredura de mensagens sem resposta, retomada na abertura do horário da IA e lembrete da visita à loja a cada minuto, ERP e sugestão da IA para os pendentes do cadastro do ERP) | `cd backend && uv run arq app.infra.worker.WorkerSettings` |
| Conversar pelo terminal | `cd backend && uv run python scripts/conversar.py --fake` (grátis); sem `--fake` usa a LLM real (pago, exige `ANTHROPIC_API_KEY`) |
| Eval de passo (fake, grátis, CI) | `cd backend && uv run python -m evals.passo --modo fake` (82 casos de próximo turno ×3 tentativas + a fumaça roteirizada; `--casos a,b`, `--repeticoes N`, `--sem-fumaca`, `--saida DIR`; saída 0 ok, 1 crítico reprovado/XPASS/controle negativo aprovado, 2 uso ou sem chave, 3 falta `--confirmo-custo`, 4 estimativa ou gasto acima do teto) |
| Eval de passo (real, pago) | `cd backend && uv run python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo --saida DIR` — só no CD (autorizado, §1.6) ou com OK do usuário; sem `--confirmo-custo` só imprime a estimativa e não gasta; `--modelo`, `--modelo-cliente`, `--modelo-juiz` (padrão: `LLM_MODEL`/`LLM_FALLBACK_MODEL`; o modelo precisa ter preço em `app/domain/precos.py`); no real a fumaça roda as 5 conversas |
| Aplicar a curadoria do eval (exportada da tela "Eval da IA") nos casos do repositório | `cd backend && uv run python -m evals.passo.curadoria aplicar <arquivo> [--simular]` (reescreve `gravidade` e `rubrica` dos casos ajustados e grava `backend/evals/passo/curadoria.json`; os casos `arquivado` saem do eval e do CD; id desconhecido ou versão errada: saída 2, nada escrito; ver `docs/apps/curadoria-eval.md`) |
| Conferir a prova de um PR (o CI roda no check `Prova`) | `python3 backend/scripts/prova_pr.py --base <sha> --head <sha> --corpo <arquivo>` (da raiz; 0 ok, 1 falta prova, 2 uso) |
| Publicar prints na branch `evidencias` (faz `git push`; imprime o markdown) | `python3 backend/scripts/evidencias.py --spec NNN <imagens...>` (`.png`/`.jpg`/`.webp` até 2 MB; só dados de demonstração) |
| Retro dos bloqueantes em `docs/retro.md` | `python3 backend/scripts/retro.py registrar --pr N [--tipo slug[=descrição]]...` e `python3 backend/scripts/retro.py tarefa --tipo slug --chave EQ-<k>` |
| Custo por conversa | `cd backend && uv run python scripts/custos.py --relatorios evals/relatorios/2026-11-21-real-claude-*.json --saida ../docs/custos.md` (ou `--banco` para as conversas reais) |
| Teste de carga (k6, sem custo) | `bash infra/k6/rodar_carga.sh` (pilha isolada; `WORKERS=2`, `RATE_POR_MIN`, `DURACAO_S`, `SIMULTANEAS_CONTATOS`/`SIMULTANEAS_MENSAGENS` do cenário de primeiras mensagens simultâneas; ver `infra/k6/README.md`) |
| Smoke do Mercado Phone de uma loja (só leitura, usa a chave que a loja guardou; precisa da `CHAVE_MESTRA_SEGREDOS` no `.env`) | `cd backend && uv run python scripts/mercadophone_smoke.py --email dono@loja.com [--unidade N] [--filtro-loja "Loja A"]... [--conferir N]` (`--email` obrigatório; loja sem chave ou sem chave mestra: exit 2; ver `docs/mercadophone.md`) |
| Copiar a chave do Mercado Phone do `.env` para as lojas que já têm ERP (transição do M36, uma vez, na VPS; ver `docs/deploy-vps.md`) | `cd backend && uv run python scripts/migrar_chave_erp.py [--simular] [--database-url URL]` (lê `MERCADOPHONE_API_KEY`; cifra com a `CHAVE_MESTRA_SEGREDOS`; quem já tem chave não é tocado; sem a variável ou sem chave mestra: exit 2) |
| Cadastro do ERP do jeito de cada loja: regras e fila de pendentes (não fala com o ERP; roda na VPS; a loja resolve a mesma fila pela tela "Estoque" do painel) | `cd backend && uv run python scripts/cadastro_erp.py --email dono@loja.com --ver` (`--email` obrigatório; `--pendentes`, `--tipo-celular`/`--tipo-fora TEXTO`, `--disponivel`/`--indisponivel TEXTO` (repetíveis), `--confirmar ERP_ID`, `--confirmar-sugestoes [--sim]` (sem `--sim` só lista), `--nao-celular ERP_ID`; saída 0 ok, 2 uso errado, e-mail sem loja, loja sem conexão com o ERP ou item que não dá para resolver; ver `docs/apps/cadastro-erp.md`) |
| Seed da loja demo | `cd backend && uv run python -m app.infra.seed` (idempotente; `LOJA_DEMO_ID` fixo; com `SEED_SENHA_DEMO` no `.env` cria o login `demo@atendimento.local`) |
| Criar loja + login | `cd backend && uv run python scripts/criar_loja.py --nome "Loja X" --email dono@loja.com` (imprime a senha provisória uma vez; não há cadastro público; o login nasce `gerente`, e os vendedores e outros gerentes são criados pelo próprio gerente em Ajustes > Equipe e acessos, ver `docs/apps/auth.md`) |
| Liberar/suspender a IA de uma loja | `cd backend && uv run python scripts/liberar_loja.py --listar` (também `--ver --email x`, `--liberar --email x [--forcar]`, `--suspender --email x`; loja nova nasce com a IA desligada até `--liberar`; ver `docs/apps/onboarding.md`) |
| Perfil de atendimento (voz da loja): consulta e prova da equipe (o perfil vale na hora, sem teste; nada é pago) | `cd backend && uv run python scripts/perfil_atendimento.py --ver --email x [--versao N]` (a versão em uso, ou a `N`: quem enviou, o aceite, o formulário e o texto do prompt; também `--recusar --email x --motivo "..."` derruba a versão em uso, volta a anterior ou o padrão da Power, e `--mensagem <uuid>` mostra que versão do perfil valia naquela resposta da IA; roda na VPS como o `liberar_loja.py`; ver `docs/apps/perfil-atendimento.md`) |
| Admin geral da plataforma (login sem loja; vê as telas "Lojas" e "Qualidade da IA" e abre qualquer loja) | `cd backend && uv run python scripts/admin.py --criar --email x` (imprime a senha provisória uma vez; também `--listar`, `--desativar --email x`, `--reativar --email x`; roda na VPS; desativar vale na próxima requisição e derruba as sessões; ver `docs/apps/auth.md`) |
| Analisar ou refazer um dia da qualidade da IA (conversas reais, sem LLM, sem custo) | `cd backend && uv run python scripts/qualidade.py --analisar [--dia AAAA-MM-DD]` (padrão: ontem em Brasília; o cron do worker já roda às 04h; refazer mantém as marcações "não é erro"; recusa hoje e futuro; ver `docs/apps/qualidade-ia.md`) |
| Redefinir senha | `cd backend && uv run python scripts/redefinir_senha.py --email dono@loja.com` (nova senha provisória e derruba as sessões) |
| Dados de demonstração do painel de desempenho | `cd backend && uv run python scripts/popular_metricas_demo.py --loja <uuid> --dias 30 [--seed N]` (`--remover` apaga só o que ele criou; recusa o banco de teste; ver `docs/desempenho.md`) |
| Regerar modelos xlsx | `cd backend && PYTHONPATH=. uv run python scripts/gerar_modelos_xlsx.py` |
| Deploy na VPS | **só pelo botão manual** (desde 2026-12-19, spec 064: o merge na `main` não publica mais): GitHub > Actions > CD > Run workflow (`.github/workflows/cd.yml`; sempre publica; `ref` = commit/branch/tag, para refazer ou voltar de versão; `roteiro` (nome mantido; é o eval de passo) = `automatico` (roda o eval só se a conversa mudou), `forcar` ou `pular`). Release novo com rollback automático; eval de passo real com teto de US$ 1,00, só avisa se reprovar. Preparo (receptor SSH, chave do CD, ambiente `producao`) e o que fazer se falhar em `docs/deploy-vps.md` |
| Backup, restauração e IPs da Cloudflare (na VPS, como root; o backup roda sozinho às 3h pelo timer e o deploy instala tudo) | `systemctl start --no-block atendimento-backup` (rodar à mão; log em `journalctl -u atendimento-backup`); `bash /opt/atendimento/app/infra/prod/restaurar.sh AAAA-MM-DD [--banco NOME] [--midias DESTINO] [--sobre-producao CONFIRMO]` (padrão: banco de conferência, produção intacta); `cloudflare-ips [--so-caddy | --abrir]` (sem argumento atualiza as faixas da Cloudflare no Caddy e fecha o `ufw` só para elas; `--so-caddy` só o Caddy, antes de ligar a nuvem laranja; `--abrir` reabre 80/443 numa emergência e o timer não fecha de novo). Passo a passo (Cloudflare, Turnstile, R2) em `docs/deploy-vps.md`, seção 8 |
| Componente do design system | `cd frontend && npx shadcn@latest add <componente>` |
| Subir painel | `cd frontend && npm run dev` (http://localhost:3000; API em `NEXT_PUBLIC_API_URL`; exige login — `CORS_ORIGINS` precisa da origem do painel) |
| Exportar OpenAPI + gerar cliente TS | `cd backend && uv run python scripts/exportar_openapi.py && cd ../frontend && npm run gerar:api` (o teste `test_openapi.py` quebra se ficar defasado) |
| Backend — deps | `cd backend && uv sync` |
| Backend — testes rápidos | `cd backend && uv run pytest -m "not integration" -n auto` (paralelo com `pytest-xdist`, ~15 s; a integração roda serial, no CI) |
| Backend — todos os testes | `cd backend && uv run pytest` (precisa do Postgres de teste) |
| Backend — lint/tipos/camadas | `cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy app evals && uv run lint-imports` |
| Frontend — deps | `cd frontend && npm ci` |
| Frontend — testes | `cd frontend && npm test -- --run` |
| Frontend — lint/tipos/build | `cd frontend && npm run lint && npm run typecheck && npm run build` |
| ERP simulado — testes | `cd services/erp-mock && uv run pytest` |

Manter esta tabela atualizada quando os scripts mudarem.

Portas locais: Postgres dev 5432 (`atendimento`/`atendimento`), Postgres de teste 5433 (`teste`/`teste`, tmpfs), Redis 6379, Evolution 8080, ERP simulado 8090 (token `token-dev`).
Conflitos esperados ao integrar issues paralelas: `pyproject.toml`/`uv.lock` quando duas issues adicionam dependências — juntar as linhas e rodar `uv lock`. Os testes de integração leem `TEST_DATABASE_URL` e são pulados se o banco de teste estiver fora.

---

## 6. Convenções

- **Idioma**: docs, issues, PRs e mensagens de commit em português. Termos do domínio em português no código, sem acentos (`ficha`, `avaliar_troca`, `parcela`); termos técnicos/framework em inglês quando idiomático (`router`, `repository`, `settings`).
- **Commits**: Conventional Commits — `feat`, `fix`, `test`, `refactor`, `docs`, `chore`, `ci`. Escopo = módulo (`dominio`, `estoque`, `agente`, `painel`, `canal`, `infra`). Título com a chave da tarefa no fim (`feat(agente): ... (EQ-12)`); terminar com `Jira: EQ-12` (quando houver tarefa) e `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>` (ou a atribuição do modelo que fez o commit).
- **Branches**: `task/<NNN>-<slug>` (NNN da spec), do orquestrador; e `issue/eq-<k>-<slug>` (operários, locais, descartáveis, worktree `.worktrees/eq-<k>`). As antigas `milestone/m<NN>-<slug>` (até a M45) terminam como estão.
- **Specs**: `docs/specs/NNN-slug/prd.md` (o quê/por quê, aprovado pelo usuário) e `tech-spec.md` (como, tarefas, ondas, arquivos por issue). Modelos em `.claude/skills/nova-task/templates/`.
- **Dinheiro**: sempre `Decimal` em centavos/2 casas, arredondamento `ROUND_HALF_UP`; nunca `float`.
- **Erros de domínio**: exceções/resultados tipados (ex.: `AvaliacaoNaLoja(motivo)`), nunca strings mágicas.
- **Config da loja** é lida a cada turno da conversa (mudança no painel vale na próxima mensagem).
- **Autorização**: router novo com `/lojas/{loja_id}` declara `dependencies=[Depends(loja_autorizada)]` no `APIRouter` (o teste de varredura `tests/unit/test_rotas_protegidas.py` quebra se uma rota de loja ficar aberta). Nos testes, a fixture autouse libera `loja_autorizada`; quem testa a autorização de verdade marca `autenticacao_real`.
- **Testes**: `tests/unit` (domínio/aplicação, sem IO), `tests/integration` (Postgres/Redis, marcados `@pytest.mark.integration`, banco isolado por execução), `tests/contract` (mesma suíte para todos os adaptadores de uma porta). Frontend: testes de componente com Testing Library, por comportamento. `@pytest.mark.conversa` marca o teste de conversa (prova do PR) e falha com menos de 2 turnos do `ProcessarConversa`.
- **LLM**: provedor por env (`LLM_PROVIDER=anthropic|openai`), modelo por env (`LLM_MODEL`, `LLM_FALLBACK_MODEL`). Anthropic pelo SDK oficial; OpenAI pela Chat Completions via `httpx` (sem SDK). Todo provedor novo é um adaptador do `LLMPort` com testes de HTTP simulado. Prompt caching no prefixo estável (tools + system). Sem prefill. Thinking/effort baixos para chat.
- **Segredos** só em `.env` (nunca commitado); `.env.example` sempre atualizado.

## 7. Ao final de cada tarefa com subtarefas
Atualizar `context.md` (§9 status, §10 decisões, §11 questões, §12 Status — ver `/executar`, etapa 3). Se uma convenção nova surgir, registrar aqui no CLAUDE.md no mesmo commit.
