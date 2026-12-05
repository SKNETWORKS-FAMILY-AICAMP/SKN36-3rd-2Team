"""Character evidence dialogue V4 regression."""

import json

import pytest

from test_issue368_public_evidence_retry import (
    setup, BODY, DOC_ID,
)

from crimescene.chat.npc_persona import NPCPersona
from crimescene.chat.npc_shared_evidence import (
    build_character_evidence_plan,
)
from crimescene.chat.npc_generative_synthesis import (
    propose_synthesis,
    _public_citation_options,
)
from crimescene.chat.npc_generative_validator import (
    verify_synthesis,
)


def character_plan(setup):
    plan, state, comparison, document, evaluator = setup

    return build_character_evidence_plan(
        plan,
        state=state,
        character_id="C02",
        comparison=comparison,
        documents=(document,),
        evaluator=evaluator,
        persona=NPCPersona(
            "C02",
            "문지혜",
            "차분하고 신중한 존댓말",
        ),
    )


def test_preserves_all_authorized_knowledge(setup):
    original, *_ = setup
    plan = character_plan(setup)

    assert plan.authorized_context == original.authorized_context
    assert plan.source_ids == original.source_ids
    assert "K-C02-TEST" in plan.source_ids
    assert DOC_ID in plan.source_ids


def test_preserves_conversation_history(setup):
    original, *_ = setup
    plan = character_plan(setup)

    before = json.loads(original.messages[1]["content"])
    after = json.loads(plan.messages[1]["content"])

    assert after["conversation_history"] == before["conversation_history"]


def test_character_identity_and_voice(setup):
    plan = character_plan(setup)
    prompt = plan.messages[0]["content"]

    assert "문지혜" in prompt
    assert "차분하고 신중한 존댓말" in prompt
    assert "[CHARACTER EVIDENCE DIALOGUE V4]" in prompt


def test_generation_can_combine_personal_and_public_facts(setup):
    plan = character_plan(setup)

    answer = (
        "시설 확인은 17시 30분 예정이었네요. "
        "저는 행사장에 있었습니다."
    )

    def generate(message, *, system_prompt):
        payload = json.loads(message)

        ids = [
            item["id"]
            for item in payload["citation_options"]
            if item["text"] in {
                BODY,
                "저는 행사장에 있었습니다.",
            }
        ]

        assert len(ids) == 2

        return json.dumps({
            "segments": [{
                "text": answer,
                "citations": ids,
            }],
        }, ensure_ascii=False)

    candidate = propose_synthesis(
        plan,
        generate=generate,
    )

    assert candidate is not None
    assert candidate.display_text == answer

    assert set(candidate.canonical_reply.source_ids) == {
        DOC_ID, "K-C02-TEST",
    }

    result = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
        ),
    )

    assert result is not None


def test_unknown_reference_rejected(setup):
    plan = character_plan(setup)

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "segments": [{
                "text": "확인했습니다.",
                "citations": [99999],
            }],
        }),
    )

    assert candidate is None


def test_false_personal_claim_still_rejected(setup):
    plan = character_plan(setup)

    ref = next(
        ref
        for ref, item in _public_citation_options(plan).items()
        if item["quote"] == BODY
    )

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "segments": [{
                "text": "제가 직접 시설 점검을 완료했어요.",
                "citations": [ref],
            }],
        }, ensure_ascii=False),
    )

    assert candidate is not None

    assert verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: (
            '{"segments":["REJECTED"],"overall":"REJECT"}'
        ),
    ) is None


def test_no_answer_is_not_replaced_with_document_text(setup):
    plan = character_plan(setup)

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: '{"segments":[]}',
    )

    assert candidate is None
