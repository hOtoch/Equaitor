# Deploy na VPS (1 vCPU, um domínio)

Guia para colocar a plataforma no ar numa VPS pequena, no formato usado no primeiro deploy
(Ubuntu 26.04, 1 vCPU, 4 GB, Hostinger). O desenho: **um domínio só**, com o Caddy na frente servindo
o painel em `/` e a API em `/api`. Assim o navegador fala com uma origem única (sem CORS entre sites)
e o cookie de sessão funciona com `Secure`.

```
navegador --HTTPS--> Caddy (443)
                      |-- /api/*  -> API (uvicorn, 127.0.0.1:8000)   (prefixo /api removido)
                      '-- /*      -> painel (next start, 127.0.0.1:3000)
Postgres, Redis e Evolution: Docker, só em 127.0.0.1 (5432, 6379, 8080)
```

Arquivos de produção em [`infra/prod/`](../infra/prod):

| Arquivo | Vai para |
|---|---|
| `docker-compose.prod.yml` | override do `infra/docker-compose.yml` (portas presas em `127.0.0.1`, `restart: unless-stopped`) |
| `Caddyfile` | `/etc/caddy/Caddyfile` (troque `DOMINIO`) |
| `atendimento-api.service`, `atendimento-worker.service`, `atendimento-painel.service` | `/etc/systemd/system/` |
| `deploy-remoto.sh` | roda na VPS a cada deploy (chamado pelo receptor): release, migrations, systemd, Caddy, rollback |
| `receber-deploy.sh` | `/usr/local/sbin/receber-deploy`: receptor SSH da chave do CD (instalação inicial manual; depois o `deploy-remoto.sh` o atualiza) |
| `backup.sh`, `restaurar.sh`, `backup.env.example`, `atendimento-backup.{service,timer}` | backup diário no R2 e restauração (seção 8, partes 3 e 7); o deploy instala o service e o timer, e `backup.env.example` vira `shared/backup.env`; o timer fica ativo, mas o service é pulado até existir `shared/backup.env` |
| `cloudflare-ips.sh`, `atendimento-cloudflare-ips.{service,timer}` | IPs da Cloudflare no Caddy e no `ufw` (seção 8, parte 5); o deploy instala o script em `/usr/local/sbin/cloudflare-ips` e liga os timers |

O CD fica em [`.github/workflows/cd.yml`](../.github/workflows/cd.yml) e a decisão do que publicar em
[`backend/scripts/mudancas.py`](../backend/scripts/mudancas.py).

## 1. Recursos

A pilha mede cerca de **1,5 a 2 GB de RAM**: Postgres + Redis ~130 MB, Evolution e seus bancos
~200 a 300 MB, API + 1 worker ~300 a 400 MB, painel (`next start`) ~150 a 250 MB, SO + Docker
~400 MB. Crie **2 GB de swap** como folga para picos.

## 2. Preparar a VPS (uma vez, como root)

- **Acesso por chave SSH** (não por senha): gere uma chave na sua máquina e cole a pública no painel
  da hospedagem (Hostinger: VPS → Gerenciar → Configurações → Chaves SSH).
- **Swap**: `fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile`
  e a linha `/swapfile none swap sw 0 0` no `/etc/fstab`.
- **Firewall**: `ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable`
  (libere o SSH **antes** de ligar; a seção 8 troca o "80/443 para todos" por "80/443 só para a Cloudflare", por último). Atenção: portas publicadas pelo Docker passam por cima do ufw;
  por isso o override de produção prende Postgres, Redis e Evolution em `127.0.0.1`.
- **Usuário de serviço**: `useradd --system --create-home --home-dir /opt/atendimento --shell
  /usr/sbin/nologin atendimento && usermod -aG docker atendimento`.
- **Pacotes** (fontes oficiais): Docker + Compose, Caddy (repositório da Caddy), Node 24 (NodeSource)
  e `uv` (`curl -LsSf https://astral.sh/uv/install.sh | env UV_INSTALL_DIR=/usr/local/bin sh`).

## 3. Variáveis do `.env` de produção

O `.env` fica em `/opt/atendimento/app/.env` (raiz do repo; o backend lê `../.env`), dono
`atendimento`, permissão `600`. Gere os segredos **no servidor** (`openssl rand -hex 24`), nunca
copie os do dev. Troque `dominio.com` pelo seu domínio.

| Variável | Valor em produção | Por quê |
|---|---|---|
| `COOKIE_SECURE` | `true` | O cookie `sessao` só trafega por HTTPS |
| `CONFIAR_PROXY` | `true` | A API está atrás do Caddy: no limite de tentativas de login usa o `X-Real-IP` (o Caddy o sobrescreve sempre com o IP real do visitante, que atrás da Cloudflare vem do `CF-Connecting-IP`) e, sem ele, o **último** IP do `X-Forwarded-For` |
| `TURNSTILE_SECRET` | **só na parte 2 da seção 8** (vazio ou ausente = desligado) | Segredo do Turnstile, conferido no servidor a cada login. **Só ponha depois** de o painel publicado ter a chave pública (senão todo login dá erro 400) |
| `CORS_ORIGINS` | `https://dominio.com` | Origem exata do painel; o CORS usa credenciais, não aceita `*` |
| `API_PUBLICA_URL` | `https://dominio.com/api` | Base das URLs de mídia (imagens/áudios) que a API devolve |
| `PAINEL_URL` | `https://dominio.com` | Base do link da conversa na mensagem ao vendedor |
| `POSTGRES_PASSWORD`, `DATABASE_URL` | senha forte (a mesma nos dois) | Não deixe `atendimento/atendimento` |
| `EVOLUTION_API_KEY`, `EVOLUTION_WEBHOOK_TOKEN`, `EVOLUTION_DB_PASSWORD` | valores novos e secretos | Os do `.env.example` são só de dev |
| `EVOLUTION_WEBHOOK_URL` | `https://dominio.com/api/webhooks/evolution` | O webhook entra pelo domínio (a API escuta só em `127.0.0.1`) |
| `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` | os mesmos do dev | Provedor e modelos |
| `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` | suas chaves | Só no `.env` do servidor; o dono coloca com `nano`, sem passar por histórico de shell |
| `SEED_SENHA_DEMO` | **ausente** | Em produção não rode o seed da loja demo |
| `CHAVE_MESTRA_SEGREDOS` | chave Fernet gerada no servidor (**antes do merge do M36**) | Cifra as chaves do Mercado Phone de cada loja no banco. Gere com `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. **Perdê-la = todos os donos colarem a chave de novo**: guarde no mesmo cofre/backup das outras chaves do `.env` (não junto do dump do banco). Sem ela o ERP de todas as lojas fica desligado |
| `MERCADOPHONE_API_KEY` | **só durante a transição** | Chave única antiga; só o `migrar_chave_erp.py` a lê. Depois da transição, apague a linha |

`NEXT_PUBLIC_API_URL` não fica no `.env` do servidor: é lida **no build** do painel (abaixo).

### Chave do Mercado Phone por loja (M36, spec 025)

O deploy do M36 tira a chave do ERP do `.env` e passa a guardá-la **por loja, cifrada no banco**. Como o CD publica
pelo botão (antes de 2026-12-19, sozinho no merge), a ordem importa (o `.env` tem de estar pronto **antes**):

1. **Antes de publicar**: gere a `CHAVE_MESTRA_SEGREDOS` (comando na tabela acima) e ponha no `.env` da VPS
   (`/opt/atendimento/app/.env`). Guarde uma cópia no mesmo backup das outras chaves.
2. **Publicar** (botão do CD; na época, o merge na `main`): o CD publica e aplica a migration `0020` (cria `credencial_erp`; ela **não** copia nada do `.env`).
   A partir daqui, até o passo 3, o ERP da Power **não sincroniza** (loja sem chave é pulada; o estoque salvo é mantido).
3. **Rode a transição** na VPS (mesmo padrão dos outros comandos da equipe, ver seção 5; `--simular` antes, se quiser):

   ```
   cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
     uv run --no-sync python scripts/migrar_chave_erp.py --simular
   cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
     uv run --no-sync python scripts/migrar_chave_erp.py
   ```

   Ele copia a `MERCADOPHONE_API_KEY` (cifrada) para toda loja que já tem conexão com o ERP e ainda não tem chave
   própria; rodar de novo é seguro (quem já tem não é tocado). Sai com código 2, sem gravar nada, se faltar a
   `MERCADOPHONE_API_KEY`, se ela não for um link MCP, `mpl_...` ou `mpk_...`, ou se a chave mestra faltar.
4. **Apague `MERCADOPHONE_API_KEY` do `.env`** (nada em `app/` a lê mais) e confira com o smoke de uma loja
   (`scripts/mercadophone_smoke.py --email dono@loja.com`, só leitura; ver [mercadophone.md](mercadophone.md)).

Depois disso cada dono pode trocar a chave em Ajustes (**Trocar chave**); vale na chamada seguinte, sem reiniciar. Se
a chave mestra se perder, todas as lojas aparecem como "chave recusada" até colarem a chave de novo.

## Atualizar a versão no ar (o CD)

Depois do preparo (seções 2 e 3), do primeiro deploy e do passo único do CD (abaixo), **toda atualização é o botão
manual**: GitHub > Actions > CD > Run workflow (veja "Botão manual", abaixo). O workflow [`cd.yml`](../.github/workflows/cd.yml)
tem **um único gatilho, o `workflow_dispatch`**. **O merge na `main` não publica mais** (decisão do dono em 2026-12-19, spec 064,
EQ-498: ele testa tudo no local e publica quando decidir; até então o CI verde na `main` disparava o CD sozinho). Merge sem clicar
no botão deixa a VPS na versão anterior. Não existe mais script na máquina do dono (o `deploy.ps1` e o clone em `D:\` saíram).

O que o CD faz, em ordem (a decisão de cada passo vem de [`backend/scripts/mudancas.py`](../backend/scripts/mudancas.py), com testes):

1. faz o checkout do `ref` informado no botão (padrão `main`), pergunta à VPS qual commit está no ar (`ssh … versao`) e compara com o novo (`git diff --name-only`);
2. a decisão (`mudancas.py cd`) recebe sempre `--manual`, então **o botão publica sempre**, mesmo que só docs, `.claude/`, `.github/` ou
   `.md` fora de `backend/app/` tenham mudado (a regra "só isso não publica" do `mudancas.py` só vale sem `--manual`, que o CD não usa mais). O prompt
   do agente é `.md` dentro de `backend/app/`, então conta como código para o eval;
3. se a **conversa da IA mudou** (agente, perfil de atendimento, adaptadores da LLM, `domain/`, `evals/`, `pyproject.toml`/`uv.lock`),
   roda o **eval de passo** com a **LLM real** (veja "Eval real no CD", abaixo; era o roteiro da Power até o M44). Reprovou, sem chave ou acima do teto: só **avisa**, o deploy segue;
4. faz o build do painel no runner (`NEXT_PUBLIC_API_URL=/api`) e recusa o bundle se tiver `localhost:8000`;
5. envia `git archive` do commit + `.next` por SSH para o receptor da VPS (`ssh … "implantar <sha> <dominio>"`). O receptor extrai o
   release em `/opt/atendimento/releases/<data>-<sha7>`, grava `REVISION` e roda o [`deploy-remoto.sh`](../infra/prod/deploy-remoto.sh), que
   instala dependências, sobe a infra, aplica as migrations, atualiza systemd e Caddyfile, aponta `/opt/atendimento/app` para o
   release e reinicia API, worker e painel;
6. **se a API ou o painel não responderem em 2 min, a VPS volta sozinha para o release anterior** (o run fica vermelho);
7. guarda os 3 releases mais recentes, confere `https://<dominio>/api/health` e `/login` e escreve o resumo do run (commit novo,
   publicado antes, se o eval rodou e por quê, resultado e custo do eval).

Os deploys entram numa **fila** (`concurrency: cd-producao`, sem cancelar): dois cliques seguidos publicam um depois do outro.
O `.env` de produção e as mídias do chat ficam em `/opt/atendimento/shared` (fora dos releases; cada release tem links para eles).
Migrations só aditivas: o rollback volta o código, não desfaz migration. (A `0030`, spec 045, também é aditiva, mas **promove** versões de perfil pendentes: ver a seção do perfil de atendimento, mais abaixo.)

**Exceção: a migration `0022` (spec 031) junta e apaga conversas duplicadas** (deixa uma conversa por lead e cria o índice único em `conversas.lead_id`); o rollback do código funciona com o índice único, mas as conversas apagadas não voltam. Antes de publicar, confira na VPS quantas existem: `SELECT lead_id, count(*) FROM conversas GROUP BY 1 HAVING count(*) > 1;`. Se houver, avise o dono: a migration move as mensagens para a conversa mais recente, então nada se perde, mas o histórico vira uma conversa só.

### Botão manual (refazer, voltar de versão, forçar ou pular o eval)

GitHub > **Actions** > **CD** > **Run workflow**. Dois campos:

| Campo | Valores | Para que serve |
|---|---|---|
| `ref` | commit, branch ou tag (padrão `main`) | O que publicar. Para **voltar de versão**, informe o SHA de um commit antigo bom. |
| `roteiro` (o nome ficou; é o eval de passo) | `automatico` (padrão), `forcar`, `pular` | `automatico`: roda só se a conversa mudou em relação ao que está no ar. `forcar`: roda sempre. `pular`: nunca roda (emergência; o resumo registra o pulo). |

O botão **sempre publica**, mesmo quando só docs mudaram (serve para publicar uma versão nova, refazer um deploy que falhou ou reaplicar o mesmo commit).
Deixe "Use workflow from" em `main` (o ambiente `producao` só aceita a `main`); o commit a publicar é o campo `ref`.

### Eval real no CD (LLM paga)

O CD roda `uv run python -m evals.passo --modo real --teto-us 1.00 --confirmo-custo --saida $RUNNER_TEMP/eval` no runner: os 70 casos de próximo turno, 3 tentativas cada, mais a fumaça de 5 conversas simuladas. Isso **gasta dinheiro de verdade**
(estimativa de cerca de US$ 0,75 por rodada com o modelo do CD, anotada no `CLAUDE.md` §1.6), por isso há um teto: se a estimativa passar de US$ 1,00, a fumaça cai para 1 tentativa e, se ainda passar, o eval nem começa. Exceção de
custo autorizada pelo dono em 2026-12-06 (spec 012; o teto foi de US$ 0,50 para US$ 0,70 em 2026-12-05, spec 010, e de US$ 0,70 para **US$ 1,00 em 2026-12-14**, spec 035, porque o eval de passo tem mais casos que o roteiro antigo de 22). A chave é **separada** da chave de produção, vive só no segredo `ROTEIRO_ANTHROPIC_API_KEY` (ou `ROTEIRO_OPENAI_API_KEY`, quando `LLM_PROVIDER=openai`) do ambiente
`producao` (o nome do segredo, do input `roteiro` e do step ficou) e deve ter **limite de gasto no provedor** (crie uma chave só para isso, com teto mensal baixo).

Códigos do eval: 0 ok, 1 reprovou (caso crítico em 2 de 3, `XPASS` ou controle negativo aprovado), 2 uso inválido ou sem chave da LLM, 3 faltou confirmar o custo, 4 estimativa ou gasto
acima do teto. Código diferente de 0 vira `::warning::` e um bloco **AVISO** no resumo do run: **o deploy já seguiu**, então
leia o resumo depois de cada deploy que mexeu na conversa e corrija a regressão num commit novo.


### Passo único do dono (antes do primeiro deploy pelo CD)

Faça uma vez; nada disso é refeito a cada deploy. O primeiro deploy pelo CD só funciona com o receptor já instalado na VPS.

1. **Gerar a chave dedicada do CD** (na sua máquina, sem senha, só para isso; nunca reaproveite a chave pessoal):
   ```bash
   ssh-keygen -t ed25519 -N "" -C cd-github -f ./cd-github
   ```
   Saem `cd-github` (privada, vai para o GitHub) e `cd-github.pub` (pública, vai para a VPS). Apague os dois arquivos da máquina
   depois de cadastrar.
2. **Instalar o receptor na VPS** (com a chave que você já usa como root; o `deploy-remoto.sh` o mantém atualizado nos deploys seguintes):
   ```bash
   scp infra/prod/receber-deploy.sh root@<ip>:/usr/local/sbin/receber-deploy
   ssh root@<ip> 'chmod 755 /usr/local/sbin/receber-deploy'
   ```
3. **Cadastrar a chave do CD com comando forçado** no `/root/.ssh/authorized_keys` da VPS (uma linha, com o conteúdo de `cd-github.pub` no fim):
   ```
   command="/usr/local/sbin/receber-deploy",no-pty,no-port-forwarding,no-agent-forwarding,no-X11-forwarding ssh-ed25519 AAAA… cd-github
   ```
   Assim a chave não abre shell: só entende `versao` e `implantar <sha> <dominio>`; qualquer outro pedido sai com erro sem executar nada.
   Limite honesto: o pacote enviado roda o `deploy-remoto.sh` como root, então **quem tem essa chave consegue publicar código**.
   Por isso ela fica só no ambiente `producao` do GitHub.
4. **Impressão digital do servidor** para o `DEPLOY_KNOWN_HOSTS` (o CD usa `StrictHostKeyChecking=yes`):
   ```bash
   ssh-keyscan -H <ip-ou-host>
   ```
   **Confira a impressão digital** antes de colar (`ssh-keygen -lf <(ssh-keyscan <ip-ou-host> 2>/dev/null)` deve bater com a que o
   painel da hospedagem ou um `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` na VPS mostra); sem isso o `known_hosts`
   pode ter sido forjado na rede.
5. **Ambiente `producao` no GitHub** (Settings > Environments > New environment), com a regra **"Deployment branches": só `main`**:

   | Tipo | Nome | Valor |
   |---|---|---|
   | Segredo | `DEPLOY_SSH_KEY` | conteúdo inteiro da chave privada `cd-github` |
   | Segredo | `DEPLOY_KNOWN_HOSTS` | saída do `ssh-keyscan -H` conferida |
   | Segredo | `DEPLOY_HOST` | `root@<ip>` |
   | Segredo | `DEPLOY_DOMINIO` | o domínio sem `https://` (ex.: `dominio.com`) |
   | Segredo | `ROTEIRO_ANTHROPIC_API_KEY` | chave da LLM só do eval, com limite de gasto no provedor |
   | Segredo | `ROTEIRO_OPENAI_API_KEY` | idem, usada quando `LLM_PROVIDER=openai` |
   | Variável | `LLM_PROVIDER`, `LLM_MODEL`, `LLM_FALLBACK_MODEL` | os mesmos do `.env` de produção (o modelo precisa ter preço em `app/domain/precos.py`) |

6. **Teste**: Actions > CD > Run workflow com `roteiro = pular`. O resumo do run mostra o commit novo e o publicado antes.

O ambiente `producao` só aceita a `main`, então o CD só roda com "Use workflow from" = `main`. O primeiro deploy pelo CD
(M24) levou junto tudo que ficou sem publicar; como o merge não publica mais, o mesmo vale agora: o próximo clique leva tudo que entrou na `main` desde o último deploy. Acompanhe o run.

### Se o CD falhar

- **Vermelho antes de enviar** (SSH, build, bundle com `localhost:8000`): nada foi publicado. Corrija e rode de novo pelo botão (`ref` = o mesmo commit).
  Erro de SSH: confira `DEPLOY_HOST`, `DEPLOY_KNOWN_HOSTS` (se o IP ou a chave do servidor mudou, gere de novo com `ssh-keyscan -H`), a linha
  do `authorized_keys` e se `/usr/local/sbin/receber-deploy` existe e é executável.
- **Vermelho no envio** (health check da VPS): a VPS já voltou para o release anterior sozinha. Veja o log do run e `journalctl -u atendimento-api -u atendimento-worker -u atendimento-painel` na VPS; corrija num commit novo.
- **Vermelho só na conferência pelo domínio** (`/api/health` ou `/login`): o release está no ar mas algo na frente (Caddy, DNS, certificado) falhou. Veja `journalctl -u caddy`.
- **Deploy publicou uma versão ruim**: botão manual com `ref` = o SHA do commit anterior bom (e `roteiro = pular` se for urgente). Migrations não voltam: elas são só aditivas.
- **Rollback direto na VPS**, se o GitHub estiver fora: `ln -sfn /opt/atendimento/releases/<anterior> /opt/atendimento/app && systemctl restart atendimento-api atendimento-worker atendimento-painel`.
- **Eval com AVISO**: o deploy seguiu; veja o bloco no resumo. Código 2 = sem chave ou chave inválida; 4 = acima do teto. Se for preciso publicar sem esperar, use `roteiro = pular` no botão.
- Emergência com o CD quebrado: as seções 4 e 5 abaixo descrevem o passo a passo à mão. O script antigo (`deploy.ps1`) ficou só no histórico do git (`git log --diff-filter=D -- infra/prod/deploy.ps1`) e **não** deve ser usado.

As seções abaixo descrevem o que o CD faz por baixo, passo a passo (útil para entender ou fazer à mão).

## 4. Enviar o código

O repositório é privado: em vez de clonar na VPS (o que exigiria credencial do GitHub lá), envie um
pacote do `main`.

1. **Build do painel fora da VPS** (1 vCPU não aguenta o `next build` com folga; o CD faz no runner), com a API em `/api`:
   ```bash
   cd frontend && NEXT_PUBLIC_API_URL=/api npm run build
   ```
   Confira: `grep -r "localhost:8000" .next/static` não pode achar nada. (No Windows, rode pelo PowerShell: o Git Bash converte `/api`
   num caminho do Windows e esse valor vai parar no bundle.)
2. **Pacotes**: `git archive --format=tar.gz -o app.tar.gz HEAD` e
   `tar -czf next.tar.gz --exclude=.next/cache --exclude=.next/dev .next` (em `frontend/`; no Git Bash
   use `tar --force-local` se o destino tiver `C:`).
3. **Na VPS**: extraia `app.tar.gz` em `/opt/atendimento/app` (o `.env` é preservado), substitua
   `frontend/.next` pelo `next.tar.gz`, `chown -R atendimento:atendimento /opt/atendimento` e instale as
   dependências como `atendimento`:
   ```bash
   cd /opt/atendimento/app/backend && UV_CACHE_DIR=/opt/atendimento/.cache/uv uv sync --no-dev --frozen
   cd ../frontend && npm ci --omit=dev
   ```

## 5. Subir

Na raiz do repo na VPS:

```bash
docker compose -f infra/docker-compose.yml -f infra/prod/docker-compose.prod.yml --env-file .env \
  up -d --wait postgres redis evolution-postgres evolution-redis evolution-api
sudo -u atendimento -H bash -c 'cd backend && UV_CACHE_DIR=/opt/atendimento/.cache/uv uv run --no-sync alembic upgrade head'
cp infra/prod/*.service /etc/systemd/system/ && systemctl daemon-reload
systemctl enable --now atendimento-api atendimento-worker atendimento-painel
sed "s/^DOMINIO {/dominio.com {/" infra/prod/Caddyfile > /etc/caddy/Caddyfile && systemctl reload caddy
```

Não suba `postgres-test` (só testes) nem `erp-mock` (só dev/demo). O Caddy emite e renova o
certificado sozinho (o domínio precisa apontar para o IP da VPS e as portas 80/443 estarem abertas).

Sem domínio próprio ainda, `<ip-com-hifens>.sslip.io` (ex.: `189-24-10-237.sslip.io`) resolve para o
IP e recebe certificado de verdade; para trocar depois, mude a linha do domínio no Caddyfile e as três
URLs do `.env` (`CORS_ORIGINS`, `PAINEL_URL`, `API_PUBLICA_URL`, mais `EVOLUTION_WEBHOOK_URL`), recarregue o
Caddy e reinicie API e worker.

Crie a primeira loja e o login do dono (a senha provisória aparece uma única vez):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/criar_loja.py --nome "Loja X" --email dono@loja.com
```

A loja nova nasce com a **IA desligada** ("aguardando onboarding"): o dono preenche o onboarding no painel e envia, e a
equipe libera depois da reunião (mesmo padrão do comando acima, com o script `liberar_loja.py`):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/liberar_loja.py --listar
```

Troque `--listar` por `--ver --email dono@loja.com` (respostas do onboarding, para a reunião), `--liberar --email
dono@loja.com` (a IA passa a atender; `--forcar` libera sem o envio do onboarding) ou `--suspender --email dono@loja.com`
(pausa). As lojas que já existiam quando a migration 0011 foi aplicada ficam `liberado`. Detalhes em [apps/onboarding.md](apps/onboarding.md).

Desde a M26 (spec 014) existe o **admin geral** da plataforma: um login **sem loja** que libera/suspende a IA, cria lojas,
redefine senhas e decide perfis pela tela **Lojas** do painel (os comandos acima continuam valendo). Não há tela para criar
o admin: o primeiro (e os seguintes) é criado na VPS, e a senha provisória aparece uma única vez:

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/admin.py --criar --email voce@empresa.com
```

`--listar`, `--desativar` (tira o acesso na hora e derruba as sessões) e `--reativar` completam o comando. A migration 0017
é só aditiva (a coluna antiga `usuarios.equipe` fica sem uso), então o rollback do CD para um release anterior não quebra
as lojas; só o admin deixa de entrar até a versão nova voltar. Detalhes em [apps/auth.md](apps/auth.md).

Quando o dono enviar um **perfil de atendimento** (voz da loja, pela página "Como sua IA atende" ou pela aba opcional do
onboarding), ele **vale na hora** (spec 045): não há teste automático, aprovação da equipe, job nem LLM no worker para isso.
O dono marca um aceite ao enviar, e o banco guarda quem enviou, quando e o texto aceito; cada mensagem da IA grava a versão
do perfil que valia. A equipe só consulta e, se preciso, derruba, com o script `perfil_atendimento.py` (o release é um `git
archive` do repositório, então `scripts/` já vai junto; nada do comando é pago):

```bash
cd /opt/atendimento/app/backend && sudo -u atendimento -H env UV_CACHE_DIR=/opt/atendimento/.cache/uv \
  uv run --no-sync python scripts/perfil_atendimento.py --ver --email dono@loja.com
```

O `--ver` mostra a versão em uso (quem enviou, o aceite, as respostas do formulário e o texto que entra no prompt; com
`--versao N`, uma antiga ou recusada). Troque por `--recusar --email dono@loja.com --motivo "..."` (**derruba** a versão em
uso: volta a anterior ou o padrão da Power, e o dono vê o motivo) ou `--mensagem <uuid-da-mensagem>` (que versão do perfil
valia naquela resposta da IA, com o formulário e o aceite: a prova diante de uma resposta ruim). Saíram `--listar`,
`--testar` e `--aprovar`.

**Migration `0030` (spec 045)**: é aditiva (as colunas e as situações do teste automático ficam sem uso) e
**promove** as versões pendentes (`em_teste`, `em_revisao` e as recusadas pelo teste automático) a `aprovado` (as recusas da
equipe ficam como estão). O rollback do CD para um release anterior à 0030 funciona sem `downgrade` (a promoção não é desfeita, e o
código antigo volta a mostrar essas versões como aprovadas). Jobs
`testar_perfil_atendimento` que ainda estejam na fila do Redis no deploy são descartados pelo arq (função desconhecida).
A migration 0012 deixou as lojas existentes com o perfil ligado e **sem versão**, ou seja, no padrão da Power; a 0013 converte
as versões que já existiam para o formato do formulário (e apaga a voz lida das conversas). Detalhes em
[apps/perfil-atendimento.md](apps/perfil-atendimento.md).

Depois de mudar o `.env`: `systemctl restart atendimento-api atendimento-worker`. Logs:
`journalctl -u atendimento-api -f` (idem `-worker`, `-painel`, `caddy`).

## 6. Conferir

- `https://dominio.com/api/health` responde `{"status":"ok",...}` e `http://` redireciona para `https://`.
- `https://dominio.com/login` abre; entrar com o e-mail e a senha provisória pede a troca de senha.
- O cookie `sessao` aparece com `Secure` e `HttpOnly` nas ferramentas do navegador.
- O SSE passa pelo Caddy sem travar: `curl -sN --compressed -b "sessao=<cookie de login>" https://dominio.com/api/lojas/<loja>/eventos`
  mostra `: heartbeat` a cada 15 s (a rota exige o cookie de login; o stream do chat do Simulador,
  `/api/lojas/<loja>/simulador/sessoes/<sessao>/stream`, também, e exige sessão registrada). Abrir sessão de chat não cria lead; só a primeira mensagem.
- De fora, só 22, 80 e 443 respondem (5432, 6379, 8080, 8000 e 3000 fechadas).
  Com a Cloudflare ligada até o fim (seção 8), 80 e 443 só respondem para as faixas dela.

## 7. Pendências de operação

- **Backup**: não é mais pendência. O backup diário do banco e das mídias no R2, com aviso se falhar, e a restauração estão
  na seção 8 (partes 3 e 7). Os snapshots da hospedagem continuam valendo como segunda camada, mas **não** substituem o backup
  da seção 8: ficam no mesmo provedor da VPS.
- Atualizar uma versão: o CD faz tudo, pelo botão manual (o merge na `main` não publica). À mão, só em emergência: refaça os passos 4 e 5
  (o `alembic upgrade head` aplica migrations novas) e `systemctl restart atendimento-api atendimento-worker atendimento-painel`.

## 8. Cloudflare, Turnstile e backup (passo a passo do dono, M37)

Três proteções, ligadas por você no painel da Cloudflare e na VPS, **uma de cada vez**:

- **Turnstile** no login do painel (confere que é uma pessoa, não um robô tentando senhas);
- **Backup diário** do banco e das mídias no R2 (Cloudflare), criptografado, com e-mail de aviso se falhar;
- **Proxy da Cloudflare** na frente da VPS (esconde e protege a porta de entrada).

A ordem abaixo foi pensada para o atendimento nunca cair: cada passo tem **Conferir** (como saber que deu certo) e **Desfazer**.
Se um passo não passar na conferência, **pare ali** e desfaça; não siga para o próximo. Os comandos de "VPS" rodam como `root`
na VPS (SSH) e `dominio.com` é o seu domínio.

| Parte | O que liga | Pode derrubar o atendimento? |
|---|---|---|
| 1 | Zona na Cloudflare (DNS), tudo ainda em cinza | Não: o tráfego continua indo direto à VPS |
| 2 | Turnstile no login | Só se a ordem dos dois passos for trocada (por isso a ordem) |
| 3 | R2 e backup diário | Não: roda de madrugada, num processo à parte |
| 4 | Proxy (nuvem laranja), regras e Origin CA | Cada passo é reversível em minutos |
| 5 | Firewall só para a Cloudflare (por último) | Só se algo antes estiver errado, por isso vem depois do checklist |
| 6 | Checklist e como desfazer tudo | — |
| 7 | Teste de restauração (todo mês) | Não: restaura num banco de conferência |

### Antes de começar

1. A milestone M37 já está publicada pelo CD (merge na `main` com o CD verde). Confira na VPS:
   ```bash
   ls -l /usr/local/sbin/cloudflare-ips /opt/atendimento/app/infra/prod/backup.sh /opt/atendimento/app/infra/prod/restaurar.sh
   systemctl list-timers 'atendimento-*' --no-pager
   ```
   Devem aparecer os três arquivos e os timers `atendimento-backup.timer` e `atendimento-cloudflare-ips.timer`. O Caddy já usa o
   `Caddyfile` novo, mas sem os arquivos da Cloudflare ele age exatamente como antes (certificado Let's Encrypt, sem proxy).
   O `atendimento-backup.timer` também já está ativo, mas o service é **pulado** (`ConditionPathExists`) enquanto não existir
   `/opt/atendimento/shared/backup.env` (parte 3): sem R2 configurado, nada roda nem falha. Não há `/etc/caddy/cloudflare` ainda, então o timer dos IPs existe mas **não faz nada** (de propósito). Depois do
   `cloudflare-ips --so-caddy` (parte 4.3) ele passa a só atualizar o Caddy toda semana; o `ufw` só é mexido depois da parte 5.
2. Tenha um **cofre** de senhas (gerenciador de senhas ou papel guardado) à mão. Várias chaves abaixo aparecem **uma vez só**.
3. Tenha um jeito de entrar na VPS que **não dependa do site**: o SSH (porta 22) nunca é tocado, e o painel da hospedagem
   (Hostinger) tem console de emergência.
4. Faça a parte 5 (firewall) num horário calmo, com tempo para conferir.

### Parte 1. Zona na Cloudflare (tudo em cinza)

1. Crie a conta em `dash.cloudflare.com` (plano **Free**) e clique em **Add a domain** com `dominio.com`.
2. A Cloudflare copia os registros DNS que já existem. **Compare com os de hoje** (no Registro.br ou no painel da hospedagem)
   e acrescente o que faltar (e-mail/MX, TXT de verificação...). Os registros `A` de `@` (o domínio) e `www` (só se o `www`
   já existe hoje; o Caddyfile só atende o domínio principal) devem apontar para o IP da VPS e ficar com a nuvem **cinza**
   ("DNS only"). Nuvem cinza = a Cloudflare só responde o endereço; o tráfego segue direto para a VPS, como hoje.
3. A Cloudflare mostra **dois nameservers** (algo como `ana.ns.cloudflare.com`). Anote os nameservers **atuais** antes de trocar.
4. No Registro.br: **Domínio → DNS → Alterar servidores DNS → Usar outros servidores** e troque pelos dois da Cloudflare.
   Se o **DNSSEC** estiver ligado no Registro.br, desligue-o **antes** (senão o domínio some para parte da internet).
5. Espere a Cloudflare avisar por e-mail que o domínio está **Active** (minutos a 24 h). O site não para nesse intervalo.

**Conferir** (no seu computador):
```bash
dig +short NS dominio.com          # os dois nameservers da Cloudflare
dig +short dominio.com             # o IP da VPS (cinza: nada mudou para o visitante)
curl -sI https://dominio.com/login | head -1   # HTTP/2 200
```
**Desfazer:** no Registro.br, volte aos nameservers anotados no item 3 (e religue o DNSSEC, se tinha).

### Parte 2. Turnstile no login (a ordem importa)

O Turnstile tem duas chaves: a **pública** (vai para o painel) e a **secreta** (vai para a API). Se a API passar a exigir o
Turnstile antes de o painel enviá-lo, **todo login dá erro**. Por isso: primeiro o painel, depois a API.

1. Na Cloudflare: **Turnstile → Add widget**. Nome `login-atendimento`, domínio `dominio.com` (cobre os subdomínios), modo
   **Managed**. Anote a **Site Key** (pública) e a **Secret Key**; guarde a secreta no cofre.
2. No GitHub: **Settings → Environments → producao → Variables → Add variable**: nome `NEXT_PUBLIC_TURNSTILE_SITE_KEY`,
   valor = a Site Key. É uma **variável**, não segredo (ela fica visível no JavaScript do painel de qualquer jeito).
3. **Publique o painel de novo** para a chave entrar no build: Actions → **CD** → Run workflow, `ref = main`, `roteiro = pular`
   (o botão sempre publica; ver "Botão manual"). Se a M37 ainda nem foi publicada, este mesmo clique a publica.
4. **Confira o painel** antes de continuar: `https://dominio.com/login` mostra o quadradinho de verificação do Turnstile e o
   login continua funcionando (a API ainda ignora o token).
5. **Só agora** ponha o segredo na VPS e reinicie a API:
   ```bash
   nano /opt/atendimento/app/.env          # acrescente a linha:  TURNSTILE_SECRET=<a Secret Key>
   systemctl restart atendimento-api
   ```
   Confira também que a linha `CONFIAR_PROXY=true` está no `.env` (seção 3).

**Conferir:**
```bash
curl -s -X POST https://dominio.com/api/auth/login -H 'content-type: application/json' \
  -d '{"email":"teste@teste.com","senha":"x"}'
```
Deve responder `verificacao_humana` (código 400): sem o token do widget, o login é recusado. Depois entre pelo navegador com a
sua conta: tem de funcionar. (Essa chamada conta como uma tentativa falha do seu IP; 1 não bloqueia ninguém.)
Se o serviço do Turnstile estiver fora do ar, o login **libera** (decisão do dono) e a API registra `turnstile_indisponivel` no log.

**Desfazer:** deixe a linha `TURNSTILE_SECRET=` vazia no `.env` e `systemctl restart atendimento-api`. O login volta a não
exigir verificação na hora (o widget pode continuar aparecendo, sem efeito).

### Parte 3. R2 e backup diário

O que vai para o R2 (bucket `atendimento-backup`, tudo criptografado na VPS antes de sair, pelo `rclone`): `banco/` (um dump por dia;
guarda 7 diários, 4 semanais e 6 mensais), `midias/` (espelho das fotos e áudios do chat) e `midias-removidas/` (o que foi apagado
na VPS, guardado por 6 meses). **Não entram** o `.env` e a `CHAVE_MESTRA_SEGREDOS`: guarde-os no cofre.

**3.1 Bucket e token (no painel da Cloudflare)**

1. **R2 Object Storage**: se pedir, cadastre o cartão (o uso pequeno cabe na cota grátis de 10 GB). **Create bucket** com o
   nome `atendimento-backup`; deixe o acesso público **desligado**.
2. **R2 → Manage API tokens → Create API token**: permissão **Object Read & Write**, em **Specify bucket(s)** escolha só
   `atendimento-backup`. Anote o **Access Key ID**, o **Secret Access Key** (aparece **uma vez**) e o endereço
   `https://<ACCOUNT_ID>.r2.cloudflarestorage.com`. Guarde tudo no cofre. Com o token só deste bucket, uma chave vazada não
   alcança nada além dos backups.

**3.2 `rclone` na VPS**

```bash
apt install -y rclone python3
export RCLONE_CONFIG=/opt/atendimento/shared/rclone.conf
rclone config
```

No assistente (`n` = new remote), crie **dois** remotos, nesta ordem:

| Remoto | Perguntas e respostas |
|---|---|
| `r2` | storage `s3` → provider `Cloudflare` → `env_auth` false → cole o Access Key ID e o Secret Access Key → region `auto` → endpoint `https://<ACCOUNT_ID>.r2.cloudflarestorage.com` → o resto, Enter (padrão) |
| `r2cripto` | storage `crypt` → remote `r2:atendimento-backup` → `filename_encryption` `standard` → `directory_name_encryption` `true` → password: **`g`** (gerar), tamanho 1024 → password2 (salt): **`g`** de novo |

Quando o `rclone` mostrar as senhas geradas do `r2cripto`, **copie as duas para o cofre na hora**: ele só mostra em texto aberto agora.
Saia do assistente (`q`) e rode:

```bash
rclone config update r2 no_check_bucket true
chmod 600 /opt/atendimento/shared/rclone.conf
```

(`no_check_bucket` evita que o `rclone` tente criar o bucket, coisa que o token só deste bucket não pode fazer.)

> **A senha do crypt (as duas) é a única chave dos backups.** Guarde no cofre, junto das outras chaves do servidor (`CHAVE_MESTRA_SEGREDOS`,
> `.env`), **nunca** no R2 nem na VPS como única cópia. **Perdeu = todos os backups viram lixo ilegível.** As chaves do R2, ao
> contrário, podem ser refeitas no painel da Cloudflare.

**Conferir:**
```bash
export RCLONE_CONFIG=/opt/atendimento/shared/rclone.conf
echo "ola" | rclone rcat r2cripto:teste.txt && rclone cat r2cripto:teste.txt   # imprime: ola
rclone lsf r2:atendimento-backup                                                # nome embaralhado (criptografia ok)
rclone deletefile r2cripto:teste.txt
```
**Desfazer:** `rclone deletefile`/`purge` do que criou, e apague o token e o bucket no painel da Cloudflare.

**3.3 Arquivo `backup.env`**

```bash
cp /opt/atendimento/app/infra/prod/backup.env.example /opt/atendimento/shared/backup.env
chmod 600 /opt/atendimento/shared/backup.env
nano /opt/atendimento/shared/backup.env      # troque só o BACKUP_HEALTHCHECK_URL (3.4)
```
Deixe `RCLONE_CONFIG=/opt/atendimento/shared/rclone.conf` e `BACKUP_REMOTO=r2cripto` como estão no modelo.

**3.4 Healthchecks.io (o aviso por e-mail)**

1. Crie a conta em `healthchecks.io`, depois **Add Check**: nome `atendimento-backup`, **Period 1 day**, **Grace Time 2 hours**,
   e confirme que o seu e-mail está em **Integrations**.
2. Copie a **ping URL** (`https://hc-ping.com/<uuid>`) para `BACKUP_HEALTHCHECK_URL` no `backup.env`, **sem barra no fim**.

Como funciona: o script avisa o início (`/start`), o sucesso (a própria URL) e qualquer erro (`/fail`). Você recebe e-mail se o
backup falhar **ou** se não avisar nada em 1 dia + 2 h (VPS desligada, timer parado). Sem a URL o backup roda, mas ninguém é avisado.
Se o Healthchecks estiver fora do ar, o backup continua e não falha por isso.

**3.5 Primeiro backup (à mão)**

```bash
systemctl start --no-block atendimento-backup
journalctl -u atendimento-backup -f           # Ctrl+C sai do log, o backup segue
```
A primeira vez demora (sobe todas as mídias). Termina com `backup: ok`. Daí em diante o timer roda todo dia às 3h (Brasília).

**Conferir:**
```bash
export RCLONE_CONFIG=/opt/atendimento/shared/rclone.conf
rclone lsf r2cripto:banco                       # AAAA-MM-DD.dump (sem .parcial)
rclone size r2cripto:midias
systemctl list-timers atendimento-backup.timer --no-pager   # próxima rodada às 03:00
```
No Healthchecks o check fica **verde** (UP). Opcional: abra `https://hc-ping.com/<uuid>/fail` no navegador para ver o e-mail de
alarme chegar, e depois rode o backup de novo para voltar ao verde.
Se falhar: `journalctl -u atendimento-backup -n 50`. O dump vai primeiro para `AAAA-MM-DD.dump.parcial` e só vira `.dump` quando
termina bem; **depois de uma falha nada é apagado**.

**Desfazer:** `systemctl stop atendimento-backup.timer` (ou renomeie o `shared/backup.env`: sem ele o service é pulado) e **pause** o check no Healthchecks (senão ele avisa a falta do ping em
1 dia). O próximo deploy liga de novo todos os timers de `infra/prod/`: se quiser manter parado, repita o `stop` depois de cada deploy.

> O primeiro teste de restauração (parte 7) deve ser feito **agora**, antes de seguir. Um backup que nunca foi restaurado não é backup.

### Parte 4. Proxy da Cloudflare (nuvem laranja), em ordem

Faça os passos 4.1 a 4.5 **nesta ordem**. Nenhum derruba o atendimento, desde que cada conferência passe.

**4.1 SSL/TLS (ainda com a nuvem cinza, sem efeito para o visitante)**

No painel da Cloudflare, **SSL/TLS → Overview**: modo **Full (strict)**. Em **Edge Certificates**: **Always Use HTTPS** ligado e
**Minimum TLS Version** `1.2`. O certificado Let's Encrypt que o Caddy tem hoje já é aceito pelo modo strict.
*Conferir:* `curl -sI https://dominio.com/login | head -1` continua `200`.
*Desfazer:* modo **Full** (sem strict), desligar o Always Use HTTPS.

**4.2 Regras de segurança (menu Security do painel)**

1. **Security → Bots → Bot Fight Mode: desligado.** No plano grátis ele não aceita exceção e pode desafiar o webhook da Evolution.
2. **Security → WAF → Managed rules**: deixe ligadas as regras gerenciadas gratuitas (Cloudflare Free Managed Ruleset).
3. **Security → WAF → Custom rules → Create rule**, **no topo da lista**: nome `webhooks sem filtro`, expressão
   `(starts_with(http.request.uri.path, "/api/webhooks/"))`, ação **Skip**, marcando para pular as demais regras personalizadas,
   as regras gerenciadas e o Bot Fight/Super Bot (as opções disponíveis variam por plano; marque tudo o que o painel oferecer).
   É por esse caminho que a Evolution (WhatsApp) entrega as mensagens; um desafio da Cloudflare ali derruba o atendimento.

*Conferir:* a regra aparece ativa e em primeiro. O teste de verdade é a mensagem de WhatsApp do checklist (parte 6).
*Desfazer:* apagar a regra ou desativá-la (**Disable**), religar o que desligou.

**4.3 Nuvem laranja**

**Antes de clicar na nuvem**, na VPS, ensine o Caddy a confiar na Cloudflare:
```bash
cloudflare-ips --so-caddy
```
Ele baixa e valida as faixas oficiais, grava `/etc/caddy/cloudflare/ips.caddy` (`trusted_proxies` + `client_ip_headers CF-Connecting-IP`)
e recarrega o Caddy. **Não mexe no `ufw`.** Com a nuvem ainda cinza é inofensivo: ninguém chega por IP da Cloudflare, e quem chega direto
continua sendo visto pelo próprio IP. Sem isso, assim que a nuvem ficar laranja o Caddy veria só o IP da Cloudflare e o limite de
tentativas de login (por IP) trataria todo mundo como uma pessoa só. Se o script reclamar da lista, ele não mexeu em nada: não siga.

**DNS → Records**: clique na nuvem do registro `@` (e do `www`, se existir) para ficar **laranja** ("Proxied").

*Conferir:*
```bash
dig +short dominio.com                                           # agora são IPs da Cloudflare (104.x / 172.67.x), não o da VPS
curl -sI https://dominio.com/api/health | grep -i -E '^(HTTP|server|cf-ray)'   # server: cloudflare, 200
```
**Rode já o checklist da parte 6** (SSE, WhatsApp, login). Se algo falhar, volte a nuvem para cinza (**Desfazer**) e investigue.
*Desfazer:* clique de novo na nuvem para ficar **cinza**; em poucos minutos o visitante volta a falar direto com a VPS.
O `ips.caddy` pode ficar (com a nuvem cinza não atrapalha); para tirá-lo, veja "Como desfazer" na parte 6.

**4.4 Certificado Origin CA (nunca com a nuvem cinza)**

O Origin CA é um certificado de 15 anos que **só a Cloudflare reconhece**. Com a nuvem cinza o navegador o recusa e o site mostra
"conexão não segura". Por isso só vem **depois** da nuvem laranja (4.3) e substitui o Let's Encrypt, cuja renovação fica
instável atrás do proxy.

1. Cloudflare: **SSL/TLS → Origin Server → Create Certificate**: chave RSA, hostnames `dominio.com` e `*.dominio.com`, validade
   **15 anos**. A Cloudflare mostra o **certificado** e a **chave privada** (a chave só aparece agora).
2. Na VPS, instale (cole o certificado e depois a chave, `Ctrl+O`, `Enter`, `Ctrl+X`):
   ```bash
   install -d /etc/caddy/origem
   nano /etc/caddy/origem.pem        # cole o "Origin Certificate"
   nano /etc/caddy/origem.key        # cole a "Private Key"
   chown root:caddy /etc/caddy/origem.pem /etc/caddy/origem.key
   chmod 644 /etc/caddy/origem.pem && chmod 640 /etc/caddy/origem.key
   echo 'tls /etc/caddy/origem.pem /etc/caddy/origem.key' > /etc/caddy/origem/tls.caddy
   caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && systemctl reload caddy
   ```
3. Guarde também o certificado e a chave no cofre.

*Conferir:*
```bash
openssl s_client -connect 127.0.0.1:443 -servername dominio.com </dev/null 2>/dev/null | openssl x509 -noout -issuer -enddate
# issuer: ... CloudFlare Origin SSL Certificate Authority ...   (validade daqui a ~15 anos)
curl -sI https://dominio.com/login | head -1                   # 200, pelo domínio (via Cloudflare, modo Full strict)
```
Se `/login` der erro **526** ou **525**, o certificado não foi aceito: desfaça já.
*Desfazer:* `rm /etc/caddy/origem/tls.caddy && systemctl reload caddy`; o Caddy volta a cuidar do certificado Let's Encrypt
sozinho. Para a troca não derrubar o site, ponha antes o SSL em **Full** (sem strict) no painel, espere
`journalctl -u caddy -n 30` mostrar o certificado obtido e só então volte a **Full (strict)**.

**4.5 Conferir tudo de novo.** Rode o checklist inteiro da parte 6, **exceto** a última linha (acesso direto pelo IP, que só passa
depois da parte 5).

### Parte 5. Firewall só para a Cloudflare (por último)

Até aqui qualquer pessoa que descobrir o IP da VPS ainda consegue falar com o Caddy direto, passando por cima do proxy. Este passo
fecha as portas 80 e 443 para todo mundo que **não** seja a Cloudflare. O SSH (22) **não é tocado**.

Só faça se a parte 4 inteira passou no checklist (inclusive o `cloudflare-ips --so-caddy` da 4.3) e se a nuvem está **laranja**
(com a nuvem cinza este passo tira o site do ar).

```bash
cloudflare-ips
```

Sem argumento, é a versão **completa**: baixa as faixas oficiais (`cloudflare.com/ips-v4` e `ips-v6`), valida, regrava
`/etc/caddy/cloudflare/ips.caddy`, recarrega o Caddy se mudou e troca no `ufw` o "qualquer um em 80/443" pelas faixas da Cloudflare.
No fim grava a marca `/etc/caddy/cloudflare/ufw-fechado`, que avisa ao timer semanal que o firewall já está fechado e que ele deve
manter também o `ufw` atualizado (sem a marca, o timer só atualiza o Caddy). Se a lista vier vazia ou estranha, ele **não mexe em
nada** e sai com erro.
Dali em diante o timer `atendimento-cloudflare-ips` atualiza as faixas toda semana, sozinho.

*Conferir:*
```bash
ufw status | grep -E '80|443' | head -5     # ALLOW só de faixas da Cloudflare; sem "80/tcp ALLOW Anywhere"
ls /etc/caddy/cloudflare/ips.caddy /etc/caddy/cloudflare/ufw-fechado
systemctl list-timers atendimento-cloudflare-ips.timer --no-pager
```
E, **do seu computador** (fora da VPS), o teste da parte 6: o acesso direto pelo IP não responde. Rode o checklist inteiro de novo.

*Desfazer (emergência, site fora do ar):* na VPS (SSH ou console da hospedagem)
```bash
cloudflare-ips --abrir        # reabre 80/443 para todos
```
O `--abrir` também remove a marca `ufw-fechado`: o timer semanal **não fecha de novo** (continua só atualizando o Caddy). Para
fechar outra vez, rode `cloudflare-ips`. Isso vale também para os próximos deploys. (Não use `systemctl disable` no timer:
**todo deploy liga de novo todos os timers de `infra/prod/`**.) Para tirar também o `trusted_proxies` do Caddy (só se for voltar à
nuvem cinza de vez), apague o trecho e recarregue:
```bash
rm /etc/caddy/cloudflare/ips.caddy && systemctl reload caddy
```

### Parte 6. Checklist depois de ligar (rode após as partes 4 e 5)

1. **Tempo real (SSE) passa pelo proxy.** Entre no painel, copie o cookie `sessao` (DevTools → Application → Cookies) e o id da loja
   da URL, e rode **por mais de 2 minutos** (a Cloudflare derruba conexões mudas após 100 s; o heartbeat a cada 15 s as mantém):
   ```bash
   timeout 150 curl -sN --compressed -b "sessao=<cookie>" https://dominio.com/api/lojas/<loja>/eventos
   ```
   Devem aparecer linhas `: heartbeat` até o `timeout` encerrar, sem a conexão cair antes.
2. **WhatsApp:** mande uma mensagem de teste para o número da loja e confira que a IA responde (o webhook da Evolution sai da
   VPS, passa pela Cloudflare e volta: é o que a regra "Skip" e o Bot Fight desligado protegem).
3. **Login com o Turnstile:** abra `https://dominio.com/login` numa janela anônima, o quadradinho aparece e o login entra.
4. **O bloqueio de tentativas vê o IP do visitante, não o da Cloudflare** (bloqueio por e-mail em 5 falhas; por IP em 20, por 15 min).
   **Só rode este item depois do `cloudflare-ips --so-caddy` (4.3)**: sem o `ips.caddy` o Caddy só vê o IP da Cloudflare e as 20
   tentativas bloqueariam por 15 minutos os lojistas reais. Do seu computador, mande 20 tentativas sem token (com o Turnstile ligado, cada uma conta como falha do seu IP):
   ```bash
   for i in $(seq 1 20); do curl -s -o /dev/null -X POST https://dominio.com/api/auth/login \
     -H 'content-type: application/json' -d "{\"email\":\"t$i@teste.com\",\"senha\":\"x\"}"; done
   curl -s -o /dev/null -w '%{http_code}\n' -X POST https://dominio.com/api/auth/login \
     -H 'content-type: application/json' -d '{"email":"t@teste.com","senha":"x"}'     # 429
   ```
   Depois, **pelo celular no 4G (outro IP)**, entre normalmente: se o IP fosse o da Cloudflare, todo mundo estaria bloqueado
   junto com você. O seu computador volta ao normal em 15 minutos. (Se o celular também for bloqueado, confira
   `CONFIAR_PROXY=true` no `.env` e se o Caddy tem o arquivo `/etc/caddy/cloudflare/ips.caddy`, parte 4.3.)
5. **O CD passa:** Actions → CD → Run workflow (`ref = main`, `roteiro = pular`) termina verde (ele confere `/api/health` e `/login`
   pelo domínio, agora através da Cloudflare).
6. **Acesso direto ao IP não responde** (só depois da parte 5), do seu computador:
   ```bash
   curl -k -m 10 https://<ip-da-vps>/ ; echo "codigo $?"      # tem de dar timeout: "codigo 28", sem resposta do Caddy
   curl -m 10 http://<ip-da-vps>/ ; echo "codigo $?"          # idem
   ```

Se algum item falhar, desfaça só o último passo que mexeu naquilo (resumo abaixo) e volte a conferir.

### Como desfazer cada passo (resumo, na ordem inversa)

| Passo | Desfazer |
|---|---|
| 5. Firewall (`cloudflare-ips`) | `cloudflare-ips --abrir` (reabre 80/443 e tira a marca: o timer não fecha de novo; para fechar, rode `cloudflare-ips`) |
| 4.3 (`cloudflare-ips --so-caddy`) | só se for ficar na nuvem cinza de vez: `rm /etc/caddy/cloudflare/ips.caddy && systemctl reload caddy` (com a nuvem cinza o arquivo é inofensivo) |
| 4.4 Origin CA | `rm /etc/caddy/origem/tls.caddy && systemctl reload caddy` (SSL em Full, sem strict, durante a troca) |
| 4.3 Nuvem laranja | nuvem **cinza** nos registros `@` e `www`. **Antes**, se o passo 5 foi feito, rode o `--abrir`; e se o 4.4 foi feito, volte ao Let's Encrypt (linha acima): a nuvem cinza com Origin CA dá "conexão não segura" |
| 4.2 Regras | apagar/desativar a regra "Skip" e religar o que desligou |
| 4.1 SSL/TLS | modo Full e Always Use HTTPS desligado |
| 3. Backup | `systemctl stop atendimento-backup.timer` (o deploy religa os timers; ver parte 3) |
| 2. Turnstile | `TURNSTILE_SECRET=` vazio no `.env` e `systemctl restart atendimento-api` |
| 1. Zona | nameservers antigos de volta no Registro.br |

**Voltar à nuvem cinza, em resumo (na ordem):** `cloudflare-ips --abrir` (basta para manter o firewall aberto)
→ `rm /etc/caddy/origem/tls.caddy && systemctl reload caddy` (espere o certificado Let's Encrypt aparecer em `journalctl -u caddy`)
→ nuvem cinza no painel. Nunca ao contrário. (O `ips.caddy` pode ficar; para tirar também o `trusted_proxies`:
`rm /etc/caddy/cloudflare/ips.caddy && systemctl reload caddy`.)

### Parte 7. Teste de restauração (todo mês) e desastre

Um backup só vale se der para restaurar. Uma vez por mês (e logo depois do primeiro backup), na VPS, como `root`:

```bash
/opt/atendimento/app/infra/prod/restaurar.sh AAAA-MM-DD      # uma data que apareça em: rclone lsf r2cripto:banco
```
O script cria um banco **novo** `restauracao_AAAA_MM_DD` no mesmo Postgres, restaura a cópia nele e imprime as contagens de
`lojas`, `leads` e `mensagens`. **A produção não é tocada.** Compare com as contagens reais (devem ser parecidas, um pouco
menores se a cópia for de ontem):

```bash
cd /opt/atendimento/app && docker compose -f infra/docker-compose.yml -f infra/prod/docker-compose.prod.yml \
  --env-file /opt/atendimento/shared/.env exec -T postgres psql -U atendimento -d atendimento -At \
  -c "select (select count(*) from lojas), (select count(*) from leads), (select count(*) from mensagens)"
```
(Usuário e banco `atendimento` são o padrão; se o `.env` mudou `POSTGRES_USER`/`POSTGRES_DB`, use os valores de lá.)
Opcionalmente, confira também as mídias com `--midias /root/teste-midias` (copia `r2cripto:midias` para essa pasta; apague depois com
`rm -r /root/teste-midias`).

**Limpar o banco de conferência** (apague **só** o `restauracao_...`, nunca o `atendimento`):
```bash
cd /opt/atendimento/app && docker compose -f infra/docker-compose.yml -f infra/prod/docker-compose.prod.yml \
  --env-file /opt/atendimento/shared/.env exec -T postgres psql -U atendimento -d postgres \
  -c 'DROP DATABASE "restauracao_AAAA_MM_DD"'
```

**Em desastre de verdade** (banco perdido ou corrompido): `restaurar.sh AAAA-MM-DD --sobre-producao CONFIRMO` para a API e o
worker, restaura **por cima** do banco de produção (`pg_restore --clean`) e sobe os dois de novo. Se a restauração falhar, eles
**ficam parados** (para não subirem sobre um banco pela metade) e o script imprime o `systemctl start` a rodar depois de você
conferir. Numa VPS nova: instale o `rclone`, recrie os remotos `r2` e `r2cripto` **com as mesmas senhas do cofre** (parte 3.2),
restaure o banco e as mídias (`--midias /opt/atendimento/shared/midias`) e ponha de volta o `.env`, que **não** está no backup.
