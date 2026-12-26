import { render, screen } from "@testing-library/react"
import { describe, expect, it } from "vitest"

import { MessageBubble } from "./message-bubble"

const HORA = new Date(2026, 10, 20, 15, 30)

describe("MessageBubble", () => {
  it("mostra o texto e o horário em pt-BR", () => {
    render(<MessageBubble lado="cliente" tipo="texto" texto="Oi, tem iPhone 16?" horario={HORA} />)
    expect(screen.getByText("Oi, tem iPhone 16?")).toBeInTheDocument()
    expect(screen.getByText("15:30")).toBeInTheDocument()
  })

  it("alinha à direita as mensagens de quem vê (perspectiva) e à esquerda as do outro lado", () => {
    const { rerender } = render(
      <MessageBubble lado="cliente" tipo="texto" texto="x" perspectiva="cliente" />,
    )
    expect(screen.getByTestId("balao")).toHaveAttribute("data-alinhamento", "direita")
    rerender(<MessageBubble lado="atendente" tipo="texto" texto="x" perspectiva="cliente" />)
    expect(screen.getByTestId("balao")).toHaveAttribute("data-alinhamento", "esquerda")
    rerender(<MessageBubble lado="cliente" tipo="texto" texto="x" />)
    expect(screen.getByTestId("balao")).toHaveAttribute("data-alinhamento", "esquerda")
    rerender(<MessageBubble lado="atendente" tipo="texto" texto="x" />)
    expect(screen.getByTestId("balao")).toHaveAttribute("data-alinhamento", "direita")
  })

  it("renderiza imagem com texto alternativo", () => {
    render(<MessageBubble lado="cliente" tipo="imagem" midiaUrl="http://api/midias/a.png" />)
    const img = screen.getByRole("img", { name: /imagem enviada/i })
    expect(img).toHaveAttribute("src", "http://api/midias/a.png")
  })

  it("renderiza áudio com controles nativos", () => {
    const { container } = render(
      <MessageBubble lado="atendente" tipo="audio" midiaUrl="http://api/midias/a.webm" />,
    )
    const audio = container.querySelector("audio")
    expect(audio).not.toBeNull()
    expect(audio).toHaveAttribute("controls")
    expect(audio).toHaveAttribute("src", "http://api/midias/a.webm")
  })

  it("mostra a transcrição abaixo do player de áudio", () => {
    render(
      <MessageBubble
        lado="cliente"
        tipo="audio"
        midiaUrl="http://api/midias/a.ogg"
        transcricao="tem iphone 16 de 128?"
      />,
    )
    expect(screen.getByTestId("transcricao")).toHaveTextContent("Transcrição: tem iphone 16 de 128?")
  })

  it("não mostra transcrição em mensagem que não é áudio nem quando está vazia", () => {
    const { rerender } = render(<MessageBubble lado="cliente" tipo="texto" texto="oi" transcricao="x" />)
    expect(screen.queryByTestId("transcricao")).toBeNull()
    rerender(<MessageBubble lado="cliente" tipo="audio" midiaUrl="http://api/midias/a.ogg" transcricao={null} />)
    expect(screen.queryByTestId("transcricao")).toBeNull()
  })

  it("identifica o autor quando informado e sinaliza erro de envio", () => {
    render(
      <MessageBubble lado="atendente" tipo="texto" texto="oi" autor="Atendente" erro="Não enviada" />,
    )
    expect(screen.getByText("Atendente")).toBeInTheDocument()
    expect(screen.getByText("Não enviada")).toBeInTheDocument()
  })

  describe("negrito do WhatsApp (*texto*)", () => {
    it("renderiza *texto* como negrito, sem mostrar os asteriscos", () => {
      render(
        <MessageBubble
          lado="atendente"
          tipo="texto"
          texto="O iPhone 15 sai por *R$ 4.830,00* à vista. Prefere assim?"
        />,
      )
      const negrito = screen.getByText("R$ 4.830,00")
      expect(negrito.tagName).toBe("STRONG")
      const balao = screen.getByTestId("balao")
      expect(balao).toHaveTextContent("O iPhone 15 sai por R$ 4.830,00 à vista. Prefere assim?")
      expect(balao.textContent).not.toContain("*")
    })

    it("aceita o destaque no começo e no fim do texto e mais de um por mensagem", () => {
      render(<MessageBubble lado="atendente" tipo="texto" texto="*iPhone 16* na cor preta, *128GB*" />)
      expect(screen.getByText("iPhone 16").tagName).toBe("STRONG")
      expect(screen.getByText("128GB").tagName).toBe("STRONG")
    })

    it("mantém os asteriscos quando não há par de destaque (como o WhatsApp)", () => {
      render(<MessageBubble lado="cliente" tipo="texto" texto="2*3*4 e * solto e *com espaço *" />)
      expect(screen.getByTestId("balao")).toHaveTextContent("2*3*4 e * solto e *com espaço *")
      expect(screen.getByTestId("balao").querySelector("strong")).toBeNull()
    })

    it("não interpreta HTML do texto (nada de marcação injetada)", () => {
      render(<MessageBubble lado="cliente" tipo="texto" texto="<b>oi</b> *ok*" />)
      const balao = screen.getByTestId("balao")
      expect(balao).toHaveTextContent("<b>oi</b> ok")
      expect(balao.querySelectorAll("strong")).toHaveLength(1)
      expect(balao.querySelector("b")).toBeNull()
    })

    it("mantém a quebra de linha do texto", () => {
      render(<MessageBubble lado="atendente" tipo="texto" texto={"linha 1\n*linha 2*"} />)
      const paragrafo = screen.getByText("linha 2").closest("p")
      expect(paragrafo).toHaveClass("whitespace-pre-wrap")
      expect(paragrafo?.textContent).toBe("linha 1\nlinha 2")
    })
  })

  it("com origem 'ia' mostra o símbolo em gradiente (tom marca) junto do autor", () => {
    const { container } = render(
      <MessageBubble lado="atendente" tipo="texto" texto="oi" autor="IA" origem="ia" />,
    )
    const simbolo = container.querySelector('[data-slot="simbolo-equador"]')
    expect(simbolo).not.toBeNull()
    expect(simbolo).not.toHaveClass("text-ia")
    expect(simbolo?.querySelector("linearGradient")).not.toBeNull()
    expect(simbolo?.querySelector("path")?.getAttribute("fill")).toMatch(/^url\(#/)
    expect(screen.getByText("IA")).toBeInTheDocument()
  })

  it("o símbolo da IA fica num chip bg-card, para o gradiente não ficar sobre o fundo do balão", () => {
    for (const perspectiva of ["atendente", "cliente"] as const) {
      const { container, unmount } = render(
        <MessageBubble lado="atendente" tipo="texto" texto="oi" autor="IA" origem="ia" perspectiva={perspectiva} />,
      )
      const simbolo = container.querySelector('[data-slot="simbolo-equador"]')
      expect(simbolo?.closest(".bg-card")).not.toBeNull()
      expect(simbolo?.closest(".bg-card")).toHaveClass("rounded-full")
      unmount()
    }
  })

  it("com origem 'ia' e sem autor, o símbolo continua e o balão avisa 'IA' a leitores de tela", () => {
    const { container } = render(<MessageBubble lado="atendente" tipo="texto" texto="oi" origem="ia" />)
    expect(container.querySelector('[data-slot="simbolo-equador"]')).not.toBeNull()
    expect(screen.getByText("IA")).toHaveClass("sr-only")
  })

  it("com origem 'pessoa' ou sem origem não tem símbolo da IA", () => {
    const { container, rerender } = render(
      <MessageBubble lado="atendente" tipo="texto" texto="oi" autor="Vendedor" origem="pessoa" />,
    )
    expect(container.querySelector('[data-slot="simbolo-equador"]')).toBeNull()
    expect(container.querySelector(".text-ia")).toBeNull()
    rerender(<MessageBubble lado="cliente" tipo="texto" texto="oi" />)
    expect(container.querySelector('[data-slot="simbolo-equador"]')).toBeNull()
  })

  it("destaque: além da cor, escreve o motivo no balão, lido também pelo leitor de tela", () => {
    const { rerender } = render(<MessageBubble lado="atendente" tipo="texto" texto="oi" destaque="Mensagem apontada" />)
    const rotulo = screen.getByText("Mensagem apontada")
    expect(rotulo.closest('[aria-hidden="true"]')).toBeNull()
    expect(screen.getByTestId("balao")).toContainElement(rotulo)
    expect(screen.getByTestId("balao")).toHaveAttribute("data-destaque", "true")
    expect(screen.getByText("oi").parentElement).toHaveClass("ring-2", "ring-warning")

    rerender(<MessageBubble lado="atendente" tipo="texto" texto="oi" />)
    expect(screen.queryByText("Mensagem apontada")).not.toBeInTheDocument()
    expect(screen.getByTestId("balao")).not.toHaveAttribute("data-destaque")
    expect(screen.getByText("oi").parentElement).not.toHaveClass("ring-2")
  })
})
