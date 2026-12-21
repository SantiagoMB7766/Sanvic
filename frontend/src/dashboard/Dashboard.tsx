import { Activity, ArrowRight, CheckCircle2, Clock3, Layers } from 'lucide-react'
import { useCallback } from 'react'
import { AlertTable } from '../alerts/Alerts'
import { health } from '../api/client'
import type { Client } from '../api/client'
import { Notice, PageHeader, Refresh } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export function Dashboard({ client, open, goAlerts }: { client: Client; open: (id: string) => void; goAlerts: (pending: boolean) => void }) {
  const load = useCallback((signal: AbortSignal) => client.alerts('0', false, signal), [client])
  const alerts = useRemote(load, true)
  const service = useRemote(health, true)
  const items = alerts.data?.items
  const pending = items?.filter(item => item.state === 'pending_review').length
  const cards = [
    { label: 'Alertas cargadas', value: items?.length, icon: Layers, hint: 'Hasta 25 por página' },
    { label: 'Pendientes', value: pending, icon: Clock3, hint: 'Por revisar' },
    { label: 'Resueltas', value: items && pending !== undefined ? items.length - pending : undefined, icon: CheckCircle2, hint: 'Confirmadas y descartadas' },
  ]
  return <>
    <PageHeader label="Centro de operaciones" title="Panel de control"
      description="Resumen de la primera página de alertas sintéticas."
      actions={<Refresh loading={alerts.loading || service.loading} onClick={() => { void alerts.refresh(); void service.refresh() }} />} />
    <div className="metrics">
      {cards.map(({ label, value, icon: Icon, hint }) => <article className="metric panel" key={label}>
        <span className="metric-icon"><Icon size={20} aria-hidden="true" /></span>
        <p>{label}</p><strong>{value ?? '—'}</strong><small>{hint}</small>
      </article>)}
      <article className="metric panel" data-online={!service.error && !!service.data}>
        <span className="metric-icon"><Activity size={20} aria-hidden="true" /></span>
        <p>Servicio local</p><strong className="health-value">{service.error ? 'No disponible' : service.data ? 'Operativo' : 'Comprobando'}</strong>
        <small>API v1 · SQLite</small>
      </article>
    </div>
    {items && items.length > 0 && pending !== undefined &&
      <div className="queue-summary panel">
        <div>
          <p>Revisión de la página <strong>{items.length - pending} de {items.length}</strong></p>
          <progress aria-label="Alertas resueltas en la página" max={items.length} value={items.length - pending} />
        </div>
        <button className="button primary" onClick={() => goAlerts(true)}>
          Ver pendientes <ArrowRight size={16} aria-hidden="true" />
        </button>
      </div>}
    <section className="panel" aria-labelledby="activity-title">
      <div className="panel-header">
        <div><h2 id="activity-title">Actividad reciente</h2><p className="muted">Hasta cinco entradas de la primera página.</p></div>
        <button className="button secondary" onClick={() => goAlerts(false)}>Ir a la cola <ArrowRight size={16} aria-hidden="true" /></button>
      </div>
      {alerts.error && <Notice error>{alerts.error}</Notice>}
      {items && <AlertTable items={items.slice(-5).reverse()} open={open} />}
      {!items && alerts.loading && <Notice>Cargando actividad…</Notice>}
    </section>
  </>
}
