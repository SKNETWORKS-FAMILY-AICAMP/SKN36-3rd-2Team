"""Regression for the publicly observed E28 display variant."""
import pytest

from crimescene.chat.npc_history_display import (
    is_valid_stored_display,
    render_stored_npc_message,
)
from crimescene.chat.npc_reviewed_dialogue_display import reviewed_dialogue_display
from crimescene.chat.npc_verified_quotes import LEGACY_HEADER


# These are the three publicly displayed QA excerpts, not unreleased content.
EXCERPTS = (
    "문지혜가 계속 곁에 있었던 것은 아니라는 진술.",
    "기존 알리바이 진술과 일치하지 않는다.",
    "21:12 이후 로비에 있었다.",
)


def canonical(doc_id, last_id, excerpts=EXCERPTS):
    ids = (doc_id, doc_id, last_id)
    message = "\n".join([
        LEGACY_HEADER,
        *(f"“{quote}” (근거: {sid})" for quote, sid in zip(excerpts, ids)),
    ])
    return message, tuple(dict.fromkeys(ids))


@pytest.mark.parametrize("doc_id", ["E28", "DOC-1120-E28"])
@pytest.mark.parametrize("last_id", ["E28", "DOC-1120-E28", "K-C06-06"])
def test_mixed_e28_display_and_history(doc_id, last_id):
    message, sources = canonical(doc_id, last_id)
    shown = reviewed_dialogue_display(message, sources, "C06")
    assert shown is not None
    assert "21:12 이후" in shown and "로비" in shown
    assert "기존 알리바이" in shown and "일치하지" in shown
    assert "언제 어디로 이동했는지는 확정할 수 없어요" in shown
    assert not any(mark in shown for mark in ("“", "”", "(근거:", "함께 확인한 내용"))
    assert is_valid_stored_display(message, sources, "C06", shown)
    assert render_stored_npc_message(
        message, sources, character_id="C06", stored_display=shown,
    ) == shown
    # Older, valid stored quote-only output is projected on read as well.
    from crimescene.chat.npc_natural_reply import EXPANDED_NEUTRAL_OPENERS
    old_display = "\n".join((EXPANDED_NEUTRAL_OPENERS["C06"], *(f"“{quote}”" for quote in EXCERPTS)))
    assert render_stored_npc_message(
        message, sources, character_id="C06", stored_display=old_display,
    ) == shown


def test_mixed_e28_projection_fails_closed():
    message, sources = canonical("DOC-1120-E28", "K-C06-06")
    assert reviewed_dialogue_display(message, sources, "C05") is None
    assert reviewed_dialogue_display(message, ("E01",), "C06") is None
    wrong, wrong_sources = canonical("E01", "K-C06-06")
    assert reviewed_dialogue_display(wrong, wrong_sources, "C06") is None
    changed, changed_sources = canonical(
        "DOC-1120-E28", "K-C06-06", (*EXCERPTS[:2], "다른 장소에 있었다."),
    )
    assert reviewed_dialogue_display(changed, changed_sources, "C06") is None
