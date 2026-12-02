"""CI-only publisher. Fixed instance/document; no arbitrary remote command support."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import time

from verify_release import require, verify_release

REGION = 'ap-southeast-2'
INSTANCE = 'i-070fe042805a5093c'
DOCUMENT = 'case001-staging-deploy-v1'
REPOSITORY = 'SKNETWORKS-FAMILY-AICAMP/SKN36-3rd-2Team'


def aws(*args):
    result = subprocess.run(['aws', *args, '--region', REGION, '--output', 'json', '--no-cli-pager'],
                            capture_output=True, text=True, timeout=120)
    if result.returncode:
        # Never forward remote stdout/stderr (application output can contain private data).
        raise RuntimeError('AWS operation failed: ' + ' '.join(args[:2]))
    return json.loads(result.stdout) if result.stdout.strip() else {}


def wait_command(command, deadline_seconds=3600):
    deadline = time.monotonic() + deadline_seconds
    last = None
    while time.monotonic() < deadline:
        try:
            result = aws('ssm', 'get-command-invocation', '--command-id', command,
                         '--instance-id', INSTANCE)
        except RuntimeError:
            # Eventual consistency is bounded; permission failures cannot look successful.
            time.sleep(10)
            continue
        status = result['Status']
        if status != last:
            print('SSM STATUS:', status, flush=True)
            last = status
        if status == 'Success':
            require(result.get('ResponseCode') == 0, 'SSM response code mismatch')
            return
        if status not in ('Pending', 'InProgress', 'Delayed'):
            raise RuntimeError('REMOTE_FAILED: ' + status + '; inspect EC2 deployment status')
        time.sleep(10)
    raise RuntimeError('REMOTE_UNKNOWN: polling timed out; do not assume rollback or cancel remote command')


def main():
    require(os.environ['GITHUB_REPOSITORY'] == REPOSITORY, 'Wrong repository')
    require(os.environ['GITHUB_REF'] == 'refs/heads/dev', 'dev only')
    require(os.environ['GITHUB_EVENT_NAME'] in ('push', 'workflow_dispatch'), 'Untrusted trigger')
    commit = os.environ['GITHUB_SHA']
    require(re.fullmatch('[0-9a-f]{40}', commit), 'Invalid commit')
    # A queued older run must not replace a newer dev revision.
    latest = subprocess.check_output(['git', 'ls-remote', 'origin', 'refs/heads/dev'], text=True).split()[0]
    require(commit == latest, 'STALE: dev advanced; deploy the newer workflow run')
    account = os.environ['AWS_ACCOUNT_ID']
    require(re.fullmatch('[0-9]{12}', account), 'Set AWS_ACCOUNT_ID repository variable')
    require(aws('sts', 'get-caller-identity')['Account'] == account, 'Wrong AWS account')
    bucket = 'case001-staging-cd-' + account
    run, attempt = os.environ['GITHUB_RUN_ID'], os.environ['GITHUB_RUN_ATTEMPT']
    for value in (run, attempt):
        require(re.fullmatch('[1-9][0-9]{0,19}', value), 'Invalid workflow identity')
    root = Path(os.environ['RUNNER_TEMP']) / 'case001-cd'
    tree = subprocess.check_output(['git', 'rev-parse', 'HEAD^{tree}'], text=True).strip()
    parameters = {'commit': [commit], 'tree': [tree], 'runId': [run], 'attempt': [attempt]}
    objects = []
    for component in ('backend', 'frontend'):
        directory = root / component
        archive = directory / f'case001-staging-{component}.zip'
        manifest = directory / f'case001-staging-{component}.manifest.json'
        digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
        metadata, _ = verify_release(component, archive, manifest, digest, commit)
        require(metadata['source_tree'] == tree, 'Wrong source tree')
        parameters[component + 'Hash'] = [digest]
        objects.extend((archive, manifest))
    for path in objects:
        aws('s3api', 'put-object', '--bucket', bucket,
            '--key', f'releases/{commit}/{run}-{attempt}/{path.name}', '--body', str(path),
            '--server-side-encryption', 'AES256', '--checksum-algorithm', 'SHA256',
            '--if-none-match', '*')
    result = aws('ssm', 'send-command', '--document-name', DOCUMENT, '--document-version', '1',
                 '--instance-ids', INSTANCE, '--timeout-seconds', '120',
                 '--parameters', json.dumps(parameters))
    command = result['Command']['CommandId']
    print('SSM COMMAND ID:', command, flush=True)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8') as out:
        out.write(f'\nSSM command: `{command}`; instance: `{INSTANCE}`; commit: `{commit}`\n')
    wait_command(command)
    print('DEPLOYMENT VERIFIED: SSM transaction completed successfully')


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('CD FAILED:', exc, flush=True)
        raise SystemExit(1)
