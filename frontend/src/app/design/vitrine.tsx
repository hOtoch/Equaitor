"use client"

import { Clock, Inbox, Moon, Plug, Sun, Users } from "lucide-react"
import { useId, useState, type ReactNode } from "react"

import { Avatar, AvatarFallback } from "@/components/ui/avatar"
import { Badge, DonoBadge, EtapaBadge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { CartaoGrafico } from "@/components/ui/cartao-grafico"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import {
  DataGrid,
  errosDeCelulas,
  type DataGridColumn,
  type DataGridRow,
} from "@/components/ui/data-grid"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { EmptyState } from "@/components/ui/empty-state"
import { GraficoBarras, GraficoSerie } from "@/components/ui/graficos"
import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { CartaoPergunta } from "@/components/ui/cartao-pergunta"
import { Campo } from "@/components/ui/campo"
import { Capitulos, type ItemCapitulo } from "@/components/ui/capitulos"
import { GrupoOpcoes, type OpcaoGrupo } from "@/components/ui/grupo-opcoes"
import { BlocoAjuste } from "@/components/ui/bloco-ajuste"
import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { PainelAjuste } from "@/components/ui/painel-ajuste"
import { Input } from "@/components/ui/input"
import { Interruptor } from "@/components/ui/interruptor"
import { Expansivel } from "@/components/ui/expansivel"
import { FaixaDestaque } from "@/components/ui/faixa-destaque"
import { FiltroDatas } from "@/components/ui/filtro-datas"
import { GradeSemanal, type DiaGrade } from "@/components/ui/grade-semanal"
import { SequenciaPassos } from "@/components/ui/sequencia-passos"
import { Selo } from "@/components/ui/selo"
import { ListaTextos } from "@/components/ui/lista-textos"
import { ArteEixo, Horizonte, LinhaEixo, Logotipo, SeloEquaitor, SimboloEquador } from "@/components/ui/marca"
import { MapaCalor } from "@/components/ui/mapa-calor"
import { Medidor } from "@/components/ui/medidor"
import { MessageBubble } from "@/components/ui/message-bubble"
import { PageHeader } from "@/components/ui/page-header"
import { Progresso } from "@/components/ui/progresso"
import { TrilhaEtapas, type GrupoTrilha } from "@/components/ui/trilha-etapas"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet"
import { Skeleton } from "@/components/ui/skeleton"
import { StatTile } from "@/components/ui/stat-tile"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { Textarea } from "@/components/ui/textarea"
import { useToast } from "@/components/ui/toast"
import { ETAPAS } from "@/lib/etapas"
import type { Periodo } from "@/lib/periodo"
import { useTema } from "@/lib/tema"

const DIAS_EXEMPLO = Array.from({ length: 14 }, (_, i) => ({
  dia: `2026-11-${String(i + 1).padStart(2, "0")}`,
  atendidas: 10 + ((i * 7) % 9),
  novas: 4 + ((i * 5) % 6),
}))

const MAPA_EXEMPLO = Array.from({ length: 7 }, (_, d) =>
  Array.from({ length: 24 }, (_, h) => (h >= 9 && h <= 20 ? ((d + 1) * (h - 8)) % 11 : 0)),
)

function InterruptorDemo() {
  const [ligado, setLigado] = useState(false)
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="Interruptor (clique para trocar)">
        <Interruptor rotulo="Follow-up" marcado={ligado} aoMudar={setLigado} />
      </Subsecao>
      <Subsecao titulo="Desabilitado e salvando">
        <Linha>
          <Interruptor rotulo="Desabilitado" marcado={false} aoMudar={() => {}} desabilitado />
          <Interruptor rotulo="Salvando" marcado aoMudar={() => {}} ocupado />
        </Linha>
      </Subsecao>
    </div>
  )
}

function FiltroDatasDemo() {
  const [periodo, setPeriodo] = useState<Periodo>({ tipo: "todas" })
  return <FiltroDatas rotulo="Período de exemplo" valor={periodo} aoMudar={setPeriodo} />
}

function SeloDemo() {
  return (
    <Linha>
      <Selo tom="sucesso">Em dia</Selo>
      <Selo tom="aviso">Com avisos</Selo>
      <Selo tom="perigo">Falhou</Selo>
      <Selo tom="neutro">Não conectado</Selo>
    </Linha>
  )
}

function SequenciaDemo() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="Ligada">
        <SequenciaPassos rotulo="Etapas do follow-up" passos={["Após 1 dia", "Após 3 dias", "Após 7 dias"]} />
      </Subsecao>
      <Subsecao titulo="Apagada (recurso desligado)">
        <SequenciaPassos rotulo="Etapas desligadas" passos={["Após 1 dia", "Após 3 dias", "Após 7 dias"]} apagada />
      </Subsecao>
    </div>
  )
}

function ExpansivelDemo() {
  const [aberto, setAberto] = useState(false)
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="Fechado por padrão">
        <Expansivel titulo="Ver detalhes">
          <p className="text-sm text-muted-foreground">Os detalhes ficam aqui dentro.</p>
        </Expansivel>
      </Subsecao>
      <Subsecao titulo="Controlado (abre quando há erro)">
        <Expansivel titulo="Ajustar detalhes" aberto={aberto} aoMudar={setAberto}>
          <p className="text-sm text-muted-foreground">Quem salva pode abrir este bloco.</p>
        </Expansivel>
        <Button variant="outline" size="sm" onClick={() => setAberto(true)}>Abrir por fora</Button>
      </Subsecao>
    </div>
  )
}

function GradeSemanalDemo() {
  const [dias, setDias] = useState<DiaGrade[]>(() =>
    Array.from({ length: 7 }, (_, i) => ({ aberto: i < 6, inicio: "09:00", fim: i === 5 ? "13:00" : "18:00" })),
  )
  return (
    <GradeSemanal
      rotulo="Horário de exemplo"
      dias={dias}
      prefixo="vitrine-grade"
      aoMudarDia={(i, parcial) => setDias((atual) => atual.map((d, j) => (j === i ? { ...d, ...parcial } : d)))}
      erros={{ 6: { fim: "O fim precisa ser depois do início." } }}
    />
  )
}

function FaixaDestaqueDemo() {
  return (
    <div className="flex flex-col gap-4">
      <FaixaDestaque
        titulo="Enquanto sua loja estava fechada"
        descricao="O que a IA fez fora do horário da loja."
        destaque={{
          valor: "42",
          rotulo: "conversas atendidas fora do horário",
          variacao: { texto: "+20%", tom: "bom", direcao: "alta", descricao: "aumento de 20% em relação ao período anterior" },
        }}
      >
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatTile rotulo="Viraram venda" valor="6 (14%)" variacao={null} />
          <StatTile rotulo="Espera evitada" valor="11,5 h" variacao={null} />
        </div>
      </FaixaDestaque>
      <FaixaDestaque
        titulo="Convite"
        descricao="Sem destaque, a faixa vira um convite."
        acao={<Button size="sm">Cadastrar</Button>}
      />
    </div>
  )
}

function GraficosDemo() {
  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatTile
          rotulo="Acordos fechados"
          valor="15"
          variacao={{ texto: "+50%", tom: "bom", direcao: "alta", descricao: "aumento de 50% em relação ao período anterior" }}
        />
        <StatTile
          rotulo="Gasto com a IA"
          valor="US$ 15,30"
          variacao={{ texto: "+50%", tom: "ruim", direcao: "alta", descricao: "aumento de 50% em relação ao período anterior" }}
        />
        <StatTile rotulo="Tempo médio de resposta" valor={null} dicaSemValor="sem medição no período" variacao={null} />
        <StatTile rotulo="Aproveitamento do cache" valor="90%" variacao={undefined}>
          <Medidor fracao={0.9} rotulo="Aproveitamento do cache" className="mt-1" />
        </StatTile>
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        <CartaoGrafico
          titulo="Conversas por dia"
          ajuda="Duas séries: azul e laranja, sempre nessa ordem."
          destaque={{ valor: "12", rotulo: "no período" }}
          tabela={{
            colunas: ["Dia", "Atendidas", "Novas"],
            linhas: DIAS_EXEMPLO.map((d) => [d.dia.slice(8), d.atendidas, d.novas]),
          }}
        >
          <GraficoSerie
            rotulo="Gráfico de linhas de exemplo"
            dados={DIAS_EXEMPLO}
            chaveX="dia"
            formatarX={(x) => x.slice(8)}
            formatarValor={(v) => String(v ?? "—")}
            series={[
              { chave: "atendidas", rotulo: "Atendidas", cor: "chart-1" },
              { chave: "novas", rotulo: "Novas", cor: "chart-2" },
            ]}
          />
        </CartaoGrafico>
        <CartaoGrafico titulo="Barras" descricao="Uma série, uma cor; valor na ponta da barra.">
          <GraficoBarras
            rotulo="Gráfico de barras de exemplo"
            nomeDoValor="Clientes"
            formatarValor={String}
            dados={[
              { nome: "iPhone 13", valor: 18 },
              { nome: "Galaxy S23", valor: 9 },
              { nome: "Moto G84", valor: 4 },
            ]}
          />
        </CartaoGrafico>
      </div>
      <CartaoGrafico titulo="Mapa de calor" descricao="Uma cor em degraus: quanto mais forte, mais mensagens.">
        <MapaCalor
          legenda="Mapa de calor de exemplo"
          linhas={["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]}
          linhasCurtas={["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]}
          colunas={Array.from({ length: 24 }, (_, h) => `${h}h`)}
          valores={MAPA_EXEMPLO}
          descreverCelula={(l, c, v) => `${l}, ${c}: ${v}`}
        />
      </CartaoGrafico>
    </div>
  )
}

const COLUNAS: DataGridColumn[] = [
  { key: "bandeira", header: "Bandeira", type: "select", options: [
    { value: "visa", label: "Visa" },
    { value: "master", label: "Mastercard" },
  ] },
  { key: "parcelas", header: "Parcelas", type: "number" },
  { key: "taxa", header: "Taxa (%)", type: "number" },
  { key: "nota", header: "Observação", type: "text" },
]

const LINHAS_INICIAIS: DataGridRow[] = [
  { bandeira: "visa", parcelas: 1, taxa: 2.99, nota: "À vista no crédito" },
  { bandeira: "visa", parcelas: 12, taxa: 14.9, nota: "" },
  { bandeira: "master", parcelas: 6, taxa: -1, nota: "Taxa negativa (erro de exemplo)" },
]

function Secao({ titulo, children }: { titulo: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <h2 id={id} className="border-b border-border pb-1 font-heading text-base font-semibold">
        {titulo}
      </h2>
      {children}
    </section>
  )
}

function Subsecao({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-heading text-sm font-medium text-muted-foreground">{titulo}</h3>
      {children}
    </div>
  )
}

function Linha({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-2">{children}</div>
}

function GradeDemo() {
  const [linhas, setLinhas] = useState<DataGridRow[]>(LINHAS_INICIAIS)
  const erros = errosDeCelulas(
    linhas.flatMap((l, i) =>
      typeof l.taxa === "number" && l.taxa < 0
        ? [{ linha: i, coluna: "taxa", mensagem: "A taxa não pode ser negativa." }]
        : [],
    ),
  )
  return (
    <DataGrid
      aria-label="Taxas de exemplo"
      columns={COLUNAS}
      rows={linhas}
      errors={erros}
      onChange={({ rowIndex, columnKey, value }) =>
        setLinhas((atual) => atual.map((l, i) => (i === rowIndex ? { ...l, [columnKey]: value } : l)))
      }
      onAddRow={() => setLinhas((a) => [...a, { bandeira: "visa", parcelas: null, taxa: null, nota: "" }])}
      onRemoveRow={(i) => setLinhas((a) => a.filter((_, idx) => idx !== i))}
    />
  )
}

const OPCOES_PAGAMENTO: OpcaoGrupo[] = [
  { valor: "pix", rotulo: "Pix" },
  { valor: "cartao", rotulo: "Cartão" },
  { valor: "dinheiro", rotulo: "Dinheiro" },
  { valor: "outro", rotulo: "Outro", campoTexto: { rotulo: "Qual?", placeholder: "Ex.: transferência" } },
]

function FormularioGuiadoDemo() {
  const [canal, setCanal] = useState<string | null>(null)
  const [formas, setFormas] = useState<string[]>(["pix"])
  const [textos, setTextos] = useState<Record<string, string>>({})
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="Progresso">
        <Progresso atual={3} total={10} rotulo="Andamento do cadastro" />
        <Progresso atual={10} total={10} rotulo="Cadastro completo" />
      </Subsecao>
      <Subsecao titulo="Cartão com escolha única">
        <CartaoPergunta titulo="Como você recebe dos clientes?" dica="Escolha a opção mais comum.">
          {(p) => (
            <GrupoOpcoes
              {...p}
              modo="unica"
              opcoes={[
                { valor: "fisica", rotulo: "Loja física" },
                { valor: "online", rotulo: "Online" },
                { valor: "ambos", rotulo: "Os dois" },
              ]}
              valor={canal}
              onChange={setCanal}
            />
          )}
        </CartaoPergunta>
      </Subsecao>
      <Subsecao titulo="Várias opções, com texto extra">
        <CartaoPergunta titulo="Formas de pagamento aceitas" dica="Marque todas.">
          {(p) => (
            <GrupoOpcoes
              {...p}
              modo="varias"
              opcoes={OPCOES_PAGAMENTO}
              valor={formas}
              onChange={setFormas}
              textos={textos}
              onTextoChange={(v, t) => setTextos((a) => ({ ...a, [v]: t }))}
            />
          )}
        </CartaoPergunta>
      </Subsecao>
      <Subsecao titulo="Erro, só leitura e desabilitado">
        <CartaoPergunta titulo="Com erro" erro="Escolha ao menos uma opção.">
          {(p) => <GrupoOpcoes {...p} modo="varias" opcoes={OPCOES_PAGAMENTO.slice(0, 3)} valor={[]} onChange={() => {}} />}
        </CartaoPergunta>
        <GrupoOpcoes
          modo="unica"
          rotulo="Somente leitura"
          opcoes={OPCOES_PAGAMENTO.slice(0, 3)}
          valor="cartao"
          onChange={() => {}}
          somenteLeitura
        />
        <GrupoOpcoes
          modo="varias"
          rotulo="Desabilitado"
          opcoes={OPCOES_PAGAMENTO.slice(0, 3)}
          valor={["pix"]}
          onChange={() => {}}
          desabilitado
        />
      </Subsecao>
    </div>
  )
}

const CAPITULOS_DEMO: ItemCapitulo[] = [
  { id: "loja", titulo: "Sua loja", estado: "pronto" },
  { id: "regras", titulo: "Suas regras", estado: "agora", detalhe: "2 de 5" },
  { id: "conectar", titulo: "Conectar e enviar", estado: "a-seguir" },
]

function AjudaDemo() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="AjudaCampo sozinho">
        <AjudaCampo rotulo="Prazo de entrega">
          A IA só promete o prazo que você informar aqui. Sem prazo, ela passa o cliente para um vendedor.
        </AjudaCampo>
      </Subsecao>
      <Subsecao titulo="Num cartão (uma frase de apoio; o resto vai para o ?)">
        <CartaoPergunta
          titulo="Parcelas sem juros"
          dica="Até quantas vezes sem acréscimo."
          ajuda="Até esse número de parcelas o cliente paga o mesmo valor do preço. A taxa do cartão sai da loja."
        >
          {(p) => (
            <GrupoOpcoes
              {...p}
              modo="unica"
              opcoes={[
                { valor: "3", rotulo: "Até 3x" },
                { valor: "6", rotulo: "Até 6x" },
              ]}
              valor="3"
              onChange={() => {}}
            />
          )}
        </CartaoPergunta>
      </Subsecao>
      <Subsecao titulo="Num campo">
        <Campo label="Desconto no Pix (%)" dica="Aplicado sobre o preço." ajuda="A IA só oferece esse desconto a quem paga no Pix.">
          {(p) => <Input {...p} defaultValue="5" />}
        </Campo>
      </Subsecao>
    </div>
  )
}

function CapitulosDemo() {
  const [atual, setAtual] = useState("regras")
  const ordem = CAPITULOS_DEMO.map((c) => c.id)
  const itens = CAPITULOS_DEMO.map((c) => ({
    ...c,
    estado: c.id === atual ? ("agora" as const) : ordem.indexOf(c.id) < ordem.indexOf(atual) ? ("pronto" as const) : ("a-seguir" as const),
    detalhe: c.id === atual ? "2 de 5" : undefined,
  }))
  return <Capitulos itens={itens} aoEscolher={setAtual} rotulo="Capítulos do cadastro" />
}

const TRILHA_DEMO: { titulo: string; itens: { id: string; rotulo: string; opcional?: boolean }[] }[] = [
  { titulo: "Sua loja", itens: [{ id: "negocio", rotulo: "Negócio" }, { id: "loja", rotulo: "Loja" }] },
  {
    titulo: "Suas vendas",
    itens: [
      { id: "vendedores", rotulo: "Vendedores" },
      { id: "taxas", rotulo: "Taxas" },
      { id: "entrega", rotulo: "Entrega", opcional: true },
    ],
  },
]

function TrilhaEtapasDemo() {
  const [atual, setAtual] = useState("vendedores")
  const ids = TRILHA_DEMO.flatMap((g) => g.itens.map((i) => i.id))
  const grupos: GrupoTrilha[] = TRILHA_DEMO.map((g) => ({
    titulo: g.titulo,
    itens: g.itens.map((i) => ({
      ...i,
      estado:
        i.id === atual
          ? ("agora" as const)
          : ids.indexOf(i.id) < ids.indexOf(atual)
            ? ("feita" as const)
            : ("falta" as const),
    })),
  }))
  return (
    <TrilhaEtapas
      grupos={grupos}
      progresso={{ atual: 3, total: 10 }}
      aoEscolher={setAtual}
      rotulo="Etapas do cadastro"
    />
  )
}

function ListaTextosDemo() {
  const [expressoes, setExpressoes] = useState<string[]>(["bora fechar", "fechou, mano"])
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Subsecao titulo="Editável (até 5 itens)">
        <ListaTextos
          rotulo="Expressão"
          rotuloAdicionar="Adicionar expressão"
          valor={expressoes}
          onChange={setExpressoes}
          max={5}
          tamanhoMax={60}
          placeholder="Ex.: pode deixar"
        />
      </Subsecao>
      <Subsecao titulo="Somente leitura e desabilitado">
        <ListaTextos
          rotulo="Frase fixa"
          rotuloAdicionar="Adicionar frase"
          valor={["Oi, tudo bem?"]}
          onChange={() => {}}
          max={3}
          tamanhoMax={60}
          somenteLeitura
        />
        <ListaTextos
          rotulo="Frase bloqueada"
          rotuloAdicionar="Adicionar frase"
          valor={["Aguardando"]}
          onChange={() => {}}
          max={3}
          tamanhoMax={60}
          desabilitado
        />
      </Subsecao>
    </div>
  )
}

function AjusteDemo() {
  const [aberto, setAberto] = useState(false)
  return (
    <div className="flex flex-col gap-3">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <BlocoAjuste icone={Clock} nome="Horário da IA" estado="24h" onAbrir={() => {}} />
        <BlocoAjuste icone={Clock} nome="Follow-up automático" estado="Ligado" tom="ok" onAbrir={() => setAberto(true)} />
        <BlocoAjuste icone={Users} nome="Regras da equipe" estado={null} onAbrir={() => {}} />
        <BlocoAjuste icone={Plug} nome="ERP" estado="Com erro" tom="erro" onAbrir={() => {}} />
      </div>
      <PainelAjuste
        aberto={aberto}
        aoFechar={() => setAberto(false)}
        titulo="Follow-up automático"
        ajuda="Explicação mais longa, que só aparece quando a pessoa abre o ?."
      >
        <p className="text-sm text-muted-foreground">O conteúdo do ajuste fica aqui, sem cartão em volta.</p>
      </PainelAjuste>
    </div>
  )
}

function ToastDemo() {
  const toast = useToast()
  return (
    <Linha>
      <Button variant="outline" onClick={() => toast.sucesso("Configuração salva")}>
        Sucesso
      </Button>
      <Button variant="outline" onClick={() => toast.aviso("Estoque baixo", { descricao: "Restam 2 unidades." })}>
        Aviso
      </Button>
      <Button
        variant="outline"
        onClick={() =>
          toast.erro("Arrasto proibido", { descricao: "A etapa Venda fechada só é definida pelo vendedor." })
        }
      >
        Erro
      </Button>
    </Linha>
  )
}

type Amostra = { token: string; classe: string; uso: string }

// Classes literais (o Tailwind só gera o que enxerga no código). Valores nos dois temas: DESIGN.md §3.
const PALETA_MARCA: Amostra[] = [
  { token: "--brand", classe: "bg-brand", uso: "Ação principal: roxo no tema claro, ciano no escuro (--primary aponta para ela)." },
  { token: "--brand-foreground", classe: "bg-brand-foreground", uso: "Texto sobre a ação principal." },
  { token: "--ia", classe: "bg-ia", uso: "Só a IA: texto e borda do rótulo, nunca fundo de alerta." },
  { token: "--ia-muted", classe: "bg-ia-muted", uso: "Fundo suave sob o selo da IA." },
]

// A paleta do manual. Preto e Claro vêm dos tokens do tema escuro, lidos num escopo escuro local
// (`dark`), para a amostra ser a mesma nos dois temas da página.
const PALETA_OFICIAL = [
  { nome: "Preto", token: "--background", classe: "dark bg-background", papel: "Base escura: fundo do tema escuro, da barra lateral e do login; texto no tema claro." },
  { nome: "Purple", token: "--eixo-de", classe: "bg-eixo-de", papel: "Início do gradiente e ação principal no tema claro." },
  { nome: "Axis Cyan", token: "--eixo-ate", classe: "bg-eixo-ate", papel: "Fim do gradiente e ação principal no tema escuro." },
  { nome: "Claro", token: "--foreground", classe: "dark bg-foreground", papel: "Fundo do tema claro; texto no tema escuro." },
] as const

const PALETA_FUNCIONAL: Amostra[] = [
  { token: "--success", classe: "bg-success", uso: "Sucesso e indicador bom." },
  { token: "--warning", classe: "bg-warning", uso: "Atenção (ícone ou fundo, não texto)." },
  { token: "--danger", classe: "bg-danger", uso: "Erro e indicador ruim." },
  { token: "--stage-novo-contato", classe: "bg-stage-novo-contato", uso: "Etapa: novo contato." },
  { token: "--stage-interesse-identificado", classe: "bg-stage-interesse-identificado", uso: "Etapa: interesse identificado." },
  { token: "--stage-interesse-qualificado", classe: "bg-stage-interesse-qualificado", uso: "Etapa: interesse qualificado." },
  { token: "--stage-com-vendedor", classe: "bg-stage-com-vendedor", uso: "Etapa: com o vendedor." },
  { token: "--stage-venda-fechada", classe: "bg-stage-venda-fechada", uso: "Etapa: venda fechada." },
  { token: "--chart-1", classe: "bg-chart-1", uso: "Gráfico: 1ª série." },
  { token: "--chart-2", classe: "bg-chart-2", uso: "Gráfico: 2ª série." },
  { token: "--chart-3", classe: "bg-chart-3", uso: "Gráfico: 3ª série." },
  { token: "--chart-4", classe: "bg-chart-4", uso: "Gráfico: 4ª série." },
  { token: "--chart-5", classe: "bg-chart-5", uso: "Gráfico: 5ª série (cinza)." },
]

const TAMANHOS_SIMBOLO = [
  { tamanho: "xs", px: 24 },
  { tamanho: "sm", px: 32 },
  { tamanho: "md", px: 44 },
  { tamanho: "lg", px: 64 },
] as const

const FAMILIAS = [
  { nome: "Axiforma", classe: "font-heading", papel: "Títulos e texto da interface", amostra: "Atendimento que fecha venda" },
  { nome: "Geist Mono", classe: "font-mono", papel: "Preços, códigos e IDs", amostra: "R$ 4.599,00 · 12x de R$ 383,25" },
] as const

function Amostras({ itens }: { itens: Amostra[] }) {
  return (
    <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {itens.map((a) => (
        <li key={a.token} className="flex items-center gap-3">
          <span aria-hidden="true" className={`size-10 shrink-0 rounded-md border border-border ${a.classe}`} />
          <span className="flex min-w-0 flex-col">
            <code className="font-mono text-xs">{a.token}</code>
            <span className="text-xs text-muted-foreground">{a.uso}</span>
          </span>
        </li>
      ))}
    </ul>
  )
}

function MarcaDemo() {
  return (
    <div className="flex flex-col gap-6">
      <p className="max-w-prose text-sm text-muted-foreground">
        EquAItor é a marca-mãe: uma casa de produtos de inteligência aplicada a empresas. Este painel é o produto
        Atendimento. A frase da marca é &ldquo;Inteligência de negócio através de IA.&rdquo;
      </p>

      <Subsecao titulo="Logo">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="flex min-h-20 items-center justify-center rounded-lg border border-border bg-background p-4">
            <Logotipo tamanho="lg" />
          </div>
          <div className="flex min-h-20 items-center justify-center rounded-lg border border-border bg-card p-4">
            <Logotipo />
          </div>
          <div className="dark flex min-h-20 items-center justify-center rounded-lg border border-sidebar-border bg-sidebar p-4">
            <Logotipo descritor="Atendimento" />
          </div>
        </div>
        <Linha>
          <span className="text-sm text-muted-foreground">Com ® (login e topo da landing):</span>
          <Logotipo tamanho="lg" registro />
        </Linha>
        <Linha>
          <span className="text-sm text-muted-foreground">Compacto:</span>
          <Logotipo compacto />
          <span className="ml-4 text-sm text-muted-foreground">Selo:</span>
          <SeloEquaitor />
        </Linha>
      </Subsecao>

      <Subsecao titulo="Símbolo">
        <p className="max-w-prose text-xs text-muted-foreground">
          Um anel fino cortado por uma lente horizontal longa: o eixo que separa e equilibra a IA e o vendedor.
        </p>
        <Linha>
          {TAMANHOS_SIMBOLO.map(({ tamanho, px }) => (
            <span key={tamanho} className="flex flex-col items-center gap-1 rounded-md border border-border bg-card px-3 py-2">
              <SimboloEquador tamanho={tamanho} />
              <span className="font-mono text-xs text-muted-foreground">{`${tamanho} · ${px} px`}</span>
            </span>
          ))}
          <span className="flex flex-col items-center gap-1 rounded-md border border-border bg-card px-3 py-2">
            <SimboloEquador tamanho="lg" tom="marca" />
            <span className="font-mono text-xs text-muted-foreground">tom marca</span>
          </span>
          <span className="flex flex-col items-center gap-1 rounded-md border border-border bg-card px-3 py-2 text-foreground">
            <SimboloEquador tamanho="lg" tom="atual" />
            <span className="font-mono text-xs text-muted-foreground">tom atual</span>
          </span>
        </Linha>
      </Subsecao>

      <Subsecao titulo="Linha do eixo e horizonte">
        <div className="flex flex-col gap-3">
          <div className="rounded-lg border border-border bg-card p-4">
            <LinhaEixo />
          </div>
          <div className="dark relative h-32 overflow-hidden rounded-lg border border-sidebar-border bg-background sm:h-40">
            <Horizonte className="absolute inset-x-0 top-8 sm:top-12" />
          </div>
        </div>
        <p className="text-xs text-muted-foreground">
          Decorativos: a linha separa blocos da marca; o horizonte fica ao fundo do login e fecha a landing, sempre sobre o fundo escuro da marca.
        </p>
      </Subsecao>

      <Subsecao titulo="Arte do eixo">
        <div className="dark rounded-lg border border-sidebar-border bg-background p-4 sm:p-6">
          <ArteEixo className="mx-auto max-w-xl" />
        </div>
        <p className="text-xs text-muted-foreground">
          Decorativa: ainda sem uso em tela, sempre em fundo escuro.
        </p>
      </Subsecao>

      <Subsecao titulo="Paleta oficial">
        <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {PALETA_OFICIAL.map((c) => (
            <li key={c.nome} className="flex items-center gap-3">
              <span aria-hidden="true" className={`size-10 shrink-0 rounded-md border border-border ${c.classe}`} />
              <span className="flex min-w-0 flex-col">
                <span className="text-sm font-medium">{c.nome}</span>
                <code className="font-mono text-xs">{c.token}</code>
                <span className="text-xs text-muted-foreground">{c.papel}</span>
              </span>
            </li>
          ))}
        </ul>
        <div aria-hidden="true" className="flex h-3 overflow-hidden rounded-full border border-border">
          <span className="dark basis-[65%] bg-background" />
          <span className="dark basis-[25%] bg-muted-foreground" />
          <span className="basis-[10%] bg-linear-to-r from-eixo-de to-eixo-ate" />
        </div>
        <p className="text-xs text-muted-foreground">65% base · 25% neutros · 10% acentos.</p>
      </Subsecao>

      <Subsecao titulo="Paleta da marca">
        <Amostras itens={PALETA_MARCA} />
      </Subsecao>

      <Subsecao titulo="Paleta funcional">
        <Amostras itens={PALETA_FUNCIONAL} />
        <p className="text-xs text-muted-foreground">Cor de marca nunca indica estado, e cor de estado nunca enfeita.</p>
      </Subsecao>

      <Subsecao titulo="Tipografia">
        <ul className="grid gap-3 sm:grid-cols-2">
          {FAMILIAS.map((f) => (
            <li key={f.nome} className="flex flex-col gap-1 rounded-lg border border-border bg-card p-3">
              <span className={`${f.classe} text-xl font-semibold`}>{f.nome}</span>
              <span className="text-xs text-muted-foreground">{f.papel}</span>
              <span className={`${f.classe} text-sm`}>{f.amostra}</span>
            </li>
          ))}
        </ul>
      </Subsecao>

      <Subsecao titulo="Assinatura da IA">
        <Linha>
          <DonoBadge dono="ia" />
          <DonoBadge dono="vendedor" />
        </Linha>
        <div className="flex max-w-md flex-col gap-2 rounded-lg border border-border bg-card p-3">
          <MessageBubble lado="cliente" tipo="texto" texto="Oi, tem iPhone 15 de 128 GB?" horario="2026-12-01T14:05:00" />
          <MessageBubble
            lado="atendente"
            origem="ia"
            autor="IA"
            tipo="texto"
            texto="Tenho sim! Posso te passar as condições de pagamento?"
            horario="2026-12-01T14:05:30"
          />
          <MessageBubble
            lado="atendente"
            origem="pessoa"
            autor="Carla"
            tipo="texto"
            texto="Oi, aqui é a Carla. Assumi a conversa daqui."
            horario="2026-12-01T14:12:00"
          />
        </div>
        <p className="text-xs text-muted-foreground">
          O símbolo em gradiente marca o que a IA fez; o que é do vendedor não leva o símbolo.
        </p>
      </Subsecao>

      <Subsecao titulo="Regras da marca">
        <ul className="flex max-w-prose list-disc flex-col gap-1 pl-5 text-sm text-muted-foreground">
          <li>Gradiente só na marca e na IA: logo, símbolo, linha do eixo, arte do eixo e horizonte. Nunca em botão, estado ou etapa.</li>
          <li>O escopo escuro local vale só para a barra lateral, o login e a landing; o conteúdo das páginas segue o tema escolhido.</li>
          <li>Sem tema salvo, o painel abre no escuro; quem escolheu o claro continua nele.</li>
        </ul>
      </Subsecao>
    </div>
  )
}

export function Vitrine() {
  const { tema, alternar: alternarTema } = useTema()
  const escuro = tema === "escuro"

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        title="Design system"
        description="Componentes base e estados. Só tokens de DESIGN.md; alterne o tema para conferir claro e escuro."
      >
        <Button variant="outline" onClick={alternarTema}>
          {escuro ? <Sun aria-hidden="true" data-icon="inline-start" /> : <Moon aria-hidden="true" data-icon="inline-start" />}
          {escuro ? "Tema claro" : "Tema escuro"}
        </Button>
      </PageHeader>

      <Secao titulo="Marca">
        <MarcaDemo />
      </Secao>

      <Secao titulo="Button">
        <Linha>
          <Button>Principal</Button>
          <Button variant="secondary">Secundário</Button>
          <Button variant="outline">Contorno</Button>
          <Button variant="ghost">Fantasma</Button>
          <Button variant="destructive">Destrutivo</Button>
          <Button variant="link">Link</Button>
          <Button disabled>Desabilitado</Button>
        </Linha>
        <Linha>
          <Button size="xs">xs</Button>
          <Button size="sm">sm</Button>
          <Button size="default">padrão</Button>
          <Button size="lg">lg</Button>
        </Linha>
      </Secao>

      <Secao titulo="Input, Textarea e Select">
        <div className="grid gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-1">
            <label htmlFor="v-nome" className="text-sm font-medium">Nome</label>
            <Input id="v-nome" placeholder="Nome do cliente" />
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="v-erro" className="text-sm font-medium">Com erro</label>
            <Input id="v-erro" aria-invalid defaultValue="valor inválido" aria-describedby="v-erro-msg" />
            <p id="v-erro-msg" className="text-xs text-danger">Campo obrigatório.</p>
          </div>
          <div className="flex flex-col gap-1">
            <label htmlFor="v-dis" className="text-sm font-medium">Desabilitado</label>
            <Input id="v-dis" disabled defaultValue="somente leitura" />
          </div>
          <div className="flex flex-col gap-1">
            <span id="v-sel" className="text-sm font-medium">Select</span>
            <Select defaultValue="visa">
              <SelectTrigger aria-labelledby="v-sel" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="visa">Visa</SelectItem>
                <SelectItem value="master">Mastercard</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1 sm:col-span-2">
            <label htmlFor="v-obs" className="text-sm font-medium">Observação</label>
            <Textarea id="v-obs" placeholder="Anotações da conversa" />
          </div>
        </div>
      </Secao>

      <Secao titulo="FiltroDatas">
        <FiltroDatasDemo />
      </Secao>

      <Secao titulo="Card">
        <div className="grid gap-4 sm:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Maria Souza</CardTitle>
              <CardDescription>iPhone 15 128 GB · há 5 min</CardDescription>
            </CardHeader>
            <CardContent>
              <Linha>
                <EtapaBadge etapa="interesse_qualificado" />
                <DonoBadge dono="ia" />
              </Linha>
            </CardContent>
          </Card>
          <Card size="sm">
            <CardHeader>
              <CardTitle>Card compacto</CardTitle>
              <CardDescription>Variante sm para listas densas.</CardDescription>
            </CardHeader>
          </Card>
        </div>
      </Secao>

      <Secao titulo="Badge">
        <Linha>
          {ETAPAS.map((e) => (
            <EtapaBadge key={e.valor} etapa={e.valor} />
          ))}
        </Linha>
        <Linha>
          <DonoBadge dono="ia" />
          <DonoBadge dono="vendedor" />
        </Linha>
        <Linha>
          <Badge>Padrão</Badge>
          <Badge variant="secondary">Secundário</Badge>
          <Badge variant="outline">Contorno</Badge>
          <Badge variant="success">Sucesso</Badge>
          <Badge variant="warning">Atenção</Badge>
          <Badge variant="danger">Erro</Badge>
        </Linha>
      </Secao>

      <Secao titulo="Interruptor">
        <InterruptorDemo />
      </Secao>

      <Secao titulo="Selo">
        <SeloDemo />
      </Secao>

      <Secao titulo="SequenciaPassos">
        <SequenciaDemo />
      </Secao>

      <Secao titulo="Expansivel">
        <ExpansivelDemo />
      </Secao>

      <Secao titulo="Avatar">
        <Linha>
          <Avatar size="sm"><AvatarFallback>MS</AvatarFallback></Avatar>
          <Avatar><AvatarFallback>JP</AvatarFallback></Avatar>
          <Avatar size="lg"><AvatarFallback>AB</AvatarFallback></Avatar>
        </Linha>
      </Secao>

      <Secao titulo="Dialog">
        <Linha>
          <Dialog>
            <DialogTrigger render={<Button variant="outline">Abrir diálogo</Button>} />
            <DialogContent>
              <DialogHeader>
                <DialogTitle>Devolver ao atendimento da IA?</DialogTitle>
                <DialogDescription>O lead volta para a fila automática.</DialogDescription>
              </DialogHeader>
              <DialogFooter showCloseButton />
            </DialogContent>
          </Dialog>
        </Linha>
      </Secao>

      <Secao titulo="Sheet">
        <Linha>
          <Sheet>
            <SheetTrigger render={<Button variant="outline">Abrir painel lateral</Button>} />
            <SheetContent>
              <SheetHeader>
                <SheetTitle>Detalhes do lead</SheetTitle>
                <SheetDescription>Ficha, conversa e histórico de etapas.</SheetDescription>
              </SheetHeader>
            </SheetContent>
          </Sheet>
        </Linha>
      </Secao>

      <Secao titulo="Tabs">
        <Tabs defaultValue="taxas">
          <TabsList aria-label="Seções de exemplo">
            <TabsTrigger value="taxas">Taxas</TabsTrigger>
            <TabsTrigger value="troca">Troca</TabsTrigger>
            <TabsTrigger value="estoque">Estoque</TabsTrigger>
          </TabsList>
          <TabsContent value="taxas">Conteúdo das taxas.</TabsContent>
          <TabsContent value="troca">Conteúdo da tabela de troca.</TabsContent>
          <TabsContent value="estoque">Conteúdo do estoque.</TabsContent>
        </Tabs>
      </Secao>

      <Secao titulo="Table">
        <Table aria-label="Estoque de exemplo">
          <TableHeader>
            <TableRow>
              <TableHead>Modelo</TableHead>
              <TableHead>Capacidade</TableHead>
              <TableHead className="text-right">Preço</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow>
              <TableCell>iPhone 15</TableCell>
              <TableCell>128 GB</TableCell>
              <TableCell className="text-right font-mono">R$ 4.599,00</TableCell>
            </TableRow>
            <TableRow>
              <TableCell>iPhone 14</TableCell>
              <TableCell>256 GB</TableCell>
              <TableCell className="text-right font-mono">R$ 4.199,00</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </Secao>

      <Secao titulo="DataGrid">
        <p className="text-sm text-muted-foreground">
          Células editáveis, erro por célula (aria-invalid), adicionar e remover linha.
        </p>
        <GradeDemo />
      </Secao>

      <Secao titulo="Formulário guiado">
        <p className="text-sm text-muted-foreground">
          Progresso, CartaoPergunta e GrupoOpcoes (setas movem o foco; espaço marca).
        </p>
        <FormularioGuiadoDemo />
      </Secao>

      <Secao titulo="AjudaCampo">
        <p className="text-sm text-muted-foreground">
          O &ldquo;?&rdquo; ao lado do título: o texto longo abre logo abaixo, fechado por padrão. No máximo uma frase de apoio por cartão; o resto vai para o &ldquo;?&rdquo;.
        </p>
        <AjudaDemo />
      </Secao>

      <Secao titulo="Capitulos">
        <p className="text-sm text-muted-foreground">
          Cartões de capítulo no topo de um fluxo longo: o atual em destaque, o estado sempre em texto, sem rolagem lateral no celular.
        </p>
        <CapitulosDemo />
      </Secao>

      <Secao titulo="TrilhaEtapas">
        <p className="text-sm text-muted-foreground">
          O caminho inteiro numa trilha: o estado de cada etapa em ícone e palavra. No celular vira um botão que abre a lista.
        </p>
        <TrilhaEtapasDemo />
      </Secao>

      <Secao titulo="ListaTextos">
        <p className="text-sm text-muted-foreground">
          Um campo por item, com remover e adicionar; o foco vai para o item novo.
        </p>
        <ListaTextosDemo />
      </Secao>

      <Secao titulo="BlocoLeitura">
        <p className="text-sm text-muted-foreground">
          Texto longo só para conferir: quebras preservadas, fonte mono e rolagem por teclado.
        </p>
        <BlocoLeitura titulo="Prompt do atendimento">
          {"Você é o atendente da loja.\nFale de forma curta e simpática.\n\nNunca invente preço."}
        </BlocoLeitura>
      </Secao>

      <Secao titulo="BlocoAjuste">
        <p className="text-sm text-muted-foreground">
          O bloco da grade de Ajustes: ícone, nome e estado. Com tom, o estado leva bolinha e palavra; sem estado, o esqueleto.
        </p>
        <AjusteDemo />
      </Secao>

      <Secao titulo="PainelAjuste">
        <p className="text-sm text-muted-foreground">
          Abre pelo bloco &ldquo;Follow-up automático&rdquo; acima: à direita no computador, em tela cheia com Voltar no celular.
        </p>
      </Secao>

      <Secao titulo="Toast">
        <ToastDemo />
      </Secao>

      <Secao titulo="Skeleton">
        <div className="flex flex-col gap-2">
          <Skeleton className="h-4 w-48" />
          <Skeleton className="h-4 w-80" />
          <Skeleton className="h-16 w-full" />
        </div>
      </Secao>

      <Secao titulo="GradeSemanal">
        <GradeSemanalDemo />
      </Secao>

      <Secao titulo="FaixaDestaque">
        <FaixaDestaqueDemo />
      </Secao>

      <Secao titulo="Gráficos">
        <GraficosDemo />
      </Secao>

      <Secao titulo="EmptyState">
        <EmptyState
          icon={Inbox}
          title="Nenhuma conversa"
          description="Quando um cliente escrever, a conversa aparece aqui."
          action={<Button variant="outline">Abrir simulador</Button>}
        />
      </Secao>
    </div>
  )
}
