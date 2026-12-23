# Tech-spec 079 — Sem o aviso de pré-avaliação

- **Status:** aprovado em 2026-12-23 (pedido direto do dono)
- **PRD:** [prd.md](prd.md) · **Jira:** [EQ-625](https://otochpower.atlassian.net/browse/EQ-625) · tarefa simples

## Solução
1. `acordo.py`: `ficha_confirmacao` e `mensagem_fechamento` sem `OBSERVACAO_PRE_AVALIACAO`.
2. `proposta.py`: sai `FRASE_OBRIGATORIA` e a chave `frase_obrigatoria`.
3. `pre_avaliacao.py` (novo): `sem_pre_avaliacao`, chamada por `texto_resposta.validar_saida` (correção `pre_avaliacao`). Tira só a oração do aviso, com a ligação que a prende ("mas", "lembrando que"). A palavra "pré-avaliação" que sobrar no meio de uma frase vira "estimativa".
   - Aviso forte: traz "final", "da troca" ou "aparelho em mãos". Aviso fraco ("o valor é confirmado na loja"): só conta na frase que também traz `R$`, porque sozinho pode ser a resposta sobre um item que o código não tem.
   - "O vendedor confirma o valor com você" fica (é o que `turno/valores.py` manda dizer).
   - "Como a tela já foi trocada, <aviso>" vira "Como a tela já foi trocada, a avaliação dele é feita na loja".
4. Eval: a checagem `frase_pre_avaliacao` vira `sem_pre_avaliacao` (mesmo reconhecedor do código). O histórico, o estado e as rubricas dos casos perdem o aviso, para a IA não imitá-lo.

## Critério → teste
| Critério | Teste |
|---|---|
| Oferta e ficha sem o aviso, e nada dele no que a IA recebe | `test_conversa_oferta.py::test_conversa_sem_o_aviso_de_pre_avaliacao` (conversa) |
| Fechamento sem o aviso | `test_mensagem_fechamento.py` |
| O aviso sai e o valor fica; motivos da loja ficam | `test_sem_pre_avaliacao.py` |
| O motivo da loja e a resposta "o vendedor confirma o valor" chegam ao cliente | `test_conversa_pre_avaliacao.py` (conversa) |
| Eval reprova o aviso | `test_checagens.py::test_sem_pre_avaliacao_*` |

## Limite conhecido
O filtro reconhece as redações vistas nas conversas e variações próximas. Uma redação bem diferente pode passar.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-23 | Filtro refeito depois da 1ª rodada da revisão do PR #517: tira a ligação junto, mantém o motivo da loja e as respostas legítimas |
