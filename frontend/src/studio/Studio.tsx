import { useEffect, useMemo, useRef, useState } from 'react'
import { Player } from './Player'
import { collect } from './stream'
import type { Run } from './stream'
import './studio.css'

type Props = { active: boolean; request: (profile: string, signal: AbortSignal, speed?: number, base?: string) => Promise<Response> }

function GeneratedFile({ select, sample, avi }: { select: (signal: boolean) => void; sample?: string; avi: boolean }) {
  const [message, show] = useState('')
  async function check(file?: File) {
    if (!file) return
    if (file.size > 0 && file.size <= 2**21) {
      const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', await file.arrayBuffer()))
      const digest = Array.from(hash, b => b.toString(16).padStart(2,'0')).join('')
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
    <summary>Seleccionar vídeo generado {sample && '· signal.mkv'} {avi && '· c3.avi'}</summary>
    <p>Arrastra o elige un ejemplo. Solo se comprueba la huella en esta pestaña. El motor lee su copia local; DINO usa derivados y el reloj del ensayo.</p>
    <input type="file" accept=".avi,.mkv" aria-label="Vídeo generado" onChange={e => { void check(e.target.files?.[0]); e.target.value = '' }} />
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

export function Studio({ active, request }: Props) {
  const [models, setModels] = useState<Record<string, string>>({})
  const [sample, setSample] = useState<string>()
  const [drawing, setDrawing] = useState<string>()
  const [base, setBase] = useState<string>()
  const [profile, select] = useState('Video')
  const [speed, setSpeed] = useState(1)
  const [history, update] = useState<Run[]>([])
  const [summaries, summarize] = useState<Pick<Run, 'id' | 'profile' | 'date' | 'seconds' | 'mode'>[]>([])
  const [run, view] = useState<Run>()
  const [busy, setBusy] = useState(false)
  const [percent, progress] = useState(0)
  const [status, report] = useState('Consultando recursos…')
  const current = useRef<AbortController | null>(null)
  const reference = useMemo(() => {
    if (!run || !['YOLOX-S', 'NanoDet'].includes(run.profile)) return
    // Both detector profiles use the same immutable signal within a launch.
    return history.find(other => other.profile !== run.profile && ['YOLOX-S', 'NanoDet'].includes(other.profile) &&
      other.count === run.count && other.duration === run.duration && other.frames.every((f, n) =>
        f.index === run.frames[n].index && f.pts === run.frames[n].pts && f.jpeg === run.frames[n].jpeg))
  }, [run, history])
  useEffect(() => {
    const controller = new AbortController()
    request('models', controller.signal).then(r => r.json()).then(data => {
      if (controller.signal.aborted) return
      if (!data.profiles) throw new Error('Servicio de estudio no disponible')
      setModels(data.profiles)
      setSample(data.sample)
      setDrawing(data.drawing)
      if (data.profiles['YOLOX-S'] === 'Verificado') select('YOLOX-S')
      report('Listo para analizar.')
    }).catch(() => { if (!controller.signal.aborted) report('Inicia tools.studio y usa su URL local.') })
    return () => { controller.abort(); current.current?.abort() }
  }, [request])
  async function start() {
    if (current.current) return
    const task = new AbortController()
    current.current = task
    progress(0)
    setBusy(true)
    report(`Procesando · ${profile}`)
    try {
      const response = await request(profile, task.signal, speed, base)
      const result = await collect(response, profile, (n,total) => progress(100*n/total))
      task.signal.throwIfAborted()
      const { id, profile: name, date, seconds, mode } = result
      summarize(previous => [{ id, profile: name, date, seconds, mode }, ...previous.slice(0, 19)])
      update(previous => [result, ...previous.slice(0,4)])
      view(result)
      report('Análisis completado.')
    } catch (e) {
      report(task.signal.aborted ? 'Cancelado. Puedes reiniciar desde el principio.' :
        e instanceof Error ? e.message : 'No se pudo completar el análisis.')
    } finally { current.current = null; setBase(undefined); setBusy(false) }
  }
  return <div hidden={!active} className="studio">
    <p className="eyebrow">Laboratorio local · demostración generada</p>
    <h1>Analizar vídeo</h1>
    {!busy && (sample || models.AVI || models.DINO === 'Replay verificado') && <GeneratedFile sample={sample}
      avi={!!models.AVI || models.DINO === 'Replay verificado'}
      select={signal => select(signal ? (models['YOLOX-S'] === 'Verificado' ? 'YOLOX-S' : 'Video') : models.AVI ? 'AVI' : 'DINO')} />}
    <div className="sv-tools">
      <select aria-label="Perfil de análisis" value={profile} disabled={busy} onChange={e => select(e.target.value)}>
        <option value="Video">Señal · sin inferencia</option>
        <option value="Trayectoria">Dibujo original · asociación geométrica</option>
        {Object.entries(models).map(([name,state]) => <option key={name} value={name}
          disabled={!['Verificado','Replay verificado','Validar al ejecutar'].includes(state)}>
          {name === 'V4' ? 'V4 · dibujo nuevo con anclaje manual' : name === 'AVI' ? 'AVI · directo simulado' : name === 'DINO' ? 'Símbolos · replay DINOv2' : name === 'DINO-CPU' ? 'Símbolos · ejecutar DINOv2' : `Señal · ${name} CPU`} · {state}</option>)}
      </select>
      {profile === 'AVI' && <select aria-label="Reloj simulado" value={speed} disabled={busy} onChange={e => setSpeed(+e.target.value)}>
        {[1,2,4].map(v => <option value={v} key={v}>Fuente ×{v}</option>)}
      </select>}
      {busy ? <button onClick={() => current.current?.abort()}>Cancelar</button> :
        <button className="button primary" disabled={profile === 'V4' && !base} onClick={start}>
          {profile === 'V4' ? 'Analizar y guardar cierres generados' : 'Analizar'}</button>}
      <span role="status">{status}</span>
      {busy && <progress aria-label="Procesamiento" max="100" value={percent} />}
    </div>
    {profile === 'V4' && drawing && !busy && <section className="panel">
      <h2>Primer cuadro · 50 cuadros a 25 Hz · 2 s</h2>
      <p>Pulsa el centro del borde inferior del cuadrado. Se usará la región de 24 × 24 encima del punto. Solo material generado.</p>
      <div style={{ position:'relative', width:180, height:320 }}>
        <img src={`data:image/jpeg;base64,${drawing}`} width="180" height="320" alt="Base del dibujo generado"
          style={{ cursor:'crosshair' }} onClick={e => {
            const rect = e.currentTarget.getBoundingClientRect()
            const x = Math.round((e.clientX-rect.left)*180/rect.width)
            const y = Math.round((e.clientY-rect.top)*320/rect.height)
            setBase(x >= 12 && x <= 168 && y >= 24 && y <= 319 ? `${x},${y}` : undefined)
          }} />
        {base && <span style={{ position:'absolute', pointerEvents:'none', left:+base.split(',')[0]-12,
          top:+base.split(',')[1]-24, width:24, height:24, outline:'2px solid yellow' }} />}
      </div>
      <p>{base ? `Base ${base}` : 'Falta seleccionar la base.'} Los cierres se revisan en Acciones observables. Cancelar no borra cierres ya enviados.</p>
    </section>}
    {!run ? <div className="panel sv-empty"><h2>Sin resultados en esta sesión</h2>
      <p>Elige la señal móvil para probar un detector o los símbolos para explorar predicciones temporales guardadas, si están disponibles.</p></div> :
      <>
        {busy && <p>Se conserva el último resultado completo mientras termina el nuevo análisis.</p>}
        <Player key={run.id} run={run} active={active} reference={reference} />
        <details open><summary>Monitor · {run.profile} · {run.count} cuadros · {run.seconds.toFixed(3)} s de servidor</summary>
          {['YOLOX-S', 'NanoDet'].includes(run.profile.split('+')[0]) && <p>{run.frames.filter(f => f.boxes.length).length} cuadros con localización · {run.frames.reduce((n,f) => n + f.boxes.length,0)} cajas. No mide precisión.</p>}
          {run.profile.endsWith('+MobileNet') && <p>Control del dibujo (coseno ≥ 0,99): {run.frames.filter(f => f.reference?.label).length} referencias y {run.frames.filter(f => f.boxes.some(b => b.control?.label)).length} cuadros con recorte detectado aceptado. No valida categorías reales.</p>}
          {(run.profile.startsWith('DINO') || run.profile === 'V4') && <p>{run.frames.filter(f => f.result?.end_ns).length} cierres · {run.frames.filter(f => f.interrupted || f.eof || (f.result && !f.result.end_ns)).length} abstenciones del productor · {run.frames.filter(f => f.decision === 'warmup').length} cuadros de calentamiento. Sin exposición revisada acreditada.</p>}
          <p>CPU medida {run.cpu.toFixed(3)} s · carga {run.load.toFixed(3)} s · inferencia {run.inference.toFixed(3)} s · JPEG {run.encoding.toFixed(3)} s · {(run.count/run.seconds).toFixed(1)} cuadros/s con envío al flujo. Sin garantía de tiempo real.</p>
        </details>
      </>}
    <details><summary>Historial de esta pestaña · {history.length}/5</summary>
      {history.map(item => <button key={item.id} aria-pressed={item === run} onClick={() => view(item)}>{item.date} · {item.profile} · {item.count} cuadros · {item.seconds.toFixed(2)} s</button>)}
      {summaries.length > 5 && <details><summary>Anterior · solo tiempos, sin cuadros</summary>
        {summaries.slice(5).map(item => <p key={item.id}>{item.date} · {item.profile} · {item.mode} · {item.seconds.toFixed(2)} s</p>)}
      </details>}
      <p>Se guardan aquí los cinco últimos vídeos y hasta 20 resúmenes hasta cerrar sesión. La revisión del servidor es independiente.</p>
      {!!history.length && <button disabled={busy} onClick={() => { update([]); summarize([]); view(undefined) }}>Vaciar historial de esta pestaña</button>}
    </details>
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
