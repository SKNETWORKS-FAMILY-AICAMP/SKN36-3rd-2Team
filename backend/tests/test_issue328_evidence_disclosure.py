import pytest

from crimescene.scenario.evidence_disclosure import (
    redact_uncollected_evidence_references as redact,
)


@pytest.mark.parametrize(
    ("text", "collected", "expected"),
    [
        ("E18 관련 기록", set(), "[비공개 참조] 관련 기록"),
        ("E18에서 발견", set(), "[비공개 참조]에서 발견"),
        ("E18 관련 기록", {"E18"}, "E18 관련 기록"),
        ("E11 및 E18", {"E11"}, "E11 및 [비공개 참조]"),
        ("E11 및 E18", {"E11", "E18"}, "E11 및 E18"),
        ("E18/E19/E30", set(), "[비공개 참조]/[비공개 참조]/[비공개 참조]"),
        ("e18 관련 기록", set(), "[비공개 참조] 관련 기록"),
        ("e18 관련 기록", {"E18"}, "e18 관련 기록"),
        ("E180, E99, XE18", set(), "E180, E99, XE18"),
        ("일반적인 증거 설명", set(), "일반적인 증거 설명"),
        ("", set(), ""),
    ],
)
def test_evidence_reference_disclosure(text, collected, expected):
    assert redact(text, collected) == expected


def test_disclosure_isolated_between_sessions():
    source = "관련 증거: E18"

    assert redact(source, {"E18"}) == source
    assert redact(source, {"E11"}) == "관련 증거: [비공개 참조]"


def test_invalid_text_rejected():
    with pytest.raises(TypeError):
        redact(None, set())


def test_invalid_collection_rejected():
    with pytest.raises(TypeError):
        redact("E18", "E18")