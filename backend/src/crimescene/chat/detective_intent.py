"""Intent routing for grounded conversational investigation."""

import re

from crimescene.chat import detective_grounding as grounding
from crimescene.chat.npc_question_normalization import (
    RELATION_QUESTION,
    ALIBI_QUESTION,
    MEETING_QUESTION,
    normalize_npc_question,
)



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
            f"1. {RELATION_QUESTION}\n"
            f"2. {ALIBI_QUESTION}\n"
            f"3. {MEETING_QUESTION}\n\n"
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



def latest_testimony(context: dict) -> dict | None:
    """Identify the latest authorized NPC exchange by revision."""

    if context.get("transcriptsExcluded"):
        return None

    messages = []

    for npc in context.get("testimonies", []):
        for message in npc.get("messages", []):
            revision = message.get("revision")

            if type(revision) is not int:
                continue

            if not message.get("answer"):
                continue

            messages.append({
                **message,
                "characterId": npc["characterId"],
            })

    if not messages:
        return None

    revision = max(
        message["revision"]
        for message in messages
    )

    newest = [
        message
        for message in messages
        if message["revision"] == revision
    ]

    # Never guess global ordering when revisions are ambiguous.
    return newest[0] if len(newest) == 1 else None


def unasked_questions(
    context: dict,
    character_id: str,
) -> list[str]:

    asked = {
        normalize_npc_question(message["question"])
        for npc in context.get("testimonies", [])
        if npc["characterId"] == character_id
        for message in npc.get("messages", [])
    }

    return [
        question
        for question in (
            RELATION_QUESTION,
            ALIBI_QUESTION,
            MEETING_QUESTION,
        )
        if normalize_npc_question(question) not in asked
    ]


def matching_evidence_line(
    context: dict,
    testimony: dict,
    question: str,
) -> dict | None:

    requested = {
        item for item in grounding.extract_ids(question)
        if item.startswith("E")
    }

    candidates = evidence_lines(context)

    if requested:
        candidates = [
            item for item in candidates
            if item["id"] in requested
        ]
    elif "일정표" in question:
        candidates = [
            item for item in candidates
            if "일정표" in item["title"]
        ]

    # Require an exact evidence quotation in the
    # original interview question or visible answer.
    # Do not infer a connection from unrelated keywords.
    matches = [
        item for item in candidates
        if len(item["text"]) >= 8
        and (
            item["text"] in testimony["question"]
            or item["text"] in testimony["answer"]
        )
    ]

    if not matches:
        return None

    best = max(
        matches,
        key=lambda item: len(item["text"]),
    )

    return best


def recent_comparison_reply(
    context: dict,
    question: str,
) -> dict:

    latest = latest_testimony(context)

    if latest is None:
        return {
            "answer": (
                "가장 최근 면담을 정확하게 식별하지 못했습니다. "
                "어느 인물의 진술을 비교할지 알려주시겠어요?"
            ),
            "evidenceIds": [],
        }

    npc = latest["characterId"]

    parts = [
        f"가장 최근에 면담한 인물은 {npc}입니다.",
        f"당시 질문: {latest['question']}",
        f"받은 응답: 「{latest['answer']}」",
    ]

    if not latest.get("hasGroundedSource"):
        parts.append(
            "이 응답에는 검증된 사건 근거가 연결되어 있지 않습니다. "
            "현재 상태에서는 다른 증거와 일치하거나 "
            "모순된다고 판단하기 어렵습니다."
        )

        questions = unasked_questions(context, npc)

        if questions:
            parts.append(
                "다음에는 이렇게 질문해 보시죠.\n"
                + "\n".join(
                    f"- {item}" for item in questions
                )
            )
        else:
            parts.append(
                "다른 기록을 확보한 뒤 "
                "구체적인 근거를 제시해 다시 면담해 보시죠."
            )

        return {
            "answer": "\n\n".join(parts),
            "evidenceIds": [],
        }

    match = matching_evidence_line(
        context, latest, question
    )

    if match is None:
        parts.append(
            "이 진술과 직접 비교할 기록을 "
            "현재 자료에서 정확하게 특정하지 못했습니다. "
            "비교할 증거나 기록을 지정해 주세요."
        )

        return {
            "answer": "\n\n".join(parts),
            "evidenceIds": [],
        }

    parts.append(
        f"[비교 기록 · {match['id']}]\n"
        f"「{match['text']}」"
    )

    parts.append(
        "기록과 진술에서 같은 내용을 설명하는지 확인해야 합니다. "
        "진술에서 인정한 부분과 기억하지 못하거나 "
        "부정한 부분을 구분해 검토해 보시죠."
    )

    return {
        "answer": "\n\n".join(parts),
        "evidenceIds": [match["id"]],
    }


def next_investigation_reply(
    context: dict,
) -> dict | None:

    latest = latest_testimony(context)

    if latest is None:
        return None

    npc = latest["characterId"]
    questions = unasked_questions(context, npc)

    if not latest.get("hasGroundedSource"):
        if questions:
            return {
                "answer": (
                    f"{npc}의 최근 응답에서 사건을 판단할 "
                    "근거는 아직 확보하지 못했습니다.\n\n"
                    "같은 질문을 반복하기보다는 "
                    "다음 질문부터 해 보시죠.\n\n"
                    + "\n".join(
                        f"{i}. {item}"
                        for i, item in enumerate(questions, 1)
                    )
                    + "\n\n답변을 얻으면 함께 검토하겠습니다."
                ),
                "evidenceIds": [],
            }

        return {
            "answer": (
                f"{npc}에게 확인할 기본 질문을 이미 시도했습니다. "
                "지금은 같은 질문을 반복하기보다 다른 장소를 조사하거나 "
                "새로운 증거를 확보한 뒤 다시 면담해 보시죠."
            ),
            "evidenceIds": [],
        }

    match = matching_evidence_line(
        context, latest, ""
    )

    if match:
        return {
            "answer": (
                f"우선 {npc}의 최근 진술을 추가로 확인해 보시죠.\n\n"
                f"[{match['id']}]\n"
                f"「{match['text']}」\n\n"
                "추천 질문:\n"
                "이 기록에서 직접 확인하신 사실은 무엇인가요?\n\n"
                "기록과 진술이 일치하는지 확인한 뒤 "
                "다른 인물의 설명이나 추가 자료와 비교해 보겠습니다."
            ),
            "evidenceIds": [match["id"]],
        }

    return {
        "answer": (
            f"{npc}의 최근 진술에서 아직 검증하지 못한 "
            "부분을 확인하는 것이 좋겠습니다.\n\n"
            "직접 경험한 내용인지, 다른 사람에게 들은 내용인지 "
            "구분해서 물어보시죠."
        ),
        "evidenceIds": [],
    }


def try_reply(
    context: dict,
    question: str,
    history: list[dict],
) -> dict | None:

    if (
        re.search(r"방금|최근|마지막", question)
        and re.search(r"진술|답변|대답", question)
        and re.search(r"비교|대조|일치|차이", question)
    ):
        return recent_comparison_reply(
            context, question
        )

    if (
        re.search(r"이제|다음|그럼", question)
        and re.search(
            r"어떻게|뭐\s*할|뭘\s*할|무엇을\s*할",
            question,
        )
        and not grounding.extract_ids(question)
    ):
        reply = next_investigation_reply(context)

        if reply is not None:
            return reply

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
