
"""STEP 4 staged NPC access regression."""

import pytest

from crimescene.scenario.expanded_npc_unlock import (
    ALL_NPCS,
    apply_staged_npc_unlock,
)
from crimescene.scenario.schemas.game_state import EvidenceState

from test_npc_dynamic_persona import make_state


@pytest.fixture(autouse=True)
def enable_staged_unlock(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "true"
    )


@pytest.mark.parametrize(
    ("evidence_ids", "expected"),
    [
        ([], {"C01"}),
        (["E01"], {"C01", "C02", "C04", "C05", "C07"}),
        (["E11"], {"C01", "C02", "C04", "C05", "C07"}),
        (["E04"], {"C01", "C03", "C09"}),
        (["E02"], {"C01", "C06"}),
        (["E19"], {"C01", "C08", "C10"}),
        (
            ["E01", "E04", "E02", "E19"],
            set(ALL_NPCS),
        ),
    ],
)
def test_evidence_unlock_groups(evidence_ids, expected):
    state = make_state(
        unlocked_characters=["C01"],
        evidence={
            eid: EvidenceState(stage="found")
            for eid in evidence_ids
        },
    )

    before = state.model_dump()

    updated = apply_staged_npc_unlock(state)

    assert set(updated.unlocked_characters) == expected
    assert state.model_dump() == before
    assert updated.revision == state.revision

    expected_state = {
        **before,
        "unlocked_characters": updated.unlocked_characters,
    }

    assert updated.model_dump() == expected_state
    assert apply_staged_npc_unlock(updated) == updated


@pytest.mark.parametrize("chapter", ["CH02", "CH03"])
def test_branch_cannot_block_mandatory_npcs(chapter):
    state = make_state(
        current_chapter=chapter,
        unlocked_chapters=["CH00", "CH01", chapter],
        unlocked_characters=["C01"],
    )

    updated = apply_staged_npc_unlock(state)

    assert set(updated.unlocked_characters) == set(ALL_NPCS)


def test_existing_players_never_relocked():
    state = make_state(
        unlocked_characters=list(ALL_NPCS),
    )

    assert apply_staged_npc_unlock(state) is state


def test_feature_disabled(monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_STAGED_NPC_UNLOCK", "false"
    )

    state = make_state(
        unlocked_characters=["C01"],
        evidence={"E01": EvidenceState(stage="found")},
    )

    assert apply_staged_npc_unlock(state) is state


def test_legacy_content_unchanged():
    state = make_state(
        content_version="case001_v7_1",
        unlocked_characters=["C01"],
        evidence={"E01": EvidenceState(stage="found")},
    )

    assert apply_staged_npc_unlock(state) is state


def test_prologue_does_not_unlock():
    state = make_state(
        current_chapter="CH00",
        unlocked_chapters=["CH00"],
        unlocked_characters=["C01"],
        evidence={"E01": EvidenceState(stage="found")},
    )

    assert apply_staged_npc_unlock(state) is state
