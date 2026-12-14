
"""Regression tests for Dec 14 late playtest guidance; no private content."""
import copy

from crimescene.api.inference_http import seomiran_objective_guidance
from crimescene.chat.detective_investigation import protected_contact_guidance, render_investigation_guide
from crimescene.chat.npc_fallback import (
    CONTACT_ACKNOWLEDGEMENT, MATERIAL_FALLBACKS, FallbackReason,
    contextual_refusals, select_refusal_variant,
)
from crimescene.scenario.investigation_progress import ObjectiveRule
from test_final_playtest_guidance import guide, make_state


def test_ch01_album_after_office():
    state = make_state(chapter="CH01", unlocked_chapters=["CH00", "CH01"], evidence=("E01", "E19", "E20"))
    rule = ObjectiveRule("OBJ_FIND_STUDENT_RECORD", "CH01", frozenset(), frozenset({"E12"}))
    before = copy.deepcopy(state.model_dump())
    result = guide(state, objective_rules=(rule,))
    assert result["step"]["locationId"] == "album"
    assert result["step"]["actionLabel"] == "앨범 원본 조사"
    assert result["objectiveStatus"] == "ACTIVE"
    assert state.model_dump() == before


def test_ch02_order():
    common = dict(chapter="CH02", unlocked_chapters=["CH00", "CH01", "CH02"])
    before = guide(make_state(**common, evidence=("E11", "E12")))
    assert before["step"]["locationId"] == "records"
    assert before["step"]["actionLabel"] == "재단 기록 열람"
    middle = make_state(**common, evidence=("E11", "E12", "E13"))
    result = guide(middle)
    assert result["step"]["kind"] == "FIELD"
    assert result["step"]["actionLabel"] == "학적 관련 기록 조사"
    assert "행정 자료" in seomiran_objective_guidance(middle)
    after = guide(make_state(**common, evidence=("E11", "E12", "E13", "E14")))
    assert after["step"]["characterId"] == "C08"
    assert after["step"]["actionLabel"] == "학적 변경 경위 공식 면담"


def test_ch03_security_interview():
    state = make_state(evidence=("E21",))
    rule = ObjectiveRule("OBJ_FIND_SHUTDOWN_REASON", "CH03", frozenset(), frozenset({"E23"}))
    result = guide(state, objective_rules=(rule,))
    assert result["step"]["characterId"] == "C04"
    assert "최민석" in render_investigation_guide({"investigationGuide": result})["answer"]


def test_ch04_consent_path_not_granted():
    state = make_state(chapter="CH04", unlocked_chapters=["CH00", "CH01", "CH02", "CH03", "CH04"], evidence=("E14", "E16", "E18"), flags=("INF_2016_FORCED_DEPARTURE",))
    before = copy.deepcopy(state.model_dump())
    result = guide(state)
    assert result["objectiveStatus"] == "ACTIVE"
    assert result["step"]["characterId"] == "C08"
    assert set(result["step"]["sourceEvidenceIds"]) == {"E14", "E18"}
    text = render_investigation_guide({"investigationGuide": result})["answer"]
    assert "함께 제시" in text
    assert state.model_dump() == before
    assert protected_contact_guidance(state.model_copy(update={"flags": []})) is None
    contacted = state.model_copy(update={"flags": [*state.flags, "ACT_E30_CONTACT_REQUEST_VERIFIED"]})
    assert "동의 여부" in protected_contact_guidance(contacted)["instruction"]
    assert CONTACT_ACKNOWLEDGEMENT in contextual_refusals("C08")
    assert CONTACT_ACKNOWLEDGEMENT not in contextual_refusals("C04")


def test_material_fallback_preserves_legacy_display_validation():
    for npc, (original, replacement) in MATERIAL_FALLBACKS.items():
        assert original in contextual_refusals(npc)
        assert replacement in contextual_refusals(npc)
        recent = tuple(contextual_refusals(npc) - {original, replacement})[-12:]
        for reason in (FallbackReason.NO_AUTHORIZED_CONTEXT, FallbackReason.GROUNDING_REJECTED):
            assert select_refusal_variant(npc, reason=reason, recent_displays=recent) != original
        assert select_refusal_variant(npc, reason=FallbackReason.PROTECTED_REQUEST, recent_displays=recent) != replacement



def test_ch01_objective_projection_before_office():
    student = ObjectiveRule(
        "OBJ_FIND_STUDENT_RECORD",
        "CH01",
        frozenset(),
        frozenset({"E12"}),
    )

    office = ObjectiveRule(
        "OBJ_CHECK_DRAFT_EMAIL",
        "CH01",
        frozenset({"E19"}),
        frozenset({"E20"}),
    )

    state = make_state(
        chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        evidence=("E01", "E19"),
    )

    before = copy.deepcopy(state.model_dump())

    result = guide(
        state,
        objective_rules=(student, office),
    )

    assert result["objectiveId"] == "OBJ_CHECK_DRAFT_EMAIL"
    assert result["objectiveStatus"] == "ACTIVE"
    assert result["step"]["locationId"] == "office"
    assert result["step"]["actionLabel"] == "\uc0ac\ubb34\uc2e4 \uc790\ub8cc \uc870\uc0ac"

    rendered = render_investigation_guide({
        "investigationGuide": result,
        "chapter": "CH01",
    })

    assert "\ubc14\ub85c \uc218\ud589\ud560 \ub2e4\uc74c \ud589\ub3d9\uc744 \ucc3e\uc9c0 \ubabb\ud588\uc2b5\ub2c8\ub2e4" not in rendered["answer"]
    assert rendered["nextLocationId"] == "office"
    assert state.model_dump() == before
    assert student.chapter == "CH01"


def test_public_objective_projection_preserves_original_rule():
    from crimescene.scenario.investigation_progress import (
        project_objective_rule,
    )

    original = ObjectiveRule(
        "OBJ_FIND_STUDENT_RECORD",
        "CH01",
        frozenset(),
        frozenset({"E12"}),
    )

    projected = project_objective_rule(original)

    assert projected.chapter == "CH02"
    assert original.chapter == "CH01"
    assert projected.target_evidence == original.target_evidence
    assert projected.required_evidence == original.required_evidence
    assert projected.completion_flags == original.completion_flags
