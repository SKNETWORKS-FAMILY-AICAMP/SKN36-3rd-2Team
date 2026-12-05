"""NPC dialogue V2: shared documents and partial verification."""

import json
from unittest.mock import Mock

import pytest

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
)
from crimescene.chat.npc_generative_synthesis import (
    parse_synthesis_candidate,
)
from crimescene.chat.npc_generative_validator import (
    verify_synthesis,
)
from crimescene.chat.npc_shared_evidence import (
    build_shared_evidence_items,
)
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.game_state import (
    EvidenceState,
    GamePhase,
)
from test_npc_response_gate import make_state, make_graph
from test_npc_generative_synthesis import plan


def setup_comparison():
    state = make_state().model_copy(update={
        "content_version": "case001_1120",
        "phase": GamePhase.INVESTIGATION,
        "current_chapter": "CH01",
        "unlocked_chapters": ["CH00", "CH01"],
        "evidence": {
            "E11": EvidenceState(stage="found"),
            "E19": EvidenceState(stage="found"),
        },
    })

    comparison = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id="C01",
        evidence_id="E11",
        secondary_evidence_id="E19",
        revision=state.revision,
        first_presentation=False,
        comparison_only=True,
    )

    evaluator = PolicyEvaluator({
        "POL-TEST-DOC": AccessPolicy(
            required_evidence=["E11"],
            required_presentations=[],
            required_flags=[],
            required_ending=None,
            required_topics=[],
            required_disclosed_cards=[],
        ),
    })

    return state, comparison, evaluator


def document(**updates):
    data = dict(
        doc_id="DOC-TEST-E11",
        case_id="CASE-001",
        title="공개 사진 기록",
        body="동창회 사진이 보관되어 있다. E12 관련 기록.",
        family="evidence",
        access_scope="collected_evidence",
        truth_status="documented_in_game",
        source_evidence_ids=["E11"],
        known_by_character_ids=["C03"],
        source_doc_ids=[],
        required_evidence=["E11"],
        required_presentations=[],
        required_flags=[],
        required_ending=None,
        protected_fact_ids=[],
        incident_year=None,
        incident_years=[],
        source_refs=[],
        record_id="TEST-RECORD",
        point_id="TEST-POINT",
        policy_id="POL-TEST-DOC",
        state_version="case001_1120",
        content_version="case001_1120",
        build_id="test",
        content_hash="test",
        search_text="test",
    )

    data.update(updates)

    return PlayerDocument(**data)


def build(documents, state, comparison, evaluator):
    return build_shared_evidence_items(
        state=state,
        character_id="C01",
        comparison=comparison,
        documents=documents,
        evaluator=evaluator,
    )


def test_owned_document_can_be_discussed_without_npc_ownership():
    state, comparison, evaluator = setup_comparison()
    before = state.model_dump()

    items = build(
        [document()],
        state,
        comparison,
        evaluator,
    )

    assert len(items) == 1
    assert items[0].source_id == "DOC-TEST-E11"
    assert items[0].truth_status == "documented_in_game"
    assert "동창회 사진" in items[0].content
    assert "E12" not in items[0].content
    assert state.model_dump() == before
    assert state.presented == {}


@pytest.mark.parametrize(
    "updates",
    [
        {"protected_fact_ids": ["SECRET"]},
        {"source_evidence_ids": ["E12"]},
        {"source_evidence_ids": ["E11", "E12"]},
        {"source_evidence_ids": ["E11", "E26"]},
        {"required_evidence": ["E11", "E30"]},
        {"body": "E30 보호 자료"},
        {"policy_id": "POL-UNKNOWN"},
        {"required_flags": ["UNGRANTED"]},
        {"access_scope": "conditional_record"},
        {"content_version": "case001_v7_1"},
        {"required_presentations": ["C01:E11"]},
    ],
)
def test_private_or_unavailable_document_denied(updates):
    state, comparison, evaluator = setup_comparison()

    assert build(
        [document(**updates)],
        state,
        comparison,
        evaluator,
    ) == ()


def test_uncollected_comparison_denied():
    state, comparison, evaluator = setup_comparison()
    state = state.model_copy(update={"evidence": {}})

    with pytest.raises(PermissionError):
        build([document()], state, comparison, evaluator)


def test_cross_session_comparison_denied():
    from dataclasses import replace

    state, comparison, evaluator = setup_comparison()

    with pytest.raises(PermissionError):
        build(
            [document()],
            state,
            replace(comparison, session_id="OTHER"),
            evaluator,
        )


def test_comparison_document_reaches_grounded_plan():
    from crimescene.retriever.npc_response_gate import (
        prepare_npc_reply,
    )

    state, comparison, evaluator = setup_comparison()

    result = prepare_npc_reply(
        "두 기록을 비교해 주세요.",
        candidates=[],
        graph_context=make_graph(),
        state=state,
        active_character_id="C01",
        trusted_records=[],
        documents=[document()],
        npc_cards=[],
        registry=[],
        trusted_edges=[],
        evidence_rules={},
        evaluator=evaluator,
        npc_persona="테스트 NPC",
        comparison_context=comparison,
    )

    assert result.can_call_llm
    assert result.source_ids == ("DOC-TEST-E11",)

    payload = json.loads(result.messages[1]["content"])
    assert payload["verified_context"] == (
        result.authorized_context.text
    )
    assert state.presented == {}


def make_mixed_candidate(plan):
    data = {
        "segments": [
            {
                "text": "저녁 8시 이후 행사장에 있었습니다.",
                "quotes": [{
                    "source_id": "K-C01-01",
                    "quote": "저녁 8시 이후 행사장에 있었다.",
                }],
            },
            {
                "text": "다른 사람이 저를 계단으로 보냈습니다.",
                "quotes": [{
                    "source_id": "K-C01-02",
                    "quote": "로비에서 소리를 듣고 계단으로 갔다.",
                }],
            },
        ]
    }

    candidate = parse_synthesis_candidate(
        json.dumps(data, ensure_ascii=False),
        plan,
    )

    assert candidate is not None

    return candidate


def test_partial_revalidated_and_rejected_source_removed(plan):
    candidate = make_mixed_candidate(plan)

    provider = Mock(side_effect=[
        '{"segments":["SUPPORTED","REJECTED"],"overall":"REJECT"}',
        '{"segments":["SUPPORTED"],"overall":"PASS"}',
    ])

    result = verify_synthesis(
        plan,
        candidate,
        generate=provider,
        allow_partial=True,
    )

    assert result is not None
    assert result.canonical_reply.source_ids == ("K-C01-01",)
    assert "계단" not in result.display_text
    assert provider.call_count == 2


def test_partial_second_validation_failure_is_denied(plan):
    provider = Mock(side_effect=[
        '{"segments":["SUPPORTED","REJECTED"],"overall":"REJECT"}',
        '{"segments":["REJECTED"],"overall":"REJECT"}',
    ])

    assert verify_synthesis(
        plan,
        make_mixed_candidate(plan),
        generate=provider,
        allow_partial=True,
    ) is None

    assert provider.call_count == 2


@pytest.mark.parametrize(
    "verdict",
    [
        '{"segments":["REJECTED","REJECTED"],"overall":"REJECT"}',
        '{"segments":["SUPPORTED","SUPPORTED"],"overall":"REJECT"}',
        '{"segments":["SUPPORTED"],"overall":"REJECT"}',
        'invalid JSON',
    ],
)
def test_no_recovery_from_global_or_invalid_rejection(plan, verdict):
    provider = Mock(return_value=verdict)

    assert verify_synthesis(
        plan,
        make_mixed_candidate(plan),
        generate=provider,
        allow_partial=True,
    ) is None

    provider.assert_called_once()


def test_original_strict_policy_remains_default(plan):
    provider = Mock(return_value=(
        '{"segments":["SUPPORTED","REJECTED"],"overall":"REJECT"}'
    ))

    assert verify_synthesis(
        plan,
        make_mixed_candidate(plan),
        generate=provider,
    ) is None

    provider.assert_called_once()


@pytest.mark.parametrize("first_presentation", [True, False])
def test_v3_presented_public_document_reaches_plan(
    first_presentation,
):
    from dataclasses import replace
    from crimescene.retriever.npc_response_gate import (
        prepare_npc_reply,
    )

    state, comparison, evaluator = setup_comparison()

    state = state.model_copy(update={
        "presented": {"C01": ["E11"]},
    })

    presentation = replace(
        comparison,
        secondary_evidence_id=None,
        comparison_only=False,
        first_presentation=first_presentation,
    )

    before = state.model_dump()

    result = prepare_npc_reply(
        "Explain this document.",
        candidates=[],
        graph_context=make_graph(),
        state=state,
        active_character_id="C01",
        trusted_records=[],
        documents=[document()],
        npc_cards=[],
        registry=[],
        trusted_edges=[],
        evidence_rules={},
        evaluator=evaluator,
        npc_persona="Test NPC",
        comparison_context=presentation,
    )

    assert result.can_call_llm
    assert result.source_ids == ("DOC-TEST-E11",)

    payload = json.loads(result.messages[1]["content"])

    assert payload["verified_context"] == (
        result.authorized_context.text
    )

    assert result.authorized_context.items[0].truth_status == (
        "documented_in_game"
    )

    assert state.model_dump() == before


def test_v3_unpresented_document_denied():
    from dataclasses import replace

    state, comparison, evaluator = setup_comparison()

    presentation = replace(
        comparison,
        secondary_evidence_id=None,
        comparison_only=False,
    )

    with pytest.raises(PermissionError):
        build([document()], state, presentation, evaluator)


@pytest.mark.parametrize("updates", [
    {"protected_fact_ids": ["SECRET"]},
    {"policy_id": "UNKNOWN"},
    {"access_scope": "conditional_record"},
    {"source_evidence_ids": ["E12"]},
    {"required_flags": ["UNGRANTED"]},
    {"required_evidence": ["E11", "E30"]},
])
def test_v3_presentation_preserves_document_security(updates):
    from dataclasses import replace

    state, comparison, evaluator = setup_comparison()

    state = state.model_copy(update={
        "presented": {"C01": ["E11"]},
    })

    presentation = replace(
        comparison,
        secondary_evidence_id=None,
        comparison_only=False,
    )

    assert build(
        [document(**updates)],
        state,
        presentation,
        evaluator,
    ) == ()


@pytest.mark.parametrize("eid", ["E27", "E29"])
def test_v3_protected_presentation_not_shared(eid):
    from dataclasses import replace

    state, comparison, evaluator = setup_comparison()

    state = state.model_copy(update={
        "presented": {"C01": [eid]},
        "evidence": {
            **state.evidence,
            eid: EvidenceState(stage="found"),
        },
    })

    presentation = replace(
        comparison,
        evidence_id=eid,
        secondary_evidence_id=None,
        comparison_only=False,
    )

    assert build(
        [document(source_evidence_ids=[eid])],
        state,
        presentation,
        evaluator,
    ) == ()
