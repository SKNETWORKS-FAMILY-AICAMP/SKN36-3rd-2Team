// 면담 중 「관련 자료 확인」 버튼. 팀장 합의(가): 인물을 선택한 뒤 서버 조사 동작을 부른다.
// 여기에는 동작 이름과 챕터만 둔다. 증거 조건은 서버가 판정하고, 버튼 문구로 내용을 드러내지 않는다.
export const NPC_ACTIONS: Record<string, { actionId: string; chapter: string }> = {
  C05: { actionId: 'inspect-e15-a', chapter: 'CH02' },
  C09: { actionId: 'inspect-e16-a', chapter: 'CH02' },
  C04: { actionId: 'inspect-e22-a', chapter: 'CH03' },
  C06: { actionId: 'inspect-e28-a', chapter: 'CH03' },
}

/** 퍼즐 정답 뒤 받는 회계 자료 조사 동작 */
export const FUND_GAP_RECORD_ACTION = 'inspect-e17-a'