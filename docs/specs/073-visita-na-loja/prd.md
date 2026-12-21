# PRD 073 — Cliente que quer ver o aparelho e fechar na loja

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-559](https://otochpower.atlassian.net/browse/EQ-559)

## Pedido original
> Nesse caso abaixo, a IA respondeu bem no final, mas antes perguntou novamente se o aparelho citado servia para o cliente. Nessa pergunta, o ideal seria perguntar sobre o horario que a cliente iria para la. Temos que lembrar que tem varios clientes que estao entrando em contato apenas para saber da disponibilidade do aparelho e que preferem fechar a venda pessoalmente, nesses casos a IA deve apenas tirar as duvidas do cliente e guia-lo para a loja.

## Problema
Conversa de teste do dono no simulador local, em 2026-12-21. O cliente se chama "Hugo" na conversa; nos testes o nome é anonimizado.
1. **Pedido sem estoque.** O cliente pede o iPhone 18 Pro Max, que a loja não tem. A IA oferece como equivalente o **Samsung Galaxy S25**, antes do iPhone 17 Pro, que também estava na lista.
2. **Opção única.** Ele pergunta "nem o 17?". A IA mostra a única opção, o iPhone 17 Pro 256GB Cosmic Orange, e pergunta "Serve pra você?".
3. **Pedido de visita.** Ele responde "queria dar uma olhada nele pessoalmente, consigo ir aí amanhã". A IA diz o horário da loja e pergunta de novo "Serve pra você?".
   - O objetivo do turno continuou no "saber se a única opção serve". O código não tem a ideia de um cliente que quer ver o aparelho e fechar na loja.
4. **Visita combinada sem registro.** Ele marca "amanhã às 15". A IA responde bem ("Te esperamos amanhã às 15h", com o endereço), mas:
   - a ferramenta de retirada recusou, porque ela só serve depois do pedido confirmado;
   - a visita não ficou registrada;
   - o vendedor não foi avisado;
   - o aparelho de interesse ("nele" = o 17 Pro oferecido) não entrou na ficha.

Muitos clientes entram em contato só para saber se o aparelho existe e preferem fechar a venda pessoalmente. Para eles, a qualificação da venda (troca, pagamento, cor) só atrapalha.

## Objetivo
Quando o cliente quer ver o aparelho ou fechar na loja, a IA tira as dúvidas, combina o dia e o horário da visita e guia o cliente até a loja. A visita fica registrada, o vendedor é avisado e o cliente recebe um lembrete.

## Quem usa
- Cliente final no WhatsApp ou no webchat.
- Vendedor, que recebe o aviso da visita.
- Dono da loja, que vê o lead na etapa "com o vendedor".

## Como deve funcionar
1. **Reconhecer o pedido.** O cliente diz que quer ver o aparelho pessoalmente, ir à loja ou fechar lá: "queria dar uma olhada pessoalmente", "vou aí amanhã ver", "prefiro fechar na loja", "posso passar aí pra ver?". A IA:
   - responde o que ele perguntou;
   - pergunta o dia e o horário da visita, com o horário de funcionamento quando ajudar;
   - não pergunta troca, pagamento, cor, capacidade nem se a opção serve.
2. **Perguntas durante a visita.** Se o cliente perguntar algo (preço, parcelas, troca, outra cor), a IA responde. O dia da visita vale como a data da compra, então o preço já pode sair. Depois volta a combinar a visita, se ela ainda não estiver marcada.
3. **Visita sem hora.** Se ele disser só o dia ("amanhã") ou só o período ("amanhã à tarde"), a IA pergunta a hora uma vez. Se ele não disser, a visita fica marcada com o dia ou o período.
4. **Visita marcada.** Com o dia, e a hora ou o período, a IA confirma com o endereço da loja. Ao mesmo tempo:
   - a visita fica registrada: dia, hora ou período, e o aparelho de interesse;
   - o vendedor recebe o aviso no WhatsApp: nome do cliente, aparelho de interesse, dia e hora da visita;
   - o lead vai para a etapa "com o vendedor", e o remarketing automático para;
   - a IA continua respondendo o cliente, como depois do acordo fechado.
5. **Aparelho de interesse.** É o último que a IA ofereceu ou mostrou ("queria dar uma olhada nele" = o 17 Pro oferecido). Ele não conta como escolha confirmada. Se o cliente nomeou outro, vale o que ele nomeou.
6. **Lembrete.**
   - A IA manda um lembrete 2 horas antes da visita, com o horário e o endereço.
   - Visita antes das 11h: o lembrete sai às 9h do mesmo dia, ou quando o horário da IA abrir, se for depois.
   - Visita marcada só com o período: o lembrete sai no começo do período (manhã às 9h, tarde às 13h, noite às 18h).
   - Visita marcada só com o dia: o lembrete sai às 9h.
   - Se o lembrete cair fora do horário da IA, sai quando o horário abrir, desde que ainda seja antes da visita.
7. **Mudança e cancelamento.** Se o cliente remarcar, a visita é atualizada, o vendedor recebe um novo aviso e o lembrete muda. Se ele desmarcar ("não vou mais"), a visita é cancelada, o vendedor é avisado e o lembrete não sai.
8. **Equivalente da mesma marca.** Quando a loja não tem o modelo pedido, o primeiro equivalente oferecido é da mesma marca (o iPhone mais próximo). Outra marca só entra se não houver da mesma marca.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| IA mostrou o 17 Pro 256GB Cosmic Orange; cliente: "queria dar uma olhada nele pessoalmente, consigo ir aí amanhã" | A IA confirma que pode ir amanhã, diz o horário da loja e pergunta que horas fica bom. Não pergunta "Serve pra você?" |
| Cliente: "vou dar uma olhada amanhã às 15 ok" (loja aberta até 19h) | Visita marcada para amanhã às 15h com o 17 Pro de interesse; a IA confirma com o endereço; o vendedor é avisado; o lead vai para "com o vendedor"; o lembrete fica para amanhã às 13h |
| Cliente: "amanhã à tarde" | A IA pergunta a hora uma vez; se ele responder "não sei, à tarde", a visita fica marcada para amanhã à tarde e o lembrete sai às 13h |
| Cliente quer ir domingo e a loja fecha domingo | A IA diz que a loja fecha domingo e sugere outro dia, com o horário |
| Cliente quer ir às 21h e a loja fecha às 19h | A IA diz até que horas a loja fica aberta e pergunta outro horário |
| Cliente marcou a visita e pergunta "quanto fica no pix?" | A IA dá o preço (a data da visita vale como data da compra) |
| Cliente marcou às 15h e depois diz "consigo só às 17" | A visita muda para 17h; novo aviso ao vendedor; lembrete às 15h |
| Cliente: "não vou mais conseguir ir" | A visita é cancelada; o vendedor é avisado; o lembrete não sai |
| Visita às 10h | O lembrete sai às 9h do mesmo dia (ou quando o horário da IA abrir, se for depois das 9h e antes das 10h) |
| Cliente pede "iPhone 18 Pro Max" (não há); há iPhone 17 Pro, Galaxy S25 e S25 Ultra | O primeiro equivalente oferecido é o iPhone 17 Pro |

## Casos de borda
- **Sem horário de funcionamento cadastrado.** A IA não valida o horário; marca o que o cliente disse e não diz que a loja está aberta.
- **Pedido já confirmado.** Se o cliente quer retirar o aparelho já comprado, é a retirada que já existe, não uma visita.
- **"Posso ir aí?" sem dia.** A IA diz que pode e pergunta o dia e a hora.
- **Data passada ou longe demais.** Uma data passada ou a mais de 30 dias não marca a visita: a IA pede outra data (a mesma regra da retirada).
- **Sem aparelho de interesse.** O cliente ainda não falou de aparelho nenhum ("quero ir aí ver uns celulares"). A visita é marcada sem aparelho, e o aviso diz "aparelho ainda não definido".
- **Lembrete depois da desistência.** O cliente desistiu da compra ou pediu para não receber mensagens depois de marcar: o lembrete não sai.
- **Sem vendedor cadastrado.** O aviso segue a mesma regra dos avisos de hoje: quem recebe é o dono da loja ou o vendedor da vez.
- **Pedido de visita esquecido.** Se o cliente segue dois turnos falando de outra coisa, sem perguntas, o pedido de visita se desfaz e a conversa volta ao normal (proteção contra uma frase mal entendida como pedido de visita).

## Fora do escopo
- **Reserva do aparelho.** O estoque não é separado para o cliente.
- **Visita no painel.** O card e o detalhe do lead não mostram a visita nesta spec; ela vai no aviso ao vendedor e no histórico de eventos.
- **Lembrete ao vendedor e confirmação de comparecimento.** Não há lembrete para o vendedor nem mensagem perguntando se o cliente foi.
- **Mudanças na retirada do pedido confirmado.**
- **Eval real.** Só com o OK do dono.

## Critérios de aceite
- [ ] **Dado** a conversa de 2026-12-21 no turno 4 (17 Pro oferecido) **quando** o cliente escreve "queria dar uma olhada nele pessoalmente, consigo ir ai amanha" **então** o objetivo do turno é combinar o horário da visita, e não "serve pra você?".
- [ ] **Dado** o turno 5 ("eu vou dar uma olhada amanha as 15 ok") **quando** a IA marca a visita **então** a visita fica registrada (amanhã 15h, iPhone 17 Pro 256GB Cosmic Orange de interesse), o vendedor recebe o aviso, o lead vai para "com o vendedor" e o lembrete fica para amanhã às 13h.
- [ ] **Dado** um horário fora do funcionamento da loja ou um dia fechado **quando** a IA tenta marcar **então** a visita não é marcada e a IA recebe o horário de funcionamento para sugerir outro.
- [ ] **Dado** só o dia ou o período **então** a IA pergunta a hora uma vez; na resposta seguinte sem hora, a visita fica com o dia ou o período.
- [ ] **Dado** uma visita marcada **quando** o cliente remarca ou desmarca **então** a visita muda ou é cancelada, o vendedor é avisado de novo e o lembrete acompanha.
- [ ] **Dado** a hora do lembrete chegar, com a visita marcada e o cliente sem desistir **então** a IA manda o lembrete com o horário e o endereço, uma vez só.
- [ ] **Dado** um pedido de visita **então** o dia da visita vale como data da compra, e o preço sai se o cliente perguntar.
- [ ] **Dado** o iPhone 18 Pro Max pedido e equivalentes de várias marcas **então** o primeiro equivalente é da mesma marca.
- [ ] **Teste do dono:** a mesma conversa no simulador termina com a visita marcada, sem a pergunta "Serve pra você?" depois do "quero ver pessoalmente".

## Questões em aberto
- **Quais frases contam como "quero ver ou fechar na loja"?** Suposição: uma lista no domínio, como as outras intenções ("ver pessoalmente", "dar uma olhada", "ir aí ver", "passar aí", "fechar na loja", "prefiro pessoalmente"), sem confundir com a pergunta de horário ("que horas abre?") nem com a retirada do pedido confirmado.
- **Mensagem do lembrete.** Suposição: um texto fixo do código, no tom da loja (perfil), com o nome do cliente, o horário e o endereço. Sem chamar a IA, para não ter custo.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial, com as respostas do dono: guiar para a loja sem qualificar; avisar o vendedor, lead em "com o vendedor" e lembrete 2h antes; o dia da visita vale como data da compra; aparelho de interesse = o último oferecido; pergunta a hora uma vez; equivalente da mesma marca primeiro |
| 2026-12-21 | Implementada (EQ-560 a EQ-563 e a correção de integração). Lacuna: o lembrete não é barrado para quem desistiu da compra sem desmarcar a visita (o sistema não registra desistência; tarefa EQ-564) |
| 2026-12-21 | Revisão 1 do PR #511: o pedido de visita se desfaz depois de dois turnos sem perguntas e sem falar da visita |
