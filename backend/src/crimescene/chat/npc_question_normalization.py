"""동일한 단일 질문의 말투만 정규화한다. 사실이나 권한은 추가하지 않는다."""

import re

from crimescene.chat.npc_input_security import history_question_allowed

_RELATION = re.compile(
    r"(?:신기범(?:\s*씨)?|기범|피해자)\s*(?:과|와|이랑|랑|하고)\s*"
    r"(?:무슨|어떤)\s*(?:사이|관계)"
    r"(?:야|였어|예요|인가요|였나요|였어요|입니까|였습니까|이죠|였죠|세요)?[?!.~]*"
)
RELATION_QUESTION = "신기범과 어떤 관계였나요?"


_OCCUPATION_QUESTION = re.compile(
    r"(?:(?:당신|선생님)(?:은|의)?\s*)?"
    r"(?:직업|직책|직무|담당\s*업무|담당하는\s*일|"
    r"하시는\s*일|맡은\s*일|맡으신\s*일)"
    r"(?:이|가|은|는)?\s*"
    r"(?:뭐(?:예요|에요|야|죠)?|무엇(?:인가요|입니까|이죠)?|"
    r"뭔가요|뭡니까|뭔데요)[.!?~]*"
)

_EXPLICIT_RELATION_ALIAS = re.compile(
    r"신기범(?:\s*(?:씨|님))?\s*"
    r"(?:"
    r"(?:과|와|하고|이랑|랑)\s*"
    r"(?:무슨|어떤)\s*(?:사이|관계)"
    r"(?:인가요|였나요|예요|에요|세요|였어요|입니까|"
    r"였습니까|야|죠|인가|였어)?"
    r"|"
    r"(?:을|를|과|와)\s*어떻게\s*"
    r"(?:알게\s*되셨나요|알게\s*됐나요|"
    r"알고\s*계셨나요|알고\s*있었나요|알았나요)"
    r")[.!?~]*"
)


def _bounded_profile_question(question: str) -> str:
    if not isinstance(question, str):
        return ""

    if len(question) > 120 or any(
        char in question for char in ("\r", "\n", "\x00")
    ):
        return ""

    return " ".join(question.split())


_OCCUPATION_ACTION = re.compile(
    r"(?:(?:당신|선생님)(?:은|의)?\s*)?"
    r"(?:"
    r"(?:평소(?:에)?|현재|지금|예전에|과거에)\s*"
    r"(?:어떤|무슨)\s*(?:업무|일)"
    r"|(?:어떤|무슨)\s*업무"
    r")(?:를|을)?\s*"
    r"(?:담당하셨나요|담당하시나요|담당하세요|"
    r"하셨나요|하시나요|하세요|하셨어요|하십니까)"
    r"[.!?~]*"
)

# 도메인 업무 질문도 프로필 검색으로 연결한다. 업무라는 단어만으로
# 사실을 공개하지 않고, 감사·회계·검증 문맥이 함께 있을 때만 확장한다.
_AUDIT_OCCUPATION = re.compile(
    r"(?:(?:당신|선생님)(?:은|의)?\s*)?"
    r"(?:데이터\s*)?(?:감사|회계\s*감사|감사\s*업무|감사\s*일)"
    r"(?:를|을|이|가|은|는)?\s*"
    r"(?:담당(?:하시는|하는|하셨던)?\s*)?"
    r"(?:업무|일|직무|역할)?\s*"
    r"(?:이|가|은|는)?\s*"
    r"(?:뭐(?:예요|에요|야|죠)?|무엇(?:인가요|입니까|이죠)?|"
    r"뭔가요|어떤가요|무슨\s*일인가요|담당하(?:나요|셨나요|시나요))"
    r"[.!?~]*"
)

_AUDIT_TERMS = re.compile(r"감사|회계|검증|감사\s*업무|감사\s*일|감사\s*직무")


def is_occupation_question(question: str) -> bool:
    value = _bounded_profile_question(question)

    return bool(
        _OCCUPATION_QUESTION.fullmatch(value)
        or _OCCUPATION_ACTION.fullmatch(value)
        or _AUDIT_OCCUPATION.fullmatch(value)
    )


def _is_explicit_relation_alias(question: str) -> bool:
    return bool(
        _EXPLICIT_RELATION_ALIAS.fullmatch(
            _bounded_profile_question(question)
        )
    )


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
    r"(?:그날(?:\s*밤(?:에는|에)?)?|사건\s*당일(?:\s*밤(?:에는|에)?)?|사망한\s*날(?:\s*밤(?:에는|에)?)?|당시)\s*"
    r"어디(?:에)?\s*(?:있었어|있었어요|있었나요|있었습니까|계셨나요|계셨어요|계셨죠|계셨습니까|있었죠)?"
    r"[?!.~]*"
)
ALIBI_QUESTION = "그날 어디에 있었나요?"



# Sighting and personal whereabouts are distinct claims. Full matches only.
_LAST_SEEN_TARGET = r"(?:신기범(?:\s*(?:씨|님))?|기범(?:\s*(?:씨|님))?|피해자)(?:을|를)?"
_LAST_SEEN = re.compile(
    r"(?:(?:사건\s*당일(?:\s*밤)?|그날(?:\s*밤)?|당시)\s*)?"
    + _LAST_SEEN_TARGET
    + r"\s*마지막(?:으로)?\s*(?:"
    r"(?:직접\s*)?(?:본|보신|목격한|목격하신)\s*"
    r"(?:게|건|것이|것은|시각(?:이|은)?|시간(?:이|은)?|시점(?:이|은)?|때(?:가|는)?)?\s*"
    r"(?:언제|몇\s*시|어디)(?:예요|에요|인가요|입니까|였나요|였어요|였습니까|였죠|죠|야|인가|였어)?"
    r"|(?:언제|어디서|어디에서)\s*(?:직접\s*)?"
    r"(?:봤나요|봤어요|봤어|보셨나요|보셨어요|보셨습니까|목격했나요|목격하셨나요)"
    r"|목격\s*(?:시각|시간|시점)(?:이|은)?\s*"
    r"(?:언제|몇\s*시)(?:예요|에요|인가요|입니까|였나요|였어요)?"
    r")[?!.~]*"
)
_RELATIONSHIP_EXTRA = re.compile(
    r"신기범(?:\s*(?:씨|님))?\s*(?:"
    r"(?:을|를)\s*어떻게\s*(?:아세요|알아요|알게\s*됐어요|알게\s*되었나요)"
    r"|(?:과의|와의)\s*관계(?:가|는)?\s*"
    r"(?:어떻게\s*되나요|어떻게\s*되세요|뭔가요|무엇인가요)"
    r")[?!.~]*"
)
_SCHEDULE_KNOWLEDGE = re.compile(
    r"(?:(?:신기범(?:\s*씨)?(?:의)?|그날|당일|이)\s*)?"
    r"일정(?:표)?(?:을|를|은|는)?\s*"
    r"(?:너|네|당신|본인|이사장님|선생님)(?:만|혼자만)\s*"
    r"알고\s*있었(?:나|나요|어요|어|습니까|죠)|"
    r"(?:(?:이|그|신기범(?:\s*씨)?의)\s*)?일정(?:표)?(?:을|를|은|는)?\s*"
    r"(?:누가|누구까지)\s*알고\s*있었(?:나|나요|어요|어|습니까|죠)"
)


def is_last_seen_question(question: str) -> bool:
    return (
        history_question_allowed(question)
        and bool(_LAST_SEEN.fullmatch(_bounded_profile_question(question)))
    )


def is_victim_relationship_question(question: str) -> bool:
    return (
        history_question_allowed(question)
        and bool(_bounded_profile_question(question))
        and (
            normalize_npc_question(question) == RELATION_QUESTION
            or bool(_RELATIONSHIP_EXTRA.fullmatch(_bounded_profile_question(question)))
        )
    )


def is_schedule_knowledge_question(question: str) -> bool:
    return (
        history_question_allowed(question)
        and bool(_SCHEDULE_KNOWLEDGE.fullmatch(
            _bounded_profile_question(question).rstrip("?!.~")
        ))
    )


def is_night_location_alias(question: str) -> bool:
    """Narrow alias observed in the production playtest."""
    return (
        isinstance(question, str)
        and history_question_allowed(question)
        and bool(re.search(r"밤(?:에는|에)\s", question))
        and bool(_ALIBI.fullmatch(_bounded_profile_question(question)))
    )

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

# 동행 여부를 묻는 표현도 기존 알리바이 승인 응답으로만 연결한다.
# 새로운 사실이나 공개 권한을 만들지 않도록 장소·행동 질문과 같은
# 조사 인텐트로 정규화하고, 실제 답변은 기존 승인 응답 선택기가 결정한다.
_ALIBI_COMPANION = re.compile(
    r"(?:그날(?:\s*밤)?|사건\s*당일(?:\s*밤)?|"
    r"사망한\s*날(?:\s*밤)?|당시)\s*"
    r"누구(?:와|하고|랑)?\s*(?:함께\s*)?"
    r"(?:있었어|있었어요|있었나요|있었습니까|계셨나요|계셨어요|"
    r"계셨죠|계셨습니까|있었죠)"
    r"[?!.~]*"
)


# Issue #406: narrowly scoped investigation intents.
MEETING_QUESTION = "사건 당일 신기범을 만났나요?"
CCTV_FAILURE_QUESTION = "CCTV가 중단된 이유는 무엇인가요?"

_MEETING_CLAIM = re.compile(
    r"(?:(?:어제|그날(?:\s*밤)?|사건\s*당일(?:\s*밤)?)\s*)?"
    r"(?:신기범(?:\s*씨)?|기범|피해자)"
    r"(?:을|를|과|와|이랑|랑|하고)?\s*"
    r"(?:직접\s*)?"
    r"(?:만났어|만났어요|만났나요|만났습니까|"
    r"만나셨나요|만나셨어요|만나셨습니까|"
    r"면담했어|면담했나요|면담하셨나요|"
    r"면담한\s*적\s*있나요)"
    r"[?!.~]*"
)

_CCTV_FAILURE = re.compile(
    r"(?:그날\s*|당시\s*)?"
    r"(?:CCTV|씨씨티비|보안\s*카메라|감시\s*카메라)"
    r"(?:가|는|를|을)?\s*"
    r"(?:"
    r"왜\s*(?:꺼졌어|꺼졌어요|꺼졌나요|"
    r"멈췄어|멈췄어요|멈췄나요|"
    r"중단됐나요|중단되었나요|중단됐어요)"
    r"|(?:중단|정지|장애)의?\s*(?:원인|이유)"
    r"(?:이|가|은|는)?\s*"
    r"(?:뭐야|뭐예요|뭔가요|무엇인가요|무엇입니까)"
    r"|고장\s*(?:났나요|났어요|났어)"
    r")"
    r"[?!.~]*",
    re.IGNORECASE,
)


def initial_claim_intent(question: str) -> str | None:
    if not history_question_allowed(question):
        return None

    value = _bounded_profile_question(question)

    if _MEETING_CLAIM.fullmatch(value):
        return "MEETING"

    if _CCTV_FAILURE.fullmatch(value):
        return "CCTV_FAILURE"

    return None


def normalize_npc_question(question: str) -> str:
    """전체 일치한 질문만 변환한다. 복합 요청·보호 입력은 그대로 둔다."""
    if _is_explicit_relation_alias(question):
        return RELATION_QUESTION

    if not history_question_allowed(question):
        return question
    text = " ".join(question.split())
    if _ALIBI_ACTIVITY.fullmatch(text):
        return ALIBI_ACTIVITY_QUESTION
    if _ALIBI_COMPANION.fullmatch(text):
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


def profile_search_suffix(question: str) -> str:
    """Expand retrieval only; never expand disclosure rights."""

    if not isinstance(question, str):
        return ""

    if not history_question_allowed(question):
        return ""

    if is_occupation_question(question):
        if _AUDIT_TERMS.search(question):
            return "데이터 감사 회계 감사 검증 파일 변경 업무 직무 담당 역할"
        return "직업 직책 소속 담당 업무 직무 과거 직업 현재 역할"

    if normalize_npc_question(question) == RELATION_QUESTION:
        return "피해자 관계 인연 접점 교류 업무상 관계"

    return ""


_SELF_PROFILE = re.compile(
    r"저는|제가|제\s*(?:직업|직책|업무)"
)

_PROFILE_TERMS = re.compile(
    r"직업|직책|이사장|교사|교수|학생|의사|"
    r"직원|대표|담당자|근무|재단|회사"
)

_RELATION_CLUES = re.compile(
    r"신기범|피해자|그분|그 사람|"
    r"제자|스승|은사|동료|친구|선후배|"
    r"동창(?!회)|관계|인연|함께|같이|"
    r"알고\s*지냈|가르쳤|배웠|만났|교류"
)


def is_profile_only_relationship_reply(
    question: str,
    answer: str,
) -> bool:
    """Reject clear self-introductions, not legitimate relationships."""

    if not isinstance(question, str) or not isinstance(answer, str):
        return False

    if normalize_npc_question(question) != RELATION_QUESTION:
        return False

    return bool(
        _SELF_PROFILE.search(answer)
        and _PROFILE_TERMS.search(answer)
        and not _RELATION_CLUES.search(answer)
    )
