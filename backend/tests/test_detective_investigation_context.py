from crimescene.chat import detective_intent as intent
from crimescene.chat.npc_question_normalization import (
    normalize_npc_question,
    RELATION_QUESTION,
    ALIBI_QUESTION,
    MEETING_QUESTION,
)


def context():
    return {
        "chapter": "CH01",
        "evidence": [{
            "id": "E01",
            "title": "신기범 일정표",
            "body": (
                "20:10 윤태식 - 신고 전 상의\n"
                "21:00 기록실 - 장부 원본 확인 (H)"
            ),
        }],
        "testimonies": [
            {
                "characterId": "C01",
                "messages": [{
                    "question": (
                        "기록에 '20:10 윤태식 - 신고 전 상의'"
                        "라고 적혀 있는데 실제로 만났나요?"
                    ),
                    "answer": (
                        "면담이 있었던 건 맞습니다. "
                        "신고 전 상의 여부는 기억하지 못합니다."
                    ),
                    "revision": 12,
                    "hasGroundedSource": True,
                }],
            },
            {
                "characterId": "C02",
                "messages": [{
                    "question": (
                        "그 내용을 확인해 줄 사람이 있나요?"
                    ),
                    "answer": (
                        "지금은 더 말씀드리기 어려워요."
                    ),
                    "revision": 16,
                    "hasGroundedSource": False,
                }],
            },
        ],
    }


def test_latest_testimony_is_global():
    data = context()
    data["testimonies"].reverse()

    latest = intent.latest_testimony(data)

    assert latest["characterId"] == "C02"
    assert latest["revision"] == 16


def test_latest_refusal_not_replaced_by_other_npc():
    result = intent.try_reply(
        context(),
        "방금 받은 진술과 일정표를 비교해 줘.",
        [],
    )

    assert "C02" in result["answer"]
    assert "말씀드리기 어려워요" in result["answer"]
    assert "면담이 있었던 건 맞습니다" not in result["answer"]
    assert "판단하기 어렵습니다" in result["answer"]
    assert result["evidenceIds"] == []


def test_comparison_uses_exact_interview_anchor():
    data = context()
    data["testimonies"].pop()

    result = intent.try_reply(
        data,
        "방금 받은 진술과 일정표를 비교해 줘.",
        [],
    )

    assert "20:10 윤태식" in result["answer"]
    assert "21:00 기록실" not in result["answer"]
    assert result["evidenceIds"] == ["E01"]


def test_recommend_existing_npc_question_contracts():
    result = intent.try_reply(
        context(),
        "문지혜한테 뭐라고 물어볼까?",
        [],
    )

    for question in (
        RELATION_QUESTION,
        ALIBI_QUESTION,
        MEETING_QUESTION,
    ):
        assert question in result["answer"]
        assert normalize_npc_question(question) == question


def test_next_step_after_refusal():
    result = intent.try_reply(
        context(),
        "그럼 이제 어떻게 할까?",
        [],
    )

    assert RELATION_QUESTION in result["answer"]
    assert ALIBI_QUESTION in result["answer"]
    assert "C02" in result["answer"]


def test_previously_asked_question_not_repeated():
    data = context()

    data["testimonies"][1]["messages"].append({
        "question": RELATION_QUESTION,
        "answer": "답하기 어렵습니다.",
        "revision": 17,
        "hasGroundedSource": False,
    })

    questions = intent.unasked_questions(data, "C02")

    assert RELATION_QUESTION not in questions
    assert ALIBI_QUESTION in questions


def test_unknown_chronology_does_not_guess():
    data = context()

    data["testimonies"][0]["messages"][0]["revision"] = 16

    assert intent.latest_testimony(data) is None


def test_protected_transcripts_not_reused():
    data = context()
    data["transcriptsExcluded"] = True

    assert intent.latest_testimony(data) is None
    assert intent.next_investigation_reply(data) is None


def test_missing_revision_does_not_guess():
    data = context()

    for npc in data["testimonies"]:
        for message in npc["messages"]:
            message.pop("revision")

    assert intent.latest_testimony(data) is None
