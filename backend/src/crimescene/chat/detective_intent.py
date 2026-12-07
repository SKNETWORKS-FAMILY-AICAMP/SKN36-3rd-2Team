"""Intent routing for grounded conversational investigation."""

import re

from crimescene.chat import detective_grounding as grounding


INTERVIEW_REQUEST = re.compile(
    r"뭐라고\s*(?:물어|질문|할까|할까요|하지|하죠)"
    r"|무엇을\s*(?:물어|질문)"
    r"|(?:어떤|무슨)\s*질문"
    r"|질문\s*(?:추천|제안|만들|작성)"
    r"|뭘\s*물어"
    r"|뭐\s*물어"
    r"|어떻게\s*(?:물어|질문)"
)

TARGET_PATTERN = re.compile(
    r"(?<![가-힣A-Z0-9])"
    r"([가-힣]{2,5}|C[0-9]{2})"
    r"(?:한테|에게|께)"
    r"(?:는|도)?"
    r"(?=\s|[?!.,]|$)"
)

OVERVIEW_REQUEST = re.compile(
    r"중요한\s*(?:증거|내용|부분|단서)"
    r"|(?:증거|단서)\s*(?:정리|요약)"
    r"|핵심\s*(?:증거|내용|단서)"
)

# Generic investigative salience, not scenario truth.
SIGNALS = {
    "신고": 5,
    "비공개": 4,
    "원본": 3,
    "삭제": 4,
    "수정": 3,
    "미기재": 3,
    "불일치": 4,
    "누락": 3,
    "출입": 2,
    "기록실": 2,
    "CCTV": 2,
    "별칭": 2,
}


def is_interview_request(question: str) -> bool:
    return bool(INTERVIEW_REQUEST.search(question))


def extract_target(question: str) -> str | None:
    match = TARGET_PATTERN.search(question)

    if match is None:
        return None

    target = match.group(1)

    if target in {"누구", "그사람", "당신", "너희"}:
        return None

    return target


def resolve_target(
    question: str,
    history: list[dict],
) -> str | None:
    target = extract_target(question)

    if target:
        return target

    # Only inherit targets from consecutive interview requests.
    # An unrelated discussion must not revive a stale target.
    for item in reversed(history):
        previous = item.get("question", "")

        if not is_interview_request(previous):
            break

        target = extract_target(previous)

        if target:
            return target

    return None


def evidence_lines(context: dict) -> list[dict]:
    lines = []
    seen = set()

    for record in grounding.collect_records(context):
        if record["type"] != "evidence":
            continue

        for raw in record["text"].splitlines():
            text = raw.strip()

            if not text:
                continue

            if text.startswith("[") and text.endswith("]"):
                continue

            key = (record["id"], text)

            if key in seen:
                continue

            seen.add(key)

            lines.append({
                "id": record["id"],
                "title": record["title"],
                "text": text,
            })

    return lines


def interview_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict:
    target = resolve_target(question, history)

    if not target:
        return {
            "answer": (
                "어떤 인물을 면담하실 예정인가요? "
                "면담할 사람을 알려주시면 현재 확보한 "
                "기록을 바탕으로 질문을 함께 준비하겠습니다."
            ),
            "evidenceIds": [],
        }

    requested = {
        item for item in grounding.extract_ids(question)
        if item.startswith("E")
    }

    candidates = [
        item
        for item in evidence_lines(context)
        if target in item["text"]
        and (
            not requested
            or item["id"] in requested
        )
    ]

    def score(item):
        text = item["text"]

        return sum(
            weight
            for term, weight in SIGNALS.items()
            if term in text
        )

    if candidates:
        best = max(candidates, key=score)

        source = best["text"]

        if "일정" in best["title"]:
            prompt = (
                "이 일정이 실제로 이루어졌나요? "
                "당시 어떤 일이 있었는지 설명해 주실 수 있나요?"
            )

            purpose = (
                "예정된 일정과 실제 행동을 구분하려는 질문입니다."
            )
        else:
            prompt = (
                "이 기록에 대해 알고 계신 내용이 있나요? "
                "직접 확인하신 사실을 설명해 주실 수 있나요?"
            )

            purpose = (
                "기록의 내용과 직접 알고 있는 사실을 "
                "구분하려는 질문입니다."
            )

        return {
            "answer": (
                f"{target}에게는 이 기록부터 확인해 보시죠.\n\n"
                f"[{best['id']} · {best['title']}]\n"
                f"「{source}」\n\n"
                "추천 질문:\n"
                f"「기록에 '{source}'라고 적혀 있는데, "
                f"{prompt}」\n\n"
                "추가 질문:\n"
                "「그 내용을 확인할 수 있는 다른 사람이나 "
                "자료가 있을까요?」\n\n"
                f"{purpose} "
                "답변을 받아오시면 함께 비교해 보겠습니다."
            ),
            "evidenceIds": [best["id"]],
        }

    # No grounded personal claim exists.
    return {
        "answer": (
            f"현재 기록에서 {target}에게 직접 연결되는 "
            "증거를 찾지 못했습니다. "
            "우선 열린 질문으로 시작해 보시죠.\n\n"
            "추천 질문:\n"
            "1. 사건 당일 어떤 일을 하셨나요?\n"
            "2. 당시 기억나는 특이한 일이 있었나요?\n"
            "3. 그 내용을 확인해 줄 사람이 있나요?\n\n"
            "진술을 받아오시면 다른 기록과 함께 "
            "검토하겠습니다."
        ),
        "evidenceIds": [],
    }


def overview_reply(context: dict) -> dict | None:
    lines = evidence_lines(context)

    if not lines:
        return None

    def score(item):
        return sum(
            weight
            for term, weight in SIGNALS.items()
            if term.lower() in item["text"].lower()
        )

    ranked = sorted(
        lines, key=score, reverse=True
    )

    candidates = [
        item for item in ranked
        if score(item) > 0
    ][:3]

    # Do not designate an arbitrary record as important.
    if not candidates:
        return {
            "answer": (
                "아직 확보한 기록만으로는 어느 단서가 "
                "사건의 핵심인지 판단하기 어렵습니다. "
                "관심 있는 증거나 인물을 말씀해 주시면 "
                "그 부분부터 함께 살펴보겠습니다."
            ),
            "evidenceIds": [],
        }

    parts = [
        "현재 확보한 증거에서 먼저 확인해 볼 "
        "후보를 골라봤습니다."
    ]

    for index, item in enumerate(candidates, start=1):
        parts.append(
            f"{index}. [{item['id']} · {item['title']}]\n"
            f"「{item['text']}」"
        )

    parts.append(
        "이 기록들이 실제 사건과 관련 있다는 뜻은 아닙니다. "
        "관련 인물의 설명과 다른 기록을 비교해 "
        "하나씩 검증해 보시죠."
    )

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": sorted({
            item["id"] for item in candidates
        }),
    }


def try_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict | None:

    if is_interview_request(question):
        return interview_reply(
            context, question, history
        )

    if (
        OVERVIEW_REQUEST.search(question)
        and not grounding.extract_ids(question)
    ):
        return overview_reply(context)

    # Other requests use the existing Ollama reasoning engine.
    return None
