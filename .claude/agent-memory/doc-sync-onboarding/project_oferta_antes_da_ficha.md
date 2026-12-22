---
name: oferta-antes-da-ficha-spec-077
description: Onde propagar a spec 077 (estado.oferta, domain/aceite_da_oferta, desconto sem tamanho); domain 75 arquivos, testes de domínio 87, eval 74 casos
metadata:
  type: project
---

Spec 077 (2026-12-22, EQ-608 com EQ-609 a EQ-612). Contagens após a spec: `domain/*.py` sem `__init__` = 75, `tests/unit/domain/test_*.py` = 87, eval 74 casos (64 críticos, 10 desejáveis, 63 com rubrica). Sem migration, rota, variável, tela nem comando novo.

Onde propagou: `agente.md` (seção "A oferta vem antes da ficha", estado, ferramentas, diagrama de confirmação, mensagem de estado, eval), `dominio.md` (seção 53), `database.md` (`oferta`), `architecture.md` (7.2, 13.2, 13.3, contagem), `painel.md`, `qualidade-ia.md` (pegadinha), `curadoria-eval.md`, `deploy-vps.md`, `CLAUDE.md` §5.

**Why:** o que a IA lê passou a ser diferente do que o rastro guarda (tamanho do desconto); quem lê a transcrição (`eventos.llm_mensagem`) não tem mais o bloco `desconto`.
**How to apply:** em spec que mude o filtro da cópia do resultado, conferir os leitores da transcrição (Qualidade com saída truncada, eval `ExecucaoFerramenta.inteiro`). Rever a pegadinha da docstring de `proximo_passo.decidir` quando ela for corrigida. Relacionada: [[aceite-do-cliente-spec-076]].
