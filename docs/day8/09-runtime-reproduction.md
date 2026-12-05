# Day 8 - Runtime 재현 및 백업 가이드

## 1. 구성

| 서비스 | 포트 |
|---|---:|
| FastAPI | 8000 |
| Django Expanded | 18004 |
| Qdrant | 6333 |
| Neo4j HTTP | 7474 |
| Neo4j Bolt | 7687 |
| Ollama | 11434 |

모든 내부 서비스는 외부 사용자에게 직접 노출하지 않는다.

## 2. 의존성 설치

프로젝트 루트에서:

    uv sync --locked --project backend
    uv sync --locked --project backend/django_service
    docker compose config --quiet
    docker compose up -d
    ollama pull bge-m3

FastAPI와 Django는 별도 Python 환경을 사용한다.

Ollama 모델 태그가 동일해도 실제 모델 파일이
달라질 수 있으므로 모델 digest를 기록하고 비교한다.

## 3. 비공개 Runtime 자료

현재 릴리스 재현에 필요한 주요 경로:

    .local/case001_v7_1/
    .local/case001_1120_source/content/case001/
    .local/case001_1120_runtime/catalog.draft.json
    .local/case001_1120_rag/
    .local/case001_1120_rag_revision1/
    .local/case001_1120_rag_revision2/
    .local/case001_1120_release/issue165.sqlite3
    .local/case001_1120_release/service-token.txt

기존 승인 데이터와 SHA-256을 유지하여 안전하게 전달한다.

향후 승인된 퍼즐 및 판정 원장도
별도 비공개 자료로 공급해야 한다.

Git Clone만으로 전체 콘텐츠를 재현할 수 없다.

## 4. 콘텐츠 릴리스 공급

1. 승인된 스토리 및 증거 원본 확인
2. 콘텐츠 ID 및 버전 일치 확인
3. 승인 계약 검토
4. 기존 DB 백업
5. 신규 릴리스 발행
6. 릴리스 Manifest SHA-256 확인
7. RAG Dataset 및 컬렉션 Binding 확인
8. Runtime 초기화 및 HTTP 검증

기존 v0.15.0은 LOCAL_INTEGRATION_TEST 범위이다.
기존 릴리스 직접 수정이나 미승인 콘텐츠 활성화를 금지한다.

현재 Runtime의 릴리스 및 챕터 검증 조건도
신규 승인 릴리스에 맞추어 검토해야 한다.

상세 공급 절차:

- [콘텐츠 릴리스](../day6/02-content-release.md)
- [기존 Runtime 가이드](../day6/07-runtime-guide.md)
- [판정 원장 Runtime](../day9/10-expanded-case-truth-runtime.md)

## 5. RAG Dataset 구축

기존 Dataset 생성 모듈:

    python -m crimescene.ingest.expanded_dataset --help

필요 입력:

- --catalog
- --npc-catalog
- --legacy
- --output

기본 Dataset 생성은 staging 데이터 생성이다.
동일 명령만으로 revision2 승인 Dataset을 재현할 수 없다.

현재 revision2는 승인된 Manifest와 자료를
그대로 복원하는 방식을 우선한다.

## 6. Qdrant 재현

현재 승인 Binding:

- case001_rag_1120_revision2
- RAG 레코드: 138
- Embedding: BGE-M3
- Dimension: 1024

backend 디렉터리에서 읽기 전용 계획 검증:

    python -m crimescene.db.expanded_qdrant_ingest --root ../.local/case001_1120_rag_revision2 --collection case001_rag_1120_revision2

기본 실행은 dry-run이다.
--apply는 별도 승인된 적재 작업에서만 사용한다.

해당 모듈은 기존 legacy 및 보호 staging 컬렉션이
존재해야 하는 조건을 포함한다.

완전히 빈 신규 Qdrant에서는 필요한 기존 컬렉션을
먼저 안전하게 복원해야 한다.

기존 보호 컬렉션을 강제로 삭제하거나 재생성하지 않는다.

## 7. Neo4j 재현

backend 디렉터리에서 dry-run:

    python -m crimescene.db.expanded_neo4j_ingest --catalog ../.local/case001_1120_runtime/catalog.draft.json

검증 기준:

- 확장판 Graph Node: 42
- 확장판 Graph Edge: 111
- 실제 공개 Graph Edge: 0

현재 동기화 명령은 development 및 로컬 Neo4j를 전제로 한다.

운영 환경에 바로 --apply를 실행하지 않는다.
기존 Graph Snapshot과 일치하는지 확인한 후 작업한다.

DETACH DELETE가 포함된 테스트는
독립된 7688 테스트 Neo4j에서만 실행한다.

## 8. Django 실행

현재 확장판 검증 환경은
issue165.sqlite3 및 서비스 토큰을 사용한다.

검증용 Django 서버는 SQLite를 mode=ro로 연결한다.
기존 DB를 사용하는 일반 manage.py runserver 명령과
확장판 DB 연결 절차를 혼동하지 않는다.

#183에서 검증한 Django 실행 및 승인 격리 절차를 참고한다.

- [서비스 통합 검증](06-final-service-integration.md)
- [기존 Live Integration](../day6/04-live-service-integration.md)

Django runserver는 로컬 개발용이다.
운영 서버는 별도의 WSGI/ASGI 실행 환경을 구성해야 한다.

## 9. FastAPI 실행

backend 디렉터리에서:

    $env:CRIMESCENE_EXPANDED_RELEASE_VERSION = "v0.15.0"
    $env:CRIMESCENE_REQUIRE_EXPANDED_TRUTH = "false"
    $env:CRIMESCENE_COOKIE_SECURE = "false"

    & .\.venv\Scripts\python.exe -m uvicorn crimescene.api.expanded_main:app --host 127.0.0.1 --port 8000 --workers 1

현재 SQLite 기반 검증은 worker 1개로 진행하였다.

이 구성은 로컬 개발용이다.
운영 배포에서는 승인 원장 필수 모드와 HTTPS를 검증한다.

## 10. 상태 확인

    GET http://127.0.0.1:18004/api/health/
    GET http://127.0.0.1:8000/health/live
    GET http://127.0.0.1:8000/health/ready

초기화 실패 시 다음 순서로 점검한다.

1. 외부 서비스 연결
2. 내부 서비스 인증
3. 콘텐츠 릴리스 버전
4. Manifest SHA-256
5. RAG Binding 및 컬렉션
6. 게임 DB 접근 권한
7. 세션 Secret 및 환경변수

## 11. SQLite 백업

대상:

- 확장판 게임 DB
- Django 콘텐츠 DB

백업 전 실제 사용 경로를 확인한다.

SQLite Backup API를 이용하여
실행 중 DB의 일관된 백업을 생성하거나,
서비스 정지 후 일관된 파일 백업을 수행한다.

단순히 실행 중인 SQLite 메인 파일만 복사하지 않는다.
WAL 및 SHM 상태에 따라 최신 데이터가 누락될 수 있다.

백업 절차:

1. 원본 경로 확인
2. 새 백업 경로 생성
3. SQLite Backup API 사용
4. 백업 DB integrity_check 실행
5. 백업 암호화 및 접근 권한 제한
6. 별도 환경에서 복원 테스트

복구 전 현재 DB도 백업한다.
운영 원본 위에 검증되지 않은 DB를 덮어쓰지 않는다.

## 12. Qdrant 및 Neo4j 백업

Qdrant:

- 승인 컬렉션별 Snapshot
- 컬렉션 이름 및 데이터 포인트 수 기록
- 복원 후 Vector Dimension 및 검색 검증

Neo4j:

- 지원되는 Dump 및 Restore 절차 사용
- 원본 버전 및 관계 수 기록
- 복원 시 기존 데이터와 충돌 여부 확인

실행 중인 Docker 볼륨을 무조건 복사하지 않는다.
Docker Compose down -v 실행을 금지한다.

현재 신규 서버 전체 백업 복구 검증은 미완료이다.
