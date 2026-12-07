"""Query-aware refinement of authorized investigation references."""

import re
from itertools import combinations

from crimescene.chat import detective_grounding as grounding


STOP_WORDS = {
    "가설", "미검증", "관련", "관련되어", "관련성이",
    "있다", "있습니다", "없다", "같다", "가능성",
    "생각", "검토", "확인", "분석", "추리",
    "있는", "없는", "같아요", "같습니다",
    "어떻게", "생각해요", "생각하세요",
    "아닐까요", "아닐까", "관련된", "관련해",
    "의심됩니다", "의심해요", "수사관님",
}


def is_heading(text: str) -> bool:
    text = text.strip()

    return text.startswith("[") and text.endswith("]")


def identity_denial(text: str) -> bool:
    return (
        any(word in text for word in ("실명", "신원", "정체"))
        and any(word in text for word in (
            "확인할 수 없다",
            "확인할 수 없습니다",
            "확인되지 않았다",
            "확인되지 않았습니다",
            "확인 불가",
            "미확인",
        ))
    )


TIME_PATTERN = re.compile(
    r"(?<!\d)([01]?\d|2[0-3])\s*"
    r"(?:시(?:\s*([0-5]?\d)\s*분)?|:\s*([0-5]\d))"
    r"(?!\d)"
)


def clock_values(text: str) -> list[tuple[int, int]]:
    values = []

    for match in TIME_PATTERN.finditer(text):
        hour = int(match.group(1))
        minute = int(
            match.group(2) or match.group(3) or 0
        )

        values.append((hour, minute))

    return values


def is_natural_hypothesis(question: str) -> bool:
    """Identify tentative opinions without registering them as facts."""

    return bool(re.search(
        r"것\s*같|거\s*같|"
        r"아닐까|아닐\s*수|"
        r"가능성이|가능성은|"
        r"의심돼|의심되|"
        r"관련\s*있지\s*않",
        question,
    ))


def refine_choice(
    choice: grounding.GroundedChoice,
    selected: dict,
    question: str,
    hypothesis: str = "",
) -> tuple[grounding.GroundedChoice, list[dict]]:

    sources = {
        item["ref"]: item
        for item in selected["records"]
    }

    catalog = grounding.focus_catalog(
        selected["records"]
    )

    usable = {
        key: item
        for key, item in catalog.items()
        if not is_heading(item["text"])
    }

    requested = grounding.extract_ids(question)

    def result(mode, focuses, relation):
        refs = list(dict.fromkeys(
            catalog[key]["ref"]
            for key in focuses
        ))

        updated = grounding.GroundedChoice(
            mode=mode,
            refs=refs,
            focuses=focuses,
            relation=relation,
        )

        # Preserve explicit source requests when refining.
        cited = {
            sources[ref]["id"]
            for ref in refs
        }

        if requested and not requested.issubset(cited):
            return choice, [
                sources[ref] for ref in choice.refs
            ]

        return updated, [
            sources[ref] for ref in refs
        ]

    # Exact cross-evidence timestamp comparison.
    # A missing timestamp must never become proof of absence.
    times = list(dict.fromkeys(
        clock_values(question)
    ))

    if (
        len(requested) == 2
        and all(eid.startswith("E") for eid in requested)
        and len(times) == 1
        and re.search(r"비교|대조|일치|차이", question)
    ):
        target_time = times[0]
        focuses = []

        for evidence_id in sorted(requested):
            candidates = [
                key
                for key, entry in usable.items()
                if sources[entry["ref"]]["id"] == evidence_id
                and target_time in clock_values(entry["text"])
            ]

            if candidates:
                best = max(
                    candidates,
                    key=lambda key: (
                        key in choice.focuses,
                        len(usable[key]["text"]),
                    ),
                )

                focuses.append(best)

        if len(focuses) == 2:
            return result(
                "timeline",
                focuses,
                "check_sequence",
            )

    # A direct identity question requires direct identity evidence.
    alias_match = re.search(
        r"(?<![A-Za-z0-9])([A-Z])"
        r"(?:은|는|이|가)?\s*"
        r"(?:누구|누군|정체|실명)",
        question,
        flags=re.IGNORECASE,
    )

    if alias_match:
        alias = alias_match.group(1).upper()

        pattern = (
            r"(?<![A-Z0-9])"
            + re.escape(alias)
            + r"(?![A-Z0-9])"
        )

        for key, item in usable.items():
            if (
                sources[item["ref"]]["type"] == "evidence"
                and re.search(pattern, item["text"].upper())
                and identity_denial(item["text"])
            ):
                return result(
                    "identity",
                    [key],
                    "insufficient",
                )

    # Review the actual hypothesis, not merely its numerical ID.
    registered_review = bool(
        hypothesis and re.search(r"가설\s*\d+", question)
    )

    natural_review = is_natural_hypothesis(question)

    if registered_review or natural_review:
        statement = (
            hypothesis.split(":", 1)[-1].strip()
            if registered_review
            else question
        )

        keywords = {
            term for term in grounding.terms(statement)
            if term not in STOP_WORDS
            and re.search(r"[가-힣]", term)
        }

        matches = {
            key: {
                term for term in keywords
                if term in item["text"].lower()
            }
            for key, item in usable.items()
        }

        relevant = [
            key for key, found in matches.items()
            if found
        ]

        pairs = [
            (left, right)
            for left, right in combinations(relevant, 2)
            if matches[left] - matches[right]
            and matches[right] - matches[left]
            and usable[left]["text"] != usable[right]["text"]
        ]

        if pairs:
            best = max(
                pairs,
                key=lambda pair: (
                    len(matches[pair[0]] | matches[pair[1]]),
                    sum(key in choice.focuses for key in pair),
                ),
            )

            # Lexical overlap indicates a review candidate,
            # never confirmed support or contradiction.
            return result(
                "hypothesis",
                list(best),
                "possible_link",
            )

        if relevant:
            best = max(
                relevant,
                key=lambda key: (
                    len(matches[key]),
                    key in choice.focuses,
                ),
            )

            return result(
                "hypothesis",
                [best],
                "insufficient",
            )

        if not requested:
            return result(
                "unknown",
                [],
                "insufficient",
            )

    # Do not treat a document title as an investigative finding.
    filtered = [
        key for key in choice.focuses
        if key in usable
    ]

    if filtered != choice.focuses and filtered:
        relation = (
            choice.relation
            if len(filtered) == 2
            else "insufficient"
        )

        return result(
            choice.mode,
            filtered,
            relation,
        )

    return choice, [
        sources[ref] for ref in choice.refs
    ]
