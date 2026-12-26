"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { useCallback, useMemo } from "react"

import { enderecoConversas } from "@/lib/endereco-conversas"
import { lerPeriodo } from "@/lib/periodo"

import { Inbox } from "./inbox"

/**
 * Liga a inbox à URL: `/conversas?lead=<id>` abre a conversa (o kanban linka assim). Fechar a conversa volta para
 * `?visao=lista`: sem isso, Conversas (que abre no Quadro por padrão) trocaria de visão. O período do endereço
 * continua nos dois casos.
 */
export function InboxDaPagina({ lojaId }: { lojaId: string }) {
  const params = useSearchParams()
  const router = useRouter()
  const leadId = params.get("lead")
  const periodo = useMemo(() => lerPeriodo(params), [params])

  const selecionar = useCallback(
    (id: string | null) =>
      router.replace(enderecoConversas(id ? { lead: id, periodo } : { visao: "lista", periodo }), { scroll: false }),
    [router, periodo],
  )

  return <Inbox lojaId={lojaId} leadId={leadId} onSelecionar={selecionar} periodo={periodo} />
}
