import ambienceUrl from '../assets/audio/archive-ambience.wav?url'
import evidenceUrl from '../assets/audio/evidence-found.wav?url'
import chapterUrl from '../assets/audio/chapter-turn.wav?url'
import { useGameSettings } from '../store/gameSettings'

export type Cue = 'evidence' | 'chapter'
let activated = false
let music: HTMLAudioElement | undefined
let sound: HTMLAudioElement | undefined
let soundKind: Cue | undefined
let musicPending = false

function permitted() {
  return activated && typeof document !== 'undefined' && !document.hidden
}
function musicAllowed() {
  const s = useGameSettings.getState()
  return permitted() && !s.muted && s.musicEnabled && s.musicVolume > 0
}
function soundAllowed() {
  const s = useGameSettings.getState()
  return permitted() && !s.muted && s.effectsEnabled && s.effectsVolume > 0
}

export function syncAudio() {
  const s = useGameSettings.getState()
  if (music) {
    music.volume = s.musicVolume / 100
    if (!musicAllowed()) music.pause()
  }
  if (sound) {
    sound.volume = s.effectsVolume / 100
    if (!soundAllowed()) sound.pause()
  }
  if (!musicAllowed()) return
  try {
    if (!music) {
      music = new Audio(ambienceUrl)
      music.loop = true
      music.preload = 'metadata'
      music.volume = s.musicVolume / 100
    }
    if (music.paused && !musicPending) {
      musicPending = true
      const active = music
      void active.play().catch(() => undefined).finally(() => {
        musicPending = false
        if (!musicAllowed()) active.pause()
      })
    }
  } catch { musicPending = false /* 브라우저 제한은 게임 진행에 영향을 주지 않습니다. */ }
}

export function activateAudio() {
  activated = true
  syncAudio()
}

export async function playCue(kind: Cue): Promise<boolean> {
  if (!soundAllowed()) return false
  try {
    // 하나의 효과음 채널만 사용해 연속 획득 시 소리가 겹치지 않습니다.
    if (!sound || soundKind !== kind) {
      sound?.pause()
      sound = new Audio(kind === 'evidence' ? evidenceUrl : chapterUrl)
      soundKind = kind
    }
    const active = sound
    active.volume = useGameSettings.getState().effectsVolume / 100
    active.currentTime = 0
    await active.play()
    if (!soundAllowed() || sound !== active) { active.pause(); return false }
    return true
  } catch { return false }
}
export function stopAudio() {
  activated = false
  music?.pause()
  sound?.pause()
}
