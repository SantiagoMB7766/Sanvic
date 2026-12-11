import { execFileSync, spawn, spawnSync } from 'node:child_process'
import type { ChildProcess } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'
import { setTimeout as delay } from 'node:timers/promises'
import { test as base } from '@playwright/test'

const python = process.env.SANVIC_PYTHON ?? resolve('..', '.venv', 'bin', 'python')
const repo = new URL('../..', import.meta.url)
const origin = 'http://127.0.0.1:18080/api/v1'

export const test = base.extend<{
  backend: {
    token: Record<'writer' | 'reader' | 'reviewer' | 'auditor' | 'peer' | 'eraser', string>
    seed: (count: number, scenario?: string) => Promise<void>
    deliverFixture: (fixture: unknown, role?: 'writer' | 'reader') => { exitCode: number | null; results: unknown[] }
    replayExperimental: (scenario: 'A' | 'B' | 'C') => { exitCode: number | null; report: unknown }
    sqliteCounts: () => { events: number; reviews: number }
    restart: () => Promise<void>
  }
}>({
  backend: async ({}, use) => {
    const root = mkdtempSync(join(tmpdir(), 'sanvic-ui-'))
    const credentials = join(root, 'credentials.json')
    const db = join(root, 'test.db')
    const options = { cwd: repo, encoding: 'utf8' as const }
    let child: ChildProcess | undefined

    async function stop() {
      if (!child || child.exitCode !== null || child.signalCode !== null) return
      const done = once(child, 'exit')
      child.kill('SIGTERM')
      await done
    }

    async function start() {
      child = spawn(python, ['-m', 'sanvic.backend', 'serve', '--db', db,
        '--credentials', credentials, '--port', '18080'], { cwd: repo, stdio: 'ignore' })
      let failed = false
      child.once('error', () => { failed = true })
      for (let attempt = 0; attempt < 120; attempt++) {
        if (failed || child.exitCode !== null) break
        const result = await fetch(`${origin}/health`, { signal: AbortSignal.timeout(300) }).catch(() => undefined)
        if (result?.ok && (await result.json()).status === 'ok') return
        await delay(50)
      }
      throw new Error('No arrancó el backend de pruebas en loopback')
    }

    try {
      const token = JSON.parse(execFileSync(python, ['-m', 'sanvic.backend', 'provision', '--credentials', credentials,
        '--identity', 'writer:ingest', '--identity', 'reader:reader', '--identity', 'reviewer:reviewer',
        '--identity', 'peer:reviewer', '--identity', 'auditor:admin', '--identity', 'eraser:eraser'], options))
      await start()
      await use({
        token,
        async seed(count, scenario = 'validation') {
          const events = execFileSync(python, ['-c',
            'import sys; from sanvic.synthetic_alerts import synthetic_events; ' +
            'print(*(event.decode() for event in synthetic_events(int(sys.argv[1]), scenario_id=sys.argv[2], uncertain_every=2)), sep="\\n")',
            String(count), scenario], options).trim().split('\n')
          for (const body of events) {
            const result = await fetch(`${origin}/events`, { method: 'POST', body,
              headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token.writer}` } })
            if (result.status !== 201) throw new Error(`Error de fixture sintético: HTTP ${result.status}`)
          }
        },
        deliverFixture(fixture, role = 'writer') {
          const run = spawnSync(python, ['-m', 'sanvic.synthetic_adapter', '--port', '18080', '-'], {
            ...options, input: JSON.stringify(fixture), timeout: 10_000,
            env: { ...process.env, SANVIC_INGEST_TOKEN: token[role] },
          })
          if (run.error) throw new Error('No terminó la CLI del adaptador sintético')
          return { exitCode: run.status, results: JSON.parse(run.stdout).results }
        },
        replayExperimental(scenario) {
          const run = spawnSync(python, ['-m', 'tools.experimental_event_demo', scenario, '--port', '18080'], {
            ...options, timeout: 10_000,
            env: { ...process.env, SANVIC_INGEST_TOKEN: token.writer },
          })
          if (run.error || !run.stdout) throw new Error('No terminó el replay experimental')
          return { exitCode: run.status, report: JSON.parse(run.stdout) }
        },
        sqliteCounts() {
          return JSON.parse(execFileSync(python, ['-c', [
            'import json, sqlite3, sys',
            'from pathlib import Path',
            'with sqlite3.connect(Path(sys.argv[1]).as_uri() + "?mode=ro", uri=True) as db:',
            '    events = db.execute("SELECT COUNT(*) FROM events").fetchone()[0]',
            '    reviews = db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]',
            'print(json.dumps(dict(events=events, reviews=reviews)))',
          ].join('\n'), db], options))
        },
        async restart() { await stop(); await start() },
      })
    } finally {
      await stop()
      rmSync(root, { recursive: true, force: true })
    }
  },
})
