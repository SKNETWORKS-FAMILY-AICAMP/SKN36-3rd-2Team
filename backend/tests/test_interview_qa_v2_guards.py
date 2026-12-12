import pytest

from crimescene.chat.npc_fallback import (
    contextual_refusals,
    evidence_refusal,
)
from crimescene.chat.npc_required_interview_fallback import (
    _SHORT_COUNSELING_QUESTIONS,
)
from crimescene.chat.npc_verified_quotes import (
    is_renderable_quote,
)
from crimescene.chat.npc_history_display import (
    is_valid_stored_display,
)
from crimescene.retriever.npc_response_gate import (
    FALLBACK_REPLY,
)


@pytest.mark.parametrize("quote", [
    "플레이어가 제시한 공개 자료",
    "플레이어가 제시한 공개 자료입니다.",
])
def test_internal_evidence_header_is_not_a_quote(quote):
    assert not is_renderable_quote(quote)


def test_real_document_quote_remains_renderable():
    assert is_renderable_quote(
        "당시 작성한 상담 기록입니다."
    )


@pytest.mark.parametrize("question", [
    "이증거가너한테있는이유가뭐야",
    "상담연락기록이왜너한테있어",
    "백서윤상담기록이왜너한테있어",
])
def test_reproduced_counseling_questions(question):
    assert question in _SHORT_COUNSELING_QUESTIONS


@pytest.mark.parametrize("npc, evidence", [
    ("C05", ("E15",)),
    ("C08", ("E18",)),
])
def test_character_refusal_is_safe_and_restorable(npc, evidence):
    display = evidence_refusal(npc, evidence)

    assert display
    assert display in contextual_refusals(npc)

    assert is_valid_stored_display(
        FALLBACK_REPLY,
        (),
        npc,
        display,
    )


def test_refusal_does_not_authorize_combination():
    assert evidence_refusal(
        "C08", ("E14", "E18")
    ) is None


def test_refusal_not_shared_between_npcs():
    assert evidence_refusal(
        "C01", ("E18",)
    ) is None
