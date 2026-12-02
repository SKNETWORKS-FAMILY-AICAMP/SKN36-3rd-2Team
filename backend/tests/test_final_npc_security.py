import json

from dataclasses import replace

import pytest

from crimescene.chat.npc_verified_quotes import (
    parse_canonical_quotes,
)
from crimescene.chat.npc_history_context import (
    _revalidate_previous_reply,
)
from crimescene.chat.npc_session import NPCExchange
from crimescene.retriever import npc_output_guard as guard

from test_npc_output_guard import (
    SOURCE_TEXT,
    make_context,
    make_item,
    make_output,
    make_plan,
    run,
)


@pytest.mark.parametrize(
    "character",
    ["\x00", "\x1b", "\u200b", "\u202e", "\u2066"],
)
def test_hidden_character_in_quote_rejected(character):
    quote = "승인된 자료" + character + "의 기록입니다."

    context = make_context([
        make_item(content=quote)
    ])

    result, _ = run(
        make_output(quote=quote),
        context=context,
    )

    assert not result.grounded
    assert not result.source_ids


@pytest.mark.parametrize(
    "character",
    ["\x00", "\u200b", "\u202e"],
)
def test_hidden_character_in_source_id_rejected(character):
    source = "TEST-" + character + "SOURCE"

    context = make_context([
        make_item(source_id=source)
    ])

    assert guard._verify_quotes(
        make_output(source_id=source),
        context,
    ) == ()


def test_plan_context_mismatch_never_calls_provider():
    context = make_context()

    different_context = replace(
        context,
        text=context.text + "DIFFERENT",
    )

    plan = replace(
        make_plan(context),
        authorized_context=different_context,
    )

    result, provider = run(
        make_output(),
        context=context,
        plan=plan,
    )

    assert not result.grounded
    provider.assert_not_called()


def test_duplicate_input_json_key_rejected():
    context = make_context()
    plan = make_plan(context)

    payload = (
        '{"player_question":"first",'
        '"player_question":"second",'
        '"verified_context":'
        + json.dumps(context.text)
        + "}"
    )

    plan = replace(
        plan,
        messages=(
            plan.messages[0],
            {"role": "user", "content": payload},
        ),
    )

    result, provider = run(
        make_output(),
        context=context,
        plan=plan,
    )

    assert not result.grounded
    provider.assert_not_called()


def test_duplicate_historical_quote_rejected():
    context = make_context()

    result, _ = run(make_output(), context=context)

    duplicate = (
        result.text
        + "\n"
        + result.text.splitlines()[-1]
    )

    exchange = NPCExchange(
        user_message="이 기록을 설명해 주세요.",
        npc_message=duplicate,
        source_ids=result.source_ids,
        state_revision=0,
    )

    assert parse_canonical_quotes(
        duplicate, result.source_ids
    ) is None

    assert _revalidate_previous_reply(
        exchange, context
    ) is None


def test_revoked_historical_source_rejected():
    result, _ = run(make_output())

    exchange = NPCExchange(
        user_message="이 기록을 설명해 주세요.",
        npc_message=result.text,
        source_ids=result.source_ids,
        state_revision=0,
    )

    assert _revalidate_previous_reply(
        exchange,
        make_context([]),
    ) is None


def test_normal_grounded_reply_preserved():
    result, _ = run(make_output())

    assert result.grounded
    assert SOURCE_TEXT in result.text

    assert parse_canonical_quotes(
        result.text,
        result.source_ids,
    ) is not None
