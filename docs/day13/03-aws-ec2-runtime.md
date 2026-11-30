# Day13 - AWS EC2 and Server Runtime

## 1. Document Information

| Item | Value |
|---|---|
| Project | 마지막 기록: 졸업하지 못한 밤 |
| Case ID | CASE-001 |
| Parent Issue | #278 |
| Issue | #281 |
| Date | 2026-12-01 |
| Environment | Staging |
| Status | Base Infrastructure Verified |

## 2. 목적

CASE-001 Staging 배포에 필요한 AWS EC2 및
Linux 기반 애플리케이션 실행 환경을 구축한다.

기존 FastAPI, Django, Multi-Agent, MCP 및
AI/RAG 아키텍처를 유지하기 위한 기반 환경을 구성한다.

외부 서비스 공개 전 서버 보안 설정을 완료한다.

## 3. AWS Project Environment

| Item | Value |
|---|---|
| Project | CASE001.Staging |
| AWS Plan | Free Plan |
| Region | ap-southeast-2 |
| Availability Zone | ap-southeast-2a |
| Human Authentication | AWS Builder ID |
| Management Interface | AWS CloudShell |
| Server Access | SSM Session Manager |
| Monthly Budget | USD 60 |

기존 일반 AWS 계정과 분리된 프로젝트 계정을 사용한다.

고급 기능 활성화 및 Paid Plan 전환을 수행하지 않았다.

## 4. Git Verification

| Item | Result |
|---|---|
| Branch | infra/281-aws-ec2-runtime |
| Origin Dev Sync | 0 / 0 |
| Previous Architecture Document | Exists |
| Previous IAM Document | Exists |
| Existing Day6 Untracked File | Preserved |

기존 백엔드 소스코드는 변경하지 않았다.

## 5. AMI Verification

| Item | Value |
|---|---|
| AMI ID | ami-0c66e65aa653719c5 |
| OS | Ubuntu Server 24.04 LTS |
| Installed OS | Ubuntu 24.04.5 LTS |
| Publisher | Canonical |
| Publisher ID | 099720109477 |
| Architecture | x86_64 |
| AMI Creation Date | 2026-11-29 |
| Root Device | /dev/sda1 |
| Root Device Type | ebs |
| Virtualization | hvm |
| State | available |

Canonical 공식 SSM Public Parameter를 통해
현재 리전의 Ubuntu AMI를 조회하였다.

## 6. EC2 Permission Verification

| Item | Result |
|---|---|
| Instance Type | m7i-flex.large |
| FreeTierEligible | true |
| IAM Instance Profile | Exists |
| Existing CASE-001 Instance | None before launch |
| RunInstances Dry Run | DryRunOperation |

Dry Run에서 인스턴스 생성 권한을 사전 검증하였다.

실제 EC2 생성도 정상적으로 완료하였다.

## 7. EC2 Configuration

| Item | Value |
|---|---|
| Instance Name | case001-staging-api |
| Instance Type | m7i-flex.large |
| vCPU | 2 |
| Advertised Memory | 8 GiB |
| OS Available Physical RAM | 7.6 GiB |
| Architecture | x86_64 |
| Purchase Option | On-Demand |
| Region | ap-southeast-2 |
| Availability Zone | ap-southeast-2a |
| Public IPv4 | Auto assigned |
| Elastic IP | Not allocated |
| SSH Key Pair | Not used |
| Detailed Monitoring | Disabled |
| Shutdown Behavior | Stop |
| Launch Date KST | 2026-12-01 |

실제 인스턴스 ID와 공인 IP는 AWS 콘솔에서 관리한다.

공인 IPv4는 Elastic IP가 아니므로
인스턴스 중지 및 재시작 이후 변경될 수 있다.

## 8. EBS Configuration

| Item | Value |
|---|---|
| Volume Type | gp3 |
| Capacity | 50 GiB |
| IOPS | 3000 |
| Throughput | 125 MiB/s |
| Encryption | Enabled |
| Volume State | in-use |
| Attachment | attached |
| DeleteOnTermination | true |

EBS 암호화 및 인스턴스 연결 상태를 확인하였다.

운영 종료 시 인스턴스를 Terminate하기 전에
필요한 콘텐츠 및 데이터베이스를 백업해야 한다.

## 9. Network and Security Group

| Item | Value |
|---|---|
| VPC | Existing Default VPC |
| Subnet CIDR | 172.31.0.0/20 |
| Internet Gateway | Existing |
| Security Group | case001-staging-api-sg |
| Inbound Rule Count | 0 |
| Outbound | All IPv4 traffic |

CASE-001 전용 Security Group을 생성하였다.

기존 Default Security Group을 수정하지 않았다.

### External Port Policy

| Port | Service | External Access |
|---:|---|---|
| 22 | SSH | Blocked |
| 80 | HTTP | Blocked |
| 443 | HTTPS | Blocked |
| 8000 | FastAPI | Blocked |
| 18004 | Django | Blocked |
| 6333 | Qdrant | Blocked |
| 7474 | Neo4j HTTP | Blocked |
| 7687 | Neo4j Bolt | Blocked |
| 11434 | Ollama | Blocked |

HTTP 및 HTTPS 공개는 #285에서 구성한다.

## 10. IAM and Instance Metadata

| Item | Value |
|---|---|
| Instance Profile | case001-staging-ec2-role |
| IAM Role | case001-staging-ec2-role |
| HttpEndpoint | enabled |
| HttpTokens | required |
| HttpPutResponseHopLimit | 1 |
| HttpProtocolIpv6 | disabled |
| InstanceMetadataTags | disabled |
| Metadata State | applied |

IMDSv2 필수 설정을 적용하였다.

EC2에 장기 AWS Access Key를 저장하지 않았다.

## 11. SSM Session Manager

| Item | Result |
|---|---|
| SSM Agent Version | 3.3.4793.0 |
| Ping Status | Online |
| Platform | Ubuntu |
| Platform Version | 24.04 |
| Session Manager Connection | PASS |
| Session User | ssm-user |
| Agent Service | active |

SSH 포트를 개방하지 않고 실제 서버에 접속하였다.

### Terminal Responsibilities

| Terminal | Responsibility |
|---|---|
| Local PowerShell | Git, development, documentation |
| AWS CloudShell | AWS resource management |
| SSM Ubuntu | Server configuration and runtime |

EC2에는 AWS CLI를 별도로 설치하지 않았다.

AWS 관리 명령어는 CloudShell에서 실행한다.

## 12. Ubuntu Base Environment

| Item | Version or Result |
|---|---|
| Operating System | Ubuntu 24.04.5 LTS |
| Kernel | 7.0.0-1018-aws |
| Architecture | x86_64 |
| Cloud-init | done |
| Git | 2.43.0 |
| curl | 8.5.0 |
| jq | 1.7 |
| Timezone | UTC |
| Reboot Required | false at package check |

시스템 초기화 및 필수 패키지 확인을 완료하였다.

서버 로그의 시간 기준은 UTC를 사용한다.

## 13. Swap Configuration

| Item | Value |
|---|---|
| Swap File | /swapfile |
| Capacity | 4 GiB |
| File Mode | 600 |
| Owner | root:root |
| Swappiness | 10 |
| Persistence | /etc/fstab |
| Sysctl Configuration | /etc/sysctl.d/99-case001-memory.conf |

설정된 fstab 항목:

    /swapfile none swap sw 0 0

설정된 sysctl 항목:

    vm.swappiness=10

Swap은 암호화된 EBS에 위치한다.

OOM 위험 완화를 위한 보조 수단이며,
물리 메모리 확장과 동일한 성능을 제공하지 않는다.

재부팅 이후 실제 Swap 복원 여부는 아직 검증하지 않았다.

## 14. Docker Runtime

| Component | Version |
|---|---|
| Docker Engine | 29.10.1 |
| Docker Compose | v5.8.1 |
| Docker Buildx | v0.39.1 |
| Containerd | 2.4.2 |

Docker 공식 APT 저장소를 사용하였다.

### Verification

| Item | Result |
|---|---|
| Docker Service | active |
| Docker Autostart | enabled |
| Containerd Service | active |
| Containerd Autostart | enabled |
| Docker Hub Pull | PASS |
| hello-world Execution | PASS |

ssm-user 및 애플리케이션 사용자에게
Docker 그룹 권한을 추가로 부여하지 않았다.

Docker 명령은 관리자가 sudo를 통해 실행한다.

Qdrant 및 Neo4j는 #282에서 구성한다.

## 15. Python and uv Runtime

| Item | Version |
|---|---|
| System Python | 3.12.3 |
| Project Python | 3.13.18 |
| uv | 0.13.10 |
| OpenSSL | 3.5.9 |
| SQLite | 3.54.1 |

### Installation Paths

| Component | Path |
|---|---|
| uv | /usr/local/bin/uv |
| Python Directory | /opt/case001/python |
| Python Executable Link | /opt/case001/bin/python3.13 |

### Verification

| Item | Result |
|---|---|
| Python 3.13 Version | PASS |
| SSL Module | PASS |
| SQLite Module | PASS |
| Non-root Execution | PASS |
| System Python Preserved | PASS |

기존 Ubuntu 시스템 Python은 변경하지 않았다.

FastAPI 및 Django 의존성은 기존 uv.lock을
기준으로 후속 배포 단계에서 설치한다.

## 16. Application User

| Item | Value |
|---|---|
| User | case001 |
| Group | case001 |
| UID | 999 |
| GID | 987 |
| User Type | System Account |
| Login Shell | /usr/sbin/nologin |
| Sudo Permission | Not granted |
| Docker Group | Not granted |

FastAPI 및 Django의 비root 실행을 위한
애플리케이션 전용 사용자를 구성하였다.

## 17. Deployment Directory Structure

    /opt/case001/
        app/
        python/
        bin/

    /etc/case001/

    /var/lib/case001/
        private/
        django/
        game/

    /var/cache/case001/

### Directory Permissions

| Path | Mode | Owner |
|---|---:|---|
| /opt/case001/app | 750 | root:case001 |
| /etc/case001 | 700 | root:root |
| /var/lib/case001/private | 750 | root:case001 |
| /var/lib/case001/django | 750 | case001:case001 |
| /var/lib/case001/game | 750 | case001:case001 |
| /var/cache/case001 | 750 | case001:case001 |

### Application Permission Verification

| Check | Result |
|---|---|
| Application Source Read | PASS |
| Application Source Write Denied | PASS |
| Secret Directory Read Denied | PASS |
| Private Content Write Denied | PASS |
| Django DB Directory Write | PASS |
| Game DB Directory Write | PASS |
| Cache Directory Write | PASS |

별도의 서비스 권한 검사 스크립트가 정상적으로 통과하였다.

실제 비공개 콘텐츠 및 환경변수는 아직 저장하지 않았다.

## 18. Nginx Configuration

| Item | Value |
|---|---|
| Nginx Version | 1.24.0 |
| Ubuntu Package | 1.24.0-2ubuntu7.21 |
| Site Name | case001-staging |
| Listen Address | 127.0.0.1:80 |
| Default Site | Disabled |
| Server Tokens | off |
| Service | active |
| Autostart | enabled |

### Initial Configuration

~~~nginx
server {
    listen 127.0.0.1:80 default_server;
    server_name _;

    server_tokens off;

    location = /_nginx_health {
        access_log off;
        default_type text/plain;
        return 200 "ok\n";
    }

    location / {
        return 404;
    }
}
~~~

### Health Verification

| Endpoint | Expected | Actual |
|---|---|---|
| /_nginx_health | 200 | 200 |
| / | 404 | 404 |

Nginx는 현재 loopback 주소에만 바인딩한다.

외부 API Reverse Proxy 및 TLS는 아직 구성하지 않았다.

## 19. SSH Hardening

Ubuntu 초기 상태에서 SSH Socket Activation에 의해
22번 포트 리스너가 활성화되어 있었다.

SSM 전용 관리 환경을 유지하기 위해
SSH 서비스 및 소켓을 비활성화하였다.

    systemctl disable --now ssh.socket ssh.service

### Verification

| Item | Result |
|---|---|
| SSM Agent | active |
| SSH Port 22 Listener | None |
| Security Group SSH Inbound | None |
| Session Manager | Verified |

SSH 및 SCP 기반 배포를 기본 방식으로 사용하지 않는다.

후속 콘텐츠 배포 과정에서 별도 안전한 전송 방식을 구성한다.

## 20. Server Resource Measurements

아래 값은 각 구축 단계에서 확인한 시점별 실측값이다.

| Stage | RAM Used | Available RAM |
|---|---:|---:|
| Initial Ubuntu | 481 MiB | 7.1 GiB |
| Swap Configuration | 538 MiB | 7.1 GiB |
| Docker Installation | 749 MiB | 6.9 GiB |
| Python Installation | 655 MiB | 7.0 GiB |
| Final Base Runtime | 595 MiB | 7.0 GiB |

### Final Resource Status

| Resource | Total | Used | Available |
|---|---:|---:|---:|
| Physical RAM | 7.6 GiB | 595 MiB | 7.0 GiB |
| Swap | 4 GiB | 0 B | 4 GiB |
| Root Filesystem | 48 GiB | 7.2 GiB | 41 GiB |

### Load Average

| Interval | Value |
|---|---:|
| 1 Minute | 0.00 |
| 5 Minutes | 0.07 |
| 15 Minutes | 0.07 |

현재 수치는 기본 시스템 및 서버 런타임 측정값이다.

Qdrant, Neo4j, Ollama, FastAPI, Django의 실제
동시 실행 및 피크 부하 측정값이 아니다.

## 21. Troubleshooting

### 21.1 Initial Nginx Health Check Failure

| Item | Result |
|---|---|
| Configuration Syntax | PASS |
| Initial Health Request | HTTP 404 |
| Corrective Action | Nginx Restart |
| Final Health Request | HTTP 200 |
| Final Default Route | HTTP 404 |

Nginx 재시작 이후 문제가 해소되었다.

최초 404 발생의 정확한 원인은 확정하지 않았다.

### 21.2 AWS CLI Not Found

SSM Ubuntu 터미널에서 AWS 관리 명령어를 실행하여
aws: not found 오류가 발생하였다.

AWS CLI가 설치된 CloudShell로 이동하여 해결하였다.

EC2에 불필요한 AWS CLI를 추가 설치하지 않았다.

### 21.3 Terminal Paste Errors

명령어와 이전 터미널 출력이 함께 붙여넣어져
Shell Syntax 및 CLI ParameterValidation 오류가 발생하였다.

정상 명령어만 다시 실행하여 해결하였다.

AWS 리소스 설정 변경은 필요하지 않았다.

## 22. Final Infrastructure Verification

| Item | Result |
|---|---|
| EC2 State | running |
| EC2 System Status | ok |
| EC2 Instance Status | ok |
| Attached EBS Status | ok |
| EBS Encryption | true |
| Instance Profile | Attached |
| IMDSv2 | Required |
| SSM Agent | Online |
| Security Group Inbound | Empty |
| Docker Service | active / enabled |
| Containerd Service | active / enabled |
| Nginx Service | active / enabled |
| Nginx Health | PASS |
| SSH Port | Closed |
| Application Permission Test | PASS |
| Swap | Active |
| Git Dev Sync | PASS |

기본 인프라 및 실행 환경 검증을 완료하였다.

## 23. Cost Management

| Item | Estimated Cost |
|---|---:|
| EC2 14-day | USD 40.22 |
| EBS 14-day | USD 2.24 |
| Public IPv4 14-day | USD 1.68 |
| Total | USD 44.14 |
| Monthly Budget | USD 60 |

EC2 생성 이후 실제 인프라 비용이 발생한다.

예상 비용과 실제 청구 비용을 구분한다.

OpenAI API, 추가 네트워크 전송, 로그 및 백업 비용은
위 기본 비용에 포함되지 않는다.

14일 인프라 사용 기준 정리 목표일은 2026-12-15이다.

실제 서비스 개방 기간 및 데이터 보존 요구에 따라
운영 종료 일정을 확정한다.

## 24. Remaining Tasks

| Item | Status | Follow-up |
|---|---|---|
| Qdrant | NOT DEPLOYED | #282 |
| Neo4j | NOT DEPLOYED | #282 |
| Ollama BGE-M3 | NOT DEPLOYED | #282 |
| Private Content | NOT DEPLOYED | #283 |
| Staging Approval | NOT IMPLEMENTED | #283 / #284 |
| Django Service | NOT DEPLOYED | #284 |
| FastAPI Service | NOT DEPLOYED | #284 |
| SecureString Decryption | NOT TESTED | Backend Deployment |
| Elastic IP | NOT ALLOCATED | #285 |
| HTTPS | NOT CONFIGURED | #285 |
| Frontend Integration | NOT TESTED | #286 |
| CI/CD | NOT CONFIGURED | #287 |
| Peak Load | NOT TESTED | #288 |
| Reboot Recovery | NOT TESTED | #288 |

## 25. Security Checklist

- [x] CASE-001 전용 Security Group 생성
- [x] 외부 Inbound 차단
- [x] 암호화 EBS 생성
- [x] EC2 Instance Profile 연결
- [x] IMDSv2 필수 적용
- [x] SSM 실제 접속
- [x] SSH 리스너 비활성화
- [x] 애플리케이션 비root 사용자 생성
- [x] 배포 디렉터리 권한 분리
- [x] Nginx loopback 바인딩
- [x] Docker Runtime Test
- [x] Python Runtime Test
- [x] Swap 구성
- [x] AWS 최종 상태 검사
- [ ] HTTPS 및 팀원 접근 제한
- [ ] 비공개 콘텐츠 배포 검증
- [ ] AI/RAG 동시 실행 검증
- [ ] 재부팅 복구 검증

## 26. References

- Canonical Ubuntu AWS Images
  https://documentation.ubuntu.com/aws/aws-how-to/instances/find-ubuntu-images/

- AWS EC2 Instance Metadata
  https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-service.html

- AWS Systems Manager Session Manager
  https://docs.aws.amazon.com/systems-manager/latest/userguide/session-manager.html

- Docker Engine on Ubuntu
  https://docs.docker.com/engine/install/ubuntu/

- Astral uv Installation
  https://docs.astral.sh/uv/getting-started/installation/

- Astral uv Python Management
  https://docs.astral.sh/uv/guides/install-python/

- Nginx Documentation
  https://nginx.org/en/docs/

## 27. Conclusion

CASE-001 AWS Staging의 EC2 및 서버 기본 런타임
구축을 완료하였다.

Ubuntu, Docker, Python, uv, Nginx를 구성하고
비root 애플리케이션 실행 환경을 준비하였다.

SSM 기반 서버 관리, IMDSv2, EBS 암호화,
외부 Inbound 차단 및 디렉터리 권한을 검증하였다.

AWS EC2 상태 검사 및 SSM 접속이 정상이다.

아직 실제 백엔드 서비스 및 AI/RAG 런타임은
배포하지 않았으며 후속 하위 이슈에서 구성한다.
