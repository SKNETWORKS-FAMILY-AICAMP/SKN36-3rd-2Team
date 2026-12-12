"""Public evidence citation mapping regression."""

import json
from unittest.mock import Mock

import pytest

from test_issue368_public_evidence_retry import (
    setup,
    narrow,
    BODY,
    DOC_ID,
)

from crimescene.chat.npc_generative_synthesis import (
    _public_citation_options,
    _parse_public_citation_reply,
    propose_synthesis,
)

from crimescene.chat.npc_generative_validator import verify_synthesis


def test_server_maps_exact_public_quote(setup):
    plan = narrow(setup)

    answer = (
        "일정표에는 17시 30분에 "
        "본관 시설 확인 예정이라고 적혀 있습니다."
    )

    def generate(message, *, system_prompt):
        payload = json.loads(message)

        selected = next(
            item["id"]
            for item in payload["citation_options"]
            if item["text"] == BODY
        )

        assert "K-C02-TEST" not in payload["public_document"]
        assert "conversation_history" not in payload

        return json.dumps({
            "segments": [{
                "text": answer,
                "citations": [selected],
            }]
        }, ensure_ascii=False)

    candidate = propose_synthesis(
        plan,
        generate=generate,
    )

    assert candidate is not None
    assert candidate.display_text == answer
    assert candidate.segments[0].quotes[0].quote == BODY
    assert candidate.canonical_reply.source_ids == (DOC_ID,)

    verifier = Mock(
        return_value=(
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
        )
    )

    result = verify_synthesis(
        plan,
        candidate,
        generate=verifier,
    )

    assert result is not None
    verifier.assert_called_once()


@pytest.mark.parametrize(
    "refs",
    [
        [999],
        ["1"],
        [True],
        [1, 1],
        [],
        None,
    ],
)
def test_invalid_citations_rejected(setup, refs):
    plan = narrow(setup)
    options = _public_citation_options(plan)

    raw = json.dumps({
        "segments": [{
            "text": "문서에 기록되어 있습니다.",
            "citations": refs,
        }],
    })

    assert _parse_public_citation_reply(
        raw,
        plan,
        options,
    ) is None


def test_original_plan_does_not_activate_mapping(setup):
    original, *_ = setup

    assert _public_citation_options(original) == {}


def test_public_mapping_does_not_bypass_semantic_validation(setup):
    plan = narrow(setup)
    options = _public_citation_options(plan)

    ref = next(
        ref
        for ref, item in options.items()
        if item["quote"] == BODY
    )

    candidate = _parse_public_citation_reply(
        json.dumps({
            "segments": [{
                "text": "제가 시설 점검을 직접 완료했습니다.",
                "citations": [ref],
            }],
        }, ensure_ascii=False),
        plan,
        options,
    )

    assert candidate is not None

    assert verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **kw: (
            '{"segments":["REJECTED"],"overall":"REJECT"}'
        ),
    ) is None


def test_model_cannot_supply_its_own_quote(setup):
    plan = narrow(setup)

    raw = json.dumps({
        "segments": [{
            "text": "공개 일정표입니다.",
            "citations": [1],
            "quotes": [{
                "source_id": DOC_ID,
                "quote": "조작된 증거입니다.",
            }],
        }],
    })

    assert _parse_public_citation_reply(
        raw,
        plan,
        _public_citation_options(plan),
    ) is None



def test_body_only_public_document_metadata(setup):
    plan = narrow(setup)

    item = plan.authorized_context.items[0]

    assert item.player_shared_document is True
    assert item.content == BODY
    assert "플레이어가 제시한 공개 자료" not in item.content

    options = _public_citation_options(plan)

    assert options
    assert any(
        option["quote"] == BODY
        and option["source_id"] == DOC_ID
        for option in options.values()
    )


def test_unmarked_source_cannot_use_public_citation_mapping(setup):
    from dataclasses import replace

    plan = narrow(setup)
    context = plan.authorized_context

    item = replace(
        context.items[0],
        player_shared_document=False,
    )

    changed_context = replace(
        context,
        items=(item,),
    )

    changed_plan = replace(
        plan,
        authorized_context=changed_context,
    )

    assert _public_citation_options(changed_plan) == {}
