import { AlertCircle, ArrowLeft, ArrowRight, Database, RefreshCw, Shield } from 'lucide-react'
import type { ReactNode } from 'react'
import type { Alert } from '../api/client'

export const STATES = {
  pending_review: 'Pendiente',
  confirmed_observation: 'Confirmada',
  dismissed: 'Descartada',
} satisfies Record<Alert['state'], string>

export const REASONS: Record<string, string> = {
  visible_example: 'Ejemplo visible',
  insufficient_evidence: 'Evidencia insuficiente',
  test_discard: 'Descarte de prueba',
}

export function formatUtc(ns: string) {
  const value = new Date(Number(BigInt(ns) / 1_000_000n))
  return `${value.toISOString().slice(0, 19).replace('T', ' ')} UTC`
}

export function interval(start: string, end: string) {
  return `${start} – ${end} ns`
}

export function DemoBadge() {
  return <span className="demo-badge"><Shield size={14} aria-hidden="true" /> Datos sintéticos</span>
}

export function PageHeader({ label, title, description, actions }: {
  label: string; title: string; description: string; actions?: ReactNode
}) {
  return <header className="page-heading">
    <div><p className="eyebrow">{label}</p><h1>{title}</h1><p className="muted">{description}</p></div>
    {actions}
  </header>
}

export function Status({ state }: { state: Alert['state'] }) {
  return <span className={`status ${state}`}><i aria-hidden="true" />{STATES[state]}</span>
}

export function Notice({ children, error = false }: { children: ReactNode; error?: boolean }) {
  return <div className={`notice ${error ? 'notice-error' : ''}`} role={error ? 'alert' : 'status'}>
    {error && <AlertCircle size={18} aria-hidden="true" />}{children}
  </div>
}

export function Empty({ text }: { text: string }) {
  return <div className="empty"><Database size={26} aria-hidden="true" /><p>{text}</p></div>
}

export function Refresh({ loading, onClick }: { loading: boolean; onClick: () => void }) {
  return <button className="button secondary" onClick={onClick} disabled={loading}>
    <RefreshCw size={16} aria-hidden="true" /> {loading ? 'Actualizando…' : 'Actualizar'}
  </button>
}

export function Pagination({ page, hasNext, previous, next, loading }: {
  page: number; hasNext: boolean; previous: () => void; next: () => void; loading: boolean
}) {
  return <nav className="pagination" aria-label="Paginación">
    <button className="button secondary" disabled={page === 1 || loading} onClick={previous}>
      <ArrowLeft size={16} aria-hidden="true" /> Anterior
    </button>
    <span>Página {page}</span>
    <button className="button secondary" disabled={!hasNext || loading} onClick={next}>
      Siguiente <ArrowRight size={16} aria-hidden="true" />
    </button>
  </nav>
}
