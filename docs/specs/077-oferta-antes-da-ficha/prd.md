# PRD 077 — A oferta vem antes da ficha

- **Status:** aprovado em 2026-12-22
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-608](https://otochpower.atlassian.net/browse/EQ-608) (subtarefas EQ-609 a EQ-612)

## Pedido original
> 1. A IA só deve passar essa pergunta de confirmação do pedido quando o cliente aceitar o valor, então ela deveria perguntar primeiro: "Com o seu iPhone 13 Pro Max 128GB na troca, fica 5x de até R$ 755,01 no cartão (total até R$ 3.775,05). Vamos prosseguir com essa oferta?" e após a confirmação a gente passar a ficha de confirmação.
> 2. A IA não passou o valor à vista quando solicitado.
>
> Vamos manter a conta de hoje, porém vamos colocar uma regra de não falar o quanto está dando de desconto, mostrando apenas o valor final descontado.

## Problema
Conversa de 2026-12-22, no simulador, com a troca já avaliada:

| O cliente disse | O que a IA respondeu | O que houve |
|---|---|---|
| "quanto fica em 5x?" | A ficha inteira, com "Está tudo certo para eu confirmar seu pedido?" | Com os dados completos, o sistema manda a ficha na hora, mesmo que o cliente só esteja simulando |
| "se eu comprar à vista vocês fazem um desconto?" | "Consigo liberar R$ 50,00 de desconto. No cartão em 5x, fica até R$ 744,23" | O desconto foi calculado na forma que estava na ficha (5x). O "à vista" foi ignorado |
| "mas e à vista?" | A ficha inteira de novo, agora no Pix | O mesmo problema da primeira linha |

Além disso, a IA anunciou R$ 50,00 de desconto, mas o preço no Pix caiu só R$ 47,50 (o desconto sai antes dos 5% do Pix).

## Objetivo
O cliente vê o valor, diz se aceita e só então recebe a ficha para confirmar. A resposta sai sempre na forma de pagamento que ele perguntou, com o preço final e sem o tamanho do desconto.

## Quem usa
O cliente final, no WhatsApp e no chat web. O vendedor continua vendo o desconto no resumo dele.

## Como deve funcionar
1. **Oferta.** Com os dados completos, a IA diz o valor na forma escolhida e pergunta "Vamos prosseguir com essa oferta?".
2. **Aceite.** O cliente aceita ("sim", "vamos", "fechado").
3. **Ficha.** A IA manda a ficha de confirmação, com "Está tudo certo para eu confirmar seu pedido?".
4. **Confirmação.** O cliente confirma e a conversa segue para a retirada, como hoje.

## Regras de negócio (com exemplos)
1. **A ficha só sai depois do aceite do valor.** Simular não é aceitar.
2. **Quem já aceitou vai direto para a ficha.** Decisão do dono (2026-12-22): vale quando a IA já disse o valor naquela forma de pagamento e o cliente diz com clareza que quer fechar.
3. **Mudou o valor, a oferta é nova.** Outra forma, outras parcelas, outro aparelho ou um desconto pedem um novo aceite antes da ficha.
4. **O valor sai na forma que o cliente perguntou.** "À vista" é o preço no Pix. Decisão do dono (2026-12-22): só o valor à vista, sem o parcelado junto, e a forma de pagamento passa a ser o Pix.
5. **A IA não fala o tamanho do desconto**, nem em reais nem em porcentagem. Decisão do dono (2026-12-22): só o valor final já com ele. Vale para a resposta ao pedido de desconto, a comparação com outra loja, o preço, a ficha, a mensagem de fechamento e o desconto por antecipar a compra.
6. **A conta não muda.** O desconto continua saindo antes dos 5% do Pix.

| Situação | Resultado esperado |
|---|---|
| "quanto fica em 5x?" | "Com o seu iPhone 13 Pro Max 128GB na troca, fica 5x de até R$ 755,01 no cartão (total até R$ 3.775,05). Vamos prosseguir com essa oferta?" |
| Depois da oferta: "vamos" | A ficha de confirmação em 5x |
| Depois da oferta em 5x: "e em 10x?" | Nova oferta, em 10x, sem ficha |
| "se eu comprar à vista vocês fazem um desconto?" | "Consigo melhorar pra você: à vista no Pix fica R$ 3.276,55. Vamos prosseguir com essa oferta?" Sem "R$ 50,00" e sem 5x |
| "mas e à vista?" | O valor no Pix e a pergunta da oferta, sem ficha |
| A IA disse "R$ 3.324,05 no Pix ou 12x de R$ 329,46" → "fecho no pix" | A ficha direto, no Pix |
| A IA disse os mesmos valores → só "pix" | A oferta no Pix: ele escolheu a forma, mas ainda não disse que quer fechar |
| A IA disse 12x → "fecho em 5x" | A oferta em 5x: esse valor ele ainda não viu |
| "quanto vocês deram de desconto?" | A IA diz que o valor já é o final, com a melhor condição, sem citar o número |

## Casos de borda
- O cliente faz outra pergunta depois da oferta → a IA responde, a oferta continua valendo e a ficha não sai.
- O cliente pede desconto depois da ficha → nova oferta com o valor novo. A ficha antiga deixa de valer, e o "sim" dele leva à ficha nova.
- O preço no estoque muda entre a oferta e o "sim" → a IA faz uma nova oferta com o valor atual.
- O total passa do orçamento que o cliente contou → o aviso que hoje sai na ficha passa a sair já na oferta.
- A loja não aceita Pix → a resposta segue a forma da ficha, como hoje.
- Desconto pedido antes de os dados estarem completos → a IA já responde na forma perguntada, sem o tamanho do desconto.
- Conversa que já estava com a ficha mostrada quando a mudança entrar → segue como está, e o "sim" confirma o pedido.

## Fora do escopo
- Mudar a conta do Pix com desconto, os degraus ou o teto da loja.
- Esconder o desconto do vendedor ou do painel.
- As ofertas de capacidade que ainda não gravam (EQ-604 e EQ-607).
- Eval real (pago).

## Critérios de aceite
1. A conversa de 2026-12-22, repetida em teste, dá: oferta em 5x, oferta à vista com desconto, "sim" e só então a ficha no Pix.
2. Nenhuma ficha sai sem o aceite daquele valor.
3. "Fecho no pix", com o valor do Pix já dito, leva direto à ficha.
4. "À vista" num pedido de desconto traz só o valor do Pix e grava o Pix como forma de pagamento.
5. Nenhum texto que o sistema monta para o cliente traz o tamanho do desconto, e a IA não recebe esse número.
6. O resumo do vendedor continua com o desconto.

## Questões em aberto (com a suposição adotada)
- **Desconto por antecipar a compra.** Hoje a IA diz "você ganha R$ X de desconto" quando o cliente dá a data. Suposição: a regra nova vale também aqui, e a frase passa a "você ganha uma condição especial, que já entra no valor final".

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
