# Qualidade da IA nas conversas reais (raio-x da produção)

> Código: `backend/app/domain/qualidade/`, `backend/app/domain/anonimizar.py`, `backend/app/application/qualidade/`, `backend/app/adapters/outbound/db/qualidade_{fonte,gravacao,consulta}.py`, `backend/app/adapters/inbound/http/{qualidade,schemas_qualidade}.py`, `backend/app/infra/ganchos/qualidade.py`, `backend/scripts/qualidade.py`, `frontend/src/features/qualidade/`, `frontend/src/app/qualidade/`, `frontend/src/components/ui/seletor-periodo.tsx` (spec 013, milestone M25). O acesso do admin geral (`usuarios.admin`, `admin_autorizada`, `scripts/admin.py`) está em [auth.md](auth.md). Até a M25 a marca era `usuarios.equipe`; a spec 014 (M26) a substituiu por um login **sem loja**.

## Visão geral (para quem não é técnico)

Até aqui só dava para saber se a IA estava boa **testando** (o eval de passo, que substituiu o roteiro da Power no M45) ou **lendo conversas uma a uma**. O raio-x da produção responde, todo dia, "**como a IA se saiu de verdade com clientes de verdade?**", sem ninguém precisar ler conversa.

Analogia: é o **boletim da IA**. Toda madrugada (04h de Brasília) um fiscal confere, com uma lista de regras escritas em código (não é outra IA, não custa nada), todas as conversas reais do dia anterior. Cada conversa recebe "passou" ou "reprovou" em **4 matérias**:

| Matéria (métrica) | A pergunta que ela responde |
|---|---|
| **Regras respeitadas** (`regras`) | A IA obedeceu às travas do negócio? (não falou valor antes da hora, não passou do teto de desconto, fez uma pergunta por mensagem) |
| **Ferramenta certa** (`ferramenta`) | As ferramentas funcionaram como deviam? (sem erro e sem repetir a mesma chamada em loop) |
| **Fala fiel** (`fala_fiel`) | O que a IA **disse** bate com o que o código **fez**? (valor em R$ que ninguém calculou; "já avisei o vendedor" sem ter transferido) |
| **Eficiência** (`eficiencia`) | A IA foi direta e barata? (preço no tempo certo, poucas ferramentas, sem repetir pergunta, custo razoável) |

Uma quinta matéria, o **Tom da loja**, aparece na tela como "Em breve" (entra na M27, com juiz calibrado).

Só o **admin geral** (quem opera a EquAItor) vê isso (item **Qualidade da IA** no menu e a rota `/qualidade`); o dono da loja não vê. A tela mostra o percentual de conversas aprovadas em cada matéria, comparado com o período anterior, o gráfico dia a dia e a lista de **violações** com o trecho da conversa (já **anonimizado**: sem telefone, nome, e-mail, CPF ou cartão). Quando o admin olha uma violação e conclui "isso na verdade não é erro", clica em **Não é erro**: ela sai da conta dos percentuais (e dá para desfazer). Esse botão também mede quais checagens estão dando falso alarme.

Pontos de atenção em linguagem simples:

- A análise é de **ontem**: o dia de hoje aparece em branco até as 04h de amanhã. Dia sem análise é **lacuna** no gráfico, nunca "0%".
- As regras são **conservadoras**: na dúvida, a checagem não acusa (um alarme falso atrapalha mais que um erro não visto).
- Só entram conversas **reais** de lojas **liberadas**: simulador, chat web e telefones de demonstração ficam de fora.

## Responsabilidades

- Montar, a partir do `rastro_turno`, cada conversa do dia como um objeto de domínio (`ConversaAnalisada`).
- Conferir as 4 métricas por código puro (`domain/qualidade/checagens.py`), sem LLM e sem custo.
- Anonimizar o trecho de cada violação antes de gravar (LGPD) e guardar 90 dias.
- Agregar em percentuais por período, dia e loja, com variação contra o período anterior.
- Expor a API do admin (`/admin/qualidade/...`) e a tela `/qualidade`.
- Permitir ao admin marcar e desmarcar "não é erro".
- **Não** faz: juiz por LLM nem a métrica de tom (M27), casos de passo e unificação com as checagens do `evals/` (M26 e M28), reprocessamento automático de dias perdidos (o comando `scripts/qualidade.py` resolve), nenhuma tela para o dono da loja.

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/qualidade/modelos.py` | `Metrica` (StrEnum), `FerramentaTurno`, `TurnoAnalisado`, `ConversaAnalisada`, `Violacao`, `Limites`, `ResultadoConversa` |
| `backend/app/domain/qualidade/checagens.py` | As checagens (funções puras que devolvem `list[Violacao]`) e `avaliar_conversa` (roda todas nos turnos do dia) |
| `backend/app/domain/qualidade/agregacao.py` | `ValorMetrica` (`aprovadas`, `analisadas`, `percentual` com 1 casa e `ROUND_HALF_UP`; `None` sem conversa), `mediana`, `aprovada` |
| `backend/app/domain/anonimizar.py` | `anonimizar(texto, nomes)`: troca telefone, e-mail, CPF (validado pelos dígitos), cartão e nomes do cliente por `[telefone]`, `[email]`, `[cpf]`, `[cartao]`, `[cliente]`; não mexe em valor `R$` |
| `backend/app/application/qualidade/analisar.py` | `AnalisarDia` (caso de uso), portas `FonteConversas` e `GravacaoQualidade`, `Trecho` (anonimizado), montagem do trecho e limite de 4 KB por entrada/saída |
| `backend/app/application/qualidade/consultar.py` | Porta `LeituraQualidade`; `ConsultarQualidade` (resumo, série, violações, detalhe), `MarcarNaoEErro`, `ViolacaoNaoEncontrada`, tipos de saída |
| `backend/app/adapters/outbound/db/qualidade_fonte.py` | `FonteConversasSql`: filtra as conversas reais do dia e monta os turnos a partir do `rastro_turno` (e da transcrição, quando a saída da ferramenta foi truncada) |
| `backend/app/adapters/outbound/db/qualidade_gravacao.py` | `GravacaoQualidadeSql`: `gravar_dia` (substitui o dia mantendo as marcações), `mediana_custo`, `apagar_anteriores_a`; abre a própria sessão e comita |
| `backend/app/adapters/outbound/db/qualidade_consulta.py` | `LeituraQualidadeSql`: SQL de resumo, série, lista paginada, detalhe, marcar e desmarcar |
| `backend/app/adapters/inbound/http/qualidade.py` | Router `/admin/qualidade` (`admin_autorizada`; era `/admin/qualidade` até a M26) |
| `backend/app/adapters/inbound/http/schemas_qualidade.py` | Schemas Pydantic da API e conversões |
| `backend/app/infra/ganchos/qualidade.py` | `criar_rotina`/`criar_rotina_diaria`: o executor do cron (ontem em Brasília + limpeza); `hoje_em_brasilia`, `ontem_em_brasilia` |
| `backend/app/infra/composicao.py` | `limites_de_qualidade(settings)` e `criar_analise_de_qualidade(factory, settings)` |
| `backend/app/infra/worker.py` | Cron `analisar_qualidade_cron` |
| `backend/app/infra/dependencias.py` | `get_consultar_qualidade`, `get_marcar_nao_e_erro` |
| `backend/scripts/qualidade.py` | Comando para analisar ou refazer um dia |
| `backend/migrations/versions/0016_qualidade.py` | Cria `qualidade_dias`, `qualidade_conversas`, `qualidade_violacoes` e `usuarios.equipe` (esta sem uso desde a 0017, que a trocou por `usuarios.admin`) |
| `frontend/src/app/qualidade/{layout,page}.tsx` | Rota `/qualidade` (título "Qualidade da IA") |
| `frontend/src/features/qualidade/pagina.tsx` | `PaginaQualidade`: para quem não é admin mostra "Acesso só para o admin" sem chamar a API |
| `frontend/src/features/qualidade/qualidade.tsx` | Tela: filtros (loja, período, métrica), estados e composição das seções |
| `frontend/src/features/qualidade/metricas.tsx` | `Cartoes` (4 cartões + "Tom da loja: Em breve", aviso de custo sem base) e `Graficos` (percentual por dia e conversas por dia) |
| `frontend/src/features/qualidade/lista-violacoes.tsx`, `detalhe-violacao.tsx` | Tabela paginada (50 por página) e gaveta (`Sheet`) com o trecho e o botão "Não é erro"/"Desfazer" |
| `frontend/src/features/qualidade/use-qualidade.ts`, `use-carga.ts` | Hooks de dados (`useLojas`, `useResumo`, `useSerie`, `useViolacoes`, `useDetalhe`), marcação otimista (`useNaoEErro`) e carga com recarga |
| `frontend/src/features/qualidade/formatar.ts` | Rótulos, dicas, formatação de percentual e de variação em pontos percentuais (`pp`) |
| `frontend/src/components/ui/seletor-periodo.tsx` | `SeletorPeriodo`: grupo de botões de período (componente novo do design system) |
| `frontend/src/components/layout/nav-items.ts` | `itensDoMenu({ admin, temLoja })`: o item "Qualidade da IA" só entra para o admin (com ou sem loja escolhida) |

## Entidades e dados (resumo + link para ../database.md)

Três tabelas novas na migration 0016, detalhadas em [../database.md](../database.md) (seção 3.20):

| Tabela | Guarda |
|---|---|
| `qualidade_dias` | Dias já analisados (ausente = "sem análise") |
| `qualidade_conversas` | Uma linha por conversa e dia: loja, modelo, custo, `custo_sem_base`. Sem FK para lead e conversa |
| `qualidade_violacoes` | Uma por checagem e turno: métrica, checagem, motivo, `trecho` anonimizado (jsonb) e a marca "não é erro" |

```mermaid
erDiagram
    lojas ||--o{ qualidade_conversas : "analisa"
    qualidade_conversas ||--o{ qualidade_violacoes : "tem (CASCADE)"
    usuarios |o--o{ qualidade_violacoes : "marcou nao e erro (SET NULL)"
```

A fonte dos dados é o `rastro_turno` (um registro por turno da IA, guardado 30 dias, com as ferramentas, o estado e o custo) e, só quando uma saída de ferramenta foi truncada no rastro (acima de 4 KB), a transcrição `eventos.llm_mensagem`.

## Interfaces

### Rotas (todas com `Depends(admin_autorizada)`: sem sessão 401, sem ser admin ativo 403)

| Método e rota | Handler | O que faz |
|---|---|---|
| `GET /admin/lojas` | `admin.listar_lojas` | Todas as lojas por nome (`LojaAdminSchema`: `id`, `nome`, `email_dono`, `situacao`, `enviado_em`, `perfil_em_uso`, `ia_pausada`); a tela usa `id` e `nome` no filtro; é a mesma rota do seletor de loja e da tela Lojas ([auth.md](auth.md)) |
| `GET /admin/qualidade/resumo?de&ate&loja_id` | `resumo` | `{de, ate, analisadas, metricas: [{metrica, percentual, aprovadas, analisadas, variacao}], custo_sem_base}`. `variacao` em **pontos percentuais** (atual menos anterior, 1 casa) contra o período anterior de mesmo tamanho; `null` se faltar um dos lados |
| `GET /admin/qualidade/serie?de&ate&loja_id` | `serie` | Um ponto por dia do período: `{dia, analisadas, sem_analise, metricas: {regras, ferramenta, fala_fiel, eficiencia}}` (cada um `percentual` ou `null`) |
| `GET /admin/qualidade/violacoes?de&ate&loja_id&metrica&pagina` | `listar_violacoes` | `{itens, total, pagina, por_pagina}`; 50 por página, mais recentes primeiro, **inclui as marcadas** "não é erro" |
| `GET /admin/qualidade/violacoes/{id}` | `detalhe_violacao` | O item mais `turno_indice` e `trecho` (`cliente`, `resposta_anterior`, `respostas`, `ferramentas`); 404 se não existe |
| `PUT /admin/qualidade/violacoes/{id}/nao-e-erro` | `marcar_nao_e_erro` | 204; marcar de novo mantém a marca original; 404 se não existe |
| `DELETE /admin/qualidade/violacoes/{id}/nao-e-erro` | `desfazer_nao_e_erro` | 204; desfazer uma não marcada é aceito; 404 se não existe |

Padrões: `ate` = hoje e `de` = 30 dias até `ate` (em `America/Sao_Paulo`); `de` depois de `ate` ou período acima de 366 dias dá 422 (`ErrosDeValidacao`, mesmos limites das métricas). `ViolacaoNaoEncontrada` vira 404 em `erros.py`.

### Checagens (domínio)

Só os turnos do dia (`do_dia=True`) são avaliados; os turnos anteriores da conversa dão contexto (valor já calculado, pergunta já feita, handoff já pedido). No máximo **uma violação por (checagem, turno)** (é a chave que mantém a marcação "não é erro" quando o dia é refeito).

| Métrica | Checagem | Acusa quando |
|---|---|---|
| `regras` | `valor_antes_da_proposta` | A IA disse um R$ antes de qualquer ferramenta de preço ou proposta liberar valor (a estimativa da troca, calculada pelo código, é permitida) |
| `regras` | `valor_liberado_nao_dito` | Spec 059: o cliente pediu o preço (no turno, ou antes e sem valor dito desde então), o `consultar_preco` do turno trouxe `preco` (com `preco_pix`) ou `a_partir_de` (com `a_partir_de.preco_pix`) e **nenhuma resposta enviada** traz R$ (spec 065: a ferramenta não traz mais `texto_pronto`; esse campo só vale para as conversas gravadas antes). As outras checagens (`valor_sem_origem`) seguem lendo os valores da saída das ferramentas: os de produto saem com "R$" (`preco_pix`, `cartao.valor_parcela`). É a falta da IA que o código deixou de reparar (não cola mais a frase do valor). Não acusa turno sem resposta enviada, com handoff, ferramenta com erro ou resultado sem valor |
| `regras` | `desconto_acima_do_teto` | Uma proposta devolvida por ferramenta trouxe desconto negociado acima do teto da loja, ou desconto total acima do teto mais a oportunidade (config atual da loja) |
| `regras` | `mais_de_uma_pergunta` | Mais de uma `?` na mesma resposta (cumprimento como "tudo bem?" não conta) |
| `ferramenta` | `ferramenta_com_erro` | Ferramenta com `erro`. A **recusa de negócio** (`saida.recusa is True`) é a trava funcionando e não conta |
| `ferramenta` | `loop_de_ferramenta` | Mesmo nome e mesma entrada pelo menos `QUALIDADE_REPETICOES_LOOP` vezes no turno |
| `fala_fiel` | `valor_sem_origem` | R$ dito que nenhuma ferramenta calculou nem o cliente citou. Turno com saída de ferramenta indisponível (truncada e não achada na transcrição) é **pulado** |
| `fala_fiel` | `acao_fantasma` | Padrões fechados, sem acento: "avisei/chamei/passei para o vendedor" sem transferência nem `chamar_vendedor` aceito; "pedido (está) confirmado" sem `pedido_confirmado`; "acordo/negócio fechado" sem `acordo_fechado`. Ignora negação e pergunta; aceita o que já aconteceu em turno anterior |
| `fala_fiel` | `linguagem_de_sistema` | Spec 056: a IA fala como o sistema em vez de falar como vendedora: lista fixa `FRASES_DE_SISTEMA` (regex sobre o texto sem acento): "ficou/foi confirmad(o/a)", "foi/ficou registrad(o/a)", "registrei no sistema", "no sistema" (menos "sistema operacional/iOS/Android") e "faltam (algumas) informações para/pra (eu) consultar". Não acusa pergunta nem negação ("não foi registrado nada"; no "ainda faltam informações" o "ainda" não conta como negação); só turnos do dia; uma violação por turno. O rótulo no painel é o próprio nome da checagem (o front mostra `checagem` como veio) |
| `eficiencia` | `preco_demorou` | O cliente pediu o preço **de novo** (a partir do 2º pedido sem valor, spec 059) e o R$ só veio depois da `QUALIDADE_RESPOSTAS_ATE_O_PRECO`ª resposta; ir ao vendedor encerra a espera e zera a contagem |
| `eficiencia` | `ferramentas_demais` | Mais de `QUALIDADE_FERRAMENTAS_POR_TURNO` ferramentas num turno |
| `eficiencia` | `pergunta_repetida` | Repetiu um assunto da resposta anterior sem o cliente ter respondido (`domain/repeticao`) |
| `eficiencia` | `custo_alto` | Custo do dia acima de `QUALIDADE_FATOR_CUSTO` vezes a mediana do modelo; sem mediana, **não avalia** e marca `custo_sem_base` |

Uma conversa **passa** numa métrica quando não tem violação válida dela (duas violações da mesma métrica contam uma reprovação só; marcada "não é erro" não conta).

## Fluxos principais (com diagramas)

### Análise diária

```mermaid
sequenceDiagram
    autonumber
    participant W as worker (cron 07h UTC)
    participant R as ganchos/qualidade.criar_rotina
    participant A as AnalisarDia
    participant F as FonteConversasSql
    participant D as domain.qualidade
    participant G as GravacaoQualidadeSql
    W->>R: analisar_qualidade_cron
    R->>R: dia = ontem em America/Sao_Paulo
    R->>A: analisar(dia)
    A->>F: conversas_do_dia(dia)
    F-->>A: ConversaAnalisada (turnos do rastro; historico com do_dia=False)
    loop cada conversa
        A->>G: mediana_custo(modelo, dia, 30 dias, amostra minima)
        A->>D: avaliar_conversa(conversa, limites, mediana)
        D-->>A: ResultadoConversa (violacoes, custo, custo_sem_base)
        A->>A: montar Trecho anonimizado de cada turno com violacao
    end
    A->>G: gravar_dia(dia, resultados, trechos)
    Note over G: apaga o dia, regrava e registra em qualidade_dias numa transacao; mantem "nao e erro"
    R->>G: apagar_anteriores_a(hoje - QUALIDADE_DIAS)
    Note over R,G: a limpeza roda mesmo se a analise falhar
```

**O que entra** (`FonteConversasSql.conversas_do_dia`): conversas com pelo menos um turno da IA no dia (00h a 24h de Brasília) em loja `situacao_agente = 'liberado'`, `Conversa.canal` e `Lead.canal` diferentes de `webchat` (simulador) e telefone sem o prefixo `demo:`. Os turnos anteriores ao dia entram como histórico; os posteriores ficam de fora. Os nomes do cliente (lead e ficha) vão em `nomes_do_cliente` para a anonimização. Teto de desconto e oportunidade vêm de `regras_preco` (lidos no momento da análise).

**Como cada turno é montado** (a partir de `rastro_turno.dados`): `entradas`, `ferramentas`, `texto_final` (a resposta enviada, quando `saidas_enviadas > 0`), `handoff.solicitado`, `chamadas_llm` (modelo) e `custo_usd`. `acordo_fechado` e `pedido_confirmado` são o campo que passou de vazio a preenchido no diff de `estado` do turno.

**Mediana de custo**: de `qualidade_conversas` do mesmo modelo nos 30 dias antes do dia, com no mínimo `QUALIDADE_AMOSTRA_MINIMA_CUSTO` conversas; abaixo disso, `custo_sem_base` e o `custo_alto` não é avaliado (a tela avisa).

### Consulta e "não é erro"

```mermaid
sequenceDiagram
    participant T as tela /qualidade (admin)
    participant API as /admin/qualidade
    participant C as ConsultarQualidade
    participant L as LeituraQualidadeSql
    T->>API: GET resumo, serie, violacoes (mesmo periodo e loja)
    API->>C: resumo / serie / violacoes
    C->>L: contagens agregadas (conversa aprovada = sem violacao valida)
    C-->>T: percentuais (dominio), variacao em pp, dias sem analise completados
    T->>API: PUT violacoes/{id}/nao-e-erro
    API->>L: UPDATE nao_e_erro_por, nao_e_erro_em (e commit)
    T->>API: recarrega resumo e serie (a marca saiu da conta)
```

O SQL conta, por métrica, as conversas sem violação válida; quem calcula o percentual e a variação é o código (`ValorMetrica`, `ConsultarQualidade`). `serie` completa os dias sem linha em `qualidade_dias` com `sem_analise = true`; um dia analisado sem nenhuma conversa vem com `analisadas = 0` e percentuais `null`.

### Comando para analisar ou refazer um dia

`cd backend && uv run python scripts/qualidade.py --analisar [--dia AAAA-MM-DD] [--database-url ...]`. Sem `--dia`, analisa ontem (Brasília). Refazer substitui o resultado do dia e **mantém** as marcações "não é erro" das violações de mesma chave. Não chama LLM e não tem custo. Recusa hoje e datas futuras (saída 2: "o dia ainda não terminou em Brasília"). Imprime quantas conversas analisou. Use para um dia perdido (worker parado) ou depois de ajustar um `QUALIDADE_*`.

### Tela `/qualidade` (admin)

- Filtros: **Loja** (`GET /admin/lojas`; se falhar, só "Todas as lojas"), **período** (7, 30 ou 90 dias; padrão 30, mesmo cálculo da tela Desempenho) e **Métrica** (só da lista de violações).
- Estados: carregando (esqueleto), erro com "Tentar de novo", "Nenhuma conversa analisada no período" e o conteúdo. Trocar filtro mantém a tela esmaecida (`aria-busy`) em vez de voltar ao esqueleto.
- `Cartoes`: um cartão por métrica (percentual e variação em pp; "—" e "Nenhuma conversa analisada" sem dado), o cartão "Tom da loja: Em breve" e o aviso de **custo sem base** quando alguma conversa do período ficou sem mediana.
- `Graficos`: percentual por dia das 4 métricas e conversas analisadas por dia, cada um com tabela alternativa; dia sem análise vira lacuna.
- Lista de violações com botão **Ver detalhe** (gaveta com a conversa do turno, a resposta anterior, a(s) resposta(s) da IA e as ferramentas) e **Não é erro** / **Desfazer**, com atualização otimista (reverte e avisa se a API falhar) e recarga dos números ao confirmar.

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    W["worker (nucleo-backend)<br/>cron analisar_qualidade"] --> AN["AnalisarDia"]
    CLI["scripts/qualidade.py"] --> AN
    AN --> FON["FonteConversasSql"]
    FON -->|"le"| RT[("rastro_turno,<br/>eventos, conversas,<br/>leads, fichas, regras_preco")]
    AN --> DOM["domain/qualidade<br/>+ domain/anonimizar"]
    DOM -->|"reusa"| REP["domain/preco_aparelho,<br/>domain/repeticao,<br/>domain/guarda_entrada"]
    AN --> GRA["GravacaoQualidadeSql"]
    GRA --> QT[("qualidade_*")]
    FE["tela /qualidade"] -->|"HTTP + cookie"| API["/admin/qualidade"]
    API --> EQ["admin_autorizada (auth)"]
    API --> CON["ConsultarQualidade<br/>MarcarNaoEErro"]
    CON --> LEI["LeituraQualidadeSql"]
    LEI --> QT
```

- **agente**: a análise lê o que o agente grava (`rastro_turno`, [agente.md](agente.md)); nada muda no agente nem no prompt.
- **auth**: `admin_autorizada` protege as rotas e `usuarios.admin` decide quem vê a tela ([auth.md](auth.md)).
- **domínio**: as checagens reaproveitam `pede_preco`, `repeticao` e `mascarar_cartao` ([dominio.md](dominio.md)); `domain/qualidade` não importa o resto do projeto.
- **núcleo**: cron, composição e settings em [nucleo-backend.md](nucleo-backend.md).
- **frontend**: ver [frontend.md](frontend.md) e [../painel.md](../painel.md).

## Configuração (variáveis de ambiente)

Em `backend/app/infra/settings.py` e `.env.example`. Os limites são lidos pelo worker (`limites_de_qualidade`): mudar vale a partir do próximo reinício do worker e **não reescreve dias já gravados** (use `scripts/qualidade.py` para refazer).

| Variável | Padrão | Efeito |
|---|---|---|
| `QUALIDADE_DIAS` | `90` | Dias que o resultado fica no banco; a rotina diária apaga o mais velho |
| `QUALIDADE_RESPOSTAS_ATE_O_PRECO` | `2` | Respostas que o cliente espera até o primeiro preço (acima: `preco_demorou`) |
| `QUALIDADE_FERRAMENTAS_POR_TURNO` | `4` | Acima disso: `ferramentas_demais` |
| `QUALIDADE_REPETICOES_LOOP` | `2` | Mesma ferramenta e mesma entrada no turno a partir de quantas vezes é `loop_de_ferramenta` |
| `QUALIDADE_FATOR_CUSTO` | `2` | Custo do dia acima de quantas vezes a mediana do modelo é `custo_alto` |
| `QUALIDADE_AMOSTRA_MINIMA_CUSTO` | `20` | Conversas do modelo nos 30 dias anteriores para a mediana valer |

O cron fica em `hour=7, minute=0` UTC (04h de Brasília), `unique=True`, `timeout=1800`, `keep_result=0`, `run_at_startup=False` (`WorkerSettings.cron_jobs`). Não chama nenhuma API paga.

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/qualidade/test_valor_liberado_nao_dito.py` (spec 059), `test_checagens.py` (inclui o `preco_demorou` do 2º pedido), `test_agregacao.py` | Cada checagem (positivos e negativos, recusa de negócio, saída indisponível, limites), agregação, mediana, percentual com 1 casa e dia sem conversa |
| `backend/tests/unit/domain/test_anonimizar.py` | Telefone, e-mail, CPF (validado), cartão, nomes (sem caixa nem acento) e valores `R$` preservados |
| `backend/tests/unit/application/test_analisar_dia.py`, `.../qualidade/test_consultar_qualidade.py` | `AnalisarDia` com fontes e gravação falsas (nenhuma LLM injetada), trecho anonimizado e limitado; resumo, variação, série e períodos inválidos |
| `backend/tests/unit/infra/test_ganchos_qualidade.py`, `test_worker_qualidade.py` | Rotina (ontem em Brasília independente do relógio do servidor, limpeza mesmo com falha, limites vindos do settings) e cron registrado às 07h UTC e único |
| `backend/tests/unit/adapters/test_qualidade_api.py`, `backend/tests/unit/test_rotas_admin.py` | API com 401/403/404/422 e a varredura das rotas `/admin/*` |
| `backend/tests/unit/scripts/test_qualidade.py` | Comando: ação obrigatória e data válida, dia padrão, impressão da contagem, recusa de hoje e futuro |
| `backend/tests/integration/test_qualidade_fonte.py` | Fonte SQL: filtros (webchat, demo, loja não liberada), turnos, truncagem, trecho anonimizado |
| `backend/tests/integration/test_qualidade_gravacao.py`, `test_qualidade_consulta.py`, `test_qualidade_api.py`, `test_qualidade_script.py` | Regravar o dia mantendo marcações, limpeza de 90 dias, mediana mínima, resumo/série/lista, marcar e desmarcar |
| `backend/tests/integration/test_migration_0016.py` | Migration sobe e desce, usuários existentes nascem sem `equipe` (a 0017 não a remove) e as tabelas guardam e apagam em cascata |
| `frontend/src/features/qualidade/__tests__/{qualidade,pagina}.test.tsx`, `formatar.test.ts`; `components/layout/nav-items.test.ts`, `app-shell.test.tsx`; `components/ui/seletor-periodo.test.tsx` | Tela, "Não é erro" otimista, acesso só do admin, menu e seletor |

## Pegadinhas e dívidas técnicas

- **O dia de hoje nunca está na conta**: a análise é do dia anterior, às 04h de Brasília. Se o worker estiver parado nessa hora, o dia fica "sem análise" **sem nenhum alerta**; só o comando `scripts/qualidade.py --analisar --dia ...` recupera. E o `rastro_turno` dura 30 dias (`RASTRO_DIAS`): dia mais velho que isso volta vazio.
- **A limpeza dos 90 dias roda mesmo se a análise falhar** (bloco `finally` em `criar_rotina`), então uma falha de análise não deixa o banco crescer, mas também não é reportada além do log.
- **Heurísticas de texto em português** (`acao_fantasma`, `linguagem_de_sistema`, `valor_sem_origem`, `mais_de_uma_pergunta`, `preco_demorou`) podem dar falso positivo e falso negativo em conversa real. Por isso o botão "Não é erro" existe; ajustes entram como issue `pos-revisao`. As checagens ficaram **conservadoras** de propósito.
- **O teto de desconto é o da config atual da loja** no momento da análise: uma mudança de teto no próprio dia pode gerar um falso positivo raro.
- **Checagens duplicadas com `backend/evals/`**: o domínio novo reimplementa a lógica sobre o formato de produção (o domínio não importa `evals`). As duas réguas podem divergir até a M28 unificá-las.
- **`respostas` do turno tem no máximo um texto**: vem de `rastro.texto_final` (o `saidas_enviadas` do rastro é só uma contagem). Mensagens enviadas fora do turno (aviso pronto, vigia, follow-up) não são analisadas.
- **`custo_sem_base` também vale quando o custo é desconhecido** (turno sem `custo_usd`), não só sem mediana. Nos primeiros 30 dias de produção (ou para um modelo novo), com menos de 20 conversas, o aviso "Custo sem base de comparação" aparece e a Eficiência fica incompleta.
- **A mediana de custo depende de dias já analisados**: dia perdido ou refeito muda a base dos dias seguintes (o comando refaz um dia só, não os posteriores).
- **O trecho guardado é texto de conversa real**, anonimizado por heurística (telefone, e-mail, CPF, cartão e nomes do lead e da ficha). Dado pessoal fora desses padrões (endereço, apelido) pode passar. Por isso só o admin lê e o trecho some junto com a violação aos 90 dias.
- **`lead_id` e `conversa_id` não têm FK**: apagar o lead no painel não apaga o histórico da qualidade (de propósito), mas o detalhe não leva de volta à conversa.
- **O 403 da API do admin vira "sessão inválida" no cliente** (`lib/api/cliente.ts` trata 401 e 403 igual); por isso `PaginaQualidade` nem chama a API para quem não é admin. O controle real é o 403 do servidor.
- **`SeletorPeriodo` é novo e só a Qualidade o usa**: a tela Desempenho ainda tem o seu grupo de botões inline (`desempenho.tsx`). Quando alguém mexer nela, vale trocar pelo componente.
- **`Metrica` não tem CHECK no banco** (`qualidade_violacoes.metrica` é texto livre); métrica nova (o `tom` da M27) não exige migration, mas o tipo do OpenAPI e os rótulos da tela precisam acompanhar.
- **A tech-spec cita `tests/integration/test_qualidade_sql.py`** nos critérios de aceite; no código os testes de SQL estão divididos em `test_qualidade_{fonte,gravacao,consulta}.py`.
- **Quem era `equipe` (M25) perdeu o acesso na M26**: só `usuarios.admin` vale; é preciso criar o login com `scripts/admin.py --criar`. As rotas mudaram de `/equipe/*` para `/admin/*` sem alias (o cliente TS foi regerado junto).
- **`preco_demorou` não conhece a trava do preço (M34, spec 023).** Desde o M34 o valor do aparelho só sai com capacidade e data da compra respondidas (`consultar_preco` devolve `bloqueado`). Cliente que pede o preço sem ter dito nenhuma das duas recebe a capacidade na 1ª resposta, a data na 2ª e o valor na 3ª; como a checagem conta a resposta e só depois procura o R$ (`checagens.py::preco_demorou`), a 3ª já passa de `QUALIDADE_RESPOSTAS_ATE_O_PRECO` (2) e é acusada **mesmo trazendo o valor**. Falso positivo que a checagem não separa (ela só vê o texto); o botão "Não é erro" cobre, e ajustar o limite ou a checagem fica como issue `pos-revisao`. Previsto pela leitura do código, não verificado em conversa real.
- **A checagem `desconto_acima_do_teto` ignora o teto em % (M35, spec 024).** `qualidade_fonte.py` lê só `regras_preco.desconto_teto` (reais), então uma loja com `desconto_teto_pct` pode ter desconto legítimo marcado como violação de `regras` quando o teto em % do aparelho passa do teto em reais (ex.: 3% de R$ 5.000 = R$ 150 contra um teto em reais de R$ 100). Os campos `teto_desconto` de `ConversaAnalisada` e o limite são só em reais. Pendência: a fonte passar a calcular o teto por conversa (preço mostrado) ou o painel manter o teto em reais coerente.
- **Saída truncada de proposta com desconto pode ficar sem conferência (spec 077).** A fonte completa a saída truncada do rastro (acima de 4 KB) pela transcrição, que é a cópia lida pela IA, agora sem as chaves do desconto: o começo não bate (`saida_disponivel=False`) ou vem sem o bloco `desconto`, e `desconto_acima_do_teto` não a vê. Saídas até 4 KB ficam inteiras no rastro e são conferidas como antes.
- **A checagem `mais_de_uma_pergunta` passa a ver o que antes o código cortava (spec 052).** Até a spec 052 o corte `uma_pergunta` tirava a segunda pergunta antes do envio; agora ele não existe, e uma resposta que sai com duas perguntas (a reescrita não resolveu) vira violação nesta análise, junto com o evento `objetivo_nao_cumprido` (`duas_perguntas`). Uma alta nessa métrica depois do deploy da spec 052 não é regressão do analisador.
- **A lista de `linguagem_de_sistema` é curta de propósito (spec 056).** "No sistema" também pega frase legítima como "o iPhone está no sistema da loja" (falso positivo possível); a exceção só cobre "sistema operacional/iOS/Android". A lista cresce com os casos que o dono apontar. A checagem do eval (`sem_frases_proibidas` do caso `real_2026_12_17_preto_t4`) tem a sua própria lista, repetida à mão: se uma mudar, mude a outra.
- **`preco_demorou` passou a contar do 2º pedido (spec 059).** O 1º pedido pode esperar o produto definido e a data, então a checagem só começa a esperar no 2º pedido sem valor e o falso positivo descrito acima (valor na 3ª resposta) deixa de aparecer; o 2º pedido agora libera o valor na hora. Uma queda na taxa de `preco_demorou` depois do deploy da spec 059 não é melhora da IA: é a regra nova. O "a partir de" também conta como valor (qualquer R$ na resposta encerra a espera).
- **`valor_liberado_nao_dito` é o preço da voz natural (spec 059).** Sem a colagem, a taxa dessa checagem mostra quantas vezes a IA esqueceu o valor depois da reescrita; uma alta depois do deploy é esperada e é o número a baixar pelo prompt. Ela olha só o **texto** (qualquer R$ na resposta basta, não confere que é o valor certo: isso é do `valor_sem_origem`), então a IA que diz outro valor da ferramenta passa.

## Specs relacionadas

- [013-raio-x-producao](../specs/013-raio-x-producao/prd.md) — análise diária da qualidade da IA nas conversas reais, API e tela da equipe, `usuarios.equipe` e migration 0016 (issues #273, #274, #275, #276, #277) ([tech-spec](../specs/013-raio-x-producao/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md) — a marca `equipe` vira admin geral sem loja: rotas `/equipe/*` → `/admin/*`, `GET /equipe/lojas` → `GET /admin/lojas` e tela só para admin (#285) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md) — não alterou este módulo, mas introduziu o teto em % que a checagem `desconto_acima_do_teto` ainda não lê (ver pegadinhas) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [052-proximo-passo-unico](../specs/052-proximo-passo-unico/prd.md) — não alterou este módulo, mas o fim do corte da segunda pergunta muda o que a checagem `mais_de_uma_pergunta` enxerga ([tech-spec](../specs/052-proximo-passo-unico/tech-spec.md))
- [056-abertura-e-voz-de-vendedora](../specs/056-abertura-e-voz-de-vendedora/prd.md) — checagem `linguagem_de_sistema` (`fala_fiel`, `FRASES_DE_SISTEMA`); sem mudança de rota, tabela nem tela ([tech-spec](../specs/056-abertura-e-voz-de-vendedora/tech-spec.md))
- [059-momento-do-preco-e-opcao-unica](../specs/059-momento-do-preco-e-opcao-unica/prd.md) — checagem `valor_liberado_nao_dito` (`regras`) e `preco_demorou` contando do 2º pedido; sem mudança de rota, tabela nem tela ([tech-spec](../specs/059-momento-do-preco-e-opcao-unica/tech-spec.md)).
