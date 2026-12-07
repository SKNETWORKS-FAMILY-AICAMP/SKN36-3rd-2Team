"""Issue #368 public evidence retry security regression."""

import hashlib
import json
from dataclasses import replace

import pytest

from crimescene.chat.npc_evidence_dialogue import (
    EvidenceDialogueContext,
    build_evidence_dialogue_prompt,
)
from crimescene.chat.npc_shared_evidence import (
    build_public_evidence_retry_plan,
    build_shared_evidence_items,
)
from crimescene.chat.npc_generative_synthesis import (
    parse_synthesis_candidate,
)
from crimescene.chat.npc_generative_validator import verify_synthesis
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
    _render_context,
)
from crimescene.retriever.npc_output_guard import (
    _is_plan_bound_to_context,
)
from crimescene.retriever.npc_response_gate import NPCReplyPlan
from crimescene.scenario.policy_evaluator import PolicyEvaluator
from crimescene.scenario.schemas.access_policy import AccessPolicy
from crimescene.scenario.schemas.document import PlayerDocument
from crimescene.scenario.schemas.game_state import GameState, GamePhase

BODY = "17시 30분 본관 시설 확인 예정"
DOC_ID = "DOC-TEST-E01"
POLICY_ID = "POL-TEST-E01"


@pytest.fixture
def setup():
    state = GameState(
        case_id="CASE-001",
        content_version="case001_1120",
        session_id="ISSUE368",
        phase=GamePhase.INVESTIGATION,
        current_chapter="CH01",
        unlocked_chapters=["CH00", "CH01"],
        unlocked_characters=["C02"],
        evidence={"E01": {"stage": "found"}},
        flags=[],
        presented={},
        attempts_left=3,
        score=1,
        outcome="ONGOING",
        deep_eligible=False,
        revision=1,
        disclosed_cards=[],
        document_grants=[],
    )

    document = PlayerDocument(
        doc_id=DOC_ID,
        case_id="CASE-001",
        title="공개 일정표",
        body=BODY,
        family="evidence",
        access_scope="collected_evidence",
        truth_status="documented_in_game",
        source_evidence_ids=["E01"],
        known_by_character_ids=["C01"],
        source_doc_ids=[],
        required_evidence=["E01"],
        required_presentations=[],
        required_flags=[],
        required_ending=None,
        protected_fact_ids=[],
        incident_year=None,
        incident_years=[],
        source_refs=[],
        record_id="test-record",
        point_id="test-point",
        policy_id=POLICY_ID,
        state_version="case001_1120",
        content_version="case001_1120",
        build_id="test-build",
        content_hash=hashlib.sha256(
            BODY.encode("utf-8")
        ).hexdigest(),
        search_text="공개 일정표\n" + BODY,
    )

    policy = AccessPolicy(
        required_evidence=["E01"],
        required_presentations=[],
        required_flags=[],
        required_ending=None,
        required_topics=[],
        required_disclosed_cards=[],
        required_character=None,
    )

    evaluator = PolicyEvaluator({POLICY_ID: policy})

    comparison = EvidenceDialogueContext(
        session_id=state.session_id,
        character_id="C02",
        evidence_id="E01",
        revision=state.revision,
        first_presentation=False,
        comparison_only=True,
    )

    shared = build_shared_evidence_items(
        state=state,
        character_id="C02",
        comparison=comparison,
        documents=(document,),
        evaluator=evaluator,
    )

    assert len(shared) == 1

    personal = AuthorizedMultisourceItem(
        kind="chunk",
        item_id="personal-point",
        source_id="K-C02-TEST",
        score=0.1,
        methods=("catalog",),
        content="저는 행사장에 있었습니다.",
        truth_status="character_claim",
    )

    items = (*shared, personal)

    context = AuthorizedMultisourceContext(
        items=items,
        text=_render_context(items),
    )

    plan = NPCReplyPlan(
        can_call_llm=True,
        fallback_reply=None,
        messages=(
            {"role": "system", "content": "NPC persona"},
            {
                "role": "user",
                "content": json.dumps({
                    "player_question": "일정 아세요?",
                    "verified_context": context.text,
                    "conversation_history": [
                        {"player_question": "이전 질문"}
                    ],
                }, ensure_ascii=False),
            },
        ),
        source_ids=tuple(item.source_id for item in items),
        authorized_context=context,
    )

    return plan, state, comparison, document, evaluator


def narrow(setup, **overrides):
    plan, state, comparison, document, evaluator = setup

    options = {
        "state": state,
        "character_id": "C02",
        "comparison": comparison,
        "documents": (document,),
        "evaluator": evaluator,
    }

    options.update(overrides)

    return build_public_evidence_retry_plan(plan, **options)


def test_retry_only_uses_public_document(setup):
    plan, state, _, _, _ = setup
    before = state.model_dump()

    result = narrow(setup)

    assert result.source_ids == (DOC_ID,)
    assert BODY in result.authorized_context.text
    assert "K-C02-TEST" not in result.authorized_context.text

    payload = json.loads(result.messages[1]["content"])

    assert payload["player_question"] == "일정 아세요?"
    assert "conversation_history" not in payload

    assert "[PUBLIC EVIDENCE RETRY]" in result.messages[0]["content"]

    assert _is_plan_bound_to_context(
        result, result.authorized_context,
    )

    assert state.model_dump() == before
    assert plan.source_ids == (DOC_ID, "K-C02-TEST")


def test_prior_npc_knowledge_not_required(setup):
    _, _, _, document, _ = setup

    assert document.known_by_character_ids == ["C01"]
    assert narrow(setup).source_ids == (DOC_ID,)


@pytest.mark.parametrize(
    "changes",
    [
        {"evidence": {}},
        {"revision": 2},
        {"unlocked_characters": ["C01"]},
    ],
)
def test_invalid_state_denied(setup, changes):
    _, state, _, _, _ = setup

    updated = GameState.model_validate({
        **state.model_dump(),
        **changes,
    })

    with pytest.raises(PermissionError):
        narrow(setup, state=updated)


def test_unapproved_document_not_added(setup):
    plan, _, _, _, _ = setup

    result = narrow(
        setup,
        evaluator=PolicyEvaluator({}),
    )

    assert result == plan


@pytest.mark.parametrize(
    "changes",
    [
        {"protected_fact_ids": ["SECRET-FACT"]},
        {"source_evidence_ids": ["E11"]},
        {"body": "Changed document content."},
        {"required_ending": "DEEP"},
    ],
)
def test_document_scope_cannot_expand(setup, changes):
    plan, _, _, document, _ = setup

    changed = document.model_copy(update=changes)

    assert narrow(
        setup,
        documents=(changed,),
    ) == plan


def test_non_e01_policy_unchanged(setup):
    plan, _, comparison, _, _ = setup

    other = replace(
        comparison,
        evidence_id="E11",
    )

    assert narrow(setup, comparison=other) == plan


def test_readonly_prompt_allows_public_document(setup):
    plan, _, comparison, _, _ = setup

    prompt = build_evidence_dialogue_prompt(
        comparison,
        plan.authorized_context,
    )

    assert "개인적 기억이 없다는 이유로" in prompt
    assert "예정된 일정과 실제 발생한 행동" in prompt


def test_public_document_answer_verified(setup):
    plan = narrow(setup)

    raw = json.dumps({
        "segments": [{
            "text": "일정표에는 17시 30분에 본관 시설 확인 예정이라고 적혀 있습니다.",
            "quotes": [{
                "source_id": DOC_ID,
                "quote": BODY,
            }],
        }],
    }, ensure_ascii=False)

    candidate = parse_synthesis_candidate(raw, plan)

    assert candidate is not None

    verified = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
        ),
    )

    assert verified is not None
    assert verified.canonical_reply.source_ids == (DOC_ID,)


def test_unknown_source_still_rejected(setup):
    plan = narrow(setup)

    raw = json.dumps({
        "segments": [{
            "text": "일정표에 다른 내용이 있습니다.",
            "quotes": [{
                "source_id": "DOC-UNAUTHORIZED",
                "quote": BODY,
            }],
        }],
    }, ensure_ascii=False)

    assert parse_synthesis_candidate(raw, plan) is None


def test_wrong_quote_still_rejected(setup):
    plan = narrow(setup)

    raw = json.dumps({
        "segments": [{
            "text": "일정표에 다른 내용이 적혀 있습니다.",
            "quotes": [{
                "source_id": DOC_ID,
                "quote": "등록되지 않은 비공개 사실입니다.",
            }],
        }],
    }, ensure_ascii=False)

    assert parse_synthesis_candidate(raw, plan) is None


def test_semantic_rejection_still_enforced(setup):
    plan = narrow(setup)

    raw = json.dumps({
        "segments": [{
            "text": "제가 본관 시설 확인을 직접 완료했습니다.",
            "quotes": [{
                "source_id": DOC_ID,
                "quote": BODY,
            }],
        }],
    }, ensure_ascii=False)

    candidate = parse_synthesis_candidate(raw, plan)

    assert candidate is not None

    verified = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: (
            '{"segments":["REJECTED"],"overall":"REJECT"}'
        ),
    )

    assert verified is None
