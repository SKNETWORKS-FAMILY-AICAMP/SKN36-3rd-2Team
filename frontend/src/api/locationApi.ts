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