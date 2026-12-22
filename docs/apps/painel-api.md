# API do painel (kanban, handoff, tempo real e métricas)

> Código: `backend/app/application/painel/`, `backend/app/application/metricas.py`, `backend/app/adapters/inbound/http/{painel,sse,metricas,schemas_painel,schemas_metricas,openapi,erros}.py`, `backend/app/adapters/outbound/barramento/`, `backend/app/adapters/outbound/db/vistos.py` (spec 047), `backend/scripts/{popular_metricas_demo,exportar_openapi}.py`. Persistência usada: `backend/app/adapters/outbound/db/painel.py` e `backend/app/adapters/outbound/db/metricas.py` (documentados em [nucleo-backend.md](nucleo-backend.md) e [../database.md](../database.md)).

## Visão geral (para quem não é técnico)

O painel é a "mesa" do vendedor da loja. Ele mostra:

- **Kanban**: cinco colunas (Novo contato, Interesse identificado, Interesse qualificado, Com o vendedor, Venda fechada) com um cartão por cliente/lead. **Conversa do Simulador não é cliente** e fica de fora do Kanban, da lista, das pendências, do tempo real e do Desempenho (spec 057).
- **Inbox**: a conversa de cada cliente (mensagens do cliente, da IA e do vendedor), a ficha de qualificação, a proposta, o resumo que a IA escreveu quando passou o cliente a um vendedor.
- **Papéis (spec 046)**: o login da loja é **gerente** (vê todas as conversas) ou **vendedor** (só as dele, as da IA sem vendedor e as aguardando sem vendedor). Quem assume vem do login, não de um campo "Atendendo como".
- **Quem precisa de quem (spec 047)**: cada cartão da Lista diz se a conversa está **esperando por quem está logado** (Nova, mensagens que ele ainda não viu, aguardando vendedor) e a hora da última mensagem. O servidor guarda **por login** a última vez que cada pessoa abriu cada conversa (o "visto"), e uma rota devolve só o número e a lista das que pedem atenção, para o menu e a aba do navegador.
- **Ações do vendedor**: mover o cartão de coluna, **assumir** a conversa (a IA fica em silêncio), **devolver** para a IA, **mandar mensagem** como vendedor e **resetar** a conversa (apagar o cliente de teste).
- **Tempo real**: quando chega mensagem, a IA responde, o cliente muda de etapa ou o dono da conversa muda, a tela atualiza sozinha, sem recarregar.
- **Desempenho da IA**: uma tela com números do período (conversas, handoffs, acordos, custo em dólar, tempo de resposta...) comparados ao período anterior.

Analogia: a API do painel é o **balcão de atendimento** entre a tela e o "cérebro" do sistema. A tela pergunta "como está o kanban?" e recebe uma foto; e, para não precisar ficar perguntando, mantém uma **linha aberta** (SSE) pela qual o servidor avisa "mudou algo no lead tal". O aviso é só um **sino**: a tela, ao ouvi-lo, atualiza a parte afetada.

Conceitos importantes:

| Conceito | Significado |
|---|---|
| **Dono** da conversa | `ia` (a IA responde) ou `vendedor` (a IA está calada). Sinalizado como `ia`, `vendedor:<id>` (vendedor X assumiu) ou apenas `vendedor` (a IA chamou um vendedor e **ninguém assumiu ainda**: "aguardando vendedor") |
| **Pausar a IA** | Quando um vendedor fala direto pelo celular da loja, a IA para de responder aquele cliente. O dono vira `vendedor` sem id |
| **Handoff** | A IA passa o cliente para um humano (com resumo). A lógica fica em [atendimento-handoff.md](atendimento-handoff.md) |
| **Evento SSE** | Aviso de tempo real do painel (4 tipos) |
| **Evento de auditoria** | Linha da tabela `eventos` (histórico do lead; também alimenta as métricas). Não confundir com o evento SSE |

## Responsabilidades

- **Calcular a pendência humana por login** (spec 047): `CasosPainel` monta a `Pendencia` de cada card (função pura `pendencia_de` do domínio), grava o visto (`marcar_visto`; assumir e responder contam como ter visto) e resume as conversas que pedem atenção (`pendencias`).
- Expor leitura (kanban, detalhe do lead) e as ações do vendedor (mover etapa, assumir, devolver, enviar mensagem, resetar).
- **Recortar por papel** (spec 046): `CasosPainel` recebe o `Solicitante` e aplica `pode_ver_lead` (404 para conversa alheia), assume em nome do login e filtra o SSE (o vendedor só recebe o conteúdo do que vê; ninguém recebe o da conversa do Simulador, spec 057).
- Aplicar a regra de movimento do kanban **delegando ao domínio** (`mover_manual_com_evento`, `backend/app/domain/kanban.py:97-127`).
- Publicar eventos de tempo real por loja, sem nunca derrubar o atendimento se o tempo real falhar.
- Entregar o stream SSE (`/lojas/{id}/eventos`) com heartbeat.
- Calcular as **métricas de desempenho** (casos de uso e definições; o SQL agregador é `LeitorMetricasSql`).
- Gerar e exportar o OpenAPI (incluindo os schemas dos eventos SSE) de onde sai o cliente TypeScript do frontend.
- Padronizar os **erros** HTTP da API inteira (`erros.py`).
- Fornecer o script de dados de demonstração do painel de desempenho.
- **Não** decide handoff nem distribuição de leads (módulo de atendimento), nem fala com o WhatsApp diretamente (usa o `CanalPort`; ver [canais.md](canais.md)).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/painel/portas.py` | `RepositorioPainel` (Protocol), registros (`LeadRegistro`, `MensagemRegistro`, `EventoRegistro`), constantes `DONO_IA`/`DONO_VENDEDOR`/`AUTOR_*` |
| `backend/app/application/painel/casos_de_uso.py` | `CasosPainel` (kanban, detalhe, mover_etapa, assumir, devolver, enviar_mensagem, resetar, `exigir_visivel`; todos aceitam `solicitante: Solicitante | None`: sem ele é chamada interna, sem recorte); `_visivel_para`, `_vendedor_de` (quem assume); `CardLead`, `ColunaKanban`, `DetalheLead`, `EnvioMensagem`; `card_de`, `dono_exibicao`, `valor_estimado`; erro `MovimentoEtapaInvalido` |
| `backend/app/application/painel/filtro_eventos.py` | Filtro do SSE de **todo papel** (specs 046 e 057): `decidir_entrega` (pura), `FiltroEventosPainel(papel, vendedor_id, consulta)` (antes `FiltroEventosVendedor`; consulta o lead por evento, cache de 30 s por `lead_id`, invalidado em `DonoMudou`; conversa de teste = ninguém vê, vendedor = `pode_ver_lead`, gerente e admin = as demais) e `filtrar_eventos` (envolve o iterador do barramento e o fecha ao terminar); `LeadDoEvento = (dono, vendedor_id, canal)` |
| `backend/app/application/simulador/conversa_de_teste.py` | Spec 057: `e_conversa_de_teste(canal)`, a regra que `CasosPainel._visiveis`, o filtro do SSE e o gancho do handoff aplicam (detalhe em [simulador.md](simulador.md)) |
| `backend/app/application/painel/eventos.py` | Os 4 eventos SSE (dataclasses) e `para_dict()` (contrato do payload); união `EventoPainel` |
| `backend/app/application/painel/publicador.py` | Porta `PublicadorPainel`, `PublicadorPainelNulo`, `publicar_sem_falhar` |
| `backend/app/application/painel/pausar_ia.py` | `PausarIAProvisorio`: pausa a IA quando o vendedor fala pelo celular da loja (`fromMe`) |
| `backend/app/application/painel/memoria.py` | `RepositorioPainel` e publicador em memória para testes; `VistosEmMemoria` (porta `VistosLead` em memória, spec 047) |
| `backend/app/application/metricas.py` | `MetricasAgente` (caso de uso), portas `LeitorMetricas` (desde a spec 053 também `atividade_ia`) e `LeitorHorarioLoja`, tipos brutos e de resultado (`TotaisPeriodo`, `Kpis`, `Indicador`, `MetricasResultado`, `AtividadeIa`, `ForaDoHorarioResultado`...) |
| `backend/app/domain/fora_do_horario.py` | Spec 053: a conta do ganho fora do horário (`resumir_fora_do_horario`, `fora_do_horario`, `espera_ate_abrir`); ver [dominio.md](dominio.md) seção 42 |
| `backend/app/domain/metricas.py`, `backend/app/domain/precos.py` | Regras puras: `Periodo` (fuso), `razao`, `variacao_pct`, `taxa_cache`, `classificar_motivo_handoff`; tabela de preços por modelo e `custo_usd` ([dominio.md](dominio.md)) |
| `backend/app/adapters/inbound/http/painel.py` | Router `/lojas/{loja_id}` com as rotas do painel + SSE e, desde a spec 047, `GET /leads/pendencias` e o `router_visto` (só `POST /leads/{lead_id}/visto`, guarda `loja_autorizada_equipe_admin_altera`) |
| `backend/app/adapters/outbound/db/vistos.py` | `VistosLeadSql` (spec 047): `marcar_visto` (upsert com `GREATEST`) e `dados_de_pendencia` (uma consulta por tipo de dado, por loja) |
| `backend/app/domain/pendencia.py` | `Pendencia`, `pendencia_de`, `precisa_de_voce` ([dominio.md](dominio.md#40-pendência-humana-da-conversa-pendenciapy-spec-047)) |
| `backend/app/adapters/inbound/http/sse.py` | `eventos_sse`: converte mensagens do barramento em blocos SSE com heartbeat; `SSE_HEADERS` |
| `backend/app/adapters/inbound/http/metricas.py` | `GET /lojas/{loja_id}/metricas` |
| `backend/app/adapters/inbound/http/schemas_painel.py` | Schemas do painel e dos 4 eventos SSE (união discriminada `EventoPainelSchema`) |
| `backend/app/adapters/inbound/http/schemas_metricas.py` | Schemas das métricas e `metricas_para_schema` (arredondamentos de apresentação) |
| `backend/app/adapters/inbound/http/openapi.py` | `gerar_openapi`: OpenAPI + schemas dos eventos SSE + security scheme do cookie |
| `backend/app/adapters/inbound/http/erros.py` | Handlers de exceção -> JSON `{"erros": [...]}` e status HTTP (toda a API) |
| `backend/app/adapters/outbound/barramento/redis.py` | `BarramentoRedis` (pub/sub, cruza processos API <-> worker) |
| `backend/app/adapters/outbound/barramento/memoria.py` | `BarramentoEmMemoria` (só testes) |
| `backend/app/adapters/outbound/barramento/painel.py` | `topico_painel(loja_id)` = `painel:<loja_id>` e `PublicadorPainelBarramento` |
| `backend/scripts/exportar_openapi.py` | Grava o OpenAPI em `frontend/src/lib/api/openapi.json` |
| `backend/scripts/popular_metricas_demo.py` | Dados sintéticos para a tela de desempenho (ver [../desempenho.md](../desempenho.md)) |
| `frontend/src/lib/api/{cliente,eventos,schema.d.ts,openapi.json}` | Consumo no painel: cliente `openapi-fetch`, `assinarEventosLoja`, tipos gerados ([frontend.md](frontend.md)) |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

Tabelas lidas/gravadas (colunas e índices em [../database.md](../database.md)): `leads` (etapa, dono, vendedor), `conversas`, `mensagens`, `fichas` (ficha versionada; o painel lê a última), `eventos` (auditoria + métricas), `vendedores`.

Registros de aplicação (`portas.py`):

| Registro | Campos principais |
|---|---|
| `LeadRegistro` | `id`, `loja_id`, `conversa_id`, `nome`, `telefone`, `canal`, `etapa`, `etapa_desde`, `dono`, `vendedor_id`, `vendedor_nome`, `criado_em`, `estado` (`EstadoAtendimento` com ficha, proposta, desconto, handoff) e, desde a spec 047, `vendedor_atribuido_em` e `ultima_mensagem_em` (ambos nulos por padrão) |
| `DadosPendencia` | O que a pendência de um login precisa além do lead (spec 047): `vendedor_do_login` (lido do banco), `vistos_do_login`, `vistos_dos_donos` e `vendedores_com_login` (só o gerente), `mensagens_cliente` (instantes depois do visto/atribuição, só nas conversas do vendedor do login) |
| `CardLead` / `ResumoPendencias` | O card ganha `ultima_mensagem_em` e `pendencia`; `ResumoPendencias(total, leads)` é o retorno de `CasosPainel.pendencias` |
| `MensagemRegistro` | `id`, `conversa_id`, `direcao` (`entrada`/`saida`), `autor` (`cliente`/`ia`/`vendedor`), `tipo` (`texto`/`audio`/`imagem`), `texto`, `midia_url`, `transcricao`, `criada_em` |
| `EventoRegistro` | `id`, `tipo`, `payload`, `criado_em` |

`etapa_desde` do cartão vem do último evento de auditoria `etapa_mudou` do lead (subconsulta em `RepositorioPainelSql._consulta_leads`). `valor_estimado` do cartão é calculado em `valor_estimado()`: `total_pago` ou `valor_a_vista` da forma escolhida na última proposta; sem forma, o `preco_aparelho`.

### Eventos de auditoria gravados pelo painel (tabela `eventos`)

| `tipo` | Gravado por | Payload (resumo) |
|---|---|---|
| `etapa_mudou` | `mover_etapa` (e pelo agente) | `de`, `para`, `ator`, `motivo` |
| `dono_mudou` | `assumir`, `devolver`, `chamar_vendedor`, `PausarIAProvisorio`, distribuição | `dono`, `vendedor_id`, `motivo`/`origem` (quando existe) |
| `handoff_resumo` | `CasosHandoff.chamar_vendedor` | resumo estruturado + observações do LLM |

O detalhe do lead devolve **só os 200 eventos mais recentes** do lead (`LIMITE_EVENTOS = 200`, `backend/app/adapters/outbound/db/painel.py:30`), em ordem cronológica. Esse histórico inclui também os eventos técnicos (`llm_uso`, `ferramenta`...). Já as **mensagens** do lead não têm limite.

## Interfaces (rotas: método/rota → handler → o que faz)

As rotas do painel estão num router com `dependencies=[Depends(loja_autorizada_equipe)]` ([auth.md](auth.md)): **gerente e vendedor** entram; 401 sem sessão, 403 se a loja da sessão for outra. As de métricas usam `loja_autorizada` (só gerente). O `DELETE /leads/{id}` (resetar) soma `loja_autorizada` e por isso é só do gerente. O **admin geral** (sessão sem loja) só lê aqui: toda escrita dele (assumir, devolver, responder, mover etapa, resetar) dá 403 (`Escrita.SO_LOJA`), e o stream SSE (GET) abre normalmente.

**Recorte por papel (spec 046).** `get_solicitante` (`painel.py`) monta o `Solicitante` da sessão já autorizada (sessão sem papel vale gerente; admin = `admin=True`, vê tudo) e o passa a cada caso de uso. Para o **vendedor**: `GET /leads` devolve só os leads que `pode_ver_lead` permite; `GET`, `POST` e `DELETE` numa conversa que ele não vê, e o rastro, dão **404** `LeadNaoEncontrado` (não revela que existe); `POST .../etapa` vale para conversas que ele vê. **Assumir**: o `vendedor_id` do corpo (agora opcional) é **ignorado** em sessão de loja: o vendedor assume como o `vendedor_id` da sessão (422 se o login não está ligado a um vendedor) e o gerente pelo vendedor ligado ao login, lido do banco; sem vínculo, `RepositorioPainel.vendedor_do_gerente` cria um vendedor (nome do login ou "Gerente", `peso_percentual = 0`) na mesma transação e o liga ao login. Só sem solicitante ou com admin vale o `vendedor_id` do corpo (422 se faltar). Respostas de erro 404/409/422 seguem o corpo `ErrosSchema` `{"erros":[{"caminho","mensagem"}]}`.

### Tabela completa de rotas

| Método | Rota | Handler | Caso de uso | O que faz | Resposta / erros |
|---|---|---|---|---|---|
| GET | `/lojas/{loja_id}/leads` | `listar_leads` (`painel.py`) | `CasosPainel.kanban` | Leads agrupados nas 5 etapas, sempre as 5 em ordem; em cada coluna, quem está há mais tempo vem primeiro. Vendedor: só os que vê. Cada card leva `ultima_mensagem_em` e a `pendencia` de quem pediu (spec 047) | 200 `KanbanSchema`; 404 loja |
| GET | `/lojas/{loja_id}/leads/pendencias` | `pendencias` (`painel.py`) | `CasosPainel.pendencias` | As conversas que "precisam de você" para o login (Nova, não vistas, aguardando sem vendedor), da última mensagem mais recente para a mais antiga; o admin geral recebe a lista vazia. Declarada **antes** de `/leads/{lead_id}` para o `pendencias` não virar um `lead_id` | 200 `PendenciasSchema` (`total`, `leads`); 404 loja |
| POST | `/lojas/{loja_id}/leads/{lead_id}/visto` | `marcar_visto` (`router_visto`) | `CasosPainel.marcar_visto` | Marca que o login abriu a conversa (upsert, nunca volta no tempo). O admin geral recebe 204 **sem gravar** | 204; 404 lead (vendedor numa conversa que não vê) |
| GET | `/lojas/{loja_id}/leads/{lead_id}` | `detalhe_lead` | `detalhe` | Cartão, ficha, pendências, mensagens, eventos, proposta, flags de handoff, resumo do handoff e `fatos_cliente` (spec 075: `[{tipo, texto}]` do que o cliente contou sobre si, lido do estado por `fatos_cliente_de`; lista vazia sem fatos; só leitura) | 200 `DetalheLeadSchema`; 404 lead |
| POST | `/lojas/{loja_id}/leads/{lead_id}/etapa` | `mover_etapa` | `mover_etapa` | Movimento **manual** (ator vendedor). Grava etapa + evento e publica `EtapaMudou` | 200 `CardLeadSchema`; 404 lead; 409 movimento recusado |
| POST | `/lojas/{loja_id}/leads/{lead_id}/assumir` | `assumir` | `assumir` (-> `CasosHandoff.assumir`) | Quem está logado assume (corpo `{vendedor_id?}` opcional e ignorado em sessão de loja); IA fica em silêncio. Idempotente para o mesmo vendedor; aceita a conversa "aguardando vendedor". Publica `DonoMudou` | 200 `CardLeadSchema`; 404 lead (inclusive o que o vendedor não vê)/vendedor (outra loja conta); 409 já com outro vendedor; 422 sem vendedor para assumir |
| POST | `/lojas/{loja_id}/leads/{lead_id}/devolver` | `devolver` | `devolver` (-> `CasosHandoff.devolver`) | Devolve para a IA: acrescenta à memória da IA o que aconteceu durante o atendimento humano, limpa as flags de handoff, dono = `ia`. Publica `DonoMudou` | 200 `CardLeadSchema`; 404; 409 já está com a IA |
| POST | `/lojas/{loja_id}/leads/{lead_id}/mensagens` | `enviar_mensagem` | `enviar_mensagem` | Mensagem do vendedor: exige ter assumido; entrega pelo canal do lead (se houver adaptador), registra e publica `MensagemNova` | **201** `EnvioMensagemSchema` (`enviada=false` se o canal não tem adaptador); 404; 409 sem ter assumido / lead sem conversa; 422 texto vazio ou > 4000 |
| DELETE | `/lojas/{loja_id}/leads/{lead_id}` | `resetar` | `resetar` | **Só gerente** (403 ao vendedor). Apaga lead, conversas, mensagens, ficha e memória da IA (FKs em CASCADE); eventos de métricas ficam com `lead_id` nulo (`SET NULL`). Publica `LeadRemovido`. **Sem volta** | 204; 404 |
| GET | `/lojas/{loja_id}/eventos` | `eventos` | (barramento) | Stream SSE da loja (ver seção abaixo); filtrado por `filtro_eventos.py` para todo papel | 200 `text/event-stream`; 404 loja |
| GET | `/lojas/{loja_id}/metricas?de=&ate=` | `obter_metricas` (`metricas.py`) | `MetricasAgente.executar` | Desempenho da IA no período (padrão: últimos 30 dias, até hoje) com comparação ao período anterior | 200 `MetricasSchema`; 404 loja; 422 período inválido |

Notas das rotas:

- Os apontamentos (`POST` e `GET /lojas/{id}/apontamentos`) também são de equipe, em [apontamentos.md](apontamentos.md): o vendedor só aponta e lê os de conversa que vê (`pode_ver_lead`; 404 senão; o `GET` sem `conversa_id` dá 404 para ele).
- `listar_leads` e `eventos` checam `lojas.existe` e dão 404 `loja_id` ("Loja não encontrada."); as demais rotas por lead dão 404 `lead_id`.
- O `dono` do cartão é a string de exibição (`dono_exibicao`): `ia`, `vendedor:<uuid>` ou `vendedor`.
- `enviar_mensagem` aceita `texto` com 1 a 4000 caracteres (após `strip`) e **entrega primeiro, registra depois**: se o canal falhar (`ErroGateway` -> 502), a mensagem não é registrada.
- `mover_etapa` aceita qualquer etapa de destino, inclusive `venda_fechada` e `com_o_vendedor`. As recusas (409) são só: mesma etapa ("O lead ja esta nesta etapa.") e sair de `venda_fechada` ("Venda fechada e uma etapa final.").

### Pendência humana e visto (spec 047)

**Visão leiga:** a Lista de conversas ordena pela **última mensagem** e destaca o que espera uma pessoa. Cada login tem o seu "visto" por conversa, como a marca de "lida" do WhatsApp: abrir no celular vale no computador, e o gerente abrir a conversa da Ana **não** a tira do "Nova" dela. O número ao lado de "Conversas" no menu e no título da aba vem de `GET /leads/pendencias`.

**Como é calculado (técnico):**

```mermaid
sequenceDiagram
    autonumber
    participant UI as Painel
    participant R as painel.py
    participant C as CasosPainel
    participant V as VistosLeadSql
    participant D as pendencia_de (domínio)
    UI->>R: GET /leads ou GET /leads/pendencias
    R->>C: kanban / pendencias (solicitante)
    C->>C: _visiveis (pode_ver_lead)
    C->>V: dados_de_pendencia(loja, usuario, gerente) (4 consultas por loja)
    V-->>C: DadosPendencia
    loop cada lead visível
        C->>D: pendencia_de(papel, vendedor_do_login, dono, atribuido_em, vistos, mensagens)
        D-->>C: Pendencia
    end
    C-->>R: cards com pendencia / ResumoPendencias
    UI->>R: POST /leads/ID/visto (ao abrir a conversa)
    R->>C: marcar_visto (404 se não vê; admin não grava)
    C->>V: marcar_visto (upsert GREATEST)
```

- **Sem consulta por card.** `VistosLeadSql.dados_de_pendencia` lê o vendedor do login (do banco: a sessão do gerente pode estar velha, e `CasosPainel` usa `solicitante.vendedor_id` só como reserva), os vistos do login, para o gerente os vistos dos logins dos vendedores donos e os vendedores com login ativo, e as mensagens do cliente depois do marco (`COALESCE(visto, vendedor_atribuido_em)`), **só das conversas do vendedor do login**. A última mensagem vem de uma subconsulta correlacionada em `RepositorioPainelSql._consulta_leads` (`max(mensagens.criado_em)`, qualquer autor).
- **`vendedor_atribuido_em`** é gravado por um **gatilho do banco** (`leads_atribuicao`, migration 0032) sempre que `vendedor_id` passa a um vendedor diferente; pega distribuição, assumir, avisar sem transferir e o celular da loja sem mexer em cada caminho. Nulo = atribuição antiga, que conta como vista.
- **Quem grava o visto:** a rota `POST .../visto` (o painel chama ao abrir a conversa e quando chega mensagem do cliente com ela aberta) e, sem ser pela rota, `assumir` e `enviar_mensagem` (`_visto_de_quem_atua`: quem assume ou responde está com a conversa aberta; o admin nunca grava).
- **Só o `GET /leads` calcula a `pendencia` do card.** Os cards devolvidos por assumir, devolver e mover etapa a trazem **vazia** (`card_de(lead)` sem pendência); o painel preserva a pendência da lista (`mesclarCard` em `features/inbox/regras.ts`).
- **Guarda do `visto`.** `loja_autorizada_equipe_admin_altera` (`infra/dependencias.py`) deixa passar gerente, vendedor e o admin geral que também escreve (`Escrita.ADMIN_ALTERA`, `Area.EQUIPE`). O router principal recusa toda escrita do admin; por isso o `visto` mora num `router_visto` à parte (incluído em `main.py` logo depois do `painel_router`). No teste de varredura, a rota está em `ESCRITAS_DO_ADMIN_DE_EQUIPE` **e** em `ROTAS_DE_EQUIPE`.
- Sem evento SSE novo: o painel recarrega a pendência em `DonoMudou` e `MensagemNova` do cliente (ver [frontend.md](frontend.md)).

### Eventos SSE (nome → payload → quem emite → quem consome)

Canal: tópico Redis `painel:<loja_id>`, um por loja. Cada bloco enviado é `data: <json>\n\n`; o JSON tem o campo discriminador `evento`. Também vão comentários `: heartbeat` a cada 15 s (`HEARTBEAT_S`).

| Evento (`evento`) | Payload (além de `evento`) | Quem emite | Quem consome |
|---|---|---|---|
| `EtapaMudou` | `lead_id`, `de`, `para` (valores de `Etapa`), `ator` (`ia`/`vendedor`/`sistema`), `motivo`, `em` (ISO) | `CasosPainel.mover_etapa` (`casos_de_uso.py:214`); agente ao derivar etapa (`processar_conversa.py:518`) | Kanban (move o cartão de coluna) e inbox (`frontend/src/features/kanban/use-kanban.ts`, `features/inbox/use-inbox.ts`) |
| `MensagemNova` | `lead_id`, `conversa_id`, `autor` (`cliente`/`ia`/`vendedor`), `direcao` (`entrada`/`saida`), `tipo` (`texto`/`audio`/`imagem`), `texto`, `midia_url`, `em` | `ReceberMensagem` (cliente, `canal.py:100`); WhatsApp (`fromMe`, vendedor pelo celular, `whatsapp.py:257`); agente (IA, `processar_conversa.py:623`); follow-up (IA, `followup.py:361`); `CasosPainel.enviar_mensagem` (vendedor, `casos_de_uso.py:267`) | Inbox (acrescenta a bolha, sobe a conversa) |
| `DonoMudou` | `lead_id`, `dono` (`ia`/`vendedor`/`vendedor:<id>`), `vendedor_id` (nulo ao devolver ou ao chamar vendedor), `em` | `CasosHandoff` (assumir/devolver/chamar_vendedor, `handoff.py:502`); `NotificarVendedor` (distribuição, `notificar_vendedor.py:218`); `PausarIAProvisorio` (`pausar_ia.py:52`) | Kanban e inbox (badge de quem atende) |
| `LeadRemovido` | `lead_id`, `em` | `CasosPainel.resetar` (`casos_de_uso.py:231`) | Kanban e inbox (retira o cartão; `onLeadRemovido`) |

**Filtro por papel (specs 046 e 057).** Desde a spec 057 **todo papel** passa pelo filtro (antes só o vendedor): `eventos` sempre envolve o iterador do barramento em `filtrar_eventos`, com `FiltroEventosPainel(papel=..., vendedor_id=..., consulta=...)` (`papel=None` para o admin geral ou acesso sem login). `MensagemNova` e `EtapaMudou` (têm conteúdo) **nunca** passam se o lead é de canal de teste (`e_conversa_de_teste`, o Simulador): sem isso cada mensagem do simulador faria os painéis abertos recarregarem a lista. Das conversas reais, o gerente e o admin recebem tudo e o vendedor só passa se `pode_ver_lead` permite aquele lead (uma consulta `RepositorioPainelSql.dono_do_lead`, que devolve `(dono, vendedor_id, canal)`, por evento, com cache de 30 s por `lead_id`, descartado em `DonoMudou`; o canal de um lead nunca muda, então o cache não erra nisso); `DonoMudou` e `LeadRemovido` **passam sempre** (sem conteúdo; a tela os usa para tirar ou trazer a conversa); evento de tipo desconhecido **não passa** (um tipo novo com conteúdo não vaza sem alguém decidir). Cada consulta abre uma sessão curta por `get_abrir_sessao`, para o stream não segurar conexão do banco.

Contrato: `para_dict()` em `eventos.py` (backend) e `EventoPainelSchema` (documentação no OpenAPI). O TypeScript tem a mesma união em `frontend/src/lib/api/eventos.ts`, tipada a partir do `schema.d.ts` gerado, e **ignora** eventos de nome desconhecido (`EVENTOS_CONHECIDOS`) e linhas que não são JSON (heartbeat).

## Fluxos principais (com diagramas)

### Publicação e consumo em tempo real

```mermaid
sequenceDiagram
    autonumber
    participant X as Emissor (worker, webhook, rota REST)
    participant P as PublicadorPainelBarramento
    participant R as Redis pub/sub (painel:LOJA)
    participant S as GET /lojas/ID/eventos (API)
    participant F as Frontend (EventSource)
    F->>S: abre o stream (cookie de sessao, withCredentials)
    S->>S: loja_autorizada_equipe (lojista: só o Redis; admin: confere o banco) + lojas.existe (a sessao do banco fecha aqui)
    S->>R: SUBSCRIBE painel:LOJA (ao iniciar a leitura)
    X->>X: grava o estado no banco (ja commitado)
    X->>P: publicar_sem_falhar(loja_id, evento)
    P->>R: PUBLISH painel:LOJA {evento: ...}
    R-->>S: mensagem
    opt evento com conteudo (MensagemNova, EtapaMudou)
        S->>S: FiltroEventosPainel (conversa de teste nunca passa; vendedor: pode_ver_lead; DonoMudou e LeadRemovido passam sempre)
    end
    S-->>F: data: {...}\n\n
    loop a cada 15 s sem mensagem
        S-->>F: ": heartbeat"
    end
    F->>F: atualiza kanban/inbox (busca o detalhe ou aplica o payload)
```

Pontos de projeto:

- **O estado é gravado antes de publicar.** O aviso é só uma dica de atualização: se o Redis estiver fora, `publicar_sem_falhar` registra a falha no log e o atendimento segue (teste `test_falha_do_publicador_nao_derruba_o_caso_de_uso`, `test_resetar_com_barramento_fora_do_ar_ainda_apaga`).
- **A API e o worker são processos diferentes**, por isso o barramento é Redis pub/sub (`BarramentoRedis`); `BarramentoEmMemoria` só existe nos testes porque não cruza processos.
- `eventos_sse` (`sse.py`) usa `asyncio.wait` com timeout para o heartbeat e, ao desconectar o cliente, cancela o `anext` pendente e fecha o iterador sob `anyio.CancelScope(shield=True)` (para o cancelamento do Starlette não interromper a limpeza e deixar a assinatura Redis aberta). `SSE_HEADERS`: `Cache-Control: no-cache, no-transform` (proxy com gzip seguraria o stream) e `X-Accel-Buffering: no`.
- **O stream não segura conexão do banco.** `eventos` (`painel.py`) recebe `lojas` por `get_lojas_antes_do_stream` (`Depends(..., scope="function")`): a sessão fecha quando a rota retorna, antes do stream, e o pool (5 + 10) não depende do número de abas abertas. Com o `get_lojas` padrão (escopo de requisição) ~12 abas esgotaram o pool em produção (2026-12-02) e toda rota com banco, inclusive o webhook, deu 500. Ver [nucleo-backend.md](nucleo-backend.md).
- Para o `uvicorn --reload` não travar esperando streams abertos, a API sobe com `--timeout-graceful-shutdown 3` (CLAUDE.md §5).

### Assumir e devolver

```mermaid
stateDiagram-v2
    [*] --> IA: lead criado (dono = ia)
    IA --> AguardandoVendedor: IA chama o vendedor (chamar_vendedor)
    AguardandoVendedor --> ComVendedor: POST assumir (quem esta logado)
    IA --> AguardandoVendedor: vendedor fala pelo celular (PausarIAProvisorio)
    IA --> ComVendedor: POST assumir direto
    ComVendedor --> IA: POST devolver
    AguardandoVendedor --> IA: POST devolver
    ComVendedor --> ComVendedor: assumir por OUTRO vendedor = 409
    note right of AguardandoVendedor
        dono = "vendedor", sem vendedor_id.
        A IA ja nao responde.
    end note
```

Detalhes (`backend/app/application/handoff.py`, `CasosHandoff`):

- `assumir` (painel): `CasosPainel._vendedor_de` decide quem assume antes de chamar o `CasosHandoff` (ver o recorte por papel acima). No `CasosHandoff`, o vendedor precisa existir **na loja** (senão 404). Se o dono já é um vendedor com id: o mesmo -> devolve sem mudar (idempotente); outro -> `ConflitoDono` (409).
- `devolver`: se já é da IA -> 409. Antes de mudar o dono, acrescenta à memória da IA (transcrição) uma mensagem `system` com o que o humano e o cliente trocaram, para a IA retomar com contexto; limpa `handoff_solicitado`/`motivo_handoff` da ficha de atendimento e marca `devolvida_a_ia=true` (grava uma nova versão do estado sempre, mesmo sem handoff pendente); grava `dono_mudou` e publica.
- `PausarIAProvisorio.pausar_por_vendedor` só age se o lead existe e **ainda não** é do vendedor; preserva a atribuição de vendedor existente (`vendedor_id=None` no repositório = não mexe), grava o evento com `origem: celular_da_loja`.

### Enviar mensagem como vendedor

```mermaid
sequenceDiagram
    participant UI as Painel
    participant C as CasosPainel.enviar_mensagem
    participant K as CanalPort (webchat | whatsapp)
    participant DB as RepositorioPainel
    participant P as Publicador
    UI->>C: POST /leads/ID/mensagens {texto}
    C->>DB: obter_lead
    alt dono != vendedor
        C-->>UI: 409 "Assuma a conversa antes..."
    end
    alt sem conversa
        C-->>UI: 409 "O lead ainda nao tem conversa."
    end
    C->>K: enviar(MensagemSaida texto) (se houver adaptador do canal)
    C->>DB: registrar_mensagem_vendedor (commit)
    C->>P: MensagemNova autor=vendedor
    C-->>UI: 201 {mensagem, enviada}
```

Os canais montados para o painel (`montar_casos_painel`, `backend/app/infra/composicao.py:329`) são **webchat** e **WhatsApp**. Para um lead de **Instagram** não há adaptador: a mensagem só é registrada e `enviada=false` (ver pegadinhas).

### Métricas de desempenho (definições)

Conversas do Simulador (canal `webchat`) ficam de fora de todas as consultas (spec 057). Fluxo: rota -> `MetricasAgente.executar(loja_id, de, ate)` -> valida loja e período -> `LeitorMetricasSql.totais` (período atual **e** anterior) e `dias` (série diária) -> monta KPIs, funil, handoffs, tokens, custo, erros, ferramentas, modelos procurados, mapa de horário e séries.

**Período** (`backend/app/domain/metricas.py`): dias inteiros no fuso America/Sao_Paulo (UTC-3 fixo, sem horário de verão), inclusivo nos dois extremos. Padrão: `ate` = hoje, `de` = `ate` − 29 dias (30 dias). Máximo **366 dias** (`LIMITE_DIAS`); `de` > `ate` ou mais de 366 dias -> 422 no caminho `de`. O **período anterior** tem o mesmo tamanho e termina na véspera de `de`. O recorte no SQL é `criado_em >= início e < fim_exclusivo`, e a agrupação por dia usa `AT TIME ZONE 'America/Sao_Paulo'`.

**KPIs** (cada um vira um `Indicador`: `valor`, `anterior`, `variacao_pct`):

| KPI | Definição |
|---|---|
| `conversas_novas` | Leads criados no período |
| `conversas_ativas` | Conversas (`DISTINCT conversa_id`) com pelo menos uma mensagem no período; é a base das taxas e dos custos por conversa |
| `mensagens_recebidas` / `mensagens_enviadas` | Mensagens com `direcao` `entrada` / `saida` (as enviadas incluem IA e vendedor) |
| `mensagens_por_conversa` | (recebidas + enviadas) / conversas ativas |
| `handoffs` | Soma dos eventos `dono_mudou` com `payload.motivo` não nulo (a IA chamou o vendedor) |
| `taxa_handoff` | Leads distintos com handoff / conversas ativas (0 a 1) |
| `acordos_fechados` | Leads distintos com `handoff_resumo` contendo objeto `acordo` **ou** `dono_mudou` com motivo `acordo_fechado` |
| `taxa_conversao` | Acordos fechados / conversas ativas (0 a 1) |
| `tokens_total` | entrada + saída + cache lido + cache escrito (eventos `llm_uso`) |
| `taxa_cache` | cache lido / (entrada + cache lido + cache escrito) |
| `custo_total_usd` | Soma por modelo de tokens × preço da tabela `PRECOS` (`backend/app/domain/precos.py`, US$ por milhão). Modelo sem preço **não entra** no total (`custo.completo = false` e `modelos_sem_preco`) |
| `custo_por_conversa_usd` | custo / conversas ativas |
| `custo_por_acordo_usd` | custo / acordos fechados |
| `latencia_llm_media_ms` / `_p95_ms` | Tempo de LLM por rodada (soma das chamadas da rodada). p95 por `percentile_cont(0.95)` (interpolação linear) |
| `tempo_resposta_media_ms` / `_p95_ms` | Da primeira mensagem do cliente atendida até a resposta enviada |
| `erros` | Erros do LLM + ferramentas com `erro=true` + `limite_iteracoes` + `resposta_descartada` |
| `respostas_descartadas` | Eventos `resposta_descartada` |

Regras de **variação**: `variacao_pct = (atual − anterior) / anterior × 100`, arredondada a 1 casa (`ROUND_HALF_UP`); `null` se faltar um lado, ou se o anterior for zero e o atual não; 0,0 para zero contra zero. **Razões sem denominador são `null`**, nunca zero inventado; latência sem amostra é `null`.

Demais blocos da resposta:

| Bloco | Conteúdo |
|---|---|
| `periodo` | `de`, `ate`, `dias`, fuso e o período anterior |
| `funil` | Para cada etapa do kanban, **leads criados no período** que estão hoje naquela etapa (`leads`) e o mesmo do período anterior |
| `handoffs` | `total` e `por_motivo` em 5 categorias: `pedido_cliente`, `acordo_fechado`, `falha_tecnica` (motivos `falha_llm`, `consulta_falhou`, `midia_nao_suportada` e `turno_falhou`), `negociacao` (motivo `negociacao`), `outros`. Os motivos do sistema são exatos; o texto livre da IA cai em `pedido_cliente` se contiver trechos como "pediu", "falar com", "atendente", "humano" (sem acento, minúsculas) |
| `tokens` | Entrada, saída, cache lido, cache escrito, total, chamadas |
| `custo` | `total_usd`, `completo`, `modelos_sem_preco`, `por_modelo` |
| `erros` | Total, LLM, ferramentas, limite de iterações, respostas descartadas, LLM por tipo |
| `ferramentas` | Execuções e erros por ferramenta do agente, mais usadas primeiro |
| `modelos_procurados` | Top 10 de aparelhos (leads distintos que consultaram estoque ou registraram interesse), agrupados sem diferenciar maiúsculas |
| `mapa_horario` | Mensagens **recebidas** por dia da semana (0 = segunda) e hora local; só células com mensagens |
| `series` | Um ponto por dia do período, inclusive dias zerados |
| `fora_do_horario` | Spec 053: o ganho fora do horário (seção abaixo); `null` se a loja não cadastrou a grade do horário |

#### Ganho fora do horário (spec 053)

**Visão leiga:** responde "quanto a IA atendeu enquanto a loja estava fechada?". O dono vê a faixa do topo do Desempenho ([painel.md](../painel.md#tela-desempenho-desempenho)); a definição de cada número está em [desempenho.md](../desempenho.md#ganho-fora-do-horário-a-faixa-do-topo).

```mermaid
sequenceDiagram
    participant UI as Desempenho
    participant R as http/metricas.py
    participant M as MetricasAgente
    participant H as LeitorHorarioLojaSql
    participant L as LeitorMetricasSql
    participant D as domain/fora_do_horario
    UI->>R: GET /lojas/{id}/metricas?de=&ate=
    R->>M: executar(loja_id, de, ate)
    M->>H: horarios(loja_id) (perfil_loja.horarios)
    alt sem grade (GradeLoja.de_mapa = None)
        M-->>R: fora_do_horario = None
    else com grade
        M->>L: atividade_ia(periodo) e atividade_ia(anterior)
        L-->>M: respostas da IA, leads com acordo, handoffs
        M->>D: resumir_fora_do_horario(grade, ...) por período
        D-->>M: conversas, acordos, prontos, espera e tempo de resposta médios
        M-->>R: ForaDoHorarioResultado (7 Indicadores com variação)
    end
```

- **Consulta nova** (`LeitorMetricasSql.atividade_ia`, SQL cru): uma linha por resposta da IA do período (`mensagens` com `autor = 'ia'` e `direcao = 'saida'`), com a **última mensagem do cliente antes dela** por `LEFT JOIN LATERAL` (aproveita `ix_mensagens_conversa_id_criado_em`), mais os leads com acordo (mesmo critério do KPI `acordos_fechados`, extraído para `_ACORDO_FECHADO`) e os handoffs datados (`dono_mudou` com motivo). O SQL só traz linhas; a conta é do domínio.
- **Dois períodos:** o atual e o anterior passam pela mesma `atividade_ia` e pela mesma grade (a de hoje). A `fatia` divide pelas `conversas_ativas` de cada período (já vindas de `totais`).
- **Os 7 indicadores** de `ForaDoHorarioSchema`: `conversas`, `acordos`, `taxa_conversao` (acordos / conversas), `fatia` (conversas / conversas ativas), `espera_media_ms`, `tempo_resposta_media_ms` e `prontos_vendedor`. Razões sem denominador e médias sem amostra são `null` (nunca zero inventado); durações em ms inteiros; razões com 4 casas.
- **Fiação:** `get_metricas_agente` (`infra/dependencias.py`) passa a montar `MetricasAgente(RepositorioLojasSql, LeitorMetricasSql, LeitorHorarioLojaSql)`; o terceiro argumento é obrigatório (os testes unitários usam o `HorarioFalso` de `test_metricas.py`).

Arredondamentos de apresentação (`schemas_metricas.py`): razões e latências como `float` com 4 casas; dinheiro em US$ como `Decimal` com 6 casas e no mínimo 2 (`2.00`, `0.006007`). O custo nunca é arredondado no domínio.

Guia de uso da tela: [../desempenho.md](../desempenho.md). Preços e custo por conversa: [../custos.md](../custos.md).

### OpenAPI exportado e cliente TypeScript

```mermaid
graph LR
    A["Rotas FastAPI + schemas Pydantic<br/>(inclui os 4 eventos SSE)"] -->|gerar_openapi| B["OpenAPI JSON"]
    B -->|"scripts/exportar_openapi.py"| C["frontend/src/lib/api/openapi.json"]
    C -->|"npm run gerar:api (openapi-typescript)"| D["frontend/src/lib/api/schema.d.ts"]
    D --> E["cliente.ts (openapi-fetch) + eventos.ts"]
    T["test_openapi.py<br/>(unit)"] -.->|"quebra se openapi.json estiver defasado"| C
```

- `gerar_openapi` (`openapi.py`) acrescenta ao OpenAPI padrão: (1) o schema `EventoPainel` (união discriminada por `evento`) e seus `$defs`, porque nenhuma rota devolve esses eventos como JSON e, sem isso, o cliente TS não os tipa; (2) o security scheme `sessao` (`apiKey` em cookie `sessao`) aplicado a toda operação cujo caminho começa com `/lojas/{loja_id}`. O resultado é guardado em `app.openapi_schema`.
- Para atualizar após mudar rota/schema: `cd backend && uv run python scripts/exportar_openapi.py && cd ../frontend && npm run gerar:api` (também `npm run exportar:openapi` no frontend). O teste `backend/tests/unit/test_openapi.py::test_openapi_do_frontend_esta_em_dia` compara byte a byte (JSON indentado, `sort_keys=True`, `ensure_ascii=False`) e falha se o arquivo estiver desatualizado. O script também aceita um caminho de destino como argumento.
- `schema.d.ts` é arquivo **gerado**: não edite à mão.

### Erros (`erros.py`)

Todos devolvem `{"erros": [{"caminho", "mensagem"}], ...}`. O handler de `RequestValidationError` traduz os erros do Pydantic (`missing` -> "Campo obrigatório."; tipo/parsing -> "Valor inválido.") e inclui `detail` **sem** o campo `input` (a resposta nunca devolve o valor enviado, que pode ser segredo).

| Exceção | HTTP | `caminho` |
|---|---|---|
| `ErrosDeValidacao`, `RequestValidationError` | 422 | caminho do campo |
| `CredenciaisInvalidas`, `SessaoInvalida` | 401 | `credenciais`, `sessao` |
| `LojaNaoAutorizada` | 403 | `loja_id` |
| `AdminNaoAutorizado` (rotas `/admin/*`, [auth.md](auth.md)) | 403 | `admin` |
| `MuitasTentativas` | 429 (+ `Retry-After`) | `login` |
| `TrocaSenhaInvalida` | 400 (+ `motivo`) | `senha_atual`/`senha_nova` |
| `LojaNaoEncontrada`, `LeadNaoEncontrado`, `VendedorNaoEncontrado`, `MidiaNaoEncontrada` | 404 | `loja_id`, `lead_id`, `vendedor_id`, `nome` |
| `MovimentoEtapaInvalido` | 409 | `etapa` |
| `ConflitoDono` | 409 | `dono` |
| `OnboardingIncompleto` | 409 (um erro por pendência) | `onboarding` |
| `TransicaoInvalida` (onboarding: "Onboarding já enviado." / "A loja já foi liberada: as respostas do negócio ficam só para consulta.") | 409 | `onboarding` |
| `LojaSemChaveErp`, `ConexaoErpNaoConfigurada`, `CofreIndisponivel`, `CredencialInvalida` (422) e erros de integração do ERP | 409 / 422 / 502 / 503 | `erp`, `conexao`, `chave` |
| `SessaoSimuladorNaoEncontrada` (depuração do Simulador, [simulador.md](simulador.md)) | 404 | `sessao` |
| `ViolacaoNaoEncontrada` (API da qualidade da IA, [qualidade-ia.md](qualidade-ia.md)) | 404 | `violacao_id` |
| `ApontamentoInvalido` (422, `caminho` = o campo), `MensagemNaoApontavel` (422), `ApontamentoTravado` (409 com `codigo: "apontamento_travado"`), `LimiteDeRegras` (409 com `codigo: "limite_regras"`), `ApontamentoNaoEncontrado`, `MensagemNaoEncontrada` e `RegraNaoEncontrada` (404) ([apontamentos.md](apontamentos.md)) | 422 / 409 / 404 | `correcao`, `motivo`, `regra`, `nota`, `situacao`, `mensagem_id`, `apontamento_id`, `regra_id` |
| Cadastro do ERP (spec 049, [cadastro-erp.md](cadastro-erp.md)): `LojaSemConexaoErp` (409 `codigo: "sem_conexao_erp"`), `PendenteJaResolvido` (409 `ja_resolvido`), `ConfirmacaoIncompleta` (422 `confirmacao_incompleta`, com a lista `motivos`), `ItemNaoImportado` (404 `item_nao_importado`), `NaoEstavaIgnorado` (404 `nao_ignorado`) | 409 / 422 / 404 | `erp`, `erp_produto_id`, `confirmacao`, `sku` |
| `TipoMidiaNaoSuportado` | 415 | `arquivo` |
| `MidiaGrandeDemais` | 413 | `arquivo` |
| `ErroGateway` (Evolution/WhatsApp) | 502 | `whatsapp` |

### Script de dados de demonstração

`cd backend && uv run python scripts/popular_metricas_demo.py --loja <uuid> --dias 30 [--seed N] [--modelo M] [--remover] [--database-url URL]`.

Cria leads, conversas, mensagens e eventos **inventados** (`llm_uso`, `ferramenta`, `erro_llm`, `limite_iteracoes`, `resposta_descartada`, `etapa_mudou`, `dono_mudou`, `handoff_resumo`) com padrão por dia da semana e por hora, sem chamar LLM/STT/TTS/ERP. Marcação sem mudar o schema: telefone do lead `demo:NNNNNN` e `payload.demo = true` em cada evento; `--remover` apaga só isso (CASCADE leva conversas e mensagens). Determinístico por `--seed` (padrão 2026) e idempotente (remove o que criou antes de recriar). **Recusa bancos de teste** (porta 5433 ou nome `teste*`) fora de `--permitir-banco-de-teste` (flag da suíte de testes). Para o painel mostrar a comparação com o período anterior, use `--dias 60`. **Escreve no banco**: use só na loja de demonstração. Ver [../desempenho.md](../desempenho.md).

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    FE["Frontend<br/>(kanban, inbox, desempenho)"] -->|REST| Rotas["http/painel.py<br/>http/metricas.py"]
    FE -->|"SSE (EventSource)"| SSE["GET /lojas/ID/eventos<br/>http/sse.py"]
    Rotas --> CP["CasosPainel"]
    Rotas --> MA["MetricasAgente"]
    CP --> RP["RepositorioPainelSql"]
    CP --> CH["CasosHandoff<br/>(atendimento-handoff)"]
    CP --> Canais["CanalPort: webchat, whatsapp<br/>(canais)"]
    CP --> Pub["PublicadorPainelBarramento"]
    MA --> LM["LeitorMetricasSql<br/>(eventos, leads, mensagens)"]
    LM --> PG[("Postgres")]
    RP --> PG
    Pub -->|PUBLISH painel:LOJA| Redis[("Redis")]
    Redis -->|SUBSCRIBE| SSE
    Worker["Worker / agente"] -->|"EventoMensagemNova, EventoEtapaMudou"| Pub
    Canal["ReceberMensagem, WhatsApp, followup"] -->|"MensagemNova"| Pub
    Handoff["CasosHandoff, NotificarVendedor,<br/>PausarIAProvisorio"] -->|"DonoMudou"| Pub
    Agente["Agente (eventos de auditoria<br/>llm_uso, ferramenta...)"] --> PG
```

- O agente grava os eventos técnicos (`llm_uso`, `ferramenta`, `erro_llm`...) que as métricas consomem ([agente.md](agente.md)).
- Fiação: `get_casos_painel` e `get_barramento` em `backend/app/infra/dependencias.py`; `montar_casos_painel` em `backend/app/infra/composicao.py:329`; `get_metricas_agente` monta `MetricasAgente(RepositorioLojasSql, LeitorMetricasSql)` ([nucleo-backend.md](nucleo-backend.md)).
- O Simulador reaproveita `CasosPainel.detalhe` e `ConsultarRastro` (e o `LeitorRastroSql`) na rota de depuração `GET /lojas/{id}/simulador/sessoes/{sessao}/depuracao` ([simulador.md](simulador.md)); o rastro lido é o mesmo do "Ver rastro" de Conversas.
- Uso do painel pelo lojista, passo a passo: [../painel.md](../painel.md).

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

| Item | Efeito no módulo |
|---|---|
| `REDIS_URL` | Barramento do SSE (pub/sub) |
| `DATABASE_URL` | Leituras/gravações do painel e agregações de métricas |
| `CORS_ORIGINS` | Origens do painel; o SSE exige credenciais |
| `PAINEL_URL` | Base do link `/conversas?lead=<id>` enviado ao vendedor no handoff (não afeta as rotas) |
| `LLM_MODEL` | Modelo registrado nos eventos `llm_uso`; precisa estar em `PRECOS` para o custo ser calculado |
| Config da loja | Teto de desconto e demais regras **não** afetam esta API; mas o perfil da loja entra no acordo exibido no resumo do handoff ([config-loja.md](config-loja.md)) |

Constantes de código: `HEARTBEAT_S = 15` (`sse.py`), `LIMITE_EVENTOS = 200` (`db/painel.py`), `DIAS_PADRAO = 30` e `LIMITE_DIAS = 366` (`application/metricas.py`), `LIMITE_MODELOS_PROCURADOS = 10` (`db/metricas.py`), fuso fixo UTC-3 (`domain/metricas.py`).

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/integration/test_detalhe_lead_fatos.py` | `fatos_cliente` no detalhe do lead (spec 075) |
| `backend/tests/unit/application/painel/test_casos_de_uso.py` | Kanban (5 etapas, agrupamento, ordem), detalhe, mover etapa (válido/mesma etapa/venda fechada final), assumir/devolver (idempotência, conflito, outra loja), resetar (inclusive com barramento fora do ar), enviar mensagem (exige assumir, canal sem adaptador, falha do publicador) |
| `backend/tests/unit/application/painel/test_pausar_ia.py` | Pausa provisória da IA |
| `backend/tests/unit/adapters/test_publicador_painel.py` | Tópico por loja, JSON do evento, sem vazamento entre lojas |
| `backend/tests/unit/adapters/test_sse.py` | Heartbeat, desconexão do cliente fecha a fonte (inclusive sob cancel scope do Starlette), headers |
| `backend/tests/unit/application/test_metricas.py` | KPIs, variação, período, custo sem preço, séries completas e, na spec 053, o bloco `fora_do_horario` (taxas, comparação com o período anterior, loja sem grade devolve `None`) |
| `backend/tests/unit/test_openapi.py` | Rotas no OpenAPI, união de eventos SSE, `openapi.json` do frontend em dia |
| `backend/tests/unit/application/painel/test_casos_painel.py`, `backend/tests/unit/test_filtro_sse.py` | Recorte por papel, 404, assumir pelo login, vendedor do gerente com 0% e o filtro do SSE (cache, `DonoMudou`, evento desconhecido) |
| `backend/tests/unit/application/painel/test_pendencias.py`, `backend/tests/integration/test_painel_vistos.py`, `test_migration_0032.py` | Pendência por papel e por login com a porta em memória; `visto` e `pendencias` com Postgres (visto por login, admin não grava, 404 do vendedor, última mensagem, cada caminho que atribui e o gatilho, upgrade/downgrade da 0032) |
| `backend/tests/integration/test_painel_papeis.py`, `test_apontamentos_vendedor.py` | Rotas do painel e dos apontamentos com Postgres, como vendedor e como gerente |
| `backend/tests/unit/test_rotas_protegidas.py` | 401/403 em toda rota `/lojas/{loja_id}` e a lista `ROTAS_DE_EQUIPE` ([auth.md](auth.md)) |
| `backend/tests/integration/test_painel_api.py`, `test_painel_sql.py` | Rotas e repositório do painel com Postgres |
| `backend/tests/integration/test_barramento_redis.py` | Pub/sub real |
| `backend/tests/integration/test_metricas_api.py`, `test_metricas_sql.py` | Agregação SQL e rota de métricas (spec 053: `atividade_ia` com Postgres e o bloco `fora_do_horario` na resposta, com e sem grade) |
| `backend/tests/integration/test_popular_metricas_demo.py`, `backend/tests/unit/scripts/test_popular_metricas_demo.py` | Script de demonstração (determinismo, `--remover`, recusa de banco de teste) |
| `frontend/src/lib/api/eventos.test.ts` | `assinarEventosLoja` e interpretação dos eventos |

## Pegadinhas e dívidas técnicas

- **Rota SSE nunca usa dependência de banco com escopo de requisição.** Em `eventos` use só `get_lojas_antes_do_stream`; `get_lojas`/`get_session`/`get_casos_painel` seguram a conexão do pool enquanto a aba estiver aberta. Não há teste de varredura: só os testes de integração do pool (`test_painel_api.py`, `test_webchat_api.py`) cobrem as duas rotas existentes.
- **Docstring e `summary` do SSE estão desatualizados.** A rota `eventos` (`painel.py`) descreve "EtapaMudou, MensagemNova, DonoMudou", mas existe um quarto evento, `LeadRemovido`. O schema/OpenAPI estão corretos; só o texto de resumo ficou para trás.
- **O SSE não tem replay.** Redis pub/sub é "dispare e esqueça": eventos publicados com o cliente desconectado (queda de rede, reconexão do `EventSource`) **se perdem**; não há `id:` nem `Last-Event-ID`. Depois de reconectar, o frontend precisa recarregar o kanban/detalhe. Além disso, `BarramentoRedis.assinar` só faz `SUBSCRIBE` quando o iterador é consumido pela primeira vez, ao contrário do barramento em memória (que registra a fila na hora): há uma janela mínima entre abrir o stream e assinar.
- **A sessão não é revalidada num stream já aberto**: o SSE autentica uma vez; se a sessão expirar ou for encerrada, a conexão continua recebendo eventos da loja até cair ([auth.md](auth.md)).
- **Instagram sem envio pelo painel.** `montar_casos_painel` só registra adaptadores de webchat e WhatsApp. Para um lead de Instagram, `POST /mensagens` registra a mensagem do vendedor e devolve `enviada=false`; a UI precisa tratar esse caso (o cliente não recebe nada).
- **Entregar antes de registrar** em `enviar_mensagem`: se o canal entrega e o `INSERT` falha, o cliente recebe a mensagem mas o histórico do painel não a tem (e o vendedor pode reenviar, duplicando). O inverso (registrar e falhar a entrega) não ocorre porque o canal vai primeiro.
- **Reset é irreversível e multi-tabela** (`DELETE FROM leads` com CASCADE: conversas, mensagens, fichas, memória da IA; eventos viram `lead_id` nulo). Só há confirmação na UI; a API não tem trava. Os eventos que permanecem continuam contando nas métricas de volume/custo, mas deixam de contar nas que dependem de `lead_id` (por exemplo, funil e `DISTINCT lead_id`).
- **Funil de métricas olha `leads.criado_em`**, não a data da mudança de etapa: "quantos dos leads criados no período estão hoje em cada etapa". Um lead antigo que fechou venda agora não aparece no funil do período atual.
- **Detalhe do lead mistura eventos técnicos.** Os 200 eventos mais recentes incluem `llm_uso`/`ferramenta`; em conversas longas o histórico de `etapa_mudou`/`dono_mudou` antigo pode ser cortado da tela. Mensagens vêm sem limite (conversas muito longas aumentam a resposta).
- **Custo parcial.** Se `LLM_MODEL` não está em `PRECOS`, o custo total ignora esse modelo e a tela precisa mostrar o aviso `custo.completo = false` (em vez de zero). Ao trocar de modelo/provedor, atualize `PRECOS` junto.
- **Fuso fixo UTC-3** (`FUSO` não usa `zoneinfo`, por causa do Windows sem `tzdata`): se o Brasil voltar a ter horário de verão, o cálculo de início/fim do dia no Python fica 1 h errado (o SQL usa o fuso nomeado e acertaria).
- **`mover_etapa` aceita retroceder.** O domínio só bloqueia "mesma etapa" e sair de "venda fechada"; o agente automático nunca regride a etapa (`calcular_etapa`), mas o vendedor pode, e nada impede mover para `com_o_vendedor` sem handoff.
- **`popular_metricas_demo.py` escreve no banco** de verdade; a proteção contra banco de teste é por porta (5433) e nome (`teste*`), não por ambiente: rodar com `DATABASE_URL` de produção apontado por engano funciona (e o `--remover` só apaga o que ele criou).
- **O corpo extra `codigo` dos 409 de apontamentos não está no `ErrosSchema` (spec 033).** O `_corpo(..., codigo=...)` do handler acrescenta o campo, mas o schema do OpenAPI (`ErrosSchema`) só declara `erros`; o cliente TS gerado não o conhece. Quem precisa distinguir `apontamento_travado` de `limite_regras` lê o JSON cru ou decide pela rota.
- **A guarda de equipe sozinha não recorta nada.** `loja_autorizada_equipe` só deixa o vendedor passar; quem esconde a conversa alheia é o `CasosPainel` (404). Rota nova de conversa que devolva dados de lead precisa receber o `Solicitante` e chamar `_lead(..., solicitante)` ou `exigir_visivel`, senão o vendedor lê tudo. Chamada sem solicitante é "interna" (comandos do cliente, depuração do Simulador) e **não** recorta.
- **`get_solicitante` devolve `None` quando a autorização é liberada por override nos testes** (a fixture autouse): os testes de rota que não marcam `autenticacao_real` rodam sem recorte. O teste do recorte usa `test_painel_papeis.py` com sessão real.
- **O gerente "sem vendedor" só ganha vínculo no primeiro assumir** (e a sessão dele continua com `vendedor_id` nulo até o próximo login): por isso `_vendedor_de` lê o vínculo do banco, e o painel recarrega a identidade (`recarregarIdentidade`) depois do primeiro assumir. Um vendedor com 0% fica fora do rodízio de distribuição, mas aparece em Minha loja > Vendedores e nas listas de dono.
- **O filtro do SSE usa cache de 30 s por lead.** Uma conversa que passa a ser do vendedor por outro caminho que não emita `DonoMudou` (ex.: edição direta no banco) pode demorar até 30 s para o stream dele a mostrar; o `DonoMudou` normal invalida na hora.
- **A docstring do `eventos` continua listando só 3 eventos** e não cita o filtro por papel.
- **A `pendencia` do card só vem preenchida no `GET /leads` (spec 047).** `assumir`, `devolver`, `mover_etapa` e o card do detalhe usam `card_de(lead)` sem pendência: ela vem **vazia** (e o `assumir`/`devolver` passam pelo `CasosHandoff`, cujo `LeadRegistro` pode não trazer `ultima_mensagem_em`); quem consome precisa preservar o que já tinha na lista, como faz `mesclarCard`.
- **O visto grava com `commit` próprio (spec 047).** `VistosLeadSql.marcar_visto` faz `commit` na sessão; `assumir` e `enviar_mensagem` chamam depois da operação principal, então uma falha ao gravar o visto não desfaz o assumir/responder (a pendência fica "não vista" até o próximo `POST .../visto`).
- **`dados_de_pendencia` assume um login por vendedor (spec 047).** O visto do dono, para o "Nova (Ana)" do gerente, junta `leads_vistos` com `usuarios.vendedor_id = leads.vendedor_id`; vale porque `uq_usuarios_vendedor_id` garante um login por vendedor. Dois logins para o mesmo vendedor quebrariam essa junção.
- **Marco das mensagens não vistas (spec 047).** O servidor conta as mensagens do cliente depois de `COALESCE(visto, vendedor_atribuido_em)`, mas o domínio usa o **maior** dos dois (`pendencia_de`): a consulta traz instantes a mais (as anteriores à atribuição, quando há visto antigo) e o domínio descarta o excesso. Mudar um lado sem o outro desalinha o contador.
- **O gerente sem vendedor ligado não tem "minhas" (spec 047).** `vendedor_do_login` nulo: ele não recebe `nova` nem `nao_vistas`, só `aguardando_sem_vendedor` (vale para todos) e `nova_do_vendedor`. O vínculo nasce no primeiro "assumir" dele.
- **A grade de hoje lê o passado (spec 053).** O ganho fora do horário aplica o `perfil_loja.horarios` atual aos até 366 dias do período e do anterior; mudar o expediente muda o resultado de períodos antigos. O bloco é `null` quando a grade não é canônica inteira (`GradeLoja.de_mapa` devolve `None`, a mesma regra de "cadastrado" da tela de Ajustes): um mapa misto (alguns dias no formato canônico, outros em texto livre) não vira grade parcial, mostra o convite (revisão do PR #491).
- **`atividade_ia` traz uma linha por resposta da IA do período (spec 053).** Com o período máximo (366 dias, duas vezes) o volume pode ser grande; a conta roda em memória no `fora_do_horario`. O índice `ix_mensagens_conversa_id_criado_em` sustenta o `LATERAL`, mas não há medição de produção registrada.
- **Aberta só pelo relógio, sem feriado (spec 053).** `fora_do_horario` não olha a observação nem feriados; "fechado por feriado" não entra na contagem.
- **O SQL do Desempenho exclui o Simulador por subconsulta (spec 057).** `_LEADS_REAIS`, `_MENSAGENS_REAIS` e `_EVENTOS_REAIS` (`LeitorMetricasSql`) acrescentam `canal <> :canal_teste` ou um `NOT IN` sobre `conversas`/`leads` da loja do canal `webchat` (`CANAL_SIMULADOR`, de `db/simulador.py`; a consulta de respostas da IA usa `c.canal <> :canal_teste` no join que já existia). Evento sem `lead_id` (ou de lead apagado) continua contando, como antes. Os leads `demo:` de `popular_metricas_demo.py` em `webchat` (~20%) também somem do Desempenho, ao contrário do que a tech-spec 057 supunha.
- **`detalhe` e `obter_lead` não filtram a conversa de teste (spec 057).** Só `kanban`, `leads` e `pendencias` passam por `_visiveis`; a barra de depuração e o `?lead=<id>` continuam abrindo o lead do Simulador. Método novo que liste leads precisa chamar `_visiveis`, senão a conversa de teste volta a aparecer.
- **`DonoMudou` e `LeadRemovido` do Simulador ainda chegam ao painel (spec 057).** Passam sempre (sem conteúdo): o painel aberto recarrega a lista, que já vem sem a conversa de teste. É um recarregamento à toa a cada handoff do simulador, aceito na spec.
- **O filtro do SSE agora consulta o lead também para gerente e admin (spec 057).** Cada evento de conteúdo de um `lead_id` novo (ou com cache vencido) abre uma sessão curta; o cache de 30 s absorve. O admin geral tem `papel=None` no filtro e vê toda conversa real.
- **`RepositorioPainelEmMemoria.adicionar_lead` tem `canal=Canal.WEBCHAT` por padrão (`application/painel/memoria.py:86`).** Com a spec 057 isso virou armadilha: um teste novo que cria lead sem passar o canal cria uma conversa de teste, invisível em Kanban, lista e pendências. Os testes existentes passaram a informar `canal=Canal.WHATSAPP`; quem escreve teste novo deve fazer o mesmo.

## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — handlers 409 de `OnboardingIncompleto`/`TransicaoInvalida` em `erros.py`; as rotas do onboarding e do simulador ficam em [onboarding.md](onboarding.md) (#148) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — handler 404 de `SessaoSimuladorNaoEncontrada` em `erros.py`; a rota de depuração reaproveita `CasosPainel.detalhe` e `ConsultarRastro` (#161) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md) — handlers 403 de `EquipeNaoAutorizada` e 404 de `ViolacaoNaoEncontrada` em `erros.py` (#274, #276) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md) — `loja_autorizada` passa a aceitar o admin geral só para leitura nas rotas do painel; handlers 409/404 com `codigo` para `/admin/lojas` e `AdminNaoAutorizado` no lugar de `EquipeNaoAutorizada` (#285, #286, #287) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md) — os motivos `midia_nao_suportada` e `turno_falhou` entram em `falha_tecnica` em `domain/metricas.py` ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [033-erros-apontados](../specs/033-erros-apontados/prd.md) — handlers 422, 409 (com `codigo`) e 404 dos apontamentos e das regras da equipe em `erros.py` ([tech-spec](../specs/033-erros-apontados/tech-spec.md)).
- [046-logins-papeis](../specs/046-logins-papeis/prd.md) — `CasosPainel` com `Solicitante` (recorte, 404, assumir pelo login, vendedor do gerente), `filtro_eventos.py`, rotas do painel e dos apontamentos em `loja_autorizada_equipe`, `AssumirIn.vendedor_id` opcional (EQ-333, EQ-335) ([tech-spec](../specs/046-logins-papeis/tech-spec.md)).
- [047-conversas-atendente](../specs/047-conversas-atendente/prd.md) — `GET /leads/pendencias`, `POST /leads/{id}/visto` (`router_visto`, `loja_autorizada_equipe_admin_altera`), `CardLead.ultima_mensagem_em` e `pendencia`, porta `VistosLead`/`VistosLeadSql`, `leads_vistos` e `vendedor_atribuido_em` (migration 0032) ([tech-spec](../specs/047-conversas-atendente/tech-spec.md)).
- [049-telas-cadastro-erp](../specs/049-telas-cadastro-erp/prd.md) — cinco handlers novos em `erros.py` para o cadastro do ERP, todos com `codigo` estável para a tela ([tech-spec](../specs/049-telas-cadastro-erp/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md) — bloco `fora_do_horario` em `GET /metricas` (`MetricasAgente`, `LeitorMetricasSql.atividade_ia`, `LeitorHorarioLojaSql`, `ForaDoHorarioSchema`) ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [057-simulador-fora-do-painel](../specs/057-simulador-fora-do-painel/prd.md) — `e_conversa_de_teste` aplicada em `CasosPainel._visiveis`, no filtro do SSE de todo papel (`FiltroEventosPainel`, `dono_do_lead` devolvendo o canal) e em `LeitorMetricasSql` (EQ-437, EQ-438, EQ-439) ([tech-spec](../specs/057-simulador-fora-do-painel/tech-spec.md)).
- [070-estado-so-do-turno](../specs/070-estado-so-do-turno/prd.md) — `ChamadaLLMRastroSchema.estado_lido` (texto que a IA leu em cada chamada; nulo em rastro antigo) na resposta de `GET /leads/{id}/rastro` e na depuração do simulador (tarefa EQ-483, subtarefa EQ-538) ([tech-spec](../specs/070-estado-so-do-turno/tech-spec.md)).
- [075-memoria-da-pessoa](../specs/075-memoria-da-pessoa/prd.md): `DetalheLead.fatos_cliente`, `FatoClienteLead` e `FatoClienteLeadSchema` em `GET /leads/{lead_id}` (tarefa EQ-484, subtarefa EQ-577) ([tech-spec](../specs/075-memoria-da-pessoa/tech-spec.md)).
