# Tech-spec 070 — A IA vê só o estado do turno atual

- **Status:** aprovado em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-483)
- **Branch:** `task/070-estado-so-do-turno`

## Resumo da solução
**Hoje.** `_Turno._conversar` (`processar_conversa.py`) monta a mensagem de estado uma vez por turno e a grava na transcrição. A gravação vai em `acrescentar([usuario, *antes_do_llm, estado_msg])`.

**O que muda:**
- **Estado fora da transcrição.** A mensagem de estado deixa de ir para a transcrição. Ela é montada **uma vez, no início do turno** (como hoje) e vai **só na 1ª chamada do turno** (e na reescrita), **logo depois das mensagens que o turno gravou antes do LLM** (linha do dia, fala, abertura): `historico[:k] + [estado] + historico[k:]`. Nas chamadas seguintes do turno, o envio é só o histórico. Assim a última chamada de um turno com ferramenta é exatamente o começo do turno seguinte, e o cache da OpenAI vale entre turnos. (Duas versões anteriores foram medidas e descartadas; ver Riscos.)
- **Linha do dia.** Uma mensagem `system` curta com a data ("Mensagens de 19/12 (sexta-feira)") é gravada na transcrição quando o dia do turno é diferente de `estado.dia_marcado`.
- **Estado no rastro.** O texto do estado de cada chamada vai para o rastro do turno (`chamadas_llm[].estado_lido`). O painel o mostra no cartão do turno.
- **Casos do eval.** Os casos do eval de passo perdem os estados antigos do histórico, para medir o comportamento novo.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | nada | — |
| application | estado montado uma vez por turno, logo depois da fala, só na 1ª chamada e na reescrita, sem gravar; linha do dia; `estado.dia_marcado`; `estado_lido` no detalhe de cada chamada e no rastro | `agente/processar_conversa.py`, `agente/estado.py`, `agente/prompt.py` (`linha_do_dia`), `agente/turno/rastro.py` |
| adapters | `estado_lido` no schema do rastro; docstring do `_fala_do_cliente_por_ultimo` (a regra não muda) | `adapters/inbound/http/schemas_rastro.py`, `adapters/outbound/llm/openai_adapter.py` |
| frontend | o estado lido em cada chamada, no cartão do turno do rastro (componente `Codigo` que já existe, recolhido) | `frontend/src/features/inbox/rastro.tsx` (+ `openapi.json`, `schema.d.ts`) |
| eval | casos de passo sem as mensagens `ESTADO DO ATENDIMENTO` no histórico | `backend/evals/passo/casos/*.json` |

## Contratos
```python
# agente/prompt.py
def linha_do_dia(dia: date) -> str:
    """'Mensagens de 19/12 (sexta-feira)'. Mesma lista de dias da semana do `mensagem_estado`."""

# agente/estado.py, EstadoAtendimento
dia_marcado: date | None = None   # o dia da última linha do dia gravada; para_dict/de_dict em ISO; estado antigo → None
```

**Rastro.** Cada item de `chamadas_llm` (o JSON de `turno/rastro.py::montar_dados`) ganha `"estado_lido": str | None`:
- é o texto exato da mensagem de estado enviada naquela chamada;
- é cortado pelo mesmo limite das ferramentas (`limite_saida_bytes`), mas continua texto: o corte termina com `[... cortado: N bytes]` (o formato de dicionário das ferramentas quebraria o `str` do schema);
- rastro antigo não tem a chave.

**API.** `ChamadaLLMRastroSchema.estado_lido: str | None = None`. Este é o contrato do painel: a T2 o usa sem depender da T1, porque o valor ausente vira `None`.

**Ordem das mensagens enviadas ao LLM**, a cada chamada:
```
[...transcrição gravada (sem estados novos; os antigos de conversas que já existiam ficam onde estão)...,
 <linha do dia, quando gravada neste turno>, usuario, <abertura, se houver>,
 ESTADO (só na 1ª chamada do turno e na reescrita),
 <chamadas e resultados de ferramenta deste turno>, <rascunho + nota da reescrita, só em memória>]
```
Depois do resultado de uma ferramenta, a última mensagem é o resultado, e a chamada vai sem estado (exceto a reescrita).

**Linha do dia.**
- Ela entra na transcrição imediatamente **antes** da fala do cliente quando `estado.dia_marcado != c._hoje()`. Depois disso, `dia_marcado = c._hoje()`.
- **Exceção:** quando a transcrição está vazia (1ª mensagem da conversa), a linha entra logo **depois** da fala. A API não garante `system` como 1ª mensagem. O adaptador da OpenAI já põe o `system` que segue a fala antes dela, então o efeito é o mesmo.
- O mesmo vale para os turnos que não chamam o LLM (`_resposta_direta`, que hoje grava `[usuario, resposta]`).
- O "dia" é o mesmo `c._hoje()` do "Hoje é" do estado.

**Cache.**
- **Anthropic.** O breakpoint incremental continua no último bloco da última mensagem `user` (`_marcar_cache_incremental`, sem mudança). Dentro do turno, o estado entra no cache como hoje.
- **OpenAI.** `_fala_do_cliente_por_ultimo` continua trocando `[usuario, system]` por `[system, usuario]` quando a fala não tem resultado de ferramenta; dentro do turno a ordem é a da `main`.
- **Entre turnos.** O estado do turno anterior não é gravado, então a parte do turno anterior que vinha depois dele (chamadas, resultados e resposta) é relida sem cache uma vez no turno seguinte. Em troca, nenhum estado velho é relido.

## Dados e migrations
- Nenhuma migration: `dia_marcado` vai no JSON do estado do atendimento. O estado antigo carrega `None`, e o próximo turno grava a linha do dia.
- A transcrição das conversas que já existem não é tocada (decisão do dono).
- O rastro cresce cerca de 2 KB por chamada ao LLM e é apagado em `RASTRO_DIAS`, como hoje.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Conversa nova de 3 turnos: um estado só, logo depois da fala; nenhum na transcrição | `tests/unit/application/agente/test_estado_so_do_turno.py` (estado após a fala) | unit |
| Ferramenta no meio do turno: a última mensagem é o resultado e a chamada vai sem estado; reescrita com estado | `test_estado_so_do_turno.py` (regressão do ciclo e estado só na 1ª chamada) | unit |
| A última chamada de um turno com ferramenta é o começo exato do envio do turno seguinte (cache entre turnos) | `test_estado_so_do_turno.py` (cache entre turnos, medição de 2026-12-21) | unit |
| Reescrita: o estado continua no mesmo lugar | `test_estado_so_do_turno.py` (reescrita) | unit |
| Linha do dia antes da 1ª fala de cada dia, uma por dia; 1ª mensagem da conversa com a linha depois da fala; resposta direta também marca | `test_estado_so_do_turno.py::test_linha_do_dia_*` e `tests/unit/agente/test_prompt.py::test_linha_do_dia` | unit |
| Conversa antiga: estados antigos ficam, nenhum novo, o atual logo depois da fala | `test_estado_so_do_turno.py::test_conversa_antiga_mantem_os_estados` | unit |
| Retomada e volta do vendedor continuam gravadas | `test_estado_so_do_turno.py::test_instrucoes_do_sistema_continuam` | unit |
| Anthropic e OpenAI: o prefixo gravado é o mesmo entre chamadas e o estado fica fora | `tests/unit/adapters/test_anthropic_adapter.py`, `tests/unit/adapters/test_openai_adapter.py` (HTTP simulado, ordem nova) | unit |
| O rastro guarda o estado de cada chamada, na ordem, fora da transcrição | `test_estado_so_do_turno.py::test_rastro_com_o_estado_lido` e `tests/unit/agente/turno/test_rastro.py::test_estado_lido_truncado` | unit |
| A API e o painel mostram o estado lido | `tests/integration/test_rastro_api.py::test_estado_lido` e `frontend/src/features/inbox/rastro.test.tsx` ("mostra o estado que a IA leu") | unit / componente |
| Casos do eval sem estados antigos; eval fake verde | `tests/unit/evals/passo/test_casos_sem_estado.py` e `python -m evals.passo --modo fake` | unit / eval fake |
| Rodada paga antes do merge (fumaça na `main` e na branch, tokens e custo) | manual, na avaliação local (ver Riscos) | eval real (com OK) |
| O dono testa no simulador | manual | — |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Estado montado a cada chamada, fora da transcrição, linha do dia e estado no rastro | 1 | — | `backend/app/application/agente/processar_conversa.py`, `agente/estado.py`, `agente/prompt.py`, `agente/turno/rastro.py`, `adapters/outbound/llm/openai_adapter.py` (só docstring), `tests/unit/application/agente/test_estado_so_do_turno.py` (novo), `tests/unit/agente/test_prompt.py`, `tests/unit/agente/turno/test_rastro.py`, `tests/unit/adapters/test_anthropic_adapter.py`, `tests/unit/adapters/test_openai_adapter.py`; os testes de turno que hoje esperam o estado na transcrição | [EQ-537](https://otochpower.atlassian.net/browse/EQ-537) |
| T2 | Estado lido no rastro do painel | 1 | — (contrato acima) | `backend/app/adapters/inbound/http/schemas_rastro.py`, `frontend/src/lib/api/openapi.json`, `frontend/src/lib/api/schema.d.ts`, `frontend/src/features/inbox/rastro.tsx`, `frontend/src/features/inbox/fixtures.ts`, `rastro.test.tsx`, `backend/tests/integration/test_rastro_api.py` | [EQ-538](https://otochpower.atlassian.net/browse/EQ-538) |
| T3 | Casos do eval de passo sem os estados antigos | 2 | T1 | `backend/evals/passo/casos/*.json`, `backend/tests/unit/evals/passo/test_casos_sem_estado.py`; o `roteiro_fake.py` e testes do eval se a T1 deixar algo para acertar | [EQ-539](https://otochpower.atlassian.net/browse/EQ-539) |

**Arquivos compartilhados e dono por onda:**
- `pyproject.toml`/`uv.lock`: ninguém.
- migrations: ninguém.
- `openapi.json` e o cliente TS: T2.

## Riscos e decisões
- **Estado no fim causou ciclo de ferramentas (1ª versão, corrigida).** Com o estado como última mensagem, depois de cada resultado de ferramenta, o modelo da OpenAI (gpt-6-luna) lia o estado como instrução nova e chamava a ferramenta de novo. Na fumaça real, a conversa `preco_tres_vezes` fez 81 chamadas contra 18 da `main` (`consultar_preco` 10 vezes seguidas num turno), e a fumaça custou o dobro (US$ 0,082 contra US$ 0,040), mesmo com as 5 conversas aprovadas. Os testes com o FakeLLM não pegam isso. Decisão do dono (2026-12-21): o estado volta para logo depois da fala, montado uma vez por turno. Um teste de regressão garante que, depois do resultado de uma ferramenta, a última mensagem enviada é o resultado.
- **Custo entre turnos.** A rodada paga antes do merge mede.
  - Na avaliação local, o orquestrador roda a fumaça real nas duas versões, depois de mostrar a estimativa e ter o OK do dono:
    - `main`, numa worktree: `uv run python -m evals.passo --modo real --casos abertura_sem_nome_t1 --repeticoes 1 --teto-us 1.00 --confirmo-custo --saida DIR`;
    - a branch: o mesmo comando.
  - O caso da abertura sem nome não chama o LLM do agente, então a rodada é praticamente só a fumaça.
  - O `scripts/custos.py --relatorios` compara tokens de entrada, cache lido e escrito e custo por conversa. As conversas reais variam de tamanho, por isso a comparação é por turno.
- **Estado em todas as chamadas quebrou o cache (2ª versão, corrigida).** O cache da OpenAI só reaproveita a partir do fim de um envio anterior, não de um ponto no meio. Com o estado do turno N no meio de todos os envios do turno N, nenhum envio anterior era o começo do turno N+1: na 1ª chamada de cada turno a OpenAI só descontou o prompt fixo (14.280 tokens), mesmo com 81% do começo igual. Fumaça: US$ 0,051 no agente contra US$ 0,035 da `main`. Decisão do dono: o estado vai só na 1ª chamada do turno (e na reescrita, cujo envio não vira começo de nada). Medido: o cache volta a valer em todo turno (200 a 700 tokens sem desconto por chamada) e a fumaça custou US$ 0,032 no agente (9% abaixo da `main`), 5/5 aprovadas.
- **Resposta final depois de ferramentas sem o estado.** A IA escreve com o objetivo que vem no resultado das ferramentas, mas sem os lembretes, as notas do turno, a saudação e o aviso de desconto liberado daquele envio. A fumaça aprovou as 5 conversas; o dono confere no simulador.
- **Estado montado uma vez por turno.** O objetivo novo depois de cada ferramenta chega pelo resultado dela (chave `objetivo`, spec 052), e o verificador do fim usa o objetivo em vigor, como hoje. A saudação continua `None` quando a abertura foi enviada.
- **Conversas que já existiam.** Os estados antigos ficam no meio do histórico e o atual vai logo depois da fala. Não é preciso detectar o formato. O prefixo cacheado delas não muda, porque nada é removido.
- **Linha do dia depois da 1ª fala.** Evita mandar `system` como 1ª mensagem à API. Hoje isso só pode acontecer na retomada de uma conversa vazia, e não está garantido pela API.
- **Casos do eval sem estados antigos (T3).** Hoje 39 dos 68 casos têm estados gravados no histórico, porque foram montados de conversas antigas. Sem eles, o eval mede o comportamento das conversas novas.
  - Só saem as mensagens `system` que começam com "ESTADO DO ATENDIMENTO". A retomada e a volta do vendedor ficam.
  - As checagens já leem o objetivo do resultado das ferramentas (`checagens_turno.py`), não do estado.
- **Hash dos casos do eval.** O `hash_do_caso` inclui o histórico, então os 39 casos limpos mudam de hash; decisões de curadoria já gravadas para eles na tela "Eval da IA" voltam a `pendente_mudou` (o `curadoria.json` ainda não existe no repositório).
- **O follow-up, o Raio-X e o `evals/conversa.py` leem a transcrição, mas não o estado.** O follow-up lê só as falas. O Raio-X lê só as ferramentas. Nada muda neles.

## Fora do escopo técnico
- Compactar ou resumir conversas longas.
- Apagar os estados das transcrições que já existem.
- Mudar o texto de `mensagem_estado`, o prefixo cacheado ou os breakpoints do cache.
- Escolher o esforço por turno (EQ-485).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
| 2026-12-21 | Medição paga: com o estado em todas as chamadas, o cache da OpenAI não valia entre turnos. Decisão do dono: estado só na 1ª chamada do turno e na reescrita (2ª correção na EQ-537) |
| 2026-12-21 | Fumaça real: o estado no fim causou ciclo de ferramentas (81 chamadas contra 18). Decisão do dono: estado logo depois da fala, montado uma vez por turno, sem gravar (correção na EQ-537) |
| 2026-12-21 | Ajustes da onda 1: o elogio fica o do início do turno (EQ-537); o `estado_lido` cortado continua texto (correção na integração) |
