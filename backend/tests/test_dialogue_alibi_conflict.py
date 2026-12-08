"""Verified alibi and contradiction regression tests."""

from types import SimpleNamespace

import pytest

from crimescene.chat.npc_approved_responses import ApprovedResponse
from crimescene.scenario.dialogue_driven_policy import (
    MODE_FLAG,
    INITIAL_ALIBI_FLAG,
    INITIAL_ALIBI_SOURCE,
    ALIBI_CONFLICT_FLAG,
    record_verified_alibi,
)
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.game_state import GameState

from test_dialogue_driven_policy import make_state


@pytest.fixture
def approved_response():
    # Synthetic contract for isolated policy testing.
    return ApprovedResponse(
        source_id=INITIAL_ALIBI_SOURCE,
        card_id="K-C02-05",
        character_id="C02",
        intent="ALIBI",
        text="Test approved initial claim.",
        policy=AccessPolicy(
            required_evidence=[],
            required_presentations=[],
            required_flags=[],
            required_ending=None,
            required_topics=[],
            required_disclosed_cards=[],
            required_character="C02",
            required_npc_stage=1,
        ),
        chapters=("CH01",),
        max_stage=1,
        mandatory=False,
    )


def state_at(chapter="CH01", *, flags=None, **extra):
    original = make_state(
        flags=[MODE_FLAG] if flags is None else flags
    )

    return GameState.model_validate({
        **original.model_dump(),
        "current_chapter": chapter,
        "unlocked_chapters": (
            ["CH00", "CH01"]
            if chapter == "CH01"
            else ["CH00", "CH01", "CH03"]
        ),
        "unlocked_characters": [
            "C01", "C02", "C05", "C06"
        ],
        **extra,
    })


def reply(*sources, grounded=True):
    return SimpleNamespace(
        grounded=grounded,
        source_ids=sources,
    )


def initial(state, approval, **extra):
    return record_verified_alibi(
        state,
        character_id="C02",
        reply=reply(INITIAL_ALIBI_SOURCE),
        responses=(approval,),
        **extra,
    )


def test_authorized_initial_alibi(approved_response):
    before = state_at()
    after = initial(before, approved_response)

    assert INITIAL_ALIBI_FLAG in after.flags
    assert ALIBI_CONFLICT_FLAG not in after.flags
    assert after.revision == before.revision + 1


def test_repeated_alibi_is_idempotent(approved_response):
    first = initial(state_at(), approved_response)
    assert initial(first, approved_response) == first


def test_unapproved_source_cannot_grant_flag():
    before = state_at()

    assert record_verified_alibi(
        before,
        character_id="C02",
        reply=reply(INITIAL_ALIBI_SOURCE),
        responses=(),
    ) == before


@pytest.mark.parametrize(
    "npc,grounded,source",
    [
        ("C06", True, INITIAL_ALIBI_SOURCE),
        ("C02", False, INITIAL_ALIBI_SOURCE),
        ("C02", True, "UNRELATED-SOURCE"),
    ],
)
def test_wrong_npc_source_or_grounding(
    approved_response, npc, grounded, source
):
    before = state_at()

    assert record_verified_alibi(
        before,
        character_id=npc,
        reply=reply(source, grounded=grounded),
        responses=(approved_response,),
    ) == before


def test_legacy_sessions_not_modified(approved_response):
    before = state_at(flags=[])
    assert initial(before, approved_response) == before


def test_evidence_turn_cannot_record_initial_claim(
    approved_response
):
    before = state_at()

    assert initial(
        before, approved_response, evidence_turn=True
    ) == before


def test_later_chapter_cannot_record_initial_claim(
    approved_response
):
    before = state_at("CH03")

    assert initial(before, approved_response) == before


def test_unauthorized_stage_cannot_record_initial_claim(
    approved_response
):
    before = state_at(npc_stages={"C02": 2})

    assert initial(before, approved_response) == before


def conflict_state(
    *,
    initial_verified=True,
    acquired=True,
    presented=True,
    disclosed=True,
):
    flags = [MODE_FLAG]

    if initial_verified:
        flags.append(INITIAL_ALIBI_FLAG)

    return state_at(
        "CH03",
        flags=flags,
        evidence=(
            {"E28": {"stage": "found"}}
            if acquired else {}
        ),
        presented=(
            {"C06": ["E28"]} if presented else {}
        ),
        disclosed_cards=(
            ["K-C06-02"] if disclosed else []
        ),
    )


def evaluate_conflict(state, grounded=True):
    return record_verified_alibi(
        state,
        character_id="C06",
        reply=reply("K-C06-02", grounded=grounded),
        evidence_turn=True,
    )


def test_verified_statements_create_conflict():
    before = conflict_state()
    after = evaluate_conflict(before)

    assert ALIBI_CONFLICT_FLAG in after.flags
    assert after.revision == before.revision + 1
    assert after.evidence == before.evidence
    assert after.outcome == before.outcome


@pytest.mark.parametrize(
    "missing",
    [
        "initial_verified",
        "acquired",
        "presented",
        "disclosed",
    ],
)
def test_incomplete_interview_cannot_create_conflict(missing):
    before = conflict_state(**{missing: False})

    assert evaluate_conflict(before) == before


def test_ungrounded_conflict_turn_denied():
    before = conflict_state()

    assert evaluate_conflict(
        before, grounded=False
    ) == before


def test_conflict_is_idempotent():
    first = evaluate_conflict(conflict_state())
    assert evaluate_conflict(first) == first
