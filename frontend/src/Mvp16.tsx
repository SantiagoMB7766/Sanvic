import { useEffect, useRef, useState } from 'react'
import { Player } from './studio/Player'
import type { Run } from './studio/stream'

type Props = {
  request: (profile: string, signal: AbortSignal, speed: number, body: string) => Promise<Response>
  blocked: boolean
}
type Verdict = 'confirm' | 'reject' | 'uncertain'
type Target = { id: string; attempt: string | null }
type Job = Target & {
  source: 'generated' | 'real'
  permission: 'valid' | 'expired' | 'withdrawn'
  state: 'running' | 'paused' | 'pausing' | 'interrupted' | 'complete'
  created: number
  expires: number
  processed: number
  total: number
  lost: number
  events: { action: 'lift' | 'place'; first?: number; frame: number; end: number; verdict: Verdict | null }[]
  playback?: Pick<Run, 'frames' | 'count' | 'step' | 'duration' | 'profile' | 'mode'>
}
type Snapshot = {
  jobs: Job[]
  active: null | { id: string | null; attempt: string; state: 'starting' | 'running' | 'pausing'; total: number; seconds: number }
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
          timer = window.setTimeout(() => void send({ op: 'list' }), next.active ? 1000 : 3000)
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
    <p className="eyebrow">V4 · DINOv2 en CPU · Cámara apagada</p>
    <h2>Trabajos locales</h2>
    <p>Inferencia real sobre un dibujo generado con anclaje automático. Este ensayo no demuestra eficacia en vídeo real.</p>
    {failed ? <div role="alert">No se pudo verificar el estado. Se ocultaron los resultados.{' '}
      <button onClick={() => { fail(false); refresh(n => n + 1) }}>Volver a consultar</button></div>
      : !data ? <p role="status">Consultando trabajos…</p> : <>
        {data.error && <p role="alert">Falló el análisis. Se retiró la reproducción. Puedes reanudar un trabajo vigente o iniciar otro.</p>}
        {active ? <div className="sv-job-band">
          <strong role="status">{states[active.state]} · {active.total} cuadros</strong>
          <span> · {Math.floor(active.seconds)} s transcurridos</span>
          {running && <Progress job={running} />}
          <div className="sv-tools">
            <button disabled={busy || active.state === 'pausing'} onClick={() => send({ op: 'pause', attempt: active.attempt })}>Pausar al final del segmento</button>
            <button disabled={busy} onClick={() => send({ op: 'cancel', attempt: active.attempt })}>Cancelar trabajo</button>
          </div>
          <small>La pausa se aplica al cerrar el segmento. Cancelar conserva los segmentos completos.</small>
        </div> : <Grant disabled={busy || blocked} send={send} />}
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

function Grant({ job, disabled, send }: { job?: Job; disabled: boolean; send: Send }) {
  const [allowed, allow] = useState(false)
  const [count, choose] = useState<600 | 1500>(600)
  return <div className="sv-job-band">
    {!job && <label>Duración del dibujo <select value={count} onChange={e => {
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
