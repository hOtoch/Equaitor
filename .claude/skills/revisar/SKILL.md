---
name: revisar
description: Loop de revisão independente de um PR com o agente revisor (Opus, contexto novo a cada rodada, sem o raciocínio de quem implementou) até o veredito APROVADO ou 3 rodadas. Use ao final da /executar ou quando o usuário pedir para revisar um PR.
argument-hint: <número do PR>
---

# /revisar — revisão independente em loop

PR: `$ARGUMENTS`. Você é o **orquestrador**: prepara a revisão, lança o `revisor` (`subagent_type: "revisor"`, definido em
`.claude/agents/revisor.md`), corrige o que ele bloquear e repete. **Máximo de 3 rodadas.**

## Independência (o que torna a revisão útil)
- Cada rodada é um `revisor` **novo** (nova chamada do Agent tool, nunca `SendMessage` para o revisor anterior).
- O prompt do revisor leva só fatos verificáveis: número do PR, caminho da worktree, pasta da spec, rodada, os bloqueantes
  da rodada anterior (texto do próprio revisor) e as suas contestações. **Não** mande os relatórios dos operários, a sua opinião
  sobre a qualidade do código nem justificativas da implementação: ele tem de chegar às conclusões sozinho pelo código e pela spec.

## Cada rodada (k = 1, 2, 3)
1. Prepare o ambiente:
   - `git fetch origin` e worktree de revisão no HEAD do PR:
     `git worktree remove --force .worktrees/review-<pr> 2>/dev/null; git worktree add --detach .worktrees/review-<pr> origin/<branch-do-PR>`
     Anote `git -C .worktrees/review-<pr> rev-parse HEAD`: é o "HEAD revisado na rodada anterior" do prompt da próxima rodada.
   - CI do HEAD do PR terminado (`gh pr checks <n> --watch`, com o check `Prova`): o revisor confere o resultado em vez de
     rodar a suíte inteira, e confere a seção `## Prova` do corpo, incluindo cada `não se aplica: <motivo>`.
   - Tarefas do Jira para o revisor (ele não acessa o Jira): exporte o resumo e a descrição completa de cada tarefa do PR
     (`getJiraIssue`) para `.worktrees/review-<pr>-tarefas.md` (fora da worktree), uma seção `## EQ-<k> — <título>` por tarefa, sem editar o texto.
   - Postgres de teste no ar só se o revisor for rodar teste de integração para conferir algo: `bash infra/dev.sh up`.
2. Lance o revisor:
   - `subagent_type: "revisor"`, `description: "Revisão PR #<n> — rodada <k>"`;
   - `prompt`:
     ```
     PR #<n> — rodada <k> de 3
     Worktree de revisão: <raiz do repo>/.worktrees/review-<pr> (HEAD do PR, caminho absoluto)
     Spec: docs/specs/<NNN>-<slug>/
     Tarefas: EQ-A, EQ-B, ... (texto completo em <raiz do repo>/.worktrees/review-<pr>-tarefas.md)
     <rodada ≥ 2:>
     HEAD revisado na rodada anterior: <sha> (o revisor olha só `git diff <sha>..HEAD`)
     Bloqueantes da rodada anterior (texto do revisor anterior):
     <lista>
     Contestações do orquestrador (pontos que ele não corrigiu, com o argumento):
     <lista ou "nenhuma">
     ```
3. Confira que o veredito foi publicado: `gh pr view <n> --json reviews --jq '.reviews[-1].body' | head -1`.
4. **APROVADO** → crie as tarefas `pos-revisao` dos IMPORTANTES e SUGESTÕES (passo 5), remova a worktree de revisão e o arquivo de tarefas e volte
   para quem chamou (na `/executar`: retro, avaliação local pelo dono e merge com o OK dele).
5. **REPROVADO** → mova as tarefas do PR para `PR reprovado` no Jira (`transitionJiraIssue`; voltam a `Em análise` ao lançar a rodada seguinte) e faça a triagem de cada BLOQUEANTE:
   - Concorda → corrija com TDD: primeiro um teste que reproduz o problema (vermelho), depois a correção (verde).
     Correção pequena: você mesmo, na branch do PR. Correção grande ou várias independentes: operários em worktrees a partir do HEAD
     da branch (mesmo processo da `/executar`, um commit por correção).
     Commit: `fix(<escopo>): <o quê> (EQ-<k>)` apontando a tarefa afetada.
   - Discorda (falso positivo, fora do escopo aprovado) → não corrija em silêncio: responda no PR
     (`gh pr comment <n> --body-file <arquivo>`) com o argumento e leve a contestação para a próxima rodada.
   - Ponto que muda o que o usuário aprovou na spec → pergunte ao usuário antes.
   **IMPORTANTES e SUGESTÕES não geram rodada nem correção neste PR**: cada um vira uma Tarefa no Jira (`createJiraIssue`, projeto
   `EQ`, sem épico, prioridade `Medium`, labels `pos-revisao` e o módulo, descrição `<ponto do revisor, arquivo:linha> (PR #<n>: <link do PR>)`),
   listada com as chaves num comentário do PR.
6. Rode a bateria rápida (`/executar`, etapa 2.6). **Não rode o `doc-sync-onboarding` de novo** (ele roda uma vez por PR): se a
   correção mudou algo documentado (rota, coluna, variável, comportamento descrito), ajuste a linha do doc no mesmo commit `fix(...)`.
   `git push`, atualize a `## Prova` do corpo se mudou teste ou tela (`gh api -X PATCH repos/{owner}/{repo}/pulls/<n> -F body=@<arquivo>`; print novo pelo
   `evidencias.py`), espere o CI verde (job "skipped" conta como verde) e vá para a rodada seguinte.

## Depois da 3ª rodada reprovada
Pare. Não faça merge. Registre a retro (`/executar`, 4b). Mostre ao usuário os bloqueantes que restaram, o que você tentou e o que você recomenda
(corrigir mais uma vez, aceitar com tarefa de dívida no Jira, ou rever a spec) e pergunte com `AskUserQuestion`.

## Observação
O GitHub não deixa aprovar o próprio PR (mesma conta), então o veredito é um comentário de review cuja primeira linha é
`VEREDITO: APROVADO` ou `VEREDITO: REPROVADO`. O merge depende do veredito da rodada mais recente.
