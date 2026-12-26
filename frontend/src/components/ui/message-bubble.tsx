import { Flag } from "lucide-react"
import { Fragment, type ReactNode } from "react"

import { SimboloEquador } from "@/components/ui/marca"
import { cn } from "@/lib/utils"

export type LadoMensagem = "cliente" | "atendente"
export type OrigemMensagem = "ia" | "pessoa"
export type TipoMensagemBalao = "texto" | "imagem" | "audio"

type Props = {
  /** Quem escreveu a mensagem. */
  lado: LadoMensagem
  tipo: TipoMensagemBalao
  texto?: string | null
  midiaUrl?: string | null
  /** Texto falado no áudio (STT), mostrado abaixo do player. */
  transcricao?: string | null
  horario?: Date | string | null
  /** Nome exibido acima do conteúdo (ex.: "IA", "Carla"). */
  autor?: string
  /** Quem produziu a mensagem; com `"ia"` o balão leva o símbolo do equador em gradiente. */
  origem?: OrigemMensagem
  /** Mensagem de falha exibida abaixo do conteúdo (cor `danger`). */
  erro?: string
  /** Por que este balão está destacado (ex.: "Mensagem apontada"): escrito acima dele, com um anel em volta. */
  destaque?: string
  /**
   * Quem está olhando a conversa: as mensagens dele ficam à direita. Padrão `atendente`
   * (inbox do painel); o simulador de cliente usa `cliente`.
   */
  perspectiva?: LadoMensagem
  className?: string
}

const FORMATO_HORA = new Intl.DateTimeFormat("pt-BR", { hour: "2-digit", minute: "2-digit" })

function formatarHorario(horario: Date | string): string | null {
  const data = typeof horario === "string" ? new Date(horario) : horario
  return Number.isNaN(data.getTime()) ? null : FORMATO_HORA.format(data)
}

/**
 * Negrito do WhatsApp: `*texto*`, com o par colado no texto (sem espaço por dentro) e separado das
 * palavras vizinhas. Sem par, os asteriscos ficam como estão. É montado em elementos React (nunca
 * HTML), então nada do que o cliente escreve vira marcação.
 */
const DESTAQUE = /(^|[\s(["'“‘])\*([^\s*](?:[^*\n]*[^\s*])?)\*(?=$|[\s.,;:!?)\]"'”’])/g

export function comDestaques(texto: string): ReactNode[] {
  const partes: ReactNode[] = []
  let fim = 0
  for (const achado of texto.matchAll(DESTAQUE)) {
    const [inteiro, antes, destaque] = achado
    const inicio = achado.index ?? 0
    partes.push(texto.slice(fim, inicio) + antes)
    partes.push(<strong key={inicio}>{destaque}</strong>)
    fim = inicio + inteiro.length
  }
  partes.push(texto.slice(fim))
  return partes.map((parte, i) => <Fragment key={i}>{parte}</Fragment>)
}

/** Balão de mensagem de conversa: texto, imagem ou áudio, com horário e lado. */
export function MessageBubble({
  lado,
  tipo,
  texto,
  midiaUrl,
  transcricao,
  horario,
  autor,
  origem,
  erro,
  destaque,
  perspectiva = "atendente",
  className,
}: Props) {
  const propria = lado === perspectiva
  const hora = horario ? formatarHorario(horario) : null

  return (
    <div
      data-slot="message-bubble"
      data-testid="balao"
      data-alinhamento={propria ? "direita" : "esquerda"}
      data-destaque={destaque ? true : undefined}
      className={cn("flex w-full min-w-0", propria ? "justify-end" : "justify-start", className)}
    >
      <div className={cn("flex max-w-[85%] min-w-0 flex-col gap-1", propria ? "items-end" : "items-start")}>
      {destaque ? (
        // o texto avisa quem não vê o anel (leitor de tela, daltonismo)
        <span className="flex items-center gap-1 text-xs font-medium text-foreground">
          <Flag aria-hidden className="size-3.5 text-warning" />
          {destaque}
        </span>
      ) : null}
      <div
        className={cn(
          "flex min-w-0 flex-col gap-1 rounded-lg px-3 py-2 text-sm",
          propria
            ? "rounded-br-sm bg-primary text-primary-foreground"
            : "rounded-bl-sm bg-muted text-foreground",
          destaque && "ring-2 ring-warning",
        )}
      >
        {autor || origem === "ia" ? (
          <span className="flex items-center gap-1 text-xs font-medium">
            {origem === "ia" ? (
              <span className="inline-flex shrink-0 items-center justify-center rounded-full bg-card p-0.5">
                <SimboloEquador tamanho="xs" tom="marca" />
              </span>
            ) : null}
            {autor ? (
              <span className="opacity-80">{autor}</span>
            ) : (
              <span className="sr-only">IA</span>
            )}
          </span>
        ) : null}
        {tipo === "imagem" && midiaUrl ? (
          // eslint-disable-next-line @next/next/no-img-element -- mídia vem da API, sem otimização do Next
          <img
            src={midiaUrl}
            alt="Imagem enviada"
            className="max-h-72 w-full rounded-md object-cover"
          />
        ) : null}
        {tipo === "audio" && midiaUrl ? (
          <audio controls src={midiaUrl} className="h-10 w-full max-w-64" />
        ) : null}
        {tipo === "audio" && transcricao ? (
          <p data-testid="transcricao" className="text-xs break-words whitespace-pre-wrap opacity-90">
            <span className="font-medium">Transcrição: </span>
            {transcricao}
          </p>
        ) : null}
        {texto ? <p className="break-words whitespace-pre-wrap">{comDestaques(texto)}</p> : null}
        {hora ? <span className="self-end text-xs opacity-70">{hora}</span> : null}
      </div>
      {erro ? <span className="text-xs font-medium text-danger">{erro}</span> : null}
      </div>
    </div>
  )
}
