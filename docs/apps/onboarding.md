# Onboarding guiado e liberação do agente

> Código: `backend/app/domain/onboarding.py`, `backend/app/application/onboarding/`, `backend/app/adapters/inbound/http/{onboarding,schemas_onboarding,simulador,ia_loja}.py`, `backend/app/adapters/outbound/db/onboarding.py`, `backend/app/adapters/outbound/simulador/`, `backend/app/infra/{situacao_lojas,simulador}.py`, `backend/scripts/liberar_loja.py`. O interruptor "IA atendendo" vive em `frontend/src/features/configuracoes/ia-loja.tsx` e o selo na tela Lojas em `frontend/src/features/lojas/lista-lojas.tsx`. A tela vive em `frontend/src/features/onboarding/` e `frontend/src/components/layout/aviso-situacao.tsx` (ver [frontend.md](frontend.md) e [../painel.md](../painel.md)).

## Visão geral (para quem não é técnico)

Quando a equipe cria uma loja nova, **a IA nasce desligada**. O dono entra no painel pela primeira vez, troca a senha provisória e cai direto num **onboarding em três capítulos** ("Sua loja", "Suas regras" e "Conectar"; desde a spec 019 o painel agrupa as onze abas do servidor, dez obrigatórias e uma opcional, "Como sua loja atende"; desde a spec 043 os capítulos são os grupos de uma **trilha de etapas** ao lado da etapa aberta, com o estado de cada uma e "N de 10 prontas"), com perguntas com respostas prontas (botões grandes) em vez de formulários técnicos. A etapa "Sobre o seu negócio" faz **uma pergunta por vez**, e a explicação longa de cada cartão fica atrás de um botão "?". Ele responde sobre o negócio (quantos atendimentos por mês, quantos vendedores, qual ERP, o que espera da IA), preenche as regras da loja (preço, pagamento, taxas, troca, estoque, WhatsApp), se quiser conta como a equipe atende (a aba opcional, que dá voz própria à IA e é testada sozinha: ver [perfil-atendimento.md](perfil-atendimento.md)) e **envia**. Desde a spec 061 não existe mais "vou ver isso na reunião": cada etapa só fica pronta quando está de fato preenchida (a equipe usa a reunião para liberar a loja, não para completar o onboarding). Nas Taxas, quem tem o ERP conectado pode puxar as taxas do cartão do próprio ERP com um botão.

Depois do envio, a equipe lê as respostas, marca a **reunião** com o cliente e, fechado o contrato, **libera** o agente por um comando no servidor. Até lá o cliente usa o painel inteiro (Hoje, Conversas com Quadro e Lista, Desempenho, Ajustes) e pode **testar a IA no Simulador** (botão **Testar a IA**), que responde normalmente; mas os clientes reais da loja (WhatsApp) **não recebem resposta da IA**: a conversa entra no Kanban e em Conversas, e o vendedor pode assumir e responder pelo painel.

Analogia: a loja nova é uma **loja com a porta fechada e o letreiro apagado**. O dono arruma tudo lá dentro (onboarding) e pode ensaiar o atendimento com um cliente de mentira (Simulador). Só quando a equipe vira a placa para "aberto" (liberar) é que o público entra e a IA atende.

As quatro situações do agente de cada loja:

| Situação | Quando | A IA responde cliente real? |
|---|---|---|
| `aguardando_onboarding` | Loja nova; onboarding ainda não enviado | Não |
| `aguardando_liberacao` | Onboarding enviado, reunião ainda não feita | Não |
| `liberado` | A equipe liberou | Sim |
| `suspenso` | A equipe suspendeu | Não |

Lojas que já existiam antes da migration 0011 ficaram `liberado` (continuam atendendo). A loja demo (`seed`) é forçada a `liberado` a cada execução.

### O interruptor "IA atendendo" (spec 044)

**Visão leiga:** além da liberação da equipe, o **dono** tem um botão no topo de **Ajustes**, "IA atendendo". Desligado, a IA fica calada para os clientes reais (turno, vigia, varredura, retorno da IA e follow-up), como se a loja estivesse suspensa, mas **sem mexer na liberação da equipe**: ao religar, a IA volta a responder as mensagens **seguintes** (o que chegou enquanto estava desligada não é respondido depois). Desligar pede confirmação ("Desligar a IA?"); ligar não. Se a equipe suspendeu a loja ou ela ainda não foi liberada, o botão fica travado com o motivo ("Suspensa pela equipe" ou "Aguardando liberação da equipe"). Na tela **Lojas** (admin) uma loja liberada cuja IA foi desligada pelo dono ganha o selo "IA desligada pela loja", para a equipe não confundir com um defeito.

**Técnico:** a pausa é a coluna `lojas.ia_pausada` (boolean, padrão `false`, migration 0028), **separada** de `situacao_agente`: liberar e suspender (`SituacaoLojasSql.definir`) não tocam nela, então a escolha do dono sobrevive a uma suspensão seguida de nova liberação. A IA atende só com `situacao = liberado` **e** `ia_pausada = false` (regra no domínio, `ia_pode_responder(situacao, e_simulador=, pausada=)`: o simulador responde sempre; senão `pausada` calada; senão só `liberado`). O dono pode gravar a pausa **em qualquer situação** (ela passa a valer quando a loja estiver liberada); só a tela trava o botão nas outras situações. Para a varredura não responder, ao religar, o que chegou com a IA calada (pausa, suspensão ou aguardando liberação), o turno que consome a entrada nessas situações grava o evento `ia_calada` (payload `mensagem_id` da última entrada) e a consulta da varredura exclui a conversa cuja última entrada o tem; a mensagem seguinte é outra e volta a valer (ver [atendimento-handoff.md](atendimento-handoff.md), varredura).

## Responsabilidades

- Guardar a **situação do agente** por loja e as regras de transição (`enviar`, `liberar`, `suspender`) no domínio, nunca na tela.
- Calcular o estado das 11 abas (10 obrigatórias e 1 opcional; completa, pendências em frases para o usuário) e o que impede o envio.
- Guardar as respostas de "Sobre o seu negócio" (`onboarding_lojas`).
- Expor a API do dono (`/lojas/{id}/onboarding*`) e a abertura de sessão do simulador (`POST /lojas/{id}/simulador/sessoes`). O restante do Simulador (chat autenticado e barra de depuração) está em [simulador.md](simulador.md).
- Oferecer a **trava única** (`GuardaLiberacao`) que o turno da IA, o vigia do silêncio, os comandos do cliente e o follow-up consultam antes de enviar qualquer resposta automática; desde a spec 044 ela considera também a **pausa do dono** (`lojas.ia_pausada`).
- Expor a API do interruptor da IA (`GET/PUT /lojas/{id}/ia`, `CasosIaLoja`): o dono (e o admin ao abrir a loja) liga e desliga a IA sem alterar a situação do agente.
- Oferecer o comando da equipe `scripts/liberar_loja.py` (listar, ver, liberar, suspender) **e**, desde a spec 014 (M26), as mesmas operações pela API do admin geral (`/admin/lojas/...`) para a tela **Lojas** do painel: criar loja, liberar, suspender, redefinir senha do dono e ver/derrubar o perfil de atendimento em uso.
- **Não** faz: recalcular nada de preço ou troca, nem avisar o dono (liberar não manda e-mail). O comando continua valendo (a tela e o comando usam os mesmos casos de uso).

## Arquivos (tabela: arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/domain/onboarding.py` | Regras puras: `SituacaoAgente`, `Aba`, `ABAS_OPCIONAIS`, `RespostasNegocio` e enums das perguntas, `validar_respostas`, `faltantes_negocio`, `avaliar_abas`, `pendencias_envio`, transições `enviar`/`liberar`/`suspender`, `ia_pode_responder` (com `pausada`, spec 044), `negocio_editavel`; exceções `OnboardingIncompleto`, `TransicaoInvalida`, `LiberacaoSemEnvio` |
| `backend/app/application/onboarding/portas.py` | Portas (`Protocol`): `RepositorioOnboarding`, `SituacaoLojas`, `SessoesSimulador`, `ConexaoWhatsapp`, `ChecklistLoja`, `ConsultaPerfilAtendimento`; `ResumoLoja` (ganhou `ia_pausada`) e `SituacaoAtual` (`NamedTuple` `situacao`, `enviado_em`, `pausada` que `SituacaoLojas.obter` devolve no lugar da tupla antiga); `SituacaoLojas` ganhou `definir_pausa` |
| `backend/app/application/onboarding/casos_de_uso.py` | `CasosOnboarding` (dono: `estado`, `salvar_negocio`, `enviar`; recebe a porta opcional `perfis`), `CasosLiberacao` (equipe: `listar`, `ver`, `liberar`/`suspender` por e-mail do dono e `liberar_loja`/`suspender_loja`/`email_do_dono` por `loja_id`, usados pela tela Lojas), `EstadoOnboarding` |
| `backend/app/application/onboarding/guarda.py` | `GuardaLiberacao`: `situacao_ia(loja, canal, contato)` (`atende`, `nao_liberada` ou `fora_do_horario`, spec 034), `ia_atende` (= `situacao_ia is atende`), `ia_liberada` (liberação e pausa, sem o horário; usada pelos comandos do cliente), `loja_liberada(loja)` (follow-up: liberada, sem pausa e no horário da IA) e `inicio_do_fechamento(loja)`. Desde a spec 044 todas leem a pausa do dono além da situação; `horario_da_ia(loja)` (spec 073: o horário cru, para calcular o lembrete da visita; o envio do lembrete usa `loja_liberada`) |
| `backend/app/application/onboarding/ia_loja.py` | `CasosIaLoja` (`ler`, `definir_pausa`; 404 via `LojaNaoEncontrada`) e `EstadoIa` (`situacao`, `pausada` e a propriedade `ligada` = `liberado` e não pausada) |
| `backend/app/application/onboarding/conexao.py` | `ConexaoWhatsappGateway`: traduz o `WhatsAppGateway` para `True`/`False`/`None` |
| `backend/app/application/onboarding/memoria.py` | Implementações em memória (repositório, situações, sessões do simulador, checklist e WhatsApp falsos) para testes |
| `backend/app/adapters/inbound/http/onboarding.py` | Router `/lojas/{loja_id}/onboarding` (3 rotas; `loja_autorizada_admin_altera`) |
| `backend/app/adapters/inbound/http/admin_operacao.py` | Router `/admin/lojas` (`admin_autorizada`): criar loja, liberar, suspender, redefinir senha e perfil em uso (ver/derrubar); monta os casos de uso no próprio arquivo a partir dos getters existentes |
| `backend/app/adapters/inbound/http/ia_loja.py` | Router `GET/PUT /lojas/{loja_id}/ia` (`loja_autorizada_admin_altera`); `IaLojaSchema`, `PausaIn`; o `PUT` comita a sessão |
| `backend/app/adapters/inbound/http/simulador.py` | Router `/lojas/{loja_id}/simulador`: `POST /sessoes` (aqui) e `GET /sessoes/{sessao}/depuracao` (ver [simulador.md](simulador.md)) |
| `backend/app/adapters/inbound/http/schemas_onboarding.py` | `RespostasNegocioSchema`, `EstadoAbaSchema`, `EstadoOnboardingSchema`, `SessaoSimuladorSchema` |
| `backend/app/adapters/outbound/db/onboarding.py` | `RepositorioOnboardingSql` (upsert por coluna), `SituacaoLojasSql` (`obter` devolve `SituacaoAtual`; `definir_pausa`; `listar` traz `ia_pausada`), conversão `respostas_para_json`/`respostas_de_json` |
| `backend/app/adapters/outbound/simulador/sessoes_redis.py` | `SessoesSimuladorRedis`: chave `[prefixo]simulador:<loja>:<sessao>`, TTL 30 dias |
| `backend/app/infra/situacao_lojas.py` | `SituacaoLojasPorFabrica`: `SituacaoLojas` com sessão curta por consulta (e `definir_pausa` com commit próprio), para quem não tem sessão própria (gancho dos comandos do cliente) |
| `backend/app/infra/simulador.py` | `PREFIXO_SIMULADOR = ""`: prefixo comum de API e worker (constante, não é variável de ambiente) |
| `backend/app/infra/composicao.py` | `montar_guarda`, `montar_casos_onboarding`; a guarda é injetada no processador da conversa e no follow-up |
| `backend/app/infra/dependencias.py` | `get_casos_onboarding`, `get_sessoes_simulador`, `get_casos_ia_loja` |
| `backend/scripts/liberar_loja.py` | CLI da equipe (`--listar`, `--ver`, `--liberar [--forcar]`, `--suspender`) |
| `backend/migrations/versions/0011_onboarding_liberacao.py` | Colunas de `lojas` e a tabela `onboarding_lojas` ([../database.md](../database.md)) |
| `backend/migrations/versions/0028_ia_pausada.py` | `lojas.ia_pausada` (spec 044) |

## Entidades e dados (resumo + link para ../database.md)

- **`lojas.situacao_agente`** (texto com CHECK) e **`lojas.onboarding_enviado_em`**: a situação e a data do envio.
- **`lojas.ia_pausada`** (boolean, padrão `false`, spec 044): a pausa do dono, independente da situação.
- **`onboarding_lojas`** (uma linha por loja, criada na primeira gravação): `respostas_negocio` (JSONB com as 11 respostas). A coluna `abas_adiadas` (JSONB) continua na tabela, **sem uso** desde a spec 061: ninguém lê nem grava; ficou para o rollback do CD voltar à versão anterior sem quebrar.
- **Redis** `[prefixo]simulador:<loja>:<sessao>`: marca uma sessão de chat web como sendo do simulador autenticado do painel.
- Detalhes de campos, defaults e a migration em [../database.md](../database.md) (seções 3.1, 3.18, 5 e 6).

### As 11 abas (ordem do servidor = ordem de `Aba`; 10 obrigatórias e 1 opcional)

**Os capítulos não existem no servidor.** O backend continua com as 11 abas, o mesmo estado e as mesmas validações; o agrupamento em capítulos é só do frontend (`frontend/src/features/onboarding/capitulos.ts`, ver [frontend.md](frontend.md)): **Sua loja** = `negocio`, `loja`, `vendedores`, `atendimento`; **Suas regras** = `preco`, `pagamento`, `taxas`, `troca`, `estoque`; **Conectar** = `whatsapp`, `revisao`. Por isso a ordem de navegação do painel (Atendimento logo depois de Vendedores) **difere** da ordem de `Aba` abaixo (Atendimento entre WhatsApp e Revisão). Desde a spec 043 não há mais "capítulo pronto": a trilha mostra o estado de cada etapa (Feita, Agora, Falta), e o Continuar vai para a **próxima etapa que falta** (`proximaQueFalta`), não para a vizinha; só o Voltar segue a ordem fixa (ver [frontend.md](frontend.md)).

| Aba | De onde vem "completa" |
|---|---|
| `negocio` | As 9 perguntas obrigatórias respondidas (`desafio` é opcional) e `validar_respostas` sem erro |
| `loja` | Item `perfil` do checklist da configuração **e** a garantia cadastrada (spec 029): enquanto `FatosOnboarding.garantia_cadastrada` for falso a aba ganha a pendência `"Garantia"` (`PENDENCIA_GARANTIA`), que o envio mostra como "Loja: Garantia" |
| `vendedores` | Item `vendedores` |
| `preco` | Item `regras_preco` |
| `pagamento` | Item `pagamento` |
| `taxas` | Item `taxas` |
| `troca` | Item `tabela_troca` |
| `estoque` | Só o item `estoque` (spec 058: o `mapeamento_sku` saiu da aba). Com conexão ERP salva, completa com 1+ aparelho; com 0, pendência "confirme os aparelhos pendentes na tela Estoque" |
| `whatsapp` | WhatsApp conectado (consulta à Evolution); `None` = não deu para consultar, conta como pendente (pendências "conecte o número da loja" ou "não foi possível conferir o WhatsApp agora; tente de novo") |
| `atendimento` (**opcional**) | A loja já mandou alguma versão do perfil de atendimento (`FatosOnboarding.perfil_atendimento_enviado`, via `ConsultaPerfilAtendimento.tem_versao`, de qualquer situação). Nunca vira pendência de envio e **não entra na contagem** `concluidas`/`total` (o total continua 10) |
| `revisao` | `situacao != aguardando_onboarding` (ou seja, o onboarding foi enviado) |

Desde a spec 061 **não há aba "adiada"**: `EstadoAba` tem só `aba`, `completa` e `pendencias`, e `completa = not pendencias` (aba vazia é pendente; marcas antigas de `abas_adiadas` não valem mais). O checklist vem de `CasosDeUsoConfig.checklist` (mesma fonte do antigo `GET /onboarding/checklist`, que continua existindo: ver [config-loja.md](config-loja.md)). As abas `revisao` e `atendimento` nunca entram nas pendências de envio. A aba `atendimento` fica entre `whatsapp` e `revisao` e reaproveita o formulário (9 perguntas, com o rapport) da página "Como sua IA atende"; o envio, com o aceite, vale na hora (sem teste) e a aba mostra a versão em uso ([perfil-atendimento.md](perfil-atendimento.md)); no frontend ela tem o rótulo "opcional", o botão "Pular por agora" e não conta como pendente em `primeiroPendente` nem na tela de Revisão.

## Interfaces

### Rotas (todas com `loja_autorizada_admin_altera`: o dono da loja e o admin geral)

| Método e rota | Handler | O que faz | Erros |
|---|---|---|---|
| `GET /lojas/{loja_id}/onboarding` | `obter_estado` | `EstadoOnboardingSchema`: situação, `enviado_em`, 11 abas (`completa`, `pendencias`), `concluidas`/`total` (só as 10 obrigatórias), `pode_enviar`, `pendencias_envio`, `negocio`, `negocio_editavel` | 404 loja inexistente |
| `PUT /lojas/{loja_id}/onboarding/negocio` | `salvar_negocio` | Grava as respostas (parcial vale; lista vazia limpa). Devolve o estado novo | 404; 409 se a situação não é `aguardando_onboarding`/`aguardando_liberacao` (`negocio_editavel`), com "A loja já foi liberada: as respostas do negócio ficam só para consulta."; 422 (`erp_outro` vazio com ERP "outro", textos longos demais) |
| `POST /lojas/{loja_id}/onboarding/enviar` | `enviar` | `aguardando_onboarding` -> `aguardando_liberacao` e grava `onboarding_enviado_em` | 404; 409 `OnboardingIncompleto` (um erro `onboarding` por pendência) ou "Onboarding já enviado." |
| `GET /lojas/{loja_id}/ia` | `ler_ia` (`ia_loja.py`) | `{situacao, pausada, ligada}`; `ligada` = `liberado` e não pausada | 404 loja inexistente |
| `PUT /lojas/{loja_id}/ia` | `definir_pausa` (`ia_loja.py`) | Corpo `{pausada: bool}`; grava em qualquer situação e devolve o mesmo corpo do GET (commit na rota) | 404 |
| `POST /lojas/{loja_id}/simulador/sessoes` | `criar_sessao` | Cria `uuid4().hex` (32 caracteres: cabe no `SessaoPath` do chat do Simulador e em `leads.telefone`) e registra no Redis. Devolve `{sessao}` (201) | |

O contrato dos erros segue o padrão `{"erros": [{"campo", "mensagem"}]}` (handlers em `adapters/inbound/http/erros.py`: `OnboardingIncompleto` e `TransicaoInvalida` viram 409; `_MENSAGEM_TRANSICAO` traduz as ações `enviar` e `salvar o negócio`). `IdentidadeSchema` de `GET /auth/eu` ganhou `situacao_agente` ([auth.md](auth.md)).

### Perguntas de "Sobre o seu negócio"

| Campo | Tipo | Opções |
|---|---|---|
| `atendimentos_mes` | uma | `ate_100`, `de_100_a_500`, `de_500_a_2000`, `mais_de_2000` |
| `vendedores` | uma | `um`, `de_2_a_5`, `de_6_a_10`, `mais_de_10` |
| `condicao` | uma | `novos`, `seminovos`, `ambos` |
| `marcas` | várias | `apple`, `samsung`, `motorola`, `xiaomi`, `outras` |
| `aceita_troca` | sim/não | boolean |
| `ticket_medio` | uma | `ate_1500`, `de_1500_a_3000`, `de_3000_a_6000`, `mais_de_6000` |
| `erp` / `erp_outro` | uma + texto | `mercado_phone`, `outro` (exige `erp_outro`, máx. 100), `nenhum` |
| `canais` | várias | `whatsapp`, `instagram`, `site`, `loja_fisica` |
| `objetivos` | várias | `responder_rapido`, `fora_do_horario`, `qualificar`, `vender_troca` |
| `desafio` | texto opcional | máx. 500 caracteres |

### Portas -> adaptadores

| Porta | Adaptador | Observação |
|---|---|---|
| `RepositorioOnboarding` | `RepositorioOnboardingSql` | só faz `flush`/`execute`; quem comita é o router (`db.commit()`) |
| `SituacaoLojas` | `SituacaoLojasSql` (dentro de uma sessão da requisição) e `SituacaoLojasPorFabrica` (sessão curta por consulta) | `definir(..., enviado_em=None)` **não** apaga a data já gravada e **não** mexe na pausa; `definir_pausa` só mexe na pausa |
| `SessoesSimulador` | `SessoesSimuladorRedis` | API registra, worker consulta; mesmo prefixo |
| `ConexaoWhatsapp` | `ConexaoWhatsappGateway` | `ErroGateway` (Evolution fora) vira `None`; loja sem instância vira `False` |
| `ChecklistLoja` | `CasosDeUsoConfig` | já existia; na spec 029 a porta ganhou `obter_perfil(loja_id)` (o onboarding lê dele a garantia; o `ChecklistFalso` de `memoria.py` devolve um perfil com `garantia="90 dias"` por padrão) |
| `ConsultaPerfilAtendimento` | `ConsultaPerfilSql` (`infra/perfil_atendimento.py`) | injetada por `montar_casos_onboarding`; sem ela (`perfis=None`, testes antigos) a aba conta como não enviada |

### Comando da equipe (`scripts/liberar_loja.py`)

```text
cd backend
uv run python scripts/liberar_loja.py --listar
uv run python scripts/liberar_loja.py --ver --email dono@loja.com
uv run python scripts/liberar_loja.py --liberar --email dono@loja.com [--forcar]
uv run python scripts/liberar_loja.py --suspender --email dono@loja.com
```

| Ação | O que faz | Saída |
|---|---|---|
| `--listar` | Tabela: loja, e-mail do dono, situação e quando enviou (fuso America/Sao_Paulo) | 0 |
| `--ver` | Situação e as respostas de "Sobre o seu negócio" em português, para ler antes da reunião | 0; 1 e-mail não encontrado |
| `--liberar` | Qualquer situação vira `liberado`, **exceto** `aguardando_onboarding` sem `--forcar` | 2 (`LiberacaoSemEnvio`) |
| `--suspender` | Só de `liberado` (ou já `suspenso`); outras situações são erro | 2 (`TransicaoInvalida`) |

`--email` é obrigatório menos em `--listar`; `--forcar` só vale com `--liberar`; usa o banco das settings ou `--database-url`. Só comita se deu certo.

### Operação pelo admin geral (`/admin/lojas`, tela Lojas)

**Visão leiga:** o que antes só dava para fazer rodando um comando na VPS agora tem tela: o admin abre **Lojas**, vê cada loja com a situação da IA e clica em **Liberar IA**, **Suspender IA**, **Redefinir senha** ou **Derrubar perfil** (só nas lojas que têm um perfil em uso), e cria loja nova pelo botão **Nova loja**. As regras são as mesmas dos comandos (`liberar_loja.py`, `criar_loja.py`, `redefinir_senha.py`, `perfil_atendimento.py` ver/recusar; o perfil já não passa por aprovação, ver [perfil-atendimento.md](perfil-atendimento.md)).

Todas com `Depends(admin_autorizada)` (401 sem sessão; 403 se não é admin ativo). O parâmetro do caminho é `{id}`, **não** `{loja_id}` (a varredura de rotas trata todo `{loja_id}` como rota de lojista). Os erros trazem `codigo` estável ao lado de `erros` (`erros.py`); a tela decide pelo `codigo`.

| Rota | Corpo | Resposta | Erros |
|---|---|---|---|
| `GET /admin/lojas` (`admin.py`) | — | `[{id, nome, email_dono, situacao, enviado_em, perfil_em_uso, ia_pausada}]` por nome (`perfil_em_uso`: número da versão do perfil em uso ou `null`) | 401/403 |
| `POST /admin/lojas` | `{nome, email}` | 201 `{loja_id, email, senha_provisoria}` (IA desligada até liberar) | 409 `email_ja_cadastrado`; 422 |
| `POST /admin/lojas/{id}/liberar` | `{forcar: bool = false}` (corpo opcional) | `{situacao}` | 404; 409 `sem_envio` (sem onboarding e sem `forcar`); 409 `transicao_invalida` |
| `POST /admin/lojas/{id}/suspender` | — | `{situacao}` | 404; 409 `transicao_invalida` |
| `POST /admin/lojas/{id}/redefinir-senha` | — | `{email, senha_provisoria}`; encerra as sessões do dono | 404 (loja inexistente ou `loja_sem_dono`) |
| `GET /admin/lojas/{id}/perfil` | — | `VersaoPerfilSchema` da versão em uso: `numero`, `situacao`, `respostas`, `texto_prompt`, `criado_em`, `aprovado_em`, `enviado_por_email`, `aceite_em`, `aceite_texto` | 404 (loja inexistente ou `sem_perfil_em_uso`) |
| `POST /admin/lojas/{id}/perfil/recusar` | `{motivo}` (1 a 500) | `EstadoPerfilSchema` (o estado depois de **derrubar** a versão em uso: `ativo`, `vigente` = a restaurada ou `null`, `recusada`, `texto_aceite`) | 404 (loja inexistente ou `sem_perfil_em_uso`); 422 motivo vazio |

A senha provisória só aparece no corpo da resposta (a tela a mostra uma vez, com "Copiar senha"); nunca vai para log. `ver_perfil` e `recusar_perfil` conferem antes que a loja existe (`_conferir_loja` → 404). Derrubar restaura a versão anterior (ou o padrão da Power) e o lojista vê o motivo na tela dele ([perfil-atendimento.md](perfil-atendimento.md)). Saíram `POST .../perfil/aprovar`, o `forcar` e os erros `aprovacao_bloqueada` e `sem_versao_em_analise` (spec 045).

```mermaid
sequenceDiagram
    participant T as Tela Lojas
    participant R as /admin/lojas/{id}/liberar
    participant C as CasosLiberacao
    participant D as dominio.liberar
    T->>R: POST {forcar: false}
    R->>C: liberar_loja(loja_id, forcar)
    C->>D: liberar(situacao_atual, forcar)
    alt aguardando_onboarding e sem forcar
        D-->>T: 409 sem_envio
        T->>T: pede "Liberar mesmo assim?"
        T->>R: POST {forcar: true}
    end
    D-->>C: liberado
    C->>C: situacoes.definir(loja_id, liberado)
    R-->>T: {situacao: liberado} (commit)
```

## Fluxos principais

### Máquina de estados da situação

```mermaid
stateDiagram-v2
    [*] --> aguardando_onboarding: criar_loja
    aguardando_onboarding --> aguardando_liberacao: dono envia (todas as abas completas)
    aguardando_onboarding --> liberado: liberar --forcar
    aguardando_liberacao --> liberado: liberar
    liberado --> suspenso: suspender
    suspenso --> liberado: liberar
    suspenso --> suspenso: suspender (idempotente)
    liberado --> liberado: liberar (idempotente)
```

### Do primeiro acesso ao envio

```mermaid
sequenceDiagram
    participant D as Dono (painel)
    participant API as API (onboarding)
    participant CFG as CasosDeUsoConfig
    participant EV as Evolution
    participant PG as Postgres
    D->>API: GET /onboarding
    API->>PG: situacao + respostas
    API->>CFG: checklist da configuracao
    API->>EV: status da conexao (None se fora)
    API-->>D: abas, pendencias, pode_enviar
    D->>API: PUT /onboarding/negocio (varias vezes)
    D->>API: POST /onboarding/enviar
    API->>API: dominio.enviar(situacao, pendencias)
    API->>PG: situacao = aguardando_liberacao + enviado_em
    API-->>D: estado novo
    D->>API: GET /auth/eu (recarregarIdentidade)
    Note over D: o aviso do topo passa a "Aguardando liberacao"
```

O envio **recalcula** as pendências no servidor: um cliente que ignore o botão desabilitado leva 409 igual.

### A trava `GuardaLiberacao`

```mermaid
graph TD
    MSG["mensagem do cliente (WhatsApp ou chat web)"] --> REG["ReceberMensagem grava e agenda"]
    REG --> CMD["comandos /reset e /ia"]
    REG --> TURNO["ProcessarConversa (worker)"]
    REG --> VIG["Vigia do silencio"]
    CRON["cron de follow-up"] --> FU["EnviarFollowups"]
    CMD --> G{"GuardaLiberacao"}
    TURNO --> G
    VIG --> G
    FU --> G2{"loja_liberada"}
    G --> S["situacao liberado e sem pausa do dono?"]
    S -- sim --> OK["IA atende"]
    S -- nao --> SIM{"canal webchat e sessao registrada como simulador?"}
    SIM -- sim --> OK
    SIM -- nao --> MUDO["IA calada"]
    G2 -- liberado --> OK2["envia follow-up"]
    G2 -- nao --> MUDO2["0 enviados"]
```

| Quem consulta | Arquivo | Se a loja não está liberada (fora do simulador) |
|---|---|---|
| Turno da IA | `application/agente/processar_conversa.py` (`_situacao_ia`) | Marca as entradas como consumidas e **não responde** (liberar depois vale só para as mensagens seguintes). O lead, a conversa e a mensagem do cliente continuam gravados e aparecem no painel |
| Vigia do silêncio | `application/vigia.py` (`_vigiar`) | Não manda "Recebi sua mensagem, já te respondo" nem o aviso do vendedor |
| Comandos do cliente (`/reset`, `/ia`) | `application/entrada/comandos.py`, montado em `infra/ganchos/comandos.py` | O texto segue como mensagem comum: o comando não roda nem é respondido |
| Follow-up | `application/followup.py` (`EnviarFollowups`, `loja_liberada`) | Devolve 0: nenhum follow-up (aqui o simulador **não** conta) |

Na tabela, "não está liberada" inclui a **pausa do dono** (spec 044): loja `liberado` com `ia_pausada = true` se comporta como não liberada em todas as linhas (os comandos do cliente também ficam calados, como na suspensão). O simulador continua ignorando situação e pausa.

`ia_atende` lê a situação e a pausa a cada chamada (sem cache): liberar, suspender, desligar ou religar a IA vale na próxima mensagem. Loja inexistente conta como não liberada. Sem `guarda` injetada (testes antigos, `None`) tudo atende como antes.

**Horário da IA (spec 034).** Com a loja `liberado`, a guarda ainda confere o horário de atendimento da IA (tabela `horario_ia`, hora local UTC−3; sem linha = 24h): fora dele, `situacao_ia` devolve `fora_do_horario` e `ia_atende` fica falso, então turno, vigia, varredura e retorno da IA calam sem código novo; o follow-up (`loja_liberada`) também. O **simulador ignora o horário** e os **comandos do cliente** usam `ia_liberada` (só a liberação). A ordem é: loja inexistente ou não liberada (fora do simulador) vem antes do horário. Ver [horario-ia.md](horario-ia.md).

### O simulador antes da liberação

O Simulador do painel abre a sessão por `POST /lojas/{id}/simulador/sessoes` (autenticado), que registra a sessão no Redis; desde o M17 o chat inteiro (mensagem, mídia e stream) também é autenticado e vive sob `/lojas/{id}/simulador/...` ([canais.md](canais.md)): o chat público (`/chat/<loja>` e `/webchat/...`) **foi removido**, e uma sessão não registrada recebe 404 antes de qualquer gravação. A trava reconhece a sessão pela chave `simulador:<loja>:<sessao>` (só para `Canal.WEBCHAT`, usando o `contato` da conversa, que no webchat é o id da sessão). A checagem na `GuardaLiberacao` continua como estava e deixou de ser a única barreira.

## Integração com outros módulos

```mermaid
graph LR
    FE["frontend: onboarding, aviso, simulador"] -->|"HTTP"| API["onboarding (este modulo)"]
    API --> DOM["dominio/onboarding.py"]
    API -->|"checklist"| CFG["config-loja"]
    API -->|"status da conexao"| CAN["canais: WhatsAppGateway"]
    API --> NUC["nucleo: SituacaoLojasSql, Redis"]
    AUTH["auth: /auth/eu traz situacao_agente"] --> NUC
    AGE["agente: ProcessarConversa"] -->|"GuardaLiberacao"| API
    ATD["atendimento-handoff: follow-up"] -->|"loja_liberada"| API
    VIG["vigia e comandos do cliente"] -->|"GuardaLiberacao"| API
    EQ["equipe: liberar_loja.py"] --> API
    ADM["admin: tela Lojas (/admin/lojas)"] --> API
    AJ["frontend: Ajustes (interruptor IA atendendo)"] -->|"GET/PUT /lojas/{id}/ia"| API
```

## Configuração (variáveis de ambiente)

Nenhuma variável nova. O prefixo das chaves do simulador é a constante `PREFIXO_SIMULADOR` (`""`); os testes de integração injetam um prefixo próprio (`prefixo_simulador`) em `criar_processador`, `criar_followups`, `infra/ganchos/comandos.py::criar` e `infra/ganchos/vigia.py::criar_job`. `.env.example` não mudou.

## Testes (onde estão e o que cobrem)

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/domain/test_onboarding.py` | Estados das abas (inclusive a opcional `atendimento`), pendências, adiamento, transições, `ia_pode_responder`, `negocio_editavel`; spec 029: perfil sem garantia fica pendente |
| `backend/tests/unit/application/test_onboarding.py`, `test_onboarding_atendimento.py` | `CasosOnboarding` e `CasosLiberacao` em memória; aba opcional do perfil e contagem do total |
| `backend/tests/unit/application/onboarding/test_ia_loja.py` | `CasosIaLoja` (ler, pausar, religar, 404, a pausa não altera a situação) |
| `backend/tests/integration/test_ia_loja_api.py`, `test_migration_0028.py` | `GET/PUT /lojas/{id}/ia` contra o Postgres (loja nova não pausada, gravar e ler, qualquer situação, 404, 422, suspender/liberar não apagam a pausa) e a migration 0028 (loja antiga não fica pausada; sobe e desce). A autorização (403 de outra loja, escrita do admin) vem da varredura `test_rotas_protegidas.py`; `ia_pausada` em `GET /admin/lojas`, de `unit/adapters/test_admin_operacao_api.py` |
| `frontend/src/features/configuracoes/ia-loja.test.tsx` | O interruptor: confirmação ao desligar, reverte em falha, travado com o motivo |
| `backend/tests/unit/application/test_guarda_liberacao.py`, `agente/test_processar_conversa_guarda.py`, `test_vigia.py`, `test_followup.py`, `entrada/test_comandos_entrada.py` | A trava no turno, vigia, follow-up e comandos |
| `backend/tests/unit/application/test_conexao_whatsapp.py` | `ConexaoWhatsappGateway` |
| `backend/tests/unit/adapters/test_onboarding_api.py`, `test_simulador_api.py`, `test_auth_api.py` | Rotas, 404/409/422, autorização e `situacao_agente` em `/auth/eu` |
| `backend/tests/unit/scripts/test_liberar_loja.py` | Parser, saídas e textos do comando |
| `backend/tests/unit/adapters/test_admin_operacao_api.py`, `backend/tests/unit/application/onboarding/test_liberacao_por_loja.py` | Rotas `/admin/lojas/...` (contrato, 401/403, `codigo` dos erros, perfil) e `CasosLiberacao` por `loja_id` |
| `frontend/src/features/onboarding/` (`capitulos.test.ts`, `onboarding.test.tsx`, `aba-negocio.test.tsx`, `exemplo-preco.test.tsx`, `textos.test.tsx`) e `components/ui/{capitulos,trilha-etapas,ajuda-campo}.test.tsx` | A tela em trilha (spec 043 trocou os cartões de capítulo por ela): estado de cada etapa e navegação (`itensDaTrilha`, `proximaQueFalta`), uma pergunta por vez em Negócio, resumo só leitura, pendências ("Faltam N itens") e a regra de uma frase de apoio por cartão. Nenhum teste de backend mudou: o servidor não foi alterado |
| `frontend/src/features/lojas/__tests__/` (`lista`, `acoes`, `nova-loja`, `derrubar-perfil`) | Tela Lojas: lista, liberar/suspender com a confirmação extra, senha provisória mostrada uma vez, diálogo "Derrubar perfil" |
| `backend/tests/integration/test_onboarding_sql.py`, `test_liberar_loja_sql.py`, `test_sessoes_simulador_redis.py`, `test_banco.py`, `test_usuarios_sql.py`, `test_seed.py`, `test_contas_scripts.py` | Repositórios, comando, Redis e migration contra Postgres/Redis reais |
| `backend/tests/integration/test_webchat_guarda.py`, `test_comandos_cliente_api.py` | Ponta a ponta: webchat de loja não liberada fica mudo; com sessão de simulador, responde |

## Pegadinhas e dívidas técnicas

- **Loja nova nasce calada; INSERT direto também.** O default final da coluna é `aguardando_onboarding` (a migration só usa `liberado` na criação da coluna, para as lojas antigas). Quem criar loja por SQL ou fixture de teste sem informar a situação terá a IA desligada; por isso `seed.py` define `liberado` explicitamente.
- **Mensagens recebidas antes da liberação não são respondidas depois.** A guarda marca as entradas como consumidas. Quem escreveu enquanto a loja estava calada precisa ser atendido por um vendedor (ou escrever de novo).
- **Liberar (pelo comando ou pela tela Lojas) não avisa ninguém.** Não há e-mail nem notificação ao dono; o painel só deixa de mostrar o aviso na próxima carga de `/auth/eu`.
- **`--forcar` pula o envio do onboarding**, mas não confere nenhuma configuração: uma loja liberada sem regras de preço responde com o que o agente tiver (padrões do código). A única proteção é a equipe.
- **`situacao` no frontend vem da sessão** (`GET /auth/eu`, carregado uma vez). Se a equipe liberar com o painel aberto, o aviso só some ao recarregar; o envio do onboarding chama `recarregarIdentidade` para atualizar na hora.
- **A única "permissão" do simulador é existir a chave no Redis** (30 dias, renovada só ao registrar). `FLUSHDB` no Redis cala o Simulador numa loja não liberada até abrir uma sessão nova ("Nova conversa"); o front guarda a sessão em `sessionStorage` e não a reabre sozinho.
- **Simulador cria leads de verdade** no Kanban e em Conversas (mesma regra do webchat), inclusive antes da liberação.
- **Instagram e `canal != webchat` nunca são simulador.** Hoje só há WhatsApp e webchat ligados, então a regra basta; um canal novo ficaria calado até a liberação.
- **Uma consulta de situação por mensagem, sem cache de propósito** (liberar tem de valer já). O gancho dos comandos do cliente roda na API, sem sessão própria, e por isso usa `SituacaoLojasPorFabrica` (abre e fecha uma sessão por consulta); o turno, o vigia e o follow-up usam `SituacaoLojasSql` sobre a sessão do job.
- **Vários usuários por loja**: `por_email` e `listar` assumem um dono (`min(email)` na listagem). Ver a dívida de `usuarios` em [../database.md](../database.md).
- **Comandos do cliente (`/reset`, `/ia`) e o vigia (M13)** só estão descritos aqui e em [atendimento-handoff.md](atendimento-handoff.md) no que toca à trava; o restante dessas peças ainda não tem documento próprio.
- **Admin geral altera o onboarding da loja** (`loja_autorizada_admin_altera`): ele pode salvar respostas e enviar o onboarding no lugar do dono; nada registra quem fez. A conexão do WhatsApp também: desde a spec 051 o admin geral **conecta e desvincula** o número da loja (o `router_loja` de `whatsapp` passou de `loja_autorizada` para `loja_autorizada_admin_altera`; decisão do dono, 2026-12-16, para conectar na reunião de onboarding). Isso reverte a regra "o WhatsApp é só leitura para o admin" da spec 014/046. O vendedor continua recebendo 403. Ver [canais.md](canais.md).
- **Nomes de erro da tela Lojas são estáveis (`codigo`)**; mudar um código quebra a tela (`features/lojas/operacao.ts` lê `codigo` e `casos`).
- **Aba opcional não altera o `total` nem o `pode_enviar`.** `concluidas`/`total` contam só as abas fora de `ABAS_OPCIONAIS`; a aba `atendimento` aparece em `abas` com `completa = true` assim que existe qualquer versão do perfil (mesmo recusada ou substituída). O texto do README da raiz ainda fala em "10 abas".
- **A aba "Sobre o seu negócio" fica só leitura** depois que a loja é `liberado` ou `suspenso` (`negocio_editavel`), mas as demais abas continuam editáveis (são a configuração normal da loja, que vale na próxima mensagem).
- **Os capítulos do painel são só apresentação (spec 019).** Mudar o agrupamento ou a ordem de navegação é mexer em `capitulos.ts` (e no teste dele), não em `Aba`/`avaliar_abas` (e, desde a spec 043, `proximaQueFalta` também depende dessa ordem). Uma aba nova no servidor precisa entrar em `CAPITULOS`, senão `capituloDaAba` a joga no primeiro capítulo e `vizinhas` não a alcança.
- **A garantia só trava o envio, não a loja já liberada (spec 029).** A pendência `"Garantia"` entra na aba `loja` para qualquer situação: quem ainda está em `aguardando_onboarding` não consegue enviar sem ela; a loja `liberado` continua atendendo, e o painel mostra a faixa "Cadastre a garantia da loja" (`aviso-situacao.tsx`, lê `GET /lojas/{id}/onboarding` e procura o texto `"Garantia"` nas pendências da aba `loja`: renomear a constante no backend quebra a faixa sem erro). A garantia vale com o texto geral **ou** com novo e seminovo juntos; sem cadastro, uma frase da IA com prazo de garantia vira "O vendedor confirma a garantia certinho pra você" (ver [agente.md](agente.md)). `liberar --forcar` e o admin ignoram a pendência como ignoram as demais.
- **A pausa do dono não é uma situação (spec 044).** `ia_pausada` fica fora do `situacao_agente` de propósito: `liberar_loja.py`, a tela Lojas e o `SituacaoLojasSql.definir` nunca a tocam, então suspender e liberar de novo **não** religam a IA que o dono desligou. Quem liberar uma loja e a vir calada deve olhar o selo "IA desligada pela loja" (só aparece na tela Lojas para loja `liberado`) ou `GET /lojas/{id}/ia` (`ligada`).
- **`PUT /lojas/{id}/ia` grava em qualquer situação.** Só a tela trava o botão (suspensa ou sem liberação); quem chamar a API direto consegue gravar a pausa numa loja `aguardando_onboarding`, e ela passa a valer quando a loja for liberada. O admin geral também grava (`loja_autorizada_admin_altera`; a rota entrou em `ESCRITAS_DO_ADMIN` de `test_rotas_protegidas.py`) e nada registra quem pausou.
- **O `ia_pausada` fica de fora do `GET /auth/eu`.** O painel lê a pausa por `GET /lojas/{id}/ia` ao abrir Ajustes; alterá-la por outro lugar com Ajustes aberto só aparece ao recarregar. Religar não avisa o vendedor nem responde o que chegou durante a pausa (fora do escopo da spec 044).
- **`SituacaoLojas.obter` mudou de forma (spec 044):** devolve `SituacaoAtual` (`NamedTuple`), não mais a tupla `(situacao, enviado_em)`; quem implementar a porta ou tiver teste próprio com tupla precisa se adaptar (os chamadores internos já foram).
- **`onboarding_lojas.abas_adiadas` ficou órfã (spec 061).** O modelo SQLAlchemy ainda tem o campo (`OnboardingLojaRow`) e a coluna segue no banco, mas `RepositorioOnboardingSql.obter` já não a lê (devolve só `RespostasNegocio`; a porta `RepositorioOnboarding` perdeu `salvar_adiadas`). Lojas que tinham abas marcadas "para a reunião" deixam de tê-las completas na hora: a etapa vazia volta a pendente, e uma loja que ainda não enviou pode ficar sem poder enviar até preencher. Apagar a coluna fica para uma limpeza futura (manter a coluna deixa o rollback automático do CD voltar sem quebrar).


## Specs relacionadas

- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — onboarding em abas, perguntas do negócio, situação do agente e liberação pela equipe (milestone M16, issues #144 a #152) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — o chat do Simulador passa a ser o único chat web, autenticado; o chat público some (milestone M17) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [007-rapport-perfil-formulario](../specs/007-rapport-perfil-formulario/prd.md) — a aba `atendimento` passa a usar o formulário de 9 perguntas, sem envio de conversas, e a mostrar o teste automático (substituído pela spec 045: o perfil vale na hora) (milestone M19, issue #199) ([tech-spec](../specs/007-rapport-perfil-formulario/tech-spec.md)).
- [005-perfil-atendimento](../specs/005-perfil-atendimento/prd.md) — aba opcional `atendimento` no onboarding (`ABAS_OPCIONAIS`, `ConsultaPerfilAtendimento`) (milestone M18, issue #184 e #188) ([tech-spec](../specs/005-perfil-atendimento/tech-spec.md)).
- [006-tom-so-no-atendimento](../specs/006-tom-so-no-atendimento/prd.md) — a aba Loja passa a se chamar "Dados da loja" e não pergunta mais o tom (issue #192) ([tech-spec](../specs/006-tom-so-no-atendimento/tech-spec.md)).
- [014-admin-geral](../specs/014-admin-geral/prd.md) — rotas `/admin/lojas/...` e `CasosLiberacao` por `loja_id`: a liberação, a criação de loja, a redefinição de senha e a decisão do perfil passam a ter tela (milestone M26, issues #287 e #289) ([tech-spec](../specs/014-admin-geral/tech-spec.md)).
- [019-onboarding-capitulos](../specs/019-onboarding-capitulos/prd.md) — o painel agrupa as 11 abas em 3 capítulos, Negócio vira uma pergunta por vez (e resumo só leitura depois da liberação) e os textos longos vão para o "?"; o servidor não mudou (milestone M31, issues #348 a #354) ([tech-spec](../specs/019-onboarding-capitulos/tech-spec.md)).
- [029-conversa-certa](../specs/029-conversa-certa/prd.md) — a garantia da loja vira pendência da aba `loja` (`domain/garantia.py`, `ChecklistLoja.obter_perfil`) e a faixa "Cadastre a garantia da loja" avisa a loja já liberada (milestone M39, SCRUM-151) ([tech-spec](../specs/029-conversa-certa/tech-spec.md)).
- [034-horario-da-ia](../specs/034-horario-da-ia/prd.md) — `GuardaLiberacao.situacao_ia`, `ia_liberada` e o horário da IA ([tech-spec](../specs/034-horario-da-ia/tech-spec.md)).
- [043-onboarding-trilha](../specs/043-onboarding-trilha/prd.md) — o painel troca os cartões de capítulo, a barra e os marcadores por uma trilha vertical (`TrilhaEtapas`) e o Continuar passa a levar à próxima etapa que falta; só frontend, o servidor não mudou (EQ-307 a EQ-309) ([tech-spec](../specs/043-onboarding-trilha/tech-spec.md)).
- [044-ia-liga-desliga](../specs/044-ia-liga-desliga/prd.md) — `lojas.ia_pausada` (migration 0028), `GuardaLiberacao` e `ia_pode_responder` com a pausa do dono, `GET/PUT /lojas/{id}/ia`, `ia_pausada` em `GET /admin/lojas`, interruptor em Ajustes e selo na tela Lojas (EQ-312 e EQ-313) ([tech-spec](../specs/044-ia-liga-desliga/tech-spec.md)).
- [045-perfil-sem-teste](../specs/045-perfil-sem-teste/prd.md) — `GET /admin/lojas` com `perfil_em_uso`, `GET /admin/lojas/{id}/perfil` (versão em uso) e `POST .../perfil/recusar` (derrubar) no lugar de aprovar/recusar em análise; botão "Derrubar perfil" na tela Lojas; a aba `atendimento` do onboarding envia com aceite e a versão vale na hora ([tech-spec](../specs/045-perfil-sem-teste/tech-spec.md)).
- [051-qr-whatsapp](../specs/051-qr-whatsapp/prd.md) — o passo WhatsApp do onboarding passa a usar a tela `features/whatsapp` (QR que se renova, número e Desvincular) e o admin geral deixa de ser só leitura na conexão (EQ-377) ([tech-spec](../specs/051-qr-whatsapp/tech-spec.md)).
- [053-ganho-fora-do-horario](../specs/053-ganho-fora-do-horario/prd.md) — o passo "Dados da loja" (aba `loja`) troca a tabela de horários em texto pela grade de 7 dias e a observação (rota `PUT /config/horario-loja`, chamada só se a loja mexeu na grade); o `PUT /config/perfil` do passo não grava mais o horário. A regra de completude do checklist e as pendências da aba não mudaram ([config-loja.md](config-loja.md#horário-da-loja-em-grade-spec-053)) ([tech-spec](../specs/053-ganho-fora-do-horario/tech-spec.md)).
- [058-estoque-e-fotos-com-erp](../specs/058-estoque-e-fotos-com-erp/prd.md) — a aba `estoque` exige só o item `estoque` (`_POR_CHECKLIST[Aba.ESTOQUE]` sem `mapeamento_sku`) e, na loja com ERP, a pendência manda para a tela Estoque; no painel a etapa vira "Estoque e fotos" ([tech-spec](../specs/058-estoque-e-fotos-com-erp/tech-spec.md)).
- [061-taxas-do-erp-e-sem-reuniao](../specs/061-taxas-do-erp-e-sem-reuniao/prd.md) — fim do "vou ver isso na reunião": sem `ABAS_ADIAVEIS`, `adiada`/`adiavel`, `salvar_adiadas` nem `PUT /onboarding/adiadas`; a coluna `abas_adiadas` fica sem uso (EQ-466 e EQ-468) ([tech-spec](../specs/061-taxas-do-erp-e-sem-reuniao/tech-spec.md)).
- [073-visita-na-loja](../specs/073-visita-na-loja/prd.md) — `GuardaLiberacao.horario_da_ia`; o lembrete da visita passa por `loja_liberada` ([tech-spec](../specs/073-visita-na-loja/tech-spec.md)).
