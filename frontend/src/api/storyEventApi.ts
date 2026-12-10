import { ApiHttpError, request } from './httpApi'

export interface PendingStoryEvent {
  eventKey: string
  chapter: string
  title: string
  text: string
  hasImage?: boolean
}

/** 챕터 전환 시네마틱 장면인지(서버 eventKey 번호 201~225). 본문·순서는 서버 응답 그대로 쓴다 */
export function isInterludeEvent(event: Pick<PendingStoryEvent, 'eventKey'>): boolean {
  const n = Number(event.eventKey.slice(-3))
  return n >= 201 && n <= 225
}

export interface StoryEventAck {
  eventKey: string
  acknowledged: boolean
  created: boolean
  revision: number
}

function isStoryEvent(value: unknown): value is PendingStoryEvent {
  if (typeof value !== 'object' || value === null) return false

  const event = value as Partial<PendingStoryEvent>

  return (
    typeof event.eventKey === 'string' &&
    /^EVT-CH0[0-4]-[0-9]{3}$/.test(event.eventKey) &&
    typeof event.chapter === 'string' &&
    /^CH0[0-4]$/.test(event.chapter) &&
    event.eventKey.startsWith(`EVT-${event.chapter}-`) &&
    typeof event.title === 'string' &&
    event.title.length > 0 &&
    event.title.length <= 200 &&
    typeof event.text === 'string' &&
    event.text.length > 0 &&
    event.text.length <= 10000 &&
    (
      event.hasImage === undefined ||
      typeof event.hasImage === 'boolean'
    )
  )
}

export async function getPendingStoryEvents(
  sessionId: string,
): Promise<PendingStoryEvent[]> {
  const response = await request<{ items: unknown }>(
    `/games/${encodeURIComponent(sessionId)}/story-events/pending`,
  )

  if (
    !Array.isArray(response.items) ||
    response.items.length > 100 ||
    !response.items.every(isStoryEvent)
  ) {
    throw new Error('스토리 이벤트 응답 형식이 올바르지 않습니다.')
  }

  return response.items
}

export async function acknowledgeStoryEvent(
  sessionId: string,
  eventKey: string,
): Promise<StoryEventAck> {
  if (!/^EVT-CH0[0-4]-[0-9]{3}$/.test(eventKey)) {
    throw new Error('올바르지 않은 이벤트 ID입니다.')
  }

  // 확인 처리는 같은 기록을 여러 번 보내도 결과가 같아서, 요청 과다(429)일 때만 1초 뒤 한 번 다시 보낸다
  const path = `/games/${encodeURIComponent(sessionId)}/story-events/${encodeURIComponent(eventKey)}/ack`
  const response = await request<StoryEventAck>(path, { method: 'POST' }).catch(async (error) => {
    if (!(error instanceof ApiHttpError) || error.status !== 429) throw error
    await new Promise((resolve) => setTimeout(resolve, 1000))
    return request<StoryEventAck>(path, { method: 'POST' })
  })

  if (
    response.acknowledged !== true ||
    response.eventKey !== eventKey ||
    !Number.isSafeInteger(response.revision)
  ) {
    throw new Error('이벤트 확인 응답이 올바르지 않습니다.')
  }

  return response
}

export async function getStoryHistory(
  sessionId: string,
): Promise<PendingStoryEvent[]> {
  const response = await request<{ items: unknown }>(
    `/games/${encodeURIComponent(sessionId)}/story-events/history`,
  )

  if (
    !Array.isArray(response.items) ||
    response.items.length > 100 ||
    !response.items.every(isStoryEvent)
  ) {
    throw new Error('사건 기록 응답 형식이 올바르지 않습니다.')
  }

  return response.items
}
