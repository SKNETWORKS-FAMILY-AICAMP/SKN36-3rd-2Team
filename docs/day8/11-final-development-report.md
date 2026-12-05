# Day 8 - 백엔드 개발 및 평가 종합 보고서

## 1. 개발 범위

기존 AI 추리 게임을 확장 콘텐츠 기반 서비스로 개선하였다.

핵심 개발 영역:

- Django 콘텐츠 관리
- Multi-Agent 역할 분리
- MCP 도구 연동
- Hybrid RAG
- NPC 자연어 응답 개선
- 챕터 및 증거 기반 진행
- 게임 상태 영속성 및 접근 권한
- API 통합 및 배포 준비

## 2. Day8 작업

| 이슈 | 산출물 |
|---|---|
| #178 | NPC 대화 A/B 평가 |
| #179 | Hybrid RAG 최적화 |
| #180 | Multi-Agent 및 MCP 최적화 |
| #181 | AI 보안 검증 |
| #182 | 자연 플레이 E2E |
| #183 | 전체 서비스 통합 검증 |
| #184 | API 계약 |
| #185 | 배포 준비 |

이슈별 미완료 운영 조건은 별도 추적한다.

## 3. 테스트 결과

| 검증 단계 | Passed | Skipped |
|---|---:|---:|
| Day5 | 2020 | 9 |
| Day6 외부 서비스 포함 | 2244 | 0 |
| Day9 기준선 | 3267 | 26 |
| #179 | 3411 | 26 |
| #180 | 3444 | 26 |
| #181 | 3529 | 26 |
| #182 | 3556 | 26 |
| #183 외부 서비스 포함 | 3581 | 1 |
| #185 기본 회귀 | 3574 | 26 |

#185의 기본 회귀 테스트에는 신규 Health 및 CORS
테스트 18건이 포함된다.

#183과 #185의 opt-in 조건은 다르다.
두 결과를 합산하여 통과 건수를 부풀리지 않는다.

```mermaid
xychart-beta
    title "Backend Regression Tests"
    x-axis ["Day5", "Day6", "Day9", "#179", "#180", "#181", "#182", "#185"]
    y-axis "Passed" 0 --> 4000
    bar [2020, 2244, 3267, 3411, 3444, 3529, 3556, 3574]
```

## 4. NPC 대화 평가

NPC A/B 및 후속 확장 평가를 진행하였다.

기존 Baseline과 개선 모델의 응답 지연시간,
Fallback, 근거 응답 및 보안 차단 여부를 비교하였다.

평가 조건과 질문 집합별 결과는 다음 문서를 따른다.

- [NPC A/B 평가](01-npc-dialogue-ab-evaluation.md)
- [Hybrid RAG 및 확장 대화 평가](02-hybrid-rag-evaluation.md)

로컬 Fixture 기반 평가 결과를
독립적인 사용자 만족도 평가로 해석하지 않는다.

## 5. 검색 성능

Dense, BM25, Graph 및 Hybrid 검색을 비교하였다.

검색 평가 지표:

- Recall@5
- Recall@10
- MRR@10
- nDCG@10

확장판 검색의 승인 범위 및 공개 Graph Edge 제한을
검색 지표와 함께 해석해야 한다.

상세 평가 수치는 02-hybrid-rag-evaluation.md를 참고한다.

## 6. Multi-Agent 및 MCP

- Deduction 및 Hint 읽기 전용 처리
- Agent 간 협업 API
- MCP Context 검증
- 호출별 연결 재사용 최적화
- 읽기 전용 정책 및 Timeout 검증

상세 측정 조건과 결과는
03-agent-mcp-optimization.md를 참고한다.

## 7. AI 보안

- 미승인 정보 공개 차단
- Prompt Injection 시나리오
- NPC 대화 메모리 권한
- 세션 격리
- Revision 충돌 차단
- 보호 콘텐츠 접근 제어

평가 범위 및 남은 한계는
04-ai-security-validation.md를 참고한다.

## 8. 실제 서비스 통합

| 항목 | 결과 |
|---|---|
| 외부 서비스 opt-in | 23/23 PASS |
| 실제 비공개 이미지 | 2/2 PASS |
| 확장판 Agent 호출 | 6/6 PASS |
| Agent GameState 변경 | 0 |
| OpenAI 실제 생성 | PASS |
| 실제 HTTP 운영 검증 | 16/16 PASS |
| Health 및 CORS 자동화 | 18/18 PASS |

외부 서비스 및 이미지 결과는 #183,
운영 HTTP와 Health 결과는 #185에서 측정하였다.

## 9. API 계약

- 게임 API Endpoint: 38개
- OpenAPI Schema: 61개
- 운영 Health Endpoint: 별도 2개
- 퍼즐 requiredEvidenceIds 응답 지원
- 기존 단일 증거 제시 유지
- 기존 동의 API 하위 호환 유지

복수 증거 제시 및 타임라인은 아직 구현 대기이다.

## 10. 최종 평가

핵심 백엔드 기능과 로컬 실제 서비스 통합을 검증하였다.

실제 콘텐츠 정본 승인, 모든 엔딩 자연 플레이,
운영 환경 배포 및 프론트 브라우저 통합은 남아 있다.

개발 결과를 정식 서비스 출시 완료로 표현하지 않는다.
