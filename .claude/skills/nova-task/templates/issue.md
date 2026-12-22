**Spec:** `docs/specs/<NNN>-<slug>/` (na branch `<branch>` até o merge; depois em `main`) · **Tarefa-mãe:** <EQ-<k> — título | —> · **Onda:** <N | —>
**Depende de:** <EQ-<k>, EQ-<j> | nenhuma>

## Contexto
<Por que esta tarefa existe; o trecho do PRD que ela atende. Exemplo real, se houver.>

## Escopo
<O que fazer, em itens objetivos.>

## Fora do escopo
- <o que não fazer nesta issue (pode estar em outra)>

## Arquitetura a seguir
- Camadas: <o que vai em domain / application / adapters / frontend>
- Contratos usados ou criados: <assinaturas, endpoints, schemas — copiar da tech-spec>
- Regra: o código decide, o LLM conversa; dinheiro em `Decimal`; frontend só com o design system.

## Critérios de aceite
- [ ] **Dado** <…> **quando** <…> **então** <…>

## Testes primeiro (TDD)
- <arquivo de teste> — <o que cobre>
- <se mexe na conversa: teste com o marcador `conversa` (2+ turnos) — <o que cobre>>

## Onde mexer — Arquivos (posse)
`<caminhos>`
Arquivos compartilhados sob responsabilidade desta issue: <pyproject/uv.lock, migration, openapi + cliente TS | nenhum>

## Definição de pronto
- [ ] Testes escritos antes e vistos falhando; depois verdes
- [ ] Lint, formatação, mypy e import-linter verdes (e lint/typecheck/testes/build do frontend, se mexer nele)
- [ ] Exatamente 1 commit: `<tipo>(<escopo>): <título> (EQ-<k>)` com `Jira: EQ-<k>`
- [ ] Nenhuma chamada a API paga nos testes; `evals.passo --modo fake` verde (se mexer no agente)
- [ ] Spec atualizada se algo mudou no caminho (avisar o orquestrador)

Fluxo e convenções: `CLAUDE.md`. Regras de negócio: `context.md`.
