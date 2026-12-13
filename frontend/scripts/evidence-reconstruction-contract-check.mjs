import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
const mustContain = (file, value) => {
  if (!read(file).includes(value)) throw new Error(`${file}: missing ${value}`)
}

mustContain('src/screens/Evidence/Evidence.tsx', '자료의 의미')
mustContain('src/screens/Evidence/Evidence.tsx', '획득 정보')
mustContain('src/screens/Evidence/Evidence.tsx', '관련 타임라인 열기')
mustContain('src/screens/Evidence/InferenceHistory.tsx', '검증된 추론 기록')
mustContain('src/screens/Evidence/InferenceEntry.tsx', 'const text = r.meaning || statusText[status]')
mustContain('src/screens/Accuse/Accuse.tsx', 'STEP {reviewStep ? 5 : step + 1} / 5')
mustContain('src/screens/Accuse/Accuse.tsx', '전체 근거 확인')
mustContain('src/screens/Accuse/Accuse.tsx', '현재 범인을 지목할 수 있지만')
mustContain('src/screens/Accuse/Accuse.module.css', '@media (max-width: 640px)')
mustContain('src/api/types.ts', 'reconstructionCompleted?: boolean')

console.log('evidence-reconstruction-contract-check: PASS')
