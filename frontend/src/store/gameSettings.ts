import { create } from 'zustand'

export type TextSpeed = 'slow' | 'normal' | 'fast' | 'instant'
export interface GamePreferences {
  musicEnabled: boolean
  effectsEnabled: boolean
  musicVolume: number
  effectsVolume: number
  muted: boolean
  textSpeed: TextSpeed
}

const KEY = 'serin-game-preferences-v1'
const DEFAULTS: GamePreferences = {
  musicEnabled: false, effectsEnabled: true,
  musicVolume: 30, effectsVolume: 45, muted: false, textSpeed: 'normal',
}

export const TEXT_SPEED_DELAY: Record<TextSpeed, number> = {
  slow: 50, normal: 28, fast: 12, instant: 0,
}

export function normalizePreferences(value: unknown): GamePreferences {
  const v = value && typeof value === 'object' ? value as Partial<GamePreferences> : {}
  const volume = (x: unknown, fallback: number) =>
    typeof x === 'number' && Number.isFinite(x) ? Math.max(0, Math.min(100, Math.round(x))) : fallback
  return {
    musicEnabled: typeof v.musicEnabled === 'boolean' ? v.musicEnabled : DEFAULTS.musicEnabled,
    effectsEnabled: typeof v.effectsEnabled === 'boolean' ? v.effectsEnabled : DEFAULTS.effectsEnabled,
    musicVolume: volume(v.musicVolume, DEFAULTS.musicVolume),
    effectsVolume: volume(v.effectsVolume, DEFAULTS.effectsVolume),
    muted: typeof v.muted === 'boolean' ? v.muted : DEFAULTS.muted,
    textSpeed: v.textSpeed === 'slow' || v.textSpeed === 'fast' || v.textSpeed === 'instant' || v.textSpeed === 'normal'
      ? v.textSpeed : DEFAULTS.textSpeed,
  }
}
function load(): GamePreferences {
  try { return normalizePreferences(JSON.parse(localStorage.getItem(KEY) ?? 'null')) }
  catch { return { ...DEFAULTS } }
}
function save(value: GamePreferences) {
  try { localStorage.setItem(KEY, JSON.stringify(value)) } catch { /* 설정 저장 실패 시 현재 화면에서 유지 */ }
}

interface SettingsStore extends GamePreferences {
  update: (patch: Partial<GamePreferences>) => void
  reset: () => void
}
export const useGameSettings = create<SettingsStore>((set, get) => ({
  ...load(),
  update: (patch) => {
    const next = normalizePreferences({ ...get(), ...patch })
    set(next)
    save(next)
  },
  reset: () => {
    const next = { ...DEFAULTS }
    set(next)
    save(next)
  },
}))
