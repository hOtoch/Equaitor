---
name: memoria-da-pessoa-spec-075
description: Onde propagar a spec 075 (anotar_contexto, domain/memoria, fatos_cliente, "Sobre o cliente"); eval 72 casos, 22 ferramentas, domain 72
metadata:
  type: project
---

Spec 075 (2026-12-22, EQ-484 com EQ-575 a EQ-578). Contagens após a spec: eval 72 casos (62 críticos, 10 desejáveis, 61 com rubrica, 11 sem), 22 ferramentas, domain 72 arquivos, tests/unit/domain 84 (+3 em qualidade/). Sem migration, rota nem variável nova.

Onde propagou: `agente.md` (seção "Memória da pessoa"), `dominio.md` (seção 51), `atendimento-handoff.md` (aviso e follow-up), `painel-api.md` (`fatos_cliente`), `frontend.md`, `painel.md`, `database.md`, `architecture.md`, eval em `curadoria-eval.md`, `deploy-vps.md`, CLAUDE.md §5.

**Why:** pegadinhas registradas que o orquestrador pode corrigir depois: filtro `assunto_sensivel` é lista de palavras (os furos "perdeu o emprego", "tem asma" e "acamada" foram fechados na integração), prova por substring sem limite de palavra, `uso` sem filtro, correção de motivo/preferência acumula (PRD esclarecido).
**How to apply:** se um commit mexer em `domain/memoria.py` ou `ferramentas/memoria.py`, rodar os exemplos das pegadinhas (função pura) e remover os resolvidos em `dominio.md` e `agente.md`.
