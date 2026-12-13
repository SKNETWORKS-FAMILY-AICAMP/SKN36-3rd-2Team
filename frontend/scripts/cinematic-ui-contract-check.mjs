import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')

function read(relative) {
  return fs.readFileSync(path.join(root, relative), 'utf8')
}

function requireText(relative, text, label = text) {
  const source = read(relative)
  if (!source.includes(text)) {
    throw new Error(`${relative}: missing ${label}`)
  }
}

// This is a source-level contract check for the isolated UI surfaces. It does
// not claim that a private runtime or a browser session has been exercised.
requireText('src/components/StoryEventOverlay.module.css', 'width: 100vw', 'story archive viewport width')
requireText('src/components/StoryEventOverlay.module.css', 'height: 100dvh', 'story archive viewport height')
requireText('src/components/StoryEventOverlay.module.css', '.cinematic', 'cinematic story styling')
requireText('src/components/StoryEventOverlay.module.css', '@media (max-width: 640px)', 'mobile story layout')
requireText('src/components/VisualNovelDialogue.module.css', '.root.cinematic', 'cinematic ending styling')
requireText('src/screens/Final/Final.tsx', 'cinematic', 'cinematic ending prop')
requireText('src/components/StoryHistory.tsx', 'readOnly', 'read-only story archive')
requireText('src/components/StoryEventOverlay.tsx', '{!cinematic && (', 'non-cinematic story label guard')

const overlay = read('src/components/StoryEventOverlay.tsx')
if (overlay.includes("cinematic ? '챕터 전환'")) {
  throw new Error('cinematic chapter-transition label is still rendered')
}
if (overlay.includes('남은 장면 {sceneLeft}개')) {
  throw new Error('remaining-scene count is still rendered')
}

console.log('cinematic-ui-contract-check: PASS')
