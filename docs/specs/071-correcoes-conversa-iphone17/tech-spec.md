# Tech-spec 071 — Escolha mantida, usado só com o que o cliente disse e sem chamada repetida

- **Status:** aprovado em 2026-12-21 · implementada em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-544](https://otochpower.atlassian.net/browse/EQ-544)), uma onda
- **Branch:** `task/071-correcoes-conversa-iphone17`

## Resumo da solução
São quatro correções no agente, independentes entre si e com arquivos separados, mais um caso novo no eval:
1. **Seminovo.** `consultar_estoque` com uma condição que não existe deixa de apagar a escolha. A ficha volta a ser a de antes da consulta; só o modelo pedido entra quando a ficha ainda não tem modelo (`estoque.py`).
2. **Estado do usado.** `registrar_usado` só grava a parte do usado que o cliente citou ou respondeu. A prova vem de funções puras no domínio (`evidencia.py`), e o que não tem prova sai do registro com um aviso à IA (`usado.py`).
3. **Nota de pergunta sem resposta.** O gancho `repeticao.antes` tira das notas o assunto que a ficha já tem: troca, data e forma de pagamento.
4. **Chamada repetida.** `_Turno._executar` não roda de novo uma chamada igual a outra do turno (mesmo nome e mesma entrada) quando a ficha não mudou desde ela e a 1ª não deu erro. A IA recebe um resultado fixo, e o rastro marca `repetida: true`.
5. **Eval.** Um caso de próximo turno com o "pode ser em 3x, mas tenho um iphone 13 pra dar de troca".

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `ParteUsado` (enum) e `partes_citadas(texto)`; `afirma_sem_avarias(fala)` | `backend/app/domain/evidencia.py` |
| application (agente) | Ferramentas: estoque (T1) e usado (T2); gancho de notas (T3); laço do turno (T4) | `ferramentas/estoque.py`, `ferramentas/usado.py`, `turno/repeticao.py`, `processar_conversa.py` |
| agente / eval | Um caso novo de próximo turno | `backend/evals/passo/casos/` |

Nada no frontend, no banco ou na API.

## Contratos
Cada tarefa usa só o que ela mesma cria; nada é compartilhado entre elas.
```python
# T2 — backend/app/domain/evidencia.py
class ParteUsado(StrEnum):
    TELA = "tela"; TRASEIRA = "traseira"; CARCACA = "carcaca"
    BATERIA = "bateria"; CAMERA = "camera"; PECA = "peca"

def partes_citadas(texto: str) -> frozenset[ParteUsado]:
    """Partes do usado que o texto cita (sem acento e sem caixa): "tela", "frente"/"display"
    -> TELA; "traseira", "vidro de tras", "atras" -> TRASEIRA; "carcaca", "lateral", "arranh",
    "amassad", "marca de uso" -> CARCACA; "bateria", "\\d{2,3} ?%", "saude" -> BATERIA;
    "camera" -> CAMERA; "peca", "trocad", "original" -> PECA."""

def afirma_sem_avarias(fala: str) -> bool:
    """Fala genérica de aparelho sem nada: "perfeito", "sem nada", "tudo ok", "intacto",
    "zerado", "impecavel", "nenhum (risco|arranhao|defeito)". Negação ("nao ta perfeito") -> False."""
```
- **Resultado de `registrar_usado` com partes sem prova (T2):** grava as partes provadas e devolve, além do de hoje, `"nao_registrado": ["tela", ...]` com `"mensagem": "O cliente não falou de <partes>: isso não foi gravado. Não diga nada sobre essas partes: perguntar delas é do objetivo do turno."` (sem "pergunte": a invariante da spec 052, `test_sem_ordem_de_forma.py`, proíbe ordem de forma no texto das ferramentas). Sem nenhuma parte provada e nada mais de novo, o resultado continua `status: ok`, com `nao_registrado`. Não é erro, para não contar como ferramenta falhada.
- **Prova de uma parte (T2):** a parte vale se uma destas condições for verdadeira:
  - `partes_citadas(ctx.fala_do_cliente)` contém a parte;
  - `partes_citadas` da frase com "?" de `estado.ultima_resposta_ia` contém a parte, ou seja, a IA perguntou daquela parte;
  - para tela, traseira e carcaça com o valor "sem danos" (`False`), `afirma_sem_avarias(ctx.fala_do_cliente)`.

  Com `ctx.fala_do_cliente is None`, tudo vale, como em `_exigir_que_o_cliente_disse_que_tem_troca`. `modelo`, `capacidade` e `outros_defeitos` ficam como hoje.
- **Resultado da chamada repetida (T4):** `{"status": "repetida", "mensagem": "Esta chamada já foi feita neste turno com os mesmos dados e o resultado está acima. Não chame de novo: responda ao cliente.", "objetivo": <texto_do_objetivo>}`.
  - Não é erro.
  - No rastro, o item de `ferramentas` ganha `"repetida": true`, com a mesma saída.
  - Não gera evento `ferramenta_erro`.
- **Chave da repetição (T4):** `(nome, json.dumps(entrada, sort_keys=True))`. Ao executar sem erro, o turno guarda a chave junto com o `self._estado` de depois da chamada. Uma chamada nova com a mesma chave só é bloqueada se `self._estado` for igual ao guardado.

## Dados e migrations
Nenhuma. O rastro ganha a chave opcional `repetida` em `ferramentas[]`. O JSONB e o schema do painel já aceitam chave a mais: o `FerramentaRastroSchema` ignora o que não conhece, e o operário confere isso. O campo não aparece no painel nesta spec.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Seminovo inexistente mantém 256GB, preto e o aparelho confirmado (caso de 2026-12-21) | `tests/unit/application/agente/test_estoque_condicao_inexistente.py::test_seminovo_que_nao_existe_mantem_a_escolha_caso_2026_12_21` | unit |
| Com só a capacidade escolhida, ela fica | `...test_estoque_condicao_inexistente.py::test_seminovo_que_nao_existe_mantem_so_a_capacidade_escolhida` | unit |
| Trocar de fato de escolha continua gravando a nova | `...test_estoque_condicao_inexistente.py::test_condicao_que_existe_e_o_cliente_escolhe_grava_a_nova_escolha` | unit |
| "já disse preto" + tela sem danos → não grava (caso de 2026-12-21) | `tests/unit/application/agente/test_usado_com_prova.py::test_tela_inventada_nao_grava` | unit |
| Fala cita a parte / respondeu à pergunta dela → grava | `...test_usado_com_prova.py::test_bateria_citada_grava`, `::test_resposta_a_pergunta_da_tela_grava` | unit |
| "perfeito, sem nada" → tela, traseira e carcaça sim; bateria não | `...test_usado_com_prova.py::test_perfeito_vale_para_tres_partes_e_nao_bateria` | unit |
| Partes de `partes_citadas` / `afirma_sem_avarias` | `tests/unit/domain/test_evidencia_usado.py` | unit |
| Troca na ficha + "256 tbm" → sem a nota da troca (caso de 2026-12-21) | `tests/unit/agente/turno/test_repeticao_ficha.py::test_troca_na_ficha_sem_nota` | unit |
| Troca fora da ficha → nota sai como hoje | `...test_repeticao_ficha.py::test_troca_fora_da_ficha_com_nota` | unit |
| `registrar_usado` 4x iguais → só a 1ª roda; rastro marca (caso de 2026-12-21) | `tests/unit/application/agente/test_chamada_repetida.py::test_caso_2026_12_21_registrar_usado_quatro_vezes_executa_uma` | unit |
| Igual mas com a ficha mudada → roda | `...test_chamada_repetida.py::test_estado_mudou_entre_as_duas_executa_de_novo` | unit |
| 1ª com erro → a 2ª roda | `...test_chamada_repetida.py::test_primeira_com_erro_a_segunda_igual_executa` | unit |
| Caso "pode ser em 3x" no eval; eval fake verde | `backend/evals/passo/casos/pagamento_3x_com_troca_t8.json` + `python -m evals.passo --modo fake` | eval fake |
| Teste do dono no simulador | manual (local) | — |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Condição que não existe não apaga a escolha | 1 | — | `backend/app/application/agente/ferramentas/estoque.py`, `backend/tests/unit/application/agente/test_estoque_condicao_inexistente.py` | [EQ-545](https://otochpower.atlassian.net/browse/EQ-545) |
| T2 | Estado do usado só com o que o cliente disse | 1 | — | `backend/app/domain/evidencia.py`, `backend/app/application/agente/ferramentas/usado.py`, `backend/tests/unit/domain/test_evidencia_usado.py`, `backend/tests/unit/application/agente/test_usado_com_prova.py`; testes existentes do usado que gravam parte sem prova (só ajustar a fala do cliente, sem mudar o que provam) | [EQ-546](https://otochpower.atlassian.net/browse/EQ-546) |
| T3 | Nota de pergunta sem resposta só quando falta na ficha | 1 | — | `backend/app/application/agente/turno/repeticao.py`, `backend/tests/unit/agente/turno/test_repeticao_ficha.py` | [EQ-547](https://otochpower.atlassian.net/browse/EQ-547) |
| T4 | Chamada repetida no turno não roda de novo | 1 | — | `backend/app/application/agente/processar_conversa.py`, `backend/app/application/agente/turno/rastro.py` (se precisar repassar `repetida`), `backend/tests/unit/application/agente/test_chamada_repetida.py` | [EQ-548](https://otochpower.atlassian.net/browse/EQ-548) |
| T5 | Caso do eval: "pode ser em 3x" com troca | 1 | — | `backend/evals/passo/casos/pagamento_3x_com_troca_t8.json` (e o `roteiro_fake` dele, dentro do próprio caso) | [EQ-549](https://otochpower.atlassian.net/browse/EQ-549) |

**Arquivos compartilhados e dono por onda:** nenhum (`pyproject.toml`, migrations, `openapi.json` e cliente TS não mudam).

**Testes do eval fake:** T2 e T4 podem mudar o resultado de algum roteiro fake que grave uma parte do usado sem prova ou repita uma chamada. Quem quebrar ajusta o próprio teste. Se o ajuste for num arquivo de outra tarefa, avisa o orquestrador, que acerta na integração.

## Riscos e decisões
- **Palavras de menos em `partes_citadas`** → uma fala legítima não grava, e a IA pergunta de novo uma parte já respondida. Mitigação: a resposta à pergunta da IA sempre vale, e o caso comum é esse. Termos novos entram quando aparecerem nas conversas reais (qualidade da IA).
- **"Sem prova" só como aviso, não como erro** — motivo: um erro conta como ferramenta falhada no rastro e na qualidade. Aqui é a mesma recusa de negócio de "não presuma a troca", mas parcial: grava o resto.
- **A repetição compara o estado inteiro** — motivo: o `EstadoAtendimento` é imutável e comparável (`res.estado != self._estado` já é usado em `_executar`). Se qualquer coisa mudou entre as chamadas, a 2ª roda; isso cobre o "consultar o preço de novo depois de registrar o 3x".
- **Seminovo: devolver a ficha de antes da consulta** em vez de apagar campos — motivo: a resposta "Não há seminovo" já sai na etapa `capacidades` com `aviso_condicao`. Nada do que o cliente escolheu muda numa consulta que não achou nada; com a ficha sem modelo, o modelo pedido entra (revisão 1 do PR #509).
- **Hash dos casos do eval:** T5 só cria um caso novo e não muda os outros. Nenhum caso existente muda de hash.
- **A nota da troca com a troca já registrada também afeta a `sem_preferencia`?** Não: `_marcar_sem_preferencia` só olha capacidade, condição e cor, e T3 só filtra as notas de troca, data e pagamento.

## Fora do escopo técnico
- Mostrar `repetida` no painel do rastro.
- Corrigir a classificação de "qual a capacidade dele?" (o usado) como pergunta de capacidade do aparelho desejado.
- Detectar no código o pagamento dito e não registrado.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
| 2026-12-21 | Implementação: a mensagem de `nao_registrado` sem "pergunte" (invariante da spec 052); `afirma_sem_avarias` aceita também "tudo certo", "sem trincado/risco/arranhão/defeito/marca/amassado/dano" e "defeito nenhum"; a traseira aceita "traseiro" ("vidro traseiro"); a descrição de `registrar_usado` no esquema não mudou (o resultado já avisa a IA); o caso do eval ficou com gravidade `desejavel` (não existe `importante`; mede sem bloquear); dois testes antigos que repetiam a mesma chamada passaram a variar a entrada |
| 2026-12-21 | Revisão 1 do PR #509: com `aviso_condicao` e a ficha sem modelo, o modelo provado entra (como na `main`); teste `test_seminovo_que_nao_existe_na_abertura_grava_o_modelo_pedido` |
