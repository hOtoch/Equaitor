# PRD 069 — Só grava a escolha que o cliente fez

- **Status:** aprovado em 2026-12-20
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-520](https://otochpower.atlassian.net/browse/EQ-520)

## Pedido original
> Conversa: a IA registra escolhas que o cliente não fez (cor, condição, item, "tanto faz")

(Tarefa EQ-520, aberta a partir de uma conversa do dono no simulador local em 2026-12-19.)

## Problema
Na conversa de 2026-12-19, a IA recomendou o iPhone 16e 128GB lacrado e o iPhone 15 128GB seminovo. Três erros apareceram:

1. **Escolha que o cliente não fez.** O cliente perguntou "qual dos 2 é melhor para tirar foto?". A IA gravou na ficha modelo, cor, capacidade e condição que ele não disse, e confirmou os **dois** aparelhos, um depois do outro. A ficha ficou com o iPhone 15 seminovo preto, que ele nunca escolheu.
2. **Pergunta tratada como "tanto faz".** Na pergunta da cor, o cliente perguntou "quais tem disponível?". A IA gravou que a cor tanto faz, não respondeu e voltou à recomendação.
3. **16 x 16e.** Logo depois da recomendação do 16e, o cliente disse "pode ser o iphone 16 então". A IA gravou o iPhone 16, que custa R$ 4.899 e passa do orçamento de R$ 4 mil, sem conferir se ele quis dizer o 16e.

Hoje o código só confere a fala do cliente antes de gravar data, pagamento, parcelas, bandeira, entrada e troca. Modelo, cor, capacidade, condição, o aparelho confirmado e o "tanto faz" são gravados como a IA mandar.

## Objetivo
A ficha só recebe o aparelho e os detalhes que o cliente escolheu de fato. Quando não dá para saber o que ele escolheu, a IA pergunta.

## Quem usa
O cliente final no WhatsApp e no webchat. O vendedor e o dono da loja, que recebem a ficha e o resumo do pedido.

## Como deve funcionar
1. A IA tenta gravar um modelo, cor, capacidade ou condição, ou confirmar um aparelho.
2. O código confere se o cliente disse aquilo, por uma destas provas:
   - disse na mensagem dele;
   - já estava na ficha;
   - escolheu um aparelho que a IA ofereceu, e o detalhe vem desse aparelho;
   - a loja só tem uma opção daquele aparelho, e o detalhe vem dela.
3. O que tem prova é gravado. O que não tem fica de fora, e a IA recebe o aviso de que o cliente ainda não disse aquilo, para perguntar. É o mesmo jeito que o código já trata a data e o pagamento.
4. Uma pergunta do cliente ("qual é melhor?", "quais tem?") nunca vale como escolha nem como "tanto faz". A IA responde a pergunta e depois pergunta o que ele prefere.
5. Se o cliente cita um modelo parecido com um recomendado, mas diferente dele ("16" depois do "16e"), a IA pergunta qual dos dois ele quer, com os preços, antes de gravar.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| A IA recomendou o 16e 128GB lacrado e o 15 128GB seminovo. Cliente: "qual dos 2 é melhor para tirar foto?" | Nada é gravado nem confirmado. A IA responde sobre a câmera e pergunta qual ele prefere. |
| Mesma recomendação. Cliente: "pode ser o 16e" | Confirma o 16e 128GB lacrado: a capacidade e o lacrado vêm do aparelho oferecido. |
| O único 16e da loja é branco. Cliente: "pode ser o 16e" | Confirma o 16e branco e a IA avisa a cor ("o 16e que temos é o branco"). |
| Mesma recomendação. Cliente: "gostei do primeiro" ou "vou no mais barato" | Confirma o aparelho daquela posição (o primeiro da lista, ou o de menor preço). |
| Recomendação com o 16e. Cliente: "pode ser o iphone 16 então" | Nada é gravado. A IA pergunta se ele quer o 16e que ela mostrou (R$ 3.609) ou o iPhone 16 (R$ 4.899, acima do orçamento). |
| Cliente: "quero o iphone 16" sem recomendação antes, ou com o 16 entre os recomendados | Grava o iPhone 16 como hoje (não há outro parecido para confundir). |
| IA perguntou a cor. Cliente: "quais tem disponível?" | O "tanto faz" não é gravado. A IA lista as cores. |
| IA perguntou a cor. Cliente: "tanto faz" | O "tanto faz" é gravado, como hoje. |
| A IA manda gravar a cor "branco" e o cliente não falou de cor, nem escolheu um aparelho branco | A cor não é gravada. A IA recebe o aviso e pergunta a cor, se for a hora. |
| O cliente disse "256gb" dois turnos atrás e já está na ficha | Continua valendo (já estava na ficha). |

## Casos de borda
- O cliente cita dois aparelhos oferecidos sem escolher ("o 16e ou o 15, qual dura mais?") → é pergunta, nada é confirmado.
- O cliente diz "esse" ou "pode ser" e a IA tinha oferecido um aparelho só → vale como escolha (regra que já existe).
- O cliente diz "esse" e a IA tinha oferecido dois ou mais → não é escolha; a IA pergunta qual.
- Chamada de ferramenta fora de uma conversa (sem mensagem do cliente, como no eval e nos testes antigos) → grava como hoje, sem conferir.
- O cliente muda de ideia ("na verdade quero o 15") → a fala cita o modelo, então grava o novo.

## Fora do escopo
- Mudar o texto do prompt ou o jeito da IA escrever a recomendação.
- Entender a escolha com modelo de linguagem: a leitura continua por palavras, sem custo.
- Novos casos no eval de passo (o comportamento coberto aqui é do código e vira teste unitário).
- Escolha por apelido de cor ou por atributo solto ("o de bateria melhor", "o mais novo").

## Critérios de aceite
- [ ] **Dado** a recomendação do 16e e do 15 **quando** o cliente pergunta "qual dos 2 é melhor para tirar foto?" **então** a ficha não recebe modelo, cor, capacidade, condição nem aparelho confirmado.
- [ ] **Dado** a recomendação do 16e 128GB lacrado **quando** o cliente diz "pode ser o 16e" **então** o 16e 128GB lacrado é confirmado, com a cor do estoque, se for a única.
- [ ] **Dado** a recomendação **quando** o cliente diz "gostei do primeiro" ou "vou no mais barato" **então** o aparelho daquela posição é confirmado.
- [ ] **Dado** a recomendação do 16e **quando** o cliente diz "pode ser o iphone 16 então" **então** nada é gravado e a IA recebe a instrução de perguntar qual dos dois, com os dois preços.
- [ ] **Dado** a pergunta da cor **quando** o cliente responde "quais tem disponível?" **então** o "tanto faz" da cor não é gravado.
- [ ] **Dado** um valor que o cliente não disse, não estava na ficha e não vem do aparelho escolhido nem da opção única **quando** a IA manda gravar **então** o valor fica de fora e a IA recebe o aviso do que o cliente ainda não disse.
- [ ] **Dado** a conversa real de 2026-12-19 (anonimizada) **quando** os turnos são refeitos com as chamadas de ferramenta reais da IA **então** a ficha nunca fica com o iPhone 15 preto nem com o iPhone 16, e só confirma o 16e quando o cliente diz "pode ser o iphone 16e".

## Questões em aberto
- Que palavras de posição entram ("primeiro", "segundo", "último", "mais barato", "mais em conta")? — suposição adotada: essas cinco; outras entram por caso real.
- O "parecido" vale para outros sufixos (16 x 16 Pro, 15 x 15 Plus)? — suposição adotada: sim, qualquer recomendado cujo nome começa com o modelo citado e tem algo a mais.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-20 | Rascunho inicial. Decisões do dono na entrevista: com cor única, confirma e avisa a cor; modelo parecido com o recomendado → pergunta qual dos dois; aceitar o aparelho oferecido vale para a capacidade e a condição dele. |
| 2026-12-20 | Implementada (EQ-520, PR em revisão) |
