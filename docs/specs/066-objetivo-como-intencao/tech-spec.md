# Tech-spec 066 — Objetivo do turno como intenção, não pergunta obrigatória

- **Status:** aprovado em 2026-12-19 · implementado em 2026-12-19 (PR em revisão)
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-481; subtarefas EQ-514 a EQ-516)
- **Branch:** `task/066-objetivo-como-intencao`

## Resumo da solução
O decisor (`domain/proximo_passo.decidir`) continua escolhendo o passo. Ele ganha uma entrada `pergunta_livre`, que
o turno calcula: o cliente perguntou ou só comentou (nada novo na ficha) **e** a resposta anterior da IA teve
pergunta **e** o passo não é o do preço travado. Com `pergunta_livre`, o `Objetivo` sai com `pergunta_opcional`:
o texto do objetivo diz "responda primeiro; a pergunta é opcional nesta resposta" e o verificador `objetivo.falta`
não cobra a pergunta. Na resposta seguinte, a anterior já não teve pergunta, então volta a cobrar (limite de uma).

No domínio do preço, `opcao_mais_cara` dá lugar a `opcao_padrao` (a mais em conta que atende o uso), e entra
`capacidade_pelo_uso` (fotos, vídeos e jogos → 256GB). As ferramentas `consultar_estoque` e `consultar_preco` usam as
duas: o "tanto faz" e a etapa ignorada assumem a opção padrão, e a capacidade em aberto com esse uso é assumida e
registrada na ficha, com `assumida` dizendo o motivo. O prompt troca "assuma a mais cara" e passa a dizer que a
pergunta do cliente vem antes do próximo passo.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `SituacaoTurno.pergunta_livre`; `Objetivo.pergunta_opcional` (e `cobra_pergunta` falso com ela); `texto_do_objetivo` com a frase da pergunta opcional (constante `PERGUNTA_OPCIONAL`); `e_pergunta_do_cliente(texto)` | `domain/proximo_passo.py`, `domain/perguntas_resposta.py` |
| domain | `opcao_padrao(itens, campo, usos)`, `capacidade_pelo_uso(usos)`, `frase_assumida` com o motivo uso; `opcao_mais_cara` sai (ou fica sem uso) | `domain/preco_aparelho.py` |
| application (turno) | `montar_situacao` calcula `pergunta_livre` (fala do cliente, ficha do começo do turno x atual, `ultima_resposta_ia`, motivo do passo); `objetivo.falta` respeita `pergunta_opcional`; evento `objetivo_do_turno` ganha `pergunta_opcional` | `turno/objetivo.py`, `turno/tipos.py` (`ContextoTurno.ficha_no_inicio`) |
| application (laço) | guarda a ficha do começo do turno e a passa no `ContextoTurno` | `processar_conversa.py` |
| agente (ferramentas) | `consultar_estoque` e `consultar_preco` com `opcao_padrao` e a capacidade pelo uso (`assumida` `{campo, escolhida, outra?, motivo: "uso"\|"sem_preferencia"}`) | `ferramentas/estoque.py`, `ferramentas/preco.py` |
| agente (prompt) | "Escute": responda a pergunta do cliente primeiro; a pergunta do objetivo é opcional quando o objetivo disser; passo 3 sem "assuma a mais cara"; capacidade pelo uso; descrições das ferramentas | `templates/sistema_base.md`, descrições em `estoque.py`/`preco.py` |
| eval | `termina_com_pergunta` não cobra no turno com pergunta opcional; casos novos | `evals/passo/checagens_turno.py`, `evals/passo/casos/` |

## Contratos
```python
# backend/app/domain/perguntas_resposta.py
def e_pergunta_do_cliente(texto: str) -> bool:
    """A fala do cliente pergunta algo: tem "?" ou começa (depois de saudação curta) com palavra de pergunta
    ("qual", "quanto", "como", "onde", "quando", "tem", "é", "será", "por que", "e o", "e a")."""

# backend/app/domain/proximo_passo.py
PERGUNTA_OPCIONAL: Final[str]  # frase do objetivo: "responda primeiro; a pergunta é opcional nesta resposta"

@dataclass(frozen=True, slots=True)
class SituacaoTurno:
    ...
    pergunta_livre: bool = False

@dataclass(frozen=True, slots=True)
class Objetivo:
    ...
    pergunta_opcional: bool = False
    # cobra_pergunta: passo != NENHUM and not pergunta_opcional

# backend/app/domain/preco_aparelho.py
CAPACIDADE_DO_USO_EXIGENTE: Final = 256  # fotos, vídeos (Uso.FOTOS) e jogos (Uso.JOGOS)
def capacidade_pelo_uso(usos: Collection[str], disponiveis: Collection[int]) -> int | None:
    """Fotos/vídeos ou jogos: a menor disponível >= 256; sem nenhuma, a maior disponível. Outros usos ou nenhum: None."""
def opcao_padrao(itens: Sequence[ItemEstoque], campo: CampoPreferencia, usos: Collection[str]) -> ItemEstoque:
    """A opção mais em conta que atende o uso (capacidade: `capacidade_pelo_uso` se houver, senão a menor; condição:
    a de menor preço; cor: a de menor preço, empate pela de mais unidades). `ValueError` sem itens."""
```
- **`pergunta_livre`** (em `turno/objetivo.montar_situacao`): `(e_pergunta_do_cliente(falas do turno) or ficha_no_inicio == estado.ficha)`
  **and** `perguntas_reais(estado.ultima_resposta_ia)` não vazio **and** o candidato do passo não veio do preço travado
  (`detalhe["motivo"] == "preco"`). Turno sem `ultima_resposta_ia` (primeira resposta depois da abertura): falso.
- **Objetivo com `pergunta_opcional`**: só com passo diferente de `NENHUM`; a pergunta-modelo continua no texto, depois de
  `PERGUNTA_OPCIONAL`. Passo `NENHUM` não muda (proibida continua proibida).
- **`objetivo.falta`**: com `pergunta_opcional`, não devolve `SEM_PERGUNTA`; `DUAS_PERGUNTAS` e `PERGUNTA_PROIBIDA` seguem iguais.
- **Assumida pelo uso**: `consultar_estoque` sem capacidade, com `capacidade_pelo_uso` não nula: registra a capacidade
  na ficha (como se escolhida) e segue para as condições; `assumida` traz `motivo: "uso"`. A escolha do cliente
  depois substitui (como hoje).
- **Eventos**: `objetivo_do_turno` ganha `pergunta_opcional: bool`.

## Dados e migrations
Nenhuma migration. Nenhuma chave de estado nova (a ficha do começo do turno vive só no laço; `ultima_resposta_ia` já existe).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Pergunta ou comentário com a anterior perguntada: resposta sem pergunta passa | `tests/unit/domain/test_proximo_passo_pergunta_opcional.py`; `tests/unit/agente/turno/test_objetivo_pergunta_opcional.py`; `tests/unit/application/agente/test_processar_pergunta_opcional.py` (FakeLLM: cliente pergunta, IA responde sem pergunta, sem `reescrita_pedida`) | unit |
| Anterior sem pergunta: cobra de novo | mesmos arquivos (dois turnos seguidos) | unit |
| Informação nova na ficha: cobra | `test_objetivo_pergunta_opcional.py` | unit |
| Preço travado pela data: cobra | `test_objetivo_pergunta_opcional.py` | unit |
| `e_pergunta_do_cliente` (com e sem "?") | `tests/unit/domain/test_perguntas_resposta.py` (casos novos) | unit |
| Uso fotos/vídeos/jogos → 256GB | `tests/unit/domain/test_opcao_padrao.py`; `tests/unit/agente/ferramentas/test_capacidade_pelo_uso.py` | unit |
| "Tanto faz" → mais em conta que atende o uso | `test_opcao_padrao.py`; ajustes em `test_estoque_*`/`test_consultar_preco*` que assertam a mais cara | unit |
| Prompt sem "assuma a mais cara"; pergunta do cliente primeiro | `tests/unit/agente/test_prompt_objetivo_intencao.py` | unit |
| Eval de passo fake verde com casos novos | `python -m evals.passo --modo fake` (CI) | eval fake |
| Pergunta no meio da conversa respondida no simulador | avaliação do dono no local | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Pergunta opcional quando o cliente pergunta ou comenta (limite de uma) | 1 | — | `domain/proximo_passo.py`, `domain/perguntas_resposta.py`, `turno/objetivo.py`, `turno/tipos.py`, `processar_conversa.py` e os testes deles | EQ-514 |
| T2 | Opção padrão mais em conta e capacidade pelo uso | 1 | — | `domain/preco_aparelho.py`, `ferramentas/estoque.py` e `ferramentas/preco.py` (exceto as descrições das ferramentas) e os testes deles | EQ-515 |
| T3 | Prompt, descrições e eval de passo | 2 | T1, T2 | `templates/sistema_base.md`, descrições em `ferramentas/estoque.py`/`preco.py`, snapshots do prompt e das definições, `test_prompt*.py`, `evals/passo/checagens_turno.py`, `evals/passo/casos/` | EQ-516 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json`: nenhum ·
snapshots do prompt e das definições: T3 · `estado.py`: ninguém.

## Rodada de correção (avaliação local do dono, 2026-12-19)
| C | Título | Arquivos (posse) | Jira |
|---|---|---|---|
| C1 | Pergunta com gancho, sem limite de frases, sem repetir nem narrar; eval | `templates/sistema_base.md`, `prompt.py` (lembrete da mensagem de estado), `domain/proximo_passo.py` (`_COMO_PERGUNTAR` e a frase da pergunta opcional), `docs/specs/063-conversas-modelo/exemplos.md`, snapshots do prompt e do estado, `test_prompt*.py`, `evals/passo/casos/` (EQ-518 e casos da conversa real) | EQ-516 (fix), EQ-518 |
| C2 | Informação nova com palavra de pergunta cobra a pergunta; mensagens de 200 caracteres, até 4 | `domain/perguntas_resposta.py`, `turno/objetivo.py`, `domain/mensagem_partes.py` e os testes deles | EQ-514 (fix), EQ-517 |

- **C2, pergunta livre:** com a ficha alterada no turno, só o "?" conta como pergunta do cliente; a palavra de pergunta no começo só vale com a ficha parada (ou desconhecida, `ficha_no_inicio` nulo, fora do laço).
- **C2, partes:** `LIMITE_PARTE = 200`, `MAX_PARTES = 4`; as regras de corte (parágrafo, linha, frase; nunca partir lista nem valor) não mudam.

## Riscos e decisões
- A IA usar a pergunta opcional para "fugir" do atendimento → limite de uma resposta seguida, decidido pelo código; o eval
  mede `termina_com_pergunta` fora desses turnos.
- `e_pergunta_do_cliente` errar (falso positivo libera a pergunta uma vez; falso negativo mantém o comportamento de hoje) →
  o custo do erro é baixo nos dois sentidos.
- "Tanto faz" na condição assumir o seminovo muda o ticket médio das conversas que não escolhem → decisão do dono (PRD).
- Casos antigos do eval que esperam a mais cara assumida → ajustados em T3, com a origem `spec:066`.
- Custo: nenhum (sem chamada nova; o prompt muda pouco).

## Fora do escopo técnico
- Ficha técnica (EQ-513), passos permitidos (EQ-482), mensagem de estado só do turno (EQ-483).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | Tech-spec aprovada pelo dono |
| 2026-12-19 | Rodada de correção da avaliação local (C1, C2) |
| 2026-12-19 | Revisão do PR #504 (rodada 2): a conversa modelo 5 (loja fechada) tinha duas perguntas; uma só, com teste que impede fala com duas perguntas nas conversas modelo |
| 2026-12-19 | Onda 1 (EQ-514, EQ-515): fala com pergunta **e** informação nova também libera a pergunta (a fórmula é "perguntou ou ficha parada"); `e_pergunta_do_cliente` aceita "mas" antes da palavra de pergunta e ignora o "?" de URL; o "preço travado" olha o último candidato do turno ou o `passo_adiado`; `opcao_mais_cara` saiu; `decidir_preco` ganhou `usos` e `PrecoExato.capacidade_pelo_uso`; `frase_assumida(pelo_uso=)`; o `consultar_preco` só grava a capacidade deduzida se o modelo da ficha é o do preço; "tanto faz" com uso fotos assume 256GB com `motivo: "sem_preferencia"` |
| 2026-12-19 | Onda 2 (EQ-516): também `turno/repeticao.py` (`_ASSUMIDO`, a nota da pergunta ignorada dizia "a loja assumiu a mais cara") e seus testes; `_USAR_ASSUMIDA` do `preco.py`; prompt +~700 caracteres (folga `EXTRA_066_INTENCAO_*` em `test_prompt_metodo.py`); 4 casos novos do eval (`intencao_*_t2`); no fake os casos da pergunta e do comentário medem só a estrutura (os verificadores ficam desligados com o FakeLLM); a parte semântica é do juiz, no eval real. Capacidade ignorada com o uso dito sai `motivo: sem_preferencia` (256GB do mesmo jeito) |
