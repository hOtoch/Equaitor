---
name: project-data-conversas
description: Spec 081 (data e filtro em Conversas, "Ver conversa" no erro) - onde uma mudança em Conversas se propaga nos docs
metadata:
  type: project
---

Mudança na tela Conversas (spec 081) se propaga por: `painel.md` (seção Conversas, Quadro, Simulador, as duas telas de erros, "Tarefas rápidas" e "Quando algo não parece certo"), `apps/frontend.md` (visão geral, arquivos, rotas, features kanban/conversas/inbox/apontamentos, componentes, fluxos, testes, pegadinhas, specs), `apps/apontamentos.md`, `apps/simulador.md` (quando a conversa `webchat` é tocada), `architecture.md` (bullet do Painel e specs) e `database.md` (`leads.criado_em`).

**Why:** o mesmo comportamento é descrito para leigo no `painel.md` e para dev no `frontend.md`; esquecer o `simulador.md` deixa a frase "a conversa de teste não se abre" falsa.

**How to apply:** contagem de arquivos de teste do front em `frontend.md` "Testes" estava em 174 (`find src -name "*.test.ts*" | wc -l`). Ver [[formato-docs-modulo]].
