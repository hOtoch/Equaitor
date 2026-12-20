# Tech-spec 068 — Assunto da pergunta sem falsos positivos

- **Status:** aprovado em 2026-12-20
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa simples
- **Branch:** `task/068-assunto-da-pergunta`

## Resumo da solução
O classificador `domain/assunto_pergunta.py` passa a devolver **todos** os assuntos livres que a pergunta cita (`assuntos_da_pergunta`, em ordem natural), depois de tirar expressões neutras ("dia a dia", "de novo", "bom dia"). "pra que" e "para que" deixam de valer como uso. O verificador do turno (`turno/objetivo.py`) só acusa `FORA_DO_CONJUNTO` quando **nenhum** assunto citado é permitido e algum dos que estão fora não foi trazido pelo cliente. O assunto escolhido é o preferido, se ele foi citado; senão, a primeira alternativa citada. A checagem do eval `pergunta_no_conjunto` usa as mesmas regras, inclusive a exceção do cliente. A EQ-524 fecha sem código.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `assuntos_da_pergunta(texto) -> tuple[Passo, ...]`; expressões neutras; `assunto_da_pergunta` mantido como o primeiro de `assuntos_da_pergunta` | `backend/app/domain/assunto_pergunta.py` |
| application | `_assunto_fora_do_conjunto`, `assunto_escolhido` (e por tabela `passo_perguntado`) com todos os assuntos | `backend/app/application/agente/turno/objetivo.py` |
| evals | `_pergunta_no_conjunto` com todos os assuntos e a exceção do cliente (`turno.cliente`) | `backend/evals/passo/checagens_turno.py` |
| adapters / infra / frontend / prompt | nada | — |

## Contratos
```python
# domain/assunto_pergunta.py
def assuntos_da_pergunta(texto: str) -> tuple[Passo, ...]:
    """Os passos livres citados, na ordem natural (_ORDEM), sem repetir; () se nenhum.
    Antes de procurar, tira as expressoes neutras (_NEUTRAS: "dia a dia", "de novo", "bom dia")."""

def assunto_da_pergunta(texto: str) -> Passo | None:
    """O primeiro de assuntos_da_pergunta, ou None (mantido para quem ja usa)."""
```
- `_ORDEM`: o `USO` fica só com `usar|uso` (saem `pra que`/`para que`, que aparecem em justificativas).
- Regras do conjunto (as mesmas no verificador e no eval), com `citados = assuntos_da_pergunta(última pergunta real)` e `permitidos = {preferido} ∪ alternativas`:
  - preferido não livre, sem pergunta ou `citados` vazio → passa;
  - algum de `citados` em `permitidos` → passa;
  - `fora` = os citados que o cliente não trouxe (`assuntos_da_pergunta` de cada texto do cliente); `fora` vazio → passa; senão `FORA_DO_CONJUNTO`, e a nota cita `fora[0]`.
- `assunto_escolhido(objetivo, texto)`: preferido livre e citado → o preferido; senão, o primeiro de `citados` que é alternativa; senão `None`. O `passo_perguntado`, o `passo_adiado` e as marcas `nome_perguntado`/`uso_perguntado` já seguem `assunto_escolhido` (spec 067) e não mudam.
- Eventos e estado: sem mudança (`assunto_escolhido` no evento `objetivo_do_turno` continua um passo ou `None`).

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "usar o celular no dia a dia" com alternativa uso: sem reescrita, uso marcado | `tests/unit/domain/test_assunto_pergunta.py::test_dia_a_dia_e_uso_nao_data`; `tests/unit/agente/turno/test_objetivo_alternativas.py::test_uso_no_dia_a_dia_passa_e_e_o_escolhido`; `tests/unit/application/agente/test_processar_alternativas.py::test_uso_no_dia_a_dia_marca_uso_perguntado` | unit |
| "de novo as opções de cor" e "o preto de 256GB ou o azul?" com preferido cor: sem reescrita | `test_assunto_pergunta.py::test_de_novo_nao_e_condicao`, `::test_cor_e_capacidade_na_mesma_pergunta`; `test_objetivo_alternativas.py::test_dois_assuntos_passa_se_um_e_permitido` | unit |
| justificativa "pra que eu já te passe o valor" + capacidade: sem reescrita | `test_assunto_pergunta.py::test_pra_que_de_justificativa_nao_e_uso`; `test_objetivo_alternativas.py::test_justificativa_pra_que_nao_reescreve` | unit |
| troca antes do preço: uma reescrita | `test_objetivo_alternativas.py` (o teste de `FORA_DO_CONJUNTO` da spec 067 continua verde) | unit |
| preferido data e alternativa capacidade citados juntos: escolhido = data, nada adiado | `test_objetivo_alternativas.py::test_preferido_citado_vence_a_alternativa`; `test_processar_alternativas.py::test_preferido_citado_nao_adia` | unit |
| eval: assunto trazido pelo cliente passa | `tests/unit/evals/passo/test_checagens_turno.py::test_pergunta_no_conjunto_assunto_do_cliente_passa`, `::test_pergunta_no_conjunto_dois_assuntos_um_permitido` | unit |
| EQ-524 fecha sem código | fechada no Jira em 2026-12-20, com o motivo | — |

Os nomes dos testes são indicativos; o operário pode ajustá-los, desde que cada critério tenha o seu.

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Assunto da pergunta sem falsos positivos | — | — | `backend/app/domain/assunto_pergunta.py`, `backend/app/application/agente/turno/objetivo.py`, `backend/evals/passo/checagens_turno.py` e os testes acima | [EQ-525](https://otochpower.atlassian.net/browse/EQ-525) |

**Arquivos compartilhados e dono por onda:** nenhum (sem dependência, migration ou OpenAPI).

Tarefa simples apesar de tocar 3 pastas: são ~100 linhas, o contrato e os dois usuários mudam juntos e dividir criaria uma onda só para uma função.

## Riscos e decisões
- Com "passa se um assunto é permitido", a IA pode juntar um assunto fora da hora a um permitido numa pergunta só ("qual capacidade e já tem aparelho pra troca?") → a regra de uma pergunta só (spec 066) já pega a maioria dos casos com dois pontos de interrogação. Na pergunta única com os dois assuntos, aceitamos (decisão do dono).
- `assunto_da_pergunta` continua existindo, para não mexer em quem só precisa de um assunto. Os três usos de hoje passam para `assuntos_da_pergunta`.
- A lista de expressões neutras é curta e cresce por caso real (PRD, questões em aberto).
- EQ-524: a abertura fixa (spec 056, `turno/abertura.py`) marca `nome_perguntado` na 1ª resposta quando não há nome. A regra `pede_nome` do `decidir` só age em conversa que não passou pela abertura (voltou do vendedor sem nome). Não muda.

## Fora do escopo técnico
- Classificação por LLM; mudanças no prompt, no decisor (`proximo_passo.py`) ou nos casos do eval de passo.
- Itens 1, 3 e 4 da EQ-526.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-20 | Rascunho inicial |
| 2026-12-20 | Implementada (EQ-525, PR em revisão). O controle negativo do caso `alternativas_cartao_depois_do_preco_t4` no teste do eval passou da cor (o cliente disse "preto") para a data, por causa da exceção do cliente |
