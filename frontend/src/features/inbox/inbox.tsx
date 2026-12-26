"use client"

import { WifiOff } from "lucide-react"
import { useMemo, useState } from "react"

import { EmptyState } from "@/components/ui/empty-state"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { api } from "@/lib/api"
import { noPeriodo, TODAS, type Periodo } from "@/lib/periodo"
import { useSessaoOpcional } from "@/lib/sessao"
import { useAgora } from "@/lib/use-agora"
import { cn } from "@/lib/utils"

import { Conversa } from "./conversa"
import { ListaConversas } from "./lista-conversas"
import { PainelFicha } from "./painel-ficha"
import { FILTRO_TODAS, filtrarConversas, opcoesDoFiltro } from "./regras"
import { useFiltroConversas } from "./use-filtro-conversas"
import { useInbox, type Assinar, type Cliente } from "./use-inbox"

type Props = {
  lojaId: string
  /** Conversa aberta (vem da URL `?lead=`); null = só a lista. */
  leadId: string | null
  onSelecionar: (leadId: string | null) => void
  /** Mensagem do erro apontado, para abrir a conversa nela. */
  mensagemId?: string | null
  /** Recorta a Lista pelo dia em que a conversa começou; a conversa aberta não depende dele. */
  periodo?: Periodo
  /** Troca o acesso à API/SSE (testes). */
  cliente?: Cliente
  assinar?: Assinar
}

export function Inbox({
  lojaId,
  leadId,
  onSelecionar,
  mensagemId,
  periodo = TODAS,
  cliente = api,
  assinar,
}: Props) {
  const [fichaAberta, setFichaAberta] = useState(false)
  const inbox = useInbox(lojaId, leadId, cliente, assinar, (removido) => {
    // a conversa aberta deixou de existir (reset aqui ou em outra aba): volta para a lista
    if (removido === leadId) {
      setFichaAberta(false)
      onSelecionar(null)
    }
  })
  // quem atende é o login: o vendedor dele (o do vendedor; o do gerente nasce no primeiro "Assumir")
  const sessao = useSessaoOpcional()
  const vendedorDoLogin = sessao?.vendedorId ?? null
  const recarregarIdentidade = sessao?.recarregarIdentidade
  const [vendedorAssumido, setVendedorAssumido] = useState<string | null>(null)
  const vendedorId = vendedorDoLogin ?? vendedorAssumido

  // o gerente (e o admin) recorta a Lista por vendedor; o vendedor já recebe só o dele do servidor
  const ehVendedor = sessao?.papel === "vendedor"
  const [filtroLembrado, escolherFiltro] = useFiltroConversas(lojaId)
  const opcoesFiltro = useMemo(
    () =>
      ehVendedor ? null : opcoesDoFiltro({ vendedores: inbox.vendedores, conversas: inbox.conversas, vendedorDoLogin: vendedorId }),
    [ehVendedor, inbox.vendedores, inbox.conversas, vendedorId],
  )
  // filtro lembrado que já não existe (vendedor removido) volta para "Todas"
  const filtro = opcoesFiltro?.some((o) => o.valor === filtroLembrado) ? filtroLembrado : FILTRO_TODAS
  const agora = useAgora()
  const visiveis = useMemo(
    () => filtrarConversas(inbox.conversas, filtro, vendedorId).filter((c) => noPeriodo(c.criado_em, periodo, agora)),
    [inbox.conversas, filtro, vendedorId, periodo, agora],
  )

  async function assumir() {
    const card = await inbox.assumir()
    if (!card) return
    // gerente sem vendedor ligado: o card traz o vendedor que o servidor criou, e ele passa a valer já;
    // a identidade é lida de novo para o próximo carregamento já vir com o vínculo
    if (!vendedorDoLogin && card.vendedor_id) {
      setVendedorAssumido(card.vendedor_id)
      void recarregarIdentidade?.()
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        {inbox.tempoRealOk ? null : (
          <p role="status" className="flex items-center gap-1.5 text-xs text-muted-foreground">
            <WifiOff aria-hidden className="size-3.5 text-warning" />
            Tempo real indisponível, reconectando...
          </p>
        )}
      </div>

      {/* No celular, com a conversa aberta, ela cobre a tela (`TelaCheiaMovel`) e a grade não ocupa altura.
          No computador, os 17rem descontam o que fica acima dela, inclusive o filtro de período de Conversas. */}
      <div
        className={cn(
          "grid h-[calc(100dvh-17rem)] min-h-96 gap-4 lg:grid-cols-[18rem_minmax(0,1fr)] xl:grid-cols-[18rem_minmax(0,1fr)_20rem]",
          leadId && "max-lg:h-0 max-lg:min-h-0",
        )}
      >
        <ListaConversas
          conversas={visiveis}
          opcoesFiltro={opcoesFiltro}
          filtro={filtro}
          onFiltrar={escolherFiltro}
          filtrando={filtro !== FILTRO_TODAS || periodo.tipo !== "todas"}
          status={inbox.statusLista}
          leadId={leadId}
          onSelecionar={onSelecionar}
          onRecarregar={inbox.recarregar}
          className={cn(leadId ? "hidden lg:flex" : "flex")}
        />

        {leadId ? (
          <Conversa
            detalhe={inbox.detalhe}
            status={inbox.statusDetalhe}
            vendedorAtualId={vendedorId}
            ocupado={inbox.ocupado}
            semCanal={inbox.semCanal}
            onAssumir={() => void assumir()}
            onDevolver={() => void inbox.devolver()}
            onEnviar={inbox.enviar}
            onVoltar={() => onSelecionar(null)}
            onVerFicha={() => setFichaAberta(true)}
            onRecarregar={inbox.recarregar}
            mensagemApontada={mensagemId}
            lojaId={lojaId}
            cliente={cliente}
            className="flex"
          />
        ) : (
          <div className="hidden min-h-0 lg:block">
            <EmptyState
              title="Selecione uma conversa"
              description="Escolha um cliente na lista para ver as mensagens."
            />
          </div>
        )}

        <aside
          aria-label="Ficha do cliente"
          className="hidden min-h-0 overflow-y-auto xl:block"
        >
          {inbox.detalhe ? (
            <PainelFicha
              detalhe={inbox.detalhe}
              ocupado={inbox.ocupado}
              onResetar={() => void inbox.resetar()}
              lojaId={lojaId}
              cliente={cliente}
            />
          ) : null}
        </aside>
      </div>

      <Sheet open={fichaAberta} onOpenChange={setFichaAberta}>
        <SheetContent side="right" className="overflow-y-auto">
          <SheetHeader>
            <SheetTitle>Ficha do cliente</SheetTitle>
            <SheetDescription>Dados coletados, pendências e proposta.</SheetDescription>
          </SheetHeader>
          <div className="px-4 pb-4">
            {inbox.detalhe ? (
              <PainelFicha
              detalhe={inbox.detalhe}
              ocupado={inbox.ocupado}
              onResetar={() => void inbox.resetar()}
              lojaId={lojaId}
              cliente={cliente}
            />
            ) : null}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  )
}
