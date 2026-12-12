import pytest

from crimescene.scenario import dialogue_driven_policy as policy
from crimescene.scenario.schemas.game_state import GameState
from crimescene.api.staging_release_approval import manifest_checksum
from crimescene.chat.detective_investigation import (
    try_verified_dialogue_reply,
)

from test_dialogue_alibi_conflict import state_at


@pytest.fixture
def counseling_manifest():
    return {
        "case_id": "CASE-001",
        "content_version": "case001_1120",
        "scope": "LOCAL_INTEGRATION_TEST",
        "approved_evidence": {"E15": {}, "E16": {}},
        "approved_npc_cards": {
            "K-C05-05": {
                "card_id": "K-C05-05",
                "character_id": "C05",
                "release_mode": "AFTER_PRESENTATION",
                "source_condition": "P:E15",
                "presentation_evidence_id": "E15",
            }
        },
        "approved_investigation_actions": {
            "inspect-e16-a": {
                "chapter": "CH02",
                "character_id": "C09",
                "evidence_id": "E16",
                "route_ids": ["E16-A"],
            }
        },
    }


def test_release_contract(monkeypatch, counseling_manifest):
    monkeypatch.setattr(
        policy,
        "INTERVIEW_RELEASE_CHECKSUMS",
        frozenset({manifest_checksum(counseling_manifest)}),
    )

    assert policy.approved_counseling_interview(
        counseling_manifest
    )


def test_unreviewed_release(counseling_manifest):
    assert not policy.approved_counseling_interview(
        counseling_manifest
    )


@pytest.mark.parametrize("key,value", [
    ("character_id", "C01"),
    ("release_mode", "INITIAL"),
    ("source_condition", "P:E14"),
    ("presentation_evidence_id", "E14"),
])
def test_invalid_card_contract(
    monkeypatch, counseling_manifest, key, value
):
    counseling_manifest["approved_npc_cards"]["K-C05-05"][key] = value

    monkeypatch.setattr(
        policy,
        "INTERVIEW_RELEASE_CHECKSUMS",
        frozenset({manifest_checksum(counseling_manifest)}),
    )

    assert not policy.approved_counseling_interview(
        counseling_manifest
    )


def counseling_state(
    *,
    pinned=True,
    presented=False,
    disclosed=False,
    acquired=True,
    already_collected=False,
):
    before = state_at()

    evidence = {"E11": {"stage": "found"}}

    if acquired:
        evidence["E15"] = {"stage": "found"}

    if already_collected:
        evidence["E16"] = {"stage": "found"}

    return GameState.model_validate({
        **before.model_dump(),
        "current_chapter": "CH02",
        "unlocked_chapters": ["CH00", "CH01", "CH02"],
        "unlocked_characters": [
            f"C{i:02d}" for i in range(1, 11)
        ],
        "flags": [policy.MODE_FLAG] if pinned else [],
        "evidence": evidence,
        "presented": (
            {"C05": ["E15"]} if presented else {}
        ),
        "disclosed_cards": (
            ["K-C05-05"] if disclosed else []
        ),
    })


def blocked(state, enabled=True, approved=True, action="inspect-e16-a"):
    return policy.counseling_interview_blocked(
        state,
        action_id=action,
        enabled=enabled,
        approved=approved,
    )


@pytest.mark.parametrize("presented,disclosed", [
    (False, False),
    (True, False),
    (False, True),
])
def test_incomplete_interview_blocks_e16(presented, disclosed):
    assert blocked(counseling_state(
        presented=presented,
        disclosed=disclosed,
    ))


def test_verified_interview_allows_e16():
    assert not blocked(counseling_state(
        presented=True,
        disclosed=True,
    ))


def test_legacy_session_preserved():
    assert not blocked(counseling_state(pinned=False))


def test_disabled_feature():
    assert not blocked(counseling_state(), enabled=False)


def test_unapproved_feature():
    assert not blocked(counseling_state(), approved=False)


def test_no_circular_dependency():
    assert not blocked(
        counseling_state(),
        action="inspect-e15-a",
    )


def test_original_requirements_preserved():
    assert not blocked(counseling_state(acquired=False))


def test_existing_e16_preserved():
    assert not blocked(counseling_state(
        already_collected=True
    ))


def test_detective_pending_task():
    assert policy.detective_dialogue_progress(
        counseling_state(),
        enabled=True,
        approved=True,
        counseling_approved=True,
        transcripts_excluded=False,
    ) == "COUNSELING_INTERVIEW_PENDING"


def test_detective_guidance_uses_collected_e15():
    result = try_verified_dialogue_reply(
        {
            "chapter": "CH02",
            "dialogueProgress": "COUNSELING_INTERVIEW_PENDING",
            "testimonies": [],
            "evidence": [{
                "id": "E15",
                "title": "Test counseling record",
                "body": "Test evidence",
                "relations": [],
            }],
        },
        "수사 계획",
    )

    assert "정유라" in result["answer"]
    assert result["evidenceIds"] == ["E15"]


def test_detective_does_not_expose_uncollected_evidence():
    assert try_verified_dialogue_reply(
        {
            "chapter": "CH02",
            "dialogueProgress": "COUNSELING_INTERVIEW_PENDING",
            "testimonies": [],
            "evidence": [],
        },
        "수사 계획",
    ) is None
