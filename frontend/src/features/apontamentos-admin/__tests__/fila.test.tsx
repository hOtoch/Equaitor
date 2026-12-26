import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Apontamentos } from "../apontamentos"
import { APONTAMENTO_2, item, LOJA_A, LOJA_B } from "../fixtures"
import { preparar } from "./servidor"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  PUT: vi.fn(),
  DELETE: vi.fn(),
  toast: { erro: vi.fn(), sucesso: vi.fn() },
  escolherLoja: vi.fn(),
  push: vi.fn(),
}))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: mocks.GET, POST: mocks.POST, PUT: mocks.PUT, DELETE: mocks.DELETE },
}))
vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useSessao: () => ({ escolherLoja: mocks.escolherLoja }),
}))
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: mocks.push }) }))

const consultas = () =>
  mocks.GET.mock.calls.filter((c) => c[0] === "/admin/apontamentos").map((c) => c[1]?.params?.query)

beforeEach(() => {
  const todos = [mocks.GET, mocks.POST, mocks.PUT, mocks.DELETE, mocks.toast.erro, mocks.toast.sucesso]
  for (const m of [...todos, mocks.escolherLoja, mocks.push]) m.mockReset()
})

describe("Fila de erros apontados", () => {
  it("abre pelos pendentes e mostra loja, situação e o texto da IA", async () => {
    preparar(mocks)
    render(<Apontamentos />)
    const tabela = await screen.findByRole("table", { name: "Erros apontados" })
    expect(within(tabela).getByText("Loja Alfa")).toBeInTheDocument()
    expect(within(tabela).getByText(/2 anos de garantia/)).toBeInTheDocument()
    expect(within(tabela).getByText("Pendente")).toBeInTheDocument()
    expect(consultas()[0]).toMatchObject({ situacao: "pendente", pagina: 1 })
  })

  it("filtra por loja e por situação", async () => {
    preparar(mocks, {
      itens: [
        item(),
        item({ id: APONTAMENTO_2, loja_id: LOJA_B, loja_nome: "Loja Beta", texto_original: "Resposta da Beta.", situacao: "resolvido" }),
      ],
    })
    render(<Apontamentos />)
    await screen.findByText(/2 anos de garantia/)
    expect(screen.queryByText(/Resposta da Beta/)).toBeNull()

    await userEvent.click(screen.getByRole("combobox", { name: "Situação" }))
    await userEvent.click(await screen.findByRole("option", { name: "Todas" }))
    expect(await screen.findByText(/Resposta da Beta/)).toBeInTheDocument()
    expect(consultas().at(-1)).not.toHaveProperty("situacao")

    await userEvent.click(screen.getByRole("combobox", { name: "Loja" }))
    await userEvent.click(await screen.findByRole("option", { name: "Loja Beta" }))
    await waitFor(() => expect(screen.queryByText(/2 anos de garantia/)).toBeNull())
    expect(consultas().at(-1)).toMatchObject({ loja_id: LOJA_B })
    expect(LOJA_A).not.toBe(LOJA_B)
  })

  it("sem apontamentos mostra o vazio", async () => {
    preparar(mocks, { itens: [] })
    render(<Apontamentos />)
    expect(await screen.findByText("Nenhum erro apontado")).toBeInTheDocument()
  })

  it("falha ao carregar: aviso e tentar de novo", async () => {
    mocks.GET.mockResolvedValue({ data: undefined, error: { erros: [{ caminho: "", mensagem: "x" }] } })
    render(<Apontamentos />)
    expect(await screen.findByText("Não foi possível carregar os erros apontados")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })

  it("pagina a fila", async () => {
    preparar(mocks)
    mocks.GET.mockImplementation(async (caminho: string, o?: { params?: { query?: { pagina?: number } } }) => {
      if (caminho === "/admin/lojas") return { data: [] }
      const pagina = o?.params?.query?.pagina ?? 1
      return { data: { itens: [item({ texto_original: `Texto da página ${pagina}` })], pagina, por_pagina: 20, total: 45 } }
    })
    render(<Apontamentos />)
    expect(await screen.findByText("Texto da página 1")).toBeInTheDocument()
    expect(screen.getByText("Página 1 de 3")).toBeInTheDocument()
    await userEvent.click(screen.getByRole("button", { name: "Próxima página" }))
    expect(await screen.findByText("Texto da página 2")).toBeInTheDocument()
    expect(consultas().at(-1)).toMatchObject({ pagina: 2 })
  })

  it("o botão de regras só aparece com uma loja escolhida", async () => {
    preparar(mocks)
    render(<Apontamentos />)
    await screen.findByText(/2 anos de garantia/)
    expect(screen.queryByRole("button", { name: "Regras da loja" })).toBeNull()
    await userEvent.click(screen.getByRole("combobox", { name: "Loja" }))
    await userEvent.click(await screen.findByRole("option", { name: "Loja Alfa" }))
    expect(await screen.findByRole("button", { name: "Regras da loja" })).toBeInTheDocument()
  })
})

describe("Fila de erros apontados: Ver conversa (spec 081)", () => {
  async function abrirGaveta() {
    render(<Apontamentos />)
    await userEvent.click(await screen.findByRole("button", { name: /Abrir apontamento/ }))
    return await screen.findByRole("dialog")
  }

  it("entra na loja do erro e só então abre a conversa na mensagem apontada", async () => {
    preparar(mocks, { itens: [item({ loja_id: LOJA_B, loja_nome: "Loja Beta", lead_id: "lead-1", mensagem_id: "msg-1" })] })
    const gaveta = await abrirGaveta()
    await userEvent.click(within(gaveta).getByRole("button", { name: "Ver conversa" }))

    expect(mocks.escolherLoja).toHaveBeenCalledWith(LOJA_B)
    expect(mocks.push).toHaveBeenCalledWith("/conversas?lead=lead-1&mensagem=msg-1")
    expect(mocks.escolherLoja.mock.invocationCallOrder[0]).toBeLessThan(mocks.push.mock.invocationCallOrder[0])
  })

  it("conversa apagada: 'Conversa apagada' no lugar do botão, com o texto do erro", async () => {
    preparar(mocks, { itens: [item({ conversa_id: null, lead_id: null, mensagem_id: null })] })
    const gaveta = await abrirGaveta()
    expect(within(gaveta).getByText("Conversa apagada")).toBeInTheDocument()
    expect(within(gaveta).queryByRole("button", { name: "Ver conversa" })).not.toBeInTheDocument()
    expect(within(gaveta).getByText("Esse aparelho tem 2 anos de garantia.")).toBeInTheDocument()
  })
})
