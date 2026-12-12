"""Tests for the reviewed final NPC interview gate."""

import pytest

from crimescene.scenario import dialogue_driven_policy as policy
from crimescene.scenario.schemas.game_state import GameState
from crimescene.api.expanded_chapter_runtime import (
    FINAL_FLAGS,
    FINAL_REQUIREMENTS,
    build_expanded_chapter_rules,
)
from crimescene.api.staging_release_approval import manifest_checksum

from test_dialogue_driven_policy import make_state
from test_expanded_ending_http import runtime


@pytest.fixture
def interview_manifest():
    # Synthetic fixture only. It does not approve production content.
    return {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {"E28": {}},
        "approved_npc_cards": {
            "K-C06-02": {
                "card_id": "K-C06-02",
                "character_id": "C06",
                "release_mode": "AFTER_PRESENTATION",
                "source_condition": "P:E28",
                "presentation_evidence_id": "E28",
            }
        },
    }


def test_reviewed_manifest_contract(monkeypatch, interview_manifest):
    monkeypatch.setattr(
        policy,
        "INTERVIEW_RELEASE_CHECKSUMS",
        frozenset({manifest_checksum(interview_manifest)}),
    )
    assert policy.approved_final_interview(interview_manifest)


def test_unreviewed_manifest_denied(interview_manifest):
    assert not policy.approved_final_interview(interview_manifest)


@pytest.mark.parametrize(
    "key,value",
    [
        ("character_id", "C01"),
        ("release_mode", "INITIAL"),
        ("source_condition", "P:E25"),
        ("presentation_evidence_id", "E25"),
        ("card_id", "K-C06-01"),
    ],
)
def test_mismatched_card_denied(
    monkeypatch, interview_manifest, key, value
):
    interview_manifest["approved_npc_cards"]["K-C06-02"][key] = value

    monkeypatch.setattr(
        policy,
        "INTERVIEW_RELEASE_CHECKSUMS",
        frozenset({manifest_checksum(interview_manifest)}),
    )

    assert not policy.approved_final_interview(interview_manifest)


def test_new_session_pins_interview_without_acquisition_contract():
    initial = make_state(initial=True)

    result = policy.pin_dialogue_mode(
        initial,
        enabled=True,
        actions=frozenset(),
        interview_gate=True,
    )

    assert policy.MODE_FLAG in result.flags
    assert result.revision == initial.revision


def test_disabled_mode_not_pinned():
    initial = make_state(initial=True)

    assert policy.pin_dialogue_mode(
        initial,
        enabled=False,
        actions=frozenset(),
        interview_gate=True,
    ) == initial


def prepare_final_branch(
    runtime,
    *,
    pinned=True,
    presented=False,
    disclosed=False,
    enabled=True,
    approved=True,
):
    app, client, repository, sid, rules = runtime

    app.state.chapter_unlock_rules = build_expanded_chapter_rules()
    app.state.dialogue_driven_enabled = enabled
    app.state.dialogue_interview_gate = approved

    before = repository.load_state(sid)

    flags = set(FINAL_FLAGS)

    if pinned:
        flags.add(policy.MODE_FLAG)

    state = GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH03",
        "unlocked_chapters": [
            "CH00", "CH01", "CH02", "CH03"
        ],
        "unlocked_characters": [
            f"C{i:02d}" for i in range(1, 11)
        ],
        "evidence": {
            eid: {"stage": "found"}
            for eid in FINAL_REQUIREMENTS
        },
        "score": sum(
            rules[eid].score for eid in FINAL_REQUIREMENTS
        ),
        "flags": sorted(flags),
        "presented": {
            "C06": ["E28"]
        } if presented else {},
        "disclosed_cards": (
            ["K-C06-02"] if disclosed else []
        ),
        "revision": before.revision + 1,
    })

    repository.commit_state(
        expected_state=before,
        updated_state=state,
    )

    return state


def advance(runtime):
    _, client, repository, sid, _ = runtime

    return client.post(
        f"/api/games/{sid}/chapter/advance",
        json={
            "targetChapter": "CH04",
            "expectedRevision": repository.load_state(sid).revision,
        },
    )


@pytest.mark.parametrize(
    "presented,disclosed",
    [
        (False, False),
        (True, False),
        (False, True),
    ],
)
def test_final_chapter_requires_verified_interview(
    runtime, presented, disclosed
):
    before = prepare_final_branch(
        runtime,
        presented=presented,
        disclosed=disclosed,
    )

    response = advance(runtime)

    assert response.status_code == 409, response.text
    assert "주청" in response.json()["detail"]

    _, _, repository, sid, _ = runtime

    assert repository.load_state(sid) == before


def test_verified_interview_allows_final_chapter(runtime):
    prepare_final_branch(
        runtime,
        presented=True,
        disclosed=True,
    )

    response = advance(runtime)

    assert response.status_code == 200, response.text
    assert response.json()["currentChapter"] == "CH04"


@pytest.mark.parametrize(
    "options",
    [
        {"pinned": False},
        {"enabled": False},
        {"approved": False},
    ],
)
def test_legacy_and_disabled_sessions_preserved(runtime, options):
    prepare_final_branch(runtime, **options)

    response = advance(runtime)

    assert response.status_code == 200, response.text


def test_gate_cannot_block_other_chapters(runtime):
    state = prepare_final_branch(runtime)

    assert not policy.final_interview_blocked(
        state,
        target_chapter="CH02",
        enabled=True,
        approved=True,
    )


def test_gate_preserves_original_evidence_requirement(runtime):
    state = prepare_final_branch(runtime)

    updated = state.model_copy(update={
        "evidence": {
            key: value
            for key, value in state.evidence.items()
            if key != "E28"
        }
    })

    assert not policy.final_interview_blocked(
        updated,
        target_chapter="CH04",
        enabled=True,
        approved=True,
    )
