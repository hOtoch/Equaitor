import { describe, expect, it } from "vitest"

import { enderecoConversas } from "./endereco-conversas"
import { lerPeriodo, type Periodo } from "./periodo"

describe("enderecoConversas", () => {
  it("sem nada é /conversas", () => {
    expect(enderecoConversas({})).toBe("/conversas")
    expect(enderecoConversas({ periodo: { tipo: "todas" } })).toBe("/conversas")
  })

  it("mantém os links atuais de visão e de conversa", () => {
    expect(enderecoConversas({ visao: "lista" })).toBe("/conversas?visao=lista")
    expect(enderecoConversas({ visao: "quadro" })).toBe("/conversas?visao=quadro")
    expect(enderecoConversas({ lead: "X" })).toBe("/conversas?lead=X")
  })

  it("leva o período junto da visão ou da conversa", () => {
    expect(enderecoConversas({ visao: "quadro", periodo: { tipo: "7d" } })).toBe("/conversas?visao=quadro&periodo=7d")
    expect(enderecoConversas({ lead: "X", periodo: { tipo: "hoje" } })).toBe("/conversas?periodo=hoje&lead=X")
    expect(enderecoConversas({ visao: "lista", periodo: { tipo: "datas", de: "2026-12-10", ate: "2026-12-12" } })).toBe(
      "/conversas?visao=lista&periodo=datas&de=2026-12-10&ate=2026-12-12",
    )
    expect(enderecoConversas({ periodo: { tipo: "datas", de: null, ate: "2026-12-12" } })).toBe(
      "/conversas?periodo=datas&ate=2026-12-12",
    )
  })

  it("mensagem só vale com a conversa", () => {
    expect(enderecoConversas({ lead: "X", mensagem: "M" })).toBe("/conversas?lead=X&mensagem=M")
    expect(enderecoConversas({ visao: "lista", mensagem: "M" })).toBe("/conversas?visao=lista")
  })

  it.each<Periodo>([
    { tipo: "hoje" },
    { tipo: "30d" },
    { tipo: "datas", de: "2026-12-10", ate: null },
    { tipo: "datas", de: null, ate: null },
  ])("o período volta igual ao ler o endereço (%o)", (periodo) => {
    const endereco = enderecoConversas({ visao: "lista", periodo })
    expect(lerPeriodo(new URLSearchParams(endereco.split("?")[1]))).toEqual(periodo)
  })
})
