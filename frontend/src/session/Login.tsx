import { ArrowRight, KeyRound, ScanLine } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { errorMessage, health } from '../api/client'
import type { Scope } from '../api/client'
import { DemoBadge, Notice } from '../ui/components'
import { validateSession } from './session'
import { useRemote } from '../ui/useRemote'

function StudioAccess() {
  const { loading, error, data, refresh } = useRemote(health)
  if (loading) return <p role="status">Comprobando el servicio local…</p>
  if (error || data?.status !== 'ok') return <Notice error>
    <span>El servicio no responde. Si se cerró, vuelve a abrir Studio y usa la nueva URL.
      {' '}<button className="button secondary" onClick={() => void refresh()}>Reintentar conexión</button></span>
  </Notice>
  return <p className="muted" role="status">Servicio local disponible. Elige el archivo del arranque actual o usa tu token.</p>
}

export function Login({ onLogin, message }: { onLogin: (token: string, scope: Scope) => void; message: string }) {
  const studio = new URLSearchParams(location.search).get('studio') === '1'
  const [scope, setScope] = useState<Scope>('reviewer')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const field = useRef<HTMLInputElement>(null)
  const attempt = useRef<AbortController | null>(null)
  useEffect(() => () => attempt.current?.abort(), [])

  async function access(file?: File) {
    try {
      if (!file || file.name !== 'access.json' || file.size > 2048) throw Error()
      const credential = JSON.parse(await file.text())[scope]
      if (!field.current || typeof credential !== 'string' || !/^[a-f0-9]{64}$/.test(credential)) throw Error()
      field.current.value = credential
      await submit()
    } catch { setError('Elige el access.json del arranque actual.') }
  }

  async function submit() {
    if (attempt.current || !field.current) return
    const token = field.current.value.trim()
    field.current.value = ''
    if (!/^[a-f0-9]{64}$/.test(token)) {
      setError('Introduce el token de desarrollo emitido por el backend.')
      field.current.focus()
      return
    }
    const controller = new AbortController()
    attempt.current = controller
    setBusy(true)
    setError('')
    try {
      await validateSession(token, scope, controller.signal)
      if (!controller.signal.aborted) onLogin(token, scope)
    } catch (failure) {
      if (!controller.signal.aborted) setError(errorMessage(failure))
    } finally {
      if (!controller.signal.aborted) {
        setBusy(false)
        attempt.current = null
      }
    }
  }

  return <main className="login-layout">
    <div className="login-brand">
      <header className="brand"><span className="logo"><ScanLine size={23} aria-hidden="true" /></span><div>Sanvic<small>Consola local</small></div></header>
      <div><DemoBadge /><h1>Observa, revisa<br />y verifica.</h1>
        <p>{studio ? 'Sanvic Studio · Entra en Revisión para probar la demo con material generado.' :
          'Un espacio local para probar la revisión de alertas con datos sintéticos y trazabilidad.'}</p>
      </div>
      <p className="login-footer">Sanvic · Revisión humana · Entorno de desarrollo</p>
    </div>
    <section className="login-form panel" aria-labelledby="access-title" onDragOver={e => e.preventDefault()}
      onDrop={e => { e.preventDefault(); if (!busy) void access(e.dataTransfer.files[0]) }}>
      <span className="metric-icon"><KeyRound size={20} aria-hidden="true" /></span>
      <h2 id="access-title">Acceso local</h2>
      {studio ? <StudioAccess /> : <p className="muted">Usa la credencial emitida por tu backend.</p>}
      {(error || message) && <Notice error>{error || message}</Notice>}
      <form className="form-fields" onSubmit={event => { event.preventDefault(); void submit() }}>
        <label>Área de trabajo<select value={scope} onChange={event => setScope(event.target.value as Scope)} disabled={busy}>
          <option value="reviewer">Revisión</option><option value="reader">Solo consulta</option><option value="audit">Auditoría</option>
        </select></label>
        {studio &&
          <label>Arrastra aquí el access.json de Finder o selecciónalo
            <input type="file" accept=".json" disabled={busy} onChange={e => {
              void access(e.target.files?.[0]); e.target.value = ''
            }} />
          </label>}
        <label>Token de desarrollo<input required ref={field} type="password" autoComplete="off" spellCheck={false} disabled={busy} /></label>
        <button type="submit" className="button primary" disabled={busy}>{busy ? 'Validando…' : 'Acceder'} <ArrowRight size={17} aria-hidden="true" /></button>
      </form>
      <p className="muted footnote">La sesión vive solo en esta pestaña. El backend comprueba los permisos de cada operación.</p>
    </section>
  </main>
}
