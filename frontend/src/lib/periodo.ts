/**
 * Período de Conversas (spec 081): filtra pelo dia em que a conversa começou, sempre no dia de Brasília,
 * qualquer que seja o fuso do navegador. Regras puras, só de apresentação.
 */

export type Periodo =
  | { tipo: "todas" }
  | { tipo: "hoje" }
  | { tipo: "7d" }
  | { tipo: "30d" }
  | { tipo: "datas"; de: string | null; ate: string | null } // AAAA-MM-DD

export const TODAS: Periodo = { tipo: "todas" }

const FUSO = "America/Sao_Paulo"
const DIA = new Intl.DateTimeFormat("en-CA", { timeZone: FUSO, year: "numeric", month: "2-digit", day: "2-digit" })
const HORA = new Intl.DateTimeFormat("pt-BR", { timeZone: FUSO, hour: "2-digit", minute: "2-digit", hourCycle: "h23" })

/** "AAAA-MM-DD" do instante em Brasília. */
export function diaDeBrasilia(iso: string): string {
  return DIA.format(new Date(iso))
}

/** "AAAA-MM-DD" que existe no calendário. */
export function ehDia(texto: string): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(texto)) return false
  const data = new Date(`${texto}T00:00:00Z`)
  return !Number.isNaN(data.getTime()) && data.toISOString().startsWith(texto)
}

function diasAntes(dia: string, quantos: number): string {
  const data = new Date(`${dia}T00:00:00Z`)
  data.setUTCDate(data.getUTCDate() - quantos)
  return data.toISOString().slice(0, 10)
}

/** Primeiro e último dia do período (`null` = lado aberto). */
function limites(periodo: Periodo, agora: Date): { de: string | null; ate: string | null } {
  if (periodo.tipo === "todas") return { de: null, ate: null }
  if (periodo.tipo === "datas") return periodo
  const hoje = DIA.format(agora)
  // hoje conta: 7 dias são hoje e os 6 anteriores
  const antes = { hoje: 0, "7d": 6, "30d": 29 }[periodo.tipo]
  return { de: diasAntes(hoje, antes), ate: hoje }
}

export function noPeriodo(iso: string, periodo: Periodo, agora: Date): boolean {
  const { de, ate } = limites(periodo, agora)
  const dia = diaDeBrasilia(iso)
  return (de === null || dia >= de) && (ate === null || dia <= ate)
}

/** Lê `?periodo=&de=&ate=`. Qualquer valor inválido (inclusive "de" depois de "até") vale como "todas". */
export function lerPeriodo(params: URLSearchParams): Periodo {
  const tipo = params.get("periodo")
  if (tipo === "hoje" || tipo === "7d" || tipo === "30d") return { tipo }
  if (tipo !== "datas") return TODAS
  const de = params.get("de") || null
  const ate = params.get("ate") || null
  if ((de && !ehDia(de)) || (ate && !ehDia(ate)) || (de && ate && de > ate)) return TODAS
  return { tipo, de, ate }
}

/** "Início 01/12" (com o ano só quando não é o atual) e, com `comHora`, " às 14:05". */
export function formatarInicio(iso: string, agora: Date, comHora = false): string {
  const [ano, mes, dia] = diaDeBrasilia(iso).split("-")
  const data = ano === DIA.format(agora).slice(0, 4) ? `${dia}/${mes}` : `${dia}/${mes}/${ano}`
  return comHora ? `Início ${data} às ${HORA.format(new Date(iso))}` : `Início ${data}`
}
