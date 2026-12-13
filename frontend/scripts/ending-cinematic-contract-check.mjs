import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
const mustContain = (file, value) => {
  if (!read(file).includes(value)) throw new Error(`${file}: missing ${value}`)
}

mustContain('src/screens/Final/Final.tsx', 'sceneFallbackUrl')
mustContain('src/screens/Final/Final.tsx', 'sceneImageStatus')
mustContain('src/screens/Final/Final.tsx', '승인된 엔딩 장면을 불러오지 못해 공개 배경으로 표시합니다.')
mustContain('src/screens/Final/Final.tsx', 'setFailedImages((old) => old.filter((url) => url !== protectedSceneUrl))')
mustContain('src/components/EndingScene.tsx', 'PUBLIC_SCENE_FALLBACK')
mustContain('src/components/EndingScene.tsx', '이미지 다시 시도')
mustContain('src/components/EndingsDialog.tsx', 'protectedSession')
mustContain('src/components/StoryEventOverlay.module.css', '.dialog.cinematic')
mustContain('src/components/StoryHistory.tsx', 'readOnly')

if (read('src/components/EndingsDialog.tsx').includes('endingImageUrl(')) {
  throw new Error('ending replay must not construct protected URLs directly')
}

console.log('ending cinematic contract: PASS')
