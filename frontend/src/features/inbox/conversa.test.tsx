import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { afterEach, describe, expect, it, vi } from "vitest"

import { Conversa } from "./conversa"
import { CARD_MARIA, detalhe, mensagem } from "./fixtures"

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => true,
}))

const LONGA = "https://exemplo.com/" + "a".repeat(300)
const DETALHE = detalhe({
  card: CARD_MARIA,
  mensagens: [mensagem({ id: "c1", autor: "cliente", texto: LONGA })],
})

function montar(props: Partial<React.ComponentProps<typeof Conversa>> = {}) {
  const onVoltar = vi.fn()
  const onVerFicha = vi.fn()
  render(
    <Conversa
      detalhe={DETALHE}
      status="pronto"
      vendedorAtualId={null}
      ocupado={false}
      semCanal={new Set()}
      onAssumir={vi.fn()}
      onDevolver={vi.fn()}
      onEnviar={vi.fn(async () => true)}
      onVoltar={onVoltar}
      onVerFicha={onVerFicha}
      onRecarregar={vi.fn()}
      className="flex"
      {...props}
    />,
  )
  return { onVoltar, onVerFicha, tela: screen.getByRole("region", { name: "Conversa" }) }
}

describe("Conversa: tela cheia no celular", () => {
  it("abaixo de lg é uma tela cheia presa ao topo, sem a moldura do cartão", () => {
    const { tela } = montar()
    expect(tela).toHaveClass("fixed", "lg:static")
    expect(tela).toHaveClass("max-lg:rounded-none", "max-lg:border-0")
  })

  it("o cabeçalho tem a seta de voltar, o nome do cliente e o botão da ficha", async () => {
    const user = userEvent.setup()
    const { tela, onVoltar, onVerFicha } = montar()
    const cabecalho = within(tela).getByRole("banner")
    expect(within(cabecalho).getByRole("heading", { level: 2 })).toBeInTheDocument()
    await user.click(within(cabecalho).getByRole("button", { name: "Voltar para a lista" }))
    expect(onVoltar).toHaveBeenCalledTimes(1)
    await user.click(within(cabecalho).getByRole("button", { name: "Ver ficha" }))
    expect(onVerFicha).toHaveBeenCalledTimes(1)
  })

  it("a seta de voltar só aparece no celular", () => {
    montar()
    expect(screen.getByRole("button", { name: "Voltar para a lista" })).toHaveClass("lg:hidden")
  })

  it("o campo de resposta e a situação ficam no rodapé, fora da área que rola", () => {
    const { tela } = montar()
    const rodape = within(tela).getByRole("contentinfo")
    expect(within(rodape).getByLabelText("Resposta ao cliente")).toBeInTheDocument()
    expect(within(rodape).getByText("IA atendendo")).toBeInTheDocument()
    expect(rodape).toHaveClass("shrink-0")
    const corpo = screen.getByText(LONGA).closest(".overflow-y-auto")
    expect(corpo).not.toBeNull()
    expect(corpo).not.toContainElement(rodape)
  })

  it("mensagem longa não gera rolagem lateral: o corpo corta o eixo x e o texto quebra", () => {
    montar()
    const corpo = screen.getByText(LONGA).closest(".overflow-y-auto")
    expect(corpo).toHaveClass("overflow-x-hidden")
    expect(screen.getByText(LONGA)).toHaveClass("break-words")
  })

  it("carregando e com erro também ocupam a tela, com a seta de voltar", () => {
    const { tela } = montar({ detalhe: null, status: "carregando" })
    expect(tela).toHaveClass("fixed", "lg:static")
    expect(within(tela).getByRole("button", { name: "Voltar para a lista" })).toBeInTheDocument()
  })

  it("erro ao abrir: tela cheia com a seta e o 'Tentar de novo'", () => {
    const { tela } = montar({ detalhe: null, status: "erro" })
    expect(tela).toHaveClass("fixed", "lg:static")
    expect(within(tela).getByRole("button", { name: "Voltar para a lista" })).toBeInTheDocument()
    expect(within(tela).getByRole("button", { name: "Tentar de novo" })).toBeInTheDocument()
  })
})

describe("Conversa: data de início (spec 081)", () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it("o topo mostra quando o cliente chamou a loja, com a hora de Brasília", () => {
    vi.useFakeTimers({ toFake: ["Date"], now: Date.parse("2026-12-25T15:00:00Z") })
    const { tela } = montar({
      detalhe: detalhe({ card: { ...CARD_MARIA, canal: "whatsapp", criado_em: "2026-12-01T17:05:00Z" }, mensagens: [] }),
    })
    const cabecalho = within(tela).getByRole("banner")
    expect(within(cabecalho).getByText("Início 01/12 às 14:05")).toBeInTheDocument()
    expect(within(cabecalho).getByText("5511988887777")).toBeInTheDocument()
  })
})
