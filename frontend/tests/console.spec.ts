import { expect } from '@playwright/test'
import type { Page } from '@playwright/test'
import { mkdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test } from './backend'

async function login(page: Page, token: string, scope = 'reviewer') {
  await page.getByLabel('Área de trabajo').selectOption(scope)
  await page.getByLabel('Token de desarrollo').fill(token)
  await page.getByRole('button', { name: 'Acceder' }).click()
}

async function openFirst(page: Page) {
  await page.getByRole('button', { name: /^Ver detalle/ }).first().click()
  await expect(page.getByRole('heading', { name: 'Detalle de alerta' })).toBeVisible()
}

test('sesión desechable y permiso real incluso al elegir el área equivocada', async ({ page, backend }) => {
  await backend.seed(1)
  await page.goto('/')
  await login(page, '0'.repeat(64))
  await expect(page.getByRole('alert')).toContainText('no es válida')
  await login(page, backend.token.reader, 'audit')
  await expect(page.getByRole('alert')).toContainText('no tiene permiso')
  await login(page, backend.token.reader)
  await expect(page.getByRole('heading', { name: 'Panel de control' })).toBeVisible()
  await openFirst(page)
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  await expect(page.getByRole('button', { name: 'Enviar decisión' })).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('alert')).toContainText('no tiene permiso')
  await page.getByRole('button', { name: 'Estado y ajustes' }).click()
  await page.getByLabel('Densidad de tablas').selectOption('compact')
  const storage = await page.evaluate(() => ({
    local: Object.entries(localStorage), session: Object.entries(sessionStorage), cookies: document.cookie,
  }))
  expect(storage).toEqual({ local: [['sanvic.visual-density', 'compact']], session: [], cookies: '' })
  expect(page.url()).not.toContain(backend.token.reader)
  await page.reload()
  await expect(page.getByRole('heading', { name: 'Acceso local' })).toBeVisible()
  await login(page, backend.token.reader, 'reader')
  await openFirst(page)
  await expect(page.getByRole('button', { name: 'Preparar decisión' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await expect(page.getByRole('heading', { name: 'Acceso local' })).toBeVisible()
})

test('carga, paginación real y refresco periódico solo en primera página', async ({ page, backend }) => {
  await backend.seed(27)
  await page.clock.install()
  await page.goto('/')
  await login(page, backend.token.reviewer)
  let requests = 0
  await page.route(/\/api\/v1\/alerts\?/, async route => { requests++; await route.continue() })
  await page.getByRole('button', { name: 'Alertas sintéticas', exact: true }).click()
  const table = page.getByRole('table')
  await expect(table.getByRole('row')).toHaveCount(26)
  await page.getByRole('button', { name: 'Siguiente' }).click()
  await expect(page.getByText('Página 2')).toBeVisible()
  await expect(table.getByRole('row')).toHaveCount(3)
  const before = requests
  await page.clock.runFor(11_000)
  expect(requests).toBe(before)
  await page.getByRole('button', { name: 'Anterior' }).click()
  await expect(table.getByRole('row')).toHaveCount(26)
  const tick = requests
  await page.clock.runFor(10_000)
  await expect.poll(() => requests).toBe(tick + 1)
  await openFirst(page)
  const duringReview = requests
  await page.clock.runFor(20_000)
  expect(requests).toBe(duringReview)
})

test('carga anunciada y credencial invalidada durante la sesión', async ({ page, backend }) => {
  let release!: () => void
  const gate = new Promise<void>(resolve => { release = resolve })
  const dashboardAlerts = /\/api\/v1\/alerts\?.*limit=25/
  // StrictMode can cancel the first request and immediately start another.
  await page.route(dashboardAlerts, async route => { await gate; await route.continue() })
  await page.goto('/')
  try {
    await login(page, backend.token.reviewer)
    await expect(page.getByText('Cargando actividad…')).toBeVisible()
  } finally { release() }
  await expect(page.getByText('No hay alertas en esta página.')).toBeVisible()
  await page.unroute(dashboardAlerts)
  await page.route(dashboardAlerts, route => route.fulfill({
    status: 401, json: { schema_version: 1, kind: 'error', retryable: false, code: 'unauthenticated' },
  }))
  await page.getByRole('button', { name: 'Actualizar' }).click()
  await expect(page.getByRole('heading', { name: 'Acceso local' })).toBeVisible()
  await expect(page.getByRole('alert')).toContainText('ha caducado')
})

test('conflicto real, auditoría restringida y persistencia tras reiniciar', async ({ page, backend, request }) => {
  await backend.seed(1)
  await page.goto('/')
  await login(page, backend.token.reviewer)
  const result = await request.get('http://127.0.0.1:18080/api/v1/alerts', {
    headers: { Authorization: `Bearer ${backend.token.peer}` },
  })
  const id = (await result.json()).items[0].alert_id
  await openFirst(page)
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  const peer = await request.post(`http://127.0.0.1:18080/api/v1/alerts/${id}/review`, {
    headers: { Authorization: `Bearer ${backend.token.peer}` },
    data: { expected_revision: 0, decision: 'dismissed', reason_code: 'test_discard' },
  })
  expect(peer.ok()).toBe(true)
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('status')).toContainText('Estado verificado en el backend')
  await expect(page.getByText('Descartada', { exact: true })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Enviar decisión' })).toHaveCount(0)
  await backend.restart()
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await login(page, backend.token.auditor, 'audit')
  const table = page.getByRole('table')
  await expect(table.getByRole('row')).toHaveCount(2)
  await expect(table.getByText('peer', { exact: true })).toBeVisible()
  await expect(table.getByText('Descarte de prueba')).toBeVisible()
})

test('fixture compartido por el adaptador: ingesta, revisión y auditoría tras reinicio', async ({ page, backend, request }) => {
  const vector = new URL('../../docs/decisions/examples/synthetic-adapter-v1.json', import.meta.url)
  const { fixture, expected_event: event } = JSON.parse(readFileSync(vector, 'utf8'))
  const omissions = fixture.records.slice(1).map(({ sequence, status, reason }:
    { sequence: number; status: string; reason: string }) => ({ sequence, result: 'not_sent', status, reason }))
  expect(backend.deliverFixture(fixture, 'reader')).toEqual({
    exitCode: 1,
    results: [{ sequence: 0, result: 'delivery_failed', code: 'http_rejected' }, ...omissions],
  })
  const empty = await request.get('http://127.0.0.1:18080/api/v1/alerts', {
    headers: { Authorization: `Bearer ${backend.token.reader}` },
  })
  expect(empty.status()).toBe(200)
  expect((await empty.json()).items).toEqual([])
  const created = backend.deliverFixture(fixture)
  expect(created).toEqual({
    exitCode: 0,
    results: [{ sequence: 0, result: 'sent', http_status: 201, alert_id: expect.any(String) }, ...omissions],
  })
  const { alert_id } = created.results[0] as { alert_id: string }

  await page.goto('/')
  await login(page, backend.token.reviewer)
  await page.getByRole('button', { name: `Ver detalle de ${event.event_id}` }).click()
  await expect(page.getByText(alert_id, { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('status')).toContainText('Decisión guardada')

  await backend.restart()
  expect(backend.deliverFixture(fixture)).toEqual({
    exitCode: 0,
    results: [{ sequence: 0, result: 'sent', http_status: 200, alert_id }, ...omissions],
  })
  const alerts = await request.get('http://127.0.0.1:18080/api/v1/alerts', {
    headers: { Authorization: `Bearer ${backend.token.reviewer}` },
  })
  expect(alerts.status()).toBe(200)
  expect((await alerts.json()).items).toMatchObject([
    { alert_id, event_id: event.event_id, state: 'confirmed_observation', revision: 1 },
  ])
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await login(page, backend.token.auditor, 'audit')
  const table = page.getByRole('table')
  await expect(table.getByRole('row')).toHaveCount(2)
  const row = table.getByRole('row').filter({ hasText: alert_id })
  await expect(row.getByRole('cell', { name: 'reviewer', exact: true })).toBeVisible()
  await expect(row).toContainText('Revisión 1')
})

test('replay experimental A–D: productor, revisión y reenvío tras reinicio', async ({ page, backend, request }) => {
  const coverage = [{ start_ns: 0, end_ns: 80_000_000 }]
  const readAlerts = async () => {
    const response = await request.get('http://127.0.0.1:18080/api/v1/alerts', {
      headers: { Authorization: `Bearer ${backend.token.reader}` },
    })
    expect(response.status()).toBe(200)
    return (await response.json()).items
  }
  for (const [scenario, reason] of [['B', 'no_candidate'], ['C', 'interrupted_geometry']] as const) {
    expect(backend.replayExperimental(scenario)).toMatchObject({
      exitCode: 0, report: { producer_reason: reason, geometry_coverage: coverage, results: [] },
    })
    expect(backend.sqliteCounts()).toEqual({ events: 0, reviews: 0 })
  }
  await page.goto('/')
  await login(page, backend.token.reviewer)
  await expect(page.getByRole('button', { name: /^Ver detalle/ })).toHaveCount(0)
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()

  const created = backend.replayExperimental('A')
  expect(created).toMatchObject({
    exitCode: 0,
    report: { producer_reason: 'one_candidate', geometry_coverage: coverage,
      results: [{ result: 'sent', http_status: 201 }] },
  })
  const initial = await readAlerts()
  expect(initial).toHaveLength(1)
  const { event_id, alert_id } = initial[0]
  expect(backend.sqliteCounts()).toEqual({ events: 1, reviews: 0 })
  await login(page, backend.token.reviewer)
  await page.getByRole('button', { name: `Ver detalle de ${event_id}` }).click()
  await expect(page.getByText('experimental-replay / 0', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('status')).toContainText('Decisión guardada')

  await backend.restart()
  expect(backend.replayExperimental('A')).toMatchObject({
    exitCode: 0, report: { results: [{ result: 'sent', http_status: 200, alert_id }] },
  })
  expect(await readAlerts()).toMatchObject([
    { event_id, alert_id, state: 'confirmed_observation', revision: 1 },
  ])
  expect(backend.sqliteCounts()).toEqual({ events: 1, reviews: 1 })
  await page.getByRole('button', { name: 'Cerrar sesión' }).click()
  await login(page, backend.token.auditor, 'audit')
  const rows = page.getByRole('table').getByRole('row')
  await expect(rows).toHaveCount(2)
  await expect(rows.filter({ hasText: alert_id })).toContainText('Revisión 1')
})

test('respuesta incierta bloquea reenvíos hasta verificar el detalle', async ({ page, backend }) => {
  await backend.seed(1)
  await page.goto('/')
  await login(page, backend.token.reviewer)
  await openFirst(page)
  await expect(page.getByRole('heading', { name: 'Revisión manual' })).toBeVisible()
  let posts = 0
  await page.route(/\/api\/v1\/alerts\/[a-f0-9]{32}\/review$/, async route => { posts++; await route.abort() })
  await page.route(/\/api\/v1\/alerts\/[a-f0-9]{32}$/, route => route.abort(), { times: 1 })
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('alert')).toContainText('No se enviará otra decisión sin verificar')
  await expect(page.getByRole('button', { name: 'Preparar decisión' })).toBeDisabled()
  await page.getByRole('button', { name: 'Verificar estado actual' }).click()
  await expect(page.getByRole('button', { name: 'Preparar decisión' })).toBeEnabled()
  expect(posts).toBe(1)
})

test('una confirmación de revisión de otro ID se reconcilia sin repetir el POST', async ({ page, backend }) => {
  await backend.seed(1)
  await page.goto('/')
  await login(page, backend.token.reviewer)
  await openFirst(page)
  let posts = 0
  await page.route(/\/api\/v1\/alerts\/[a-f0-9]{32}\/review$/, async route => {
    posts++
    const response = await route.fetch()
    const alert = await response.json()
    await route.fulfill({ response, json: { ...alert, alert_id: '0'.repeat(32) } })
  })
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('status')).toContainText('Estado verificado en el backend')
  await expect(page.getByText('Confirmada', { exact: true })).toBeVisible()
  expect(posts).toBe(1)
})

test('una alerta borrada durante la revisión devuelve a la cola', async ({ page, backend, request }) => {
  await backend.seed(1)
  await page.goto('/')
  await login(page, backend.token.reviewer)
  await openFirst(page)
  await page.getByRole('button', { name: 'Preparar decisión' }).click()
  const rows = await request.get('http://127.0.0.1:18080/api/v1/alerts', {
    headers: { Authorization: `Bearer ${backend.token.reviewer}` },
  })
  const id = (await rows.json()).items[0].alert_id
  const deleted = await request.delete(`http://127.0.0.1:18080/api/v1/alerts/${id}`, {
    headers: { Authorization: `Bearer ${backend.token.eraser}` },
  })
  expect(deleted.ok()).toBe(true)
  await page.getByRole('button', { name: 'Enviar decisión' }).click()
  await expect(page.getByRole('heading', { name: 'Alertas sintéticas' })).toBeVisible()
  await expect(page.getByText('La alerta ya no está disponible. Se actualizó la cola.')).toBeVisible()
  await expect(page.getByText('No hay alertas en esta página.')).toBeVisible()
})

test('teclado, diseño móvil y capturas reales opcionales', async ({ page, backend }) => {
  await backend.seed(6, 'consola-local')
  await page.goto('/')
  await page.getByLabel('Token de desarrollo').fill(backend.token.reviewer)
  await page.keyboard.press('Enter')
  await expect(page.getByRole('heading', { name: 'Panel de control' })).toBeVisible()
  await expect(page.getByRole('table').getByRole('row')).toHaveCount(6)
  const output = process.env.SANVIC_SCREENSHOTS
  if (output) {
    mkdirSync(output, { recursive: true })
    await page.screenshot({ path: join(output, 'dashboard.png'), fullPage: true })
  }
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.getByRole('button', { name: 'Alertas sintéticas', exact: true }).focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('main')).toBeFocused()
  await openFirst(page)
  await page.getByRole('button', { name: 'Preparar decisión' }).focus()
  await page.keyboard.press('Enter')
  await expect(page.getByRole('button', { name: 'Enviar decisión' })).toBeFocused()
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  if (output) await page.screenshot({ path: join(output, 'revision-movil.png'), fullPage: true })
  await page.keyboard.press('Enter')
  await expect(page.getByRole('status')).toContainText('Decisión guardada')
})

test('la cola conserva el filtro al volver y permite revisar sin desplazamiento lateral', async ({ page, backend }) => {
  await backend.seed(3, 'consola-local')
  await page.setViewportSize({ width: 320, height: 720 })
  await page.goto('/')
  await login(page, backend.token.reviewer)
  await expect(page.getByRole('progressbar')).toHaveAttribute('max', '3')
  await page.getByRole('button', { name: 'Ver pendientes' }).click()
  const filter = page.getByRole('combobox', { name: 'Estado' })
  await expect(filter).toHaveValue('pending')
  await expect(page.getByRole('button', { name: /^Ver detalle/ })).toHaveCount(3)
  for (const width of [320, 390, 768, 820, 1024, 1280, 1536]) {
    await page.setViewportSize({ width, height: 840 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    expect(await page.locator('.alert-list').evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await expect(page.getByRole('table').getByRole('row')).toHaveCount(4)
  }
  await openFirst(page)
  await page.getByRole('button', { name: 'Volver a la cola' }).click()
  await expect(filter).toHaveValue('pending')
  await expect(page.getByRole('button', { name: /^Ver detalle/ })).toHaveCount(3)
})
