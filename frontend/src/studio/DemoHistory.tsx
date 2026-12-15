import { useRef, useState } from 'react'
import type { Run } from './stream'

export type DemoRun = Run & { number: number }
export type Summary = Pick<DemoRun, 'id' | 'number' | 'profile' | 'date' | 'seconds' | 'mode'>
export type ReplayTarget = {
  action: 'lift' | 'place'; start_ns: string; confirmation_ns: string; last_admitted_ns: string; end_ns: string
}

export function ReplayLinks({ run, actions }: { run: DemoRun; actions?: (target: ReplayTarget) => void }) {
  if (run.profile !== 'DINO') return null
  const closures = run.frames.flatMap(frame => {
    const result = frame.result
    if (!result?.end_ns) return []
    const { action, last } = result.run
    if (action.label !== 0 && action.label !== 1) return []
    const target: ReplayTarget = {
      action: action.label === 0 ? 'lift' : 'place', start_ns: action.first.timestamp_ns,
      confirmation_ns: action.confirmation.timestamp_ns, last_admitted_ns: last.timestamp_ns, end_ns: result.end_ns,
    }
    return [{ target, index: action.confirmation.frame_index }]
  })
  if (!closures.length) return <p>Este replay no contiene cierres revisables.</p>
  if (!actions) return <p>Para revisar estos cierres, entra en Revisión con Acciones observables habilitadas.</p>
  return <div className="sv-tools">
    <span>Acciones del replay · ya registradas al arrancar</span>
    {closures.map(({ target, index }) => <button key={target.confirmation_ns} onClick={() => actions(target)}>
      Ver {target.action === 'lift' ? 'Levantar' : 'Depositar'} · cuadro {index}
    </button>)}
  </div>
}

export function DemoHistory({ history, summaries, run, busy, show, clear, actions }: {
  history: DemoRun[]; summaries: Summary[]; run?: DemoRun; busy: boolean
  show: (run: DemoRun) => void; clear: () => void; actions?: () => void
}) {
  const list = useRef<HTMLDetailsElement>(null)
  const selected = useRef<HTMLButtonElement>(null)
  const index = run ? history.indexOf(run) : -1
  return <>
    <details ref={list} className="sv-history">
      <summary>Historial de esta pestaña · {history.length}/5</summary>
      <p>Al recargar o salir se borran estos vídeos y los resúmenes (hasta 20). Las revisiones se consultan en el servicio.</p>
      {!history.length && <p>Todavía no hay vídeos en esta pestaña. Inicia una demo para verlos aquí.</p>}
      <div className="sv-runs">
        {history.map(item => <button key={item.id} aria-pressed={item === run} ref={item === run ? selected : undefined}
          disabled={busy} onClick={() => show(item)}>
          <strong>#{item.number} · {item.profile}</strong>
          <span>{item.date}</span>
          <span>{item.count} cuadros · {item.seconds.toFixed(3)} s de servidor</span>
          {item === run && <span>En pantalla</span>}
        </button>)}
      </div>
      {summaries.length > 5 && <details><summary>Anterior · solo tiempos, sin cuadros</summary>
        {summaries.slice(5).map(item => <p key={item.id}>#{item.number} · {item.date} · {item.profile} · {item.mode} · {item.seconds.toFixed(2)} s</p>)}
      </details>}
      <div className="sv-tools">
        {actions && <button onClick={actions}>Consultar revisiones guardadas</button>}
        {!!history.length && <button disabled={busy} onClick={clear}>Vaciar historial de esta pestaña</button>}
      </div>
    </details>
    {!busy && index >= 0 && <div className="sv-tools" role="group" aria-label="Navegar por los resultados">
      {history.length > 1 && <>
        <button disabled={index + 1 >= history.length} onClick={() => show(history[index + 1])}>Resultado anterior</button>
        <button disabled={!index} onClick={() => show(history[index - 1])}>Resultado siguiente</button>
      </>}
      <button onClick={() => {
        if (list.current) list.current.open = true
        selected.current?.focus()
      }}>Volver al historial</button>
    </div>}
  </>
}

// Only fields from the selected generated run. Do not copy the DOM, server
// messages, raw frames, credentials or other items from the session.
export function Diagnostic({ text, title, success }: { text: string; title: string; success: string }) {
  const [message, report] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      report(success)
    } catch { report('No se pudo copiar. Selecciona el texto del diagnóstico y cópialo manualmente.') }
  }
  return <div className="sv-diagnostic">
    <p>{text}</p>
    <div className="sv-tools">
      <button onClick={copy}>{title}</button>
      <span role="status">{message}</span>
    </div>
  </div>
}

export function DemoDiagnostic({ run }: { run: DemoRun }) {
  const first = run.frames[0]
  const last = run.frames[run.frames.length - 1]
  const timing = `CPU medida ${run.cpu.toFixed(3)} s · carga ${run.load.toFixed(3)} s · inferencia ${run.inference.toFixed(3)} s · JPEG ${run.encoding.toFixed(3)} s`
  if (!['Video', 'Trayectoria', 'AVI', 'DINO'].includes(run.profile)) return <p>{timing}</p>
  const text = [
    `Sanvic Studio · demo generada #${run.number} · ${run.profile} · ${run.date}`,
    `${run.count} cuadros · índices ${first.index}–${last.index} · PTS ${first.pts}–${last.pts} ns`,
    `Servidor ${run.seconds.toFixed(3)} s · ${timing}`,
  ].join('\n')
  return <Diagnostic text={text} title="Copiar diagnóstico" success={`Diagnóstico de #${run.number} copiado.`} />
}
