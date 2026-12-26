import { afterEach, describe, expect, it } from "vitest"

import { diaDeBrasilia, formatarInicio, lerPeriodo, noPeriodo, type Periodo } from "./periodo"

/** Hoje é 25/12, meio-dia em Brasília (exemplos do PRD 081). */
const AGORA = new Date("2026-12-25T15:00:00Z")

/** Instante no horário de Brasília (UTC-3). */
const brt = (dia: string, hora = "12:00") => `${dia}T${hora}:00-03:00`

const FUSO_ORIGINAL = process.env.TZ
afterEach(() => {
  process.env.TZ = FUSO_ORIGINAL
})

describe("diaDeBrasilia", () => {
  it.each(["UTC", "Asia/Tokyo", "America/Los_Angeles"])("23h30 conta no próprio dia com o navegador em %s", (fuso) => {
    process.env.TZ = fuso
    expect(diaDeBrasilia("2026-12-11T02:30:00Z")).toBe("2026-12-10")
    expect(diaDeBrasilia("2026-12-10T03:00:00Z")).toBe("2026-12-10")
  })
})

describe("noPeriodo", () => {
  const dentro = (dia: string, periodo: Periodo, hora?: string) => noPeriodo(brt(dia, hora), periodo, AGORA)

  it("todas aceita qualquer dia", () => {
    expect(dentro("2020-01-01", { tipo: "todas" })).toBe(true)
  })

  it("hoje é só 25/12", () => {
    expect(dentro("2026-12-25", { tipo: "hoje" }, "00:00")).toBe(true)
    expect(dentro("2026-12-25", { tipo: "hoje" }, "23:30")).toBe(true)
    expect(dentro("2026-12-24", { tipo: "hoje" }, "23:59")).toBe(false)
    expect(dentro("2026-12-01", { tipo: "hoje" })).toBe(false)
  })

  it("7 dias vai de 19/12 a 25/12", () => {
    expect(dentro("2026-12-19", { tipo: "7d" }, "00:00")).toBe(true)
    expect(dentro("2026-12-25", { tipo: "7d" })).toBe(true)
    expect(dentro("2026-12-18", { tipo: "7d" }, "23:59")).toBe(false)
  })

  it("30 dias vai de 26/11 a 25/12", () => {
    expect(dentro("2026-11-26", { tipo: "30d" }, "00:00")).toBe(true)
    expect(dentro("2026-12-25", { tipo: "30d" })).toBe(true)
    expect(dentro("2026-11-25", { tipo: "30d" }, "23:59")).toBe(false)
  })

  it("'hoje' é o dia de Brasília do relógio, mesmo com o dia seguinte já em UTC", () => {
    const tarde = new Date("2026-12-26T02:30:00Z") // 23h30 de 25/12
    expect(noPeriodo(brt("2026-12-25", "08:00"), { tipo: "hoje" }, tarde)).toBe(true)
  })

  it("de 10/12 até 12/12 são os três dias inteiros", () => {
    const periodo: Periodo = { tipo: "datas", de: "2026-12-10", ate: "2026-12-12" }
    expect(dentro("2026-12-10", periodo, "00:00")).toBe(true)
    expect(dentro("2026-12-11", periodo)).toBe(true)
    expect(dentro("2026-12-12", periodo, "23:30")).toBe(true)
    expect(dentro("2026-12-09", periodo, "23:30")).toBe(false)
    expect(dentro("2026-12-13", periodo, "00:00")).toBe(false)
  })

  it("com um lado só, o outro fica aberto", () => {
    const soDe: Periodo = { tipo: "datas", de: "2026-12-10", ate: null }
    expect(dentro("2027-01-30", soDe)).toBe(true)
    expect(dentro("2026-12-09", soDe)).toBe(false)
    const soAte: Periodo = { tipo: "datas", de: null, ate: "2026-12-12" }
    expect(dentro("2020-01-01", soAte)).toBe(true)
    expect(dentro("2026-12-13", soAte)).toBe(false)
    expect(dentro("2026-12-13", { tipo: "datas", de: null, ate: null })).toBe(true)
  })
})

describe("lerPeriodo", () => {
  const ler = (consulta: string) => lerPeriodo(new URLSearchParams(consulta))

  it("lê os atalhos e as datas", () => {
    expect(ler("")).toEqual({ tipo: "todas" })
    expect(ler("periodo=hoje")).toEqual({ tipo: "hoje" })
    expect(ler("periodo=7d")).toEqual({ tipo: "7d" })
    expect(ler("periodo=30d")).toEqual({ tipo: "30d" })
    expect(ler("periodo=datas&de=2026-12-10&ate=2026-12-12")).toEqual({ tipo: "datas", de: "2026-12-10", ate: "2026-12-12" })
    expect(ler("periodo=datas&de=2026-12-10")).toEqual({ tipo: "datas", de: "2026-12-10", ate: null })
    expect(ler("periodo=datas&ate=2026-12-12")).toEqual({ tipo: "datas", de: null, ate: "2026-12-12" })
    expect(ler("periodo=datas")).toEqual({ tipo: "datas", de: null, ate: null })
  })

  it.each([
    "periodo=ontem",
    "periodo=datas&de=10/12/2026",
    "periodo=datas&ate=2026-13-01",
    "periodo=datas&de=2026-02-30",
    "periodo=datas&de=2026-12-12&ate=2026-12-10",
  ])("valor inválido (%s) vale como todas", (consulta) => {
    expect(ler(consulta)).toEqual({ tipo: "todas" })
  })
})

describe("formatarInicio", () => {
  it("mostra dia e mês; o ano só quando não é o atual", () => {
    expect(formatarInicio(brt("2026-12-01"), AGORA)).toBe("Início 01/12")
    expect(formatarInicio(brt("2025-12-01"), AGORA)).toBe("Início 01/12/2025")
  })

  it("com hora, no horário de Brasília", () => {
    process.env.TZ = "Asia/Tokyo"
    expect(formatarInicio("2026-12-01T17:05:00Z", AGORA, true)).toBe("Início 01/12 às 14:05")
    expect(formatarInicio("2026-12-02T03:00:00Z", AGORA, true)).toBe("Início 02/12 às 00:00")
  })

  it("o ano comparado é o de Brasília", () => {
    expect(formatarInicio("2026-01-01T01:00:00Z", AGORA)).toBe("Início 31/12/2025")
  })
})
