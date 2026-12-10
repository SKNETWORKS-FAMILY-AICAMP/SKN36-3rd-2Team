"""Synthetic regression fixtures; production source quotes are not committed."""
import hashlib
import pytest
from crimescene.chat import npc_reviewed_dialogue_display as module
from crimescene.chat.npc_verified_quotes import LEGACY_HEADER
from crimescene.chat.npc_history_display import is_valid_stored_display, render_stored_npc_message
from crimescene.chat.npc_natural_reply import EXPANDED_NEUTRAL_OPENERS


def canonical(items):
    return LEGACY_HEADER + "\n" + "\n".join(f"“{quote}” (근거: {source})" for source, quote in items)


@pytest.mark.parametrize("npc,items,expected", [
    ("C06", (("DOC-1120-E28", "테스트인물은 내내 옆에 있었던 것은 아니라고 말함; 진술 불일치"),
              ("K-C06-02", "18:00쯤까지 로비에서 동료와 함께 있었고, 그 뒤 동료가 곁을 떠났다."),
              ("K-C06-06", "18:12 이후 복도에 있었다.")),
     "18:00쯤까지 로비에서 동료와 함께 있었어요. 그 뒤 동료가 곁을 떠났어요. "
     "18:12 이후에는 복도에 있었어요.\n기록에는 제가 내내 옆에 있었던 것은 아니라고 진술한 내용과 '진술 불일치' 표시가 있네요."),
    ("C08", (("DOC-1120-E14", "기록일이 검토일보다 앞섬; 담당자 결재가 최종 확인보다 앞선 순서"),),
     "이 자료에는 기록일이 검토일보다 앞서고, 담당자 결재가 최종 확인보다 앞선 순서로 기록되어 있네요."),
])
def test_projection_and_history(monkeypatch, npc, items, expected):
    monkeypatch.setitem(module._REVIEWED, npc, tuple(
        (source, hashlib.sha256(quote.encode("utf-8")).hexdigest()) for source, quote in items))
    message = canonical(items)
    sources = tuple(source for source, _ in items)
    assert module.reviewed_dialogue_display(message, sources, npc) == expected
    assert is_valid_stored_display(message, sources, npc, expected)
    assert not is_valid_stored_display(message, sources, npc, expected + " 미승인 사실입니다.")
    legacy = EXPANDED_NEUTRAL_OPENERS[npc] + "\n" + "\n".join(f"“{quote}”" for _, quote in items)
    assert is_valid_stored_display(message, sources, npc, legacy)
    assert render_stored_npc_message(message, sources, character_id=npc, stored_display=legacy) == expected
    assert render_stored_npc_message(message, sources, character_id=npc, stored_display=expected) == expected
    assert module.reviewed_dialogue_display(message, sources, "C01") is None
    assert module.reviewed_dialogue_display(message, tuple(reversed(sources)), npc) == (expected if len(sources) == 1 else None)
    tampered = list(items)
    tampered[-1] = (tampered[-1][0], tampered[-1][1] + " 추가 사실")
    assert module.reviewed_dialogue_display(canonical(tampered), sources, npc) is None
    assert message == canonical(items)
