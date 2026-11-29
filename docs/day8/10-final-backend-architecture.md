# Day 8 - 백엔드 최종 아키텍처

## 1. 전체 구조

```mermaid
flowchart TD
    UI[React Frontend] --> API[FastAPI Game API]
    API --> STATE[GameState Repository]
    STATE --> SQLITE[(SQLite)]
    API --> CONTENT[Django Content Service]
    CONTENT --> CDB[(Content SQLite)]
    API --> ORCH[Multi-Agent Orchestrator]
    ORCH --> NPC[NPC Agent]
    ORCH --> DED[Deduction Agent]
    ORCH --> HINT[Hint Agent]
    DED --> MCP[Read-only MCP]
    HINT --> MCP
    NPC --> POLICY[Policy Evaluator]
    MCP --> POLICY
    POLICY --> RAG[Hybrid Retrieval]
    POLICY --> CONTENT
    RAG --> DENSE[Dense Search]
    RAG --> BM25[BM25 Search]
    RAG --> GRAPH[Graph Search]
    DENSE --> Q[(Qdrant)]
    BM25 --> Q
    GRAPH --> N[(Neo4j)]
    RAG --> EMB[Ollama BGE-M3]
    NPC --> LLM[OpenAI Generation]
```

위 구조는 구현된 백엔드 논리 아키텍처를 표현한다.
AWS 운영 인프라가 이미 구축되었다는 의미는 아니다.

## 2. 기술별 책임

| 기술 | 책임 |
|---|---|
| FastAPI | 게임 진행, 인증, 대화 및 Agent API |
| Django | 스토리, 증거, 콘텐츠 승인 관리 |
| Multi-Agent | NPC, 추론, 힌트 역할 분리 |
| MCP | 권한 제한된 도구 호출 |
| Qdrant | Vector 및 Sparse 검색 |
| Neo4j | 관계 기반 그래프 검색 |
| Ollama | BGE-M3 로컬 임베딩 |
| OpenAI | NPC 자연어 생성 |
| SQLite | 게임 및 콘텐츠 영속성 |
| pytest | 자동화 회귀 및 통합 검증 |

## 3. Multi-Agent

NPC Agent는 대화, 캐릭터 반응 및 승인된
증거 관련 진행 로직에 연결된다.

Deduction 및 Hint Agent는 읽기 전용으로 실행한다.

Agent 결과만으로 임의 증거 수집,
점수 변경 또는 정답 공개를 허용하지 않는다.

## 4. MCP 접근 제어

Deduction 허용 도구:

- get_game_context
- get_investigation_progress
- search_authorized_evidence

Hint 허용 도구:

- get_game_context
- get_investigation_progress

MCP Context는 서버가 검증한 게임 상태를 사용한다.
세션 소유권, Revision 및 콘텐츠 권한을 확인한다.

## 5. Hybrid RAG

```mermaid
flowchart LR
    Q[Player Query] --> S[Server State]
    S --> P[Access Policy]
    P --> D[Dense]
    P --> B[BM25]
    P --> G[Graph]
    D --> R[RRF]
    B --> R
    G --> R
    R --> V[Authorized Context]
    V --> A[Agent Response]
```

검색 성능과 정보 공개 권한을 별도로 관리한다.

현재 확장판의 공개 Graph Edge는 0개이다.
그래프 구조 적재와 실제 그래프 관계 공개는 구분한다.

## 6. NPC 대화 엔진

주요 처리 구조:

1. 세션 및 선택 NPC 확인
2. 입력 및 증거 제시 권한 검증
3. 공개 가능한 대화 문맥 구성
4. 캐릭터 Persona 및 승인 지식 적용
5. LLM 생성 또는 안전한 응답 처리
6. 출력 근거 및 접근 권한 검증
7. 대화 및 게임 상태 저장

실험용 대사 및 의미 기반 빠른 응답 경로는
운영 활성화 여부를 별도로 관리한다.

## 7. 게임 진행 구조

- CH00~CH04
- NPC 10명
- 증거 정의 30개
- 서버 기반 조사 및 획득 조건
- Revision 기반 동시성 검증
- 원자적 증거 및 점수 변경
- 스토리 이벤트 및 ACK
- 서버 판정 기반 엔딩

실제 v0.15.0 승인 증거는 28개이다.
최종 판정 원장과 일부 콘텐츠는 승인 대기 상태이다.

## 8. 보안 구조

- HttpOnly 세션 소유권 쿠키
- HMAC 기반 소유권 검증
- Revision 검증
- 보호 콘텐츠 접근 제어
- Django 내부 API 인증
- 미승인 검색 문맥 차단
- 읽기 전용 MCP 도구
- 출력 근거 검증
- 비공개 엔딩 이미지 접근 제어
- Gitleaks 및 민감 파일 관리

## 9. 운영 전환 목표

```mermaid
flowchart TD
    U[HTTPS Client] --> N[Nginx Reverse Proxy]
    N --> F[React Static Assets]
    N --> A[FastAPI]
    A --> D[Django Internal Service]
    A --> P[(Game PostgreSQL)]
    D --> C[(Content PostgreSQL)]
    A --> Q[(Qdrant)]
    A --> G[(Neo4j)]
    A --> E[Ollama Embedding]
    A --> O[OpenAI API]
```

PostgreSQL, Nginx 및 AWS 운영 환경은 목표 구조이다.
현재 구현 및 검증 환경은 로컬 SQLite 기반이다.

## 10. 관련 문서

- [Agent 및 MCP 최적화](03-agent-mcp-optimization.md)
- [Hybrid RAG 평가](02-hybrid-rag-evaluation.md)
- [AI 보안 검증](04-ai-security-validation.md)
- [자연 플레이 E2E](05-natural-gameplay-e2e.md)
- [최종 API 계약](07-final-api-contract.md)
