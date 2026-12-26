# Painel: guia de uso no dia a dia

> Para quem é: o **dono da loja** e o **time de vendas**. Este guia explica cada tela do painel, para que serve cada item e como fazer as tarefas do dia a dia, passo a passo. Cada tela termina com um pequeno bloco técnico para quem mantém o sistema.
>
> Documentos técnicos relacionados: [apps/frontend.md](apps/frontend.md) (como o painel é construído) e [apps/painel-api.md](apps/painel-api.md) (o que o servidor entrega ao painel). Índice geral: [index.md](index.md).

## Em uma frase

O agente de IA atende os clientes da loja (WhatsApp e chat web); o **painel** é onde você acompanha esses atendimentos, assume uma conversa quando quiser, ajusta as regras da loja e vê como a IA está se saindo. **Preço, troca, parcelas, desconto e etapa do funil são calculados pelo sistema com regras fixas**; a IA só conversa. Por isso, mudar uma regra no painel vale já na **próxima mensagem** de qualquer cliente.

## Como entrar e se movimentar

1. Abra o endereço do painel: quem ainda não entrou vê a **página de apresentação** da EquAItor (veja "Tela: Página inicial" abaixo) e clica em **Entrar** para chegar ao login; quem já está logado cai direto no painel. Informe **e-mail e senha**. Não existe cadastro público: o acesso é criado pelo time técnico, que entrega uma **senha provisória**.
2. No primeiro acesso (senha provisória) o painel leva direto para **Trocar senha**; só depois libera o resto. Se a loja ainda não enviou o onboarding, depois de trocar a senha o painel **abre direto no Onboarding** (a entrada `/inicio` também leva para lá); as demais lojas vão para o **Hoje**.
3. A **barra lateral** à esquerda tem **seis itens** no dia a dia (a loja que ainda não enviou o onboarding vê também **Minha loja**, no topo). Isso vale para o **gerente**; o **vendedor** vê só **Hoje** e **Conversas** (ver "Gerente e vendedor: cada um com o seu login", logo abaixo):

| Item do menu | Para que serve |
|---|---|
| Minha loja | **Só aparece enquanto a loja não enviou o onboarding** (e nunca para o admin): responder sobre o negócio, preencher as regras da loja (em capítulos) e enviar para a equipe. Depois do envio o item some do menu e o mesmo caminho fica em **Ajustes > Minha loja**. |
| Hoje | A tela de abertura: números do dia, quem está esperando por você, quem atende (IA ou equipe) e o funil. |
| Conversas | Os mesmos clientes em duas visões: **Quadro** (o funil por etapa, o antigo Kanban) e **Lista** (a caixa de entrada para ler, assumir e responder). Cada conversa mostra o dia em que começou e há um **filtro de período** para as duas visões. Tem o botão **Testar a IA**. Com conversas esperando por você, o menu mostra um **número** ao lado do nome ("3 precisam de você") e o título da aba do navegador também ("(3) Conversas · EquAItor"). |
| Desempenho | Números e gráficos do atendimento da IA. |
| Estoque | Os aparelhos que o ERP mandou e o sistema ainda não soube classificar, as regras da loja e a correção dos que já entraram (ver [Tela: Estoque](#tela-estoque-estoque-erp)). |
| Erros apontados | Os erros da IA que a sua loja apontou e o que a equipe EquAItor decidiu (ver [Tela: Erros apontados](#tela-erros-apontados-erros-apontados)). |
| Lojas | **Só aparece para o admin da plataforma** (o dono da loja não vê): lista as lojas, libera/suspende a IA, cria loja e redefine senha (ver [Tela: Lojas](#tela-lojas-lojas-só-admin)). |
| Qualidade da IA | **Só aparece para o admin da plataforma** (o dono da loja não vê): o boletim diário da IA nas conversas reais de todas as lojas. |
| Eval da IA | **Só aparece para o admin da plataforma**: rodar o eval da IA, conferir o juiz e decidir cada caso (ver [Tela: Eval da IA](#tela-eval-da-ia-eval-só-admin)). |
| Erros apontados (admin) | **Só aparece para o admin da plataforma**, com o número de apontamentos **pendentes** ao lado: a fila dos erros que as lojas apontaram, para decidir e escrever regras (ver [Tela: Erros apontados da equipe](#tela-erros-apontados-da-equipe-apontamentos-só-admin)). |
| Ajustes | Uma grade de blocos, em três grupos, com o estado de cada ajuste à vista (voz da IA, horário da IA, **horário da loja**, regras da equipe, follow-up, retorno da IA, indicação, conexão com o ERP, **WhatsApp**, Minha loja, comandos de teste e **Equipe e acessos**); cada bloco abre o seu painel. No topo, o botão **Testar a IA** (Simulador). |
| (rodapé) Trocar senha | Mudar a sua senha. |
| (rodapé) Tema escuro / Tema claro | Alternar a aparência do painel. A escolha fica salva neste navegador; **sem escolha, o painel abre no tema escuro** (não depende mais do tema do seu computador ou celular). A barra lateral e a tela de login ficam sempre no escuro, mesmo no tema claro. |
| (rodapé) Sair | Encerrar a sessão. |
| (rodapé) Recolher menu / Expandir menu | Só no computador: encolhe a barra para mostrar só os ícones (passe o mouse para ver o nome). A escolha também fica salva neste navegador. |

### Gerente e vendedor: cada um com o seu login

Cada pessoa da loja entra com o **próprio e-mail e senha**, e o login tem um **papel**:

| Papel | O que vê e faz |
|---|---|
| **Gerente** | Tudo: o dia a dia (Hoje, Conversas, Desempenho, Erros apontados) e Ajustes. É o login que a loja já tinha (as lojas antigas viraram gerente sozinhas, sem ninguém fazer nada). Pode **dar e tirar acessos** em Ajustes > Equipe e acessos. |
| **Vendedor** | Só **Hoje** e **Conversas** (o menu mostra só esses dois). Vê **as conversas dele**, as que a IA ainda atende e **ainda não têm vendedor** e as que **aguardam um vendedor** e ninguém assumiu; **não vê** a conversa de outro vendedor. Assume, responde, devolve, move de etapa no Quadro e **aponta erro da IA** nas conversas que vê. Não vê Ajustes, Desempenho, Minha loja nem **Testar a IA**, não edita nem retira apontamento e não usa **Resetar conversa**. |

- Depois de entrar, o vendedor cai em **Conversas**. Se ele digitar o endereço de uma tela que não é dele (ex.: `/configuracoes`), o painel o leva de volta para Conversas, e o servidor também recusa a chamada.
- **Quem atende vem do login.** O campo **Atendendo como** saiu: ao clicar em **Assumir conversa**, a conversa fica com quem está logado. O vendedor assume como ele mesmo. O **gerente** assume pelo vendedor ligado ao login dele; se ainda não houver, o sistema cria **na primeira vez** um vendedor com o nome do gerente (ou "Gerente"), com **0%** de distribuição (fica fora do rodízio de clientes novos) e o liga ao login. Esse vendedor aparece em Minha loja > Vendedores, onde o gerente pode pôr um percentual se também vende.
- O nome (ou o e-mail) de quem está logado aparece no rodapé do menu.
- Conversa de outro vendedor aberta por endereço ou pela API dá **"não encontrada"** (não revela que existe), e o tempo real (SSE) do vendedor também não traz o conteúdo das conversas alheias.

**Se você é o admin da plataforma** (login sem loja, criado pelo time técnico com `scripts/admin.py`), o painel funciona diferente:

- Depois do login (e da troca da senha provisória) você cai em **Lojas**. O menu mostra só **Lojas**, **Qualidade da IA**, **Eval da IA** e **Erros apontados** (a fila, com o contador de pendentes) enquanto nenhuma loja estiver escolhida.
- No lugar do nome da loja, no topo da barra, há um **seletor de loja**. Ao escolher uma, o menu ganha Hoje, Conversas, Desempenho, Estoque e Ajustes (sem Minha loja e sem a lista Erros apontados da loja, que são do lojista) e aparece a faixa **"Vendo como admin: <loja>"** com o botão **Sair da loja**. A escolha fica lembrada neste navegador. Abrir um endereço de loja (ex.: `/hoje`) sem loja escolhida leva de volta a Lojas com o aviso "Escolha uma loja para ver Hoje, conversas, desempenho e ajustes".
- **Só leitura onde há cliente do outro lado:** em Conversas some a caixa de resposta e os botões Assumir, Devolver e Resetar (aparece "Só leitura: quem atende e responde é a loja."); no Quadro os cards não arrastam e, no Hoje, some o link **Assumir**; o WhatsApp **não** é mais só leitura: o admin geral conecta e desvincula o número da loja (spec 051), por exemplo na reunião de onboarding.
- **Altera:** configurações, follow-up, ERP, perfil de atendimento, onboarding, estoque/importação, vendedores e Simulador. O servidor recusa (403) qualquer outra escrita, mesmo que alguém chame a API direto.
- O aviso de situação da IA (aguardando onboarding, aguardando liberação, suspenso) **não aparece** para o admin: ele cuida da liberação em Lojas.

O painel se chama **EquAItor** (a marca-mãe; este painel é o produto **Atendimento**, e o logo traz a palavra "Atendimento" em letras pequenas sob o nome). O logo aparece no topo da barra, com o nome da loja logo abaixo (a barra lateral é sempre preta nos dois temas). O item da tela onde você está fica destacado. A aba do navegador mostra o nome da página seguido de "· EquAItor". No **celular** não há barra lateral: no topo da tela ficam o logo e o botão **Abrir menu**, que abre a mesma navegação num painel lateral (ele fecha sozinho quando você escolhe uma tela).

**Aviso no topo do painel (situação da IA da loja).** Enquanto a IA não está liberada para clientes reais, uma faixa aparece acima de qualquer tela:

| Situação | O que a faixa diz | O que fazer |
|---|---|---|
| Aguardando onboarding | "Complete o onboarding da sua loja", com a barra de progresso e o botão **Continuar** (que leva ao Onboarding). Dentro do próprio Onboarding a faixa não mostra a barra nem o botão, porque a tela já tem o progresso no topo | Preencher e **enviar** o onboarding |
| Aguardando liberação | "Aguardando liberação: a IA começa a atender depois da reunião com a nossa equipe" | Esperar a reunião; dá para continuar testando no Simulador |
| Suspenso | "O atendimento da IA está pausado. Fale com a equipe EquAItor" | Falar com a equipe |
| Liberado, com a garantia cadastrada | (nada) | |
| Liberado, **sem garantia cadastrada** | "Cadastre a garantia da loja", com o botão **Cadastrar** (leva à aba Loja do Onboarding) | Preencher a garantia (texto único, ou novo **e** seminovo); a faixa some assim que ela é salva |
| Liberado, **ERP com alerta** (spec 049) | "Nenhum aparelho entrou na última sincronização", "Entraram bem menos aparelhos que o normal" ou "Aparelhos esperando revisão há mais de 1 dia", com o botão **Revisar** (leva ao Estoque) | Revisar a fila; a faixa some quando o alerta passa (é conferida de novo a cada troca de tela) |

Sem a garantia cadastrada a IA **continua atendendo**, mas não tem prazo para dizer: se ela escrever um prazo de garantia, o sistema troca a frase por "O vendedor confirma a garantia certinho pra você" antes de enviar. Com a garantia cadastrada, uma frase com prazo diferente do cadastrado é trocada pela garantia da loja.

Com a IA fora do ar o resto do painel **funciona normal**: os clientes que escrevem no WhatsApp entram em Conversas (Quadro e Lista) e no Hoje, mas **a IA não responde** (e não manda lembretes); o vendedor pode assumir a conversa e responder pelo painel.

Em todo o painel, o **símbolo da marca em gradiente (roxo para ciano) com "IA"** marca o que foi feito pela IA (dono da conversa, mensagens e resumo do handoff); o que é do vendedor não leva o símbolo.

> Dica: se a sessão expirar, o painel leva você de volta ao login e, depois de entrar, **volta para a tela em que você estava**.

**Onde ficou o Simulador e o Onboarding:** nenhum dos dois é item fixo do menu. O Simulador abre pelo botão **Testar a IA** (em Conversas e em Ajustes) e o Onboarding por **Minha loja** (no menu antes do envio, em Ajustes depois). Os endereços `/simulador` e `/onboarding` continuam valendo, e o antigo `/kanban` leva ao Quadro de Conversas.

**Bloco técnico:** guarda de sessão em `frontend/src/lib/sessao/sessao.tsx`; menu em `frontend/src/components/layout/app-shell.tsx` e `nav-items.ts` (`itensDoMenu`); tema em `frontend/src/lib/tema.ts` (`localStorage["equaitor:tema"]`) e barra recolhida em `use-barra-recolhida.ts` (`localStorage["equaitor:barra-recolhida"]`). Detalhes em [apps/frontend.md](apps/frontend.md) (seções `lib/sessao` e `components/layout`). Login e senhas no backend: [apps/auth.md](apps/auth.md).

---

## Tela: Página inicial (`/`)

**Para que serve:** é a **vitrine pública** da EquAItor, a primeira coisa que um visitante vê. Não pede login e não mostra dados de nenhuma loja. É pensada para o dono de loja que ainda não conhece o produto (e para você mandar o link a um sócio ou a um cliente em potencial).

**O que tem, de cima para baixo:**

- **Topo:** o logo (com o ®), os atalhos "Como funciona" e "O painel" (rolam a página até a seção) e o botão **Entrar**.
- **Abertura:** "A IA atende. Seu vendedor fecha.", uma frase de apoio, os botões **Entrar no painel** e **Ver como funciona** e, ao lado, uma **conversa de exemplo** no WhatsApp (o cliente pergunta do iPhone 15, a IA passa o preço e o valor com a troca e o cartão "Passamos este cliente para você" mostra a hora de o vendedor assumir). Os valores são de exemplo e a conversa nunca mostra quanto vale o aparelho usado, só o total com a troca.
- **Como funciona:** três passos (a IA atende na hora, entende e calcula, o seu time fecha a venda).
- **Tudo num painel só:** seis cartões (Conversas, Funil de vendas, Preço certo, Follow-up, Desempenho, Do seu jeito).
- **Fecho e rodapé:** "Inteligência de negócio através de IA." com um botão de entrada e o arco de horizonte ao fundo; rodapé com o logo e "© 2026 EquAItor".

A página é sempre escura, qualquer que seja o tema do painel. **Quem já entrou nunca a vê:** abrir o endereço raiz com a sessão ativa leva direto ao painel (Hoje, Minha loja ou Lojas, conforme o perfil). Para rever a página, saia do painel (**Sair**).

**Bloco técnico:** `frontend/src/app/page.tsx` e `frontend/src/features/landing/` (Server Component estático); o desvio de quem já entrou é o `frontend/src/proxy.ts` (cookie `sessao` presente leva a `/inicio`, que redireciona por perfil). Ver [apps/frontend.md](apps/frontend.md#featureslanding-landing-pública) e [../DESIGN.md](../DESIGN.md) (§7, "Landing").

---

## Tela: Login (`/login`)

**O que tem:** uma coluna só, centralizada, igual no computador e no celular: o logo grande (com o ®), a frase da marca "Inteligência de negócio através de IA." e, logo abaixo, o formulário com **E-mail** e **Senha** e o botão **Entrar**. Ao fundo, na parte de baixo da tela, aparece o arco de horizonte da marca (só enfeite, não atrapalha o clique). O logo aqui **não é um link**: para voltar à página de apresentação, é só abrir o endereço raiz do painel. A tela é preta mesmo para quem escolheu o tema claro. Em produção, com a proteção da Cloudflare ligada, aparece também um **quadradinho de verificação** ("Você é uma pessoa?", em português) acima do botão: o **Entrar** só habilita depois que ele confirma, em geral sozinho, em poucos segundos. É o porteiro que impede robôs de tentarem senhas em série.

**Mensagens que você pode ver:**

| Mensagem | O que significa |
|---|---|
| "Informe e-mail e senha" | Algum campo está vazio. |
| "E-mail ou senha incorretos" | Dados não conferem. Confira digitação e tente de novo. |
| "Muitas tentativas, tente em X min" | O sistema bloqueou temporariamente depois de várias tentativas erradas. Espere o tempo indicado. |
| "Não foi possível confirmar que você não é um robô. Tente de novo." | A verificação do quadradinho falhou ou venceu (ela vale uma vez só). Espere o quadradinho confirmar de novo e entre outra vez. Se nunca confirmar, tente outra rede ou desligue extensões que bloqueiam scripts. |
| "Não foi possível entrar. Tente novamente." | Problema de conexão ou do servidor. |

**Esqueci a senha:** não há recuperação por e-mail. Peça ao time técnico para gerar uma nova senha provisória (ele usa o script `redefinir_senha.py`, que também derruba as sessões abertas).

**Bloco técnico:** `frontend/src/features/auth/login-form.tsx` (uma coluna, `Logotipo` grande e `Horizonte` ao fundo, ambos de `components/ui/marca.tsx`); chama `POST /auth/login`; destino pós-login validado por `sanitizarVolta` (só caminhos internos); o quadradinho é o `VerificacaoHumana` (Turnstile), que só aparece se o painel foi construído com `NEXT_PUBLIC_TURNSTILE_SITE_KEY`, e o token segue em `turnstile_token` no `POST /auth/login`. Ver [apps/frontend.md](apps/frontend.md#featuresauth-login-e-troca-de-senha) e [apps/auth.md](apps/auth.md).

---

## Tela: Hoje (`/hoje`)

**Para que serve:** é a **primeira tela** de quem entra: em poucos segundos mostra como está o dia e quem precisa de você agora. Depois do login, da troca de senha e da entrada `/inicio`, o lojista que já enviou o onboarding cai aqui; quem ainda não enviou abre em **Minha loja**, e o admin abre em **Lojas** (e cai no Hoje ao abrir uma loja). A tela se atualiza em tempo real, como o Quadro. **As conversas do Simulador (teste) não entram em nenhum número daqui**, nem no "Precisa de você" (spec 057).

| Bloco | O que mostra |
|---|---|
| Cabeçalho | "Hoje" e a data de hoje por extenso (horário de Brasília). |
| Conversas abertas | Todos os clientes que ainda não estão em "Venda fechada". |
| Com a IA agora | Quantos desses a IA ainda atende. |
| Aguardando você | Quantos a IA passou para um vendedor e ninguém assumiu ainda. Com ao menos um, o cartão ganha um contorno de destaque. |
| Vendas fechadas hoje | Quantos clientes entraram em "Venda fechada" hoje, com a soma dos valores estimados quando houver. |
| Precisa de você | Lista de quem aguarda vendedor, **o que espera há mais tempo primeiro**: nome (ou telefone), aparelho ("Aparelho não definido"), há quanto tempo espera, valor e o link **Assumir**, que abre a conversa na Lista. Vazia: "Ninguém esperando por você agora". |
| Quem está atendendo | Dois números ligados pela linha do eixo da marca: **IA** de um lado e **Equipe** do outro (vendedor definido ou aguardando). Não conta "Venda fechada". |
| Funil | Uma barra por etapa, proporcional à etapa mais cheia, com o total de clientes de cada uma (aqui "Venda fechada" entra). |

Um ponto colorido ao lado do tempo de espera marca a urgência (amarelo a partir de **5 minutos** aguardando o vendedor). Se a conexão em tempo real cair, aparece "Tempo real indisponível, reconectando…". Se não carregar, "Não foi possível carregar o Hoje" e o botão **Tentar de novo**.

**Bloco técnico:** `frontend/src/features/hoje/hoje.tsx` (tela) e `regras.ts` (funções puras `numerosDoDia`, `precisaDeVoce`, `quemAtende`, `funil`); usa o mesmo `useKanban` do Quadro (`GET /leads` + SSE), sem rota nem regra nova no servidor. "Hoje" é o dia em `America/Sao_Paulo`; "vendas fechadas hoje" usa a data em que o cliente **entrou** na etapa (`etapa_desde`). O link **Assumir** só aparece para quem `usePodeAgir()` (o admin não vê). Ver [apps/frontend.md](apps/frontend.md#featureshoje).

---

## Tela: Conversas (`/conversas`)

**Para que serve:** a **caixa de entrada**. Você lê o que o cliente e a IA conversaram, assume o atendimento quando quiser, responde como vendedor e devolve para a IA.

### Quadro e Lista

No topo há dois botões, **Quadro** e **Lista**, e o botão **Testar a IA** (abre o Simulador). Os dois botões mostram os **mesmos clientes** de jeitos diferentes:

| Visão | Para que serve | Como abre |
|---|---|---|
| Quadro (padrão) | Ver o funil por etapa, com os cartões em tempo real (ver [O Quadro de Conversas](#o-quadro-de-conversas-antigo-kanban-conversasvisaoquadro)) | Abrir **Conversas**, o endereço antigo `/kanban` ou `?visao=quadro` |
| Lista | Ler, assumir e responder (a caixa de entrada descrita abaixo) | Botão **Lista**, `?visao=lista` ou clicar no nome de um cartão (o endereço com `?lead=` abre sempre a Lista) |

A visão e o período escolhidos ficam no endereço da página, então dá para guardar ou compartilhar o link.

**As conversas do Simulador não aparecem aqui** (spec 057): nem no Quadro, nem na Lista, nem na tela Hoje. Só clientes que chegaram pelo WhatsApp (ou outro canal real) viram cartão. Isso vale também para as conversas de teste que já existiam: elas somem no deploy, sem apagar nada do banco (o filtro é na leitura). O único caminho do painel até uma conversa de teste é o botão **Ver conversa** de um erro apontado nela (ver [De um erro apontado para a conversa](#de-um-erro-apontado-para-a-conversa)).

### Data de início e filtro de período

**Em linguagem simples:** cada conversa mostra **o dia em que o cliente chamou a loja pela primeira vez**, e um filtro recorta o Quadro e a Lista por esse dia. Cliente que chamou em 01/12 e voltou hoje continua mostrando **Início 01/12**: a data é a de nascimento da conversa, não a da última mensagem.

| Onde aparece a data | Como aparece |
|---|---|
| Item da Lista | "Início 01/12", ao lado do aparelho desejado. |
| Cartão do Quadro | "Início 01/12", ao lado do contato. |
| Topo da conversa aberta | Com a hora: "Início 01/12 às 14:05". |

O ano só aparece quando não é o atual ("Início 01/12/2025"). Dia e hora são sempre os de **Brasília**, qualquer que seja o fuso do computador.

Acima do Quadro e da Lista ficam os botões do filtro:

| Botão | Mostra as conversas iniciadas |
|---|---|
| **Todas** (padrão) | Em qualquer dia. |
| **Hoje** | Hoje. |
| **7 dias** | Hoje e nos 6 dias anteriores. |
| **30 dias** | Hoje e nos 29 dias anteriores. |
| **Escolher datas** | Entre os campos **De** e **Até**, com os dois dias incluídos. Só um lado preenchido deixa o outro aberto; nenhum preenchido mostra tudo. Data digitada vale ao sair do campo, com Enter ou depois de um instante sem digitar. |

Como o filtro se comporta:

- **Soma com o filtro de vendedor** (só aparecem as conversas que passam nos dois). O de vendedor continua separado em cada visão: a Lista lembra a escolha; o Quadro volta a **Todos** quando você troca de visão.
- **Continua valendo** ao trocar entre Quadro e Lista e ao abrir e fechar uma conversa. **Volta para Todas** quando você sai de Conversas e entra de novo pelo menu (nada é guardado no navegador).
- **A conversa aberta não depende dele:** se ela está fora do período, continua aberta.
- **De** depois de **Até** mostra o aviso 'A data "De" é depois da data "Até".' e o filtro não muda até você corrigir.
- Na Lista sem resultado aparece "Nenhuma conversa neste filtro"; no Quadro as colunas continuam, vazias. O total e a soma de cada coluna contam só o que está no período.
- O bloco **Precisa de você** também é recortado; o **número do menu** continua contando todas.
- À meia-noite o filtro **Hoje** (e os de 7 e 30 dias) se atualiza sozinho.

### Como a tela é organizada (visão Lista)

- **Quem atende vem do seu login** (o antigo campo "Atendendo como" saiu): assumir e responder ficam no seu nome, sem escolher nada. O vendedor só vê as conversas que podem ser dele (ver "Gerente e vendedor", no começo deste guia); o gerente vê todas.
- **Lista de conversas** (esquerda): ordenada pela **última mensagem** (a de qualquer um: cliente, IA ou vendedor), das mais recentes para as mais antigas, atualizada em tempo real. As que esperam por você ficam num bloco no alto (veja "O que espera por você", logo abaixo).
- **Conversa** (centro): no topo, o contato e o dia e hora em que ela começou; abaixo, as mensagens (cliente, IA e vendedor, com horário; áudios mostram a transcrição quando houver), a situação e o campo de resposta.
- **Ficha do cliente** (direita; em telas menores, botão **Ver ficha** abre uma gaveta): tudo o que a IA coletou.

### O que espera por você (bloco "Precisa de você", selos e filtro)

A Lista tem dois blocos: **Precisa de você**, em destaque amarelo no alto e com a contagem, e **Com a IA e já vistas**, com o resto. Uma conversa entra em "Precisa de você" quando:

| Selo na linha | O que significa |
|---|---|
| **Nova** | Atribuíram a conversa a você (a IA passou ou você assumiu) e você ainda **não a abriu**. |
| Bolinha com um número | Mensagens do cliente que chegaram **depois da última vez que você abriu** a conversa (nas conversas que são suas). Passa de 99: "99+". |
| **Sem vendedor** | A IA chamou um vendedor e **ninguém assumiu ainda**. Aparece para todos. |
| **Nova (Ana)** | **Só para o gerente**: a conversa é da Ana e ela ainda não a abriu. É informação, não entra no número do menu nem no bloco. |

Abrir a conversa apaga o **Nova** e a bolinha. O "visto" é **por login**: abrir no celular vale no computador, e o gerente abrir a conversa da Ana **não** a tira do "Nova" dela. O admin da plataforma vendo uma loja nunca tem pendências nem marca nada como visto. Conversas que já eram de um vendedor antes desta função não aparecem como "Nova".

**Filtro do gerente.** Acima da lista, botões **Todas**, **Minhas** (só se o seu login está ligado a um vendedor) e um por vendedor com conversa. A escolha fica salva neste navegador, por loja. O vendedor não tem filtro de vendedor: já vê só as dele (o de período ele tem). Sem conversas no filtro, aparece "Nenhuma conversa neste filtro".

### Avisos de conversa que precisa de você

Em **qualquer tela** do painel (não só em Conversas), o login de loja recebe:

- o **número** ao lado de Conversas, no menu e no título da aba (no celular, em cima do botão do menu);
- um **som curto** e uma **notificação do navegador** ("Você tem uma conversa nova." ou "Seu cliente respondeu.") quando entra uma conversa que precisa de você ou o cliente escreve numa que continua pendente (a conversa que você está olhando não avisa). Ao abrir o painel ou voltar de uma queda de conexão, o número é atualizado **sem** som;
- no rodapé do menu, **Ativar avisos** (aparece até você permitir as notificações; o navegador pede a permissão) e **Silenciar** / **Tirar do silêncio** (tira o som e a notificação; o número continua). A escolha de silenciar fica salva neste navegador.

O navegador só deixa tocar o som depois do seu primeiro clique ou tecla na página. A notificação só funciona com a permissão dada, e só enquanto o painel está aberto numa aba (não há aviso com o painel fechado).

### Conversa no celular

No celular (telas estreitas), abrir uma conversa a coloca em **tela cheia**: o nome e a seta de voltar ficam no alto, as mensagens rolam no meio e o campo de resposta fica **sempre visível embaixo**, mesmo com o teclado aberto, sem rolagem para os lados. A seta volta para a Lista. O selo de quem atende some do cabeçalho (a situação já está no rodapé) e **Ver ficha** abre a gaveta por cima. No computador a conversa continua como cartão ao lado da lista.

### Situação da conversa (rodapé da conversa)

| Mostra | Significa | O que você pode fazer |
|---|---|---|
| IA atendendo | A IA responde sozinha. | **Assumir conversa**. |
| Aguardando vendedor | A IA chamou um vendedor e ninguém assumiu ainda. | **Assumir conversa**. |
| Você está atendendo | O dono é o vendedor do seu login. | Responder ou **Devolver para a IA**. |
| Atendida por (nome) | Outro vendedor está com a conversa. | Só ler (o campo de resposta fica bloqueado). |
| Conversa do Simulador | É uma conversa de teste, aberta por um erro apontado. | Só ler: não há campo de resposta, **Assumir**, **Devolver** nem **Resetar conversa** (o **Apontar erro** continua nas mensagens da IA para o login da loja). |

### A ficha do cliente (painel da direita)

| Bloco | O que mostra |
|---|---|
| Cabeçalho | Nome ou telefone, e a etapa do funil. |
| Resumo do handoff | Aparece quando a IA chamou um vendedor ou a conversa já está com um (com o símbolo da IA e a legenda "Preparado pela IA"). É o "passe de bastão" em **três linhas** (**Quer**: o aparelho; **Troca**, com "Sem troca" quando o cliente não tem aparelho para dar; **Paga**: a proposta, ou a forma de pagamento se ainda não há proposta) e o destaque **Próximo passo** (se a IA não deixou um, aparece o motivo do handoff). O resto fica escondido em **Ver detalhes**: motivo, observações da IA, valores já apresentados, data prevista, "acordo fechado" (se a IA fechou), demais pendências e as últimas mensagens. |
| Ficha | Aparelho desejado, usado/troca, data prevista da compra e forma de pagamento. |
| Pendências | O que ainda falta saber para a IA poder passar preço (por exemplo "Saúde da bateria do usado"). "Ficha completa: nada pendente." quando não falta nada. |
| Proposta | Quando já existe: preço do aparelho, troca, desconto, forma, parcelas e total. Todos os números vêm do sistema. |
| Sobre o cliente | O que o cliente contou sobre si, com as palavras dele: para quem é, o motivo da troca, a ocasião e preferências. Só aparece quando há algo anotado; é só leitura. Uso e orçamento ficam no quadro "Orçamento e uso". A IA não anota assunto delicado (saúde, dinheiro pessoal, luto, religião, política, documentos). |
| Recomeçar do zero | Botão **Resetar conversa** (ver abaixo). |

### Tarefa: assumir uma conversa e responder

1. Em **Conversas**, clique na conversa na lista (ou chegue pelo nome de um cartão do Quadro ou pelo **Assumir** do Hoje).
2. Leia a ficha e o **Resumo do handoff**.
3. Clique em **Assumir conversa**. A situação muda para "Você está atendendo" e o campo de resposta é liberado. A IA **para de responder** esse cliente. O gerente que assume pela primeira vez ganha o vendedor com 0% descrito acima.
4. Escreva no campo "Escreva a resposta ao cliente" e tecle **Enter** (ou clique em **Enviar**). **Shift+Enter** quebra a linha.
5. Se o canal ainda não envia a mensagem (por exemplo, o WhatsApp não está conectado), a mensagem fica salva no painel com o aviso "Salva no painel; o canal ainda não envia.".

### Tarefa: devolver a conversa para a IA

1. Abra a conversa que você está atendendo ("Você está atendendo").
2. Clique em **Devolver para a IA**. A IA volta a responder o cliente.

Se der erro ("Não foi possível devolver para a IA"), o aviso mostra o motivo e a tela se recarrega para refletir o estado real.

### Tarefa: apontar um erro da IA

Embaixo de **cada mensagem da IA** (nas conversas da Lista) há o botão **Apontar erro**. Use quando a IA disse algo errado.

1. Clique em **Apontar erro**. Abre uma janela com o que a IA disse.
2. Escreva a **resposta certa** (obrigatória, até 2000 caracteres). Se quiser, explique **por que** a resposta estava errada (até 1000).
3. Clique em **Enviar**. A mensagem passa a mostrar o selo **Apontado · em análise** com a sua resposta certa.
4. Enquanto estiver em análise, o **gerente** pode **Editar** ou **Retirar** o apontamento (o vendedor aponta, mas não edita nem retira). Depois que a equipe decidir, o selo muda (**Virou regra**, **Não é erro** ou **Já resolvido**), a nota da equipe aparece ("Equipe: ...") e o apontamento **não pode mais ser alterado**.

Só o login da loja aponta, gerente ou vendedor (o vendedor só nas conversas que ele vê; o admin vendo como loja só lê). Uma mesma mensagem pode ser apontada mais de uma vez, por pessoas diferentes. Mensagens do cliente e do vendedor não têm o botão.

### De um erro apontado para a conversa

Nas duas telas de erros (a da loja, **Erros apontados**, e a da equipe, a gaveta **Erro apontado**) há o botão **Ver conversa**, para ler o que veio antes e depois da fala errada.

1. Clique em **Ver conversa**. Para o admin, o painel **entra na loja do erro** (como o **Abrir** da tela Lojas) e você continua nela até usar **Sair da loja**.
2. A conversa abre na Lista, **já posicionada na mensagem apontada**, que leva o aviso **Mensagem apontada** e um anel em volta.
3. Daí em diante quem rola é você: mensagens novas que chegam não levam a tela ao fim. A resposta que **você** enviar dali leva, para você ver que saiu.

| Situação | O que acontece |
|---|---|
| Erro apontado no **Simulador** | A conversa de teste abre **só para leitura**, com o aviso "Conversa do Simulador". Ela continua fora da Lista e do Quadro, e **não se atualiza sozinha** (recarregue a página para ver mensagens novas). |
| Conversa **apagada ou resetada** depois do apontamento | No lugar do botão aparece **Conversa apagada**. O texto copiado do erro continua lá. |
| A mensagem apontada não existe mais | A conversa abre no fim, como sempre. |
| Admin | Só lê. Ao abrir a conversa ele vê o **nome e o telefone** do cliente, que a fila de erros esconde (ele já os vê ao entrar na loja). |

Fechar a conversa ou escolher outra tira o destaque.

### Tarefa: resetar uma conversa (apagar e recomeçar)

Útil para **testes**. **Apaga mensagens, ficha e cliente, e não tem volta.** **Só o gerente** vê o botão (para o vendedor ele não aparece e a API recusa).

1. Abra a conversa e, na ficha, vá em **Recomeçar do zero** (a conversa do Simulador não tem esse bloco).
2. Clique em **Resetar conversa** e confirme em **Apagar conversa**.
3. O cartão some do Quadro. Se o cliente escrever de novo, a IA começa um atendimento do zero.

### Observações

- Se alguém resetar a conversa em outra aba ou máquina, a conversa aberta fecha sozinha e você volta à lista.
- No chat web, o "telefone" é só um código de sessão e nunca é exibido; aparece "Chat web".

**Bloco técnico:** `frontend/src/features/conversas/conversas.tsx` (os botões Quadro/Lista, o filtro de período e o endereço `?visao=&periodo=&de=&ate=&lead=&mensagem=`), `frontend/src/lib/{periodo,endereco-conversas,use-agora}.ts`, `frontend/src/components/ui/filtro-datas.tsx` (spec 081; o filtro roda no navegador sobre o `criado_em` de cada card de `GET /leads`) e `frontend/src/features/inbox/` (`inbox.tsx`, `use-inbox.ts`, `use-filtro-conversas.ts`, `lista-conversas.tsx`, `conversa.tsx`, `painel-ficha.tsx`, `regras.ts`, `resumo-handoff.ts`); `frontend/src/components/layout/pendencias-provider.tsx`, `frontend/src/lib/avisos/` e `frontend/src/components/ui/{selo-pendencia,tela-cheia-movel}.tsx` (spec 047). Chamadas: `GET /leads` (com `pendencia` e `ultima_mensagem_em`), `GET /leads/pendencias`, `POST /leads/{id}/visto`, `GET /leads/{id}`, `POST /leads/{id}/assumir`, `/devolver`, `/mensagens`, `DELETE /leads/{id}`. O dono vem como `ia`, `vendedor:<uuid>` ou `vendedor` (aguardando). Quem atende vem do login (`useSessao().vendedorId`; `POST /leads/{id}/assumir` com corpo vazio); o recorte e o 404 por papel são do servidor (`CasosPainel` com o `Solicitante`; o vendedor também recebe o SSE filtrado). Ver [apps/frontend.md](apps/frontend.md#featuresinbox-conversas), [apps/painel-api.md](apps/painel-api.md) e [apps/atendimento-handoff.md](apps/atendimento-handoff.md).

---

## O Quadro de Conversas (antigo Kanban, `/conversas?visao=quadro`)

**Para que serve:** é o **funil de vendas** visual, uma das duas visões de **Conversas** (a outra é a Lista). O endereço antigo `/kanban` leva direto para cá. Cada cliente é um cartão, e as colunas são as etapas:

| Etapa | Significado em linguagem simples |
|---|---|
| Novo contato | O cliente acabou de chamar. |
| Interesse identificado | A IA já sabe qual aparelho o cliente quer e consultou o estoque. |
| Interesse qualificado | A ficha tem o que é preciso para falar de preço (troca, pagamento etc.). |
| Com o vendedor | A conversa foi passada a um vendedor, ou o acordo foi fechado ou o cliente marcou uma visita à loja (nestes dois casos a IA continua respondendo). |
| Venda fechada | Venda concluída (etapa final). |

**Cores das etapas** (a cor só identifica a etapa; roxo e ciano são da marca e nunca marcam etapa): Novo contato é cinza, Interesse identificado é laranja, Interesse qualificado é azul profundo, Com o vendedor é rosa e Venda fechada é verde.

**Dois lados do funil:** as colunas ficam em dois grupos separados pela linha do eixo da marca: **IA atende** (Novo contato, Interesse identificado e Interesse qualificado) e **Equipe atende** (Com o vendedor e Venda fechada). No topo de cada coluna aparecem o total de clientes e a **soma dos valores estimados** da coluna (clientes sem valor ficam fora da soma).

**O que tem em cada cartão:** nome do cliente (ou telefone; no chat web aparece "Visitante do chat web") e valor estimado, o **ícone do canal** (WhatsApp, Chat web, Instagram) ao lado do contato, o **dia em que a conversa começou** ("Início 01/12"), uma etiqueta com o **aparelho desejado** ("Aparelho a definir" se ainda não se sabe), quem está atendendo (selo **IA** ou **Vendedor** e o nome do vendedor) e há quanto tempo o cliente está naquela etapa ("agora", "há 5 min", "há 3 h", "há 2 d") com um **ponto de urgência**: amarelo quando o cliente aguarda vendedor há **5 minutos ou mais** (o tempo fica em destaque), verde em "Venda fechada" e cinza no resto.

**Filtro por vendedor:** acima do quadro, botões **Todos**, **IA** e um por vendedor que tenha cartões. "IA" mostra só o que a IA ainda atende. Ele soma com o [filtro de período](#data-de-início-e-filtro-de-período), que fica logo acima; os botões de vendedor não mudam com o período.

**Tempo real:** os cartões se movem sozinhos quando a IA avança o cliente de etapa ou quando alguém assume uma conversa. Se aparecer **"Tempo real indisponível, reconectando…"**, a conexão caiu; ela volta sozinha e o quadro se atualiza por completo quando retornar.

### Tarefa: mover um cliente de etapa na mão

1. Clique e segure o cartão (no celular, segure por um instante) e arraste até a coluna desejada. Pelo teclado: foque o cartão, tecle espaço ou Enter, use as setas e solte com espaço ou Enter; Esc cancela.
2. Ao soltar, o cartão muda de lugar na hora.
3. Se o sistema recusar, o cartão volta ao lugar e aparece um aviso vermelho com o motivo.

Regras a lembrar:

- **Venda fechada é final**: dali o cartão não sai. Arrastar para a mesma coluna não faz nada.
- Durante o arrasto, colunas proibidas ficam sinalizadas.
- Só o vendedor move etapas na mão; a IA avança sozinha, conforme os fatos da conversa, e **nunca volta uma etapa**.

### Tarefa: abrir a conversa de um cliente

Clique no **nome** do cartão: abre Conversas na **Lista**, já na conversa daquele cliente, mantendo o período escolhido.

**Bloco técnico:** `frontend/src/features/kanban/` (`kanban-board.tsx`, `use-kanban.ts`, `regras.ts`, `visual.ts` com urgência, soma por coluna e canal); `GET /lojas/{id}/leads`, `POST .../leads/{id}/etapa`, SSE `/lojas/{id}/eventos`. Regra de domínio: `backend/app/domain/kanban.py` (`mover_manual`). A página `/kanban` só redireciona (`router.replace`) para `/conversas?visao=quadro`. Ver [apps/frontend.md](apps/frontend.md#featureskanban) e [apps/painel-api.md](apps/painel-api.md).

---

## Quando o cliente pede algo que não é celular

**Para que serve:** iPad, relógio, fone, capinha, carregador, conserto ou "só quero vender o meu usado" não são respondidos pela IA: alguém da loja precisa atender.

| Situação | O que você vê |
|---|---|
| Ninguém está comprando celular | A conversa vai para **Com o vendedor** e a IA para de responder. Responda você o cliente |
| Há uma compra de celular em andamento, ou a IA já voltou porque ninguém respondeu | Chega só o aviso no WhatsApp; o cartão não muda de coluna e a IA segue a venda. **Responda você sobre o pedido** (a IA disse ao cliente que um atendente responde) |

- O aviso traz o que o cliente escreveu, por exemplo "Motivo: Pedido fora de celular: «tem capinha pra ele?» A IA segue atendendo o cliente." (começa com "Novo cliente esperando atendimento.", como os demais).
- Para responder no meio da venda pelo painel, é preciso **Assumir conversa** (a IA para; devolva depois).
- Na **transferência**, o pedido aparece na ficha, no **Resumo do handoff**, em **Ver detalhes** (motivo); o **Próximo passo** continua mostrando a pendência da ficha do celular, que pode não ter relação com o pedido.
- No **aviso no meio da venda**, a ficha **não mostra** o pedido, nem depois de assumir: leia o WhatsApp ou as mensagens da conversa.
- Celular de outra marca, aparelho para a troca e brinde continuam com a IA.
- Em **Desempenho**, a transferência conta em "Outros"; o aviso sem transferir não conta.
- No **Simulador** não há aviso ao vendedor.

---

## Quando o cliente marca uma visita à loja

**Para que serve:** o cliente que prefere ver o aparelho e fechar na loja não é empurrado pelo roteiro de venda. A IA pergunta que dia e horário ele vem e confere com o **Horário da loja** cadastrado em Ajustes.

O que acontece quando a visita é marcada:

- O **vendedor recebe um WhatsApp**, por exemplo "Motivo: Cliente vai à loja ver o iPhone 16 128GB Preto em 22/12 às 15:00." (o aviso começa com "Novo cliente esperando atendimento.", como os demais). Se o cliente remarcar ou desmarcar, chega um novo aviso.
- O aviso traz o trecho **"Sobre o cliente"** quando a IA anotou algo (para quem é, ocasião etc.), com o uso e o orçamento; vale para todos os avisos ao vendedor.
- O cartão vai para **Com o vendedor**, mas a conversa continua com a IA (não é preciso assumir).
- O cliente recebe um **lembrete** 2 horas antes (visita antes das 11h: às 9h; só o dia: às 9h; só o período: manhã 9h, tarde 13h, noite 18h), respeitando o **Horário da IA**. Não sai se alguém assumiu a conversa, se a venda foi fechada ou se a loja está com a IA pausada.
- A visita não tem tela própria nem aparece no cartão: está no aviso ao vendedor e nas mensagens da conversa. A loja não reserva o aparelho.
- No **Simulador** não há aviso ao vendedor.

---

## Tela: Onboarding (`/onboarding`)

**Para que serve:** colocar a loja "no ar" em poucos passos e **avisar a nossa equipe quando estiver pronta**. É a primeira tela que um cliente novo vê. O que você salva fica guardado (pode sair e voltar) e as regras da loja (preço, pagamento, taxas, troca...) valem já na próxima mensagem do cliente. Enquanto a loja não enviou, a tela está no menu como **Minha loja**; depois de enviado, o item sai do menu e o caminho para ajustes do dia a dia é **Ajustes > Minha loja**.

O título da página é **"Vamos colocar a sua loja no ar"** (sem subtítulo). Logo abaixo, a tela é uma **trilha de etapas**: pense numa lista de tarefas ao lado da etapa que você está preenchendo, que mostra o caminho inteiro e onde você está. No computador (a partir da largura `lg`) a trilha fica **à esquerda**, fixa enquanto você rola, e a etapa aberta fica à direita. No topo da trilha aparece **"N de 10 prontas"** com a barra de progresso. Os onze passos do servidor (chamados de **etapas**) estão agrupados em três capítulos, que são só os títulos de grupo da trilha, na ordem em que a tela leva você:

| Capítulo (grupo da trilha) | Etapas (na ordem da tela) |
|---|---|
| 1. **Sua loja** | Negócio, Loja, Vendedores, Atendimento (opcional) |
| 2. **Suas regras** | Preço, Pagamento, Taxas, Troca, Estoque |
| 3. **Conectar** | WhatsApp, Revisão |

Cada etapa da trilha é um botão com um **ícone e uma palavra** (nunca só a cor): **Feita** (✓), **Agora** (a que está aberta, destacada) ou **Falta** (desde a spec 061 não existe mais "Na reunião": a etapa só fica feita quando está de fato preenchida). A etapa opcional ganha também o selo "opcional". Clicar numa etapa a abre, em qualquer ordem (a trilha não trava nada). No celular a trilha vira **um botão** "Etapa N de 11 · <nome da etapa>" (ele abre e fecha a lista; escolher uma etapa fecha a lista), então a página não ganha rolagem lateral. Ao abrir, a tela cai na primeira etapa pendente.

A etapa **Atendimento** é opcional: não conta na barra e fecha o capítulo "Sua loja", mas no servidor ela vem depois do WhatsApp (a numeração da tabela abaixo é a do servidor; **a tela segue a ordem dos capítulos**: Vendedores vem antes de Atendimento e esta antes de Preço).

**Menos texto, mais "?".** Cada cartão tem no máximo **uma frase de apoio** visível. A explicação longa (exemplo, consequência, regra de negócio) fica atrás do botão **"?"** ao lado do título: clique para abrir e clique de novo para fechar. Cada etapa tem **um título só**, com o "?" ao lado (a frase de apoio fica escondida até abrir). Sob o título da etapa o painel diz, em amarelo, o que ainda falta: se falta **uma coisa**, ela aparece inteira; se faltam **várias**, aparece "Faltam N itens nesta etapa." e a lista fica no "?". Na etapa Negócio essa lista não aparece (a própria pergunta já mostra o que falta).

Cada pergunta fica num **cartão**; as respostas prontas são **botões grandes** (um só, ou vários quando a pergunta diz "marque todas"). No rodapé: **Voltar** (leva à etapa anterior na ordem dos capítulos, atravessando de um capítulo para o outro) e **Salvar e continuar** (salva a etapa e leva à **próxima que ainda falta**, não necessariamente à vizinha: ela procura a primeira etapa obrigatória ainda não feita **depois** da atual; se não houver, a primeira que falta **antes**; se não falta nenhuma, abre a **Revisão**. Por isso, de Vendedores o botão vai direto para Preço, pulando o Atendimento opcional, e quem já preencheu o Pagamento vai de Preço para Taxas. Se algo estiver errado, fica na etapa e marca o problema). Nas etapas sem nada para salvar o botão se chama **Continuar**; na opcional, enquanto não preenchida, **Pular por agora**. Na Revisão não há "continuar" (é o fim da trilha). Dá para trocar de etapa pela trilha.

| # | Etapa | O que preencher |
|---|---|---|
| 1 | Negócio ("Sobre o seu negócio") | **Uma pergunta por vez** ("Pergunta 3 de 10"; abre na primeira sem resposta; **Próxima** salva o que já foi respondido e **Voltar** volta uma pergunta, ou à etapa anterior na primeira; a última tem **Salvar e continuar**). 10 perguntas de resposta pronta: atendimentos por mês, quantos vendedores, novos/seminovos/ambos, marcas, se aceita troca, ticket médio, qual ERP (com "Outro: qual?"), onde atende (WhatsApp, Instagram, site, loja física), o que espera da IA e, opcional, o maior desafio (texto livre, até 500 caracteres). Pode salvar com perguntas em branco, mas **todas, menos o desafio, são necessárias para enviar**. "Ticket médio" e "Qual sistema (ERP)" têm um "?" explicando o termo. **Depois da liberação** da loja a etapa vira um **resumo só de leitura** (pergunta e resposta, "Não respondida" se vazia) com o aviso "Loja liberada: para mudar estas respostas, fale com a equipe" |
| 2 | Loja ("Dados da loja") | Nome, WhatsApp de contato, endereço, "responder em áudio?" (sim/não), "Emitimos nota fiscal?" (sim, não ou não informado) e uma observação, **garantia do novo** e **garantia do seminovo** (**obrigatória**: preencha os dois, ou o texto único que vale para os dois; sem ela a aba fica com a pendência "Garantia" e o envio do onboarding não libera; campos separados; a loja que só tinha o texto único vê esse texto nos dois até ajustar), entrega por motoboy (e observação), nome e papel do atendente, **outras informações** (texto livre de até 1.000 caracteres, com contador: embalagem, estacionamento, assistência; preço e promoção não entram aí) e os **horários de funcionamento**: a mesma grade de 7 dias de Ajustes > Horário da loja (cada dia com o interruptor Aberto/Fechado e as horas de abrir e fechar) mais uma observação (por exemplo "Feriados: fechado"). Se a loja só deixar a grade de exemplo como está, o horário não é gravado: mexa em algum dia (ou salve em Ajustes) para valer. Quem já tinha o horário escrito em texto livre vê a grade convertida; se o sistema não conseguiu ler o texto antigo, aparece um aviso para refazer a grade. **Não pergunta o tom da IA**: o tom é escolhido só na aba Atendimento (a loja que já tinha um tom salvo antes continua com ele até ter um perfil aprovado, e salvar esta aba não o apaga) |
| 3 | Vendedores | Nome, telefone e **percentual** de clientes de cada vendedor. A soma tem que dar **100%**. Botão **Importar do ERP** |
| 4 | Preço ("Regras de preço") | **Máximo de parcelas** (opções prontas 10x, 12x, 18x ou "Outro" de 1 a 21), **desconto Pix/dinheiro** (sem desconto, em % ou em R$, com o valor ao lado), **Débito** (preço normal, com a taxa da maquininha ou desconto de X%; o cartão some se o débito estiver desligado na aba Pagamento), **Parcelas sem juros até** (número de 1 até o máximo de parcelas; o cliente não paga taxa até essa parcela e a IA responde "sem juros em até Nx de R$ X; acima disso tem a taxa do cartão"; só vale se a loja repassa a taxa do cartão, senão o campo fica desabilitado porque o parcelamento já é sem juros; **1** = a loja não parcela sem juros; a tela recusa um valor acima do máximo de parcelas), **desconto por pedido (degrau)**, **desconto máximo (% do preço)** (opcional: se você preencher, o teto de cada aparelho é essa porcentagem do preço dele, por exemplo 3% de um aparelho de R$ 5.000 libera até R$ 150; o campo **"Desconto máximo (teto)" em reais some enquanto o % estiver preenchido** e volta a valer se você limpar o %; a escada continua de degrau em degrau, e passou do teto a conversa vai para o vendedor), **desconto máximo (teto)** em reais e a "oportunidade única". Em telas largas, ao lado do formulário fica o cartão **"Como o cliente vai ver"**: com as regras como estão na tela (mesmo sem salvar), mostra o Pix/dinheiro, o débito (se a loja aceita), a **maior parcela** e, se a loja parcela sem juros, "Sem juros em até Nx de R$ X", para um **preço de exemplo** que você pode mudar (começa em R$ 3.000,00). Atualiza sozinho cerca de meio segundo depois de você parar de digitar; se o formulário tem erro, mostra "Ajuste os campos destacados para ver o exemplo". Quando a loja repassa a taxa e ainda não há taxas cadastradas, aparece o link **"Depende das taxas da maquininha"**, que leva à etapa Taxas. A conta é a mesma que a IA faz com o cliente (a maior taxa entre as bandeiras, sem desconto nem troca) |
| 5 | Pagamento | O que a loja aceita (Pix, Débito, Cartão de crédito), as **moedas aceitas** além do real (dólar, guarani, peso: marque as que a loja recebe em dinheiro; o real é sempre aceito e a IA não converte valores) e a **chave Pix** (tipo, chave e favorecido) que a IA passa ao cliente |
| 6 | Taxas ("Taxas da maquininha") | Taxa por número de parcelas e por bandeira. **Loja conectada ao Mercado Phone com a opção ligada:** as taxas vêm do ERP e a grade fica **só para leitura** (veja "Taxas do cartão vindas do ERP" em Ajustes) |
| 7 | Troca ("Tabela de troca") | Quanto a loja paga por cada aparelho usado, com os descontos por defeito, e a caixa **"Mostrar ao cliente quanto vale o aparelho da troca"** (acima da grade) |
| 8 | Estoque ("Estoque e fotos") | Itens à venda e as fotos que a IA manda. **Loja sem ERP:** planilha ou grade do estoque. **Loja com ERP:** o quadro "Seu estoque vem do ERP" (veja abaixo), sem grade e sem planilha. Não há mais mapeamento de SKU na tela |
| 9 | WhatsApp | Ligar o número da loja lendo um QR Code |
| 10 | Atendimento ("Como sua loja atende") — **opcional** (na tela vem logo depois de Vendedores) | Conte como a equipe fala com o cliente: as mesmas 9 perguntas da página **Como sua IA atende** (ver abaixo), com o aceite obrigatório; vale na hora. Dá para **pular** ("Pular por agora") e fazer depois em Configurações; não impede o envio do onboarding |
| 11 | Revisão ("Revisão e envio") | Resumo do que está **Completo**, e **Pendente** (clique numa pendente para voltar a ela), atalho **Testar no Simulador** e o botão **Enviar onboarding** |

**Planilha ou grade.** As abas **Taxas e Troca** perguntam "Como você prefere fazer isto?" com duas opções: **enviar a planilha modelo** ou **preencher na grade** (a escolha só muda a área abaixo, nada é gravado). Estoque (loja com ERP) e WhatsApp não têm pergunta: mostram direto o quadro do ERP e a conexão pelo QR. Desde a spec 061 **não existe mais "Vou ver isso na reunião"**: toda etapa obrigatória precisa estar preenchida para enviar (a reunião com a equipe é para liberar a loja, não para completar o onboarding).

**Taxas: de onde vêm e o botão do ERP.** No topo da grade de Taxas um quadro diz a origem: **"Taxas do ERP"** com "Atualizadas em <data>" (grade só leitura; a dica de como editar fica atrás do "?") ou **"Taxas digitadas pela loja"** (grade editável), mais os avisos da última leitura. Se a loja tem a conexão com o ERP salva **e** a chave colada, aparece o botão **Puxar taxas do ERP agora**: ele lê só as taxas do cartão do ERP (não mexe no estoque). Com taxas digitadas pela loja, pede antes a confirmação **"Trocar pelas taxas do ERP?"** ("As taxas da grade serão trocadas pelas do ERP."). O resultado aparece na própria aba: **"Taxas atualizadas do ERP"**, **"O ERP não tem taxas de cartão cadastradas; vale a grade"** ou **"Não foi possível puxar as taxas do ERP"** com o motivo. Se a opção "Usar as taxas do cartão do ERP" estava desligada em Ajustes, o botão a liga de novo.

**Estoque e fotos de quem tem ERP.** Se a loja já salvou a conexão com o ERP, o estoque é do ERP: a cada sincronização ele é regravado, então a tela não deixa mexer à mão (a grade e a planilha somem, e a API recusa com "O estoque desta loja vem do ERP. Para mudar um aparelho, use a tela Estoque."). No lugar aparece o cartão **Seu estoque vem do ERP**: quantos aparelhos há no estoque, quando foi a última sincronização ("hoje às 19h10"; "Ainda não sincronizou" se nunca rodou; "A última sincronização falhou" com o link **Ver a conexão com o ERP** se deu erro), "N aparelhos esperam você" quando há pendentes e o botão **Abrir o Estoque**, que leva à tela [Estoque](#tela-estoque-estoque-erp). As **fotos** continuam na etapa. A etapa só fica **Feita** com pelo menos 1 aparelho; com zero, a pendência diz "confirme os aparelhos pendentes na tela Estoque" (por exemplo, quando tudo que o ERP mandou ficou esperando confirmação). A mesma regra vale desde que a conexão foi salva, mesmo antes da primeira sincronização.

**Caixa "Mostrar ao cliente quanto vale o aparelho da troca" (aba Troca).** Vem **desmarcada** em toda loja, inclusive nas que já existiam. Desmarcada, a IA diz ao cliente só o **valor final do aparelho com a troca já descontada** ("a troca do seu iPhone 12 já está descontada"); a ficha e a mensagem de fechamento trazem "Com o seu iPhone 12 na troca, fica R$ ..." numa linha só, sem o valor do usado (spec 066; antes, "Troca do seu iPhone 12: já descontada"). Se o cliente perguntar direto "quanto vale o meu iPhone?", a IA diz o valor da pré-análise. Marcada, tudo sai como antes ("Seu iPhone 12 na troca: R$ X"). A caixa é gravada junto com a grade no **Salvar** (ou no **Salvar e continuar**) e vale já na próxima mensagem do cliente; a **planilha de troca não mexe nela**. Quem não mexe na caixa mantém o que já estava gravado.

Cada grade tem **Adicionar linha**, edição direta nas células, busca e paginação quando a lista é grande. Se algo estiver errado (por exemplo, percentuais que não somam 100), o painel avisa e marca a célula; nada é gravado até corrigir. Nas abas em que o rodapé salva, o botão **Salvar** da própria grade some e o **Salvar e continuar** faz tudo de uma vez.

### Tarefa: enviar o onboarding para a equipe

1. Preencha as etapas. A barra chega a **9 de 10**: a décima aba contada é a própria Revisão (a aba opcional **Atendimento** fica fora da conta), que só conta como completa depois do envio. O botão **Enviar onboarding** libera quando as 9 abas obrigatórias antes dela estão completas.
2. Abra **Revisão e envio**. Se faltar algo, a lista **"O que falta para enviar"** diz o que (por exemplo, "Taxas: preencha as taxas do cartão").
3. Se quiser, clique em **Testar no Simulador** e converse com a IA para conferir preço, troca e tom.
4. Clique em **Enviar onboarding**. Aparece **"Recebemos suas respostas"**: a equipe entra em contato para marcar a reunião e a IA começa a atender depois dela. O aviso do topo muda para "Aguardando liberação".
5. Você pode continuar ajustando as etapas depois do envio. A aba **Negócio** continua editável até a loja ser liberada e vira um **resumo somente leitura** depois ("Loja liberada: para mudar estas respostas, fale com a equipe"). Enviar de novo não é possível ("Onboarding já enviado.").

### Para a equipe EquAItor: ler as respostas, liberar e suspender a IA

Desde a M26 o caminho principal é a tela **Lojas** do admin (botões **Liberar IA** e **Suspender IA** em cada loja; ver [Tela: Lojas](#tela-lojas-lojas-só-admin)). O comando no servidor (`backend/scripts/liberar_loja.py`, a partir da pasta `backend`) continua funcionando e faz exatamente a mesma coisa.

| Quero... | Comando | O que acontece |
|---|---|---|
| Ver todas as lojas e a situação | `uv run python scripts/liberar_loja.py --listar` | Tabela com loja, e-mail do dono, situação e quando enviou o onboarding |
| Ler as respostas antes da reunião | `uv run python scripts/liberar_loja.py --ver --email dono@loja.com` | Situação e as respostas de "Sobre o seu negócio" |
| Liberar a IA depois da reunião | `uv run python scripts/liberar_loja.py --liberar --email dono@loja.com` | A IA passa a atender clientes reais na próxima mensagem. Recusa lojas que ainda não enviaram o onboarding; use `--forcar` se a reunião já aconteceu |
| Pausar a IA de uma loja | `uv run python scripts/liberar_loja.py --suspender --email dono@loja.com` | A IA para de responder (a conversa continua entrando); liberar de novo retoma |

Códigos de saída: 0 ok; 1 e-mail não encontrado; 2 transição inválida. A loja não é avisada pelo sistema: avise o dono pelo contato combinado.

### Tarefa: ajustar a distribuição de clientes entre vendedores

A distribuição define **que fatia dos novos clientes cada vendedor recebe**. Vendedor com 0% fica fora do rodízio.

1. Abra **Minha loja** (o Onboarding; depois do envio, em **Ajustes**) e entre na aba **Vendedores**.
2. Edite o campo **Percentual (%)** de cada vendedor. O contador **"Soma: X%"** fica verde quando chega a 100.
3. Para tirar alguém do rodízio, ponha 0% (ele continua cadastrado). Para remover o vendedor da lista, apague a linha: o sistema o **desativa** (nunca apaga o histórico).
4. Para adicionar alguém, **Adicionar vendedor**, preencha nome, telefone e percentual.
5. Clique em **Salvar**. Se a soma não for 100, aparece "Os percentuais dos vendedores precisam somar 100% (hoje somam X%)".

### Tarefa: importar vendedores do ERP

1. Na aba **Vendedores**, **salve antes** qualquer edição pendente (a importação recarrega a lista).
2. Clique em **Importar do ERP**.
3. Leia o resumo ("N criados, N atualizados, N desativados" ou "Nenhuma mudança...").
4. **Vendedores novos entram com 0%**: defina o percentual de cada um e salve.

A conexão com o ERP precisa estar configurada (tela Ajustes).

### Tarefa: importar planilhas (troca, taxas e estoque)

As abas **Taxas**, **Troca** e **Estoque** aceitam planilha `.xlsx` (a de Estoque só em loja **sem** conexão com o ERP: com ela, a importação é recusada).

1. Na aba, escolha **Enviar a planilha modelo**, clique em **Baixar modelo** e preencha a planilha **mantendo as abas e a ordem das colunas**.
2. Clique em **Importar planilha** e escolha o arquivo. O painel **só valida**: nada é gravado ainda.
3. Se houver erros, aparece "N erros na planilha. Corrija o arquivo e importe de novo; nada foi gravado", com cada erro dizendo a aba, a linha e a coluna. Corrija e importe de novo.
4. Se estiver tudo certo, aparece "Planilha válida" com um resumo (por exemplo "120 linhas (80 Apple, 40 outras marcas)").
5. Clique em **Aplicar importação**. **Atenção: o conteúdo atual da aba é substituído** pelo da planilha.

### Tarefa: conectar o WhatsApp da loja

Dono (gerente) e admin geral fazem do mesmo jeito. A tela é a mesma em dois lugares: na aba **WhatsApp** do onboarding e no bloco **WhatsApp** de **Ajustes** (spec 051).

1. Abra a aba **WhatsApp** do onboarding (escolha **Conectar agora pelo QR**) ou o bloco **WhatsApp** em Ajustes. Se aparecer "Conectado: (11) 98765-4321" (o número da loja), já está pronto.
2. Se a situação estiver "Desconectado", clique em **Conectar**: o painel mostra um **QR Code** grande. Se a situação já for "Conectando" (alguém já começou), o QR aparece sozinho, sem clique.
3. No celular da loja: WhatsApp, **Aparelhos conectados**, **Conectar aparelho**, e leia o QR. O QR é renovado sozinho (a cada 20 s) e a situação se atualiza (a cada 3 s) até aparecer **Conectado**.
4. Se ninguém ler o QR em **2 minutos**, a tela para de renovar (para a aba esquecida não ficar gerando QR) e mostra "O QR Code expirou." com o botão **Gerar novo QR**.
5. Para trocar de número ou tirar o aparelho da loja, clique em **Desvincular** (aparece só quando está conectado) e confirme em "Desvincular o WhatsApp?". A loja para de receber as conversas do WhatsApp até conectar de novo; as conversas já recebidas ficam no painel. Cancelar não muda nada. Depois é só clicar em **Conectar** e ler o QR do outro número.
6. Se aparecer "Evolution indisponível...", o serviço de WhatsApp está fora do ar: use **Tentar de novo** e, persistindo, avise o time técnico. Se o **Desvincular** falhar pelo mesmo motivo, o erro aparece no próprio diálogo e a conexão continua como estava.

**Bloco técnico:** `frontend/src/features/onboarding/` (tela e navegação em `onboarding.tsx`; os 3 capítulos, a ordem de navegação e o "próxima que falta" em `capitulos.ts`; a trilha é `components/ui/trilha-etapas.tsx` (`TrilhaEtapas`) alimentada por `itensDaTrilha` e `proximaQueFalta` de `capitulos.ts`, e o "?" é `components/ui/ajuda-campo.tsx`; as 11 abas do servidor em `passos.ts`; "Como o cliente vai ver" em `exemplo-preco.tsx`; aba opcional do perfil em `aba-atendimento.tsx`; pergunta do negócio em `aba-negocio.tsx`; escolha entre planilha e grade em `escolha-do-modo.tsx`; origem das taxas e botão de puxar do ERP em `origem-taxas.tsx`; revisão e envio em `revisao-envio.tsx`; rodapé em `rodape-aba.tsx` e `salvar-aba.ts`; grades dirigidas por `grades.ts`; quadro do estoque do ERP em `quadro-estoque-erp.tsx` (`QuadroEstoqueErp`, lê `GET /cadastro-erp`) escolhido pelo `EtapaEstoque` de `onboarding.tsx` conforme a `origem` de `GET /config/estoque`; importação em `importar-planilha.tsx`). O aviso do topo é `components/layout/aviso-situacao.tsx`. Estado e progresso: `GET /lojas/{id}/onboarding` (abas, pendências, `pode_enviar`); `PUT .../onboarding/negocio` e `POST .../onboarding/enviar`. O exemplo de preço usa `POST /lojas/{id}/config/preco/exemplo` (calcula sem gravar). A situação da IA vem de `GET /auth/eu` (`situacao_agente`). Configuração em `GET/PUT /lojas/{id}/config/{perfil,vendedores,preco,pagamento,taxas,troca,estoque}` (o painel não chama mais `mapeamento-sku`; o `GET` do estoque devolve `origem`); planilhas em `POST /lojas/{id}/importar/{tipo}?modo=validar|aplicar` e modelos em `GET /modelos/{tipo}`; WhatsApp em `GET .../whatsapp/status` (`{status, numero}`), `POST .../whatsapp/conectar` e `POST .../whatsapp/desvincular`; a tela é `features/whatsapp/` (`ConexaoWhatsapp`, `useConexaoWhatsapp`), reaproveitada pelo passo do onboarding e pelo bloco WhatsApp de Ajustes. Ver [apps/onboarding.md](apps/onboarding.md) (regras, API e liberação), [apps/frontend.md](apps/frontend.md#featuresonboarding), [apps/config-loja.md](apps/config-loja.md), [apps/estoque-erp.md](apps/estoque-erp.md), [apps/canais.md](apps/canais.md) e [whatsapp-oficial.md](whatsapp-oficial.md).

---

## Tela: Simulador (`/simulador`)

**Para que serve:** **testar o atendimento sem WhatsApp**. Você conversa como se fosse um cliente e a IA responde com as regras reais da loja. **Funciona mesmo antes da liberação da loja**: o Simulador é o único lugar onde a IA responde enquanto a equipe ainda não liberou o agente. **A conversa de teste não aparece no Quadro, em Conversas nem em Hoje, não entra nos números do Desempenho e, se a IA chamar um vendedor, ninguém é avisado no WhatsApp** (spec 057): quem testa não suja o painel da loja nem incomoda a equipe. Por isso, **não dá para testar o assumir/devolver pelo Simulador**; isso se vê com um cliente real do WhatsApp. Um erro apontado numa conversa de teste pode ser aberto depois, só para leitura, pelo **Ver conversa** (ver [De um erro apontado para a conversa](#de-um-erro-apontado-para-a-conversa)).

**O que tem** (duas colunas; no celular a barra de depuração abre numa gaveta pelo botão **Depuração**):

- **Chat "Cliente (simulador)"**: escreva e envie; também dá para **anexar imagem** (JPEG, PNG ou WebP, com prévia antes de enviar) e **gravar áudio** (botão de microfone; clique de novo para parar e enviar). Se um envio falhar, a mensagem fica marcada "Não enviada".
- **Apontar erro**: as respostas da IA no chat ganham o mesmo botão **Apontar erro** de Conversas (o apontamento fica marcado como "Simulador" para a equipe). O botão só aparece depois que a barra de depuração carrega a conversa; antes disso (a 1ª resposta, ou com a barra com erro) a resposta fica sem botão.
- **Nova conversa**: começa uma sessão do zero (novo cliente); a barra de depuração esvazia e passa a acompanhar a sessão nova.
- **Barra de depuração** (só leitura, ao lado do chat), com o botão **Atualizar**:
  - **Resumo**: custo em dólar da conversa, tokens de entrada e saída, número de rodadas e a etapa do funil. Se algum modelo não tem preço cadastrado, aparece "custo parcial".
  - **Rastro**: uma cartela por rodada (resposta da IA), a mais recente em cima e aberta, as antigas recolhidas (clique no título para abrir). Mostra o que entrou, o que mudou na ficha, as ferramentas chamadas, as chamadas ao LLM (cada uma com um bloco recolhido "Estado que a IA leu": o texto de contexto que a IA recebeu naquela chamada, útil para entender por que ela perguntou ou respondeu algo; rodadas antigas, de antes de 2026-12-21, não têm) e eventos como handoff.
  - **Ficha**: a ficha de qualificação do cliente, igual à de Conversas.
  - **Estado (JSON)**: o estado interno do atendimento; **Copiar** leva o JSON para a área de transferência (útil para anexar a um relato de erro).
  - Antes da primeira resposta aparece "Aguardando a primeira resposta"; se não carregar, "Não foi possível carregar" com **Tentar de novo** (o chat segue funcionando).

**Respostas longas chegam em até 4 mensagens de até 200 caracteres** (eram 3, de 300, até a spec 066) (a IA corta entre parágrafos ou frases, com a pergunta na última; o resumo "Confere seu pedido" vem sempre numa mensagem só), como no WhatsApp: no Simulador elas aparecem em sequência, com uma pausa curta entre elas. O limite é a variável `MENSAGEM_PARTE_LIMITE` (200 caracteres).

**A oferta vem antes do resumo do pedido (spec 077).** Com os dados completos, a IA primeiro diz o valor na forma que o cliente perguntou ("à vista" é o preço no Pix) e pergunta "Vamos prosseguir com essa oferta?"; o "Confere seu pedido" só vem depois do sim. Quem já diz que fecha um valor que ouviu ("fecho no pix") vai direto ao resumo. A IA e o resumo do pedido não dizem de quanto é o desconto, só o valor final já com ele; a ficha da conversa no painel e o resumo do vendedor continuam mostrando o desconto.

**Quando só há uma capacidade (spec 078).** Se o cliente pede uma capacidade que não dá para oferecer e sobra uma só, a IA pergunta se ela serve e não insiste em "qual capacidade?". Se ele recusar ("não, queria o de 512"), ela oferece um aparelho parecido com essa capacidade, sem preço (pode ser de um nível acima, como o Pro), ou pergunta se ele aceita outra. Quando o de 512GB existe mas passa do orçamento dele ou só há numa cor que ele recusou, a IA cita os dois. Só citar o aparelho parecido ("o 17 Pro é muito caro") não o põe na ficha; pedir ("quero o 17 Pro") ou dizer "sim" à oferta, sim. Se ele também não quiser outra capacidade, a IA pergunta quanto ele pretende investir ou se quer ver outro modelo.

A conversa **sobrevive a recarregar a página** (fica guardada na aba do navegador); **Nova conversa** a apaga. O rastro de cada rodada fica guardado por 30 dias.

> **Não existe mais link público para o avaliador.** Antes (até o M16) havia um link `/chat/<código da loja>` que qualquer pessoa abria sem login; ele foi removido. Quem precisa ver a IA (um avaliador, um sócio) entra no painel com um login da loja e usa o Simulador; endereços `/chat/...` antigos mostram "não encontrado". Antes da liberação da loja, só o Simulador recebe resposta da IA.

### Tarefa: investigar por que a IA respondeu algo estranho

1. Em **Simulador**, reproduza a conversa (ou use **Nova conversa** e repita as mensagens).
2. Na barra, abra a rodada em **Rastro** e confira as ferramentas chamadas e o texto final.
3. Em **Estado (JSON)**, confira o que a IA tinha anotado; use **Copiar** para mandar ao time técnico.

### Tarefa: refazer um teste do zero

Use **Nova conversa** no chat; e, se quiser limpar o cliente antigo, **Resetar conversa** em Conversas.

**Bloco técnico:** `frontend/src/app/simulador/page.tsx` e `frontend/src/features/simulador/` (`chat-web.tsx`, `barra-depuracao.tsx`, `use-depuracao.ts`, `api.ts`, `sessao-storage.ts`, `gravador-audio.ts`). Abre a sessão por `POST /lojas/{loja_id}/simulador/sessoes` (autenticada: registra a sessão como simulador, o que libera a IA antes da liberação; o chat guarda essa sessão sob a chave `painel:<loja>` no `sessionStorage`); mensagens, mídia e SSE passam por `/lojas/{loja}/simulador/...` com o cookie de login, e a barra lê `GET /lojas/{loja}/simulador/sessoes/{sessao}/depuracao`. Ver [apps/simulador.md](apps/simulador.md), [apps/frontend.md](apps/frontend.md#featuressimulador-chat-do-simulador-e-barra-de-depuração), [apps/canais.md](apps/canais.md) e [audio.md](audio.md). Roteiro de demonstração: [roteiro-demo.md](roteiro-demo.md).

---

## Tela: Desempenho (`/desempenho`)

**Para que serve:** responder "**como a IA está atendendo?**", sempre comparando com o período anterior de mesmo tamanho.

**Como usar:** escolha o período **7 dias**, **30 dias** (padrão) ou **90 dias**; o intervalo exato aparece ao lado. Ao trocar, os números atuais ficam esmaecidos até os novos chegarem. Sem conversas no período, aparece "Ainda não há dados neste período". **Conversas do Simulador não contam em nenhum número** desta tela (leads novos, funil, mensagens, custo, horários, acordos, handoffs; spec 057).

**Menos texto (spec 021).** Cada gráfico tem só o **título**, um botão **"?"** ao lado dele (a explicação abre ali, fechada por padrão) e, quando faz sentido, o **número do período em destaque** logo abaixo do título: "12 conversas novas no período", "US$ 3,40 no período", "1,8 s em média no período". O que é de custo, uso e erro técnico ficou fora do caminho do dono da loja: vai para o bloco fechado **Detalhes técnicos**, no fim da tela.

**O que você encontra** (seções, na ordem da tela):

| Seção | O que mostra |
|---|---|
| Enquanto sua loja estava fechada (faixa do topo, spec 053) | O **ganho fora do horário**: o número grande é quantas **conversas a IA atendeu com a loja fechada** (com a variação contra o período anterior), e cinco cartões embaixo: **Viraram venda** (acordos fechados nessas conversas e o %), **Das conversas atendidas** (a parte das conversas do período que foi fora do horário), **Espera evitada** (quanto, em média, o cliente teria esperado até a loja abrir, em horas), **Resposta da IA** (tempo médio que a IA levou para responder) e **Prontos para o vendedor** (clientes que a IA deixou prontos com a loja fechada). Usa o horário cadastrado em Ajustes > [Horário da loja](#horário-da-loja); **sem horário cadastrado**, a faixa vira um convite ("Cadastre o horário da sua loja para ver o ganho da IA") com o botão **Cadastrar horário da loja**. Com horário e sem nenhuma conversa fora dele, diz "Nenhum cliente escreveu com a loja fechada neste período". |
| Visão geral | **Cinco** cartões, com a variação em relação ao período anterior (seta verde ou vermelha conforme o número subir ser bom ou ruim): Conversas atendidas, Acordos fechados, Taxa de conversão, Tempo médio de resposta e Passadas ao vendedor. Passe o mouse no rótulo para ver a explicação de cada indicador. |
| Volume | Conversas por dia (destaque: total de conversas novas) e mensagens recebidas por dia (destaque: total de mensagens). |
| Resultado | Funil de vendas (quantos clientes em cada etapa) e passadas ao vendedor por motivo. |
| Demanda | Modelos mais procurados e **horários de pico** (mapa de calor por dia e hora). |
| Detalhes técnicos (bloco fechado) | Abre com um clique. Dentro, nesta ordem: **Números técnicos** (Gasto com a IA, Custo por conversa e Erros), **Custo e uso** (gasto por dia, com o total do período em destaque; tokens por tipo; aproveitamento do cache; **custo por acordo**) e **Qualidade** (tempo de resposta por dia, com a média do período em destaque; tempo de processamento da IA; erros por tipo; respostas descartadas). |

A faixa usa o horário **de hoje** para todo o período (a loja não guarda o histórico de horários): se você mudou o expediente há pouco, períodos antigos são lidos com o horário novo. Feriados não contam como fechado. O traço "—" (dica "sem medição no período") significa que ainda não houve dados para calcular aquele indicador (não é zero).

**Bloco técnico:** `frontend/src/features/desempenho/` (`desempenho.tsx`, `fora-do-horario.tsx` (a faixa, sobre `FaixaDestaque`), `use-desempenho.ts`, `secoes.tsx`, `indicadores.ts` (`INDICADORES_PRINCIPAIS` e `INDICADORES_TECNICOS`), `destaques.ts` (`totalDaSerie`), `periodo.ts`); o bloco fechado é o `Expansivel` do design system e só monta o conteúdo enquanto está aberto; `GET /lojas/{id}/metricas?de=&ate=` com os dias no fuso `America/Sao_Paulo`. Definições dos números em [desempenho.md](desempenho.md); custos em [custos.md](custos.md). Ver [apps/frontend.md](apps/frontend.md#featuresdesempenho) e [apps/painel-api.md](apps/painel-api.md).

---

## Tela: Estoque (`/estoque-erp`)

No menu e no título a tela se chama **Estoque** (até a spec 055 era "Estoque do ERP"); o endereço continua `/estoque-erp`.

**Para quem é:** o dono da loja (e o admin geral quando escolhe uma loja; ele também altera). Vale para a loja que já conectou o ERP; sem conexão a tela diz **"Conecte o ERP em Ajustes"** com o botão **Abrir Ajustes**.

**Para que serve:** o sistema lê o estoque do ERP (Mercado Phone) e entende sozinho a maioria dos aparelhos. Quando **não tem certeza** (a loja escreveu o tipo de um jeito novo, o modelo veio misturado com IMEI, não deu para saber a capacidade...), ele **não descarta nem chuta**: guarda o aparelho numa caixa de dúvidas e espera o dono. Aqui o dono resolve. O que ele decide **vale para os parecidos**: confirmar "MOTO G6 PLUS" uma vez serve para o mesmo modelo com outro IMEI, e dizer que "ANDROID" é celular resolve de uma vez todos os que dependiam disso. Enquanto o aparelho espera, ele **não está no estoque** e a IA não o oferece.

No topo da tela ficam o título, a hora da última sincronização, o botão **Sincronizar agora** e as três abas (**Pendentes**, com o número de aparelhos esperando, **Regras** e **Importados**; cada uma é um endereço próprio).

### Aba Pendentes (`/estoque-erp`)

Um cartão por aparelho: o nome como veio do ERP (sem os números longos de IMEI), o tipo, a disponibilidade, o preço e a quantidade, os **motivos** em português ("Não sabemos o modelo", "Não sabemos a capacidade", "Não sabemos se é celular", "Não sabemos se está à venda", "Não sabemos a marca", "Não sabemos se é novo ou seminovo", "O nome tem IMEI ou número de série") e o **palpite da IA** (modelo, marca, capacidade, estado e cor), ou "A IA ainda não analisou".

| Quero... | Como | O que acontece |
|---|---|---|
| Aceitar o palpite da IA | **Confirmar** (só aparece quando o palpite está completo: modelo, marca, capacidade e estado) | O aparelho entra no estoque na hora e vale para os do mesmo modelo |
| Corrigir antes de aceitar | **Editar** | Abre um painel com o formulário já preenchido (o que o sistema já sabia e, no resto, o palpite). Modelo, marca, capacidade e estado são obrigatórios; o modelo sugere os já conhecidos da loja. Se faltar algo, o campo fica marcado |
| Dizer que não é celular | **Não é celular** | Sai da fila e é ignorado nas próximas sincronizações (dá para desfazer na aba Regras) |
| Ensinar um tipo ou uma disponibilidade | A pergunta no cartão ("ANDROID é celular?", "'DISPONIVEL.' está à venda?") com **Sim** ou **Não** | Todos os pendentes que dependiam daquele texto são reavaliados |
| Aceitar de uma vez | **Confirmar todas as sugestões completas** | Abre uma lista com cada aparelho e o palpite para conferir; **Confirmar** envia. A tela diz "N aparelhos entraram" |

Se outra pessoa (ou o comando da equipe) já resolveu o item, a tela avisa **"Este item já foi resolvido"** e atualiza a fila. Fila vazia: "Nenhum aparelho esperando revisão".

### Aba Regras (`/estoque-erp/regras`)

Mostra **o que o ERP mandou** e como a loja classificou cada texto: **Tipos vistos no ERP** e **Disponibilidades vistas**. Cada linha traz o texto, quantos itens há no ERP, quantos parecem celular, até três exemplos, um selo (**Celular**, **Não é celular**, **À venda**, **Fora de venda** ou **Sem classificação**, em amarelo) e a escolha **É celular / Não é** (tipos) ou **À venda / Fora de venda** (disponibilidades). Escolher reavalia a fila e a tela diz "Entraram N e M ficaram pendentes". Sem leitura ainda: "Sincronize para ver o que o ERP mandou".

Embaixo, **Marcados como não celular**: os itens que o dono descartou, com o botão **Voltar para a fila** ("Voltam na próxima sincronização": o aparelho não reaparece na hora).

### Aba Importados (`/estoque-erp/importados`)

Os aparelhos que **já entraram no estoque** vindos do ERP, com busca por modelo ou marca. Cada linha mostra modelo, marca, capacidade, cor, estado, preço e quantidade, e o selo **Corrigido** quando a loja já mexeu. **Corrigir** abre um painel ("Preço e quantidade vêm do ERP"): dá para mudar modelo, marca, capacidade, cor e estado, **nunca preço ou quantidade**. O painel manda só o que você mudou. A correção vale sempre para aquele aparelho; mudar o **modelo** ou a **marca** também ensina o nome certo para os próximos aparelhos iguais que vierem do ERP.

### Em outros lugares do painel

- **Faixa no topo** (só loja liberada e só para o lojista): o texto do alerta e o botão **Revisar** (tabela de "Aviso no topo do painel", acima).
- **Ajustes > Conexão com o ERP** (conexão pronta): quando há aparelhos esperando, a linha **"N aparelhos esperando revisão"** com o botão **Revisar**; some quando não há nenhum.
- **Lojas** (admin): o selo amarelo **ERP pede atenção** no cartão da loja com qualquer um dos três alertas.

**Bloco técnico:** `frontend/src/features/estoque-erp/` (`pendentes.tsx`, `regras.tsx`, `importados.tsx`, `formulario-aparelho.tsx`, `cabecalho-estoque-erp.tsx`, `rotulos.ts` com o português dos códigos, `use-cadastro-erp.ts` com os hooks) e `frontend/src/app/estoque-erp/` (um `page.tsx` por aba e o `layout.tsx` que dá o título da aba do navegador "Estoque"); API `/lojas/{loja_id}/cadastro-erp/*` (9 rotas; dono e admin geral alteram). Regras e fluxos em [apps/cadastro-erp.md](apps/cadastro-erp.md). O comando da equipe `scripts/cadastro_erp.py` continua valendo para a equipe, na VPS.

---

## Tela: Lojas (`/lojas`, só admin)

**Para quem é:** o admin da plataforma (login sem loja), não o dono da loja. Quem abrir o endereço sem ser admin vê "Acesso só para o admin". É a primeira tela do admin depois do login.

**Para que serve:** fazer pelo painel o que antes era comando na VPS: ver a situação de cada loja, **liberar ou suspender a IA**, **criar uma loja nova**, **redefinir a senha do dono** e **derrubar o perfil de atendimento** de uma loja, se a voz que ela escreveu causar problema.

**A lista:** um cartão por loja, por ordem de nome, com o e-mail do dono ("Sem login de dono" se não houver), a situação (**Aguardando onboarding**, **Aguardando liberação**, **IA liberada**, **IA suspensa**), a etiqueta **Perfil em uso (vN)** quando a loja tem um perfil de atendimento valendo (N = número da versão), o selo amarelo **ERP pede atenção** (a loja tem um alerta do cadastro do ERP, ver [Tela: Estoque](#tela-estoque-estoque-erp)), o selo amarelo **IA desligada pela loja** (só em loja liberada cujo dono desligou a IA em Ajustes: a loja está liberada, mas a IA está calada por escolha dele; quem religa é o dono, ou você ao abrir a loja) e a data de envio do onboarding ("Onboarding não enviado" se ainda não enviou).

| Quero... | Como | O que acontece |
|---|---|---|
| Ver os dados de uma loja | **Abrir** | Escolhe a loja e leva ao Hoje com a faixa "Vendo como admin" |
| Criar uma loja | **Nova loja** (nome e e-mail do dono) | Cria a loja e o login do dono com a IA desligada e mostra a **senha provisória uma única vez** (botão **Copiar senha**). E-mail repetido: "E-mail já cadastrado" |
| Liberar a IA | **Liberar IA** | Confirma e libera. Se a loja ainda não enviou o onboarding, a tela pede uma segunda confirmação ("Liberar mesmo assim?") |
| Pausar a IA | **Suspender IA** (só em loja liberada) | A IA para de responder; a conversa continua entrando |
| Dar nova senha ao dono | **Redefinir senha** (só em loja com dono) | Gera senha provisória (mostrada uma única vez) e desconecta o dono de todos os aparelhos |
| Derrubar o perfil de atendimento | **Derrubar perfil** (só quando há "Perfil em uso") | Mostra a versão em uso (quem enviou, o aceite e o texto que a IA recebe) e pede um **motivo** obrigatório, que o lojista vê no painel dele. A loja volta ao perfil anterior ou ao padrão da Power |

Cada diálogo de confirmação diz a **consequência em uma frase** (por exemplo, "A IA para de responder, e a equipe segue atendendo." ao suspender, ou "A loja volta ao perfil anterior ou ao padrão da Power." ao derrubar um perfil). A explicação extra, como "Envie a senha ao dono. No primeiro acesso ele escolhe uma nova.", fica atrás do **"?"**.

Depois de cada ação a lista recarrega. A senha provisória **não fica guardada em lugar nenhum**: se fechar o aviso sem copiar, é preciso redefinir de novo. Quem não avisa o dono é você: o sistema não manda e-mail.

**Bloco técnico:** `frontend/src/features/lojas/` (`pagina.tsx`, `lista-lojas.tsx`, `dialogos-ia.tsx`, `nova-loja.tsx`, `derrubar-perfil.tsx`, `dialogo-senha.tsx`, `operacao.ts` que traduz o `codigo` dos erros) e `frontend/src/app/lojas/`; API `GET /admin/lojas` e `/admin/lojas/{id}/{liberar,suspender,redefinir-senha,perfil,perfil/recusar}` e `POST /admin/lojas` (só admin ativo; ver [apps/onboarding.md](apps/onboarding.md) e [apps/auth.md](apps/auth.md)). A sessão do admin e a loja escolhida estão em `frontend/src/lib/sessao/sessao.tsx`; o menu em `nav-items.ts` (`itensDoMenu`); a faixa e o seletor em `components/layout/{faixa-admin,seletor-loja}.tsx`; o modo só leitura usa `usePodeAgir()`.

---

## Tela: Qualidade da IA (`/qualidade`, só admin)

**Para quem é:** o admin da plataforma, não o dono da loja. O item só aparece no menu para logins de admin (comando `scripts/admin.py`); quem abrir o endereço sem ser admin vê "Acesso só para o admin". Antes da M26 era uma marca "equipe" num login de loja.

**Para que serve:** responder "**a IA está se saindo bem com clientes de verdade?**" sem ler conversa por conversa. Toda madrugada (04h de Brasília) o sistema confere, só com regras em código, as conversas reais do **dia anterior** (simulador e demonstração ficam de fora) e dá a cada conversa "passou" ou "reprovou" em 4 matérias. O percentual de cada matéria é a parte das conversas que passou.

**Como usar:**
1. Escolha a **loja** (ou "Todas as lojas") e o **período** (7, 30 ou 90 dias; padrão 30). O intervalo exato aparece ao lado.
2. Leia os **cartões**: *Regras respeitadas*, *Ferramenta certa*, *Fala fiel* e *Eficiência*, cada um com o percentual e a variação em **pontos percentuais** (pp) contra o período anterior de mesmo tamanho. O cartão *Tom da loja* diz "Em breve". "—" quer dizer que nenhuma conversa foi analisada (não é 0%). Se aparecer o aviso **"Custo sem base de comparação em parte das conversas."**, o **"?"** ao lado explica: sem histórico para medir se o custo ficou alto, a Eficiência pode estar incompleta.
3. Veja o **Dia a dia** (a explicação do gráfico está no "?" do título): o percentual de cada matéria por dia e quantas conversas entraram. **Dia sem análise** (por exemplo, o dia de hoje, ou um dia em que o worker estava parado) fica em branco no gráfico.
4. Na lista de **Violações**, filtre por métrica, navegue pelas páginas (50 por página) e clique em **Ver detalhe**: abre uma gaveta com a fala do cliente, a resposta anterior da IA, o que a IA respondeu e as ferramentas que usou, **já anonimizados** (telefone, nome, e-mail, CPF e cartão viram `[telefone]`, `[cliente]` etc.).
5. Se concluir que aquilo não é erro, clique em **Não é erro** (a gaveta lembra: "Se a IA agiu certo, marque: sai dos percentuais."): a violação sai da conta dos percentuais (continua na lista, com a etiqueta "Marcada como não é erro, fora dos percentuais", mais quem marcou e quando) e os números se atualizam. **Desfazer** na mesma gaveta traz de volta. Se a marcação falhar, o painel volta ao que estava e avisa.

**O que cada matéria olha:** *Regras respeitadas* = não falou valor antes da hora, não passou do teto de desconto, uma pergunta por mensagem. *Ferramenta certa* = sem erro de ferramenta e sem repetir a mesma chamada. *Fala fiel* = o valor em R$ veio de uma ferramenta e a IA não disse "já avisei o vendedor" ou "pedido confirmado" sem ter feito. *Eficiência* = preço em até 2 respostas, poucas ferramentas por turno, sem repetir pergunta e sem custo muito acima do normal do modelo.

**Bloco técnico:** `frontend/src/features/qualidade/` e `frontend/src/app/qualidade/`; API `GET /admin/qualidade/{resumo,serie,violacoes}` e `PUT`/`DELETE .../nao-e-erro` (só `usuarios.admin` ativo, 403 para os demais). Detalhes, checagens e pegadinhas em [apps/qualidade-ia.md](apps/qualidade-ia.md); acesso da equipe em [apps/auth.md](apps/auth.md).

---

## Tela: Eval da IA (`/eval`, só admin)

**Para quem é:** o admin da plataforma, não o dono da loja. O item **Eval da IA** só aparece no menu do admin; quem abrir o endereço sem ser admin vê "Acesso só para o admin".

**Para que serve:** o eval é a prova que mede a IA (82 casos de "próximo turno" e uma fumaça de 5 conversas), e parte da nota vem de um **juiz** (outra IA). Esta tela é a correção da prova: você confere se o juiz acertou, decide se cada caso é bom e deixa pronto o conjunto de casos de referência (o "golden dataset").

**Como usar:**
1. Na lista de rodadas, aperte **Rodar eval**. A prova roda no servidor, com a IA de verdade, e **custa dinheiro** (até US$ 1,00 por rodada; leva uns 20 minutos). O botão fica desligado com o aviso "Já há uma rodada em andamento" ou "Limite de 3 rodadas por dia". A barra de andamento se atualiza sozinha. Rodada que falhou antes de gastar não conta no limite.
2. Abra a rodada com **Abrir**. Ela mostra quantos casos passaram, o custo, a **concordância com o juiz** e quantos casos já foram revisados. O quadro **Golden dataset pronto?** diz **Sim** ou **Não** e lista o que falta: casos ainda não aprovados, casos sem revisão, concordância abaixo de 90% ou nenhuma rodada concluída. O quadro vale só para a última rodada com resultado. Dá para filtrar a lista por **reprovados** e **sem revisão**. A **fumaça** (as 5 conversas) é só para ler.
3. Abra um caso. Ele aparece como uma **conversa de chat**: o histórico congelado em balões (cliente de um lado, IA do outro) e cada ferramenta que a IA usou numa linha curta, fechada (clique para ver o que foi pedido e o que voltou). Logo abaixo ficam as **abas das 3 tentativas**, cada uma com o selo Passou, Reprovou ou Não contou; a tela abre na primeira que reprovou. Em cada aba você vê a **Resposta avaliada** (o fim da conversa) e, junto dela, o **veredito**: os critérios do juiz com a justificativa dele ou, se uma checagem de código reprovou, a checagem com o motivo. Caso sem critério do juiz (sem rubrica, ou juiz fora do ar) mostra as checagens de código para você marcar. Em cada um marque **Concordo** ou **Discordo** (o comentário do Discordo é opcional). **Concordo com tudo** marca a tentativa de uma vez. Quando há critério do juiz, checagem que passou não pede marcação; todas as checagens, a ficha, o estado e o ambiente ficam no bloco fechado **Detalhes técnicos**. Só os critérios do juiz entram na concordância; a discordância numa checagem de código não mexe nos 90%, mas vai para o arquivo exportado.
4. No fim do caso, em **Decisão do caso**, escolha **Aprovado**, **Ajustar** ou **Arquivado**, a **gravidade** (crítico ou desejável) e, se quiser, reescreva a **rubrica** (os critérios do juiz, com id e descrição) e deixe um comentário. A decisão vale **enquanto o caso for o mesmo**: se alguém mudar o caso depois, ele volta a aparecer como "Pendente: o caso mudou".
5. **Exportar curadoria** baixa um arquivo `curadoria-AAAA-MM-DD.json`. A tela **não altera os casos**: um desenvolvedor aplica o arquivo no repositório (`python -m evals.passo.curadoria aplicar <arquivo>`), que reescreve rubrica e gravidade dos casos ajustados e deixa de fora os arquivados do eval e do CD.

**Cuidado:** a rodada usa a chave da IA de produção. Se o servidor for reiniciado no meio, a rodada vira "Falhou" (motivo "interrompida"), e a que ficar mais de 10 minutos na fila vira "Falhou" ("perdida na fila"; isso é conferido quando você pede outra rodada e quando o servidor reinicia) e não conta nas 3 por dia; rode de novo.

**Bloco técnico:** `frontend/src/features/eval/` e `frontend/src/app/eval/`; API `/admin/eval/*` (só `usuarios.admin` ativo, 403 para os demais). Detalhes, regras e pegadinhas em [apps/curadoria-eval.md](apps/curadoria-eval.md).

---

## Tela: Erros apontados (`/erros-apontados`)

**Para que serve:** acompanhar os erros da IA que **a sua loja apontou** (em Conversas ou no Simulador) e saber o que a equipe EquAItor decidiu. É a caixa de correções da loja.

**O que tem:** o filtro **Situação** (todas, em análise, virou regra, não é erro, já resolvido) e a lista, do mais recente ao mais antigo (20 por página). Cada item mostra o selo da situação, se veio de **Conversa** ou **Simulador**, a data do apontamento, o botão **Ver conversa** (ou **Conversa apagada**; ver [De um erro apontado para a conversa](#de-um-erro-apontado-para-a-conversa)), **A IA disse**, a **Resposta certa**, o motivo (se escreveu) e, depois da decisão, a **Nota da equipe**. Enquanto está em análise, o item tem **Editar** e **Retirar**; depois de decidido, não.

**O que cada situação significa:**

| Selo | Significa |
|---|---|
| Apontado · em análise | A equipe ainda não decidiu. Dá para editar ou retirar. |
| Virou regra | A equipe escreveu uma regra para a sua loja a partir do seu apontamento. A IA a segue desde a próxima mensagem. A regra aparece em **Ajustes > Regras da equipe**. |
| Não é erro | A equipe entendeu que a resposta da IA estava certa. A nota explica. |
| Já resolvido | O problema já tinha sido corrigido. |

Sem nenhum apontamento aparece "Nenhum erro apontado" (use **Apontar erro** numa mensagem da IA em Conversas). O admin que está "vendo como loja" também pode abrir esta tela por endereço, mas só lê (a fila dele é a outra tela, abaixo).

**Bloco técnico:** `frontend/src/features/apontamentos/` e `frontend/src/app/erros-apontados/`; API `GET /lojas/{id}/apontamentos` (filtros `situacao`, `conversa_id`, `pagina`), `PATCH`/`DELETE .../apontamentos/{id}` (só pendente; decidido responde 409). Detalhes em [apps/apontamentos.md](apps/apontamentos.md).

---

## Tela: Erros apontados da equipe (`/apontamentos`, só admin)

**Para quem é:** o admin da plataforma (equipe EquAItor). O item **Erros apontados** do menu do admin mostra ao lado o **número de pendentes**; quem abrir o endereço sem ser admin vê "Acesso só para o admin".

**Para que serve:** ler o que as lojas apontaram, decidir e, quando o erro vale para sempre naquela loja, escrever a **regra** que a IA dela vai seguir.

**Como usar:**
1. A tela abre nos **Pendentes**, os mais antigos primeiro (quem espera há mais tempo). Filtre por **Loja** e por **Situação**.
2. A tabela mostra data, loja, situação e o que a IA disse. Clique em **Abrir** na linha para abrir a gaveta **Erro apontado**: data e loja, o botão **Ver conversa** (entra na loja e abre a conversa na mensagem apontada, só para leitura; ou **Conversa apagada**), **O que a IA disse**, **Como a loja corrige** (a resposta certa), **Motivo** e, se já foi decidido, a **Decisão da equipe**. **Os textos vêm anonimizados** (telefone, e-mail, CPF, cartão e o nome do cliente viram `[telefone]`, `[email]`, `[cpf]`, `[cartao]`, `[cliente]`); a loja vê o texto dela sem máscara. A anonimização vale para a fila: a conversa aberta pelo **Ver conversa** mostra o nome e o telefone do cliente.
3. Escreva a **Nota para a loja** (opcional, até 1000 caracteres; a loja a lê) e, se for o caso, a **Regra da loja** (opcional, até 300 caracteres, com contador).
4. Escolha a decisão: **Vira regra** (se há texto de regra, ela é criada na lista da loja na mesma hora), **Não é erro** ou **Já resolvido**. Depois de gravada a decisão **trava**: se outra pessoa decidiu antes de você, a gaveta avisa e a fila recarrega. O contador do menu atualiza ao decidir.
5. **Regras da loja:** com uma **Loja** escolhida no filtro, o botão **Regras da loja** abre o editor: lista as regras (na ordem em que a IA as recebe) e permite criar (**Nova regra**), **Editar** e **Apagar** (com confirmação "Apagar esta regra?"), com o contador "n de 30". Com 30 regras o aviso é "A loja já tem 30 regras. Apague uma antes." (consolide antes de criar outra). Apagar uma regra faz a IA deixar de segui-la na próxima mensagem; o apontamento que a originou continua "Virou regra".

**Cuidado:** a regra **vale na hora e não passa por teste**. Escreva só orientação de conversa: o texto que a IA recebe diz que a regra não muda preço, desconto, estoque nem disponibilidade (isso só sai das ferramentas e do código), mas quem garante isso é quem escreve a regra.

**Bloco técnico:** `frontend/src/features/apontamentos-admin/` e `frontend/src/app/apontamentos/`; API `GET /admin/apontamentos` (filtros `loja_id`, `situacao`, `pagina`), `GET /admin/apontamentos/pendentes` (o contador, buscado ao trocar de rota e ao decidir; não atualiza sozinho), `POST /admin/apontamentos/{id}/decisao` e `GET/POST/PUT/DELETE /admin/lojas/{id}/regras-equipe`. Detalhes em [apps/apontamentos.md](apps/apontamentos.md).

---

## Tela: Ajustes (`/configuracoes`)

Antes chamada Configurações (o endereço continua `/configuracoes`). **Em uma frase:** é o quadro de avisos da loja: cada ajuste é um **bloco** com ícone, nome e o estado de relance ("Ligado", "24h", "2 regras"), e clicar no bloco abre o painel daquele ajuste. Você vê o estado de tudo sem abrir nada e só entra no que quer mudar.

No topo, ao lado do título, o interruptor **IA atendendo** (ver abaixo) e o botão **Testar a IA** (abre o Simulador). Abaixo, a grade em três grupos (doze blocos):

| Grupo | Bloco | Estado que o bloco mostra | O que acontece ao clicar |
|---|---|---|---|
| **Sua IA** | Voz da IA | Em uso (verde), Recusado pela equipe, Desativado ou Padrão da Power | Vai para a página [Como sua IA atende](#como-sua-ia-atende-configuracoesatendimento) (é um link, não um painel) |
| | Horário da IA | 24h ou Horário próprio | Painel [Horário da IA](#horário-da-ia) |
| | Regras da equipe | Nenhuma, 1 regra, N regras | Painel [Regras da equipe](#regras-da-equipe-só-leitura) |
| **Atendimento** | Follow-up automático | Ligado (verde) ou Desligado | Painel [Follow-up automático](#follow-up-automático) |
| | Se o vendedor não responder | Volta em N min, ou Não volta sozinha (amarelo) | Painel do retorno da IA (mesma seção) |
| | Programa de indicação | Ligado (verde) ou Desligado | Painel do programa de indicação (mesma seção) |
| **Loja e sistema** | Conexão com o ERP | O mesmo selo de sempre (Não conectado, Sem sincronizar, Em dia, Com avisos, Falhou, Chave recusada); sem a chave (inclusive depois de **Remover chave**) é sempre **Não conectado** | Painel [Conexão com o ERP](#conexão-com-o-erp-mercado-phone) |
| | WhatsApp | Conectado (verde), Conectando ou Desconectado (amarelo); "Não carregou" se o serviço do WhatsApp não responder | Painel [Conectar o WhatsApp](#tarefa-conectar-o-whatsapp-da-loja) (o mesmo do passo do onboarding) |
| | Minha loja | Completa (verde) ou "N de M passos" (amarelo) | Vai para o Onboarding (link) |
| | Comandos de teste | Ligados (amarelo, pede atenção em produção) ou Desligados | Painel dos comandos `/reset` e `/ia` do cliente |
| | Equipe e acessos | "N de M vendedores com acesso" (verde se todos têm; amarelo se falta algum), ou "Sem vendedores" | Painel [Equipe e acessos](#equipe-e-acessos-só-o-gerente) |
| | Horário da loja | O resumo da grade (ex.: "Seg–sex 9h–18h, sáb 9h–13h") ou "Não cadastrado" (amarelo) | Painel [Horário da loja](#horário-da-loja) |

**IA atendendo (liga e desliga a IA da loja).** É o botão do topo de Ajustes. Ligado, a IA atende normalmente; **desligado, ela fica calada para os clientes reais** (WhatsApp): não responde, não manda "Recebi sua mensagem", não faz follow-up nem retoma a conversa sozinha, e os comandos `/reset` e `/ia` do cliente também ficam sem efeito. As conversas continuam entrando no Quadro e em Conversas, e o vendedor atende pelo painel. Serve para o dono dar uma pausa (feriado, reforma, "quero conferir uma coisa") sem pedir nada à equipe. O **Simulador** continua respondendo com a IA desligada, para você testar.

| Quero... | Faça | O que acontece |
|---|---|---|
| Desligar a IA | Clique no interruptor e confirme **Desligar** em "Desligar a IA?" ("Os clientes ficam sem resposta automática até você religar.") | Aparece "IA desligada." e a IA para na próxima mensagem |
| Religar a IA | Clique no interruptor | Sem pergunta; aparece "IA ligada." e a IA volta a responder as mensagens **novas** (o que chegou com ela desligada não é respondido depois: o vendedor atende) |

Se o salvamento falhar, o interruptor volta ao estado anterior e aparece "Não foi possível salvar. Tente de novo." Quando a equipe **suspendeu** a loja o interruptor fica travado com "Suspensa pela equipe"; enquanto a loja não foi liberada, com "Aguardando liberação da equipe". A escolha do dono **não se perde** se a equipe suspender e liberar de novo: uma IA que você desligou continua desligada até você religar. Enquanto o estado carrega, o interruptor não aparece.

Enquanto o estado carrega o bloco mostra um esqueleto; se a leitura falhar, o estado vira **Não carregou** (amarelo). Quando o estado tem cor, ele vem sempre com bolinha e palavra (nunca só cor).

**Como o painel funciona.** No computador o painel abre **à direita** da grade; no celular ocupa a **tela toda**, com o botão **Voltar** no topo. Fecham o painel **Esc**, **Voltar** (celular) ou **Fechar** (computador). O título do painel leva o **"?"** com a explicação mais longa daquele ajuste. Ao salvar dentro do painel, o bloco da grade **atualiza o estado na hora** (salve o horário e o bloco passa a "Horário próprio"). Também dá para abrir direto um painel por endereço, com `?ajuste=<id>` (`horario`, `regras`, `followup`, `retorno`, `indicacao`, `erp`, `comandos`, `acessos`); por exemplo, a aba Taxas do Onboarding traz o link "Abrir a conexão com o ERP" para `/configuracoes?ajuste=erp`. Id desconhecido (ou `voz`/`loja`, que são links) mostra só a grade. Fechar um painel aberto por endereço limpa o `?ajuste=`.

**Como cada painel salva.** O interruptor do follow-up e a caixa de **Comandos de teste** salvam **na hora** e avisam ("Follow-up ligado", "Comandos do cliente ligados."). Os demais têm o seu próprio botão **Salvar** (um por painel: salvar um não leva o que você digitou no outro). Dentro do painel o que raramente se mexe fica num **bloco fechado** ("Ajustar detalhes", "Ver detalhes"). Os blocos da grade não têm linha de apoio: a explicação fica atrás do "?" do painel.

### Como sua IA atende (`/configuracoes/atendimento`)

**O que é:** a **voz da sua loja** dada à IA. O método de vendas da Power (a ordem das perguntas, o preço, a troca, as parcelas) **não muda**; muda o jeito de falar. São **9 perguntas**: tom (formal, neutro ou descontraído), uso de emojis (nenhum, poucos ou bastante), ritmo (direto ou consultivo), os diferenciais da loja (garantia própria, assistência própria, entrega no mesmo dia, aparelhos revisados, até 3 extras), até 5 expressões que a equipe repete, até 3 **cumprimentos**, até 3 **despedidas**, até 5 **frases típicas** da equipe e **"A IA deve se adaptar ao jeito de cada cliente?"** (o rapport). Os cumprimentos, despedidas e frases são exemplos do jeito de falar da equipe, escritos por você (não há mais envio de conversas de WhatsApp).

**O rapport, em linguagem simples:** com **Sim (recomendado)**, a IA fala no tom da sua loja com um cliente neutro, mas acompanha o cliente que escreve diferente (formal, informal ou com gíria). Com **Não**, a IA fala **sempre** no tom da sua loja, mesmo com um cliente que escreve diferente, e não usa apelidos como "irmão" ou "mano"; a tela mostra o aviso curto "A IA fala sempre no tom da sua loja." e o **"?"** da pergunta traz a explicação completa ("Com Sim, a IA acompanha o jeito do cliente. Com Não, fala sempre no tom da sua loja, mesmo com um cliente que escreve diferente (por exemplo, formal)."). Se o cliente pedir um tratamento (como "senhor"), a IA o mantém nos dois casos.

**Como usar:**
1. Em **Ajustes**, clique no bloco **Voz da IA** (na página, o botão **Ajustes** volta). O título da página diz "A voz da sua loja sobre o método da Power." e o **"?"** abaixo dele lembra que vale assim que você envia e que o método e as regras de preço não mudam. Sem perfil, a tela diz "A IA atende no padrão da Power": clique em **Montar o perfil**. Quem já tem perfil e clica em **Refazer** abre o formulário **já preenchido** com o perfil que vale.
2. Responda as perguntas. Textos com números, valores, promoções (grátis, desconto, brinde...) ou palavrões são recusados no campo certo, com a mensagem ao lado.
3. Marque o **aceite** logo acima do botão: "Entendo que as frases e expressões que escrevi serão usadas pela IA com os meus clientes como estão, e que elas são responsabilidade da loja." Sem ele o botão **Enviar** fica travado.
4. Clique em **Enviar**: a versão **passa a valer na próxima mensagem** (aviso "Perfil enviado. Já está valendo."). Não há teste nem espera, e não há limite de envios por dia. O sistema guarda quem enviou, quando e o texto que você aceitou; cada mensagem que a IA manda também guarda qual versão do perfil valia, para provar de onde veio uma frase se alguém questionar.
5. A equipe EquAItor **não aprova** o perfil, mas pode **derrubar** a versão em uso se ela causar problema. Nesse caso volta o perfil anterior (ou o padrão da Power) e a tela mostra a versão como **Recusado pela equipe**, com o motivo; ajuste e envie de novo.

A tela mostra a **Situação** (usando o perfil, no padrão da Power ou desativado), o perfil em uso (e, se houver, a versão recusada pela equipe) com suas respostas (inclusive "Adapta-se ao jeito do cliente"), desde quando vale e quem enviou, e **o texto exato que a IA recebe**. Você não edita campo a campo: **Refazer** cria uma versão nova. **Desativar** volta ao padrão da Power sem apagar nada; **Ativar** religa o perfil. Situações possíveis: Em uso, Desativado (você desligou), Recusado pela equipe e Substituído.

**O que o perfil nunca faz:** mudar preço, troca, parcelas, desconto ou as regras do método; usar valores, promoções ou palavrões nas frases. Com "nenhum emoji", o sistema **remove** qualquer emoji de tudo o que a IA envia ao cliente (as respostas, os avisos prontos, o "já te respondo" do vigia e as mensagens de retomada do follow-up, inclusive o texto que a própria loja escreveu para o follow-up), mesmo que a IA escreva um. O tom da IA é perguntado só aqui: a aba Loja não pergunta mais o tom. Com um perfil ativo, o tom antigo salvo (de antes da mudança) deixa de ser usado no prompt; sem perfil e sem tom antigo, a IA atende no tom padrão da Power.

**Bloco técnico:** `frontend/src/features/perfil-atendimento/` e `frontend/src/app/configuracoes/atendimento/`; o bloco de entrada (**Voz da IA**, um link com o estado vindo de `GET /lojas/{id}/perfil-atendimento`; `resumoVoz`) está em `features/configuracoes/configuracoes.tsx`. Chamadas: `GET /lojas/{id}/perfil-atendimento`, `POST .../versoes` (JSON com `aceite`; 422 com o campo errado ou sem o aceite), `POST .../ativar` e `POST .../desativar`. Regras e fluxo em [apps/perfil-atendimento.md](apps/perfil-atendimento.md); telas em [apps/frontend.md](apps/frontend.md).

#### Para a equipe EquAItor: ver, derrubar e provar um perfil

**Derrubar** tem tela: em **Lojas**, **Derrubar perfil** (ver [Tela: Lojas](#tela-lojas-lojas-só-admin)). Ver e provar são por comando no servidor, a partir da pasta `backend` (mesmo padrão do `liberar_loja.py`). Nada é pago:

| Quero... | Comando | O que acontece |
|---|---|---|
| Ler a versão em uso | `uv run python scripts/perfil_atendimento.py --ver --email dono@loja.com` | Quem enviou, quando passou a valer, o **aceite** (data e texto), as respostas do formulário (com o rapport) e o texto exato do prompt. Com `--versao N`, uma versão antiga ou recusada |
| Derrubar | `uv run python scripts/perfil_atendimento.py --recusar --email dono@loja.com --motivo "..."` | Recusa a **versão em uso**; volta a anterior (ou o padrão da Power). O dono vê o motivo na tela |
| Provar a versão de uma resposta | `uv run python scripts/perfil_atendimento.py --mensagem <uuid-da-mensagem>` | Mostra o perfil que valia **naquela mensagem da IA**, com o formulário e o aceite. Mensagem sem perfil, ou anterior à migration 0030, diz que saiu sem perfil |

Códigos de saída: 0 ok; 1 loja, versão, perfil em uso ou mensagem não encontrados; 2 uso inválido ou motivo ausente. Saíram `--listar`, `--testar` e `--aprovar` (o perfil não passa mais por teste nem aprovação). A loja não é avisada pelo sistema: avise o dono pelo contato combinado.

### Horário da IA

**O que é:** escolhe **quando a IA atende** os clientes. O padrão é **IA atende 24h** (toda loja começa assim). Com **Horário próprio** você define, para cada dia da semana (segunda a domingo), se a IA atende e em que faixa, por exemplo 09:00 às 18:00. Pense no cartaz de "aberto das 9h às 18h" na porta: fora dele, a IA não responde o cliente.

**O que acontece fora do horário:**
- O cliente escreve e a mensagem fica guardada. **A IA não responde.**
- O **vendedor recebe um aviso** no WhatsApp ("Cliente escreveu com a IA fora do horário...") **uma vez por período fechado** (o fim de semana inteiro conta como um período), sem a conversa ser transferida. Para atender antes da abertura, o vendedor assume a conversa pelo painel.
- Quando o horário **abre**, a IA responde sozinha, no minuto seguinte, o que ficou sem resposta (se o cliente escreveu há no máximo **72 horas** e ninguém respondeu), **começando com um pedido de desculpa curto pela demora**. Se o vendedor respondeu no meio do tempo, a IA não entra.
- O **Simulador** continua respondendo a qualquer hora; o **follow-up**, a vigia ("já te respondo") e o retorno da IA também ficam calados fora do horário.

**Tarefa: definir o horário da IA**
1. Em **Ajustes**, abra o bloco **Horário da IA** e escolha **Horário próprio**.
2. A tela mostra os sete dias. Em cada um, use o interruptor **Aberto/Fechado** e preencha o início e o fim (o fim precisa ser depois do início, no mesmo dia). Deixe **ao menos um dia aberto**.
3. Clique em **Salvar horário** ("Horário da IA: salvo."). Vale a partir da próxima mensagem. Erros aparecem ao lado do dia ou abaixo da lista ("Deixe ao menos um dia aberto.").
4. Para voltar ao padrão, escolha **IA atende 24h** e salve. A grade que você montou é descartada (a próxima vez em "Horário próprio" recomeça de segunda a sexta 09:00–18:00).

Quem entra como admin geral da plataforma vê o painel só para leitura (a tela não mostra o botão; o servidor aceitaria a alteração). O horário vale sempre em **hora de Brasília**; não há feriados nem mais de uma faixa por dia.

**Bloco técnico:** `frontend/src/features/configuracoes/horario-ia-cartao.tsx` (`HorarioIaPainel`), `horario-ia.ts` e `use-config-horario-ia.ts`; chamadas `GET` e `PUT /lojas/{id}/config/horario-ia`. Detalhes em [apps/horario-ia.md](apps/horario-ia.md).

### Horário da loja

**O que é:** o **expediente da loja**: em que dias e horas ela abre. Pense no cartaz da porta, só que dentro do sistema. **Não é o mesmo que o Horário da IA**: o da IA diz quando a IA responde; o da loja diz quando **a loja** está aberta. Com ele preenchido a IA responde certo quando o cliente pergunta "até que horas vocês ficam?" ("Segunda a sexta, das 9h às 18h; sábado, das 9h às 13h; domingo fechado"), sabe se a loja está aberta agora (para combinar retirada e voltar ao cliente) e a tela **Desempenho** mostra o que a IA atendeu **enquanto a loja estava fechada** (faixa "Enquanto sua loja estava fechada", em [Tela: Desempenho](#tela-desempenho-desempenho)).

**Como é a tela:** os sete dias, cada um com o interruptor **Aberto/Fechado** e as horas de início e fim; abaixo, o campo **Observação** (até 200 caracteres, por exemplo "Feriados: fechado"). É a mesma grade do Horário da IA, e a mesma aparece na etapa **Dados da loja** do Onboarding.

**Tarefa: cadastrar ou mudar o horário da loja**
1. Em **Ajustes**, abra o bloco **Horário da loja** (ou, no Desempenho, clique em **Cadastrar horário da loja**).
2. Em cada dia, marque **Aberto** ou **Fechado** e preencha início e fim (o fim precisa ser depois do início, no mesmo dia). Deixe **ao menos um dia aberto**. A loja que ainda não tem horário vê uma grade de exemplo (segunda a sexta 09:00 às 18:00, sábado 09:00 às 13:00, domingo fechado): ajuste e salve.
3. Se quiser, escreva a **Observação** (feriados, almoço...). Ela aparece na resposta da IA, mas **não entra nas contas**: um feriado numa terça é tratado como dia normal.
4. Clique em **Salvar horário** ("Horário da loja: salvo."). Vale a partir da próxima mensagem. Erros aparecem ao lado do dia ou abaixo da lista; "A observação tem no máximo 200 caracteres." no campo.

**Loja que já tinha o horário escrito à mão.** O sistema converteu sozinho o que entendeu ("Segunda a sexta: 9h às 19h", "Sábado: 9h às 13h", "Domingo e feriados: Fechado" viram a grade e a observação "Feriados: fechado"). O que ele não entendeu continua guardado: o painel mostra o aviso **"Não conseguimos ler o horário antigo (…). Preencha a grade para a IA e o Desempenho usarem o horário certo."** e a IA segue falando o texto como foi escrito até você salvar a grade.

Quem entra como admin geral da plataforma vê o painel só para leitura (a tela não mostra o botão). O horário vale sempre em **hora de Brasília**; não há feriados nas contas nem mais de uma faixa por dia.

**Bloco técnico:** `frontend/src/features/configuracoes/horario-loja-painel.tsx` (`HorarioLojaPainel`, `CamposHorarioLoja`), `horario-loja.ts` e `use-config-horario-loja.ts`; a grade é o `GradeSemanal` do design system; chamadas `GET` e `PUT /lojas/{id}/config/horario-loja` (o `PUT /config/perfil` não grava mais o horário). Detalhes em [apps/config-loja.md](apps/config-loja.md#horário-da-loja-em-grade-spec-053).

### Follow-up automático

**O que é:** a IA **retoma a conversa** com o cliente que parou de responder, **uma mensagem por vez e só no horário comercial**. Clientes que já estão com o vendedor **não** recebem follow-up da IA. A mensagem pode retomar o que o cliente contou sobre si (por exemplo, o presente da filha), sem citar valores. Esta área tem três blocos na grade, cada um com o seu painel: **Follow-up automático**, **Se o vendedor não responder** e **Programa de indicação**. O prazo e as opções do segundo (quando a IA volta a atender um cliente que ficou esperando o vendedor, ou que ficou calado depois de passar ao vendedor) valem mesmo com o follow-up **desligado**.

#### Painel "Follow-up automático"

À vista, só o essencial:

- O **interruptor** Ligado/Desligado, no topo do painel. Mexer nele **salva na hora**, sem botão. O bloco da grade passa a mostrar **Ligado** ou **Desligado**.
- O **"?"** ao lado do título do painel traz a explicação completa (reabordagem leve, pergunta de preocupação e encerramento que deixa a porta aberta; clientes com o vendedor não recebem; nenhuma mensagem fala de valores).
- A **sequência** em três passos numerados, ligados por uma linha: **Reabordagem**, **Preocupação** e **Encerramento**. Com o follow-up desligado ela fica esmaecida.
- Três etiquetas: **Horário comercial**, **Sem valores** e **Só clientes com a IA**.
- O bloco fechado **Ajustar detalhes**.

Dentro de **Ajustar detalhes** ficam os 12 ajustes finos, com o botão **Salvar detalhes**:

| Campo | O que significa |
|---|---|
| Horas parado até o primeiro follow-up (Novo contato, Interesse identificado, Interesse qualificado) | Quantas horas o cliente precisa ficar sem responder, **em cada etapa**, para a IA chamar de novo. **Vazio = sem follow-up naquela etapa.** Com o recurso ligado, ao menos uma etapa precisa ter horas. |
| Máximo de tentativas | De 1 a 5 por cliente. |
| Intervalo entre tentativas (horas) | Espera entre uma tentativa e a seguinte. |
| Parar após (dias parado) | Cliente parado há mais dias que isso não recebe mais follow-up. |
| Início / Fim do horário comercial | Janela em que o follow-up pode ser enviado (horário de Brasília). O início precisa ser antes do fim. |
| Mensagens da sequência (Reabordagem, Preocupação, Encerramento) | Opcional. Preenchido, a IA envia exatamente aquele texto na etapa; vazio, ela redige sozinha, no tom da loja. |
| Avisar do recontato com antecedência (dias) | Para compra distante ou data combinada: a IA procura o cliente esse tanto de dias antes. |

**Se algo der errado ao ligar:** ligar sem nenhuma etapa com horas é recusado; o interruptor **volta para Desligado**, o bloco **Ajustar detalhes abre sozinho** e o erro aparece junto das horas. O mesmo vale para qualquer erro de campo que esteja dentro do bloco. Falha de rede: o interruptor volta e aparece o aviso de sempre ("Não foi possível salvar...").

#### Painel "Se o vendedor não responder"

| Campo | O que significa |
|---|---|
| A IA volta a atender depois de (minutos) | De **2 a 60** (padrão 5). Se o cliente espera uma resposta do vendedor por mais tempo que isso, sem o vendedor ter mandado nenhuma mensagem (com a primeira caixa abaixo ligada, mesmo que ele já tenha falado antes), a IA volta sozinha, diz ao cliente que o vendedor está ocupado (ou quando a loja abre) e responde o que ficou pendente; o vendedor recebe um aviso no WhatsApp. O prazo é conferido a cada minuto, então o retorno pode levar até 1 minuto a mais. A dica à vista diz "De 2 a 60 minutos."; o **"?"** explica que a contagem parte da primeira mensagem do cliente que ficou sem resposta do vendedor. |
| A IA nunca volta sozinha (caixa de marcação) | Marcada, o cliente fica com o vendedor até alguém **devolver** a conversa à IA pelo painel; o campo de minutos fica desativado, e as duas opções abaixo também (o painel avisa: "Com “nunca volta” marcada, as opções ficam inativas."). |
| A IA volta mesmo que o vendedor já tenha falado (caixa, **ligada por padrão**) | O vendedor respondeu, o cliente escreveu depois e ficou sem resposta pelo prazo acima: a IA volta. Cada mensagem do cliente sem resposta reabre o prazo. Desmarcada, vendedor que já falou impede a IA de voltar (comportamento antigo). A dica à vista diz "Cada mensagem sem resposta reabre o prazo." |
| A IA retoma se o cliente ficou esperando calado (caixa, **ligada por padrão**) | Passou ao vendedor e ninguém mais escreveu (nem o cliente, nem o vendedor) depois do tempo abaixo: a IA volta, avisa o cliente ("O vendedor está ocupado agora; enquanto isso eu sigo com você.") e retoma o assunto com uma pergunta curta. Só retoma **no horário da loja** (fora dele, espera abrir) e **uma vez por transferência**. Dica à vista: "Passado o prazo, a IA avisa e segue o atendimento." |
| A IA retoma depois de (minutos) | De **5 a 120** (padrão 15), contados da **transferência**. Fica inativo se a caixa acima estiver desmarcada ou "nunca volta" marcada. Fora da faixa, o erro aparece no campo ("Informe os minutos (número inteiro entre 5 e 120)."). |

O painel tem o próprio botão **Salvar retorno** (o bloco da grade passa a mostrar "Volta em N min" ou "Não volta sozinha") e leva só esses campos. Em qualquer dos casos a IA só volta a atender espera de **até 12 horas**: mensagem mais antiga que isso não é respondida. As duas caixas já nasceram **ligadas** para as lojas que existiam antes da atualização (o comportamento mudou sozinho; para o antigo, desmarque as duas).

#### Tarefa: ligar o follow-up

1. Abra **Ajustes** e clique no bloco **Follow-up automático**.
2. Clique no **interruptor** (Desligado passa a Ligado). Aparece "Follow-up ligado".
3. Se a loja ainda não tem horas em nenhuma etapa, o interruptor volta e o bloco **Ajustar detalhes** abre sozinho: preencha as horas (por exemplo, 24 em "Novo contato"), ajuste tentativas, intervalo, dias e horário comercial se quiser, clique em **Salvar detalhes** ("Follow-up: ajustes salvos") e ligue de novo.
4. Para desligar, clique no interruptor outra vez ("Follow-up desligado"). Feche o painel (**Esc**, **Fechar** ou **Voltar**): o bloco mostra o novo estado.

#### Tarefa: mudar o prazo para a IA voltar a atender

1. Em **Ajustes**, abra o bloco **Se o vendedor não responder** e ache **A IA volta a atender depois de (minutos)**.
2. Digite um número de 2 a 60 (ou marque **A IA nunca volta sozinha**).
3. Se quiser, ajuste as duas caixas e o prazo de **A IA retoma depois de (minutos)**.
4. Clique em **Salvar retorno** ("Retorno da IA: salvo."). O novo prazo e as opções valem na próxima conferência (a cada minuto), inclusive para conversas que já estão esperando.

**O que o vendedor precisa saber:** a conversa em que o vendedor **assumiu e não escreveu nada** também volta para a IA no prazo (assumir sozinho não conta como resposta). Com a opção "volta mesmo que o vendedor já tenha falado" ligada, **responder uma vez não basta**: se o cliente escrever de novo e o vendedor não responder dentro do prazo, a IA volta. Ao voltar, o vendedor é avisado no WhatsApp ("o cliente esperou sem resposta e a IA voltou a atender"), e o card dele mostra a IA como dona, com o nome do vendedor no card. Para a IA parar de atender, o vendedor **assume** de novo pelo painel e responde. Quem fecha o acordo com a IA também recebe um aviso, mas a conversa **continua com a IA** (o card vai para "Com o vendedor", sem a IA ficar em silêncio).

### Regras da equipe (só leitura)

O painel lista, numerado e na ordem de criação, o que a equipe EquAItor escreveu para a **sua** IA seguir (em geral, a partir de um erro que você apontou e que "Virou regra"). Não tem botão de salvar: **só a equipe edita**. Sem regras aparece "A equipe ainda não escreveu regras."; se a lista não carregar, "Não foi possível carregar as regras.". O bloco da grade mostra só quantas regras há ("Nenhuma", "1 regra", "N regras"). O "?" ao lado do título explica que a regra vale na próxima mensagem. Código: `frontend/src/features/configuracoes/regras-equipe.tsx` (`RegrasPainel`), API `GET /lojas/{id}/regras-equipe`.

### Programa de indicação e Comandos de teste

Os dois são ajustes pequenos, cada um com o seu bloco na grade e o seu painel.

- **Programa de indicação** (grupo Atendimento): um campo de texto (até 500 caracteres) com o que a IA oferece a quem não vai comprar agora ("Indique um amigo e ganhe uma capinha"). **Vazio = programa desligado.** Salvar mostra "Programa de indicação: salvo." e o bloco passa a **Ligado** ou **Desligado**.
- **Comandos de teste** (grupo Loja e sistema): uma caixa "Aceitar /reset e /ia digitados pelo cliente", com a etiqueta **Só para testes**. Marcar ou desmarcar **salva na hora** ("Comandos do cliente ligados."). A caixa fica desabilitada enquanto a loja não tem perfil (preencha os dados da loja no Onboarding primeiro). O bloco mostra **Ligados** em amarelo porque, em produção, o cliente poderia reiniciar a própria conversa; desligue para não perder o histórico.

### Equipe e acessos (só o gerente)

**Para que serve:** dar a cada vendedor o **próprio login** (e, se precisar, criar outro gerente), sem a loja depender de um login só. O "?" do painel resume: "Cada vendedor entra com o próprio login e vê só as conversas dele. O gerente vê tudo. A senha provisória aparece uma vez, e a pessoa troca no primeiro acesso."

O painel tem duas listas:

- **Vendedores**: cada vendedor **ativo** de Minha loja > Vendedores, com o estado do acesso: **Sem acesso** (cinza), **Acesso tirado** (amarelo, já teve login) ou o **e-mail do login** (verde; leva a etiqueta **Gerente** se o login ligado a ele for de gerente). Sem acesso: botão **Dar acesso**. Com acesso: **Redefinir senha** e **Tirar acesso**.
- **Gerentes**: os gerentes ativos, cada um com **Redefinir senha** e **Tirar acesso**, e o botão **Criar gerente** (pede nome e e-mail).

| Quero... | Faça | O que acontece |
|---|---|---|
| Dar login a um vendedor | **Dar acesso** na linha dele, informe o e-mail | Aparece a **senha provisória** num diálogo, com **Copiar**. Ela **some ao fechar** (o servidor só guarda o hash): copie antes. No primeiro acesso a pessoa é levada a trocar a senha |
| Criar outro gerente | **Criar gerente**, nome e e-mail | Mesma senha provisória, uma vez |
| Refazer a senha de quem esqueceu | **Redefinir senha** | Senha nova, mostrada uma vez; as sessões abertas da pessoa caem |
| Tirar o acesso de alguém | **Tirar acesso** e confirme | O login é desativado e as sessões caem: a próxima chamada da pessoa leva ao login. O e-mail pode voltar depois (**Dar acesso** de novo reativa com senha nova) |

Regras que a tela mostra: e-mail já usado em login ativo, ou de outra loja, dá "Este e-mail já tem acesso"; o **último gerente ativo não sai** (o botão fica desabilitado com o motivo "A loja precisa de ao menos um gerente."); um vendedor só tem um login. **Tirar um vendedor de Minha loja > Vendedores** desativa também o login de vendedor ligado a ele (o login de gerente ligado não é tocado). O admin da plataforma também enxerga e altera este bloco, para ajudar a loja.

**Bloco técnico:** `frontend/src/features/configuracoes/acessos.tsx` (`AcessosPainel`, `DialogoSenhaProvisoria`) e `use-acessos.ts` (`lerEquipe`, `linhasDosVendedores`, `darAcesso`, `redefinirSenha`, `tirarAcesso`; traduz o `codigo` do 409). API `/lojas/{id}/acessos` (ver [apps/auth.md](apps/auth.md#acessos-da-equipe-da-loja-spec-046)). O estado do bloco vem de `useResumoAcessos` (`resumoAcessos`).

### Conexão com o ERP (Mercado Phone)

**O que é:** liga a loja ao ERP de onde vêm **estoque e preços**. Cada loja cola a **própria chave** do Mercado Phone; o sistema a guarda cifrada e **nunca a mostra de volta** (o **"?"** do título diz isso: "A chave fica guardada com segurança e nunca é mostrada de novo. Estoque e preços vêm do Mercado Phone."). O dono e o admin geral podem trocar; a chave só entra, nunca sai.

**Duas visões, em linguagem de balcão.** Pense num cadastro de um aparelho novo: enquanto a loja **não terminou de conectar**, o painel conduz por um **passo a passo de 4 passos** (um de cada vez, com a barra "N de 4"). Quando a chave **e** a conexão já estão salvas, o passo a passo some e o painel mostra a **conexão pronta**, enxuta, só com o que se usa no dia a dia. O passo a passo volta se você clicar em **Trocar chave** ou **Remover chave**.

**Antes da conexão pronta: o passo a passo**

No alto do painel, a sequência **Chave, Testar, Unidade, Sincronizar** e a barra de progresso. Os passos já feitos aparecem marcados ("Chave salva", "Conexão testada", "Conexão salva") cada um com **Voltar** (refaz aquele passo). O passo aberto depende de onde a loja parou: sem chave, o 1; com a chave já guardada mas a conexão não salva, o 2.

| Passo | O que você faz | Quando avança |
|---|---|---|
| 1. **Cole a chave do Mercado Phone** | Cola o link MCP no campo **Chave do Mercado Phone** (escrita apenas, os caracteres ficam escondidos; o "?" explica: em platform.mercadophone.tech/account crie uma chave nova, marque a loja, escolha **Somente leitura** e cole o link MCP) e clica **Salvar chave**. Se já existe chave, aparece também **Manter a chave atual** (ou **Cancelar**, quando veio de **Trocar chave** numa conexão já pronta) | Ao salvar ("Chave do Mercado Phone: salva.") vai ao passo 2 |
| 2. **Teste a conexão** | Clica **Testar conexão**: a tela lista as lojas que a chave libera (não grava nada). Falha mostra o motivo em vermelho | Teste com sucesso vai ao passo 3 |
| 3. **Escolha a loja do ERP** | A mensagem do teste, a **Unidade do ERP** escolhida pelo nome numa lista (com uma só, já vem escolhida), o **Filtro da loja**, o **Intervalo de sincronização**, **Sincronização ativa** e **Exportar para o ERP**, e o botão **Salvar conexão** | Ao salvar ("Conexão com o ERP: salva.") vai ao passo 4 |
| 4. **Sincronize pela primeira vez** | **Sincronizar agora** traz o estoque e os preços; ou **Sincronizar depois** | Sincronizar (ou "depois") fecha o passo a passo e abre a conexão pronta |

**Com a conexão pronta**

| Parte | O que mostra |
|---|---|
| Selos | A situação da conexão (tabela abaixo) e **Chave configurada** |
| Última sincronização | "Última sincronização: <data>" ou "Ainda não sincronizou." Com a chave recusada, o aviso "Gere uma nova chave e cole aqui" |
| **Sincronizar agora** | Botão de destaque enquanto nunca sincronizou; depois, secundário |
| "N aparelhos esperando revisão" (spec 049) | Linha com o botão **Revisar** (leva ao Estoque); some quando não há nenhum pendente |
| **Testar conexão** | Para conferir a chave ou **trocar a unidade** (depois do teste, a Unidade vira a lista de lojas da chave) |
| **Ver detalhes** (bloco fechado; só aparece quando há relatório ou a última falhou) | O relatório da última sincronização (contagens) e, se falhou, o erro com a nota "O estoque anterior foi mantido." Logo depois de **Sincronizar agora**, também a linha **Taxas do cartão** ("Atualizadas do ERP", "O ERP não tem taxas de cartão", "Desligado em Ajustes" ou "Não foi possível ler") e os avisos do que faltou. Ao recarregar a tela essa linha some até a próxima sincronização manual |
| **Ajustes finos** (sempre visível, sem bloco fechado) | Os campos abaixo e o botão **Salvar** |
| **Trocar chave** / **Remover chave** | No rodapé do painel. **Trocar chave** volta ao passo 1 e refaz o passo a passo (a conexão salva continua). **Remover chave** pede confirmação ("O estoque salvo continua, mas a sincronização para.") e também volta ao passo 1 |

| Selo | Quando aparece |
|---|---|
| Não conectado (cinza) | A conexão ainda não foi salva |
| Sem sincronizar (cinza) | Conexão salva, mas nenhuma sincronização feita |
| Em dia (verde) | A última sincronização terminou bem |
| Com avisos (amarelo) | A última terminou com avisos (parcial) |
| Falhou (vermelho) | A última deu erro |
| Chave recusada (vermelho) | O Mercado Phone recusou a chave na última sincronização (revogada ou errada); o estoque anterior foi mantido. Aparece também o aviso "Gere uma nova chave e cole aqui" |

O mesmo selo é o **estado do bloco** "Conexão com o ERP" na grade de Ajustes.

**Outros casos da chave:**

| Situação | O que a tela mostra |
|---|---|
| Texto colado que não é link nem chave | Erro no campo: "Cole o link MCP ou a chave que o Mercado Phone mostrou" (nada é gravado) |
| Servidor sem chave mestra | Aviso em vermelho: "O servidor não está pronto para guardar chaves; fale com a equipe." |

| Campo (passo 3 e Ajustes finos) | O que significa |
|---|---|
| Unidade do ERP | Antes de **Testar conexão**: número da unidade (`system_unit_id`) no Mercado Phone. Depois do teste vira uma **lista com o nome de cada loja da chave** ("Nome (id)"); com uma só, ela já vem escolhida. |
| Filtro da loja | Só se outra loja dividir a mesma unidade; vazio caso contrário. |
| Intervalo de sincronização (minutos) | De 5 a 1440. |
| Sincronização ativa | Busca estoque e preços do ERP no intervalo. |
| Exportar para o ERP | Ao passar para o vendedor, registra cliente e orçamento no ERP (o antigo "Exportar handoff para o ERP"). |
| Usar as taxas do cartão do ERP (**só nos Ajustes finos**, não no passo 3) | Interruptor, **ligado por padrão**. Ligado, a cada sincronização o sistema lê as formas de pagamento do ERP e monta a tabela de taxas da loja; a grade de taxas do Onboarding fica só para leitura. Desligado, a grade volta a ser editável com as últimas taxas que vieram do ERP. Vale ao clicar **Salvar** nos Ajustes finos. |

#### Tarefa: conectar e sincronizar o ERP

1. No Mercado Phone, em Conta (platform.mercadophone.tech/account), crie uma **Nova chave**: marque a loja certa e escolha **Somente leitura**. Copie o link MCP.
2. Em **Ajustes**, abra o bloco **Conexão com o ERP** (o passo a passo abre no **passo 1 de 4**). Cole no campo **Chave do Mercado Phone** e clique em **Salvar chave** ("Chave do Mercado Phone: salva."). Você segue para o passo 2.
3. No passo 2, clique em **Testar conexão** (não precisa ter salvo a conexão): a tela lista as lojas da chave e avança para o passo 3.
4. No passo 3, escolha a **Unidade do ERP** pelo nome, ajuste o intervalo e marque **Sincronização ativa**. Clique em **Salvar conexão** ("Conexão com o ERP: salva."). Você segue para o passo 4.
5. No passo 4, clique em **Sincronizar agora** para puxar o estoque já (ou **Sincronizar depois**). O painel passa à conexão pronta, com o selo e a data da última sincronização; se falhou, abra **Ver detalhes** para ler o erro. Feche o painel: o bloco da grade mostra o selo novo.

#### Taxas do cartão vindas do ERP

**O que é:** se a loja já cadastrou no Mercado Phone as taxas de cada forma de cartão, você não precisa digitar nada na aba **Taxas**: a cada sincronização (do cron ou do **Sincronizar agora**) o sistema lê as formas de pagamento do ERP e monta a tabela sozinho. É a mesma conexão e a mesma chave do estoque.

**O que você vê:** na aba **Taxas** do Onboarding aparecem o selo **Taxas do ERP**, "Atualizadas em <data>", o link **Abrir a conexão com o ERP** (leva direto ao painel do ERP em Ajustes, `/configuracoes?ajuste=erp`) e, se houver, os avisos do que faltou (por exemplo, "O ERP não tem taxa de débito"). A frase "Para editar, desligue “Usar as taxas do cartão do ERP” em Ajustes." fica atrás do botão "?" do quadro. Há também o botão **Puxar taxas do ERP agora** (veja "Taxas: de onde vêm e o botão do ERP" no Onboarding). A grade fica sem edição, sem **Adicionar parcela**, sem **Salvar** e sem importar planilha. A API recusa (409) qualquer tentativa de gravar a grade ou de importar taxas por planilha enquanto elas vierem do ERP; as regras de preço da planilha continuam valendo.

| Situação | O que acontece |
|---|---|
| O ERP tem taxas de cartão | A tabela da loja é **substituída inteira** pela do ERP (vale a maior taxa entre formas repetidas; "Crédito Visa" vale só para a Visa e "Cartão de crédito" sem bandeira vale para todas) |
| O ERP não tem taxa de cartão | Nada muda; a grade segue editável (se as taxas vinham do ERP, ela volta a ser editável com os últimos valores) e o aviso explica |
| O ERP está fora do ar ou recusou a chave | As taxas ficam como estavam e o aviso "Não foi possível ler as taxas do ERP: ..." aparece; o estoque segue o seu caminho |
| Quero digitar as taxas eu mesmo | Em Ajustes > Conexão com o ERP, desligue **Usar as taxas do cartão do ERP** e clique **Salvar**; a grade volta editável com as últimas taxas do ERP |

**Atenção:** se o ERP só tiver taxa até 12x e a loja aceitar 18x, a aba Taxas continua com a pendência "Faltam taxas da Mastercard em N de M parcelas". Cadastre as parcelas que faltam no ERP, ou desligue a opção e complete a grade na mão. Formas com nome que não diz "crédito", "débito", "cartão" ou uma bandeira (por exemplo, "Stone 12x") são ignoradas sem aviso.

**Se aparecer "Chave recusada":** gere uma chave nova no Mercado Phone e use **Trocar chave**. O selo só sai da tela depois da próxima sincronização (a tela esconde o aviso ao salvar, mas ele volta se você recarregar antes disso). **Remover chave** desliga o ERP da loja: o estoque salvo continua e a IA segue com ele.

**Bloco técnico:** `frontend/src/features/configuracoes/` (`configuracoes.tsx`: a grade, os resumos de Voz da IA e Minha loja e o painel aberto por `?ajuste=`; `resumos.ts` e `use-resumos.ts`: o estado de cada bloco; `comandos-cliente.tsx`; `followup-config.tsx` (`FollowupPainel`), `followup-detalhes.tsx`, `followup-retorno.tsx` (`RetornoPainel`), `followup-indicacao.tsx` (`IndicacaoPainel`), `followup-cartao.tsx`, `use-config-followup.ts` e `followup.ts`; `erp-config.tsx` (`ErpPainel`), `erp-passos.tsx` (passo a passo) e `erp.ts`; o bloco WhatsApp usa `ConexaoWhatsapp` e `resumoWhatsapp` de `features/whatsapp/`). Cada bloco usa `BlocoAjuste` e cada painel `PainelAjuste`, do design system. Chamadas: `GET/PUT /lojas/{id}/config/followup`, `GET/PUT /lojas/{id}/config/perfil` (indicação e comandos do cliente), `GET/PUT /lojas/{id}/config/erp`, `PUT/DELETE .../config/erp/chave`, `POST .../config/erp/testar`, `POST .../config/erp/sincronizar`, `GET .../whatsapp/status`. Ver [apps/frontend.md](apps/frontend.md#featuresconfiguracoes), [apps/atendimento-handoff.md](apps/atendimento-handoff.md), [apps/estoque-erp.md](apps/estoque-erp.md) e [mercadophone.md](mercadophone.md).

---

## Tela: Trocar senha (`/conta/senha`)

**Como acessar:** rodapé da barra lateral, **Trocar senha**. No primeiro acesso, o painel leva para cá automaticamente.

### Tarefa: trocar a senha

1. Informe a **Senha atual** (no primeiro acesso, a provisória).
2. Digite a **Nova senha** (mínimo de **10 caracteres**, diferente da atual) e repita em **Confirmar nova senha**.
3. Clique em **Trocar senha**. Em caso de sucesso você vai para o Hoje (ou para o Onboarding, se a loja ainda não o enviou).

Mensagens: "A senha atual está incorreta.", "A nova senha precisa ter pelo menos 10 caracteres.", "A nova senha precisa ser diferente da atual.", "A confirmação não é igual à nova senha.".

**Bloco técnico:** `frontend/src/features/auth/trocar-senha-form.tsx`; `PUT /auth/senha`; os erros chegam com um `motivo` tipado do backend. Ver [apps/auth.md](apps/auth.md) e [apps/frontend.md](apps/frontend.md#featuresauth-login-e-troca-de-senha).

---

## Tela de apoio: Design system (`/design`)

Não aparece no menu. É a vitrine interna dos componentes visuais e das cores (para o time técnico e para designers). Exige login. Tem a seção **Marca** (logo com o descritor "Atendimento", símbolo, linha do eixo, horizonte, arte do eixo (ainda sem uso em tela), paleta oficial Equatorial Axis (Preto, Purple, Axis Cyan e Claro), paletas da marca e funcional, tipografia (Axiforma e Geist Mono), assinatura da IA e as regras da marca) e um botão para alternar o tema e ver tudo nos dois modos. Mostra também as peças da spec 021 (**Interruptor**, **Selo**, **Sequência de passos**, **Expansível** e o gráfico com "?" e número em destaque) e, desde a spec 041, o **Bloco de ajuste** e o **Painel de ajuste** da tela Ajustes. A vitrine fica fora da regra dos 60 caracteres. Regras visuais e guia da marca: [../DESIGN.md](../DESIGN.md).

---

## Tarefas rápidas (resumo)

| Quero... | Vá em... | Faça |
|---|---|---|
| Ver como está o dia e quem espera por você | Hoje | Olhe os números e a lista **Precisa de você**; **Assumir** abre a conversa. |
| Ver onde cada cliente está no funil | Conversas > Quadro | Olhe as colunas; filtre por vendedor. |
| Falar com um cliente que a IA está atendendo | Conversas | Abra a conversa e clique em **Assumir conversa** (fica no nome de quem está logado). |
| Dar login a um vendedor ou gerente, redefinir senha ou tirar o acesso (gerente) | Ajustes > bloco **Equipe e acessos** | **Dar acesso** (ou **Criar gerente**), copiar a senha provisória (aparece uma vez), **Redefinir senha** ou **Tirar acesso**. |
| Ver o que está esperando por mim | Menu (número ao lado de Conversas) ou Conversas > Lista | Olhe o bloco **Precisa de você**; abrir a conversa apaga o **Nova** e as mensagens não vistas. |
| Parar o som e a notificação (sem perder o número) | Rodapé do menu | **Silenciar**; **Ativar avisos** pede a permissão de notificação do navegador. |
| Ver só as conversas de um vendedor (gerente) | Conversas > Lista | Escolher o vendedor no filtro no alto da lista. |
| Ver só as conversas que começaram num período | Conversas | **Hoje**, **7 dias**, **30 dias** ou **Escolher datas**, acima do Quadro e da Lista. |
| Ler a conversa de onde veio um erro | Erros apontados (loja ou admin) | **Ver conversa**: abre na mensagem apontada. |
| Passar o cliente de volta para a IA | Conversas | **Devolver para a IA**. |
| Mudar a etapa de um cliente | Conversas > Quadro | Arraste o cartão (venda fechada é final). |
| Atualizar o preço de troca ou o estoque em lote | Onboarding (Ajustes > Minha loja; Tabela de troca / Estoque) | Baixar modelo, preencher, importar, **Aplicar importação**. |
| Mudar parcelas ou descontos | Onboarding (Regras de preço) | Editar e **Salvar**. |
| Resolver os aparelhos do ERP que o sistema não entendeu | Estoque > Pendentes | **Confirmar** o palpite da IA (ou **Editar**), ou **Não é celular**; **Confirmar todas as sugestões completas** para aceitar de uma vez. |
| Corrigir o modelo, a marca, a capacidade, a cor ou o estado de um aparelho que veio do ERP | Estoque > Importados | Buscar, **Corrigir**, salvar (preço e quantidade vêm do ERP). |
| Editar as taxas do cartão que vêm do ERP | Ajustes > bloco Conexão com o ERP (Ajustes finos) | Desligar **Usar as taxas do cartão do ERP** e **Salvar**; depois editar na aba Taxas. |
| Mudar quem recebe quantos clientes | Onboarding (Vendedores e distribuição) | Ajustar os percentuais (somam 100) e **Salvar**. |
| Pausar ou religar a IA da loja (feriado, reforma) | Ajustes > interruptor **IA atendendo** (topo) | Clicar; ao desligar, confirmar **Desligar**. A IA só responde de novo quando você religar. |
| Ligar o follow-up | Ajustes > bloco Follow-up automático | Clicar no interruptor; se pedir as horas, preencher em **Ajustar detalhes** e **Salvar detalhes**. |
| Cadastrar o horário da loja (para a IA e o Desempenho) | Ajustes > bloco Horário da loja | Marcar Aberto/Fechado e as horas de cada dia, escrever a observação se quiser, **Salvar horário**. |
| Escolher em que horas a IA atende | Ajustes > bloco Horário da IA | Marcar **Horário próprio**, abrir os dias e preencher início e fim, **Salvar horário**; fora dele o vendedor é avisado e a IA responde na abertura. |
| Conectar o ERP (chave do Mercado Phone) | Ajustes > bloco Conexão com o ERP | Seguir o passo a passo de 4 passos: colar a chave, testar, escolher a unidade e sincronizar. |
| Dar a voz da loja à IA (tom, emojis, expressões) | Ajustes > bloco Voz da IA | Responder as 9 perguntas, marcar o aceite e enviar; já vale na próxima mensagem da loja. |
| Conectar ou desvincular o WhatsApp (gerente ou admin geral) | Onboarding (Conectar WhatsApp) ou Ajustes > bloco **WhatsApp** | **Conectar** e ler o QR; **Desvincular** para tirar o número. |
| Enviar o onboarding à equipe | Onboarding (Revisão e envio) | Completar as abas e **Enviar onboarding**. |
| Testar a IA (mesmo antes da liberação) | Conversas ou Ajustes > **Testar a IA** (Simulador) | Conversar; **Nova conversa** para recomeçar. |
| Ver o que a IA fez numa resposta | Simulador (barra de depuração) | Abrir a rodada em **Rastro**; **Copiar** o estado em JSON. |
| Dizer que uma resposta da IA está errada | Conversas ou Simulador | **Apontar erro** na mensagem, escrever a **resposta certa** e **Enviar**; acompanhe em Erros apontados. |
| Ver o que a equipe decidiu sobre meus apontamentos | Erros apontados | Filtrar por situação; ler a nota da equipe. |
| Ver como a IA está atendendo | Desempenho | Escolher o período; custo, erros e tempos ficam em **Detalhes técnicos**. |
| Conferir como a IA se saiu nas conversas reais (admin) | Qualidade da IA | Escolher loja e período; abrir uma violação; **Não é erro** se for o caso. |
| Rodar o eval da IA, conferir o juiz e decidir os casos (admin) | Eval da IA | **Rodar eval**; abrir a rodada e o caso; **Concordo**/**Discordo** e **Decisão do caso**; **Exportar curadoria**. |
| Decidir os erros que as lojas apontaram e escrever regras (admin) | Erros apontados (menu do admin) | Abrir a linha, escrever a nota e a regra, escolher **Vira regra**, **Não é erro** ou **Já resolvido**. |
| Liberar a IA de uma loja, criar loja ou redefinir a senha do dono (admin) | Lojas | **Liberar IA**, **Nova loja** ou **Redefinir senha** no cartão da loja. |
| Olhar uma loja como admin | Lojas ou seletor de loja | **Abrir** (ou escolha no seletor do topo); **Sair da loja** na faixa volta à lista. |
| Trocar minha senha | Trocar senha | Seguir os 3 passos acima. |

## Quando algo não parece certo

| Sintoma | Provável causa | O que fazer |
|---|---|---|
| "Tempo real indisponível, reconectando…" | Conexão com o servidor caiu. | Aguarde; volta sozinha. Se persistir, recarregue a página. |
| "Não foi possível carregar o kanban" / "...o desempenho" | Servidor fora do ar ou sem rede. | **Tentar de novo**; se persistir, avise o time técnico. |
| "Não foi possível carregar a sessão" | A API não respondeu ao abrir o painel. | **Tentar de novo**. |
| Não consigo assumir a conversa | A conversa não é sua (outro vendedor a atende), ou o login de vendedor não está ligado a um vendedor ativo. | Conversa de outro vendedor: só o gerente a vê. Login sem vendedor ligado: o gerente refaz o acesso em Ajustes > Equipe e acessos. |
| O vendedor é levado ao login ao abrir uma tela de gerente | O painel trata 403 como sessão inválida; o vendedor só tem Hoje e Conversas. | Voltar a **Conversas**. Se aconteceu numa tela dele, é um bug (a tela chamou uma rota só do gerente): avise o time técnico. |
| "Este e-mail já tem acesso" ao dar acesso | O e-mail pertence a um login ativo, ou a um login de **outra** loja (o e-mail é único no sistema). | Usar outro e-mail. Um login **tirado** da mesma loja volta com senha nova. |
| Não ouço o som nem vejo a notificação de conversa nova | O navegador só libera o som depois do seu primeiro clique; a notificação exige permissão; ou o painel está em **Silenciar**. | Clicar na página, usar **Ativar avisos** (se aparecer) e conferir se está em **Silenciar** (o botão diz **Tirar do silêncio**). Com a permissão negada no navegador, só liberando nas configurações dele. |
| A conversa continua "Nova" para o vendedor, mesmo depois de o gerente abri-la | O visto é por login: só abrir com o login do vendedor tira o "Nova" dele. | Pedir ao vendedor para abrir a conversa. Para o gerente, a linha mostra **Nova (nome)**. |
| Campo de resposta bloqueado | A conversa está com a IA ou com outro vendedor. | **Assumir conversa** (se for sua vez) ou aguarde. |
| Sumiu uma conversa da Lista ou do Quadro | Há um período escolhido e ela começou fora dele (mesmo com mensagem hoje), ou o filtro de vendedor a esconde. | Voltar o período para **Todas** e conferir o filtro de vendedor. |
| Conversa sem campo de resposta, com "Conversa do Simulador" | É uma conversa de teste, só para leitura. | Para testar de novo, usar o **Simulador**. |
| Mensagem do vendedor com "o canal ainda não envia" | O canal do cliente não está conectado ou não envia. | Conecte o WhatsApp ou fale pelo canal original. |
| Etapa do Onboarding que continua como "Falta" na trilha | Falta algum item (o texto amarelo sob o título diz qual; com vários, "Faltam N itens" e a lista no "?"). | Complete e use **Salvar e continuar**; o progresso atualiza sozinho. |
| **Enviar onboarding** desabilitado | Há pendências nas outras abas (a lista "O que falta para enviar" mostra quais). | Complete as etapas que faltam. |
| A IA não responde clientes reais | A situação da loja não é Liberado (veja o aviso no topo) **ou** o dono desligou o interruptor **IA atendendo** em Ajustes. | Enviar o onboarding e aguardar a liberação da equipe; se estava liberada, ver se foi suspensa; ver se o interruptor está ligado (na tela Lojas, o selo "IA desligada pela loja" mostra isso). No Simulador a IA responde mesmo assim. |
| A IA não responde nem no Simulador | A sessão do Simulador não está registrada (ex.: o Redis foi limpo) ou a loja não tem LLM configurado. | Clique em **Nova conversa** e tente de novo. |
| Planilha rejeitada | Erro de formato ou valor (aba, linha e coluna indicadas). | Corrija o arquivo e importe de novo; nada foi gravado. |
| Conversa passou para o vendedor com "A IA não conseguiu concluir uma consulta: confirme com o cliente" | Uma consulta da IA (estoque ou outra ferramenta) falhou duas vezes (serviço fora do ar ou erro; no Desempenho conta como falha técnica) e o cliente recebeu "Vou pedir pro vendedor confirmar isso pra você, ele já te chama." | **Assumir conversa** e confirmar com o cliente; se repetir, avise o time técnico (estoque ou ERP). |
| Conversa passou para o vendedor com "O cliente mandou algo que a IA não consegue abrir (vídeo, localização ou contato): veja a conversa e responda" | O cliente mandou um vídeo, uma localização ou um contato; a IA não abre esses formatos. Ele recebeu "Vou chamar alguém da equipe pra ver isso com você." e a conversa mostra a mensagem como "[cliente enviou um vídeo]" (o arquivo em si não aparece no painel; no Desempenho conta como falha técnica). Se a conversa já era sua, você só recebe o aviso | **Assumir conversa** (ou responder) e, se precisar do vídeo, abrir o WhatsApp da loja. Figurinha e reação no meio da conversa não aparecem; como primeira mensagem, a IA cumprimenta |
| Conversa passou para o vendedor com "A IA não conseguiu responder à última mensagem do cliente: responda você pelo painel" | O atendimento da IA falhou ou demorou demais duas vezes na mesma mensagem (no Desempenho conta como falha técnica). O cliente recebeu "Vou pedir pro vendedor te responder, ele já te chama." A IA tenta de novo sozinha uma vez antes disso, e uma varredura a cada minuto pega mensagens que ficaram 5 minutos sem resposta | **Assumir conversa** e responder o cliente; se acontecer com frequência, avise a equipe |

## Notas para quem mantém o painel

- Estrutura de pastas, rotas, hooks e design system: [apps/frontend.md](apps/frontend.md).
- O que o servidor devolve (kanban, eventos em tempo real, métricas): [apps/painel-api.md](apps/painel-api.md).
- Criar uma loja e o primeiro login, e redefinir senha, são tarefas do time técnico: `scripts/criar_loja.py` e `scripts/redefinir_senha.py` (ver [apps/auth.md](apps/auth.md)). Não há cadastro público nem recuperação por e-mail. **Loja criada por `criar_loja.py` nasce com a IA desligada**; liberar, suspender e ler as respostas do onboarding é `scripts/liberar_loja.py` (ver [apps/onboarding.md](apps/onboarding.md)).
- Criar, listar, desativar e reativar o login de admin (que vê Lojas e a Qualidade da IA) é `scripts/admin.py --criar --email ...` (ver [apps/auth.md](apps/auth.md)); criar loja, liberar/suspender e redefinir senha também têm tela em Lojas; refazer a análise de um dia perdido é `scripts/qualidade.py --analisar --dia AAAA-MM-DD` (ver [apps/qualidade-ia.md](apps/qualidade-ia.md)); aplicar a curadoria exportada da tela Eval da IA nos casos do repositório é `python -m evals.passo.curadoria aplicar <arquivo> [--simular]` (ver [apps/curadoria-eval.md](apps/curadoria-eval.md)).
- Dados de demonstração para a tela de Desempenho: `scripts/popular_metricas_demo.py` (ver [desempenho.md](desempenho.md)).
- Deploy do painel: [deploy-vps.md](deploy-vps.md).
- **Texto curto no painel (spec 021).** O texto de apoio que fica à vista (dica, descrição de cartão, diálogo, página, `<p>`) tem no máximo **60 caracteres, uma frase, sem ";" e sem a palavra "lead"** (no painel é "cliente" ou "conversa"). Explicação, exemplo e consequência vão para o **"?"**; o que raramente se mexe vai para um bloco fechado. O teste `frontend/src/test/painel-sem-texto-longo.test.ts` varre o código de todas as telas e quebra o build se um texto novo passar do limite (regras e exceções em [apps/frontend.md](apps/frontend.md#varredor-de-textos-curtos-srctesttextos-curtosts)). Ao escrever tela nova ou mexer num texto, siga a regra; os nomes de tela e botões citados neste guia são os que o painel mostra hoje.
