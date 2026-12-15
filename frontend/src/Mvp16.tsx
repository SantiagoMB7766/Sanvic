import { useEffect, useRef, useState } from 'react'
import { Player } from './studio/Player'
import type { Run } from './studio/stream'

type Props = {
  request: (profile: string, signal: AbortSignal, speed: number, body: string) => Promise<Response>
  blocked: boolean
}
type Verdict = 'confirm' | 'reject' | 'uncertain'
type Target = { id: string; attempt: string | null }
type Timing = {
  index: number; first: number; pts: string; inputFps: number | null
  processedFps: number | null; serviceMs: number
}
type Preview = Timing & { jpeg: string }
type Confirmation = {
  image: string; track: number[]; trail: (number[] | null)[]; frame: number; action: 'lift' | 'place'
}
type Job = Target & {
  source: 'generated' | 'real'
  permission: 'valid' | 'expired' | 'withdrawn'
  state: 'running' | 'paused' | 'pausing' | 'interrupted' | 'complete'
  created: number
  expires: number
  processed: number
  total: number
  lost: number
  metrics?: Timing & { scoreFps: number; scored: number; p50Ms: number; p95Ms: number }
  abstentions?: number
  openEnds?: number
  confirmation?: Confirmation
  events: { action: 'lift' | 'place'; first?: number; frame: number; end: number; verdict: Verdict | null }[]
  playback?: Pick<Run, 'frames' | 'count' | 'step' | 'duration' | 'profile' | 'mode'>
}
type Snapshot = {
  jobs: Job[]
  progressive?: boolean
  active: null | { id: string | null; attempt: string; state: 'starting' | 'running' | 'pausing'; total: number; seconds: number; preview?: Preview }
  error: boolean
}
type Command =
  | { op: 'list' }
  | { op: 'start'; count: 600 | 1500; nonce: string }
  | { op: 'pause' | 'cancel'; attempt: string }
  | (Target & ({ op: 'resume' | 'delete' | 'revoke' } | { op: 'play'; event: number }
    | { op: 'review'; event: number; verdict: Verdict }))
type Send = (command: Command) => void
type Clip = Target & { event: number; run: NonNullable<Job['playback']> }

const states = {
  starting: 'Preparando', running: 'Analizando', pausing: 'Pausa solicitada',
  paused: 'En pausa', interrupted: 'Interrumpido', complete: 'Finalizado',
}
const verdicts = { confirm: 'Confirmada', reject: 'Rechazada', uncertain: 'Dudosa' }
const date = new Intl.DateTimeFormat('es', { dateStyle: 'short', timeStyle: 'medium' })
const matches = (job: Job, target: Target) => job.id === target.id && job.attempt === target.attempt

// Keep frames out of the polled snapshot. Only an explicit play can replace the clip.
function current(data: Snapshot, now: number): Snapshot {
  const jobs = data.jobs.filter(j => j.source === 'generated' && j.permission === 'valid' && j.expires * 1000 > now)
  const active = data.active
  return { ...data, jobs, active: active?.id && !jobs.some(j => j.id === active.id) ? null : active }
}

export function Mvp16(props: Props) {
  const [visible, show] = useState(!document.hidden)
  useEffect(() => {
    const update = () => show(!document.hidden)
    const hide = () => show(false)
    document.addEventListener('visibilitychange', update)
    window.addEventListener('pagehide', hide)
    window.addEventListener('pageshow', update)
    return () => {
      document.removeEventListener('visibilitychange', update)
      window.removeEventListener('pagehide', hide)
      window.removeEventListener('pageshow', update)
    }
  }, [])
  return visible && <Jobs {...props} />
}

function Jobs({ request, blocked }: Props) {
  const [data, update] = useState<Snapshot>()
  const [clip, play] = useState<Clip>()
  const [failed, fail] = useState(false)
  const [busy, wait] = useState(false)
  const [retry, refresh] = useState(0)
  const [filter, filterBy] = useState('')
  const [selection, select] = useState('')
  const dispatch = useRef<Send>(() => {})

  useEffect(() => {
    const controller = new AbortController()
    let timer: number
    let inFlight = false
    let queued: Command | undefined
    let stopped = false
    async function send(command: Command) {
      if (stopped || controller.signal.aborted || document.hidden) return
      window.clearTimeout(timer)
      if (command.op !== 'list') wait(true)
      // Serialize clicks behind an outstanding poll, never behind another mutation.
      if (inFlight) {
        queued = command
        return
      }
      inFlight = true
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(15000)])
        const response = await request('jobs', signal, 1, JSON.stringify(command))
        const result: Snapshot = await response.json()
        signal.throwIfAborted()
        if (document.hidden) return
        if (!response.ok || typeof result.error !== 'boolean' || (result.active && !result.active.attempt)) throw Error()
        const next = current(result, Date.now())
        let replacement: Clip | undefined
        if (command.op === 'play') {
          const job = next.jobs.find(j => matches(j, command))
          const run = job?.playback
          const event = job?.events[command.event]
          if (!run || !event || run.count !== run.frames.length ||
              !run.frames.some(f => f.index === event.frame) || !run.frames.some(f => f.index === event.end) ||
              !run.frames.every((f, i) => f.index === run.frames[0].index + i && f.pts === String(f.index * 40000000))) throw Error()
          replacement = { ...command, run }
        }
        for (const job of next.jobs) delete job.playback
        play(old => next.error ? undefined : replacement ?? (old && next.jobs.some(j => matches(j, old) && j.events[old.event]) ? old : undefined))
        update(next)
        if (command.op === 'start' || command.op === 'resume') {
          filterBy('')
          select(next.active?.id ?? ('id' in command ? command.id : ''))
        }
        inFlight = false
        if (queued) {
          const action = queued
          queued = undefined
          void send(action)
        } else {
          wait(false)
          timer = window.setTimeout(() => void send({ op: 'list' }), next.active ? (next.progressive ? 350 : 1000) : 3000)
        }
      } catch {
        if (controller.signal.aborted) return
        stopped = true
        play(undefined)
        update(undefined)
        wait(false)
        fail(true)
      }
    }
    dispatch.current = send
    void send({ op: 'list' })
    return () => { controller.abort(); window.clearTimeout(timer) }
  }, [request, retry])

  // A slow or stalled poll must never extend the local grant.
  useEffect(() => {
    if (!data?.jobs.length) return
    const deadline = Math.min(...data.jobs.map(j => j.expires * 1000))
    const timer = window.setTimeout(() => {
      const now = Math.max(deadline, Date.now())
      update(previous => previous && current(previous, now))
      play(old => old && data.jobs.some(j => matches(j, old) && j.expires * 1000 <= now) ? undefined : old)
    }, Math.ceil(deadline - Date.now()))
    return () => window.clearTimeout(timer)
  }, [data])

  const send: Send = command => dispatch.current(command)
  const active = data?.active
  const running = data?.jobs.find(j => j.id === active?.id)
  const jobs = data?.jobs.filter(j => !filter || j.state === filter) ?? []
  const job = jobs.find(j => j.id === selection) ?? jobs[0]
  return <section className="panel sv-jobs" aria-label="Trabajos locales">
    <p className="eyebrow">V4 · DINOv2-Small · CPU flowbase_strict · Cámara apagada</p>
    <h2>Trabajos locales</h2>
    <p>Inferencia real sobre un dibujo generado con anclaje automático. Este ensayo no demuestra eficacia en vídeo real.</p>
    {failed ? <div role="alert">No se pudo verificar el estado. Se ocultaron los resultados.{' '}
      <button onClick={() => { fail(false); refresh(n => n + 1) }}>Volver a consultar</button></div>
      : !data ? <p role="status">Consultando trabajos…</p> : <>
        {data.error && <p role="alert">Falló el análisis. Se retiró la reproducción. Puedes reanudar un trabajo vigente o iniciar otro.</p>}
        {active ? <div className="sv-job-band">
          <strong role="status">{states[active.state]} · {active.total} cuadros</strong>
          <span> · {Math.floor(active.seconds)} s transcurridos</span>
          {running && active.preview && <Live key={active.attempt} frame={active.preview} />}
          {running && <Progress job={running} />}
          <div className="sv-tools">
            <button disabled={busy || active.state === 'pausing'} onClick={() => send({ op: 'pause', attempt: active.attempt })}>Pausar al final del segmento</button>
            <button disabled={busy} onClick={() => send({ op: 'cancel', attempt: active.attempt })}>Cancelar trabajo</button>
          </div>
          <small>La pausa se aplica al cerrar el segmento. Cancelar conserva los segmentos completos.</small>
        </div> : <Grant progressive={data.progressive} disabled={busy || blocked} send={send} />}
        <div className="sv-job-history">
          <label>Filtrar por estado
            <select value={filter} onChange={e => { filterBy(e.target.value); select('') }}>
              <option value="">Todos los estados</option>
              {Object.entries(states).filter(([key]) => key !== 'starting').map(([key, text]) =>
                <option key={key} value={key}>{text}</option>)}
            </select>
          </label>
          <label>Historial de trabajos · {jobs.length}
            <select disabled={!job} value={job?.id ?? ''} onChange={e => select(e.target.value)}>
              {!job && <option value="">{filter ? 'Sin coincidencias' : 'Sin trabajos vigentes'}</option>}
              {jobs.map(j => <option key={j.id} value={j.id}>{date.format(j.created * 1000)} · {states[j.state]} · {j.id.slice(0, 8)}</option>)}
            </select>
          </label>
        </div>
        {job && <Results key={`${job.id}:${job.attempt}`} job={job} busy={busy} running={job === running}
          idle={!active && !blocked} failed={data.error} send={send} clip={clip && matches(job, clip) ? clip : undefined} />}
      </>}
  </section>
}

function Grant({ job, disabled, send, progressive }: { job?: Job; disabled: boolean; send: Send; progressive?: boolean }) {
  const [allowed, allow] = useState(false)
  const [count, choose] = useState<600 | 1500>(600)
  return <div className="sv-job-band">
    {!job && progressive && <p><strong>Mesa progresiva · 24 s de contenido</strong><br />
      600 cuadros generados. La entrada se ralentiza si la CPU lo necesita. Los resultados se publican por segmento.</p>}
    {!job && !progressive && <label>Duración del dibujo <select value={count} onChange={e => {
      choose(e.target.value === '600' ? 600 : 1500)
      allow(false)
    }}>
      <option value="600">24 s · 600 cuadros</option><option value="1500">60 s · 1500 cuadros</option>
    </select></label>}
    <label className="sv-job-grant"><input type="checkbox" checked={allowed} disabled={disabled}
      onChange={e => allow(e.target.checked)} />
      Autorizo {job ? 'reanudar este trabajo' : 'iniciar este trabajo'} y conservar localmente el dibujo y sus resultados durante un máximo de 300 s desde el inicio, sin renovación.</label>
    <button className="button primary" disabled={!allowed || disabled} onClick={() => {
      allow(false)
      send(job ? { op: 'resume', id: job.id, attempt: job.attempt } : { op: 'start', count, nonce: crypto.randomUUID() })
    }}>{job ? 'Reanudar desde el último segmento completo' : 'Iniciar trabajo'}</button>
  </div>
}

function Live({ frame }: { frame: Preview }) {
  const [fps, show] = useState<number>()
  const loaded = useRef({ start: 0, count: 0 })
  const rate = (n?: number | null) => n == null ? '—' : n.toFixed(1)
  function presented() {
    const now = performance.now()
    if (!loaded.current.start) loaded.current.start = now
    else show(++loaded.current.count * 1000 / (now - loaded.current.start))
  }
  return <section className="sv-live" aria-label="Entrada progresiva">
    <img alt={`Mesa generada · cuadro ${frame.index}`} src={`data:image/jpeg;base64,${frame.jpeg}`} onLoad={presented} />
    <div>
      <p className="eyebrow">Entrada generada · Vista previa</p>
      <strong>Segmento {1 + frame.first / 256} · Cuadro {frame.index}</strong>
      <p>PTS {frame.pts} ns</p>
      <dl>
        <dt>Entrada</dt><dd>{rate(frame.inputFps)} FPS</dd>
        <dt>Procesamiento</dt><dd>{rate(frame.processedFps)} FPS</dd>
        <dt>Visor · imágenes cargadas</dt><dd>{rate(fps)} / s</dd>
        <dt>Captura → consumo</dt><dd>{frame.serviceMs.toFixed(1)} ms</dd>
      </dl>
      <small>Entrega directa, sin cola de entrada ni saltos admitidos. Visor muestreado, sin medición hasta pantalla. Las cajas y acciones se verifican al cerrar el segmento.</small>
    </div>
  </section>
}

function LastConfirmation({ item }: { item: Confirmation }) {
  const [overlay, boxes] = useState(true)
  const [path, traces] = useState(true)
  const [x, y, r, b] = item.track
  const points = []
  for (const rect of [...item.trail].reverse()) {
    if (!rect) break
    points.push(`${(rect[0]+rect[2])/2},${(rect[1]+rect[3])/2}`)
  }
  return <section className="sv-live" aria-label="Última propuesta neuronal">
    <div className="sv-confirmation">
      <img alt={`Confirmación generada ${item.frame}`} src={`data:image/jpeg;base64,${item.image}`} />
      {overlay && <svg className="sv-boxes" viewBox="140 0 360 640" aria-hidden="true">
        <rect x={x} y={y} width={r-x} height={b-y} fill="none" stroke="#26f6d1" strokeWidth="4" />
        {path && <polyline points={points.join(' ')} stroke="white" strokeWidth="3" fill="none" />}
      </svg>}
    </div>
    <div>
      <p className="eyebrow">Última propuesta neuronal · V4</p>
      <strong>{item.action === 'lift' ? 'Levantar' : 'Depositar'} · {(item.frame*.04).toFixed(2)} s</strong>
      <p>Cuadro de confirmación {item.frame}. Plantilla local, sin categoría ni identidad acreditadas.</p>
      <div className="sv-tools">
        <label><input type="checkbox" checked={overlay} onChange={() => boxes(!overlay)} /> Caja</label>
        <label><input type="checkbox" checked={path} disabled={!overlay} onChange={() => traces(!path)} /> Trayectoria</label>
      </div>
    </div>
  </section>
}

function Progress({ job }: { job: Job }) {
  return <div className="sv-job-progress">
    <progress aria-label="Cuadros procesados" value={job.processed} max={job.total} />
    <span>{job.processed} / {job.total} cuadros · {Math.floor(100 * job.processed / job.total)} % · {job.total-job.processed} pendientes</span>
    <small>Segmentos confirmados: {Math.ceil(job.processed / 256)} de {Math.ceil(job.total / 256)}</small>
  </div>
}

function Results({ job, busy, running, idle, failed, send, clip }: {
  job: Job; busy: boolean; running: boolean; idle: boolean; failed: boolean; send: Send; clip?: Clip
}) {
  const [index, go] = useState(0)
  const { id, attempt, events } = job
  const timing = job.metrics
  const event = events[index]
  const run = clip?.event === index ? clip.run : undefined
  const first = run?.frames.findIndex(f => f.index === event?.first) ?? -1
  const confirm = run?.frames.findIndex(f => f.index === event?.frame) ?? -1
  const end = run?.frames.findIndex(f => f.index === event?.end) ?? -1
  function purge(op: 'delete' | 'revoke') {
    const action = op === 'delete' ? 'Eliminar el trabajo' : 'Revocar la autorización'
    if (window.confirm(`¿${action} ${id}? Se borrarán también sus resultados y revisiones.`)) send({ op, id, attempt })
  }
  return <>
    <div className="sv-tools">
      <strong>{states[job.state]}</strong>
      <span>Caduca el {date.format(job.expires * 1000)}</span>
      <button disabled={busy} onClick={() => purge('revoke')}>Revocar autorización</button>
      <button disabled={busy} onClick={() => purge('delete')}>Eliminar trabajo</button>
    </div>
    <small>Trabajo · <code>{id}</code></small>
    {!running && <Progress job={job} />}
    {!run && job.confirmation && <LastConfirmation item={job.confirmation} />}
    {timing && <div className="sv-job-band">
      <strong>Último segmento verificado · {timing.first / 256 + 1}</strong>
      <p>Entrada {timing.inputFps?.toFixed(1)} FPS · Procesamiento {timing.processedFps?.toFixed(1)} FPS · V4 {timing.scoreFps.toFixed(1)} puntuaciones/s ({timing.scored})</p>
      <p>Captura → consumo · p50 {timing.p50Ms.toFixed(1)} ms · p95 {timing.p95Ms.toFixed(1)} ms</p>
      <small>En el prefijo verificado: 0 cuadros omitidos · {job.abstentions} ambiguos · {job.openEnds} finales sin cierre. Sin identidad entre segmentos.</small>
    </div>}
    {job.lost > 0 && <p>Seguimiento perdido en {job.lost} cuadros. No equivale a ausencia del objeto.</p>}
    {idle && (job.state === 'paused' || job.state === 'interrupted') && <Grant job={job} disabled={busy} send={send} />}
    <h3>Acciones propuestas · {events.length} · {events.filter(e => !e.verdict).length} sin revisar</h3>
    {!event ? <p>Sin acciones cerradas para revisar.</p> : <>
      <label>Ir a una acción
        <select value={index} onChange={e => go(Number(e.target.value))}>
          {events.map((item, n) => <option key={item.frame} value={n}>
            {n+1} · {(item.frame * .04).toFixed(2)} s · {item.action === 'lift' ? 'Levantar' : 'Depositar'} · {item.verdict ? verdicts[item.verdict] : 'Pendiente'}
          </option>)}
        </select>
      </label>
      {event.first !== undefined && <p>Segmento {1 + Math.floor(event.frame / 256)} · Inicio {(event.first * .04).toFixed(2)} s · Confirmación {(event.frame * .04).toFixed(2)} s · Fin exclusivo {(event.end * .04).toFixed(2)} s · Duración {((event.end-event.first)*.04).toFixed(2)} s</p>}
      <div className="sv-tools">
        <button disabled={!index || busy} onClick={() => go(index - 1)}>Acción anterior</button>
        <strong role="status">{event.action === 'lift' ? 'Levantar' : 'Depositar'} · Confirmación {event.frame} · Cierre {event.end}</strong>
        <button disabled={index + 1 >= events.length || busy} onClick={() => go(index + 1)}>Acción siguiente</button>
        {!run && <button disabled={busy || !idle || failed} onClick={() => send({ op: 'play', id, attempt, event: index })}>Recuperar secuencia</button>}
      </div>
      {run && first >= 0 && confirm >= first && end >= confirm &&
        <Player key={index} active run={run} focus={{ first, confirm, end }} />}
      {event.verdict ? <p role="status">Revisión registrada · {verdicts[event.verdict]}</p> :
        <div className="sv-tools" role="group" aria-label="Revisión humana">
          <span>Solo se guarda la primera revisión.</span>
          {(['confirm', 'reject', 'uncertain'] as const).map((verdict, i) =>
            <button key={verdict} disabled={busy || running || !run} onClick={() => send({ op: 'review', id, attempt, event: index, verdict })}>
              {['Confirmar', 'Rechazar', 'Duda'][i]}
            </button>)}
        </div>}
    </>}
  </>
}
