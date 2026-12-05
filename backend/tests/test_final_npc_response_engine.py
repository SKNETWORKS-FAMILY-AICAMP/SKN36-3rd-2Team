import pytest

from crimescene.chat.npc_verified_quotes import (
    LEGACY_HEADER,
    parse_canonical_quotes,
)
from crimescene.chat.npc_source_speech import (
    SPEECH_VARIANTS,
    render_source_speech,
)
from crimescene.chat.npc_history_display import (
    is_valid_stored_display,
)


@pytest.fixture
def sample_reply():
    (npc, source, quote), speech = next(
        iter(SPEECH_VARIANTS.items())
    )

    other_source = "TEST-SOURCE"
    other_quote = "확인된 자료에 기록된 내용입니다."

    message = (
        f"{LEGACY_HEADER}\n"
        f"“{quote}” (근거: {source})\n"
        f"“{other_quote}” (근거: {other_source})"
    )

    return npc, message, (source, other_source), speech, other_quote


def test_structured_quote_contract(sample_reply):
    _, message, ids, _, _ = sample_reply

    result = parse_canonical_quotes(message, ids)

    assert result is not None
    assert len(result) == 2
    assert tuple(q.source_id for q in result) == ids


def test_invalid_source_order_rejected(sample_reply):
    _, message, ids, _, _ = sample_reply

    assert parse_canonical_quotes(
        message, tuple(reversed(ids))
    ) is None


def test_unknown_source_rejected(sample_reply):
    _, message, ids, _, _ = sample_reply

    assert parse_canonical_quotes(
        message, (ids[0], "INVALID-SOURCE")
    ) is None


def test_duplicate_quote_rejected(sample_reply):
    _, message, ids, _, _ = sample_reply

    duplicated = message + "\n" + message.splitlines()[-1]

    assert parse_canonical_quotes(
        duplicated, ids
    ) is None


def test_mixed_speech_preserves_all_evidence(sample_reply):
    npc, message, ids, speech, quote = sample_reply

    assert render_source_speech(
        message, ids, npc, allow_mixed=True
    ) == f"{speech} “{quote}”"


def test_legacy_strict_behavior_preserved(sample_reply):
    npc, message, ids, _, _ = sample_reply

    assert render_source_speech(
        message, ids, npc
    ) is None


def test_mixed_display_restored(sample_reply):
    npc, message, ids, _, _ = sample_reply

    display = render_source_speech(
        message, ids, npc, allow_mixed=True
    )

    assert display is not None
    assert is_valid_stored_display(
        message, ids, npc, display
    )


def test_fabricated_display_rejected(sample_reply):
    npc, message, ids, _, _ = sample_reply

    display = render_source_speech(
        message, ids, npc, allow_mixed=True
    )

    assert display is not None
    assert not is_valid_stored_display(
        message,
        ids,
        npc,
        display + " 임의로 추가한 사건 진술입니다.",
    )


def test_other_npc_cannot_reuse_speech(sample_reply):
    npc, message, ids, _, _ = sample_reply
    other = "C02" if npc == "C01" else "C01"

    assert render_source_speech(
        message, ids, other, allow_mixed=True
    ) is None
