# DESIGN.md — EquAItor: guia da marca e do design system

Fonte da verdade visual do painel (`frontend/`). Em conflito com qualquer outro arquivo, este vence.
Vitrine viva em **`/design`**: a seção "Marca" mostra o que está aqui (logo, símbolo, linha do eixo, horizonte, arte do eixo, paleta e assinatura da IA), nos dois temas.

Identidade **Equatorial Axis** (spec 018), revisada pelo designer (spec 040): preto neutro e claro novos, ciano `#00DAFF`, fonte Axiforma, símbolo e logotipo redesenhados (com ®) e a frase "Inteligência de negócio através de IA.". É a marca oficial no painel; as identidades anteriores estão só no histórico (fim deste documento).

Partes: 1 Marca · 2 Logo · 3 Cor · 4 Tipografia · 5 Voz e tom · 6 Assinatura da IA · 7 Layout e navegação · 8 Design system (tokens, regras de uso, componentes, gráficos, etapas, DataGrid) · 9 Validação da paleta.

---

## 1. Marca

**Nome.** EquAItor, sempre escrito assim: "Equ" + "AI" + "tor". No logotipo o "AI" aparece em gradiente. Em texto corrido, mantenha a grafia, sem caixa alta ("EQUAITOR") nem baixa ("equaitor").

**Posicionamento.** EquAItor é a **marca-mãe**: uma casa de produtos de inteligência aplicada a empresas. Este painel é o primeiro produto da casa, o **Atendimento**: a IA que atende, qualifica e entrega a venda pronta para o time. Por isso o topo da barra lateral mostra "EquAItor" e, abaixo, o descritor "Atendimento" (§2).

**Frase da marca.** "Inteligência de negócio através de IA." Aparece sob o logo na tela de login, no fecho da landing e na vitrine `/design` (§7). O logo leva o ® no login e no topo da landing; na barra lateral e nos tamanhos pequenos, não.

**Personalidade.** Precisa, confiável, contemporânea e ousada. Fala direto e de forma humana (§5): mostra o que a IA fez e deixa a decisão com a pessoa.

**Conceito do símbolo.** Um anel cortado por uma lente horizontal: o eixo, a linha do equador. No produto, esse eixo separa e equilibra os dois lados do atendimento, a **IA** e o **vendedor**. A IA atende, qualifica e entrega a venda pronta; o vendedor decide e fecha. Componente `SimboloEquador` (§2).

**Direção visual: preto e o gradiente do eixo.** Fundo preto neutro (`#0C0C0C`) como base, roxo (Purple) e ciano (Axis Cyan) como acentos e um gradiente do roxo ao ciano que aparece **só na marca e na IA** (§3). Painel **operacional**: denso, legível, em **pt-BR**, para vendedor e gerente em sessões longas.

- **Preciso**: superfícies neutras (sem matiz); cor é informação (etapa, estado) ou assinatura (marca, IA), nunca decoração.
- **Denso**: texto base 14 px, espaçamento em múltiplos de 4 px, listas e cards compactos.
- **Legível**: contraste alto, hierarquia por peso e tamanho (não por cor), ícones sempre com rótulo na navegação (ou `aria-label` + `title` quando a barra está recolhida).
- **Escuro por padrão**: o tema padrão é o escuro (sem escolha salva, o painel abre escuro); quem escolheu o claro continua nele (§7). Os dois temas usam os mesmos nomes de token.
- **Escopo escuro local**: a barra lateral, o login e a landing são sempre pretos, qualquer que seja o tema da página (§7).
- Idioma da interface e das datas: pt-BR; moeda em R$.

**O que a marca é.** Um colega competente e atual: direto, confiável, que mostra o que a IA fez e deixa a decisão com a pessoa.
**O que a marca não é.** Decorativa (o gradiente não enfeita tela nem indica estado), alarmista (nada de vermelho ou cor de marca para chamar atenção) nem informal demais (sem gíria, sem emoji na interface).

Personalização de marca por loja está fora do escopo: o painel é sempre EquAItor. O chat web existe só dentro do painel (Simulador); não há tela pública com a marca da loja.

---

## 2. Logo

Componentes em `frontend/src/components/ui/marca.tsx`. São SVG inline: o gradiente lê os tokens `--eixo-de` e `--eixo-ate` e as letras herdam a cor do texto; nenhuma cor fixa no código.

| Variação | Componente | Quando usar |
|---|---|---|
| Completo | `<Logotipo />` (`tamanho` `sm` / `md` / `lg`) | Topo da barra lateral aberta e da barra do celular (com `descritor="Atendimento"`, sem ®), login (`lg`, com `registro`), topo (`md`, com `registro`) e rodapé (`sm`) da landing |
| Completo com ® | `<Logotipo registro />` | Só no login e no topo da landing. O ® vem depois do nome; é ignorado no `compacto` e no `sm`, e fica fora do nome acessível ("EquAItor") |
| Compacto | `<Logotipo compacto />` | Barra recolhida e qualquer espaço estreito; só o símbolo, com o nome acessível "EquAItor" |
| Selo | `<SeloEquaitor />` | Só na vitrine `/design` ("feito com" + logotipo `sm`) |
| Símbolo solto | `<SimboloEquador tamanho tom titulo />` | Assinatura da IA (§6), ícones de marca |
| Linha do eixo | `<LinhaEixo />` | Fio em gradiente que estica na largura do contêiner; separador da marca, decorativo (`aria-hidden`) |
| Horizonte | `<Horizonte />` (`traco`, padrão 5) | Arco em gradiente ao fundo do login (traço padrão) e do fecho da landing (lá com `traco={2}`, porque o arco fica mais largo que a tela), sempre em escopo escuro; decorativo (`aria-hidden`) |
| Arte do eixo | `<ArteEixo />` | Sem uso em tela por enquanto (fica no design system e na vitrine): símbolo grande, três órbitas e a linha do eixo cruzando o painel, que some nas bordas; sempre em escopo escuro; decorativa (`aria-hidden`), estica na largura do contêiner (`h-auto w-full`) |

- **Desenho.** Os caminhos vêm dos vetores da marca revisada (reconstrução provisória em `docs/specs/040-identidade-revisada/vetores/`, até chegarem os SVGs do designer). O nome é desenho em curvas, não fonte: "Equ" e "tor" em `text-foreground`, "AI" e o símbolo com o gradiente do eixo. Se a marca for redesenhada, só `marca.tsx` e `icon.svg` mudam.
- **Gradiente com id único.** Cada instância gera o próprio `id` de gradiente com `useId()`: vários símbolos na mesma tela (lista de conversas) mantêm o gradiente, e um não apaga o do outro.
- **Descritor.** `descritor="Atendimento"` põe, sob o nome, um texto pequeno em caixa alta (`text-muted-foreground`, espaçamento largo entre letras). Fica fora do nome acessível do logo e some no `compacto`. Só o shell usa; é o nome do produto dentro da marca-mãe.
- **Acessibilidade.** O logotipo é um único `role="img"` com nome "EquAItor"; o símbolo e as letras dentro dele são decorativos. `SimboloEquador` é `aria-hidden` por padrão; passe `titulo` para virar `role="img"`. Em telas com o logo no celular e na barra lateral, o nome aparece duas vezes no DOM (cada um em seu `header`/`aside`).
- **Tons do símbolo** (`tom`): `marca` (gradiente do eixo, padrão) e `atual` (uma cor só, `currentColor`, para o caso de o gradiente não caber). Não existe mais um tom próprio da IA: a IA usa o símbolo no tom `marca` mais o texto "IA" (§6).
- **Tamanhos do símbolo** (largura; o símbolo é cerca de 2,1 vezes mais largo que alto): `xs` 24 px (mínimo absoluto), `sm` 32 px, `md` 44 px, `lg` 64 px. No `xs` o anel e a lente ganham um contorno extra do mesmo gradiente, para não virarem fios.
- **Tamanhos do logotipo completo** (altura das letras / do símbolo): `sm` 24/16 px, `md` 28/20 px, `lg` 40/28 px. O símbolo fica mais baixo que as letras porque é ~2,1× mais largo que alto: assim o `md` (~195 px de largura) cabe na barra lateral aberta (208 px úteis) e o `lg` com ® (~285 px) cabe no login em 360 px. `larguraLogotipoPx` (em `marca.tsx`) faz a conta e o teste confere.
- **Respiro mínimo**: uma vez a altura do símbolo em volta do logo, livre de texto, bordas e outros elementos.
- **Tamanho mínimo**: 24 px de largura (o símbolo `xs`). Abaixo disso, não use o logo.
- **Fundos permitidos**: o preto `#0C0C0C` (a barra lateral, o login e a landing, nos dois temas), `background`, `card`, `muted` e `sidebar`. Não coloque o logo sobre `primary`/`brand` (o gradiente some), sobre `ia`, sobre cores de estado ou sobre fotos. Se o símbolo precisa ficar sobre um fundo `primary`/`brand`, ele vai dentro de um chip `bg-card` (é o que o balão da IA faz).
- **Favicon**: `frontend/src/app/icon.svg` (convenção do App Router): quadrado preto `#0C0C0C` de cantos arredondados com o símbolo em gradiente (`#7C3AED` → `#00DAFF`). É o **único lugar com cor fixa permitida** (hex literais): o ícone da aba vive fora da página e não enxerga as variáveis CSS. Não varia com o tema. Se o gradiente ou o preto mudarem, atualize o arquivo junto.

**Não faça:**
1. **Esticar ou achatar** o logo: mantenha a proporção; dimensione só por `tamanho`.
2. **Recolorir fora dos tokens**: nada de cor própria, nem de preto/branco crus. Só os tons `marca` e `atual`.
3. **Girar ou inclinar**: a lente do eixo é sempre horizontal.
4. **Contornar, sombrear ou aplicar efeito** (outline, glow, sombra) nem trocar o gradiente por outro.
5. **Pôr o gradiente no nome inteiro**: o gradiente é só o "AI" e o símbolo; "Equ" e "tor" ficam na cor do texto.
6. **Usar o gradiente fora da marca e da IA**: botão, estado, etapa e gráfico nunca levam gradiente (§3).

---

## 3. Cor

Duas paletas que nunca se misturam:

- **Paleta da marca** (Purple, Axis Cyan, Preto e Claro; tokens `brand`, `eixo-*`, `ia`): identidade e assinatura.
- **Paleta funcional** (`success`, `warning`, `danger`, `stage-*`, `chart-*`): informação.

**Regra de ouro: cor de marca nunca indica estado, e cor de estado nunca enfeita.** O roxo da IA não é aviso e o amarelo (`warning`) não é a IA.

### Paleta oficial (manual "Equatorial Axis")

| Cor | Hex | Papel |
|---|---|---|
| **Preto** | `#0C0C0C` | Base escura: fundo do tema escuro, da barra lateral e do login; texto no tema claro |
| **Purple** | `#7C3AED` | Início do gradiente; ação principal no tema claro |
| **Axis Cyan** | `#00DAFF` | Fim do gradiente; ação principal no tema escuro |
| **Claro** | `#EBEEF2` | Fundo do tema claro; texto no tema escuro |

Os neutros de apoio (texto secundário, bordas, superfícies) são cinzas derivados do Preto e do Claro, sem matiz azul forte.

**Proporção: 65% base, 25% neutros, 10% acentos.** Roxo e ciano são acento: poucos e pequenos, nunca uma tela inteira.

### Regra do gradiente

- **Gradiente só na marca e na IA**: o logo, o símbolo (inclusive o da assinatura da IA), a linha do eixo, a arte do eixo e o horizonte. Vai do Purple ao Axis Cyan (`--eixo-de` → `--eixo-ate`): `bg-linear-to-r from-eixo-de to-eixo-ate` em classes, ou `var(--eixo-de)` e `var(--eixo-ate)` nos `<stop>` de um SVG.
- **Esmaecer a ponta é permitido só na `ArteEixo`**: os dois trechos da linha do eixo vão da cor do eixo até transparente (a mesma cor com `stop-opacity` 0, nunca outro matiz) nas bordas do painel. Nenhum outro uso do gradiente esmaece, e nenhuma cor nova entra.
- **Nunca** em botão, estado, etapa do kanban, série de gráfico ou fundo de bloco.
- No tema claro o **ciano nunca é cor de texto nem de botão** (não tem contraste sobre claro): só aparece dentro do gradiente. No tema escuro, o roxo da marca não serve de texto: o texto de destaque usa o roxo clareado (`--ia`).

### Paleta da marca (tokens)

| Token | Classe Tailwind | Claro | Escuro | Papel |
|---|---|---|---|---|
| `--eixo-de` | `bg-eixo-de`, `from-eixo-de` | `oklch(0.541 0.247 293)` | igual | Purple: início do gradiente (igual nos dois temas) |
| `--eixo-ate` | `bg-eixo-ate`, `to-eixo-ate` | `oklch(0.818 0.145 216)` | igual | Axis Cyan `#00DAFF`: fim do gradiente (igual nos dois temas) |
| `--brand` | `bg-brand`, `text-brand` | `oklch(0.541 0.247 293)` (Purple) | `oklch(0.818 0.145 216)` (Axis Cyan) | A ação principal. `--primary`, `--sidebar-primary` e `--ring` seguem a marca |
| `--brand-foreground` | `text-brand-foreground` | `oklch(1 0 0)` | `oklch(0.154 0 0)` (Preto) | Texto sobre `brand` / `primary` |
| `--ia` | `text-ia`, `border-ia` | `oklch(0.491 0.241 293)` (roxo escurecido) | `oklch(0.709 0.159 294)` (roxo clareado) | Texto e borda do rótulo da IA |
| `--ia-foreground` | `text-ia-foreground` | `oklch(0.3 0.12 293)` | `oklch(0.9 0.05 295)` | Texto sobre `ia-muted` |
| `--ia-muted` | `bg-ia-muted` | `oklch(0.95 0.032 295)` | `oklch(0.28 0.08 293)` | Fundo suave do selo da IA (`DonoBadge ia`) |

### Paleta funcional

| Grupo | Tokens | Claro | Escuro |
|---|---|---|---|
| Sucesso | `--success` | `oklch(0.55 0.14 150)` | `oklch(0.72 0.15 150)` |
| Atenção | `--warning` | `oklch(0.84 0.15 92)` (amarelo) | `oklch(0.9 0.14 100)` |
| Erro | `--danger` (`--destructive` é alias) | `oklch(0.55 0.21 27)` | `oklch(0.7 0.19 25)` |
| Etapas do kanban | `--stage-novo-contato` (cinza) | `oklch(0.58 0.03 255)` | `oklch(0.62 0.03 255)` |
| | `--stage-interesse-identificado` (laranja) | `oklch(0.66 0.17 55)` | `oklch(0.66 0.17 55)` |
| | `--stage-interesse-qualificado` (azul profundo) | `oklch(0.5 0.12 250)` | `oklch(0.52 0.14 250)` |
| | `--stage-com-vendedor` (rosa) | `oklch(0.66 0.17 350)` | `oklch(0.67 0.15 350)` |
| | `--stage-venda-fechada` (verde) | `oklch(0.54 0.13 150)` | `oklch(0.66 0.15 150)` |
| Gráficos | `--chart-1` a `--chart-5` (azul profundo, laranja, rosa, verde, cinza) | `0.52 0.11 250`, `0.66 0.17 55`, `0.66 0.17 350`, `0.54 0.13 150`, `0.58 0.03 255` | `0.52 0.14 250`, `0.66 0.17 55`, `0.67 0.15 350`, `0.66 0.15 150`, `0.62 0.03 255` |

As etapas e as séries dos gráficos **não usam roxo nem ciano**: o funil e os gráficos foram revalidados para não se confundirem com a marca nem com a IA (§9). O azul profundo (matiz 250) se separa do ciano pela luminosidade; o laranja ficou livre porque a IA não o usa.

### Superfícies (neutras)

No escuro as superfícies não têm matiz (croma 0); no claro são derivadas do Claro `#EBEEF2` (matiz 255 a 258, croma baixo).

| Token | Claro | Escuro |
|---|---|---|
| `--background` | `oklch(0.948 0.006 255)` (Claro `#EBEEF2`) | `oklch(0.154 0 0)` (Preto `#0C0C0C`) |
| `--card`, `--popover` | `oklch(1 0 0)` | `oklch(0.2 0 0)` |
| `--muted` | `oklch(0.925 0.007 256)` | `oklch(0.235 0 0)` |
| `--sidebar` | `oklch(0.154 0 0)` (Preto) | `oklch(0.154 0 0)` (Preto) |
| `--foreground` | `oklch(0.154 0 0)` (Preto) | `oklch(0.948 0.006 255)` (Claro) |
| `--muted-foreground` | `oklch(0.487 0.014 260)` (cinza neutro) | `oklch(0.705 0 0)` (cinza neutro) |
| `--border` | `oklch(0.896 0.009 258)` | `oklch(0.293 0 0)` |

No tema escuro a barra lateral tem o mesmo fundo do conteúdo (Preto): a separação é a borda `sidebar-border`. A lista completa de tokens (secundário, accent, bordas, sidebar) fica em `frontend/src/styles/tokens.css`, a única fonte de valores.

### Valores finais (hex aproximado do oklch de `tokens.css`)

| Token | Claro | Escuro |
|---|---|---|
| `eixo-de` | `#7C3AED` | `#7C3AED` |
| `eixo-ate` | `#03DAFF` | `#03DAFF` |
| `ia` | `#6E28D9` | `#A88BFA` |
| `warning` | `#EEC743` | `#F4E06A` |
| `stage-novo-contato` | `#6F7C8C` | `#7A8798` |
| `stage-interesse-identificado` | `#DE6F00` | `#DE6F00` |
| `stage-interesse-qualificado` | `#2266A4` | `#116BB5` |
| `stage-com-vendedor` | `#DB5FA1` | `#D76AA2` |
| `stage-venda-fechada` | `#258343` | `#3EAB5E` |
| `chart-1` | `#316CA5` | `#116BB5` |
| `chart-2` | `#DE6F00` | `#DE6F00` |
| `chart-3` | `#DB5FA1` | `#D76AA2` |
| `chart-4` | `#258343` | `#3EAB5E` |
| `chart-5` | `#6F7C8C` | `#7A8798` |

### Validação

A paleta foi validada com o método da spec 002 (`validate_palette` da skill `dataviz`), refeito na spec 040 (preto neutro, Claro e Axis Cyan novos), nos dois temas: contraste WCAG, e separação por ΔE em OKLab em visão normal e sob protanopia e deuteranopia. A tabela completa, par a par, está na §9 (e em `docs/specs/040-identidade-revisada/validacao-paleta.md`); o cálculo roda a cada CI em `frontend/src/styles/tokens.test.ts`. Critérios:

- Contraste ≥ 4,5:1: `brand` × `brand-foreground`, `foreground` × `background` e `card`, `muted-foreground` × `card` e `muted`, `ia` × `card` e `ia-muted`.
- Contraste ≥ 3:1: `ring` × `background`; cada `stage-*` e `chart-*` × `card`.
- ΔE ≥ 15 (visão normal) e ≥ 8 (pior daltônico) entre cada um de `eixo-de`, `eixo-ate`, `ia` e cada `stage-*` e `chart-1..4`, e entre pares vizinhos de `stage-*` e de `chart-*`.
- `warning` × `ia` e `warning` × `stage-*`: ΔE ≥ 15 em visão normal.

Todos os pares passam nos dois temas; nenhum critério foi relaxado, e as etapas, os gráficos e a IA não precisaram de ajuste com as superfícies neutras. Os pares com menos folga: no escuro, `ia` × `stage-com-vendedor` (ΔE 15,0) e `stage-com-vendedor` × `stage-venda-fechada` (8,1 sob daltonismo); no claro, `stage-interesse-qualificado` × `stage-com-vendedor` (8,1 sob daltonismo) e `ia` × `stage-interesse-qualificado` (8,9). Mexeu nesses tokens? Rode `tokens.test.ts`.

Decisões que a validação forçou:
- O azul e o violeta antigos das etapas colidiam com o ciano e o roxo da marca. Saíram; entraram o **laranja** (`stage-interesse-identificado`, `chart-2`) e um **azul mais fundo** (`stage-interesse-qualificado`, `chart-1`).
- Ordem categórica dos gráficos: azul, laranja, rosa, verde, cinza. O rosa de `chart-3` é o mesmo de `stage-com-vendedor`.
- No escuro, azul e rosa vizinhos colapsavam sob daltonismo: o rosa ficou claro e o azul ficou fundo, para separar pela luminosidade. Etapas e séries do escuro ficam com L entre 0,52 e 0,67.
- `ia` no claro é o roxo escurecido, porque o roxo da marca dá menos contraste sobre o fundo suave da IA; no escuro é o roxo clareado.
- `warning`, `success` e `danger` não mudaram.

### Regras de uso derivadas

1. **`--warning` é cor de ícone e de fundo, não de texto em fundo claro** (o amarelo não tem contraste como texto). Aviso em texto usa `muted-foreground` com o ícone em `text-warning` (ex.: "Tempo real indisponível, reconectando…" na inbox e no kanban).
2. **Símbolo sobre fundo `primary`/`brand` vai dentro de um chip `bg-card`** (o gradiente some sobre a cor de ação).
3. **`DonoBadge ia`**: o símbolo em gradiente sobre `bg-ia-muted` é decorativo; o texto "IA" (em `foreground`, com borda `ia`) carrega o significado. Não replique esse par com um símbolo que seja a única informação.
4. **Nada de informação só por cor**: etapa, estado e variação sempre têm texto (e seta, nos indicadores).

---

## 4. Tipografia

Duas famílias: a **Axiforma** (fonte da marca, arquivos locais em `frontend/src/app/fonts/`, pesos 400, 500, 600 e 700, carregada por `next/font/local` no layout raiz) e a Geist Mono (`next/font/google`), ligadas em `globals.css`:

| Família | Token / classe | Uso |
|---|---|---|
| **Axiforma** | `--font-heading` · `font-heading` e `--font-sans` · `font-sans` (padrão do `<html>`) | Títulos (h1, h2, h3) do design system (`PageHeader`, `CardTitle`, `CartaoGrafico`, `EmptyState`, `DialogTitle`, `SheetTitle`) e o texto da interface: descrições, tabelas, listas, formulários, rótulos |
| **Geist Mono** | `--font-mono` · `font-mono` | Preços, números de tabela, códigos, IDs |

Os dois tokens (`--font-heading` e `--font-sans`) apontam para a mesma família, a Axiforma; a hierarquia vem do peso e do tamanho. O nome EquAItor é desenho em curvas (§2), não texto. A Axiforma é mais larga que a fonte anterior: se uma tabela ou card quebrar, ajuste `--font-size-base` e `--line-height-base`, nunca uma tela só.

Escala (painel denso):

| Papel | Classes |
|---|---|
| Texto base | `text-base` = 14 px (`--font-size-base`), entrelinha `--line-height-base` |
| Texto de apoio, rótulos, dicas | `text-sm` / `text-xs`, `text-muted-foreground` |
| Título de página (`PageHeader` h1) | Axiforma, `font-heading text-xl font-semibold` |
| Título de seção (h2, h3, card, diálogo) | Axiforma, `font-heading text-base` (`font-semibold` ou `font-medium`) |
| Descritor do logotipo | Axiforma `font-medium`, caixa alta, `tracking-[0.2em]`, `text-muted-foreground`; `sm` 0,5 rem, `md` 0,625 rem, `lg` `text-xs` |

Todo título de componente do design system usa `font-heading`; título novo em feature também. Hierarquia por peso e tamanho, não por cor. Números que se comparam (preços, parcelas) em `font-mono`, alinhados à direita.

---

## 5. Voz e tom

Falamos com o vendedor como um colega: direto, em pt-BR, sem jargão técnico, sem culpar o usuário e sempre dizendo o que fazer em seguida.

**Princípios**
1. **Diga o que aconteceu e o que fazer.** "Não foi possível salvar. Verifique a conexão e tente de novo."
2. **Palavras do balcão, não do sistema.** "Conversa", "cliente", "vendedor"; nunca "payload", "lead transferido", "entidade", "stream".
3. **Curto e específico.** Uma frase; a causa só quando ajuda a agir.
   - **No máximo uma frase de apoio por cartão; o resto vai para o "?".** O texto de apoio (`dica`) cabe numa frase curta; explicação, exemplo e consequência vão em `ajuda`, atrás do botão "?" ao lado do título (`AjudaCampo`, `CartaoPergunta`, `Campo`, `CartaoGrafico`). Mover o texto, nunca apagar a regra de negócio.
   - **Texto de apoio à vista: no máximo 60 caracteres, uma frase, sem ";" e sem a palavra "lead"** (diga "cliente" ou "conversa"). Vale para `dica`, `descricao`/`description`, `CardDescription`, `DialogDescription`, `SheetDescription` e `<p>`. Fora da regra: o texto dentro do "?", mensagens de erro, `placeholder`, a dica de passar o mouse do `StatTile` e o que vem do servidor. O varredor `frontend/src/test/textos-curtos.ts` confere o código das telas e o teste quebra se um texto novo passar do limite; exceção pontual só com o comentário `// texto-longo-ok: <motivo>` na linha anterior.
   - **Estado e etapas em poucas palavras:** liga/desliga é o `Interruptor` ("Ligado"/"Desligado" ao lado); situação é o `Selo` (bolinha + palavra); etapas em ordem são a `SequenciaPassos`; o que o usuário raramente precisa fica num `Expansivel` fechado.
4. **Sem alarme.** Erro é erro, não grita: sem CAIXA ALTA, sem ponto de exclamação, sem emoji.
5. **A IA é a IA.** Dizemos "a IA" quando foi ela; a decisão de negócio (venda fechada) é do vendedor.
6. **Acentos e pontuação corretos**, números e datas em pt-BR, moeda em R$.

**Em vez de / escreva** (as frases à direita são as do painel hoje):

| Em vez de | Escreva |
|---|---|
| "Erro 500: falha na operação" | "Não foi possível salvar. Verifique a conexão e tente de novo." |
| "Validação falhou" | "Corrija os campos destacados e salve de novo." |
| "Nenhum registro encontrado" | "Nenhuma conversa ainda" |
| "WebSocket desconectado" | "Tempo real indisponível, reconectando…" |
| "Transição de estágio inválida" | "Só o vendedor move para Venda fechada." |
| "Falha no sync ERP; rollback executado" | "A sincronização falhou. O estoque anterior foi mantido." |
| "Entidade removida com sucesso" | "Conversa apagada" |
| "Dataset vazio para o período selecionado" | "Ainda não há dados neste período" |
| "Lead transferido com sucesso" | "Passamos este cliente para você" |

Mensagens de erro de formulário aparecem junto ao campo (`Campo`, com `aria-describedby`) e, quando a ação falha como um todo, num toast (`useToast`).

---

## 6. Assinatura da IA

Tudo o que é obra da IA leva o **símbolo do equador em gradiente (tom `marca`) + o texto "IA"**. O vendedor nunca confunde o que a IA fez com o que uma pessoa fez. O gradiente é o que torna o símbolo da IA reconhecível: é a mesma marca do logo, aplicada em pequeno.

**Onde aparece**
| Lugar | Como | Componente |
|---|---|---|
| Dono da conversa (kanban e inbox) | Selo `bg-ia-muted` com borda `ia`, símbolo `xs` + "IA"; o vendedor é um selo neutro com "Vendedor" | `DonoBadge dono="ia"` |
| Balão de mensagem da IA (inbox) | Símbolo `xs` dentro de um chip `bg-card` + autor ("IA") acima do texto | `MessageBubble origem="ia"` (`origem="pessoa"` = sem símbolo) |
| Resumo do handoff (inbox) | Símbolo `xs` no título "Resumo do handoff" e "Preparado pela IA" abaixo | `painel-ficha.tsx` |

**Onde não aparece**
- No que é do vendedor (`DonoBadge vendedor`, balões `origem="pessoa"`, mensagens do cliente).
- Como **fundo de alerta**, indicador de estado, etapa do kanban ou cor de botão: o símbolo e o roxo da IA são só assinatura.
- Nas conversas com o cliente (WhatsApp e Simulador): as mensagens falam como a loja e não mencionam EquAItor.

O símbolo é decorativo (`aria-hidden`); o significado vem sempre do texto "IA". Quando o texto da IA aparece sozinho (rótulo, link), usa `text-ia`, que tem contraste ≥ 4,5:1 sobre `card` e `ia-muted` nos dois temas (§9).

---

## 7. Layout e navegação

**Shell** (`frontend/src/components/layout/app-shell.tsx`):

| Modo | Quando | Como |
|---|---|---|
| Barra aberta | ≥ `lg` (1024 px), padrão | `<aside>` de `w-sidebar` (15 rem), presa à altura da tela, no preto; topo com `<Logotipo descritor="Atendimento" />` e o nome da loja logada; itens com ícone + rótulo; rodapé com "Trocar senha", troca de tema e "Sair" |
| Barra recolhida | ≥ `lg`, por escolha | `w-sidebar-recolhida` (3,5 rem): `<Logotipo compacto />` e só ícones; cada item mantém `aria-label` e `title` (dica pelo atributo, sem componente Tooltip); botão "Recolher menu" / "Expandir menu". A escolha fica em `localStorage["equaitor:barra-recolhida"]` |
| Celular | < `lg` | Sem barra lateral. Barra superior (`h-14`, no preto) com `<Logotipo descritor="Atendimento" />` e o botão "Abrir menu", que abre a mesma navegação num `Sheet` à esquerda (também no preto); o `Sheet` fecha ao escolher um item |

- **Tema padrão escuro.** Sem escolha salva (ou com valor inválido), o painel abre no tema **escuro**, sem consultar o sistema; quem já escolheu o claro continua nele. O botão na barra (rótulo "Tema escuro" / "Tema claro") usa o hook `useTema` (`@/lib/tema`), que alterna a classe `dark` no `<html>` e grava `localStorage["equaitor:tema"]` (só a escolha explícita). A regra mora em `temaInicial` (`@/lib/tema-base`, parte pura, usada pelo layout de servidor) e o `SCRIPT_TEMA` do `<head>` a repete antes da pintura, para não piscar o tema errado. O storage bloqueado não quebra: abre escuro e o tema vale até recarregar.
- **Escopo escuro local.** A barra lateral, a barra superior do celular, o `SheetContent` do menu, a tela de login e a landing recebem a classe `dark` **no próprio contêiner**, então resolvem todos os tokens para o tema escuro (preto) mesmo com a página no tema claro, sem tokens duplicados. Regras:
  - **Só o shell, o login e a landing usam.** Conteúdo de página nunca: ele segue o tema escolhido.
  - O `SheetContent` é um portal e abre fora da barra: a classe `dark` vai nele. Outros portais (tooltip, select) abertos de dentro do escopo escuro não herdam a classe; se o shell ganhar um, ele leva `dark` também.
  - O variant `dark:` do Tailwind (`@custom-variant dark (&:is(.dark *))`) só vale para **descendentes** de um `.dark`, nunca para o próprio contêiner.
  - Um `var(--x)` declarado em `:root` já chega **resolvido** dentro do escopo: se `--primary: var(--brand)` fosse herdado do `:root`, o botão do escopo escuro sairia roxo. Por isso `.dark` em `tokens.css` redeclara todo token que em `:root` é `var(...)`, e os `--sidebar*` de `:root` são literais iguais aos do escuro. O teste `tokens.test.ts` cobre as duas regras.
- **Cabeçalho de página**: `PageHeader` (título `h1` em `text-xl font-semibold`, descrição `text-sm text-muted-foreground`, ações à direita, linha `border-b` embaixo, `mb-6`). Toda página começa por ele.
- **Conteúdo** (`<main>`): `p-4` no celular, `lg:p-6` no computador, `min-w-0` para tabelas e gráficos rolarem dentro do próprio bloco, nunca a página inteira.
- **Títulos da aba**: "<Página> · EquAItor" (template `"%s · EquAItor"` no layout raiz; cada rota define só `metadata.title`). O ícone da aba é o favicon da marca (§2).
- **Larguras de referência**:
  - **390 px** (celular): sem rolagem horizontal da página; o login cabe sem rolagem vertical; botões e itens de menu com área de toque confortável.
  - **1280 px** (computador): barra aberta de 240 px e conteúdo de ~1000 px; kanban e inbox usam a largura toda.
- **Login**: única tela sem shell além da landing, inteira em escopo escuro (`<main class="dark ...">`, preto nos dois temas). Mostra `<Logotipo tamanho="lg" registro />`, a frase da marca "Inteligência de negócio através de IA." e, ao fundo, o `<Horizonte />`: um arco bem mais largo que a tela e deslocado para baixo, para só o topo aparecer, abaixo do formulário, sem cruzar os campos em telas largas. Uma coluna só, sem coluna da marca e sem link do logo para a landing.
- **Landing**: rota `/`, pública (sem shell), inteira em escopo escuro (`<main class="dark ...">`, preto nos dois temas); quem já tem sessão é desviado para o painel antes de vê-la. Estática, com um único `h1` ("A IA atende. Seu vendedor fecha."). Seções, de cima para baixo:
  - **Topo**: `<Logotipo registro />` (com ®) à esquerda; à direita as âncoras "Como funciona" e "O painel" e o botão "Entrar" (login).
  - **Abertura**: linha pequena "Atendimento no WhatsApp", o título, uma frase de apoio, os botões "Entrar no painel" e "Ver como funciona" e, ao lado, a conversa de exemplo.
  - **Como funciona** (`id="como-funciona"`): três passos sobre a `<LinhaEixo />`; os dois primeiros levam a marca da IA e o terceiro, "Seu time".
  - **O painel** (`id="painel"`): seis cartões, cada um com ícone, título e uma frase.
  - **Fecho**: o `<SimboloEquador />`, a frase da marca "Inteligência de negócio através de IA.", o botão "Entrar no painel" e, ao fundo, o `<Horizonte />`.
  - **Rodapé**: `<Logotipo />` e "© 2026 EquAItor".
  - **Textos**: os de apoio seguem a regra de 60 caracteres (§5). A conversa de exemplo fica fora da regra, marcada com `// texto-longo-ok: conversa de exemplo da landing`; ela nunca mostra quanto vale o aparelho usado, só o valor final com a troca.

---

## 8. Design system

### 8.1 Tokens

Definidos **somente** em `frontend/src/styles/tokens.css` (`:root` = claro, `.dark` = escuro, que também é o escopo escuro local, §7) e ligados ao Tailwind em `frontend/src/app/globals.css` (`@theme inline`). Valores em `oklch`, com o hex do manual em comentário.

| Grupo | Tokens | Classe Tailwind |
|---|---|---|
| Superfície e texto | `--background`, `--foreground`, `--card`, `--popover`, `--muted`, `--muted-foreground`, `--secondary`, `--accent` (+ `-foreground`) | `bg-background`, `text-foreground`, `bg-card`, `text-muted-foreground`... |
| Marca | `--brand`, `--brand-foreground` | `bg-brand`, `text-brand`, `text-brand-foreground` |
| Gradiente da marca | `--eixo-de` (Purple), `--eixo-ate` (Axis Cyan); iguais nos dois temas | `from-eixo-de`, `to-eixo-ate` (com `bg-linear-to-r`), `var(--eixo-de)` em SVG |
| IA | `--ia`, `--ia-foreground`, `--ia-muted` | `text-ia`, `border-ia`, `bg-ia-muted` |
| Ação principal | `--primary`, `--primary-foreground` (apontam para `--brand`) | `bg-primary`, `text-primary-foreground` |
| Bordas e foco | `--border`, `--input`, `--ring` | `border-border`, `ring-ring` |
| Estados | `--success`, `--warning`, `--danger` (+ `-foreground`); `--destructive` é alias de `--danger` | `bg-success`, `text-warning`, `border-danger`... |
| Etapas do kanban | `--stage-novo-contato` (cinza), `--stage-interesse-identificado` (laranja), `--stage-interesse-qualificado` (azul profundo), `--stage-com-vendedor` (rosa), `--stage-venda-fechada` (verde) | `bg-stage-novo-contato`... |
| Sidebar | `--sidebar`, `--sidebar-foreground`, `--sidebar-accent`, `--sidebar-border`, `--sidebar-primary`, `--sidebar-ring` (a barra é sempre preta; ver §7) | `bg-sidebar`, `border-sidebar-border`... |
| Gráficos | `--chart-1` a `--chart-5`: ordem categórica fixa azul profundo, laranja, rosa, verde, cinza (valores próprios, iguais aos das etapas no mesmo matiz) | `bg-chart-1`, `fill-chart-2`... |
| Raio | `--radius` (0,5rem); escala `rounded-sm` a `rounded-4xl` derivada | `rounded-md`, `rounded-lg` |
| Espaçamento | `--space-unit` (0,25rem) alimenta `--spacing` do Tailwind | `p-4`, `gap-2`, `mb-6` |
| Tipografia | `--font-size-base` (0,875rem), `--line-height-base`; fontes `--font-heading` e `--font-sans` (as duas Axiforma), `--font-mono` (Geist Mono) | `text-base`, `font-heading`, `font-sans`, `font-mono` |
| Layout | `--sidebar-width` (15rem), `--sidebar-width-recolhida` (3,5rem) | `w-sidebar`, `w-sidebar-recolhida` |

**Cores de gráfico.** Séries entram sempre na ordem `chart-1`, `chart-2`, `chart-3`, `chart-4` (a cor segue a entidade, nunca o ranking) e nunca se geram matizes novos: acima de 4 séries, agrupe em "Outros" ou separe em gráficos. Os valores foram validados (§9): contraste ≥ 3:1 contra o card, ΔE ≥ 8 sob protanopia/deuteranopia nos pares vizinhos e ≥ 15 em visão normal, e separação do roxo, do ciano e da IA. Funil usa os tokens `stage-*` (a etapa é a entidade). Série única = uma cor. Mapa de calor = `chart-1` em degraus de opacidade. Os gráficos não seguem a marca: têm tokens próprios, e a paleta da marca e o gradiente não entram neles.

Para criar um token novo: declare em `tokens.css` nos **dois** temas (e redeclare em `.dark` se em `:root` ele for `var(...)`), ligue em `globals.css`, rode a validação (§9) e documente aqui (nas §3 e 8.1).

### 8.2 Regras de uso

1. **Nunca valores hardcoded.** Sem `#hex`, `rgb()/hsl()`, classes arbitrárias de cor (`bg-[#...]`) nem paleta crua do Tailwind (`bg-blue-500`, `text-white`). Use as classes semânticas da tabela acima. O teste `src/design-system.test.ts` varre `src/**/*.{ts,tsx}` e quebra o build se isso ocorrer. A única exceção é o favicon (`src/app/icon.svg`, §2), que não é `.ts`/`.tsx` e vive fora da página. O mesmo teste barra, nas telas (`features/`, `app/` e `components/layout`), tamanho de fonte, entrelinha e espaçamento com valor à mão (`text-[2rem]`, `py-[5.5rem]`, `-top-[2.4rem]`): use a escala (`text-3xl`, `py-22`, `-top-10`). Largura e posição de layout (`w-[160%]`, `grid-cols-[...]`) ficam de fora.
2. **Componentes reutilizáveis em `frontend/src/components/ui`** (base shadcn/ui; adicione com `npx shadcn@latest add <componente>`). Se dois lugares precisam do mesmo elemento visual, ele vai para `ui`, não para a feature.
3. **Features em `frontend/src/features/*`** (ex.: `features/kanban`, `features/inbox`). Features compõem componentes de `ui` e não definem estilos próprios de cor, raio ou fonte.
4. **Layout estrutural** (shell, sidebar) fica em `frontend/src/components/layout`.
5. **Cor comunica estado ou assinatura, nunca decoração**: etapa do kanban usa `stage-*`; sucesso, atenção e erro usam `success`, `warning`, `danger`; marca e IA usam `brand`, `ia` e o gradiente (§3 e §6). **Gradiente só na marca e na IA.**
6. **Tema escuro** é a classe `dark` no `<html>`, controlada por `useTema` (padrão escuro, §7); nenhum componente ramifica por tema (`dark:` só em casos que os tokens não resolvem, e nunca com cor crua). A classe `dark` num contêiner local (escopo escuro) é permitida **só no shell, no login e na landing** (§7).
7. **Acessibilidade**: foco visível (`ring`), `aria-current="page"` na rota ativa, `aria-label` em landmarks, texto em pt-BR; símbolos e fios decorativos `aria-hidden`.
8. **Texto da interface** em pt-BR, com acentos, na voz da §5; identificadores de código seguem as convenções do `CLAUDE.md`.

### 8.3 Componentes base (`frontend/src/components/ui`)

Vitrine viva em **`/design`** (seção "Marca" no topo, com logo, símbolo, linha do eixo, horizonte, arte do eixo, paleta oficial e assinatura da IA; depois todos os componentes e estados; o botão no topo alterna tema claro/escuro usando `useTema`, e a página abre no escuro). Features importam só de `@/components/ui/...`.

| Componente | Arquivo | Notas |
|---|---|---|
| SimboloEquador, Logotipo, LinhaEixo, Horizonte, ArteEixo, SeloEquaitor | `marca.tsx` | A marca (§2). `Logotipo` = um único `role="img"` "EquAItor"; `compacto` mostra só o símbolo; `descritor` ("Atendimento") põe o nome do produto sob o nome. `SimboloEquador` tem os tons `marca` (gradiente) e `atual`. `LinhaEixo`, `Horizonte` e `ArteEixo` são decorativos |
| Button | `button.tsx` | variantes `default` (cor `primary` = marca), `secondary`, `outline`, `ghost`, `destructive`, `link`; tamanhos `xs` a `lg` e `icon*` |
| Input, Textarea | `input.tsx`, `textarea.tsx` | erro via `aria-invalid` (borda `danger`); sempre associar `<label htmlFor>` |
| Select | `select.tsx` | base-ui; `SelectTrigger` precisa de `aria-labelledby` ou `aria-label` |
| Card | `card.tsx` | `Card`, `CardHeader`, `CardTitle` (Axiforma), `CardDescription`, `CardContent`; `size="sm"` para listas densas |
| Badge | `badge.tsx` | variantes semânticas `success`, `warning`, `danger`, `ia`; `EtapaBadge etapa=...` (5 etapas, tokens `stage-*`); `DonoBadge dono="ia"` (símbolo em gradiente + "IA", `bg-ia-muted`) ou `dono="vendedor"` (neutro, sem símbolo) |
| Avatar | `avatar.tsx` | `Avatar`, `AvatarFallback` (iniciais); tamanhos `sm`, `default`, `lg` |
| Dialog | `dialog.tsx` | foco entra no diálogo e volta ao gatilho; Esc fecha; `DialogFooter showCloseButton` |
| Sheet | `sheet.tsx` | painel lateral (`side`), mesmo contrato de acessibilidade do Dialog; é o menu do celular |
| Tabs | `tabs.tsx` | `role` tablist/tab/tabpanel; setas navegam |
| Table | `table.tsx` | tabela somente leitura |
| DataGrid | `data-grid.tsx` | tabela editável (base do onboarding): colunas tipadas, `onChange` por célula, erro por célula, adicionar/remover linha |
| Campo | `campo.tsx` | rótulo + controle + dica + erro, e `ajuda` opcional ("?" ao lado do rótulo; aberta, entra no `aria-describedby`); `children` recebe `{ id, aria-labelledby, aria-invalid, aria-describedby }` para espalhar no `Input`, `Textarea` ou `SelectTrigger` |
| SeletorCampo | `seletor-campo.tsx` | `Select` de lista fechada pronto para dentro de um `Campo`: `controle` (do `Campo`), `valor`, `itens` `{ value, label }[]`, `aoMudar(valor)` |
| FiltroDatas | `filtro-datas.tsx` | filtro de período: atalhos Todas, Hoje, 7 dias, 30 dias e "Escolher datas" (botões `xs`, o marcado com `aria-pressed`; `rotulo` nomeia o grupo) e, neste último, os campos "De" e "Até" (um lado só deixa o outro aberto); `valor` (`Periodo` de `@/lib/periodo`) e `aoMudar`. "De" depois de "Até" avisa no campo e não chama `aoMudar`. Data digitada só é aplicada ao sair do campo, com Enter ou após 1 s de pausa; a do calendário, na hora |
| Progresso | `progresso.tsx` | barra `role="progressbar"` com `atual`, `total`, `rotulo` (nome acessível) e o texto "N de M" |
| GrupoOpcoes | `grupo-opcoes.tsx` | opções em botões grandes; `modo="unica"` (radiogroup, setas movem foco e marcação) ou `"varias"` (checkboxes); `valor`/`onChange`, `desabilitado`, `somenteLeitura`, `erro`, e `campoTexto` na opção ("Outro: qual?") com `textos`/`onTextoChange`. Quebra linha a 390 px |
| CartaoPergunta | `cartao-pergunta.tsx` | cartão da pergunta: `titulo`, `dica` (uma frase curta), `ajuda` (opcional: "?" ao lado do título, texto abaixo; aberto, entra no `aria-describedby`), `erro`, conteúdo; `children` pode ser função que recebe `aria-labelledby/-describedby/-invalid` para espalhar no `GrupoOpcoes` |
| AjudaCampo | `ajuda-campo.tsx` | o "?" que mostra e esconde uma explicação logo abaixo, fechada por padrão: `rotulo` vira o nome acessível "Ajuda: <rotulo>"; botão com `aria-expanded` e `aria-controls`, sem biblioteca de popover. Para pôr o botão ao lado de um título e o texto abaixo, as partes `useAjuda`, `AjudaBotao` e `AjudaTexto` (é o que `CartaoPergunta` e `Campo` usam) |
| Capitulos | `capitulos.tsx` | cartões de capítulo no topo de um fluxo longo: `itens` `{ id, titulo, estado: "pronto" \| "agora" \| "a-seguir", detalhe? }[]`, `aoEscolher(id)`, `rotulo` (nome da lista). `<ol>` de botões, o atual com `aria-current="step"`; estado em texto ("Pronto", "Agora", "A seguir") e cor de token (`success` com check, `primary`, `muted-foreground`), nunca só cor; três colunas que quebram o texto, sem rolagem lateral a 390 px; não usa gradiente |
| TrilhaEtapas | `trilha-etapas.tsx` | trilha vertical de um fluxo em etapas: `grupos` `{ titulo, itens: { id, rotulo, estado: "feita" \| "agora" \| "adiada" \| "falta", opcional? }[] }[]`, `progresso` `{ atual, total }` (texto "N de M prontas" e `Progresso`), `aoEscolher(id)`, `rotulo` (nome da `<nav>`). Cada item é um botão com ícone e a palavra do estado ("Feita", "Agora", "Na reunião", "Falta"), nunca só cor; o "agora" leva `aria-current="step"` e `opcional` mostra o selo "opcional". Em `lg`+ é uma lista de ~14rem; abaixo disso vira o botão "Etapa N de M · <rótulo>" com `aria-expanded` que abre a lista (escolher um item fecha) |
| ListaTextos | `lista-textos.tsx` | lista de textos curtos: um `Input` por item (`aria-label` "<rotulo> N"), botão "Remover <rotulo> N" e botão de adicionar (`rotuloAdicionar`); props `valor`/`onChange`, `max` (itens), `tamanhoMax` (caracteres), `placeholder`, `desabilitado`, `somenteLeitura` (esconde os botões). O foco vai para o item recém-adicionado; itens em branco ficam na lista (quem salva decide) |
| BlocoLeitura | `bloco-leitura.tsx` | texto longo só para conferir: `titulo` (h4) e `children` (string, quebras preservadas) em fonte mono sobre `bg-muted`; `role="region"` nomeada pelo título, `tabIndex=0` para rolar por teclado (`max-h-96`) |
| BlocoAjuste | `bloco-ajuste.tsx` | o bloco da grade de Ajustes: um botão com ícone (`icone`, lucide), `nome` e `estado` em poucas palavras; nome acessível "<nome>, <estado>". Com `tom` `ok`/`atencao`/`erro` o estado é um `Selo` (bolinha + palavra, nunca só cor); `neutro` (padrão) é só texto; `estado={null}` mostra `Skeleton`. `onAbrir` ao clicar |
| PainelAjuste | `painel-ajuste.tsx` | o painel de um ajuste sobre o `Sheet`: `aberto`, `aoFechar`, `titulo`, `ajuda` opcional (o "?" ao lado do título, texto abaixo) e `children`. À direita a partir de `md` (botão Fechar); abaixo de `md` ocupa a tela toda, com "Voltar" no topo. `Esc`, Voltar e Fechar chamam `aoFechar`; foco preso |
| Toast | `toast.tsx` | `<Toaster />` no layout raiz; `useToast()` com `sucesso`, `aviso`, `erro`, `info`, `fechar` (pt-BR) |
| Skeleton | `skeleton.tsx` | `aria-hidden`; pulsa sobre `bg-muted` |
| PageHeader | `page-header.tsx` | cabeçalho padrão de página: `title` (h1), `description`, `children` (ações) |
| MessageBubble | `message-bubble.tsx` | balão de conversa: `lado` (`cliente`/`atendente`, quem escreveu), `origem` (`ia` = símbolo em gradiente num chip `bg-card` no cabeçalho do balão; `pessoa` = sem símbolo), `tipo` (`texto`, `imagem`, `audio` com `<audio controls>`), `texto`, `midiaUrl`, `horario` (HH:mm pt-BR), `autor`, `erro`; `destaque` = texto que explica o destaque (ex.: "Mensagem apontada"), escrito acima do balão com ícone e anel `warning` em volta (nunca só a cor); `perspectiva` define quem está olhando (as mensagens dele ficam à direita e em `primary`; padrão `atendente` para a inbox, o simulador usa `cliente`) |
| EmptyState | `empty-state.tsx` | ícone decorativo, título (h3), descrição e ação |
| Chart | `chart.tsx` | base shadcn sobre recharts: `ChartContainer` (`config` {série: rótulo + token de cor}, `rotulo` vira `aria-label`, `altura`), `ChartTooltipContent`, `ChartLegendContent`; cor só por `var(--color-<série>)` |
| GraficoSerie, GraficoBarras | `graficos.tsx` | linha/área por dia (uma série = área; várias = linhas, legenda, lacuna em `null`, último valor rotulado) e barras horizontais com valor na ponta; teclado via `accessibilityLayer` |
| CartaoGrafico | `cartao-grafico.tsx` | moldura do gráfico: título (h3), `ajuda` (o "?" ao lado do título), `destaque` {valor, rotulo} (o número do período, grande, sob o título), `descricao` curta opcional e `<details>` "Ver dados em tabela" (`tabela` {colunas, linhas}); `role="region"` nomeada |
| Interruptor | `interruptor.tsx` (base shadcn `switch.tsx`) | liga/desliga: `rotulo` (nome acessível), `marcado`, `aoMudar(valor)`, `desabilitado`, `ocupado` (salvando); `role="switch"` com `aria-checked` e o texto "Ligado"/"Desligado" ao lado (nunca só pela posição) |
| Selo | `selo.tsx` | bolinha colorida + uma ou duas palavras; `tom` `sucesso`/`aviso`/`perigo`/`neutro` (`data-tom`); o texto sempre aparece. Etiquetas ("Horário comercial", "Sem valores") continuam o `Badge variant="outline"` |
| SequenciaPassos | `sequencia-passos.tsx` | `<ol>` de passos numerados ligados por uma linha (coluna abaixo de `sm`); `passos`, `rotulo` (nome acessível), `apagada` (esmaecida, `data-apagada`) |
| Expansivel | `expansivel.tsx` | bloco fechado (`<details>`): `titulo`, `aberto`/`aoMudar` (controlado: quem salva abre o bloco se o erro for de um campo de dentro) |
| StatTile | `stat-tile.tsx` | KPI: `rotulo`, `valor` (`null` vira "—" + `dicaSemValor`), `variacao` {texto, tom `bom`/`ruim`/`neutro`, direcao, descricao para leitor de tela}; `null` = "Sem comparação"; `children` para um `Medidor` |
| Medidor | `medidor.tsx` | barra de proporção (`role="meter"`) sobre trilha neutra |
| FaixaDestaque | `faixa-destaque.tsx` | cartão de destaque do topo de uma tela: `titulo` (h2), `descricao`, `ajuda` ("?"), `destaque` {valor, rotulo, variacao como no `StatTile`}, `children` para tiles e `acao`; sem `destaque` vira convite (spec 053) |
| GradeSemanal | `grade-semanal.tsx` | os 7 dias com interruptor aberto/fechado e início/fim (`Input type="time"`), controlada (`dias`, `aoMudarDia`), `erros` por dia, `somenteLeitura`, `prefixo` do id do erro; Horário da IA e Horário da loja (spec 053) |
| MapaCalor | `mapa-calor.tsx` | grade linhas x colunas como `<table>` (valor em texto para leitor de tela, `title` com a descrição), 4 degraus de `chart-1` |

Infraestrutura de tema em `frontend/src/lib/`: `tema-base.ts` (puro: `temaInicial`, que devolve escuro sem escolha salva, `aplicarTema`, `CHAVE_TEMA`, `SCRIPT_TEMA`) e `tema.ts` (`"use client"`: `useTema()` → `{ tema, alternar }`, reexporta a base).

### 8.4 Gráficos

Regras do método `dataviz`, já embutidas nos componentes: marcas finas (linha 2px, barra ≤ 24px com ponta de 4px arredondada, área a ~10%), grade só horizontal em hairline, legenda sempre que houver 2+ séries, valor rotulado só no último ponto/ponta da barra, texto em `foreground`/`muted-foreground` (nunca na cor da série), nunca dois eixos Y (duas grandezas = dois gráficos), cor de bom/ruim só nos indicadores (`success`/`danger`) e sempre com seta e texto. Todo gráfico tem título, descrição e tabela equivalente.

### 8.5 Etapas e donos

`@/lib/etapas` exporta `ETAPAS` (valor, rótulo pt-BR, token) na ordem do funil, espelhando `Etapa` do backend (`novo_contato`, `interesse_identificado`, `interesse_qualificado`, `com_o_vendedor`, `venda_fechada`). O ponto colorido do badge usa `--stage-*`; o texto fica em `foreground` para manter o contraste. Dono: `ia` (`bg-ia-muted`, símbolo em gradiente, §6) e `vendedor` (`secondary`).

### 8.6 DataGrid

- `columns`: `{ key, header, type?: "text" | "number" | "select", options?, readOnly?, align?, widthClass? }[]`; `rows`: `Record<string, string | number | null>[]`.
- Controlado: o pai guarda `rows`. `onChange({ rowIndex, columnKey, value, row })` dispara a cada edição; coluna `number` aceita vírgula e entrega `number | null`.
- `errors`: `{ [linha]: { [coluna]: mensagem } }` (linha 0-based). `errosDeCelulas([{ linha, coluna, mensagem }])` monta o mapa a partir de erros da API. A célula recebe `aria-invalid` e `aria-describedby` apontando para a mensagem (cor `danger`).
- `onAddRow` e `onRemoveRow(rowIndex)` ligam os botões "Adicionar linha" e "Remover linha N"; sem os callbacks, os botões não aparecem.
- Cada campo tem rótulo acessível `"<Coluna>, linha <n>"`.

---

## 9. Validação da paleta

Spec 040 (identidade revisada), tarefa EQ-277. Mesmo método da spec 018 (e da 002): `oklch` convertido para sRGB, contraste WCAG e ΔE em OKLab (×100), em visão normal e sob simulação de protanopia e deuteranopia (Machado, Oliveira e Fernandes 2009, severidade 1; o pior dos dois entra na coluna "pior daltônico"). O cálculo está em `frontend/src/styles/tokens.test.ts` (roda no CI); as tabelas abaixo são as de `docs/specs/040-identidade-revisada/validacao-paleta.md`, geradas a partir dos valores de `tokens.css`.

Critérios e decisões estão na §3 (Validação). Quem mexer em `stage-*`, `chart-*`, `ia`, `eixo-*`, `brand` ou `muted-foreground` refaz esta conferência e atualiza as tabelas.

### Tema claro

#### Contraste WCAG

| Par | Razão | Mínimo | |
|---|---|---|---|
| `brand` × `brand-foreground` | 5.71:1 | 4.5:1 | ok |
| `foreground` × `background` | 16.82:1 | 4.5:1 | ok |
| `foreground` × `card` | 19.57:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.34:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 5.08:1 | 4.5:1 | ok |
| `ia` × `card` | 7.10:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 6.08:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 12.22:1 | 4.5:1 | ok |
| `ring` × `background` | 4.91:1 | 3:1 | ok |
| `stage-novo-contato` × `card` | 4.28:1 | 3:1 | ok |
| `stage-interesse-identificado` × `card` | 3.28:1 | 3:1 | ok |
| `stage-interesse-qualificado` × `card` | 5.99:1 | 3:1 | ok |
| `stage-com-vendedor` × `card` | 3.39:1 | 3:1 | ok |
| `stage-venda-fechada` × `card` | 4.77:1 | 3:1 | ok |
| `chart-1` × `card` | 5.49:1 | 3:1 | ok |
| `chart-2` × `card` | 3.28:1 | 3:1 | ok |
| `chart-3` × `card` | 3.39:1 | 3:1 | ok |
| `chart-4` × `card` | 4.77:1 | 3:1 | ok |
| `chart-5` × `card` | 4.28:1 | 3:1 | ok |

#### Separação (ΔE OKLab ×100)

Visão normal (mínimo 15) e pior caso entre protanopia e deuteranopia (mínimo 8).

| Par | Normal | Pior daltônico | |
|---|---|---|---|
| `eixo-de` × `stage-novo-contato` | 22.7 | 19.3 | ok |
| `eixo-de` × `stage-interesse-identificado` | 38.1 | 34.2 | ok |
| `eixo-de` × `stage-interesse-qualificado` | 18.4 | 11.1 | ok |
| `eixo-de` × `stage-com-vendedor` | 24.2 | 16.7 | ok |
| `eixo-de` × `stage-venda-fechada` | 35.9 | 27.4 | ok |
| `eixo-de` × `chart-1` | 18.4 | 11.3 | ok |
| `eixo-de` × `chart-2` | 38.1 | 34.2 | ok |
| `eixo-de` × `chart-3` | 24.2 | 16.7 | ok |
| `eixo-de` × `chart-4` | 35.9 | 27.4 | ok |
| `eixo-ate` × `stage-novo-contato` | 26.8 | 23.9 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.6 | 27.0 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 32.8 | 32.2 | ok |
| `eixo-ate` × `stage-com-vendedor` | 33.0 | 16.3 | ok |
| `eixo-ate` × `stage-venda-fechada` | 31.6 | 30.7 | ok |
| `eixo-ate` × `chart-1` | 30.9 | 29.9 | ok |
| `eixo-ate` × `chart-2` | 34.6 | 27.0 | ok |
| `eixo-ate` × `chart-3` | 33.0 | 16.3 | ok |
| `eixo-ate` × `chart-4` | 31.6 | 30.7 | ok |
| `ia` × `stage-novo-contato` | 23.6 | 19.8 | ok |
| `ia` × `stage-interesse-identificado` | 39.4 | 34.1 | ok |
| `ia` × `stage-interesse-qualificado` | 17.4 | 8.9 | ok |
| `ia` × `stage-com-vendedor` | 26.6 | 17.4 | ok |
| `ia` × `stage-venda-fechada` | 35.7 | 27.0 | ok |
| `ia` × `chart-1` | 18.0 | 10.1 | ok |
| `ia` × `chart-2` | 39.4 | 34.1 | ok |
| `ia` × `chart-3` | 26.6 | 17.4 | ok |
| `ia` × `chart-4` | 35.7 | 27.0 | ok |
| **Vizinhos** | | | |
| `stage-novo-contato` × `stage-interesse-identificado` | 21.1 | 15.0 | ok |
| `stage-interesse-identificado` × `stage-interesse-qualificado` | 32.6 | 23.4 | ok |
| `stage-interesse-qualificado` × `stage-com-vendedor` | 27.6 | 8.1 | ok |
| `stage-com-vendedor` × `stage-venda-fechada` | 31.9 | 14.0 | ok |
| `chart-1` × `chart-2` | 30.8 | 22.1 | ok |
| `chart-2` × `chart-3` | 17.7 | 15.6 | ok |
| `chart-3` × `chart-4` | 31.9 | 14.0 | ok |
| **warning** (só visão normal ≥ 15) | | | |
| `warning` × `ia` | 51.9 | 47.6 | ok |
| `warning` × `stage-novo-contato` | 31.6 | 29.4 | ok |
| `warning` × `stage-interesse-identificado` | 20.8 | 17.6 | ok |
| `warning` × `stage-interesse-qualificado` | 43.1 | 38.9 | ok |
| `warning` × `stage-com-vendedor` | 30.7 | 24.8 | ok |
| `warning` × `stage-venda-fechada` | 33.0 | 26.0 | ok |

### Tema escuro

#### Contraste WCAG

| Par | Razão | Mínimo | |
|---|---|---|---|
| `brand` × `brand-foreground` | 11.61:1 | 4.5:1 | ok |
| `foreground` × `background` | 16.82:1 | 4.5:1 | ok |
| `foreground` × `card` | 15.56:1 | 4.5:1 | ok |
| `muted-foreground` × `card` | 6.90:1 | 4.5:1 | ok |
| `muted-foreground` × `muted` | 6.36:1 | 4.5:1 | ok |
| `ia` × `card` | 6.65:1 | 4.5:1 | ok |
| `ia` × `ia-muted` | 5.49:1 | 4.5:1 | ok |
| `ia-foreground` × `ia-muted` | 10.97:1 | 4.5:1 | ok |
| `ring` × `background` | 11.61:1 | 3:1 | ok |
| `stage-novo-contato` × `card` | 4.98:1 | 3:1 | ok |
| `stage-interesse-identificado` × `card` | 5.52:1 | 3:1 | ok |
| `stage-interesse-qualificado` × `card` | 3.29:1 | 3:1 | ok |
| `stage-com-vendedor` × `card` | 5.61:1 | 3:1 | ok |
| `stage-venda-fechada` × `card` | 6.20:1 | 3:1 | ok |
| `chart-1` × `card` | 3.29:1 | 3:1 | ok |
| `chart-2` × `card` | 5.52:1 | 3:1 | ok |
| `chart-3` × `card` | 5.61:1 | 3:1 | ok |
| `chart-4` × `card` | 6.20:1 | 3:1 | ok |
| `chart-5` × `card` | 4.98:1 | 3:1 | ok |

#### Separação (ΔE OKLab ×100)

Visão normal (mínimo 15) e pior caso entre protanopia e deuteranopia (mínimo 8).

| Par | Normal | Pior daltônico | |
|---|---|---|---|
| `eixo-de` × `stage-novo-contato` | 23.8 | 20.4 | ok |
| `eixo-de` × `stage-interesse-identificado` | 38.1 | 34.2 | ok |
| `eixo-de` × `stage-interesse-qualificado` | 17.5 | 8.4 | ok |
| `eixo-de` × `stage-com-vendedor` | 24.5 | 18.0 | ok |
| `eixo-de` × `stage-venda-fechada` | 39.6 | 30.8 | ok |
| `eixo-de` × `chart-1` | 17.5 | 8.4 | ok |
| `eixo-de` × `chart-2` | 38.1 | 34.2 | ok |
| `eixo-de` × `chart-3` | 24.5 | 18.0 | ok |
| `eixo-de` × `chart-4` | 39.6 | 30.8 | ok |
| `eixo-ate` × `stage-novo-contato` | 23.3 | 20.1 | ok |
| `eixo-ate` × `stage-interesse-identificado` | 34.6 | 27.0 | ok |
| `eixo-ate` × `stage-interesse-qualificado` | 30.9 | 30.7 | ok |
| `eixo-ate` × `stage-com-vendedor` | 30.9 | 15.6 | ok |
| `eixo-ate` × `stage-venda-fechada` | 22.5 | 21.8 | ok |
| `eixo-ate` × `chart-1` | 30.9 | 30.7 | ok |
| `eixo-ate` × `chart-2` | 34.6 | 27.0 | ok |
| `eixo-ate` × `chart-3` | 30.9 | 15.6 | ok |
| `eixo-ate` × `chart-4` | 22.5 | 21.8 | ok |
| `ia` × `stage-novo-contato` | 16.3 | 14.0 | ok |
| `ia` × `stage-interesse-identificado` | 28.5 | 28.3 | ok |
| `ia` × `stage-interesse-qualificado` | 22.0 | 15.7 | ok |
| `ia` × `stage-com-vendedor` | 15.0 | 13.3 | ok |
| `ia` × `stage-venda-fechada` | 29.8 | 21.3 | ok |
| `ia` × `chart-1` | 22.0 | 15.7 | ok |
| `ia` × `chart-2` | 28.5 | 28.3 | ok |
| `ia` × `chart-3` | 15.0 | 13.3 | ok |
| `ia` × `chart-4` | 29.8 | 21.3 | ok |
| **Vizinhos** | | | |
| `stage-novo-contato` × `stage-interesse-identificado` | 19.9 | 15.4 | ok |
| `stage-interesse-identificado` × `stage-interesse-qualificado` | 33.5 | 24.5 | ok |
| `stage-interesse-qualificado` × `stage-com-vendedor` | 26.8 | 9.5 | ok |
| `stage-com-vendedor` × `stage-venda-fechada` | 29.6 | 8.1 | ok |
| `chart-1` × `chart-2` | 33.5 | 24.5 | ok |
| `chart-2` × `chart-3` | 16.7 | 15.4 | ok |
| `chart-3` × `chart-4` | 29.6 | 8.1 | ok |
| **warning** (só visão normal ≥ 15) | | | |
| `warning` × `ia` | 35.3 | 34.6 | ok |
| `warning` × `stage-novo-contato` | 32.6 | 31.1 | ok |
| `warning` × `stage-interesse-identificado` | 27.0 | 23.4 | ok |
| `warning` × `stage-interesse-qualificado` | 46.6 | 42.7 | ok |
| `warning` × `stage-com-vendedor` | 33.1 | 27.9 | ok |
| `warning` × `stage-venda-fechada` | 27.0 | 20.0 | ok |


---

## Histórico

Só registro; nada abaixo vale hoje.

- **Spec 002**: identidade provisória, substituída pela 018.
- **Spec 018 (Equatorial Axis)**: fundo "Deep Space" `#080D17` (azulado), claro "Ice" `#F6FAFC`, cinza "Graphite" `#8A94A6`, ciano `#00D4FF`; fontes Sora (títulos) e Inter (texto); frase "Inteligência no seu eixo.". A validação da época está em `docs/specs/018-identidade-equatorial-axis/validacao-paleta.md`.
- **Spec 040**: o designer trocou a paleta (preto neutro, Claro, ciano `#00DAFF`, sem Graphite), a fonte (Axiforma), o símbolo e o logotipo (com ®) e a frase da marca (acima).
