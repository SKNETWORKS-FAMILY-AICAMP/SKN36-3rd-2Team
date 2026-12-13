import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
const mustContain = (file, value) => {
  if (!read(file).includes(value)) throw new Error(`${file}: missing ${value}`)
}

mustContain('src/App.tsx', 'path="/archive"')
mustContain('src/screens/Archive/Archive.tsx', 'readOnly')
mustContain('src/screens/Archive/Archive.tsx', '사건 기록 아카이브')
mustContain('src/screens/Archive/Archive.tsx', '새로운 수사 시작')
mustContain('src/screens/Archive/Archive.tsx', "<Relations embedded")
mustContain('src/screens/Archive/Archive.tsx', "<Timeline embedded readOnly")
mustContain('src/screens/Archive/Archive.tsx', '<Evidence embedded readOnly')
mustContain('src/screens/Archive/Archive.tsx', '<StoryHistory')
mustContain('src/screens/Evidence/Evidence.tsx', 'readOnly = false')
mustContain('src/screens/Timeline/Timeline.tsx', '!readOnly')

const archive = read('src/screens/Archive/Archive.tsx')
for (const forbidden of ['api.sendMessage', 'api.presentEvidence', 'api.collectEvidence', 'api.accuse', 'api.reconstruct', 'acknowledgeStoryEvent']) {
  if (archive.includes(forbidden)) throw new Error(`archive must not call mutation: ${forbidden}`)
}

console.log('final-report-archive-contract-check: PASS')
