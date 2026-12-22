# Tech-spec 075 — Memória da pessoa

- **Status:** aprovado em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas ([EQ-484](https://otochpower.atlassian.net/browse/EQ-484)), 3 ondas
- **Branch:** `task/075-memoria-da-pessoa`

## Resumo da solução
- **Domínio novo (`domain/memoria.py`).** Tipos de fato, prova pelo trecho da fala, filtro de assunto sensível, regras de limite e de substituição, e as linhas do bloco "Sobre o cliente". Tudo puro e testado.
- **Estado.** Ganha `fatos_cliente`.
- **Ferramenta nova `anotar_contexto`** (tipo + trecho). Ela confere a prova e o assunto sensível e grava o fato.
- **Prompt e estado.** O prompt ganha uma linha sobre anotar e retomar sem papaguear. A mensagem de estado ganha o bloco "Sobre o cliente", com os fatos, o uso e o orçamento.
- **Fora da conversa.** Os fatos entram no resumo do aviso ao vendedor, no contexto do follow-up e no detalhe do lead (API e quadro no painel).
- **Eval.** Dois casos de passo, desejáveis, medem se a IA retoma o contexto.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `TipoFato`, `FatoCliente`, `trecho_na_fala`, `assunto_sensivel`, `anotar_fato` (limites e substituição), `linhas_sobre_o_cliente` | `backend/app/domain/memoria.py` (novo) |
| application (agente) | `estado.fatos_cliente`; ferramenta `anotar_contexto`; bloco no `mensagem_estado`; linha no `sistema_base.md` | `agente/estado.py`, `agente/ferramentas/memoria.py` (novo), `agente/prompt.py`, `agente/templates/sistema_base.md` |
| application (fora da conversa) | "Sobre o cliente" no `ResumoHandoff` e no texto ao vendedor; bloco no contexto do redator do follow-up; `DetalheLead.fatos_cliente` | `application/handoff.py`, `application/notificar_vendedor.py`, `application/followup.py`, `application/painel/casos_de_uso.py` |
| adapters | schema do detalhe do lead | `adapters/inbound/http/schemas_painel.py`, `frontend/src/lib/api/openapi.json`, `schema.d.ts` |
| frontend | quadro "Sobre o cliente" no detalhe do lead (design system) | `frontend/src/features/inbox/painel-ficha.tsx` e vizinhos |
| eval | 2 casos de passo | `backend/evals/passo/casos/` |

Sem migration: os fatos ficam em `estado.fatos_cliente`, dentro de `fichas.dados`.

## Contratos
Criados na onda 1 e consumidos depois.
```python
# T1 — domain/memoria.py
class TipoFato(StrEnum):
    PARA_QUEM = "para_quem"; MOTIVO = "motivo"; OCASIAO = "ocasiao"; PREFERENCIA = "preferencia"

@dataclass(frozen=True)
class FatoCliente:
    tipo: TipoFato
    texto: str          # o trecho do cliente, normalizado so no espaco (com acento e caixa originais)

MAX_FATOS = 8; MAX_TEXTO = 120
POR_TIPO = {PARA_QUEM: 1, OCASIAO: 1, MOTIVO: 3, PREFERENCIA: 3}

def trecho_na_fala(trecho: str, fala: str) -> bool: ...
    # sem acento, sem caixa, espacos e pontuacao normalizados; o trecho (>= 3 letras) e substring da fala
def assunto_sensivel(texto: str) -> bool: ...
    # saude/doenca/internacao/remedio, desemprego/divida/nome sujo/falencia, separacao/divorcio/luto/morte,
    # religiao, politica, CPF/RG/documento; lista no dominio, com testes de controle negativo
def anotar_fato(fatos: tuple[FatoCliente, ...], novo: FatoCliente) -> tuple[FatoCliente, ...]: ...
    # igual (mesmo tipo e texto normalizado) -> nao duplica; PARA_QUEM/OCASIAO -> substitui o do tipo;
    # MOTIVO/PREFERENCIA -> acrescenta ate 3 por tipo (sai o mais antigo do tipo); total ate 8 (sai o mais antigo);
    # texto cortado em 120
def linhas_sobre_o_cliente(fatos, uso: str | None, orcamento_max: Dinheiro | None) -> list[str]: ...
    # "- Para quem: minha filha", "- Motivo: o meu atual trava muito", "- Ocasião: ...", "- Preferência: ...",
    # "- Uso: fotos", "- Orçamento: até R$ 4.000,00"; vazio -> []
```
- **Estado (T1, `agente/estado.py`):** `fatos_cliente: tuple[dict[str, str], ...] = ()` no formato `{"tipo": str, "texto": str}`. Estado antigo lê `()`. A função `fatos_do_estado(estado) -> tuple[FatoCliente, ...]` fica junto do estado.
- **Ferramenta `anotar_contexto` (T2).**
  - Entrada: `tipo` (para_quem, motivo, ocasiao, preferencia) e `trecho` (o que o cliente escreveu, com as palavras dele).
  - Sem prova (`trecho_na_fala` falso com `ctx.fala_do_cliente`): `status: nao_anotado`, com `motivo: "o trecho não está na fala do cliente"`. Não é erro.
  - Sensível: `status: nao_anotado`, com `motivo: "assunto pessoal sensível: não se anota"`.
  - Sem fala do cliente: `nao_anotado`.
  - Com prova: `anotar_fato`, e devolve `status: anotado` com a lista atual.
  - Sem "pergunte" nem ordem de forma (invariante da spec 052).
- **Bloco no estado (T2).** `mensagem_estado` ganha "Sobre o cliente:" logo depois de "O que já sabemos", só quando `linhas_sobre_o_cliente` não está vazio.
- **Fora da conversa (T3).**
  - `ResumoHandoff.sobre_o_cliente: list[str]`, com as mesmas linhas, e o texto ao vendedor com o trecho "Sobre o cliente".
  - O contexto do redator do follow-up ganha o bloco "SOBRE O CLIENTE", sem a linha do orçamento: o follow-up não cita valor, e `texto_tem_valor` descartaria o texto.
  - `DetalheLead.fatos_cliente: list[FatoClienteLead(tipo, texto)]` e o schema `FatoClienteLeadSchema`.

## Dados e migrations
Nenhuma. `fatos_cliente` fica em `fichas.dados`, e estado antigo vale "sem fatos".

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "presente pra minha filha, aniversário sábado" → dois fatos e o bloco no turno seguinte | `tests/unit/application/agente/test_anotar_contexto.py::test_anota_para_quem_e_ocasiao_e_mostra_no_estado` | unit |
| Trecho fora da fala → nada gravado, aviso | `...test_anotar_contexto.py::test_trecho_fora_da_fala_nao_anota` | unit |
| Sensível → nada gravado | `tests/unit/domain/test_memoria.py::test_assunto_sensivel_*`, `test_anotar_contexto.py::test_sensivel_nao_anota` | unit |
| Correção, limites, sem duplicar | `test_memoria.py::test_anotar_fato_*` | unit |
| Uso e orçamento no bloco | `test_memoria.py::test_linhas_sobre_o_cliente_*`, `tests/unit/agente/test_prompt.py::test_estado_com_sobre_o_cliente` | unit |
| Aviso ao vendedor, follow-up e detalhe do lead | `tests/unit/application/test_handoff_sobre_o_cliente.py`, `tests/unit/application/test_followup_sobre_o_cliente.py`, `tests/integration/test_detalhe_lead_fatos.py` | unit + integration |
| Quadro no painel | `frontend/src/features/inbox/painel-ficha.test.tsx` ("mostra Sobre o cliente"; "sem fatos, sem quadro") | componente |
| A IA anota o que o cliente contou e, no turno seguinte, o estado traz "Sobre o cliente" (conversa) | `tests/unit/application/agente/test_conversa_memoria.py::test_presente_da_filha_volta_no_turno_seguinte` e `::test_sensivel_nao_volta_no_turno_seguinte` | conversa (`@pytest.mark.conversa`, 2+ turnos do `ProcessarConversa`, LLM fake) |
| Casos do eval | `backend/evals/passo/casos/memoria_presente_no_preco_t*.json`, `memoria_dor_do_aparelho_t*.json` + eval fake | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Domínio da memória e campo no estado | 1 | — | `backend/app/domain/memoria.py` (novo), `backend/app/application/agente/estado.py`, `backend/tests/unit/domain/test_memoria.py`, teste do estado (ida e volta) | [EQ-575](https://otochpower.atlassian.net/browse/EQ-575) |
| T2 | Ferramenta `anotar_contexto`, bloco no estado, prompt e eval | 2 | T1 | `backend/app/application/agente/ferramentas/memoria.py` (novo) e o registro no pacote, `agente/prompt.py`, `agente/templates/sistema_base.md`, snapshots e testes do prompt (`test_prompt.py`, `test_prompt_metodo.py`, snapshots), `test_ferramentas_esquemas.py`, `test_pacote.py`, `test_sem_ordem_de_forma.py`, `tests/unit/application/agente/test_anotar_contexto.py`, `tests/unit/application/agente/test_conversa_memoria.py` (marcador `conversa`), 2 casos em `backend/evals/passo/casos/` | [EQ-576](https://otochpower.atlassian.net/browse/EQ-576) |
| T3 | Sobre o cliente no aviso ao vendedor, no follow-up e na API do lead | 2 | T1 | `backend/app/application/handoff.py`, `backend/app/application/notificar_vendedor.py`, `backend/app/application/followup.py`, `backend/app/application/painel/casos_de_uso.py`, `backend/app/adapters/inbound/http/schemas_painel.py`, `frontend/src/lib/api/openapi.json`, `frontend/src/lib/api/schema.d.ts`, testes desses módulos | [EQ-577](https://otochpower.atlassian.net/browse/EQ-577) |
| T4 | Quadro "Sobre o cliente" no detalhe do lead | 3 | T3 | `frontend/src/features/inbox/painel-ficha.tsx` (e o helper de descrição do tipo, se for o caso), `frontend/src/features/inbox/fixtures.ts`, `frontend/src/features/inbox/painel-ficha.test.tsx` | [EQ-578](https://otochpower.atlassian.net/browse/EQ-578) |

**Arquivos compartilhados e dono por onda:** `openapi.json` e o cliente TS são da T3, na onda 2. Não há migration nem `pyproject.toml`.

## Riscos e decisões
- **A IA não chamar `anotar_contexto`.** A linha no prompt e a descrição da ferramenta conduzem, e os casos do eval medem. Fato que não é anotado não quebra nada; só deixa de ser retomado.
- **Prova pelo trecho exato.** O trecho tem de estar na fala (sem acento, sem caixa). Se a IA resumir ("filha" em vez de "pra minha filha"), ainda vale, porque o trecho mínimo é de 3 letras e é procurado como substring. Um resumo com palavras que o cliente não usou é recusado, de propósito.
- **Lista de assuntos sensíveis.** Pode deixar passar um caso ou barrar um falso positivo ("o celular morreu" não é luto). A lista tem testes de controle negativo, e os termos novos entram pela qualidade da IA.
- **Custo.** O bloco vai só na 1ª chamada do turno (spec 070), e são poucas linhas. O prefixo cacheado muda uma vez (uma linha nova no `sistema_base.md`), e o teto do prefixo ganha a folga da spec 075.
- **Papaguear.** A regra do prompt continua. A linha nova diz para usar o contexto ligado ao que a IA está dizendo, e os casos do eval têm a rubrica "retoma sem repetir a fala".
- **Sem efeito no negócio.** Os fatos não entram em nenhuma decisão do domínio (preço, etapa, recomendação). Isso é garantido por não haver leitura deles fora do bloco, do aviso, do follow-up e do painel.

## Fora do escopo técnico
- Editar ou apagar os fatos pelo painel.
- Usar os fatos na recomendação ou no texto fixo do fechamento.
- Eval de naturalidade (EQ-486).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
| 2026-12-21 | Follow-up sem a linha do orçamento no "SOBRE O CLIENTE" (integração da T3)|
| 2026-12-21 | Teste de conversa da T2 (`@pytest.mark.conversa`), exigido pelo fluxo da spec 074 |
