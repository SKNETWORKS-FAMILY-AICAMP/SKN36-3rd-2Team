"""Issue #406: deterministic checks for approved public NPC claims."""

import re
import unicodedata
from dataclasses import dataclass
from types import MappingProxyType


@dataclass(frozen=True)
class ClaimRule:
    required: tuple[str, ...] = ()
    forbidden: tuple[str, ...] = ()
    exact: bool = False


# These checks never grant access to a knowledge card.
# They apply only to claims already authorized by the release,
# current GameState and NPCReplyPlan.
RULES = MappingProxyType({
    "PUBLIC-K-C01-07-ALIBI": ClaimRule(
        required=(
            r"1층|일층",
            r"행사장",
        ),
        forbidden=(
            r"20\s*[:시]\s*28",
            r"21\s*[:시]\s*18",
        ),
    ),

    "PUBLIC-K-C01-01-RELATIONSHIP": ClaimRule(
        required=(
            r"이사장",
            r"교사",
        ),
    ),

    "PUBLIC-K-C02-05-ALIBI": ClaimRule(
        exact=True,
    ),

    "PUBLIC-K-C04-01-RELATIONSHIP": ClaimRule(
        required=(
            r"행사|동창회",
            r"보안",
            r"총괄|담당|책임",
        ),
        forbidden=(
            r"공동\s*창업",
            r"함께\s*(?:회사를\s*)?설립",
            r"동업",
        ),
    ),

    "PUBLIC-K-C04-06-ALIBI": ClaimRule(
        required=(
            r"21\s*[:시]\s*18|오후\s*9시\s*18",
            r"로비",
        ),
    ),

    "PUBLIC-K-C05-01-RELATIONSHIP": ClaimRule(
        required=(
            r"동창|같은\s*학교",
        ),
        forbidden=(
            r"습니다[.!?~]?",
            r"입니다[.!?~]?",
            r"습니까[.!?~]?",
        ),
    ),

    "PUBLIC-K-C07-01-RELATIONSHIP": ClaimRule(
        required=(
            r"동창|같은\s*학교",
        ),
    ),
})


def _normalize(text: str) -> str:
    return " ".join(
        unicodedata.normalize("NFKC", text).split()
    )


def validate_direct_claims(
    display_text: str,
    claim_requirements: tuple[tuple[str, str, bool], ...],
) -> bool:
    """Reject known regressions without expanding disclosure rights."""

    if not isinstance(display_text, str):
        return False

    answer = _normalize(display_text)

    if not answer:
        return False

    for source_id, approved_text, _ in claim_requirements:
        rule = RULES.get(source_id)

        if rule is None:
            continue

        if rule.exact:
            if answer != _normalize(approved_text):
                return False

        if any(
            re.search(pattern, answer) is None
            for pattern in rule.required
        ):
            return False

        if any(
            re.search(pattern, answer) is not None
            for pattern in rule.forbidden
        ):
            return False

    return True


# Fixed speech contracts introduced by issue #406.
# Existing E01 recovery can combine approved speech with
# public document lines and retains its existing behavior.
FIXED_EVIDENCE_SOURCE_IDS = frozenset({
    "PUBLIC-TRG-1120-015-E20",
    "PUBLIC-TRG-1120-016-E20",
    "PUBLIC-TRG-1120-038-E28",
    "PUBLIC-TRG-1120-041-E29",
    "PUBLIC-TRG-1120-042-E28-E29",
    "PUBLIC-TRG-1120-067-E04",
    "PUBLIC-TRG-1120-069-E22",
    "PUBLIC-TRG-1120-080-E15",
    "PUBLIC-TRG-1120-081-E15",
    "PUBLIC-TRG-1120-082-E15",
    "PUBLIC-TRG-1120-122-E14",
    "PUBLIC-TRG-1120-128-E14-E16-E18",
})


def validate_fixed_evidence_claims(
    display_text: str,
    claim_requirements: tuple[tuple[str, str, bool], ...],
) -> bool:
    """Never paraphrase a fixed, independently approved claim."""

    fixed = [
        (speech, mandatory)
        for source_id, speech, mandatory in claim_requirements
        if source_id in FIXED_EVIDENCE_SOURCE_IDS
    ]

    if not fixed:
        return True

    counseling_ids = (
        "PUBLIC-TRG-1120-080-E15",
        "PUBLIC-TRG-1120-081-E15",
        "PUBLIC-TRG-1120-082-E15",
    )

    selected_ids = tuple(
        source_id
        for source_id, _, _ in claim_requirements
        if source_id in FIXED_EVIDENCE_SOURCE_IDS
    )

    if set(selected_ids).intersection(counseling_ids):
        return (
            selected_ids == counseling_ids
            and all(
                mandatory is True
                for _, mandatory in fixed
            )
            and isinstance(display_text, str)
            and _normalize(display_text)
            == _normalize(
                " ".join(speech for speech, _ in fixed)
            )
        )

    if len(fixed) != 1 or fixed[0][1] is not True:
        return False

    if not isinstance(display_text, str):
        return False

    return _normalize(display_text) == _normalize(fixed[0][0])
