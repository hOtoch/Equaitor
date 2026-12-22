---
name: executar
description: Executa uma tarefa do Jira (com ou sem subtarefas) já especificada (spec aprovada em docs/specs/) com operários Sonnet em worktrees paralelas, integra, abre o PR e roda o loop de revisão independente até aprovar. Use quando o usuário pedir para executar, implementar ou "rodar" uma tarefa já planejada (ex. "rode a EQ-12").
argument-hint: <chave da tarefa (EQ-<k>)>
---

# /executar — implementar com operários e entregar o PR revisado

Você é o **orquestrador**. Quem implementa são os operários (`subagent_type: "operario"`: Sonnet 5.5, effort high, definido em
`.claude/agents/operario.md`). Você prepara, distribui, integra, testa, abre o PR e conduz a revisão.

Alvo: `$ARGUMENTS` (uma tarefa, com ou sem subtarefas; mapeamento e status em CLAUDE.md §2, "Jira"). Se não houver spec aprovada em `docs/specs/` para o alvo, pare e sugira `/nova-task`.

## 1. Preparar
1. `git status`. Árvore suja com mudanças que não são suas → pergunte ao usuário antes de trocar de branch (stash ou esperar).
2. Branch de trabalho (criada pela `/nova-task`): `task/<NNN>-<slug>` (as antigas `milestone/m<NN>-<slug>` valem para a M45 e a M46).
   `git fetch origin && git checkout <branch> && git pull`. Se não existir, crie a partir de `origin/main` e faça `git push -u origin <branch>`.
   **Sem empilhar**: a branch tem de partir da `main` atual (`git merge-base --is-ancestor origin/main HEAD`). Se a `main` andou,
   `git rebase origin/main` antes da 1ª onda. Se houver PR de outra tarefa aberto, termine-o (revisão e merge) antes de começar esta.
3. Tarefas abertas no Jira (conector Atlassian; carregue com `ToolSearch`): `getJiraIssue <EQ-k>` e as subtarefas com `searchJiraIssuesUsingJql`
   `project = EQ AND parent = <EQ-k> AND statusCategory != Done ORDER BY key` (campos `summary`, `labels`, `description`, `status`).
   Sem subtarefas = tarefa simples.
   **Sprint**: confira se as tarefas estão na sprint ativa (`sprint in openSprints()`). As que não estiverem entram nela
   (`manageJiraSprint` `addIssues`, via `discover`) e você avisa o usuário em uma linha. Sem sprint ativa: siga e avise.
4. Monte as **ondas** pelo label `onda-N` e pela linha `Depende de:` da descrição. Antes de lançar, confira que nenhuma tarefa da mesma onda
   divide arquivo em **Arquivos (posse)**; se dividir, mova uma para a onda seguinte e avise o usuário em uma linha.
5. Precisa de Postgres/Redis (testes de integração)? Ligue antes: `bash infra/dev.sh up` (daemon parado: ver CLAUDE.md §5).

## 2. Executar cada onda
1. `SHA_BASE=$(git rev-parse HEAD)`.
2. Crie uma worktree por tarefa, **à mão** (nunca `isolation: "worktree"`: você escolhe o SHA base e a branch):
   `git worktree add .worktrees/eq-<k> -b issue/eq-<k>-<slug> $SHA_BASE`
   Mova cada subtarefa da onda para `Em desenvolvimento` (`transitionJiraIssue`); na 1ª onda, a tarefa-mãe também.
3. Lance **um operário por tarefa, todos na mesma mensagem** (em paralelo), com o Agent tool:
   - `subagent_type: "operario"`, sem `isolation`, `description: "EQ-<k> — <título curto>"`;
   - `prompt`:
     ```
     Tarefa EQ-<k>: <título>
     <descrição completa da tarefa no Jira>

     Worktree: <raiz do repo>/.worktrees/eq-<k> (branch issue/eq-<k>-<slug>)  ← caminho absoluto, ex. /root/projetos/ps-power/.worktrees/eq-<k>
     SHA base: <SHA_BASE>
     Spec: docs/specs/<NNN>-<slug>/ (prd.md e tech-spec.md)
     <só se houver: decisões já tomadas com o usuário que não estão na spec>
     ```
   Tarefa simples = uma onda com um operário (mantém o checkout principal limpo).
4. Para cada relatório:
   - **BLOQUEADA** com pergunta de negócio → pergunte ao usuário (`AskUserQuestion`) e responda ao operário com `SendMessage`
     (o `to` é o agentId que o Agent devolveu), que continua de onde parou. Pergunta técnica → decida você e responda.
   - **CONCLUÍDA** → confira: `git log --oneline $SHA_BASE..issue/eq-<k>-<slug>` tem 1 commit; "Fora da posse" e "Desvios da spec".
     Desvio aceitável → atualize a spec (você é o dono dela). Desvio que muda o que o usuário aprovou → pergunte.
5. **Integrar** na branch de trabalho, em ordem de chave da tarefa: `git cherry-pick <sha>`.
   Conflito: mantenha as duas intenções; `uv.lock` → junte o `pyproject.toml` e rode `uv lock`; `openapi.json`/cliente TS → regenere
   (`uv run python scripts/exportar_openapi.py && cd ../frontend && npm run gerar:api`); migrations com duas heads → ajuste o `down_revision`.
   Se o conflito mudou comportamento, rode os testes das duas tarefas.
6. **Bateria rápida** (a suíte completa fica para o CI): backend `uv run ruff check . && uv run ruff format --check . &&
   uv run mypy app evals && uv run lint-imports && uv run pytest -m "not integration" -n auto`; frontend `npm run lint && npm run typecheck &&
   npm test -- --run` se a onda mexeu nele (sem `build`); ERP simulado se mexeu; `evals.passo --modo fake` se mexeu no agente.
   Quebrou → corrija antes da próxima onda (`git commit --amend` se o culpado é o último commit; senão `fix(<escopo>): ... (EQ-<k>)`).
7. `git push` e espere o CI da branch (`gh run watch $(gh run list --branch <branch> --limit 1 --json databaseId --jq '.[0].databaseId')`):
   é ele que roda a bateria completa, com integração e build. Vermelho → corrija como no passo 6.
   Limpe: `git worktree remove .worktrees/eq-<k>` e `git branch -D issue/eq-<k>-<slug>`.
8. A próxima onda parte do novo HEAD.

## 3. Sincronizar a documentação e abrir o PR
0. **Documentação** (obrigatório, CLAUDE.md §2; **uma vez por PR**, só aqui): lance o agente `subagent_type: "doc-sync-onboarding"` com
   `description: "Doc-sync — <branch>"` e o prompt:
   ```
   Branch: <branch> · Intervalo: origin/main...HEAD
   Spec: docs/specs/<NNN>-<slug>/
   Tarefas: EQ-A, EQ-B, ...
   ```
   Confira o resumo e `git status --short`: só podem aparecer `docs/**/*.md` (fora de `docs/specs/`), `CLAUDE.md` e
   `.claude/agent-memory/**`. Outro arquivo alterado → desfaça e avise. Commit: `docs(onboarding): sincroniza a documentação (<NNN>)`.
   "Pontos para o orquestrador" com divergência entre spec e código → resolva (atualize a spec ou corrija o código) antes do PR.
1. Tarefa com subtarefas: atualize `context.md` (§9 status ✅/PR, §10 decisões novas, §11 questões, §12 Status com o que foi feito, o que ficou
   de fora e riscos), marque a spec como implementada no histórico e no índice `docs/specs/README.md`. Commit `docs(context): fecha EQ-<k>`.
   Tarefa única: atualize o índice `docs/specs/README.md`; em `context.md`, só registre em §10/§12 se houver decisão ou risco que valha registrar.
2. **Prova da tela** (o PR muda `.tsx`/`.css` de `frontend/src/`, fora testes): antes de abrir o PR, suba o projeto com a
   branch (como no passo 5.1), abra a tela no navegador, confira (console e logs sem erro) e publique os prints, na
   raiz do checkout do PR: `python3 backend/scripts/evidencias.py --spec <NNN> <imagens...>` (`.png`/`.jpg`/`.webp` até 2 MB;
   para ter o arquivo, capture no Chrome com `save_to_disk`). Ele imprime o markdown que vai em **Tela**.
   Só dados de demonstração na tela: a imagem fica no repositório.
3. `gh pr create --base main --head <branch> --title "<EQ-<k>: título | tipo(escopo): título>" --body-file <arquivo>` com:
   - resumo e link da spec;
   - seção **Jira** com o link da tarefa e de cada subtarefa: `[EQ-<k>](https://otochpower.atlassian.net/browse/EQ-<k>)`;
   - seção **Prova** (obrigatória se o PR muda código; o check `Prova` confere), uma linha por critério, com o red e o
     green dos relatórios dos operários:
     ```markdown
     ## Prova
     | Tarefa | Critério | Teste | Prova |
     |---|---|---|---|
     | EQ-<k> | <critério do PRD> | `<arquivo>::<teste>` | red: <n> failed; green: <n> passed |

     - **Conversa:** `<arquivo>::<teste de conversa>`
     - **Tela:** <markdown do evidencias.py>
     ```
     Caminhos a partir da raiz do repositório; teste Python sempre com `::test_x`, no frontend basta o arquivo.
     **Conversa** (teste marcado com `conversa`) e **Tela** só são exigidas quando os arquivos pedem; sem elas,
     `não se aplica: <motivo>` na mesma linha. Bloco de código e comentário HTML dentro da seção não contam;
   - resultado da bateria rápida local e o link do CI verde (job "skipped" conta como verde: o CI só roda os jobs das pastas que mudaram);
   - como testar manualmente (a partir dos critérios de aceite do PRD).
4. Check `Prova` vermelho (`gh pr checks <n> --watch`) → corrija o corpo com `gh api -X PATCH repos/{owner}/{repo}/pulls/<n> -F body=@<arquivo>`
   (roda de novo sem push; o `gh pr edit` falha com o `gh` 2.72 por causa dos projetos clássicos). Atualize-o também quando uma correção mudar teste ou tela.
5. Mova as tarefas para `Em análise` (`transitionJiraIssue`) e comente em cada uma o link do PR (`addOrEditJiraIssueComment`).

## 4. Revisão independente
Siga a skill `/revisar` com o número do PR (loop de até 3 rodadas com o agente `revisor`, contexto novo a cada rodada).

## 4b. Retro (depois do veredito final, antes do merge)
Na branch do PR: `python3 backend/scripts/retro.py registrar --pr <n> [--tipo slug[=descrição]]...`, um `--tipo` por tipo de
bloqueante de qualquer rodada (reaproveite os slugs de `docs/retro.md`; sem `--tipo` = sem bloqueantes). Se ele pedir tarefa,
crie no Jira uma Tarefa `pos-revisao` com a checagem automática proposta, citando os dois PRs, e anote com
`python3 backend/scripts/retro.py tarefa --tipo slug --chave EQ-<k>`. Tudo num commit só,
`docs(retro): PR #<n> (EQ-<k>)`; `git push` e espere o CI do novo HEAD (a aprovação continua valendo: só mudou `docs/`).

## 5. Avaliação local, merge e relatório
- **APROVADO e CI verde** (job "skipped" conta como verde) → **não faça o merge ainda** (decisão do dono, 2026-12-15: ele avalia a mudança rodando no local antes de ir para produção):
  1. Rode o projeto localmente **com a branch do PR** no checkout principal (`git checkout <branch> && git pull`):
     `bash infra/dev.sh up`, `cd backend && uv sync && uv run alembic upgrade head` e, no frontend, `npm ci` se o `package-lock.json` mudou.
     Suba a API e o painel com `preview_start` (`api` e `painel` do `.claude/launch.json`). Se a mudança passa pelo worker, suba-o em
     segundo plano (`cd backend && uv run arq app.infra.worker.WorkerSettings`, Bash com `run_in_background`).
  2. Confira você mesmo no navegador que a mudança aparece (sem erro no console nem nos logs) e mande um screenshot ao dono.
     Precisa de login? Use o da loja demo (`SEED_SENHA_DEMO`) ou um admin local (`scripts/admin.py --criar`); nunca as credenciais de produção.
     Nada pago no local (sem eval real, sem LLM real) sem o OK explícito dele.
  3. Mostre ao dono como avaliar (o "Como testar" do PR, com os endereços locais) e pergunte no `wrap_up` se pode fazer o merge.
     **Pediu ajuste** → é uma rodada de correção: TDD, commit `fix(...)`, push, CI verde e nova rodada do revisor (`/revisar`), depois de volta ao passo 1.
  4. **Só com o OK do dono** no chat: `gh pr merge <número> --rebase --delete-branch`, com o número e sozinho no comando
     (rebase preserva 1 commit por tarefa no `main`). A trava bloqueia sem `VEREDITO: APROVADO` válido ou com CI pendente
     ou vermelho; com tudo certo pede o clique do dono, que não substitui o OK no chat. Depois `git checkout main && git pull`,
     remova as worktrees que sobraram (`git worktree remove .worktrees/<nome>`) e mova as subtarefas e a tarefa-mãe para `Concluído`
     (`transitionJiraIssue`; nada fecha sozinho, não há `Closes`). Se a branch tem um merge da `main`
     (`canBeRebased` falso no GraphQL), use `--merge`. Conflito com a `main` → `git rebase origin/main`, bateria rápida, push com
     `--force-with-lease`, espere o CI e confira de novo no local antes do merge.
  **O merge na `main` não publica** (spec 064): o deploy é o botão manual do CD (Actions > CD > Run workflow), que só o dono aperta. Depois do merge, confira o CI da `main` e lembre o dono de que a produção só muda quando ele publicar (ver `docs/deploy-vps.md`).
- **REPROVADO após 3 rodadas** → não faça merge; relate os bloqueantes restantes e pergunte como seguir.
- Relate: tarefas concluídas no Jira, link do PR, veredito final e rodadas, o que ficou pendente.

## Regras
- Nunca faça merge com o CI vermelho ou pendente, sem `VEREDITO: APROVADO` da rodada mais recente, nem sem o OK do dono depois da avaliação local.
- IMPORTANTES e SUGESTÕES do revisor não seguram o merge: viram tarefas `pos-revisao` no Jira (ver `/revisar`).
- Nunca rode eval real nem nada pago sem o OK explícito do usuário (CLAUDE.md §1.6). O CD é só do botão do dono: nunca o dispare
  (a trava bloqueia). O merge não publica.
- Operário não fala com o usuário: perguntas passam por você.
