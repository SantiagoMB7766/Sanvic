import { useCallback, useEffect, useRef, useState } from 'react'
import type { ActionAlert } from '../api/client'
import { ApiError } from '../api/client'
import { useRemote } from '../ui/useRemote'
import { Player } from './Player'
import type { Frame } from './stream'

export type Request = (profile: string, signal: AbortSignal) => Promise<Response>
type Event = ActionAlert['event']
type Recording = { frames: Frame[]; events: Event[]; base: string | null; model: string; profile: string; sources: string[][] | null }

function matches(a: Event, b: Event) {
  return Object.entries(a).every(([key, value]) => b[key as keyof Event] === value)
}

async function evidence<T>(request: Request, path: string, signal: AbortSignal): Promise<T | null> {
  try {
    const response = await request(path, AbortSignal.any([signal, AbortSignal.timeout(8000)]))
    return await response.json()
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) return null
    throw error
  }
}

function Unavailable({ missing, retry }: { missing: boolean; retry: () => void }) {
  return <div className="sv-tools" role="alert">
    <span>Sin evidencia visual disponible para esta alerta. Revisión desactivada en Studio.{' '}
      {missing ? 'El servicio no encuentra la evidencia. Puede haber caducado o sido retirada.' :
        'No se pudo verificar la lectura.'}</span>
    <button onClick={retry}>Reintentar evidencia</button>
  </div>
}

export function RecordingPlayer({ request, path, event, children }: {
  request: Request; path: string; event?: Event; children?: React.ReactNode
}) {
  const [seen, mark] = useState(false)
  const [broken, setBroken] = useState(false)
  const review = useRef<HTMLDivElement>(null)
  const viewer = useRef<HTMLDivElement>(null)
  const load = useCallback(async (signal: AbortSignal) => {
    const data = event ? await evidence<Recording>(request, path, signal) :
      await (await request(path, signal)).json() as Recording
    if (!data) return null
    if (event && !data.events.some(candidate => matches(event, candidate))) throw Error()
    return data
  }, [request, path, event])
  const { data, error, loading, refresh } = useRemote(load)
  useEffect(() => {
    // At selection time the list may still be shorter than the window.
    // Align again after the recording creates space, without taking focus.
    const article = viewer.current?.closest('article')
    if (event && article?.contains(document.activeElement)) article.scrollIntoView({ block: 'start' })
  }, [event, data])
  if (loading) return <p role="status">Recuperando cuadros…</p>
  if (error || !data || broken) return event ?
    <Unavailable missing={data === null && !error} retry={() => { mark(false); setBroken(false); void refresh() }} /> :
    <p>Evidencia no disponible.</p>
  const { frames, base } = data
  const locate = (pts: string) => frames.findIndex(f => f.pts === pts)
  const focus = event && { first: locate(event.start_ns), confirm: locate(event.confirmation_ns), end: locate(event.end_ns) }
  if (focus && (focus.first < 0 || focus.confirm < focus.first || focus.end <= focus.confirm))
    return <p role="alert">No se pudo verificar el reloj de la alerta. Revisión desactivada.</p>
  return <>
    {children && <div className="sv-tools">
      {seen ? <button onClick={() => review.current?.focus()}>Ir a revisión</button> :
        <span role="status">Para revisar, visualiza el cuadro de confirmación.</span>}
    </div>}
    <div ref={viewer} onErrorCapture={() => setBroken(true)}>
      <Player active focus={focus} onFrame={pts => { if (pts === event?.confirmation_ns) mark(true) }}
        run={{ frames, count: frames.length, step: base ? 40 : 200, profile: base ? 'V4' : 'DINO',
          mode: base ? `Cuadrado generado · base ${base}` : 'Símbolos generados · reproducción verificada' }} />
    </div>
    <details><summary>Identidad del análisis</summary>
      <p>Modelo {data.model}</p><p>Perfil {data.profile}</p>
      {data.sources?.map(([source, part], i) => <p key={i}>Fuente {source} · segmento {i+1}: {part}</p>)}
    </details>
    {seen && children && <div ref={review} tabIndex={-1}>{children}</div>}
  </>
}

export function Evidence({ request, alert, children, open, toggle }: {
  request: Request; alert: ActionAlert; children: React.ReactNode; open: boolean; toggle: () => void
}) {
  const load = useCallback(async (signal: AbortSignal) => {
    const data = await evidence<{ event: Event; jpeg: string }>(request, `thumb-${alert.event_id}`, signal)
    if (!data) return null
    if (!matches(alert.event, data.event)) throw Error()
    return data.jpeg
  }, [request, alert])
  const { data, loading, error, refresh } = useRemote(load)
  if (loading) return <p role="status">Comprobando evidencia…</p>
  if (error || !data) return <Unavailable missing={data === null && !error} retry={() => void refresh()} />
  return <div className="studio">
    <button className="sv-thumbnail" aria-expanded={open} onClick={toggle}>
      {!open && <img width="96" height="96" src={`data:image/jpeg;base64,${data}`} alt="Cuadro de confirmación" />}
      {open ? 'Cerrar vídeo' : 'Ver acontecimiento'}
    </button>
    {open && <RecordingPlayer key={alert.event_id} request={request} path={`event-${alert.event_id}`} event={alert.event}>
      {children}
    </RecordingPlayer>}
    {children && !open && <p>Abre el vídeo para revisar la predicción.</p>}
  </div>
}

type Summary = { id: number; key: string; created: number; count: number; seconds: number; events: string[]
  peak: number | null; cpu: number; base: string; delivered: boolean; load: number; stages: Record<string, number> }
type Library = { runs: Summary[]; total: number; unique: number; storage: number }

export function LibraryView({ request, clear }: { request: Request; clear: () => void }) {
  const [before, page] = useState(0)
  const [selected, select] = useState<number>()
  const load = useCallback(async (signal: AbortSignal): Promise<Library> =>
    (await request(`history-${before}`, signal)).json(), [request, before])
  const [message, report] = useState('')
  const { data, error, refresh } = useRemote(load)
  const task = useRef<AbortController | null>(null)
  const [recovering, recover] = useState(false)
  useEffect(() => () => task.current?.abort(), [request])
  async function resume(run: Summary) {
    if (task.current) return
    const controller = new AbortController()
    task.current = controller
    recover(true)
    report('Recuperando entrega. Se conservan los cierres ya enviados.')
    try {
      const response = await request(`resume-${run.id}-${run.key}`, controller.signal)
      if (!(await response.json()).delivered) throw Error()
      await refresh()
      report('Entrega recuperada sin repetir la inferencia.')
    } catch { report('Entrega sin confirmar. Actualiza el historial antes de reintentar.') }
    finally { task.current = null; recover(false) }
  }
  async function revoke(key: string) {
    if (!window.confirm('¿Retirar este resultado y todas sus repeticiones del archivo local? Se mantendrán las alertas y revisiones.')) return
    try {
      await request(`revoke-${key}`, new AbortController().signal)
      clear()
      select(undefined)
      await refresh()
      report('Resultado retirado. Cierra las demás pestañas abiertas para liberar sus copias en memoria.')
    } catch { report('No se pudo retirar el resultado. Comprueba si hay un análisis en curso.') }
  }
  if (!data || error) return <p>{error ? 'Historial no disponible.' : 'Consultando historial…'}</p>
  return <details>
    <summary>Historial local V4 · {data.total} análisis · {data.unique} {data.unique === 1 ? 'resultado distinto' : 'resultados distintos'} · {(data.storage/1048576).toFixed(2)} MiB</summary>
    <p>Solo dibujos generados · retención de siete días. Las repeticiones comparten evidencia.</p>
    {message && <p role="status">{message}</p>}
    {recovering ? <button onClick={() => task.current?.abort()}>Cancelar recuperación</button> :
      <button onClick={() => void refresh()}>Actualizar historial</button>}
    {data.runs.map(r => <section key={r.id}>
      <button onClick={() => select(selected === r.id ? undefined : r.id)}>
        {new Date(r.created*1000).toLocaleString('es')} · {r.count} cuadros · {r.events.length} cierres · base {r.base}
      </button>
      <p>{r.delivered ? 'Entrega completada' : 'Entrega sin confirmar.'}
        {' · '}{(r.count/r.seconds).toFixed(1)} cuadros/s antes de entrega · CPU {r.cpu.toFixed(2)} s
        {r.peak && ` · RAM máxima del proceso ${(r.peak/1048576).toFixed(1)} MiB`}</p>
      {!r.delivered && <button disabled={recovering} onClick={() => void resume(r)}>Recuperar entrega pendiente</button>}
      {r.stages.neural !== undefined && <details><summary>Coste por etapa</summary>
        <p>Carga {r.load.toFixed(3)} s · DINO {r.stages.neural.toFixed(3)} s · movimiento y flujo {r.stages.flow.toFixed(3)} s · cabeza {r.stages.head.toFixed(3)} s</p>
      </details>}
      {selected === r.id && <RecordingPlayer request={request} path={`drawing-${r.key}`} />}
      <button onClick={() => void revoke(r.key)}>Retirar evidencia y repeticiones</button>
    </section>)}
    {!!before && <button onClick={() => page(0)}>Más recientes</button>}
    {data.runs.length === 50 && <button onClick={() => page(data.runs.at(-1)!.id)}>Anteriores</button>}
  </details>
}
