"use client"

import { ChevronDown, ChevronRight, History } from "lucide-react"
import { useCallback, useRef, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { EmptyState } from "@/components/ui/empty-state"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Expansivel } from "@/components/ui/expansivel"
import { Skeleton } from "@/components/ui/skeleton"
import { api, type TurnoRastro } from "@/lib/api"

import {
  descreverEvento,
  formatarCustoUsd,
  formatarQuando,
  formatarTokens,
  resumirValor,
} from "./rastro-formato"
import type { Cliente } from "./use-inbox"

type Status = "carregando" | "pronto" | "erro"

function Secao({ titulo, children }: { titulo: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <h4 className="text-xs font-medium text-muted-foreground">{titulo}</h4>
      {children}
    </div>
  )
}

function Codigo({ children, testId }: { children: string; testId?: string }) {
  return (
    <code data-testid={testId} className="block whitespace-pre-wrap break-all rounded-md bg-muted px-2 py-1 font-mono text-xs text-foreground">
      {children}
    </code>
  )
}

type PropsCartaoTurno = {
  turno: TurnoRastro
  /**
   * Sem a prop, o cartão é sempre aberto (o "Ver rastro" de Conversas). Com ela, o título vira um botão que
   * abre e fecha o corpo, começando recolhido (`true`) ou aberto (`false`).
   */
  recolhido?: boolean
}

/** Uma rodada do rastro: entradas, mudanças de estado, ferramentas, chamadas ao LLM e eventos. */
export function CartaoTurno({ turno, recolhido }: PropsCartaoTurno) {
  const expansivel = recolhido !== undefined
  const [aberto, setAberto] = useState(!recolhido)
  const custo = formatarCustoUsd(turno.custo_usd)
  const titulo = (
    <>
      <span className="flex items-center gap-1">
        {expansivel ? (
          aberto ? <ChevronDown aria-hidden className="size-4" /> : <ChevronRight aria-hidden className="size-4" />
        ) : null}
        Rodada {turno.rodada}
      </span>
      <span className="text-xs font-normal text-muted-foreground">
        {formatarQuando(turno.criado_em)}
        {custo ? ` · ${custo}` : ""}
      </span>
    </>
  )
  return (
    <article aria-label={`Rodada ${turno.rodada}`}>
      <Card size="sm">
        <CardHeader>
          <CardTitle className="flex items-center justify-between gap-2">
            {expansivel ? (
              <button
                type="button"
                aria-expanded={aberto}
                onClick={() => setAberto((a) => !a)}
                className="flex w-full items-center justify-between gap-2 text-left outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
              >
                {titulo}
              </button>
            ) : (
              titulo
            )}
          </CardTitle>
        </CardHeader>
        {aberto ? (
          <CardContent className="flex flex-col gap-3">
            {turno.erro ? (
              <p role="note" className="text-sm text-danger">
                {turno.erro}
              </p>
            ) : null}

            {turno.entradas.length ? (
              <Secao titulo="Entradas">
                <ul className="flex flex-col gap-1">
                  {turno.entradas.map((e, i) => (
                    <li key={i} className="text-sm text-foreground">
                      {e}
                    </li>
                  ))}
                </ul>
              </Secao>
            ) : null}

            {turno.estado.length ? (
              <Secao titulo="Mudanças no estado">
                <ul className="flex flex-col gap-1">
                  {turno.estado.map((m, i) => (
                    <li key={i} className="flex flex-col text-xs">
                      <span className="font-mono text-muted-foreground">{m.campo}</span>
                      <span className="text-foreground">
                        <span data-testid="estado-antes">{resumirValor(m.antes, 80)}</span>
                        {" → "}
                        <span data-testid="estado-depois">{resumirValor(m.depois, 80)}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </Secao>
            ) : null}

            {turno.ferramentas.length ? (
              <Secao titulo="Ferramentas">
                <ul className="flex flex-col gap-2">
                  {turno.ferramentas.map((f, i) => (
                    <li key={i} className="flex flex-col gap-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm text-foreground">{f.nome}</span>
                        {f.erro ? <Badge variant="danger">Erro na ferramenta</Badge> : null}
                        {f.latencia_ms !== null && f.latencia_ms !== undefined ? (
                          <span className="text-xs text-muted-foreground">{f.latencia_ms} ms</span>
                        ) : null}
                      </div>
                      <Codigo testId="ferramenta-entrada">{resumirValor(f.entrada)}</Codigo>
                      <Codigo testId="ferramenta-saida">{resumirValor(f.saida)}</Codigo>
                    </li>
                  ))}
                </ul>
              </Secao>
            ) : null}

            {turno.chamadas_llm.length ? (
              <Secao titulo="Chamadas ao LLM">
                <ul className="flex flex-col gap-1">
                  {turno.chamadas_llm.map((c, i) => {
                    const custoChamada = formatarCustoUsd(c.custo_usd)
                    return (
                      <li key={i} className="flex flex-col text-xs">
                        <span className="font-mono text-foreground">{c.modelo ?? "modelo desconhecido"}</span>
                        <span className="text-muted-foreground">
                          {`${formatarTokens(c.entrada) ?? 0} entrada · ${formatarTokens(c.saida) ?? 0} saída`}
                          {c.cache_leitura ? ` · ${formatarTokens(c.cache_leitura)} do cache` : ""}
                          {c.latencia_ms !== null && c.latencia_ms !== undefined ? ` · ${c.latencia_ms} ms` : ""}
                          {custoChamada ? ` · ${custoChamada}` : ""}
                        </span>
                        {c.estado_lido ? (
                          <Expansivel titulo="Estado que a IA leu" className="mt-1">
                            <Codigo testId="estado-lido">{c.estado_lido}</Codigo>
                          </Expansivel>
                        ) : null}
                      </li>
                    )
                  })}
                </ul>
              </Secao>
            ) : null}

            {turno.texto_final ? (
              <Secao titulo="Texto final">
                <p className="text-sm text-foreground">{turno.texto_final}</p>
              </Secao>
            ) : null}

            {turno.handoff.solicitado || turno.eventos.length ? (
              <Secao titulo="Eventos e correções">
                <ul className="flex list-disc flex-col gap-1 pl-4 text-xs text-foreground">
                  {turno.handoff.solicitado ? (
                    <li>
                      {descreverEvento("handoff", turno.handoff.motivo ? { motivo: turno.handoff.motivo } : null)}
                    </li>
                  ) : null}
                  {turno.eventos
                    .filter((e) => !(e.tipo === "handoff" && turno.handoff.solicitado))
                    .map((e, i) => (
                      <li key={i}>{descreverEvento(e.tipo, e.payload)}</li>
                    ))}
                </ul>
              </Secao>
            ) : null}
          </CardContent>
        ) : null}
      </Card>
    </article>
  )
}

type Props = {
  lojaId: string
  leadId: string
  /** Troca o acesso à API (testes). */
  cliente?: Cliente
}

/** Botão "Ver rastro" + Sheet com a linha do tempo dos turnos do lead (rota do rastro). */
export function VerRastro({ lojaId, leadId, cliente = api }: Props) {
  const [aberto, setAberto] = useState(false)
  const [status, setStatus] = useState<Status>("carregando")
  const [turnos, setTurnos] = useState<TurnoRastro[]>([])
  const sequencia = useRef(0)

  const carregar = useCallback(() => {
    const minha = ++sequencia.current
    setStatus("carregando")
    cliente
      .GET("/lojas/{loja_id}/leads/{lead_id}/rastro", {
        params: { path: { loja_id: lojaId, lead_id: leadId } },
      })
      .then(({ data }) => {
        if (minha !== sequencia.current) return
        if (data) {
          setTurnos(data.turnos)
          setStatus("pronto")
        } else setStatus("erro")
      })
      .catch(() => {
        if (minha === sequencia.current) setStatus("erro")
      })
  }, [cliente, lojaId, leadId])

  function mudar(valor: boolean) {
    setAberto(valor)
    if (valor) carregar()
    else sequencia.current++
  }

  return (
    <>
      <Button variant="outline" size="sm" onClick={() => mudar(true)}>
        <History aria-hidden data-icon="inline-start" />
        Ver rastro
      </Button>
      <Sheet open={aberto} onOpenChange={mudar}>
        <SheetContent side="right" className="overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>Rastro da conversa</SheetTitle>
            <SheetDescription>
              O que a IA recebeu, decidiu e respondeu.
            </SheetDescription>
          </SheetHeader>
          <div className="flex flex-col gap-3 px-4 pb-4">
            {status === "carregando" ? (
              <div role="status" aria-label="Carregando o rastro" className="flex flex-col gap-3">
                <Skeleton className="h-24 w-full" />
                <Skeleton className="h-24 w-full" />
              </div>
            ) : null}
            {status === "erro" ? (
              <div role="alert" className="flex flex-col items-start gap-2">
                <p className="text-sm text-foreground">Não foi possível carregar o rastro.</p>
                <Button variant="outline" size="sm" onClick={carregar}>
                  Tentar de novo
                </Button>
              </div>
            ) : null}
            {status === "pronto" && turnos.length === 0 ? (
              <EmptyState
                title="Nenhum rastro registrado"
                description="Fica guardado por alguns dias e depois some."
              />
            ) : null}
            {status === "pronto" ? turnos.map((t) => <CartaoTurno key={t.id} turno={t} />) : null}
          </div>
        </SheetContent>
      </Sheet>
    </>
  )
}
