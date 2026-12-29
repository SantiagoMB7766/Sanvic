export type Sample = { segment: number | null; nominal_interval_mm: [number, number] | null }
export type Span = {
  segment: number; first: number; last: number; closed_at: number | null
  reason: 'lost' | 'gap' | 'new_segment' | 'eof'
}
export type Point = { index: number; ns: string; hybrid: Sample }

export const closures = {
  lost: 'Pérdida de seguimiento', gap: 'Salto de reloj',
  new_segment: 'Cambio de segmento', eof: 'Fin del vídeo',
}

export function timeline(frames: Point[], spans: Span[]) {
  // Native times may exceed Number.MAX_SAFE_INTEGER. Only scale differences.
  const first = BigInt(frames[0].ns)
  const duration = BigInt(frames[frames.length - 1].ns) - first
  const bounds = frames.flatMap(f => f.hybrid.nominal_interval_mm ?? [])
  const min = Math.min(...bounds)
  const max = Math.max(...bounds)
  const y = (v: number) => max === min ? 60 : 110 - 100 * ((v - min) / (max - min))
  return frames.map(({ index, hybrid, ns }, i) => {
    const x = duration > 0n ? 10 + 460 * Number(BigInt(ns) - first) / Number(duration) : 240
    const span = spans.find(s => s.first <= index && index <= s.last && s.segment === hybrid.segment)
    const previous = frames[i - 1]
    const joined = !!span && !!previous && span.first <= previous.index &&
      previous.index + 1 === index && previous.hybrid.segment === span.segment &&
      !!previous.hybrid.nominal_interval_mm && BigInt(ns) > BigInt(previous.ns)
    const range = hybrid.nominal_interval_mm
    const start = span?.first === index
    const end = span?.last === index
    const label = !range ? 'Sin seguimiento híbrido'
      : !span ? 'Observación aislada'
      : start ? 'Inicio de tramo'
      : end ? closures[span.reason] : 'Dentro del tramo'
    const stop = !!(start || end || (range && !span) ||
      (!range && (!previous || previous.hybrid.nominal_interval_mm)))
    return { x, top: range ? y(range[1]) : null, bottom: range ? y(range[0]) : null,
      joined: joined && !!range, span, label, stop }
  })
}
