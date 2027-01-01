import { Activity, History, LayoutDashboard, ListChecks, MousePointerClick, LogOut, ScanLine } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Alerts } from './alerts/Alerts'
import { Actions } from './actions/Actions'
import { ApiError, createClient } from './api/client'
import type { Client, Scope } from './api/client'
import { Audit } from './audit/Audit'
import { Dashboard } from './dashboard/Dashboard'
import { AlertDetail, type Draft } from './review/Review'
import { Login } from './session/Login'
import { Studio } from './studio/Studio'
import type { ReplayTarget } from './studio/DemoHistory'
import { PREFERENCE_KEY, Technical } from './technical/Technical'
import type { Preference } from './technical/Technical'
import { DemoBadge, Notice } from './ui/components'

type View = 'dashboard' | 'alerts' | 'detail' | 'audit' | 'technical' | 'studio' | 'actions'
type Session = { client: Client; scope: Scope; studio: (profile: string, signal: AbortSignal, speed?: number, base?: string, source?: string, revision?: number, sample?: string) => Promise<Response> }
const enabled = new URLSearchParams(location.search).get('studio') === '1'

const MENU = {
  dashboard: { title: 'Panel de control', icon: LayoutDashboard },
  studio: { title: 'Analizar vídeo', icon: ScanLine },
  alerts: { title: 'Alertas sintéticas', icon: ListChecks },
  actions: { title: 'Acciones observables', icon: MousePointerClick },
  audit: { title: 'Auditoría', icon: History },
  technical: { title: 'Estado y ajustes', icon: Activity },
}

function readDensity(): Preference {
  try { return localStorage.getItem(PREFERENCE_KEY) === 'compact' ? 'compact' : 'comfortable' }
  catch { return 'comfortable' }
}

function Workspace({ session, leave }: { session: Session; leave: () => void }) {
  const { client, scope } = session
  const [view, setView] = useState<View>(scope === 'audit' ? 'audit' : enabled ? 'studio' : 'dashboard')
  const [id, setId] = useState('')
  const [replay, setReplay] = useState<ReplayTarget>()
  const [drafts, setDrafts] = useState<Record<string, Draft>>({})
  const dirty = Object.keys(drafts).length > 0
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => { event.preventDefault(); event.returnValue = true }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  const [pendingOnly, setPendingOnly] = useState(false)
  const [unavailable, setUnavailable] = useState(false)
  const [density, setDensity] = useState(readDensity)
  const main = useRef<HTMLElement>(null)
  const started = useRef(false)
  const nav: (keyof typeof MENU)[] = scope === 'audit' ? ['audit', 'technical'] : ['dashboard', 'alerts', 'technical']
  if (enabled && scope !== 'audit') nav.splice(1, 0, 'studio')
  if (scope !== 'audit' && new URLSearchParams(location.search).get('actions') === '1') nav.splice(2, 0, 'actions')
  const selected = view === 'detail' ? 'alerts' : view

  useEffect(() => {
    const result = view === 'studio' && replay ? main.current?.querySelector<HTMLElement>('.sv-result') : null
    if (result) {
      result.focus({ preventScroll: true })
      result.scrollIntoView({ block: 'start' })
    } else if (started.current) main.current?.focus()
    started.current = true
  }, [view, replay])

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
            aria-current={selected === item ? 'page' : undefined} onClick={() => { setReplay(undefined); setView(item) }}>
            <Icon size={18} aria-hidden="true" />{title}
          </button>
        })}
      </nav>
      <div className="sidebar-footer">
        <span className="workspace-kind"><span aria-hidden="true" />{scope === 'audit' ? 'Área de auditoría' : scope === 'reader' ? 'Área de consulta' : 'Área de revisión'}</span>
        <button className="button secondary" onClick={() => {
          if (!dirty || window.confirm('Hay decisiones en preparación. ¿Cerrar sesión y perder los borradores?')) leave()
        }}><LogOut size={16} aria-hidden="true" /> Cerrar sesión</button>
      </div>
    </aside>
    <div className="workspace-body">
      <header className="topbar"><span>Sanvic <span aria-hidden="true">/</span> {MENU[selected].title}</span><DemoBadge /></header>
      <main className="content" id="content" ref={main} tabIndex={-1}>
        {enabled && scope !== 'audit' && <Studio active={view === 'studio'} request={session.studio}
          actions={nav.includes('actions') && scope === 'reviewer' ? target => { setReplay(target); setView('actions') } : undefined} />}
        {view === 'dashboard' && <Dashboard client={client} open={open} goAlerts={pending => { setPendingOnly(pending); setView('alerts') }} />}
        {view === 'alerts' && <Alerts client={client} open={open} pendingOnly={pendingOnly} setPendingOnly={setPendingOnly}
          notice={unavailable && <Notice>La alerta ya no está disponible. Se actualizó la cola.</Notice>} />}
        {view === 'detail' && <AlertDetail key={id} client={client} id={id} mayReview={scope === 'reviewer'}
          onMissing={onMissing} back={() => setView('alerts')} />}
        {view === 'audit' && <Audit client={client} />}
        {view === 'actions' && <Actions client={client} mayReview={scope === 'reviewer'} replay={replay}
          drafts={drafts} updateDraft={(key, draft) => setDrafts(previous => {
            const next = { ...previous }
            if (draft) next[key] = draft
            else delete next[key]
            return next
          })}
          backToReplay={replay ? () => setView('studio') : undefined}
          request={enabled && scope === 'reviewer' ? session.studio : undefined} />}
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
    async function studio(profile: string, signal: AbortSignal, speed = 1, base?: string, source?: string, revision?: number, sample?: string) {
      const job = crypto.randomUUID()
      const headers = { Authorization: `Bearer ${token}`, 'X-Studio-Job': job,
        ...(revision !== undefined && source ? { 'X-Generated-Source': source, 'X-Studio-Purpose': 'prepare-generated',
          'X-Studio-Revision': String(revision), ...(sample ? { 'X-Studio-Sample': sample } : {}) } : {}) }
      const combined = AbortSignal.any([signal, controller.signal])
      const jobs = profile === 'jobs'
      const jsonPost = jobs || profile === 'visual-mark'
      if (!jobs && !['models', 'disable', 'restore'].includes(profile) && !/^(event|thumb|history|drawing|revoke|visual)-/.test(profile)) combined.addEventListener('abort', () => {
        void fetch('/studio/cancel', { method: 'POST', headers, cache: 'no-store', credentials: 'omit',
          redirect: 'error', keepalive: profile === 'AVI' }).catch(() => undefined)
      }, { once: true })
      const response = await fetch(jobs ? '/studio/jobs' : `/studio/${encodeURIComponent(profile)}?speed=${speed}`, {
        signal: combined, credentials: 'omit', redirect: 'error',
        cache: 'no-store', method: jsonPost || profile === 'V4' || ['prepare', 'disable', 'restore'].includes(profile) || /^(revoke|resume)-/.test(profile) ? 'POST' : 'GET',
        body: jsonPost ? base : undefined,
        headers: jsonPost ? { ...headers, 'Content-Type': 'application/json' } : profile === 'V4' && base ? { ...headers, 'X-Generated-Base': base,
          ...(source ? { 'X-Generated-Source': source } : {}) } : headers,
      })
      if (response.status === 401 && current.current === controller) signOut('La credencial ha caducado.')
      if (!response.ok && /^(event|thumb)-/.test(profile)) throw new ApiError(response.status, 'evidence')
      if (!response.ok) throw new Error(response.status === 409 ? 'Hay otro análisis en curso.' : 'Servicio no disponible.')
      return response
    }
    setSession({ client, scope, studio })
  }

  return session ? <Workspace session={session} leave={() => signOut()} /> : <Login message={message} onLogin={enter} />
}
