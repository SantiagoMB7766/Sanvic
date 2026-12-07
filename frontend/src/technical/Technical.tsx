import { Activity, Monitor, Shield } from 'lucide-react'
import { health } from '../api/client'
import { Notice, PageHeader, Refresh } from '../ui/components'
import { useRemote } from '../ui/useRemote'

export type Preference = 'comfortable' | 'compact'
export const PREFERENCE_KEY = 'sanvic.visual-density'

export function Technical({ density, onDensity }: { density: Preference; onDensity: (value: Preference) => void }) {
  const { data, error, loading, updated, refresh } = useRemote(health, true)
  return <>
    <PageHeader label="Sistema" title="Estado y ajustes" description="Comprueba el servicio y ajusta la presentación en este navegador."
      actions={<Refresh loading={loading} onClick={() => void refresh()} />} />
    <div className="settings-grid">
      <section className="panel detail-panel">
        <h2><Activity size={20} aria-hidden="true" /> Servicio local</h2>
        {error && <Notice error>{error}</Notice>}
        <dl className="details">
          <div><dt>Disponibilidad</dt><dd>{error ? 'No disponible' : data?.status === 'ok' ? 'Operativo' : 'Comprobando…'}</dd></div>
          <div><dt>Contrato</dt><dd>API v1</dd></div><div><dt>Almacenamiento</dt><dd>SQLite local</dd></div>
          <div><dt>Última respuesta válida</dt><dd>{updated?.toLocaleTimeString() ?? '—'}</dd></div>
        </dl>
        <a className="text-link" href="/api/v1/openapi.json" target="_blank" rel="noreferrer">Abrir OpenAPI <span className="sr-only">(nueva pestaña)</span></a>
      </section>
      <section className="panel detail-panel">
        <h2><Monitor size={20} aria-hidden="true" /> Preferencias visuales</h2>
        <div className="form-fields"><label>Densidad de tablas<select value={density} onChange={event => onDensity(event.target.value as Preference)}>
          <option value="comfortable">Cómoda</option><option value="compact">Compacta</option>
        </select></label></div>
        <p className="muted"><Shield size={15} aria-hidden="true" /> Solo se guarda esta preferencia. La configuración operativa se hace desde la CLI.</p>
      </section>
    </div>
  </>
}
