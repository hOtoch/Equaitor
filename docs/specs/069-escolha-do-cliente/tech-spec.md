# Tech-spec 069 — Só grava a escolha que o cliente fez

- **Status:** aprovado em 2026-12-20
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa com subtarefas (EQ-520)
- **Branch:** `task/069-escolha-do-cliente`

## Resumo da solução
O domínio ganha a leitura da escolha do cliente (`domain/escolha.py`): o que a fala cita (modelo, capacidade, condição, cor), se é pergunta e se escolhe um dos aparelhos oferecidos (por modelo ou posição), ou cita um modelo **parecido** com um oferecido. O `recomendar_aparelho` passa a guardar no estado os aparelhos oferecidos (`estado.oferecidos`). Um filtro de prova na aplicação (`ferramentas/prova_escolha.py`), no padrão do `_com_prova` do `registrar_compra`, decide que valores da IA têm prova. `registrar_interesse`, `consultar_estoque` e `confirmar_item` só gravam o que passa nele e devolvem `nao_registrado` com a instrução do que falta. O "tanto faz" da IA só vale com o "tanto faz" na fala, e a pergunta "quais tem?" deixa de contar como pergunta ignorada.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| domain | `Oferecido`, `Escolha` (`Escolheu`, `Parecido`, `NaoEscolheu`), `ler_escolha`, `cita_modelo`, `cita_capacidade`, `cita_cor`, `e_pergunta`; exceção da cor/capacidade perguntada em `ignoradas` | `backend/app/domain/escolha.py` (novo), `backend/app/domain/repeticao.py` |
| application | `estado.oferecidos`; o `recomendar_aparelho` grava; filtro `provar_interesse` e `provar_item`; uso nas três ferramentas; `sem_preferencia` da IA só com a fala | `agente/estado.py`, `ferramentas/recomendacao.py`, `ferramentas/prova_escolha.py` (novo), `ferramentas/interesse.py`, `ferramentas/estoque.py` |
| adapters / infra / frontend / prompt | nada | — |

## Contratos
```python
# domain/escolha.py
@dataclass(frozen=True)
class Oferecido:
    sku: str
    modelo: str            # nome canônico ("iPhone 16e")
    capacidade_gb: int
    condicao: Condicao
    cor: str | None
    preco_pix: Decimal
    posicao: int           # 1 = primeiro da lista (principal, acima, abaixo: a ordem da instrução)

@dataclass(frozen=True)
class Escolheu: oferecido: Oferecido
@dataclass(frozen=True)
class Parecido: citado: str; oferecido: Oferecido   # "iPhone 16" x "iPhone 16e"
@dataclass(frozen=True)
class NaoEscolheu: ...
Escolha = Escolheu | Parecido | NaoEscolheu

def e_pergunta(fala: str) -> bool:
    """A fala pede informacao ("qual dos 2 e melhor?", "quais tem disponivel?", "o 16e ou o 15?")
    e nao traz aceite ("pode ser", "quero", "vou de", "fico com", "manda")."""
def cita_modelo(fala: str, modelo: str) -> bool:
    """"16e" cita o iPhone 16e; "16" cita o iPhone 16 e NAO o 16e/16 Pro/16 Plus (palavra inteira,
    sem sufixo colado nem seguido de pro/plus/max/mini/e)."""
def cita_capacidade(fala: str, capacidade_gb: int) -> bool      # "256gb", "256 giga", "1tb"
def cita_cor(fala: str, cor: str, modelo: str) -> bool          # cores_da_fala + chave_cor, sem as recusadas
def ler_escolha(fala: str, oferecidos: Sequence[Oferecido]) -> Escolha:
    """Pergunta -> NaoEscolheu. Um unico oferecido citado pelo modelo -> Escolheu.
    Posicao ("primeiro", "segundo", "ultimo") ou "mais barato"/"mais em conta" -> Escolheu.
    Modelo citado que nao e oferecido, mas e prefixo de um oferecido com sufixo -> Parecido.
    Dois ou mais citados, ou nada -> NaoEscolheu."""

# application/agente/estado.py
oferecidos: tuple[dict[str, Any], ...] = ()   # Oferecido serializado; () em estado antigo

# application/agente/ferramentas/prova_escolha.py
@dataclass(frozen=True)
class Provado:
    modelo: ModeloAparelho | None       # None = sem prova (nao grava interesse nenhum)
    capacidade: Capacidade | None
    condicao: Condicao | None
    cor: str | None
    nao_registrado: tuple[str, ...]     # rotulos: "modelo", "cor", "capacidade", "condição"

def provar_interesse(modelo, capacidade, condicao, cor, estado, ctx) -> Provado:
    """ctx.fala_do_cliente None -> tudo passa (fora da conversa, como _com_prova).
    Cada valor passa se: a fala cita; e igual ao da ficha (mesmo modelo); ou vem do oferecido
    que o cliente escolheu (ler_escolha -> Escolheu) e e igual ao dele."""
def provar_item(item: ItemEstoque, estado, ctx, itens_do_modelo) -> bool:
    """Confirmar este sku: fala None; ja confirmado; aceite da oferta unica (_aceitou_a_oferta);
    Escolheu com o mesmo sku; ou cada atributo do item provado (provar_interesse), valendo
    tambem a cor/capacidade unica entre os itens disponiveis do modelo provado."""
def instrucao_nao_registrado(rotulos) -> str
    """"O cliente ainda não escolheu: <rotulos>. Não presuma; responda o que ele perguntou e
    pergunte o que ele prefere." (mesmo tom do registrar_compra)"""
```
- **Estado:** `oferecidos` entra no `para_dict`/`de_dict` com padrão `()`. O `recomendar_aparelho` grava a lista a cada recomendação (substitui a anterior). Não precisa de migration: o estado é JSON.
- **Saída das ferramentas:** `nao_registrado` (lista) e `instrucao` quando algo ficou de fora, como no `registrar_compra`. O modelo parecido é recusa (`RecusaDeNegocio`): o estado fica intacto e a mensagem pede que a IA pergunte qual dos dois, com o preço de cada um (o do citado vem do estoque; se não houver, diz que a loja não tem).

## Regras por ferramenta
- **`registrar_interesse`** (T2):
  - `ler_escolha` → `Parecido` → recusa com os dois modelos e preços.
  - Modelo sem prova → nada de interesse é gravado (só orçamento e uso), `nao_registrado: ["modelo", ...]`.
  - Capacidade, condição e cor sem prova → ficam `None` (a ficha mantém o que tinha) e entram em `nao_registrado`.
  - `sem_preferencia`: com fala, a lista da IA é substituída pelo que a fala mostra (`_campos_da_fala`); sem fala, como hoje.
- **`consultar_estoque`** (T3):
  - A busca continua com os valores da IA (consultar não é escolher).
  - A ficha só recebe os valores de `provar_interesse`; modelo sem prova → a ficha não muda.
  - A confirmação automática da opção única (`_disse_tudo`) usa os valores provados, não a entrada.
  - `sem_preferencia` com a mesma regra do `registrar_interesse`.
- **`confirmar_item`** (T3): sem `provar_item` → `RecusaDeNegocio` ("o cliente ainda não escolheu este aparelho; pergunte qual ele prefere"), estado intacto.
- **Pergunta ignorada** (T2): `ignoradas` não conta a cor nem a capacidade perguntadas quando a fala é pergunta sobre opções ("quais tem disponível?", "quais cores tem?"), como já faz com a condição. Assim o gancho `_marcar_sem_preferencia` não grava o "tanto faz".

## Dados e migrations
Nenhuma (campo novo no estado JSON, com padrão para o estado antigo).

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| "qual dos 2 é melhor para tirar foto?": nada gravado nem confirmado | `tests/unit/domain/test_escolha.py::test_pergunta_de_comparacao_nao_e_escolha`; `tests/unit/agente/ferramentas/test_interesse_prova.py::test_pergunta_de_comparacao_nao_grava_nada`; `tests/unit/agente/ferramentas/test_estoque_prova.py::test_pergunta_nao_confirma_a_opcao_unica_nem_grava_o_modelo`, `::test_confirmar_item_dos_dois_aparelhos_e_recusado` | unit |
| "pode ser o 16e" → 16e 128GB lacrado confirmado, com a cor única | `test_escolha.py::test_modelo_oferecido_citado_e_escolha`; `test_interesse_prova.py::test_aceitar_o_oferecido_vale_para_capacidade_condicao_e_cor`; `test_estoque_prova.py::test_pode_ser_o_16e_confirma_o_16e_e_pede_a_cor` | unit |
| "gostei do primeiro" / "vou no mais barato" | `test_escolha.py::test_escolha_por_posicao`, `::test_mais_barato`; `tests/unit/agente/ferramentas/test_prova_escolha.py::test_oferecido_pela_posicao` | unit |
| "pode ser o iphone 16 então" com o 16e oferecido → pergunta qual dos dois | `test_escolha.py::test_modelo_parecido`; `test_interesse_prova.py::test_modelo_parecido_pergunta_qual_dos_dois_com_os_precos` | unit |
| "quais tem disponível?" não grava "tanto faz" | `test_interesse_prova.py::test_tanto_faz_da_ia_sem_o_tanto_faz_na_fala_nao_grava`; `test_estoque_prova.py::test_tanto_faz_da_ia_sem_a_fala_nao_vale`; `tests/unit/domain/test_repeticao.py::test_pergunta_das_opcoes_nao_deixa_a_cor_nem_a_capacidade_ignoradas` | unit |
| valor sem prova fica de fora com o aviso | `test_interesse_prova.py::test_modelo_citado_mas_cor_inventada_fica_de_fora`; `test_prova_escolha.py::test_valor_citado_na_fala_passa_e_o_resto_fica_de_fora`, `::test_instrucao_do_nao_registrado` | unit |
| conversa real de 2026-12-19 refeita com as chamadas reais | `tests/unit/agente/test_caso_2026_12_19_escolhas.py` (2 testes) | unit |

Nomes conferidos no código ao fechar a tarefa.

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Leitura da escolha, aparelhos oferecidos e filtro de prova | 1 | — | `domain/escolha.py`, `agente/estado.py`, `ferramentas/recomendacao.py`, `ferramentas/prova_escolha.py` e testes (`test_escolha.py`, `test_prova_escolha.py`, teste do estado e da recomendação) | [EQ-528](https://otochpower.atlassian.net/browse/EQ-528) |
| T2 | `registrar_interesse` e "tanto faz" só com prova | 2 | T1 | `ferramentas/interesse.py`, `domain/repeticao.py` e testes (`test_interesse_prova.py`, `test_repeticao.py`) | [EQ-529](https://otochpower.atlassian.net/browse/EQ-529) |
| T3 | `consultar_estoque` e `confirmar_item` só com prova | 2 | T1 | `ferramentas/estoque.py` e teste (`test_estoque_prova.py`) | [EQ-530](https://otochpower.atlassian.net/browse/EQ-530) |
| T4 | Regressão da conversa real de 2026-12-19 | 3 | T2, T3 | `tests/unit/agente/test_caso_2026_12_19_escolhas.py` (e ajuste pequeno, se o teste achar lacuna) | [EQ-531](https://otochpower.atlassian.net/browse/EQ-531) |

**Arquivos compartilhados e dono por onda:** nenhum (sem dependência nova, migration nem OpenAPI). `_aplicar_interesse` fica em `interesse.py` (T2); T3 só o chama.

## Riscos e decisões
- **Testes antigos.** Testes de ferramenta sem fala (`fala_do_cliente=None`) não mudam, porque o filtro deixa tudo passar fora da conversa. Testes de turno com `FakeLLM` e fala podem quebrar quando a chamada roteirizada grava algo que a fala não diz: o operário ajusta a fala do teste quando a intenção era o cliente ter dito, e registra no relatório.
- **Prova pela ficha abre brecha** (a IA grava sem prova num turno e o valor vira "já estava na ficha" no seguinte) → fechada porque as três ferramentas que escrevem o interesse passam pelo filtro.
- **Leitura por palavras.** "Esse" com dois oferecidos, apelidos e escolha por atributo ficam sem prova: a IA pergunta. É melhor uma pergunta a mais que uma ficha errada (decisão do PRD).
- **Ordem da lista.** A posição segue a ordem que a instrução manda a IA escrever (principal, acima, abaixo). Se a IA escrever em outra ordem, "o primeiro" pode errar; o risco é baixo porque a instrução é fixa e o `frase_reserva` usa a mesma ordem.
- **Escolha fora da recomendação.** `oferecidos` vem só do `recomendar_aparelho`; listas do `consultar_estoque` seguem pela citação na fala e pela oferta única (spec 059).

## Fora do escopo técnico
- Prompt, eval de passo, decisor (`proximo_passo.py`).
- `registrar_compra` e `registrar_usado` (já têm prova).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-20 | Rascunho inicial |
| 2026-12-20 | Onda 1 (EQ-528): com **um** oferecido só, um aceite curto ("pode ser", "esse mesmo") é `Escolheu` (caso de borda do PRD; com dois ou mais continua `NaoEscolheu`); `oferecidos` também vem da sugestão sem orçamento (`opcoes`); pergunta que cita 2 ou mais valores do mesmo tipo não prova nenhum deles; `provar_item` por atributos exige fala que não é pergunta, e a condição não dita vale se o item é novo ou se é a única. Helpers `oferecidos_do_estado` e `escolha_do_turno` em `prova_escolha.py` |
| 2026-12-20 | Onda 2 (EQ-529, EQ-530) e integração: a recusa do modelo parecido diz "mostre os dois, com o preço de cada um" (saída de ferramenta não pode ter "pergunte", spec 052); um só texto de `nao_registrado` (`instrucao_nao_registrado`) e da recusa do `confirmar_item` (`MENSAGEM_ITEM_NAO_ESCOLHIDO`); `fala_do_cliente` inclui o `pedido_antes_do_nome` (o pedido da 1ª mensagem, respondida só pela abertura, também é prova); `sugerir_upgrade` grava o upgrade em `oferecidos` ("quero esse" depois do upgrade); `ignoradas` isenta cor e capacidade quando a fala pergunta das opções; o roteiro fake do eval (`pix_hoje`) deixou de mandar a cor que o cliente não disse. Testes de turno antigos ganharam na fala a cor ou o modelo que o roteiro grava. Risco: depois de o vendedor devolver a conversa, o que o cliente disse só ao vendedor não é prova |
| 2026-12-20 | Onda 3 (EQ-531): a recusa do modelo parecido mostra o preço à vista (Pix) do modelo citado, como o do oferecido, e não o de tabela |
| 2026-12-20 | Implementada (EQ-520, subtarefas EQ-528 a EQ-531; PR em revisão). Mapa critério → teste com os nomes reais |
