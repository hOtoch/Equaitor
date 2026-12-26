import { act, renderHook } from "@testing-library/react"
import { afterEach, describe, expect, it, vi } from "vitest"

import { useAgora } from "./use-agora"

afterEach(() => vi.useRealTimers())

describe("useAgora", () => {
  it("devolve o relógio em passos e avança sozinho (passa da meia-noite)", () => {
    vi.useFakeTimers({ now: Date.parse("2026-12-26T02:59:59Z") }) // 23h59 de 25/12 em Brasília
    const { result } = renderHook(() => useAgora())
    expect(result.current.toISOString()).toBe("2026-12-26T02:59:30.000Z")

    act(() => void vi.advanceTimersByTime(30_000))

    expect(result.current.toISOString()).toBe("2026-12-26T03:00:00.000Z")
  })
})
