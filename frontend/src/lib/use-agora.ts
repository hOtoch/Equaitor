"use client"

import { useMemo, useSyncExternalStore } from "react"

/** Relógio em passos de `intervaloMs`; no servidor vale 0 (nada de data durante o prerender). */
export function useAgora(intervaloMs = 30_000): Date {
  const passo = useSyncExternalStore(
    (aviso) => {
      const t = setInterval(aviso, intervaloMs)
      return () => clearInterval(t)
    },
    () => Math.floor(Date.now() / intervaloMs),
    () => 0,
  )
  return useMemo(() => new Date(passo * intervaloMs), [passo, intervaloMs])
}
