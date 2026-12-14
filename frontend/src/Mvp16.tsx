import { useState } from 'react'
import { Player } from './studio/Player'
import type { Run } from './studio/stream'

type Job = {
  id: string
  source: 'generated' | 'real'
  camera: 'off' | 'simulation' | 'stopped'
  permission: 'valid' | 'expired' | 'withdrawn'
  state: 'running' | 'paused' | 'recovered' | 'complete'
  processed: number
  total: number
  lost: number
  events: { action: 'lift' | 'place'; frame: number; end: number }[]
  playback?: Pick<Run, 'frames' | 'count' | 'step' | 'duration' | 'profile' | 'mode'>
}

const camera = { off: 'apagada', simulation: 'simulada', stopped: 'simulación detenida' }
const states = {
  running: 'Analizando', paused: 'En pausa al final del segmento',
  recovered: 'Recuperado desde el último segmento completo', complete: 'Finalizado',
}

// Host must invalidate the snapshot at expiry or revocation. Not mounted by Studio.
export function Mvp16({ jobs, request }: { jobs: Job[]; request: (job: string, event: number) => void }) {
  const [selected, select] = useState('')
  const job = jobs.find(j => j.id === selected) ?? jobs[0]
  if (!job) return <p>Sin trabajos.</p>
  return <section aria-label="Historial experimental">
    <label>Historial de trabajos <select value={job.id} onChange={e => select(e.target.value)}>
      {jobs.map(j => <option key={j.id} value={j.id}>{j.id} · {states[j.state]}</option>)}
    </select></label>
    <p>Cámara: {camera[job.camera]} · {job.source === 'generated' ? 'Material generado' : 'Material real · no habilitado'}</p>
    {job.permission !== 'valid' ? <p role="alert">Autorización {job.permission === 'expired' ? 'caducada' : 'retirada'}.</p>
      : job.source === 'generated' && <Results key={job.id} job={job} request={request} />}
  </section>
}

function Results({ job, request }: { job: Job; request: (job: string, event: number) => void }) {
  const [index, go] = useState(0)
  const e = job.events[index]
  const run = job.playback
  const confirm = run?.frames.findIndex(f => f.index === e?.frame) ?? -1
  const end = run?.frames.findIndex(f => f.index === e?.end) ?? -1
  return <>
    <p role="status">Autorización vigente · {states[job.state]} · {job.processed}/{job.total} cuadros</p>
    <progress value={job.processed} max={job.total} />
    {job.lost > 0 && <p>Seguimiento perdido en {job.lost} cuadros. No equivale a ausencia del objeto.</p>}
    {e && <div>
      <button disabled={!index} onClick={() => go(index - 1)}>Anterior</button>
      {index + 1}/{job.events.length} · {e.action === 'lift' ? 'Levantar' : 'Depositar'} · cuadro {e.frame}
      <button disabled={index + 1 >= job.events.length} onClick={() => go(index + 1)}>Siguiente</button>
      <button onClick={() => request(job.id, index)}>Recuperar secuencia</button>
    </div>}
    {e && run && run.count === run.frames.length && confirm >= 0 && end >= confirm &&
      run.frames[confirm].pts === String(e.frame * 40000000)
      ? <Player key={index} active run={run} focus={{ first: confirm, confirm, end }} />
      : <p>Evidencia insuficiente para reproducir el acontecimiento.</p>}
  </>
}
