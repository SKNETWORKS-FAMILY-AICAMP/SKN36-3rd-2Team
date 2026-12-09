"""Import private interlude drafts without granting runtime approval."""
from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError, transaction

from apps.content.chapter_interlude_contract import load_interlude_drafts
from apps.content.models import Case, Chapter, StoryEvent


class Command(BaseCommand):
    help = 'Validate or register CASE-001 interlude drafts (never publish).'

    def add_arguments(self, parser):
        parser.add_argument('--source', required=True, type=Path)
        parser.add_argument('--apply-draft', action='store_true')
        parser.add_argument('--validate-only', action='store_true')

    def handle(self, *args, **options):
        if options['apply_draft'] and options['validate_only']:
            raise CommandError('Choose only one import mode')
        try:
            rows = load_interlude_drafts(options['source'])
        except (OSError, ValueError, TypeError) as exc:
            raise CommandError(f'Invalid interlude package: {exc}') from exc
        self.stdout.write(f'Validated episodes: 7; scenes: {len(rows)}')
        if options['validate_only']:
            self.stdout.write('VALIDATION ONLY - NO DATABASE ACCESS')
            return
        try:
            with transaction.atomic():
                case = Case.objects.filter(case_id='CASE-001').first()
                # Draft staging only. Published case changes require a separate release workflow.
                if case is None or case.status != Case.Status.DRAFT:
                    raise CommandError('CASE-001 DRAFT case required')
                chapters = {c.code: c for c in Chapter.objects.filter(case=case)}
                if set(chapters) != {f'CH0{i}' for i in range(5)}:
                    raise CommandError('Incomplete chapter catalog')
                created = existing = 0
                for row in rows:
                    metadata = {
                        'source_story_id': row['source_story_id'],
                        'source_scene_id': row['scene_id'],
                        'content_version': row['content_version'],
                        'episode_title': row['episode_title'],
                        'complete_label': row['complete_label'],
                        'image_filename': row['image_filename'],
                        'image_sha256': row['image_sha256'],
                        'contract_sha256': row['contract_sha256'],
                        'review_status': 'PENDING',
                        'runtime_enabled': False,
                        'backend_contract_approved': False,
                        'canon_approved': False,
                    }
                    values = dict(chapter=chapters[row['conditions']['toChapter']],
                                  trigger_type=StoryEvent.TriggerType.CHAPTER_STARTED,
                                  conditions=row['conditions'], payload=row['payload'], metadata=metadata)
                    event = StoryEvent.objects.filter(event_key=row['event_key']).first()
                    if event is not None:
                        if any(getattr(event, k) != v for k, v in values.items()):
                            raise CommandError(f'Existing event conflict: {row["event_key"]}')
                        existing += 1
                        continue
                    event = StoryEvent(event_key=row['event_key'], **values)
                    event.full_clean()
                    event.save()
                    created += 1
                self.stdout.write(f'New drafts: {created}; existing drafts: {existing}')
                if not options['apply_draft']:
                    transaction.set_rollback(True)
        except (ValidationError, IntegrityError) as exc:
            raise CommandError('Draft registration failed') from exc
        self.stdout.write('DRAFT IMPORT COMMITTED' if options['apply_draft'] else 'DRY RUN - NO CHANGES COMMITTED')
