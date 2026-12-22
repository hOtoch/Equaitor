---
name: project-fluxo-com-prova
description: Onde o ferramental de desenvolvimento (spec 074 - prova do PR, travas, retro) é documentado e onde propagar quando mudar
metadata:
  type: project
---

O ferramental de desenvolvimento (hook, `prova.yml`, `prova_pr.py`, `evidencias.py`, `retro.py`, marcador `conversa`) tem
doc próprio: `docs/apps/fluxo-dev.md`. Mudou algo nele, veja também:

- `docs/apps/infra.md`: linha do job `backend` e regra `jobs_ci` (`CAMINHOS_JOB`, `MD_TESTADO`);
- `docs/architecture.md`: a mesma tabela de jobs, repetida na seção "CI ... e CD";
- `docs/index.md`: coluna **Código** (o `prova.yml` é do fluxo-dev, apesar de `.github/workflows/` ser de infra).

`docs/retro.md` é dado lido e reescrito por `retro.py` e testado por `test_retro.py`: não edite a tabela numa
sincronização (quem escreve é o orquestrador, pelo script).

**Why:** o texto é lido por testes e pelo script; formato errado quebra o CI.

**How to apply:** o orquestrador pode estar editando `context.md` e `docs/specs/` na mesma worktree enquanto o doc-sync roda;
`git status` com esses arquivos modificados no fim não é erro seu, não reverta.
