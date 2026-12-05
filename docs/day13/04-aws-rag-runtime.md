# Day13 - AWS Database and AI/RAG Runtime

## 1. Document Information

| Item | Value |
|---|---|
| Project | 마지막 기록: 졸업하지 못한 밤 |
| Case ID | CASE-001 |
| Parent Issue | #278 |
| Issue | #282 |
| Date | 2026-12-01 |
| Environment | Staging |
| Status | Runtime Verified |
| Base Commit | 47c87ef |
| Branch | infra/282-aws-rag-runtime |

## 2. 목적

AWS EC2 환경에 기존 CASE-001의 데이터베이스 및
AI/RAG 실행 환경을 구축한다.

기존 Dense Search, BM25, Graph Search 및
RRF 기반 검색 아키텍처를 유지한다.

제한된 EC2 메모리 및 CPU 환경에서 데이터베이스와
임베딩 모델의 동시 실행 가능성을 검증한다.

실제 비공개 콘텐츠 적재는 #283에서 수행한다.

## 3. Infrastructure Environment

| Item | Value |
|---|---|
| Instance | case001-staging-api |
| Instance Type | m7i-flex.large |
| Region | ap-southeast-2 |
| CPU | 2 vCPU |
| CPU Model | Intel Xeon Platinum 8488C |
| Physical Memory | 8 GiB |
| OS Recognized Memory | 7.6 GiB |
| Swap | 4 GiB |
| Storage | Encrypted gp3 50 GiB |
| OS | Ubuntu 24.04.5 LTS |
| Docker | 29.10.1 |
| Docker Compose | v5.8.1 |
| Server Access | SSM Session Manager |

기존 #281에서 구축한 EC2를 그대로 사용하였다.

추가 EC2 생성 및 인스턴스 사양 변경은 수행하지 않았다.

## 4. Existing RAG Architecture

| Component | Responsibility |
|---|---|
| Qdrant | Dense Vector Search |
| Neo4j | Graph Search |
| Ollama | Local Embedding API |
| BGE-M3 | Text Embedding |
| BM25 | Lexical Search |
| RRF | Search Result Fusion |
| FastAPI | Game and Chat API |
| Multi-Agent | NPC, Deduction, Hint |
| MCP | Authorized Tool Routing |
| OpenAI | LLM Response Generation |

기존 프로젝트의 검색 및 Agent 구조는 변경하지 않았다.

BM25, RRF, 권한 기반 검색 및 MCP의 실제 통합 검증은
백엔드 서비스 배포 이후 수행한다.

## 5. Runtime Versions

| Component | Version |
|---|---|
| Qdrant | 1.16.0 |
| Neo4j | 5.26.32 Community |
| Ollama | 0.40.19 |
| Embedding Model | bge-m3:latest |
| Model ID | 790764642607 |
| Embedding Dimension | 1024 |
| Python | 3.13.18 |
| Neo4j Python Driver | 6.4.1 |
| Boto3 | 1.44.16 |

Ollama는 임베딩 전용으로 사용한다.

NPC 응답 생성을 위한 별도 로컬 LLM은 설치하지 않았다.

BGE-M3의 latest 태그는 변경될 수 있으므로
후속 재설치 시 모델 식별자를 확인해야 한다.

## 6. Staging Compose Configuration

| Item | Value |
|---|---|
| Local File | compose.staging.yaml |
| Server File | /etc/case001/compose.staging.yaml |
| Compose Project | case001-staging |
| File Size | 1192 bytes |
| Owner | root:root |
| Permission | 600 |

### File Integrity

SHA256:

    157fd479c9d4e0e6dae970959f43b4bc38e880295c65800d9b179aa12aa93418

로컬 파일과 EC2 파일의 SHA256 일치를 확인하였다.

기존 개발용 compose.yaml은 수정하지 않았다.

### Verification

| Check | Result |
|---|---|
| File Transfer | PASS |
| SHA256 Integrity | PASS |
| Server Compose Validation | PASS |
| Qdrant Image Pull | PASS |
| Neo4j Image Pull | PASS |

SSH 및 SCP를 사용하지 않고 SSM Session Manager를 통해
Compose 파일을 전송하였다.

## 7. Container Resource Configuration

| Setting | Qdrant | Neo4j |
|---|---|---|
| Memory Limit | 1024 MiB | 1536 MiB |
| Memory + Swap Limit | 1536 MiB | 2048 MiB |
| CPU Limit | 1 vCPU | 1 vCPU |
| Restart Policy | unless-stopped | unless-stopped |
| No New Privileges | true | true |
| Log Driver | json-file | json-file |
| Maximum Log Size | 10m | 10m |
| Maximum Log Files | 3 | 3 |

Docker의 memswap_limit은 메모리와 Swap을 합한 제한값이다.

### Neo4j JVM Configuration

| Setting | Value |
|---|---|
| Initial Heap | 512 MiB |
| Maximum Heap | 512 MiB |
| Page Cache | 256 MiB |
| Stop Grace Period | 60 seconds |

위 값은 Compose에 적용한 설정이다.

최대 부하에서의 적정성은 후속 통합 테스트에서 검증한다.

## 8. Neo4j Credential Management

| Item | Value |
|---|---|
| Parameter Name | /case001/staging/neo4j-password |
| Parameter Type | SecureString |
| Parameter Tier | Standard |
| Parameter Version | 1 |
| Password Format | 64-character random hexadecimal |
| Secret File | /etc/case001/neo4j-auth.txt |
| Container Secret | /run/secrets/neo4j_auth |
| Authentication | NEO4J_AUTH_FILE |

### SecureString Verification

| Check | Result |
|---|---|
| AWS Account Verification | PASS |
| SecureString Creation | PASS |
| Temporary JSON Removal | PASS |
| EC2 Instance Role Authentication | PASS |
| SecureString Decryption | PASS |
| Credential Format Validation | PASS |
| Local Secret File Creation | PASS |
| Password Console Exposure | None |

EC2에는 별도의 장기 AWS Access Key를 저장하지 않았다.

Boto3의 Instance Profile 인증을 이용하여
실제 SecureString 복호화를 검증하였다.

## 9. Neo4j Secret File Permission

### Final Permission

| Item | Value |
|---|---|
| File Owner UID | 0 |
| File Group GID | 7474 |
| File Mode | 640 |
| Parent Directory | /etc/case001 |
| Parent Directory Owner | root:root |
| Parent Directory Mode | 700 |
| Neo4j Runtime UID | 7474 |
| Neo4j Runtime GID | 7474 |
| Container Secret Mount | Read-only |

### Permission Verification

| Check | Result |
|---|---|
| Host Application User Direct Read Denied | PASS |
| Neo4j Credential Read | PASS |
| Valid Credential Authentication | PASS |
| Invalid Credential Rejection | PASS |
| Container Secret Mount RW=false | PASS |

Docker Secret의 파일 기반 mount는 호스트 파일 권한의
영향을 받으므로 실제 컨테이너 UID/GID를 반영하였다.

재구축 시 Neo4j 이미지의 UID/GID를 다시 확인한 후
인증 파일의 그룹 및 권한을 설정해야 한다.

호스트 파일 접근 제한과 AWS IAM 자격증명 접근 제한은
서로 다른 보안 경계이다.

동일 EC2의 신뢰되지 않은 로컬 프로세스에 대한
Instance Metadata 접근 제어는 별도 검토가 필요하다.

## 10. Qdrant Runtime

| Item | Value |
|---|---|
| Container | case001-staging-qdrant-1 |
| Image | qdrant/qdrant:v1.16.0 |
| HTTP Endpoint | http://127.0.0.1:6333 |
| Storage Volume | case001-staging_qdrant_data |
| Storage Mount | /qdrant/storage |

### API Verification

| Check | Result |
|---|---|
| Readiness API | PASS |
| Version API | PASS |
| Collection List API | PASS |
| Collection Creation | PASS |
| Point Upsert | PASS |
| Point Retrieval | PASS |
| Container Restart | PASS |
| Point Persistence | PASS |
| Temporary Collection Removal | PASS |
| Final Collection Count | 0 |

기존 클라이언트와의 호환성을 유지하기 위해
Qdrant API Key를 추가하지 않았다.

외부 포트 공개는 하지 않았으나 같은 서버 또는
연결된 Docker 네트워크 내부의 접근을 인증하지는 않는다.

## 11. Neo4j Runtime

| Item | Value |
|---|---|
| Container | case001-staging-neo4j-1 |
| Image | neo4j:5.26.32 |
| Edition | Community |
| HTTP Endpoint | http://127.0.0.1:7474 |
| Bolt Endpoint | bolt://127.0.0.1:7687 |
| Data Volume | case001-staging_neo4j_data |
| Log Volume | case001-staging_neo4j_logs |

### Connection Verification

| Check | Result |
|---|---|
| Bolt Connection | PASS |
| Authentication | PASS |
| Cypher Query | PASS |
| Version Verification | PASS |
| Invalid Credential Rejection | PASS |
| Test Node Creation | PASS |
| Container Restart | PASS |
| Node Persistence | PASS |
| Temporary Node Removal | PASS |
| Final Node Count | 0 |

## 12. Ollama Runtime

| Item | Value |
|---|---|
| Version | 0.40.19 |
| Service | ollama.service |
| Service User | ollama |
| Service Group | ollama |
| Service Status | active |
| Autostart | enabled |
| API Endpoint | http://127.0.0.1:11434 |

### Systemd Configuration

Configuration path:

    /etc/systemd/system/ollama.service.d/case001-staging.conf

~~~ini
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_NUM_PARALLEL=1"
Environment="OLLAMA_MAX_LOADED_MODELS=1"
Environment="OLLAMA_MAX_QUEUE=32"
Environment="OLLAMA_KEEP_ALIVE=5m"
Environment="OLLAMA_NO_CLOUD=1"
~~~

모델 적재 수 및 병렬 요청 수를 각각 1개로 제한하였다.

대기열 최대 크기는 32개로 설정하였다.

Ollama Cloud 비활성화 환경변수를 적용하였다.

## 13. Hardware and Compute Verification

| Item | Result |
|---|---|
| CPU Architecture | x86_64 |
| CPU Count | 2 |
| GPU Compute Device | Not detected |
| VGA Device | Amazon Virtual Display |
| CPU Model Buffer | 521.52 MiB |
| CPU Compute Buffer | 88.05 MiB |

ollama ps에서 CPU/GPU 혼합 비율이 표시되었다.

그러나 인스턴스 사양과 PCI 장치 및 실행 로그를
확인한 결과 실제 GPU 연산의 증거는 확인되지 않았다.

GPU 드라이버 설치 및 GPU 인스턴스 변경은 하지 않았다.

## 14. Embedding Model

| Item | Value |
|---|---|
| Model | bge-m3:latest |
| Model ID | 790764642607 |
| Reported Model Size | 1.2 GB |
| Runtime Context | 4096 |
| Vector Dimension | 1024 |
| Vector Norm | Approximately 1.0 |

기존 CASE-001 임베딩 벡터 차원과 동일하다.

## 15. Embedding Benchmark

### Sequential Requests

| Test | Tokens | Dimension | Latency | Result |
|---|---:|---:|---:|---|
| Cold Start | 12 | 1024 | 2.453s | PASS |
| Warm Request 1 | 14 | 1024 | 0.178s | PASS |
| Warm Request 2 | 13 | 1024 | 0.175s | PASS |

| Metric | Value |
|---|---|
| Successful Requests | 3/3 |
| Cold Latency | 2.453s |
| Cold Model Load | 2.289s |
| Warm Average Latency | 0.1765s |
| Warm Minimum Latency | 0.175s |
| Warm Maximum Latency | 0.178s |

짧은 한국어 입력을 대상으로 측정하였다.

Warm Latency는 초기 운영 목표인 3초 이내를 충족하였다.

## 16. Concurrent Runtime Benchmark

| Request | Tokens | Dimension | Latency | Result |
|---|---:|---:|---:|---|
| Request 1 | 15 | 1024 | 0.198s | PASS |
| Request 2 | 18 | 1024 | 4.510s | PASS |
| Request 3 | 530 | 1024 | 4.310s | PASS |

| Metric | Result |
|---|---|
| Submitted Requests | 3 |
| Successful Requests | 3 |
| Total Time | 4.514s |
| Qdrant Health During Test | PASS |
| Neo4j Query During Test | PASS |
| Ollama Restart Count | 0 |

동시에 3개 임베딩 요청을 제출하였다.

Ollama 병렬 처리 제한은 1로 유지하였다.

장문 요청과 함께 제출한 짧은 요청에서도
대기열에 의한 응답 지연이 관찰되었다.

단일 요청 성능과 동시 요청 성능은 구분하여 평가한다.

## 17. Ollama Memory Limits

실측 메모리 Peak를 기준으로 다음 제한을 적용하였다.

| Setting | Value | Bytes |
|---|---|---:|
| MemoryHigh | 3 GiB | 3221225472 |
| MemoryMax | 3.5 GiB | 3758096384 |
| MemorySwapMax | 512 MiB | 536870912 |

### Reproduction Command

    sudo systemctl set-property ollama.service MemoryHigh=3G MemoryMax=3584M MemorySwapMax=512M

### Post-Configuration Verification

| Check | Result |
|---|---|
| MemoryHigh | PASS |
| MemoryMax | PASS |
| MemorySwapMax | PASS |
| Embedding Dimension | 1024 |
| Embedding Duration | 0.174974286s |
| Ollama Restart Count | 0 |

최대 길이 입력 및 실제 다중 사용자 환경에서의
안정성은 후속 테스트에서 검증한다.

## 18. Server Resource Measurements

### Stage-by-Stage System Memory

| Stage | Used RAM | Available RAM |
|---|---:|---:|
| Initial Runtime | 595 MiB | 7.0 GiB |
| Before Database Deployment | 608 MiB | 7.0 GiB |
| Qdrant Running | 699 MiB | 6.9 GiB |
| Neo4j Running | 1.5 GiB | 6.1 GiB |
| Ollama Without Model | 1.5 GiB | 6.1 GiB |
| BGE-M3 Loaded | 2.6 GiB | 4.9 GiB |
| Final Pre-Persistence Check | 2.7 GiB | 4.9 GiB |

### Final Pre-Persistence Service Measurements

| Service | Memory Usage | Limit |
|---|---:|---:|
| Qdrant | 14.4 MiB | 1 GiB |
| Neo4j | 779.6 MiB | 1.5 GiB |
| Ollama | 2256908288 bytes | 3.5 GiB |
| Ollama Peak | 2286043136 bytes | 3.5 GiB |

### System Resources

| Resource | Total | Used | Available |
|---|---:|---:|---:|
| RAM | 7.6 GiB | 2.7 GiB | 4.9 GiB |
| Swap | 4 GiB | 72 KiB | Approximately 4 GiB |
| Root Filesystem | 48 GiB | 13 GiB | 35 GiB |

### Load Average

| Interval | Value |
|---|---:|
| 1 Minute | 0.01 |
| 5 Minutes | 0.08 |
| 15 Minutes | 0.07 |

서비스별 메모리 측정 방식이 다르므로
시스템 RAM 사용량과 단순 합산하지 않는다.

실제 콘텐츠 적재 이전 측정값이며
전체 애플리케이션의 최대 부하 측정값은 아니다.

## 19. Network Security

| Service | Listening Address |
|---|---|
| Nginx | 127.0.0.1:80 |
| Qdrant | 127.0.0.1:6333 |
| Neo4j HTTP | 127.0.0.1:7474 |
| Neo4j Bolt | 127.0.0.1:7687 |
| Ollama | 127.0.0.1:11434 |
| Llama Runner | 127.0.0.1:33329 at inspection |
| SSH | Disabled |

모든 애플리케이션 호스트 리스너는 loopback으로 제한하였다.

Llama Runner 포트는 실행 시 변경될 수 있는 내부 포트이다.

기존 Security Group의 외부 Inbound 차단 정책은 유지하였다.

이번 이슈에서 Security Group에 신규 규칙을 추가하지 않았다.

## 20. Docker Volume Configuration

| Volume | Mount |
|---|---|
| case001-staging_qdrant_data | /qdrant/storage |
| case001-staging_neo4j_data | /data |
| case001-staging_neo4j_logs | /logs |

Named Volume을 사용하여 데이터베이스 데이터를
컨테이너 실행 수명과 분리하였다.

실제 컨테이너 재시작 후 데이터 보존을 확인하였다.

## 21. Data Persistence Test

### Procedure

1. 기존 Qdrant Collection 및 Neo4j Node가 없는지 확인
2. 고유 ID를 가진 임시 테스트 데이터 생성
3. 저장한 데이터 재조회
4. Qdrant 컨테이너 재시작
5. Qdrant 데이터 보존 확인
6. Neo4j 컨테이너 재시작
7. Neo4j 데이터 보존 확인
8. 임시 테스트 데이터 삭제
9. 최종 데이터 개수 확인

### Actual Results

| Test | Result |
|---|---|
| Initial Empty State | PASS |
| Test Data Creation | PASS |
| Pre-Restart Data Check | PASS |
| Qdrant Restart | PASS |
| Qdrant Readiness | PASS |
| Qdrant Persistence | PASS |
| Neo4j Restart | PASS |
| Neo4j Readiness | PASS |
| Neo4j Persistence | PASS |
| Test Data Cleanup | PASS |
| Final Qdrant Collections | 0 |
| Final Neo4j Nodes | 0 |

실제 게임 데이터는 사용하지 않았다.

테스트 데이터만 생성하고 삭제하였다.

EC2 전체 재부팅 또는 EBS 장애 복구 테스트는 아니다.

## 22. Post-Restart Verification

| Component | Status |
|---|---|
| Qdrant Container | Up |
| Neo4j Container | Up |
| Ollama | active |
| Nginx | active |
| Docker | active |

### Post-Restart Resource Measurements

| Service | CPU | Memory |
|---|---:|---:|
| Qdrant | 0.01% | 15.52 MiB |
| Neo4j | 0.89% | 778.8 MiB |

데이터베이스 재시작 이후에도 정상 실행을 확인하였다.

## 23. Troubleshooting

### 23.1 SecureString JSON Parsing Failure

Symptom:

    Invalid JSON received

Cause:

AWS CLI의 file:///dev/stdin JSON 전달 방식에서
입력 파싱 오류가 발생하였다.

Resolution:

- /dev/shm 기반 임시 JSON 파일 사용
- 파일 권한 600 적용
- AWS CLI file:// 방식으로 전달
- finally에서 임시 파일 삭제

Result:

SecureString Version 1 등록 성공.

### 23.2 Compose Transfer Failure

Symptom:

    No such file or directory

Cause:

로컬 Compose 파일의 EC2 전송이 완료되지 않았다.

Resolution:

- PowerShell에서 Base64 전송 명령 생성
- SSM Session Manager에서 파일 생성
- SHA256 비교
- 서버 Compose 설정 검증

Result:

로컬 및 서버 SHA256 일치.

### 23.3 Neo4j Secret Permission Failure

Symptom:

    The secret file does not exist or is not readable.

Observed State:

| Item | Result |
|---|---|
| Exit Code | 1 |
| Restart Count | 11 |
| OOMKilled | false |
| Original Permission | 600 root:root |

Cause:

Neo4j 컨테이너 실행 사용자가
root 전용 인증 파일을 읽지 못하였다.

Resolution:

- 실제 이미지 UID/GID 7474 확인
- 파일 소유자를 root:7474로 조정
- 파일 권한을 640으로 조정
- 상위 디렉터리 권한 700 유지
- Neo4j 컨테이너 재생성

Result:

- 실제 Bolt 인증 성공
- 잘못된 인증정보 거부 확인
- Secret Mount read-only 확인

비밀번호 재생성 및 데이터 볼륨 삭제는 수행하지 않았다.

### 23.4 Neo4j Initial HTTP Connection Reset

Symptom:

    Connection reset by peer

Neo4j 초기화 중 HTTP 요청에서 발생하였다.

이후 실제 Bolt 연결 및 Cypher Query 검증을 통과하였다.

초기 HTTP 오류 이후 별도 설정 변경은 하지 않았다.

### 23.5 Ollama CPU/GPU Display

ollama ps에서 CPU/GPU 혼합 사용률이 표시되었다.

실제 PCI 장치와 CPU 실행 로그를 확인하였다.

GPU 가속이 검증된 것으로 해석하지 않는다.

## 24. Operational Commands

### Container Status

    sudo docker compose -f /etc/case001/compose.staging.yaml ps

### Qdrant Health

    curl -fsS http://127.0.0.1:6333/readyz

### Ollama Version

    curl -fsS http://127.0.0.1:11434/api/version

### Model Status

    ollama list
    ollama ps

### Resource Monitoring

    sudo docker stats --no-stream
    sudo systemctl show ollama -p MemoryCurrent,MemoryPeak,NRestarts
    free -h
    swapon --show
    df -h /

### Security Inspection

    sudo ss -lntp
    sudo stat -c '%a %u:%g %n' /etc/case001/neo4j-auth.txt

인증 파일의 실제 내용을 로그에 출력하지 않는다.

## 25. Remaining Tasks and Limitations

| Item | Status | Issue |
|---|---|---|
| Private Content Deployment | Pending | #283 |
| Actual Qdrant Data Ingestion | Pending | #283 |
| Actual Neo4j Graph Ingestion | Pending | #283 |
| Staging Approval Configuration | Pending | #283 / #284 |
| Django Deployment | Pending | #284 |
| FastAPI Deployment | Pending | #284 |
| Multi-Agent / MCP Integration | Pending | #284 |
| BM25 / RRF Integration | Pending | #284 |
| HTTPS and External Access | Pending | #285 |
| Frontend Integration | Pending | #286 |
| CI/CD | Pending | #287 |
| Full Game E2E | Not Tested | #288 |
| Peak User Load | Not Tested | #288 |
| EC2 Reboot Recovery | Not Tested | #288 |
| EBS Disaster Recovery | Not Tested | Separate Review |

현재 EC2 사양은 유지한다.

4.9 GiB의 가용 RAM은 데이터베이스가 비어 있고
BGE-M3가 적재된 상태에서의 측정값이다.

실제 데이터 및 애플리케이션 배포 후 재측정한다.

## 26. Completion Checklist

- [x] Branch creation and dev synchronization
- [x] Existing Compose and RAG contract inspection
- [x] Staging Compose configuration
- [x] Container memory and CPU limits
- [x] SecureString creation
- [x] EC2 Instance Profile decryption
- [x] Neo4j credential permissions
- [x] Compose file integrity verification
- [x] Qdrant runtime deployment
- [x] Neo4j runtime deployment
- [x] Ollama runtime deployment
- [x] BGE-M3 model installation
- [x] 1024-dimensional embedding verification
- [x] Sequential embedding benchmark
- [x] Concurrent embedding benchmark
- [x] Ollama memory limit configuration
- [x] Loopback port verification
- [x] Secret read-only mount verification
- [x] Qdrant persistence verification
- [x] Neo4j persistence verification
- [x] Temporary test data cleanup
- [x] Post-restart runtime verification
- [ ] Actual CASE-001 data ingestion
- [ ] Full application integration
- [ ] EC2 reboot recovery

## 27. References

- Qdrant Documentation
  https://qdrant.tech/documentation/

- Neo4j Docker Operations Manual
  https://neo4j.com/docs/operations-manual/current/docker/

- Docker Compose Service Configuration
  https://docs.docker.com/reference/compose-file/services/

- Docker Compose Secrets
  https://docs.docker.com/compose/how-tos/use-secrets/

- Ollama Documentation
  https://docs.ollama.com/

- Ollama BGE-M3 Model
  https://ollama.com/library/bge-m3

- AWS SecureString Parameters
  https://docs.aws.amazon.com/systems-manager/latest/userguide/secure-string-parameter-kms-encryption.html

- Systemd Resource Control
  https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html

## 28. Conclusion

CASE-001 AWS Staging의 데이터베이스 및 AI/RAG
기본 런타임 구축을 완료하였다.

Qdrant, Neo4j, Ollama BGE-M3의 개별 실행 및
동시 요청 검증을 통과하였다.

실제 SecureString 복호화 및 인증정보 접근 권한을
검증하고 Neo4j 인증 파일 초기화 오류를 해결하였다.

Qdrant 및 Neo4j 컨테이너 재시작 이후 데이터 보존과
임시 테스트 데이터 삭제를 확인하였다.

현재 실제 CASE-001 콘텐츠는 적재하지 않은 상태이다.

다음 단계에서 비공개 콘텐츠 및 승인 데이터를 배포한다.
