"""Regression coverage for mandatory interview display projection."""
import pytest

from crimescene.chat.npc_interview_display import interview_display_fallback
from crimescene.chat.npc_history_display import is_valid_stored_display, render_stored_npc_message
from crimescene.chat.npc_verified_quotes import LEGACY_HEADER


def canonical(source, quote):
    return f"{LEGACY_HEADER}\n“{quote}” (근거: {source})"


@pytest.mark.parametrize("npc, source", [("C05", "K-C05-05"), ("C06", "K-C06-02")])
def test_interview_title_projection_preserves_body(npc, source):
    message = canonical(source, "「내부 카드 제목」: 그날 만나지 않았습니다.")
    display = interview_display_fallback(message, (source,), npc)
    assert display == "“그날 만나지 않았습니다.”"
    assert is_valid_stored_display(message, (source,), npc, display)
    assert not is_valid_stored_display(message, (source,), npc, "그날 만났습니다.")
    assert render_stored_npc_message(message, (source,), character_id=npc, stored_display=display) == display
    assert "내부 카드 제목" in message


def test_unrelated_card_not_changed():
    source = "K-C05-04"
    assert interview_display_fallback(canonical(source, "「자료 제목」 실제 기록입니다."), (source,), "C05") is None


def test_title_only_does_not_become_case_fact():
    source = "K-C05-05"
    display = interview_display_fallback(canonical(source, "「내부 카드 제목」"), (source,), "C05")
    assert display == "그 자료의 제목만으로는 자세한 내용을 말씀드리기 어렵습니다."


def test_title_inside_body_not_removed():
    source = "K-C05-05"
    assert interview_display_fallback(canonical(source, "문서 「상담 기록」을 확인했습니다."), (source,), "C05") is None
