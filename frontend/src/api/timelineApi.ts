import { ApiHttpError, request } from './httpApi'

// 타임라인(GET /timeline, 팀장 계약 11/28). 플레이어가 알게 된 항목만 서버가 준다.
// isContradiction은 받지 않는다: 모순 표시는 플레이어가 직접 하고, 서버 값은 화면·판정에 쓰지 않는다.

export interface TimelineItem {
  id: string
  /** 문서에 명시된 발생 시각 (사건의 진실을 확정하지 않음) */
  occurredAt?: string | null
  /** 공개 문서에 기재된 날짜/시각. 실제 발생을 단정하지 않는다. */
  recordedAt?: string | null
  /** 날짜가 없는 시각끼리만 정렬할 때 사용 */
  clockTime?: string | null
  timeKind?: 'EVENT' | 'PLANNED' | 'RECORDED' | null
  /** 화면에 보이는 시각 */
  timeLabel?: string | null
  title: string
  description?: string | null
  /** 이 항목을 알게 된 revision. 마지막으로 본 revision보다 크면 「새로 알게 됨」 */
  discoveredRevision: number
  /** 이 항목의 근거 증거 ID. 서버가 플레이어가 확보한 것만 준다 */
  sourceIds?: string[]
  /** 이 항목을 알게 된 챕터 */
  chapterId?: string | null
}

export interface Timeline {
  revision: number
  contradictionMarkingAvailable: boolean
  /** 배열 순서 = 발견 순 */
  items: TimelineItem[]
}

/** 서버에 아직 타임라인이 없으면(404) null */
export async function getTimeline(sessionId: string): Promise<Timeline | null> {
  try {
    return await request<Timeline>(`/games/${encodeURIComponent(sessionId)}/timeline`)
  } catch (e) {
    if (e instanceof ApiHttpError && e.status === 404) return null
    throw e
  }
}
