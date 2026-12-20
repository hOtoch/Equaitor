# PRD 067 — Passos permitidos: o código diz o que pode, a IA escolhe o melhor

- **Status:** aprovado em 2026-12-19
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-482](https://otochpower.atlassian.net/browse/EQ-482)

## Pedido original
> EQ-482 — Conversa mais humana: o decisor devolve os passos permitidos e a IA escolhe o melhor.

Decisões do dono na entrevista (2026-12-19):
- a IA escolhe só entre passos que não dependem um do outro: o código manda o preferido e até 2 alternativas; as travas
  continuam (etapas do aparelho em ordem, data antes do preço, troca depois do preço);
- se a IA escolher uma alternativa, o preferido volta na mensagem seguinte;
- pergunta fora das opções permitidas: a IA reescreve uma vez (o código reconhece o assunto pelas palavras; assunto que ele
  não reconhece passa).

## Problema
Hoje o código escolhe, a cada mensagem, um único próximo passo, numa ordem fixa de regras. Quem lê o cliente é a IA, mas
quem decide a ordem é o código, que não lê o cliente. Exemplo: o cliente acabou de contar que precisa do aparelho para
segunda-feira e a IA é obrigada a perguntar a cor, quando o natural seria confirmar a data ali mesmo; ou o cliente comenta
que vai usar para fotos e a IA não pode aproveitar para perguntar o uso, porque o passo do turno é outro.

## Objetivo
O código continua dizendo o que é permitido (e travando o que precisa de ordem); dentro disso, a IA escolhe o próximo
assunto que encaixa melhor no que o cliente acabou de dizer.

## Quem usa
- **Cliente final** no WhatsApp, Instagram e chat do site: a conversa segue o rumo que ele puxou.
- **Dono da loja:** avalia no simulador.

## Como deve funcionar
1. A cada mensagem, o código escolhe o passo preferido (o mesmo de hoje) e, quando faz sentido, até 2 alternativas que
   podem vir em qualquer ordem.
2. A IA lê o cliente e pergunta sobre um desses passos: o preferido ou uma alternativa que encaixe melhor no que ele disse.
3. Se ela escolheu uma alternativa, o preferido volta como preferido na mensagem seguinte (a não ser que o cliente já o
   tenha respondido).
4. Se a pergunta for sobre um assunto fora das opções, a IA reescreve uma vez. Se o código não reconhecer o assunto da
   pergunta, ela passa.
5. Paradas e travas não mudam: aviso de handoff, ficha, fechamento, despedida e contraproposta continuam sem pergunta; o
   preço travado pela data continua pedindo a data; a troca só depois do preço; as etapas do aparelho continuam em ordem
   (capacidade, condição, cor), porque cada uma filtra o estoque da seguinte.

## Regras de negócio (com exemplos)
Passos que podem ser alternativas (os "livres"): o nome, o uso, a data da compra, a próxima etapa do aparelho (só a
próxima: capacidade, condição ou cor), e, depois do preço, a troca e a forma de pagamento.

| Situação | Preferido | Alternativas | Exemplo de escolha da IA |
|---|---|---|---|
| Cliente: "quero um iPhone 15, preciso dele pra segunda" (modelo dito, capacidade em aberto, nome não dito) | Capacidade | Data, nome | Confirma a data ("segunda dá certinho") e pergunta a capacidade, ou registra a data dita e pergunta a capacidade |
| Cliente: "vou usar pra tirar foto da minha filha" (modelo dito, cor em aberto, data em aberto) | Cor | Data | Pergunta a cor; ou a data, se encaixar melhor |
| Preço já dito; cliente: "e no cartão, como fica?" | Troca | Forma de pagamento | Responde o cartão e pergunta a forma de pagamento (a troca volta na seguinte) |
| Preço travado pela data (cliente pediu o preço e falta a data) | Data | — | Só a data (trava) |
| Avaliação do usado em andamento (tela, traseira, carcaça, bateria) | A próxima pergunta do usado | — | Só ela (sequência) |
| IA ofereceu opções ("Qual dessas prefere?") e o cliente ainda não escolheu | Escolher a opção | — | Só ela |
| Ficha completa, aviso de handoff, acordo, despedida, contraproposta | Sem pergunta | — | Sem pergunta (como hoje) |
| A IA escolheu a data no lugar da cor | (próxima mensagem) Cor | Data já respondida sai | Pergunta a cor |
| A IA perguntou a troca antes do preço | — | — | Fora do conjunto: reescreve uma vez |

## Casos de borda
- Nenhuma alternativa possível (só um passo livre, ou passo travado) → funciona como hoje: um passo só.
- A IA não pergunta nada numa resposta em que a pergunta é opcional (spec 066) → continua valendo a regra da 066.
- O cliente responde a alternativa e o preferido ao mesmo tempo → os dois saem da lista; segue o próximo.
- Pergunta que o código não reconhece (ex.: "posso te mandar uma foto dele?") → passa, sem reescrita.
- A IA fez a pergunta de uma alternativa e o cliente ignorou → vale a regra de pergunta ignorada de hoje (não repete; assume
  o padrão quando é etapa do aparelho).

## Fora do escopo
- Escolhas inventadas pela IA (EQ-520).
- Juntar duas perguntas numa mensagem.
- Mudar a ordem das etapas do aparelho ou as travas de preço, troca e fechamento.
- Ficha técnica (EQ-513).

## Critérios de aceite
- [ ] **Dado** um passo preferido livre e outros passos livres pendentes **então** o objetivo do turno traz o preferido e até 2 alternativas.
- [ ] **Dado** um passo travado (preço travado pela data, avaliação do usado, escolha de opção, concorrente, parada) **então** não há alternativas.
- [ ] **Dado** a troca ou o pagamento antes do preço **então** eles não aparecem como alternativa.
- [ ] **Dado** a etapa do aparelho **então** só a próxima etapa pode aparecer como alternativa.
- [ ] **Dado** a IA perguntou uma alternativa **então** não há reescrita, e na mensagem seguinte o preferido volta (se ainda pendente).
- [ ] **Dado** a IA perguntou um assunto reconhecido fora do conjunto **então** reescreve uma vez.
- [ ] **Dado** a IA perguntou algo que o código não reconhece **então** passa.
- [ ] **Dado** o eval de passo fake **então** fica verde, com casos de mais de uma resposta boa.
- [ ] **Dado** o projeto rodando no local **quando** o dono conta a data junto com o modelo no simulador **então** a IA pode puxar o assunto que ele trouxe, sem perder a ordem do atendimento.

## Questões em aberto
- Como o código reconhece o assunto da pergunta da IA? — suposição adotada: palavras-chave por passo (cor; capacidade/GB/armazenamento/memória; novo/seminovo/lacrado; quando/data/dia; troca/aparelho atual/usado; pagamento/Pix/cartão/parcel; nome/te chamar; uso/usar/para quê). Sem palavra conhecida: não reconhecido (passa).
- Quantas alternativas no máximo? — suposição adotada: 2 (o preferido mais 2).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | PRD aprovado pelo dono |
