import { render } from "@testing-library/react"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { InboxDaPagina } from "./inbox-da-pagina"

const mocks = vi.hoisted(() => ({
  replace: vi.fn(),
  params: new URLSearchParams(),
  onSelecionar: null as null | ((id: string | null) => void),
  periodo: null as unknown,
  mensagemId: null as unknown,
}))

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: mocks.replace }),
  usePathname: () => "/conversas",
  useSearchParams: () => mocks.params,
}))

vi.mock("./inbox", () => ({
  Inbox: ({
    onSelecionar,
    periodo,
    mensagemId,
  }: {
    onSelecionar: (id: string | null) => void
    periodo?: unknown
    mensagemId?: unknown
  }) => {
    mocks.onSelecionar = onSelecionar
    mocks.periodo = periodo
    mocks.mensagemId = mensagemId
    return null
  },
}))

beforeEach(() => {
  mocks.replace.mockReset()
  mocks.params = new URLSearchParams("lead=X")
  mocks.onSelecionar = null
})

describe("InboxDaPagina", () => {
  it("abrir uma conversa põe ?lead= no endereço", () => {
    render(<InboxDaPagina lojaId="loja-1" />)
    mocks.onSelecionar?.("Y")
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?lead=Y", { scroll: false })
  })

  it("fechar a conversa (Voltar para a lista, resetar, conversa apagada) mantém a Lista", () => {
    // Revisão do PR #365 (2026-12-08): no celular, "Voltar para a lista" levava ao Quadro, porque o endereço ficava
    // sem ?lead= e sem ?visao=, e Conversas abre no Quadro por padrão.
    render(<InboxDaPagina lojaId="loja-1" />)
    mocks.onSelecionar?.(null)
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=lista", { scroll: false })
  })

  it("o período do endereço chega à Lista e continua ao abrir e fechar a conversa", () => {
    mocks.params = new URLSearchParams("visao=lista&periodo=7d")
    render(<InboxDaPagina lojaId="loja-1" />)
    expect(mocks.periodo).toEqual({ tipo: "7d" })

    mocks.onSelecionar?.("Y")
    expect(mocks.replace).toHaveBeenLastCalledWith("/conversas?periodo=7d&lead=Y", { scroll: false })
    mocks.onSelecionar?.(null)
    expect(mocks.replace).toHaveBeenLastCalledWith("/conversas?visao=lista&periodo=7d", { scroll: false })
  })

  it("'Escolher datas' também continua ao fechar a conversa", () => {
    mocks.params = new URLSearchParams("lead=X&periodo=datas&de=2026-12-10&ate=2026-12-12")
    render(<InboxDaPagina lojaId="loja-1" />)
    mocks.onSelecionar?.(null)
    expect(mocks.replace).toHaveBeenCalledWith("/conversas?visao=lista&periodo=datas&de=2026-12-10&ate=2026-12-12", {
      scroll: false,
    })
  })

  it("?mensagem= chega à conversa aberta", () => {
    mocks.params = new URLSearchParams("lead=X&mensagem=M")
    render(<InboxDaPagina lojaId="loja-1" />)
    expect(mocks.mensagemId).toBe("M")
  })

  it("sem ?lead=, ?mensagem= não vale", () => {
    mocks.params = new URLSearchParams("visao=lista&mensagem=M")
    render(<InboxDaPagina lojaId="loja-1" />)
    expect(mocks.mensagemId).toBeNull()
  })

  it("a mensagem sai do endereço ao escolher outra conversa ou fechar; na mesma conversa, fica", () => {
    mocks.params = new URLSearchParams("periodo=7d&lead=X&mensagem=M")
    render(<InboxDaPagina lojaId="loja-1" />)

    mocks.onSelecionar?.("Y")
    expect(mocks.replace).toHaveBeenLastCalledWith("/conversas?periodo=7d&lead=Y", { scroll: false })
    mocks.onSelecionar?.(null)
    expect(mocks.replace).toHaveBeenLastCalledWith("/conversas?visao=lista&periodo=7d", { scroll: false })
    mocks.onSelecionar?.("X")
    expect(mocks.replace).toHaveBeenLastCalledWith("/conversas?periodo=7d&lead=X&mensagem=M", { scroll: false })
  })
})
