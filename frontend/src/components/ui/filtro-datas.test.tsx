import { act, fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { Periodo } from "@/lib/periodo"

import { FiltroDatas } from "./filtro-datas"

const AVISO = /A data "De" é depois da data "Até"/

/** O filtro como a tela o usa: o período aplicado vem de fora. */
function Aplicado({ inicial, aoMudar }: { inicial: Periodo; aoMudar: (p: Periodo) => void }) {
  const [periodo, setPeriodo] = useState<Periodo>(inicial)
  return (
    <FiltroDatas
      valor={periodo}
      aoMudar={(p) => {
        aoMudar(p)
        setPeriodo(p)
      }}
    />
  )
}

function montar(inicial: Periodo = { tipo: "todas" }) {
  const aoMudar = vi.fn()
  render(<Aplicado inicial={inicial} aoMudar={aoMudar} />)
  return { aoMudar }
}

const botao = (nome: string) => within(screen.getByRole("group", { name: "Período" })).getByRole("button", { name: nome })
const de = () => screen.getByLabelText("De")
const ate = () => screen.getByLabelText("Até")
const digitar = (campo: HTMLElement, value: string) => fireEvent.change(campo, { target: { value } })

describe("FiltroDatas", () => {
  it("oferece os atalhos, marca o escolhido e avisa a troca", async () => {
    const user = userEvent.setup()
    const { aoMudar } = montar()
    for (const nome of ["Todas", "Hoje", "7 dias", "30 dias", "Escolher datas"]) expect(botao(nome)).toBeInTheDocument()
    expect(botao("Todas")).toHaveAttribute("aria-pressed", "true")

    await user.click(botao("Hoje"))
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "hoje" })
    expect(botao("Hoje")).toHaveAttribute("aria-pressed", "true")
    await user.click(botao("7 dias"))
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "7d" })
    await user.click(botao("30 dias"))
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "30d" })
  })

  it("os campos De e Até só aparecem em 'Escolher datas'", async () => {
    const user = userEvent.setup()
    const { aoMudar } = montar({ tipo: "7d" })
    expect(screen.queryByLabelText("De")).not.toBeInTheDocument()

    await user.click(botao("Escolher datas"))

    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "datas", de: null, ate: null })
    expect(de()).toHaveAttribute("type", "date")
    expect(ate()).toHaveAttribute("type", "date")
  })

  it("aplica um lado só e depois os dois", () => {
    const { aoMudar } = montar({ tipo: "datas", de: null, ate: null })
    digitar(de(), "2026-12-10")
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "datas", de: "2026-12-10", ate: null })
    digitar(ate(), "2026-12-12")
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })
    digitar(de(), "")
    expect(aoMudar).toHaveBeenLastCalledWith({ tipo: "datas", de: null, ate: "2026-12-12" })
  })

  it("'De' depois de 'Até' avisa no campo e não muda o filtro até corrigir", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })

    digitar(de(), "2026-12-15")

    expect(aoMudar).not.toHaveBeenCalled()
    expect(de()).toHaveValue("2026-12-15")
    expect(de()).toHaveAttribute("aria-invalid", "true")
    expect(de()).toHaveAccessibleDescription(AVISO)

    digitar(ate(), "2026-12-20")

    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "datas", de: "2026-12-15", ate: "2026-12-20" })
    expect(screen.queryByText(AVISO)).not.toBeInTheDocument()
  })

  it("não aplica o ano ainda pela metade (o campo de data emite 0002 ao digitar 2026)", () => {
    const { aoMudar } = montar({ tipo: "datas", de: null, ate: "2026-12-12" })
    digitar(de(), "0002-12-10")
    expect(aoMudar).not.toHaveBeenCalled()
    expect(screen.queryByText(AVISO)).not.toBeInTheDocument()
    digitar(de(), "2026-12-10")
    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })
  })

  it("clicar de novo em 'Escolher datas' não apaga as datas", async () => {
    const user = userEvent.setup()
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: null })
    await user.click(botao("Escolher datas"))
    expect(aoMudar).not.toHaveBeenCalled()
    expect(de()).toHaveValue("2026-12-10")
  })

  it("os campos acompanham o período aplicado por fora", () => {
    const aoMudar = vi.fn()
    const { rerender } = render(<FiltroDatas valor={{ tipo: "datas", de: "2026-12-10", ate: null }} aoMudar={aoMudar} />)
    rerender(<FiltroDatas valor={{ tipo: "datas", de: "2026-12-01", ate: "2026-12-05" }} aoMudar={aoMudar} />)
    expect(de()).toHaveValue("2026-12-01")
    expect(ate()).toHaveValue("2026-12-05")
  })
})

/**
 * EQ-639 (2026-12-25): com De 10/12 e Até 12/12, digitar "15" no dia do De aplicava 01/12 na primeira tecla
 * e o filtro ficava nele, porque 15/12 já é depois do Até.
 */
describe("FiltroDatas: data digitada pelo teclado", () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  /** Uma tecla no campo de data: o navegador emite um dia inteiro a cada uma. */
  function teclar(campo: HTMLElement, key: string, value: string) {
    fireEvent.keyDown(campo, { key })
    digitar(campo, value)
  }

  it("o dia intermediário não é aplicado: 10, 01, 15 deixa o filtro em 10/12", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })
    teclar(de(), "1", "2026-12-01")
    teclar(de(), "5", "2026-12-15")

    expect(de()).toHaveAccessibleDescription(AVISO)
    vi.advanceTimersByTime(5000)
    fireEvent.blur(de())

    expect(aoMudar).not.toHaveBeenCalled()
  })

  it("aplica uma vez só, o dia final, quando a pessoa para de digitar", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: "2026-12-20" })
    teclar(de(), "1", "2026-12-01")
    vi.advanceTimersByTime(500)
    teclar(de(), "5", "2026-12-15")
    vi.advanceTimersByTime(500)
    expect(aoMudar).not.toHaveBeenCalled()

    act(() => vi.advanceTimersByTime(1000))

    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "datas", de: "2026-12-15", ate: "2026-12-20" })
  })

  it.each([
    ["sair do campo", () => fireEvent.blur(de())],
    ["Enter", () => fireEvent.keyDown(de(), { key: "Enter" })],
  ])("%s aplica na hora, sem repetir depois", (_, terminar) => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: null })
    teclar(de(), "5", "2026-12-05")
    expect(aoMudar).not.toHaveBeenCalled()

    terminar()
    act(() => vi.advanceTimersByTime(5000))

    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "datas", de: "2026-12-05", ate: null })
  })

  it("passar pelo campo com Tab, sem mudar a data, não aplica nada", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: null })
    fireEvent.keyDown(de(), { key: "Tab" })
    fireEvent.blur(de())
    expect(aoMudar).not.toHaveBeenCalled()
  })

  it("um atalho escolhido no meio da digitação vale: a data pendente não volta depois", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: null })
    teclar(de(), "5", "2026-12-05")
    fireEvent.click(botao("Hoje"))
    act(() => vi.advanceTimersByTime(5000))
    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "hoje" })
  })

  it("o dia escolhido no calendário (sem tecla) é aplicado na hora", () => {
    const { aoMudar } = montar({ tipo: "datas", de: "2026-12-10", ate: null })
    digitar(de(), "2026-12-05")
    expect(aoMudar).toHaveBeenCalledExactlyOnceWith({ tipo: "datas", de: "2026-12-05", ate: null })
  })
})
