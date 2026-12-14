import { useEffect, useRef, useState } from 'react'

export type Example = { count: number; bytes: number; digest: string; seconds: number; segments: number }
type Result = { count: number; peakBytes: number; seconds: number; excludedNs: string
  segments: { first: number; count: number; start: string; last: string }[] }
type Props = {
  examples: Example[]
  request: (profile: string, signal: AbortSignal, speed: number, base?: string, source?: string) => Promise<Response>
  busy: boolean
  onBusy: (running: boolean) => void
}

const seconds = (ns: string) => (Number(ns) / 1e9).toLocaleString('es-ES', { minimumFractionDigits: 2 })
const size = (n: number) => (n / 1048576).toLocaleString('es-ES', { maximumFractionDigits: 2 })

export function ImportPanel({ examples, request, busy, onBusy }: Props) {
  const [index, select] = useState(0)
  const [permission, authorize] = useState('')
  const [running, setRunning] = useState(false)
  const [message, report] = useState('')
  const [result, show] = useState<Result>()
  const task = useRef<AbortController | null>(null)
  const video = examples[index] ?? examples[0]
  useEffect(() => () => { task.current?.abort() }, [])

  async function prepare() {
    if (busy || task.current || permission !== video.digest) return
    const controller = new AbortController()
    task.current = controller
    setRunning(true)
    onBusy(true)
    authorize('')
    show(undefined)
    report('Verificando la copia local y los tiempos de cada segmento…')
    try {
      const response = await request('prepare', controller.signal, 1, undefined, video.digest)
      const data: Result = await response.json()
      controller.signal.throwIfAborted()
      if (data.count !== video.count || data.segments.length !== video.segments) throw Error()
      show(data)
      report(`Preparación verificada · ${data.count} cuadros · ${data.segments.length} segmentos`)
    } catch (e) {
      report(controller.signal.aborted ? 'Permiso retirado. Se ha solicitado cancelar el ensayo.' :
        e instanceof Error && e.message === 'Hay otro análisis en curso.' ? e.message :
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
    <p>Comprueba el reloj y los segmentos sin ejecutar la IA ni guardar alertas. Los vídeos privados siguen desactivados.</p>
    <div className="sv-tools">
      <select aria-label="Vídeo de ensayo" disabled={running} value={index} onChange={event => {
        select(Number(event.target.value)); authorize(''); show(undefined); report('')
      }}>
        {examples.map((item, i) => <option key={item.digest} value={i}>Dibujo · {item.seconds} s · {item.count} cuadros</option>)}
      </select>
      <span>{size(video.bytes)} MiB · {video.segments} segmentos · hasta 256 cuadros por segmento</span>
    </div>
    <label><input type="checkbox" checked={permission === video.digest} disabled={running}
      onChange={event => authorize(event.target.checked ? video.digest : '')} /> Autorizar una preparación temporal de este vídeo</label>
    <div className="sv-tools">
      {running ? <><button onClick={() => task.current?.abort()}>Retirar permiso y cancelar</button>
        <progress aria-label="Preparando segmentos" /></> :
        <button className="button primary" disabled={busy || permission !== video.digest} onClick={prepare}>Preparar segmentos</button>}
      <span role="status">{message}</span>
    </div>
    {result && <>
      <div className="sv-parts" aria-hidden="true">{result.segments.map((part, i) =>
        <div key={part.first} style={{ flex: part.count }}>{i+1}</div>)}</div>
      <ol>{result.segments.map(part => <li key={part.first}>
        Cuadros {part.first}–{part.first+part.count-1} · {seconds(part.start)}–{seconds(part.last)} s
      </li>)}</ol>
      <small>Intervalos entre segmentos y cola sin evaluar · {seconds(result.excludedNs)} s.
        {' '}Mayor segmento · {size(result.peakBytes)} MiB. Procesamiento · {result.seconds.toFixed(2)} s.
        {' '}Copias de trabajo eliminadas.</small>
    </>}
  </section>
}
