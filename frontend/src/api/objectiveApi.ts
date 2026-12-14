import { request } from './httpApi'

export interface ObjectiveItem {
  objectiveId: string
  status: string
  // 이전 서버 및 Mock 응답과의 호환성을 위해 선택 필드로 처리합니다.
  chapter?: string
  title?: string
  description?: string
}

export async function getObjectives(
  sessionId: string,
): Promise<ObjectiveItem[]> {
  const response = await request<{ items: ObjectiveItem[] }>(
    `/games/${encodeURIComponent(sessionId)}/objectives`,
  )
  // 서버가 공개한 진행 중/완료 목표만 표시합니다. 잠긴 목표는 노출하지 않습니다.
  return response.items.filter((item) => {
    const status = objectiveStatusLabel(item.status)
    return status === '진행 중' || status === '완료'
  })
}

/** 서버가 정렬해 준 ACTIVE 목표 중 현재 챕터의 첫 목표를 선택합니다. */
export function currentObjective(items: ObjectiveItem[], chapter?: string | null): ObjectiveItem | null {
  const active = items.filter((item) => objectiveStatusLabel(item.status) === '진행 중')
  if (!active.length) return null
  return (chapter ? active.find((item) => item.chapter === chapter) : undefined) ?? active[0]
}

// 서버 제공 문구만 사용하며, 이전 응답에는 스포일러 없는 기본값을 사용합니다.
export function objectiveTitle(item: ObjectiveItem): string {
  return item.title?.trim() || '수사 목표'
}

export function objectiveDescription(item: ObjectiveItem): string {
  return item.description?.trim() || '현재 공개된 자료와 인물을 조사하세요.'
}

export function objectiveStatusLabel(status: string): string {
  switch (status.toUpperCase()) {
    case 'ACTIVE':
    case 'IN_PROGRESS':
    case 'AVAILABLE':
    case 'UNLOCKED':
      return '진행 중'
    case 'COMPLETE':
    case 'COMPLETED':
    case 'DONE':
      return '완료'
    default:
      return status
  }
}
