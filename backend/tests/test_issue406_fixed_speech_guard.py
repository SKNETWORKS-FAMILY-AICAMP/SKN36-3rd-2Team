"""Issue #406: deterministic protection of fixed evidence speech."""

import pytest

from crimescene.chat.npc_claim_contract_guard import (
    FIXED_EVIDENCE_SOURCE_IDS,
    validate_fixed_evidence_claims,
)


APPROVED = "이 자료에 대해서는 확인된 부분만 말씀드리겠습니다."


@pytest.mark.parametrize(
    "source_id",
    sorted(FIXED_EVIDENCE_SOURCE_IDS),
)
@pytest.mark.parametrize(
    "answer,expected",
    [
        (APPROVED, True),
        ("  " + APPROVED + "  ", True),
        ("확인된 부분만 말씀드리죠.", False),
        ("답변하기 어렵습니다.", False),
        (APPROVED + " 추가로 숨긴 사실이 있습니다.", False),
        ("", False),
    ],
)
def test_fixed_speech_exact_contract(
    source_id, answer, expected,
):
    requirements = ((source_id, APPROVED, True),)

    if source_id in {
        "PUBLIC-TRG-1120-080-E15",
        "PUBLIC-TRG-1120-081-E15",
        "PUBLIC-TRG-1120-082-E15",
    }:
        expected = False

    assert validate_fixed_evidence_claims(
        answer,
        requirements,
    ) is expected


def test_existing_e01_recovery_remains_compatible():
    assert validate_fixed_evidence_claims(
        "승인된 진술과 공개 일정표를 함께 설명합니다.",
        ((
            "PUBLIC-TRG-1120-014-E01",
            APPROVED,
            True,
        ),),
    )


def test_general_natural_dialogue_remains_available():
    assert validate_fixed_evidence_claims(
        "자연스러운 대화입니다.",
        (),
    )


def test_general_public_claim_is_not_forced_verbatim():
    assert validate_fixed_evidence_claims(
        "저는 행사 보안을 맡았습니다.",
        ((
            "PUBLIC-K-C04-01-RELATIONSHIP",
            APPROVED,
            False,
        ),),
    )


def test_fixed_claim_cannot_be_optional():
    assert not validate_fixed_evidence_claims(
        APPROVED,
        ((
            "PUBLIC-TRG-1120-042-E28-E29",
            APPROVED,
            False,
        ),),
    )


def test_conflicting_fixed_contracts_rejected():
    assert not validate_fixed_evidence_claims(
        APPROVED,
        (
            (
                "PUBLIC-TRG-1120-015-E20",
                APPROVED,
                True,
            ),
            (
                "PUBLIC-TRG-1120-016-E20",
                APPROVED,
                True,
            ),
        ),
    )


def test_unexpected_response_type_rejected():
    assert not validate_fixed_evidence_claims(
        None,
        ((
            "PUBLIC-TRG-1120-069-E22",
            APPROVED,
            True,
        ),),
    )
