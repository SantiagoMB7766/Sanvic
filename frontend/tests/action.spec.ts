import { expect, test } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'

test('acción r1: consola, reinicio y reenvío sobre la misma base', async ({ page }) => {
  const state = mkdtempSync(join(tmpdir(), 'sanvic-action-'))
  const python = process.env.SANVIC_PYTHON ?? resolve('..', '.venv', 'bin', 'python')
  let id = ''
  try {
    for (const status of [201, 200]) {
      const child = spawn(python, ['-m', 'tools.action_demo', '--state', state], {
        cwd: new URL('../..', import.meta.url), stdio: ['ignore', 'pipe', 'inherit'],
      })
      try {
        let url = '', access = '', observed = false
        const lines = createInterface({ input: child.stdout })
        for await (const line of lines) {
          if (line.startsWith('{')) {
            const evidence = JSON.parse(line)
            expect(evidence.synthetic).toMatchObject([{ http: status }, { abstention: 'cut', end_ns: null }])
            observed = true
          }
          if (line.startsWith('Acceso local: ')) access = line.slice('Acceso local: '.length)
          if (line.startsWith('http://')) { url = line; break }
        }
        expect(observed).toBe(true)
        expect(url).toBeTruthy()
        await expect.poll(async () => fetch(url).then(r => r.ok).catch(() => false)).toBe(true)
        const tokens = JSON.parse(readFileSync(access, 'utf8'))
        await page.goto(url)
        await page.getByLabel('Área de trabajo').selectOption('reviewer')
        await page.getByLabel('Token de desarrollo').fill(tokens.reviewer)
        await page.getByRole('button', { name: 'Acceder' }).click()
        await page.getByRole('button', { name: 'Acciones observables' }).click()
        await expect(page.getByRole('article')).toHaveCount(1)
        await expect(page.getByRole('heading', { name: 'Levantar' })).toBeVisible()
        await expect(page.getByText('[9007199254740993, 9007199454740993)')).toBeVisible()
        const alertId = page.locator('dt:has-text("ID de alerta") + dd')
        if (status === 201) {
          id = await alertId.innerText()
          await page.getByRole('button', { name: 'Preparar decisión' }).click()
          await page.getByRole('button', { name: 'Enviar decisión' }).click()
        }
        await expect(page.getByText('1 · Ejemplo visible')).toBeVisible()
        await expect(alertId).toHaveText(id)
        const audit = await fetch(new URL('/api/v1/audit', url), {
          headers: { Authorization: `Bearer ${tokens.audit}` },
        })
        expect((await audit.json()).items).toMatchObject([{ alert_id: id }])
      } finally {
        if (child.exitCode === null && child.signalCode === null) {
          const stopped = once(child, 'exit')
          child.kill()
          await stopped
        }
      }
    }
  } finally { rmSync(state, { recursive: true, force: true }) }
})
