import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
const mustContain = (file, value) => {
  if (!read(file).includes(value)) throw new Error(`${file}: missing ${value}`)
}
const mustNotContain = (file, value) => {
  if (read(file).includes(value)) throw new Error(`${file}: unexpected ${value}`)
}

mustContain('src/components/DetectivePartner.tsx', '현재 수사 상황')
mustContain('src/components/DetectivePartner.tsx', '완료한 목표')
mustContain('src/components/DetectiveOllamaChat.tsx', '조사 대상 힌트 보기')
mustContain('src/components/DetectiveOllamaChat.tsx', 'getDetectiveGuidance(sessionId')
mustContain('src/components/DetectiveOllamaChat.tsx', 'revision')
mustContain('src/screens/Play/Play.tsx', 'objectives={objectiveItems}')
mustContain('src/screens/Play/Play.tsx', 'requestedTool')
mustContain('src/screens/Evidence/Evidence.tsx', '수사 기록 메뉴')
mustContain('src/components/TopNav.tsx', "['/play', '현장 조사']")
mustNotContain('src/screens/Play/Play.tsx', 'goalOpen && <section')

console.log('unified-detective-contract-check: PASS')
