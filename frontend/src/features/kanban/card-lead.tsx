"use client"

import { useDraggable } from "@dnd-kit/core"
import { Camera, Globe, MessageCircle, MessagesSquare } from "lucide-react"
import Link from "next/link"

import { Badge, DonoBadge } from "@/components/ui/badge"
import { Card } from "@/components/ui/card"
import type { CardLead } from "@/lib/api"
import { enderecoConversas } from "@/lib/endereco-conversas"
import { contatoDoLead } from "@/lib/lead"
import { formatarInicio, type Periodo } from "@/lib/periodo"
import { usePodeAgir } from "@/lib/sessao"
import { cn } from "@/lib/utils"

import { formatarValor, tempoNaEtapa } from "./regras"
import { canalDoLead, urgencia, type Urgencia } from "./visual"

const ICONE_DO_CANAL = {
  whatsapp: MessageCircle,
  web: Globe,
  instagram: Camera,
  outro: MessagesSquare,
} as const

const PONTO_DA_URGENCIA: Record<Urgencia, string> = {
  alta: "bg-warning",
  ok: "bg-success",
  normal: "bg-muted-foreground",
}

function IconeDoCanal({ canal }: { canal: string }) {
  const { id, rotulo } = canalDoLead(canal)
  const Icone = ICONE_DO_CANAL[id]
  return (
    <span role="img" aria-label={rotulo} title={rotulo} className="shrink-0 text-muted-foreground">
      <Icone aria-hidden="true" className="size-3.5" />
    </span>
  )
}

/** Conteúdo visual do card (também usado no overlay durante o arrasto). */
export function ConteudoCard({
  lead,
  agora,
  periodo,
  link = true,
}: {
  lead: CardLead
  agora: Date
  periodo?: Periodo
  link?: boolean
}) {
  const { titulo, detalhe } = contatoDoLead(lead)
  const valor = formatarValor(lead.valor_estimado)
  const dono = lead.dono === "ia" ? "ia" : "vendedor"
  const nivel = urgencia(lead, agora)
  return (
    <>
      <div className="flex items-start justify-between gap-2">
        {link ? (
          <Link
            href={enderecoConversas({ lead: lead.id, periodo })}
            className="truncate text-sm font-semibold text-foreground underline-offset-4 outline-none hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {titulo}
          </Link>
        ) : (
          <span className="truncate text-sm font-semibold text-foreground">{titulo}</span>
        )}
        {valor ? <span className="shrink-0 font-mono text-sm font-semibold text-foreground">{valor}</span> : null}
      </div>
      <div className="flex items-center gap-1.5">
        <IconeDoCanal canal={lead.canal} />
        <span className="truncate font-mono text-xs text-muted-foreground">{detalhe}</span>
        <span className="ml-auto shrink-0 text-xs text-muted-foreground">{formatarInicio(lead.criado_em, agora)}</span>
      </div>
      <Badge variant="outline" className={cn("max-w-full justify-start", !lead.aparelho_desejado && "text-muted-foreground")}>
        <span className="truncate">{lead.aparelho_desejado ?? "Aparelho a definir"}</span>
      </Badge>
      <div className="mt-1 flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5">
          <DonoBadge dono={dono} />
          {lead.vendedor_nome ? (
            <span className="truncate text-xs text-muted-foreground">{lead.vendedor_nome}</span>
          ) : null}
        </span>
        <span className="flex shrink-0 items-center gap-1.5 text-xs text-muted-foreground" title="Tempo na etapa">
          <span
            aria-hidden="true"
            data-urgencia={nivel}
            className={cn("size-2 rounded-full", PONTO_DA_URGENCIA[nivel])}
          />
          <span className={cn(nivel === "alta" && "font-medium text-foreground")}>
            {tempoNaEtapa(lead.etapa_desde, agora)}
          </span>
        </span>
      </div>
    </>
  )
}

export function CardDoLead({ lead, agora, periodo }: { lead: CardLead; agora: Date; periodo?: Periodo }) {
  const podeAgir = usePodeAgir()
  const { attributes, listeners, setNodeRef, isDragging } = useDraggable({ id: lead.id, disabled: !podeAgir })
  if (!podeAgir) {
    // só leitura (admin): card sem arrasto, mas com o link da conversa
    return (
      <li>
        <Card size="sm" role="group" aria-label={contatoDoLead(lead).titulo} data-lead-id={lead.id} className="gap-1 px-3">
          <ConteudoCard lead={lead} agora={agora} periodo={periodo} />
        </Card>
      </li>
    )
  }
  return (
    <li>
      <Card
        size="sm"
        ref={setNodeRef}
        {...attributes}
        {...listeners}
        role="group"
        aria-label={contatoDoLead(lead).titulo}
        data-lead-id={lead.id}
        data-arrastando={isDragging || undefined}
        className={cn(
          "cursor-grab touch-manipulation gap-1 px-3 outline-none focus-visible:ring-2 focus-visible:ring-ring active:cursor-grabbing",
          isDragging && "opacity-40",
        )}
      >
        <ConteudoCard lead={lead} agora={agora} periodo={periodo} />
      </Card>
    </li>
  )
}
