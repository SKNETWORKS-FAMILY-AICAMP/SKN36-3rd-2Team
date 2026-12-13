import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(fileURLToPath(new URL('.', import.meta.url)), '..')
const relations = readFileSync(resolve(root, 'src/screens/Relations/Relations.tsx'), 'utf8')
const types = readFileSync(resolve(root, 'src/api/types.ts'), 'utf8')
const api = readFileSync(resolve(root, 'src/api/httpApi.ts'), 'utf8')

const required = [
  ['server revision refresh', 'session?.revision'],
  ['edge selection', 'setSelectedEdgeId'],
  ['evidence filter', 'evidenceOnly'],
  ['claim filter', 'claimOnly'],
  ['zoom control', 'aria-label="확대"'],
  ['pan control', 'aria-label="왼쪽으로 이동"'],
  ['reset control', 'aria-label="화면 초기화"'],
  ['statement navigation', 'statementCharacterIds'],
  ['evidence navigation', 'openEvidence'],
  ['detective partner navigation', '동료 형사와 상담'],
  ['safe edge metadata', 'confirmationStatus'],
]

for (const [name, token] of required) {
  if (!relations.includes(token) && !types.includes(token) && !api.includes(token)) {
    throw new Error(`relationship graph contract missing: ${name}`)
  }
}

if (!types.includes('evidenceIds?: string[]')) throw new Error('evidence links are not optional-compatible')
if (!api.includes('evidenceIds: edge.evidenceIds ?? []')) throw new Error('legacy evidence IDs are not preserved')
if (relations.includes('E26') || relations.includes('E30')) throw new Error('protected evidence must not be hardcoded in UI')

console.log('relationship graph contract: PASS')

