# PRD 078 — Quando a loja só tem uma capacidade

- **Status:** aprovado em 2026-12-22
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-604](https://otochpower.atlassian.net/browse/EQ-604) e [EQ-607](https://otochpower.atlassian.net/browse/EQ-607)

## Pedido original
> Capacidade única

Escolha do dono (2026-12-22) entre as tarefas que sobraram da revisão da spec 076 ("sim" do cliente).

## Problema
A spec 076 ensinou o sistema a aceitar "serve" quando a IA diz "só temos 256GB, essa capacidade serve?". Sobraram quatro falhas:
- **O "serve" ainda se perde em frases comuns da IA.** O sistema relê o texto que a IA escreveu para descobrir o que ela ofereceu, e só reconhece uma lista de palavras. "Infelizmente só temos o de 256GB" e "Por enquanto só temos 256GB" ficam de fora: a capacidade não é gravada, e a IA pode perguntar de novo.
- **A pergunta certa só vale por um turno.** Se o cliente não responde, o turno seguinte volta para "qual capacidade você prefere?", com a data da compra como assunto alternativo. Foi essa mistura que gerou a frase reclamada em 2026-12-22 ("essa capacidade atende ou prefere que eu veja para quando você precisa dele?").
- **Recusar não leva a lugar nenhum.** Quem responde "não, queria o de 512" ouve de novo sobre a capacidade.
- **"Só temos a de 256GB" pode ser mentira.** O sistema conta as capacidades depois de tirar o que passa do orçamento e a cor recusada. O de 512GB pode existir.

## Objetivo
Com uma capacidade só, a IA pergunta uma vez se ela serve, entende a resposta e segue. E nunca diz que a loja não tem o que ela tem.

## Quem usa
O cliente final, no WhatsApp e no chat web.

## Como deve funcionar
1. O cliente pede um modelo, e só uma capacidade pode ser oferecida.
2. A IA diz qual é e pergunta se serve.
3. **"Serve":** a capacidade entra na ficha, qualquer que tenha sido a frase da IA.
4. **"Não, queria o de 512":** a IA oferece o aparelho mais próximo que tenha 512GB.
5. **Outro assunto** ("quanto custa?"): a IA responde. Quando voltar ao assunto, a pergunta ainda é se aquela capacidade serve.

## Regras de negócio (com exemplos)
1. **O sistema guarda o que mandou perguntar.** Quando o objetivo do turno é "essa capacidade serve?", ele guarda o modelo e a capacidade, em vez de depender da frase da IA.

| A IA escreveu | O cliente | Resultado |
|---|---|---|
| "Infelizmente só temos o de 256GB. Essa capacidade serve?" | "serve" | 256GB na ficha |
| "Por enquanto só temos 256GB. Serve pra você?" | "blz" | 256GB na ficha |
| "Encontrei o iPhone 16 de 256GB aqui. Te atende?" | "atende sim" | 256GB na ficha |
| "O de 256GB sai por R$ 5.430,00. Tem aparelho para dar na troca?" | "sim" | Não grava: a pergunta era sobre a troca |
| "Só temos o de 256GB. Serve, ou quer ver outro modelo?" | "sim" | Não grava: não dá para saber a qual das duas ele respondeu |
| "O de 512GB só existe no Pro. Serve?" | "sim" | Não grava 512GB no modelo pedido |

2. **A pergunta continua valendo** nos turnos seguintes, sem a data como alternativa, até o cliente responder, mudar de modelo ou o estoque mudar.
3. **Recusa.** Decisão do dono (2026-12-22): a IA oferece o aparelho mais próximo que tenha a capacidade pedida, da mesma marca primeiro (ex.: iPhone 17 Pro de 512GB). Sem nenhum, ela diz que não tem e pergunta se ele aceita outra capacidade. Se ele só disser "não", sem citar capacidade, a IA pergunta qual capacidade ele procura.
4. **O que ficou de fora é dito.** Decisão do dono (2026-12-22): quando outra capacidade existe, mas não foi oferecida por causa do pedido do cliente, a IA cita as duas, sem o preço da que ficou de fora.

| Situação | A IA diz (com as palavras dela) |
|---|---|
| O de 512GB passa do orçamento | "No seu orçamento cabe o de 256GB; o de 512GB passa do valor. Serve o de 256GB?" |
| O de 512GB só existe em rosa, e ele recusou rosa | "Sem ser rosa, tenho o de 256GB; o de 512GB só tem em rosa. Serve o de 256GB?" |
| Não existe outra capacidade | "Desse modelo só temos o de 256GB. Serve?" |

## Casos de borda
- "Serve" depois de um turno em outro assunto: só grava se a última pergunta da IA foi sobre a capacidade.
- A IA tenta gravar outra capacidade (perguntou 256GB, mandou 512GB) → não grava.
- O cliente escreve a capacidade ("quero o de 256 então") → grava, como hoje.
- A única unidade foi vendida entre a pergunta e o "serve" → a consulta seguinte ao estoque avisa, como hoje.
- "Quanto custa?" com uma capacidade só → o preço sai pelas regras de hoje; a capacidade continua sem estar escolhida.
- O aparelho parecido também respeita o orçamento e as cores recusadas.

## Fora do escopo
- Nomes de cor fora do catálogo ("Azul intenso") na leitura da frase da IA: continua na EQ-604, que fica aberta só com esse ponto.
- "O preto" depois da oferta da cor mais barata (EQ-613).
- Eval real (pago).

## Critérios de aceite
- [ ] **Dado** que só há 256GB e a IA perguntou se serve, com qualquer das frases da regra 1, **quando** o cliente concorda **então** 256GB fica na ficha e a IA segue para o próximo assunto.
- [ ] **Dado** que a última pergunta da IA foi sobre outro assunto, ou tinha duas opções, **quando** o cliente responde "sim" **então** a capacidade não é gravada.
- [ ] **Dado** que o cliente respondeu "quanto custa?" **quando** o turno seguinte chega **então** o objetivo ainda é "essa capacidade serve?", sem a data como alternativa.
- [ ] **Dado** "não, queria o de 512" **quando** há um aparelho parecido de 512GB **então** a IA o oferece; sem nenhum, pergunta se ele aceita outra capacidade.
- [ ] **Dado** que o de 512GB passa do orçamento ou só existe na cor recusada **então** a IA recebe o motivo e a capacidade que ficou de fora, e nunca a ordem de dizer que a loja "só tem" a de 256GB.
- [ ] **Teste do dono:** no simulador, peça o iPhone 17 de 512GB. Responda "quanto custa?": a IA pode perguntar antes quando você pensa em comprar (regra de preço de hoje) e depois volta a perguntar se os 256GB servem. Responda "serve": a ficha mostra 256GB. Em outra conversa, responda "não, queria o de 512".

## Questões em aberto
- "Parecido" segue a mesma regra de quando a loja não tem o modelo (mesma marca primeiro, spec 073) — suposição adotada.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
| 2026-12-22 | Teste do dono: a data da compra pode vir antes do preço, como hoje |
