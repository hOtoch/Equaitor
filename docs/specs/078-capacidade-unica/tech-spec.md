# Tech-spec 078 — Quando a loja só tem uma capacidade

- **Status:** aprovado em 2026-12-22
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-607](https://otochpower.atlassian.net/browse/EQ-607))
- **Branch:** `task/078-capacidade-unica`

## Resumo da solução
Quando `consultar_estoque` devolve uma capacidade só, o código guarda no estado o que mandou perguntar (`capacidade_perguntada`). Desse dado saem as quatro correções:
- o "sim" é conferido contra ele, e não mais contra uma lista de palavras da frase da IA;
- o decisor mantém a pergunta "essa capacidade serve?" nos turnos seguintes;
- a recusa é lida por um gancho de entrada, que oferece um aparelho com a capacidade pedida;
- o que ficou de fora pelo orçamento ou pela cor recusada vai junto, com o motivo.

É o mesmo caminho da `oferta_unica` (um aparelho só, spec 059), que já funciona assim.

## Arquitetura
| Camada | O que entra | Arquivos (em `backend/app/`) |
|---|---|---|
| domain | `aceitou_a_capacidade`, `recusou_a_capacidade` | `domain/aceite_da_pergunta.py` |
| domain | `parecidos_com_capacidade` | `domain/catalogo.py` |
| domain | `SituacaoTurno.capacidade_perguntada`; pergunta, texto e alternativas do passo `CAPACIDADE` | `domain/proximo_passo.py` |
| application | campo `capacidade_perguntada` | `application/agente/estado.py` |
| application | grava e limpa o campo; capacidades que ficaram de fora; oferta do parecido | `ferramentas/estoque.py`, `ferramentas/interesse.py` |
| application | o aceite vale como prova | `ferramentas/prova_escolha.py` |
| application | gancho de entrada da recusa; situação do decisor | `turno/capacidade_unica.py` (novo), `turno/__init__.py`, `turno/objetivo.py` |

## Contratos
```python
# domain/aceite_da_pergunta.py (puro)
@dataclass(frozen=True, slots=True)
class CapacidadePerguntada:
    modelo: str
    capacidade_gb: int
    pedida_gb: int | None = None                    # a que o cliente queria e não há
    fora: tuple[tuple[int, str], ...] = ()          # (512, "orcamento") | (512, "cor_recusada:rosa")
    recusada: bool = False
    oferecido: str | None = None                    # o parecido já oferecido na recusa
    ja_oferecidos: tuple[str, ...] = ()            # os parecidos de antes dele: nenhum se repete
    refazer: bool = False                           # a resposta da recusa foi descartada
    outra_perguntada: bool = False                  # a última resposta perguntou "aceita outra?"
    encerrada: bool = False                         # também não quis outra capacidade

def aceitou_a_capacidade(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> bool: ...
def recusou_a_capacidade(fala: str, ultima_resposta: str | None, p: CapacidadePerguntada) -> int | None | Literal[False]: ...
    # False: não recusou; None: recusou sem dizer qual quer; int: a capacidade que ele quer

# domain/catalogo.py (puro)
def parecidos_com_capacidade(
    pedido: ModeloAparelho, capacidade: Capacidade, itens: Iterable[ItemEstoque], limite: int = LIMITE_EQUIVALENTES
) -> list[ItemEstoque]: ...
```

**`aceitou_a_capacidade`** é verdade quando tudo vale:
1. a fala é um "sim" curto (`afirmacao_curta`, spec 076);
2. a última resposta tem uma pergunta só, sem "ou", que não fala de outro assunto nem do aparelho do cliente;
3. a pergunta tem a forma "serve / atende / te agrada / funciona" (`_SERVE`), e ela, ou a frase logo antes, cita a capacidade guardada; "essa **capacidade** serve?" dispensa o número, se a resposta não oferece outra;
4. nenhum outro modelo é citado, e a pergunta não cita outra capacidade.

As formas vagas ("pode ser?", "tudo bem?") continuam na regra de hoje (`valores_aceitos`), que exige a oferta reconhecida: "já verifico o de 256GB, tudo bem?" não é oferta. Com `capacidade_perguntada` do mesmo modelo, `valores_aceitos` só prova essa capacidade; nunca outra ("O de 512GB só existe no Pro. Serve?").

**Decisor.** Com `capacidade_perguntada` e a capacidade em aberto, o passo `CAPACIDADE` sai com o detalhe `capacidade_unica`, venha do estoque, da ficha ou de um passo adiado: pergunta "Essa capacidade serve pra você?", sem alternativas. Com `recusada`, a pergunta é "Você aceita outra capacidade?" (o "sim" a ela grava a única que há) ou, se ele nunca disse qual quer, "Qual capacidade você procura?". O texto do objetivo traz o que ficou de fora e o motivo, sem preço, e só diz "a loja só tem" quando `fora` está vazio.

Com algo de fora, a mensagem cita duas capacidades, e a pergunta diz qual: "A de 256GB serve pra você?". Enquanto o campo valer, "qual capacidade?" também não aparece como alternativa de outro passo, e o gancho `repeticao` não pode pular a capacidade nem marcá-la como "sem preferência".

**Vida do campo.** Gravado pela consulta que devolve uma capacidade só. Sai quando a capacidade entra na ficha, o modelo muda ou uma consulta nova do mesmo modelo traz outra coisa. A regra "só existe com a capacidade em aberto" fica no `__post_init__` do estado, para valer em qualquer ferramenta ou gancho. "O estoque mudar" quer dizer: o modelo deixa de ter só essa capacidade, já sem as cores recusadas e dentro do orçamento. Resposta descartada não o altera (o campo nasce da ferramenta, não do texto).

**Consulta com a pergunta no ar.** Ela não grava mais a capacidade só por ser a única (isso seria escolher pelo cliente), e o passo de condição, cor ou opção vira o da capacidade. Sem a capacidade na chamada, vale a guardada, se o cliente a aceitou ou escreveu (`capacidade_respondida`).

**Recusa (gancho `capacidade_unica.antes`).** Lê `recusou_a_capacidade` (comparar com `is False`). Outra capacidade citada conta como recusa enquanto a IA não passou a perguntar outra coisa (vale depois do preço, sem pergunta nenhuma); o "não" curto exige a pergunta da capacidade. Com uma capacidade pedida, busca os parecidos no estoque, sem cores recusadas e dentro do orçamento:
- achou: candidato `OFERECER_EQUIVALENTE` com o modelo e a capacidade; `consultar_estoque` do mesmo modelo no turno devolve o mesmo passo, em vez de repetir "serve?";
- não achou: marca `recusada`.

O parecido oferecido fica em `oferecido` e não se repete: se o cliente insiste, sai outro ou a pergunta "Você aceita outra capacidade?". No aceite ("sim", "quero esse" ou "quero o 17 Pro"; só citar o modelo não vale), o gancho grava o modelo e a capacidade pedida, qualquer que seja a ferramenta que a IA chame. No turno da recusa a pergunta é obrigatória. Se a resposta foi descartada, o turno seguinte a refaz (`refazer`). Negar "Você aceita outra capacidade?" (`negou_outra_capacidade`: recusa clara, ou repetir a capacidade pedida sem aparelho novo na busca; o aceite, `aceitou_outra_capacidade`, grava a única. As duas só valem quando a mensagem inteira está numa lista fechada; fora dela, a pergunta volta) encerra o assunto (`encerrada`): vem o orçamento e, com ele já dito ou no turno seguinte, "Quer ver outro modelo?"; a pergunta da capacidade não volta. O orçamento registrado no turno da recusa refaz a oferta dentro dele.

`parecidos_com_capacidade` ordena por marca do pedido, depois pelo mesmo nível, depois pelo nível vizinho, e por fim pela ordem de `equivalentes`. O nível vizinho é necessário para o exemplo do PRD: o iPhone 17 é intermediário e o 17 Pro é topo. `equivalentes` não muda.

**O que ficou de fora.** A consulta compara as capacidades do modelo antes e depois dos filtros. Se o cliente pediu a que saiu, e sobra uma, a consulta devolve a etapa da capacidade com `fora`, em vez de `acima_do_orcamento` ou `so_cor_recusada`. Sem nenhuma sobrando, ou com várias, tudo fica como hoje. Quem não disse a capacidade segue como hoje (a única é assumida), mas nas etapas de cor e condição a IA recebe `fora_da_oferta` e não lê mais que é a única do modelo. A oferta de um aparelho só (spec 059) não cita o que ficou de fora.

## Dados e migrations
Nenhuma migration: o campo fica no JSON do estado; estado antigo lê `None`.

## Critério de aceite → teste
Testes em `backend/tests/unit/`. Os de conversa levam `@pytest.mark.conversa` e conferem o que a IA recebe, não só a resposta roteirizada (lição do PR #515).

| Critério do PRD | Teste |
|---|---|
| "serve" grava com qualquer frase da regra 1 | `domain/test_aceite_da_pergunta.py::test_aceitou_a_capacidade` · `application/agente/test_conversa_capacidade_unica.py::test_serve_grava_com_qualquer_frase` |
| Outro assunto ou duas opções não gravam | `domain/test_aceite_da_pergunta.py::test_nao_aceitou_a_capacidade` · `test_conversa_capacidade_unica.py::test_sim_a_outra_pergunta_nao_grava` |
| A pergunta continua no turno seguinte, sem a data | `domain/test_proximo_passo_alternativas.py::test_capacidade_unica_sem_alternativas_em_qualquer_turno` · `test_conversa_capacidade_unica.py::test_quanto_custa_mantem_a_pergunta` |
| Recusa oferece o parecido; sem nenhum, pergunta se aceita outra | `domain/test_catalogo.py::test_parecidos_com_capacidade` · `test_conversa_capacidade_unica.py::test_recusa_oferece_o_parecido`, `::test_recusa_sem_parecido` |
| O que ficou de fora vai com o motivo | `agente/ferramentas/test_estoque_fora.py` · `test_conversa_capacidade_unica.py::test_fora_do_orcamento_cita_as_duas` |
| Caso real de 2026-12-22, com o turno do nome | `test_conversa_capacidade_unica.py::test_conversa_do_presente` (`abertura=True`) |

## Plano de tarefas
| Tarefa | Jira | Onda | Depende de | Arquivos (posse) |
|---|---|---|---|---|
| T1 Regras: aceite, recusa, parecidos e decisor | [EQ-617](https://otochpower.atlassian.net/browse/EQ-617) | 1 | — | `domain/aceite_da_pergunta.py`, `domain/catalogo.py`, `domain/proximo_passo.py` e os testes deles |
| T2 Guardar a pergunta: estado, prova e turnos seguintes | [EQ-618](https://otochpower.atlassian.net/browse/EQ-618) | 2 | T1 | `estado.py`, `ferramentas/estoque.py`, `ferramentas/interesse.py`, `ferramentas/prova_escolha.py`, `turno/objetivo.py`, `test_conversa_capacidade_unica.py` |
| T3 Recusa e o que ficou de fora; caso do eval | [EQ-619](https://otochpower.atlassian.net/browse/EQ-619) | 3 | T2 | `turno/capacidade_unica.py`, `turno/__init__.py`, `ferramentas/estoque.py`, `test_estoque_fora.py`, `test_conversa_capacidade_unica.py`, `evals/passo/casos/` |

O caso novo do eval é a recusa ("não, queria o de 512"): a IA deve oferecer o parecido.

## Riscos e decisões
- **A IA pode perguntar com outras palavras** ("fechou no de 256?"). Aí vale a regra de hoje: na dúvida não grava, e a pergunta volta certa.
- **Ler a recusa é ler texto livre**, o tipo de erro mais comum nas revisões. Por isso só conta com a pergunta da capacidade no ar: negação curta ("não", "não serve") ou outra capacidade citada sem aceite. "Não sei" e "não tenho aparelho" não recusam.
- **Nível vizinho** pode oferecer um aparelho bem mais caro. O orçamento filtra quando o cliente disse; sem orçamento, a oferta sai sem preço, como na spec 073.
- **Limites aceitos pelo dono (2026-12-23, depois da 7ª rodada: "ignore esses casos").** Em resposta a "Você aceita outra capacidade?", "sem problema, obrigado" (e as formas com "problema" mais agradecimento) grava a única; e o "sim" a "Você aceita outra capacidade para o Pro?", sem "iPhone" nem número no nome, também. São raros e ficam como estão.
- **`estoque.py` nas ondas 2 e 3**: por isso elas não são paralelas.

## Fora do escopo técnico
- Cores fora do catálogo em `_DE_OFERTA` (fica na EQ-604).
- `equivalentes` e a `oferta_unica`.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
| 2026-12-23 | Revisão, 7ª rodada: o dono aceitou os dois casos apontados como limite conhecido (ver Riscos e decisões); sem mudança de código |
| 2026-12-23 | Revisão, 6ª rodada: com a pergunta feita, só as listas encerram; o "sim" exige que a pergunta fale da única capacidade do modelo guardado; "não, queria maior" continua recusa a "serve?" |
| 2026-12-23 | Revisão, 5ª rodada (decisão do dono): duas listas fechadas de respostas no lugar das regras que combinavam palavras; o "Pro" faz parte do modelo na pergunta |
| 2026-12-23 | Revisão, 4ª rodada (decisão do dono): aceite e recusa só com a mensagem inteira entendida; o aceite exige ainda a pergunta reconhecida |
| 2026-12-22 | Revisão, 3ª rodada: aceite lido antes da recusa, na dúvida a pergunta volta; `ja_oferecidos` |
| 2026-12-22 | Revisão, 2ª rodada: `outra_perguntada` e `negou_outra_capacidade`; toda negativa encerra o assunto |
| 2026-12-22 | Revisão, 1ª rodada: recusa em duas mensagens, `encerrada` e oferta refeita com o orçamento do turno |
| 2026-12-22 | Antes do PR: citar o parecido não é aceite, `refazer`, segundo "não" vai para o orçamento; implementada |
| 2026-12-22 | Onda 3: `oferecido`, "Qual capacidade você procura?", aceite do parecido no gancho, limites do que ficou de fora |
| 2026-12-22 | Onda 2: a consulta com a pergunta no ar não grava a capacidade nem pula para a cor |
| 2026-12-22 | Onda 1: "essa capacidade serve?" dispensa o número; pergunta com o número quando algo ficou de fora; quando a recusa conta; o gancho `repeticao` não pula a capacidade |
