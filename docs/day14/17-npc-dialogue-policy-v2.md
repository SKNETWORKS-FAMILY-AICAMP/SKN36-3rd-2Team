# NPC Dialogue Policy V2

- Date: 2026-12-03
- Project: CASE-001 마지막 기록: 졸업하지 못한 밤
- Base commit: cc0e8b5
- Target release: v0.17.0
- Status: LOCAL VALIDATED / STAGING PENDING

## 1. 개발 목적

기존 NPC의 과도한 응답 거절과 일상 대화 중
사건 조사 문맥으로 전환되는 문제를 개선한다.

사건 정보 접근 제어와 증거 획득 조건은 유지하면서
근거 기반 생성형 대화의 응답 범위를 확대한다.

## 2. 주요 변경 사항

| 구성 | 변경 내용 |
|---|---|
| Question Normalization | 관계 및 상대 날짜 질문 정규화 |
| Semantic Router | 일상, 조사, 후속 질문 분류 개선 |
| Fast Path | 명확한 일상 및 추가 설명 요청 분류 |
| Smalltalk Release | 별도 승인 콘텐츠 유형 지원 |
| RAG Context Scope | 일상과 사건 조사 근거 분리 |
| Follow-up Context | 직전 Smalltalk 출처 범위 유지 |
| Shared Evidence | 수집한 증거의 비교 전용 문맥 제공 |
| Generative Synthesis | 승인 근거 기반 자연어 응답 |
| Output Validator | 부분 답변의 독립 재검증 |
| Dynamic Persona | 캐릭터 말투와 질문 의도 반영 |

## 3. 처리 구조

```mermaid
flowchart TD
    A[Player Question] --> B[Security Gate]
    B --> C[Semantic Router]
    C --> D[Personal Context]
    C --> E[Investigation Context]
    C --> F[Follow-up Context]
    C --> G[Safe Social Reply]
    D --> H[Authorized Hybrid RAG]
    E --> H
    F --> H
    H --> I[Generative Synthesis]
    I --> J[Independent Validation]
    J -->|Accepted| K[Verified Reply]
    J -->|Rejected| L[Safe Fallback]
    K --> M[Verified Session History]
```

## 4. 보안 및 접근 제어

- 현재 NPC와 GameState의 접근 권한을 재검증한다.
- 과거 대화 기록을 새로운 공개 권한으로 사용하지 않는다.
- 미승인 콘텐츠와 다른 NPC의 전용 정보를 차단한다.
- 보호 증거 및 정답 원장의 접근 제한을 유지한다.
- 증거 비교는 접근 가능한 수집 증거로 제한한다.
- 비교 전용 답변은 게임 진행 상태를 변경하지 않는다.
- 부분 답변도 기존 승인 근거에 대해 재검증한다.
- 검증 실패 시 안전한 Fallback을 반환한다.

## 5. 콘텐츠 확대

| 유형 | v0.16.0 | v0.17.0 |
|---|---:|---:|
| Knowledge | 32 | 33 |
| Smalltalk | 0 | 39 |
| 합계 | 32 | 72 |

승인 콘텐츠를 2.25배 확대했다.

기존 RAG revision2의 138개 레코드를 재사용하며
Django 승인 및 릴리즈 바인딩을 검증했다.

## 6. Feature Flags

- CRIMESCENE_ENABLE_GENERATIVE_NPC
- CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE
- CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH

Fast Path 비활성화 시 기존 LLM 분류 경로를 유지한다.
실제 AWS 환경의 활성화 여부는 배포 시 별도로 확인한다.
