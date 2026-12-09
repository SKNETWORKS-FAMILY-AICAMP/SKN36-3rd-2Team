"""Isolated Django tests for interlude draft ingestion."""
import base64
import csv
import hashlib
import io
import json
import tempfile
from pathlib import Path

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.content.access_policy import is_runtime_approved
from apps.content.chapter_interlude_contract import ROUTES, load_interlude_drafts
from apps.content.models import Case, Chapter, StoryEvent

WEBP = base64.b64decode('UklGRi4AAABXRUJQVlA4ICIAAABwAQCdASoEAAQAAUAmJZQCdAFAAAD+98RHjeaaBGGdYAAA')
TOKEN = 'test-interlude-' + 'A' * 48


@override_settings(CONTENT_SERVICE_TOKEN=TOKEN)
class ChapterInterludeImportTests(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / 'scenario').mkdir()
        (self.root / 'images').mkdir()
        self.case = Case.objects.create(case_id='CASE-001', title='Synthetic case')
        for i in range(5):
            Chapter.objects.create(case=self.case, code=f'CH0{i}', order=i, title=f'Chapter {i}')
        self.data = {'schema_version': 1, 'case_id': 'CASE-001',
                     'content_version': 'case001_1120', 'status': 'DRAFT_NOT_APPROVED',
                     'episodes': [], 'scenes': []}
        checksum_rows = []
        for ep, (source, target, first, last) in ROUTES.items():
            ids = [f'TR-{i:04d}' for i in range(first, last + 1)]
            self.data['episodes'].append(dict(episode_id=ep, from_chapter=source, to_chapter=target,
                scene_ids=ids, trigger='SERVER_CONFIRMED_FIRST_ENTRY', review_status='DRAFT',
                title='Synthetic episode', complete_label='Continue'))
            for sid in ids:
                name = f'{sid}.webp'
                path = f'images/{name}'
                self.data['scenes'].append(dict(scene_id=sid, episode_id=ep, title='Synthetic scene',
                    lines=[{'speaker': '내레이션', 'text': 'Synthetic text.'}],
                    target_filename=name, image_path=path, image_status='REVIEW_CANDIDATE'))
                (self.root / path).write_bytes(WEBP)
                checksum_rows.append(dict(scene_id=sid, path=path, sha256=hashlib.sha256(WEBP).hexdigest(), bytes=len(WEBP)))
        with (self.root / 'scenario/image_checksums.csv').open('w', encoding='utf-8', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=['scene_id', 'path', 'sha256', 'bytes'])
            writer.writeheader()
            writer.writerows(checksum_rows)
        self.save_data()

    def save_data(self):
        (self.root / 'scenario/chapter_interludes.json').write_text(json.dumps(self.data, ensure_ascii=False), encoding='utf-8')

    def run_import(self, *args):
        out = io.StringIO()
        call_command('import_chapter_interludes', '--source', str(self.root), *args, stdout=out)
        return out.getvalue()

    def test_all_routes_and_hashes(self):
        rows = load_interlude_drafts(self.root)
        self.assertEqual(len(rows), 25)
        self.assertEqual(len({r['contract_sha256'] for r in rows}), 25)
        self.assertEqual(rows[0]['event_key'], 'EVT-CH01-201')
        self.assertEqual(rows[-1]['event_key'], 'EVT-CH04-225')

    def test_validate_only(self):
        with self.assertNumQueries(0):
            self.assertIn('VALIDATION ONLY', self.run_import('--validate-only'))
        self.assertEqual(StoryEvent.objects.count(), 0)

    def test_dry_run(self):
        self.assertIn('DRY RUN', self.run_import())
        self.assertEqual(StoryEvent.objects.count(), 0)

    def test_apply_draft_and_idempotency(self):
        self.assertIn('DRAFT IMPORT COMMITTED', self.run_import('--apply-draft'))
        self.assertEqual(StoryEvent.objects.count(), 25)
        self.assertTrue(all(not is_runtime_approved(e) for e in StoryEvent.objects.all()))
        self.assertIn('existing drafts: 25', self.run_import('--apply-draft'))
        self.assertEqual(StoryEvent.objects.count(), 25)

    def test_unapproved_and_unsupported_event_hidden(self):
        self.run_import('--apply-draft')
        self.case.status = Case.Status.PUBLISHED
        self.case.save(update_fields=['status'])
        url = reverse('internal-approved-story-event', kwargs={'case_id': 'CASE-001', 'event_key': 'EVT-CH01-201'})
        self.assertEqual(self.client.get(url, HTTP_X_CONTENT_SERVICE_TOKEN=TOKEN).status_code, 404)
        event = StoryEvent.objects.get(event_key='EVT-CH01-201')
        event.metadata.update(runtime_enabled=True, backend_contract_approved=True)
        event.save(update_fields=['metadata'])
        self.assertEqual(self.client.get(url, HTTP_X_CONTENT_SERVICE_TOKEN=TOKEN).status_code, 404)

    def test_published_case_not_modified(self):
        self.case.status = Case.Status.PUBLISHED
        self.case.save(update_fields=['status'])
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')
        self.assertEqual(StoryEvent.objects.count(), 0)

    def test_image_tamper(self):
        path = self.root / 'images/TR-0001.webp'
        path.write_bytes(WEBP + b'x')
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')
        self.assertEqual(StoryEvent.objects.count(), 0)

    def test_route_tamper(self):
        self.data['episodes'][0]['to_chapter'] = 'CH04'
        self.save_data()
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')

    def test_scene_order_tamper(self):
        self.data['episodes'][0]['scene_ids'].reverse()
        self.save_data()
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')

    def test_path_tamper(self):
        self.data['scenes'][0]['image_path'] = '../TR-0001.webp'
        self.save_data()
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')

    def test_conflict_rollback(self):
        chapter = Chapter.objects.get(case=self.case, code='CH01')
        existing = StoryEvent.objects.create(chapter=chapter, event_key='EVT-CH01-202',
            trigger_type=StoryEvent.TriggerType.EVIDENCE_COLLECTED, conditions={'requiredEvidenceIds': ['E01']},
            payload={'title': 'Existing', 'text': 'Do not overwrite'}, metadata={})
        with self.assertRaises(CommandError):
            self.run_import('--apply-draft')
        self.assertEqual(StoryEvent.objects.count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.payload['title'], 'Existing')

    def test_reviewed_interlude_exact_contract(self):
        self.run_import('--apply-draft')
        self.case.status = Case.Status.PUBLISHED
        self.case.save(update_fields=['status'])
        event = StoryEvent.objects.get(event_key='EVT-CH01-201')
        event.metadata.update(runtime_enabled=True, backend_contract_approved=True,
                              canon_approved=True, review_status='REVIEWED')
        event.save(update_fields=['metadata'])
        url = reverse('internal-approved-story-event', kwargs={'case_id': 'CASE-001', 'event_key': event.event_key})
        response = self.client.get(url, HTTP_X_CONTENT_SERVICE_TOKEN=TOKEN)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['trigger_type'], 'CHAPTER_STARTED')
        self.assertEqual(response.data['required_evidence_ids'], [])
        self.assertEqual(set(response.data), {'event_key', 'chapter', 'trigger_type', 'required_evidence_ids', 'title', 'text'})
        self.assertEqual(self.client.get(url).status_code, 403)
        for change in ('payload', 'conditions', 'metadata'):
            with self.subTest(change=change):
                event.refresh_from_db()
                previous = dict(getattr(event, change))
                modified = dict(previous)
                modified[{'payload': 'text', 'conditions': 'fromChapter', 'metadata': 'image_sha256'}[change]] = 'tampered'
                setattr(event, change, modified)
                event.save(update_fields=[change])
                self.assertEqual(self.client.get(url, HTTP_X_CONTENT_SERVICE_TOKEN=TOKEN).status_code, 404)
                setattr(event, change, previous)
                event.save(update_fields=[change])
