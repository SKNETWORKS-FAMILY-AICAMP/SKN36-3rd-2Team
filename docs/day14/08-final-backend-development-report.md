# CASE-001 최종 백엔드 개발 보고서

## 1. 프로젝트 개요

- 프로젝트명: 마지막 기록: 졸업하지 못한 밤
- 프로젝트 코드: CASE-001
- 프로젝트 구분: 4차 단위 프로젝트
- 개발 기간: 2026-11-20 ~ 2026-12-02
- 최종 검증: 2026-12-03
- 최종 발표: 2026-12-04
- 담당 범위: 백엔드 설계, 구현, 테스트, 배포 및 문서화

기존 3차 단위 프로젝트의 AI 추리 게임을 확장하여
콘텐츠 관리, 생성형 NPC 대화, 멀티에이전트,
MCP 연동 및 AWS 배포 구조를 구축하였다.

## 2. 개발 목표

1. 기존 추리 게임의 스토리 및 증거 확장
2. Django 기반 콘텐츠 관리 계층 구축
3. FastAPI 기반 실시간 게임 API 유지 및 확장
4. 멀티에이전트 기반 역할 분리
5. MCP 기반 도구 호출 및 권한 제어
6. NPC별 Persona 및 대화 기억 구현
7. 게임 상태 기반 정보 공개 및 스포일러 방지
8. AWS 배포와 실제 게임 시나리오 검증

## 3. 주요 기술 스택

| 구분 | 기술 |
|---|---|
| Language | Python 3.13 |
| Game API | FastAPI |
| Content Management | Django 5.2 |
| REST API | Django REST Framework 3.16 |
| LLM | OpenAI API |
| Agent Architecture | Multi-Agent Orchestration |
| Tool Integration | Model Context Protocol |
| Vector Search | Qdrant |
| Keyword Retrieval | BM25 |
| Graph Retrieval | Neo4j |
| Rank Fusion | Reciprocal Rank Fusion |
| Frontend Integration | React / Vite |
| Infrastructure | AWS EC2 |
| Reverse Proxy | Nginx |
| Process Management | systemd |
| CI/CD | GitHub Actions |
| Testing | pytest / Django Test |

## 4. 백엔드 아키텍처

```mermaid
flowchart TD
    FE[React Frontend] --> API[FastAPI Game API]
    API --> GS[Game State and Progression]
    API --> ORC[Agent Orchestrator]
    API --> DC[Django Content Service]
    ORC --> NPC[NPC Agent]
    ORC --> DED[Deduction Agent]
    ORC --> HINT[Hint Agent]
    NPC --> CTX[Authorized Context]
    DED --> MCP[MCP Tool Layer]
    HINT --> MCP
    MCP --> CTX
    GS --> CTX
    DC --> CTX
    CTX --> POL[Policy Evaluator]
    POL --> RAG[Hybrid Retrieval]
    RAG --> QD[Qdrant Dense Search]
    RAG --> BM[BM25 Search]
    RAG --> NG[Neo4j Graph]
    QD --> RRF[RRF]
    BM --> RRF
    NG --> RRF
    RRF --> GEN[Authorized Generation]
    GEN --> VAL[Response Validation]
    VAL --> API
```

위 다이어그램은 주요 책임과 데이터 흐름을 설명하는
개념 아키텍처이며 실제 함수 호출 순서 전체를 표현하지 않는다.

## 5. Django 콘텐츠 관리

### 5.1 주요 책임

- 사건 및 챕터 콘텐츠 관리
- 증거 및 조사 Action 관리
- NPC 지식 카드 관리
- 콘텐츠 승인 및 공개 범위 제어
- 콘텐츠 버전 및 릴리스 관리
- FastAPI 런타임과의 콘텐츠 연동

### 5.2 설계 목적

스토리 원본 및 콘텐츠 승인 책임을 게임 세션의 상태 관리와
분리하였다.

콘텐츠가 존재한다는 사실만으로 플레이어에게 공개하지 않으며,
승인 상태 및 게임 진행 조건을 만족해야 사용할 수 있도록 설계하였다.

## 6. FastAPI 게임 엔진

주요 개발 범위는 다음과 같다.

- 게임 세션 생성 및 상태 관리
- 챕터 진행 조건 검사
- 장소 이동 및 조사 Action 처리
- 증거 획득과 중복 수집 방지
- 증거 점수 계산
- NPC 면담 및 증거 제시
- 타임라인과 조사 목표
- 퍼즐 연동
- 사건 재구성
- 최종 범인 지목
- 서버 기반 엔딩 결정
- 종료된 게임 상태의 변경 방지

revision 기반 충돌 방어를 통해 오래된 클라이언트 상태에서
발생하는 잘못된 상태 변경 요청을 제한하였다.

## 7. Multi-Agent 및 MCP

### 7.1 Agent 역할

| Agent | 책임 |
|---|---|
| NPC Agent | 캐릭터 기반 면담 및 증거 반응 |
| Deduction Agent | 수집된 정보 기반 추론 지원 |
| Hint Agent | 현재 진행 상태 기반 힌트 제공 |
| Orchestrator | Agent 선택 및 호출 조정 |

### 7.2 MCP 권한 모델

Deduction 및 Hint Agent는 읽기 전용 도구를 사용하는 구조로
설계하였다.

Deduction Agent 허용 도구:

- get_game_context
- get_investigation_progress
- search_authorized_evidence

Hint Agent 허용 도구:

- get_game_context
- get_investigation_progress

도구 접근 정책을 명시적으로 제한하여 Agent가 게임 상태를
임의로 변경하는 위험을 줄였다.

## 8. Hybrid RAG

검색 구조는 Dense, BM25, Graph 기반 검색 결과를
결합할 수 있도록 설계하였다.

- Dense: 의미 기반 검색
- BM25: 키워드 기반 검색
- Graph: 사건, 인물, 증거 관계 활용
- RRF: 서로 다른 검색 순위의 결합

검색 결과는 플레이어에게 공개 가능한 정보인지 검증하는
권한 정책과 함께 사용한다.

검색 품질이 곧바로 생성 응답의 정확성을 보장하지 않으므로
검색 품질과 생성 품질은 별도의 평가 대상으로 구분한다.

## 9. NPC Dialogue Engine

### 9.1 주요 구성 요소

- NPC Persona
- Dynamic Persona
- Emotional State
- Relationship State
- Conversation Memory
- Semantic Memory
- Semantic Router
- Generative Synthesis
- Generative Validator

### 9.2 대화 생성 설계

캐릭터 설정, 현재 게임 상태, 이전 대화 기억 및
공개 가능한 정보를 종합하여 NPC 응답을 생성한다.

감정과 관계 상태를 활용하여 동일한 질문에도 수사 진행 상태에
따라 서로 다른 태도와 응답을 제공할 수 있도록 구성하였다.

생성형 NPC 전역 활성화는 최종 검증에서 확인하였다.

### 9.3 정보 유출 방지

- NPC별 접근 가능한 지식 범위 제한
- 미획득 증거 및 미해금 정보 차단
- 진행 상태 기반 컨텍스트 구성
- 보호 정보에 대한 접근 제어
- 생성 결과에 대한 후처리 검증

LLM 출력 자체를 권한 판정의 최종 근거로 사용하지 않는
서버 중심 권한 구조를 지향하였다.

## 10. 게임 콘텐츠 확장

| 항목 | 확장 설계 범위 |
|---|---|
| Chapter | CH00 ~ CH04 |
| Evidence | E01 ~ E30 |
| NPC | C01 ~ C10 |
| Ending | 5종 |
| 최종 지목 | 최대 3회 |
| 지목 해금 | 증거 수집률 50% 이상 |

위 수치는 설계 및 구현 범위이다.
전체 콘텐츠의 승인 상태 또는 모든 시나리오의 실환경 검증
완료를 의미하지 않는다.

## 11. 프론트엔드 통합

- 장소 및 조사 Action 계약 정렬
- 증거 획득 결과 및 상태 동기화
- NPC 대화 API 연동
- 증거 제시 요청 확장
- 타임라인 API 연동
- 퍼즐 접근 상태 연동
- 서버 결정 엔딩 연동
- 공통 오류 상태 및 접근 제한 처리

프론트엔드는 서버의 상태와 판정 결과를 사용하며,
정답 및 보호 정보의 하드코딩을 최소화하는 구조로 설계하였다.

## 12. 테스트 및 회귀 검증

개발 과정에서 다음 종류의 테스트를 수행하였다.

- Unit Test
- API Integration Test
- Security Regression Test
- Gameplay Flow Test
- Content Integrity Test
- NPC Dialogue Regression Test
- Frontend Integration Test
- AWS End-to-End Test

개발 과정에서 수행된 자동화 테스트 집계 이력:

| 테스트 구분 | Passed | Failed | Skipped |
|---|---:|---:|---:|
| FastAPI | 2658 | 0 | 26 |
| Django | 247 | 0 | 0 |
| 합계 | 2905 | 0 | 26 |

해당 수치는 이전 회귀 검증 기록이며,
최종 커밋 aa26937에서 전체 테스트를 다시 실행한 결과로
표기하지 않는다.

AWS 최종 검증 결과는 문서 07에 별도로 기록한다.

## 13. 개발 진행 단계

| 단계 | 주요 개발 내용 |
|---|---|
| Day 1 ~ 3 | 요구사항 분석, API 계약, Django 기반 구축 |
| Day 4 ~ 5 | Agent, MCP 및 콘텐츠 연동 |
| Day 6 ~ 7 | 증거 확장, 게임 진행 및 보호 정보 정책 |
| Day 8 ~ 11 | NPC Persona, 기억, 감정 및 대화 품질 고도화 |
| Day 12 ~ 13 | 현장 탐색, 프론트엔드 및 AWS 통합 |
| Day 14 | 생성형 엔진 활성화, AWS E2E 및 최종 문서화 |

## 14. 최종 개발 성과

- Django와 FastAPI의 책임 분리
- Multi-Agent 및 MCP 기반 구조 구축
- Hybrid RAG와 게임 상태 기반 접근 제어
- NPC별 Persona 및 기억 기반 대화 엔진
- 확장형 증거 및 챕터 진행 구조
- 서버 기반 게임 판정과 엔딩 결정
- AWS Staging 배포
- 실제 FULL 엔딩 E2E 검증

## 15. 최종 결론

기존 AI 추리 게임을 콘텐츠 관리, 게임 상태 처리,
생성형 대화 및 Agent 도구 호출이 분리된 백엔드로 확장하였다.

핵심 플레이 경로는 AWS 환경에서 검증하였다.
대화 품질 및 운영 안정성의 남은 제한은 문서 10에 기록한다.

- 기준 커밋: aa26937
- 최종 기능 개선 PR: #321
- 개발 상태: 핵심 개발 완료
- 운영 환경: AWS Staging
