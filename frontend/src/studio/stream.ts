type Point = { frame_index: number; timestamp_ns: string }
type Control = { label: string | null; similarity: number | null; reason: string | null }
type Evidence = {
  end_ns: string | null; reason?: string
  run: { action: { first: Point; confirmation: Point; label: number }; last: Point }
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

export async function collect(response: Response, profile: string, progress: (n: number, total: number) => void): Promise<Run> {
  if (!response.body || !response.headers.get('content-type')?.includes('application/x-ndjson'))
    throw new Error('Abre la URL de tools.studio.')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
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
      if (buffer.length > 200000) throw new Error('Respuesta demasiado grande.')
      for (const line of lines) {
        const row = JSON.parse(line)
        if (row.error) throw new Error('Recurso ocupado o incompatible. Prueba la reproducción sin inferencia.')
        if (!header && row.count === (profile.startsWith('DINO') || profile === 'AVI' ? 40 : 50)) header = row
        else if (header && !timing && frames.length < header.count && typeof row.pts === 'string' &&
          /^\d{1,19}$/.test(row.pts) && (header.step === 0 ?
            header.duration && BigInt(row.pts) < BigInt(header.duration) &&
            (!frames.length || BigInt(row.pts) > BigInt(frames.at(-1)!.pts)) :
            !frames.length || BigInt(row.pts) - BigInt(frames.at(-1)!.pts) === BigInt(header.step) * 1000000n)) {
          frames.push(row)
          progress(frames.length, header.count)
        } else if (header && !timing && frames.length === header.count && row.seconds > 0) timing = row
        else throw new Error('Secuencia incompatible.')
      }
    }
    if (buffer || !header || !timing) throw new Error('Análisis interrumpido. Vuelve a iniciarlo.')
    return { ...header, ...timing, profile, frames, date: new Date().toLocaleString('es'), id: crypto.randomUUID() }
  } finally {
    await reader.cancel().catch(() => undefined)
  }
}
