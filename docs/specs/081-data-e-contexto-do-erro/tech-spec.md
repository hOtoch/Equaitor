# Tech-spec 081 — Data das conversas e "Ver conversa" no erro apontado

- **Status:** aprovado em 2026-12-25
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-631; 3 subtarefas, em 2 ondas)
- **Branch:** `task/081-data-e-contexto-do-erro`

## Resumo da solução
- **Data e filtro:** só no painel. `GET /lojas/{id}/leads` já devolve todas as conversas com `criado_em`, e o filtro de vendedor já roda no navegador; o de período segue o mesmo caminho. O período fica no endereço (`?periodo=`), então vale nas duas visões.
- **Ver conversa:** o painel abre conversas por `lead_id`, mas o apontamento só traz `conversa_id`. A API passa a devolver `lead_id`, e o botão monta `/conversas?lead=<lead>&mensagem=<mensagem>`.
- Nada muda na conversa da IA. Sem migration e sem dependência nova.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| application | `Apontamento.lead_id` | `backend/app/application/apontamentos.py` |
| adapters | `lead_id` por join externo com `conversas`; campo nos dois schemas | `backend/app/adapters/outbound/db/apontamentos.py`, `backend/app/adapters/inbound/http/schemas_apontamentos.py` |
| frontend, regras puras | Período (dias de Brasília) e endereço de Conversas | `frontend/src/lib/{periodo,endereco-conversas}.ts` |
| frontend, design system | `FiltroDatas` (atalhos + de/até) | `frontend/src/components/ui/filtro-datas.tsx` |
| frontend, telas | Data de início, filtro, botão, destaque e aviso do Simulador | `frontend/src/features/{conversas,inbox,kanban,apontamentos,apontamentos-admin}/` |

## Contratos
```python
# application/apontamentos.py
class Apontamento:
    ...
    lead_id: UUID | None = None   # None = conversa apagada
```
- `GET /lojas/{loja_id}/apontamentos` e `GET /admin/apontamentos`: cada item ganha `lead_id: uuid | null`. Criar e editar devolvem o mesmo schema, também preenchido. Autorização e anonimização não mudam.

```ts
// lib/periodo.ts
type Periodo =
  | { tipo: "todas" } | { tipo: "hoje" } | { tipo: "7d" } | { tipo: "30d" }
  | { tipo: "datas"; de: string | null; ate: string | null }   // AAAA-MM-DD
diaDeBrasilia(iso: string): string
noPeriodo(iso: string, periodo: Periodo, agora: Date): boolean
lerPeriodo(params: URLSearchParams): Periodo                    // valor inválido = todas
formatarInicio(iso: string, agora: Date, comHora?: boolean): string

// lib/endereco-conversas.ts
enderecoConversas(o: { visao?; lead?; mensagem?; periodo? }): string
```
- **Endereço:** `/conversas?visao=quadro|lista&periodo=hoje|7d|30d|datas&de=&ate=&lead=&mensagem=`. Os links atuais (`?lead=`, `?visao=`) continuam valendo.
- `mensagem` só vale com `lead` e sai do endereço ao escolher outra conversa ou fechar.

## Comportamentos que exigem cuidado
- **Posição da conversa:** hoje toda atualização rola para o fim. Com `mensagem` no endereço, a tela rola uma vez até ela e não volta ao fim nas atualizações seguintes. A resposta que a própria pessoa envia dali leva ao fim, para ela ver que saiu. Mensagem que não existe mais: vai para o fim, como hoje.
- **Relógio:** `Hoje` depende da hora atual, e o prerender do Next não pode lê-la. `useAgora` sai do kanban para `lib/use-agora.ts` e serve às duas visões; à meia-noite o filtro se atualiza sozinho.
- **Admin:** o botão chama `escolherLoja(loja_id)` e depois navega, como a tela Lojas já faz.
- **Simulador:** reconhecido pelo canal da conversa (`webchat`), a mesma regra do servidor. A tela mostra o aviso e esconde responder, assumir, devolver e resetar. "Apontar erro" continua disponível: ele não mexe na conversa. A lista e o quadro já deixam essas conversas de fora no servidor.
- **Filtro de vendedor:** cada visão mantém o seu, como hoje (a Lista lembra a escolha; o Quadro volta a "Todos" ao trocar de visão). O que passa de uma visão à outra é o período.

## Dados e migrations
Nenhuma. `apontamentos.conversa_id` vira nulo quando a conversa é apagada (`ON DELETE SET NULL`), e aí `lead_id` também vem nulo. A data de início é `leads.criado_em`, já devolvida em `CardLead`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Data de início na Lista, no Quadro e na conversa | `lista-conversas.test.tsx`, `kanban/kanban-board.test.tsx`, `inbox/conversa.test.tsx` | componente |
| Hoje, 7 dias e 30 dias nas duas visões | `lib/periodo.test.ts` (exemplos do PRD), `conversas/conversas.test.tsx` | unit / componente |
| De 10/12 até 12/12, horário de Brasília | `lib/periodo.test.ts` (23h30, limites, só um lado) | unit |
| "De" depois de "até" avisa e não muda o filtro | `components/ui/filtro-datas.test.tsx` | componente |
| Período continua ao trocar de visão e ao abrir e fechar, somado ao vendedor | `conversas/conversas.test.tsx`, `inbox/inbox-da-pagina.test.tsx`, `inbox/inbox.test.tsx` | componente |
| Botão na fila do admin entra na loja e abre na mensagem, só leitura | `apontamentos-admin/__tests__/fila.test.tsx`, `inbox/conversa.test.tsx` | componente |
| Botão na tela da loja | `apontamentos/erros-apontados.test.tsx` | componente |
| Mensagem destacada; atualização não rola para o fim | `inbox/conversa.test.tsx` | componente |
| Erro do Simulador: aviso e só leitura | `inbox/conversa.test.tsx`, `inbox/painel-ficha.test.tsx` | componente |
| Conversa apagada | `test_apontamentos_sql.py`, `test_apontamentos_api.py`, `test_apontamentos_admin_api.py` (`lead_id` nulo); testes das duas telas | integration / componente |

PR com prints das telas (Lista, Quadro, conversa destacada, as duas telas de erros) na seção `## Prova`. Não pede teste `conversa`: a IA não muda.

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | API devolve o `lead_id` do erro apontado | 1 | — | `backend/app/application/apontamentos.py`, `backend/app/adapters/outbound/db/apontamentos.py`, `backend/app/adapters/inbound/http/schemas_apontamentos.py`, testes de apontamentos do backend, `frontend/src/lib/api/{openapi.json,schema.d.ts}`, `frontend/src/features/{apontamentos,apontamentos-admin}/fixtures.ts` | EQ-632 |
| T2 | Data de início e filtro de período em Conversas | 1 | — | `frontend/src/lib/{periodo,endereco-conversas,use-agora}.ts`, `frontend/src/components/ui/filtro-datas.tsx`, `frontend/src/app/design/vitrine.tsx`, `frontend/src/features/{conversas,inbox,kanban}/`, `DESIGN.md` e testes | EQ-633 |
| T3 | Botão "Ver conversa" e mensagem destacada | 2 | T1, T2 | `frontend/src/features/{apontamentos,apontamentos-admin}/`, `frontend/src/features/inbox/{conversa,inbox,inbox-da-pagina,painel-ficha}.tsx`, `frontend/src/features/conversas/conversas.tsx`, `frontend/src/components/ui/message-bubble.tsx`, `DESIGN.md` e testes | EQ-634 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: ninguém · migrations: ninguém · `openapi.json` + cliente TS: T1

## Riscos e decisões
- Filtro no navegador, não na API — motivo: a lista inteira já é carregada e o tempo real depende dela. Se o volume por loja crescer a ponto de pedir paginação, período e vendedor vão juntos para o servidor.
- Período no endereço, sem guardar no navegador — motivo: o PRD pede que o menu abra em Todas.
- O bloqueio de responder na conversa do Simulador é só da tela; as rotas do servidor ficam como estão, porque a conversa é de teste e não chega a nenhum cliente.

## Fora do escopo técnico
- Parâmetros de data em `GET /leads`.
- Unificar o filtro de vendedor das duas visões.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-25 | Rascunho inicial |
| 2026-12-25 | Aprovada pelo dono |
| 2026-12-25 | Na implementação: a resposta enviada pela própria pessoa rola ao fim; a EQ-634 também mexe em `conversas.tsx` (preserva `mensagem` ao trocar o período) e no `MessageBubble` (destaque) |
| 2026-12-26 | Depois da entrega (EQ-639): a data digitada só vale ao sair do campo, com Enter ou após 1 s de pausa; antes, cada tecla aplicava um dia intermediário |
