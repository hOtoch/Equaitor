import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { ErrosApontados } from "./erros-apontados"
import { apiFalsa, apontamento, LOJA } from "./fixtures"

const toast = vi.hoisted(() => ({ erro: vi.fn(), aviso: vi.fn(), sucesso: vi.fn(), info: vi.fn(), fechar: vi.fn() }))
const sessao = vi.hoisted(() => ({ podeAgir: true }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
}))
vi.mock("@/components/ui/toast", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/toast")>()),
  useToast: () => toast,
}))

const PENDENTE = apontamento({ texto_original: "Temos o iPhone 15 por R$ 5.000", motivo: "Sem estoque" })
const REGRA = apontamento({
  texto_original: "Aceitamos o seu usado por R$ 4.000",
  correcao: "A avaliação só sai depois de ver o aparelho",
  situacao: "virou_regra",
  nota_equipe: "Virou regra para a sua loja.",
  origem: "simulador",
})
const NAO_ERRO = apontamento({ texto_original: "Bom dia!", situacao: "nao_e_erro", nota_equipe: "Está correto." })

beforeEach(() => {
  vi.clearAllMocks()
  sessao.podeAgir = true
})

describe("lista Erros apontados", () => {
  it("mostra o texto da IA, a resposta certa, o motivo, o selo e a nota da equipe", async () => {
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([PENDENTE, REGRA]).cliente} />)
    expect(await screen.findByText("Temos o iPhone 15 por R$ 5.000")).toBeInTheDocument()
    expect(screen.getByText("Não temos o 15 em estoque, só o 14")).toBeInTheDocument()
    expect(screen.getByText("Sem estoque")).toBeInTheDocument()
    expect(screen.getByText("Apontado · em análise")).toBeInTheDocument()
    expect(screen.getByText("Virou regra")).toBeInTheDocument()
    expect(screen.getByText("Virou regra para a sua loja.")).toBeInTheDocument()
    expect(screen.getByText("Simulador")).toBeInTheDocument()
  })

  it("estado vazio quando nada foi apontado", async () => {
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([]).cliente} />)
    expect(await screen.findByText("Nenhum erro apontado")).toBeInTheDocument()
  })

  it("avisa quando a lista não carrega e tenta de novo", async () => {
    const api = apiFalsa([PENDENTE])
    api.forcar("GET /apontamentos", 500, { erros: [{ caminho: "x", mensagem: "falhou" }] })
    const user = userEvent.setup()
    render(<ErrosApontados lojaId={LOJA} cliente={api.cliente} />)
    expect(await screen.findByText("Não foi possível carregar os erros apontados")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Tentar de novo" }))
    await waitFor(() => expect(api.quantas("GET /apontamentos")).toBe(2))
  })

  it("filtra por situação (a busca leva a situação escolhida)", async () => {
    const api = apiFalsa([PENDENTE, REGRA, NAO_ERRO])
    const user = userEvent.setup()
    render(<ErrosApontados lojaId={LOJA} cliente={api.cliente} />)
    await screen.findByText("Bom dia!")
    expect(api.ultima("GET /apontamentos")?.busca.get("situacao")).toBeNull()

    await user.click(screen.getByRole("combobox", { name: "Situação" }))
    await user.click(await screen.findByRole("option", { name: "Não é erro" }))

    await waitFor(() => expect(api.ultima("GET /apontamentos")?.busca.get("situacao")).toBe("nao_e_erro"))
    await waitFor(() => expect(screen.queryByText("Temos o iPhone 15 por R$ 5.000")).not.toBeInTheDocument())
    expect(screen.getByText("Bom dia!")).toBeInTheDocument()
  })

  it("pendente: Editar e Retirar; decidido: só leitura", async () => {
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([PENDENTE, REGRA]).cliente} />)
    await screen.findByText("Virou regra")
    expect(screen.getAllByRole("button", { name: "Editar apontamento" })).toHaveLength(1)
    expect(screen.getAllByRole("button", { name: "Retirar apontamento" })).toHaveLength(1)
  })

  it("retirar tira o item da lista", async () => {
    const api = apiFalsa([PENDENTE, REGRA])
    const user = userEvent.setup()
    render(<ErrosApontados lojaId={LOJA} cliente={api.cliente} />)
    await user.click(await screen.findByRole("button", { name: "Retirar apontamento" }))
    await waitFor(() => expect(screen.queryByText("Temos o iPhone 15 por R$ 5.000")).not.toBeInTheDocument())
    expect(screen.getByText("Virou regra")).toBeInTheDocument()
  })

  it("editar troca a resposta certa na lista", async () => {
    const api = apiFalsa([PENDENTE])
    const user = userEvent.setup()
    render(<ErrosApontados lojaId={LOJA} cliente={api.cliente} />)
    await user.click(await screen.findByRole("button", { name: "Editar apontamento" }))
    const dialogo = await screen.findByRole("dialog")
    const certa = within(dialogo).getByLabelText("Resposta certa")
    await user.clear(certa)
    await user.type(certa, "Só temos o 14")
    await user.click(within(dialogo).getByRole("button", { name: "Salvar" }))
    expect(await screen.findByText("Só temos o 14")).toBeInTheDocument()
  })

  it("o admin só lê: sem Editar nem Retirar", async () => {
    sessao.podeAgir = false
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([PENDENTE]).cliente} />)
    await screen.findByText("Apontado · em análise")
    expect(screen.queryByRole("button", { name: "Editar apontamento" })).not.toBeInTheDocument()
  })

  it("pagina quando há mais de uma página", async () => {
    const api = apiFalsa([PENDENTE])
    api.forcar("GET /apontamentos", 200, { itens: [PENDENTE], total: 45, pagina: 1, por_pagina: 20 })
    const user = userEvent.setup()
    render(<ErrosApontados lojaId={LOJA} cliente={api.cliente} />)
    expect(await screen.findByText("Página 1 de 3")).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Próxima página" }))
    await waitFor(() => expect(api.ultima("GET /apontamentos")?.busca.get("pagina")).toBe("2"))
  })
})

describe("Erros apontados: Ver conversa (spec 081)", () => {
  const item = async (texto: string) => (await screen.findByText(texto)).closest("li") as HTMLElement

  it("cada erro leva à conversa, na mensagem apontada (inclusive o do Simulador)", async () => {
    const conversa = apontamento({ texto_original: "Na conversa", lead_id: "lead-1", mensagem_id: "msg-1" })
    const simulador = apontamento({
      texto_original: "No simulador",
      origem: "simulador",
      situacao: "virou_regra",
      lead_id: "lead-2",
      mensagem_id: "msg-2",
    })
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([conversa, simulador]).cliente} />)

    expect(within(await item("Na conversa")).getByRole("link", { name: "Ver conversa" })).toHaveAttribute(
      "href",
      "/conversas?lead=lead-1&mensagem=msg-1",
    )
    expect(within(await item("No simulador")).getByRole("link", { name: "Ver conversa" })).toHaveAttribute(
      "href",
      "/conversas?lead=lead-2&mensagem=msg-2",
    )
  })

  it("mensagem apagada, conversa de pé: abre a conversa sem posicionar", async () => {
    const a = apontamento({ texto_original: "Sem mensagem", lead_id: "lead-1", mensagem_id: null })
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([a]).cliente} />)
    expect(within(await item("Sem mensagem")).getByRole("link", { name: "Ver conversa" })).toHaveAttribute(
      "href",
      "/conversas?lead=lead-1",
    )
  })

  it("conversa apagada: 'Conversa apagada' no lugar do botão", async () => {
    const a = apontamento({ texto_original: "Foi apagada", conversa_id: null, lead_id: null, mensagem_id: null })
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([a]).cliente} />)
    const li = await item("Foi apagada")
    expect(within(li).getByText("Conversa apagada")).toBeInTheDocument()
    expect(within(li).queryByRole("link", { name: "Ver conversa" })).not.toBeInTheDocument()
  })

  it("o admin, que só lê a tela da loja, também abre a conversa", async () => {
    sessao.podeAgir = false
    render(<ErrosApontados lojaId={LOJA} cliente={apiFalsa([PENDENTE]).cliente} />)
    expect(await screen.findByRole("link", { name: "Ver conversa" })).toBeInTheDocument()
  })
})
