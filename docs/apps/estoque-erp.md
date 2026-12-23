# Estoque, ERP (Mercado Phone) e importação de planilhas

> Código: `backend/app/application/{estoque,estoque_ao_vivo,estoque_erp,estoque_resiliente,pedido_erp,exportar_handoff_erp,taxas_erp}.py`, `backend/app/application/importacao/`, `backend/app/application/config/{conexao_erp,credencial_erp,vendedores_erp}.py`, `backend/app/domain/{credencial_erp,taxas_erp}.py`, `backend/app/adapters/outbound/{estoque,mercadophone,planilhas,cripto}/`, `backend/app/adapters/outbound/db/credencial_erp.py`, `backend/app/adapters/inbound/http/{importacao,conexao_erp,schemas_conexao_erp,vendedores_erp}.py`, `backend/app/infra/mercadophone.py`, `backend/migrations/versions/{0020_credencial_erp,0027_taxas_erp}.py`, `backend/scripts/{mercadophone_smoke,migrar_chave_erp,gerar_modelos_xlsx}.py`. O cadastro por loja (regras, fila de pendentes, sugestão da IA, comando) está em [cadastro-erp.md](cadastro-erp.md)

## Visão geral (para quem não é técnico)

Quando o cliente pergunta "tem iPhone 15 Pro 256 GB azul?", o agente de IA **não inventa a resposta**: ele consulta o estoque da loja. Este módulo é o "almoxarifado digital" que responde a essa pergunta com cinco preocupações:

1. **De onde vem o estoque.** Há duas formas de a loja alimentar o sistema:
   - **Planilha Excel (.xlsx)**: a loja baixa um modelo vazio, preenche e envia pelo painel. O sistema confere linha a linha, aponta o erro com a célula exata (`estoque!F7`) e só grava se tudo estiver certo.
   - **ERP Mercado Phone** (o sistema de gestão que as lojas já usam): o sistema copia o estoque do ERP de tempos em tempos (padrão: a cada 15 minutos) para uma tabela própria. O agente **sempre lê essa cópia local**, nunca bate no ERP a cada pergunta (seria lento: ler tudo leva segundos).
2. **Estar atualizado.** Entre duas cópias, o aparelho pode ter sido vendido no balcão. Por isso, **antes de montar a proposta** o sistema pergunta ao ERP, ao vivo, só sobre aquele aparelho: "ainda tem? o preço mudou?". Se vendeu, o agente é avisado e oferece outro. Se o ERP estiver fora do ar, a conversa segue com o dado da cópia, marcado como "pode estar desatualizado".
3. **Não quebrar quando algo falha.** Um cache de 60 segundos e novas tentativas automáticas protegem a conversa de oscilações. Se a cópia do ERP vier vazia ou der erro, o estoque anterior é mantido: **nunca se troca um estoque bom por um estoque ruim**.
4. **Taxas da maquininha (spec 038).** As taxas do cartão que a loja paga já estão cadastradas no ERP (por forma de pagamento). Em vez de o dono digitá-las de novo, o sistema as lê **junto com o estoque** e monta sozinho a tabela de taxas da loja; a grade do painel passa a mostrar "Do ERP", só para leitura. Se o ERP não tiver taxas, ou o dono desligar a opção, tudo continua como antes (grade e planilha).
5. **Devolver o lead ao ERP.** Quando o cliente fecha e a conversa passa para um vendedor (handoff), o sistema pode (se a loja ligar a opção, desligada por padrão) criar o **cliente** e um **orçamento** no ERP com os valores que o código já calculou. O vendedor abre o ERP e o orçamento está lá.

Analogia: o ERP é o "caderno oficial" da loja; o `estoque_local` é uma **fotocópia** que o agente lê o tempo todo; a sincronização refaz a fotocópia periodicamente; e a conferência ao vivo é uma **ligação rápida ao balcão** ("ainda tem esse aqui?") feita só no momento em que o preço vai ser dito ao cliente.

**Cada loja cadastra o ERP do seu jeito (spec 042).** O que é "celular", o que é "disponível", onde fica a capacidade: cada loja escreve de um jeito. O sistema traduz cada item pelas **regras da loja** e, na dúvida, em vez de descartar em silêncio, põe o item numa **fila de pendentes** para a loja confirmar (com uma sugestão da IA). Tudo isso mora em [cadastro-erp.md](cadastro-erp.md); aqui ficam a leitura do ERP e a sincronização Desde a spec 049 a loja resolve essa fila pela tela **Estoque** do painel (menu próprio; atalhos em Ajustes > ERP).

**Cada loja usa a própria chave do Mercado Phone (M36, spec 025).** O dono gera uma chave **somente leitura** no Mercado Phone, cola o link em Ajustes e o sistema a guarda **cifrada** no banco; nenhuma tela a mostra de volta. Antes havia uma chave única no `.env` do servidor para todas as lojas. Sem chave, a loja fica sem ERP (o agente usa o estoque salvo); com a chave recusada (revogada), o estoque anterior é mantido e o painel avisa.

Regra de ouro do projeto que vale aqui: **o código decide, o LLM conversa**. Nenhum valor é calculado neste módulo; preço, troca, parcela e desconto vêm da proposta calculada pelo domínio e só são reorganizados para o formato do ERP.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Porta de consulta de estoque (`EstoquePort`) e portas auxiliares | `application/estoque.py` |
| Adaptadores da porta: banco/planilha, memória, ERP simulado | `adapters/outbound/estoque/` |
| Cache + retry + timeout + fallback do estoque | `application/estoque_resiliente.py` |
| Conferência ao vivo do SKU no ERP antes da proposta | `application/estoque_ao_vivo.py`, `adapters/outbound/mercadophone/conferencia.py` |
| Sincronização do estoque ERP para `estoque_local` (cron + botão) | `application/estoque_erp.py`, `adapters/outbound/mercadophone/fonte.py` |
| Cliente MCP do Mercado Phone (JSON-RPC/SSE, allowlist, rate limit, máscara da chave) | `adapters/outbound/mercadophone/cliente.py` |
| Traduzir o item cru do ERP em `ItemCadastro` neutro (`item_cadastro`), filtrar a loja (`item_da_loja`) e montar a linha de estoque (`linha_de_estoque`); quem decide aparelho/pendente/descarte é o domínio (spec 042, ver [cadastro-erp.md](cadastro-erp.md)) | `adapters/outbound/mercadophone/mapear.py` |
| Exportar handoff (cliente + orçamento) para o ERP | `application/pedido_erp.py`, `application/exportar_handoff_erp.py`, `adapters/outbound/mercadophone/pedido.py` |
| Importar vendedores do ERP | `application/config/vendedores_erp.py`, `adapters/outbound/mercadophone/vendedores.py` |
| Conexão ERP por loja (unidade, filtro, intervalo, flags, opção das taxas do cartão) | `application/config/conexao_erp.py`, `domain/conexao_erp.py` |
| Taxas da maquininha a partir das formas de pagamento do ERP (spec 038): classificar, montar a tabela, sincronizar com falha isolada e travar a grade | `domain/taxas_erp.py`, `application/taxas_erp.py`, `application/estoque_erp.py` (chama), `application/config/casos_de_uso.py` (`TaxasVemDoErp`) |
| Chave do Mercado Phone por loja: interpretar o que o dono colou, cifrar, guardar, remover (M36) | `domain/credencial_erp.py`, `application/config/credencial_erp.py`, `adapters/outbound/cripto/fernet.py`, `adapters/outbound/db/credencial_erp.py` |
| Um cliente MCP por loja, com cache e troca de chave sem reiniciar (M36) | `infra/mercadophone.py` (`ClientesMercadoPhonePorLoja`, `FontesErpMercadoPhone`) |
| Importar planilhas xlsx (troca, taxas/regras, estoque) e gerar modelos | `application/importacao/`, `adapters/outbound/planilhas/` |
| Rotas HTTP do escopo | `adapters/inbound/http/{importacao,conexao_erp,vendedores_erp}.py` |
| Scripts de apoio | `scripts/mercadophone_smoke.py`, `scripts/migrar_chave_erp.py`, `scripts/gerar_modelos_xlsx.py` |

## Arquivos (tabela: arquivo → papel)

Todos os caminhos a partir de `backend/app/` (exceto scripts).

| Arquivo | Papel |
|---|---|
| `application/estoque.py` | `EstoquePort` (`buscar`, `obter`, `capacidades`), `FonteEstoqueLocal`, `FonteMapeamentoSku`, `CapacidadesEstoque`, `EstoqueIndisponivel` (com atributo `retentavel`) |
| `application/estoque_resiliente.py` | Decorator `EstoqueResiliente`: cache TTL 60 s, 3 tentativas, timeout 3 s, backoff exponencial com jitter, fallback para cache vencido marcado `desatualizado`; `MetricasEstoque` |
| `application/estoque_ao_vivo.py` | Decorator `EstoqueConferidoAoVivo` (confere `obter` no ERP), porta `ConferenciaItemErp`, `ConferenciaAoVivo`/`SituacaoAoVivo` |
| `application/estoque_erp.py` | `SincronizarEstoqueErp` (testar/sincronizar/sincronizar_vencidas; desde a spec 042 recebe o `RepositorioCadastroErp`: lê as regras da loja, grava fila e vistos, calcula `queda_forte`), portas `FonteEstoqueErp` (agora com `listar_unidades`), `FontesErpPorLoja` e `LeituraUnidade` (`para_loja(filtro, regras)`), `LeituraErp` (ganhou `pendentes` e `vistos`), `ResultadoTeste` (com `codigo`, `unidades`, `unidade_salva_presente`), `ErpChaveRecusada`, `STATUS_CHAVE_RECUSADA`, erros `LojaSemChaveErp` e `ConexaoErpNaoConfigurada` (o antigo `ErpNaoConfigurado` desta camada foi removido). Desde a spec 038 recebe `taxas: SincronizarTaxasErp \| None` e chama `_com_taxas` depois do estoque de cada conexão (botão e cron) |
| `application/taxas_erp.py` | `SincronizarTaxasErp` (nunca propaga exceção), `ResultadoTaxasErp` (`status` `aplicado`/`sem_taxas`/`desligado`/`erro` + `avisos`), portas `FonteTaxasErp` (`ler_formas_pagamento`) e `FontesTaxasPorLoja` (`para_loja`), constantes `AVISO_SEM_TAXAS` e `PREFIXO_ERRO`. Spec 061: `PuxarTaxasErp` (`disponivel`, `puxar`; o botão "Puxar taxas do ERP agora"), `ResultadoPuxar` (`status` `aplicado`/`sem_taxas`/`erro`) e a porta `CredenciaisDaLoja` (só `estado`) |
| `domain/taxas_erp.py` | Função pura `montar_taxas_erp(formas) -> TaxasDoErp`, `FormaPagamentoErp` (`nome`, `ativa`, `taxas`) e `TaxasDoErp` (`tabela` ou `None`, `avisos`). Sem IO |
| `application/pedido_erp.py` | Porta `PedidoPort`, `VinculosErpLead`, DTOs (`DadosHandoff`, `DadosOrcamento`, `ItemPedido`, `PagamentoPedido`, `RegistroErp`, `VinculoErp`), `FalhaPedidoErp` e a função pura `montar_dados_pedido` |
| `application/exportar_handoff_erp.py` | `ExportarHandoffParaErp` (implementa `AoSolicitarHandoff`): lê, chama o ERP com a sessão fechada, grava vínculos e evento `erp_handoff` |
| `application/importacao/importar.py` | Caso de uso `ImportarPlanilha` (validar/aplicar), `RelatorioImportacao`, mapeamento de erros de negócio para célula da planilha |
| `application/importacao/portas.py` | `LeitorPlanilha`, `GeradorModelo`, `Leitura[T]`, `LeituraPreco`, constante `LINHA` |
| `application/config/conexao_erp.py` | `ConfigurarConexaoErp` (obter/atualizar) e `EntradaConexaoErp` (`usar_taxas_erp: bool \| None`: `None` mantém o valor atual; conexão nova nasce ligada) |
| `application/config/vendedores_erp.py` | `ImportarVendedoresErp`, porta `LeitorVendedoresErp`, hierarquia `ErroIntegracaoErp` (mensagens prontas para o painel) |
| `application/config/credencial_erp.py` | Portas `CofreSegredos` e `RepositorioCredencialErp`, `EstadoCredencial`, erros `CofreIndisponivel` e `CredencialIlegivel`, caso de uso `GerenciarCredencialErp` (`estado`, `salvar`, `remover`) |
| `domain/credencial_erp.py` | `TipoCredencial` (`token_link`/`chave`), `CredencialMercadoPhone` (`repr`/`str` mascarados), `interpretar_credencial`, `CredencialInvalida` |
| `domain/conexao_erp.py` (fora do escopo, referenciado) | Entidade `ConexaoErp` (desde a spec 038 também `usar_taxas_erp`, `taxas_do_erp`, `taxas_sincronizadas_em`, `taxas_avisos`), validações e `sincronizacao_vencida`; `UnidadeErp` (id + nome de uma unidade da chave) |
| `adapters/outbound/cripto/fernet.py` | `CofreFernet`: `CofreSegredos` sobre Fernet; chave mestra ausente ou malformada deixa o cofre indisponível sem derrubar a construção |
| `adapters/outbound/db/credencial_erp.py` | `RepositorioCredencialErpSql`: `obter` (decifra), `estado` (sem decifrar), `salvar` (upsert, cifra antes de tocar no banco), `remover`; só `flush` |
| `adapters/outbound/estoque/banco.py` | `FonteEstoqueLocalSql`: `FonteEstoqueLocal` sobre `RepositorioEstoqueLocal` (tabela `estoque_local`) |
| `adapters/outbound/estoque/planilha.py` | `PlanilhaAdapter`: `EstoquePort` sobre qualquer `FonteEstoqueLocal` (é o adaptador usado em produção, apesar do nome) |
| `adapters/outbound/estoque/memoria.py` | `FonteEstoqueEmMemoria` e `FonteMapeamentoEmMemoria` (testes) |
| `adapters/outbound/estoque/erp_simulado.py` | `ErpSimuladoAdapter`: `EstoquePort` sobre a API HTTP do [ERP simulado](erp-mock.md) (paginação, mapeamento de SKU, itens malformados) |
| `adapters/outbound/mercadophone/cliente.py` | `ClienteMercadoPhone` (MCP), allowlist, erros tipados, máscara da chave, `paginar`; `via_header` (chave `mpk_` em `X-API-Key`), `ProvedorCliente`, `MercadoPhoneChaveSomenteLeitura` |
| `adapters/outbound/mercadophone/mapear.py` | Mapeamento puro: `item_cadastro(bruto, marcas) -> ItemCadastro \| None` (None = malformado; o IMEI só vira `tem_imei`), `item_da_loja(bruto, filtro)`, `linha_de_estoque(aparelho)`, `mapa_de_marcas`; (`mapear_item` e `mapear_inventario` **saíram** na spec 042); `mapear_forma_pagamento` (item de `list_payment_methods` -> `FormaPagamentoErp`, tolerante: `snAtivo` ausente = ativa, percentual em número ou texto com vírgula, taxa malformada descartada; item sem `name` vira `None`) |
| `adapters/outbound/mercadophone/fonte.py` | `FonteEstoqueMercadoPhone` (agora com `listar_unidades`), `InventarioMercadoPhone` (leitura única da unidade; `para_loja(filtro, regras)` traduz pelas regras da loja, junta os pendentes e conta os "vistos" de tipo e disponibilidade) e `ler_formas_pagamento(system_unit_id)` (`list_payment_methods` paginado, item sem nome descartado) Na spec 049 `para_loja` também grava em `VistosErp.importados` a assinatura e a chave do modelo de cada aparelho que entrou (base da correção de importados, EQ-315; ver [cadastro-erp.md](cadastro-erp.md)). |
| `adapters/outbound/mercadophone/conferencia.py` | `ConferenciaItemMercadoPhone` (1 SKU ao vivo; pede o cliente da loja ao `ProvedorCliente` e as regras de cadastro da loja a um `RegrasDaLoja`; só `indisponivel` e `sem_quantidade` removem o SKU, pendente e outros descartes ficam "não conferido") |
| `adapters/outbound/mercadophone/pedido.py` | `PedidoMercadoPhone`: acha/cria cliente e cria/edita orçamento, com o cliente da loja (`ProvedorCliente`); sem chave ou com chave só de leitura levanta `FalhaPedidoErp` |
| `adapters/outbound/mercadophone/vendedores.py` | `LeitorVendedoresMercadoPhone` (`list_salespeople`) e `nome_legivel` |
| `adapters/outbound/planilhas/leitor.py` | `LeitorXlsx`: lê troca, taxas+regras e estoque com openpyxl, erros com referência de célula |
| `adapters/outbound/planilhas/celulas.py` | Conversão tolerante de células (`10,54`, `R$ 3.100`, `1TB`, sim/não) |
| `adapters/outbound/planilhas/modelos_xlsx.py` | `GeradorModeloXlsx`: gera os modelos vazios (troca, taxas, estoque) |
| `adapters/inbound/http/importacao.py` | `POST /lojas/{id}/importar/{tipo}` e `GET /modelos/{tipo}` |
| `adapters/inbound/http/conexao_erp.py` + `schemas_conexao_erp.py` | Rotas e schemas da conexão ERP, teste e sincronização manual |
| `adapters/inbound/http/vendedores_erp.py` | `POST /lojas/{id}/vendedores/importar-erp` |
| `infra/mercadophone.py` | `ClientesMercadoPhonePorLoja` (fábrica: cache por loja + hash da credencial, um `httpx.AsyncClient` por processo), `FontesErpMercadoPhone` (serve `FontesErpPorLoja` **e** `FontesTaxasPorLoja`: é a mesma fonte, a mesma chave da loja e o mesmo cliente MCP para estoque e taxas), `clientes_por_loja(fabrica_sessao)`, e `RegrasCadastroPorFabrica` (regras de cadastro da loja lidas numa sessão curta a cada conferência ao vivo, spec 042) |
| `migrations/versions/0020_credencial_erp.py` | Cria `credencial_erp` (ver [../database.md](../database.md)) |
| `scripts/mercadophone_smoke.py` | Smoke somente leitura contra o ERP real, com a chave de uma loja (`--email`); mostra também "pendentes (esperam a loja)" (com as regras **padrão**, não as da loja) |
| `scripts/cadastro_erp.py` | Comando da equipe para as regras e a fila de pendentes do cadastro (spec 042; ver [cadastro-erp.md](cadastro-erp.md)) |
| `scripts/migrar_chave_erp.py` | Transição, uma vez: copia `MERCADOPHONE_API_KEY` do `.env` para as lojas que já têm `conexao_erp` |
| `scripts/gerar_modelos_xlsx.py` | Regera `docs/modelos/modelo-{troca,taxas,estoque}.xlsx` |

## Entidades e dados (resumo + link para ../database.md quando houver tabela)

Detalhes de colunas em [../database.md](../database.md). O que este módulo lê/escreve:

| Tabela | Campos relevantes aqui | Quem escreve |
|---|---|---|
| `estoque_local` | `sku` (único por loja, constraint `loja_sku`), `modelo`, `marca`, `capacidade_gb`, `cor`, `condicao` (`novo`/`seminovo`), `preco_pix`, `quantidade >= 0`, `bateria_pct` (0 a 100), `posicao`, **`erp_produto_id`** (só linhas vindas do ERP) | Importação de planilha, painel (`PUT /config/estoque`), sincronização do ERP, conferência ao vivo (`atualizar_linha`) |
| `conexao_erp` | `loja_id` (PK), `provedor` (só `mercadophone`), `system_unit_id > 0`, `filtro_loja`, `ativo`, `intervalo_min` (5 a 1440), `exportar_handoff`, `ultima_sincronizacao_em`, `ultimo_status` (`ok`/`erro`/**`chave_recusada`**), `ultimo_relatorio` (JSONB), e (0027, spec 038) `usar_taxas_erp`, `taxas_do_erp`, `taxas_sincronizadas_em`, `taxas_avisos`, e (0029, spec 042) `ultimo_bom_importados`, `ultimo_bom_em` (último resultado **ok**, base do alerta de queda forte) | Painel (config, inclusive `usar_taxas_erp`), `SincronizarEstoqueErp` (status) e `SincronizarTaxasErp` (`registrar_taxas`) |
| `taxas` | A tabela de taxas por parcela e bandeira (ver [../database.md](../database.md)); com a opção ligada, `SincronizarTaxasErp` a **substitui inteira** (`salvar_taxas`) | Painel/planilha (config-loja) **e** a sincronização das taxas do ERP |
| `credencial_erp` (0020) | `loja_id` (PK, FK `lojas` CASCADE), `provedor` (só `mercadophone`), `tipo` (`token_link`/`chave`), `valor_cifrado` (bytea, Fernet), `atualizada_em` | `PUT/DELETE .../config/erp/chave` (`GerenciarCredencialErp`) e `migrar_chave_erp.py` |
| `cadastro_erp_regras`, `cadastro_erp_pendentes` (0029, spec 042) | Regras da loja, o que a última leitura viu e a fila de itens que esperam confirmação (ver [cadastro-erp.md](cadastro-erp.md) e [../database.md](../database.md)) | `SincronizarEstoqueErp` (fila e vistos), casos de uso do cadastro, job de sugestão |
| `mapeamento_sku` | `sku_externo -> modelo/capacidade/cor/condicao` | Painel; lido só pelo `ErpSimuladoAdapter` |
| `leads` | `erp_cliente_id`, `erp_orcamento_id` (vínculo do lead com o ERP) | `VinculosErpLeadSql` ao exportar o handoff |
| `vendedores` | `codigo_erp` (id do vendedor no ERP) | `ImportarVendedoresErp`; lido na exportação do handoff |
| `eventos` do lead | evento `erp_handoff` com o resultado da exportação | `ExportarHandoffParaErp._gravar` |

A chave do ERP de cada loja é gravada **só cifrada** (Fernet; a chave mestra `CHAVE_MESTRA_SEGREDOS` fica no `.env`, nunca no banco) e **nenhuma rota a devolve**: o `GET .../config/erp` traz só `chave_configurada` e `chave_atualizada_em`. A tabela é separada de `conexao_erp` porque a chave chega **antes** da unidade (o dono cola, testa e só então escolhe a unidade) e para a chave nunca entrar na dataclass `ConexaoErp`.

Relatório de sincronização (JSON em `conexao_erp.ultimo_relatorio`):

| Chave | Quando | Significado |
|---|---|---|
| `lidos` | sempre que leu | itens que o ERP devolveu para a unidade (todas as lojas) |
| `importados` | sempre que leu | linhas que entraram no estoque da loja |
| `outra_loja` | idem | itens de outra loja da mesma unidade (filtro) — não é descarte de qualidade |
| `descartados` / `por_motivo` | idem | total e contagem por `MotivoDescarte`. Pelo Mercado Phone, desde a spec 042, só saem `nao_e_celular`, `indisponivel`, `sem_quantidade`, `sem_preco`, `item_malformado` e `sku_duplicado`; `sem_modelo`, `marca_nao_identificada`, `sem_capacidade` e `estado_nao_informado` viraram pendência (relatórios antigos ainda os têm) |
| `pendentes` / `pendentes_por_motivo` | idem (spec 042) | itens em dúvida que esperam a loja (**não entram no estoque** e não contam em `descartados`) e a contagem por `MotivoPendencia` (`tipo_nao_classificado`, `disponibilidade_nao_classificada`, `modelo_incerto`, `marca_incerta`, `capacidade_incerta`, `estado_incerto`, `modelo_com_imei` (spec 055); um item com dois motivos conta nos dois) |
| `queda_forte` | idem (spec 042) | `true` se `importados` ficou abaixo da **metade** de `conexao_erp.ultimo_bom_importados` (a última sincronização com status ok); sem referência (nulo ou 0): `false` |
| `duracao_s` | sempre | tempo da rodada |
| `taxas` | **só na resposta** do "Sincronizar agora" (`{ status, avisos }`); **não** é gravado em `ultimo_relatorio` | resultado das taxas do cartão nessa rodada (ver [fluxo 11](#11-taxas-da-maquininha-vindas-do-erp-spec-038)) |
| `erro`, `retentavel`, `codigo` | só em erro | mensagem para o painel; se vale tentar de novo; código do erro do ERP (`chave_recusada` quando o ERP recusou a chave: `retentavel=false`, texto fixo, sem o texto cru do ERP) |

## Interfaces (rotas: método/rota → handler → o que faz; ferramentas do agente; portas: Protocol → adaptadores; o que couber)

### Rotas HTTP

Todas as rotas `/lojas/{loja_id}/...` declaram `dependencies=[Depends(loja_autorizada)]`; o router `conexao_erp.py` usa `loja_autorizada_admin_altera` (dono e admin geral escrevem; as duas rotas novas da chave entraram em `ESCRITAS_DO_ADMIN` de `test_rotas_protegidas.py`). Os routers são registrados em `backend/app/main.py` (linhas 37 a 40).

| Método e rota | Handler | O que faz |
|---|---|---|
| `GET /lojas/{loja_id}/config/erp` | `obter_conexao_erp` | Devolve a conexão da loja, mais `chave_configurada` e `chave_atualizada_em` (a chave nunca vem) e, desde a spec 038, `usar_taxas_erp` e `taxas_do_erp`. Sem conexão salva: `configurada=false` com padrões (`intervalo_min=15`, `system_unit_id=null`, `usar_taxas_erp=true`, `taxas_do_erp=false`) |
| `PUT /lojas/{loja_id}/config/erp` | `atualizar_conexao_erp` | Salva a conexão (`ConexaoErpEntrada` com `extra="forbid"`: nenhum campo de segredo é aceito). Valida via `ConexaoErp` e commita. `usar_taxas_erp` é opcional: **ausente (ou `null`) mantém o valor atual** da conexão (conexão nova nasce `true`); `false` libera a grade de taxas (as já gravadas ficam) |
| `PUT /lojas/{loja_id}/config/erp/chave` | `salvar_chave_erp` | Corpo `{ "chave": str }` (1 a 2.000 caracteres, `extra="forbid"`): link MCP, `mpl_...` ou `mpk_...`. Guarda cifrada e devolve `{ configurada, atualizada_em }`. 422 `credencial_invalida` (texto não reconhecido; a mensagem é fixa e o texto colado nunca volta) e 409 `cofre_indisponivel` (servidor sem chave mestra): nos dois nada é gravado |
| `DELETE /lojas/{loja_id}/config/erp/chave` | `remover_chave_erp` | 204, idempotente. A conexão e o estoque salvo continuam |
| `POST /lojas/{loja_id}/config/erp/testar` | `testar_conexao_erp` | Lista as unidades da chave (`list_my_stores`) e, se há unidade salva, diz se ela está entre elas. **Só a chave é necessária** (a conexão salva não). Não grava. Resposta: `ok`, `mensagem`, `codigo`, `unidades` (`system_unit_id`, `nome`) e `unidade_salva_presente`. `codigo`: `null` (ok), `chave_recusada`, `erp_indisponivel`, `sem_unidades`, `unidade_ausente` (os quatro com HTTP 200 e `ok=false`); sem chave da loja: 409 `sem_chave` |
| `POST /lojas/{loja_id}/config/erp/sincronizar` | `sincronizar_estoque_erp` | Sincroniza agora (mesmo com `ativo=false`). Falha do ERP **não** é erro HTTP: volta 200 com `ultimo_status="erro"` (ou `"chave_recusada"`) e o motivo. Sem chave da loja: 409 `sem_chave`; sem conexão salva: 409 `conexao`. Depois do estoque também sincroniza as taxas (spec 038): o resultado vem em `ultimo_relatorio.taxas` (`{status, avisos}`) **só nesta resposta** |
| `POST /lojas/{loja_id}/config/taxas/puxar-erp` | `puxar_taxas_erp` | Spec 061: puxa **só as taxas** do cartão agora (nunca o estoque), sem corpo. Se `usar_taxas_erp` estava desligado, liga (salva e comita) antes. Devolve 200 `{status: aplicado\|sem_taxas\|erro, avisos, taxas}` (`taxas` = o mesmo corpo do `GET /config/taxas`, já depois de puxar). ERP fora ou chave recusada **não** é erro HTTP: `status="erro"` com o motivo em `avisos`. 409 `conexao` (sem conexão salva) e 409 `sem_chave` (sem chave); 404 loja inexistente. Mora neste router (`loja_autorizada_admin_altera`: só gerente e admin geral) |
| `POST /lojas/{loja_id}/vendedores/importar-erp` | `importar_vendedores_erp` | Cria/atualiza/desativa vendedores a partir do ERP; devolve `criados`, `atualizados`, `desativados`, `sem_alteracao` |
| `POST /lojas/{loja_id}/importar/{tipo}?modo=validar\|aplicar` | `importar` | Upload multipart (`arquivo`, máx. 10 MB). `tipo` = `troca`, `taxas` ou `estoque`. 200 com relatório se válido, 422 com relatório (lista de `{caminho, mensagem}`) se não |
| `GET /modelos/{tipo}` | `baixar_modelo` | **Público** (sem login): baixa `modelo-{tipo}.xlsx` em branco |

Mapeamento de erros para HTTP (`adapters/inbound/http/erros.py`, handlers do ERP; o `codigo` é estável para a tela):

| Exceção | Status | Mensagem para o painel |
|---|---|---|
| `LojaSemChaveErp` (loja sem chave) | 409, `codigo: "sem_chave"` | "Cole a chave do Mercado Phone em Ajustes." |
| `CredencialInvalida` (texto colado não reconhecido) | 422, `codigo: "credencial_invalida"` | "Cole o link MCP ou a chave que o Mercado Phone mostrou" (campo `chave`) |
| `CofreIndisponivel` (servidor sem `CHAVE_MESTRA_SEGREDOS`) | 409, `codigo: "cofre_indisponivel"` | "O servidor não está pronto para guardar chaves; fale com a equipe." |
| `ConexaoErpNaoConfigurada` | 409 | "Configure e salve a conexão com o ERP antes de usar." |
| `LojaSemConexaoErp` | 409 | "Loja sem conexão com o ERP." |
| `ErpNaoConfigurado` (de `vendedores_erp`, importado como `VendedoresErpNaoConfigurado`; loja sem chave) | 409, `codigo: "sem_chave"` | "Cole a chave do Mercado Phone em Ajustes." |
| `TaxasVemDoErp` (spec 038; levantada em `PUT /config/taxas`, definida em `application/config/casos_de_uso.py`, o handler está aqui por ser do ERP) | 409, `codigo: "taxas_do_erp"` | "As taxas vêm do ERP. Para editar, desligue 'Usar as taxas do cartão do ERP' em Ajustes." (também em `mensagem` no topo do corpo) |
| `ErpRespostaVazia` | 409 | ERP devolveu zero vendedores e a loja já tem vendedores do ERP; nada alterado |
| `ErpIndisponivel` | 503 | "ERP indisponível no momento. Tente novamente em instantes." |
| `ErpCredencialInvalida` (de `vendedores_erp`) | 502 | "O ERP recusou o acesso. Confira a chave e a unidade da loja." |
| Qualquer outro `ErroIntegracaoErp` | 502 | `exc.mensagem` |

### Portas (Protocol) e adaptadores

| Porta (Protocol) | Definida em | Adaptadores / implementações |
|---|---|---|
| `EstoquePort` (`buscar`, `obter`, `capacidades`) | `application/estoque.py` | `PlanilhaAdapter` (lê `FonteEstoqueLocal`); `ErpSimuladoAdapter` (HTTP); decorators `EstoqueResiliente` e `EstoqueConferidoAoVivo` |
| `FonteEstoqueLocal` (`listar`) | `application/estoque.py` | `FonteEstoqueLocalSql` (banco), `FonteEstoqueEmMemoria` |
| `FonteMapeamentoSku` (`listar`) | `application/estoque.py` | `FonteMapeamentoEmMemoria` (testes); o repositório SQL de mapeamento em `adapters/outbound/db/config.py` |
| `FonteEstoqueErp` (`ler_unidade`, `ler`, `unidade_existe`, `listar_unidades`) | `application/estoque_erp.py` | `FonteEstoqueMercadoPhone` |
| `FontesErpPorLoja` (`para_loja(loja_id)` -> fonte ou `None` sem chave) | `application/estoque_erp.py` | `FontesErpMercadoPhone` (`infra/mercadophone.py`) |
| `FonteTaxasErp` (`ler_formas_pagamento(system_unit_id)`) e `FontesTaxasPorLoja` (`para_loja(loja_id)`) (spec 038) | `application/taxas_erp.py` | `FonteEstoqueMercadoPhone` e `FontesErpMercadoPhone` (as mesmas classes do estoque; nos testes, um fake) |
| `ProvedorCliente` (`Callable[[UUID], Awaitable[ClienteMercadoPhone \| None]]`) | `adapters/outbound/mercadophone/cliente.py` | `ClientesMercadoPhonePorLoja.para_loja` (usado por conferência, pedido, fonte e leitor de vendedores) |
| `CofreSegredos` (`cifrar`, `decifrar`) | `application/config/credencial_erp.py` | `CofreFernet` |
| `RepositorioCredencialErp` (`obter`, `estado`, `salvar`, `remover`) | `application/config/credencial_erp.py` | `RepositorioCredencialErpSql` |
| `LeituraUnidade` (`para_loja(filtro, regras)`) | `application/estoque_erp.py` | `InventarioMercadoPhone` |
| `RepositorioCadastroErp`, `SugeridorCadastro` (spec 042; ver [cadastro-erp.md](cadastro-erp.md)) | `application/cadastro_erp_portas.py` | `RepositorioCadastroErpSql`, `RepositorioCadastroErpMemoria`; `SugeridorCadastroLLM` |
| `ConferenciaItemErp` (`conferir`) | `application/estoque_ao_vivo.py` | `ConferenciaItemMercadoPhone` |
| `PedidoPort` (`registrar_handoff`) | `application/pedido_erp.py` | `PedidoMercadoPhone` (loja sem chave: `FalhaPedidoErp` "Cole a chave do Mercado Phone em Ajustes..."; o antigo `_PedidoErpDesligado` foi removido) |
| `VinculosErpLead` (`obter`, `gravar`) | `application/pedido_erp.py` | `VinculosErpLeadSql` (em `adapters/outbound/db`) |
| `LeitorVendedoresErp` (`listar`) | `application/config/vendedores_erp.py` | `LeitorVendedoresMercadoPhone`; `LeitorVendedoresErpNaoConfigurado` (nulo, usado quando a loja não tem chave; sempre levanta `ErpNaoConfigurado`) |
| `LeitorPlanilha` | `application/importacao/portas.py` | `LeitorXlsx` |
| `GeradorModelo` | `application/importacao/portas.py` | `GeradorModeloXlsx` |

`CapacidadesEstoque` declara `suporta_reserva` e `suporta_webhook`; todos os adaptadores atuais declaram `False/False`.

### Quem o agente enxerga

O agente não conhece nada de ERP: as ferramentas `consultar_estoque` e `confirmar_item` (`application/agente/ferramentas.py`, linhas ~501 e ~613) usam apenas `ctx.estoque.buscar(...)` e `ctx.estoque.obter(...)`. Se o item vier com `desatualizado=True`, a ferramenta devolve `dados_desatualizados: true` na opção (linha ~314). A decisão do que dizer ao cliente continua sendo do prompt/ferramentas, mas o **preço e a existência** vêm do estoque.

### Ferramentas do Mercado Phone permitidas (allowlist)

`ClienteMercadoPhone.FERRAMENTAS_PERMITIDAS` (`cliente.py:31`): `list_my_stores`, `list_inventory`, `list_brands`, `list_salespeople`, `list_payment_methods`, `list_customers`, `create_customer`, `create_estimate`. O servidor MCP tem 81 ferramentas (inclusive `delete_*`); qualquer outra levanta `FerramentaNaoPermitida` **antes de tocar a rede**. As únicas de escrita são `create_customer` e `create_estimate`.

## Fluxos principais (com diagramas)

### 1. Como o agente monta o estoque (composição)

`montar_estoque_do_agente` (`infra/composicao.py:356`) empilha três camadas. A ordem importa: a conferência fica **por fora** da resiliência, senão o cache de 60 s entregaria o item sem conferir.

```mermaid
graph TD
    A["Ferramentas do agente<br/>consultar_estoque / confirmar_item"] --> B["EstoqueConferidoAoVivo<br/>(confere obter no ERP)"]
    B --> C["EstoqueResiliente<br/>(cache 60 s, retry, timeout)"]
    C --> D["PlanilhaAdapter"]
    D --> E["FonteEstoqueLocalSql"]
    E --> F[("estoque_local")]
    B -. "so em obter" .-> G["ConferenciaItemMercadoPhone"]
    G --> PV["ProvedorCliente: cliente da loja<br/>(chave dela, lida do banco)"]
    PV --> H["ClienteMercadoPhone (MCP)"]
    G -. "corrige/remove a linha" .-> F
```

### 2. Consulta de estoque (buscar e confirmar item)

`buscar` nunca vai ao ERP (lê o banco, com cache). `obter` (chamado em `confirmar_item`, antes da proposta) confere ao vivo.

```mermaid
sequenceDiagram
    participant AG as Agente (ferramenta)
    participant CV as EstoqueConferidoAoVivo
    participant RS as EstoqueResiliente
    participant DB as estoque_local
    participant CF as ConferenciaItemMercadoPhone
    participant ERP as Mercado Phone (MCP)

    AG->>CV: buscar(loja, modelo, capacidade, cor)
    CV->>RS: buscar(...)
    alt cache valido (< 60 s)
        RS-->>CV: lista do cache
    else
        RS->>DB: listar + filtrar (ate 3 tentativas, timeout 3 s)
        DB-->>RS: itens
    end
    RS-->>AG: itens (quantidade > 0 disponiveis)

    AG->>CV: obter(loja, sku)
    CV->>RS: obter(loja, sku)
    RS-->>CV: item local
    CV->>CF: conferir(loja, item) com timeout 2 s
    CF->>DB: conexao ativa? (conexao_erp)
    alt sem conexao ativa ou sem chave da loja
        CF-->>CV: NAO_CONFERIDO
        CV-->>AG: item local, sem mudanca
    else com conexao
        CF->>ERP: list_inventory(sku, system_unit_id, limit 300)
        alt ERP falhou, timeout ou excecao
            CV-->>AG: item local com desatualizado=true
        else nenhum item com SKU exato (e SKU nao sintetico MP-)
            CV->>DB: remove a linha local (atualizar_linha None + commit)
            CV-->>AG: item com quantidade 0 (esgotado)
        else item exato ofertavel
            opt preco, quantidade, cor ou bateria mudou
                CV->>DB: atualiza a linha (atualizar_linha + commit)
            end
            CV-->>AG: item como o ERP tem agora
        end
    end
```

Regras da conferência (`estoque_ao_vivo.py`, `conferencia.py`):

- `list_inventory` com `sku` faz **busca parcial** e só devolve itens com quantidade > 0; por isso o resultado é filtrado pelo **SKU exato** (comparação com espaços normalizados). Nenhum exato = vendido.
- SKU sintético (`MP-<id>`, inventado pelo mapeador quando o item do ERP não tem SKU) **não pode ser filtrado** no ERP: devolve `NAO_CONFERIDO` em vez de marcar como vendido.
- Item exato mas descartado pelo mapeador (sem preço, reservado, outra loja do filtro) = `INDISPONIVEL`.
- A marca vem da linha local (`marcaId -> item.modelo.marca`), então não há `list_brands` por conferência.
- Falhas de credencial (`retentavel=False`) são logadas como `warning` **uma vez por tipo/código** (set global `_ja_avisou`); falhas retentáveis só em `info`.
- **Cor unificada (M23):** antes de comparar o item local com o do ERP, as duas cores passam por `normalizar_cor` (`_cor_unificada`): "Desert" e "Desert Titanium" são a mesma cor. Cor crua do ERP equivalente à da loja **não** é regravada (o item mantém a cor da loja); cor que mudou de verdade vale a do ERP, já unificada, e é essa que vai para `atualizar_linha`. Cor vazia fica como veio.
- A gravação usa `RepositorioEstoqueLocal.atualizar_linha`, que toma o mesmo **advisory lock** do `substituir` (`pg_advisory_xact_lock` sobre `estoque_local:<loja_id>`) para não disputar com o cron.

### 3. Resiliência (`EstoqueResiliente`)

Parâmetros padrão: `cache_ttl_s=60`, `tentativas=3` (total de chamadas, 1 + 2 retries), `timeout_s=3.0`, `backoff_base_s=0.2`.

```mermaid
stateDiagram-v2
    [*] --> VerificaCache
    VerificaCache --> RetornaCache: entrada com menos de 60 s
    VerificaCache --> Tentativa: sem cache ou vencido
    Tentativa --> Sucesso: respondeu dentro de 3 s
    Tentativa --> ErroNaoRetentavel: EstoqueIndisponivel com retentavel=False
    Tentativa --> Espera: TimeoutError, OSError ou EstoqueIndisponivel retentavel
    Espera --> Tentativa: dorme 0.2 * 2^n + jitter
    Espera --> TemCacheVencido: tentativas esgotadas
    TemCacheVencido --> RetornaDesatualizado: existe entrada antiga
    TemCacheVencido --> LevantaIndisponivel: nunca houve cache
    Sucesso --> [*]: grava no cache
    RetornaCache --> [*]
    RetornaDesatualizado --> [*]: itens com desatualizado=true
    ErroNaoRetentavel --> [*]: propaga
    LevantaIndisponivel --> [*]: EstoqueIndisponivel
```

**O que existe de verdade:** cache com TTL, retry com backoff exponencial e jitter, timeout por chamada e fallback para o cache vencido. **Não existe circuit breaker** (apesar de ser a expressão comum para esse padrão): cada chamada refaz até 3 tentativas mesmo com o ERP caído. A chave do cache é `(loja_id, "buscar", modelo, capacidade, cor_normalizada)` ou `(loja_id, "obter", sku)`. `MetricasEstoque` (`acertos_cache`, `tentativas`, `fallbacks`) fica só em memória e não é exposta em lugar nenhum.

Na composição de produção a fonte debaixo da resiliência é o **banco local**, então o retry/cache protege contra lentidão do Postgres, não contra o ERP. A proteção contra o ERP está na sincronização (mantém o último estoque bom) e na conferência (timeout de 2 s e fallback).

### 4. Sincronização do estoque com o ERP

Dois gatilhos: o **cron do worker** (`sincronizar_erp_cron`, a cada 5 minutos, `infra/worker.py:84` e `:122`) e o botão **Sincronizar agora** (`POST .../config/erp/sincronizar`). O cron só considera conexões `ativo=true` cujo intervalo venceu (`domain/conexao_erp.py::sincronizacao_vencida`, com tolerância de 60 s para a deriva do cron). O botão sincroniza mesmo com `ativo=false`.

Detalhe importante: **cada loja lê o ERP com a chave dela** (`FontesErpPorLoja.para_loja`). O cron só agrupa lojas que recebem **a mesma fonte** e a mesma unidade (uma leitura, cada loja aplica depois o seu `filtro_loja`); com a fábrica de produção (`FontesErpMercadoPhone` cria uma fonte nova por chamada) cada loja vira o seu próprio grupo e lê uma vez, mesmo dividindo a unidade. Loja sem chave é **pulada** na rodada (log em `debug`, sem erro e sem mexer no status); no botão manual ela recebe 409 `sem_chave`.

```mermaid
sequenceDiagram
    participant CR as Cron do worker (5 em 5 min)
    participant UC as SincronizarEstoqueErp
    participant CN as conexao_erp
    participant FT as FonteEstoqueMercadoPhone
    participant CL as ClienteMercadoPhone
    participant ERP as Mercado Phone
    participant DB as estoque_local

    CR->>UC: sincronizar_vencidas()
    UC->>CN: listar_ativas()
    UC->>UC: para cada vencida: para_loja(loja) (sem chave: pula)
    UC->>UC: agrupa por (fonte, system_unit_id)
    Note over UC: cada loja le as regras de cadastro (RepositorioCadastroErp)
    loop cada grupo
        UC->>FT: ler_unidade(unidade)
        FT->>CL: paginar list_brands
        CL->>ERP: list_brands (page 1..n, limit 300)
        FT->>CL: paginar list_inventory
        CL->>ERP: list_inventory (page 1..n, limit 300)
        alt qualquer pagina falhou
            FT-->>UC: EstoqueIndisponivel
            UC->>UC: _falhar para cada loja da unidade
            UC->>CN: registrar status erro + relatorio
            Note over DB: estoque anterior intacto
        else leitura completa
            FT-->>UC: InventarioMercadoPhone
            loop cada loja da unidade
                UC->>UC: para_loja(filtro, regras) -> LeituraErp (aparelhos, pendentes, vistos)
                UC->>UC: remove SKU duplicado, monta relatorio
                UC->>UC: registrar_leitura(pendentes, vistos) (mesmo se rejeitada)
                alt lidos == 0 ou nenhuma linha ofertavel
                    UC->>CN: status erro, "estoque anterior mantido"
                else
                    UC->>DB: substituir(loja, linhas) com advisory lock
                    UC->>CN: status ok + relatorio
                    UC->>UC: commit (estoque e status juntos)
                end
            end
        end
    end
```

Garantias (`application/estoque_erp.py`):

- **Tudo ou nada na leitura**: se uma página falha, nada parcial é devolvido (`paginar` levanta) e o estoque anterior fica.
- **Leitura vazia ou sem nenhuma linha ofertável é rejeitada** (`_LeituraRejeitada`): protege contra unidade errada, filtro errado ou glitch do ERP. O relatório parcial ainda é gravado junto com o erro. Desde a spec 042, quando a leitura tinha itens mas **nenhum entrou** (todos pendentes, por exemplo) a mensagem diz "N aguardam a confirmação da loja" em vez de culpar o filtro, e **a fila de pendentes e os vistos são gravados mesmo assim** (a loja precisa deles para classificar; o estoque fica como estava).
- **Regras e fila na mesma transação (spec 042)**: `obter_regras` → `para_loja(filtro, regras)` → `registrar_leitura` → `substituir` → status ok, tudo no mesmo `commit`. `queda_forte` compara os importados com `conexao_erp.ultimo_bom_importados`, que só avança em status `ok` (ver o relatório de sincronização acima).
- **SKU duplicado**: mantém a primeira linha (a constraint `loja_sku` não aceita repetição) e conta como descarte `sku_duplicado`.
- **Falha**: `rollback` do que a tentativa tenha feito, depois grava só o status de erro e commita.
- **Substituição integral**: o estoque da loja é apagado e recriado (`substituir`), inclusive linhas que tinham sido cadastradas por planilha ou painel.
- `testar(loja_id, system_unit_id)` chama `listar_unidades` (`list_my_stores`, aceita `stores` ou `items`; ordena por nome sem diferenciar caixa; sem nome vira "Unidade <id>") e **não grava nada**. Sem chave levanta `LojaSemChaveErp`; chave recusada, ERP fora, chave sem unidades e unidade salva ausente voltam como `ResultadoTeste(ok=False, codigo=...)`, não como exceção.
- **Chave recusada na sincronização** (`ErpChaveRecusada`: 401, `invalid_key` ou chave guardada ilegível): `_falhar` grava `ultimo_status = "chave_recusada"` com relatório `{erro, retentavel: false, codigo: "chave_recusada", duracao_s}`, mantém o estoque e **continua tentando a cada rodada** (colar chave nova resolve na seguinte).

### 5. Mapeamento do item do Mercado Phone (qualidade dos dados)

Desde a spec 042 o mapeamento tem **duas etapas**: o adaptador só **traduz o item cru** num `ItemCadastro` neutro; quem decide é o **domínio** com as regras da loja (detalhes em [cadastro-erp.md](cadastro-erp.md)).

1. `item_da_loja(bruto, filtro_loja)` (`adapters/outbound/mercadophone/mapear.py`): com filtro, casa o começo do `obs` (antes de `|`) com limite de palavra; item de outra loja **não conta como descarte** (`outra_loja`).
2. `item_cadastro(bruto, marcas)`: nunca levanta por dado sujo; devolve `None` para item que não é objeto ou não tem `id` inteiro (descarte `item_malformado`).
3. `traduzir(item, regras)` (`domain/cadastro_erp_traducao.py`): **aparelho** (vira `LinhaEstoqueLocal` por `linha_de_estoque`, com `erp_produto_id`), **pendente** (vai para a fila) ou **descarte**.

```mermaid
graph TD
    A["Item cru de list_inventory"] --> B{"e um objeto?"}
    B -- nao --> D1["Descarte item_malformado"]
    B -- sim --> C{"filtro_loja definido e obs nao casa?"}
    C -- sim --> F["ForaDaLoja (nao conta como descarte)"]
    C -- nao --> E{"item_cadastro: tem id inteiro?"}
    E -- nao --> D1
    E -- sim --> G["traduzir(item, regras da loja)"]
    G -- "acessorio, sem quantidade, sem preco, indisponivel" --> D2["Descarte com motivo"]
    G -- "tipo, disponibilidade, modelo, marca, capacidade ou estado em duvida" --> P["Pendente (fila da loja)"]
    G -- "tudo certo" --> H["Aparelho -> linha de estoque + erp_produto_id"]
```

Com as **regras padrão** (loja sem regras próprias) o tipo `celular` e a disponibilidade "Disponível para venda" continuam sendo os únicos aceitos; o que mudou é o destino do que **não** bate: disponibilidade desconhecida e estado ou capacidade não resolvidos viram **pendente** em vez de descarte. O mapeamento do ERP:

| Campo do ERP | Vira (campo do `ItemCadastro`) | Observação |
|---|---|---|
| `valorVenda` | `preco` (`preco_pix` na linha) | `valorVenda2/3` e `valorCusto` são ignorados; preço ausente ou abaixo de R$ 0,01 = descarte `sem_preco` |
| `aparelhoDescricao`, `descricao` | `modelo_texto`, `descricao` | o domínio extrai modelo, marca, estado e capacidade deles quando o ERP não traz limpo |
| `marcaId` + `list_brands` | `marca` | sem marca resolvida, o domínio tenta `marca_do_nome` (ex.: iPhone = Apple); senão `marca_incerta` |
| `gbDescricao` / `gbId` | `capacidade_texto` / `capacidade_id` | válida = usa; senão regra aprendida por `gbId`, depois a descrição; senão `capacidade_incerta` |
| `estadoProdutoDescricao` / `estadoProdutoId` | `estado_texto` / `estado_id` | LACRADO/NOVO = novo; SEMINOVO / "SEMI NOVO" = seminovo; senão regra por `estadoProdutoId`, depois a descrição; senão `estado_incerto` |
| `corDescricao` | `cor_texto` | vazia vira `"não informada"`; nunca gera pendência |
| `saudeBateria` | `bateria_pct` | aceita fração (0.86) ou percentual (86); só seminovo |
| `tipoProdutoDescricao`, `snAcessorio`/`snPeca`/`snServico` | `tipo`, `acessorio`, `peca`, `servico` | tipo em `tipos_celular` da loja (padrão `celular`) e sem flags passa; acessório, peça e serviço são descarte `nao_e_celular` |
| `disponibilidade` | `disponibilidade` | em `disponiveis` da loja (padrão "disponivel para venda") passa; em `indisponiveis` = descarte; desconhecida = pendente |
| `imei`, `imei2` | `tem_imei` | só se há IMEI; **o número nunca sai do adaptador** |
| `sku` | `sku` | sem SKU vira `MP-<id>` |
| `id` | `erp_produto_id` | necessário para criar orçamento depois |
| `obs` (antes de `|`) | filtro de loja | casa o começo com limite de palavra: filtro `Loja A` aceita `Loja A | vitrine`, não `Loja AB` |

### 6. Cliente MCP (`ClienteMercadoPhone`)

```mermaid
sequenceDiagram
    participant CH as Chamador
    participant CL as ClienteMercadoPhone
    participant ERP as Servidor MCP

    CH->>CL: chamar(ferramenta, args)
    CL->>CL: ferramenta na allowlist? (senao FerramentaNaoPermitida)
    opt primeira chamada (initialize, com Lock)
        CL->>ERP: POST initialize (mpl_ na query key, ou mpk_ no header X-API-Key)
        ERP-->>CL: mcp-session-id
        CL->>ERP: notifications/initialized
    end
    CL->>ERP: POST tools/call (JSON-RPC 2.0)
    ERP-->>CL: JSON ou SSE (text/event-stream)
    alt HTTP 403 em ferramenta de escrita (create_*)
        CL-->>CH: MercadoPhoneChaveSomenteLeitura
    else HTTP 401/403 ou invalid_key/store_missing_api_token
        CL-->>CH: MercadoPhoneCredencialInvalida (retentavel=False, e ErpChaveRecusada)
    else HTTP 429 ou rate_limited
        CL->>CL: dorme retry-after (1 s padrao, max 60 s) e repete ate 3x
        CL-->>CH: MercadoPhoneLimiteExcedido (retentavel=True) se persistir
    else 5xx, timeout, rede, service_unavailable
        CL-->>CH: MercadoPhoneIndisponivel (retentavel=True)
    else validation_error, store_selection_required
        CL-->>CH: MercadoPhoneUsoIndevido (retentavel=False)
    else ok
        CL-->>CH: dict decodificado de content[0].text
    end
```

Pontos técnicos:

- Protocolo `2025-06-18`; a resposta pode vir como JSON puro ou SSE (`_decodificar_corpo` pega a mensagem cujo `id` bate com a requisição).
- `paginar` junta `items` de todas as páginas (`limit` máximo 300), para ao fim ou quando atinge `total`; teto de 1000 páginas.
- Resposta que é uma lista vira `{"items": lista, "total": n}`.
- **Chave**: o token `mpl_` do link MCP vai na query `key` (URL com a barra final); a chave `mpk_` vai no header `X-API-Key` (`via_header=True`, URL **sem** a barra final e nunca `key` na query; formato tirado da documentação do Mercado Phone, **não validado no servidor real**). Nos dois casos é mascarada em `repr`/`str`, em mensagens de erro e, por um `logging.Filter`, nos loggers `httpx` e `httpcore` (que registrariam a URL inteira). O filtro registra a chave num `set` global de módulo.
- **Escrita com chave só de leitura**: 403 numa ferramenta de `FERRAMENTAS_ESCRITA` (`create_customer`, `create_estimate`) vira `MercadoPhoneChaveSomenteLeitura`; `PedidoMercadoPhone` a converte em `FalhaPedidoErp("chave só de leitura: o orçamento não foi criado no ERP")` e o handoff não é desfeito.
- Hierarquia de erros: `ErroMercadoPhone` herda de `EstoqueIndisponivel` (por isso o caso de uso trata tudo como "ERP indisponível") mas com `retentavel=False` por padrão; só `MercadoPhoneIndisponivel` (e `MercadoPhoneLimiteExcedido`) são retentáveis.
- O cliente deixou de ser um por processo: quem o entrega é a fábrica por loja (seção 10). `MercadoPhoneCredencialInvalida` agora herda também de `ErpChaveRecusada` (é o que a sincronização reconhece para gravar `chave_recusada`).

### 7. Exportar o handoff para o ERP

Disparo: o gancho do handoff (`GanchosHandoff`, `infra/composicao.py:225`) roda **primeiro** o aviso ao vendedor e **depois** `ExportarHandoffParaErp`, porque a exportação precisa do vendedor já atribuído (para o `codigo_erp`). Só age se `conexao_erp.exportar_handoff = true` (escrita em sistema de terceiro, **desligada por padrão**).

```mermaid
sequenceDiagram
    participant HF as Handoff (gancho)
    participant EX as ExportarHandoffParaErp
    participant S1 as Sessao 1 (leitura)
    participant MD as montar_dados_pedido (pura)
    participant PM as PedidoMercadoPhone
    participant ERP as Mercado Phone
    participant S2 as Sessao 2 (gravacao)

    HF->>EX: handoff_solicitado(loja, lead, resumo)
    EX->>S1: conexao, lead, vinculo, vendedores, estoque (produtos)
    S1-->>EX: dados lidos (sessao fecha)
    EX->>MD: nome, telefone, estado.ultima_proposta, resumo, codigo_erp, produtos
    MD-->>EX: DadosHandoff + avisos
    EX->>PM: registrar_handoff(conexao, dados)  [sem sessao aberta]
    alt cliente ja vinculado
        PM->>PM: reaproveita cliente_id
    else
        PM->>ERP: list_customers(telefone, ultimos 8 digitos)
        alt telefone confere
            ERP-->>PM: id do cliente existente
        else
            PM->>ERP: create_customer(nome, telefone?)
        end
    end
    opt dados.orcamento nao e None
        PM->>ERP: list_payment_methods
        PM->>ERP: create_estimate (id se editar)
    end
    PM-->>EX: RegistroErp ou FalhaPedidoErp
    EX->>S2: vinculos.gravar(cliente_id, orcamento_id) + evento erp_handoff
```

Regras (`pedido_erp.py`, `pedido.py`, `exportar_handoff_erp.py`):

- **Nada é recalculado.** `montar_dados_pedido` lê `estado.ultima_proposta` (preço do aparelho, desconto total, `forma_escolhida`, troca avaliada) e reorganiza.
- **Pagamentos** por tipo da ficha: Pix (`valor_a_vista`), débito (`total_pago`), crédito (`total_pago` em `parcelas`), entrada + crédito (entrada em Pix + `total_pago - entrada` no crédito). Troca **avaliada** vira pagamento `APARELHO` com o valor da troca.
- **Orçamento só com proposta**, vendedor com `codigo_erp` numérico e SKU com `erp_produto_id`. Se faltar algo, vai **só o cliente** e o motivo vira aviso (`orçamento não criado: ...`).
- **Observação** do orçamento: motivo do handoff, aparelho, troca, proposta, pagamento, observações, pendências e a frase `"Pré-avaliação, valor final confirmado na loja."` (é para a loja; a spec 079 tirou o aviso só das mensagens ao cliente).
- **Telefone**: só dígitos, e só em canal WhatsApp; webchat e Instagram criam cliente sem telefone. Nome vazio vira `"Cliente <canal> <4 últimos dígitos>"`.
- **Cliente existente**: busca pelos 8 últimos dígitos e confere com `mesmo_telefone` (ignora DDI 55 e formatação).
- **Forma de pagamento** é escolhida pelo **nome no cadastro do ERP** (sem acento, caixa alta): `PIX`, `DEBITO`, `CREDITO` (ou `CARTAO` sem `DEBITO`), `APARELHO`; só formas com `snAtivo == 1`; empate fica com o menor id. Forma não encontrada vira aviso e o pagamento fica fora do orçamento.
- **Editar em vez de duplicar**: se o lead já tem `erp_orcamento_id`, envia `id` no `create_estimate`.
- **Falha é contida**: vira `ResultadoExportacao(ok=False)`, log e evento `erp_handoff` no painel; o handoff e o aviso ao vendedor já aconteceram e nada é desfeito. O `cliente_id` que chegou a ser criado antes da falha é gravado no lead.
- **Nunca há transação aberta durante HTTP**: leitura e gravação usam sessões próprias e curtas (`AbrirExportacao`).

### 8. Importação de vendedores do ERP

`ImportarVendedoresErp.executar` (`application/config/vendedores_erp.py`):

- Identifica por `codigo_erp = str(id)`. Vendedor ativo e novo: cria com **peso 0** (fica fora da distribuição até a loja definir o peso). Existente com nome ou status diferente: atualiza **só nome e ativo**. Telefone e peso são do painel e a importação nunca mexe.
- Quem tem `codigo_erp` e sumiu do ERP (ou veio inativo) fica **inativo**, nunca apagado. Vendedor criado à mão (sem `codigo_erp`) nunca é desativado nem fundido por nome.
- Resposta vazia do ERP com vendedores locais do ERP -> `ErpRespostaVazia` (nada muda), porque desativaria todos.
- Nomes em CAIXA ALTA viram título (`nome_legivel`, partículas "de/da/do/das/dos/e" em minúsculas).
- Mensagens de erro são fixas: o texto da exceção original **nunca** chega ao painel.

### 9. Importação de planilhas xlsx

```mermaid
sequenceDiagram
    participant PN as Painel
    participant API as POST /importar/{tipo}
    participant IM as ImportarPlanilha
    participant LE as LeitorXlsx
    participant VA as application.config.validacao
    participant CU as CasosDeUsoConfig

    PN->>API: arquivo + modo (validar ou aplicar)
    API->>API: le ate 10 MB + 1 byte (acima: 422)
    API->>IM: executar(loja, tipo, bytes, modo)
    IM->>IM: loja existe? (senao LojaNaoEncontrada)
    IM->>LE: ler_troca / ler_taxas / ler_estoque
    LE-->>IM: entradas + origens (celulas) + erros de leitura
    IM->>VA: montar_tabela_troca / montar_taxas / montar_estoque / montar_config_preco
    VA-->>IM: erros de negocio (caminho lista[i].campo)
    IM->>IM: troca caminho pela celula de origem (ex.: estoque!F7)
    alt ha erros
        IM-->>API: RelatorioImportacao(ok=False, erros, resumo)
        API-->>PN: 422 com o relatorio
    else modo validar
        IM-->>API: ok=True, resumo (nao grava)
    else modo aplicar
        IM->>CU: atualizar_troca / atualizar_estoque / atualizar_preco + atualizar_taxas
        IM->>IM: commit unico (rollback se a gravacao falhar)
        IM-->>API: ok=True + resumo
    end
```

Detalhes:

- **Duas fases** no painel: `validar` nunca grava; `aplicar` valida tudo de novo antes de gravar e usa **uma transação** (`commit` no final; em exceção `rollback` e propaga).
- **Os três tipos**: `troca` (abas "Tabela de troca" e opcional "Outras marcas", com coluna Marca), `taxas` (abas de regras de preço e de taxas; grava preço **e** taxas), `estoque` (aba "Estoque"). A aba é achada por trecho do título normalizado; as colunas, por palavras-chave do cabeçalho normalizado (sem acento, minúsculo), então a ordem das colunas não importa.
- **Desconto máximo em % (M35, spec 024)**: a aba de regras da planilha de taxas aceita uma linha opcional "Desconto máximo (%)" (`leitor.py::_classificar_regra`: rótulo com `%` e `máximo` ou `teto`, antes da checagem do teto em reais; sem a linha o valor é nulo, sem erro). O modelo baixável (`modelos_xlsx.py`, `PERGUNTAS_REGRAS`) traz a linha e a aba "Como preencher" explica que ela vale no lugar do máximo em reais; o `docs/modelos/modelo-taxas.xlsx` foi regerado. Importar um modelo **sem** a linha zera o % da loja (o bloco de preço é gravado inteiro).
- **Resumos**: troca -> `linhas`, `apple`, `outras_marcas`; estoque -> `linhas`, `unidades`; taxas -> `taxas`, `regras` (bool).
- **Taxas que vêm do ERP (spec 038)**: se `CasosDeUsoConfig.taxas_vem_do_erp(loja)` (opção ligada **e** `taxas_do_erp`), `ImportarPlanilha._taxas` ignora a aba de taxas (não exige taxa preenchida, não grava) e aplica **só as regras de preço**. O resumo vira `taxas: 0`, `regras: <bool>` e `avisos: ["Taxas ignoradas: vêm do ERP"]` (`AVISO_TAXAS_IGNORADAS`). A importação não verifica se as taxas da planilha batem com as do ERP: elas são descartadas em silêncio (só o aviso no resumo).
- **A opção "mostrar o valor do usado" (M38, spec 028) fica fora da planilha de troca**: importar não a lê nem a zera; ela é só da caixa do passo Troca do painel (ver [config-loja.md](config-loja.md)).
- **Leitura tolerante** (`celulas.py`): decimais `10,54`, `R$ 3.100`, `3.100,50`, `5%`; capacidade `128`, `256GB`, `1TB` (1024 GB); sim/não (`s`, `n`, `true`, `1`...); desconto `SEM` (a loja não avalia aquele defeito: vai para avaliação na loja); `igual` numa bandeira usa a taxa da Mastercard. Linhas totalmente vazias são ignoradas. Arquivo inválido: `arquivo: O arquivo não é uma planilha .xlsx válida.`; abre com `data_only=True` (lê o valor, não a fórmula).
- **Erros** sempre com `caminho` = referência de célula (`troca!D7`) ou nome do campo, para o painel mostrar o problema exato.
- **Modelos**: `GET /modelos/{tipo}` gera o xlsx em memória (`modelos_xlsx.py`) com cabeçalho formatado, aba "Como preencher" e linhas pré-listadas (troca: um iPhone por modelo e capacidades típicas; taxas: parcelas 1 a 21 e Débito, bandeiras Mastercard, Visa, Elo, Hipercard e Amex). `scripts/gerar_modelos_xlsx.py` grava cópias em `docs/modelos/`.
- O estoque importado por planilha **substitui** o estoque da loja inteiro (`RepositorioEstoqueLocal.substituir`) e não preenche `erp_produto_id`.

### 10. Chave do Mercado Phone por loja (M36, spec 025)

**Visão leiga:** é o "cofre de chaves" da plataforma. O dono cola a chave que gerou no Mercado Phone; o sistema a tranca com uma chave mestra que só o servidor conhece e guarda o resultado. Sempre que precisa falar com o ERP daquela loja, abre o cofre, usa a chave e fecha. Se o dono trocar a chave, a próxima conversa com o ERP já usa a nova.

**Quem recebe o quê:**

| Colou | `tipo` guardado | Como vai ao Mercado Phone |
|---|---|---|
| Link MCP (`https://platform.mercadophone.tech/...?key=mpl_...`; só `https`, só esse host, sem porta nem usuário, exatamente um `key`) | `token_link` (guarda só o `mpl_...`) | query `key` |
| Token `mpl_...` | `token_link` | query `key` |
| Chave `mpk_...` | `chave` | header `X-API-Key` |
| Qualquer outra coisa (outro host, outro prefixo, vazio, corpo fora de `[A-Za-z0-9_-]` com 8 a 256 caracteres) | nada é gravado | 422 `credencial_invalida` |

```mermaid
sequenceDiagram
    participant PN as Painel (Ajustes)
    participant RT as PUT /config/erp/chave
    participant GC as GerenciarCredencialErp
    participant DM as interpretar_credencial
    participant RP as RepositorioCredencialErpSql
    participant CF as CofreFernet
    participant DB as credencial_erp

    PN->>RT: { chave: "<link ou chave>" }
    RT->>GC: salvar(loja, texto)
    GC->>DM: interpretar
    alt texto nao reconhecido
        DM-->>RT: CredencialInvalida (422, nada gravado)
    else
        GC->>RP: salvar(loja, credencial)
        RP->>CF: cifrar(valor)
        alt sem CHAVE_MESTRA_SEGREDOS valida
            CF-->>RT: CofreIndisponivel (409, nada gravado)
        else
            RP->>DB: upsert (tipo, valor_cifrado, atualizada_em)
            RT-->>PN: { configurada: true, atualizada_em }
        end
    end
```

**Uso (fábrica por loja)** — `ClientesMercadoPhonePorLoja.para_loja(loja_id)` (`infra/mercadophone.py`), usada por sincronização, testar, conferência ao vivo, vendedores e pedido do handoff:

```mermaid
graph TD
    U["Uso do ERP (loja X)"] --> P["para_loja(X): sessao propria e curta"]
    P --> L["RepositorioCredencialErpSql.obter: le e decifra"]
    L --> R{"resultado"}
    R -- "sem linha" --> N["None: loja sem chave (ERP desligado so para ela)"]
    R -- "CofreIndisponivel" --> N2["None + log de erro uma vez: ERP desligado para TODAS as lojas"]
    R -- "CredencialIlegivel" --> I["cliente que recusa tudo (credencial_ilegivel): vira chave recusada"]
    R -- "credencial" --> H["hash sha256 de tipo e valor"]
    H --> C{"cache (loja, hash)"}
    C -- "acerto" --> CL["reaproveita ClienteMercadoPhone"]
    C -- "nao achou: loja nova ou chave trocada" --> D["apaga os clientes antigos da loja, cria o novo (sessao MCP nova)"]
```

Regras (`infra/mercadophone.py`):

- **Uma consulta ao banco por uso do ERP** (ler e decifrar); é o que faz a troca da chave valer na hora, sem reiniciar API nem worker.
- Cache LRU com no máximo 256 entradas (`MAX_ENTRADAS_PADRAO`); um único `httpx.AsyncClient` por processo (`_HTTP`), compartilhado; um `ClientesMercadoPhonePorLoja` por fábrica de sessões (`clientes_por_loja`, `WeakKeyDictionary`), então API/worker/conferência do mesmo processo dividem o cache. A sessão MCP (`Mcp-Session-Id`) é por cliente.
- `CofreFernet` aceita chave mestra ausente ou malformada sem falhar na construção: a API sobe sem `.env`, mas salvar devolve 409 e o ERP de todas as lojas fica desligado (um `log.error` por processo, `_avisar_cofre_indisponivel`).
- `RepositorioCredencialErpSql.estado` não decifra: o `GET .../config/erp` funciona mesmo sem chave mestra.
- Perder ou trocar a chave mestra deixa todas as chaves ilegíveis (`CredencialIlegivel`): cada loja passa a "chave recusada" até o dono colar de novo. Não há rotação nem re-criptografia em lote.

**Transição (`scripts/migrar_chave_erp.py`)**: a migration 0020 **não** copia nada do `.env`. O comando, rodado uma vez na VPS, grava a `MERCADOPHONE_API_KEY` cifrada em toda loja com `conexao_erp` sem chave própria. Ver [../deploy-vps.md](../deploy-vps.md) e [../mercadophone.md](../mercadophone.md).

### 11. Taxas da maquininha vindas do ERP (spec 038)

**Visão leiga:** a loja já cadastrou no Mercado Phone o que a maquininha cobra em cada forma de cartão ("Crédito Visa", "Débito"...). Em vez de pedir ao dono que digite tudo de novo na grade de taxas, o sistema **lê essas formas de pagamento junto com o estoque** e monta a tabela de taxas sozinho. Enquanto ela vier do ERP, a grade do painel mostra o selo **Do ERP**, a data da última atualização e os avisos (por exemplo "O ERP não tem taxa de débito"), e **não deixa editar**: para editar, o dono desliga a opção **Usar as taxas do cartão do ERP** em Ajustes. Se o ERP não tiver taxa nenhuma, ou der erro, **nada muda** e a loja segue com a grade ou a planilha. Analogia: é como copiar a tabela de juros do banco para a sua planilha toda hora, mas, se o banco estiver fora do ar, a planilha fica como estava.

O dono controla pela opção `usar_taxas_erp` (padrão **ligada**; ver "Config da loja" abaixo). A IA não muda: ela continua lendo `obter_taxas` a cada turno e calcula a parcela pelo domínio (`pagamento.py`), só que agora com a taxa do ERP.

```mermaid
sequenceDiagram
    participant G as Botão "Sincronizar agora" ou cron (5 min)
    participant SE as SincronizarEstoqueErp
    participant ST as SincronizarTaxasErp
    participant FT as FonteEstoqueMercadoPhone
    participant ERP as Mercado Phone
    participant DM as montar_taxas_erp (domínio)
    participant DB as taxas e conexao_erp

    G->>SE: sincronizar / sincronizar_vencidas
    SE->>SE: estoque da loja (ok, erro ou chave recusada)
    SE->>ST: sincronizar(conexao) - sempre, qualquer que seja o resultado do estoque
    alt usar_taxas_erp = false
        ST-->>SE: status desligado (não lê nem grava)
    else
        ST->>FT: ler_formas_pagamento(system_unit_id)
        FT->>ERP: list_payment_methods (paginado)
        ST->>DM: montar_taxas_erp(formas)
        alt tabela montada
            ST->>DB: salvar_taxas + registrar_taxas(do_erp=true, em, avisos) + commit
            ST-->>SE: aplicado
        else ERP sem taxa de cartão
            ST->>DB: registrar_taxas(do_erp=false, avisos + "vale a grade/planilha") + commit
            ST-->>SE: sem_taxas
        end
    end
    Note over ST,DB: qualquer exceção: rollback, só taxas_avisos muda, status erro (nunca propaga)
    SE-->>G: relatório com taxas {status, avisos}
```

**Estados do resultado (`ResultadoTaxasErp.status`):**

| Status | Quando | Efeito na tabela `taxas` | Efeito em `conexao_erp` |
|---|---|---|---|
| `aplicado` | O ERP trouxe ao menos uma taxa de cartão utilizável | **Substitui a tabela inteira** | `taxas_do_erp = true`, `taxas_sincronizadas_em = agora`, `taxas_avisos = avisos do domínio` |
| `sem_taxas` | Nenhuma forma de cartão com taxa utilizável | Não toca; os últimos valores ficam | `taxas_do_erp = false` (se vinha do ERP, a grade volta a ser editável), data e `taxas_avisos` com o aviso "O ERP não tem taxas de cartão; vale a grade/planilha" |
| `desligado` | `usar_taxas_erp = false` | Nada | Nada |
| `erro` | Qualquer exceção (ERP fora, chave recusada, loja sem chave, falha ao gravar) | Não muda | **Só** `taxas_avisos = ["Não foi possível ler as taxas do ERP: <motivo, até 300 caracteres>"]`; a flag e a data da última leitura boa ficam |

**Como o domínio monta a tabela** (`montar_taxas_erp`, `domain/taxas_erp.py`; o nome é normalizado sem acento, minúsculo, por palavras):

| Regra | Efeito |
|---|---|
| Forma inativa (`snAtivo = 0`) | Ignorada, sem aviso |
| "débito" no nome | Débito; vale a taxa da **parcela 1** (as outras parcelas são ignoradas; sem parcela 1: aviso e forma ignorada) |
| "crédito", "cartão" ou o nome de uma bandeira | Crédito, parcelas 1 a 21 |
| Qualquer outro nome (PIX, dinheiro, aparelho, boleto, "Stone 12x"...) | Ignorada **sem aviso** |
| Bandeira no nome (`Bandeira.parse`: master/mastercard/mc, visa, elo, hiper/hipercard, amex/american express; uma palavra ou duas coladas) | Vale só para ela; "Visa/Master" vale para as duas. Sem bandeira = forma **genérica** (todas as bandeiras) |
| Mais de uma forma para a mesma (chave, bandeira) | Vale a **maior** taxa (a IA nunca cobra menos que a maquininha mais cara) |
| Bandeira sem forma específica | Usa a maior genérica; sem genérica, a maior entre as bandeiras que vieram para aquela chave. Assim as 5 bandeiras ficam sempre preenchidas (a Mastercard é a referência do "igual" e do checklist) |
| Parcela fora de 1 a 21, ou percentual negativo | Descartado, com aviso |
| Forma de cartão com `taxas` vazia | Ignorada, com aviso "ignorada: sem taxas" |
| Avisos finais | "O ERP não tem taxa de débito", "O ERP não tem taxa de crédito" e "O ERP não tem taxa de crédito para as parcelas ..." (buracos entre 1 e a maior parcela que veio) |

**Garantias e travas:**

- **Falha isolada nos dois sentidos**: `SincronizarEstoqueErp._com_taxas` chama as taxas depois do estoque, mesmo se o estoque falhou ou foi rejeitado, e captura qualquer exceção como rede de segurança. Erro nas taxas nunca desfaz o estoque; erro no estoque nunca impede as taxas.
- **Mesmo gatilho do estoque**: não há cron novo. No cron, as taxas rodam para as mesmas conexões ativas cujo intervalo venceu (cada loja a cada `intervalo_min`); loja **sem chave é pulada** antes do estoque e portanto também não sincroniza taxas. No botão, roda mesmo com `ativo = false`.
- **Uma leitura extra por sincronização**: uma chamada `list_payment_methods` (poucas formas, uma página), com a chave da loja.
- **Trava da edição**: `CasosDeUsoConfig.atualizar_taxas` levanta `TaxasVemDoErp` (409 `taxas_do_erp`) quando `usar_taxas_erp and taxas_do_erp`, sem validar nem gravar. A importação da planilha de taxas só atualiza as regras de preço (ver seção 9).
- **Desligar a opção** (`PUT /config/erp` com `usar_taxas_erp = false`): `RepositorioConexaoErpSql.salvar` também zera `taxas_do_erp`, e a grade volta editável **com os últimos valores do ERP** (nada é apagado). Religar só volta a valer na próxima sincronização.
- **API de leitura**: `GET /lojas/{id}/config/taxas` devolve também `origem` (`erp` ou `planilha`), `sincronizadas_em` e `avisos` (`CasosDeUsoConfig.estado_taxas`). Com a opção desligada ou sem conexão, a origem é `planilha` e os avisos velhos do ERP não aparecem.
- **Painel** (spec 061 trocou o selo "Do ERP" pelo quadro `OrigemDasTaxas`): no topo da grade, `Badge` "Taxas do ERP" + "Atualizadas em <data>" (grade `readOnly`, sem adicionar linha, sem importar planilha e sem **Salvar**; a dica de como editar vai atrás do "?" e há o link "Abrir a conexão com o ERP") ou "Taxas digitadas pela loja" (grade editável), mais os avisos da última leitura. Com `erp_conectado` (conexão salva **e** chave colada) aparece o botão **Puxar taxas do ERP agora** (ver abaixo). Em Ajustes > Conexão com o ERP há o `Interruptor` "Usar as taxas do cartão do ERP" e, em "Ver detalhes", a linha "Taxas do cartão" com o resultado da última sincronização manual e os avisos (ver [../painel.md](../painel.md) e [frontend.md](frontend.md)).
- **Botão "Puxar taxas do ERP agora" (spec 061).** `PuxarTaxasErp.puxar` confere conexão e chave (levanta `ConexaoErpNaoConfigurada`/`LojaSemChaveErp`, importadas dentro da função porque `estoque_erp` já importa `taxas_erp`), religa `usar_taxas_erp` se estiver desligado e chama o `SincronizarTaxasErp` existente, sem mudar o comportamento dele (cron e "Sincronizar agora" seguem iguais). `PuxarTaxasErp.disponivel` (conexão salva e chave colada) alimenta o campo somente leitura `erp_conectado` do `GET`/`PUT /config/taxas`. O `taxas_out` do router de config passou a ser público porque a rota nova também monta o `TaxasSchema`. Composição: `get_puxar_taxas_erp` em `infra/dependencias.py`. No painel, com as taxas digitadas pela loja o botão pede confirmação ("Trocar pelas taxas do ERP?"); o retorno aparece na própria aba (`aplicado`: "Taxas atualizadas do ERP"; `sem_taxas`: "O ERP não tem taxas de cartão cadastradas; vale a grade"; `erro`: "Não foi possível puxar as taxas do ERP" + o motivo) e a grade é recarregada nos dois primeiros casos.
```mermaid
sequenceDiagram
    participant P as Painel (aba Taxas)
    participant R as POST /config/taxas/puxar-erp
    participant PX as PuxarTaxasErp
    participant ST as SincronizarTaxasErp
    participant ERP as Mercado Phone
    P->>R: clique (confirma se as taxas eram da loja)
    R->>PX: puxar(loja_id)
    PX->>PX: 409 se sem conexao ou sem chave
    PX->>PX: religa usar_taxas_erp se desligado
    PX->>ST: sincronizar(conexao)
    ST->>ERP: list_payment_methods
    ST-->>PX: aplicado, sem_taxas ou erro
    R-->>P: status, avisos e a grade nova
```

## Integração com outros módulos (diagrama: quem chama quem)

```mermaid
graph LR
    subgraph Entradas
        PN["Painel (frontend)"]
        WK["Worker (cron 5 min)"]
        AG["Agente (ferramentas)"]
        HF["Handoff"]
    end
    subgraph Este_modulo["Estoque e ERP"]
        RT["Rotas: importacao, conexao_erp, vendedores_erp"]
        IP["ImportarPlanilha"]
        SY["SincronizarEstoqueErp"]
        ES["EstoqueConferidoAoVivo + EstoqueResiliente + PlanilhaAdapter"]
        EH["ExportarHandoffParaErp"]
        MP["Adaptadores Mercado Phone + ClienteMercadoPhone"]
    end
    PN --> RT
    RT --> IP
    RT --> SY
    WK --> SY
    AG --> ES
    HF --> EH
    IP --> CFG["application/config (CasosDeUsoConfig, validacao)"]
    CFG --> DB[("estoque_local, conexao_erp, vendedores, leads")]
    ES --> DB
    SY --> DB
    EH --> DB
    SY --> MP
    ES --> MP
    EH --> MP
    MP --> ERP["Mercado Phone (MCP)"]
    EH -. "evento erp_handoff" .-> PNL["Painel (eventos do lead)"]
```

| Quem | Usa deste módulo | Onde |
|---|---|---|
| Agente (`application/agente/ferramentas.py`) | `EstoquePort.buscar/obter` e o flag `desatualizado` | linhas ~314, ~501, ~613 |
| `infra/composicao.py` | `montar_estoque_do_agente`, `montar_sincronizar_estoque_erp` (recebe `FontesErpPorLoja` e, desde a spec 038, `fontes_taxas` para montar o `SincronizarTaxasErp`), `criar_sincronizador_erp`, `montar_exportar_handoff_erp`, `criar_pedido_erp`, `criar_provedor_cliente_erp` (no lugar do antigo `cliente_erp_ou_none`; `criar_processador` o injeta no agente) | |
| `infra/worker.py` | `sincronizar_erp_cron` (cron `sincronizar_estoque_erp`, a cada 5 min, timeout 600 s, `unique=True`) e, na spec 042, `sugerir_cadastro_erp_cron` (cron `sugerir_cadastro_erp`, a cada 5 min, timeout 300 s, `unique=True`; ver [cadastro-erp.md](cadastro-erp.md)) | linhas 84 e 122 |
| `infra/dependencias.py` | `get_cofre_segredos`, `get_gerenciar_credencial_erp`, `get_provedor_cliente_erp`, `get_fontes_erp`, `get_sincronizar_estoque_erp` (agora também injeta `get_fontes_taxas_erp`), `get_puxar_taxas_erp` (spec 061), `get_leitor_vendedores_erp` (agora por `loja_id`), `get_importador`, `get_gerador_modelo`, `get_configurar_conexao_erp`, `get_importar_vendedores_erp` | |
| Handoff ([atendimento-handoff.md](atendimento-handoff.md)) | `ExportarHandoffParaErp` como `AoSolicitarHandoff` (depois do aviso ao vendedor) | `infra/composicao.py:225` |
| Config da loja ([config-loja.md](config-loja.md)) | `CasosDeUsoConfig.atualizar_estoque/troca/preco/taxas`, `validacao.*`, repositórios de estoque, conexão e vendedores | |
| Domínio ([dominio.md](dominio.md)) | `ItemEstoque`, `filtrar`, `MapeamentoSku`, `parser_sku`, `oferta.motivo_nao_ofertavel`, `ConexaoErp` | `domain/estoque.py`, `domain/oferta.py`, `domain/conexao_erp.py` |
| Cadastro do ERP por loja ([cadastro-erp.md](cadastro-erp.md)) | `RepositorioCadastroErp` na sincronização; `traduzir` no adaptador e na conferência; `RegrasCadastroPorFabrica` na composição do agente (`montar_estoque_do_agente(..., regras_cadastro)`) | `infra/composicao.py`, `infra/mercadophone.py` |
| ERP simulado ([erp-mock.md](erp-mock.md)) | Contrato HTTP consumido por `ErpSimuladoAdapter` | `adapters/outbound/estoque/erp_simulado.py` |

Documentação operacional do ERP real (passo a passo de conexão, medições de latência, o que é escrito no ERP): [../mercadophone.md](../mercadophone.md). Painel no dia a dia: [../painel.md](../painel.md).

## Configuração (variáveis de ambiente / config da loja que afetam o módulo)

### Variáveis de ambiente (`backend/app/infra/settings.py`)

| Variável | Padrão | Efeito |
|---|---|---|
| `MERCADOPHONE_MCP_URL` | `https://platform.mercadophone.tech/mcp/platform/` | Servidor MCP (não é segredo) |
| `CHAVE_MESTRA_SEGREDOS` | vazio | Chave Fernet (segredo) que cifra as chaves por loja no banco (gerar: `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`). Sem ela (ou malformada) o cofre fica indisponível: salvar chave devolve 409 `cofre_indisponivel` e o ERP de **todas** as lojas fica desligado (cron pula, conferência devolve `NAO_CONFERIDO`, exportação do handoff falha tipada). **Perdê-la = todos colarem a chave de novo** |

Variáveis do cadastro por loja (spec 042): `CADASTRO_ERP_MODELO` (padrão vazio = usa o `LLM_MODEL` da conversa, spec 055) e `CADASTRO_ERP_TETO_DIARIO` (padrão 200); ver [cadastro-erp.md](cadastro-erp.md).

`MERCADOPHONE_API_KEY` **saiu das settings** (spec 025): nada em `app/` a lê (um teste varre o código). Só `scripts/migrar_chave_erp.py` a conhece, para a transição. `tests/conftest.py` ainda a zera por precaução.

### Config da loja (tabela `conexao_erp`, painel Configurações, seção "Conexão com o ERP")

| Campo | Padrão | Regra |
|---|---|---|
| `system_unit_id` | obrigatório | > 0; unidade do Mercado Phone |
| `filtro_loja` | vazio | Quando duas lojas dividem a mesma unidade; texto antes de `|` no campo `obs` do item; espaços nas pontas são removidos, vazio vira `None` |
| `ativo` | `false` | Liga o cron e a conferência ao vivo (o botão "Sincronizar agora" ignora) |
| `intervalo_min` | 15 | 5 a 1440 minutos |
| `exportar_handoff` | `false` | Liga a criação de cliente e orçamento no ERP no handoff |
| `usar_taxas_erp` | `true` | Liga a leitura das taxas do cartão do ERP (fluxo 11). Ausente no `PUT` = mantém o valor atual; `false` libera a grade. Só vale com a conexão salva |
| `provedor` | `mercadophone` | único valor aceito (validado no domínio e por CHECK no banco) |

### Constantes no código (não configuráveis por env)

| Constante | Valor | Onde |
|---|---|---|
| Cache do estoque | 60 s | `EstoqueResiliente.cache_ttl_s` |
| Tentativas / timeout / backoff | 3 / 3,0 s / 0,2 s x 2^n + jitter | `EstoqueResiliente` |
| Timeout da conferência ao vivo | 2,0 s | `estoque_ao_vivo.TIMEOUT_PADRAO_S` |
| Timeout HTTP do cliente MCP | 15 s | `ClienteMercadoPhone.timeout_s` |
| Repetições por rate limit | 3, esperas de 1 s (padrão) até 60 s | `cliente.py` |
| Tamanho máximo da página MCP | 300 | `LIMITE_MAXIMO_PAGINA` |
| Tamanho máximo do upload de planilha | 10 MB | `importacao.py::TAMANHO_MAXIMO` |
| Tolerância do vencimento do cron | 60 s | `TOLERANCIA_CRON_S` |

## Testes (onde estão e o que cobrem)

Em `backend/tests/` (as regras do projeto: nada chama API paga; o ERP real nunca é chamado nos testes automáticos, só o ERP simulado local, e o teste é pulado se estiver fora).

| Arquivo | Cobre |
|---|---|
| `unit/application/test_estoque_resiliente.py` | cache, TTL, retry, backoff, timeout, fallback `desatualizado`, erro não retentável |
| `unit/application/test_estoque_ao_vivo.py` | vendido/preço mudou/ERP fora/timeout/credencial recusada/sem conexão |
| `unit/application/test_sincronizar_estoque_erp.py` | sincronização, rejeição de leitura vazia, duplicados, falha mantém estoque, vencidas por unidade; taxas rodam depois do estoque (inclusive quando ele falha) e a falha delas não derruba o estoque |
| `unit/domain/test_taxas_erp.py`, `unit/application/test_sincronizar_taxas_erp.py` (spec 038) | classificação e regras do `montar_taxas_erp` (uma linha por regra), os quatro status de `SincronizarTaxasErp`, falha que não muda a tabela nem a flag, e a parcela de 12x batendo com a taxa do ERP |
| `unit/application/test_exportar_handoff_erp.py` | exportação, avisos, falha contida, edição de orçamento |
| `unit/application/test_conexao_erp.py`, `unit/domain/test_conexao_erp.py` | validação e `sincronizacao_vencida` |
| `unit/config/test_importar_vendedores_erp.py` | regras de criação/atualização/desativação de vendedores |
| `unit/adapters/test_mercadophone_{cliente,mapear,fonte,conferencia,pedido,vendedores}.py` | cliente MCP (SSE, rate limit, máscara da chave, allowlist), `item_cadastro`/`item_da_loja`/`linha_de_estoque`, paginação e `para_loja(filtro, regras)`, conferência com regras (pendente não é "vendido"), pedido, vendedores |
| `unit/adapters/mercadophone/test_para_loja_regras.py` e a fixture anonimizada `fixtures/mercadophone/laviola_2026_12_15.json` (spec 042) | Laviola (iPhones entram, Androids pendentes) e equivalência com o mapeamento antigo na loja demo; os demais testes do cadastro estão em [cadastro-erp.md](cadastro-erp.md) |
| `unit/application/test_puxar_taxas_erp.py` (spec 061: religa a opção, não toca no estoque, 409 sem conexão/chave), `unit/application/test_memoria_conexao_erp_taxas.py`, `unit/adapters/test_config_taxas_api.py` (também `erp_conectado` e a rota `puxar-erp`), `unit/infra/test_composicao_taxas_erp.py` (spec 038) | estado das taxas na conexão em memória, `GET/PUT /config/taxas` (origem, 409 `taxas_do_erp`) e a composição ligando a fonte do Mercado Phone às taxas |
| `contract/test_mercadophone_formas_pagamento.py` (+ fixtures `formas_pagamento_real.json` e `formas_pagamento_com_taxas.json`) | `list_payment_methods` com resposta gravada: a real da loja do hackathon (sem taxas) e uma no formato documentado com taxas |
| `unit/adapters/test_erp_simulado.py` | `ErpSimuladoAdapter` com ERP falso (`tests/erp_falso.py`, respx) |
| `unit/importacao/test_{importar,leitor,modelos}.py` | importação, leitura de células e planilhas, modelos gerados |
| `unit/infra/test_clientes_mercadophone_por_loja.py`, `test_worker_erp.py` | fábrica por loja (cada loja usa a sua chave, troca gera cliente novo, cache LRU, cofre indisponível, chave ilegível) e cron do worker |
| `unit/domain/test_credencial_erp.py`, `unit/application/test_credencial_erp.py`, `unit/adapters/test_cofre_fernet.py` | interpretação do que o dono colou, `GerenciarCredencialErp`, cofre Fernet |
| `unit/adapters/test_conexao_erp_api.py` | rotas da chave, testar com unidades e códigos, 409 `sem_chave`/`cofre_indisponivel`, `autenticacao_real` |
| `unit/scripts/test_mercadophone_smoke.py` | smoke só usa `list_*` |
| `contract/estoque_contrato.py` + `test_{erp_simulado,planilha,resiliente}_contrato.py` | **mesma suíte** para todos os adaptadores de `EstoquePort` |
| `integration/test_migration_0027.py` (as 4 colunas e o rollback) e `test_conexao_erp_sql.py` (`registrar_taxas`, desligar zera `taxas_do_erp`), `integration/test_credencial_erp_sql.py` (coluna não contém o texto colado), `test_migrar_chave_erp.py` (copia, idempotente, não sobrescreve), `test_conexao_erp_{sql,api}.py`, `test_sincronizacao_erp{,_api}.py`, `test_estoque_ao_vivo_sql.py`, `test_estoque_local_erp_id.py`, `test_exportar_handoff_erp_sql.py`, `test_vendedores_erp_{sql,api}.py`, `test_importacao{,_api}.py` | Postgres de teste (porta 5433), rotas HTTP e repositórios |
| `integration/test_erp_simulado_real.py` | `ErpSimuladoAdapter` contra o [ERP simulado](erp-mock.md) real em `localhost:8090` (pula se estiver fora) |
| `tests/mercadophone_falso.py` | servidor MCP falso usado pelos testes (responde também `list_payment_methods`) |
| `frontend/src/features/{configuracoes/erp-config.test.tsx,configuracoes/erp.test.ts,onboarding/passo-grade.test.tsx}` | opção "Usar as taxas do cartão do ERP", linha "Taxas do cartão" do relatório, grade só leitura com o selo e os avisos |

Comandos: `cd backend && uv run pytest -m "not integration" -n auto` (rápidos) ou `uv run pytest` (precisa do Postgres de teste).

### Scripts

| Script | Uso |
|---|---|
| `scripts/mercadophone_smoke.py` | `cd backend && uv run python scripts/mercadophone_smoke.py --email dono@loja.com [--unidade N] [--filtro-loja "Loja A"]... [--conferir N] [--database-url URL]`. **Só leitura**: acha a loja pelo e-mail do dono, abre a chave que ela guardou (precisa da `CHAVE_MESTRA_SEGREDOS` no `.env`), lista as unidades da chave (`list_my_stores`), lê o inventário uma vez (unidade padrão = a da conexão salva) e, por filtro, imprime lidos/importados/outra loja/descartes por motivo e duração; com `--conferir N` confere ao vivo os N primeiros itens. Não grava no banco, não imprime a chave. Saída 0 ok; 1 falha do ERP; 2 e-mail sem loja, loja sem chave, sem chave mestra ou chave ilegível. Usa dados reais do ERP da loja |
| `scripts/migrar_chave_erp.py` | `cd backend && uv run python scripts/migrar_chave_erp.py [--simular] [--database-url URL]`. Transição (uma vez, na VPS): grava a `MERCADOPHONE_API_KEY` do ambiente/`.env`, cifrada, em toda loja com `conexao_erp` e sem chave própria; quem já tem não é tocado. Saída 2 sem a variável, com valor não reconhecido ou sem chave mestra (nada gravado). Não imprime a chave |
| `scripts/cadastro_erp.py` | `cd backend && uv run python scripts/cadastro_erp.py --email dono@loja.com --ver` (também `--pendentes`, `--tipo-celular`, `--tipo-fora`, `--disponivel`, `--indisponivel`, `--confirmar ERP_ID`, `--confirmar-sugestoes [--sim]`, `--nao-celular ERP_ID`). Regras e fila de pendentes do cadastro; **não fala com o ERP**. Saída 0 ok, 2 uso errado, loja sem e-mail ou sem conexão, ou item que não dá para resolver. Detalhes em [cadastro-erp.md](cadastro-erp.md) |
| `scripts/gerar_modelos_xlsx.py` | `cd backend && PYTHONPATH=. uv run python scripts/gerar_modelos_xlsx.py`. Regera `docs/modelos/modelo-{troca,taxas,estoque}.xlsx` (sobrescreve) |

## Pegadinhas e dívidas técnicas

- **Não existe circuit breaker.** O brief e a conversa falam em "retry/circuit/cache", mas só há cache TTL + retry com backoff + timeout + fallback. Com o ERP simulado fora, cada busca gasta até 3 tentativas x 3 s mais esperas. Em produção isso é mitigado porque o `EstoqueResiliente` envolve o banco local, não o ERP.
- **`ErpSimuladoAdapter` não está ligado na composição de produção.** `montar_estoque_do_agente` usa `PlanilhaAdapter(FonteEstoqueLocalSql)`. O adaptador do ERP simulado só aparece em testes (contrato e integração). O nome `PlanilhaAdapter` engana: ele lê o `estoque_local` seja qual for a origem (planilha, painel ou sincronização do ERP).
- **Nomes de exceção duplicados.** Desde o M36 `ErpNaoConfigurado` existe só em `application/config/vendedores_erp.py` (herda de `ErroIntegracaoErp`; a de `estoque_erp.py` virou `LojaSemChaveErp`); `erros.py` ainda a importa com o alias `VendedoresErpNaoConfigurado`. `ErpCredencialInvalida` também existe duas vezes (`estoque/erp_simulado.py`, subclasse de `EstoqueIndisponivel`, e `vendedores_erp.py`). Fácil importar o errado.
- **Planilha e ERP se sobrescrevem.** (Desde a spec 058 a planilha e o `PUT /config/estoque` são recusados em loja com conexão ERP salva; o texto abaixo vale para o que a trava não cobre, como a loja que conecta o ERP depois de ter importado uma planilha.) `substituir` apaga todo o `estoque_local` da loja. Uma loja com conexão ERP **ativa** perde o estoque importado por planilha na próxima rodada do cron (até 15 min), e uma importação de planilha apaga o `erp_produto_id` das linhas, o que faz o handoff exportar **só o cliente** (aviso "SKU sem produto do ERP") até a próxima sincronização.
- **A conferência ao vivo grava no banco no meio da conversa** (`atualizar_linha` + `commit` da sessão do agente). Um SKU "vendido" é **removido** do `estoque_local`; só reaparece na próxima sincronização. Se o ERP devolver item sem preço por engano, o aparelho some até o cron.
- **Respostas de escrita do ERP não foram validadas no servidor real.** `pedido.py` documenta que `create_customer`/`create_estimate` foram conferidos só no `tools/list`; o id criado é lido de forma tolerante (`id` no topo, em `data` ou `item`). Dinheiro vai como `float` com 2 casas na borda do protocolo JSON (única exceção à regra de `Decimal`).
- **Estado global em módulo**: `_CHAVES_MASCARADAS` (cliente) e `_ja_avisou` (conferência) são `set` globais que nunca esvaziam; com uma chave por loja o `_CHAVES_MASCARADAS` cresce a cada chave vista no processo (dívida conhecida, poucas lojas; trocar a chave não tira a antiga do set). O cliente MCP guarda `_session_id` e `_proximo_id` sem proteção além do lock do `initialize`.
- **Cache do `EstoqueResiliente` sem limite nem invalidação.** O dict cresce por combinação de (loja, modelo, capacidade, cor) e o fallback devolve entrada **mesmo muito antiga** marcada `desatualizado`. Como o cache fica no objeto montado por turno (`montar_estoque_do_agente` cria um `EstoqueResiliente` novo a cada montagem), na prática o cache de 60 s só ajuda dentro de um mesmo turno, e `MetricasEstoque` não é lida por ninguém.
- **`GET /modelos/{tipo}` é público** (sem `loja_autorizada`) de propósito: é o modelo em branco. O resto do roteador de importação exige a sessão da loja.
- **`linha_de_item`** (`estoque_ao_vivo.py`) é exportada mas não é usada em código de produção (só aparece como definição); candidato a remoção.
- **Divergência de leitura do relatório**: `outra_loja` não entra em `descartados`, por desenho. Quem somar `importados + descartados` não chega a `lidos` quando há filtro de loja.
- **Ordem do gancho do handoff é frágil**: a exportação depende de a atribuição do vendedor já ter acontecido. A ordem é garantida só pela lista em `montar_gancho_handoff`/`criar_gancho_handoff`; inverter quebra o `codigo_erp` (o orçamento sai só com cliente).
- **Loja na mesma unidade lê duas vezes.** Duas lojas que dividem a unidade (com `filtro_loja`) passam a ler o inventário **uma vez cada**: a fábrica cria uma fonte nova por chamada, então `sincronizar_vencidas` (que agrupa por `(unidade, id(fonte))`) nunca junta lojas. A docstring ainda fala em leitura compartilhada; só vale com fontes que devolvem a mesma instância (testes). Também cada loja tem a sua sessão MCP.
- **`ultimo_status = chave_recusada` não é zerado ao salvar chave nova.** O backend só troca o status na próxima sincronização. A tela tira o aviso **localmente** ao salvar; ao recarregar a página o aviso volta até a próxima sincronização (manual ou do cron).
- **Chave `mpk_` não validada no ERP real.** `X-API-Key` e URL sem a barra final vêm da documentação do Mercado Phone. Se o servidor recusar, a loja vê "chave recusada" e deve colar o **link MCP** (caminho validado, token na query).
- **Chave mestra perdida ou trocada = todas as lojas em "chave recusada".** `CredencialIlegivel` vira um cliente que recusa tudo (`credencial_ilegivel`) e a sincronização grava `chave_recusada`; só colar a chave de novo resolve. Chave mestra **ausente** é outro caso: o cofre fica indisponível e o ERP some para todas (log de erro uma vez por processo), sem marcar `chave_recusada`.
- **Uma ida ao banco por uso do ERP** (ler e decifrar a credencial, sessão própria e curta), inclusive na conferência ao vivo de cada `confirmar_item`. O custo é pequeno perto da chamada ao ERP, mas é um acesso extra por turno com conexão ativa.
- **Entre o deploy do M36 e o `migrar_chave_erp.py` o ERP da Power não sincroniza** (loja sem chave é pulada; o estoque é mantido). A chave mestra tem de estar no `.env` **antes** do merge. Ver [../deploy-vps.md](../deploy-vps.md).
- **Chave só de leitura com `exportar_handoff` ligado**: o 403 do ERP vira `FalhaPedidoErp` "chave só de leitura" e o handoff segue (evento `erp_handoff` com falha). A tela recomenda "Somente leitura", então quem quer exportar precisa de chave com escrita.
- **A migration 0020 não copia nada do `.env`** de propósito (não pode depender do ambiente); o comando de transição é manual.
- **O formato real de `list_payment_methods` com taxas nunca foi visto (spec 038).** A loja do hackathon só tem `PIX` (duas) e `APARELHO`, todas sem `taxas`; o mapeamento (`mapear_forma_pagamento`) segue o formato documentado (`name`, `snAtivo`, `taxas: [{parcela, percentual}]`) e o contrato tem uma resposta gravada nesse formato, não uma real. Antes de ligar numa loja real (Achei, Laviola), faça uma leitura só de `list_payment_methods` com a chave dela e confira os nomes; o `scripts/mercadophone_smoke.py` ainda não lê as formas de pagamento.
- **Nome que não diz crédito, débito, "cartão" nem uma bandeira é ignorado sem aviso (spec 038).** Uma forma cadastrada como "Stone 12x" ou "Maquininha" some em silêncio (as palavras são constantes em `domain/taxas_erp.py`). Se o painel mostrar a tabela incompleta, o primeiro lugar a olhar é o nome das formas no ERP. O percentual do ERP é usado como está (a suposição é que seja o desconto da maquininha, o mesmo número da planilha).
- **O resultado das taxas só vai na resposta do "Sincronizar agora" (spec 038).** `SincronizarEstoqueErp._com_taxas` põe `taxas: {status, avisos}` no relatório devolvido, mas **não** em `conexao_erp.ultimo_relatorio`; o cron também não o grava. Quem recarrega a tela vê só `taxas_avisos` e `taxas_sincronizadas_em`, e o painel esconde a linha "Taxas do cartão" de "Ver detalhes" até a próxima sincronização manual.
- **A mesma `FontesErpMercadoPhone` serve estoque e taxas (spec 038).** Estoque e taxas pedem a fonte à mesma fábrica (`para_loja`) e leem com a mesma chave da loja; `SincronizarTaxasErp` recebe a fonte pela porta `FontesTaxasPorLoja`, e quem monta o sincronizador **sem** `fontes_taxas` (`montar_sincronizar_estoque_erp(session, fontes)`) simplesmente não sincroniza taxas, sem erro.
- **`PUT /config/erp` sem `usar_taxas_erp` mantém o valor atual (spec 038).** O campo é opcional de propósito (cliente antigo não desliga nem liga sem querer); só um `false` explícito libera a grade, e só um `true` explícito religa. Um cliente que mande sempre `true` por engano religa a trava na próxima sincronização.
- **A tabela do ERP pode deixar o checklist do onboarding pendente (spec 038).** O item `taxas` exige a Mastercard preenchida de 1x até `max_parcelas`; se o ERP só cadastrou até 12x e a loja aceita 18x, a aba continua com pendência ("Faltam taxas da Mastercard em N de M parcelas") e a grade, travada, não deixa o dono completar: ele precisa desligar a opção em Ajustes ou cadastrar as parcelas no ERP. O aviso do domínio ("O ERP não tem taxa de crédito para as parcelas ...") só cobre os buracos até a maior parcela que veio.
- **A taxa do ERP substitui a tabela inteira, inclusive o que o dono digitou (spec 038).** Na primeira sincronização com taxas, `salvar_taxas` apaga e reinsere; não há confirmação nem cópia. Desligar a opção depois deixa os valores do ERP na grade (não volta ao que o dono tinha).
- **A migration 0027 também estava planejada para a M46 (EQ-229) (spec 038).** Quem entrar depois na `main` precisa renumerar para o próximo livre e conferir o `down_revision`.
- **Descarte virou pendência (spec 042).** Quem lia o relatório esperando `sem_modelo`, `marca_nao_identificada`, `sem_capacidade` e `estado_nao_informado` em `por_motivo` agora os encontra em `pendentes_por_motivo` (como `modelo_incerto`, `marca_incerta`, `capacidade_incerta`, `estado_incerto`). `importados + descartados` continua sem chegar a `lidos`: faltam `outra_loja` **e** `pendentes`.
- **Leitura que importa zero por só ter pendentes é rejeitada (spec 042).** Uma loja que acabou de conectar e tem tudo pendente fica com `ultimo_status = erro` ("N aguardam a confirmação da loja") e o estoque anterior mantido até alguém classificar; a fila e os vistos já estão gravados. Não é falha do ERP.
- **Conferência ao vivo só remove por `indisponivel` ou `sem_quantidade` (spec 042).** Antes, qualquer descarte (inclusive sem preço) removia o SKU; agora preço ausente, pendente ou outro descarte deixam o dado local intacto ("não conferido").
- **O smoke usa as regras padrão (spec 042).** `mercadophone_smoke.py` não lê as regras guardadas da loja; os pendentes que ele mostra podem já ter sido resolvidos na loja real.
- **`oferta.motivo_nao_ofertavel` ficou sem uso em produção (spec 042)**: nada em `app/` o chama desde que `mapear_item` saiu; só `tests/unit/domain/test_oferta.py`. Candidato a remoção junto dos motivos que só ele gerava.
- **O botão de puxar liga a opção sem perguntar (spec 061).** Quem desligou "Usar as taxas do cartão do ERP" em Ajustes e depois clica em "Puxar taxas do ERP agora" volta a ter a grade travada pelo ERP (`usar_taxas_erp = true`), com a confirmação só quando as taxas atuais são da loja. O botão e a sincronização automática podem gravar ao mesmo tempo: cada leitura fecha numa transação e a última escrita vence, com os mesmos dados do ERP.

## Specs relacionadas

- [011-catalogo-cadastro](../specs/011-catalogo-cadastro/prd.md) — a conferência ao vivo (`EstoqueConferidoAoVivo`) unifica a cor antes de comparar e não regrava a cor crua do ERP (#252) ([tech-spec](../specs/011-catalogo-cadastro/tech-spec.md)).
- [024-negociacao-preco-seguro](../specs/024-negociacao-preco-seguro/prd.md) — linha opcional "Desconto máximo (%)" na planilha de taxas (`leitor.py`, `modelos_xlsx.py`) e `modelo-taxas.xlsx` regerado (#406) ([tech-spec](../specs/024-negociacao-preco-seguro/tech-spec.md)).
- [025-chave-erp-por-loja](../specs/025-chave-erp-por-loja/prd.md) — chave do Mercado Phone por loja, cifrada no banco (`credencial_erp`, migration 0020), fábrica de clientes por loja, testar com unidades, `chave_recusada`, comando de transição e smoke por `--email` (#419 a #423) ([tech-spec](../specs/025-chave-erp-por-loja/tech-spec.md)).
- [038-taxas-erp](../specs/038-taxas-erp/prd.md) — taxas da maquininha puxadas do ERP (tarefa EQ-144, subtarefas EQ-263 a EQ-267): `domain/taxas_erp.py`, `application/taxas_erp.py` (`SincronizarTaxasErp`, chamada por `SincronizarEstoqueErp`), `list_payment_methods` com taxas (`mapear_forma_pagamento`, `ler_formas_pagamento`), colunas novas em `conexao_erp` (migration 0027), 409 `taxas_do_erp`, grade só leitura e a opção em Ajustes ([tech-spec](../specs/038-taxas-erp/tech-spec.md)).
- [041-ajustes-visual](../specs/041-ajustes-visual/prd.md) — a tela "Conexão com o ERP" em Ajustes vira o painel `ErpPainel`: passo a passo de 4 passos (Chave, Testar, Unidade, Sincronizar) enquanto a chave ou a conexão não estão salvas e visão enxuta depois; só frontend, os mesmos endpoints e mensagens ([tech-spec](../specs/041-ajustes-visual/tech-spec.md)).
- [042-cadastro-erp-por-loja](../specs/042-cadastro-erp-por-loja/prd.md) — o cadastro do ERP do jeito de cada loja (tarefa EQ-296, subtarefas EQ-297 a EQ-305): `item_cadastro` + `traduzir` no lugar de `mapear_item`, fila de pendentes e vistos na sincronização, regras na conferência ao vivo, relatório com `pendentes` e `queda_forte`, migration 0029; documento próprio em [cadastro-erp.md](cadastro-erp.md) ([tech-spec](../specs/042-cadastro-erp-por-loja/tech-spec.md)).
- [049-telas-cadastro-erp](../specs/049-telas-cadastro-erp/prd.md) — `InventarioMercadoPhone.para_loja` passa a gravar `vistos.importados` (assinatura e chave do modelo dos aparelhos importados) e usa `descricao_sem_numeros` do domínio; o resto da spec (rotas, telas, alertas) está em [cadastro-erp.md](cadastro-erp.md) ([tech-spec](../specs/049-telas-cadastro-erp/tech-spec.md)).
- [055-correcoes-cadastro-erp](../specs/055-correcoes-cadastro-erp/prd.md) — a tradução do cadastro passa a mandar item com IMEI no nome para pendente (`modelo_com_imei` em `pendentes_por_motivo`) e a tirar a marca do começo do modelo; a sugestão da IA usa o modelo da conversa por padrão (tarefa EQ-424, subtarefas EQ-425 e EQ-426) ([tech-spec](../specs/055-correcoes-cadastro-erp/tech-spec.md)).
- [058-estoque-e-fotos-com-erp](../specs/058-estoque-e-fotos-com-erp/prd.md) — `PUT /config/estoque` e `POST /importar/estoque` (validar e aplicar) recusados com conexão ERP salva (`EstoqueVemDoErp`; detalhes em [config-loja.md](config-loja.md)); o painel mostra o quadro "Seu estoque vem do ERP" no onboarding, lendo `GET /cadastro-erp` ([tech-spec](../specs/058-estoque-e-fotos-com-erp/tech-spec.md)).
- [061-taxas-do-erp-e-sem-reuniao](../specs/061-taxas-do-erp-e-sem-reuniao/prd.md) — `PuxarTaxasErp`, `POST /config/taxas/puxar-erp`, `erp_conectado` no `TaxasSchema` e o quadro de origem das taxas no painel (EQ-466 e EQ-467) ([tech-spec](../specs/061-taxas-do-erp-e-sem-reuniao/tech-spec.md)).
