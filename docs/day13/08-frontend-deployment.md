# Day 13 - Frontend AWS Staging Deployment

## 1. 작업 개요

- 상위 이슈: #278
- 하위 이슈: #286
- 브랜치: infra/286-frontend-deployment
- 프로젝트: CASE-001
- 환경: AWS Staging
- 리전: ap-southeast-2
- 목적: React Frontend와 Backend의 HTTPS 통합 배포

이번 작업은 팀 내부 Staging 구축을 목적으로 한다.
전체 게임 플레이 및 정식 서비스 공개 완료를 의미하지 않는다.

## 2. 기술 스택

| 구분 | 기술 |
|---|---|
| Frontend | React 18.3.1 |
| Router | React Router DOM 6.30.6 |
| Language | TypeScript 5.6.3 |
| Build | Vite 5.4.11 |
| Node.js | 22.22.0 |
| npm | 10.9.4 |
| Web Server | Nginx 1.24.0 |
| Backend | FastAPI / Django |
| Deployment | AWS EC2 Static Hosting |
| Authentication | Basic Auth |
| TLS | TLS 1.2 / TLS 1.3 |

Node.js는 로컬 빌드에만 사용한다.
EC2에서는 Nginx가 정적 파일을 직접 제공한다.

## 3. 배포 아키텍처

    Browser
        |
        HTTPS + Basic Auth
        |
        Nginx
        |
        +-- React Static Files
        |
        +-- FastAPI :8000
                |
                +-- Django :18004
                +-- Multi-Agent / MCP
                +-- Qdrant
                +-- Neo4j
                +-- Ollama
                +-- OpenAI

Frontend와 Backend는 동일 Origin에서 제공한다.
API Base URL은 /api를 사용한다.
HashRouter 구조이므로 광범위한 SPA fallback은 적용하지 않는다.

별도의 CloudFront, 상시 S3 Bucket 및 Node.js 서버를 사용하지 않는다.

## 4. 의존성 보안 개선

| Package | 변경 후 |
|---|---|
| react-router-dom | 6.30.6 |
| react-router | 6.30.6 |
| @remix-run/router | 1.23.4 |

| 검증 항목 | 결과 |
|---|---|
| npm ci | PASS |
| TypeScript Compilation | PASS |
| Production Build | PASS |
| Spoiler Check | PASS |
| Production High Vulnerability | 0 |
| Production Moderate Vulnerability | 2 |
| 전체 Audit Vulnerability | 4 |

기존 운영 High 등급 취약점을 제거하였다.
Production Audit 종료 코드는 1로 잔여 취약점이 존재한다.

관련 Advisory:

- GHSA-wrjc-x8rr-h8h6
- GHSA-337j-9hxr-rhxg
- GHSA-67mh-4wv8-2f99

React Router 7 마이그레이션은 이번 배포 범위에서 제외하였다.

Navigation 코드 검토 결과 대부분 내부 경로를 사용한다.
Toast 이동 경로는 /evidence 및 /chat/{event.id} 형태이다.
NPC ID 및 이벤트 ID 검증은 후속 개선 대상으로 유지한다.

정식 공개 전 잔여 취약점에 대한 재평가가 필요하다.

## 5. Production Build

실행 명령:

    npm ci
    npm run build
    npm run spoiler
    npm audit --omit=dev

| 항목 | 결과 |
|---|---:|
| Transformed Modules | 2050 |
| Build Duration | 4.49 seconds |
| Original Files | 122 |
| Original Bytes | 44828271 |
| Deployment Files | 96 |
| Excluded Files | 26 |

주요 번들:

- assets/index-DWlnbbLe.js
- assets/index-ZTnSXgxj.css

## 6. 배포 패키지

Base Commit:

    de4679ea09ed46817e9c3d424a94f1884db3ab62

Source Tree:

    bd9206f8690030a87414b4a67a2c5e2061c9a90f

Source Tree는 의존성 패치를 반영한 배포 시점의 Git Tree이다.
최종 PR의 Git Tree와는 다를 수 있다.

| 항목 | 값 |
|---|---|
| Archive | case001-staging-frontend.zip |
| Archive Size | 43385469 bytes |
| Manifest Size | 18207 bytes |
| Included Files | 96 |
| Excluded Files | 26 |

Archive SHA256:

    438dbc68c63df72608078951cecb9bc69694e9183830730eeb21faa3636abdfe

Manifest SHA256:

    d016d72e78e5c7cf111648f879b839ed361f58b74a15f54e8c24f6892d4d59d1

ZIP 내부 파일별 SHA256 검증을 완료하였다.
배포 패키지와 Manifest는 Git Ignore 경로에 저장하였다.

## 7. 민감 이미지 보호

| 구분 | 파일 수 | 처리 |
|---|---:|---|
| 증거 이미지 | 20 | 배포 제외 |
| 엔딩 이미지 | 6 | 배포 제외 |
| 나머지 리소스 | 96 | EC2 배치 |

원본 public 및 dist 디렉터리는 삭제하지 않았다.
배포 ZIP 생성 과정에서만 민감 이미지를 제외하였다.

HTTPS 허용 경로:

- /assets/logo/
- /assets/album/
- /assets/characters/
- /assets/backgrounds/
- 빌드된 JavaScript, CSS, Font
- 빌드된 dither 이미지

증거 및 엔딩 경로는 명시적으로 HTTP 404를 반환한다.
다른 미허용 정적 리소스도 기본 차단 정책을 적용한다.

Basic Auth는 게임 진행도 기반 접근 제어를 대신하지 않는다.
나머지 이미지의 전체 시각적 스포일러 검증은 완료되지 않았다.

증거 및 엔딩 이미지는 서버 권한 검사 기반 제공 방식이 필요하다.

## 8. Private S3 Transfer

임시 S3 Bucket을 이용하여 ZIP과 Manifest를 전송하였다.

적용한 보안 정책:

- Public Access Block 전체 활성화
- SSE-S3 AES256 암호화
- BucketOwnerEnforced
- SHA256 객체 무결성 검사
- 정확한 객체 2개에 대한 GetObject 권한
- HTTPS 전송 조건
- IAM 권한 만료 조건

| 항목 | 결과 |
|---|---|
| AWS Account / Region | PASS |
| S3 Public Access Block | PASS |
| Object Encryption | PASS |
| Object Ownership | PASS |
| ZIP Integrity | PASS |
| Manifest Integrity | PASS |
| EC2 Instance Role | PASS |
| Temporary IAM Removal | PASS |
| Temporary S3 Removal | PASS |

최종 S3 Bucket 목록은 빈 배열로 확인하였다.
IAM Inline Policy는 기존 Parameter Store Guard만 유지한다.

CloudShell의 로컬 임시 파일 삭제 여부는 별도 확인이 필요하다.

## 9. EC2 Release Management

    /var/www/case001/
        current -> releases/bd9206f8690030a87414b4a67a2c5e2061c9a90f
        releases/
            bd9206f8690030a87414b4a67a2c5e2061c9a90f/
                index.html
                assets/

| 항목 | 값 |
|---|---|
| Owner | root:www-data |
| File Mode | 0640 |
| Directory Mode | 0750 |
| Installed Files | 96 |
| Disk Usage | 약 43 MiB |
| Nginx Write Permission | Denied |

ZIP 경로 및 파일 유형을 검사하였다.
임시 디렉터리에 설치 후 SHA256을 검증하였다.
검증된 디렉터리를 Release 경로로 이동하였다.
current Symlink로 활성 Release를 연결하였다.

향후 CI/CD에서는 atomic Symlink 전환 및 Rollback을 구현한다.

## 10. Nginx Configuration

### Internal Server

- Listen: 127.0.0.1:80
- Root: /var/www/case001/current
- Static Hosting
- FastAPI Reverse Proxy
- Evidence 및 Ending 경로 차단

### External HTTPS Server

- Basic Auth 유지
- 기존 TLS 인증서 유지
- Static Resource Allowlist
- Cache-Control: no-store
- X-Content-Type-Options: nosniff
- X-Frame-Options: DENY
- Referrer-Policy: no-referrer
- Backend로 내부 인증 헤더 전달 차단

### Route Policy

| Route | Policy |
|---|---|
| / | React Frontend |
| /api/games | FastAPI |
| /api/games/* | FastAPI |
| /health/ready | FastAPI |
| 허용된 정적 리소스 | Static Hosting |
| /assets/evidence/* | HTTP 404 |
| /assets/ending/* | HTTP 404 |
| /api/content/* | HTTP 404 |
| /admin/* | HTTP 404 |
| /docs | HTTP 404 |
| /openapi.json | HTTP 404 |
| 기타 미등록 경로 | HTTP 404 |

Internal Configuration SHA256:

    f947686e0f02483e4b4b9a423046424178e3a62c06d37f89ade2a151f01a4424

External Configuration SHA256:

    4405a13ee8c85683fc9501fac678c00235dd444fc8f507d4ce3eb1912947175c

EC2 실제 설정과 로컬 설정의 SHA256 일치를 확인하였다.

## 11. 통합 검증 결과

| Test | Result |
|---|---|
| ZIP File Integrity | 96/96 PASS |
| Installed File Integrity | 96/96 PASS |
| Internal Static HTTP Integrity | 96/96 PASS |
| Internal Restricted Routes | 12/12 PASS |
| External Unauthenticated Frontend | HTTP 401 PASS |
| External Authenticated Frontend | HTTP 200 PASS |
| External JavaScript | HTTP 200 PASS |
| External CSS | HTTP 200 PASS |
| External Logo | HTTP 200 PASS |
| External Restricted Routes | 11/11 PASS |
| Album Image | HTTP 200 PASS |
| Character Image | HTTP 200 PASS |
| Restricted Evidence Image | HTTP 404 PASS |
| Unauthenticated Image | HTTP 401 PASS |
| FastAPI Readiness | PASS |
| Invalid Game Session Access | HTTP 404 PASS |
| Nginx Syntax | PASS |
| Public CA TLS Verification | PASS |
| Basic Browser Gameplay | 사용자 확인 |
| Full Gameplay E2E | 미완료 |

실제 브라우저에서 게임 진행이 가능함을 사용자 보고로 확인하였다.

개별 브라우저 테스트 항목 및 Cookie 속성 전체에 대한 검증은
이번 작업에서 완료되지 않았다.

추가 인증 이미지 요청에서 HTTP 401이 한 차례 발생하였다.
이전 요청에서는 HTTP 200을 확인하였다.
추가 인증 실패 원인은 확정되지 않았다.

## 12. 장애 및 해결 내역

### S3 jq 검증 오류

- 원인: JSON 필드 접근 문법 오류
- 해결: jq 필드 앞 점 표기 추가
- 결과: 기존 Bucket을 재사용하여 업로드 완료

### Router 보안 취약점

- React Router 6.30.6으로 업데이트
- 운영 High 등급 취약점 제거
- Moderate 등급 취약점 2개 잔존

### Nginx Reload 직후 HTTP 404

- Reload 직후 첫 요청에서 HTTP 404 관찰
- 재시도 후 정상 응답 확인
- 정확한 원인은 확정되지 않음

### 일반 이미지 HTTP 404

- 원인: 제한 모드의 이미지 접근 정책
- 해결: Album, Characters, Backgrounds 경로 허용
- 증거 및 엔딩 이미지 차단 유지

## 13. Rollback

Nginx 변경 전 설정 백업 경로:

- /etc/case001/nginx-site.pre-frontend.conf
- /etc/case001/nginx-https.pre-frontend.conf
- /etc/case001/nginx-https.pre-image-access.conf

기존 설정 복원 후 nginx -t 및 reload를 수행한다.

첫 Frontend Release이므로 이전 Release는 존재하지 않는다.
실제 장애 상황에서의 전체 Rollback 검증은 미완료 상태이다.

## 14. 잔여 작업

| 항목 | 상태 |
|---|---|
| Evidence Available API | HTTP 503 |
| Chapter Progression | 전체 검증 미완료 |
| Fund Gap Puzzle | 미승인 |
| E30 Consent | 미설정 |
| Final Truth / Ending | 미승인 |
| Evidence Images | 배포 제외 |
| Ending Images | 배포 제외 |
| 일부 장면 및 조사 이미지 | 접근 제한 |
| Production Moderate Vulnerabilities | 2개 |
| Navigation ID Validation | 후속 개선 |
| CI/CD | #287 |
| Final Integration | #288 |

백엔드 게임 로직 결함은 AWS 구축 완료 이후 수정한다.
기존 콘텐츠 승인 및 권한 게이트를 우회하지 않는다.

## 15. 결론

React Frontend를 AWS EC2에 배치하고 기존 Backend와
동일 Origin의 HTTPS 환경에서 연동하였다.

정적 파일 무결성, 접근 제어, TLS 및 Backend Proxy를 검증하였다.
임시 S3 Bucket과 IAM 전송 권한을 제거하였다.

팀 내부 Staging 배포 기반 구축을 완료하였다.
정식 공개 및 전체 게임 플레이 검증은 후속 작업으로 유지한다.
