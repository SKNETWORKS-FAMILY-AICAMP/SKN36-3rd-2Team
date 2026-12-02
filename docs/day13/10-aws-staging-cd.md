# CASE-001 dev → AWS staging CD

## Scope and observed state (2026-12-02)

Source reviewed: eec4a59169ae3129a51430bb3a1aae5e864f98f0,
tree 651d84473464e52607b2f59e09ae833f1e2f0390.
The locally supplied packages still pass the existing verifier (backend 277,
frontend 114 files). They are not silently relabeled as a new commit.
The prior deployment was reported as 632e049; this work has not independently
queried EC2. Local AWS STS returned NoCredentials. Infrastructure creation,
live deployment, rollback drill and authenticated public browser checks remain
unverified until the operator steps below run.

The repository is public. CD rebuilds the exact tested commit in its own job
and uploads directly to private S3; no release payload is published as a public
GitHub artifact. Existing package CI remains a prerequisite. E26 untracked
documentation, private content, local databases and secrets are not included.

## Execution and trust boundaries

- Only this repository's dev push or dev workflow_dispatch can enter CD.
  PRs run all tests and packaging without OIDC or AWS writes.
- All FastAPI, Django, frontend, deployment safety and package jobs must pass.
- Workflow and deployment concurrency do not cancel a running deployment.
  GitHub may coalesce pending runs; this is deployment of current dev, not a FIFO queue.
  The publisher rejects a stale dev SHA. The host also rejects run IDs older than
  the last successful run.
- OIDC trust matches only this repository's dev subject and sts.amazonaws.com.
  Both exact legacy and immutable-ID subject formats are accepted; no wildcard.
  This workflow intentionally has no GitHub environment, so its OIDC subject
  remains branch-bound. If adding an environment, review trust and branch rules
  together; never broaden the subject to repo:*.
- Region ap-southeast-2, instance i-070fe042805a5093c, SSM document
  case001-staging-deploy-v1 version 1, service and symlink paths are fixed.
  No workflow input accepts a host, command, bucket, role, ref or environment.
- AWS_ACCOUNT_ID is the only repository variable; bucket and role names derive
  from it. STS checks the resulting account.
- CD role: PutObject only under releases/* with AES256; SendCommand only to the
  fixed instance and document; GetCommandInvocation uses Resource "*" because
  that API does not support resource-scoped permissions. No shell document,
  GetObject, secret/parameter, IAM, EC2 mutation or S3 administration permissions.
- Instance role retains existing SSM/Parameter Store restrictions and gains only
  GetObject under releases/* and bootstrap/* in this bucket.
- S3 has all public access blocks, bucket owner enforcement, encryption,
  versioning, TLS-only access and seven-day transfer retention.
- SSM string parameters have anchored numeric/hex patterns and ENV_VAR
  interpolation. Old agents without ENV_VAR fail closed (unset variable).
- Trusted deployment tools are installed separately by the human bootstrap.
  Pipeline payloads cannot replace these tools. Tool updates require repeating
  the reviewed bootstrap; document changes require a new versioned document name
  and corresponding publisher/IAM update (the publisher pins version 1).

## One-time operator setup

Run from an authenticated AWS CloudShell in the CASE001.Staging project account.
Review the CloudFormation template before running. Existing EC2 role name and
instance profile must match; the script checks them. This creates the OIDC
provider if absent, deployment role, private bucket, read policy and custom SSM
document, then installs deployment tools under /opt/case001/cd. It does not
switch application releases, publish content, write approval files, change
Nginx/TLS/systemd or modify the databases.

From the reviewed branch checkout:

```bash
bash deploy/scripts/bootstrap_cd.sh
```

Requirements: Python 3, AWS CLI, zip support via Python in CloudShell; EC2 curl/bash,
flock, Python 3.13 and uv; SSM Agent supporting ENV_VAR (3.3.2746.0 or newer).
The recorded agent 3.3.4793.0 meets this version requirement but must be verified
on the actual instance. The documented current symlinks must already exist.
The bootstrap uses AWS-RunShellScript with the human session only. The CD role
cannot use it. If SCP denies OIDC/IAM/CloudFormation, stop and report the denied
operation; do not create access keys or bypass the project restrictions.
If the named role/bucket/SSM document already exists outside this stack, inspect
and import/reconcile it rather than deleting it.

The bootstrap checks EC2's AWS CLI separately from CloudShell. It reuses an
existing CLI (including a snap installation exposed in /usr/local/bin), or
uses the official AWS CLI system installer when missing. It checks the instance
role account before downloading tools. No access keys are configured. Retries
preserve the stack's original ExistingOIDC parameter to avoid deleting its own
OIDC provider. Polling includes installation time and prints remote errors.

Set the printed account ID in GitHub Settings → Secrets and variables →
Actions → Variables → AWS_ACCOUNT_ID. With authenticated GitHub CLI:

```bash
gh variable set AWS_ACCOUNT_ID --repo SKNETWORKS-FAMILY-AICAMP/SKN36-3rd-2Team --body ACCOUNT_ID_PRINTED_BY_BOOTSTRAP
```

Review and merge the CD PR into dev through the repository's existing approval
process. Do not fabricate operational or content approval. The merge triggers
full CI then CD. A retry after setup uses the same tested dev pipeline:

```bash
gh workflow run ci.yml --ref dev --repo SKNETWORKS-FAMILY-AICAMP/SKN36-3rd-2Team
```

Protect dev against direct/unreviewed changes, retain required checks/reviews,
and review workflow, deployment and application changes as privileged code.
GitHub repository/branch protection settings were not changed by this work.

## Deployment transaction

The host holds /run/lock/case001-deploy.lock across download, verification,
installation, activation and rollback. This is the same lock as both manual
deployers and bootstrap. Both manifests must match the expected SHA, commit
and tree; archives retain existing path, content, blob and size validation.
New directories include a unique run/attempt suffix, so reruns do not trust
partial installations. Existing migration inventories must be identical.
Dependencies are installed from lock files before services stop.

After preflight health, protected-file fingerprints and installation:
1. Stop FastAPI and Django.
2. Back up BOTH SQLite databases with the SQLite backup API; validate integrity,
   checkpoint the backup and persist it under root-only backup directories.
3. Atomically switch backend and frontend links.
4. Start services; check backend readiness, every frontend file over local HTTP,
   restricted routes, public TLS validity and unauthenticated Basic Auth denial.
5. Verify secret/approval file fingerprints did not change; record SUCCEEDED.

Failure during stop/backup/switch/start/check restores BOTH previous links,
restarts services and rechecks previous frontend index/backend/TLS.
A successful recovery is ROLLED_BACK and still fails the CI job.
A failed recovery is ROLLBACK_FAILED and blocks the next deployment.
SIGTERM/KeyboardInterrupt enter recovery; SIGKILL, power loss and hard SSM timeout
cannot be promised recoverable. An ACTIVATING journal left behind blocks retries
until an operator investigates.

No migration, content import, approval issuance, DB replacement, systemd edit,
Nginx reload, TLS or secret change is performed. A code rollback deliberately
does not restore databases automatically: schema changes are refused, and
restoring a snapshot would discard new game writes or approval changes.
Backups are recovery evidence; any DB restoration needs a separately reviewed
operator action. Old releases and backups are retained locally; disk exhaustion
fails deployment. Plan explicit retention after recovery validation.

## Status and recovery

GitHub summary records the SSM command ID, fixed instance and source SHA.
Raw SSM stdout/stderr are not copied into public Actions logs. Use the authorized
AWS session to inspect them. Local status is /var/lib/case001/deploy/status.json
with PREPARING, ACTIVATING, SUCCEEDED, PREPARATION_FAILED, ROLLED_BACK or
ROLLBACK_FAILED. A download/preflight/lock rejection appears as failed SSM before
a transaction journal is created.

```bash
aws ssm get-command-invocation --region ap-southeast-2 \
  --command-id COMMAND_ID_FROM_GITHUB_SUMMARY --instance-id i-070fe042805a5093c \
  --query '{Status:Status,ResponseCode:ResponseCode}'
```

If GitHub is cancelled or polling times out, remote status is UNKNOWN until
queried. Do not send another command or assume rollback. SSM command execution
has a 3300-second bound; the publisher polls for 3600 seconds. No automatic
CancelCommand is sent because it can interrupt rollback.

In an existing authorized SSM session:

```bash
sudo cat /var/lib/case001/deploy/status.json
sudo readlink -f /opt/case001/app/backend
sudo readlink -f /var/www/case001/current
sudo systemctl is-active case001-django case001-fastapi
curl --fail --silent http://127.0.0.1:8000/health/ready
curl --fail --silent http://127.0.0.1:18004/api/health/
```

For ACTIVATING/ROLLBACK_FAILED, acquire the deployment lock, inspect the recorded
previous paths and actual service state, and restore both known previous links
using the reviewed atomic switch functions. Recheck health before explicitly
clearing the unresolved status. Never clear it just to make CI green.
A private authenticated browser visit remains necessary to verify public
authenticated gameplay; the automated TLS check verifies the 401 boundary only.

## Validation

```bash
python3 -m unittest discover -s deploy/tests -v
bash -n deploy/scripts/bootstrap_cd.sh
```

Tests inject backup, stop, link, start, health, protected-file and rollback
failures, exercise SQLite WAL backup and migration refusal, reject PR/wrong-ref
publishing, verify SSM terminal/unknown handling, and check fixed IAM/SSM/S3
boundaries. These do not substitute for an AWS rollback drill.

References:
- [GitHub OIDC with AWS](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws)
- [SSM parameter interpolation](https://docs.aws.amazon.com/systems-manager/latest/userguide/documents-syntax-data-elements-parameters.html)
