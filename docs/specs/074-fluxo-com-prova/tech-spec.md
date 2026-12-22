# Tech-spec 074 — Fluxo de desenvolvimento com prova, travas e retro

- **Status:** aprovado em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-565)
- **Branch:** `task/074-fluxo-com-prova` (execução só depois do merge da 073; antes da 1ª onda, `git rebase origin/main`)

## Resumo da solução
Três scripts de biblioteca padrão e um hook, com a decisão em funções puras e testadas. `prova_pr.py` confere o corpo do PR num workflow próprio; `travas.py` roda antes de cada comando no Claude Code e libera, pede o clique ou bloqueia; `evidencias.py` publica os prints numa branch só de imagens; `retro.py` conta os tipos de erro em `docs/retro.md`. O marcador `conversa` do pytest identifica (e garante) o teste de vários turnos. As skills e os agentes passam a usar tudo isso. Nada muda no produto: sem rota, migration ou tela.

## Arquitetura
| Parte | O que entra | Arquivos |
|---|---|---|
| Conferência do PR | análise do corpo e dos arquivos alterados | `backend/scripts/prova_pr.py`, `.github/workflows/prova.yml` |
| Teste de conversa | marcador e contagem de turnos | `backend/pyproject.toml`, `backend/tests/conftest.py` |
| Travas | hook `PreToolUse` | `.claude/hooks/travas.py`, `.claude/settings.json` |
| Prints | publicação na branch `evidencias` | `backend/scripts/evidencias.py` |
| Retro | contagem por tipo | `backend/scripts/retro.py`, `docs/retro.md` |
| Instruções | skills, agentes, regras | `.claude/skills/**`, `.claude/agents/{operario,revisor}.md`, `CLAUDE.md` |

`app/` não é tocado; o `import-linter` não muda.

## Contratos

### Seção `## Prova` do corpo do PR
```markdown
## Prova
| Tarefa | Critério | Teste | Prova |
|---|---|---|---|
| EQ-1 | A marca pedida vale no turno seguinte | `backend/tests/unit/.../test_x.py::test_y` | red: 1 failed; green: 1 passed |

- **Conversa:** `backend/tests/unit/.../test_x.py::test_y`
- **Tela:** ![Lista](https://github.com/<dono>/<repo>/blob/evidencias/074/lista.png?raw=true)
```
`Conversa` e `Tela` aceitam `não se aplica: <motivo>` (motivo obrigatório). Só são exigidas quando os arquivos pedem.

### `prova_pr.py`
```python
@dataclass(frozen=True)
class Exigencias:
    tabela: bool
    conversa: bool
    tela: bool

def exigencias(arquivos: Sequence[str]) -> Exigencias: ...
def problemas(corpo: str, exigidas: Exigencias, raiz: Path) -> list[str]: ...
# CLI: python3 backend/scripts/prova_pr.py --base <sha> --head <sha> --corpo <arquivo>   (0 ok, 1 falta prova, 2 uso)
```
- **Tabela:** exigida se algum arquivo não for documentação (`docs/` ou `*.md` fora de `backend/app/`).
- **Conversa:** arquivos em `CAMINHOS_CONVERSA` do `mudancas.py`, menos `backend/evals/`, `pyproject.toml` e `uv.lock`. O teste citado tem de ter o marcador `conversa` (lido com `ast`: função, classe ou `pytestmark`).
- **Tela:** `.tsx`/`.css` em `frontend/src/`, menos arquivos de teste. Exige ao menos uma imagem da branch `evidencias`.
- Cada linha precisa de critério, teste e prova. O arquivo do teste tem de existir; em Python, a função também.

### `prova.yml`
`pull_request` com `opened, edited, synchronize, reopened`; um job `Prova` de poucos segundos, só leitura. O corpo entra por variável de ambiente, nunca interpolado no shell. O `ci.yml` continua só em `push`: editar o texto do PR não roda a bateria de novo.

### Marcador `conversa`
Uma fixture autouse conta as execuções de `ProcessarConversa.__call__` nos testes marcados e falha com menos de 2. Assim, a marca não pode ser posta num teste de função isolada.

### `travas.py`
```python
class Acao(StrEnum):
    LIBERAR = "allow"   # sem saída: segue a permissão normal
    PEDIR = "ask"
    BLOQUEAR = "deny"

@dataclass(frozen=True)
class Decisao:
    acao: Acao
    motivo: str = ""

class ConsultaPR(Protocol):
    def situacao(self, pr: str | None, cwd: Path) -> SituacaoPR: ...   # veredito, commit revisado, HEAD, checks, mesmo_codigo
    def workflow_da_execucao(self, execucao: str, cwd: Path, job: bool = False) -> str: ...   # o `gh run rerun` é do CD?

def decidir(comando: str, cwd: Path, consulta: ConsultaPR) -> Decisao: ...
```
| Comando | Decisão |
|---|---|
| `gh workflow run` de qualquer workflow que comece com `cd`, `gh run rerun` de uma execução do CD, `gh api` com `dispatches` | bloquear |
| `evals.passo --modo real` com `--confirmo-custo`; `scripts/conversar.py` sem `--fake` | pedir o clique |
| `gh pr merge` sem aprovação válida ou com check pendente ou vermelho | bloquear, com o motivo |
| `gh pr merge` com tudo certo | pedir o clique |
| `gh pr merge --auto` ou `--admin`; merge por `gh api`; ferramenta de auto-merge do app | bloquear |
| qualquer outro | liberar |

- O comando é separado em `;`, `&&`, `||`, `|` e quebra de linha por um leitor próprio (o `shlex` perde a quebra de linha depois de comentário e não conhece heredoc), e o interior de `bash -c`, `$(...)` e crases também é lido. Texto entre aspas (mensagem de commit, `grep`) e heredoc não contam.
- **Aprovação válida:** a última review que começa com `VEREDITO:` é `APROVADO`, e o `git diff` do PR no commit revisado é igual ao do HEAD, sem contar a posição dos trechos (o `git patch-id` ignora espaços, e indentação de Python é código), ignorando `docs/`, `CLAUDE.md`, `context.md` e `.claude/agent-memory/`. Cobre rebase e commit de documentação. Commit revisado que não dá para buscar → bloquear.
- **CI verde:** nenhum check pendente ou vermelho e ao menos um verde; `skipping` conta como verde.
- **Mais rígido que a tabela:** `gh workflow run` sem nome, com número ou com variável, `gh run rerun` sem número e `git push` junto de `gh pr merge` no mesmo comando também são bloqueados. `gh pr merge --help` e `--disable-auto` são liberados.
- O `settings.json` só chama o script se ele existir: numa branch sem o arquivo, o `python3` sairia com código 2 e travaria todos os comandos.
- Matcher: Bash, Monitor, o terminal do app e o auto-merge do app.

### `retro.py`
```python
def registrar(tabela: str, pr: int, tipos: Sequence[str]) -> tuple[str, list[str]]: ...  # nova tabela, tipos que pedem tarefa
# CLI: retro.py registrar --pr N [--tipo slug[=descrição]]... | retro.py tarefa --tipo slug --chave EQ-<k>
```
`docs/retro.md` tem uma linha por tipo: slug, descrição, PRs, situação (`observando`, `tarefa EQ-<k>` ou `checagem <onde>`). Duas ocorrências são dois PRs diferentes. O script só diz que falta a tarefa; quem cria no Jira é o orquestrador.

### `evidencias.py`
`python3 backend/scripts/evidencias.py --spec 074 <imagens...>` grava as imagens na branch órfã `evidencias` com comandos internos do git (sem trocar de branch nem mexer na árvore), dá push e imprime o markdown. Aceita só `.png`, `.jpg` e `.webp` de até 2 MB.

## Dados e migrations
Nenhuma.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| PR com código sem tabela | `tests/unit/test_prova_pr.py::test_codigo_sem_tabela_falha` | unit |
| Conversa sem teste de conversa | `tests/unit/test_prova_pr.py::test_conversa_exige_teste_marcado` | unit |
| Teste marcado com um turno só falha | `tests/unit/test_marcador_conversa.py` | unit |
| Tela sem print | `tests/unit/test_prova_pr.py::test_tela_exige_print` | unit |
| PR só de documentação | `tests/unit/test_prova_pr.py::test_so_documentacao_passa` | unit |
| Gatilhos e segurança do workflow | `tests/unit/test_workflow_prova.py` | unit (lê o YAML) |
| CD bloqueado | `tests/unit/test_travas.py::test_cd_bloqueado` | unit |
| Eval pago pede clique | `tests/unit/test_travas.py::test_eval_real_pede_clique` | unit |
| Merge sem aprovação válida ou CI verde | `tests/unit/test_travas.py::test_merge_bloqueado` (parametrizado) | unit, consulta falsa |
| Merge com tudo certo pede clique | `tests/unit/test_travas.py::test_merge_aprovado_pede_clique` | unit, consulta falsa |
| Aprovação vale após docs ou rebase | `tests/unit/test_travas_patch.py` | unit, git em pasta temporária |
| Trava com erro bloqueia só comando perigoso | `tests/unit/test_travas.py::test_falha_da_consulta_bloqueia` | unit |
| Retro na 2ª vez, sem duplicar | `tests/unit/test_retro.py` | unit |
| Instruções sem texto antigo | `tests/unit/test_instrucoes_agentes.py` | unit |

Nenhum teste usa rede.

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Conferência da prova no PR e marcador `conversa` | 1 | — | `backend/scripts/{prova_pr,mudancas}.py`, `.github/workflows/prova.yml`, `backend/pyproject.toml`, `backend/tests/conftest.py`, `tests/unit/{test_prova_pr,test_marcador_conversa,test_workflow_prova,test_mudancas}.py`, marca em `tests/unit/application/agente/test_conversa_*.py` | EQ-566 |
| T2 | Travas do Claude Code | 1 | — | `.claude/hooks/travas.py`, `.claude/settings.json`, `tests/unit/{test_travas,test_travas_patch}.py` | EQ-567 |
| T3 | Prints e retro | 1 | — | `backend/scripts/{evidencias,retro}.py`, `docs/retro.md`, `tests/unit/{test_evidencias,test_retro}.py` | EQ-568 |
| T4 | Skills, agentes e regras no fluxo novo | 2 | T1, T2, T3 | `.claude/skills/**`, `.claude/agents/{operario,revisor}.md`, `CLAUDE.md`, `backend/scripts/mudancas.py`, `tests/unit/{test_instrucoes_agentes,test_mudancas}.py` | EQ-569 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`: T1 (só o marcador; sem `uv.lock`) · migrations, `openapi.json` e cliente TS: ninguém.

O T1 também inclui `.claude/hooks/`, `.claude/settings.json`, `prova.yml` e `docs/retro.md` nos caminhos do job Backend, para os testes deles rodarem no CI. O T4 faz o mesmo com os `.md` de `.claude/skills/` e `.claude/agents/` e com o `CLAUDE.md`, lidos pelo `test_instrucoes_agentes.py`.

O T4 põe no fluxo: teste de conversa no operário e nos modelos da `/nova-task`; conferência no navegador e prints antes do `gh pr create`; seção `## Prova` no corpo; `/revisar` conferindo os "não se aplica"; retro depois do veredito final, num commit `docs(retro)`; troca de `evals.roteiro` por `evals.passo` e do texto sobre o merge publicar.

## Riscos e decisões
- **A trava pega engano, não má-fé** (script próprio ou alias escapam). Aceito no PRD.
- **Falha fechada:** no Claude Code, um hook que quebra (saída 1) ou estoura o tempo **não** bloqueia. Por isso o `travas.py` classifica o comando antes de qualquer acesso à rede, trata as próprias exceções e sai com código 2 quando o comando é perigoso. As consultas ao GitHub têm limite de 20 s cada e 45 s no total, abaixo do limite de 60 s do hook. `onFailure: "block"` não é usado: uma quebra do script travaria todos os comandos.
- **Modos de permissão:** a documentação garante o pedido de clique (`ask`) no modo automático e os hooks também valem nos subagentes. Para `acceptEdits` e `bypassPermissions` ela não diz nada; o `CLAUDE.md` registra que o fluxo não roda em `bypassPermissions`.
- **Print em repositório privado:** a imagem na conversa do PR depende do login no GitHub. Conferido no próprio PR desta spec; se não aparecer embutida, fica o link.
- **`prova.yml` separado do `ci.yml`:** motivo: precisa reagir à edição do texto do PR sem repetir a bateria. É uma exceção registrada à regra "CI só em push".
- **Ponto de partida da retro:** os tipos das 21 reprovações entram já contados. Os que têm dois PRs ou mais, e não são resolvidos por esta spec, viram tarefas `pos-revisao` no fim da execução.
- **Validação ao vivo do hook:** o app lê os hooks do checkout principal, não da worktree. Por isso a validação é na avaliação local, com a branch no checkout principal: bloqueio do CD com um comando inofensivo (workflow inexistente `cd-teste`, que a trava também recusa) e pedido de clique com o eval real sem chave de API, recusado pelo dono.

## Fora do escopo técnico
- Proteção de branch no GitHub, Playwright, regra de risco e limite de tamanho de PR.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
| 2026-12-21 | Tech-spec aprovada pelo dono |
| 2026-12-21 | Desvios da onda 1: leitor próprio no lugar do `shlex`, `git diff` no lugar do `git patch-id`, bloqueios mais rígidos, `retro.py` com descrição opcional; T4 também liga o job Backend para skills, agentes e `CLAUDE.md` |
| 2026-12-21 | Implementada (EQ-566 a EQ-569) |
