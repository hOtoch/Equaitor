# PRD 076 — O "sim" do cliente, do jeito que ele fala

- **Status:** aprovado em 2026-12-22
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-599](https://otochpower.atlassian.net/browse/EQ-599) (subtarefas EQ-600 a EQ-602)

## Pedido original
> por que nao aceitamos o serve como afirmaçao? estamos utilizando algum regex para verificar isso?
>
> vamos fazer essa tarefa, ja pode adicionar mais alguns casos de afirmaçao que nao estao na lista ainda.

## Problema
Conversa de 2026-12-22, no simulador:

> **IA:** Não, desse modelo só temos *256GB* no momento. Essa capacidade serve para o presente?
> **Cliente:** serve

A IA entendeu e mandou gravar 256GB, mas o código recusou:
- **A capacidade não entrou na ficha.** O código só grava o que o cliente escreve com todas as letras ("256"). Concordar com a pergunta não basta, nem com "sim".
- **A IA recebeu um aviso errado:** "o cliente não respondeu à pergunta da capacidade". "Serve" não está na lista de respostas dessa regra.

O sistema tem quatro listas de "sim", e elas discordam: "serve" e "fechado" valem numa e não valem em outra.

Na mesma conversa, a IA escreveu "Qual cor você prefere **para eu verificar as opções**?", depois de já ter verificado. O prompt manda sempre dar um motivo para a pergunta, e para a cor não existe um motivo natural.

## Objetivo
Quando a IA pergunta sobre uma opção só e o cliente concorda, do jeito dele, a escolha fica gravada e a conversa segue. Perguntas óbvias saem sem motivo inventado.

## Quem usa
O cliente final, no WhatsApp e no chat web. O vendedor recebe a ficha mais completa.

## Como deve funcionar
1. A IA pergunta sobre uma opção só: "só temos 256GB, serve?".
2. O cliente concorda: "serve", "fechado", "blz", "top".
3. A capacidade, a cor ou a condição perguntada entra na ficha, e a IA passa para o próximo assunto.
4. Se a pergunta tinha duas opções ("preto ou azul?"), um "sim" não escolhe nenhuma: a IA pergunta de novo.

## Regras de negócio (com exemplos)
1. **Uma lista só de "sim"** para todo o sistema. Decisão do dono (2026-12-22): entram os três grupos.

| Grupo | Exemplos |
|---|---|
| Já valiam em alguma lista | sim, ok, beleza, pode ser, isso, claro, certo, tenho |
| Concordância direta | serve, atende, fechado, fechou, tá bom, tá ótimo, perfeito, com certeza, pode sim, dá sim, combinado, positivo, essa mesma, esse mesmo, quero, quero sim, vou querer, por mim tudo bem, 👍 |
| Gíria e abreviação | ss, simm, blz, uhum, aham, bora, demorou, de boa, tranquilo, suave, show, tmj |
| Elogio curto | top, legal, massa, ótimo, maravilha, adorei |

2. **As respostas novas valem quando são a mensagem inteira** (com "então", "por favor", "obrigado" e parecidos em volta). "Top" vale; "top, mas tem outro?" não.

| Situação | Resultado esperado |
|---|---|
| "Só temos 256GB. Essa capacidade serve?" → "serve" | 256GB na ficha; nenhum aviso de "não respondeu" |
| "Não temos de 512GB, só de 256GB. Serve?" → "blz" | 256GB na ficha (o 512GB foi negado pela IA) |
| "Tenho o de 256GB preto. Pode ser?" → "fechado" | 256GB e preto na ficha |
| "Prefere preto ou azul?" → "sim" | Nenhuma cor gravada |
| "Qual cor você prefere?" → "ok" | Nenhuma cor gravada |
| "O de 256GB sai por R$ 5.984,05. Tem aparelho para dar na troca?" → "sim" | Não grava os 256GB: a pergunta era sobre a troca |
| "serve?" · "não serve" · "serve, mas queria outro" | Não é "sim" |

3. **Confirmação do pedido.** Decisão do dono (2026-12-22): todas as respostas da lista também confirmam a ficha final. Continuam **não** confirmando: pergunta, negação, pedido de desconto ou brinde e pedido de mudança.
4. **Elogio não é resposta sobre a troca.** "Você tem aparelho para dar na troca?" → "top" não registra que ele tem aparelho.
5. **Motivo da pergunta.** Nas perguntas de cor, capacidade e novo ou seminovo, a IA não precisa dizer por que pergunta. Nas outras (data, troca, pagamento, uso), continua como hoje.

## Casos de borda
- A IA tenta gravar um valor diferente do que perguntou (perguntou 256GB, mandou 128GB) → não grava.
- A resposta da IA cita a capacidade do aparelho usado do cliente ("seu iPhone 13 de 256GB") → não vira a capacidade do aparelho desejado.
- A resposta da IA tem duas perguntas → o "sim" não grava valor nenhum.
- "Sim, e quero o azul" → a cor vem do que ele escreveu, como hoje.

## Fora do escopo
- Tarefas da memória da pessoa (EQ-592 a EQ-598).
- Trocar a lista de palavras por uma leitura feita pela IA.
- "Sim" com dois ou mais aparelhos oferecidos: a IA continua perguntando qual.
- Eval real (pago).

## Critérios de aceite
- [ ] **Dado** que a IA disse "só temos 256GB, essa capacidade serve?" **quando** o cliente responde "serve" **então** 256GB fica na ficha e o turno não traz a nota "não respondeu à pergunta da capacidade".
- [ ] **Dado** qualquer resposta dos três grupos novos **quando** ela é a mensagem inteira **então** vale como "sim" em todas as regras (menos o elogio na troca).
- [ ] **Dado** uma pergunta com duas opções, uma pergunta aberta ou uma pergunta sobre outro assunto **quando** o cliente responde "sim" **então** nada é gravado.
- [ ] **Dado** pergunta, negação ou ressalva com uma palavra da lista ("serve?", "não serve", "top, mas...") **então** não vale como "sim".
- [ ] **Dado** a ficha final na tela **quando** o cliente responde com qualquer item da lista **então** o pedido é confirmado; pedido de desconto, mudança ou pergunta não confirma.
- [ ] **Dado** o objetivo "cor", "capacidade" ou "condição" **então** a instrução do turno não pede o motivo; em "data", continua pedindo.
- [ ] **Teste do dono:** no simulador, repita a conversa do presente. Depois do "serve", a ficha mostra 256GB, e a pergunta da cor sai sem "para eu verificar as opções".

## Questões em aberto
- Um elogio pode ser só um comentário — suposição adotada: vale como "sim" quando é a mensagem inteira, por decisão do dono.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
