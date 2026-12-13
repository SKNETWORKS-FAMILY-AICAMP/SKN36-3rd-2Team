"""Issue #406: isolate public speech from evidence dialogue."""

import pytest

import test_ch01_public_responses_p0 as fixtures

from crimescene.chat.npc_approved_responses import (
    approved_response_fallback,
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
)

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)

from crimescene.retriever.npc_response_gate import NPCReplyPlan

from crimescene.scenario.schemas.game_state import EvidenceState


release = fixtures.release


@pytest.mark.parametrize(
    "npc,eid,question",
    [
        ("C02", "E28", "그날 밤 어디에 있었어요?"),
        ("C02", "E29", "그날 밤 어디에 있었어요?"),
        # An unrelated attached document must not resurrect C02's E28 alibi.
        ("C02", "E24", "그날 밤 어디에 있었어요?"),
        ("C04", "E04", "그날 밤 어디에 있었어요?"),
        ("C04", "E22", "신기범과 무슨 사이인가요?"),
        ("C07", "E19", "신기범과 무슨 사이인가요?"),
    ],
)
@pytest.mark.parametrize(
    "mode",
    ["presentation", "comparison", "restored"],
)
def test_initial_claim_does_not_replace_evidence_reaction(
    release,
    npc,
    eid,
    question,
    mode,
):
    current = fixtures.state(npc).model_copy(update={
        "evidence": {
            eid: EvidenceState(stage="found"),
        },
        "presented": (
            {}
            if mode == "comparison"
            else {npc: [eid]}
        ),
    })

    evidence = EvidenceDialogueContext(
        session_id=current.session_id,
        character_id=npc,
        evidence_id=eid,
        revision=current.revision,
        first_presentation=(mode == "presentation"),
        comparison_only=(mode != "presentation"),
        restored_presentation=(mode == "restored"),
    )

    evidence.validate(current, npc)

    responses = load_approved_responses(*release)

    permitted = authorized_responses(
        responses,
        current,
        npc,
    )

    original = NPCReplyPlan(
        False,
        "refusal",
        (),
        (),
    )

    before = current.model_dump()

    result = bind_approved_responses(
        original,
        permitted,
        question=question,
        system_prompt="NPC",
        evidence_dialogue=evidence,
    )

    assert result == original
    assert current.model_dump() == before

    # Even a previously bound general claim cannot be
    # reused as an evidence-specific fallback.
    public_plan = bind_approved_responses(
        original,
        permitted,
        question=question,
        system_prompt="NPC",
    )

    assert approved_response_fallback(
        public_plan,
        permitted,
        question,
        evidence_dialogue=evidence,
    ) is None


def test_c02_general_alibi_remains_available(release):
    current = fixtures.state("C02")
    question = "그날 밤 어디에 있었어요?"

    responses = load_approved_responses(*release)

    permitted = authorized_responses(
        responses,
        current,
        "C02",
    )

    original = NPCReplyPlan(
        False,
        "refusal",
        (),
        (),
    )

    plan = bind_approved_responses(
        original,
        permitted,
        question=question,
        system_prompt="NPC",
    )

    fallback = approved_response_fallback(
        plan,
        permitted,
        question,
    )

    assert fallback is not None

    assert fallback.display_text == (
        "행사장에 있었습니다. 계속 주청 씨 곁에 있었고요."
    )
