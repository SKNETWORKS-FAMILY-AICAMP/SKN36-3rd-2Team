"""이슈 #212 - 현장 조사 및 챕터 진행 통합 테스트."""

from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from crimescene.api.app import create_app
from crimescene.api.django_content_client import DjangoContentClient
from crimescene.api.expanded_chapter_runtime import (
    build_expanded_chapter_rules,
)
from crimescene.api.investigation_http import ACTION_CANDIDATES
from crimescene.scenario.content_compiler import (
    PROPOSED_SCORES,
    proposed_routes,
)
from crimescene.scenario.schemas.evidence import EvidenceRule
from crimescene.trigger.atomic_dialogue import SQLiteCase001Repository


CH01_ACTIONS = (
    ("inspect-e11-a", "E11"),
    ("inspect-e19-a", "E19"),
    ("inspect-e20-a", "E20"),
)

CH02_ACTIONS = (
    ("inspect-e12-a", "E12"),
    ("inspect-e13-a", "E13"),
    ("inspect-e14-a", "E14"),
)

CH03_ACTIONS = (
    ("inspect-e21-a", "E21"),
    ("inspect-sensor-record", "E23"),
    ("inspect-emergency-door-record", "E25"),
)

CHAPTER_ACTIONS = {
    "CH01": CH01_ACTIONS,
    "CH02": CH02_ACTIONS,
    "CH03": CH03_ACTIONS,
}

ALL_ACTIONS = (
    CH01_ACTIONS
    + CH02_ACTIONS
    + CH03_ACTIONS
)


@pytest.fixture
def runtime(tmp_path):
    """외부 승인 서비스만 모의 처리하는 독립 실행 환경."""

    repository = SQLiteCase001Repository(
        tmp_path / "day9-progression.sqlite3"
    )

    app = create_app(
        repository,
        session_secret="day9-progression-" + "x" * 40,
    )

    app.state.content_version = "case001_1120"
    app.state.chapter_unlock_rules = (
        build_expanded_chapter_rules()
    )

    scores = dict(zip(
        [f"E{i:02d}" for i in range(1, 11)],
        [1, 2, 3, 2, 3, 3, 2, 2, 1, 2],
        strict=True,
    ))

    scores.update(PROPOSED_SCORES)

    rules = {
        eid: EvidenceRule(
            name=f"테스트 증거 {eid}",
            score=score,
            holder="C01",
            prerequisites=[],
            presentation=[],
            q=[],
        )
        for eid, score in scores.items()
    }

    app.state.dialogue_resources = SimpleNamespace(
        evidence_rules=rules,
    )

    actions = {
        action_id: ACTION_CANDIDATES[action_id]
        for action_id, _ in ALL_ACTIONS
    }

    # 테스트 전용 승인 설정이며 실제 공개 승인이 아니다.
    app.state.approved_investigation_actions = frozenset(
        actions
    )

    app.state.approved_acquisition_routes = {
        eid: proposed_routes(
            eid,
            actions[action_id].chapter,
        )
        for action_id, eid in ALL_ACTIONS
    }

    scene_chapters = {
        action.scene_id: action.chapter
        for action in actions.values()
    }

    evidence_prerequisites = {
        action.evidence_id: sorted(action.required_evidence)
        for action in actions.values()
    }

    settings = {
        "scene_approved": True,
        "evidence_approved": True,
    }

    def handler(request):
        parts = request.url.path.strip("/").split("/")

        # Support version-bound scene requests in puzzle tests.
        if "investigation-scenes" in parts:

            expected_prefix = [
                "api",
                "content",
                "internal",
                "cases",
                "CASE-001",
                "releases",
                getattr(
                    app.state,
                    "investigation_release_version",
                    None,
                ),
                "investigation-scenes",
            ]

            if parts[:-1] != expected_prefix:
                return httpx.Response(404)

            # Reuse the existing approved scene fixture.
            parts = [*parts[:5], "scenes", parts[-1]]

        if "scenes" in parts:
            index = parts.index("scenes")
            scene_id = parts[index + 1]

            if (
                not settings["scene_approved"]
                or scene_id not in scene_chapters
            ):
                return httpx.Response(404)

            return httpx.Response(
                200,
                json={
                    "scene_id": scene_id,
                    "chapter": scene_chapters[scene_id],
                    "title": "테스트 장면",
                    "scene_text": "테스트 조사 내용",
                },
            )

        if "evidence" in parts:
            index = parts.index("evidence")
            eid = parts[index + 1]

            if (
                not settings["evidence_approved"]
                or eid not in evidence_prerequisites
            ):
                return httpx.Response(404)

            return httpx.Response(
                200,
                json={
                    "evidence_id": eid,
                    "prerequisites": (
                        evidence_prerequisites[eid]
                    ),
                    "player_unlock_verification_required": True,
                },
            )

        return httpx.Response(404)

    django = DjangoContentClient(
        base_url="http://127.0.0.1:8002",
        token="x" * 40,
        transport=httpx.MockTransport(handler),
    )

    app.state.django_content_client = django

    try:
        with TestClient(app) as client:
            created = client.post("/api/games")

            assert created.status_code == 201

            sid = created.json()["sessionId"]

            # 게임 상태나 획득 증거를 DB에 직접 삽입하지 않는다.
            yield app, client, repository, sid, settings

    finally:
        django.close()


def get_state(runtime):
    _, _, repository, sid, _ = runtime
    return repository.load_state(sid)


def get_game(runtime):
    _, client, _, sid, _ = runtime

    response = client.get(f"/api/games/{sid}")

    assert response.status_code == 200, response.text

    return response.json()


def get_actions(runtime):
    _, client, _, sid, _ = runtime

    before = get_state(runtime)

    response = client.get(
        f"/api/games/{sid}/locations"
    )

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["revision"] == before.revision
    assert payload["currentChapter"] == before.current_chapter
    assert get_state(runtime) == before

    actions = {}

    for location in payload["locations"]:
        for item in location["actions"]:
            actions[item["actionId"]] = item["available"]

        for space in location["subspaces"]:
            for item in space["actions"]:
                actions[item["actionId"]] = item["available"]

    return actions


def advance(runtime, chapter, revision=None):
    _, client, _, sid, _ = runtime

    state = get_state(runtime)

    return client.post(
        f"/api/games/{sid}/chapter/advance",
        json={
            "expectedRevision": (
                state.revision
                if revision is None
                else revision
            ),
            "targetChapter": chapter,
        },
    )


def investigate(runtime, action_id, revision=None):
    _, client, _, sid, _ = runtime

    state = get_state(runtime)

    return client.post(
        f"/api/games/{sid}/investigations/{action_id}",
        json={
            "expectedRevision": (
                state.revision
                if revision is None
                else revision
            ),
        },
    )


def start_ch01(runtime):
    _, client, _, sid, _ = runtime

    completed = client.post(
        f"/api/games/{sid}/prologue/complete"
    )

    assert completed.status_code == 200, completed.text

    response = advance(runtime, "CH01")

    assert response.status_code == 200, response.text
    assert response.json()["currentChapter"] == "CH01"


def assert_game_consistency(runtime):
    _, _, repository, sid, _ = runtime

    state = get_state(runtime)
    game = get_game(runtime)

    assert game["sessionId"] == sid
    assert game["revision"] == state.revision
    assert game["currentChapter"] == state.current_chapter
    assert game["collection"]["score"] == state.score

    assert game["unlockedChapters"] == (
        state.unlocked_chapters
    )

    assert game["unlockedCharacters"] == (
        state.unlocked_characters
    )

    assert repository.load_selection(sid) == (
        game["activeCharacterId"],
        state.revision,
    )


def collect_action(runtime, action_id, eid):
    before = get_state(runtime)

    actions = get_actions(runtime)

    assert actions[action_id] is True

    response = investigate(runtime, action_id)

    assert response.status_code == 200, response.text

    result = response.json()
    after = get_state(runtime)

    assert result["evidenceId"] == eid
    assert result["created"] is True
    assert result["revision"] == before.revision + 1
    assert result["score"] == after.score

    assert set(after.evidence) == (
        set(before.evidence) | {eid}
    )

    assert after.score == (
        before.score + PROPOSED_SCORES[eid]
    )

    assert after.revision == result["revision"]

    assert_game_consistency(runtime)


def prepare_branches(runtime):
    start_ch01(runtime)

    for action_id, eid in CH01_ACTIONS:
        collect_action(runtime, action_id, eid)


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("CH02", "CH03"),
        ("CH03", "CH02"),
    ],
)
def test_day9_investigation_branch_flow(
    runtime,
    first,
    second,
):
    """실제 HTTP 요청을 통한 초기 조사 및 양방향 분기 진행."""

    prepare_branches(runtime)

    for chapter in (first, second):
        before = get_state(runtime)

        response = advance(runtime, chapter)

        assert response.status_code == 200, response.text

        result = response.json()

        assert result["currentChapter"] == chapter
        assert result["revision"] == before.revision + 1

        assert {
            "type": "CHAPTER_CHANGED",
            "chapter": chapter,
        } in result["events"]

        actions = get_actions(runtime)

        # 현재 챕터가 아닌 조사 Action은 활성화하지 않는다.
        for action_id, _ in ALL_ACTIONS:
            candidate = ACTION_CANDIDATES[action_id]

            if candidate.chapter != chapter:
                assert actions[action_id] is False

        for action_id, eid in CHAPTER_ACTIONS[chapter]:
            collect_action(runtime, action_id, eid)

    state = get_state(runtime)

    assert set(state.evidence) == {
        eid for _, eid in ALL_ACTIONS
    }

    assert state.score == sum(
        PROPOSED_SCORES[eid]
        for _, eid in ALL_ACTIONS
    )

    assert state.score == 17

    assert set(state.unlocked_chapters) == {
        "CH00", "CH01", "CH02", "CH03",
    }

    # 이미 해금된 분기로 재방문한다.
    response = advance(runtime, first)

    assert response.status_code == 200, response.text

    revisited = get_state(runtime)

    assert revisited.current_chapter == first
    assert revisited.score == state.score
    assert revisited.evidence == state.evidence
    assert revisited.revision == state.revision + 1

    assert advance(runtime, second).status_code == 200

    # 최종 챕터의 조건이 충족되지 않았다.
    before = get_state(runtime)

    assert advance(runtime, "CH04").status_code == 409
    assert get_state(runtime) == before

    assert_game_consistency(runtime)


def test_day9_investigation_prerequisite_rollback(runtime):
    """챕터 및 선행 증거 조건 미충족 시 상태를 변경하지 않는다."""

    start_ch01(runtime)

    before = get_state(runtime)

    assert advance(runtime, "CH02").status_code == 409
    assert advance(runtime, "CH03").status_code == 409

    actions = get_actions(runtime)

    assert actions["inspect-e20-a"] is False

    assert investigate(
        runtime, "inspect-e20-a"
    ).status_code == 403

    assert investigate(
        runtime, "inspect-e12-a"
    ).status_code == 403

    assert get_state(runtime) == before

    collect_action(runtime, "inspect-e19-a", "E19")

    assert get_actions(runtime)["inspect-e20-a"] is True


def test_day9_investigation_duplicate_and_stale(runtime):
    """중복 획득 및 이전 상태 버전의 요청을 검증한다."""

    start_ch01(runtime)

    before = get_state(runtime)

    collect_action(runtime, "inspect-e11-a", "E11")

    after = get_state(runtime)

    repeated = investigate(runtime, "inspect-e11-a")

    assert repeated.status_code == 200
    assert repeated.json()["created"] is False
    assert repeated.json()["revision"] == after.revision

    stale = investigate(
        runtime,
        "inspect-e11-a",
        revision=before.revision,
    )

    assert stale.status_code == 409
    assert get_state(runtime) == after


def test_day9_investigation_session_restore(runtime):
    """HTTP 클라이언트 재생성 이후 게임 진행 정보를 복원한다."""

    app, client, repository, sid, _ = runtime

    prepare_branches(runtime)

    assert advance(runtime, "CH03").status_code == 200

    collect_action(runtime, "inspect-e21-a", "E21")

    before = get_state(runtime)

    with TestClient(app) as resumed:
        resumed.cookies.update(client.cookies)

        response = resumed.get(f"/api/games/{sid}")

        assert response.status_code == 200, response.text

        payload = response.json()

        assert payload["revision"] == before.revision
        assert payload["currentChapter"] == "CH03"
        assert payload["collection"]["score"] == before.score

        evidence = resumed.get(
            f"/api/games/{sid}/evidence"
        )

        assert evidence.status_code == 200

        collected = {
            item["evidenceId"]
            for item in evidence.json()["items"]
        }

        assert collected == set(before.evidence)

        locations = resumed.get(
            f"/api/games/{sid}/locations"
        )

        assert locations.status_code == 200
        assert locations.json()["revision"] == before.revision

    assert repository.load_state(sid) == before


def test_day9_investigation_npc_access(runtime):
    """CH01 진입 이후 NPC 10명을 모두 선택할 수 있다."""

    _, client, repository, sid, _ = runtime

    npc_ids = [
        f"C{i:02d}" for i in range(1, 11)
    ]

    # CH00에서는 기존 초기 상태를 유지한다.
    assert get_game(runtime)["unlockedCharacters"] == ["C01"]

    before = get_state(runtime)

    denied = client.post(
        f"/api/games/{sid}/characters/C02/select"
    )

    assert denied.status_code == 409
    assert get_state(runtime) == before

    start_ch01(runtime)

    assert get_game(runtime)["unlockedCharacters"] == npc_ids

    for npc_id in npc_ids:
        response = client.post(
            f"/api/games/{sid}/characters/{npc_id}/select"
        )

        assert response.status_code == 200, response.text

        payload = response.json()

        assert payload["activeCharacterId"] == npc_id
        assert payload["unlockedCharacters"] == npc_ids

        assert_game_consistency(runtime)

    before = get_state(runtime)

    invalid = client.post(
        f"/api/games/{sid}/characters/C99/select"
    )

    assert invalid.status_code == 422
    assert get_state(runtime) == before


def test_expanded_npc_publication_events(runtime):
    """최초 공개 이벤트는 한 번만 발생한다."""

    _, client, _, sid, _ = runtime

    completed = client.post(
        f"/api/games/{sid}/prologue/complete"
    )

    assert completed.status_code == 200

    before = get_state(runtime)

    response = advance(runtime, "CH01")

    assert response.status_code == 200, response.text

    payload = response.json()

    expected_npcs = [
        f"C{i:02d}" for i in range(1, 11)
    ]

    assert payload["unlockedCharacters"] == expected_npcs
    assert payload["revision"] == before.revision + 1

    events = [
        event for event in payload["events"]
        if event["type"] == "NPC_UNLOCKED"
    ]

    assert events == [
        {
            "type": "NPC_UNLOCKED",
            "characterId": npc_id,
        }
        for npc_id in expected_npcs[1:]
    ]

    after = get_state(runtime)

    assert after.evidence == before.evidence
    assert after.flags == before.flags
    assert after.presented == before.presented
    assert after.document_grants == before.document_grants
    assert after.disclosed_cards == before.disclosed_cards
    assert after.score == before.score

    # 같은 챕터의 중복 진입을 차단한다.
    duplicate = advance(runtime, "CH01")

    assert duplicate.status_code == 409
    assert get_state(runtime) == after

    for action_id, eid in CH01_ACTIONS:
        collect_action(runtime, action_id, eid)

    for chapter in ("CH02", "CH03", "CH02", "CH03"):
        response = advance(runtime, chapter)

        assert response.status_code == 200, response.text

        payload = response.json()

        assert payload["unlockedCharacters"] == expected_npcs

        assert not any(
            event["type"] == "NPC_UNLOCKED"
            for event in payload["events"]
        )

        assert_game_consistency(runtime)


@pytest.mark.parametrize(
    "evidence_id",
    ["E15", "E28", "E30"],
)
def test_expanded_npc_access_does_not_grant_evidence(
    runtime,
    evidence_id,
):
    """NPC 공개 이후에도 미수집 증거 제시는 차단한다."""

    _, client, repository, sid, _ = runtime

    start_ch01(runtime)

    selected = client.post(
        f"/api/games/{sid}/characters/C05/select"
    )

    assert selected.status_code == 200

    before = get_state(runtime)
    selection = repository.load_selection(sid)

    assert evidence_id not in before.evidence

    response = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "이 자료에 대해 설명해 주세요.",
            "presentedEvidenceId": evidence_id,
        },
    )

    assert response.status_code == 403, response.text
    assert get_state(runtime) == before
    assert repository.load_selection(sid) == selection

    evidence = client.get(
        f"/api/games/{sid}/evidence"
    )

    assert evidence.status_code == 200
    assert evidence.json()["collectedCount"] == 0

    assert evidence_id not in {
        item["evidenceId"]
        for item in evidence.json()["items"]
    }


def test_expanded_npc_access_existing_session(runtime):
    """기존 확장판 세션의 챕터 전환 시 공개 상태를 정상화한다."""

    from crimescene.scenario.schemas.game_state import GameState

    _, _, repository, sid, _ = runtime

    prepare_branches(runtime)

    current = get_state(runtime)

    # 수정 이전에 저장된 확장판 세션을 재현한다.
    old_state = GameState.model_validate({
        **current.model_dump(),
        "unlocked_characters": ["C01"],
        "revision": current.revision + 1,
    })

    repository.commit_state(
        expected_state=current,
        updated_state=old_state,
    )

    assert get_game(runtime)["unlockedCharacters"] == ["C01"]

    response = advance(runtime, "CH02")

    assert response.status_code == 200, response.text

    payload = response.json()
    after = get_state(runtime)

    assert payload["unlockedCharacters"] == [
        f"C{i:02d}" for i in range(1, 11)
    ]

    assert after.evidence == old_state.evidence
    assert after.score == old_state.score
    assert after.flags == old_state.flags
    assert after.presented == old_state.presented
    assert after.document_grants == old_state.document_grants

    assert after.revision == old_state.revision + 1

    assert len([
        event for event in payload["events"]
        if event["type"] == "NPC_UNLOCKED"
    ]) == 9

    assert_game_consistency(runtime)


def test_day9_investigation_approval_failure(runtime):
    """승인 서비스 오류 시 증거 획득을 차단한다."""

    _, _, _, _, settings = runtime

    start_ch01(runtime)

    before = get_state(runtime)

    settings["evidence_approved"] = False

    response = investigate(
        runtime, "inspect-e11-a"
    )

    assert response.status_code in (404, 503)
    assert get_state(runtime) == before


@pytest.mark.parametrize("branch", ["CH02", "CH03"])
def test_staged_http_progression(runtime, monkeypatch, branch):
    """Verify staged access through actual HTTP and SQLite."""

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "true"
    )

    _, client, repository, sid, _ = runtime

    start_ch01(runtime)

    assert get_game(runtime)["unlockedCharacters"] == ["C01"]

    before = repository.load_state(sid)

    denied = client.post(
        f"/api/games/{sid}/characters/C05/select"
    )

    assert denied.status_code in {403, 409}
    assert repository.load_state(sid) == before

    # First investigation unlocks four additional NPCs.
    collect_action(runtime, "inspect-e11-a", "E11")

    expected = {"C01", "C02", "C04", "C05", "C07"}

    assert set(
        get_game(runtime)["unlockedCharacters"]
    ) == expected

    assert set(
        repository.load_state(sid).unlocked_characters
    ) == expected

    selected = client.post(
        f"/api/games/{sid}/characters/C05/select"
    )

    assert selected.status_code == 200, selected.text

    before = repository.load_state(sid)

    # Unlocking NPC access does not grant confidential evidence.
    denied = client.post(
        f"/api/games/{sid}/chat",
        json={
            "question": "이 증거를 설명해 주세요.",
            "presentedEvidenceId": "E28",
        },
    )

    assert denied.status_code == 403
    assert repository.load_state(sid) == before

    selected = client.post(
        f"/api/games/{sid}/characters/C01/select"
    )

    assert selected.status_code == 200

    # Reception evidence unlocks C08 and C10.
    collect_action(runtime, "inspect-e19-a", "E19")

    expected.update({"C08", "C10"})

    assert set(
        get_game(runtime)["unlockedCharacters"]
    ) == expected

    collect_action(runtime, "inspect-e20-a", "E20")

    assert set(
        get_game(runtime)["unlockedCharacters"]
    ) == expected

    before_branch = repository.load_state(sid)

    response = advance(runtime, branch)

    assert response.status_code == 200, response.text

    payload = response.json()

    all_npcs = {
        f"C{i:02d}" for i in range(1, 11)
    }

    assert set(payload["unlockedCharacters"]) == all_npcs

    events = [
        item["characterId"]
        for item in payload["events"]
        if item["type"] == "NPC_UNLOCKED"
    ]

    assert len(events) == len(set(events))
    assert set(events) == all_npcs - expected

    saved = repository.load_state(sid)

    assert set(saved.unlocked_characters) == all_npcs
    assert saved.evidence == before_branch.evidence
    assert saved.score == before_branch.score
    assert saved.document_grants == before_branch.document_grants
    assert saved.disclosed_cards == before_branch.disclosed_cards

    assert_game_consistency(runtime)

    # Branch revisits must not duplicate unlock events.
    other = "CH03" if branch == "CH02" else "CH02"

    for chapter in (other, branch):
        response = advance(runtime, chapter)

        assert response.status_code == 200, response.text

        assert not any(
            item["type"] == "NPC_UNLOCKED"
            for item in response.json()["events"]
        )


def test_staged_existing_session_preserves_access(runtime, monkeypatch):
    """Enabling the new policy never relocks an existing NPC."""

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "false"
    )

    start_ch01(runtime)

    expected = set(
        get_game(runtime)["unlockedCharacters"]
    )

    assert len(expected) == 10

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "true"
    )

    collect_action(runtime, "inspect-e11-a", "E11")

    assert set(
        get_game(runtime)["unlockedCharacters"]
    ) == expected

    collect_action(runtime, "inspect-e19-a", "E19")
    collect_action(runtime, "inspect-e20-a", "E20")

    response = advance(runtime, "CH02")

    assert response.status_code == 200

    assert set(
        response.json()["unlockedCharacters"]
    ) == expected

    assert not any(
        item["type"] == "NPC_UNLOCKED"
        for item in response.json()["events"]
    )
