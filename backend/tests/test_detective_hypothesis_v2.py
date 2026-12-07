import pytest

from crimescene.chat import detective_grounding as g
from crimescene.chat import detective_hypothesis as h
from crimescene.chat import detective_ollama as service


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "transcriptsExcluded": False,
        "evidence": [{
            "id": "E01",
            "title": "개인 일정표",
            "body": (
                "20:10 윤태식 - 신고 전 상의\n"
                "21:00 기록실 - 장부 원본 확인 (H)\n"
                "H는 별칭이며 실명은 확인할 수 없다."
            ),
        }],
        "testimonies": [{
            "characterId": "C01",
            "characterName": "윤태식",
            "messages": [{
                "question": "신고 전 상의를 했나요?",
                "answer": (
                    "신고 전 상의를 했는지는 "
                    "정확히 기억하지 못합니다."
                ),
                "revision": 12,
                "hasGroundedSource": True,
            }],
        }],
    }


def assess(context, statement):
    selected = g.select_context(context, statement)
    return h.assess(context, selected, statement)


def test_schedule_hypothesis(context):
    result = assess(
        context, "신고랑 장부가 관련 있는 것 같아."
    )

    assert result is not None
    assert result.verdict == "UNVERIFIED"
    assert len(result.findings) == 2

    assert all(
        finding.status == h.FindingStatus.RELATED
        for finding in result.findings
    )

    assert "독립적인 일정" in result.alternative
    assert "기억하지 못합니다" in result.alternative
    assert "장부 원본 확인" in result.next_question


def test_identity_limitation(context):
    result = assess(context, "H가 범인 아닐까?")

    assert result is not None
    assert result.verdict == "UNVERIFIED"
    assert result.findings[0].status == (
        h.FindingStatus.LIMITATION
    )

    assert "실명은 확인할 수 없다" in (
        result.findings[0].quote
    )


def test_unrelated_hypothesis(context):
    assert assess(
        context, "자동차 사고가 원인인 것 같아."
    ) is None


def test_other_alias_is_not_h(context):
    assert assess(
        context, "K가 범인 아닐까?"
    ) is None


def test_no_protected_record(context):
    context["evidence"][0]["id"] = "E30"

    assert assess(
        context, "H가 범인 아닐까?"
    ) is None


def test_empty_retrieval(context):
    assert h.assess(
        context, {"records": []},
        "신고랑 장부가 관련 있는 것 같아."
    ) is None


def test_protected_transcript_not_used(context):
    context["transcriptsExcluded"] = True

    result = assess(
        context, "신고랑 장부가 관련 있는 것 같아."
    )

    assert result is not None
    assert "기억하지 못합니다" not in result.alternative


def test_refusal_is_not_counterevidence(context):
    context["testimonies"][0]["messages"][0]["answer"] = (
        "답변하기 어렵습니다."
    )

    result = assess(
        context, "신고랑 장부가 관련 있는 것 같아."
    )

    assert result.verdict == "UNVERIFIED"
    assert "답변하기 어렵습니다" not in result.alternative


def test_registered_hypothesis(context):
    selected = g.select_context(
        context, "신고와 장부"
    )

    reply = h.try_reply(
        context,
        selected,
        "가설 1 검토해 주세요.",
        hypothesis=(
            "플레이어 가설 1(미검증): "
            "신고와 장부가 관련 있는 것 같다."
        ),
    )

    assert reply is not None
    assert reply["evidenceIds"] == ["E01"]


def test_explicit_evidence_not_silently_omitted(context):
    selected = g.select_context(
        context, "H가 범인 아닐까?"
    )

    assert h.try_reply(
        context,
        selected,
        "E02를 보면 H가 범인 아닐까?",
    ) is None


def test_pipeline_without_generation(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_HYBRID_RAG", "0"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected generation request")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    reply = service.generate_reply(
        context, "H가 범인 아닐까?"
    )

    assert reply["evidenceIds"] == ["E01"]
    assert "정보 제한" in reply["answer"]
