"use client"

import Link from "next/link"
import { useRouter, useSearchParams } from "next/navigation"

import { buttonVariants, Button } from "@/components/ui/button"
import { FiltroDatas } from "@/components/ui/filtro-datas"
import { InboxDaPagina } from "@/features/inbox/inbox-da-pagina"
import { KanbanBoard } from "@/features/kanban/kanban-board"
import { enderecoConversas } from "@/lib/endereco-conversas"
import { lerPeriodo, type Periodo } from "@/lib/periodo"
import { useEhVendedor } from "@/lib/sessao"
import { cn } from "@/lib/utils"

type Visao = "quadro" | "lista"

const VISOES: { valor: Visao; rotulo: string }[] = [
  { valor: "quadro", rotulo: "Quadro" },
  { valor: "lista", rotulo: "Lista" },
]

/** `?lead=` implica Lista (os links do Kanban e de Hoje abrem a conversa); senão vale `?visao=`, padrão Quadro. */
function visaoDoEndereco(params: URLSearchParams): Visao {
  if (params.get("lead")) return "lista"
  return params.get("visao") === "lista" ? "lista" : "quadro"
}

/**
 * Conversas: os mesmos clientes em Quadro (funil) ou Lista (caixa de entrada), escolhidos no endereço, assim como
 * o período (pelo dia em que a conversa começou), que vale nas duas visões.
 */
export function Conversas({ lojaId }: { lojaId: string }) {
  const params = useSearchParams()
  const router = useRouter()
  // o simulador é do gerente: o vendedor só atende
  const ehVendedor = useEhVendedor()
  const visao = visaoDoEndereco(params)
  const periodo = lerPeriodo(params)

  const ir = (endereco: string) => router.replace(endereco, { scroll: false })

  function filtrarPeriodo(novo: Periodo) {
    // com uma conversa aberta, ela continua aberta, na mensagem apontada se veio de um erro
    const lead = params.get("lead")
    const mensagem = params.get("mensagem")
    ir(enderecoConversas(lead ? { lead, mensagem, periodo: novo } : { visao, periodo: novo }))
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div role="group" aria-label="Visão das conversas" className="flex gap-1">
          {VISOES.map(({ valor, rotulo }) => (
            <Button
              key={valor}
              type="button"
              variant={visao === valor ? "secondary" : "outline"}
              aria-pressed={visao === valor}
              onClick={() => ir(enderecoConversas({ visao: valor, periodo }))}
            >
              {rotulo}
            </Button>
          ))}
        </div>
        {ehVendedor ? null : (
          <Link href="/simulador" className={cn(buttonVariants({ variant: "outline" }))}>
            Testar a IA
          </Link>
        )}
      </div>
      <FiltroDatas valor={periodo} aoMudar={filtrarPeriodo} />
      {visao === "quadro" ? <KanbanBoard lojaId={lojaId} periodo={periodo} /> : <InboxDaPagina lojaId={lojaId} />}
    </div>
  )
}
