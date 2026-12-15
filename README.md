# 마지막 기록: 졸업하지 못한 밤

![마지막 기록: 졸업하지 못한 밤 대표 이미지](./frontend/public/assets/logo/logo_main.webp)

### LLM · Hybrid RAG · Graph RAG · Multi-Agent · MCP 기반 AI 크라임씬 추리 게임

**SK Networks Family AI Camp 36기 · 3·4차 단위 프로젝트 · 2팀**

> 10년 전 사라진 학생, 그리고 다시 발생한 의문의 죽음.  
> 사람들은 저마다 다른 이야기를 합니다. 무엇을 믿을지는 당신의 몫입니다.

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](./backend/pyproject.toml)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](./backend/)
[![React](https://img.shields.io/badge/React-18-20232A?logo=react&logoColor=61DAFB)](./frontend/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](./frontend/package.json)
[![Qdrant](https://img.shields.io/badge/Qdrant-1.16.0-DC244C)](./compose.yaml)
[![Neo4j](https://img.shields.io/badge/Neo4j-5.26-4581C3?logo=neo4j&logoColor=white)](./compose.yaml)
[![AWS](https://img.shields.io/badge/AWS-Deployment-232F3E?logo=amazonwebservices&logoColor=white)](./deploy/)

**[게임 플레이](https://dk8dopvgr3tw4.cloudfront.net/)**

[게임 소개](#-게임-소개) · [핵심 기능](#-핵심-기능) · [아키텍처](#-시스템-아키텍처) · [AI 적용 기법](#-ai-적용-기법) · [데이터 파이프라인](#-데이터-파이프라인) · [배포](#-인프라-및-cicd) · [검증](#-테스트-및-성능-검증) · [실행](#-로컬-실행-방법)

---

## 🎬 게임 소개

**《마지막 기록: 졸업하지 못한 밤》**은 플레이어가 사건 관계자와 자연어로 대화하고 증거를 수집·비교하여 사건의 진실을 밝혀내는 웹 기반 AI 추리 게임입니다.

2016년 세린국제학교에서 백서윤 실종 사건이 발생합니다. 그리고 10년 뒤, 2026년 신기범 사망 사건이 벌어집니다. 플레이어는 두 사건의 관계와 서로 엇갈리는 진술을 조사합니다.

정해진 선택지가 아니라 플레이어의 질문으로 수사를 진행합니다. NPC는 각자의 페르소나와 지식 범위에 따라 대답하며, 확보한 증거와 수사 진행 상태에 따라 새로운 정보가 공개됩니다.

| 항목 | 내용 |
| --- | --- |
| 장르 | 미스터리 · 크라임씬 · 인터랙티브 스토리 |
| 사건 | CASE-001 |
| 등장인물 | 10명 (`C01`~`C10`) |
| 증거 | 30개 (`E01`~`E30`, 확장판 기준) |
| 진행 | 프롤로그 `CH00` + 조사 `CH01`~`CH04` |
| 추리 | 증거 제시·비교, 타임라인, 퍼즐, 추론 검증, 사건 재구성 |
| 엔딩 | `FULL`, `ESTIMATED`, `DEEP`, `NO_EVIDENCE`, `UNSOLVED` |
| 지목 기회 | 최대 3회 |

## ✨ 핵심 기능

| 기능 | 설명 |
| --- | --- |
| NPC 자유 면담 | 자연어 질문, 인물별 말투·감정·반응 및 이전 대화 문맥 |
| 현장 조사 | 장소 이동, 조사 가능한 오브젝트 탐색, 문서 및 이미지 확인 |
| 증거 수집·제시 | 게임 상태에 따른 증거 획득, NPC에게 단일·복수 증거 제시 |
| 증거 비교·추론 | 확보한 자료의 관계와 모순을 비교하고 서버에서 추론 검증 |
| 퍼즐 | 사건 자료를 조합해 특정 조사 과제를 해결 |
| 인물 관계도·진술·타임라인 | 공개된 관계와 사건의 시간 흐름을 시각화 |
| AI 동료 형사·단계별 힌트 | 현재 공개된 조사 정보와 진행 상태를 바탕으로 다음 행동 안내 |
| 챕터 및 사건 기록 | 조건 기반 챕터 진행·재방문, 스토리 전환, 확인한 기록 다시 보기 |
| 수첩·아카이브 | 조사 메모, 증거·스토리 기록, 엔딩 확인 |
| 최종 사건 재구성 | 동기·접근·시간·은폐의 네 항목에 대한 근거 제출 및 검증 |
| 다중 엔딩 | 증거, 재구성, 심화 조사 조건과 지목 결과에 따라 서버가 엔딩 결정 |
| 저장 및 이어하기 | 세션과 대화 기록, 조사 상태 복원 |

```mermaid
flowchart LR
    A[프롤로그] --> B[현장 조사 및 NPC 면담]
    B --> C[증거 수집 및 제시]
    C --> D[비교·퍼즐·추론]
    D --> E{챕터 진행 조건}
    E -->|미충족| B
    E -->|다음 챕터| B
    E -->|최종 조사| F[사건 재구성 및 범인 지목]
    F --> G{서버 판정}
    G -->|추가 조사| B
    G -->|종료| H[엔딩]
```

LLM은 대화와 안내를 담당하며, 증거 획득·챕터 해금·추론 인정·범인 판정·엔딩 조건은 서버의 결정적 규칙이 담당합니다. 확장판의 기본 지목 조건은 신뢰된 증거 카탈로그 기준 **증거 수와 수집 점수 각각 50% 이상**이며, 세부 진행 및 엔딩 조건은 승인된 정책에 따릅니다. 과거 10개 증거 버전의 규칙과 구분됩니다.

---

## 🏗️ 시스템 아키텍처

```mermaid
flowchart TB
    U[Player Browser] --> CF[Amazon CloudFront / HTTPS]
    CF -->|정적 리소스| S3[(Private S3)]
    CF -->|API 요청| N[Nginx / EC2]
    N --> API[FastAPI + Uvicorn]
    API --> ORCH[Agent Orchestrator]
    API --> GAME[Game Engine / Policy Evaluator]
    API --> DJ[Django 콘텐츠 승인 서비스]
    DJ --> REL[승인 콘텐츠 / Release Manifest]
    GAME <--> SQL[(SQLite GameState)]
    REL --> GAME
    ORCH --> NPC[NPC Agent]
    ORCH --> DED[Deduction Agent]
    ORCH --> HINT[Hint Agent]
    NPC --> ROUTE[Intent / Semantic Routing]
    ROUTE --> ACCESS[게임 상태 기반 접근 제어]
    ACCESS --> DENSE[Dense Search]
    ACCESS --> SPARSE[BM25 Search]
    ACCESS --> GRAPH[Graph Retrieval]
    DENSE --> EMB[Ollama BGE-M3]
    DENSE <--> Q[(Qdrant)]
    SPARSE <--> Q
    GRAPH <--> G[(Neo4j)]
    DENSE --> RRF[Multi-source RRF]
    SPARSE --> RRF
    GRAPH --> RRF
    RRF --> CTX[Authorized Context]
    CTX --> GEN[LLM 응답 생성]
    GEN --> VAL[출처 검증 / 독립 의미 검증]
    VAL --> DISP[안전한 대사 출력 및 저장]
    DISP --> GAME
    GAME -.-> TRUTH[비공개 CaseTruth]
    DED --> SAFE[승인된 읽기 전용 정보]
    HINT --> SAFE
    MCP[Session-bound Read-only MCP] --> SAFE
```

> 개념 아키텍처입니다. 선택적 기능은 실행 환경·기능 플래그·승인된 콘텐츠 릴리스에 따라 활성화됩니다. MCP는 공개 원격 도구 엔드포인트라는 의미가 아니라 서버 내부의 세션 바인딩 도구 계층입니다.

### 기술 스택

| 계층 | 사용 기술 | 역할 |
| --- | --- | --- |
| Frontend | React 18, TypeScript 5.6, Vite 5.4 | 게임 화면, 프로덕션 빌드 |
| UI / UX | React Router, Zustand, Framer Motion, Lucide React, CSS Modules | 라우팅, 클라이언트 상태, 시네마틱 연출 |
| Backend | Python 3.13+, FastAPI, Uvicorn, Pydantic | API, 타입 및 요청 검증, 게임 엔진 |
| Content Management | Django, 내부 HTTP API | 콘텐츠 승인, 릴리스와 런타임 데이터 연동 |
| LLM | OpenAI API, Ollama | NPC 생성·검증 및 로컬 AI 실행 |
| 모델 설정 | `gpt-5.6-luna`, `qwen3:8b` | 저장소 환경변수 예시 기준의 NPC 생성 모델 |
| AI 동료 형사 | Ollama `qwen3:1.7b` | 저장소 코드의 동료 형사 모델 설정값 |
| Embedding | Ollama `bge-m3` | 1,024차원 Dense 임베딩 |
| Vector DB | Qdrant 1.16.0 | Dense / BM25 Sparse 검색 및 필터링 |
| Korean NLP | Kiwi (`kiwipiepy`), BM25 | 한국어 형태소 기반 검색 |
| Graph DB | Neo4j 5.26.32, Cypher | 인물·사건·장소·증거 관계 조회 |
| Persistence | SQLite | 게임 상태 및 NPC 대화 기록 |
| Agents / Tools | 자체 Agent Registry·Orchestrator, MCP SDK | 역할별 실행 및 읽기 전용 도구 |
| Infrastructure | Docker Compose, AWS EC2, S3, CloudFront, Nginx, systemd | 데이터베이스 및 서비스 운영 |
| CI/CD | GitHub Actions, AWS SSM, 릴리스 체크섬 | 빌드·검증·배포 자동화 |
| QA | pytest, Ruff, TypeScript, Vite, Spoiler Check | 회귀·정적 검사 및 빌드 검증 |

## 🧠 AI 적용 기법

### 1. Hybrid RAG — Dense + Sparse + Graph Retrieval

| 기법 | 구현 및 적용 목적 |
| --- | --- |
| Dense Retrieval | BGE-M3 임베딩과 Qdrant Cosine 유사도로 의미가 유사한 문서·지식 카드 검색 |
| Sparse Retrieval | Kiwi 형태소 분석 및 BM25 Sparse Vector로 고유명사·사건 키워드 검색 |
| Graph RAG | Neo4j와 Cypher 기반으로 질문에 포함된 엔티티와 인물·증거 관계 탐색 |
| Entity Extraction | 자연어 질문에서 사건 관련 엔티티 추출 후 그래프 검색에 활용 |
| Reciprocal Rank Fusion (RRF) | 서로 다른 검색 점수 척도를 순위 기반으로 통합 |
| Metadata Filtering | 사건, NPC, 승인된 출처 및 현재 진행 상태에 따른 검색 후보 제한 |
| Authorized Context | 통합 검색 후보를 다시 검증하여 허용된 근거만 LLM에 전달 |
| Authorized Catalog Scan | 필요한 경우 서버가 승인한 후보 범위 내에서 보완 검색 |

Dense 유사도는 다음과 같이 계산합니다.

$$\operatorname{cos}(q,d)=\frac{q\cdot d}{\lVert q\rVert\lVert d\rVert}$$

BM25는 키워드 빈도와 문서 길이, 역문서 빈도를 반영합니다.

$$\operatorname{BM25}(q,d)=\sum_{t\in q}\operatorname{IDF}(t)\frac{f(t,d)(k_1+1)}{f(t,d)+k_1(1-b+b\frac{|d|}{\operatorname{avgdl}})}$$

검색 결과의 순위를 결합하는 RRF의 기본 개념은 다음과 같습니다. 저장소의 기본 `k` 값은 60입니다.

$$\operatorname{RRF}(x)=\sum_{m:\,x\in R_m}\frac{1}{k+\operatorname{rank}_m(x)},\quad k=60$$

통합된 후보에는 문서 청크뿐 아니라 공개 가능한 그래프 관계 및 증거 후보도 포함될 수 있습니다. 모든 후보를 그대로 생성 모델에 노출하지 않습니다.

구현: [`retriever/`](./backend/src/crimescene/retriever/) · [`multisource_rrf.py`](./backend/src/crimescene/retriever/multisource_rrf.py) · [`authorized_multisource_context.py`](./backend/src/crimescene/retriever/authorized_multisource_context.py)

### 2. NPC 페르소나 및 프롬프트 엔지니어링

| 기법 | 적용 내용 |
| --- | --- |
| Role / Persona Prompting | NPC별 역할, 성격, 말투, 응답 원칙 지정 |
| Dynamic Prompting | 현재 챕터, 수집 증거, 공개 지식, 대화 상황을 반영한 동적 프롬프트 |
| Emotion & Reaction Modeling | 감정 상태, 증거 제시, 반복 질문 등에 따른 대사 반응 |
| Evidence-conditioned Generation | 플레이어가 제시한 증거와 승인된 정보의 범위에 맞춘 대사 |
| Semantic Intent Routing | 일상 대화, 수사 질문, 후속 질문, 기억 조회, 차단 등 의도에 따른 분기 |
| Semantic Fast Path | 적용 가능한 요청을 가벼운 분기 경로에서 처리하는 선택적 최적화 |
| Conversation Memory | 세션·NPC별 이전 대화 및 승인된 문맥을 이용한 후속 질문 처리 |
| Semantic Memory | 대화 기록 기반 의미 중심 기억 응답 및 요약 |
| Contextual Refusal | 미해금 정보, 근거 부족, 보호 대상 질문에 대한 안전한 응답 |

의도 라우팅과 생성형 대사 기능에는 활성화 조건 및 기능 플래그가 있습니다. 모든 질문이 동일한 LLM 호출 경로를 타는 구조는 아닙니다.

구현: [`npc_chat_runtime.py`](./backend/src/crimescene/chat/npc_chat_runtime.py) · [`npc_semantic_router.py`](./backend/src/crimescene/chat/npc_semantic_router.py) · [`npc_semantic_memory.py`](./backend/src/crimescene/chat/npc_semantic_memory.py)

### 3. Grounded Generation 및 생성 응답 검증

```mermaid
flowchart TD
    Q[플레이어 질문] --> P[입력 보안 및 의도 분류]
    P --> A[승인된 컨텍스트 구성]
    A --> L[LLM 구조화 응답 후보]
    L --> V{원문·출처·형식 검증}
    V -->|실패| F[안전한 대체 응답]
    V -->|통과| S{의미 검증 적용 경로}
    S -->|검증 통과| D[검증된 자연어 대사]
    S -->|검증 실패| F
    S -->|기존 검증 경로| C[승인 인용 기반 대사]
    D --> H[검증된 표시 대사 서명·저장]
    C --> R[대화 기록 저장]
    H --> R
    R --> UI[플레이어 화면]
```

| 기법 | 적용 내용 |
| --- | --- |
| Structured Output | 출처, 인용문, 표시 대사 등 계약된 구조로 생성 결과 파싱 |
| Citation Grounding | 생성된 근거의 출처 ID와 승인 원문 존재 여부 검증 |
| Independent Semantic Validation (LLM-as-a-Judge) | 별도 LLM 검증 호출에서 사실 관계, 부정, 조건, 주체 및 불확실성 검사 |
| Segment-level Validation | 허용된 경로에서는 지원되는 응답 구간만 선택하고 원문 근거를 재구성해 다시 검증 |
| Source-bound Synthesis | 확인된 인용과 공개 지식에 근거한 자연어 재구성 |
| Reviewed Speech Projection | 검토된 원문 및 해시와 일치하는 경우에만 자연스러운 대사로 변환 |
| Canonical / Display Separation | 검증·저장용 원문과 사용자 화면용 대사를 분리 |
| Signed Dialogue Persistence | 생성 대사에 HMAC-SHA256 서명 및 세션·revision·질문 바인딩 적용 |
| Fail-Closed Fallback | 근거 불일치, 형식 오류, 생성·검증 실패 시 안전한 응답으로 복귀 |
| Prompt Injection Defense | 보호 정보 및 내부 지시문 노출 유도 입력을 검사하고 접근 가능한 범위를 제한 |

독립 의미 검증은 선택된 생성형 응답 경로에서 사용합니다. LLM 검증만으로 완전한 환각 제거를 보장하지 않으며, 결정적 접근 정책·출처 검증·승인된 대체 응답을 함께 적용합니다.

구현: [`npc_generative_synthesis.py`](./backend/src/crimescene/chat/npc_generative_synthesis.py) · [`npc_generative_validator.py`](./backend/src/crimescene/chat/npc_generative_validator.py) · [`npc_generative_storage.py`](./backend/src/crimescene/chat/npc_generative_storage.py) · [`npc_reviewed_dialogue_display.py`](./backend/src/crimescene/chat/npc_reviewed_dialogue_display.py)

### 4. Multi-Agent 및 MCP

| 구성 요소 | 역할 | 권한 |
| --- | --- | --- |
| NPC Agent | 사건 관계자 대화 및 증거 제시 처리 | 검증된 게임 엔진 경로를 통해서만 상태 변경 |
| Deduction Agent | 확보한 증거를 기반으로 추리 지원 | 읽기 전용 |
| Hint Agent | 현재 조사 상태 및 단계에 맞는 힌트 | 읽기 전용 |
| Agent Registry | 지원하는 Agent 등록 및 조회 | 서버 제어 |
| Agent Orchestrator | 세션·진행 단계·revision·증거 상태 검증 및 Agent 실행 | 서버 제어 |
| Read-only MCP | 세션 문맥, 수사 진행, NPC 지식 및 승인된 증거 검색 도구 | 세션에 바인딩된 읽기 전용 |

Agent 실행 전후에 서버 상태를 확인하며, 읽기 전용 Agent가 게임 상태를 변경하지 못하도록 검사합니다. MCP 도구 역시 최신 상태 및 권한을 검사합니다. Multi-Agent는 자체 Python 실행 계층이며 외부 Agent 프레임워크 기반으로 설명하지 않습니다.

구현: [`agents/`](./backend/src/crimescene/agents/) · [`mcp/server.py`](./backend/src/crimescene/mcp/server.py)

### 5. AI 동료 형사 — 규칙 기반 안내와 LLM의 결합

| 기법 | 적용 내용 |
| --- | --- |
| Player-scoped Grounding | 현재 플레이어가 확보한 증거와 공개 관계·조사 목표를 기반으로 답변 |
| Rule-based Guidance | 조사 목표와 행동 조건을 분석해 가능한 다음 행동 안내 |
| Hypothesis Management | 수사 가설, 관련 근거 및 모순을 검토하고 진행에 따라 갱신 |
| LLM-assisted Guidance | Ollama 기반 답변 및 승인된 공개 기록과 연결된 안내 |
| Asynchronous Job Handling | 동료 형사 요청을 작업 단위로 실행하고 진행 상태 및 결과 관리 |
| Scoped Conversation Memory | 세션·수사 범위에 따라 대화 기록을 분리하고 선택적 영구 저장 지원 |

동료 형사는 NPC와 별도 역할을 수행합니다. 정답 원장을 직접 전달하거나 임의로 증거를 해금하지 않으며, 규칙 기반 조사 안내와 공개 기록의 범위를 준수합니다.

구현: [`detective_investigation.py`](./backend/src/crimescene/chat/detective_investigation.py) · [`detective_ollama.py`](./backend/src/crimescene/chat/detective_ollama.py) · [`detective_jobs.py`](./backend/src/crimescene/chat/detective_jobs.py)

---

## 📂 데이터 파이프라인

```mermaid
flowchart LR
    RAW[비공개 원본 PDF / MD / JSON / JSONL] --> LOAD[Source Loader]
    LOAD --> CHECK[스키마·ID·참조 무결성 검사]
    CHECK --> SPLIT[문서 / NPC 카드 / 관계 / 정책 분리]
    SPLIT --> CHUNK[Hybrid Chunking]
    CHUNK --> D[BGE-M3 Dense]
    CHUNK --> B[Kiwi BM25 Sparse]
    D --> Q[(Qdrant)]
    B --> Q
    SPLIT --> G[엔티티·관계 변환]
    G --> N[(Neo4j)]
    SPLIT --> AP[콘텐츠 승인 및 릴리스]
    AP --> RUN[Game Runtime]
    Q --> RUN
    N --> RUN
    TR[비공개 진상 원장] -. 판정 전용 .-> RUN
```

### 적용한 데이터 처리 기법

| 기법 | 적용 내용 |
| --- | --- |
| Multi-format Parsing | PDF(PyMuPDF), Markdown, JSON, JSONL 등 원본 로딩 |
| Whole / Fixed / Semantic-fixed Chunking | 문서 전체, 문자 단위 분할, 문장·의미 경계를 고려한 혼합 분할 |
| Chunk Overlap | 청크 경계에서 문맥 손실 완화 |
| Source Metadata / Provenance | 원본 ID, 청크 위치, 출처, 접근 정책 연결 |
| Dense & Sparse Indexing | 문서 임베딩과 한국어 키워드 벡터를 Qdrant에 적재 |
| Knowledge Graph Modeling | 인물·사건·장소·증거 엔티티 및 관계를 Neo4j에 모델링 |
| Schema & Referential Integrity | Pydantic 및 데이터 검증기로 중복 ID, 참조 관계, 필수 데이터 검사 |
| Dry Run / Synchronization | 원본과 기존 DB 차이를 확인한 후 명시적으로 변경 적용 |
| Content Versioning | 콘텐츠 버전 및 승인된 릴리스 기반 실행 |
| Private Truth Isolation | 정답 원장과 관리자용 정보를 일반 RAG 및 공개 정적 리소스에서 분리 |

기본 청킹 설정(`chunking_config.py`): `semantic_fixed`, 최소 120자, 최대 800자, overlap 80자, 의미 유사도 초기 기준 0.65. 데이터 유형과 실행 설정에 따라 실제 분할 결과가 달라질 수 있습니다.

| 저장소 | 저장 데이터 |
| --- | --- |
| Qdrant | Dense/Sparse 벡터, 청크, 검색 메타데이터 |
| Neo4j | 사건 엔티티, 관계, 이벤트 |
| SQLite | GameState, 대화 세션, 대화 기록 |
| Django 콘텐츠 계층 | 승인 증거 조건, NPC 카드, 스토리 및 콘텐츠 릴리스 연동 |
| 서버 전용 파일 | 원본 사건 데이터, 승인 매니페스트, 비공개 정답 원장 및 보호 리소스 |

초기 버전에서는 플레이어 문서 28개, NPC 카드 88개, 검색 청크 116개, 접근 정책 153개, Neo4j 엔티티 39개·관계 37개로 구성했습니다. 이는 **초기 버전 기록**이며, 확장판의 실제 적재 및 승인 수량으로 해석하지 않습니다.

구현: [`ingest/`](./backend/src/crimescene/ingest/) · [`db/data_pipeline.py`](./backend/src/crimescene/db/data_pipeline.py) · [`scenario/`](./backend/src/crimescene/scenario/)

## ⚙️ 게임 엔진 및 서비스 설계

| 기법 | 적용 내용 |
| --- | --- |
| Server-authoritative State | 서버의 `GameState`를 유일한 게임 판정 기준으로 사용 |
| Finite State / Rule-based Engine | 프롤로그·수사·지목·종료 및 챕터 해금 조건을 명시적 규칙으로 관리 |
| Event-driven Trigger | 검증된 NPC 대화·증거 수집·비교·추론 등에 따른 진행 이벤트 처리 |
| Policy-based Access Control | NPC·증거·챕터·승인 조건별 정보 접근 검사 |
| Optimistic Concurrency Control | `revision` 불일치 요청 거부 및 최신 상태 검증 |
| Atomic Transaction | 상태 변경 및 대화·이벤트 저장의 원자성 확보 |
| Idempotency | 중복 증거 수집, 완료된 추론 및 재구성 등 재요청 처리 |
| Deterministic Verification | 퍼즐·추론·사건 재구성·지목을 서버 정책에 따라 판정 |
| Independent Proof Sources | 확장판 재구성 정책에서 증거 출처 독립성과 승인된 조합 검증 |
| Public Projection | 인물 관계·타임라인·증거 등 화면에 공개 가능한 데이터만 반환 |
| Consent & Protected Content | 보호 대상 증거의 동의 및 승인 상태 검증 |
| Stale Response Guard | 클라이언트에서 이전 세션·revision 응답이 최신 상태를 덮지 않도록 처리 |

게임 결과의 일관성을 위해 LLM의 생성 결과가 곧바로 증거를 지급하거나 엔딩을 결정하지 않습니다.

## 🔐 보안 및 안정성

| 영역 | 적용 기법 |
| --- | --- |
| 세션 보안 | 소유권 검증, 서명 기반 세션 토큰, HttpOnly 쿠키 및 운영 HTTPS Secure 설정 |
| 정보 유출 방지 | 검색 전·후 접근 제어, NPC별 지식 범위, 출력 근거 검사, Fail-Closed |
| 입력 검증 | Pydantic, 요청 길이 제한, 보호 질문 검사 |
| 권한 분리 | 승인 콘텐츠 서비스와 게임 API 분리, Agent 읽기 전용 권한 제한 |
| 데이터 무결성 | revision 검증, 원자적 커밋, 원문·출처 검증, SHA256 및 HMAC 서명 |
| 비공개 콘텐츠 | 정답·보호 이미지의 서버 전용 저장, 세션별 접근 검증, `private, no-store` |
| 비밀 관리 | API 키와 비밀키는 환경변수 및 서버 전용 설정으로 관리 |
| 프론트엔드 | 일반 문자열 렌더링, 서버 기준 상태 갱신, 정적 빌드 스포일러 검사 |
| 운영 보호 | Nginx 요청·연결 제한, NPC Admission Gate, 타임아웃 및 안전한 대체 응답 |

---

## ☁️ 인프라 및 CI/CD

```mermaid
flowchart LR
    DEV[GitHub Feature Branch / PR] --> CI[GitHub Actions]
    CI --> QA[Build / Test / Spoiler Check]
    QA --> ART[버전별 배포 아카이브 및 Manifest]
    ART --> HASH[SHA256 / 파일 목록 / 무결성 검증]
    HASH --> S3[Amazon S3]
    HASH --> SSM[AWS Systems Manager]
    SSM --> EC2[EC2 서비스 배포]
    EC2 --> NG[Nginx]
    EC2 --> FA[FastAPI / systemd]
    EC2 --> DJ[Django / systemd]
    EC2 --> DB[SQLite / Qdrant / Neo4j / Ollama]
    S3 --> CF[CloudFront]
    NG --> CF
    CF --> U[Player]
```

| 구성 요소 / 기법 | 역할 |
| --- | --- |
| Amazon EC2 | 백엔드 및 내부 콘텐츠 서비스 실행 |
| Amazon S3 + CloudFront | 프론트엔드 정적 리소스 배포 및 CDN 제공 |
| Origin Access Control (OAC) | S3 직접 공개를 제한하고 CloudFront를 통한 정적 파일 제공 |
| Nginx Reverse Proxy | API 전달, 요청 제한 및 연결 제한 |
| systemd | FastAPI·Django 등 서비스 실행 관리 |
| Docker Compose | Qdrant·Neo4j 개발 환경 및 볼륨 관리 |
| GitHub Actions | PR 검증 및 배포 워크플로 |
| AWS SSM | 서버 배포 명령 실행 및 결과 확인 |
| Release Manifest / Checksum | 소스 버전, 아카이브와 파일 무결성 검사 |
| Versioned Deployment / Rollback | 버전별 릴리스 관리 및 이전 버전 복구 경로 확보 |
| Admission Control | 동시 NPC 처리 슬롯 및 대기 제한을 통한 과부하 방지 |
| 운영 모니터링 | 헬스 체크, 서비스 상태, 요청 지연과 오류 기록 확인 |

운영 배포는 환경별 승인된 릴리스·설정과 권한을 필요로 합니다. 실제 인스턴스 식별자, 비밀키, 내부 경로 및 비공개 원본은 이 문서에 공개하지 않습니다.

구현 참고: [`deploy/scripts/publish_staging.py`](./deploy/scripts/publish_staging.py)

---

## 📊 테스트 및 성능 검증

### 자동화 회귀 및 플레이 검증

| 검증 항목 | 결과 / 범위 |
| --- | --- |
| 2026-12-15 전체 백엔드 회귀 테스트 (최종 QA 핫픽스 작업 브랜치) | **7,523 passed / 55 skipped / 0 failed** |
| 회귀 실행 시간 | 746.60초 (12분 26초) |
| 실행된 테스트 통과율 | 100% (skip 제외) |
| 프론트엔드 검증 | TypeScript / Vite 빌드 및 스포일러 검사 통과 기록 |
| 게임 플레이 검증 | 프롤로그~CH04, 사건 재구성, 심화 엔딩까지 실제 플레이 기록 |
| 자동화 검증 대상 | 게임 규칙, 접근 정책, RAG, NPC 생성·검증, 세션·API, 추론·엔딩, 보호 콘텐츠 |

위 수치는 2026-12-15 팀의 로컬 테스트 실행 로그 기준입니다. README 변경 시 테스트를 재실행한 결과가 아니며, 작업 브랜치 테스트 통과가 이후 모든 배포 버전과 브라우저 조합의 정상 동작을 보장하지 않습니다. Skip 사유는 이 요약에 포함하지 않습니다.

### 오프라인 검색 품질 평가

초기 개발 단계의 동일한 29개 평가 질문을 대상으로 검색 기법을 비교했습니다.

| 방식 | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |
| --- | ---: | ---: | ---: | ---: |
| Dense | 1.0000 | 1.0000 | 0.9828 | 0.9793 |
| BM25 | 0.9655 | 1.0000 | 0.9770 | 0.9669 |
| **Dense + BM25 Hybrid (RRF)** | **1.0000** | **1.0000** | **1.0000** | **0.9921** |

| 평가 지표 | 의미 |
| --- | --- |
| Recall@K | 상위 K개 검색 결과에 포함된 정답 근거 비율 |
| MRR@K | 처음 등장하는 정답 근거 순위의 역수 평균 |
| nDCG@K | 검색 결과의 관련도와 순위 품질을 정규화한 값 |

Hybrid 방식은 해당 29개 질문에서 Dense 대비 MRR과 nDCG가 개선되었습니다. 별도 3문항에서는 항상 우세하지 않았으므로 Gold Label 독립 검수 및 평가셋 확대가 필요합니다. 이 수치는 Graph RAG의 독립 기여도나 LLM 응답 정확도, 실사용자 A/B 테스트 결과가 아닙니다.

### RAG 검색 지연 최적화

| 지표 | 변경 전 | 변경 후 |
| --- | ---: | ---: |
| RAG 검색 평균 | 약 6.47초 | 약 0.50초 |
| Dense Qdrant 요청 | 약 2,044ms | 약 10~31ms |
| BM25 Qdrant 요청 | 약 2,048ms | 약 6~31ms |

Qdrant 로컬 연결 경로를 명시한 이후 관측된 값으로, 평균 검색 지연은 약 **92.3% 감소**했습니다. 서로 다른 반복 측정 집합을 비교한 기록이며 LLM 생성·브라우저 렌더링 시간은 포함하지 않습니다.

### 성능 최적화 및 QA 기법

| 구분 | 적용 내용 |
| --- | --- |
| 검색 | Dense/Sparse 통합, 승인 후보 범위 제한, 로컬 DB 연결 경로 최적화 |
| LLM | 의도별 분기, 승인된 대사 경로, 타임아웃·안전한 fallback, 동시 요청 제어 |
| 프론트엔드 | 정적 리소스 CDN 제공, 이미지 미리 로딩, 상태 캐시, Vite 번들 빌드 |
| 테스트 | Unit / Integration / Regression / API Contract / 수동 E2E Playtest |
| 보안 테스트 | 미해금 증거 및 NPC 정보, 권한 우회, 정답 유출, 보호 리소스 접근 검사 |
| 배포 검증 | 아카이브·파일 체크섬, 서비스 헬스 체크 및 운영 화면 확인 |

기존 평가 보고서: [RAG 평가 보고서](./docs/reports/issue-32-rag-evaluation.md)

---

## 🚀 로컬 실행 방법

Windows PowerShell 기준입니다. Git, Python 3.13, uv, Node.js/npm, Docker Desktop, Ollama가 필요합니다.

> **주의:** 저장소만 복제하면 실제 사건 전체를 진행할 수 없습니다. 비공개 CASE-001 원본·서버 전용 진상 원장·확장판 승인 콘텐츠 및 런타임 바인딩을 팀 담당자로부터 별도로 전달받아야 합니다. 아래는 기존 로컬 개발 환경의 기본 구성입니다. 확장판 운영 환경은 별도의 승인 릴리스 설정이 필요합니다.

### 1. 저장소 복제 및 환경 설정

```powershell
git clone https://github.com/SKNETWORKS-FAMILY-AICAMP/SKN36-3rd-2Team.git
cd SKN36-3rd-2Team
git switch dev

if (!(Test-Path .env)) { Copy-Item .env.example .env }
if (!(Test-Path backend/.env)) { Copy-Item backend/.env.example backend/.env }
```

루트와 `backend/.env`에 동일한 Neo4j 비밀번호를 설정합니다. 나머지 환경변수는 [`backend/.env.example`](./backend/.env.example)과 팀 실행 가이드를 기준으로 작성합니다.

```dotenv
CRIMESCENE_ENABLE_CHAT=true
CRIMESCENE_COOKIE_SECURE=false
CRIMESCENE_CASE001_ROOT=.local/case001_v7_1
CRIMESCENE_DB_PATH=data/game_state.sqlite3
CRIMESCENE_SESSION_SECRET=replace_with_random_secret
CRIMESCENE_CASE_TRUTH_PATH=서버_전용_정답_원장_경로
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen3:8b
OLLAMA_BASE_URL=http://localhost:11434
QDRANT_URL=http://127.0.0.1:6333
```

로컬 HTTP에서만 `CRIMESCENE_COOKIE_SECURE=false`를 사용합니다. 실제 비밀키를 저장소에 커밋하지 마세요.

### 2. 데이터베이스 및 모델 준비

```powershell
docker compose up -d
ollama pull bge-m3
ollama pull qwen3:8b
```

OpenAI를 생성 모델로 사용할 경우 `LLM_PROVIDER=openai`와 서버 환경변수의 API 키를 설정합니다. 임베딩용 Ollama BGE-M3는 계속 필요합니다.

### 3. 백엔드 설치 및 실행

```powershell
cd backend
uv sync --locked

# 데이터베이스 변경 계획 확인 (Dry Run)
uv run python -m crimescene.db.data_pipeline --root ../.local/case001_v7_1

# 신규 로컬 환경에서 초기 적재가 필요한 경우에만 실행
uv run python -m crimescene.db.data_pipeline --root ../.local/case001_v7_1 --apply

uv run uvicorn crimescene.api.main:app --host 127.0.0.1 --port 8000
```

- API 문서: <http://127.0.0.1:8000/docs>
- Qdrant: <http://127.0.0.1:6333>
- Neo4j Browser: <http://127.0.0.1:7474>

### 4. 프론트엔드 실행

새 PowerShell 창에서 프로젝트 루트로 이동한 후 실행합니다.

```powershell
cd frontend
npm ci
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

접속: <http://127.0.0.1:5173/>

상세 가이드: [팀원 로컬 실행 가이드](./docs/TEAM_SETUP.md) · [프론트엔드 README](./frontend/README.md)

### 5. 테스트 및 빌드

```powershell
# 프로젝트 루트 기준
Set-Location (git rev-parse --show-toplevel)
Push-Location backend
uv run ruff check .
uv run pytest -q
Pop-Location

Push-Location frontend
npm ci
npm run build
npm run spoiler
Pop-Location
```

## 📁 프로젝트 구조

```text
SKN36-3rd-2Team/
├── backend/
│   ├── src/crimescene/
│   │   ├── agents/        # Multi-Agent 계약·Registry·Orchestrator
│   │   ├── api/           # FastAPI 및 콘텐츠 서비스 연동
│   │   ├── chat/          # NPC 대화, 의미 라우팅, 생성 및 검증
│   │   ├── db/            # 데이터베이스 적재 및 연결
│   │   ├── ingest/        # 원본 파싱, 청킹, 임베딩
│   │   ├── mcp/           # 세션 바인딩 읽기 전용 도구
│   │   ├── retriever/     # Dense/BM25/Graph RAG 및 접근 제어
│   │   ├── scenario/      # 게임 규칙, 접근 정책, 증거·엔딩 판정
│   │   └── trigger/       # 이벤트 및 원자적 대화 저장
│   ├── tests/             # 자동화 회귀 및 통합 테스트
│   └── scripts/           # 평가 및 검증 스크립트
├── frontend/
│   ├── public/assets/     # 공개 이미지 및 정적 리소스
│   ├── scripts/           # 스포일러 검사
│   └── src/
│       ├── screens/       # 게임 화면
│       ├── components/    # 공통 UI
│       ├── api/           # API 통신
│       └── store/         # Zustand 상태 관리
├── deploy/                # 배포 스크립트 및 구성
├── docs/                  # 설계, 평가 보고서 및 실행 가이드
├── compose.yaml           # 로컬 데이터베이스 구성
└── README.md
```

주요 경로 중심으로 표시했으며 전체 디렉터리 트리는 아닙니다.

## 🛠️ 향후 개선 방향

- 확장판 데이터 기준 독립 평가셋 확대 및 Graph Retrieval의 기여도 분리 측정
- NPC의 대화 자연스러움·일관성·근거 충실도 정량 평가 확대
- LLM 호출 횟수, 토큰 사용량, 응답 지연 및 동시 접속 부하 평가 고도화
- 신규 플레이어 기준 진행 난이도 및 전체 엔딩 도달 경로의 브라우저 검증 확대
- 중복 코드 정리와 API 모듈·서비스 분리 등 배포 이후 점진적 기술 부채 개선

---

> **마지막 기록은 남아 있습니다. 진실을 완성하는 것은 플레이어의 질문입니다.**

**SK Networks Family AI Camp 36기 · 3·4차 단위 프로젝트 · 2팀**
