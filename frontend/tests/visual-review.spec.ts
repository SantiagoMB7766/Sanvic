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
        index: start+i, pts: String(start+i), ns: String(9007199254740961n + BigInt(start+i)),
        detector_status: start ? 'omitted' : 'empty', bottle_proposals: [],
        baseline: { segment: null, nominal_interval_mm: null },
        hybrid: !start && i >= 2 && i <= 4 ? { segment: 1, nominal_interval_mm: [i, i+1] }
          : { segment: null, nominal_interval_mm: null },
      }))
      const decision = { reason: 'discontinuous_clip', observed: 0, samples: 33, ambiguous: 0, covered_ns: '0', span_ns: '32' }
      return route.fulfill({ json: { kind: 'visual-review-page/candidate-r1', physical: 'abstain',
        decisions: { baseline: decision, hybrid: { ...decision, observed: 3, covered_ns: '2' } },
        hybrid_support: start ? [] : [{ first: 2, last: 4, closed_at: 5, segment: 1, reason: 'lost' }],
        total_frames: 33, grid: { width: 300, height: 200 }, start, frames } })
    })
    await app.enter()
    const open = page.getByText('Revisar observaciones verificadas')
    await open.click()
    await expect(page.getByText('Cuadro 1 de 33')).toBeVisible()
    const grid = page.getByRole('img', { name: /Propuestas de botella/ })
    expect(await grid.evaluate(el => el.getBoundingClientRect().width)).toBeGreaterThan(150)
    await page.getByRole('button', { name: 'Hito siguiente' }).click()
    await expect(page.getByText('Cuadro 3 de 33')).toBeVisible()
    await expect(page.getByText(/Tramo 3–5/)).toContainText('pérdida de seguimiento en el cuadro 6')
    await page.setViewportSize({ width: 390, height: 844 })
    const trace = page.getByRole('region', { name: 'Trayectoria híbrida' })
    await trace.getByText(/Balance visual/).click()
    await expect(trace.getByText(/3\/33 observados/)).toBeVisible()
    expect(await trace.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    await page.getByRole('button', { name: 'Hito siguiente' }).click()
    await expect(page.getByText('Cuadro 5 de 33')).toBeVisible()
    await page.getByRole('slider', { name: /Cuadro en esta página/ }).press('End')
    await expect(page.getByText('Cuadro 32 de 33')).toBeVisible()
    await page.getByRole('button', { name: 'Página siguiente' }).click()
    await expect(page.getByText('Cuadro 33 de 33')).toBeVisible()
    await expect(page.getByText(/Sin llamada al detector/)).toContainText('9007199254740993')
    await expect(page.getByText(/Tramo 3–5/)).toHaveCount(0)
    await expect(trace.getByText('Sin seguimiento híbrido')).toBeVisible()
    allowed = false
    await expect(page.getByText(/Vista retirada/)).toBeVisible({ timeout: 7000 })
    await expect(page.getByText(/9007199254740993/)).toHaveCount(0)
    await expect(trace).toHaveCount(0)
    expect(cancelled).toBe(0)
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})

test('contacto experimental solo en el cuadro de confirmación y retirada conjunta', async ({ page }) => {
  const home = mkdtempSync(join(tmpdir(), 'contact-'))
  const app = await studio(page, home)
  try {
    let allowed = true
    const frames = Array.from({ length: 6 }, (_, index) => ({
      index, pts: String(index * 24), ns: String(index * 40000000),
      detector_status: 'bottle_proposed', bottle_proposals: [{ box_xyxy: [5, 6, 40, 50], score: 0.9 }],
      baseline: { segment: null, nominal_interval_mm: null },
      hybrid: { segment: 1, nominal_interval_mm: [2, 4] },
      contact_lab: {
        first: index < 2 ? 0 : 2, last: index < 2 ? 1 : 5, cut: null,
        state: index < 2 ? 'contact' : 'airborne', reason: index < 2 ? 'supported' : 'separated',
        candidate: index === 3 ? { action: 'lift', old: 1, new: 2, confirmed: 3 } : undefined,
      },
    }))
    const decision = { reason: 'constant_definite_side', observed: 6, samples: 6, ambiguous: 0,
      covered_ns: '200000000', span_ns: '200000000' }
    await page.route('**/studio/models?*', r => r.fulfill({ json: { profiles: {}, visualReview: true } }))
    await page.route('**/studio/visual-live?*', r => r.fulfill({ json: { active: allowed } }))
    await page.route('**/studio/visual-page-*', r => r.fulfill({ json: {
      kind: 'visual-review-page/candidate-r1', physical: 'abstain', total_frames: 6,
      start: 0, grid: { width: 300, height: 200 }, frames,
      hybrid_support: [{ first: 0, last: 5, closed_at: null, segment: 1, reason: 'eof' }],
      decisions: { baseline: { ...decision, observed: 0, covered_ns: '0', reason: 'discontinuous_clip' }, hybrid: decision },
    } }))
    await app.enter()
    await page.getByText('Revisar observaciones verificadas').click()
    await page.setViewportSize({ width: 375, height: 812 })
    const panel = page.getByRole('region', { name: 'Hipótesis de contacto' })
    await expect(panel).toContainText('Compatible con apoyo')
    const next = page.getByRole('button', { name: 'Hito siguiente' })
    await next.click()
    await expect(panel).toContainText('Compatible con separación')
    await expect(panel).not.toContainText('Posible levantamiento')
    await next.click()
    await expect(panel).toContainText('Posible levantamiento entre los cuadros 2 y 3')
    await expect(panel).toContainText('Candidato disponible en el cuadro 4')
    expect(await panel.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true)
    allowed = false
    await expect(page.getByText(/Vista retirada/)).toBeVisible({ timeout: 7000 })
    await expect(panel).toHaveCount(0)
    await expect(page.getByText(/Posible levantamiento/)).toHaveCount(0)
  } finally { await app.stop(); rmSync(home, { recursive: true, force: true }) }
})
