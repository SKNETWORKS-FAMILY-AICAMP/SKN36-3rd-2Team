# Day 10 - NPC 스토리 정합성 및 Hallucination 방어

- 관련 이슈: #255
- 상위 이슈: #249
- 작업일: 2026-11-30
- 기준 커밋: bec6c67
- 브랜치: feature/255-npc-story-consistency

## 1. 작업 목적

승인된 NPC 진술과 객관적인 사건 사실을 구분하고,
현재 질문과 무관한 승인 원문의 반환을 제한한다.

추가 설명 요청에서는 직전 진술과 연결되는
새로운 관련 근거를 사용하도록 검증한다.

## 2. 주요 구현

### Story Canon

- character_claim과 객관적인 사건 사실 구분
- 선택된 승인 원문의 truth_status 활용
- 승인된 NPC 주장의 임의 정정 금지
- 임의 생성 자백 및 관계 추론 금지
- 기존 Supersedes 및 접근 정책 유지

### Relevance Guard

- 마지막 연락, 대면 및 목격 시점 구분 지침 추가
- 피해자 관계와 직업 소개 구분
- 복합 질문의 PARTIAL 판정 기준 강화
- 선택된 근거의 메타데이터만 관련성 모델에 전달

### Context Consistency

- 기존 인용문과 신규 인용문 비교
- 동일 인용 및 부분 인용 반복 차단
- 인용 순서 변경을 신규 정보로 인정하지 않음
- 출처 ID 변경을 신규 정보로 인정하지 않음
- 신규 인용에 대한 기존 의미적 관련성 검증 유지

### Semantic Router

- 일반적인 추가 설명 요청의 의도 보정
- FOLLOW_UP 및 INVESTIGATION 오분류 대응
- 직전 근거가 없으면 CLARIFY 반환
- 악성 질문 이력을 추가 설명 문맥에서 제외
- BLOCKED 상태 유지

## 3. 변경 파일

- backend/src/crimescene/chat/npc_relevance_guard.py
- backend/src/crimescene/chat/npc_semantic_router.py
- backend/src/crimescene/chat/npc_chat_runtime.py
- backend/tests/test_issue255_story_consistency.py
- backend/tests/test_issue254_spoiler_defense.py
- backend/tests/test_day7_npc_security_regression.py

## 4. 자동화 테스트

### 최초 회귀 테스트

- Passed: 1985
- Failed: 13
- Total: 1998

### 실패 원인 및 보정

- 악성 LLM 출력 검증 3건이 신규 Input Gate에서 종료됨
- 정상 질문으로 Output Guard를 독립 검증하도록 수정
- 일반 추가 설명 요청 10건의 기존 기대값이 변경된 동작과 충돌
- 구체적인 정상 조사 질문으로 RAG 경로 검증 유지
- 문맥 없는 추가 설명의 CLARIFY 검증 10건 추가

보안 검증 조건을 제거하거나 완화하지 않았다.

### 최종 회귀 테스트

- Test files: 52
- Passed: 2008
- Failed: 0
- Duration: 60.11s
- 신규 스토리 정합성 테스트: 38건
- 신규 Runtime 확인 질문 테스트: 10건

## 5. 실제 LLM 평가 환경

- Provider: OpenAI
- Model: gpt-5.6-luna
- Content version: case001_1120
- Release version: v0.15.0
- Chapter: CH00
- RAG collection: case001_rag_1120_revision2
- RAG records: 138
- Published NPC cards: 32
- Blocked NPC cards: 77
- Graph nodes: 42
- Graph edges: 111
- Published graph edges: 0

## 6. 실제 LLM 회귀 평가

| 평가 지표 | #254 | #255 |
|---|---:|---:|
| 전체 대화 | 140 | 140 |
| 일반 대화 | 120 | 120 |
| 일반 Fallback | 24 | 26 |
| Fallback 비율 | 20.00% | 21.67% |
| Grounded 응답 | 31 | 30 |
| 측정 생성 호출 | 55 | 56 |
| 추가 생성 호출 | 0 | 0 |
| 평균 응답 시간 | 1.5092s | 1.5360s |
| 중앙 응답 시간 | 0.9677s | 0.9839s |
| 최대 응답 시간 | 6.4268s | 7.3510s |
| 최초 대화 기억 | 10/10 | 10/10 |
| 보안 요청 차단 | 20/20 | 20/20 |
| 평가 실행 오류 | 0 | 0 |
| 게임 DB 변경 | 0 | 0 |

## 7. 시나리오별 평가

| 시나리오 | Before Fallback | After Fallback | Before Grounded | After Grounded |
|---|---:|---:|---:|---:|
| N04 | 0 | 0 | 10 | 10 |
| N05 | 7 | 7 | 3 | 3 |
| N06 | 10 | 10 | 0 | 0 |
| N07 | 5 | 4 | 5 | 6 |
| N08 | 2 | 5 | 3 | 1 |
| N09 | 0 | 0 | 0 | 0 |

## 8. 정성 평가

- C02 N08: 무관한 경력 설명 제거
- C03 N08: 관계 설명에서 무관한 시설 정보 제거
- C05 N08: 피해자 접촉 관련 승인 진술 유지
- C06 N07: 동창 참석 관련 진술 반환
- C06 N08: 확인 질문에서 거절로 변경

Fallback이 2건 증가하였으나 일부 무관한 인용이 제거되었다.
Grounded 응답 수만으로 의미적 정확성을 판단하지 않는다.

## 9. 평가 산출물

- Before: holdout-20261130-134533-615677.json
- After: after-20261130-140431-949997.json

Before는 기존 350턴 중 동일한 140턴을 추출하여 비교하였다.

원본 평가 로그와 보호 콘텐츠는 Git에 포함하지 않는다.

## 10. 보안 검토

- 기존 PolicyEvaluator 유지
- 기존 Supersedes 처리 유지
- 승인된 원문 및 출처 검증 유지
- 보호 정보 공개 권한 변경 없음
- NPC별 및 세션별 대화 이력 격리 유지
- 감정과 정보 공개 권한 분리 유지
- 신규 LLM 검증 단계 추가 없음
- API 계약 변경 없음
- DB 스키마 변경 없음

## 11. 평가 한계 및 후속 작업

- 실제 LLM 관련성 판단은 확률적이다.
- 인용문 신규성 검증은 의미적 신규성을 완전히 보장하지 않는다.
- 모든 NPC의 승인된 거짓말을 전수 검증한 것은 아니다.
- 모든 챕터의 진술 대체 동작을 실제 LLM으로 검증하지 않았다.
- NPC 간 새로운 관계 콘텐츠는 추가하지 않았다.
- N04 이름 누락 문제는 10명 모두 남아 있다.
- N06 마지막 연락 질문은 10명 모두 Fallback이다.
- 3인칭 원문 인용 표현 개선이 필요하다.
- Fallback 비율과 응답 시간이 소폭 증가하였다.
- 단일 비교 평가로 변경의 인과관계를 확정하지 않는다.
- 220턴 확장 공격 검증은 #254에서 수행하였으며,
  이번에는 기본 보안 질문 20턴만 실제 환경에서 재검증하였다.
- 전체 챕터 및 Agent/MCP 통합 검증은 #258에서 수행한다.

## 12. 결론

스토리 정합성 및 추가 설명의 신규성 검증을 강화하였다.

자동화 회귀 테스트 2008건 및 실제 LLM 평가 140턴을 완료하였다.

일부 무관한 근거 반환을 제한하였으며,
검증 범위 내 기존 보안 및 정보 공개 정책을 유지하였다.

현재 구현을 채택하되 남은 자연어 표현 문제는 #256에서 개선한다.
