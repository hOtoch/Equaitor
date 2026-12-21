---
name: visita-na-loja-spec-073
description: Onde propagar a spec 073 (marcar_visita, gancho visita, lembrete por cron, HORARIO_VISITA); eval 70 casos, ferramentas 21; §1.6 defasado
metadata:
  type: project
---

Spec 073 (2026-12-21, EQ-559 a EQ-563). Contagens após a spec: eval 70 casos (62 críticos, 8 desejáveis, 59 com rubrica, 11 sem), 21 ferramentas, 14 ganchos `antes`, domain 71 arquivos, tests/unit/domain 83.

Onde propagou: `agente.md` (seção "Visita à loja"), `dominio.md` (seção 50, equivalentes na 23), `atendimento-handoff.md` (lembrete; `lembrete_visita.py` e `db/lembretes_visita.py` são desse doc no `index.md`), `architecture.md`, `database.md`, `nucleo-backend.md`, `onboarding.md`/`horario-ia.md` (`GuardaLiberacao.horario_da_ia`), `painel.md`, `curadoria-eval.md`, `deploy-vps.md`, CLAUDE.md §5 (eval e linha do worker).

**Why:** achados que o orquestrador pode ou não ter corrigido depois (registrados como pegadinhas): falsos positivos de `quer_ver_na_loja`, `visita_pedida` sem validade, aviso sem a `oferta_unica`, "desisti" não reconhecido. CLAUDE.md §1.6 (linha 18) ainda diz 69 casos.
**How to apply:** se um commit mexer em `turno/visita.py`, `ferramentas/visita.py` ou `intencoes.quer_ver_na_loja`, conferir essas pegadinhas e remover as resolvidas (agente.md, dominio.md, architecture.md 13.2, atendimento-handoff.md).
