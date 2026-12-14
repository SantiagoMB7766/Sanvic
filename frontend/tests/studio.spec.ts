import { expect, test } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'

test('estudio local: reproducción, límites, teclado e historial sin pesos', async ({ page }) => {
  test.skip(process.platform === 'win32', 'Launcher requires POSIX private directory')
  const home = mkdtempSync(join(tmpdir(), 'studio-'))
  const child = spawn(process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python'), ['-m', 'tools.studio'],
    { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
  try {
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const access = (await lines.next()).value?.replace('Acceso local: ', '')
    const url = (await lines.next()).value
    if (!access || !url) throw new Error('No arrancó Studio')
    await page.goto(url)
    await page.getByLabel('Token de desarrollo').fill(JSON.parse(readFileSync(access, 'utf8')).reviewer)
    await page.getByRole('button', { name: 'Acceder' }).click()
    await expect(page.getByText('Listo para analizar.')).toBeVisible()
    await page.getByLabel('Perfil de análisis').selectOption('Video')
    await page.getByRole('button', { name: 'Analizar', exact: true }).click()
    await expect(page.getByText('PTS 0 ns')).toBeVisible()
    await page.getByLabel('Reproductor de análisis').focus()
    await page.keyboard.press('ArrowLeft')
    await page.keyboard.press('ArrowRight')
    await expect(page.getByText('PTS 40000000 ns')).toBeVisible()
    await page.getByLabel('Velocidad').selectOption('2')
    await page.getByRole('button', { name: 'Reproducir' }).click()
    await expect(page.getByText('PTS 1960000000 ns')).toBeVisible()
    await page.getByRole('button', { name: 'Panel de control' }).click()
    await page.getByRole('button', { name: 'Analizar vídeo' }).click()
    await expect(page.getByText('Historial de esta pestaña · 1/5')).toBeVisible()
    for (let i = 0; i < 5; i++) {
      await page.getByRole('button', { name: 'Analizar', exact: true }).click()
      await expect(page.getByText('Análisis completado.')).toBeVisible()
    }
    await page.getByText('Historial de esta pestaña · 5/5').click()
    await expect(page.getByText('Anterior · solo tiempos, sin cuadros')).toBeVisible()
    await page.getByRole('button', { name: 'Vaciar historial de esta pestaña' }).click()
    await expect(page.getByText('Sin resultados en esta sesión')).toBeVisible()
    await page.route('**/studio/Video?*', route => route.abort('aborted'))
    const request = page.waitForRequest('**/studio/Video?*')
    await page.getByRole('button', { name: 'Analizar', exact: true }).click()
    await request
    await expect(page.getByText('Historial de esta pestaña · 0/5')).toBeVisible()
    await page.getByRole('button', { name: 'Cerrar sesión' }).click()
    await expect(page.getByLabel('Token de desarrollo')).toBeVisible()
    await page.unroute('**/studio/Video?*')
    await page.getByLabel('Token de desarrollo').fill(JSON.parse(readFileSync(access, 'utf8')).reviewer)
    await page.getByRole('button', { name: 'Acceder' }).click()
    await expect(page.getByText('Listo para analizar.')).toBeVisible()
    await expect(page.getByText('Historial de esta pestaña · 0/5')).toBeVisible()
  } finally {
    if (child.exitCode === null && child.signalCode === null) {
      const done = once(child, 'exit')
      child.kill('SIGINT')
      await done
    }
    rmSync(home, { recursive: true, force: true })
  }
})
