# Tech-spec 079 — Sem o aviso de pré-avaliação

- **Status:** aprovado em 2026-12-23 (pedido direto do dono)
- **PRD:** [prd.md](prd.md) · **Jira:** [EQ-625](https://otochpower.atlassian.net/browse/EQ-625) · tarefa simples

## Solução
1. `acordo.py`: `ficha_confirmacao` e `mensagem_fechamento` sem `OBSERVACAO_PRE_AVALIACAO`.
2. `proposta.py`: sai `FRASE_OBRIGATORIA` e a chave `frase_obrigatoria` (era ela que mandava a IA dizer o aviso na oferta).
3. Eval: a checagem `frase_pre_avaliacao` (exigia o aviso) vira `sem_pre_avaliacao` (reprova). O histórico, o estado e as rubricas dos casos perdem o aviso, para a IA não imitá-lo.

## Critério → teste
| Critério | Teste |
|---|---|
| Ficha sem o aviso, e nada dele no que a IA recebe | `test_conversa_oferta.py::test_conversa_sem_o_aviso_de_pre_avaliacao` (conversa) |
| Fechamento sem o aviso | `test_mensagem_fechamento.py` |
| Eval reprova o aviso | `test_checagens.py::test_sem_pre_avaliacao_*` |

## Limite conhecido
Se a IA escrever o aviso por conta própria, ele chega ao cliente (decisão do dono, 2026-12-23).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-23 | Tentativa de filtro na saída, reprovada em 3 rodadas da revisão do PR #517 (frases quebradas) |
| 2026-12-23 | O dono decidiu tirar o filtro: o PR fica só com os textos do sistema, a proposta e o eval |
