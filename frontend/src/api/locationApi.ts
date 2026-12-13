import { request } from './httpApi'

export interface LocationActionAccess {
  actionId: string
  available: boolean
  reason?: string | null
}

export interface LocationSpaceAccess {
  id: string
  accessible: boolean
  actions: LocationActionAccess[]
}

export interface LocationAccess extends LocationSpaceAccess {
  subspaces: LocationSpaceAccess[]
}

export interface LocationAccessResponse {
  currentChapter: string
  revision: number
  locations: LocationAccess[]
}

export interface NpcActionAccess {
  actionId: string
  npcId: string
  available: boolean
  acquired: boolean
  needsDialogue: boolean
  selectedNpcMatches: boolean
  chapterMatches: boolean
  reason?: string | null
}

export interface NpcActionAccessResponse {
  currentChapter: string
  revision: number
  selectedNpc?: string | null
  actions: NpcActionAccess[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function isAction(value: unknown): value is LocationActionAccess {
  return (
    isRecord(value) &&
    typeof value.actionId === 'string' &&
    typeof value.available === 'boolean' &&
    (value.reason === undefined ||
      value.reason === null ||
      typeof value.reason === 'string')
  )
}

function isSpace(value: unknown): value is LocationSpaceAccess {
  return (
    isRecord(value) &&
    typeof value.id === 'string' &&
    typeof value.accessible === 'boolean' &&
    Array.isArray(value.actions) &&
    value.actions.every(isAction)
  )
}

function isLocation(value: unknown): value is LocationAccess {
  return (
    isRecord(value) &&
    isSpace(value) &&
    Array.isArray(value.subspaces) &&
    value.subspaces.every(isSpace)
  )
}

function isLocationResponse(value: unknown): value is LocationAccessResponse {
  return (
    isRecord(value) &&
    typeof value.currentChapter === 'string' &&
    typeof value.revision === 'number' &&
    Number.isInteger(value.revision) &&
    value.revision >= 0 &&
    Array.isArray(value.locations) &&
    value.locations.every(isLocation)
  )
}

function isNpcAction(value: unknown): value is NpcActionAccess {
  return (
    isRecord(value) &&
    typeof value.actionId === 'string' &&
    typeof value.npcId === 'string' &&
    typeof value.available === 'boolean' &&
    typeof value.acquired === 'boolean' &&
    typeof value.needsDialogue === 'boolean' &&
    typeof value.selectedNpcMatches === 'boolean' &&
    typeof value.chapterMatches === 'boolean' &&
    (value.reason === undefined ||
      value.reason === null ||
      typeof value.reason === 'string')
  )
}

function isNpcActionResponse(value: unknown): value is NpcActionAccessResponse {
  return (
    isRecord(value) &&
    typeof value.currentChapter === 'string' &&
    typeof value.revision === 'number' &&
    Number.isInteger(value.revision) &&
    value.revision >= 0 &&
    (value.selectedNpc === undefined ||
      value.selectedNpc === null ||
      typeof value.selectedNpc === 'string') &&
    Array.isArray(value.actions) &&
    value.actions.every(isNpcAction)
  )
}

export async function getLocations(
  sessionId: string,
): Promise<LocationAccessResponse> {
  const result = await request<unknown>(
    `/games/${encodeURIComponent(sessionId)}/locations`,
    {
      method: 'GET',
      cache: 'no-store',
    },
  )

  if (!isLocationResponse(result)) {
    throw new Error('장소 접근 권한 응답 형식이 올바르지 않습니다.')
  }

  return result
}

export async function getNpcActions(
  sessionId: string,
): Promise<NpcActionAccessResponse> {
  const result = await request<unknown>(
    `/games/${encodeURIComponent(sessionId)}/npc-actions`,
    {
      method: 'GET',
      cache: 'no-store',
    },
  )

  if (!isNpcActionResponse(result)) {
    throw new Error('NPC 조사 접근 권한 응답 형식이 올바르지 않습니다.')
  }

  return result
}
