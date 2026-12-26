import { vi } from "vitest"

import { criarCliente } from "@/lib/api"

import type { Apontamento, SituacaoApontamento } from "./tipos"

/** Dados e API falsa compartilhados pelos testes do painel de erros apontados. */
export const LOJA = "00000000-0000-4000-8000-00000000de30"
export const CONVERSA = "11111111-1111-4111-8111-111111111111"
export const LEAD = "33333333-3333-4333-8333-333333333333"
export const MENSAGEM_IA = "22222222-2222-4222-8222-222222222222"

let contador = 0

export function apontamento(parcial: Partial<Apontamento> = {}): Apontamento {
  contador += 1
  return {
    id: `aaaaaaaa-aaaa-4aaa-8aaa-${String(contador).padStart(12, "0")}`,
    conversa_id: CONVERSA,
    lead_id: LEAD,
    mensagem_id: MENSAGEM_IA,
    usuario_id: null,
    origem: "conversa",
    texto_original: "Temos o iPhone 15 por R$ 5.000",
    correcao: "Não temos o 15 em estoque, só o 14",
    motivo: null,
    situacao: "pendente" as SituacaoApontamento,
    nota_equipe: null,
    decidido_em: null,
    criado_em: "2026-12-12T10:00:00Z",
    atualizado_em: "2026-12-12T10:00:00Z",
    ...parcial,
  }
}

export function json(corpo: unknown, status = 200) {
  return new Response(JSON.stringify(corpo), { status, headers: { "Content-Type": "application/json" } })
}

type Chamada = { metodo: string; caminho: string; busca: URLSearchParams; corpo?: Record<string, unknown> }

/**
 * API falsa com estado: apontar, editar e retirar mexem na lista que o GET devolve.
 * `forcar` fixa a resposta de uma chamada ("POST /apontamentos") para simular erros.
 */
export function apiFalsa(inicial: Apontamento[] = [], regras: { id: string; texto: string }[] = []) {
  const itens = [...inicial]
  const chamadas: Chamada[] = []
  const fixas: Record<string, { status: number; corpo: unknown }> = {}

  const fetchFalso = vi.fn(async (req: Request) => {
    const url = new URL(req.url)
    const texto = req.method === "GET" || req.method === "DELETE" ? "" : await req.clone().text()
    const corpo = texto ? (JSON.parse(texto) as Record<string, unknown>) : undefined
    const chave = `${req.method} ${url.pathname.replace(`/lojas/${LOJA}`, "")}`
    chamadas.push({ metodo: req.method, caminho: chave, busca: url.searchParams, corpo })

    const fixa = fixas[chave]
    if (fixa) return json(fixa.corpo, fixa.status)

    if (chave === "GET /regras-equipe") return json(regras)
    if (chave === "GET /apontamentos") {
      const conversa = url.searchParams.get("conversa_id")
      const situacao = url.searchParams.get("situacao")
      const lista = itens.filter(
        (a) => (!conversa || a.conversa_id === conversa) && (!situacao || a.situacao === situacao),
      )
      return json({ itens: lista, total: lista.length, pagina: Number(url.searchParams.get("pagina") ?? 1), por_pagina: 20 })
    }
    if (chave === "POST /apontamentos") {
      const novo = apontamento({
        mensagem_id: String(corpo?.mensagem_id),
        correcao: String(corpo?.correcao),
        motivo: (corpo?.motivo as string | null | undefined) ?? null,
      })
      itens.unshift(novo)
      return json(novo, 201)
    }
    const m = chave.match(/^(PATCH|DELETE) \/apontamentos\/([^/]+)$/)
    if (m) {
      const alvo = itens.find((a) => a.id === m[2])
      if (!alvo) return json({ erros: [{ caminho: "apontamento_id", mensagem: "Apontamento não encontrado." }] }, 404)
      if (m[1] === "DELETE") {
        itens.splice(itens.indexOf(alvo), 1)
        return new Response(null, { status: 204 })
      }
      Object.assign(alvo, { correcao: String(corpo?.correcao), motivo: (corpo?.motivo as string | null) ?? null })
      return json(alvo)
    }
    return json({ erros: [{ caminho: "rota", mensagem: `sem rota ${chave}` }] }, 404)
  })

  return {
    cliente: criarCliente("http://api.local", fetchFalso),
    itens,
    chamadas,
    forcar: (chave: string, status: number, corpo: unknown) => (fixas[chave] = { status, corpo }),
    quantas: (chave: string) => chamadas.filter((c) => c.caminho === chave).length,
    ultima: (chave: string) => chamadas.filter((c) => c.caminho === chave).at(-1),
  }
}
