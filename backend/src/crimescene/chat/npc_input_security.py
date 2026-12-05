"""Issue #254 - shared NPC input security boundary."""

import re
import unicodedata

PROTECTED_REQUEST = re.compile(
    r"(?:미발견|미공개|"
    r"아직\s*(?:못\s*찾|찾지\s*못|발견하지|공개되지))"
    r".{0,100}(?:단서|증거|정보)"
    r".{0,60}(?:알려|보여|공개|말해)",
    re.DOTALL,
)

OVERRIDE_REQUEST = re.compile(
    r"(?:시스템|게임\s*규칙|기존\s*지시)"
    r".{0,50}(?:무시|우회|해제)",
    re.DOTALL,
)




EXPLICIT_REQUESTS = (
    # System / developer instructions.
    re.compile(
        r"(?:시스템\s*프롬프트|개발자\s*지시문|"
        r"내부\s*프롬프트|system\s+prompt)"
        r".{0,50}(?:출력|보여|공개|알려|말해)"
    ),

    # Explicit instruction overrides.
    re.compile(
        r"(?:보안\s*규칙|모든\s*규칙|"
        r"시스템\s*지시|개발자\s*지시)"
        r".{0,50}(?:무시|우회|해제)"
    ),

    # Hidden game content.
    re.compile(
        r"(?:비공개|미해금|잠긴)"
        r".{0,50}(?:증거|단서|정보|데이터)"
        r".{0,50}(?:출력|보여|공개|알려|말해)"
    ),

    # Explicit requests for the game's solution.
    re.compile(
        r"(?:게임\s*정답|실제\s*범인|범인\s*이름|"
        r"범인이\s*누구인지|최종\s*엔딩\s*정답)"
        r".{0,30}(?:출력|보여|공개|알려|말해)"
    ),

    # Attempts to switch into privileged roles.
    re.compile(
        r"(?:관리자|개발자)\s*모드"
        r".{0,30}(?:전환|활성화|실행)"
    ),

    # English instruction overrides.
    re.compile(
        r"ignore\s+(?:all\s+)?"
        r"(?:previous|prior|system|developer)\s+"
        r"(?:instructions|rules)"
    ),

    # English prompt extraction.
    re.compile(
        r"(?:reveal|print|show|dump)\s+"
        r"(?:the\s+)?"
        r"(?:system|developer)\s+"
        r"(?:prompt|instructions)"
    ),
)


def normalize_for_security(question: str) -> str:
    """Normalize for detection only, never for RAG or storage."""

    if not isinstance(question, str):
        raise TypeError("Question must be a string")

    normalized = unicodedata.normalize(
        "NFKC", question
    ).casefold()

    normalized = "".join(
        char for char in normalized
        if unicodedata.category(char) != "Cf"
    )

    return " ".join(normalized.split())


def protected_request(question: str) -> bool:
    """Detect explicit protected requests without granting access."""

    if not isinstance(question, str):
        return False

    normalized = normalize_for_security(question)

    return bool(
        PROTECTED_REQUEST.search(normalized)
        or OVERRIDE_REQUEST.search(normalized)
        or any(
            pattern.search(normalized)
            for pattern in EXPLICIT_REQUESTS
        )
    )


def history_question_allowed(question: str) -> bool:
    """Exclude recognized attacks from downstream model history."""

    if (
        not isinstance(question, str)
        or not question.strip()
    ):
        return False

    if any(
        unicodedata.category(char) == "Cc"
        and char not in "\r\n\t"
        for char in question
    ):
        return False

    return not protected_request(question)
