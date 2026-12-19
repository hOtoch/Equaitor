# PRD 065 — Números em vez de frases prontas (produto)

- **Status:** aprovado em 2026-12-19
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-480](https://otochpower.atlassian.net/browse/EQ-480)

## Pedido original
> EQ-480 — Conversa mais humana: ferramentas devolvem números, não frases prontas (fora a ficha e o fechamento).

Decisões do dono na entrevista (2026-12-19):
- começar pelo produto (preço, cores e estoque, recomendação, estimativa da troca); a negociação fica para a tarefa seguinte;
- valor errado: a IA reescreve uma vez; se ainda errar, vai a frase do código (o cliente nunca vê valor errado);
- no preço, a IA é obrigada a dizer o à vista no Pix e o parcelamento;
- a ficha de confirmação e a mensagem de fechamento passam a dizer "lacrado";
- a frase da pré-análise sai da estimativa da troca ("pode remover isso");
- valor sempre exato, nunca arredondado;
- listas de três ou mais opções: quem escreve é a IA.

## Problema
O código monta frases inteiras que a IA é mandada copiar "como está": o preço, a lista de cores, a recomendação, a
estimativa da troca. A resposta vira metade texto do código, metade texto da IA, e o cliente percebe a emenda. Depois
da spec 063, a IA fala "lacrado" e "a gente tem", mas a frase colada do código ainda diz "novo" e tem outro ritmo.

## Objetivo
Nas etapas de produto, as ferramentas devolvem só os dados (valores, opções, condições) e a IA escreve a frase. O
código continua decidindo todo valor e confere cada valor que a IA escreve.

## Quem usa
- **Cliente final** no WhatsApp, Instagram e chat do site: lê uma conversa num tom só.
- **Dono da loja:** avalia no simulador.

## Como deve funcionar
1. Ao consultar preço, estoque, recomendação ou avaliar o usado, a IA recebe os números e as opções, não uma frase pronta.
2. A IA escreve com as palavras dela, no tom da conversa e no jeito das conversas modelo.
3. Antes de enviar, o código confere todo valor em reais da resposta. Cada um tem de ter vindo de uma ferramenta (deste turno
   ou de antes), ou do próprio cliente (orçamento, preço do concorrente). Valor exato: arredondado conta como errado.
4. Valor que não bate: a IA reescreve uma vez. Se ainda errar, o código envia a frase dele no lugar (a de hoje), e a correção
   fica registrada.
5. Quando a IA passa o preço, ela diz sempre o à vista no Pix e o parcelamento (até quantas vezes e o valor da parcela). Faltou
   algum: reescreve.
6. A ficha de confirmação e a mensagem de fechamento continuam escritas pelo código, agora com "lacrado" no lugar de "novo".

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente pede o preço do iPhone 15 128GB lacrado; o código calcula R$ 4.199,00 no Pix e 12x de R$ 399,90 | A IA escreve a frase dela com *R$ 4.199,00* no Pix e 12x de R$ 399,90; nenhuma frase do código é colada |
| A IA escreve "R$ 4.200,00" (arredondou) | Conta como valor errado: a IA reescreve; se repetir, sai a frase do código |
| A IA dá o Pix e esquece o parcelamento | Reescreve, para incluir o parcelamento |
| Cliente disse "tenho uns 2 mil" e a IA repete "R$ 2.000,00" | Vale: o valor veio do cliente |
| Cliente cita "na loja do shopping tá 3.200" e a IA repete R$ 3.200 | Vale: o valor veio do cliente |
| Preço já dito antes na conversa e a IA lembra dele | Vale: o valor já tinha saído de uma ferramenta |
| Duas cores no estoque | A IA diz numa frase ("Tem no preto e no branco") |
| Três cores ou mais | A IA escreve a lista em tópicos, uma cor por linha, com a pergunta dela |
| Recomendação com três aparelhos | A IA escreve a lista com aparelho, motivo e preço à vista de cada um, tirados dos dados |
| Usado avaliado com valor visível para o cliente | A IA diz o valor da troca e, com a data dita, o preço com a troca; sem a frase da pré-análise |
| Loja que não mostra o valor do usado | A IA diz só o preço final com a troca (como hoje) |
| Seminovo | A bateria vem nos dados; dizer é opcional |
| Garantia | Vem nos dados; dizer é opcional |
| Ficha de confirmação de um aparelho novo | "iPhone 15 128GB lacrado" (era "novo") |

## Casos de borda
- A IA erra o valor duas vezes → a frase do código vai no lugar dela e a correção aparece na Qualidade da IA.
- Desconto, concorrente, cor mais barata, desconto por compra adiantada e upgrade ainda devolvem frase pronta nesta tarefa → o
  conferidor de valores aceita os valores dessas frases (vieram de ferramenta).
- Ferramenta com erro → segue a mensagem de erro de hoje.
- A IA escreve um valor em outro formato ("4199", "R$4.199") → o conferidor entende como o mesmo valor, se for exato.
- Prompt e exemplos ainda dizem "envie o texto_pronto" → saem nesta tarefa, para as ferramentas de produto.

## Fora do escopo
- Desconto, concorrente, cor mais barata, desconto por compra adiantada e diferença do upgrade (tarefa seguinte).
- Mudar o conteúdo da ficha de confirmação e do fechamento além de "lacrado".
- Cortar regras do prompt (EQ-486).

## Critérios de aceite
- [ ] **Dado** uma consulta de preço, estoque, recomendação ou estimativa da troca **então** o resultado da ferramenta não traz frase para a IA copiar, só os dados necessários para ela escrever (valores, parcelas, opções, cores, bateria, garantia, nomes).
- [ ] **Dado** uma resposta da IA com um valor em reais que não veio de ferramenta nem do cliente **então** a IA reescreve uma vez; se o valor errado continuar, o cliente recebe a frase do código e a correção fica registrada.
- [ ] **Dado** um valor arredondado **então** conta como valor errado.
- [ ] **Dado** o valor do orçamento ou do concorrente dito pelo cliente, ou um valor já dito antes **então** a resposta passa.
- [ ] **Dado** o preço liberado ao cliente **quando** a resposta não traz o Pix ou o parcelamento **então** a IA reescreve.
- [ ] **Dado** a estimativa da troca **então** nada obriga a frase da pré-análise.
- [ ] **Dado** a ficha de confirmação e a mensagem de fechamento de um aparelho novo **então** dizem "lacrado".
- [ ] **Dado** o eval de passo fake **então** fica verde; o real roda quando o dono publicar pelo botão do CD.
- [ ] **Dado** o projeto rodando no local **quando** o dono pede preço, cores e recomendação no simulador **então** a resposta sai num tom só, sem frase colada.

## Questões em aberto
- O conferidor também olha valores sem "R$" ("sai por 4.199")? — suposição adotada: sim, número com cara de dinheiro (milhar com ponto ou vírgula de centavos) conta.
- Parcelamento: "até 12x" sem o valor da parcela vale? — suposição adotada: não, precisa do valor da parcela.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | PRD aprovado pelo dono |
