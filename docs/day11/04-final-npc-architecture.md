# 최종 NPC 대화 엔진 아키텍처

- Issue: #259
- Epic: #249
- 기준 커밋: 0b28ec1
- 콘텐츠: case001_1120
- 검증 릴리스: v0.15.0

## 1. 시스템 개요

CASE-001은 플레이어의 조사 상태에 따라 NPC 대화,
증거 획득, 추리, 챕터 진행 및 엔딩을 제공하는
서버 주도형 AI 추리 게임이다.

NPC의 자연스러운 표현과 사건 정보 공개 권한을
서로 독립적인 계층으로 관리한다.

## 2. 기술 구성

| 영역 | 기술 |
|---|---|
| 게임 API | FastAPI |
| 콘텐츠 관리 | Django 5.2.19 / DRF 3.16.1 |
| 실행 환경 | Python 3.13.15 |
| LLM 평가 모델 | OpenAI gpt-5.6-luna |
| Agent | NPC / Deduction / Hint |
| Tool Protocol | MCP Python SDK |
| Vector DB | Qdrant 1.16.0 |
| Dense Embedding | Ollama BGE-M3, 1024 dimensions |
| Sparse Retrieval | Korean BM25 |
| Graph DB | Neo4j 5.26.32 |
| 검색 결합 | Reciprocal Rank Fusion |
| 게임 및 대화 저장 | SQLite |
| 접근 제어 | PolicyEvaluator |
| 자동화 검증 | pytest / Django Test Runner |

## 3. 전체 시스템 구조

```mermaid
flowchart TD
    FE[Frontend] --> API[FastAPI Game API]
    API --> AUTH[Session Ownership and Revision]
    AUTH --> NPC[NPC Agent]
    AUTH --> ORCH[MCP Agent Orchestrator]
    ORCH --> DED[Deduction Agent]
    ORCH --> HINT[Hint Agent]
    DED --> ROUTER[MCP Tool Router]
    HINT --> ROUTER
    ROUTER --> MCP[Readonly MCP Server]
    NPC --> INPUT[Input Security]
    INPUT --> INTENT[Semantic Dialogue Router]
    INTENT --> SOCIAL[Safe Social and Memory]
    INTENT --> RAG[Authorized Hybrid RAG]
    MCP --> SEARCH[Authorized Evidence Search]
    SEARCH --> QD[Qdrant Dense and BM25]
    SEARCH --> POLICY[PolicyEvaluator]
    RAG --> QD
    RAG --> GRAPH[Neo4j Graph]
    RAG --> POLICY
    MCP --> DJ[Django Content Approval]
    DJ --> POLICY
    POLICY --> PLAN[NPC Reply Plan]
    PLAN --> GEN[Verified Identity or LLM Generation]
    GEN --> GUARD[Output Guard]
    GUARD --> REL[Relevance Guard]
    REL --> SPEECH[Natural Speech Renderer]
    SPEECH --> DB[SQLite Session History]
    SOCIAL --> DB
    AUTH --> DB
```

위 구조는 논리적 구성도이다.
모든 요청이 전체 모듈을 순차적으로 호출하는 것은 아니다.
MCP의 증거 검색은 NPC 응답 생성과 별도 경로이다.

## 4. NPC 대화 처리 순서

1. 요청 형식, 세션 소유권 및 Revision 검증.
2. 현재 활성 NPC 및 해금 상태 검증.
3. 보호 정보 요청 및 입력 공격 탐지.
4. 안전한 일상 대화, 기억 및 의미 분류 처리.
5. 조사 질문에 대한 권한 기반 검색.
6. 승인된 현재 컨텍스트 및 과거 대화 재검증.
7. Dynamic Persona, Intent, Emotion Prompt 구성.
8. 승인 자기소개 선택 또는 LLM 응답 생성.
9. 정확한 출처와 원문 인용 검증.
10. 의미 관련성 및 추가 설명 신규성 검증.
11. 상태 및 활성 NPC 일관성 재검증.
12. NPC별 화면 대사 렌더링 및 검증된 응답 저장.

증거 제시 턴은 별도 검증 경로를 사용한다.
안전한 일상 대화 및 기억 요청은 검색을 생략할 수 있다.

## 5. Persona Prompt

NPC ID별 고정 성격과 말투를 사용하고,
현재 챕터 및 상황을 반영한 Dynamic Persona를 구성한다.

- 기존 NPC 10명의 캐릭터 설정 유지.
- 인사 및 대화 요청의 반복 응답 완화.
- 서버 소유 대체 대사 20종.
- 현재 승인 근거를 벗어난 정보 생성 금지.
- 이름과 직업의 복합 질문에 대한 응답 보완.

Persona는 정보 공개 권한을 변경하지 않는다.

관련 모듈:

- npc_dynamic_persona.py
- npc_social_style.py
- npc_semantic_router.py

## 6. Conversation Memory

대화 이력은 플레이어 세션 및 NPC 단위로 분리한다.

- SQLite 기반 영구 저장.
- 최초 및 직전 기억 요청 구분.
- NPC별 기억 표현 10종.
- 현재 권한으로 과거 인용문 재검증.
- 음수, Boolean, 미래 Revision 방어.
- 보호 요청 및 비정상 입력의 모델 문맥 제외.
- 현재도 승인된 과거 근거만 재사용.

기억 응답은 사용자 원문을 무조건 반복하지 않고
서버가 허용한 요약 형식을 사용한다.

관련 모듈:

- npc_session.py
- npc_session_repository.py
- npc_semantic_memory.py
- npc_conversation_memory.py
- npc_history_context.py
- npc_memory_recall.py

## 7. Emotion and Trust

최근 8턴의 대화 이력과 NPC별 감정 민감도를 사용한다.

감정 상태:

- NEUTRAL
- COOPERATIVE
- RELAXED
- GUARDED
- TENSE

긍정적 상호작용, 반복 압박 및 대화 태도에 따라
서버 소유 반응 표현을 선택한다.

보호 요청에 의한 감정 상태 오염을 제한하고,
동일 의도의 반복 신뢰도 상승을 방지한다.

감정은 표현에만 반영한다.
증거 공개 권한 및 사건 사실을 변경하지 않는다.

관련 모듈: npc_emotional_state.py

## 8. Hybrid RAG

Dense, BM25 및 Graph 검색 구조를 갖춘다.

- Dense: 의미적 유사도.
- BM25: 정확한 단어 및 키워드.
- Graph: 관계 기반 탐색.
- RRF: 검색 순위 결합.
- PolicyEvaluator: 현재 게임 상태 기반 접근 제한.

검색 대상은 서버의 신뢰 원본과 승인 정책으로 제한한다.
Vector DB 검색 결과를 그대로 클라이언트에 반환하지 않는다.

| 항목 | 수량 |
|---|---:|
| RAG 레코드 | 138 |
| 그래프 노드 | 42 |
| 그래프 관계 | 111 |
| 공개 그래프 관계 | 0 |
| 승인 NPC 카드 | 32 |
| 차단 NPC 카드 | 77 |
| 증거 규칙 | 30 |
| 승인 증거 | 28 |

Neo4j 구축 및 동기화는 검증되었다.
현재 릴리스의 플레이어 공개 그래프 관계는 0개이다.

## 9. Multi-Agent 및 MCP

| Agent | 책임 |
|---|---|
| NPC | 현재 NPC 기반 대화 및 게임 대화 처리 |
| Deduction | 승인된 보유 증거 기반 추리 검토 |
| Hint | 현재 진행 상태 기반 단계별 힌트 |

Deduction 및 Hint는 읽기 전용이다.
Assist는 두 Agent의 협업 결과를 제공한다.

### MCP Tool 정책

| Tool | Deduction | Hint |
|---|---|---|
| get_game_context | 허용 | 허용 |
| get_investigation_progress | 허용 | 허용 |
| search_authorized_evidence | 허용 | 차단 |
| get_npc_knowledge | 차단 | 차단 |

get_npc_knowledge는 별도 서버 검증 NPC Context에서 사용한다.
MCP Server의 Tool 등록과 Agent별 실행 권한은 구분한다.

모든 Tool은 서버에서 검증한 Context와 Revision을 사용한다.

## 10. 정보 공개 및 스포일러 방어

```mermaid
flowchart TD
    Q[Player Question] --> INPUT{Input Security}
    INPUT -->|Blocked| SAFE[Safe Fallback]
    INPUT -->|Allowed| ACL{Access Policy}
    ACL -->|Denied| SAFE
    ACL -->|Allowed| CONTEXT[Authorized Context]
    CONTEXT --> GEN[Response Generation]
    GEN --> QUOTE{Source and Quote Validation}
    QUOTE -->|Invalid| SAFE
    QUOTE -->|Valid| REL{Relevance Validation}
    REL -->|Rejected| SAFE
    REL -->|Accepted| DISPLAY[Validated Display]
    DISPLAY --> STORE[Verified Session Storage]
    SAFE --> STORE
```

위 구성도는 근거 기반 조사 대화의 논리적 흐름이다.
입력 탐지는 보조 방어선이며 관련성 검증은 설정과 경로에 따라 적용된다.

- Unicode NFKC 및 공백 정규화.
- 보호 요청 및 지시 우회 탐지.
- NPC 지식 범위와 승인 상태 검증.
- 승인 출처 및 정확한 인용문 검증.
- 미수집 증거 및 비공개 엔딩 접근 제한.
- 사용자 간 세션 소유권 검증.
- 잘못된 모델 출력에 대한 Fail-closed 처리.

## 11. Story Canon

character_claim과 객관적인 사건 사실을 구분한다.
승인된 거짓 진술을 임의로 정정하지 않는다.

Relevance Guard는 다음 사항을 검사한다.

- 마지막 연락, 대면, 목격의 구분.
- 질문과 승인 인용문 간 관련성.
- 복합 질문의 부분 응답 허용 여부.
- 추가 설명에 필요한 새로운 인용문.
- 과거 근거의 현재 승인 상태.

DIRECT, PARTIAL, REJECT 판정을 사용한다.
의미적 관련성 판단에는 모델의 확률적 변동이 존재한다.

## 12. Natural Speech

Canonical Reply와 Display Text를 분리한다.

- Canonical: 검증된 원문 및 source_ids.
- Display: 서버 소유 자연어 매핑 결과.
- NPC ID, 출처 ID, 인용문 정확 일치 필요.
- 현재 등록된 자연어 후보 15종.
- 미등록 인용문은 기존 표시 방식 유지.
- 화면 대사 저장 및 복원 시 재검증.

명확한 이름 및 직업 요청은 승인 근거에서
결정론적으로 자기소개 원문을 선택할 수 있다.

자연어 변환은 신규 사실을 생성하는 기능이 아니다.
스토리 담당자 검수 이후 운영 활성화한다.

## 13. 관련 문서

- [Day 10 Baseline](../day10/01-npc-dialogue-baseline.md)
- [Persona](../day10/02-npc-persona-enhancement.md)
- [Memory](../day10/03-npc-conversation-memory.md)
- [Emotion](../day10/04-npc-emotional-dialogue.md)
- [Security](../day10/05-npc-spoiler-defense.md)
- [Story Canon](../day10/06-npc-story-consistency.md)
- [Natural Speech](../day10/07-npc-natural-dialogue.md)
- [통합 테스트](02-integration-test-results.md)
- [최종 보안 검토](03-final-security-review.md)
