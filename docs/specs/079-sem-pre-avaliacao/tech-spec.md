# Tech-spec 079 — Sem o aviso de pré-avaliação

- **Status:** aprovado em 2026-12-23 (pedido direto do dono)
- **PRD:** [prd.md](prd.md) · **Jira:** [EQ-625](https://otochpower.atlassian.net/browse/EQ-625) · tarefa simples

## Solução
1. `acordo.py`: `ficha_confirmacao` e `mensagem_fechamento` sem `OBSERVACAO_PRE_AVALIACAO`.
2. `proposta.py`: sai `FRASE_OBRIGATORIA` e a chave `frase_obrigatoria`.
3. `pre_avaliacao.py` (novo): `sem_pre_avaliacao`, chamada por `texto_resposta.validar_saida` (correção `pre_avaliacao`). Só há dois tratamentos, para a frase nunca sair quebrada:
   - **cortar**, só quando a sobra é completa: frase que só traz o aviso, aviso entre parênteses, ou aviso no fim preso por uma ligação de lista fechada ("e", "mas", "lembrando que", travessão);
   - **trocar**, em todo o resto: a oração do aviso vira "o vendedor acompanha tudo com você", ou "a avaliação é feita na loja" quando a frase fala de peça trocada ou defeito.
   - "Pré-avaliação" que sobrar vira "estimativa". "O vendedor confirma o valor com você" fica (é o que `turno/valores.py` manda dizer). "O valor é confirmado na loja" só conta como aviso no fim de uma frase com `R$`.
   - O prompt não muda: já está no teto de tamanho e nunca mandou dizer o aviso.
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
| 2026-12-23 | Depois da 2ª rodada: em vez de recortar pedaços, o filtro corta só o que deixa a sobra completa e troca o resto por uma oração completa |
