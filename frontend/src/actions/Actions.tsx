import { useCallback, useState } from 'react'
import type { Client } from '../api/client'
import { ReviewForm } from '../review/Review'
import { Empty, Notice, PageHeader, Pagination, REASONS, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'
import { Evidence } from '../studio/Evidence'
import type { Request } from '../studio/Evidence'

function localDate(ns: string) {
  return new Date(Number(BigInt(ns)/1000000n))
}

export function Actions({ client, mayReview, request }: { client: Client; mayReview: boolean; request?: Request }) {
  const [history, setHistory] = useState(['0'])
  const [message, setMessage] = useState('')
  const [state, filter] = useState('')
  const [source, setSource] = useState('')
  const [model, setModel] = useState('')
  const [date, setDate] = useState('')
  const [page, change] = useState(0)
  const cursor = history.at(-1)!
  const load = useCallback(async (signal: AbortSignal) => {
    const result = await client.actions(cursor, signal)
    if (!request) return result
    while (result.next_cursor && result.items.length < 1000) {
      const more = await client.actions(result.next_cursor, signal)
      if (!more.items.length || more.next_cursor === result.next_cursor) throw Error()
      result.items.push(...more.items)
      result.next_cursor = more.next_cursor
    }
    result.items.sort((a,b) => Number(BigInt(b.admitted_at_ns)-BigInt(a.admitted_at_ns)))
    return result
  }, [client, cursor, request])
  const { data, error, loading, refresh } = useRemote(load)
  const next = data?.next_cursor
  const all = data?.items ?? []
  const items = all.filter(a => (!state || a.state === state) && (!source || a.event.clip_id === source) &&
    (!model || a.event.model_sha256 === model) && (!date || localDate(a.admitted_at_ns).toLocaleDateString('sv-SE') === date))
  function counts(rows: typeof all) {
    const pending = rows.filter(a => a.state === 'pending_review').length
    const confirmed = rows.filter(a => a.state === 'confirmed_observation').length
    const dismissed = rows.filter(a => a.state === 'dismissed').length
    return `${rows.length} ${rows.length === 1 ? 'acción' : 'acciones'} · ${pending} pendiente${pending === 1 ? '' : 's'} · ${confirmed} confirmada${confirmed === 1 ? '' : 's'} · ${dismissed} descartada${dismissed === 1 ? '' : 's'}`
  }
  const current = Math.min(page, Math.max(0, Math.ceil(items.length/10)-1))
  function reload(text: string) {
    setMessage(text)
    void refresh()
  }
  return <>
    <PageHeader label="Revisión local" title="Acciones observables"
      description="Predicciones sobre material generado. La decisión humana se registra por separado."
      actions={<Refresh loading={loading} onClick={() => reload('')} />} />
    {message && <Notice>{message}</Notice>}
    {error && <Notice error>{error}</Notice>}
    {data?.items.length === 0 && <Empty text="No hay acciones para mostrar." />}
    {request && <section className="studio panel">
      <p>{next ? 'Lote parcial' : 'Total'} · {counts(all)}</p>
      <small>El recuento incluye todas las fuentes cargadas y puede incluir ejemplos de inicio y análisis anteriores. Filtra por fuente y modelo para comparar.</small>
      <div className="sv-tools" onChange={() => change(0)}>
        <input aria-label="Fecha local de alta" type="date" value={date} onChange={e => setDate(e.target.value)} />
        <select aria-label="Fuente" value={source} onChange={e => setSource(e.target.value)}>
          <option value="">Todas las fuentes</option>
          {[...new Set(all.map(a => a.event.clip_id))].map(id => <option key={id} value={id}>{id.slice(0,12)}</option>)}
        </select>
        <select aria-label="Modelo" value={model} onChange={e => setModel(e.target.value)}>
          <option value="">Todos los modelos</option>
          {[...new Set(all.map(a => a.event.model_sha256))].map(id => <option key={id} value={id}>{id.slice(0,12)}</option>)}
        </select>
        <select aria-label="Estado" value={state} onChange={e => filter(e.target.value)}>
          <option value="">Todos los estados</option><option value="pending_review">Pendientes</option>
          <option value="confirmed_observation">Confirmadas</option><option value="dismissed">Descartadas</option>
        </select>
        {(date || source || model || state) && <span role="status">Con filtros · {counts(items)}</span>}
      </div>
    </section>}
    {!loading && !error && (request ? items.slice(current*10,current*10+10) : items).map(alert => {
      const e = alert.event
      const form = mayReview && alert.state === 'pending_review' &&
        <ReviewForm alert={alert} client={client.actionReview} onUpdate={(_, text) => reload(text)}
          onMissing={() => reload('La acción ya no está disponible.')} />
      return <article key={alert.alert_id}>
        <section className="panel detail-panel">
          <div className="detail-title"><h2>{e.action === 'lift' ? 'Levantar' : 'Depositar'}</h2><Status state={alert.state} /></div>
          <p>Alta {localDate(alert.admitted_at_ns).toLocaleString('es')} · duración {(Number(BigInt(e.end_ns)-BigInt(e.start_ns))/1e9).toFixed(3)} s
            {' · '}fuente {e.clip_id.slice(0,12)} · modelo {e.model_sha256.slice(0,12)}</p>
          <p>Decisión humana: {alert.review ? REASONS[alert.review.reason_code] : 'Pendiente'}</p>
          <details open={!request}><summary>Metadatos técnicos</summary><dl className="details">
            <div><dt>Intervalo (ns)</dt><dd className="mono">[{e.start_ns}, {e.end_ns})</dd></div>
            <div><dt>Confirmación / último PTS (ns)</dt><dd>{e.confirmation_ns} / {e.last_admitted_ns}</dd></div>
            <div><dt>Bloque {e.block_index} · cierre</dt><dd>{e.close_reason === 'class_change' ? 'Cambio de clase' : 'Fondo observado'}</dd></div>
            <div><dt>Contexto local</dt><dd><code>{e.context_id}</code></dd></div>
            <div><dt>ID de alerta</dt><dd><code>{alert.alert_id}</code></dd></div>
            <div><dt>Revisión</dt><dd>{alert.revision}{alert.review && ` · ${REASONS[alert.review.reason_code]}`}</dd></div>
          </dl></details>
          {request ? <Evidence request={request} alert={alert}>{form}</Evidence> :
            <p>Sin evidencia visual en esta vista.</p>}
        </section>
        {!request && form}
      </article>
    })}
    {request && items.length > 10 && <Pagination page={current+1} loading={loading} hasNext={(current+1)*10 < items.length}
      previous={() => change(current-1)} next={() => change(current+1)} />}
    {(!request || !!next || history.length > 1) && <Pagination page={history.length} loading={loading} hasNext={!!next}
      previous={() => setHistory(history.slice(0, -1))} next={() => next && setHistory([...history, next])} />
    }
  </>
}
