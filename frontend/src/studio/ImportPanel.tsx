import { useEffect, useRef, useState } from 'react'

export type Example = { count: number; bytes: number; digest: string; seconds: number; segments: number; revision: number; neural: string | null; experiment?: 'camera' | 'full' }
type Observation = { action: 'lift' | 'place'; frame: number; end: number; image: string; track: number[] | null; trail: (number[] | null)[] }
type Pulse = { processed: number; first: number; image: string; seconds: number; latencyMs: number }
type Analysis = { mode: string; frames: number; scored?: number; maxChange?: number; events?: Observation[]
  decisions?: Record<string, number>; terminal?: boolean; latencyMs?: number }
type Result = { count: number; peakBytes: number; seconds: number; excludedNs: string
  segments: { first: number; count: number; start: string; last: string; sample?: Analysis }[] }
type Props = {
  examples: Example[]
  request: (profile: string, signal: AbortSignal, speed: number, base?: string, source?: string, revision?: number, sample?: string) => Promise<Response>
  busy: boolean
  onRevision: (digest: string, revision: number) => void
  onBusy: (running: boolean) => void
}

const seconds = (ns: string) => (Number(ns) / 1e9).toLocaleString('es-ES', { minimumFractionDigits: 2 })
const size = (n: number) => (n / 1048576).toLocaleString('es-ES', { maximumFractionDigits: 2 })

function SimulatedCamera() {
  const [live, start] = useState(false)
  const [frame, update] = useState(0)
  const player = useRef<HTMLVideoElement>(null)
  const supported = typeof HTMLCanvasElement.prototype.captureStream === 'function'
  useEffect(() => {
    const preview = player.current
    if (!live || !preview) return
    const canvas = document.createElement('canvas')
    canvas.width = 180
    canvas.height = 320
    const ctx = canvas.getContext('2d')!
    const stream = canvas.captureStream(25)
    preview.srcObject = stream
    const origin = performance.now()
    const timer = window.setInterval(() => {
      const index = Math.floor((performance.now() - origin) / 40)
      if (index >= 1500) { start(false); return }
      const phase = index % 50
      ctx.fillStyle = '#17305c'
      ctx.fillRect(0, 0, 180, 320)
      ctx.fillStyle = '#50debf'
      ctx.fillRect(70, 160 - 2 * Math.min(phase, 50 - phase), 40, 40)
      update(index)
    }, 40)
    return () => {
      clearInterval(timer)
      stream.getTracks().forEach(track => track.stop())
      preview.srcObject = null
    }
  }, [live])

  return <section>
    <h3>Cámara simulada · 25 Hz · máximo 60 s</h3>
    <p>Previsualización independiente sin IA. Sin acceso a cámara, grabación ni envío al servidor.</p>
    <div className="sv-tools">
      {!supported && <span>Simulación no disponible en este navegador.</span>}
      <button disabled={!supported} onClick={() => { if (!live) update(0); start(!live) }}>
        {live ? 'Detener simulación' : 'Iniciar cámara simulada'}
      </button>
      <span>Cuadro simulado {frame} · {(frame / 25).toFixed(2)} s</span>
      {live && <video ref={player} width="90" height="160" muted autoPlay playsInline aria-label="Movimiento simulado" />}
    </div>
  </section>
}

function Review({ events }: { events: Observation[] }) {
  const [index, select] = useState(0)
  const [answers, answer] = useState<Record<number, string>>({})
  const event = events[index]
  if (!event) return <p>Sin acontecimientos con cierre observado.</p>
  const box = event.track
  return <section>
    <h3>Revisión temporal · {index + 1} de {events.length}</h3>
    <p>Predicción: {event.action === 'lift' ? 'levantar' : 'depositar'} · confirmación {event.frame} · cierre {event.end}</p>
    <div style={{ position: 'relative', width: 180 }}>
      <img width="180" height="320" alt="Evidencia de confirmación" src={`data:image/jpeg;base64,${event.image}`} />
      <svg width="180" height="320" aria-label="Trayectoria observada" style={{ position: 'absolute', inset: 0 }}>
        {event.trail.map((point, i) => point && <circle key={i} cx={(point[0]+point[2])/4-70}
          cy={point[3]/2} r="2" fill="#50debf" opacity={(i+1)/event.trail.length} />)}
      </svg>
      {box && <span style={{ position: 'absolute', outline: '2px solid yellow', left: box[0]/2-70,
        top: box[1]/2, width: (box[2]-box[0])/2, height: (box[3]-box[1])/2 }} />}
    </div>
    <p>Decisión humana: {answers[index] ?? 'pendiente'} · solo en pantalla, sin guardar</p>
    <div className="sv-tools">
      <button disabled={!index} onClick={() => select(index-1)}>Anterior</button>
      {['Confirmar', 'Descartar', 'Duda'].map(label => <button key={label} onClick={() => {
        answer({ ...answers, [index]: label }); select(Math.min(events.length-1, index+1))
      }}>{label}</button>)}
      <button disabled={index === events.length-1} onClick={() => select(index+1)}>Siguiente</button>
    </div>
  </section>
}

export function ImportPanel({ examples, request, busy, onBusy, onRevision }: Props) {
  const [index, select] = useState(0)
  const [permission, authorize] = useState('')
  const [running, setRunning] = useState(false)
  const [message, report] = useState('')
  const [result, show] = useState<Result>()
  const [changing, change] = useState(false)
  const [sample, choose] = useState(false)
  const [full, analyze] = useState(false)
  const [pulse, update] = useState<Pulse>()
  const [elapsed, tick] = useState(0)
  const task = useRef<AbortController | null>(null)
  const video = examples[index] ?? examples[0]
  const camera = video.experiment === 'camera'
  const complete = camera || full
  const revision = video.revision
  const blocked = revision % 2 === 1
  useEffect(() => () => { task.current?.abort(); onBusy(false) }, [onBusy])
  useEffect(() => {
    if (!running) return
    const start = performance.now()
    let active = true
    let reading = false
    const timer = window.setInterval(async () => {
      tick((performance.now()-start)/1000)
      if (!complete || reading) return
      reading = true
      try {
        const response = await request(`pulse-${video.digest}`, new AbortController().signal, 1)
        const next: Pulse = await response.json()
        if (active && next.processed) update(next)
      } catch { /* The pulse is only available while the worker holds its grant. */ }
      finally { reading = false }
    }, 350)
    return () => { active = false; clearInterval(timer) }
  }, [running, complete, request, video.digest])

  async function toggle() {
    change(true)
    authorize('')
    show(undefined)
    choose(false)
    analyze(false)
    task.current?.abort()
    try {
      const response = await request(blocked ? 'restore' : 'disable', new AbortController().signal,
        1, undefined, video.digest, revision)
      const data = await response.json()
      if (data.revision !== revision + 1) throw Error()
      onRevision(video.digest, data.revision)
      report(blocked ? 'Vídeo disponible. Autoriza un nuevo ensayo.' : 'Vídeo bloqueado para tu usuario en esta sesión.')
    } catch {
      report('No se pudo verificar el permiso. Vuelve a abrir la sesión.')
    } finally { change(false) }
  }

  async function prepare() {
    if (blocked || changing || busy || task.current || permission !== video.digest) return
    const controller = new AbortController()
    task.current = controller
    update(undefined)
    tick(0)
    setRunning(true)
    onBusy(true)
    authorize('')
    show(undefined)
    report(complete ? 'Ensayo experimental V4 · CPU' : sample ? 'Verificando tiempos y analizando las muestras…' : 'Verificando la copia local y los tiempos de cada segmento…')
    try {
      const response = await request('prepare', controller.signal, 1, undefined, video.digest, revision,
        complete ? video.experiment : sample ? video.neural ?? undefined : undefined)
      const data: Result = await response.json()
      controller.signal.throwIfAborted()
      if (data.count !== video.count || data.segments.length !== video.segments ||
          (sample && data.segments.some(part => part.sample?.mode !== video.neural)) ||
          (complete && data.segments.some(part => part.sample?.mode !== video.experiment ||
            part.sample?.frames !== part.count || !part.sample?.events))) throw Error()
      show(data)
      report(`${complete ? 'Inferencia nueva V4' : 'Preparación verificada'} · ${data.count} cuadros · ${data.segments.length} segmentos`)
    } catch (e) {
      report(controller.signal.aborted ? 'Permiso retirado. Se ha solicitado cancelar el ensayo.' :
        e instanceof Error && e.message === 'Hay otro análisis en curso.' ? e.message :
        complete ? 'Inferencia incompleta. Comprueba recursos, sesión y límite de 60 s. Reautoriza o prueba el muestreo.' :
        'No se pudo verificar el ejemplo. Comprueba la sesión y vuelve a autorizarlo.')
    } finally {
      task.current = null
      setRunning(false)
      onBusy(false)
    }
  }

  return <section className="panel sv-import">
    <p className="eyebrow">Importación local · Solo ejemplos generados</p>
    <h2>Preparar un vídeo largo</h2>
    <p>{camera ? 'Cámara sintética con IA.' : full ? 'Todos los cuadros con V4.' : sample ? 'Muestreo parcial con IA.' : 'Preparación sin inferencia.'} Sin guardar alertas. Los vídeos privados siguen desactivados.</p>
    <div className="sv-tools">
      <select aria-label="Vídeo de ensayo" disabled={running || changing} value={index} onChange={event => {
        select(Number(event.target.value)); choose(false); analyze(false); authorize(''); show(undefined); report('')
      }}>
        {examples.map((item, i) => <option key={item.digest} value={i}>{item.experiment === 'camera' ? 'Cámara IA · mesa' : 'Dibujo'} · {item.seconds} s · {item.count} cuadros</option>)}
      </select>
      <span>{size(video.bytes)} MiB · {video.segments} segmentos · hasta 256 cuadros por segmento</span>
    </div>
    <button disabled={changing} onClick={toggle}>{blocked ? 'Volver a habilitar vídeo' : 'Bloquear este vídeo'}</button>
    {camera && <p>Servidor · 25 Hz máximos · captura bajo demanda, un cuadro en vuelo. La imagen se actualiza por sondeo.</p>}
    {video.experiment === 'full' && <label><input type="checkbox" checked={full} disabled={running || changing || blocked}
      onChange={event => { analyze(event.target.checked); choose(false); authorize(''); show(undefined); report('') }} />
      Inferencia completa experimental V4 · reinicio por segmento · límite 60 s</label>}
    {!camera && !full && video.neural && <label><input type="checkbox" checked={sample} disabled={running || changing || blocked}
      onChange={event => { choose(event.target.checked); authorize(''); show(undefined); report('') }} />
      Analizar el primer segundo de cada segmento con {video.neural} · {25 * video.segments} de {video.count} cuadros
    </label>}
    <label><input type="checkbox" checked={permission === video.digest} disabled={running || changing || blocked}
      onChange={event => authorize(event.target.checked ? video.digest : '')} /> Autorizar una preparación temporal de este vídeo</label>
    <div className="sv-tools">
      {running ? <><button onClick={() => task.current?.abort()}>Retirar permiso y cancelar</button>
        <progress aria-label="Preparando segmentos" max={video.count} value={pulse?.processed} />
        <span>{elapsed.toFixed(1)} s</span>
        {complete && (pulse ? <>
          <img width="90" height="160" alt="Último cuadro procesado" src={`data:image/jpeg;base64,${pulse.image}`} />
          <span>Conectada · segmento {1+pulse.first/256} · {pulse.processed} procesados · {video.count-pulse.processed} pendientes ·
            {' '}{(pulse.processed/pulse.seconds).toFixed(1)} FPS captura y proceso · {pulse.latencyMs.toFixed(1)} ms/cuadro</span>
        </> : 'Preparando fuente y modelo…')}</> :
        <button className="button primary" disabled={blocked || changing || busy || permission !== video.digest} onClick={prepare}>{camera ? 'Iniciar cámara IA' : full ? 'Analizar todos los cuadros' : sample ? 'Preparar y analizar muestras' : 'Preparar segmentos'}</button>}
      <span role="status">{message}</span>
    </div>
    {result && <>
      <div className="sv-parts" aria-hidden="true">{result.segments.map((part, i) =>
        <div key={part.first} style={{ flex: part.count }}>{i+1}</div>)}</div>
      <ol>{result.segments.map(part => <li key={part.first}>
        Cuadros {part.first}–{part.first+part.count-1} · {seconds(part.start)}–{seconds(part.last)} s
        {part.sample?.decisions ? <div>V4 · {part.sample.scored} puntuados · {Object.entries(part.sample.decisions).map(([k,v]) => `${k}: ${v}`).join(' · ')}
          {part.sample.terminal && ' · cierre no observado al final'}</div> : part.sample && <div>{part.sample.mode} · primeros {part.sample.frames} cuadros · {
          part.sample.scored !== undefined ? part.sample.scored + ' puntuados' :
            'cambio máximo entre descriptores ' + part.sample.maxChange?.toFixed(4)}</div>}
      </li>)}</ol>
      {complete && <>
        <p>Reloj íntegro · 0 omitidos · 0 descartados · {(result.count/result.seconds).toFixed(1)} FPS sin carga inicial</p>
        {camera && <p>Guion del generador, no predicción: subida y depósito; lateral, reposo y oclusión; subida incompleta.</p>}
        <Review events={result.segments.flatMap(part => part.sample?.events ?? [])} />
      </>}
      <small>Uniones y cola del reloj · {seconds(result.excludedNs)} s.
        {' '}Mayor segmento · {size(result.peakBytes)} MiB. Procesamiento · {result.seconds.toFixed(2)} s.
        {' '}Copias de trabajo eliminadas.</small>
    </>}
    <SimulatedCamera />
  </section>
}
