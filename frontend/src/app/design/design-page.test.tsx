import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it } from "vitest"

import DesignPage from "./page"

describe("/design (vitrine)", () => {
  it("mostra todos os componentes base em seções nomeadas", () => {
    render(<DesignPage />)
    for (const nome of [
      "Button",
      "Input, Textarea e Select",
      "Card",
      "Badge",
      "Avatar",
      "Dialog",
      "Sheet",
      "Tabs",
      "Table",
      "DataGrid",
      "Formulário guiado",
      "Toast",
      "Skeleton",
      "Gráficos",
      "EmptyState",
    ]) {
      expect(screen.getByRole("heading", { name: nome })).toBeInTheDocument()
    }
  })

  it("mostra Progresso, CartaoPergunta e GrupoOpcoes na vitrine", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("progressbar", { name: "Andamento do cadastro" })).toHaveAttribute("aria-valuenow", "3")
    expect(screen.getByRole("group", { name: "Como você recebe dos clientes?" })).toBeInTheDocument()
    const radio = screen.getByRole("radio", { name: "Loja física" })
    await user.click(radio)
    expect(radio).toHaveAttribute("aria-checked", "true")
    expect(screen.getAllByRole("checkbox", { name: "Cartão" }).length).toBeGreaterThan(0)
  })

  it("mostra ListaTextos e BlocoLeitura na vitrine", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("heading", { name: "ListaTextos" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "BlocoLeitura" })).toBeInTheDocument()
    const antes = screen.getAllByRole("textbox", { name: /^Expressão \d+$/ }).length
    await user.click(screen.getByRole("button", { name: "Adicionar expressão" }))
    expect(screen.getAllByRole("textbox", { name: /^Expressão \d+$/ })).toHaveLength(antes + 1)
    expect(screen.getByRole("region", { name: "Prompt do atendimento" })).toBeInTheDocument()
  })

  it("mostra AjudaCampo (? abre e fecha) e Capitulos na vitrine", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("heading", { name: "AjudaCampo" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "Capitulos" })).toBeInTheDocument()
    const lista = screen.getByRole("list", { name: "Capítulos do cadastro" })
    expect(within(lista).getAllByRole("button")).toHaveLength(3)
    expect(within(lista).getByRole("button", { current: "step" })).toBeInTheDocument()
    const botao = screen.getByRole("button", { name: "Ajuda: Prazo de entrega" })
    expect(botao).toHaveAttribute("aria-expanded", "false")
    await user.click(botao)
    expect(botao).toHaveAttribute("aria-expanded", "true")
    const cartao = screen.getByRole("group", { name: "Parcelas sem juros" })
    expect(within(cartao).getByRole("button", { name: "Ajuda: Parcelas sem juros" })).toHaveAttribute("aria-expanded", "false")
  })

  it("mostra BlocoAjuste e PainelAjuste na vitrine", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("heading", { name: "BlocoAjuste" })).toBeInTheDocument()
    expect(screen.getByRole("heading", { name: "PainelAjuste" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Horário da IA, 24h" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "ERP, Com erro" })).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Regras da equipe" })).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Follow-up automático, Ligado" }))
    expect(screen.getByRole("dialog", { name: "Follow-up automático" })).toBeInTheDocument()
    await user.click(screen.getByRole("button", { name: "Voltar" }))
    expect(screen.queryByRole("dialog", { name: "Follow-up automático" })).toBeNull()
  })

  it("exibe as 5 etapas e os donos na vitrine de badges", () => {
    render(<DesignPage />)
    for (const rotulo of ["Novo contato", "Interesse identificado", "Interesse qualificado", "Com o vendedor", "Venda fechada"]) {
      expect(screen.getAllByText(rotulo).length).toBeGreaterThan(0)
    }
  })

  it("alterna entre tema claro e escuro", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    await user.click(screen.getByRole("button", { name: /tema claro/i }))
    expect(document.documentElement).not.toHaveClass("dark")
    await user.click(screen.getByRole("button", { name: /tema escuro/i }))
    expect(document.documentElement).toHaveClass("dark")
  })

  describe("seção Marca", () => {
    function secaoMarca() {
      render(<DesignPage />)
      return within(screen.getByRole("region", { name: "Marca" }))
    }

    it("os subtítulos (h3) da vitrine usam a fonte de títulos da marca", () => {
      const marca = secaoMarca()
      for (const h of marca.getAllByRole("heading", { level: 3 })) expect(h).toHaveClass("font-heading")
    })

    it("abre a vitrine, antes dos componentes base", () => {
      render(<DesignPage />)
      const titulos = screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)
      expect(titulos[0]).toBe("Marca")
      expect(titulos.indexOf("Marca")).toBeLessThan(titulos.indexOf("Button"))
    })

    it("mostra o logo completo e compacto, o selo e o símbolo nos tamanhos", () => {
      const marca = secaoMarca()
      // completo, compacto e selo: cada um é um único role="img" "EquAItor"
      expect(marca.getAllByRole("img", { name: "EquAItor" }).length).toBeGreaterThanOrEqual(3)
      expect(marca.getByText(/feito com/i)).toBeInTheDocument()
      for (const tamanho of ["xs", "sm", "md", "lg"]) {
        expect(marca.getByText(new RegExp(`^${tamanho} · \\d+ px$`))).toBeInTheDocument()
      }
    })

    it("mostra o símbolo em gradiente e em uma cor só, a linha do eixo e o horizonte", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Linha do eixo e horizonte" })).toBeInTheDocument()
      expect(document.querySelectorAll("[data-slot='linha-eixo']").length).toBeGreaterThan(0)
      expect(document.querySelectorAll("[data-slot='horizonte']").length).toBeGreaterThan(0)
      // o logo com descritor do produto
      expect(marca.getByText("Atendimento")).toBeInTheDocument()
      expect(marca.getByText("tom marca")).toBeInTheDocument()
      expect(marca.getByText("tom atual")).toBeInTheDocument()
    })

    it("mostra a arte do eixo, decorativa, sobre fundo escuro", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Arte do eixo" })).toBeInTheDocument()
      const arte = document.querySelector("[data-slot='arte-eixo']")
      expect(arte).not.toBeNull()
      expect(arte).toHaveAttribute("aria-hidden", "true")
      expect(arte!.closest(".dark")).not.toBeNull()
    })

    it("mostra a paleta oficial: Purple, Axis Cyan, Preto e Claro, com a proporção", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Paleta oficial" })).toBeInTheDocument()
      for (const nome of ["Purple", "Axis Cyan", "Preto", "Claro"]) {
        expect(marca.getByText(nome)).toBeInTheDocument()
      }
      for (const antigo of ["Deep Space", "Graphite", "Ice"]) {
        expect(marca.queryByText(antigo)).toBeNull()
      }
      expect(marca.getByText(/65% base/)).toBeInTheDocument()
      for (const token of ["--eixo-de", "--eixo-ate"]) {
        expect(marca.getByText(token)).toBeInTheDocument()
      }
    })

    it("mostra a regra do gradiente e o escopo escuro local", () => {
      const marca = secaoMarca()
      expect(marca.getByText(/gradiente só na marca e na IA/i)).toBeInTheDocument()
      expect(marca.getByText(/escopo escuro/i)).toBeInTheDocument()
    })

    it("mostra a paleta da marca separada da funcional, com os tokens", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Paleta da marca" })).toBeInTheDocument()
      expect(marca.getByRole("heading", { name: "Paleta funcional" })).toBeInTheDocument()
      for (const token of ["--brand", "--ia", "--ia-muted", "--success", "--warning", "--danger", "--stage-com-vendedor", "--chart-1"]) {
        expect(marca.getByText(token)).toBeInTheDocument()
      }
    })

    it("mostra as duas famílias tipográficas: Axiforma e Geist Mono", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Tipografia" })).toBeInTheDocument()
      for (const familia of ["Axiforma", "Geist Mono"]) {
        expect(marca.getByText(familia)).toBeInTheDocument()
      }
      for (const antiga of ["Sora", "Inter"]) {
        expect(marca.queryByText(antiga)).toBeNull()
      }
    })

    it("mostra a frase da marca e o logo com ®, sem a frase antiga", () => {
      const marca = secaoMarca()
      expect(marca.getByText(/Inteligência de negócio através de IA\./)).toBeInTheDocument()
      expect(marca.queryByText(/no seu eixo/)).toBeNull()
      expect(document.querySelector("[data-slot='registro']")).not.toBeNull()
    })

    it("mostra a assinatura da IA: badge e balão com o símbolo, e o vendedor sem", () => {
      const marca = secaoMarca()
      expect(marca.getByRole("heading", { name: "Assinatura da IA" })).toBeInTheDocument()
      const ia = marca.getByText("IA", { selector: "[data-dono='ia']" })
      expect(ia.querySelector("[data-slot='simbolo-equador']")).not.toBeNull()
      const vendedor = marca.getByText("Vendedor", { selector: "[data-dono='vendedor']" })
      expect(vendedor.querySelector("[data-slot='simbolo-equador']")).toBeNull()
      const baloes = marca.getAllByTestId("balao")
      expect(baloes.some((b) => b.querySelector("[data-slot='simbolo-equador']"))).toBe(true)
      expect(baloes.some((b) => !b.querySelector("[data-slot='simbolo-equador']"))).toBe(true)
    })
  })

  it("mostra FiltroDatas na vitrine, com os campos de data ao escolher datas", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("heading", { name: "FiltroDatas" })).toBeInTheDocument()
    const grupo = screen.getByRole("group", { name: "Período de exemplo" })
    await user.click(within(grupo).getByRole("button", { name: "Escolher datas" }))
    expect(screen.getByLabelText("De")).toHaveAttribute("type", "date")
    expect(screen.getByLabelText("Até")).toHaveAttribute("type", "date")
  })

  it("mostra TrilhaEtapas na vitrine", async () => {
    const user = userEvent.setup()
    render(<DesignPage />)
    expect(screen.getByRole("heading", { name: "TrilhaEtapas" })).toBeInTheDocument()
    const trilha = screen.getByRole("navigation", { name: "Etapas do cadastro" })
    expect(within(trilha).getByRole("button", { current: "step" })).toHaveTextContent("Agora")
    expect(within(trilha).getByText("3 de 10 prontas")).toBeInTheDocument()
    await user.click(within(trilha).getByRole("button", { name: /Taxas/ }))
    expect(within(trilha).getByRole("button", { current: "step" })).toHaveTextContent("Taxas")
  })
})
