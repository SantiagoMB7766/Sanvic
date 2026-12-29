import { VisualReview } from './VisualReview'
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { ImportPanel, type Example } from './ImportPanel'
import { Player } from './Player'
import { Mvp16 } from '../Mvp16'
import { LibraryView } from './Evidence'
import { collect } from './stream'
import { DemoHistory, DemoDiagnostic, Diagnostic, ReplayLinks, type DemoRun, type ReplayTarget, type Summary } from './DemoHistory'
import { DemoStart, DemoStatus } from './DemoStart'
import { Notice } from '../ui/components'
import './studio.css'

type Props = {
  active: boolean
  actions?: (target?: ReplayTarget) => void
  request: (profile: string, signal: AbortSignal, speed?: number, base?: string, source?: string, revision?: number, sample?: string) => Promise<Response>
}

function GeneratedFile({ select, sample, avi, drawings, choose }: { select: (signal: boolean) => void; sample?: string; avi: boolean; drawings?: Record<number,string>; choose: (count?: number) => void }) {
  const [message, show] = useState('')
  const pending = useRef(0)
  useEffect(() => () => { pending.current++ }, [])
  async function check(file?: File) {
    if (!file) return
    const id = ++pending.current
    choose()
    show('Verificando la copia local…')
    if (file.size > 0 && file.size <= 2**21) {
      let hash: Uint8Array
      try { hash = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer())) }
      catch { if (pending.current === id) show('No se pudo leer el archivo.'); return }
      if (pending.current !== id) return
      const digest = Array.from(hash, b => b.toString(16).padStart(2,'0')).join('')
      if (drawings && /\.mp4$/i.test(file.name)) {
        const count = [50,265].find(n => drawings[n] === digest)
        if (count) {
          choose(count)
          show(`MP4 generado verificado · ${count} cuadros · 180 × 320 · 25 Hz. Selecciona la base de cada segmento.`)
          return
        }
      }
      if (digest === sample) {
        select(true)
        show('Señal verificada · MKV FFV1, 640 × 640, 50 cuadros VFR. Elige un detector o solo reproducción.')
        return
      }
      if (avi && digest ===
        '7714dd642a10d4e0208627452b829e84a25978f7f9173ae81912a8b3cc614c57') {
        select(false)
        show('Copia canónica reconocida · AVI FFV1, 128 × 128, 40 cuadros, 8 s. Pulsa Analizar.')
        return
      }
    }
    show('Archivo distinto de los ejemplos generados. No se ha importado.')
  }
  return <details onDragOver={e => e.preventDefault()} onDrop={e => {
    e.preventDefault()
    void check(e.dataTransfer.files[0])
  }}>
    <summary>Seleccionar vídeo generado {drawings?.[50] && '· MP4 V4'} {sample && '· signal.mkv'} {avi && '· c3.avi'}</summary>
    {drawings?.[50] && <p>En la carpeta de access.json, elige dibujo-50.mp4 o dibujo-265.mp4. TRAIN, DEV y TEST están desactivados.</p>}
    <p>Arrastra o elige un ejemplo. Solo se comprueba la huella en esta pestaña. El motor lee su copia local; DINO usa derivados y el reloj del ensayo.</p>
    <input type="file" accept=".avi,.mkv,.mp4" aria-label="Vídeo generado" onChange={e => { void check(e.target.files?.[0]); e.target.value = '' }} />
    <p role="status">{message}</p>
  </details>
}

function Preview({ active }: { active: boolean }) {
  const [file, choose] = useState<File>()
  const [message, show] = useState('')
  const video = useRef<HTMLVideoElement>(null)
  useEffect(() => {
    if (!active) video.current?.pause()
  }, [active])
  useEffect(() => {
    if (!file || !video.current) return
    const url = URL.createObjectURL(file)
    const player = video.current
    player.src = url
    return () => { player.pause(); player.removeAttribute('src'); player.load(); URL.revokeObjectURL(url) }
  }, [file])
  function open(next?: File) {
    if (!next) return
    if (!/\.(mp4|mov|avi|mkv)$/i.test(next.name) || !next.size || next.size > 2**31) {
      choose(undefined)
      show('Formato no admitido, vacío o superior a 2 GiB.')
    } else { choose(next); show('Abriendo…') }
  }
  return <section className="panel" onDragOver={e => e.preventDefault()} onDrop={e => {
    e.preventDefault()
    open(e.dataTransfer.files[0])
  }}>
    <h2>Vista previa experimental · sin inferencia</h2>
    <p>Solo vídeo autorizado. Arrastra un archivo o selecciónalo. Reloj aproximado del navegador, sin PTS acreditados.</p>
    <input type="file" accept=".mp4,.mov,.avi,.mkv" onChange={e => { open(e.target.files?.[0]); e.target.value = '' }} />
    <p role="status">{message}</p>
    {file && <video key={file.lastModified} ref={video} controls playsInline preload="metadata"
      onLoadedMetadata={({ currentTarget: v }) => show(`${v.videoWidth} × ${v.videoHeight} · ${v.duration.toFixed(2)} s · ${file.size} B`)}
      onError={() => show('No se puede decodificar este archivo en el navegador.')} />}
  </section>
}

export function Studio({ active, request, actions }: Props) {
  const [examples, setExamples] = useState<Example[]>([])
  const [preparing, setPreparing] = useState(false)
  const [visual, setVisual] = useState(false)
  const [models, setModels] = useState<Record<string, string>>({})
  const [jobs, setJobs] = useState(false)
  const [sample, setSample] = useState<string>()
  const [drawing, setDrawing] = useState<string>()
  const [drawings, setDrawings] = useState<Record<number,string>>()
  const [base, setBase] = useState<string>()
  const [extended, previews] = useState<string[]>()
  const [long, expand] = useState(false)
  const [second, reanchor] = useState<string>()
  const [allowed, authorize] = useState(false)
  const [profile, select] = useState('Video')
  const [speed, setSpeed] = useState(1)
  const [history, update] = useState<DemoRun[]>([])
  const [summaries, summarize] = useState<Summary[]>([])
  const [run, view] = useState<DemoRun>()
  const sequence = useRef(0)
  const [busy, setBusy] = useState(false)
  const [frames, progress] = useState<{ received: number; total: number }>()
  const [status, report] = useState('')
  const [failure, fail] = useState('')
  const [incident, setIncident] = useState('')
  const [resources, setResources] = useState<'loading' | 'ready' | 'failed'>('loading')
  const ready = resources === 'ready'
  const resultHeading = useRef<HTMLHeadingElement>(null)
  const current = useRef<AbortController | null>(null)
  const reference = useMemo(() => {
    if (!run || !['YOLOX-S', 'NanoDet'].includes(run.profile)) return
    // Both detector profiles use the same immutable signal within a launch.
    return history.find(other => other.profile !== run.profile && ['YOLOX-S', 'NanoDet'].includes(other.profile) &&
      other.count === run.count && other.duration === run.duration && other.frames.every((f, n) =>
        f.index === run.frames[n].index && f.pts === run.frames[n].pts && f.jpeg === run.frames[n].jpeg))
  }, [run, history])
  useEffect(() => {
    if (!active || resources !== 'loading') return
    const controller = new AbortController()
    const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(8000)])
    request('models', signal).then(r => r.json()).then(data => {
      signal.throwIfAborted()
      if (!data.profiles) throw new Error('Servicio de estudio no disponible')
      setModels(data.profiles)
      setVisual(data.visualReview === true)
      setJobs(data.jobs === true)
      setExamples(data.imports ?? [])
      setSample(data.sample)
      setDrawing(data.drawing)
      setDrawings(data.drawings)
      previews(data.extended)
      if (data.profiles['YOLOX-S'] === 'Verificado') select('YOLOX-S')
      setResources('ready')
      report('Listo para analizar.')
    }).catch(() => { if (!controller.signal.aborted) setResources('failed') })
    return () => controller.abort()
  }, [request, active, resources])
  useEffect(() => () => current.current?.abort(), [request])
  function prepare(next: string) {
    authorize(false)
    select(next)
    view(undefined)
    fail('')
    report('Listo para analizar.')
  }
  function focusResult() {
    resultHeading.current?.focus({ preventScroll: true })
    resultHeading.current?.scrollIntoView({ block: 'start' })
  }
  // A queued animation frame can run before React commits the new heading.
  useLayoutEffect(() => {
    if (run) focusResult()
  }, [run])
  function showResult(result: DemoRun) {
    if (result === run) focusResult()
    view(result)
    fail('')
  }
  function clearHistory() {
    update([]); summarize([]); view(undefined); fail(''); report('Listo para analizar.')
  }
  async function start(target = profile) {
    if (!ready || current.current || preparing) return
    const task = new AbortController()
    current.current = task
    select(target)
    if (target === 'V4' || run?.profile === 'V4') view(undefined)
    progress(undefined)
    fail('')
    setBusy(true)
    report(`Procesando · ${target}`)
    // The local worker can spend up to 60 s starting. Bound a stalled stream,
    // not the total duration, and never retry an analysis automatically.
    let stalled = false
    let stage = 'solicitud'
    let observed = 0
    const timeout = () => { stalled = true; task.abort() }
    let timer = window.setTimeout(timeout, 75000)
    // A reload can leave the paced reader occupying the service until EOF.
    // Abort only this request, via its existing job-scoped cancellation.
    const leavePage = () => task.abort()
    if (target === 'AVI') window.addEventListener('pagehide', leavePage)
    try {
      const response = await request(target, task.signal, speed, long ? `${base};${second}` : base, drawings?.[long ? 265 : 50])
      stage = 'lectura'
      const result = await collect(response, target, (received, total) => {
        observed = received
        window.clearTimeout(timer)
        timer = window.setTimeout(timeout, 75000)
        progress({ received, total })
      })
      task.signal.throwIfAborted()
      const { id, profile: name, date, seconds, mode } = result
      const number = ++sequence.current
      const entry = { ...result, number }
      summarize(previous => [{ id, profile: name, date, seconds, mode, number }, ...previous.slice(0, 19)])
      update(previous => [entry, ...previous.slice(0,4)])
      showResult(entry)
      report(`Análisis completado. ${result.mode} · ${result.count} cuadros`)
    } catch (e) {
      report('')
      // Never interpolate a response, URL, exception or user-supplied profile.
      const mode = ['Video', 'Trayectoria', 'AVI', 'DINO'].includes(target) ? target : 'otro perfil'
      const code = stalled ? 'espera agotada' : task.signal.aborted ? 'cancelación' : 'error'
      setIncident(`Sanvic Studio · demo generada · ${mode} · ${stage} · ${code} · ${observed} cuadros recibidos`)
      fail(stalled ? 'Sin respuesta durante 75 s. Se interrumpió la espera.' :
        task.signal.aborted ? 'Lectura cancelada. Puedes iniciar otro análisis.' :
        e instanceof Error && !(e instanceof TypeError || e instanceof DOMException || e instanceof SyntaxError)
          ? e.message : 'No se pudo leer el análisis. Comprueba el servicio local.')
    } finally {
      window.clearTimeout(timer)
      window.removeEventListener('pagehide', leavePage)
      current.current = null; setBase(undefined); reanchor(undefined); authorize(false); setBusy(false)
    }
  }
  const quick = !drawing && !jobs
  const feedback = <>
    <DemoStatus busy={busy} status={status} frames={frames} failure={failure} cancel={() => current.current?.abort()} />
    {failure && <Diagnostic text={incident} title="Copiar incidencia" success="Incidencia copiada." />}
  </>
  return <div hidden={!active} className="studio">
    <p className="eyebrow">Laboratorio local · demostración generada</p>
    <h1>Analizar vídeo</h1>
    {active && ready && visual && <VisualReview request={request} />}
    {!ready && (resources === 'failed' ? <Notice error>
      <span>No se pudieron consultar los recursos. Si reiniciaste Studio, abre la nueva URL.
        {' '}<button onClick={() => setResources('loading')}>Reintentar consulta</button></span>
    </Notice> : <p role="status">Consultando recursos…</p>)}
    {ready && quick && <DemoStart replay={models.DINO === 'Replay verificado'} disabled={busy || preparing}
      start={start}>{feedback}
      {actions && !busy && <button onClick={() => actions()}>Historial de acciones y revisiones</button>}
      {!busy && examples.length > 0 && <button disabled={preparing} onClick={() => document.getElementById('sv-profile')?.focus()}>
        Otros perfiles de demo
      </button>}
    </DemoStart>}
    {active && jobs && <Mvp16 request={request} blocked={busy || preparing} />}
    {!busy && drawing && <section className="panel">
      <h2>Tu primera demostración</h2>
      <p>1. Selecciona la base del objeto. 2. Autoriza el ensayo. 3. Revisa las predicciones en Acciones observables.</p>
      <button className="button primary" disabled={preparing} onClick={() => {
        prepare('V4'); expand(false); setBase(undefined); reanchor(undefined)
        requestAnimationFrame(() => document.getElementById('sv-anchor')?.scrollIntoView({ block: 'center' }))
      }}>Iniciar demostración con IA · 2 s de vídeo</button>
    </section>}
    {!drawing && examples.length > 0 && <p>V4 no disponible. Comprueba el adaptador y los pesos locales con el lanzador.</p>}
    {active && examples.length > 0 && <ImportPanel key={profile} examples={examples} request={request}
      busy={busy} onBusy={setPreparing} onRevision={(digest, revision) =>
        setExamples(old => old.map(item => item.digest === digest ? { ...item, revision } : item))} />}
    {!busy && !preparing && (sample || models.AVI || models.DINO === 'Replay verificado') && <GeneratedFile sample={sample}
      drawings={drawings} choose={count => {
        setBase(undefined); reanchor(undefined); authorize(false); expand(count === 265)
        prepare(count ? 'V4' : 'Video')
      }}
      avi={!!models.AVI || models.DINO === 'Replay verificado'}
      select={signal => prepare(signal ? (models['YOLOX-S'] === 'Verificado' ? 'YOLOX-S' : 'Video') : models.AVI ? 'AVI' : 'DINO')} />}
    <h2>Laboratorio · perfiles y reproducciones</h2>
    <div className="sv-tools">
      <select id="sv-profile" aria-label="Perfil de análisis" value={profile} disabled={!ready || busy || preparing} onChange={e => {
        prepare(e.target.value)
      }}>
        <option value="Video">Señal · sin inferencia</option>
        <option value="Trayectoria">Dibujo original · asociación geométrica</option>
        {Object.entries(models).filter(([,state]) => ['Verificado','Replay verificado','Validar al ejecutar'].includes(state))
          .map(([name,state]) => <option key={name} value={name}>
          {name === 'V4' ? 'V4 · dibujo nuevo con anclaje manual' : name === 'AVI' ? 'AVI · directo simulado' : name === 'DINO' ? 'Símbolos · replay DINOv2' : name === 'DINO-CPU' ? 'Símbolos · ejecutar DINOv2' : `Señal · ${name} CPU`} · {state}</option>)}
      </select>
      {profile === 'AVI' && <select aria-label="Reloj simulado" value={speed} disabled={busy} onChange={e => { prepare(profile); setSpeed(+e.target.value) }}>
        {[1,2,4].map(v => <option value={v} key={v}>Fuente ×{v}</option>)}
      </select>}
      {!busy &&
        <button className="button primary" disabled={!ready || preparing || (profile === 'V4' && (!base || !allowed || (long && !second)))} onClick={e => {
          if (e.detail < 2) void start()
        }}>
          {profile === 'V4' ? 'Analizar y guardar cierres generados' : 'Analizar'}</button>}
      {!quick && feedback}
    </div>
    {profile === 'V4' && drawing && !busy && <section className="panel" id="sv-anchor">
      <h2>{long ? 'Dos segmentos · 256 + 9 cuadros · 10,60 s' : 'Primer cuadro · 50 cuadros a 25 Hz · 2 s'}</h2>
      {extended && <label><input type="checkbox" checked={long} onChange={e => {
        prepare(profile); expand(e.target.checked); setBase(undefined); reanchor(undefined); authorize(false)
      }} /> Ensayo largo con reanclaje</label>}
      <p>Pulsa el centro del borde inferior del cuadrado. Se usará la región de 24 × 24 encima del punto. Solo material generado.</p>
      <button onClick={() => {
        prepare(profile); setBase('90,200'); reanchor(long ? '90,188' : undefined)
      }}>Usar puntos iniciales del dibujo generado</button>
      <div className="sv-tools">{(long && extended ? extended : [drawing]).map((src,i) => {
        const point = i ? second : base
        return <div key={i}><p>Segmento {i+1} · {i ? '10,24' : '0'} s · {point || 'Sin base'}</p>
        <div style={{ position:'relative', width:180, height:320 }}>
        <img src={`data:image/jpeg;base64,${src}`} width="180" height="320" alt={i ? 'Reanclaje del dibujo' : 'Base del dibujo generado'}
          style={{ cursor:'crosshair' }} onClick={e => {
            prepare(profile)
            const rect = e.currentTarget.getBoundingClientRect()
            const x = Math.round((e.clientX-rect.left)*180/rect.width)
            const y = Math.round((e.clientY-rect.top)*320/rect.height)
            const assign = i ? reanchor : setBase
            assign(x >= 12 && x <= 168 && y >= 24 && y <= 319 ? `${x},${y}` : undefined)
          }} />
        {point && <span style={{ position:'absolute', pointerEvents:'none', left:+point.split(',')[0]-12,
          top:+point.split(',')[1]-24, width:24, height:24, outline:'2px solid yellow' }} />}
      </div></div>})}</div>
      <label><input type="checkbox" disabled={!base || (long && !second)} checked={allowed} onChange={e => authorize(e.target.checked)} />
        Autorizar este ensayo y conservar localmente los cuadros generados y sus resultados</label>
      <p>{!base ? 'Falta seleccionar la base.' : long && !second ? 'Selecciona también la base del segundo segmento.' : `Base ${base}. Autoriza el ensayo para continuar.`} Los cierres se revisan en Acciones observables. Cancelar no borra cierres ya enviados.</p>
    </section>}
    {drawing && active && !busy && <LibraryView request={request} clear={clearHistory} />}
    <DemoHistory history={history} summaries={summaries} run={busy ? undefined : run} busy={busy} clear={clearHistory} actions={actions}
      show={item => { showResult(item); report(`Historial · #${item.number} · ${item.profile}`) }} />
    {ready && !busy && (!run ? <div className="panel sv-empty"><h2>{history.length ? 'Selecciona un resultado del historial o inicia otro análisis' : 'Sin resultados en esta sesión'}</h2>
      <p>La señal permite recorrer los cuadros. El dibujo muestra una trayectoria geométrica. Ninguno genera alertas para revisar.</p></div> :
      <>
        <h2 tabIndex={-1} ref={resultHeading} className="sv-result">{failure ? 'Resultado anterior' : 'Resultado'} #{run.number} · {run.profile} · {run.date}</h2>
        <ReplayLinks run={run} actions={actions} />
        {['Video', 'Trayectoria', 'AVI'].includes(run.profile) && <p>Sin alertas de revisión en este perfil.</p>}
        <details><summary>Monitor · {run.profile} · {run.count} cuadros · {run.seconds.toFixed(3)} s de servidor · Diagnóstico</summary>
          <DemoDiagnostic key={run.id} run={run} />
          {['YOLOX-S', 'NanoDet'].includes(run.profile.split('+')[0]) && <p>{run.frames.filter(f => f.boxes.length).length} cuadros con localización · {run.frames.reduce((n,f) => n + f.boxes.length,0)} cajas. No mide precisión.</p>}
          {run.profile.endsWith('+MobileNet') && <p>Control del dibujo (coseno ≥ 0,99): {run.frames.filter(f => f.reference?.label).length} referencias y {run.frames.filter(f => f.boxes.some(b => b.control?.label)).length} cuadros con recorte detectado aceptado. No valida categorías reales.</p>}
          {(run.profile.startsWith('DINO') || run.profile === 'V4') && <p>{run.frames.filter(f => f.result?.end_ns).length} cierres · {run.frames.filter(f => f.interrupted || f.eof || (f.result && !f.result.end_ns)).length} abstenciones del productor · {run.frames.filter(f => f.decision === 'warmup').length} cuadros de calentamiento. Sin exposición revisada acreditada.</p>}
          <p>{(run.count/run.seconds).toFixed(1)} cuadros/s con envío al flujo. Sin garantía de tiempo real.</p>
        </details>
        <Player key={run.id} run={run} active={active} reference={reference} />
      </>)}
    <details><summary>Modelos disponibles y revisión</summary>
      {Object.entries(models).map(([name,state]) => <p key={name}>{name} · {state}</p>)}
      <p>Detectores experimentales ONNX · OpenCV CPU. DINOv2: replay de predicciones guardadas o inferencia nueva en CPU, cotejada sobre símbolos generados.</p>
      <p>V4 experimental · {drawing ? 'solo dibujo generado' : 'no disponible'}. Requiere la cabeza flowbase_strict, DINOv2-Small y una región inicial manual. Sin entrada privada habilitada.</p>
      <p>Sin cobertura no significa fondo. Una confirmación todavía necesita un borde final válido para cerrar. Una abstención no entrega una alerta.</p>
      <p>El AVI usa PTS de contenedor desde cero. El ensayo DINO tiene su propio origen e índices. No se infiere continuidad física.</p>
      <p>Las alertas sintéticas del panel son ejemplos independientes. En la composición con Acciones observables revisa los cierres del replay.</p>
    </details>
    {import.meta.env.VITE_STUDIO_PREVIEW === 'experimental' && <Preview active={active} />}
  </div>
}
