import { expect, test, type Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { EventEmitter, once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'

test.skip(process.platform === 'win32', 'Studio requiere directorio privado POSIX')

async function studio(page: Page, home: string, generated?: string, prepare = false) {
  const python = process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python')
  const child = spawn(python, ['-m', 'tools.studio', ...(generated ? ['--actions', '--generated', generated] : []),
    ...(prepare ? ['--rehearse-import'] : [])],
    { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
  async function stop() {
    if (child.exitCode === null && child.signalCode === null) {
      const done = once(child, 'exit')
      child.kill('SIGINT')
      await done
    }
  }
  try {
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const access = (await lines.next()).value?.replace('Acceso local: ', '')
    const url = (await lines.next()).value
    if (!access || !url) throw Error('No arrancó Studio')
    await page.goto(url)
    return { stop, enter: () => page.getByLabel(/Arrastra aquí el access.json/).setInputFiles(access) }
  } catch (error) {
    await stop()
    throw error
  }
}

test('recuperar recursos y análisis sin duplicar la demo ni perder el resultado anterior', async ({ page }) => {
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  await page.route('**/api/v1/health', r => r.abort(), { times: 1 })
  const app = await studio(page, home)
  try {
    await page.getByText('Reintentar conexión').click()
    await expect(page.getByText(/Servicio local disponible/)).toBeVisible()
    await page.route('**/studio/models?*', r => r.abort(), { times: 1 })
    await app.enter()
    await expect(page.getByText('Analizar', { exact: true })).toBeDisabled()
    await page.getByText('Reintentar consulta').click()
    const demo = page.getByRole('button', { name: 'Iniciar demo', exact: true })
    let runs = 0
    page.on('request', r => { if (r.url().includes('/studio/Video?')) runs++ })
    await demo.dblclick()
    await expect(page.getByText('PTS 0 ns')).toBeVisible()
    expect(runs).toBe(1)
    await page.route('**/studio/Video?*', r => r.abort(), { times: 1 })
    await demo.click()
    await expect(page.getByRole('alert')).toContainText('No se pudo leer')
    await expect(page.getByRole('heading', { name: /Resultado anterior/ })).toBeVisible()
    await expect(page.getByText('PTS 0 ns')).toBeVisible()
    await demo.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByText(/Historial de esta pestaña · 2\/5/)).toBeVisible()
    expect(runs).toBe(3)
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

test('historial por teclado y diagnóstico del resultado seleccionado', async ({ page, context }) => {
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  const app = await studio(page, home)
  try {
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(page.url()).origin })
    await app.enter()
    await page.getByText('Iniciar demo', { exact: true }).click()
    await expect(page.getByText(/Sin alertas de revisión/)).toBeVisible()
    await page.getByLabel('Perfil de análisis').selectOption('Trayectoria')
    await page.getByText('Analizar', { exact: true }).click()
    await expect(page.getByRole('heading', { name: /Resultado #2 · Trayectoria/ })).toBeFocused()
    await page.getByText('Resultado anterior', { exact: true }).press('Enter')
    await expect(page.getByRole('heading', { name: /Resultado #1 · Video/ })).toBeFocused()
    await page.getByText('Volver al historial').press('Enter')
    await expect(page.getByRole('button', { name: /#1 · Video/, pressed: true })).toBeFocused()
    await page.getByText(/Monitor · Video/).click()
    await page.getByText('Copiar diagnóstico').click()
    await expect(page.getByText('Diagnóstico de #1 copiado.')).toBeVisible()
    const text = await page.evaluate(() => navigator.clipboard.readText())
    expect(text).toContain('#1 · Video')
    expect(text).toContain('PTS 0–1960000000 ns')
    expect(text).not.toMatch(/Trayectoria|#2|access\.json|Bearer|[a-f0-9]{64}|base64|\/Users\//)
    await page.getByText('Resultado siguiente', { exact: true }).press('Enter')
    await expect(page.getByText('Diagnóstico de #1 copiado.')).toHaveCount(0)
    await expect(page.getByRole('button', { name: /#2 · Trayectoria/, pressed: true })).toBeVisible()
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

const generated = process.env.SANVIC_GENERATED_ROOT
test('directo AVI: progreso visible, cambio de vista, cancelación y recarga sin dejar el servicio ocupado', async ({ page }) => {
  test.skip(!generated || process.env.SANVIC_IMPORT_REHEARSAL !== '1', 'Requiere PyAV y el AVI generado')
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  await page.setViewportSize({ width: 390, height: 844 })
  const app = await studio(page, home, generated, true)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  try {
    await app.enter()
    await button('Otros perfiles de demo').click()
    await page.getByLabel('Perfil de análisis').selectOption('AVI')
    await button('Analizar').click()
    await expect(page.getByText(/\/40 cuadros recibidos/)).toBeInViewport()
    await expect(button('Cancelar')).toBeInViewport()
    await button('Panel de control').click()
    await button('Analizar vídeo').click()
    await expect(page.getByRole('progressbar', { name: 'Procesamiento' })).toHaveAttribute('max', '40')
    await button('Cancelar').click()
    await expect(page.getByRole('alert')).toContainText('Lectura cancelada')
    await button('Analizar').click()
    await expect(page.getByText(/\/40 cuadros recibidos/)).toBeVisible()
    await page.reload()
    await app.enter()
    await button('Iniciar demo').click()
    await expect(page.getByText('PTS 9007199254740993 ns')).toBeVisible()
    await expect(page.getByText(/Historial de esta pestaña · 1\/5/)).toBeVisible()
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

test('replay: confirmar desde el cuadro correcto y recuperar la decisión tras recarga y reinicio', async ({ page }) => {
  test.skip(!generated, 'Requiere el replay canónico generado de #288')
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  let app = await studio(page, home, generated)
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const lift = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Levantar' }) })
  const posts: string[] = []
  page.on('request', r => { if (r.method() === 'POST' && r.url().endsWith('/review')) posts.push(r.url()) })
  try {
    await app.enter()
    await button('Iniciar demo').press('Enter')
    await page.getByLabel('Reproductor de análisis').press('ArrowRight')
    await expect(page.getByText('PTS 9007199454740993 ns')).toBeVisible()
    await button('Ver Levantar · cuadro 75').press('Enter')
    await expect(lift.getByText('PTS 9007200254740993 ns')).toBeVisible()
    await expect(lift.locator('.sv-stage img')).toHaveJSProperty('naturalWidth', 128)
    await expect(lift.locator('.sv-stage img')).toBeInViewport({ ratio: .75 })
    await lift.getByText('Ver cierre').click()
    await expect(lift.getByText('PTS 9007200854740993 ns')).toBeVisible()
    await lift.getByText('Ir a la confirmación').click()
    await lift.getByText('Ir a revisión').press('Enter')
    await page.keyboard.press('Tab')
    await expect(lift.getByRole('combobox', { name: 'Decisión' })).toBeFocused()
    await button('Preparar decisión').focus()
    await page.keyboard.down('Enter')
    await expect(button('Enviar decisión')).toBeFocused()
    await page.keyboard.down('Enter')
    await page.keyboard.up('Enter')
    await button('Cancelar').press('Enter')
    await expect(button('Preparar decisión')).toBeFocused()
    expect(posts).toHaveLength(0)
    await page.keyboard.press('Enter')
    await button('Enviar decisión').press('Enter')
    await expect(lift.getByText('Decisión guardada en el backend.')).toBeVisible()
    await expect(lift.getByText('Confirmada', { exact: true })).toBeVisible()
    const id = await lift.locator('dt:has-text("ID de alerta") + dd').textContent()
    expect(posts).toHaveLength(1)
    expect(posts[0]).toContain(`/${id}/review`)
    await button('Volver al replay').press('Enter')
    await expect(page.getByRole('heading', { name: /Resultado #1 · DINO/ })).toBeFocused()
    await expect(page.getByText('PTS 9007199454740993 ns')).toBeVisible()
    for (const restart of [false, true]) {
      if (restart) {
        await app.stop()
        app = await studio(page, home, generated)
      } else await page.reload()
      await app.enter()
      await expect(page.getByText(/Historial de esta pestaña · 0\/5/)).toBeVisible()
      await button('Historial de acciones y revisiones').click()
      await page.getByLabel('Tipo de acción').selectOption('lift')
      await page.getByLabel('Estado', { exact: true }).selectOption('pending_review')
      await expect(page.getByText(/Ninguna acción coincide/)).toBeVisible()
      await page.getByLabel('Estado', { exact: true }).selectOption('confirmed_observation')
      await expect(page.getByText(/Con filtros · 1 acción · 0 pendientes · 1 confirmada/)).toBeVisible()
      await expect(lift.locator('dt:has-text("ID de alerta") + dd')).toHaveText(id!)
      await lift.getByText('Ver acontecimiento').click()
      await expect(lift.getByText('PTS 9007200254740993 ns')).toBeVisible()
      await expect(button('Preparar decisión')).toHaveCount(0)
      await button('Volver a la lista').press('Enter')
      await expect(lift.getByText('Ver acontecimiento')).toBeFocused()
      await expect(page.getByRole('article')).toHaveCount(1)
      await button('Limpiar filtros').click()
      await expect(page.getByRole('article')).toHaveCount(2)
    }
    expect(posts).toHaveLength(1)
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

test('evidencia: reabrir sin heredar revisión, descartar lecturas tardías y retirar la selección ausente', async ({ page }) => {
  test.skip(!generated, 'Requiere el replay canónico generado de #288')
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  const app = await studio(page, home, generated)
  const video = page.locator('.sv-stage img')
  const review = page.getByText('Preparar decisión')
  try {
    await app.enter()
    await page.getByText('Historial de acciones y revisiones').click()
    const first = page.getByRole('article').first()
    await first.getByText('Ver acontecimiento').click()
    await expect(review).toBeVisible()
    await first.getByText('Cerrar vídeo').click()
    await page.route('**/studio/event-*', route => route.fulfill({ status: 404 }), { times: 1 })
    await first.getByText('Ver acontecimiento').click()
    await expect(page.getByRole('alert')).toContainText('caducado')
    await expect(review).toHaveCount(0)
    await expect(video).toHaveCount(0)
    const delay = new EventEmitter()
    const pending = once(delay, 'pending')
    const returned = once(delay, 'returned')
    await page.route('**/studio/event-*', async route => {
      const response = await route.fetch()
      delay.emit('pending')
      await once(delay, 'release')
      await route.fulfill({ response })
      delay.emit('returned')
    }, { times: 1 })
    await page.getByText('Reintentar evidencia').click()
    await pending
    await expect(page.getByText('Recuperando cuadros…')).toBeVisible()
    await expect(review).toHaveCount(0)
    await page.getByText('Acción siguiente').click()
    await expect(page.getByText('PTS 9007200254740993 ns')).toBeVisible()
    delay.emit('release')
    await returned
    await expect(video).toHaveCount(1)
    await expect(video).toHaveAttribute('alt', 'Fotograma generado 75')
    await expect(page.getByRole('article').last().getByText('Preparar decisión')).toBeVisible()
    for (const width of [1280, 390]) {
      await page.setViewportSize({ width, height: 800 })
      await expect(page.getByText('Ir a revisión')).toBeVisible()
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    }
    await page.route('**/api/v1/action-alerts?*', async route => {
      const response = await route.fetch()
      const data = await response.json()
      const [a, b] = data.items
      const previous = a.admitted_at_ns
      a.admitted_at_ns = b.admitted_at_ns
      b.admitted_at_ns = previous
      await route.fulfill({ response, json: data })
    }, { times: 1 })
    await page.getByText('Actualizar', { exact: true }).click()
    await expect(first.getByText('PTS 9007200254740993 ns')).toBeVisible()
    await expect(first.getByText('Acción anterior')).toBeDisabled()
    await page.route('**/api/v1/action-alerts?*', async route => {
      const response = await route.fetch()
      const data = await response.json()
      data.items = data.items.filter((item: { event: { action: string } }) => item.event.action !== 'lift')
      await route.fulfill({ response, json: data })
    }, { times: 1 })
    await page.getByText('Actualizar', { exact: true }).click()
    await expect(page.getByText(/ya no está en este lote/)).toBeVisible()
    await expect(video).toHaveCount(0)
    await expect(review).toHaveCount(0)
    await expect(page.getByText(/Total · 1 acción/)).toBeVisible()
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})
