import { expect, test } from '@playwright/test'
import { execFileSync, spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { DatabaseSync } from 'node:sqlite'

const root = process.env.SANVIC_STUDIO_ONE
const python = process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python')
const cwd = resolve('..')

// Decode the pinned AVI independently of Studio's replay and thumbnail endpoints.
function confirmation(clip: string) {
  return execFileSync(python, ['-c', `
from hashlib import sha256
from pathlib import Path
import sys
from tools.studio_engine import original

frames = list(original(Path(sys.argv[1]), speed=4))[1:]
frame, = (f for f in frames if f["pts"] == "1000000000")
print(sha256(frame["jpeg"].encode()).hexdigest())
`, clip], { cwd, encoding: 'utf8', timeout: 15000 }).trim()
}

function stored(home: string) {
  const db = new DatabaseSync(join(home, '.sanvic-studio/actions.db'), { readOnly: true })
  try {
    return db.prepare(`
      SELECT e.event_id, e.alert_id, e.admitted_at_ns || '' AS admitted,
             json_extract(e.event_json, '$.confirmation_ns') AS pts,
             r.seq, r.decision, r.reviewed_at_ns || '' AS reviewed
      FROM events e LEFT JOIN reviews r ON e.seq = r.event_seq
      WHERE json_extract(e.event_json, '$.action') = 'lift'
    `).all()
  } finally { db.close() }
}

test('c3: mismo cuadro que el AVI y una sola revisión al reenviar tras reinicio', async ({ page }) => {
  test.skip(!root || process.platform === 'win32', 'Requiere #288 generado, POSIX y PyAV')
  const expected = confirmation(root!)
  const home = mkdtempSync(join(tmpdir(), 'studio-one-'))
  const lift = page.getByRole('article').filter({ has: page.getByRole('heading', { name: 'Levantar' }) })
  let saved: ReturnType<typeof stored> | undefined
  try {
    for (const first of [true, false]) {
      const child = spawn(python, ['-m', 'tools.studio', '--actions', '--generated', root!],
        { cwd, env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
      try {
        const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
        const access = (await lines.next()).value?.replace('Acceso local: ', '')
        const url = (await lines.next()).value
        if (!access || !url) throw Error('No arrancó Studio')
        await page.goto(url)
        await page.locator('input[accept=".json"]').setInputFiles(access)
        await page.getByRole('button', { name: 'Acciones observables' }).click()
        await expect(lift).toHaveCount(1)
        await expect(lift.getByText('Preparar decisión')).toHaveCount(0)
        await lift.getByText('Ver acontecimiento').click()
        await expect(lift.getByText('PTS 9007200254740993 ns')).toBeVisible()
        const image = lift.locator('.sv-stage img')
        await expect(image).toHaveAttribute('alt', 'Fotograma generado 75')
        await expect(image).toHaveJSProperty('naturalWidth', 128)
        const jpeg = await image.evaluate(img => (img as HTMLImageElement).src.split(',')[1])
        expect(createHash('sha256').update(jpeg).digest('hex')).toBe(expected)
        if (first) {
          await lift.getByText('Preparar decisión').click()
          await lift.getByText('Enviar decisión').click()
        }
        await lift.getByText('Metadatos técnicos').click()
        await expect(lift.getByText('1 · Ejemplo visible')).toBeVisible()
        const rows = stored(home)
        expect(rows).toMatchObject([{ pts: '9007200254740993', decision: 'confirmed_observation' }])
        await expect(lift.locator('dt:has-text("ID de alerta") + dd')).toHaveText(String(rows[0].alert_id))
        if (first) saved = rows
        else expect(rows).toEqual(saved)
      } finally {
        if (child.exitCode === null && child.signalCode === null) {
          const stopped = once(child, 'exit')
          child.kill('SIGINT')
          await stopped
        }
      }
    }
  } finally { rmSync(home, { recursive: true, force: true }) }
})
