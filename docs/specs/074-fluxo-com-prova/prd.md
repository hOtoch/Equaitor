# PRD 074 — Fluxo de desenvolvimento com prova, travas e retro

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** tarefa [EQ-565](https://otochpower.atlassian.net/browse/EQ-565) (subtarefas EQ-566 a EQ-569)

## Pedido original
> Analise o workflow do artigo e veja como o meu funciona hoje; me diga o que podemos extrair e utilizar. (…) Abrir a spec.

Origem: [post de @verynormaldev, 2026-12-18](https://x.com/verynormaldev/status/2134054182923489617). Só as ideias; nenhuma skill de terceiros é instalada.

## Problema
- 14 dos últimos 25 PRs (hOtoch/Agente-atendimento-mobile#486 a #510) foram reprovados ao menos uma vez, com 21 reprovações no total; cerca de 17 são da conversa da IA.
- O padrão se repete: o teste passa na peça isolada, mas o erro só aparece no turno completo. Exemplos: #494 (saída de ferramenta montada à mão, diferente da real), #487 (ferramenta testada sem os ganchos do turno), #498 (a marca pedida se perdia no turno seguinte).
- As telas só são conferidas no navegador depois da revisão.
- Bloqueante que se repete não vira regra: cada revisor redescobre o mesmo tipo de erro.
- "Nunca dispare o CD", "eval pago só com OK" e "merge só com aprovação" são apenas texto. Nada impede um agente de errar.
- Quatro instruções estão desatualizadas: duas mandam rodar `evals.roteiro`, que não existe mais, e duas dizem que o merge publica sozinho.

## Objetivo
Achar o erro antes da revisão, com prova do comportamento inteiro, e garantir por código as regras que hoje dependem de o agente lembrar.

## Quem usa
O dono (aprova, avalia e recebe os pedidos de confirmação) e os agentes: orquestrador, operários e revisor.

## Como deve funcionar
1. **Prova da conversa.** Mudou o que a IA diz ou decide, o PR traz pelo menos um teste de conversa: dois ou mais turnos, com as ferramentas e os ganchos de verdade e a LLM simulada (sem custo).
2. **Prova da tela.** Mudou uma tela do painel, o orquestrador a abre no navegador antes de abrir o PR e anexa prints ao PR.
3. **Tabela de prova.** Todo PR que muda código traz a tabela "critério → teste → prova". Sem ela, ou com teste que não existe, o CI fica vermelho antes de gastar uma rodada de revisão.
4. **Travas.** No Claude Code:
   - disparar o CD é sempre bloqueado;
   - eval pago só roda depois do clique do dono;
   - merge sem veredito aprovado ou sem CI verde é bloqueado; com tudo certo, o app pede o clique do dono.
5. **Retro.** Depois do veredito final, o orquestrador registra em `docs/retro.md` o tipo de cada bloqueante do PR. Na segunda vez do mesmo tipo, cria no Jira uma tarefa `pos-revisao` com a checagem automática proposta. O dono decide na revisão semanal; o merge não espera.
6. As quatro instruções desatualizadas são corrigidas.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| PR muda uma ferramenta da IA e só tem teste da função isolada | CI vermelho: falta a prova de conversa |
| PR muda código da IA sem mudar comportamento (ex.: renomear) | Passa com "não se aplica: <motivo>" na prova de conversa; o revisor confere o motivo |
| PR muda uma tela e não tem print | CI vermelho: falta a prova de tela (também aceita "não se aplica: <motivo>") |
| PR só de documentação | Passa sem tabela |
| Correção avulsa de uma linha de código | Precisa da tabela, mesmo com uma linha só |
| A tabela cita um teste que não existe | CI vermelho, dizendo qual |
| Agente tenta disparar o CD | Bloqueado, com a explicação de que o botão é do dono |
| Agente tenta o eval real | O app pede o clique do dono |
| Merge com o último veredito REPROVADO, ou CI pendente ou vermelho | Bloqueado, dizendo o que falta |
| Merge com APROVADO e CI verde | O app pede o clique do dono |
| Código mudou depois da aprovação | Bloqueado: precisa de nova rodada |
| Depois da aprovação só mudou `docs/`, ou houve rebase sem alterar o código do PR | A aprovação continua valendo |
| Tipo de erro aparece pela 2ª vez na retro | Tarefa `pos-revisao` no Jira, citando os dois PRs |
| O tipo já tem tarefa aberta | Só soma a ocorrência; não duplica a tarefa |

## Casos de borda
- GitHub fora do ar na hora do merge → bloqueia e diz que não conseguiu conferir.
- A trava falha por erro próprio num comando perigoso → bloqueia. Comando comum nunca é atrapalhado.
- PR aprovado de primeira → a retro registra "sem bloqueantes" em uma linha.
- O corpo do PR é editado → a conferência da tabela roda de novo, sem precisar de push.
- Dono rodando comandos no próprio terminal ou no site do GitHub → não é afetado.

## Fora do escopo
- Risco pelos arquivos alterados e merge automático.
- Limite de tamanho de PR e um PR por subtarefa.
- Testes automáticos de navegador (Playwright) no CI.
- Proteção contra um agente que tente burlar as travas de propósito: elas evitam engano.
- Reescrever PRs e testes antigos no formato novo.

## Critérios de aceite
- [ ] **Dado** um PR que muda código sem a tabela de prova **quando** o CI roda **então** fica vermelho e diz o que falta.
- [ ] **Dado** um PR que muda a conversa da IA sem teste de conversa nem "não se aplica" **quando** o CI roda **então** fica vermelho.
- [ ] **Dado** um PR que muda uma tela sem print nem "não se aplica" **quando** o CI roda **então** fica vermelho.
- [ ] **Dado** um PR só de documentação **quando** o CI roda **então** passa sem tabela.
- [ ] **Dado** o Claude Code **quando** um agente tenta disparar o CD **então** o comando é bloqueado.
- [ ] **Dado** o Claude Code **quando** um agente tenta o eval pago **então** o app pede a confirmação do dono.
- [ ] **Dado** um PR sem aprovação válida ou sem CI verde **quando** um agente tenta o merge **então** é bloqueado com o motivo.
- [ ] **Dado** um PR aprovado e com CI verde **quando** um agente tenta o merge **então** o app pede a confirmação do dono.
- [ ] **Dado** um tipo de bloqueante já registrado **quando** ele se repete **então** a retro cria uma tarefa `pos-revisao`, sem duplicar.
- [ ] **Dado** as instruções dos agentes **quando** procuro `evals.roteiro` ou "o merge publica" **então** não encontro nada.

## Questões em aberto
- Onde guardar os prints, já que o terminal não anexa imagem ao PR — suposição adotada: uma branch separada só de imagens, `evidencias`, que não entra na `main`. Os prints usam só a loja demo, sem dados de clientes.
- Ponto de partida da retro — suposição adotada: começa com os tipos das 21 reprovações já analisadas. O tipo "teste isolado que não pega o turno completo" entra como já resolvido por esta spec.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial, com as decisões do dono: clique no merge e no eval pago, CD sempre bloqueado, retro cria tarefa no Jira, prova em todo PR com código |
| 2026-12-21 | PRD aprovado pelo dono |
