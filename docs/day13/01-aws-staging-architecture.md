# Day13 - AWS Staging Architecture

## 1. Document Information

| Item | Value |
|---|---|
| Project | 마지막 기록: 졸업하지 못한 밤 |
| Case ID | CASE-001 |
| Parent Issue | #278 |
| Issue | #279 |
| Date | 2026-12-01 |
| Environment | Staging |
| Base Commit | 8cf40eb |
| Status | Architecture Designed |
| Operation Period | 14 days |

## 2. 목적

프론트엔드 담당자가 별도의 백엔드 환경을 구축하지 않고
AWS 공통 API 서버를 이용할 수 있도록 Staging 환경을 구축한다.

정식 서비스 공개가 아닌 팀원 전용 통합 개발 환경을 목표로 한다.

## 3. 기존 개발 상태

| 검증 항목 | 결과 |
|---|---|
| Day12 PR #277 | Merged |
| dev 동기화 | PASS |
| Backend Regression | 4,830 passed / 26 skipped |
| HTTP Integration | 64/64 passed |
| Browser Investigation | 9/9 passed |
| Frontend Build | PASS |
| Frontend Spoiler Check | PASS |
| Full Gameplay E2E | NOT COMPLETED |
| AWS Deployment | NOT STARTED |

기존 테스트 수치는 Day12 검증 기록을 기준으로 한다.

## 4. AWS 계정 및 인증

| 항목 | 설정 |
|---|---|
| AWS Experience | New AWS Experience |
| Project | CASE001.Staging |
| Plan | Free Plan |
| Human Authentication | AWS Builder ID |
| Session Role | AccountFullAccessRole |
| Credentials | STS Temporary Credentials |
| AWS Management | CloudShell |
| Region | ap-southeast-2 |
| Available Credits | USD 115.13 |

기존 일반 AWS 계정과 프로젝트 계정이 분리되어 있음을 확인하였다.

일반 AWS 계정에서 생성한 IAM 사용자 및 정책은
CASE-001 프로젝트에 재사용하지 않는다.

Root 기반 일상적인 운영 작업을 수행하지 않는다.

Free Plan 및 프로젝트 SCP 제한을 유지한다.
고급 기능 활성화 및 유료 플랜 전환은 수행하지 않는다.

## 5. EC2 인스턴스 선정

### 5.1 초기 서울 리전 검토

| Instance | vCPU | RAM | Hourly USD |
|---|---:|---:|---:|
| t3a.xlarge | 4 | 16 GiB | 0.18720 |
| t3.xlarge | 4 | 16 GiB | 0.20800 |
| m7i-flex.xlarge | 4 | 16 GiB | 0.23542 |
| m6i.xlarge | 4 | 16 GiB | 0.23600 |
| m7i.xlarge | 4 | 16 GiB | 0.24780 |

프로젝트 계정의 리전 및 Free Plan 제약으로
서울 리전 배포 계획을 폐기하고 시드니 리전으로 변경하였다.

### 5.2 시드니 리전 검토

| Instance | vCPU | RAM | Free Tier | Hourly USD |
|---|---:|---:|---|---:|
| m7i-flex.large | 2 | 8 GiB | Eligible | 0.11970 |
| c7i-flex.large | 2 | 4 GiB | Eligible | 0.11072 |
| m7i.xlarge | 4 | 16 GiB | Not eligible | - |
| m7i-flex.xlarge | 4 | 16 GiB | Not eligible | - |

AWS EC2 DescribeInstanceTypes 및 Pricing API 조회 결과를 사용하였다.

m7i-flex.large를 초기 배포 인스턴스로 선정한다.

Free Tier 대상 여부는 실제 생성 권한 및 가용 용량을
보장하지 않으므로 구축 단계에서 추가 검증한다.

## 6. AWS 초기 구축 사양

| 항목 | 설정 |
|---|---|
| Instance Name | case001-staging-api |
| Instance Type | m7i-flex.large |
| Region | ap-southeast-2 |
| Availability Zone | ap-southeast-2a preferred |
| OS | Ubuntu Server 24.04 LTS |
| Architecture | x86_64 |
| vCPU | 2 |
| Memory | 8 GiB |
| EBS | gp3 50 GiB |
| EBS Encryption | Enabled |
| IOPS | 3000 |
| Throughput | 125 MiB/s |
| Swap | 4 GiB candidate |
| Purchase Option | On-Demand |
| GPU | Not used |
| FastAPI Workers | 1 initially |
| Django Workers | 1 initially |

## 7. 예상 운영 비용

| Resource | Unit Price | 14-day Cost |
|---|---:|---:|
| EC2 | USD 0.11970/hour | USD 40.22 |
| EBS gp3 | USD 0.096/GB-month | USD 2.24 |
| Public IPv4 | USD 0.005/hour | USD 1.68 |
| Total | - | USD 44.14 |

운영 시간: 336시간
EBS: 30일 기준 일할 계산

| 항목 | USD |
|---|---:|
| Available Credits | 115.13 |
| Estimated Infrastructure Cost | 44.14 |
| Estimated Remaining Credits | 70.99 |

OpenAI API, 추가 로그, 네트워크 전송, DNS,
백업 및 세금은 위 기본 인프라 비용에 포함하지 않는다.

AWS Settings에서 실제 크레딧 사용량을 확인한다.
Free Plan 종료 또는 크레딧 소진 전에 리소스를 정리한다.

## 8. System Architecture

~~~mermaid
flowchart TD
    USER[Frontend Developers]
    VITE[Local Vite Proxy]
    NGINX[Nginx TLS and Access Control]
    API[FastAPI Expanded Runtime]
    DJANGO[Django Content Service]
    QDRANT[Qdrant Dense Search]
    NEO4J[Neo4j Graph Search]
    OLLAMA[Ollama BGE-M3]
    OPENAI[OpenAI API]
    SQLITE[SQLite Game State]
    PRIVATE[Private Content and Approval DB]
    EBS[Encrypted EBS]
    ADMIN[Builder ID and CloudShell]
    SSM[Systems Manager]

    USER --> VITE
    VITE -->|HTTPS| NGINX
    NGINX --> API

    API --> DJANGO
    API --> QDRANT
    API --> NEO4J
    API --> OLLAMA
    API --> OPENAI
    API --> SQLITE

    DJANGO --> PRIVATE
    PRIVATE --> EBS
    SQLITE --> EBS
    QDRANT --> EBS
    NEO4J --> EBS

    ADMIN --> SSM
    SSM --> API
~~~

## 9. Runtime 구성

| Service | Execution | Internal Port |
|---|---|---:|
| Nginx | Host / systemd | 80, 443 |
| FastAPI | Host / systemd | 8000 |
| Django | Host / systemd | 18004 |
| Qdrant | Docker Compose | 6333 |
| Neo4j HTTP | Docker Compose | 7474 |
| Neo4j Bolt | Docker Compose | 7687 |
| Ollama | Host / systemd | 11434 |

FastAPI, Django 및 Ollama는 호스트에서 실행한다.
Qdrant 및 Neo4j는 기존 Docker Compose 구성을 재사용한다.

내부 서비스는 loopback 주소에 바인딩한다.

FastAPI 실행 진입점:

    crimescene.api.expanded_main:app

Legacy Runtime과 혼용하지 않는다.

Django 운영 실행 방식은 기존 ASGI/WSGI 진입점을 기반으로
의존성 및 Linux 호환성을 검증한 후 확정한다.

## 10. Dependency Management

| 항목 | 구성 |
|---|---|
| Python | 3.13 |
| FastAPI | Existing locked version |
| Django | 5.2.x |
| DRF | 3.16.x |
| Qdrant Server | 1.16.0 |
| Qdrant Client | 1.16.0 |
| Neo4j | 5.26.32 |
| Ollama Model | bge-m3 |
| LLM | Existing validated OpenAI model |
| Frontend | React / TypeScript / Vite |

기존 Lock 파일:

- backend/uv.lock
- backend/django_service/uv.lock
- frontend/package-lock.json

기존 Lock 파일을 기준으로 의존성을 재현한다.
임의의 최신 버전 업데이트를 수행하지 않는다.

PostgreSQL 및 Redis는 현재 CASE-001 Compose 구성에
포함되지 않으므로 초기 배포 대상에서 제외한다.

## 11. Resource Budget

### 11.1 기존 로컬 실측

| Service | Memory |
|---|---:|
| Qdrant | 644.4 MiB |
| Neo4j | 648.0 MiB |
| Total | 1292.4 MiB |

현재 시점의 컨테이너 사용량이며
동시 요청 및 피크 부하 측정값은 아니다.

### 11.2 Staging 메모리 목표

| Service | Target MiB |
|---|---:|
| OS / Docker / Nginx | 1024 |
| Qdrant | 1024 |
| Neo4j | 1280 |
| Ollama | 2048 |
| FastAPI / MCP | 1024 |
| Django | 512 |
| Headroom | 1280 |
| Total | 8192 |

위 수치는 설계 목표이며 실측값이 아니다.
실제 사용 가능 RAM 및 모델 적재량을 확인한다.

- FastAPI 및 Django Worker는 각각 1개로 시작한다.
- Ollama에는 BGE-M3만 설치한다.
- 임베딩 동시 실행을 제한한다.
- Neo4j Heap 및 Page Cache를 조정한다.
- OOM, Swap, CPU 및 응답 지연을 측정한다.
- Swap을 물리 메모리 대체 수단으로 간주하지 않는다.

## 12. Network Architecture

| 항목 | 설정 |
|---|---|
| VPC | Existing Default VPC |
| VPC CIDR | 172.31.0.0/16 |
| Preferred Subnet | ap-southeast-2a |
| Subnet CIDR | 172.31.0.0/20 |
| Internet Gateway | Existing |
| Default Route | 0.0.0.0/0 to IGW |
| Route State | Active |
| Public IPv4 | Required candidate |
| NAT Gateway | Not used |
| ALB | Not used |

기존 VPC 및 Main Route Table 조회 결과를 확인하였다.
별도 VPC 생성 없이 기존 프로젝트 네트워크를 활용한다.

### Security Group

| Direction | Port | Policy |
|---|---:|---|
| Inbound | 443 | Authorized team access |
| Inbound | 80 | ACME validation / redirect when required |
| Inbound | 22 | Denied by default |
| Inbound | 8000 | Denied |
| Inbound | 18004 | Denied |
| Inbound | 6333 | Denied |
| Inbound | 7474 | Denied |
| Inbound | 7687 | Denied |
| Inbound | 11434 | Denied |
| Outbound | Required traffic | Initially allowed |

HTTPS 접근만으로 팀원 인증이 완료되는 것은 아니다.
별도의 Nginx 접근 제어를 구성한다.

## 13. IAM 및 서버 관리

| Role | Purpose | Status |
|---|---|---|
| AccountFullAccessRole | Human session | Verified |
| case001-staging-ec2-role | EC2 service | Planned |
| case001-staging-deploy-role | Automated deployment | Conditional |

기존 AWS 관리형 역할은 변경하지 않는다.

EC2 Instance Profile 및 AmazonSSMManagedInstanceCore를
우선 검토한다.

SSM Agent 설치 및 HTTPS outbound 연결을 검증한다.

Parameter Store 접근 권한은 프로젝트 전용 경로로 제한한다.

기존 Instance Profile은 확인되지 않았다.
실제 Role 생성 가능 여부는 #280에서 검증한다.

## 14. Private Content Deployment

### Local Data Inventory

| Directory | Files | MiB |
|---|---:|---:|
| case001_v7_1 | 102 | 2.71 |
| case001_1120_source | 8 | 0.16 |
| case001_1120_runtime | 5 | 0.96 |
| case001_1120_rag | 4 | 0.18 |
| case001_1120_rag_revision1 | 4 | 0.18 |
| case001_1120_rag_revision2 | 4 | 0.17 |
| case001_1120_release | 22 | 3.06 |
| Total | 149 | 7.42 |

### Release Baseline

| Item | Value |
|---|---|
| Content Version | case001_1120 |
| Release Version | v0.15.0 |
| RAG Collection | case001_rag_1120_revision2 |
| RAG Records | 138 |
| Graph Nodes | 42 |
| Graph Edges | 111 |
| Approved Evidence | 28 |
| Approved Investigation Actions | 22 |
| Evidence Rules | 30 |

릴리스 기준값은 기존 통합 검증 기록을 사용한다.
서버 적재 후 실제 무결성 및 승인 상태를 재검증한다.

### Private File Status

| File | Status |
|---|---|
| issue165.sqlite3 | Exists |
| issue165_settings.py | Exists |
| service-token.txt | Exists |
| expanded_case_truth.json | Missing |
| fund_gap_puzzle.json | Missing |
| manual_test.sqlite3 | Missing |

파일 존재 여부만 검증하였다.
실제 승인 데이터의 무결성은 아직 확인하지 않았다.

Django 승인 DB와 게임 상태 DB를 분리한다.

개인 테스트 게임 DB는 이전하지 않는다.
Staging 게임 DB를 별도로 초기화한다.

보호 콘텐츠는 GitHub 또는 공개 정적 경로에 저장하지 않는다.

## 15. Staging Approval Contract

현재 LOCAL_INTEGRATION_TEST 참조 위치:

| Module | References |
|---|---:|
| Django release_views.py | 1 |
| expanded_chapter_runtime.py | 1 |
| expanded_npc_acquisition_runtime.py | 1 |
| expanded_npc_release.py | 1 |
| expanded_progression_runtime.py | 3 |
| expanded_puzzle_runtime.py | 1 |
| expanded_release_runtime.py | 1 |
| expanded_truth_runtime.py | 2 |
| Total | 11 |

관련 테스트 파일 4개를 확인하였다.

### Proposed Contract

| Item | Local | Staging |
|---|---|---|
| APP_ENV | development | staging |
| Scope | LOCAL_INTEGRATION_TEST | STAGING_INTEGRATION_TEST |
| Approval | Existing | Separate approval |
| Integrity Check | Enabled | Enabled |
| PolicyEvaluator | Enabled | Enabled |
| NPC Output Guard | Enabled | Enabled |
| MCP Allowlist | Enabled | Enabled |

STAGING_INTEGRATION_TEST는 신규 설계 후보이다.
현재 구현되어 있지 않다.

기존 로컬 승인 범위를 임의로 변경하지 않는다.
정식 Staging 승인 발급 및 검증 절차를 구성한다.

APP_ENV=development 제한이 존재하는
런타임과 데이터 적재 모듈을 구분한다.

데이터 변경 스크립트의 환경 제한을 일괄 해제하지 않는다.

구현 및 회귀 테스트는 #283, #284에서 수행한다.

## 16. Environment Configuration

### Non-secret Configuration

| Variable | Proposed Value |
|---|---|
| APP_ENV | staging |
| LLM_PROVIDER | Existing OpenAI configuration |
| OPENAI_MODEL | Existing validated model |
| OLLAMA_BASE_URL | http://127.0.0.1:11434 |
| OLLAMA_MODEL | bge-m3 |
| QDRANT_URL | http://127.0.0.1:6333 |
| NEO4J_URI | bolt://127.0.0.1:7687 |
| DJANGO_CONTENT_BASE_URL | http://127.0.0.1:18004 |
| DJANGO_DEBUG | false |
| CRIMESCENE_COOKIE_SECURE | true |
| CRIMESCENE_EXPANDED_RELEASE_VERSION | v0.15.0 baseline |
| CRIMESCENE_EXPANDED_DB_PATH | Dedicated Staging DB |
| CRIMESCENE_CORS_ORIGINS | Explicit allowed origins |
| CRIMESCENE_REQUIRE_EXPANDED_TRUTH | Pending safety validation |

기존 환경변수 계약 및 기능 플래그를 검증한 후 적용한다.

ISSUE165_RELEASE_ROOT는 Git 추적 코드에서 검색되지 않았다.
비공개 Django 설정의 경로 및 Linux 호환성을 확인한다.

### Secret Configuration

| Variable | Storage |
|---|---|
| OPENAI_API_KEY | SecureString preferred |
| NEO4J_PASSWORD | SecureString preferred |
| CRIMESCENE_SESSION_SECRET | SecureString preferred |
| DJANGO_SECRET_KEY | SecureString preferred |
| DJANGO_CONTENT_SERVICE_TOKEN | SecureString preferred |

Parameter Store 사용이 제한되면 권한이 제한된
서버 전용 설정 파일을 사용한다.

비밀정보는 Git, 프론트엔드, 로그 및 문서에 포함하지 않는다.

## 17. HTTPS and Frontend Integration

도메인이 있는 경우 기존 도메인 사용을 우선 검토한다.

도메인이 없는 경우 고정 공인 IP와
Let's Encrypt IP 인증서 사용을 검토한다.

IP 인증서는 단기 인증서이므로 자동 갱신이 필요하다.

Elastic IP 할당 가능 여부 및 인증서 발급을 확인한다.

프론트엔드 Vite Proxy의 고정 localhost 대상 주소를
환경별 설정으로 분리한다.

프론트 브라우저의 Secure Cookie 동작,
Origin 검증 및 세션 복원을 실제 환경에서 테스트한다.

TLS 검증을 비활성화하지 않는다.

## 18. CI/CD Strategy

GitHub Actions OIDC 및 SSM 배포를 우선 검토한다.

프로젝트 SCP 제한으로 OIDC Provider 생성이
차단될 가능성이 존재한다.

OIDC 사용이 불가능하면 승인된 Human 세션에서
SSM 기반 배포 스크립트를 실행하는 방식으로 대체한다.

장기 Access Key 발급을 통한 우회를 수행하지 않는다.

자동 배포 미구현 시 해당 항목을 완료 처리하지 않는다.

## 19. Deployment Blockers

| ID | Blocker | Resolution Issue |
|---|---|---|
| D-01 | EC2 Role / Instance Profile not configured | #280 |
| D-02 | EC2 creation permission not tested | #281 |
| D-03 | 8 GiB peak load not tested | #282 |
| D-04 | Staging approval not issued | #283 |
| D-05 | Local-only runtime restrictions | #284 |
| D-06 | Truth ledger missing | Backend follow-up |
| D-07 | Fund gap puzzle file missing | Backend follow-up |
| D-08 | HTTPS / fixed IP / access control | #285 |
| D-09 | Remote Vite and Cookie validation | #286 |
| D-10 | OIDC support not verified | #287 |
| D-11 | Full gameplay E2E incomplete | Backend follow-up |

## 20. Deployment Acceptance Criteria

- [ ] IAM 및 Instance Profile 구성
- [ ] EC2 생성 및 SSM 접속
- [ ] Docker Compose 실행
- [ ] Ollama BGE-M3 임베딩 검증
- [ ] Staging 승인 계약 적용
- [ ] 비공개 콘텐츠 무결성 검증
- [ ] Django 및 FastAPI 실행
- [ ] OpenAI 및 RAG 연결 검증
- [ ] HTTPS 및 팀원 접근 제한
- [ ] Secure Cookie 및 세션 복원
- [ ] 프론트엔드 원격 API 연결
- [ ] 피크 메모리 및 CPU 검증
- [ ] 데이터 영속성 검증
- [ ] 배포 및 실패 복구 검증
- [ ] 비용 및 로그 확인
- [ ] 운영 종료 후 리소스 정리

## 21. Architecture Decision Record

| Decision | Selected Option |
|---|---|
| ADR-01 | Project-based Free Plan |
| ADR-02 | Sydney Region |
| ADR-03 | Single m7i-flex.large EC2 |
| ADR-04 | Existing Default VPC |
| ADR-05 | Encrypted gp3 50 GiB |
| ADR-06 | Host Runtime and Docker Compose |
| ADR-07 | SQLite 유지 및 DB 분리 |
| ADR-08 | Separate Staging Approval |
| ADR-09 | Builder ID and CloudShell |
| ADR-10 | SSM preferred |
| ADR-11 | HTTPS and team access control |
| ADR-12 | 14-day operation |

## 22. Deployment Lifecycle

운영 기간은 실제 서비스 개방 시점부터 14일을 목표로 한다.

운영 종료 시:

1. 프론트엔드 담당자에게 종료 일정 공유
2. 필요한 데이터 및 로그 백업
3. 외부 API 접근 차단
4. EC2 종료
5. Elastic IP 해제
6. 불필요한 EBS 및 스냅샷 정리
7. 임시 배포 권한 및 비밀정보 정리
8. 최종 비용 및 크레딧 확인

필요한 데이터의 보존 여부를 확인한 후
리소스 삭제 작업을 수행한다.

## 23. References

- AWS Project Creation
  https://docs.aws.amazon.com/accounts/latest/reference/create-project.html

- AWS Project SCP and RCP
  https://docs.aws.amazon.com/accounts/latest/reference/scps-and-rcps-for-projects.html

- AWS Free Tier EC2
  https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html

- AWS Systems Manager Instance Permissions
  https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-instance-permissions.html

- AWS VPC Pricing
  https://aws.amazon.com/vpc/pricing/

- Let's Encrypt IP Address Certificates
  https://letsencrypt.org/2026/01/15/6day-and-ip-general-availability

- Let's Encrypt Certbot IP Certificates
  https://letsencrypt.org/2026/03/11/shorter-certs-certbot

## 24. Conclusion

AWS Staging 초기 아키텍처 설계를 완료하였다.

프로젝트 기반 Free Plan 환경을 유지하고
시드니 리전의 m7i-flex.large 단일 인스턴스를 사용한다.

기존 백엔드 및 RAG 아키텍처를 최대한 유지하면서
Staging 전용 콘텐츠 승인 계약과 보안 정책을 구성한다.

본 이슈에서는 EC2, EBS, Elastic IP 등의
과금 인프라를 생성하지 않았다.

실제 배포 및 성능 검증은 후속 하위 이슈에서 수행한다.
