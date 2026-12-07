import pytest

from crimescene.chat import detective_collaboration as c
from crimescene.chat import detective_grounding as g
from crimescene.chat import detective_ollama as service


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "transcriptsExcluded": False,
        "evidence": [
            {
                "id": "E01",
                "title": "개인 일정표",
                "body": (
                    "20:10 윤태식 - 신고 전 상의\n"
                    "21:00 기록실 - 장부 원본 확인 (H)"
                ),
            },
            {
                "id": "E19",
                "title": "익명 소포",
                "body": "발송인 칸은 미기재 상태다.",
            },
        ],
        "testimonies": [{
            "characterId": "C02",
            "characterName": "문지혜",
            "messages": [{
                "question": "어떤 일을 하셨나요?",
                "answer": "지금은 더 말씀드리기 어려워요.",
                "revision": 18,
                "hasGroundedSource": False,
            }],
        }],
    }


def test_interview_refinement(context):
    result = c.try_reply(
        context,
        "질문을 좀 더 구체적으로 만들어 줘.",
        [{"question": "윤태식한테 뭐라고 물어볼까?"}],
    )

    assert result["evidenceIds"] == ["E01"]
    assert "윤태식" in result["answer"]
    assert "20:10" in result["answer"]
    assert "실제로 몇 시" in result["answer"]
    assert "문지혜" not in result["answer"]


def test_refinement_does_not_reuse_stale_target():
    task = c.interview_task(
        "질문을 좀 더 구체적으로 만들어 줘.",
        [
            {"question": "윤태식한테 뭐라고 물어볼까?"},
            {"question": "장부를 분석해 줘."},
        ],
    )

    assert task.target is None


def test_explicit_target_switch():
    task = c.interview_task(
        "문지혜한테는 뭐라고 물어볼까?",
        [{"question": "윤태식한테 뭐라고 물어볼까?"}],
    )

    assert task.target == "문지혜"


def test_overview_source_diversity(context):
    result = c.overview_reply(context)

    assert result["evidenceIds"] == ["E01", "E19"]
    assert "발송인 칸은 미기재" in result["answer"]
    assert "실제로 이루어졌는지" in result["answer"]


def test_latest_public_name(context):
    result = c.recent_reply(
        context,
        "방금 받은 진술과 일정표를 비교해 줘.",
    )

    assert "문지혜" in result["answer"]
    assert "지금은 더 말씀드리기 어려워요." in result["answer"]
    assert "윤태식" not in result["answer"]
    assert result["evidenceIds"] == []


def test_next_action(context):
    result = c.next_reply(
        context,
        "그럼 이제 어떻게 할까?",
        [],
    )

    assert "문지혜" in result["answer"]
    assert "다음 질문" in result["answer"]
    assert "다른 기록을 조사" in result["answer"]


def test_protected_overview(context):
    context["evidence"].append({
        "id": "E30",
        "title": "보호 기록",
        "body": "신고 PROTECTED_SENTINEL",
    })

    result = c.overview_reply(context)

    assert "E30" not in result["evidenceIds"]
    assert "PROTECTED_SENTINEL" not in result["answer"]


def test_protected_testimony(context):
    context["transcriptsExcluded"] = True

    result = c.recent_reply(
        context,
        "방금 받은 진술과 일정표를 비교해 줘.",
    )

    assert "문지혜" not in result["answer"]


def test_only_displayed_citations():
    records = [
        {
            "ref": "R1",
            "type": "evidence",
            "id": "E01",
            "title": "일정표",
            "text": "신고 전 상의",
        },
        {
            "ref": "R2",
            "type": "evidence",
            "id": "E19",
            "title": "소포",
            "text": "발송인 미기재",
        },
    ]

    choice = g.GroundedChoice(
        mode="review",
        refs=["R1", "R2"],
        focuses=["R1.1"],
        relation="insufficient",
    )

    updated, displayed = c.align_citations(
        choice, records, "기록을 분석해 줘."
    )

    assert updated.focuses == ["R1.1"]
    assert [item["id"] for item in displayed] == ["E01"]


def test_explicit_citation_preserved():
    records = [
        {
            "ref": "R1",
            "type": "evidence",
            "id": "E01",
            "title": "일정표",
            "text": "신고 전 상의",
        },
        {
            "ref": "R2",
            "type": "evidence",
            "id": "E19",
            "title": "소포",
            "text": "발송인 미기재",
        },
    ]

    choice = g.GroundedChoice(
        mode="compare",
        refs=["R1", "R2"],
        focuses=["R1.1"],
        relation="insufficient",
    )

    updated, displayed = c.align_citations(
        choice, records, "E01과 E19를 비교해 줘."
    )

    assert updated.focuses == []
    assert len(displayed) == 2

    answer = g.render_reply(updated, displayed)

    assert "E01" in answer
    assert "E19" in answer


def test_followup_pipeline_without_llm(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "1"
    )
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_HYBRID_RAG", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Follow-up unexpectedly called Ollama")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    result = service.generate_reply(
        context,
        "질문을 좀 더 구체적으로 만들어 줘.",
        history=[
            {"question": "윤태식한테 뭐라고 물어볼까?"}
        ],
    )

    assert result["evidenceIds"] == ["E01"]
    assert "윤태식" in result["answer"]
    assert "20:10" in result["answer"]
