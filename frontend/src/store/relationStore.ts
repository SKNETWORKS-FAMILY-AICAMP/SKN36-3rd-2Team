import { create } from 'zustand'

// 개인 수사 기록. 서버 관계도, GameState, 엔딩 판정과 완전히 분리한다.
export const PERSONAL_TYPES = ['의심', '공범 가능성', '갈등', '친분', '알리바이', '진술 모순', '기타'] as const
export type PersonalRelationType = typeof PERSONAL_TYPES[number]
export interface BoardPosition { x: number; y: number }
export interface PersonalRelation {
  id: string
  source: string
  target: string
  type: PersonalRelationType
  evidenceIds: string[]
  memo: string
}
interface PersonalBoard {
  positions: Record<string, BoardPosition>
  relations: PersonalRelation[]
}
export const EMPTY_PERSONAL_BOARD: PersonalBoard = { positions: {}, relations: [] }
const keyFor = (sid: string) => `serin-personal-relations-v1:${sid}`
const validPerson = (id: unknown): id is string => typeof id === 'string' && /^(?:C0[1-9]|C10|V01)$/.test(id)
const validEvidence = (id: unknown): id is string => typeof id === 'string' && /^E(?:0[1-9]|[12][0-9]|30)$/.test(id)
const isRecord = (value: unknown): value is Record<string, unknown> => typeof value === 'object' && value !== null && !Array.isArray(value)
export const clampPosition = (p: BoardPosition): BoardPosition => ({
  x: Math.max(8, Math.min(92, p.x)), y: Math.max(2, Math.min(80, p.y)),
})
export const personalRelationId = (a: string, b: string) => [a, b].sort().join(':')
export const newPersonalRelation = (a: string, b: string): PersonalRelation => ({
  id: personalRelationId(a, b), source: a, target: b, type: '의심', evidenceIds: [], memo: '',
})

function sanitizeRelation(value: unknown): PersonalRelation | null {
  if (!isRecord(value)) return null
  const { source, target, type, evidenceIds, memo } = value
  if (!validPerson(source) || !validPerson(target) || source === target ||
      !PERSONAL_TYPES.some((item) => item === type) || !Array.isArray(evidenceIds) || typeof memo !== 'string') return null
  return { id: personalRelationId(source, target), source, target, type: type as PersonalRelationType,
    evidenceIds: [...new Set(evidenceIds.filter(validEvidence))].slice(0, 30), memo: memo.slice(0, 1000) }
}
function sanitizeBoard(value: unknown): PersonalBoard {
  if (!isRecord(value)) return { positions: {}, relations: [] }
  const positions: Record<string, BoardPosition> = {}
  if (isRecord(value.positions)) {
    for (const [id, pos] of Object.entries(value.positions)) {
      if (validPerson(id) && isRecord(pos) && typeof pos.x === 'number' && Number.isFinite(pos.x) &&
          typeof pos.y === 'number' && Number.isFinite(pos.y)) positions[id] = clampPosition({ x: pos.x, y: pos.y })
    }
  }
  const relations = new Map<string, PersonalRelation>()
  if (Array.isArray(value.relations)) {
    for (const raw of value.relations.slice(0, 110)) {
      const relation = sanitizeRelation(raw)
      if (relation) relations.set(relation.id, relation)
    }
  }
  return { positions, relations: [...relations.values()].slice(0, 55) }
}

interface RelationStore {
  boards: Record<string, PersonalBoard>
  warnings: Record<string, boolean>
  hydrate: (sid: string) => void
  move: (sid: string, id: string, pos: BoardPosition) => void
  save: (sid: string, relation: PersonalRelation) => boolean
  remove: (sid: string, id: string) => void
  reset: (sid: string) => void
}

export const useRelationStore = create<RelationStore>((set, get) => {
  const persist = (sid: string, board: PersonalBoard) => {
    let warning = false
    try { localStorage.setItem(keyFor(sid), JSON.stringify(board)) } catch { warning = true }
    set((state) => ({ boards: { ...state.boards, [sid]: board }, warnings: { ...state.warnings, [sid]: warning } }))
  }
  return {
    boards: {}, warnings: {},
    hydrate(sid) {
      if (!sid || Object.prototype.hasOwnProperty.call(get().boards, sid)) return
      let board = EMPTY_PERSONAL_BOARD
      let warning = false
      try { board = sanitizeBoard(JSON.parse(localStorage.getItem(keyFor(sid)) ?? 'null')) }
      catch { warning = true }
      set((state) => ({ boards: { ...state.boards, [sid]: board }, warnings: { ...state.warnings, [sid]: warning } }))
    },
    move(sid, id, pos) {
      const board = get().boards[sid]
      if (!board || !validPerson(id) || !Number.isFinite(pos.x) || !Number.isFinite(pos.y)) return
      persist(sid, { ...board, positions: { ...board.positions, [id]: clampPosition(pos) } })
    },
    save(sid, raw) {
      const board = get().boards[sid]
      const relation = sanitizeRelation(raw)
      if (!board || !relation) return false
      const existing = board.relations.some((item) => item.id === relation.id)
      if (!existing && board.relations.length >= 55) return false
      const relations = existing ? board.relations.map((item) => item.id === relation.id ? relation : item) : [...board.relations, relation]
      persist(sid, { ...board, relations })
      return true
    },
    remove(sid, id) {
      const board = get().boards[sid]
      if (board) persist(sid, { ...board, relations: board.relations.filter((item) => item.id !== id) })
    },
    reset(sid) {
      if (get().boards[sid]) persist(sid, { positions: {}, relations: [] })
    },
  }
})
