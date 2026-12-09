"""HTTP playback, reload, deferred scene recovery and route order."""
import pytest
from fastapi.testclient import TestClient

from crimescene.scenario.chapter_interlude import interlude_scene_contract, interlude_story_ids
from crimescene.scenario.schemas.game_state import GameState
from test_chapter_interlude import rule
from test_chapter_interlude_runtime import approved_runtime, WEBP
from test_investigation_http import runtime


def keys_for(episode):
    return [interlude_scene_contract(sid)[1] for sid in interlude_story_ids(episode)]


@pytest.fixture
def playback(runtime, approved_runtime, monkeypatch):
    app, client, repo, sid, _ = runtime
    configured, approved, _, fetch = approved_runtime
    app.state.story_event_bindings = configured.state.story_event_bindings
    app.state.story_event_conditions = configured.state.story_event_conditions
    app.state.chapter_interludes_enabled = True
    app.state.chapter_unlock_rules = {chapter: rule(chapter) for chapter in ('CH02', 'CH03', 'CH04')}
    monkeypatch.setattr(app.state.django_content_client, 'get_approved_story_event', lambda case, key: fetch(key))
    old = repo.load_state(sid)
    prepared = GameState.model_validate({**old.model_dump(), 'current_chapter': 'CH01',
        'unlocked_chapters': ['CH00', 'CH01'], 'flags': ['TEST_TRANSITION_ALLOWED'],
        'revision': old.revision + 1})
    repo.commit_state(expected_state=old, updated_state=prepared)
    base = f'/api/games/{sid}'

    def advance(target, revision=None):
        current = repo.load_state(sid)
        return client.post(base + '/chapter/advance', json={'targetChapter': target,
            'expectedRevision': current.revision if revision is None else revision})

    def pending():
        response = client.get(base + '/story-events/pending')
        assert response.status_code == 200, response.text
        return [item['eventKey'] for item in response.json()['items']]

    def ack(key):
        return client.post(base + f'/story-events/{key}/ack')

    return app, client, repo, sid, base, approved, advance, pending, ack


@pytest.mark.parametrize('first,second,first_ep,second_ep,final_ep', [
    ('CH02', 'CH03', 'EP02', 'EP04', 'EP07'),
    ('CH03', 'CH02', 'EP03', 'EP05', 'EP06'),
])
def test_deferred_interludes_restore_in_transition_order(playback, first, second, first_ep, second_ep, final_ep):
    app, client, repo, sid, base, _, advance, pending, ack = playback
    assert pending() == []
    assert advance(first).status_code == 200
    first_keys = keys_for(first_ep)
    assert pending() == first_keys
    assert ack(first_keys[0]).status_code == 200
    before = repo.load_state(sid)
    # Reloading the list does not consume a scene or change its revision.
    assert pending() == pending() == first_keys[1:]
    assert repo.load_state(sid) == before
    assert advance(second).status_code == 200
    expected = first_keys[1:] + keys_for(second_ep)
    assert pending() == expected
    image = client.get(base + f'/story-events/{expected[0]}/image')
    assert image.status_code == 200 and image.content == WEBP
    assert image.headers['cache-control'] == 'private, no-store'
    # Revisit the already unlocked branch without queuing a new episode.
    assert advance(first).status_code == 200
    assert pending() == expected
    assert advance(second).status_code == 200
    assert pending() == expected
    assert advance('CH04').status_code == 200
    expected += keys_for(final_ep)
    assert pending() == expected
    for key in expected:
        assert pending()[0] == key
        response = ack(key)
        assert response.status_code == 200, response.text
        assert response.json()['created'] is True
    assert pending() == []
    saved = repo.load_state(sid)
    history = client.get(base + '/story-events/history')
    assert history.status_code == 200, history.text
    assert [item['eventKey'] for item in history.json()['items']] == first_keys[:1] + expected
    assert ack(first_keys[0]).json()['created'] is False
    assert repo.load_state(sid) == saved
    with TestClient(app) as outsider:
        assert outsider.get(base + '/story-events/pending').status_code == 404
        assert outsider.get(base + '/story-events/history').status_code == 404
        assert outsider.get(base + f'/story-events/history/{first_keys[0]}/image').status_code == 404


def test_prologue_first_chapter_interlude(playback):
    from crimescene.scenario.chapter_progress import ChapterUnlockRule
    app, client, repo, _, _, _, _, _, _ = playback
    app.state.chapter_unlock_rules['CH01'] = ChapterUnlockRule(
        target_chapter='CH01', requires_completed_prologue=True)
    created = client.post('/api/games')
    assert created.status_code == 201, created.text
    sid = created.json()['sessionId']
    base = f'/api/games/{sid}'
    assert client.get(base + '/story-events/pending').json()['items'] == []
    assert client.post(base + '/prologue/complete').status_code == 200
    current = repo.load_state(sid)
    assert current.current_chapter == 'CH00'
    response = client.post(base + '/chapter/advance', json={
        'targetChapter': 'CH01', 'expectedRevision': current.revision})
    assert response.status_code == 200, response.text
    pending = client.get(base + '/story-events/pending')
    assert pending.status_code == 200, pending.text
    assert [item['eventKey'] for item in pending.json()['items']] == keys_for('EP01')


def test_unearned_branch_never_exposed(playback):
    _, client, repo, sid, base, _, advance, pending, ack = playback
    assert advance('CH02').status_code == 200
    key = keys_for('EP03')[0]
    before = repo.load_state(sid)
    assert key not in pending()
    assert client.get(base + f'/story-events/{key}').status_code == 404
    assert client.get(base + f'/story-events/{key}/image').status_code == 404
    assert ack(key).status_code == 404
    assert repo.load_state(sid) == before


def test_revoked_deferred_scene_hidden(playback):
    _, client, repo, sid, base, approved, advance, pending, ack = playback
    assert advance('CH03').status_code == 200
    assert advance('CH02').status_code == 200
    key = keys_for('EP03')[0]
    approved.pop(key)
    before = repo.load_state(sid)
    assert key not in pending()
    assert client.get(base + f'/story-events/{key}/image').status_code == 404
    assert ack(key).status_code == 404
    assert repo.load_state(sid) == before


def test_stale_transition_does_not_queue(playback):
    _, _, repo, sid, _, _, advance, pending, _ = playback
    before = repo.load_state(sid)
    assert advance('CH02').status_code == 200
    saved = repo.load_state(sid)
    assert advance('CH03', revision=before.revision).status_code == 409
    assert repo.load_state(sid) == saved
    assert pending() == keys_for('EP02')


def test_deferred_evidence_story_still_chapter_scoped(playback):
    from crimescene.api.django_content_client import ApprovedStoryEvent
    from crimescene.api.story_event_delivery_gate import StoryEventBinding, select_approved_queued_story_event
    _, _, repo, sid, _, _, advance, _, _ = playback
    assert advance('CH02').status_code == 200
    assert advance('CH03').status_code == 200
    state = repo.load_state(sid)
    state = GameState.model_validate({**state.model_dump(),
        'queued_story_events': [*state.queued_story_events, 'STORY_114'],
        'evidence': {**state.model_dump()['evidence'], 'E14': {'stage': 'found'}}})
    binding = StoryEventBinding('STORY_114', 'EVT-CH02-114', 'CH02')
    event = ApprovedStoryEvent(event_key=binding.event_key, chapter='CH02', trigger_type='EVIDENCE_COLLECTED',
        required_evidence_ids=['E14'], title='Synthetic', text='Synthetic')
    assert select_approved_queued_story_event(state=state, binding=binding, approved_event=event) is None
