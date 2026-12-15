import { useEffect, useRef, useState } from 'react'
import { ChevronLeft, ChevronRight, Maximize, Pause, Play, RotateCcw } from 'lucide-react'
import type { Frame, Run } from './stream'

const labels: Record<string, string> = {
  lift: 'Levantar', place: 'Depositar', background: 'Fondo', warmup: 'Calentamiento',
  cut: 'Corte', reset: 'Reinicio', start: 'Inicio', uncovered: 'Sin cobertura',
  ambiguous: 'Sin confianza o margen suficiente', absent: 'Sin continuidad visual',
  truncated: 'Final sin cierre observado', gap: 'Hueco temporal', error: 'Error de lectura',
  visual_candidate: 'Coincidencia visual', seed: 'Base manual', lost: 'Plantilla perdida',
}

function marker(f: Frame) {
  if (f.track && f.track.reason !== 'visual_candidate') return f.track.box ? 'Plantilla inicial' : 'Sin continuidad'
  const e = f.result || f.interrupted || f.eof
  if (e) return `${e.run.action.label === 0 ? 'Levantar' : 'Depositar'} · ${e.end_ns ? 'Cierre' : 'Abstención'}`
  if (f.boundary) return labels[f.boundary]
  return f.boxes.map(b => b.label).join(', ')
}

export function Player({ run, active, reference, focus, onFrame }: { run: Pick<Run,'frames'|'count'|'step'|'duration'|'profile'|'mode'>; active: boolean; reference?: Run; focus?: {first: number; confirm: number; end: number}; onFrame?: (pts: string) => void }) {
  const { frames, step, count } = run
  const [i, seek] = useState(focus?.confirm ?? 0)
  const [start, setStart] = useState(focus ? Math.max(0, focus.first-12) : 0)
  const [end, setEnd] = useState(focus ? Math.min(count-1, focus.end+12) : count - 1)
  const [loop, setLoop] = useState(!!focus)
  const [playing, play] = useState(false)
  const [rate, setRate] = useState(1)
  const [zoom, setZoom] = useState(1)
  const [overlay, setOverlay] = useState(true)
  const [compare, setCompare] = useState(false)
  const [filter, setFilter] = useState('')
  const panel = useRef<HTMLDivElement>(null)
  const f = frames[i]
  const other = compare && reference ? reference.frames[i] : undefined
  const box = f.track?.box
  const trail = []
  for (let j=i; j>=Math.max(0,i-15); j--) {
    const b = frames[j].track?.box
    if (!b) break
    trail.unshift(`${(b[0]+b[2])/2},${(b[1]+b[3])/2}`)
    if (frames[j].boundary) break
  }
  const evidence = f.result || f.interrupted || f.eof
  const marks = frames.map((frame, n) => ({ n, text: marker(frame) ||
    (n === focus?.confirm ? 'Confirmación' : n === focus?.first ? 'Inicio detectado' :
      n === focus?.end ? 'Cierre' : frame.decision && frame.decision !== frames[n-1]?.decision ? labels[frame.decision] : '') }))
    .filter(m => m.text && m.text.toLowerCase().includes(filter.toLowerCase()))
  const ms = (n: number) => n === count ? (run.duration ? Number(BigInt(run.duration) - BigInt(frames[0].pts))/1e6 : n*step) :
    Number(BigInt(frames[n].pts) - BigInt(frames[0].pts))/1e6
  const seconds = (n: number) => (ms(n) / 1000).toFixed(2)
  const delay = ms(i+1) - ms(i)
  function jump(n: number) {
    play(false)
    seek(Math.min(count - 1, Math.max(0, n)))
  }
  function adjacent(dir: number) {
    const m = dir > 0 ? marks.find(m => m.n > i) : [...marks].reverse().find(m => m.n < i)
    if (m) jump(m.n)
  }
  function toggle() {
    if (!playing && (loop ? i >= end || i < start : i === count - 1)) seek(loop ? start : 0)
    play(!playing)
  }
  useEffect(() => {
    if (!active) play(false)
    if (!active || !playing) return
    const timer = setTimeout(() => {
      if (loop && i >= end) seek(start)
      else if (i === count - 1) play(false)
      else seek(i + 1)
    }, delay / rate)
    return () => clearTimeout(timer)
  }, [active, playing, i, start, end, rate, loop, delay])
  return <div ref={panel} className="sv-player panel" tabIndex={0} aria-label="Reproductor de análisis"
    onKeyDown={e => {
      if (e.target !== e.currentTarget || e.metaKey || e.ctrlKey || e.altKey) return
      if (e.key === ' ') toggle()
      else if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
        const dir = e.key === 'ArrowRight' ? 1 : -1
        if (e.shiftKey) adjacent(dir)
        else jump(i + dir)
      } else if (e.key === 'Escape') setZoom(1)
      else return
      e.preventDefault()
    }}>
    {focus && <div className="sv-tools">
      <button onClick={() => jump(focus.first)}>Inicio detectado</button>
      <button onClick={() => jump(focus.confirm)}>Ir a la confirmación</button>
      <button onClick={() => jump(focus.end)}>Ver cierre</button>
      <label>Contexto antes y después <select defaultValue="12" onChange={e => {
        const n = Math.max(0, focus.first - Number(e.target.value))
        setStart(n); setEnd(Math.min(count-1, focus.end+Number(e.target.value))); setLoop(true); jump(n)
      }}>{[0,12,25,50].map(n => <option key={n} value={n}>{n*step/1000} s</option>)}</select></label>
    </div>}
    <div className="sv-grid">
      <div>
        <div className="sv-stage" onClick={() => panel.current?.focus()}>
          <div style={{ transform: `scale(${zoom})` }}>
            <img src={`data:image/jpeg;base64,${f.jpeg}`} alt={`Fotograma generado ${f.index}`} onLoad={() => onFrame?.(f.pts)} />
            {overlay && <svg className="sv-boxes" viewBox="0 0 640 640" aria-hidden="true">
              {box && <g>
                <rect x={box[0]} y={box[1]} width={box[2]-box[0]} height={box[3]-box[1]} fill="none" stroke="#103575" strokeWidth="4" />
                <polyline points={trail.join(' ')} stroke="#0f395e" strokeWidth="7" fill="none" />
                <circle cx={(box[0]+box[2])/2} cy={(box[1]+box[3])/2} r="6" fill="#26f6d1" />
              </g>}
              {f.boxes.map(({ box_xyxy: [x,y,r,b], label, score }, k) =>
                <g key={k}><rect x={x} y={y} width={r-x} height={b-y} fill="none" stroke="#1460cc" strokeWidth="4" />
                  <rect x={Math.min(x,410)} y={Math.max(0,y-33)} width="230" height="33" fill="#113c86" />
                  <text x={Math.min(x,410)+7} y={Math.max(0,y-33)+23} fill="white" fontSize="20">{label} · {score.toFixed(3)}</text></g>)}
              {other?.boxes.map(({ box_xyxy: [x,y,r,b] }, k) =>
                <rect key={k} x={x} y={y} width={r-x} height={b-y} fill="none" stroke="#921050" strokeDasharray="9 5" strokeWidth="4" />)}
            </svg>}
          </div>
        </div>
        <div className="sv-tools">
          <button aria-label="Reiniciar" onClick={() => jump(0)}><RotateCcw /></button>
          <button aria-label="Cuadro anterior" onClick={() => jump(i-1)}><ChevronLeft /></button>
          <button aria-label={playing ? 'Pausa' : 'Reproducir'} onClick={toggle}>{playing ? <Pause /> : <Play />}</button>
          <button aria-label="Cuadro siguiente" onClick={() => jump(i+1)}><ChevronRight /></button>
          <code>{seconds(i)} / {seconds(count)} s</code>
          <select aria-label="Velocidad" value={rate} onChange={e => setRate(+e.target.value)}>
            {[.25,.5,1,1.5,2].map(n => <option key={n} value={n}>{n}×</option>)}
          </select>
          <select aria-label="Zoom" value={zoom} onChange={e => setZoom(+e.target.value)}>
            {[1,1.25,1.5,2].map(n => <option key={n} value={n}>{n*100}%</option>)}
          </select>
          <button aria-label="Pantalla completa" onClick={() => document.fullscreenElement ? document.exitFullscreen() : panel.current?.requestFullscreen()}><Maximize /></button>
        </div>
        <div className="sv-track">
          <input type="range" min="0" max={count-1} aria-label="Fotograma" value={i} onChange={e => jump(+e.target.value)} />
          <div>{frames.map((t,n) => <button key={n} aria-label={`Ir a ${t.index} ${marker(t)}`} title={marker(t) || labels[t.decision || ''] || 'Sin marca'}
            className={t.result ? 'closed' : t.eof || t.interrupted || t.boundary ? 'gap' : t.boxes.length || t.scores || t.track?.box ? 'seen' : ''}
            style={{flexGrow: ms(n+1)-ms(n)}} aria-pressed={i === n} onClick={() => jump(n)} />)}</div>
          <p>Azul: caja, plantilla o scores · Verde: cierre · Ámbar: límite o abstención</p>
        </div>
        <div className="sv-tools">
          <button disabled={i >= end} onClick={() => setStart(i)}>Inicio {seconds(start)}</button>
          <button disabled={i <= start} onClick={() => setEnd(i)}>Fin {seconds(end+1)}</button>
          <label><input type="checkbox" checked={loop} onChange={() => { jump(start); setLoop(!loop) }} /> Repetir</label>
          <label><input type="checkbox" checked={overlay} onChange={() => setOverlay(!overlay)} /> Cajas</label>
          {reference && <label><input type="checkbox" checked={compare} onChange={() => setCompare(!compare)} /> Comparar con {reference.profile}</label>}
        </div>
      </div>
      <section>
        <p className="eyebrow">{run.profile} · {run.mode}</p>
        <h2>Cuadro {f.index}</h2>
        <code>PTS {f.pts} ns</code>
        {f.decision && <p>Bloque {f.block} · {labels[f.decision]} {f.boundary && `· ${labels[f.boundary]}`}</p>}
        {f.scores && <p>Levantar / depositar / fondo<br/>{f.scores.map(s => s.toFixed(4)).join(' / ')}</p>}
        {f.reference && <p>MobileNet · similitud con el mismo dibujo. Recorte de referencia: {f.reference.similarity?.toFixed(4) ?? 'sin detalle'}</p>}
        {f.boxes.map((b,k) => <div key={k}><p>{b.label} · {b.score.toFixed(5)} · puntuación del detector</p>
          {b.control && <p>Recorte detectado: {b.control.similarity?.toFixed(4) ?? 'sin detalle'} · {b.control.label ? 'coincide con control' : `abstención (${b.control.reason})`}</p>}
        </div>)}
        {other && <div className="sv-evidence"><strong>{reference?.profile} · línea discontinua</strong>
          {other.boxes.length ? other.boxes.map((b,k) => <p key={k}>{b.label} · {b.score.toFixed(5)}</p>) : <p>Sin localización</p>}
          <small>Mismos cuadros. Las escalas de los modelos no son equivalentes.</small>
        </div>}
        {f.late_ms !== undefined && <p>Retraso de entrega simulado: {f.late_ms.toFixed(2)} ms · PTS de contenedor</p>}
        {f.track && <p>Plantilla · {labels[f.track.reason] ?? f.track.reason} · hipótesis local, sin identidad acreditada. Línea: últimos 16 centros; punto: actual.</p>}
        {run.profile === 'V4' && <p>{f.decision === 'warmup' ? 'Se necesitan cinco cuadros continuos.' :
          f.decision === 'absent' ? 'Se perdió la base. Hace falta otro anclaje.' :
          'Regla: máximo ≥ 0,70 y ventaja ≥ 0,20. Se requieren 0,20 s y una observación posterior para cerrar una acción.'}</p>}
        {!f.decision && !f.track && !f.boxes.length && f.late_ms === undefined && <p>{run.profile === 'Video' ? 'Solo reproducción' : 'Sin localización en este cuadro'}</p>}
        {(f.decision || f.boxes.length > 0) && <small>Puntuaciones sin calibrar. {run.profile === 'V4' ? 'La trayectoria muestra coincidencias de plantilla. La revisión humana se registra aparte.' : 'Sin seguimiento ni validación humana.'}</small>}
        {evidence && <div className="sv-evidence">
          <strong>{marker(f)}</strong>
          <p>Inicio {seconds(evidence.run.action.first.frame_index-frames[0].index)} s · Confirmación {seconds(evidence.run.action.confirmation.frame_index-frames[0].index)} s</p>
          <p>Último {seconds(evidence.run.last.frame_index-frames[0].index)} s</p>
          <p>{evidence.end_ns ? `Fin exclusivo ${seconds(i)} s` : 'Sin cierre'}</p>
          <p>{evidence.end_ns ? (evidence.run.reason === 'change' ? 'Cierre por cambio de clase' : 'Cierre por fondo observado') : labels[evidence.reason || ''] || 'Interrupción sin continuidad acreditada'}</p>
          <button onClick={() => jump(frames.findIndex(t => t.index === evidence.run.action.first.frame_index))}>Ir al inicio</button>
        </div>}
        <h2>Marcas · {marks.length}</h2>
        <input aria-label="Filtrar marcas" placeholder="Filtrar por clase o estado" value={filter} onChange={e => setFilter(e.target.value)} />
        <div className="sv-tools"><button onClick={() => adjacent(-1)}>Anterior</button><button onClick={() => adjacent(1)}>Siguiente</button></div>
        <div className="sv-list">{marks.map(m => <button aria-pressed={i === m.n} key={m.n} onClick={() => jump(m.n)}>
          <code>{seconds(m.n)} s</code> {m.text}</button>)}</div>
      </section>
    </div>
    <p className="sv-foot">Ritmo de reproducción aproximado · Enfoca la imagen · Espacio: reproducir/pausar · ← →: cuadro · Mayús + flechas: marcas · Esc: restablecer zoom</p>
  </div>
}
