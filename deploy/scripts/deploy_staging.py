"""One locked transaction for both releases; installed by an operator, never by CD."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import signal
import sqlite3
import stat
import tempfile
import uuid
import urllib.error
import urllib.request

import deploy_backend as backend
import deploy_frontend as frontend
from verify_release import require, verify_release

STATE = Path('/var/lib/case001/deploy')
DATABASES = (Path('/var/lib/case001/django/content.sqlite3'),
             Path('/var/lib/case001/game/game.sqlite3'))
PROTECTED = (Path('/etc/case001/django.env'), Path('/etc/case001/fastapi.env'),
             Path('/var/lib/case001/private/staging-approval.json'),
             Path('/etc/nginx/auth/case001-staging.htpasswd'))


def fingerprint():
    result = {}
    for path in PROTECTED:
        info = path.lstat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0
                and not info.st_mode & 0o022, 'Unsafe protected file')
        result[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def check_https():
    # Normal CA verification stays enabled. Never send credentials to public logs.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), frontend.NoRedirect())
    try:
        opener.open('https://13.236.34.151/', timeout=15)
    except urllib.error.HTTPError as exc:
        require(exc.code == 401 and 'Basic' in exc.headers.get('WWW-Authenticate', ''),
                'HTTPS access control changed')
        return
    raise RuntimeError('HTTPS must require authentication')


def backup_databases(directory):
    directory.mkdir(mode=0o700)
    for index, path in enumerate(DATABASES):
        require(path.is_file() and not path.is_symlink(), 'Database missing or unsafe')
        destination = directory / f'{index}-{path.name}'
        with closing(sqlite3.connect(path.as_uri() + '?mode=ro', uri=True, timeout=30)) as source:
            with closing(sqlite3.connect(destination)) as target:
                source.backup(target)
                require(target.execute('PRAGMA integrity_check').fetchall() == [('ok',)],
                        'Database backup integrity failed')
                target.execute('PRAGMA wal_checkpoint(TRUNCATE)')
                target.execute('PRAGMA journal_mode=DELETE')
        os.chmod(destination, 0o600)
        with destination.open('r+b') as stream:
            os.fsync(stream.fileno())
    print('DATABASE BACKUPS: PASS', directory, flush=True)


def write_state(data):
    with tempfile.NamedTemporaryFile(mode='w', dir=STATE, delete=False) as stream:
        json.dump(data, stream)
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(stream.name, STATE / 'status.json')
    print('DEPLOYMENT STATUS:', data['status'], flush=True)


def check_previous_state(old, run_id):
    require(old.get('status') not in ('ACTIVATING', 'ROLLBACK_FAILED'),
            'Unresolved deployment: inspect status.json before retry')
    require(int(run_id) >= old.get('last_successful_run', 0), 'Stale workflow run')


def activate(btarget, ftarget, previous_b, previous_f, files, backup, protected):
    """Any partial stop/switch/start failure enters paired rollback."""
    try:
        backend.stop_services()
        backup_databases(backup)
        backend.atomic_link(btarget)
        frontend.atomic_switch(ftarget)
        backend.start_services()
        print('VERIFYING STATIC RELEASE', flush=True)
        frontend.check_release(files)
        print('VERIFYING HTTPS ACCESS CONTROL', flush=True)
        check_https()
        print('VERIFYING PROTECTED STATE', flush=True)
        require(fingerprint() == protected, 'Protected state changed')
    except BaseException as original:
        # SIGTERM must not interrupt recovery a second time.
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        try:
            backend.stop_services()
            backend.atomic_link(previous_b)
            frontend.atomic_switch(previous_f)
            backend.start_services()
            frontend.check_index((previous_f / 'index.html').read_bytes())
            frontend.check_health()
            check_https()
            require(fingerprint() == protected, 'Protected state changed during rollback')
        except BaseException as recovery:
            raise RuntimeError('ROLLBACK_FAILED: operator intervention required') from recovery
        raise RuntimeError('ROLLED_BACK: previous backend and frontend healthy') from original


def transaction(packages, commit, tree, run_id, attempt):
    import grp
    require(os.geteuid() == 0, 'Root required')
    os.umask(0o077)
    backend.secure_directory(STATE, 0)  # root:root 0750; backups below are 0700
    status_path = STATE / 'status.json'
    old = json.loads(status_path.read_text()) if status_path.exists() else {}
    check_previous_state(old, run_id)
    manifests, contents = {}, {}
    for component, (archive, manifest, digest) in packages.items():
        manifests[component], contents[component] = verify_release(
            component, archive, manifest, digest, commit)
        require(manifests[component]['source_tree'] == tree, 'Source tree mismatch')
    bgid, fgid = grp.getgrnam('case001').gr_gid, grp.getgrnam('www-data').gr_gid
    for path in (backend.ROOT, backend.RELEASES):
        backend.secure_directory(path, bgid)
    for path in (frontend.ROOT, frontend.RELEASES):
        frontend.check_directory(path, fgid)
    for link in (backend.CURRENT, frontend.CURRENT):
        require(link.is_symlink() and link.lstat().st_uid == 0, 'Root-owned existing symlink required')
    previous_b, previous_f = backend.CURRENT.resolve(strict=True), frontend.CURRENT.resolve(strict=True)
    require(previous_b.parent.parent == backend.RELEASES and previous_b.name == 'backend',
            'Unexpected backend target')
    require(previous_f.parent == frontend.RELEASES, 'Unexpected frontend target')
    backend.secure_directory(previous_b, bgid)
    frontend.check_directory(previous_f, fgid)
    backend.check_health()
    frontend.check_index((previous_f / 'index.html').read_bytes())
    protected = fingerprint()
    # Unique installation paths make reruns safe without trusting a partly installed release.
    suffix = f'{commit}-{run_id}-{attempt}-{uuid.uuid4().hex[:8]}'
    state = dict(commit=commit, tree=tree, run_id=run_id, attempt=attempt,
                 previous_backend=str(previous_b), previous_frontend=str(previous_f),
                 last_successful_run=old.get('last_successful_run', 0), status='PREPARING')
    write_state(state)
    try:
        btarget = backend.install_release(backend.RELEASES / suffix, contents['backend'], bgid, previous_b)
        ftarget = frontend.RELEASES / suffix
        frontend.install_release(ftarget, contents['frontend'], fgid)
        backup = STATE / ('backup-' + suffix)
        state.update(status='ACTIVATING', backup=str(backup), backend=str(btarget), frontend=str(ftarget))
        write_state(state)
        activate(btarget, ftarget, previous_b, previous_f, contents['frontend'], backup, protected)
    except BaseException as exc:
        message = str(exc)
        state['status'] = ('ROLLBACK_FAILED' if message.startswith('ROLLBACK_FAILED') else
                           'ROLLED_BACK' if message.startswith('ROLLED_BACK') else
                           'PREPARATION_FAILED' if state['status'] == 'PREPARING' else 'ROLLBACK_FAILED')
        write_state(state)
        raise
    state.update(status='SUCCEEDED', last_successful_run=int(run_id))
    write_state(state)


def main():
    import fcntl
    parser = argparse.ArgumentParser()
    for name in ('bucket', 'commit', 'tree', 'run-id', 'attempt', 'backend-hash', 'frontend-hash'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    import re
    for value in (args.commit, args.tree):
        require(re.fullmatch('[0-9a-f]{40}', value), 'Invalid source identity')
    for value in (args.backend_hash, args.frontend_hash):
        require(re.fullmatch('[0-9a-f]{64}', value), 'Invalid digest')
    for value in (args.run_id, args.attempt):
        require(re.fullmatch('[1-9][0-9]{0,19}', value), 'Invalid run identity')
    require(re.fullmatch('case001-staging-cd-[0-9]{12}', args.bucket), 'Invalid bucket')
    require(os.geteuid() == 0, 'Root required')
    os.umask(0o077)
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(RuntimeError('Deployment terminated')))
    fd = os.open(backend.LOCK, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as lock:
        info = os.fstat(lock.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600, 'Unsafe lock')
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with tempfile.TemporaryDirectory(prefix='case001-cd-') as temp:
            packages = {}
            for component in ('backend', 'frontend'):
                paths = []
                for extension in ('zip', 'manifest.json'):
                    name = f'case001-staging-{component}.{extension}'
                    path = Path(temp) / name
                    key = f'releases/{args.commit}/{args.run_id}-{args.attempt}/{name}'
                    backend.run('aws', 's3api', 'get-object', '--region', 'ap-southeast-2',
                                '--bucket', args.bucket, '--key', key, str(path),
                                stdout=__import__('subprocess').DEVNULL, timeout=180)
                    paths.append(path)
                packages[component] = (*paths, getattr(args, component + '_hash'))
            transaction(packages, args.commit, args.tree, args.run_id, args.attempt)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print('DEPLOYMENT FAILED:', exc, flush=True)
        raise SystemExit(1)
