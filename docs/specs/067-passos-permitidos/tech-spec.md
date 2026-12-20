# Tech-spec 067 — Passos permitidos: o código diz o que pode, a IA escolhe o melhor

- **Status:** aprovado em 2026-12-19 · implementado em 2026-12-19 (PR em revisão)
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-482; subtarefas EQ-521 a EQ-523)
- **Branch:** `task/067-passos-permitidos`

## Resumo da solução
O decisor (`domain/proximo_passo.decidir`) continua escolhendo o passo preferido do mesmo jeito. Depois, uma função pura
calcula até 2 **alternativas** entre os passos livres pendentes, quando o preferido também é livre e não está travado.
O `Objetivo` passa a levar as alternativas (cada uma com a sua pergunta-modelo) e o texto do objetivo as oferece à IA.
Um classificador de domínio reconhece o assunto da pergunta da IA pelas palavras. O verificador do objetivo pede uma
reescrita quando o assunto reconhecido não está no conjunto (preferido + alternativas); assunto não reconhecido passa.
No fim do turno, se a IA perguntou uma alternativa, o preferido fica guardado como `passo_adiado` e volta como preferido
no turno seguinte (o mecanismo de adiado já existe).

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `PASSOS_LIVRES`; `SituacaoTurno.preco_dito` (com padrão); `Alternativa(passo, pergunta_modelo)`; `Objetivo.alternativas`; `alternativas_do_turno(s, preferido)`; `texto_do_objetivo` com as alternativas | `domain/proximo_passo.py` |
| domain | `assunto_da_pergunta(texto) -> Passo \| None` (palavras-chave por passo livre) | `domain/assunto_pergunta.py` (novo) |
| application (turno) | `montar_situacao` preenche `preco_dito`; `falta_do_objetivo` e `falta` com `FORA_DO_CONJUNTO`; nota de reescrita | `turno/objetivo.py` |
| application (laço) | `_fechar_objetivo`: pergunta sobre uma alternativa → `passo_adiado` = o preferido; evento `objetivo_do_turno` com `alternativas` e `assunto_escolhido` | `processar_conversa.py` |
| agente (prompt) | "Escute": o objetivo pode trazer alternativas; escolha a que encaixa no que o cliente disse; uma pergunta só | `templates/sistema_base.md`, snapshots |
| eval | casos com mais de uma resposta boa; checagem `pergunta_no_conjunto` | `evals/passo/checagens_turno.py`, `evals/passo/casos/` |

## Contratos
```python
# backend/app/domain/proximo_passo.py
PASSOS_LIVRES: Final[frozenset[Passo]] = frozenset({
    Passo.NOME, Passo.USO, Passo.DATA, Passo.CAPACIDADE, Passo.CONDICAO, Passo.COR,
    Passo.TROCA, Passo.PAGAMENTO_TIPO,
})
MAX_ALTERNATIVAS: Final = 2

@dataclass(frozen=True, slots=True)
class Alternativa:
    passo: Passo
    pergunta_modelo: str

# SituacaoTurno ganha (com padrão): preco_dito: bool = False
# Objetivo ganha: alternativas: tuple[Alternativa, ...] = ()

def alternativas_do_turno(s: SituacaoTurno, preferido: Objetivo) -> tuple[Alternativa, ...]:
    """Até MAX_ALTERNATIVAS passos livres pendentes, na ordem natural, diferentes do preferido.
    Vazio quando o preferido não é livre, vem do preço travado (detalhe motivo=preco), é o adiado
    de uma parada, ou quando não há outro livre pendente."""

# backend/app/domain/assunto_pergunta.py
def assunto_da_pergunta(texto: str) -> Passo | None:
    """O passo livre de que a pergunta trata, pelas palavras (sem acento, minúsculas); None se não
    reconhece. Mais de um assunto reconhecido: o primeiro na ordem natural."""
```
- **Quem é alternativa** (`alternativas_do_turno`), na ordem natural e só se pendente:
  - `NOME`: nome não conhecido e não perguntado;
  - `USO`: uso não dito e não perguntado (só antes do modelo escolhido ou no ritmo consultivo, como a regra do uso de hoje);
  - etapa do aparelho: só a **próxima** (capacidade em aberto → `CAPACIDADE`; condição/cor só se forem o preferido ou o
    candidato do estoque deste turno; nunca duas etapas do aparelho no conjunto);
  - `DATA`: modelo conhecido e data em aberto;
  - `TROCA` e `PAGAMENTO_TIPO`: só com `preco_dito` (o preço já saiu ao cliente).
  O preferido nunca entra como alternativa de si mesmo.
- **Assuntos** (`assunto_da_pergunta`, palavras sem acento): `COR` (cor, preto/branco/azul...); `CAPACIDADE` (gb,
  armazenamento, memoria, capacidade); `CONDICAO` (novo, seminovo, lacrado); `DATA` (quando, data, dia, semana, comprar);
  `TROCA` (troca, aparelho atual, usado, dar na troca); `PAGAMENTO_TIPO` (pagamento, pix, cartao, parcel, debito, a vista);
  `NOME` (seu nome, te chamar, como posso); `USO` (usar, uso, pra que, para que). As listas exatas ficam no código, com testes.
- **Verificador** (`turno/objetivo.falta_do_objetivo`): depois das checagens de hoje, se há pergunta real e
  `assunto_da_pergunta(última pergunta)` é um passo livre fora de {preferido} ∪ alternativas → `FORA_DO_CONJUNTO`, com a nota
  "a sua pergunta é sobre <assunto>, que ainda não é a hora; pergunte sobre <preferido ou alternativas>". Não age em
  mensagem pronta nem onde a pergunta é proibida.
- **Preferido de volta**: em `_fechar_objetivo`, se `assunto_da_pergunta` da resposta é uma alternativa, `passo_adiado` passa
  a ser o candidato do preferido (o `decidir` já o devolve como preferido no turno seguinte, e `ja_resolvido` o derruba se o
  cliente já respondeu).
- **Eventos**: `objetivo_do_turno` ganha `alternativas: list[str]` e `assunto_escolhido: str | None`; `objetivo_nao_cumprido`
  ganha a falta `fora_do_conjunto`.

## Dados e migrations
Nenhuma migration. O `passo_adiado` já existe no estado.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Preferido livre + livres pendentes → até 2 alternativas | `tests/unit/domain/test_proximo_passo_alternativas.py` | unit |
| Passo travado → sem alternativas | idem (preço travado, usado, escolher opção, concorrente, paradas) | unit |
| Troca/pagamento só depois do preço | idem | unit |
| Só a próxima etapa do aparelho | idem | unit |
| Assunto da pergunta reconhecido/não reconhecido | `tests/unit/domain/test_assunto_pergunta.py` | unit |
| Alternativa escolhida: sem reescrita; preferido volta | `tests/unit/agente/turno/test_objetivo_alternativas.py`; `tests/unit/application/agente/test_processar_alternativas.py` (FakeLLM, dois turnos) | unit |
| Fora do conjunto: reescreve; não reconhecido: passa | `test_objetivo_alternativas.py` | unit |
| Eval fake verde com casos de mais de uma resposta boa | `python -m evals.passo --modo fake` (CI) | eval fake |
| Conversa no simulador | avaliação do dono no local | manual |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Alternativas no decisor e assunto da pergunta | 1 | — | `domain/proximo_passo.py`, `domain/assunto_pergunta.py` (novo) e os testes deles | EQ-521 |
| T2 | Verificador do conjunto e preferido de volta | 2 | T1 | `turno/objetivo.py`, `processar_conversa.py` e os testes deles | EQ-522 |
| T3 | Prompt e eval das alternativas | 2 | T1 | `templates/sistema_base.md`, snapshots do prompt e do estado, `test_prompt*.py`, `evals/passo/checagens_turno.py`, `evals/passo/casos/` | EQ-523 |

**Arquivos compartilhados e dono por onda:** `pyproject.toml`/`uv.lock`: nenhum · migrations: nenhuma · `openapi.json`: nenhum ·
snapshots: T3 · `estado.py`: ninguém (o campo já existe).

## Riscos e decisões
- O classificador de assunto errar → falso positivo pede uma reescrita à toa (uma vez); falso negativo deixa passar (como
  hoje). Listas de palavras com testes, sem tentar entender frases complexas.
- A IA escolher sempre a alternativa e "fugir" do preferido → o preferido volta na mensagem seguinte; o eval real mede.
- O texto do objetivo cresce um pouco (até 2 linhas) → custo de tokens desprezível.
- Decisão: a checagem de assunto vale em todo turno com pergunta (também sem alternativas), só para assuntos livres
  reconhecidos.

## Fora do escopo técnico
- Escolhas inventadas (EQ-520), ficha técnica (EQ-513), juntar perguntas.

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-19 | Rascunho inicial |
| 2026-12-19 | Tech-spec aprovada pelo dono |
| 2026-12-19 | Onda 1 (EQ-521): ordem natural das alternativas e do classificador = CAPACIDADE, CONDICAO, COR, DATA, TROCA, PAGAMENTO_TIPO, USO, NOME (como o exemplo do PRD: "Capacidade → data, nome"); USO perto do fim para "para que eu te passe o valor" não virar uso; NOME só com "seu nome", "te chamar", "lhe chamar", "se chama" (sem "como posso"); alternativas respeitam `pular` e `ja_resolvido`; perguntas-modelo das alternativas sem a justificativa do preço; linha do objetivo "Ou, se encaixar melhor no que ele disse, pergunte sobre (UM assunto só, uma pergunta só nesta resposta): ..." só quando há alternativas (turnos sem alternativas com texto idêntico) |
| 2026-12-19 | Onda 2 (EQ-522, EQ-523): `preco_dito` = `preco_mostrado` ou proposta apresentada; a checagem `FORA_DO_CONJUNTO` só age com o preferido livre (nos passos fixos o classificador confunde "quando", "dia", "cor", "novo") e olha só a última pergunta real; assunto que o próprio cliente trouxe no turno ("vcs aceitam troca?") não é fora do conjunto (`falta_do_objetivo(..., textos_do_cliente)`); com NOME/USO como preferido o adiado não é trocado e a marca de perguntado não é gravada quando a IA escolhe uma alternativa; função `assunto_escolhido`; a checagem do eval `pergunta_no_conjunto` lê o conjunto do texto do objetivo (`conjunto_do_objetivo`) e só reprova com o preferido livre; conversa modelo 1 com a IA escolhendo a data como alternativa à cor; eval com 68 casos (3 novos `alternativas_*`); estimativa do eval real com o modelo do CD: US$ 0,34 |
