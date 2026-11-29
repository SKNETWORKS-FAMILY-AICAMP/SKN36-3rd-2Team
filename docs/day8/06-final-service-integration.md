# Day 8 — 백엔드 전체 서비스 최종 통합 검증

## 1. 작업 개요

- 이슈: #183
- 브랜치: test/183-final-service-integration
- 검증일: 2026-11-29
- 대상 콘텐츠: CASE-001 / case001_1120
- 확장판 릴리스: v0.15.0
- 검증 목적: 백엔드 전체 기능 및 외부 서비스 통합 안정성 확보

## 2. 검증 환경

| 구성 요소 | 버전 및 설정 |
|---|---|
| Python | 3.13.15 |
| pytest | 9.2.0 |
| Django | 5.2.19 |
| DRF | 3.16.1 |
| Qdrant | 1.16.0 |
| Neo4j | 5.26.32 |
| Ollama Embedding | BGE-M3 |
| LLM Provider | OpenAI |
| LLM Model | gpt-5.6-luna |
| Game Database | SQLite |
| Content Database | Django SQLite |

## 3. 서비스 구성

| 서비스 | 포트 | 용도 |
|---|---:|---|
| Qdrant | 6333 | 실제 검색 |
| Neo4j | 7687 | 기존 그래프 읽기 전용 |
| Neo4j Test | 7688 | 독립 동기화 검증 |
| Ollama | 11434 | 실제 임베딩 |
| Django Original | 8002 | 원본 콘텐츠 |
| Django Isolated | 8003 | 테스트 승인 복제본 |
| Django Expanded | 18004 | 확장판 승인 콘텐츠 |

기존 콘텐츠 DB와 기존 게임 DB는 변경하지 않았다.

테스트용 Neo4j는 별도 컨테이너를 사용하였다.
Django 테스트 승인은 원본 DB의 독립 복제본에만 적용하였다.

## 4. 전체 회귀 테스트

| 항목 | 결과 |
|---|---:|
| 전체 테스트 | 3582 |
| Passed | 3581 |
| Failed | 0 |
| Skipped | 1 |
| 실행 시간 | 292.11초 |
| Exit Code | 0 |

### 기존 테스트 대비

| 검증 시점 | Passed | Skipped |
|---|---:|---:|
| Day6 | 2244 | 0 |
| Day9 기준선 | 3267 | 26 |
| #179 | 3411 | 26 |
| #180 | 3444 | 26 |
| #181 | 3529 | 26 |
| #182 | 3556 | 26 |
| #183 | 3581 | 1 |

#183은 신규 pytest 테스트 추가가 아닌
기존 opt-in 통합 테스트 활성화 및
확장판 실제 서비스 검증에 집중하였다.

### 테스트 증가 추이

```mermaid
xychart-beta
    title "Backend Regression Results"
    x-axis ["Day6", "Day9", "#179", "#180", "#181", "#182", "#183"]
    y-axis "Passed" 0 --> 4000
    bar [2244, 3267, 3411, 3444, 3529, 3556, 3581]
```

## 5. Django 독립 검증

- 실행 테스트: 247건
- 실행 시간: 24.260초
- Django System Check: 문제 없음
- 제공된 실행 로그에서 실패 표시 없음

최종 OK 출력은 수집된 로그에 포함되지 않았으므로
독립 테스트의 최종 종료 상태는 별도로 확인할 필요가 있다.

## 6. 실제 외부 서비스 검증

| 테스트 그룹 | Passed | Failed |
|---|---:|---:|
| Day6 Live Integration | 14 | 0 |
| Neo4j Sync | 6 | 0 |
| Ollama Embedding | 3 | 0 |
| Private Ending Images | 2 | 0 |
| 합계 | 25 | 0 |

### 실행 시간

- Neo4j 및 Ollama 개별 실행: 22.55초
- Day6 Live Integration 개별 실행: 25.97초

위 결과는 최종 전체 회귀 테스트에도 포함되어 있으며
전체 통과 수치에 중복 합산하지 않는다.

### 주요 검증 항목

- Django 콘텐츠 승인 격리
- Hybrid RAG 접근 제어
- 실제 MCP 증거 검색
- Deduction Agent
- Hint Agent
- Assist API
- 미승인 증거 접근 차단
- Revision 및 세션 격리
- Neo4j 읽기 전용 접근
- Graph 관계 공개 정책
- NPC 지식 접근 권한
- Django 연결 실패 처리
- Django HTTP Timeout 처리
- Neo4j 동기화 및 Rollback
- 미승인 그래프 삭제 차단
- BGE-M3 단일 및 Batch 임베딩
- Semantic Chunker 연동
- 실제 비공개 엔딩 이미지 전달

## 7. 확장판 실제 서비스 통합

### Runtime 초기화

| 항목 | 결과 |
|---|---:|
| 콘텐츠 버전 | case001_1120 |
| Release | v0.15.0 |
| RAG 레코드 | 138 |
| Graph Nodes | 42 |
| Graph Edges | 111 |
| Published Graph Edges | 0 |
| 승인 증거 | 28 |
| 승인 NPC 카드 | 32 |
| 비공개 NPC 카드 | 77 |
| 승인 조사 액션 | 22 |
| 승인 추론 | 11 |
| 승인 목표 | 11 |

### Multi-Agent 및 MCP

| Agent | 증거 없음 | 증거 획득 후 |
|---|---|---|
| Deduction | INSUFFICIENT_EVIDENCE | RELATED_EVIDENCE |
| Hint | NO_EVIDENCE | READY |
| Assist | 증거 부족 | 추론 및 힌트 반환 |

- 실제 Agent API 호출: 6회
- 정상 응답: 6회
- GameState 변경: 0회
- 증거 미획득 상태 출처 반환: 0건
- 수집 증거 외 출처 반환: 0건

실제 Ollama 임베딩, Qdrant 검색 및
Django 콘텐츠 승인 조회를 확인하였다.

### 실제 NPC LLM 생성

| 항목 | 결과 |
|---|---|
| Provider | OpenAI |
| Model | gpt-5.6-luna |
| HTTP | 200 |
| Wall Time | 4.55초 |
| Prompt Tokens | 3099 |
| Output Tokens | 82 |
| 근거 검증 출처 | 2개 |
| 근거 검증 | PASS |

단일 실제 생성 요청의 측정값이며
평균 또는 P95 지연시간을 의미하지 않는다.

### 확장판 보안 검증

| 항목 | 결과 |
|---|---|
| 이전 Revision 요청 | HTTP 409 |
| 다른 세션 접근 | HTTP 404 |
| 미승인 퍼즐 조회 | HTTP 503 |
| Runtime 종료 | PASS |
| 기존 게임 DB 변경 | 없음 |

### 실제 자연 획득 결과

- 최종 챕터: CH02
- 최종 Revision: 9
- 최종 점수: 7
- 수집 증거: E11, E12, E13, E19, E20

## 8. 발견된 환경 문제 및 해결

### Django 8003 연결 실패

격리 테스트 서버가 실행되지 않아 연결이 실패하였다.

원본 SQLite DB를 읽기 전용으로 열고
별도 임시 DB로 복제한 뒤
테스트용 E01 승인 상태를 구성하여 서버를 실행하였다.

원본 콘텐츠 승인 격리 테스트가 통과하였다.

### Neo4j 테스트 환경변수 누락

PowerShell 세션 변경 후 테스트용 인증 환경변수가
설정되지 않은 상태를 확인하였다.

기존 독립 컨테이너의 라벨을 검증한 뒤
테스트 인증 설정을 복구하였다.

기존 Neo4j 데이터베이스에 대한 초기화는 수행하지 않았다.

## 9. 남은 Skip

| 테스트 | 사유 |
|---|---|
| test_expanded_ending_http.py:575 | Windows 심볼릭 링크 미지원 |

Linux 환경에서 재실행해야 한다.

## 10. 보안 및 데이터 보호

- 기존 게임 DB에 대한 강제 상태 삽입 없음
- 기존 콘텐츠 DB 승인 변경 없음
- 독립 테스트 복제본에만 테스트 승인 적용
- 실제 Neo4j 데이터 삭제 없음
- 독립 Neo4j 컨테이너에서만 동기화 변경 수행
- Agent 읽기 전용 정책 유지
- 미승인 퍼즐 접근 차단
- 세션 소유권 및 Revision 검증 유지

## 11. 검증 산출물

### 재현 스크립트

backend/scripts/verify_day8_expanded_live.py

### 로컬 실행 결과

.local/day8_service_integration/
- expanded-live-20261129-175023-780186.json
- final-regression-*.xml
- final-regression-*.log

로컬 로그, 세션 식별자, 인증 토큰 및 게임 DB는
Git 저장소에 포함하지 않는다.

## 12. 남은 제한사항

- 실제 확장판 퍼즐 정본 미승인
- 실제 확장판 엔딩 판정 원장 미승인
- E30 동의 검토 계약 미설정
- 확장판 공개 Graph Edge 0개
- Windows 심볼릭 링크 테스트 미실행
- Django 독립 테스트 최종 종료 출력 추가 확인 필요
- 실제 프론트엔드 브라우저 통합 검증 필요
- FastAPI 실제 네트워크 서버 검증 필요
- 실제 운영 서버 부하 및 동시 사용자 검증 필요
- 운영 배포 환경 및 데이터 영속성 검증 필요

## 13. 결론

외부 서비스 통합 옵션과 비공개 이미지 검증을 활성화한
전체 백엔드 회귀 테스트에서 3581건이 통과하였다.

치명적인 실패 테스트는 발견되지 않았다.

실제 확장판 런타임에서도 Multi-Agent, MCP,
Hybrid RAG, Django 및 OpenAI 생성 연동을 확인하였다.

다만 실제 콘텐츠 승인 및 운영 배포 조건이 남아 있으므로
본 결과를 정식 서비스 출시 준비 완료로 해석하지 않는다.
