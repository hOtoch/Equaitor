# Tech-spec 073 — Cliente que quer ver o aparelho e fechar na loja

- **Status:** aprovado em 2026-12-21 · implementada em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-559](https://otochpower.atlassian.net/browse/EQ-559)), 3 ondas
- **Branch:** `task/073-visita-na-loja`

## Resumo da solução
O código passa a reconhecer o pedido de visita e conduz a conversa até ela ficar marcada:
- **Intenção.** O domínio reconhece "quero ver ou fechar na loja" (`quer_ver_na_loja`). Um gancho de entrada marca `estado.visita_pedida`.
- **Objetivo.** Com a visita pedida e ainda não marcada, o decisor dá o passo novo `HORARIO_VISITA` ("Que dia e horário fica bom para você vir à loja?"). Esse passo vence o "serve pra você?" e as pendências da ficha. Depois da visita marcada, o objetivo é só responder o cliente (`NENHUM`).
- **Ferramenta `marcar_visita`.**
  - Valida o dia e a hora com a grade da loja; as regras são as da retirada.
  - Grava `estado.visita`, com o aparelho de interesse = o último oferecido, e põe a data da visita como `data_prevista_compra`.
  - Avisa o vendedor sem transferir.
  - Leva o lead para `com_o_vendedor`.
  - Remarcar e cancelar passam pela mesma ferramenta.
- **Lembrete.** Um cron do worker manda o lembrete de texto fixo, sem LLM, na hora calculada pelo domínio, uma vez só.
- **Equivalentes.** A mesma marca do modelo pedido vem primeiro na ordem.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Visita`, `PeriodoVisita`, `validar_visita`, `momento_do_lembrete`, `texto_do_lembrete`; `quer_ver_na_loja`; `Passo.HORARIO_VISITA` e a regra no decisor; equivalentes da mesma marca primeiro | `domain/visita.py` (novo), `domain/intencoes.py`, `domain/proximo_passo.py`, `domain/catalogo.py` |
| application (agente) | campos do estado; ferramenta `marcar_visita`; fato do kanban; aviso ao vendedor; gancho de entrada; situação do decisor | `agente/estado.py`, `agente/ferramentas/visita.py` (novo), `application/handoff.py`, `application/notificar_vendedor.py`, `agente/turno/visita.py` (novo), `agente/turno/objetivo.py` |
| application + adapters + infra | caso de uso do lembrete, porta e adaptador SQL, cron do worker | `application/lembrete_visita.py` (novo), `adapters/outbound/db/lembretes_visita.py` (novo), `infra/worker.py`, montagem do container |
| eval | caso de próximo turno da conversa de 2026-12-21 | `evals/passo/casos/visita_na_loja_t4.json` |

Sem migration: a visita fica em `estado.visita`, dentro de `fichas.dados` (jsonb). O cron segue o padrão do recontato, que já lê o estado do lead.

## Contratos
Criados na onda 1 (domínio) e na onda 2 (estado). As ondas seguintes só consomem.
```python
# T1 — domain/visita.py
class PeriodoVisita(StrEnum):
    MANHA = "manha"; TARDE = "tarde"; NOITE = "noite"

@dataclass(frozen=True)
class Visita:
    data: date
    hora: time | None = None
    periodo: PeriodoVisita | None = None
    aparelho: str | None = None   # rotulo do aparelho de interesse ("iPhone 17 Pro 256GB Cosmic Orange (novo)")
    sku: str | None = None

@dataclass(frozen=True)
class RecusaVisita:
    motivo: str                   # "loja_fechada" | "fora_do_horario" | "passado" | "longe_demais"
    sugestao: str                 # texto com o horario de funcionamento do dia/semana

def validar_visita(visita: Visita, agora: datetime, grade: GradeLoja | None) -> Visita | RecusaVisita: ...
    # mesmas regras de validar_retirada (domain/retirada.py): passado, loja fechada, fora do horario,
    # mais de 30 dias; sem grade -> aceita (nao valida); periodo -> valida so o dia aberto
def momento_do_lembrete(visita: Visita, horario_ia: HorarioIA | None) -> datetime | None: ...
    # hora: 2h antes; visita antes das 11h -> 9h do dia; periodo -> inicio (manha 9h, tarde 13h, noite 18h);
    # so o dia -> 9h; fora do horario da IA -> abertura da IA se ainda antes da visita; senao None
def texto_do_lembrete(nome: str | None, visita: Visita, endereco: str | None) -> str: ...

# T1 — domain/intencoes.py
def quer_ver_na_loja(fala: str) -> bool: ...
    # "ver/olhar pessoalmente", "dar uma olhada", "ir ai ver", "passar ai", "fechar na loja",
    # "prefiro pessoalmente", "posso ir ai"; nao pega "que horas abre?" (FAQ) nem retirada do pedido

# T1 — domain/proximo_passo.py
Passo.HORARIO_VISITA  # pergunta: "Que dia e horário fica bom para você vir à loja?";
                      # com o dia ja dito: "Que horas fica bom para você?"
# Situacao ganha: visita_pedida: bool, visita_marcada: bool, dia_da_visita_dito: bool,
#                 hora_visita_perguntada: bool
# regra (depois de NENHUM/VALOR_CONCORRENTE, antes do ultimo candidato): visita_pedida e nao
# pedido_confirmado -> visita_marcada ? NENHUM : (hora_visita_perguntada e dia dito ? NENHUM : HORARIO_VISITA)
```
- **Estado (T2, `agente/estado.py`, com `para_dict`/`de_dict`; estado antigo → padrão):**
  - `visita_pedida: bool = False`;
  - `hora_visita_perguntada: bool = False`;
  - `visita: dict | None = None`, no formato `{"data": ISO, "hora": "HH:MM"|None, "periodo": str|None, "aparelho": str|None, "sku": str|None, "lembrete_em": ISO datetime|None, "lembrete_enviado": bool, "cancelada": bool}`;
  - `fatos_do_lead` conta uma visita marcada e não cancelada como `handoff_realizado`, o que leva o lead a `com_o_vendedor` (a etapa nunca regride).
- **Ferramenta `marcar_visita` (T2).**
  - Entrada: `data` (ISO), `hora` (HH:MM ou null), `periodo` (manha/tarde/noite ou null), `cancelar` (bool).
  - Prova: a fala do turno cita o dia, a hora ou o período, ou o cancelamento. Sem prova, recusa com `RecusaDeNegocio`, como em `registrar_compra`.
  - Recusa de `validar_visita`: devolve `status: recusada`, `sugestao` e não grava.
  - Sem hora e sem período, com `hora_visita_perguntada` falso: devolve `status: falta_hora`, marca `hora_visita_perguntada` e não grava.
  - Visita gravada:
    - `status: marcada`, com o endereço e o horário;
    - `ficha.data_prevista_compra = data`;
    - aparelho de interesse = o SKU confirmado, senão `estado.ultimo_mostrado` (o último aparelho que uma ferramenta mostrou, sem valer como escolha), senão o modelo da ficha;
    - evento `visita_marcada`;
    - aviso ao vendedor sem transferir, com o motivo novo `visita_marcada` em `handoff.py` e o texto "Cliente vai à loja ver o <aparelho> em dd/mm às hh:mm" em `notificar_vendedor.py`.
  - Remarcar ou cancelar: o mesmo caminho, com o evento `visita_remarcada` ou `visita_cancelada` e um novo aviso. O lembrete é recalculado ou cancelado.
- **Lembrete (T4).**
  - Porta `RepositorioLembretesVisita.devidos(agora) -> list[LembreteDevido]` (loja_id, lead_id, conversa_id, nome, visita, endereço) e `marcar_enviado(...)`.
  - O cron, a cada minuto, manda `texto_do_lembrete` pelo canal da conversa, grava a mensagem como da IA e marca `lembrete_enviado`.
  - Pula o lead que desistiu, pediu para parar ou está com a IA desligada.

## Dados e migrations
Nenhuma migration. `estado.visita` vive em `fichas.dados` (jsonb versionado); estado antigo sem a chave vale "sem visita". A consulta do cron filtra `dados->'visita'` não nula, não cancelada, não enviada e com `lembrete_em <= agora`.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "queria dar uma olhada nele pessoalmente, consigo ir aí amanhã" → objetivo `HORARIO_VISITA`, sem "serve pra você?" (caso de 2026-12-21) | `tests/unit/application/agente/test_visita_no_turno.py::test_quer_ver_pessoalmente_vira_horario_da_visita` + `evals/passo/casos/visita_na_loja_t4.json` | unit + eval fake |
| "amanhã às 15" → visita marcada, aviso ao vendedor, `com_o_vendedor`, lembrete às 13h | `tests/unit/application/agente/test_marcar_visita.py::test_marca_visita_avisa_e_move_o_lead` | unit |
| Fora do horário ou dia fechado → não marca; volta o horário | `tests/unit/domain/test_visita.py::test_validar_*`, `test_marcar_visita.py::test_fora_do_horario_recusa` | unit |
| Só o dia ou o período → pergunta a hora uma vez; depois marca com o dia ou o período | `test_marcar_visita.py::test_sem_hora_pergunta_uma_vez` | unit |
| Remarcar ou desmarcar → atualiza, novo aviso, lembrete acompanha | `test_marcar_visita.py::test_remarcar_*`, `::test_cancelar_*` | unit |
| Lembrete na hora, uma vez, com horário e endereço; não sai para quem desistiu | `tests/unit/application/test_lembrete_visita.py`, `tests/integration/test_lembretes_visita_sql.py` | unit + integration |
| Momento do lembrete (2h antes, antes das 11h → 9h, período, horário da IA) | `tests/unit/domain/test_visita.py::test_momento_do_lembrete_*` | unit |
| Dia da visita vale como data da compra (o preço sai) | `test_marcar_visita.py::test_data_da_visita_vira_data_da_compra` | unit |
| Mesma marca primeiro nos equivalentes | `tests/unit/domain/test_catalogo.py::test_equivalentes_mesma_marca_primeiro` | unit |
| Intenção reconhecida sem falso positivo | `tests/unit/domain/test_intencoes_visita.py` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio da visita, intenção, passo do decisor e equivalentes | 1 | — | `backend/app/domain/visita.py` (novo), `backend/app/domain/intencoes.py`, `backend/app/domain/proximo_passo.py`, `backend/app/domain/catalogo.py` e testes em `backend/tests/unit/domain/` (`test_visita.py`, `test_intencoes_visita.py`, `test_catalogo.py`, testes do `proximo_passo`) | [EQ-560](https://otochpower.atlassian.net/browse/EQ-560) |
| T2 | Estado, ferramenta `marcar_visita`, aviso ao vendedor e kanban | 2 | T1 | `backend/app/application/agente/estado.py`, `backend/app/application/agente/ferramentas/visita.py` (novo) e o registro no pacote de ferramentas (`ferramentas/__init__.py` ou equivalente, `snapshot_definicoes.json`), `backend/app/application/handoff.py`, `backend/app/application/notificar_vendedor.py`, `backend/tests/unit/application/agente/test_marcar_visita.py` | [EQ-561](https://otochpower.atlassian.net/browse/EQ-561) |
| T3 | Gancho de entrada, situação do decisor e caso do eval | 3 | T2 | `backend/app/application/agente/turno/visita.py` (novo) e o registro dos ganchos, `backend/app/application/agente/turno/objetivo.py`, `backend/app/application/agente/prompt.py` (só se faltar uma linha sobre a visita), `backend/tests/unit/application/agente/test_visita_no_turno.py`, `backend/evals/passo/casos/visita_na_loja_t4.json` | [EQ-562](https://otochpower.atlassian.net/browse/EQ-562) |
| T4 | Lembrete da visita (caso de uso, SQL e cron) | 3 | T2 | `backend/app/application/lembrete_visita.py` (novo), `backend/app/adapters/outbound/sql/lembretes_visita.py` (novo), `backend/app/infra/worker.py`, a montagem do container/worker, `backend/tests/unit/application/test_lembrete_visita.py`, `backend/tests/integration/test_lembretes_visita_sql.py` | [EQ-563](https://otochpower.atlassian.net/browse/EQ-563) |

**Arquivos compartilhados e dono por onda:** sem `pyproject.toml`, migration ou `openapi.json`. `snapshot_definicoes.json` (definições das ferramentas) é da T2. T3 e T4 não mexem em `estado.py`: se precisarem de campo novo, avisam o orquestrador.

## Riscos e decisões
- **Falso positivo da intenção** ("vou aí retirar" do pedido confirmado; "que horas abre?"). Mitigação: com o pedido confirmado vale a retirada, e a pergunta de horário continua no FAQ. A lista de frases tem teste de controle negativo.
- **A IA não chamar `marcar_visita`.** O objetivo e a frase do passo conduzem, e a ferramenta tem descrição curta. O caso do eval mede. Se faltar, o código não marca nada sozinho: o dono decidiu que o registro é da ferramenta, para ter prova.
- **Lembrete de texto fixo, sem LLM** — motivo: custo zero e previsível. O texto usa o nome, o horário e o endereço.
- **Sem tabela nova** — motivo: o padrão do recontato já lê o estado do lead. Uma tabela fica para quando o painel mostrar as visitas (fora do escopo).
- **Lead em "com o vendedor" ao marcar** — decisão do dono. O remarketing para porque só roda nas etapas iniciais, e a IA continua respondendo o cliente.
- **Mesma marca primeiro** — decisão do dono. Muda só a chave de ordenação de `equivalentes`; dentro da mesma marca, a regra continua a de hoje (ano mais próximo, depois o preço).

## Fora do escopo técnico
- Visita no painel (card ou detalhe), reserva de estoque, lembrete ao vendedor, confirmação de comparecimento.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
| 2026-12-21 | Implementação: o texto do aviso ao vendedor ficou em `handoff.py` (`texto_do_aviso_da_visita`; `notificar_vendedor.py` importa o `handoff.py`); a ferramenta marca `aviso_pendente` e o fim da rodada avisa (`_avisar_da_visita`), com nova tentativa na rodada seguinte só se o resumo ou o banco falharem; falha do envio ao vendedor segue a regra dos outros avisos; `marcar_enviado(loja_id, lead_id, visita) -> bool` só grava se a visita lida ainda é a mesma, e a visita é marcada como lembrada antes do envio; o adaptador ficou em `adapters/outbound/db/`; o candidato `HORARIO_VISITA` da ferramenta (`falta_hora`/`recusada`) vence na rodada e a pergunta da visita é obrigatória no turno do pedido. Correção de integração (`fix(agente): lacunas da visita à loja`): lembrete que já passou ou visita com hora a menos de 30 min não é agendado; `falta_hora` vale também para o período e grava o dia em `data_prevista_compra`; a resposta ao pedido da hora vale como prova e marca com o dia ou o período; desistir antes de marcar limpa o pedido; negação ("não vou poder ir aí") não é pedido de visita; visita passada vira `encerrada` e deixa de segurar o objetivo. Fora: barrar o lembrete de quem desistiu da compra (sem campo de desistência; EQ-564) |
| 2026-12-21 | 3ª correção de integração: `estado.ultimo_mostrado` guarda o último aparelho mostrado (opção única, item confirmado, recomendação, upgrade), mesmo sem prova do modelo e sem valer como escolha; a visita leva esse aparelho (caso real: "nem o 17?" não provava o "iPhone 17 Pro" e a oferta não era gravada). Se o cliente passa a falar de outro modelo e nenhuma ferramenta mostra um aparelho concreto, a visita segue com o último mostrado |
| 2026-12-21 | Revisão 1 do PR #511: "comprar/fechar" só é pedido de visita com lugar/presença ligado ao verbo (sem "aí" solto); o pedido de visita se desfaz depois de dois turnos seguidos que mudam de assunto sem pergunta — perguntas de preço, parcelas, troca ou estoque mantêm o pedido (PRD: a IA responde e volta a combinar a visita) |
