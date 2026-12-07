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


@pytest.mark.parametrize(
    "question",
    [
        "그 증거에 대해 더 설명해 주세요.",
        "그 자료에 대해 좀 더 자세히 말해 주세요.",
        "그 일정에 대해 더 알려 주세요.",
        "그 기록을 자세히 설명해 주세요.",
    ],
)
def test_explicit_evidence_followup(previous_turn, question):
    result = recover(previous_turn, question=question)

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True


def make_signed_bridge(previous_turn, monkeypatch):
    from dataclasses import replace
    from types import SimpleNamespace
    import crimescene.chat.npc_conversation_context as context

    _, state, _, _, exchange, _ = previous_turn

    bridge = replace(
        exchange,
        user_message="좀 더 자세히 이야기해 주세요.",
        npc_message="TEST_BRIDGE",
        source_ids=("K-TEST",),
        display_text="TEST_SIGNED_BRIDGE",
        state_revision=state.revision,
    )

    original_read = context.read_signed_display
    original_parse = context.parse_canonical_quotes

    def read(*args, **kwargs):
        # Simulate a valid signed non-evidence continuation.
        if args[0] == "TEST_BRIDGE":
            if args[3] == "TEST_SIGNED_BRIDGE":
                return "추가 설명입니다."
            return None

        return original_read(*args, **kwargs)

    def parse(*args, **kwargs):
        if args[0] == "TEST_BRIDGE":
            return (
                SimpleNamespace(
                    source_id="K-TEST",
                    quote="추가 설명입니다.",
                ),
            )

        return original_parse(*args, **kwargs)

    monkeypatch.setattr(context, "read_signed_display", read)
    monkeypatch.setattr(context, "parse_canonical_quotes", parse)

    return exchange, bridge


def test_restores_across_verified_followup(
    previous_turn, monkeypatch
):
    _, state, *_ = previous_turn
    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch
    )

    before = state.model_dump()

    result = recover(
        previous_turn,
        history=(exchange, bridge),
    )

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True
    assert result.first_presentation is False
    assert state.model_dump() == before


def test_followup_never_crosses_refusal(
    previous_turn, monkeypatch
):
    from dataclasses import replace

    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch
    )

    refused = replace(bridge, source_ids=())

    assert recover(
        previous_turn,
        history=(exchange, refused),
    ) is None


def test_followup_never_crosses_new_topic(
    previous_turn, monkeypatch
):
    from dataclasses import replace

    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch
    )

    unrelated = replace(
        bridge,
        user_message="직업이 무엇인가요?",
    )

    assert recover(
        previous_turn,
        history=(exchange, unrelated),
    ) is None


def test_followup_never_crosses_tampered_bridge(
    previous_turn, monkeypatch
):
    from dataclasses import replace

    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch
    )

    tampered = replace(
        bridge,
        display_text="TAMPERED",
    )

    assert recover(
        previous_turn,
        history=(exchange, tampered),
    ) is None


def test_followup_scan_is_bounded(
    previous_turn, monkeypatch
):
    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch
    )

    assert recover(
        previous_turn,
        history=(exchange, bridge, bridge, bridge),
    ) is not None

    assert recover(
        previous_turn,
        history=(exchange, bridge, bridge, bridge, bridge),
    ) is None


def build_novelty_candidate(previous_turn):
    plan, _, _, _, _, speech = previous_turn

    return propose_synthesis(
        plan,
        generate=lambda *args, **kwargs: json.dumps({
            "text": speech,
            "citations": [
                ref
                for ref, item in _character_source_options(plan).items()
                if item["source_id"] == DOC_ID
            ],
        }, ensure_ascii=False),
    )


@pytest.mark.parametrize(
    "label",
    [
        "NEW_FACT",
        "RESTATEMENT",
        "ACKNOWLEDGED_LIMIT",
        "NOT_COMPARABLE",
    ],
)
def test_novelty_verdict_with_signed_history(
    previous_turn, label, caplog
):
    import logging
    from unittest.mock import Mock

    plan, state, _, _, exchange, _ = previous_turn
    candidate = build_novelty_candidate(previous_turn)

    caplog.set_level(logging.INFO)

    validator = Mock(return_value=json.dumps({
        "segments": ["SUPPORTED"],
        "overall": "PASS",
        "novelty": label,
    }))

    result = verify_synthesis(
        plan,
        candidate,
        history=(exchange,),
        current_revision=state.revision,
        history_binding=(state.session_id, "C02"),
        assess_novelty=True,
        generate=validator,
    )

    assert result is not None
    validator.assert_called_once()
    assert "FOLLOWUP NOVELTY VALIDATION" in (
        validator.call_args.kwargs["system_prompt"]
    )
    assert f"NPC_RESPONSE_NOVELTY={label}" in caplog.text


@pytest.mark.parametrize("label", ["INVALID", 123, None])
def test_invalid_novelty_verdict_rejected(
    previous_turn, label
):
    plan, state, _, _, exchange, _ = previous_turn
    candidate = build_novelty_candidate(previous_turn)

    assert verify_synthesis(
        plan,
        candidate,
        history=(exchange,),
        current_revision=state.revision,
        history_binding=(state.session_id, "C02"),
        assess_novelty=True,
        generate=lambda *a, **k: json.dumps({
            "segments": ["SUPPORTED"],
            "overall": "PASS",
            "novelty": label,
        }),
    ) is None


def test_novelty_never_overrides_grounding(previous_turn):
    plan, state, _, _, exchange, _ = previous_turn
    candidate = build_novelty_candidate(previous_turn)

    assert verify_synthesis(
        plan,
        candidate,
        history=(exchange,),
        current_revision=state.revision,
        history_binding=(state.session_id, "C02"),
        assess_novelty=True,
        generate=lambda *a, **k: json.dumps({
            "segments": ["REJECTED"],
            "overall": "REJECT",
            "novelty": "NEW_FACT",
        }),
    ) is None


def test_novelty_requires_verified_history(previous_turn):
    plan, state, *_ = previous_turn
    candidate = build_novelty_candidate(previous_turn)

    def validate(*args, **kwargs):
        assert "FOLLOWUP NOVELTY VALIDATION" not in (
            kwargs["system_prompt"]
        )
        return '{"segments":["SUPPORTED"],"overall":"PASS"}'

    assert verify_synthesis(
        plan,
        candidate,
        history=(),
        current_revision=state.revision,
        assess_novelty=True,
        generate=validate,
    ) is not None


def test_legacy_verdict_remains_compatible(previous_turn):
    plan, state, _, _, exchange, _ = previous_turn
    candidate = build_novelty_candidate(previous_turn)

    assert verify_synthesis(
        plan,
        candidate,
        history=(exchange,),
        current_revision=state.revision,
        history_binding=(state.session_id, "C02"),
        assess_novelty=True,
        generate=lambda *a, **k: (
            '{"segments":["SUPPORTED"],"overall":"PASS"}'
        ),
    ) is not None


@pytest.fixture
def long_term_evidence_context(previous_turn, monkeypatch):
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY",
        "true",
    )

    _, state, _, _, exchange, _ = previous_turn

    state = state.model_copy(update={
        "presented": {
            **state.presented,
            "C02": ["E01"],
        },
        "revision": state.revision + 2,
    })

    return state, exchange


def test_step5_targeted_followup_after_refusal(
    previous_turn, long_term_evidence_context,
):
    from crimescene.retriever.npc_response_gate import (
        FALLBACK_REPLY,
    )

    state, exchange = long_term_evidence_context

    refusal = NPCExchange(
        user_message="어떤 내용인가요?",
        npc_message=FALLBACK_REPLY,
        source_ids=(),
        state_revision=state.revision - 1,
    )

    before = state.model_dump()

    result = recover(
        previous_turn,
        state=state,
        question="17시 30분 시설 확인 일정은 무엇인가요?",
        history=(exchange, refusal),
    )

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True
    assert result.first_presentation is False
    assert state.model_dump() == before


@pytest.mark.parametrize("condition", [
    "different_clock",
    "different_session",
    "different_npc",
    "uncollected",
    "not_presented",
    "tampered",
    "future_revision",
])
def test_step5_targeted_followup_security(
    previous_turn,
    long_term_evidence_context,
    condition,
):
    from dataclasses import replace

    state, exchange = long_term_evidence_context

    question = "17시 30분 시설 확인 일정은 무엇인가요?"
    character_id = "C02"

    if condition == "different_clock":
        question = "18시 30분 시설 확인 일정은 무엇인가요?"

    elif condition == "different_session":
        state = state.model_copy(
            update={"session_id": "OTHER"}
        )

    elif condition == "different_npc":
        character_id = "C03"
        state = state.model_copy(update={
            "unlocked_characters": ["C02", "C03"],
            "presented": {"C03": ["E01"]},
        })

    elif condition == "uncollected":
        state = state.model_copy(
            update={"evidence": {}}
        )

    elif condition == "not_presented":
        state = state.model_copy(
            update={"presented": {}}
        )

    elif condition == "tampered":
        exchange = replace(
            exchange,
            display_text=exchange.display_text + "tampered",
        )

    elif condition == "future_revision":
        exchange = replace(
            exchange,
            state_revision=state.revision + 1,
        )

    assert recover(
        previous_turn,
        state=state,
        character_id=character_id,
        question=question,
        history=(exchange,),
    ) is None


def test_step5_bridge_across_sequential_revisions(
    previous_turn, monkeypatch,
):
    from dataclasses import replace

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY",
        "true",
    )

    _, state, *_ = previous_turn

    exchange, bridge = make_signed_bridge(
        previous_turn, monkeypatch,
    )

    bridge = replace(
        bridge,
        state_revision=state.revision + 1,
    )

    state = state.model_copy(
        update={"revision": state.revision + 2}
    )

    before = state.model_dump()

    result = recover(
        previous_turn,
        state=state,
        history=(exchange, bridge),
    )

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True
    assert state.model_dump() == before


def test_live_elaboration_restores_evidence(
    previous_turn, long_term_evidence_context,
):
    state, exchange = long_term_evidence_context

    before = state.model_dump()

    result = recover(
        previous_turn,
        state=state,
        question="조금 더 자세히 설명해 주세요.",
        history=(exchange,),
    )

    assert result is not None
    assert result.evidence_ids == ("E01",)
    assert result.comparison_only is True
    assert result.first_presentation is False
    assert state.model_dump() == before


def test_live_evidence_memory_atomic(
    previous_turn, tmp_path,
):
    from crimescene.chat.npc_chat_runtime import NPCChatTurn
    from crimescene.chat.npc_evidence_memory import (
        build_last_evidence_reply,
        is_last_evidence_question,
    )
    from crimescene.retriever.npc_output_guard import NPCGroundedReply
    from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
    )

    _, state, _, _, _, _ = previous_turn

    repo = SQLiteCase001Repository(
        tmp_path / "evidence-memory.sqlite3",
        retain_all_exchanges=True,
    )

    repo.save_selection(
        state.session_id,
        "C02",
        state.revision,
    )

    repo.register_state(state)

    def make_exchange(current_state, question):
        return NPCChatTurn(
            character_id="C02",
            reply=NPCGroundedReply(
                text=FALLBACK_REPLY,
                source_ids=(),
                grounded=False,
            ),
            exchange=NPCExchange(
                user_message=question,
                npc_message=FALLBACK_REPLY,
                source_ids=(),
                state_revision=current_state.revision,
            ),
        )

    state = repo.commit_turn(
        expected_state=state,
        updated_state=state,
        turn=make_exchange(state, "이 증거를 설명해 주세요."),
        explicit_evidence_ids=("E01",),
    )

    # Ordinary conversation must not overwrite explicit presentation.
    state = repo.commit_turn(
        expected_state=state,
        updated_state=state,
        turn=make_exchange(state, "조금 더 설명해 주세요."),
    )

    ids = repo.load_last_presentation(
        state.session_id,
        "C02",
        current_revision=state.revision,
    )

    assert ids == ("E01",)

    question = "제가 마지막으로 제시한 증거는 무엇인가요?"

    assert is_last_evidence_question(question)

    assert build_last_evidence_reply(
        state, "C02", question, ids
    ) == "마지막으로 제시하신 증거는 E01입니다."

    assert repo.load_last_presentation(
        "OTHER",
        "C02",
        current_revision=state.revision,
    ) == ()

    assert repo.load_last_presentation(
        state.session_id,
        "C03",
        current_revision=state.revision,
    ) == ()

    changed = state.model_copy(update={"evidence": {}})

    assert build_last_evidence_reply(
        changed, "C02", question, ids
    ) == "확인할 수 있는 증거 제시 기록이 없습니다."

    reopened = SQLiteCase001Repository(
        tmp_path / "evidence-memory.sqlite3",
        retain_all_exchanges=True,
    )

    assert reopened.load_last_presentation(
        state.session_id,
        "C02",
        current_revision=state.revision,
    ) == ("E01",)


def test_live_evidence_recall_runtime_commit(
    previous_turn, tmp_path, monkeypatch,
):
    from unittest.mock import Mock
    from crimescene.scenario.schemas.evidence import EvidenceRule

    from crimescene.chat.npc_chat_runtime import (
        NPCChatTurn,
        run_npc_chat,
    )
    from crimescene.chat.npc_session import NPCSessionStore
    from crimescene.retriever.npc_output_guard import NPCGroundedReply
    from crimescene.retriever.npc_response_gate import FALLBACK_REPLY
    from crimescene.trigger.atomic_dialogue import (
        SQLiteCase001Repository,
        _StagedSessionRepository,
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NPC_LONG_TERM_MEMORY", "true"
    )
    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "true"
    )

    _, state, _, _, _, _ = previous_turn

    repo = SQLiteCase001Repository(
        tmp_path / "runtime-evidence-memory.sqlite3",
        retain_all_exchanges=True,
    )

    repo.save_selection(
        state.session_id, "C02", state.revision
    )
    repo.register_state(state)

    def make_turn(current_state, question, answer):
        return NPCChatTurn(
            character_id="C02",
            reply=NPCGroundedReply(
                text=answer,
                source_ids=(),
                grounded=False,
            ),
            exchange=NPCExchange(
                user_message=question,
                npc_message=answer,
                source_ids=(),
                state_revision=current_state.revision,
            ),
        )

    state = repo.commit_turn(
        expected_state=state,
        updated_state=state,
        turn=make_turn(
            state,
            "이 증거를 설명해 주세요.",
            FALLBACK_REPLY,
        ),
        explicit_evidence_ids=("E01",),
        evidence_rules={
            "E01": EvidenceRule(
                name="신기범 일정표",
                score=0,
                holder="C02",
                prerequisites=[],
                presentation=[],
                q=[],
            ),
        },
    )

    question = "제가 마지막으로 제시한 증거는 무엇인가요?"

    store = NPCSessionStore(
        repository=_StagedSessionRepository(repo)
    )

    generate = Mock()

    turn = run_npc_chat(
        question,
        state=state,
        session_store=store,
        resources=None,
        generate=generate,
    )

    assert turn.display_text == (
        "마지막으로 제시하신 증거는 신기범 일정표입니다."
    )
    assert not turn.reply.grounded
    assert turn.reply.source_ids == ()

    generate.assert_not_called()

    state = repo.commit_turn(
        expected_state=state,
        updated_state=state,
        turn=turn,
    )

    assert len(
        repo.load_history(state.session_id, "C02")
    ) == 2

    # Reject a forged memory reply at the transaction boundary.
    forged = make_turn(
        state,
        question,
        "마지막으로 제시하신 증거는 E29입니다.",
    )

    with pytest.raises(ValueError):
        repo.commit_turn(
            expected_state=state,
            updated_state=state,
            turn=forged,
        )

    assert repo.load_state(state.session_id) == state

    assert len(
        repo.load_history(state.session_id, "C02")
    ) == 2

    assert repo.load_last_presentation(
        state.session_id,
        "C02",
        current_revision=state.revision,
    ) == ("E01",)
