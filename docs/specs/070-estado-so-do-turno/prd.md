# PRD 070 — A IA vê só o estado do turno atual

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-483](https://otochpower.atlassian.net/browse/EQ-483)

## Pedido original
> Conversa mais humana: mensagem de estado só do turno atual, sem estados velhos no histórico

(Tarefa EQ-483, do roadmap "Conversa mais humana", que saiu da avaliação da arquitetura da IA em 2026-12-18.)

## Problema
A cada mensagem do cliente, o código monta um "estado do atendimento" para a IA. Ele traz:
- a data e a hora;
- o que já se sabe do cliente;
- o objetivo do turno;
- se a IA já pode mostrar a proposta;
- os lembretes.

Esse estado fica gravado na conversa, e nunca sai. Numa conversa de 20 mensagens, a IA lê 20 estados, e 19 estão vencidos: objetivos que já foram cumpridos, lembretes antigos, ficha incompleta. O que vale é só o último, e a IA precisa adivinhar isso.

Isso confunde a IA justamente no que ela precisa acertar: o que o cliente já escolheu e o que perguntar agora. E cada estado velho ainda é lido de novo em toda chamada.

## Objetivo
A IA vê um estado só, o atual, sempre no fim do que ela lê. A conversa gravada fica só com o que foi dito e feito.

## Quem usa
O cliente final no WhatsApp e no webchat, que recebe respostas mais coerentes. O dono da loja, que paga os tokens.

## Como deve funcionar
1. O cliente manda uma mensagem.
2. A conversa gravada recebe só a fala do cliente, as ferramentas que a IA chamou, os resultados e a resposta. O estado do atendimento não é gravado.
3. Toda vez que a IA é chamada, o estado vai no fim, montado na hora. Se no meio do turno uma ferramenta grava a cor, a chamada seguinte já mostra a ficha com a cor e o objetivo atualizado.
4. Quando o dia muda (e na primeira mensagem da conversa), entra na conversa gravada uma linha curta com a data, antes da fala do cliente (na primeira mensagem da conversa, logo depois dela). Exemplo: "Mensagens de 19/12 (sexta-feira)". Assim a IA sabe em que dia o cliente disse "amanhã eu passo aí".
5. As conversas que já existem continuam com os estados antigos que estão gravados. Daqui em diante, elas também não ganham estado novo gravado.
6. As outras instruções do sistema continuam gravadas como hoje, porque valem para a conversa e não vencem a cada turno: a retomada depois do horário da IA e a volta da conversa do vendedor para a IA.
7. Para investigar erros, o texto do estado que a IA leu em cada chamada fica guardado no rastro do turno, fora da conversa que ela lê, pelo mesmo prazo do rastro.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Conversa nova com 10 mensagens do cliente | A IA lê um estado só, no fim. A conversa gravada não tem nenhum estado |
| No mesmo turno, a IA grava a cor e depois chama outra ferramenta | Na chamada seguinte, o estado já mostra a cor na ficha e o objetivo novo |
| A conversa começa na sexta, 19/12, e o cliente volta no sábado, 20/12 | A conversa gravada tem "Mensagens de 19/12 (sexta-feira)" logo depois da 1ª fala (a primeira da conversa) e "Mensagens de 20/12 (sábado)" antes da fala de sábado |
| Duas mensagens do cliente no mesmo dia | Só a primeira do dia ganha a linha da data |
| Conversa que começou antes da publicação | Os estados antigos continuam onde estão. Os turnos novos não gravam estado, e o atual vai no fim |
| A IA retoma depois do horário, ou o vendedor devolve a conversa | A instrução continua gravada, como hoje |
| A IA reescreve a resposta (o código pediu ajuste) | O estado atual continua no fim do que ela lê |
| O dono manda uma conversa com erro para investigar | O rastro daquele turno mostra o estado que a IA leu em cada chamada |

## Casos de borda
- **Turno com a abertura fixa** (a saudação que sai antes da IA): ela continua gravada antes da resposta da IA, como hoje.
- **Turno que não chama a IA** (áudio sem transcrição, resposta direta de um gancho): não há estado. A linha da data entra se o dia mudou.
- **Falha da IA no meio do turno:** o que já foi gravado (fala, ferramentas) fica. Nada de estado gravado.
- **Provedor OpenAI:** o estado também vai no fim. A regra de hoje continua: a fala do cliente fica por último quando é a última coisa que ele disse.

## Fora do escopo
- Apagar ou reescrever os estados antigos gravados nas conversas que já existem (decisão do dono: só conversas novas ficam limpas).
- Resumir ou cortar conversas muito longas.
- Mudar o conteúdo do estado (o que ele diz) ou o prompt fixo.
- Memória da pessoa (EQ-484) e esforço adaptável (EQ-485).

## Critérios de aceite
- [ ] **Dado** uma conversa nova de 3 turnos **quando** a IA é chamada no 3º turno **então** ela recebe exatamente um estado, no fim, e a conversa gravada não tem nenhum estado.
- [ ] **Dado** um turno em que a IA chama `registrar_interesse` com a cor **quando** a IA é chamada de novo no mesmo turno **então** o estado no fim mostra a cor na ficha e o objetivo depois da ferramenta.
- [ ] **Dado** uma conversa com turnos em 19/12 e 20/12 **então** a conversa gravada tem uma linha de data antes da 1ª fala de cada dia, e só uma por dia.
- [ ] **Dado** uma conversa antiga com estados gravados **quando** chega um turno novo **então** os estados antigos continuam, nenhum estado novo é gravado e o atual vai no fim.
- [ ] **Dado** um turno com duas chamadas à IA **então** o rastro do turno guarda o texto do estado de cada chamada, na ordem, e esse texto não está na conversa gravada.
- [ ] **Dado** a retomada do horário ou a volta do vendedor **então** a instrução continua gravada como hoje.
- [ ] **Dado** os dois provedores (Anthropic e OpenAI) **então** a parte já gravada da conversa é a mesma de uma chamada para a outra (o cache continua valendo), e o estado fica fora dela.
- [ ] **Antes do merge** (com o OK do dono no valor estimado): a fumaça de 5 conversas com a LLM real roda na `main` e na branch, e o relatório compara tokens (com e sem cache) e custo por conversa. A conversa não pode piorar nas checagens da fumaça.
- [ ] O dono testa no simulador e confere que a IA continua seguindo o objetivo e lembrando o que o cliente já disse.

## Questões em aberto
- Custo do estado fora do cache: o estado vai a cada chamada sem cache (cerca de 600 tokens), mas a IA deixa de reler os estados velhos. — Suposição: em conversas de mais de 4 ou 5 turnos, o custo total cai. A rodada paga antes do merge confirma.
- Formato da linha da data. — Suposição: "Mensagens de DD/MM (dia da semana)", na data da loja (a mesma do "Hoje é" do estado).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Revisão 1 do PR #508: na 1ª mensagem da conversa a linha do dia vem logo depois da fala (a API não garante `system` como 1ª mensagem), como a tech-spec já dizia |
| 2026-12-21 | Implementada (EQ-483, PR em revisão) |
| 2026-12-21 | Rascunho inicial. Decisões do dono: só conversas novas ficam limpas; linha da data quando o dia muda; rodada paga antes do merge para comparar o custo. Depois da explicação do que se perde, o dono pediu o estado de cada chamada no rastro do turno, para investigar erros |
