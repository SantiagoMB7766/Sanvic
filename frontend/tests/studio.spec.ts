import { expect, test } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { mkdtempSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { createInterface } from 'node:readline'

test('laboratorio de trabajos · pausa, reinicio, revisión y retirada generada', async ({ page }) => {
  const { SANVIC_DRAWING_ADAPTER, SANVIC_GENERATED_ROOT, SANVIC_NEURAL_PYTHON, SANVIC_DINO_WEIGHTS } = process.env
  test.skip(process.env.SANVIC_LAB_JOBS !== '1', 'Requiere paquete V4 local verificado')
  test.setTimeout(150000)
  const home = mkdtempSync(join(tmpdir(), 'studio-jobs-'))
  const panel = page.getByRole('region', { name: 'Trabajos locales' })
  const progressive = process.env.SANVIC_LAB_PROGRESSIVE === '1'
  const start = () => spawn(process.env.SANVIC_PYTHON!, ['-m', 'tools.studio', '--lab-generated-jobs',
    ...(progressive ? ['--lab-progressive'] : []),
    '--actions', '--generated', SANVIC_GENERATED_ROOT!, '--dino', SANVIC_NEURAL_PYTHON!,
    SANVIC_DINO_WEIGHTS!, '--generated-v4-worker', SANVIC_DRAWING_ADAPTER!],
  { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
  let child = start()
  let credentials = ''
  async function stop() {
    if (child.exitCode !== null || child.signalCode !== null) return
    const done = once(child, 'exit')
    child.kill('SIGINT')
    await done
  }
  async function open() {
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const access = (await lines.next()).value?.replace('Acceso local: ', '')
    const url = (await lines.next()).value
    if (!access || !url) throw Error('No arrancó Studio')
    credentials = access
    await page.goto(url)
    await page.locator('input[accept=".json"]').setInputFiles(access)
    await expect(panel).toBeVisible()
  }
  try {
    await open()
    await panel.getByLabel(/Autorizo iniciar/).check()
    await panel.getByText('Iniciar trabajo', { exact: true }).click()
    await expect(panel.getByText('Analizando · 600 cuadros')).toBeVisible({ timeout: 30000 })
    if (progressive) {
      await expect(panel.getByRole('region', { name: 'Entrada progresiva' })).toBeVisible()
      await expect(panel.getByRole('progressbar')).toHaveAttribute('value', '0')
    }
    await panel.getByText('Pausar al final del segmento').click()
    await expect(panel.getByText('En pausa', { exact: true }).filter({ visible: true })).toBeVisible({ timeout: 40000 })
    await expect(panel.getByRole('progressbar')).toHaveAttribute('value', '256')
    if (progressive) {
      await expect(panel.locator('.sv-live img')).toHaveJSProperty('naturalWidth', 180)
      await expect(panel.locator('.sv-confirmation rect')).toBeVisible()
      await expect(panel.getByRole('region', { name: 'Entrada progresiva' })).toHaveCount(0)
      for (const width of [1440, 390]) {
        await page.setViewportSize({ width, height: 900 })
        const aligned = await panel.locator('.sv-confirmation').evaluate(el => {
          const img = el.querySelector('img')!
          const svg = el.querySelector('svg')!
          const r = img.getBoundingClientRect()
          const scale = Math.min(r.width / img.naturalWidth, r.height / img.naturalHeight)
          const top = new DOMPoint(140, 0).matrixTransform(svg.getScreenCTM()!)
          const bottom = new DOMPoint(500, 640).matrixTransform(svg.getScreenCTM()!)
          return Math.max(Math.abs(top.x + bottom.x - 2*r.x - r.width),
            Math.abs(top.y + bottom.y - 2*r.y - r.height),
            Math.abs(bottom.x - top.x - scale*180), Math.abs(bottom.y - top.y - scale*320))
        })
        expect(aligned).toBeLessThan(1)
      }
      await panel.getByLabel('Caja', { exact: true }).uncheck()
      await expect(panel.locator('.sv-confirmation rect')).toHaveCount(0)
      await panel.getByLabel('Caja', { exact: true }).check()
    }
    await stop()
    child = start()
    await open()
    await expect(panel.getByRole('progressbar')).toHaveAttribute('value', '256')
    await panel.getByLabel(/Autorizo reanudar/).check()
    await panel.getByText('Reanudar desde el último segmento completo').click()
    await expect(panel.locator('strong', { hasText: 'Finalizado' })).toBeVisible({ timeout: 60000 })
    await expect(panel.getByRole('progressbar')).toHaveAttribute('value', '600')
    if (progressive) {
      await expect(panel.getByText(/Último segmento verificado · 3/)).toBeVisible()
      await expect(panel.getByText(/0 cuadros omitidos/)).toBeVisible()
    }
    await panel.getByText('Recuperar secuencia').click()
    await panel.getByText('Ir a la confirmación').click()
    await expect(panel.locator('.sv-stage img')).toHaveJSProperty('naturalWidth', 320)
    await expect(panel.locator('.sv-boxes rect')).toBeVisible()
    const confirmation = await panel.locator('.sv-stage img').getAttribute('alt')
    await panel.getByRole('button', { name: 'Inicio detectado', exact: true }).click()
    await expect(panel.locator('.sv-stage img')).not.toHaveAttribute('alt', confirmation!)
    await panel.getByText('Ir a la confirmación').click()
    await expect(panel.locator('.sv-stage img')).toHaveAttribute('alt', confirmation!)
    await expect(panel.getByText('Puntuaciones sin calibrar.', { exact: false })).toBeVisible()
    for (const width of [1440, 1280, 390]) {
      await page.setViewportSize({ width, height: 900 })
      expect(await panel.evaluate(el => el.scrollWidth - el.clientWidth)).toBeLessThanOrEqual(1)
      if (process.env.SANVIC_LAB_SCREENSHOTS)
        await panel.screenshot({ path: join(process.env.SANVIC_LAB_SCREENSHOTS, `jobs-${width}.png`) })
    }
    await panel.getByRole('button', { name: 'Duda', exact: true }).click()
    await expect(panel.getByText('Revisión registrada · Dudosa')).toBeVisible()
    await page.reload()
    await page.locator('input[accept=".json"]').setInputFiles(credentials)
    await expect(panel.getByText('Revisión registrada · Dudosa')).toBeVisible()
    page.once('dialog', dialog => dialog.accept())
    await panel.getByText('Eliminar trabajo').click()
    await expect(panel.getByLabel(/Historial de trabajos/)).toBeDisabled()
    await panel.getByLabel(/Autorizo iniciar/).check()
    await panel.getByText('Iniciar trabajo', { exact: true }).click()
    await expect(panel.getByText('Analizando · 600 cuadros')).toBeVisible({ timeout: 30000 })
    page.once('dialog', dialog => dialog.accept())
    await panel.getByText('Revocar autorización').click()
    await expect(panel.getByLabel(/Historial de trabajos/)).toBeDisabled()
    await expect(panel.getByText('Cancelar trabajo')).toHaveCount(0)
  } finally {
    await stop()
    rmSync(home, { recursive: true, force: true })
  }
})

test('mesa experimental · cancelar, recuperar turno y revisar evidencia V4', async ({ page }) => {
  const { SANVIC_DRAWING_ADAPTER, SANVIC_GENERATED_ROOT, SANVIC_NEURAL_PYTHON, SANVIC_DINO_WEIGHTS } = process.env
  test.skip(process.env.SANVIC_EXPERIMENT !== '1' || !SANVIC_DRAWING_ADAPTER, 'Solo ensayo local R3')
  test.setTimeout(110000)
  const home = mkdtempSync(join(tmpdir(), 'studio-table-'))
  const child = spawn(process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python'), ['-c',
    'from functools import partial; from tools import studio; studio.attach=partial(studio.attach,experimental=True); studio.main()',
    '--rehearse-import', '--actions', '--generated', SANVIC_GENERATED_ROOT!, '--dino', SANVIC_NEURAL_PYTHON!,
    SANVIC_DINO_WEIGHTS!, '--generated-v4-worker', SANVIC_DRAWING_ADAPTER!],
  { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
  try {
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const access = (await lines.next()).value?.replace('Acceso local: ', '')
    const url = (await lines.next()).value
    if (!access || !url) throw Error('No arrancó Studio')
    await page.goto(url)
    await page.locator('input[accept=".json"]').setInputFiles(access)
    await page.getByLabel('Vídeo de ensayo').selectOption('2')
    for (const cancel of [true, false]) {
      await page.getByLabel('Autorizar una preparación').check()
      await page.getByText('Iniciar cámara IA').click()
      await expect(page.getByAltText('Último cuadro procesado')).toBeVisible({ timeout: 15000 })
      if (cancel) {
        await page.getByText('Retirar permiso y cancelar').click()
        await expect(page.getByText(/Permiso retirado/)).toBeVisible()
        await expect.poll(() => readFileSync(access).length > 0 && !readdirSync(dirname(access))
          .some(name => name.startsWith('tmp'))).toBe(true)
      }
    }
    await expect(page.getByText(/Inferencia nueva V4 · 600/)).toBeVisible({ timeout: 60000 })
    await expect(page.getByAltText('Evidencia de confirmación')).toBeVisible()
    await page.getByRole('button', { name: 'Duda', exact: true }).click()
    await expect(page.getByText(/Revisión temporal · 2/)).toBeVisible()
    await page.getByLabel('Vídeo de ensayo').selectOption('0')
    await expect(page.getByAltText('Evidencia de confirmación')).toHaveCount(0)
  } finally {
    if (child.exitCode === null) {
      const done = once(child, 'exit')
      child.kill('SIGINT')
      await done
    }
    rmSync(home, { recursive: true, force: true })
  }
})

test('V4 local opcional · reanclaje, evidencia y recuperación tras terminación', async ({ page }) => {
  const { SANVIC_DRAWING_ADAPTER, SANVIC_GENERATED_ROOT, SANVIC_NEURAL_PYTHON, SANVIC_DINO_WEIGHTS } = process.env
  test.skip(!SANVIC_DRAWING_ADAPTER, 'Requiere recursos locales verificados')
  test.setTimeout(120000)
  const home = mkdtempSync(join(tmpdir(), 'studio-visual-'))
  const errors: string[] = []
  page.on('pageerror', e => errors.push(e.name))
  try {
    for (const first of [true, false]) {
      const child = spawn(process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python'), ['-m', 'tools.studio',
        '--example', '--actions', '--generated', SANVIC_GENERATED_ROOT!, '--dino', SANVIC_NEURAL_PYTHON!,
        SANVIC_DINO_WEIGHTS!, '--generated-v4-worker', SANVIC_DRAWING_ADAPTER!],
      { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
      try {
        const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
        const access = (await lines.next()).value?.replace('Acceso local: ', '')
        const url = (await lines.next()).value
        if (!access || !url) throw Error('No arrancó Studio')
        await page.goto(url)
        await page.locator('input[accept=".json"]').setInputFiles(access)
        if (first) {
          await page.getByText('Iniciar demostración con IA · 2 s de vídeo').click()
          await page.getByText('Usar puntos iniciales del dibujo generado').click()
          await expect(page.getByText('Analizar y guardar cierres generados')).toBeDisabled()
          await expect(page.getByLabel('Autorizar este ensayo')).not.toBeChecked()
          const denied = await page.request.post(new URL('/studio/V4', url).href, { headers: {
            Authorization: `Bearer ${JSON.parse(readFileSync(access, 'utf8')).reviewer}`,
            'X-Studio-Job': crypto.randomUUID(),
            'X-Generated-Base': '90,200', 'X-Generated-Source': '0'.repeat(64),
          } })
          expect(denied.status()).toBe(403)
          await page.getByText(/Seleccionar vídeo generado/).click()
          await page.getByLabel('Vídeo generado', { exact: true }).setInputFiles({
            name: 'dibujo-265.mp4', mimeType: 'video/mp4', buffer: Buffer.from('alterado'),
          })
          await expect(page.getByText(/Archivo distinto/)).toBeVisible()
          const bytes = Array.from(readFileSync(join(dirname(access),'dibujo-265.mp4')))
          await page.getByText(/Seleccionar vídeo generado/).evaluate((target, bytes) => {
            const transfer = new DataTransfer()
            transfer.items.add(new File([Uint8Array.from(bytes)], 'ejemplo.mp4', { type: 'video/mp4' }))
            target.dispatchEvent(new DragEvent('drop', { dataTransfer: transfer, bubbles: true }))
          }, bytes)
          await expect(page.getByLabel('Ensayo largo')).toBeChecked()
          await page.getByAltText('Base del dibujo generado').click({ position: { x: 90, y: 200 } })
          await expect(page.getByLabel('Autorizar este ensayo')).toBeDisabled()
          const submit = page.getByText('Analizar y guardar cierres generados')
          await expect(submit).toBeDisabled()
          await page.getByAltText('Reanclaje del dibujo').click({ position: { x: 90, y: 188 } })
          await page.getByLabel('Autorizar este ensayo').check()
          await page.getByAltText('Reanclaje del dibujo').click({ position: { x: 90, y: 188 } })
          await expect(submit).toBeDisabled()
          await page.getByLabel('Autorizar este ensayo').check()
          await submit.click()
          await expect(page.getByText('Análisis completado.')).toBeVisible({ timeout: 60000 })
          await expect(page.getByText(/Monitor · V4 · 265 cuadros/)).toBeVisible()
          await page.getByText(/Monitor · V4 · 265 cuadros/).click()
          await expect(page.getByText(/^10 cierres · \d+ abstenciones del productor/)).toBeVisible()
        }
        await expect(page.getByText(/Historial local V4 · 1 análisis/)).toBeVisible()
        await page.getByRole('button', { name: 'Acciones observables' }).click()
        await expect(page.getByText(/Total · 12 acciones/)).toBeVisible()
        await page.getByLabel('Fuente', { exact: true }).selectOption({ label: '5f9158c6eb86' })
        await expect(page.getByText(/^Con filtros · 10 acciones/)).toBeVisible()
        await expect(page.getByText(/Total · 12 acciones/)).toBeVisible()
        await page.getByLabel('Fuente', { exact: true }).selectOption('')
        const article = page.getByRole('article').filter({ hasText: 'fuente 5f9158c6eb86' }).first()
        await expect(article.getByText('Preparar decisión')).toHaveCount(0)
        await article.getByText('Ver acontecimiento').click()
        await expect(article.getByText('Preparar decisión')).toBeVisible()
        await expect(article.locator('.sv-stage img')).toBeVisible()
        await article.getByLabel('Velocidad').selectOption('0.25')
        await article.getByLabel('Contexto antes').selectOption('25')
        await article.getByLabel('Cuadro siguiente').click()
        await article.getByText('Ir a la confirmación').click()
        await expect(article.locator('.sv-stage polyline')).toHaveCount(1)
        await expect(article.locator('.sv-stage rect')).toBeVisible()
        if (!first) {
          await article.getByText('Preparar decisión').click()
          await article.getByText('Enviar decisión').click()
          await expect(page.getByText(/11 pendientes · 1 confirmada · 0 descartadas/)).toBeVisible()
          await page.getByRole('button', { name: 'Analizar vídeo' }).click()
          await page.getByText(/Historial local V4/).click()
          page.once('dialog', dialog => dialog.accept())
          await page.getByText('Retirar evidencia y repeticiones').click()
          await expect(page.getByText(/Historial local V4 · 0 análisis/)).toBeVisible()
          await page.getByRole('button', { name: 'Acciones observables' }).click()
          await expect(article.getByText(/Sin evidencia visual disponible/)).toBeVisible()
          await expect(page.getByText(/11 pendientes · 1 confirmada · 0 descartadas/)).toBeVisible()
          // Hold a simulated pending delivery across logout; the cancel must
          // still carry the same job after the session signal has fired.
          await page.route('**/studio/history-*', route => route.fulfill({ json: {
            total: 1, unique: 1, storage: 1, runs: [{ id: 1, key: 'a'.repeat(64), created: 1,
              count: 50, seconds: 1, cpu: 1, stages: {}, events: [], delivered: false }],
          } }))
          let release!: () => void
          const held = new Promise<void>(resolve => { release = resolve })
          await page.route('**/studio/resume-*', async route => { await held; await route.abort() })
          await page.getByRole('button', { name: 'Analizar vídeo' }).click()
          await page.getByText(/Historial local V4/).click()
          const started = page.waitForRequest('**/studio/resume-*')
          await page.getByText('Recuperar entrega pendiente').click()
          const job = (await started).headers()['x-studio-job']
          const cancelled = page.waitForRequest(r => r.url().endsWith('/studio/cancel') && r.headers()['x-studio-job'] === job)
          try {
            await page.getByRole('button', { name: 'Cerrar sesión' }).click()
            expect((await cancelled).method()).toBe('POST')
          } finally { release() }
        }
        expect(errors).toEqual([])
      } finally {
        if (child.exitCode === null && child.signalCode === null) {
          const done = once(child, 'exit')
          child.kill(first ? 'SIGKILL' : 'SIGINT')
          await done
        }
      }
    }
  } finally { rmSync(home, { recursive: true, force: true }) }
})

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
    await page.getByLabel('Perfil de análisis').selectOption('Trayectoria')
    await expect(page.getByText('Análisis completado.')).toHaveCount(0)
    await expect(page.getByLabel('Reproductor de análisis')).toHaveCount(0)
    await expect(page.getByText('Historial de esta pestaña · 1/5')).toBeVisible()
    await page.getByLabel('Perfil de análisis').selectOption('Video')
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

test('preparación local con PyAV · permiso por vídeo, segmentos y retirada', async ({ page }) => {
  test.skip(process.env.SANVIC_IMPORT_REHEARSAL !== '1' || process.platform === 'win32', 'Requiere PyAV local y POSIX')
  test.setTimeout(120000)
  const { SANVIC_NEURAL_PYTHON, SANVIC_DINO_WEIGHTS } = process.env
  const neural = SANVIC_NEURAL_PYTHON && SANVIC_DINO_WEIGHTS ?
    ['--dino', SANVIC_NEURAL_PYTHON, SANVIC_DINO_WEIGHTS] : []
  const home = mkdtempSync(join(tmpdir(), 'studio-preparation-'))
  const child = spawn(process.env.SANVIC_PYTHON ?? resolve('..', '.venv/bin/python'),
    ['-m', 'tools.studio', '--rehearse-import', ...neural],
    { cwd: resolve('..'), env: { ...process.env, HOME: home }, stdio: ['ignore', 'pipe', 'inherit'] })
  try {
    const lines = createInterface({ input: child.stdout })[Symbol.asyncIterator]()
    const access = (await lines.next()).value?.replace('Acceso local: ', '')
    const url = (await lines.next()).value
    if (!access || !url) throw Error('No arrancó Studio')
    await page.goto(url)
    await page.locator('input[accept=".json"]').setInputFiles(access)
    const approve = page.getByLabel('Autorizar una preparación')
    const submit = page.getByRole('button', { name: 'Preparar segmentos' })
    const select = page.getByLabel('Vídeo de ensayo')
    await expect(submit).toBeDisabled()
    await approve.check()
    await select.selectOption('1')
    await expect(approve).not.toBeChecked()
    await expect(submit).toBeDisabled()
    await approve.check()
    const first = page.waitForRequest('**/studio/prepare?*')
    await submit.click()
    const request = await first
    expect(request.postData()).toBeNull()
    const cancel = page.waitForRequest('**/studio/cancel')
    await page.getByText('Retirar permiso y cancelar').click()
    expect((await cancel).headers()['x-studio-job']).toBe(request.headers()['x-studio-job'])
    await expect(submit).toBeDisabled()
    await select.selectOption('0')
    await approve.check()
    await submit.click()
    await expect(page.getByText(/Preparación verificada · 600 cuadros · 3 segmentos/)).toBeVisible({ timeout: 20000 })
    await expect(page.getByText(/Cuadros 512–599/)).toBeVisible()
    await expect(approve).not.toBeChecked()
    await expect(submit).toBeDisabled()
    await page.getByText('Bloquear este vídeo').click()
    await expect(approve).toBeDisabled()
    await expect(page.getByText(/Cuadros 512–599/)).toHaveCount(0)
    await select.selectOption('1')
    await expect(approve).toBeEnabled()
    await select.selectOption('0')
    await page.getByText('Panel de control', { exact: true }).first().click()
    await page.getByText('Analizar vídeo', { exact: true }).first().click()
    await page.getByText('Volver a habilitar vídeo').click()
    await expect(approve).toBeEnabled()
    await expect(submit).toBeDisabled()
    await page.getByText('Iniciar cámara simulada').click()
    const preview = page.getByLabel('Movimiento simulado')
    await expect.poll(() => preview.evaluate((v: HTMLVideoElement) => v.videoWidth)).toBe(180)
    const track = await preview.evaluateHandle((v: HTMLVideoElement) => (v.srcObject as MediaStream).getVideoTracks()[0])
    await page.getByText('Detener simulación').click()
    await expect.poll(() => track.evaluate(t => t.readyState)).toBe('ended')
    if (neural.length) {
      await page.getByLabel(/Analizar el primer segundo/).check()
      await approve.check()
      await page.getByText('Preparar y analizar muestras').click()
      await expect(page.getByText(/DINOv2 · primeros 25 cuadros/)).toHaveCount(3, { timeout: 65000 })
    }
    await page.setViewportSize({ width: 390, height: 844 })
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
  } finally {
    if (child.exitCode === null && child.signalCode === null) {
      const done = once(child, 'exit')
      child.kill('SIGINT')
      await done
    }
    rmSync(home, { recursive: true, force: true })
  }
})
