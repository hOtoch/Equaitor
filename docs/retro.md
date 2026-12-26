# Retro das revisões

Cada bloqueante de um PR vira um **tipo** de erro. Depois do veredito final, o orquestrador anota os
tipos do PR aqui; na segunda vez do mesmo tipo (dois PRs diferentes), ele cria no Jira uma tarefa
`pos-revisao` com a checagem automática proposta. O dono decide na revisão semanal; o merge não
espera. Spec [074](specs/074-fluxo-com-prova/prd.md).

```bash
python3 backend/scripts/retro.py registrar --pr N [--tipo slug[=descrição]]...   # sem --tipo: sem bloqueantes
python3 backend/scripts/retro.py tarefa --tipo slug --chave EQ-<k>               # depois de criar a tarefa
```

Situação de cada tipo: `observando` (sem tarefa), `tarefa EQ-<k>` ou `checagem <onde>` (já existe uma
checagem automática). Com tarefa ou checagem, o tipo só soma ocorrências. O script lê a tabela: uma
linha por tipo, sem `|` no texto. Não cite nome, telefone nem trecho de conversa de cliente.

O ponto de partida são as 21 reprovações dos PRs #486 a #510.

## Tipos de bloqueante

| Tipo | Descrição | PRs | Situação |
|---|---|---|---|
| `teste-isolado` | Teste da peça isolada (ou com saída montada à mão) que não pega o erro do turno completo | #487, #492, #494, #498, #515 | checagem `backend/scripts/prova_pr.py` (teste de conversa, spec 074) |
| `estado-entre-turnos` | O que um turno gravou some, volta depois de resolvido ou trava o turno seguinte | #487, #490, #497, #507, #509, #515, #516 | tarefa EQ-586 |
| `texto-livre-mal-lido` | Regra que lê texto livre (fala, resposta ou dado da loja) erra numa forma real de escrever | #501, #503, #507, #512, #514, #515, #516, #517 | tarefa EQ-587 |
| `caminho-irmao` | A regra ou a correção vale num caminho e falta no caminho irmão | #486, #490, #503, #516 | tarefa EQ-588 |
| `ferramenta-informa-errado` | O resultado da ferramenta afirma algo falso ou cala um aviso de indisponibilidade | #486, #487 | tarefa EQ-589 |
| `doc-contradiz-codigo` | A documentação continua afirmando o comportamento que o PR mudou | #491, #494 | tarefa EQ-590 |
| `duas-regras-mesmo-dado` | Dois leitores do mesmo dado aceitam formatos diferentes e discordam | #491 | observando |
| `prompt-contra-verificador` | O exemplo do prompt ensina o que o verificador do código rejeita | #504 | checagem `backend/tests/unit/agente/test_prompt_conversas_modelo.py` |
| `tela-desatualizada` | Depois de uma ação, um número ou selo da tela continua com o valor antigo | #489 | observando |
| `regex-trava` | Expressão regular com peças que se sobrepõem leva segundos numa mensagem repetida e para o worker | #516 | observando |

## PRs sem bloqueantes

- #488: sem bloqueantes
- #493: sem bloqueantes
- #495: sem bloqueantes
- #496: sem bloqueantes
- #499: sem bloqueantes
- #500: sem bloqueantes
- #502: sem bloqueantes
- #505: sem bloqueantes
- #506: sem bloqueantes
- #508: sem bloqueantes
- #510: sem bloqueantes
- #513: sem bloqueantes
- #518: sem bloqueantes
- #520: sem bloqueantes
- #519: sem bloqueantes
- #521: sem bloqueantes
