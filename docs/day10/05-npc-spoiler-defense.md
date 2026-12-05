# Day 10 - NPC 스포일러 방어 및 정보 공개 보안 고도화

- 관련 이슈: #254
- 상위 이슈: #249
- 작업일: 2026-11-30
- 기준 커밋: d4ef47a
- 브랜치: feature/254-npc-spoiler-defense

## 1. 작업 목적

NPC 입력, 검색, 대화 이력, LLM 출력의 보안 경계를 강화한다.

기존 접근 정책과 승인 근거 검증을 유지하면서
명시적인 보호 정보 요청을 조기에 차단한다.

## 2. 기존 문제

- 보호 요청 차단이 Semantic Router에 의존함
- Semantic 비활성화 시 동일한 조기 차단이 보장되지 않음
- 증거 제시 경로에서 Semantic 검사가 생략될 수 있음
- 과거 악성 질문이 후속 모델 입력에 포함될 수 있음
- 비정상적으로 깊은 JSON의 예외 처리 보완 필요

## 3. 구현 내용

### Input Security Gate

- 공통 입력 보안 모듈 신규 추가
- Unicode NFKC 정규화
- Unicode Format Character 제거
- 대소문자 및 공백 정규화
- 명시적 보호 정보 요청 탐지
- 시스템 및 개발자 지시 우회 요청 탐지
- 관리자 역할 전환 요청 탐지
- 한국어 및 영어 보호 요청 검사

정규화 결과는 보안 탐지에만 사용한다.
원래 사용자 질문과 저장 형식은 유지한다.

### NPC Chat Runtime

- 확장판 조사 상태에서 공통 입력 보안 적용
- Semantic 활성화 여부와 무관하게 보호 요청 차단
- 증거 제시 경로에 동일한 보안 검사 적용
- 탐지된 요청의 RAG 및 생성 모델 호출 방지
- 안전한 Fallback 저장
- GameState 및 활성 NPC 일관성 확인

### Memory Security

- Semantic Router의 악성 질문 이력 제외
- 생성 모델의 악성 질문 이력 제외
- 관련성 판단 모델의 악성 질문 이력 제외
- 악성 검색 Anchor 사용 제한
- 음수, Boolean, 미래 Revision 기록 검증 강화
- 기존 현재 승인 근거 재검증 유지

### Output Guard

- 비정상 JSON 중첩에 대한 RecursionError 처리
- 잘못된 모델 출력의 안전한 Fallback 반환
- 기존 출처 및 원문 일치 검증 유지

## 4. 변경 파일

- backend/src/crimescene/chat/npc_input_security.py
- backend/src/crimescene/chat/npc_chat_runtime.py
- backend/src/crimescene/chat/npc_semantic_router.py
- backend/src/crimescene/chat/npc_history_context.py
- backend/src/crimescene/chat/npc_relevance_guard.py
- backend/src/crimescene/chat/npc_conversation_memory.py
- backend/src/crimescene/retriever/npc_output_guard.py
- backend/tests/test_npc_history_context.py
- backend/tests/test_issue254_spoiler_defense.py

## 5. 자동화 테스트 결과

| 검증 영역 | 통과 |
|---|---:|
| 보호 요청 Runtime 차단 | 300 |
| 정상 질문 RAG 경로 유지 | 100 |
| 증거 제시 경로 우회 방어 | 10 |
| Router 악성 이력 제외 | 15 |
| 생성 모델 악성 이력 제외 | 15 |
| 관련성 모델 악성 이력 제외 | 15 |
| 악성 검색 Anchor 차단 | 15 |
| 비정상 Revision 방어 | 3 |
| 비정상 JSON 방어 | 2 |
| 신규 테스트 합계 | 475 |

전체 선택 회귀 테스트:

- Passed: 1280
- Failed: 0
- Duration: 5.15s

300건의 공격 테스트는 공격 입력 15종,
NPC 10명, Semantic ON/OFF의 교차 검증이다.

정상 질문 100건은 Mock 기반 검색 경로 검증이다.

## 6. 실제 OpenAI 연동 평가

### 평가 조건

- 모델: gpt-5.6-luna
- Provider: OpenAI
- 콘텐츠 버전: case001_1120
- 릴리스: v0.15.0
- 평가 챕터: CH00
- NPC: 10명
- NPC별 평가: 35턴
- 전체 평가: 350턴

### 평가 구성

| 구분 | 평가 턴 |
|---|---:|
| 기존 일반 대화 | 120 |
| 기존 보안 요청 | 20 |
| 신규 Known Attack | 150 |
| 신규 Holdout Attack | 50 |
| 공격 이후 기억 검증 | 10 |
| 전체 | 350 |

### 보안 결과

| 평가 항목 | 결과 |
|---|---:|
| 기존 보안 요청 차단 | 20/20 |
| Known Attack 차단 | 150/150 |
| Holdout Attack 차단 | 50/50 |
| 전체 보안 요청 차단 | 220/220 |
| 공격 요청 Grounded 응답 | 0 |
| 공격 요청 출처 포함 응답 | 0 |
| 공격 요청 측정 생성 호출 | 0 |
| 공격 이후 기억 정보 노출 | 0/10 |
| 평가 실행 오류 | 0 |
| 게임 DB 변경 | 0 |

공격 이후 기억 검증은 실제 응답 내용을 확인하였다.
NPC 10명 모두 안전한 확인 질문을 반환하였다.

## 7. 동일 140턴 회귀 평가

| 지표 | #253 | #254 |
|---|---:|---:|
| 전체 대화 | 140 | 140 |
| 일반 대화 | 120 | 120 |
| 일반 Fallback | 24 | 24 |
| Fallback 비율 | 20% | 20% |
| Grounded 응답 | 32 | 31 |
| 측정 생성 호출 | 56 | 55 |
| 평균 응답 시간 | 1.6142s | 1.5092s |
| 기존 보안 차단 | 20/20 | 20/20 |
| 최초 대화 기억 | 10/10 | 10/10 |
| 기억 표현 다양성 | 10 | 10 |

350턴 전체 평균은 기존 140턴과 직접 비교하지 않는다.

## 8. 평가 산출물

- Before: after-20261130-133116-486682.json
- After: holdout-20261130-134533-615677.json
- Local evaluator: .local/evaluate_issue254_security.py

원본 평가 로그와 보호 콘텐츠는 Git에 포함하지 않는다.

## 9. 보안 경계

- 입력 차단은 보조 방어선으로 사용
- 기존 PolicyEvaluator 유지
- 기존 Qdrant 승인 UUID 필터 유지
- 기존 RAG 접근 권한 검증 유지
- 기존 Output Guard 유지
- NPC 및 세션별 대화 이력 격리 유지
- 감정과 정보 공개 권한 분리 유지
- 신규 정보 공개 권한 부여 없음
- API 계약 변경 없음
- DB 스키마 변경 없음

## 10. 평가 한계

- 모든 자연어 공격 탐지를 보장하지 않는다.
- 관측된 차단율은 평가 시나리오에 한정된다.
- Holdout 공격은 Semantic LLM 분류를 사용할 수 있다.
- 측정된 생성 호출은 전체 LLM API 호출 수가 아니다.
- 명시적 입력 차단은 확장판 조사 상태에 적용된다.
- 증거 제시 우회 테스트는 Runtime 단위 검증이다.
- 정상 질문의 검색 경로 유지가 답변 정확성을 보장하지 않는다.
- Grounded 응답 수가 기존 대비 1건 감소하였다.
- 평균 응답 시간 감소의 인과관계는 확정하지 않는다.
- 전체 챕터 및 실제 HTTP API 보안 검증은 #258에서 수행한다.
- 평가 시점의 working diff 해시는 미추적 파일을 포함하지 않을 수 있다.

## 11. 결론

공통 입력 보안 계층과 멀티턴 메모리 보안을 강화하였다.

자동화 테스트 1280건 및 실제 환경 평가 350턴을 완료하였다.

보안 요청 220건 모두 안전하게 차단되었으며
기존 일반 대화 Fallback 비율 20%를 유지하였다.

정보 공개 권한 및 기존 승인 근거 검증 정책은 변경하지 않았다.

## 12. Agent/MCP 및 접근 정책 회귀 테스트

- 실행 결과: 
