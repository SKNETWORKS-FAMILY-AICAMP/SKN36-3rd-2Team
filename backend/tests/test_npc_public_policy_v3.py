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
    _character_source_options,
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
            for item in payload["verified_context"]
            if item["source_id"] in {
                DOC_ID,
                "K-C02-TEST",
            }
        ]

        assert len(ids) == 2

        return json.dumps({
            "text": answer,
            "citations": ids,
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
            "text": "확인했습니다.",
            "citations": [99999],
        }),
    )

    assert candidate is None


def test_false_personal_claim_still_rejected(setup):
    plan = character_plan(setup)

    ref = next(
        ref
        for ref, item in _character_source_options(plan).items()
        if item["quote"] == BODY
    )

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": "제가 직접 시설 점검을 완료했어요.",
            "citations": [ref],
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
        generate=lambda *a, **k: '{"text":"","citations":[]}',
    )

    assert candidate is None



def test_generated_dialogue_whitespace_is_not_a_refusal(setup):
    plan = character_plan(setup)

    ref = next(
        ref
        for ref, item in _character_source_options(plan).items()
        if item["source_id"] == DOC_ID
    )

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": "\n17시 30분에 시설 확인 예정이었군요.\n",
            "citations": [ref, ref],
        }, ensure_ascii=False),
    )

    assert candidate is not None
    assert candidate.display_text == (
        "17시 30분에 시설 확인 예정이었군요."
    )

    assert candidate.canonical_reply.source_ids == (DOC_ID,)


def test_multiple_document_lines_use_one_reference(setup):
    from dataclasses import replace

    from crimescene.retriever.authorized_multisource_context import (
        AuthorizedMultisourceContext,
        _render_context,
    )

    plan = character_plan(setup)

    items = tuple(
        replace(
            item,
            content=(
                item.content
                + "\n21시 00분 기록실 확인 예정"
            ),
        )
        if item.source_id == DOC_ID
        else item
        for item in plan.authorized_context.items
    )

    context = AuthorizedMultisourceContext(
        items=items,
        text=_render_context(items),
    )

    system, user = plan.messages
    payload = json.loads(user["content"])
    payload["verified_context"] = context.text

    plan = replace(
        plan,
        authorized_context=context,
        messages=(
            system,
            {
                **user,
                "content": json.dumps(
                    payload,
                    ensure_ascii=False,
                ),
            },
        ),
    )

    ref = next(
        ref
        for ref, item in _character_source_options(plan).items()
        if item["source_id"] == DOC_ID
    )

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": (
                "17시 30분엔 시설을 확인하고 "
                "21시 00분에는 기록실을 "
                "확인할 예정이었군요."
            ),
            "citations": [ref],
        }, ensure_ascii=False),
    )

    assert candidate is not None

    calls = []

    def validate(message, **kwargs):
        data = json.loads(message)
        calls.append(data)

        assert "21시 00분 기록실 확인 예정" in (
            data["segments"][0]["quotes"][0]
            ["source_context"][0]
        )

        return '{"segments":["SUPPORTED"],"overall":"PASS"}'

    result = verify_synthesis(
        plan,
        candidate,
        generate=validate,
    )

    assert result is not None
    assert len(calls) == 1
    assert len(candidate.segments[0].quotes) == 1


def test_unlisted_time_still_rejected(setup):
    plan = character_plan(setup)

    ref = next(
        ref
        for ref, item in _character_source_options(plan).items()
        if item["source_id"] == DOC_ID
    )

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": "23시 59분에 시설 확인 예정이었습니다.",
            "citations": [ref],
        }, ensure_ascii=False),
    )

    assert candidate is not None

    result = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: pytest.fail(
            "Unsupported time must be rejected before validation"
        ),
    )

    assert result is None


@pytest.mark.parametrize("question", [
    "신기범과 무슨 사이세요?",
    "피해자랑 어떤 관계세요?",
    "신기범과 어떤 사이세요?",
])
def test_relation_honorific_normalization(question):
    from crimescene.chat.npc_question_normalization import (
        normalize_npc_question,
        RELATION_QUESTION,
    )

    assert normalize_npc_question(question) == RELATION_QUESTION
