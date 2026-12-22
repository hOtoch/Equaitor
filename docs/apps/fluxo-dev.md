# Fluxo de desenvolvimento (prova, travas e retro)

> Código: `.claude/hooks/travas.py`, `.claude/settings.json`, `.github/workflows/prova.yml`, `backend/scripts/{prova_pr,evidencias,retro}.py`, o marcador `conversa` (`backend/pyproject.toml` e `backend/tests/conftest.py`) e [`docs/retro.md`](../retro.md). As regras do fluxo estão no [CLAUDE.md](../../CLAUDE.md) §2; os passos de cada etapa, em `.claude/skills/` e `.claude/agents/`.

## Visão geral (para quem não é técnico)

Este documento não fala do produto, e sim de **como uma mudança chega à `main`** (spec 074). Quase todo o código é escrito
por agentes de IA, e três problemas se repetiam: o teste passava na peça isolada e o erro só aparecia na conversa inteira;
regras como "só o dono publica" eram apenas texto; e o mesmo tipo de erro era redescoberto a cada revisão. As respostas:

- **Prova**: todo PR que muda código diz, numa tabela, qual teste prova cada critério. Um robô (o check `Prova`) confere
  a tabela antes de qualquer revisor gastar tempo. É como anexar o comprovante à prestação de contas.
- **Travas**: antes de cada comando, o Claude Code passa por um porteiro. Publicar em produção ele nunca deixa; gastar
  com IA de verdade ou juntar o PR na `main`, só com o clique do dono.
- **Retro**: cada erro que reprovou um PR é anotado por tipo. Na segunda vez do mesmo tipo, nasce uma tarefa para criar
  uma checagem automática.

Nada disso muda o sistema que o cliente usa: não há rota, tabela, variável de ambiente nem tela nova.

```mermaid
graph LR
    OP["operario: TDD (conversa: teste com 2+ turnos)"] --> INT["orquestrador: integra"]
    INT --> PR["PR com a secao Prova (prints se mudou tela)"]
    PR --> CHK["check Prova + CI"]
    CHK --> REV["revisor: veredito"]
    REV --> RET["retro em docs/retro.md"]
    RET --> LOC["dono avalia no local"]
    LOC --> MRG["gh pr merge (trava confere e pede o clique)"]
```

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Conferir se a seção `## Prova` do PR cobre o que os arquivos alterados pedem | `backend/scripts/prova_pr.py`, `.github/workflows/prova.yml` |
| Garantir que um teste marcado como de conversa tem 2 ou mais turnos | `backend/tests/conftest.py`, `backend/pyproject.toml` |
| Bloquear o CD, pedir o clique no eval pago e no merge, bloquear merge sem aprovação ou CI verde | `.claude/hooks/travas.py`, `.claude/settings.json` |
| Publicar os prints de tela de um PR | `backend/scripts/evidencias.py` (branch `evidencias`) |
| Contar os tipos de erro que reprovam PRs | `backend/scripts/retro.py`, `docs/retro.md` |

## Arquivos

| Arquivo | Papel |
|---|---|
| `.claude/hooks/travas.py` | Hook `PreToolUse`: lê o comando, classifica sem rede e, só no merge e no `gh run rerun`, consulta o GitHub e o git. Só biblioteca padrão. |
| `.claude/settings.json` | Registra o hook (matcher `Bash\|Monitor\|mcp__terminal__run_in_terminal\|mcp__ccd_pr__set_auto_merge`, timeout de 60 s). Só chama o script se ele existir. |
| `.github/workflows/prova.yml` | Workflow `Prova` (job único, `contents: read`, 5 min) em `pull_request` `opened`, `edited`, `synchronize` e `reopened`. |
| `backend/scripts/prova_pr.py` | Funções puras `exigencias` e `problemas` e a CLI. Importa as listas de caminhos do `mudancas.py`. |
| `backend/scripts/evidencias.py` | Grava imagens na branch órfã `evidencias` sem trocar de branch e imprime o markdown. |
| `backend/scripts/retro.py` | Lê e reescreve a tabela de `docs/retro.md`. |
| `docs/retro.md` | Uma linha por tipo de bloqueante e a lista de PRs sem bloqueantes. |

## Entidades e dados

Não há tabela no banco. Os dois "dados" do fluxo moram no git:

- **`docs/retro.md`**: tabela `Tipo | Descrição | PRs | Situação`. A situação é `observando`, `tarefa EQ-<k>` ou
  `checagem <onde>`. O script exige uma linha por tipo, slug em `minúsculas-com-hífen` e texto sem `|`.
- **Branch `evidencias`**: órfã (não compartilha histórico com a `main`), só imagens, uma pasta por spec
  (`<NNN>/<arquivo>`). Nunca é mesclada.

## Interfaces

### Seção `## Prova` do corpo do PR

O modelo que os agentes copiam fica em `.claude/skills/executar/SKILL.md` (etapa 3):

```markdown
## Prova
| Tarefa | Critério | Teste | Prova |
|---|---|---|---|
| EQ-1 | A marca pedida vale no turno seguinte | `backend/tests/unit/.../test_x.py::test_y` | red: 1 failed; green: 1 passed |

- **Conversa:** `backend/tests/unit/.../test_x.py::test_y`
- **Tela:** ![lista](https://github.com/<dono>/<repo>/blob/evidencias/074/lista.png?raw=true)
```

| Parte | Quando é exigida | O que o check confere |
|---|---|---|
| Tabela | algum arquivo alterado não é documentação (documentação = qualquer coisa em `docs/` ou `.md` fora de `backend/app/`) | ao menos uma linha; `Critério`, `Teste` e `Prova` preenchidos; o arquivo do teste existe; em Python, a função (`arquivo.py::test_x` ou `::Classe::test_x`) também |
| `Conversa` | mudou algo da conversa da IA: `CAMINHOS_CONVERSA` do `mudancas.py` **menos** `backend/evals/`, `pyproject.toml` e `uv.lock` | um teste Python com o marcador `conversa` (no decorator, na classe ou em `pytestmark`), ou `não se aplica: <motivo>` |
| `Tela` | mudou `.tsx` ou `.css` em `frontend/src/` (arquivos de teste não contam) | ao menos uma imagem (`![...](...)`) da branch `evidencias`, ou `não se aplica: <motivo>` |

- O `<motivo>` deixado como no modelo não vale. Quem julga se o motivo é verdade é o revisor.
- Blocos de código e comentários HTML dentro da seção são ignorados (são exemplos).

### CLIs

| Comando (da raiz do repositório) | Saída |
|---|---|
| `python3 backend/scripts/prova_pr.py --base <sha> --head <sha> --corpo <arquivo>` | 0 ok; 1 falta prova (a lista sai no stderr); 2 uso ou commit/arquivo ilegível |
| `python3 backend/scripts/evidencias.py --spec NNN <imagens...>` | 0 ok; 1 o git falhou (rede, push recusado); 2 arquivo recusado (só `.png`, `.jpg`, `.webp` de verdade, até 2 MB, sem nomes repetidos) ou `origin` que não é do GitHub |
| `python3 backend/scripts/retro.py registrar --pr N [--tipo slug[=descrição]]...` | 0 ok (imprime os tipos que pedem tarefa); 2 erro, nada escrito. Sem `--tipo`, o PR entra em "PRs sem bloqueantes" |
| `python3 backend/scripts/retro.py tarefa --tipo slug --chave EQ-<k>` | 0 ok; 2 tipo desconhecido ou chave inválida |

### Marcador `conversa`

`@pytest.mark.conversa` marca o teste de vários turnos, com as ferramentas e os ganchos de verdade e a LLM simulada
(`FakeLLM`). A fixture autouse `_conversa_com_dois_turnos` (`backend/tests/conftest.py`) conta as chamadas de
`ProcessarConversa.__call__` nos testes marcados e falha com menos de 2. Assim a marca não pode ser posta num teste de
função isolada. Exemplo: `backend/tests/unit/application/agente/test_conversa_2026_12_14.py`.

### Travas: o que é liberado, o que pede clique e o que é bloqueado

| Comando | Decisão |
|---|---|
| `gh workflow run` de workflow cujo nome começa com `cd` (ou sem nome, com número ou com variável) | bloqueia |
| `gh run rerun` de uma execução do CD (consulta `gh run view`), ou sem o número | bloqueia |
| `gh api` em rota com `dispatches` | bloqueia |
| `evals.passo` com `--confirmo-custo` e `--modo` diferente de `fake` | pede o clique |
| `scripts/conversar.py` sem `--fake` | pede o clique |
| `gh pr merge` sem veredito válido ou sem CI verde | bloqueia, dizendo o que falta |
| `gh pr merge` com tudo certo | pede o clique |
| `gh pr merge --auto` ou `--admin`, merge por `gh api` (REST ou mutação GraphQL), ferramenta de auto-merge do app | bloqueia |
| `git push` antes de `gh pr merge` no mesmo comando; `gh pr merge --repo` sem o número do PR | bloqueia |
| qualquer outro (inclusive `gh pr merge --help` e `--disable-auto`) | libera (sem saída; vale a permissão normal) |

- **Aprovação válida**: a última review do PR que começa com `VEREDITO:` diz exatamente `APROVADO`, e o `git diff` do PR
  no commit revisado é igual ao do HEAD, ignorando `docs/`, `CLAUDE.md`, `context.md` e `.claude/agent-memory/`. Por isso
  o commit de documentação ou da retro e um rebase sem mudar o código não derrubam a aprovação.
- **CI verde**: ao menos um check, nenhum pendente nem vermelho; `skipping` conta como verde. O check `Prova` é um deles.

### O que fazer quando uma trava bloqueia

A regra é uma só: **não contorne** (script próprio, alias ou `gh api` escapam da leitura, mas são justamente o erro que a
trava quer evitar). Resolva o que o motivo diz. O dono, no terminal dele ou no site do GitHub, não é afetado.

| Mensagem | O que fazer |
|---|---|
| "O CD só sai pelo botão do dono" | Nada a rodar: avise o dono para publicar em Actions > CD > Run workflow. Se o alvo era outro workflow, use o nome dele (sem número nem variável). |
| "gh run rerun sem o número da execução..." | Informe o número (`gh run list`). |
| Clique no eval ou no `conversar.py` | Informe o custo estimado antes (CLAUDE.md §1.6). Sem precisar da LLM real, use `--modo fake` ou `--fake`. |
| "não há review com VEREDITO: no PR" | Rode `/revisar`. |
| "o último veredito é REPROVADO" | Corrija os bloqueantes e faça nova rodada. |
| "o código mudou depois da aprovação" | Nova rodada de revisão. |
| "não consegui buscar o commit revisado" | O commit sumiu do remoto ou o `git fetch` falhou: confira a rede; se a história foi reescrita, nova rodada. |
| "o HEAD do PR não tem nenhum check" / "check pendente" | `gh pr checks <n> --watch`. |
| "check vermelho" | Corrija. Se for o `Prova`, ajuste o corpo (`gh api -X PATCH repos/{owner}/{repo}/pulls/<n> -F body=@<arquivo>`; roda de novo sem push). |
| "Merge só por gh pr merge..." | `gh pr merge <n> --rebase --delete-branch`, sozinho no comando. |
| "git push e gh pr merge no mesmo comando" | Faça o push, espere o CI e rode o merge depois. |
| "gh pr merge em outro repositório precisa do número" | Passe o número do PR. |
| "travas: não consegui conferir este comando" (saída 2) | GitHub fora do ar, `gh` sem login ou consulta lenta (20 s por chamada, 45 s no total). Confira `gh auth status` e tente de novo. |

## Fluxos principais

### Como a trava decide

```mermaid
graph TD
    CMD["ferramenta chamada"] --> CLA["classificar: le o comando sem rede"]
    CLA -->|"comando comum"| OK["libera"]
    CLA -->|"CD, atalho de merge, push + merge"| NAO["bloqueia"]
    CLA -->|"eval ou conversa com LLM real"| ASK["pede o clique"]
    CLA -->|"gh pr merge"| SIT["gh pr view + git diff + gh pr checks"]
    CLA -->|"gh run rerun"| RUN["gh run view: e o CD?"]
    RUN -->|"sim"| NAO
    RUN -->|"nao"| OK
    SIT -->|"falta algo"| NAO
    SIT -->|"tudo certo"| ASK
    SIT -->|"erro ou tempo esgotado"| ERR["saida 2: bloqueia"]
```

O leitor de comandos (`_Leitor`, em `travas.py`) separa em `;`, `&&`, `||`, `|` e quebras de linha, entra em `bash -c`,
`eval`, `$(...)` e crases, pula `timeout`, `env`, `uv run` e afins, e **ignora** texto entre aspas, comentário e heredoc.
Por isso `git commit -m "gh pr merge"` passa. A falha é fechada: se a própria classificação quebrar e o texto cru parecer
perigoso (`_PERIGOSO`), o script sai com 2, que bloqueia; comando comum nunca é atrapalhado.

### Prova no PR

```mermaid
sequenceDiagram
    participant O as Orquestrador
    participant G as GitHub
    participant W as prova.yml
    participant S as prova_pr.py
    O->>O: prints com evidencias.py (se mudou tela)
    O->>G: gh pr create com a secao Prova
    G->>W: pull_request (opened / synchronize / edited)
    W->>S: --base --head --corpo (corpo vai por variavel de ambiente)
    S->>S: git diff base...head, exigencias, problemas
    alt prova completa
        S-->>G: check Prova verde
    else falta algo
        S-->>G: check vermelho com a lista do que falta
        O->>G: corpo corrigido pela API (roda de novo, sem push)
    end
```

### Retro

Depois do veredito final (e antes do merge), o orquestrador registra os tipos de todos os bloqueantes do PR, num commit
`docs(retro)`. O script só **pede** a tarefa quando um tipo `observando` chega a dois PRs diferentes; quem cria no Jira
(label `pos-revisao`) é o orquestrador, que depois anota a chave com `retro.py tarefa`. O merge não espera. O passo a
passo está em `.claude/skills/executar/SKILL.md` (etapa 4b).

## Integração com outros módulos

```mermaid
graph LR
    MUD["scripts/mudancas.py"] -->|"CAMINHOS_CONVERSA, CODIGO_COM_MD"| PROVA["prova_pr.py"]
    MUD -->|"liga o job Backend para os testes do fluxo"| CI["ci.yml"]
    PROVA -->|"le os testes citados"| TST["backend/tests"]
    TST -->|"marcador conversa"| AGE["agente: ProcessarConversa"]
    TRV["travas.py"] -->|"le veredito e checks"| GH["GitHub (gh)"]
    TRV -->|"protege"| CD["cd.yml"]
    TRV -->|"protege"| EVAL["evals.passo / conversar.py"]
```

Ver [infra.md](infra.md) (CI, CD e o decisor `mudancas.py`) e [agente.md](agente.md) (eval de passo e testes da conversa).

## Configuração

Não há variável de ambiente nova. O hook roda com o `python3` do sistema (não com o `uv`), a partir de
`$CLAUDE_PROJECT_DIR`; o `gh` precisa estar autenticado para o merge e o `gh run rerun`.

## Testes

Todos em `backend/tests/unit/`, sem rede. Rodam no job Backend do CI, que passou a ser ligado também por `.claude/hooks/`,
`.claude/settings.json`, `.claude/skills/`, `.claude/agents/`, `CLAUDE.md`, `docs/retro.md` e `.github/workflows/prova.yml`
(`CAMINHOS_JOB` e `MD_TESTADO` em `mudancas.py`).

| Arquivo | Cobre |
|---|---|
| `test_prova_pr.py` | O que cada tipo de arquivo exige, leitura do corpo, testes citados e a CLI |
| `test_workflow_prova.py` | Lê o YAML: gatilhos, só leitura, corpo por variável de ambiente, `ci.yml` só em `push` |
| `test_marcador_conversa.py` | Marca com 1 turno ou em função isolada falha; com 2 passa; registro no `pyproject.toml` |
| `test_travas.py`, `test_travas_patch.py` | Cada decisão (com consulta falsa) e a comparação de código após docs ou rebase (git em pasta temporária) |
| `test_evidencias.py`, `test_retro.py` | Publicação sem mexer na árvore; contagem sem duplicar e o formato do `docs/retro.md` real |
| `test_instrucoes_agentes.py` | Skills, agentes e `CLAUDE.md`: sem texto antigo, scripts citados existem e o modelo de PR passa no `prova_pr.py` |

## Pegadinhas e dívidas técnicas

- **A trava pega engano, não má-fé.** Script próprio, alias ou `python3 -c` com `os.system` passam sem ser lidos.
- **Só cobre o que passa pelo terminal (e o auto-merge do app).** API e worker rodando no local com chave real chamam a
  LLM paga sem clique, inclusive a rodada pedida na tela "Eval da IA".
- **O hook precisa de `python3` 3.11 ou mais novo** (`StrEnum`). Numa versão anterior o import falha com saída 1, que
  **não** bloqueia: as travas ficam desligadas sem aviso. Nenhum teste cobre isso (o CI usa o Python do `uv`).
- **Vale o checkout principal.** Segundo a tech-spec 074, o app lê os hooks do checkout principal, não da worktree. Numa
  branch sem o `travas.py`, o `settings.json` não chama nada.
- **Não rode em `bypassPermissions`**: o pedido de clique não é garantido nesse modo (CLAUDE.md §2).
- **A detecção do CD é pelo nome.** Qualquer workflow que comece com `cd` é bloqueado; renomear o `CD` para algo que não
  comece assim desarma o bloqueio do `gh run rerun`.
- **O check `Prova` não roda testes.** Ele confere que arquivo, função e marcador existem; o texto de red/green é livre.
  Quem roda é o `ci.yml`, e quem julga se o teste prova o critério é o revisor.
- **O `prova_pr.py` lê os testes da árvore de trabalho**, não do `--head`. Para conferir no local, esteja na branch do PR.
- **Nem tudo que fala com o cliente pede teste de conversa.** A lista é a `CAMINHOS_CONVERSA`: textos de follow-up, handoff
  ou lembrete em `application/` (fora de `agente/`) não exigem; já qualquer mudança em `domain/` exige, mesmo sem relação
  com a conversa (use `não se aplica: <motivo>`).
- **Só `.tsx` e `.css` pedem print.** Mudança visual feita só em `.ts` ou em `frontend/public/` passa sem prova de tela.
- **O marcador conta chamadas, não conversa.** Duas chamadas de conversas diferentes satisfazem a fixture, e ela não olha
  se as ferramentas reais foram usadas.
- **Sem proteção de branch no GitHub** (fora do escopo da 074): no site, um check `Prova` vermelho não impede o merge.
- **Prints são permanentes e sobrescrevem.** Só use dados de demonstração. Publicar outra imagem com o mesmo nome na mesma
  spec troca o que os PRs antigos mostram (o link aponta para a branch, não para o commit). Duas publicações ao mesmo
  tempo: a segunda é recusada no push; rode de novo. Em repositório privado, ver a imagem exige login no GitHub.
- **A retro só pede tarefa para o tipo passado no comando.** Tipos que já têm dois PRs ou mais e seguem `observando` em
  `docs/retro.md` só voltam a ser pedidos quando reaparecerem. A situação `checagem <onde>` é escrita à mão.

## Specs relacionadas

- [074-fluxo-com-prova](../specs/074-fluxo-com-prova/prd.md) ([tech-spec](../specs/074-fluxo-com-prova/tech-spec.md)): o
  fluxo inteiro deste documento (tarefa EQ-565, subtarefas EQ-566 a EQ-569).
