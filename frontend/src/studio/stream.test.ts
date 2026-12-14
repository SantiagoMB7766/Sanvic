import { expect, it } from 'vitest'
import { collect } from './stream'

function sample(profile = 'Video', vfr = false) {
  const dino = profile.startsWith('DINO')
  const count = dino || profile === 'AVI' ? 40 : 50
  const step = vfr ? 0 : count === 40 ? 200 : 40
  const header = { mode: profile, count, step, duration: vfr ? '2010000000' : undefined }
  const frames = Array.from({ length: count }, (_, i) => ({
    index: i + (dino ? 70 : 0), jpeg: 'abcd', boxes: [],
    pts: String((dino ? 9007199254740993n : 0n) + BigInt(vfr ? 40*i + 10*(i%2) : step*i)*1000000n),
  }))
  const timing: Record<string, unknown> = { seconds: 1, cpu: 0, inference: 0, load: 0, encoding: 0 }
  return { frames, timing, header, read: () => parse([header, ...frames, timing].map(x => JSON.stringify(x)).join('\n') + '\n', profile) }
}

function parse(body: string, profile = 'Video') {
  return collect(new Response(body, { headers: { 'Content-Type': 'application/x-ndjson' } }), profile, () => {})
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
