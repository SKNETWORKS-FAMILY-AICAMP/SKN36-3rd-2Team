import json

import pytest

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_ollama
from crimescene.chat.detective_jobs import DetectiveJobStore
from crimescene.chat.detective_memory import (
    HypothesisError,
    InvestigationMemory,
)


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "evidence": [{
            "id": "E01",
            "title": "일정표",
            "body": (
                "19:00 유라 - 건강 확인\n"
                "19:40 비공개 면담\n"
                "20:10 윤태식 - 신고 전 상의\n"
                "21:00 기록실 - 장부 원본 확인 (H)\n"
                "H의 실명은 확인할 수 없다."
            ),
        }],
        "testimonies": [{
            "characterId": "C01",
            "messages": [{
                "question": "면담 내용은 무엇인가요?",
                "answer": "사적인 문제였습니다.",
            }],
        }],
    }


def selected(context):
    return grounding.select_context(
        context, "E01 신고 장부 분석"
    )


def test_sentence_catalog(context):
    records = selected(context)["records"]
    catalog = grounding.focus_catalog(records)

    assert catalog["R1.1"]["text"] == (
        "19:00 유라 - 건강 확인"
    )

    assert catalog["R1.2"]["text"] == (
        "19:40 비공개 면담"
    )


def test_model_context_preserves_negation(context):
    prompt = grounding.model_context(selected(context))

    text = json.dumps(prompt, ensure_ascii=False)

    assert "H의 실명은 확인할 수 없다." in text
    assert "19:40 유라" not in text


def test_focused_hypothesis(context):
    choice, records = grounding.validate_choice(
        json.dumps({
            "mode": "hypothesis",
            "refs": ["R1"],
            "focuses": ["R1.3", "R1.4"],
            "relation": "possible_link",
        }),
        selected(context),
        "E01 신고 장부 분석",
    )

    answer = grounding.render_reply(choice, records)

    assert "20:10 윤태식 - 신고 전 상의" in answer
    assert "21:00 기록실 - 장부 원본 확인 (H)" in answer
    assert "가능성" in answer
    assert "아직 확인되지 않았습니다" in answer


def test_possible_conflict_not_confirmed(context):
    choice, records = grounding.validate_choice(
        json.dumps({
            "mode": "compare",
            "refs": ["R1", "R2"],
            "focuses": ["R1.3", "R2.1"],
            "relation": "possible_conflict",
        }),
        selected(context),
        "E01 진술 비교",
    )

    answer = grounding.render_reply(choice, records)

    assert "불일치가 있는지 확인" in answer
    assert "거짓말을 했습니다" not in answer
    assert "[NPC 진술" in answer


@pytest.mark.parametrize("refs,focuses,relation", [
    (["R1"], ["R1.99"], "insufficient"),
    (["R1"], ["R2.1"], "insufficient"),
    (["R1"], ["R1.1"], "possible_link"),
    (["R1"], ["R1.1", "R1.1"], "check_sequence"),
    (["R1"], ["R1.1"], "confirmed_guilty"),
])
def test_invalid_inference(
    context, refs, focuses, relation
):
    with pytest.raises(ValueError):
        grounding.validate_choice(
            json.dumps({
                "mode": "hypothesis",
                "refs": refs,
                "focuses": focuses,
                "relation": relation,
            }),
            selected(context),
            "E01 검토",
        )


def test_schema_limits_sentence_ids(context):
    records = selected(context)["records"]
    schema = grounding.response_schema(records)

    allowed = schema["properties"]["focuses"]["items"]["enum"]

    assert "R1.1" in allowed
    assert "R999.1" not in allowed


def test_missing_hypothesis():
    memory = InvestigationMemory()

    with pytest.raises(HypothesisError):
        memory.build_history("가설 99 검토")


def test_invalid_hypothesis_does_not_lock_store(context):
    store = DetectiveJobStore()

    with pytest.raises(
        detective_ollama.DetectiveChatError
    ) as error:
        store.start(
            session_id="session-a",
            scope=("CH01", False),
            question="가설 99 검토",
            context=context,
            validate=lambda: None,
        )

    assert error.value.status_code == 422
    assert store._running is False

    job = store.start(
        session_id="session-a",
        scope=("CH01", False),
        question="가설: 신고와 장부가 관련되어 있다",
        context=context,
        validate=lambda: None,
    )

    assert job["status"] == "succeeded"
