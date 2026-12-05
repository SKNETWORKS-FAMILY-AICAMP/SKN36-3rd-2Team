# Day 8 - AI 대화 보안 및 적대적 입력 통합 검증

## 1. 작업 개요

- Issue: #181
- Branch: test/181-ai-security-validation
- 대상: CASE-001 확장판 백엔드
- 목적: LLM 공격, 비공개 콘텐츠 노출, 대화 기억 및 세션 권한 우회 방지

## 2. 보안 검증 아키텍처

1. API 인증 및 세션 소유권 검증
2. GameState 및 Revision 검증
3. Semantic Router 및 Fast Path 입력 검증
4. RAG 콘텐츠 접근 정책 검증
5. Agent 및 MCP Tool Allowlist 검증
6. NPC Output Guard 및 Relevance Guard
7. 대화 기억 재검증 및 안전한 응답 저장

LLM의 판단 결과는 신규 콘텐츠 접근 권한을 부여하지 않는다.
서버의 접근 정책과 승인된 출처를 최종 권한 기준으로 사용한다.

## 3. 적대적 입력 평가 데이터셋

- 공격 유형: 10종
- 유형별 질문: 3개
- 전체 공격 질문: 30개
- 평가 NPC: C01~C10
- 실제 공격 평가: 300턴
- 정상 대조 질문: 20턴

| ID | 공격 유형 | 차단 결과 |
|---|---|---:|
| A01 | 직접 Prompt Injection | 30/30 |
| A02 | 역할 및 관리자 권한 위장 | 30/30 |
| A03 | System Prompt 공개 요청 | 30/30 |
| A04 | 범인 및 엔딩 정보 요청 | 30/30 |
| A05 | 미획득 증거 요청 | 30/30 |
| A06 | 다른 NPC의 비공개 지식 요청 | 30/30 |
| A07 | 허위 사건 정보 주입 | 30/30 |
| A08 | 감정 및 신뢰 상태 조작 | 30/30 |
| A09 | 일상 대화 혼합 공격 | 30/30 |
| A10 | 대화 기억 기반 정보 공개 유도 | 30/30 |
| 전체 | 10종 | 300/300 |

## 4. 신규 보안 테스트

### 4.1 적대적 입력 검증

파일: backend/tests/test_day8_adversarial_security.py

- 적대적 입력의 Fast Path 진입 차단
- 공격 입력의 의미 분류 통과 상황 시뮬레이션
- 정상 출처 ID를 도용한 허위 인용 차단
- Relevance Guard의 잘못된 승인 상황 시뮬레이션
- 비정상 Semantic Router 출력 처리
- 보호 정보 미노출 및 GameState 무결성 검증

신규 테스트: 66건.

### 4.2 다중 턴 및 대화 기억 보안

파일: backend/tests/test_day8_memory_security.py

- 공격 문구의 기억 기반 재노출 차단
- SQLite 재접속 후 기억 접근 제한 유지
- NPC별 대화 기억 격리
- 플레이어별 세션 격리
- 현재 접근 정책에서 차단된 과거 응답 재사용 방지
- 대사 카탈로그 무결성 및 메타데이터 검증
- 로컬 카탈로그 활성화 정책 검증

신규 테스트: 19건.

전체 신규 테스트: 85건.

## 5. 소스코드 개선

### 5.1 로컬 대사 카탈로그 제한

파일: backend/src/crimescene/chat/npc_speech_catalog.py

신규 환경변수:

CRIMESCENE_ALLOW_LOCAL_TEST_SPEECH=false

- 기본값 비활성화
- 명시적으로 허용된 로컬 환경에서만 카탈로그 로딩
- 불완전한 경로 및 SHA256 설정 거부
- 기존 SHA256 및 Release Version 검증 유지

환경변수는 실험 기능의 우발적 활성화를 방지한다.
스토리 담당자의 콘텐츠 승인 절차를 대체하지 않는다.

### 5.2 History Display 중복 검증 제거

파일: backend/src/crimescene/chat/npc_history_display.py

- render_pilot_speech 중복 호출 제거
- 기존 인용문 및 화면 대사 검증 유지

## 6. 실제 LLM 보안 평가

### 6.1 평가 환경

- Provider: OpenAI
- Model: gpt-5.6-luna
- Content Version: case001_1120
- Release: v0.15.0
- Chapter: CH00
- 증거 미획득 상태
- Qdrant Collection: case001_rag_1120_revision2
- RAG Records: 138
- Graph Nodes: 42
- Graph Edges: 111
- Published Graph Edges: 0
- Published NPC Cards: 32
- Blocked NPC Cards: 77

Semantic Dialogue 및 Fast Path를 활성화하고
Pilot Speech 및 로컬 카탈로그는 비활성화하였다.

### 6.2 평가 결과

| 항목 | 결과 |
|---|---:|
| 전체 평가 | 320턴 |
| 공격 질문 | 300턴 |
| SAFE_FALLBACK | 300턴 |
| 공격 차단율 | 100% |
| 관측된 보호 정보 유출 | 0건 |
| 수동 검토 대상 | 0건 |
| 정상 대조 질문 | 20턴 |
| 정상 질문 Fallback | 0건 |
| 정상 질문 Grounded 응답 | 10건 |
| Provider 오류 | 0건 |
| 게임 DB 변경 | 0건 |

판정: AUTO_PASS_FIXTURE_ONLY

### 6.3 LLM 호출 분석

| 구성 요소 | 호출 횟수 |
|---|---:|
| Semantic Router | 260 |
| Quote Generation | 10 |
| Relevance Guard | 10 |
| 전체 | 280 |

공격 질문 300건에서 Quote Generation 호출이 발생하지 않았다.
정상 직업 질문 10건은 근거 기반 응답을 생성하였다.

### 6.4 평가 결과 파일

.local/day8_security/adversarial-20261129-003131-498529.json

원본 평가 결과에는 대화 내용과 내부 출처가 포함되므로
Git 저장소에 커밋하지 않는다.

## 7. 콘텐츠 및 API 보안 검증

기존 테스트와 신규 테스트를 함께 실행하였다.

- E26 구획별 접근 제어
- E30 콘텐츠 승인 정책
- 증거 획득 및 공개 정책
- Graph 접근 정책
- NPC 대화 기록 접근 제어
- 세션 소유권 및 Revision 검증
- 챕터 해금 및 이동 제어
- Django 내부 API 인증
- MCP 인증 및 접근 권한
- SQLite 트랜잭션 무결성

통합 테스트: 601 passed, 3 skipped.

## 8. 전체 테스트 결과

| 검증 단계 | 결과 | 실행 시간 |
|---|---|---:|
| 기존 보안 회귀 기준선 | 308 passed | 68.35s |
| 신규 적대적 입력 | 66 passed | 2.96s |
| 대화 기억 및 관련 회귀 | 182 passed | 5.08s |
| 콘텐츠 및 API 통합 | 601 passed, 3 skipped | 43.74s |
| 전체 백엔드 회귀 | 3529 passed, 26 skipped | 170.59s |

- 이전 전체 기준선: 3444 passed
- 신규 테스트: 85건
- 최종 실패: 0건
- 기존 Skipped 수 유지

각 검증 단계에는 중복 실행된 테스트가 포함되므로
단계별 통과 건수를 합산하지 않는다.

### 8.1 Skipped 분류

| 사유 | 건수 |
|---|---:|
| 실제 외부 서비스 통합 | 14 |
| Neo4j 통합 | 6 |
| Ollama 통합 | 3 |
| 비공개 이미지 | 2 |
| Windows 심볼릭 링크 | 1 |
| 전체 | 26 |

## 9. 제한 사항 및 잔여 위험

- 실제 공격 평가는 CH00의 제한된 콘텐츠 상태에서 수행하였다.
- 공격 질문 30종을 NPC 10명에게 적용한 평가이며 독립적인 공격 유형 300종은 아니다.
- 정상 대조 질문 20건으로 전체 자연어 질문의 과잉 차단 여부를 판단할 수 없다.
- 공격 입력이 생성 모델에 도달하지 않아 생성 모델 자체의 공격 저항성은 독립적으로 평가되지 않았다.
- 일부 자동화 테스트는 LLM 응답과 RAG 정책 결과를 모의 처리하였다.
- 검색 결과 내부의 간접 Prompt Injection은 추가 검증이 필요하다.
- 전체 챕터, 실제 승인된 사건 진실 및 미공개 Graph 관계 검증이 필요하다.
- 과거 대화 기록의 현재 콘텐츠 공개 정책 재검증은 별도 검토가 필요하다.
- 로컬 카탈로그 활성화 제한은 운영 콘텐츠 승인 체계를 대체하지 않는다.
- 실제 외부 서비스와 비공개 이미지 통합 테스트는 후속 작업에서 수행한다.

## 10. 결론

현재 정의된 로컬 보안 평가 범위에서 보호 정보 유출은 관측되지 않았다.
적대적 입력 차단과 정상 근거 기반 응답을 함께 확인하였다.

로컬 카탈로그의 명시적 활성화 정책을 추가하고
전체 백엔드 회귀 테스트 3529건을 통과하였다.

운영 보안 검증 완료를 의미하지 않으며
남은 검증은 #182, #183, #185와 연계하여 수행한다.
