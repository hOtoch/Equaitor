"use client"

import { ArrowLeft, FlaskConical, Send, UserRound } from "lucide-react"
import { useEffect, useRef, useState, type KeyboardEvent } from "react"

import { DonoBadge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { EmptyState } from "@/components/ui/empty-state"
import { MessageBubble } from "@/components/ui/message-bubble"
import { Skeleton } from "@/components/ui/skeleton"
import { TelaCheiaMovel } from "@/components/ui/tela-cheia-movel"
import { Textarea } from "@/components/ui/textarea"
import type { Cliente as ClienteApontamentos } from "@/features/apontamentos/api"
import { ApontamentosDaMensagem } from "@/features/apontamentos/apontamentos-da-mensagem"
import { useApontamentos } from "@/features/apontamentos/use-apontamentos"
import type { DetalheLead, MensagemLead } from "@/lib/api"
import { contatoDoLead } from "@/lib/lead"
import { formatarInicio } from "@/lib/periodo"
import { usePodeAgir } from "@/lib/sessao"
import { useAgora } from "@/lib/use-agora"
import { cn } from "@/lib/utils"

import { interpretarDono, podeAssumir, podeResponder } from "./regras"
import type { StatusCarga } from "./use-inbox"

type Props = {
  detalhe: DetalheLead | null
  status: StatusCarga
  vendedorAtualId: string | null
  ocupado: boolean
  semCanal: ReadonlySet<string>
  onAssumir: () => void
  onDevolver: () => void
  onEnviar: (texto: string) => Promise<boolean>
  onVoltar: () => void
  onVerFicha: () => void
  onRecarregar: () => void
  /** Mensagem do erro apontado (`?mensagem=`): a conversa abre nela, destacada, em vez de no fim. */
  mensagemApontada?: string | null
  /** Loja da conversa: liga o "Apontar erro" nas mensagens da IA (sem ela, o botão não aparece). */
  lojaId?: string
  /** Troca o acesso à API dos apontamentos (testes). */
  cliente?: ClienteApontamentos
  className?: string
}

function autorDoBalao(m: MensagemLead): string | undefined {
  if (m.autor === "ia") return "IA"
  if (m.autor === "vendedor") return "Vendedor"
  return undefined
}

/** Rola só o corpo da conversa (nunca a página) até o alvo ficar no meio; o que não cabe começa pelo topo. */
function centralizar(corpo: HTMLElement, alvo: HTMLElement) {
  const folga = Math.max(0, (corpo.clientHeight - alvo.clientHeight) / 2)
  corpo.scrollTop += alvo.getBoundingClientRect().top - corpo.getBoundingClientRect().top - folga
}

function situacao(detalhe: DetalheLead, vendedorAtualId: string | null): string {
  const dono = interpretarDono(detalhe.card.dono)
  if (dono.tipo === "ia") return "IA atendendo"
  if (dono.vendedorId === null) return "Aguardando vendedor"
  if (podeResponder(detalhe.card.dono, vendedorAtualId)) return "Você está atendendo"
  return `Atendida por ${detalhe.card.vendedor_nome ?? "outro vendedor"}`
}

export function Conversa({
  detalhe,
  status,
  vendedorAtualId,
  ocupado,
  semCanal,
  onAssumir,
  onDevolver,
  onEnviar,
  onVoltar,
  onVerFicha,
  onRecarregar,
  mensagemApontada,
  lojaId,
  cliente,
  className,
}: Props) {
  const podeAgir = usePodeAgir()
  const agora = useAgora()
  const [texto, setTexto] = useState("")
  const [enviando, setEnviando] = useState(false)
  // conta os envios aceitos de quem está olhando: cada um leva a tela ao fim
  const [envios, setEnvios] = useState(0)
  const lista = useRef<HTMLDivElement>(null)
  const mensagens = detalhe?.mensagens
  const apontamentos = useApontamentos(lojaId, mensagens?.[0]?.conversa_id, cliente)

  const apontada = useRef<HTMLDivElement>(null)
  // a mensagem em que a tela já foi posta: dali em diante quem rola é a pessoa
  const posicionada = useRef<string | null>(null)

  useEffect(() => {
    const el = lista.current
    if (!el) return
    const alvo = apontada.current
    // sem mensagem pedida, ou ela não existe mais: acompanha o fim
    if (!alvo) {
      posicionada.current = null
      el.scrollTop = el.scrollHeight
    } else if (posicionada.current !== mensagemApontada) {
      posicionada.current = mensagemApontada ?? null
      centralizar(el, alvo)
    }
  }, [mensagens, mensagemApontada])

  // a própria resposta aparece mesmo com a tela posta na mensagem apontada; o que chega de outros não a move
  useEffect(() => {
    const el = lista.current
    if (el && envios > 0) el.scrollTop = el.scrollHeight
  }, [envios])

  const idDoLead = detalhe?.card.id
  useEffect(() => {
    // rascunho não vaza de uma conversa para outra
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setTexto("")
  }, [idDoLead])

  const barraVoltar = (
    <Button variant="ghost" size="icon-sm" className="lg:hidden" aria-label="Voltar para a lista" onClick={onVoltar}>
      <ArrowLeft aria-hidden />
    </Button>
  )

  if (status === "erro") {
    return (
      <TelaCheiaMovel
        aria-label="Conversa"
        cabecalho={barraVoltar}
        classeCabecalho="p-2 lg:p-0 lg:pb-2"
        classeCorpo="flex flex-col p-3 lg:p-0"
        className={cn("min-h-0 flex-col", className)}
      >
        <EmptyState
          title="Não foi possível abrir a conversa"
          description="O cliente pode não existir mais ou o servidor caiu."
          action={
            <Button variant="outline" size="sm" onClick={onRecarregar}>
              Tentar de novo
            </Button>
          }
        />
      </TelaCheiaMovel>
    )
  }

  if (!detalhe) {
    return (
      <TelaCheiaMovel
        aria-label="Conversa"
        cabecalho={barraVoltar}
        classeCabecalho="p-2 lg:p-0 lg:pb-2"
        classeCorpo="p-3 lg:p-0"
        className={cn("min-h-0 flex-col", className)}
      >
        <div role="status" aria-label="Carregando conversa" className="flex flex-col gap-2">
          <Skeleton className="h-10 w-1/2" />
          <Skeleton className="h-16 w-3/4" />
          <Skeleton className="ml-auto h-16 w-3/4" />
        </div>
      </TelaCheiaMovel>
    )
  }

  const { card } = detalhe
  const contato = contatoDoLead(card)
  const dono = interpretarDono(card.dono)
  const habilitado = podeResponder(card.dono, vendedorAtualId)
  const assumivel = podeAssumir(card.dono)
  // a conversa de teste (a mesma regra do servidor, que a deixa fora da Lista e do Quadro) é só para ler
  const simulador = card.canal === "webchat"
  const vazio = texto.trim() === ""

  async function enviar() {
    const limpo = texto.trim()
    if (!limpo || enviando || !habilitado) return
    setEnviando(true)
    try {
      if (await onEnviar(limpo)) {
        setTexto("")
        setEnvios((n) => n + 1)
      }
    } finally {
      setEnviando(false)
    }
  }

  function aoTeclar(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault()
      void enviar()
    }
  }

  const cabecalho = (
    <>
      {barraVoltar}
      <div className="min-w-0 flex-1">
        <h2 className="truncate text-sm font-semibold text-foreground">{contato.titulo}</h2>
        {/* quebra em duas linhas quando não cabe: a data não pode sumir no corte do texto */}
        <p className="flex flex-wrap gap-x-2 text-xs text-muted-foreground">
          <span className="truncate">{contato.detalhe}</span>
          <span>{formatarInicio(card.criado_em, agora, true)}</span>
        </p>
      </div>
      {/* no celular a situação já está no rodapé: o selo só ocuparia o lugar do nome */}
      <DonoBadge dono={dono.tipo} className="max-lg:hidden" />
      <Button variant="outline" size="sm" className="xl:hidden" onClick={onVerFicha}>
        Ver ficha
      </Button>
    </>
  )

  const rodape = simulador ? (
    <>
      <p className="flex items-center gap-1.5 text-sm font-medium text-foreground">
        <FlaskConical aria-hidden className="size-4 shrink-0 text-muted-foreground" />
        Conversa do Simulador
      </p>
      <p className="text-xs text-muted-foreground">Conversa de teste, só para leitura.</p>
    </>
  ) : (
    <>
      <div className="flex items-center justify-between gap-2">
        <p className="flex min-w-0 items-center gap-1.5 text-sm font-medium text-foreground">
          <UserRound aria-hidden className="size-4 shrink-0 text-muted-foreground" />
          <span className="truncate">{situacao(detalhe, vendedorAtualId)}</span>
        </p>
        {!podeAgir ? null : assumivel ? (
          <Button size="sm" disabled={ocupado} onClick={onAssumir}>
            Assumir conversa
          </Button>
        ) : habilitado ? (
          <Button size="sm" variant="outline" disabled={ocupado} onClick={onDevolver}>
            Devolver para a IA
          </Button>
        ) : null}
      </div>
      {podeAgir ? (
        <div className="flex items-end gap-2">
          <Textarea
            aria-label="Resposta ao cliente"
            placeholder={habilitado ? "Escreva a resposta ao cliente" : "Assuma a conversa para responder"}
            value={texto}
            disabled={!habilitado}
            onChange={(e) => setTexto(e.target.value)}
            onKeyDown={aoTeclar}
            rows={2}
          />
          <Button disabled={!habilitado || vazio || enviando} onClick={() => void enviar()}>
            <Send aria-hidden data-icon="inline-start" />
            Enviar
          </Button>
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">Só leitura: quem atende e responde é a loja.</p>
      )}
    </>
  )

  return (
    <TelaCheiaMovel
      aria-label="Conversa"
      cabecalho={cabecalho}
      rodape={rodape}
      corpoRef={lista}
      classeCabecalho="flex items-center gap-2 border-b border-border px-3 py-2"
      classeCorpo="flex flex-col gap-2 p-3"
      classeRodape="flex flex-col gap-2 border-t border-border p-3"
      className={cn("min-h-0 flex-col bg-card max-lg:rounded-none max-lg:border-0 lg:rounded-lg lg:border lg:border-border", className)}
    >
      {detalhe.mensagens.length === 0 ? (
        <EmptyState title="Sem mensagens" description="Quando o cliente escrever, a conversa aparece aqui." />
      ) : (
        detalhe.mensagens.map((m) => (
          <div
            key={m.id}
            ref={m.id === mensagemApontada ? apontada : undefined}
            className="flex min-w-0 flex-col gap-1"
          >
            <MessageBubble
              destaque={m.id === mensagemApontada ? "Mensagem apontada" : undefined}
              lado={m.autor === "cliente" ? "cliente" : "atendente"}
              tipo={m.tipo}
              texto={m.texto}
              midiaUrl={m.midia_url}
              transcricao={m.transcricao}
              horario={m.criada_em}
              autor={autorDoBalao(m)}
              origem={m.autor === "ia" ? "ia" : m.autor === "vendedor" ? "pessoa" : undefined}
              erro={semCanal.has(m.id) ? "Salva no painel; o canal ainda não envia." : undefined}
            />
            {m.autor === "ia" && lojaId ? (
              <ApontamentosDaMensagem controle={apontamentos} mensagemId={m.id} texto={m.texto} alinhar="direita" />
            ) : null}
          </div>
        ))
      )}
    </TelaCheiaMovel>
  )
}
