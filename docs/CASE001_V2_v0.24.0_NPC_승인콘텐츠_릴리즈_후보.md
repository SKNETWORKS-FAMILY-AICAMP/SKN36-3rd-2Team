# CASE-001 V2 — v0.24.0 NPC 승인 콘텐츠 릴리즈 후보

상태: 후보 설계만 작성. 운영 manifest·v0.23.0 원본·private source를 변경하지 않는다.

## 확인된 v0.23.0 기준

- Expanded release: `v0.23.0`
- Source content: `case001_1120-v0.20.0` 상속
- 승인 증거: 28개
- 미승인: E07, E30
- 대화 모드: enabled
- 명시적 승인 응답: 26개
- 승인 NPC 획득 계약: 1개
- E03~E06: 승인 acquisition route 각 1개
- E07: 승인 route 없음

위 수치는 제공된 AWS 읽기 전용 검증 결과를 기록한 것이며, 실제 브라우저 획득 성공 수치가 아니다.

## 후보 계약 구조

새 응답은 아래 구조를 모두 채우고 독립적인 source hash 및 콘텐츠 리뷰를 통과한 경우에만 manifest 후보가 된다.

```json
{
  "card_id": "private-review-required",
  "character_id": "Cxx",
  "intent": "approved-intent-key",
  "text": "private-approved-text",
  "policy": {
    "required_evidence": [],
    "required_presentations": [],
    "required_flags": [],
    "required_ending": null,
    "required_topics": [],
    "required_disclosed_cards": [],
    "required_character": "Cxx",
    "required_npc_stage": null
  },
  "chapters": ["CH01"],
  "max_stage": 1,
  "mandatory": false,
  "source_sha256": "review-required",
  "text_sha256": "review-required"
}
```

실제 답변 원문, private card ID, 사건 진실은 이 후보 문서에 기록하지 않는다.

## 응답 확장 검토 영역

각 영역은 기존 승인 카드에 근거가 있을 때만 후보로 올린다. 표현 변형은 하나의 intent를 재사용하며, 같은 사실을 문장만 바꿔 중복 계약으로 만들지 않는다.

| 영역 | 후보 intent 키 | 필수 검토 |
|---|---|---|
| 관계 | `RELATIONSHIP` | 기존 관계 승인 카드와 NPC stage |
| 업무·역할 | `WORK_CONTEXT` | 공개 가능한 역할과 chapter |
| 사건 당일 일정·위치 | `ALIBI` | 2026 시점, 날짜·시각 grounding |
| 동행인·마지막 접촉 | `ALIBI_FOLLOW_UP` | 기존 알리바이 카드와 후속 질문 |
| 과거 학생·상담·학적 기록 | `HISTORICAL_RECORD` | 2016 시점과 대상 분리 |
| 현재 사건 기록 | `CURRENT_CASE_RECORD` | 2026 사건 문맥 분리 |
| 증거 설명 | `EVIDENCE_EXPLANATION` | 실제 첨부 evidence ID와 source |
| 증거 제공 요청 | `EVIDENCE_REQUEST` | 설명과 지급 권한 분리 |
| 이전 진술 재확인 | `FOLLOW_UP_REVIEW` | 공개된 대화·제시 이력만 재사용 |
| 확인 가능한 한계 | `DISCLOSURE_LIMIT` | 보호 콘텐츠·미승인 사실 차단 |
| 감사·회계 기록(C10 후보) | `AUDIT_RECORD` | E26 Section A 승인 범위만 검토 |
| 파일 변경·삭제 기록(C10 후보) | `FILE_CHANGE_RECORD` | 보호 구간과 독립 source 검토 |

위 intent 키는 후보 설계명이며 현재 v0.23.0 runtime에서 허용된 계약이 아니다.

## NPC별 후보 우선순위

현재 승인 응답이 이미 있는 영역은 표현 변형과 문맥 분리부터 검토하고, 승인 카드가 없는 영역은 콘텐츠 후보로만 기록한다.

- C01: 관계, 사건 당일 일정, E01/E20 이후 후속 질문
- C02: 위치, 동행인, E28/E29 이후 재면담
- C03: 시설·이동·발견 정황
- C04: 관계, CCTV 중단, E04/E22 증거 설명
- C05: 과거 상담과 현재 사건 상태의 연도·대상 분리, E15 후속
- C06: 알리바이, 동행·거래 자료와 알리바이 질문의 불일치 처리, E28 후속
- C07: 학생회·과거 기록, 승인된 E19 획득 계약
- C08: 학적 변경, E14/E16/E18 공식 면담
- C09: 영상·촬영·앨범 자료 유형 분리
- C10: 현재 승인 범위는 ALIBI/RELATIONSHIP만 확인됨. 감사·회계 영역은 신규 승인 후보로만 분리.

## E03~E06 대화 연계 후보

E03~E06은 AWS 정적 계약에서 각 1개 acquisition route가 확인되었지만, 실제 대화 지급 성공은 검증되지 않았다. 다음 후보 계약을 추가하기 전에 관련 NPC, 승인 카드, 질문 intent, 선행 증거, 제시 이력, NPC stage, grounded reply를 모두 확인해야 한다.

일반 인사·관련 없는 질문·단순 증거 첨부만으로는 획득 이벤트를 발생시키지 않는다. 직접 조사 route가 승인된 증거는 기존 route를 유지한다.

## E07 검토

E07은 현재 미승인이고 route가 없다. 후보 검토 자료에는 다음 메타데이터만 수집한다.

- 기존 제목·보유 NPC·점수
- 기존 선행 조건과 presentation
- 보호 콘텐츠 중복 여부
- E30과의 정책 관계
- 예상 수집률 영향
- 공개 가능 범위와 별도 승인 필요 여부

원문이 private source에 없으면 후보 상태를 `BLOCKED`로 유지하며 자동 공개하지 않는다.

## C10 감사 후보

C10의 현재 승인 intent는 ALIBI와 RELATIONSHIP뿐이다. 다음 질문은 코드 오류인지 승인 콘텐츠 부재인지 private contract audit에서 분리 판정한다.

- 재단 자료·회계 기록을 확인했는지
- 회계 기록의 이상 여부
- 파일 삭제 감사 로그 설명
- 파일 변경·삭제 이력
- 자료가 의미하는 사실
- 추가로 확인할 기록

승인 카드·응답·E26 Section A policy가 모두 존재할 때만 `AUDIT_RECORD` 또는 `FILE_CHANGE_RECORD` 후보를 만든다. E26 Section B나 실제 사건 진실은 후보에 포함하지 않는다.

## 검증 게이트

1. private source 원문과 source hash 확인
2. manifest checksum 및 inherited source version 확인
3. intent·policy·chapter·stage schema 검증
4. evidence/presentation dependency가 승인 목록의 부분집합인지 검증
5. 기존 응답과 모순·중복 검사
6. 2016/2026 질문 분리 및 잘못된 연도 답변 거부 테스트
7. 첨부 evidence와 질문 참조 불일치 테스트
8. E26/E30 보호 정책 테스트
9. 신규 세션·기존 세션 호환성 테스트
10. spoiler inspection 및 롤백 manifest 생성

## 릴리즈 결정

- v0.23.0 원본 직접 수정: 금지
- v0.24.0 후보 manifest: 승인 검토 후 별도 생성
- 운영 적용: 사용자 승인 전 금지
- 코드만으로 해결 가능한 legacy refresh·temporal grounding 오류: 별도 코드 변경으로 검증
- 신규 사실·E07 공개·C10 감사 답변: 콘텐츠 승인 없이는 `BLOCKED`
