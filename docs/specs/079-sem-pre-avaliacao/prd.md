# PRD 079 — Sem o aviso de pré-avaliação

- **Status:** aprovado em 2026-12-23 (pedido direto do dono, sem entrevista)
- **Jira:** [EQ-625](https://otochpower.atlassian.net/browse/EQ-625)

## Pedido original
> quero apenas que voc remova essas frases de "esta é uma pré-avaliação. O valor final é confirmado na loja com o aparelho em mãos." de toda resposta da IA

## Problema
O aviso saía na ficha de confirmação e na mensagem de fechamento (escrito pelo código) e, às vezes, na oferta (escrito pela IA, porque o resultado da proposta trazia uma `frase_obrigatoria`).

## Como deve funcionar
| Situação | Resultado esperado |
|---|---|
| Ficha de confirmação e mensagem de fechamento | Saem sem o aviso |
| Resultado da proposta que a IA recebe | Não traz mais a frase |
| A IA escreve o aviso por conta própria, com o valor na mesma frase | O aviso sai; o valor e a pergunta ficam |
| A IA escreve uma frase só com o aviso | A frase é apagada |
| Troca que só pode ser avaliada na loja (peça trocada, outro defeito) | O motivo continua sendo dito: não é o aviso |

## Fora do escopo
- A observação do orçamento enviado ao ERP ("Pré-avaliação, valor final confirmado na loja."): é para a loja, não para o cliente.
- A regra de negócio: a loja continua podendo rever o valor com o aparelho em mãos.

## Critérios de aceite
- [ ] Nenhuma mensagem da conversa (oferta, ficha, fechamento, estimativa da troca) traz o aviso
- [ ] Nada do que a IA recebe manda dizê-lo
- [ ] O eval de passo reprova o aviso, em vez de exigi-lo
