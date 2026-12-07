import { execFileSync } from 'node:child_process'
import { readFileSync, writeFileSync } from 'node:fs'
import openapiTS, { astToString } from 'openapi-typescript'

const spec = JSON.parse(execFileSync(process.env.SANVIC_PYTHON ?? '.venv/bin/python',
  ['frontend/scripts/openapi.py'], { cwd: new URL('../..', import.meta.url), encoding: 'utf8' }))
const target = new URL('../src/api/generated.ts', import.meta.url)
const generated = '// Generado con npm run contract. No editar.\n' + astToString(await openapiTS(spec))
if (process.argv.includes('--check')) {
  if (readFileSync(target, 'utf8') !== generated) {
    throw new Error('El OpenAPI cambió: regenerar el cliente con npm run contract')
  }
} else {
  writeFileSync(target, generated)
}
