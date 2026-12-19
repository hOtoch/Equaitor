# Tech-spec 065 — Números em vez de frases prontas (produto)

- **Status:** aprovado em 2026-12-19 · implementado em 2026-12-19 (PR em revisão)
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-480; subtarefas EQ-501 a EQ-506)
- **Branch:** `task/065-numeros-em-vez-de-frases`

## Resumo da solução
Um conferidor de valores (domain + verificador do turno) confere todo valor em reais da resposta da IA. Valor sem origem: a IA
reescreve uma vez; se continuar, um gancho de saída troca a resposta pela frase de reserva da ferramenta. As ferramentas
de produto (`consultar_preco`, `consultar_estoque`, `recomendar_aparelho`, a estimativa da troca de `registrar_usado`) deixam de
devolver `texto_pronto`. Passam a devolver só os dados, e a frase que montavam vira `frase_reserva`, que o laço tira antes de o
resultado chegar à IA. A ficha e o fechamento dizem "lacrado". Por último, o prompt e as descrições das ferramentas param de mandar
"envie o `texto_pronto`".

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `valores_da_resposta`, `valores_permitidos`, `valores_sem_origem` (puros; reaproveita o parser de `repeticao.valores_em_reais` e o `_NUMERO_DO_CLIENTE` da qualidade) | `backend/app/domain/valores_conferidos.py` (novo) |
| application (turno) | verificador `valores.falta`; gancho de saída `valores.processar` (troca pela `frase_reserva` ou tira a frase do valor sem origem); gancho de entrada que grava os valores ditos pelo cliente | `backend/app/application/agente/turno/valores.py` (novo), `turno/__init__.py` |
| application (laço) | tira `frase_reserva` do JSON que vai à IA (como já faz com `proxima_pergunta`); `valores` entra em `_REPARADAS_PELO_CODIGO` | `backend/app/application/agente/processar_conversa.py` |
| application (estado) | `valores_do_cliente: tuple[str, ...]` (com padrão; estado antigo lê igual) | `backend/app/application/agente/estado.py` |
| agente (ferramentas) | dados no lugar do `texto_pronto`; a frase antiga em `frase_reserva` | `ferramentas/preco.py`, `estoque.py`, `recomendacao.py`, `usado.py` |
| agente (prompt) | sem "envie o `texto_pronto`" para as ferramentas de produto; regras de escrita do preço (Pix e parcelamento obrigatórios, valor exato, *negrito* no Pix, lista com três ou mais) | `templates/sistema_base.md`, descrições das ferramentas |

## Contratos
```python
# backend/app/domain/valores_conferidos.py
def valores_da_resposta(texto: str) -> tuple[Decimal, ...]:
    """Valores em reais do texto: com "R$" (qualquer formato) e, sem "R$", só número com cara de dinheiro
    (milhar com ponto: "4.199" / "4.199,00"; ou centavos com vírgula: "399,90"). Nunca "128GB", "12x", "87%"."""

def valores_permitidos(*fontes: Iterable[Decimal | str]) -> frozenset[Decimal]:
    """Junta valores de várias fontes (Decimal, "4199.00" do JSON, "R$ 4.199,00" de texto) em Decimal com 2 casas."""

def valores_sem_origem(texto: str, permitidos: Collection[Decimal]) -> tuple[Decimal, ...]:
    """Os valores do texto que não estão em `permitidos`, exatos (sem tolerância: arredondado conta como errado)."""

# backend/app/application/agente/texto_resposta.py (ou _comum.py)
FRASE_RESERVA = "frase_reserva"  # chave do resultado da ferramenta; nunca vai à IA
```
- **Origem permitida** de um valor, no verificador: todo número com cara de dinheiro no JSON dos resultados de ferramenta do turno
  (campos e os `texto_pronto` que ficam: negociação), `estado.valores_ditos`, `estado.valores_do_cliente`, `ficha.orcamento_max`,
  `estado.preco_mostrado`, `estado.ultima_proposta`, os valores das falas do cliente no turno, a ficha e o fechamento, e os
  números dos textos do perfil da loja (endereço, CEP), que vão ao prompt (revisão do PR #503).
- **Reserva**: a ferramenta que devolve valor ao cliente põe a frase de hoje em `frase_reserva`. O laço a tira do JSON enviado à IA
  e a mantém em `self._ferramentas` (os ganchos leem). Ferramenta sem valor (cores sem preço) pode não ter reserva.
- **Saída** (`valores.processar`): só age se o texto entregue ainda tem valor sem origem (depois da reescrita). Com reserva no turno:
  o texto vira a última `frase_reserva` do turno mais a pergunta final da IA, se houver; sem reserva: tira as frases com o valor
  sem origem (`sem_frases`). Evento `saida_corrigida` tipo `valor_sem_origem`.
- **Preço obrigatório** (`preco_pedido.falta`, reescrito): com `consultar_preco` `status=preco` liberado no turno, o texto tem o
  `preco_pix` e o `cartao.valor_parcela` (valores exatos). Sai a comparação com o primeiro R$ do `texto_pronto`.
- **Estado**: `valores_do_cliente` (texto dos valores, máximo 20, os mais recentes), gravado pelo gancho de entrada a cada mensagem.
- **Eventos**: `saida_corrigida` ganha o tipo `valor_sem_origem`; `reescrita_pedida`/`conferencia_nao_cumprida` ganham a falta `valores`.

## Dados e migrations
Nenhuma migration. Chave de estado nova `valores_do_cliente` com padrão (estado antigo lê igual).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Ferramentas de produto sem frase para copiar, com os dados | `tests/unit/agente/ferramentas/test_produto_sem_texto_pronto.py` (preço, a partir de, pedir cor), `test_estoque_sem_texto_pronto.py` (cores, condições), `test_recomendacao_e_troca_sem_texto_pronto.py` (recomendação, estimativa) | unit |
| Valor sem origem → reescrita; depois, frase do código | `tests/unit/domain/test_valores_conferidos.py`; `tests/unit/agente/turno/test_valores.py`; `tests/unit/application/agente/test_processar_valores.py` (laço com FakeLLM: erra duas vezes → sai a reserva, evento `valor_sem_origem`) | unit |
| Arredondado conta como errado | `test_valores_conferidos.py::test_arredondado_nao_bate` | unit |
| Valor do cliente / já dito passa | `test_valores.py` (orçamento, concorrente, `valores_ditos`, `valores_do_cliente` de turno anterior) | unit |
| Preço sem Pix ou parcelamento → reescrita | `tests/unit/agente/turno/test_preco_pedido.py` (casos novos) | unit |
| Estimativa sem pré-análise obrigatória | `tests/unit/agente/ferramentas/test_estimativa_troca.py` | unit |
| Ficha e fechamento com "lacrado" | `tests/unit/application/agente/test_acordo_lacrado.py` | unit |
| Eval de passo fake verde | `python -m evals.passo --modo fake` (CI) | eval fake |
| Tom único no simulador | avaliação do dono no local | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Conferidor de valores (domain, verificador, saída com reserva, valores do cliente) | 1 | — | `domain/valores_conferidos.py`, `turno/valores.py`, `turno/__init__.py`, `processar_conversa.py`, `estado.py`, `texto_resposta.py` (só a constante), testes novos | EQ-501 |
| T2 | "Lacrado" na ficha e no fechamento | 1 | — | `application/agente/acordo.py` e os testes que assertam "novo" na ficha/fechamento | EQ-502 |
| T3 | Preço só com dados | 2 | T1 | `ferramentas/preco.py`, `turno/preco_pedido.py`, `domain/qualidade/checagens.py` (`valor_liberado_nao_dito` pelo `preco_pix`) e testes do preço | EQ-503 |
| T4 | Estoque (cores e condições) só com dados | 2 | T1 | `ferramentas/estoque.py` e testes do estoque | EQ-504 |
| T5 | Recomendação e estimativa da troca só com dados | 2 | T1 | `ferramentas/recomendacao.py`, `ferramentas/usado.py`, `turno/repeticao.py` (`_estimativa_do_turno`) e testes | EQ-505 |
| T6 | Prompt e descrições sem `texto_pronto` de produto | 3 | T3, T4, T5 | `templates/sistema_base.md`, descrições em `preco.py`/`estoque.py`/`recomendacao.py`/`usado.py`, `snapshot_definicoes.json`, `snapshots/sistema_loja_demo*.txt`, `test_prompt*.py`, `test_sem_ordem_de_forma.py`, casos do eval de passo | EQ-506 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json`: nenhum ·
`snapshot_definicoes.json` e snapshots do prompt: T6 (nas ondas 1 e 2 as descrições das ferramentas não mudam) · `estado.py`: T1.

## Riscos e decisões
- A IA errar ou esquecer valor com mais frequência → o conferidor e a reserva garantem que o cliente nunca vê valor errado;
  a Qualidade mostra quantas vezes a reserva entrou (meta: rara). O eval real roda quando o dono publicar.
- Falso positivo do conferidor (um número que não é dinheiro) → só número com "R$" ou formato de dinheiro conta; testes com
  "128GB", "12x", "87%", "iPhone 15", horários e datas.
- Valor do cliente dito em turno anterior e não gravado → `valores_do_cliente` guarda os valores das falas.
- A reserva cortar a pergunta da IA → a saída mantém a última pergunta do texto da IA depois da reserva.
- Casos do eval com resultados antigos (`texto_pronto` no histórico) → ficam como estão (são o histórico daquela conversa); os
  casos novos usam o formato novo.
- Decisão: as ferramentas de negociação ainda devolvem `texto_pronto` nesta tarefa; o conferidor aceita os valores dele.
- Custo: o prompt fica um pouco menor (saem as instruções de copiar); a resposta da IA fica um pouco maior. Sem mudança relevante.

## Fora do escopo técnico
- `liberar_desconto`, `comparar_concorrente`, cor mais barata, `registrar_compra` (desconto por prazo) e `sugerir_upgrade`.
- Conteúdo da ficha e do fechamento além de "lacrado".

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | Onda 1 (EQ-501): a saída `valores.processar` roda antes de `cor_mais_barata.processar` (que cola um valor calculado fora do JSON da ferramenta) e continua antes de `repeticao.depois`; origens extras: `ultima_resposta_ia` (estado antigo), `estado.acordo`, `estado.confirmacao`, e do cliente "4 mil"/"5k"; sem "R$", número seguido de unidade (GB, mAh, x, %…) não é dinheiro; inteiro solto no JSON (parcelas, capacidade) não é origem; reserva que já tem pergunta não ganha a pergunta da IA. O `criar_cenario` dos testes (`ganchos_sem_troca_presumida(reescrita=False)`) desliga a saída do conferidor como já desligava os verificadores |
| 2026-12-19 | Onda 2 (EQ-503/504/505): `assumida` vira lista `{campo, escolhida, outra?}` no preço e no estoque; o preço traz `aparelho` {modelo, capacidade, condicao, cor, bateria_pct, garantia}, `cartao.parcela_sem_juros`/`sem_juros_so_no` (sai `frase_sem_juros`) e `frase_reserva` também no `pedir_cor`; o estoque traz `modelo`, `cores`/`condicoes`, `nao_tem` (lista das cores pedidas que não existem), `baterias_por_cor`, `outras_opcoes` (era `outras`, meia-frase); a recomendação `sem_marca` traz `marca_nome`; a estimativa nova traz `tipo: "estimado"`, `usado`, `troca_vira_desconto` (loja que não mostra o valor) e é reconhecida pelo `tipo` no `preco_pedido` e na `repeticao`. Instruções do estoque: duas opções "em frase corrida" (o `test_sem_ordem_de_forma` proíbe "numa frase"), três ou mais em lista. A Qualidade (`valor_liberado_nao_dito`) lê o `preco_pix` e mantém o `texto_pronto` só para conversas antigas |
| 2026-12-19 | Onda 3 (EQ-506): também `turno/pedidos_preco.py` (as notas do pedido de preço mandavam "envie o texto_pronto"); o prompt cresceu ~730 caracteres (os campos novos descritos), com folga própria `EXTRA_065_PRODUTO_*` em `test_prompt_metodo.py`; caso novo do eval `preco_escrito_pela_ia_t3` (crítico); a conversa modelo 4 perdeu a pré-análise inteira. A observação "pré-avaliação" da ficha (`acordo.py`/`proposta.py`/`pedido_erp.py`) continua: é a ficha, fora do escopo |
| 2026-12-19 | Revisão do PR #503 (rodada 1): a `frase_reserva` é tirada do que vai à IA e achada pela saída em qualquer nível do resultado (a da estimativa vem dentro de `estimativa_troca`); os números do perfil da loja (endereço, CEP) contam como origem |
