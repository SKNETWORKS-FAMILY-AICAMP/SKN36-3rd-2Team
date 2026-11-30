# Day13 - AWS IAM and Security Configuration

## 1. Document Information

| Item | Value |
|---|---|
| Project | 마지막 기록: 졸업하지 못한 밤 |
| Case ID | CASE-001 |
| Parent Issue | #278 |
| Issue | #280 |
| Date | 2026-12-01 |
| Environment | Staging |
| Base Commit | 292ef44 |
| Previous PR | #289 |
| Status | IAM Configuration Verified |

## 2. 목적

AWS Staging 환경의 Human 인증과 EC2 서비스 권한을 분리한다.

장기 Access Key 없이 AWS 임시 자격 증명을 사용하며
Systems Manager 기반 서버 관리 환경을 구축한다.

EC2 서비스 역할에는 운영에 필요한 권한만 부여한다.

## 3. AWS Project Environment

| Item | Value |
|---|---|
| Project | CASE001.Staging |
| AWS Plan | Free Plan |
| Region | ap-southeast-2 |
| Human Authentication | AWS Builder ID |
| Session Role | AccountFullAccessRole |
| Credential Type | STS Temporary Credentials |
| Management Interface | AWS CloudShell |

기존 일반 AWS 계정과 분리된 프로젝트 계정을 사용한다.

별도의 IAM Human 사용자를 생성하지 않았다.

기존 AWS 관리형 Role은 수정하거나 삭제하지 않았다.

고급 기능 활성화 및 Paid Plan 전환을 수행하지 않았다.

## 4. Authentication Architecture

~~~mermaid
flowchart TD
    HUMAN[AWS Builder ID]
    STS[STS Temporary Credentials]
    ROLE[AccountFullAccessRole]
    SHELL[AWS CloudShell]
    SSM[AWS Systems Manager]
    EC2[CASE-001 Staging EC2]
    PROFILE[EC2 Instance Profile]
    SERVICE[EC2 Service Role]
    CORE[AmazonSSMManagedInstanceCore]
    GUARD[Parameter Store Guard]
    PARAM[CASE-001 Staging Parameters]

    HUMAN --> STS
    STS --> ROLE
    ROLE --> SHELL
    SHELL --> SSM
    SSM --> EC2
    EC2 --> PROFILE
    PROFILE --> SERVICE
    SERVICE --> CORE
    SERVICE --> GUARD
    GUARD --> PARAM
~~~

Human 인증은 기존 AWS 프로젝트 세션을 활용한다.

EC2 서비스 인증은 Instance Profile을 통해 수행한다.

SSM 실제 접속 및 EC2 실행은 후속 이슈에서 검증한다.

## 5. EC2 Service Role

| Item | Value |
|---|---|
| Role Name | case001-staging-ec2-role |
| Path | / |
| Trusted Entity | AWS Service |
| Trusted Service | ec2.amazonaws.com |
| Assume Action | sts:AssumeRole |
| Creation | PASS |
| Verification | PASS |

### Resource Tags

| Key | Value |
|---|---|
| Project | CASE-001 |
| Environment | staging |
| ManagedBy | backend |

### Trust Policy

~~~json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Effect": "Allow",
            "Principal": {
                "Service": "ec2.amazonaws.com"
            },
            "Action": "sts:AssumeRole"
        }
    ]
}
~~~

EC2 서비스만 해당 역할을 Assume하도록 구성하였다.

## 6. SSM Managed Policy

| Item | Value |
|---|---|
| Policy | AmazonSSMManagedInstanceCore |
| Policy Type | AWS Managed |
| Attachment | PASS |

Policy ARN:

    arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore

Systems Manager 연결에 필요한 기본 관리 정책을 사용한다.

AdministratorAccess 및 불필요한 추가 관리형 정책은
연결하지 않았다.

## 7. Instance Profile

| Item | Value |
|---|---|
| Profile Name | case001-staging-ec2-role |
| Attached Role | case001-staging-ec2-role |
| Creation | PASS |
| Role Association | PASS |
| Tags | PASS |

EC2 생성 단계에서 위 Instance Profile을 연결한다.

인스턴스에 장기 Access Key를 저장하지 않는다.

## 8. Parameter Store Security

AmazonSSMManagedInstanceCore에는 GetParameter 및
GetParameters의 광범위한 조회 권한이 포함되어 있다.

별도의 제한적 Allow 정책만 추가하는 경우
기존 관리형 정책의 권한을 제한할 수 없다.

따라서 명시적 Deny 기반 Inline Policy를 적용하였다.

| Item | Value |
|---|---|
| Policy Name | case001-staging-parameter-guard |
| Policy Type | Inline Policy |
| Target Role | case001-staging-ec2-role |
| Allowed Parameter Path | /case001/staging/* |
| External Parameter Read | Explicit Deny |
| Recursive Parameter Read | Explicit Deny |
| Historical Parameter Read | Explicit Deny |

### Policy Document Template

아래 정책은 실제 적용 정책에서 계정 ID만
AWS_ACCOUNT_ID로 치환한 문서용 템플릿이다.

~~~json
{
    "Version": "2012-10-17",
    "Statement": [
        {
            "Sid": "DenyParameterReadOutsideCase001",
            "Effect": "Deny",
            "Action": [
                "ssm:GetParameter",
                "ssm:GetParameters"
            ],
            "NotResource": "arn:aws:ssm:ap-southeast-2:AWS_ACCOUNT_ID:parameter/case001/staging/*"
        },
        {
            "Sid": "DenyRecursiveAndHistoricalRead",
            "Effect": "Deny",
            "Action": [
                "ssm:GetParametersByPath",
                "ssm:GetParameterHistory"
            ],
            "Resource": "*"
        }
    ]
}
~~~

기존 SSM 관리형 정책은 유지한다.

## 9. Secret Management Plan

| Parameter Path | Purpose |
|---|---|
| /case001/staging/openai-api-key | OpenAI Authentication |
| /case001/staging/neo4j-password | Neo4j Authentication |
| /case001/staging/django-secret-key | Django Security |
| /case001/staging/django-content-service-token | Internal API Authentication |
| /case001/staging/session-secret | Game Session Security |

위 경로는 예정된 비밀정보 저장 구조이다.

실제 파라미터는 아직 생성하지 않았다.

SecureString 사용을 우선 검토하며,
KMS 및 실제 복호화 권한은 별도로 검증한다.

애플리케이션은 개별 파라미터 이름을 지정하여 조회한다.

비밀정보를 GitHub, 로그, 프론트엔드 또는
공개 정적 파일에 저장하지 않는다.

## 10. Parameter Store Policy Simulation

| Action | Internal Path | External Path |
|---|---|---|
| ssm:GetParameter | allowed | explicitDeny |
| ssm:GetParameters | allowed | explicitDeny |
| ssm:GetParametersByPath | explicitDeny | explicitDeny |
| ssm:GetParameterHistory | explicitDeny | explicitDeny |
| ssm:PutParameter | implicitDeny | implicitDeny |
| ssm:DeleteParameter | implicitDeny | implicitDeny |

Result: 12/12 PASS

검증 대상 내부 경로:

    /case001/staging/openai-api-key

검증 대상 외부 경로:

    /other-project/secret

실제 비밀정보 또는 파라미터를 생성하지 않고
IAM Policy Simulator를 사용하였다.

## 11. IAM Simulation Troubleshooting

초기 권한 시뮬레이션에서 내부 경로 조회까지
explicitDeny로 표시되는 문제가 발생하였다.

후속 진단에서 다음 정보를 확인하였다.

| Item | Result |
|---|---|
| AllowedByOrganizations | true |
| Permissions Boundary Detail | null |
| Missing Context | none |
| Managed Policy | Matched |
| Inline Guard Policy | Matched |

리소스별 평가 결과 대신 최상위 종합 평가 결과를
조회한 것이 확인된 진단 문제였다.

최종 검증에서는 ResourceSpecificResults 필드를 조회하고
aws:RequestedRegion Context를 명시하였다.

내부 리소스 allowed 및 외부 리소스 explicitDeny를
정상적으로 확인하였다.

초기 단일 리소스 출력의 거부 원인은 별도로 확정하지 않았다.

최종 정책의 수정 또는 보안 정책 완화는 수행하지 않았다.

## 12. SSM Essential Permission Verification

| Action | Decision |
|---|---|
| ssm:UpdateInstanceInformation | allowed |
| ssmmessages:CreateControlChannel | allowed |
| ssmmessages:CreateDataChannel | allowed |
| ssmmessages:OpenControlChannel | allowed |
| ssmmessages:OpenDataChannel | allowed |

Result: 5/5 PASS

실제 SSM Agent 실행 및 Session Manager 연결은
EC2 생성 이후 검증한다.

## 13. Privilege Escalation Verification

| Action | Decision |
|---|---|
| iam:CreateRole | implicitDeny |
| iam:AttachRolePolicy | implicitDeny |
| iam:PutRolePolicy | implicitDeny |
| iam:CreateAccessKey | implicitDeny |
| ec2:RunInstances | implicitDeny |
| ec2:TerminateInstances | implicitDeny |

Result: 6/6 PASS

EC2 서비스 역할에서 위 IAM 및 EC2 관리 작업에 대한
허용 권한이 존재하지 않음을 확인하였다.

implicitDeny는 명시적 Deny와 구분한다.
향후 정책 추가 시 권한을 재검증해야 한다.

## 14. Final IAM Policy Inventory

| Policy Type | Policy Name |
|---|---|
| AWS Managed | AmazonSSMManagedInstanceCore |
| Inline | case001-staging-parameter-guard |

관리형 정책 1개 및 Inline Policy 1개를 확인하였다.

## 15. GitHub OIDC Preliminary Review

| Item | Result |
|---|---|
| OIDC Provider Query | PASS |
| Existing OIDC Providers | 0 |
| OIDC Creation Permission | NOT VERIFIED |
| GitHub Deployment Role | NOT CREATED |
| Long-term Access Key | NOT CREATED |

OIDC Provider 조회는 정상적으로 수행되었다.

프로젝트 SCP 제한에 따른 OIDC Provider 생성 가능 여부는
#287에서 최종 검증한다.

### Candidate Deployment Strategy

| Phase | Execution |
|---|---|
| CI | GitHub Actions |
| Test | GitHub Actions |
| Build | GitHub Actions |
| Deployment Authentication | OIDC if supported |
| Alternative CD | CloudShell + SSM |
| Health Check | Deployment Script |
| Rollback | Deployment Script |

OIDC가 지원되지 않는 경우 승인된 Human 세션에서
SSM 배포 스크립트를 실행하는 방식을 사용한다.

장기 Access Key를 통한 정책 제한 우회를 수행하지 않는다.

## 16. AWS Budget

| Item | Value |
|---|---|
| Budget Name | case001-staging-monthly-budget |
| Budget Type | COST |
| Period | MONTHLY |
| Limit | USD 60 |
| IncludeCredit | false |
| Notification Type | ACTUAL |
| Comparison Operator | GREATER_THAN |
| Creation | PASS |

### Notification Thresholds

| Threshold | Amount |
|---|---:|
| 50 percent | USD 30 |
| 80 percent | USD 48 |
| 100 percent | USD 60 |

생성 요청에서 ThresholdType을 PERCENTAGE로 지정하였다.

조회 응답에는 ThresholdType이 생략되었으나
세 가지 알림 임계값 등록을 확인하였다.

이메일 주소는 문서에 기록하지 않는다.

실제 이메일 알림 수신은 아직 검증하지 않았다.

## 17. Cost Management

| Item | USD |
|---|---:|
| Previously Verified Credits | 115.13 |
| Estimated 14-day Infrastructure | 44.14 |
| Monthly Budget | 60.00 |
| Budget Contingency | 15.86 |

Budget은 비용 알림 기준이며 강제 지출 상한이 아니다.

월간 Budget은 월 경계에서 초기화되므로
14일 운영 기간의 누적 비용과 구분하여 확인한다.

비용 및 크레딧 사용량에는 반영 지연이 발생할 수 있다.

OpenAI API 비용은 AWS Budget과 별도로 관리한다.

## 18. Final Verification Summary

| Category | Passed | Total |
|---|---:|---:|
| Parameter Store Policy | 12 | 12 |
| SSM Essential Permissions | 5 | 5 |
| Privilege Escalation Checks | 6 | 6 |
| Total | 23 | 23 |

| Configuration | Status |
|---|---|
| AWS Project Authentication | PASS |
| EC2 Role Creation | PASS |
| EC2 Trust Policy | PASS |
| SSM Policy Attachment | PASS |
| Instance Profile Creation | PASS |
| Role Association | PASS |
| Parameter Guard | PASS |
| Policy Inventory | PASS |
| Budget Configuration | PASS |

검증 결과는 IAM Policy Simulator 및 AWS 조회 API 기준이다.

## 19. Remaining Verification

| Item | Status | Follow-up |
|---|---|---|
| EC2 Creation | NOT STARTED | #281 |
| EC2 Instance Profile Attachment | NOT TESTED | #281 |
| IMDSv2 Configuration | NOT CONFIGURED | #281 |
| SSM Agent Online | NOT TESTED | #281 |
| Session Manager Connection | NOT TESTED | #281 |
| SecureString Creation | NOT TESTED | Backend Deployment |
| KMS Decryption | NOT TESTED | Backend Deployment |
| Actual Secret Access | NOT TESTED | Backend Deployment |
| OIDC Creation Support | NOT VERIFIED | #287 |
| Budget Email Delivery | NOT VERIFIED | Operations |

IAM 정책 시뮬레이션 성공과 실제 서비스 접근 성공은
구분하여 관리한다.

## 20. Security Checklist

- [x] AWS 프로젝트 계정 검증
- [x] Human 및 EC2 서비스 인증 분리
- [x] 장기 Access Key 미사용
- [x] EC2 전용 Trust Policy
- [x] SSM 관리 정책 연결
- [x] Instance Profile 생성 및 Role 연결
- [x] 프로젝트 외부 Parameter 조회 차단
- [x] Parameter 재귀 및 이력 조회 차단
- [x] Parameter 생성 및 삭제 권한 미부여
- [x] 관리자 권한 차단 시뮬레이션
- [x] AWS Budget 구성
- [ ] 실제 SSM 접속 검증
- [ ] 실제 SecureString 복호화 검증
- [ ] 실제 IAM Role 기반 API 호출 검증

## 21. References

- AWS Systems Manager Instance Permissions
  https://docs.aws.amazon.com/systems-manager/latest/userguide/setup-instance-permissions.html

- AmazonSSMManagedInstanceCore
  https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AmazonSSMManagedInstanceCore.html

- Parameter Store Access Control
  https://docs.aws.amazon.com/systems-manager/latest/userguide/ps-restrict-parameter-access.html

- IAM Policy Simulator
  https://docs.aws.amazon.com/IAM/latest/UserGuide/access_policies_testing-policies.html

- IAM EvaluationResult
  https://docs.aws.amazon.com/IAM/latest/APIReference/API_EvaluationResult.html

- AWS Budgets
  https://docs.aws.amazon.com/cost-management/latest/userguide/budgets-managing-costs.html

## 22. Conclusion

CASE-001 AWS Staging 환경의 IAM 기본 구성을 완료하였다.

EC2 전용 역할 및 Instance Profile을 구성하고
Systems Manager 필수 권한을 연결하였다.

Parameter Store 접근 범위를 제한하고
총 23개 권한 평가 결과를 검증하였다.

월간 USD 60 비용 모니터링 Budget을 구성하였다.

본 이슈에서는 EC2, EBS, Elastic IP를 생성하지 않았다.

실제 서버 인증 및 런타임 접근 검증은
후속 배포 이슈에서 수행한다.
