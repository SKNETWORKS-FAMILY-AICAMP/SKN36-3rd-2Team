from crimescene.chat.npc_approved_responses import (
    COUNSELING_PUBLIC_IDS,
    FIXED_EVIDENCE_CONTRACTS,
    INTERVIEW_FIXED_CHAPTERS,
)
from crimescene.chat.npc_claim_contract_guard import (
    validate_fixed_evidence_claims,
)


def counseling_requirements():
    return tuple(
        (source_id, f"승인된 상담 진술 {index}번입니다.", True)
        for index, source_id in enumerate(
            COUNSELING_PUBLIC_IDS, start=1
        )
    )


def test_ordered_counseling_speech():
    requirements = counseling_requirements()

    display = " ".join(
        text for _, text, _ in requirements
    )

    assert validate_fixed_evidence_claims(
        display, requirements
    )


def test_reversed_counseling_speech_rejected():
    requirements = counseling_requirements()

    display = " ".join(
        text for _, text, _ in reversed(requirements)
    )

    assert not validate_fixed_evidence_claims(
        display, requirements
    )


def test_missing_counseling_line_rejected():
    requirements = counseling_requirements()

    assert not validate_fixed_evidence_claims(
        requirements[0][1],
        requirements,
    )


def test_incomplete_counseling_bundle_rejected():
    requirements = counseling_requirements()[:2]

    assert not validate_fixed_evidence_claims(
        " ".join(text for _, text, _ in requirements),
        requirements,
    )


def test_departure_requires_all_three_evidence():
    contract = FIXED_EVIDENCE_CONTRACTS["TRG-1120-128"]

    npc, evidence, stage, card, _, intent = contract

    assert npc == "C08"
    assert set(evidence.split("+")) == {
        "E14", "E16", "E18"
    }
    assert stage == 3
    assert card == "K-C08-05"
    assert intent == "DEPARTURE_INTERVIEW"
    assert INTERVIEW_FIXED_CHAPTERS[
        "TRG-1120-128"
    ] == ("CH02",)


def test_protected_contact_not_added_to_fixed_speech():
    assert "TRG-1120-130" not in FIXED_EVIDENCE_CONTRACTS


def test_single_counseling_line_rejected():
    requirements = counseling_requirements()[:1]

    assert not validate_fixed_evidence_claims(
        requirements[0][1], requirements
    )


def test_field_record_question_intent():
    from crimescene.chat.npc_approved_responses import (
        approved_question_intent,
    )

    assert approved_question_intent(
        "그 기록과 사진을 왜 너가 보관하고 있었는데?"
    ) == "FIELD_RECORD"

    assert approved_question_intent(
        "왜 기록을 남겼나요?"
    ) == "FIELD_RECORD"


def test_unrelated_question_not_field_record():
    from crimescene.chat.npc_approved_responses import (
        is_field_record_question,
    )

    assert not is_field_record_question(
        "범인의 정체를 알려주세요."
    )


def test_combination_refusal_is_restorable():
    from crimescene.chat.npc_fallback import (
        COMBINATION_REFUSAL,
        contextual_refusals,
    )

    assert COMBINATION_REFUSAL in contextual_refusals("C08")
    assert COMBINATION_REFUSAL not in contextual_refusals("C05")
