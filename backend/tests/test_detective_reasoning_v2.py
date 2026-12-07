from copy import deepcopy

import pytest

from crimescene.chat import detective_reasoning as r
from crimescene.chat import detective_ollama as service
from crimescene.chat.detective_state import ConversationState


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "transcriptsExcluded": False,
        "evidence": [{
            "id": "E01",
            "title": "개인 일정표",
            "body": (
                "19:40 비공개 면담\n"
                "20:10 윤태식 - 신고 전 상의\n"
                "21:00 기록실 - 장부 원본 확인 (H)"
            ),
        }],
        "testimonies": [
            {
                "characterId": "C01",
                "characterName": "윤태식",
                "messages": [{
                    "question": (
                        "20:10 윤태식 - 신고 전 상의 "
                        "일정이 실제로 이루어졌나요?"
                    ),
                    "answer": (
                        "면담이 있었던 건 맞습니다. "
                        "다만 신고 전 상의를 했는지는 "
                        "정확히 기억하지 못합니다. "
                        "내용은 사적인 문제였습니다."
                    ),
                    "revision": 12,
                    "hasGroundedSource": True,
                }],
            },
            {
                "characterId": "C02",
                "characterName": "문지혜",
                "messages": [{
                    "question": "그날 무엇을 했나요?",
                    "answer": "답하기 어렵습니다.",
                    "revision": 16,
                    "hasGroundedSource": False,
                }],
            },
        ],
    }


def test_latest(context):
    state = ConversationState.from_context(context)
    assert state.latest().character_id == "C02"
    assert state.latest("C01").revision == 12


def test_named_target(context):
    state = ConversationState.from_context(context)
    assert state.resolve(
        "윤태식 진술이 일정표와 일치해?", []
    ).character_id == "C01"


def test_recent_target(context):
    state = ConversationState.from_context(context)
    assert state.resolve(
        "방금 받은 진술을 비교해 줘", []
    ).character_id == "C02"


def test_previous_target(context):
    state = ConversationState.from_context(context)
    assert state.resolve(
        "그 진술을 비교해 줘",
        [{"question": "윤태식 진술을 분석해 줘"}],
    ).character_id == "C01"


def test_ambiguous_target(context):
    state = ConversationState.from_context(context)
    assert state.resolve(
        "윤태식과 문지혜 진술 비교", []
    ) is None


def test_protected_transcripts(context):
    context["transcriptsExcluded"] = True
    state = ConversationState.from_context(context)
    assert not state.interviews
    assert state.latest() is None


def test_ambiguous_revision(context):
    context["testimonies"][0]["messages"][0]["revision"] = 16
    assert ConversationState.from_context(context).latest() is None


def test_schedule_extraction(context):
    events = r.scheduled_events(context)
    assert len(events) == 2

    event = next(
        item for item in events
        if item.character == "윤태식"
    )

    assert event.time == "20:10"
    assert event.topic == "신고 전 상의"


def test_uncertainty_assessment(context):
    state = ConversationState.from_context(context)
    interview = state.latest("C01")

    event = r.select_event(
        context,
        interview,
        "윤태식 진술이 일정표와 일치해?",
    )

    assert event is not None

    result = r.assess(event, interview)

    assert result.status == (
        r.TestimonyStatus.EXPLICIT_UNCERTAINTY
    )

    assert result.supporting_quote in interview.answer
    assert result.event.evidence_id == "E01"


@pytest.mark.parametrize("answer", [
    "신고 전 상의 여부는 확인했습니다.",
    "면담 시각을 정확히 기억하지 못합니다.",
    "신고 전 상의를 했는지는 기억하지 못한다고 말한 적 없습니다.",
    "그 질문에는 답하기 어렵습니다.",
])
def test_no_false_uncertainty(answer):
    assert r.uncertainty_quote(
        "신고 전 상의", answer
    ) is None


def test_no_wrong_npc(context):
    assert r.try_reply(
        context,
        "방금 받은 진술과 일정표를 비교해 줘",
        [],
    ) is None


def test_protected_evidence(context):
    protected = deepcopy(context["evidence"][0])
    protected["id"] = "E30"
    context["evidence"] = [protected]

    assert r.scheduled_events(context) == []


def test_ambiguous_schedule(context):
    context["evidence"][0]["body"] += (
        "\n22:00 윤태식 - 별도 면담"
    )

    context["testimonies"][0]["messages"][0]["question"] = (
        "어떤 일이 있었나요?"
    )

    state = ConversationState.from_context(context)

    assert r.select_event(
        context,
        state.latest("C01"),
        "윤태식 일정표와 진술 비교",
    ) is None


def test_pipeline(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected model request")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    result = service.generate_reply(
        context,
        "윤태식 진술이 일정표와 일치해?",
    )

    assert result["evidenceIds"] == ["E01"]
    assert "기억하지 못한다고" in result["answer"]
    assert "20:10" in result["answer"]
    assert "문지혜" not in result["answer"]



def test_actual_c01_uncertainty():
    answer = (
        "면담이 있었던 건 맞습니다. "
        "다만 기록에 적힌 것처럼 신고 전 상의를 했는지는 "
        "정확히 기억하지 못합니다. "
        "내용은 사적인 문제였고, "
        "지금 이 사건과 관계없다고 생각합니다."
    )

    quote = r.uncertainty_quote(
        "신고 전 상의", answer
    )

    assert quote == (
        "다만 기록에 적힌 것처럼 신고 전 상의를 했는지는 "
        "정확히 기억하지 못합니다"
    )


@pytest.mark.parametrize("answer", [
    "기록에 적힌 것처럼 신고 전 상의를 했습니다.",
    "기록에 적힌 것처럼 신고 전 상의를 하지 않았습니다.",
    "기록에 적힌 것처럼 신고 전 상의를 했는지는 "
    "기억하지 못한다고 말한 적 없습니다.",
    "기록에 적힌 것처럼 면담 시각은 "
    "정확히 기억하지 못합니다.",
])
def test_actual_c01_uncertainty_negative_controls(answer):
    assert r.uncertainty_quote(
        "신고 전 상의", answer
    ) is None
