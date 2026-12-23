---
name: termo-removido-grep-sinonimos
description: Quando o commit ja editou docs ao remover um texto ao cliente, grepar os sinonimos; sobram linhas de secoes antigas
metadata:
  type: feedback
---

Ao conferir um commit que já ajustou docs depois de remover um texto ao cliente, grepar todos os nomes do mesmo texto, não só o da spec (ex.: spec 079: "pré-avaliação" E "pré-análise", "aparelho em mãos", nome antigo da checagem do eval).

**Why:** na spec 079 ficaram para trás a linha `ficha_confirmacao` do `apps/agente.md`, o nome antigo da checagem na tabela do eval de passo, a seção histórica da estimativa da troca e a pegadinha em `apps/dominio.md`.

**How to apply:** seção histórica ganha nota de "superado" em bloco de citação, sem reescrever; a observação do orçamento do ERP (`pedido_erp.py`) continua com a frase de propósito.
