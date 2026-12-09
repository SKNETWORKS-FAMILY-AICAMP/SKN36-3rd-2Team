"""Release-bound interlude registration and atomic first-entry queueing."""
import hashlib
import json
import os
import re
from dataclasses import replace
from pathlib import Path

from crimescene.api.django_content_client import (
    ApprovedStoryEvent, ContentServiceError,
)
from crimescene.api.story_event_conditions import StoryEventConditions
from crimescene.api.story_event_delivery_gate import (
    StoryEventBinding, select_approved_queued_story_event, story_event_payload_sha256,
)
from crimescene.api.story_event_image_service import resolve_story_event_image
from crimescene.scenario.chapter_interlude import (
    INTERLUDE_ROUTES, interlude_scene_contract, interlude_story_ids,
    select_chapter_interlude,
)
from crimescene.scenario.schemas.game_state import GameState


def canonical_sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                    separators=(',', ':')).encode('utf-8')).hexdigest()


def configure_chapter_interludes(*, app, manifest, release_root, release_version):
    """Register only an explicitly pinned, complete private approval contract."""
    if os.getenv('CRIMESCENE_ENABLE_CHAPTER_INTERLUDES', '').strip().lower() != 'true':
        print('CHAPTER INTERLUDES: DISABLED')
        return 0
    expected = os.getenv('CRIMESCENE_INTERLUDE_APPROVAL_SHA256', '').strip()
    if not re.fullmatch(r'[0-9a-f]{64}', expected):
        raise PermissionError('Interlude approval digest required')
    path = Path(release_root) / 'chapter_interlude_approval.json'
    with path.open('rb') as stream:
        raw = stream.read(100_001)
    if len(raw) > 100_000 or hashlib.sha256(raw).hexdigest() != expected:
        raise PermissionError('Interlude approval file mismatch')
    approval = json.loads(raw)
    if (not isinstance(approval, dict) or set(approval) != {
        'case_id', 'content_version', 'base_release_version', 'base_manifest_sha256',
        'approval_ref', 'scenes',
    } or approval['case_id'] != 'CASE-001'
        or approval['content_version'] != 'case001_1120'
        or manifest.get('case_id') != 'CASE-001'
        or manifest.get('content_version') != 'case001_1120'
        or approval['base_release_version'] != release_version
        or approval['base_manifest_sha256'] != canonical_sha(manifest)
        or not isinstance(approval['approval_ref'], str)
        or not approval['approval_ref'].strip()):
        raise PermissionError('Invalid interlude release approval')
    rows = approval['scenes']
    ids = tuple(sid for ep in INTERLUDE_ROUTES.values() for sid in interlude_story_ids(ep))
    contracts = {sid: interlude_scene_contract(sid) for sid in ids}
    keys = {contract[1] for contract in contracts.values()}
    if not isinstance(rows, dict) or set(rows) != keys:
        raise PermissionError('Incomplete interlude approval')
    bindings = dict(getattr(app.state, 'story_event_bindings', None) or {})
    conditions = dict(getattr(app.state, 'story_event_conditions', None) or {})
    if keys & set(bindings) or set(ids) & (set(conditions) | {b.source_story_id for b in bindings.values()}):
        raise PermissionError('Interlude event collision')
    if len(bindings) + len(ids) > 100:
        raise PermissionError('Story event capacity exceeded')
    for sid, (episode, key, chapter, flag) in contracts.items():
        row = rows[key]
        if (not isinstance(row, dict) or set(row) != {'payload_sha256', 'image_sha256'}
            or any(not isinstance(v, str) or not re.fullmatch(r'[0-9a-f]{64}', v) for v in row.values())):
            raise PermissionError('Invalid interlude scene digest')
        binding = StoryEventBinding(sid, key, chapter, **row)
        approved = app.state.django_content_client.get_approved_story_event('CASE-001', key)
        if (not isinstance(approved, ApprovedStoryEvent) or approved.event_key != key
            or approved.chapter != chapter or approved.trigger_type != 'CHAPTER_STARTED'
            or approved.required_evidence_ids or story_event_payload_sha256(approved) != binding.payload_sha256
            or resolve_story_event_image(binding) is None):
            raise PermissionError(f'Unapproved interlude: {sid}')
        bindings[key] = binding
        conditions[sid] = StoryEventConditions(sid, chapter, required_flags=frozenset({flag}))
    app.state.story_event_bindings = bindings
    app.state.story_event_conditions = conditions
    app.state.chapter_interludes_enabled = True
    print('CHAPTER INTERLUDES: 25 VERIFIED')
    return len(ids)


def stage_chapter_interlude(*, before, after, episode, bindings, fetch):
    """Queue the entire approved episode before the existing SQLite CAS commit."""
    if select_chapter_interlude(before, after) != episode:
        raise ContentServiceError('Invalid interlude transition')
    ids = interlude_story_ids(episode)
    contracts = [interlude_scene_contract(sid) for sid in ids]
    if set(ids) & set(after.queued_story_events):
        raise ContentServiceError('Unexpected existing interlude queue')
    flag = contracts[0][3]
    candidate = GameState.model_validate({
        **after.model_dump(mode='python'),
        'flags': list(dict.fromkeys([*after.flags, flag])),
        'queued_story_events': [*after.queued_story_events, *ids],
    })
    for sid, (_, key, chapter, _) in zip(ids, contracts):
        binding = bindings.get(key)
        if (not isinstance(binding, StoryEventBinding) or binding.source_story_id != sid
            or binding.chapter != chapter or binding.event_key != key
            or resolve_story_event_image(binding) is None):
            raise ContentServiceError('Interlude binding unavailable')
        approved = fetch(key)
        if select_approved_queued_story_event(state=candidate, binding=binding,
                                              approved_event=approved) is None:
            raise ContentServiceError('Interlude approval unavailable')
    return candidate
