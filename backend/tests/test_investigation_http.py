"""Issue #165 - investigation HTTP and atomic collection."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from crimescene.api.app import create_app
from crimescene.api.django_content_client import DjangoContentClient
from crimescene.scenario.content_compiler import (
    PROPOSED_SCORES,
    proposed_routes,
)
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.scenario.schemas.game_state import GameState
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


@pytest.fixture
def runtime(tmp_path):
    repository = SQLiteCase001Repository(
        tmp_path / "investigation.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="issue165-investigation-" + "x" * 40,
    )

    app.state.content_version = "case001_1120"

    settings = {
        "scene_approved": True,
        "evidence_approved": True,
        "django_prerequisites": [],
    }

    def handler(request):
        path = request.url.path

        if "/scenes/" in path or path == '/api/content/internal/cases/CASE-001/releases/v0.11.0/investigation-scenes/SC-0306/':
            if not settings["scene_approved"]:
                return httpx.Response(404)

            return httpx.Response(
                200,
                json={
                    "scene_id": ("SC-0306" if path == '/api/content/internal/cases/CASE-001/releases/v0.11.0/investigation-scenes/SC-0306/' else path.strip("/").split("/")[-1]),
                    "chapter": settings.get("scene_chapter", "CH03"),
                    "title": "Test scene",
                    "scene_text": "Test investigation",
                },
            )

        if "/evidence/" in path:
            if not settings["evidence_approved"]:
                return httpx.Response(404)

            return httpx.Response(
                200,
                json={
                    "evidence_id": path.strip("/").split("/")[-2],
                    "prerequisites": settings["django_prerequisites"],
                    "player_unlock_verification_required": True,
                },
            )

        return httpx.Response(404)

    django = DjangoContentClient(
        base_url="http://127.0.0.1:8002",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    )

    with TestClient(app) as client:
        response = client.post("/api/games")
        assert response.status_code == 201

        session_id = response.json()["sessionId"]

        response = client.post(
            f"/api/games/{session_id}/prologue/complete"
        )

        assert response.status_code == 200

        legacy_scores = dict(zip(
            [f"E{i:02d}" for i in range(1, 11)],
            [1, 2, 3, 2, 3, 3, 2, 2, 1, 2],
            strict=True,
        ))

        rules = {
            eid: EvidenceRule(
                name=f"Test {eid}",
                score=score,
                holder="C03",
                prerequisites=[],
                presentation=[],
                q=[],
            )
            for eid, score in {
                **legacy_scores,
                **PROPOSED_SCORES,
            }.items()
        }

        app.state.dialogue_resources = SimpleNamespace(
            evidence_rules=rules,
        )

        app.state.approved_acquisition_routes = {
            eid: proposed_routes(eid, "CH03")
            for eid in ("E23", "E25")
        }

        app.state.approved_investigation_actions = frozenset({
            "inspect-sensor-record",
            "inspect-emergency-door-record",
        })

        app.state.django_content_client = django

        state = repository.load_state(session_id)

        updated = GameState.model_validate({
            **state.model_dump(),
            "current_chapter": "CH03",
            "unlocked_chapters": [
                "CH00", "CH01", "CH03",
            ],
            "evidence": {
                "E21": {"stage": "found"},
            },
            "score": rules["E21"].score,
            "revision": state.revision + 1,
        })

        repository.commit_state(
            expected_state=state,
            updated_state=updated,
        )

        try:
            yield app, client, repository, session_id, settings
        finally:
            django.close()


def perform(
    runtime,
    action="inspect-sensor-record",
    revision=None,
    **extra,
):
    _, client, repository, session_id, _ = runtime

    state = repository.load_state(session_id)

    return client.post(
        f"/api/games/{session_id}/investigations/{action}",
        json={
            "expectedRevision": (
                state.revision if revision is None else revision
            ),
            **extra,
        },
    )


def test_sensor_action_collects_e23(runtime):
    _, _, repository, session_id, _ = runtime

    before = repository.load_state(session_id)

    response = perform(runtime)

    assert response.status_code == 200

    after = repository.load_state(session_id)

    assert "E23" in after.evidence
    assert after.score == before.score + 3
    assert after.revision == before.revision + 1
    assert "ACT_SENSOR_RECORD_INSPECTED" in after.flags
    assert response.json()["total"] == 65


def test_door_requires_e23(runtime):
    response = perform(
        runtime,
        "inspect-emergency-door-record",
    )

    assert response.status_code == 403


def test_sensor_then_door(runtime):
    assert perform(runtime).status_code == 200

    response = perform(
        runtime,
        "inspect-emergency-door-record",
    )

    assert response.status_code == 200

    _, _, repository, session_id, _ = runtime

    state = repository.load_state(session_id)

    assert {"E21", "E23", "E25"}.issubset(state.evidence)
    assert state.score == 7


def test_duplicate_action_no_extra_score(runtime):
    assert perform(runtime).status_code == 200

    _, _, repository, session_id, _ = runtime

    before = repository.load_state(session_id)

    response = perform(runtime)

    assert response.status_code == 200
    assert response.json()["created"] is False
    assert repository.load_state(session_id) == before


def test_unapproved_action_denied(runtime):
    app, _, repository, session_id, _ = runtime

    app.state.approved_investigation_actions = frozenset()

    before = repository.load_state(session_id)

    assert perform(runtime).status_code == 404
    assert repository.load_state(session_id) == before


def test_stale_revision_denied(runtime):
    _, _, repository, session_id, _ = runtime

    before = repository.load_state(session_id)

    response = perform(
        runtime,
        revision=before.revision - 1,
    )

    assert response.status_code == 409
    assert repository.load_state(session_id) == before


def test_client_cannot_inject_flags(runtime):
    response = perform(
        runtime,
        flags=["consent_and_safety_verified"],
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "approval",
    ["scene_approved", "evidence_approved"],
)
def test_django_denial_rolls_back(runtime, approval):
    _, _, repository, session_id, settings = runtime

    settings[approval] = False

    before = repository.load_state(session_id)

    response = perform(runtime)

    assert response.status_code in (404, 503)
    assert repository.load_state(session_id) == before


def test_django_prerequisite_enforced(runtime):
    _, _, repository, session_id, settings = runtime

    settings["django_prerequisites"] = ["E22"]

    before = repository.load_state(session_id)

    assert perform(runtime).status_code == 403
    assert repository.load_state(session_id) == before


def test_other_player_cannot_investigate(runtime):
    app, _, repository, session_id, _ = runtime

    before = repository.load_state(session_id)

    with TestClient(app) as stranger:
        response = stranger.post(
            f"/api/games/{session_id}/investigations/"
            "inspect-sensor-record",
            json={
                "expectedRevision": before.revision,
            },
        )

    assert response.status_code == 404
    assert repository.load_state(session_id) == before

def configure_e26_test_runtime(
    runtime,
    *,
    approved=True,
    has_e20=True,
):
    app, _, repository, session_id, settings = runtime

    app.state.e26_section_a_approved = approved
    app.state.investigation_release_version = "v0.11.0"

    app.state.approved_investigation_actions |= frozenset({
        "inspect-e26-a",
    })

    app.state.approved_acquisition_routes["E26"] = (
        proposed_routes("E26", "CH03")
    )

    settings["django_prerequisites"] = ["E20"]

    if has_e20:
        state = repository.load_state(session_id)
        rules = app.state.dialogue_resources.evidence_rules

        updated = GameState.model_validate({
            **state.model_dump(),
            "evidence": {
                **state.model_dump()["evidence"],
                "E20": {"stage": "found"},
            },
            "score": state.score + rules["E20"].score,
            "revision": state.revision + 1,
        })

        repository.commit_state(
            expected_state=state,
            updated_state=updated,
        )


def test_e26_http_collects_once(runtime):
    configure_e26_test_runtime(runtime)

    _, _, repository, session_id, _ = runtime
    before = repository.load_state(session_id)

    response = perform(runtime, "inspect-e26-a")

    assert response.status_code == 200
    assert response.json()["created"] is True
    assert response.json()["evidenceId"] == "E26"

    after = repository.load_state(session_id)

    assert after.score == before.score + 3
    assert after.revision == before.revision + 1
    assert "E26" in after.evidence
    assert "E26-A" not in after.evidence
    assert "ACT_AUDIT_LOG_ACCESS_VERIFIED" in after.flags

    duplicate = perform(runtime, "inspect-e26-a")

    assert duplicate.status_code == 200
    assert duplicate.json()["created"] is False
    assert repository.load_state(session_id) == after


def test_e26_http_requires_section_approval(runtime):
    configure_e26_test_runtime(runtime, approved=False)

    _, _, repository, session_id, _ = runtime
    before = repository.load_state(session_id)

    response = perform(runtime, "inspect-e26-a")

    assert response.status_code == 403
    assert repository.load_state(session_id) == before


def test_e26_http_requires_e20(runtime):
    configure_e26_test_runtime(runtime, has_e20=False)

    _, _, repository, session_id, _ = runtime
    before = repository.load_state(session_id)

    response = perform(runtime, "inspect-e26-a")

    assert response.status_code == 403
    assert repository.load_state(session_id) == before


@pytest.mark.parametrize(
    "action",
    ["inspect-e26-b", "inspect-e26-c"],
)
def test_e26_http_restricted_sections_unavailable(runtime, action):
    configure_e26_test_runtime(runtime)

    assert perform(runtime, action).status_code == 404


@pytest.mark.parametrize(
    "approval",
    ["scene_approved", "evidence_approved"],
)
def test_e26_http_django_denial_rolls_back(runtime, approval):
    configure_e26_test_runtime(runtime)

    _, _, repository, session_id, settings = runtime
    settings[approval] = False

    before = repository.load_state(session_id)
    response = perform(runtime, "inspect-e26-a")

    assert response.status_code in (404, 503)
    assert repository.load_state(session_id) == before


def test_e26_http_rejects_client_section_approval(runtime):
    configure_e26_test_runtime(runtime, approved=False)

    response = perform(
        runtime,
        "inspect-e26-a",
        section_a_approved=True,
    )

    assert response.status_code == 422

# Issue #211 - Investigation location API


def get_locations(runtime):
    _, client, _, sid, _ = runtime
    return client.get(f"/api/games/{sid}/locations")


def get_npc_actions(runtime):
    _, client, _, sid, _ = runtime
    return client.get(f"/api/games/{sid}/npc-actions")


def location_actions(payload):
    actions = {}

    for location in payload["locations"]:
        for item in location["actions"]:
            actions[item["actionId"]] = item["available"]

        for subspace in location["subspaces"]:
            for item in subspace["actions"]:
                actions[item["actionId"]] = item["available"]

    return actions


def test_location_layout_contract(runtime):
    _, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"

    payload = response.json()

    assert payload["currentChapter"] == "CH03"
    assert payload["revision"] == before.revision

    assert set(payload) == {
        "currentChapter", "revision", "locations",
    }

    locations = {
        item["id"]: item
        for item in payload["locations"]
    }

    assert set(locations) == {
        "lobby", "stairs", "records", "office",
        "security", "album", "counsel",
    }

    subspaces = {
        item["id"]
        for location in locations.values()
        for item in location["subspaces"]
    }

    assert subspaces == {
        "desk", "corridor", "admin", "student", "exit",
    }

    assert all(item["accessible"] for item in locations.values())
    assert len(location_actions(payload)) == 15

    assert repository.load_state(sid) == before


def test_location_actions_follow_prerequisites(runtime):
    response = get_locations(runtime)

    assert response.status_code == 200

    actions = location_actions(response.json())

    assert actions["inspect-sensor-record"] is True
    assert actions["inspect-emergency-door-record"] is False

    assert perform(runtime).status_code == 200

    response = get_locations(runtime)

    assert response.status_code == 200

    actions = location_actions(response.json())

    assert actions["inspect-emergency-door-record"] is True


def test_location_unapproved_action_unavailable(runtime):
    app, _, repository, sid, _ = runtime

    app.state.approved_investigation_actions = frozenset()

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 200
    assert not any(location_actions(response.json()).values())

    assert repository.load_state(sid) == before


def test_location_unapproved_scene_unavailable(runtime):
    _, _, repository, sid, settings = runtime

    settings["scene_approved"] = False

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 200

    actions = location_actions(response.json())

    assert actions["inspect-sensor-record"] is False

    assert repository.load_state(sid) == before


def test_location_other_session_denied(runtime):
    app, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    with TestClient(app) as outsider:
        assert outsider.post("/api/games").status_code == 201

        response = outsider.get(f"/api/games/{sid}/locations")

        assert response.status_code == 404

    assert repository.load_state(sid) == before


def test_location_prologue_locked(runtime):
    app, _, repository, _, _ = runtime

    with TestClient(app) as client:
        created = client.post("/api/games")

        assert created.status_code == 201

        sid = created.json()["sessionId"]
        before = repository.load_state(sid)

        response = client.get(f"/api/games/{sid}/locations")

        assert response.status_code == 200

        payload = response.json()

        assert payload["currentChapter"] == "CH00"
        assert not any(
            item["accessible"]
            for item in payload["locations"]
        )

        assert not any(location_actions(payload).values())
        assert repository.load_state(sid) == before


def test_location_content_service_failure(runtime):
    app, _, repository, sid, _ = runtime

    app.state.django_content_client = None

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 503
    assert repository.load_state(sid) == before


def test_location_response_does_not_expose_private_rules(runtime):
    response = get_locations(runtime)

    assert response.status_code == 200

    payload = response.json()

    allowed_reasons = {
        "현재 조사할 수 없는 장소입니다.",
        "관련 챕터에서 조사할 수 있습니다.",
        "관련 선행 조사 자료를 먼저 확보하세요.",
        "관련 조사 또는 추론을 먼저 완료하세요.",
        "관련 기록에 대한 조사 권한이 필요합니다.",
        "관련 인물의 면담을 먼저 진행하세요.",
        "수사 진행 상태를 다시 확인하세요.",
        "현재 공개된 조사 대상이 아닙니다.",
        "먼저 이 인물에게 해당 자료와 관련된 "
        "질문을 하여 진술을 확인하세요.",
        "확보한 상담 연락 기록을 정유라에게 제시하고 "
        "당시 상담 경위에 관한 진술을 먼저 확인하세요.",
        "관련 수사 목표와 조사 조건을 확인하세요.",
    }

    def assert_public_action(action):
        # Reject any unexpected private fields.
        assert set(action) == {
            "actionId", "available", "reason",
        }

        assert isinstance(action["actionId"], str)
        assert isinstance(action["available"], bool)

        if action["available"]:
            assert action["reason"] is None
        else:
            # Only approved player-facing messages are allowed.
            assert action["reason"] in allowed_reasons

    for location in payload["locations"]:
        assert set(location) == {
            "id", "accessible", "actions", "subspaces",
        }

        for action in location["actions"]:
            assert_public_action(action)

        for subspace in location["subspaces"]:
            assert set(subspace) == {
                "id", "accessible", "actions",
            }

            for action in subspace["actions"]:
                assert_public_action(action)


def test_npc_action_contract_is_separate_and_public(runtime):
    _, _, repository, sid, _ = runtime
    before = repository.load_state(sid)
    before_selection = repository.load_selection(sid)

    response = get_npc_actions(runtime)

    assert response.status_code == 200
    payload = response.json()

    assert set(payload) == {
        "currentChapter", "revision", "selectedNpc", "actions",
    }
    assert payload["selectedNpc"] not in {
        "C05", "C09", "C04", "C06",
    }
    assert {
        (item["npcId"], item["actionId"])
        for item in payload["actions"]
    } == {
        ("C05", "inspect-e15-a"),
        ("C09", "inspect-e16-a"),
        ("C04", "inspect-e22-a"),
        ("C06", "inspect-e28-a"),
    }
    for item in payload["actions"]:
        assert set(item) == {
            "actionId", "npcId", "available", "acquired",
            "needsDialogue", "selectedNpcMatches", "chapterMatches",
            "reason",
        }
        assert item["available"] is False
        assert item["acquired"] is False
        assert item["selectedNpcMatches"] is False
        assert "evidence" not in item
        assert "flag" not in item
        assert "card" not in item

    assert repository.load_state(sid) == before
    assert repository.load_selection(sid) == before_selection


def test_npc_action_positive_and_acquired_state(runtime):
    app, client, repository, sid, _ = runtime

    state = repository.load_state(sid)
    updated = GameState.model_validate({
        **state.model_dump(),
        "unlocked_characters": [
            *state.unlocked_characters,
            "C04",
        ],
        "revision": state.revision + 1,
    })
    repository.commit_state(expected_state=state, updated_state=updated)
    app.state.approved_investigation_actions |= frozenset({
        "inspect-e22-a",
    })
    app.state.approved_acquisition_routes["E22"] = proposed_routes(
        "E22", "CH03"
    )

    selected = client.post(
        f"/api/games/{sid}/characters/C04/select"
    )
    assert selected.status_code == 200

    response = get_npc_actions(runtime)
    assert response.status_code == 200
    item = next(
        item for item in response.json()["actions"]
        if item["actionId"] == "inspect-e22-a"
    )
    assert item["available"] is True
    assert item["acquired"] is False
    assert item["selectedNpcMatches"] is True
    assert item["chapterMatches"] is True
    assert item["reason"] is None

    collected = perform(runtime, "inspect-e22-a")
    assert collected.status_code == 200

    after = get_npc_actions(runtime)
    assert after.status_code == 200
    item = next(
        item for item in after.json()["actions"]
        if item["actionId"] == "inspect-e22-a"
    )
    assert item["available"] is False
    assert item["acquired"] is True
    assert item["reason"] == "이미 확보한 자료입니다."


def test_npc_action_other_session_denied(runtime):
    _, _, repository, sid, _ = runtime
    before = repository.load_state(sid)

    app, _, _, _, _ = runtime
    with TestClient(app) as outsider:
        created = outsider.post("/api/games")
        assert created.status_code == 201
        response = outsider.get(
            f"/api/games/{sid}/npc-actions"
        )

    assert response.status_code == 404
    assert repository.load_state(sid) == before


def test_location_exact_action_mapping(runtime):
    response = get_locations(runtime)

    assert response.status_code == 200

    actual = {}

    for location in response.json()["locations"]:
        actual[location["id"]] = {
            item["actionId"]
            for item in location["actions"]
        }

        for subspace in location["subspaces"]:
            actual[subspace["id"]] = {
                item["actionId"]
                for item in subspace["actions"]
            }

    assert actual == {
        "lobby": {"inspect-e24-a"},
        "desk": {"inspect-e19-a"},
        "corridor": set(),
        "stairs": {"inspect-sensor-record"},
        "records": {"inspect-e13-a", "inspect-e27-a"},
        "admin": {"inspect-e14-a", "inspect-e18-a"},
        "office": {"inspect-e20-a", "inspect-e26-a", "inspect-e29-a"},
        "security": {
            "inspect-e21-a",
            "inspect-emergency-door-record",
            "inspect-e25-b",
        },
        "exit": set(),
        "album": {"inspect-e11-a"},
        "student": {"inspect-e12-a"},
        "counsel": set(),
    }


def test_location_unmapped_actions_not_exposed(runtime):
    from crimescene.api.investigation_http import (
        ACTION_CANDIDATES,
    )

    app, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    app.state.approved_investigation_actions |= frozenset({
        "inspect-e15-a",
        "inspect-e16-a",
        "inspect-e28-a",
    })

    response = get_locations(runtime)

    assert response.status_code == 200

    exposed = set(location_actions(response.json()))

    assert len(exposed) == 15
    assert exposed.issubset(ACTION_CANDIDATES)

    hidden = set(ACTION_CANDIDATES) - exposed

    assert {
        "inspect-e15-a",
        "inspect-e16-a",
        "inspect-e28-a",
    }.issubset(hidden)

    for action_id in hidden:
        assert action_id not in response.text

    assert repository.load_state(sid) == before


def test_location_other_chapter_actions_unavailable(runtime):
    from crimescene.api.investigation_http import (
        ACTION_CANDIDATES,
    )

    app, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    app.state.approved_investigation_actions = frozenset(
        action_id
        for action_id, candidate in ACTION_CANDIDATES.items()
        if candidate.chapter != before.current_chapter
    )

    response = get_locations(runtime)

    assert response.status_code == 200

    actions = location_actions(response.json())

    assert not any(actions.values())

    assert repository.load_state(sid) == before


def test_location_django_prerequisite_enforced(runtime):
    _, _, repository, sid, settings = runtime

    settings["django_prerequisites"] = ["E22"]

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 200

    actions = location_actions(response.json())

    assert actions["inspect-sensor-record"] is False

    assert repository.load_state(sid) == before


def test_location_repeated_get_is_read_only(runtime):
    _, _, repository, sid, _ = runtime

    before = repository.load_state(sid)
    selection_before = repository.load_selection(sid)

    first = get_locations(runtime)
    second = get_locations(runtime)

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json() == second.json()

    assert repository.load_state(sid) == before
    assert repository.load_selection(sid) == selection_before


# Issue #273 - Investigation location regression


@pytest.fixture
def security_runtime(runtime):
    """Enable E21 in an isolated investigation runtime."""
    app, _, repository, sid, _ = runtime

    app.state.approved_acquisition_routes = {
        **app.state.approved_acquisition_routes,
        "E21": proposed_routes("E21", "CH03"),
    }

    app.state.approved_investigation_actions |= frozenset({
        "inspect-e21-a",
    })

    state = repository.load_state(sid)

    updated = GameState.model_validate({
        **state.model_dump(),
        "evidence": {},
        "score": 0,
        "revision": state.revision + 1,
    })

    repository.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    return runtime


def security_actions(runtime):
    response = get_locations(runtime)
    assert response.status_code == 200

    security = next(
        item
        for item in response.json()["locations"]
        if item["id"] == "security"
    )

    return {
        item["actionId"]: item["available"]
        for item in security["actions"]
    }


def test_issue273_security_action_independent_flow(security_runtime):
    runtime = security_runtime
    _, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    assert security_actions(runtime) == {
        "inspect-e21-a": True,
        "inspect-emergency-door-record": False,
        "inspect-e25-b": False,
    }

    denied = perform(runtime, "inspect-emergency-door-record")
    assert denied.status_code == 403
    assert repository.load_state(sid) == before

    denied = perform(runtime, "inspect-sensor-record")
    assert denied.status_code == 403
    assert repository.load_state(sid) == before

    card = perform(runtime, "inspect-e21-a")

    assert card.status_code == 200
    assert card.json()["evidenceId"] == "E21"
    assert card.json()["created"] is True
    assert card.json()["score"] == PROPOSED_SCORES["E21"]
    assert card.json()["revision"] == before.revision + 1

    assert security_actions(runtime) == {
        "inspect-e21-a": True,
        "inspect-emergency-door-record": False,
        "inspect-e25-b": False,
    }

    locations = get_locations(runtime)
    assert locations.status_code == 200
    assert location_actions(
        locations.json()
    )["inspect-sensor-record"] is True

    sensor = perform(runtime, "inspect-sensor-record")

    assert sensor.status_code == 200
    assert sensor.json()["evidenceId"] == "E23"
    assert sensor.json()["created"] is True

    assert security_actions(runtime) == {
        "inspect-e21-a": True,
        "inspect-emergency-door-record": True,
        "inspect-e25-b": False,
    }

    door = perform(runtime, "inspect-emergency-door-record")

    assert door.status_code == 200
    assert door.json()["evidenceId"] == "E25"
    assert door.json()["created"] is True

    after = repository.load_state(sid)

    assert set(after.evidence) == {"E21", "E23", "E25"}
    assert after.score == sum(
        PROPOSED_SCORES[eid]
        for eid in ("E21", "E23", "E25")
    )
    assert after.revision == before.revision + 3

    assert {
        "ACT_CARD_OPERATION_VERIFIED",
        "ACT_SENSOR_RECORD_INSPECTED",
        "ACT_EMERGENCY_DOOR_RECORD_INSPECTED",
    }.issubset(after.flags)


@pytest.mark.parametrize(
    "action_id",
    ["inspect-e21-a", "inspect-emergency-door-record"],
)
def test_issue273_security_duplicate_no_mutation(
    security_runtime,
    action_id,
):
    runtime = security_runtime
    _, _, repository, sid, _ = runtime

    for action in (
        "inspect-e21-a",
        "inspect-sensor-record",
        "inspect-emergency-door-record",
    ):
        assert perform(runtime, action).status_code == 200

    before = repository.load_state(sid)

    duplicate = perform(runtime, action_id)

    assert duplicate.status_code == 200
    assert duplicate.json()["created"] is False
    assert duplicate.json()["score"] == before.score
    assert duplicate.json()["revision"] == before.revision
    assert repository.load_state(sid) == before


@pytest.mark.parametrize("chapter", ["CH01", "CH02"])
def test_issue273_e21_denied_before_ch03(
    security_runtime,
    chapter,
):
    runtime = security_runtime
    _, _, repository, sid, _ = runtime

    state = repository.load_state(sid)

    updated = GameState.model_validate({
        **state.model_dump(),
        "current_chapter": chapter,
        "unlocked_chapters": ["CH00", "CH01", chapter]
        if chapter != "CH01"
        else ["CH00", "CH01"],
        "revision": state.revision + 1,
    })

    repository.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    before = repository.load_state(sid)

    assert security_actions(runtime)["inspect-e21-a"] is False

    response = perform(runtime, "inspect-e21-a")

    assert response.status_code == 403
    assert repository.load_state(sid) == before


@pytest.mark.parametrize("prerequisite", ["E21", "E22"])
def test_issue273_sensor_alternative_prerequisite(
    security_runtime,
    prerequisite,
):
    runtime = security_runtime
    _, _, repository, sid, _ = runtime

    state = repository.load_state(sid)

    updated = GameState.model_validate({
        **state.model_dump(),
        "evidence": {
            prerequisite: {"stage": "found"},
        },
        "score": PROPOSED_SCORES[prerequisite],
        "revision": state.revision + 1,
    })

    repository.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    response = get_locations(runtime)

    assert response.status_code == 200
    assert location_actions(
        response.json()
    )["inspect-sensor-record"] is True

    collected = perform(runtime, "inspect-sensor-record")

    assert collected.status_code == 200
    assert collected.json()["evidenceId"] == "E23"
    assert collected.json()["created"] is True


def test_issue273_sensor_denied_without_prerequisite(
    security_runtime,
):
    runtime = security_runtime
    _, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    response = get_locations(runtime)

    assert response.status_code == 200
    assert location_actions(
        response.json()
    )["inspect-sensor-record"] is False

    denied = perform(runtime, "inspect-sensor-record")

    assert denied.status_code == 403
    assert repository.load_state(sid) == before


def test_issue273_public_actions_are_unique(runtime):
    response = get_locations(runtime)

    assert response.status_code == 200

    action_ids = []

    for location in response.json()["locations"]:
        action_ids.extend(
            item["actionId"]
            for item in location["actions"]
        )

        for subspace in location["subspaces"]:
            action_ids.extend(
                item["actionId"]
                for item in subspace["actions"]
            )

    assert len(action_ids) == 15
    assert len(set(action_ids)) == 15
    assert action_ids.count("inspect-e18-a") == 1
    assert action_ids.count("inspect-e21-a") == 1
    assert action_ids.count("inspect-emergency-door-record") == 1


def test_new_location_actions_follow_approved_routes(runtime):
    app, _, repository, sid, _ = runtime

    app.state.approved_acquisition_routes = {
        **app.state.approved_acquisition_routes,
        "E24": proposed_routes("E24", "CH03"),
    }

    app.state.approved_investigation_actions |= frozenset({
        "inspect-e24-a",
        "inspect-e25-b",
    })

    before = repository.load_state(sid)

    response = get_locations(runtime)
    assert response.status_code == 200

    actions = location_actions(response.json())

    assert actions["inspect-e24-a"] is False
    assert actions["inspect-e25-b"] is True
    assert repository.load_state(sid) == before

    assert perform(runtime, "inspect-sensor-record").status_code == 200

    response = get_locations(runtime)
    assert response.status_code == 200
    assert location_actions(response.json())["inspect-e24-a"] is True

    response = perform(runtime, "inspect-e24-a")
    assert response.status_code == 200
    assert response.json()["evidenceId"] == "E24"

    response = perform(runtime, "inspect-e25-b")
    assert response.status_code == 200
    assert response.json()["evidenceId"] == "E25"

    after = repository.load_state(sid)

    assert {"E23", "E24", "E25"}.issubset(after.evidence)
    assert after.revision == before.revision + 3


def test_legacy_availability_matches_inspection(runtime):
    from crimescene.api.expanded_acquisition_runtime import (
        build_legacy_acquisition_candidate,
    )
    from crimescene.scenario.acquisition_policy import AcquisitionPolicy

    app, client, repository, sid, settings = runtime

    before = repository.load_state(sid)
    selection = repository.load_selection(sid)

    assert selection is not None
    active_npc = selection[0]

    def policy(eid, prerequisites, presentations):
        return AcquisitionPolicy.model_validate(
            build_legacy_acquisition_candidate(
                eid,
                {
                    "origin": "case001_v7_1",
                    "legacy_rule": {
                        "holder": active_npc,
                        "prerequisites": prerequisites,
                        "presentation": presentations,
                    },
                },
            )
        )

    app.state.approved_acquisition_routes = {
        **app.state.approved_acquisition_routes,
        "E01": policy("E01", [], []),
        "E04": policy("E04", ["E01"], [f"{active_npc}:E01"]),
    }

    url = f"/api/games/{sid}/legacy-evidence"

    response = client.get(url)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    assert response.json() == {
        "revision": before.revision,
        "items": [{"evidenceId": "E01"}],
    }

    assert repository.load_state(sid) == before
    assert repository.load_selection(sid) == selection

    response = client.post(
        f"{url}/E01/inspect",
        json={"expectedRevision": before.revision},
    )

    assert response.status_code == 200

    settings["django_prerequisites"] = ["E01"]

    collected = repository.load_state(sid)

    response = client.get(url)
    assert response.status_code == 200
    assert response.json()["items"] == []

    response = client.get(
        url,
        params={"presentedEvidenceIds": "E01"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "revision": collected.revision,
        "items": [],
    }

    assert repository.load_state(sid) == collected

    spoof = client.post(
        f"{url}/E04/inspect",
        json={
            "expectedRevision": collected.revision,
            "presentedEvidenceIds": ["E01"],
        },
    )
    assert spoof.status_code == 403
    assert repository.load_state(sid) == collected

    # A draft/query parameter cannot create presentation history. Simulate
    # the actual NPC chat transaction recording E01 before checking E04.
    presented = GameState.model_validate({
        **collected.model_dump(),
        "presented": {
            **collected.presented,
            active_npc: ["E01"],
        },
        "revision": collected.revision + 1,
    })
    collected = repository.commit_state(
        expected_state=collected,
        updated_state=presented,
    )

    response = client.get(url)
    assert response.status_code == 200
    assert response.json() == {
        "revision": collected.revision,
        "items": [{"evidenceId": "E04"}],
    }

    response = client.post(
        f"{url}/E04/inspect",
        json={
            "expectedRevision": collected.revision,
            "presentedEvidenceIds": ["E01"],
        },
    )

    assert response.status_code == 200
    assert response.json()["evidenceId"] == "E04"

    assert client.get(url).json()["items"] == []

    duplicate_before = repository.load_state(sid)
    duplicate = client.post(
        f"{url}/E04/inspect",
        json={
            "expectedRevision": duplicate_before.revision,
            "presentedEvidenceIds": ["E01"],
        },
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["created"] is False
    assert repository.load_state(sid) == duplicate_before


def test_legacy_multi_step_contracts_require_recorded_presentations(runtime):
    """Legacy E03/E06 must use server presentation history, not draft chips."""
    from crimescene.api.expanded_acquisition_runtime import (
        build_legacy_acquisition_candidate,
    )
    from crimescene.scenario.acquisition_policy import AcquisitionPolicy

    app, client, repository, sid, settings = runtime
    active_npc = repository.load_selection(sid)[0]

    def policy(eid, prerequisites, presentations):
        return AcquisitionPolicy.model_validate(
            build_legacy_acquisition_candidate(
                eid,
                {
                    "origin": "case001_v7_1",
                    "legacy_rule": {
                        "holder": active_npc,
                        "prerequisites": prerequisites,
                        "presentation": presentations,
                    },
                },
            )
        )

    app.state.approved_acquisition_routes = {
        "E03": policy("E03", ["E02"], [f"{active_npc}:E02"]),
        "E06": policy(
            "E06",
            ["E03", "E04", "E05"],
            [f"{active_npc}:E04", f"{active_npc}:E05"],
        ),
    }
    url = f"/api/games/{sid}/legacy-evidence"

    state = repository.load_state(sid)
    state = repository.commit_state(
        expected_state=state,
        updated_state=GameState.model_validate({
            **state.model_dump(),
            "evidence": {
                **state.evidence,
                "E02": {"stage": "found"},
            },
            "score": state.score + app.state.dialogue_resources.evidence_rules["E02"].score,
            "revision": state.revision + 1,
        }),
    )
    settings["django_prerequisites"] = ["E02"]

    # A draft attachment in POST must not satisfy E02 presentation.
    response = client.post(
        f"{url}/E03/inspect",
        json={
            "expectedRevision": state.revision,
            "presentedEvidenceIds": ["E02"],
        },
    )
    assert response.status_code == 403
    assert client.get(url).json()["items"] == []

    state = repository.commit_state(
        expected_state=state,
        updated_state=GameState.model_validate({
            **state.model_dump(),
            "presented": {**state.presented, active_npc: ["E02"]},
            "revision": state.revision + 1,
        }),
    )
    assert client.get(url).json()["items"] == [{"evidenceId": "E03"}]
    assert repository.load_state(sid) == state

    response = client.post(
        f"{url}/E03/inspect",
        json={
            "expectedRevision": state.revision,
            "presentedEvidenceIds": ["E02"],
        },
    )
    assert response.status_code == 200, response.text
    state = repository.load_state(sid)

    # E06 requires all three pieces of evidence, but only E04/E05 are
    # presentations. One missing presentation must keep it unavailable.
    state = repository.commit_state(
        expected_state=state,
        updated_state=GameState.model_validate({
            **state.model_dump(),
            "evidence": {
                **state.evidence,
                "E04": {"stage": "found"},
                "E05": {"stage": "found"},
            },
            "score": state.score
            + app.state.dialogue_resources.evidence_rules["E04"].score
            + app.state.dialogue_resources.evidence_rules["E05"].score,
            "presented": {**state.presented, active_npc: ["E02", "E04"]},
            "revision": state.revision + 1,
        }),
    )
    settings["django_prerequisites"] = ["E03", "E04", "E05"]

    assert client.get(url).json()["items"] == []
    response = client.post(
        f"{url}/E06/inspect",
        json={
            "expectedRevision": state.revision,
            "presentedEvidenceIds": ["E04", "E05"],
        },
    )
    assert response.status_code == 403

    state = repository.commit_state(
        expected_state=state,
        updated_state=GameState.model_validate({
            **state.model_dump(),
            "presented": {**state.presented, active_npc: ["E02", "E04", "E05"]},
            "revision": state.revision + 1,
        }),
    )
    assert client.get(url).json()["items"] == [{"evidenceId": "E06"}]

    response = client.post(
        f"{url}/E06/inspect",
        json={
            "expectedRevision": state.revision,
            "presentedEvidenceIds": ["E04", "E05"],
        },
    )
    assert response.status_code == 200
    assert response.json()["evidenceId"] == "E06"


def test_legacy_inspection_stale_revision_is_read_only(runtime):
    from crimescene.api.expanded_acquisition_runtime import (
        build_legacy_acquisition_candidate,
    )
    from crimescene.scenario.acquisition_policy import AcquisitionPolicy

    app, client, repository, sid, _ = runtime
    active_npc = repository.load_selection(sid)[0]
    app.state.approved_acquisition_routes = {
        "E01": AcquisitionPolicy.model_validate(
            build_legacy_acquisition_candidate(
                "E01",
                {
                    "origin": "case001_v7_1",
                    "legacy_rule": {
                        "holder": active_npc,
                        "prerequisites": [],
                        "presentation": [],
                    },
                },
            )
        ),
    }

    before = repository.load_state(sid)
    stale = client.post(
        f"/api/games/{sid}/legacy-evidence/E01/inspect",
        json={"expectedRevision": before.revision - 1},
    )

    assert stale.status_code == 409
    assert repository.load_state(sid) == before


def test_legacy_availability_other_session_denied(runtime):
    app, _, repository, sid, _ = runtime

    before = repository.load_state(sid)

    with TestClient(app) as outsider:
        assert outsider.post("/api/games").status_code == 201

        response = outsider.get(
            f"/api/games/{sid}/legacy-evidence"
        )

        assert response.status_code == 404

    assert repository.load_state(sid) == before


def test_legacy_availability_unapproved_hidden(runtime):
    app, client, repository, sid, _ = runtime

    app.state.approved_acquisition_routes = {}

    before = repository.load_state(sid)

    response = client.get(
        f"/api/games/{sid}/legacy-evidence"
    )

    assert response.status_code == 200
    assert response.json()["items"] == []
    assert repository.load_state(sid) == before


def test_legacy_availability_duplicate_input_denied(runtime):
    _, client, repository, sid, _ = runtime

    before = repository.load_state(sid)

    response = client.get(
        f"/api/games/{sid}/legacy-evidence",
        params=[
            ("presentedEvidenceIds", "E01"),
            ("presentedEvidenceIds", "E01"),
        ],
    )

    assert response.status_code == 422
    assert repository.load_state(sid) == before


@pytest.mark.parametrize(
    "chapter,evidence_ids,presented,completed,allowed",
    [
        ("CH01", ["E14", "E16"], True, True, False),
        ("CH02", ["E14"], True, True, False),
        ("CH02", ["E16"], False, True, False),
        ("CH02", ["E14", "E16"], False, True, False),
        ("CH02", ["E14", "E16"], True, False, False),
        ("CH02", ["E14", "E16"], True, True, True),
    ],
)
def test_e18_admin_location_requirements(
    runtime, chapter, evidence_ids, presented, completed, allowed
):
    app, _, repository, sid, settings = runtime

    app.state.approved_investigation_actions = frozenset({
        "inspect-e18-a",
    })
    app.state.approved_acquisition_routes = {
        "E18": proposed_routes("E18", "CH02"),
    }

    settings["scene_chapter"] = "CH02"
    settings["django_prerequisites"] = ["E14", "E16"]

    state = repository.load_state(sid)
    rules = app.state.dialogue_resources.evidence_rules

    flags = set(state.flags) - {"ACT_SC0203_COMPLETED"}
    if completed:
        flags.add("ACT_SC0203_COMPLETED")

    updated = GameState.model_validate({
        **state.model_dump(),
        "current_chapter": chapter,
        "unlocked_chapters": sorted({"CH00", "CH01", chapter}),
        "evidence": {
            eid: {"stage": "found"} for eid in evidence_ids
        },
        "presented": {"C08": ["E14"]} if presented else {},
        "flags": sorted(flags),
        "score": sum(rules[eid].score for eid in evidence_ids),
        "revision": state.revision + 1,
    })

    repository.commit_state(
        expected_state=state,
        updated_state=updated,
    )

    before = repository.load_state(sid)
    response = get_locations(runtime)

    assert response.status_code == 200

    records = next(
        item for item in response.json()["locations"]
        if item["id"] == "records"
    )
    admin = next(
        item for item in records["subspaces"]
        if item["id"] == "admin"
    )

    assert not any(
        item["actionId"] == "inspect-e18-a"
        for item in records["actions"]
    )

    actions = {
        item["actionId"]: item["available"]
        for item in admin["actions"]
    }

    assert actions["inspect-e18-a"] is allowed
    assert repository.load_state(sid) == before

    result = perform(runtime, "inspect-e18-a")

    if allowed:
        assert result.status_code == 200
        assert result.json()["evidenceId"] == "E18"
        assert "E18" in repository.load_state(sid).evidence
    else:
        assert result.status_code == 403
        assert repository.load_state(sid) == before
