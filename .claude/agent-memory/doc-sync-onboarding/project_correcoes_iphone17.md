---
name: correcoes-conversa-iphone17-spec-071
description: Onde propagar a spec 071 (seminovo mantém escolha, usado com prova, nota de repeticao, chamada repetida, caso do eval); eval vai a 69 casos
metadata:
  type: project
---

Spec 071 (2026-12-21, EQ-544 com EQ-545 a EQ-549): `estoque.py` (ficha de antes com `aviso_condicao`), `domain/evidencia.py` (`ParteUsado`, `partes_citadas`, `afirma_sem_avarias`), `usado.py::_so_o_que_o_cliente_disse` (`nao_registrado`), `repeticao._ja_na_ficha`, `_Turno._feitas`/`_chamada_repetida` (`repetida` no rastro `ferramentas[]`), caso `pagamento_3x_com_troca_t8`.

Onde propagou: `agente.md` (seção nova antes de "Catálogo limpo", tabelas de ferramentas/"Só grava o que o cliente disse"/testes/pegadinhas/specs), `dominio.md` (seção 15, testes, pegadinha), `architecture.md` (bullet após o da 070, contagens, specs). Contagem do eval foi de 68 para **69** (61 críticos, 8 desejáveis, 58 com rubrica, 11 sem): trocadas em agente.md (arquivos, tabela do caso, "Hoje são"), architecture.md (2 linhas), painel.md, curadoria-eval.md, deploy-vps.md, CLAUDE.md §5. Menções históricas de "68 casos" (specs 067/069/070) ficam.

**Why:** CLAUDE.md §1.6 ainda diz 68 casos (é do orquestrador, não editado). `database.md` não tem seção do `rastro_turno`, então `repetida` ficou só em agente.md/architecture.md. `qualidade_fonte`/`loop_de_ferramenta` não leem `repetida` (pegadinha registrada).
**How to apply:** na próxima spec que mexer no eval, contar com `ls backend/evals/passo/casos | wc -l` (69) e rodar um script que soma gravidade/rubrica.
