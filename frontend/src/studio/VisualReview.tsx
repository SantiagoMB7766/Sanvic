import { useCallback, useEffect, useRef, useState } from 'react'
import { closures, timeline, type Sample, type Span } from './reviewTimeline'
import { ContactReview, type Contact } from './ContactReview'
import './visual-review.css'

type RequestPage = (profile: string, signal: AbortSignal, speed?: number, base?: string) => Promise<Response>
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
type Partial = {
  side: 'left' | 'right' | 'top' | 'bottom'
  corners: [number, number][]
  min_ncc: number; separation: number
}
const choices = {
  consistent: 'Propuesta coherente',
  inspect: 'Requiere revisión',
  uncertain: 'Evidencia insuficiente',
}
type Choice = keyof typeof choices
type Mark = { stamp: string; revision: number; choice: Choice | null }

function validMark(m: Mark) {
  return m && typeof m.stamp === 'string' && /^[a-f0-9]{64}$/.test(m.stamp)
    && Number.isSafeInteger(m.revision) && m.revision >= 0
    && (m.choice === null || (typeof m.choice === 'string' && Object.hasOwn(choices, m.choice)))
}

type Frame = {
  assisted?: Mark
  index: number; pts: string; ns: string; detector_status: keyof typeof statuses
  bottle_proposals: { box_xyxy: [number, number, number, number]; score: number }[]
  baseline: Sample; hybrid: Sample; contact_lab?: Contact; partial_lab?: Partial
}
type ReviewPage = {
  ticks_per_second?: number; kind: string; physical: string; start: number; total_frames: number; partial_diagnostics?: true
  hybrid_support: Span[]
  decisions: Record<'baseline' | 'hybrid', Decision>
  grid: { width: number; height: number }; frames: Frame[]
}

const partialSides = { left: 'izquierda', right: 'derecha', top: 'superior', bottom: 'inferior' }
function validPartial(value: unknown, grid: ReviewPage['grid']) {
  if (typeof value !== 'object' || value === null || !grid) return false
  const p = value as Partial
  const points = p.corners
  if (typeof p.side !== 'string' || !Object.prototype.hasOwnProperty.call(partialSides, p.side) || !Array.isArray(points) || points.length !== 4
      || !Number.isSafeInteger(grid.width) || !Number.isSafeInteger(grid.height)
      || grid.width <= 0 || grid.height <= 0
      || !Number.isFinite(p.min_ncc) || p.min_ncc < 0 || p.min_ncc > 1
      || !Number.isFinite(p.separation) || p.separation < 0 || p.separation > 2
      || points.some(q => !Array.isArray(q) || q.length !== 2 || !q.every(Number.isFinite)
          || q[0] < 0 || q[0] >= grid.width || q[1] < 0 || q[1] >= grid.height)) return false
  return points.every((a, i) => {
    const b = points[(i+1)%4], c = points[(i+2)%4]
    return (b[0]-a[0])*(c[1]-b[1]) - (b[1]-a[1])*(c[0]-b[0]) > 0
  })
}

const mm = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 2 })

function interval(s: Sample) {
  return s.nominal_interval_mm ? `Segmento ${s.segment} · ≈ [${s.nominal_interval_mm.map(n => mm.format(n)).join(' ; ')}] mm nominales` : 'Sin observación'
}

type Position = { at: number; back?: number; total?: number }
const pageSize = 32

function Sheet({ request, position, seek, close }: {
  position: Position; seek: (target: Position) => void
  request: RequestPage; close: () => void
}) {
  const [page, setPage] = useState<ReviewPage>()
  const [saving, setSaving] = useState(false)
  const pending = useRef<AbortController | null>(null)
  useEffect(() => () => pending.current?.abort(), [])
  const number = Math.floor(position.at / pageSize)
  const index = position.at % pageSize
  const expectedTotal = position.total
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
            || (data.partial_diagnostics !== undefined && data.partial_diagnostics !== true)
            || data.start !== number * pageSize || !Array.isArray(data.hybrid_support) || !data.decisions?.baseline || !data.decisions.hybrid
            || !Number.isSafeInteger(data.total_frames) || data.total_frames > 4096
            || (expectedTotal !== undefined && expectedTotal !== data.total_frames)
            || !data.frames.length || data.frames.length !== Math.min(pageSize, data.total_frames-data.start)) throw Error()
        if (data.frames.some((f, i) => {
          const event = f.contact_lab?.candidate
          return (f.assisted !== undefined && !validMark(f.assisted))
            || f.index !== data.start+i || !/^\d+$/.test(f.ns)
            || (f.partial_lab !== undefined && (data.partial_diagnostics !== true || f.index === 0
              || !validPartial(f.partial_lab, data.grid))) || (event && (
            !Number.isSafeInteger(event.old) || !Number.isSafeInteger(event.new)
            || event.old < 0 || event.old >= event.new || event.new >= f.index
            || event.confirmed !== f.index || !['lift', 'deposit'].includes(event.action)))
        })) throw Error()
        await check()
        signal.throwIfAborted()
        setPage(data)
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
  }, [number, expectedTotal, request, close])
  if (!page) return <p role="status">Comprobando permiso y entrega…</p>
  const frame = page.frames[index]
  const mark = frame.assisted
  async function save(choice: Choice) {
    if (!mark || saving || choice === mark.choice) return
    const controller = new AbortController()
    pending.current = controller
    setSaving(true)
    try {
      const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(6000)])
      const body = JSON.stringify({ index: frame.index, stamp: mark.stamp, choice })
      const saved: Mark = await (await request('visual-mark', signal, undefined, body)).json()
      signal.throwIfAborted()
      if (!validMark(saved) || saved.choice !== choice || saved.revision !== mark.revision+1) throw Error()
      setPage(prev => prev && ({ ...prev, frames: prev.frames.map(f =>
        f.index === frame.index ? { ...f, assisted: saved } : f) }))
    } catch {
      if (!controller.signal.aborted) close()
    } finally { setSaving(false) }
  }
  function jump(at: number, back = position.back) {
    if (!page || !Number.isSafeInteger(at) || at < 0 || at >= page.total_frames) return
    seek({ at, back: back === at ? undefined : back, total: Math.floor(at / pageSize) === number ? expectedTotal : page.total_frames })
  }
  function select(offset: number) { jump(number*pageSize + offset) }
  const returnTo = position.back
  const points = timeline(page.frames, page.hybrid_support)
  const { span, label, x } = points[index]
  const stops = points.flatMap((p, i) => {
    const row = page.frames[i]
    const lab = row.contact_lab
    const partialChange = row.partial_lab?.side !== page.frames[i-1]?.partial_lab?.side
    return p.stop || lab?.first === row.index || lab?.candidate || partialChange ? [i] : []
  })
  const back = stops.filter(i => i < index).at(-1)
  const next = stops.find(i => i > index)
  return <div className="sv-observation">
    <svg className="sv-boxes" viewBox={`0 0 ${page.grid.width} ${page.grid.height}`} role="img" aria-label="Propuestas de botella sin imagen original">
      {frame.bottle_proposals.map(({ box_xyxy: [x,y,right,bottom], score }, i) =>
        <rect key={i} x={x} y={y} width={right-x} height={bottom-y} fill="none" stroke="currentColor" strokeWidth="2" vectorEffect="non-scaling-stroke">
          <title>Puntuación {score}</title>
        </rect>)}
      {frame.partial_lab && <polygon className="sv-partial-region"
        points={frame.partial_lab.corners.map(p => p.join(',')).join(' ')}
        fill="none" strokeWidth="2" strokeDasharray="5 3" vectorEffect="non-scaling-stroke">
        <title>Región parcial compatible con la semilla</title>
      </polygon>}
    </svg>
    <div>
      <strong aria-live="polite">Cuadro {frame.index + 1} de {page.total_frames}</strong>
      <p>{statuses[frame.detector_status]} · PTS {frame.pts}{page.ticks_per_second && <> a {page.ticks_per_second} Hz</>} · {frame.ns} ns</p>
      <p>Base · {interval(frame.baseline)}</p><p>Híbrido · {interval(frame.hybrid)}</p>
      {page.partial_diagnostics && <section aria-label="Diagnóstico parcial" aria-live="polite">
        <strong>Seguimiento parcial experimental</strong>
        <p>{frame.partial_lab
          ? `Región ${partialSides[frame.partial_lab.side]} compatible con la semilla. El contorno discontinuo corresponde solo a esa región.`
          : 'Sin región parcial compatible en este cuadro; no equivale a ausencia del objeto.'}</p>
        <p>Diagnóstico separado de la trayectoria archivada. No reconstruye la parte oculta ni acredita identidad o contacto.</p>
      </section>}
      {frame.contact_lab && <ContactReview detail={frame.contact_lab} inspect={at => jump(at, frame.index)} />}
      {mark && <section aria-label="Revisión asistida">
        <strong>Revisión de la propuesta</strong>
        <p>Valora lo mostrado en este cuadro. La marca no confirma un hecho físico.</p>
        <div className="sv-seek">
          {(Object.keys(choices) as Choice[]).map(choice =>
            <button type="button" key={choice} disabled={saving || mark.choice === choice}
              aria-pressed={mark.choice === choice} onClick={() => void save(choice)}>{choices[choice]}</button>)}
        </div>
        <p role="status">{saving ? 'Guardando…' : mark.choice
          ? `Guardada · ${choices[mark.choice]} · Revisión ${mark.revision}`
          : mark.revision ? 'La vista ha cambiado. Revisa de nuevo la propuesta.' : 'Sin revisar'}</p>
      </section>}
      <label>Cuadro en esta página
        <input type="range" min={0} max={page.frames.length-1} value={index} onChange={e => select(e.target.valueAsNumber)} />
      </label>
      <div className="sv-seek">
        <button disabled={frame.index === 0} onClick={() => jump(frame.index-1)}>Cuadro anterior</button>
        <button disabled={frame.index+1 >= page.total_frames} onClick={() => jump(frame.index+1)}>Cuadro siguiente</button>
        <form onSubmit={e => {
          e.preventDefault()
          const input = e.currentTarget.elements.namedItem('target') as HTMLInputElement
          const at = input.valueAsNumber - 1
          e.currentTarget.reset()
          jump(at)
        }}>
          <label>Ir al cuadro
            <input name="target" required type="number" inputMode="numeric" min={1} max={page.total_frames} step={1} />
          </label>
          <button type="submit">Ir</button>
        </form>
        {returnTo !== undefined && <button onClick={() => jump(returnTo)}>
          Volver a la confirmación · {returnTo+1}
        </button>}
      </div>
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
      <nav aria-label="Páginas de observaciones">
        <button disabled={!number} onClick={() => jump(page.start-pageSize)}>Página anterior</button>
        <button disabled={page.start+pageSize >= page.total_frames} onClick={() => jump(page.start+pageSize)}>Página siguiente</button>
      </nav>
    </section>
  </div>
}

export function VisualReview({ request }: { request: RequestPage }) {
  const [position, change] = useState<Position | null>(null)
  const number = position ? Math.floor(position.at / pageSize) : 0
  const [unavailable, setUnavailable] = useState(false)
  const retire = useCallback(() => { setUnavailable(true); change(null) }, [])
  function seek(target: Position) {
    setUnavailable(false)
    change(target)
  }
  return <section className="sv-review" aria-label="Entrega visual">
    {position === null ? <>
      <button onClick={() => seek({ at: 0 })}>Revisar observaciones verificadas</button>
      {unavailable && <p role="status">Vista retirada. Comprueba el acceso antes de volver a abrirla.</p>}
    </> : <>
      <strong>Revisión visual · observaciones de solo lectura</strong>
      <p>Se muestran propuestas sin vídeo original. El resultado físico queda sin determinar.</p>
      <Sheet key={number} position={position} seek={seek} request={request} close={retire} />
      <button onClick={() => change(null)}>Cerrar revisión</button>
    </>}
  </section>
}
