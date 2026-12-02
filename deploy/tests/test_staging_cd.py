"""Fault injection tests: no AWS, credentials, application processes or private content."""
import json
from contextlib import closing
from pathlib import Path
import signal
import sqlite3
import sys
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import deploy_staging as deploy
import deploy_backend as backend
import publish_staging as publish


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old = Path(self.temp.name)
        (self.old / 'index.html').write_bytes(b'old')
        self.calls = []
        self.mocks = {}
        for module, name in [
            (backend, 'stop_services'), (backend, 'start_services'), (backend, 'atomic_link'),
            (deploy.frontend, 'atomic_switch'), (deploy.frontend, 'check_release'),
            (deploy.frontend, 'check_index'), (deploy.frontend, 'check_health'),
            (deploy, 'backup_databases'), (deploy, 'check_https')]:
            mock = self.enterContext(patch.object(module, name))
            mock.side_effect = lambda *a, _n=name, **k: self.calls.append(_n)
            self.mocks[name] = mock
        self.enterContext(patch.object(deploy, 'fingerprint', return_value={'protected': 'unchanged'}))
        self.enterContext(patch.object(signal, 'signal'))

    def activate(self):
        deploy.activate(Path('/new/backend'), Path('/new/frontend'), self.old,
                        self.old, {'index.html': b'new'}, self.old / 'backup',
                        {'protected': 'unchanged'})

    def test_success_backs_up_before_switch_and_checks_both(self):
        self.activate()
        self.assertLess(self.calls.index('backup_databases'), self.calls.index('atomic_link'))
        self.assertLess(self.calls.index('atomic_switch'), self.calls.index('start_services'))
        self.assertIn('check_release', self.calls)
        self.assertIn('check_https', self.calls)

    def test_frontend_health_failure_restores_both(self):
        self.mocks['check_release'].side_effect = RuntimeError('bad assets')
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()
        self.assertEqual(self.mocks['atomic_link'].call_args.args, (self.old,))
        self.assertEqual(self.mocks['atomic_switch'].call_args.args, (self.old,))
        self.mocks['check_index'].assert_called_once_with(b'old')

    def test_backup_failure_never_activates_new_code(self):
        self.mocks['backup_databases'].side_effect = RuntimeError('disk full')
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()
        self.mocks['atomic_link'].assert_called_once_with(self.old)
        self.mocks['atomic_switch'].assert_called_once_with(self.old)

    def test_partial_service_stop_is_recovered(self):
        self.mocks['stop_services'].side_effect = [RuntimeError('partial stop'), None]
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()
        self.mocks['start_services'].assert_called_once()

    def test_partial_frontend_switch_restores_both(self):
        self.mocks['atomic_switch'].side_effect = [RuntimeError('switch failed'), None]
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()
        self.assertEqual(self.mocks['atomic_link'].call_args.args, (self.old,))

    def test_backend_start_failure_is_recovered(self):
        self.mocks['start_services'].side_effect = [RuntimeError('start failed'), None]
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()

    def test_rollback_failure_is_not_reported_as_recovery(self):
        self.mocks['start_services'].side_effect = RuntimeError('cannot start')
        with self.assertRaisesRegex(RuntimeError, '^ROLLBACK_FAILED'):
            self.activate()

    def test_sigterm_during_switch_is_recovered(self):
        self.mocks['atomic_link'].side_effect = [KeyboardInterrupt(), None]
        with self.assertRaisesRegex(RuntimeError, '^ROLLED_BACK'):
            self.activate()

    def test_changed_approval_is_not_silently_accepted(self):
        with patch.object(deploy, 'fingerprint', return_value={'protected': 'changed'}):
            with self.assertRaisesRegex(RuntimeError, '^ROLLBACK_FAILED'):
                self.activate()


class DatabaseTests(unittest.TestCase):
    def test_unresolved_deployment_blocks_retry(self):
        for status in ('ACTIVATING', 'ROLLBACK_FAILED'):
            with self.assertRaisesRegex(RuntimeError, 'Unresolved'):
                deploy.check_previous_state({'status': status}, '100')

    def test_stale_run_blocked_but_same_run_retry_allowed(self):
        state = {'status': 'SUCCEEDED', 'last_successful_run': 100}
        with self.assertRaisesRegex(RuntimeError, 'Stale'):
            deploy.check_previous_state(state, '99')
        deploy.check_previous_state(state, '100')

    def test_django_response_required_in_addition_to_fastapi(self):
        fastapi = Mock(status=200)
        fastapi.read.return_value = b'{"status":"ready"}'
        django = Mock(status=200)
        django.read.return_value = b'{"status":"ok","service":"django"}'
        from contextlib import nullcontext
        opener = Mock()
        opener.open.side_effect = [nullcontext(fastapi), nullcontext(django)]
        with patch.object(backend.urllib.request, 'build_opener', return_value=opener), \
                patch.object(backend, 'service_active', return_value=True):
            backend.check_health()
        self.assertEqual(opener.open.call_args.args[0], backend.DJANGO_HEALTH_URL)

    def test_sqlite_backup_includes_wal_and_keeps_original(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / 'game.sqlite3'
            with closing(sqlite3.connect(source)) as db:
                db.execute('PRAGMA journal_mode=WAL')
                db.execute('CREATE TABLE evidence (id INTEGER)')
                db.execute('INSERT INTO evidence VALUES (42)')
                db.commit()
                with patch.object(deploy, 'DATABASES', (source,)):
                    deploy.backup_databases(root / 'backup')
                with closing(sqlite3.connect(root / 'backup/0-game.sqlite3')) as backup:
                    self.assertEqual(backup.execute('SELECT id FROM evidence').fetchall(), [(42,)])
                self.assertEqual(db.execute('SELECT id FROM evidence').fetchall(), [(42,)])

    def test_missing_db_aborts(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with patch.object(deploy, 'DATABASES', (root / 'missing',)):
                with self.assertRaisesRegex(RuntimeError, 'Database missing'):
                    deploy.backup_databases(root / 'backup')

    def test_migration_change_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = [root / name for name in ('old', 'new')]
            for path in paths:
                migration = path / 'django_service/apps/content/migrations/0001_initial.py'
                migration.parent.mkdir(parents=True)
                migration.write_text('original')
            backend.check_migrations(*paths)
            (paths[1] / 'django_service/apps/content/migrations/0001_initial.py').write_text('changed')
            with self.assertRaisesRegex(RuntimeError, 'manual review'):
                backend.check_migrations(*paths)


class PublisherTests(unittest.TestCase):
    def test_terminal_ssm_failure(self):
        for status in ('Failed', 'Cancelled', 'TimedOut', 'Cancelling'):
            with self.subTest(status=status), patch.object(publish, 'aws', return_value={'Status': status}):
                with self.assertRaisesRegex(RuntimeError, 'REMOTE_FAILED'):
                    publish.wait_command('command')

    def test_success_requires_zero_response_code(self):
        with patch.object(publish, 'aws', return_value={'Status': 'Success', 'ResponseCode': 1}):
            with self.assertRaisesRegex(RuntimeError, 'response code'):
                publish.wait_command('command')

    def test_success(self):
        with patch.object(publish, 'aws', return_value={'Status': 'Success', 'ResponseCode': 0}):
            publish.wait_command('command')

    def test_poll_timeout_is_unknown_not_success(self):
        with patch.object(publish.time, 'monotonic', side_effect=[0, 2]):
            with self.assertRaisesRegex(RuntimeError, 'REMOTE_UNKNOWN'):
                publish.wait_command('command', deadline_seconds=1)

    def test_pr_cannot_publish(self):
        env = dict(GITHUB_REPOSITORY=publish.REPOSITORY, GITHUB_REF='refs/heads/dev',
                   GITHUB_EVENT_NAME='pull_request')
        with patch.dict(publish.os.environ, env), patch.object(publish, 'aws') as aws:
            with self.assertRaisesRegex(RuntimeError, 'trigger'):
                publish.main()
            aws.assert_not_called()

    def test_wrong_branch_cannot_publish(self):
        env = dict(GITHUB_REPOSITORY=publish.REPOSITORY, GITHUB_REF='refs/heads/main',
                   GITHUB_EVENT_NAME='workflow_dispatch')
        with patch.dict(publish.os.environ, env), patch.object(publish, 'aws') as aws:
            with self.assertRaisesRegex(RuntimeError, 'dev only'):
                publish.main()
            aws.assert_not_called()


class InfrastructureTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(__file__).resolve().parents[2]
        self.template = json.loads((self.root / 'deploy/aws/staging-cd.json').read_text())

    def test_role_only_sends_fixed_document_and_instance(self):
        role = self.template['Resources']['DeployRole']['Properties']
        statements = role['Policies'][0]['PolicyDocument']['Statement']
        send = next(s for s in statements if 'ssm:SendCommand' in s['Action'])
        resources = str(send['Resource'])
        self.assertIn(publish.INSTANCE, resources)
        self.assertIn(publish.DOCUMENT, resources)
        self.assertNotIn('*', resources)
        self.assertNotIn('AWS-RunShellScript', resources)
        self.assertNotIn('iam:', str(statements))

    def test_bootstrap_remote_command_generation(self):
        script = (self.root / 'deploy/scripts/bootstrap_cd.sh').read_text()
        generator = script.split('python3 - "$temporary/parameters.json" "$bucket" "$digest" <<\'PY\'\n')[1].split('\nPY\n')[0]
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / 'parameters.json'
            subprocess.run([sys.executable, '-', str(output),
                            'case001-staging-cd-671343804812', 'a' * 64],
                           input=generator, text=True, check=True)
            parameters = json.loads(output.read_text())
            command = parameters['commands'][0]
            self.assertLess(command.index('command -v aws'), command.index('aws s3api get-object'))
            self.assertIn('"671343804812"', command)
            self.assertEqual(parameters['executionTimeout'], ['900'])
            if sys.platform != 'win32':
                subprocess.run(['sh', '-n'], input=command, text=True, check=True)
                subprocess.run(['bash', '-n', str(self.root / 'deploy/scripts/bootstrap_cd.sh')], check=True)

    def test_oidc_subjects_are_dev_only(self):
        trust = self.template['Resources']['DeployRole']['Properties']['AssumeRolePolicyDocument']
        equals = trust['Statement'][0]['Condition']['StringEquals']
        self.assertEqual(equals['token.actions.githubusercontent.com:aud'], 'sts.amazonaws.com')
        for subject in equals['token.actions.githubusercontent.com:sub']:
            self.assertTrue(subject.endswith(':ref:refs/heads/dev'))
            self.assertNotIn('*', subject)

    def test_ssm_parameters_cannot_be_shell_commands(self):
        doc = self.template['Resources']['Document']['Properties']['Content']
        for param in doc['parameters'].values():
            self.assertEqual(param['interpolationType'], 'ENV_VAR')
            self.assertTrue(param['allowedPattern'].startswith('^'))
            self.assertTrue(param['allowedPattern'].endswith('$'))
        self.assertNotIn('commands', doc['parameters'])

    def test_bucket_is_private_encrypted_and_expires_transfers(self):
        bucket = self.template['Resources']['Bucket']['Properties']
        self.assertTrue(all(bucket['PublicAccessBlockConfiguration'].values()))
        self.assertEqual(bucket['VersioningConfiguration']['Status'], 'Enabled')
        self.assertIn('AES256', str(bucket['BucketEncryption']))
        self.assertEqual(bucket['LifecycleConfiguration']['Rules'][0]['ExpirationInDays'], 7)

    def test_workflow_does_not_cancel_deploy_and_waits_for_all_ci(self):
        workflow = (self.root / '.github/workflows/ci.yml').read_text()
        deploy_job = workflow.split('\n  deploy:\n')[1]
        self.assertIn('needs: [backend, django, frontend, deployment-tests, package]', deploy_job)
        self.assertNotIn('cancel-in-progress: true', workflow)
        self.assertNotIn('workflow_run:', workflow)
        self.assertIn("github.ref == 'refs/heads/dev'", deploy_job)


if __name__ == '__main__':
    unittest.main()
