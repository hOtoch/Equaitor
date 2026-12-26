import { render, screen, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { describe, expect, it, vi } from "vitest"

import { CARD_JOAO, DETALHE_M13, DETALHE_MARIA, MENSAGENS_MARIA, RESUMO_API, detalhe } from "./fixtures"
import { PainelFicha } from "./painel-ficha"

const sessao = vi.hoisted(() => ({ podeAgir: true, podeResetar: true }))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
  usePodeResetar: () => sessao.podeResetar,
}))

const SECOES_NOVAS = ["Sobre o cliente", "Orçamento e uso", "Entrega ou retirada", "Recontato", "Indicações"]

describe("PainelFicha: seções do M13", () => {
  it("mostra registro, perfil e tratamento do cliente", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const perfil = screen.getByRole("group", { name: "Perfil do cliente" })
    expect(within(perfil).getByText("Tom informal")).toBeInTheDocument()
    expect(within(perfil).getByText("Perfil direto")).toBeInTheDocument()
    expect(within(perfil).getByText("Tratamento: você")).toBeInTheDocument()
  })

  it("mostra orçamento e uso", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Orçamento e uso" })
    expect(within(secao).getByText(/3\.500,00/)).toBeInTheDocument()
    expect(within(secao).getByText("fotos e redes sociais")).toBeInTheDocument()
  })

  it("mostra a retirada na loja com dia e horário", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Entrega ou retirada" })
    expect(within(secao).getByText("Retirada na loja")).toBeInTheDocument()
    expect(within(secao).getByText("sábado, 28/11, às 10h")).toBeInTheDocument()
    expect(within(secao).queryByText("Endereço da entrega")).not.toBeInTheDocument()
  })

  it("mostra a entrega por motoboy com o endereço e o horário a combinar", () => {
    const motoboy = detalhe({
      card: CARD_JOAO,
      retirada: {
        modo: "motoboy",
        descricao: "Entrega por motoboy: dia e horário a combinar com o vendedor, em Rua A, 10",
        quando: "dia e horário a combinar com o vendedor",
        a_combinar: true,
        data: null,
        hora: null,
        periodo: null,
        endereco: "Rua A, 10",
        horario_a_confirmar: false,
      },
    })
    render(<PainelFicha detalhe={motoboy} />)

    const secao = screen.getByRole("region", { name: "Entrega ou retirada" })
    expect(within(secao).getByText("Entrega por motoboy")).toBeInTheDocument()
    expect(within(secao).getByText("dia e horário a combinar com o vendedor")).toBeInTheDocument()
    expect(within(secao).getByText("Rua A, 10")).toBeInTheDocument()
  })

  it("mostra o recontato com data, motivo e decisor", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Recontato" })
    expect(within(secao).getByText("15/12/2026")).toBeInTheDocument()
    expect(within(secao).getByText("Pediu para falar depois")).toBeInTheDocument()
    expect(within(secao).getByText("Não, outra pessoa decide")).toBeInTheDocument()
    expect(within(secao).queryByText(/prevista pela data da compra/)).not.toBeInTheDocument()
  })

  it("indica quando a data do recontato foi derivada da compra futura", () => {
    const derivado = detalhe({ card: CARD_JOAO, recontato_em: "2027-01-15", data_retorno: null })
    render(<PainelFicha detalhe={derivado} />)

    const secao = screen.getByRole("region", { name: "Recontato" })
    expect(within(secao).getByText("15/01/2027")).toBeInTheDocument()
    expect(within(secao).getByText(/prevista pela data da compra/)).toBeInTheDocument()
  })

  it("lista as indicações com nome e telefone formatado", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Indicações" })
    const itens = within(secao).getAllByRole("listitem")
    expect(itens).toHaveLength(2)
    expect(itens[0]).toHaveTextContent("Carlos Lima")
    expect(itens[0]).toHaveTextContent("(11) 98888-7777")
    expect(itens[1]).toHaveTextContent("Dani")
    expect(itens[1]).toHaveTextContent("(21) 3333-4444")
  })

  it("lead antigo sem os campos novos: nenhuma seção nova aparece e nada quebra", () => {
    render(<PainelFicha detalhe={DETALHE_MARIA} />)

    for (const nome of SECOES_NOVAS) {
      expect(screen.queryByRole("region", { name: nome })).not.toBeInTheDocument()
    }
    expect(screen.queryByRole("group", { name: "Perfil do cliente" })).not.toBeInTheDocument()
    expect(screen.getByText("Ficha")).toBeInTheDocument()
  })

  it("campo ausente: só aparecem as seções com dados", () => {
    const soIndicacao = detalhe({ card: CARD_JOAO, indicacoes: [{ nome: "Carlos", telefone: "11988887777" }] })
    render(<PainelFicha detalhe={soIndicacao} />)

    expect(screen.getByRole("region", { name: "Indicações" })).toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Recontato" })).not.toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Entrega ou retirada" })).not.toBeInTheDocument()
    expect(screen.queryByRole("region", { name: "Orçamento e uso" })).not.toBeInTheDocument()
  })

  it("decisor desconhecido e perfil indefinido não viram seção nem badge", () => {
    const vazio = detalhe({ card: CARD_JOAO, decisor: "desconhecido", perfil_cliente: "indefinido" })
    render(<PainelFicha detalhe={vazio} />)

    expect(screen.queryByRole("region", { name: "Recontato" })).not.toBeInTheDocument()
    expect(screen.queryByRole("group", { name: "Perfil do cliente" })).not.toBeInTheDocument()
  })

  it("sem lojaId não oferece o rastro", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    expect(screen.queryByRole("button", { name: "Ver rastro" })).not.toBeInTheDocument()
  })
})

describe("PainelFicha: sobre o cliente", () => {
  it("mostra Sobre o cliente", () => {
    render(<PainelFicha detalhe={DETALHE_M13} />)

    const secao = screen.getByRole("region", { name: "Sobre o cliente" })
    const itens = within(secao).getAllByRole("listitem")
    expect(itens.map((i) => i.textContent)).toEqual([
      "Para quem: pra minha filha",
      "Motivo: o meu atual trava muito",
      "Ocasião: aniversário dela no sábado",
      "Preferência: não gosto de celular grande",
    ])
  })

  it("tipo desconhecido mostra só o texto, sem rótulo", () => {
    const novo = detalhe({ card: CARD_JOAO, fatos_cliente: [{ tipo: "outro_tipo", texto: "trabalho na rua" }] })
    render(<PainelFicha detalhe={novo} />)

    const secao = screen.getByRole("region", { name: "Sobre o cliente" })
    expect(within(secao).getByRole("listitem").textContent).toBe("trabalho na rua")
  })

  it("sem fatos, sem quadro", () => {
    render(<PainelFicha detalhe={detalhe({ card: CARD_JOAO, fatos_cliente: [] })} />)

    expect(screen.queryByRole("region", { name: "Sobre o cliente" })).not.toBeInTheDocument()
  })
})

describe("PainelFicha: resumo do handoff", () => {
  it("o título leva o símbolo em gradiente (tom marca) e 'Preparado pela IA'", () => {
    render(
      <PainelFicha detalhe={{ ...structuredClone(DETALHE_MARIA), handoff_solicitado: true, motivo_handoff: "x" }} />,
    )
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText("Preparado pela IA")).toBeInTheDocument()
    const simbolo = resumo.querySelector('[data-slot="simbolo-equador"]')
    expect(simbolo).not.toBeNull()
    expect(simbolo).not.toHaveClass("text-ia")
    expect(simbolo?.querySelector("linearGradient")).not.toBeNull()
  })
})

describe("PainelFicha: resumo do passe em três linhas", () => {
  const comResumo = (parcial = {}) => ({
    ...structuredClone(DETALHE_MARIA),
    handoff_solicitado: true,
    resumo_handoff: { ...RESUMO_API, ...parcial },
  })
  const resumo = () => screen.getByRole("region", { name: "Resumo do handoff" })

  it("mostra Quer, Troca e Paga com os valores e o Próximo passo em destaque", () => {
    render(<PainelFicha detalhe={comResumo()} />)
    const r = resumo()
    expect(within(r).getByText("Quer")).toBeVisible()
    expect(within(r).getByText("iPhone 16 128GB")).toBeVisible()
    expect(within(r).getByText("Troca")).toBeVisible()
    expect(within(r).getByText(/iPhone 13 128GB/)).toBeVisible()
    expect(within(r).getByText("Paga")).toBeVisible()
    expect(within(r).getByText(/Cartão de crédito em 12x Mastercard/)).toBeVisible()
    expect(within(r).getByText("Próximo passo")).toBeVisible()
    expect(within(r).getByText("bandeira do cartão")).toBeVisible()
  })

  it("sem proposta, Paga usa o pagamento", () => {
    render(<PainelFicha detalhe={comResumo({ proposta: null, valor_proposta: null })} />)
    expect(within(resumo()).getByText("crédito, 12x, bandeira mastercard")).toBeVisible()
  })

  it("sem troca, Troca mostra 'Sem troca'", () => {
    render(<PainelFicha detalhe={comResumo({ troca: null, valor_troca: null, troca_status: "sem_troca" })} />)
    expect(within(resumo()).getByText("Sem troca")).toBeVisible()
  })

  it("sem resumo da API, usa a ficha e 'Sem troca' quando o cliente não tem troca", () => {
    const d = structuredClone(DETALHE_MARIA)
    d.handoff_solicitado = true
    d.motivo_handoff = "x"
    d.ficha = { ...d.ficha, tem_troca: false }
    render(<PainelFicha detalhe={d} />)
    expect(within(resumo()).getByText("Sem troca")).toBeVisible()
  })

  it("sem pendências, o Próximo passo mostra o passo padrão", () => {
    render(<PainelFicha detalhe={comResumo({ pendencias: [] })} />)
    const r = resumo()
    expect(within(r).getByText("Próximo passo")).toBeVisible()
    expect(within(r).getByText("Fechar a venda com o cliente")).toBeVisible()
  })

  it("com o bloco fechado, motivo, observações e últimas mensagens não aparecem; ao abrir Ver detalhes, aparecem", async () => {
    const user = userEvent.setup()
    render(<PainelFicha detalhe={{ ...comResumo(), mensagens: MENSAGENS_MARIA }} />)
    const r = resumo()
    expect(within(r).getByText("Ver detalhes")).toBeVisible()
    expect(within(r).getByText("Cliente quer fechar a compra")).not.toBeVisible()
    expect(within(r).getByText("Cliente decidido, quer parcelar e fechar ainda hoje.")).not.toBeVisible()
    expect(within(r).getByText("Últimas mensagens")).not.toBeVisible()
    await user.click(within(r).getByText("Ver detalhes"))
    expect(within(r).getByText("Cliente quer fechar a compra")).toBeVisible()
    expect(within(r).getByText("Cliente decidido, quer parcelar e fechar ainda hoje.")).toBeVisible()
    expect(within(r).getByText("Últimas mensagens")).toBeVisible()
  })

  it("o bloco não tem mais de uma frase de apoio visível", () => {
    render(<PainelFicha detalhe={comResumo()} />)
    const visiveis = Array.from(resumo().querySelectorAll("p")).filter((p) => !p.closest("details"))
    const frases = visiveis.flatMap((p) => (p.textContent ?? "").split(/[.!?](?:\s|$)/).filter((f) => f.trim()))
    expect(frases.length).toBeLessThanOrEqual(1)
  })
})

describe("PainelFicha: resetar conversa", () => {
  it("o lojista vê 'Resetar conversa'; o admin (só leitura) não", () => {
    sessao.podeAgir = true
    const { unmount } = render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.getByRole("button", { name: "Resetar conversa" })).toBeInTheDocument()
    unmount()

    sessao.podeAgir = false
    render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
    expect(screen.getByText("Ficha")).toBeInTheDocument()
    sessao.podeAgir = true
  })

  it("o vendedor não vê 'Resetar conversa'; o gerente vê", () => {
    sessao.podeResetar = false
    const { unmount } = render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
    expect(screen.getByText("Ficha")).toBeInTheDocument()
    unmount()

    sessao.podeResetar = true
    render(<PainelFicha detalhe={DETALHE_MARIA} onResetar={() => {}} />)
    expect(screen.getByRole("button", { name: "Resetar conversa" })).toBeInTheDocument()
  })
})

describe("PainelFicha: conversa do Simulador (spec 081)", () => {
  const com = (canal: string) => detalhe({ card: { ...CARD_JOAO, canal: canal as "webchat" | "whatsapp" } })

  it("não oferece resetar, mesmo para o gerente", () => {
    render(<PainelFicha detalhe={com("webchat")} onResetar={vi.fn()} />)
    expect(screen.queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
    expect(screen.queryByText("Recomeçar do zero")).not.toBeInTheDocument()
  })

  it("conversa de cliente continua com o reset", () => {
    render(<PainelFicha detalhe={com("whatsapp")} onResetar={vi.fn()} />)
    expect(screen.getByRole("button", { name: "Resetar conversa" })).toBeInTheDocument()
  })
})
