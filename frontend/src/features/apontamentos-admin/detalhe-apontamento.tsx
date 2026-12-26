import { MessagesSquare } from "lucide-react"
import { useRouter } from "next/navigation"
import { useState, type ReactNode } from "react"

import { Badge } from "@/components/ui/badge"
import { BlocoLeitura } from "@/components/ui/bloco-leitura"
import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Textarea } from "@/components/ui/textarea"
import { toast } from "@/components/ui/toast"
import { enderecoConversas } from "@/lib/endereco-conversas"
import { useSessao } from "@/lib/sessao"

import {
  AVISO_LIMITE,
  formatarData,
  LIMITE_REGRAS,
  ROTULO_SITUACAO,
  TAMANHO_MAX_NOTA,
  TAMANHO_MAX_REGRA,
} from "./formatar"
import { decidir, useRegras, type Decisao, type ItemFila } from "./use-apontamentos-admin"

function Bloco({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-2">
      <h3 className="font-heading text-sm font-semibold">{titulo}</h3>
      {children}
    </section>
  )
}

function Formulario({ item, aoDecidir, aoAtualizar }: { item: ItemFila; aoDecidir: () => void; aoAtualizar: () => void }) {
  const [nota, setNota] = useState("")
  const [regra, setRegra] = useState("")
  const [enviando, setEnviando] = useState(false)
  const [erro, setErro] = useState<string | null>(null)
  const regras = useRegras(item.loja_id)
  const total = regras.dados?.length ?? null

  async function enviar(situacao: Decisao["situacao"]) {
    setEnviando(true)
    setErro(null)
    const r = await decidir(item.id, { situacao, nota, regra })
    setEnviando(false)
    if (r.ok) {
      toast.sucesso("Decisão gravada")
      aoDecidir()
      return
    }
    setErro(r.erro)
    // já decidido por outra pessoa: a fila de trás sai do estado velho e a gaveta fica com o aviso
    if (r.travado) aoAtualizar()
  }

  return (
    <div className="flex flex-col gap-4">
      <Campo label="Nota para a loja" dica="A loja vê esta nota na lista dela.">
        {(c) => (
          <Textarea {...c} value={nota} maxLength={TAMANHO_MAX_NOTA} rows={3} onChange={(e) => setNota(e.target.value)} />
        )}
      </Campo>
      <Campo label="Regra da loja (opcional)" dica={`${regra.length} de ${TAMANHO_MAX_REGRA} caracteres`}>
        {(c) => (
          <Textarea {...c} value={regra} maxLength={TAMANHO_MAX_REGRA} rows={3} onChange={(e) => setRegra(e.target.value)} />
        )}
      </Campo>
      <p className="text-xs text-muted-foreground">
        {total === null
          ? `Cada loja pode ter até ${LIMITE_REGRAS} regras.`
          : `${total} de ${LIMITE_REGRAS} regras na loja`}
      </p>
      {total !== null && total >= LIMITE_REGRAS ? <p className="text-xs text-muted-foreground">{AVISO_LIMITE}</p> : null}
      {erro ? (
        <p role="alert" className="text-sm text-danger">
          {erro}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button disabled={enviando} onClick={() => void enviar("virou_regra")}>
          Vira regra
        </Button>
        <Button variant="outline" disabled={enviando} onClick={() => void enviar("nao_e_erro")}>
          Não é erro
        </Button>
        <Button variant="outline" disabled={enviando} onClick={() => void enviar("resolvido")}>
          Já resolvido
        </Button>
      </div>
    </div>
  )
}

/** Entra na loja do erro (como a tela Lojas) e abre a conversa na mensagem apontada; o admin só lê. */
function VerConversa({ item }: { item: ItemFila }) {
  const { escolherLoja } = useSessao()
  const router = useRouter()
  const { loja_id, lead_id, mensagem_id } = item
  if (!lead_id) return <p className="text-sm text-muted-foreground">Conversa apagada</p>
  return (
    <Button
      variant="outline"
      className="self-start"
      onClick={() => {
        escolherLoja(loja_id)
        router.push(enderecoConversas({ lead: lead_id, mensagem: mensagem_id }))
      }}
    >
      <MessagesSquare aria-hidden data-icon="inline-start" />
      Ver conversa
    </Button>
  )
}

/**
 * Gaveta de um apontamento: o texto original da IA, a correção da loja e o motivo (já anonimizados).
 * Pendente: formulário de decisão (nota e regra opcional). Decidido: só leitura, com a nota da equipe.
 */
export function DetalheApontamento({
  item,
  aoFechar,
  aoDecidir,
  aoAtualizar,
}: {
  item: ItemFila | null
  aoFechar: () => void
  /** Decisão gravada: quem chama fecha a gaveta e recarrega a fila. */
  aoDecidir: () => void
  /** Só recarrega a fila (a gaveta continua aberta). */
  aoAtualizar: () => void
}) {
  return (
    <Sheet open={item !== null} onOpenChange={(aberto) => (aberto ? undefined : aoFechar())}>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-xl">
        <SheetHeader>
          <SheetTitle>Erro apontado</SheetTitle>
          <SheetDescription>{item ? `${formatarData(item.criado_em)} · ${item.loja_nome}` : ""}</SheetDescription>
        </SheetHeader>
        {item ? (
          <div className="flex flex-col gap-5 p-4 pt-0">
            <VerConversa item={item} />
            <BlocoLeitura titulo="O que a IA disse">{item.texto_original}</BlocoLeitura>
            <Bloco titulo="Como a loja corrige">
              <p className="rounded-lg bg-muted px-3 py-2 text-sm whitespace-pre-wrap">{item.correcao}</p>
            </Bloco>
            {item.motivo ? (
              <Bloco titulo="Motivo">
                <p className="text-sm whitespace-pre-wrap">{item.motivo}</p>
              </Bloco>
            ) : null}
            {item.situacao === "pendente" ? (
              <Formulario key={item.id} item={item} aoDecidir={aoDecidir} aoAtualizar={aoAtualizar} />
            ) : (
              <Bloco titulo="Decisão da equipe">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant="secondary">{ROTULO_SITUACAO[item.situacao]}</Badge>
                  {item.decidido_em ? (
                    <span className="text-xs text-muted-foreground">{formatarData(item.decidido_em)}</span>
                  ) : null}
                </div>
                {item.nota_equipe ? (
                  <p className="text-sm whitespace-pre-wrap">{item.nota_equipe}</p>
                ) : (
                  <p className="text-sm text-muted-foreground">Sem nota.</p>
                )}
              </Bloco>
            )}
          </div>
        ) : null}
      </SheetContent>
    </Sheet>
  )
}
