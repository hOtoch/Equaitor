# Tech-spec <NNN> — <título>

- **Status:** rascunho | aprovado em AAAA-MM-DD
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa simples | tarefa com subtarefas (EQ-<k>)
- **Branch:** `task/<NNN>-<slug>`

## Resumo da solução
<3–6 linhas: o que muda e onde.>

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | <funções/value objects puros> | `backend/app/domain/...` |
| application | <casos de uso, portas `Protocol`> | `backend/app/application/...` |
| adapters / infra | <implementações de portas, rotas, banco> | `backend/app/adapters/...` |
| frontend | <telas/componentes; só tokens e `components/ui`> | `frontend/src/...` |
| agente / prompt | <ferramentas e texto; nenhuma decisão de negócio no prompt> | `backend/app/application/agente/...` |

## Contratos
Interfaces que as tarefas compartilham. São criadas antes de quem as consome.
```python
# assinaturas, Protocols, schemas, payloads de endpoint
```
- Endpoints: `MÉTODO /caminho` → corpo / resposta / erros
- Eventos / estado: <chaves novas, compatibilidade com dados antigos>

## Dados e migrations
<tabelas/colunas novas, migration `NNNN_...`, como é revertida, compatibilidade com dados existentes>

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| <critério> | `tests/unit/.../test_x.py::test_y` | unit / conversa (obrigatório se mexe no que a IA diz ou decide) / integration / contract / componente / eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | <contrato / schema> | 1 | — | `...` | EQ-… |
| T2 | <…> | 2 | T1 | `...` | EQ-… |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: T? · migrations: T? · `openapi.json` + cliente TS: T?

## Riscos e decisões
- <risco> → <mitigação>
- <decisão técnica> — motivo: <…>

## Fora do escopo técnico
- <…>

## Histórico de revisões
| Data | Mudança |
|---|---|
| AAAA-MM-DD | Rascunho inicial |
