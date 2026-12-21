import { render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { criarCliente, type RastroLead } from "@/lib/api"

import { LEAD_MARIA, LOJA, RASTRO, RASTRO_VAZIO } from "./fixtures"
import { VerRastro } from "./rastro"

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

function montar(resposta: () => Response | Promise<Response>) {
  const chamadas: string[] = []
  const fetchFalso = vi.fn(async (req: Request) => {
    chamadas.push(`${req.method} ${new URL(req.url).pathname}`)
    return resposta()
  })
  const cliente = criarCliente("http://api.local", fetchFalso)
  render(<VerRastro lojaId={LOJA} leadId={LEAD_MARIA} cliente={cliente} />)
  return { chamadas }
}

async function abrir() {
  await userEvent.click(screen.getByRole("button", { name: "Ver rastro" }))
}

describe("VerRastro", () => {
  it("só busca o rastro quando o botão é clicado, na rota do lead", async () => {
    const { chamadas } = montar(() => json(RASTRO))
    expect(chamadas).toHaveLength(0)

    await abrir()

    await screen.findByRole("dialog", { name: "Rastro da conversa" })
    expect(chamadas).toEqual([`GET /lojas/${LOJA}/leads/${LEAD_MARIA}/rastro`])
  })

  it("mostra os turnos em ordem, do mais antigo ao mais recente", async () => {
    montar(() => json(RASTRO))
    await abrir()

    const turnos = await screen.findAllByRole("article")
    expect(turnos).toHaveLength(2)
    expect(turnos[0]).toHaveAccessibleName("Rodada 1")
    expect(turnos[1]).toHaveAccessibleName("Rodada 2")
  })

  it("detalha entradas, mudanças de estado, ferramentas, chamadas ao LLM e texto final", async () => {
    montar(() => json(RASTRO))
    await abrir()

    const primeiro = (await screen.findAllByRole("article"))[0]
    expect(within(primeiro).getByText("Oi, quero um iPhone 13")).toBeInTheDocument()
    expect(within(primeiro).getByText("ficha.interesse.modelo")).toBeInTheDocument()
    expect(within(primeiro).getByTestId("estado-depois")).toHaveTextContent("iPhone 13")
    expect(within(primeiro).getByText("registrar_interesse")).toBeInTheDocument()
    expect(within(primeiro).getByTestId("ferramenta-entrada")).toHaveTextContent('{"modelo":"iPhone 13"}')
    expect(within(primeiro).getByTestId("ferramenta-saida")).toHaveTextContent('{"status":"ok"}')
    expect(within(primeiro).getByText("claude-sonnet-5-5")).toBeInTheDocument()
    expect(within(primeiro).getByText(/1\.200 entrada/)).toBeInTheDocument()
    expect(within(primeiro).getByText(/85 saída/)).toBeInTheDocument()
    expect(within(primeiro).getAllByText(/US\$\s?0,0123/).length).toBeGreaterThan(0)
    expect(within(primeiro).getByText("Olá! Qual capacidade você procura?")).toBeInTheDocument()
  })

  it("marca ferramenta com erro, erro do turno, handoff e correções", async () => {
    montar(() => json(RASTRO))
    await abrir()

    const segundo = (await screen.findAllByRole("article"))[1]
    expect(within(segundo).getByText("consultar_estoque")).toBeInTheDocument()
    expect(within(segundo).getByText("Erro na ferramenta")).toBeInTheDocument()
    expect(within(segundo).getByText("RuntimeError: falha no estoque")).toBeInTheDocument()
    expect(within(segundo).getByText(/Vendedor chamado/)).toBeInTheDocument()
    expect(within(segundo).getByText(/Resposta corrigida/)).toBeInTheDocument()
    expect(within(segundo).getByText(/Dado de cartão ocultado/)).toBeInTheDocument()
  })

  it("não exibe número de cartão: só o que o backend já mascarou", async () => {
    montar(() => json(RASTRO))
    await abrir()

    const dialogo = await screen.findByRole("dialog", { name: "Rastro da conversa" })
    await screen.findAllByRole("article")
    expect(dialogo.textContent).toContain("•••• 4242")
    expect(dialogo.textContent).not.toMatch(/\d{4}[ -]?\d{4}[ -]?\d{4}[ -]?\d{4}/)
  })

  it("trunca saídas longas de ferramenta", async () => {
    const longo: RastroLead = structuredClone(RASTRO)
    longo.turnos[0].ferramentas[0].saida = { texto: "x".repeat(2000) }
    montar(() => json(longo))
    await abrir()

    const primeiro = (await screen.findAllByRole("article"))[0]
    const saida = within(primeiro).getByTestId("ferramenta-saida")
    expect((saida.textContent ?? "").length).toBeLessThan(400)
    expect(saida.textContent).toMatch(/…$/)
  })

  it("mostra o estado que a IA leu, recolhido até o usuário abrir", async () => {
    montar(() => json(RASTRO))
    await abrir()

    const primeiro = (await screen.findAllByRole("article"))[0]
    const bloco = within(primeiro).getByText("Estado que a IA leu")
    expect(within(primeiro).getByTestId("estado-lido")).not.toBeVisible()

    await userEvent.click(bloco)

    expect(within(primeiro).getByTestId("estado-lido")).toBeVisible()
    expect(within(primeiro).getByTestId("estado-lido")).toHaveTextContent("Etapa: qualificando")
    expect(within(primeiro).getByTestId("estado-lido")).toHaveTextContent("Interesse: iPhone 13")
  })

  it("sem estado lido, sem bloco", async () => {
    const antigo: RastroLead = structuredClone(RASTRO)
    delete antigo.turnos[0].chamadas_llm[0].estado_lido
    montar(() => json(antigo))
    await abrir()

    const primeiro = (await screen.findAllByRole("article"))[0]
    expect(within(primeiro).getByText("claude-sonnet-5-5")).toBeInTheDocument()
    expect(within(primeiro).queryByText("Estado que a IA leu")).not.toBeInTheDocument()
  })

  it("sem rastro: estado vazio", async () => {
    montar(() => json(RASTRO_VAZIO))
    await abrir()

    expect(await screen.findByText("Nenhum rastro registrado")).toBeInTheDocument()
    expect(screen.queryByRole("article")).not.toBeInTheDocument()
  })

  it("mostra um esqueleto enquanto carrega", async () => {
    let liberar: (r: Response) => void = () => {}
    montar(() => new Promise<Response>((r) => (liberar = r)))
    await abrir()

    expect(await screen.findByRole("status", { name: "Carregando o rastro" })).toBeInTheDocument()
    liberar(json(RASTRO_VAZIO))
    await screen.findByText("Nenhum rastro registrado")
  })

  it("erro da API: mensagem e nova tentativa", async () => {
    let falhar = true
    montar(() => (falhar ? json({ erros: [{ caminho: "x", mensagem: "Falhou." }] }, 500) : json(RASTRO)))
    await abrir()

    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o rastro")
    falhar = false
    await userEvent.click(screen.getByRole("button", { name: "Tentar de novo" }))

    await waitFor(() => expect(screen.getAllByRole("article")).toHaveLength(2))
  })
})
