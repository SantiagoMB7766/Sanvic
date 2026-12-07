import { useCallback, useState } from 'react'
import type { Client } from '../api/client'
import { Empty, formatUtc, Notice, PageHeader, Pagination, REASONS, Refresh, Status } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export function Audit({ client }: { client: Client }) {
  const [cursors, setCursors] = useState(['0'])
  const cursor = cursors[cursors.length - 1]
  const load = useCallback((signal: AbortSignal) => client.audit(cursor, signal), [client, cursor])
  const { data, loading, error, refresh } = useRemote(load, cursor === '0')
  const next = data?.next_cursor
  return <>
    <PageHeader label="Trazabilidad" title="Historial de auditoría"
      description="Decisiones manuales registradas por el backend, en orden de confirmación."
      actions={<Refresh loading={loading} onClick={() => void refresh()} />} />
    <section className="panel" aria-label="Decisiones auditadas">
      {error && <Notice error>{error}</Notice>}
      {!data && loading && <Notice>Cargando decisiones…</Notice>}
      {data && (data.items.length === 0 ? <Empty text="No hay decisiones en esta página." /> :
        <div className="table-wrap" role="region" aria-label="Tabla de auditoría, desplazable horizontalmente" tabIndex={0}><table className="data-table">
          <caption className="sr-only">Decisiones, actor técnico y fecha</caption>
          <thead><tr><th scope="col">Alerta</th><th scope="col">Actor técnico</th><th scope="col">Decisión</th><th scope="col">Motivo</th><th scope="col">Fecha UTC</th></tr></thead>
          <tbody>{data.items.map(item => <tr key={item.sequence}>
            <td><code>{item.alert_id}</code><small>Revisión {item.revision}</small></td>
            <td>{item.actor}</td><td><Status state={item.state} /></td>
            <td>{REASONS[item.reason_code] ?? item.reason_code}</td><td>{formatUtc(item.reviewed_at_ns)}</td>
          </tr>)}</tbody>
        </table></div>)}
      <Pagination page={cursors.length} hasNext={next != null} loading={loading}
        previous={() => setCursors(cursors.slice(0, -1))} next={() => { if (next != null) setCursors([...cursors, next]) }} />
    </section>
  </>
}
