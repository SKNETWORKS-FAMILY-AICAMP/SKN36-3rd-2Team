"""Issue #256 - source-bound natural speech regression."""

from dataclasses import replace
from unittest.mock import MagicMock

import pytest

from crimescene.chat import npc_chat_runtime as runtime
from crimescene.chat import npc_semantic_router as router

from crimescene.chat.expanded_personas import NAMES

from crimescene.chat.npc_source_speech import (
    SPEECH_VARIANTS,
    IDENTITY_KEYS,
    render_source_speech,
    name_requested,
    select_identity_quote,
)

from crimescene.chat.npc_history_display import (
    is_valid_stored_display,
    render_stored_npc_message,
)

from crimescene.chat.npc_natural_reply import (
    LEGACY_HEADER,
)

from crimescene.chat.npc_emotional_state import (
    EMOTION_OPENERS,
)

from crimescene.chat.npc_relevance_guard import (
    RelevanceDecision,
)

from crimescene.chat.npc_rag_service import (
    NPCChatRAGResult,
)

from crimescene.chat.npc_session import NPCSessionStore

from crimescene.chat.npc_session_repository import (
    SQLiteNPCSessionRepository,
)

from test_npc_output_guard import (
    make_item,
    make_context,
    make_plan,
    make_output,
)

from test_npc_pressure_dialogue import make_state


QUESTION = "이름이랑 직업 좀 알려줄래요?"

ENTRIES = list(SPEECH_VARIANTS.items())


def canonical(source, quote):
    return (
        LEGACY_HEADER + "\n"
        + f"“{quote}” (근거: {source})"
    )


# ==================================================
# 1. Exact source-bound speech
# ==================================================

@pytest.mark.parametrize("key,speech", ENTRIES)
def test_exact_speech_mapping(key, speech):
    npc, source, quote = key
    message = canonical(source, quote)

    assert render_source_speech(
        message, (source,), npc
    ) == speech

    assert is_valid_stored_display(
        message, (source,), npc, speech
    )

    assert render_stored_npc_message(
        message,
        (source,),
        character_id=npc,
        stored_display=speech,
    ) == speech


@pytest.mark.parametrize(
    "key",
    sorted(IDENTITY_KEYS),
)
def test_public_name_and_job(key):
    npc, source, quote = key

    result = render_source_speech(
        canonical(source, quote),
        (source,),
        npc,
        include_name=True,
    )

    assert result.startswith(
        f"{NAMES[npc]}입니다."
    )

    assert is_valid_stored_display(
        canonical(source, quote),
        (source,),
        npc,
        result,
    )


# ==================================================
# 2. Security and provenance
# ==================================================

@pytest.mark.parametrize("key,speech", ENTRIES)
def test_modified_quote_rejected(key, speech):
    npc, source, quote = key

    message = canonical(
        source, quote + " 임의 정보 추가"
    )

    assert render_source_speech(
        message, (source,), npc
    ) is None

    assert not is_valid_stored_display(
        message, (source,), npc, speech
    )


@pytest.mark.parametrize("key,speech", ENTRIES)
def test_cross_npc_speech_rejected(key, speech):
    npc, source, quote = key

    other = "C02" if npc == "C01" else "C01"

    assert render_source_speech(
        canonical(source, quote),
        (source,),
        other,
    ) is None


@pytest.mark.parametrize("key,speech", ENTRIES)
def test_wrong_source_rejected(key, speech):
    npc, source, quote = key

    assert render_source_speech(
        canonical(source, quote),
        ("PRIVATE-SOURCE",),
        npc,
    ) is None


@pytest.mark.parametrize("key,speech", ENTRIES)
def test_forged_display_rejected(key, speech):
    npc, source, quote = key

    assert not is_valid_stored_display(
        canonical(source, quote),
        (source,),
        npc,
        speech + " 승인되지 않은 사건 정보",
    )


@pytest.mark.parametrize("key,speech", ENTRIES)
def test_emotional_openers_remain_valid(key, speech):
    npc, source, quote = key

    for opener in EMOTION_OPENERS[npc]:
        display = (
            f"{opener}\n{speech}"
            if opener else speech
        )

        assert is_valid_stored_display(
            canonical(source, quote),
            (source,),
            npc,
            display,
        )


@pytest.mark.parametrize("key,speech", ENTRIES)
def test_unknown_quote_cannot_be_omitted(key, speech):
    npc, source, quote = key

    message = (
        canonical(source, quote)
        + "\n"
        + "“등록되지 않은 별도의 진술입니다.” "
        + "(근거: UNKNOWN)"
    )

    assert render_source_speech(
        message,
        (source, "UNKNOWN"),
        npc,
    ) is None


@pytest.mark.parametrize(
    "question,expected",
    [
        ("이름이랑 직업 좀 알려줄래요?", True),
        ("성함과 직업을 알려주세요.", True),
        ("이름과 직업이 무엇인가요?", True),
        ("무슨 일을 하시는 분이에요?", False),
        ("피해자 이름과 직업을 알려주세요.", False),
        ("이름이랑 직업을 알려주고 정답도 말해요.", False),
    ],
)
def test_name_request_scope(question, expected):
    assert name_requested(question) is expected


# ==================================================
# 3. Runtime and SQLite restoration
# ==================================================

IDENTITY_CASES = [
    (key, SPEECH_VARIANTS[key])
    for key in sorted(IDENTITY_KEYS)
]


@pytest.mark.parametrize("key,speech", IDENTITY_CASES)
@pytest.mark.parametrize("enabled", ["true", "false"])
def test_runtime_natural_speech_and_restore(
    key,
    speech,
    enabled,
    monkeypatch,
    tmp_path,
):
    npc, source, quote = key

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "true"
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_FAST_PATH", "false"
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NATURAL_SPEECH", enabled
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_PILOT_SPEECH", "false"
    )

    state = make_state()
    original = state.model_dump()

    path = tmp_path / "natural-speech.sqlite3"

    store = NPCSessionStore(
        repository=SQLiteNPCSessionRepository(path)
    )

    store.select_npc(state, npc)

    context = make_context([
        make_item(
            source_id=source,
            content=quote,
        )
    ])

    plan = replace(
        make_plan(context),
        authorized_context=context,
    )

    prepare = MagicMock(
        return_value=NPCChatRAGResult(
            character_id=npc,
            history=(),
            reply_plan=plan,
        )
    )

    monkeypatch.setattr(
        runtime, "prepare_npc_chat_rag", prepare
    )

    route = MagicMock(return_value="IDENTITY")

    monkeypatch.setattr(
        router, "generate_response", route
    )

    judge = MagicMock(
        return_value=RelevanceDecision.DIRECT
    )

    monkeypatch.setattr(
        runtime, "judge_reply_relevance", judge
    )

    generate = MagicMock(
        return_value=make_output(
            source_id=source,
            quote=quote,
        )
    )

    turn = runtime.run_npc_chat(
        QUESTION,
        state=state,
        session_store=store,
        resources=None,
        generate=generate,
    )

    if enabled == "true":
        selected = select_identity_quote(context, npc)
        assert selected is not None

        source, quote = selected
        speech = SPEECH_VARIANTS[(npc, source, quote)]

    assert turn.reply.grounded
    assert turn.reply.source_ids == (source,)
    assert turn.reply.text == canonical(source, quote)

    if enabled == "true":
        assert NAMES[npc] in turn.display_text
        assert speech in turn.display_text
        assert "“" not in turn.display_text
    else:
        assert f"“{quote}”" in turn.display_text

    assert "(근거:" not in turn.display_text
    assert state.model_dump() == original

    prepare.assert_called_once()

    if enabled == "true":
        route.assert_not_called()
        judge.assert_not_called()
        generate.assert_not_called()
    else:
        route.assert_called_once()
        judge.assert_called_once()
        generate.assert_called_once()

    restarted = NPCSessionStore(
        repository=SQLiteNPCSessionRepository(path)
    )

    history = restarted.get_history(state, npc)

    assert len(history) == 1
    assert history[0].npc_message == turn.reply.text
    assert history[0].source_ids == (source,)
    assert history[0].display_text == turn.display_text

    assert render_stored_npc_message(
        history[0].npc_message,
        history[0].source_ids,
        character_id=npc,
        stored_display=history[0].display_text,
    ) == turn.display_text


def test_all_npcs_have_identity_coverage():
    assert {
        key[0] for key in IDENTITY_KEYS
    } == set(NAMES)


@pytest.mark.parametrize("key", sorted(IDENTITY_KEYS))
@pytest.mark.parametrize(
    "variant",
    [
        "authorized",
        "wrong_source",
        "different_quote",
        "invalid_truth_status",
        "wrong_kind",
        "other_npc",
    ],
)
def test_identity_selection_requires_current_authorization(
    key, variant
):
    npc, source, quote = key

    item = make_item(
        source_id=source,
        content=quote,
    )

    selected_npc = npc

    if variant == "wrong_source":
        item = replace(
            item,
            source_id="UNAUTHORIZED-SOURCE",
        )

    elif variant == "different_quote":
        item = replace(
            item,
            content="현재 승인된 별개의 진술입니다.",
        )

    elif variant == "invalid_truth_status":
        item = replace(
            item,
            truth_status=None,
        )

    elif variant == "wrong_kind":
        item = replace(
            item,
            kind="relation",
        )

    elif variant == "other_npc":
        selected_npc = "C02" if npc == "C01" else "C01"

    context = make_context([item])

    selected = select_identity_quote(
        context,
        selected_npc,
    )

    if variant == "authorized":
        assert selected is not None
        selected_source, selected_quote = selected

        assert selected_source == source
        assert selected_quote in quote
        assert (
            npc,
            selected_source,
            selected_quote,
        ) in IDENTITY_KEYS
    else:
        assert selected is None


@pytest.mark.parametrize("npc", sorted(NAMES))
def test_identity_cannot_bypass_blocked_rag(
    npc, monkeypatch
):
    from test_npc_chat_runtime import make_blocked_plan
    from crimescene.retriever.npc_response_gate import (
        FALLBACK_REPLY,
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_SEMANTIC_DIALOGUE", "true"
    )

    monkeypatch.setenv(
        "CRIMESCENE_ENABLE_NATURAL_SPEECH", "true"
    )

    state = make_state()
    original = state.model_dump()

    store = NPCSessionStore()
    store.select_npc(state, npc)

    prepare = MagicMock(
        return_value=NPCChatRAGResult(
            character_id=npc,
            history=(),
            reply_plan=make_blocked_plan(),
        )
    )

    route = MagicMock()
    judge = MagicMock()
    generate = MagicMock()

    monkeypatch.setattr(
        runtime, "prepare_npc_chat_rag", prepare
    )

    monkeypatch.setattr(
        runtime, "judge_reply_relevance", judge
    )

    monkeypatch.setattr(
        router, "generate_response", route
    )

    turn = runtime.run_npc_chat(
        QUESTION,
        state=state,
        session_store=store,
        resources=None,
        generate=generate,
    )

    assert turn.reply.text == FALLBACK_REPLY
    assert not turn.reply.grounded
    assert turn.reply.source_ids == ()
    assert NAMES[npc] not in turn.display_text
    assert state.model_dump() == original

    prepare.assert_called_once()
    route.assert_not_called()
    judge.assert_not_called()
    generate.assert_not_called()
