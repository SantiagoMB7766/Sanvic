import type { Page } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { resolve } from 'node:path'
import { createInterface } from 'node:readline'

export async function studio(page: Page, home: string, generated?: string, prepare = false) {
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
    return { stop, enter: (target = page) => target.getByLabel(/Arrastra aquí el access.json/).setInputFiles(access) }
  } catch (error) {
    await stop()
    throw error
  }
}
