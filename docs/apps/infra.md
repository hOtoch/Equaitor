# Infra (Docker local, produção na VPS, teste de carga e CI)

> Código: `infra/` (`docker-compose.yml`, `dev.sh`, `smoke.sh`, `README.md`, `k6/`, `prod/`), `.github/workflows/` (`ci.yml` e `cd.yml`) `backend/scripts/mudancas.py` (o decisor do CI e do CD) e `backend/scripts/backup_retencao.py` (a retenção do backup, chamada pelo `backup.sh`). O `prova.yml` e as travas do Claude Code estão em [fluxo-dev.md](fluxo-dev.md)

## Visão geral (para quem não é técnico)

O sistema precisa de várias "peças de apoio" para funcionar: um banco de dados (guarda conversas, leads, estoque), uma
memória rápida para a fila de trabalho (Redis) e o programa que fala com o WhatsApp (Evolution API). Esta pasta é a
**caixa de ferramentas que monta e liga tudo isso**:

- **No computador do desenvolvedor** (tudo dentro do WSL, no disco do próprio Linux): um comando (`dev.sh up`) liga todas as peças de apoio em contêineres Docker. É como
  ligar a bancada de trabalho inteira com um único interruptor. Outro comando (`smoke.sh`) confere se tudo está de pé.
- **Na produção (a VPS, o servidor alugado)**: **o deploy é só pelo botão manual** (desde 2026-12-19, spec 064: o merge na
  `main` não publica mais, para o dono testar tudo no local antes). Ao clicar em Actions > CD > Run workflow, um robô
  do GitHub (o CD, `cd.yml`) empacota o código, envia ao servidor e troca a versão no ar. Cada envio vira uma "pasta de
  versão" (release); se a nova versão não subir, o servidor **volta sozinho para a anterior**. Um proxy (Caddy) cuida do
  endereço https e do certificado. O botão **sempre publica** (mesmo se só a documentação mudou). Quando a
  mudança em relação ao que está no ar mexe na **conversa da IA** (modo `automatico`), ele roda antes o **eval de passo com a IA de verdade** (custo limitado
  a US$ 1,00 por rodada): é o "teste de direção" antes de entregar o carro. Se o ensaio reprovar, o deploy só avisa e segue.
  O mesmo botão serve para refazer um deploy, voltar de versão, forçar ou pular o ensaio (`roteiro`).
- **Proteção e backup (M37)**: três peças opcionais que o dono liga uma de cada vez (passo a passo em [../deploy-vps.md](../deploy-vps.md), seção 8). A **Cloudflare** pode ficar na frente do Caddy (o Caddy passa a confiar só nela e a VPS só atende a ela, via `ufw`); o **backup diário** (3h) manda o banco e as mídias, criptografados na própria VPS, para o R2 e avisa por e-mail (Healthchecks) se falhar; e há um **comando de restauração**. É o seguro da casa: o cofre fica em outro prédio e a chave só o dono tem.
- **Teste de carga**: um ensaio geral que simula 10 vezes o movimento de uma Black Friday, numa cópia isolada do sistema, sem
  gastar nada com IA e sem mandar mensagem a ninguém.
- **CI (integração contínua)**: um robô do GitHub que, a cada envio de código, roda lint, tipos, testes e build, **só das
  pastas que mudaram** (mexeu só no painel, o backend nem é testado). Um segundo robô, o check `Prova`, confere o texto do
  PR (ver [fluxo-dev.md](fluxo-dev.md)).

Fluxo típico: o dev liga a infra local, programa e testa; o CI valida no GitHub; o merge na `main` **não** publica; o dono publica quando decide, pelo botão do CD.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Subir Postgres, Redis, Evolution e ERP simulado para desenvolvimento | `infra/docker-compose.yml`, `infra/dev.sh` |
| Verificar se a infra local está saudável | `infra/smoke.sh` |
| Prender as portas de produção em `127.0.0.1` e reiniciar sempre | `infra/prod/docker-compose.prod.yml` |
| HTTPS, roteamento `/api` x painel, SSE sem buffer | `infra/prod/Caddyfile` |
| Manter API, worker e painel vivos na VPS | `infra/prod/atendimento-{api,worker,painel}.service` (systemd) |
| Backup diário do banco e das mídias no R2 (criptografado, com aviso se falhar) e retenção | `infra/prod/backup.sh`, `atendimento-backup.{service,timer}`, `backend/scripts/backup_retencao.py` (a regra pura e a CLI no mesmo arquivo) |
| Restaurar um backup (banco de conferência ou por cima da produção) | `infra/prod/restaurar.sh` |
| Cloudflare na frente: IPs confiáveis no Caddy e firewall só para ela | `infra/prod/cloudflare-ips.sh`, `atendimento-cloudflare-ips.{service,timer}`, `infra/prod/Caddyfile` |
| Decidir quais jobs do CI rodam e se o CD publica / roda o eval de passo real | `backend/scripts/mudancas.py` |
| Publicar uma versão pelo botão manual (build do painel, envio por SSH, eval de passo real) | `.github/workflows/cd.yml` |
| Receber o pedido do CD na VPS (comando forçado da chave SSH) | `infra/prod/receber-deploy.sh` |
| Aplicar a versão na VPS (release, dependências, migrations, troca, rollback) | `infra/prod/deploy-remoto.sh` |
| Teste de carga ponta a ponta sem custo | `infra/k6/` |
| Validar lint/tipos/testes/build (só das pastas alteradas) e a segurança das portas de produção | `.github/workflows/ci.yml` |

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `infra/docker-compose.yml` | Projeto compose `atendimento`: Postgres dev e de teste, Redis, Evolution (com Postgres/Redis próprios) e ERP simulado. |
| `infra/dev.sh` | Wrapper do compose (`up`, `down`, `logs`, `ps`, `reset`); usa `host-gateway` por padrão; `API_HOST_IP` só para uma API fora do host do Docker. |
| `infra/smoke.sh` | Smoke da infra local: healthchecks, portas TCP, Evolution e ERP simulado. |
| `infra/README.md` | Resumo curto da infra local e do uso no WSL (repositório em `~/projetos/ps-power`). |
| `infra/k6/rodar_carga.sh` | Orquestra a pilha isolada do teste de carga e a limpeza. |
| `infra/k6/carga-webhook.js` | Cenários k6: `webhooks` (taxa constante de chegada de webhooks da Evolution) e `primeiras_simultaneas` (spec 031: contatos novos com 2 ou mais mensagens no mesmo instante). |
| `infra/k6/stub_evolution.py` | Evolution falsa (só biblioteca padrão) que registra os envios. |
| `infra/k6/README.md`, `infra/k6/.gitignore` | Instruções; `saida/` fica fora do git. |
| `infra/prod/docker-compose.prod.yml` | Override de produção do compose. |
| `infra/prod/Caddyfile` | Proxy reverso (modelo; `DOMINIO` é substituído no deploy), com os `import` opcionais da Cloudflare e do certificado de origem e o `X-Real-IP`. |
| `infra/prod/atendimento-api.service`, `-worker.service`, `-painel.service` | Units systemd. |
| `infra/prod/backup.sh` | Backup diário para o R2 (`rclone` com remoto `crypt`): `pg_dump -Fc` do container, espelho das mídias, retenção e ping no Healthchecks. |
| `infra/prod/restaurar.sh` | Restaura uma cópia (padrão: banco novo `restauracao_AAAA_MM_DD`; `--sobre-producao CONFIRMO`; `--midias DESTINO`). |
| `infra/prod/backup.env.example` | Modelo de `/opt/atendimento/shared/backup.env` (`BACKUP_HEALTHCHECK_URL`, `RCLONE_CONFIG`, `BACKUP_REMOTO`). |
| `infra/prod/atendimento-backup.service`, `.timer` | `oneshot` que roda o `backup.sh` do release atual (`TimeoutStartSec=3h`, `Nice=10`, I/O ocioso) e o timer das 3h de Brasília (`Persistent=true`, atraso aleatório até 5 min). Sem `[Install]` no service. O service tem `ConditionPathExists=/opt/atendimento/shared/backup.env`: o timer fica ativo desde o deploy, mas a rodada é pulada (sem falha) até o dono criar o `backup.env`. |
| `infra/prod/cloudflare-ips.sh`, `atendimento-cloudflare-ips.service`, `.timer` | Baixa as faixas da Cloudflare, grava `/etc/caddy/cloudflare/ips.caddy` e prende 80/443 no `ufw`; o timer é semanal (`Persistent=true`) e o service só roda se `/etc/caddy/cloudflare` existir e chama `cloudflare-ips --timer` (só Caddy, ou Caddy e `ufw` se a marca `ufw-fechado` existir). |
| `backend/scripts/backup_retencao.py` | Lê nomes do `rclone lsf` no stdin e imprime os que a retenção manda apagar (`--tipo banco` ou `midias-removidas`, `--hoje AAAA-MM-DD`). |
| `infra/prod/receber-deploy.sh` | Receptor SSH na VPS (`/usr/local/sbin/receber-deploy`): só entende `versao` e `implantar <sha> <dominio>`. |
| `infra/prod/deploy-remoto.sh` | Lado VPS do deploy (releases, dependências, migrations, systemd, rollback; atualiza o receptor). |
| `.github/workflows/ci.yml` | CI do GitHub Actions (job `mudancas` + 4 jobs filtrados por pasta). |
| `.github/workflows/cd.yml` | CD: deploy só pelo botão manual (`workflow_dispatch`; o gatilho `workflow_run` do CI saiu em 2026-12-19, spec 064). |
| `.github/workflows/prova.yml` | Check `Prova` do PR (spec 074; detalhes em [fluxo-dev.md](fluxo-dev.md)). |
| `backend/scripts/mudancas.py` | Decisor puro (só stdlib) usado pelo CI e pelo CD; testes em `backend/tests/unit/test_mudancas.py`. |

## Entidades e dados

Esta camada não define tabelas. Os dados persistem em volumes Docker nomeados (tabela abaixo); o schema do banco da
aplicação está em [../database.md](../database.md) e é criado pelas migrations do Alembic (ver [nucleo-backend.md](nucleo-backend.md)).

### Serviços do docker-compose (`infra/docker-compose.yml`)

| Serviço | Imagem | Porta (host:contêiner) | Volume | Para quê |
|---|---|---|---|---|
| `postgres` | `postgres:16` | 5432:5432 | `pgdata` | Banco de desenvolvimento (`atendimento`/`atendimento`, sobrescrevível por `POSTGRES_*`). |
| `postgres-test` | `postgres:16` | 5433:5432 | `tmpfs` (some ao parar) | Banco dos testes de integração (`teste`/`teste`, banco `teste`). |
| `redis` | `redis:7` | 6379:6379 | `redisdata` | Fila arq, barramento, locks de conversa, debounce. |
| `evolution-postgres` | `postgres:16` | nenhuma (rede interna) | `evolution_pgdata` | Banco próprio da Evolution. |
| `evolution-redis` | `redis:7` | nenhuma (rede interna) | `evolution_redis` | Cache próprio da Evolution (DB 6). |
| `evolution-api` | `${EVOLUTION_IMAGE:-evoapicloud/evolution-api:v2.3.7}` | 8080:8080 | `evolution_instances` | Gateway do WhatsApp (canal). Webhook global desligado: cada instância recebe o seu ao ser criada. |
| `erp-mock` | build de `../services/erp-mock` | 8090:8090 | nenhum | ERP simulado (ver [erp-mock.md](erp-mock.md)). |

Todos têm `healthcheck`; `dev.sh up` usa `up -d --wait`, que só retorna quando todos estão saudáveis. Os valores vêm de
`.env` (ver `.env.example`) e todos têm default de dev. A Evolution usa `extra_hosts: host.docker.internal:${API_HOST_IP:-host-gateway}`
para alcançar a API que roda no host (no WSL, a API e o Docker estão no mesmo host, então vale o `host-gateway`). Backend, worker e frontend aparecem no compose só como **placeholders comentados**
(não são contêineres hoje; rodam no host em dev e como systemd em produção).

## Interfaces

### `infra/dev.sh`

| Subcomando | O que faz |
|---|---|
| `up` | `docker compose ... up -d --wait` (sobe e espera os healthchecks). |
| `down` | `docker compose ... down` (mantém volumes). |
| `logs [serviço]` | `logs -f --tail=100`, opcionalmente de um serviço. |
| `ps` | Lista os contêineres. |
| `reset` | `down --volumes && up -d --wait` (**apaga os dados dev**). |
| (outro) | Imprime o uso e sai com código 2. |

Detalhes: o script faz `cd` para a raiz do repo e passa `--env-file .env` se o arquivo existir. **`API_HOST_IP`**: o `dev.sh`
**não descobre mais o IP do Windows** (era assim enquanto a API rodava no Windows e o Docker no WSL). Hoje API, worker, painel e
Docker rodam no mesmo lugar (WSL ou Linux), então a Evolution alcança o webhook pelo `host-gateway` padrão do compose, sem
nenhuma variável. A `API_HOST_IP` continua existindo só para o caso de a API estar **fora do host do Docker** (ex.: uma API
no Windows): `API_HOST_IP="$(ip route | awk '/^default/ {print $3; exit}')" bash infra/dev.sh up` (o IP muda a cada boot, por isso
é calculado na hora). Suba/recrie a Evolution pelo `dev.sh`, como sempre.

### `infra/smoke.sh`

Para `postgres`, `postgres-test`, `redis`, `evolution-postgres`, `evolution-redis`, `evolution-api` e `erp-mock`: lê o status
do healthcheck via `docker inspect` do contêiner `${COMPOSE_PROJECT_NAME:-atendimento}-<svc>-1`. Depois testa portas TCP
5432, 5433, 6379, 8080 e 8090 (`/dev/tcp`), `GET http://127.0.0.1:8080/` = 200 (Evolution) e três chamadas ao ERP simulado:
`/health` = 200, `/produtos` sem token = 401, `/produtos?tamanho=1` com `Bearer` = 200 (o token vem de `ERP_MOCK_TOKEN`, de
`.env` ou `token-dev`). Imprime `[OK]`/`[FAIL]` por verificação e sai com 1 se algo falhar (`SMOKE: FALHOU`).

### Teste de carga (`infra/k6/`)

`bash infra/k6/rodar_carga.sh` mede se o sistema aguenta **10x o pico esperado** (400 msg/min). Resultados e plano:
[../black-friday.md](../black-friday.md). Instruções também em `infra/k6/README.md`.

Pré-requisitos: infra local no ar (Postgres de teste 5433, Redis 6379), Docker (imagem `grafana/k6`, sem instalar k6) e `uv`.

| Variável | Default | Efeito |
|---|---|---|
| `WORKERS` | 1 | Quantidade de workers arq. |
| `RATE_POR_MIN` | 400 | Mensagens por minuto (10x o pico). |
| `DURACAO_S` | 300 | Duração da carga. |
| `LEADS` | 250 | Quantidade de leads simulados. |
| `REENTREGA_A_CADA` | 20 | A cada N mensagens, reenvia o mesmo id em paralelo (testa idempotência). |
| `SIMULTANEAS_CONTATOS` / `SIMULTANEAS_MENSAGENS` | 20 / 3 | Cenário `primeiras_simultaneas` (spec 031): quantos contatos novos (faixa `5511977…`) e quantas mensagens distintas cada um manda no mesmo instante (`http.batch`); `SIMULTANEAS_CONTATOS=0` desliga o cenário. |
| `LLM_FAKE_LATENCIA_MS` / `LLM_FAKE_JITTER_MS` | 2750 / 1250 | LLM simulado: 1,5 a 4 s por chamada. |
| `API_PORTA` / `STUB_PORTA` | 8100 / 8199 | Portas da API isolada e da Evolution falsa. |
| `REDIS_DB` | 5 | DB do Redis usado e **apagado (`flushdb`)** no fim. |
| `CONTAINER_PG` / `CONTAINER_REDIS` | `atendimento-postgres-test-1` / `atendimento-redis-1` | Nomes dos contêineres usados via `docker exec`. |
| `ESVAZIAR_TIMEOUT_S` | 900 | Tempo máximo esperando a fila esvaziar. |

Sequência do script:

1. Gera `RUN_ID` (epoch), banco `carga_<run>` e pasta `infra/k6/saida/<run>/` (ignorada pelo git).
2. **Guardas antes do trap**: aborta (exit 2) se `REDIS_DB=0` ou se o DB escolhido não estiver vazio, pois a limpeza faz `flushdb`.
3. `trap limpar EXIT`: mata os processos, `flushdb` do DB do Redis e `DROP DATABASE ... WITH (FORCE)`.
4. Remove `ANTHROPIC_API_KEY`/`OPENAI_API_KEY` do ambiente (nada pago) e exporta `DATABASE_URL`, `REDIS_URL`, `EVOLUTION_API_URL` (stub), `EVOLUTION_WEBHOOK_TOKEN=token-carga`, `MIDIA_DIR`, `LLM_FAKE_*`.
5. Cria o banco no Postgres de teste, roda `alembic upgrade head` e o seed (loja demo `00000000-0000-4000-8000-00000000de30`).
6. Sobe o stub da Evolution, a API (`uvicorn`, direto do `.venv` para o PID ser do processo real), N workers (`arq app.infra.worker.WorkerSettings`) e o amostrador de fila (`backend/scripts/amostrar_fila.py`, CSV a cada 1 s); espera `/health` (até 60 s).
7. Roda o k6 via Docker (`--network host`) com `carga-webhook.js` (saída JSON + resumo).
8. Espera a fila esvaziar (zcard=0 e nada em execução por 10 amostras seguidas, ou timeout).
9. Roda `backend/scripts/analisar_carga.py` (latência de ingestão, fila, throughput, latência até a resposta) e `backend/scripts/checar_contagem.py` (ids que o k6 enviou x `mensagens.id_externo` no banco: perdidas, duplicadas, inesperadas; e, desde a spec 031, `checar_respostas`: toda mensagem do cliente tem uma saída ou um evento `handoff` gravado na mesma hora ou depois, e cada lead tem **uma conversa só**). O código de saída do script é o da checagem: **diferente de 0 se perdeu ou duplicou mensagem**. Relatório em `saida/<run>/relatorio.txt`.

`stub_evolution.py` é um `ThreadingHTTPServer` (só stdlib) em `127.0.0.1`: todo `POST` vira uma linha JSONL
`{t, rota, numero}` e responde `{"key": {"id": "STUB<hex>"}}` como a Evolution; `GET` responde `{"status": 200, "stub": true}`.
Serve para medir quando a resposta ao cliente "saiu". `carga-webhook.js` usa o executor `constant-arrival-rate` (até 400 VUs),
leads em rajadas de 1 a 4 mensagens, reentrega simultânea do mesmo id e emite a métrica `msg_enviada` com tags
`id_wa/status/resultado/numero/cenario`. O cenário `primeiras_simultaneas` roda junto, com os ids `carga-<run>-S<contato>-M<n>`, e reproduz a primeira mensagem de muita gente ao mesmo tempo com o mesmo contato falando em paralelo (o caso que cria lead e conversa sob concorrência). O LLM simulado (`LLM_FAKE_LATENCIA_MS`, em `backend/app/infra/settings.py`) nunca liga por padrão.

### Produção (`infra/prod/`)

**`docker-compose.prod.yml`** (usado como segundo `-f`): sobrescreve (`!override`) as portas de `postgres`, `redis` e
`evolution-api` para `127.0.0.1:<porta>` e põe `restart: unless-stopped` em todos os cinco serviços de infra. Motivo: portas
publicadas pelo Docker passam por cima do `ufw`; `"5432:5432"` deixaria o Postgres aberto na internet. **Não sobem em produção:
`postgres-test` e `erp-mock`** (o deploy nomeia explicitamente os 5 serviços que sobem).

**`Caddyfile`** (modelo; a linha `DOMINIO {` é trocada por `sed` no deploy):

| Caminho | Destino |
|---|---|
| `/api/*` | `handle_path` remove o prefixo e faz proxy para `127.0.0.1:8000` (API), com `flush_interval -1` (SSE do painel e do chat sem buffer). |
| qualquer outro | `127.0.0.1:3000` (painel `next start`). |

Também `encode zstd gzip`. O Caddy emite e renova o certificado sozinho (o domínio precisa apontar para a VPS, com as portas 80/443 abertas).

**Cloudflare no `Caddyfile` (M37, spec 027).** Dois `import` com *glob*, que só valem se os arquivos existirem na VPS (glob sem arquivo não é erro: o Caddy só registra um aviso), então sem a Cloudflare tudo age como antes (certificado Let's Encrypt, sem proxy confiável):

| Trecho | Efeito |
|---|---|
| Bloco global `{ servers { import /etc/caddy/cloudflare/*.caddy } }` | Carrega o `ips.caddy` gerado pelo `cloudflare-ips.sh`: `trusted_proxies static <faixas>` e `client_ip_headers CF-Connecting-IP`. Só quem está nessas faixas pode dizer qual é o IP do visitante. |
| `import /etc/caddy/origem/*.caddy` dentro do site | O dono põe aqui `tls /etc/caddy/origem.pem /etc/caddy/origem.key` (certificado Origin CA, modo SSL Full (strict)). |
| `header_up X-Real-IP {client_ip}` na rota `/api` | Sobrescreve **sempre** o `X-Real-IP` com o IP real; é o que a API lê com `CONFIAR_PROXY=true` (`docs/apps/auth.md`). Convive com o `flush_interval -1` do SSE. |

O teste `backend/tests/unit/test_caddyfile.py` garante que a linha `DOMINIO {` continua exatamente assim (o `sed` do deploy a troca), que o bloco global vem antes do site e que nenhum trecho da Cloudflare fica fixo no arquivo.

**Units systemd** (rodam como usuário `atendimento`, `Restart=always`, `RestartSec=3`, `SuccessExitStatus=143` porque `uv`/`npm` saem com 143 no SIGTERM):

| Unit | Comando | Observação |
|---|---|---|
| `atendimento-api` | `uv run --no-sync uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1 --timeout-graceful-shutdown 3` | WorkingDirectory `/opt/atendimento/app/backend`. |
| `atendimento-worker` | `uv run --no-sync arq app.infra.worker.WorkerSettings` | Mesmo diretório; `After=docker.service`. |
| `atendimento-painel` | `npm run start -- -H 127.0.0.1 -p 3000` | WorkingDirectory `.../app/frontend`, `NODE_ENV=production`. |

`/opt/atendimento/app` é um link simbólico para o release ativo, então as units não mudam a cada deploy.

**Timers (M37)**: `atendimento-backup.timer` (todo dia às 03:00 de `America/Sao_Paulo`) aciona `atendimento-backup.service`, e `atendimento-cloudflare-ips.timer` (semanal) aciona `atendimento-cloudflare-ips.service`. Ambos rodam como **root** (o backup precisa do Docker e de `shared/`; o outro mexe em `ufw` e Caddy). O `deploy-remoto.sh` instala os `*.service` e `*.timer` do release, copia o `cloudflare-ips.sh` para `/usr/local/sbin/cloudflare-ips` (fora do release, que é do usuário `atendimento`) e liga cada timer com `systemctl enable --now` (falha só avisa). O backup só roda depois de configurado: sem `shared/backup.env` o `ConditionPathExists` do service pula a rodada.

**Layout na VPS** (descrito no cabeçalho de `deploy-remoto.sh`):

| Caminho | Conteúdo |
|---|---|
| `/opt/atendimento/releases/<data>-<sha>/` | Um diretório por deploy; os 3 mais recentes ficam. |
| `/opt/atendimento/app` | Link para o release atual (usado pelo systemd). |
| `/opt/atendimento/shared/.env` | `.env` de produção (fora dos releases, `chmod 600`; linkado em cada release). |
| `/opt/atendimento/shared/midias/` | Mídias do chat (`backend/.midias` de cada release aponta para cá). |
| `/opt/atendimento/shared/backup.env` | Variáveis do backup e da restauração (`chmod 600`, fora do git; modelo `backup.env.example`). Criado pelo dono. |
| `/opt/atendimento/shared/rclone.conf` | Configuração do `rclone` (remoto `r2` e remoto `crypt` `r2cripto`, com a senha do crypt). Criado pelo dono; **a senha do crypt é a única chave dos backups**. |
| `/etc/caddy/cloudflare/ips.caddy`, `/etc/caddy/origem/*.caddy` | Trechos que o Caddyfile importa (IPs da Cloudflare, gerado; certificado de origem, do dono). |

**CD (`.github/workflows/cd.yml`)**: um único job `Implantar` (ambiente `producao` do GitHub, restrito à `main`, timeout de 40 min).
**Um único gatilho: `workflow_dispatch` (botão manual).** O gatilho `workflow_run` (CI verde na `main` publicava sozinho) e o `if` do job saíram em 2026-12-19
(spec 064, EQ-498, decisão do dono: o merge não publica mais). Toda decisão vem do
`mudancas.py`; o YAML só faz o encanamento. Fila `concurrency: cd-producao` com `cancel-in-progress: false` (dois cliques seguidos publicam um depois do outro).

| Entrada do botão manual | Valores | Efeito |
|---|---|---|
| `ref` | commit, branch ou tag (padrão `main`) | O que publicar (para voltar de versão, o SHA de um commit antigo bom). |
| `roteiro` (o nome ficou; é o eval de passo) | `automatico` (padrão), `forcar`, `pular` | `automatico`: roda o eval de passo só se a conversa da IA mudou; `forcar`: sempre; `pular`: nunca (o resumo registra). |

O botão **sempre publica** (`--manual`), mesmo se só docs mudaram. O checkout é do `inputs.ref` com histórico completo (`fetch-depth: 0`); a decisão recebe `--manual` incondicionalmente (não há mais teste de `EVENT_NAME` no passo; o resumo ainda imprime o gatilho, sempre `workflow_dispatch`).

Passos do job, em ordem:

1. **Configurar a chave SSH** (`DEPLOY_SSH_KEY` e `DEPLOY_KNOWN_HOSTS`, `umask 077`); o SSH usa `StrictHostKeyChecking=yes` e `BatchMode`.
2. **Consultar a versão publicada**: `ssh <host> versao` (o receptor devolve o SHA do `REVISION`, vazio se for release legado).
3. **Decidir**: o `mudancas.py` **do commit do workflow** (`git show "$GITHUB_SHA:backend/scripts/mudancas.py"`, porque o alvo do botão pode ser anterior à M24) roda `cd --publicado <sha> --novo <sha> --roteiro <modo> --manual` e lê `implantar`, `roteiro` e `motivo`.
4. **Eval de passo com a LLM real** (só se `roteiro == true`; até o M44 era o roteiro da Power): `uv sync --frozen` e `uv run python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo --saida $RUNNER_TEMP/eval`,
   com `continue-on-error`. As chaves (`ROTEIRO_ANTHROPIC_API_KEY` e `ROTEIRO_OPENAI_API_KEY`, separadas das de produção; o eval usa a do `LLM_PROVIDER`) e `LLM_PROVIDER`/`LLM_MODEL`/`LLM_FALLBACK_MODEL` (variáveis do ambiente) só existem **neste passo**.
   Código diferente de 0 vira `::warning::` e um bloco AVISO no resumo; **o deploy segue**:

   | Código do eval | Significado |
   |---|---|
   | 0 | ok |
   | 1 | o eval reprovou (caso crítico, conversa da fumaça ou controle negativo fora do esperado) |
   | 2 | uso inválido ou sem chave da LLM |
   | 3 | faltou confirmar o custo |
   | 4 | estimativa ou gasto acima do teto (US$ 1,00) |
   | outro | falha inesperada |

5. **Build do painel** (só se `implantar`): Node 24, `npm ci` e `NEXT_PUBLIC_API_URL=/api npm run build` no runner Linux (sem o problema do Git Bash do Windows); **conferência do bundle**: falha se achar `localhost:8000` em `frontend/.next/static`.
6. **Pacotes e envio**: `git archive` do SHA (`app.tar.gz`) e `.next` sem `cache`/`dev` (`next.tar.gz`) vão num `tar` pelo stdin do `ssh <host> "implantar <sha> <dominio>"`. O receptor extrai em `releases/<yyyyMMdd-HHmmss>-<sha7>`, grava `REVISION` e chama o `deploy-remoto.sh`; o código de saída dele volta para o CD.
7. **Conferir pelo domínio**: `curl` em `https://<dominio>/api/health` e `/login` (3 tentativas).
8. **Resumo da execução** (`if: always()`, em `$GITHUB_STEP_SUMMARY`): commit novo, publicado antes, gatilho, decisão, resultado (publicado, nada implantável ou FALHOU), se o eval rodou e com que código, aviso e, havendo relatório (`*-passo-*.json` em `$RUNNER_TEMP/eval`; o `linha_de_base.json` fica de fora), itens aprovados e custo do eval.

Segredos do ambiente `producao`: `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `DEPLOY_HOST` (`root@<ip>`), `DEPLOY_DOMINIO`, `ROTEIRO_ANTHROPIC_API_KEY`, `ROTEIRO_OPENAI_API_KEY`. O passo a passo do preparo único e o que fazer quando o CD falha estão em [../deploy-vps.md](../deploy-vps.md).

**`receber-deploy.sh`** (na VPS, como root, em `/usr/local/sbin/receber-deploy`): é o "comando forçado" da chave SSH do CD no `authorized_keys`
(`command="/usr/local/sbin/receber-deploy",no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding`). A chave não abre shell: lê o pedido de
`$SSH_ORIGINAL_COMMAND` e só aceita dois.

| Pedido | O que faz |
|---|---|
| `versao` | Imprime o SHA completo do `app/REVISION`; sem `REVISION`, o sha7 do nome do release (`<data>-<sha7>`); vazio se for release legado ou o link não existir. |
| `implantar <sha40> <dominio>` | Valida o SHA (40 hex) e o domínio (`[a-z0-9.-]+`) **antes** de ler o stdin; lê o tar do stdin (`app.tar.gz` + `next.tar.gz`), extrai o release, grava `REVISION` e roda o `deploy-remoto.sh <release> <dominio>`, devolvendo o código dele. |
| qualquer outro | Sai com código 2 e não executa nada (inclusive pedido com quebra de linha). |

`RECEPTOR_BASE` troca a base (`/opt/atendimento`) só nos testes. Pacote incompleto ou ilegível aborta e apaga o release parcial.

**`deploy-remoto.sh`** (roda como root na VPS, de dentro do release):

```mermaid
flowchart TD
    A["Release extraido"] --> B["Valida backend/ e frontend/.next/BUILD_ID"]
    B --> C["Layout compartilhado: .env e midias em shared/"]
    C --> D["uv sync --no-dev --frozen e npm ci --omit=dev"]
    D --> E["docker compose up -d --wait dos 5 servicos de infra"]
    E --> F["alembic upgrade head"]
    F --> G["Instala units e timers systemd, cloudflare-ips e atualiza Caddyfile se mudou"]
    G --> H["Troca o link app para o release novo e reinicia api, worker, painel"]
    H --> I{"API e painel respondem em ate 2 min?"}
    I -- sim --> J["Confere worker ativo e remove releases antigos"]
    I -- nao --> K["ROLLBACK: aponta app para o release anterior e reinicia"]
    K --> L["Sai com erro"]
```

Detalhes: na primeira execução, se `app` era um diretório comum, move `.env` e mídias para `shared/` e guarda o antigo em
`releases/legado-<data>`. A saúde é `GET 127.0.0.1:8000/health` e `GET 127.0.0.1:3000/login` (40 tentativas de 3 s). A troca do
link é atômica (`ln -sfn` para `app.novo` e `mv -T`). A limpeza mantém os 3 releases mais recentes, nunca removendo o atual nem
o anterior. As migrations rodam **antes** da troca: se o release novo falhar e voltar, o banco já está no schema novo (ver pegadinhas).
Depois do health check (e antes da limpeza), o script **reinstala o receptor** (`install -m 755 .../receber-deploy.sh /usr/local/sbin/receber-deploy`): o `install` troca o arquivo por outro inode, então o receptor em execução (quem chamou o script) não é afetado.
Preparo da VPS, firewall, domínio sslip.io e operação: [../deploy-vps.md](../deploy-vps.md).

### Backup, restauração e IPs da Cloudflare (M37, spec 027)

**Visão leiga.** Todo dia às 3h um robô da própria VPS tira uma "foto" do banco e copia as fotos e áudios do chat para um cofre na nuvem (R2, da Cloudflare). Antes de sair da VPS, tudo é trancado com uma senha que só o dono tem; o cofre guarda só dados embaralhados. Se o robô falhar (ou simplesmente não rodar), o Healthchecks manda e-mail. Para não pagar por foto velha, ficam as dos últimos 7 dias, uma por semana das 4 semanas seguintes e uma por mês dos 6 meses seguintes (a regra mora em `backend/scripts/backup_retencao.py`; ver a pegadinha sobre ela mais abaixo). Para conferir que a foto serve, há o `restaurar.sh`, que devolve tudo num banco de teste sem tocar na produção. A outra peça, o `cloudflare-ips.sh`, é o porteiro: depois que a Cloudflare vira a única porta de entrada, ele fecha 80 e 443 para todo mundo que não seja ela e se atualiza toda semana.

**`backup.sh`** (como root, pelo `atendimento-backup.service`; falha em qualquer passo manda `/fail` e **interrompe antes da retenção**, via `set -euo pipefail` e um `trap` no `EXIT`):

```mermaid
flowchart TD
    A["ping /start no Healthchecks"] --> B["pg_dump -Fc no container postgres, direto para rclone rcat banco/AAAA-MM-DD.dump.parcial"]
    B --> C["rclone moveto: .dump.parcial vira .dump (so um envio completo e promovido)"]
    C --> D{"pasta shared/midias existe?"}
    D -- nao --> X["falha: /fail"]
    D -- sim --> E["rclone sync midias para r2cripto:midias, apagados vao para midias-removidas/AAAA-MM-DD (--backup-dir)"]
    E --> F["retencao do banco: backup_retencao.py --tipo banco, rclone deletefile de cada um"]
    F --> G["apaga restos .dump.parcial de dias anteriores"]
    G --> H["retencao de midias-removidas: apaga pastas com mais de 6 meses (rclone purge)"]
    H --> I["ping de sucesso e log ok"]
```

- O banco vai por **pipe** (sem arquivo temporário no disco da VPS); `pipefail` faz um `pg_dump` que falha depois de mandar bytes **não** promover o `.dump.parcial`.
- A data (`HOJE`) é a de Brasília (`TZ=America/Sao_Paulo date +%F`), não a do servidor (UTC).
- O remoto `crypt` criptografa conteúdo e **nomes** (`filename_encryption standard`): `rclone lsf r2:atendimento-backup` mostra nomes embaralhados; só `r2cripto:` lista de verdade.
- A `CHAVE_MESTRA_SEGREDOS` e o `.env` **não** entram no backup (teste `test_o_env_e_a_chave_mestra_nao_entram_no_backup`): quem restaurar precisa de outro canal para eles.
- Pasta `midias-removidas` que ainda não existe (nada foi apagado até hoje): o `rclone lsf` sai com 3 e o script trata como "nada a apagar".
- Healthchecks fora do ar não derruba o backup (`avisar` só loga).

**`restaurar.sh <AAAA-MM-DD>`** (como root, na VPS; saída 0 ok, 1 falha ou cópia inexistente, 2 uso errado):

| Modo | O que faz |
|---|---|
| Padrão (seguro) | Cria o banco novo `restauracao_AAAA_MM_DD` (ou o nome de `--banco`, só minúsculas, números e `_`) no mesmo Postgres, restaura a cópia nele com `pg_restore --no-owner` e imprime as contagens de `lojas`, `leads` e `mensagens`. A produção não é tocada. |
| `--sobre-producao CONFIRMO` | Para `atendimento-api` e `atendimento-worker`, restaura **por cima** do banco de produção (`pg_restore --clean --if-exists`), imprime as contagens e sobe os serviços. Só com a palavra exata `CONFIRMO`; não combina com `--banco`. Se a restauração falhar, os serviços **ficam parados** (não sobem sobre um banco pela metade) e o script diz o comando para subir depois de conferir. |
| `--midias DESTINO` | Copia `r2cripto:midias` para a pasta `DESTINO` (junto de qualquer modo acima). |

**`cloudflare-ips.sh`** (instalado em `/usr/local/sbin/cloudflare-ips`; o timer semanal e o dono o chamam; o service chama `--timer` e só age se `/etc/caddy/cloudflare` existir, via `ConditionPathIsDirectory`). Modos: `--so-caddy` (passos 1 e 2, sem `ufw` e sem marca; o dono roda antes de ligar a nuvem laranja), sem argumento (completo: passos 1 a 3 e grava a marca `/etc/caddy/cloudflare/ufw-fechado`, sem `.caddy` no nome para o `import *.caddy` não pegar), `--timer` (completo se a marca existe, senão `--so-caddy`) e `--abrir`:

1. Baixa `https://www.cloudflare.com/ips-v4` e `ips-v6` com `curl -fsS` e **valida tudo antes de mexer em qualquer coisa**: cada linha tem de ser um CIDR válido, com no mínimo 10 faixas IPv4 e pelo menos 1 IPv6. Lista estranha: sai com erro sem tocar em arquivo, `ufw` nem Caddy.
2. Grava `/etc/caddy/cloudflare/ips.caddy` (`trusted_proxies static ...` e `client_ip_headers CF-Connecting-IP`) de forma atômica; só recarrega o Caddy se o conteúdo mudou, e se o reload falhar **restaura o arquivo anterior** e não mexe no `ufw`.
3. No `ufw`: `allow from <faixa> to any port 80,443 proto tcp comment cloudflare` para cada faixa, remove as regras `cloudflare` que saíram da lista e, por último, apaga as regras `80/tcp` e `443/tcp` abertas a todos. O SSH (22) nunca é tocado.
4. `--abrir` (emergência): reabre 80/443 para todos e **remove a marca**, então o timer passa a só atualizar o Caddy e não fecha de novo; para fechar outra vez, rode `cloudflare-ips`. Não precisa remover a pasta.

### CI (`.github/workflows/ci.yml`)

Dispara **só em `push`** (sem `pull_request`: um push com PR aberto roda uma vez só); `concurrency` cancela execuções antigas da mesma ref, menos na `main` (lá cada merge roda inteiro: um CI cancelado deixaria os jobs filtrados daquele push sem rodar); permissão só de leitura.
O job `mudancas` roda primeiro (`fetch-depth: 0`) e chama `backend/scripts/mudancas.py ci --base <sha> --head <sha>`, que escreve quatro saídas
(`backend`, `frontend`, `erp-mock`, `infra`). Cada job abaixo declara `needs: mudancas` e `if: needs.mudancas.outputs[...] == 'true'`. **Job pulado conta como verde**
(para o merge; o CD não depende mais do CI).

A única exceção ao "só em `push`" é o `.github/workflows/prova.yml` (check `Prova`, spec 074): roda em `pull_request`, inclusive
quando só o corpo do PR é editado, para conferir a seção `## Prova` sem repetir a bateria (ver [fluxo-dev.md](fluxo-dev.md)).

Base da comparação: na `main`, o `github.event.before` do push (zeros ou commit sumido = "base desconhecida" = tudo roda); nas outras branches, o `merge-base` com a `origin/main` (o PR inteiro, não só o último push).

| Job | Roda quando muda | Timeout | Passos |
|---|---|---|---|
| `mudancas` | sempre | 5 min | Decide as quatro saídas (acima). |
| `backend` | `backend/`, `infra/prod/`, `.github/workflows/cd.yml` e `prova.yml`, `.claude/hooks/`, `.claude/settings.json`, `.claude/skills/`, `.claude/agents/`, `CLAUDE.md`, `docs/retro.md`, `frontend/src/lib/api/openapi.json`, `services/erp-mock/app/dados/` | 15 min | Services `postgres:16` (porta 5433, `teste/teste`) e `redis:7`; `uv sync --frozen`; `ruff check`; `ruff format --check`; `mypy app evals`; `lint-imports` (Import Linter, regras de camada); `pytest` **com integração** (`EXIGIR_INTEGRACAO=1`: banco fora quebra em vez de pular); eval de passo fake (`python -m evals.passo --modo fake`, que desde o M45 substitui o eval fake e o roteiro da Power fake). |
| `frontend` | `frontend/` | 15 min | Node 24; `npm ci`; `npm run lint`; `npm run typecheck`; `npm test -- --run`; `npm run build`. |
| `erp-mock` | `services/erp-mock/` | 10 min | `uv sync --frozen`; ruff check e format; `mypy app tests`; `pytest`. |
| `infra` | `infra/`, `.env.example`, `.github/workflows/` | 5 min | Copia `.env.example` para `.env`; `docker compose config -q` (dev e dev+prod); verifica que **nenhuma porta dos serviços de produção sai de `127.0.0.1`**; `shellcheck infra/prod/*.sh`. |

### O decisor `backend/scripts/mudancas.py`

Só biblioteca padrão (roda com `python3` no runner, antes do `uv sync`, e não importa nada de `app`). As funções são puras (recebem a lista de arquivos de
`git diff --name-only`); `arquivos=None` quer dizer "base desconhecida: tudo mudou". A CLI escreve `chave=valor` em `$GITHUB_OUTPUT` (ou no stdout, fora do GitHub).

| Função | Regra |
|---|---|
| `jobs_ci(arquivos)` | Por prefixo: `backend/` (e, desde o M37, **tudo** de `infra/prod/`, além do `cd.yml`, do `openapi.json` e dos dados do erp-mock: os testes dessas coisas moram no backend), `frontend/`, `services/erp-mock/`, e `infra/` + `.env.example` + `.github/workflows/` para o job `infra`. `.md` fora de `backend/app/` não liga job nenhum, **salvo os que um teste lê** (`MD_TESTADO`: `docs/retro.md`, `CLAUDE.md`, `.claude/skills/`, `.claude/agents/`), que ligam o `backend`; o `backend` também é ligado pelas travas e pelo `prova.yml` (spec 074). Mudou `.github/workflows/ci.yml` ou o próprio `mudancas.py`: **todos** os jobs rodam. |
| `implantavel(arquivos)` | Falso só se **todos** os arquivos forem `docs/`, `.claude/`, `.github/` ou `*.md`. Exceção: `.md` dentro de `backend/app/` é código (o prompt do agente, `application/agente/templates/sistema_base.md`, muda o comportamento e precisa de deploy). |
| `conversa_mudou(arquivos)` | Algum arquivo em `backend/app/application/agente/`, `application/perfil_atendimento/`, `application/llm.py`, `adapters/outbound/llm/`, `domain/`, `backend/evals/`, `backend/pyproject.toml` ou `backend/uv.lock`. |
| `decidir_cd(arquivos, modo, manual)` | Sem `manual` e nada implantável: não publica (ramo que o `cd.yml` não usa mais, porque passa sempre `--manual`; fica no decisor e nos testes). Senão: `forcar` roda o roteiro, `pular` não; `automatico` roda se a base é desconhecida (por segurança) ou se `conversa_mudou`. `manual=True` sempre publica (é o que o CD faz hoje). |

CLI: `mudancas.py ci --base <sha|vazio> --head <sha>` e `mudancas.py cd --publicado <sha|vazio> --novo <sha> --roteiro automatico|forcar|pular [--manual]`.
Base vazia, só zeros, commit que não existe no clone ou `git diff` falho viram `None`.

## Fluxos principais

### Ambiente local (tudo no WSL)

```mermaid
graph TD
    subgraph WSL["WSL Ubuntu (repo em ~/projetos/ps-power)"]
        API["API uvicorn :8000"]
        WRK["Worker arq"]
        PAINEL["Painel Next.js :3000"]
        DEVSH["infra/dev.sh up"]
        subgraph Compose["docker compose projeto atendimento"]
            PG["postgres :5432"]
            PGT["postgres-test :5433 tmpfs"]
            RD["redis :6379"]
            EV["evolution-api :8080"]
            EVPG["evolution-postgres"]
            EVRD["evolution-redis"]
            ERP["erp-mock :8090"]
        end
    end
    DEVSH -->|"host-gateway (padrao)"| EV
    DEVSH --> Compose
    EV --> EVPG
    EV --> EVRD
    API -->|"localhost:5432 / 6379"| PG
    API --> RD
    WRK --> RD
    WRK --> PG
    EV -.->|"webhook host.docker.internal:8000"| API
    API -->|"envio de mensagens"| EV
    PAINEL -->|"NEXT_PUBLIC_API_URL"| API
```

Desde 2026-12-03 o desenvolvimento é **todo no WSL**, com o repositório em `~/projetos/ps-power` (ext4). Nunca desenvolva em `/mnt/d`
(drvfs): a bateria rápida levava ~11 min ali e leva menos de 1 min no ext4; `node_modules` e `.venv` instalados pelo Windows também
não servem no WSL. O navegador do Windows abre `localhost:3000`/`8000` normalmente, porque as portas são encaminhadas. Se o
daemon do Docker estiver parado, `service docker start` (se o init falhar com erro de `ulimit`, `nohup dockerd >> /var/log/docker.log 2>&1 &`).
O deploy não depende mais da máquina do dono: o clone em `D:\Otoch IA Solutions\PS Power` e o `deploy.ps1` saíram (o CD roda no GitHub; ver abaixo).
Comandos prontos estão no CLAUDE.md §5.

### Produção (VPS)

```mermaid
graph TD
    NAV["Navegador / cliente"] -->|"https :443 (com a Cloudflare ligada, passa por ela)"| CADDY["Caddy (Let's Encrypt ou Origin CA)"]
    EVWA["WhatsApp via Evolution"] -.->|"webhook"| CADDY
    CADDY -->|"/api/* sem o prefixo, SSE sem buffer"| API["atendimento-api uvicorn 127.0.0.1:8000"]
    CADDY -->|"demais caminhos"| PAINEL["atendimento-painel next start 127.0.0.1:3000"]
    WRK["atendimento-worker arq"]
    subgraph Docker["Docker compose (somente 127.0.0.1)"]
        PG["postgres 5432"]
        RD["redis 6379"]
        EV["evolution-api 8080"]
        EVPG["evolution-postgres"]
        EVRD["evolution-redis"]
    end
    API --> PG
    API --> RD
    WRK --> PG
    WRK --> RD
    API --> EV
    EV --> EVPG
    EV --> EVRD
    LINK["/opt/atendimento/app (link) -> releases/data-sha"] --- API
    LINK --- WRK
    LINK --- PAINEL
    SHARED["shared/.env e shared/midias"] --- LINK
    TBKP["timer 3h: backup.sh"] -->|"pg_dump + rclone crypt"| R2[("R2")]
    TBKP -.-> PG
    TCF["timer semanal: cloudflare-ips.sh"] -->|"ips.caddy + ufw"| CADDY
```

### Deploy (visão de sequência)

```mermaid
sequenceDiagram
    participant Dev as Dono (botao manual)
    participant CI as CI (push na main)
    participant CD as CD (runner GitHub)
    participant REC as receber-deploy (VPS)
    participant VPS as deploy-remoto.sh (VPS)
    participant SD as systemd
    Dev->>CI: merge na main (jobs filtrados por pasta; nao publica)
    Dev->>CD: Actions > CD > Run workflow (ref e roteiro)
    CD->>REC: ssh versao (SHA publicado)
    CD->>CD: mudancas.py cd --manual (sempre implanta; roteiro?)
    opt conversa da IA mudou (ou forcar)
        CD->>CD: evals.passo --modo real (LLM real, teto US$ 1,00, so avisa)
    end
    CD->>CD: npm run build com /api e confere o bundle
    CD->>REC: ssh implantar sha dominio (tar no stdin)
    REC->>REC: extrai release e grava REVISION
    REC->>VPS: deploy-remoto.sh release dominio
    VPS->>VPS: uv sync, npm ci, compose up, alembic upgrade head
    VPS->>SD: troca link app e restart api, worker, painel
    alt API e painel saudaveis
        VPS-->>CD: OK release no ar
        CD->>CD: confere https dominio /api/health e /login
    else falhou
        VPS->>SD: rollback para o release anterior
        VPS-->>CD: erro (run vermelho)
    end
```

## Integração com outros módulos

```mermaid
graph LR
    INFRA["infra/"] -->|"sobe Postgres e Redis"| NUC["nucleo-backend"]
    INFRA -->|"sobe Evolution"| CAN["canais"]
    INFRA -->|"sobe erp-mock"| ERP["erp-mock"]
    ERP --> EST["estoque-erp"]
    K6["infra/k6"] -->|"usa scripts amostrar_fila, analisar_carga, checar_contagem"| NUC
    K6 -->|"POST /webhooks/evolution"| CAN
    CI["ci.yml"] -->|"testa"| NUC
    CI -->|"testa"| FE["frontend"]
    CI -->|"testa"| ERP
    MUD["scripts/mudancas.py"] -->|"quais jobs rodam"| CI
    MUD -->|"publica? roteiro real?"| CD["cd.yml"]
    CD -->|"evals.passo (LLM real)"| AGE["agente"]
    CD -->|"ssh implantar"| DEPLOY["infra/prod (receptor + deploy-remoto)"]
    DEPLOY -->|"alembic, systemd, build"| NUC
    DEPLOY --> FE
```

Documentos relacionados: [nucleo-backend.md](nucleo-backend.md) (settings, worker, migrations, scripts de carga), [canais.md](canais.md) (webhook da Evolution),
[estoque-erp.md](estoque-erp.md), [erp-mock.md](erp-mock.md), [frontend.md](frontend.md), [agente.md](agente.md) (eval de passo), [../architecture.md](../architecture.md), [../deploy-vps.md](../deploy-vps.md),
[../black-friday.md](../black-friday.md).

## Configuração

Variáveis lidas pelo compose (todas com default de dev; valores reais em `.env`, nunca commitado; modelo em `.env.example`):

| Variável | Default | Usada em |
|---|---|---|
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `atendimento` | `postgres` |
| `POSTGRES_TEST_USER` / `POSTGRES_TEST_PASSWORD` | `teste` | `postgres-test` (banco fixo `teste`) |
| `EVOLUTION_DB_PASSWORD` | `evolution` | `evolution-postgres` e a URI da Evolution |
| `EVOLUTION_API_KEY` | `troque-esta-chave` | `AUTHENTICATION_API_KEY` da Evolution (header `apikey`) |
| `EVOLUTION_IMAGE` | `evoapicloud/evolution-api:v2.3.7` | Imagem da Evolution |
| `API_HOST_IP` | `host-gateway` | `extra_hosts` da Evolution; só defina com a API fora do host do Docker (ver `dev.sh`) |
| `ERP_MOCK_TOKEN` / `ERP_MOCK_LATENCIA_MS` / `ERP_MOCK_ERRO_PCT` | `token-dev` / `0` / `0` | `erp-mock` |
| `COMPOSE_PROJECT_NAME` | `atendimento` | prefixo dos contêineres no `smoke.sh` |

Variáveis do backup (`/opt/atendimento/shared/backup.env`, lido por `backup.sh` e `restaurar.sh`; modelo em `infra/prod/backup.env.example`):

| Variável | Padrão | Efeito |
|---|---|---|
| `BACKUP_HEALTHCHECK_URL` | vazio | URL de ping do Healthchecks, sem barra no fim: o script chama `/start`, a própria URL no sucesso e `/fail` em qualquer erro. Vazia: o backup roda e só avisa no log que ninguém será avisado. |
| `RCLONE_CONFIG` | (nenhum; o exemplo aponta `/opt/atendimento/shared/rclone.conf`) | Onde o `rclone` encontra os remotos. |
| `BACKUP_REMOTO` | `r2cripto` | Nome do remoto `crypt` (sem os dois pontos): `r2cripto:banco/`, `r2cripto:midias/` e `r2cripto:midias-removidas/`. |

Só para os testes: `BACKUP_BASE` (padrão `/opt/atendimento`), `BACKUP_ENV` (padrão `$BACKUP_BASE/shared/backup.env`), `BACKUP_HOJE` (padrão: a data de Brasília) e `BACKUP_PYTHON` (padrão `python3`) no `backup.sh`; `CF_CADDY_DIR`, `CF_URL_V4` e `CF_URL_V6` no `cloudflare-ips.sh`. O `POSTGRES_USER` e o `POSTGRES_DB` o script lê do `.env` de produção sem executá-lo (`valor_env`).

Variável de build do painel: `NEXT_PUBLIC_TURNSTILE_SITE_KEY` (variável, não segredo, do ambiente `producao`) é repassada pelo passo "Build do painel" do `cd.yml`; está no [frontend.md](frontend.md).

Em produção, o destino do deploy **não está no repositório**: vem dos segredos do ambiente `producao` do GitHub (`DEPLOY_HOST`, `DEPLOY_DOMINIO`, `DEPLOY_SSH_KEY`, `DEPLOY_KNOWN_HOSTS`, `ROTEIRO_ANTHROPIC_API_KEY`, `ROTEIRO_OPENAI_API_KEY`) e das variáveis `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` (tabela completa em [../deploy-vps.md](../deploy-vps.md)). Trocar de VPS é trocar esses segredos e refazer o preparo do receptor. A Evolution roda com `SERVER_URL: http://localhost:8080` fixo no compose.

## Testes

| O quê | Onde | Cobre |
|---|---|---|
| Smoke da infra | `infra/smoke.sh` (manual) | Healthchecks, portas, Evolution e ERP simulado. |
| Carga | `infra/k6/rodar_carga.sh` (manual, sem custo) | Perda/duplicação de mensagens, fila, latência. A lógica de `checar_contagem.py` tem testes em `backend/tests/unit/scripts` (movidos de `tests/unit/infra` na spec 031). |
| Validação de compose, portas de produção e shellcheck | job `infra` do CI | Compose válido e nenhuma porta de produção fora de `127.0.0.1`. |
| Decisor do CI/CD | `backend/tests/unit/test_mudancas.py` (CI) | Funções puras e CLI do `mudancas.py`: jobs por pasta, `.md` fora de `backend/app/`, base desconhecida, lista da conversa da IA, botão manual, modos do roteiro, e os arquivos do fluxo que ligam o `backend` (spec 074). |
| Workflows | `backend/tests/unit/test_workflow_ci.py` e `test_workflow_cd.py` (CI) | Leem o YAML (com `pyyaml`, dependência de dev): só `push` no CI e `needs`/`if` de cada job; no CD, os dois gatilhos, fila sem cancelar, ambiente `producao`, eval que não bloqueia, chave da LLM só no passo do eval, comando `evals.passo --teto-us 1.00`, SSH estrito, só os dois pedidos do receptor, resumo `always()`, nenhum segredo em `run:` e que `deploy.ps1` não existe mais. Não disparam nada. |
| Backup e restauração | `backend/tests/unit/test_backup_sh.py`, `test_restaurar_sh.py` (CI) | Rodam os `.sh` com `docker`, `rclone`, `curl` e `systemctl` **falsos** (`backend/tests/unit/_falsos_infra.py`, o "R2" é uma pasta temporária): ordem dump, mídias, ping; retenção deixa 17 em 200 dias; mídias removidas com mais de 6 meses; falha do `pg_dump`/envio/promoção/sync manda `/fail` e **não roda a retenção**; `.env` e chave mestra fora do backup; restauração padrão, nome inválido, cópia inexistente, `--sobre-producao` com e sem confirmação e com falha (serviços ficam parados). |
| Retenção (script) | `backend/tests/unit/scripts/test_backup_retencao.py`, `backend/tests/unit/scripts/test_retencao_backup.py` (CI) | A regra pura e a CLI (200 dias apagam 183, `.parcial` e lixo ignorados, `--hoje` inválido sai com 2). |
| IPs da Cloudflare | `backend/tests/unit/test_cloudflare_ips_sh.py` (CI) | `cloudflare-ips.sh` com `curl`, `ufw` e `systemctl` falsos: trecho do Caddy, regras por faixa, SSH intocado, reload só se mudou, rollback do arquivo, lista inválida sem efeito, os modos `--so-caddy`, completo (marca), `--timer` (com e sem marca) e `--abrir` (tira a marca), e o service/timer (oneshot, `--timer`, condição da pasta, semanal). |
| Caddyfile e timers | `backend/tests/unit/test_caddyfile.py`, `test_deploy_remoto_timers.py` (CI) | Texto do `Caddyfile` (bloco global antes do site, `import` com glob, `X-Real-IP`, SSE sem buffer, nada da Cloudflare fixo) e o laço de timers do `deploy-remoto.sh` (glob tolerante, `install -m 644`, `enable --now` depois do `daemon-reload`). |
| Receptor SSH | `backend/tests/unit/test_receber_deploy.py` (CI) | Roda o `receber-deploy.sh` com `bash`, sem root (`RECEPTOR_BASE` temporário e um `deploy-remoto.sh` falso): pedido desconhecido, SHA/domínio inválidos recusados antes do stdin, `versao` (REVISION, sha7 do nome, legado), `implantar` (extrai, grava `REVISION`, devolve o código) e que o `deploy-remoto.sh` instala o receptor depois do health check. O `deploy-remoto.sh` em si só é exercitado em deploys reais (no CI, apenas `shellcheck` do `.sh`). |

## Pegadinhas e dívidas técnicas

- **Migrations antes da troca de release**: `alembic upgrade head` roda antes do restart. Se o release novo falhar a checagem de saúde e o rollback voltar o código, o banco **continua no schema novo**. Migrations precisam ser compatíveis com o release anterior (expandir antes de contrair); o rollback não desfaz migration.
- **`SERVER_URL` da Evolution é `http://localhost:8080`** também em produção (compose base, sem override). Funciona porque o webhook é definido por instância, mas qualquer URL absoluta gerada pela Evolution (ex.: mídia) sai com `localhost`.
- **`EVOLUTION_API_KEY` default `troque-esta-chave`**: em dev fica aberto de propósito; em produção o `.env` precisa trocar (o compose não falha se esquecerem).
- **Portas publicadas furam o ufw**: por isso o override de produção e o guarda no CI. Todo serviço novo do compose que publique porta e suba na VPS precisa entrar no override **e** na lista `prod` do passo do CI (que lista os 5 serviços pelo nome).
- **`rodar_carga.sh` presume nomes de contêiner** (`atendimento-postgres-test-1`, `atendimento-redis-1`) e o `.venv` em `backend/.venv/bin`; mudar o nome do projeto compose quebra o script (há as variáveis `CONTAINER_*`). Ele usa o Redis de dev (DB 5): o guarda impede apagar um DB com dados, mas o servidor é **compartilhado** com o desenvolvimento.
- **Placeholders no compose**: `backend`, `worker` e `frontend` comentados não refletem a realidade (rodam fora do Docker); `infra/README.md` também diz que ainda são placeholders.
- **Sem teste do deploy**: troca de release e rollback nunca são exercitados no CI; só `shellcheck` e os testes do receptor com um `deploy-remoto.sh` falso.
- **`ERP_MOCK_URL` do `.env.example` não é lida pelo `app`** (ver [erp-mock.md](erp-mock.md)).
- **Teste de carga só local**: roda em Linux/WSL (usa `docker exec`, `ip route` etc.) e não está no CI.
- **API fora do host do Docker volta a quebrar o webhook**: com a API no Windows (fluxo antigo) e sem `API_HOST_IP`, a Evolution leva `ECONNREFUSED 172.17.0.1:8000`, porque `host-gateway` aponta para a VM do WSL e não para o Windows.

- **O merge na `main` NÃO é mais o deploy (desde 2026-12-19, spec 064).** Antes, o CI verde na `main` publicava sozinho (`workflow_run`); agora só o botão manual publica, e a VPS fica na versão anterior até alguém clicar (merge sem clique = código na `main` que não está no ar; o próximo clique leva tudo junto, inclusive migrations). O portão humano continua sendo a **avaliação local do dono** (`/executar` sobe a branch do PR no local e o merge só vem com o OK dele; CLAUDE.md §2). No clique, o único freio é, para a conversa da IA, o eval de passo real, que **só avisa** (reprovou, sem chave ou acima do teto: `::warning::` e bloco AVISO no resumo, e o deploy segue). Quem não ler o resumo do run publica mesmo assim. Cada rodada paga LLM real (estimativa de cerca de US$ 0,75 com o modelo do CD, anotada no CLAUDE.md §1.6; teto US$ 1,00 desde 2026-12-14).
- **Teto do eval em vários lugares (atualizado no M45).** US$ 1,00 vive em `backend/evals/passo/__main__.py` (`TETO_PADRAO_US`) e **duas vezes** em `cd.yml` (`--teto-us 1.00` e o texto do aviso do código 4). (O US$ 0,70 do teste automático do perfil, `TETO_TESTE_US`, saiu junto com o teste na spec 045.) Mudar um sem os outros desalinha o CD.
- **Primeiro deploy pelo CD exige o passo manual do dono** (chave dedicada, receptor instalado em `/usr/local/sbin/receber-deploy`, linha com comando forçado no `authorized_keys`, ambiente `producao` com segredos). O ambiente `producao` só aceita a `main`, então o CD só roda com o workflow já na `main`. O primeiro deploy levou junto tudo que ficou sem publicar; hoje, como o merge não publica, o próximo clique faz o mesmo.
- **A chave do CD publica código como root.** O comando forçado impede shell, mas o pacote enviado roda o `deploy-remoto.sh` como root na VPS. Por isso a chave só vive no ambiente `producao` (restrito à `main`); `DEPLOY_KNOWN_HOSTS` precisa ser conferido pela impressão digital do servidor.
- **O receptor se atualiza um deploy atrasado.** O `deploy-remoto.sh` reinstala o `receber-deploy.sh` depois do health check; o receptor em execução (que chamou o script) segue a versão antiga até o deploy seguinte. Mudança no protocolo do receptor pede dois deploys.
- **`concurrency` do CI não cancela na `main`.** Nas branches o push novo cancela o anterior; na `main` não, porque um CI cancelado deixaria os jobs filtrados do push dele sem rodar (antes da spec 064 também deixaria o merge sem CD, que dependia do `workflow_run`). O CD ainda compara com o commit **realmente publicado** (`REVISION`).
- **Release legado sem `REVISION` = base desconhecida.** `versao` volta vazio, o decisor trata como "tudo mudou" e roda o eval por segurança (`commit publicado desconhecido`). Vale para o primeiro deploy pelo CD.
- **`.github/` não é implantável, mas `cd.yml` liga o CI.** Mudar só o `cd.yml` não publica nada (CD pula), mas liga os jobs `infra` e `backend` (o `test_workflow_cd.py` está no backend); só `ci.yml` e o `mudancas.py` ligam **todos** os jobs. Arquivos de fora do `backend/` que só os testes do backend conferem (receptor, `deploy-remoto.sh`, `cd.yml`, `openapi.json` do painel, dados do ERP simulado e, desde a spec 074, as travas, o `prova.yml`, o `docs/retro.md` e as instruções dos agentes) também ligam o Backend: teste novo do backend que leia arquivo de fora precisa entrar em `CAMINHOS_JOB["backend"]`.
- **`.md` do prompt do agente é código.** `backend/app/application/agente/templates/sistema_base.md` está dentro de `backend/app/`, então conta como implantável e como conversa da IA; qualquer outro `.md` fora de `backend/app/` é documentação para o CD. Para o CI, os de `MD_TESTADO` são a exceção: ligam o `backend`.
- **`pyyaml` entrou como dependência de dev** (`backend/pyproject.toml`) só para os testes lerem os workflows.
- **Mexer em qualquer coisa de `infra/prod/` liga o job `backend` do CI** (M37): os testes do Caddyfile, do backup, da restauração e dos IPs moram em `backend/tests/unit/`. O job `infra` (compose, portas, `shellcheck infra/prod/*.sh`) continua rodando junto.
- **A senha do crypt é o ponto único de falha do backup.** Sem ela os dados no R2 são ilegíveis; ela só existe no `rclone.conf` da VPS e no cofre do dono. Perder os dois = backup inútil. As chaves do R2, ao contrário, podem ser refeitas no painel da Cloudflare.
- **Backup nunca validado é só esperança.** O `backup.sh` não restaura nada sozinho: quem confere é o dono, com `restaurar.sh` (padrão seguro), uma vez por mês e logo depois do primeiro backup (`deploy-vps.md`, seção 8, parte 7). O que o Healthchecks garante é que o script terminou sem erro, não que o dump seja restaurável.
- **O log "FALHOU (código N): nada foi apagado" é só um aviso otimista.** O `trap` roda para qualquer erro, inclusive de uma falha no meio da retenção (um `deletefile` que falha depois de outros terem apagado). A garantia real é a ordem: dump, mídias e só então retenção.
- **O backup copia o que o `rclone sync` vê, sem snapshot do banco com as mídias.** Banco e mídias são copiados em momentos diferentes (minutos de diferença); uma mídia criada entre os dois pode aparecer sem a mensagem, ou ao contrário. Aceitável para o uso (fotos e áudios do chat).
- **Dois mecanismos de fecho de portas.** O `ufw` (via `cloudflare-ips.sh`) e o Docker (`127.0.0.1` no override) são independentes: o script não mexe nas portas publicadas pelo Docker, que continuam presas ao `127.0.0.1` pelo `docker-compose.prod.yml`.
- **Timer do `cloudflare-ips` ligado, service dormindo.** O `deploy-remoto.sh` liga todo `*.timer` do release; o service só age se `/etc/caddy/cloudflare` existir (`ConditionPathIsDirectory`). Sem a marca `ufw-fechado` (criada só pelo `cloudflare-ips` completo) ele só atualiza o Caddy, nunca o `ufw`. Por isso "manter aberto" é `cloudflare-ips --abrir` (tira a marca), e não `systemctl disable` nem remover a pasta (o próximo deploy religa todo timer).
- **`cloudflare-ips --so-caddy` vem antes da nuvem laranja.** Sem o `ips.caddy` o Caddy não confia na Cloudflare e `{client_ip}`/`X-Real-IP` é o IP dela: o limite de login por IP juntaria todo mundo. Com a nuvem cinza o arquivo é inofensivo. O checklist dos 20 logins falhos só vale depois dele.
- **O `Caddyfile` depende do `sed` do deploy.** A linha `DOMINIO {` precisa continuar exatamente assim e o bloco global `{ servers { ... } }` precisa vir antes (o `test_caddyfile.py` cobre); o `import` com glob só não falha porque o Caddy trata glob sem arquivo como aviso (segundo o comentário do próprio `Caddyfile`; nenhum teste roda um Caddy de verdade).
- **A regra de retenção do backup mora em `backend/scripts/backup_retencao.py`, não em `backend/app/domain/`, de propósito.** `mudancas.py` trata `backend/app/domain/` inteira como "conversa da IA": uma regra de backup ali faria cada mudança dela rodar o roteiro real pago no CD (decisão do dono, 2026-12-11, spec 027). A regra é pura (7 dias; a mais recente de cada semana ISO nos 28 dias anteriores; a mais recente de cada mês nos 6 meses anteriores; 17 cópias com backups diários; nunca apaga a mais recente nem datas futuras) e tem os testes em `tests/unit/scripts/test_retencao_backup.py`.

## Specs relacionadas

- [012-ci-enxuto-cd](../specs/012-ci-enxuto-cd/prd.md) ([tech-spec](../specs/012-ci-enxuto-cd/tech-spec.md)): CI só em push com filtro por pasta, CD automático no merge (virou só botão manual na spec 064), receptor SSH e aposentadoria do `deploy.ps1`.
- [027-cloudflare-protecao-backup](../specs/027-cloudflare-protecao-backup/prd.md) ([tech-spec](../specs/027-cloudflare-protecao-backup/tech-spec.md)): backup diário no R2 (`backup.sh`, `restaurar.sh`, `backup_retencao.py`), Caddy atrás da Cloudflare, `cloudflare-ips.sh`, timers instalados pelo `deploy-remoto.sh` e `infra/prod/` ligando o job `backend` do CI (#437 a #441).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md) ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)): cenário k6 `primeiras_simultaneas` e a checagem de respostas e de conversa única em `checar_contagem.py`.
- [064-cd-so-manual](../specs/064-cd-so-manual/prd.md): o CD perdeu o gatilho `workflow_run`; só o botão manual publica e o merge na `main` não publica mais (EQ-498).
- [035-eval-proximo-turno](../specs/035-eval-proximo-turno/prd.md) ([tech-spec](../specs/035-eval-proximo-turno/tech-spec.md)): o CI roda `python -m evals.passo --modo fake` no lugar do eval fake e do roteiro da Power; o CD roda `evals.passo --modo real` com teto de US$ 1,00 e lê `*-passo-*.json` no resumo (M45, EQ-222).
- [074-fluxo-com-prova](../specs/074-fluxo-com-prova/prd.md) ([tech-spec](../specs/074-fluxo-com-prova/tech-spec.md)): o `prova.yml` e os caminhos novos que ligam o job `backend` (`CAMINHOS_JOB` e `MD_TESTADO`); detalhes em [fluxo-dev.md](fluxo-dev.md) (EQ-565).
