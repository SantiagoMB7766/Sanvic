import { useCallback, useState } from 'react'
import type { Client } from '../api/client'
import { ReviewForm } from '../review/Review'
import { Empty, Notice, PageHeader, Pagination, REASONS, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export function Actions({ client, mayReview }: { client: Client; mayReview: boolean }) {
  const [history, setHistory] = useState(['0'])
  const [message, setMessage] = useState('')
  const cursor = history.at(-1)!
  const load = useCallback((signal: AbortSignal) => client.actions(cursor, signal), [client, cursor])
  const { data, error, loading, refresh } = useRemote(load)
  const next = data?.next_cursor
  function reload(text: string) {
    setMessage(text)
    void refresh()
  }
  return <>
    <PageHeader label="Revisión local" title="Acciones observables"
      description="Demo con datos generados. Intervalos con fin exclusivo, sin acceso a vídeo ni inferencia en directo."
      actions={<Refresh loading={loading} onClick={() => reload('')} />} />
    {message && <Notice>{message}</Notice>}
    {error && <Notice error>{error}</Notice>}
    {data?.items.length === 0 && <Empty text="No hay acciones para mostrar." />}
    {!loading && !error && data?.items.map(alert => {
      const e = alert.event
      return <article key={alert.alert_id}>
        <section className="panel detail-panel">
          <div className="detail-title"><h2>{e.action === 'lift' ? 'Levantar' : 'Depositar'}</h2><Status state={alert.state} /></div>
          <dl className="details">
            <div><dt>Intervalo (ns)</dt><dd className="mono">[{e.start_ns}, {e.end_ns})</dd></div>
            <div><dt>Confirmación / último PTS (ns)</dt><dd>{e.confirmation_ns} / {e.last_admitted_ns}</dd></div>
            <div><dt>Bloque {e.block_index} · cierre</dt><dd>{e.close_reason === 'class_change' ? 'Cambio de clase' : 'Fondo observado'}</dd></div>
            <div><dt>Contexto local</dt><dd><code>{e.context_id}</code></dd></div>
            <div><dt>ID de alerta</dt><dd><code>{alert.alert_id}</code></dd></div>
            <div><dt>Revisión</dt><dd>{alert.revision}{alert.review && ` · ${REASONS[alert.review.reason_code]}`}</dd></div>
          </dl>
        </section>
        {mayReview && alert.state === 'pending_review' &&
          <ReviewForm alert={alert} client={client.actionReview} onUpdate={(_, text) => reload(text)}
            onMissing={() => reload('La acción ya no está disponible.')} />}
      </article>
    })}
    <Pagination page={history.length} loading={loading} hasNext={!!next}
      previous={() => setHistory(history.slice(0, -1))} next={() => next && setHistory([...history, next])} />
  </>
}
