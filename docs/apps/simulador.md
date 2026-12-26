# Simulador e barra de depuração

> Código: `backend/app/application/simulador/`, `backend/app/adapters/inbound/http/{simulador,schemas_simulador}.py` (o router de chat `webchat.py` está em [canais.md](canais.md)), `backend/app/adapters/outbound/db/simulador.py`, `frontend/src/app/simulador/`, `frontend/src/features/simulador/`. A sessão do simulador e a trava da IA antes da liberação estão em [onboarding.md](onboarding.md).

## Visão geral (para quem não é técnico)

O **Simulador** é a tela do painel onde o dono da loja conversa com a IA **como se fosse um cliente**, sem usar o WhatsApp. A conversa gravada é um lead de canal `webchat`, mas desde a spec 057 ela é **conversa de teste**: não aparece no Kanban, em Conversas nem em Hoje, não entra no Desempenho e não aciona vendedor (ver "Conversa de teste fora do painel" abaixo). Antes do M17 existia também um **link público** (`/chat/<loja>`) para um avaliador testar sem login; ele **foi removido**: hoje só quem está logado na loja conversa com a IA pelo navegador.

O que mudou no M17 é a **barra de depuração**, ao lado do chat. Ela mostra, em tempo real, o que a IA fez em cada resposta:

- **Resumo**: custo em dólar da conversa, tokens de entrada e saída, número de rodadas e a etapa do Kanban do lead.
- **Rastro**: uma lista de "rodadas" (cada resposta da IA). A mais recente fica em cima e aberta; as antigas ficam recolhidas. Cada rodada mostra entradas, mudanças de estado, ferramentas chamadas, chamadas ao LLM (cada uma com o "Estado que a IA leu" recolhido, spec 070) e eventos.
- **Ficha**: a mesma ficha de qualificação que o vendedor vê em Conversas.
- **Estado (JSON)**: o estado interno do atendimento, bruto, com botão **Copiar**.

Analogia: o chat é o balcão onde o dono faz o papel do cliente; a barra é o **painel de instrumentos do carro**, que mostra o que o motor (a IA) está fazendo enquanto ele anda. É uma tela **só de leitura**: nada que se faz na barra muda o atendimento.

Em telas largas (a partir do breakpoint `lg`) o chat ocupa ~60% e a barra ~40%, lado a lado. Em telas menores aparece o botão **Depuração**, que abre a mesma barra numa gaveta lateral.

## Responsabilidades

- Abrir a sessão do simulador, autenticada (`POST /lojas/{id}/simulador/sessoes`, ver [onboarding.md](onboarding.md)) e servir o chat web sob `/lojas/{id}/simulador/...` ([canais.md](canais.md)).
- Montar a **depuração** de uma sessão numa resposta só: lead, detalhe da ficha, estado bruto, rastro dos turnos e resumo de custo/tokens.
- Somar custo e tokens no backend (`Decimal`), nunca no navegador.
- No painel: renderizar o chat e a barra, manter a barra em dia quando chega resposta, tratar erro/vazio/gaveta.
- **Não** faz: gravar nada (só leitura), mudar o prompt, nem decidir regra de negócio.

## Arquivos (arquivo → papel)

### Backend

| Arquivo | Papel |
|---|---|
| `backend/app/application/simulador/depuracao.py` | `ResumoRastro`, `resumir_rastro` (função pura), porta `LocalizadorLeadSimulador` + fake em memória, porta `PainelDepuracao`, `Depuracao`, erro `SessaoSimuladorNaoEncontrada`, caso de uso `ConsultarDepuracao` |
| `backend/app/application/simulador/conversa_de_teste.py` | Spec 057: `CANAIS_DE_TESTE` (`{Canal.WEBCHAT}`) e `e_conversa_de_teste(canal)`, a regra única do que é conversa de teste |
| `backend/app/adapters/outbound/db/simulador.py` | `LocalizadorLeadSimuladorSql`: acha o lead da sessão por `(loja_id, canal='webchat', telefone=sessao)`; `CANAL_SIMULADOR = "webchat"` |
| `backend/app/adapters/inbound/http/simulador.py` | Router `/lojas/{loja_id}/simulador`: `POST /sessoes` e `GET /sessoes/{sessao}/depuracao` |
| `backend/app/adapters/inbound/http/schemas_simulador.py` | `DepuracaoSchema` e `ResumoRastroSchema` (reusam `DetalheLeadSchema` e `TurnoRastroSchema`); `custo_usd` trafega como string |
| `backend/app/adapters/inbound/http/erros.py` | Handler de `SessaoSimuladorNaoEncontrada`: 404 com `{"erros":[{"campo":"sessao",...}]}` |
| `backend/app/infra/dependencias.py` | `get_consultar_depuracao` e o adaptador `_PainelDepuracao` (delega o detalhe a `CasosPainel` e o lead cru a `RepositorioPainelSql`) |

### Frontend (detalhes em [frontend.md](frontend.md))

| Arquivo | Papel |
|---|---|
| `frontend/src/app/simulador/page.tsx` | Página: `ChatWeb` + coluna da barra (`lg`) + `Sheet` com a barra (abaixo de `lg`); liga `onSessao` e `onResposta` ao `useDepuracao` |
| `frontend/src/features/simulador/api.ts` | `criarServicoSimulador`/`servicoSimulador` (chat autenticado), `assinarSessao` (SSE com `withCredentials`), `obterDepuracao`, tipo `Depuracao` |
| `frontend/src/features/simulador/chat-web.tsx` | `ChatWeb`: só no modo simulador; props `onSessao` e `onResposta` e, desde a spec 033, `mensagensDaConversa` (vem de `depuracao.dados.detalhe.mensagens`): cada resposta da IA casada com uma mensagem gravada ganha "Apontar erro" (`features/apontamentos/casar-mensagens.ts`; ver [apontamentos.md](apontamentos.md)) |
| `frontend/src/features/simulador/use-depuracao.ts` | Hook: busca a depuração, agenda as buscas depois de cada resposta, descarta respostas fora de ordem |
| `frontend/src/features/simulador/barra-depuracao.tsx` | `BarraDepuracao` (só apresentação): estados vazio/carregando/erro/pronto, resumo e abas Rastro / Ficha / Estado (JSON) |
| `frontend/src/features/simulador/resumo-depuracao.ts` | Formatadores do resumo (`formatarCustoResumo`, `formatarTokensResumo`, `formatarRodadas`) |
| `frontend/src/features/inbox/rastro.tsx` | `CartaoTurno` (exportado): a rodada do rastro; sem a prop `recolhido` é sempre aberta (Conversas), com ela vira botão que abre/fecha |

## Entidades e dados

Nenhuma tabela nem migration nova. A depuração só **lê**:

| De onde | O que |
|---|---|
| `leads` (`canal='webchat'`, `telefone=<sessão>`) | O lead da sessão (o id da sessão do webchat é o `telefone`, ver [../database.md](../database.md)) |
| `fichas.dados` | O estado bruto (`EstadoAtendimento.para_dict()`) e a ficha do detalhe |
| `rastro_turno` | Um turno por rodada, retido por `RASTRO_DIAS` (30 dias; o cron `limpar_rastros` apaga o mais velho) |
| Redis `simulador:<loja>:<sessao>` | Prova de que a sessão é do simulador (ver [onboarding.md](onboarding.md)) |

## Interfaces

### Rota

| Método e rota | Handler | Auth | O que faz |
|---|---|---|---|
| `GET /lojas/{loja_id}/simulador/sessoes/{sessao}/depuracao` | `depuracao` (`http/simulador.py`) | Sessão da loja (`loja_autorizada`) | 200 `DepuracaoSchema`; **404** (`SessaoSimuladorNaoEncontrada`) se a sessão não está registrada no Redis nessa loja |

`DepuracaoSchema`:

| Campo | Tipo | Observação |
|---|---|---|
| `lead_id` | uuid ou nulo | Nulo até a primeira mensagem da sessão (ou se o lead foi apagado) |
| `detalhe` | `DetalheLeadSchema` ou nulo | O mesmo detalhe do Kanban/Conversas (`CasosPainel.detalhe`) |
| `estado` | objeto ou nulo | `EstadoAtendimento` bruto do lead |
| `turnos` | `TurnoRastroSchema[]` | **Mais recente primeiro** (o leitor devolve cronológico; `ConsultarDepuracao` inverte) |
| `resumo` | `ResumoRastroSchema` | `rodadas`, `custo_usd` (string, 6 casas, `ROUND_HALF_UP`), `custo_parcial`, `tokens_entrada`, `tokens_saida` |

As rotas do chat (`POST .../midias`, `POST .../sessoes/{sessao}/mensagens`, `GET .../sessoes/{sessao}/stream`) estão em [canais.md](canais.md); a criação da sessão, em [onboarding.md](onboarding.md).

### Portas

| Porta | Definida em | Adaptadores |
|---|---|---|
| `LocalizadorLeadSimulador.lead_da_sessao(loja_id, sessao) -> UUID \| None` | `application/simulador/depuracao.py` | `LocalizadorLeadSimuladorSql`; `LocalizadorLeadSimuladorFake` (testes) |
| `PainelDepuracao` (`detalhe`, `obter_lead`) | `application/simulador/depuracao.py` | `_PainelDepuracao` em `infra/dependencias.py` |
| `SessoesSimulador.e_simulador` | `application/onboarding/portas.py` | `SessoesSimuladorRedis` ([onboarding.md](onboarding.md)) |
| `ConsultarRastro` (e `LeitorRastro`) | `application/painel/rastro.py` | `LeitorRastroSql` |

## Fluxos principais

### Consulta da depuração

```mermaid
sequenceDiagram
  participant FE as Painel (useDepuracao)
  participant R as GET .../depuracao
  participant C as ConsultarDepuracao
  participant Redis as SessoesSimulador (Redis)
  participant L as LocalizadorLeadSimulador (leads)
  participant P as CasosPainel + RepositorioPainel
  participant T as ConsultarRastro (rastro_turno)
  FE->>R: sessão da URL
  R->>C: consultar(loja_id, sessao)
  C->>Redis: e_simulador(loja_id, sessao)?
  Redis-->>C: não -> 404
  C->>L: lead_da_sessao
  L-->>C: sem lead -> Depuracao vazia (lead_id nulo)
  C->>P: obter_lead (estado) + detalhe (ficha); lead sumiu -> vazia
  C->>T: listar (50 mais recentes), inverte
  C->>C: resumir_rastro (soma Decimal)
  C-->>FE: DepuracaoSchema
```

`resumir_rastro`: soma `custo_usd` de cada turno (nulo não entra), soma `entrada`/`saida` de cada item de `chamadas_llm` (valor ausente conta 0) e marca `custo_parcial` se **alguma chamada** veio sem `custo_usd` (modelo sem preço em `app/domain/precos.py`). O painel mostra "US$ ... · custo parcial".

### Atualização da barra no painel

```mermaid
sequenceDiagram
  participant Chat as ChatWeb
  participant Pag as page.tsx
  participant H as useDepuracao
  participant API as obterDepuracao
  Chat->>Pag: onSessao(id) (abriu, retomou ou "Nova conversa" -> null)
  Pag->>H: sessão
  H->>API: busca (sessão nova descarta o que estava em voo)
  Chat->>Pag: onResposta() (chegou mensagem pelo SSE)
  Pag->>H: sinalizarResposta()
  H->>API: busca após ~800 ms e de novo após ~3 s
  API-->>H: só vale a busca mais recente (contador de sequência)
```

Por que duas buscas: o rastro é gravado pelo observador do **fim da rodada**, que pode terminar **depois** de a resposta chegar ao chat. A segunda busca cobre esse atraso; o botão **Atualizar** cobre o resto. Com a barra já na tela a atualização é silenciosa (não pisca "carregando"); em erro ou vazio, **Atualizar** / **Tentar de novo** volta ao esqueleto.

Estados da barra (`StatusDepuracao`): `vazio` ("Aguardando a primeira resposta"; sem sessão, ou `lead_id` nulo), `carregando`, `erro` ("Não foi possível carregar" + Tentar de novo; inclui o 404 de sessão expirada) e `pronto`. Lead sem `detalhe` mostra "Ficha indisponível" na aba Ficha.

## Conversa de teste fora do painel (spec 057)

**Para quem não é técnico:** o Simulador é um ensaio. A conversa dele fica guardada (a barra de depuração e o "Apontar erro" precisam dela), mas **não é um cliente da loja**: some do quadro, da lista, da tela Hoje e dos números do Desempenho, e nunca vira aviso para vendedor. Analogia: o ensaio geral de uma peça não entra na bilheteria.

**Técnico:** a regra é uma função só, `e_conversa_de_teste(canal)` em `backend/app/application/simulador/conversa_de_teste.py` (`webchat` = Simulador, porque o chat público saiu no M17). Ela é aplicada em quatro pontos de **leitura**, sem migration e sem tocar o banco (por isso as conversas antigas de produção somem no deploy):

| Onde | O que muda | Arquivo |
|---|---|---|
| Kanban, `GET /leads` e `GET /leads/pendencias` (e a tela Hoje, que usa o mesmo `useKanban`) | `CasosPainel._visiveis` descarta o lead de teste antes do recorte por papel | `application/painel/casos_de_uso.py` |
| Tempo real (SSE) | `FiltroEventosPainel` vale para **todos os papéis** e não entrega `MensagemNova`/`EtapaMudou` de lead de teste ([painel-api.md](painel-api.md)) | `application/painel/filtro_eventos.py`, `http/painel.py` |
| Handoff | `NotificarVendedorNoHandoff.handoff_solicitado` sai cedo: não sorteia vendedor, não publica `DonoMudou` e não manda WhatsApp (o `chamar_vendedor` ainda põe a conversa em "aguardando vendedor", sem id) | `application/notificar_vendedor.py` |
| Desempenho | todas as consultas de `LeitorMetricasSql` excluem o canal `CANAL_SIMULADOR` | `adapters/outbound/db/metricas.py` |

`CasosPainel.detalhe` e `RepositorioPainel.obter_lead` **não filtram**: a barra de depuração, o "Apontar erro" e um link direto `?lead=<id>` continuam abrindo a conversa de teste.

```mermaid
graph LR
  R["e_conversa_de_teste(canal)"] --> K["CasosPainel._visiveis<br/>(Kanban, leads, pendências, Hoje)"]
  R --> S["FiltroEventosPainel<br/>(SSE, todo papel)"]
  R --> H["NotificarVendedorNoHandoff<br/>(sai cedo)"]
  M["CANAL_SIMULADOR = webchat"] --> D["LeitorMetricasSql<br/>(Desempenho)"]
  X["detalhe / obter_lead / barra de depuração"] -. "sem filtro" .-> L["lead de teste"]
```

## Integração com outros módulos

```mermaid
graph LR
  FE["frontend: /simulador (chat + barra)"] -->|"cookie de login"| RS["http/simulador.py + webchat.py"]
  RS --> CD["ConsultarDepuracao"]
  CD --> ONB["onboarding: SessoesSimulador (Redis)"]
  CD --> PAI["painel-api: CasosPainel.detalhe, ConsultarRastro"]
  CD --> LOC["LocalizadorLeadSimuladorSql (leads)"]
  RS --> CAN["canais: ReceberMensagem, barramento SSE"]
  AG["agente: grava rastro_turno no fim da rodada"] --> PAI
```

- **Agente** ([agente.md](agente.md)): produz o rastro (`rastro_turno`) e o estado; a barra só os lê.
- **Painel** ([painel-api.md](painel-api.md)): o detalhe da ficha e o cartão do rastro são os mesmos da tela Conversas (`PainelFicha`, `CartaoTurno`).
- **Auth** ([auth.md](auth.md)): todas as rotas do Simulador exigem o login da loja da URL.

## Configuração

Nenhuma variável nova. `RASTRO_DIAS` (padrão 30) define até quando o rastro existe; depois disso a barra mostra "Sem rodadas registradas" para uma conversa antiga.

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/application/test_depuracao.py` | `resumir_rastro` (soma, vazio, custo parcial, 6 casas `HALF_UP`, turno sem chaves) e `ConsultarDepuracao` (sem lead, sessão não registrada, ordem, lead sem turnos) |
| `backend/tests/integration/test_localizador_lead_simulador.py` | Achar o lead por loja + canal + sessão; ignorar outra loja/canal |
| `backend/tests/integration/test_depuracao_simulador_api.py` | Rota: lead com rastro, custo parcial, sessão sem lead, 404 (não registrada e de outra loja), 401, 403 |
| `backend/tests/integration/test_chat_simulador_api.py` | Chat autenticado: 401/403, 404 sem enfileirar, rotas `/webchat` removidas, SSE sem prender conexão do banco |
| `frontend/src/features/simulador/{api,use-depuracao,resumo-depuracao}.test.ts`, `barra-depuracao.test.tsx`, `chat-web.test.tsx`, `simulador-pagina.test.tsx` | Serviço e SSE com credenciais, busca/ordem/atrasos, abas, copiar JSON, erro, gaveta no celular, "Nova conversa" limpando a barra |

## Pegadinhas e dívidas técnicas

- **O resumo cobre só os 50 turnos mais recentes.** `ConsultarDepuracao` chama `ConsultarRastro.listar` com o `LIMITE_PADRAO = 50`; numa conversa com mais de 50 rodadas, `rodadas`, custo e tokens do resumo são desses 50, não da conversa inteira. A barra não avisa isso.
- **O rastro some em `RASTRO_DIAS` (30 dias)**, mas a sessão do Simulador vive até 30 dias no Redis e a do front fica no `sessionStorage`: uma conversa antiga pode ter a barra vazia.
- **A barra não atualiza sozinha por SSE.** Ela refaz a consulta depois de cada resposta (~0,8 s e ~3 s). Se o fim da rodada demorar mais que isso, falta o rastro até clicar em **Atualizar**.
- **Sessão do Redis perdida (`FLUSHDB`, expiração) gera 404** no chat e na barra; o painel mostra erro na barra e o chat segue mostrando o histórico local, mas a IA fica calada até "Nova conversa" (mesma pegadinha de [onboarding.md](onboarding.md)).
- **O lead é achado por `telefone = sessão` no canal `webchat`.** Depende de `uuid4().hex` ter 32 caracteres (limite de `leads.telefone`). "Recomeçar do zero" apaga o lead e a barra volta a "vazio"; se o lead some no meio de uma consulta (entre `obter_lead` e `detalhe`/`rastro.listar`), o `LeadNaoEncontrado` é tratado como `Depuracao` vazia, sem 404.
- **`SeloEquaitor` ficou sem uso em tela** (só na vitrine do design system) depois do fim do chat público.
- **Leads antigos do chat público** continuam no banco (canal `webchat`); desde a spec 057 não aparecem em Kanban, Conversas, Hoje nem Desempenho (o filtro é de leitura, nada é apagado).
- **O "Apontar erro" do simulador depende da depuração (spec 033).** O SSE do chat não traz o `mensagem_id`; o botão só aparece nas respostas que `casarMensagensDaIa` liga às mensagens gravadas que a depuração devolveu (n-ésima resposta do chat = n-ésima mensagem que não é do cliente, conferindo tipo e texto). Barra fechada ou com falha, ou a 1ª resposta ainda não gravada: sem botão. O apontamento do simulador nasce com `origem = simulador` (canal `webchat` ou telefone `demo:`).
- **Duas regras de "é do Simulador" (spec 057).** O painel e o Desempenho usam só o canal `webchat` (`e_conversa_de_teste`, `CANAL_SIMULADOR`); o `origem = simulador` dos apontamentos usa `webchat` **ou** telefone `demo:`. Os leads `demo:` do `popular_metricas_demo.py` que nasceram em `whatsapp` (80%) continuam aparecendo no painel e no Desempenho; os 20% gerados em `webchat` somem das duas telas (a tech-spec 057 dizia que os `demo:` continuavam no Desempenho; só vale para os de WhatsApp).
- **Handoff do simulador continua sem vendedor, mas o resto roda.** Só a distribuição e o aviso saíram. A exportação ao ERP (`ExportarHandoffParaErp`), o follow-up, o retorno automático e a varredura de mensagens sem resposta não foram alterados para o canal de teste (fora do escopo da spec 057).
- **Sem teste de assumir/devolver pelo Simulador.** O dono não vê a conversa de teste em Conversas, então não tem como assumi-la pela tela; quem precisar do fluxo usa um cliente real (desde a spec 081, abrir o `?lead=<id>` direto também não serve: a tela deixa a conversa `webchat` só para leitura).
- **Canal novo de teste entra em `CANAIS_DE_TESTE`.** Se um dia o Simulador usar outro canal, a regra, o SQL do Desempenho (`CANAL_SIMULADOR` é uma constante só do `webchat`) e o gancho precisam acompanhar: hoje o SQL não lê `CANAIS_DE_TESTE`.

## Specs relacionadas

- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — Simulador com barra de depuração e fim do chat público (milestone M17, issues #159 a #163) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md) — `ChatWeb` recebe `mensagensDaConversa` e liga o "Apontar erro" nas respostas da IA ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md) — a sessão do simulador **ignora o horário da IA**: a `GuardaLiberacao.situacao_ia` devolve `atende` mesmo fora do horário ([horario-ia.md](horario-ia.md)).
- [057-simulador-fora-do-painel](../specs/057-simulador-fora-do-painel/prd.md) — conversas do Simulador fora do Kanban, de Conversas, de Hoje, do SSE, do aviso ao vendedor e do Desempenho (`conversa_de_teste.py`) (EQ-437, EQ-438, EQ-439) ([tech-spec](../specs/057-simulador-fora-do-painel/tech-spec.md)).
- [070-estado-so-do-turno](../specs/070-estado-so-do-turno/prd.md) — o rastro da barra de depuração mostra o "Estado que a IA leu" em cada chamada ao LLM (mesmo `CartaoTurno` de Conversas) (tarefa EQ-483, subtarefa EQ-538) ([tech-spec](../specs/070-estado-so-do-turno/tech-spec.md)).
- [081-data-e-contexto-do-erro](../specs/081-data-e-contexto-do-erro/prd.md) — a conversa de teste pode ser aberta pelo **Ver conversa** de um erro apontado, só para leitura, e continua fora da Lista e do Quadro (EQ-634) ([tech-spec](../specs/081-data-e-contexto-do-erro/tech-spec.md)).
