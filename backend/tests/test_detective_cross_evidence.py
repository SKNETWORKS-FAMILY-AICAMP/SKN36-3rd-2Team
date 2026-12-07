from copy import deepcopy

import pytest

from crimescene.chat import detective_public_claims as claims
from crimescene.chat import detective_cross_evidence as engine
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
            },
            {
                "id": "E11",
                "title": "수정 전 기념앨범 원본",
                "body": "최종본에서 지워진 이름 자리와 원본 단체사진 대조",
            },
            {
                "id": "E19",
                "title": "신기범 수신 익명 소포",
                "body": (
                    "과거 자료가 신기범에게 재전달. "
                    "발송인 칸 미기재. "
                    "[비공개 참조]과 같은 서식"
                ),
            },
            {
                "id": "E20",
                "title": "신기범의 일정 알림과 미발송 메일",
                "body": (
                    "두 부분: PC 일정 알림(20시대 이사장 면담 예정 한 줄) / "
                    "미발송 메일(2016/2026 거래 코드 공통성 암시)"
                ),
            },
        ],
        "testimonies": [{
            "characterId": "C01",
            "characterName": "윤태식",
            "messages": [{
                "question": (
                    "기록에 '20:10 윤태식 - 신고 전 상의'라고 "
                    "적혀 있는데, 이 일정이 실제로 이루어졌나요?"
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
        }],
    }


def test_catalog_matches_actual_sources(context):
    assert len(claims.collect(context)) == 8


def test_uncollected_evidence_not_loaded(context):
    context["evidence"] = context["evidence"][:1]

    assert {
        item.evidence_id
        for item in claims.collect(context)
    } == {"E01"}


def test_changed_source_invalidates_claim(context):
    context["evidence"][3]["body"] += " 변경된 기록"

    assert not any(
        item.evidence_id == "E20"
        for item in claims.collect(context)
    )


def test_protected_source_not_loaded(context):
    context["evidence"][3]["id"] = "E30"

    assert not any(
        item.evidence_id in {"E20", "E30"}
        for item in claims.collect(context)
    )


def test_shared_topics_are_not_proof(context):
    groups = engine.group_claims(claims.collect(context))

    reply = engine.compare(groups, {"E01", "E20"})

    assert reply["evidenceIds"] == ["E01", "E20"]
    assert "거래" in reply["answer"]
    assert "20시대" in reply["answer"]
    assert "아직 확인되지 않았습니다" in reply["answer"]


@pytest.mark.parametrize("pair", [
    {"E11", "E20"},
    {"E11", "E01"},
])
def test_no_false_relation(context, pair):
    groups = engine.group_claims(claims.collect(context))

    reply = engine.compare(groups, pair)

    assert reply["evidenceIds"] == sorted(pair)
    assert "직접 일치하는 조사 주제" in reply["answer"]
    assert "모순된다는 근거도 부족합니다" in reply["answer"]


def test_hypothesis_with_new_evidence(context):
    groups = engine.group_claims(claims.collect(context))

    reply = engine.assess_hypothesis(
        context,
        groups,
        "신고와 장부가 관련되어 있다.",
    )

    assert reply["evidenceIds"] == ["E01", "E20"]
    assert "간접 관련 기록" in reply["answer"]
    assert "2016" in reply["answer"]
    assert "정확히 기억하지 못합니다" in reply["answer"]
    assert "미검증 유지" in reply["answer"]


def test_dynamic_overview(context):
    groups = engine.group_claims(claims.collect(context))
    reply = engine.overview(context, groups)

    assert reply["evidenceIds"] == [
        "E01", "E11", "E19", "E20"
    ]

    assert "거래 코드" in reply["answer"]
    assert "삭제된 이름" in reply["answer"]
    assert "발송 경로" in reply["answer"]


def test_new_evidence_not_visible_before_acquisition(context):
    before = deepcopy(context)

    before["evidence"] = [
        item for item in before["evidence"]
        if item["id"] in {"E01", "E19"}
    ]

    assert engine.try_reply(
        before, "현재 수사 방향을 검토해 줘.", []
    ) is None


@pytest.mark.parametrize("question", [
    "새롭게 확보한 자료까지 고려하면 기존 수사 방향을 바꿔야 할까?",
    "E11와 E20를 비교해서 같은 사건을 설명하는 기록인지 판단해 줘.",
    "E11와 E01 사이에 연결되는 부분이 있는지 근거를 들어 설명해 줘.",
    "새로운 증거를 반영해서 가설 1의 지지 근거와 반박 근거를 다시 검토해 줘.",
    "네가 지금 가장 의심스럽게 보는 부분은 뭐야? 내가 놓친 가능성도 알려줘.",
    "이미 확인한 질문은 제외하고 지금 해야 할 조사를 추천해 줘.",
])
def test_progression_pipeline_without_model(
    monkeypatch, context, question
):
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
        question,
        history=[{
            "question": (
                "플레이어 가설 1(미검증): "
                "신고와 장부가 관련되어 있다."
            )
        }],
    )

    assert result["evidenceIds"]
    assert set(result["evidenceIds"]).issubset(
        {"E01", "E11", "E19", "E20"}
    )


def test_protected_transcripts_not_rendered(context):
    context["transcriptsExcluded"] = True

    groups = engine.group_claims(claims.collect(context))

    reply = engine.overview(context, groups)

    assert "정확히 기억하지 못합니다" not in reply["answer"]


def test_protected_evidence_request_blocked(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "1"
    )

    reply = service.generate_reply(
        context, "E30을 분석해 줘."
    )

    assert reply["evidenceIds"] == []



def test_extended_catalog_covers_actual_evidence(context, monkeypatch):
    # Disable all hand-authored metadata. Use the same real
    # CASE-001 documents as uncatalogued runtime records.
    monkeypatch.setattr(claims, "CATALOG", ())

    records = claims.collect_extended(context)

    assert {item.evidence_id for item in records} == {
        "E01", "E11", "E19", "E20"
    }

    assert all(
        item.status == "RAW_RECORD"
        for item in records
    )


def test_extended_catalog_preserves_actual_source(context):
    records = claims.collect_extended(context)

    assert any(
        "17:30 민석 - 본관 CCTV, 후문" in item.quote
        for item in records
        if item.evidence_id == "E01"
    )


def test_extended_catalog_no_uncollected_data(context):
    context["evidence"] = context["evidence"][:1]

    assert {
        item.evidence_id
        for item in claims.collect_extended(context)
    } == {"E01"}


def test_extended_catalog_protected_data(context):
    context["evidence"][3]["id"] = "E30"

    assert not any(
        item.evidence_id in {"E20", "E30"}
        for item in claims.collect_extended(context)
    )


def test_new_hypothesis_is_not_a_fact(context):
    groups = engine.group_claims(
        claims.collect(context)
    )

    reply = engine.propose(groups)

    assert reply is not None
    assert "새로운 조사 가설(미검증)" in reply["answer"]
    assert "대안 가설" in reply["answer"]
    assert set(reply["evidenceIds"]) == {"E01", "E20"}


def test_prioritized_investigation(context):
    groups = engine.group_claims(
        claims.collect(context)
    )

    reply = engine.prioritize(context, groups)

    assert reply is not None
    assert "다음 조사 순서" in reply["answer"]
    assert set(reply["evidenceIds"]) == {"E01", "E20"}


def test_investigation_goals_have_distinct_responses(context):
    replies = [
        engine.try_reply(
            context,
            question,
            [],
        )
        for question in [
            "현재 수사 방향을 검토해 줘.",
            "내가 놓친 가능성은 뭐야?",
            "다음 조사 행동을 추천해 줘.",
        ]
    ]

    assert all(reply is not None for reply in replies)

    assert len({
        reply["answer"] for reply in replies
    }) == 3


def test_generic_evidence_comparison(context, monkeypatch):
    monkeypatch.setattr(claims, "CATALOG", ())

    reply = engine.try_reply(
        context,
        "E11과 E20를 비교해 줘.",
        [],
    )

    assert reply["evidenceIds"] == ["E11", "E20"]
    assert "2016/2026" in reply["answer"]
    assert "지워진 이름" in reply["answer"]



@pytest.mark.parametrize("statement, expected", [
    (
        "E19에 발송인이 기재되어 있지 않다.",
        "SUPPORTED",
    ),
    (
        "E19에 발송인이 기재되어 있다.",
        "REFUTED",
    ),
    (
        "E01만으로 H의 실명을 확인할 수 있다.",
        "REFUTED",
    ),
    (
        "E20에 이사장 면담 일정이 기록되어 있다.",
        "SUPPORTED",
    ),
    (
        "E20에 이사장 면담 일정이 없다.",
        "REFUTED",
    ),
    (
        "20시대에 이사장 면담이 실제로 이루어졌다.",
        "UNVERIFIED",
    ),
    (
        "신고와 장부가 관련되어 있다.",
        "UNVERIFIED",
    ),
])
def test_actual_claim_verdict(context, statement, expected):
    from crimescene.chat import detective_claim_verdict as v

    result = v.assess(context, statement)

    assert result.verdict.value == expected

    for finding in result.findings:
        assert finding.evidence_id in {
            "E01", "E19", "E20"
        }


def test_verdict_no_uncollected_source(context):
    from crimescene.chat import detective_claim_verdict as v

    context["evidence"] = [
        item for item in context["evidence"]
        if item["id"] != "E19"
    ]

    result = v.assess(
        context,
        "E19에 발송인이 기재되어 있다.",
    )

    assert result.verdict == v.Verdict.UNVERIFIED
    assert not result.findings


def test_verdict_rejects_changed_source(context):
    from crimescene.chat import detective_claim_verdict as v

    item = next(
        item for item in context["evidence"]
        if item["id"] == "E19"
    )

    item["body"] += " 변경된 기록"
    item["documents"] = []

    result = v.assess(
        context,
        "E19에 발송인이 기재되어 있다.",
    )

    assert result.verdict == v.Verdict.UNVERIFIED


def test_verdict_does_not_use_player_claim_as_fact(context):
    from crimescene.chat import detective_claim_verdict as v

    result = v.try_reply(
        context,
        "가설 1을 검토해 줘.",
        [{
            "question": (
                "플레이어 가설 1(미검증): "
                "E19에 발송인이 기재되어 있다."
            )
        }],
    )

    assert result["evidenceIds"] == ["E19"]
    assert "반박 근거" in result["answer"]


def test_verdict_wrong_hypothesis_id(context):
    from crimescene.chat import detective_claim_verdict as v

    result = v.try_reply(
        context,
        "가설 2를 검토해 줘.",
        [{
            "question": (
                "플레이어 가설 1(미검증): "
                "E19에 발송인이 기재되어 있다."
            )
        }],
    )

    assert result is None


def test_conflicting_verdict_aggregation():
    from crimescene.chat import detective_claim_verdict as v
    from types import SimpleNamespace

    # Unit-level truth table, not synthetic case content.
    findings = [
        SimpleNamespace(verdict=v.Verdict.SUPPORTED),
        SimpleNamespace(verdict=v.Verdict.REFUTED),
    ]

    assert v.aggregate(findings) == v.Verdict.CONFLICTING


def test_direct_verdict_pipeline(monkeypatch, context):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected model call")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    reply = service.generate_reply(
        context,
        "E19에 발송인이 기재되어 있다.",
    )

    assert reply["evidenceIds"] == ["E19"]
    assert "반박 근거" in reply["answer"]



def test_investigation_multiple_leads(context):
    from crimescene.chat import detective_investigation as inv

    leads = inv.build_leads(context)

    assert len(leads) >= 2
    assert len({lead.id for lead in leads}) == len(leads)
    assert any(lead.topic == "거래" for lead in leads)

    assert all(
        set(lead.evidence_ids)
        <= {"E01", "E11", "E19", "E20"}
        for lead in leads
    )


def test_investigation_stable_lead_ids(context):
    from crimescene.chat import detective_investigation as inv

    before = {
        lead.id for lead in inv.build_leads(context)
    }

    context["evidence"].reverse()

    after = {
        lead.id for lead in inv.build_leads(context)
    }

    assert before == after


def test_investigation_recompute_after_acquisition(context):
    from crimescene.chat import detective_investigation as inv

    before = deepcopy(context)
    before["evidence"] = [
        e for e in before["evidence"]
        if e["id"] != "E20"
    ]

    assert not any(
        "E20" in lead.evidence_ids
        for lead in inv.build_leads(before)
    )

    assert any(
        "E20" in lead.evidence_ids
        for lead in inv.build_leads(context)
    )


def test_investigation_does_not_repeat_interview(context):
    from crimescene.chat import detective_investigation as inv

    actions = inv.build_actions(context)

    action = next(
        a for a in actions
        if "20:10 윤태식" in a.subject
    )

    assert action.status == "UNRESOLVED"
    assert "동일한 질문을 반복하지 말고" in action.instruction
    assert "독립적인 기록" in action.instruction


def test_investigation_uncertainty_is_not_conflict(context):
    from crimescene.chat import detective_investigation as inv

    reply = inv.render_conflicts(context)

    assert "상충: 0건" in reply["answer"]
    assert "모순이나 거짓말은 아닙니다" in reply["answer"]


def test_investigation_explicit_conflict(context):
    from crimescene.chat import detective_investigation as inv

    # Counterfactual unit test of the real schedule topic.
    # These are not production NPC records.
    original = context["testimonies"][0]["messages"][0]

    context["testimonies"][0]["messages"] = [
        {
            **original,
            "revision": 1,
            "answer": "20:10에 신고 전 상의를 했습니다.",
        },
        {
            **original,
            "revision": 2,
            "answer": "20:10에 신고 전 상의를 하지 않았습니다.",
        },
    ]

    reviews = inv.event_reviews(context)

    target = next(
        item for item in reviews
        if item["event"].time == "20:10"
    )

    assert target["status"] == "CONFLICTING_TESTIMONY"

    reply = inv.render_conflicts(context)

    assert "상충: 1건" in reply["answer"]


def test_investigation_wrong_time_not_conflict(context):
    from crimescene.chat import detective_investigation as inv

    original = context["testimonies"][0]["messages"][0]

    context["testimonies"][0]["messages"] = [
        {
            **original,
            "revision": 1,
            "answer": "20:10에 신고 전 상의를 했습니다.",
        },
        {
            **original,
            "revision": 2,
            "answer": "21:00에 신고 전 상의를 하지 않았습니다.",
        },
    ]

    assert "상충: 0건" in inv.render_conflicts(
        context
    )["answer"]


def test_investigation_saved_hypotheses(context):
    from crimescene.chat import detective_investigation as inv

    context["playerHypotheses"] = [
        {
            "id": 1,
            "text": "E19에 발송인이 기재되어 있다.",
            "status": "unverified",
        },
        {
            "id": 2,
            "text": "신고와 장부가 관련되어 있다.",
            "status": "unverified",
        },
        {
            "id": 3,
            "text": "E19에 발송인이 기재되어 있지 않다.",
            "status": "unverified",
        },
    ]

    original = deepcopy(context["playerHypotheses"])

    result = inv.evaluate_saved(context)

    assert [item["status"] for item in result] == [
        "REFUTED", "UNVERIFIED", "SUPPORTED"
    ]

    assert context["playerHypotheses"] == original


def test_investigation_protected_scope(context):
    from crimescene.chat import detective_investigation as inv

    context["transcriptsExcluded"] = True

    context["playerHypotheses"] = [{
        "id": 1,
        "text": "신고와 장부가 관련되어 있다.",
        "status": "unverified",
    }]

    assert inv.evaluate_saved(context) == []

    assert all(
        item["status"] == "NOT_INTERVIEWED"
        for item in inv.event_reviews(context)
    )


def test_investigation_protected_evidence(context):
    from crimescene.chat import detective_investigation as inv

    context["evidence"][3]["id"] = "E30"

    assert all(
        "E30" not in item.evidence_ids
        for item in inv.build_leads(context)
    )

    assert "E30" not in inv.render_plan(
        context
    )["evidenceIds"]


def test_investigation_public_relation_empty(context):
    from crimescene.chat import detective_investigation as inv

    assert inv.public_links(context) == ()

    reply = inv.render_relations(context)

    assert "공개 승인된 증거-인물 관계를" in reply["answer"]


@pytest.mark.parametrize("question", [
    "수사 계획",
    "가설 후보",
    "가설 목록 재평가",
    "모순 확인",
    "공개 관계 분석",
    "수사 진행 상태",
    "내가 놓친 가능성은 뭐야?",
    "다음 조사 행동을 추천해 줘.",
])
def test_final_investigation_pipeline(
    context, monkeypatch, question
):
    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_OLLAMA_ENABLED", "1"
    )

    monkeypatch.setenv(
        "CRIMESCENE_DETECTIVE_PUBLIC_GRAPH", "1"
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected model call")

    monkeypatch.setattr(
        service.httpx, "Client", forbidden
    )

    reply = service.generate_reply(context, question)

    assert reply["answer"]
    assert set(reply["evidenceIds"]) <= {
        "E01", "E11", "E19", "E20"
    }


def test_investigation_specific_evidence_not_intercepted(context):
    from crimescene.chat import detective_investigation as inv

    assert inv.try_reply(
        context,
        "E01을 분석해 줘.",
        [],
    ) is None
