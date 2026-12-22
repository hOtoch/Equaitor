# PRD 075 — Memória da pessoa

- **Status:** aprovado em 2026-12-21
- **Tech-spec:** [tech-spec.md](tech-spec.md)
- **Jira:** [EQ-484](https://otochpower.atlassian.net/browse/EQ-484)

## Pedido original
> EQ-484 memória

Roadmap "conversa mais humana", da avaliação da arquitetura da IA em 2026-12-18:

> "O que já sabemos" na mensagem de estado guarda só os campos da ficha. O que faz o cliente se sentir ouvido não fica em lugar nenhum: "é presente para a minha filha", "o meu atual trava muito", "uso para trabalho", "não quero gastar mais de 3 mil". O passo "Desejo" do método (ligar o aparelho ao uso que ele contou) depende disso.

## Problema
- **A IA esquece o que o cliente conta sobre si.** Fatos como "é pra minha filha", "o meu trava muito" ou "é presente de Natal" ficam só no histórico e se perdem numa conversa longa. Desde a spec 070, a IA lê a conversa e o estado do turno; o estado traz a ficha (aparelho, troca, data, pagamento), mas nada sobre a pessoa.
- **Uso e orçamento são guardados, mas a IA não os vê.** O sistema grava os dois, só que eles não aparecem no estado que a IA lê.
- **O vendedor e a equipe também não veem esses fatos.** Quem recebe o cliente na loja não sabe que o aparelho é presente nem qual era o problema do aparelho antigo.

Com isso, a IA não consegue ligar o aparelho ao que o cliente contou (o passo "Desejo" do método) e a conversa soa como formulário.

## Objetivo
A IA guarda os fatos que o cliente conta sobre si, com as palavras dele, e os usa para falar com ele como um bom vendedor. Os mesmos fatos chegam ao vendedor, ao painel e ao follow-up.

## Quem usa
- **Cliente final:** sente que foi ouvido.
- **Vendedor:** recebe o cliente já sabendo o contexto.
- **Dono e equipe:** veem o contexto no painel.

## Como deve funcionar
1. **O que a IA anota.** Quando o cliente conta algo sobre ele, a IA anota o fato com o trecho que ele escreveu:
   - para quem é ("é presente pra minha filha", "pra minha mãe");
   - o motivo da troca ou a dor do aparelho atual ("o meu trava muito", "a bateria não dura", "quebrou a tela");
   - uma data ou ocasião ("é pro aniversário dela no sábado", "presente de Natal", "recebo dia 5");
   - uma preferência pessoal ("não gosto de celular grande", "minha cor favorita é azul").
2. **Prova.** O sistema confere que o trecho foi mesmo escrito pelo cliente naquela mensagem. O que a IA deduziu não é anotado.
3. **Assuntos sensíveis.** Saúde, situação financeira pessoal, crise na família, religião, política e documentos não são anotados, mesmo que o cliente conte. A IA pode responder com empatia na hora, mas não registra.
4. **Bloco "Sobre o cliente".** A cada turno, a IA vê no estado os fatos anotados, mais o uso e o orçamento que o sistema já guarda.
5. **Retomar com naturalidade.** A IA retoma esses fatos sempre que couber, ligando-os ao que está dizendo ("pra fotos dos netos, a câmera dele é ótima"). A regra de não papaguear continua: nada de "você disse que..." ou "então a compra é para...".
6. **Correção.** Se o cliente corrigir ("na verdade é pra mim"), o fato antigo do mesmo tipo é trocado pelo novo. Vale para "para quem" e "ocasião", que têm um só valor; motivo e preferência acumulam até 3 cada (o cliente pode ter mais de um), e um novo empurra o mais antigo do tipo, como decidido na tech-spec.
7. **Fora da conversa.** Os fatos aparecem:
   - no aviso ao vendedor (WhatsApp), num trecho "Sobre o cliente";
   - no detalhe do lead no painel, num quadro "Sobre o cliente";
   - no follow-up: quando a IA retoma uma conversa parada, ela pode usar o contexto ("e aí, ainda pensando no presente da sua filha?").
8. **Decisões.** Nenhum desses fatos muda preço, etapa, troca ou qualquer outra decisão de negócio.

## Regras de negócio (com exemplos)
| Situação | Resultado esperado |
|---|---|
| Cliente: "quero um iphone pra minha filha, é presente de aniversário dela sábado" | Anota "para quem: minha filha" e "ocasião: aniversário dela sábado"; o bloco "Sobre o cliente" mostra os dois |
| Cliente: "o meu atual trava muito" | Anota "motivo/dor: o meu atual trava muito" |
| A IA tenta anotar "presente para a filha" sem o cliente ter falado de filha nem de presente | Não anota; a IA recebe o aviso de que o trecho não está na fala do cliente |
| Cliente: "minha mãe está internada, quero um celular pra ela falar com a gente" | Anota "para quem: minha mãe"; a internação não é anotada |
| Cliente corrige: "na verdade é pra mim" | "Para quem" passa a ser "pra mim"; o anterior sai |
| Ficha com uso "fotos" e orçamento até R$ 4.000 | O bloco "Sobre o cliente" mostra também o uso e o orçamento |
| Visita marcada ou acordo fechado | O aviso ao vendedor traz o "Sobre o cliente" |
| Follow-up de conversa parada | O texto do follow-up pode citar o contexto |

## Casos de borda
- **Muitos fatos.** Há um limite de fatos guardados e de tamanho de cada um. Passou do limite, sai o mais antigo, e o mais novo do mesmo tipo substitui o anterior.
- **Fato repetido.** O mesmo fato dito de novo não duplica.
- **Turno sem fala do cliente** (retomada, follow-up): nada é anotado.
- **Conversas antigas**, sem fatos guardados: o bloco mostra só uso e orçamento, se houver.
- **Mensagem de fechamento e ficha de confirmação.** São textos fixos do código e não mudam nesta spec; a IA retoma o contexto nas próprias mensagens.

## Fora do escopo
- Usar os fatos para decidir preço, recomendação, etapa ou troca.
- Mudar o texto fixo da ficha de confirmação e da mensagem de fechamento.
- Editar os fatos pelo painel (só leitura).
- Eval de naturalidade (EQ-486).
- Eval real sem o OK do dono.

## Critérios de aceite
- [ ] **Dado** a fala "é presente pra minha filha, aniversário dela no sábado" **quando** a IA anota "para quem" e "ocasião" com os trechos **então** os dois ficam guardados e aparecem no bloco "Sobre o cliente" do estado no turno seguinte.
- [ ] **Dado** um trecho que não está na fala do turno **quando** a IA tenta anotar **então** nada é gravado e a IA recebe o aviso.
- [ ] **Dado** um fato sensível (saúde, dinheiro pessoal, crise na família, religião, política, documento) **quando** a IA tenta anotar **então** nada é gravado.
- [ ] **Dado** um fato do mesmo tipo já guardado **quando** o cliente corrige **então** o novo substitui o antigo; o limite de fatos e de tamanho vale.
- [ ] **Dado** uso e orçamento na ficha **então** o bloco "Sobre o cliente" os mostra.
- [ ] **Dado** fatos guardados **então** eles aparecem no aviso ao vendedor, no detalhe do lead no painel e no contexto do follow-up.
- [ ] O eval de passo ganha casos em que a IA deveria retomar o contexto (presente, dor do aparelho atual), e o eval fake continua verde.
- [ ] **Teste do dono:** no simulador, conte "é presente pra minha filha" e "o meu trava muito"; a IA retoma isso com naturalidade no preço e na proposta, sem "você disse que...", e o painel mostra o quadro "Sobre o cliente".

## Questões em aberto
- **Limites.** Suposição: até 8 fatos, cada um com até 120 caracteres; um fato por tipo de "para quem" e "ocasião", e até 3 de "motivo/dor" e de "preferência".
- **Como reconhecer o assunto sensível.** Suposição: uma lista de palavras no domínio (saúde e doença, desemprego e dívida, separação e luto, religião, política, CPF/RG), como as outras listas de prova; o que escapar vira caso de melhoria.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial, com as respostas do dono: os quatro tipos de fato; conversa, aviso ao vendedor, painel e follow-up; só o que o cliente disse; sem assuntos sensíveis; retomar sempre que couber, sem papaguear |
| 2026-12-22 | Regra 6 explicita que motivo e preferência acumulam até 3 (como a tech-spec aprovada); três furos do filtro sensível fechados na integração |
