"""Exercise the release pin, transition queue and existing owner-scoped endpoints."""
import base64
import hashlib
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from crimescene.api.chapter_interlude_runtime import (
    canonical_sha, configure_chapter_interludes, stage_chapter_interlude,
)
from crimescene.api.django_content_client import ApprovedStoryEvent, ContentServiceError, ContentServiceNotFoundError
from crimescene.api.story_event_delivery_gate import select_approved_queued_story_event
from crimescene.api.story_event_gate import select_releasable_story_event
from crimescene.api.story_event_progress import stage_story_events
from crimescene.scenario.chapter_interlude import interlude_scene_contract, interlude_story_ids
from crimescene.scenario.chapter_progress import advance_chapter, advance_chapter_atomic
from crimescene.scenario.schemas.game_state import GameState
from test_chapter_interlude import ROUTES, make_state, make_repository, rule
from test_investigation_http import runtime

WEBP = base64.b64decode('UklGRi4AAABXRUJQVlA4ICIAAABwAQCdASoEAAQAAUAmJZQCdAFAAAD+98RHjeaaBGGdYAAA')


@pytest.fixture
def approved_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv('CRIMESCENE_ENABLE_CHAPTER_INTERLUDES', 'true')
    monkeypatch.setenv('CRIMESCENE_STORY_IMAGE_DIR', str(tmp_path))
    manifest = {'case_id': 'CASE-001', 'content_version': 'case001_1120'}
    approved = {}
    rows = {}
    for number in range(201, 226):
        sid = f'STORY_{number}'
        _, key, chapter, _ = interlude_scene_contract(sid)
        event = ApprovedStoryEvent(event_key=key, chapter=chapter, trigger_type='CHAPTER_STARTED',
            required_evidence_ids=[], title='Synthetic scene', text='Synthetic narrative')
        approved[key] = event
        rows[key] = {'payload_sha256': canonical_sha(event.model_dump(mode='json')),
                     'image_sha256': hashlib.sha256(WEBP).hexdigest()}
        (tmp_path / f'{key}.webp').write_bytes(WEBP)
    approval = {'case_id': 'CASE-001', 'content_version': 'case001_1120',
        'base_release_version': 'v0.22.0', 'base_manifest_sha256': canonical_sha(manifest),
        'approval_ref': 'Synthetic test approval', 'scenes': rows}
    raw = json.dumps(approval).encode()
    (tmp_path / 'chapter_interlude_approval.json').write_bytes(raw)
    monkeypatch.setenv('CRIMESCENE_INTERLUDE_APPROVAL_SHA256', hashlib.sha256(raw).hexdigest())

    def fetch(case, key):
        assert case == 'CASE-001'
        if key not in approved:
            raise ContentServiceNotFoundError('Missing approval')
        return approved[key]

    app = SimpleNamespace(state=SimpleNamespace(django_content_client=SimpleNamespace(get_approved_story_event=fetch)))
    def configure():
        return configure_chapter_interludes(app=app, manifest=manifest, release_root=tmp_path,
                                             release_version='v0.22.0')
    assert configure() == 25
    return app, approved, configure, lambda key: fetch('CASE-001', key)


@pytest.mark.parametrize('source,target,unlocked,episode', ROUTES)
def test_queue_all_scenes_once(tmp_path, approved_runtime, source, target, unlocked, episode):
    app, _, _, fetch = approved_runtime
    before = make_state(source, unlocked)
    repo = make_repository(tmp_path, before)
    def stage(old, new, selected):
        return stage_chapter_interlude(before=old, after=new, episode=selected,
                                        bindings=app.state.story_event_bindings, fetch=fetch)
    after = advance_chapter_atomic(repo, before.session_id, rule=rule(target),
                                   expected_revision=before.revision, stage_interlude=stage)
    assert after.queued_story_events == list(interlude_story_ids(episode))
    assert after.revision == before.revision + 1
    assert repo.load_state(before.session_id) == after
    for sid in after.queued_story_events:
        _, key, _, _ = interlude_scene_contract(sid)
        assert select_approved_queued_story_event(state=after, binding=app.state.story_event_bindings[key],
                                                  approved_event=fetch(key)) is not None
    assert stage_story_events(after, bindings=app.state.story_event_bindings,
        conditions=app.state.story_event_conditions, fetch_approved_event=fetch) == after


def test_revoked_middle_scene_rolls_back(tmp_path, approved_runtime):
    app, approved, _, fetch = approved_runtime
    before = make_state('CH01', ['CH00', 'CH01'])
    repo = make_repository(tmp_path, before)
    approved.pop('EVT-CH02-205')
    with pytest.raises(ContentServiceError):
        advance_chapter_atomic(repo, before.session_id, rule=rule('CH02'),
            stage_interlude=lambda old, new, ep: stage_chapter_interlude(before=old, after=new,
                episode=ep, bindings=app.state.story_event_bindings, fetch=fetch))
    assert repo.load_state(before.session_id) == before


def test_generic_progress_cannot_queue(approved_runtime):
    app, _, _, fetch = approved_runtime
    state = make_state('CH01', ['CH00', 'CH01'])
    state = state.model_copy(update={'flags': ['ACT_CHAPTER_INTERLUDE_EP01']})
    assert stage_story_events(state, bindings=app.state.story_event_bindings,
        conditions=app.state.story_event_conditions, fetch_approved_event=fetch) == state


def test_direct_gate_cannot_disclose(approved_runtime):
    app, _, _, fetch = approved_runtime
    before = make_state('CH00', ['CH00'])
    after = advance_chapter(before, rule=rule('CH01'))
    event = fetch('EVT-CH01-201')
    binding = app.state.story_event_bindings[event.event_key]
    assert select_releasable_story_event(event, after) is None
    assert select_approved_queued_story_event(state=after, binding=binding, approved_event=event) is None


def test_bad_approval_file_rejected(approved_runtime, monkeypatch):
    app, _, configure, _ = approved_runtime
    app.state.story_event_bindings = {}
    app.state.story_event_conditions = {}
    monkeypatch.setenv('CRIMESCENE_INTERLUDE_APPROVAL_SHA256', '0' * 64)
    with pytest.raises(PermissionError):
        configure()
    assert app.state.story_event_bindings == {}


def test_disabled_needs_no_approval(approved_runtime, monkeypatch):
    _, _, configure, _ = approved_runtime
    monkeypatch.setenv('CRIMESCENE_ENABLE_CHAPTER_INTERLUDES', 'false')
    monkeypatch.delenv('CRIMESCENE_INTERLUDE_APPROVAL_SHA256')
    assert configure() == 0


def test_http_transition_pending_ack_history(runtime, approved_runtime, monkeypatch):
    app, client, repo, session_id, _ = runtime
    configured, approved, _, fetch = approved_runtime
    app.state.story_event_bindings = configured.state.story_event_bindings
    app.state.story_event_conditions = configured.state.story_event_conditions
    app.state.chapter_interludes_enabled = True
    app.state.chapter_unlock_rules = {'CH02': rule('CH02')}
    monkeypatch.setattr(app.state.django_content_client, 'get_approved_story_event', lambda case, key: fetch(key))
    old = repo.load_state(session_id)
    prepared = GameState.model_validate({**old.model_dump(), 'flags': ['TEST_TRANSITION_ALLOWED'],
                                         'revision': old.revision + 1})
    repo.commit_state(expected_state=old, updated_state=prepared)
    base = f'/api/games/{session_id}'
    response = client.post(base + '/chapter/advance', json={'targetChapter': 'CH02', 'expectedRevision': prepared.revision})
    assert response.status_code == 200, response.text
    assert repo.load_state(session_id).queued_story_events == list(interlude_story_ids('EP05'))
    url = base + '/story-events'
    pending = client.get(url + '/pending')
    assert pending.status_code == 200, pending.text
    keys = [item['eventKey'] for item in pending.json()['items']]
    assert keys == [f'EVT-CH02-{n}' for n in range(214, 218)]
    with TestClient(app) as outsider:
        assert outsider.get(url + '/pending').status_code == 404
    key = keys[0]
    image = client.get(f'{url}/{key}/image')
    assert image.status_code == 200 and image.content == WEBP
    assert client.post(f'{url}/{key}/ack').status_code == 200
    assert client.post(f'{url}/{key}/ack').json()['created'] is False
    history = client.get(url + '/history')
    assert history.status_code == 200 and history.json()['items'][0]['eventKey'] == key
    assert client.get(f'{url}/history/{key}/image').status_code == 200
    approved.pop(key)
    assert client.get(url + '/history').json()['items'] == []
