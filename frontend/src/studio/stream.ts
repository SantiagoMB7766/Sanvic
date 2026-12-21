type Point = { frame_index: number; timestamp_ns: string }
type Control = { label: string | null; similarity: number | null; reason: string | null }
type Evidence = {
  end_ns: string | null; reason?: string
  run: { action: { first: Point; confirmation: Point; label: number }; last: Point; reason?: string }
}
export type Frame = {
  jpeg: string; index: number; pts: string
  boxes: { label: string; score: number; box_xyxy: number[]; control?: Control }[]
  reference?: Control
  block?: number; decision?: string; boundary?: string; scores?: number[]
  track?: { box: number[] | null; reason: string; error?: number }
  late_ms?: number
  result?: Evidence; interrupted?: Evidence; eof?: Evidence
}
type Header = { mode: string; count: number; step: number; duration?: string }
type Timing = { seconds: number; cpu: number; load: number; inference: number; encoding: number }
export type Run = Header & Timing & { frames: Frame[]; profile: string; date: string; id: string }

function nanos(value: unknown): bigint {
  if (typeof value !== 'string' || !/^(0|[1-9]\d{0,18})$/.test(value) || BigInt(value) >= 2n ** 63n)
    throw new Error('Tiempo no válido.')
  return BigInt(value)
}

function checkSize(line: string) {
  if (line.length > 200000 || new TextEncoder().encode(line).length > 200000)
    throw new Error('Respuesta demasiado grande.')
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function validControl(value: unknown) {
  if (!isRecord(value)) return false
  const { label, similarity, reason } = value
  return (label === null || typeof label === 'string') && (reason === null || typeof reason === 'string') &&
    (similarity === null || (typeof similarity === 'number' && similarity >= -1 && similarity <= 1))
}

function validBox(value: unknown) {
  if (!isRecord(value)) return false
  const { label, score, box_xyxy: box, control } = value
  if (typeof label !== 'string' || !label.trim() || typeof score !== 'number' || !Number.isFinite(score) ||
    score < 0 || score > 1 || !Array.isArray(box) || box.length !== 4 || !box.every(Number.isFinite)) return false
  // Both detectors clip to the original 640×640 drawing, not the network input.
  const [x, y, right, bottom] = box
  return 0 <= x && x < right && right <= 640 && 0 <= y && y < bottom && bottom <= 640 &&
    (control === undefined || validControl(control))
}

export async function collect(response: Response, profile: string, progress: (n: number, total: number) => void): Promise<Run> {
  if (!response.body || !response.headers.get('content-type')?.includes('application/x-ndjson'))
    throw new Error('Abre la URL de tools.studio.')
  const reader = response.body.pipeThrough(new TextDecoderStream('utf-8', { fatal: true })).getReader()
  const dino = profile === 'DINO' || profile === 'DINO-CPU'
  const symbols = dino || profile === 'AVI'
  const origin = dino ? 2n ** 53n + 1n : 0n
  let buffer = ''
  let header: Header | undefined
  let timing: Timing | undefined
  const frames: Frame[] = []
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += value
      const lines = buffer.split('\n')
      buffer = lines.pop()!
      checkSize(buffer)
      for (const line of lines) {
        checkSize(line)
        const row = JSON.parse(line)
        if (row.error) throw new Error('Recurso ocupado o incompatible. Prueba la reproducción sin inferencia.')
        if (!header) {
          const vfr = !symbols && profile !== 'Trayectoria' && row.step === 0
          if (typeof row.mode !== 'string' || !row.mode || row.count !== (symbols ? 40 : profile === 'V4' && row.count === 265 ? 265 : 50) ||
            row.step !== (symbols ? 200 : vfr ? 0 : 40) ||
            (vfr ? nanos(row.duration) <= 1970000000n : row.duration !== undefined))
            throw new Error('Cabecera incompatible.')
          header = { count: row.count, mode: row.mode, step: row.step, duration: row.duration }
        } else if (frames.length < header.count) {
          const i = frames.length
          // The generated MKV alternates 50/30 ms; never derive its clock from browser playback.
          const offset = header.step === 0 ? 40*i + 10*(i % 2) : i*header.step
          if (row.index !== i + (dino ? 70 : 0) || nanos(row.pts) !== origin + BigInt(offset)*1000000n ||
            typeof row.jpeg !== 'string' || !row.jpeg || !Array.isArray(row.boxes))
            throw new Error('Cuadro o reloj incompatible.')
          if (!row.boxes.every(validBox)) throw new Error('Caja incompatible.')
          frames.push(row)
          progress(frames.length, header.count)
        } else {
          const { seconds, cpu, load, inference, encoding } = row
          if (timing || seconds <= 0 || ![seconds, cpu, load, inference, encoding].every(n => Number.isFinite(n) && n >= 0))
            throw new Error('Medición final incompatible.')
          timing = { seconds, cpu, load, inference, encoding }
        }
      }
    }
    if (buffer || !header || !timing) throw new Error('Análisis interrumpido. Vuelve a iniciarlo.')
    return { ...header, ...timing, profile, frames, date: new Date().toLocaleString('es'), id: crypto.randomUUID() }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}
