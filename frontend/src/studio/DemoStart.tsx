import type { ReactNode } from 'react'
import { useEffect, useRef } from 'react'
import { Play } from 'lucide-react'
import { Notice } from '../ui/components'
import './Demo.css'

export function DemoStart({ replay, disabled, start, children }: {
  replay: boolean; disabled: boolean; start: (profile: string) => void; children: ReactNode
}) {
  return <section className="panel sv-demo" aria-label="Demo rápida">
    <div>
      <h2>{replay ? 'Símbolos · 8 s' : 'Señal en movimiento · 2 s'}</h2>
      <p>{replay ? 'Explora las propuestas de levantar y depositar de un replay generado, sin ejecutar el modelo.' :
        'Recorre 50 cuadros generados sin modelo. Solo reproducción, sin alertas.'}</p>
    </div>
    <button className="button primary" disabled={disabled} onClick={e => {
      if (e.detail < 2) start(replay ? 'DINO' : 'Video')
    }}>
      <Play aria-hidden="true" /> Iniciar demo
    </button>
    {children}
  </section>
}

export function DemoStatus({ busy, frames, status, failure, cancel }: {
  busy: boolean; frames?: { received: number; total: number }; status: string; failure: string; cancel: () => void
}) {
  const feedback = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (busy || failure) feedback.current?.scrollIntoView({ block: 'nearest' })
  }, [busy, failure])
  return <div className="sv-feedback" ref={feedback}>
    {failure ? <Notice error>{failure}</Notice> :
      <span role="status">{status}{busy && (frames ? ` · ${frames.received}/${frames.total} cuadros recibidos` : ' · Esperando cuadros…')}</span>}
    {busy && <>
      <progress aria-label="Procesamiento" max={frames?.total} value={frames?.received} />
      <button onClick={cancel}>Cancelar</button>
      <small>Al recargar se interrumpe la lectura. Puedes cambiar de vista y volver aquí.</small>
    </>}
  </div>
}
