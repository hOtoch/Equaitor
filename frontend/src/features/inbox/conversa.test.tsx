import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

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

/**
 * O jsdom não faz layout: o corpo da conversa tem 400 px de tela e 1000 px de conteúdo, e cada mensagem tem
 * 100 px, a `n`-ésima começando em `n * 300` px do começo do conteúdo.
 */
function layoutFalso() {
  const rolagem = new WeakMap<Element, number>()
  const ehCorpo = (el: Element) => el.classList.contains("overflow-y-auto")
  const definir = (nome: string, descritor: PropertyDescriptor) =>
    Object.defineProperty(HTMLElement.prototype, nome, { configurable: true, ...descritor })

  definir("scrollTop", {
    get(this: HTMLElement) {
      return rolagem.get(this) ?? 0
    },
    set(this: HTMLElement, valor: number) {
      rolagem.set(this, valor)
    },
  })
  definir("scrollHeight", {
    get(this: HTMLElement) {
      return ehCorpo(this) ? 1000 : 0
    },
  })
  definir("clientHeight", {
    get(this: HTMLElement) {
      return ehCorpo(this) ? 400 : 100
    },
  })
  vi.spyOn(HTMLElement.prototype, "getBoundingClientRect").mockImplementation(function (this: HTMLElement) {
    const corpo = this.parentElement
    if (!corpo || !ehCorpo(corpo)) return new DOMRect(0, 0, 0, 0)
    const indice = [...corpo.children].indexOf(this)
    return new DOMRect(0, indice * 300 - corpo.scrollTop, 0, 100)
  })

  return () => {
    for (const nome of ["scrollTop", "scrollHeight", "clientHeight"]) Reflect.deleteProperty(HTMLElement.prototype, nome)
    vi.restoreAllMocks()
  }
}

const TRES = [
  mensagem({ id: "a", autor: "cliente", texto: "Primeira" }),
  mensagem({ id: "b", autor: "ia", texto: "Resposta apontada" }),
  mensagem({ id: "c", autor: "cliente", texto: "Terceira" }),
]

describe("Conversa: mensagem apontada (spec 081)", () => {
  let desfazer: () => void
  beforeEach(() => {
    desfazer = layoutFalso()
  })
  afterEach(() => desfazer())

  const com = (mensagens = TRES) => detalhe({ card: CARD_MARIA, mensagens })
  const corpo = () => screen.getByRole("region", { name: "Conversa" }).querySelector(".overflow-y-auto") as HTMLElement
  const elemento = (props: Partial<React.ComponentProps<typeof Conversa>>) => (
    <Conversa
      detalhe={com()}
      status="pronto"
      vendedorAtualId={null}
      ocupado={false}
      semCanal={new Set()}
      onAssumir={vi.fn()}
      onDevolver={vi.fn()}
      onEnviar={vi.fn(async () => true)}
      onVoltar={vi.fn()}
      onVerFicha={vi.fn()}
      onRecarregar={vi.fn()}
      {...props}
    />
  )
  // "b" é a segunda (começa em 300 px): no meio de uma tela de 400 px, o corpo rola 150 px
  const NA_MENSAGEM = 150
  const NO_FIM = 1000

  it("só a mensagem apontada leva o aviso em texto, lido também pelo leitor de tela", () => {
    render(elemento({ mensagemApontada: "b" }))
    const avisos = screen.getAllByText("Mensagem apontada")
    expect(avisos).toHaveLength(1)
    expect(avisos[0].closest('[data-testid="balao"]')).toHaveTextContent("Resposta apontada")
    expect(avisos[0].closest('[aria-hidden="true"]')).toBeNull()
  })

  it("rola até a mensagem apontada, e não até o fim", () => {
    render(elemento({ mensagemApontada: "b" }))
    expect(corpo().scrollTop).toBe(NA_MENSAGEM)
  })

  it("uma atualização da conversa não tira a tela de onde a pessoa está", () => {
    const { rerender } = render(elemento({ mensagemApontada: "b" }))
    corpo().scrollTop = 80 // a pessoa rolou para ler o que veio antes
    rerender(
      elemento({
        mensagemApontada: "b",
        detalhe: com([...TRES, mensagem({ id: "d", autor: "ia", texto: "Chegou agora" })]),
      }),
    )
    expect(screen.getByText("Chegou agora")).toBeInTheDocument()
    expect(corpo().scrollTop).toBe(80)
  })

  it("posiciona quando a conversa termina de carregar", () => {
    const { rerender } = render(elemento({ mensagemApontada: "b", detalhe: null, status: "carregando" }))
    rerender(elemento({ mensagemApontada: "b" }))
    expect(corpo().scrollTop).toBe(NA_MENSAGEM)
  })

  it("sem mensagem no endereço, abre no fim e acompanha as novas, como antes", () => {
    const { rerender } = render(elemento({}))
    expect(corpo().scrollTop).toBe(NO_FIM)
    corpo().scrollTop = 80
    rerender(elemento({ detalhe: com([...TRES, mensagem({ id: "d", autor: "ia", texto: "Nova" })]) }))
    expect(corpo().scrollTop).toBe(NO_FIM)
    expect(screen.queryByText("Mensagem apontada")).not.toBeInTheDocument()
  })

  it("mensagem apontada que não existe mais: abre no fim, sem aviso nem erro", () => {
    const { rerender } = render(elemento({ mensagemApontada: "sumida" }))
    expect(corpo().scrollTop).toBe(NO_FIM)
    expect(screen.queryByText("Mensagem apontada")).not.toBeInTheDocument()
    corpo().scrollTop = 80
    rerender(
      elemento({
        mensagemApontada: "sumida",
        detalhe: com([...TRES, mensagem({ id: "d", autor: "ia", texto: "Nova" })]),
      }),
    )
    expect(corpo().scrollTop).toBe(NO_FIM)
  })

  let chegar: (nova: (typeof TRES)[number]) => void

  /** Quem atende, com a conversa aberta na mensagem apontada: o envio aceito entra na lista, como na inbox. */
  function Atendendo({ aceita }: { aceita: boolean }) {
    const [mensagens, setMensagens] = useState(TRES)
    chegar = (nova) => setMensagens((atuais) => [...atuais, nova])
    return elemento({
      mensagemApontada: "b",
      vendedorAtualId: "v1",
      detalhe: detalhe({ card: { ...CARD_MARIA, dono: "vendedor:v1", vendedor_id: "v1" }, mensagens }),
      onEnviar: async (texto) => {
        if (aceita) chegar(mensagem({ id: `meu-${texto}`, autor: "vendedor", texto }))
        return aceita
      },
    })
  }

  const resposta = () => screen.getByRole("textbox", { name: "Resposta ao cliente" })

  it("o envio da própria pessoa leva ao fim; o que chega depois continua sem mover a tela", async () => {
    const user = userEvent.setup()
    render(<Atendendo aceita />)
    expect(corpo().scrollTop).toBe(NA_MENSAGEM)

    await user.type(resposta(), "Já te explico{Enter}")
    await waitFor(() => expect(corpo().scrollTop).toBe(NO_FIM))
    expect(screen.getByText("Já te explico")).toBeInTheDocument()

    corpo().scrollTop = 80 // voltou a ler o contexto
    act(() => chegar(mensagem({ id: "d", autor: "cliente", texto: "Chegou do cliente" })))
    expect(screen.getByText("Chegou do cliente")).toBeInTheDocument()
    expect(corpo().scrollTop).toBe(80)

    await user.type(resposta(), "Certo{Enter}")
    await waitFor(() => expect(corpo().scrollTop).toBe(NO_FIM))
  })

  it("envio que falha não move a tela", async () => {
    const user = userEvent.setup()
    render(<Atendendo aceita={false} />)
    corpo().scrollTop = 80

    await user.type(resposta(), "Não vai{Enter}")
    await waitFor(() => expect(screen.getByRole("button", { name: "Enviar" })).toBeEnabled())
    expect(resposta()).toHaveValue("Não vai")
    expect(corpo().scrollTop).toBe(80)
  })
})

describe("Conversa do Simulador (spec 081)", () => {
  const simulador = (dono: string) =>
    detalhe({
      card: { ...CARD_MARIA, canal: "webchat", dono, vendedor_id: dono === "ia" ? null : "v1" },
      mensagens: [mensagem({ id: "a", autor: "ia", texto: "Resposta de teste" })],
    })

  it.each([
    ["com a IA", "ia", null],
    ["aguardando vendedor", "vendedor:", null],
    ["assumida por quem está olhando", "vendedor:v1", "v1"],
  ])("%s: avisa e só deixa ler, mesmo para o gerente", (_nome, dono, vendedorAtualId) => {
    const { tela } = montar({ detalhe: simulador(dono), vendedorAtualId })
    expect(within(tela).getByText("Conversa do Simulador")).toBeInTheDocument()
    expect(within(tela).getByText("Resposta de teste")).toBeInTheDocument()
    expect(within(tela).queryByRole("textbox")).not.toBeInTheDocument()
    for (const nome of ["Assumir conversa", "Devolver para a IA", "Enviar"]) {
      expect(within(tela).queryByRole("button", { name: nome })).not.toBeInTheDocument()
    }
  })

  it("conversa de cliente não tem o aviso e continua respondível", () => {
    const { tela } = montar()
    expect(within(tela).queryByText("Conversa do Simulador")).not.toBeInTheDocument()
    expect(within(tela).getByRole("textbox", { name: "Resposta ao cliente" })).toBeInTheDocument()
  })
})
