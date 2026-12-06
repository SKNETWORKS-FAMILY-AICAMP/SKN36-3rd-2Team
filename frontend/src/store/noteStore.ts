import { create } from 'zustand'

// 추리 노트: 플레이어가 직접 쓰는 개인 기록. 로컬에만 저장하고 서버로 보내지 않는다.
export const NOTE_SECTIONS = [
  { key: 'theory', title: '나만의 추리', hint: '사건의 진실이 무엇이라고 생각하는지 자유롭게.' },
] as const

export type NoteKey = (typeof NOTE_SECTIONS)[number]['key']
export type NoteData = Record<NoteKey, string>

const KEY = 'serin-notes-v1'
const empty = (): NoteData => ({ theory: '' })

function load(): NoteData {
  try {
    const raw = localStorage.getItem(KEY)
    if (raw) {
      const old = JSON.parse(raw)
      const sections = [['people', '인물 관계 및 특징'], ['statements', '인물별 진술'], ['timeline', '시간대별 사건 정리'], ['evidence', '증거와 의문점']]
      const entries = sections.filter(([key]) => typeof old[key] === 'string' && old[key].trim())
      return { theory: [old.theory, ...entries.map(([key, title]) => title + '\n' + old[key])].filter(Boolean).join('\n\n') }
    }
  } catch { /* 저장소를 못 쓰면 메모리만 사용 */ }
  return empty()
}

/** 면담 중 저장한 NPC 진술. 노트처럼 이 기기에만 저장한다 */
/** 저장한 진술. question은 그 답변을 끌어낸 수사관 질문(증거 제시면 「[증거 제시] 증거 이름」 포함). 예전 저장분에는 없다 */
export interface SavedStatement { id: string; npcId: string; text: string; question?: string }
const STATEMENT_KEY = 'serin-statements-v1'
function loadStatements(): SavedStatement[] {
  try { const v = JSON.parse(localStorage.getItem(STATEMENT_KEY) ?? '[]'); if (Array.isArray(v)) return v } catch { /* ignore */ }
  return []
}

/** 타임라인에서 플레이어가 직접 표시한 모순(항목 ID). 이 기기에만 저장한다 */
const MARK_KEY = 'serin-timeline-marks-v1'
function loadMarks(): string[] {
  try { const v = JSON.parse(localStorage.getItem(MARK_KEY) ?? '[]'); if (Array.isArray(v)) return v } catch { /* ignore */ }
  return []
}

// 독립 화면의 기존 설정은 보존하고 Play 전용 설정만 별도로 저장합니다.
const WIDTH_KEY = 'serin-notes-width'
const DOCKED_WIDTH_KEY = 'serin-play-notes-width'
export const NOTE_MIN_W = 320
export const NOTE_DEFAULT_W = 560
export const NOTE_DOCKED_DEFAULT_W = 380
export const clampWidth = (w: number) => {
  const vw = window.innerWidth
  const max = vw <= 700 ? vw : Math.max(NOTE_MIN_W, vw - 80) // 좁은 화면은 화면 전체까지 허용
  return Math.round(Math.max(Math.min(NOTE_MIN_W, vw), Math.min(w, max)))
}
function loadWidth(): number {
  try { const v = Number(localStorage.getItem(WIDTH_KEY)); if (v > 0) return clampWidth(v) } catch { /* ignore */ }
  return NOTE_DEFAULT_W
}

export const clampDockedWidth = (w: number) =>
  Math.round(Math.max(NOTE_MIN_W, Math.min(w, Math.floor(window.innerWidth * 0.4))))

function loadDockedWidth(): number {
  try {
    const v = Number(localStorage.getItem(DOCKED_WIDTH_KEY))
    if (Number.isFinite(v) && v > 0) return Math.max(NOTE_MIN_W, Math.round(v))
  } catch { /* ignore */ }
  return NOTE_DOCKED_DEFAULT_W
}

interface NoteStore {
  notes: NoteData
  panelOpen: boolean
  /** 노트 패널 폭(px). 왼쪽 가장자리를 끌어 조절한다 */
  panelWidth: number
  setPanelWidth: (w: number) => void
  /** 통합 수사 화면 전용 폭(px). 독립 패널 설정과 공유하지 않는다 */
  dockedPanelWidth: number
  setDockedPanelWidth: (w: number) => void
  setNote: (key: NoteKey, text: string) => void
  statements: SavedStatement[]
  /** 같은 진술이면 저장 취소, 아니면 저장 */
  toggleStatement: (s: SavedStatement) => void
  marks: string[]
  /** 타임라인 모순 표시를 켜고 끈다 */
  toggleMark: (id: string) => void
  setPanel: (open: boolean) => void
  /** 새 게임 시작 시 노트를 비운다 */
  clear: () => void
}

export const useNoteStore = create<NoteStore>((set, get) => ({
  notes: load(),
  statements: loadStatements(),
  toggleStatement(s) {
    const cur = get().statements
    const statements = cur.some((x) => x.id === s.id) ? cur.filter((x) => x.id !== s.id) : [...cur, s]
    set({ statements })
    try { localStorage.setItem(STATEMENT_KEY, JSON.stringify(statements)) } catch { /* ignore */ }
  },
  marks: loadMarks(),
  toggleMark(id) {
    const cur = get().marks
    const marks = cur.includes(id) ? cur.filter((x) => x !== id) : [...cur, id]
    set({ marks })
    try { localStorage.setItem(MARK_KEY, JSON.stringify(marks)) } catch { /* ignore */ }
  },
  panelOpen: false,
  panelWidth: loadWidth(),
  setPanelWidth(w) {
    const panelWidth = clampWidth(w)
    set({ panelWidth })
    try { localStorage.setItem(WIDTH_KEY, String(panelWidth)) } catch { /* ignore */ }
  },
  dockedPanelWidth: loadDockedWidth(),
  setDockedPanelWidth(w) {
    const dockedPanelWidth = clampDockedWidth(w)
    set({ dockedPanelWidth })
    try { localStorage.setItem(DOCKED_WIDTH_KEY, String(dockedPanelWidth)) } catch { /* ignore */ }
  },
  setNote(key, text) {
    const notes = { ...get().notes, [key]: text }
    set({ notes })
    try { localStorage.setItem(KEY, JSON.stringify(notes)) } catch { /* ignore */ }
  },
  setPanel: (panelOpen) => set({ panelOpen }),
  clear() {
    set({ notes: empty(), statements: [], marks: [], panelOpen: false })
    try { localStorage.removeItem(KEY); localStorage.removeItem(STATEMENT_KEY); localStorage.removeItem(MARK_KEY) } catch { /* ignore */ }
  },
}))
