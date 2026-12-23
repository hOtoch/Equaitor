# PRD 080 — Pedido que não é celular vai para um atendente

- **Status:** aprovado em 2026-12-23
- **Jira:** [EQ-627](https://otochpower.atlassian.net/browse/EQ-627)

## Pedido original
> quero subir mais uma alteraçao, todo pedido do cliente que nao for um celular, tera que ser passado para um atendente

## Problema
Hoje a IA responde sozinha a quem pede algo que não é celular ("acessório o vendedor confirma na loja") e ninguém da loja fica sabendo. O pedido se perde. Isso vem de uma decisão de 2026-12-04, tomada porque a transferência tirava o cliente da IA e ele esfriava na fila. Esta spec muda a regra sem trazer o problema de volta: no meio de uma venda, o atendente é avisado e a IA continua.

## O que conta como "não é celular"
- **Outro produto:** iPad, MacBook, Apple Watch, AirPods, videogame.
- **Acessório:** capinha, película, carregador, cabo, fone.
- **Conserto e assistência:** troca de tela ou bateria, desbloqueio, orçamento de reparo.
- **Só quer vender o usado,** sem querer outro aparelho.

## Como deve funcionar
| Situação | Resultado esperado |
|---|---|
| "vocês têm iPad?", sem compra de celular em andamento | A IA diz que vai passar para um atendente e a conversa é transferida. Não diz se tem nem o preço |
| "vocês consertam tela?" ou "compram iPhone usado?", sem compra em andamento | Igual: avisa e transfere |
| "quanto custa trocar a tela do iPhone 16?", "tem capinha pro iPhone 15?", sem compra em andamento | Transfere: o modelo citado no pedido não é compra |
| "tem capinha pra ele?", com um iPhone já em negociação | O atendente é avisado no WhatsApp com o pedido; a IA diz que um atendente vai responder sobre isso e segue a venda do iPhone |
| O cliente repete o mesmo pedido na mesma venda | A IA lembra que o atendente já foi avisado; não sai outro aviso |
| "quero um iPhone 15 e uma capinha", na mesma mensagem | Conta como compra em andamento: avisa e segue |
| Pede de novo depois que a IA reassumiu porque o atendente não respondeu | Só avisa de novo; a conversa segue com a IA |
| "tem Samsung?" ou outro celular que a loja não tem | Nada muda: é celular, a IA oferece o que há |
| "tenho um iPhone 13 pra dar na troca" | Nada muda: é troca |
| Pede capinha de brinde | Nada muda: a IA anota para o fechamento |

O aviso ao atendente traz o que o cliente escreveu ("Pedido fora de celular: «vocês têm iPad?»").

## Fora do escopo
- Responder preço ou estoque do que não é celular.
- Mudar a fila, o sorteio de vendedores ou o prazo em que a IA reassume.
- A abertura: sem o nome do cliente, a IA ainda se apresenta e pergunta o nome antes; a transferência sai na resposta seguinte.

## Critérios de aceite
- [ ] Sem compra em andamento, o pedido fora de celular transfere a conversa e o cliente é avisado
- [ ] Com compra em andamento, o atendente é avisado uma vez por pedido, e a IA segue a venda
- [ ] O aviso leva a fala do cliente
- [ ] Celular de outra marca, troca e brinde continuam como hoje
- [ ] O eval de passo cobre iPad, conserto, venda do usado e capinha no meio da venda
