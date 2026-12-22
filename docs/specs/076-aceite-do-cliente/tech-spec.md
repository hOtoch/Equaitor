# Tech-spec 076 — O "sim" do cliente, do jeito que ele fala

- **Status:** aprovado em 2026-12-22
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-599](https://otochpower.atlassian.net/browse/EQ-599))
- **Branch:** `task/076-aceite-do-cliente`

## Resumo da solução
Um módulo de domínio (`aceite.py`) passa a ser o dono do vocabulário de "sim". As quatro regras que hoje têm lista própria (`repeticao`, `evidencia`, `escolha`, `parece_aceite`) usam esse módulo. Uma segunda função pura lê a última resposta da IA e diz qual valor único ela perguntou; se o cliente concordou, `provar_interesse` aceita esse valor como prova. O texto do objetivo deixa de pedir motivo em cor, capacidade e condição.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `afirmacao_curta` e o vocabulário por grupo | `backend/app/domain/aceite.py` (novo) |
| domain | as três regras passam a usar o vocabulário | `backend/app/domain/repeticao.py`, `evidencia.py`, `escolha.py` |
| domain | `valores_aceitos`: o valor único que a IA perguntou e o cliente aceitou | `backend/app/domain/aceite_da_pergunta.py` (novo) |
| domain | texto do objetivo sem motivo nos três passos | `backend/app/domain/proximo_passo.py` |
| application (agente) | `parece_aceite` usa o vocabulário | `agente/aceite.py` |
| application (agente) | `provar_interesse` aceita o valor concordado | `agente/ferramentas/prova_escolha.py` |
| application (agente) | instrução do motivo | `agente/prompt.py`, `agente/templates/sistema_base.md` |

## Contratos
```python
# domain/aceite.py (não importa repeticao, evidencia nem escolha)
class GrupoAceite(StrEnum):
    DIRETO = "direto"    # sim, ok, serve, fechado, tá bom, com certeza, quero sim, 👍...
    GIRIA = "giria"      # ss, blz, uhum, demorou, de boa, tranquilo, suave, show, tmj...
    ELOGIO = "elogio"    # top, legal, massa, ótimo, maravilha, adorei

def grupos_do_aceite(fala: str) -> frozenset[GrupoAceite]:
    """Grupos da fala quando ela INTEIRA é afirmação (mais enchimento: "então",
    "por favor", "obrigado", "pra mim"). Vazio com "?", negação, ressalva ou qualquer outra palavra."""

def afirmacao_curta(fala: str, *, com_elogio: bool = True) -> bool: ...

# domain/aceite_da_pergunta.py
@dataclass(frozen=True, slots=True)
class ValoresAceitos:
    capacidade_gb: int | None = None
    condicao: Condicao | None = None
    cor: str | None = None

def valores_aceitos(fala: str, ultima_resposta: str | None, modelo: str | None) -> ValoresAceitos: ...
```

**Regra de `valores_aceitos`** (na dúvida, vazio):
1. `afirmacao_curta(fala)` é verdadeira.
2. A última resposta tem exatamente uma pergunta, de sim ou não: sem "qual", "quais", "quanto", "quando", "como", "onde", "o que", nem " ou ".
3. A última oração da pergunta **oferece o aparelho**, reconhecida pela forma: "[o de 256GB] serve/te atende", "quer/vai ser/fica com o preto", "pode ser", "tudo bem". Todas as palavras dela são conhecidas; o que não encaixa não prova nada. Também não pode haver outro assunto (troca, data, pagamento, estado do usado, retirada, orçamento, visita, entrega, foto, preço, desconto, vendedor, aparelho do cliente). "Essa condição" é novo ou seminovo.
4. Que valor vale: se a oração cita valores, só os dela; se nomeia o atributo ("essa cor serve?"), só ele, com valor único na resposta; se é genérica ("serve?", "pode ser?"), os valores únicos das ofertas da resposta, desde que o trecho logo antes seja uma oferta. **Oferta** é o trecho em que toda palavra é conhecida ("só temos o de 256GB preto no momento", "sai por R$ ..."); palavra de fora ("já verifico o de 512GB") e o trecho não prova. Valor negado não conta. Dois valores do mesmo atributo: nenhum.
5. Resposta que cita um modelo diferente do `modelo` da ficha, ou outra marca com um iPhone na ficha: vazio.

`provar_interesse` aceita `capacidade`, `condicao` e `cor` iguais aos `ValoresAceitos` quando o modelo da entrada é o da ficha. O modelo em si continua exigindo a prova de hoje. `provar_item` e `consultar_estoque` herdam a regra, porque chamam `provar_interesse`.

`sim_a_outro_assunto(fala, ultima_resposta)` (mesmo módulo): com um só aparelho oferecido, um "sim" à pergunta da troca, da data ou do pagamento não escolhe o aparelho (`escolha_do_turno`). "Esse mesmo" e a pergunta que oferece o aparelho ("quer levar esse em 12 vezes?") continuam escolhendo, menos quando a pergunta é da troca: ali "esse" pode ser o aparelho do cliente.

**Uso do vocabulário:**
| Regra | Antes | Depois |
|---|---|---|
| `repeticao._respondeu_uma` | `_AFIRMATIVA` | `_AFIRMATIVA` ou `afirmacao_curta(fala)` |
| `evidencia.afirma_troca` (só com `perguntou`) | `_AFIRMA` | `_AFIRMA` ou `afirmacao_curta(fala, com_elogio=False)` |
| `escolha.ler_escolha` (um só oferecido) | `_ACEITE_CURTO` | `_ACEITE_CURTO` ou `afirmacao_curta(fala)` |
| `parece_aceite` | marcador em qualquer lugar da fala curta | o mesmo, ou `afirmacao_curta(fala)` |

As formas que hoje valem no meio de uma frase continuam valendo; as listas antigas perdem as palavras repetidas e importam o vocabulário base de `domain/aceite.py`. Um teste atual muda: `test_pedidos_preco.py` contava "blz, obrigado" como pergunta ignorada e lia o turno errado; agora lê o turno do 2º pedido de preço.

- Endpoints: nenhum. Estado: nenhum campo novo (`ultima_resposta_ia` já existe).

**Uma capacidade só em estoque** (ajuste do teste do dono, 2026-12-22): `_passo_da_etapa` marca `detalhe["capacidade_unica"]`; o objetivo pergunta "Essa capacidade serve pra você?" em vez de "qual capacidade você prefere?" e sai sem alternativas (spec 067), porque a IA fundia a data na mesma pergunta. "Atende" e "atende sim" entram no vocabulário.

## Dados e migrations
Nenhuma.

## Critério de aceite → teste
Caminhos a partir de `backend/`.

| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "serve" grava 256GB e não gera a nota (caso de 2026-12-22) | `tests/unit/application/agente/test_conversa_aceite.py::test_serve_grava_a_capacidade_perguntada` | conversa |
| Respostas dos três grupos valem em todas as regras | `tests/unit/domain/test_aceite.py::test_todas_as_regras_concordam` (parametrizado) | unit |
| Elogio não afirma a troca | `tests/unit/domain/test_aceite.py::test_elogio_nao_afirma_troca` | unit |
| Duas opções, pergunta aberta ou outro assunto não gravam | `tests/unit/domain/test_aceite_da_pergunta.py::test_nao_prova` (parametrizado) e `tests/unit/application/agente/test_conversa_aceite.py::test_sim_a_troca_nao_grava_capacidade` | unit + conversa |
| Valor negado, dois atributos, aparelho usado, valor diferente | `tests/unit/domain/test_aceite_da_pergunta.py`, `tests/unit/agente/ferramentas/test_prova_escolha.py` | unit |
| Pergunta, negação e ressalva não são "sim" | `tests/unit/domain/test_aceite.py::test_nao_e_afirmacao` | unit |
| A lista confirma o pedido; desconto, mudança e pergunta não | `tests/unit/application/agente/test_aceite.py` | unit |
| Sem motivo em cor, capacidade e condição; com motivo em data | `tests/unit/domain/test_proximo_passo.py::test_motivo_so_quando_faz_sentido` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Vocabulário único de "sim" nas quatro regras | 1 | — | `backend/app/domain/aceite.py` (novo), `domain/repeticao.py`, `domain/evidencia.py`, `domain/escolha.py`, `application/agente/aceite.py`, `tests/unit/domain/test_aceite.py` (novo), `test_repeticao.py`, `test_evidencia.py`, `test_escolha.py`, `tests/unit/application/agente/test_aceite.py` | [EQ-600](https://otochpower.atlassian.net/browse/EQ-600) |
| T2 | Pergunta sem motivo em cor, capacidade e condição | 1 | — | `domain/proximo_passo.py`, `application/agente/prompt.py`, `application/agente/templates/sistema_base.md`, `test_proximo_passo.py`, testes e snapshots do prompt | [EQ-601](https://otochpower.atlassian.net/browse/EQ-601) |
| T3 | "Sim" à pergunta de um valor só prova a escolha | 2 | T1 | `domain/aceite_da_pergunta.py` (novo), `application/agente/ferramentas/prova_escolha.py`, `tests/unit/domain/test_aceite_da_pergunta.py` (novo), `tests/unit/agente/ferramentas/test_prova_escolha.py`, `tests/unit/application/agente/test_conversa_aceite.py` (novo) | [EQ-602](https://otochpower.atlassian.net/browse/EQ-602) |

**Arquivos compartilhados e dono por onda:** nenhum.

## Riscos e decisões
- **Elogio que confirma o pedido.** "Legal" depois da ficha final fecha o pedido, por decisão do dono. Mitigação: só vale como mensagem inteira, e a ficha precisa ter sido mostrada numa rodada anterior.
- **Gravar o que o cliente não escolheu** (o motivo da spec 069) → pergunta única, de sim ou não, valor único; na dúvida, nada é gravado.
- **Lista de palavras nunca é completa** → forma nova entra num lugar só; o teste `test_todas_as_regras_concordam` impede as listas de divergirem.
- **Prompt mais longo** → a T2 troca texto, sem crescer o prefixo além do teto de `test_prompt_metodo.py`.
- Decisão: o código continua lendo a fala por regras (CLAUDE.md §1.1), sem chamada extra à IA.

## Fora do escopo técnico
- `_SEM_PREFERENCIA`, `e_pergunta` e a oferta única (`oferta_unica`), que seguem como estão.
- A consulta de uma capacidade que não existe continua limpando a capacidade da ficha.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
| 2026-12-22 | Implementação: pergunta direta sobre o valor também prova; mais assuntos excluídos; teste `test_pedidos_preco.py` ajustado; a frase do gancho nas conversas modelo (spec 063) passa a dizer "quando cabe, diz por quê" |
| 2026-12-22 | Doc-sync apontou que o "sim" à troca ainda escolhia o único oferecido (caminho da spec 069): entra `sim_a_outro_assunto`. Implementada (EQ-600 a EQ-602) |
| 2026-12-22 | Revisão do PR #514, rodada 1: a pergunta passa a ser reconhecida pela forma da oferta, e não por exclusão; "essa condição" é a condição do aparelho; proposta da IA não prova; a pergunta sobre um atributo prova só ele |
| 2026-12-22 | Revisão do PR #514, rodada 2: o trecho antes da pergunta também é reconhecido pela forma (vocabulário fechado); tirar o preço não leva o fim da frase; pergunta da troca nunca escolhe o oferecido |
| 2026-12-22 | Teste do dono: com uma capacidade só, a pergunta é "serve?", sem assunto alternativo; "atende" entra na lista de "sim" |
