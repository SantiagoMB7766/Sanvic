import type { components, paths } from './generated'

type Schemas = components['schemas']
export type Alert = Schemas['AlertResponse']
export type ActionAlert = Schemas['ActionAlertResponse']
type ActionPage = Schemas['ActionAlertPage'] & { kind?: never }

function exactNs(value: unknown): value is string {
  return typeof value === 'string' && /^(0|[1-9][0-9]{0,18})$/.test(value)
    && BigInt(value) <= 9223372036854775807n
}

function checkAction(record: ActionAlert) {
  const e = record?.event
  if (record?.kind !== 'action_alert' || record.schema_version !== 1 ||
    e?.kind !== 'observable_action' || e.schema_version !== 1 ||
    !['lift', 'place'].includes(e.action) || !['observed_background', 'class_change'].includes(e.close_reason) ||
    ![e.block_index, e.start_ns, e.confirmation_ns, e.last_admitted_ns, e.end_ns, e.duration_ns,
      record.admitted_at_ns, record.review === null ? '0' : record.review?.reviewed_at_ns].every(exactNs) ||
    BigInt(e.start_ns) > BigInt(e.confirmation_ns) || BigInt(e.confirmation_ns) > BigInt(e.last_admitted_ns) ||
    BigInt(e.last_admitted_ns) >= BigInt(e.end_ns) || BigInt(e.end_ns) > BigInt(e.duration_ns)) {
    throw new ApiError(502, 'invalid_response', true)
  }
}
export type ReviewInput = NonNullable<paths['/api/v1/alerts/{alert_id}/review']['post']['requestBody']>['content']['application/json']
export type Scope = 'reader' | 'reviewer' | 'audit'

export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, readonly retryable = false) {
    super(code)
  }
}

export function errorMessage(error: unknown): string {
  const status = error instanceof ApiError ? error.status : 0
  switch (status) {
    case 400:
    case 422: return 'La solicitud no es válida. Comprueba los campos y el motivo.'
    case 401: return 'La credencial no es válida o ha caducado. Vuelve a acceder.'
    case 403: return 'La credencial no tiene permiso para esta operación.'
    case 404: return 'La alerta ya no está disponible. Es posible que se haya eliminado.'
    case 409: return 'La revisión cambió. Consulta el estado actual.'
    case 408: return 'La solicitud excedió el tiempo de espera.'
    case 413: return 'La solicitud excede el tamaño permitido.'
    case 415: return 'El formato de la solicitud no está admitido.'
    case 507: return 'El almacenamiento local está lleno.'
    default: return 'No se pudo completar la conexión con el backend. Comprueba el servicio local.'
  }
}

type Options = {
  token?: string
  signal?: AbortSignal
  body?: ReviewInput
}

async function request<T extends { schema_version: 1; kind?: string }>(
  path: string, kind: T['kind'], { token, signal, body }: Options,
): Promise<T> {
  const headers = new Headers({ Accept: 'application/json' })
  if (token) headers.set('Authorization', `Bearer ${token}`)
  if (body) headers.set('Content-Type', 'application/json')
  const deadline = AbortSignal.timeout(8_000)
  const response = await fetch(`/api/v1${path}`, {
    method: body ? 'POST' : 'GET',
    headers, body: body ? JSON.stringify(body) : undefined,
    signal: signal ? AbortSignal.any([signal, deadline]) : deadline,
    cache: 'no-store', credentials: 'omit', redirect: 'error',
  })
  const payload: unknown = await response.json().catch(() => null)
  if (!response.ok) {
    const obj = payload as Partial<Schemas['ErrorResponse']> | null
    throw new ApiError(
      response.status, obj?.kind === 'error' && typeof obj.code === 'string' ? obj.code : 'http_error',
      obj?.retryable === true,
    )
  }
  const value = payload as T | null
  if (value?.schema_version !== 1 || value.kind !== kind) throw new ApiError(502, 'invalid_response', true)
  return value
}

export function createClient(token?: string, onExpired?: () => void, sessionSignal?: AbortSignal) {
  async function send<T extends { schema_version: 1; kind?: string }>(
    path: string, kind: T['kind'], signal?: AbortSignal, body?: ReviewInput,
  ) {
    try {
      return await request<T>(path, kind, {
        token, signal: signal && sessionSignal ? AbortSignal.any([signal, sessionSignal]) : signal ?? sessionSignal,
        body,
      })
    } catch (error) {
      if (!sessionSignal?.aborted && error instanceof ApiError && error.status === 401) onExpired?.()
      throw error
    }
  }

  async function sendAlert<T extends Alert | ActionAlert>(kind: T['kind'], id: string, signal?: AbortSignal, body?: ReviewInput): Promise<T> {
    const path = `/${kind === 'alert' ? 'alerts' : 'action-alerts'}/${encodeURIComponent(id)}`
    const alert = await send<T>(body ? `${path}/review` : path, kind, signal, body)
    if (alert.kind === 'action_alert') checkAction(alert)
    if (alert.alert_id !== id || (body && (
      alert.revision !== body.expected_revision + 1
      || alert.state !== body.decision
      || alert.review?.reason_code !== body.reason_code
    ))) {
      // The review UI already reads back uncertain responses without resending.
      throw new ApiError(502, 'invalid_response', true)
    }
    return alert
  }

  return {
    alerts: (cursor: string, pendingOnly: boolean, signal?: AbortSignal, limit = 25) =>
      send<Schemas['AlertPage']>(`/alerts?${new URLSearchParams({
        cursor, state: pendingOnly ? 'pending_review' : 'all', limit: String(limit),
      })}`, 'alerts', signal),
    alert: (id: string, signal?: AbortSignal) => sendAlert<Alert>('alert', id, signal),
    review: (id: string, body: ReviewInput, signal?: AbortSignal) =>
      sendAlert<Alert>('alert', id, signal, body),
    actions: async (cursor: string, signal?: AbortSignal) => {
      // #284 returns an untagged page; each entry has its own discriminator.
      const page = await send<ActionPage>(`/action-alerts?${new URLSearchParams({ cursor, state: 'all' })}`, undefined, signal)
      if (!Array.isArray(page.items) || (page.next_cursor !== null && !exactNs(page.next_cursor))) {
        throw new ApiError(502, 'invalid_response', true)
      }
      page.items.forEach(checkAction)
      return page
    },
    actionReview: {
      alert: (id: string, signal?: AbortSignal) => sendAlert<ActionAlert>('action_alert', id, signal),
      review: (id: string, body: ReviewInput, signal?: AbortSignal) =>
        sendAlert<ActionAlert>('action_alert', id, signal, body),
    },
    audit: (cursor: string, signal?: AbortSignal, limit = 25) =>
      send<Schemas['AuditPage']>(`/audit?${new URLSearchParams({ cursor, limit: String(limit) })}`, 'audit', signal),
  }
}

export type Client = ReturnType<typeof createClient>

export function health(signal?: AbortSignal) {
  return request<Schemas['Health']>('/health', 'health', { signal })
}
