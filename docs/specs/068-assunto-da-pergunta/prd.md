# PRD 068 — Assunto da pergunta sem falsos positivos

- **Status:** aprovado em 2026-12-20
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-525](https://otochpower.atlassian.net/browse/EQ-525) (a [EQ-524](https://otochpower.atlassian.net/browse/EQ-524) fechou sem código)

## Pedido original
> EQ-525 + EQ-524

(Duas tarefas `pos-revisao` da revisão do PR #505, spec 067. Na entrevista, sobre a EQ-524, o dono lembrou: "o nome já é perguntado de forma fixa no início da conversa".)

## Problema
A spec 067 deixou a IA escolher, entre o passo preferido e até 2 alternativas, o assunto da pergunta. Para conferir, o código lê de que assunto a pergunta trata por palavras-chave e pede que a IA reescreva quando o assunto está fora das opções. Alguns erros de leitura comuns fazem o código pedir reescrita sem motivo:
- "Como você vai usar o celular no **dia a dia**?" é lido como pergunta sobre a **data** (pela palavra "dia"), não sobre o uso. Além da reescrita à toa, o código deixa de marcar que o uso já foi perguntado.
- "Quer que eu te mande **de novo** as opções de cor?" é lido como pergunta sobre a **condição** do aparelho (novo ou seminovo).
- "Qual você prefere: o preto de **256GB** ou o azul?", com a cor como passo preferido, é lido como pergunta sobre a **capacidade**, porque o código pega um assunto só, e reescreve.
- Justificativas como "**pra que** eu já te passe o valor certo, qual capacidade?" contam como pergunta sobre o uso.

Cada reescrita custa uma chamada a mais ao modelo e atrasa a resposta, e o texto que sai pode ficar pior que o primeiro.

**EQ-524 (nome pendente contra o assunto adiado):** a abertura fixa da conversa (spec 056) já pergunta o nome quando o WhatsApp não traz um. Por isso, na prática o nome nunca fica pendente depois da abertura, e o caso descrito na EQ-524 não acontece nas conversas novas. A EQ-524 fecha sem mudança de código; esta spec só registra o porquê.

## Objetivo
O código só pede reescrita quando a pergunta da IA é mesmo sobre um assunto que ainda não é a hora. Uma pergunta que cita um assunto permitido passa.

## Quem usa
O cliente final no WhatsApp e no webchat, que recebe a resposta. O dono da loja vê menos reescritas no rastro do turno.

## Como deve funcionar
1. A IA escreve a resposta com uma pergunta.
2. O código lê todos os assuntos que a pergunta cita, não só o primeiro, e ignora expressões que não são assunto ("dia a dia", "de novo", "bom dia", "pra que" de justificativa).
3. Se pelo menos um dos assuntos citados é o preferido ou uma das alternativas, a pergunta passa.
4. Se todos os assuntos citados estão fora das opções (e nenhum deles foi trazido pelo próprio cliente), o código pede uma reescrita, como hoje.
5. A marca de "já perguntado" (uso, nome) e o "preferido volta na mensagem seguinte" seguem o assunto que a IA de fato escolheu: o preferido, se ele está entre os citados; senão, a primeira alternativa citada.
6. O eval de passo confere do mesmo jeito que o código, inclusive deixando passar o assunto que o cliente trouxe.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Preferido: capacidade; alternativas: uso e data. IA: "Como você vai usar o celular no dia a dia?" | Assunto lido: uso. Passa sem reescrita e marca o uso como perguntado. |
| Preferido: cor. IA: "Quer que eu te mande de novo as opções de cor?" | Assunto lido: cor. Passa. |
| Preferido: cor. IA: "Qual você prefere: o preto de 256GB ou o azul?" | Assuntos lidos: capacidade e cor. A cor é permitida, então passa. |
| Preferido: capacidade. IA: "Pra que eu já te passe o valor certo, qual capacidade você quer?" | Assunto lido: capacidade (o "pra que" de justificativa não conta). Passa. |
| Preferido: capacidade, sem preço dito. IA: "Tem aparelho pra dar na troca?" | Assunto lido: troca, fora das opções. Pede uma reescrita, como hoje. |
| Preferido: data; alternativa: capacidade. IA: "Qual capacidade e pra quando?" (uma pergunta, dois assuntos permitidos) | Passa. O assunto escolhido é a data (o preferido está entre os citados), então nada fica adiado. |
| Preferido: capacidade; alternativa: data. IA: "Pra quando você quer?" | Passa. O assunto escolhido é a data; a capacidade volta como preferida na mensagem seguinte (spec 067). |
| IA: "Posso te mandar a foto?" | Nenhum assunto reconhecido. Passa, como hoje. |

## Casos de borda
- A pergunta cita um assunto fora das opções que o próprio cliente trouxe ("e no cartão?" antes do preço) e nenhum outro assunto → passa, como hoje (no código e, agora, também no eval).
- A pergunta cita dois assuntos fora das opções → uma reescrita, com a nota citando o primeiro deles.
- Conversa que voltou do vendedor sem nome: a regra do nome no decisor continua como está (a EQ-524 fecha sem mudança; ver Problema).

## Fora do escopo
- Juntar duas perguntas numa resposta (a regra de uma pergunta só continua).
- Entender frases complexas com modelo de linguagem: a leitura continua por palavras, sem custo.
- As outras sugestões da EQ-526 (nomes públicos no domínio para o eval; limpar o preço quando o cliente troca de modelo).
- Mudar a abertura ou a regra do nome no decisor.

## Critérios de aceite
- [ ] **Dado** o preferido capacidade com a alternativa uso **quando** a IA pergunta "Como você vai usar o celular no dia a dia?" **então** não há reescrita e o uso fica marcado como perguntado.
- [ ] **Dado** o preferido cor **quando** a IA pergunta "Quer que eu te mande de novo as opções de cor?" ou "Qual você prefere: o preto de 256GB ou o azul?" **então** não há reescrita.
- [ ] **Dado** o preferido capacidade **quando** a IA justifica com "pra que eu já te passe o valor certo" e pergunta a capacidade **então** não há reescrita.
- [ ] **Dado** o preço ainda não dito **quando** a IA pergunta só sobre a troca **então** há uma reescrita (como hoje).
- [ ] **Dado** o preferido data e a alternativa capacidade **quando** a pergunta cita os dois **então** o assunto escolhido é a data e nada fica adiado.
- [ ] **Dado** o eval de passo **quando** o cliente trouxe o assunto da pergunta **então** a checagem `pergunta_no_conjunto` passa, igual ao código.
- [ ] **Dado** a EQ-524 **então** ela fecha no Jira com o motivo (o nome é perguntado na abertura), sem código novo.

## Questões em aberto
- Que outras expressões neutras entram na lista ("hoje em dia", "no mesmo dia")? — suposição adotada: só as que têm exemplo real ou da revisão ("dia a dia", "de novo", "bom dia", "pra que"/"para que" sem verbo de uso). As outras entram quando aparecerem num caso.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-20 | Rascunho inicial. A EQ-524 fecha sem código: o nome é perguntado na abertura fixa (spec 056), lembrado pelo dono na entrevista. Pergunta com dois assuntos passa se um deles é permitido (decisão do dono). |
| 2026-12-20 | Implementada (EQ-525, PR em revisão) |
