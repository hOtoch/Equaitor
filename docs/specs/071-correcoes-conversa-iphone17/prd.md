# PRD 071 — Escolha mantida, usado só com o que o cliente disse e sem chamada repetida

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-544](https://otochpower.atlassian.net/browse/EQ-544)

## Pedido original
> essa conversa que tive localmente ficou bem ruim, verifique o que ocorreu
>
> (depois do diagnóstico) Merge e tarefa nova

## Problema
Conversa de teste do dono no simulador local em 2026-12-21, às 14:21, sobre o iPhone 17. O cliente se chama "Hugo" na conversa (anonimizado nos testes). O rastro de cada turno mostra quatro falhas:

1. **A pergunta sobre o seminovo apagou a escolha (turno 5).**
   - O cliente já tinha escolhido o iPhone 17 256GB preto lacrado e visto o preço. Depois perguntou "vocês não têm o 17 seminovo?".
   - Não há seminovo. A consulta ao estoque apagou da ficha a capacidade, a cor e o aparelho confirmado, mas a IA respondeu "o de 256GB preto que você escolheu está disponível".
   - Daí em diante o objetivo do turno voltou a pedir a capacidade e a cor. No turno 9 a IA perguntou "preto ou Mist Blue?" de novo, e o cliente respondeu "já disse preto".
2. **A IA inventou o estado do usado (turno 10).**
   - O cliente escreveu só "já disse preto". A IA registrou que a tela do iPhone 13 dele estava sem danos e respondeu "Certo, a tela está sem danos".
   - Ninguém tinha falado da tela. O código aceita a tela, a traseira, a carcaça e a bateria do usado sem conferir se o cliente disse alguma coisa. Para "tem troca" e "não tem troca" essa conferência já existe.
3. **Nota contraditória sobre a troca (turno 9).**
   - O estado avisou à IA que "o cliente não respondeu à pergunta da troca", mas no turno anterior ele tinha dito que dá um iPhone 13 na troca.
   - A nota sai sempre que a mensagem não fala de troca, mesmo com a troca já registrada.
4. **A mesma ferramenta foi chamada quatro vezes (turno 9).**
   - A IA registrou o mesmo "iPhone 13 256GB" quatro vezes seguidas, com os mesmos dados. Foram 6 chamadas à IA, e o turno custou o dobro.
   - Localmente já tinha acontecido uma vez em 2026-12-20.

Há ainda uma falha da própria IA, sem código envolvido: no turno 8 o cliente disse "pode ser em 3x" e a IA não registrou a forma de pagamento.

## Objetivo
O que o cliente já escolheu só muda quando ele muda de ideia. A ficha do usado só guarda o que ele disse. A IA não recebe nota que contradiz a ficha, nem repete a mesma ferramenta no mesmo turno.

## Quem usa
Cliente final no WhatsApp ou no webchat. A loja colhe o efeito: a ficha fica certa e o atendimento segue sem voltar atrás.

## Como deve funcionar
1. **Pergunta sobre outra condição.** O cliente pergunta por uma condição que a loja não tem (seminovo ou lacrado). A IA diz que não tem, e o que ele já tinha escolhido continua escolhido.
2. **Estado do usado.**
   - A IA só registra a tela, a traseira, a carcaça, a bateria, a câmera ou peça trocada quando o cliente falou daquela parte, ou quando respondeu à pergunta da IA sobre ela.
   - "Tá perfeito", "sem nada" ou "tudo ok", ditos sobre o aparelho, valem como sem danos para a tela, a traseira e a carcaça. A bateria continua sendo perguntada.
   - O que o cliente não disse não é gravado, e a IA é avisada para perguntar.
3. **Nota de pergunta sem resposta.** A nota só sai quando a informação ainda falta na ficha. Com a troca, a data ou a forma de pagamento já registradas, ela não sai.
4. **Chamada repetida.** Se a IA chamar de novo a mesma ferramenta, com os mesmos dados, no mesmo turno e sem nada ter mudado desde a chamada anterior, o sistema não executa de novo. A IA recebe "isso já foi feito, responda ao cliente".
5. **Pagamento esquecido.** O caso do "pode ser em 3x, mas tenho um iphone 13 pra dar de troca" vira um caso do eval de passo, para medir se a IA registra os dois.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Ficha com o iPhone 17 256GB preto lacrado confirmado; cliente pergunta "vocês não têm o 17 seminovo?"; não há seminovo | A IA diz que só tem lacrado; a ficha continua com 256GB, preto e o aparelho confirmado; o objetivo seguinte não pede capacidade nem cor |
| Ficha com o iPhone 17 256GB escolhido, sem cor; cliente pergunta por seminovo e não há | A ficha continua com 256GB; a IA diz que não tem seminovo |
| Última pergunta da IA sobre a cor; cliente responde "já disse preto"; a IA tenta gravar "tela sem danos" | A tela não é gravada; a IA recebe o aviso de que o cliente não falou da tela |
| IA perguntou "a tela tem algum trinco?"; cliente responde "não" | Grava tela sem danos |
| Cliente diz "a bateria tá 87%", sem pergunta da IA | Grava a bateria 87% |
| Cliente diz "meu 13 tá perfeito, sem nada", sem pergunta da IA | Pode gravar tela, traseira e carcaça sem danos; a bateria não |
| Cliente diz "meu 13 tá perfeito" e a IA tenta gravar a bateria em 100% | A bateria não é gravada |
| Troca já registrada (iPhone 13); a última resposta da IA perguntou a capacidade do usado; cliente responde "256 tbm" | Nenhuma nota "não respondeu à pergunta da troca" |
| Troca ainda não registrada; a IA perguntou da troca; cliente fala só da cor | A nota continua saindo, como hoje |
| No mesmo turno, a IA chama `registrar_usado` com iPhone 13 256GB e chama de novo com os mesmos dados | A 2ª chamada não executa; a IA recebe "já feito, responda ao cliente"; o rastro mostra a chamada como repetida |
| No mesmo turno, a IA consulta o preço, registra o pagamento em 3x e consulta o preço de novo com os mesmos dados | A 2ª consulta executa normalmente, porque a ficha mudou entre as duas |

## Casos de borda
- O cliente pede uma condição que não existe antes de escolher qualquer coisa: a IA diz que não tem e mostra o que existe. Nada escolhido muda; só o modelo que ele acabou de pedir entra, se a ficha ainda não tinha modelo ("tem o 17 seminovo?" na abertura grava o iPhone 17, como antes).
- O cliente diz, de fato, que quer trocar de escolha ("então quero o seminovo de 128"): a consulta grava a nova escolha, como hoje. A regra nova só cobre a condição que não existe.
- Na mesma chamada, a IA manda partes que o cliente disse e partes que ele não disse: grava as ditas, descarta as outras e avisa quais ficaram de fora.
- Turno sem fala do cliente (retomada do horário, volta do vendedor): as checagens do usado não se aplicam, como já acontece com "tem troca".
- Leitura de print ou foto do aparelho: segue o caminho que já existe (`registrar_leitura_imagem`), sem mudança.
- Chamada repetida que deu erro na 1ª vez: a 2ª executa, porque o erro pode ter sido corrigido.

## Fora do escopo
- Corrigir no código o pagamento esquecido. Ele só vira caso do eval de passo.
- Revisar como a IA classifica as próprias perguntas. Por exemplo, "qual a capacidade dele?", sobre o usado, conta como pergunta de capacidade do aparelho desejado.
- Mudar o desenho da spec 070, em que o estado vai só na 1ª chamada do turno.
- Rodar o eval real. Só com o OK do dono, como sempre.

## Critérios de aceite
- [ ] **Dado** a ficha da conversa de 2026-12-21 (iPhone 17 256GB preto lacrado confirmado) **quando** o cliente pergunta "voces nao tem o 17 seminovo?" e a IA consulta o seminovo **então** a ficha continua com 256GB, preto e o aparelho confirmado, e o resultado diz que não há seminovo.
- [ ] **Dado** a ficha da conversa de 2026-12-21 no turno 10 (última pergunta da IA sobre a cor) **quando** o cliente escreve "já disse preto" e a IA chama `registrar_usado` com a tela sem danos **então** a tela não é gravada e o resultado diz que o cliente não falou da tela.
- [ ] **Dado** uma fala que cita a parte ("a bateria tá 87%"), ou a resposta à pergunta da IA sobre aquela parte **quando** a IA registra **então** grava.
- [ ] **Dado** "meu 13 tá perfeito, sem nada" **quando** a IA registra tela, traseira e carcaça sem danos e a bateria em 100% **então** grava as três partes e não grava a bateria.
- [ ] **Dado** a conversa de 2026-12-21 no turno 9 (troca já registrada; a IA perguntou a capacidade do usado) **quando** o cliente responde "256 tbm" **então** não sai a nota "não respondeu à pergunta da troca".
- [ ] **Dado** a conversa de 2026-12-21 no turno 9 **quando** a IA chama `registrar_usado` (iPhone 13 256GB) quatro vezes com os mesmos dados **então** só a 1ª executa, as outras recebem "já feito, responda ao cliente", e o rastro marca as repetidas.
- [ ] **Dado** uma chamada igual a uma anterior do turno, mas com a ficha mudada entre as duas **então** executa normalmente.
- [ ] O eval de passo tem o caso "pode ser em 3x, mas tenho um iphone 13 pra dar de troca", e o eval fake continua verde.
- [ ] **Teste do dono:** a mesma conversa no simulador não perde o preto depois da pergunta do seminovo, e não inventa o estado da tela.

## Questões em aberto
- Que palavras contam como citar cada parte do usado (ex.: "vidro de trás" = traseira; "arranhado" = carcaça)? Suposição: uma lista no domínio, ao lado das que já existem para troca e pagamento (`evidencia.py`), com os termos comuns. Termos novos entram quando aparecerem em conversa real.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial, com as respostas do dono: a escolha fica como estava; "perfeito" vale para tela, traseira e carcaça; pagamento esquecido vira caso do eval |
| 2026-12-21 | Implementada (EQ-545 a EQ-549); o caso do eval ficou "desejável" (mede sem bloquear o eval) |
| 2026-12-21 | Revisão 1 do PR #509: com a condição inexistente e a ficha ainda sem modelo, o modelo pedido entra na ficha |
