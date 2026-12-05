# Day 13 - Nginx Reverse Proxy and HTTPS Deployment

## 1. 작업 개요

- Project: 마지막 기록: 졸업하지 못한 밤
- Case: CASE-001
- Environment: Staging
- Date: 2026-12-01 KST
- Parent Issue: #278
- Issue: #285
- Branch: infra/285-nginx-https
- Previous Issue: #284

### 목표

AWS EC2에서 실행 중인 FastAPI를 공인 HTTPS로 연결하고
팀 내부 접근 인증 및 네트워크 격리를 구성한다.

별도 도메인 구매 없이 Elastic IP 기반 인증서를 사용한다.

## 2. 최종 아키텍처

```mermaid
flowchart TD
    Browser["Team Browser"]
    EIP["Elastic IP"]
    HTTP["TCP 80 / ACME Only"]
    HTTPS["TCP 443 / TLS"]
    Auth["Nginx Basic Auth"]
    Frontend["React Frontend - Pending"]
    FastAPI["FastAPI :8000"]
    Django["Django :18004"]
    Qdrant["Qdrant :6333"]
    Neo4j["Neo4j :7687"]
    Ollama["Ollama :11434"]
    Certbot["Certbot Renewal"]
    OpenAI["OpenAI"]

    Browser --> EIP
    EIP --> HTTP
    EIP --> HTTPS
    HTTP --> Certbot
    HTTPS --> Auth
    Auth -. Future .-> Frontend
    Auth --> FastAPI
    FastAPI --> Django
    FastAPI --> Qdrant
    FastAPI --> Neo4j
    FastAPI --> Ollama
    FastAPI --> OpenAI
    Certbot -. Deploy Hook .-> HTTPS
```

## 3. Elastic IP

| Item | Value |
|---|---|
| Region | ap-southeast-2 |
| Name | case001-staging-eip |
| Public IPv4 | 13.236.34.151 |
| Private IPv4 | 172.31.11.166 |
| Allocation ID | eipalloc-0f35967f5e6f9c938 |
| Association ID | eipassoc-089c1edd5d56c1315 |
| Instance ID | i-070fe042805a5093c |

Elastic IP 할당 전 Dry Run을 사용해 권한을 확인했다.

실제 할당 및 EC2 연결에 성공했으며 AWS Free Plan을
업그레이드하지 않았다.

기존 자동 할당 Public IPv4는 교체되었다.

연결 이후 다음 항목을 확인했다.

- SSM Online
- Nginx Active
- Django Health PASS
- FastAPI Readiness PASS
- 기존 Private IPv4 유지
- 기존 데이터베이스 및 애플리케이션 유지

## 4. Security Group

Security Group:

    sg-01b79034069b36018

| Protocol | Port | Source | Purpose |
|---|---:|---|---|
| TCP | 80 | 0.0.0.0/0 | ACME HTTP-01 |
| TCP | 443 | 0.0.0.0/0 | Protected HTTPS |

Rule IDs:

- HTTP: sgr-0fd3445dede40ba48
- HTTPS: sgr-0d171a9b071d14499

TCP 80과 443 이외의 Inbound Rule은 추가하지 않았다.

기존 IPv4 Outbound 정책은 유지한다.

## 5. Nginx Deployment

Version: nginx 1.24.0 (Ubuntu)

| Configuration | Server Path |
|---|---|
| Loopback Proxy | /etc/nginx/sites-available/case001-staging |
| ACME Listener | /etc/nginx/conf.d/case001-acme.conf |
| HTTPS Listener | /etc/nginx/conf.d/case001-https.conf |

### 5.1 Loopback Proxy

- Bind: 127.0.0.1:80
- Upstream: 127.0.0.1:8000
- Allowed paths: /_nginx_health, /health/ready, /api/games
- Game session API prefix: /api/games/
- Other paths: HTTP 404

### 5.2 ACME HTTP Listener

- Bind: 172.31.11.166:80
- Webroot: /var/www/case001-acme
- Allowed path: /.well-known/acme-challenge/
- Other paths: HTTP 404
- Non-GET challenge methods restricted

일반 HTTP 게임 API 요청은 허용하지 않는다.

### 5.3 HTTPS Listener

- Bind: 172.31.11.166:443
- Server Name: 13.236.34.151
- TLS Protocols: TLS 1.2 / TLS 1.3
- Basic Authentication: enabled
- Upstream: 127.0.0.1:8000
- Client Body Limit: 1 MiB
- Proxy Connect Timeout: 5 seconds
- Proxy Send Timeout: 30 seconds
- Proxy Read Timeout: 90 seconds
- Proxy Cache: disabled
- Session Tickets: disabled

### 5.4 Security Headers

- X-Content-Type-Options: nosniff
- X-Frame-Options: DENY
- Referrer-Policy: no-referrer
- Cache-Control: no-store

Authorization 및 내부 콘텐츠 서비스 토큰 헤더를
FastAPI로 전달하지 않도록 구성했다.

클라이언트 전달 Forwarded 헤더를 제거하고
X-Forwarded-For 및 X-Forwarded-Proto를 재설정한다.

게임 세션 경로의 Access Log를 비활성화했다.

Error Log 및 FastAPI Journal에는 세션 식별자가
포함될 수 있으므로 외부 공유 시 별도 마스킹이 필요하다.

## 6. Reverse Proxy Troubleshooting

최초 Nginx Reload 직후 /health/ready 요청에서
HTTP 404가 반환되어 기존 설정으로 롤백했다.

기존 설정 백업:

    /etc/case001/nginx-site.pre-proxy.conf

롤백 이후 기존 파일과 백업 파일의 일치를 확인했다.

재적용 시 신규 Worker 준비를 기다리도록 변경했다.

| Attempt | HTTP Status |
|---|---:|
| 1 | 404 |
| 2 | 200 |

Reload 직후 Worker 전환 시점 문제가 유력하며,
최종 Reverse Proxy 경로 검증은 10/10 PASS였다.

HTTPS 정상 인증 과정에서도 일시적으로 404가 발생했다.
설정 변경 없이 재호출하여 HTTP 200을 확인했다.

해당 HTTPS 404의 정확한 발생 원인은 확정하지 못했다.

## 7. Let's Encrypt IP Certificate

- Certificate Name: case001-staging-ip
- Identifier: 13.236.34.151
- Key Type: ECDSA
- Issuer: Let's Encrypt YE1
- Certificate Profile: shortlived
- Challenge: HTTP-01
- Authenticator: webroot
- Certbot Distribution: Snap

Certificate path:

    /etc/letsencrypt/live/case001-staging-ip/fullchain.pem

Private key path:

    /etc/letsencrypt/live/case001-staging-ip/privkey.pem

| Item | Result |
|---|---|
| Dry Run | PASS |
| Production Issuance | PASS |
| Subject Alternative Name | IP MATCH |
| Public CA Chain | PASS |
| Initial Expiry UTC | 2026-12-08 05:24:39 |
| Initial Expiry KST | 2026-12-08 14:24:39 |

최초 인증서는 단기 유효기간 인증서이며,
운영 기간 동안 자동 갱신이 필요하다.

인증서 및 개인키는 Git에 저장하지 않는다.

## 8. Basic Authentication

Authentication file:

    /etc/nginx/auth/case001-staging.htpasswd

| Item | Value |
|---|---|
| Authentication | HTTP Basic Auth |
| Password Hash | bcrypt |
| bcrypt Cost | 12 |
| File Owner | root:www-data |
| File Permission | 0640 |
| Realm | CASE-001 Staging |

현재 관리자 인증 계정 하나를 사용한다.

계정별 분리, 인증 실패 Rate Limiting,
사용자별 감사 로그는 후속 보안 개선 대상으로 남긴다.

평문 비밀번호와 비밀번호 해시 파일은 저장소에 포함하지 않는다.

## 9. Certificate Renewal

Timer:

    snap.certbot.renew.timer

Deploy Hook:

    /etc/letsencrypt/renewal-hooks/deploy/case001-nginx-reload.sh

Hook 동작:

1. 갱신된 인증서 Lineage 확인
2. Nginx 설정 문법 검사
3. Nginx Reload
4. Journal에 실행 결과 기록

### Renewal simulation

```bash
sudo /snap/bin/certbot renew \
    --cert-name case001-staging-ip \
    --dry-run \
    --run-deploy-hooks
```

| Verification | Result |
|---|---|
| Renewal Dry Run | PASS |
| Deploy Hook Execution | PASS |
| Nginx Configuration Test | PASS |
| Nginx Reload | PASS |
| Renewal Timer | Enabled |

nginx -t의 정상 검사 메시지가 stderr로 출력되어
Certbot에서 error output으로 표시되었으나,
전체 갱신 시뮬레이션은 성공했다.

실제 운영 인증서의 무인 갱신 결과는 아직 관측하지 않았다.

## 10. Live External HTTP Verification

ACME 전용 HTTP Listener 외부 검증:

| Route | HTTP |
|---|---:|
| / | 404 |
| /api/games | 404 |
| /api/content/ | 404 |
| /health/ready | 404 |
| /docs | 404 |
| /openapi.json | 404 |
| /admin/ | 404 |

7/7 PASS.

## 11. Live External HTTPS Verification

| Test | Expected | Actual | Result |
|---|---:|---:|---|
| Unauthenticated Health | 401 | 401 | PASS |
| Unauthenticated Games | 401 | 401 | PASS |
| Unauthenticated Session | 401 | 401 | PASS |
| Swagger | 404 | 404 | PASS |
| ReDoc | 404 | 404 | PASS |
| OpenAPI | 404 | 404 | PASS |
| Django Admin | 404 | 404 | PASS |
| Django Content | 404 | 404 | PASS |
| Authenticated Health | 200 | 200 | PASS |

Authenticated response:

    {"status":"ready"}

TLS certificate verification result:

    0

### TLS Protocol Verification

| Protocol | HTTP | Certificate |
|---|---:|---|
| TLS 1.2 | 401 | PASS |
| TLS 1.3 | 401 | PASS |

인증서 검증을 비활성화하는 curl -k 옵션은 사용하지 않았다.

## 12. External Port Isolation

| Port | Service | Result |
|---:|---|---|
| 22 | SSH | BLOCKED |
| 6333 | Qdrant | BLOCKED |
| 7474 | Neo4j HTTP | BLOCKED |
| 7687 | Neo4j Bolt | BLOCKED |
| 8000 | FastAPI | BLOCKED |
| 11434 | Ollama | BLOCKED |
| 18004 | Django | BLOCKED |

CloudShell에서 실제 외부 TCP 연결을 시도했으며
7/7 포트에서 연결이 차단되었다.

## 13. Repository Deployment Files

| Repository | Deployment Target |
|---|---|
| deploy/nginx/case001-staging.conf | /etc/nginx/sites-available/case001-staging |
| deploy/nginx/case001-acme.conf | /etc/nginx/conf.d/case001-acme.conf |
| deploy/nginx/case001-https.conf | /etc/nginx/conf.d/case001-https.conf |
| deploy/certbot/case001-nginx-reload.sh | /etc/letsencrypt/renewal-hooks/deploy/case001-nginx-reload.sh |

Nginx configuration ownership: root:root / 0644.
Certbot hook ownership: root:root / 0750.

설정 파일은 현재 Staging 인스턴스의 IP에 결합되어 있다.
다른 서버에 배포할 때 IP와 인증서 경로를 검증해야 한다.

### SHA256

Loopback:

    18497d7c43788d92401a9b089b95fe56de690fc65e00e49f72d139f356d820f5

ACME:

    e8f964937a212b9de56866f13666f6dc854f10e2cb26e7702c15ef81164e5b19

HTTPS:

    32c73e60b13d2da896de60a2f8621dcf6ee78608db6241bef86d0a237bc61332

Renewal Hook:

    83cc5eb1d90d303275e4d287655a32ec83a0a2615abab2f2adfc98750c27116f

## 14. Operations

Check configuration:

```bash
sudo nginx -t
sudo systemctl is-active nginx
```

Reload configuration:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Check certificates:

```bash
sudo /snap/bin/certbot certificates
```

Check renewal timer:

```bash
sudo systemctl list-timers --all --no-pager | grep certbot
```

Check renewal hook:

```bash
sudo journalctl -t case001-cert-renewal -n 20 --no-pager
```

External health check:

```bash
curl --user staging-admin \
    https://13.236.34.151/health/ready
```

비밀번호는 대화형 프롬프트에 직접 입력한다.

## 15. Known Limitations

- Frontend는 아직 배포하지 않았다.
- 브라우저 Secure Cookie 동작은 아직 검증하지 않았다.
- 실제 HTTPS 게임 생성 및 플레이 흐름은 후속 검증 대상이다.
- 공인 인증서 무인 갱신은 아직 관측하지 않았다.
- Basic Auth 관리자 계정 하나만 구성했다.
- 인증 실패 Rate Limiting은 아직 미구성이다.
- 인증 상태의 제한 경로 전체 회귀 테스트가 필요하다.
- TLS 1.2 / 1.3 연결은 확인했으나 구버전 TLS 거부 테스트는 미실행이다.
- EC2 전체 재부팅 복구는 미검증이다.
- 전체 보안 취약점 점검 및 부하 테스트는 미실행이다.
- 기존 증거 수집 API HTTP 503은 별도 백엔드 결함이다.
- 최종 추리, 퍼즐 및 E30의 콘텐츠 승인 상태는 유지한다.

## 16. Final Result

Nginx Reverse Proxy and HTTPS deployment: PASS.

- Elastic IP association completed
- Public HTTPS certificate issued
- Nginx TLS configured
- Basic Authentication configured
- Renewal simulation completed
- Deploy Hook verified
- External HTTPS Health HTTP 200
- External unauthenticated game access blocked
- Restricted management routes blocked
- Internal network isolation 7/7 PASS

Staging URL:

    https://13.236.34.151

Health endpoint:

    https://13.236.34.151/health/ready

Next:

- #286 Frontend AWS Deployment
- #287 CI/CD
- #288 Final Integration Validation

Frontend 배포 및 전체 게임 플레이 검증은
이번 작업 범위에 포함하지 않는다.
