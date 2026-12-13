import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, createClient, errorMessage } from './client'
import { validateSession } from '../session/session'
import { canRefresh, REFRESH_MS } from '../ui/useRemote'
import { needsReadBack } from '../review/Review'
import { formatUtc, interval } from '../ui/components'

afterEach(() => vi.unstubAllGlobals())

const page = { schema_version: 1, kind: 'alerts', items: [], next_cursor: '9223372036854775807' }
const pending = { schema_version: 1, kind: 'alert', alert_id: 'requested', state: 'pending_review', revision: 0, review: null }
const decision = { expected_revision: 0, decision: 'dismissed', reason_code: 'test_discard' } as const
const reviewed = { ...pending, state: decision.decision, revision: 1,
  review: { reason_code: decision.reason_code, reviewed_at_ns: '1000000000' } }

describe('cliente de revisión sintética', () => {
  it.each([9007199254740992, '09007199254740993', '9223372036854775808', '1e8'])(
    'rechaza nanosegundos de acción no canónicos: %s', async start_ns => {
      const event = { schema_version: 1, kind: 'observable_action', action: 'lift', block_index: '0',
        start_ns, confirmation_ns: '9007199254740994', last_admitted_ns: '9007199254740994',
        end_ns: '9007199254740995', duration_ns: '9007199254740996', close_reason: 'observed_background' }
      const item = { ...pending, kind: 'action_alert', event, admitted_at_ns: '100' }
      vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({
        schema_version: 1, items: [item], next_cursor: null,
      })))
      await expect(createClient().actions('0')).rejects.toMatchObject({ status: 502 })
    })

  it('conserva cursores exactos y usa la credencial solo en cabecera de una ruta local', async () => {
    const fetch = vi.fn().mockResolvedValue(Response.json(page))
    vi.stubGlobal('fetch', fetch)
    const result = await createClient('development-token').alerts(page.next_cursor, true)
    expect(result.next_cursor).toBe(page.next_cursor)
    const [url, options] = fetch.mock.calls[0]
    expect(url).toBe(`/api/v1/alerts?cursor=${page.next_cursor}&state=pending_review&limit=25`)
    expect(options.headers.get('Authorization')).toBe('Bearer development-token')
    expect(options.credentials).toBe('omit')
    expect(options.redirect).toBe('error')
    expect(interval('9007199254740993', '9007199254740995')).toBe('9007199254740993 – 9007199254740995 ns')
    expect(formatUtc('1000000000')).toBe('1970-01-01 00:00:01 UTC')
  })

  it('evita que un 403 cierre la sesión y permite invalidarla ante 401', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(Response.json({ kind: 'error', code: 'forbidden' }, { status: 403 }))
      .mockResolvedValueOnce(Response.json(null, { status: 401 }))
    vi.stubGlobal('fetch', fetch)
    const expired = vi.fn()
    const client = createClient('development-token', expired)
    await expect(client.audit('0')).rejects.toMatchObject({ status: 403, code: 'forbidden' })
    expect(expired).not.toHaveBeenCalled()
    await expect(client.audit('0')).rejects.toMatchObject({ status: 401 })
    expect(expired).toHaveBeenCalledOnce()
  })

  it('valida el área con una lectura y no inventa un endpoint de sesión', async () => {
    const fetch = vi.fn().mockResolvedValue(Response.json({ schema_version: 1, kind: 'audit', items: [], next_cursor: null }))
    vi.stubGlobal('fetch', fetch)
    await validateSession('development-token', 'audit', new AbortController().signal)
    expect(fetch.mock.calls[0][0]).toBe('/api/v1/audit?cursor=0&limit=1')
  })

  it('no muestra textos de errores HTML o de versiones inesperadas', async () => {
    const fetch = vi.fn().mockResolvedValueOnce(new Response('<p>internal detail</p>', { status: 503 }))
      .mockResolvedValueOnce(Response.json({ ...page, schema_version: 2 }))
    vi.stubGlobal('fetch', fetch)
    const client = createClient()
    await expect(client.alerts('0', false)).rejects.toMatchObject({ status: 503, code: 'http_error' })
    await expect(client.alerts('0', false)).rejects.toMatchObject({ status: 502, code: 'invalid_response' })
    expect(errorMessage(new ApiError(507, 'storage_full'))).toMatch(/almacenamiento/)
  })

  it('rechaza el detalle de otra alerta antes de permitir su revisión', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ ...pending, alert_id: 'other' })))
    await expect(createClient().alert('requested')).rejects.toMatchObject({ status: 502, code: 'invalid_response' })
  })

  it.each([
    { ...reviewed, alert_id: 'other' },
    pending,
    { ...reviewed, revision: 2 },
    { ...reviewed, state: 'confirmed_observation' },
    { ...reviewed, review: { ...reviewed.review, reason_code: 'insufficient_evidence' } },
  ])('reconcilia en lugar de confirmar una revisión no acreditada: %j', async reply => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(reply)))
    const failure = await createClient().review('requested', decision).catch((error: unknown) => error)
    expect(failure).toMatchObject({ status: 502, code: 'invalid_response' })
    expect(needsReadBack(failure)).toBe(true)
  })

  it('acepta la confirmación de la revisión solicitada', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(reviewed)))
    await expect(createClient().review('requested', decision)).resolves.toEqual(reviewed)
  })
})

describe('concurrencia de pantalla', () => {
  it('refresca cada diez segundos solo en la primera página visible fuera de revisión', () => {
    expect(REFRESH_MS).toBe(10_000)
    expect(canRefresh(true, true, false)).toBe(true)
    expect(canRefresh(false, true, false)).toBe(false)
    expect(canRefresh(true, false, false)).toBe(false)
    expect(canRefresh(true, true, true)).toBe(false)
  })

  it('exige reconciliación para conflicto, plazo o respuesta incierta', () => {
    for (const status of [408, 409, 502, 503]) expect(needsReadBack(new ApiError(status, 'failure'))).toBe(true)
    expect(needsReadBack(new TypeError('network'))).toBe(true)
    expect(needsReadBack(new ApiError(403, 'forbidden'))).toBe(false)
  })
})
