# Day 13 - AWS Django / FastAPI Service Deployment

## 1. 작업 개요

- Project: 마지막 기록: 졸업하지 못한 밤
- Case: CASE-001
- Environment: Staging
- Date: 2026-12-01
- Parent Issue: #278
- Issue: #284
- Branch: infra/284-aws-service-deployment
- Previous Release Deployment: #283 / PR #299

### 목표

AWS EC2에 Django 콘텐츠 서비스와 FastAPI 게임 서비스를
안전하게 배포하고 실제 HTTP API, 인증, 데이터 영속성,
Multi-Agent 연동 및 운영 복구 가능성을 검증한다.

본 작업은 Staging 인프라 배포를 대상으로 하며,
완전한 게임 플레이 검증과 신규 콘텐츠 승인은 범위에서 제외한다.

## 2. 배포 아키텍처

```mermaid
flowchart TD
    Browser["Frontend - Pending"]
    Nginx["Nginx - Loopback"]
    FastAPI["FastAPI :8000"]
    Django["Django / DRF :18004"]
    Agents["Multi-Agent / MCP"]
    GameDB[("Game SQLite")]
    ContentDB[("Content SQLite")]
    Qdrant[("Qdrant :6333")]
    Neo4j[("Neo4j :7687")]
    Ollama["Ollama BGE-M3 :11434"]
    OpenAI["OpenAI gpt-5.6-luna"]
    SSM["AWS Parameter Store"]
    Approval["Staging Approval Gate"]

    Browser -. Future HTTPS .-> Nginx
    Nginx -. Future Reverse Proxy .-> FastAPI
    FastAPI --> Django
    FastAPI --> GameDB
    FastAPI --> Agents
    Django --> ContentDB
    Django --> Approval
    FastAPI --> Approval
    Agents --> Qdrant
    Agents --> Neo4j
    Agents --> Ollama
    Agents --> OpenAI
    SSM -. Provisioning .-> Django
    SSM -. Provisioning .-> FastAPI
```

모든 내부 서비스 포트는 127.0.0.1에 바인딩한다.

Nginx 외부 연결과 HTTPS 구성은 #285에서 진행한다.

## 3. 실행 환경

| Component | Version / Configuration |
|---|---|
| OS | Ubuntu 24.04 LTS |
| EC2 | m7i-flex.large |
| CPU / RAM | 2 vCPU / 8 GiB |
| EBS | gp3 50 GiB |
| Swap | 4 GiB |
| Python | 3.13.18 |
| Django | 5.2.19 |
| DRF | 3.16.1 |
| Django Uvicorn | 0.54.0 |
| FastAPI | 0.162.2 |
| FastAPI Uvicorn | 0.54.0 |
| OpenAI SDK | 3.46.0 |
| MCP SDK | 2.3.0 |
| Qdrant | 1.16.0 |
| Neo4j | 5.26.32 |
| Embedding | BGE-M3 / 1024 dimensions |
| LLM | gpt-5.6-luna |

Django와 FastAPI는 독립된 uv 가상환경을 사용한다.

Django ASGI 실행을 위해 uvicorn==0.54.0을 추가했으며
uv.lock을 갱신하고 locked dependency sync를 수행했다.

## 4. 서비스 계정과 실행 경로

| Item | Path / Value |
|---|---|
| Service User | case001 |
| Service Group | case001 |
| Application Root | /opt/case001/app/backend |
| Django Root | /opt/case001/app/backend/django_service |
| Django Environment | /etc/case001/django.env |
| FastAPI Environment | /etc/case001/fastapi.env |
| Content DB | /var/lib/case001/django/content.sqlite3 |
| Game DB | /var/lib/case001/game/game.sqlite3 |
| Private Content | /var/lib/case001/private |
| Runtime Cache | /var/cache/case001 |
| Approval File | /var/lib/case001/private/staging-approval.json |

소스 파일은 root:case001 소유권과 0640 권한을 유지한다.
환경 파일은 root:root / 0600으로 관리한다.

## 5. Secret Management

AWS Systems Manager Parameter Store SecureString:

- /case001/staging/openai-api-key
- /case001/staging/django-secret-key
- /case001/staging/django-content-service-token
- /case001/staging/session-secret
- /case001/staging/neo4j-password

EC2 Instance Role을 이용한 실제 복호화 검증: 5/5 PASS.

비밀정보는 환경 파일을 통해 Systemd 서비스에 전달한다.
Git, 소스 코드, 배포 ZIP, 구축 문서에는 포함하지 않는다.

Django와 FastAPI의 내부 서비스 토큰 일치를 검증했다.

현재 두 서비스는 동일한 OS 계정을 사용하므로
프로세스 수준의 완전한 비밀정보 격리까지 제공하지 않는다.
장기 운영 시 서비스 계정 분리 및 credential 기반 주입을 검토한다.

## 6. Runtime Source Deployment

최초 배포 ZIP의 7개 파일을 교체하고
Staging Approval 모듈 2개를 추가했다.

| Verification | Result |
|---|---|
| Original archive integrity | PASS |
| Runtime update archive integrity | PASS |
| Original deployed SHA256 | 7/7 PASS |
| Normalized Git Blob SHA256 | 7/7 PASS |
| Original file backup | 7/7 PASS |
| Updated files | 9/9 PASS |
| Updated permissions | PASS |
| Django content DB unchanged | PASS |
| FastAPI approval import | PASS |
| Django ASGI dependency sync | PASS |

### 6.1 CRLF / LF checksum mismatch

최초 Windows 배포 ZIP에는 CRLF 형식의 파일이 포함되었지만,
Git Blob 기반 업데이트 Manifest는 LF 형식의 SHA256을 사용했다.

이 차이로 최초 업데이트가 중단되었다.
검증 실패 시점에는 파일 변경이 발생하지 않았다.

다음의 이중 검증으로 문제를 해결했다.

1. 최초 배포 ZIP과 EC2 파일의 실제 SHA256 일치 확인
2. CRLF를 LF로 정규화한 결과와 Git Blob SHA256 비교
3. 신규 파일의 Manifest SHA256 확인
4. 기존 파일 백업
5. 신규 파일 교체 및 재검증

무결성 검증을 우회하지 않았다.

### 6.2 Rollback backup

Backup path:

    /var/lib/case001/private/runtime-backup-dd72028

기존 파일 7개와 배포 Manifest 및 원본 SHA256 기록을 보존한다.

전체 배포 트랜잭션 또는 의존성 롤백까지 자동화한 것은 아니다.
실제 롤백 훈련은 후속 운영 검증 대상으로 남긴다.

### 6.3 Temporary AWS resource cleanup

- 임시 S3 Bucket 제거 완료
- 임시 S3 Object 제거 완료
- 임시 IAM Runtime Transfer Policy 제거 완료
- 기존 Parameter Store Guard 유지

최종 확인 결과 S3 Bucket 목록은 빈 배열이며,
EC2 Role의 Inline Policy는 Parameter Guard만 남아 있다.

## 7. Systemd Deployment

저장소에 실제 서버와 동일한 Unit 파일을 보관한다.

- deploy/systemd/case001-django.service
- deploy/systemd/case001-fastapi.service

### 7.1 Django

| Setting | Value |
|---|---|
| Entrypoint | config.asgi:application |
| Host | 127.0.0.1 |
| Port | 18004 |
| Workers | 1 |
| Lifespan | off |
| Restart | on-failure |
| Enabled | yes |

### 7.2 FastAPI

| Setting | Value |
|---|---|
| Entrypoint | crimescene.api.expanded_main:app |
| Host | 127.0.0.1 |
| Port | 8000 |
| Workers | 1 |
| Lifespan | on |
| Restart | on-failure |
| Enabled | yes |

FastAPI는 Docker, Ollama, Django 서비스에 의존하며,
Staging Approval 파일 존재 조건을 추가한다.

파일 존재 여부만으로 승인하지 않으며 애플리케이션에서
승인 내용과 Release Checksum을 추가 검증한다.

### 7.3 Hardening

- User / Group: case001
- UMask=0077
- NoNewPrivileges=true
- PrivateTmp=true
- ProtectSystem=strict
- ProtectHome=true
- ProtectKernelTunables=true
- ProtectKernelModules=true
- ProtectControlGroups=true
- 서비스별 ReadWritePaths 제한
- Loopback Binding
- Journal 기반 로그 관리

### 7.4 Unit integrity

Django:

    12cbba9e5eefe5396789982f834a2a114f3dc48f8b13a94f14e41578494c9264

FastAPI:

    77eeae457c4f3389b032c73a4a281e4b0fc0fce2a631560cdd903082b384ac77

## 8. Staging Content Approval

| Item | Value |
|---|---|
| Case | CASE-001 |
| Content Version | case001_1120 |
| Release | v0.15.0 |
| Original Scope | LOCAL_INTEGRATION_TEST |
| Deployment Scope | STAGING_INTEGRATION_TEST |
| Approved Evidence | 28 |
| Approved Actions | 22 |

Release Checksum:

    sha256:dfc2e83129875cf643d89b67d0f99398b5846324bf875f992f4663155d69f65b

Approval reference:

https://github.com/SKNETWORKS-FAMILY-AICAMP/SKN36-3rd-2Team/pull/299#issuecomment-7313327222

운영자가 입력한 승인 근거를 사용하여 실제 Staging 승인 파일을
발행했다. 기존 콘텐츠 Manifest와 데이터베이스는 수정하지 않았다.

승인 파일은 root:case001 / 0640으로 관리한다.

승인자 권한 및 외부 승인 기록은 운영자 책임으로 확인한다.
승인 파일 자체는 암호학적 서명 기반 승인 시스템이 아니다.

### Restricted content

- E26: A 구획만 승인
- E26-B/C: 차단 유지
- E30: 별도 검토 미설정
- Fund Gap Puzzle: 미승인
- Expanded Truth: 미승인
- Published Graph Edges: 0

승인 범위를 확대하지 않았다.

FastAPI의 승인 검증은 Runtime 초기화에 적용된다.
승인 철회 시 서비스 중지 및 재검증 절차가 필요하다.

## 9. Live Django Security Validation

| Test | HTTP | Result |
|---|---:|---|
| Health | 200 | PASS |
| Missing Service Token | 403 | PASS |
| Invalid Service Token | 403 | PASS |
| Unapproved Release | 404 | PASS |
| Unapproved Investigation Scene | 404 | PASS |
| Unapproved E30 Review | 404 | PASS |
| Approved Staging Release | 200 | PASS |

실제 AWS HTTP 요청을 사용했다.

토큰 및 비공개 콘텐츠 응답은 출력하지 않았다.

Django 내부 API 및 Admin은 외부 Reverse Proxy에 노출하지 않는다.

## 10. FastAPI Runtime Startup

| Component | Result |
|---|---|
| Application Startup | COMPLETE |
| Liveness | HTTP 200 |
| Readiness | HTTP 200 |
| Content Release | v0.15.0 |
| Qdrant Collection | case001_rag_1120_revision2 |
| RAG Records | 138 |
| Graph Nodes | 42 |
| Graph Edges | 111 |
| Evidence Rules | 30 |
| Approved Evidence | 28 |
| Approved Actions | 22 |
| Approved Inferences | 11 |
| Approved Objectives | 11 |
| Blocked NPC Cards | 77 |
| Registered Game API Operations | 38 |

Runtime 시작은 성공했으나 모든 게임 기능이 정상 작동한다는
의미는 아니다.

## 11. Game Database

DB path:

    /var/lib/case001/game/game.sqlite3

| Item | Result |
|---|---|
| Database Creation | PASS |
| Initial Size | 32768 bytes |
| Permission | 0600 |
| Owner | case001:case001 |
| Integrity Check | PASS |
| Foreign Key Check | PASS |

Tables:

- game_states
- npc_exchanges
- npc_sessions
- sqlite_sequence

게임 상태는 API를 통해서만 변경했다.

## 12. Live Gameplay Smoke Test

| Test | Result |
|---|---|
| Create Game | HTTP 201 |
| Session Cookie | Secure / HttpOnly / SameSite=Lax |
| Get Game State | HTTP 200 |
| Request without Cookie | HTTP 404 |
| Initial Phase | PROLOGUE |
| Initial Chapter | CH00 |
| Prologue Completion | HTTP 200 |
| Investigation Entry | PASS |
| Initial NPC Unlock | C01 |
| Relationship before Investigation | HTTP 409 |
| Relationship during Investigation | HTTP 200 |
| Evidence List | HTTP 200 |
| Locations | HTTP 200 |
| Objectives | HTTP 200 |
| Progress | HTTP 200 |
| Pending Story Events | HTTP 200 |
| Available Evidence during Investigation | HTTP 503 |

프롤로그 완료 이후 Phase는 INVESTIGATION으로 변경되었으나
Chapter는 CH00으로 유지되었다.

CH01 진입 조건은 추가 검증이 필요하다.

초기 Smoke Test에서 모든 읽기 API가 HTTP 200을 반환하고
프롤로그 직후 CH01로 진입한다고 가정한 것은 테스트 오류였다.

## 13. NPC and Multi-Agent Validation

| API | HTTP | Observed Latency |
|---|---:|---:|
| NPC Chat | 200 | 7.976 s |
| Deduction | 200 | 0.292 s |
| Hint | 200 | 0.017 s |
| Assist | 200 | 0.019 s |

NPC Chat:

- C01 정상 접근
- 응답 텍스트 반환
- Revision 1 -> 2
- 대화 기록 저장 및 조회 성공

Multi-Agent:

- Deduction / Hint / Assist: 3/3 PASS
- Game State 변경 없음: 3/3 PASS
- Revision 2 유지
- 수집 증거 0개
- Source IDs 0개

응답 시간은 각 1회 호출 결과이며 성능 벤치마크가 아니다.

OpenAI 모델 조회 API는 실제 호출에 성공했으며
gpt-5.6-luna 모델 접근 가능 여부를 확인했다.

NPC 응답이 실제 OpenAI 생성 결과인지 Fallback인지에 대한
독립적인 실행 증적은 확보하지 못했다.

## 14. MCP Integration Verification

실제 배포 코드에서 다음 구현을 확인했다.

- agents/mcp_deduction.py
- agents/mcp_hint.py
- agents/tool_router.py

Tool Allowlist:

| Tool | Deduction | Hint |
|---|---|---|
| get_game_context | Allowed | Allowed |
| get_investigation_progress | Allowed | Allowed |
| search_authorized_evidence | Allowed | Restricted |

Multi-Agent API 동작 및 읽기 전용 상태는 검증했다.

다만 실제 MCP Tool 실행 추적과 인가된 근거 검색의
End-to-End 실행 증적은 확보하지 못했다.

이를 전체 MCP 실행 검증 완료로 간주하지 않는다.

## 15. Service Restart and Persistence

Controlled restart:

1. 기존 Game State 및 NPC History 저장
2. FastAPI 중지
3. Django 재시작 및 Health 확인
4. FastAPI 시작 및 Readiness 확인
5. 기존 세션과 대화 기록 비교

| Test | Result |
|---|---|
| Django Restart | PASS |
| FastAPI Restart | PASS |
| Combined Recovery Time | 8.584 seconds |
| Session Restore | PASS |
| Game State Equality | PASS |
| NPC History Equality | PASS |
| Revision | 2 -> 2 |
| Chat Message Count | 1 -> 1 |
| Abnormal Auto Restarts | 0 |

테스트 인증정보 파일은 검증 종료 후 삭제했다.

테스트 게임 세션 기록 자체는 Game DB에 유지한다.

EC2 전체 재부팅 복구 테스트는 아직 수행하지 않았다.

## 16. Resource Usage

재시작 이후 실제 관측값:

| Resource | Observed |
|---|---|
| Total RAM | 7.6 GiB |
| Used RAM | 3.4 GiB |
| Available RAM | 4.2 GiB |
| Swap Used | 64 KiB |
| Disk Used | 14 GiB |
| Disk Available | 34 GiB |
| Disk Usage | 29% |
| Django Memory | 50.6 MiB |
| FastAPI Memory | 619.7 MiB |
| Neo4j Memory | 825.9 MiB |
| Neo4j Limit | 1.5 GiB |
| Qdrant Memory | 18.57 MiB |
| Qdrant Limit | 1 GiB |

위 수치는 단일 관측값이며 동시 접속 부하 검증은 아니다.

## 17. Network Isolation

| Service | Bind |
|---|---|
| FastAPI | 127.0.0.1:8000 |
| Django | 127.0.0.1:18004 |
| Qdrant | 127.0.0.1:6333 |
| Neo4j HTTP | 127.0.0.1:7474 |
| Neo4j Bolt | 127.0.0.1:7687 |
| Ollama | 127.0.0.1:11434 |

내부 서비스 6개 포트의 Loopback Binding을 확인했다.

Secure Cookie 플래그는 실제 HTTP 헤더에서 확인했다.
실제 브라우저 HTTPS Cookie 동작은 #285~286에서 검증한다.

## 18. Operating Commands

Service status:

```bash
sudo systemctl status case001-django.service --no-pager
sudo systemctl status case001-fastapi.service --no-pager
```

Health checks:

```bash
curl -fsS http://127.0.0.1:18004/api/health/
curl -fsS http://127.0.0.1:8000/health/live
curl -fsS http://127.0.0.1:8000/health/ready
```

Journal:

```bash
sudo journalctl -u case001-django.service -n 50 --no-pager
sudo journalctl -u case001-fastapi.service -n 50 --no-pager
```

로그를 외부 공유하기 전에는 세션 식별자, 인증정보,
비공개 콘텐츠를 제거한다.

Restart order:

```bash
sudo systemctl stop case001-fastapi.service
sudo systemctl restart case001-django.service
curl -fsS http://127.0.0.1:18004/api/health/
sudo systemctl start case001-fastapi.service
```

서비스 시작 직후에는 Readiness를 추가 확인한다.

Resource monitoring:

```bash
free -h
df -h /
sudo docker stats --no-stream
```

## 19. Known Issues and Remaining Work

| Priority | Item | Status |
|---|---|---|
| P0 | Available Evidence API 503 | Confirmed |
| P0 | CH00 -> CH01 progression | Not verified |
| P0 | Expanded Truth / final deduction | Not approved |
| P1 | Multi-evidence chat | Not supported |
| P1 | Timeline API | Not registered |
| P1 | Fund Gap Puzzle | Not approved |
| P1 | E30 consent review | Not configured |
| P1 | Actual MCP tool execution trace | Not verified |
| P1 | NPC OpenAI generation provenance | Not verified |
| P1 | EC2 reboot recovery | Not verified |
| P1 | Browser HTTPS cookie | Pending |
| P1 | Concurrent user load | Not tested |

### Evidence acquisition defect

The live GET /evidence/available endpoint returns HTTP 503
after entering the investigation phase.

The deployed legacy endpoint requires acquisition_policy_ids
and acquisition_evaluator, while the expanded runtime uses
a separate published acquisition configuration.

Legacy /collect also requires dialogue_flag_config,
which the expanded runtime explicitly sets to None.

The runtime contract mismatch is a suspected cause.
The exact missing state and safe correction require code review
and regression tests.

No authorization checks were disabled to bypass this defect.

## 20. Final Deployment Result

Django / FastAPI staging infrastructure: PASS.

- Both services active
- Both services enabled
- Actual Health Checks PASS
- Staging content approval published
- Django access control verified
- Game DB initialized
- Game session creation and authorization verified
- NPC Chat API operational
- Multi-Agent read-only API operational
- Service-level restart and persistence verified

Full gameplay and end-to-end AI integration: PARTIAL / NOT VERIFIED.

The confirmed defects and unverified features remain follow-up work.

Next:

- #285 Nginx / HTTPS
- #286 Frontend integration
- #287 CI/CD
- #288 Final integration verification

AWS infrastructure deployment proceeds first.
Backend gameplay defects must be resolved before final release.
