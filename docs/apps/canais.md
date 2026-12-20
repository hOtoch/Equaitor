# Canais (WhatsApp, Instagram, chat web, mídia e áudio)

> Código: `backend/app/adapters/inbound/evolution/`, `backend/app/adapters/inbound/instagram/`, `backend/app/adapters/inbound/http/{webchat,whatsapp,midias}.py`, `backend/app/adapters/outbound/{canal,midia,audio}/`, `backend/app/application/{canal,whatsapp,midia,audio_entrada,audio_saida}.py`

## Visão geral (para quem não é técnico)

"Canal" é o caminho por onde o cliente fala com a loja: o **WhatsApp**, o **chat web** (webchat, hoje usado **só pelo Simulador do painel**, com login; deixou de existir o chat público do site) e, no futuro, o **Instagram Direct**. Este módulo é a "recepção" e o "malote" do sistema:

- **Recepção (entrada).** Quando o cliente escreve, o canal entrega a mensagem a este módulo. Ele confere se a mensagem é legítima, transforma o formato de cada canal (que são todos diferentes) num formato único, guarda no banco e avisa a fila de que há trabalho a fazer. Ele **não responde**: quem responde é o worker do agente, em outro processo, depois de alguns segundos de silêncio do cliente (para juntar mensagens picadas).
- **Malote (saída).** Quando o agente (ou o vendedor, pelo painel) quer responder, o módulo pega a resposta e a entrega pelo canal certo: via Evolution API no WhatsApp, via "sinal em tempo real" (SSE) no chat web.
- **Áudio.** Se o cliente manda um áudio, o módulo transcreve (STT) para o agente entender. Se a loja deixou ligada a opção, a resposta volta **só em áudio** (nota de voz), nunca texto + áudio. Qualquer falha de áudio nunca derruba o atendimento: cai para texto.
- **Vendedor no celular.** Se o vendedor pegar o celular da loja e responder o cliente direto no WhatsApp, o sistema percebe (mensagem `fromMe` que não foi enviada por nós) e **silencia a IA** para aquele cliente, passando a conversa ao vendedor.

Analogia: o módulo é o balcão de uma portaria. Ele confere crachá (token/assinatura), traduz o recado para o idioma interno, anota no livro (idempotência: o mesmo recado não é anotado duas vezes) e toca a campainha do atendente (fila). Na saída, entrega a resposta no mesmo guichê por onde o cliente chegou.

## Responsabilidades

| Responsabilidade | Onde |
|---|---|
| Receber webhooks da Evolution (WhatsApp), validar token e normalizar o payload | `adapters/inbound/http/whatsapp.py`, `adapters/inbound/evolution/normalizar.py` |
| Decidir o que fazer com a mensagem do WhatsApp (cliente, vendedor no celular, eco da própria API) | `application/whatsapp.py` (`ProcessarMensagemWhatsApp`) |
| Chat web do Simulador (autenticado): receber mensagens/mídia e stream SSE das respostas; a sessão nasce em `http/simulador.py` | `adapters/inbound/http/webchat.py` |
| Persistir a entrada de forma idempotente, agendar o processamento e publicar no painel | `application/canal.py` (`ReceberMensagem`) |
| Enviar saída por WhatsApp/Evolution, webchat (barramento) e Instagram (esqueleto) | `adapters/outbound/canal/` |
| Registrar ids das mensagens enviadas pela API (para ignorar o eco `fromMe`) | `adapters/outbound/canal/enviadas.py` |
| Guardar/servir mídia (imagem/áudio) em disco | `application/midia.py`, `adapters/outbound/midia/disco.py`, `adapters/inbound/http/midias.py` |
| Transcrever áudio de entrada (STT) e sintetizar áudio de saída (TTS) | `application/audio_{entrada,saida}.py`, `adapters/outbound/audio/` |
| Normalizar webhook do Instagram e validar assinatura da Meta (funções puras, **sem rota**) | `adapters/inbound/instagram/` |
| Onboarding do WhatsApp da loja (QR code), número conectado e desvincular | `adapters/inbound/http/whatsapp.py` (`router_loja`), `application/whatsapp.py` (`ConectarWhatsApp`, `SituacaoWhatsApp`, `DesvincularWhatsApp`) |

## Arquivos (arquivo → papel)

| Arquivo | Papel |
|---|---|
| `backend/app/application/canal.py` | Tipos centrais: `Canal` (`webchat`/`whatsapp`/`instagram`), `TipoMensagem` (`texto`/`audio`/`imagem`), `MensagemEntrada`, `MensagemSaida`; portas `CanalPort`, `CanalComDigitando` (opcional, M27), `BarramentoMensagens`, `RepositorioConversas`, `EntradaPendente` (spec 031); caso de uso `ReceberMensagem` (reagenda a mensagem repetida que ainda não foi atendida) |
| `backend/app/application/whatsapp.py` | Portas do WhatsApp (`WhatsAppGateway`, `RegistroEnviadas`, `PausarIA`, `RepositorioMensagensDoCelular`, `NomesDeContatos`); `EventoMensagemWhatsApp`; `NaoSuportada` (vídeo, localização, contato, figurinha, reação; spec 031) e as portas `LeituraDaConversa`/`AvisarVendedor`; `ProcessarMensagemWhatsApp` (com `_nao_suportada`); `ConectarWhatsApp`; `SituacaoConexao` (`status` + `numero`), `SituacaoWhatsApp` e `DesvincularWhatsApp` (spec 051); helpers `nome_instancia`/`loja_da_instancia`/`id_externo_whatsapp` |
| `backend/app/application/midia.py` | Porta `ArmazenamentoMidia`; `ReceberMidia` (valida tipo e tamanho); erros `TipoMidiaNaoSuportado`, `MidiaGrandeDemais`, `MidiaNaoEncontrada` |
| `backend/app/application/audio_entrada.py` | Porta `STTPort`; `TranscreverAudio` (lê a mídia do armazenamento e transcreve); `FalhaTranscricao` |
| `backend/app/application/audio_saida.py` | Porta `TTSPort`; regra `deve_responder_em_audio`; `texto_para_fala` (limpeza e limite de 1200 caracteres); `ResponderEmAudio` |
| `backend/app/adapters/inbound/http/whatsapp.py` | `POST /webhooks/evolution` (token) e, na sessão da loja (gerente **ou admin geral**, spec 051), `GET .../whatsapp/status`, `POST .../whatsapp/conectar` e `POST .../whatsapp/desvincular` |
| `backend/app/adapters/inbound/http/webchat.py` | Rotas do chat web do Simulador sob `/lojas/{loja_id}/simulador` (mídia, mensagem, stream SSE), todas com `loja_autorizada`; recusa (404) sessão não registrada no Redis (`_exigir_sessao`). O arquivo manteve o nome `webchat.py`, o router tem tag `simulador` |
| `backend/app/adapters/inbound/http/midias.py` | `GET /midias/{nome}`: serve a mídia guardada |
| `backend/app/adapters/inbound/evolution/normalizar.py` | Função pura: payload `messages.upsert` da Evolution v2 -> `EventoMensagemWhatsApp`, `NaoSuportada(tipo)` (mídia que a IA não abre, de quem não é a própria loja) ou `Ignorado(motivo)` |
| `backend/app/adapters/inbound/instagram/normalizar.py` | Função pura: payload `instagram` da Graph API -> lista de `MensagemEntrada`/`Ignorado` |
| `backend/app/adapters/inbound/instagram/webhook.py` | `assinatura_valida` (HMAC-SHA256, `X-Hub-Signature-256`) e `responder_desafio` (GET de inscrição da Meta) |
| `backend/app/adapters/outbound/canal/evolution_api.py` | `EvolutionGateway`: cliente HTTP da Evolution API v2 (instância, QR, envio, mídia recebida) |
| `backend/app/adapters/outbound/canal/evolution.py` | `EvolutionAdapter` (`CanalPort` do WhatsApp) + `digitando(loja_id, destinatario, segundos)` (`CanalComDigitando`; chamado entre as partes de uma resposta longa, M27) |
| `backend/app/adapters/outbound/canal/webchat.py` | `WebChatAdapter` (`CanalPort` do webchat; `digitando` sem efeito) e `topico_webchat` |
| `backend/app/adapters/outbound/canal/instagram.py` | `InstagramAdapter` (`CanalPort` do Instagram; esqueleto, não ligado; `digitando` sem efeito) |
| `backend/app/adapters/outbound/canal/enviadas.py` | `RegistroEnviadasRedis` (produção) e `RegistroEnviadasMemoria` (testes) |
| `backend/app/adapters/outbound/midia/disco.py` | `ArmazenamentoMidiaDisco` (pasta `MIDIA_DIR`) |
| `backend/app/adapters/outbound/audio/stt_openai.py` | `STTOpenAI` (`gpt-4o-mini-transcribe`) |
| `backend/app/adapters/outbound/audio/tts_openai.py` | `TTSOpenAI` (`gpt-4o-mini-tts`, saída Ogg/Opus) |
| `backend/app/adapters/outbound/audio/{stt,tts}_fake.py` | `STTFake`/`TTSFake`: usados em todos os testes (nunca tocam a rede) |

Quem monta tudo isso: `backend/app/infra/composicao.py` (`criar_gateway_whatsapp`, `criar_canal_whatsapp`, `criar_transcritor`, `criar_resposta_em_audio`, `_criar_canais`) e `backend/app/infra/dependencias.py` (`get_processar_whatsapp`, `get_receber_mensagem`, `get_receber_midia`, `get_registro_enviadas` etc.). Ver [nucleo-backend.md](nucleo-backend.md).

## Entidades e dados

Este módulo não tem tabela própria; grava em tabelas de outros módulos (detalhes em [../database.md](../database.md)):

| Tabela | Uso por este módulo |
|---|---|
| `leads` | Um lead por `(loja_id, canal, telefone)` (UNIQUE `contato`). `telefone` guarda o id do contato no canal: telefone (WhatsApp), id da sessão (webchat, máx. 32 chars) ou id Instagram. Criado por `RepositorioConversas.obter_ou_criar` (`INSERT ... ON CONFLICT DO NOTHING`, seguro contra corrida entre as duas primeiras mensagens) com `etapa=novo_contato` e `dono=ia` |
| `conversas` | Uma conversa por lead (reaproveita a mais recente) |
| `mensagens` | Entrada (`autor=cliente`, `direcao=entrada`) e a saída do vendedor pelo celular (`autor=vendedor`, `direcao=saida`). **UNIQUE (`canal`, `id_externo`)** é a idempotência |
| `eventos` | `dono_mudou` com `origem=celular_da_loja` quando o vendedor responde pelo celular |

Mídia: arquivos em disco na pasta `MIDIA_DIR` (padrão `./.midias`, fora do git), nomeados `uuid4().hex.<ext>`. Extensões aceitas: jpg, png, webp, webm, ogg, mp3, m4a (`TIPOS_ACEITOS` em `application/midia.py`). Não há tabela de mídia: a `midia_url` fica na própria linha de `mensagens`.

### Formato normalizado da mensagem

Todo canal de entrada vira `MensagemEntrada` (`application/canal.py:42`, `@dataclass(frozen=True)`):

| Campo | Tipo | Significado |
|---|---|---|
| `loja_id` | UUID | Loja dona do canal |
| `canal` | `Canal` | `webchat`, `whatsapp` ou `instagram` |
| `id_externo` | str | Chave de idempotência por canal (ver tabela abaixo) |
| `remetente` | str | Id do contato no canal (telefone só com dígitos; id da sessão; id Instagram) |
| `tipo` | `TipoMensagem` | `texto`, `audio` ou `imagem` (bate com o CHECK de `mensagens.tipo`) |
| `texto` | str ou None | Texto (ou a legenda da mídia) |
| `midia_url` | str ou None | URL pública da mídia (nossa, `{API_PUBLICA_URL}/midias/<nome>`, ou externa no Instagram) |
| `recebida_em` | datetime | Instante da mensagem (`messageTimestamp` no WhatsApp, `timestamp` em ms no Instagram, "agora" no webchat) |

A saída é `MensagemSaida` (`loja_id`, `canal`, `destinatario`, `tipo`, `texto`, `midia_url` e, só na saída da IA, `perfil_versao_id`: a versão do perfil de atendimento que valia, gravada em `mensagens.perfil_versao_id`; spec 045) enviada pelo `CanalPort` do canal.

No WhatsApp existe um passo intermediário, `EventoMensagemWhatsApp` (`application/whatsapp.py`), com `de_mim` (fromMe), `nome` (pushName), `tipo_mime` e `baixar_midia`: a mídia só é baixada da Evolution depois, em `ProcessarMensagemWhatsApp._guardar_midia`.

### Idempotência

| Canal | `id_externo` | Observação |
|---|---|---|
| WhatsApp | `"{loja_id}:{id_whatsapp}"` (`id_externo_whatsapp`) | O prefixo `loja_id` existe porque a unicidade no banco é por canal, não por loja |
| Webchat | `"{loja_id}:{sessao}:{id_cliente}"` | `id_cliente` é escolhido pelo navegador e só é único dentro da sessão |
| Instagram | `mid` da mensagem | Ainda sem prefixo de loja (o `mid` é global da Meta) |

`RepositorioConversas.registrar_entrada` devolve `False` se a mensagem já existia; `ReceberMensagem` então **não agenda nem publica** nada. Resultado: reenvio de webhook pela Evolution, ou duplo clique no webchat, é inofensivo (no WhatsApp devolve `duplicada`; no webchat `nova=false`).

**Exceção desde a spec 031:** se a entrada repetida ainda **não foi atendida** (está depois do cursor `consumido_ate` da transcrição, consulta `EntradaPendente.entrada_pendente`), `ReceberMensagem` agenda a conversa de novo. É o caso da fila (Redis) que caiu entre gravar a mensagem e agendar: a 1ª vez nunca foi agendada e o reenvio do WhatsApp conserta. A repetida já atendida só é ignorada; se a consulta falha, agenda por garantia (o cursor impede resposta dupla). A resposta do webhook continua `duplicada`.

## Interfaces

### Rotas HTTP do escopo

| Método e rota | Handler | Auth | O que faz |
|---|---|---|---|
| `POST /webhooks/evolution` | `webhook_evolution` (`http/whatsapp.py`) | Token do webhook (`X-Webhook-Token` ou `?token=`), comparação em tempo constante; token vazio no ambiente **nunca** autoriza | Normaliza o payload; responde **200 a tudo** exceto 401. Corpo: `{"resultado": "processada"/"duplicada"/"eco"/"ignorada"}`. Fora do OpenAPI (`include_in_schema=False`) |
| `GET /lojas/{loja_id}/whatsapp/status` | `status_whatsapp` | `loja_autorizada_admin_altera` (gerente e admin geral; vendedor 403) | `{status, numero}`. `status`: `conectado`, `conectando`, `desconectado`, `inexistente`. `numero` (só dígitos, DDI+DDD+número) vem **só com `conectado`**, via `SituacaoWhatsApp`; nos outros estados é `null` e a Evolution nem é consultada pelo número. 404 loja; 502 Evolution fora |
| `POST /lojas/{loja_id}/whatsapp/conectar` | `conectar_whatsapp` | `loja_autorizada_admin_altera` | Cria a instância (se preciso, idempotente, reaplicando o webhook) e devolve o QR (`data:image/png;base64,...`) |
| `POST /lojas/{loja_id}/whatsapp/desvincular` | `desvincular_whatsapp` | `loja_autorizada_admin_altera` | Logout do número (`DesvincularWhatsApp`); idempotente; 200 `{"status": "desconectado", "numero": null}` (mesmo schema do status). 404 loja; 502 Evolution fora |
| `POST /lojas/{loja_id}/simulador/midias` | `enviar_midia` | Sessão da loja (`loja_autorizada`) | Upload multipart (`arquivo`); 201 `{midia_url}`; 413 acima do limite; 415 tipo não suportado. Lê no máximo limite+1 bytes para não carregar arquivos gigantes na memória. Não exige sessão do simulador, só o login da loja |
| `POST /lojas/{loja_id}/simulador/sessoes/{sessao}/mensagens` | `enviar_mensagem` | Sessão da loja | **202** `{conversa_id, nova}`. Corpo: `id_cliente`, `tipo`, `texto`, `midia_url` (texto exige `texto`; áudio/imagem exigem `midia_url`). **404** se a sessão não está registrada no Redis (nada é gravado nem enfileirado) |
| `GET /lojas/{loja_id}/simulador/sessoes/{sessao}/stream` | `stream` | Sessão da loja | SSE com as respostas do agente/vendedor para a sessão (assina o tópico `webchat:{loja_id}:{sessao}`). 404 se a sessão não está registrada |
| `GET /midias/{nome}` | `obter_midia` (`http/midias.py`) | Pública | Devolve a mídia; 404 se o nome é inválido ou inexistente. Cabeçalhos `X-Content-Type-Options: nosniff` e `Cache-Control: public, max-age=31536000` |

**Fim do chat público (M17).** Até o M16 o webchat era aberto ao cliente final (`/webchat/{loja_id}/...` e a página `/chat/<loja>`). No M17 o router `webchat.py` trocou o prefixo para `/lojas/{loja_id}/simulador`, passou a declarar `dependencies=[Depends(loja_autorizada)]` e as rotas públicas `GET /webchat/{loja_id}` (nome da loja) e `POST /webchat/{loja_id}/sessoes` foram **removidas** (hoje respondem 404). Quem criava a sessão agora é só `POST /lojas/{loja_id}/simulador/sessoes` ([onboarding.md](onboarding.md)), que registra `simulador:<loja>:<sessao>` no Redis; mensagem e stream numa sessão **não registrada** dão 404 (`_exigir_sessao` consulta `SessoesSimulador.e_simulador`). O `SessaoPath` (até 32 caracteres), o `id_externo` (`{loja}:{sessao}:{id_cliente}`) e o `remetente=sessao` não mudaram: leads e mensagens antigos do canal `webchat` seguem no banco e aparecem normalmente em Kanban e Conversas. A rota de depuração da sessão (`GET .../sessoes/{sessao}/depuracao`) vive em `http/simulador.py` ([painel-api.md](painel-api.md)). `PUBLICAS_COM_LOJA` saiu do teste `test_rotas_protegidas.py`: hoje **nenhuma** rota com `{loja_id}` é pública, e a varredura exige 401/403 em todas, inclusive as do chat.

Rota `GET /midias/{nome}` continua pública (o navegador do dono e o WhatsApp precisam abrir a URL sem cookie). Não existe rota de webhook do Instagram (ver Pegadinhas).

Rotas que **enviam** mensagem (resposta do vendedor, reset de conversa etc.) vivem em [painel-api.md](painel-api.md) e usam os mesmos `CanalPort`.

### Portas (Protocol) e adaptadores

| Porta | Definida em | Adaptadores |
|---|---|---|
| `CanalPort.enviar(MensagemSaida)` | `application/canal.py` | `EvolutionAdapter` (WhatsApp), `WebChatAdapter` (webchat), `InstagramAdapter` (Instagram, não registrado) |
| `CanalComDigitando.digitando(loja_id, destinatario, segundos)` (M27, `@runtime_checkable`) | `application/canal.py` | `EvolutionAdapter` (envia `composing` por `segundos`, em ms para o gateway); `WebChatAdapter` e `InstagramAdapter` têm um no-op. O orquestrador testa `isinstance(canal, CanalComDigitando)`: canal só com `enviar` segue só com a pausa |
| `BarramentoMensagens` (`publicar`/`assinar`) | `application/canal.py` | `BarramentoRedis` (pub/sub; ver [painel-api.md](painel-api.md)) |
| `RepositorioConversas` | `application/canal.py` | `RepositorioConversasSql` (`adapters/outbound/db/conversas.py`) |
| `WhatsAppGateway` | `application/whatsapp.py` | `EvolutionGateway` |
| `RegistroEnviadas` | `application/whatsapp.py` | `RegistroEnviadasRedis`, `RegistroEnviadasMemoria` |
| `PausarIA` | `application/whatsapp.py` | `PausarIAProvisorio` (`application/painel/pausar_ia.py`) |
| `RepositorioMensagensDoCelular`, `NomesDeContatos` | `application/whatsapp.py` | `RepositorioConversasSql` |
| `ArmazenamentoMidia` (`salvar`/`ler`) | `application/midia.py` | `ArmazenamentoMidiaDisco` |
| `STTPort.transcrever` | `application/audio_entrada.py` | `STTOpenAI`, `STTFake` |
| `TTSPort.sintetizar` | `application/audio_saida.py` | `TTSOpenAI`, `TTSFake` |

### Cliente da Evolution (`EvolutionGateway`)

| Método | Endpoint da Evolution | Observações |
|---|---|---|
| `criar_instancia` | `POST /instance/create` (instância `loja-<loja_id>`, `WHATSAPP-BAILEYS`); em 403 (já existe) `POST /webhook/set/<nome>` | Webhook configurado: só o evento `MESSAGES_UPSERT`, token no cabeçalho **e** na query |
| `status_conexao` | `GET /instance/connectionState/<nome>` | `open`->`conectado`, `connecting`->`conectando`, `close`->`desconectado`, 404->`inexistente` |
| `obter_qr` | `GET /instance/connect/<nome>` | |
| `desconectar` (spec 051) | `DELETE /instance/logout/<nome>` | Idempotente: 400 (já desconectada) e 404 (sem instância) contam como sucesso (conferido na Evolution v2.3.7). A instância e o webhook **ficam**, então o próximo Conectar gera QR na hora. Outra falha: `ErroGateway` |
| `numero_conectado` (spec 051) | `GET /instance/fetchInstances?instanceName=<nome>` | Lê `ownerJid` do primeiro item, tira o sufixo `@...` e fica só com dígitos; sem `ownerJid` ou resposta fora do formato: `None` |
| `enviar_texto` | `POST /message/sendText/<nome>` | Devolve o id da mensagem (`key.id`) |
| `enviar_audio` | `POST /message/sendWhatsAppAudio/<nome>` | URL ou base64; chega como nota de voz |
| `enviar_imagem` | `POST /message/sendMedia/<nome>` | Legenda no campo `caption` |
| `digitando` | `POST /chat/sendPresence/<nome>` (`composing`) | Desde o M27 é chamado por `_Turno._pausar_digitando` entre as partes de uma resposta longa (via `EvolutionAdapter.digitando`, que converte segundos em milissegundos) |
| `baixar_midia` | `POST /chat/getBase64FromMediaMessage/<nome>` | Decodifica base64 (aceita prefixo `data:`) |

Toda falha de rede, HTTP >= 400 ou resposta inesperada vira `ErroGateway(status)`; o `GET`/`POST` do painel traduz em 502.

## Fluxos principais

### Entrada e saída por canal (visão geral)

```mermaid
graph LR
  subgraph Entrada
    C1["Cliente no WhatsApp"] --> EV["Evolution API"]
    EV -- "POST /webhooks/evolution" --> WH["whatsapp.py (token)"]
    WH --> NZ["normalizar.py"]
    NZ --> PW["ProcessarMensagemWhatsApp"]
    C2["Dono no Simulador do painel (login)"] -- "POST /lojas/{id}/simulador/.../mensagens (202)" --> WC["webchat.py"]
    C3["Cliente no Instagram (futuro)"] -. "sem rota ainda" .-> IG["instagram/normalizar.py"]
  end
  PW --> RM["ReceberMensagem"]
  WC --> RM
  IG -.-> RM
  RM --> DB[("mensagens (UNIQUE canal+id_externo)")]
  RM --> Q["agendar -> fila arq (Redis)"]
  RM --> P["EventoMensagemNova -> painel (SSE)"]
  Q --> W["Worker: ProcessarConversa (agente.md)"]
  W --> CP["CanalPort.enviar"]
  CP --> EA["EvolutionAdapter -> EvolutionGateway -> Evolution -> WhatsApp"]
  CP --> WA["WebChatAdapter -> barramento -> SSE -> navegador"]
  CP -.-> IA["InstagramAdapter -> Graph API (nao registrado)"]
```

### WhatsApp: entrada de mensagem do cliente

```mermaid
sequenceDiagram
  participant E as Evolution
  participant H as webhook_evolution
  participant N as normalizar
  participant P as ProcessarMensagemWhatsApp
  participant G as EvolutionGateway
  participant M as ReceberMidia (disco)
  participant R as ReceberMensagem
  participant F as Fila arq
  E->>H: POST /webhooks/evolution (token)
  H->>N: normalizar(payload)
  alt Ignorado (grupo, status, evento outro, instancia desconhecida)
    H-->>E: 200 ignorada
  else NaoSuportada (video, localizacao, contato, figurinha, reacao)
    H->>P: processar(nao suportada): grava o marcador de texto, video/localizacao/contato vao ao vendedor, figurinha e reacao so abrem a conversa
    P-->>E: 200 processada, duplicada ou ignorada
  else EventoMensagemWhatsApp (fromMe=false)
    H->>H: loja existe?
    H->>P: processar(evento)
    opt imagem ou audio
      P->>G: baixar_midia(id)
      G-->>P: bytes + mime
      P->>M: salvar (valida tipo e tamanho)
      Note over P,M: falha aqui so loga e segue sem midia_url
    end
    P->>R: MensagemEntrada
    R->>R: obter_ou_criar lead/conversa; registrar_entrada
    alt nova
      R->>F: agendar(conversa_id)
      R-->>P: nova=True
      P-->>E: 200 processada
    else repetida
      P-->>E: 200 duplicada
    end
    P->>P: pushName -> nome do lead (so se vazio)
  end
```

O agendamento é um **debounce**: o worker só processa depois de `FILA_JANELA_S` (6 s por padrão desde a spec 022) sem mensagem nova da conversa. Detalhes em [atendimento-handoff.md](atendimento-handoff.md) e [nucleo-backend.md](nucleo-backend.md).

### WhatsApp: `fromMe` (vendedor respondendo pelo celular silencia a IA)

O webhook da Evolution traz **todas** as mensagens da instância, inclusive as que a loja mandou. `fromMe=true` pode ser (a) o eco de algo que a **nossa** API acabou de enviar (resposta da IA, aviso ao vendedor, mensagem do painel) ou (b) o vendedor digitando no aplicativo do celular da loja. O código distingue assim:

```mermaid
sequenceDiagram
  participant E as Evolution
  participant P as ProcessarMensagemWhatsApp._do_celular
  participant Reg as RegistroEnviadas (Redis, TTL 1 h)
  participant DB as conversas/mensagens
  participant Pa as PausarIA
  E->>P: evento de_mim=true
  P->>Reg: foi_enviada(loja, id)?
  alt ja registrado
    P-->>E: 200 eco
  else nao registrado
    P->>P: dorme WHATSAPP_ECO_GRACA_S (0,5 s)
    P->>Reg: foi_enviada(loja, id)? (de novo)
    alt apareceu
      P-->>E: 200 eco
    else continua desconhecido = vendedor
      P->>DB: guarda midia (se houver) e registrar_saida_vendedor (autor=vendedor, idempotente)
      alt ja existia
        P-->>E: 200 duplicada
      else nova
        P->>P: publica EventoMensagemNova (autor vendedor)
        P->>Pa: pausar_por_vendedor(loja, lead)
        Pa->>DB: lead.dono = vendedor (evento dono_mudou, origem celular_da_loja)
        P-->>E: 200 processada
      end
    end
  end
```

Pontos importantes:

- A espera de `graca_eco_s` existe porque o webhook pode chegar **antes** de `enviar_texto` devolver o id da mensagem para ser registrado (corrida). Custo: toda mensagem real do vendedor pelo celular espera 0,5 s no webhook.
- `EvolutionAdapter.enviar` registra o id devolvido pela Evolution em `RegistroEnviadas`. O aviso ao vendedor no handoff (`NotificarVendedorNoHandoff`) também registra; sem isso, o eco dessa mensagem criaria um "lead" com o número do vendedor.
- Com `dono = vendedor`, o worker (`ProcessarConversa.__call__`, `application/agente/processar_conversa.py:173`) marca as entradas como consumidas e **não responde**. Para a IA voltar, o vendedor usa "devolver" no painel (ver [atendimento-handoff.md](atendimento-handoff.md)).
- `PausarIAProvisorio` (`application/painel/pausar_ia.py`) só muda o dono: preserva `vendedor_id` se já houver, não gera resumo nem aviso. Se a conversa já está com `dono=vendedor`, não faz nada.

### Webchat (Simulador do painel)

```mermaid
sequenceDiagram
  participant B as Navegador
  participant A as API (simulador.py / webchat.py)
  participant R as ReceberMensagem
  participant W as Worker
  participant Bar as Barramento Redis
  B->>A: POST /lojas/{loja}/simulador/sessoes (cookie de login)
  A-->>B: 201 {sessao} (registrada no Redis)
  B->>A: GET .../simulador/sessoes/{sessao}/stream (SSE com cookie, fica aberto)
  A->>Bar: assinar webchat:{loja}:{sessao}
  opt midia
    B->>A: POST /lojas/{loja}/simulador/midias (multipart)
    A-->>B: 201 {midia_url}
  end
  B->>A: POST .../mensagens {id_cliente, tipo, texto|midia_url}
  A->>R: MensagemEntrada (canal webchat)
  R-->>A: conversa_id, nova
  A-->>B: 202
  W->>Bar: WebChatAdapter.enviar -> publicar {tipo, texto, midia_url, enviada_em}
  Bar-->>B: evento SSE
```

O stream não tem "id de evento" nem reenvio: se o navegador estiver desconectado quando a resposta é publicada, o pub/sub do Redis não guarda (a mensagem fica só no histórico do banco). Para ler o stream é preciso estar logado na loja **e** a sessão estar registrada no Redis.

**O stream não segura conexão do banco.** A rota (`webchat.py`, `stream`) só usa Redis (a checagem de login em `loja_autorizada` e `_exigir_sessao` via `get_sessoes_simulador`), sem sessão do banco: a aba aberta mantém apenas a assinatura do Redis. Antes do M17 o stream checava a loja no Postgres com `get_lojas_antes_do_stream` (`Depends(..., scope="function")`) porque, com o escopo padrão, cada aba prendia uma conexão do pool (5 + 10) e ~12 abas derrubaram a produção com 500 (2026-12-02); essa dependência hoje só é usada pelo SSE do painel (`/lojas/{loja_id}/eventos`). Ver [nucleo-backend.md](nucleo-backend.md).

### Mídia que a IA não abre (vídeo, localização, contato, figurinha, reação; spec 031)

**Visão leiga:** antes, quem mandava um vídeo ou a localização no WhatsApp ficava sem resposta nenhuma, porque o sistema descartava o que não sabia ler. Agora nada é descartado em silêncio: o vendedor é chamado para o que a IA não consegue ver, e uma figurinha de "oi" como primeira mensagem ainda é cumprimentada.

```mermaid
flowchart TD
  N["normalizar: videoMessage, ptvMessage, locationMessage, liveLocationMessage, contactMessage, contactsArrayMessage, stickerMessage, reactionMessage (e nao e fromMe)"] --> NS["NaoSuportada(tipo)"]
  NS --> PN["ProcessarMensagemWhatsApp._nao_suportada: obter_ou_criar lead e conversa; _situacao (dono_ia, primeira_mensagem)"]
  PN --> A{"acao_para_midia (domain/midia.py)"}
  A -- "IGNORAR (figurinha ou reacao no meio da conversa)" --> I["200 ignorada: nao grava nem agenda"]
  A -- "ATENDER (figurinha ou reacao como 1a mensagem)" --> R["grava o marcador e ReceberMensagem agenda: a IA cumprimenta"]
  A -- "TRANSFERIR (video, localizacao, contato com a IA)" --> R2["grava o marcador e ReceberMensagem agenda: o gancho midia_nao_suportada transfere sem LLM com a frase fixa"]
  A -- "AVISAR (video, localizacao, contato com o vendedor)" --> V["grava o marcador, mostra no painel (MensagemNova) e avisa o vendedor (avisar_sem_transferir); nao agenda turno"]
```

- O texto gravado é o marcador de `domain/midia.py` (`[cliente enviou um vídeo]` etc.), como `tipo="texto"`. O `id_externo` é o do WhatsApp (mesma idempotência).
- O normalizador não devolve `NaoSuportada` para mensagem `fromMe` (a loja mandando vídeo pelo celular continua `Ignorado`).
- `_situacao` lê o lead e as mensagens pelo `RepositorioPainelSql` (`leitura`); sem ela (testes), assume "a IA atende e não é a 1ª mensagem". O aviso ao vendedor usa `get_aviso_handoff` (`infra/dependencias.py`), com o gancho real de handoff (WhatsApp do vendedor e ERP).
- O webhook devolve `processada`, `duplicada` ou `ignorada` como para qualquer mensagem.

### Instagram (esqueleto, canal não ligado)

```mermaid
graph TD
  M["Meta: webhook instagram"] -.->|"ROTA NAO EXISTE"| X["(futuro) GET/POST /webhooks/instagram"]
  X -.-> V["assinatura_valida / responder_desafio (webhook.py)"]
  V -.-> N["normalizar(payload, loja_da_conta) (normalizar.py)"]
  N -.-> RM["ReceberMensagem (canal instagram, id_externo = mid)"]
  RM --> W["Worker -> CanalPort"]
  W -.->|"canal nao registrado"| IA["InstagramAdapter -> POST /v21.0/me/messages (Bearer token da loja)"]
```

Pontos do código existente:

- `normalizar` é função pura; devolve uma **lista** (um envelope pode trazer várias mensagens). Ignora: eco da própria conta (`is_echo`), mensagem apagada, não suportada, reação/leitura/postback, mensagem sem `mid`/`sender.id`, conta desconhecida (`loja_da_conta` devolveu `None`), anexo que não é imagem/áudio. Anexo com texto vira mídia com o texto como legenda; `midia_url` é a **URL da CDN da Meta** (não é baixada, e a Meta diz que expira; ver [../instagram.md](../instagram.md)).
- `InstagramAdapter.enviar`: texto vai direto; mídia vai por URL pública e a legenda segue como **segunda** mensagem de texto (a API não tem legenda de anexo). `messaging_type=RESPONSE` (janela de 24 h): falha fora da janela vira `ErroInstagram(codigo=...)`.
- Plano de ativação, permissões da Meta e prazos: [../instagram.md](../instagram.md).

### Áudio

```mermaid
graph TD
  subgraph "Entrada (STT)"
    A1["Cliente manda audio"] --> A2["Midia guardada em disco (MIDIA_DIR)"]
    A2 --> A3["Mensagem tipo audio, midia_url"]
    A3 --> A4["Worker: ProcessarConversa._transcrever"]
    A4 --> A5["TranscreverAudio: le a midia pelo nome"]
    A5 --> A6["STTOpenAI gpt-4o-mini-transcribe (language pt)"]
    A6 -->|"texto"| A7["Texto com prefixo vai ao LLM e e gravado em mensagens"]
    A6 -->|"FalhaTranscricao"| A8["Evento stt_falha; so havia audio? o codigo pede ao cliente que digite (sem LLM)"]
  end
  subgraph "Saida (TTS)"
    B1["Resposta pronta (texto)"] --> B2{"deve_responder_em_audio?"}
    B2 -->|"nao"| B3["Envia texto"]
    B2 -->|"sim"| B4["texto_para_fala: tira emoji e marcacao; maior que 1200 chars = None"]
    B4 -->|"None"| B3
    B4 --> B5["TTSOpenAI gpt-4o-mini-tts, opus"]
    B5 --> B6["Salva em MIDIA_DIR e devolve URL"]
    B6 --> B7["CanalPort.enviar tipo audio SO o audio, sem texto"]
    B5 -->|"falha"| B3
    B7 -->|"falha no envio"| B3
  end
```

**Regra de responder só em voz** (`application/audio_saida.py:48`, decidida pelo código, nunca pelo LLM): `ultima_entrada_foi_audio AND loja_ligada (perfil.responder_em_audio, padrão True) AND tts_disponivel`. A "última entrada" é a última mensagem do **lote** que o worker está processando (`ProcessarConversa._Turno.rodar`: `entradas[-1].tipo is AUDIO`). A decisão e as falhas (`_enviar_audio`, `processar_conversa.py:585`) pertencem ao agente ([agente.md](agente.md)); este módulo fornece `ResponderEmAudio` e as portas.

Como o áudio chega a cada canal na saída: no WhatsApp, `EvolutionAdapter` lê o arquivo em disco e envia em **base64** (`sendWhatsAppAudio`, nota de voz), porque a Evolution (em Docker) nem sempre alcança a URL local da API. No webchat, o evento SSE leva a `midia_url` e o front mostra um player. Detalhes de provedor, preço e voz: [../audio.md](../audio.md).

Entrada de áudio no WhatsApp: o `mimetype` vem como `audio/ogg; codecs=opus`; `ReceberMidia` normaliza (`normalizar_tipo`) para `audio/ogg`.

### Mídia em disco

```mermaid
graph LR
  U["Upload do webchat ou download da Evolution"] --> RM["ReceberMidia: tipo aceito? tamanho <= MIDIA_MAX_BYTES?"]
  RM -->|"nao"| E["415 / 413 (webchat) ou loga e segue sem midia (WhatsApp)"]
  RM -->|"sim"| D["ArmazenamentoMidiaDisco.salvar -> uuid4hex.ext"]
  D --> URL["midia_url = API_PUBLICA_URL/midias/nome"]
  URL --> GET["GET /midias/nome (publica, cache 1 ano)"]
  TTS["TTS gera audio"] --> D
```

`ArmazenamentoMidiaDisco.ler` só aceita nomes que casam com `[0-9a-f]{32}\.<ext conhecida>` (`disco.py:21`): não há path traversal e nada vem do cliente. A leitura é feita em thread (`asyncio.to_thread`).

## Integração com outros módulos

```mermaid
graph TD
  EV["Evolution API (infra)"] --> CAN["canais"]
  CAN --> FILA["fila arq/Redis (nucleo-backend)"]
  FILA --> AG["agente (ProcessarConversa)"]
  AG -->|"CanalPort.enviar, ResponderEmAudio, TranscreverAudio"| CAN
  CAN -->|"EventoMensagemNova"| PAI["painel-api (SSE do painel)"]
  PAI -->|"vendedor responde: CanalPort"| CAN
  CAN -->|"PausarIA"| HO["atendimento-handoff"]
  HO -->|"enviar_texto ao vendedor, RegistroEnviadas"| CAN
  FU["follow-up"] -->|"CanalPort.enviar"| CAN
  CFG["config-loja (responder_em_audio)"] --> AG
  CAN --> DB[("leads, conversas, mensagens")]
```

- **Agente** ([agente.md](agente.md)): consome as mensagens, usa `TranscreverAudio`, `ResponderEmAudio` e o mapa `canais: Mapping[Canal, CanalPort]`; levanta `CanalNaoConfigurado` se o canal da conversa não está no mapa.
- **Painel** ([painel-api.md](painel-api.md)): recebe os eventos `EventoMensagemNova` e envia as respostas do vendedor pelo mesmo `CanalPort` (WhatsApp e webchat; `montar_casos_painel` só registra esses dois).
- **Atendimento/handoff** ([atendimento-handoff.md](atendimento-handoff.md)): o aviso ao vendedor usa `WhatsAppGateway.enviar_texto` e `RegistroEnviadas`; o follow-up usa `CanalPort`.
- **Infra** ([infra.md](infra.md)): container da Evolution, `API_HOST_IP` e o webhook; a API roda no WSL junto com o Docker, então o webhook usa o `host-gateway` padrão do compose (o `infra/dev.sh up` não descobre mais o IP do Windows; `API_HOST_IP` só para uma API fora do host do Docker).

## Configuração

| Variável (`Settings`, `backend/app/infra/settings.py`) | Padrão | Efeito |
|---|---|---|
| `EVOLUTION_API_URL` | `http://localhost:8080` | Base da Evolution |
| `EVOLUTION_API_KEY` | `troque-esta-chave` | `apikey` global enviada em todo request à Evolution |
| `EVOLUTION_WEBHOOK_URL` | `http://host.docker.internal:8000/webhooks/evolution` | URL do webhook **vista de dentro do container** da Evolution |
| `EVOLUTION_WEBHOOK_TOKEN` | `troque-este-token` | Segredo do webhook (cabeçalho `X-Webhook-Token` ou `?token=`) |
| `WHATSAPP_ECO_GRACA_S` | `0.5` | Espera antes de tratar um `fromMe` desconhecido como vendedor |
| `API_PUBLICA_URL` | `http://localhost:8000` | Prefixo das `midia_url` geradas pela API e reconhecimento de mídia "nossa" no envio |
| `MIDIA_DIR` | `./.midias` | Pasta das mídias (relativa ao cwd) |
| `MIDIA_MAX_BYTES` | `10485760` (10 MB) | Limite por arquivo |
| `OPENAI_API_KEY` | vazio | Vazia: STT falha (cliente é convidado a digitar) e o TTS nem é criado (`criar_resposta_em_audio` devolve `None`) |
| `STT_MODEL` | `gpt-4o-mini-transcribe` | Modelo de transcrição |
| `TTS_MODEL` / `TTS_VOZ` | `gpt-4o-mini-tts` / `cedar` | Modelo e voz do TTS |
| `FILA_JANELA_S` | `6` | Debounce entre a mensagem e o processamento (ver [atendimento-handoff.md](atendimento-handoff.md)) |
| `MENSAGEM_PARTE_LIMITE` | `200` | Caracteres a partir dos quais a resposta de texto da IA sai em até 4 mensagens (M27; 300 e 3 até a spec 066; ver [agente.md](agente.md)) |
| `MENSAGEM_PAUSA_S` | `1.5` | Pausa e "digitando..." entre as partes (M27) |

Configuração da loja: `responder_em_audio` (perfil da loja, padrão `True`; ver [config-loja.md](config-loja.md)). Não há variáveis de ambiente para o Instagram (token por loja, app secret e verify token ainda não existem em `Settings`).

## Testes

| Arquivo | Cobre |
|---|---|
| `backend/tests/unit/adapters/test_evolution_normalizar.py` | Payloads da Evolution: texto, imagem, áudio, documento, envelopes, grupos, status, LID, `fromMe`, ignorados e, na spec 031, vídeo, localização, contato, figurinha e reação como `NaoSuportada` (fixtures `video.json`, `localizacao.json`, `contato.json`) |
| `backend/tests/unit/adapters/test_evolution_gateway.py` | Cliente HTTP da Evolution com transporte simulado (instância, QR, envios, base64, erros, `desconectar` e `numero_conectado`) |
| `backend/tests/unit/adapters/test_whatsapp_loja_api.py` | Rotas da loja (`status` com `numero`, `conectar`, `desvincular`; 404, 502; admin geral conecta, com `autenticacao_real`) |
| `backend/tests/unit/adapters/test_evolution_adapter.py` | `EvolutionAdapter`: texto/áudio/imagem, base64 para mídia nossa, registro do id enviado |
| `backend/tests/unit/adapters/test_webchat_adapter.py` | Publicação no tópico do webchat |
| `backend/tests/unit/adapters/test_canal_digitando.py` | `EvolutionAdapter.digitando` (segundos → ms), no-op do webchat e do Instagram e o teste de conformidade com `CanalComDigitando` (M27) |
| `backend/tests/unit/adapters/test_instagram_{normalizar,webhook,adapter}.py` | Normalização, HMAC/desafio e envio ao Instagram (fixtures e `httpx.MockTransport`) |
| `backend/tests/unit/adapters/test_midia_disco.py`, `test_stt_openai.py`, `test_tts_openai.py` | Disco (nomes, traversal), STT e TTS com HTTP simulado |
| `backend/tests/unit/application/test_whatsapp_conexao.py` | `SituacaoWhatsApp` (número só quando conectado) e `DesvincularWhatsApp` |
| `backend/tests/unit/application/test_canal.py`, `test_whatsapp.py`, `test_midia.py`, `test_audio_entrada.py`, `test_audio_saida.py` | Casos de uso com fakes: idempotência, eco, vendedor pelo celular, mídia que falha, regra de áudio, `texto_para_fala` |
| `backend/tests/integration/test_evolution_webhook_api.py` | Webhook ponta a ponta (token, Postgres) |
| `backend/tests/integration/test_chat_simulador_api.py`, `test_webchat_midia_api.py` | Rotas do chat do Simulador (401 sem login, 404 em sessão não registrada sem enfileirar, rotas `/webchat` antigas removidas), SSE e upload |
| `backend/tests/integration/test_registro_enviadas_redis.py` | Registro de enviadas no Redis |

Nenhum teste chama OpenAI ou Evolution reais (`STTFake`/`TTSFake`, transportes simulados), conforme a regra 6 do `CLAUDE.md`.

## Pegadinhas e dívidas técnicas

- **Instagram não está ligado.** Existem `normalizar`, `assinatura_valida`, `responder_desafio` e `InstagramAdapter`, mas **não há rota** `/webhooks/instagram`, nem token/app secret em `Settings`, nem o adaptador nos mapas `canais` (`_criar_canais`, `montar_casos_painel`). Hoje uma conversa `instagram` quebraria com `CanalNaoConfigurado` e o follow-up pularia o lead em silêncio (`canal is None -> False`). Download da mídia (URL da CDN expira) e conta ↔ loja também faltam. Plano em [../instagram.md](../instagram.md).
- **`PausarIAProvisorio` no lugar do handoff completo.** O `fromMe` pausa a IA só trocando o dono (`dependencias.py`, docstring: "sera religada ao handoff (#32)"); não atribui vendedor, não gera resumo e não avisa ninguém.
- **O "digitando..." só aparece entre as partes (M27).** `EvolutionAdapter.digitando` deixou de ser código morto, mas só é chamado entre a 1ª e as demais partes de uma resposta longa; a 1ª parte (e toda resposta curta) sai sem o indicador. A pausa é `MENSAGEM_PAUSA_S` (1,5 s); falha no indicador é só log (`log.warning`) e a conversa segue. No simulador (webchat) não há indicador: as partes aparecem em sequência, com a mesma pausa.
- **A assinatura de `EvolutionAdapter.digitando` mudou (M27):** de `duracao_ms: int` para `segundos: float`. O `WhatsAppGateway.digitando` continua em milissegundos.
- **Resposta partida chega como várias saídas.** Cada parte é uma `MensagemSaida` própria, registrada em `mensagens` e publicada no painel; o histórico do painel e o eco `fromMe` (`RegistroEnviadas`) enxergam N mensagens, não uma. Áudio e o resumo do pedido nunca são partidos.
- **Webchat sem reenvio.** O chat agora é autenticado (M17), então o consumo de LLM pago por anônimos acabou; sobra `GET /midias/{nome}` público. SSE por Redis pub/sub não reentrega: mensagem publicada com o navegador desconectado só aparece no histórico do painel. Não há limite de taxa nas rotas do chat (um login válido pode mandar quantas mensagens quiser).
- **Cookie e `{sessao}` no mesmo nome.** O parâmetro do cookie em `sessao_atual` chamava-se `sessao` e colidiria com o `{sessao}` do caminho das rotas do chat; virou `token` com `Cookie(alias="sessao")` (o cookie continua `sessao`). Ao criar dependência nova de cookie, não reutilize o nome de um parâmetro de caminho.
- **Leads de sessões antigas.** Sessões públicas anteriores ao M17 não estão registradas no Redis: não entra mais mensagem por elas, mas os leads e mensagens do canal `webchat` ficam no banco.
- **O tipo do arquivo vem do `Content-Type` declarado** pelo cliente (`ReceberMidia` não inspeciona o conteúdo). O servidor entrega com o tipo derivado da extensão e `nosniff`, o que mitiga, mas não valida que o arquivo é mesmo uma imagem/áudio.
- **Mídia sem retenção.** Nada apaga arquivos de `MIDIA_DIR` (cresce para sempre) e a pasta é local do processo: com mais de um servidor de API/worker é preciso volume compartilhado (ver [infra.md](infra.md)). O cache `max-age=31536000` depende de os nomes serem imutáveis (são).
- **Tipos de mídia do WhatsApp são limitados.** Só texto, imagem, áudio e documento (este vira o texto `[documento recebido: nome]`, sem baixar o arquivo). Desde a spec 031, vídeo, localização, contato, figurinha e reação **não são mais descartados** (viram `NaoSuportada`; ver "Mídia que a IA não abre" abaixo): o cliente recebe a frase "Vou chamar alguém da equipe pra ver isso com você." e a conversa vai ao vendedor (vídeo, localização, contato); figurinha e reação só recebem resposta quando são a 1ª mensagem. Mídia que falha ao baixar vira mensagem **sem** `midia_url` (a IA vê um áudio/imagem sem conteúdo; no áudio cai no pedido para digitar). No Instagram, reação continua ignorada.
- **Eco e janela de 1 h.** `RegistroEnviadasRedis` guarda o id por `TTL_PADRAO_S = 3600`. Um webhook de eco atrasado além de 1 h (por exemplo, a Evolution reenviando depois de ficar fora) seria tratado como "vendedor falou no celular" e pausaria a IA. A janela de 0,5 s (`graca_eco_s`) também é uma corrida aceita, não eliminada.
- **Webhook responde 200 a tudo** (exceto token errado) para evitar reenvio; a exceção é só a autenticação (401) e o payload ignorado. Um erro interno não tratado ao processar (ex.: Postgres fora) sobe como 500 e a política de reenvio fica por conta da Evolution (não verificado no código; confira o comportamento dela antes de depender disso). O token pode vir na query (`?token=`), que tende a aparecer em logs de proxy.
- **Padrões de segredo versionados:** `EVOLUTION_API_KEY=troque-esta-chave` e `EVOLUTION_WEBHOOK_TOKEN=troque-este-token` são os defaults em `settings.py` e `.env.example`; produção precisa sobrescrevê-los (o token vazio é recusado, mas o padrão "troque-este-token" é aceito).
- **Preços e versão da Graph API** (`VERSAO_GRAPH_PADRAO = "v21.0"`, `TTSOpenAI`/`STTOpenAI` com preços de referência no docstring) são de memória do projeto e precisam ser conferidos antes de ir para produção, conforme os próprios comentários.
- **A Evolution guarda o último número mesmo desconectada (spec 051).** `ownerJid` continua preenchido com a instância em `close`; por isso `SituacaoWhatsApp` só chama `numero_conectado` com o status `conectado` e devolve `numero = None` nos outros. Quem usar `numero_conectado` direto precisa da mesma cautela.
- **Todo fake de `WhatsAppGateway` precisa de `desconectar` e `numero_conectado` (spec 051).** A porta ganhou os dois métodos; fakes de teste que a implementam (ex.: o de `test_evolution_webhook_api.py`) foram ajustados, e um fake novo sem eles quebra o mypy.
- **Desvincular é logout, não apagar.** A instância `loja-<uuid>` e o webhook continuam na Evolution (`DELETE /instance/delete` fica fora do escopo); nada é gravado no nosso banco e nada audita quem desvinculou ou conectou (o admin geral agora pode).
- **A tela segue por polling, sem webhook `CONNECTION_UPDATE`.** O painel consulta o status a cada 3 s e renova o QR a cada 20 s por até 2 min (ver [frontend.md](frontend.md#featureswhatsapp-conexão-do-whatsapp)); se a Evolution de produção não gerar QR por outro motivo (versão do WhatsApp Web, por exemplo), é outra investigação (questão em aberto do PRD da spec 051).
- **Loja não liberada fica muda no WhatsApp**: a mensagem entra (lead, conversa e Kanban), mas a IA não responde e o vigia não manda "Recebi sua mensagem"; o vendedor pode assumir pelo painel. Ver [onboarding.md](onboarding.md).
- **WhatsApp oficial:** o canal usa a Evolution (não oficial, via QR/Baileys). A migração para a Cloud API da Meta é só estudo de custo/plano: [../whatsapp-oficial.md](../whatsapp-oficial.md).
- **Rota SSE nunca usa dependência de banco com escopo de requisição** (`get_lojas`, `get_session`): o stream do chat do Simulador não usa banco (só Redis) e o do painel usa `get_lojas_antes_do_stream` (escopo `function`); uma rota de stream nova com `get_lojas` volta a esgotar o pool com ~12 abas. Detalhes em [nucleo-backend.md](nucleo-backend.md).
- **O marcador de mídia aparece para o cliente e o vendedor como mensagem de texto (spec 031).** `[cliente enviou um vídeo]` é uma mensagem comum no painel e na transcrição; o vídeo em si **não** é baixado nem guardado. Quem quiser ver o arquivo precisa abrir o WhatsApp.
- **Figurinha e reação no meio da conversa são descartadas sem rastro (spec 031).** Nada é gravado, então o vendedor e o painel não as veem; só valem como "primeira mensagem" (a IA cumprimenta).
- **Falha no aviso ao vendedor não derruba a mensagem (spec 031).** Com o vendedor atendendo, `_registrar_e_avisar` grava e mostra a entrada primeiro e só então avisa; se o aviso falhar, só há log.

## Specs relacionadas

- [002-identidade-equaitor](../specs/002-identidade-equaitor/prd.md) — rota pública `GET /webchat/{loja_id}` com o nome da loja para o chat público (issue #135; rota removida na 004 e, depois, a porta que a servia; [tech-spec](../specs/002-identidade-equaitor/tech-spec.md)).
- [003-onboarding-guiado](../specs/003-onboarding-guiado/prd.md) — chat público mudo em loja não liberada e sessão autenticada do simulador (#147, #148) ([tech-spec](../specs/003-onboarding-guiado/tech-spec.md)).
- [004-simulador-depuracao](../specs/004-simulador-depuracao/prd.md) — chat web autenticado sob `/lojas/{id}/simulador` e fim das rotas públicas `/webchat/...` (#159) ([tech-spec](../specs/004-simulador-depuracao/tech-spec.md)).
- [015-troca-sem-repeticao](../specs/015-troca-sem-repeticao/prd.md) — resposta em até 3 mensagens com `CanalComDigitando.digitando` e pausa entre as partes (#301, M27) ([tech-spec](../specs/015-troca-sem-repeticao/tech-spec.md)).
- [031-primeira-mensagem-garantida](../specs/031-primeira-mensagem-garantida/prd.md) — `NaoSuportada` no normalizador e em `ProcessarMensagemWhatsApp`, mensagem repetida pendente reagenda (`EntradaPendente`), conversa única por lead ([tech-spec](../specs/031-primeira-mensagem-garantida/tech-spec.md)).
- [051-qr-whatsapp](../specs/051-qr-whatsapp/prd.md) — `desconectar` e `numero_conectado` na porta `WhatsAppGateway`/`EvolutionGateway`, `SituacaoWhatsApp`, `DesvincularWhatsApp`, `numero` no status, rota `desvincular` e o admin geral conectando (EQ-378) ([tech-spec](../specs/051-qr-whatsapp/tech-spec.md)).
