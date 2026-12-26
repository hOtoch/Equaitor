"use client"

import { useRouter, useSearchParams } from "next/navigation"
import { useCallback, useMemo } from "react"

import { enderecoConversas } from "@/lib/endereco-conversas"
import { lerPeriodo } from "@/lib/periodo"

import { Inbox } from "./inbox"

/**
 * Liga a inbox à URL: `/conversas?lead=<id>` abre a conversa (o kanban linka assim). Fechar a conversa volta para
 * `?visao=lista`: sem isso, Conversas (que abre no Quadro por padrão) trocaria de visão. O período do endereço
 * continua nos dois casos; o `mensagem` (o "Ver conversa" de um erro apontado) é só da conversa que ele abriu.
 */
export function InboxDaPagina({ lojaId }: { lojaId: string }) {
  const params = useSearchParams()
  const router = useRouter()
  const leadId = params.get("lead")
  const mensagemId = leadId ? params.get("mensagem") : null
  const periodo = useMemo(() => lerPeriodo(params), [params])

  const selecionar = useCallback(
    (id: string | null) => {
      const mensagem = id === leadId ? mensagemId : null
      router.replace(enderecoConversas(id ? { lead: id, mensagem, periodo } : { visao: "lista", periodo }), {
        scroll: false,
      })
    },
    [router, periodo, leadId, mensagemId],
  )

  return (
    <Inbox lojaId={lojaId} leadId={leadId} mensagemId={mensagemId} onSelecionar={selecionar} periodo={periodo} />
  )
}
