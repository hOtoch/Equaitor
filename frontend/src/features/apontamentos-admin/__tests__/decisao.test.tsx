import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { Apontamentos } from "../apontamentos"
import { APONTAMENTO_1, item, LOJA_A, regras } from "../fixtures"
import { EVENTO_PENDENTES } from "../use-pendentes"
import { preparar } from "./servidor"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  PUT: vi.fn(),
  DELETE: vi.fn(),
  toast: { erro: vi.fn(), sucesso: vi.fn() },
}))

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api: { GET: mocks.GET, POST: mocks.POST, PUT: mocks.PUT, DELETE: mocks.DELETE },
}))
vi.mock("@/components/ui/toast", () => ({ toast: mocks.toast }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  useSessao: () => ({ escolherLoja: vi.fn() }),
}))
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }))

beforeEach(() => {
  for (const m of [mocks.GET, mocks.POST, mocks.PUT, mocks.DELETE, mocks.toast.erro, mocks.toast.sucesso]) m.mockReset()
})

async function abrir() {
  render(<Apontamentos />)
  await userEvent.click(await screen.findByRole("button", { name: /Abrir apontamento/ }))
  return await screen.findByRole("dialog")
}

const decisoes = () => mocks.POST.mock.calls.filter((c) => c[0] === "/admin/apontamentos/{apontamento_id}/decisao")

describe("Decisão do apontamento", () => {
  it("mostra o texto original, a correção e o motivo", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    expect(within(gaveta).getByText("Esse aparelho tem 2 anos de garantia.")).toBeInTheDocument()
    expect(within(gaveta).getByText("A garantia é de 90 dias.")).toBeInTheDocument()
    expect(within(gaveta).getByText("Prometeu garantia que a loja não dá.")).toBeInTheDocument()
  })

  it("'Não é erro' com nota: envia a nota, grava e some da lista de pendentes", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Nota para a loja" }), "A IA agiu certo.")
    await userEvent.click(within(gaveta).getByRole("button", { name: "Não é erro" }))

    await waitFor(() => expect(decisoes()).toHaveLength(1))
    expect(decisoes()[0][1]).toMatchObject({
      params: { path: { apontamento_id: APONTAMENTO_1 } },
      body: { situacao: "nao_e_erro", nota: "A IA agiu certo." },
    })
    expect(decisoes()[0][1].body).not.toHaveProperty("regra")
    expect(await screen.findByText("Nenhum erro apontado")).toBeInTheDocument()
    expect(screen.queryByRole("dialog")).toBeNull()
    expect(mocks.toast.sucesso).toHaveBeenCalled()
  })

  it("'Já resolvido' sem nota não envia nota", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    await userEvent.click(within(gaveta).getByRole("button", { name: "Já resolvido" }))
    await waitFor(() => expect(decisoes()).toHaveLength(1))
    expect(decisoes()[0][1].body).toEqual({ situacao: "resolvido" })
  })

  it("'Vira regra' com texto envia a regra e avisa o menu", async () => {
    const estado = preparar(mocks)
    const aviso = vi.fn()
    window.addEventListener(EVENTO_PENDENTES, aviso)
    const gaveta = await abrir()
    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Regra da loja (opcional)" }), "Garantia é de 90 dias.")
    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Nota para a loja" }), "Virou regra.")
    await userEvent.click(within(gaveta).getByRole("button", { name: "Vira regra" }))

    await waitFor(() => expect(decisoes()).toHaveLength(1))
    expect(decisoes()[0][1].body).toEqual({ situacao: "virou_regra", nota: "Virou regra.", regra: "Garantia é de 90 dias." })
    expect(estado.regras[LOJA_A]).toHaveLength(1)
    await waitFor(() => expect(aviso).toHaveBeenCalled())
    window.removeEventListener(EVENTO_PENDENTES, aviso)
  })

  it("'Vira regra' sem texto só decide", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    await userEvent.click(within(gaveta).getByRole("button", { name: "Vira regra" }))
    await waitFor(() => expect(decisoes()).toHaveLength(1))
    expect(decisoes()[0][1].body).toEqual({ situacao: "virou_regra" })
  })

  it("a regra digitada não vai junto de 'Não é erro'", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Regra da loja (opcional)" }), "Qualquer coisa.")
    await userEvent.click(within(gaveta).getByRole("button", { name: "Não é erro" }))
    await waitFor(() => expect(decisoes()).toHaveLength(1))
    expect(decisoes()[0][1].body).toEqual({ situacao: "nao_e_erro" })
  })

  it("a regra aceita até 300 caracteres e mostra o contador", async () => {
    preparar(mocks)
    const gaveta = await abrir()
    const campo = within(gaveta).getByRole("textbox", { name: "Regra da loja (opcional)" })
    expect(campo).toHaveAttribute("maxlength", "300")
    await userEvent.type(campo, "abc")
    expect(within(gaveta).getByText("3 de 300 caracteres")).toBeInTheDocument()
  })

  it("loja com 30 regras: aviso claro e o servidor recusa com erro claro", async () => {
    const estado = preparar(mocks, { regras: { [LOJA_A]: regras(30) } })
    estado.falhaDecisao = { codigo: "limite_regras", caminho: "regra", mensagem: "Limite de regras atingido." }
    const gaveta = await abrir()
    expect(await within(gaveta).findByText("A loja já tem 30 regras. Apague uma antes.")).toBeInTheDocument()

    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Regra da loja (opcional)" }), "Mais uma.")
    await userEvent.click(within(gaveta).getByRole("button", { name: "Vira regra" }))
    expect(await within(gaveta).findByRole("alert")).toHaveTextContent("A loja já tem 30 regras. Apague uma antes.")
    // continua aberto e pendente
    expect(screen.getByRole("dialog")).toBeInTheDocument()
    expect(screen.queryByText("Nenhum erro apontado")).toBeNull()
  })

  it("regra recusada por tamanho (422): mostra a mensagem do servidor", async () => {
    const estado = preparar(mocks)
    estado.falhaDecisao = { caminho: "regra", mensagem: "A regra deve ter até 300 caracteres." }
    const gaveta = await abrir()
    await userEvent.type(within(gaveta).getByRole("textbox", { name: "Regra da loja (opcional)" }), "Texto.")
    await userEvent.click(within(gaveta).getByRole("button", { name: "Vira regra" }))
    expect(await within(gaveta).findByRole("alert")).toHaveTextContent("A regra deve ter até 300 caracteres.")
  })

  it("apontamento já decidido (409): avisa e a lista é recarregada", async () => {
    const estado = preparar(mocks)
    estado.falhaDecisao = { codigo: "apontamento_travado", caminho: "apontamento_id", mensagem: "Já decidido." }
    const gaveta = await abrir()
    await userEvent.click(within(gaveta).getByRole("button", { name: "Já resolvido" }))
    expect(await within(gaveta).findByRole("alert")).toHaveTextContent("Este apontamento já foi decidido.")
  })

  it("apontamento decidido abre só para leitura, com a nota da equipe", async () => {
    preparar(mocks, { itens: [item({ situacao: "nao_e_erro", nota_equipe: "A IA agiu certo.", decidido_em: "2026-12-11T12:00:00Z" })] })
    render(<Apontamentos />)
    await userEvent.click(await screen.findByRole("combobox", { name: "Situação" }))
    await userEvent.click(await screen.findByRole("option", { name: "Todas" }))
    await userEvent.click(await screen.findByRole("button", { name: /Abrir apontamento/ }))
    const gaveta = await screen.findByRole("dialog")
    expect(within(gaveta).getByText("A IA agiu certo.")).toBeInTheDocument()
    expect(within(gaveta).queryByRole("button", { name: "Vira regra" })).toBeNull()
  })
})
