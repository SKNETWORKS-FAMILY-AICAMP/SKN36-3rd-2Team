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


@pytest.mark.parametrize("npc, source, quote, spoken", [
    ("C05", "K-C05-05", '2020년 동아리 학생으로, 친구에게서 "걱정된다"는 말을 들었다.',
     '저는 2020년 동아리 학생이었어요. 친구에게서 "걱정된다"는 말을 들었어요.'),
    ("C06", "K-C06-02", "18:00쯤까지 로비에서 동료와 함께 있었고, 그 뒤 동료가 곁을 떠났다.",
     "18:00쯤까지 로비에서 동료와 함께 있었어요. 그 뒤 동료가 곁을 떠났어요."),
])
def test_reviewed_speech_preserves_all_companion_quotes(monkeypatch, npc, source, quote, spoken):
    import hashlib
    from crimescene.chat import npc_interview_display as module

    # Synthetic test data only. Production digests are not changed by tests.
    monkeypatch.setitem(module._REVIEWED_QUOTE_HASHES, (npc, source),
                        hashlib.sha256(quote.encode("utf-8")).hexdigest())
    other = "자료에는 예정 시각만 기재되어 있습니다."
    extra_source = "DOC-TEST"
    sources = (extra_source, source)
    message = canonical(extra_source, other) + f"\n“{quote}” (근거: {source})"
    original = message
    display = interview_display_fallback(message, sources, npc)
    assert display == spoken + "\n함께 확인한 내용:\n" + other
    assert is_valid_stored_display(message, sources, npc, display)
    assert not is_valid_stored_display(message, sources, npc, display + " 실제 만났습니다.")
    from crimescene.chat.npc_natural_reply import EXPANDED_NEUTRAL_OPENERS
    legacy = f"{EXPANDED_NEUTRAL_OPENERS[npc]}\n“{other}”\n“{quote}”"
    assert is_valid_stored_display(message, sources, npc, legacy)
    assert render_stored_npc_message(message, sources, character_id=npc, stored_display=legacy) == display
    assert render_stored_npc_message(message, sources, character_id=npc, stored_display=display) == display
    assert message == original
    assert interview_display_fallback(canonical(source, quote + " 추가 내용"), (source,), npc) is None
    assert interview_display_fallback(canonical(source, quote), (source,), "C01") is None


def test_reviewed_quote_digest_is_scoped():
    import re
    from crimescene.chat.npc_interview_display import _REVIEWED_QUOTE_HASHES
    assert set(_REVIEWED_QUOTE_HASHES) == {("C05", "K-C05-05"), ("C06", "K-C06-02")}
    assert all(re.fullmatch(r"[0-9a-f]{64}", value) for value in _REVIEWED_QUOTE_HASHES.values())

def test_title_inside_body_not_removed():
    source = "K-C05-05"
    assert interview_display_fallback(canonical(source, "문서 「상담 기록」을 확인했습니다."), (source,), "C05") is None


@pytest.mark.parametrize("reverse", [False, True])
def test_e28_exact_companion_speech_and_old_history(monkeypatch, reverse):
    import hashlib
    from crimescene.chat import npc_interview_display as module

    primary = "18:00\ucbe4\uae4c\uc9c0 \ub85c\ube44\uc5d0\uc11c \ub3d9\ub8cc\uc640 \ud568\uaed8 \uc788\uc5c8\uace0, \uadf8 \ub4a4 \ub3d9\ub8cc\uac00 \uacc1\uc744 \ub5a0\ub0ac\ub2e4."
    secondary = "21:12 \uc774\ud6c4 \ub85c\ube44\uc5d0 \uc788\uc5c8\ub2e4."
    monkeypatch.setitem(module._REVIEWED_QUOTE_HASHES, ("C06", "K-C06-02"),
                        hashlib.sha256(primary.encode("utf-8")).hexdigest())
    pairs = [("K-C06-02", primary), ("K-C06-06", secondary)]
    if reverse:
        pairs.reverse()
    sources = tuple(key for key, _ in pairs)
    message = LEGACY_HEADER + "\n" + "\n".join(
        f"\u201c{quote}\u201d (\uadfc\uac70: {key})" for key, quote in pairs
    )
    previous = module.interview_display_fallback(
        message, sources, "C06", legacy_companions=True,
    )
    display = module.interview_display_fallback(message, sources, "C06")
    assert "\ud568\uaed8 \ud655\uc778\ud55c \ub0b4\uc6a9:" in previous
    assert "\ud568\uaed8 \ud655\uc778\ud55c \ub0b4\uc6a9:" not in display
    assert "18:00" in display
    assert display.endswith("21:12 \uc774\ud6c4\uc5d0\ub294 \ub85c\ube44\uc5d0 \uc788\uc5c8\uc5b4\uc694.")
    assert is_valid_stored_display(message, sources, "C06", previous)
    assert is_valid_stored_display(message, sources, "C06", display)
    assert render_stored_npc_message(message, sources, character_id="C06", stored_display=previous) == display
    assert render_stored_npc_message(message, sources, character_id="C06", stored_display=display) == display
    assert not is_valid_stored_display(message, sources, "C06", display + " \ucd94\uac00 \uc0ac\uc2e4")
    assert module.interview_display_fallback(message, sources, "C05") is None
    changed = message.replace("21:12", "21:13")
    unchanged_companion = module.interview_display_fallback(changed, sources, "C06")
    assert "\ud568\uaed8 \ud655\uc778\ud55c \ub0b4\uc6a9:" in unchanged_companion
    assert "21:13 \uc774\ud6c4 \ub85c\ube44\uc5d0 \uc788\uc5c8\ub2e4." in unchanged_companion
    assert module.interview_display_fallback(message.replace(primary, primary + " changed"), sources, "C06") is None

def test_e28_record_only_projection_is_exact_and_source_bound(monkeypatch):
    import hashlib
    from crimescene.chat import npc_reviewed_dialogue_display as module
    from crimescene.chat.npc_natural_reply import NEW_EVIDENCE_OPENERS

    quotes = (
        "테스트가 계속 곁에 있었던 것은 아니라는 진술.",
        "기존 알리바이 진술과 일치하지 않는다.",
        "이동 시각과 행선지는 확정되지 않는다.",
    )
    monkeypatch.setattr(module, "_C06_E28_RECORD_DIGESTS", tuple(
        hashlib.sha256(quote.encode("utf-8")).hexdigest() for quote in quotes
    ))
    source = "DOC-1120-E28"
    sources = (source,)
    message = LEGACY_HEADER + "\n" + "\n".join(
        f"“{quote}” (근거: {source})" for quote in quotes
    )
    display = module.reviewed_dialogue_display(message, sources, "C06")
    assert display is not None
    assert "테스트 씨" in display
    assert "진술이 있습니다" in display
    assert "확정되지 않았습니다" in display
    assert "“" not in display
    assert is_valid_stored_display(message, sources, "C06", display)
    legacy = NEW_EVIDENCE_OPENERS["C06"] + "\n" + "\n".join(f"“{q}”" for q in quotes)
    assert is_valid_stored_display(message, sources, "C06", legacy)
    assert render_stored_npc_message(message, sources, character_id="C06", stored_display=legacy) == display
    assert module.reviewed_dialogue_display(message, sources, "C05") is None
    other = "DOC-TEST"
    assert module.reviewed_dialogue_display(message.replace(source, other), (other,), "C06") is None
    assert module.reviewed_dialogue_display(message.replace("확정되지 않는다", "확정된다"), sources, "C06") is None
    assert not is_valid_stored_display(message, sources, "C06", display + " 추가 사실")
