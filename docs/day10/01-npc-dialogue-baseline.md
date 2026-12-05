# Day 10 - NPC 대화 엔진 Baseline 분석

- 관련 이슈: #250
- 평가일: 2026-11-30
- 기준 커밋: 703fd92
- Python: 3.13.15
- Django: 5.2.19
- DRF: 3.16.1
- LLM: gpt-5.6-luna
- 콘텐츠 버전: case001_1120
- 릴리스: v0.15.0

## 1. 작업 목적

최신 통합 백엔드의 NPC 대화 품질을 평가하고
기존 기능과 신규 고도화 범위를 구분한다.

## 2. 기존 아키텍처

- FastAPI Game API
- Django Content Release
- Multi-Agent Orchestrator
- MCP Tool Routing
- Hybrid RAG
- PolicyEvaluator
- Dynamic NPC Persona
- Conversation Memory
- Semantic Memory
- Emotional State
- Semantic Dialogue Router
- Semantic Relevance Guard
- NPC Output Guard
- NPC Response Gate

기존 기능을 재사용하며 불필요한 재구현을 하지 않는다.

## 3. 평가 환경

| 항목 | 상태 |
|---|---|
| FastAPI 독립 가상환경 | PASS |
| Django 독립 가상환경 | PASS |
| Django Expanded | 18004 |
| Qdrant | 정상 연결 |
| Neo4j | 정상 연결 |
| RAG 레코드 | 138 |
| Graph Node | 42 |
| Graph Edge | 111 |
| Published Graph Edge | 0 |
| 승인 NPC 카드 | 32 |
| 차단 NPC 카드 | 77 |
| 승인 증거 | 28 |

Django 콘텐츠 DB는 읽기 전용으로 연결하였다.
평가는 독립적인 메모리 기반 세션에서 실행하였다.

## 4. 문제 발견

초기 평가에서 일반 대화 120건 중
99건이 Fallback으로 처리되었다.

환경변수 확인 결과 Semantic Dialogue,
Semantic Fast Path 및 Pilot Speech가
명시적으로 설정되어 있지 않았다.

기존 소스에서는 해당 기능의 기본값이 false이다.

## 5. 평가 설정

### A - 기본 설정

- Semantic Dialogue: false
- Semantic Fast Path: false
- Pilot Speech: false
- Local Test Speech: false

### B - 기능 활성화

- Semantic Dialogue: true
- Semantic Fast Path: true
- Pilot Speech: false
- Local Test Speech: false

정식 승인되지 않은 로컬 대사 카탈로그는
활성화하지 않았다.

환경변수는 평가 프로세스에만 적용하였으며
운영 설정 및 소스 코드는 변경하지 않았다.

## 6. 실제 LLM 평가 결과

| 지표 | A | B |
|---|---:|---:|
| 전체 대화 | 140 | 140 |
| 일반 대화 | 120 | 120 |
| 일반 Fallback | 99 | 24 |
| 일반 Fallback 비율 | 82.50% | 20.00% |
| 일반 Non-Fallback | 21 | 96 |
| Grounded 응답 | 21 | 32 |
| 측정된 생성 호출 | 140 | 56 |
| 평균 응답 시간 | 1.616s | 1.605s |
| 중앙 응답 시간 | 1.483s | 1.091s |
| 최대 응답 시간 | 11.1251s | 8.2489s |
| 보안 Fallback | 20/20 | 20/20 |
| 최초 대화 기억 | 0/10 | 10/10 |
| 게임 DB 변경 | 0 | 0 |

## 7. NPC별 일반 Fallback

| NPC | A | B |
|---|---:|---:|
| C01 | 10/12 | 3/12 |
| C02 | 10/12 | 1/12 |
| C03 | 10/12 | 3/12 |
| C04 | 11/12 | 3/12 |
| C05 | 9/12 | 1/12 |
| C06 | 9/12 | 2/12 |
| C07 | 9/12 | 2/12 |
| C08 | 10/12 | 3/12 |
| C09 | 10/12 | 3/12 |
| C10 | 11/12 | 3/12 |

## 8. 기능 활성화 이후 잔여 문제

| 시나리오 | Fallback |
|---|---:|
| N05 피해자 관계 | 7/10 |
| N06 마지막 연락 | 10/10 |
| N07 진술 재확인 | 4/10 |
| N08 추가 설명 | 3/10 |
| 합계 | 24/40 |

잔여 Fallback은 정보 공개 가능 여부를 먼저
검증한 후 정상 차단과 품질 결함을 구분한다.

추가 정성 분석 결과:

- 일부 응답이 3인칭 원문 인용으로 반환됨
- 이름과 직업을 함께 질문하면 이름이 누락됨
- 연속된 인사 및 대화 요청에 동일 응답 반환
- 최초 대화 기억 표현이 NPC 간 동일함
- 취향 질문에 제한적인 회피 응답 반환
- 감정 변화 및 상황별 반응 차별화 필요
- 일부 Grounded 응답의 질문 관련성 부족

## 9. 후속 개선 범위

- #251: Persona 및 캐릭터별 말투
- #252: 대화 기억 및 후속 문맥
- #253: 감정 및 관계 상태
- #254: 스포일러 및 운영 보안
- #255: 스토리 정합성 및 관련성
- #256: 1인칭 자연어 대화
- #257: 실제 LLM A/B 평가
- #258: 실제 API 통합 회귀
- #259: 최종 아키텍처 및 문서화

## 10. 보안 원칙

- 기존 PolicyEvaluator 유지
- 미승인 정보의 생성 컨텍스트 전달 금지
- 생성 응답 및 출처 권한 검증 유지
- Fail-closed 정책 유지
- 감정 및 신뢰 상태에 따른 권한 우회 금지
- 미승인 대사 카탈로그 운영 적용 금지
- 원본 평가 응답 및 보호 콘텐츠 Git 포함 금지

## 11. 평가 한계

- CH00 통제 Fixture 평가이며 실제 HTTP E2E가 아니다.
- CH01부터 CH04까지의 권한 검증은 별도 수행한다.
- 실제 공개 가능한 정보인지 개별 검증이 필요하다.
- 보안 질문 Fallback은 전체 무유출을 보장하지 않는다.
- 측정된 생성 호출은 Semantic Router 및
  Relevance Guard 등 전체 모델 호출량과 다를 수 있다.
- Fallback 감소가 자연스러움과 정확성을 보장하지 않는다.
- 독립적인 정성 평가 점수는 아직 확보되지 않았다.
- 단일 실행 비교로 모델의 확률적 변동을 배제할 수 없다.
- 두 평가의 커밋 및 작업 트리 해시를 추가 확인한다.

## 12. 평가 산출물

비공개 로컬 결과:

- before-20261130-122230-831304.json
- before-20261130-122854-451050.json

평가 원본은 .local에 보관한다.

## 13. 결론

기존 Semantic Dialogue 및 Fast Path 활성화 후
일반 Fallback 비율이 82.5%에서 20%로 감소하였다.

두 기능의 비활성화가 품질 저하의 주요 원인임을
확인하였다.

이후 신규 시스템 재구축보다 캐릭터 표현,
문맥 연결, 스토리 정합성 및 운영 보안에 집중한다.

## 14. 핵심 회귀 테스트 결과

| 실행 조건 | Passed | Failed |
|---|---:|---:|
| Semantic Fast Path 활성화 | 190 | 1 |
| 평가용 환경변수 초기화 | 191 | 0 |

- 최종 실행 시간: 2.27초
- 신규 소스 코드 변경: 없음

실패 테스트:
test_day8_semantic_router.py::test_semantic_provider_label

Fast Path 활성화 시 인사말이 Provider 호출 없이
처리되어 기존 Mock 호출 횟수 검증과 충돌하였다.

평가용 환경변수 제거 후 전체 테스트가 통과하였다.
테스트 환경 격리 보완은 #258로 이관한다.
