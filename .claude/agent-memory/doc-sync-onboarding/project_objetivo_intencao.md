---
name: objetivo-como-intencao-spec-066
description: Onde propagar a spec 066 (pergunta_livre/pergunta_opcional, opcao_padrao no lugar de opcao_mais_cara, assumida.motivo) e contagens (eval 63 casos)
metadata:
  type: project
---

Spec 066 (2026-12-19, EQ-481 com EQ-514 a EQ-516): `SituacaoTurno.pergunta_livre`, `Objetivo.pergunta_opcional`, `PERGUNTA_OPCIONAL`, `e_pergunta_do_cliente`, `ContextoTurno.ficha_no_inicio`, `opcao_padrao`/`capacidade_pelo_uso` (a `opcao_mais_cara` saiu), `assumida.motivo`.

Onde propagou: `dominio.md` (seção 47 antes de "## Fluxos principais"; notas "superado" na seção 37 e na tabela de arquivos; tests/unit/domain 76), `agente.md` (seção "Objetivo como intenção..." antes de "Catálogo limpo"; notas nas linhas históricas da spec 037), `architecture.md` (bullet após o da 065, eval, specs), contagem do eval em `deploy-vps.md`, `painel.md`, `curadoria-eval.md` e tabela §5 do `CLAUDE.md`.

Contagens após a spec: eval **63 casos** (56 críticos, 7 desejáveis, 52 com rubrica, 11 sem); `domain/` 68, ferramentas 20, migrations e routers intactos.

**Why:** o texto "assuma a mais cara" aparece em muitas seções históricas (agente.md 037, dominio.md 29/37/43, architecture 594/1016); a técnica foi acrescentar nota "superado pela spec 066" em vez de reescrever. O CLAUDE.md §1.6 (linha 18) cita "58 casos" (já defasado na 065): é do orquestrador, sinalizar.
**How to apply:** `grep -rnE "opcao_mais_cara|mais cara" docs` para achar restos; conferir `ls backend/evals/passo/casos | wc -l`.
