---
name: fora-de-celular-spec-080
description: Onde propagar a spec 080 (chamar_vendedor fora_de_celular, aviso sem transferir); eval 79 casos; o painel nao mostra resumo de aviso sem transferir
metadata:
  type: project
---

Spec 080 (2026-12-23, EQ-627). Eval de passo: 79 arquivos em `evals/passo/casos/` (69 criticos, 10 desejaveis, 68 com rubrica); o orquestrador falou em "80 com a fumaca", os docs contam so os casos. `domain/` 75 e testes de dominio 88 (inalterados). Sem migration, rota, tela nem variavel.

Onde propagou: `agente.md` (secao propria, estado, ferramenta, fluxo, ganchos `_resolvida`, eval), `atendimento-handoff.md`, `dominio.md` (secao 21), `database.md`, `architecture.md`, `painel.md`, `curadoria-eval.md`, `deploy-vps.md`, `CLAUDE.md` §5.

**Why:** `CasosPainel` so le `handoff_resumo` com `estado.handoff_solicitado`: todo aviso "sem transferir" (acordo, visita, fora de celular) nao aparece na ficha do painel, so no WhatsApp.
**How to apply:** nao escrever que o "Resumo do handoff" mostra um aviso sem transferir sem conferir `casos_de_uso.py`. Relacionada: [[capacidade-unica-spec-078]].
