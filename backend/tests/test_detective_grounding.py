import json

import httpx
import pytest

from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_ollama as service


E01 = """[신기범 개인 일정표 / 2026.10.17 토]
14:00 거래처 자료 대조
17:30 민석 - 본관 CCTV, 후문
19:00 유라 - 건강 확인
19:40 비공개 면담
20:10 윤태식 - 신고 전 상의
21:00 기록실 - 장부 원본 확인 (H)

비고: H는 원본에 기재된 별칭이며 실명·전화번호는 이 일정표만으로 확인할 수 없다. 본관 내부 기록실 약속은 예정 사항이다."""


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "evidence": [{
            "id": "E01",
            "title": "신기범 일정표",
            "body": E01,
            "documents": [{
                "title": "일정표",
                "body": E01,
            }],
        }],
        "testimonies": [{
            "characterId": "C01",
            "messages": [{
                "question": "면담 내용은 무엇인가요?",
                "answer": "사적인 문제였습니다.",
            }],
        }],
    }


def render(context, question, mode="review"):
    selected = grounding.select_context(
        context, question
    )

    ref = next(
        item["ref"]
        for item in selected["records"]
        if item["id"] == "E01"
    )

    choice, records = grounding.validate_choice(
        json.dumps({
            "mode": mode,
            "refs": [ref],
        }),
        selected,
        question,
    )

    return grounding.render_reply(choice, records)


def test_original_schedule_preserved(context):
    reply = render(context, "E01 분석")

    assert E01 in reply
    assert "19:00 유라 - 건강 확인" in reply
    assert "19:40 비공개 면담" in reply
    assert "19:40 유라" not in reply


def test_negative_expression_preserved(context):
    reply = render(context, "H는 누구인가요?", "identity")

    assert "확인할 수 없다" in reply
    assert "확인할 수 있습니다" not in reply


def test_alias_identity_not_invented(context):
    reply = render(context, "H는 누구인가요?", "identity")

    assert "H는 신기범의 별칭" not in reply
    assert "H는 원본에 기재된 별칭" in reply


def test_scheduled_event_not_actual_event(context):
    reply = render(context, "E01 시간 분석", "timeline")

    assert "예정 사항" in reply
    assert "면담이 이루어졌습니다" not in reply
    assert "기록된 일정과 실제 행동은 다를 수 있습니다" in reply


def test_player_hypothesis_not_fact(context):
    reply = render(context, "H가 범인 아닐까요?", "hypothesis")

    assert "가설" in reply
    assert "H가 범인입니다" not in reply
    assert "반박할 독립적인 증거" in reply


def test_testimony_distinct_from_fact(context):
    selected = grounding.select_context(
        context, "C01 진술"
    )

    ref = next(
        item["ref"]
        for item in selected["records"]
        if item["type"] == "testimony"
    )

    choice, records = grounding.validate_choice(
        json.dumps({
            "mode": "review",
            "refs": [ref],
        }),
        selected,
        "C01 진술",
    )

    reply = grounding.render_reply(choice, records)

    assert "[NPC 진술" in reply
    assert "사적인 문제였습니다." in reply


@pytest.mark.parametrize("raw", [
    '{"mode":"review","refs":["R999"]}',
    '{"mode":"review","refs":["R1","R1"]}',
    '{"mode":"review","refs":[]}',
    '{"mode":"guilty","refs":["R1"]}',
    '{"mode":"review","refs":["R1"],"fact":"범인은 H"}',
])
def test_invalid_choice_rejected(context, raw):
    selected = grounding.select_context(
        context, "기록 분석"
    )

    with pytest.raises(ValueError):
        grounding.validate_choice(
            raw, selected, "기록 분석"
        )


def test_explicit_requested_evidence_required(context):
    selected = grounding.select_context(
        context, "E01 분석"
    )

    with pytest.raises(ValueError):
        grounding.validate_choice(
            '{"mode":"unknown","refs":[]}',
            selected,
            "E01 분석",
        )


def test_unknown_without_evidence():
    reply = grounding.render_reply(
        grounding.GroundedChoice(
            mode="unknown",
            refs=[],
        ),
        [],
    )

    assert "근거를 찾지 못했습니다" in reply


def test_no_partial_sentence():
    text = "가" * 700 + " 확인할 수 없다."

    assert grounding.complete_segments(text) == []


def test_duplicate_documents_removed(context):
    records = grounding.collect_records(context)

    evidence = [
        item for item in records
        if item["type"] == "evidence"
    ]

    assert len(evidence) == 1


def test_protected_evidence_excluded(context):
    context["evidence"].append({
        "id": "E30",
        "title": "보호 기록",
        "body": "보호 내용",
    })

    records = grounding.collect_records(context)

    assert all(item["id"] != "E30" for item in records)


def test_old_testimony_is_searchable(context):
    context["testimonies"][0]["messages"] = [
        {
            "question": "중요한 신고 관련 질문",
            "answer": "신고 관련 진술입니다.",
        },
        *[
            {"question": f"질문{i}", "answer": f"일반 답변{i}"}
            for i in range(20)
        ],
    ]

    selected = grounding.select_context(
        context, "C01 신고 관련 진술"
    )

    assert any(
        item["text"] == "신고 관련 진술입니다."
        for item in selected["records"]
    )


def test_previous_ai_error_not_forwarded(
    monkeypatch, context
):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    def handler(request):
        payload = json.loads(request.content)

        prompt = json.loads(
            payload["messages"][-1]["content"]
        )

        assert "H가 신기범이다" not in json.dumps(
            prompt, ensure_ascii=False
        )

        assert prompt["previousConversation"] == [{
            "question": "H는 누구인가요?"
        }]

        ref = next(
            item["ref"]
            for item in prompt["investigation"]["records"]
            if item["id"] == "E01"
        )

        return httpx.Response(200, json={
            "done": True,
            "done_reason": "stop",
            "message": {
                "content": json.dumps({
                    "mode": "identity",
                    "refs": [ref],
                }),
            },
        })

    real_client = httpx.Client

    monkeypatch.setattr(
        service.httpx,
        "Client",
        lambda **kwargs: real_client(
            transport=httpx.MockTransport(handler),
            **kwargs,
        ),
    )

    result = service.generate_reply(
        context,
        "그럼 H가 누군지 알 수 있나요?",
        history=[{
            "question": "H는 누구인가요?",
            "answer": "H가 신기범이다",
        }],
    )

    assert "H가 신기범이다" not in result["answer"]
    assert "확인할 수 없다" in result["answer"]
