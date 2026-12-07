from copy import deepcopy

import pytest

from crimescene.chat import detective_observation_graph as g
from crimescene.chat import detective_ollama as service


@pytest.fixture
def context():
    return {
        "chapter": "CH01",
        "transcriptsExcluded": False,
        "evidence": [
            {
                "id": "E01",
                "title": "신기범 일정표",
                "body": (
                    "[신기범 개인 일정표 / 2026.10.17 토]\n"
                    "14:00 거래처 자료 대조\n"
                    "17:30 민석 - 본관 CCTV, 후문\n"
                    "19:00 유라 - 건강 확인\n"
                    "19:40 비공개 면담\n"
                    "20:10 윤태식 - 신고 전 상의\n"
                    "21:00 기록실 - 장부 원본 확인 (H)\n\n"
                    "비고: H는 원본에 기재된 별칭이며 "
                    "실명·전화번호는 이 일정표만으로 "
                    "확인할 수 없다. "
                    "본관 내부 기록실 약속은 예정 사항이다."
                ),
                "relations": [],
            },
            {
                "id": "E19",
                "title": "신기범 수신 익명 소포",
                "body": (
                    "과거 자료가 신기범에게 재전달. "
                    "발송인 칸 미기재. "
                    "[비공개 참조]과 같은 서식"
                ),
                "relations": [],
            },
        ],
        "testimonies": [
            {
                "characterId": "C01",
                "characterName": "윤태식",
                "messages": [{
                    "question": (
                        "기록에 '20:10 윤태식 - 신고 전 상의'라고 "
                        "적혀 있는데, 이 일정이 실제로 이루어졌나요? "
                        "당시 어떤 일이 있었는지 설명해 주실 수 있나요?"
                    ),
                    "answer": (
                        "면담이 있었던 건 맞습니다. "
                        "다만 기록에 적힌 것처럼 신고 전 상의를 "
                        "했는지는 정확히 기억하지 못합니다. "
                        "내용은 사적인 문제였고, "
                        "지금 이 사건과 관계없다고 생각합니다."
                    ),
                    "revision": 1,
                    "hasGroundedSource": True,
                }],
            },
            {
                "characterId": "C02",
                "characterName": "문지혜",
                "messages": [
                    {
                        "question": question,
                        "answer": answer,
                        "revision": revision,
                        "hasGroundedSource": False,
                    }
                    for revision, question, answer in [
                        (
                            2,
                            "사건 당일 어떤 일을 하셨나요?",
                            "죄송하지만 그 질문에는 답하기 어렵습니다.",
                        ),
                        (
                            3,
                            "당시 기억나는 특이한 일이 있었나요?",
                            "그 부분은 조금 조심스럽네요.",
                        ),
                        (
                            4,
                            "그 내용을 확인해 줄 사람이 있나요?",
                            "지금은 더 말씀드리기 어려워요.",
                        ),
                    ]
                ],
            },
        ],
    }


def test_graph_sources(context):
    graph = g.build(context)

    assert {
        node.source_id
        for node in graph.nodes
        if node.kind == g.Kind.EVIDENCE
    } == {"E01", "E19"}

    assert sum(
        node.kind == g.Kind.TESTIMONY
        for node in graph.nodes
    ) == 4


def test_every_edge_has_valid_endpoints(context):
    graph = g.build(context)
    nodes = graph.by_id()

    assert all(
        edge.source in nodes and edge.target in nodes
        for edge in graph.edges
    )


def test_actual_uncertainty_link(context):
    findings = g.build(context).unresolved_interviews()

    assert len(findings) == 1

    interview, event, quote = findings[0]

    assert interview.source_id == "C01"
    assert event.source_id == "E01"
    assert event.time == "20:10"
    assert quote in interview.text
    assert "정확히 기억하지 못합니다" in quote


def test_refusal_not_uncertainty_or_denial(context):
    findings = g.build(context).unresolved_interviews()

    assert all(
        interview.source_id != "C02"
        for interview, _, _ in findings
    )


def test_no_link_from_unrelated_question(context):
    context["testimonies"][0]["messages"][0]["question"] = (
        "사건 당일 어떤 일을 하셨나요?"
    )

    assert not g.build(context).unresolved_interviews()


def test_question_does_not_establish_truth(context):
    context["testimonies"][0]["messages"][0]["answer"] = (
        "지금은 더 말씀드리기 어려워요."
    )

    graph = g.build(context)

    assert any(
        edge.relation == g.Relation.ASKED_ABOUT
        for edge in graph.edges
    )

    assert not graph.unresolved_interviews()


def test_overview_combines_actual_records(context):
    reply = g.overview(g.build(context))

    assert reply["evidenceIds"] == ["E01", "E19"]

    assert "20:10 윤태식 - 신고 전 상의" in reply["answer"]
    assert "정확히 기억하지 못합니다" in reply["answer"]
    assert "발송인 칸 미기재" in reply["answer"]
    assert "직접 관련됐는지는" in reply["answer"]


def test_next_action_avoids_repeated_interview(context):
    reply = g.next_action(g.build(context))

    assert reply["evidenceIds"] == ["E01"]
    assert "기존 면담을 반복하기보다" in reply["answer"]
    assert "독립적인" in g.overview(g.build(context))["answer"]


def test_protected_evidence_excluded(context):
    protected = deepcopy(context["evidence"][0])
    protected["id"] = "E30"

    context["evidence"] = [protected]

    graph = g.build(context)

    assert not any(
        node.source_id == "E30"
        for node in graph.nodes
    )

    assert not graph.unresolved_interviews()


def test_protected_transcripts_excluded(context):
    context["transcriptsExcluded"] = True

    graph = g.build(context)

    assert not any(
        node.kind == g.Kind.TESTIMONY
        for node in graph.nodes
    )

    assert not graph.unresolved_interviews()


def test_no_invented_relation(context):
    graph = g.build(context)

    nodes = graph.by_id()

    assert not any(
        {
            nodes[edge.source].source_id,
            nodes[edge.target].source_id,
        } == {"E01", "E19"}
        for edge in graph.edges
    )


def test_explicit_evidence_request_not_overridden(context):
    assert g.try_reply(
        context,
        "E19를 분석해 주세요.",
    ) is None


def test_unknown_question_not_overridden(context):
    assert g.try_reply(
        context,
        "신기범과 H는 어떤 관계인가요?",
    ) is None


def test_pipeline_overview(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected model request")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    result = service.generate_reply(
        context,
        "현재 확보한 증거 중 중요한 내용을 분석해 주세요.",
    )

    assert result["evidenceIds"] == ["E01", "E19"]
    assert "정확히 기억하지 못합니다" in result["answer"]


def test_pipeline_next_action(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_REASONING_V2", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected model request")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    result = service.generate_reply(
        context,
        "그럼 이제 어떻게 할까?",
    )

    assert result["evidenceIds"] == ["E01"]
    assert "기존 면담을 반복하기보다" in result["answer"]
