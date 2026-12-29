import { expect, test } from '@playwright/test'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { studio } from './studio-process'

test.skip(process.platform === 'win32', 'Studio requiere directorio privado POSIX')

test('observaciones paginadas y retirada del permiso durante la lectura', async ({ page }) => {
  const home = mkdtempSync(join(tmpdir(), 'visual-'))
  const app = await studio(page, home)
  try {
    let allowed = true
    let cancelled = 0
    page.on('request', r => { if (r.url().includes('/studio/cancel')) cancelled++ })
    await page.route('**/studio/models?*', route => route.fulfill({ json: { profiles: {}, visualReview: true } }))
    await page.route('**/studio/visual-live?*', route => route.fulfill({ json: { active: allowed } }))
    await page.route('**/studio/visual-page-*', route => {
      const start = route.request().url().includes('page-1?') ? 32 : 0
      const frames = Array.from({ length: start ? 1 : 32 }, (_, i) => ({
        index: start+i, pts: String(i), ns: '9007199254740993',
        detector_status: start ? 'omitted' : 'empty', bottle_proposals: [],
        baseline: { segment: null }, hybrid: { segment: null },
      }))
      return route.fulfill({ json: { kind: 'visual-review-page/candidate-r1', physical: 'abstain',
        total_frames: 33, grid: { width: 300, height: 200 }, start, frames } })
    })
    await app.enter()
    const open = page.getByText('Revisar observaciones verificadas')
    await open.click()
    await expect(page.getByText('Cuadro 1 de 33')).toBeVisible()
    const grid = page.getByRole('img', { name: /Propuestas de botella/ })
    expect(await grid.evaluate(el => el.getBoundingClientRect().width)).toBeGreaterThan(150)
    await page.getByRole('slider', { name: /Cuadro en esta página/ }).press('End')
    await expect(page.getByText('Cuadro 32 de 33')).toBeVisible()
    await page.getByRole('button', { name: 'Página siguiente' }).click()
    await expect(page.getByText('Cuadro 33 de 33')).toBeVisible()
    await expect(page.getByText(/Sin llamada al detector/)).toContainText('9007199254740993')
    allowed = false
    await expect(page.getByText(/Vista retirada/)).toBeVisible({ timeout: 7000 })
    await expect(page.getByText(/9007199254740993/)).toHaveCount(0)
    expect(cancelled).toBe(0)
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})
