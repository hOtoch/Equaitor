---
name: capacidade-unica-spec-078
description: Onde propagar a spec 078 (estado.capacidade_perguntada, turno/capacidade_unica, parecidos_com_capacidade); eval 75 casos, domain 75, testes de domínio 88
metadata:
  type: project
---

Spec 078 (2026-12-22, EQ-607 com EQ-617 a EQ-619). Contagens após a spec: eval 75 casos (65 críticos, 10 desejáveis, 64 com rubrica), `domain/*.py` sem `__init__` = 75, `tests/unit/domain/test_*.py` = 88, 16 ganchos `antes`. Sem migration, rota, variável, tela nem comando novo.

Onde propagou: `agente.md` (seção "Quando a loja só tem uma capacidade", estado, arquivos, ordem dos ganchos, eval, testes, pegadinhas), `dominio.md` (seções 23 e 54), `database.md`, `architecture.md`, `painel.md`, `curadoria-eval.md`, `deploy-vps.md`, `CLAUDE.md` §5.

**Why:** os textos do PRD são mais largos que o código (o "serve" só entra na ficha quando a IA chama uma ferramenta; capacidade não pedida segue assumida sem pergunta).
**How to apply:** em spec que mexa em aceite ou recusa, testar as funções puras com frases adversas (grátis, `PYTHONPATH=. uv run python` em `backend/`); as pegadinhas do parecido (menção solta, resposta descartada, segundo "não") já foram corrigidas antes do PR. Relacionada: [[oferta-antes-da-ficha-spec-077]].
