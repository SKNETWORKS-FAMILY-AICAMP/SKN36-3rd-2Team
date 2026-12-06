"""Issue #406: evidence-dependent schedule acknowledgement."""

import csv
import hashlib
from types import SimpleNamespace

import pytest

import test_ch01_public_responses_p0 as fixtures

from crimescene.chat.npc_approved_responses import (
    E01_ACK_FLAG,
    approved_response_fallback,
    authorized_responses,
    bind_approved_responses,
    load_approved_responses,
    record_e01_acknowledgement,
)

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)

from crimescene.retriever.npc_response_gate import NPCReplyPlan

from crimescene.scenario.schemas.game_state import EvidenceState

from crimescene.trigger.case001_dialogue import (
    build_case001_recipients,
)

from crimescene.trigger.expanded_dialogue import (
    compile_dialogue_index,
)

from crimescene.trigger.npc_stage_rules import (
    apply_presentation_stage,
    load_approved_stage_rules,
)


release = fixtures.release
issue364_schedule_release = fixtures.issue364_schedule_release

BEFORE_ID = "PUBLIC-TRG-1120-015-E20"
AFTER_ID = "PUBLIC-TRG-1120-016-E20"
E01_ID = "PUBLIC-TRG-1120-014-E01"

# Synthetic speech. Actual reviewed dialogue remains private.
BEFORE_TEXT = "면담 일정이 예정되어 있었습니다."
AFTER_TEXT = "이미 말씀드린 면담 일정입니다."


@pytest.fixture
def schedule_release(issue364_schedule_release):
    manifest, root = issue364_schedule_release

    source = (
        root.parent / "case001_1120_source"
        / "09_NPC_DIALOGUE_TRIGGERS.csv"
    )

    with source.open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames
        rows = list(reader)

    for number, condition, speech in [
        (15, "E01_not_acknowledged", BEFORE_TEXT),
        (16, "E01_acknowledged", AFTER_TEXT),
    ]:
        rows[number - 1].update({
            "npc_id": "C01",
            "stage": "2",
            "next_stage": "2",
            "trigger_type": "evidence",
            "evidence_ids": "E20",
            "response_text": speech,
            "condition_key": condition,
            "tag": "FACT",
            "output_order": "1",
            "output_mode": "fixed",
        })

    with source.open(
        "w", encoding="utf-8", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    index = compile_dialogue_index(rows)

    manifest["dialogue_source_sha256"] = (
        hashlib.sha256(source.read_bytes()).hexdigest()
    )

    manifest.setdefault("approved_evidence", {})["E20"] = {}

    for number in (15, 16):
        sid = f"TRG-1120-{number:03d}"
        digest = index[number - 1]["source_sha256"]

        manifest["approved_npc_fixed_responses"][sid] = digest
        manifest["approved_presentation_stage_rules"][sid] = digest

    return manifest, root, index


def make_state(
    acknowledged=False,
    evidence_ids=("E01", "E20"),
    presented=("E01", "E20"),
    stage=2,
):
    return fixtures.state("C01").model_copy(update={
        "evidence": {
            eid: EvidenceState(stage="found")
            for eid in evidence_ids
        },
        "presented": {"C01": list(presented)},
        "npc_stages": {"C01": stage},
        "flags": [E01_ACK_FLAG] if acknowledged else [],
    })


@pytest.mark.parametrize("acknowledged", [False, True])
def test_mutually_exclusive_schedule_branches(
    schedule_release, acknowledged,
):
    manifest, root, _ = schedule_release

    state = make_state(acknowledged)

    responses = load_approved_responses(manifest, root)

    permitted = authorized_responses(
        responses, state, "C01"
    )

    evidence = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id="C01",
        evidence_id="E20",
        revision=state.revision,
        first_presentation=False,
    )

    evidence.validate(state, "C01")

    question = "일정에 대해 설명해 주세요."

    plan = bind_approved_responses(
        NPCReplyPlan(False, "refusal", (), ()),
        permitted,
        question=question,
        system_prompt="NPC",
        evidence_dialogue=evidence,
    )

    expected = AFTER_ID if acknowledged else BEFORE_ID
    unexpected = BEFORE_ID if acknowledged else AFTER_ID

    assert plan.source_ids == (expected,)
    assert unexpected not in plan.authorized_context.text

    fallback = approved_response_fallback(
        plan,
        responses,
        question,
        evidence_dialogue=evidence,
    )

    assert fallback is not None
    assert fallback.display_text == (
        AFTER_TEXT if acknowledged else BEFORE_TEXT
    )


@pytest.mark.parametrize("acknowledged", [False, True])
@pytest.mark.parametrize(
    "mode",
    ["collected_only", "uncollected", "wrong_stage"],
)
def test_schedule_disclosure_requires_evidence_policy(
    schedule_release, acknowledged, mode,
):
    manifest, root, _ = schedule_release

    state = make_state(
        acknowledged,
        evidence_ids=(
            ("E01",) if mode == "uncollected"
            else ("E01", "E20")
        ),
        presented=(
            ("E01",) if mode == "collected_only"
            else ("E01", "E20")
        ),
        stage=1 if mode == "wrong_stage" else 2,
    )

    permitted = authorized_responses(
        load_approved_responses(manifest, root),
        state,
        "C01",
    )

    ids = {response.source_id for response in permitted}

    assert BEFORE_ID not in ids
    assert AFTER_ID not in ids


@pytest.mark.parametrize("acknowledged", [False, True])
def test_e20_stage_transition(schedule_release, acknowledged):
    manifest, root, index = schedule_release

    rules = load_approved_stage_rules(
        index,
        manifest["approved_presentation_stage_rules"],
    )

    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={"E20": object()},
        presentation_stage_rules=rules,
    )

    assert recipients["E20"] == frozenset({"C01"})

    initial = make_state(
        acknowledged,
        stage=1,
    )

    updated = apply_presentation_stage(
        initial,
        active_character_id="C01",
        presented_evidence_id="E20",
        rules=rules,
    )

    assert updated.npc_stages["C01"] == 2

    assert (E01_ACK_FLAG in updated.flags) is acknowledged


@pytest.mark.parametrize(
    "grounded,source_ids,npc,presented_id,expected",
    [
        (True, (E01_ID,), "C01", "E01", True),
        (False, (E01_ID,), "C01", "E01", False),
        (True, (), "C01", "E01", False),
        (True, (E01_ID,), "C02", "E01", False),
        (True, (E01_ID,), "C01", "E20", False),
        (True, (E01_ID,), "C01", None, False),
    ],
)
def test_record_only_verified_acknowledgement(
    schedule_release,
    grounded,
    source_ids,
    npc,
    presented_id,
    expected,
):
    manifest, root, _ = schedule_release

    initial = make_state()

    reply = SimpleNamespace(
        grounded=grounded,
        source_ids=source_ids,
    )

    updated = record_e01_acknowledgement(
        initial,
        character_id=npc,
        presented_evidence_id=presented_id,
        reply=reply,
        responses=load_approved_responses(manifest, root),
    )

    assert (E01_ACK_FLAG in updated.flags) is expected
    assert E01_ACK_FLAG not in initial.flags

    assert updated.revision == (
        initial.revision + int(expected)
    )


@pytest.mark.parametrize(
    "mode",
    ["missing_presentation", "missing_approval", "wrong_stage"],
)
def test_acknowledgement_rejects_unauthorized_source(
    schedule_release, mode,
):
    manifest, root, _ = schedule_release

    state = make_state(
        presented=(
            ("E20",)
            if mode == "missing_presentation"
            else ("E01", "E20")
        ),
        stage=1 if mode == "wrong_stage" else 2,
    )

    responses = load_approved_responses(manifest, root)

    if mode == "missing_approval":
        responses = tuple(
            item for item in responses
            if item.source_id != E01_ID
        )

    updated = record_e01_acknowledgement(
        state,
        character_id="C01",
        presented_evidence_id="E01",
        reply=SimpleNamespace(
            grounded=True,
            source_ids=(E01_ID,),
        ),
        responses=responses,
    )

    assert updated == state


def test_acknowledgement_is_idempotent(schedule_release):
    manifest, root, _ = schedule_release

    state = make_state(acknowledged=True)

    updated = record_e01_acknowledgement(
        state,
        character_id="C01",
        presented_evidence_id="E01",
        reply=SimpleNamespace(
            grounded=True,
            source_ids=(E01_ID,),
        ),
        responses=load_approved_responses(manifest, root),
    )

    assert updated == state


@pytest.mark.parametrize(
    "sid",
    ["TRG-1120-015", "TRG-1120-016"],
)
def test_partial_branch_approval_rejected(
    schedule_release, sid,
):
    manifest, root, _ = schedule_release

    manifest["approved_npc_fixed_responses"].pop(sid)

    with pytest.raises(PermissionError):
        load_approved_responses(manifest, root)


def test_read_only_comparison_does_not_select_e20_branch(
    schedule_release,
):
    manifest, root, _ = schedule_release

    state = make_state()

    evidence = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id="C01",
        evidence_id="E20",
        revision=state.revision,
        first_presentation=False,
        comparison_only=True,
    )

    evidence.validate(state, "C01")

    responses = authorized_responses(
        load_approved_responses(manifest, root),
        state,
        "C01",
    )

    original = NPCReplyPlan(False, "refusal", (), ())

    plan = bind_approved_responses(
        original,
        responses,
        question="자료를 비교해 주세요.",
        system_prompt="NPC",
        evidence_dialogue=evidence,
    )

    assert plan == original
    assert E01_ACK_FLAG not in state.flags
