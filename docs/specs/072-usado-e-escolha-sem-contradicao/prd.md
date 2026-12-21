# PRD 072 — Usado e escolha sem contradição

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-550](https://otochpower.atlassian.net/browse/EQ-550) (com EQ-551 e EQ-555)

## Pedido original
> vamos resolver essa 550 e 551, que sao as que mais pesam na conversa

Os dois pontos vieram da revisão do PR #509 (spec 071). A EQ-555, o teste de outra condição com a ficha em outro aparelho, entra junto.

## Problema
1. **"Não registrado" para o que já está na ficha (EQ-550).**
   - Desde a spec 071, `registrar_usado` só grava uma parte do usado (tela, traseira, carcaça, bateria, câmera, peça trocada) quando há prova na fala do cliente. Sem prova, a IA recebe "O cliente não falou de tela: isso não foi gravado".
   - Quando a IA reenvia uma parte que já está na ficha, com o mesmo valor (o que ela faz com frequência), o aviso sai do mesmo jeito.
   - Exemplo: a tela foi registrada como sem danos no turno anterior. O cliente diz "a bateria tá 85%" e a IA manda a tela e a bateria. O resultado diz que a tela não foi gravada, enquanto o estado da IA diz que a tela está sem danos.
   - Essa contradição pode levar a IA a perguntar da tela de novo.
2. **A pergunta sobre outro modelo derruba a confirmação (EQ-551).**
   - O cliente confirmou o iPhone 17 256GB preto e pergunta "e o 15 seminovo, tem?". Não há 15 seminovo.
   - Desde a spec 071, a ficha continua no 17, mas o aparelho confirmado cai.
   - A próxima consulta trata o 17 como não confirmado, e a IA pode pedir a confirmação de novo.

## Objetivo
O resultado das ferramentas não contradiz a ficha. Uma pergunta sobre outro aparelho não desfaz o que o cliente já confirmou.

## Quem usa
Cliente final no WhatsApp ou no webchat. A loja colhe o efeito: a ficha fica certa e o atendimento não volta atrás.

## Como deve funcionar
1. A IA reenvia uma parte do usado com o mesmo valor que já está na ficha: nada muda e não sai aviso de "não registrado" para ela.
2. A IA manda, sem prova, uma parte com valor diferente do que está na ficha: não grava e sai o aviso, como hoje.
3. O cliente, com um aparelho já escolhido, pergunta por uma condição que não existe de outro modelo: a IA diz que não tem e mostra o que há daquele modelo. O aparelho escolhido continua escolhido e confirmado. A escolha só muda se ele disser que quer o outro.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Ficha com tela sem danos; última pergunta da IA sobre a bateria; cliente "a bateria tá 85%"; IA manda tela sem danos e bateria 85 | Grava a bateria 85%; a tela continua sem danos; nenhum "não registrado" |
| Ficha com tela sem danos; cliente fala só da bateria; IA manda tela **danificada** | A tela não muda; sai "não registrado: tela" |
| Ficha sem a tela; cliente fala só da bateria; IA manda tela sem danos | A tela não é gravada; sai "não registrado: tela" (como hoje) |
| iPhone 17 256GB preto confirmado; cliente "e o 15 seminovo, tem?"; não há 15 seminovo | A IA diz que não há 15 seminovo e mostra o que há do 15; a ficha continua no 17 256GB preto, **confirmado** |
| iPhone 16 escolhido, ainda sem confirmar; cliente pergunta "tem o 17 seminovo?"; não há | A ficha continua no 16 como estava; a etapa mostra o que há do 17 |
| Ficha vazia; cliente "tem o 17 seminovo?"; não há | O iPhone 17 entra na ficha (já é assim desde a 071) |

## Casos de borda
- O cliente diz de fato que quer o outro modelo ("então quero o 15 lacrado"): a consulta grava a nova escolha, como hoje.
- A IA reenvia várias partes, umas iguais à ficha e outras sem prova e diferentes: só as diferentes entram no "não registrado".
- Turno sem fala do cliente: tudo vale, como hoje.

## Fora do escopo
- Os falsos positivos de palavras (EQ-553) e as imprecisões da documentação (EQ-552).
- O teste da chamada repetida com as ferramentas reais (EQ-554).
- Eval real.

## Critérios de aceite
- [ ] **Dado** a ficha com a tela sem danos e a fala "a bateria tá 85%", depois da pergunta da bateria, **quando** a IA registra a tela sem danos e a bateria 85 **então** grava a bateria, a tela continua igual e o resultado não tem "não registrado".
- [ ] **Dado** a ficha com a tela sem danos e uma fala sem a tela **quando** a IA registra a tela danificada **então** a tela não muda e o resultado traz "não registrado: tela".
- [ ] **Dado** o iPhone 17 256GB preto confirmado **quando** o cliente pergunta "e o 15 seminovo, tem?" e não há **então** a ficha continua no 17 256GB preto, com o aparelho confirmado, e o resultado diz que não há 15 seminovo.
- [ ] **Dado** o iPhone 16 escolhido sem confirmar **quando** o cliente pergunta "tem o 17 seminovo?" e não há **então** a ficha continua no 16 como estava.
- [ ] Eval fake verde.

## Questões em aberto
- Nenhuma.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial; decisão do dono: a pergunta sobre outro modelo mantém o aparelho confirmado |
