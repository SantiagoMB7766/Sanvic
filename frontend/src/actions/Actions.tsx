import { useCallback, useEffect, useRef, useState } from 'react'
import type { ActionAlert, Client } from '../api/client'
import { ReviewForm, type Draft } from '../review/Review'
import { Empty, Notice, PageHeader, Pagination, REASONS, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'
import { Evidence } from '../studio/Evidence'
import type { Request } from '../studio/Evidence'
import type { ReplayTarget } from '../studio/DemoHistory'

function localDate(ns: string) {
  return new Date(Number(BigInt(ns)/1000000n))
}

function draftKey(alert: ActionAlert) {
  return JSON.stringify([alert.alert_id, alert.event_id])
}

export function Actions({ client, mayReview, request, replay, backToReplay, drafts, updateDraft }: {
  drafts: Record<string, Draft>; updateDraft: (key: string, value?: Draft) => void
  client: Client; mayReview: boolean; request?: Request; replay?: ReplayTarget; backToReplay?: () => void
}) {
  const [history, setHistory] = useState(['0'])
  const [message, setMessage] = useState('')
  const [receipt, setReceipt] = useState<ActionAlert>()
  const [state, filter] = useState('')
  const [action, setAction] = useState('')
  const [oldest, setOldest] = useState(false)
  const [selection, select] = useState<string | ReplayTarget | undefined>(replay)
  const article = useRef<HTMLElement>(null)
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
  useEffect(() => {
    if (!request || !data || loading || error || !Object.keys(drafts).length) return
    for (const item of data.items) {
      const key = draftKey(item)
      const draft = drafts[key]
      if (draft && (item.state !== 'pending_review' || draft.expected_revision !== item.revision)) {
        updateDraft(key)
      }
    }
  }, [data, drafts, error, loading, request, updateDraft])
  const saved = receipt && all.find(item => item.alert_id === receipt.alert_id)
  const mismatch = receipt && !loading && !error && (!saved || saved.event_id !== receipt.event_id ||
    saved.revision !== receipt.revision || saved.state !== receipt.state ||
    saved.review?.reason_code !== receipt.review?.reason_code)
  const filtered = !!(state || source || model || date || action)
  const items = all.filter(a => (!state || a.state === state) && (!action || a.event.action === action) && (!source || a.event.clip_id === source) &&
    (!model || a.event.model_sha256 === model) && (!date || localDate(a.admitted_at_ns).toLocaleDateString('sv-SE') === date))
  if (oldest) items.reverse()
  // Replay has exact clocks, not alert IDs. Resolve only an unambiguous
  // closure in a complete list, then keep the service ID across refreshes.
  useEffect(() => {
    if (!data || loading || error || !selection) return
    if (typeof selection !== 'string') {
      const matches = data.items.filter(({ event }) =>
        event.action === selection.action && event.start_ns === selection.start_ns &&
        event.confirmation_ns === selection.confirmation_ns && event.last_admitted_ns === selection.last_admitted_ns &&
        event.end_ns === selection.end_ns)
      if (!data.next_cursor && matches.length === 1) select(matches[0].alert_id)
      else {
        select(undefined)
        setMessage('No se pudo identificar un único cierre del replay. Elige la acción en el historial.')
      }
    } else if (!data.items.some(a => a.alert_id === selection)) {
      select(undefined)
      setMessage('La acción seleccionada ya no está en este lote.')
    }
  }, [selection, data, loading, error])
  const index = items.findIndex(a => a.alert_id === selection)
  const selectedOutsideFilter = index < 0 && typeof selection === 'string' && all.some(a => a.alert_id === selection)
  useEffect(() => {
    if (index < 0 || loading || error) return
    const frame = requestAnimationFrame(() => {
      article.current?.focus({ preventScroll: true })
      article.current?.scrollIntoView({ block: 'start' })
    })
    return () => cancelAnimationFrame(frame)
  }, [index, selection, loading, error])
  function counts(rows: typeof all) {
    const pending = rows.filter(a => a.state === 'pending_review').length
    const confirmed = rows.filter(a => a.state === 'confirmed_observation').length
    const dismissed = rows.filter(a => a.state === 'dismissed').length
    return `${rows.length} ${rows.length === 1 ? 'acción' : 'acciones'} · ${pending} pendiente${pending === 1 ? '' : 's'} · ${confirmed} confirmada${confirmed === 1 ? '' : 's'} · ${dismissed} descartada${dismissed === 1 ? '' : 's'}`
  }
  const current = index >= 0 ? Math.floor(index / 10) : Math.min(page, Math.max(0, Math.ceil(items.length/10)-1))
  function choose(id: string) {
    setMessage('')
    select(id)
  }
  function go(page: number) {
    select(undefined)
    setMessage('')
    change(page)
  }
  function reset() {
    setDate(''); setSource(''); setModel(''); filter(''); setAction(''); go(0)
  }
  function reload(text: string) {
    setMessage(text)
    void refresh()
  }
  return <>
    <PageHeader label="Revisión local" title="Acciones observables"
      description="Predicciones sobre material generado. La decisión humana se registra por separado."
      actions={<div className="actions">
        {backToReplay && (index < 0 || loading || error) &&
          <button className="button secondary" onClick={backToReplay}>Volver al replay</button>}
        <Refresh loading={loading} onClick={() => reload('')} />
      </div>} />
    {mismatch && <Notice error>La respuesta de revisión no coincide con el lote actual. Actualiza para comprobar el historial.</Notice>}
    {message && !mismatch && index < 0 && !loading && !error && <Notice>{message}</Notice>}
    {error && <Notice error>{error}</Notice>}
    {loading && <p role="status">Consultando acciones…</p>}
    {!loading && !error && data?.items.length === 0 && <Empty text="No hay acciones para mostrar." />}
    {request && data && !loading && !error && <section className="studio panel sv-filters" aria-label="Historial de acciones">
      <p>{next ? 'Lote parcial' : 'Total'} · {counts(all)}</p>
      {selectedOutsideFilter && <p role="status">La acción actual ya no coincide con los filtros.</p>}
      <small>El recuento incluye todas las fuentes cargadas y puede incluir ejemplos de inicio y análisis anteriores. Filtra por fuente y modelo para comparar.</small>
      <div className="sv-tools" onChange={() => go(0)}>
        <button aria-pressed={state === 'pending_review'} onClick={() => {
          filter(state === 'pending_review' ? '' : 'pending_review')
          go(0)
        }}>Solo pendientes</button>
        <select aria-label="Orden de alta del lote" value={oldest ? 'asc' : 'desc'}
          onChange={event => setOldest(event.target.value === 'asc')}>
          <option value="desc">Más recientes primero</option><option value="asc">Más antiguas primero</option>
        </select>
        <input aria-label="Fecha local de alta" type="date" value={date} onChange={e => setDate(e.target.value)} />
        <select aria-label="Fuente" value={source} onChange={e => setSource(e.target.value)}>
          <option value="">Todas las fuentes</option>
          {source && !all.some(a => a.event.clip_id === source) && <option value={source}>{source.slice(0,12)} · fuera del lote</option>}
          {[...new Set(all.map(a => a.event.clip_id))].map(id => <option key={id} value={id}>{id.slice(0,12)}</option>)}
        </select>
        <select aria-label="Modelo" value={model} onChange={e => setModel(e.target.value)}>
          <option value="">Todos los modelos</option>
          {model && !all.some(a => a.event.model_sha256 === model) && <option value={model}>{model.slice(0,12)} · fuera del lote</option>}
          {[...new Set(all.map(a => a.event.model_sha256))].map(id => <option key={id} value={id}>{id.slice(0,12)}</option>)}
        </select>
        <select aria-label="Estado" value={state} onChange={e => filter(e.target.value)}>
          <option value="">Todos los estados</option><option value="pending_review">Pendientes</option>
          <option value="confirmed_observation">Confirmadas</option><option value="dismissed">Descartadas</option>
        </select>
        <select aria-label="Tipo de acción" value={action} onChange={e => setAction(e.target.value)}>
          <option value="">Todas las acciones</option><option value="lift">Levantar</option><option value="place">Depositar</option>
        </select>
        {filtered && <><button onClick={reset}>Limpiar filtros</button><span role="status">Con filtros · {counts(items)}</span></>}
      </div>
      {filtered && !items.length && !!all.length && <p>Ninguna acción coincide en este lote. Cambia o limpia los filtros.</p>}
    </section>}
    {!loading && !error && (request ? items.slice(current*10,current*10+10) : items).map(alert => {
      const e = alert.event
      const key = draftKey(alert)
      const draft = request && alert.state === 'pending_review' && drafts[key]?.expected_revision === alert.revision
        ? drafts[key] : undefined
      const form = mayReview && alert.state === 'pending_review' && !(mismatch && receipt.alert_id === alert.alert_id) &&
        <ReviewForm key={`${key}:${alert.revision}`} alert={alert} client={client.actionReview} draft={draft}
          edit={request ? value => updateDraft(key, value) : undefined}
          onUpdate={(record, text) => {
            if (request && record.state !== 'pending_review') {
              updateDraft(key)
              setReceipt(record)
            }
            reload(text)
          }}
          onMissing={() => reload('La acción ya no está disponible.')} />
      const open = alert.alert_id === selection
      return <article key={alert.alert_id} tabIndex={open ? -1 : undefined} ref={open ? article : undefined}>
        <section className="panel detail-panel">
          <div className="detail-title"><h2>{e.action === 'lift' ? 'Levantar' : 'Depositar'}</h2><Status state={alert.state} /></div>
          {open && message && !mismatch && <Notice>{message}</Notice>}
          <p>Alta {localDate(alert.admitted_at_ns).toLocaleString('es')} · duración {(Number(BigInt(e.end_ns)-BigInt(e.start_ns))/1e9).toFixed(3)} s
            {' · '}fuente {e.clip_id.slice(0,12)} · modelo {e.model_sha256.slice(0,12)}</p>
          <p>Decisión humana: {alert.review ? REASONS[alert.review.reason_code] : 'Pendiente'}</p>
          {draft && <p>{draft.verifying ? 'Envío sin confirmar' : 'Borrador de esta sesión'} · {REASONS[draft.reason_code]}. Se pierde al recargar o salir.</p>}
          <details open={!request}><summary>Metadatos técnicos</summary><dl className="details">
            <div><dt>Intervalo (ns)</dt><dd className="mono">[{e.start_ns}, {e.end_ns})</dd></div>
            <div><dt>Confirmación / último PTS (ns)</dt><dd>{e.confirmation_ns} / {e.last_admitted_ns}</dd></div>
            <div><dt>Bloque {e.block_index} · cierre</dt><dd>{e.close_reason === 'class_change' ? 'Cambio de clase' : 'Fondo observado'}</dd></div>
            <div><dt>Contexto local</dt><dd><code>{e.context_id}</code></dd></div>
            <div><dt>ID de alerta</dt><dd><code>{alert.alert_id}</code></dd></div>
            <div><dt>Revisión</dt><dd>{alert.revision}{alert.review && ` · ${REASONS[alert.review.reason_code]}`}</dd></div>
          </dl></details>
          {open && <div className="studio sv-tools">
            <button disabled={!index} onClick={() => choose(items[index-1].alert_id)}>Acción anterior</button>
            <span role="status">{index + 1} de {items.length}</span>
            <button disabled={index + 1 >= items.length} onClick={() => choose(items[index+1].alert_id)}>Acción siguiente</button>
            <button onClick={() => {
              const button = article.current?.querySelector<HTMLButtonElement>('.sv-thumbnail')
              go(current)
              button?.focus()
            }}>Volver a la lista</button>
            {backToReplay && <button onClick={backToReplay}>Volver al replay</button>}
          </div>}
          {request ? <Evidence request={request} alert={alert} open={open} toggle={() => {
            if (open) go(current)
            else choose(alert.alert_id)
          }}>{form}</Evidence> :
            <p>Sin evidencia visual en esta vista.</p>}
        </section>
        {!request && form}
      </article>
    })}
    {request && items.length > 10 && <Pagination page={current+1} loading={loading} hasNext={(current+1)*10 < items.length}
      previous={() => go(current-1)} next={() => go(current+1)} />}
    {(!request || !!next || history.length > 1) && <Pagination page={history.length} loading={loading} hasNext={!!next}
      previous={() => { go(0); setReceipt(undefined); setHistory(history.slice(0, -1)) }}
      next={() => { go(0); setReceipt(undefined); if (next) setHistory([...history, next]) }} />
    }
  </>
}
