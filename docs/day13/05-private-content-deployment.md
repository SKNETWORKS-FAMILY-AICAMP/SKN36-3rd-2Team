# Day 13 - STEP 05. AWS 비공개 콘텐츠 및 승인 데이터 배포

## 1. 작업 개요

| 항목 | 내용 |
|---|---|
| Issue | #283 |
| Parent Issue | #278 |
| Branch | infra/283-aws-private-content |
| 작업일 | 2026-12-01 |
| 대상 환경 | AWS Staging |
| AWS Region | ap-southeast-2 |
| Case ID | CASE-001 |
| Content Version | case001_1120 |
| Source Release Version | v0.15.0 |
| 기존 승인 Scope | LOCAL_INTEGRATION_TEST |
| Staging 승인 Scope | STAGING_INTEGRATION_TEST |

## 2. 작업 목적

- 기존 비공개 콘텐츠의 안전한 AWS 이전
- 기존 승인 Manifest 및 Checksum 보존
- Qdrant 및 Neo4j 실제 데이터 초기 적재
- Django 콘텐츠 DB와 게임 상태 DB 분리
- 기존 사용자, 관리자 및 세션 데이터 배포 제외
- Staging 전용 콘텐츠 승인 정책 구현
- 미승인 콘텐츠의 Fail-Closed 접근 제어 유지

## 3. AWS 배포 아키텍처

```mermaid
flowchart TD
    A[Local Content] --> B[Allowlist ZIP Package]
    B --> C[Private S3 Temporary Transfer]
    C --> D[EC2 Private Storage]
    D --> E[Qdrant Revision2]
    D --> F[Neo4j Graph]
    D --> G[Django Content Database]
    H[Staging Approval Gate] --> I[Django Release Endpoint]
    I --> J[FastAPI Release Runtime]
    H --> J
    J --> K[PolicyEvaluator]
    E --> K
    F --> K
    J --> L[Separate Game State Database]
```

임시 S3 Bucket과 전송용 IAM 정책은 데이터 이전 후 삭제하였다.

## 4. 비공개 콘텐츠 패키징

| 구성 | 파일 수 |
|---|---:|
| Runtime JSON | 5 |
| RAG Revision2 | 4 |
| Source Content | 8 |
| Django Content Fixture | 1 |
| Deployment Manifest | 1 |
| 합계 | 19 |

### 4.1 콘텐츠 패키지 검증

| 검증 항목 | 결과 |
|---|---|
| ZIP Size | 292409 bytes |
| File Allowlist | PASS |
| ZIP Integrity | PASS |
| File SHA256 | PASS |
| Archive SHA256 | PASS |
| Git Tracking Exclusion | PASS |

Archive SHA256:

`879f507232062fe259d5605e58d154b23f4fd2372c5ed33ff160b0b03248af54`

### 4.2 배포 제외 대상

- 기존 서비스 토큰
- API Key 및 인증 비밀정보
- 개인 게임 상태 DB
- 기존 Django 관리자 및 로그인 세션
- 로컬 백업 및 테스트 데이터
- 사용하지 않는 이전 RAG Revision
- 미확보 최종 판정 원장 및 퍼즐 파일

## 5. AWS 비공개 콘텐츠 전송

### 5.1 전송 정책

| 항목 | 적용 결과 |
|---|---|
| Public Access Block | 전체 차단 |
| Server-side Encryption | SSE-S3 |
| Object Ownership | BucketOwnerEnforced |
| EC2 인증 | Instance Profile |
| Temporary IAM Action | s3:GetObject |
| Temporary IAM Resource | 지정된 ZIP 객체 1개 |
| Temporary IAM Expiration | 2시간 |
| Transport Encryption | HTTPS |
| Archive Integrity | SHA256 |

### 5.2 리소스 정리

| 항목 | 결과 |
|---|---|
| 콘텐츠 전송용 S3 Bucket | 삭제 완료 |
| 백엔드 전송용 S3 Bucket | 삭제 완료 |
| 잔존 S3 Bucket | 0 |
| 임시 IAM 정책 | 삭제 완료 |
| Parameter Store Guard | 유지 |
| AmazonSSMManagedInstanceCore | 유지 |
| CloudShell 임시 파일 | 삭제 완료 |

S3 정리 과정에서 빈 응답 및 페이지네이션 관련 검증 오류가 발생하였다.
실제 Contents 배열과 IsTruncated를 확인하는 방식으로 수정하여
객체 및 Bucket 삭제를 최종 검증하였다.

## 6. 서버 저장 경로 및 권한

| 경로 | 용도 |
|---|---|
| /opt/case001/app/backend | 백엔드 소스 |
| /var/lib/case001/private/case001_1120-v0.15.0 | 비공개 콘텐츠 |
| /var/lib/case001/django/content.sqlite3 | Django 콘텐츠 DB |
| /var/lib/case001/game/game.sqlite3 | 신규 게임 상태 DB 예정 |
| /var/lib/case001/private/staging-approval.json | Staging 승인 계약 예정 |

| 대상 | Owner | Permission |
|---|---|---|
| Private Directory | root:case001 | 750 |
| Private Content File | root:case001 | 640 |
| Backend Source File | root:case001 | 640 |
| Django Content Database | case001:case001 | 600 |
| Game State Directory | case001:case001 | 750 |

### 6.1 권한 검증

- Application Content Read: PASS
- Application Content Write Denied: PASS
- Unprivileged Content Read Denied: PASS
- Database Access Control: PASS

게임 상태 DB는 아직 생성되지 않았다.
HTTP를 통한 외부 콘텐츠 노출 여부는 서비스 배포 이후 검증한다.

## 7. Qdrant 초기 적재

### 7.1 구성

| 항목 | 값 |
|---|---|
| Collection | case001_rag_1120_revision2 |
| Endpoint | http://127.0.0.1:6333 |
| Expected Records | 138 |
| Embedding Model | bge-m3 |
| Dense Vector Dimension | 1024 |
| Dense Distance | Cosine |
| Sparse Vector | BM25 |
| Sparse Modifier | IDF |

### 7.2 신규 모듈

`backend/src/crimescene/db/staging_qdrant_bootstrap.py`

- 기존 로컬 적재 로직 유지
- Staging 환경 전용 초기 적재
- Source Release Checksum 검증
- RAG Manifest Binding 검증
- Revision2 보안 검증
- 기존 데이터 수정 및 삭제 차단
- Dry Run 및 최종 Snapshot 검증

### 7.3 AWS 실제 적재 결과

| 항목 | 결과 |
|---|---:|
| Initial Collections | 0 |
| Added Records | 138 |
| Updated Records | 0 |
| Sparse Updated Records | 0 |
| Deleted Records | 0 |
| Final Records | 138 |
| Final Changes | 0 |
| Final Read-only Unchanged | 138 |

기존 Legacy Collection을 AWS에 불필요하게 복제하지 않았다.

## 8. Neo4j 초기 적재

### 8.1 구성

| 항목 | 값 |
|---|---|
| Endpoint | bolt://127.0.0.1:7687 |
| Database | neo4j |
| Expected Nodes | 42 |
| Expected Relationships | 111 |
| Credential Source | AWS SSM Parameter Store |

### 8.2 신규 모듈

`backend/src/crimescene/db/staging_neo4j_bootstrap.py`

- Catalog SHA256 검증
- Staging 환경 및 Loopback URI 검증
- 기존 데이터 존재 여부 검사
- 기존 Snapshot Writer 재사용
- Transaction 내부 Snapshot 검증
- 동일 Snapshot 재실행 시 변경 없음

### 8.3 AWS 실제 적재 결과

| 항목 | 결과 |
|---|---|
| Initial State | EMPTY |
| Created Nodes | 42 |
| Created Relationships | 111 |
| Final Snapshot | VERIFIED |
| Final Read-only Plan | NO CHANGES |

초기 빈 데이터베이스에서 01N50 및 01N52 경고가 발생하였으나
실제 Graph 생성 및 최종 Snapshot 검증은 성공하였다.

## 9. Django 콘텐츠 데이터베이스

### 9.1 원본 데이터 검증

| 항목 | 결과 |
|---|---|
| Source SQLite Integrity | PASS |
| External FK Dependencies | 0 |
| Foreign Key Violations | 0 |
| Content Models | 13 |
| Content Records | 532 |

### 9.2 콘텐츠 인벤토리

| Model | Records |
|---|---:|
| Case | 1 |
| Chapter | 5 |
| Character | 10 |
| CharacterRelationship | 58 |
| ContentRelease | 15 |
| Evidence | 30 |
| EvidenceLink | 23 |
| EvidencePrerequisite | 28 |
| NPCCard | 140 |
| NPCDialogueTrigger | 166 |
| Objective | 25 |
| Scene | 30 |
| StoryEvent | 1 |
| Total | 532 |

### 9.3 AWS 복원 검증

| 항목 | 결과 |
|---|---|
| Database Migration | PASS |
| Fixture Restore | PASS |
| Roundtrip Content Match | PASS |
| SQLite Integrity | PASS |
| Foreign Key Integrity | PASS |
| Existing Auth Users | 0 |
| Existing Sessions | 0 |
| Existing Admin Logs | 0 |
| Release History | 15 |
| Database Size | 1232896 bytes |

Fixture SHA256:

`d9cd32a86acbeb76e2927652c1de73c273c4e158df8c38e30192220bf8dd5441`

복원 직후 Database SHA256:

`5f1b8f31e9beab362ae4dc0c5863aaa8cb6454f2519262c1d0ca82889db538eb`

DB 파일의 SHA256은 복원 시점의 값이며 이후 정상적인 DB 쓰기에 따라
변경될 수 있다.

### 9.4 임시 데이터베이스 정리 이슈

Windows 환경에서 SQLite Connection이 열린 상태로 임시 디렉터리를
삭제하는 과정에서 PermissionError가 발생하였다.

Fixture 추출 및 복원 검증은 완료되었으며, 생성된 Fixture의 크기와
SHA256을 별도로 재검증하였다.

AWS 복원 스크립트에서는 contextlib.closing과 connections.close_all을
사용하여 데이터베이스 연결을 명시적으로 종료하도록 보완하였다.

## 10. Backend Runtime

### 10.1 EC2 설치 버전

| Component | Version |
|---|---|
| Python | 3.13.18 |
| uv | 0.13.10 |
| FastAPI | 0.162.2 |
| Uvicorn | 0.54.0 |
| Django | 5.2.19 |
| Django REST Framework | 3.16.1 |
| OpenAI | 3.46.0 |
| MCP | 2.3.0 |
| Qdrant Client | 1.16.0 |
| Neo4j Driver | 6.4.1 |
| Ollama Client | 0.6.3 |
| KiwiPiePy | 0.24.1 |

FastAPI와 Django의 가상환경을 분리하고 uv.lock을 사용하였다.

### 10.2 초기 적재용 소스 패키지

| 항목 | 값 |
|---|---|
| Git Tree | e92eee0e2ae6dc6900feec2117bda9d22d1daaa7 |
| Files | 280 |
| Size | 616099 bytes |
| Integrity | PASS |
| Dependency Lock | PASS |

Archive SHA256:

`38276e3e5e6180453fd384cc7eb6afc716883b5e07edec45d84e6b01f223bcc8`

이 패키지는 초기 데이터 적재용 중간 버전이다.
이후 구현한 Staging Approval Gate 및 Runtime 경로 수정은
#284에서 신규 소스 배포 시 반영해야 한다.

## 11. Staging Runtime 환경변수

| Variable | Staging Configuration |
|---|---|
| APP_ENV | staging |
| DJANGO_CONTENT_DB_PATH | /var/lib/case001/django/content.sqlite3 |
| CRIMESCENE_EXPANDED_CONTENT_ROOT | /var/lib/case001/private/case001_1120-v0.15.0 |
| CRIMESCENE_EXPANDED_DB_PATH | /var/lib/case001/game/game.sqlite3 |
| CRIMESCENE_EXPANDED_RELEASE_VERSION | v0.15.0 |
| DJANGO_CONTENT_SERVICE_TOKEN | SecureString 주입 예정 |
| CRIMESCENE_SESSION_SECRET | SecureString 주입 예정 |
| CRIMESCENE_COOKIE_SECURE | true 설정 예정 |

Development 환경은 기존 로컬 경로 및 인증 방식을 유지한다.

Staging 환경에서는 다음 조건을 검증한다.

- 외부 콘텐츠 디렉터리 존재 여부
- Release Version 명시 여부
- Django 콘텐츠 DB의 고정 저장 경로
- 신규 게임 상태 DB의 고정 저장 경로
- Symbolic Link 여부
- Service Token 유효성

## 12. Staging Approval Gate

### 12.1 승인 정책

기존 LOCAL_INTEGRATION_TEST Manifest를 변경하지 않는다.
별도의 Staging Approval 계약을 Release Version 및 Checksum에 결합한다.

| Field | 검증 조건 |
|---|---|
| status | APPROVED |
| scope | STAGING_INTEGRATION_TEST |
| case_id | CASE-001 |
| content_version | case001_1120 |
| release_version | 원본 Release와 일치 |
| release_checksum | 원본 Manifest Checksum과 일치 |
| approved_by | 실제 승인자 기록 |
| approval_ref | 실제 승인 근거 |

승인 파일은 root 소유의 서버 전용 파일로 관리한다.

승인자의 신원을 암호학적으로 인증하는 방식은 아니며,
신뢰된 서버 관리자에 의한 실제 승인 기록 배치를 전제로 한다.

### 12.2 승인 파일 보안

| 항목 | 설정 |
|---|---|
| Approval Path | /var/lib/case001/private/staging-approval.json |
| File Owner | root |
| Intended Group | case001 |
| File Permission | 640 |
| Parent Directory Permission | 750 |
| Maximum File Size | 4096 bytes |
| Duplicate JSON Keys | 차단 |
| Unexpected Fields | 차단 |

### 12.3 적용 지점

- Django Internal Content Release
- Django Internal Investigation Scene
- Django Internal E30 Consent Review의 Base Release 검증
- FastAPI Release Loader
- Expanded Chat Bootstrap

### 12.4 Fail-Closed 정책

- 승인 파일 누락 시 차단
- 승인 Scope 불일치 시 차단
- Release Version 및 Checksum 불일치 시 차단
- Manifest 변조 시 차단
- 예상하지 않은 승인 필드 차단
- Production 환경 차단

실제 Staging 승인 파일은 생성하지 않았다.

### 12.5 구현 파일

| File | Type |
|---|---|
| backend/django_service/apps/content/staging_release_approval.py | New |
| backend/src/crimescene/api/staging_release_approval.py | New |
| backend/django_service/apps/content/release_views.py | Modified |
| backend/django_service/config/settings.py | Modified |
| backend/src/crimescene/api/expanded_main.py | Modified |
| backend/src/crimescene/api/expanded_release_runtime.py | Modified |
| backend/src/crimescene/api/expanded_chat_bootstrap.py | Modified |

Django와 FastAPI의 승인 검증 모듈은 동일한 구현을 사용하며,
두 파일의 내용 일치 여부를 자동화 테스트로 검증한다.

## 13. 콘텐츠 공개 제한 상태

| 항목 | 상태 |
|---|---|
| 기존 LOCAL 승인 증거 28개 | 원본 승인 이력 보존 |
| 기존 조사 Action 22개 | 원본 승인 이력 보존 |
| E26-A | 기존 승인 조건 유지 |
| E26-B/C | 차단 유지 |
| E30 | 별도 승인 필요 |
| 자금 공백 퍼즐 | 승인 파일 미확보 |
| 최종 추리 판정 원장 | 승인 파일 미확보 |

데이터 적재는 콘텐츠 공개 승인을 의미하지 않는다.
미승인 기능을 활성화하거나 승인 범위를 임의 변경하지 않았다.

## 14. 테스트 결과

### 14.1 신규 테스트

| Test Suite | Passed |
|---|---:|
| Staging Qdrant Bootstrap | 11 |
| Staging Neo4j Bootstrap | 12 |
| Staging Approval Gate | 35 |
| Runtime Approval Entry Point | 4 |
| Total | 62 |

### 14.2 회귀 테스트

| Test Suite | Result |
|---|---|
| Qdrant Regression | 92 passed |
| Runtime Regression | 249 passed |
| Full Backend Regression | 4892 passed, 26 skipped |
| Full Backend Failures | 0 |
| Full Backend Duration | 182.12 seconds |

기존 Day12 대비 신규 테스트 62개가 추가되었다.
개별 테스트 결과와 전체 테스트 결과는 중복 합산하지 않는다.

### 14.3 Skipped 분석

| Category | Count |
|---|---:|
| Day6 Live Integration | 14 |
| Windows Symbolic Link | 1 |
| Private Ending Image | 2 |
| Neo4j Live Integration | 6 |
| Ollama Live Integration | 3 |
| Total | 26 |

### 14.4 Django 실제 콘텐츠 기반 Endpoint 검증

| Test | Result |
|---|---|
| Isolated Content Database | PASS |
| Development Release | PASS |
| Invalid Service Token Blocked | PASS |
| Unapproved Staging Release Blocked | PASS |
| Unapproved Scene Blocked | PASS |
| Unapproved Consent Review Blocked | PASS |
| Mock Approved Staging Release | PASS |
| Source Manifest Unchanged | PASS |
| Missing E30 Review Remains Blocked | PASS |

테스트 승인은 Mock으로만 제공하였다.
실제 승인 파일 및 AWS DB는 해당 테스트에서 변경하지 않았다.

### 14.5 신규 테스트 파일

- backend/tests/test_staging_qdrant_bootstrap.py
- backend/tests/test_staging_neo4j_bootstrap.py
- backend/tests/test_staging_release_approval.py

## 15. AWS 리소스 상태

Django 복원 이후 측정값:

| Resource | Status |
|---|---|
| Total RAM | 7.6 GiB |
| Available RAM | 4.8 GiB |
| Swap | 4 GiB |
| Used Swap | 72 KiB |
| Root Disk | 48 GiB |
| Used Disk | 14 GiB |
| Available Disk | 34 GiB |

전체 서비스 동시 실행 및 부하 테스트 결과는 아니다.

## 16. 보안 검토

| 항목 | 상태 |
|---|---|
| Private Content Git Tracking | PASS |
| Private S3 Transfer | PASS |
| S3 Public Access Block | PASS |
| S3 Encryption | PASS |
| Temporary IAM Least Privilege | PASS |
| Temporary IAM Cleanup | PASS |
| Temporary S3 Cleanup | PASS |
| Private File Permission | PASS |
| Unprivileged File Access Denied | PASS |
| Existing Release Integrity | PASS |
| Staging Approval Fail-Closed | Local Test PASS |
| Unauthorized Service Token | PASS |
| Unapproved E30 Review | PASS |
| HTTP Spoiler Exposure | Pending |
| Live Staging Approval Validation | Pending |

## 17. 작업 제한 및 후속 작업

### 17.1 완료된 범위

- 실제 비공개 콘텐츠 AWS 배치
- Qdrant 실제 RAG 데이터 적재
- Neo4j 실제 Graph 적재
- Django 실제 콘텐츠 복원
- 임시 전송용 AWS 리소스 제거
- Staging Runtime 및 Approval Gate 로컬 구현
- 백엔드 회귀 테스트 및 Django Endpoint 검증

### 17.2 미완료 범위

- 권한자의 실제 Staging 승인 확보 및 발행
- 최신 백엔드 코드 EC2 재배포
- Django 및 FastAPI 서비스 실행
- 신규 게임 상태 DB 생성
- 퍼즐, 최종 추리 및 E30 추가 승인 데이터 확보
- 외부 HTTP 접근 및 HTTPS 검증
- 자연 플레이 기반 전체 게임 E2E 검증
- 실제 운영 환경 통합 테스트

따라서 본 PR은 데이터 배포와 승인 정책 구현 결과를 기록하며,
전체 게임의 정상 완주 또는 Staging 공개 승인을 선언하지 않는다.

## 18. 후속 이슈

| Issue | Task |
|---|---|
| #284 | Django / FastAPI 서비스 배포 |
| #285 | Nginx / HTTPS 구성 |
| #286 | 프론트엔드 통합 |
| #287 | CI/CD 구성 |
| #288 | 실제 서비스 통합 검증 및 인수인계 |
