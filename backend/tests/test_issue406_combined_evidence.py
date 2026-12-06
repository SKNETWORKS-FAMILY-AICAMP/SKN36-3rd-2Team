"""Issue #406: C02 combined evidence response boundaries."""

import csv
import hashlib

import pytest

import test_ch01_public_responses_p0 as fixtures
import test_issue406_fixed_evidence_contracts as single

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
    apply_presentation_stage,
    load_approved_stage_rules,
)


release = fixtures.release
issue364_schedule_release = fixtures.issue364_schedule_release
fixed_release = single.fixed_release

COMBO_ID = "PUBLIC-TRG-1120-042-E28-E29"

# Synthetic speech for code tests; actual source is private.
PARTIAL_SPEECH = "자료의 일부만 확인할 수 있습니다."
COMBINED_SPEECH = "잠깐 자리를 비운 것은 맞습니다."


@pytest.fixture
def combined_release(fixed_release):
    manifest, root, _ = fixed_release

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

    for sid, eid, stage, text in [
        (41, "E29", 2, PARTIAL_SPEECH),
        (42, "E28+E29", 3, COMBINED_SPEECH),
    ]:
        rows[sid - 1].update({
            "npc_id": "C02",
            "stage": str(stage),
            "next_stage": str(stage),
            "trigger_type": (
                "evidence_combo" if stage == 3 else "evidence"
            ),
            "evidence_ids": eid,
            "response_text": text,
            "condition_key": "always",
            "tag": "CLAIM",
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

    manifest["approved_evidence"]["E29"] = {}

    for number in (41, 42):
        sid = f"TRG-1120-{number:03d}"
        digest = index[number - 1]["source_sha256"]

        manifest["approved_npc_fixed_responses"][sid] = digest
        manifest["approved_presentation_stage_rules"][sid] = digest

    return manifest, root, index


def current_state(
    collected=("E28", "E29"),
    presented=("E28", "E29"),
    stage=3,
):
    return fixtures.state("C02").model_copy(update={
        "evidence": {
            eid: EvidenceState(stage="found")
            for eid in collected
        },
        "presented": {"C02": list(presented)},
        "npc_stages": {"C02": stage},
    })


@pytest.mark.parametrize(
    "collected,presented,stage,allowed",
    [
        ((), (), 1, False),
        (("E28", "E29"), (), 3, False),
        (("E28",), ("E28",), 2, False),
        (("E29",), ("E29",), 2, False),
        (("E28",), ("E28", "E29"), 3, False),
        (("E29",), ("E28", "E29"), 3, False),
        (("E28", "E29"), ("E28",), 3, False),
        (("E28", "E29"), ("E29",), 3, False),
        (("E28", "E29"), ("E28", "E29"), 2, False),
        (("E28", "E29"), ("E28", "E29"), 3, True),
        (("E28", "E29"), ("E29", "E28"), 3, True),
    ],
)
def test_combination_requires_all_conditions(
    combined_release,
    collected,
    presented,
    stage,
    allowed,
):
    manifest, root, _ = combined_release

    current = current_state(
        collected, presented, stage
    )

    responses = load_approved_responses(manifest, root)

    permitted = authorized_responses(
        responses, current, "C02"
    )

    assert (
        COMBO_ID in {item.source_id for item in permitted}
    ) is allowed


@pytest.mark.parametrize(
    "order",
    [
        ("E28", "E29"),
        ("E29", "E28"),
    ],
)
def test_sequential_stage_transition(
    combined_release,
    order,
):
    manifest, root, index = combined_release

    rules = load_approved_stage_rules(
        index,
        manifest["approved_presentation_stage_rules"],
    )

    initial = current_state(
        presented=(order[0],),
        stage=1,
    )

    stage2 = apply_presentation_stage(
        initial,
        active_character_id="C02",
        presented_evidence_id=order[0],
        rules=rules,
    )

    assert stage2.npc_stages["C02"] == 2

    presented = stage2.model_copy(update={
        "presented": {"C02": list(order)}
    })

    stage3 = apply_presentation_stage(
        presented,
        active_character_id="C02",
        presented_evidence_id=order[1],
        rules=rules,
    )

    assert stage3.npc_stages["C02"] == 3


@pytest.mark.parametrize(
    "selected",
    [
        ("E28",),
        ("E29",),
        ("E28", "E29"),
        ("E29", "E28"),
    ],
)
@pytest.mark.parametrize("comparison_only", [False, True])
def test_combined_response_selection(
    combined_release,
    selected,
    comparison_only,
):
    manifest, root, _ = combined_release

    current = current_state()

    evidence = EvidenceDialogueContext(
        session_id=current.session_id,
        character_id="C02",
        evidence_id=selected[0],
        revision=current.revision,
        first_presentation=not comparison_only,
        secondary_evidence_id=(
            selected[1] if len(selected) == 2 else None
        ),
        comparison_only=comparison_only,
    )

    evidence.validate(current, "C02")

    responses = load_approved_responses(manifest, root)

    permitted = authorized_responses(
        responses, current, "C02"
    )

    original = NPCReplyPlan(False, "refusal", (), ())
    question = "이 자료를 설명해 주세요."

    plan = bind_approved_responses(
        original,
        permitted,
        question=question,
        system_prompt="NPC",
        evidence_dialogue=evidence,
    )

    fallback = approved_response_fallback(
        plan,
        responses,
        question,
        evidence_dialogue=evidence,
    )

    if comparison_only:
        assert plan == original
        assert fallback is None

    else:
        assert plan.source_ids == (COMBO_ID,)
        assert fallback is not None
        assert fallback.display_text == COMBINED_SPEECH


def test_pair_recipient_policy(combined_release):
    manifest, root, index = combined_release

    rules = load_approved_stage_rules(
        index,
        manifest["approved_presentation_stage_rules"],
    )

    recipients = build_case001_recipients(
        policies={},
        npc_cards=(),
        evidence_rules={
            "E28": object(),
            "E29": object(),
            "E26": object(),
            "E30": object(),
        },
        presentation_stage_rules=rules,
    )

    assert recipients["E28"] == frozenset({"C02"})
    assert recipients["E29"] == frozenset({"C02"})
    assert "E26" not in recipients
    assert "E30" not in recipients


@pytest.mark.parametrize("eid", ["E28", "E29"])
def test_unpublished_combo_evidence_rejected(
    combined_release, eid
):
    manifest, root, _ = combined_release

    manifest["approved_evidence"].pop(eid)

    with pytest.raises(PermissionError):
        load_approved_responses(manifest, root)


def test_unapproved_combo_is_never_loaded(
    combined_release,
):
    manifest, root, _ = combined_release

    manifest["approved_npc_fixed_responses"].pop(
        "TRG-1120-042"
    )

    responses = load_approved_responses(manifest, root)

    assert COMBO_ID not in {
        response.source_id for response in responses
    }
