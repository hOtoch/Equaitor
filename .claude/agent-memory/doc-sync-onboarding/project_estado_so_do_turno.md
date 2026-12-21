---
name: estado-so-do-turno-spec-070
description: Onde propagar a spec 070 (estado montado por chamada e fora da transcrição, linha do dia, estado_lido no rastro); sem contagens novas
metadata:
  type: project
---

Spec 070 (2026-12-21, EQ-483 com EQ-537 a EQ-539): `_Turno._estado_msg` e `_mensagens_do_turno` (`processar_conversa.py`), `prompt.linha_do_dia`, `estado.dia_marcado`, `estado_lido` em `chamadas_llm` do rastro (`turno/rastro.py::_texto_cortado`), `ChamadaLLMRastroSchema.estado_lido`, bloco "Estado que a IA leu" em `rastro.tsx`, 39 casos do eval de passo sem `ESTADO DO ATENDIMENTO`.

Onde propagou: `agente.md` (seção nova antes de "Catálogo limpo", fluxo/mermaid do turno, passo 4, tabela do prompt, caching, linha da OpenAI, estado.py/prompt.py, pegadinhas, testes, specs), `architecture.md` (bullet 7.x, linha da transcrição, mermaid 7.2, lista de specs), `database.md` (`dia_marcado` em `fichas.dados`, linha `llm_mensagem`), `painel.md`, `simulador.md`, `frontend.md`, `painel-api.md` (só Specs relacionadas). Sem migration, sem rota, sem variável nova; contagens (migrations 33, routers 28, front 170 testes, domain 70, eval 68 casos) não mudaram.

**Why:** a tech-spec cita nomes de teste que existem (conferidos), mas `_Turno.__init__` ficou com um docstring solto (`_rascunho`) depois dos atributos novos: registrado como pegadinha.
**How to apply:** `rastro_turno` não tem seção própria em `database.md` (dívida antiga); o `estado_lido` foi documentado só em `agente.md` e na linha `llm_mensagem`.
