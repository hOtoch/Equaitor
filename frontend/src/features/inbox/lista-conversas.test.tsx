import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { card } from "./fixtures"
import { ListaConversas } from "./lista-conversas"

const PEND = { nova: false, nao_vistas: 0, aguardando_sem_vendedor: false, nova_do_vendedor: false }

function montar(props: Partial<React.ComponentProps<typeof ListaConversas>> = {}) {
  const onSelecionar = vi.fn()
  const onFiltrar = vi.fn()
  render(
    <ListaConversas
      conversas={[]}
      status="pronto"
      leadId={null}
      onSelecionar={onSelecionar}
      onRecarregar={() => {}}
      opcoesFiltro={null}
      filtro="todas"
      onFiltrar={onFiltrar}
      {...props}
    />,
  )
  return { onSelecionar, onFiltrar }
}

describe("ListaConversas: Precisa de você", () => {
  const nova = card({ id: "n", nome: "Cliente Nova", pendencia: { ...PEND, nova: true } })
  const contador = card({ id: "c", nome: "Cliente Contador", pendencia: { ...PEND, nao_vistas: 2 } })
  const aguardando = card({ id: "g", nome: "Cliente Aguardando", dono: "vendedor", pendencia: { ...PEND, aguardando_sem_vendedor: true } })
  const calma = card({ id: "k", nome: "Cliente Calma" })

  it("o bloco vem no topo com as pendências, e o resto abaixo, em 'Com a IA e já vistas'", () => {
    montar({ conversas: [calma, nova, contador, aguardando] })
    const bloco = screen.getByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getAllByRole("button").map((b) => b.textContent)).toEqual([
      expect.stringContaining("Cliente Nova"),
      expect.stringContaining("Cliente Contador"),
      expect.stringContaining("Cliente Aguardando"),
    ])
    const resto = screen.getByRole("list", { name: "Com a IA e já vistas" })
    expect(within(resto).getAllByRole("button")).toHaveLength(1)
    expect(within(resto).getByRole("button", { name: /Cliente Calma/ })).toBeInTheDocument()
    // o bloco fica antes do resto na página
    expect(bloco.compareDocumentPosition(resto) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("mostra o selo Nova e o contador nos cartões", () => {
    montar({ conversas: [nova, contador] })
    expect(within(screen.getByRole("button", { name: /Cliente Nova/ })).getByText("Nova")).toBeInTheDocument()
    expect(within(screen.getByRole("button", { name: /Cliente Contador/ })).getByLabelText("2 mensagens não vistas")).toBeInTheDocument()
  })

  it("sem pendência não há bloco 'Precisa de você'", () => {
    montar({ conversas: [calma] })
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
    expect(screen.getByRole("list", { name: "Com a IA e já vistas" })).toBeInTheDocument()
  })

  it("a Nova do vendedor (visão do gerente) fica no resto, com 'Nova (Ana)'", () => {
    const daAna = card({ id: "z", nome: "Cliente da Ana", vendedor_nome: "Ana Paula", pendencia: { ...PEND, nova_do_vendedor: true } })
    montar({ conversas: [daAna] })
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
    const resto = screen.getByRole("list", { name: "Com a IA e já vistas" })
    expect(within(resto).getByText("Nova (Ana)")).toBeInTheDocument()
  })

  it("clicar numa conversa a seleciona", async () => {
    const { onSelecionar } = montar({ conversas: [nova] })
    await userEvent.click(screen.getByRole("button", { name: /Cliente Nova/ }))
    expect(onSelecionar).toHaveBeenCalledWith("n")
  })
})

describe("ListaConversas: filtro do gerente", () => {
  const opcoes = [
    { valor: "todas", rotulo: "Todas" },
    { valor: "minhas", rotulo: "Minhas" },
    { valor: "bruno", rotulo: "Bruno" },
  ]

  it("sem opções (vendedor) não mostra o filtro", () => {
    montar({ conversas: [card({ id: "a" })] })
    expect(screen.queryByRole("group", { name: "Filtrar conversas" })).not.toBeInTheDocument()
  })

  it("mostra as opções, marca a escolhida e avisa a troca", async () => {
    const { onFiltrar } = montar({ conversas: [card({ id: "a" })], opcoesFiltro: opcoes, filtro: "minhas" })
    const grupo = screen.getByRole("group", { name: "Filtrar conversas" })
    expect(within(grupo).getByRole("button", { name: "Minhas" })).toHaveAttribute("aria-pressed", "true")
    expect(within(grupo).getByRole("button", { name: "Todas" })).toHaveAttribute("aria-pressed", "false")
    await userEvent.click(within(grupo).getByRole("button", { name: "Bruno" }))
    expect(onFiltrar).toHaveBeenCalledWith("bruno")
  })

  it("filtro sem resultado explica e mantém o filtro à mostra", () => {
    montar({ conversas: [], opcoesFiltro: opcoes, filtro: "bruno", filtrando: true })
    expect(screen.getByText("Nenhuma conversa neste filtro")).toBeInTheDocument()
    expect(screen.getByRole("group", { name: "Filtrar conversas" })).toBeInTheDocument()
  })
})

describe("ListaConversas: data de início (spec 081)", () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it("cada conversa mostra quando começou; o ano só quando não é o atual", () => {
    vi.useFakeTimers({ toFake: ["Date"], now: Date.parse("2026-12-25T15:00:00Z") })
    montar({
      conversas: [
        card({ id: "a", nome: "Cliente de Dezembro", criado_em: "2026-12-01T15:00:00Z", ultima_mensagem_em: "2026-12-25T14:00:00Z" }),
        card({ id: "b", nome: "Cliente do Ano Passado", criado_em: "2025-12-01T15:00:00Z" }),
      ],
    })
    expect(within(screen.getByRole("button", { name: /Cliente de Dezembro/ })).getByText("Início 01/12")).toBeInTheDocument()
    expect(
      within(screen.getByRole("button", { name: /Cliente do Ano Passado/ })).getByText("Início 01/12/2025"),
    ).toBeInTheDocument()
  })
})
