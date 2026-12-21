---
name: escolha-do-cliente-spec-069
description: Onde propagar a spec 069 (oferecidos, prova_escolha, domain/escolha) e contagens; nomes de teste da tech-spec são indicativos
metadata:
  type: project
---

Spec 069 (2026-12-20, EQ-520 com EQ-528 a EQ-531): `domain/escolha.py` (`ler_escolha`), `estado.oferecidos`, `ferramentas/prova_escolha.py` (`provar_interesse`, `provar_item`), `nao_registrado` em `registrar_interesse`, `consultar_estoque` e `confirmar_item`, exceção das opções em `ignoradas`.

Onde propagou: `agente.md` (seção antes de "Catálogo limpo", linha de `prova_escolha.py`, linha `oferecidos` do estado, nota do bloco de ferramentas, testes, 8 pegadinhas), `dominio.md` (seção 49; domain/ 70, tests/unit/domain 79), `architecture.md` (bullet após o da 067 e lista de specs), `database.md` (linha `oferecidos` em `fichas.dados`). Eval segue em 68 casos (só roteiros fake ajustados).

**Why:** os nomes de teste da tabela de critérios da tech-spec são "indicativos" e vários não existem (ex.: `test_pergunta_nao_grava_interesse`); não os cite nos docs, confira com grep.
**How to apply:** `preferencias_do_turno` tem docstring defasada (diz que o `consultar_estoque` liga `so_com_a_fala`; ele usa `_tanto_faz_provado`). Registrado como pegadinha; sinalizar se mudar.
