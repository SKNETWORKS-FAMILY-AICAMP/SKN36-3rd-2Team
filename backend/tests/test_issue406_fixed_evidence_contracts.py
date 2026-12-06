"""Issue #406: explicitly approved single-evidence speech."""

import csv
import hashlib
from copy import deepcopy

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

from crimescene.trigger.case001_dialogue import (
    build_case001_recipients,
)

from crimescene.trigger.expanded_dialogue import (
    compile_dialogue_index,
)

from crimescene.trigger.npc_stage_rules import (
    load_approved_stage_rules,
    apply_presentation_stage,
)


release = fixtures.release
issue364_schedule_release = fixtures.issue364_schedule_release


CASES = [
    ("TRG-1120-038", "C02", "E28", 2, "CLAIM"),
    ("TRG-1120-067", "C04", "E04", 2, "FACT"),
    ("TRG-1120-069", "C04", "E22", 3, "FACT"),
]


@pytest.fixture
def fixed_release(issue364_schedule_release):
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

    for sid, npc, eid, stage, tag in CASES:
        index = int(sid.rsplit("-", 1)[-1]) - 1

        rows[index].update({
            "npc_id": npc,
            "stage": str(stage),
            "next_stage": str(stage),
            "trigger_type": "evidence",
            "evidence_ids": eid,
            "response_text": "확인된 자료에 대해서만 말씀드리겠습니다.",
            "condition_key": "always",
            "tag": tag,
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

    manifest.setdefault("approved_evidence", {})

    for sid, _, eid, _, _ in CASES:
        row_index = int(sid.rsplit("-", 1)[-1]) - 1
        digest = index[row_index]["source_sha256"]

        manifest["approved_evidence"][eid] = {}

        manifest["approved_npc_fixed_responses"][sid] = digest
        manifest["approved_presentation_stage_rules"][sid] = digest

    return manifest, root, index


@pytest.mark.parametrize("sid,npc,eid,stage,tag", CASES)
@pytest.mark.parametrize(
    "mode",
    [
        "valid",
        "collected_only",
        "wrong_recipient",
        "uncollected",
        "insufficient_stage",
    ],
)
def test_fixed_speech_policy(
    fixed_release,
    sid,
    npc,
    eid,
    stage,
    tag,
    mode,
):
    manifest, root, _ = fixed_release

    current = fixtures.state(npc).model_copy(update={
        "evidence": {
            eid: EvidenceState(stage="found"),
        } if mode != "uncollected" else {},
        "presented": (
            {} if mode == "collected_only"
            else {"C10": [eid]} if mode == "wrong_recipient"
            else {npc: [eid]}
        ),
        "npc_stages": {
            npc: stage - 1 if mode == "insufficient_stage" else stage
        },
    })

    responses = load_approved_responses(manifest, root)

    permitted = authorized_responses(
        responses, current, npc
    )

    expected_id = f"PUBLIC-{sid}-{eid}"

    assert (
        expected_id in {item.source_id for item in permitted}
    ) is (mode == "valid")


@pytest.mark.parametrize("sid,npc,eid,stage,tag", CASES)
def test_stage_recipient_and_fixed_response(
    fixed_release,
    sid,
    npc,
    eid,
    stage,
    tag,
):
    manifest, root, index = fixed_release

    rules = load_approved_stage_rules(
        index,
        manifest["approved_presentation_stage_rules"],
    )

    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={eid: object()},
        presentation_stage_rules=rules,
    )

    assert recipients[eid] == frozenset({npc})

    current = fixtures.state(npc).model_copy(update={
        "evidence": {eid: EvidenceState(stage="found")},
        "presented": {npc: [eid]},
    })

    updated = apply_presentation_stage(
        current,
        active_character_id=npc,
        presented_evidence_id=eid,
        rules=rules,
    )

    assert updated.npc_stages[npc] == stage

    evidence = EvidenceDialogueContext(
        session_id=updated.session_id,
        character_id=npc,
        evidence_id=eid,
        revision=updated.revision,
        first_presentation=True,
    )

    evidence.validate(updated, npc)

    responses = load_approved_responses(manifest, root)

    permitted = authorized_responses(
        responses, updated, npc
    )

    original = NPCReplyPlan(False, "refusal", (), ())

    question = "이 자료에 대해 설명해 주세요."

    plan = bind_approved_responses(
        original,
        permitted,
        question=question,
        system_prompt="NPC",
        evidence_dialogue=evidence,
    )

    assert plan.can_call_llm
    assert plan.source_ids == (f"PUBLIC-{sid}-{eid}",)

    fallback = approved_response_fallback(
        plan,
        permitted,
        question,
        evidence_dialogue=evidence,
    )

    assert fallback is not None
    assert fallback.display_text == (
        "확인된 자료에 대해서만 말씀드리겠습니다."
    )


@pytest.mark.parametrize("sid,npc,eid,stage,tag", CASES)
@pytest.mark.parametrize(
    "tamper",
    ["fixed_hash", "stage_hash", "missing_stage", "unpublished_evidence"],
)
def test_tampered_contract_rejected(
    fixed_release,
    sid,
    npc,
    eid,
    stage,
    tag,
    tamper,
):
    manifest, root, _ = fixed_release
    manifest = deepcopy(manifest)

    if tamper == "fixed_hash":
        manifest["approved_npc_fixed_responses"][sid] = "bad"

    elif tamper == "stage_hash":
        manifest["approved_presentation_stage_rules"][sid] = "bad"

    elif tamper == "missing_stage":
        manifest["approved_presentation_stage_rules"].pop(sid)

    elif tamper == "unpublished_evidence":
        manifest["approved_evidence"].pop(eid)

    with pytest.raises(PermissionError):
        load_approved_responses(manifest, root)


@pytest.mark.parametrize("sid,npc,eid,stage,tag", CASES)
def test_unapproved_fixed_response_is_not_loaded(
    fixed_release,
    sid,
    npc,
    eid,
    stage,
    tag,
):
    manifest, root, _ = fixed_release

    manifest["approved_npc_fixed_responses"].pop(sid)

    responses = load_approved_responses(manifest, root)

    assert f"PUBLIC-{sid}-{eid}" not in {
        item.source_id for item in responses
    }


def test_unknown_fixed_contract_rejected(fixed_release):
    manifest, root, _ = fixed_release

    manifest["approved_npc_fixed_responses"][
        "TRG-1120-999"
    ] = "a" * 64

    with pytest.raises(PermissionError):
        load_approved_responses(manifest, root)
