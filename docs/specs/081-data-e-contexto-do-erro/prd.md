# PRD 081 — Data das conversas e "Ver conversa" no erro apontado

- **Status:** aprovado em 2026-12-25
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa EQ-631 (subtarefas EQ-632 a EQ-634)

## Pedido original
> eu preciso que as conversas tenham filtros de data e exibam as datas em que foram iniciadas. Alem disso, nos erros apontados, preciso de um botao para me levar a conversa de onde foi relatado o erro, para que assim eu possa ter o contexto do erro.

## Problema
- Em Conversas, nem o Quadro nem a Lista mostram quando o cliente chamou a loja, e só dá para filtrar por vendedor.
- Em "Erros apontados" aparece só a frase da IA, a correção e o motivo. Para entender o que levou ao erro, é preciso procurar a conversa à mão.

## Objetivo
Achar conversas pelo dia em que começaram e ir do erro apontado direto para a mensagem, dentro da conversa.

## Quem usa
Admin geral (fila de erros e conversas das lojas), gerente (as duas partes) e vendedor (data e filtro, nas conversas que ele já vê).

## Como deve funcionar
**Conversas**
1. Cada conversa mostra a data de início: no item da Lista, no card do Quadro e no topo da conversa aberta.
2. Acima do Quadro e da Lista há o filtro de período: **Todas** (padrão), **Hoje**, **7 dias**, **30 dias** e **Escolher datas** (de/até).
3. O período soma com o filtro de vendedor e continua valendo ao trocar entre Quadro e Lista e ao abrir e fechar uma conversa.

**Erros apontados**
1. Cada erro tem o botão **Ver conversa**: na gaveta do erro (fila do admin) e em cada item (tela da loja).
2. O botão abre a conversa já posicionada na mensagem apontada, que aparece destacada.
3. Para o admin, o botão também entra na loja do erro. Ele só lê a conversa, como hoje.
4. Erro apontado no Simulador abre a conversa de teste só para leitura, com o aviso "Conversa do Simulador".

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Data de início | O dia em que o cliente chamou a loja pela primeira vez. Cliente que chamou em 01/12 e voltou em 25/12 mostra 01/12 |
| Hoje é 25/12, filtro **Hoje** | Só conversas iniciadas em 25/12; a do cliente de 01/12 não aparece, mesmo com mensagem hoje |
| Hoje é 25/12, filtro **7 dias** | Iniciadas de 19/12 a 25/12 (hoje conta) |
| Hoje é 25/12, filtro **30 dias** | Iniciadas de 26/11 a 25/12 |
| **Escolher datas**, de 10/12 até 12/12 | Os três dias inteiros, com o 10 e o 12 |
| Só "de" ou só "até" preenchido | Vale o lado preenchido; o outro fica aberto |
| Conversa iniciada às 23h30 de Brasília | Conta no dia de Brasília, não no dia seguinte |
| Período + vendedor escolhidos | Só as conversas que atendem aos dois |

## Casos de borda
- "De" depois de "até" → aviso no campo, e o filtro não é aplicado até corrigir.
- Nenhuma conversa no período → a Lista diz que não há conversa neste filtro; o Quadro mostra as colunas vazias.
- Há conversas em "Precisa de você" fora do período → somem da lista como as outras; o contador do menu continua contando todas.
- Conversa aberta pelo botão está fora do período → abre do mesmo jeito.
- Conversa apagada ou resetada depois do apontamento → no lugar do botão aparece "Conversa apagada". O texto copiado do erro continua lá.
- Conversa "resetada" → se o cliente voltar a chamar, ela começa de novo, com a data nova.

## Privacidade
A fila do admin continua escondendo nome e telefone do cliente. A conversa aberta pelo botão mostra esses dados, que o admin já vê hoje ao entrar na loja (decisão do dono, 2026-12-25).

## Fora do escopo
- Filtrar pela data da última mensagem.
- Filtro de data em "Erros apontados", "Qualidade da IA" e na tela Hoje.
- Botão "Ver conversa" na "Qualidade da IA".
- O admin responder ou assumir conversas.
- Mostrar conversas do Simulador na Lista ou no Quadro.

## Critérios de aceite
- [ ] **Dado** uma conversa iniciada em 01/12, **quando** abro a Lista, o Quadro ou a conversa, **então** vejo 01/12 como data de início.
- [ ] **Dado** conversas de vários dias, **quando** escolho Hoje, 7 dias ou 30 dias, **então** só ficam as iniciadas no período, no Quadro e na Lista.
- [ ] **Dado** "Escolher datas" de 10/12 até 12/12, **então** aparecem as iniciadas nos três dias, pelo horário de Brasília.
- [ ] **Dado** "de" depois de "até", **então** vejo um aviso e o filtro não muda.
- [ ] **Dado** um período e um vendedor escolhidos, **quando** troco de Quadro para Lista ou abro e fecho uma conversa, **então** o período continua valendo junto com o vendedor.
- [ ] **Dado** um erro na fila do admin, **quando** clico em Ver conversa, **então** entro na loja do erro, com a conversa aberta na mensagem apontada, destacada, sem poder responder.
- [ ] **Dado** um erro na tela da loja, **quando** clico em Ver conversa, **então** a conversa abre na mensagem apontada, destacada.
- [ ] **Dado** um erro apontado no Simulador, **quando** clico em Ver conversa, **então** a conversa de teste abre só para leitura, com o aviso, e continua fora da Lista e do Quadro.
- [ ] **Dado** um erro cuja conversa foi apagada, **então** vejo "Conversa apagada" no lugar do botão.

## Questões em aberto
- Formato da data — suposição adotada: "Início 01/12", com o ano só quando não for o ano atual; no topo da conversa, também a hora.
- Lembrar o período ao sair de Conversas — suposição adotada: não; ao voltar pelo menu, abre em Todas, para ninguém deixar de ver cliente por um filtro esquecido.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-25 | Rascunho inicial, com as decisões da entrevista |
| 2026-12-25 | Aprovado pelo dono |
