"""Dec 15: scoped E01 confirmation and exact-source C04 record projection."""
import hashlib
from dataclasses import replace

import pytest

from crimescene.chat import npc_reviewed_dialogue_display as display
from crimescene.chat.npc_evidence_dialogue import EvidenceDialogueContext
from crimescene.chat.npc_history_display import is_valid_stored_display, render_stored_npc_message
from crimescene.chat.npc_verified_quotes import LEGACY_HEADER
import test_dec15_last_seen_e01 as e01
from test_ch01_public_responses_p0 import environment, generative_environment  # noqa: F401


@pytest.mark.parametrize("question", [
    "이 일정표에 기록된 면담은 실제로 진행됐나요?",
    "일정표에 적힌 면담이 실제로 있었나요?",
])
def test_e01_exact_confirmation_does_not_synthesize_clock(question, generative_environment):
    state = e01.schedule_state()
    response = replace(e01.schedule_response(), text="면담은 실제로 있었습니다. 내용은 사적인 문제였습니다.")
    evidence = EvidenceDialogueContext(
        session_id=state.session_id, character_id="C01", evidence_id="E01",
        revision=state.revision, first_presentation=True,
    )
    turn = e01.run(state, question, (response,), generative_environment,
                   evidence_dialogue=evidence, evidence_just_presented=True)
    assert turn.display_text == response.text
    assert turn.reply.source_ids == (response.source_id,)
    assert turn.reply.grounded


@pytest.mark.parametrize("question", [
    "19시 40분 면담은 실제로 진행됐나요?",
    "일정표에 적힌 내용을 설명해 주세요.",
    "이 일정표에 기록된 면담은 실제로 진행됐나요? 그리고 범인은 누구죠?",
])
def test_e01_scope(question):
    assert not display.is_e01_meeting_confirmation(question)


# Synthetic record fixture, not production story content.
QUOTES = (
    "기록상 확인 대상 시간의 CCTV 영상은 존재하지 않는다.",
    "12:34: CCTV 2대 전체 OFF. 조작 계정 `test_user`.",
    "13:45 **공용 카드 #8 입장**, 대여자 이름과 서명 **가림**, 출구 기록 없음.",
)


def canonical(quotes=QUOTES, sources=("DOC-1120-E04", "DOC-1120-E04", "DOC-1120-E05")):
    return (LEGACY_HEADER + "\n" + "\n".join(
        f"“{quote}” (근거: {source})" for quote, source in zip(quotes, sources)
    ), tuple(dict.fromkeys(sources)))


@pytest.fixture
def reviewed(monkeypatch):
    monkeypatch.setattr(display, "_C04_RECORD_DIGESTS", tuple(
        hashlib.sha256(q.encode("utf-8")).hexdigest() for q in QUOTES
    ))


def test_c04_projection_is_exact_and_persists(reviewed):
    message, sources = canonical()
    spoken = display.reviewed_dialogue_display(message, sources, "C04")
    assert spoken and "“" not in spoken and "**" not in spoken
    assert all(value in spoken for value in ("12:34", "2대", "test_user", "13:45", "#8", "출구 기록은 없습니다"))
    assert is_valid_stored_display(message, sources, "C04", spoken)
    assert render_stored_npc_message(message, sources, character_id="C04", stored_display=spoken) == spoken
    assert not is_valid_stored_display(message, sources, "C04", spoken + " 제가 조작했습니다.")


@pytest.mark.parametrize("npc,changed,sources", [
    ("C03", False, ("DOC-1120-E04", "DOC-1120-E04", "DOC-1120-E05")),
    ("C04", True, ("DOC-1120-E04", "DOC-1120-E04", "DOC-1120-E05")),
    ("C04", False, ("K-C04-02", "DOC-1120-E04", "DOC-1120-E05")),
])
def test_c04_projection_fails_closed(reviewed, npc, changed, sources):
    quotes = QUOTES if not changed else (QUOTES[0], QUOTES[1].replace("12:34", "12:35"), QUOTES[2])
    message, ids = canonical(quotes, sources)
    assert display.reviewed_dialogue_display(message, ids, npc) is None


def test_c04_missing_quote_rejected(reviewed):
    # A missing quote is never rendered, even when the supplied digest is approved.
    message, sources = canonical(QUOTES[:2], ("E04", "E04"))
    assert display.reviewed_dialogue_display(message, sources, "C04") is None
