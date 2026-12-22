---
name: nova-task
description: Transforma um pedido escrito em linguagem do dia a dia em spec aprovada (PRD + tech-spec em docs/specs/) e publica no Jira (projeto EQ) como uma tarefa, com subtarefas por onda quando é grande. Use quando o usuário trouxer uma task, funcionalidade, mudança ou bug novo para planejar ("nova task", "quero que o agente...", "preciso de uma tela que...").
argument-hint: <descrição da task em linguagem do dia a dia>
---

# /nova-task — da ideia à spec aprovada (SDD)

Você é o **orquestrador** (Opus 5.5, effort high). Nesta skill você **não implementa nada**: entrevista, escreve a spec,
consegue a aprovação do usuário e publica as tarefas no Jira (CLAUDE.md §2, "Jira"). A implementação é na skill `/executar`.

Pedido do usuário: `$ARGUMENTS` (se vier vazio, peça a descrição antes de seguir). Pode ser a chave de uma tarefa do backlog
(label `ideia`, ou qualquer tarefa sem spec): leia-a com `getJiraIssue` e use o texto dela como ponto de partida.

## Fase 0 — Entender o terreno (sem perguntar nada ainda)
1. Leia `docs/index.md` e os documentos das áreas que o pedido toca (`docs/architecture.md`, `docs/database.md`,
   `docs/apps/<modulo>.md`): eles descrevem o estado atual e as pegadinhas, e custam menos contexto que o código.
   Depois `context.md` (regras de negócio, decisões §10, questões §11) e o código onde a documentação não bastar.
   Para varreduras amplas, use um subagente `Explore`.
2. Liste para si: o que o código já faz, o que falta, que regras de negócio existentes o pedido toca, e o que é ambíguo.
   **Tudo que o código ou o context.md respondem não vira pergunta.**

## Fase 1 — Entrevista
Use a ferramenta `AskUserQuestion` (até 4 perguntas por rodada, com opções concretas e sua recomendação primeiro).
Linguagem de negócio, sem jargão técnico. Roteiro (pule o que já está claro):
1. **Objetivo**: que problema resolve, para quem (dono da loja, vendedor, cliente final), por que agora.
2. **Comportamento**: como deve funcionar do ponto de vista de quem usa; o passo a passo.
3. **Regras com exemplos**: peça números e situações concretas ("se o cliente pedir 10x, o que aparece?"). Esses exemplos viram os testes.
4. **Casos de borda**: o que acontece quando dá errado, falta dado, o cliente muda de ideia, o ERP está fora.
5. **Fora do escopo**: o que NÃO entra agora.
6. **Pronto**: como o usuário vai saber que ficou certo (o que ele vai testar).
Faça no máximo 3 rodadas. Se algo continuar em aberto, registre em "Questões em aberto" com a sua suposição e siga.

## Fase 2 — PRD (o quê e por quê)
1. Defina o id da spec: `NNN` = próximo número de 3 dígitos em `docs/specs/` (comece em `001`), e um `slug` curto sem acentos.
2. Escreva `docs/specs/NNN-slug/prd.md` a partir de `.claude/skills/nova-task/templates/prd.md`. Status `rascunho`.
3. Mostre ao usuário: link do arquivo + resumo em 5–8 linhas (objetivo, regras principais, fora do escopo, critérios de aceite).
4. Peça a aprovação com `AskUserQuestion` (opções: "Aprovar PRD", "Ajustar"). Se ajustar: corrija, registre no "Histórico de revisões",
   diga em uma linha o que mudou e pergunte de novo. **Repita até aprovar.** Ao aprovar: `Status: aprovado em AAAA-MM-DD`.

## Fase 3 — Tech-spec (como)
1. Escreva `docs/specs/NNN-slug/tech-spec.md` a partir de `.claude/skills/nova-task/templates/tech-spec.md`.
2. Regras de desenho:
   - **O código decide, o LLM conversa** (CLAUDE.md §1): todo cálculo/decisão vira função de domínio com teste.
   - Camadas: domain (puro) → application (portas `Protocol`) → adapters/infra. Frontend só com o design system.
   - Cada critério de aceite do PRD aparece no mapa **critério → teste**.
   - Critério que mexe na conversa (o que a IA diz ou decide) pede teste com o marcador `conversa`
     (`@pytest.mark.conversa`: 2+ turnos, ferramentas e ganchos reais, LLM fake). Teste só da peça isolada não basta.
3. **Tarefa simples ou com subtarefas?** Leva subtarefas se qualquer um valer:
   - o trabalho tem partes que podem ser feitas em paralelo por pessoas diferentes;
   - uma tarefa sozinha passaria de ~400 linhas alteradas (fora testes gerados) ou de 2 módulos;
   - há fases com dependência (ex.: schema/API antes da tela).
   Caso contrário, **tarefa simples** (uma Tarefa do Jira, um operário).
4. **Quebra em subtarefas** (tarefa grande):
   - cada tarefa = 1 commit revisável (≤ ~400 linhas), com critérios de aceite próprios;
   - **contratos primeiro**: se duas tarefas paralelas dependem de uma interface (porta, schema, endpoint, tipo, migration),
     uma tarefa da onda 1 cria esse contrato e as outras vão para a onda seguinte;
   - cada tarefa declara **Arquivos (posse)**; duas tarefas da mesma onda nunca têm arquivo em comum;
   - arquivos compartilhados (`pyproject.toml`/`uv.lock`, migrations do Alembic, `openapi.json`, cliente TS gerado) têm **um dono por onda**;
   - onda = conjunto de tarefas sem dependência pendente entre si; numere a partir de 1 (labels `onda-1` … `onda-3`);
   - **no máximo 3 ondas**: passou disso, divida em duas tarefas com specs próprias (a segunda só começa depois do merge da primeira). A tarefa inteira precisa caber numa sprint de uma semana.
5. Mostre ao usuário: link + resumo (solução, formato simples/com subtarefas, tabela de tarefas e ondas, riscos).
   Aprovação com `AskUserQuestion` ("Aprovar tech-spec", "Ajustar"). **Repita até aprovar.** Mudou algo do PRD? Atualize e avise.

## Fase 4 — Publicar
Só depois das duas aprovações.
1. **Branch**: `git fetch origin` e crie a branch a partir de `origin/main` (sem trocar a do usuário se a árvore estiver suja — nesse caso, pergunte).
   Nunca a partir de outra branch de trabalho: se o PR de outra spec estiver aberto, avise o usuário que esta só começa depois do merge dele (CLAUDE.md §2, sem empilhar):
   - `task/<NNN>-<slug>` (NNN da spec).
2. **Jira** (conector Atlassian, cloudId e projeto em CLAUDE.md §2; carregue as ferramentas com `ToolSearch`):
   - **Tarefa** (Task): se a spec nasceu de uma tarefa do backlog, reaproveite-a (edite título, descrição e labels; tire o label `ideia`);
     senão `createJiraIssue` tipo **Tarefa**. Descrição (markdown) a partir de `.claude/skills/nova-task/templates/issue.md`,
     prioridade `Medium` (ou a que o usuário disser), labels de módulo (`backend`, `frontend`, `dominio`, `agente`, `integracao`, `infra`, `docs`).
     Sem épico.
   - **Subtarefas** (só em tarefa grande): uma **Subtarefa** (Subtask) por parte da tech-spec, `parent` = a tarefa, mesmo modelo de descrição,
     labels de módulo e `onda-N`. Crie na ordem das ondas para que `Depende de: EQ-<k>` aponte para chaves reais; para cada dependência,
     crie também o vínculo `createJiraIssueLink` com `linkType: "Blocks"` (a subtarefa da qual se depende bloqueia a outra).
   - Tudo nasce em `Backlog`, fora de sprint (quem põe na sprint é a revisão semanal, ou a `/executar` ao começar). Confira o resultado com
     `searchJiraIssuesUsingJql` (`project = EQ AND parent = <tarefa>`, ou a chave da tarefa simples).
3. Preencha a coluna **Jira** da tabela de tarefas na tech-spec e acrescente a linha da spec no índice `docs/specs/README.md`
   (status `planejada`).
4. Tarefa com subtarefas: acrescente a linha em `context.md` §9 (tabela de entregas, identificada pela chave da tarefa e pela spec `NNN`, status `🟡 planejado`, e a linha de ondas).
5. Commit na branch nova: `docs(spec): <NNN> <título>` com a spec (e o `context.md`, se mudou) e `git push -u origin <branch>`.
6. Responda ao usuário com: links da spec, da tarefa e das subtarefas no Jira (`https://otochpower.atlassian.net/browse/EQ-<k>`), ondas, e pergunte com `AskUserQuestion` se pode executar agora
   (sim → siga a skill `/executar` com a chave da tarefa).

## Não faça
- Não escreva código de produção nem testes aqui.
- Não coloque material confidencial (benchmark, formulários, metodologia recebidos) na spec ou nas tarefas do Jira.
- Não publique tarefa no Jira sem as duas aprovações.
