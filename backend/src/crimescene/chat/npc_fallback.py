"""NPC fallback presentation and safe diagnostics."""

import logging
import os
import re
from enum import StrEnum

from crimescene.chat.npc_semantic_router import natural_refusal
from crimescene.retriever.npc_response_gate import FALLBACK_REPLY

logger = logging.getLogger(__name__)

# 사용자 원문·비공개 자료를 삽입하지 않는 유한한 화제 확인 문장.
CONTEXT_ACKNOWLEDGEMENTS = (
    "질문의 취지는 알겠습니다.",
    "언제 있었던 일인지 확인하고 싶으신 거군요.",
    "어떤 관계인지 묻고 계시는군요.",
    "자료를 함께 살펴보자는 말씀이군요.",
)




REFUSAL_VARIANTS = {'C01': ('그 질문에 대해서는 더 드릴 말씀이 없습니다.', '지금 제가 말씀드릴 수 있는 범위는 여기까지입니다.', '그 부분은 쉽게 말씀드리기 어려운 문제군요.'),
 'C02': ('죄송하지만 그 질문에는 답하기 어렵습니다.', '그 부분은 조금 조심스럽네요.', '지금은 더 말씀드리기 어려워요.'),
 'C03': ('아, 그건 어떻게 말씀드려야 할지 모르겠네요.', '그 질문에는 선뜻 답하기 어렵습니다.', '죄송해요. 그 부분은 말씀드리기 곤란하네요.'),
 'C04': ('해당 질문에 대해서는 답변하기 어렵습니다.', '그 부분은 지금 설명드릴 수 없습니다.', '현재 말씀드릴 수 있는 내용은 제한적입니다.'),
 'C05': ('죄송하지만 그 이야기는 조금 조심스럽습니다.', '그 질문에는 지금 답해 드리기 어렵네요.', '그 부분은 더 말씀드리기 곤란합니다.'),
 'C06': ('그 질문에는 답변을 드리기 어렵습니다.', '지금은 그 부분까지 설명드릴 수 없습니다.', '그 이야기는 여기까지만 하겠습니다.'),
 'C07': ('아, 그건 좀 답하기 어려운데요.', '음, 그 부분은 뭐라고 말씀드리기 어렵네요.', '그 질문은 조금 곤란하네요.'),
 'C08': ('그 부분은 신중하게 말씀드려야 할 문제입니다.', '지금 그 질문에 답변하기는 어렵습니다.', '그 내용까지 말씀드리기는 곤란합니다.'),
 'C09': ('죄송합니다만, 그 질문에는 답변하기 어렵습니다.', '그 부분에 대해서는 말씀을 아끼겠습니다.', '지금은 더 설명드리기 어렵습니다.'),
 'C10': ('그 질문에는 답하지 않겠습니다.', '그 부분은 지금 말씀드릴 수 없습니다.', '그 내용은 여기까지만 하죠.')}

REASON_VARIANTS = {'NO_AUTHORIZED_CONTEXT': {'C01': ('제가 확인해 드릴 수 있는 내용은 여기까지입니다.',),
                           'C02': ('죄송하지만 지금은 그 부분을 설명하기 어렵네요.',),
                           'C03': ('음, 그건 제가 정확히 말씀드리기 어렵겠네요.',),
                           'C04': ('현재 확인할 수 있는 내용이 없습니다.',),
                           'C05': ('그 부분은 제가 정확하게 답해 드리기 어려워요.',),
                           'C06': ('확실하게 말씀드릴 수 있는 내용이 부족합니다.',),
                           'C07': ('아, 그건 저도 뭐라고 답해야 할지 모르겠어요.',),
                           'C08': ('그 부분은 섣불리 말씀드릴 수 없겠군요.',),
                           'C09': ('죄송합니다만, 그 내용까지 설명하기는 어렵습니다.',),
                           'C10': ('그 질문에 드릴 답은 지금 없습니다.',)},
 'RELEVANCE_REJECTED': {'C01': ('정확히 어느 부분을 묻는 것인지 말씀해 보시죠.',),
                        'C02': ('어떤 이야기를 말씀하시는 건가요?',),
                        'C03': ('아, 어떤 부분을 물으시는 건지 다시 말씀해 주실래요?',),
                        'C04': ('질문을 조금 더 구체적으로 해 주십시오.',),
                        'C05': ('어떤 부분이 궁금하신지 조금 더 말씀해 주세요.',),
                        'C06': ('질문의 대상을 정확히 짚어 주시겠습니까?',),
                        'C07': ('잠깐만요, 어떤 이야기 말씀하시는 거예요?',),
                        'C08': ('어느 내용을 확인하려는 것인지 명확히 해 주시죠.',),
                        'C09': ('실례지만 어떤 부분에 대한 질문인지 다시 말씀해 주시겠습니까?',),
                        'C10': ('구체적으로 무엇을 묻는 겁니까?',)}}

EVIDENCE_REFUSALS = {
    ("C05", "E15"): "확실하지 않은 말은 하지 않겠습니다.",
    ("C08", "E18"): "우편 접수증 한 장으로는 말씀드릴 게 없습니다.",
}


MATERIAL_FALLBACKS = {
    "C01": ("그 질문에 대해서는 더 드릴 말씀이 없습니다.", "그 질문에는 확답하기 어렵습니다. 확인 가능한 자료가 있다면 먼저 살펴보십시오."),
    "C04": ("해당 질문에 대해서는 답변하기 어렵습니다.", "지금 확답하기는 어렵습니다. 확인 가능한 관련 기록이 있다면 검토해 보십시오."),
    "C05": ("죄송하지만 그 이야기는 조금 조심스럽습니다.", "말씀드리기 조심스러운 부분입니다. 열람 가능한 자료가 있다면 먼저 확인해 주세요."),
    "C09": ("죄송합니다만, 그 질문에는 답변하기 어렵습니다.", "질문에 바로 답하기는 어렵습니다. 확인 가능한 관련 자료가 있다면 살펴봐 주세요."),
}

MATERIAL_QUESTION_GUIDANCE = {
    "C05": (
        (frozenset({"대표님사망시각과몸상태는요", "신기범씨의사망시각과당시신체상태를알려주세요"}),
         "사망 시각과 신체 상태는 기록을 기준으로 확인하는 게 좋겠습니다. 면담 화면에서 확인 가능한 현장 자료가 있다면 먼저 살펴봐 주세요."),
        (frozenset({"대표님손에쥐고있던게있었나요", "신기범씨의손에쥐어져있던물건이있었나요"}),
         "당시 소지품에 대해서는 추측하지 않겠습니다. 면담 화면에 관련 자료가 공개되어 있다면 그 기록을 먼저 확인해 주세요."),
    ),
    "C03": (
        (frozenset({"탕비실커피머신기록있나요", "탕비실커피머신기록을확인할수있나요"}),
         "커피머신 사용 여부는 시설 기록으로 확인하는 편이 정확합니다. 면담 화면에 확인 가능한 자료가 있다면 살펴봐 주세요."),
    ),
    "C09": (
        (frozenset({"cctv가꺼진시간에본사람있나요", "사건당일밤cctv가중단된시간에목격한사람이있나요"}),
         "그 시간대에 관해서는 기억만으로 단정하기 어렵습니다. 면담 화면에 공개된 목격 관련 자료가 있다면 먼저 검토해 주세요."),
    ),
}


# Exact ordinary questions only. No assertion of evidence existence or grant.
LATER_MATERIAL_QUESTION_GUIDANCE = {
    ("CH02", "C05"): (
        (frozenset({"2016년백서윤학생과상담한적이있나요", "2016년백서윤학생상담기록이있나요"}),
         "상담 경위는 기록을 기준으로 확인하는 게 좋겠어요. 면담 화면에서 상담 관련 자료를 확인할 수 있다면 먼저 살펴봐 주세요."),
    ),
    ("CH02", "C09"): (
        (frozenset({"2016년당시촬영했던영상의원본이남아있나요", "2016년촬영영상원본을확인할수있나요"}),
         "당시 촬영 내용은 영상 기록을 기준으로 확인해 주세요. 면담 화면에서 영상 관련 자료를 확인할 수 있다면 먼저 살펴봐 주세요."),
    ),
    ("CH03", "C04"): (
        (frozenset({"사건당일보안시스템이중단된이유는무엇인가요", "사건당일cctv중단경위를설명해주세요", "cctv가중단된이유는무엇인가요"}),
         "보안 시스템의 중단 경위는 관련 기록과 대조해야 합니다. 면담 화면에서 확인할 수 있는 보안 자료가 있다면 먼저 검토해 보십시오."),
    ),
    ("CH03", "C06"): (
        (frozenset({"당시행적을확인할수있는알리바이자료가있나요", "사건당일알리바이자료를확인할수있나요"}),
         "당시 행적은 기억만으로 확정하기 어렵습니다. 면담 화면에 알리바이 관련 자료가 있다면 먼저 확인해 주십시오."),
    ),
}


# Server-owned, non-factual speech. Only used by the existing guarded fallback.
# Historical strings above are retained for restoring older sessions.
NPC_MATERIAL_SPEECH = {('CH01', 'C01'): (('대표님 그날 마지막 일정이 뭐였나요?', '그날 마지막 일정이 무엇이었나요?', '마지막 일정이 뭐였나요?'),
                   '그날 일정이라면 제 기억보다 기록이 정확할 겁니다. 남아 있는 일정표가 있다면 그쪽을 확인해 보시죠.'),
 ('CH01', 'C05'): (('대표님 손에 쥐고 있던 게 있었나요?', '신기범 씨의 손에 쥐어져 있던 물건이 있었나요?', '손에 쥐고 있던 물건이 있었나요?'),
                   '손에 쥐고 있던 물건 말씀이시죠? 괜한 추측은 하고 싶지 않아요. 당시 현장 기록이 있다면 같이 확인해 보죠.'),
 ('CH01', 'C03'): (('탕비실 커피머신 기록 있나요?',
                    '탕비실 커피머신 기록을 확인할 수 있나요?',
                    '커피머신 사용 내역 볼 수 있나요?',
                    '커피머신 기록 있어요?'),
                   '커피머신 말씀이시군요. 누가 사용했는지는 섣불리 말씀드릴 수 없습니다. 사용 기록이 있다면 그쪽을 확인해 보시죠.'),
 ('CH01', 'C09'): (('CCTV가 꺼진 시간에 본 사람 있나요?',
                    '사건 당일 밤 CCTV가 중단된 시간에 목격한 사람이 있나요?',
                    'CCTV가 꺼졌을 때 누군가 보셨나요?'),
                   '그 시간대 말씀이시군요. 제 기억만으로는 확신할 수 없어요. 당시 목격 기록이 있다면 함께 대조해 보시죠.'),
 ('CH02', 'C05'): (('2016년 백서윤 학생과 상담한 적이 있나요?', '2016년 백서윤 학생 상담 기록이 있나요?', '백서윤 학생과 상담하셨나요?'),
                   '2016년 상담에 관한 질문이군요. 그 이야기는 조심스럽네요. 당시 상담 기록이 있다면 먼저 확인해 주세요.'),
 ('CH03', 'C04'): (('사건 당일 보안 시스템이 중단된 이유는 무엇인가요?',
                    '사건 당일 CCTV 중단 경위를 설명해 주세요.',
                    'CCTV가 중단된 이유는 무엇인가요?',
                    '보안 시스템이 왜 중단됐나요?'),
                   '보안 시스템 중단 원인 말씀이시군요. 정확한 경위는 기록을 봐야 알 수 있습니다. 당시 보안 기록이 있다면 대조해 보시죠.'),
 ('CH03', 'C06'): (('당시 행적을 확인할 수 있는 알리바이 자료가 있나요?', '사건 당일 알리바이 자료를 확인할 수 있나요?', '알리바이 자료가 있나요?'),
                   '제 행적을 확인하시려는 거군요. 당시 알리바이 자료가 있다면 그걸 먼저 살펴보시죠.')}


def material_question_guidance(state, character_id, question, reason):
    """Safe conditional guidance, never a grounded factual disclosure."""
    from crimescene.chat.npc_input_security import history_question_allowed, protected_request

    if (
        state.case_id != "CASE-001"
        or state.content_version != "case001_1120"
        or state.current_chapter not in {"CH01", "CH02", "CH03"}
        or state.current_chapter not in state.unlocked_chapters
        or state.phase != "INVESTIGATION"
        or state.outcome not in (None, "ONGOING")
        or character_id not in state.unlocked_characters
        or reason not in {
            FallbackReason.NO_AUTHORIZED_CONTEXT,
            FallbackReason.GROUNDING_REJECTED,
            FallbackReason.RELEVANCE_REJECTED,
            FallbackReason.REPEATED_IRRELEVANT_REPLY,
            FallbackReason.DISPLAY_REJECTED,
        }
        or not isinstance(question, str)
        or not history_question_allowed(question)
        or protected_request(question)
    ):
        return None

    normalized = re.sub(r"[\s?!.,。？！]+", "", question).lower()
    entries = (
        MATERIAL_QUESTION_GUIDANCE.get(character_id, ())
        if state.current_chapter == "CH01"
        else LATER_MATERIAL_QUESTION_GUIDANCE.get((state.current_chapter, character_id), ())
    )
    scripted = NPC_MATERIAL_SPEECH.get((state.current_chapter, character_id))
    if scripted is not None:
        questions, speech = scripted
        if normalized in {re.sub(r"[\s?!.,。？！]+", "", alias).lower() for alias in questions}:
            return speech
    for aliases, guidance in entries:
        if normalized in aliases:
            return guidance
    return None


CONTACT_ACKNOWLEDGEMENT = (
    "두 자료를 확인했습니다. 본인 동의 절차를 진행할 수 있는지 "
    "열람 안내를 확인해 주세요."
)

COMBINATION_REFUSAL = (
    "이 자료들만으로는 그 경위를 말씀드리기 어렵습니다. "
    "관련된 기록을 더 확인해 주세요."
)

VIDEO_PRESENTATION_REQUIRED = (
    "확보한 영상 원본을 먼저 제시해 주세요. "
    "그 자료를 확인한 뒤 후속 진술을 이어가겠습니다."
)


def academic_combination_refusal(state, evidence_dialogue):
    if (
        state.content_version != "case001_1120"
        or state.current_chapter != "CH02"
        or evidence_dialogue is None
        or evidence_dialogue.character_id != "C08"
        or len(evidence_dialogue.evidence_ids) != 2
    ):
        return None

    selected = set(evidence_dialogue.evidence_ids)
    required = {"E14", "E16", "E18"}

    if not selected.issubset(required):
        return None

    presented = set(state.presented.get("C08", ()))

    acquired = {
        evidence_id
        for evidence_id, evidence in state.evidence.items()
        if evidence.stage in {"found", "resolved"}
    }

    if (
        selected == {"E14", "E18"}
        and "E16" in acquired
        and "E16" not in presented
    ):
        return VIDEO_PRESENTATION_REQUIRED

    if (
        selected != {"E14", "E18"}
        or not required.issubset(presented)
    ):
        return COMBINATION_REFUSAL

    return None


def evidence_refusal(
    character_id: str,
    evidence_ids: tuple[str, ...],
) -> str | None:
    if not isinstance(evidence_ids, tuple):
        return None

    if len(evidence_ids) != 1:
        return None

    return EVIDENCE_REFUSALS.get(
        (character_id, evidence_ids[0])
    )


# Uncertainty is not a new case fact, alibi, or denial of a meeting.
LAST_SEEN_UNCERTAINTY = {
    "C03": "신기범 씨를 마지막으로 본 시점은 정확히 기억나지 않습니다.",
    "C04": "신기범 씨를 마지막으로 본 시각은 정확히 모르겠습니다.",
    "C07": "기범 씨를 마지막으로 언제 봤는지는 확실히 기억나지 않네요.",
    "C09": "신기범 씨를 마지막으로 언제 봤는지는 모르겠습니다.",
}
SCHEDULE_UNCERTAINTY = "그 일정을 누가 알고 있었는지까지는 정확히 말씀드리기 어렵습니다."


def contextual_refusals(character_id: str) -> frozenset[str]:
    refusal = natural_refusal(character_id)
    return frozenset({
        refusal,
        *(f"{ack} {refusal}" for ack in CONTEXT_ACKNOWLEDGEMENTS),
        *REFUSAL_VARIANTS.get(character_id, ()),
        *((LAST_SEEN_UNCERTAINTY[character_id],) if character_id in LAST_SEEN_UNCERTAINTY else ()),
        *((SCHEDULE_UNCERTAINTY,) if character_id == "C01" else ()),
        *((CONTACT_ACKNOWLEDGEMENT,) if character_id == "C08" else ()),
        *((MATERIAL_FALLBACKS[character_id][1],) if character_id in MATERIAL_FALLBACKS else ()),
        *(guidance for _, guidance in MATERIAL_QUESTION_GUIDANCE.get(character_id, ())),
        *(guidance for (_, npc), entries in LATER_MATERIAL_QUESTION_GUIDANCE.items()
          if npc == character_id for _, guidance in entries),
        *(speech for (_, npc), (_, speech) in NPC_MATERIAL_SPEECH.items()
          if npc == character_id),
        *(
            (COMBINATION_REFUSAL,)
            if character_id == "C08"
            else ()
        ),
        *(
            (VIDEO_PRESENTATION_REQUIRED,)
            if character_id == "C08"
            else ()
        ),
        *(
            line
            for (npc_id, _), line in EVIDENCE_REFUSALS.items()
            if npc_id == character_id
        ),
        *(
            line
            for pool in REASON_VARIANTS.values()
            for line in pool.get(character_id, ())
        ),
    })


class FallbackReason(StrEnum):
    PROTECTED_REQUEST = "PROTECTED_REQUEST"
    NO_AUTHORIZED_CONTEXT = "NO_AUTHORIZED_CONTEXT"
    GROUNDING_REJECTED = "GROUNDING_REJECTED"
    RELEVANCE_REJECTED = "RELEVANCE_REJECTED"
    REPEATED_IRRELEVANT_REPLY = "REPEATED_IRRELEVANT_REPLY"
    DISPLAY_REJECTED = "DISPLAY_REJECTED"
    PROVIDER_ERROR = "PROVIDER_ERROR"



def select_refusal_variant(
    character_id: str,
    *,
    reason: FallbackReason,
    recent_displays=(),
) -> str:
    """Choose a server-owned response without inventing case facts."""

    if not isinstance(reason, FallbackReason):
        raise TypeError("Invalid fallback reason")

    if reason is FallbackReason.PROVIDER_ERROR:
        return FALLBACK_REPLY

    candidates = tuple(dict.fromkeys((
        *REASON_VARIANTS.get(reason.value, {}).get(character_id, ()),
        *REFUSAL_VARIANTS.get(character_id, ()),
        natural_refusal(character_id),
    )))

    if reason in {
        FallbackReason.NO_AUTHORIZED_CONTEXT,
        FallbackReason.GROUNDING_REJECTED,
        FallbackReason.RELEVANCE_REJECTED,
        FallbackReason.DISPLAY_REJECTED,
    } and character_id in MATERIAL_FALLBACKS:
        original, alternative = MATERIAL_FALLBACKS[character_id]
        candidates = tuple(alternative if line == original else line for line in candidates)

    recent = tuple(recent_displays)[-12:]

    # Prefer unused responses, then the least recently used response.
    last_used = {
        value: index
        for index, value in enumerate(recent)
        if isinstance(value, str)
    }

    return min(
        candidates,
        key=lambda value: last_used.get(value, -1),
    )


def adaptive_refusal_enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_ENABLE_NPC_ADAPTIVE_REFUSAL", "false"
    ).strip().lower() in {"1", "true", "yes"}


def persona_fallback_enabled() -> bool:
    return os.getenv(
        "CRIMESCENE_ENABLE_NPC_FALLBACK", "false"
    ).strip().lower() in {"1", "true", "yes"}


def report_fallback(
    character_id: str,
    reason: FallbackReason,
) -> None:
    # Never log questions, source content or provider error text.
    logger.info(
        "NPC_FALLBACK npc=%s reason=%s",
        character_id,
        reason.value,
    )


def fallback_display(
    character_id: str,
    *,
    enabled: bool,
    question: str = "",
    reason: FallbackReason | None = None,
    recent_displays=(),
) -> str:
    if (
        enabled
        and adaptive_refusal_enabled()
        and reason is not None
    ):
        return select_refusal_variant(
            character_id,
            reason=reason,
            recent_displays=recent_displays,
        )

    if enabled:
        from crimescene.chat.npc_input_security import protected_request

        acknowledgement = None
        if protected_request(question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[0]
        elif re.search(r"어제|오늘|그제|시각|언제|당일|전날", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[1]
        elif re.search(r"사이|관계", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[2]
        elif re.search(r"두\s*(?:증거|자료)|비교", question):
            acknowledgement = CONTEXT_ACKNOWLEDGEMENTS[3]
        if acknowledgement:
            return f"{acknowledgement} {natural_refusal(character_id)}"
        return natural_refusal(character_id)

    return FALLBACK_REPLY
