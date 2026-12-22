---
name: aceite-do-cliente-spec-076
description: Onde propagar a spec 076 (domain/aceite, aceite_da_pergunta, pergunta sem motivo); domain 74 arquivos, testes de domínio 86
metadata:
  type: project
---

Spec 076 (2026-12-22, EQ-599 com EQ-600 a EQ-602). Contagens após a spec: `domain/*.py` sem `__init__` = 74, `tests/unit/domain/test_*.py` = 86, eval segue 72 casos. Sem migration, rota, variável, tela nem comando novo.

Onde propagou: `dominio.md` (seção 52, linhas de evidencia/repeticao/escolha/proximo_passo), `agente.md` (seção "O \"sim\" do cliente...", `aceite.py`, `provar_interesse`, lembrete do estado), `architecture.md` (bullet, 13.2, 13.3), `database.md` (`ultima_resposta_ia`).

**Why:** o PRD diz "uma lista só de sim" e "outro assunto não grava", mas o código é mais estreito: cada regra mantém formas próprias ("pode fechar", "tudo certo" fora do vocabulário) e, com um só oferecido, `ler_escolha` aceita o "sim" sem olhar a pergunta.
**How to apply:** ao mexer em `domain/aceite*.py` ou `escolha.py`, rodar a função pura com esses exemplos (grátis) e rever as pegadinhas em `dominio.md`. Script Python com string `'''` e `\\"` grava barra literal no markdown: conferir com grep.
