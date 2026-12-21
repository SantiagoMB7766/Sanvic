import { expect, it } from 'vitest'
import { collect } from './stream'

function sample(profile = 'Video', vfr = false) {
  const dino = profile.startsWith('DINO')
  const count = dino || profile === 'AVI' ? 40 : 50
  const step = vfr ? 0 : count === 40 ? 200 : 40
  const header = { mode: profile, count, step, duration: vfr ? '2010000000' : undefined }
  const frames = Array.from({ length: count }, (_, i) => ({
    index: i + (dino ? 70 : 0), jpeg: 'abcd', boxes: [] as unknown[],
    pts: String((dino ? 9007199254740993n : 0n) + BigInt(vfr ? 40*i + 10*(i%2) : step*i)*1000000n),
  }))
  const timing: Record<string, unknown> = { seconds: 1, cpu: 0, inference: 0, load: 0, encoding: 0 }
  const read = (progress?: (n: number) => void) =>
    parse([header, ...frames, timing].map(x => JSON.stringify(x)).join('\n') + '\n', profile, progress)
  return { frames, timing, header, read }
}

function parse(body: string, profile = 'Video', progress: (n: number) => void = () => {}) {
  return collect(new Response(body, { headers: { 'Content-Type': 'application/x-ndjson' } }), profile, progress)
}

it.each(['Video', 'AVI', 'DINO', 'DINO-CPU'])('reloj exacto y origen de %s', async profile => {
  const { frames, read } = sample(profile)
  expect((await read()).frames).toEqual(frames)
  frames[0].index = 99
  await expect(read()).rejects.toThrow()
  frames[0].index = frames[1].index - 1
  frames.forEach(f => { f.pts = String(BigInt(f.pts) + 17n) })
  await expect(read()).rejects.toThrow()
})

it('rechaza índice repetido', async () => {
  const { frames, read } = sample()
  frames[1].index = 0
  await expect(read()).rejects.toThrow()
})

const box = { label: 'stop sign', score: 0.75, box_xyxy: [0, 0.25, 639.5, 640] }

it.each(['YOLOX-S', 'NanoDet'])('conserva cajas fraccionarias, bordes y cuadros vacíos de %s', async profile => {
  const { frames, read } = sample(profile)
  frames[0].boxes = [box, { class_id: 11, ...box, score: 1, box_xyxy: [639.5, 0, 640, 1] }]
  expect((await read()).frames).toEqual(frames)
})

it('conserva similitud, abstención y falta de detalle de MobileNet con reloj variable', async () => {
  const { frames, read } = sample('NanoDet+MobileNet', true)
  frames[1].boxes = [
    { ...box, control: { label: 'control', similarity: 1, reason: null, margin: null } },
    { ...box, control: { label: null, similarity: -0.5, reason: 'low_similarity' } },
    { ...box, control: { label: null, similarity: null, reason: 'insufficient_detail' } },
  ]
  expect((await read()).frames).toEqual(frames)
})

it('rechaza la segunda caja sin coordenadas antes de contar el cuadro', async () => {
  const { frames, read } = sample('YOLOX-S', true)
  frames[1].boxes = [box, { label: 'ejemplo', score: 0.6 }]
  const received: number[] = []
  await expect(read(n => received.push(n))).rejects.toThrow(/Caja/)
  expect(received).toEqual([1])
})

it('rechaza coordenadas incompletas, no numéricas, sin área o fuera del dibujo', async () => {
  const { frames, read } = sample('NanoDet')
  for (const box_xyxy of [
    null, '1234', [0, 0, 1], [0, 0, 1, 1, 2], [0, '0', 1, 1], [0, 0, null, 1],
    [1, 0, 1, 2], [0, 1, 2, 1], [2, 0, 1, 2], [0, 2, 2, 1],
    [-1, 0, 1, 1], [0, -1, 1, 1], [0, 0, 640.1, 1], [0, 0, 1, 640.1],
  ]) {
    frames[0].boxes = [{ ...box, box_xyxy }]
    await expect(read()).rejects.toThrow(/Caja/)
  }
})

it('rechaza cajas con clase, score o control incompatibles con el visor', async () => {
  const { frames, read } = sample('YOLOX-S+MobileNet')
  const control = { label: null, similarity: 0.5, reason: 'low_similarity' }
  for (const invalid of [
    null, [], { ...box, label: {} }, { ...box, label: ' ' }, { ...box, score: '0.5' },
    { ...box, score: null }, { ...box, score: -0.1 }, { ...box, score: 1.1 },
    { ...box, control: { ...control, similarity: '0.5' } }, { ...box, control: { ...control, similarity: -1.1 } },
    { ...box, control: { ...control, reason: {} } },
  ]) {
    frames[0].boxes = [invalid]
    await expect(read()).rejects.toThrow(/Caja/)
  }
})

it('verifica agenda VFR y extremo uint63', async () => {
  const { header, frames, read } = sample('Video', true)
  expect((await read()).frames[1].pts).toBe('50000000')
  frames[1].pts = '50000001'
  await expect(read()).rejects.toThrow()
  frames[1].pts = '50000000'
  for (const invalid of ['02010000000', '9223372036854775808', '1970000000']) {
    header.duration = invalid
    await expect(read()).rejects.toThrow()
  }
})

it.each(['00', '+0', '0.0', '9223372036854775808'])('rechaza PTS %s', async pts => {
  const { frames, read } = sample()
  frames[0].pts = pts
  await expect(read()).rejects.toThrow()
})

it('limita líneas completas y parciales en bytes', async () => {
  const { frames, read } = sample()
  frames[1].jpeg = 'x'.repeat(210000)
  await expect(read()).rejects.toThrow(/grande/)
  await expect(parse('ñ'.repeat(100001))).rejects.toThrow(/grande/)
})

it.each(['seconds', 'cpu', 'load', 'inference', 'encoding'])('exige medición %s', async field => {
  const { timing, read } = sample()
  for (const invalid of [undefined, -1, null, '1', Infinity]) {
    timing[field] = invalid
    await expect(read()).rejects.toThrow()
  }
})
