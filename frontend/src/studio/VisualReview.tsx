import { useCallback, useEffect, useState } from 'react'
import { closures, timeline, type Sample, type Span } from './reviewTimeline'
import { ContactReview, type Contact } from './ContactReview'
import './visual-review.css'

type RequestPage = (profile: string, signal: AbortSignal) => Promise<Response>
const statuses = {
  omitted: 'Sin llamada al detector',
  empty: 'Llamada sin detecciones',
  no_bottle_proposed: 'Otras detecciones, sin propuesta de botella',
  bottle_proposed: 'Propuesta de botella',
}
const reasons = {
  incomplete_clip: 'Clip incompleto', discontinuous_clip: 'Seguimiento discontinuo',
  conditional_visual_bracket: 'Posible cruce visual',
  constant_definite_side: 'Mismo lado en todas las observaciones',
  ambiguous_or_multiple_crossings: 'Cruce ambiguo o múltiple',
}
type Decision = {
  reason: keyof typeof reasons; observed: number; samples: number; ambiguous: number
  covered_ns: string; span_ns: string
}
type Frame = {
  index: number; pts: string; ns: string; detector_status: keyof typeof statuses
  bottle_proposals: { box_xyxy: [number, number, number, number]; score: number }[]
  baseline: Sample; hybrid: Sample; contact_lab?: Contact
}
type ReviewPage = {
  kind: string; physical: string; start: number; total_frames: number
  hybrid_support: Span[]
  decisions: Record<'baseline' | 'hybrid', Decision>
  grid: { width: number; height: number }; frames: Frame[]
}

const mm = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 })

function interval(s: Sample) {
  return s.nominal_interval_mm ? `Segmento ${s.segment} · ≈ [${s.nominal_interval_mm.map(n => mm.format(n)).join(' ; ')}] mm nominales` : 'Sin observación'
}

function Sheet({ request, number, close, onLast }: {
  request: RequestPage; number: number; close: () => void; onLast: (last: boolean) => void
}) {
  const [page, setPage] = useState<ReviewPage>()
  const [index, select] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    function retire() {
      if (!controller.signal.aborted) {
        controller.abort()
        close()
      }
    }
    function visibility() { if (document.hidden) retire() }
    async function check() {
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(2000)])
        const live = await (await request('visual-live', signal)).json()
        signal.throwIfAborted()
        if (live.active !== true) throw Error()
        timer = window.setTimeout(check, 2000)
      } catch { retire() }
    }
    async function load() {
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])
        const data: ReviewPage = await (await request('visual-page-' + number, signal)).json()
        signal.throwIfAborted()
        if (document.hidden || data.kind !== 'visual-review-page/candidate-r1' || data.physical !== 'abstain'
            || data.start !== number * 32 || !Array.isArray(data.hybrid_support) || !data.decisions?.baseline || !data.decisions.hybrid
            || !data.frames.length || data.frames.length > 32) throw Error()
        if (data.frames.some(f => !/^\d+$/.test(f.ns))) throw Error()
        await check()
        signal.throwIfAborted()
        setPage(data)
        onLast(data.start + data.frames.length >= data.total_frames)
      } catch { retire() }
    }
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('pagehide', retire)
    void load()
    return () => {
      controller.abort()
      window.clearTimeout(timer)
      document.removeEventListener('visibilitychange', visibility)
      window.removeEventListener('pagehide', retire)
    }
  }, [number, request, close, onLast])
  if (!page) return <p role="status">Comprobando permiso y entrega…</p>
  const frame = page.frames[index]
  const points = timeline(page.frames, page.hybrid_support)
  const { span, label, x } = points[index]
  const stops = points.flatMap((p, i) => {
    const row = page.frames[i]
    const lab = row.contact_lab
    return p.stop || lab?.first === row.index || lab?.candidate ? [i] : []
  })
  const back = stops.filter(i => i < index).at(-1)
  const next = stops.find(i => i > index)
  return <div className="sv-observation">
    <svg className="sv-boxes" viewBox={`0 0 ${page.grid.width} ${page.grid.height}`} role="img" aria-label="Propuestas de botella sin imagen original">
      {frame.bottle_proposals.map(({ box_xyxy: [x,y,right,bottom], score }, i) =>
        <rect key={i} x={x} y={y} width={right-x} height={bottom-y} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke">
          <title>Puntuación {score}</title>
        </rect>)}
    </svg>
    <div>
      <strong aria-live="polite">Cuadro {frame.index + 1} de {page.total_frames}</strong>
      <p>{statuses[frame.detector_status]} · PTS {frame.pts} · {frame.ns} ns</p>
      <p>Base · {interval(frame.baseline)}</p><p>Híbrido · {interval(frame.hybrid)}</p>
      {frame.contact_lab && <ContactReview detail={frame.contact_lab} />}
      <label>Cuadro en esta página
        <input type="range" min={0} max={page.frames.length-1} value={index} onChange={e => select(e.target.valueAsNumber)} />
      </label>
    </div>
    <section className="sv-trace" aria-label="Trayectoria híbrida">
      <h3>Posición nominal · cuadros {page.start + 1}–{page.start + points.length}</h3>
      <p>Tiempo de vídeo de izquierda a derecha. Las barras indican cotas en mm y las cruces, huecos. Escala relativa a esta página.</p>
      <svg viewBox="0 0 480 130" aria-hidden="true">
        <line x1={x} x2={x} y1="0" y2="130" stroke="#fbd278" strokeDasharray="4 3" />
        {points.map(({ x, top, bottom, joined }, i) => {
          const prev = points[i-1]
          if (top === null || bottom === null) return <path key={i} d={`M${x-3} 114l6 6m-6 0l6 -6`} stroke="#ffb5a7" />
          return <g key={i} stroke="currentColor">
            {joined && <polygon points={`${prev.x},${prev.top} ${x},${top} ${x},${bottom} ${prev.x},${prev.bottom}`} fill="currentColor" fillOpacity=".15" />}
            <line x1={x} x2={x} y1={top} y2={bottom} strokeWidth={index === i ? 4 : 2} strokeLinecap="round" />
          </g>
        })}
      </svg>
      <p aria-live="polite">{label}{span && <> · Tramo {span.first+1}–{span.last+1} · Cierre por {closures[span.reason].toLowerCase()}{span.closed_at !== null && <> en el cuadro {span.closed_at+1}</>}</>}</p>
      <button disabled={back === undefined} onClick={() => back !== undefined && select(back)}>Hito anterior</button>
      <button disabled={next === undefined} onClick={() => next !== undefined && select(next)}>Hito siguiente</button>
      <details>
        <summary>Balance visual del vídeo completo</summary>
        {(['baseline', 'hybrid'] as const).map(arm => {
          const result = page.decisions[arm]
          return <p key={arm}><strong>{arm === 'baseline' ? 'Base' : 'Híbrido'}</strong> · {reasons[result.reason]}
            {' · '}{result.observed}/{result.samples} observados · {result.ambiguous} ambiguos
            {' · '}Cobertura temporal {result.covered_ns} de {result.span_ns} ns</p>
        })}
        <p>La decisión visual se abstiene. No se acredita contacto, levantamiento ni depósito.</p>
      </details>
    </section>
  </div>
}

export function VisualReview({ request }: { request: RequestPage }) {
  const [number, change] = useState<number | null>(null)
  const [unavailable, setUnavailable] = useState(false)
  const [last, setLast] = useState(true)
  const retire = useCallback(() => { setUnavailable(true); change(null) }, [])
  function open(n: number) { setUnavailable(false); setLast(true); change(n) }
  return <section className="sv-review" aria-label="Entrega visual">
    {number === null ? <>
      <button onClick={() => open(0)}>Revisar observaciones verificadas</button>
      {unavailable && <p role="status">Vista retirada. Comprueba el acceso antes de volver a abrirla.</p>}
    </> : <>
      <strong>Revisión visual · solo lectura</strong>
      <p>Se muestran propuestas sin vídeo original. El resultado físico queda sin determinar.</p>
      <Sheet key={number} number={number} request={request} close={retire} onLast={setLast} />
      <button disabled={!number} onClick={() => open(number-1)}>Página anterior</button>
      <button disabled={last} onClick={() => open(number+1)}>Página siguiente</button>
      <button onClick={() => change(null)}>Cerrar revisión</button>
    </>}
  </section>
}
