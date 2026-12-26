"use client"

import { RotateCcw } from "lucide-react"
import { useState } from "react"

import { AjudaCampo } from "@/components/ui/ajuda-campo"
import { Button } from "@/components/ui/button"
import { SimboloEquador } from "@/components/ui/marca"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Badge, EtapaBadge } from "@/components/ui/badge"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import type { DetalheLead } from "@/lib/api"
import { contatoDoLead } from "@/lib/lead"
import { usePodeAgir, usePodeResetar } from "@/lib/sessao"

import { descreverFicha, descreverProposta } from "./ficha"
import {
  descreverEntrega,
  descreverFatos,
  descreverIndicacoes,
  descreverOrcamentoEUso,
  descreverPerfilCliente,
  descreverRecontato,
} from "./ficha-m13"
import { VerRastro } from "./rastro"
import type { Cliente } from "./use-inbox"
import { rotulosDasPendencias } from "./pendencias"
import { montarResumoHandoff } from "./resumo-handoff"
import { interpretarDono } from "./regras"

function Linha({ rotulo, valor }: { rotulo: string; valor: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-muted-foreground">{rotulo}</dt>
      <dd className="text-sm text-foreground">{valor}</dd>
    </div>
  )
}

function ResumoHandoff({ detalhe }: { detalhe: DetalheLead }) {
  const r = montarResumoHandoff(detalhe)
  const semTroca = detalhe.resumo_handoff?.troca_status === "sem_troca" && !detalhe.resumo_handoff.troca
  return (
    <section aria-label="Resumo do handoff">
      <Card size="sm">
        <CardHeader>
          <CardTitle className="flex items-center gap-1.5">
            <SimboloEquador tamanho="xs" tom="marca" />
            Resumo do handoff
          </CardTitle>
          <CardDescription>Preparado pela IA</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-3">
          <dl className="flex flex-col gap-2">
            <Linha rotulo="Quer" valor={r.aparelho} />
            <Linha rotulo="Troca" valor={semTroca ? "Sem troca" : r.troca} />
            <Linha rotulo="Paga" valor={r.proposta ?? r.pagamento} />
          </dl>
          <div className="flex flex-col gap-0.5 rounded-md bg-muted px-3 py-2">
            <h4 className="text-xs text-muted-foreground">Próximo passo</h4>
            <p className="text-sm font-medium text-foreground">{r.proximoPasso || r.motivo}</p>
          </div>
          <details className="group text-sm">
            <summary className="w-fit cursor-pointer rounded-sm text-xs text-muted-foreground underline-offset-4 outline-none hover:text-foreground hover:underline focus-visible:ring-3 focus-visible:ring-ring/50">
              Ver detalhes
            </summary>
            <div className="mt-3 flex flex-col gap-3">
              <div className="flex flex-col gap-1">
                <h4 className="text-xs text-muted-foreground">Motivo</h4>
                <p className="text-sm text-foreground">{r.motivo}</p>
              </div>
              {r.observacoes ? (
                <div className="flex flex-col gap-1">
                  <h4 className="text-xs text-muted-foreground">Observações da IA</h4>
                  <p className="text-sm text-foreground">{r.observacoes}</p>
                </div>
              ) : null}
              {r.valores || r.dataPrevista ? (
                <dl className="flex flex-col gap-2">
                  {r.valores ? <Linha rotulo="Valores" valor={r.valores} /> : null}
                  {r.dataPrevista ? <Linha rotulo="Data prevista" valor={r.dataPrevista} /> : null}
                </dl>
              ) : null}
              {r.acordo?.length ? (
                <dl role="group" aria-label="Acordo fechado" className="flex flex-col gap-2">
                  <h4 className="text-xs font-medium text-foreground">Acordo fechado</h4>
                  {r.acordo.map((l) => (
                    <Linha key={l.rotulo} rotulo={l.rotulo} valor={l.valor} />
                  ))}
                </dl>
              ) : null}
              {r.pendencias.length > 1 ? (
                <div className="flex flex-col gap-1">
                  <h4 className="text-xs text-muted-foreground">Pendências</h4>
                  <ul className="flex flex-col gap-1">
                    {r.pendencias.slice(1).map((p) => (
                      <li key={p} className="text-sm text-foreground">
                        {p}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
              {r.ultimasMensagens.length ? (
                <div className="flex flex-col gap-1">
                  <h4 className="text-xs text-muted-foreground">Últimas mensagens</h4>
                  <ul className="flex flex-col gap-1">
                    {r.ultimasMensagens.map((m, i) => (
                      <li key={i} className="text-xs text-foreground">
                        <span className="font-medium">{m.autor}:</span> {m.texto}
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>
          </details>
        </CardContent>
      </Card>
    </section>
  )
}

/** Seções do M13 e da 075: cada uma só aparece quando o lead tem o dado. */
function SecoesM13({ detalhe }: { detalhe: DetalheLead }) {
  const orcamento = descreverOrcamentoEUso(detalhe)
  const entrega = descreverEntrega(detalhe)
  const recontato = descreverRecontato(detalhe)
  const indicacoes = descreverIndicacoes(detalhe)
  const fatos = descreverFatos(detalhe)
  return (
    <>
      {fatos.length ? (
        <section aria-label="Sobre o cliente">
          <Card size="sm">
            <CardHeader>
              <CardTitle>Sobre o cliente</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="flex flex-col gap-2">
                {fatos.map((f, n) => (
                  <li key={n} className="text-sm text-foreground">
                    {f.rotulo ? <span className="text-muted-foreground">{f.rotulo}: </span> : null}
                    {f.texto}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </section>
      ) : null}

      {orcamento ? (
        <section aria-label="Orçamento e uso">
          <Card size="sm">
            <CardHeader>
              <CardTitle>Orçamento e uso</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="flex flex-col gap-2">
                {orcamento.orcamento ? <Linha rotulo="Orçamento" valor={orcamento.orcamento} /> : null}
                {orcamento.uso ? <Linha rotulo="Uso" valor={orcamento.uso} /> : null}
              </dl>
            </CardContent>
          </Card>
        </section>
      ) : null}

      {entrega ? (
        <section aria-label="Entrega ou retirada">
          <Card size="sm">
            <CardHeader>
              <CardTitle>{entrega.titulo}</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="flex flex-col gap-2">
                <Linha rotulo="Quando" valor={entrega.quando} />
                {entrega.endereco ? <Linha rotulo="Endereço da entrega" valor={entrega.endereco} /> : null}
              </dl>
            </CardContent>
          </Card>
        </section>
      ) : null}

      {recontato ? (
        <section aria-label="Recontato">
          <Card size="sm">
            <CardHeader>
              <CardTitle>Recontato</CardTitle>
            </CardHeader>
            <CardContent>
              <dl className="flex flex-col gap-2">
                {recontato.data ? <Linha rotulo="Data" valor={recontato.data} /> : null}
                {recontato.derivada ? (
                  <p className="text-xs text-muted-foreground">Data prevista pela data da compra.</p>
                ) : null}
                {recontato.motivo ? <Linha rotulo="Motivo" valor={recontato.motivo} /> : null}
                {recontato.decisor ? <Linha rotulo="Decide a compra?" valor={recontato.decisor} /> : null}
              </dl>
            </CardContent>
          </Card>
        </section>
      ) : null}

      {indicacoes.length ? (
        <section aria-label="Indicações">
          <Card size="sm">
            <CardHeader>
              <CardTitle>Indicações</CardTitle>
            </CardHeader>
            <CardContent>
              <ul className="flex flex-col gap-2">
                {indicacoes.map((i, n) => (
                  <li key={n} className="flex flex-col gap-0.5">
                    <span className="text-sm text-foreground">{i.nome}</span>
                    {i.telefone ? <span className="font-mono text-xs text-muted-foreground">{i.telefone}</span> : null}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </section>
      ) : null}
    </>
  )
}

function ResetarConversa({ ocupado, onResetar }: { ocupado: boolean; onResetar: () => void }) {
  const [aberto, setAberto] = useState(false)
  return (
    <Card size="sm">
      <CardHeader>
        <CardTitle>Recomeçar do zero</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-2">
        <p className="text-xs text-muted-foreground">Apaga o histórico e a memória da IA.</p>
        <AjudaCampo rotulo="Recomeçar do zero">Útil para testar o atendimento de novo.</AjudaCampo>
        <Dialog open={aberto} onOpenChange={setAberto}>
          <DialogTrigger
            render={
              <Button variant="destructive" size="sm" disabled={ocupado}>
                <RotateCcw aria-hidden data-icon="inline-start" />
                Resetar conversa
              </Button>
            }
          />
          <DialogContent>
            <DialogHeader>
              <DialogTitle>Resetar esta conversa?</DialogTitle>
              <DialogDescription>Apaga mensagens, ficha e cliente, e não tem volta.</DialogDescription>
              <AjudaCampo rotulo="Depois de apagar">
                Se o cliente escrever de novo, a IA começa um atendimento do zero.
              </AjudaCampo>
            </DialogHeader>
            <DialogFooter>
              <DialogClose render={<Button variant="outline">Cancelar</Button>} />
              <Button
                variant="destructive"
                disabled={ocupado}
                onClick={() => {
                  setAberto(false)
                  onResetar()
                }}
              >
                Apagar conversa
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </CardContent>
    </Card>
  )
}

type PropsPainel = {
  detalhe: DetalheLead
  /** Sem `onResetar`, a opção de resetar não aparece. */
  onResetar?: () => void
  ocupado?: boolean
  /** Com `lojaId`, o painel oferece "Ver rastro" (sem ele, a opção não aparece). */
  lojaId?: string
  /** Troca o acesso à API (testes). */
  cliente?: Cliente
}

/**
 * Conteúdo do painel lateral: etapa, ficha, pendências, proposta, resumo do handoff e reset (a conversa do
 * Simulador não tem reset: é só leitura).
 */
export function PainelFicha({ detalhe, onResetar, ocupado = false, lojaId, cliente }: PropsPainel) {
  const podeAgir = usePodeAgir()
  const podeResetar = usePodeResetar()
  const ficha = descreverFicha(detalhe.ficha)
  const proposta = descreverProposta(detalhe.proposta)
  const pendencias = rotulosDasPendencias(detalhe.pendencias)
  const contato = contatoDoLead(detalhe.card)
  const perfilCliente = descreverPerfilCliente(detalhe)
  const mostrarResumo = detalhe.handoff_solicitado || interpretarDono(detalhe.card.dono).tipo === "vendedor"

  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-foreground">{contato.titulo}</p>
          <p className="truncate font-mono text-xs text-muted-foreground">{contato.detalhe}</p>
        </div>
        <EtapaBadge etapa={detalhe.card.etapa} />
      </div>

      {perfilCliente ? (
        <div role="group" aria-label="Perfil do cliente" className="flex flex-wrap items-center gap-1.5">
          {perfilCliente.badges.map((b) => (
            <Badge key={b} variant="secondary">
              {b}
            </Badge>
          ))}
          {perfilCliente.tratamento ? (
            <span className="text-xs text-muted-foreground">Tratamento: {perfilCliente.tratamento}</span>
          ) : null}
        </div>
      ) : null}

      {mostrarResumo ? <ResumoHandoff detalhe={detalhe} /> : null}

      <Card size="sm">
        <CardHeader>
          <CardTitle>Ficha</CardTitle>
        </CardHeader>
        <CardContent>
          <dl className="flex flex-col gap-2">
            <Linha rotulo="Aparelho desejado" valor={ficha.aparelho} />
            <Linha rotulo="Usado / troca" valor={ficha.troca} />
            <Linha rotulo="Data prevista" valor={ficha.dataPrevista} />
            <Linha rotulo="Forma de pagamento" valor={ficha.pagamento} />
          </dl>
        </CardContent>
      </Card>

      <Card size="sm">
        <CardHeader>
          <CardTitle>Pendências</CardTitle>
        </CardHeader>
        <CardContent>
          {pendencias.length ? (
            <ul className="flex list-disc flex-col gap-1 pl-4 text-sm text-foreground">
              {pendencias.map((p) => (
                <li key={p}>{p}</li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">Ficha completa: nada pendente.</p>
          )}
        </CardContent>
      </Card>

      {proposta ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle>Proposta</CardTitle>
          </CardHeader>
          <CardContent>
            <dl className="flex flex-col gap-2">
              <Linha rotulo="Aparelho" valor={proposta.precoAparelho} />
              {proposta.troca ? <Linha rotulo="Troca" valor={proposta.troca} /> : null}
              {proposta.desconto ? <Linha rotulo="Desconto" valor={proposta.desconto} /> : null}
              <Linha rotulo="Forma" valor={proposta.forma} />
              {proposta.parcela ? <Linha rotulo="Parcelas" valor={proposta.parcela} /> : null}
              <Linha rotulo="Total" valor={proposta.total} />
            </dl>
          </CardContent>
        </Card>
      ) : null}

      <SecoesM13 detalhe={detalhe} />

      {lojaId ? (
        <Card size="sm">
          <CardHeader>
            <CardTitle>Rastro da IA</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col items-start gap-2">
            <p className="text-xs text-muted-foreground">
              Veja o que a IA recebeu, decidiu e respondeu em cada rodada.
            </p>
            <VerRastro lojaId={lojaId} leadId={detalhe.card.id} cliente={cliente} />
          </CardContent>
        </Card>
      ) : null}

      {onResetar && podeAgir && podeResetar && detalhe.card.canal !== "webchat" ? <ResetarConversa ocupado={ocupado} onResetar={onResetar} /> : null}
    </div>
  )
}
