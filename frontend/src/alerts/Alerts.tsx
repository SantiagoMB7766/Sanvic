import { ArrowUpRight, ListFilter } from 'lucide-react'
import { useCallback, useState } from 'react'
import type { ReactNode } from 'react'
import type { Alert, Client } from '../api/client'
import { Empty, interval, Notice, PageHeader, Pagination, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export function AlertTable({ items, open }: { items: Alert[]; open: (id: string) => void }) {
  if (!items.length) return <Empty text="No hay alertas en esta página." />
  return <div className="table-wrap alert-list">
    <table className="data-table">
      <caption className="sr-only">Alertas sintéticas de la página cargada</caption>
      <thead><tr><th scope="col">Evento</th><th scope="col">Intervalo sintético</th><th scope="col">Incertidumbre</th><th scope="col">Revisión</th><th scope="col"><span className="sr-only">Detalle</span></th></tr></thead>
      <tbody>{items.map(alert => <tr key={alert.alert_id}>
        <td><strong>Observación genérica</strong><small>{alert.event_id.slice(0, 12)} · {alert.source_id}</small></td>
        <td className="mono"><span aria-hidden="true">Intervalo</span>{interval(alert.start_ns, alert.end_ns)}</td>
        <td><span aria-hidden="true">Incertidumbre</span>{alert.uncertainty === 'none_known' ? 'Ninguna declarada' : 'Sintética declarada'}</td>
        <td><Status state={alert.state} /></td>
        <td><button className="button secondary compact" onClick={() => open(alert.alert_id)}>
          Ver detalle <span className="sr-only">de {alert.event_id}</span><ArrowUpRight size={15} aria-hidden="true" />
        </button></td>
      </tr>)}</tbody>
    </table>
  </div>
}

export function Alerts({ client, open, notice, pendingOnly, setPendingOnly }: {
  client: Client; open: (id: string) => void; notice?: ReactNode
  pendingOnly: boolean; setPendingOnly: (pending: boolean) => void
}) {
  const [cursors, setCursors] = useState(['0'])
  const cursor = cursors[cursors.length - 1]
  const load = useCallback((signal: AbortSignal) => client.alerts(cursor, pendingOnly, signal), [client, cursor, pendingOnly])
  const { data, error, loading, updated, refresh } = useRemote(load, cursor === '0')
  const next = data?.next_cursor

  return <>
    <PageHeader label="Operaciones" title="Alertas sintéticas"
      description="Consulta observaciones de prueba y su estado de revisión."
      actions={<Refresh loading={loading} onClick={() => void refresh()} />} />
    {notice}
    <section className="panel" aria-label="Cola de alertas">
      <div className="panel-header">
        <label className="inline-field"><ListFilter size={16} aria-hidden="true" /> Estado
          <select value={pendingOnly ? 'pending' : 'all'} onChange={event => {
            setPendingOnly(event.target.value === 'pending')
            setCursors(['0'])
          }}>
            <option value="all">Todos</option><option value="pending">Pendientes</option>
          </select>
        </label>
        <span className="muted text-sm">{data ? `${data.items.length} en esta página` : 'Sin página cargada'}</span>
      </div>
      {error && <Notice error>{error}</Notice>}
      {data && <AlertTable items={data.items} open={open} />}
      {!data && loading && <Notice>Cargando alertas…</Notice>}
      <Pagination page={cursors.length} hasNext={next != null} loading={loading}
        previous={() => setCursors(cursors.slice(0, -1))} next={() => { if (next != null) setCursors([...cursors, next]) }} />
      {updated && <p className="panel-foot muted">Actualizada a las {updated.toLocaleTimeString()}{cursor === '0' ? ' · Refresco cada 10 s con la pestaña visible' : ' · Refresco automático pausado en páginas posteriores'}</p>}
    </section>
  </>
}
