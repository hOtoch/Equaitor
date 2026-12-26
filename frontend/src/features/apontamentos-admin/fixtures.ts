import type { components } from "@/lib/api/schema"

type Schemas = components["schemas"]
export type ItemFila = Schemas["ApontamentoDaFilaSchema"]
export type PaginaFila = Schemas["PaginaFilaSchema"]
export type Regra = Schemas["RegraEquipeSchema"]

export const LOJA_A = "00000000-0000-4000-8000-0000000000a1"
export const LOJA_B = "00000000-0000-4000-8000-0000000000b2"
export const APONTAMENTO_1 = "00000000-0000-4000-8000-000000000001"
export const APONTAMENTO_2 = "00000000-0000-4000-8000-000000000002"

export const LOJAS = [
  { id: LOJA_A, nome: "Loja Alfa" },
  { id: LOJA_B, nome: "Loja Beta" },
]

export function item(sobre: Partial<ItemFila> = {}): ItemFila {
  return {
    id: APONTAMENTO_1,
    loja_id: LOJA_A,
    loja_nome: "Loja Alfa",
    conversa_id: "00000000-0000-4000-8000-0000000000c1",
    lead_id: "00000000-0000-4000-8000-0000000000f1",
    mensagem_id: "00000000-0000-4000-8000-0000000000d1",
    origem: "conversa",
    texto_original: "Esse aparelho tem 2 anos de garantia.",
    correcao: "A garantia é de 90 dias.",
    motivo: "Prometeu garantia que a loja não dá.",
    situacao: "pendente",
    nota_equipe: null,
    decidido_em: null,
    criado_em: "2026-12-10T14:00:00Z",
    ...sobre,
  }
}

export function pagina(itens: ItemFila[] = [item()], sobre: Partial<PaginaFila> = {}): PaginaFila {
  return { itens, pagina: 1, por_pagina: 20, total: itens.length, ...sobre }
}

export function regra(sobre: Partial<Regra> = {}): Regra {
  return {
    id: "00000000-0000-4000-8000-0000000000e1",
    texto: "Nunca prometa garantia além de 90 dias.",
    apontamento_id: null,
    criado_em: "2026-12-10T14:00:00Z",
    atualizado_em: "2026-12-10T14:00:00Z",
    ...sobre,
  }
}

/** `n` regras distintas (para o limite de 30). */
export function regras(n: number): Regra[] {
  return Array.from({ length: n }, (_, i) =>
    regra({ id: `00000000-0000-4000-8000-${String(i + 1).padStart(12, "0")}`, texto: `Regra número ${i + 1}.` }),
  )
}
