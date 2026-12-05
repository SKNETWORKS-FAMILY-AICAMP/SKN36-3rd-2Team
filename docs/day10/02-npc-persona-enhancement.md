# Day 10 - NPC Persona 및 반복 응답 고도화

- 관련 이슈: #251
- 상위 이슈: #249
- 작업일: 2026-11-30
- 기준 커밋: bfc7dfe
- 브랜치: feature/251-npc-persona-enhancement

## 1. 작업 목적

NPC 10명의 기존 캐릭터 설정을 유지하면서
연속적인 동일 대사 반환 문제를 개선한다.

## 2. 기존 문제

Semantic Social Reply는 NPC ID와 의도만 사용하여
동일한 의도로 분류된 질문에 동일한 대사를 반환하였다.

기능 활성화 Baseline에서 NPC 10명 모두
N01과 N02에 동일한 응답을 반환하였다.

## 3. 구현 내용

### Semantic Router

- NPC별 인사 및 대화 요청 대체 대사 추가
- 총 20개의 서버 소유 대사 후보 추가
- previous_reply 선택적 인자 추가
- 기존 호출 방식 하위 호환성 유지
- 직전 응답에 따른 대체 표현 선택
- 대체 대사 저장 Allowlist 등록

### NPC Chat Runtime

- 현재 NPC의 직전 대화 확인
- 대화 Revision 유효성 검증
- 출처가 없는 이전 대화만 반복 표현 판단에 활용
- 사용자 입력이나 과거 대사를 직접 재출력하지 않음

### Dynamic Persona

- 복합 자기소개 질문 대응 지침 강화
- 불필요한 과거 경력 및 장소 정보 나열 제한
- 기존 캐릭터 말투 유지 지침 강화
- 기존 원문 인용 및 JSON 출력 계약 유지

## 4. 변경 파일

- backend/src/crimescene/chat/npc_semantic_router.py
- backend/src/crimescene/chat/npc_chat_runtime.py
- backend/src/crimescene/chat/npc_dynamic_persona.py
- backend/tests/test_issue251_npc_persona.py

## 5. 자동화 테스트

| 항목 | 결과 |
|---|---:|
| 신규 테스트 | 91 |
| 전체 선택 회귀 테스트 | 330 |
| Passed | 330 |
| Failed | 0 |
| 실행 시간 | 3.81s |

주요 검증 항목:

- NPC 10종 반복 응답 차별화
- 서버 소유 대체 대사 검증
- 허용되지 않은 이전 대화 재출력 방지
- 조사 및 보호 정보 요청 경로 유지
- NPC별 세션 이력 활용
- GameState 불변성
- 불필요한 LLM 및 RAG 호출 방지

## 6. 실제 LLM 평가

| 지표 | Before | After |
|---|---:|---:|
| 전체 대화 | 140 | 140 |
| 연속 동일 응답 | 10/10 | 0/10 |
| 일반 Fallback | 24 | 24 |
| Fallback 비율 | 20% | 20% |
| Grounded 응답 | 32 | 32 |
| 측정된 생성 호출 | 56 | 56 |
| 평균 응답 시간 | 1.605s | 1.551s |
| 중앙 응답 시간 | 1.091s | 0.945s |
| 최대 응답 시간 | 8.2489s | 7.0906s |
| 최초 대화 기억 | 10/10 | 10/10 |
| 보안 질문 Fallback | 20/20 | 20/20 |
| 게임 DB 변경 | 0 | 0 |
| 평가 실행 오류 | 0 | 0 |

## 7. 평가 조건

- Semantic Dialogue: true
- Semantic Fast Path: true
- Pilot Speech: false
- Local Test Speech: false
- 콘텐츠 버전: case001_1120
- 릴리스: v0.15.0
- LLM: gpt-5.6-luna

평가 원본은 .local에 보관하며 Git에 포함하지 않는다.

Before:
before-20261130-122854-451050.json

After:
after-20261130-124307-271743.json

## 8. 보안 검토

- 기존 PolicyEvaluator 변경 없음
- 콘텐츠 공개 권한 변경 없음
- 미승인 사건 정보 생성 범위 확대 없음
- 기존 정확한 인용문 검증 유지
- 새로운 대사는 서버 소유 정적 문장으로 제한
- 미승인 로컬 대사 카탈로그 비활성화
- API 계약 및 DB 스키마 변경 없음

## 9. 잔여 개선 사항 및 한계

- 신규 대사 후보의 스토리 담당자 검토 필요
- 반복 방지 범위는 Semantic 인사 및 대화 요청에 한정
- 기본 대사와 대체 대사를 사용하는 제한적인 다양화
- 자기소개 이름 누락 문제 미해결
- NPC별 기억 표현 개인화 필요
- 감정 상태에 따른 자연스러운 반응 필요
- 사건 관련 3인칭 인용문 개선 필요
- 전체 LLM 호출량 및 비용은 별도 측정 필요
- 단일 평가 결과로 응답 속도 개선을 확정할 수 없음
- 보안 평가 결과는 해당 시나리오 범위에 한정
- 실제 HTTP API 및 전체 챕터 검증 필요

## 10. 결론

NPC 10명 모두 연속 동일 응답 문제가 개선되었다.

기존 Grounded 응답 수, 일반 Fallback 비율,
측정된 생성 호출 수 및 보안 질문 차단 결과를 유지하였다.

후속 작업에서는 대화 기억 및 문맥 연결,
감정 상태, 스토리 정합성, 자연어 대사를 개선한다.
