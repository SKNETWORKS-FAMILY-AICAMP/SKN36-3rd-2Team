"""Signed conversational memory regression."""

import json

import pytest

from test_issue368_public_evidence_retry import setup, DOC_ID
from test_npc_public_policy_v3 import character_plan

from crimescene.chat.npc_conversation_context import (
    restore_evidence_followup,
)
from crimescene.chat.npc_generative_synthesis import (
    propose_synthesis,
    _character_source_options,
)
from crimescene.chat.npc_generative_storage import (
    pack_verified_display,
)
from crimescene.chat.npc_generative_validator import (
    verify_synthesis,
)
from crimescene.chat.npc_history_context import (
    build_contextual_npc_reply_plan,
)
from crimescene.chat.npc_session import NPCExchange


@pytest.fixture
def previous_turn(setup, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_NPC_DISPLAY_SIGNING_KEY",
        "a" * 64,
    )

    plan = character_plan(setup)
    _, state, _, document, evaluator = setup

    ref = next(
        ref
        for ref, item in _character_source_options(plan).items()
        if item["source_id"] == DOC_ID
    )

    speech = "시설 확인은 17시 30분 예정이었군요."

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": speech,
            "citations": [ref],
        }, ensure_ascii=False),
    )

    assert candidate is not None

    verified = verify_synthesis(
        plan,
        candidate,
        generate=lambda *a, **k: (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
        ),
    )

    assert verified is not None

    question = "일정 아세요?"

    stored = pack_verified_display(
        verified,
        character_id="C02",
        binding=(
            state.session_id,
            state.revision,
            question,
        ),
    )

    exchange = NPCExchange(
        user_message=question,
        npc_message=verified.canonical_reply.text,
        source_ids=verified.canonical_reply.source_ids,
        state_revision=state.revision,
        display_text=stored,
    )

    return plan, state, document, evaluator, exchange, speech


def recover(previous_turn, **overrides):
    _, state, document, evaluator, exchange, _ = previous_turn

    args = {
        "question": "좀 더 자세히 이야기해 주세요.",
        "state": state,
        "character_id": "C02",
        "history": (exchange,),
        "documents": (document,),
        "evaluator": evaluator,
    }

    args.update(overrides)

    return restore_evidence_followup(**args)


def test_restores_read_only_evidence(previous_turn):
    _, state, *_ = previous_turn
    before = state.model_dump()

    result = recover(previous_turn)

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True
    assert result.first_presentation is False
    assert state.model_dump() == before


def test_different_session_is_rejected(previous_turn):
    _, state, *_ = previous_turn

    changed = state.model_copy(
        update={"session_id": "OTHER"}
    )

    assert recover(
        previous_turn, state=changed
    ) is None


def test_different_npc_is_rejected(previous_turn):
    _, state, *_ = previous_turn

    changed = state.model_copy(
        update={"unlocked_characters": ["C02", "C03"]}
    )

    assert recover(
        previous_turn,
        state=changed,
        character_id="C03",
    ) is None


def test_uncollected_evidence_is_rejected(previous_turn):
    _, state, *_ = previous_turn

    changed = state.model_copy(
        update={"evidence": {}}
    )

    assert recover(
        previous_turn, state=changed
    ) is None


def test_new_topic_does_not_reuse_evidence(previous_turn):
    assert recover(
        previous_turn,
        question="신기범과 무슨 사이세요?",
    ) is None


def test_invalid_signed_history_is_rejected(previous_turn):
    from dataclasses import replace

    _, _, _, _, exchange, _ = previous_turn

    changed = replace(
        exchange,
        display_text=exchange.display_text + "tampered",
    )

    assert recover(
        previous_turn,
        history=(changed,),
    ) is None


def test_no_history_cannot_grant_evidence(previous_turn):
    assert recover(
        previous_turn, history=()
    ) is None


def test_actual_speech_restored(previous_turn):
    plan, state, _, _, exchange, speech = previous_turn

    result = build_contextual_npc_reply_plan(
        plan,
        (exchange,),
        current_revision=state.revision,
        generative_history=True,
        history_binding=(state.session_id, "C02"),
    )

    payload = json.loads(result.messages[1]["content"])

    assert payload["conversation_history"][-1]["npc_reply"] == speech
    assert result.source_ids == plan.source_ids
    assert result.authorized_context == plan.authorized_context


def test_validator_receives_same_signed_speech(previous_turn):
    plan, state, _, _, exchange, speech = previous_turn

    candidate = propose_synthesis(
        plan,
        generate=lambda *a, **k: json.dumps({
            "text": speech,
            "citations": [
                ref
                for ref, item
                in _character_source_options(plan).items()
                if item["source_id"] == DOC_ID
            ],
        }, ensure_ascii=False),
    )

    def validate(message, **kwargs):
        payload = json.loads(message)

        assert (
            payload["recent_turns"][-1]
            ["previous_verified_reply"] == speech
        )

        return '{"segments":["SUPPORTED"],"overall":"PASS"}'

    assert verify_synthesis(
        plan,
        candidate,
        history=(exchange,),
        current_revision=state.revision,
        history_binding=(state.session_id, "C02"),
        generate=validate,
    ) is not None
