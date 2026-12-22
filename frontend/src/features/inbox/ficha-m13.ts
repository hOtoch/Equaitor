/**
 * Apresentação dos campos do M13 do detalhe do lead (cliente, orçamento, retirada, recontato e
 * indicações) e dos fatos que o cliente contou sobre si (075). Só formata o que o backend já calculou; campo ausente = seção ausente.
 */
import type { DetalheLead } from "@/lib/api"

import { formatarMoeda } from "./ficha"

const REGISTROS: Record<string, string> = {
  formal: "formal",
  neutro: "neutro",
  informal: "informal",
  giria: "gíria",
}

const PERFIS: Record<string, string> = {
  direto: "direto",
  comunicativo: "comunicativo",
  cauteloso: "cauteloso",
  detalhista: "detalhista",
}

const MOTIVOS_RETORNO: Record<string, string> = {
  compra_futura: "Compra futura",
  pediu_para_falar_depois: "Pediu para falar depois",
  decisor_ausente: "Decisor ausente",
}

const DECISORES: Record<string, string> = {
  sim: "Sim, ele decide",
  nao: "Não, outra pessoa decide",
}

const TIPOS_FATO: Record<string, string> = {
  para_quem: "Para quem",
  motivo: "Motivo",
  ocasiao: "Ocasião",
  preferencia: "Preferência",
}

function vazio(valor: string | null | undefined): string | null {
  const t = valor?.trim()
  return t ? t : null
}

export function formatarDataIso(iso: string | null | undefined): string | null {
  const m = iso?.match(/^(\d{4})-(\d{2})-(\d{2})/)
  return m ? `${m[3]}/${m[2]}/${m[1]}` : null
}

/** `11988887777` -> `(11) 98888-7777`; formato desconhecido volta como veio. */
export function formatarTelefone(telefone: string): string {
  const d = telefone.replace(/\D/g, "")
  if (d.length === 11) return `(${d.slice(0, 2)}) ${d.slice(2, 7)}-${d.slice(7)}`
  if (d.length === 10) return `(${d.slice(0, 2)}) ${d.slice(2, 6)}-${d.slice(6)}`
  return telefone
}

export type PerfilDoCliente = { badges: string[]; tratamento: string | null }

/** Tom (registro), perfil e tratamento; null quando nada disso foi identificado. */
export function descreverPerfilCliente(d: DetalheLead): PerfilDoCliente | null {
  const badges: string[] = []
  const registro = d.registro_cliente ? REGISTROS[d.registro_cliente] : undefined
  if (registro) badges.push(`Tom ${registro}`)
  const perfil = d.perfil_cliente ? PERFIS[d.perfil_cliente] : undefined
  if (perfil) badges.push(`Perfil ${perfil}`)
  const tratamento = vazio(d.tratamento)
  return badges.length || tratamento ? { badges, tratamento } : null
}

export type OrcamentoEUso = { orcamento: string | null; uso: string | null }

export function descreverOrcamentoEUso(d: DetalheLead): OrcamentoEUso | null {
  const orcamento = formatarMoeda(d.orcamento_max)
  const uso = vazio(d.uso)
  return orcamento || uso ? { orcamento, uso } : null
}

export type EntregaDescrita = { titulo: string; quando: string; endereco: string | null }

export function descreverEntrega(d: DetalheLead): EntregaDescrita | null {
  const r = d.retirada
  if (!r) return null
  const motoboy = r.modo === "motoboy"
  return {
    titulo: motoboy ? "Entrega por motoboy" : "Retirada na loja",
    quando: vazio(r.quando) ?? "Dia e horário a combinar com o vendedor",
    endereco: motoboy ? vazio(r.endereco) : null,
  }
}

export type RecontatoDescrito = {
  data: string | null
  /** A data veio da data prevista da compra, não de um combinado com o cliente. */
  derivada: boolean
  motivo: string | null
  decisor: string | null
}

export function descreverRecontato(d: DetalheLead): RecontatoDescrito | null {
  const data = formatarDataIso(d.recontato_em ?? d.data_retorno)
  const motivo = d.motivo_retorno ? (MOTIVOS_RETORNO[d.motivo_retorno] ?? null) : null
  const decisor = d.decisor ? (DECISORES[d.decisor] ?? null) : null
  if (!data && !motivo && !decisor) return null
  return { data, derivada: !d.data_retorno && data !== null, motivo, decisor }
}

export type IndicacaoDescrita = { nome: string; telefone: string | null }

export function descreverIndicacoes(d: DetalheLead): IndicacaoDescrita[] {
  return (d.indicacoes ?? []).map((i) => ({
    nome: vazio(i.nome) ?? "Sem nome",
    telefone: vazio(i.telefone) ? formatarTelefone(i.telefone) : null,
  }))
}

export type FatoDescrito = { rotulo: string | null; texto: string }

/** O que o cliente contou sobre si; tipo desconhecido fica sem rótulo. */
export function descreverFatos(d: DetalheLead): FatoDescrito[] {
  return (d.fatos_cliente ?? []).map((f) => ({ rotulo: TIPOS_FATO[f.tipo] ?? null, texto: f.texto }))
}
