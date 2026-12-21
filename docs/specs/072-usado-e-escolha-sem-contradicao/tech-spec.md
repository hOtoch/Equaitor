# Tech-spec 072 — Usado e escolha sem contradição

- **Status:** aprovado em 2026-12-21 · implementada em 2026-12-21
- **PRD:** [prd.md](prd.md)
- **Formato:** tarefa simples ([EQ-550](https://otochpower.atlassian.net/browse/EQ-550); a EQ-551 e a EQ-555 fecham junto)
- **Branch:** `task/072-usado-e-escolha-sem-contradicao`

## Resumo da solução
Duas correções pequenas no agente, numa tarefa só (um operário):
1. **Usado** (`ferramentas/usado.py::_so_o_que_o_cliente_disse`).
   - Uma parte sem prova cujo valor enviado é igual ao que já está em `estado.ficha.usado` sai de `campos` em silêncio: nada muda, porque a ficha já tem o valor, e ela não entra em `nao_registrado`.
   - Uma parte sem prova com valor diferente continua saindo e entrando em `nao_registrado`.
2. **Estoque** (`ferramentas/estoque.py`, ramo `aviso_condicao`).
   - A checagem que derruba `sku_estoque_confirmado` quando o SKU não está em `itens` não vale nesse ramo: a ficha é a de antes, e o SKU confirmado fica junto.
   - O campo `confirmado` do resultado sai `False` nesse ramo, porque a consulta mostrou outro aparelho e não confirmou nada.

## Arquitetura
| Camada | O que entra | Arquivos |
|---|---|---|
| application (agente) | as duas regras nas ferramentas | `backend/app/application/agente/ferramentas/usado.py`, `backend/app/application/agente/ferramentas/estoque.py` |

Nada no domínio, no banco, na API ou no painel.

## Contratos
Nenhum novo. O formato de `nao_registrado` e da mensagem continua o da spec 071.
```python
# usado.py: o campo da entrada se compara com o mesmo campo de estado.ficha.usado
# (tela_danificada, traseira_danificada, carcaca_marcada, bateria_pct, camera_ok, peca_trocada)
igual_a_ficha = getattr(estado.ficha.usado, campo) == campos[campo]
```

## Dados e migrations
Nenhum.

## Critério de aceite → teste
| Critério (PRD) | Teste | Tipo |
|---|---|---|
| Tela igual à ficha + bateria citada → grava a bateria, sem `nao_registrado` | `tests/unit/application/agente/test_usado_com_prova.py::test_parte_igual_a_ficha_nao_entra_em_nao_registrado` | unit |
| Tela diferente da ficha sem prova → não muda, `nao_registrado: ["tela"]` | `...test_usado_com_prova.py::test_parte_diferente_da_ficha_sem_prova_nao_grava` | unit |
| 17 confirmado + "e o 15 seminovo, tem?" → ficha no 17 com o SKU confirmado; `confirmado` False no resultado | `tests/unit/application/agente/test_estoque_condicao_inexistente.py::test_outro_modelo_sem_a_condicao_mantem_o_confirmado` | unit |
| 16 escolhido + "tem o 17 seminovo?" → ficha no 16 como estava (EQ-555) | `...test_estoque_condicao_inexistente.py::test_outro_modelo_sem_a_condicao_mantem_a_ficha_em_outro_aparelho` | unit |
| Eval fake verde | `python -m evals.passo --modo fake` | eval fake |

## Plano de tarefas
| T | Título | Onda | Depende de | Arquivos (posse) | Jira |
|---|---|---|---|---|---|
| T1 | Usado e escolha sem contradição | 1 | — | `backend/app/application/agente/ferramentas/usado.py`, `backend/app/application/agente/ferramentas/estoque.py`, `backend/tests/unit/application/agente/test_usado_com_prova.py`, `backend/tests/unit/application/agente/test_estoque_condicao_inexistente.py` | [EQ-550](https://otochpower.atlassian.net/browse/EQ-550) (com EQ-551 e EQ-555) |

**Arquivos compartilhados e dono por onda:** nenhum.

## Riscos e decisões
- **Comparar com a ficha, e não aceitar tudo o que é igual** — motivo: a parte igual não muda nada, então não há o que gravar nem o que avisar. A diferente sem prova continua barrada, que é o que a spec 071 protege.
- **`confirmado: False` no ramo da condição inexistente** — motivo: a etapa mostra as opções do outro modelo. Um `true` ali faria a IA tratar o 15 como confirmado.
- **A escolha fica no 17 mesmo que o 15 lacrado exista** — decisão do dono: pergunta não é escolha (como na spec 069); a escolha só muda quando o cliente diz que quer o outro.

## Fora do escopo técnico
- EQ-552 (docs), EQ-553 (falsos positivos de palavras) e EQ-554 (teste da chamada repetida com as ferramentas reais).

## Histórico de revisões
| Data | Mudança |
|---|---|
| 2026-12-21 | Rascunho inicial |
