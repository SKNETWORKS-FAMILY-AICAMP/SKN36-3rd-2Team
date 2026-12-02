from dataclasses import replace

import pytest

from crimescene.chat.npc_context_query import (
    build_evidence_search_query,
)
from crimescene.chat.npc_evidence_dialogue import (
    build_evidence_dialogue_context,
    build_evidence_dialogue_prompt,
)
from crimescene.retriever.authorized_multisource_context import (
    AuthorizedMultisourceContext,
    AuthorizedMultisourceItem,
)

from test_issue305_multi_evidence import (
    state,
    rules,
    recipients,
    present,
)


def context_for(before, result):
    return build_evidence_dialogue_context(
        before=before,
        after=result.state,
        character_id="C01",
        evidence_id="E01",
        secondary_evidence_id="E02",
        presentation_created=result.created,
    )


def test_pair_context_includes_both(state, rules, recipients):
    event = present(state, rules, recipients)
    context = context_for(state, event)

    assert context.evidence_ids == ("E01", "E02")
    assert context.first_presentation is True


def test_pair_vector_query_contains_both(
    state, rules, recipients
):
    event = present(state, rules, recipients)
    context = context_for(state, event)

    question = "Compare these records."

    result = build_evidence_search_query(
        question,
        state=event.state,
        character_id="C01",
        evidence_dialogue=context,
        evidence_rules=rules,
    )

    assert result.startswith(question + " ")
    assert "E01" in result
    assert "E02" in result
    assert rules["E01"].name in result
    assert rules["E02"].name in result
    assert len(result) - len(question) <= 201


@pytest.mark.parametrize(
    "secondary", ["E01", "E03", "E26", "E30", "E99"]
)
def test_invalid_secondary_denied(
    state, rules, recipients, secondary
):
    event = present(state, rules, recipients)
    context = context_for(state, event)

    forged = replace(
        context,
        secondary_evidence_id=secondary,
    )

    with pytest.raises(PermissionError):
        forged.validate(event.state, "C01")


def test_mixed_first_and_repeat(
    state, rules, recipients
):
    before = state.model_copy(update={
        "presented": {"C01": ["E01"]},
        "revision": 1,
    })

    event = present(before, rules, recipients)
    context = context_for(before, event)

    assert context.first_presentation is True
    assert context.evidence_ids == ("E01", "E02")


def test_repeated_pair_context(
    state, rules, recipients
):
    first = present(state, rules, recipients)
    second = present(first.state, rules, recipients)

    context = context_for(first.state, second)

    assert context.first_presentation is False
    assert context.evidence_ids == ("E01", "E02")


def test_pair_prompt_distinguishes_missing_source(
    state, rules, recipients
):
    event = present(state, rules, recipients)
    evidence = context_for(state, event)

    item = AuthorizedMultisourceItem(
        kind="evidence",
        item_id="E01",
        source_id="E01",
        score=0.1,
        methods=("graph",),
        content="PRIVATE_BODY_SENTINEL",
        truth_status=None,
    )

    context = AuthorizedMultisourceContext(
        items=(item,),
        text=item.content,
    )

    prompt = build_evidence_dialogue_prompt(
        evidence, context
    )

    assert "E01: 직접 승인 근거 있음" in prompt
    assert "E02: 직접 승인 근거 없음" in prompt
    assert item.content not in prompt
