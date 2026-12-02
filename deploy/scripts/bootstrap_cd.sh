#!/usr/bin/env bash
# Run in an authenticated CloudShell from a reviewed checkout. No application deploy.
set -euo pipefail
export AWS_DEFAULT_REGION=ap-southeast-2 AWS_PAGER=''
cd "$(dirname "$0")/../.."
account=$(aws sts get-caller-identity --query Account --output text)
[[ "$account" =~ ^[0-9]{12}$ ]]
temporary=$(mktemp -d)
trap 'rm -rf -- "$temporary"' EXIT
instance=i-070fe042805a5093c
aws ec2 describe-instances --instance-ids "$instance" --query 'Reservations[].Instances[].{State:State.Name,Profile:IamInstanceProfile.Arn}' --output table
profile=$(aws ec2 describe-instances --instance-ids "$instance" --query 'Reservations[0].Instances[0].IamInstanceProfile.Arn' --output text)
role=$(aws iam get-instance-profile --instance-profile-name "${profile##*/}" --query 'InstanceProfile.Roles[0].RoleName' --output text)
[[ "$role" == case001-staging-ec2-role ]] || { echo 'Unexpected instance role'; exit 1; }
existing=false
# Preserve ownership on retries: discovering our own provider must not change
# CreateOIDC to false and delete the provider managed by this stack.
if aws cloudformation describe-stacks --stack-name case001-staging-cd >"$temporary/stack.json" 2>"$temporary/stack.err"; then
  existing=$(python3 - "$temporary/stack.json" <<'PY'
import json,sys
parameters=json.load(open(sys.argv[1]))['Stacks'][0]['Parameters']
print(next(p['ParameterValue'] for p in parameters if p['ParameterKey']=='ExistingOIDC'))
PY
)
else
  if ! grep -q 'does not exist' "$temporary/stack.err"; then
    cat "$temporary/stack.err" >&2
    exit 1
  fi
  providers=$(aws iam list-open-id-connect-providers --query 'OpenIDConnectProviderList[].Arn' --output text)
  if [[ "$providers" == *":oidc-provider/token.actions.githubusercontent.com"* ]]; then existing=true; fi
fi
aws cloudformation deploy --template-file deploy/aws/staging-cd.json \
  --stack-name case001-staging-cd --capabilities CAPABILITY_NAMED_IAM \
  --parameter-overrides "ExistingOIDC=$existing" --no-fail-on-empty-changeset
bucket="case001-staging-cd-$account"
python3 - "$temporary/tools.zip" <<'PY'
from pathlib import Path
import sys, zipfile
names = ('deploy_staging.py', 'deploy_backend.py', 'deploy_frontend.py',
         'verify_release.py', 'package_backend.py', 'package_frontend.py')
with zipfile.ZipFile(sys.argv[1], 'w') as archive:
    for name in names:
        archive.write(Path('deploy/scripts') / name, name)
PY
digest=$(sha256sum "$temporary/tools.zip" | cut -d' ' -f1)
aws s3api put-object --bucket "$bucket" --key "bootstrap/$digest.zip" \
  --body "$temporary/tools.zip" --server-side-encryption AES256 >/dev/null
# Human bootstrap is separate from CD. The CD role cannot invoke this document.
python3 - "$temporary/parameters.json" "$bucket" "$digest" <<'PY'
import json,sys
path,bucket,digest=sys.argv[1:]
command = f'''set -eu
export PATH=/usr/local/bin:/usr/bin:/bin
umask 077
exec 9>/run/lock/case001-deploy.lock
flock -n 9
test -L /opt/case001/app/backend
test -L /var/www/case001/current
test -f /var/lib/case001/private/staging-approval.json
test -x /opt/case001/bin/python3.13
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
if ! command -v aws >/dev/null 2>&1; then
    if [ -x /snap/bin/aws ]; then
        test ! -e /usr/local/bin/aws
        ln -s /snap/bin/aws /usr/local/bin/aws
    else
        command -v curl >/dev/null
        command -v bash >/dev/null
        curl --fail --silent --show-error --location --retry 3 --max-time 120 https://awscli.amazonaws.com/v2/install.sh -o "$work/aws-install.sh"
        bash "$work/aws-install.sh" --system
    fi
fi
aws --version
test "$(aws sts get-caller-identity --region ap-southeast-2 --query Account --output text)" = "{bucket.rsplit('-', 1)[1]}"
aws s3api get-object --region ap-southeast-2 --bucket {bucket} --key bootstrap/{digest}.zip "$work/tools.zip" >/dev/null
echo '{digest}  '"$work/tools.zip" | sha256sum -c -
install -d -m 0755 -o root -g root /opt/case001/cd
/opt/case001/bin/python3.13 -m zipfile -e "$work/tools.zip" "$work/tools"
install -m 0644 -o root -g root "$work"/tools/*.py /opt/case001/cd/
echo 'BOOTSTRAP INSTALLED; APPLICATION NOT DEPLOYED'
'''
with open(path,'w') as f: json.dump({'commands':[command],'executionTimeout':['900']},f)
PY
command=$(aws ssm send-command --document-name AWS-RunShellScript --instance-ids "$instance" \
  --parameters "file://$temporary/parameters.json" --query Command.CommandId --output text)
echo "Bootstrap SSM command: $command"
for ((poll=0; poll<100; poll++)); do
  if aws ssm get-command-invocation --command-id "$command" --instance-id "$instance" >"$temporary/result.json" 2>"$temporary/result.err"; then
    status=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["Status"])' "$temporary/result.json")
    case "$status" in
      Success) break ;;
      Pending|InProgress|Delayed) ;;
      *) cat "$temporary/result.json"; exit 1 ;;
    esac
  elif ! grep -q InvocationDoesNotExist "$temporary/result.err"; then
    cat "$temporary/result.err" >&2
    exit 1
  fi
  sleep 10
done
[[ "${status:-Unknown}" == Success ]] || { echo 'Bootstrap status UNKNOWN; query the recorded command before retrying'; exit 1; }
aws ssm get-command-invocation --command-id "$command" --instance-id "$instance" --query '{Status:Status,Code:ResponseCode,Output:StandardOutputContent}'
echo "Set GitHub repository variable AWS_ACCOUNT_ID=$account; review bootstrap output before triggering dev CI."
