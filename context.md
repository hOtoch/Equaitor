# Agente de Atendimento Mobile — Contexto do Projeto

> Documento vivo. É a fonte da verdade do plano, das decisões e do status.
> Atualizado ao final de cada milestone (ver seção **Status**).

---

## 1. O desafio

Processo seletivo: construir uma IA que atende leads de lojas de celular (foco em iPhone, com troca do usado) e entrega a venda pronta para o vendedor.

### Obrigatório
1. Atender o lead e entender qual aparelho ele quer.
2. Consultar o estoque (planilha ou API simulada — aqui: porta + adaptadores, incluindo um ERP simulado).
3. **Só passar preço depois de qualificar**: avaliar o usado (tela, vidro traseiro, carcaça, bateria), saber a data da compra e a forma de pagamento.
4. Calcular o valor do usado pela tabela de descontos.
5. Passar a conversa para o vendedor com resumo do atendimento, com opção de **assumir** e de **devolver para a IA**.
6. Mover o lead num kanban: `Novo contato → Interesse identificado → Interesse qualificado → Com o vendedor → Venda fechada`.

Canal: WhatsApp (Evolution API) **e** chat web (simulador no painel).

### Diferenciais (em ordem de prioridade)
1. Ler foto do aparelho / print da saúde da bateria.
2. Resposta em áudio (e entender áudio recebido).
3. Distribuição de leads por porcentagem entre vendedores.
4. Follow-up automático.
5. Instagram (só adaptador + documentação; revisão do app Meta não cabe no prazo).

### Entrega
- Repositório com o código (este).
- Link funcionando **ou** vídeo de até 10 min.
- README com: arquitetura e stack (e por quê), custo por conversa e estimativa para 1 mil e 10 mil leads/mês, plano para Black Friday, como colocar uma loja nova no ar em menos de 1 dia.

### Agenda
| Data | Evento |
|---|---|
| Qui 2026-11-19 | Início |
| Sáb 2026-11-21 | Call de 15 min (mostrar andamento: conversa ponta a ponta no chat web + kanban) |
| Seg 2026-11-23 12:00 | **Entrega** |
| Seg 2026-11-23 tarde | Apresentação de 30 min — o avaliador testa a IA ao vivo como cliente |
| Sex 2026-11-27 | Black Friday real (usar como argumento no README) |

### Confidencialidade
O material recebido (vídeo do benchmark, formulários de onboarding, vídeo/PDF da metodologia) é confidencial: serve só como referência de fluxo. **Não copiar telas nem prompts, não commitar esse material.** A metodologia de atendimento do agente é nossa. As planilhas modelo recebidas definem regras de negócio (abaixo); recriamos nossos próprios modelos de importação.

---

## 2. Tese central

**A IA conduz a conversa; o código decide.**

- O LLM conversa, extrai dados para a ficha e chama ferramentas.
- O LLM **nunca** calcula preço, **nunca** move o kanban, **nunca** decide se pode passar preço.
- A trava de preço está nas ferramentas: `calcular_pagamento` / `avaliar_troca` com preço final recusam enquanto a ficha de qualificação estiver incompleta, devolvendo a lista de pendências.
- Consequência: um modelo barato é suficiente → custo por conversa baixo. Escolha do modelo feita por eval, não por achismo.

---

## 3. Regras de negócio (das planilhas modelo)

### 3.1 Tabela de troca (upgrade)
Uma linha por **modelo + capacidade**. Colunas: valor sem detalhes (R$), desconto tela/vidro frontal, desconto vidro traseiro, desconto carcaça marcada, desconto bateria, limite de bateria (%).

- `valor_troca = valor_sem_detalhes − Σ descontos dos problemas relatados`.
- Desconto de bateria só se aplica quando a saúde está **abaixo** do limite (%).
- `0` = problema não desconta. `SEM` = loja não dá valor pelo WhatsApp para aquele problema → resultado "avaliação na loja".
- Capacidade que não está na tabela → usa a **menor capacidade mais próxima**.
- Sempre "avaliação na loja": peça já trocada ou outro defeito (Face ID, **câmera**, alto-falante…), outra marca (a menos que a aba "Outras marcas" esteja preenchida), modelo fora da tabela, valor final ≤ 0.
- A tabela **não tem coluna de câmera**: defeito de câmera cai na regra "outro defeito" → loja.
- Exemplo: iPhone 16 128GB, tela trincada, bateria 79% (limite 80) → 3.100 − 600 − 190 = **R$ 2.310**.
- A avaliação do WhatsApp é **pré-análise**; o valor final é confirmado na loja com o aparelho em mãos. O sistema **não diz** isso ao cliente nem manda a IA dizer (decisão do dono, 2026-12-23, spec 079).

### 3.2 Taxas da maquininha
- Taxa (%) por número de parcelas (1 a 21 + débito) e por bandeira (Mastercard, Visa, Elo, Hipercard, Amex).
- "igual" numa bandeira → usa a taxa da Mastercard.
- `parcela = (preço − desconto − troca − entrada) × (1 + taxa/100) ÷ n`.
- Exemplo: R$ 4.830 em 12x a 10,54% → 4.830 × 1,1054 ÷ 12 = **R$ 444,92**.

### 3.3 Regras de preço (por loja)
- Máximo de parcelas (ex.: 18).
- Repassa taxa ao cliente? (sim/não).
- Desconto Pix/dinheiro (% ou R$, ou "preço à vista já é o Pix").
- Desconto máximo por cliente (ex.: R$ 100), liberado em degraus (ex.: de 50 em 50).
- "Oportunidade única": se a compra prevista está a mais de N dias (ex.: 14), oferecer R$ X (ex.: 100) para antecipar. → **"data da compra" = quando o cliente pretende comprar** (premissa; confirmar com o recrutador).
- Aceita entrada + parcelas no cartão? (sim/não).

### 3.4 Ficha de qualificação (pré-requisito para preço)
Campos obrigatórios:
- Aparelho desejado: modelo, capacidade (cor opcional), item do estoque confirmado.
- Usado (se houver troca): modelo, capacidade, tela, traseira, carcaça, saúde da bateria (%). Câmera, outros defeitos e peça trocada não são perguntados: só contam se o cliente contar. Modelo/capacidade sem valor na tabela da loja dispensa as perguntas de estado (avaliação na loja, avisada na hora).
- Data prevista da compra.
- Forma de pagamento: Pix/dinheiro, cartão (n parcelas, bandeira), entrada + cartão.

"Sem troca" é uma resposta válida (pula o bloco do usado).

### 3.5 Kanban (derivado, nunca decidido pelo LLM)
| Etapa | Gatilho |
|---|---|
| Novo contato | primeira mensagem |
| Interesse identificado | aparelho desejado definido **e** estoque consultado |
| Interesse qualificado | ficha de qualificação completa |
| Com o vendedor | handoff (automático após preço/intenção de fechar, pedido do cliente, ou vendedor assume) |
| Venda fechada | só o vendedor marca |

Etapas não regridem automaticamente; movimentos manuais no painel respeitam as regras.

### 3.6 Handoff
- Toda conversa tem um **dono**: `ia` ou `vendedor:<id>`.
- **Assumir**: IA silencia. Mensagens do vendedor pelo painel ou direto no celular (Evolution `fromMe`) também pausam a IA.
- **Devolver**: IA volta e lê o que o vendedor falou antes de continuar.
- Resumo do handoff gerado a partir da ficha estruturada + últimas mensagens (aparelho, valor da troca, pagamento, objeções, próximo passo).

---

## 4. Arquitetura

```
 WhatsApp (Evolution) ─┐
 Chat web (simulador) ─┼─► CanalPort (adaptadores) ─► Webhook/API (responde rápido, só enfileira)
 Instagram (futuro)  ──┘                                   │
                                                           ▼
                                  Fila Redis + buffer ~4s por conversa + lock por conversa + idempotência
                                                           │
                                                           ▼
                  ┌──────────── Worker: orquestrador da conversa ───────────────┐
                  │ dono == vendedor? → só persiste                             │
                  │ LLMPort (Claude) + ferramentas → casos de uso → domínio     │
                  │ ficha atualizada → etapa do kanban recalculada              │
                  └──────────────────────────────────────────────────────────────┘
                                                           │
                              Postgres (multi-loja: store_id em tudo) ── SSE ──► Painel Next.js
                                                                                 (kanban, inbox,
                                                                                  onboarding, simulador)
```

### 4.1 Camadas (Clean Architecture / Ports & Adapters)
```
backend/app/
  domain/         # regras puras: dinheiro, troca, pagamento, desconto, ficha, kanban, distribuição. Zero IO.
  application/    # casos de uso + portas (Protocol): EstoquePort, LLMPort, CanalPort, RepositorioPorts, STTPort, TTSPort, RelogioPort
  adapters/
    inbound/      # FastAPI routers, webhooks (Evolution), SSE
    outbound/     # db (SQLAlchemy), estoque (planilha, erp_simulado), llm (anthropic, fake), canal (evolution, webchat), audio
  infra/          # settings, container de dependências, workers (arq), logging
services/erp-mock/ # ERP simulado (FastAPI separado)
frontend/          # Next.js (painel)
infra/             # docker-compose, k6
```
Regra de dependência: `domain` não importa nada do projeto; `application` importa só `domain`; `adapters`/`infra` implementam portas. Verificada por `import-linter` no CI.

### 4.2 Portas principais
| Porta | Adaptadores |
|---|---|
| `EstoquePort` (`buscar`, `obter`) | `PlanilhaAdapter`, `ErpSimuladoAdapter`, (futuro: Bling/Tiny/…) + decorator `EstoqueResiliente` (cache, retry, timeout, fallback) |
| `LLMPort` | `AnthropicAdapter` (principal + modelo reserva), `FakeLLM` (testes) |
| `CanalPort` | `WebChatAdapter`, `EvolutionAdapter`, (`InstagramAdapter` esqueleto) |
| `STTPort` / `TTSPort` | adaptador de API + fake |
| Repositórios | SQLAlchemy + in-memory (testes) |
| `FonteEstoqueErp` / `PedidoPort` (M8) | Mercado Phone via MCP (`ClienteMercadoPhone`) + fake |

ERP definido: **Mercado Phone** (M8). A plataforma expõe um servidor MCP; o backend fala com ele direto, com allowlist de ferramentas, e a IA nunca recebe as ferramentas do MCP. O estoque é **sincronizado** para o `estoque_local` (cron no worker), então o agente continua lendo banco → planilha → resiliente; antes da proposta o SKU é conferido ao vivo. No handoff o lead vira cliente e a proposta vira orçamento no ERP (desligado por padrão). Capacidades opcionais declaradas (`suporta_reserva`, `suporta_webhook`). Todos os adaptadores de estoque passam na **mesma suíte de testes de contrato**.

### 4.3 Painel web
- Next.js (App Router) + TypeScript + Tailwind + **shadcn/ui** como base do design system; tokens em CSS variables; `DESIGN.md` é a fonte da verdade visual.
- Telas: Kanban, Inbox (conversa + ficha + Assumir/Devolver), Onboarding (assistente com grades editáveis + importar xlsx), Simulador de cliente, Configurações.
- Tempo real via SSE do backend.
- Onboarding (loja nova < 1 dia): dados da loja/tom → vendedores e % → regras de preço → taxas → tabela de troca → estoque/ERP + mapeamento de SKU → conectar WhatsApp (QR) → conversa de teste. A config é lida a cada turno: mudou no painel, a IA usa na próxima mensagem.

---

## 5. Stack

| Camada | Escolha | Por quê |
|---|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, uv | Async para webhooks/LLM, ecossistema de IA, familiaridade |
| Persistência | Postgres 16, SQLAlchemy 2 async, Alembic | Multi-loja, transações, JSONB para ficha |
| Fila | Redis + arq | Debounce, lock e ordem por conversa, escala horizontal |
| LLM | Anthropic SDK — `claude-sonnet-5-5` vs `claude-haiku-5-5` decidido por eval (configurável por env) | Tool use, visão, prompt caching, fallback de modelo |
| Painel | Next.js + TS + Tailwind + shadcn/ui, TanStack Query, dnd-kit, Vitest + Testing Library | Produtividade, design system consistente |
| WhatsApp | Evolution API (Docker) | Grátis, `fromMe` para pausar IA. Risco: não oficial → chip secundário |
| Testes | pytest, pytest-asyncio, hypothesis (domínio), Vitest, k6 (carga) | TDD |
| Qualidade | ruff, mypy, import-linter, ESLint, GitHub Actions | Erros pegos cedo |
| Execução | docker-compose (Docker no WSL) — roda local na apresentação; túnel (cloudflared/ngrok) só se precisar de link | Simples e reprodutível |

---

## 6. Infra e capacidade

Gargalo **não** é CPU (LLM e STT são APIs): é rate limit do LLM e risco de bloqueio do número WhatsApp.

| Cenário | Máquina |
|---|---|
| Demo / até ~10 mil leads/mês | 2 vCPU, 4 GB RAM, 20–40 GB SSD |
| Black Friday | 4 vCPU, 8 GB, Postgres gerenciado, 2+ workers |
| Muitas lojas | Evolution em máquina própria a partir de dezenas de números |

Conta de pico (estimativa): 1.000 leads/dia numa loja → ~12 mil mensagens; pico de 20% numa hora ≈ 40 msg/min; ~6 s por chamada ao LLM → ~6 chamadas simultâneas.

## 7. Custos
**Medido no eval real de 2026-11-21 (ver `docs/custos.md`):** Haiku 5.5 ~US$ 0,004/conversa (14/15 cenários), Sonnet 5.5 ~US$ 0,079/conversa (amostra de 3); com áudio e infra, 1 mil leads/mês ≈ US$ 29–59 (Haiku) e 10 mil ≈ US$ 130–190 (Haiku). A tabela abaixo é a estimativa original, mantida como histórico.

Premissas originais: ~12 mensagens do cliente, ~18 chamadas ao LLM por conversa, ~7k tokens de entrada (maior parte em cache) e ~400 de saída por chamada.

| Modelo | Preço (US$/MTok in/out) | Por conversa | 1 mil leads/mês | 10 mil leads/mês |
|---|---|---|---|---|
| Haiku 5.5 | 0,10 / 0,50 | ~US$ 0,008 | ~US$ 8 | ~US$ 80 |
| Sonnet 5.5 | 2 / 10 (cache read 0,10) | ~US$ 0,14 | ~US$ 140 | ~US$ 1.400 |

+ infra (~US$ 20–50/mês), áudio (STT/TTS — conferir preço), WhatsApp (self-hosted sem custo por mensagem; API oficial cobra templates de follow-up).

## 8. Plano Black Friday
- Webhook só enfileira; workers escalam horizontalmente; lock por conversa mantém ordem.
- LLM: retry com backoff → modelo reserva → "já te respondo" + vendedor.
- k6 simulando 10× o volume; métricas de latência, fila e custo.
- Estoque em cache curto + confirmação antes do preço; pesos de distribuição ajustáveis ao vivo.
- Sentry + logs estruturados com custo por conversa (Sentry ainda não integrado).
- Resultado do k6 e plano ampliado: `docs/black-friday.md` (10× sem perda/duplicação; 2 workers aguentam 10× no LLM simulado; produção estimada em 3–4 workers).

---

## 9. Milestones

| # | Milestone | Branch | Meta de data | Status |
|---|---|---|---|---|
| M0 | Fundações | `milestone/m0-fundacoes` | 2026-11-20 | ✅ concluído (PR #45) |
| M1 | Motor de preço (domínio) | `milestone/m1-motor-de-preco` | 2026-11-20 | ✅ concluído (PR #47) |
| M2 | Configuração da loja e estoque | `milestone/m2-loja-e-estoque` | 2026-11-20 | ✅ concluído (PR #48) |
| M3 | Agente conversacional | `milestone/m3-agente` | 2026-11-21 | ✅ concluído (PR #50) |
| M4 | Painel web | `milestone/m4-painel` | 2026-11-21 | ✅ concluído (PR #51) |
| M5 | Handoff, WhatsApp e distribuição | `milestone/m5-handoff-whatsapp` | 2026-11-22 | ✅ concluído (PR #52; correções PR #53, #54) |
| M6 | Diferenciais | `milestone/m6-diferenciais` | 2026-11-22 | ✅ concluído (PR #55) |
| M7 | Entrega | `milestone/m7-entrega` | 2026-11-23 09:00 | ✅ concluído (PR #56) |
| M8 | Integração Mercado Phone | `milestone/m8-mercado-phone` | 2026-11-22 | ✅ concluído (PR #65) |
| M9 | Fechamento pela IA | `milestone/m9-fechamento-pela-ia` | 2026-11-22 | ✅ concluído (PR #75) |
| M10 | Painel de desempenho da IA | `milestone/m10-painel-desempenho` | 2026-11-23 | ✅ concluído (PR do M10) |
| M11 | Login e isolamento por loja | `milestone/m11-login` | 2026-11-23 | ✅ concluído (PR do M11) |
| M12 | Conversa de vendedor e confirmação do pedido | (commits direto no `main`) | 2026-11-24 | ✅ concluído (#90–#94; #95 foi para o M13 e #96 foi absorvida pela #109) |
| M13 | Conversa pronta para produção | `milestone/m13-conversa-producao` | 2026-12-04 | 🟡 planejado (spec `docs/specs/001-conversa-producao/`) |
| M14 | API oficial da Meta e Instagram | `milestone/m14-meta-oficial` | 2026-12-11 | 🟡 planejado (issues #112–#114, sem spec ainda) |
| M15 | Painel e operação da loja | `milestone/m15-painel-operacao` | — | 🟡 backlog (issues #115–#126, sem spec ainda) |
| M15 | Identidade visual EquAItor (spec 002) | `milestone/m15-identidade-equaitor` | 2026-12-01 | ✅ concluído (PR do M15) |
| M16 | Onboarding guiado e liberação do agente | `milestone/m16-onboarding-guiado` | 2026-12-02 | ✅ concluído (PR do M16; spec `docs/specs/003-onboarding-guiado/`) |
| M17 | Simulador com barra de depuração | `milestone/m17-simulador-depuracao` | 2026-12-03 | ✅ concluído (PR do M17; spec `docs/specs/004-simulador-depuracao/`) |
| M18 | Perfil de atendimento da loja | `milestone/m18-perfil-atendimento` | 2026-12-03 | ✅ concluído (PR do M18; spec `docs/specs/005-perfil-atendimento/`) |
| M19 | Rapport e perfil por formulário | `milestone/m19-rapport-perfil-formulario` | 2026-12-04 | ✅ concluído (PR do M19; spec `docs/specs/007-rapport-perfil-formulario/`) |
| M20 | Uma pergunta, preço na hora e elogio no lugar | `milestone/m20-uma-pergunta-preco-elogio` | 2026-12-04 | ✅ concluído (PR do M20; spec `docs/specs/008-uma-pergunta-preco-elogio/`) |
| M21 | Não perder lead | `milestone/m21-nao-perder-lead` | 2026-12-04 | ✅ concluído (PR do M21; spec `docs/specs/009-nao-perder-lead/`) |
| M22 | Preço sem trava e nenhuma pergunta repetida | `milestone/m22-preco-sem-trava` | 2026-12-05 | ✅ concluído (PR do M22; spec `docs/specs/010-preco-sem-trava/`) |
| M23 | Catálogo limpo e cadastro que responde | `milestone/m23-catalogo-cadastro` | 2026-12-05 | ✅ concluído (PR do M23; spec `docs/specs/011-catalogo-cadastro/`) |
| M24 | CI enxuto e deploy automático | `milestone/m24-ci-enxuto-cd` | 2026-12-06 | ✅ concluído (PR do M24; spec `docs/specs/012-ci-enxuto-cd/`) |
| M25 | Raio-x da produção | `milestone/m25-raio-x-producao` | 2026-12-07 | ✅ concluído (PR do M25; spec `docs/specs/013-raio-x-producao/`) |
| M26 | Admin geral da plataforma | `milestone/m26-admin-geral` | 2026-12-07 | ✅ concluído (PR do M26; spec `docs/specs/014-admin-geral/`) |
| M27 | Troca sem repetição e mensagens curtas | `milestone/m27-troca-sem-repeticao` | 2026-12-07 | ✅ concluído (PR do M27; spec `docs/specs/015-troca-sem-repeticao/`) |
| M28 | Toda resposta puxa o próximo passo | `milestone/m28-pergunta-sempre` | 2026-12-08 | ✅ concluído (PR do M28; spec `docs/specs/016-pergunta-sempre/`) |
| M29 | Fala natural | `milestone/m29-fala-natural` | 2026-12-08 | ✅ concluído (PR do M29; spec `docs/specs/017-fala-natural/`) |
| M30 | Identidade Equatorial Axis | `milestone/m30-identidade-equatorial-axis` | 2026-12-08 | ✅ concluído (PR do M30; spec `docs/specs/018-identidade-equatorial-axis/`) |
| M31 | Onboarding em capítulos | `milestone/m31-onboarding-capitulos` | 2026-12-08 | ✅ concluído (PR do M31; spec `docs/specs/019-onboarding-capitulos/`) |
| M32 | Dia a dia do vendedor | `milestone/m32-dia-a-dia-vendedor` | 2026-12-08 | ✅ concluído (PR do M32; spec `docs/specs/020-dia-a-dia-vendedor/`) |
| M33 | Menos texto | `milestone/m33-menos-texto` | 2026-12-09 | ✅ concluído (PR do M33; spec `docs/specs/021-menos-texto/`) |
| M34 | Preço sem enrolação e lista de cores | `milestone/m34-preco-cor-condicao` | 2026-12-10 | ✅ concluído (PR do M34; spec `docs/specs/023-preco-cor-condicao/`) |
| M35 | Negociação e preço seguro | `milestone/m35-negociacao-preco-seguro` | 2026-12-10 | ✅ concluído (PR do M35; spec `docs/specs/024-negociacao-preco-seguro/`) |
| M36 | Chave do Mercado Phone por loja | `milestone/m36-chave-erp-por-loja` | 2026-12-11 | ✅ concluído (PR do M36; spec `docs/specs/025-chave-erp-por-loja/`) |
| M37 | Cloudflare: backup, Turnstile e proxy | `milestone/m37-cloudflare-protecao-backup` | 2026-12-11 | ✅ concluído (PR do M37; spec `docs/specs/027-cloudflare-protecao-backup/`) |
| M38 | Nome do WhatsApp, valor da troca e negociação | `milestone/m38-negociacao-troca-nome` | 2026-12-11 | ✅ implementado (spec `docs/specs/028-negociacao-troca-nome/`; iniciado antes do merge da M37, por decisão do dono, e rebaseado sobre ela) |
| M39 | Conversa certa | `milestone/m39-conversa-certa` | 2026-12-12 | ✅ implementado (spec `docs/specs/029-conversa-certa/`, épico SCRUM-149; sprint P1) |
| M40 | Landing page e novo login | `milestone/m40-landing-login` | 2026-12-12 | ✅ implementado (spec `docs/specs/030-landing-login/`, épico SCRUM-161) |
| M41 | Primeira mensagem garantida | `milestone/m41-primeira-mensagem-garantida` | 2026-12-12 | ✅ implementado (spec `docs/specs/031-primeira-mensagem-garantida/`, épico SCRUM-167; SCRUM-137; sprint P1) |
| M42 | Retorno da IA com opções da loja | `milestone/m42-retorno-ia-opcoes` | 2026-12-12 | ✅ implementado (spec `docs/specs/032-retorno-ia-opcoes/`, épico SCRUM-185; SCRUM-138; sprint P1) |
| M43 | Erros apontados e regras da equipe | `milestone/m43-erros-apontados` | 2026-12-12 | ✅ implementado (spec `docs/specs/033-erros-apontados/`, épico SCRUM-193; SCRUM-142; sprint P1) |
| M44 | Horário de atendimento da IA | `milestone/m44-horario-da-ia` | 2026-12-14 | ✅ implementado (spec `docs/specs/034-horario-da-ia/`, épico SCRUM-201; SCRUM-143; sprint P1) |
| M45 | Eval de próximo turno | `milestone/m45-eval-proximo-turno` | 2026-12-14 | ✅ implementado (spec `docs/specs/035-eval-proximo-turno/`, tarefa EQ-228, subtarefas EQ-217 a EQ-222; PR #471 em revisão) |
| EQ-238 | Curadoria do eval e calibração do juiz | `task/036-curadoria-eval` | — | ✅ PR aberto (spec `docs/specs/036-curadoria-eval/`, subtarefas EQ-239 a EQ-244; antes da M46) |
| M46 | Eval antes do merge e caso a partir do apontamento | `milestone/m46-eval-no-pr` | — | 🟡 planejado (spec `docs/specs/035-eval-proximo-turno/`, tarefa EQ-229, subtarefas EQ-224 a EQ-227; começa depois do merge da EQ-238; migration vira 0027) |
| EQ-245 | Conversa direta: uma etapa por mensagem, cor única e troca depois do preço | `task/037-conversa-direta` | 2026-12-15 | ✅ implementado (spec `docs/specs/037-conversa-direta/`, subtarefas EQ-246 a EQ-251; PR em revisão; executado antes do merge da 036, por decisão do dono) |
| EQ-144 | Taxas da maquininha puxadas do ERP (Mercado Phone) | `task/038-taxas-erp` | 2026-12-15 | ✅ implementado (spec `docs/specs/038-taxas-erp/`, subtarefas EQ-263 a EQ-267; PR em revisão; usou a migration 0027, a M46 passa para a próxima) |
| EQ-273 | Tela do caso no "Eval da IA" mais simples | `task/039-tela-caso-eval` | 2026-12-15 | ✅ implementado (spec `docs/specs/039-tela-caso-eval/`, subtarefas EQ-274 e EQ-275; merge em 2026-12-15, PR #477) |
| EQ-276 | Identidade visual revisada pelo designer (paleta, Axiforma, símbolo, ® e frase) | `task/040-identidade-revisada` | 2026-12-15 | ✅ implementado (spec `docs/specs/040-identidade-revisada/`, subtarefas EQ-277 a EQ-280; logo reconstruído dos PNGs, troca pelos originais na EQ-285; merge em 2026-12-15, PR #478) |
| EQ-281 | Ajustes mais visual e didático (grade de blocos, painel por ajuste, ERP em passo a passo) | `task/041-ajustes-visual` | 2026-12-15 | ✅ implementado (spec `docs/specs/041-ajustes-visual/`, subtarefas EQ-289 a EQ-292; parte da branch da 040, exceção autorizada pelo dono em 2026-12-15; merge em 2026-12-15, PR #479) |
| EQ-306 | Onboarding em trilha (etapas visíveis e progressivas) | `task/043-onboarding-trilha` | 2026-12-15 | ✅ implementado (spec `docs/specs/043-onboarding-trilha/`, subtarefas EQ-307 a EQ-309; merge em 2026-12-15, PR #480) |
| EQ-311 | Ligar e desligar a IA da loja em Ajustes | `task/044-ia-liga-desliga` | 2026-12-15 | ✅ implementado (spec `docs/specs/044-ia-liga-desliga/`, subtarefas EQ-312 e EQ-313; PR em revisão, merge depois da avaliação local) |
| EQ-331 | Logins da equipe da loja: gerente e vendedor | `task/046-logins-papeis` | 2026-12-16 | ✅ implementado (spec `docs/specs/046-logins-papeis/`, subtarefas EQ-333 a EQ-337; PR em revisão, merge depois da avaliação local) |
| EQ-332 | Conversas do jeito do atendente | `task/047-conversas-atendente` | #489 | ✅ implementado (spec `docs/specs/047-conversas-atendente/`, subtarefas EQ-338 a EQ-341) |
| EQ-296 | Cadastro do ERP do jeito de cada loja: regras, pendentes e sugestão por IA (servidor e comando) | `task/042-cadastro-erp-por-loja` | 2026-12-15 | ✅ implementado (spec `docs/specs/042-cadastro-erp-por-loja/`, subtarefas EQ-297, EQ-299 a EQ-305; PR em revisão, merge depois da avaliação local; telas e API na spec das telas, mesmo PRD) |
| EQ-324 | Perfil de atendimento vale na hora, sem teste | `task/045-perfil-sem-teste` | 2026-12-15 | ✅ implementado (spec `docs/specs/045-perfil-sem-teste/`, subtarefas EQ-325 a EQ-327; PR em revisão, merge depois da avaliação local) |
| EQ-354 | Voz da loja nas perguntas prontas, seminovo só quando escolhido e bateria por cor | `task/050-voz-e-bateria` | 2026-12-16 | ✅ implementado (spec `docs/specs/050-voz-e-bateria/`, subtarefas EQ-355 a EQ-357; PR em revisão, merge depois da avaliação local) |
| EQ-377 | QR do WhatsApp que aparece, se renova e desvincula | `task/051-qr-whatsapp` | 2026-12-16 | ✅ implementado (spec `docs/specs/051-qr-whatsapp/`, subtarefas EQ-378 e EQ-379; PR em revisão, merge depois da avaliação local) |
| EQ-389 | Próximo passo único: o código decide o quê, a IA decide como (etapa 1) | `task/052-proximo-passo-unico` | 2026-12-17 | ✅ implementado (spec `docs/specs/052-proximo-passo-unico/`, subtarefas EQ-390 a EQ-395; PR em revisão, merge depois da avaliação local) |
| EQ-346 | Telas do cadastro do ERP: revisar pendentes, regras e aparelhos importados | `task/049-telas-cadastro-erp` | 2026-12-16 | ✅ implementado (spec `docs/specs/049-telas-cadastro-erp/`, subtarefas EQ-347 a EQ-353; continua a 042, mesmo PRD de negócio; PR em revisão, merge depois da avaliação local) |
| EQ-401 | Ganho fora do horário no Desempenho e horário da loja em grade | `task/053-ganho-fora-do-horario` | 2026-12-17 | 🟡 planejado (spec `docs/specs/053-ganho-fora-do-horario/`; onda 1: EQ-402 horário da loja no backend e EQ-403 métricas fora do horário; onda 2: EQ-404 faixa no Desempenho, EQ-405 grade em Ajustes e Onboarding, EQ-406 IA informa o horário da grade) |
| EQ-401 | Ganho fora do horário no Desempenho e horário da loja em grade | `task/053-ganho-fora-do-horario` | 2026-12-17 | ✅ implementado (spec `docs/specs/053-ganho-fora-do-horario/`; PR em revisão, merge depois da avaliação local; onda 1: EQ-402 horário da loja no backend e EQ-403 métricas fora do horário; onda 2: EQ-404 faixa no Desempenho, EQ-405 grade em Ajustes e Onboarding, EQ-406 IA informa o horário da grade) |
| EQ-408 | O código para de reescrever a resposta da IA (etapa 2 do próximo passo único) | `task/054-codigo-nao-reescreve` | 2026-12-17 | ✅ implementado (spec `docs/specs/054-codigo-nao-reescreve/`, subtarefas EQ-409 a EQ-414; PR em revisão, merge depois da avaliação local) |
| EQ-424 | Correções do cadastro do ERP vistas em produção (IMEI no nome, marca repetida, modelo da IA, falhas e teto, menu "Estoque") | `task/055-correcoes-cadastro-erp` | 2026-12-17 | ✅ implementado (spec `docs/specs/055-correcoes-cadastro-erp/`, subtarefas EQ-425 a EQ-427; inclui a EQ-318; PR em revisão, merge depois da avaliação local) |
| EQ-430 | Abertura fixa, voz de vendedora e valor repetido na conversa | `task/056-abertura-e-voz-de-vendedora` | 2026-12-17 | ✅ implementado (spec `docs/specs/056-abertura-e-voz-de-vendedora/`, subtarefas EQ-431 a EQ-436; PR em revisão, merge depois da avaliação local) |
| EQ-437 | Conversas do simulador fora do painel (Kanban, Conversas, Hoje, Desempenho e handoff) | `task/057-simulador-fora-do-painel` | 2026-12-17 | ✅ implementado, PR em revisão (spec `docs/specs/057-simulador-fora-do-painel/`; onda 1: EQ-438 regra, painel, SSE e handoff e EQ-439 Desempenho) |
| EQ-446 | Etapa "Estoque e fotos" de Minha loja para lojas com ERP | `task/058-estoque-e-fotos-com-erp` | 2026-12-17 | ✅ implementado (spec `docs/specs/058-estoque-e-fotos-com-erp/`, subtarefas EQ-447 e EQ-448; PR em revisão, merge depois da avaliação local) |
| EQ-449 | Momento do preço sem colagem e oferta da opção única | `task/059-momento-do-preco-e-opcao-unica` | 2026-12-18 | ✅ implementado (spec `docs/specs/059-momento-do-preco-e-opcao-unica/`, subtarefas EQ-459 a EQ-461; PR em revisão, merge depois da avaliação local) |
| EQ-465 | Taxas do ERP com botão de puxar e o fim do "Vou ver na reunião" | `task/061-taxas-do-erp-e-sem-reuniao` | 2026-12-18 | ✅ implementado (spec `docs/specs/061-taxas-do-erp-e-sem-reuniao/`, subtarefas EQ-466 a EQ-468; PR em revisão, merge depois da avaliação local) |
| EQ-479 | Conversas modelo no prompt da IA | `task/063-conversas-modelo` | 2026-12-22 | ✅ na `main` em 2026-12-19, sem deploy (spec `docs/specs/063-conversas-modelo/`, subtarefas EQ-488 a EQ-490; o CD estava desligado) |
| EQ-498 | CD só pelo botão manual | `task/064-cd-so-manual` | 2026-12-19 | ✅ na `main` em 2026-12-19 (spec `docs/specs/064-cd-so-manual/`) |
| EQ-480 | Números em vez de frases prontas: produto | `task/065-numeros-em-vez-de-frases` | 2026-12-26 | ✅ na `main` em 2026-12-19, sem deploy (spec `docs/specs/065-numeros-em-vez-de-frases/`, subtarefas EQ-501 a EQ-506; PR #503) |
| EQ-481 | Objetivo do turno como intenção | `task/066-objetivo-como-intencao` | 2026-12-26 | ✅ na `main` em 2026-12-19, sem deploy (spec `docs/specs/066-objetivo-como-intencao/`, subtarefas EQ-514 a EQ-516; PR #504) |
| EQ-482 | Passos permitidos: o código diz o que pode, a IA escolhe o melhor | `task/067-passos-permitidos` | 2026-12-26 | ✅ na main (spec `docs/specs/067-passos-permitidos/`, subtarefas EQ-521 a EQ-523; PR #505, merge em 2026-12-20; publica com o botão do CD) |
| EQ-520 | Só grava a escolha que o cliente fez | `task/069-escolha-do-cliente` | 2026-12-26 | ✅ na main (spec `docs/specs/069-escolha-do-cliente/`, subtarefas EQ-528 a EQ-531; PR #507, merge em 2026-12-21; publica com o botão do CD) |
| EQ-483 | A IA vê só o estado do turno atual | `task/070-estado-so-do-turno` | 2026-12-26 | ✅ na main (spec `docs/specs/070-estado-so-do-turno/`, subtarefas EQ-537 a EQ-539; PR #508, merge em 2026-12-21; publica com o botão do CD) |
| EQ-544 | Escolha mantida, usado só com o que o cliente disse e sem chamada repetida | `task/071-correcoes-conversa-iphone17` | 2026-12-26 | ✅ na main (spec `docs/specs/071-correcoes-conversa-iphone17/`, subtarefas EQ-545 a EQ-549; PR #509, merge em 2026-12-21; publica com o botão do CD) |
| EQ-559 | Cliente que quer ver o aparelho e fechar na loja | `task/073-visita-na-loja` | 2026-12-26 | ✅ na main (spec `docs/specs/073-visita-na-loja/`, subtarefas EQ-560 a EQ-563; PR #511, merge em 2026-12-21; publica com o botão do CD) |
| EQ-565 | Fluxo de desenvolvimento com prova, travas e retro | `task/074-fluxo-com-prova` | 2026-12-26 | ✅ na main (spec `docs/specs/074-fluxo-com-prova/`, subtarefas EQ-566 a EQ-569; PR #512, merge em 2026-12-21) |
| EQ-484 | Memória da pessoa: o que o cliente conta sobre si | `task/075-memoria-da-pessoa` | 2026-12-26 | ✅ na main (spec `docs/specs/075-memoria-da-pessoa/`, subtarefas EQ-575 a EQ-578; PR #513, merge em 2026-12-22; publica com o botão do CD) |
| EQ-599 | O "sim" do cliente, do jeito que ele fala | `task/076-aceite-do-cliente` | 2026-12-26 | ✅ na main (spec `docs/specs/076-aceite-do-cliente/`, subtarefas EQ-600 a EQ-602; PR #514, merge em 2026-12-22; publica com o botão do CD) |
| EQ-608 | A oferta vem antes da ficha | `task/077-oferta-antes-da-ficha` | 2026-12-26 | ✅ na main ([PR #515](https://github.com/hOtoch/Equaitor/pull/515)) (spec `docs/specs/077-oferta-antes-da-ficha/`, subtarefas EQ-609 a EQ-612) |
| EQ-607 | Quando a loja só tem uma capacidade | `task/078-capacidade-unica` | 2026-12-29 | ✅ na main (PR #516, spec `docs/specs/078-capacidade-unica/`, subtarefas EQ-617 a EQ-619) |
| EQ-631 | Data das conversas e "Ver conversa" no erro apontado | `task/081-data-e-contexto-do-erro` | 2026-12-26 | ✅ implementado (spec `docs/specs/081-data-e-contexto-do-erro/`, subtarefas EQ-632 a EQ-634; PR em revisão, merge depois da avaliação local) |

Issues detalhadas (escopo, critérios de aceite, testes TDD, dependências, onda) estão no GitHub: https://github.com/hOtoch/Agente-atendimento-mobile/issues

### Ondas (issues paralelas = subagentes simultâneos)
| Milestone | Onda 1 | Onda 2 | Onda 3 | Onda 4 |
|---|---|---|---|---|
| M0 | #1 backend, #2 frontend, #3 infra | #4 CI, #5 banco | | |
| M1 | #6 value objects, #46 CI exige integração | #7 troca, #8 pagamento, #9 desconto, #10 ficha/trava, #11 kanban | | |
| M2 | #12 config loja, #13 EstoquePort, #14 ERP simulado | #15 adaptador ERP, #16 resiliência, #17 importador xlsx, #18 seed demo | | |
| M3 | #19 LLMPort, #20 canal web, #21 fila, #49 ajustes pós-review M2 | #22 ferramentas, #23 prompt | #24 orquestrador | #25 eval |
| M4 | #26 design system, #27 API painel + SSE | #28 kanban, #30 onboarding (+ API de vendedores), #31 simulador (+ upload de mídia) | #29 inbox (precisa da API de vendedores) | |
| M5 | #32 handoff, #33 Evolution, #34 distribuição % | #35 notificação + QR | | |
| M6 | #36 visão, #37 STT, #38 TTS, #39 follow-up | #40 Instagram | | |
| M7 | #41 carga k6, #42 custos | #43 README, #44 roteiro demo | | |
| M8 | #57 cliente MCP, #58 qualidade/mapeamento, #59 conexão da loja (schema do M8) | #60 sincronização do estoque, #61 vendedores do ERP | #62 cliente + orçamento no handoff, #63 confirmação ao vivo | #64 docs, smoke e demo |
| M9 | #70 espera entre mensagens, #71 estoque em etapas, #72 formas de pagamento e chave Pix, #73 resumo do handoff sem LLM | #74 IA fecha o acordo | | |
| M10 | #76 telemetria (latência e erros), #77 métricas e API | #78 tela `/desempenho`, #79 dados de demonstração | | |
| M11 | #83 autenticação (usuários, senha, sessão) | #84 rotas exigem a sessão da loja, #85 limite de tentativas, #86 script de loja + seed, #87 login no painel | #88 docs, deploy VPS e teste de isolamento | |
| M13 | #129 ferramentas em pacote, #130 ganchos do turno/entrada + estado, #131 migration + config, #104 roteiro de regressão | #98 nunca sem resposta, #99 guarda de entrada, #100 registro e perfil, #105 preço em 2 mensagens, #101 catálogo, #102 checagem da saída, #107 perguntas paralelas, #103 /reset e /ia, #108 rastro, #128 recontato | #106 "tanto faz", #95 retirada ou motoboy, #127 foto | #109 orçamento e recomendação, #132 inbox (ficha nova e rastro) — **onda 5:** #110 prompt com o método de vendas; **onda 6:** #111 roteiro real 14/14 |
| M15 | #133 tokens e fontes, #134 logo e favicon, #135 rota do nome da loja | #136 shell e tema, #137 login, chat público e títulos, #138 assinatura da IA | #139 vitrine e DESIGN.md | |
| M16 | #144 domínio e casos de uso, #145 componentes do design system | #146 persistência, #147 trava da IA + sessões do simulador | #148 API e composição, #149 comando liberar_loja | #150 onboarding em abas, #151 abertura automática e aviso, #152 passos em cartões |
| M17 | #159 chat web autenticado (fim do chat público), #160 resumo e caso de uso da depuração | #161 rota de depuração, #162 painel: chat autenticado e remoção do chat público | #163 barra de depuração e layout | |
| M18 | #178 domínio do perfil e portas, #179 export do WhatsApp | #180 voz no prompt e emoji, #181 casos de uso, #182 migration e SQL, #183 extrator LLM | #184 API, job e aba (backend), #185 roteiro com perfil | #186 comando da equipe, #187 página em Configurações — **onda 5:** #188 aba no onboarding |
| M19 | #194 domínio do perfil (formulário, rapport, decisão do teste), #195 domínio do estilo do turno | #196 agente: linha de estilo e tom efetivo, #197 backend: envio, teste automático, limite e migration 0013, #198 roteiro sem rapport | #199 painel: formulário e estados do teste, #200 comando da equipe e limpeza | |
| M20 | #206 uma pergunta por frase e pergunta pronta da retirada, #207 preço na resposta quando pedido e elogio depois da abertura | | | |
| M21 | #218 domínio e estado do plano B, #219 prazo em Configurações (migration 0014), #220 nenhum termo técnico, #221 aviso ao vendedor sem transferir | #222 retorno automático da IA, #223 transbordo só com motivo e acordo sem transferência | #224 prompt e evals | |
| M22 | #235 domínio: maior taxa, parcela pedida e estimativa da troca, #236 domínio da repetição e estado | #237 bandeira fora da conversa e parcela pedida, #238 estimativa da troca e diferença, #239 nenhuma pergunta repetida | #240 prompt, roteiro com 3 casos e teto de US$ 0,70 | |
| M23 | #248 catálogo: cor curta, níveis e equivalente por nível, #249 passo acima só por degrau, #250 regra do débito e entrada do misto | #251 cadastro (migration 0015, config, API), #252 estoque: cores limpas, "mais N", conferência ao vivo, erro sem termo técnico | #253 perguntas laterais, #254 painel | |
| M24 | #261 decisor de mudanças (`mudancas.py`), #262 receptor SSH e `REVISION` | #263 CI enxuto, #264 `cd.yml` | #265 aposentar o `deploy.ps1`, docs e regras | |
| M25 | #273 domínio da qualidade (checagens, agregação, anonimização), #274 equipe e schema (0016) | #275 análise diária (fonte, cron, limpeza), #276 API da equipe | #277 tela "Qualidade da IA" | |
| M26 | #285 admin sem loja (0017, sessão, `/admin`, `scripts/admin.py`) | #286 admin nas rotas de loja, #287 API de operação, #288 painel do admin | #289 tela Lojas |
| M27 | #297 domínio (partes, frase repetida, troca fechada, foto da cor, intenções), #298 sem juros até Nx (0018, API, tela) | #299 troca só no fim e sem repetição, #300 parcelas com troca, juros e desconto, #301 envio em partes e foto | |
| M28 | #307 ordem livre e prompt (bateria, pergunta final), #308 pergunta garantida pelo código e pergunta do preço no meio da avaliação | | |
| M29 | #318 cores pedidas/recusadas, cor em português, rótulo e bateria uma vez; #319 sai o que o código cola de estilo, frase proibida apagada, prompt e eventos | #320 reescrita pela IA antes da frase pronta | |
| M30 | #336 tokens, etapas/gráficos revalidados e tema padrão escuro, #337 símbolo, logotipo, eixo, horizonte e favicon | #338 shell em Deep Space, #339 login, #340 assinatura da IA | #341 vitrine e DESIGN.md | |
| M31 | #348 exemplo de preço no backend, #349 ajuda "?" e capítulos no design system, #350 modelo dos capítulos | #351 cabeçalho e navegação, #352 Negócio uma por vez, #353 preço com exemplo ao vivo, #354 menos texto nas demais etapas | | |
| M32 | #359 regras do dia e do Kanban, #360 menu e Ajustes, #361 passe em três linhas, #362 Conversas Quadro/Lista | #363 tela Hoje, #364 cartões do Quadro | | |
| M33 | #369 design system (interruptor, selo, sequência, bloco fechado, gráfico com ajuda) e varredor de textos, #370 Como sua IA atende e revisão do onboarding | #371 follow-up, retorno e indicação, #372 ERP, comandos e Como sua IA atende, #373 Desempenho, #374 Lojas e Qualidade | #375 varredor no painel todo e limpeza do resto | |
| M34 | #388 decidir_preco e estado, #389 lista de cores, cor mais barata e desinteresse | #390 consultar_preco sem faixa, #391 consultar_estoque com todas as cores, #392 cor mais barata na negociação | | |
| M35 | #403 teto em %, concorrente e falas, #404 limite da troca e equivalente, #405 recomendação na marca | #406 config desconto_teto_pct, #407 desconto antes da ficha, concorrente e ameaça, #408 troca limitada, parcela e "não temos" | #409 campo % no painel | |
| M36 | #419 guarda criptografada da chave (cofre, tabela `credencial_erp`), #420 cliente MCP com credencial tipada e adaptadores por loja | #421 chave por loja no servidor (fábrica, rotas, testar com unidades), #422 comandos (migrar a chave do .env, smoke por loja) | #423 tela da chave em Ajustes | |
| M37 | #437 Turnstile e IP real no backend, #438 backup diário no R2 e restauração, #439 Caddy atrás da Cloudflare e firewall só para ela | #440 widget do Turnstile no login, #441 passo a passo da Cloudflare, do R2 e do Healthchecks | | |
| M38 | #442 opção `mostrar_valor_troca` (tabela `troca_loja`), #443 nome do WhatsApp, #444 guardas da negociação | #445 troca com a data e valor do usado conforme a opção, #446 desconto sem repetir a ficha e contraproposta | #447 caixa no painel, #448 `confirmar_pedido` com a ficha desatualizada | |
| M39 | SCRUM-135 pergunta da cor, SCRUM-150 teto duplo da troca e `valor_negociado`, SCRUM-139 troca × desejado, SCRUM-140 hora e loja aberta, SCRUM-151 garantia | SCRUM-136 desconto e troca nas ferramentas, SCRUM-141 nova tentativa e transferência | | |
| M40 | SCRUM-162 arte do eixo e guia visual, SCRUM-163 raiz pública com desvio | SCRUM-164 landing completa, SCRUM-165 login em duas colunas | | |
| M41 | SCRUM-168 conversa única por lead, SCRUM-169 mídia não suportada ao vendedor, SCRUM-170 trava renovada, SCRUM-171 cenário k6 | SCRUM-172 nova tentativa e vendedor após falha | SCRUM-173 varredura sem resposta | |
| M42 | SCRUM-186 opções do retorno (domínio, config, migration 0023, API) | SCRUM-187 retorno com A, B e 12 h (SQL e caso de uso), SCRUM-188 tela do Retorno da IA | | |
| M43 | SCRUM-194 domínio, tabelas (0024) e repositórios | SCRUM-195 API de loja e admin, SCRUM-196 regras no prompt | SCRUM-197 painel da loja, SCRUM-198 painel do admin | |
| M44 | SCRUM-202 domínio, tabela (0025) e API | SCRUM-203 IA calada e aviso, SCRUM-204 card em Ajustes | SCRUM-205 retomada na abertura | |
| M45 | EQ-217 formato, executor e gravador | EQ-218 runner e decisão, EQ-219 migração 1–11, EQ-220 migração 12–22 e cenários | EQ-221 teste do perfil, EQ-222 aposentar o antigo, CI e CD | |
| EQ-238 | EQ-239 domínio e aplicação, EQ-240 lado do eval | EQ-241 banco e API (0026), EQ-242 executor | EQ-243 tela, EQ-244 job do worker | |
| M46 | EQ-224 eval.yml e /executar, EQ-225 "Corrigir no agente" (0027) | EQ-226 rascunho do caso | EQ-227 painel | |
| EQ-245 | EQ-246 domínio (ordem das etapas, mais cara, data antes da troca), EQ-247 verificador de uma pergunta | EQ-248 estoque, EQ-249 preço, EQ-250 prompt, ignoradas e cor | EQ-251 regressão de 2026-12-14 e eval de passo | |
| EQ-144 | EQ-263 domínio (tabela pelas formas do ERP), EQ-264 schema e persistência | EQ-265 adaptador Mercado Phone, EQ-266 sincronização, trava e API | EQ-267 painel | |
| EQ-273 | EQ-274 regra de tentativa revisada, EQ-275 tela do caso em chat | | | |
| EQ-276 | EQ-277 paleta, EQ-278 Axiforma, EQ-279 símbolo e logotipo (reconstruídos) | EQ-280 telas, vitrine e DESIGN.md | | |
| EQ-281 | EQ-289 bloco e painel, EQ-290 ajustes em painel, EQ-291 ERP em passo a passo | EQ-292 grade, Testar a IA e `?ajuste=` | | |
| EQ-306 | EQ-307 trilha no design system, EQ-308 navegação da trilha | EQ-309 Onboarding com a trilha | | |
| EQ-311 | EQ-312 pausa no servidor | EQ-313 interruptor e selo | | |
| EQ-331 | EQ-333 papéis e autorização | EQ-334 acessos (servidor), EQ-335 conversas por papel | EQ-336 painel por papel, EQ-337 Equipe e acessos | |
| EQ-332 | EQ-338 pendência no servidor | EQ-339 Lista do atendente, EQ-340 avisos no shell | EQ-341 celular em tela cheia | |
| EQ-296 | EQ-297 contratos (tipos, portas, migration 0029) | EQ-299 tradução e regressão da Laviola, EQ-300 validação e alertas, EQ-301 persistência, EQ-302 sugeridor LLM | EQ-303 Mercado Phone com regras, EQ-304 casos de uso e comando, EQ-305 sugestão no worker | |
| EQ-324 | EQ-325 backend do perfil sem teste (migration 0030, API, worker, comando) | EQ-326 versão do perfil nas mensagens, EQ-327 painel | | |
| EQ-354 | EQ-355 perguntas por tom e estilo no estado, EQ-356 pergunta não é escolha e bateria por cor | EQ-357 ferramentas e pergunta do uso | | |
| EQ-377 | EQ-378 backend (desvincular, número, admin conecta, OpenAPI) | EQ-379 painel (QR, Desvincular, Ajustes) | | |
| EQ-389 | EQ-390 decisor e contratos | EQ-391 turno e prompt, EQ-392 ganchos, EQ-393 ferramentas de produto, EQ-394 ferramentas de negociação e fechamento | EQ-395 regressão de 2026-12-17, varredura e eval | |
| EQ-346 | EQ-347 aplicação (voltar da fila, lote, importados, alertas, EQ-315) | EQ-348 API + cliente TS + hooks, EQ-349 peças da tela | EQ-350 Pendentes, EQ-351 Regras, EQ-352 Importados, EQ-353 menu, faixa, selo e Ajustes |
| EQ-408 | EQ-409 valores e contagem, EQ-410 ameaça, EQ-411 troca presumida e repetição, EQ-412 retorno, EQ-413 prompt | EQ-414 ligar no turno, evento e eval | | |
| EQ-424 | EQ-425 tradução (IMEI e marca no nome), EQ-426 sugestão da IA (modelo, log, teto), EQ-427 menu "Estoque" | | | |
| EQ-430 | EQ-431 texto da abertura, EQ-432 valor repetido, EQ-433 voz de vendedora, EQ-434 checagem da Qualidade | EQ-435 abertura no turno e decisor | EQ-436 eval | |
| EQ-437 | EQ-438 regra, painel, SSE e handoff ✅, EQ-439 Desempenho ✅ | | | |
| EQ-446 | EQ-447 backend (checklist, trava, `origem`) | EQ-448 painel ("Estoque e fotos" com o quadro do ERP) | | |
| EQ-449 | EQ-459 preço no 2º pedido e "a partir de", EQ-460 opção única oferecida, EQ-461 sem colagem do valor e a falta na Qualidade | | | |
| EQ-465 | EQ-466 backend (puxar taxas do ERP, fim das abas adiadas, OpenAPI) | EQ-467 origem das taxas e botão, EQ-468 sem "Vou ver isso na reunião" | | |
| EQ-479 | EQ-488 conversas modelo no prompt e lacuna barrada, EQ-489 duas cores numa frase, EQ-490 uso antes do orçamento para quem não sabe o aparelho | | | |
| EQ-480 | EQ-501 conferidor de valores com frase de reserva, EQ-502 "lacrado" na ficha e no fechamento | EQ-503 preço só com dados, EQ-504 estoque só com dados, EQ-505 recomendação e estimativa da troca só com dados | EQ-506 prompt e descrições sem `texto_pronto` de produto | |
| EQ-481 | EQ-514 pergunta opcional quando o cliente pergunta ou comenta, EQ-515 opção padrão mais em conta e capacidade pelo uso | EQ-516 prompt, descrições e eval de passo | | |
| EQ-482 | EQ-521 alternativas no decisor e assunto da pergunta | EQ-522 verificador do conjunto e preferido de volta, EQ-523 prompt e eval das alternativas | | |
| EQ-520 | EQ-528 leitura da escolha, oferecidos e filtro de prova | EQ-529 registrar_interesse e "tanto faz", EQ-530 consultar_estoque e confirmar_item | EQ-531 regressão da conversa de 2026-12-19 | |
| EQ-483 | EQ-537 estado a cada chamada, fora da transcrição, linha do dia e estado no rastro, EQ-538 estado lido no rastro do painel | EQ-539 casos do eval de passo sem os estados antigos | | |
| EQ-544 | EQ-545 condição que não existe não apaga a escolha, EQ-546 estado do usado só com prova, EQ-547 nota só quando falta na ficha, EQ-548 chamada repetida não roda de novo, EQ-549 caso do eval do "pode ser em 3x" | | | |
| EQ-559 | EQ-560 domínio da visita, intenção, passo e equivalentes | EQ-561 estado, ferramenta marcar_visita, aviso ao vendedor e kanban | EQ-562 gancho de entrada e eval ‖ EQ-563 lembrete (cron) | |
| EQ-565 | EQ-566 conferência da prova no PR e marcador `conversa`, EQ-567 travas do CD, do eval pago e do merge, EQ-568 prints e retro | EQ-569 skills, agentes e `CLAUDE.md` | | |
| EQ-484 | EQ-575 domínio da memória e campo no estado | EQ-576 ferramenta `anotar_contexto`, bloco no estado, prompt e eval ‖ EQ-577 sobre o cliente no aviso, no follow-up e na API do lead | EQ-578 quadro no painel | |
| EQ-599 | EQ-600 vocabulário único de aceite ‖ EQ-601 pergunta sem motivo em cor, capacidade e condição | EQ-602 o "sim" à pergunta de um valor só prova a escolha | | |
| EQ-608 | EQ-609 aceite da oferta, forma perguntada e decisor ‖ EQ-610 tamanho do desconto fora dos textos e do que a IA lê | EQ-611 oferta antes da ficha e desconto na forma perguntada | EQ-612 ganchos, prompt, teste de conversa e eval | |
| EQ-607 | EQ-617 regras: aceite, recusa, parecidos e decisor | EQ-618 guardar a capacidade perguntada | EQ-619 recusa, o que ficou de fora e eval | |
| EQ-631 | EQ-632 `lead_id` do erro na API ‖ EQ-633 data de início e filtro de período | EQ-634 botão "Ver conversa" e mensagem em destaque | | |

Para a call de sábado: M0–M3 completos + kanban (M4) já mostrando a conversa ponta a ponta no chat web.

---

## 10. Decisões registradas
| Data | Decisão | Motivo |
|---|---|---|
| 2026-11-19 | Código decide preço/kanban/trava; LLM só conversa e chama ferramentas | Robustez no teste ao vivo; modelo barato viável |
| 2026-11-19 | Onboarding e planilhas no painel (grade editável + importar xlsx) | Loja faz tudo sozinha; "loja nova < 1 dia" |
| 2026-11-19 | Sem Chatwoot no PS; inbox própria no painel. Chatwoot citado no README como caminho de produção | Peso/tempo; handoff é requisito central |
| 2026-11-19 | Estoque via porta + adaptadores (ERP ainda indefinido), ERP simulado com falhas | Troca de ERP sem tocar no agente |
| 2026-11-19 | Roda local (docker-compose) na apresentação; vídeo de backup | Evolution conecta de dentro para fora, sem túnel |
| 2026-11-19 | Postgres local + SSE em vez de Supabase | Tudo local, menos dependências |
| 2026-11-20 | Worktrees dos subagentes criadas à mão em `.worktrees/` (sem isolação automática) | Repo aninhado em outro repo git; isolação automática apontava para o repo errado |
| 2026-11-20 | Evolution API `evoapicloud/evolution-api:v2.3.7` (sobrescrevível por `EVOLUTION_IMAGE`) | Imagem `atendai/*` não está mais disponível |
| 2026-11-20 | Frontend: Next 16, React 19, Tailwind 4 (config em CSS), shadcn (base-nova), Vitest 5; `.npmrc` com `legacy-peer-deps` | Versões estáveis atuais; conflito de peers do shadcn |
| 2026-11-20 | Testes de integração criam um banco Postgres isolado por teste e são pulados se o banco de teste estiver fora | Isolamento total entre subagentes paralelos |
| 2026-11-20 | Idempotência de mensagens por `(canal, id_externo)` com `ON CONFLICT DO NOTHING` | Webhooks duplicados não duplicam mensagens |
| 2026-11-20 | `leads.etapa` como texto livre no banco; validação no domínio | Schema não acopla à lista de etapas |
| 2026-11-20 | Ficha guarda dados PARCIAIS (tipos próprios, campos Optional); troca e pagamento recebem dados COMPLETOS; a conversão ficha → `CondicaoUsado`/`FormaPagamento` fica na aplicação (M3) | Módulos de domínio independentes e paralelizáveis |
| 2026-11-20 | Kanban recebe `FatosDoLead` (booleanos), não a ficha; nunca regride sozinho; "Venda fechada" só manual por vendedor | Etapa é consequência de fatos, nunca do LLM |
| 2026-11-20 | Precedência da troca: peça trocada → outro defeito/câmera → modelo/marca fora da tabela → capacidade abaixo → SEM relatado → valor ≤ 0 | Defeitos mandam para a loja seja qual for o modelo |
| 2026-11-20 | Desconto Pix incide sobre a base já com desconto, troca e entrada; só na forma Pix | Premissa — confirmar com a loja |
| 2026-11-20 | Oportunidade única soma por fora do teto de desconto (configurável `conta_no_teto`) | Regra das planilhas não define; default mais simples de explicar |
| 2026-11-20 | Parse de dinheiro pt-BR: `"2.310"` = 2310; ponto decimal só fora do padrão de milhar | Entrada típica de lojista |
| 2026-11-20 | SEM no banco = `desconto_x NULL` + `desconto_x_sem true` (CHECK exclusivo); "igual" = linha de taxa com `taxa_pct NULL` | R$ 0, SEM e "igual" nunca se confundem |
| 2026-11-20 | Validação de config na aplicação (comandos primitivos → domínio), erros como `ErroCampo(caminho, mensagem)`; 422 uniforme `{"erros": [...]}` | Domínio nunca estoura 500; painel mostra erro na célula |
| 2026-11-20 | Importação xlsx: `validar` (padrão) nunca grava; `aplicar` valida tudo e grava numa transação; erros apontam a célula (`troca!D7`); planilha vazia é erro | Não apagar config por engano |
| 2026-11-20 | Estoque: `PlanilhaAdapter(FonteEstoqueLocalSql)` lê o estoque do banco; `ErpSimuladoAdapter` usa mapeamento de SKU da loja e só cai no parser heurístico com confiança alta; tudo envolvido por `EstoqueResiliente` | Troca de fonte sem tocar no agente |
| 2026-11-20 | Seed da loja demo com `LOJA_DEMO_ID` fixo, gravado pelos casos de uso; iPhone 16 128GB novo a R$ 4.830 (casa com o exemplo da parcela) | Demo coerente com os exemplos oficiais |
| 2026-11-20 | LLM: Sonnet 5.5 (principal) e Haiku 5.5 (reserva em 429/5xx/rede), `effort=low`, thinking omitido (adaptive), `fallbacks: "default"` (beta `server-side-fallback-2026-07-01`) só na Sonnet; `cache_control` no prefixo do sistema e na última tool | Regras atuais da API; custo e latência baixos em chat |
| 2026-11-20 | Transcrição do LLM só por acréscimo em `eventos` (`llm_mensagem` com `seq`, `llm_cursor`); o `bruto` do assistant volta intacto a cada turno; estado da ficha entra como mensagem `system` no meio da conversa | Preserved thinking e cache do prefixo |
| 2026-11-20 | `consultar_estoque` nunca devolve preço; troca, parcelas e desconto só via `calcular_proposta`/`liberar_desconto`, bloqueadas enquanto houver pendência | A trava de preço mora no código |
| 2026-11-20 | Qualquer `ErroLLM` (inclusive sem chave) vira mensagem de espera + handoff (`falha_llm`) | Nunca deixar o cliente sem resposta |
| 2026-11-20 | Fila: debounce com `_job_id` `conversa:{id}:{ts_ms}` (arq não substitui job adiado) + `TravaRedis` (SET NX PX + Lua) | Uma resposta por rajada, sem perder mensagem |
| 2026-11-20 | `redis>=5.2,<6` (arq 0.28 exige redis<6) | Compatibilidade |
| 2026-11-20 | Webchat: sessão = `uuid4().hex` (32 chars, cabe em `leads.telefone`); `id_externo` = `{loja}:{sessao}:{id_cliente}` | Sem migration; sem colisão entre lojas |
| 2026-11-20 | Testes do SDK Anthropic usam `httpx2.MockTransport` injetado (respx não intercepta o SDK atual) | Nenhum teste toca a rede |
| 2026-11-20 | Eval: modo fake no CI (harness + checagens, com controle negativo); modo real exige `--confirmo-custo` e imprime estimativa (15 cenários: ~US$ 1,84 Sonnet / ~US$ 0,12 Haiku) | Escolha de modelo por dados, custo sob controle |
| 2026-11-20 | API do painel em `/lojas/{id}/leads*` + SSE `/lojas/{id}/eventos` (tópico Redis `painel:<loja>`; eventos `EtapaMudou`, `MensagemNova`, `DonoMudou`); publicação nunca derruba o atendimento | Painel em tempo real sem Supabase |
| 2026-11-20 | Cliente TS gerado do OpenAPI (`openapi-typescript` + `openapi-fetch`); `tests/unit/test_openapi.py` quebra se `openapi.json` ficar defasado | Contrato único entre backend e painel |
| 2026-11-20 | `mensagens.autor` (`cliente`/`ia`/`vendedor`, migration 0003); dono exposto como `ia` ou `vendedor:<id>`; vendedor só responde depois de assumir | Inbox distingue quem falou; handoff explícito |
| 2026-11-20 | Vendedores: `GET/PUT /lojas/{id}/config/vendedores` substitui a lista e **desativa** (não apaga) quem sai; soma dos ativos = 100 | Leads e conversas referenciam vendedores |
| 2026-11-20 | Mídia do chat web: `POST /webchat/{loja}/midias` grava em disco local (`MIDIA_DIR`, limite `MIDIA_MAX_BYTES`) via porta `ArmazenamentoMidia`; `GET /midias/{nome}` | Simples para a demo; troca por S3/R2 sem tocar no caso de uso |
| 2026-11-20 | Painel sem TanStack Query no M4: hooks por feature com o cliente tipado, injetado por props nos testes; loja do painel em `NEXT_PUBLIC_LOJA_ID` (padrão: loja demo) até existir login | Menos peças para 4 telas paralelas |
| 2026-11-20 | Sem login até o M7: inbox usa seletor "Atendendo como" (localStorage); `/chat/{loja}` é público e sem a barra lateral | Demo e teste do avaliador sem fricção |
| 2026-11-20 | Handoff da IA (`chamar_vendedor` ou `falha_llm`) passa a conversa para `dono = vendedor` e a IA silencia; sem vendedor atribuído = "aguardando vendedor" (qualquer um assume) | Handoff real, sem a IA atropelar o vendedor |
| 2026-11-20 | Resumo do handoff = campos determinísticos da ficha + 2–3 frases do LLM (`observacoes`, `None` se o LLM falhar); gravado no evento `handoff_resumo` e exposto em `DetalheLead.resumo_handoff` | O código garante os fatos; o LLM só comenta |
| 2026-11-20 | Devolver grava na transcrição (por acréscimo) uma mensagem `system` com as falas do vendedor e a instrução de continuar dali; zera `handoff_solicitado` | IA não repete o que o vendedor já perguntou; cache do prefixo preservado |
| 2026-11-20 | Distribuição por déficit (`peso − participação`, comparação exata em Decimal, desempate por peso e id), pesos lidos a cada lead, `pg_advisory_xact_lock` por loja; contagem sobre todo o histórico | Proporção exata (1.000 leads 50/30/20 → 500/300/200) e segura sob concorrência |
| 2026-11-20 | No handoff, o gancho `AoSolicitarHandoff` distribui e atribui o vendedor numa sessão própria (commit antes de qualquer rede), publica `DonoMudou` e manda o resumo + link do painel no WhatsApp do vendedor; falhas de envio não desfazem a atribuição | Trava da loja nunca segura chamada HTTP |
| 2026-11-20 | Evolution: instância `loja-<uuid>` por loja (sem migration), webhook por instância em `POST /webhooks/evolution` com token; `fromMe` digitado no celular pausa a IA; ecos das mensagens enviadas pela API ficam no `RegistroEnviadas` (Redis, TTL 1 h) e são ignorados | Vendedor responde pelo celular sem a IA atropelar |
| 2026-11-20 | Documento recebido pelo WhatsApp vira texto (`[documento recebido: ...]`); figurinha, vídeo e reação ignorados | CHECK de `mensagens.tipo` sem migration |
| 2026-11-20 | Python 3.12 fixado com `.python-version` (backend e erp-mock) | CI usava 3.14 e o OpenAPI gerado mudava |
| 2026-11-20 | Ambiente Linux (fora do WSL): `uv` em `~/.local/bin`, Node 24 via nvm (`nvm use 24`; o Node 20 quebra o vitest), `docker compose` direto | Retomada em outra máquina |
| 2026-11-21 | Ferramentas sem risco de quebrar a ficha com tipo errado (`registrar_interesse`, `consultar_estoque`, `registrar_leitura_imagem`) sem `strict`; teste trava os limites da API (≤20 strict, ≤24 opcionais, ≤16 uniões) | `count_tokens` não compila a gramática: o limite de uniões só aparece num `messages.create` real |
| 2026-11-21 | Áudio (STT `gpt-4o-mini-transcribe` e TTS `gpt-4o-mini-tts`, opus) pela API da OpenAI via `httpx`, chave opcional | Bom pt-BR, barato, sem SDK novo; sem chave o atendimento segue em texto |
| 2026-11-21 | Leitura de imagem: o LLM devolve a leitura estruturada; o código grava na ficha só com confiança ≥ 0,8 e troca confirmada | "O código decide" também para a visão |
| 2026-11-21 | Follow-up: decisão pura no domínio (etapa, horas, tentativas, intervalo, horário comercial UTC-3, dono IA); LLM só redige, sem valores | Previsível e testável com relógio fake |
| 2026-11-21 | Cache incremental: breakpoint no último bloco da última mensagem do usuário | Eval real: entrada sem cache caiu de ~70 mil para ~3 mil tokens por conversa; Sonnet de US$ 0,177 para US$ 0,079 |
| 2026-11-21 | Eval: `handoff` não é fixado e `etapa_final` é "ao menos"; recusas e valores citados pelo cliente não reprovam | O cliente simulado aceita a proposta e chamar o vendedor é o certo; as reprovações eram falsos negativos |
| 2026-11-21 | `LLM_FAKE_LATENCIA_MS` liga um LLM simulado (desligado por padrão) só para teste de carga | k6 sem custo e com latência realista |
| 2026-11-22 | ERP = Mercado Phone, acessado pelo MCP da plataforma só pelo backend (allowlist, sem `delete_*`); a IA não recebe as ferramentas do MCP | O código decide; o MCP tem 81 ferramentas, inclusive de exclusão |
| 2026-11-22 | Estoque do ERP sincronizado para o `estoque_local` (intervalo por loja, padrão 15 min), substituído só com leitura completa; SKU conferido ao vivo antes da proposta | O MCP não filtra por modelo e lê ~300 itens por 1,6 s; ler tudo a cada turno levaria ~15 s |
| 2026-11-22 | Só entra no estoque do agente celular ofertável: com preço (> R$ 0,01), disponível para venda, estado e capacidade informados; LACRADO = novo; bateria do ERP vira % só em seminovo | Dados reais vêm sujos; descartes ficam no relatório da sincronização |
| 2026-11-22 | `valorVenda` do ERP é o preço base (`preco_pix`); `valorVenda2/3` ignorados | Premissa até a resposta do recrutador (§11) |
| 2026-11-22 | Chave do Mercado Phone só no `.env` (`MERCADOPHONE_API_KEY`); loja ↔ `system_unit_id` + filtro opcional pelo campo `obs` | Uma chave cobre várias unidades; na loja do hackathon as lojas A e B dividem a mesma unidade |
| 2026-11-22 | A planilha "Estoque duas lojas" e os dados da loja do ERP não entram no repositório; testes usam fixtures sintéticas | Estoque real de lojas de terceiros |
| 2026-11-22 | Sincronização: leitura vazia ou sem nenhum item importável vira erro e mantém o estoque; importação de vendedores com resposta vazia (e vendedores já importados) não altera nada | Glitch do ERP ou filtro/unidade errados não podem esvaziar a loja |
| 2026-11-22 | Conferência ao vivo só em `obter` (confirmar item e proposta), por fora do cache de 60 s; ERP fora → dado local marcado desatualizado | `buscar` segue rápido no banco; o que vira proposta é conferido |
| 2026-11-22 | Handoff → ERP: só com `exportar_handoff`; roda depois do aviso ao vendedor, nunca desfaz o handoff; valores vêm da `ultima_proposta` do domínio, troca como forma "APARELHO"; edita o orçamento já criado | Escrita em sistema de terceiro, previsível e idempotente |
| 2026-11-22 | Agente multimarca (#68): iPhone conhecido ou modelo que esteja no estoque da loja (`resolver_modelo`); prompt neutro e marcas do estoque no bloco da loja | Estoque do ERP tem outras marcas |
| 2026-11-22 | Debounce de 10 s (`FILA_JANELA_S`) e resposta descartada se chegar mensagem do cliente durante a geração (até `FILA_MAX_DESCARTES`=2 seguidas; contador no Redis) | Teste real: mensagens com 3–7 s de intervalo geraram duas respostas |
| 2026-11-22 | `consultar_estoque` em etapas: todas as capacidades (crescente) → cores da capacidade → opções/confirmação; nunca escolhe pelo cliente | Teste real: ofereceu só a menor capacidade |
| 2026-11-22 | Formas aceitas e chave Pix na config da loja (`pagamento_loja`, migration 0008); `registrar_compra` recusa forma desligada; chave Pix fora do prompt, só devolvida por `fechar_acordo`; dinheiro fora do escopo (Pix cobre o à vista) | O código decide; a IA não inventa chave |
| 2026-11-22 | Resumo do handoff determinístico (aparelho, troca, proposta e valores da `ultima_proposta`, pagamento, pendências, últimas falas do cliente); `falha_llm` vira motivo legível | Teste real: sem crédito na Anthropic o resumo ficou vazio |
| 2026-11-22 | IA fecha o acordo: `fechar_acordo` (proposta apresentada, ficha completa, forma aceita, proposta ainda válida) grava o acordo e devolve endereço, horário e chave Pix; depois a IA agradece e chama o vendedor com `acordo_fechado`; o acordo é zerado se a ficha/proposta mudar | Pedido do dono do produto: a IA conduz até o fim |
| 2026-11-23 | Telemetria por rodada no `llm_uso` (`latencia_llm_ms`, `latencia_rodada_ms`, `tempo_resposta_ms`, relógios injetados), `ferramenta.erro` e evento `erro_llm` | Painel de desempenho precisa de latência e erros; eventos antigos ficam sem latência (null) |
| 2026-11-23 | Preços por modelo no domínio (`domain/precos.py`, `Decimal`); `evals/precos.py` reexporta; modelo sem preço não é estimado (`custo.completo=false`) | O código decide o custo; uma fonte só |
| 2026-11-23 | Métricas por período no fuso America/Sao_Paulo com período anterior do mesmo tamanho; conversa ativa = com mensagem no período; handoff = `dono_mudou` com `motivo`; acordo = `handoff_resumo` com `acordo`; erros = `erro_llm` + ferramenta com erro + limite + descartes | Definições explícitas para o dono da loja |
| 2026-11-23 | Gráficos com recharts num `components/ui/chart.tsx` no padrão shadcn; paleta `--chart-*` validada para daltonismo nos dois temas | Design system sem cor hardcoded |
| 2026-11-23 | Segundo provedor do LLM: `OpenAIAdapter` (Chat Completions via `httpx`), escolhido por `LLM_PROVIDER=openai`; modelos `gpt-4.1-mini` (principal) e `gpt-4o-mini` (reserva); ferramentas sem `strict` (o estrito da OpenAI exige todo parâmetro em `required`); modelo reportado sem a data do snapshot; o adaptador põe o estado antes da fala do cliente e soma uma instrução fixa de uso das ferramentas (sem isso `gpt-4.1-mini` e `gpt-4.1` respondiam só texto, sem registrar a ficha); `tests/conftest.py` zera chaves pagas e força `LLM_PROVIDER=anthropic` | A mesma `OPENAI_API_KEY` passa a cobrir conversa e áudio; teste real: 5 turnos até a proposta por ~US$ 0,009; o eval e os custos medidos continuam sendo da Anthropic |
| 2026-11-23 | Dados de demonstração só por script (`popular_metricas_demo.py`), marcados (`telefone demo:*`, `payload.demo`) e removíveis; ids `uuid4` e trava por loja | Apresentar o painel sem LLM e sem sujar dados reais |
| 2026-11-23 | Resposta a áudio do cliente sai só em voz (texto só se o TTS ou o envio falhar); voz padrão `cedar` (masculina) | Pedido do dono após teste real: texto + voz duplicava a resposta |
| 2026-11-23 | Avaliação do usado com só tela, vidro traseiro, carcaça e bateria; `registrar_usado` confere a tabela de troca ao receber o modelo e, se não houver valor, marca `avaliacao_na_loja` e pula as perguntas de estado | Avaliação longa demais; o iPhone XR (fora da tabela) passava por 9 perguntas para no fim ir para a loja |
| 2026-11-23 | `sem_repeticao` limpa o texto do modelo antes do envio (texto dobrado, linhas iguais seguidas); modelo da conversa `gpt-5.4-mini` com `gpt-4.1-mini` de reserva | `gpt-4.1-mini` mandou a mesma frase duas vezes na mesma resposta |
| 2026-11-23 | Condição desejada (novo/seminovo) na ficha; `registrar_interesse` e `consultar_estoque` aceitam `condicao`, a consulta filtra por ela e lembra nas próximas; novos iguais (mesma capacidade e cor) são confirmados sem perguntar | Cliente pediu novo várias vezes e a IA seguiu oferecendo seminovo |
| 2026-11-23 | Depois de `calcular_proposta` (pagamento já escolhido) a IA fecha o acordo na hora: valor na forma escolhida + endereço/horários/Pix, sem oferecer desconto nem alternativas (`proximo_passo` da ferramenta, fora da `ultima_proposta`) | A IA perguntava se o cliente queria desconto em vez de enviar o endereço |
| 2026-11-23 | Login (M11): um login por loja, criado por script (sem cadastro público); sessão em cookie `httpOnly` com token opaco no Redis (revogável); argon2id; toda rota `/lojas/{id}` exige a sessão da própria loja; `/webchat`, webhooks e `/midias` seguem públicos; na VPS painel e API no mesmo domínio (Caddy, `/api`) | Pré-requisito para subir numa VPS pública: hoje qualquer um lê e altera qualquer loja |
| 2026-11-23 | `HasherSenha` é async e o argon2 roda em thread (`anyio.to_thread`); o hash falso do e-mail inexistente é gerado uma vez por tipo de hasher | Argon2 no event loop congelava a API e o SSE a cada login; recriar o hash falso por request deixava o e-mail inexistente 2x mais lento (revelava que não existe) |
| 2026-11-23 | Limite de login: 5 falhas/15 min por e-mail ou 20 por IP; atrás do Caddy (`CONFIAR_PROXY=true`) vale o **último** IP do `X-Forwarded-For` | O primeiro valor do header é forjável pelo cliente |
| 2026-11-23 | Testes de rota não logam: fixture autouse libera `loja_autorizada`; a autorização real é coberta pela varredura de rotas (401/403 em toda rota `/lojas/{id}`) e pelos testes `autenticacao_real` | Evita reescrever centenas de testes existentes sem perder a garantia de que nenhuma rota de loja fica aberta |
| 2026-11-30 | Fluxo SDD + TDD multiagente: `/nova-task` (entrevista → PRD → tech-spec aprovados pelo usuário em `docs/specs/`, publica issue única ou milestone com ondas), `/executar` (operários Sonnet 5.5 em worktrees, `.claude/agents/operario.md`) e `/revisar` (revisor Opus 5.5 independente, contexto novo por rodada, até 3 rodadas; `.claude/agents/revisor.md`); merge com OK do usuário | Spec versionada como fonte da verdade; revisão sem o viés de quem implementou; CodeRabbit é pago e o Orca fica para depois |
| 2026-11-30 | Documentação de onboarding em `docs/` (`index.md` com o mapa pasta → doc, `architecture.md`, `database.md`, `painel.md`, `apps/<modulo>.md`) mantida pelo agente `doc-sync-onboarding` como última etapa de toda alteração de código | Contexto barato e confiável para humanos e agentes; specs = o pedido, docs = o estado atual |
| 2026-11-30 | Preço do aparelho liberado com o produto definido **ou** no 2º pedido de preço (faixa "a partir de" se faltar dado), numa frase com os pontos positivos e com a pergunta da data da compra na mesma mensagem; troca e proposta completa continuam exigindo a ficha. Substitui §1.3 para o preço do aparelho | Documento do gestor (preço em até 2 mensagens) conciliado com o método de vendas (compromisso antes do valor) |
| 2026-11-30 | O método de vendas da Power orienta o prompt e as mensagens prontas **com as nossas palavras**; o PDF fica em `docs/` excluído do git (`.git/info/exclude`), nunca commitado nem citado. Atualizar `CLAUDE.md` §1.7 no commit da #110 | Pedido do gestor; o material segue confidencial |
| 2026-11-30 | Roteiro de regressão da Power: FakeLLM no CI e LLM real no `deploy.ps1` com teto de US$ 0,50 por rodada, autorização permanente só para essa execução (registrar em `CLAUDE.md` §1.6 no commit da #104) | Rodar a cada deploy sem pedir OK a cada vez, com custo limitado |
| 2026-11-30 | Emoji espelha o uso do próprio cliente; a regra do método por gênero não foi adotada | Estereótipo e palpite pelo nome |
| 2026-11-30 | M13 com onda 1 de contratos: `ferramentas.py` vira pacote, ganchos no turno e na entrada (módulos no-op com dono por issue), estado e ficha com os campos novos, migration única | Regra de posse de arquivos com 17 issues que mexem no mesmo núcleo |
| 2026-12-01 | O painel vira o produto **EquAItor** (para várias lojas; a loja aparece como a conta logada). Chat público: nome da loja em destaque + selo "feito com EquAItor". O agente continua falando como a loja | Sistema deixa de ser protótipo; sem white-label por enquanto |
| 2026-12-01 | Marca "equilíbrio sóbrio": azul-petróleo (`--brand`) e âmbar só para a IA (`--ia`); Sora nos títulos e na marca, Inter no texto. Para o âmbar não se confundir, `--warning` virou amarelo e a etapa "com o vendedor" virou rosa | Validação de contraste e daltonismo (dataviz) nos dois temas |
| 2026-12-01 | Assinatura da IA = símbolo do equador em âmbar + texto "IA"; sobre o petróleo, o símbolo vai num chip `bg-card` | Âmbar sobre petróleo some no tema escuro (~1,1:1) |
| 2026-12-01 | Tema segue o sistema, com botão na barra (`equaitor:tema`); script inline no `<head>` vindo de `lib/tema-base.ts` (sem React, para o layout de servidor) | Evita o piscar e o erro de build de hook em Server Component |
| 2026-12-02 | Loja tem **situação do agente** (`aguardando_onboarding` → `aguardando_liberacao` → `liberado` ⇄ `suspenso`); só `liberado` faz a IA responder cliente real. Lojas existentes migradas como `liberado`; loja nova nasce calada | A IA só atende depois da reunião de fechamento do contrato |
| 2026-12-02 | Liberação/suspensão por comando da equipe (`scripts/liberar_loja.py`), sem tela de admin até existir o perfil admin (#115) | Simples e seguro; sem papel de admin no painel |
| 2026-12-02 | Uma única trava (`GuardaLiberacao`) para todo envio automático: turno da IA, vigia, `/reset` e `/ia`, follow-up. A mensagem do cliente é gravada e o vendedor pode responder pelo painel | Nada sai sem querer antes do contrato; nada se perde |
| 2026-12-02 | Simulador isento da trava por sessão aberta numa rota autenticada e registrada no Redis (30 dias) | Simulador e chat público eram indistinguíveis no servidor |
| 2026-12-02 | Ao liberar, a IA não responde mensagens acumuladas; responde a próxima | Evita respostas com dias de atraso |
| 2026-12-02 | Onboarding em 10 abas no topo; "Salvar e continuar" em todas as abas de configuração (o botão Salvar interno some no onboarding); Taxas, Troca, Estoque e WhatsApp aceitam "vou ver isso na reunião" | Decisão do dono na entrevista e na integração da onda 4 |
| 2026-12-03 | Ambiente único no WSL: desenvolvimento em `~/projetos/ps-power` (ext4); `D:\Otoch IA Solutions\PS Power` vira só o clone de deploy do `deploy.ps1` | No drvfs a bateria rápida levava 11 min (52 s no ext4) e `npm ci` mais de 25 min (49 s); binários Windows/WSL misturados e um `next dev` do Windows travado custaram voltas |
| 2026-12-03 | Merge automático: veredito APROVADO + CI verde → `gh pr merge --rebase` na hora, sem pedir OK ao dono; milestones nunca empilhadas (branch sempre da `main` atual, a próxima só depois do merge da anterior), no máximo 3 ondas | O M17 nasceu em cima do M16 sem merge e custou dois rebases com conflito |
| 2026-12-03 | Revisão enxuta: só BLOQUEANTE reprova; IMPORTANTE e SUGESTÃO viram issues `pos-revisao`; rodada ≥ 2 olha só o que mudou. Doc-sync uma vez por PR (correção de revisão ajusta o doc no próprio commit) | Rodadas extras por pontos que não quebram nada |
| 2026-12-03 | Bateria rápida em paralelo (`pytest-xdist`, `-n auto`, ~15 s); integração continua serial, no CI. `--testmon` descartado | Ganho pequeno sobre 15 s e estado local a manter |
| 2026-12-03 | Listas que só crescem na documentação (pegadinhas, dívidas) com marcadores, item novo no fim | Lista numerada aumentada nos dois lados gerou o conflito do M16 em `docs/apps/canais.md` |
| 2026-12-03 | Fim do chat público `/chat/<loja>`: o chat web só existe no Simulador, autenticado, sob `/lojas/{id}/simulador/...` (SSE com cookie); sem link para o avaliador | Pedido do dono; upload e envio abertos a qualquer um eram risco sem uso |
| 2026-12-03 | Barra de depuração do Simulador alimentada por uma rota só (`/simulador/sessoes/{sessao}/depuracao`) com custo somado no backend em `Decimal`; o painel rebusca ~800 ms e ~3 s após cada resposta | Uma chamada por resposta; dinheiro nunca somado em `float`; o rastro é gravado depois de a resposta chegar |
| 2026-12-03 | Perfil de atendimento por loja ajusta só a **voz** (tom de partida, emojis, ritmo, diferenciais, expressões, cumprimento/despedida) por cima do método da Power; momento do preço, pressão na venda e etapas ficam fora | Não contradizer o método; tudo que é regra continua no código |
| 2026-12-03 | O texto do perfil que entra no prompt é montado pelo código (`bloco_voz`) a partir de campos; a LLM só extrai campos das conversas, que são anonimizadas na requisição e apagadas após a leitura | Injeção e preço antigo nas conversas; privacidade (LGPD) |
| 2026-12-03 | Precedência de tom: o cliente puxa o tom (rapport); a loja define o ponto de partida; um "nunca" da loja (emojis: nenhum) vale sempre e o código remove o emoji | Decisão do dono na entrevista da spec 005 |
| 2026-12-03 | Todo perfil passa pela aprovação da equipe pelo comando `perfil_atendimento.py`, com o roteiro real (14 casos, teto US$ 0,50); só bloqueia caso que passava no padrão e quebrou com o perfil (repetido uma vez); teste incompleto ou controle falho também bloqueia, salvo `--forcar` | Custo medido ~US$ 0,05 por rodada; ruído da LLM separado de regressão real |
| 2026-12-04 | Perfil de atendimento só por formulário: sai a leitura de conversas exportadas do WhatsApp (upload, anonimização, extrator LLM, job). Cumprimentos (até 3), despedidas (até 3) e frases típicas (até 5) viram campos que o dono escreve, com os filtros de valor, número, promoção e palavrão. Substitui a decisão de 2026-12-03 sobre a extração pela LLM | A leitura era a parte mais cara e arriscada (dados de clientes no servidor, anonimização falha com nomes no meio do texto, chamada paga, versão presa) e só rendia o que o dono pode escrever |
| 2026-12-04 | Rapport é uma opção do perfil (ligado por padrão), e o estilo de cada resposta é decidido no domínio (`domain/estilo.py`). Ligado: cliente neutro recebe o tom e o emoji da loja; cliente formal, informal ou de gíria é espelhado. Desligado: vale sempre a loja, sem apelido espelhado. "Emoji: nenhum", tratamento pedido pelo cliente e perfil comportamental valem sempre. A IA recebe uma única linha de estilo por turno e o prompt base não muda. Substitui a precedência de tom de 2026-12-03 | O rapport anulava o tom e o emoji do formulário desde a 1ª mensagem ("neutro" era o padrão); duas instruções concorrentes no prompt |
| 2026-12-04 | Aprovação automática do perfil: cada envio roda o roteiro real no worker. Passou → aprovado; caso quebrado pelo perfil → recusado com motivo em linguagem simples; falha nossa → repete uma vez e depois vai para a equipe (fora do limite). Teto de US$ 0,50 por teste, 3 testes por loja por dia (Brasília). O comando da equipe fica para exceções. Substitui "todo perfil passa pela equipe" (2026-12-03) | Pedido do dono: o perfil que passa no roteiro não precisa de avaliação humana |
| 2026-12-04 | Trava de segurança no teste automático: se nenhum caso passou, o resultado é tratado como falha nossa | O roteiro engole o erro da LLM dentro do caso; com o agente fora do ar, tudo viraria "já falhava no padrão" e o perfil seria aprovado sozinho |
| 2026-12-04 | Uma pergunta por mensagem garantida pelo código **por frase**: fica a primeira pergunta e as seguintes saem, mesmo na mesma linha; cumprimento curto antes dela não conta | Evals reais de 2026-12-04 (`troca`, `quer_24x`): duas perguntas na mesma frase passavam pela limpeza, que só olhava linhas. Decisão do dono: cortar sempre, não só na retirada |
| 2026-12-04 | Depois do "sim" ao pedido, a retirada é combinada com a pergunta pronta do domínio (`pergunta_da_retirada`): só o horário, propondo o dia, quando a data prevista está combinada e a loja abre; senão, dia e horário numa frase | A instrução "pergunte o dia e o horário" induzia duas perguntas. Decisão do dono |
| 2026-12-04 | Preço garantido pelo código na resposta quando o cliente pediu e `consultar_preco` devolveu o valor no turno (gancho `preco_pedido`, 1º de saída); o elogio do código entra depois do cumprimento e da apresentação | Caso `formal` (eval real de 2026-12-04): o preço liberado só saiu na 3ª resposta, e o elogio entrou antes do "Boa tarde" e em dobro |
| 2026-12-04 | A mensagem final do fechamento continua com 🎉📅📍🕘 para todos (menos a loja "emojis: nenhum") | Decisão do dono na entrevista da spec 008 |
| 2026-12-04 | Plano B no transbordo: com o cliente esperando além do prazo da loja (`config_followup.retorno_ia_minutos`, 2 a 60 min, padrão 5, `null` = nunca) e sem fala do vendedor desde a transferência, a IA assume a conversa de vez (inclusive fora do horário, dizendo quando a loja abre) e o vendedor é avisado. Depois disso, novo pedido de pessoa só avisa o vendedor de novo | Bateria de testes de 2026-12-03: 7 de 22 conversas terminaram com o cliente sem resposta depois do transbordo. Decisão do dono na entrevista da spec 009 |
| 2026-12-04 | `chamar_vendedor` só aceita motivos fechados, conferidos pelo código: pedido de pessoa (na fala), pós-venda (na fala), avaliação na loja e acordo fechado; desconto acima do teto segue por `liberar_desconto`. Brinde, acessório, outra marca, dado não cadastrado e palavrão não transferem | A IA transferia por "assunto fora do escopo" e o cliente ficava sem resposta |
| 2026-12-04 | Acordo fechado não transfere mais a conversa: a IA segue respondendo as dúvidas; o vendedor é escolhido, avisado com o resumo e o lead vai para "Com o vendedor" | Decisão do dono na entrevista da spec 009 |
| 2026-12-04 | Frase da IA que fala de erro, falha ou sistema fora do ar vira "Não consegui ver isso agora, já te confirmo." | No teste, "a consulta ao estoque apresentou um erro" chegou ao cliente |
| 2026-12-05 | A IA nunca pergunta a bandeira do cartão: parcela sempre pela maior taxa entre as bandeiras, dita como "até Nx de R$ X" (também na proposta final); com número pedido, aquele número | Bateria de testes de 2026-12-03: o 12x negado "por falta da bandeira". Decisão do dono (spec 010) |
| 2026-12-05 | Estimativa da troca antes da ficha completa: "até R$ X" com modelo e capacidade do usado (o que o cliente contou já desconta), valor estimado com o estado completo e diferença a pagar no Pix e no cartão; data e forma de pagamento não seguram estimativa (continuam exigidas na ficha de confirmação) | Persona de gíria 7 mensagens sem valor; cliente com tudo na 1ª mensagem sem o valor da troca. Decisão do dono (spec 010). Substitui §1.3 para a troca como pré-análise |
| 2026-12-05 | Pergunta ignorada não se repete na resposta seguinte: o código põe na nota do turno o padrão do assunto (capacidade: faixa da menor; cor: só no fechamento; orçamento: 3 iPhones de entrada; data: segue; pagamento: Pix e máximo) e corta a frase se a IA insistir | "Qual capacidade?" 6 vezes e "Qual cor?" 7 vezes no teste. Decisão do dono (spec 010) |
| 2026-12-05 | Teto do roteiro real (deploy e teste automático de perfil) de US$ 0,50 para US$ 0,70 | O roteiro passou a 21 casos (estimativa US$ 0,555). Decisão do dono (spec 010) |
| 2026-12-05 | Equivalente de aparelho fora do estoque: até 3 do mesmo nível (entrada, intermediário, topo), de qualquer marca, os mais novos primeiro (ano de lançamento pelo nome); sem mesmo nível, pergunta o orçamento | S24 virou A21s no teste. Decisão do dono (spec 011) |
| 2026-12-05 | "Um passo acima" só é o mesmo aparelho com mais memória ou modelo mais novo da mesma linha; sem degrau, sem a opção | iPhone 13 Pro Max apareceu acima do 17. Decisão do dono (spec 011) |
| 2026-12-05 | Cores: unidade sem cor fora da lista; com mais de 3, mostra 3 e diz quantas faltam (lista o resto só a pedido) | Cores duplicadas e listas de 8 a 10 cores no teste. Decisão do dono (spec 011) |
| 2026-12-05 | Cadastro: nota fiscal, garantia do novo e do seminovo, "outras informações" (a IA não usa valores dali), moedas aceitas (só informa, sem converter) e regra do débito (normal, com taxa ou desconto de X%) | Perguntas laterais sem resposta no teste. Decisão do dono (spec 011) |
| 2026-12-05 | Juros: a IA responde com parcela e total no cartão (código), "sem juros" se a loja não repassa a taxa; pagamento misto = entrada no Pix sem desconto do Pix + resto no cartão, só se a loja aceita entrada + cartão | Decisão do dono (spec 011) |
| 2026-12-06 | Deploy automático: CI verde na `main` publica na VPS pelo `cd.yml` (fila, sem cancelar); botão manual com commit e roteiro automático/forçar/pular; `deploy.ps1` e o clone de deploy em `D:\` aposentados | Deploy na mão era ruim. Decisão do dono (spec 012) |
| 2026-12-06 | Roteiro real só quando a conversa da IA muda (lista em `backend/scripts/mudancas.py`, comparando com o commit publicado na VPS), no runner do GitHub com chave própria; reprovado só avisa | Custo do roteiro em todo deploy. Decisão do dono (spec 012) |
| 2026-12-06 | CI só em `push`, com filtro por pasta (job pulado = verde; base da branch = merge-base com a `main`; na `main` não cancela) | ~823 min faturáveis em 3 dias. Decisão do dono (spec 012) |
| 2026-12-06 | Chave SSH do CD presa a um receptor com comando forçado (`versao`, `implantar`), sem shell livre | Decisão técnica (spec 012); quem tem a chave ainda publica código como root |
| 2026-12-07 | Roadmap do eval: M25 raio-x da produção (checagens por código nas conversas reais), M26 erro real vira caso de passo e o CD roda casos de passo, M27 juiz calibrado com o dono, M28 uma régua só (eval geral + roteiro) | Eval real caro e instável, só com conversas inventadas. Decisão do dono, a partir do guia de avaliação de agentes da Confident AI |
| 2026-12-07 | Admin geral da plataforma (M26): login sem loja que substitui a marca `equipe`; vê todas as lojas e altera só configuração, ERP, follow-up, perfil, onboarding, estoque e simulador (conversas, kanban e WhatsApp só leitura); tela Lojas com liberar/suspender, criar loja, redefinir senha e aprovar/recusar perfil; sem auditoria de acesso por enquanto. O roadmap do eval desce uma casa (M27 caso de passo, M28 juiz, M29 régua única) | Pedido do dono; spec 014 |
| 2026-12-07 | Valor da troca só no fim da avaliação (estimado + preço com troca, uma vez); antes, só o máximo sem avarias e só se o cliente pedir; nenhuma frase com valor/aviso repetida; respostas longas em até 3 mensagens; foto pedida antes da escolha; parcelas sempre com a troca; "sem juros até Nx" configurável; desconto da oportunidade única avisado na data. Substitui a decisão de 2026-12-05 (spec 010) de dar a estimativa com modelo e capacidade. O roadmap do eval desce uma casa (M28 caso de passo, M29 juiz, M30 régua única) | Caso real do dono (2026-12-07): estimativa repetida em 5 respostas seguidas. Spec 015 |
| 2026-12-07 | 5 métricas de qualidade: regras respeitadas, ferramenta certa, fala fiel, eficiência (código) e tom da loja (juiz, M27); cada uma = % de conversas do dia sem violação | Poucas métricas, bem escolhidas. Decisão do dono (spec 013) |
| 2026-12-07 | Tela "Qualidade da IA" só para a equipe (`usuarios.equipe`, ligado por `scripts/equipe.py`); só clientes reais (sem simulador nem demo); trecho anonimizado; "não é erro" na própria tela; resultado guardado 90 dias; sem alertas por enquanto | Decisão do dono (spec 013) |
| 2026-12-07 | Limite de custo relativo: até 2x a mediana do próprio modelo nos 30 dias anteriores (mínimo de 20 conversas) | Produção usa o `gpt-6-luna` (OpenAI); um valor fixo em dólar não serve para todo modelo. Decisão do dono (spec 013) |
| 2026-12-08 | Toda resposta da IA termina com uma pergunta sobre o próximo item que falta para fechar; o código garante (gancho `pergunta_final`, frase pronta por pendência), exceto com vendedor chamado, acordo fechado, despedida ou ficha completa. O código nunca mais reordena a mensagem (sai `pergunta_no_fim`); a bateria pergunta antes de dizer onde conferir. Preço pedido no meio da avaliação termina com a próxima pergunta da avaliação | Conversa de teste do dono (2026-12-07). Spec 016 |
| 2026-12-08 | Estilo fica com a IA: o código não cola mais elogio, apresentação, lista de opções nem a linha do FAQ; preço pedido e pergunta do próximo passo continuam garantidos, mas o código pede uma reescrita à IA antes de colar a frase pronta; frase proibida é apagada (frase fixa só se não sobrar nada); cor recusada vale a conversa toda; cores comuns em português; aviso de bateria sem dado uma vez por aparelho | Conversa de teste do dono (2026-12-08): "Boa escolha!" em toda mensagem, preto oferecido depois de "nada de preto", lista no topo e "o vendedor confirma" repetido. Spec 017 |
| 2026-12-08 | Identidade visual oficial "Equatorial Axis" no painel: Deep Space, roxo e ciano; logo novo (anel cortado pela lente, "AI" em gradiente); tema padrão escuro; barra lateral e login sempre em Deep Space; ação principal ciano no escuro e roxo no claro; a IA é marcada pelo símbolo em gradiente + "IA" (o âmbar sai); gradiente só em marca e IA, nunca em estado; etapas e gráficos com cores revalidadas (laranja, azul profundo, rosa, verde, cinza). Substitui a identidade provisória da spec 002 (que proibia gradiente). EquAItor é a marca-mãe e o painel é o produto "Atendimento" | Manual oficial da marca entregue em 2026-12-08 e protótipo aprovado pelo dono. Spec 018 |
| 2026-12-08 | Onboarding em 3 capítulos (Sua loja, Suas regras, Conectar) no painel, sem mudar as 11 abas do servidor; no máximo uma frase de apoio visível por cartão, o resto no "?" (há teste); "Sobre o seu negócio" uma pergunta por vez; exemplo de preço "Como o cliente vai ver" calculado no servidor com as regras ainda não salvas (mesma conta da IA, maior taxa entre as bandeiras). O dono autorizou aprovar PRD e tech-spec automaticamente nesta milestone | Pedido do dono: a M30 só trocou a cor e o logo, e o onboarding seguia com muito texto. Spec 019 |
| 2026-12-08 | Painel do dia a dia: entrada em **Hoje** (números do dia, "Precisa de você", quem atende, funil, calculados no painel sobre a lista de leads e os eventos em tempo real, sem rota nova); menu de quatro itens (Hoje, Conversas, Desempenho, Ajustes) + "Minha loja" até o envio do onboarding; Conversas em Quadro/Lista (`/kanban` redireciona); cartões com canal, aparelho, urgência (≥ 5 min aguardando vendedor, só no painel) e soma por coluna; passe da IA em três linhas (Quer, Troca, Paga) | Protótipo aprovado e reclamação do dono sobre excesso de texto. Spec 020 |
| 2026-12-09 | Texto de apoio à vista no painel todo: no máximo 60 caracteres, uma frase, sem ponto e vírgula e sem "lead"; a explicação vai para o "?" (regra nunca apagada). Um varredor do código (`src/test/textos-curtos.ts`) quebra o teste quando um texto novo passa disso (fora: "?", erros, texto do servidor, vitrine). Follow-up com interruptor que salva na hora, sequência e ajustes finos fechados; "Se o vendedor não responder" em cartão próprio; ERP com selo de estado; Desempenho com custo, tokens e erros em "Detalhes técnicos" fechado | Reclamação do dono (2026-12-09): ainda muito texto nos subtítulos. Spec 021 |
| 2026-12-09 | Worker com até **40 conversas simultâneas** (`WORKER_MAX_JOBS`, antes 10, o padrão do arq) e janela de agrupamento de **6 s** (`FILA_JANELA_S`, revê a decisão de 2026-11-22 de 10 s); o turno não segura conexão do banco durante a chamada à IA (teste de integração) e o rastro grava `tempo_fila_ms` (spec 022, #382) | Teste real de 30+ conversas: 38,6 s de média, ~20 s de fila com o pico travado em 10 jobs e a VPS ociosa (95% do turno é espera pela OpenAI). k6 com 300 msg/min: p50 de 90 s com 10 vagas e de 14,9 s com 40, nada perdido. Janela menor gera mais respostas descartadas entre 6 e 10 s; limite de chamadas da OpenAI (~16/s no pico) a conferir pelo dono |
| 2026-12-10 | Preço do aparelho travado em modelo + capacidade + **data da compra** (trava total: pedir de novo não libera; "ainda não sei" conta como resposta); sem a condição saem os dois preços, novo primeiro; a cor só segura o preço quando as cores têm preços diferentes (pede, insiste uma vez, depois sai a mais cara); acabou a faixa "a partir de"; cores sempre todas, em lista "- X" com maiúscula; desconto ou desinteresse depois do preço oferece a cor mais barata uma vez, antes dos degraus | Rodada 4 de testes (2026-12-09): preço preso atrás de cor e condição foi a maior causa de falha. Decisão do dono, spec 023. O relatório sugeria não travar na data; o dono manteve a data na trava |
| 2026-12-10 | Negociação: teto de desconto em **% do preço** (`desconto_teto_pct`, opcional; sem ele vale o teto em reais); com o preço mostrado o degrau sai na hora (a cor mais barata antes); preço de concorrente comparado pelo código (o nosso menor → "o nosso já sai por"; maior → degraus até cobrir ou o teto, senão vendedor); "vou embora" → contraproposta ou vendedor, nunca pergunta de cadastro; recomendação só na marca pedida e "mais em conta" só a pedido; troca limitada ao menor preço de venda do mesmo modelo e capacidade. **Preço mínimo de item não é tratado** (decisão do dono: é cadastro do lojista) | Rodada 4 de testes (2026-12-09), itens 3, 4 e 6. Spec 024 |
| 2026-12-11 | Chave do Mercado Phone **por loja**: cada cliente gera a chave na conta dele (platform.mercadophone.tech/account, Somente leitura) e cola o link MCP ou a chave em Ajustes; a chave fica cifrada (Fernet, `CHAVE_MESTRA_SEGREDOS`) na tabela `credencial_erp` e nunca volta ao painel; Testar lista as lojas da chave e a unidade é escolhida numa lista; **toda loja com chave própria, inclusive a Power** (`MERCADOPHONE_API_KEY` sai do servidor; `migrar_chave_erp.py` copia a chave atual uma vez); dono e admin geral podem trocar; chave recusada mantém o estoque, avisa e segue tentando; conexão fica em Ajustes, fora do onboarding | Cada cliente novo tem conta própria no Mercado Phone e não há acesso de parceiro. Decisão do dono, spec 025 |
| 2026-12-11 | Cloudflare na frente da VPS: backup diário às 3h do banco e das mídias novas, **criptografado na VPS** (rclone crypt, senha só do dono, nunca junto da `CHAVE_MESTRA_SEGREDOS`) no R2, com retenção 7 diários + 4 semanais + 6 mensais e aviso por e-mail pelo Healthchecks.io; Turnstile **em todo login**, invisível, conferido antes da senha (recusado conta no limite; **Cloudflare fora do ar libera o login** só com o limite de tentativas); proxy laranja com SSL Full (strict) e Origin CA, IP real pelo `X-Real-IP` do Caddy, **80/443 só para a Cloudflare** (`ufw`), **sem filtro por país**; a regra de retenção mora em `backend/scripts/`, fora de `app/domain/`, para não disparar o roteiro pago no CD | Não havia backup (tudo só na VPS), o login só tinha o limite de tentativas e a VPS ficava exposta. Decisão do dono, spec 027 |
| 2026-12-11 | Nome do cliente pelo perfil do WhatsApp (primeiro nome sem emoji; perfil que não parece nome → a IA pergunta uma vez; o nome dito pelo cliente vale mais); **valor do aparelho da troca escondido por padrão** (opção da loja "Mostrar ao cliente quanto vale o aparelho da troca", tabela `troca_loja`, desmarcada em todas as lojas; desmarcada, só o valor final com a troca descontada, e o valor da pré-análise só se o cliente perguntar); preço com troca só depois da data da compra; desconto com a ficha no ar sai em uma frase ("Consegui R$ X: fica R$ Y. Fechamos assim?") e a ficha final sai uma vez no aceite (`confirmar_pedido` recusa com a ficha desatualizada); pedido de desconto sempre pela ferramenta; concorrente sem valor → perguntar quanto estava; contraproposta com valor passa pelo código | Conversa real de 2026-12-11 (iPhone 15 Pro Max com iPhone 12 na troca) e pedido do dono. Spec 028; executada antes do merge da M37 por decisão do dono |
| 2026-12-11 | Backlog no **Jira** (projeto SCRUM, otochpower.atlassian.net) em vez de GitHub Issues/Milestones: milestone = épico, issue = tarefa, onda/módulo/`pos-revisao` = labels; status Backlog → Em desenvolvimento → Em análise → PR reprovado → Concluído, movidos pelo orquestrador. GitHub fica com código, PR e CI/CD; commits citam `SCRUM-<k>`. Issues abertas migradas (label `github-<N>`); a M38 termina no fluxo antigo. Detalhes em CLAUDE.md §2 | O dono enxerga melhor o backlog num quadro do Jira do que nas issues e milestones do GitHub. Decisão do dono |
| 2026-12-12 | Nova tentativa só em consulta sem efeito (`CONSULTAS_SEM_EFEITO`: consultar_estoque, confirmar_item, consultar_preco, recomendar_aparelho, sugerir_upgrade) e em `EstoqueIndisponivel`; falha inesperada em ferramenta com efeito não repete e já passa ao vendedor (`consulta_falhou`), e o evento `ferramenta_erro` com traceback continua gravado | Repetir ferramenta que envia foto ou grava estado pode duplicar o efeito. Decisão técnica do orquestrador na M39 (spec 029) |
| 2026-12-12 | **Landing pública no endereço principal** (`/`): visitante sem sessão vê a landing; quem tem o cookie da sessão é desviado por `proxy.ts` para `/inicio`, que guarda o redirecionamento antigo da raiz (admin → Lojas, onboarding pendente → Minha loja, demais → Hoje). O desvio só olha se o cookie existe; a validade continua com a guarda do painel. **Login em duas colunas** (arte do eixo à esquerda, formulário à direita, sem mudar o comportamento). Landing e login sempre em Deep Space. Sem contato para quem não é cliente e sem "esqueci a senha" por enquanto | Pedido do dono a partir da prévia aprovada (opção A do login). Spec 030 |
| 2026-12-12 | **Login volta à tela de uma coluna** (a de antes da M40: logo grande, assinatura, formulário e o arco ao fundo, sem link para a landing). A landing em `/` e o desvio de quem já entrou ficam. A `ArteEixo` continua no design system, sem uso em tela | O dono viu o login em duas colunas em produção e pediu a versão anterior. SCRUM-176; revoga o item 8 do PRD 030 |
| 2026-12-12 | **Mensagem sem resposta tem uma nova tentativa e depois vai ao vendedor** (`decidir_apos_falha`, contagem de eventos `turno_falhou` por mensagem, sem migration): turno que falha ou estoura (`TURNO_TIMEOUT_S`=240, abaixo do `job_timeout`=300) rebobina o cursor e reagenda; na 2ª falha a conversa vai ao vendedor com "Vou pedir pro vendedor te responder, ele já te chama.". Cancelamento (deploy) só rebobina. Mensagem repetida ainda não atendida é reagendada. A varredura a cada minuto aplica a mesma regra a mensagens sem resposta há 5 min, ignorando as com mais de 2 h | Nenhuma mensagem pode se perder em silêncio, sem tentar para sempre. O teto de 2 h evita que liberar uma loja responda conversas antigas. Decisão do dono (spec 031) e técnica do orquestrador (2 h) |
| 2026-12-12 | **Vídeo, localização e contato vão ao vendedor** (motivo `midia_nao_suportada`, frase "Vou chamar alguém da equipe pra ver isso com você.", sem LLM na resposta); com o vendedor atendendo, só aviso. Figurinha e reação só têm resposta como 1ª mensagem. **Uma conversa por lead** (índice único; a migration 0022 junta duplicadas, mantendo a mais recente) e trava da conversa de 300 s renovada a cada 60 s | Decisão do dono (2026-12-11, SCRUM-137) e spec 031 |
| 2026-12-12 | **Retorno da IA com opções da loja** (`config_followup`): A "a IA volta mesmo que o vendedor já tenha falado" (prazo do retorno, contado da 1ª mensagem do cliente depois da última fala do vendedor) e B "a IA retoma se o cliente ficou esperando calado" (prazo próprio, 15 min de 5 a 120, uma vez por transferência, só no horário da loja, frase de retorno + retomada redigida sem ferramentas). As duas nascem **ligadas**, também nas lojas existentes. "A IA nunca volta" desliga tudo. A espera vale até 12 h (antes: prazo + 60 min) | O cliente ficava sem resposta quando o vendedor falava uma vez e sumia, ou quando ficava calado depois da transferência. Decisão do dono (spec 032, SCRUM-138) |
| 2026-12-12 | **Erros apontados pela loja e regras da equipe**: qualquer login da loja aponta uma mensagem da IA com a resposta certa (o admin geral não aponta); a equipe decide ("virou regra", "não é erro", "já resolvido") com nota visível à loja; regras da equipe por loja (até 30 de 300 caracteres, só o admin edita, a loja lê) entram no bloco da loja do prompt na próxima mensagem, sem teste pago. A IA não aprende sozinha | Pedido de Achei, Laviola e grupo (SCRUM-142). Decisões do dono na entrevista da spec 033 |
| 2026-12-14 | **Horário de atendimento da IA** (tabela `horario_ia`; sem linha = 24h, o padrão): por dia da semana, fechado ou início–fim no mesmo dia (não passa da meia-noite), separado do horário da loja, sem feriados. Fora da janela a IA fica calada (turno, vigia, varredura, retorno da IA e follow-up, pela `GuardaLiberacao`; o simulador ignora), a conversa não muda de dono e o vendedor recebe um aviso no WhatsApp por período fechado, sem LLM. Na abertura, um cron a cada minuto retoma o que foi calado e não teve resposta da equipe, até 72 h, com desculpa pela demora | Pedido da Achei (SCRUM-143). Decisões do dono no Jira (2026-12-11) e na entrevista da spec 034 |
| 2026-12-14 | **Jira reorganizado**: projeto passa de `SCRUM` para `EQ` (chaves antigas redirecionam); **sem épicos**: backlog único de tarefas (ideias com o label `ideia`), tarefa grande com **subtarefas** por onda (1 subtarefa = 1 commit), agrupamento por labels; **sprint semanal** `Semana DD/MM` montada na revisão de segunda; prioridade no campo do Jira (sai o label `p1`). Branch `task/<NNN>-<slug>`; a numeração `M<NN>` termina na M46 (a M45 virou a tarefa EQ-228 e a M46 a EQ-229, com as partes como subtarefas). Sprint P1 fechada; a "Semana 14/12" só com a M45. Detalhes em CLAUDE.md §2, "Jira". | O dono quer revisar o backlog toda segunda e juntar numa sprint o que importa na semana; épicos eram uma camada a mais sem ganho para um time pequeno, e a subtarefa mostra a evolução da tarefa grande |
| 2026-12-14 | **Eval de próximo turno, uma régua só** (spec 035): o roteiro da Power e o eval geral saem; os casos de passo (`backend/evals/passo/casos/`, histórico fixo e só a próxima resposta avaliada) rodam 3 vezes cada; crítico que falha em 2 de 3 reprova (saída 1); desejável nunca reprova e só mostra queda contra a linha de base da `main`; falha nossa (sem chave, teto, provedor fora) só avisa. Fumaça de 5 conversas de ponta a ponta (no modo falso só a que tem roteiro). O teste automático do perfil roda os mesmos casos (1 tentativa, US$ 0,70). Teto do eval real: US$ 1,00. Na M45 o CD ainda roda o eval e só avisa; a M46 leva o eval para antes do merge (crítico reprovado bloqueia) e cria "Corrigir no agente" e o rascunho de caso a partir do apontamento | Pedido do dono (2026-12-14): eval confuso, três réguas, falha só aparecia depois do merge. Cumpre o roadmap do eval de 2026-12-07 (caso de passo e régua única) |
| 2026-12-14 | **Curadoria do eval e calibração do juiz** (spec 036, EQ-238): tela "Eval da IA" no admin. O botão roda o eval de passo no worker da VPS (LLM de produção, US$ 1,00 por rodada, uma por vez, até 3 por dia; falha sem gasto não conta). O admin marca Concordo/Discordo em cada critério do juiz e em cada checagem e decide cada caso (aprovado/ajustar/arquivar, rubrica e gravidade editáveis). Golden pronto = todos os não arquivados aprovados, uma tentativa revisada por caso e concordância exata ≥ 90% na última rodada. A curadoria volta ao repositório por export + `python -m evals.passo.curadoria aplicar` (`backend/evals/passo/curadoria.json`; arquivados saem do eval e do teste do perfil). A M46 passa a usar a migration 0027 e o portão considera só os casos aprovados | O dono quer revisar as respostas do LLM-as-a-judge antes de o eval bloquear PRs: 39 de 45 casos eram críticos sem revisão humana, e a 1ª rodada real (37/50) não dizia se o erro era da IA, do caso ou do juiz |
| 2026-12-14 | **Conversa direta** (spec 037, caso real de 2026-12-14): etapas do aparelho capacidade → condição → cor → data, uma por mensagem, cada resposta com a disponibilidade da próxima; capacidade, condição ou cor puladas ou "tanto faz" assumem a opção mais cara (`opcao_mais_cara`) com aviso em meia frase; a data continua travando o preço; depois da data o preço sai e termina com a pergunta da troca (a cor de mesmo preço vem antes da troca); bateria do seminovo só depois da escolha ou quando o cliente pergunta; sem "últimas unidades" em nenhum ponto; cor sempre em português (`cor_ao_cliente`); duas perguntas na resposta pedem uma reescrita, e o corte `uma_pergunta` fica como rede. **Reverte parte das specs 023 e 016** (dois preços; troca antes da data). | Mensagens longas com avisos não pedidos e duas perguntas na mesma mensagem; o dono quer uma etapa por vez, conduzida para a venda |
| 2026-12-15 | **Taxas da maquininha puxadas do ERP** (spec 038, EQ-144): o Mercado Phone não tem tabela de troca (EQ-145, catálogo do MCP em `docs/mercadophone.md`), mas `list_payment_methods` traz as taxas por parcela. A cada sincronização do estoque as taxas são lidas e montadas no domínio (bandeira pelo nome; genérica vale para todas; duplicadas pela maior; só cartão); com taxas, o ERP substitui a tabela e a grade fica só leitura com o selo "Do ERP"; falha mantém a última; ERP sem taxas volta à planilha com os últimos valores; opção "Usar as taxas do cartão do ERP" em Ajustes, ligada por padrão. Repasse, sem juros e regra do débito continuam no painel | Pedido de Achei, Laviola e grupo antes de ligar a IA; evita digitar duas vezes e taxa velha na parcela. Decisões do dono na entrevista de 2026-12-15 |
| 2026-12-15 | **Identidade visual revisada** (spec 040, EQ-276): preto neutro #0C0C0C (escuro), claro #EBEEF2, ciano #00DAFF, superfícies sem matiz; Axiforma local (`next/font/local`, 4 pesos) em títulos e texto, Geist Mono nos números; símbolo e logotipo redesenhados, com ® só nos logos grandes (login e topo da landing); frase "Inteligência de negócio através de IA.". Logo **reconstruído dos PNGs** (geometria medida + Axiforma Medium esticada ~26%) até o designer mandar os SVGs (EQ-285). Fonte usada sem a licença Web, que o dono providencia depois | Revisão da marca pelo designer (Drive, 2026-12-13); o dono preferiu não esperar os vetores |
| 2026-12-15 | **Ajustes em grade com painéis** (spec 041, EQ-281): a tela vira 9 blocos em 3 grupos (Sua IA, Atendimento, Loja e sistema) com ícone, nome e estado; a explicação vai para o "?"; cada ajuste abre num painel lateral (tela cheia no celular); o ERP sem conexão é um passo a passo de 4 passos; Testar a IA no topo; `?ajuste=<id>` abre um painel. Primeira tela da simplificação geral (Onboarding e questionário da voz vêm depois). A branch partiu da 040 sem merge, exceção autorizada pelo dono | Pedido do dono (2026-12-15): telas com títulos e subtítulos empilhados assustam; quer Ajustes mais didático e visual |
| 2026-12-15 | **Onboarding em trilha** (spec 043, EQ-306): as 11 etapas numa trilha vertical em 3 capítulos com o estado em ícone e palavra (Feita, Agora, Na reunião, Falta, opcional) e "N de 10 prontas"; um título por etapa com o "?"; ordem livre e Continuar para a próxima etapa obrigatória que falta (o Atendimento opcional é pulado; sem nada faltando, a Revisão); no celular, "Etapa N de 11" abre a lista | Pedido do dono (2026-12-15): etapas mais visíveis e progressivas, no mesmo padrão da tela de Ajustes |
| 2026-12-15 | **Pausa da IA pelo dono** (spec 044, EQ-311): interruptor "IA atendendo" no topo de Ajustes para o dono e o admin; `lojas.ia_pausada` separada de `situacao_agente` (suspender e liberar não a apagam); pausada, a IA fica calada como na suspensão (turno, vigia, varredura, retorno, follow-up e comandos do cliente), o simulador continua; ao religar só responde mensagens novas; selo "IA desligada pela loja" na tela Lojas | Pedido do dono (2026-12-15): o lojista precisa pausar a IA sem depender da equipe |
| 2026-12-15 | **Merge só depois da avaliação local do dono** (EQ-273): quando o revisor aprova e o CI fica verde, a `/executar` sobe o projeto no local com a branch do PR, confere no navegador e mostra ao dono; o merge (que é o deploy) só com o OK dele | O dono quer ver a mudança funcionando antes de ir para produção (a tela do eval da 036 entrou e ficou confusa) |
| 2026-12-15 | **Cadastro do ERP do jeito de cada loja** (spec 042, EQ-296): a decisão sobre o item do Mercado Phone sai do adaptador para o domínio (`traduzir` com as regras da loja: tipos de celular, textos de disponibilidade, código de estado/capacidade, modelos confirmados, correções, ignorados); o que não fecha vira **pendente** (não vai à IA de atendimento) com sugestão da IA (Haiku, teto 200/dia/loja) validada pelo código; confirmar/classificar vira regra; alertas calculados (zero, queda ≥ 50 %, pendentes > 1 dia); comando `cadastro_erp.py` até as telas (spec seguinte, mesmo PRD); com as regras padrão, disponibilidade nova e estado/capacidade sem certeza viram pendente em vez de descarte | Laviola com 1013 itens descartados desde 11/12 (tipos ANDROID/IOS usados para fins fiscais); decisões do dono na entrevista de 2026-12-15 |
| 2026-12-15 | **Perfil de atendimento vale na hora, sem teste** (spec 045, EQ-324): sai o teste automático pago do M19 (job, varredura, limite de 3 por dia, situações `em_teste`/`em_revisao`) e a exceção do §1.6 do `CLAUDE.md` para esse fluxo. O envio exige o aceite do dono ("as frases são responsabilidade da loja"), grava quem enviou, quando e o texto aceito; cada mensagem da IA grava `mensagens.perfil_versao_id`. A equipe só derruba a versão em uso (volta a anterior). A migration 0030 publica a pendente mais nova de cada loja (inclui as recusadas pelo teste) e é só aditiva. Substitui a aprovação automática de 2026-12-04 | Decisão do dono (2026-12-15): a Demo Celulares ficou em "testando" e foi recusada sem caminho claro; o texto livre é responsabilidade da loja e a prova (aceite + versão por mensagem) basta |
| 2026-12-16 | **Logins da equipe da loja com papéis** (spec 046, EQ-331): cada login de loja é **gerente** (tudo, mais a gestão de acessos em Ajustes) ou **vendedor** (só Hoje e Conversas: as dele, as da IA sem vendedor e as aguardando sem vendedor; conversa alheia = 404); o login de hoje vira gerente; "Atendendo como" saiu (quem atende vem do login); o gerente assume com o próprio nome por um vendedor de 0% criado na hora (fora do rodízio); rota de loja nasce só do gerente | Pedido do dono (2026-12-15): logins diferentes por loja com papéis de gerente e vendedor |
| 2026-12-16 | **Voz da loja nas perguntas prontas** (spec 050, EQ-354): as perguntas da qualificação que o código escreve (capacidade, condição, cor, data, troca, pagamento e uso) ganham versões formal, neutra e descontraída pelo estilo do turno quando a fonte é a loja, com um emoji fixo por pergunta só em "bastante emoji"; sem perfil ou com o rapport seguindo o cliente, o texto de antes. Ritmo consultivo = pergunta do uso feita pelo código, uma vez, antes da capacidade. Pergunta sobre a condição não grava a escolha (`escolheu_condicao`, na dúvida não grava). Bateria do seminovo pedida sai por cor no texto pronto. As frases de exemplo, cumprimentos e despedidas seguem como inspiração | Conversa de teste do dono na Demo Celulares (2026-12-16): quase tudo era texto pronto do código, a pergunta sobre a bateria virou escolha do seminovo e a IA negou a bateria que depois citou |
| 2026-12-16 | **Conversas do jeito do atendente** (spec 047, EQ-332): a Lista vai pela última mensagem. No topo fica o bloco "Precisa de você", com o selo Nova e o contador de não vistas, guardados no servidor por login (`leads_vistos`, `leads.vendedor_atribuido_em` por gatilho). Assumir e responder contam como visto. O gerente filtra por vendedor. O número aparece no menu e na aba, com som e notificação do navegador (o silêncio fica no navegador). No celular, a conversa abre em tela cheia. |
| 2026-12-16 | **Admin geral conecta e desvincula o WhatsApp da loja** (spec 051, EQ-377): as rotas do WhatsApp da loja passam a `loja_autorizada_admin_altera`; Desvincular é logout na Evolution (a instância e o webhook ficam); o número só aparece com a conexão aberta; o QR se renova a cada 20 s e pausa em 2 min | O dono conecta o número do cliente na reunião de onboarding; a regra de só leitura (046) escondia o QR dele em produção (caso de 2026-12-16) |
| 2026-12-17 | **Próximo passo único** (spec 052, EQ-389): um decisor no domínio (`proximo_passo.decidir`) escolhe um objetivo por turno, que é o único pedido de pergunta à IA; ganchos e ferramentas passam a dar só fatos e um `Candidato` (dado), nunca ordem de pergunta ou de tamanho; o código não cola nem corta mais a pergunta (só pede uma reescrita e grava `objetivo_nao_cumprido`). Sem nome no WhatsApp, a 1ª resposta pede o nome (ritmo direto: fatos + nome; consultivo: só cumprimento + nome), e o passo que perdeu para o nome volta no turno seguinte (`passo_adiado`). Orientações de fluxo de negócio (chamar a proposta, consultar o estoque antes, oferecer todas as opções) ficam no objetivo. PR #486 (spec 048, nome antes do preço) fechado sem merge | Conversa real de 2026-12-17 ("Como posso te chamar e quer conferir esse modelo?") e o levantamento do mesmo dia: 9 fontes de próxima pergunta, 16 de 22 ferramentas mandando perguntar, 30 combinações em choque |
| 2026-12-16 | **Telas do cadastro do ERP** (spec 049, EQ-346): menu "Estoque do ERP" com três páginas (Pendentes, Regras, Importados) ligadas por abas; dono e admin confirmam, editam, classificam no próprio item e confirmam em lote as sugestões completas; voltar da lista "não é celular" volta na próxima sincronização; correção de importado vale para os próximos do mesmo modelo (EQ-315); faixa no topo do painel e selo na tela Lojas; sem migration (campos novos nos jsonb) | O lojista não via os pendentes da 042; decisões do dono na entrevista de 2026-12-15 |
| 2026-12-17 | **Horário da loja em grade e ganho fora do horário** (spec 053, EQ-401): o horário de funcionamento sai do texto livre e vira uma grade de 7 dias gravada no formato canônico (`seg: 09:00-18:00`, que retirada, relógio do turno e retorno da IA já liam) mais uma observação (feriados); o texto antigo é convertido por função pura na migration 0033, tudo ou nada por loja; o Desempenho mostra no topo o que a IA fez com a loja fechada (conversas com resposta da IA fora do horário, vendas pela regra de acordo fechado no período, fatia, espera evitada até a abertura, prontos para o vendedor), com a grade atual valendo para o passado. Horário da loja e Horário da IA seguem separados | Pedido do dono (2026-12-17): deixar evidente o ganho do lojista fora do horário comercial; o texto livre não era lido por nada que dependia do horário |
| 2026-12-17 | **O código não reescreve a resposta da IA** (spec 054, EQ-408; junta EQ-396 e EQ-397): preço, estimativa da troca e cor mais barata têm só uma rede mínima (depois da reescrita, o código acrescenta a frase do valor antes da pergunta da IA, sem tirar nem reordenar nada); ameaça de ir embora sem desconto depois da reescrita passa ao vendedor com o aviso fixo (o código não escreve mais a contraproposta); troca presumida, pergunta repetida, valor repetido e frase de retorno viram conferência com reescrita, sem corte nem colagem, e quando a reescrita não resolve fica o evento `conferencia_nao_cumprida`; prompt fixo alinhado e sem ordens de tamanho; contagem de perguntas emendadas mais estreita | Continuação da spec 052, pedida pelo dono em 2026-12-17 |
| 2026-12-17 | **Abertura fixa, voz de vendedora e valor repetido** (spec 056, EQ-430): a 1ª resposta da conversa é uma mensagem pronta do código ("Boa tarde! Meu nome é <atendente>, <papel> da <loja>. Como posso te chamar?"), sem LLM quando o nome é desconhecido, nos dois ritmos; com o nome do WhatsApp, a abertura sai com o nome e a IA responde numa mensagem separada; casos de parada vencem. Saem os modos `FATOS_E_NOME`/`SO_CUMPRIMENTO` da 052. A IA fala como vendedora (regra no prompt, textos das ferramentas em linguagem de loja, checagem `linguagem_de_sistema` na Qualidade). O valor repetido é conferido contra os valores já ditos na conversa toda (`valores_ditos`), não só a última resposta. Sem artigo antes do nome da atendente: o código não adivinha gênero. | Conversa de teste local do dono (2026-12-17): abertura que variava e narrava o sistema, "ficou confirmado", preço repetido. |
| 2026-12-17 | **Conversa do simulador fora do painel** (spec 057, EQ-437): conversa de teste = canal `webchat` (`e_conversa_de_teste`, na application); some do Kanban, da Lista, da tela Hoje, do SSE de todo papel e do Desempenho, só por filtro de leitura (nada apagado, as antigas de produção somem no deploy); o handoff do simulador não distribui nem avisa o vendedor; o detalhe do lead continua aberto para a barra de depuração | Pedido do dono (2026-12-17): as conversas de teste poluíam o painel e acionavam vendedores |
| 2026-12-18 | **Momento do preço sem colagem e oferta da opção única** (spec 059, EQ-449): o 1º pedido de preço espera o produto definido e a data (a IA reconhece o pedido e pergunta o que falta); o 2º pedido do mesmo aparelho libera o valor na hora, mesmo sem a data, com "a partir de" (menor preço entre as opções que batem, a opção entre parênteses) se faltar capacidade, condição ou cor. Volta, com outra forma, a regra de 2026-11-30 que a spec 023 tinha tirado. O código não cola mais o valor nem a estimativa da troca no texto da IA: a conferência pede uma reescrita e a falta que sobra vira `conferencia_nao_cumprida` e a checagem `valor_liberado_nao_dito` na Qualidade; `preco_demorou` conta do 2º pedido. A única opção do estoque é oferecida ("serve pra você?") quando o cliente não disse capacidade, condição e cor; a condição não dita vale como "novo" se a opção é nova. | O dono sentiu a conversa engessada; a frase colada pelo código era a parte que mais soava fora do tom. Caso real de 2026-12-17: a opção única confirmada sozinha e elogiada como "escolha". |
| 2026-12-18 | **Conversas modelo no prompt** (spec 063, EQ-479): 5 conversas aprovadas pelo dono entram no fim do `sistema_base.md` como jeito de conduzir (valores em lacunas, objetivo do turno em cada fala, abertura sem nome de atendente); "lacrado" só na fala da IA (ficha, fechamento e `rotulo` seguem "novo" até a EQ-480); duas opções numa frase, três ou mais em lista (no código, só as cores); quem não tem modelo na ficha e cairia no orçamento ou na marca ouve antes a pergunta do uso, em qualquer ritmo; frase com lacuna entre colchetes é apagada na saída. Nenhuma regra do prompt foi cortada (fica para depois do eval de naturalidade, EQ-486). | O dono quer a conversa menos de formulário já; exemplos ensinam o tom melhor que proibições. Decisão do dono: "Para casos em que o cliente não tem certeza do aparelho, devemos iniciar esse comportamento mais questionativo com o cliente." |
| 2026-12-19 | **CD só pelo botão manual** (spec 064, EQ-498): sai o gatilho do CI verde na `main`; o deploy é o botão Actions > CD > Run workflow, com o `ref` e o modo do eval de passo de antes. O merge na `main` deixa de ser o deploy. | Decisão do dono: "Quero testar tudo localmente primeiro." Ele publica quando decidir. |
| 2026-12-19 | **Números em vez de frases prontas: produto** (spec 065, EQ-480): `consultar_preco`, `consultar_estoque` (cores e condições), `recomendar_aparelho` e a estimativa de `registrar_usado` devolvem só dados e a IA escreve a frase; um conferidor de valores (`domain/valores_conferidos` + `turno/valores`) exige que todo R$ da resposta tenha origem (ferramenta, já dito, cliente), exato (arredondado é erro): uma reescrita e depois a `frase_reserva` da ferramenta (a frase de antes, que nunca vai à IA); no preço, Pix e parcela exatos obrigatórios; ficha e fechamento dizem "lacrado"; sai a pré-análise da estimativa. A negociação (desconto, concorrente, cor mais barata, desconto por prazo, upgrade) segue com `texto_pronto`. | Decisão do dono (2026-12-19): a resposta metade código, metade IA tinha emenda visível; o código continua decidindo cada valor e o cliente nunca vê valor errado. |
| 2026-12-19 | **Objetivo do turno como intenção** (spec 066, EQ-481): quando o cliente pergunta algo ou só comenta (nada novo na ficha) e a resposta anterior da IA teve pergunta, a pergunta do próximo passo fica opcional (`Objetivo.pergunta_opcional`, o verificador não cobra); no máximo uma resposta seguida sem pergunta; o preço travado pela data continua cobrando. "Tanto faz" ou etapa ignorada assume a opção mais em conta que atende o uso (era a mais cara; na condição, em geral o seminovo); fotos, vídeos e jogos assumem 256GB sem perguntar a capacidade (gravada na ficha, `assumida.motivo: "uso"`). | Decisão do dono (2026-12-19): a conversa virava questionário e a IA atropelava as perguntas do cliente ("o 16 é melhor que o 15?" ignorado duas vezes); assumir a mais cara soava empurrado. |
| 2026-12-19 | **Passos permitidos** (spec 067, EQ-482): o decisor continua escolhendo o passo preferido e manda até 2 alternativas entre passos livres (nome, uso, data, a próxima etapa do aparelho e, depois do preço, troca e pagamento); a IA escolhe a que encaixa no que o cliente disse; pergunta sobre assunto livre reconhecido fora do conjunto (preferido livre) reescreve uma vez, assunto que o cliente trouxe ou não reconhecido passa; se a IA escolheu uma alternativa, o preferido volta como `passo_adiado`. As travas (etapas do aparelho em ordem, data antes do preço, troca depois do preço, avaliação do usado, escolha de opção, paradas) seguem sem alternativas. | Decisão do dono (2026-12-19): a ordem fixa do código não lê o cliente; a IA lê, então escolhe dentro do que o código permite. |
| 2026-12-20 | **Só grava a escolha que o cliente fez** (spec 069, EQ-520): modelo, cor, capacidade, condição, aparelho confirmado e "tanto faz" só entram na ficha com prova (a fala do turno cita, já estava na ficha, aparelho oferecido que o cliente escolheu ou cor/capacidade única); pergunta nunca é escolha nem "tanto faz"; modelo parecido com um recomendado ("16" depois do "16e") é recusado para a IA mostrar os dois com o preço; com um oferecido só, "pode ser" escolhe esse. | Caso real do dono (2026-12-19): a IA confirmou dois aparelhos quando o cliente só perguntou qual era melhor, gravou "tanto faz" numa pergunta e o iPhone 16 no lugar do 16e. Decisões do dono: cor única confirma e avisa; parecido pergunta; aceitar o oferecido vale para capacidade e condição. |
| 2026-12-21 | **A IA vê só o estado do turno atual** (spec 070, EQ-483): a mensagem de estado deixa de ser gravada na transcrição; é montada uma vez por turno e vai logo depois da fala do cliente só na 1ª chamada do turno e na reescrita (medido na fumaça real: com o estado no fim, a IA repetia ferramentas em ciclo, 81 chamadas contra 18; com o estado em todas as chamadas, o cache da OpenAI não valia entre turnos e o custo subiu ~40%; do jeito final, 9% abaixo da `main`); uma linha "Mensagens de DD/MM (dia)" entra na transcrição quando o dia muda (`estado.dia_marcado`); o texto do estado de cada chamada vai para o rastro (`chamadas_llm[].estado_lido`) e aparece no cartão do turno do painel; as conversas que já existiam ficam com os estados gravados; os casos do eval de passo perderam os estados do histórico. | Avaliação da arquitetura da IA (2026-12-18): numa conversa de 20 turnos a IA lia 20 estados, 19 vencidos. Decisões do dono: só as conversas novas ficam limpas; linha da data quando o dia muda; estado no rastro para investigar erros; fumaça real na `main` e na branch antes do merge para comparar o custo. |
| 2026-12-21 | **Escolha mantida, usado só com o que o cliente disse e sem chamada repetida** (spec 071, EQ-544): consultar uma condição que a loja não tem (ex.: seminovo) não apaga mais o aparelho já escolhido; `registrar_usado` só grava tela, traseira, carcaça, bateria, câmera e peça trocada com prova (a fala cita a parte ou responde à pergunta da IA sobre ela; "perfeito/sem nada" vale como sem danos para tela, traseira e carcaça, nunca para a bateria) e devolve `nao_registrado` com o que ficou de fora; a nota "o cliente não respondeu à pergunta" não sai para troca, data e pagamento já na ficha; a mesma ferramenta com a mesma entrada e o estado igual não roda de novo no turno (`status: repetida`, `repetida: true` no rastro); o "pode ser em 3x" esquecido virou caso desejável do eval de passo. | Conversa de teste do dono no simulador (2026-12-21): a pergunta do seminovo apagou o preto escolhido e a IA perguntou a cor de novo; a IA inventou "tela sem danos"; nota da troca contraditória; `registrar_usado` 4 vezes iguais. Decisões do dono: a escolha fica como estava; "perfeito" vale para tela, traseira e carcaça; o pagamento esquecido só entra no eval. |
| 2026-12-21 | **Cliente que quer ver o aparelho e fechar na loja** (spec 073, EQ-559): o domínio reconhece o pedido de visita (`quer_ver_na_loja`, sem negação nem "dá uma olhada se tem"); o objetivo vira `HORARIO_VISITA` ("Que dia e horário fica bom para você vir à loja?") e a IA para de qualificar a venda; a ferramenta `marcar_visita` valida pelo horário da loja, pergunta a hora uma vez (dia ou período sem hora), grava `estado.visita` com o último aparelho mostrado (`estado.ultimo_mostrado`, sem valer como escolha), põe o dia da visita como data da compra, avisa o vendedor sem transferir e leva o lead a `com_o_vendedor`; remarcar e desmarcar pela mesma ferramenta; lembrete de texto fixo 2h antes (cron `lembrete_visita`, sem LLM; não agenda se já passou ou faltam menos de 30 min); visita passada vira `encerrada`; pedido de visita sem resposta por dois turnos se desfaz; equivalente da mesma marca primeiro. | Conversa de teste do dono (2026-12-21): "queria dar uma olhada nele pessoalmente, consigo ir aí amanhã" gerou de novo "Serve pra você?" e a visita combinada não foi registrada nem avisada; e o iPhone 18 Pro Max sem estoque ofereceu o Galaxy S25 antes do iPhone 17 Pro. Decisões do dono: guiar para a loja sem qualificar; o dia da visita vale como data da compra; aparelho de interesse = o último oferecido; perguntar a hora uma vez; aviso ao vendedor, lead em "com o vendedor" e lembrete 2h antes; mesma marca primeiro. |
| 2026-12-21 | **Fluxo de desenvolvimento com prova, travas e retro** (spec 074, EQ-565): todo PR que muda código traz a seção `## Prova` (critério → teste → prova), conferida pelo check `Prova` (`prova.yml`, única exceção ao "CI só em push"); mudança na conversa pede teste com o marcador `conversa` (2+ turnos do `ProcessarConversa`) e mudança de tela pede print na branch `evidencias`, ou `não se aplica: <motivo>`; o hook `.claude/hooks/travas.py` bloqueia o CD, pede o clique do dono no eval pago e no merge, e bloqueia o merge sem veredito válido ou CI verde; a retro conta os tipos de bloqueante em `docs/retro.md` e, na 2ª vez do mesmo tipo, vira tarefa `pos-revisao`. | 14 dos PRs #486 a #510 foram reprovados ao menos uma vez, quase sempre porque o teste cobria a peça isolada e o erro só aparecia no turno completo; as regras do CD, do eval pago e do merge eram só texto. Ideias de um post sobre fluxo com agentes. Decisões do dono: clique no merge e no eval pago; CD sempre bloqueado; prova em todo PR com código; retro cria tarefa e não segura o merge; sem merge automático. |
| 2026-12-22 | **A oferta vem antes da ficha** (spec 077, EQ-608, pedido do dono): com a ficha completa a IA diz o valor e pergunta "Vamos prosseguir com essa oferta?"; a ficha de confirmação só sai depois do aceite numa mensagem seguinte, ou direto para quem diz que fecha um valor já dito ("fecho no pix"). O valor sai na forma de pagamento que o cliente perguntou (à vista = Pix), que vira a da ficha. A IA nunca diz nem recebe o tamanho do desconto, só o valor final; a conta não mudou e o vendedor, o painel e o rastro continuam com ele. A frase de pré-avaliação fica só na ficha, não na oferta |
| 2026-12-22 | **Quando a loja só tem uma capacidade** (spec 078, EQ-607, decisões do dono): quem recusa ("não, queria o de 512") ouve a oferta do aparelho mais próximo com essa capacidade, da mesma marca primeiro e aceitando o nível vizinho (17 → 17 Pro), sem preço; sem nenhum, a IA pergunta se ele aceita outra capacidade. Quando outra capacidade existe, mas passa do orçamento ou só há na cor recusada, a IA cita as duas, com o motivo e sem o preço da que ficou de fora |
| 2026-12-23 | **Só respostas claras a "você aceita outra capacidade?"** (spec 078, EQ-619, decisão do dono na 4ª rodada da revisão): o código só grava ou encerra quando a mensagem inteira está numa de duas listas fechadas (aceites e recusas) ou é um "sim" curto da spec 076; fora disso, a IA pergunta de novo. Aceitos como limite (7ª rodada): "sem problema, obrigado" e o "sim" a "outra capacidade para o Pro?" gravam a única |
| 2026-12-23 | **Sem o aviso de pré-avaliação** (spec 079, EQ-625, pedido do dono): a ficha e o fechamento não trazem mais "esta é uma pré-avaliação, o valor final é confirmado na loja com o aparelho em mãos", e a proposta não manda a IA dizer. Sem filtro na saída (decisão do dono): se a IA escrever o aviso sozinha, ele sai; o eval de passo mede. A observação do orçamento no ERP continua, porque é para a loja. |
| 2026-12-23 | **Pedido que não é celular vai para um atendente** (spec 080, EQ-627, pedido do dono): iPad, relógio, acessório, conserto e "só quero vender meu usado". Sem compra de celular em andamento, a conversa é transferida; com compra em andamento, ou se a IA já reassumiu, o atendente só é avisado e a IA segue. Brinde, troca e celular de outra marca ficam como estavam | Muda a decisão de 2026-12-04 (acessório não transferia): ninguém da loja ficava sabendo do pedido. No meio da venda só avisa, para o cliente não esfriar na fila |
| 2026-12-25 | **Data das conversas e "Ver conversa" no erro apontado** (spec 081, EQ-631, decisões do dono): o filtro de período usa o dia em que a conversa começou (não a última mensagem), no horário de Brasília, e abre em Todas; o botão existe para a loja e para o admin, que entra na loja e só lê; erro do Simulador abre só para leitura | A fila do admin segue anonimizada, mas a conversa aberta mostra nome e telefone, que o admin já via ao entrar na loja |

## 11. Questões em aberto (perguntar ao recrutador)
1. "Data da compra" = quando pretende comprar (premissa atual) ou quando comprou o usado?
2. Teste ao vivo será pelo WhatsApp ou pode ser chat web?
3. ~~Existe formato de planilha de estoque ou definimos o nosso?~~ Respondida: o estoque vem do ERP Mercado Phone (a planilha das duas lojas é uma foto dele).
4. ~~Qual ERP?~~ Respondida: Mercado Phone, pelo MCP da plataforma (M8).
5. No Mercado Phone, `valorVenda` é o preço à vista/Pix ou o de etiqueta? O que é `valorVenda3`?
6. Podemos escrever na loja do hackathon (criar cliente e orçamento no handoff) durante a avaliação?
7. As lojas A e B (mesma unidade, separadas pelo campo de observação) devem virar duas lojas no nosso painel?

---
- O que "DISPONÍVEL." quer dizer no cadastro da Laviola? — suposição: à venda; quem decide é a loja (`cadastro_erp.py --disponivel`).

## 12. Status
_Atualizado ao final de cada milestone._

- **2026-11-19** — Plano, CLAUDE.md, milestones e issues criados. Próximo: M0.
- **2026-11-20 — M0 Fundações concluído** (#1–#5).
  - Backend FastAPI com camadas verificadas pelo import-linter, `/health`, settings.
  - Banco SQLAlchemy async + Alembic com schema multi-loja: lojas, vendedores, leads, conversas, mensagens, fichas, eventos.
  - Frontend Next.js com tokens claro/escuro, layout com sidebar e teste anti-cor-hardcoded.
  - docker-compose com Postgres dev/teste, Redis e Evolution, mais smoke test.
  - CI com jobs de backend, frontend e infra.
  - Testes: backend 7 (3 de integração), frontend 29.
  - Pontos de atenção:
    - Defaults de settings alinhados ao `.env.example`.
    - `npm audit` com avisos não tratados.
    - 1 warning do Starlette TestClient no pytest.
    - Evolution leva ~60 s no primeiro boot.
    - Webhook global da Evolution desligado até o M5.
  - Próximo: M1 Motor de preço.
- **2026-11-20 — M1 Motor de preço concluído** (#6–#11, #46).
  - Domínio puro em `backend/app/domain/`: `valores` (Dinheiro, Capacidade, ModeloAparelho com 35 iPhones, Bandeira), `troca`, `pagamento`, `desconto`, `ficha` (pendências + `pode_passar_preco`, serialização JSONB) e `kanban`.
  - Exemplos oficiais cobertos por teste: troca do iPhone 16 128GB = R$ 2.310; 12x de R$ 4.830 a 10,54% = R$ 444,92.
  - CI exige os testes de integração (`EXIGIR_INTEGRACAO=1`); teste automatizado do contrato de camadas.
  - Testes: backend 362, com propriedades hypothesis em dinheiro, desconto, ficha e kanban.
  - Pontos de atenção: premissas do Pix e da oportunidade única (ver decisões); conversão ficha → entradas de cálculo pendente para o M3.
  - Próximo: M2 Loja e estoque.
- **2026-11-20 — M2 Loja e estoque concluído** (#12–#18).
  - Configuração da loja: migration 0002 (perfil, regras de preço, taxas, tabela de troca, estoque local, mapeamento de SKU), casos de uso com validação por campo, checklist de onboarding e API REST `/lojas/{id}/config/*`.
  - Estoque: `EstoquePort` + suíte de contrato reutilizável, `PlanilhaAdapter` sobre o banco, `ErpSimuladoAdapter` com parser de nomes "sujos" (39 celulares do ERP, acessórios ignorados) e decorator `EstoqueResiliente`.
  - ERP simulado em `services/erp-mock` (porta 8090), no compose, no smoke e no CI.
  - Importador xlsx (`POST /lojas/{id}/importar/{tipo}`) e modelos vazios em `docs/modelos/`.
  - Seed da loja demo: 3 vendedores (50/30/20), 95 taxas, 89 linhas de troca, 28 itens de estoque; checklist 100%.
  - Testes: backend 621, erp-mock 35.
  - Pontos de atenção:
    - O cache do `EstoqueResiliente` não tem limite de tamanho.
    - `skus_nao_mapeados` do adaptador do ERP fica em memória.
    - Ainda não há CRUD de vendedores (só validação de pesos).
    - `oportunidade_conta_no_teto` não tem pergunta na planilha (fixo em `False`).
  - Próximo: M3 Agente conversacional.
- **2026-11-20 — M3 Agente conversacional concluído** (#19–#25, #49).
  - `LLMPort` + `AnthropicAdapter` (fallback de modelo, recusa, cache, preserved thinking) + `FakeLLM`.
  - Chat web: `POST /webchat/{loja}/sessoes[/{sessao}/mensagens]` + SSE `/stream` via Redis pub/sub.
  - Fila arq com debounce (~4 s) e trava por conversa; worker `uv run arq app.infra.worker.WorkerSettings`.
  - 8 ferramentas com a trava de preço; `EstadoAtendimento` versionado em `fichas`.
  - Prompt: prefixo estável (~1,1k tokens, cacheável) + bloco da loja + mensagem de estado por turno com a próxima pergunta.
  - `ProcessarConversa`: loop LLM + ferramentas, kanban recalculado, saída pelo canal, eventos de uso; composição real em `app/infra/composicao.py`.
  - Script `scripts/conversar.py` (`--fake` grátis; sem flag usa a LLM real e exige `ANTHROPIC_API_KEY`).
  - Eval em `backend/evals/` (15 cenários + controle negativo, 11 checagens).
  - #49: credencial do ERP sem retry, uvicorn, openpyxl em adapters, import-linter proibindo libs externas em domain/application, `Condicao` unificado.
  - Testes: backend 884, frontend 29, erp-mock 35.
  - Pontos de atenção:
    - O eval com LLM real ainda NÃO foi rodado (precisa de chave com crédito e do OK de custo); o custo por conversa no README ainda é estimativa.
    - `mypy tests` acusa ~17 erros (o CI checa só `app` e `evals`).
    - `hoje` usa UTC-3 fixo (sem `tzdata` no Windows).
    - Depois de `chamar_vendedor` a IA continua dona da conversa até o M5 (handoff real).
    - Mídia (áudio/imagem) vira texto provisório até o M6.
  - Próximo: M4 Painel web.
- **2026-11-20 — M4 Painel web concluído** (#26–#31).
  - Design system: Input, Select, Textarea, Card, Badge (etapa/dono), Avatar, Dialog, Sheet, Tabs, Table, DataGrid editável com erro por célula, Toast, Skeleton, EmptyState, Campo, MessageBubble; vitrine em `/design`.
  - API do painel (leads por etapa, detalhe, mover etapa com 409, assumir/devolver, mensagem do vendedor) + SSE `/lojas/{id}/eventos`, inclusive quando a mudança vem do worker; cliente TS gerado e `assinarEventosLoja`.
  - Kanban (`/kanban`): 5 colunas, SSE, arrastar com dnd-kit (proibido volta com aviso; 409 reverte), filtro por vendedor.
  - Inbox (`/conversas`): lista, conversa, ficha + pendências, resumo do handoff montado no front, Assumir/Devolver, resposta do vendedor.
  - Onboarding (`/onboarding`): 8 passos com checklist da API, grades editáveis, importar planilha (validar → aplicar); API de vendedores.
  - Simulador (`/simulador`) e chat público `/chat/{loja}` com imagem e áudio gravado no navegador; upload de mídia no backend.
  - Teste ponta a ponta manual no navegador (API + worker + painel, sem chave de LLM): mensagem no simulador → lead aparece no kanban e muda de coluna sozinho → assumir, responder e devolver na inbox.
  - Correções do teste ponta a ponta: card e inbox não mostram o id da sessão do webchat; inbox com breakpoints que consideram a barra lateral; motivo `falha_llm` legível.
  - Testes: backend 1000, frontend 234, erp-mock 35.
  - Pontos de atenção:
    - A barra lateral do painel (`AppShell`) não recolhe no celular (o chat do cliente não é afetado).
    - Silenciar a IA de verdade, "devolver lendo o que o vendedor falou" e o resumo gerado pela IA são do M5 (#32); WhatsApp ainda registra a mensagem do vendedor com `enviada:false`.
    - `MensagemNova` não leva o id da mensagem (a inbox deduplica a do vendedor por autor+texto+tempo); não há evento de "lead novo" (o painel recarrega ao ver um lead desconhecido).
    - Mensagens do próprio cliente só aparecem localmente no simulador (o SSE da sessão publica só IA/vendedor).
    - Mídia em disco local não serve para várias instâncias; `npm audit` com avisos.
    - Sem tela para reativar vendedor desativado (a API permite).
  - Próximo: M5 Handoff, WhatsApp e distribuição.
- **2026-11-20 — M5 Handoff, WhatsApp e distribuição concluído** (#32–#35).
  - Handoff (`application/handoff.py`): Assumir/Devolver/ChamarVendedor, "aguardando vendedor", resumo estruturado + observações do LLM, devolução com contexto do vendedor; inbox mostra o resumo do backend.
  - WhatsApp (Evolution): webhook com token (texto, áudio, imagem, documento; grupos/status ignorados; LID resolvido), download de mídia, envio de texto/áudio/imagem, `fromMe` pausa a IA, eco ignorado, resposta do vendedor pelo painel sai no WhatsApp; rotas `GET /lojas/{id}/whatsapp/status` e `POST .../conectar` (QR).
  - Distribuição por porcentagem (`domain/distribuicao.py`, `application/distribuir_lead.py`) com trava por loja.
  - Notificação: no handoff, distribui, atribui e manda resumo + link do painel ao vendedor; passo "Conectar WhatsApp" do onboarding com QR e status ao vivo.
  - Validado ponta a ponta sem chave de LLM: mensagem no chat web → `falha_llm` → resumo → lead atribuído pela distribuição (`vendedor:<id>`) → envio ao WhatsApp falha sem derrubar nada (instância não conectada). Contra a Evolution real: criar instância, status e QR.
  - Testes: backend 1199, frontend 251, erp-mock 35, eval fake 6/6.
  - Pontos de atenção:
    - Ainda NÃO validado com um celular pareado: formato real dos webhooks, download de mídia, entrega das mensagens ao cliente e ao vendedor. Precisa de um ensaio com chip secundário.
    - A conversa com a LLM real ainda não foi testada (sem chave com crédito; precisa de OK de custo).
    - Depois do handoff só o vendedor atribuído assume (outro recebe 409); devolver + novo handoff redistribui.
    - `fromMe` usa a pausa provisória (`PausarIAProvisorio`), já coerente com o "aguardando vendedor" da #32.
    - `httpx.AsyncClient` da Evolution não é fechado no shutdown; "digitando" existe no adaptador mas o agente ainda não chama; horário por vendedor não existe (todos disponíveis).
  - Próximo: M6 Diferenciais.
- **2026-11-21 — M6 Diferenciais concluído** (#36–#40).
  - Visão (#36): imagem do cliente vai ao LLM como `BlocoImagem`; ferramenta `registrar_leitura_imagem` (print de bateria, foto do aparelho, danos, modelo provável, confiança); `decidir_leitura` grava com confiança ≥ 0,8 ou devolve a pergunta de confirmação.
  - Áudio de entrada (#37): `STTPort` + OpenAI `gpt-4o-mini-transcribe`; transcrição na coluna `mensagens.transcricao` (migration 0004) e no balão do painel; falha → o código pede para o cliente digitar, sem chamar o LLM.
  - Resposta em áudio (#38): `TTSPort` + OpenAI `gpt-4o-mini-tts` (opus, nota de voz); regra pura (cliente mandou áudio + opção da loja + TTS disponível); texto sempre sai antes; opção `responder_em_audio` no perfil (migration 0005, checkbox no onboarding).
  - Follow-up (#39): `domain/followup.py` decide; `EnviarFollowups` no cron do arq a cada 5 min com a trava da conversa; tabela `config_followup` (migration 0006); `GET/PUT /lojas/{id}/config/followup` e seção em `/configuracoes`. Padrão desligado.
  - Instagram (#40): normalizador do webhook da Graph API, verificação de assinatura/desafio e `InstagramAdapter` (envio) testados com fixtures; `docs/instagram.md`. Rota e settings ainda não registradas (de propósito).
  - Testes: backend 1393, frontend 279, eval fake 6/6.
  - Pontos de atenção:
    - Sem `OPENAI_API_KEY` no `.env`: STT pede texto e TTS fica desligado. Preços de STT/TTS em `docs/audio.md` são referência a conferir.
    - A imagem fica em base64 na transcrição e é reenviada a cada turno (custo de tokens); redimensionar ou resumir depois de lida é melhoria futura.
    - A transcrição do áudio aparece no painel ao recarregar a conversa (sem evento SSE próprio).
    - Follow-up usa horário comercial próprio (não lê o texto livre de `perfil.horarios`) e vale também no webchat.
    - Áudio e imagem pelo WhatsApp real ainda não ensaiados com celular pareado.
  - Próximo: M7 Entrega.
- **2026-11-21 — M7 Entrega concluído** (#41–#44).
  - Eval real (pago, ~US$ 0,9 no total, com OK do usuário para testes pequenos): Haiku 5.5 14/15 a ~US$ 0,004/conversa; Sonnet 5.5 em 3 cenários a ~US$ 0,079. Achados corrigidos: cache incremental da conversa (−55% no Sonnet), checagens do eval com falso negativo, e o prompt proíbe contas com os valores ("cerca de R$ 64").
  - Carga (#41): k6 contra o webhook da Evolution numa pilha isolada com LLM simulado; 10× (400 msg/min) sem perda/duplicação; 1 worker enfileira (espera até ~80 s), 2 workers aguentam; `docs/black-friday.md`.
  - Custos (#42): `backend/scripts/custos.py` (relatórios do eval ou eventos `llm_uso` do banco) e `docs/custos.md` com 1 mil/10 mil leads.
  - README (#43) seguido do zero numa worktree limpa; roteiro de demo e checklist com planos B/C (#44) em `docs/roteiro-demo.md`.
  - Testes: backend 1454, frontend 279, erp-mock 35, eval fake 6/6.
  - Pontos de atenção:
    - `.env.example` segue com `LLM_MODEL=claude-sonnet-5-5`; o eval recomenda Haiku 5.5 (decisão do dono antes da apresentação).
    - Sonnet só teve 3 cenários no eval real; o eval completo dele custa ~US$ 1,2.
    - Premissas de áudio e infra em `docs/custos.md` são estimativas; preços de STT/TTS a conferir.
    - WhatsApp com celular pareado (áudio, imagem, nota de voz) ainda sem ensaio completo; link do vídeo no README a preencher.
    - Sentry não integrado; `WORKER_MAX_JOBS` não configurável (escalar = mais processos).
  - Próximo: ensaio da apresentação (docs/roteiro-demo.md) e gravação do vídeo.
- **2026-11-22 — M8 Integração Mercado Phone concluído** (#57–#64).
  - ERP definido: Mercado Phone, pelo MCP da plataforma. Cliente com allowlist (sem `delete_*`), chave só no `.env` e mascarada em logs (#57); regras de oferta no domínio e mapeamento do item (#58); conexão da loja no painel, schema do M8 na migration 0007 (#59); sincronização do estoque para o `estoque_local` com cron no worker, botões "Testar conexão"/"Sincronizar agora" e relatório de descartes (#60); vendedores importados do ERP (#61); handoff cria cliente e orçamento no ERP, desligado por padrão (#62); confirmação ao vivo do SKU antes da proposta, por fora do cache de 60 s (#63); `docs/mercadophone.md`, smoke só leitura e cena da demo (#64).
  - Validado no ERP real (só leitura): 2.664 itens lidos em ~16–21 s; Loja A 1.087 celulares ofertáveis, Loja B 249; conferência ao vivo ~0,5 s por SKU; vendedores lidos. O smoke real achou dois erros que os fakes não pegavam, corrigidos no `fix(integracao)` da onda 2: argumento da unidade é `system_unit_id` (não `store_id`) e `list_my_stores` responde em `stores`.
  - Testes: backend 1878, frontend 314, eval fake 6/6.
  - Pontos de atenção:
    - A escrita no ERP (#62) não foi validada no real. Premissas: id criado em `id`/`data.id`/`item.id`, desconto do item em reais, pagamento a crédito = total pago (com taxa), entrada como Pix. Validar numa loja de teste com OK do dono antes de ligar `exportar_handoff`.
    - Questões 5–7 (§11) seguem abertas: significado de `valorVenda`/`valorVenda3`, permissão para escrever na loja do hackathon, lojas A e B como duas lojas do painel.
    - O cache de 60 s da resiliência pode oferecer na busca um SKU recém-vendido; `obter` confere ao vivo e prevalece.
    - Importação de vendedores e exportação do handoff sem trava contra cliques/handoffs simultâneos (o botão fica desabilitado; o handoff é serializado pela conversa).
  - Próximo: validar a escrita no ERP real (com OK) e incluir a cena do Mercado Phone no ensaio.
- **2026-11-22 — Pós-M8**: paginação e filtro na grade de estoque (#66, PR #67); agente multimarca (#68, PR #69).
- **2026-11-22 — M9 Fechamento pela IA concluído** (#70–#74), a partir do feedback de um teste real.
  - #70 debounce 10 s + descarte de resposta com mensagem nova; #71 estoque por capacidade e depois cor; #72 formas de pagamento e chave Pix no onboarding (passo novo); #73 resumo do handoff completo sem o LLM; #74 `fechar_acordo` → endereço/horário/Pix → agradecimento → handoff `acordo_fechado` com o acordo no resumo, no aviso e no painel.
  - Achado do teste real: o handoff e o resumo ruim vieram do crédito da Anthropic esgotado (`falha_llm`), não de decisão da IA; o aviso ao vendedor falhou porque o telefone do vendedor da seed não existe no WhatsApp.
  - Testes: backend 2069, frontend 341, eval fake 7/7 (cenário novo `fecha_acordo_pix` e controle `controle_handoff_sem_acordo`).
  - Pontos de atenção: nada testado com a LLM real depois do M9 (sem crédito); `followup.py` ainda não usa a config de formas; corrida pequena entre a checagem de mensagem nova e o envio.
  - Próximo: recarregar crédito e rodar um eval real curto do fluxo de fechamento; cadastrar a chave Pix e um vendedor com WhatsApp real na loja demo.
- **2026-11-23 — M10 Painel de desempenho da IA concluído** (#76–#79).
  - #76 telemetria de latência e erros por rodada; #77 `GET /lojas/{id}/metricas` (KPIs com variação, funil, handoffs por motivo, tokens e custo por modelo, erros, ferramentas, modelos procurados, mapa hora × dia, séries diárias); #78 tela `/desempenho` (Visão geral, Volume, Resultado, Custo e uso, Qualidade, Demanda; 11 gráficos com tabela alternativa); #79 `scripts/popular_metricas_demo.py` e `docs/desempenho.md`.
  - Loja demo do banco de dev populada com 60 dias de demonstração (remover com `--remover`).
  - Achado: a máquina de desenvolvimento mostrou bit flip (um arquivo do `react-dom` em `node_modules` com um byte trocado, segfault do Node, reinício inesperado); suspeita de RAM. Testes intermitentes do script de demonstração podem ter a mesma origem; a correção (ids `uuid4` + trava) cobre a parte explicável.
  - Testes: backend 2166, frontend 394, eval fake 7/7.
  - Pontos de atenção: shell do painel não colapsa a sidebar em telas estreitas (rolagem horizontal em 375 px); itens inativos da sidebar quase invisíveis no tema escuro (`--sidebar-foreground` não redeclarado no `.dark`); latência só existe para conversas depois do M10.
  - Próximo: testar a memória da máquina; corrigir o shell responsivo e o tema escuro da sidebar.
- **2026-11-23 — M11 Login e isolamento por loja concluído** (#83–#88), pré-requisito para subir numa VPS.
  - #83 usuários (migration 0009), argon2id, sessão em cookie `httpOnly` com token opaco no Redis, `/auth/login|logout|eu|senha`; #84 toda rota `/lojas/{id}` exige a sessão da própria loja (401/403), `POST /lojas` removido, CORS com credenciais, teste de varredura das rotas; #85 limite de tentativas (429 + `Retry-After`); #86 `scripts/criar_loja.py`, `scripts/redefinir_senha.py` e login da loja demo no seed (`SEED_SENHA_DEMO`); #87 painel com `/login`, `/conta/senha`, guarda de sessão, loja vinda de `/auth/eu` (saiu `NEXT_PUBLIC_LOJA_ID`), Sair; #88 docs, `docs/deploy-vps.md` e teste de isolamento entre duas lojas.
  - Correções do orquestrador: argon2 fora do event loop e hash falso único (no commit da #83); barra lateral sticky para o Sair ficar visível em páginas longas (fix da #87). Antes do M11, no `main`: SSE com `Cache-Control: no-transform` (proxy com gzip segurava o stream).
  - Verificado no navegador (dev): redirecionamento para `/login?volta=`, erro genérico, login, kanban em tempo real com cookie (SSE), Sair (sessão morre no servidor), `/chat/{loja}` público. Banco de dev migrado para 0009 e login demo criado.
  - Testes: backend 2429, frontend 434, eval fake 7/7.
  - Fora do escopo: recuperação de senha por e-mail, vários usuários por loja (o schema aceita), cadastro público. O seletor "Atendendo como" do inbox continua.
  - Pontos de atenção: `sessao_atual` não consulta o banco (desativar usuário só derruba o acesso quando a sessão expira, salvo `redefinir_senha.py`); aviso de dev do Next 16 ("instant navigation") em `/kanban`, sem efeito no build; guia de VPS não foi executado numa VPS real.
  - Próximo: subir na VPS seguindo `docs/deploy-vps.md`.
- **2026-11-23 — Primeiro deploy na VPS** (Hostinger, Ubuntu 26.04, 1 vCPU, 4 GB) em `https://189-24-10-237.sslip.io` (domínio temporário).
  - Postgres, Redis e Evolution em Docker presos em `127.0.0.1` (`infra/prod/docker-compose.prod.yml`); API, worker e painel como serviços systemd do usuário `atendimento`; Caddy com HTTPS (Let's Encrypt) e `/api`; ufw só 22/80/443; swap 2 GB; acesso por chave SSH. Segredos gerados no servidor; chaves de LLM colocadas pelo dono.
  - Verificado pelo domínio: HTTPS e redirect, `/api/health`, 401 sem sessão, chat público, SSE passando pelo Caddy (heartbeat a cada 15 s), portas internas fechadas por fora.
  - Achados: o Git Bash converte `NEXT_PUBLIC_API_URL=/api` em `C:/Program Files/Git/api` no build (usar PowerShell); `uv`/`npm` saem com 143 no stop (systemd com `SuccessExitStatus=143`).
  - Pendências: backup do Postgres; domínio próprio; parear o WhatsApp; o dono conferir o cookie `Secure` no primeiro login.
- **2026-12-01 — M15 Identidade visual EquAItor concluído** (#133–#139, spec 002).
  - Tokens da marca (`brand`, `ia`, `ia-muted`, barra recolhida) validados nos dois temas; fontes Sora/Inter/Geist Mono; título "%s · EquAItor" por rota.
  - `components/ui/marca.tsx` (símbolo, logotipo, selo) e favicon `src/app/icon.svg`; arquivos padrão do Next removidos.
  - Shell: logo + loja, barra recolhível (lembrada), menu do celular por `Sheet`, botão de tema que segue o sistema.
  - Login com marca; chat público com o nome da loja (`GET /webchat/{loja_id}`) e o selo; assinatura da IA no `DonoBadge`, nos balões e no resumo do handoff.
  - `DESIGN.md` reescrito como guia da marca (8 partes) e seção "Marca" na vitrine `/design`.
  - Testes: frontend 536 (57 arquivos); backend 2541 + 1 falha local de ambiente (`test_servidor`, import lento em /mnt/d), verde no CI.
  - Pontos de atenção: a barra recolhida aparece aberta por um instante antes de recolher; o skeleton da sessão usa a largura da barra também no celular; dica da barra recolhida é `title` (não há Tooltip no design system); títulos das features (ex.: "Entrar") seguem em Inter; conferência visual em 390 px ainda manual.
  - Ambiente: `npm ci` em várias worktrees de `/mnt/d` ao mesmo tempo derruba o vitest (timeout de worker); mover um `node_modules` pronto entre worktrees (symlink não funciona com vitest/Turbopack).
  - Próximo: polimento de UX tela a tela (fora do escopo da spec 002).
- **2026-12-02 — M16 Onboarding guiado e liberação do agente concluído** (#144–#152, spec 003).
  - Domínio e casos de uso do onboarding e da liberação (`domain/onboarding.py`, `application/onboarding/`), migration 0011 (`lojas.situacao_agente`, `onboarding_enviado_em`, tabela `onboarding_lojas`), API `/lojas/{id}/onboarding*` e `/lojas/{id}/simulador/sessoes`, `situacao_agente` no login.
  - Trava da IA no turno, vigia, comandos e follow-up; Simulador com sessão autenticada; comando `liberar_loja` (listar, ver, liberar, suspender).
  - Painel: onboarding em 10 abas com barra de progresso, aba "Sobre o seu negócio", "vou ver isso na reunião", Revisão e envio; abertura automática no primeiro acesso; aviso da situação no topo; passos em cartões com opções prontas; componentes `Progresso`, `GrupoOpcoes` e `CartaoPergunta` no design system.
  - Correção na integração: rodapé "Salvar e continuar" unificado e situação recarregada após o envio (dois testes quebraram ao juntar #150 e #152: título repetido).
  - Testes: frontend ~170 novos/ajustados no onboarding; backend ~150 novos (unit + integração). CI verde em todas as ondas. Localmente, `test_servidor` e `test_script_conversar` falham por ambiente (máquina carregada e `.env` com chave), verdes no CI.
  - Pontos de atenção: conferência visual em 390 px e no tema escuro ainda manual; liberar não avisa o dono; mensagens anteriores à liberação não são respondidas; o `node_modules` do checkout é do Windows (rodar vitest pelo PowerShell); docs do M13 (fotos, rastro, colunas da 0010) atrasadas, pedir rodada de doc-sync dedicada.
  - Próximo: conferência manual do onboarding no navegador e liberar a Power/demo conforme o caso.
- **2026-12-03 — Fluxo mais rápido** (sem milestone; branch `chore/fluxo-agil`).
  - Repositório de desenvolvimento movido para o WSL (`~/projetos/ps-power`); D: só para deploy. Bateria rápida: 11 min 31 s → 15 s (ext4 + `pytest-xdist`); `npm ci`: 25+ min → 49 s.
  - `infra/dev.sh` usa `host-gateway` por padrão (a API roda no WSL); `API_HOST_IP` só para API fora do host do Docker.
  - Fluxo: merge automático após APROVADO + CI, sem empilhar milestones, revisão enxuta com issues `pos-revisao`, doc-sync uma vez por PR, pegadinhas com marcadores.
  - Worktrees antigas removidas. Cuidado: `git worktree prune` rodado no WSL dentro do clone D: apaga o registro das worktrees do Windows (aconteceu e foi refeito à mão).
  - Próximo: rebase do M17 sobre a `main` e ondas 2 e 3.
- **2026-12-03 — M17 Simulador com barra de depuração concluído** (#159–#163, spec 004).
  - Chat web movido para `/lojas/{id}/simulador/...` com `loja_autorizada` e SSE `withCredentials`; rotas `/webchat/...`, a página `/chat/[loja]` e o "Link para o avaliador" removidos.
  - `resumir_rastro` (custo em `Decimal`, `custo_parcial` quando falta preço do modelo), porta `PainelDepuracao` e caso `ConsultarDepuracao`; rota `GET /lojas/{id}/simulador/sessoes/{sessao}/depuracao` (detalhe do lead, estado, rodadas recentes primeiro, resumo).
  - Painel: Simulador em duas colunas (chat maior + barra com Rastro, Ficha e Estado JSON com Copiar); abaixo de `lg` a barra abre numa gaveta; atualiza sozinha a cada resposta; `CartaoTurno` exportado do rastro de Conversas.
  - Primeira milestone no fluxo novo (WSL, merge automático): bateria rápida ~22 s; frontend 725 testes; CI verde nas três ondas.
  - Pontos de atenção: conferência visual em 390 px e no tema escuro ainda manual; sessão expirada (404 na depuração) mostra erro com "Tentar de novo"; leads e mensagens antigas do canal `webchat` continuam no banco.
  - Próximo: issues `pos-revisao` (#168, #169) e conferência do Simulador no navegador.

- **2026-12-03 — M18 Perfil de atendimento da loja concluído** (#178–#188, spec 005).
  - Domínio: `perfil_atendimento` (respostas, voz, filtros de frase, combinação, divergências, versões e transições, `perfil_vigente`) e `exportacao_whatsapp` (Android/iOS, anonimização de telefones, valores, e-mails e nomes de clientes).
  - Casos de uso do dono, da leitura e da equipe; migration 0012 (`perfis_atendimento`, `lojas.perfil_atendimento_ativo`); extrator de voz sobre o `LLMPort` com ferramenta strict; API `/lojas/{id}/perfil-atendimento` com upload multipart; job `ler_perfil_atendimento` enfileirado só depois do commit.
  - Agente: bloco "Voz da loja" no fim do bloco da loja (prefixo intacto; sem perfil, prompt idêntico) e remoção de emoji pelo código com perfil "nenhum".
  - Eval: roteiro fake com o padrão + 3 perfis no CI; `testar_perfil` (repete e compara com o padrão, teto, controle negativo de voz). Comando da equipe `scripts/perfil_atendimento.py` (`--listar/--ver/--testar/--aprovar/--recusar`).
  - Painel: página "Como sua IA atende" em Configurações e aba opcional no onboarding (não conta no progresso nem nas pendências); componentes `lista-textos` e `bloco-leitura` no design system.
  - CI verde nas cinco ondas.
  - Pontos de atenção: nenhum perfil foi testado ainda com a LLM real (nem a extração nem o `--testar`); a estimativa do `--testar` com Sonnet passa do teto de US$ 0,50 (com o modelo de produção atual cabe); se o Redis cair entre o commit e o enqueue, a versão fica "em leitura" até o dono reenviar; componentes novos ainda fora da vitrine e do `DESIGN.md`; métricas por versão de perfil ficaram fora.
  - Próximo: primeiro perfil real (exportar 3 conversas de uma loja, `--testar` com OK do dono) e conferência das telas no navegador.
- **2026-12-04 — M19 Rapport e perfil por formulário concluído** (#194–#200, spec 007).
  - Domínio:
    - `estilo.py`: estilo do turno a partir do tom do cliente e do perfil da loja (tom, emoji, rapport);
    - `palavroes.py`;
    - perfil com cumprimentos, despedidas, frases e rapport, situação `em_teste`, decisão do teste automático (`decidir_teste`, `aplicar_decisao`, `MOTIVO_POR_CASO`) e limite diário;
    - saiu tudo da voz lida (`VozExtraida`, `combinar`, divergências, `em_leitura`, `falha_leitura`).
  - Agente: linha de estilo única por turno (sem perfil, idêntica à de antes); `tom_resposta` no estado, usado pelo elogio, pela apresentação e pela frase do preço; `bloco_voz` novo.
  - Backend:
    - envio em JSON (422/429) e migration 0013 (converte a voz lida e remove `voz`, `conversas` e `divergencias`);
    - job `testar_perfil_atendimento` (um por vez, 30 min) e cron `varrer_testes_perfil` (10 min);
    - `TestadorPerfilRoteiro` embrulha o `testar_perfil` do eval; o worker importa `evals`;
    - saíram `exportacao_whatsapp`, `extrator_voz` e o job de leitura.
  - Eval: perfil sem rapport no CI; os casos `formal` e `giria` conferem o tom da loja quando o rapport está desligado; a rubrica do juiz muda conforme o perfil.
  - Painel: formulário com 9 perguntas, aviso ao desligar o rapport, estados "Testando seu perfil" (atualiza a cada 15 s), "Não aprovado" (com motivo) e "Em análise pela equipe", pré-preenchimento pela versão vigente.
  - Comando da equipe: lista o que caiu em análise (tentativas e falha); recusa um aprovado restaurando o anterior; aprova à força um recusado.
  - CI verde nas três ondas.
  - Pontos de atenção:
    - nenhum perfil foi testado ainda com a LLM real: o primeiro envio em produção gasta até US$ 0,50;
    - o teste ocupa uma vaga do worker das conversas (um por vez); fila separada se o volume crescer;
    - a lista de palavrões e as frases de `MOTIVO_POR_CASO` pedem revisão do dono;
    - o teste de integração do limite diário pode falhar perto da meia-noite de Brasília;
    - `mypy tests` tem erros antigos (o CI só checa `app evals`).
  - Próximo: deploy, primeiro perfil real enviado por uma loja e conferência das telas no navegador.
- **2026-12-04 — M20 Uma pergunta, preço na hora e elogio no lugar concluído** (#206, #207, spec 008). Origem: as falhas dos evals reais de 2026-12-04 com o `gpt-6-luna` (roteiro da Power 8/14, eval geral 21/22).
  - Domínio: `pergunta_da_retirada` (`retirada.py`), `separar_abertura` (`abertura.py`, novo), `aprova_a_escolha` reconhecendo elogio a atributo do aparelho.
  - Agente:
    - `uma_pergunta` por frase (também na mesma linha; cumprimento antes da 1ª pergunta não conta; "?" de URL ignorado);
    - `confirmar_pedido`, o erro de `fechar_acordo` e o `falta_horario` de `agendar_retirada` devolvem a `proxima_pergunta` pronta;
    - gancho `preco_pedido` (1º de saída, evento `preco_acrescentado`);
    - `aprovacao` põe o elogio depois da abertura.
  - Prompt, eval e juiz sem mudança; roteiro e eval fake verdes; CI verde.
  - Pontos de atenção:
    - quando o `preco_pedido` age, as frases da IA que citam iPhone fora da abertura saem (risco aceito: só no caminho em que a IA esqueceu o valor);
    - `domain/abertura.py` duplica os regex do gancho `apresentacao`, e `pergunta_da_retirada` duplica o `_a_quem` do `acordo.py` (dívidas);
    - a melhora ainda não foi medida com a LLM real: uma rodada do roteiro (cerca de US$ 0,05) só com OK do dono.
  - Fora: mensagem final do fechamento (decisão do dono), elogio genérico de `picadas`/`reset_whatsapp`, juiz do `pedido_humano`, erro de ferramenta do `orcamento`.
- **2026-12-04 — M21 Não perder lead concluído** (#218–#224, spec 009). Origem: bateria de testes externa de 2026-12-03 (22 personas no chat web, carga e WhatsApp; o relatório não entra no repositório).
  - Domínio: `retorno_ia.py` (decisão e frase do retorno pelo horário da loja), `transferencia.py` (motivos fechados e pós-venda por regras), `AnotarBrinde`, prazo na `ConfigFollowup`.
  - Retorno automático: cron `retorno_ia_cron` (1 min), `RetornarIA` sob a trava da conversa, `devolver(automatico=True)`, evento `ia_retornou`, gancho de saída `retorno`; prazo em Configurações (migration 0014).
  - Transbordo: `chamar_vendedor` com motivo fechado; brinde anotado; acordo e retorno avisam o vendedor sem transferir (`avisar_sem_transferir`, `conversa_com_ia`).
  - Saída: frases de falha técnica trocadas; erros de ferramenta com `mensagem_ao_cliente`.
  - Prompt "Quando chamar o vendedor" reescrito; roteiro da Power com 18 casos (acessório, palavrão com preço, pós-venda, acordo e pergunta). CI verde.
  - Pontos de atenção:
    - o roteiro real com `gpt-5.4-mini` ficou em ~US$ 0,48, perto do teto de US$ 0,50 (deploy e teste de perfil); mais casos exigem rever o teto ou o modelo;
    - toda fala do vendedor conta como resposta (o banco não guarda falha de envio);
    - brindes pedidos ainda não aparecem no WhatsApp do vendedor nem no painel; o card não mostra o vendedor avisado sem transferência até recarregar;
    - cada retorno da IA chama a LLM para as observações do resumo;
    - nada medido com a LLM real: uma rodada do roteiro real (~US$ 0,5) só com OK do dono.
  - Fora: preço sem trava e anti-repetição (spec B), catálogo e cadastro (spec C), pool do banco e workers (issue de infra).
- **2026-12-05 — M22 Preço sem trava e nenhuma pergunta repetida concluído** (#235–#240, spec 010). Origem: bateria de testes externa de 2026-12-03 (itens 5 e 6 do plano de correção).
  - Domínio: `TabelaTaxas.maior_taxa`, bandeira opcional nas formas, `parcela_ate`; `CondicaoParcial`/`estimar_troca` (igual a `avaliar_troca` com o estado completo, Hypothesis); `repeticao.py` (assunto das perguntas e resposta do cliente); a bandeira saiu das pendências.
  - Agente: `consultar_preco(parcelas)` pela maior taxa; `registrar_usado` com `estimativa_troca` e diferença; `preco_pedido` garante também a estimativa; gancho `repeticao` (nota com o padrão + corte da pergunta repetida); `recomendar_aparelho` sugere 3 iPhones de entrada só com o orçamento ignorado; elogio de cor só se o cliente escolheu; ficha de confirmação com "até".
  - Prompt sem bandeira e com estimativa; roteiro da Power com 21 casos (`giria_troca`, `parcelamento`, `tudo_na_primeira`); teto de US$ 0,70 (CLAUDE.md §1.6). CI verde nas três ondas.
  - Pontos de atenção:
    - o "até" da troca com o estado parcial conta o que o cliente não contou como sem detalhe (pré-análise);
    - o reconhecimento de assunto é por regex: um número solto vale como capacidade e um "não" vale como resposta;
    - cada `registrar_usado` com estimativa traz o aviso de pré-análise de novo se a IA não citar o valor;
    - o teto de US$ 0,70 vive em três lugares (`roteiro.py`, `perfil_atendimento.py`, `deploy.ps1`);
    - nada medido com a LLM real: uma rodada do roteiro real (~US$ 0,56) só com OK do dono ou no deploy.
  - Fora: catálogo e cadastro (spec C), erros de fato e tom, pool do banco e WhatsApp (itens 1 e 2 do relatório).
- **2026-12-05 — M23 Catálogo limpo e cadastro que responde concluído** (#248–#254, spec 011). Origem: bateria de testes externa de 2026-12-03 (itens 7, 8 e 9 do plano de correção).
  - Domínio: cor curta da paleta ("Desert" → "Desert Titanium"), níveis corrigidos (`faixa_do_modelo` com `None` para nível desconhecido), `ano_lancamento`, `equivalentes` por nível; `acima` só por degrau real; `RegraDebito` e `entrada_do_misto`; tipos novos de pergunta (nota fiscal, juros, débito, moeda, misto) e `garantias_da_loja`.
  - Cadastro: migration 0015 (perfil: nota fiscal, garantias por tipo, outras informações; pagamento: moedas; preço: regra do débito), API e painel (passo Perfil, Pagamento e Preço; a regra do débito ficou no passo Preço).
  - Agente: `consultar_estoque` sem cor não informada, "mais N" e `todas_as_cores`; conferência ao vivo unifica a cor; filtro de "indisponível"; `consultar_preco` com `cartao`, `debito`, `misto`; bloco "Outras informações" no prompt. CI verde nas três ondas.
  - Pontos de atenção:
    - nível, ano e perguntas laterais por regex sobre o nome e a fala: modelo ou frase fora do padrão fica sem equivalente ou sem nota;
    - PUT de perfil ou pagamento de cliente antigo zera os campos novos;
    - "outras informações" é texto livre lido pelo LLM;
    - nada medido com a LLM real nesta milestone.
  - Fora: erros de fato e tom, pool do banco e WhatsApp (itens 1 e 2 do relatório), conversão de moeda.
- **2026-12-06 — M24 CI enxuto e deploy automático concluído** (#261–#265, spec 012).
  - `backend/scripts/mudancas.py` decide jobs do CI, se há algo implantável e se o roteiro real roda; `ci.yml` só em `push` com job `mudancas`; `cd.yml` com deploy no merge e botão manual; receptor `infra/prod/receber-deploy.sh` na VPS; `REVISION` em cada release; `deploy.ps1` removido.
  - Pontos de atenção:
    - o primeiro deploy pelo CD é o merge desta milestone e exige o passo único do dono na VPS (`docs/deploy-vps.md`); leva junto M22, M23 e a migration 0015;
    - o CD não foi testado no GitHub antes do merge (o `workflow_run` só existe com o `cd.yml` na `main`);
    - teste instável no painel: `passo-preco.test.tsx` falhou uma vez no CI e passou ao rodar de novo.
- **2026-12-07 — M25 Raio-x da produção concluído** (#273–#277, spec 013).
  - Domínio `app/domain/qualidade/` (11 checagens das 4 métricas, agregação) e `app/domain/anonimizar.py`; migration 0016 (`usuarios.equipe`, `qualidade_dias`, `qualidade_conversas`, `qualidade_violacoes`); `equipe_autorizada` e `GET /equipe/lojas`; cron `analisar_qualidade` (04h de Brasília, dia anterior, limpeza de 90 dias) sobre o `rastro_turno`; API `/equipe/qualidade/*`; tela `/qualidade` só para a equipe; comandos `scripts/equipe.py` e `scripts/qualidade.py`.
  - Depois do deploy: marcar o login da equipe na VPS (`scripts/equipe.py --marcar --email ...`); o primeiro boletim sai na madrugada seguinte (ou `scripts/qualidade.py --analisar --dia AAAA-MM-DD` para um dia dos últimos 30).
  - Pontos de atenção:
    - checagens por padrões de texto: podem ter falso positivo em conversa real; o "não é erro" mede a taxa por checagem;
    - dia sem análise (worker parado) não é refeito sozinho; o rastro só guarda 30 dias;
    - checagens duplicadas em parte com as do `evals/` até a M28;
    - o roteiro real do CD ainda não roda com a OpenAI (issue #278).
- **2026-12-07 — M26 Admin geral da plataforma concluído** (#285–#289, spec 014).
  - Login de admin sem loja: migration 0017 (`usuarios.admin`, `loja_id` anulável, CHECK admin ⇔ sem loja; `equipe` fica no banco sem uso); `scripts/admin.py` no lugar do `scripts/equipe.py`; `/equipe/*` virou `/admin/*`.
  - Acesso às lojas: `domain/acesso.py`, `loja_autorizada` (admin só lê) e `loja_autorizada_admin_altera` (configurações, ERP, follow-up, onboarding, perfil, estoque, vendedores, simulador); a varredura classifica toda escrita de loja.
  - Operação por `/admin/lojas/...` (liberar/suspender, criar loja, redefinir senha, aprovar/recusar perfil) e painel do admin: seletor de loja, faixa "Vendo como admin", menu próprio, modo só leitura em conversas/kanban/WhatsApp, tela `/lojas`.
  - Depois do deploy: criar o admin na VPS (`scripts/admin.py --criar --email ...`); quem era `equipe` perde a Qualidade da IA.
  - Pontos de atenção:
    - o admin lê conversas de todas as lojas sem auditoria (decisão do dono);
    - admin que envia perfil gasta o teste pago da loja (limite de 3 por dia);
    - a loja escolhida vive só no `localStorage`; `ehRotaDeLoja` é lista de prefixos (tela de loja nova precisa entrar);
    - limpeza futura da coluna `usuarios.equipe`;
    - tela Lojas não foi vista num navegador real (390 px e tema escuro);
    - `passo-preco.test.tsx` falhou de novo uma vez no CI (instável).
- **2026-12-07 — M27 Troca sem repetição e mensagens curtas concluído** (#297–#301, spec 015). Origem: conversa real do dono no simulador (estimativa da troca repetida em 5 respostas seguidas; transcrição em `docs/specs/015-troca-sem-repeticao/caso-2026-12-07.md`).
  - Troca: `registrar_usado` só dá o valor (estimado + preço com troca) quando a avaliação fecha, uma vez (`estimativa_troca_dita`); antes, só `maximo_sem_avarias`, que a IA usa se o cliente perguntar (`VALOR_TROCA`). Gancho de repetição corta frase com valor/aviso já dito na resposta anterior (`ultima_resposta_ia`); resposta descartada restaura os dois campos.
  - Envio em até 3 mensagens (`quebrar_mensagem`, "digitando" e pausa de 1,5 s no WhatsApp; resumo do pedido e áudio inteiros); foto pedida antes da escolha; `consultar_preco` com a troca avaliada já descontada; "sem juros até Nx" (migration 0018, API, tela de Preço); aviso da oportunidade única quando a data é registrada.
  - Roteiro da Power com 22 casos (caso `troca_valor_no_fim`; estimativa real ~US$ 0,61, perto do teto de US$ 0,70).
  - Testes instáveis `seletor-loja` e `passo-preco` corrigidos (#296).
  - Pontos de atenção:
    - nada medido com a LLM real ainda (o roteiro real do CD depende da chave da OpenAI, #278);
    - frase repetida detectada por regex (valor no formato R$ e termos de aviso conhecidos);
    - texto pronto novo que não passe pela `mensagem_pronta` nem pela `confirmacao` da rodada pode ser partido;
    - margem curta do roteiro sob o teto.
- **2026-12-08 — M28 Toda resposta puxa o próximo passo concluído** (#307–#308, spec 016). Origem: conversa de teste do dono (dica da bateria antes da pergunta; resposta só com o preço, sem puxar a carcaça).
  - Sai `pergunta_no_fim` de `validar_saida`; prompt: bateria pergunta antes da dica e regra da pergunta final com as 4 exceções.
  - Gancho `turno/pergunta_final.py` (antes da `validacao_saida`) acrescenta a frase pronta de `domain/pergunta_pendente.py` quando a mensagem sai sem pergunta; evento `pergunta_acrescentada`; pula assunto ignorado; pagamento só com as formas aceitas (`ContextoTurno.formas_aceitas`).
  - `consultar_preco` no meio da avaliação do usado termina com a próxima pergunta da avaliação.
  - Pontos de atenção:
    - frases prontas neutras, sem o tom do cliente nem o perfil da loja;
    - convite sem "?" ("Me conta a capacidade.") pode ganhar pergunta repetida (acompanhar `pergunta_acrescentada` no Raio-X);
    - despedida por lista fechada de palavras;
    - ignorar o estado do usado pula as 4 perguntas do estado de uma vez.
---
- **2026-12-11 — M37 Cloudflare: backup, Turnstile e proxy concluído** (#437–#441, spec 027). Origem: o dono registrando o domínio na Cloudflare.
  - O que entrou:
    - backup diário (`infra/prod/backup.sh`, timer às 3h) com dump e mídias criptografados no R2, retenção 7+4+6 e Healthchecks; `restaurar.sh` num banco de conferência (produção só com `--sobre-producao CONFIRMO`);
    - Turnstile no login (porta `VerificadorHumano`, `TURNSTILE_SECRET`, 400 `verificacao_humana`) e widget no painel (`NEXT_PUBLIC_TURNSTILE_SITE_KEY` no build do CD);
    - Caddy pronto para a Cloudflare (imports com glob, `X-Real-IP`), `cloudflare-ips` (faixas no Caddy e no `ufw`, timer semanal) e o deploy instalando os timers;
    - passo a passo do dono em `docs/deploy-vps.md`, seção 8; o filtro do CI liga o job `backend` para todo `infra/prod/`.
  - Nada muda em produção até o dono seguir o passo a passo: sem os arquivos da Cloudflare na VPS, o Caddy se comporta como antes.
  - Ficou de fora: mídias morando no R2, Zero Trust, Pages, Email Routing, filtro por país, backup da Evolution e do Redis.
  - Pontos de atenção:
    - **ordem obrigatória do Turnstile**: chave pública no GitHub e deploy antes do `TURNSTILE_SECRET` na VPS, senão todo login dá 400;
    - se o script da Cloudflare não carregar no navegador, o botão Entrar fica travado sem mensagem;
    - a senha do crypt do rclone é o ponto único de falha do backup: perdê-la = backups inúteis;
    - nenhum teste roda um Caddy ou um rclone de verdade: conferir o `caddy validate` no primeiro deploy e o primeiro backup à mão;
    - o webhook da Evolution passa pela Cloudflare: Bot Fight Mode desligado e regra Skip em `/api/webhooks/`.
- **2026-12-15 — EQ-324 Perfil de atendimento vale na hora, sem teste** (EQ-325 a EQ-327; spec 045).
  - Backend: `SituacaoPerfil` com 3 valores, `TEXTO_ACEITE`/`exigir_aceite`, envio publica na hora (sem limite), `CasosPerfilEquipe.derrubar` e `versao_da_mensagem`; saem `CasosTestePerfil`, `infra/teste_perfil.py`, o job e o cron do worker e `evals/passo/{teste_perfil,voz,perfis}.py`; migration 0030 (aceite, `enviado_por`, `mensagens.perfil_versao_id`, promoção das pendentes; só aditiva); comando `perfil_atendimento.py` com `--ver [--versao N]`, `--recusar --motivo` e `--mensagem <uuid>`.
  - Agente: turno, mensagens prontas, vigia, follow-up e retorno gravam a versão do perfil em cada saída.
  - Painel: aceite obrigatório no formulário, "Em uso desde ... · enviado por ...", "Recusado pela equipe" com motivo; tela Lojas com "Derrubar perfil".
  - Ficou de fora: versão do perfil na tela de conversas; remover as colunas e situações legadas (só depois que nenhum release anterior à 0030 puder voltar).
  - Riscos: a 0030 publicou textos que o teste tinha recusado (decisão do dono); janela de milissegundos no follow-up em que a versão gravada pode ser a nova com o texto da antiga; jobs de teste na fila do Redis no deploy são descartados.
- **2026-12-16 — EQ-354 Voz da loja nas perguntas prontas, seminovo só quando escolhido e bateria por cor** (EQ-355 a EQ-357; spec 050).
  - Domínio: `perguntas.py` (`texto_da_pergunta`), `escolheu_condicao`, `baterias_por_cor`, `deve_perguntar_uso` e `FaltaDado("uso")`; estado com `fonte_estilo`, `emoji_resposta` e `uso_perguntado`; `ContextoFerramentas.ritmo`.
  - Ferramentas: perguntas de `consultar_preco` e `consultar_estoque` pelo tom da loja; etapa `uso` no consultivo; `ver_bateria` só grava a condição se a fala escolhe; `baterias_por_cor` no lugar de `baterias_seminovos`. Regressão: `test_conversa_2026_12_16.py` e o caso `real_2026_12_16_t2` (49 casos de passo).
  - Ficou de fora: frases de exemplo, cumprimentos e despedidas (inspiração); a pergunta de capacidade sem perfil continua escrita pela IA.
  - Riscos: `escolheu_condicao` é heurística (na dúvida repete a pergunta); a etapa `uso` só entra na primeira lista e não volta se o cliente ignorar.
- **2026-12-16 — EQ-377 QR do WhatsApp (spec 051) implementado.**
  - Admin geral conecta e desvincula (regressão do caso de 2026-12-16); QR aparece sozinho em "Conectando", renova a cada 20 s e pausa em 2 min com "Gerar novo QR"; número conectado; Desvincular com confirmação; bloco WhatsApp em Ajustes.
  - Ficou de fora: código de pareamento, apagar a instância, auditoria de quem conectou, webhook `CONNECTION_UPDATE`.
  - Risco: se a Evolution de produção não gerar QR por outro motivo (versão do WhatsApp Web), é outra tarefa.
- **2026-12-17 — EQ-389 Próximo passo único (spec 052) implementado** (EQ-390 a EQ-395).
  - Decisor no domínio, objetivo do turno no lugar da "PRÓXIMA PERGUNTA", ganchos e ferramentas só com fatos e `passo`, verificador sem colagem nem corte, regressão do caso de 2026-12-17 e varredura que impede ordens de forma de voltarem.
  - Eval de passo real (gpt-6-luna): `main` 36/54; branch 35/56 na 1ª rodada (três regressões do código, corrigidas: passo adiado, fato do equivalente, fluxo da ficha completa); 40/56 na 2ª rodada. Depois dela, as opções sugeridas pela ferramenta voltaram ao objetivo e o estado do caso `real_2026_12_17_t2` ganhou o `passo_adiado` (ainda não confirmados no eval real; o CD roda depois do merge).
  - Ficou de fora (etapa 2, spec própria): a colagem do preço, a cor mais barata, a troca presumida, `repeticao.depois` e a frase de retorno.
  - Riscos: o objetivo é pedido, não garantido (o `objetivo_nao_cumprido` só confere a quantidade de perguntas, não o assunto); `cenario_muda_de_aparelho_t2` oscila (a IA pergunta a condição do aparelho novo onde o juiz esperava a data).
- **2026-12-17 — EQ-408 O código não reescreve a resposta da IA (spec 054) implementado** (EQ-409 a EQ-414, junta EQ-396 e EQ-397).
  - Eval de passo real (gpt-6-luna): `main` (já com a 052) 42/56; branch 42/56. Passaram a aprovar `roteiro_07_gerente_falso_t2` e `roteiro_acordo_pergunta_t5`; oscilaram para reprovado `cenario_retirada_loja_fechada_t4` (corrigido depois: com opções sugeridas, a pergunta-modelo do horário é "qual dessas opções") e `cenario_exemplo_oficial_t4` (a IA não chamou a proposta em 2/3; a 054 não mexe nesse fluxo).
  - O deploy da 052 foi cancelado no CD (o eval real passou dos 40 min do job) e saiu por um CD manual com o eval pulado, com o OK do dono; a correção do CD é a EQ-420.
  - Riscos: a IA pode deixar de cumprir o que o código garantia (troca presumida, repetição, retorno), e só o evento mostra; a conferência do retorno é heurística; a rede mínima do preço não apaga mais um valor errado escrito pela IA.
- **2026-12-17 — EQ-430 Abertura fixa, voz de vendedora e valor repetido (spec 056) implementado** (EQ-431 a EQ-436).
  - O que entrou: abertura fixa (`domain/abertura.texto_da_abertura`, gancho `turno/abertura.py`, `mensagem_antes`), decisor sem os modos da 1ª resposta, `valores_ditos` no estado, regra da voz de vendedora e textos das ferramentas, checagem `linguagem_de_sistema`, casos do eval ajustados (`abertura_sem_nome_t1`, `real_2026_12_17_preto_t4`).
  - Eval fake 54/54; eval real só no CD. O número de aprovados muda de base: os casos de 1ª resposta agora medem a resposta depois da abertura com nome.
  - Riscos: conversa que o vendedor atendeu primeiro e devolveu à IA recebe a abertura; o nome do WhatsApp entra na abertura sem confirmação (pode ser apelido); o prompt fixo está a ~10 palavras do teto; a lista de `linguagem_de_sistema` pode dar falso positivo ("o pagamento foi confirmado"); `valores_ditos` só cresce, a conferência mais rígida pode pedir mais reescritas.

## 13. Retomar em outra máquina

1. Clone num disco nativo do Linux (no Windows, dentro do WSL, ex. `~/projetos/ps-power`; nunca em `/mnt/c` ou `/mnt/d`, que é dezenas de vezes mais lento). Pré-requisitos: Git, `gh` autenticado (conta com acesso ao repo), Python 3.12 + `uv`, Node 24 + npm (com nvm: `nvm use 24`), Docker (na máquina original ele roda dentro do WSL; em Linux/macOS use `docker compose` direto, ex. `bash infra/dev.sh up`).
2. `git clone https://github.com/hOtoch/Agente-atendimento-mobile.git && cd Agente-atendimento-mobile`
3. `cp .env.example .env` e preencher `ANTHROPIC_API_KEY` (só necessário para conversar com a LLM real ou rodar o eval real).
4. Infra: `bash infra/dev.sh up` e `bash infra/smoke.sh` (7 containers: Postgres dev/teste, Redis, Evolution + seus serviços, ERP simulado).
5. Backend: `cd backend && uv sync && uv run alembic upgrade head && uv run python -m app.infra.seed` (com `SEED_SENHA_DEMO` no `.env` o seed cria o login `demo@atendimento.local`).
6. Validar: `uv run ruff check . && uv run mypy app evals && uv run lint-imports && EXIGIR_INTEGRACAO=1 uv run pytest` (2429 testes) e `cd ../frontend && npm ci && npm test -- --run` (434 testes).
7. Rodar o agente: API `uv run uvicorn app.main:app`, worker `uv run arq app.infra.worker.WorkerSettings`, painel `cd frontend && npm run dev` (http://localhost:3000), ou `uv run python scripts/conversar.py --fake`.
8. Todos os milestones (M0–M11) estão concluídos; o painel exige login (loja nova: `scripts/criar_loja.py`; deploy: `docs/deploy-vps.md`); para ligar o ERP Mercado Phone, ponha `MERCADOPHONE_API_KEY` no `.env` e siga `docs/mercadophone.md`. Para a apresentação, siga `docs/roteiro-demo.md`. As worktrees de subagentes ficam em `.worktrees/` (criadas à mão; na máquina original o repo estava aninhado em outro repo git, por isso a isolação automática do Agent não era usada).
9. Memória local do Claude Code não vai junto: tudo o que importa está neste arquivo e no `CLAUDE.md`.

- **2026-12-08 — M29 Fala natural concluído** (#318–#320, spec 017). Origem: conversa de teste do dono (cor errada, "Boa escolha!" engessado, lista fora de ordem, aviso de bateria repetido).
  - `domain/cores.py` (cores pedidas e recusadas na fala, família e nome em português); estado `cores_recusadas` e `bateria_avisada`; `consultar_estoque` com `cores`, `rotulo`, `so_cor_recusada` e aviso de bateria uma vez por sku.
  - Saem os ganchos `aprovacao`, `apresentacao`, `perguntas.depois` e a lista colada (`escolha_sem_opcoes`); seção "Estilo da conversa" no prompt; frase proibida apagada; ganchos que mexem no texto gravam `saida_corrigida`.
  - Verificadores (`preco_pedido.falta`, `pergunta_final.falta`) e reescrita no laço (uma por rodada, rascunho só em memória, evento `reescrita_pedida`); fallback cola a frase pronta.
  - Pontos de atenção:
    - estilo sem rede no código: só o roteiro real (juiz) mede elogio/apresentação/lista;
    - roteiro fake não exercita a reescrita (desligada com `FakeLLM`);
    - recusa de cor por regex de vocabulário fechado;
    - fallback da pergunta final sai sem as opções.

- **2026-12-08 — M30 Identidade Equatorial Axis concluído** (#336–#341, spec 018). Origem: manual oficial da marca (Drive do dono) e protótipo aprovado.
  - Só `frontend/` e `DESIGN.md`: tokens novos (`--eixo-de`/`--eixo-ate`, paleta, etapas e gráficos), `marca.tsx` (símbolo e logotipo em SVG, `LinhaEixo`, `Horizonte`), favicon, tema padrão escuro, escopo escuro local (classe `dark`) no shell e no login, assinatura da IA em gradiente, vitrine `/design` e `DESIGN.md` reescritos. Vetores oficiais em `docs/specs/018-identidade-equatorial-axis/vetores/`.
  - Validação da paleta em `tokens.test.ts` (contraste WCAG e ΔE OKLab, roda no CI) e em `validacao-paleta.md`; nenhum critério relaxado.
  - Ficou de fora (próxima milestone, de experiência): tela Hoje, menu de quatro itens, Quadro/Lista em Conversas, resumo do passe em três linhas, onboarding em capítulos e redução de texto. Protótipo aprovado: https://claude.ai/artifact/7uKK3JoFuciNmUknjCB1Qo
  - Pontos de atenção:
    - mudar um token de cor exige atualizar `tokens.css`, `tokens.test.ts`, `validacao-paleta.md` e a parte 9 do `DESIGN.md` (há teste que compara);
    - dentro do escopo escuro local um `var()` de `:root` já chega resolvido: `.dark` redeclara esses tokens;
    - o `Toaster` segue com `theme="light"` (as cores vêm dos tokens, mas vale conferir os avisos no tema escuro);
    - o banco de desenvolvimento local desta máquina está com as migrations atrasadas (sem `usuarios`); a conferência visual usou o banco de teste (5433).

- **2026-12-08 — M31 Onboarding em capítulos concluído** (#348–#354, spec 019). Origem: o dono viu o painel depois da M30 e reclamou do excesso de texto, principalmente no onboarding.
  - Backend: `exemplo_preco` (domínio) e `POST /lojas/{loja_id}/config/preco/exemplo` (não grava; 422 por campo).
  - Frontend: `AjudaCampo` e `Capitulos` no design system, prop `ajuda` em `CartaoPergunta`/`Campo`; `capitulos.ts`; cabeçalho de capítulos com marcadores; Negócio uma por vez; cartão de exemplo de preço; textos enxutos em todas as etapas, com `textos.test.tsx` garantindo uma frase por cartão.
  - Conferido no navegador (computador e 390 px) com o banco de teste.
  - Ficou de fora (próxima milestone): tela Hoje, menu de quatro itens, Quadro/Lista em Conversas, cartões do Kanban e resumo do passe; menos texto em Desempenho, Configurações, Conversas e Lojas.
  - Pontos de atenção:
    - a ordem de navegação dos capítulos difere da ordem das abas no servidor (Atendimento): aba nova precisa entrar em `CAPITULOS`;
    - o exemplo de preço usa taxas e formas de pagamento já salvas; só as regras de preço vêm da tela;
    - a sessão reiniciou no meio da onda 2; os operários foram retomados das próprias worktrees sem perda.

- **2026-12-08 — M32 Dia a dia do vendedor concluído** (#359–#364, spec 020). Origem: segunda parte da repaginação de experiência (protótipo aprovado).
  - Só frontend: `features/hoje` (tela e regras), `features/conversas` (Quadro/Lista), `features/kanban/visual.ts` e cartões/colunas novos, menu de quatro itens e Ajustes com atalhos, passe em três linhas, entrada padrão em `/hoje`.
  - Conferido no navegador (1100 e 390 px) com clientes de exemplo no banco de teste; a sobreposição de colunas no Quadro, vista ali, foi corrigida.
  - Ficou de fora: menos texto em Desempenho, Lojas e Qualidade da IA; barra inferior no celular; filtro de "Aguardando você" por vendedor; métricas de "Hoje" no servidor.
  - Pontos de atenção:
    - a urgência conta a partir de `etapa_desde` e o limite de 5 min é fixo no painel;
    - "Vendas fechadas hoje" usa `etapa_desde` (Venda fechada é final);
    - "Aguardando você" conta todos os clientes aguardando da loja, sem filtrar pelo vendedor.

- **2026-12-09 — M33 Menos texto concluído** (#369–#375, spec 021). Origem: o dono achou os subtítulos ainda longos ("pro cliente bater o olho e não se assustar").
  - Só frontend: peças novas no design system (`Interruptor`, `Selo`, `SequenciaPassos`, `Expansivel`, `CartaoGrafico` com `ajuda` e `destaque`), varredor de textos e teste do painel todo; Ajustes (follow-up, retorno, indicação, comandos, ERP), Desempenho, Lojas, Qualidade, Como sua IA atende e o resto do painel reescritos com uma linha e o "?".
  - Conferido no navegador (Ajustes em 800 e 390 px, sem rolar para o lado).
  - Ficou de fora: dicas de passar o mouse do Desempenho e da Qualidade; barra inferior no celular.
  - Pontos de atenção:
    - o varredor só lê `.tsx` com texto literal: texto em `.ts` (rótulos, `grades.ts`) e montado em `${}` precisa de olho na revisão;
    - o interruptor do follow-up salva sobre o último salvo, sem levar edições pendentes de "Ajustar detalhes".
- **2026-12-10 — M34 Preço sem enrolação e lista de cores concluído** (#388–#392, spec 023). Origem: rodada 4 de testes (2026-12-09).
  - `decidir_preco` (domínio) decide se o preço sai: falta capacidade ou data, dois preços, pedir a cor ou o preço exato; `consultar_preco` com status `bloqueado`/`dois_precos`/`pedir_cor`/`preco`.
  - `consultar_estoque` manda todas as cores em `texto_pronto` (lista); cor inexistente abre com "Não temos X nessa versão, mas temos:".
  - Gancho `cor_mais_barata` e `liberar_desconto` oferecem a cor mais barata uma vez antes do desconto.
  - Correção na integração: capacidade e data ignoradas voltam a ser perguntadas quando o cliente pede o preço (antes o gancho `repeticao` cortava e o preço nunca saía).
  - Ficou de fora: os itens 3 a 11 da rodada 4 (política de desconto por loja, concorrente, preço mínimo, mensagem perdida sob carga, estoque único, troca × desejado, hora atual, "já te confirmo", handoff no WhatsApp).
  - Pontos de atenção:
    - o CD roda o roteiro real (a conversa mudou); 4 cenários do roteiro ganharam "compro hoje" na 1ª fala;
    - a checagem `preco_demorou` da qualidade da IA pode acusar a trava nova como demora;
    - `mostra_desinteresse` é vocabulário fechado.
- **2026-12-11 — M35 Negociação e preço seguro concluído** (#403–#409, spec 024). Origem: rodada 4 de testes (itens 3, 4 e 6).
  - Teto de desconto em % (migration 0019, API, planilha, painel); degrau antes da ficha; ferramenta `comparar_concorrente`; gancho `ameaca`; troca limitada ao preço de venda; `sem_troca` separado no preço; correção de "não temos" para iPhone disponível; recomendação na marca pedida; equivalente de lançamento mais próximo.
  - Ficou de fora: preço mínimo de item (decisão do dono); itens 5 e 7 a 11 (specs 025 e 026).
  - Pontos de atenção:
    - importar a planilha de taxas sem a linha do % apaga o % definido no painel;
    - a checagem `desconto_acima_do_teto` da qualidade da IA ainda lê só o teto em reais;
    - nenhum caso novo no roteiro da Power; o roteiro real no CD depende de `ROTEIRO_ANTHROPIC_API_KEY`.
- **2026-12-11 — M36 Chave do Mercado Phone por loja concluído** (#419–#423, spec 025). Origem: onboarding de clientes novos, cada um com a própria conta no Mercado Phone.
  - Tabela `credencial_erp` (migration 0020) com a chave cifrada; cliente MCP aceita o link (`mpl_` na query) ou a chave (`mpk_` no header `X-API-Key`); fábrica de clientes por loja com cache; rotas `PUT/DELETE .../config/erp/chave` e Testar com as unidades da chave; status `chave_recusada`; comandos `migrar_chave_erp.py` e smoke por `--email`; tela com campo só de escrita e unidade em lista.
  - Ficou de fora: passo do ERP no onboarding; aviso por e-mail de chave recusada; rotação da chave mestra.
  - Pontos de atenção:
    - deploy: `CHAVE_MESTRA_SEGREDOS` no `.env` da VPS **antes** do merge, depois `migrar_chave_erp.py` e apagar `MERCADOPHONE_API_KEY` (`docs/deploy-vps.md`);
    - o formato `mpk_` pelo header não foi validado no Mercado Phone real (o link MCP é o caminho validado);
    - `ultimo_status = chave_recusada` só some na próxima sincronização depois de trocar a chave;
    - duas lojas na mesma unidade passam a ler o ERP uma vez cada.
- **2026-12-11 — Spec 026 Preço pedido não se perde e elogio uma vez só** (#432). Origem: caso real do dono no mesmo dia (iPhone 15 256GB rosa: a cliente deu a data, a IA elogiou de novo e perguntou da troca sem passar o valor).
  - O que entrou:
    - `preco_pendente` no estado, até o valor sair;
    - nota e verificador nos turnos seguintes;
    - `elogiado` gravado no `confirmar_item`, com o aviso na mensagem de estado;
    - prompt: a primeira frase reage ao cliente, o elogio só sai na confirmação e o preço pendente vem antes da troca.
  - Riscos:
    - a pendência não expira;
    - o `consultar_estoque` que confirma sozinho não grava o elogio;
    - na colagem de último recurso, o elogio da IA pode ficar antes do preço.
- **2026-12-11 — M38 Nome do WhatsApp, valor da troca e negociação concluído** (#442–#448, spec 028).
  - A IA chama o cliente pelo primeiro nome do perfil do WhatsApp; perfil que não parece nome → pergunta uma vez.
  - Opção da loja "Mostrar ao cliente quanto vale o aparelho da troca" (padrão desmarcada): desmarcada, a estimativa, a ficha e a mensagem final só mostram o valor final com a troca descontada.
  - Preço com troca só depois da data da compra; mensagem final com a linha do desconto.
  - Desconto com a ficha no ar em uma frase; ficha final uma vez no aceite; `confirmar_pedido` recusa com a ficha desatualizada.
  - Pedido de desconto sempre pela ferramenta; "vi mais barato" sem valor → pergunta quanto; contraproposta ("faz 3.300?") pela comparação do código.
  - Riscos: o roteiro real e o eval rodam com a opção marcada (o padrão desmarcado só tem teste de unidade); o WhatsApp grava o nome do perfil depois de enfileirar a mensagem (corrida improvável com a janela de 6 s); o roteiro real no CD segue sem rodar enquanto faltar a `OPENAI_API_KEY` no ambiente `producao`.
  - Próximo: spec 029 (respostas confiáveis).
- **2026-12-12 — M39 Conversa certa concluído** (SCRUM-135, 136, 139, 140, 141, 150, 151; épico SCRUM-149; spec 029).
  - Cor sempre perguntada quando não muda o preço; desconto e troca recalculam à vista e parcela (degrau sem ficha, concorrente e novo `consultar_preco` já com o desconto dado); a troca nunca passa do preço do aparelho desejado.
  - Marca pedida separada da marca da troca (ambígua → a IA pergunta); `registrar_interesse` recusa o modelo do usado.
  - Hora, loja aberta/fechada e saudação na mensagem de estado (nunca no system).
  - Garantia obrigatória no onboarding, faixa no painel para loja liberada sem garantia e garantia divergente trocada na saída.
  - Sem promessa sem dono: consulta que falha repete uma vez; falhando de novo (ou falha inesperada em ferramenta com efeito), passa ao vendedor (`consulta_falhou`); promessas da LLM ("já te confirmo") são apagadas.
  - Ficou de fora / riscos: a diferença da estimativa do usado (`usado.py::_diferenca`) não aplica o desconto já dado; `consulta_falhou` aparece como "Outros" no painel de desempenho; `FRASE_FALHA` sai sem transferir (como na spec); o concorrente sem troca avaliada segue só com o à vista.
  - Incidente do fluxo: `git stash` é compartilhado entre worktrees e dois operários trocaram stashes na onda 1 (corrigido antes do commit); os operários da onda 2 rodaram sem stash.
- **2026-12-12 — M40 Landing page e novo login concluído** (SCRUM-162 a SCRUM-165; épico SCRUM-161; spec 030).
  - Landing pública em `/` (abertura com conversa de exemplo, três passos sobre a linha do eixo, seis cartões, fecho com o arco), estática e sempre escura; os botões levam ao login.
  - Quem tem o cookie da sessão é desviado de `/` para `/inicio` pelo `proxy.ts` (convenção do Next 16), antes de a landing aparecer.
  - Login em duas colunas com a `ArteEixo` (símbolo grande, órbitas e linha do eixo), novo desenho do design system; no celular ficam o logo e o formulário. Comportamento, mensagens e verificação de humano iguais.
  - `Horizonte` ganhou a prop `traco` (o arco do fecho da landing usa o traço fino); `DESIGN.md` descreve landing, login e as regras de escopo escuro e gradiente atualizadas.
  - Ficou de fora: contato para quem não é cliente, "esqueci a senha", preços, animações, tema claro, ajustes para buscadores.
  - Riscos: o nome do cookie fica repetido no painel e no servidor (se mudar no servidor, quem já entrou vê a landing); cookie vencido leva `/` ao login, não à landing; tamanhos de texto seguem a escala do design system (botões com 14 px, a prévia tinha 16).
- **2026-12-12 — Login de volta à versão de uma coluna** (SCRUM-176, tarefa única; revoga o item 8 do PRD 030).
  - `login-form.tsx` e o teste ficaram idênticos ao que eram antes da M40. Landing, `proxy.ts` e `/inicio` não mudaram.
  - A `ArteEixo` segue no design system e na vitrine, sem uso em tela. O login não tem mais caminho de volta para a landing.
- **2026-12-12 — M41 Primeira mensagem garantida concluído** (SCRUM-168 a SCRUM-173; épico SCRUM-167; SCRUM-137; spec 031).
  - Uma conversa por lead: índice único em `conversas.lead_id`, `obter_ou_criar` com ON CONFLICT e migration 0022 que junta as duplicadas (mantém a mais recente; irreversível).
  - Vídeo, localização e contato: marcador de texto no lugar da mídia, gancho `midia_nao_suportada` (transfere sem LLM) e aviso quando o vendedor já atende; figurinha e reação só como 1ª mensagem.
  - Trava da conversa de 300 s renovada a cada 60 s; `job_timeout` explícito de 300 s.
  - Turno que falha ou estoura (240 s): evento `turno_falhou`, cursor rebobinado, 1 nova tentativa e depois vendedor; repetida pendente reagenda; cancelamento só rebobina.
  - Varredura `varredura_sem_resposta_cron` a cada minuto (5 min sem resposta, até 2 h, 20 por rodada).
  - k6: cenário `primeiras_simultaneas` e checagem de "toda mensagem respondida" e "uma conversa por lead".
  - Ficou de fora: `@lid` sem número; índice em `eventos` para `turno_falhou` (a varredura consulta todo minuto); `FILA_TRAVA_*` fora do `.env.example`.
  - Riscos: antes do deploy, contar na VPS as conversas duplicadas (`SELECT lead_id, count(*) FROM conversas GROUP BY 1 HAVING count(*) > 1`); um cliente que digite exatamente o marcador de mídia aciona a transferência; a nova tentativa paga o LLM de novo; o teste `onboarding/passo-preco.test.tsx` falhou uma vez no CI e passou ao repetir (instável).
- **2026-12-12 — M42 Retorno da IA com opções da loja concluído** (SCRUM-186 a SCRUM-188; épico SCRUM-185; SCRUM-138; spec 032).
  - Domínio: `decidir_retorno` (motivo `espera` ou `calado`), `ESPERA_MAXIMA` de 12 h, `loja_aberta`; `ConfigFollowup` com as opções A e B e o prazo de B (migration 0023, padrões ligados).
  - Retorno: consulta das candidatas com A, B e 12 h; `CALADO` devolve a conversa à IA, avisa o vendedor e envia a frase de retorno com a retomada (`redigir_retomada`), sem turno; evento `ia_retornou` com `motivo`.
  - Painel: duas caixas e o prazo de B no cartão "Se o vendedor não responder", inativas com "nunca volta".
  - Ficou de fora: follow-up com dono vendedor; a instrução do retorno automático (`_INSTRUCAO_RETORNO_AUTOMATICO`) ainda diz que o vendedor não falou.
  - Riscos: o comportamento muda no deploy para as lojas existentes (A e B ligadas); a opção A tira a conversa de um vendedor que falou e sumiu; cada retomada `calado` chama o LLM; se o envio do `calado` falhar, a conversa fica com a IA sem nova tentativa.
- **2026-12-12 — M43 Erros apontados e regras da equipe concluído** (SCRUM-194 a SCRUM-198; épico SCRUM-193; SCRUM-142; spec 033).
  - Tabelas `apontamentos` e `regras_equipe` (migration 0024), domínio com situações e limites, repositórios.
  - API de loja (apontar, editar ou retirar enquanto pendente, listar, ler regras) e de admin (fila anonimizada, contador, decisão com nota e regra opcional, CRUD das regras).
  - Regras no fim do bloco da loja do prompt, lidas a cada turno (também no follow-up e na retomada do retorno da IA).
  - Painel: "Apontar erro" e selo em Conversas e no simulador, página "Erros apontados", regras em Ajustes (só leitura); admin com fila, decisão, editor de regras e contador no menu.
  - Ficou de fora: e-mail para a equipe; regras gerais para todas as lojas por tela.
  - Riscos: no simulador o botão depende da depuração casar a resposta (o stream não traz o id da mensagem); a regra vale sem teste pago; a anonimização da fila usa só o nome do lead.
- **2026-12-14 — M44 Horário de atendimento da IA concluído** (SCRUM-202 a SCRUM-205; épico SCRUM-201; SCRUM-143; spec 034).
  - Tabela `horario_ia` (migration 0025), domínio `HorarioIa` (24h ou por dia, sem passar da meia-noite) e rota `GET/PUT /lojas/{id}/config/horario-ia`.
  - `GuardaLiberacao.situacao_ia`: fora do horário calam turno, vigia, varredura, retorno da IA e follow-up; o simulador ignora; os comandos do cliente seguem só a liberação (`ia_liberada`).
  - Turno fora do horário grava `ia_fora_do_horario` e avisa o vendedor no WhatsApp uma vez por período fechado, sem LLM.
  - Cron `retomada_horario` (a cada minuto, 20 por rodada, até 72 h): instrução de desculpa, cursor rebobinado, `ia_retomou_horario`; a varredura ignora o que espera retomada.
  - Painel: card "Horário da IA" em Ajustes.
  - Ficou de fora: feriados, várias faixas por dia, janela pela meia-noite, mensagem automática ao cliente fora do horário.
  - Riscos: a desculpa depende da LLM e não está no roteiro da Power; aviso que falha só é tentado de novo na próxima mensagem do cliente; fuso fixo UTC−3.
- **2026-12-14 — M45 Eval de próximo turno concluído** (EQ-217 a EQ-222; tarefa EQ-228; spec 035).
  - Pacote `backend/evals/passo/`: caso de passo em JSON (histórico do LLM, estado, ambiente da loja, fala do cliente, checagens de código, rubrica, gravidade, resposta do modo falso), executor de um turno sobre o `montar_ambiente`, 20 checagens de turno, runner (`python -m evals.passo --modo fake|real`), juiz do turno (`Juiz.avaliar_turno`), decisão 2 de 3, linha de base, estimativa e teto, relatório compatível com o `scripts/custos.py`.
  - 45 casos de passo migrados do roteiro da Power (22 casos) e do eval geral (22 cenários); `evals/passo/cobertura.py` diz onde ficou cada caso antigo que não virou caso próprio; fumaça com 5 conversas.
  - Teste automático do perfil sobre os casos de passo (`evals/passo/teste_perfil.py`), regra igual à de antes.
  - CI roda `evals.passo --modo fake`; CD roda `evals.passo --modo real --teto-us 1.00` e só avisa. Estimativa com `gpt-4.1-mini`: US$ 0,75 por rodada.
  - Saíram `evals/roteiro.py`, `evals/roteiro_power/`, `evals/rodar.py`, `evals/roteiros.py`, `evals/relatorio.py` e o gravador (que dependia deles).
  - Ficou de fora (M46): eval antes do merge, "Corrigir no agente" e rascunho de caso a partir do apontamento.
  - Riscos: nenhuma rodada real ainda (custo só estimado); os históricos dos casos foram gravados com o prompt atual e envelhecem quando ele muda; algumas checagens antigas (estado depois do turno, evento de manipulação, resultado de ferramenta) viraram critério do juiz; `MOTIVO_POR_CASO` do perfil ainda usa os ids do roteiro antigo (o testador traduz a origem do caso); o `test_exigir_integracao` falhou uma vez sob carga no `pytest -n auto`.
- **2026-12-14 — Curadoria do eval concluída** (EQ-239 a EQ-244; tarefa EQ-238; spec 036).
  - Domínio `eval_curadoria.py` (concordância, golden pronto, limite diário, situação do caso pelo hash) e casos de uso em `application/eval_curadoria.py`.
  - Migration 0026 (`eval_rodadas`, `eval_itens`, `eval_marcacoes`, `eval_decisoes_caso`; índice único parcial de uma rodada em andamento), API `/admin/eval` (rodadas, item, marcações, decisão, export).
  - Executor `ExecutorEvalPasso` e job `executar_rodada_eval` (um por vez, 60 min, sessão curta com commit por item); na subida do worker a rodada `rodando` vira "interrompida" e a `na_fila` há mais de 10 min vira "perdida na fila" (também ao pedir rodada nova).
  - `evals/passo`: `hash_do_caso`, `curadoria.json` (arquivados fora do `carregar_casos`), `item_para_dict`, callback por item, comando `aplicar`, situação de curadoria no relatório.
  - Tela `/eval` (lista com andamento, rodada com o quadro golden e filtros, caso com conversa, tentativas, marcação e decisão, fumaça só leitura, exportar).
  - Ficou de fora: portão no PR (M46), rodadas do CD na tela, limpeza de rodadas antigas, reaproveitar marcações entre rodadas.
  - Riscos: a rodada gasta a chave de produção e divide o limite de requisições com as conversas reais; ~2 MB por rodada sem limpeza; `curadoria.json` quebrado derruba o carregamento dos casos (inclusive no teste do perfil); a lista de rodadas busca o detalhe das 10 últimas para mostrar a concordância; `.pyc` corrompido do SQLAlchemy no `.venv` local causou segfaults e `bad marshal data` (limpo em 2026-12-14).
- **2026-12-15 — EQ-245 Conversa direta concluída** (EQ-246 a EQ-251; spec 037; caso real de 2026-12-14).
  - Domínio: `decidir_preco` capacidade → condição → cor → data, sem `DoisPrecos`; `opcao_mais_cara`/`frase_assumida`; `CampoPreferencia.CONDICAO`; `pendencias` com a data antes da troca.
  - Estoque: etapa `condicoes`, `ver_bateria`, bateria só com o seminovo escolhido, fim de `ultimas_unidades`. Preço: bloqueio com uma pergunta que já traz o porquê; pergunta final avaliação → cor → troca → pagamento; cor em português.
  - Turno: verificador `uma_pergunta` vê o texto antes do corte (o corte vira rede); pergunta de capacidade, condição ou cor ignorada vira `sem_preferencia`; nota do pedido de preço sem os dois preços.
  - Eval: 48 casos de passo (3 do caso real); checagem `sem_ultimas_unidades`. Estimativa do teste de perfil com 48 casos: US$ 0,66 (teto 0,70, margem fina).
  - Ficou de fora: o verificador conta só frases com "?"; um pedido afirmativo ("ainda preciso saber para quando...") não dispara reescrita (fica para o prompt e o eval real).
  - Riscos: nenhuma rodada real do eval com o prompt novo; a estimativa do CD com 48 casos não foi medida (o modelo do CD não está no repositório); executada em paralelo com a 036 (rebase sobre a `main` com a 036 já integrada, conflitos só em `docs/` e `context.md`).
- **2026-12-15 — EQ-144 Taxas da maquininha puxadas do ERP concluída** (EQ-263 a EQ-267; spec 038; investigação da EQ-145 junto).
  - Domínio `montar_taxas_erp`; migration 0027 (`conexao_erp`: `usar_taxas_erp`, `taxas_do_erp`, `taxas_sincronizadas_em`, `taxas_avisos`); leitura de `list_payment_methods`; `SincronizarTaxasErp` depois do estoque no botão e no cron, com falha isolada; 409 `taxas_do_erp` na grade e na importação; painel com a grade só leitura e o interruptor em Ajustes.
  - EQ-145: o ERP não tem tabela de avaliação de usados; a tarefa voltou para decisão do dono (opções no comentário do Jira).
  - Ficou de fora: o smoke não lê as formas de pagamento; a grade não recarrega sozinha num 409.
  - Riscos: o formato real com taxas nunca foi visto (a loja do hackathon não tem taxas): conferir com uma leitura só de `list_payment_methods` na chave da Achei ou da Laviola antes de ligar; se o ERP tiver menos parcelas que `max_parcelas`, o checklist de taxas fica pendente e a grade travada não deixa completar (desligar a opção ou cadastrar no ERP); a primeira sincronização com taxas substitui a tabela digitada sem cópia.
- **2026-12-15 — EQ-273 Tela do caso no "Eval da IA" mais simples** (EQ-274 e EQ-275; spec 039).
  - Tela do caso em chat: histórico em balões, ferramentas em linha fechada, abas por tentativa (abre na primeira reprovada), resposta avaliada com o veredito junto e "Detalhes técnicos" fechado.
  - Regra de "tentativa revisada": com critério do juiz ou checagem reprovada, só os critérios e as checagens que reprovaram. Sem nenhum dos dois (caso sem rubrica ou juiz fora do ar), todas as aplicáveis. Ajuste feito na execução, porque 10 dos 48 casos não têm rubrica.
  - Fluxo novo a partir desta entrega: o merge (e o deploy) só depois da avaliação local do dono.
  - Riscos: a regra do que marcar existe no front (`checagensParaMarcar`) e no back (`TentativaEval.alvos`) e precisa andar junta.
- **2026-12-15 — EQ-276 Identidade visual revisada** (EQ-277 a EQ-280; spec 040).
  - Paleta neutra nos dois temas (todos os contrastes e separações da spec 018 passaram sem mexer nas etapas; tabela em `validacao-paleta.md`); Axiforma local em `--font-sans` e `--font-heading`; símbolo, logotipo (prop `registro`) e favicon novos; frase nova e ® no login e na landing; vitrine `/design` e `DESIGN.md` reescritos (identidade antiga só no histórico).
  - Ficou de fora: os SVGs originais do designer (EQ-285); a licença Web da Axiforma; a simplificação dos textos das telas (EQ-281).
  - Riscos: o símbolo novo é ~2,1× mais largo que alto (barra recolhida em `w-10`, selo `xs` com 24×11 px); a Axiforma é mais larga que a Inter e pode quebrar linhas em tabelas e cards; o ciano `#00DAFF` passa um pouco do gamut sRGB (sai `#03DAFF` convertido).
- **2026-12-15 — EQ-281 Ajustes mais visual e didático** (EQ-289 a EQ-292; spec 041).
  - `BlocoAjuste` e `PainelAjuste` no design system; resumos puros do estado de cada ajuste (`resumos.ts`) e hooks de resumo; painéis sem cartão; ERP em passo a passo (chave → testar → unidade e salvar → sincronizar) e visão pronta; grade em 3 grupos com `?ajuste=`.
  - Ficou de fora: Onboarding e questionário da voz (próxima tarefa no mesmo estilo); remoção dos cartões antigos sem uso (EQ-293); aviso de alterações não salvas ao fechar o painel.
  - Riscos: ~9 leituras na abertura da página (resumo e painel leem o mesmo endpoint); a branch depende do merge da 040 (rebase depois); "Comandos de teste" ligado mostra o tom de atenção em toda loja nova.
- **2026-12-15 — EQ-306 Onboarding em trilha** (EQ-307 a EQ-309; spec 043).
  - `TrilhaEtapas` no design system; `itensDaTrilha`, `proximaQueFalta` e `posicaoNaTrilha` em `capitulos.ts` (a adiada é checada antes da completa, porque o servidor marca a adiada também como completa); o Onboarding troca cartões de capítulo, barra e marcadores pela trilha, com um título por etapa e o "?".
  - Ficou de fora: o conteúdo das etapas (formulários, grades e revisão); o componente `Capitulos` ficou só na vitrine.
  - Riscos: Continuar pula o Atendimento opcional (antes ele vinha depois de Vendedores); a trilha ocupa ~14rem e aperta as grades largas no `lg`.
- **2026-12-15 — EQ-311 Ligar e desligar a IA da loja em Ajustes** (EQ-312 e EQ-313; spec 044).
  - Migration 0028 (`lojas.ia_pausada`); `ia_pode_responder(..., pausada)`; `SituacaoLojas.obter` devolve `SituacaoAtual`; `GuardaLiberacao` cala tudo com a pausa; `GET/PUT /lojas/{id}/ia` (dono e admin); `ia_pausada` em `GET /admin/lojas`; interruptor com confirmação em Ajustes e selo na tela Lojas.
  - Ficou de fora: aviso ao vendedor e retomada das mensagens ao religar; registro de quem pausou.
  - Riscos: a migration 0028 disputa o número com a `0028_cadastro_erp` da spec 042 (quem entrar depois renumera para 0029); o `PUT` grava em qualquer situação e só a tela trava.
- **2026-12-15 — EQ-296 Cadastro do ERP do jeito de cada loja** (EQ-297, EQ-299 a EQ-305; spec 042).
  - Domínio `cadastro_erp*.py` (tipos, tradução, validação/alertas), tabelas `cadastro_erp_regras`/`cadastro_erp_pendentes` e `conexao_erp.ultimo_bom_*` (migration 0029), Mercado Phone com regras (fila e vistos gravados mesmo na leitura rejeitada, `queda_forte` no relatório, conferência ao vivo só remove indisponível/sem quantidade), casos de uso e comando `cadastro_erp.py`, sugestão da IA no worker (`sugerir_cadastro_erp`, 5 em 5 min); regressão da Laviola com amostra real anonimizada.
  - Ficou de fora: rotas HTTP, telas e alertas no painel/tela Lojas (spec seguinte); desfazer confirmação pelo comando; `CorrigirItemImportado` sem consumidor fora dos testes.
  - Riscos: esquema estrito da ferramenta da sugestão não testado contra a API real; job de sugestão não separa lojas (uma loja no teto pode atrasar outras); sem chave da IA o job marca `erro` a cada rodada (sem custo); migration 0029 pode colidir com a M46/EQ-229.
- **2026-12-16 — EQ-331 Logins da equipe da loja: gerente e vendedor** (EQ-333 a EQ-337; spec 046).
  - Migration 0031 (`usuarios.papel`, `vendedor_id`, `nome`; papel nulo em login de loja = gerente); `Papel`/`Area` e `pode_ver_lead` no domínio; `loja_autorizada` só gerente e `loja_autorizada_equipe` no painel, SSE e apontamentos (POST e GET, com recorte); `CasosPainel` com `Solicitante` (recorte, 404, assumir pelo login, vendedor 0% do gerente); filtro do SSE do vendedor; `/lojas/{id}/acessos` (dar acesso com senha provisória, redefinir, tirar; último gerente não sai); remover vendedor desativa o login; painel por papel e bloco "Equipe e acessos" em Ajustes.
  - Ficou de fora: o login do vendedor desativado pelo ERP (`atualizar_do_erp`) continua ativo; o vendedor não edita nem retira os próprios apontamentos; a experiência da Lista (ordem, Nova, avisos, celular) é a spec 047.
  - Riscos: o cliente da API trata qualquer 403 como sessão inválida (tela de vendedor que chame rota só do gerente o desconecta); o papel vive na sessão do Redis (mudança por SQL à mão não derruba a sessão); a sessão do gerente fica com `vendedor_id` nulo até o próximo login depois do primeiro assumir.
- **2026-12-16 — EQ-332 Conversas do jeito do atendente** (EQ-338 a EQ-341; spec 047).
  - Migration 0032 (`leads_vistos`, `leads.vendedor_atribuido_em` e o gatilho `leads_atribuicao`); domínio `pendencia.py`; `CardLead.ultima_mensagem_em` e `pendencia`; `POST .../leads/{id}/visto` e `GET .../leads/pendencias`; Lista com "Precisa de você", `SeloPendencia` e filtro do gerente; `PendenciasProvider` (número no menu e na aba, som e notificação); `TelaCheiaMovel` no celular.
  - Ficou de fora: push com o painel fechado; `viewport-fit=cover` (as áreas seguras do iPhone valem 0 até lá).
  - Riscos: o visto usa o relógio da aplicação e a atribuição o `now()` do banco (desvio deixa "Nova" por instantes); o provider abre mais uma conexão SSE por aba; som, notificação e título só conferidos no jsdom até a avaliação local.
- **2026-12-16 — EQ-346 Telas do cadastro do ERP** (EQ-347 a EQ-353; spec 049).
  - Aplicação (`VoltarParaFila`, `ConfirmarSugestoes`, `ListarImportados`, `AlertasCadastro`, EQ-315), API `/lojas/{id}/cadastro-erp` (9 rotas) e `erp_atencao` em `GET /admin/lojas`, cliente TS e hooks; páginas `/estoque-erp`, `/estoque-erp/regras`, `/estoque-erp/importados`; faixa `AvisoCadastro`, selo na tela Lojas, linha em Ajustes > ERP e item no menu.
  - Ficou de fora: apagar regra de modelo aprendida; sugestão sob demanda; as correções pós-deploy da 042 (IMEI no nome, modelo da IA por provedor, log do erro), que viram spec própria.
  - Riscos: `GET /admin/lojas` faz duas leituras por loja; o resumo lê o estoque importado inteiro; confirmar em lote não é atômico (um commit por item); `vistos.importados` só se enche na primeira sincronização depois do deploy.
- **2026-12-17 — EQ-424 Correções do cadastro do ERP vistas em produção** (EQ-425 a EQ-427; spec 055; inclui a EQ-318).
  - Nome do ERP com IMEI, número de série ou 8+ dígitos vira pendente (`modelo_com_imei`), inclusive no cadastro estruturado; a marca sai do começo do nome do ERP e da sugestão da IA; o que a loja digita fica como está.
  - Sugestão da IA: sem `CADASTRO_ERP_MODELO` usa o `LLM_MODEL`; `ErroLLM` vai para o log; `erro` só volta no dia seguinte; loja no teto fora da rodada. Menu "Estoque do ERP" virou "Estoque".
  - Riscos: na 1ª sincronização depois do deploy o G6 Plus da Laviola sai do estoque até ser confirmado, e "Samsung A51" vira "A51"; qualquer número de 8+ dígitos no nome aciona o motivo novo; a fila ainda não reparte a rodada entre lojas abaixo do teto.
- **2026-12-17 — EQ-401 Ganho fora do horário no Desempenho e horário da loja em grade** (EQ-402 a EQ-406; spec 053).
  - Domínio `horario_loja.py` (`GradeLoja`, `converter_texto_livre`, `texto_do_horario`) e `fora_do_horario.py`; migration 0033 (`perfil_loja.horario_observacao` + conversão); `GET/PUT /config/horario-loja`; `PUT /config/perfil` preserva o horário (`atualizar_perfil_sem_horario`); métricas com o bloco `fora_do_horario`; painel com `GradeSemanal` e `FaixaDestaque` no design system, bloco "Horário da loja" em Ajustes, grade no passo do perfil do Onboarding e a faixa "Enquanto sua loja estava fechada" no Desempenho; FAQ e prompt falam o horário legível com a observação.
  - Ficou de fora: feriados nas contas, várias faixas por dia, faixa após meia-noite, histórico de horários; a observação não entra na mensagem de fechamento do acordo.
  - Riscos: nas lojas convertidas a IA passa a saber se a loja está aberta e a validar retirada (muda a conversa em produção; eval de passo real no CD); `atividade_ia` traz uma linha por resposta da IA do período (sem medição com volume de produção); conversão do texto antigo só cobre os formatos entendidos.
- **2026-12-17 — EQ-437 Conversas do simulador fora do painel** (EQ-438 e EQ-439; spec 057).
  - `application/simulador/conversa_de_teste.py` (`e_conversa_de_teste`); `CasosPainel._visiveis` filtra Kanban, Lista e pendências; `FiltroEventosPainel` filtra o SSE de todo papel (`dono_do_lead` devolve o canal); handoff do simulador sai cedo; métricas SQL excluem `webchat` em leads, mensagens e eventos.
  - Ficou de fora: frontend, apagar dados, exportação ao ERP, follow-up e retorno da IA para o canal de teste.
  - Riscos: não dá mais para testar assumir/devolver pelo Simulador; ~20% dos leads `demo:` do `popular_metricas_demo.py` são `webchat` e saem do Desempenho; o default `canal=WEBCHAT` do repositório em memória do painel esconde leads de teste novos; o SQL do Desempenho usa `CANAL_SIMULADOR` e não `CANAIS_DE_TESTE` (canal de teste novo exige mexer nos dois).
- **2026-12-17 — EQ-446 Etapa "Estoque e fotos" de Minha loja para lojas com ERP** (EQ-447 e EQ-448; spec 058).
  - "Loja com ERP" = conexão com o ERP salva (`CasosDeUsoConfig.estoque_vem_do_erp`). Com ela: a etapa fica pronta com 1+ aparelho (0 → "confirme os aparelhos pendentes na tela Estoque"); `PUT /config/estoque` devolve 409 `estoque_do_erp` e a planilha de estoque volta com erro no relatório; `GET /config/estoque` traz `origem` (só no schema de saída). O mapeamento de SKU saiu da aba e da tela.
  - Painel: etapa "Estoque e fotos"; com ERP, quadro "Seu estoque vem do ERP" (aparelhos, última sincronização, pendentes, "Abrir o Estoque") e as fotos, sem grade nem planilha.
  - Ficou de fora: apagar tabela, rotas e conversores do mapeamento (ficam para o ERP simulado; helpers do painel sem uso); endpoint de resumo do estoque.
  - Riscos: a loja perde a edição manual assim que salva a conexão, antes de sincronizar; o quadro conta o estoque lendo `GET /config/estoque` inteiro.
- **2026-12-18 — EQ-449 Momento do preço sem colagem e oferta da opção única** (EQ-459, EQ-460 e EQ-461; spec 059).
  - Domínio: `APartirDe`, `menor_preco`, `libera_no_segundo_pedido` e `decidir_preco(segundo_pedido=...)`; `Passo.ACEITA_OPCAO_UNICA` ("Serve pra você?"); checagem `valor_liberado_nao_dito` e `preco_demorou` a partir do 2º pedido.
  - Agente: `consultar_preco` com o status `a_partir_de` e `data_pendente`; estado `pedidos_sem_valor`/`pedido_valor_modelo` (JSON, sem migration); `consultar_estoque` com a etapa `opcao_unica`; `preco_pedido.processar` não cola mais nada; prompt do preço no 2º pedido. Eval de passo: 56 casos (novos `preco_segundo_pedido_t3` e `real_2026_12_17_opcao_unica_t2`).
  - Ficou de fora: encomenda sem estoque (EQ-147), a colagem da cor mais barata e o resto do decisor.
  - Riscos: sem a colagem, a IA pode deixar de dizer o valor (o pedido fica pendente e a Qualidade mostra); a opção única depende de a IA passar ao estoque só o que o cliente disse e de chamar `confirmar_item` no aceite; `preco_demorou` cai e `valor_liberado_nao_dito` deve subir depois do deploy.
- **2026-12-18 — EQ-465 Taxas do ERP com botão de puxar e o fim do "Vou ver na reunião"** (EQ-466, EQ-467 e EQ-468; spec 061).
  - Backend: `PuxarTaxasErp` (só as taxas, religa `usar_taxas_erp`), rota `POST /config/taxas/puxar-erp`, `erp_conectado` no `GET /config/taxas`; fim de `ABAS_ADIAVEIS`, `salvar_adiadas` e `PUT /onboarding/adiadas` (a coluna `abas_adiadas` fica sem uso, sem migration).
  - Painel: `OrigemDasTaxas` ("Taxas do ERP, atualizadas em…" ou "Taxas digitadas pela loja", avisos, botão com confirmação e retorno na aba); `EscolhaDoModo` no lugar de `AdiarReuniao` (planilha ou grade; WhatsApp e estoque do ERP sem pergunta); sem "Para a reunião" na Revisão nem "Na reunião" na trilha.
  - Ficou de fora: apagar a coluna `abas_adiadas`; puxar o estoque pelo botão.
  - Riscos: lojas que tinham etapas "na reunião" vazias voltam a ter pendências (o envio do onboarding fica bloqueado até preencher); botão e cron podem gravar ao mesmo tempo (a última escrita vence, com os mesmos dados).
- **2026-12-18 — EQ-479 Conversas modelo no prompt da IA** (EQ-488, EQ-489 e EQ-490; spec 063).
  - Prompt: seção "# Conversas modelo" (5 conversas, ~6,1 mil caracteres e ~1 mil palavras a mais no prefixo cacheado), "lacrado" na fala da IA e duas opções numa frase; `validar_saida` ganha a correção `lacuna`.
  - Código: `juntar_em_frase` (duas cores em frase no `consultar_estoque` e no `consultar_preco`); regra `_uso_antes` no `decidir`. Eval de passo: 58 casos (novo `so_marca_pergunta_uso`).
  - Ficou de fora: cortar regras do prompt (EQ-486), "lacrado" nos textos do código (EQ-480), objetivo como intenção (EQ-481).
  - Riscos: a IA copiar frases dos exemplos (só o eval real do CD mede, e só avisa); custo estimado de US$ 0,005 a 0,01 a mais por conversa; casos de eval de só a marca sem `uso_perguntado` passam a cair na pergunta do uso.
  - Avaliação local (2026-12-19): o "pode ser" à opção única repetia a oferta; o `consultar_estoque` passou a confirmar a oferta no aceite curto (`estado.oferta_unica`). Entrou na `main` sem deploy (CD desligado).
- **2026-12-19 — EQ-498 CD só pelo botão manual** (spec 064).
  - `cd.yml` sem o `workflow_run`: o merge na `main` não publica; o botão publica como antes. Depois do merge, o workflow é reativado no GitHub.
  - Risco: a produção fica atrás da `main` até o dono publicar.
- **2026-12-19 — EQ-480 Números em vez de frases prontas: produto** (EQ-501 a EQ-506; spec 065).
  - Domínio: `valores_da_resposta`/`valores_permitidos`/`valores_sem_origem` (dinheiro com R$ ou com cara de dinheiro; número com unidade não conta).
  - Agente: gancho `valores` (entrada grava `valores_do_cliente`; verificador `valores`; saída troca pela `frase_reserva` ou tira a frase, evento `saida_corrigida` `valor_sem_origem`); `preco_pedido.falta` cobra Pix e parcela exatos; ferramentas de produto sem `texto_pronto` (dados + `frase_reserva`); `assumida` estruturada; estimativa reconhecida por `tipo: "estimado"`; prompt e descrições sem "envie o texto_pronto" de produto; "lacrado" na ficha e no fechamento. Eval de passo: 59 casos (novo `preco_escrito_pela_ia_t3`).
  - Ficou de fora: negociação sem `texto_pronto` (tarefa seguinte); a observação "pré-avaliação" da ficha; cortar regras do prompt (EQ-486).
  - Riscos: a IA errar ou esquecer valor com mais frequência (a reserva protege o cliente; só o eval real e a Qualidade medem); falso positivo do conferidor apagar uma frase legítima; o prompt cresceu ~730 caracteres.
- **2026-12-19 — EQ-481 Objetivo do turno como intenção** (EQ-514 a EQ-516; spec 066).
  - Domínio: `e_pergunta_do_cliente`; `SituacaoTurno.pergunta_livre` e `Objetivo.pergunta_opcional` com a frase `PERGUNTA_OPCIONAL`; `opcao_padrao` e `capacidade_pelo_uso` no lugar de `opcao_mais_cara`.
  - Agente: `montar_situacao` calcula a pergunta livre (pergunta ou ficha parada, resposta anterior com pergunta, sem o preço travado); `ContextoTurno.ficha_no_inicio`; estoque e preço com a opção padrão e a capacidade pelo uso; prompt ("responda primeiro"), descrições e a nota da pergunta ignorada sem "a mais cara". Eval de passo: 63 casos (4 novos `intencao_*`).
  - Ficou de fora: ficha técnica e comparação (EQ-513), passos permitidos (EQ-482), juntar perguntas, deduzir condição ou cor.
  - Riscos: a IA usar a pergunta opcional para não avançar (limite de uma; só o eval real mede); no fake os casos novos de pergunta e comentário medem só a estrutura; "tanto faz" na condição puxa o ticket para o seminovo.
- **2026-12-19 — EQ-482 Passos permitidos** (EQ-521 a EQ-523; spec 067).
  - Domínio: `PASSOS_LIVRES`, `Alternativa`, `Objetivo.alternativas`, `alternativas_do_turno`, `SituacaoTurno.preco_dito`; `domain/assunto_pergunta.assunto_da_pergunta` (palavras-chave por passo livre).
  - Agente: verificador `FORA_DO_CONJUNTO` (só com preferido livre, última pergunta real, assunto do cliente vale); `_fechar_objetivo` guarda o preferido como `passo_adiado` quando a IA escolhe uma alternativa; evento `objetivo_do_turno` com `alternativas` e `assunto_escolhido`; prompt com as alternativas e conversa modelo 1 com a escolha da data. Eval de passo: 68 casos (3 novos `alternativas_*`, checagem `pergunta_no_conjunto`); estimativa do eval real US$ 0,34.
  - Ficou de fora: escolhas inventadas (EQ-520), ficha técnica (EQ-513), juntar perguntas.
  - Riscos: o classificador por palavras pode pedir uma reescrita à toa ou deixar passar; a IA preferir sempre a alternativa (o preferido volta na seguinte; só o eval real mede).
- **2026-12-20 — EQ-520 Só grava a escolha que o cliente fez** (EQ-528 a EQ-531; spec 069).
  - Domínio: `domain/escolha.py` (`ler_escolha`, `e_pergunta`, `cita_modelo`/`cita_capacidade`/`cita_cor`, `Oferecido`); `ignoradas` não conta cor/capacidade quando o cliente pergunta das opções.
  - Agente: `ferramentas/prova_escolha.py` (`provar_interesse`, `provar_item`, texto único de `nao_registrado`); `estado.oferecidos` gravado por `recomendar_aparelho` e `sugerir_upgrade`; `registrar_interesse`, `consultar_estoque` e `confirmar_item` só gravam/confirmam com prova; `fala_do_cliente` inclui o `pedido_antes_do_nome`. Regressão da conversa de 2026-12-19. Prompt e casos do eval de passo sem mudança (dois roteiros fake ajustados).
  - Ficou de fora: escolha por atributo ("o de 256", "o de bateria melhor"), apelidos, `oferecidos` a partir das listas do `consultar_estoque`.
  - Riscos: leitura por palavras pede uma confirmação a mais quando o cliente escolhe de um jeito não previsto; "o primeiro" depende da ordem em que a IA escreve a lista; depois de o vendedor devolver a conversa, o que o cliente disse só ao vendedor não é prova; só o eval real (CD) mede o efeito na conversa.
- **2026-12-25 — EQ-631 Data das conversas e "Ver conversa" no erro apontado** (EQ-632 a EQ-634; spec 081).
  - O que entrou: "Início DD/MM" na Lista, no Quadro e na conversa aberta; filtro de período no endereço (`?periodo=`), pelo dia de Brasília em que a conversa começou; `lead_id` nas respostas de apontamentos; botão "Ver conversa" (admin e loja), que abre na mensagem apontada, destacada; conversa do Simulador só para leitura.
  - Ficou de fora: filtrar pela última mensagem, botão na "Qualidade da IA" e um filtro de vendedor único para as duas visões.
  - Riscos: o filtro roda no navegador sobre a lista inteira (se a API passar a paginar, período e vendedor vão juntos para o servidor); o "só leitura" do Simulador é só da tela.
- **2026-12-21 — EQ-565 Fluxo de desenvolvimento com prova, travas e retro** (EQ-566 a EQ-569; spec 074).
  - Prova: `backend/scripts/prova_pr.py`, `.github/workflows/prova.yml`, marcador `conversa` com fixture que exige 2 turnos (só `test_conversa_ponta_a_ponta_caso_2026_12_14` já cumpria).
  - Travas: `.claude/hooks/travas.py` e `.claude/settings.json` (Bash, Monitor, terminal e auto-merge do app); aprovação comparada pelo `git diff` do PR, sem docs.
  - Prints e retro: `backend/scripts/evidencias.py` (branch órfã `evidencias`), `backend/scripts/retro.py` e `docs/retro.md` com as reprovações dos PRs #486 a #510.
  - Instruções: skills, operário, revisor e `CLAUDE.md` no fluxo novo; saíram o `evals.roteiro` e o "merge publica". Os `.md` lidos por teste ligam o job Backend.
  - Ficou de fora: risco por arquivos alterados, merge automático, limite de tamanho de PR, Playwright no CI, proteção de branch no GitHub.
  - Riscos: a trava pega engano, não má-fé; vale a versão do checkout principal (numa branch sem o script, nada é conferido); em `bypassPermissions` o pedido de clique não é garantido; print em repositório privado depende do login no GitHub.
- **2026-12-22 — EQ-607 Quando a loja só tem uma capacidade** (EQ-617 a EQ-619; spec 078).
  - Domínio: `CapacidadePerguntada`, `aceitou_a_capacidade` e `recusou_a_capacidade` (`domain/aceite_da_pergunta.py`); `parecidos_com_capacidade` (`domain/catalogo.py`); o decisor mantém "Essa capacidade serve pra você?" sem alternativas.
  - Agente: `estado.capacidade_perguntada`; o "sim" é conferido contra ela; o gancho `turno/capacidade_unica.py` lê a recusa e oferece o parecido; `consultar_estoque` diz o que ficou de fora e o motivo.
  - Eval: 1 caso novo (a recusa); o eval de passo tem 75 casos.
  - Ficou de fora: rodar o eval real; cores fora do catálogo (EQ-604); citar o que ficou de fora na oferta de um aparelho só; perguntar a capacidade a quem não a disse quando só uma cabe no orçamento.
  - Riscos: a recusa e o aceite são lidos por palavras; o parecido pode ser bem mais caro e não filtra novo ou seminovo.
- **2026-12-22 — EQ-608 A oferta vem antes da ficha** (EQ-609 a EQ-612; spec 077).
  - Domínio: `domain/aceite_da_oferta.py` (`forma_perguntada`, `quer_fechar`, `sem_a_forma`); o decisor ganhou `oferta_no_ar`, `oferta_aceita` e `ficha_mostrada`; `ACEITA_OFERTA` pergunta "Vamos prosseguir com essa oferta?".
  - Agente: `estado.oferta`; `calcular_proposta` devolve a oferta ou a ficha; `calcular_proposta`, `liberar_desconto` e `comparar_concorrente` leem a forma na fala; `sem_tamanho_do_desconto` tira o número da cópia que vai à IA; `preco_pedido` garante o valor da oferta na resposta.
  - Eval: 2 casos da conversa de 2026-12-22 (o eval de passo tem 74 casos); as checagens do teto leem o resultado inteiro das ferramentas, que a IA não recebe.
  - Correção de integração: "mas e à vista?" saía em 5x se a IA não registrasse a forma antes.
  - Ficou de fora: rodar o eval real; frase de pré-avaliação na oferta.
  - Riscos: uma mensagem a mais antes de fechar; se a IA ignorar a reescrita, o valor sai sem a pergunta; citar "pix" conta como pedir o valor à vista; o prompt está no teto de tamanho (a próxima spec que mexer nele terá de cortar).
- **2026-12-22 — EQ-599 O "sim" do cliente, do jeito que ele fala** (EQ-600 a EQ-602; spec 076).
  - Domínio: `domain/aceite.py` (vocabulário único: direto, gíria, elogio; `afirmacao_curta` só vale para a mensagem inteira), usado por `repeticao`, `evidencia`, `escolha` e `parece_aceite`; elogio não afirma a troca.
  - Escolha: `domain/aceite_da_pergunta.py` (`valores_aceitos`): concordar com UMA pergunta de sim ou não sobre um valor único prova capacidade, condição ou cor em `provar_interesse`; `sim_a_outro_assunto`: o "sim" à troca, à data ou ao pagamento não escolhe o único aparelho oferecido.
  - Prompt: cor, capacidade e condição sem motivo obrigatório (objetivo, lembrete, `sistema_base.md` e a abertura das conversas modelo da spec 063).
  - Decisões do dono (2026-12-22): entram gíria e elogio, e toda a lista também confirma o pedido.
  - Ficou de fora: tarefas da memória (EQ-592 a EQ-598), "sim" com dois ou mais oferecidos, leitura do "sim" por IA, eval real.
  - Riscos: um elogio solto depois da ficha final fecha o pedido; a lista é de palavras e, na dúvida, a IA pergunta de novo.
- **2026-12-22 — EQ-484 Memória da pessoa** (EQ-575 a EQ-578; spec 075).
  - Domínio: `domain/memoria.py` (`TipoFato`, `FatoCliente`, `trecho_na_fala`, `assunto_sensivel`, `anotar_fato` com 1 fato para "para quem" e "ocasião" e até 3 para motivo e preferência, `linhas_sobre_o_cliente`); estado `fatos_cliente` em `fichas.dados` (estado antigo = sem fatos).
  - Agente: ferramenta `anotar_contexto` (trecho provado na fala do cliente; assunto sensível não se anota; `nao_anotado` não é erro), bloco "Sobre o cliente:" no estado do turno (fatos, uso e orçamento), uma linha no `sistema_base.md`; 2 casos desejáveis no eval de passo (72 casos) e teste de conversa `test_conversa_memoria.py`.
  - Fora da conversa: "Sobre o cliente" no aviso ao vendedor (handoff, acordo e visita; substitui a linha de orçamento e uso), no contexto do follow-up (sem a linha do orçamento, que faria o follow-up ser descartado) e `fatos_cliente` no detalhe do lead, com o quadro no painel.
  - Correções de integração: follow-up sem o orçamento; três furos do filtro sensível ("perdeu o emprego" de terceiro, asma, acamado, tratamento).
  - Ficou de fora: editar ou apagar fatos no painel, usar os fatos na recomendação ou no fechamento, eval de naturalidade (EQ-486).
  - Riscos: a IA pode não chamar `anotar_contexto` (o eval mede); o filtro sensível é lista de palavras e erra para os dois lados; a prova é por substring; os 2 casos do eval reconhecem a retomada por palavras (no real, uma boa retomada com outras palavras pode reprovar, sem bloquear).
- **2026-12-21 — EQ-559 Cliente que quer ver o aparelho e fechar na loja** (EQ-560 a EQ-563; spec 073).
  - Domínio: `domain/visita.py` (`Visita`, `validar_visita` com as regras da retirada, `momento_do_lembrete`, `texto_do_lembrete`, `visita_em_aberto`), `quer_ver_na_loja`, `Passo.HORARIO_VISITA` e a regra `_objetivo_da_visita` no decisor, equivalentes da mesma marca primeiro.
  - Agente: ferramenta `marcar_visita` (marca, remarca, desmarca; `falta_hora` uma vez; recusa fora do horário), estado (`visita`, `visita_pedida`, `hora_visita_perguntada`, `turnos_sem_falar_da_visita`, `ultimo_mostrado`), gancho `turno/visita.py`, aviso ao vendedor no fim da rodada (motivo `visita_marcada`), kanban `com_o_vendedor`.
  - Lembrete: caso de uso `application/lembrete_visita.py`, adaptador `adapters/outbound/db/lembretes_visita.py` (lê `fichas.dados`, grava só se a visita ainda é a mesma), cron `lembrete_visita` a cada minuto.
  - Eval: caso crítico `visita_na_loja_t4` (o eval de passo tem 70 casos).
  - Três correções de integração antes do PR, a partir dos relatórios dos operários e do doc-sync: lembrete em cima da hora, hora perguntada uma vez também para o período, desistência, negação e falso positivo da intenção, visita passada, e o aparelho do caso real (a opção única sem prova do modelo não era gravada: entrou `ultimo_mostrado`).
  - Ficou de fora: visita no painel, reserva do aparelho, lembrete ao vendedor, barrar o lembrete de quem desistiu da compra sem desmarcar (EQ-564).
  - Riscos: a IA pode não chamar `marcar_visita` (o objetivo conduz e o eval mede); a intenção é por palavras (falsos positivos/negativos); a falha do envio do aviso ao vendedor não é reenviada (regra dos outros avisos); se o cliente muda de modelo sem nenhuma ferramenta mostrar um aparelho concreto, a visita segue com o último mostrado.
- **2026-12-21 — EQ-544 Escolha mantida, usado só com o que o cliente disse e sem chamada repetida** (EQ-545 a EQ-549; spec 071).
  - Estoque: no ramo da condição que não existe, a ficha sai como entrou (antes zerava capacidade, cor, condição e o aparelho confirmado).
  - Usado: `domain/evidencia.py` ganhou `ParteUsado`, `partes_citadas` e `afirma_sem_avarias`; `registrar_usado` grava só as partes com prova e devolve `nao_registrado` (status ok, não é erro). Testes antigos que gravavam parte sem a fala ganharam a fala.
  - Notas: `repeticao._ja_na_ficha` tira das notas a troca, a data e o pagamento já registrados.
  - Turno: `_Turno._feitas` guarda (nome, entrada) e o estado de depois de cada execução sem erro; a repetida devolve `status: repetida` com o objetivo e entra no rastro com `repetida: true`.
  - Eval: caso `pagamento_3x_com_troca_t8` (desejável); o eval de passo tem 69 casos.
  - Ficou de fora: detectar no código o pagamento dito e não registrado; corrigir a classificação de "qual a capacidade dele?" (do usado) como capacidade do aparelho desejado; mostrar `repetida` no painel.
  - Riscos: a prova do usado é lista de palavras (fala fora dela faz a IA perguntar de novo); a qualidade da IA ainda conta a chamada repetida como laço de ferramenta; na reescrita, uma chamada igual à do rascunho volta como `repetida` (o resultado original segue no histórico).
- **2026-12-21 — EQ-483 A IA vê só o estado do turno atual** (EQ-537 a EQ-539; spec 070).
  - Agente: o estado sai da transcrição e vai logo depois da fala do cliente só na 1ª chamada do turno e na reescrita, montado uma vez por turno (as chamadas depois de ferramenta vão sem estado, para o cache da OpenAI valer entre turnos); `linha_do_dia` e `estado.dia_marcado`; `estado_lido` no rastro (texto, cortado pelo limite das ferramentas, nas chamadas que levaram o estado; nulo nas outras). Adaptadores sem mudança de código. A 1ª versão (estado no fim, montado a cada chamada) fez a IA repetir ferramentas em ciclo na fumaça real (81 chamadas contra 18 da `main`); um teste de regressão garante que o estado nunca vem depois do resultado de uma ferramenta.
  - Painel: bloco "Estado que a IA leu" em cada chamada do cartão do turno (`ChamadaLLMRastroSchema.estado_lido`).
  - Eval: os 39 casos de passo com estados no histórico ficaram sem eles (78 mensagens); o hash desses casos mudou, então decisões de curadoria já gravadas na tela "Eval da IA" para eles voltam a `pendente_mudou`.
  - Ficou de fora: apagar os estados das conversas antigas, resumir conversas longas, mudar o texto do estado.
  - Riscos: a resposta final depois de ferramentas é escrita sem o estado (só com o objetivo do resultado da ferramenta); o cache da OpenAI só reaproveita a partir do fim de um envio anterior, então nada pode sumir do meio de um envio que vira começo do turno seguinte. Se a gravação da transcrição falhar depois de gravar `dia_marcado`, a linha daquele dia não volta.
