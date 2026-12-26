import type { Periodo } from "./periodo"

type Endereco = {
  visao?: "quadro" | "lista"
  /** Conversa aberta (implica a Lista). */
  lead?: string | null
  /** Mensagem a destacar; só vale com `lead`. */
  mensagem?: string | null
  periodo?: Periodo
}

/** `/conversas?visao=&periodo=&de=&ate=&lead=&mensagem=`, só com o que foi informado. */
export function enderecoConversas({ visao, lead, mensagem, periodo }: Endereco): string {
  const params = new URLSearchParams()
  if (visao) params.set("visao", visao)
  if (periodo && periodo.tipo !== "todas") {
    params.set("periodo", periodo.tipo)
    if (periodo.tipo === "datas") {
      if (periodo.de) params.set("de", periodo.de)
      if (periodo.ate) params.set("ate", periodo.ate)
    }
  }
  if (lead) {
    params.set("lead", lead)
    if (mensagem) params.set("mensagem", mensagem)
  }
  const consulta = params.toString()
  return consulta ? `/conversas?${consulta}` : "/conversas"
}
