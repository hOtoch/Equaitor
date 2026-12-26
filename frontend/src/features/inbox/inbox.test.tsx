import { act, render, screen, waitFor, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"
import { useState } from "react"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { EVENTO_VISTO_GRAVADO } from "@/lib/avisos"

import { criarCliente, type CardLead, type DetalheLead, type EventoPainel } from "@/lib/api"
import type { Periodo } from "@/lib/periodo"

import {
  CARD_JOAO,
  CARD_MARIA,
  DETALHE_M13,
  DETALHE_MARIA,
  LEAD_JOAO,
  LEAD_MARIA,
  LEAD_SUMIDO,
  LOJA,
  VENDEDORES,
  VENDEDOR_ANA,
  VENDEDOR_BRUNO,
  card,
  detalhe,
  mensagem,
  RESUMO_API,
  RASTRO,
} from "./fixtures"
import { Inbox } from "./inbox"

const toast = vi.hoisted(() => ({ erro: vi.fn(), aviso: vi.fn(), sucesso: vi.fn(), info: vi.fn(), fechar: vi.fn() }))
const GERENTE_NOVO = "99999999-9999-4999-8999-999999999999"
const sessao = vi.hoisted(() => ({
  podeAgir: true,
  papel: "gerente" as "gerente" | "vendedor",
  vendedorId: null as string | null,
  recarregarIdentidade: vi.fn(),
}))
vi.mock("@/lib/sessao", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/sessao")>()),
  usePodeAgir: () => sessao.podeAgir,
  usePodeResetar: () => sessao.papel === "gerente",
  useEhVendedor: () => sessao.papel === "vendedor",
  useSessaoOpcional: () => ({
    papel: sessao.papel,
    vendedorId: sessao.vendedorId,
    recarregarIdentidade: sessao.recarregarIdentidade,
  }),
}))
vi.mock("@/components/ui/toast", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/components/ui/toast")>()),
  useToast: () => toast,
}))

function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

/** API falsa com estado: assumir/devolver/mensagens alteram o que o GET devolve. */
function montarApi(opcoes: { cards?: CardLead[]; detalhes?: Record<string, DetalheLead> } = {}) {
  const cards = opcoes.cards ?? [CARD_MARIA, CARD_JOAO]
  const detalhes: Record<string, DetalheLead> = opcoes.detalhes ?? {
    [LEAD_MARIA]: structuredClone(DETALHE_MARIA),
    [LEAD_JOAO]: detalhe({ card: CARD_JOAO }),
  }
  const chamadas: { metodo: string; caminho: string; corpo?: unknown }[] = []
  const respostas: Record<string, { status: number; corpo: unknown } | undefined> = {}
  let enviada = true

  const fetchFalso = vi.fn(async (req: Request) => {
    const { pathname } = new URL(req.url)
    const texto = req.method === "POST" ? await req.clone().text() : ""
    const corpo = texto ? JSON.parse(texto) : undefined
    chamadas.push({ metodo: req.method, caminho: pathname, corpo })
    const chave = `${req.method} ${pathname.replace(`/lojas/${LOJA}`, "")}`

    const fixa = respostas[chave]
    if (fixa) return json(fixa.corpo, fixa.status)

    if (chave === "GET /leads") {
      const atuais = Object.values(detalhes).map((d) => d.card)
      const lista = opcoes.cards ? cards : atuais
      return json({ etapas: [{ etapa: "novo_contato", nome: "Novo contato", leads: lista }] })
    }
    if (chave === "GET /config/vendedores") {
      // a configuração é do gerente: para o vendedor a API recusa
      if (sessao.papel === "vendedor") return json({ erros: [{ caminho: "papel", mensagem: "Acesso negado." }] }, 403)
      return json({ vendedores: VENDEDORES })
    }
    const apagar = chave.match(/^DELETE \/leads\/([^/]+)$/)
    if (apagar) {
      if (!detalhes[apagar[1]]) return json({ erros: [{ caminho: "lead", mensagem: "Lead não encontrado." }] }, 404)
      delete detalhes[apagar[1]]
      return new Response(null, { status: 204 })
    }
    if (/^POST \/leads\/[^/]+\/visto$/.test(chave)) return new Response(null, { status: 204 })
    const m = chave.match(/^(GET|POST) \/leads\/([^/]+)(?:\/(\w+))?$/)
    if (m) {
      const [, metodo, id, acao] = m
      const d = detalhes[id]
      if (!d) return json({ erros: [{ caminho: "lead", mensagem: "Lead não encontrado." }] }, 404)
      if (metodo === "GET" && !acao) return json(structuredClone(d))
      if (acao === "assumir") {
        // o servidor ignora o corpo: assume pelo vendedor ligado ao login (o gerente sem vínculo ganha um novo)
        const vendedor = sessao.vendedorId
          ? VENDEDORES.find((v) => v.id === sessao.vendedorId)!
          : { id: GERENTE_NOVO, nome: "Dona Ana" }
        d.card = { ...d.card, dono: `vendedor:${vendedor.id}`, vendedor_id: vendedor.id, vendedor_nome: vendedor.nome }
        return json(d.card)
      }
      if (acao === "devolver") {
        d.card = { ...d.card, dono: "ia", vendedor_id: null, vendedor_nome: null }
        return json(d.card)
      }
      if (acao === "mensagens") {
        const nova = mensagem({ id: `real-${d.mensagens.length}`, autor: "vendedor", texto: corpo.texto, criada_em: new Date().toISOString() })
        d.mensagens.push(nova)
        return json({ mensagem: nova, enviada }, 201)
      }
    }
    return json({ erros: [{ caminho: "rota", mensagem: `sem rota ${chave}` }] }, 404)
  })

  return {
    cliente: criarCliente("http://api.local", fetchFalso),
    chamadas,
    detalhes,
    responder: (chave: string, status: number, corpo: unknown) => (respostas[chave] = { status, corpo }),
    canalSemEnvio: () => (enviada = false),
    quantas: (chave: string) => chamadas.filter((c) => `${c.metodo} ${c.caminho.replace(`/lojas/${LOJA}`, "")}` === chave).length,
  }
}

let emitir: (e: EventoPainel) => void
let falharTempoReal: () => void
const assinar = vi.fn((_l: string, onEvento: (e: EventoPainel) => void, opcoes?: { onErro?: () => void }) => {
  emitir = (e) => act(() => onEvento(e))
  falharTempoReal = () => act(() => opcoes?.onErro?.())
  return vi.fn()
})

function Harness({
  api,
  inicial = null,
  periodo,
  mensagemId,
}: {
  api: ReturnType<typeof montarApi>
  inicial?: string | null
  periodo?: Periodo
  mensagemId?: string | null
}) {
  const [leadId, setLeadId] = useState<string | null>(inicial)
  return (
    <Inbox
      lojaId={LOJA}
      leadId={leadId}
      onSelecionar={setLeadId}
      cliente={api.cliente}
      assinar={assinar}
      periodo={periodo}
      mensagemId={mensagemId}
    />
  )
}

async function abrirConversa(api = montarApi(), inicial: string | null = LEAD_MARIA) {
  render(<Harness api={api} inicial={inicial} />)
  if (inicial) await screen.findByRole("heading", { name: /Maria Souza|Visitante/ })
  return api
}

const conversa = () => screen.getByRole("region", { name: "Conversa" })
const campo = () => screen.getByRole("textbox", { name: "Resposta ao cliente" })

beforeEach(() => {
  vi.clearAllMocks()
  sessao.podeAgir = true
  sessao.papel = "gerente"
  sessao.vendedorId = VENDEDOR_ANA
  try {
    window.localStorage.clear()
  } catch {
    // ignora
  }
})

describe("lista de conversas", () => {
  it("lista os leads e abre a conversa ao clicar", async () => {
    const user = userEvent.setup()
    const api = montarApi()
    render(<Harness api={api} />)
    const lista = await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(lista).getAllByRole("button")).toHaveLength(2)
    expect(screen.getByText("Selecione uma conversa")).toBeInTheDocument()

    await user.click(within(lista).getByRole("button", { name: /Maria Souza/ }))
    expect(await screen.findByText("Oi, quero um iPhone 13")).toBeInTheDocument()
  })

  it("abre direto a conversa indicada pela URL", async () => {
    await abrirConversa()
    expect(screen.getByRole("heading", { name: "Maria Souza" })).toBeInTheDocument()
  })

  it("mostra estado vazio sem conversas", async () => {
    const api = montarApi({ cards: [], detalhes: {} })
    render(<Harness api={api} />)
    expect(await screen.findByText("Nenhuma conversa ainda")).toBeInTheDocument()
  })

  it("lead do chat web mostra 'Chat web' no lugar do telefone", async () => {
    const sessao = "f".repeat(32)
    const web = card({ id: LEAD_JOAO, canal: "webchat", telefone: sessao })
    const api = montarApi({ cards: [web], detalhes: { [LEAD_JOAO]: detalhe({ card: web }) } })
    render(<Harness api={api} inicial={LEAD_JOAO} />)
    expect(await screen.findByRole("heading", { name: "Visitante do chat web" })).toBeInTheDocument()
    expect(screen.queryByText(sessao)).not.toBeInTheDocument()
    expect(screen.getAllByText("Chat web").length).toBeGreaterThan(0)
  })
})

describe("conversa aberta", () => {
  it("renderiza balões de texto e áudio", async () => {
    await abrirConversa()
    expect(screen.getByText("Olá! Qual capacidade você procura?")).toBeInTheDocument()
    expect(document.querySelector("audio")).toHaveAttribute("src", "http://api.local/midias/a.ogg")
    expect(screen.getByTestId("transcricao")).toHaveTextContent("tem iphone 13 de 128 gigas?")
    const baloes = screen.getAllByTestId("balao")
    // cliente à esquerda, IA (lado atendente) à direita
    expect(baloes[0]).toHaveAttribute("data-alinhamento", "esquerda")
    expect(baloes[1]).toHaveAttribute("data-alinhamento", "direita")
  })

  it("balão da IA tem o símbolo em gradiente; o do cliente e o do vendedor não", async () => {
    const api = montarApi({
      detalhes: {
        [LEAD_MARIA]: {
          ...structuredClone(DETALHE_MARIA),
          mensagens: [
            mensagem({ id: "x1", autor: "cliente", texto: "Mensagem do cliente" }),
            mensagem({ id: "x2", autor: "ia", texto: "Mensagem da IA" }),
            mensagem({ id: "x3", autor: "vendedor", texto: "Mensagem do vendedor" }),
          ],
        },
      },
    })
    await abrirConversa(api)
    const balao = (texto: string) => screen.getByText(texto).closest('[data-testid="balao"]') as HTMLElement
    const simboloIa = balao("Mensagem da IA").querySelector('[data-slot="simbolo-equador"]')
    expect(simboloIa).not.toBeNull()
    expect(simboloIa).not.toHaveClass("text-ia")
    expect(simboloIa?.querySelector("linearGradient")).not.toBeNull()
    expect(balao("Mensagem do cliente").querySelector('[data-slot="simbolo-equador"]')).toBeNull()
    expect(balao("Mensagem do vendedor").querySelector('[data-slot="simbolo-equador"]')).toBeNull()
  })

  it("lead inexistente mostra erro sem quebrar", async () => {
    const api = montarApi()
    render(<Harness api={api} inicial={LEAD_SUMIDO} />)
    expect(await screen.findByText("Não foi possível abrir a conversa")).toBeInTheDocument()
  })
})

describe("assumir e devolver", () => {
  it("com dono IA: campo desabilitado e 'IA atendendo'", async () => {
    await abrirConversa()
    expect(campo()).toBeDisabled()
    expect(screen.getByText("IA atendendo")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Assumir conversa" })).toBeEnabled()
    expect(screen.queryByRole("button", { name: "Devolver para a IA" })).not.toBeInTheDocument()
  })

  it("assumir troca o dono, habilita o campo e usa o login (corpo vazio)", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))

    await waitFor(() => expect(campo()).toBeEnabled())
    const chamada = api.chamadas.find((c) => c.caminho.endsWith("/assumir"))
    expect(chamada?.corpo).toEqual({})
    expect(screen.queryByText("IA atendendo")).not.toBeInTheDocument()
    expect(screen.getByText("Você está atendendo")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Devolver para a IA" })).toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Assumir conversa" })).not.toBeInTheDocument()
  })

  it("não há mais 'Atendendo como': nem o campo, nem a escolha guardada no navegador", async () => {
    window.localStorage.setItem(`inbox:vendedor-atual:${LOJA}`, VENDEDOR_BRUNO)
    const user = userEvent.setup()
    const api = await abrirConversa()
    expect(screen.queryByRole("combobox", { name: "Atendendo como" })).not.toBeInTheDocument()
    expect(screen.queryByText("Atendendo como")).not.toBeInTheDocument()
    await user.click(await screen.findByRole("button", { name: "Assumir conversa" }))
    await waitFor(() => expect(campo()).toBeEnabled())
    // quem assumiu foi o login (Ana), não o Bruno que ficou guardado
    expect(api.chamadas.find((c) => c.caminho.endsWith("/assumir"))?.corpo).toEqual({})
    expect(api.detalhes[LEAD_MARIA].card.vendedor_id).toBe(VENDEDOR_ANA)
  })

  it("gerente sem vendedor ligado: assume, o card traz o vendedor novo e ele passa a ser 'seu'", async () => {
    sessao.vendedorId = null
    const user = userEvent.setup()
    const api = await abrirConversa()
    const assumir = screen.getByRole("button", { name: "Assumir conversa" })
    expect(assumir).toBeEnabled()
    expect(screen.queryByText(/Cadastre um vendedor/)).not.toBeInTheDocument()

    await user.click(assumir)
    await waitFor(() => expect(campo()).toBeEnabled())
    expect(api.chamadas.find((c) => c.caminho.endsWith("/assumir"))?.corpo).toEqual({})
    expect(api.detalhes[LEAD_MARIA].card.vendedor_id).toBe(GERENTE_NOVO)
    expect(screen.getByText("Você está atendendo")).toBeInTheDocument()
    expect(sessao.recarregarIdentidade).toHaveBeenCalled()

    // e ele responde
    await user.type(campo(), "Oi, Maria")
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(within(conversa()).getByText("Oi, Maria")).toBeInTheDocument())
  })

  it("gerente sem vendedor: a conversa de outro vendedor continua só para ler", async () => {
    sessao.vendedorId = null
    const bruno = { ...CARD_MARIA, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, vendedor_nome: "Bruno Reis" }
    const api = montarApi({ detalhes: { [LEAD_MARIA]: { ...structuredClone(DETALHE_MARIA), card: bruno } } })
    await abrirConversa(api)
    expect(screen.getByText("Atendida por Bruno Reis")).toBeInTheDocument()
    expect(campo()).toBeDisabled()
  })

  it("vendedor logado: não consulta a configuração de vendedores (a API é do gerente)", async () => {
    sessao.papel = "vendedor"
    const api = await abrirConversa()
    expect(api.quantas("GET /config/vendedores")).toBe(0)
    expect(screen.getByRole("button", { name: "Assumir conversa" })).toBeEnabled()
  })

  it("vendedor: o nome de quem assumiu vem da lista de conversas quando a configuração não está disponível", async () => {
    sessao.papel = "vendedor"
    const api = await abrirConversa()
    const antes = api.quantas("GET /leads")
    const d = api.detalhes[LEAD_MARIA]
    d.card = { ...d.card, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, vendedor_nome: "Bruno Reis" }
    emitir({ evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, em: "2026-11-20T12:31:00Z" })
    await waitFor(() => expect(api.quantas("GET /leads")).toBe(antes + 1))
    expect(await screen.findByText("Atendida por Bruno Reis")).toBeInTheDocument()
  })

  it("vendedor: busca os apontamentos da conversa (a lista é de equipe, só das conversas que ele vê)", async () => {
    sessao.papel = "vendedor"
    const api = await abrirConversa()
    await waitFor(() => expect(api.chamadas.some((c) => c.caminho.endsWith("/apontamentos"))).toBe(true))
  })

  it("devolver desabilita o campo e mostra 'IA atendendo'", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))
    await waitFor(() => expect(campo()).toBeEnabled())

    await user.click(screen.getByRole("button", { name: "Devolver para a IA" }))
    await waitFor(() => expect(campo()).toBeDisabled())
    expect(screen.getByText("IA atendendo")).toBeInTheDocument()
    expect(api.chamadas.some((c) => c.caminho.endsWith("/devolver"))).toBe(true)
  })

  it("409 ao assumir (outro vendedor pegou antes) avisa e mantém desabilitado", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    api.responder(`POST /leads/${LEAD_MARIA}/assumir`, 409, { erros: [{ caminho: "lead", mensagem: "Outro vendedor já assumiu esta conversa." }] })
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))
    await waitFor(() => expect(toast.erro).toHaveBeenCalled())
    expect(toast.erro.mock.calls[0][1]).toMatchObject({ descricao: "Outro vendedor já assumiu esta conversa." })
    expect(campo()).toBeDisabled()
  })

  it("dono é outro vendedor: mostra quem e não oferece assumir nem responder", async () => {
    const bruno = { ...CARD_MARIA, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, vendedor_nome: "Bruno Reis" }
    const api = montarApi({ detalhes: { [LEAD_MARIA]: { ...structuredClone(DETALHE_MARIA), card: bruno } } })
    await abrirConversa(api)
    expect(screen.getByText("Atendida por Bruno Reis")).toBeInTheDocument()
    expect(campo()).toBeDisabled()
    expect(screen.queryByRole("button", { name: "Assumir conversa" })).not.toBeInTheDocument()
  })
})

describe("responder", () => {
  async function assumir(api = montarApi()) {
    const user = userEvent.setup()
    await abrirConversa(api)
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))
    await waitFor(() => expect(campo()).toBeEnabled())
    return { user, api }
  }

  it("envia a mensagem, limpa o campo e mostra o balão", async () => {
    const { user, api } = await assumir()
    await user.type(campo(), "Bom dia, Maria!")
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(within(conversa()).getByText("Bom dia, Maria!")).toBeInTheDocument())
    expect(api.chamadas.find((c) => c.caminho.endsWith("/mensagens"))?.corpo).toEqual({ texto: "Bom dia, Maria!" })
    expect(campo()).toHaveValue("")
  })

  it("não envia texto vazio", async () => {
    await assumir()
    expect(screen.getByRole("button", { name: "Enviar" })).toBeDisabled()
  })

  it("canal sem adaptador: balão avisa que não foi entregue ao canal", async () => {
    const api = montarApi()
    api.canalSemEnvio()
    const { user } = await assumir(api)
    await user.type(campo(), "Oi")
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    expect(await screen.findByText("Salva no painel; o canal ainda não envia.")).toBeInTheDocument()
  })

  it("o eco SSE da mensagem enviada não duplica o balão", async () => {
    const { user } = await assumir()
    await user.type(campo(), "Já te ajudo")
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(within(conversa()).getByText("Já te ajudo")).toBeInTheDocument())
    emitir({
      evento: "MensagemNova", lead_id: LEAD_MARIA, conversa_id: "c", autor: "vendedor", direcao: "saida",
      tipo: "texto", texto: "Já te ajudo", midia_url: null, em: new Date().toISOString(),
    })
    expect(within(conversa()).getAllByText("Já te ajudo")).toHaveLength(1)
  })

  it("409 ao enviar sem ser o dono mostra o erro e preserva o texto", async () => {
    const { user, api } = await assumir()
    api.responder(`POST /leads/${LEAD_MARIA}/mensagens`, 409, { erros: [{ caminho: "lead", mensagem: "Assuma a conversa antes de responder." }] })
    await user.type(campo(), "Oi")
    await user.click(screen.getByRole("button", { name: "Enviar" }))
    await waitFor(() => expect(toast.erro).toHaveBeenCalled())
    expect(campo()).toHaveValue("Oi")
  })
})

describe("tempo real (SSE)", () => {
  it("aviso de tempo real indisponível não usa text-warning no texto (contraste); o ícone sim", async () => {
    await abrirConversa()
    falharTempoReal()
    const aviso = await screen.findByRole("status")
    expect(aviso).toHaveTextContent("Tempo real indisponível")
    expect(aviso).not.toHaveClass("text-warning")
    expect(aviso).toHaveClass("text-muted-foreground")
    expect(aviso.querySelector("svg")).toHaveClass("text-warning")
  })

  const evento = (parcial: Record<string, unknown>) =>
    ({
      evento: "MensagemNova", lead_id: LEAD_MARIA, conversa_id: "c", autor: "cliente", direcao: "entrada",
      tipo: "texto", texto: null, midia_url: null, em: "2026-11-20T12:30:00Z", ...parcial,
    }) as EventoPainel

  it("mensagem nova da conversa aberta aparece no balão", async () => {
    await abrirConversa()
    emitir(evento({ texto: "Pode parcelar em 10x?" }))
    expect(await screen.findByText("Pode parcelar em 10x?")).toBeInTheDocument()
  })

  it("mensagem de outro lead não entra na conversa aberta", async () => {
    await abrirConversa()
    emitir(evento({ lead_id: LEAD_JOAO, texto: "Mensagem do João" }))
    expect(screen.queryByText("Mensagem do João")).not.toBeInTheDocument()
  })

  it("lead desconhecido recarrega a lista", async () => {
    const api = await abrirConversa()
    const antes = api.quantas("GET /leads")
    emitir(evento({ lead_id: LEAD_SUMIDO }))
    await waitFor(() => expect(api.quantas("GET /leads")).toBe(antes + 1))
  })

  it("mudança de dono por outro lugar habilita o campo ao vendedor atual", async () => {
    const api = await abrirConversa()
    expect(campo()).toBeDisabled()
    const d = api.detalhes[LEAD_MARIA]
    d.card = { ...d.card, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Paula" }
    emitir({ evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "2026-11-20T12:31:00Z" })
    await waitFor(() => expect(campo()).toBeEnabled())
  })

  it("etapa nova aparece na ficha", async () => {
    await abrirConversa()
    const ficha = screen.getByRole("complementary", { name: "Ficha do cliente" })
    expect(within(ficha).getByText("Interesse qualificado")).toBeInTheDocument()
    emitir({ evento: "EtapaMudou", lead_id: LEAD_MARIA, de: "interesse_qualificado", para: "com_o_vendedor", ator: "ia", motivo: "x", em: "2026-11-20T12:40:00Z" })
    expect(await within(ficha).findByText("Com o vendedor")).toBeInTheDocument()
  })
})

describe("resetar conversa", () => {
  const ficha = () => screen.getByRole("complementary", { name: "Ficha do cliente" })
  const lista = () => screen.getByRole("list", { name: "Com a IA e já vistas" })

  async function pedirReset(user: ReturnType<typeof userEvent.setup>) {
    await user.click(within(ficha()).getByRole("button", { name: "Resetar conversa" }))
    return screen.findByRole("dialog", { name: "Resetar esta conversa?" })
  }

  it("pede confirmação explicando o que será apagado; cancelar não apaga nada", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    const dialogo = await pedirReset(user)
    expect(dialogo).toHaveAccessibleDescription(/apaga mensagens, ficha e cliente, e não tem volta/i)

    await user.click(within(dialogo).getByRole("button", { name: "Cancelar" }))

    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument())
    expect(api.quantas(`DELETE /leads/${LEAD_MARIA}`)).toBe(0)
    expect(screen.getByRole("heading", { name: "Maria Souza" })).toBeInTheDocument()
  })

  it("confirmar apaga, tira o lead da lista e fecha a conversa", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    const dialogo = await pedirReset(user)

    await user.click(within(dialogo).getByRole("button", { name: "Apagar conversa" }))

    await waitFor(() => expect(api.quantas(`DELETE /leads/${LEAD_MARIA}`)).toBe(1))
    expect(await screen.findByText("Selecione uma conversa")).toBeInTheDocument()
    expect(within(lista()).queryByRole("button", { name: /Maria Souza/ })).not.toBeInTheDocument()
    expect(within(lista()).getByRole("button", { name: /João/ })).toBeInTheDocument()
    expect(toast.sucesso).toHaveBeenCalledWith("Conversa apagada", expect.anything())
  })

  it("erro ao apagar avisa e mantém a conversa aberta", async () => {
    const user = userEvent.setup()
    const api = await abrirConversa()
    api.responder(`DELETE /leads/${LEAD_MARIA}`, 500, { erros: [{ caminho: "x", mensagem: "Falhou no servidor." }] })
    const dialogo = await pedirReset(user)

    await user.click(within(dialogo).getByRole("button", { name: "Apagar conversa" }))

    await waitFor(() => expect(toast.erro).toHaveBeenCalledWith("Não foi possível apagar a conversa", expect.anything()))
    expect(screen.getByRole("heading", { name: "Maria Souza" })).toBeInTheDocument()
  })

  it("reset feito em outra aba (SSE) fecha a conversa aberta e tira da lista", async () => {
    await abrirConversa()
    emitir({ evento: "LeadRemovido", lead_id: LEAD_MARIA, em: "2026-11-20T12:50:00Z" })
    expect(await screen.findByText("Selecione uma conversa")).toBeInTheDocument()
    expect(within(lista()).queryByRole("button", { name: /Maria Souza/ })).not.toBeInTheDocument()
  })

  it("reset de outro lead (SSE) só tira esse lead da lista", async () => {
    await abrirConversa()
    emitir({ evento: "LeadRemovido", lead_id: LEAD_JOAO, em: "2026-11-20T12:50:00Z" })
    await waitFor(() => expect(within(lista()).queryByRole("button", { name: /João/ })).not.toBeInTheDocument())
    expect(screen.getByRole("heading", { name: "Maria Souza" })).toBeInTheDocument()
  })
})

describe("painel da ficha", () => {
  it("mostra aparelho, troca, data, pagamento, pendências legíveis e proposta", async () => {
    await abrirConversa()
    const ficha = screen.getByRole("complementary", { name: "Ficha do cliente" })
    expect(within(ficha).getByText("iPhone 13 · 128 GB · Azul")).toBeInTheDocument()
    expect(within(ficha).getByText("iPhone 11 · 64 GB (tela danificada, bateria 82%)")).toBeInTheDocument()
    expect(within(ficha).getByText("05/12/2026")).toBeInTheDocument()
    expect(within(ficha).getByText("Crédito em 10x · Visa")).toBeInTheDocument()
    expect(within(ficha).getByText("Confirmar o item no estoque")).toBeInTheDocument()
    expect(within(ficha).getByText("Câmera do usado")).toBeInTheDocument()
    expect(within(ficha).queryByText("estoque_confirmado")).not.toBeInTheDocument()
    expect(within(ficha).getByText(/R\$\s*2\.699,90/)).toBeInTheDocument()
  })

  it("no celular a ficha abre num painel lateral", async () => {
    const user = userEvent.setup()
    await abrirConversa()
    await user.click(screen.getByRole("button", { name: "Ver ficha" }))
    const painel = await screen.findByRole("dialog")
    expect(within(painel).getByText("iPhone 13 · 128 GB · Azul")).toBeInTheDocument()
  })

  it("resumo do handoff aparece quando o handoff foi solicitado", async () => {
    const api = montarApi({
      detalhes: {
        [LEAD_MARIA]: { ...structuredClone(DETALHE_MARIA), handoff_solicitado: true, motivo_handoff: "Quer negociar a troca" },
      },
    })
    await abrirConversa(api)
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText("Quer negociar a troca")).toBeInTheDocument()
    expect(within(resumo).getByText("Próximo passo")).toBeInTheDocument()
  })

  it("o resumo do handoff vem marcado como preparado pela IA, com o símbolo em gradiente", async () => {
    const api = montarApi({
      detalhes: { [LEAD_MARIA]: { ...structuredClone(DETALHE_MARIA), handoff_solicitado: true, motivo_handoff: "x" } },
    })
    await abrirConversa(api)
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText("Preparado pela IA")).toBeInTheDocument()
    const simbolo = resumo.querySelector('[data-slot="simbolo-equador"]')
    expect(simbolo).not.toBeNull()
    expect(simbolo).not.toHaveClass("text-ia")
    expect(simbolo?.querySelector("linearGradient")).not.toBeNull()
  })

  it("sem handoff e com a IA, não mostra o resumo", async () => {
    await abrirConversa()
    expect(screen.queryByRole("region", { name: "Resumo do handoff" })).not.toBeInTheDocument()
  })

  it("resumo aparece também quando o dono é vendedor", async () => {
    const user = userEvent.setup()
    await abrirConversa()
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))
    expect(await screen.findByRole("region", { name: "Resumo do handoff" })).toBeInTheDocument()
  })
})

describe("handoff pedido pela IA", () => {
  const aguardando = {
    ...structuredClone(DETALHE_MARIA),
    card: { ...CARD_MARIA, dono: "vendedor", vendedor_id: null, vendedor_nome: null },
    handoff_solicitado: true,
    resumo_handoff: RESUMO_API,
  }

  it("dono vendedor sem id mostra 'Aguardando vendedor' e deixa assumir", async () => {
    const api = montarApi({ detalhes: { [LEAD_MARIA]: aguardando } })
    await abrirConversa(api)
    expect(screen.getByText("Aguardando vendedor")).toBeInTheDocument()
    expect(screen.getByRole("button", { name: "Assumir conversa" })).toBeEnabled()
    expect(campo()).toBeDisabled()
    expect(screen.queryByRole("button", { name: "Devolver para a IA" })).not.toBeInTheDocument()
  })

  it("assumir a conversa aguardando habilita o campo", async () => {
    const user = userEvent.setup()
    const api = montarApi({ detalhes: { [LEAD_MARIA]: aguardando } })
    await abrirConversa(api)
    await user.click(screen.getByRole("button", { name: "Assumir conversa" }))
    await waitFor(() => expect(campo()).toBeEnabled())
    expect(api.chamadas.find((c) => c.caminho.endsWith("/assumir"))?.corpo).toEqual({})
  })

  it("mostra o resumo da API, inclusive as observações da IA", async () => {
    const api = montarApi({ detalhes: { [LEAD_MARIA]: aguardando } })
    await abrirConversa(api)
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText("Cliente quer fechar a compra")).toBeInTheDocument()
    expect(within(resumo).getByText("Cliente decidido, quer parcelar e fechar ainda hoje.")).toBeInTheDocument()
    expect(within(resumo).getByText("iPhone 16 128GB")).toBeInTheDocument()
    for (const rotulo of ["Quer", "Troca", "Paga", "Próximo passo"]) {
      expect(within(resumo).getByText(rotulo)).toBeVisible()
    }
    expect(within(resumo).getByText("Cliente quer fechar a compra")).not.toBeVisible()
  })

  it("mostra o bloco 'Acordo fechado' quando a IA fechou o acordo", async () => {
    const fechado = {
      ...aguardando,
      resumo_handoff: {
        ...RESUMO_API,
        motivo: "Acordo fechado pela IA: cliente vai à loja em 25/11/2026 para concluir; confira os detalhes abaixo.",
        acordo: {
          fechado_em: "2026-11-20T14:30:00Z",
          forma: "Pix ou dinheiro à vista",
          valor_total: "3900.00",
          data_prevista: "2026-11-25",
          endereco: "Rua das Palmeiras, 123",
          horarios: "seg: 09:00-18:00",
          pix_chave: "pix@loja.exemplo",
          pix_favorecido: "Loja Demo",
        },
      },
    }
    const api = montarApi({ detalhes: { [LEAD_MARIA]: fechado } })
    await abrirConversa(api)
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    const acordo = within(resumo).getByRole("group", { name: "Acordo fechado" })
    expect(within(acordo).getByText("Rua das Palmeiras, 123")).toBeInTheDocument()
    expect(within(acordo).getByText("pix@loja.exemplo (favorecido: Loja Demo)")).toBeInTheDocument()
    expect(within(acordo).getByText("25/11/2026")).toBeInTheDocument()
  })

  it("sem acordo, o resumo não mostra o bloco", async () => {
    const api = montarApi({ detalhes: { [LEAD_MARIA]: aguardando } })
    await abrirConversa(api)
    expect(screen.queryByRole("group", { name: "Acordo fechado" })).not.toBeInTheDocument()
  })

  it("mostra o resumo completo mesmo sem observações da IA (falha técnica)", async () => {
    const completo = {
      ...aguardando,
      resumo_handoff: {
        ...RESUMO_API,
        motivo: "A IA teve uma falha técnica e passou o atendimento para você. O cliente estava em Interesse qualificado; falta: bandeira do cartão.",
        observacoes: null,
        cor: "Preto",
        sku: "IP16-128-PT",
        troca_condicao: "tela danificada",
        valor_aparelho: "4830.00",
        desconto: "130.00",
        parcelas: 12,
        valor_parcela: "325.00",
      },
    }
    const api = montarApi({ detalhes: { [LEAD_MARIA]: completo } })
    await abrirConversa(api)
    const resumo = screen.getByRole("region", { name: "Resumo do handoff" })
    expect(within(resumo).getByText(/falha técnica/)).toBeInTheDocument()
    expect(within(resumo).getByText("iPhone 16 128GB, Preto (SKU IP16-128-PT)")).toBeInTheDocument()
    expect(within(resumo).getByText("Valores")).toBeInTheDocument()
    expect(within(resumo).getByText("Data prevista")).toBeInTheDocument()
    expect(within(resumo).queryByText("Observações da IA")).not.toBeInTheDocument()
  })
})


describe("ficha nova e rastro na inbox (M13)", () => {
  const ficha = () => screen.getByRole("complementary", { name: "Ficha do cliente" })

  it("mostra as seções novas e abre o rastro do lead na rota certa", async () => {
    const user = userEvent.setup()
    const api = montarApi({ detalhes: { [LEAD_MARIA]: structuredClone(DETALHE_M13) } })
    api.responder("GET /leads/" + LEAD_MARIA + "/rastro", 200, RASTRO)
    await abrirConversa(api)

    expect(within(ficha()).getByRole("region", { name: "Indicações" })).toBeInTheDocument()
    expect(within(ficha()).getByRole("region", { name: "Entrega ou retirada" })).toBeInTheDocument()

    await user.click(within(ficha()).getByRole("button", { name: "Ver rastro" }))

    expect(await screen.findAllByRole("article")).toHaveLength(2)
    expect(api.quantas("GET /leads/" + LEAD_MARIA + "/rastro")).toBe(1)
  })
})

describe("modo admin (só leitura)", () => {
  const ficha = () => screen.getByRole("complementary", { name: "Ficha do cliente" })

  beforeEach(() => {
    sessao.podeAgir = false
  })

  it("conversa com a IA: mostra tudo, mas sem caixa de resposta, assumir nem resetar", async () => {
    await abrirConversa()
    expect(screen.getByText("Olá! Qual capacidade você procura?")).toBeInTheDocument()
    expect(screen.getByText("IA atendendo")).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Resposta ao cliente" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Enviar" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Assumir conversa" })).not.toBeInTheDocument()
    expect(within(ficha()).queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
    expect(screen.getByText(/Só leitura/)).toBeInTheDocument()
  })

  it("conversa com vendedor: sem devolver para a IA nem caixa de resposta", async () => {
    const comVendedor = {
      ...structuredClone(DETALHE_MARIA),
      card: { ...CARD_MARIA, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Lima" },
    }
    await abrirConversa(montarApi({ detalhes: { [LEAD_MARIA]: comVendedor } }))
    expect(screen.queryByRole("button", { name: "Devolver para a IA" })).not.toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Resposta ao cliente" })).not.toBeInTheDocument()
  })

  it("o rastro da IA (consulta) continua disponível", async () => {
    await abrirConversa()
    expect(within(ficha()).getByRole("button", { name: /rastro/i })).toBeInTheDocument()
  })
})

const PEND = { nova: false, nao_vistas: 0, aguardando_sem_vendedor: false, nova_do_vendedor: false }
const eventoCliente = (lead: string, texto = "Oi", em = "2026-11-20T13:00:00Z") =>
  ({
    evento: "MensagemNova", lead_id: lead, conversa_id: "c", autor: "cliente", direcao: "entrada",
    tipo: "texto", texto, midia_url: null, em,
  }) as EventoPainel

describe("ordem da lista", () => {
  it("o cliente antigo que escreveu agora vem antes, já ao carregar", async () => {
    const antigo = card({ id: LEAD_JOAO, nome: "João Lima", criado_em: "2026-10-01T10:00:00Z", ultima_mensagem_em: "2026-11-20T15:00:00Z" })
    const novo = card({ id: LEAD_MARIA, nome: "Maria Souza", criado_em: "2026-11-20T14:00:00Z", ultima_mensagem_em: "2026-11-20T14:10:00Z" })
    const api = montarApi({ cards: [novo, antigo] })
    render(<Harness api={api} />)
    const lista = await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(lista).getAllByRole("button").map((b) => b.textContent)).toEqual([
      expect.stringContaining("João Lima"),
      expect.stringContaining("Maria Souza"),
    ])
  })

  it("mensagem pelo SSE sobe a conversa para o topo", async () => {
    const a = card({ id: LEAD_MARIA, nome: "Maria Souza", ultima_mensagem_em: "2026-11-20T14:10:00Z" })
    const b = card({ id: LEAD_JOAO, nome: "João Lima", ultima_mensagem_em: "2026-11-20T13:00:00Z" })
    render(<Harness api={montarApi({ cards: [a, b] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    emitir(eventoCliente(LEAD_JOAO, "Voltei", "2026-11-20T16:00:00Z"))
    const lista = screen.getByRole("list", { name: /Precisa de você|Com a IA e já vistas/ })
    await waitFor(() => expect(within(lista).getAllByRole("button")[0]).toHaveTextContent("João Lima"))
  })
})

describe("Precisa de você, selos e visto", () => {
  beforeEach(() => {
    sessao.papel = "vendedor"
    sessao.vendedorId = VENDEDOR_ANA
  })
  const daAna = (parcial: Partial<CardLead> & Pick<CardLead, "id">) =>
    card({ dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Paula", ...parcial })

  it("conversa Nova vai para o bloco 'Precisa de você' com o selo", async () => {
    const nova = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nova: true } })
    const calma = card({ id: LEAD_JOAO, nome: "João Lima" })
    render(<Harness api={montarApi({ cards: [nova, calma] })} />)
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByRole("button", { name: /Maria Souza/ })).toBeInTheDocument()
    expect(within(bloco).getByText("Nova")).toBeInTheDocument()
    const resto = screen.getByRole("list", { name: "Com a IA e já vistas" })
    expect(within(resto).getByRole("button", { name: /João Lima/ })).toBeInTheDocument()
  })

  it("abrir a conversa marca como vista no servidor e tira do bloco", async () => {
    const user = userEvent.setup()
    const nova = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nao_vistas: 2 } })
    const api = montarApi({ cards: [nova], detalhes: { [LEAD_MARIA]: detalhe({ card: nova }) } })
    render(<Harness api={api} />)
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByLabelText("2 mensagens não vistas")).toBeInTheDocument()

    await user.click(within(bloco).getByRole("button", { name: /Maria Souza/ }))

    await waitFor(() => expect(api.quantas(`POST /leads/${LEAD_MARIA}/visto`)).toBe(1))
    await waitFor(() => expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument())
    expect(screen.queryByLabelText(/mensagens não vistas/)).not.toBeInTheDocument()
  })

  it("o visto gravado avisa o shell para recarregar o número do menu e da aba", async () => {
    // Revisão do PR #489 (2026-12-16): sem o aviso, o menu e a aba ficavam em (1) depois de abrir a Nova.
    const avisos: Event[] = []
    const ouvir = (e: Event) => avisos.push(e)
    window.addEventListener(EVENTO_VISTO_GRAVADO, ouvir)
    try {
      const nova = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nova: true } })
      const api = montarApi({ cards: [nova], detalhes: { [LEAD_MARIA]: detalhe({ card: nova }) } })
      render(<Harness api={api} inicial={LEAD_MARIA} />)
      await waitFor(() => expect(api.quantas(`POST /leads/${LEAD_MARIA}/visto`)).toBe(1))
      await waitFor(() => expect(avisos).toHaveLength(1))
    } finally {
      window.removeEventListener(EVENTO_VISTO_GRAVADO, ouvir)
    }
  })

  it("abrir pela URL também marca como vista", async () => {
    const nova = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nova: true } })
    const api = montarApi({ cards: [nova], detalhes: { [LEAD_MARIA]: detalhe({ card: nova }) } })
    render(<Harness api={api} inicial={LEAD_MARIA} />)
    await waitFor(() => expect(api.quantas(`POST /leads/${LEAD_MARIA}/visto`)).toBe(1))
  })

  it("a lista recarregada não traz de volta a Nova da conversa aberta", async () => {
    const nova = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nova: true } })
    const api = montarApi({ cards: [nova], detalhes: { [LEAD_MARIA]: detalhe({ card: nova }) } })
    render(<Harness api={api} inicial={LEAD_MARIA} />)
    await screen.findByRole("heading", { name: "Maria Souza" })
    emitir(eventoCliente(LEAD_SUMIDO)) // lead desconhecido: recarrega a lista (o servidor ainda diz Nova)
    await waitFor(() => expect(api.quantas("GET /leads")).toBe(2))
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
  })

  it("contador sobe pelo SSE com a conversa fechada", async () => {
    const minha = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nao_vistas: 1 } })
    const api = montarApi({ cards: [minha] })
    render(<Harness api={api} />)
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByLabelText("1 mensagem não vista")).toBeInTheDocument()
    emitir(eventoCliente(LEAD_MARIA))
    expect(await within(bloco).findByLabelText("2 mensagens não vistas")).toBeInTheDocument()
  })

  it("conversa dela já vista que recebe mensagem do cliente entra no bloco", async () => {
    const minha = daAna({ id: LEAD_MARIA, nome: "Maria Souza" })
    render(<Harness api={montarApi({ cards: [minha] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
    emitir(eventoCliente(LEAD_MARIA))
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByLabelText("1 mensagem não vista")).toBeInTheDocument()
  })

  it("mensagem da IA ou do vendedor, ou de conversa que não é minha, não conta", async () => {
    const minha = daAna({ id: LEAD_MARIA, nome: "Maria Souza" })
    const doBruno = card({ id: LEAD_JOAO, nome: "João Lima", dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO })
    render(<Harness api={montarApi({ cards: [minha, doBruno] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    emitir({ ...eventoCliente(LEAD_MARIA), autor: "ia", direcao: "saida" } as EventoPainel)
    emitir(eventoCliente(LEAD_JOAO))
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
  })

  it("mensagem do cliente com a conversa aberta conta como vista na hora, sem contador", async () => {
    const minha = daAna({ id: LEAD_MARIA, nome: "Maria Souza" })
    const api = montarApi({ cards: [minha], detalhes: { [LEAD_MARIA]: detalhe({ card: minha }) } })
    render(<Harness api={api} inicial={LEAD_MARIA} />)
    await screen.findByRole("heading", { name: "Maria Souza" })
    await waitFor(() => expect(api.quantas(`POST /leads/${LEAD_MARIA}/visto`)).toBe(1))
    emitir(eventoCliente(LEAD_MARIA, "Ainda aí?"))
    await waitFor(() => expect(api.quantas(`POST /leads/${LEAD_MARIA}/visto`)).toBe(2))
    expect(screen.queryByLabelText(/mensagens? não vistas?/)).not.toBeInTheDocument()
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
  })

  it("aguardando sem vendedor aparece no bloco e some quando alguém assume", async () => {
    const aguardando = card({ id: LEAD_MARIA, nome: "Maria Souza", dono: "vendedor", pendencia: { ...PEND, aguardando_sem_vendedor: true } })
    const cards = [aguardando]
    render(<Harness api={montarApi({ cards })} />)
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByText("Sem vendedor")).toBeInTheDocument()
    // o servidor, ao recarregar a lista, já diz que a conversa é de outro vendedor
    cards[0] = { ...aguardando, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, pendencia: PEND }
    emitir({ evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, em: "2026-11-20T13:00:00Z" })
    await waitFor(() => expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument())
  })

  it("conversa atribuída a mim pelo SSE vira Nova", async () => {
    const ia = card({ id: LEAD_MARIA, nome: "Maria Souza" })
    const cards = [ia]
    render(<Harness api={montarApi({ cards })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    // o vendedor não conhece a lista de vendedores: a lista é recarregada, e o servidor já diz Nova
    cards[0] = daAna({ id: LEAD_MARIA, nome: "Maria Souza", pendencia: { ...PEND, nova: true } })
    emitir({ evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "2026-11-20T13:00:00Z" })
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByText("Nova")).toBeInTheDocument()
  })

  it("gerente com vendedor ligado: conversa passada a ele pelo SSE vira Nova na hora, sem recarregar a lista", async () => {
    sessao.papel = "gerente"
    const api = montarApi({ cards: [card({ id: LEAD_MARIA, nome: "Maria Souza" })] })
    render(<Harness api={api} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    await screen.findByRole("button", { name: "Bruno Reis" }) // a lista de vendedores chegou
    emitir({ evento: "DonoMudou", lead_id: LEAD_MARIA, dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, em: "2026-11-20T13:00:00Z" })
    const bloco = await screen.findByRole("list", { name: "Precisa de você" })
    expect(within(bloco).getByText("Nova")).toBeInTheDocument()
    expect(api.quantas("GET /leads")).toBe(1)
  })

  it("o vendedor não vê o filtro do gerente", async () => {
    render(<Harness api={montarApi({ cards: [card({ id: LEAD_MARIA })] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(screen.queryByRole("group", { name: "Filtrar conversas" })).not.toBeInTheDocument()
  })
})

describe("filtro do gerente", () => {
  const doAna = card({ id: LEAD_MARIA, nome: "Maria Souza", dono: `vendedor:${VENDEDOR_ANA}`, vendedor_id: VENDEDOR_ANA, vendedor_nome: "Ana Paula" })
  const doBruno = card({ id: LEAD_JOAO, nome: "João Lima", dono: `vendedor:${VENDEDOR_BRUNO}`, vendedor_id: VENDEDOR_BRUNO, vendedor_nome: "Bruno Reis" })
  const daIA = card({ id: LEAD_SUMIDO, nome: "Cliente da IA" })
  const nomes = () => screen.getAllByRole("button", { name: /Maria Souza|João Lima|Cliente da IA/ }).map((b) => b.textContent ?? "")
  const filtro = () => screen.getByRole("group", { name: "Filtrar conversas" })

  it("Todas, Minhas e cada vendedor; em Todas aparecem todas", async () => {
    render(<Harness api={montarApi({ cards: [doAna, doBruno, daIA] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(filtro()).getAllByRole("button").map((b) => b.textContent)).toEqual(["Todas", "Minhas", "Bruno Reis"])
    expect(within(filtro()).getByRole("button", { name: "Todas" })).toHaveAttribute("aria-pressed", "true")
    expect(nomes()).toHaveLength(3)
  })

  it("filtrar por 'Bruno Reis' mostra só as dele; 'Minhas' só as do meu vendedor; Todas volta", async () => {
    const user = userEvent.setup()
    render(<Harness api={montarApi({ cards: [doAna, doBruno, daIA] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })

    await user.click(within(filtro()).getByRole("button", { name: "Bruno Reis" }))
    expect(nomes()).toEqual([expect.stringContaining("João Lima")])

    await user.click(within(filtro()).getByRole("button", { name: "Minhas" }))
    expect(nomes()).toEqual([expect.stringContaining("Maria Souza")])

    await user.click(within(filtro()).getByRole("button", { name: "Todas" }))
    expect(nomes()).toHaveLength(3)
  })

  it("a escolha é lembrada no navegador", async () => {
    const user = userEvent.setup()
    const primeira = render(<Harness api={montarApi({ cards: [doAna, doBruno, daIA] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    await user.click(within(filtro()).getByRole("button", { name: "Bruno Reis" }))
    primeira.unmount()

    render(<Harness api={montarApi({ cards: [doAna, doBruno, daIA] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(filtro()).getByRole("button", { name: "Bruno Reis" })).toHaveAttribute("aria-pressed", "true")
    expect(nomes()).toEqual([expect.stringContaining("João Lima")])
  })

  it("filtro lembrado de um vendedor que não existe mais volta para Todas", async () => {
    window.localStorage.setItem(`equaitor:conversas-filtro:${LOJA}`, "00000000-0000-4000-8000-0000000000aa")
    render(<Harness api={montarApi({ cards: [doAna, doBruno, daIA] })} />)
    await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(filtro()).getByRole("button", { name: "Todas" })).toHaveAttribute("aria-pressed", "true")
    expect(nomes()).toHaveLength(3)
  })

  it("'Nova (Bruno)' aparece para o gerente fora do bloco dele", async () => {
    const nova = { ...doBruno, pendencia: { ...PEND, nova_do_vendedor: true } }
    render(<Harness api={montarApi({ cards: [doAna, nova] })} />)
    const resto = await screen.findByRole("list", { name: "Com a IA e já vistas" })
    expect(within(resto).getByText("Nova (Bruno)")).toBeInTheDocument()
    expect(screen.queryByRole("list", { name: "Precisa de você" })).not.toBeInTheDocument()
  })
})

describe("filtro de período (spec 081)", () => {
  // hoje é 25/12, meio-dia em Brasília
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ["Date"], now: Date.parse("2026-12-25T15:00:00Z") })
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  const antiga = card({
    id: LEAD_MARIA,
    nome: "Maria Souza",
    criado_em: "2026-12-01T15:00:00Z",
    ultima_mensagem_em: "2026-12-25T14:00:00Z",
    vendedor_id: VENDEDOR_BRUNO,
    vendedor_nome: "Bruno Reis",
    dono: `vendedor:${VENDEDOR_BRUNO}`,
  })
  const deHoje = card({ id: LEAD_JOAO, nome: "João Lima", criado_em: "2026-12-25T13:00:00Z" })
  const deHojeDoBruno = card({
    id: LEAD_SUMIDO,
    nome: "Carla Dias",
    criado_em: "2026-12-25T12:00:00Z",
    vendedor_id: VENDEDOR_BRUNO,
    vendedor_nome: "Bruno Reis",
    dono: `vendedor:${VENDEDOR_BRUNO}`,
  })
  const api = () =>
    montarApi({
      cards: [antiga, deHoje, deHojeDoBruno],
      detalhes: { [LEAD_MARIA]: detalhe({ card: antiga }), [LEAD_JOAO]: detalhe({ card: deHoje }) },
    })
  const naLista = () => within(screen.getByRole("region", { name: "Lista de conversas" }))
  const itens = () =>
    naLista()
      .queryAllByRole("listitem")
      .map((li) => li.textContent)

  it("só ficam as iniciadas no período, mesmo que a antiga tenha mensagem hoje", async () => {
    render(<Harness api={api()} periodo={{ tipo: "hoje" }} />)
    await naLista().findByRole("button", { name: /João Lima/ })
    expect(itens()).toHaveLength(2)
    expect(naLista().queryByRole("button", { name: /Maria Souza/ })).not.toBeInTheDocument()
  })

  it("soma com o filtro de vendedor, e continua ao abrir e fechar a conversa", async () => {
    const user = userEvent.setup()
    render(<Harness api={api()} periodo={{ tipo: "hoje" }} />)
    const filtro = within(await screen.findByRole("group", { name: "Filtrar conversas" }))
    await user.click(filtro.getByRole("button", { name: "Bruno Reis" }))
    expect(itens()).toEqual([expect.stringContaining("Carla Dias")])

    await user.click(filtro.getByRole("button", { name: "Todas" }))
    await user.click(naLista().getByRole("button", { name: /João Lima/ }))
    await screen.findByRole("heading", { name: "João Lima" })
    await user.click(screen.getByRole("button", { name: "Voltar para a lista" }))
    expect(screen.getByText("Selecione uma conversa")).toBeInTheDocument()
    expect(itens()).toHaveLength(2)

    await user.click(filtro.getByRole("button", { name: "Bruno Reis" }))
    expect(itens()).toEqual([expect.stringContaining("Carla Dias")])
  })

  it("nenhuma conversa no período: estado vazio de filtro", async () => {
    render(<Harness api={api()} periodo={{ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" }} />)
    expect(await screen.findByText("Nenhuma conversa neste filtro")).toBeInTheDocument()
    expect(screen.queryByText("Nenhuma conversa ainda")).not.toBeInTheDocument()
  })

  it("a conversa aberta fora do período abre do mesmo jeito", async () => {
    render(<Harness api={api()} inicial={LEAD_MARIA} periodo={{ tipo: "hoje" }} />)
    expect(await screen.findByRole("heading", { name: "Maria Souza" })).toBeInTheDocument()
    await naLista().findByRole("button", { name: /João Lima/ })
    expect(naLista().queryByRole("button", { name: /Maria Souza/ })).not.toBeInTheDocument()
  })
})

describe("conversa aberta a partir de um erro apontado (spec 081)", () => {
  it("destaca a mensagem pedida", async () => {
    render(<Harness api={montarApi()} inicial={LEAD_MARIA} mensagemId="m2" />)
    const aviso = await screen.findByText("Mensagem apontada")
    expect(aviso.closest('[data-testid="balao"]')).toHaveTextContent("Olá! Qual capacidade você procura?")
  })

  it("conversa do Simulador abre com o aviso, sem responder nem resetar, fora da lista", async () => {
    const teste = card({ id: LEAD_SUMIDO, canal: "webchat", telefone: "f".repeat(32) })
    const api = montarApi({
      cards: [CARD_MARIA],
      detalhes: { [LEAD_SUMIDO]: detalhe({ card: teste, mensagens: [mensagem({ id: "t1", autor: "ia", texto: "Teste" })] }) },
    })
    render(<Harness api={api} inicial={LEAD_SUMIDO} mensagemId="t1" />)

    expect(await screen.findByText("Conversa do Simulador")).toBeInTheDocument()
    expect(screen.getByText("Mensagem apontada")).toBeInTheDocument()
    const ficha = screen.getByRole("complementary", { name: "Ficha do cliente" })
    expect(within(ficha).getByText("Ficha")).toBeInTheDocument()
    expect(screen.queryByRole("textbox", { name: "Resposta ao cliente" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Assumir conversa" })).not.toBeInTheDocument()
    expect(screen.queryByRole("button", { name: "Resetar conversa" })).not.toBeInTheDocument()
  })
})
