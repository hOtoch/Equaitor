# Tech-spec 077 — A oferta vem antes da ficha

- **Status:** aprovado em 2026-12-22
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-608](https://otochpower.atlassian.net/browse/EQ-608))
- **Branch:** `task/077-oferta-antes-da-ficha`

## Resumo da solução
`calcular_proposta` passa a ter duas saídas. Sem o aceite daquele valor, devolve a **oferta** (o valor na forma escolhida, em `texto_pronto`) e o passo `ACEITA_OFERTA`, com a pergunta "Vamos prosseguir com essa oferta?". Com o aceite, devolve a **ficha**, como hoje. O código decide se houve aceite, a partir da fala e do valor já dito. O desconto usa o mesmo caminho e é calculado na forma de pagamento que o cliente perguntou. O tamanho do desconto sai de todo texto ao cliente e do que a IA recebe; continua no rastro, no estado e no resumo do vendedor.

## Arquitetura
| Camada | O que entra | Arquivos (em `backend/app/`) |
|---|---|---|
| domain | `quer_fechar`, `forma_perguntada` | `domain/aceite_da_oferta.py` (novo) |
| domain | pergunta nova do passo `ACEITA_OFERTA`; regra 7 do decisor com a oferta | `domain/proximo_passo.py`, `domain/assunto_pergunta.py` |
| application | `aceita_oferta` | `application/agente/aceite.py` |
| application | campo `oferta` no estado e a queda dele quando a ficha muda | `application/agente/estado.py`, `ferramentas/_comum.py` |
| application | oferta ou ficha; desconto e concorrente na forma perguntada | `ferramentas/negociacao.py`, `ferramentas/concorrente.py`, `ferramentas/fechamento.py` |
| application | tamanho do desconto fora dos textos e do que vai à IA | `acordo.py`, `ferramentas/preco.py`, `ferramentas/compra.py`, `prompt.py`, `processar_conversa.py`, `turno/valores.py` |
| application | ganchos e prompt | `turno/objetivo.py`, `turno/desconto_pedido.py`, `turno/preco_pedido.py`, `templates/sistema_base.md` |

## Contratos
```python
# domain/aceite_da_oferta.py (puro)
class FormaPerguntada(StrEnum):
    A_VISTA = "a_vista"   # "à vista", "no pix", "em dinheiro"
    DEBITO = "debito"
    CREDITO = "credito"   # "em 5x", "parcelado em 5 vezes"

@dataclass(frozen=True, slots=True)
class PedidoDeForma:
    forma: FormaPerguntada
    parcelas: int | None = None

def forma_perguntada(fala: str) -> PedidoDeForma | None:
    """A única forma de pagamento citada. None sem forma, com duas ("à vista ou em 5x?") ou negada."""

def quer_fechar(fala: str) -> bool:
    """"fecho no pix", "vou levar", "pode fechar em 5x". Falso com pergunta, negação,
    condição ("se fizer...") ou pedido de desconto. Só a forma ("pix") não é fechar."""

# application/agente/aceite.py
def aceita_oferta(fala: str, forma: PedidoDeForma | None) -> bool:
    """`parece_aceite`, tirando da fala a forma da própria oferta ("pode ser em 5x" aceita a oferta
    em 5x; "pode ser em 10x" não), ou `quer_fechar` com a mesma forma ou sem forma."""

# application/agente/estado.py
oferta: dict[str, Any] | None = None   # {"proposta": ..., "rodada": ...}; estado antigo lê igual

# domain/proximo_passo.py, em SituacaoTurno
oferta_no_ar: bool = False
oferta_aceita: bool = False
ficha_mostrada: bool = False
```

**`calcular_proposta`, com a ficha completa:**
| Situação | Saída |
|---|---|
| A ficha desta mesma proposta já foi mostrada | Ficha, como hoje |
| Há oferta igual, de uma rodada anterior, e `aceita_oferta(fala)` | Ficha |
| `quer_fechar(fala)` e o valor da forma escolhida está em `valores_ditos` | Ficha |
| Qualquer outra | Oferta: `status: "oferta"`, `texto_pronto`, `frase_reserva`, passo `ACEITA_OFERTA`; grava `estado.oferta` |

- "Igual" usa `mesma_proposta`: preço, forma, parcelas, desconto ou aparelho diferentes viram oferta nova.
- `texto_pronto` reaproveita `_valores` do acordo: "Com o seu iPhone 13 Pro Max 128GB na troca, fica *5x de até R$ 755,01 no cartão (total até R$ 3.775,05)*." O aviso do orçamento entra depois. A pergunta vem do passo, uma só. A IA pode adaptar o tom, sem mudar valores.
- `_sem_confirmacao_velha` derruba a `oferta` junto com a `confirmacao`.
- `confirmar_pedido` não muda: exige a ficha mostrada numa rodada anterior. A mensagem de recusa passa a citar a oferta.
- `sugerir_upgrade` continua só depois da ficha.

**Decisor (regra 7, ficha completa):** pedido confirmado ou acordo → nada; ficha mostrada → `FICHA_CORRETA`; oferta no ar sem aceite → `ACEITA_OFERTA`; oferta aceita ou ainda não feita → chamar `calcular_proposta`. A linha do estado que hoje diz "PODE chamar calcular_proposta agora e mostrar a ficha" passa a descrever esses dois passos.

**Forma perguntada no desconto:** `liberar_desconto` e `comparar_concorrente` leem `forma_perguntada(fala)`. Com uma forma que a loja aceita, gravam essa forma na ficha e calculam nela; à vista grava Pix. Antes da ficha completa, o texto traz só essa forma, em vez de "à vista ou até 12x". Com a oferta ou a ficha no ar, o valor novo vira a `oferta`.

**Tamanho do desconto:**
- Textos: sai a linha "Desconto:" da ficha e do fechamento, "Consegui um desconto de", "Consigo R$ X de desconto", "Tudo já com o desconto de" e "você ganha R$ X de desconto". Entram "Consigo melhorar pra você: ..." e "você ganha uma condição especial, que já entra no valor final".
- Resultados: um filtro no mesmo ponto do `sem_frase_reserva` tira da cópia que vai à IA as chaves do desconto (`desconto`, `desconto_total`, `desconto_liberado_agora`, `desconto_aplicado`, `desconto_oportunidade.valor`). O rastro e a tela "Qualidade da IA" continuam com o resultado inteiro.
- Estado do turno: "Desconto já liberado: R$ 50,00" vira "Já há desconto no valor; não diga de quanto".
- Eval: `desconto_dentro_do_teto` lê o bloco `desconto` na cópia que vai à IA e ficaria sem conferir nada. O eval passa a ler o resultado inteiro das ferramentas (T4).
- Conferência de valores: o desconto deixa de ser origem permitida. Se a IA escrever o número, a resposta é corrigida.

- Endpoints, tela do painel e banco: nada muda.

## Dados e migrations
Nenhuma. `oferta` entra no JSON do estado, com padrão `None`.

## Critério de aceite → teste
Caminhos a partir de `backend/`.

| Critério (PRD) | Teste | Tipo |
|---|---|---|
| A conversa de 2026-12-22: 5x, à vista com desconto, "sim", ficha no Pix | `tests/unit/application/agente/test_conversa_oferta.py::test_oferta_antes_da_ficha` | conversa |
| "mas e à vista?" traz a oferta no Pix, sem ficha | `tests/unit/application/agente/test_conversa_oferta.py::test_a_vista_responde_so_o_pix` | conversa |
| Nenhuma ficha sem aceite; valor que mudou pede oferta nova | `tests/unit/agente/ferramentas/test_oferta.py` (parametrizado) | unit |
| "Fecho no pix" com o valor dito vai à ficha; só "pix" e "fecho em 5x" sem o valor dito, não | `tests/unit/agente/ferramentas/test_oferta.py::test_quem_ja_aceitou` | unit |
| Fechar, simular, forma única, duas formas, negação | `tests/unit/domain/test_aceite_da_oferta.py` | unit |
| Desconto e concorrente na forma perguntada; a ficha fica com o Pix | `tests/unit/agente/ferramentas/test_negociacao.py`, `test_negociacao_sem_ficha.py`, `test_concorrente.py` | unit |
| Nenhum texto do sistema e nenhum resultado à IA com o tamanho do desconto | `tests/unit/application/agente/test_desconto_sem_tamanho.py` (novo) | unit |
| O vendedor continua com o desconto | `tests/unit/application/agente/test_desconto_sem_tamanho.py::test_resumo_do_vendedor` | unit |
| Conversa já com a ficha mostrada segue e confirma | `tests/unit/application/agente/test_processar_confirmacao.py` | unit |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Aceite da oferta, forma perguntada e decisor | 1 | — | `domain/aceite_da_oferta.py`, `domain/proximo_passo.py`, `domain/assunto_pergunta.py`, `application/agente/aceite.py` e os testes deles | [EQ-609](https://otochpower.atlassian.net/browse/EQ-609) |
| T2 | Tamanho do desconto fora dos textos e do que a IA lê | 1 | — | `acordo.py`, `ferramentas/preco.py`, `ferramentas/compra.py`, `prompt.py`, `processar_conversa.py`, `turno/valores.py`, testes e snapshots deles, `test_desconto_sem_tamanho.py` | [EQ-610](https://otochpower.atlassian.net/browse/EQ-610) |
| T3 | Oferta antes da ficha e desconto na forma perguntada | 2 | T1, T2 | `estado.py`, `ferramentas/_comum.py`, `negociacao.py`, `concorrente.py`, `fechamento.py`, `turno/objetivo.py`, `prompt.py` (linhas da proposta), `processar_conversa.py`, testes deles, `test_oferta.py`, casos do eval que esperavam a ficha direto (`cenario_exemplo_oficial_t4`, `cenario_pergunta_parcelas_nao_fecha_t2`, `roteiro_12_troca_t3` e o de WhatsApp) | [EQ-611](https://otochpower.atlassian.net/browse/EQ-611) |
| T4 | Ganchos, prompt, conversa e eval | 3 | T3 | `turno/desconto_pedido.py`, `turno/preco_pedido.py`, `templates/sistema_base.md`, snapshots do prompt, `test_conversa_oferta.py`, 2 casos novos em `evals/passo/casos/`, `evals/conversa.py` e `evals/passo/executor.py` (resultado inteiro das ferramentas) e os testes deles | [EQ-612](https://otochpower.atlassian.net/browse/EQ-612) |

**Arquivos compartilhados e dono por onda:** `prompt.py` e `processar_conversa.py` são da T2 na onda 1 e da T3 na onda 2. Os snapshots do prompt são da T2 na onda 1 e da T4 na onda 3.

## Riscos e decisões
- **Uma mensagem a mais antes de fechar.** É o que o dono pediu. Quem já disse que fecha pula a oferta.
- **A IA não chamar `calcular_proposta` depois do "sim"** → o decisor manda chamar, e o verificador do objetivo já cobra.
- **`consultar_preco` manda dizer Pix e parcelado juntos** → no pedido de uma forma só, a T4 ajusta o gancho para valer o texto da oferta.
- **A IA deduzir o desconto pela diferença de preços** → ela não faz contas, e a conferência de valores barra o número.
- **Muitos testes citam "R$ 50,00 de desconto"** → mudam com o texto; nenhum teste de cálculo muda.
- Decisão: a frase "Vamos prosseguir com essa oferta?" substitui "Fechamos assim?" em todos os usos do passo, inclusive na cor mais barata.

## Fora do escopo técnico
- `calcular_pagamento`, degraus, teto e `valor_negociado`.
- Painel, resumo do vendedor e pedido ao ERP.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-22 | Rascunho inicial |
| 2026-12-22 | Onda 1: `sem_a_forma` entra no domínio, usada por `aceita_oferta`; `assunto_pergunta.py` não precisou mudar; a checagem do teto no eval passa a ler o resultado inteiro (T4) |
| 2026-12-22 | Onda 2: a oferta não leva a frase de pré-avaliação (ela continua na ficha, que sempre sai antes da confirmação); `SituacaoTurno.proposta_apresentada` saiu; a fumaça `fecha_acordo_pix` ganhou o turno do aceite; na comparação com concorrente, a forma citada pelo cliente também vira a da oferta |
| 2026-12-22 | Onda 3: a resposta que faz a oferta tem de trazer o valor dela (se a IA ignorar a reescrita, o código põe o `texto_pronto`; a pergunta nunca é colada) e perguntar se o cliente a aceita; o eval guarda o resultado inteiro das ferramentas só para as checagens do teto; `calcular_proposta` também lê a forma perguntada na fala, como o desconto; o prompt está no teto de tamanho (31.032 de 31.040 caracteres) |
| 2026-12-22 | Revisão, rodada 1: oferecer a cor mais barata derruba a oferta anterior, e o "sim" a ela troca o aparelho e traz oferta nova (`cor_barata_oferecida` no estado, sem migration); pergunta sobre o desconto já dado não libera outro; número solto depois de "em" só é parcela no fim da oração ou antes de palavra de pagamento |
| 2026-12-22 | Revisão, rodada 2: a cor mais barata fica em aberto até o cliente aceitar, recusar ou ouvir outra oferta (gancho de entrada `cor_mais_barata.antes`), e a oferta passa a dizer a cor; o número solto depois de "em" é parcela, salvo data, prazo ou coisa contada; mais formas da pergunta sobre o desconto já dado |
| 2026-12-22 | Revisão, rodada 3, com decisão do dono: sai a troca automática do aparelho. Depois de oferecida a cor mais barata, a oferta anterior cai e, se o cliente aceita sem dizer a cor, a IA pergunta qual das duas; quem troca o aparelho é `confirmar_item`. Pedido já confirmado não muda. "Fecho em dez", "em até 10", "em 10 parcelinhas" e "em 10 meses" não aceitam a oferta em outra quantidade |
| 2026-12-22 | Revisão, rodada 4: a pergunta das duas cores chega à IA como objetivo do turno (o decisor a descartava porque a ficha já tinha aparelho), a resposta que não pergunta a cor é reescrita, o estado deixa de mandar enviar a oferta ou a ficha enquanto a cor está em dúvida, e "o mais barato" escolhe a cor oferecida |
