# Horário de atendimento da IA

> Código: `backend/app/domain/horario_ia.py`, `backend/app/application/{horario_ia,aviso_fora_do_horario,retomada_horario}.py`, `backend/app/application/onboarding/guarda.py` (a trava; também em [onboarding.md](onboarding.md)), `backend/app/adapters/outbound/db/{horario_ia,horario_ia_eventos,retomada_horario}.py`, `backend/app/adapters/inbound/http/{horario_ia,schemas_horario_ia}.py`, `backend/migrations/versions/0025_horario_ia.py`, `frontend/src/features/configuracoes/{horario-ia,horario-ia-cartao,use-config-horario-ia}.ts(x)`

## Visão geral (para quem não é técnico)

Até aqui a IA respondia a qualquer hora: o cliente escrevia às 23h e ela atendia. Algumas lojas não querem isso (preferem que o cliente espere o vendedor, ou não querem a IA falando de madrugada). Agora o dono escolhe, em **Ajustes > bloco Horário da IA** (abre um painel lateral; o bloco da grade mostra "24h" ou "Horário próprio"), entre:

- **IA atende 24h** (o padrão, como sempre foi; toda loja existente continua assim);
- **Horário próprio**: uma faixa por dia da semana (ex.: segunda a sexta das 9h às 18h, sábado das 9h às 13h, domingo fechado).

Analogia: é o **cartaz na porta** da loja. Fora do horário a IA "fecha a porta": não responde o cliente. Mas a loja não fica no escuro:

1. **O vendedor é avisado.** Na primeira mensagem do cliente depois do fechamento, o vendedor recebe um aviso no WhatsApp ("Cliente escreveu com a IA fora do horário. A IA responde quando o horário abrir; assuma pelo painel se quiser atender antes."). O aviso **não transfere** a conversa e não gasta LLM, e sai **uma vez por período fechado** (o fim de semana inteiro conta como um período).
2. **A IA responde quando abre.** No minuto em que o horário abre, a IA retoma as conversas que ficaram sem resposta e **começa com um pedido de desculpa curto pela demora**. Só retoma o que o cliente escreveu há no máximo 72 horas e que ninguém respondeu (se o vendedor respondeu no meio do caminho, a IA não entra).

O que **não** muda: o **Simulador** do painel continua respondendo a qualquer hora (a loja testa sem esperar a abertura); os **comandos do cliente** (`/reset`, `/ia`, só para testes) seguem a regra da liberação; conversas que já estão com o **vendedor** não são tocadas (a IA não calada nem avisa nada ali).

Quem pode mexer: qualquer login da loja lê e salva; o admin geral também altera pela API (`loja_autorizada_admin_altera`), mas a tela o mostra só para leitura (`usePodeAgir`).

## Responsabilidades

- Guardar o horário por loja (uma linha por loja com horário próprio; **sem linha = 24h**) e validá-lo por código puro (7 dias, ao menos um aberto, fim depois do início).
- Dar a decisão "a IA atende agora?" a **todos** os que respondem sozinhos, por um ponto só: a `GuardaLiberacao` devolve a situação (`atende`, `nao_liberada`, `fora_do_horario`). Turno, vigia, varredura de mensagens sem resposta e retorno da IA ficam calados fora do horário **sem código novo**; o follow-up tem a mesma checagem em `loja_liberada`.
- No turno calado: consumir a mensagem, gravar o evento `ia_fora_do_horario` e avisar o vendedor (sem transferir, sem LLM, uma vez por período).
- Retomar, na abertura, as conversas caladas (cron a cada minuto).
- Painel "Horário da IA" em Ajustes (`HorarioIaPainel`, aberto pelo bloco da grade; spec 041 trocou o cartão por bloco + painel, o resumo do bloco vem de `resumoHorario`).
- **Não faz:** feriados, várias faixas por dia, faixa que passa da meia-noite, fuso por loja (tudo UTC−3), aviso ao cliente ("estamos fechados") nem horário por vendedor.

## Arquivos (arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/horario_ia.py` | `FaixaIa`, `HorarioIa` (valida no `__post_init__`; `dias=None` = 24h; `vinte_e_quatro_horas()`), `HorarioIaInvalido(campo, mensagem)`, `SituacaoIa`, `ia_no_horario`, `inicio_do_fechamento`, `RETOMADA_MAXIMA` (72 h), `EVENTO_FORA_DO_HORARIO`, `EVENTO_RETOMOU_HORARIO` |
| `backend/app/application/horario_ia.py` | Porta `RepositorioHorarioIa` (`obter`, `salvar`), `EntradaDia`/`EntradaHorarioIa`, `ConfigurarHorarioIa` (`obter`, `atualizar`; erro de domínio vira `ErrosDeValidacao`, ou seja, 422 por campo) |
| `backend/app/application/aviso_fora_do_horario.py` | Porta `LeituraAvisoForaDoHorario.ja_avisou_desde(loja_id, lead_id, desde)` |
| `backend/app/application/onboarding/guarda.py` | `GuardaLiberacao.situacao_ia`, `ia_atende` (= `situacao_ia is ATENDE`), `ia_liberada` (liberação e pausa do dono, sem o horário; para os comandos), `loja_liberada` (follow-up: liberada, sem pausa e no horário), `inicio_do_fechamento` (em UTC) |
| `backend/app/application/agente/processar_conversa.py` | `_processar` usa `situacao_ia`; `_calar_fora_do_horario` grava o evento e `_avisar_fora_do_horario` avisa |
| `backend/app/application/handoff.py` | `MOTIVO_IA_FORA_DO_HORARIO`, o texto do aviso e o parâmetro `observacoes_llm=False` de `avisar_sem_transferir` (só o resumo estruturado, sem LLM) |
| `backend/app/application/retomada_horario.py` | `RetomarAposHorario` (uma rodada do cron), `CandidataRetomada`, portas `LeituraRetomada`, `GuardaHorario`, `LeitorConversa`, `GravadorTranscricao`, `INSTRUCAO_RETOMADA`, `LIMITE_POR_RODADA` (20) |
| `backend/app/application/entrada/comandos.py` | O pré-processador dos comandos do cliente passou de `ia_atende` para `ia_liberada` (ignoram o horário) |
| `backend/app/application/varredura_sem_resposta.py` | Só a docstring: a consulta ignora a conversa pendente de retomada |
| `backend/app/adapters/outbound/db/models.py` | `HorarioIaRow` |
| `backend/app/adapters/outbound/db/horario_ia.py` | `RepositorioHorarioIaSql` (24h apaga a linha; `proprio` faz upsert) |
| `backend/app/adapters/outbound/db/horario_ia_eventos.py` | `LeituraAvisoForaDoHorarioSql.ja_avisou_desde` (evento `ia_fora_do_horario` com `avisou=true` e `criado_em >= desde`) |
| `backend/app/adapters/outbound/db/retomada_horario.py` | `LeituraRetomadaSql.candidatas` (uma CTE), `CONDICAO_PENDENTE_NA_VARREDURA` e `PARAMETROS_EVENTOS` (a mesma regra, reusada pela varredura) |
| `backend/app/adapters/outbound/db/varredura.py` | `AND NOT <pendente de retomada>` na consulta da varredura |
| `backend/app/adapters/inbound/http/horario_ia.py` | Router `GET/PUT /lojas/{loja_id}/config/horario-ia` |
| `backend/app/adapters/inbound/http/schemas_horario_ia.py` | `HorarioIaSchema` (`modo`, `dias`) e `DiaHorarioIaSchema` (`aberto`, `inicio`, `fim`; horas serializadas como `HH:MM`) |
| `backend/app/infra/composicao.py` | `montar_guarda` passa o `RepositorioHorarioIaSql`; `avisos_fora_do_horario=` no `montar_processar_conversa`; `criar_retomada_horario` |
| `backend/app/infra/worker.py` | `retomada_horario_cron` (a cada minuto) |
| `backend/app/infra/dependencias.py`, `backend/app/main.py` | `get_configurar_horario_ia` e o `horario_ia_router` (24º router) |
| `backend/migrations/versions/0025_horario_ia.py` | Cria `horario_ia` |
| `frontend/src/features/configuracoes/horario-ia.ts` | Tipos, `DIAS_SEMANA`, conversão corpo ⇄ formulário, `validarForm` (as mesmas regras do backend) e `distribuirErros` (422 por campo) |
| `frontend/src/features/configuracoes/use-config-horario-ia.ts` | Hook: carrega o último salvo e salva o corpo completo |
| `frontend/src/features/configuracoes/horario-ia-cartao.tsx` | Cartão `HorarioIa` (grupo "IA atende 24h"/"Horário próprio"; desde a spec 053 a lista dos 7 dias é a `GradeSemanal` do design system, compartilhada com o [Horário da loja](config-loja.md#horário-da-loja-em-grade-spec-053)) |
| `frontend/src/lib/api/{openapi.json,schema.d.ts}` | Gerados (não documentar linha a linha) |

## Entidades

Uma tabela nova, `horario_ia` (uma linha por loja com horário próprio): detalhes em [../database.md](../database.md) (seção 3.24). Sem coluna nova em tabela existente. Os dois eventos novos moram em `eventos` (por lead): `ia_fora_do_horario` (payload `{"avisou": bool}`) e `ia_retomou_horario` (payload `{}`).

## Rotas

| Método e rota | Quem | O que faz |
|---|---|---|
| `GET /lojas/{loja_id}/config/horario-ia` | login da loja ou admin | Devolve `{"modo": "24h" \| "proprio", "dias": [...]}`. Em 24h, `dias` traz uma grade **de exemplo** (segunda a sexta 09:00–18:00, fim de semana fechado) para a tela começar a editar |
| `PUT /lojas/{loja_id}/config/horario-ia` | login da loja ou admin geral (`loja_autorizada_admin_altera`; está em `ESCRITAS_DO_ADMIN` de `test_rotas_protegidas.py`) | Corpo completo: `modo` e 7 `dias` (`aberto`, `inicio`, `fim` em `HH:MM`). `24h` ignora `dias` e apaga a linha. 422 com `campo` (`dias[3].fim`, `dias`, `dias[2].inicio`) e 404 se a loja não existe. Vale na próxima mensagem |

## Fluxos principais

### Quem decide se a IA atende (a `GuardaLiberacao`)

```mermaid
flowchart TD
    A["situacao_ia(loja, canal, contato)"] --> B{"loja existe?"}
    B -- nao --> NL["NAO_LIBERADA"]
    B -- sim --> C{"situacao = LIBERADO<br/>e sem a pausa do dono?"}
    C -- nao --> D{"sessao do simulador?"}
    D -- sim --> AT["ATENDE"]
    D -- nao --> NL
    C -- sim --> E{"dentro do horario<br/>(hora local UTC-3)?"}
    E -- sim --> AT
    E -- nao --> F{"sessao do simulador?"}
    F -- sim --> AT
    F -- nao --> FH["FORA_DO_HORARIO"]
```

Quem pergunta: o turno (`situacao_ia`, para distinguir os dois silêncios), a vigia, a varredura e o retorno da IA (`ia_atende`), o follow-up e o lembrete da visita à loja (spec 073) (`loja_liberada`, ignora o simulador) e os comandos do cliente (`ia_liberada`, ignoram o horário). A ferramenta `marcar_visita` lê o horário por `horario_da_ia` para calcular quando o lembrete sai. Sem repositório de horário injetado (testes antigos, `None`) vale 24h.

### Mensagem fora do horário e retomada na abertura

```mermaid
sequenceDiagram
    participant C as Cliente
    participant T as Turno (ProcessarConversa)
    participant G as GuardaLiberacao
    participant V as Vendedor (WhatsApp)
    participant K as Cron retomada_horario (1/min)
    participant A as Agente (turno normal)
    C->>T: mensagem (fecha o debounce)
    T->>G: situacao_ia
    G-->>T: FORA_DO_HORARIO
    T->>T: marca as entradas como consumidas
    T->>T: ja avisou neste periodo? (evento avisou=true desde inicio_do_fechamento)
    alt ainda nao avisou
        T->>V: aviso sem transferir e sem LLM (motivo ia_fora_do_horario)
    end
    T->>T: grava evento ia_fora_do_horario {avisou}
    Note over K: horario abre
    K->>K: candidatas (evento sem retomada, sem saida, ate 72 h)
    K->>G: situacao_ia (ATENDE?)
    K->>K: trava da conversa, dono ainda e a IA, ainda sem resposta
    K->>K: acrescenta a instrucao "peca desculpa pela demora" na transcricao
    K->>K: rebobina o cursor ate a 1a mensagem sem resposta
    K->>K: grava evento ia_retomou_horario
    K->>A: agenda o turno
    A->>C: desculpa curta + resposta
```

Pontos do turno calado (`ProcessarConversa._processar`):

- Dono vendedor: só consome, **sem evento e sem aviso** (a ordem do código verifica o dono antes de perguntar o horário).
- O aviso nunca derruba o turno: se `avisar_sem_transferir` falha (ou falta `handoff`, `guarda` ou a leitura injetada), o evento sai com `avisou=false` e a próxima mensagem do período tenta de novo.
- "Já avisou?" = `LeituraAvisoForaDoHorarioSql.ja_avisou_desde(loja, lead, GuardaLiberacao.inicio_do_fechamento)`: o início do período fechado é o **fim da última janela** antes de agora (procura até 8 dias para trás), convertido para UTC. Mensagem às 20h de sexta e outra no domingo caem no mesmo período; só uma avisa.
- O turno roda sob a trava da conversa, então duas mensagens simultâneas não avisam duas vezes.

### A retomada (`RetomarAposHorario.executar`)

Candidata (consulta única em `retomada_horario.py`), tudo ao mesmo tempo:

- lead com `dono = 'ia'`;
- a última entrada do cliente (vista só dentro das últimas 72 h) não tem saída (IA ou vendedor) depois dela (o aviso de espera do vigia não conta como saída);
- existe `ia_fora_do_horario` depois da última saída e **sem** `ia_retomou_horario` depois dele;
- a primeira entrada sem resposta tem no máximo 72 h.

Ordem: a mais antiga primeiro, no máximo **20 por rodada** (segunda às 9h com 80 conversas calaram: 4 minutos). Para cada uma: pergunta à guarda se agora atende (ainda fechada ou não liberada: fica para o minuto seguinte e a loja sai das leituras seguintes da rodada), pega a **trava** da conversa (ocupada: fica para o seguinte), reconfere dono e pendência dentro da trava e só então escreve (transcrição, cursor, evento) e agenda. Falha em uma conversa só vira log. A rodada lê até 5 páginas (`PAGINAS_POR_RODADA`), tirando da leitura seguinte as lojas que não atendem e as conversas já vistas: uma loja fechada ou suspensa não ocupa o lote das outras. **Não usa** `RecuperarTurno.apos_falha` (retomar não é falha e não conta no limite).

A candidata depende do **evento**, não do horário configurado: se a loja mudar a janela (ou voltar a 24h) no meio do período fechado, o que foi calado é retomado no minuto seguinte; a configuração atual só decide se a IA atende agora.

A **varredura de mensagens sem resposta** (spec 031) ignora a conversa pendente de retomada (mesmo critério em SQL), para que a mensagem calada pelo horário não vire `turno_falhou` na abertura.

## Integração com outros módulos

```mermaid
graph TD
    PAINEL["Painel: card Horario da IA"] -->|"GET/PUT config/horario-ia"| API["router horario_ia"]
    API --> CASO["ConfigurarHorarioIa"]
    CASO --> REPO["RepositorioHorarioIaSql (horario_ia)"]
    GUARDA["GuardaLiberacao"] --> REPO
    GUARDA --> DOM["domain/horario_ia.py"]
    TURNO["ProcessarConversa"] --> GUARDA
    VIGIA["vigia, varredura, retorno da IA"] --> GUARDA
    FOLLOW["follow-up"] --> GUARDA
    TURNO -->|"evento + aviso sem transferir"| HANDOFF["CasosHandoff.avisar_sem_transferir"]
    CRON["cron retomada_horario"] --> RET["RetomarAposHorario"]
    RET --> GUARDA
    RET --> FILA["AgendadorArq + TravaRedis"]
    RET --> TURNO
```

- [onboarding.md](onboarding.md): a `GuardaLiberacao` mora lá e agora também decide o horário.
- [atendimento-handoff.md](atendimento-handoff.md): aviso sem transferir (novo motivo), varredura, retorno da IA e follow-up calados fora do horário.
- [agente.md](agente.md): o turno que decide calar; a retomada reusa o turno normal e só acrescenta uma instrução de sistema.
- [simulador.md](simulador.md): o simulador ignora o horário.
- [../painel.md](../painel.md) e [frontend.md](frontend.md): o painel em Ajustes.

## Configuração

Não há variável de ambiente nova. A constante `RETOMADA_MAXIMA` (72 h), o lote (`LIMITE_POR_RODADA` = 20), o TTL da trava (`TRAVA_TTL_S` = 120 s) e o fuso (`_FUSO_LOJA` = UTC−3, em `guarda.py`) são constantes de código. O cron `retomada_horario` roda a cada minuto, `unique=True`, `run_at_startup=False`, `timeout=240`.

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_horario_ia.py` | Validação (7 dias, ao menos um aberto, início antes do fim, campo do erro), início inclusivo e fim exclusivo, virada de dia, domingo fechado, `inicio_do_fechamento` (até 8 dias) |
| `backend/tests/unit/application/onboarding/test_guarda_horario.py` | Dentro/fora, 24h, sem repositório, não liberada antes do horário, simulador, comandos, `inicio_do_fechamento` em UTC |
| `backend/tests/unit/application/agente/test_processar_conversa_horario.py` | Turno calado: evento, aviso uma vez por período, falha no aviso não fatal, dentro do horário responde, dono vendedor sem evento |
| `backend/tests/unit/application/test_followup_horario.py`, `test_vigia.py`, `test_retorno_ia.py`, `test_varredura_sem_resposta.py` | Follow-up, vigia, retorno da IA e varredura calados fora do horário (casos novos) |
| `backend/tests/unit/application/test_retomada_horario.py` | Retomada: uma vez, desculpa, limite do lote, ainda fechada, 72 h, equipe respondeu, vendedor assumiu, trava, falha isolada, sem `apos_falha` |
| `backend/tests/unit/application/apoio_horario_ia.py` | Apoio (fakes) dos testes de horário |
| `backend/tests/unit/infra/test_worker_retomada_horario.py` | Cron registrado, único, a cada minuto; hook do `ctx` |
| `backend/tests/unit/application/entrada/test_comandos_entrada.py` | Comandos usam `ia_liberada` |
| `backend/tests/integration/test_horario_ia_api.py` | GET/PUT, 24h apaga a linha, 422 por campo, 404 |
| `backend/tests/integration/test_horario_ia_eventos_sql.py` | `ja_avisou_desde` (período, `avisou=false`, outro lead/tipo) |
| `backend/tests/integration/test_retomada_horario_sql.py` | Candidatas no Postgres (todas as regras), lote, varredura que ignora, ponta a ponta |
| `backend/tests/integration/test_banco.py` | Migration 0025 sobe e desce |
| `frontend/src/features/configuracoes/horario-ia.test.ts`, `horario-ia.test.tsx` | Conversão, validação e erros 422 por campo; cartão em 24h e em grade, salvar, somente leitura |

## Pegadinhas e dívidas técnicas

- **Fuso fixo UTC−3.** Como no follow-up e no retorno da IA: loja fora do horário de Brasília tem o horário deslocado; não há fuso por loja.
- **A faixa não passa da meia-noite e o fim é exclusivo.** Quem atende "até 23h59" precisa de `fim = 23:59` (a IA para em 23:59:00); "até 00h" não existe (`inicio < fim` no mesmo dia). Feriados e várias faixas por dia também não existem.
- **A grade que o GET devolve em 24h é um exemplo**, não o que está guardado (9h–18h de segunda a sexta). Quem lê a API crua não deve tomá-la por configuração.
- **Em 24h o `PUT` apaga a linha e perde a grade antiga.** O dono que voltar a "Horário próprio" recomeça do exemplo; a tela manda a última grade salva só para o corpo ser válido.
- **A instrução da retomada fica gravada na transcrição.** `INSTRUCAO_RETOMADA` entra como mensagem `system` na transcrição da conversa e nela permanece nos turnos seguintes (não há limpeza); a IA ainda a vê depois de ter pedido desculpas. O texto pede para "não inventar motivo".
- **A desculpa depende da LLM.** O código só põe a instrução; a frase sai do modelo. Não há teste real (os testes usam LLM falsa e não há caso de passo para ela no eval).
- **O aviso ao vendedor pode se perder.** Falha de envio vira log e `avisou=false`; se o cliente não escrever de novo no período, o vendedor não é avisado (a retomada da abertura ainda responde). Com o WhatsApp da loja desconectado o aviso é perdido, como os demais (ver [atendimento-handoff.md](atendimento-handoff.md)).
- **O "já avisou" é lido a cada mensagem calada.** `ja_avisou_desde` filtra `eventos` por `loja_id`, `lead_id`, `tipo` e `criado_em`; não há índice por `lead_id` (só `ix_eventos_loja_id_criado_em`), então o custo cresce com os eventos da loja no período.
- **A retomada é de 72 h.** Mensagem calada há mais que isso fica sem resposta (é do vendedor ou do follow-up). Fim de semana de 48 h cabe; feriado prolongado de 4 dias, não.
- **Segunda às 9h com muitas conversas leva minutos.** 20 por rodada, uma rodada por minuto, a mais antiga primeiro; a fila do agente ainda limita a concorrência.
- **O retorno da IA para conversas do vendedor continua com as regras dele (até 12 h)**; a retomada desta spec é só das conversas da IA. Fora do horário o retorno fica calado (pela guarda) e volta a valer na abertura.
- **O aviso usa o `NotificarVendedorNoHandoff` com `conversa_com_ia`.** O vendedor é o do lead ou o próximo da distribuição; **distribui** um vendedor ao lead se ele ainda não tinha (grava só `vendedor_id`, sem mudar o dono), e o resumo estruturado é gravado em `eventos` (`handoff_resumo`) a cada aviso (uma vez por período).
- **Divergência spec x código.** A tech-spec 034 previa mexer em `domain/onboarding.py`, `application/followup.py`, `application/notificar_vendedor.py` e `infra/ganchos/comandos.py`; o código só tocou `guarda.py` (o follow-up já consultava `loja_liberada`), `application/entrada/comandos.py` (e não `infra/ganchos/comandos.py`) e `handoff.py` (o parâmetro `observacoes_llm`).
- **Não confundir com o horário da loja (spec 053).** O `horario_ia` diz quando a IA fala; o expediente do lojista é `perfil_loja.horarios` ([config-loja.md](config-loja.md#horário-da-loja-em-grade-spec-053)), que alimenta retirada, "loja aberta agora", o retorno da IA e o ganho fora do horário do Desempenho. A spec manteve os dois separados (ligar um ao outro ficou fora do escopo): uma loja pode ter a IA 24h e o expediente das 9h às 18h, e o "fora do horário" do Desempenho segue o expediente, não o horário da IA.

## Specs relacionadas

- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md): horário de atendimento da IA (M44): tabela `horario_ia` (migration 0025), rota `config/horario-ia`, silêncio pela `GuardaLiberacao`, aviso ao vendedor, retomada na abertura e card em Ajustes ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [041-ajustes-visual](../specs/041-ajustes-visual/prd.md): o cartão vira bloco na grade de Ajustes (estado "24h" ou "Horário próprio") com `HorarioIaPainel` num painel lateral; só frontend, nenhuma rota nem regra muda ([tech-spec](../specs/041-ajustes-visual/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md): a lista dos 7 dias do painel passa a ser o `GradeSemanal` do design system (compartilhado com o Horário da loja); nada muda no `horario_ia` ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md): o lembrete da visita respeita o horário da IA (`horario_da_ia`, `momento_do_lembrete`, `loja_liberada`) ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
