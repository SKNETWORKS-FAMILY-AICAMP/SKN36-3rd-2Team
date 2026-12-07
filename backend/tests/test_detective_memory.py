import time

import pytest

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
            "body": "20:10 신고 전 상의",
        }],
        "testimonies": [],
    }


def test_register_unverified_hypothesis(context):
    memory = InvestigationMemory()

    result = memory.apply_command(
        "가설: 신고와 장부가 관련되어 있다",
        context,
    )

    assert "등록" in result
    assert memory.hypotheses == [{
        "id": 1,
        "text": "신고와 장부가 관련되어 있다",
        "status": "unverified",
    }]


def test_revise_hypothesis(context):
    memory = InvestigationMemory()

    memory.apply_command("가설: 첫 가설", context)
    memory.apply_command(
        "가설 수정 1: 수정한 가설",
        context,
    )

    assert memory.hypotheses[0]["text"] == "수정한 가설"
    assert memory.hypotheses[0]["status"] == "unverified"


def test_withdraw_hypothesis(context):
    memory = InvestigationMemory()

    memory.apply_command("가설: 첫 가설", context)
    memory.apply_command("가설 철회 1", context)

    assert memory.hypotheses == []

    memory.apply_command("가설: 새로운 가설", context)

    assert memory.hypotheses[0]["id"] == 2


def test_general_question_not_registered(context):
    memory = InvestigationMemory()

    assert memory.apply_command(
        "윤태식이 범인 아닐까요?",
        context,
    ) is None

    assert memory.hypotheses == []


@pytest.mark.parametrize("question", [
    "가설:",
    "가설: " + "가" * 121,
    "가설: E30을 근거로 추론",
    "가설: E99가 중요한 증거",
    "가설 수정 99: 존재하지 않는 가설",
    "가설 철회 99",
    "가설 수정",
])
def test_invalid_hypothesis(context, question):
    memory = InvestigationMemory()

    with pytest.raises(HypothesisError):
        memory.apply_command(question, context)


def test_max_hypotheses(context):
    memory = InvestigationMemory()

    for number in range(8):
        memory.apply_command(
            f"가설: 가설 {number}",
            context,
        )

    with pytest.raises(HypothesisError):
        memory.apply_command(
            "가설: 추가 가설",
            context,
        )


def test_bounded_question_memory():
    memory = InvestigationMemory()

    for number in range(20):
        memory.remember_question(f"질문 {number}")

    assert len(memory.questions) == 12
    assert memory.questions[0] == "질문 8"


def test_targeted_hypothesis_review(context):
    memory = InvestigationMemory()

    memory.apply_command("가설: 첫 가설", context)
    memory.apply_command("가설: 두 번째 가설", context)

    history = memory.build_history("가설 1 검토")

    assert history == [{
        "question": "플레이어 가설 1(미검증): 첫 가설",
    }]


def start(store, context, question, *, chapter="CH01",
          protected=False, version="v1"):

    return store.start(
        session_id="session-a",
        scope=(chapter, protected),
        memory_scope=(version, protected),
        question=question,
        context=context,
        validate=lambda: None,
    )


def read(store, *, chapter="CH01",
         protected=False, version="v1"):

    return store.read(
        "session-a",
        (chapter, protected),
        memory_scope=(version, protected),
    )


def test_command_does_not_call_llm(context, monkeypatch):
    store = DetectiveJobStore()

    def forbidden(*args, **kwargs):
        pytest.fail("Hypothesis command called LLM")

    monkeypatch.setattr(
        detective_ollama, "generate_reply", forbidden
    )

    job = start(store, context, "가설: 신고 관련 가설")

    assert job["status"] == "succeeded"
    assert len(read(store)["hypotheses"]) == 1


def test_cross_chapter_memory(context):
    store = DetectiveJobStore()

    start(store, context, "가설: 신고 관련 가설")

    before = read(store)

    assert len(before["turns"]) == 1

    after = read(store, chapter="CH02")

    assert after["turns"] == []
    assert after["hypotheses"] == before["hypotheses"]


def test_protected_scope_clears_memory(context):
    store = DetectiveJobStore()

    start(store, context, "가설: 신고 관련 가설")

    assert read(store, protected=True)["hypotheses"] == []
    assert read(store, protected=False)["hypotheses"] == []


def test_content_version_clears_memory(context):
    store = DetectiveJobStore()

    start(store, context, "가설: 신고 관련 가설")

    assert read(store, version="v2")["hypotheses"] == []


def test_other_session_cannot_read_memory(context):
    store = DetectiveJobStore()

    start(store, context, "가설: 신고 관련 가설")

    result = store.read(
        "session-b",
        ("CH01", False),
        memory_scope=("v1", False),
    )

    assert result["hypotheses"] == []
    assert result["turns"] == []


def test_hypothesis_forwarded_as_unverified(
    context, monkeypatch
):
    store = DetectiveJobStore()
    received = []

    def fake(context, question, *, history=None):
        received.extend(history or [])

        return {
            "answer": "추가 검증이 필요합니다.",
            "evidenceIds": ["E01"],
            "model": "qwen3:1.7b",
        }

    monkeypatch.setattr(
        detective_ollama, "generate_reply", fake
    )

    start(store, context, "가설: 신고 관련 가설")

    start(
        store,
        context,
        "가설 1 검토",
        chapter="CH02",
    )

    deadline = time.monotonic() + 5

    while time.monotonic() < deadline:
        data = read(store, chapter="CH02")

        if data["job"]["status"] == "succeeded":
            break

        time.sleep(0.02)
    else:
        pytest.fail("Inference timeout")

    assert received == [{
        "question": "플레이어 가설 1(미검증): 신고 관련 가설",
    }]

    assert data["hypotheses"][0]["status"] == "unverified"
