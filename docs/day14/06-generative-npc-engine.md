# B-17. Generative NPC Dialogue Engine

## 개발 목적

기존 원문 인용 중심 NPC를 승인된 사건 데이터를 종합하여
자연스러운 대화를 생성하는 RAG 기반 NPC로 확장한다.

## 주요 구현

- Hybrid RAG 및 전체 인가 지식 Catalog Scan
- OpenAI 기반 다중 근거 자연어 합성
- 주장 구간별 원문 및 출처 검증
- 별도 LLM 호출을 통한 의미 기반 검증
- 최초 보존 대화 및 최근 8개 대화 활용
- 캐릭터 페르소나 및 감정 상태 연동
- HMAC-SHA256 기반 생성형 답변 저장 검증
- SQLite 원자적 저장 및 대화 기록 복원
- 세션 단위 Canary 활성화
- 기존 NPC 엔진 및 프론트엔드 API 호환성 유지

## 실행 설정

- CRIMESCENE_ENABLE_GENERATIVE_NPC: 기본 false
- CRIMESCENE_GENERATIVE_NPC_TEST_SESSION: 테스트 세션 제한
- CRIMESCENE_NPC_DISPLAY_SIGNING_KEY: 서버 전용 서명 키

서명 키는 소스 코드와 Git에 저장하지 않는다.

## 회귀 테스트

| 단계 | 결과 |
|---|---:|
| A. Catalog Scan | 159 passed |
| B. Generative Synthesis | 150 passed |
| C. Semantic Validator | 191 passed |
| D. Runtime Integration | 215 passed |
| F. Security Regression | 284 passed |

테스트 범위는 일부 중복되므로 결과를 합산하지 않는다.

## 보안

- 기존 PolicyEvaluator 유지
- 다른 NPC 및 미해금 지식 접근 제한
- 승인되지 않은 출처 차단
- 생성 답변 의미 검증
- 검증 실패 시 안전한 응답 반환
- 정답 원장 및 E30 공개 정책 유지
- 세션 간 서명 재사용 방지

## 제한 사항

- 실제 OpenAI 생성 및 의미 검증 성능은 AWS에서 평가한다.
- 의미 검증 모델의 오판 가능성이 존재한다.
- 기존 증거 제시 및 일부 안전 대화 경로는 유지한다.
- 생성형 엔진 비활성화 상태로 먼저 배포한다.
- 전체 서비스 활성화 전 Canary 검증을 수행한다.
- 서명 키 변경 또는 이전 코드 롤백 시 생성형 대화 복원이 제한될 수 있다.

## 완료 기준

실제 자유 질문에 대한 자연스러운 응답,
다중 근거 종합, 대화 맥락 유지, 캐릭터 일관성,
스포일러 방어를 종합적으로 평가한다.
