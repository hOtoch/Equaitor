# PRD 066 — Objetivo do turno como intenção, não pergunta obrigatória

- **Status:** aprovado em 2026-12-19
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-481](https://otochpower.atlassian.net/browse/EQ-481)

## Pedido original
> EQ-481 — Conversa mais humana: objetivo do turno como intenção, não pergunta obrigatória.

Caso real do dono (2026-12-19, simulador local): depois da recomendação com o iPhone 16e e o iPhone 15, o cliente perguntou
duas vezes "o iPhone 16 é melhor que o 15?" e a IA não respondeu: voltou para o objetivo do turno ("Quando pensa em
comprar?", "Qual capacidade de armazenamento você prefere?").

Decisões do dono na entrevista (2026-12-19):
- pergunta do cliente: a IA responde primeiro, de verdade; a pergunta do turno vem no fim só se couber naturalmente;
- comentário ou reação ("show", "kkk", "vou ver com minha esposa"): a IA reage e puxa o próximo passo de leve, podendo não
  perguntar nada;
- no máximo **uma** resposta seguida sem puxar o próximo passo; na seguinte o código volta a cobrar;
- "tanto faz" ou etapa ignorada: assume a opção **mais em conta que atende o uso** (era a mais cara) e diz qual assumiu;
- a IA pode **deduzir a capacidade** pelo uso que o cliente contou (fotos e vídeos → 256GB), dizendo o que assumiu;
  condição e cor continuam perguntadas (gosto pessoal);
- uma pergunta por mensagem continua (não juntar capacidade e cor).

## Problema
Hoje o código escolhe, a cada mensagem, um próximo passo com uma pergunta-modelo, e um verificador obriga a resposta a
terminar com essa pergunta. Se não terminar, a IA é mandada reescrever. Resultado: a conversa vira questionário. O cliente
pergunta algo e a IA atropela para a próxima etapa; o cliente comenta e a IA despeja outra pergunta. Um vendedor de verdade
responde o que foi perguntado, comenta o que o cliente disse e só então puxa o próximo assunto, às vezes sem perguntar nada.

Também: quando o cliente diz "tanto faz", a IA assume a opção mais cara, o que pode soar empurrado.

## Objetivo
O próximo passo do atendimento vira uma intenção que a IA segue com naturalidade: responder primeiro, perguntar quando
couber, deduzir a capacidade pelo uso. O código continua decidindo qual é o próximo passo e garante que a conversa avance
(nunca duas respostas seguidas sem puxar o próximo passo).

## Quem usa
- **Cliente final** no WhatsApp, Instagram e chat do site: tem as perguntas respondidas e sente menos questionário.
- **Dono da loja:** avalia no simulador.

## Como deve funcionar
1. O código continua escolhendo o próximo passo do atendimento (o mesmo de hoje: capacidade, condição, cor, data, troca...).
2. Se o cliente fez uma pergunta ou só comentou algo (sem dar nenhuma informação nova), a IA responde ou reage primeiro.
   Nessa resposta a pergunta do próximo passo é opcional: ela vem no fim só se encaixar.
3. Se a resposta anterior da IA já saiu sem pergunta, agora a pergunta do próximo passo é obrigatória (como hoje).
4. Se o cliente respondeu o que foi perguntado (deu informação nova), a IA confirma e puxa o próximo passo (como hoje).
5. Quando o cliente conta o uso e a capacidade ainda não foi escolhida, o código escolhe a capacidade pelo uso; a IA diz qual
   assumiu e que ele pode pedir outra, e segue para a condição.
6. "Tanto faz" ou etapa ignorada: o código assume a opção mais em conta que atende o uso e a IA diz qual foi.
7. (Avaliação do dono, 2026-12-19) A resposta não tem mais limite de frases. Quando a IA puxa o próximo passo, a pergunta
   vem amarrada ao que ela acabou de dizer, com o motivo ("pra te passar o valor certinho, me diz..."), e não colada no fim.
8. A IA não repete o que o cliente disse nem narra o próprio raciocínio. Quando há um problema, ela diz a consequência e
   propõe a saída.
9. Textos longos saem em várias mensagens: até 200 caracteres cada, até 4 mensagens por resposta (era 300 e 3).

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Recomendação mostrada; cliente: "o iPhone 16 é melhor que o 15?" | A IA responde a pergunta primeiro. A pergunta do próximo passo (ex.: a data) só vem se couber; a resposta pode terminar sem pergunta |
| Resposta anterior da IA saiu sem pergunta; cliente faz outra pergunta | A IA responde e termina com a pergunta do próximo passo (obrigatória) |
| Cliente: "show" / "kkk" / "ah que legal" | A IA reage em poucas palavras e puxa o próximo passo de leve; pode não perguntar |
| Cliente: "vou ver com minha esposa" | A IA reage com empatia, sem pressionar; pode não perguntar |
| Cliente responde "128" à pergunta da capacidade | A IA confirma e pergunta a condição (como hoje): resposta com informação nova sempre puxa o próximo passo |
| Cliente pediu o preço e o valor ainda não sai (falta a data) | A pergunta da data continua obrigatória: ela é a própria resposta ao pedido |
| Cliente: "quero um iPhone 15 pra tirar muita foto e fazer vídeo", sem dizer a capacidade | O código escolhe 256GB (ou a menor capacidade disponível acima de 256GB; sem nenhuma ≥256GB, a maior que houver); a IA diz "vou te mostrar o de 256GB, que dá conta das fotos e vídeos; se quiser outra, me avisa" e pergunta a condição |
| Uso de jogos, sem capacidade | Mesma regra de fotos e vídeos (256GB) |
| Uso de trabalho, presente ou sem uso dito | A capacidade não é deduzida: a IA pergunta, como hoje |
| Cliente: "tanto faz" para a capacidade, sem uso dito | Assume a menor capacidade disponível e diz qual |
| Cliente: "tanto faz" para a capacidade, uso fotos | Assume 256GB (regra do uso) e diz qual |
| Cliente: "tanto faz" para a condição | Assume a mais em conta (em geral o seminovo, se houver) e diz qual, que ele pode pedir a outra |
| Cliente: "tanto faz" para a cor | Assume a cor mais em conta (empate: a de mais unidades) e diz qual |
| Cliente ignora a pergunta da capacidade e fala de outra coisa | Mesma regra do "tanto faz": a mais em conta que atende o uso |
| Cliente: "qual dos 2 é melhor para tirar foto?"; a IA responde e precisa da data | A pergunta da data vem ligada ao que foi dito, com o motivo ("Se quiser, já vejo o valor certinho pra você: pra quando pensa em comprar?"), não solta depois da resposta |
| Cliente: "amanhã" (domingo) e a loja não abre no domingo | "Amanhã a loja não abre. Podemos marcar pra segunda?" (não "A compra é para amanhã, domingo, mas a loja estará fechada") |
| Cliente: "quanto antes melhor" ou "é pra trabalho" (respostas com informação, que começam com palavra de pergunta) | Contam como informação nova: a pergunta do próximo passo continua obrigatória |
| Ficha e fechamento com troca, loja que não mostra o valor do usado | "Com o seu iPhone 13 256GB na troca, fica *R$ 3.989,05* à vista no Pix" numa linha só (era "Troca do seu iPhone 13 256GB: já descontada" e "Valor final, já descontada a troca: ..."); com o valor visível, "Seu iPhone 13 256GB entra na troca por R$ 1.500,00" e "Fica ..." |
| Resposta da IA com 500 caracteres | Sai em 3 mensagens de até 200 caracteres (nunca partindo uma lista nem um valor) |

## Casos de borda
- Cliente pergunta algo e a IA já está na pergunta proibida (aviso de handoff, ficha de confirmação, fechamento) → nada muda:
  onde hoje não se pergunta nada, continua sem pergunta.
- Cliente manda duas mensagens seguidas só com comentários → a primeira resposta pode sair sem pergunta; a segunda tem de
  puxar o próximo passo.
- Uso dito depois da capacidade escolhida → a capacidade escolhida pelo cliente vale; nada é deduzido por cima.
- A capacidade deduzida não existe no estoque daquele modelo → vale a menor acima de 256GB; sem nenhuma, a maior que houver.
- Cliente pede a outra opção depois do que foi assumido ("prefiro o novo") → a escolha dele substitui a assumida (como hoje).

## Fora do escopo
- Ficha técnica e comparação de aparelhos (EQ-513): nesta tarefa a IA ganha espaço para responder, mas os fatos técnicos
  continuam vindo só do que ela já tem; sem dado, ela diz que o vendedor detalha.
- O decisor devolver vários passos permitidos e a IA escolher (EQ-482).
- Juntar duas perguntas numa só.
- Deduzir condição ou cor.

## Critérios de aceite
- [ ] **Dado** o cliente fez uma pergunta ou só comentou **e** a resposta anterior da IA teve pergunta **então** a resposta da IA sem pergunta passa (não há reescrita).
- [ ] **Dado** a resposta anterior da IA saiu sem pergunta **então** a próxima resposta sem pergunta pede reescrita (como hoje).
- [ ] **Dado** o cliente deu informação nova (ex.: a capacidade) **então** a resposta sem pergunta pede reescrita (como hoje).
- [ ] **Dado** o preço pedido e bloqueado pela data **então** a pergunta da data continua obrigatória.
- [ ] **Dado** o uso fotos, vídeos ou jogos e a capacidade em aberto **então** o código escolhe 256GB (ou a regra do estoque) e o resultado diz que foi assumida pelo uso.
- [ ] **Dado** "tanto faz" na capacidade, na condição ou na cor **então** vale a opção mais em conta que atende o uso, e o resultado diz qual foi assumida.
- [ ] **Dado** o prompt **então** não manda mais "assuma a opção mais cara" e diz que a pergunta do cliente vem antes do próximo passo.
- [ ] **Dado** o eval de passo fake **então** fica verde, com casos novos (pergunta no meio da qualificação, comentário, uso que deduz a capacidade, "tanto faz").
- [ ] **Dado** o projeto rodando no local **quando** o dono faz uma pergunta no meio da conversa no simulador **então** a IA responde a pergunta antes de seguir.
- [ ] **Dado** o prompt e o objetivo do turno **então** não há limite de frases, a pergunta do próximo passo é pedida "ligada ao que você disse, com o motivo", e há a regra de não repetir o que o cliente disse nem narrar o raciocínio.
- [ ] **Dado** "quanto antes melhor" ou "é pra trabalho" com a ficha mudando no turno **então** a pergunta do próximo passo continua obrigatória.
- [ ] **Dado** uma resposta longa **então** ela sai em mensagens de até 200 caracteres, até 4.
- [ ] **Dado** o eval de passo **então** o caso da pergunta do cliente aceita terminar com a pergunta da data e há casos da conversa real de 2026-12-19 (gancho na pergunta; loja fechada no dia pedido).

## Questões em aberto
- Como o código sabe que o cliente "perguntou"? — suposição adotada: a mensagem tem "?" ou começa com palavra de pergunta
  ("qual", "quanto", "como", "onde", "quando", "tem", "é", "será", "por que", "e o"), mesmo sem "?".
- Como sabe que o cliente "só comentou"? — suposição adotada: nenhuma informação nova entrou na ficha nesse turno e a
  mensagem não é uma resposta curta a uma pergunta de sim ou não.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | PRD aprovado pelo dono |
| 2026-12-19 | Avaliação local do dono (2ª): texto da troca na ficha e no fechamento numa linha só, sem "já descontada" repetido; feito sem nova rodada do revisor, a pedido do dono |
| 2026-12-19 | Avaliação local do dono: sem limite de frases, pergunta com gancho e motivo, sem repetir nem narrar, mensagens de 200 caracteres (até 4); "quanto antes melhor"/"é pra trabalho" contam como informação (EQ-517); caso do eval que proibia a pergunta da data (EQ-518) |
