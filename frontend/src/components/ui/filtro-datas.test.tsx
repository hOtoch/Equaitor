import { fireEvent, render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { describe, expect, it, vi } from "vitest"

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
