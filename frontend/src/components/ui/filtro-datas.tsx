"use client"

import { useState } from "react"

import { Button } from "@/components/ui/button"
import { Campo } from "@/components/ui/campo"
import { Input } from "@/components/ui/input"
import { ehDia, type Periodo } from "@/lib/periodo"
import { cn } from "@/lib/utils"

const ATALHOS: { tipo: Periodo["tipo"]; rotulo: string }[] = [
  { tipo: "todas", rotulo: "Todas" },
  { tipo: "hoje", rotulo: "Hoje" },
  { tipo: "7d", rotulo: "7 dias" },
  { tipo: "30d", rotulo: "30 dias" },
  { tipo: "datas", rotulo: "Escolher datas" },
]

/** Vazio ou um dia inteiro. O campo de data emite anos pela metade ("0002") enquanto a pessoa digita. */
const completo = (dia: string) => dia === "" || (ehDia(dia) && dia >= "1000")

/** O que os campos mostram para o período aplicado. */
function camposDe(valor: Periodo) {
  return valor.tipo === "datas" ? { de: valor.de ?? "", ate: valor.ate ?? "" } : { de: "", ate: "" }
}

/**
 * Filtro de período: atalhos e, em "Escolher datas", os campos "De" e "Até" (um lado só deixa o outro aberto).
 * "De" depois de "Até" avisa no campo e não chama `aoMudar`: o período aplicado continua o anterior.
 */
export function FiltroDatas({
  valor,
  aoMudar,
  rotulo = "Período",
  className,
}: {
  valor: Periodo
  aoMudar: (periodo: Periodo) => void
  /** Nome acessível do grupo de atalhos. */
  rotulo?: string
  className?: string
}) {
  const aplicado = camposDe(valor)
  const chave = `${valor.tipo}|${aplicado.de}|${aplicado.ate}`
  const [rascunho, setRascunho] = useState({ chave, ...aplicado })
  // o período mudou por fora (atalho, endereço): os campos acompanham
  if (rascunho.chave !== chave) setRascunho({ chave, ...aplicado })

  const invertido = (de: string, ate: string) => completo(de) && completo(ate) && de !== "" && ate !== "" && de > ate

  function digitar(parcial: { de: string } | { ate: string }) {
    const novo = { ...rascunho, ...parcial }
    setRascunho(novo)
    if (!completo(novo.de) || !completo(novo.ate) || invertido(novo.de, novo.ate)) return
    aoMudar({ tipo: "datas", de: novo.de || null, ate: novo.ate || null })
  }

  function escolher(tipo: Periodo["tipo"]) {
    if (tipo === valor.tipo) return
    aoMudar(tipo === "datas" ? { tipo, de: null, ate: null } : { tipo })
  }

  return (
    <div data-slot="filtro-datas" className={cn("flex flex-wrap items-end gap-3", className)}>
      <div role="group" aria-label={rotulo} className="flex flex-wrap gap-1.5">
        {ATALHOS.map((a) => (
          <Button
            key={a.tipo}
            type="button"
            size="xs"
            variant={a.tipo === valor.tipo ? "default" : "outline"}
            aria-pressed={a.tipo === valor.tipo}
            onClick={() => escolher(a.tipo)}
          >
            {a.rotulo}
          </Button>
        ))}
      </div>
      {valor.tipo === "datas" ? (
        <div className="flex flex-wrap items-start gap-2">
          <Campo
            label="De"
            erro={invertido(rascunho.de, rascunho.ate) ? 'A data "De" é depois da data "Até".' : undefined}
            className="w-44"
          >
            {(p) => <Input {...p} type="date" value={rascunho.de} onChange={(e) => digitar({ de: e.target.value })} />}
          </Campo>
          <Campo label="Até" className="w-44">
            {(p) => <Input {...p} type="date" value={rascunho.ate} onChange={(e) => digitar({ ate: e.target.value })} />}
          </Campo>
        </div>
      ) : null}
    </div>
  )
}
