"""Focused regression for the AWS-verified v0.24 contract boundaries."""

import pytest

from crimescene.api.expanded_acquisition_runtime import (
    LEGACY_PUBLICATION_IDS,
    build_legacy_acquisition_candidate,
)
from crimescene.chat.npc_approved_responses import (
    APPROVED_RESPONSE_INTENTS,
    approved_question_intent,
)
from crimescene.chat.npc_question_normalization import (
    RELATION_QUESTION,
    is_occupation_question,
    profile_search_suffix,
)


def legacy_item(*, holder, prerequisites=(), presentation=()):
    return {
        "origin": "case001_v7_1",
        "legacy_rule": {
            "holder": holder,
            "prerequisites": list(prerequisites),
            "presentation": list(presentation),
        },
    }


def test_audit_business_question_expands_retrieval_only():
    question = "감사 업무가 뭐예요?"

    assert is_occupation_question(question)
    suffix = profile_search_suffix(question)
    assert "감사" in suffix
    assert "업무" in suffix
    # The existing C10 contract remains RELATIONSHIP; an audit question must
    # not be re-routed to that relationship answer automatically.
    assert approved_question_intent(question) is None


def test_existing_response_intent_allowlist_is_explicit():
    assert {
        "ALIBI",
        "RELATIONSHIP",
        "MEETING",
        "CCTV_FAILURE",
        "FIELD_RECORD",
    } == set(APPROVED_RESPONSE_INTENTS)
    assert "AUDIT" not in APPROVED_RESPONSE_INTENTS


@pytest.mark.parametrize(
    "evidence_id,holder,prerequisites,presentation",
    [
        ("E02", "C05", ("E10",), ()),
        ("E03", "C06", ("E02",), ("C06:E02",)),
        ("E04", "C04", ("E01",), ("C04:E01",)),
        ("E05", "C03", ("E04",), ()),
        (
            "E06",
            "C04",
            ("E03", "E04", "E05"),
            ("C04:E04", "C04:E05"),
        ),
    ],
)
def test_legacy_contracts_match_verified_conditions(
    evidence_id,
    holder,
    prerequisites,
    presentation,
):
    candidate = build_legacy_acquisition_candidate(
        evidence_id,
        legacy_item(
            holder=holder,
            prerequisites=prerequisites,
            presentation=presentation,
        ),
    )

    route = candidate["routes"][0]
    assert evidence_id in LEGACY_PUBLICATION_IDS
    assert route["chapter"] == "CH01"
    assert route["policy"]["required_character"] == holder
    assert route["policy"]["required_evidence"] == list(prerequisites)
    assert route["policy"]["required_presentations"] == list(presentation)


def test_e07_remains_blocked_without_explicit_approval():
    assert "E07" not in LEGACY_PUBLICATION_IDS

    with pytest.raises(PermissionError, match="not reviewed"):
        build_legacy_acquisition_candidate(
            "E07",
            legacy_item(
                holder="C08",
                prerequisites=("E03", "E04"),
                presentation=("C08:E04",),
            ),
        )


def test_relationship_normalization_keeps_existing_contract():
    assert approved_question_intent("신기범과 어떤 사이였나요?") == "RELATIONSHIP"
    assert approved_question_intent(RELATION_QUESTION) == "RELATIONSHIP"
