"""동일한 단일 질문의 말투만 정규화한다. 사실이나 권한은 추가하지 않는다."""

import re

from crimescene.chat.npc_input_security import history_question_allowed

_RELATION = re.compile(
    r"(?:신기범(?:\s*씨)?|기범|피해자)\s*(?:과|와|이랑|랑|하고)\s*"
    r"(?:무슨|어떤)\s*(?:사이|관계)"
    r"(?:야|였어|예요|인가요|였나요|였어요|입니까|였습니까|이죠|였죠|세요)?[?!.~]*"
)
RELATION_QUESTION = "신기범과 어떤 관계였나요?"

_WHO_MEETING = re.compile(
    r"(?P<day>어제|그제|오늘|사건 당일|사건 전날)\s*"
    r"누구(?:를|와|하고|랑)?\s*"
    r"(?:만났어|만났어요|만났나요|만나셨나요|"
    r"만났습니까)[?!.~]*"
)

_TEMPORAL = re.compile(
    r"(?P<day>어제|그제|오늘|사건\s*당일|사건\s*전날)\s*"
    r"(?:(?P<person>신기범(?:\s*씨)?|기범|피해자)(?:을|를)?\s*)?"
    r"(?P<action>뭐\s*했어|뭐\s*했어요|무엇을\s*했나요|무엇을\s*하셨나요|"
    r"뭘\s*했어|만났어|만났어요|만났나요|만나셨나요|"
    r"봤어|봤어요|봤나요|보셨나요|어디\s*있었어|어디에\s*있었나요|"
    r"어디에\s*계셨나요|연락했어|연락했어요|연락하셨나요)[?!.~]*"
)

_ALIBI = re.compile(
    r"(?:그날(?:\s*밤)?|사건\s*당일(?:\s*밤)?|사망한\s*날(?:\s*밤)?|당시)\s*"
    r"어디(?:에)?\s*(?:있었어|있었어요|있었나요|있었습니까|계셨나요|계셨어요|계셨죠|계셨습니까|있었죠)?"
    r"[?!.~]*"
)
ALIBI_QUESTION = "그날 어디에 있었나요?"

# 행동을 묻는 질문은 장소 질문으로 바꾸지 않는다.
_ALIBI_ACTIVITY = re.compile(
    r"(?:그날(?:\s*밤)?|사건\s*당일(?:\s*밤)?|"
    r"사망한\s*날(?:\s*밤)?|당시)\s*"
    r"(?:뭐|뭘|무엇을)\s*"
    r"(?:했어|했어요|했나요|했죠|했습니까|"
    r"하셨나요|하셨죠|하셨어요|하셨습니까|"
    r"하고\s*(?:있었어|있었어요|있었나요|있었죠|"
    r"계셨나요|계셨죠|계셨어요|계셨습니까))"
    r"[?!.~]*"
)
ALIBI_ACTIVITY_QUESTION = "그날 무엇을 했나요?"


def normalize_npc_question(question: str) -> str:
    """전체 일치한 질문만 변환한다. 복합 요청·보호 입력은 그대로 둔다."""
    if not history_question_allowed(question):
        return question
    text = " ".join(question.split())
    if _ALIBI_ACTIVITY.fullmatch(text):
        return ALIBI_ACTIVITY_QUESTION
    if _ALIBI.fullmatch(text):
        return ALIBI_QUESTION
    if _RELATION.fullmatch(text):
        return RELATION_QUESTION

    meeting = _WHO_MEETING.fullmatch(text)

    if meeting is not None:
        return f"{meeting['day']} 누구를 만났나요?"

    match = _TEMPORAL.fullmatch(text)
    if match is None:
        return question
    day = match["day"]
    action = match["action"]
    person = "신기범을 " if match["person"] else ""
    if action.startswith("만"):
        predicate = "만났나요?"
    elif action.startswith(("봤", "보셨")):
        predicate = "봤나요?"
    elif action.startswith("어디"):
        predicate = "어디에 있었나요?"
    elif action.startswith("연락"):
        person = "신기범에게 " if person else ""
        predicate = "연락했나요?"
    else:
        # 사람 목적어가 있는 비문을 임의의 행동 질문으로 바꾸지 않는다.
        if person:
            return question
        predicate = "무엇을 했나요?"
    return f"{day} {person}{predicate}"
