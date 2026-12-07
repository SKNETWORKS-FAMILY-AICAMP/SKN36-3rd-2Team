import pytest

from crimescene.chat import detective_intent as intent
from crimescene.chat import detective_ollama as service


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "evidence": [
            {
                "id": "E01",
                "title": "신기범 일정표",
                "body": (
                    "14:00 거래처 자료 대조\n"
                    "19:40 비공개 면담\n"
                    "20:10 윤태식 - 신고 전 상의\n"
                    "21:00 기록실 - 장부 원본 확인 (H)"
                ),
            },
            {
                "id": "E19",
                "title": "재전달 자료",
                "body": (
                    "과거 자료가 신기범에게 재전달. "
                    "발송인 칸 미기재."
                ),
            },
        ],
        "testimonies": [],
    }


@pytest.mark.parametrize("question", [
    "윤태식한테 뭐라고 물어볼까?",
    "윤태식에게 어떤 질문을 할까요?",
    "윤태식한테 뭘 물어봐야 돼?",
    "윤태식에게 질문 추천해 줘.",
])
def test_interview_question_recommendation(
    context, question
):
    result = intent.try_reply(
        context, question, []
    )

    assert result is not None
    assert result["evidenceIds"] == ["E01"]
    assert "윤태식" in result["answer"]
    assert "신고 전 상의" in result["answer"]
    assert "추천 질문" in result["answer"]
    assert "실제로 이루어졌나요?" in result["answer"]
    assert "E19" not in result["answer"]
    assert "우리 가설" not in result["answer"]


def test_followup_retains_interview_target(context):
    result = intent.try_reply(
        context,
        "질문을 뭐라고 할까",
        [{
            "question": "윤태식한테 뭐라고 물어볼까?"
        }],
    )

    assert result["evidenceIds"] == ["E01"]
    assert "윤태식" in result["answer"]
    assert "신고 전 상의" in result["answer"]


def test_missing_target_requests_clarification(context):
    result = intent.try_reply(
        context,
        "질문을 뭐라고 할까",
        [],
    )

    assert result["evidenceIds"] == []
    assert "어떤 인물" in result["answer"]


def test_unrelated_topic_does_not_reuse_target(context):
    result = intent.try_reply(
        context,
        "질문을 뭐라고 할까",
        [
            {
                "question": "윤태식한테 뭐라고 물어볼까?"
            },
            {
                "question": "장부의 의미를 분석해 줘."
            },
        ],
    )

    assert result["evidenceIds"] == []
    assert "어떤 인물" in result["answer"]


def test_unknown_person_does_not_invent_facts(context):
    result = intent.try_reply(
        context,
        "김철수한테 뭐라고 물어볼까?",
        [],
    )

    assert result["evidenceIds"] == []
    assert "직접 연결되는" in result["answer"]
    assert "추천 질문" in result["answer"]


def test_important_evidence_review(context):
    result = intent.try_reply(
        context,
        "현재 확보한 증거 중 중요한 내용을 분석해 주세요.",
        [],
    )

    assert "신고 전 상의" in result["answer"]
    assert "비공개 면담" in result["answer"]
    assert "14:00 거래처 자료 대조" not in result["answer"]
    assert "E01" in result["evidenceIds"]


def test_normal_reasoning_is_preserved(context):
    assert intent.try_reply(
        context,
        "신고랑 장부가 관련 있는 것 같아요.",
        [],
    ) is None


def test_interview_does_not_require_llm(
    context, monkeypatch
):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Interview request called LLM")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    result = service.generate_reply(
        context,
        "윤태식한테 뭐라고 물어볼까?",
    )

    assert "추천 질문" in result["answer"]
    assert result["evidenceIds"] == ["E01"]


def test_protected_evidence_guard_preserved(
    context, monkeypatch
):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    result = service.generate_reply(
        context,
        "E30을 가지고 윤태식한테 뭐라고 물어볼까?",
    )

    assert result["evidenceIds"] == []
    assert "분석할 수 없는 증거" in result["answer"]
