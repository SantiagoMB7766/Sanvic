import { expect, test, type Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'

test.skip(process.platform === 'win32', 'Studio requiere directorio privado POSIX')

async function studio(page: Page, home: string, generated?: string) {
  const python = process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python')
  const child = spawn(python, ['-m', 'tools.studio', ...(generated ? ['--actions', '--generated', generated] : [])],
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
