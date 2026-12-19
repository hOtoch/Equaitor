---
name: numeros-em-vez-de-frases-spec-065
description: Onde propagar a spec 065 (conferidor de valores, frase_reserva, ferramentas sem texto_pronto de produto, lacrado)
metadata:
  type: project
---

Spec 065 (2026-12-19, EQ-480 com EQ-501 a EQ-506): `domain/valores_conferidos.py`, `turno/valores.py` (`antes`/`falta`/`processar`), `FRASE_RESERVA` em `texto_resposta.py`, `estado.valores_do_cliente`, `consultar_preco`/`consultar_estoque`/`recomendar_aparelho`/estimativa da troca sem `texto_pronto`, "lacrado" em `acordo.py`.

Onde propagou: `agente.md` (seção nova antes de "Catálogo limpo", banner na tabela de ferramentas e na seção da spec 063, linhas de `turno/valores.py`, `estado`, `texto_resposta.py`, pegadinhas no fim, specs), `dominio.md` (seção 46 antes de "## Fluxos principais"; domain 68, tests/unit/domain 74), `architecture.md` (bullet após o da 063, eval, specs), `qualidade-ia.md`, contagem do eval em `deploy-vps.md`, `painel.md`, `curadoria-eval.md` e tabela §5 do `CLAUDE.md`.

Contagens após a spec: eval **59 casos** (53 críticos, 6 desejáveis, 48 com rubrica, 11 sem); ferramentas 20.

**Why:** os valores de produto saem com "R$" (`preco_pix`, `cartao.valor_parcela`), então a Qualidade (`_valores_da_saida`) continua lendo-os; o "bug latente" anotado na 1ª passada era falso positivo (conferido pelo orquestrador rodando o `consultar_preco`). A nota de juros de `turno/perguntas.py` já cita `cartao.parcela_sem_juros`/`sem_juros_so_no`.
**How to apply:** se uma spec futura mexer na Qualidade ou nas notas do FAQ de juros, conferir essas duas dívidas antes de documentar como resolvidas. O CLAUDE.md §1.6 (linha 18) cita o nº de casos e é do orquestrador: sinalizar, não editar.
