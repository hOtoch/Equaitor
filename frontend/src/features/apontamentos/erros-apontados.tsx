"use client"

import { ChevronLeft, ChevronRight, Flag, MessagesSquare } from "lucide-react"
import Link from "next/link"
import { useCallback, useState } from "react"

import { Badge } from "@/components/ui/badge"
import { Button, buttonVariants } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { EmptyState } from "@/components/ui/empty-state"
import { PageHeader } from "@/components/ui/page-header"
import { SeletorCampo } from "@/components/ui/seletor-campo"
import { Skeleton } from "@/components/ui/skeleton"
import { useCarga } from "@/features/qualidade/use-carga"
import { enderecoConversas } from "@/lib/endereco-conversas"
import { usePodeAgir } from "@/lib/sessao"
import { cn } from "@/lib/utils"

import { AcoesApontamento } from "./acoes-apontamento"
import * as servico from "./api"
import type { Cliente } from "./api"
import { SeloApontamento } from "./selo-apontamento"
import { ROTULO_FILTRO, SITUACOES, estaPendente, type Apontamento, type ResultadoAcao, type SituacaoApontamento } from "./tipos"

const TODAS = "todas"
const ITENS_FILTRO = [
  { value: TODAS, label: "Todas as situações" },
  ...SITUACOES.map((s) => ({ value: s, label: ROTULO_FILTRO[s] })),
]

const FORMATO_DATA = new Intl.DateTimeFormat("pt-BR", { dateStyle: "short", timeStyle: "short" })

function formatarData(iso: string): string {
  const data = new Date(iso)
  return Number.isNaN(data.getTime()) ? "" : FORMATO_DATA.format(data)
}

function Item({
  a,
  podeAgir,
  onEditar,
  onRetirar,
}: {
  a: Apontamento
  podeAgir: boolean
  onEditar: (id: string, correcao: string, motivo: string | null) => Promise<ResultadoAcao>
  onRetirar: (id: string) => Promise<ResultadoAcao>
}) {
  return (
    <li className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4">
      <div className="flex flex-wrap items-center gap-2">
        <SeloApontamento situacao={a.situacao} />
        <Badge variant="outline">{a.origem === "simulador" ? "Simulador" : "Conversa"}</Badge>
        <span className="text-xs text-muted-foreground">{formatarData(a.criado_em)}</span>
        {a.lead_id ? (
          <Link
            href={enderecoConversas({ lead: a.lead_id, mensagem: a.mensagem_id })}
            className={cn(buttonVariants({ variant: "outline", size: "sm" }), "ml-auto")}
          >
            <MessagesSquare aria-hidden data-icon="inline-start" />
            Ver conversa
          </Link>
        ) : (
          <span className="ml-auto text-xs text-muted-foreground">Conversa apagada</span>
        )}
      </div>
      <div className="flex flex-col gap-1 text-sm">
        <p className="text-xs font-medium text-muted-foreground">A IA disse</p>
        <p className="break-words whitespace-pre-wrap text-foreground">{a.texto_original}</p>
      </div>
      <div className="flex flex-col gap-1 text-sm">
        <p className="text-xs font-medium text-muted-foreground">Resposta certa</p>
        <p className="break-words whitespace-pre-wrap text-foreground">{a.correcao}</p>
      </div>
      {a.motivo ? (
        <div className="flex flex-col gap-1 text-sm">
          <p className="text-xs font-medium text-muted-foreground">Por que está errada</p>
          <p className="break-words whitespace-pre-wrap text-foreground">{a.motivo}</p>
        </div>
      ) : null}
      {a.nota_equipe ? (
        <div className="flex flex-col gap-1 rounded-md bg-muted px-3 py-2 text-sm">
          <p className="text-xs font-medium text-muted-foreground">Nota da equipe</p>
          <p className="break-words whitespace-pre-wrap text-foreground">{a.nota_equipe}</p>
        </div>
      ) : null}
      {podeAgir && estaPendente(a) ? (
        <AcoesApontamento apontamento={a} onEditar={onEditar} onRetirar={onRetirar} />
      ) : null}
    </li>
  )
}

/** Tela "Erros apontados": tudo que a loja marcou na IA, com a decisão e a nota da equipe. */
export function ErrosApontados({ lojaId, cliente }: { lojaId: string; cliente?: Cliente }) {
  const podeAgir = usePodeAgir()
  const [situacao, setSituacao] = useState<SituacaoApontamento | null>(null)
  const [pagina, setPagina] = useState(1)

  const buscar = useCallback(
    () => servico.listarApontamentos(lojaId, { situacao, pagina }, cliente),
    [lojaId, situacao, pagina, cliente],
  )
  const lista = useCarga(buscar, `${lojaId}|${situacao ?? ""}|${pagina}`)

  const aposAcao = (r: ResultadoAcao): ResultadoAcao => {
    if (r.ok || r.travado) lista.recarregar()
    return r
  }
  const editar = async (id: string, correcao: string, motivo: string | null) =>
    aposAcao((await servico.editar(lojaId, id, correcao, motivo, cliente)).resultado)
  const retirar = async (id: string) => aposAcao((await servico.retirar(lojaId, id, cliente)).resultado)

  const dados = lista.dados
  const totalPaginas = dados ? Math.max(1, Math.ceil(dados.total / dados.por_pagina)) : 1

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Erros apontados" description="O que você apontou e o que a equipe decidiu." />
      <Campo label="Situação" className="w-full sm:w-64">
        {(controle) => (
          <SeletorCampo
            controle={controle}
            valor={situacao ?? TODAS}
            itens={ITENS_FILTRO}
            aoMudar={(v) => {
              setSituacao(v === TODAS ? null : (v as SituacaoApontamento))
              setPagina(1)
            }}
          />
        )}
      </Campo>

      {lista.status === "carregando" ? (
        <div aria-busy="true" aria-label="Carregando erros apontados" className="flex flex-col gap-3">
          <Skeleton className="h-32" />
          <Skeleton className="h-32" />
        </div>
      ) : lista.status === "erro" || dados === null ? (
        <EmptyState
          icon={Flag}
          title="Não foi possível carregar os erros apontados"
          description="Verifique a conexão e tente de novo."
          action={<Button onClick={lista.recarregar}>Tentar de novo</Button>}
        />
      ) : dados.total === 0 ? (
        <EmptyState
          icon={Flag}
          title="Nenhum erro apontado"
          description="Use Apontar erro numa mensagem da IA em Conversas."
        />
      ) : (
        <div aria-busy={lista.atualizando} className="flex flex-col gap-3">
          <ul className="flex flex-col gap-3">
            {dados.itens.map((a) => (
              <Item key={a.id} a={a} podeAgir={podeAgir} onEditar={editar} onRetirar={retirar} />
            ))}
          </ul>
          {totalPaginas > 1 ? (
            <div className="flex items-center justify-end gap-2 text-sm text-muted-foreground">
              <Button
                size="icon-sm"
                variant="outline"
                aria-label="Página anterior"
                disabled={dados.pagina <= 1}
                onClick={() => setPagina(dados.pagina - 1)}
              >
                <ChevronLeft aria-hidden />
              </Button>
              <span aria-live="polite">{`Página ${dados.pagina} de ${totalPaginas}`}</span>
              <Button
                size="icon-sm"
                variant="outline"
                aria-label="Próxima página"
                disabled={dados.pagina >= totalPaginas}
                onClick={() => setPagina(dados.pagina + 1)}
              >
                <ChevronRight aria-hidden />
              </Button>
            </div>
          ) : null}
        </div>
      )}
    </div>
  )
}
