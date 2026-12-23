# Tech-spec 080 — Pedido que não é celular vai para um atendente

- **Status:** aprovado em 2026-12-23
- **PRD:** [prd.md](prd.md) · **Jira:** [EQ-627](https://otochpower.atlassian.net/browse/EQ-627) · tarefa simples (um operário, 1 commit)

## Solução
A IA reconhece o pedido e o código decide o que fazer com ele. Sem lista de palavras para ler a fala: o conferidor é o trecho que o cliente escreveu (como em `anotar_contexto`).

1. **Domínio** (`domain/transferencia.py`): `MotivoTransferencia.FORA_DE_CELULAR = "fora_de_celular"`, permitido à IA; `TipoForaDeCelular` (`outro_produto`, `acessorio`, `conserto`, `vender_usado`); função pura que decide `TRANSFERIR` ou `SO_AVISAR` a partir de "há compra em andamento" e "a IA já reassumiu".
2. **Ferramenta `chamar_vendedor`** (`ferramentas/fechamento.py`): parâmetros novos `tipo`, `trecho` e `quer_celular`, usados só nesse motivo. O código:
   - exige `trecho` na fala do turno (`memoria.trecho_na_fala`) ou em `estado.pedido_antes_do_nome` (o que ele escreveu antes de dizer o nome); sem isso, recusa;
   - **compra em andamento** = a IA disse que ele também quer um celular nesta mensagem (`quer_celular`), ou já havia, antes do turno, modelo ou aparelho na ficha, visita marcada ou acordo. O modelo citado só no pedido ("tela do iPhone 16") não conta e sai da ficha. Nela, ou com `ia_retornou`: guarda o pedido e só avisa; o resultado manda dizer que o atendente responde sobre isso e seguir o objetivo do turno (não encerra a rodada). Sem ela: transfere pelo caminho atual;
   - pedido igual já avisado (texto normalizado): não avisa de novo.
3. **Estado** (`agente/estado.py`): `pedidos_fora_de_celular: tuple[str, ...]` (até 5) e `aviso_fora_de_celular: tuple[str, ...]` (os trechos que o atendente ainda não recebeu). Estado antigo lê vazio. Sem migration.
4. **Turno** (`processar_conversa.py::_passar_ao_vendedor`): aviso pendente chama `avisar_sem_transferir` e é apagado só se o aviso saiu, como na visita (spec 073). `turno/objetivo.py`: a ferramenta só encerra a rodada quando transferiu.
5. **Aviso** (`handoff.py`): motivo legível "Pedido fora de celular: «trecho»"; na transferência e no aviso.
6. **Prompt** (`sistema_base.md`, lembrete em `prompt.py`, descrição da ferramenta): motivo novo; saem as linhas "Acessório" e "Só quer vender o usado" de "Nunca transfira". Registrar antes o celular pedido na mesma mensagem.
7. **Eval**: `roteiro_14_acessorio_t3` passa a exigir o aviso sem transferir; casos novos para iPad, conserto e venda do usado (transferem) e Samsung (não transfere).

## Critério → teste
| Critério | Teste |
|---|---|
| Sem compra: transfere e avisa o cliente | conversa (`@pytest.mark.conversa`): "boa tarde, vocês têm ipad?", nome, transferência |
| Com compra: avisa uma vez e segue | conversa: iPhone em negociação, "tem capinha pra ele?", repetição do pedido, venda continua |
| O aviso leva a fala | teste do resumo em `handoff` e na conversa |
| Outra marca, troca e brinde como hoje | testes atuais de brinde e troca; caso do eval com "tem Samsung?" |
| Decisão transferir ou avisar | domínio, tabela de casos |

## Arquivos (posse)
`domain/transferencia.py`, `agente/estado.py`, `agente/processar_conversa.py`, `agente/turno/objetivo.py`, `agente/ferramentas/{fechamento,__init__}.py`, `agente/prompt.py`, `templates/sistema_base.md`, `application/handoff.py`, `evals/passo/casos/`, testes e snapshots.

## Riscos
- **A IA não chamar a ferramenta** e responder sozinha, como hoje: o prompt e o eval cobrem; não há garantia pelo código.
- **Celular de outra marca tratado como outro produto:** o código não confere, porque o leitor de marca do catálogo confunde "Apple Watch" e "Galaxy Tab" com celular. A descrição da ferramenta diz que celular de qualquer marca não entra, e o eval mede.
- **A IA chamar cedo demais** quando o cliente pede celular e acessório juntos: a conversa seria transferida. A IA informa isso em `quer_celular`; o eval mede.
- **Limites conhecidos:** "uma vez por pedido" compara o texto (outra redação pode gerar outro aviso); "compra em andamento" exige um modelo na ficha e não vence; o aviso sem transferir chega pelo WhatsApp do atendente e não aparece no painel.
- **Mais conversas na fila** do vendedor. Se ele não responder no prazo da loja, a IA reassume, como já acontece.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-23 | Rascunho inicial |
| 2026-12-23 | Implementação: o aviso pendente guarda os trechos, não um sim/não; `chamar_vendedor` sai do modo estrito (limite de uniões do esquema), porque o código já confere motivo, tipo e trecho; o aviso sem transferir não chama a LLM para resumir |
| 2026-12-23 | Depois da 1ª rodada da revisão, por decisão do dono (EQ-628): `quer_celular`; o modelo citado no pedido não é compra; as notas de preço e a descrição do brinde separam o que não é celular; 3 casos novos no eval |
