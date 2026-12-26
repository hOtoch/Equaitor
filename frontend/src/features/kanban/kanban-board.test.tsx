import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import type { DndContextProps } from "@dnd-kit/core"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import type { EventoPainel } from "@/lib/api"
import type { Periodo } from "@/lib/periodo"

import { CARD_A, CARD_B, CARD_C, LEAD_A, LEAD_B, LEAD_C, VENDEDOR_ANA, card, colunas } from "./fixtures"
import { KanbanBoard } from "./kanban-board"

const mocks = vi.hoisted(() => ({
  GET: vi.fn(),
  POST: vi.fn(),
  assinar: vi.fn(),
  toast: { erro: vi.fn(), aviso: vi.fn(), sucesso: vi.fn(), info: vi.fn(), fechar: vi.fn() },
  dnd: { props: null as DndContextProps | null },
  sessao: { podeAgir: true },
}))

vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => mocks.sessao.podeAgir,
}))

vi.mock("@/lib/api", async (importOriginal) => {
  const real = await importOriginal<typeof import("@/lib/api")>()
  return { ...real, api: { GET: mocks.GET, POST: mocks.POST }, assinarEventosLoja: mocks.assinar }
})

vi.mock("@/components/ui/toast", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/toast")>()),
  useToast: () => mocks.toast,
}))

vi.mock("@dnd-kit/core", async (importOriginal) => {
  const real = await importOriginal<typeof import("@dnd-kit/core")>()
  return {
    ...real,
    DndContext: (props: DndContextProps) => {
      mocks.dnd.props = props
      return <real.DndContext {...props} />
    },
  }
})

const LOJA = "00000000-0000-4000-8000-00000000de30"
let emitir: (e: EventoPainel) => void

function carregar(cards = [CARD_A, CARD_B, CARD_C]) {
  mocks.GET.mockResolvedValue({ data: { etapas: colunas(cards) } })
}

async function abrir() {
  render(<KanbanBoard lojaId={LOJA} />)
  await screen.findByText("Maria Souza")
}

function soltar(leadId: string, etapa: string) {
  return act(async () => {
    const active = { id: leadId } as never
    mocks.dnd.props?.onDragStart?.({ active } as never)
    mocks.dnd.props?.onDragEnd?.({ active, over: { id: etapa } } as never)
  })
}

beforeEach(() => {
  vi.clearAllMocks()
  mocks.sessao.podeAgir = true
  mocks.assinar.mockImplementation((_loja: string, cb: (e: EventoPainel) => void) => {
    emitir = cb
    return vi.fn()
  })
  carregar()
})

describe("KanbanBoard", () => {
  it("sem tempo real, o aviso fica em texto neutro com o ícone em amarelo (warning)", async () => {
    mocks.assinar.mockImplementation((_loja: string, _cb: unknown, opcoes?: { onErro?: () => void }) => {
      opcoes?.onErro?.()
      return vi.fn()
    })
    await abrir()
    const aviso = await screen.findByRole("status")
    expect(aviso).toHaveTextContent("Tempo real indisponível")
    expect(aviso).toHaveClass("text-muted-foreground")
    expect(aviso.querySelector("svg")).toHaveClass("text-warning")
  })

  it("mostra carregamento e depois as 5 colunas com contagem", async () => {
    await abrir()
    expect(mocks.GET).toHaveBeenCalledWith("/lojas/{loja_id}/leads", { params: { path: { loja_id: LOJA } } })
    for (const nome of [
      "Novo contato",
      "Interesse identificado",
      "Interesse qualificado",
      "Com o vendedor",
      "Venda fechada",
    ]) {
      expect(screen.getByRole("region", { name: new RegExp(`^${nome}`) })).toBeInTheDocument()
    }
    const novo = screen.getByRole("region", { name: /^Novo contato/ })
    expect(within(novo).getByText("1")).toBeInTheDocument()
  })

  it("card mostra nome, telefone, aparelho, valor, dono e tempo na etapa", async () => {
    await abrir()
    const card = screen.getByRole("group", { name: /Maria Souza/ })
    expect(within(card).getByText("5511988887777")).toBeInTheDocument()
    expect(within(card).getByText("iPhone 13 128GB")).toBeInTheDocument()
    expect(within(card).getByText(/R\$\s3\.499,90/)).toBeInTheDocument()
    expect(within(card).getByText("IA")).toBeInTheDocument()
    expect(within(card).getByText(/^há /)).toBeInTheDocument()
    expect(within(card).getByRole("link", { name: "Maria Souza" })).toHaveAttribute(
      "href",
      `/conversas?lead=${LEAD_A}`,
    )
    const joao = screen.getByRole("group", { name: /João Lima/ })
    expect(within(joao).getByText("Vendedor")).toBeInTheDocument()
    expect(within(joao).getByText("Ana Paula")).toBeInTheDocument()
  })

  it("lead do chat web mostra 'Chat web' em vez do id da sessão", async () => {
    const sessao = "78920b7f01d641f5984b1ec66b8426aa"
    carregar([CARD_A, { ...CARD_C, nome: null, telefone: sessao, canal: "webchat" }])
    await abrir()
    const card = screen.getByRole("group", { name: "Visitante do chat web" })
    expect(within(card).getByText("Chat web")).toBeInTheDocument()
    expect(screen.queryByText(sessao)).not.toBeInTheDocument()
  })

  it("estado vazio por coluna", async () => {
    carregar([CARD_A])
    await abrir()
    const col = screen.getByRole("region", { name: /^Venda fechada/ })
    expect(within(col).getByText("Nenhum cliente")).toBeInTheDocument()
  })

  it("erro ao carregar mostra aviso com botão para tentar de novo", async () => {
    mocks.GET.mockResolvedValueOnce({ error: { erros: [{ caminho: "", mensagem: "Falhou." }] } })
    render(<KanbanBoard lojaId={LOJA} />)
    await userEvent.click(await screen.findByRole("button", { name: "Tentar de novo" }))
    expect(await screen.findByText("Maria Souza")).toBeInTheDocument()
  })

  it("evento SSE EtapaMudou move o card de coluna sozinho", async () => {
    await abrir()
    expect(mocks.assinar).toHaveBeenCalledWith(LOJA, expect.any(Function), expect.anything())
    act(() =>
      emitir({
        evento: "EtapaMudou",
        lead_id: LEAD_A,
        de: "novo_contato",
        para: "interesse_identificado",
        ator: "ia",
        motivo: "x",
        em: new Date().toISOString(),
      } as EventoPainel),
    )
    const destino = screen.getByRole("region", { name: /^Interesse identificado/ })
    expect(within(destino).getByText("Maria Souza")).toBeInTheDocument()
    const origem = screen.getByRole("region", { name: /^Novo contato/ })
    expect(within(origem).queryByText("Maria Souza")).not.toBeInTheDocument()
  })

  it("evento de lead desconhecido recarrega a lista", async () => {
    await abrir()
    carregar([CARD_A, CARD_B, CARD_C, { ...CARD_A, id: "novo-lead", nome: "Pedro Novo" }])
    act(() => emitir({ evento: "MensagemNova", lead_id: "novo-lead" } as unknown as EventoPainel))
    expect(await screen.findByText("Pedro Novo")).toBeInTheDocument()
  })

  it("DonoMudou atualiza o dono do card", async () => {
    await abrir()
    act(() =>
      emitir({
        evento: "DonoMudou",
        lead_id: LEAD_A,
        dono: `vendedor:${VENDEDOR_ANA}`,
        vendedor_id: VENDEDOR_ANA,
        em: new Date().toISOString(),
      } as EventoPainel),
    )
    const card = screen.getByRole("group", { name: /Maria Souza/ })
    expect(within(card).getByText("Vendedor")).toBeInTheDocument()
    expect(within(card).getByText("Ana Paula")).toBeInTheDocument()
  })

  it("arrasto permitido move o card na hora e confirma na API", async () => {
    mocks.POST.mockResolvedValue({ data: { ...CARD_A, etapa: "com_o_vendedor" } })
    await abrir()
    await soltar(LEAD_A, "com_o_vendedor")
    const destino = screen.getByRole("region", { name: /^Com o vendedor/ })
    expect(within(destino).getByText("Maria Souza")).toBeInTheDocument()
    expect(mocks.POST).toHaveBeenCalledWith("/lojas/{loja_id}/leads/{lead_id}/etapa", {
      params: { path: { loja_id: LOJA, lead_id: LEAD_A } },
      body: { etapa: "com_o_vendedor" },
    })
    expect(mocks.toast.erro).not.toHaveBeenCalled()
  })

  it("admin (só leitura): soltar o card não move nem chama a API, e o card não é arrastável", async () => {
    mocks.sessao.podeAgir = false
    await abrir()
    const card = screen.getByRole("group", { name: /Maria Souza/ })
    expect(card).not.toHaveAttribute("aria-roledescription")
    expect(card).not.toHaveClass("cursor-grab")
    expect(within(card).getByRole("link", { name: /Maria Souza/ })).toHaveAttribute("href", `/conversas?lead=${LEAD_A}`)

    await soltar(LEAD_A, "com_o_vendedor")

    const origem = screen.getByRole("region", { name: /^Novo contato/ })
    expect(within(origem).getByText("Maria Souza")).toBeInTheDocument()
    expect(mocks.POST).not.toHaveBeenCalled()
  })

  it("soltar na mesma coluna não faz nada", async () => {
    await abrir()
    await soltar(LEAD_A, "novo_contato")
    expect(mocks.POST).not.toHaveBeenCalled()
    expect(mocks.toast.erro).not.toHaveBeenCalled()
  })

  it("arrasto proibido (venda fechada): card volta, avisa e não chama a API", async () => {
    await abrir()
    act(() => {
      mocks.dnd.props?.onDragStart?.({ active: { id: LEAD_C } } as never)
      mocks.dnd.props?.onDragOver?.({ active: { id: LEAD_C }, over: { id: "novo_contato" } } as never)
    })
    const alvo = screen.getByRole("region", { name: /^Novo contato/ })
    expect(within(alvo).getByText("Venda fechada é uma etapa final.")).toBeInTheDocument()
    await soltar(LEAD_C, "novo_contato")
    expect(mocks.POST).not.toHaveBeenCalled()
    expect(mocks.toast.erro).toHaveBeenCalledWith("Venda fechada é uma etapa final.")
    const origem = screen.getByRole("region", { name: /^Venda fechada/ })
    expect(within(origem).getByText("Carla Dias")).toBeInTheDocument()
    expect(within(screen.getByRole("region", { name: /^Novo contato/ })).queryByText("Carla Dias")).toBeNull()
    expect(screen.queryByText("Venda fechada é uma etapa final.")).not.toBeInTheDocument()
  })

  it("409 da API reverte o card e mostra a mensagem do servidor", async () => {
    mocks.POST.mockResolvedValue({
      error: { erros: [{ caminho: "etapa", mensagem: "Somente o vendedor move etapas." }] },
    })
    await abrir()
    await soltar(LEAD_A, "interesse_qualificado")
    await waitFor(() =>
      expect(mocks.toast.erro).toHaveBeenCalledWith("Não foi possível mover o cliente", {
        descricao: "Somente o vendedor move etapas.",
      }),
    )
    const origem = screen.getByRole("region", { name: /^Novo contato/ })
    expect(within(origem).getByText("Maria Souza")).toBeInTheDocument()
  })

  it("filtra por vendedor e por IA", async () => {
    await abrir()
    const filtro = screen.getByRole("group", { name: "Filtrar por vendedor" })
    await userEvent.click(within(filtro).getByRole("button", { name: "Ana Paula" }))
    expect(screen.queryByText("Maria Souza")).not.toBeInTheDocument()
    expect(screen.getByText("João Lima")).toBeInTheDocument()
    await userEvent.click(within(filtro).getByRole("button", { name: "IA" }))
    expect(screen.getByText("Maria Souza")).toBeInTheDocument()
    expect(screen.queryByText("João Lima")).not.toBeInTheDocument()
    await userEvent.click(within(filtro).getByRole("button", { name: "Todos" }))
    expect(screen.getByText("João Lima")).toBeInTheDocument()
  })

  it("fecha a assinatura SSE ao desmontar", async () => {
    const fechar = vi.fn()
    mocks.assinar.mockImplementation(() => fechar)
    const { unmount } = render(<KanbanBoard lojaId={LOJA} />)
    await screen.findByText("Maria Souza")
    unmount()
    expect(fechar).toHaveBeenCalled()
  })
})

describe("KanbanBoard visual (spec 020)", () => {
  it("cartão aguardando vendedor há 18 min mostra 'há 18 min' com o ponto de urgência alta", async () => {
    const agora = Date.parse("2026-12-08T15:00:00Z") // múltiplo do passo de 30 s do relógio do quadro
    vi.useFakeTimers({ toFake: ["Date"], now: agora })
    const desde = new Date(agora - 18 * 60_000).toISOString()
    carregar([card({ id: LEAD_B, etapa: "com_o_vendedor", nome: "João Lima", dono: "vendedor", etapa_desde: desde })])
    render(<KanbanBoard lojaId={LOJA} />)
    const cartao = await screen.findByRole("group", { name: /João Lima/ })
    const tempo = within(cartao).getByText("há 18 min")
    expect(tempo.parentElement?.querySelector("[data-urgencia='alta']")).toHaveClass("bg-warning")
    vi.useRealTimers()
  })

  it("venda fechada tem o ponto ok e lead normal tem o ponto neutro", async () => {
    await abrir()
    const fechada = screen.getByRole("group", { name: /Carla Dias/ })
    expect(fechada.querySelector("[data-urgencia='ok']")).toHaveClass("bg-success")
    const normal = screen.getByRole("group", { name: /Maria Souza/ })
    expect(normal.querySelector("[data-urgencia='normal']")).toHaveClass("bg-muted-foreground")
  })

  it("cabeçalho da coluna mostra a quantidade e a soma em reais", async () => {
    carregar([
      card({ id: LEAD_A, etapa: "interesse_qualificado", nome: "Ana", valor_estimado: "3099.00" }),
      card({ id: LEAD_B, etapa: "interesse_qualificado", nome: "Bia", valor_estimado: "4650.00" }),
    ])
    render(<KanbanBoard lojaId={LOJA} />)
    await screen.findByText("Ana")
    const coluna = screen.getByRole("region", { name: /^Interesse qualificado/ })
    const cabecalho = coluna.querySelector("header") as HTMLElement
    expect(within(cabecalho).getByText("2")).toBeInTheDocument()
    expect(within(cabecalho).getByText(/R\$\s7\.749,00/)).toBeInTheDocument()
  })

  it("coluna sem valores não mostra soma", async () => {
    await abrir()
    const cabecalho = screen.getByRole("region", { name: /^Venda fechada/ }).querySelector("header") as HTMLElement
    expect(within(cabecalho).queryByText(/R\$/)).not.toBeInTheDocument()
  })

  it("mostra os grupos IA atende e Equipe atende com a linha do eixo entre eles", async () => {
    await abrir()
    const ia = screen.getByRole("group", { name: "IA atende" })
    const equipe = screen.getByRole("group", { name: "Equipe atende" })
    expect(within(ia).getByRole("region", { name: /^Novo contato/ })).toBeInTheDocument()
    expect(within(ia).getByRole("region", { name: /^Interesse qualificado/ })).toBeInTheDocument()
    expect(within(equipe).getByRole("region", { name: /^Com o vendedor/ })).toBeInTheDocument()
    expect(within(equipe).getByRole("region", { name: /^Venda fechada/ })).toBeInTheDocument()
    const eixo = screen.getByRole("separator")
    expect(eixo).toHaveAttribute("aria-orientation", "vertical")
    expect(ia.compareDocumentPosition(eixo) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(eixo.compareDocumentPosition(equipe) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it("os grupos nunca ficam mais estreitos que as próprias colunas (sem uma coluna por cima da outra)", async () => {
    // Visto no navegador (2026-12-08): em 1100 px o grupo da IA encolhia e "Interesse qualificado" cobria "Com o vendedor".
    await abrir()
    for (const nome of ["IA atende", "Equipe atende"]) {
      const grupo = screen.getByRole("group", { name: nome })
      expect(grupo).toHaveClass("min-w-max", "shrink-0")
      expect(grupo.className).not.toMatch(/(^|\s)lg:shrink(\s|$)/)
    }
  })

  it("o ícone do canal tem o nome acessível do canal", async () => {
    carregar([
      CARD_A,
      card({ id: LEAD_B, etapa: "novo_contato", nome: null, telefone: "sessao", canal: "webchat" }),
      card({ id: LEAD_C, etapa: "novo_contato", nome: "Zé", canal: "instagram" }),
    ])
    await abrir()
    expect(within(screen.getByRole("group", { name: /Maria Souza/ })).getByRole("img", { name: "WhatsApp" })).toBeInTheDocument()
    expect(within(screen.getByRole("group", { name: "Visitante do chat web" })).getByRole("img", { name: "Chat web" })).toBeInTheDocument()
    expect(within(screen.getByRole("group", { name: /Zé/ })).getByRole("img", { name: "Instagram" })).toBeInTheDocument()
  })

  it("aparelho vira etiqueta e, sem aparelho, mostra 'Aparelho a definir'", async () => {
    await abrir()
    expect(within(screen.getByRole("group", { name: /Maria Souza/ })).getByText("iPhone 13 128GB")).toBeInTheDocument()
    expect(within(screen.getByRole("group", { name: /João Lima/ })).getByText("Aparelho a definir")).toBeInTheDocument()
  })
})

describe("KanbanBoard: data de início e período (spec 081)", () => {
  // hoje é 25/12, meio-dia em Brasília
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: Date.parse("2026-12-25T15:00:00Z") })
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  const antiga = card({ id: LEAD_A, etapa: "novo_contato", nome: "Maria Souza", criado_em: "2026-12-01T15:00:00Z" })
  const semana = card({ id: LEAD_B, etapa: "interesse_qualificado", nome: "João Lima", criado_em: "2026-12-19T15:00:00Z" })
  const deHoje = card({
    id: LEAD_C,
    etapa: "com_o_vendedor",
    nome: "Carla Dias",
    criado_em: "2026-12-25T13:00:00Z",
    dono: `vendedor:${VENDEDOR_ANA}`,
    vendedor_id: VENDEDOR_ANA,
    vendedor_nome: "Ana Paula",
  })
  const nomes = () => ["Maria Souza", "João Lima", "Carla Dias"].filter((n) => screen.queryByRole("group", { name: n }))

  async function abrirCom(periodo?: Periodo) {
    carregar([antiga, semana, deHoje])
    render(<KanbanBoard lojaId={LOJA} periodo={periodo} />)
    await screen.findByRole("region", { name: /^Novo contato/ })
  }

  it("o card mostra quando a conversa começou; o ano só quando não é o atual", async () => {
    carregar([antiga, { ...semana, criado_em: "2025-12-19T15:00:00Z" }])
    render(<KanbanBoard lojaId={LOJA} />)
    const maria = await screen.findByRole("group", { name: "Maria Souza" })
    expect(within(maria).getByText("Início 01/12")).toBeInTheDocument()
    expect(within(screen.getByRole("group", { name: "João Lima" })).getByText("Início 19/12/2025")).toBeInTheDocument()
  })

  it.each<[Periodo, string[]]>([
    [{ tipo: "todas" }, ["Maria Souza", "João Lima", "Carla Dias"]],
    [{ tipo: "hoje" }, ["Carla Dias"]],
    [{ tipo: "7d" }, ["João Lima", "Carla Dias"]],
    [{ tipo: "30d" }, ["Maria Souza", "João Lima", "Carla Dias"]],
    [{ tipo: "datas", de: null, ate: "2026-12-19" }, ["Maria Souza", "João Lima"]],
  ])("período %o mostra só as conversas iniciadas nele", async (periodo, esperados) => {
    await abrirCom(periodo)
    expect(nomes()).toEqual(esperados)
  })

  it("soma com o filtro de vendedor", async () => {
    await abrirCom({ tipo: "7d" })
    const filtro = screen.getByRole("group", { name: "Filtrar por vendedor" })
    await userEvent.click(within(filtro).getByRole("button", { name: "IA" }))
    expect(nomes()).toEqual(["João Lima"])
  })

  it("nenhuma conversa no período: as colunas ficam vazias", async () => {
    await abrirCom({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })
    expect(nomes()).toEqual([])
    expect(screen.getAllByText("Nenhum cliente")).toHaveLength(5)
  })

  it("o link do card leva o período junto", async () => {
    await abrirCom({ tipo: "7d" })
    expect(screen.getByRole("link", { name: "João Lima" })).toHaveAttribute("href", `/conversas?periodo=7d&lead=${LEAD_B}`)
  })
})
