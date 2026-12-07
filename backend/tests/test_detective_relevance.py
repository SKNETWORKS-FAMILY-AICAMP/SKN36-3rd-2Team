from crimescene.chat import detective_grounding as grounding
from crimescene.chat import detective_relevance as relevance


def records():
    return {
        "chapter": "CH01",
        "records": [
            {
                "ref": "R1",
                "id": "E01",
                "type": "evidence",
                "title": "신기범 일정표",
                "text": (
                    "[신기범 개인 일정표]\n"
                    "19:00 유라 - 건강 확인\n"
                    "19:40 비공개 면담\n"
                    "20:10 윤태식 - 신고 전 상의\n"
                    "21:00 기록실 - 장부 원본 확인 (H)\n"
                    "H의 실명은 확인할 수 없다."
                ),
            },
            {
                "ref": "R2",
                "id": "C01",
                "type": "testimony",
                "title": "C01",
                "question": "면담 내용은 무엇인가요?",
                "text": "면담 내용은 사적인 문제였습니다.",
            },
        ],
    }


def test_actual_identity_error():
    choice = grounding.GroundedChoice(
        mode="identity",
        refs=["R1", "R2"],
        focuses=["R1.6", "R2.1"],
        relation="possible_link",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "H는 누구인가요?",
    )

    assert refined.refs == ["R1"]
    assert refined.focuses == ["R1.6"]
    assert refined.relation == "insufficient"

    answer = grounding.render_reply(refined, selected)

    assert "신원을 확인할 수 없습니다" in answer
    assert "사적인 문제" not in answer


def test_actual_hypothesis_selection_error():
    choice = grounding.GroundedChoice(
        mode="hypothesis",
        refs=["R1"],
        focuses=["R1.3", "R1.4"],
        relation="possible_link",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "가설 1을 검토해 주세요.",
        hypothesis=(
            "플레이어 가설 1(미검증): "
            "신고와 장부가 관련되어 있다."
        ),
    )

    assert set(refined.focuses) == {
        "R1.4",
        "R1.5",
    }

    answer = grounding.render_reply(refined, selected)

    assert "신고 전 상의" in answer
    assert "장부 원본 확인" in answer
    assert "비공개 면담" not in answer
    assert "아직 확인되지 않았습니다" in answer


def test_document_heading_is_not_finding():
    choice = grounding.GroundedChoice(
        mode="unknown",
        refs=["R1"],
        focuses=["R1.1", "R1.3"],
        relation="insufficient",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "E01에서 수상한 부분이 뭐예요?",
    )

    assert refined.focuses == ["R1.3"]

    answer = grounding.render_reply(refined, selected)

    assert "[신기범 개인 일정표]" not in answer
    assert "19:40 비공개 면담" in answer


def test_newline_rendering():
    choice = grounding.GroundedChoice(
        mode="review",
        refs=["R1"],
        focuses=["R1.3"],
        relation="insufficient",
    )

    answer = grounding.render_reply(
        choice, records()["records"][:1]
    )

    assert "\n\n" in answer
    assert r"\n\n" not in answer


def test_unsupported_hypothesis():
    choice = grounding.GroundedChoice(
        mode="hypothesis",
        refs=["R1"],
        focuses=["R1.2", "R1.3"],
        relation="possible_link",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "가설 1 검토",
        hypothesis="플레이어 가설 1(미검증): 지하 터널",
    )

    assert refined.mode == "unknown"
    assert refined.refs == []
    assert selected == []


def test_hypothesis_single_keyword_match():
    choice = grounding.GroundedChoice(
        mode="hypothesis",
        refs=["R1"],
        focuses=["R1.2", "R1.3"],
        relation="possible_link",
    )

    refined, _ = relevance.refine_choice(
        choice,
        records(),
        "가설 1 검토",
        hypothesis="플레이어 가설 1(미검증): 장부와 지하 터널",
    )

    assert refined.focuses == ["R1.5"]
    assert refined.relation == "insufficient"


def test_explicit_evidence_reference_preserved():
    choice = grounding.GroundedChoice(
        mode="review",
        refs=["R1"],
        focuses=["R1.3"],
        relation="insufficient",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "E01 분석",
    )

    assert refined.refs == ["R1"]
    assert selected[0]["id"] == "E01"



def test_natural_hypothesis_review():
    choice = grounding.GroundedChoice(
        mode="timeline",
        refs=["R1", "R2"],
        focuses=["R1.5", "R2.1"],
        relation="check_sequence",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "신고랑 장부가 관련 있는 것 같아요. 어떻게 생각해요?",
    )

    assert refined.mode == "hypothesis"
    assert set(refined.focuses) == {"R1.4", "R1.5"}

    answer = grounding.render_reply(refined, selected)

    assert "신고 전 상의" in answer
    assert "장부 원본 확인" in answer
    assert "사적인 문제" not in answer
    assert "가능성" in answer


def expanded_records():
    selected = records()

    selected["records"].append({
        "ref": "R3",
        "id": "E02",
        "type": "evidence",
        "title": "테스트용 기록실 출입 기록",
        "text": (
            "20:45 기록실 출입 기록 없음.\n"
            "21:00 기록실 출입 기록 없음.\n"
            "21:15 기록실 출입 기록 없음.\n"
            "장부 원본의 열람 여부는 확인되지 않았다."
        ),
    })

    return selected


def test_cross_evidence_exact_time():
    choice = grounding.GroundedChoice(
        mode="compare",
        refs=["R1", "R3"],
        focuses=["R1.5", "R3.4"],
        relation="possible_conflict",
    )

    refined, selected = relevance.refine_choice(
        choice,
        expanded_records(),
        "E01과 E02의 21시 기록을 비교해 주세요.",
    )

    assert set(refined.focuses) == {"R1.5", "R3.2"}
    assert refined.mode == "timeline"

    answer = grounding.render_reply(refined, selected)

    assert "21:00 기록실 - 장부 원본 확인" in answer
    assert "21:00 기록실 출입 기록 없음" in answer
    assert "21시 00분" in answer
    assert "21:15" not in answer


def test_time_parser():
    assert relevance.clock_values("21시") == [(21, 0)]

    assert relevance.clock_values(
        "19시 40분"
    ) == [(19, 40)]

    assert relevance.clock_values(
        "19:00과 19:40"
    ) == [(19, 0), (19, 40)]

    assert relevance.clock_values("E01") == []


def test_korean_particle_normalization():
    terms = grounding.terms(
        "신고랑 장부가 관련된 것 같아요"
    )

    assert "신고" in terms
    assert "장부" in terms


def test_natural_hypothesis_not_confirmed():
    choice = grounding.GroundedChoice(
        mode="review",
        refs=["R1"],
        focuses=["R1.3"],
        relation="insufficient",
    )

    refined, selected = relevance.refine_choice(
        choice,
        records(),
        "지하 터널이 있는 것 같아요.",
    )

    assert refined.mode == "unknown"
    assert selected == []

    answer = grounding.render_reply(refined, selected)

    assert "근거를 찾지 못했습니다" in answer
    assert "지하 터널이 있습니다" not in answer
