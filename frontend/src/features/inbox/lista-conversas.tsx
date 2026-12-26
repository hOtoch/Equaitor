"use client"

import { DonoBadge } from "@/components/ui/badge"
import { SeloPendencia } from "@/components/ui/selo-pendencia"
import { Skeleton } from "@/components/ui/skeleton"
import { EmptyState } from "@/components/ui/empty-state"
import { Button } from "@/components/ui/button"
import type { CardLead } from "@/lib/api"
import { contatoDoLead } from "@/lib/lead"
import { formatarInicio } from "@/lib/periodo"
import { useAgora } from "@/lib/use-agora"
import { cn } from "@/lib/utils"

import { separarPorPendencia, type FiltroConversas, type OpcaoFiltro } from "./regras"
import type { StatusCarga } from "./use-inbox"

type Props = {
  conversas: CardLead[]
  status: StatusCarga
  leadId: string | null
  onSelecionar: (leadId: string) => void
  onRecarregar: () => void
  /** Opções do filtro do gerente; `null` (vendedor) não mostra o filtro. */
  opcoesFiltro: OpcaoFiltro[] | null
  filtro: FiltroConversas
  onFiltrar: (filtro: FiltroConversas) => void
  /** Há um recorte ativo: lista vazia significa "nada neste filtro", não "nenhuma conversa". */
  filtrando?: boolean
  className?: string
}

function ItemConversa({
  c,
  agora,
  selecionada,
  onSelecionar,
}: {
  c: CardLead
  agora: Date
  selecionada: boolean
  onSelecionar: (leadId: string) => void
}) {
  const contato = contatoDoLead(c)
  return (
    <li>
      <button
        type="button"
        onClick={() => onSelecionar(c.id)}
        aria-current={selecionada ? "true" : undefined}
        className={cn(
          "flex w-full flex-col gap-0.5 rounded-lg border border-transparent px-3 py-2 text-left outline-none",
          "hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50",
          selecionada && "border-border bg-muted",
        )}
      >
        <span className="flex items-center justify-between gap-2">
          <span className="truncate text-sm font-medium text-foreground">{contato.titulo}</span>
          <span className="flex shrink-0 items-center gap-1">
            <SeloPendencia pendencia={c.pendencia} vendedorNome={c.vendedor_nome} />
            <DonoBadge dono={c.dono === "ia" ? "ia" : "vendedor"} />
          </span>
        </span>
        <span className="truncate text-xs text-muted-foreground">{contato.detalhe}</span>
        <span className="flex items-center justify-between gap-2 text-xs text-muted-foreground">
          <span className="truncate">{c.aparelho_desejado ?? "Aparelho não definido"}</span>
          <span className="shrink-0">{formatarInicio(c.criado_em, agora)}</span>
        </span>
      </button>
    </li>
  )
}

function Filtro({
  opcoes,
  filtro,
  onFiltrar,
}: {
  opcoes: OpcaoFiltro[]
  filtro: FiltroConversas
  onFiltrar: (filtro: FiltroConversas) => void
}) {
  return (
    <div role="group" aria-label="Filtrar conversas" className="flex flex-wrap gap-1.5">
      {opcoes.map((o) => (
        <Button
          key={o.valor}
          size="xs"
          variant={o.valor === filtro ? "default" : "outline"}
          aria-pressed={o.valor === filtro}
          onClick={() => onFiltrar(o.valor)}
        >
          {o.rotulo}
        </Button>
      ))}
    </div>
  )
}

export function ListaConversas({
  conversas,
  status,
  leadId,
  onSelecionar,
  onRecarregar,
  opcoesFiltro,
  filtro,
  onFiltrar,
  filtrando = false,
  className,
}: Props) {
  const agora = useAgora()
  let corpo
  if (status === "carregando") {
    corpo = (
      <div className="flex flex-col gap-2" role="status" aria-label="Carregando conversas">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-16 w-full" />
        ))}
      </div>
    )
  } else if (status === "erro") {
    corpo = (
      <EmptyState
        title="Não foi possível carregar as conversas"
        description="Verifique a conexão com o servidor."
        action={
          <Button variant="outline" size="sm" onClick={onRecarregar}>
            Tentar de novo
          </Button>
        }
      />
    )
  } else if (conversas.length === 0) {
    corpo = filtrando ? (
      <EmptyState
        title="Nenhuma conversa neste filtro"
        description="Troque o filtro para ver as outras conversas."
      />
    ) : (
      <EmptyState
        title="Nenhuma conversa ainda"
        description="Os clientes aparecem aqui quando alguém chamar a loja."
      />
    )
  } else {
    const { precisam, demais } = separarPorPendencia(conversas)
    corpo = (
      <>
        {precisam.length > 0 ? (
          <div className="flex flex-col gap-1 rounded-xl border border-warning/50 bg-warning/10 p-1.5">
            <h3 className="flex items-center justify-between px-1.5 pt-0.5 text-xs font-semibold text-foreground">
              <span id="titulo-precisa-de-voce">Precisa de você</span>
              <span className="tabular-nums">{precisam.length}</span>
            </h3>
            <ul aria-labelledby="titulo-precisa-de-voce" className="flex flex-col gap-1">
              {precisam.map((c) => (
                <ItemConversa key={c.id} c={c} agora={agora} selecionada={c.id === leadId} onSelecionar={onSelecionar} />
              ))}
            </ul>
          </div>
        ) : null}
        {demais.length > 0 ? (
          <div className="flex flex-col gap-1">
            <h3 id="titulo-com-a-ia" className="px-1.5 text-xs font-semibold text-muted-foreground">
              Com a IA e já vistas
            </h3>
            <ul aria-labelledby="titulo-com-a-ia" className="flex flex-col gap-1">
              {demais.map((c) => (
                <ItemConversa key={c.id} c={c} agora={agora} selecionada={c.id === leadId} onSelecionar={onSelecionar} />
              ))}
            </ul>
          </div>
        ) : null}
      </>
    )
  }

  return (
    <section aria-label="Lista de conversas" className={cn("min-h-0 flex-col gap-2 overflow-y-auto", className)}>
      {opcoesFiltro && status === "pronto" ? <Filtro opcoes={opcoesFiltro} filtro={filtro} onFiltrar={onFiltrar} /> : null}
      {corpo}
    </section>
  )
}
