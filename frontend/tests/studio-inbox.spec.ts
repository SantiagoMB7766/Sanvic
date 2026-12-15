import { expect, test, type Page } from '@playwright/test'
import { mkdtempSync, rmSync } from 'node:fs'
import { once, EventEmitter } from 'node:events'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { studio } from './studio-process'

const generated = process.env.SANVIC_GENERATED_ROOT
test.skip(process.platform === 'win32' || !generated, 'Studio POSIX con el ejemplo generado #288')

test('recarga después de aceptar el POST, antes de recibir respuesta', async ({ page, context }) => {
  const home = mkdtempSync(join(tmpdir(), 'demo-'))
  const app = await studio(page, home, generated)
  const gate = new EventEmitter()
  let posts = 0
  try {
    await context.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(page.url()).origin })
    await app.enter()
    await page.route('**/studio/DINO?*', route => route.abort(), { times: 1 })
    await page.getByText('Iniciar demo', { exact: true }).click()
    await page.getByText('Copiar incidencia').click()
    await expect(page.getByText('Incidencia copiada.')).toBeVisible()
    expect(await page.evaluate(() => navigator.clipboard.readText())).toBe(
      'Sanvic Studio · demo generada · DINO · solicitud · error · 0 cuadros recibidos')
    await page.getByText('Historial de acciones y revisiones').click()
    const lift = page.getByRole('article').filter({ hasText: 'Levantar' })
    await lift.getByText('Ver acontecimiento').click()
    const accepted = once(gate, 'accepted')
    await page.route('**/review', async route => {
      posts++
      const response = await route.fetch()
      gate.emit('accepted', response.ok())
      await once(gate, 'release')
      await route.fulfill({ response })
    })
    await page.getByText('Preparar decisión').click()
    await page.getByText('Enviar decisión').click()
    expect(await accepted).toEqual([true])
    await expect(page.getByText('Esperando confirmación del servicio…')).toBeVisible()
    await page.reload()
    gate.emit('release')
    await app.enter()
    await page.getByText('Historial de acciones y revisiones').click()
    await expect(lift.getByText('Confirmada', { exact: true })).toBeVisible()
    await expect(lift.locator('dt:has-text("Revisión") + dd')).toHaveText(/^1 ·/)
    expect(posts).toBe(1)
  } finally { gate.emit('release'); await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

test('borrador por acción, reintento explícito y conflicto entre dos ventanas', async ({ page, context }) => {
  const home = mkdtempSync(join(tmpdir(), 'Revisión ñ '))
  const app = await studio(page, home, generated)
  const button = (p: Page, name: string) => p.getByRole('button', { name, exact: true })
  async function open(p: Page) {
    await app.enter(p)
    await button(p, 'Historial de acciones y revisiones').click()
    await button(p, 'Solo pendientes').click()
    await p.getByLabel('Orden de alta del lote').selectOption('asc')
    await p.getByText('Ver acontecimiento').first().press('Enter')
    await expect(p.getByText('PTS 9007200254740993 ns')).toBeVisible()
  }
  try {
    await page.setViewportSize({ width: 390, height: 844 })
    await open(page)
    const decision = page.getByRole('combobox', { name: 'Decisión', exact: true })
    await decision.selectOption('dismissed')
    await page.getByLabel('Motivo').selectOption('test_discard')
    await button(page, 'Preparar decisión').click()
    await button(page, 'Acción siguiente').press('Enter')
    await expect(decision).toHaveValue('confirmed_observation')
    await button(page, 'Acción anterior').press('Enter')
    await button(page, 'Volver a la lista').press('Enter')
    await expect(page.getByText('Ver acontecimiento').first()).toBeFocused()
    await page.keyboard.press('Enter')
    await expect(page.getByLabel('Motivo')).toHaveValue('test_discard')
    await expect(button(page, 'Enviar decisión')).toHaveCount(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
    const other = await context.newPage()
    await other.goto(page.url())
    await open(other)
    let posts = 0
    page.on('request', r => { if (r.url().endsWith('/review')) posts++ })
    await page.route('**/review', r => r.abort(), { times: 1 })
    await button(page, 'Preparar decisión').click()
    await button(page, 'Enviar decisión').dblclick()
    await expect(page.getByText(/Sigue pendiente/)).toBeVisible()
    await expect(page.getByLabel('Motivo')).toHaveValue('test_discard')
    expect(posts).toBe(1)
    await page.route('**/review', async r => { await r.fetch(); await r.abort() }, { times: 1 })
    await button(page, 'Preparar decisión').click()
    await button(page, 'Enviar decisión').click()
    await expect(page.getByText(/Estado verificado en el backend/)).toBeVisible()
    expect(posts).toBe(2)
    await button(other, 'Preparar decisión').click()
    await button(other, 'Enviar decisión').click()
    await expect(other.getByText(/registra otra decisión/)).toBeVisible()
    await button(other, 'Solo pendientes').click()
    await expect(other.getByText(/Decisión humana: Descarte de prueba/)).toBeVisible()
    await expect(other.getByLabel('Orden de alta del lote')).toHaveValue('asc')
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})
