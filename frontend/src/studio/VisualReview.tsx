import { useCallback, useEffect, useState } from 'react'
import './visual-review.css'

type RequestPage = (profile: string, signal: AbortSignal) => Promise<Response>
const statuses = {
  omitted: 'Sin llamada al detector',
  empty: 'Llamada sin detecciones',
  no_bottle_proposed: 'Otras detecciones, sin propuesta de botella',
  bottle_proposed: 'Propuesta de botella',
}
type Sample = { segment: number | null; nominal_interval_mm: [number, number] | null }
type Frame = {
  index: number; pts: string; ns: string; detector_status: keyof typeof statuses
  bottle_proposals: { box_xyxy: [number, number, number, number]; score: number }[]
  baseline: Sample; hybrid: Sample
}
type ReviewPage = {
  kind: string; physical: string; start: number; total_frames: number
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
            || data.start !== number * 32 || !data.frames.length || data.frames.length > 32) throw Error()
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
      <label>Cuadro en esta página
        <input type="range" min={0} max={page.frames.length-1} value={index} onChange={e => select(e.target.valueAsNumber)} />
      </label>
    </div>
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
