---
name: passos-permitidos-spec-067
description: Onde propagar a spec 067 (alternativas do objetivo, assunto_da_pergunta, FORA_DO_CONJUNTO, preferido de volta) e contagens (eval 68 casos)
metadata:
  type: project
---

Spec 067 (2026-12-19, EQ-482 com EQ-521 a EQ-523): `PASSOS_LIVRES`, `Alternativa`, `Objetivo.alternativas`, `SituacaoTurno.preco_dito`, `alternativas_do_turno`, `domain/assunto_pergunta.py`, `FORA_DO_CONJUNTO`, `assunto_escolhido`, checagem `pergunta_no_conjunto` do eval.

Onde propagou: `dominio.md` (seção 48 antes de "## Fluxos principais"; domain/ 69, tests/unit/domain 78), `agente.md` (seção "Passos permitidos..." antes de "Catálogo limpo"; linhas do verificador/fechamento/rastro; arquivos e contagem do eval; 3 pegadinhas), `architecture.md` (bullet após o da 066, linha 110 do eval, bullet histórico da 052), `database.md` (eventos `objetivo_nao_cumprido` e `objetivo_do_turno`), contagem do eval em `deploy-vps.md`, `painel.md`, `curadoria-eval.md` e tabela §5 do `CLAUDE.md`.

Contagens após a spec: eval **68 casos** (61 críticos, 7 desejáveis, 57 com rubrica, 11 sem). A spec 066 deixou docs em 65 (com os 2 casos do dono) mesmo dizendo 63 na seção própria: conferir com `ls backend/evals/passo/casos | wc -l`.

**Why:** o CLAUDE.md §1.6 (linha 18) ainda cita 65 casos e é do orquestrador: sinalizar. Teste do prompt lê `docs/specs/063-conversas-modelo/exemplos.md` (a conversa modelo 1 mudou na 067).
**How to apply:** pegadinha confirmada rodando o domínio: `USO` pode ser alternativa (consultivo, preferido `CAPACIDADE` por candidato do estoque) e `_fechar_objetivo` só marca `uso_perguntado` quando o preferido é USO/NOME.
