# Arquitetura do sistema

> Documento geral (não é de um módulo). Visão de cima do "Agente de Atendimento Mobile": o que o sistema faz, de que é feito, como as peças se falam e por onde uma mensagem de cliente passa.
> Código: raiz do repositório (`backend/`, `frontend/`, `services/erp-mock/`, `infra/`, `.github/`).
> Índice geral da documentação: [index.md](index.md). Detalhes de cada peça: [docs/apps/](apps/). Tabelas do banco: [database.md](database.md). Uso do painel no dia a dia: [painel.md](painel.md).

---

## 1. Visão geral (para quem não é técnico)

**O que é.** Uma plataforma de atendimento por mensagem para lojas de celulares. Quando um cliente escreve para a loja (no WhatsApp, no chat do site ou, no futuro, no Instagram), quem responde primeiro é uma **inteligência artificial** que conversa em português, entende o que o cliente quer (qual aparelho, se tem um celular usado para dar na troca, como quer pagar), consulta o estoque da loja, calcula o preço, as parcelas e o valor da troca, e conduz a conversa até um acordo. Quando o cliente precisa de gente (ou quando o acordo está fechado), a conversa passa para um **vendedor**, que recebe um resumo pronto no WhatsApp e continua do ponto em que a IA parou.

**Quem usa.**

| Quem | Como usa |
|---|---|
| **Cliente final** | Conversa com a loja pelo WhatsApp ou pelo chat web. Não sabe (ou não precisa saber) que quem responde é uma IA. |
| **Dono / gerente da loja** | Entra no **painel web** com e-mail e senha. Configura a loja (tom de voz, vendedores e percentuais, regras de preço, taxas da maquininha, tabela de troca, estoque, formas de pagamento), acompanha o **kanban** de leads e o **desempenho** da IA. |
| **Vendedor** | Recebe o aviso no WhatsApp quando um lead é passado a ele, abre o link do painel, **assume** a conversa e atende no **inbox** do painel (ou direto no celular da loja); pode **devolver** o lead à IA. |
| **Time técnico** | Sobe a infraestrutura, faz deploy, roda testes e avaliações. |

**Analogia.** Pense numa loja física com uma **recepcionista muito treinada** e uma **calculadora que nunca erra**:

- a recepcionista (a IA) conversa, sorri, faz as perguntas certas e anota tudo numa **ficha** do cliente;
- quem **decide** preço, troca, parcela, desconto e em que "coluna" do quadro de vendas o cliente está **não é a recepcionista**: é a calculadora (o código do sistema, com testes). A recepcionista só pode pedir o resultado e repeti-lo;
- se o cliente fala com o vendedor direto, ou o vendedor assume a conversa pelo painel, a recepcionista **se cala** até receber a conversa de volta;
- o **painel** é o quadro de avisos da loja: mostra, em tempo real, quem está esperando, em que etapa está cada venda e o que foi dito.

Esta é a regra central do projeto (CLAUDE.md, regra 1): **o código decide, o LLM conversa**. Tudo o que envolve dinheiro, troca, parcelas, desconto, trava de qualificação ("só falo de preço depois de saber X, Y e Z") e etapa do kanban é função do domínio, com testes. O modelo de linguagem nunca calcula nem decide nada disso.

**O que existe hoje (resumo do que o sistema faz):**

- Atendimento pelo **WhatsApp** (via Evolution API) e pelo **chat web** do Simulador do painel (só com login; o chat público `/chat/<loja>` foi removido no M17); o canal Instagram tem adaptador pronto, mas **não está ligado** (seção 7 e 13).
- Entende **áudio** (transcreve) e **imagens** (lê o estado do aparelho do cliente) e pode responder em **voz**.
- **Estoque** vindo do banco da loja (importado por planilha) ou sincronizado do ERP **Mercado Phone**.
- **Conversas do jeito do atendente (spec 047)**: a Lista ordena pela última mensagem, separa o bloco "Precisa de você" (Nova, mensagens não vistas, sem vendedor), mostra o número no menu e no título da aba, toca um som e notifica quando uma conversa passa a precisar do login, e no celular a conversa aberta vira tela cheia.
- **Handoff** (passagem para o vendedor) com resumo, distribuição de leads por porcentagem e aviso no WhatsApp; opcionalmente exporta o cliente e o orçamento ao ERP.
- **Follow-up automático** para leads parados.
- **Painel** com kanban, inbox, onboarding guiado em trilha de etapas (três capítulos), simulador de cliente com barra de depuração (rastro, ficha, estado e custo), configurações e desempenho. Em Conversas, cada uma mostra o dia em que começou e há filtro de período (Todas, Hoje, 7 dias, 30 dias ou datas escolhidas), feito no navegador (spec 081).
- **Perfil de atendimento (voz da loja)**: a loja responde 9 perguntas (tom, emoji, ritmo, diferenciais, expressões, cumprimentos, despedidas, frases e se a IA acompanha o jeito de cada cliente, o "rapport"); o perfil **vale na hora** que o dono envia, com o aceite dele (as frases são responsabilidade da loja) guardado como prova junto com quem enviou, e cada mensagem da IA grava qual versão valia; a equipe só pode derrubar a versão em uso (spec 045). Só o estilo muda; preço, troca e parcelas continuam do código ([apps/perfil-atendimento.md](apps/perfil-atendimento.md)).
- **Liberação do agente**: loja nova nasce com a IA desligada; o dono preenche o onboarding e envia, a equipe libera pela tela **Lojas** do admin (ou pelo comando `scripts/liberar_loja.py`) e só então a IA atende clientes reais. O simulador do painel responde antes da liberação ([apps/onboarding.md](apps/onboarding.md)).
- **Admin geral da plataforma (M26)**: quem opera o produto tem um login **sem loja** (`usuarios.admin`, criado por `scripts/admin.py`). No painel ele escolhe uma loja no seletor, vê a faixa "Vendo como admin", consulta conversas e kanban só em leitura, altera configuração, perfil, estoque e simulador, e na tela **Lojas** cria loja, libera/suspende a IA, redefine senha e aprova ou recusa perfil em análise ([apps/auth.md](apps/auth.md), [apps/onboarding.md](apps/onboarding.md)).
- **Qualidade da IA (só admin)**: todo dia de madrugada o sistema confere, por código e sem custo, as conversas reais do dia anterior em 4 métricas (regras, ferramenta, fala fiel, eficiência); o admin geral vê o resultado na tela `/qualidade`, com trechos anonimizados ([apps/qualidade-ia.md](apps/qualidade-ia.md)).
- **Erros apontados e regras da equipe (M43)**: em Conversas e no Simulador, a loja marca uma resposta da IA como errada e escreve a certa; a equipe EquAItor vê a fila (texto anonimizado) no admin, decide (vira regra, não é erro, já resolvido) com uma nota que a loja lê e, quando vira regra, escreve o texto que a IA **daquela loja** passa a seguir a partir da próxima mensagem. A IA não aprende sozinha. Nas duas telas de erros, **Ver conversa** abre a conversa na mensagem apontada ([apps/apontamentos.md](apps/apontamentos.md)).
- **Horário de atendimento da IA (M44)**: em Ajustes, a loja escolhe se a IA atende 24h (o padrão) ou só em faixas por dia da semana. Fora do horário a IA não responde; o vendedor recebe **um aviso por período fechado** (sem transferir a conversa) e, quando o horário abre, a IA retoma sozinha as conversas que ficaram sem resposta (até 72 horas), começando com um pedido de desculpa curto. O Simulador ignora o horário ([apps/horario-ia.md](apps/horario-ia.md)).
- **Horário da loja e ganho fora do horário (spec 053)**: o expediente da loja deixou de ser um texto livre e virou uma **grade de 7 dias** (aberto ou fechado, hora de abrir e fechar) mais uma observação ("Feriados: fechado"), editada em Ajustes e na etapa Dados da loja do onboarding; o texto antigo foi convertido sozinho quando deu para entender. Com a grade, a IA diz o horário em frase legível (FAQ, prompt e mensagem de fechamento), e o Desempenho ganhou, no topo, a faixa **"Enquanto sua loja estava fechada"**: quantas conversas a IA atendeu com a loja fechada, quantas viraram venda e quanto o cliente esperou ([apps/config-loja.md](apps/config-loja.md), [apps/painel-api.md](apps/painel-api.md), [desempenho.md](desempenho.md)).
- **Proteção e backup (M37)**: o login do painel pede uma verificação de "você é uma pessoa" (Turnstile da Cloudflare), a Cloudflare pode ficar na frente do servidor (escondendo a porta de entrada e deixando só ela falar com a VPS) e **todo dia, às 3h**, o banco e as mídias vão para um cofre na nuvem (R2), **criptografados antes de sair**, com aviso por e-mail se o backup falhar. Tudo isso é ligado pelo dono, passo a passo, em [deploy-vps.md](deploy-vps.md) (seção 8).
- **Multi-loja**: tudo é separado por loja; cada login enxerga só a sua.

---

## 2. Stack tecnológico

Versões: o `backend/pyproject.toml` declara limites mínimos (`>=`); a coluna "versão" mostra o declarado e, entre parênteses, o resolvido em `backend/uv.lock` (o que de fato roda). No frontend, as versões vêm de `frontend/package.json`.

| Camada | Tecnologia | Versão | Por quê |
|---|---|---|---|
| Linguagem do backend | Python | 3.12 (`backend/.python-version`; `requires-python >=3.12`) | Ecossistema de IA; async nativo. O 3.12 está fixado porque o CI já usou 3.14 e o OpenAPI gerado mudava (context.md §10, 2026-11-20). |
| Gerenciador de pacotes | uv | (não fixado; CI usa `astral-sh/setup-uv@v6`) | Instalação rápida e reprodutível (`uv.lock`, `uv sync --frozen` no CI). |
| API HTTP | FastAPI + Uvicorn | `>=0.165.0` (0.165.0) / `>=0.54.0` (0.54.0) | Async para webhooks e LLM, OpenAPI automático (gera o cliente TypeScript do painel). |
| Validação | Pydantic v2 + pydantic-settings | `>=2` (2.14.4) / `>=2.16.3` | Esquemas de entrada/saída e leitura de configuração do ambiente (`.env`). |
| Banco de dados | PostgreSQL | 16 (imagem `postgres:16`) | Multi-loja, transações, JSONB (ficha e eventos). |
| ORM / migrações | SQLAlchemy async + asyncpg + Alembic | `>=2` (2.1.9) / `>=0.32.0` / `>=1.20.1` | Acesso assíncrono; 33 migrations em `backend/migrations/versions/`. |
| Fila e agendamento | Redis + arq | Redis 7 (`redis:7`); `redis>=5.2,<6` (5.3.1); `arq>=0.28.0` | Debounce por conversa, trava distribuída, crons, escala com mais workers. `redis<6` porque o arq 0.28 exige. |
| Cache/sessão/pub-sub | Redis | idem | Sessões de login, limite de tentativas, ecos do WhatsApp, contador de descartes e **barramento de eventos** (pub/sub) entre API e worker. |
| LLM (conversa) | Anthropic SDK (padrão) ou OpenAI via `httpx` | `anthropic>=2.11.0` (2.11.0); modelos `claude-sonnet-5-5` (principal) e `claude-haiku-5-5` (reserva) | Tool use, visão, prompt caching e fallback de modelo. Provedor e modelos trocáveis por env (`LLM_PROVIDER`, `LLM_MODEL`). |
| Áudio (STT/TTS) | OpenAI (`gpt-4o-mini-transcribe`, `gpt-4o-mini-tts`) via `httpx` | `httpx>=0.28.1` (0.28.1) | Bom em pt-BR e barato; sem SDK extra. Chave opcional: sem ela o agente pede texto e responde em texto. |
| WhatsApp | Evolution API (Docker) | imagem `evoapicloud/evolution-api:v2.3.7` (`EVOLUTION_IMAGE`) | Grátis, conexão por QR, `fromMe` para pausar a IA. Risco: API não oficial (ver [whatsapp-oficial.md](whatsapp-oficial.md)). |
| ERP | Mercado Phone via MCP (JSON-RPC sobre HTTP) | cliente próprio (`httpx`) | ERP real do lojista; o backend fala direto, com allowlist de ferramentas. |
| Senhas / planilhas | argon2-cffi, openpyxl, python-multipart | `>=25.1.0` / `>=3.1.5` / `>=0.0.34` | Hash argon2id; importar/gerar `.xlsx`; upload de arquivos. |
| Segredos por loja | cryptography (Fernet) | `>=51.0.1` | Cifra a chave do Mercado Phone de cada loja no banco (M36); a chave mestra fica no `.env`. |
| Qualidade (backend) | pytest, pytest-asyncio, pytest-xdist (bateria rápida em paralelo), hypothesis, respx, ruff, mypy (strict), import-linter | pytest 9.2.0, ruff 0.17.6, mypy 2.4.1, import-linter 2.17 | TDD, tipos estritos e verificação automática das camadas. |
| Painel (frontend) | Next.js (App Router) + React + TypeScript | Next `16.4.6`, React `19.3.0`, TypeScript `^5` | Produtividade e SSR/rotas; Node 24 no CI. |
| Estilo / design system | Tailwind CSS 4 + shadcn/ui (base-nova) + `@base-ui/react` + `class-variance-authority` + `lucide-react` | Tailwind `4.3.3` | Tokens em CSS variables; componentes em `frontend/src/components/ui`. Fonte da verdade visual e guia da marca EquAItor (nome do painel, logo, paleta, tipografia Axiforma/Geist Mono, tema claro/escuro): [DESIGN.md](../DESIGN.md). |
| Dados no painel | `openapi-fetch` + `openapi-typescript` | `^0.17.0` / `^7.13.0` | Cliente tipado gerado do OpenAPI do backend (contrato único). |
| Gráficos / arrastar | recharts, @dnd-kit/core, sonner | `^3.8.0` / `^6.3.1` / `^2.0.8` | Painel de desempenho, kanban com arrastar-e-soltar, avisos (toast). |
| Testes (frontend) | Vitest + Testing Library + jsdom | vitest `^5.1.1` | Testes por comportamento. |
| ERP simulado | FastAPI separado (`services/erp-mock`) | fastapi `>=0.165.0`, uvicorn `>=0.30` | ERP de brinquedo (auth, paginação, nomes sujos, latência e falhas) para testar sem o ERP real. |
| Infra local | Docker Compose | Postgres 16, Redis 7, Evolution | Sobe tudo com `bash infra/dev.sh up` (no Windows, o desenvolvimento inteiro roda dentro do WSL, no disco do próprio WSL). |
| Produção | VPS Ubuntu + Caddy + systemd + Docker (só para Postgres/Redis/Evolution); Cloudflare opcional na frente (proxy, Turnstile) e R2 para o backup | ver [deploy-vps.md](deploy-vps.md) | Um domínio só: painel em `/`, API em `/api`. |
| Carga | k6 | (imagem `grafana/k6`) | Teste de carga sem custo (LLM simulado). |
| CI e CD | GitHub Actions | `actions/checkout@v4`, `setup-node@v4` (Node 24) | CI (só em `push`): job `mudancas` + backend, frontend, erp-mock, infra filtrados por pasta. CD (`cd.yml`): deploy só pelo botão manual (o merge na `main` não publica). `prova.yml`: confere a seção `## Prova` do PR ([apps/fluxo-dev.md](apps/fluxo-dev.md)). |

Observação: o context.md §5 cita TanStack Query, mas o painel **não** o usa (decisão de 2026-11-20: hooks por feature com o cliente tipado). Não há `@tanstack/*` no `package.json`.

---

## 3. Estrutura de pastas

```text
PS Power/                      raiz do repositório (aninhado em outro repo git: ver CLAUDE.md §2.2)
├── CLAUDE.md                  regras inegociáveis, fluxo de milestone, comandos, convenções
├── context.md                 fonte da verdade do plano, regras de negócio, decisões e status
├── DESIGN.md                  fonte da verdade visual do painel e guia da marca EquAItor
├── README.md                  apresentação do projeto
├── .env.example               modelo de variáveis de ambiente (o .env real nunca é commitado)
├── backend/                   API + worker + domínio (Python)
├── frontend/                  painel web e chat do cliente (Next.js)
├── services/erp-mock/         ERP simulado (FastAPI independente, com seu próprio pyproject/uv.lock)
├── infra/                     docker-compose, dev.sh, smoke.sh, k6/, prod/ (Caddy, systemd, receptor e deploy remoto)
├── docs/                      documentação (esta; guias temáticos; specs/ das tasks)
├── .claude/                   skills, agentes e travas do Claude Code (fluxo de desenvolvimento)
└── .github/workflows/         ci.yml (CI), cd.yml (deploy pelo botão manual) e prova.yml (prova do PR)
```

### 3.1 Raiz e módulos fora do `backend/app`

| Pasta | Papel | Doc |
|---|---|---|
| `backend/` | Todo o servidor: `app/` (código), `migrations/` (Alembic, 33 versões), `tests/`, `evals/` (avaliação da IA), `scripts/` (utilitários de linha de comando), `pyproject.toml`, `uv.lock`, `.python-version`. | [apps/nucleo-backend.md](apps/nucleo-backend.md) |
| `backend/evals/` | O eval de passo (`evals/passo/`, `python -m evals.passo`; a curadoria dos casos e do juiz pela tela do admin está em [apps/curadoria-eval.md](apps/curadoria-eval.md)): 82 casos de "próximo turno" com histórico congelado, juiz e fumaça de 5 conversas, que mede a qualidade/custo do agente (modo `fake` no CI; `real` é pago, só no CD e na rodada pedida na tela "Eval da IA"; o teste automático do perfil saiu na spec 045). | [apps/agente.md](apps/agente.md) |
| `backend/scripts/` | `backup_retencao.py` (retenção dos backups no R2, chamado pelo `infra/prod/backup.sh`), `conversar.py` (conversa pelo terminal), `custos.py`, `criar_loja.py`, `redefinir_senha.py`, `liberar_loja.py`, `cadastro_erp.py` (regras e fila de pendentes do cadastro do ERP de uma loja), `admin.py`, `qualidade.py`, `popular_metricas_demo.py`, `exportar_openapi.py`, `gerar_modelos_xlsx.py`, `mercadophone_smoke.py`, `amostrar_fila.py`, `analisar_carga.py`, `checar_contagem.py`. | cada módulo cita os seus |
| `frontend/` | Painel Next.js: `src/app/` (rotas), `src/features/` (telas por funcionalidade), `src/components/` (`ui/` = design system, `layout/`), `src/lib/` (cliente da API, sessão, helpers), `src/styles/tokens.css` (tokens). | [apps/frontend.md](apps/frontend.md) |
| `services/erp-mock/` | ERP simulado; contrato HTTP no seu `README.md`. | [apps/erp-mock.md](apps/erp-mock.md) |
| `infra/` | `docker-compose.yml` (Postgres dev e teste, Redis, Evolution + banco/redis próprios, erp-mock), `dev.sh`, `smoke.sh`, `k6/`, `prod/` (Caddyfile, 3 unidades systemd, `receber-deploy.sh`, `deploy-remoto.sh`, override de compose, `backup.sh`, `restaurar.sh`, `cloudflare-ips.sh` e os timers do backup e dos IPs da Cloudflare). | [apps/infra.md](apps/infra.md) |
| `docs/` | Esta documentação, guias temáticos ([audio](audio.md), [black-friday](black-friday.md), [custos](custos.md), [deploy-vps](deploy-vps.md), [desempenho](desempenho.md), [instagram](instagram.md), [mercadophone](mercadophone.md), [roteiro-demo](roteiro-demo.md), [whatsapp-oficial](whatsapp-oficial.md)), `specs/` e `modelos/`. | [index.md](index.md) |

### 3.2 `backend/app` por camada

```text
backend/app/
├── main.py                       cria o FastAPI, CORS, handlers de erro, OpenAPI e inclui os routers
├── domain/                       REGRAS PURAS (sem IO, sem importar o resto do projeto)
├── application/                  CASOS DE USO + PORTAS (Protocol); só importa domain
│   ├── agente/                   orquestrador da conversa, ferramentas do LLM, prompt, estado, ficha
│   ├── auth/                     login, sessão, troca de senha, admin geral (casos de uso e portas)
│   ├── config/                   casos de uso da configuração da loja (perfil, preço, taxas, troca, estoque, vendedores, ERP)
│   ├── importacao/               importação/validação de planilhas
│   ├── onboarding/               onboarding guiado, liberação do agente e a trava `GuardaLiberacao`
│   ├── perfil_atendimento/       perfil de atendimento da loja: casos de uso (dono, leitura, equipe) e portas
│   ├── qualidade/                análise diária da qualidade da IA (`AnalisarDia`) e consulta do admin (`ConsultarQualidade`)
│   ├── painel/                   casos de uso do kanban/inbox, eventos do painel, publicador
│   └── simulador/                depuração do Simulador (resumo do rastro, `ConsultarDepuracao`)
├── adapters/
│   ├── inbound/                  entradas: HTTP (FastAPI), webhooks
│   │   ├── http/                 routers e schemas de cada área + SSE, erros, OpenAPI
│   │   ├── evolution/            normaliza o payload do webhook da Evolution
│   │   ├── instagram/            normaliza o webhook da Meta e verifica assinatura (NÃO ligado a rota)
│   │   └── health.py             GET /health
│   └── outbound/                 saídas: tudo que fala com o mundo
│       ├── db/                   repositórios SQLAlchemy, models, sessão
│       ├── llm/                  Anthropic, OpenAI, FakeLLM, LLM simulado (carga)
│       ├── canal/                webchat, Evolution (WhatsApp), Instagram (pronto, não ligado), registro de ecos
│       ├── audio/                STT/TTS OpenAI e fakes
│       ├── estoque/              estoque do banco, planilha, memória, ERP simulado
│       ├── mercadophone/         cliente MCP, fonte de estoque, pedido, conferência, vendedores
│       ├── planilhas/            leitura/geração de xlsx
│       ├── midia/                armazenamento em disco
│       ├── auth/                 hasher argon2, sessões e limite de login no Redis, usuários
│       ├── cripto/               cofre Fernet das chaves por loja (M36)
│       └── barramento/           pub/sub (Redis e memória) e publicador do painel
└── infra/                        COMPOSIÇÃO e configuração (pode importar tudo)
    ├── settings.py               variáveis de ambiente
    ├── composicao.py             monta os casos de uso reais (SQL + LLM + canais)
    ├── dependencias.py           injeção do FastAPI (sessão, autenticação, casos de uso)
    ├── fila.py                   agendador arq, trava Redis, contador de descartes
    ├── worker.py                 WorkerSettings do arq (job e crons)
    ├── llm.py                    fábrica do LLMPort a partir das settings
    ├── mercadophone.py           fábrica de clientes do ERP por loja (chave de cada loja, cache e cofre)
    ├── relogio.py                relógios reais
    ├── seed.py + seed_data/      loja demo
    └── ...
```

Detalhe por módulo: [domínio](apps/dominio.md), [agente](apps/agente.md), [canais](apps/canais.md), [atendimento e handoff](apps/atendimento-handoff.md), [estoque e ERP](apps/estoque-erp.md), [configuração da loja](apps/config-loja.md), [autenticação](apps/auth.md), [API do painel](apps/painel-api.md), [núcleo do backend](apps/nucleo-backend.md).

---

## 4. Camadas e regra de dependência

A arquitetura é **Clean Architecture / Ports & Adapters**. A ideia em linguagem simples: as **regras do negócio** ficam no centro e não sabem nada do mundo externo (banco, internet, framework). O mundo externo se "pluga" no centro por **tomadas padronizadas** (as portas, em Python `typing.Protocol`).

```mermaid
graph LR
    subgraph Fora["Mundo externo"]
        HTTP["HTTP / webhooks"]
        DB[("Postgres")]
        RD[("Redis")]
        LLMX["LLM Anthropic ou OpenAI"]
        EVO["Evolution API"]
        ERPX["ERP Mercado Phone"]
    end
    subgraph AI["adapters e infra"]
        IN["adapters/inbound"]
        OUT["adapters/outbound"]
        INFRA["infra: composicao, dependencias, worker"]
    end
    APP["application: casos de uso + portas"]
    DOM["domain: regras puras"]
    HTTP --> IN --> APP
    APP --> DOM
    OUT -. "implementa as portas" .-> APP
    OUT --> DB
    OUT --> RD
    OUT --> LLMX
    OUT --> EVO
    OUT --> ERPX
    INFRA -- "monta e injeta" --> IN
    INFRA -- "monta e injeta" --> OUT
    INFRA --> APP
```

### Regra de dependência

| Camada | Pode importar | Não pode importar | Faz IO? |
|---|---|---|---|
| `app.domain` | só a biblioteca padrão | `application`, `adapters`, `infra` | Não |
| `app.application` | `domain` | `adapters`, `infra`; e bibliotecas de infraestrutura | Não (só define portas) |
| `app.adapters` | `application`, `domain` (implementa as portas) | (sem restrição formal entre si) | Sim |
| `app.infra` | tudo (é a "raiz de composição") | (sem restrição) | Sim |

### Contratos do import-linter

Declarados em `backend/pyproject.toml` (`[tool.importlinter]`, `root_package = "app"`, `include_external_packages = true`) e executados por `uv run lint-imports` no CI (job Backend). Se um contrato for violado, o build quebra.

| # | Nome do contrato | Tipo | Origem | Proibido importar |
|---|---|---|---|---|
| 1 | domain nao importa application, adapters nem infra | forbidden | `app.domain` | `app.application`, `app.adapters`, `app.infra` |
| 2 | application nao importa adapters nem infra | forbidden | `app.application` | `app.adapters`, `app.infra` |
| 3 | domain e application nao importam bibliotecas de infraestrutura | forbidden | `app.domain`, `app.application` | `openpyxl`, `sqlalchemy`, `httpx`, `fastapi`, `anthropic`, `redis`, `arq`, `argon2` |

Lacunas conhecidas (ver seção 13): o linter **não** proíbe `adapters` de importar `infra` nem `inbound` de importar `outbound`. De fato, os routers em `adapters/inbound/http/*.py` importam `app.infra.dependencias` e `app.infra.settings` (injeção do FastAPI), e `infra/dependencias.py` importa dezenas de adaptadores. É uma dependência circular de camadas "externas" aceita pelo projeto; o contrato só protege o miolo.

### Composição (`backend/app/infra/composicao.py`)

É o único lugar onde as peças concretas se encontram. Cada função `montar_*` recebe uma sessão do banco e devolve um caso de uso pronto; cada `criar_*` cria o que tem ciclo de vida de processo (LLM, canais, gateway). A API e o worker usam as mesmas funções.

| Função | Monta |
|---|---|
| `montar_processar_conversa` / `criar_processador` | O `ProcessarConversa` real: repositórios SQL, `LLMPort`, `CatalogoFerramentas`, canais (`webchat` + `whatsapp`), estoque, handoff, STT/TTS, descartes no Redis. `criar_processador` devolve `processar(conversa_id)` com **uma sessão nova por job**. |
| `montar_estoque_do_agente` | Cadeia do estoque: `EstoqueConferidoAoVivo` (por fora) → `EstoqueResiliente` (cache de 60 s) → `PlanilhaAdapter(FonteEstoqueLocalSql)` (banco). |
| `montar_casos_config` | `CasosDeUsoConfig` (perfil, preço, taxas, troca, estoque, mapeamento SKU, vendedores) sobre uma sessão. |
| `montar_casos_handoff`, `montar_gancho_handoff`, `criar_gancho_handoff`, `montar_aviso_handoff`, `montar_exportar_handoff_erp` | Handoff, aviso ao vendedor (sessão própria) e exportação ao ERP; nessa ordem, em `GanchosHandoff`. |
| `montar_casos_painel` | Casos de uso do kanban/inbox com `WebChatAdapter` (+ WhatsApp quando passado). |
| `criar_processador` (leitor de perfil) | Injeta no `ProcessarConversa` o `LeitorPerfilAtivoPorFabrica` (perfil de atendimento lido a cada turno, em sessão curta). `get_casos_perfil_dono` (em `dependencias.py`) monta o caso de uso do dono (sem fila nem testador desde a spec 045). O mesmo leitor vai ao `Vigia`, ao `EnviarFollowups`/`RedatorFollowupLLM` e ao `RetornarIA` (`perfis_ativos`), que gravam a versão do perfil na saída. |
| `criar_processador`, `criar_followups`, `ganchos/retorno_ia.criar_cron` (leitor de regras) | Montam o `LeitorRegrasEquipePorFabrica` e o passam ao `ProcessarConversa`, ao `RedatorFollowupLLM` e à retomada do retorno da IA (`regras=`). `get_casos_apontamentos_loja`, `get_casos_apontamentos_admin` e `get_casos_regras_equipe` (em `dependencias.py`) montam os casos de uso das rotas. |
| `montar_guarda`, `montar_casos_onboarding` | `GuardaLiberacao` (situação da loja em SQL + sessões do simulador no Redis), injetada no processador da conversa, no follow-up e no vigia; casos de uso do onboarding. |
| `criar_agendador`, `PREFIXO_FILA` | `AgendadorArq` (API e worker usam o mesmo prefixo de chaves e a mesma janela). |
| `criar_gateway_whatsapp`, `criar_canal_whatsapp`, `_criar_canais` | Cliente da Evolution e canais. |
| `criar_transcritor`, `criar_resposta_em_audio` | STT (sempre) e TTS (só se houver `OPENAI_API_KEY`). |
| `montar_enviar_followups`, `criar_followups` | Rodada do follow-up automático (usada pelo cron). |
| `ganchos/retorno_ia.criar_cron` (usa `montar_casos_config`, `montar_casos_handoff`, `criar_gancho_handoff`, `criar_agendador`, `montar_guarda`) | Executor do cron `retorno_ia`: uma sessão nova por conversa candidata. |
| `criar_recuperacao_turno`, `criar_varredura_sem_resposta` | `RecuperarTurno` (dados no Postgres e, na 2ª falha, a passagem ao vendedor com a frase fixa) e o executor do cron `varredura_sem_resposta` (leitura SQL, guarda de liberação, agendador e trava do Redis) (spec 031). |
| `montar_sincronizar_estoque_erp`, `criar_sincronizador_erp` | Sincronização do estoque do ERP (usada pelo cron); com `fontes_taxas` (spec 038) ela também monta `SincronizarTaxasErp`, que roda depois do estoque de cada loja. |
| `criar_pedido_erp`, `criar_provedor_cliente_erp` | Pedido e provedor do cliente do Mercado Phone **da loja** (chave dela, lida do banco a cada uso; `None` sem chave). |
| `hoje_brasil` | Data de hoje em UTC-3 (sem depender de tzdata). |

---

## 5. Mapa dos módulos

```mermaid
graph TD
    subgraph Clientes["Quem fala com o sistema"]
        CLI["Cliente final"]
        VEN["Vendedor"]
        DONO["Dono da loja"]
    end

    subgraph Front["Frontend (Next.js)"]
        FE["Painel e chat do Simulador<br/>docs/apps/frontend.md"]
    end

    subgraph Back["Backend (Python)"]
        CAN["Canais<br/>docs/apps/canais.md"]
        AUTH["Autenticação<br/>docs/apps/auth.md"]
        ONB["Onboarding e liberação<br/>docs/apps/onboarding.md"]
        PER["Perfil de atendimento<br/>docs/apps/perfil-atendimento.md"]
        QUA["Qualidade da IA (admin)<br/>docs/apps/qualidade-ia.md"]
        APO["Erros apontados e regras<br/>docs/apps/apontamentos.md"]
        HOR["Horario de atendimento da IA<br/>docs/apps/horario-ia.md"]
        SIM["Simulador e depuração<br/>docs/apps/simulador.md"]
        PAI["API do painel e métricas<br/>docs/apps/painel-api.md"]
        CFG["Configuração da loja<br/>docs/apps/config-loja.md"]
        AGE["Agente (IA)<br/>docs/apps/agente.md"]
        ATD["Atendimento e handoff<br/>docs/apps/atendimento-handoff.md"]
        EST["Estoque e ERP<br/>docs/apps/estoque-erp.md"]
        CAD["Cadastro do ERP por loja<br/>docs/apps/cadastro-erp.md"]
        DOM["Domínio (regras puras)<br/>docs/apps/dominio.md"]
        NUC["Núcleo: main, infra, banco, worker<br/>docs/apps/nucleo-backend.md"]
    end

    subgraph Ext["Serviços e infraestrutura"]
        INF["Infra local e produção<br/>docs/apps/infra.md"]
        MOCK["ERP simulado<br/>docs/apps/erp-mock.md"]
        DBX[("Postgres")]
        RDX[("Redis")]
    end

    CLI --> CAN
    VEN --> FE
    DONO --> FE
    FE --> AUTH
    FE --> ONB
    FE --> PER
    FE -->|"so admin"| QUA
    QUA --> AUTH
    QUA --> DOM
    QUA --> NUC
    FE --> APO
    APO --> AUTH
    APO --> DOM
    APO --> NUC
    AGE -->|"regras da equipe"| APO
    FE --> HOR
    HOR --> ONB
    HOR --> DOM
    HOR --> NUC
    AGE -->|"fora do horario: cala e avisa"| HOR
    PER --> NUC
    PER --> DOM
    AGE -->|"perfil vigente"| PER
    ONB --> PER
    FE --> SIM
    FE --> PAI
    SIM --> PAI
    SIM --> ONB
    ONB --> CFG
    AGE -->|"GuardaLiberacao"| ONB
    ONB --> NUC
    FE --> CFG
    FE --> CAD
    CAN --> NUC
    AGE --> DOM
    AGE --> EST
    AGE --> ATD
    AGE --> CAN
    ATD --> CAN
    PAI --> ATD
    CFG --> EST
    EST --> CAD
    EST --> MOCK
    NUC --> DBX
    NUC --> RDX
    INF --> NUC
```

Links diretos para cada documento de módulo:

| Módulo | Documento | Escopo (resumo) |
|---|---|---|
| Domínio | [apps/dominio.md](apps/dominio.md) | `backend/app/domain/`: dinheiro, troca, pagamento, desconto, ficha, kanban, distribuição, follow-up, métricas, checagens da qualidade da IA |
| Agente | [apps/agente.md](apps/agente.md) | `application/agente/`, `application/llm.py`, adaptadores de LLM, `evals/`, scripts de conversa e custos |
| Canais | [apps/canais.md](apps/canais.md) | Webchat, WhatsApp (Evolution), Instagram, mídia e áudio |
| Atendimento e handoff | [apps/atendimento-handoff.md](apps/atendimento-handoff.md) | Handoff, distribuição de leads, aviso ao vendedor, follow-up, agendamento |
| Estoque e ERP | [apps/estoque-erp.md](apps/estoque-erp.md) | Estoque, sincronização e conferência no Mercado Phone, importação de planilhas |
| Cadastro do ERP por loja | [apps/cadastro-erp.md](apps/cadastro-erp.md) | Regras de cada loja para traduzir o cadastro do ERP (aparelho, pendente ou descarte), fila de pendentes, sugestão da IA com teto diário, alertas calculados o comando `scripts/cadastro_erp.py` e, desde a spec 049, as rotas `/lojas/{id}/cadastro-erp` e as telas do menu "Estoque" (Pendentes, Regras e Importados, mais a faixa de alerta); tabelas `cadastro_erp_*` (migration 0029) |
| Configuração da loja | [apps/config-loja.md](apps/config-loja.md) | Perfil, preço, taxas, troca, pagamento, vendedores |
| Onboarding e liberação | [apps/onboarding.md](apps/onboarding.md) | Onboarding em abas, situação do agente por loja, trava da IA, simulador autenticado, comando `liberar_loja` |
| Perfil de atendimento | [apps/perfil-atendimento.md](apps/perfil-atendimento.md) | Voz da loja por cima do método da Power: formulário com rapport e aceite, perfil que vale na hora, versão do perfil em cada mensagem da IA, estilo do turno, comando `perfil_atendimento` para a equipe (ver, derrubar, provar) |
| Qualidade da IA | [apps/qualidade-ia.md](apps/qualidade-ia.md) | Boletim diário da IA nas conversas reais (4 métricas por código, sem LLM), API `/admin/qualidade`, tela `/qualidade` só para o admin geral |
| Curadoria do eval | [apps/curadoria-eval.md](apps/curadoria-eval.md) | Tela "Eval da IA" só para o admin geral: rodada do eval de passo no worker (US$ 1,00, 3 por dia), Concordo/Discordo no juiz, decisão do caso, golden dataset pronto, export aplicado por `evals.passo.curadoria aplicar`; API `/admin/eval`, tabelas `eval_*` (migration 0026) |
| Erros apontados | [apps/apontamentos.md](apps/apontamentos.md) | Apontamentos da loja, fila e decisão do admin, regras da equipe por loja (entram no prompt da loja), telas `/erros-apontados` e `/apontamentos` |
| Horário da IA | [apps/horario-ia.md](apps/horario-ia.md) | Horário de atendimento da IA (tabela `horario_ia`, rota `config/horario-ia`), IA calada fora do horário pela `GuardaLiberacao`, aviso ao vendedor e cron de retomada na abertura, painel em Ajustes (bloco da grade, spec 041) |
| Simulador | [apps/simulador.md](apps/simulador.md) | Chat do Simulador e barra de depuração (rota de depuração, resumo de custo, painel) |
| Autenticação | [apps/auth.md](apps/auth.md) | Login, sessão, limite de tentativas, admin geral sem loja (`admin_autorizada`, `loja_autorizada_admin_altera`, `domain/acesso.py`), scripts de conta e de admin |
| API do painel | [apps/painel-api.md](apps/painel-api.md) | Kanban/inbox, métricas, SSE, OpenAPI, tratamento de erros |
| Núcleo do backend | [apps/nucleo-backend.md](apps/nucleo-backend.md) | `main.py`, `infra/`, repositórios SQL, migrations, health |
| Frontend | [apps/frontend.md](apps/frontend.md) | Next.js, features, design system |
| Infra | [apps/infra.md](apps/infra.md) | Compose, dev.sh, k6, produção, CI |
| ERP simulado | [apps/erp-mock.md](apps/erp-mock.md) | `services/erp-mock/` |

---

## 6. Dependência entre módulos: quem chama quem

### 6.1 Diagrama

```mermaid
graph LR
    FE["frontend"] -->|"HTTP + cookie de sessão; SSE"| PAI["painel-api"]
    FE -->|"HTTP"| AUTH["auth"]
    FE -->|"HTTP /admin/qualidade (so admin)"| QUA["qualidade-ia"]
    FE -->|"HTTP /admin/lojas (so admin)"| AUTH
    QUA -->|"admin_autorizada"| AUTH
    QUA -->|"checagens puras"| DOM
    NUC -->|"cron analisar_qualidade: 04h de Brasilia"| QUA
    QUA -->|"le rastro_turno, grava qualidade_*"| NUC
    FE -->|"HTTP /admin/eval (so admin)"| CUR["curadoria-eval"]
    CUR -->|"admin_autorizada"| AUTH
    CUR -->|"regras puras"| DOM
    CUR -->|"job executar_rodada_eval (depois do commit)"| NUC
    NUC -->|"worker roda o eval de passo com a LLM real"| AGE
    FE -->|"HTTP /lojas/id/apontamentos e /admin/apontamentos"| APO["apontamentos"]
    APO -->|"loja_autorizada e admin_autorizada"| AUTH
    APO -->|"anonimizar e validacoes puras"| DOM
    AGE -->|"LeitorRegrasEquipe (a cada turno)"| APO
    FE -->|"HTTP: onboarding e simulador"| ONB["onboarding"]
    ONB -->|"checklist"| CFG
    FE -->|"HTTP JSON: perfil de atendimento"| PER["perfil-atendimento"]
    AGE -->|"LeitorPerfilAtivo (a cada turno)"| PER
    ONB -->|"ConsultaPerfilAtendimento"| PER
    ONB --> NUC
    AGE -->|"GuardaLiberacao"| ONB
    ATD -->|"loja_liberada"| ONB
    FE -->|"HTTP"| CFG["config-loja"]
    FE -->|"HTTP /lojas/id/cadastro-erp: fila, regras, importados e alertas"| CAD
    FE -->|"HTTP + cookie: chat do Simulador"| CAN["canais"]
    FE -->|"HTTP: depuracao"| SIM["simulador"]
    SIM -->|"detalhe e rastro"| PAI
    SIM -->|"e_simulador"| ONB
    EVO["Evolution API"] -->|"webhook com token"| CAN
    CAN -->|"ReceberMensagem: grava e agenda"| NUC["nucleo-backend: fila Redis e banco"]
    NUC -->|"arq executa o job"| AGE["agente"]
    AGE -->|"regras de preço, troca, kanban"| DOM["dominio"]
    AGE -->|"consulta estoque"| EST["estoque-erp"]
    EST -->|"traduz cada item pelas regras da loja; grava fila e vistos"| CAD["cadastro-erp"]
    CAD -->|"traduzir, validar, alertas (puros)"| DOM
    NUC -->|"cron sugerir_cadastro_erp: IA barata sugere os pendentes"| CAD
    AGE -->|"envia resposta"| CAN
    AGE -->|"chamar_vendedor, avisar_sem_transferir"| ATD["atendimento-handoff"]
    NUC -->|"cron retorno_ia: a IA volta se o vendedor nao responde"| ATD
    NUC -->|"cron varredura_sem_resposta: mensagem sem resposta, tenta de novo ou vendedor"| ATD
    NUC -->|"cron retomada_horario: na abertura, a IA responde o que calou fora do horario"| AGE
    NUC -->|"cron lembrete_visita: lembrete da visita a loja, texto fixo"| ATD
    ATD -->|"agenda a resposta pendente"| NUC
    ATD -->|"avisa vendedor"| CAN
    ATD -->|"exporta lead"| EST
    PAI -->|"assumir, devolver, enviar mensagem"| ATD
    PAI -->|"envia pelo canal"| CAN
    CFG -->|"importa e sincroniza"| EST
    CFG --> DOM
    EST -->|"HTTP/MCP"| ERP["Mercado Phone"]
    AUTH --> NUC
    PAI --> NUC
    CFG --> NUC
```

### 6.2 Tabela

| Quem chama | Chama | Como | Para quê |
|---|---|---|---|
| frontend (painel) | painel-api | HTTP `/lojas/{id}/...` + SSE `/lojas/{id}/eventos` | Kanban, inbox, assumir/devolver (quem atende vem do login), enviar mensagem, métricas; o vendedor só vê as conversas dele e o SSE dele é filtrado; a conversa do Simulador (canal `webchat`) não aparece em nenhuma lista nem no SSE |
| frontend (gerente) | auth | HTTP `/lojas/{id}/acessos` | Ajustes > Equipe e acessos: dar login a vendedor ou gerente (senha provisória mostrada uma vez), redefinir senha, tirar acesso ([apps/auth.md](apps/auth.md)) |
| frontend | auth | HTTP `/auth/*` | Login, logout, quem sou eu (traz `situacao_agente`), trocar senha |
| frontend (admin) | qualidade-ia | HTTP `/admin/qualidade/*` e `GET /admin/lojas` (cookie; 401 sem sessão, 403 sem `usuarios.admin` ativo) | Tela "Qualidade da IA": resumo, série, violações e "não é erro" |
| frontend (admin) | auth / onboarding | HTTP `/admin/lojas` e `/admin/lojas/{id}/...` (criar loja, liberar, suspender, redefinir senha, ver e derrubar o perfil em uso) | Tela "Lojas" e seletor de loja; as mesmas regras dos comandos da VPS ([apps/auth.md](apps/auth.md), [apps/onboarding.md](apps/onboarding.md)) |
| frontend (admin) | painel-api e demais routers de loja | HTTP `/lojas/{id}/...` com a sessão sem loja do admin | Admin olha qualquer loja (GET) e altera só o liberado (`loja_autorizada_admin_altera`); conversas, kanban e métricas só leitura (o WhatsApp da loja ele conecta e desvincula, spec 051) |
| frontend (admin) | curadoria-eval | HTTP `/admin/eval/*` (403 sem `usuarios.admin` ativo) | Tela "Eval da IA": rodar o eval, marcar Concordo/Discordo, decidir o caso, exportar a curadoria |
| curadoria-eval | núcleo (worker) | job arq `executar_rodada_eval` (enfileirado depois do commit; `timeout` 3600 s, `max_tries=1`) e `MarcarInterrompidas` na subida do worker | Rodar o eval de passo fora da requisição e encerrar rodada `rodando` ("interrompida") ou `na_fila` há mais de 10 min ("perdida na fila"; `PedirRodada` também limpa) |
| curadoria-eval | agente / evals | `ExecutorEvalPasso` (`infra/eval_rodada.py`) chama `evals.passo.runner.rodar_rodada` com a LLM real; **o worker importa `evals`** (importação tardia) | Rodar os casos de passo (sem os arquivados) e a fumaça, gravando cada item no banco |
| qualidade-ia | auth | `admin_autorizada` → `ConferirAdmin` (banco a cada requisição) | Só o admin lê a qualidade |
| frontend (loja) | apontamentos | HTTP `/lojas/{id}/apontamentos*` e `/lojas/{id}/regras-equipe` (só login da loja escreve; admin lê) | "Apontar erro" em Conversas e no Simulador, lista "Erros apontados" (com "Ver conversa", pelo `lead_id` da resposta), regras só leitura em Ajustes |
| frontend (admin) | apontamentos | HTTP `/admin/apontamentos*` e `/admin/lojas/{id}/regras-equipe*` (403 sem `usuarios.admin` ativo) | Fila (cada item com `lead_id`, para o "Ver conversa"), decisão com nota e regra, editor de regras, contador de pendentes do menu |
| agente, redator do follow-up e retorno da IA | apontamentos | `LeitorRegrasEquipe.textos(loja_id)` a cada turno (sessão curta; falha vira sem regras) | Bloco "Regras da equipe para esta loja" no fim do bloco da loja do prompt |
| núcleo (cron) | qualidade-ia | `AnalisarDia` (`analisar_qualidade_cron`, 07h UTC) | Conferir as conversas reais do dia anterior por código e gravar `qualidade_*`; sem LLM e sem custo |
| frontend | onboarding | HTTP `/lojas/{id}/onboarding*` e `POST /lojas/{id}/simulador/sessoes` | Abas do onboarding, envio e sessão do simulador |
| frontend | perfil-atendimento | HTTP `/lojas/{id}/perfil-atendimento*` (JSON no envio com o aceite; 422) | Página "Como sua IA atende" e aba opcional do onboarding |
| agente | perfil-atendimento | `LeitorPerfilAtivo.perfil_ativo(loja_id)` a cada turno | Bloco "Voz da loja" no prompt, estilo do turno (`estilo_do_turno`: tom, emoji e apelido, conforme o rapport) e remoção de emoji na saída |
| atendimento (vigia, follow-up e retorno da IA) | perfil-atendimento | `LeitorPerfilAtivo.perfil_ativo(loja_id)` a cada mensagem enviada (`perfis` opcional) | Remoção de emoji nos textos que não passam pelo turno da IA e a versão do perfil gravada na saída (`MensagemSaida.perfil_versao_id`) |
| agente / atendimento | núcleo (Postgres) | `registrar_saida` grava `mensagens.perfil_versao_id` | Prova de qual versão do perfil valia em cada mensagem da IA (comando `perfil_atendimento.py --mensagem`) |
| onboarding | perfil-atendimento | `ConsultaPerfilAtendimento.tem_versao` | Aba opcional `atendimento` |
| onboarding | config-loja | `ChecklistLoja` (`CasosDeUsoConfig.checklist`) | Saber quais abas estão completas |
| onboarding | canais | `WhatsAppGateway.status_conexao` | Aba WhatsApp conectada ou não |
| agente, vigia, comandos do cliente | onboarding | `GuardaLiberacao.ia_atende` | Só responde com a loja `liberado` **e sem a pausa do dono** `lojas.ia_pausada` (ou sessão do simulador) |
| núcleo (cron de follow-up) | onboarding | `GuardaLiberacao.loja_liberada` | Sem follow-up para loja não liberada ou com a IA pausada pelo dono |
| frontend | config-loja, estoque-erp | HTTP `/lojas/{id}/config/*`, importação, conexão ERP | Onboarding e configurações |
| frontend (aba Taxas) | estoque-erp | HTTP `POST /lojas/{id}/config/taxas/puxar-erp` (spec 061; `loja_autorizada_admin_altera`; 409 `conexao`/`sem_chave`) → `PuxarTaxasErp` → `SincronizarTaxasErp` | Botão "Puxar taxas do ERP agora": só as taxas, nunca o estoque |
| frontend | cadastro-erp | HTTP `/lojas/{id}/cadastro-erp/*` (dono e admin geral alteram) e `GET /admin/lojas` com `erp_atencao` | Tela Estoque (menu "Estoque", antes "Estoque do ERP"; fila de pendentes, regras, importados), faixa de alerta no topo e selo na tela Lojas (spec 049) |
| frontend (Ajustes e Onboarding) | config-loja | HTTP `GET/PUT /lojas/{id}/config/horario-loja` (spec 053; `loja_autorizada_admin_altera`; 422 por campo) | Grade do horário da loja: 7 dias e observação; grava `perfil_loja.horarios` (canônico) e `horario_observacao` |
| agente (prompt, FAQ, mensagem de fechamento) | domínio | `texto_do_horario` (`domain/horario_loja.py`, spec 053) | O horário em frase legível, no lugar de `seg: 09:00-18:00` |
| frontend (Simulador) | canais | HTTP `/lojas/{loja}/simulador/{midias,sessoes/{sessao}/mensagens,sessoes/{sessao}/stream}` + SSE, com cookie de login | Chat do dono como cliente; sessão não registrada no Redis dá 404 |
| frontend (Simulador) | simulador | HTTP `GET /lojas/{loja}/simulador/sessoes/{sessao}/depuracao` | Barra de depuração: ficha, estado bruto, rastro e custo da sessão |
| simulador | painel-api, onboarding | `CasosPainel.detalhe`, `ConsultarRastro`, `SessoesSimulador.e_simulador` | Montar a depuração a partir do que já existe |
| Evolution API | canais | `POST /webhooks/evolution` com token | Mensagens do WhatsApp |
| canais (entrada) | núcleo (fila/banco) | `ReceberMensagem` → repositório SQL + `AgendadorArq` | Persistir a mensagem e agendar o processamento |
| worker (núcleo) | agente | `ProcessarQuandoQuieto` → `ProcessarConversa` | Responder a conversa |
| agente | domínio | funções puras via ferramentas e `atualizar_etapa` | Preço, troca, parcelas, desconto, kanban |
| agente | estoque-erp | `EstoquePort` | Consultar e confirmar aparelhos |
| agente | atendimento-handoff | `CasosHandoff.chamar_vendedor` e `avisar_sem_transferir` | Passar ao vendedor (e resumo) ou só avisá-lo |
| agente | canais (saída) | `CanalPort.enviar` | Resposta ao cliente |
| atendimento-handoff | canais | `WhatsAppGateway` (aviso ao vendedor) | Avisar o vendedor |
| atendimento-handoff | estoque-erp | `PedidoPort` | Exportar cliente e orçamento (opcional) |
| painel-api | atendimento-handoff | `CasosHandoff.assumir/devolver` | Troca de dono da conversa |
| painel-api (métricas) | domínio | `resumir_fora_do_horario` (`domain/fora_do_horario.py`), via `MetricasAgente` com `LeitorHorarioLojaSql` (spec 053) | Faixa "Enquanto sua loja estava fechada" do Desempenho: conversas, acordos, prontos, espera e tempo de resposta (bloco `fora_do_horario` em `GET /metricas`; `null` sem grade) |
| painel-api | domínio | `pendencia_de`, `precisa_de_voce` (`domain/pendencia.py`) | Pendência humana de cada conversa para o login (spec 047); o visto por login mora em `leads_vistos`, lido por `VistosLeadSql` |
| painel-api | canais | `CanalPort` | Mensagem digitada pelo vendedor |
| núcleo (cron) | atendimento-handoff | `EnviarFollowups` | Follow-up automático |
| núcleo (cron) | atendimento-handoff | `RetornarIA` (`retorno_ia_cron`, a cada minuto) | A IA volta a atender quando o vendedor não responde no prazo ou o cliente fica calado depois da transferência (opções da loja, M42) |
| núcleo (cron) | atendimento-handoff | `VarrerSemResposta` (`varredura_sem_resposta_cron`, a cada minuto) | Mensagem sem resposta há 5 min: a IA tenta de novo e, na 2ª falha, o vendedor assume (spec 031) |
| núcleo (cron) | agente | `RetomarAposHorario` (`retomada_horario_cron`, a cada minuto) | Na abertura do horário da IA, responde as conversas que calaram fora dele (até 72 h), com um pedido de desculpa pela demora (spec 034) |
| núcleo (cron) | atendimento-handoff | `EnviarLembretesVisita` (`lembrete_visita_cron`, a cada minuto) | Lembrete da visita à loja, texto fixo sem LLM, uma vez só (spec 073) |
| núcleo (cron) | estoque-erp | `SincronizarEstoqueErp` | Sincronização do ERP |
| estoque-erp | cadastro-erp | `RepositorioCadastroErp` na sincronização; `traduzir` no adaptador do Mercado Phone e na conferência ao vivo | Traduzir pelas regras da loja, gravar a fila de pendentes e os vistos, calcular `queda_forte` (spec 042) |
| núcleo (cron) | cadastro-erp | `SugerirPendentes` (`sugerir_cadastro_erp_cron`, a cada 5 min) | Sugestão da IA para os pendentes, com teto diário por loja (spec 042) |
| todos os adaptadores de saída | Postgres / Redis | SQLAlchemy / redis-py | Persistência, fila, eventos |

---

## 7. Fluxo de uma mensagem do cliente, ponta a ponta

### 7.1 Em linguagem simples

1. O cliente manda uma mensagem. Ela chega ao servidor por **um de três caminhos** (WhatsApp, chat web do Simulador, Instagram).
2. O servidor **não responde na hora**: só guarda a mensagem (sem duplicar) e anota "tem conversa para atender".
3. O sistema **espera uns 6 segundos** de silêncio, porque o cliente costuma mandar várias mensagens seguidas. Se ele escrever de novo, a espera recomeça.
4. Quando o silêncio acontece, um **worker** (um processo separado) pega a conversa, garante que ninguém mais está mexendo nela e chama a IA.
5. A IA lê tudo o que chegou de novo, consulta o estoque e usa a "calculadora" (código) quando precisa de preço; depois escreve a resposta. Se a loja tem um perfil de atendimento em uso (vale assim que o dono envia, sem teste), o prompt ganha o bloco "Voz da loja", cada turno recebe uma única linha de estilo (o tom do cliente ou o da loja, conforme o rapport) e, com "sem emoji", o código tira os emojis de tudo o que vai ao cliente (a resposta, os avisos prontos, o vigia e o follow-up) antes de enviar ([apps/perfil-atendimento.md](apps/perfil-atendimento.md)). Se a equipe escreveu regras para a loja (a partir de erros que a loja apontou), elas vão no fim do bloco da loja do prompt, lidas a cada turno ([apps/apontamentos.md](apps/apontamentos.md)).
6. A resposta volta ao cliente pelo mesmo canal e o **painel** da loja se atualiza em tempo real.
7. Se a IA pediu um vendedor por um dos poucos motivos permitidos (o cliente pediu uma pessoa, reclamou de uma compra já feita, o usado só se avalia na loja, ou o desconto passou do teto), a conversa passa a ser do vendedor, que recebe um resumo no WhatsApp. Se o acordo foi fechado, o vendedor também recebe o resumo, mas a conversa **continua com a IA**.
8. Se o vendedor recebeu a conversa e **não respondeu** dentro do prazo da loja (padrão 5 minutos), um cron do worker a devolve à IA, que avisa o cliente ("o vendedor está ocupado; enquanto isso eu sigo com você"), responde o que ficou pendente e reavisa o vendedor.
9. Se algo der errado no caminho (a IA falha, o turno passa de 4 minutos, a fila cai, o worker reinicia), **nenhuma mensagem fica sem resposta**: a IA tenta de novo uma vez e, na segunda falha, a conversa vai ao vendedor com uma frase fixa ao cliente; uma varredura a cada minuto pega o que a fila perdeu. Vídeo, localização e contato (que a IA não abre) vão direto ao vendedor.

### 7.2 Diagrama de sequência

Confirmado nos arquivos: `adapters/inbound/http/webchat.py`, `adapters/inbound/http/whatsapp.py`, `adapters/inbound/evolution/normalizar.py`, `application/canal.py` (`ReceberMensagem`), `application/whatsapp.py` (`ProcessarMensagemWhatsApp`), `infra/fila.py` (`AgendadorArq`, `TravaRedis`), `application/agendamento.py` (`ProcessarQuandoQuieto`), `infra/worker.py`, `application/agente/processar_conversa.py`, `application/handoff.py`, `application/notificar_vendedor.py`.

```mermaid
sequenceDiagram
    autonumber
    participant C as Cliente
    participant EV as Evolution API
    participant API as API FastAPI
    participant PG as Postgres
    participant R as Redis arq e pub-sub
    participant W as Worker arq
    participant IA as ProcessarConversa
    participant L as LLM
    participant P as Painel via SSE

    alt WhatsApp
        C->>EV: mensagem
        EV->>API: POST /webhooks/evolution com token
        API->>API: normalizar payload ou Ignorado
        Note over API: fromMe sem eco da API vira mensagem do vendedor e pausa a IA
    else Chat web (Simulador)
        C->>API: POST /lojas/loja/simulador/sessoes/sessao/mensagens (cookie de login)
    end
    API->>PG: obter_ou_criar lead e conversa
    API->>PG: registrar_entrada idempotente por canal e id_externo
    alt mensagem nova
        API->>R: set ultima_mensagem e enqueue job com defer de FILA_JANELA_S
        API->>R: publish painel loja MensagemNova
        R-->>P: evento SSE
    else duplicada
        API-->>EV: 200 resultado duplicada
    end
    API-->>C: 202 aceita sem esperar a IA

    Note over R,W: depois de 6 s sem mensagem nova o job dispara
    R->>W: processar_conversa conversa_id
    W->>R: ProcessarQuandoQuieto lê ultima_mensagem
    alt chegou mensagem mais nova
        W->>R: reagendar para o que falta da janela
    else quieto
        W->>R: trava SET NX PX por conversa
        W->>IA: processar conversa_id
        IA->>PG: entradas novas desde o cursor
        alt dono é vendedor ou loja não liberada fora do simulador
            IA->>PG: só marca consumidas e silencia
        else dono é a IA
            IA->>IA: transcreve áudio e anexa imagens
            loop até 10 iterações
                IA->>L: sistema + histórico + estado do turno logo depois da fala (montado uma vez por turno; só na 1ª chamada e na reescrita) + ferramentas
                L-->>IA: texto ou chamadas de ferramenta
                IA->>IA: executa ferramentas no código, recalcula a etapa e o objetivo do turno (decidir)
            end
            IA->>PG: se chegou mensagem durante a geração, descarta a resposta
            IA->>API: CanalPort.enviar pelo canal da conversa (em até 3 partes, com digitando e pausa)
            IA->>PG: registrar_saida e eventos llm_uso
            IA->>R: publish painel MensagemNova e EtapaMudou
            R-->>P: eventos SSE
            opt a IA pediu o vendedor
                IA->>PG: dono vira vendedor sem atribuição e resumo
                IA->>R: publish DonoMudou
                IA->>EV: aviso ao WhatsApp do vendedor com link do painel
            end
        end
        W->>R: libera a trava e concluir
    end
```

Observações para ler o diagrama (todas conferidas no código):

- **Resposta imediata na entrada.** O chat do Simulador devolve **202** com `{conversa_id, nova}`; o webhook da Evolution devolve **200** com `{resultado}` (`processada`, `duplicada`, `eco`, `ignorada`), inclusive para eventos que não interessam, para a Evolution não reenviar. Só token inválido devolve 401.
- **Normalização.** `normalizar` (WhatsApp) nunca estoura: grupo, status, evento de conexão e instância desconhecida viram `Ignorado(motivo)`. Desde a spec 031, vídeo, localização, contato, figurinha e reação do cliente **não são mais descartados**: voltam como `NaoSuportada(tipo)` e `ProcessarMensagemWhatsApp._nao_suportada` os grava como texto-marcador (`[cliente enviou um vídeo]`) e decide pelo domínio (`domain/midia.py`): vídeo, localização e contato vão ao vendedor (com a IA atendendo, o gancho `midia_nao_suportada` transfere sem LLM; com o vendedor atendendo, só o avisa); figurinha e reação só viram atendimento se forem a 1ª mensagem do cliente. Documento vira texto `[documento recebido: nome]`. Contato com `@lid` usa o número real quando a Evolution o fornece.
- **Idempotência.** `mensagens` tem `UNIQUE (canal, id_externo)` e o registro usa `ON CONFLICT DO NOTHING`. No WhatsApp o `id_externo` é `{loja}:{id_whatsapp}`; no webchat, `{loja}:{sessao}:{id_cliente}`. Mensagem repetida devolve `nova=false` e, desde a spec 031, só reagenda se **ainda não foi atendida** (está depois do cursor da transcrição, `EntradaPendente`): é o caso da fila que caiu entre gravar e agendar e o WhatsApp reenviou; a já atendida é só ignorada. Um índice único em `conversas.lead_id` e `obter_ou_criar` com `ON CONFLICT DO NOTHING` garantem **uma conversa por lead**, mesmo com duas primeiras mensagens simultâneas.
- **Debounce.** `AgendadorArq.agendar` grava `ultima_mensagem:{conversa}` (TTL 24 h) e enfileira o job `processar_conversa` com `_job_id = conversa:{id}:{ts_ms}` e `_defer_by = FILA_JANELA_S` (padrão 6 s desde a spec 022; era 10 s). Cada mensagem nova cria um job novo; os antigos, ao dispararem, veem que há mensagem mais nova e só reagendam. O raciocínio completo está no docstring de `infra/fila.py`.
- **Trava.** `TravaRedis` (`SET NX PX` + liberação por Lua com token) por conversa, TTL `FILA_TRAVA_TTL_S` (padrão 300 s desde a spec 031; era 120 s), renovada a cada `FILA_TRAVA_RENOVACAO_S` (60 s) enquanto o turno roda (`TravaRedis.renovar`, compare-and-pexpire em Lua: só o dono renova). Ocupada: reagenda em 1 s com `nova_tentativa=True`.
- **Descarte da resposta velha.** Se o cliente escreveu **durante** a geração, a resposta pronta é descartada antes de enviar (até `FILA_MAX_DESCARTES`=2 seguidas por conversa, contador no Redis); a próxima rodada responde a tudo junto. Não descarta se a IA pediu o vendedor.
- **Retorno da IA (M21; opções A e B no M42).** Fora do caminho da mensagem, o cron `retorno_ia` (a cada minuto) acha conversas com `dono=vendedor` e roda `RetornarIA` sob a trava da conversa quando `decidir_retorno` (domínio) manda voltar, por um de dois motivos: `espera` (o cliente escreveu e está sem resposta há `config_followup.retorno_ia_minutos`, até 12 h; com a opção A, `retorno_apos_fala_vendedor`, vale mesmo que o vendedor já tenha falado) ou `calado` (opção B, `retorno_cliente_calado`: ninguém escreveu depois da transferência, passou `retorno_calado_minutos` e a loja está aberta). `CasosHandoff.devolver(automatico=True)` devolve a conversa; no `espera` grava a frase de retorno, rebobina o cursor da transcrição e `AgendadorArq.agendar` faz o worker responder o pendente (desde a spec 054 a frase é um fato na nota do turno, `retorno.antes`, e a IA a diz com as palavras dela; o verificador `retorno.falta` confere); no `calado` o `RetornarIA` **envia direto ao cliente** a frase mais uma retomada redigida pelo `RedatorFollowupLLM` (LLM sem ferramentas), sem turno do agente. Nos dois, `avisar_sem_transferir` reavisa o vendedor e o evento `ia_retornou` leva o `motivo`. Ver [apps/atendimento-handoff.md](apps/atendimento-handoff.md).
- **Handoff.** Depois de enviar a resposta, `_Turno._passar_ao_vendedor` chama `CasosHandoff.chamar_vendedor` (só para `pedido_do_cliente`, `pos_venda`, `avaliacao_na_loja`, `fora_de_celular` sem compra de celular em andamento (spec 080), falha do LLM e, desde a spec 029, `consulta_falhou` (consulta que falhou duas vezes; o gancho `falha_consulta` marca o handoff); o acordo fechado, o reaviso depois do retorno, a visita e o pedido fora de celular no meio da venda (spec 080, sem LLM) usam `CasosHandoff.avisar_sem_transferir`, que avisa o vendedor sem mudar o dono); o gancho (`GanchosHandoff`) executa, **em ordem**: `NotificarVendedorNoHandoff` (distribui o lead e atribui o vendedor numa sessão própria, publica `DonoMudou`, avisa o vendedor no WhatsApp) e depois `ExportarHandoffParaErp` (só se `exportar_handoff` estiver ligado na conexão do ERP). Falha de um gancho não desfaz o handoff.
- **Trava da liberação.** Antes de responder, o turno pergunta à `GuardaLiberacao` se a loja está `liberado` (ou se a sessão do webchat foi registrada como simulador no Redis, chave `simulador:<loja>:<sessao>`). Não estando, a mensagem fica gravada e consumida, sem resposta (desde a spec 044 "estar liberada" também exige que o dono não tenha desligado a IA em Ajustes: `lojas.ia_pausada`); o vigia do silêncio, os comandos `/reset` e `/ia` do cliente e o follow-up respeitam a mesma regra. O lead e a conversa continuam aparecendo no painel e o vendedor pode assumir. Ver [apps/onboarding.md](apps/onboarding.md).
- **Horário da IA (M44, spec 034).** A mesma `GuardaLiberacao` agora devolve uma situação (`atende`, `nao_liberada`, `fora_do_horario`) lendo a tabela `horario_ia` a cada turno (hora local UTC−3; sem linha = 24h; o simulador ignora o horário). Loja liberada **fora do horário**: o turno marca as entradas como consumidas, grava o evento `ia_fora_do_horario` e avisa o vendedor sem transferir e sem LLM (`avisar_sem_transferir`, motivo `ia_fora_do_horario`), uma vez por período fechado; conversa com o vendedor não gera evento nem aviso. A vigia, a varredura de mensagens sem resposta e o retorno da IA (`ia_atende`) e o follow-up (`loja_liberada`) ficam calados pela mesma guarda; os comandos do cliente usam só a liberação (`ia_liberada`). O cron `retomada_horario` (a cada minuto, até 20 conversas por rodada) responde, na abertura, as conversas da IA com `ia_fora_do_horario` pendente e sem resposta de até 72 h: sob a trava da conversa, acrescenta a instrução "peça desculpa pela demora" à transcrição, rebobina o cursor, grava `ia_retomou_horario` e agenda o turno normal. Ver [apps/horario-ia.md](apps/horario-ia.md).
- **Eventos do painel.** O tópico Redis é `painel:<loja_id>`; os tipos são `MensagemNova`, `EtapaMudou` e `DonoMudou`. A publicação nunca derruba o atendimento (`publicar_sem_falhar`).
- **Falha do LLM.** Qualquer `ErroLLM` (inclusive chave ausente) vira a mensagem "Só um instante, vou chamar um especialista..." e handoff com motivo `falha_llm`.
- **Instagram.** Existe `adapters/inbound/instagram/normalizar.py` + `webhook.py` (assinatura HMAC e desafio) e `adapters/outbound/canal/instagram.py` (`InstagramAdapter`), com testes de fixtures, **mas nenhuma rota os chama** em `main.py` e `_criar_canais` só registra `webchat` e `whatsapp`. Uma conversa com `canal=instagram` hoje levantaria `CanalNaoConfigurado` ao responder. Plano em [instagram.md](instagram.md).
- **Preço sem trava e nenhuma pergunta repetida (M22, spec 010).** Dentro do turno, a bandeira do cartão nunca é perguntada (a conta usa a maior taxa e o texto diz "até"), `consultar_preco` aceita o número de parcelas pedido, `registrar_usado` devolve a estimativa da troca e a diferença a pagar antes da ficha completa, e dois ganchos novos fecham o ciclo: `repeticao.antes` (nota do turno que proíbe repetir a pergunta que o cliente ignorou e dá o padrão do assunto) e `repeticao.depois` (tira a pergunta repetida do texto). O estado ganhou `perguntas_anteriores` e `capacidade_ignorada` (JSON de `fichas.dados`, sem migration). Detalhes em [apps/agente.md](apps/agente.md).
- **Toda resposta puxa o próximo passo (M28, spec 016).** No fim da cadeia de ganchos de saída, o `pergunta_final` confere se o texto da IA tem uma pergunta de verdade; se não tem e ainda falta algo na ficha (e não há vendedor, acordo fechado nem despedida do cliente), acrescenta a frase pronta da próxima pendência (`domain/pergunta_pendente.py`) e grava o evento `pergunta_acrescentada`. Roda depois de `retorno` e antes de `validacao_saida`. O código também não move mais a pergunta de lugar (a correção `pergunta_no_fim` saiu). Detalhes em [apps/agente.md](apps/agente.md). **Superado pela spec 052:** o `pergunta_final`, o evento `pergunta_acrescentada` e a colagem da pergunta foram removidos; o item "Próximo passo único" abaixo descreve o que vale hoje.
- **Fala natural: estilo da IA e reescrita antes da frase pronta (M29, spec 017).** O código deixou de colar elogio da escolha, apresentação, lista de opções e linha do FAQ (ganchos `aprovacao`, `apresentacao`, `perguntas.depois` e a correção `escolha_sem_opcoes` removidos): isso é do prompt (seção "Estilo da conversa"). A frase proibida (termo técnico, falha, Pix fora do fechamento) agora é **apagada**; a frase fixa só entra se o texto ficar vazio. Os ganchos de saída que ficam são `preco_pedido`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final` e `validacao_saida`. Para preço e pergunta do próximo passo, o laço do `_Turno` roda antes os **verificadores** (`preco_pedido.falta`, `pergunta_final.falta`) e, se o texto da IA falhar, devolve o rascunho com uma nota e chama o LLM **uma vez** a mais (evento `reescrita_pedida`; o rascunho fica só na memória da rodada); a frase pronta vira fallback. Cada gancho que mexe no texto grava o evento `saida_corrigida` com o tipo. Nas cores, `domain/cores.py` lê a fala do cliente (cores pedidas e recusadas), `estado.cores_recusadas` vale a conversa toda e `consultar_estoque` aceita várias cores, tira as recusadas e devolve cor em português e `rotulo`; o aviso de bateria sem dado sai uma vez por aparelho (`estado.bateria_avisada`). Estado é JSON: sem migration. Detalhes em [apps/agente.md](apps/agente.md).
- **Regras da equipe no prompt (M43, spec 033).** O turno (`_Turno`) e o `RedatorFollowupLLM` (follow-up, recontato e retomada do retorno da IA) leem as regras da loja a cada turno pela porta `LeitorRegrasEquipe` (`LeitorRegrasEquipePorFabrica`, sessão curta própria; falha vira "sem regras") e as passam a `montar_sistema(..., regras_equipe=)`, que as põe no fim do bloco da loja (depois de "Outras informações" e da voz). O prefixo cacheado não muda e as regras não passam por teste pago. Ver [apps/apontamentos.md](apps/apontamentos.md).
- **Preço travado em capacidade e data; cor mais barata no desconto (M34, spec 023).** Dentro do turno, `consultar_preco` passou a seguir `decidir_preco` (domínio): sem capacidade ou sem a data da compra nenhum valor sai (acabaram a faixa "a partir de" e a liberação no 2º pedido; a spec 059 trouxe os dois de volta, por aparelho, no bullet "Preço no 2º pedido..." abaixo). A spec 037 acrescentou a condição na fila e tirou os dois preços (ver o item "Conversa direta" do 7.2). Cores com preços diferentes pedem a cor (lista completa), insistem uma vez e depois saem pela mais cara. `consultar_estoque` devolve todas as cores em lista pronta. Um gancho de saída novo, `cor_mais_barata` (2º da cadeia, depois de `preco_pedido`, e também o 2º verificador), oferece a cor mais barata do mesmo aparelho uma vez quando o cliente reclama do preço ou pede desconto; `liberar_desconto` faz a mesma oferta antes do degrau. Para isso `ContextoTurno` ganhou `estoque` e `config`. Os ganchos de saída passam a ser `preco_pedido`, `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final` e `validacao_saida`. Estado novo (`vezes_cor_pedida`, `cor_pedida_para`, `preco_mostrado`, `oferta_cor_barata_feita`) é JSON: sem migration. Detalhes em [apps/agente.md](apps/agente.md).
- **Preço pedido não se perde e elogio uma vez só (spec 026).** Dentro do turno, o estado ganhou `preco_pendente` (o cliente pediu o preço e o valor ainda não saiu: `preco_pedido` o liga quando a `consultar_preco` bloqueia e o apaga quando o valor sai; a nota "ainda não recebeu" volta a cada turno e o verificador `preco_pedido.falta` cobra a chamada de `consultar_preco` quando a IA nem a chamou) e `elogiado` (gravado por `confirmar_item`; a mensagem de estado manda não elogiar de novo). Sem migration, sem gancho novo e a ordem dos ganchos não muda. Detalhes em [apps/agente.md](apps/agente.md).
- **Nome do WhatsApp, valor da troca opcional e negociação sem repetir a ficha (spec 028).** Dentro do turno: o nome do contato (`leads.nome`, gravado pelo canal) chega ao turno em `ConversaLead.nome_perfil` -> `ContextoTurno.nome_perfil`, e o gancho `registro` guarda o primeiro nome em `estado.nome_cliente` quando o perfil parece pessoa (`domain/nome_cliente.py`); senão manda perguntar uma vez (`nome_perguntado`). A loja ganhou a opção `troca_loja.mostrar_valor_troca` (migration 0021, padrão desmarcada): desmarcada, a estimativa, `consultar_preco`, a ficha e a mensagem final dizem só "Com o seu iPhone 12 na troca, fica R$ ..." (texto da spec 066), e o valor do usado sai só se o cliente perguntar direto. A estimativa da troca sem a data da compra não traz mais o preço com a troca. Um gancho novo de entrada e verificador, `desconto_pedido`, garante `liberar_desconto` (pedido de desconto) e `comparar_concorrente` (valor do concorrente ou contraproposta, nova `origem`); `liberar_desconto` com a ficha no ar diz só o valor novo e marca `estado.ficha_desatualizada`, e `confirmar_pedido` recusa até a ficha nova sair. Detalhes em [apps/agente.md](apps/agente.md).
- **Conversa certa: hora da loja, promessa, garantia e troca × desejado (M39, spec 029).** Dentro do turno, sem migration nem rota nova: (1) a mensagem de estado ganhou a hora local, se a loja está aberta (`domain/relogio_turno.py`, horário de `perfil_loja.horarios`) e a saudação certa (só na 1ª resposta ou depois de 6 h), nunca no `system`; (2) o executor de ferramentas repete a consulta que falha uma vez e, falhando de novo, devolve `transferir: "consulta_falhou"`: o novo gancho `falha_consulta` (1º dos ganchos de saída) passa a conversa ao vendedor com a frase pronta, e a correção `promessa` da `validar_saida` apaga "já te confirmo"; (3) a garantia da loja virou pendência obrigatória do onboarding e a `validacao_saida` troca a frase com outro prazo pela garantia cadastrada (`domain/garantia.py`); (4) desconto antes da ficha, concorrente e um novo pedido de preço dizem o valor à vista e na parcela com desconto e troca (`valor_negociado`), e a troca nunca passa do preço do aparelho desejado; (5) `marca_desejada` devolve `MarcaAmbigua` (a IA pergunta qual marca) e `registrar_interesse` recusa o modelo que o cliente já tem; (6) preço igual entre as cores sai com a pergunta da cor. No painel, a faixa "Cadastre a garantia da loja" avisa a loja já liberada. Detalhes em [apps/agente.md](apps/agente.md).
- **Primeira mensagem garantida (M41, spec 031).** Quatro caminhos usam a mesma regra única (`domain/resiliencia.py::decidir_apos_falha`: 1ª falha da mesma mensagem = nova tentativa; 2ª = vendedor): (1) o turno que **levanta erro**; (2) o turno que **estoura o tempo** (`TURNO_TIMEOUT_S` = 240 s dentro de `ProcessarConversa.__call__`, menor que o `job_timeout` de 300 s do arq, levanta `TurnoEstourou`); (3) o worker que **reinicia** no meio do turno (`CancelledError`: o cursor volta e o arq roda o job de novo, sem contar falha); (4) a **varredura** `varredura_sem_resposta_cron` (a cada minuto). Em todos, `RecuperarTurno` grava o evento `turno_falhou` (`payload = {mensagem_id, causa}`, sem migration), volta o cursor `consumido_ate` para antes da 1ª entrada sem resposta e, na 2ª falha, `ProcessarConversa.transferir_por_falha` manda ao cliente a frase fixa "Vou pedir pro vendedor te responder, ele já te chama." e passa a conversa ao vendedor com o motivo `turno_falhou`. A conversa que já tem saída depois da última entrada do cliente conta como respondida e não é refeita (o aviso de espera do vigia não conta como essa saída). Detalhes e diagramas em [apps/atendimento-handoff.md](apps/atendimento-handoff.md).
- **Conversa direta (spec 037).** Dentro do turno, sem migration nem rota nova: o aparelho é definido **uma etapa por mensagem**, na ordem capacidade → condição (novo ou seminovo) → cor → data. O `consultar_estoque` ganhou a etapa `condicoes`, mostra a bateria do seminovo só depois da escolha (ou com o parâmetro `ver_bateria`) e não fala mais de "últimas unidades"; o `consultar_preco` bloqueia com **uma** pergunta que já traz a justificativa, perde o `dois_precos` e termina na pergunta da **troca** (depois a cor, se os preços forem iguais; o pagamento, sem troca). Capacidade, condição ou cor ignoradas ou com "tanto faz" viram `sem_preferencia` (gancho `repeticao`) e o domínio assume a opção mais cara (`opcao_mais_cara`; **desde a spec 066** a mais em conta que atende o uso, `opcao_padrao`), dizendo qual em meia frase; só a data trava o preço. A cor sai sempre em português (`cor_ao_cliente`) no estoque, no preço, na ficha, no acordo e na recomendação. Um sexto verificador, `uma_pergunta.falta`, pede uma reescrita (uma só, no laço da spec 017) quando a resposta tem duas perguntas ou mais; para isso o `_limpar` do turno devolve também o texto antes do corte da 2ª pergunta, e o corte `uma_pergunta` continua como rede na versão que sai. Detalhes em [apps/agente.md](apps/agente.md) ("Conversa direta (spec 037)").
- **Perguntas no tom da loja, seminovo só quando escolhido e bateria por cor (spec 050).** Dentro do turno, sem migration, rota nem variável nova. As perguntas prontas da qualificação saem de `domain/perguntas.py` (`texto_da_pergunta`): com perfil sem rapport (fonte `loja`) a versão vem do tom da loja e o emoji entra só em "bastante emoji"; sem perfil o texto é o de sempre. O estado do atendimento guarda `fonte_estilo`, `emoji_resposta` e `uso_perguntado` (JSON, sem migration). No ritmo `consultivo` o código faz a pergunta do uso antes das opções (`ContextoFerramentas.ritmo`, etapa `uso`). Perguntar da bateria não escolhe o seminovo (`escolheu_condicao`) e a bateria sai por cor no `texto_pronto`. A conversa da IA mudou, então o CD roda o eval de passo real (49 casos). Detalhes em [apps/agente.md](apps/agente.md#voz-da-loja-nas-perguntas-prontas-seminovo-só-quando-escolhido-e-bateria-por-cor-spec-050).
- **Próximo passo único: uma pergunta por turno (spec 052).** Dentro do turno, sem migration, rota nem variável nova. Um decisor puro do domínio (`domain/proximo_passo.py::decidir`) escolhe **um** passo por turno, numa ordem de prioridade fixa e testada (parada sem pergunta: ameaça, handoff, acordo, despedida, contraproposta, documento; valor do concorrente; nome na primeira resposta; o último candidato das ferramentas e ganchos; uso no ritmo consultivo; a primeira pendência da ficha). Ganchos `antes` e ferramentas deixam de dar ordem de pergunta ou de tamanho: devolvem fatos e um `Candidato` (`ResultadoEntrada.candidatos`, `ResultadoFerramenta.passo`). O turno decide antes do LLM (bloco "OBJETIVO DO TURNO" na mensagem de estado, no lugar de "PRÓXIMA PERGUNTA") e de novo depois de cada ferramenta (o objetivo recalculado volta na chave `objetivo` do resultado). O verificador `turno/objetivo.py::falta` pede a reescrita (uma vez) quando falta a pergunta ou quando ela é proibida, e `uma_pergunta` quando há duas (inclusive emendadas por "e"). **O código nunca mais cola nem corta a pergunta** (saíram o gancho `pergunta_final` e o corte `uma_pergunta`): se a reescrita não resolver, a resposta sai como a IA escreveu e o evento `objetivo_nao_cumprido` registra a falha; o objetivo final de cada rodada vai ao rastro (`objetivo_do_turno`, só no rastro). Regras do decisor em [apps/dominio.md](apps/dominio.md) (seção 41) e o fluxo em [apps/agente.md](apps/agente.md) ("Próximo passo único: uma pergunta por turno (spec 052)").
- **Horário da loja em frase (spec 053).** Dentro do turno, sem rota nova no caminho da mensagem: o FAQ (`responder_faq`), a linha `Horários:` do bloco da loja do prompt e a mensagem de fechamento leem `perfil_loja.horarios` mais `horario_observacao` e escrevem o horário pela mesma função do domínio (`texto_do_horario`): dias seguidos com a mesma faixa se juntam, o dia fechado é dito e a observação vai no fim (`Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado. Feriados: fechado`). Texto livre que a migration 0033 não entendeu continua saindo como a loja escreveu. O relógio da loja (`situacao_loja`, retirada, retorno da IA) já lia o mapa canônico e não mudou. Fluxo em [apps/agente.md](apps/agente.md) ("Horário da loja que a IA fala (spec 053)").
- **O código para de reescrever a resposta da IA (spec 054).** Dentro do turno, sem migration, rota nem variável nova. Os ganchos de saída deixaram de colar, cortar ou trocar o texto: `troca_presumida` (afirmação de troca que o cliente não trouxe), `repeticao` (pergunta ignorada e frase com valor repetida) e `retorno` (frase de volta da IA) viraram **verificadores** (`falta`), que pedem a reescrita uma vez (o mesmo laço da spec 017); o `retorno.antes` dá a frase como fato. Duas exceções, aprovadas no PRD: a **rede mínima dos valores** (`preco_pedido` e `cor_mais_barata` só *acrescentam* a frase do valor antes da última pergunta da IA, com `domain/perguntas_resposta.py::inserir_antes_da_pergunta`; nada do texto sai nem muda de lugar) e a **ameaça sem desconto** (`ameaca.processar` não escreve mais a contraproposta: passa a conversa ao vendedor, motivo `negociacao`, com o aviso fixo). Se o texto que sai ainda falha um verificador, o turno grava `conferencia_nao_cumprida` com os ids (`ProcessarConversa._Turno._conferir`/`_entregar`); a `frase_retorno` é consumida na entrega (`_entregar`), nunca num gancho. Os eventos `saida_corrigida` de `troca_presumida`, `pergunta_repetida`, `frase_repetida` e `frase_retorno` e os avisos `pergunta_repetida` e `frase_repetida` deixaram de existir. O prompt fixo (`sistema_base.md`) foi alinhado ao código e perdeu as ordens de tamanho ("em uma frase", "em meia frase"). A contagem de perguntas emendadas por "e" ficou mais estreita. Detalhes em [apps/agente.md](apps/agente.md) ("O código não reescreve a resposta da IA (spec 054)").
- **Abertura fixa, voz de vendedora e valor repetido na conversa toda (spec 056).** Dentro do turno, sem migration, rota nem variável nova. (1) A **primeira resposta de toda conversa é texto do código**: o gancho `turno/abertura.py` (11º e último dos ganchos de entrada) monta cumprimento da hora, apresentação (nome e papel da atendente, nome da loja) e, sem o nome do cliente, "Como posso te chamar?" (`domain/abertura.texto_da_abertura`). Sem nome, é a `resposta_direta` e **o LLM não é chamado** (a próxima mensagem, com o nome, já trata do pedido do cliente); com o nome do perfil do WhatsApp, a abertura vai numa mensagem à parte (`ResultadoEntrada.mensagem_antes`) e o LLM responde em seguida. O pedido de atendente na 1ª mensagem vence a abertura. Evento `abertura_enviada`. O decisor do próximo passo perdeu os modos da 1ª resposta (`FATOS_E_NOME`, `SO_CUMPRIMENTO`). (2) O prompt ganhou a regra de falar como vendedora e os textos das ferramentas deixaram de falar como sistema (as chaves JSON não mudaram); a Qualidade da IA ganhou a checagem `linguagem_de_sistema`. (3) O estado guarda `valores_ditos` e `repeticao.falta` compara a resposta com todos os valores já ditos, não só com a última resposta. Fluxo em [apps/agente.md](apps/agente.md) ("Abertura fixa, voz de vendedora e valor repetido na conversa toda (spec 056)").
- **Preço no 2º pedido, opção única oferecida e valor sem colagem (spec 059).** Dentro do turno, sem migration, rota nem variável nova. (1) **2º pedido de preço:** o estado ganhou `pedidos_sem_valor` e `pedido_valor_modelo` (JSON de `fichas.dados`); `turno/pedidos_preco.py` soma 1 por mensagem que pede preço e a nota do turno muda do 1º (reconhecer e seguir o objetivo) para o 2º pedido (o valor sai agora). `consultar_preco` chama `decidir_preco(segundo_pedido=...)` e passa a devolver o status `a_partir_de` (menor preço entre as opções que batem, pergunta do que falta no objetivo) ou o `preco` exato com `data_pendente` (valor sem a data, a pergunta do turno é a da data); o 1º pedido segue a trava da spec 037. (2) **Opção única:** `consultar_estoque` só confirma sozinho o item único se o cliente disse capacidade, condição e cor; senão devolve `etapa: opcao_unica` e o novo passo `ACEITA_OPCAO_UNICA` do decisor ("Serve pra você?"), e a confirmação passa a vir de `confirmar_item` no aceite. (3) **Sem colagem:** o gancho `preco_pedido` deixou de acrescentar a frase do valor e da estimativa da troca (eventos `preco_acrescentado` e `estimativa_troca_acrescentada` não são mais gravados); o verificador `falta` pede uma reescrita e, se ainda faltar, a resposta sai como a IA escreveu com `conferencia_nao_cumprida` (`preco_pedido` saiu de `_REPARADAS_PELO_CODIGO`) e a checagem `valor_liberado_nao_dito` na Qualidade da IA. Detalhes em [apps/agente.md](apps/agente.md) (seção "Momento do preço sem colagem e opção única (spec 059)").
- **Lista de modelos limitada a 3 e só a marca vira orçamento (spec 060).** Dentro do turno, sem migration, rota nem variável nova. O erro de modelo que as ferramentas `consultar_estoque`, `consultar_preco` e `registrar_interesse` devolvem (`ferramentas/_comum.py::_modelo_da_loja`) deixou de despejar o estoque: só a marca ("um iPhone", `domain/estoque.py::so_marca`) vira o passo `ORCAMENTO` do decisor, sem lista, e a IA segue por `recomendar_aparelho`; um nome que bate com vários modelos leva só os 3 mais novos (`mais_novos`, por ano de lançamento); o modelo fora do estoque deixa de listar o estoque e cai no `nao_tem` com até 3 equivalentes. O `ja_resolvido` do `ORCAMENTO` cai com `orcamento_max` na ficha. O prompt (item 3) e os snapshots mudaram, então o CD roda o eval real. Detalhes em [apps/agente.md](apps/agente.md) (seção "Lista de modelos limitada a 3 e só a marca vira orçamento (spec 060)").
- **Só a marca e modelo ambíguo deixam de ser erro (spec 062).** Dentro do turno, sem migration, rota nem variável nova. `_modelo_da_loja` levanta `PedidoSemModelo` (`application/agente/contexto.py`, fora da hierarquia do `ErroFerramenta`), e o executor das ferramentas devolve `erro=False` com `status` `so_a_marca` ou `modelo_ambiguo`, sem `mensagem_ao_cliente`: antes a IA dizia "Não consegui" à cliente sem nada ter falhado. A condição dita junto da marca ("iPhone seminovo", `domain/estoque.py::condicao_citada`) vai para `ficha.interesse.condicao` e `recomendar_aparelho` a usa; "Redmi" e "Poco" são linhas, não só a marca. O prompt não mudou, mas as ferramentas sim, então o CD roda o eval real. Detalhes em [apps/agente.md](apps/agente.md) (seção "Só a marca sem erro, com condição (spec 062)").
- **Conversas modelo no prompt, duas cores em frase e uso antes do orçamento (spec 063).** Dentro do turno, sem migration, rota nem variável nova. (1) O prefixo fixo do prompt (`templates/sistema_base.md`, igual para todas as lojas e cacheável) ganhou a seção `# Conversas modelo` (5 conversas com a ferramenta e o objetivo do turno de cada fala, valores como lacunas `[...]`), a regra "lacrado" na fala da IA e "duas opções numa frase, três ou mais em lista"; a saída é protegida por um tipo novo de correção, `lacuna` (`texto_resposta.validar_saida` apaga a frase com `[...]` e grava `saida_corrigida`). (2) Com exatamente duas cores, `consultar_estoque` (`_etapa_cores`) e `consultar_preco` (`_pedir_cor`) montam o `texto_pronto` numa frase (`domain/cores.py::juntar_em_frase`); com três ou mais, a lista de sempre. (3) O decisor (`domain/proximo_passo.py::_uso_antes`) pergunta o **uso** antes do orçamento ou da marca quando o cliente ainda não tem modelo na ficha, em qualquer ritmo, e deixa o passo original adiado para o turno seguinte. O eval de passo ganhou o caso `so_marca_pergunta_uso` (58 casos). O prompt e as ferramentas mudaram, então o CD roda o eval real (`backend/scripts/mudancas.py`). Detalhes em [apps/agente.md](apps/agente.md) (seção "Conversas modelo no prompt, duas cores em frase e uso antes do orçamento (spec 063)") e [apps/dominio.md](apps/dominio.md) (seção 45).
- **Números em vez de frases prontas: a IA escreve, o código confere (spec 065).** Dentro do turno, sem migration, rota nem variável nova. (1) `consultar_preco`, `consultar_estoque`, `recomendar_aparelho` e a estimativa da troca de `registrar_usado` deixam de devolver `texto_pronto`: devolvem só os dados e a IA escreve a frase; a frase que o código montava vira `frase_reserva`, que o laço de `processar_conversa.py` tira do JSON enviado à IA e só os ganchos leem. (2) Um conferidor de valores (`domain/valores_conferidos.py` e `turno/valores.py`: `antes`, `falta`, `processar`) confere cada valor em reais da resposta, **exato** (arredondado é erro), contra os valores das ferramentas do turno, os já ditos, os do cliente (`estado.valores_do_cliente`, chave nova com padrão, sem migration) e a ficha; valor sem origem: a IA reescreve uma vez e, se errar de novo, o texto vira a `frase_reserva` mais a pergunta da IA (ou perde a frase do valor, sem reserva), com o evento `saida_corrigida` `valor_sem_origem`. O gancho de saída roda antes de `cor_mais_barata` e de `repeticao.depois`. (3) No preço a IA é obrigada a dizer o Pix e a parcela exatos (`preco_pedido.falta`). (4) A ficha e o fechamento dizem "lacrado". A negociação (`liberar_desconto`, `comparar_concorrente`, cor mais barata, desconto por prazo) segue com `texto_pronto` nesta tarefa. O eval de passo ganhou o caso `preco_escrito_pela_ia_t3` (59 casos). O prompt e as ferramentas mudaram, então o CD roda o eval real quando o dono publicar. Dívida: a Qualidade da IA não vê mais os valores das ferramentas de produto (acha dinheiro só com "R$"). Detalhes em [apps/agente.md](apps/agente.md) (seção "Números em vez de frases prontas (spec 065)") e [apps/dominio.md](apps/dominio.md) (seção 46).
- **Objetivo como intenção: pergunta opcional e opção mais em conta (spec 066).** Dentro do turno, sem migration, rota nem variável nova. (1) O decisor ganhou uma entrada, `SituacaoTurno.pergunta_livre`, calculada por `turno/objetivo.py::_pergunta_livre`: o cliente perguntou (`e_pergunta_do_cliente`) ou a ficha não mudou no turno (`ContextoTurno.ficha_no_inicio`), a resposta anterior da IA teve pergunta e o passo não é o do preço travado pela data. Com ela o `Objetivo` sai com `pergunta_opcional`: o texto manda responder primeiro e a pergunta fica opcional, e o verificador `objetivo.falta` não a cobra; na resposta seguinte, como a anterior já não teve pergunta, volta a ser obrigatória (limite de uma, calculado, não guardado no estado). O evento `objetivo_do_turno` do rastro ganha `pergunta_opcional`. (2) `opcao_mais_cara` deu lugar a `opcao_padrao` (a mais em conta que atende o uso) e entrou `capacidade_pelo_uso` (fotos, vídeos e jogos: 256GB): `consultar_estoque` e `consultar_preco` assumem a capacidade pelo uso e o "tanto faz", e cada item de `assumida` traz o `motivo` (`uso` ou `sem_preferencia`). (3) O prompt (`sistema_base.md`, "Escute" e passo 3) e as descrições das ferramentas mudaram. O eval de passo ganhou 4 casos `intencao_*_t2` (63 casos); o `termina_com_pergunta` não cobra o turno com a pergunta opcional. O CD roda o eval real quando o dono publicar. Detalhes em [apps/agente.md](apps/agente.md) (seção "Objetivo como intenção: pergunta opcional e opção mais em conta (spec 066)") e [apps/dominio.md](apps/dominio.md) (seção 47).
- **Passos permitidos: o código diz o que pode, a IA escolhe o melhor (spec 067).** Dentro do turno, sem migration, rota nem variável nova. (1) O decisor continua escolhendo o passo preferido; depois `domain/proximo_passo.py::alternativas_do_turno` junta até 2 **alternativas** entre os passos livres (`PASSOS_LIVRES`: nome, uso, data, a próxima etapa do aparelho e, só com `SituacaoTurno.preco_dito`, troca e forma de pagamento), e `Objetivo.alternativas` leva cada uma com a pergunta-modelo; com preferido travado (usado, escolha de opção, preço travado pela data, paradas) não há alternativa. `texto_do_objetivo` as oferece à IA ("Ou, se encaixar melhor no que ele disse, pergunte sobre..."). (2) `domain/assunto_pergunta.py::assuntos_da_pergunta` (spec 068; a 067 lia um assunto só, em `assunto_da_pergunta`) reconhece, por palavras, de que passos a pergunta da IA trata, sem as expressões neutras ("dia a dia", "de novo", "bom dia"); `turno/objetivo.py::falta_do_objetivo` devolve `FORA_DO_CONJUNTO` (uma reescrita) só quando nenhum assunto citado é o preferido ou uma alternativa e algum não foi trazido pelo próprio cliente, e só com o preferido livre. (3) Se a IA perguntou uma alternativa, `_Turno._fechar_objetivo` guarda o preferido em `passo_adiado` e ele volta como preferido no turno seguinte (nome e uso ficam sem a marca de "perguntado"). O evento `objetivo_do_turno` do rastro ganha `alternativas` e `assunto_escolhido`; o `objetivo_nao_cumprido` ganha a falta `fora_do_conjunto`. (4) O prompt ("Escute") e a conversa modelo 1 explicam as alternativas; o eval de passo ganhou a checagem `pergunta_no_conjunto` e 3 casos `alternativas_*` (68 casos). O CD roda o eval real quando o dono publicar. Detalhes em [apps/agente.md](apps/agente.md) (seção "Passos permitidos: preferido e alternativas (spec 067)") e [apps/dominio.md](apps/dominio.md) (seção 48).
- **Só grava a escolha que o cliente fez (spec 069).** Dentro do turno, sem migration, rota nem variável nova. (1) `domain/escolha.py` lê a fala por palavras (`ler_escolha`): pergunta nunca é escolha; escolha é o modelo oferecido citado, a posição ("o primeiro") ou "o mais barato"; um modelo parecido com o oferecido ("16" x "16e") é `Parecido`. (2) `recomendar_aparelho` e `sugerir_upgrade` guardam no estado os aparelhos oferecidos (`estado.oferecidos`, JSON, padrão vazio). (3) O filtro `ferramentas/prova_escolha.py` (`provar_interesse`, `provar_item`) decide o que da entrada da IA tem prova na fala, na ficha ou no oferecido escolhido; `registrar_interesse`, `consultar_estoque` e `confirmar_item` só gravam isso e devolvem `nao_registrado` com `instrucao`; o `Parecido` e o item não escolhido são `RecusaDeNegocio`. (4) `fala_do_cliente` inclui o `pedido_antes_do_nome`; o gancho `repeticao` deixou de contar cor e capacidade como ignoradas quando o cliente pergunta que opções existem (não grava mais "tanto faz" sozinho). Sem prova a IA pergunta de novo: preferiu-se uma pergunta a mais a uma ficha errada. Caso real de 2026-12-19. Ver [agente.md](apps/agente.md), "Só grava a escolha que o cliente fez (spec 069)", e [dominio.md](apps/dominio.md), seção 49.
- **A IA vê só o estado do turno atual (spec 070).** Dentro do turno, sem migration, rota nem variável nova. (1) A mensagem de estado (`prompt.mensagem_estado`: data e hora, ficha, objetivo, lembretes) **deixou de ser gravada** na transcrição: `_Turno._montar_estado` a monta **uma vez por turno**, com o estado e o objetivo do início dele, e ela vai **logo depois da fala do cliente** (depois da linha do dia e da abertura, se houver), só na **1ª chamada do turno e na reescrita** (EQ-537; as chamadas depois de uma ferramenta levam só o histórico); o que muda no meio do turno chega pelo `objetivo` de cada resultado de ferramenta. Nunca depois do resultado de uma ferramenta: a primeira versão (estado no fim, remontado a cada chamada) fez o modelo repetir a ferramenta em ciclo na fumaça real (81 chamadas contra 18). (2) Quando o dia muda (`estado.dia_marcado`, campo novo do JSON do estado, sem migration), entra na transcrição uma linha `system` com a data (`prompt.linha_do_dia`: "Mensagens de 19/12 (sexta-feira)") antes da fala; na 1ª mensagem da conversa, depois dela. (3) O texto que a IA leu em cada chamada vai para o rastro (`rastro_turno.dados.chamadas_llm[].estado_lido`, cortado em `RASTRO_SAIDA_KB`) e o cartão do turno no painel o mostra recolhido. (4) Cache: a OpenAI só reaproveita o começo de um envio a partir do fim de um envio anterior, então o estado fora do último envio do turno é o que mantém o cache entre turnos: a última chamada de um turno com ferramenta é exatamente o começo do turno seguinte (a 1ª versão pôs o estado em todos os envios do turno e a conversa inteira voltou a ser cobrada sem desconto, ~40% acima da `main`); a OpenAI continua pondo o `system` antes da fala. (5) As conversas que já existiam mantêm os estados antigos no histórico (nada é removido); os 39 casos do eval de passo que os traziam foram limpos (continuam 68 casos). Custo medido na fumaça real de 2026-12-21 (OpenAI gpt-6-luna, 5 conversas): US$ 0,032 no agente contra US$ 0,035 da `main`, 5/5 aprovadas; duas versões anteriores foram descartadas (estado no fim: a IA repetia ferramentas em ciclo; estado em todas as chamadas: o cache da OpenAI não valia entre turnos). Ver [agente.md](apps/agente.md), "A IA vê só o estado do turno atual (spec 070)".
- **Correções da conversa do iPhone 17 (spec 071).** Dentro do turno, sem migration, rota nem variável nova. (1) `consultar_estoque` com uma condição que não existe (o "seminovo" de um aparelho só novo) deixa de apagar a escolha: a ficha volta a ser a de antes e só a resposta mostra o que há (`ferramentas/estoque.py`). (2) `registrar_usado` só grava a parte do usado (tela, traseira, carcaça, bateria, câmera, peça) que o cliente citou, que a IA acabou de perguntar ou que vem de um "perfeito"/"sem nada" (só tela, traseira e carcaça sem danos); o resto volta em `nao_registrado` com uma mensagem sem ordem de pergunta (`domain/evidencia.py::partes_citadas` e `afirma_sem_avarias`, `ferramentas/usado.py`). (3) O gancho `repeticao.antes` não gera a nota "o cliente não respondeu" de troca, data ou forma de pagamento que a ficha já tem. (4) `_Turno._executar` não roda de novo a mesma ferramenta com a mesma entrada se o estado é igual ao de depois da execução anterior (sem erro): devolve `{status: "repetida", mensagem, objetivo}` e o rastro marca `ferramentas[].repetida: true` (o painel e a qualidade da IA ainda não leem a marca). (5) O eval de passo ganha o caso `pagamento_3x_com_troca_t8` (desejável): 69 casos. Ver [agente.md](apps/agente.md), "Correções da conversa do iPhone 17 (spec 071)".
- **Usado e escolha sem contradição (spec 072).** Dentro do turno, sem migration, rota nem variável nova; duas correções da revisão da spec 071. (1) `registrar_usado`: uma parte do usado sem prova, mas com o mesmo valor que a ficha já tem, sai em silêncio e não entra em `nao_registrado` (antes a IA lia "o cliente não falou da tela" com a tela já na ficha); com valor diferente continua barrada (`ferramentas/usado.py`). (2) `consultar_estoque` com uma condição que não existe para o modelo pedido ("e o 15 seminovo, tem?") deixa a ficha como estava, SKU confirmado incluído, e devolve `confirmado: false` (`ferramentas/estoque.py`). Ver [agente.md](apps/agente.md), "Usado e escolha sem contradição (spec 072)".
- **Visita à loja (spec 073).** Dentro do turno e num cron novo, sem migration, rota nem variável nova. (1) O código reconhece o pedido de ver o aparelho ou fechar na loja (gancho `visita`) e o decisor passa a perguntar o dia e a hora (`HORARIO_VISITA`). (2) A ferramenta `marcar_visita` valida pela grade da loja, grava `estado.visita`, põe o dia como data da compra; o fim da rodada avisa o vendedor sem transferir e o kanban vai a "Com o vendedor". (3) O worker manda o lembrete (`lembrete_visita_cron`). (4) Nos equivalentes de um modelo que a loja não tem, a marca pedida vem primeiro. Ver [apps/agente.md](apps/agente.md) e [apps/atendimento-handoff.md](apps/atendimento-handoff.md).
- **Memória da pessoa (spec 075).** Dentro do turno, sem migration, rota nem variável nova (o `GET /leads/{id}` ganhou o campo `fatos_cliente`). A IA anota com `anotar_contexto` o que o cliente conta sobre si; `domain/memoria.py` confere o trecho na fala, barra assunto sensível e aplica os limites; o estado do turno seguinte traz o bloco "Sobre o cliente". Os mesmos fatos vão ao aviso ao vendedor, ao follow-up (sem o orçamento) e ao painel. Não entram em nenhuma decisão de negócio. Ver [apps/agente.md](apps/agente.md) e [apps/atendimento-handoff.md](apps/atendimento-handoff.md).
- **O "sim" do cliente, do jeito que ele fala (spec 076).** Dentro do turno, sem migration, rota nem variável nova, e sem chamada extra à LLM. (1) `domain/aceite.py` é o vocabulário único de "sim", usado pelas quatro regras que discordavam (pergunta respondida, troca afirmada, escolha do oferecido e aceite da ficha). (2) `domain/aceite_da_pergunta.py` lê a última resposta da IA (`estado.ultima_resposta_ia`): pergunta única, de sim ou não, com valor único, e o cliente concordou, então `provar_interesse` aceita capacidade, condição ou cor. (3) O objetivo do turno e o prompt deixam de pedir o motivo em cor, capacidade e condição. Detalhes em [apps/agente.md](apps/agente.md) (seção "O "sim" do cliente, do jeito que ele fala (spec 076)").
- **A oferta vem antes da ficha (spec 077).** Dentro do turno, sem migration, rota, variável nem tela nova. (1) `calcular_proposta` passou a ter duas saídas: sem o aceite daquele valor devolve a **oferta** (grava `estado.oferta`, objetivo "Vamos prosseguir com essa oferta?"); com o aceite, a ficha de confirmação. Quem decide o aceite e lê a forma de pagamento da fala é o código (`domain/aceite_da_oferta.py`). (2) O desconto e a comparação com outra loja saem na forma que o cliente perguntou (à vista = Pix), e o valor novo vira a oferta. (3) O tamanho do desconto saiu dos textos ao cliente e da cópia do resultado que a IA lê (`sem_tamanho_do_desconto`); rastro, estado e resumo do vendedor continuam com ele. O cálculo não mudou. Detalhes em [apps/agente.md](apps/agente.md) (seção "A oferta vem antes da ficha (spec 077)").
- **Quando a loja só tem uma capacidade (spec 078).** Dentro do turno, sem migration, rota, variável nem tela nova, e sem chamada extra à LLM. (1) `consultar_estoque` guarda em `estado.capacidade_perguntada` o que mandou perguntar; o "sim" prova essa capacidade, qualquer que seja a frase da IA, e a pergunta continua nos turnos seguintes. (2) O gancho de entrada `capacidade_unica` (16 ganchos `antes` ao todo) lê a recusa (`domain/aceite_da_pergunta.py`) e oferece um aparelho parecido com a capacidade pedida (`domain/catalogo.py::parecidos_com_capacidade`), ou pergunta se o cliente aceita outra. (3) A capacidade que a loja tem e saiu pelo orçamento ou pela cor recusada vai à IA com o motivo, sem preço. Detalhes em [apps/agente.md](apps/agente.md) (seção "Quando a loja só tem uma capacidade (spec 078)").
- **Sem o aviso de pré-avaliação (spec 079).** Dentro do turno, sem migration, rota, variável nem tela nova. A ficha, o fechamento e o resultado da proposta não levam mais "pré-avaliação, valor final confirmado na loja". Não há filtro na saída (decisão do dono). A observação do orçamento enviado ao ERP não mudou. Ver [apps/agente.md](apps/agente.md).

### 7.3 Caminho da saída para o cliente

| Canal | Como a resposta chega ao cliente |
|---|---|
| Webchat (Simulador) | `WebChatAdapter.enviar` publica no tópico Redis `webchat:{loja}:{sessao}`; o navegador está ouvindo `GET /lojas/{loja}/simulador/sessoes/{sessao}/stream` (SSE autenticado, com heartbeat de 15 s). |
| WhatsApp | `EvolutionAdapter.enviar` chama a Evolution (texto, áudio ou imagem), registra o id enviado em `RegistroEnviadas` (Redis, TTL 1 h) para reconhecer o eco `fromMe` depois. Mídia nossa vai em base64. Entre as partes de uma resposta longa, `EvolutionAdapter.digitando` mostra o "digitando..." (M27). |
| Instagram | `InstagramAdapter` existe, mas não é registrado (acima). |

**Resposta em até 3 mensagens (M27, spec 015; desde a spec 066, até 4 mensagens de 200 caracteres).** `_Turno._enviar_texto` (`processar_conversa.py`) passa a resposta por `quebrar_mensagem` (`domain/mensagem_partes.py`) quando ela passa de `MENSAGEM_PARTE_LIMITE` (200) e a envia **em ordem**, uma saída registrada e publicada no painel por parte; entre uma parte e outra chama `CanalComDigitando.digitando` (só se o canal o implementa: Evolution de verdade; webchat e Instagram têm um no-op) e dorme `MENSAGEM_PAUSA_S` pelo `RelogioPort`. Saem **inteiros**: o resumo "Confere seu pedido" e qualquer texto montado pelo código (`_resumo_do_pedido`) e a resposta em áudio. Falha numa parte interrompe as seguintes (a exceção sobe como antes, sem reenviar). Detalhes em [apps/agente.md](apps/agente.md) e [apps/canais.md](apps/canais.md).

---

## 8. Pipeline HTTP (FastAPI)

Tudo é montado em `backend/app/main.py`. Ordem em que uma requisição atravessa as camadas:

| # | Etapa | Onde | O que faz |
|---|---|---|---|
| 1 | **CORS** (`CORSMiddleware`) | `main.py` | `allow_origins = CORS_ORIGINS` (lista separada por vírgula), `allow_credentials=True`, métodos e cabeçalhos `*`. É o **único middleware** registrado. Em produção o painel e a API estão na mesma origem (Caddy), então o CORS quase não é exercido. |
| 2 | **Roteamento** | `main.py` | 30 routers incluídos na ordem: `health`, `auth`, `admin`, `acessos`, `admin_operacao`, `qualidade`, `apontamentos_admin`, `eval_admin`, `apontamentos`, `config`, `onboarding`, `simulador`, `followup`, `horario_ia`, `horario_loja`, `ia_loja`, `fotos`, `conexao_erp`, `cadastro_erp`, `vendedores_erp`, `importacao`, `importacao_loja`, `webchat`, `painel`, `painel_visto`, `perfil_atendimento`, `metricas`, `midias`, `whatsapp`, `whatsapp_loja`. |
| 3 | **Dependências do router** | `infra/dependencias.py` | Routers de loja declaram `dependencies=[Depends(loja_autorizada)]` (`metricas`: só o **gerente**; o admin geral só lê), `loja_autorizada_equipe` (`painel`, e `apontamentos` rota a rota: **gerente e vendedor**; spec 046), `loja_autorizada_equipe_admin_altera` (`painel_visto`: só o `POST .../visto`; equipe da loja e o admin geral, spec 047) ou `loja_autorizada_admin_altera` (`acessos`, `config`, `horario_loja`, `onboarding`, `simulador`, `webchat`, `perfil_atendimento`, `followup`, `ia_loja`, `fotos`, `conexao_erp`, `cadastro_erp`, `vendedores_erp`, `importacao_loja`, `whatsapp_loja`: o admin também altera). Ambas dependem de `sessao_atual`, que lê o **cookie `sessao`**, consulta a sessão no Redis (`SessoesRedis`, guarda só o hash SHA-256 do token), **renova o TTL** e devolve `SessaoAtual`. Sem cookie/sessão: `SessaoInvalida` → **401**. Loja da URL diferente da loja da sessão: `LojaNaoAutorizada` → **403**. A sessão do login de loja carrega o **papel** (`gerente` ou `vendedor`) e o `vendedor_id` (spec 046; sessão antiga sem papel vale gerente): `loja_autorizada` e `loja_autorizada_admin_altera` recusam o vendedor (403), e só as 10 rotas de `ROTAS_DE_EQUIPE` (conversas, SSE, apontar erro) o aceitam, com o recorte das conversas feito em `CasosPainel` (404 para conversa alheia). A sessão do **admin geral** vem com `loja_id = null`: aí a dependência consulta o **banco** (usuário ativo e `admin`) e a regra pura `decidir_acesso_loja` (`domain/acesso.py`) libera GET/HEAD em qualquer loja e a escrita só onde a rota é `ADMIN_ALTERA`. Rodam **antes** das dependências do endpoint, então a autenticação vem antes de validar o corpo. Os routers do admin (`admin`, `admin_operacao`, `qualidade`, `apontamentos_admin`, `eval_admin`, prefixo `/admin`) declaram `dependencies=[Depends(admin_autorizada)]`: além da sessão (401), conferem no **banco** a cada requisição que o usuário existe, está ativo e é `usuarios.admin` (`AdminNaoAutorizado` → **403**); a varredura `tests/unit/test_rotas_admin.py` cobre toda rota `/admin/*`, e a `test_rotas_protegidas.py` impõe a lista fechada de escritas liberadas ao admin (rota nova de escrita nasce recusada para ele). |
| 4 | **Dependências do endpoint** | `infra/dependencias.py` | `get_session` (uma sessão SQLAlchemy por requisição; faz rollback se a requisição levantar erro; **quem grava chama `commit()` explicitamente**), repositórios e casos de uso (`get_casos_painel`, `get_receber_mensagem`, `get_processar_whatsapp` etc.). Singletons por processo com `lru_cache`: engine/factory, Redis, `ArqRedis`, gateway da Evolution. |
| 5 | **Validação do corpo/params** | Pydantic | Erro vira `RequestValidationError` → handler próprio (abaixo). |
| 6 | **Handler da rota** | `adapters/inbound/http/*.py` | Chama o caso de uso. |
| 7 | **Tratamento de erros** | `adapters/inbound/http/erros.py` (`registrar_handlers`) | Converte exceções de domínio/aplicação em respostas com corpo uniforme `{"erros": [{"caminho", "mensagem"}]}` (ver tabela). |
| 8 | **Resposta** | | JSON, `204` ou `StreamingResponse` (SSE). |

### 8.1 Rotas sem login

| Rota | Proteção |
|---|---|
| `GET /health` | nenhuma |
| `POST /auth/login` | limite de tentativas e, com `TURNSTILE_SECRET`, verificação de humano (abaixo) |
| `GET /midias/{nome}` | nenhuma (nome opaco; `X-Content-Type-Options: nosniff`, cache de 1 ano) |
| `POST /webhooks/evolution` | token compartilhado em `X-Webhook-Token` ou `?token=` (`secrets.compare_digest`; token vazio nunca autoriza). Fora do OpenAPI (`include_in_schema=False`). |
| `GET` do modelo de planilha em branco (`importacao.router`) | nenhuma |
| `/docs`, `/redoc`, `/openapi.json` | nenhuma (padrão do FastAPI; ver seção 13) |

### 8.2 Limite de tentativas de login

Em `application/auth/casos_de_uso.py` (`Entrar`) e `adapters/outbound/auth/limite.py` (`LimiteTentativasRedis`): por e-mail (`LOGIN_MAX_FALHAS_EMAIL`, 5) e por IP (`LOGIN_MAX_FALHAS_IP`, 20) dentro de `LOGIN_JANELA_MIN` (15 min, a partir da primeira falha). Estourou: `MuitasTentativas` → **429** com `Retry-After`. O IP vem de `request.client.host`; com `CONFIAR_PROXY=true` vale o `X-Real-IP` (o Caddy o sobrescreve sempre com o IP que a Cloudflare viu, via `header_up X-Real-IP {client_ip}`) e, sem ele, o **último** valor de `X-Forwarded-For` (o que o Caddy viu; o primeiro é forjável). Para e-mail inexistente a API gera/confere um hash falso para o tempo de resposta não revelar quem existe. O cookie é `HttpOnly`, `SameSite=Lax`, `Secure` conforme `COOKIE_SECURE`, validade `SESSAO_TTL_HORAS` (168 h, renovada a cada uso).

### 8.3 Tabela de erros (`registrar_handlers`)

| Exceção | HTTP | Campo do erro |
|---|---|---|
| `ErrosDeValidacao` (validação de configuração) | 422 | caminho da célula/campo |
| `RequestValidationError` (Pydantic) | 422 | caminho do campo; **não devolve o valor enviado** (`input` removido) |
| `CredenciaisInvalidas` | 401 | `credenciais` |
| `SessaoInvalida` | 401 | `sessao` |
| `LojaNaoAutorizada` | 403 | `loja_id` |
| `AdminNaoAutorizado` | 403 | `admin` |
| `EmailJaTemAcesso`, `VendedorJaTemAcesso`, `UltimoGerente` (gestão de acessos, spec 046) | 409 | `email`, `vendedor_id`, `usuario_id` + `codigo` estável (`email_ja_tem_acesso`, `vendedor_ja_tem_acesso`, `ultimo_gerente`) |
| `AcessoNaoEncontrado` | 404 | `usuario_id` |
| `OnboardingIncompleto`, `TransicaoInvalida` (onboarding) | 409 | `onboarding` (a `TransicaoInvalida` também traz `codigo: transicao_invalida`) |
| Operação das lojas pelo admin (`/admin/lojas`): `LiberacaoSemEnvio`, `EmailJaCadastrado`, `TransicaoPerfilInvalida` | 409 | `onboarding`, `email`, `perfil` + `codigo` estável (`sem_envio`, `email_ja_cadastrado`, `transicao_invalida`) para a tela Lojas |
| `UsuarioNaoEncontrado` (loja sem login de dono), `SemPerfilEmUso` (derrubar ou ver o perfil de loja sem versão em uso) | 404 | `loja_id` (`loja_sem_dono`), `perfil` (`sem_perfil_em_uso`) |
| `SessaoSimuladorNaoEncontrada` (depuração) | 404 | `sessao` |
| `MuitasTentativas` | 429 | `login` (+ `Retry-After`) |
| `TrocaSenhaInvalida` | 400 | `senha_atual` ou `senha_nova` (+ `motivo`) |
| `LojaNaoEncontrada`, `LeadNaoEncontrado`, `VendedorNaoEncontrado`, `MidiaNaoEncontrada`, `ViolacaoNaoEncontrada` | 404 | `loja_id`, `lead_id`, `vendedor_id`, `nome`, `violacao_id` |
| `MovimentoEtapaInvalido`, `ConflitoDono` | 409 | `etapa`, `dono` |
| `LojaSemChaveErp` (+ `ErpNaoConfigurado` de vendedores), `ConexaoErpNaoConfigurada`, `CofreIndisponivel` | 409 (`codigo`: `sem_chave`, `cofre_indisponivel`) | `erp`, `conexao`, `chave` |
| `CredencialInvalida` (texto colado não é link nem chave do ERP) | 422 (`codigo: credencial_invalida`) | `chave` |
| `ErroIntegracaoErp` e filhos | 409 / 502 / 503 conforme o tipo | `erp` (mensagem pronta, sem segredos) |
| `TipoMidiaNaoSuportado` | 415 | `arquivo` |
| `MidiaGrandeDemais` | 413 | `arquivo` |
| `ErroGateway` (Evolution fora) | 502 | `whatsapp` |

Exceções **não** mapeadas (bug, banco fora) caem no `ServerErrorMiddleware` do Starlette: 500 sem corpo padronizado.

### 8.4 OpenAPI

`registrar_openapi` (`adapters/inbound/http/openapi.py`) troca `app.openapi` por `gerar_openapi`: inclui o schema `EventoPainel` (união dos eventos SSE, que nenhuma rota devolve como JSON) e declara o esquema de segurança `sessao` (cookie `apiKey`) em todas as rotas `/lojas/{loja_id}...`. `backend/scripts/exportar_openapi.py` grava `frontend/src/lib/api/openapi.json`; `npm run gerar:api` gera `schema.d.ts`. O teste `tests/unit/test_openapi.py` quebra se o arquivo ficar defasado, e `tests/unit/test_rotas_protegidas.py` quebra se uma rota `/lojas/{id}` ficar sem autenticação.

### 8.5 SSE

O painel **não ganhou evento novo** na spec 047: o número de "conversas que precisam de você" é recarregado (`GET /lojas/{loja}/leads/pendencias`, espera de 300 ms) quando chega `DonoMudou` ou `MensagemNova` do cliente, e a Lista atualiza o card localmente.

Dois streams usam `eventos_sse` (o do painel, para **todo papel** desde a spec 057, passa antes por `filtrar_eventos` em `application/painel/filtro_eventos.py`: só entrega `MensagemNova`/`EtapaMudou` de conversa real e, para o vendedor, que ele vê; a conversa do Simulador nunca é entregue. Há uma consulta curta ao lead por evento e cache de 30 s) (`adapters/inbound/http/sse.py`): `GET /lojas/{loja_id}/eventos` (painel, exige login) e `GET /lojas/{loja}/simulador/sessoes/{sessao}/stream` (chat do Simulador, exige login). Cabeçalhos `Cache-Control: no-cache, no-transform` e `X-Accel-Buffering: no`; comentário `: heartbeat` a cada 15 s; ao desconectar, a assinatura do Redis é fechada sob `CancelScope(shield=True)`. No Caddy, `flush_interval -1` evita buffer. O frontend usa `EventSource` com `withCredentials` (`frontend/src/lib/api/eventos.ts`). **Nenhuma segura a conexão do banco durante o stream:** o do painel usa `get_lojas_antes_do_stream` (`infra/dependencias.py`, `Depends(..., scope="function")`), cuja sessão fecha quando a rota retorna; o do Simulador só toca o Redis (login e sessão do simulador). Com o escopo padrão de requisição, cada aba aberta segurava uma conexão do pool (5 + 10) e ~12 abas derrubaram a produção com 500 em 2026-12-02. Regra: rota SSE nunca usa dependência de banco com escopo de requisição.

---

## 9. Tarefas assíncronas (worker arq)

Arquivo: `backend/app/infra/worker.py`. Comando: `cd backend && uv run arq app.infra.worker.WorkerSettings` (em produção, `infra/prod/atendimento-worker.service`).

| Tarefa | Tipo | Quando roda | O que faz |
|---|---|---|---|
| `processar_conversa` (registrada com nome `processar_conversa`, `keep_result=0`, `timeout=300`) | Job sob demanda | Enfileirado pela API em cada mensagem nova, com atraso de `FILA_JANELA_S` (6 s) | Chama `ProcessarQuandoQuieto`: checa a janela de silêncio, pega a trava da conversa, executa `ProcessarConversa` (IA) e conclui. Ver seção 7. |
| `followup_cron` (`followup_automatico`) | Cron | A cada 5 min (minutos 0, 5, 10 ... 55); `unique=True`, `timeout=300 s`, `run_at_startup=False` | `EnviarFollowups`: acha leads parados que cumprem as regras do domínio (etapa, horas sem resposta, tentativas, intervalo, horário comercial UTC-3, dono = IA), pede à IA só a **redação** do texto (sem valores), envia pelo canal e registra a tentativa. Usa `TravaRedis` para não colidir com uma conversa em andamento. Devolve quantas mensagens enviou. |
| `retorno_ia_cron` (`retorno_ia`) | Cron | **A cada minuto**; `unique=True`, `timeout=120 s`, `keep_result=0`, `run_at_startup=False` | `RetornarIA` para cada conversa com o vendedor em que o cliente espera além do prazo da loja (`retorno_ia_minutos`, padrão 5; com a opção A mesmo que o vendedor tenha falado) ou, na opção B, em que ninguém escreveu depois da transferência (`retorno_calado_minutos`, padrão 15, com a loja aberta): devolve a conversa à IA, reavisa o vendedor e agenda a resposta (`espera`) ou envia a frase com a retomada ao cliente (`calado`). Janela de 12 h. Trava por conversa; devolve quantas tratou. Ver [apps/atendimento-handoff.md](apps/atendimento-handoff.md). |
| `varredura_sem_resposta_cron` (`varredura_sem_resposta`) | Cron | **A cada minuto**; `unique=True`, `timeout=240 s`, `keep_result=0`, `run_at_startup=False` | `VarrerSemResposta` (spec 031): acha conversas da IA cuja última mensagem do cliente está sem resposta há mais de 5 min (e há menos de 2 h; o aviso de espera do vigia não conta como resposta), da loja liberada, sob a trava da conversa, e aplica `RecuperarTurno` com a causa `sem_resposta`: 1ª vez a IA é chamada de novo; se já houve nova tentativa, o vendedor assume. No máximo 20 conversas por rodada. Devolve quantas tratou. Ver [apps/atendimento-handoff.md](apps/atendimento-handoff.md). |
| `retomada_horario_cron` (`retomada_horario`) | Cron | **A cada minuto**; `unique=True`, `timeout=240 s`, `keep_result=0`, `run_at_startup=False` | `RetomarAposHorario` (spec 034): na abertura do horário da IA, responde as conversas da IA que calaram fora dele (evento `ia_fora_do_horario` pendente, sem resposta, até 72 h), no máximo 20 por rodada, sob a trava da conversa, sem contar falha. Hook `ctx["retomada_horario"]` (padrão `composicao.criar_retomada_horario`) |
| `lembrete_visita_cron` (`lembrete_visita`) | Cron | **A cada minuto**; `unique=True`, `timeout=240 s`, `keep_result=0`, `run_at_startup=False` | `EnviarLembretesVisita` (spec 073): manda o lembrete das visitas à loja cujo `lembrete_em` chegou (conversa da IA, loja liberada e no horário da IA, sob a trava da conversa), grava como mensagem da IA e o evento `lembrete_visita`. Sem LLM. Hook `ctx["lembrete_visita"]` (padrão `composicao.criar_lembretes_visita`). Ver [apps/atendimento-handoff.md](apps/atendimento-handoff.md). |
| `sincronizar_erp_cron` (`sincronizar_estoque_erp`) | Cron | A cada 5 min; `unique=True`, `timeout=600 s`, `run_at_startup=False` | `SincronizarEstoqueErp.sincronizar_vencidas`: para cada loja com conexão ERP ativa cujo intervalo (padrão 15 min, por loja) venceu, lê o estoque no Mercado Phone **com a chave da própria loja** e substitui o `estoque_local` (só com leitura completa e válida). Loja sem chave é pulada; chave recusada grava `ultimo_status = chave_recusada` e mantém o estoque; sem `CHAVE_MESTRA_SEGREDOS` no servidor o ERP de todas as lojas fica desligado (um erro no log por processo). Devolve quantas lojas rodou. Desde a spec 038, **depois do estoque de cada loja** (qualquer que seja o resultado dele), roda `SincronizarTaxasErp`: lê `list_payment_methods` e, se a opção "Usar as taxas do cartão do ERP" estiver ligada, grava a tabela de taxas da loja; a falha de um lado nunca derruba o outro (nada de cron novo). Desde a spec 042 a leitura é traduzida pelas **regras de cadastro da loja** (`RepositorioCadastroErp`): o que ficou em dúvida vira fila de pendentes (não entra no estoque) e o relatório ganha `pendentes`, `pendentes_por_motivo` e `queda_forte`; a fila e os vistos são gravados mesmo quando a leitura é rejeitada. |
| `sugerir_cadastro_erp_cron` (`sugerir_cadastro_erp`) | Cron | A cada 5 min; `unique=True`, `timeout=300 s`, `keep_result=0`, `run_at_startup=False` | `SugerirPendentes` (spec 042): para até 50 itens pendentes do cadastro do ERP (sem sugestão, `teto`, ou `erro` de um dia anterior; mais antigos primeiro, sem as lojas que já gastaram o teto de hoje), pede ao modelo do cadastro (`CADASTRO_ERP_MODELO`, ou o `LLM_MODEL` da conversa quando vazio) o modelo, a marca, a capacidade, o estado e a cor; o código valida e grava a sugestão à parte (nunca mexe em preço, quantidade ou disponibilidade). Teto de `CADASTRO_ERP_TETO_DIARIO` (200) sugestões por loja por dia (dia de Brasília); `ErroLLM` vai para o log (`sugestao do cadastro falhou`), vira `erro` e só tenta de novo no dia seguinte (spec 055). Commit por item. Devolve quantas sugestões válidas gravou. Hook `ctx["sugerir_cadastro_erp"]` (padrão `sugestao_cadastro.criar_sugestao_cadastro_erp`). Ver [apps/cadastro-erp.md](apps/cadastro-erp.md). |
| `analisar_qualidade_cron` (`analisar_qualidade`) | Cron | **07h UTC = 04h de Brasília**; `unique=True`, `timeout=1800 s`, `keep_result=0`, `run_at_startup=False` | `AnalisarDia` sobre o dia anterior (calculado em `America/Sao_Paulo`): lê o `rastro_turno` das conversas reais de lojas liberadas, confere as 4 métricas por código (sem LLM, sem custo), grava `qualidade_*` e apaga o que passou de `QUALIDADE_DIAS` (90). Devolve quantas conversas analisou. Ver [apps/qualidade-ia.md](apps/qualidade-ia.md). |
| `executar_rodada_eval` (`keep_result=0`, `timeout=3600`, `max_tries=1`) | Job sob demanda | Enfileirado pela API em `POST /admin/eval/rodadas` (só depois do commit; job id `eval-rodada:<rodada>`) | Roda a rodada do eval de passo (`ExecutarRodada` com `ExecutorEvalPasso`, LLM real, teto de US$ 1,00; ~20 min), gravando cada item no banco com sessão curta. Só executa rodada `na_fila`. Uma rodada por vez por processo: ocupado, o job volta à fila (60 s) e termina. Ver [apps/curadoria-eval.md](apps/curadoria-eval.md). |
| `iniciar` (on_startup) | Ciclo de vida | Ao subir o worker | Cria engine/factory, o `ProcessarConversa` real (`criar_processador`, com o gancho de handoff), a `RecuperarTurno` (`criar_recuperacao_turno`, `ctx["recuperacao"]`) e o `ProcessarQuandoQuieto` (com a renovação da trava e a recuperação do turno). Se `ctx["processar"]` já existir (testes), usa o injetado. Também chama `MarcarInterrompidas` (`ctx["marcar_interrompidas"]`): a rodada do eval `rodando` vira `falhou` ("interrompida") e a `na_fila` há mais de 10 min vira `falhou` ("perdida na fila", sem contar no limite; `PedirRodada` faz a mesma limpeza ao pedir uma rodada nova); erro ali vai para o log e não derruba o worker. |
| `encerrar` (on_shutdown) | Ciclo de vida | Ao parar | `engine.dispose()`. |

Pontos de atenção:

- Os crons montam o seu estado de forma **preguiçosa** (na primeira rodada, via `ctx["followup"]` / `ctx["sincronizar_erp"]` / `ctx["retorno_ia"]` / `ctx["varredura_sem_resposta"]` / `ctx["retomada_horario"]` / `ctx["lembrete_visita"]` / `ctx["analisar_qualidade"]` / `ctx["sugerir_cadastro_erp"]`), e podem criar um **segundo engine** se `iniciar` não tiver rodado antes (`ctx["factory"]` ausente). Em produção `iniciar` roda primeiro e o `factory` é reaproveitado.
- O `WorkerSettings` define `max_jobs = Settings.worker_max_jobs` (40 por padrão; env `WORKER_MAX_JOBS`, mínimo 1; spec 022), lido na importação do módulo. Define `job_timeout = 300` explícito (spec 031; o mesmo valor do padrão do arq, agora com o tempo-limite interno do turno de 240 s por baixo), mas não `max_tries` nem `health_check`: valem os padrões do arq 0.28. Com 40 vagas e um worker só, a espera por vaga some até ~40 conversas ao mesmo tempo; acima disso a fila volta. Cada conversa passa quase todo o tempo esperando o LLM sem segurar conexão do banco (ver 13.2). Se o job levantar exceção, o arq pode tentar de novo (`max_tries` padrão); a idempotência vem do cursor da transcrição e da trava. Ver seção 13.
- Não há worker para o Instagram (canal não ligado) nem job periódico de limpeza de mídias.
- O **backup diário** e a **atualização semanal dos IPs da Cloudflare** não são tarefas do arq: são timers do systemd (`atendimento-backup.timer`, `atendimento-cloudflare-ips.timer`) que rodam scripts de shell como root na VPS (ver seção 12).
- Mais workers: basta subir mais processos `arq`; a fila e a trava são compartilhadas no Redis (ver [black-friday.md](black-friday.md) e `infra/k6/`).

---

## 10. Integrações externas

| Serviço | Adaptador (`backend/app/...`) | Porta (`application`) | Para quê | Como é testado sem custo |
|---|---|---|---|---|
| Anthropic (Claude) | `adapters/outbound/llm/anthropic_adapter.py` (`AnthropicAdapter`: modelo principal + reserva, prompt caching, fallback server-side só no Sonnet) | `LLMPort` (`application/llm.py`) | Conversa, leitura de imagem, redação de follow-up, observações do resumo | `FakeLLM` (`llm/fake.py`); testes do SDK com `MockTransport` injetado; conftest zera `ANTHROPIC_API_KEY` |
| OpenAI (chat) | `adapters/outbound/llm/openai_adapter.py` (`OpenAIAdapter`, Chat Completions via `httpx`) | `LLMPort` | Segundo provedor (`LLM_PROVIDER=openai`) | `respx`/transporte simulado; conftest força `LLM_PROVIDER=anthropic` |
| LLM simulado (carga) | `adapters/outbound/llm/simulado.py` (`LLMSimulado`) | `LLMPort` | Teste de carga k6 (`LLM_FAKE_LATENCIA_MS`), sem custo | É o próprio simulado; nunca ligar em produção |
| OpenAI STT | `adapters/outbound/audio/stt_openai.py` (`STTOpenAI`) | `STTPort` (`application/audio_entrada.py`) | Transcrever áudio do cliente | `stt_fake.py`; HTTP simulado |
| OpenAI TTS | `adapters/outbound/audio/tts_openai.py` (`TTSOpenAI`) | `TTSPort` (`application/audio_saida.py`) | Responder em voz (só se houver `OPENAI_API_KEY`) | `tts_fake.py`; HTTP simulado |
| Evolution API (WhatsApp) | `adapters/outbound/canal/evolution_api.py` (`EvolutionGateway`) e `canal/evolution.py` (`EvolutionAdapter`) | `WhatsAppGateway` e `CanalPort` (`application/whatsapp.py`, `application/canal.py`) | Instância por loja (`loja-<uuid>`), QR, número conectado, logout (desvincular), envio, download de mídia, `fromMe` | Gateway/canal falsos nos testes; fixtures de payload em `tests/fixtures/evolution`; integração com a Evolution real só manual |
| Redis (ecos enviados) | `adapters/outbound/canal/enviadas.py` (`RegistroEnviadasRedis`) | `RegistroEnviadas` | Ignorar o eco das mensagens que a própria API enviou | Redis de teste (integração) / memória |
| Instagram / Meta | `adapters/outbound/canal/instagram.py` (`InstagramAdapter`) + `adapters/inbound/instagram/` | `CanalPort` | Canal futuro (não ligado) | Fixtures em `tests/fixtures/instagram` e transporte HTTP falso |
| Mercado Phone (ERP, via MCP) | `adapters/outbound/mercadophone/` (`ClienteMercadoPhone`, `FonteEstoqueMercadoPhone`, `PedidoMercadoPhone`, `ConferenciaItemMercadoPhone`, `LeitorVendedoresMercadoPhone`); um cliente por loja em `infra/mercadophone.py` (`ClientesMercadoPhonePorLoja`, chave cifrada em `credencial_erp`; a mesma `FontesErpMercadoPhone` serve estoque e taxas) | `FonteEstoqueErp`, `FontesErpPorLoja`, `FonteTaxasErp` e `FontesTaxasPorLoja` (spec 038, `ler_formas_pagamento`), `ProvedorCliente`, `PedidoPort`, conferência de item, `LeitorVendedoresErp` | Sincronizar estoque, conferir SKU ao vivo, exportar lead/orçamento, importar vendedores | `tests/mercadophone_falso.py`; suíte de contrato; `scripts/mercadophone_smoke.py --email` é só leitura e usa a chave da loja (manual) |
| ERP simulado | `adapters/outbound/estoque/erp_simulado.py` (`ErpSimuladoAdapter`) + `services/erp-mock/` | `EstoquePort` | Contrato de estoque e testes de resiliência | `tests/erp_falso.py`; testes marcados `erp` pulam se `localhost:8090` estiver fora |
| Postgres | `adapters/outbound/db/*` (SQLAlchemy async) | `Repositorio*` (várias, em `application/...`) | Persistência | Postgres de teste na porta 5433 (tmpfs, banco isolado por teste); testes `@pytest.mark.integration` pulam se estiver fora (no CI, `EXIGIR_INTEGRACAO=1` os torna obrigatórios) |
| Redis (fila, sessão, pub/sub) | `infra/fila.py`, `adapters/outbound/barramento/redis.py`, `adapters/outbound/auth/sessoes.py` e `limite.py` | `AgendadorConversas`, `TravaConversa`, `BarramentoMensagens`, `Sessoes`, `LimiteTentativas` | Debounce, trava, eventos, login | Versões em memória (`AgendadorEmMemoria`, `TravaEmMemoria`, `barramento/memoria.py`) e testes de integração |
| Disco local | `adapters/outbound/midia/disco.py` | `ArmazenamentoMidia` | Mídias do cliente e áudios gerados | Pasta temporária |
| Cloudflare Turnstile | `adapters/outbound/auth/turnstile.py` (`TurnstileCloudflare`, `siteverify` por `httpx`, timeout de 5 s) | `VerificadorHumano` (`application/auth/portas.py`) | Confirmar no servidor que o login veio de uma pessoa | `VerificadorHumanoMemoria` e transporte HTTP simulado; sem `TURNSTILE_SECRET` a dependência devolve `None` |
| Cloudflare R2 e Healthchecks (backup) | **Não passam pelo `app`**: `infra/prod/backup.sh` usa o `rclone` (remoto `crypt` em cima do R2) e `curl` no Healthchecks | (sem porta: é shell, fora das camadas) | Backup diário criptografado do banco e das mídias, com aviso se falhar | `backend/tests/unit/test_backup_sh.py` e `test_restaurar_sh.py`, com `rclone`/`docker`/`curl` falsos (ver [apps/infra.md](apps/infra.md)) |

**Regra de custo (CLAUDE.md, regra 6):** testes nunca chamam API paga. `backend/tests/conftest.py` zera `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` e `MERCADOPHONE_API_KEY` e força `LLM_PROVIDER=anthropic` e os modelos padrão. Eval com LLM real só com `--confirmo-custo` e OK explícito do usuário.

---

## 11. Configuração por ambiente

### 11.1 Backend: todas as variáveis de `backend/app/infra/settings.py`

A classe `Settings` (pydantic-settings) lê o ambiente e o arquivo `.env` (`../.env` rodando de `backend/`, e `.env` rodando da raiz; o último vence). `extra="ignore"`: variáveis desconhecidas são ignoradas. O nome da variável é o nome do campo em maiúsculas. A coluna ".env.example" diz se a variável aparece no arquivo de exemplo.

| Variável | Padrão no código | Para quê | .env.example |
|---|---|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://atendimento:atendimento@localhost:5432/atendimento` | Postgres principal | sim |
| `TEST_DATABASE_URL` | `postgresql+asyncpg://teste:teste@localhost:5433/teste` | Postgres dos testes de integração (cada teste cria um banco isolado) | sim |
| `REDIS_URL` | `redis://localhost:6379/0` | Fila arq, trava, sessões, pub/sub | sim |
| `FILA_JANELA_S` | `6.0` | Debounce: segundos sem mensagem nova antes de a IA responder (era 10 até a spec 022) | sim (comentada) |
| `WORKER_MAX_JOBS` | `40` | Conversas (jobs) que cada worker atende ao mesmo tempo; inválido (0, negativo, texto) impede o worker de subir. Cada conversa chama o LLM: confira o limite da conta antes de subir | sim (comentada) |
| `FILA_MAX_DESCARTES` | `2` | Respostas seguidas que podem ser descartadas porque o cliente escreveu durante a geração | sim (comentada) |
| `FILA_TRAVA_TTL_S` | `300.0` | Validade da trava de conversa (expira sozinha se o worker morrer); cobre o turno inteiro (era 120 s até a spec 031) | **não** |
| `FILA_TRAVA_RENOVACAO_S` | `60.0` | De quanto em quanto tempo o turno renova a trava enquanto roda (spec 031) | **não** |
| `MENSAGEM_PARTE_LIMITE` | `200` | Caracteres a partir dos quais a resposta da IA sai em até 4 mensagens (M27; 300 e 3 até a spec 066). Evals e testes não passam limite: a resposta sai inteira | sim (comentada) |
| `MENSAGEM_PAUSA_S` | `1.5` | Pausa, com o "digitando..." no WhatsApp, entre as partes de uma resposta (M27) | sim (comentada) |
| `LLM_PROVIDER` | `anthropic` (`anthropic` ou `openai`) | Provedor da conversa | sim |
| `LLM_MODEL` | `claude-sonnet-5-5` | Modelo principal | sim |
| `LLM_FALLBACK_MODEL` | `claude-haiku-5-5` | Modelo de reserva (429/5xx/rede); igual ao principal desliga a reserva | sim |
| `LLM_EFFORT` | `low` | Anthropic: `effort`; OpenAI: `reasoning_effort` (só modelos de raciocínio) | sim |
| `CADASTRO_ERP_MODELO` | vazio (usa `LLM_MODEL`) | Modelo que sugere o cadastro dos pendentes do ERP (spec 042); vazio = o modelo da conversa (spec 055); se definido, do mesmo provedor de `LLM_PROVIDER` e com preço em `app/domain/precos.py` | sim (comentada) |
| `CADASTRO_ERP_TETO_DIARIO` | `200` | Sugestões da IA por loja por dia (spec 042); passou disso espera o dia seguinte | sim (comentada) |
| `ANTHROPIC_API_KEY` | vazio (`None`) | Chave da Anthropic. Sem ela o LLM falha com `LLMNaoConfigurado` e a conversa vira handoff `falha_llm`. | sim (vazia) |
| `LLM_FAKE_LATENCIA_MS` | `None` | **Só carga**: liga o LLM simulado (texto fixo, sem custo) com essa latência. Tem precedência sobre as chaves. Nunca em produção. | sim (comentada) |
| `LLM_FAKE_JITTER_MS` | `0` | Variação (± ms) da latência simulada | sim (comentada) |
| `OPENAI_API_KEY` | vazio | Chave da OpenAI: áudio (STT/TTS) e, se `LLM_PROVIDER=openai`, a conversa. Sem chave: sem áudio. | sim (vazia) |
| `STT_MODEL` | `gpt-4o-mini-transcribe` | Modelo de transcrição | sim |
| `TTS_MODEL` | `gpt-4o-mini-tts` | Modelo de voz | sim |
| `TTS_VOZ` | `cedar` | Voz da resposta em áudio | sim |
| `MIDIA_DIR` | `./.midias` | Pasta das mídias (relativa ao cwd; fora do git) | sim |
| `MIDIA_MAX_BYTES` | `10485760` (10 MB) | Limite por arquivo enviado | sim |
| `API_PUBLICA_URL` | `http://localhost:8000` | Base pública da API: prefixo das `midia_url` de mídia que chega pelo WhatsApp e das respostas em áudio | sim |
| `EVOLUTION_API_URL` | `http://localhost:8080` | Endereço da Evolution | sim |
| `EVOLUTION_API_KEY` | `troque-esta-chave` | Chave da Evolution (`AUTHENTICATION_API_KEY` no compose) | sim |
| `EVOLUTION_WEBHOOK_URL` | `http://host.docker.internal:8000/webhooks/evolution` | URL do webhook vista de dentro do container da Evolution | sim |
| `EVOLUTION_WEBHOOK_TOKEN` | `troque-este-token` | Segredo do webhook (`X-Webhook-Token` ou `?token=`) | sim |
| `WHATSAPP_ECO_GRACA_S` | `0.5` | Espera antes de tratar um `fromMe` desconhecido como do vendedor (corrida com o retorno do envio) | sim |
| `PAINEL_URL` | `http://localhost:3000` | Base do link `/conversas?lead=<id>` mandado ao vendedor no handoff | sim |
| `MERCADOPHONE_MCP_URL` | `https://platform.mercadophone.tech/mcp/platform/` | Servidor MCP do ERP (não é segredo) | sim |
| `CHAVE_MESTRA_SEGREDOS` | vazio | Chave Fernet (segredo) que cifra as chaves do Mercado Phone por loja no banco (M36). Vazia ou inválida = cofre indisponível: salvar chave dá 409 e o ERP de todas as lojas fica desligado (sync, conferência e exportação não fazem nada). Perdê-la = todos colarem a chave de novo. | sim (vazia) |
| `QUALIDADE_DIAS` | `90` | Dias que a análise de qualidade da IA fica no banco | sim |
| `QUALIDADE_RESPOSTAS_ATE_O_PRECO` | `2` | Respostas até o primeiro preço antes de `preco_demorou` | sim |
| `QUALIDADE_FERRAMENTAS_POR_TURNO` | `4` | Ferramentas num turno acima das quais `ferramentas_demais` acusa | sim |
| `QUALIDADE_REPETICOES_LOOP` | `2` | Repetições da mesma chamada no turno para `loop_de_ferramenta` | sim |
| `QUALIDADE_FATOR_CUSTO` | `2` | Custo do dia acima de N vezes a mediana do modelo = `custo_alto` | sim |
| `QUALIDADE_AMOSTRA_MINIMA_CUSTO` | `20` | Conversas do modelo nos 30 dias anteriores para a mediana valer | sim |
| `SESSAO_TTL_HORAS` | `168` | Validade da sessão e do cookie (renovada a cada uso) | sim |
| `COOKIE_SECURE` | `false` | Cookie só por HTTPS. **Ligar em produção.** | sim |
| `LOGIN_MAX_FALHAS_EMAIL` | `5` | Falhas por e-mail na janela antes de bloquear | sim |
| `LOGIN_MAX_FALHAS_IP` | `20` | Falhas por IP na janela | sim |
| `LOGIN_JANELA_MIN` | `15` | Janela (min) do limite, contada da primeira falha | sim |
| `CONFIAR_PROXY` | `false` | Usa o `X-Real-IP` (e, sem ele, o `X-Forwarded-For`) para achar o IP do cliente (só atrás do Caddy) | sim |
| `TURNSTILE_SECRET` | vazio | Segredo do Turnstile (Cloudflare) conferido no servidor a cada login; vazio = login sem verificação. Só ligar depois de o painel ter a chave pública ([apps/auth.md](apps/auth.md)) | sim (comentada) |
| `SEED_SENHA_DEMO` | vazio | Senha do login `demo@atendimento.local` criado pelo seed; vazia = o seed pula o usuário | sim (com valor de dev) |
| `CORS_ORIGINS` | `http://localhost:3000` | Origens do painel liberadas no CORS (separadas por vírgula; com cookie, liste a origem exata) | sim |

`MERCADOPHONE_API_KEY` saiu das settings no M36 (a chave é por loja, em `credencial_erp`); só `scripts/migrar_chave_erp.py` lê a variável antiga, uma vez, na transição. Ver [deploy-vps.md](deploy-vps.md).

Variáveis lidas **fora** da classe `Settings`:

| Variável | Onde | Para quê |
|---|---|---|
| `EXIGIR_INTEGRACAO` (=`1`) | `backend/tests/integration/conftest.py`; definida no CI | Em vez de pular, falha o teste de integração se o banco/Redis de teste estiver fora |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_TEST_USER`, `POSTGRES_TEST_PASSWORD` | `infra/docker-compose.yml` | Credenciais dos containers Postgres (têm padrão) |
| `EVOLUTION_IMAGE`, `EVOLUTION_DB_PASSWORD` | `infra/docker-compose.yml` | Imagem e senha do banco interno da Evolution |
| `API_HOST_IP` | compose (`extra_hosts`; `infra/dev.sh` não define mais) | Padrão `host-gateway` (API no mesmo host do Docker, caso do WSL). Só defina se a API rodar fora desse host, ex.: no Windows |
| `ERP_MOCK_URL`, `ERP_MOCK_TOKEN`, `ERP_MOCK_LATENCIA_MS`, `ERP_MOCK_ERRO_PCT`, `ERP_MOCK_SEED` | `.env.example`, compose e `services/erp-mock/app/config.py` | ERP simulado (`ERP_MOCK_URL` e `ERP_MOCK_TOKEN` são lidos pelos testes/contrato, não pelo `Settings`) |
| `WORKERS`, `RATE_POR_MIN`, `DURACAO_S` | `infra/k6/rodar_carga.sh` | Parâmetros do teste de carga |

### 11.2 Comparação com o `.env.example` (divergências)

| Item | Situação |
|---|---|
| `FILA_TRAVA_TTL_S`, `FILA_TRAVA_RENOVACAO_S` | Existem em `Settings` e **não** estão no `.env.example`. |
| `.env.example` com variáveis que o `Settings` não conhece | `POSTGRES_*`, `EVOLUTION_IMAGE`, `EVOLUTION_DB_PASSWORD`, `ERP_MOCK_*`, `NEXT_PUBLIC_API_URL`: legítimas (compose, erp-mock e build do frontend), não são erro. |
| `LLM_FAKE_*`, `CADASTRO_ERP_*`, `FILA_*`, `MENSAGEM_*`, `TURNSTILE_SECRET` | No exemplo estão comentadas (usam o padrão do código; o Turnstile fica desligado). |
| Padrões divergentes | Nenhum: todos os valores do exemplo coincidem com os padrões do código. `SEED_SENHA_DEMO=demo-senha-dev-123` é valor de **desenvolvimento** commitado de propósito (o `.env` real é ignorado pelo git; `git ls-files` só lista `.env.example`). |
| Valores "troque-..." | `EVOLUTION_API_KEY=troque-esta-chave` e `EVOLUTION_WEBHOOK_TOKEN=troque-este-token` são padrões **também no código**; subir produção sem trocar deixa o webhook com token conhecido. |
| context.md | Cita `NEXT_PUBLIC_LOJA_ID` (decisão de 2026-11-20, "até existir login"); a variável **não existe mais** no código (o login resolveu a loja). |

### 11.3 Frontend

| Variável | Padrão | Para quê |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` (em `frontend/src/lib/api/cliente.ts`) | Base da API vista **pelo navegador**. É lida **no build** (variáveis `NEXT_PUBLIC_*` são embutidas no JavaScript), então mudar exige novo build. Em produção vale `/api` (o `cd.yml` define antes de `npm run build`, no runner do GitHub). |
| `NEXT_PUBLIC_TURNSTILE_SITE_KEY` | vazio (sem ela o login não mostra o widget) | Chave **pública** do Turnstile, embutida no JavaScript no build. Em produção vem da variável (não segredo) `NEXT_PUBLIC_TURNSTILE_SITE_KEY` do ambiente `producao` do GitHub, repassada no passo "Build do painel" do `cd.yml`. Não está no `.env.example`. |

São as duas variáveis `NEXT_PUBLIC_*` usadas em `frontend/src` (conferido por busca). `next.config.ts` não define `rewrites`: o proxy `/api` é feito pelo Caddy, não pelo Next. O CORS da API (`CORS_ORIGINS`) precisa da origem do painel no desenvolvimento (`http://localhost:3000`).

---

## 12. Infraestrutura local e de produção

### Local (desenvolvimento)

| Peça | Como sobe | Porta |
|---|---|---|
| Postgres dev, Postgres de teste (tmpfs), Redis, Evolution (+ banco e Redis próprios), ERP simulado | `bash infra/dev.sh up` (`down`, `logs`, `ps`, `reset`), no WSL, da raiz do repo (`~/projetos/ps-power`) | 5432, 5433, 6379, 8080, 8090 |
| API | `cd backend && uv run uvicorn app.main:app --host 0.0.0.0 --reload --reload-dir app --timeout-graceful-shutdown 3` | 8000 |
| Worker | `cd backend && uv run arq app.infra.worker.WorkerSettings` | (sem porta) |
| Painel | `cd frontend && npm run dev` | 3000 |

`0.0.0.0` é necessário para a Evolution (em Docker) alcançar o webhook; a API roda no mesmo host do Docker (WSL ou Linux), então a Evolution usa o `host-gateway` padrão do compose e o `dev.sh` não descobre mais o IP do Windows (`API_HOST_IP` só serve para uma API fora desse host). O repositório de desenvolvimento fica no ext4 do WSL (`~/projetos/ps-power`); o deploy não sai mais da máquina do dono (o clone em `D:\` e o `deploy.ps1` foram aposentados: o CD roda no GitHub). O Compose tem blocos comentados de `backend`/`worker`/`frontend` (placeholders): **a API, o worker e o painel não rodam em container**, nem em dev nem em produção.

### Produção (VPS)

Um domínio só: o **Caddy** termina o HTTPS, serve o painel (`next start`, 127.0.0.1:3000) em `/` e a API (uvicorn, 127.0.0.1:8000) em `/api/*` (o prefixo é removido; `flush_interval -1` para o SSE). API, worker e painel são três unidades **systemd** (`infra/prod/atendimento-*.service`); Postgres, Redis e Evolution seguem em Docker com portas presas em `127.0.0.1` (o job Infra do CI falha se alguma porta de produção sair de 127.0.0.1, porque portas do Docker passam por cima do ufw). O deploy é **só pelo botão manual** (Actions > CD > Run workflow; o merge na `main` **não** publica desde 2026-12-19, spec 064): o CD (`.github/workflows/cd.yml`) builda o painel no runner com `NEXT_PUBLIC_API_URL=/api`, envia o pacote por SSH ao receptor da VPS (`infra/prod/receber-deploy.sh`, só aceita `versao` e `implantar`), cria release novo e faz rollback automático se API ou painel não responderem (`deploy-remoto.sh`). O botão sempre publica; o eval de passo real roda antes só se a conversa da IA mudou (modo `automatico`; `forcar` e `pular` mandam) (ver [apps/infra.md](apps/infra.md) e [deploy-vps.md](deploy-vps.md)).

**Cloudflare, backup e firewall (M37, spec 027; tudo ligado pelo dono em [deploy-vps.md](deploy-vps.md), seção 8, e opcional: sem os arquivos novos o Caddy age como antes).**

- **Proxy da Cloudflare na frente.** O `Caddyfile` importa, por *glob* (sem arquivo, o Caddy só avisa e segue), `/etc/caddy/cloudflare/*.caddy` (o `ips.caddy` gerado pelo `cloudflare-ips.sh`: `trusted_proxies` com as faixas da Cloudflare e `client_ip_headers CF-Connecting-IP`) e `/etc/caddy/origem/*.caddy` (o certificado Origin CA do dono, para o modo SSL Full (strict)). A rota `/api` repassa o IP real em `X-Real-IP` (`header_up X-Real-IP {client_ip}`), que a API lê com `CONFIAR_PROXY=true`.
- **Firewall só para a Cloudflare.** O `cloudflare-ips.sh` (instalado pelo deploy em `/usr/local/sbin/cloudflare-ips` e chamado toda semana pelo timer) baixa as faixas oficiais, valida, regrava o trecho do Caddy e deixa 80/443 abertas **só** para elas no `ufw`; o SSH não é tocado. O dono roda antes `cloudflare-ips --so-caddy` (só o Caddy, sem `ufw`) para ligar a nuvem laranja com os IPs reais já visíveis; o `cloudflare-ips` completo (que fecha o `ufw` e grava a marca `ufw-fechado`) vem por último. O service chama `--timer`, que só mexe no `ufw` se a marca existir, e só age se a pasta `/etc/caddy/cloudflare` existir.
- **Backup diário no R2.** O timer `atendimento-backup.timer` (3h de Brasília) roda `infra/prod/backup.sh`: `pg_dump -Fc` do container direto para o `rclone` (remoto `crypt`, criptografia na VPS), `rclone sync` das mídias (o apagado vai para `midias-removidas/<data>/`), retenção decidida por `backend/scripts/backup_retencao.py` e ping no Healthchecks (`/start`, sucesso ou `/fail`). `restaurar.sh` restaura num banco de conferência (padrão) ou, com `--sobre-producao CONFIRMO`, por cima da produção.
- **Deploy instala os timers.** O `deploy-remoto.sh` copia `*.service` e `*.timer` do release para o systemd, instala o `cloudflare-ips.sh` e liga cada timer (`enable --now`; falha só avisa).

```mermaid
graph TD
    NAV["Navegador / WhatsApp"] -->|"https"| CF["Cloudflare (proxy, Turnstile, WAF)"]
    CF -->|"so as faixas da Cloudflare passam no ufw"| CADDY["Caddy (Origin CA)"]
    CADDY -->|"X-Real-IP = CF-Connecting-IP"| API["API 127.0.0.1:8000"]
    CADDY --> PAINEL["Painel 127.0.0.1:3000"]
    API -->|"siteverify"| TS["Turnstile"]
    T1["timer 3h: backup.sh"] -->|"pg_dump + rclone (crypt)"| R2[("R2: banco/, midias/, midias-removidas/")]
    T1 -->|"/start, ok, /fail"| HC["Healthchecks"]
    T2["timer semanal: cloudflare-ips.sh"] -->|"ips.caddy + ufw"| CADDY
```

### CI (`.github/workflows/ci.yml`) e CD (`.github/workflows/cd.yml`)

O CI dispara só em `push` (sem `pull_request`). O job `mudancas` roda `backend/scripts/mudancas.py ci` e liga só os jobs das pastas que mudaram; **job pulado conta como verde**. Mudar `ci.yml` ou o `mudancas.py` liga todos. Fora do `ci.yml`, o `prova.yml` (check `Prova`, spec 074) roda em `pull_request` e confere a seção `## Prova` do corpo do PR; prova, travas do Claude Code e retro estão em [apps/fluxo-dev.md](apps/fluxo-dev.md).

| Job | Roda quando muda | O que roda |
|---|---|---|
| Mudanças | sempre | decide as quatro saídas (`backend`, `frontend`, `erp-mock`, `infra`) |
| Backend | `backend/`, `infra/prod/` (inteira: Caddyfile, scripts de backup e de IPs, units; os testes dela moram no backend), `.github/workflows/cd.yml` e `prova.yml`, `.claude/hooks/`, `.claude/settings.json`, `.claude/skills/`, `.claude/agents/`, `CLAUDE.md`, `docs/retro.md`, `frontend/src/lib/api/openapi.json`, `services/erp-mock/app/dados/` | Postgres 16 e Redis 7 como serviços; `ruff check`, `ruff format --check`, `mypy app evals`, `lint-imports`, `pytest` completo (com integração obrigatória) e `python -m evals.passo --modo fake` (M45: substitui o eval fake e o roteiro da Power fake) |
| Frontend | `frontend/` | Node 24; `npm run lint`, `typecheck`, `npm test -- --run`, `npm run build` |
| ERP mock | `services/erp-mock/` | `ruff`, `mypy app tests`, `pytest` |
| Infra | `infra/`, `.env.example`, `.github/workflows/` | `docker compose config -q` (dev e produção), checagem de portas em 127.0.0.1, `shellcheck infra/prod/*.sh` |

```mermaid
graph LR
    PUSH["push"] --> CI["CI: mudancas + jobs por pasta"]
    CI -. "nao dispara o CD" .-> CD["CD: cd.yml"]
    BOTAO["botao manual: ref e eval (unico gatilho)"] --> CD
    CD -->|"mudancas.py cd --manual (sempre implanta)"| ROT{"conversa da IA mudou?"}
    ROT -- sim --> REAL["eval de passo real (LLM paga, teto US$ 1,00, so avisa)"]
    ROT -- nao --> BUILD
    REAL --> BUILD["build do painel e pacote"]
    BUILD -->|"ssh implantar"| VPS["receptor + deploy-remoto.sh na VPS"]
```

Detalhes: [apps/infra.md](apps/infra.md) e [deploy-vps.md](deploy-vps.md). Teste de carga: `infra/k6/README.md`. Plano de capacidade e Black Friday: [black-friday.md](black-friday.md).

---

## 13. Decisões de arquitetura principais e pegadinhas transversais

### 13.1 Decisões principais

Registro completo (com data e motivo): [context.md §10](../context.md). As que mais moldam o sistema:

| Decisão | Resumo |
|---|---|
| Código decide, LLM conversa | Preço, troca, parcelas, desconto, trava de qualificação e etapa do kanban são funções do domínio; o LLM só chama ferramentas e redige. `consultar_estoque` nunca devolve preço. |
| Clean Architecture com `import-linter` | Contratos no CI protegem o domínio e a aplicação. |
| Fila com debounce + trava | `_job_id = conversa:{id}:{ts_ms}` (o arq não substitui job adiado) e `TravaRedis`; debounce de 6 s (era 10 s) e descarte de resposta velha (até 2 seguidas). |
| Transcrição do LLM só por acréscimo | Preserva o cache do prefixo do prompt; desde a spec 070 o estado da ficha **não é gravado**: é montado uma vez por turno e vai logo depois da fala do cliente nas mensagens enviadas (antes entrava como mensagem `system` gravada no meio da conversa). |
| Idempotência por `(canal, id_externo)` | Webhook duplicado não duplica mensagem. |
| Handoff determinístico | Resumo = campos da ficha + 2-3 frases do LLM (opcionais); distribuição por déficit com `pg_advisory_xact_lock` por loja; falha de aviso não desfaz a atribuição. |
| Estoque sincronizado, não consultado ao vivo | O ERP é lido por cron para `estoque_local`; só o SKU que vira proposta é conferido ao vivo. |
| Multi-loja + login por loja | Toda rota `/lojas/{id}` exige a sessão da própria loja; sessão em cookie `HttpOnly` com token opaco no Redis. Desde a spec 046 o login tem papel (gerente ou vendedor) na sessão, e a rota nasce só do gerente. |
| Cliente TypeScript gerado do OpenAPI | Contrato único backend/painel, guardado por teste. |
| Tudo sem API paga nos testes | Fakes e transportes simulados; eval real exige confirmação de custo. |
| Fluxo SDD + TDD multiagente | Specs em `docs/specs/`, `/executar` e `/revisar` (context.md §10, 2026-11-30). |

### 13.2 Pegadinhas e dívidas transversais

Itens verificados no código nesta geração da documentação:

- **Instagram não está ligado.** Adaptador de saída e normalizador de entrada existem, mas não há rota (`main.py`) nem canal em `_criar_canais`. Uma conversa com `canal=instagram` (`Canal.INSTAGRAM` existe na enumeração) quebraria ao responder (`CanalNaoConfigurado`). Qualquer ligação futura exige rota, composição e vínculo conta-loja ([instagram.md](instagram.md)).
- **`ErpSimuladoAdapter` não é usado na composição.** `adapters/outbound/estoque/erp_simulado.py` só aparece em testes de contrato e no caso marcado `erp`; o agente lê do banco/planilha e do Mercado Phone. O context.md §4.2 ainda o lista entre os adaptadores de estoque.
- **Contratos do import-linter cobrem só o miolo.** `adapters/inbound/http/*` importa `app.infra.dependencias`/`settings`, e `infra` importa adaptadores. Nada impede `inbound` de importar `outbound`, nem um adaptador de importar outro.
- **Timeouts desalinhados no worker (superado pela spec 031).** Hoje a trava vale 300 s e é renovada a cada 60 s, o `job_timeout` é 300 s explícito e o turno tem tempo-limite interno de 240 s; o texto a seguir descreve o estado anterior: `FILA_TRAVA_TTL_S` = 120 s, mas o job herda o `job_timeout` padrão do arq (300 s, não configurado). Um turno que dure mais que 120 s perde a trava (outro worker poderia entrar na mesma conversa); a proteção real é o cursor da transcrição, não a trava. Também não há `max_tries` explícito (`max_jobs` passou a ser explícito na spec 022).
- **Rotas públicas sensíveis a abuso.** `GET /midias/{nome}` não tem login nem limite de taxa. O chat web deixou de ser público no M17 (`/lojas/{loja}/simulador/...` exige login e sessão registrada), então anônimos não consomem mais LLM pago; um login válido ainda não tem limite de taxa nas mensagens do Simulador. `/docs`, `/redoc` e `/openapi.json` ficam públicos (em produção, em `/api/docs`). O webhook aceita o token também em `?token=` (query pode aparecer em logs de proxy).
- **Padrões inseguros que dependem do operador.** `EVOLUTION_API_KEY`, `EVOLUTION_WEBHOOK_TOKEN` e `COOKIE_SECURE=false` têm padrão de desenvolvimento; `CONFIAR_PROXY` tem de ser ligado só atrás do Caddy (sem proxy, qualquer um forja o IP). Nenhum segredo real está versionado (`.env` ignorado; só `.env.example`, com valores de dev como `SEED_SENHA_DEMO`).
- **Exceções não mapeadas viram 500 sem o corpo padrão `{"erros": [...]}`** e não há middleware de logging/ID de requisição.
- **Pausa do vendedor no celular é "provisória".** `get_pausar_ia` usa `PausarIAProvisorio` (documentado como "sera religada ao handoff (#32)"): define `dono=vendedor` sem atribuir quem falou. O handoff completo (`CasosHandoff`) é outro caminho.
- **Fusos e relógios.** O "dia" de negócio é UTC-3 fixo (`hoje_brasil`, `_BRASILIA`), sem tzdata; as métricas usam America/Sao_Paulo (context.md §10). Dois relógios coexistem no agente (monotônico e de parede); a fila usa relógio de parede (`RelogioParede`) por ser comparável entre processos.
- **Divergências do context.md com o código.** Diagrama da §4 fala em buffer de ~4 s (o padrão atual é 6 s, `FILA_JANELA_S`); a §5 cita TanStack Query (não usado); menciona `NEXT_PUBLIC_LOJA_ID` (removido); o `Settings` tem `LLM_PROVIDER=openai` com modelos `gpt-*` documentados só no `.env.example`. O context.md é a fonte da verdade do plano, mas o **código vence** em caso de conflito.
- **Mídia em disco local.** `ArmazenamentoMidiaDisco` grava em `MIDIA_DIR` (em produção, symlink para `/opt/atendimento/shared/midias`); não escala para vários servidores sem trocar a porta por S3/R2 (decisão registrada, sem implementação). O R2 já é usado, mas só como **backup** das mídias (`rclone sync`, M37), não como armazenamento.
- **Compose sem backend/worker/frontend.** O repositório não tem Dockerfile da API; produção depende de systemd e `uv run --no-sync`. Containerizar é trabalho futuro.
- **Negociação e preço seguro (M35, spec 024).** Dentro do turno: `liberar_desconto` libera o degrau na hora quando o preço do aparelho já foi mostrado (antes esperava a ficha); o teto de desconto pode ser % do preço (`regras_preco.desconto_teto_pct`, migration 0019); a ferramenta nova `comparar_concorrente` compara o valor citado pelo cliente com o nosso Pix (`decidir_concorrente`) e o gancho `ameaca` (entrada, verificador e saída) responde a "vou embora" com contraproposta ou vendedor, sem pergunta de cadastro (o `pergunta_final` também se cala). A troca é limitada ao menor preço de venda do modelo (`troca_limite.py`), `consultar_preco`/`registrar_usado` trazem `sem_troca` ao lado de `com_troca`, e a `validacao_saida` apaga "não temos <modelo>" quando o estoque tem (evento `saida_corrigida` tipo `negou_estoque`). A recomendação respeita a marca pedida (`sem_marca`) e só mostra "mais em conta" a pedido. Os ganchos de saída passam a ser `preco_pedido`, `ameaca`, `cor_mais_barata`, `troca_presumida`, `repeticao.depois`, `retorno`, `pergunta_final` e `validacao_saida`; os verificadores, `preco_pedido.falta`, `ameaca.falta`, `cor_mais_barata.falta` e `pergunta_final.falta`. Detalhes em [apps/agente.md](apps/agente.md).
- **Loja nova nasce com a IA desligada (M16).** Quem criar loja por SQL direto, fixture ou script novo sem informar `situacao_agente` obtém uma loja muda (`aguardando_onboarding`); só o seed força `liberado`. A trava consulta o banco a cada mensagem e o Redis (sessão do simulador); sem Redis, o simulador também fica mudo antes da liberação. Detalhes e outras pegadinhas em [apps/onboarding.md](apps/onboarding.md).
- **Perfil de atendimento (M18 e M19).** O perfil muda só a voz, mas é lido a cada turno (uma consulta extra ao banco, em sessão curta, que nunca derruba a conversa) e a remoção de emoji da loja "sem emoji" é feita pelo código em toda saída ao cliente (turno, vigia e follow-up, cada um com sua própria leitura do perfil). Desde o M19 o perfil é só formulário (o banco não guarda mais texto de cliente). *(Superado pela spec 045: o teste automático pago do M19 saiu; o perfil vale na hora, com o aceite do dono e a versão gravada em cada mensagem da IA, e a equipe só derruba. Ver o item da spec 045 no fim desta lista.)* O comando `scripts/perfil_atendimento.py` roda na VPS, como o `liberar_loja.py`.
- **Documentação do M13 ainda incompleta**: vigia do silêncio, comandos do cliente (`/reset`, `/ia`), `rastro_turno`, `fotos_estoque` e o router `fotos` existem no código e só aparecem de passagem nestes documentos.
- **Teto do roteiro real em US$ 0,70 (M22).** *(Superado pelo M45: o teto do CD é US$ 1,00; o teste do perfil, que tinha o seu de US$ 0,70, saiu na spec 045; ver o item do M45 no fim desta lista.)* O roteiro da Power passou de 18 para 21 casos e o teto subiu de US$ 0,50 para US$ 0,70 no deploy (hoje `cd.yml`, `--teto-us`), em `evals/roteiro.py` e no teste automático de perfil (`TETO_TESTE_US`), por decisão do dono em 2026-12-05 (`CLAUDE.md` §1.6). Os valores precisam andar juntos.
- **Cartão sem bandeira é teto, não preço exato (M22).** A proposta, as alternativas e o acordo usam a maior taxa entre as bandeiras quando o cliente não diz a bandeira; o valor aparece como "até" e `PagamentoInformado.bandeira` pode ser `None` em qualquer leitura da ficha.
- **O FAQ lateral e as contas de pagamento saem do código, não do modelo (M23).** Nota fiscal, garantia por tipo e moeda vêm do perfil e do pagamento da loja (lidos a cada turno); juros, débito e pagamento dividido vêm de `consultar_preco` (`calcular_pagamento`, `parcela_ate`, `entrada_do_misto`). Frase de cliente fora dos padrões de regex não gera a nota do gancho (a IA ainda pode chamar a ferramenta pelo prompt); detalhes e limites em [apps/agente.md](apps/agente.md) ("Catálogo limpo e perguntas laterais").
- **O merge na `main` era o deploy (M24); desde 2026-12-19 só o botão manual publica (spec 064, EQ-498).** Desde a spec 012 não há script na máquina do dono: o CD (`cd.yml`) tinha o gatilho `workflow_run` e publicava sozinho depois do CI verde; o dono tirou o gatilho para testar tudo no local antes. Merge sem clique deixa a VPS atrás da `main`. O eval de passo real só roda quando a conversa da IA muda (lista em `backend/scripts/mudancas.py`) e só avisa se reprovar. A chave SSH do CD tem comando forçado (`receber-deploy.sh`), mas quem a tem publica código como root; ver [apps/infra.md](apps/infra.md) (pegadinhas) e [deploy-vps.md](deploy-vps.md).
- **A qualidade da IA (M25) é boletim do dia anterior, só para o admin geral (antes da M26, a "equipe").** O cron das 04h de Brasília confere por código as conversas reais (sem LLM) a partir do `rastro_turno`; se o worker estiver parado a essa hora, o dia fica "sem análise" e só o comando `scripts/qualidade.py` recupera (o rastro dura 30 dias). As checagens são heurísticas conservadoras e duplicam em parte as de `backend/evals/` até a M28. O trecho guardado com cada violação é anonimizado por padrões (telefone, e-mail, CPF, cartão, nomes) e vale 90 dias; por isso só `usuarios.admin` lê. Detalhes em [apps/qualidade-ia.md](apps/qualidade-ia.md).
- **A troca só é dita no fim da avaliação e nenhuma frase com valor se repete (M27, spec 015).** Muda a decisão de 2026-12-05 (spec 010): `registrar_usado` só devolve o `texto_pronto` da estimativa quando tela, traseira, carcaça e bateria já foram respondidas (e uma vez, `estimativa_troca_dita`); antes disso devolve só o `maximo_sem_avarias`, que a IA diz se o cliente perguntar. O gancho `repeticao.depois` tira da resposta a frase com o mesmo valor em R$ ou o aviso de pré-análise da resposta anterior (`ultima_resposta_ia`). Estado novo vive no JSON do estado (sem migration). Ver [apps/agente.md](apps/agente.md).
- **Parcelas sem juros até N (M27).** `regras_preco.sem_juros_ate` (migration 0018, padrão 1 = sem parcelamento sem juros) zera a taxa do cartão até N parcelas; vale só com `repassa_taxa`. Vem da tela de Preço (`GET/PUT /lojas/{loja_id}/config/preco`) e chega à IA em `consultar_preco` (`cartao.sem_juros_ate`, `frase_sem_juros`). Ver [apps/config-loja.md](apps/config-loja.md) e [apps/dominio.md](apps/dominio.md).
- **O roteiro real da Power agora tem 22 casos (M27).** *(Superado pelo M45: o roteiro não existe mais.)* O caso novo `troca_valor_no_fim` leva a estimativa da rodada a cerca de US$ 0,61 (valor anotado na tech-spec 015, onda 2), com folga curta sob o teto de US$ 0,70 (CD, `evals/roteiro.py::TETO_PADRAO_US` e `TETO_TESTE_US` do teste de perfil): um 23º caso ou prompt maior pode estourar o teto, e a CLI para antes de gastar se a estimativa passar.
- **A pergunta final é garantida pelo código e a ordem da pergunta é da IA (M28, spec 016).** Decisão do dono (2026-12-08): o código acrescenta a pergunta que falta (`pergunta_final`), mas nunca reordena o texto (fim da `pergunta_no_fim`); a bateria é perguntada antes de dizer onde conferir, pelo prompt. As frases prontas são neutras e não seguem o tom do cliente; um convite sem `?` pode gerar pergunta repetida. A conversa da IA mudou, então o CD roda o roteiro real da Power no deploy. *(Spec 052: o código não acrescenta mais a pergunta; ver 13.2.)*
- **O "Como o cliente vai ver" é calculado no servidor, sem gravar (M31, spec 019).** O cartão das regras de preço do onboarding chama `POST /lojas/{loja_id}/config/preco/exemplo` com o formulário ainda não salvo; o caso de uso valida como o `PUT`, lê taxas e formas de pagamento já salvas e chama `exemplo_preco` (`domain/pagamento.py`), que usa as mesmas `calcular_pagamento` e `parcela_ate` da IA (maior taxa entre as bandeiras). O front nunca refaz a conta. Os três capítulos do onboarding são só do painel: o servidor segue com as 11 abas (ver [apps/onboarding.md](apps/onboarding.md) e [apps/config-loja.md](apps/config-loja.md)).
- **40 vagas por worker e janela de 6 s (spec 022).** O teste de 2026-12-09 (30+ conversas, 277 respostas, 38,6 s de espera média) mostrou o pico de exatamente 10 jobs, o padrão do arq que nunca tinha sido configurado: ~20 s da espera era fila de vaga. `WorkerSettings.max_jobs` agora vem de `WORKER_MAX_JOBS` (padrão 40) e `FILA_JANELA_S` caiu de 10 para 6 s. A VPS tem 1 vCPU e o worker passa ~95% do tempo esperando o LLM, por isso mais vagas num processo resolvem sem máquina nova. Efeitos: até 40 chamadas simultâneas ao LLM (confira o limite da conta; baixar o `WORKER_MAX_JOBS` no `.env` não exige deploy de código), um deploy refaz até 40 rodadas em vez de 10 e janela menor gera mais respostas descartadas quando o cliente escreve com 6 a 10 s de intervalo (limite de 2 seguidas segue valendo).
- **O turno não segura conexão do banco enquanto o LLM pensa (spec 022).** `engine.pool.checkedout()` é 0 dentro de `LLMPort.responder` (`backend/tests/integration/test_turno_sem_conexao_presa.py`), então o pool padrão do SQLAlchemy (`criar_engine` não define `pool_size`: 5 + 10 de excesso = 15 conexões por processo) divide-se bem entre 40 jobs, que só usam o banco em rajadas curtas. É uma propriedade medida por teste, não uma garantia de código: uma ferramenta ou gancho novo que abra transação longa em volta da chamada ao LLM quebra esse teste. O decorador `LLMSemConexaoPresa` previsto na tech-spec não foi criado porque o teste passou sem ele. Se o k6 mostrar espera no pool, ajustar `pool_size` é uma issue à parte.
- **O `tempo_fila_ms` do `llm_uso` só existe nas rodadas novas.** Fila = início da rodada (relógio de parede) menos (última entrada consumida + `fila_janela_s`), nunca negativo; é gravado também em resposta descartada e fica fora do painel de Desempenho (só no rastro). Rastros anteriores à spec 022 não têm a chave. As classes `ProcessarQuandoQuieto` e `AgendadorEmMemoria` continuam com `janela_s=10.0` como padrão do construtor: só as `Settings` mudaram para 6 s.
- **O preço do aparelho trava em capacidade e data, sem exceção (M34, spec 023).** Decisão do dono (2026-12-10) que revoga a liberação do preço por insistência (M13/M22): a pergunta da data virou pré-requisito do valor, e "ainda não sei" vale como resposta. Cliente que só quer o número ouve a pergunta de novo; o efeito é medido pelo roteiro real da Power no CD (só avisa). A checagem `preco_demorou` da qualidade da IA (`domain/qualidade/checagens.py`, limite `QUALIDADE_RESPOSTAS_ATE_O_PRECO` = 2) não conhece essa trava e tende a acusar mais conversas; ver [apps/qualidade-ia.md](apps/qualidade-ia.md).
- **A oferta da cor mais barata é do código, mas depende de um preço exato já mostrado (M34).** O gancho só age com `estado.preco_mostrado` (gravado só em `consultar_preco` com `status: preco`) e uma vez por `modelo|capacidade|condicao` (`oferta_cor_barata_feita`, desfeita se a resposta for descartada). A conta usa o mesmo preço à vista da `consultar_preco`. `vezes_cor_pedida` e `preco_mostrado` não são restaurados no descarte. Ver [apps/agente.md](apps/agente.md).
- **O teto em % existe em dois lugares e a qualidade da IA só lê o de reais (M35, spec 024).** `regras_preco.desconto_teto_pct` vale no lugar de `desconto_teto` quando preenchido, mas o painel, a API e a planilha ainda exigem o teto em reais, e `adapters/outbound/db/qualidade_fonte.py` só lê esse: a checagem `desconto_acima_do_teto` pode acusar desconto legítimo de loja com % alto. A planilha de taxas sem a linha "Desconto máximo (%)" zera o % ao importar (o `PUT` substitui o bloco inteiro). Ver [apps/config-loja.md](apps/config-loja.md) e [apps/qualidade-ia.md](apps/qualidade-ia.md).
- **Comparar com o concorrente depende da IA chamar a ferramenta (M35).** O gancho `ameaca` é do código, mas "na outra loja está R$ X" só gera resposta de código se a IA chamar `comparar_concorrente` (`cita_concorrente` não era usada em produção até a spec 028, que passou a lê-la no gancho `desconto_pedido`); a tech-spec previa o evento `concorrente_comparado`, que não existe.
- **A chave do ERP é por loja e cifrada, e a chave mestra é ponto único de falha (M36, spec 025).** `credencial_erp` guarda a chave de cada loja (Fernet); a `CHAVE_MESTRA_SEGREDOS` fica só no `.env`. Sem ela o ERP some para todas as lojas (cofre indisponível); mudada ou perdida, todas aparecem como "chave recusada" até cada dono colar de novo. A fábrica `ClientesMercadoPhonePorLoja` lê e decifra a credencial **a cada uso** (uma consulta curta ao banco) para a troca valer na hora, e o cache de clientes (256 entradas, por loja + hash) faz duas lojas na mesma unidade lerem o ERP uma vez cada. O formato `mpk_` (header `X-API-Key`) não foi validado no ERP real. A ordem do deploy (chave mestra no `.env` antes do merge, depois `migrar_chave_erp.py`) está em [deploy-vps.md](deploy-vps.md). Detalhes em [apps/estoque-erp.md](apps/estoque-erp.md).
- **O pedido de preço agora é estado (spec 026).** `estado.preco_pendente` sobrevive entre turnos (e continua no descarte, `pendencia_no_descarte`), sem prazo: só o valor (`preco`) ou a ficha o apagam; ele só liga quando a `consultar_preco` bloqueia ou pede a cor. O elogio uma vez por aparelho é só um lembrete do código (`estado.elogiado`); a IA decide o texto.
- **Cloudflare, Turnstile e backup dependem de ordem e de o dono ter guardado a senha do crypt (M37, spec 027).** Ligar `TURNSTILE_SECRET` antes de o painel ter `NEXT_PUBLIC_TURNSTILE_SITE_KEY` derruba todo login (400 `verificacao_humana`); fechar o `ufw` para a Cloudflare antes da nuvem laranja e do certificado de origem derruba o site; e **perdida a senha do remoto crypt do `rclone`, todos os backups viram lixo ilegível** (o `.env` e a `CHAVE_MESTRA_SEGREDOS` também ficam fora do backup, de propósito). O Turnstile indisponível **libera** o login (decisão do dono). Ver [apps/auth.md](apps/auth.md) e [apps/infra.md](apps/infra.md).
- **A retenção do backup fica fora de `domain/` (M37).** A regra 7+4+6 é pura e testada, mas mora em `backend/scripts/backup_retencao.py`: `mudancas.py` trata `backend/app/domain/` inteira como "conversa da IA" e cada mudança ali rodaria o eval pago no CD. Ver [apps/infra.md](apps/infra.md).
- **O preço do aparelho e a negociação seguem o código também no pedido de desconto (spec 028).** Pedido de desconto com o preço já mostrado, valor de concorrente e contraproposta passam a ter gancho (`desconto_pedido`: nota + verificador, reescrita pela IA se a ferramenta não foi chamada), mas continuam dependendo de regex (`pede_desconto`, `valor_citado`, `faz_contraproposta`): frase fora do padrão cai no comportamento antigo (a IA decide). O valor do usado é decidido por uma opção da loja lida a cada turno (`TabelaTroca.mostrar_valor_troca`), então mudar a caixa no painel vale na próxima mensagem. O nome do perfil do WhatsApp é texto livre: a heurística recusa o que parece empresa, número ou papel ("Pai do João"), mas pode errar para nomes raros; o cliente sempre pode corrigir ("meu nome é Ricardo"). Ver [apps/agente.md](apps/agente.md) e [apps/dominio.md](apps/dominio.md).
- **Falha de ferramenta agora é handoff e a garantia é obrigatória (M39, spec 029).** Qualquer exceção inesperada de ferramenta (não só consulta) passa a conversa ao vendedor com o motivo `consulta_falhou`, que o painel de Desempenho conta como Falha técnica; a nova tentativa dobra a espera numa falha. A garantia obrigatória só barra o envio do onboarding: a loja já `liberado` continua atendendo (qualquer prazo de garantia que a IA escreva é trocado por "o vendedor confirma") e só vê a faixa de aviso. A hora da loja vem do mapa de horários sem feriado e a saudação lê o histórico de entradas do cliente a cada turno. `backend/evals/` não mudou: o roteiro fake não cobre a pergunta da cor, a hora nem a falha de consulta, e o CD roda o roteiro real quando `application/agente/` ou `domain/` mudam (reprovação só avisa). Ver [apps/agente.md](apps/agente.md), [apps/dominio.md](apps/dominio.md) e [apps/onboarding.md](apps/onboarding.md).
- **Falha do turno agora tem destino, mas a contagem é por mensagem (M41, spec 031).** O erro ou estouro do turno deixou de "consumir" a mensagem em silêncio (o cursor volta e a regra única decide). A contagem de falhas é por `mensagem_id` da última entrada do cliente: uma mensagem nova zera o ciclo. A varredura só olha mensagens com menos de 2 h e conversas com `dono = ia` de loja liberada. O `TURNO_TIMEOUT_S` (240 s) é constante no código, não variável de ambiente.
- **A migration 0022 junta conversas duplicadas (M41, spec 031).** Mantém a mais recente por lead, move as filhas (`mensagens`, `rastro_turno`) e **apaga** as outras: irreversível (o `downgrade` só volta o índice a não único). Antes do deploy, conferir na VPS: `SELECT lead_id, count(*) FROM conversas GROUP BY 1 HAVING count(*) > 1`.
- **O retorno da IA ganhou duas opções que nascem ligadas e uma retomada que gasta LLM (M42, spec 032).** A migration 0023 liga A e B em toda loja que já tinha linha em `config_followup` (decisão do dono): depois do deploy a IA volta mesmo quando o vendedor já falou e retoma clientes calados, e cada retomada `calado` chama o `RedatorFollowupLLM` (um LLM real, sem teto próprio). A frase de retorno e a instrução do contexto (`CasosHandoff._INSTRUCAO_RETORNO_AUTOMATICO`) ainda supõem que o vendedor não falou, o que é impreciso com a opção A e com o `CALADO`; `ganchos/retorno_ia.py` usa `composicao._criar_canais` (privada). Detalhes e demais pegadinhas em [apps/atendimento-handoff.md](apps/atendimento-handoff.md).
- **Regras da equipe mexem no prompt de cada loja sem teste (M43, spec 033).** O admin escreve regras (até 30 de 300 caracteres por loja) que entram no bloco da loja a cada turno, no redator do follow-up e na retomada do retorno da IA, **sem** rodar o roteiro da Power nem o teste do perfil (decisão do dono). O aviso do bloco (não muda preço, desconto, estoque nem disponibilidade) é só texto: o código continua sendo quem decide. Se a leitura das regras falha, o turno segue sem elas e só o log avisa. O botão "Apontar erro" do Simulador depende de a depuração trazer as mensagens gravadas (o SSE não traz `mensagem_id`), e o campo `codigo` dos 409 (`apontamento_travado`, `limite_regras`) não está no `ErrosSchema` do OpenAPI. Detalhes em [apps/apontamentos.md](apps/apontamentos.md).
- **Fora do horário a IA cala sem avisar o cliente e o aviso ao vendedor é por período (M44, spec 034).** O cliente só recebe resposta na abertura (e só se escreveu há no máximo 72 h); o vendedor é avisado uma vez por período fechado, e se o aviso falhar (WhatsApp da loja desconectado) o evento sai com `avisou=false` e a próxima mensagem tenta de novo. O horário vale em UTC−3 para todas as lojas, a faixa não passa da meia-noite e não há feriados. A instrução de desculpa fica gravada na transcrição. Detalhes em [apps/horario-ia.md](apps/horario-ia.md).

- **Uma régua só de eval: o eval de passo (M45, spec 035).** O roteiro da Power (22 conversas inteiras) e o eval geral foram aposentados; `evals/passo/` roda 82 casos de **um turno** (45 até a spec 037, que acrescentou 3 da conversa real de 2026-12-14; 1 da spec 050, de 2026-12-16; 2 da spec 052, de 2026-12-17; 3 da spec 056: a abertura, a abertura real e o caso do "preto"; 2 da spec 059: o 2º pedido de preço e a opção única; 1 da spec 060: a lista de 35 iPhones; 1 da spec 063: "um iPhone" com o uso antes do orçamento; 1 da spec 065: o preço escrito pela IA; 2 da conversa do dono de 2026-12-19, spec 066; 4 da spec 066: a pergunta do cliente, o comentário, a capacidade pelo uso e o "tanto faz" na condição; 3 da spec 067: a capacidade ou a data, o cartão depois do preço e a troca antes do preço; 1 da spec 071: o 3x com a troca na mesma fala; 1 da spec 073: a visita à loja; 2 da spec 075: a memória da pessoa; 2 da spec 077, da conversa de 2026-12-22: a oferta em 5x e o desconto à vista; e 7 da spec 080: iPad, conserto, venda do usado e Samsung) (histórico e ficha congelados, a fala do cliente, checagens de código por nome e rubrica para o juiz), 3 vezes cada, e reprova o crítico que falha em 2 de 3. Uma fumaça de 5 conversas simuladas cobre o caminho de ponta a ponta. CI (fake, grátis), CD (real, teto US$ 1,00, só avisa) usam os mesmos casos (o teste automático do perfil, que também os usava, saiu na spec 045). Os nomes do CD ainda dizem "roteiro" (input, step, segredo `ROTEIRO_ANTHROPIC_API_KEY`) por compatibilidade. Detalhes em [apps/agente.md](apps/agente.md) (seção "Eval").
- **O worker agora lê os casos de passo em disco (M45).** A rodada do eval pedida na tela (spec 036) carrega os JSONs de `backend/evals/passo/casos/` na hora (`carregar_casos`), então eles precisam ir no release (o `git archive` do CD já leva tudo o que está commitado). Renomear a pasta ou um campo do caso quebra a rodada só em tempo de execução. (Até a spec 045 o teste do perfil também os lia.)
- **A rodada do eval roda no worker de produção, com a LLM real (spec 036).** `executar_rodada_eval` gasta até US$ 1,00 por rodada (3 por dia, uma de cada vez) e ocupa uma vaga do arq por uns 20 min; o `ExecutorEvalPasso` importa `evals` dentro do método, então a pasta `backend/evals/passo/casos/` e o `curadoria.json` precisam ir no release. O `curadoria.json` quebrado derruba `carregar_casos` no CLI, no CD e na rodada (e derrubava o teste do perfil, que saiu na spec 045). Detalhes em [apps/curadoria-eval.md](apps/curadoria-eval.md).
- **As taxas do cartão agora podem vir do ERP e travam a grade (spec 038).** Loja com ERP e a opção ligada (padrão) recebe a tabela de taxas inteira do `list_payment_methods` a cada sincronização; enquanto vier de lá, `PUT /config/taxas` dá 409 `taxas_do_erp` e a planilha só atualiza as regras de preço. O formato real **com taxas** ainda não foi visto numa loja (a do hackathon não tem): confira com uma leitura só de `list_payment_methods` na chave de uma loja real antes de ligar. Nome que não diz crédito, débito, "cartão" nem uma bandeira é ignorado sem aviso. Detalhes e armadilhas em [apps/estoque-erp.md](apps/estoque-erp.md).
- **O dono pode calar a IA da própria loja (spec 044).** `lojas.ia_pausada` é uma coluna separada de `situacao_agente`: a `GuardaLiberacao` só deixa a IA responder com `liberado` **e** sem pausa (o simulador ignora as duas), então o turno, o vigia, a varredura, o retorno da IA, o follow-up e os comandos do cliente calam sem código novo em cada um. Liberar e suspender (equipe) não apagam a escolha do dono; quem pergunta "por que a loja liberada não responde?" deve conferir `GET /lojas/{id}/ia` ou o selo "IA desligada pela loja" na tela Lojas. A pausa não está no `GET /auth/eu` e religar não responde o que chegou durante a pausa. Detalhes em [apps/onboarding.md](apps/onboarding.md).
- **O cadastro do ERP mudou de descartar para perguntar (spec 042).** Com as regras padrão, disponibilidade desconhecida e estado ou capacidade não resolvidos viram **pendente** (antes eram descarte) e **ficam fora do estoque até alguém confirmar**; uma loja nova com cadastro fora do padrão pode ter a primeira sincronização rejeitada ("N aguardam a confirmação da loja") até classificar tipos e disponibilidades. A fila é resolvida pela tela Estoque do painel (spec 049) ou pelo comando `scripts/cadastro_erp.py` (VPS). Ver [apps/cadastro-erp.md](apps/cadastro-erp.md).
- **O perfil de atendimento vale na hora, sem teste, com aceite e prova (spec 045).** Saiu o teste automático pago do M19 (job `testar_perfil_atendimento`, cron `varrer_testes_perfil`, limite de 3 envios por dia, `TestadorPerfilRoteiro` e as situações `em_teste` e `em_revisao`), e com ele a exceção de custo do dono para esse fluxo (§1.6 do `CLAUDE.md`). Em troca, o envio exige o aceite do dono, guarda quem enviou, quando e o texto aceito, e cada mensagem da IA grava `mensagens.perfil_versao_id`, lido do mesmo perfil que montou o prompt. A equipe só pode derrubar a versão em uso (restaura a anterior). A migration 0030 promoveu as pendentes. A 0030 é só aditiva (as colunas e situações do teste ficam sem uso), então o rollback do CD continua seguro. Detalhes e pegadinhas em [apps/perfil-atendimento.md](apps/perfil-atendimento.md).
- **Papéis dentro da loja (spec 046).** O login de loja é `gerente` ou `vendedor` (`usuarios.papel`, migration 0031). O papel vive na **sessão do Redis**, então toda mudança de papel, senha ou acesso derruba as sessões; sessão antiga sem papel vale gerente. A rota de loja nasce **só do gerente**; o vendedor entra só em `ROTAS_DE_EQUIPE` e o recorte das conversas (`pode_ver_lead`, 404 para a alheia, SSE filtrado) é do `CasosPainel`, não da dependência. O gerente que assume pela primeira vez ganha um vendedor com 0% (fora do rodízio). O cliente da API trata 403 como sessão inválida, então uma tela do vendedor que chame rota de gerente o desconecta. A migration 0031 é só aditiva (CHECK mais frouxa que a da spec) para o rollback do CD. Detalhes em [apps/auth.md](apps/auth.md) e [apps/painel-api.md](apps/painel-api.md).
- **Pendência por login e o gatilho de atribuição (spec 047).** O "visto" é por login (`leads_vistos`, migration 0032) e `leads.vendedor_atribuido_em` é gravada por um **gatilho do Postgres**, não pelo código: quem escreve em `leads.vendedor_id` por qualquer caminho mantém a pendência certa, mas a regra só roda em Postgres de verdade (a porta em memória dos testes não a reproduz). A rota `POST .../visto` é a única escrita de equipe que o admin geral "vendo como loja" passa (204, sem gravar): guarda `loja_autorizada_equipe_admin_altera`, router à parte. Só o `GET /leads` calcula a `pendencia` do card; o número do menu vem de `GET /leads/pendencias`. Detalhes em [apps/painel-api.md](apps/painel-api.md).
- **WhatsApp da loja: o admin geral conecta e desvincula (spec 051).** Reverte a regra "só leitura" da spec 014/046 para o `router_loja` de `whatsapp` (agora `loja_autorizada_admin_altera`), porque o dono conecta o número na reunião de onboarding. A porta `WhatsAppGateway` ganhou `desconectar` (logout idempotente) e `numero_conectado`; o status passou a devolver `numero` (só quando conectado, porque a Evolution guarda o último número mesmo desconectada) e a rota `POST .../whatsapp/desvincular` entrou. Sem migration, variável de ambiente ou tarefa do worker; a tela segue por polling. Detalhes em [apps/canais.md](apps/canais.md).
- **Pedido que não é celular vai para um atendente (spec 080).** Reverte em parte a decisão de 2026-12-04 (acessório não transferia): a IA chama `chamar_vendedor` com o trecho do cliente e o código decide entre transferir e só avisar (compra em andamento ou IA já reassumida). Não há garantia pelo código de que a IA chame a ferramenta; o eval de passo mede. Detalhes em [apps/agente.md](apps/agente.md#pedido-que-não-é-celular-vai-para-um-atendente-spec-080).
- **O objetivo do turno é pedido, não garantido (spec 052).** Com a colagem e o corte removidos, a IA pode sair sem a pergunta do objetivo, ou com a pergunta de outro assunto, e nada no código a corrige: só o evento `objetivo_nao_cumprido` (quantidade de perguntas, não o assunto) e o eval (casos `real_2026_12_17_*`) pegam. Dívidas: `_comum._situacao` e `_comum._com_formas_na_pergunta` ficaram sem função (a `proxima_pergunta` não existe mais), `domain/retirada.py::pergunta_da_retirada` e `pergunta_pendente.PERGUNTA_CONDICAO` ficaram sem chamador em produção, e `objetivo_do_turno` só existe no rastro da rodada. A conversa da IA mudou, então o CD roda o eval de passo real no deploy. *Spec 067: com o preferido livre, o assunto também é conferido (`fora_do_conjunto`, uma reescrita); com o preferido fixo (usado, escolha de opção, data de retorno...) o assunto continua sem conferência.*
- **Telas do cadastro do ERP (spec 049): sem migration, e alguns campos só aparecem depois da próxima sincronização.** `nomes_ignorados` (nas regras) e `vistos.importados` são chaves novas dentro de jsonb que já existiam; o jsonb antigo lê como vazio. Corrigir um importado antes da primeira sincronização com o código novo grava a correção sem assinatura e não ensina o modelo aos iguais. A faixa de alerta do painel mostra só o primeiro alerta (ordem alfabética do código) e `GET /admin/lojas` calcula o `erp_atencao` com duas leituras por loja. Ver [apps/cadastro-erp.md](apps/cadastro-erp.md).
- **O horário da loja virou grade, e a grade de hoje vale para o passado (spec 053).** `perfil_loja.horarios` continua JSONB `dia -> texto`, mas agora no formato canônico (`{"seg": "09:00-18:00"}`, dia fechado fora) mais a coluna `horario_observacao` (migration 0033, aditiva). A migration converte o texto antigo linha a linha **só quando entende tudo** (`converter_texto_livre`); o resto fica intacto, a IA o fala como a loja escreveu e a loja vê um aviso para refazer. O `PUT /config/perfil` passou a **preservar** o horário (o campo do corpo é ignorado) e só `PUT /config/horario-loja` o grava. O ganho fora do horário do Desempenho aplica a grade **atual** a até 366 dias de respostas (sem histórico de horários), não olha feriado nem a observação, e vem `null` quando a grade não é canônica (`GradeLoja.de_mapa` = `None`, inclusive mapa misto ou com chaves livres). O horário da loja (`perfil_loja`) e o horário da IA (`horario_ia`) são regras separadas, e nenhuma lê a outra. A observação aparece no FAQ e no prompt, mas não na mensagem de fechamento. Detalhes em [apps/dominio.md](apps/dominio.md) (seção 42), [apps/config-loja.md](apps/config-loja.md) e [apps/painel-api.md](apps/painel-api.md).
- **Sem corte, uma resposta pode sair com o defeito (spec 054).** Troca presumida, pergunta repetida, valor repetido e frase de retorno ausente só são pedidos de reescrita (uma vez por rodada, dividida com os outros verificadores); se não resolver, a resposta sai assim e só o evento `conferencia_nao_cumprida` conta. A rede mínima dos valores continua sendo código que mexe no texto, e a ameaça sem desconto passa ao vendedor em vez de receber contraproposta: quem mede o efeito é o eval de passo, que a conversa mudada faz o CD rodar com a LLM real.
- **A primeira resposta da IA deixou de ser da IA (spec 056).** O texto de abertura é do código (sem versão por tom, só o emoji varia com o perfil) e só sai numa conversa sem nenhuma saída (IA ou vendedor) e sem retorno da IA. O prompt fixo não manda mais a IA se apresentar (a apresentação é do sistema), e o pedido da 1ª mensagem (antes do nome) volta como nota e detalhe do objetivo no turno seguinte. A conferência de valor repetido ficou mais rígida e pode pedir mais reescritas pagas (o evento `conferencia_nao_cumprida` mostra o volume). No eval, os casos de 1ª resposta passaram a medir a resposta *depois* da abertura (estado com nome de exemplo), então o número de aprovados muda de base: compare com a `main` caso a caso.
- **Conversa do Simulador é conversa de teste e fica fora do painel (spec 057).** Uma regra só, `e_conversa_de_teste(canal)` (`application/simulador/conversa_de_teste.py`; `webchat` = Simulador), aplicada **na leitura**: `CasosPainel._visiveis` (Kanban, lista, pendências e Hoje), o filtro do SSE (agora de todo papel, com `FiltroEventosPainel`), o gancho `NotificarVendedorNoHandoff` (sai cedo) e o SQL do Desempenho (`CANAL_SIMULADOR`). Sem migration: as conversas antigas de produção somem no deploy, sem apagar nada. `detalhe`/`obter_lead` não filtram (a barra de depuração depende deles). O SQL do Desempenho e a regra da aplicação são dois pontos que precisam andar juntos se surgir outro canal de teste. Detalhes em [apps/simulador.md](apps/simulador.md) e [apps/painel-api.md](apps/painel-api.md).
- **"Loja com ERP" é a conexão salva, e ela trava o estoque (spec 058).** `CasosDeUsoConfig.estoque_vem_do_erp` (existe `conexao_erp`, ativa ou não) decide três coisas: o item `estoque` do checklist (com ERP, pronta com 1+ aparelho; com 0, pendência que manda para a tela Estoque), a recusa de escrita (`PUT /config/estoque` e a planilha de estoque levantam `EstoqueVemDoErp`; a rota responde 409 `estoque_do_erp`, no molde do `taxas_do_erp`) e o campo `origem` de `GET /config/estoque`, que o painel usa para trocar a grade pelo quadro "Seu estoque vem do ERP". O mapeamento de SKU saiu da aba `estoque` do onboarding. Sem migration. Dívida: quem conecta o ERP perde a edição manual do estoque na hora, antes da primeira sincronização.
- **Sem a colagem, o valor do preço pode faltar na resposta (spec 059).** Decisão do dono: voz natural no lugar da rede de segurança. A IA que esquece o valor (ou a estimativa da troca) depois da reescrita sai sem ele; o `preco_pendente` cobra no turno seguinte e `conferencia_nao_cumprida` e `valor_liberado_nao_dito` medem. `preco_demorou` passou a contar do 2º pedido (a taxa cai sem a IA ter melhorado). A opção única só é confirmada direto se a IA passar à `consultar_estoque` apenas o que o cliente disse. O texto da trava "sem exceção" da spec 023 acima vale só para o 1º pedido.
- **O onboarding não tem mais "vou ver isso na reunião", e as taxas do ERP têm botão (spec 061).** Saíram `ABAS_ADIAVEIS`, `EstadoAba.adiada`/`adiavel` e `PUT /onboarding/adiadas`: a etapa só está completa quando os dados a completam, e a coluna `onboarding_lojas.abas_adiadas` ficou no banco **sem uso** (as marcas antigas não valem mais; apagar a coluna é limpeza futura, mantida por causa do rollback do CD). Em contrapartida, `POST /lojas/{id}/config/taxas/puxar-erp` (`PuxarTaxasErp`, no router da conexão com o ERP) puxa só as taxas na hora, religa `usar_taxas_erp` se estava desligado, e `GET /config/taxas` ganhou `erp_conectado` para o painel decidir se mostra o botão. Sem migration. Detalhes em [apps/estoque-erp.md](apps/estoque-erp.md) e [apps/onboarding.md](apps/onboarding.md).
- **A visita à loja tem pontas soltas (spec 073).** A intenção e a desistência são por lista de palavras, e a opção única que o `consultar_estoque` não guarda (`oferta_unica`) não chega ao aviso do vendedor. Detalhes em [apps/agente.md](apps/agente.md).
- **O "sim" é lido por palavras e pode errar (spec 076).** Um elogio ("legal") depois da ficha final confirma o pedido, por decisão do dono. Com um só aparelho oferecido, o "sim" o escolhe, menos quando a IA perguntou de outro assunto (troca, data, pagamento). Detalhes em [apps/dominio.md](apps/dominio.md), seção 52 e pegadinhas.
- **A forma de pagamento e o "quero fechar" também são lidos por palavras (spec 077).** Uma menção solta a "pix" conta como pedido do valor à vista, e quem diz que fecha um número já ouvido vai direto à ficha. Quem já tinha a ficha mostrada segue como antes. Detalhes em [apps/agente.md](apps/agente.md).
- **A única capacidade também é lida por palavras (spec 078).** O aceite e a recusa são regras sobre texto livre. Na dúvida, nada é gravado e a IA pergunta de novo. Detalhes em [apps/agente.md](apps/agente.md), pegadinhas.

### 13.3 Specs relacionadas

- [009-nao-perder-lead](specs/009-nao-perder-lead/prd.md): retorno automático da IA (cron `retorno_ia` a cada minuto, `RetornarIA`), `chamar_vendedor` com motivos fechados, acordo e reaviso sem transferência e migration 0014 (fluxo da mensagem, tarefas assíncronas e mapa de módulos) ([tech-spec](specs/009-nao-perder-lead/tech-spec.md)).
- [007-rapport-perfil-formulario](specs/007-rapport-perfil-formulario/prd.md): perfil só por formulário, rapport e aprovação automática: tarefas `testar_perfil_atendimento` e `varrer_testes_perfil` (removidas na spec 045), dependência do worker em `evals` e estilo do turno ([tech-spec](specs/007-rapport-perfil-formulario/tech-spec.md)).
- [005-perfil-atendimento](specs/005-perfil-atendimento/prd.md): perfil de atendimento da loja: mapa de módulos, tarefa `ler_perfil_atendimento` (substituída no M19), router `perfil_atendimento` e fluxo do prompt ([tech-spec](specs/005-perfil-atendimento/tech-spec.md)).
- [003-onboarding-guiado](specs/003-onboarding-guiado/prd.md): onboarding em abas, situação do agente por loja e trava da IA até a liberação (mapa de módulos, fluxo da mensagem e pipeline HTTP) ([tech-spec](specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](specs/004-simulador-depuracao/prd.md): fim do chat público, chat do Simulador autenticado e rota de depuração (mapa de módulos, fluxo da mensagem, pipeline HTTP e SSE) ([tech-spec](specs/004-simulador-depuracao/tech-spec.md)).
- [010-preco-sem-trava](specs/010-preco-sem-trava/prd.md): bandeira fora da conversa, estimativa da troca, gancho `repeticao` (nenhuma pergunta repetida), roteiro da Power com 21 casos e teto de US$ 0,70 (mapa do turno, pegadinhas 13.2) ([tech-spec](specs/010-preco-sem-trava/tech-spec.md)).
- [011-catalogo-cadastro](specs/011-catalogo-cadastro/prd.md): catálogo limpo (cor única, "mais N", equivalente por nível), cadastro com nota fiscal, garantia por tipo, outras informações, moedas e regra do débito (migration 0015) e perguntas laterais respondidas pelo código ([tech-spec](specs/011-catalogo-cadastro/tech-spec.md)).
- [012-ci-enxuto-cd](specs/012-ci-enxuto-cd/prd.md): CI só em push com filtro por pasta, CD automático no merge (`cd.yml`; virou só botão manual na spec 064), receptor SSH na VPS e aposentadoria do `deploy.ps1`; ver [apps/infra.md](apps/infra.md).
- [013-raio-x-producao](specs/013-raio-x-producao/prd.md): raio-x da produção (M25): análise diária da qualidade da IA, `usuarios.equipe` (substituída pelo admin na M26), rotas `/equipe/*` (hoje `/admin/*`), cron `analisar_qualidade`, migration 0016 e tela `/qualidade` (mapa de módulos, pipeline HTTP, tarefas assíncronas e variáveis `QUALIDADE_*`); ver [apps/qualidade-ia.md](apps/qualidade-ia.md) ([tech-spec](specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](specs/014-admin-geral/prd.md): admin geral da plataforma (M26): login sem loja (`usuarios.admin`, migration 0017) no lugar da marca `equipe`, `/equipe/*` → `/admin/*`, rotas `/admin/lojas/...`, `loja_autorizada_admin_altera`, `domain/acesso.py` e tela `/lojas` (mapa de módulos, pipeline HTTP e erros); ver [apps/auth.md](apps/auth.md) ([tech-spec](specs/014-admin-geral/tech-spec.md)).
- [015-troca-sem-repeticao](specs/015-troca-sem-repeticao/prd.md): troca só no fim da avaliação, frase com valor sem repetir, resposta em até 3 mensagens com "digitando...", foto pedida antes da escolha, parcelas com a troca, "sem juros até Nx" (migration 0018) e aviso do desconto da oportunidade única (M27) ([tech-spec](specs/015-troca-sem-repeticao/tech-spec.md)).
- [016-pergunta-sempre](specs/016-pergunta-sempre/prd.md): gancho `pergunta_final` (toda resposta puxa o próximo item da ficha), `domain/pergunta_pendente.py` e fim da correção `pergunta_no_fim` ([tech-spec](specs/016-pergunta-sempre/tech-spec.md)).
- [019-onboarding-capitulos](specs/019-onboarding-capitulos/prd.md): onboarding em 3 capítulos, "Como o cliente vai ver" (`POST /config/preco/exemplo`, `exemplo_preco` do domínio), `AjudaCampo`/`Capitulos` no design system e uma frase de apoio por cartão ([tech-spec](specs/019-onboarding-capitulos/tech-spec.md)).
- [022-mais-conversas-simultaneas](specs/022-mais-conversas-simultaneas/prd.md): worker com 40 vagas (`WORKER_MAX_JOBS`), janela de 6 s e `tempo_fila_ms` no rastro (tarefas assíncronas, config por ambiente e pegadinhas 13.2) ([tech-spec](specs/022-mais-conversas-simultaneas/tech-spec.md)).
- [023-preco-cor-condicao](specs/023-preco-cor-condicao/prd.md): preço travado em capacidade e data, `dois_precos`/`pedir_cor`, lista de cores completa, gancho `cor_mais_barata` e estado novo sem migration (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/023-preco-cor-condicao/tech-spec.md)).
- [024-negociacao-preco-seguro](specs/024-negociacao-preco-seguro/prd.md): teto de desconto em %, `comparar_concorrente`, gancho `ameaca`, troca limitada ao preço de venda, correção de "não temos" e recomendação por marca; migration 0019 (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/024-negociacao-preco-seguro/tech-spec.md)).
- [025-chave-erp-por-loja](specs/025-chave-erp-por-loja/prd.md): chave do Mercado Phone por loja, cifrada no banco (`credencial_erp`, migration 0020, `CHAVE_MESTRA_SEGREDOS`), fábrica de clientes por loja, testar com lista de unidades e `chave_recusada` (pegadinhas 13.2) ([tech-spec](specs/025-chave-erp-por-loja/tech-spec.md)).
- [026-preco-pendente-elogio](specs/026-preco-pendente-elogio/prd.md): `estado.preco_pendente` e `estado.elogiado` (pedido de preço que não se perde e elogio uma vez por aparelho), sem migration (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/026-preco-pendente-elogio/tech-spec.md)).
- [027-cloudflare-protecao-backup](specs/027-cloudflare-protecao-backup/prd.md): Turnstile no login (porta `VerificadorHumano`, `TURNSTILE_SECRET`), `X-Real-IP` pelo Caddy atrás da Cloudflare, backup diário no R2 (`backup.sh`, `restaurar.sh`, `backup_retencao.py`), IPs da Cloudflare no Caddy e no `ufw` e timers instalados pelo deploy (pipeline HTTP, integrações, config por ambiente e produção) ([tech-spec](specs/027-cloudflare-protecao-backup/tech-spec.md)).
- [028-negociacao-troca-nome](specs/028-negociacao-troca-nome/prd.md): nome do perfil do WhatsApp, opção "mostrar o valor do usado" (`troca_loja`, migration 0021), preço com a troca só com a data, gancho `desconto_pedido`, `comparar_concorrente` com `origem`, desconto sem reenviar a ficha e trava de `confirmar_pedido` (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/028-negociacao-troca-nome/tech-spec.md)).
- [029-conversa-certa](specs/029-conversa-certa/prd.md): hora e loja aberta no turno (`domain/relogio_turno.py`), nova tentativa e transferência `consulta_falhou` (gancho `falha_consulta`), garantia obrigatória e checada na saída (`domain/garantia.py`), desconto e troca com à vista e parcela, teto do preço desejado, `MarcaAmbigua` e pergunta da cor; sem migration (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/029-conversa-certa/tech-spec.md)).
- [031-primeira-mensagem-garantida](specs/031-primeira-mensagem-garantida/prd.md): trava de 300 s renovada, tempo-limite do turno, recuperação (nova tentativa e depois o vendedor), cron `varredura_sem_resposta`, mídia não suportada, conversa única por lead (migration 0022) ([tech-spec](specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [032-retorno-ia-opcoes](specs/032-retorno-ia-opcoes/prd.md): opções A e B do retorno da IA (`retorno_apos_fala_vendedor`, `retorno_cliente_calado`, `retorno_calado_minutos`, migration 0023), janela de 12 h, `decidir_retorno` e o retorno `calado` com a retomada do `RedatorFollowupLLM`.
- [033-erros-apontados](specs/033-erros-apontados/prd.md): erros apontados pela loja e regras da equipe (M43): tabelas `apontamentos` e `regras_equipe` (migration 0024), rotas de loja e de admin, `LeitorRegrasEquipe` e o bloco de regras no prompt da loja, telas `/erros-apontados` e `/apontamentos`.
- [034-horario-da-ia](specs/034-horario-da-ia/prd.md): horário de atendimento da IA (M44): tabela `horario_ia` (migration 0025), rota `config/horario-ia`, silêncio pela `GuardaLiberacao`, aviso ao vendedor, cron `retomada_horario` e cartão em Ajustes.
- [035-eval-proximo-turno](specs/035-eval-proximo-turno/prd.md): eval de passo no lugar do roteiro da Power e do eval geral (M45): `evals/passo/`, CI/CD com `evals.passo`, teste do perfil sobre os casos de passo, teto do CD em US$ 1,00 ([tech-spec](specs/035-eval-proximo-turno/tech-spec.md)).
- [036-curadoria-eval](specs/036-curadoria-eval/prd.md): curadoria do eval e calibração do juiz (tarefa EQ-238): tela `/eval` só para o admin, rodada no worker (`executar_rodada_eval`), tabelas `eval_*` (migration 0026), `curadoria.json` e o comando `evals.passo.curadoria aplicar`; ver [apps/curadoria-eval.md](apps/curadoria-eval.md) ([tech-spec](specs/036-curadoria-eval/tech-spec.md)).
- [037-conversa-direta](specs/037-conversa-direta/prd.md): conversa em etapas (capacidade, condição, cor, data), preço terminando na troca, "mais cara" para o que o cliente deixa em aberto, bateria depois da escolha, fim do "últimas unidades", cor em português e verificador de uma pergunta por mensagem; sem migration nem rota nova (mapa do turno em 7.2) ([tech-spec](specs/037-conversa-direta/tech-spec.md)).
- [038-taxas-erp](specs/038-taxas-erp/prd.md): taxas da maquininha puxadas do Mercado Phone (tarefa EQ-144): `montar_taxas_erp` (domínio), `SincronizarTaxasErp` logo depois do estoque no botão e no cron, estado na `conexao_erp` (migration 0027), 409 `taxas_do_erp` e grade só leitura no painel.
- [043-onboarding-trilha](specs/043-onboarding-trilha/prd.md): onboarding em trilha de etapas (só frontend: `TrilhaEtapas` no design system, `proximaQueFalta` em `capitulos.ts`), sem mudança de rota, banco ou fluxo da mensagem ([tech-spec](specs/043-onboarding-trilha/tech-spec.md)).
- [044-ia-liga-desliga](specs/044-ia-liga-desliga/prd.md): o dono liga e desliga a IA da loja em Ajustes (`lojas.ia_pausada`, migration 0028; `GuardaLiberacao` e `ia_pode_responder` com a pausa; `GET/PUT /lojas/{id}/ia`; `ia_pausada` em `GET /admin/lojas`; selo na tela Lojas) (tarefas EQ-312 e EQ-313).
- [045-perfil-sem-teste](specs/045-perfil-sem-teste/prd.md): o perfil de atendimento vale na hora, com aceite do dono e prova (migration 0030, `mensagens.perfil_versao_id`, `GET/POST /admin/lojas/{id}/perfil*` como "derrubar", `perfil_em_uso` em `GET /admin/lojas`); saem o teste automático, o job e o cron do worker e o limite diário (tarefas EQ-325 a EQ-327) ([tech-spec](specs/045-perfil-sem-teste/tech-spec.md)).
- [046-logins-papeis](specs/046-logins-papeis/prd.md): logins com papel gerente e vendedor (migration 0031, `loja_autorizada_equipe`, `/lojas/{id}/acessos`, recorte das conversas e do SSE, Ajustes > Equipe e acessos) (tarefas EQ-333 a EQ-337) ([tech-spec](specs/046-logins-papeis/tech-spec.md)).
- [050-voz-e-bateria](specs/050-voz-e-bateria/prd.md): perguntas prontas no tom e no emoji da loja (`domain/perguntas.py`), pergunta do uso no ritmo consultivo, condição só gravada quando escolhida e bateria por cor em `consultar_estoque`; sem migration, rota nem variável (seção 7.2).
- [047-conversas-atendente](specs/047-conversas-atendente/prd.md): conversas do jeito do atendente (migration 0032, `leads_vistos`, `GET /leads/pendencias`, `POST /leads/{id}/visto`, `PendenciasProvider` no shell, conversa em tela cheia no celular) (tarefas EQ-338 a EQ-341) ([tech-spec](specs/047-conversas-atendente/tech-spec.md)).
- [051-qr-whatsapp](specs/051-qr-whatsapp/prd.md): QR do WhatsApp que se renova e pausa, número conectado e Desvincular; o admin geral passa a conectar (`loja_autorizada_admin_altera`) (tarefas EQ-378 e EQ-379) ([tech-spec](specs/051-qr-whatsapp/tech-spec.md)).
- [052-proximo-passo-unico](specs/052-proximo-passo-unico/prd.md): decisor do próximo passo (`domain/proximo_passo.py`), bloco "OBJETIVO DO TURNO", verificador `turno/objetivo.py`, ferramentas e ganchos com fatos e candidatos, eventos `objetivo_do_turno` e `objetivo_nao_cumprido`, fim da colagem e do corte da pergunta (7.2 e 13.2) ([tech-spec](specs/052-proximo-passo-unico/tech-spec.md)).
- [049-telas-cadastro-erp](specs/049-telas-cadastro-erp/prd.md): as telas do cadastro do ERP (menu "Estoque", então "Estoque do ERP", com Pendentes, Regras e Importados), as 9 rotas `/lojas/{id}/cadastro-erp`, a faixa de alerta, `erp_atencao` em `GET /admin/lojas` e a correção de importado com assinatura (EQ-315); sem migration; 27 routers ([apps/cadastro-erp.md](apps/cadastro-erp.md)).
- [053-ganho-fora-do-horario](specs/053-ganho-fora-do-horario/prd.md): grade do horário da loja (migration 0033, `perfil_loja.horario_observacao`, rota `/config/horario-loja`, `ConfigurarHorarioLoja`), horário em frase legível no agente e faixa "Enquanto sua loja estava fechada" no Desempenho (bloco `fora_do_horario` em `GET /metricas`) (tarefas EQ-401 a EQ-406) ([tech-spec](specs/053-ganho-fora-do-horario/tech-spec.md)).
- [054-codigo-nao-reescreve](specs/054-codigo-nao-reescreve/prd.md): fim da colagem e do corte do texto da IA (verificadores `troca_presumida`, `repeticao`, `retorno`; rede mínima dos valores; ameaça sem desconto passa ao vendedor), evento `conferencia_nao_cumprida`, prompt fixo alinhado (EQ-396) e contagem de perguntas emendadas mais estreita (EQ-397); sem migration, rota nem variável (tarefa EQ-408) ([tech-spec](specs/054-codigo-nao-reescreve/tech-spec.md)).
- [055-correcoes-cadastro-erp](specs/055-correcoes-cadastro-erp/prd.md): correções do cadastro do ERP vistas em produção (tarefa EQ-424, subtarefas EQ-425 a EQ-427): motivo `modelo_com_imei`, marca fora do começo do nome, sugestão da IA com o `LLM_MODEL` por padrão, falha no log, `erro` só repete no dia seguinte, loja no teto fora da rodada e o menu "Estoque"; sem migration ([tech-spec](specs/055-correcoes-cadastro-erp/tech-spec.md)).
- [056-abertura-e-voz-de-vendedora](specs/056-abertura-e-voz-de-vendedora/prd.md): abertura fixa da conversa (`turno/abertura.py`, `mensagem_antes`, evento `abertura_enviada`), decisor sem os modos da 1ª resposta, voz de vendedora no prompt e nas ferramentas, checagem `linguagem_de_sistema` e `valores_ditos` (mapa do turno e pegadinhas 13.2) ([tech-spec](specs/056-abertura-e-voz-de-vendedora/tech-spec.md))
- [057-simulador-fora-do-painel](specs/057-simulador-fora-do-painel/prd.md): conversas do Simulador fora de Kanban, Conversas, Hoje, SSE, aviso ao vendedor e Desempenho (regra `e_conversa_de_teste`, filtro do SSE para todo papel).
- [058-estoque-e-fotos-com-erp](specs/058-estoque-e-fotos-com-erp/prd.md): etapa "Estoque e fotos" do onboarding para lojas com ERP (tarefa EQ-446, subtarefas EQ-447 e EQ-448): trava do estoque pela conexão salva (409 `estoque_do_erp`), `origem` em `GET /config/estoque`, checklist e aba `estoque` sem o mapeamento, quadro do ERP no painel; sem migration nem rota nova ([tech-spec](specs/058-estoque-e-fotos-com-erp/tech-spec.md)).
- [059-momento-do-preco-e-opcao-unica](specs/059-momento-do-preco-e-opcao-unica/prd.md): preço no 2º pedido (`a_partir_de`, `pedidos_sem_valor`), opção única oferecida (`ACEITA_OPCAO_UNICA`), fim da frase de preço colada pelo código e checagem `valor_liberado_nao_dito` (tarefa EQ-449, subtarefas EQ-459 a EQ-461) ([tech-spec](specs/059-momento-do-preco-e-opcao-unica/tech-spec.md)).
- [060-lista-de-modelos-limitada](specs/060-lista-de-modelos-limitada/prd.md): nenhuma lista de modelos passa de 3, só a marca vira o pedido de orçamento (`so_marca`, `mais_novos`, passo `ORCAMENTO`) (tarefa EQ-464) ([tech-spec](specs/060-lista-de-modelos-limitada/tech-spec.md)).
- [061-taxas-do-erp-e-sem-reuniao](specs/061-taxas-do-erp-e-sem-reuniao/prd.md): botão "Puxar taxas do ERP agora" (`PuxarTaxasErp`, `POST /config/taxas/puxar-erp`, `erp_conectado`) e o fim do "vou ver isso na reunião" no onboarding (tarefa EQ-465, subtarefas EQ-466 a EQ-468).
- [062-so-a-marca-sem-erro](specs/062-so-a-marca-sem-erro/prd.md): só a marca e modelo ambíguo sem erro (`PedidoSemModelo`, `status` `so_a_marca`/`modelo_ambiguo`), condição citada na ficha (`condicao_citada`) e Redmi/Poco como linhas (tarefa EQ-469, com o escopo da EQ-470) ([tech-spec](specs/062-so-a-marca-sem-erro/tech-spec.md)).
- [063-conversas-modelo](specs/063-conversas-modelo/prd.md): conversas modelo no prompt fixo, "lacrado" e duas opções numa frase, correção `lacuna` na saída, duas cores em frase e uso antes do orçamento no decisor ([tech-spec](specs/063-conversas-modelo/tech-spec.md)).
- [065-numeros-em-vez-de-frases](specs/065-numeros-em-vez-de-frases/prd.md): conferidor de valores em reais (`valores_conferidos.py`, `turno/valores.py`, `frase_reserva`, `valores_do_cliente`), ferramentas de produto só com dados, Pix e parcelamento obrigatórios e "lacrado" na ficha e no fechamento (tarefa EQ-480) ([tech-spec](specs/065-numeros-em-vez-de-frases/tech-spec.md)).
- [066-objetivo-como-intencao](specs/066-objetivo-como-intencao/prd.md): objetivo do turno como intenção (`pergunta_livre`, `Objetivo.pergunta_opcional`, `ContextoTurno.ficha_no_inicio`), `opcao_padrao` e `capacidade_pelo_uso` no lugar de `opcao_mais_cara`, `assumida.motivo` e 4 casos novos no eval ([tech-spec](specs/066-objetivo-como-intencao/tech-spec.md)).
- [067-passos-permitidos](specs/067-passos-permitidos/prd.md): passos permitidos (`PASSOS_LIVRES`, `Objetivo.alternativas`, `alternativas_do_turno`, `assunto_da_pergunta`, `FORA_DO_CONJUNTO`, preferido de volta em `passo_adiado`) e a checagem `pergunta_no_conjunto` do eval (tarefa EQ-482, subtarefas EQ-521 a EQ-523).
- [068-assunto-da-pergunta](specs/068-assunto-da-pergunta/prd.md): assunto da pergunta sem falsos positivos (`assuntos_da_pergunta`, expressões neutras, pergunta com dois assuntos passa se um é permitido, exceção do cliente também no eval) (tarefa EQ-525).
- [069-escolha-do-cliente](specs/069-escolha-do-cliente/prd.md): só grava a escolha que o cliente fez (`domain/escolha.py`, `estado.oferecidos`, `ferramentas/prova_escolha.py`, `nao_registrado` em `registrar_interesse`, `consultar_estoque` e `confirmar_item`, pergunta das opções não ignorada) (tarefa EQ-520, subtarefas EQ-528 a EQ-531).
- [070-estado-so-do-turno](specs/070-estado-so-do-turno/prd.md): a IA vê só o estado do turno atual (estado montado uma vez por turno e logo depois da fala, `linha_do_dia`, `estado.dia_marcado`, `estado_lido` no rastro e no painel, casos do eval sem os estados antigos) (tarefa EQ-483, subtarefas EQ-537 a EQ-539).
- [071-correcoes-conversa-iphone17](specs/071-correcoes-conversa-iphone17/prd.md): seminovo que não existe mantém a escolha, `registrar_usado` só com prova (`partes_citadas`), nota de "não respondeu" sem o que a ficha já tem, chamada repetida no turno (`repetida` no rastro) e o caso `pagamento_3x_com_troca_t8` do eval (tarefa EQ-544, subtarefas EQ-545 a EQ-549).
- [072-usado-e-escolha-sem-contradicao](specs/072-usado-e-escolha-sem-contradicao/prd.md): usado igual à ficha sem `nao_registrado` e pergunta de outro modelo sem a condição mantém o SKU confirmado (`confirmado` false) (tarefa EQ-550, com EQ-551 e EQ-555).
- [073-visita-na-loja](specs/073-visita-na-loja/prd.md): pedido de visita à loja, `marcar_visita`, aviso ao vendedor, lembrete (`lembrete_visita_cron`) e equivalentes da mesma marca primeiro (EQ-559 com EQ-560 a EQ-563) ([tech-spec](specs/073-visita-na-loja/tech-spec.md)).
- [074-fluxo-com-prova](specs/074-fluxo-com-prova/prd.md): check `Prova` do PR, marcador `conversa`, travas do Claude Code (CD, eval pago e merge), prints na branch `evidencias` e retro em `docs/retro.md`; sem mudança no produto (EQ-565; ver [apps/fluxo-dev.md](apps/fluxo-dev.md))
- [075-memoria-da-pessoa](specs/075-memoria-da-pessoa/prd.md): a IA anota o que o cliente conta sobre si (`anotar_contexto`, `domain/memoria.py`, `estado.fatos_cliente`), com "Sobre o cliente" no estado, no aviso ao vendedor, no follow-up e no detalhe do lead (EQ-484 com EQ-575 a EQ-578) ([tech-spec](specs/075-memoria-da-pessoa/tech-spec.md)).
- [076-aceite-do-cliente](specs/076-aceite-do-cliente/prd.md): vocabulário único de "sim" (`domain/aceite.py`), o "sim" à pergunta de um valor só como prova da escolha (`domain/aceite_da_pergunta.py`, `provar_interesse`) e pergunta sem motivo em cor, capacidade e condição (EQ-599 com EQ-600 a EQ-602) ([tech-spec](specs/076-aceite-do-cliente/tech-spec.md)).
- [077-oferta-antes-da-ficha](specs/077-oferta-antes-da-ficha/prd.md): a oferta do valor antes da ficha (`estado.oferta`, `domain/aceite_da_oferta.py`), o valor na forma de pagamento perguntada e o tamanho do desconto fora de tudo o que a IA diz e lê (EQ-608 com EQ-609 a EQ-612) ([tech-spec](specs/077-oferta-antes-da-ficha/tech-spec.md)).
- [078-capacidade-unica](specs/078-capacidade-unica/prd.md): a capacidade perguntada guardada no estado, o "sim" conferido contra ela, a recusa com aparelho parecido e o que ficou de fora (EQ-607 com EQ-617 a EQ-619) ([tech-spec](specs/078-capacidade-unica/tech-spec.md)).
- [079-sem-pre-avaliacao](specs/079-sem-pre-avaliacao/prd.md): o sistema não diz mais o aviso de pré-avaliação nem manda a IA dizer, e o eval o reprova (EQ-625) ([tech-spec](specs/079-sem-pre-avaliacao/tech-spec.md)).
- [081-data-e-contexto-do-erro](specs/081-data-e-contexto-do-erro/prd.md): data de início e filtro de período em Conversas (só no painel) e "Ver conversa" no erro apontado, com `lead_id` nas respostas de apontamentos (sem migration) (EQ-631 com EQ-632 a EQ-634) ([tech-spec](specs/081-data-e-contexto-do-erro/tech-spec.md)).
