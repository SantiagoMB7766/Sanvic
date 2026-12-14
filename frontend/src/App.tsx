import { Activity, History, LayoutDashboard, ListChecks, LogOut, ScanLine } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Alerts } from './alerts/Alerts'
import { Actions } from './actions/Actions'
import { createClient } from './api/client'
import type { Client, Scope } from './api/client'
import { Audit } from './audit/Audit'
import { Dashboard } from './dashboard/Dashboard'
import { AlertDetail } from './review/Review'
import { Login } from './session/Login'
import { PREFERENCE_KEY, Technical } from './technical/Technical'
import type { Preference } from './technical/Technical'
import { DemoBadge, Notice } from './ui/components'

type View = 'dashboard' | 'alerts' | 'detail' | 'audit' | 'technical' | 'actions'
type Session = { client: Client; scope: Scope }

const MENU = {
  dashboard: { title: 'Panel de control', icon: LayoutDashboard },
  alerts: { title: 'Alertas sintéticas', icon: ListChecks },
  actions: { title: 'Acciones observables', icon: ScanLine },
  audit: { title: 'Auditoría', icon: History },
  technical: { title: 'Estado y ajustes', icon: Activity },
}

function readDensity(): Preference {
  try { return localStorage.getItem(PREFERENCE_KEY) === 'compact' ? 'compact' : 'comfortable' }
  catch { return 'comfortable' }
}

function Workspace({ session, leave }: { session: Session; leave: () => void }) {
  const { client, scope } = session
  const [view, setView] = useState<View>(scope === 'audit' ? 'audit' : 'dashboard')
  const [id, setId] = useState('')
  const [unavailable, setUnavailable] = useState(false)
  const [density, setDensity] = useState(readDensity)
  const main = useRef<HTMLElement>(null)
  const started = useRef(false)
  const nav: (keyof typeof MENU)[] = scope === 'audit' ? ['audit', 'technical'] : ['dashboard', 'alerts', 'technical']
  if (scope !== 'audit' && new URLSearchParams(location.search).get('actions') === '1') nav.splice(2, 0, 'actions')
  const selected = view === 'detail' ? 'alerts' : view

  useEffect(() => {
    if (started.current) main.current?.focus()
    started.current = true
  }, [view])

  const onMissing = useCallback(() => { setUnavailable(true); setView('alerts') }, [])
  function open(alertId: string) { setUnavailable(false); setId(alertId); setView('detail') }
  function saveDensity(value: Preference) {
    setDensity(value)
    try { localStorage.setItem(PREFERENCE_KEY, value) } catch { /* Optional display preference. */ }
  }

  return <div className={`workspace density-${density}`}>
    <a className="skip" href="#content">Saltar al contenido</a>
    <aside className="sidebar">
      <div className="brand"><span className="logo"><ScanLine size={23} aria-hidden="true" /></span><div>Sanvic<small>Consola local</small></div></div>
      <nav aria-label="Navegación principal">
        <p className="eyebrow">Espacio de trabajo</p>
        {nav.map(item => {
          const { title, icon: Icon } = MENU[item]
          return <button key={item} type="button" className={selected === item ? 'nav-active' : undefined}
            aria-current={selected === item ? 'page' : undefined} onClick={() => setView(item)}>
            <Icon size={18} aria-hidden="true" />{title}
          </button>
        })}
      </nav>
      <div className="sidebar-footer">
        <span className="workspace-kind"><span aria-hidden="true" />{scope === 'audit' ? 'Área de auditoría' : scope === 'reader' ? 'Área de consulta' : 'Área de revisión'}</span>
        <button className="button secondary" onClick={leave}><LogOut size={16} aria-hidden="true" /> Cerrar sesión</button>
      </div>
    </aside>
    <div className="workspace-body">
      <header className="topbar"><span>Sanvic <span aria-hidden="true">/</span> {MENU[selected].title}</span><DemoBadge /></header>
      <main className="content" id="content" ref={main} tabIndex={-1}>
        {view === 'dashboard' && <Dashboard client={client} open={open} goAlerts={() => setView('alerts')} />}
        {view === 'alerts' && <Alerts client={client} open={open}
          notice={unavailable && <Notice>La alerta ya no está disponible. Se actualizó la cola.</Notice>} />}
        {view === 'detail' && <AlertDetail key={id} client={client} id={id} mayReview={scope === 'reviewer'}
          onMissing={onMissing} back={() => setView('alerts')} />}
        {view === 'audit' && <Audit client={client} />}
        {view === 'actions' && <Actions client={client} mayReview={scope === 'reviewer'} />}
        {view === 'technical' && <Technical density={density} onDensity={saveDensity} />}
      </main>
    </div>
  </div>
}

export function App() {
  const [session, setSession] = useState<Session>()
  const [message, setMessage] = useState('')
  const current = useRef<AbortController | null>(null)
  useEffect(() => () => current.current?.abort(), [])

  function signOut(reason = '') {
    current.current?.abort()
    current.current = null
    setSession(undefined)
    setMessage(reason)
  }

  function enter(token: string, scope: Scope) {
    current.current?.abort()
    const controller = new AbortController()
    current.current = controller
    const client = createClient(token, () => {
      if (current.current === controller) signOut('La credencial ha caducado o ya no es válida.')
    }, controller.signal)
    setMessage('')
    setSession({ client, scope })
  }

  return session ? <Workspace session={session} leave={() => signOut()} /> : <Login message={message} onLogin={enter} />
}
